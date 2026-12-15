//! `[ETA]` — the sender's own delivery prediction, read at both ends.
//!
//! The placement law (`place_costs`, paper §5.7) computes, for every
//! candidate path, the time a symbol handed to that path now takes to reach
//! the receiver — `E_i` =
//! [`crate::scheduler::PathState::expected_delivery_load_at`] — uses it to
//! choose, and discards it. The receiver detects holes by sequence alone.
//! Putting the sender's ETA on the wire (v8 `SymbolBatch::eta_rel_us`) lets
//! the receiver read "late against the sender's prediction" — the lateness
//! measurand of paper §7.2.
//!
//! This module is the instrument only: no law, no threshold, no gate that
//! changes a decision. Two gauges:
//!
//!   * [`SenderEta`] — owned by the `Scheduler`, because both the placement
//!     site (`net/emit_source.rs`) and the ack site (`net/control_msg.rs`)
//!     already hold that lock. It carries `F̂` (the running max of stamped
//!     arrival times — the sender's own expected frontier, read by no decision
//!     today), a bounded per-path `send_ts → eta_rel` map, and the prediction
//!     error
//!
//!     ```text
//!         e  =  rtt_us  −  (eta_rel  +  RTprop/2)
//!     ```
//!
//!     evaluated when the ack for that exact batch comes back. `rtt_us` is a
//!     round trip and `eta_rel` predicts the forward leg, so subtracting
//!     `RTprop/2` leaves what the forward prediction missed by. Its
//!     dispersion `σ̂_e` is the τ-lag estimator (paper §7.4) at `τ = RTprop`,
//!     with the same pairing rule the `tlag_us=` gauge uses.
//!
//!   * [`RecvEta`] — owned by the receiver task. Per path it reads
//!
//!     ```text
//!         d  =  (t_arr − send_ts) − eta_rel          (sender clock domain)
//!         ℓ  =  d − min_running(d)                   (the lateness)
//!     ```
//!
//!     `t_arr` and `send_ts` are different clocks, so `d` carries an unknown
//!     constant offset and only differences of `d` are meaningful. The running
//!     min is the best case seen so far, so `ℓ ≥ 0` by construction and
//!     `ℓ = 0` reads "as early as this path has ever delivered relative to the
//!     sender's prediction".
//!
//! Expected witness:
//!
//! ```text
//!         σ̂_sender  ≥  σ̂_recv
//! ```
//!
//! The sender's error rides a round trip (forward queue + return queue + ack
//! scheduling) and the receiver's lateness only the forward leg, so the
//! sender's dispersion contains the receiver's plus the return path's. A run
//! where the sender reads steadier than the receiver means one of the two is
//! not measuring what this header says — which is why both lines print
//! `sig_us=` in the same units on the same cadence, and the reachability test
//! reads them as a pair.
//!
//! `-` iff `n = 0`, as in `[SUCC]`: an absent reading is never a measured
//! zero, and every value sits beside its own sample count. No threshold
//! gates any field.
//!
//! Bind gauges. `eta = 0` is the wire's "no prediction" sentinel, and the
//! fraction of arrivals carrying it is printed on both lines: only the window
//! source path stamps a prediction, so that fraction is the instrument's
//! coverage. `cold_r` and `cold_ge` count the placement law's two cold prices
//! (a path whose correction rate is `∞`, pinned at the 10.0 literal; a path
//! with no burst-model estimate yet).

use std::collections::{BTreeMap, VecDeque};
use std::time::{Duration, Instant};

use super::succ::Hist;

// ── The τ-lag dispersion, over an arbitrary series ───────────────────────

/// Ring capacity. The shipped `tlag_us=` gauge's `SIGMA_CAND_WINDOW`.
const TLAG_RING: usize = 256;
/// Band width `c`: a pair is admitted iff `τ ≤ lag ≤ c·τ`.
const TLAG_BAND_C: u32 = 2;
/// Decimation: at most one sample admitted per `τ / m`, so the ring spans
/// `32·τ` at every sample rate (the `tlag_us=` gauge's arithmetic).
const TLAG_DECIM_M: u32 = 8;

/// The τ-lag dispersion (paper §7.4) over any timestamped µs series.
///
/// `PathState::rtt_tlag_us` implements the same pairing rule over the RTT
/// series but is tied to `copa.rtt_tlag` and to `copa.min_rtt` as `τ`. This
/// takes the series and `τ` from the caller, so the ETA error, the receiver
/// lateness and the RTT gauge are the same estimand read on three processes.
///
/// ```text
///     P(τ) = { (i, j(i)) : j(i) = argmax { t_j : t_i − t_j ≥ τ }, j < i
///                          admitted iff t_i − t_{j(i)} ≤ c·τ }
///     σ̂_Δ(τ) = median { |v_i − v_j| : (i, j) ∈ P(τ) }
/// ```
///
/// `None` — rendered `-` — **iff** [`Tlag::pairs`] is 0, by construction:
/// value and count come from one pair-set function.
#[derive(Default, Clone)]
pub struct Tlag {
    ring: VecDeque<(Instant, u64)>,
    last_admit: Option<Instant>,
}

impl Tlag {
    /// Offer one sample. Admitted at most once per `τ / m`; `τ = 0` (no
    /// reference yet) admits nothing.
    pub fn push(&mut self, t: Instant, v: u64, tau: Duration) {
        if tau.is_zero() {
            return;
        }
        let spacing = tau / TLAG_DECIM_M;
        if let Some(prev) = self.last_admit {
            if t.saturating_duration_since(prev) < spacing {
                return;
            }
        }
        self.last_admit = Some(t);
        if self.ring.len() == TLAG_RING {
            self.ring.pop_front();
        }
        self.ring.push_back((t, v));
    }

    fn diffs(&self, tau: Duration) -> Vec<u64> {
        if tau.is_zero() || self.ring.len() < 2 {
            return Vec::new();
        }
        let hi = tau * TLAG_BAND_C;
        let n = self.ring.len();
        let mut out = Vec::with_capacity(n);
        let mut j = 0usize;
        for i in 0..n {
            let (ti, vi) = self.ring[i];
            while j + 1 < i && ti.saturating_duration_since(self.ring[j + 1].0) >= tau {
                j += 1;
            }
            if j < i {
                let (tj, vj) = self.ring[j];
                let lag = ti.saturating_duration_since(tj);
                if lag >= tau && lag <= hi {
                    out.push(vi.abs_diff(vj));
                }
            }
        }
        out
    }

    /// `σ̂_Δ(τ)`, µs. `None` iff [`Tlag::pairs`] is 0.
    pub fn sigma_us(&self, tau: Duration) -> Option<u64> {
        let mut d = self.diffs(tau);
        if d.is_empty() {
            return None;
        }
        d.sort_unstable();
        // Median as the lower order statistic — the `tlag_us=` gauge's
        // `cand_quantile(.., 0.50)` convention, no interpolation.
        let rank = (d.len() - 1) / 2;
        Some(d[rank])
    }

    /// `|P(τ)|` — the pair count, which is what the median is taken over.
    pub fn pairs(&self, tau: Duration) -> u64 {
        self.diffs(tau).len() as u64
    }

    /// Samples currently in the ring (an occupancy reading, not `|P(τ)|`).
    pub fn ring_len(&self) -> usize {
        self.ring.len()
    }
}

// The gauge-line formatting helpers every `[ETA]`/`[LATE]`/`[LAT]`/`[SUMCAP]`
// line shares. The printed text is scraped by `tools/l1`: changing any of
// these changes a parser input (see the golden-text tests).

/// `-`-iff-none rendering for an optional µs reading.
pub(crate) fn opt(v: Option<u64>) -> String {
    v.map_or_else(|| "-".to_string(), |x| x.to_string())
}

/// `-`-iff-none rendering for a fraction `n / d` (4 decimals).
pub(crate) fn optf(n: u64, d: u64) -> String {
    opt_f4((d != 0).then(|| n as f64 / d as f64))
}

/// `-`-iff-none rendering for an optional fraction (4 decimals).
pub(crate) fn opt_f4(v: Option<f64>) -> String {
    v.map_or_else(|| "-".to_string(), |f| format!("{f:.4}"))
}

/// `n / d`, 0 when `d = 0` — for the lines that print a number, not `-`.
pub(crate) fn ratio(n: u64, d: u64) -> f64 {
    if d == 0 { 0.0 } else { n as f64 / d as f64 }
}

/// `s / d`, 0 when `d = 0`.
pub(crate) fn mean(s: f64, d: u64) -> f64 {
    if d == 0 { 0.0 } else { s / d as f64 }
}

// ── The sender side ──────────────────────────────────────────────────────

/// How many outstanding `send_ts → eta_rel` records one path keeps. A hard
/// bound, not a timeout: the map is a lookup for an ack that may never come,
/// and an unbounded one would be a leak on a lossy path. Oldest-first
/// eviction, and the evicted count is printed (`drop=`) so a reader can see
/// when the bound is what is limiting the match rate rather than the loss.
const SEND_BOOK_MAX: usize = 8192;

/// One path's outstanding `send_ts → eta_rel` records: a deque sorted by
/// `send_ts`. [`SEND_BOOK_MAX`] bounds the count of distinct keys ever pushed
/// and not yet evicted, acked ones included (`ord` is the push ordinal), so
/// the eviction schedule is the FIFO the hash-map-plus-queue book had.
#[derive(Default)]
struct SendBook {
    q: VecDeque<SendRec>,
    /// Distinct keys pushed so far, and how many of the oldest are evicted.
    pushed: u64,
    evicted: u64,
}

struct SendRec {
    ts: u64,
    eta: u32,
    ord: u64,
}

impl SendBook {
    /// Record `ts → eta` (a repeat of a held key overwrites its value).
    /// Returns how many outstanding records the bound evicted.
    fn insert(&mut self, ts: u64, eta: u32) -> u64 {
        // In-order stamps append: the common case is one comparison.
        let at = match self.q.back() {
            Some(b) if b.ts < ts => self.q.len(),
            None => 0,
            Some(_) => match self.q.binary_search_by_key(&ts, |r| r.ts) {
                Ok(i) => {
                    self.q[i].eta = eta;
                    return 0;
                }
                Err(i) => i,
            },
        };
        self.q.insert(at, SendRec { ts, eta, ord: self.pushed });
        self.pushed += 1;
        let mut dropped = 0;
        while self.pushed - self.evicted > SEND_BOOK_MAX as u64 {
            self.evicted += 1;
            while self.q.front().is_some_and(|r| r.ord < self.evicted) {
                self.q.pop_front();
                dropped += 1;
            }
        }
        dropped
    }

    fn remove(&mut self, ts: u64) -> Option<u32> {
        let i = self.q.binary_search_by_key(&ts, |r| r.ts).ok()?;
        self.q.remove(i).map(|r| r.eta)
    }

    #[cfg(test)]
    fn len(&self) -> usize {
        self.q.len()
    }
}

#[derive(Default)]
struct PathEta {
    /// `send_ts → eta_rel_us` for batches this path stamped, one sorted run
    /// (send timestamps are non-decreasing, so a stamp appends and an ack
    /// binary-searches; no hashing per symbol).
    book: SendBook,
    dropped: u64,
    /// Batches stamped on this path.
    stamped: u64,
    /// Acks that matched a stamped batch — the `e` sample count.
    matched: u64,
    /// `|e|`, µs. A magnitude histogram: the sign is carried separately
    /// because "the prediction was optimistic" and "pessimistic" are
    /// different findings and averaging them would hide both.
    err_abs: Hist,
    /// Acks whose realized RTT exceeded the prediction (`e > 0`) — the
    /// optimistic direction.
    late_n: u64,
    /// `σ̂_e` over the signed error, offset into `u64` at [`ERR_BIAS`] so the
    /// τ-lag differences are differences of the signed series.
    err_sig: Tlag,
    /// `τ` for this path's τ-lag, µs — RTprop when measured.
    tau_us: u64,
}

/// The signed prediction error is stored as `e + ERR_BIAS` so it can ride the
/// unsigned τ-lag ring. Differences are unaffected; the bias never reaches a
/// printed value.
const ERR_BIAS: i64 = 1 << 40;

/// The sender-site ETA gauge. Owned by the `Scheduler`. Read by nothing in
/// the data plane; every method is observation only.
#[derive(Default)]
pub struct SenderEta {
    /// `F̂` — the sender's own expected frontier: the running max over every
    /// stamped placement of `now + E_picked`, µs on the sender clock. No
    /// decision reads this field (the placement frontier term that did is
    /// archived, tag `archive/RWM_PLACE_HOL`).
    frontier_eta_us: u64,
    /// Every placement offered to the gauge, and how many carried the 0
    /// sentinel: the bind fraction of the wire field.
    stamped_n: u64,
    stamped_zero: u64,
    /// The placement law's two cold prices, counted at `place_costs`:
    /// `cold_r` — a path whose correction rate was `∞` and was priced at the
    /// 10.0 literal; `cold_ge` — a path with no burst-model estimate.
    /// `place_n` is the denominator (per-path cost evaluations).
    cold_r: u64,
    cold_ge: u64,
    place_n: u64,
    /// The wire base's bind gauges (paper §5.7). `w_cold` / `w_n`: leg
    /// evaluations whose `wire_i` was absent (the `min_j wire_j ?: s_i`
    /// fallback) out of all leg evaluations. `ref_fl` / `w_calls`: placements
    /// where the 1 ms floor of `ref` bound, out of all placements. Before the
    /// first placement both denominators are 0 and the fields print `-`.
    w_cold: u64,
    w_n: u64,
    w_calls: u64,
    ref_fl: u64,
    /// The stalled-leg term's bind gauge (paper §5.7): leg evaluations where it was > 0, of
    /// `stall_n`, and the summed term, µs.
    stall_b: u64,
    stall_n: u64,
    stall_us: u64,
    paths: BTreeMap<u32, PathEta>,
}

impl SenderEta {
    /// The placement stamp. `eta_rel_us` is the `E_picked` of the path the
    /// law just chose, µs; `send_ts_us` is the batch's own
    /// `send_timestamp_us`, so the ack's echo keys this record exactly.
    ///
    /// Updates `F̂` in the same call, so the frontier can never describe a
    /// different set of placements from the book.
    pub fn stamp(&mut self, path_id: u32, send_ts_us: u64, eta_rel_us: u64) {
        self.stamped_n += 1;
        if eta_rel_us == 0 {
            self.stamped_zero += 1;
        }
        self.frontier_eta_us = self.frontier_eta_us.max(send_ts_us.saturating_add(eta_rel_us));
        let p = self.paths.entry(path_id).or_default();
        p.stamped += 1;
        p.dropped += p.book.insert(send_ts_us, eta_rel_us.min(u32::MAX as u64) as u32);
    }

    /// The ack. `echo_send_ts_us` is the ack's echoed sender timestamp,
    /// `rtt_us` the realized round trip, `rtprop_us` the path's RTprop (0 when
    /// it has none yet — the sample is still taken, the τ-lag simply admits
    /// nothing until `τ` exists).
    ///
    /// A no-op unless the echo keys a stamped batch, which keeps the error
    /// distribution about predicted placements only: repairs, the tail sweep
    /// and every other emitter stamp the 0 sentinel, which would read as
    /// `e = rtt − rtprop/2` — a reading about the wire, not a prediction — so
    /// the `eta == 0` test excludes them.
    pub fn on_ack(&mut self, path_id: u32, echo_send_ts_us: u64, rtt_us: u64, rtprop_us: u64) {
        self.on_ack_at(path_id, echo_send_ts_us, rtt_us, rtprop_us, crate::clock::now());
    }

    /// [`SenderEta::on_ack`] with the arrival instant supplied by the caller.
    ///
    /// The τ-lag admits a pair only inside `[τ, 2τ]` of real time, so a test
    /// that cannot say when a sample arrived cannot produce a `σ_e` to assert
    /// on. `on_ack` is `on_ack_at(.., Instant::now())`.
    pub(crate) fn on_ack_at(
        &mut self,
        path_id: u32,
        echo_send_ts_us: u64,
        rtt_us: u64,
        rtprop_us: u64,
        now: Instant,
    ) {
        let Some(p) = self.paths.get_mut(&path_id) else {
            return;
        };
        p.tau_us = rtprop_us;
        let Some(eta_rel) = p.book.remove(echo_send_ts_us) else {
            return;
        };
        if eta_rel == 0 {
            return;
        }
        let predicted = eta_rel as i64 + (rtprop_us / 2) as i64;
        let e = rtt_us as i64 - predicted;
        p.matched += 1;
        if e > 0 {
            p.late_n += 1;
        }
        p.err_abs.add(e.unsigned_abs());
        p.err_sig.push(now, (e + ERR_BIAS).max(0) as u64, Duration::from_micros(rtprop_us));
    }

    /// Fold in a batch of `place_costs` cold-price binds: `cold_r` and
    /// `cold_ge` out of `n` per-path cost evaluations. Observation only; the
    /// costs themselves are untouched.
    pub fn add_place_bind(&mut self, cold_r: u64, cold_ge: u64, n: u64) {
        self.cold_r += cold_r;
        self.cold_ge += cold_ge;
        self.place_n += n;
    }

    /// Fold in the wire base's bind gauges: `cold` of `n` leg evaluations had
    /// no wire RTT, and the ref floor bound in `floor` of `calls` placements.
    /// Observation only.
    pub fn add_place_wire(&mut self, cold: u64, n: u64, calls: u64, floor: u64) {
        self.w_cold += cold;
        self.w_n += n;
        self.w_calls += calls;
        self.ref_fl += floor;
    }

    /// Fold in the stalled-leg term's bind gauge: `binds` of `n` leg evaluations priced a stall,
    /// summing `us` µs of it. Observation only.
    pub fn add_place_stall(&mut self, binds: u64, n: u64, us: u64) {
        self.stall_b += binds;
        self.stall_n += n;
        self.stall_us += us;
    }

    /// `(w_cold, leg evaluations, placements, ref_fl)`. Test seat.
    pub fn wire_gauges(&self) -> (u64, u64, u64, u64) {
        (self.w_cold, self.w_n, self.w_calls, self.ref_fl)
    }

    /// `F̂`, µs on the sender clock. No decision reads it.
    pub fn frontier_eta_us(&self) -> u64 {
        self.frontier_eta_us
    }

    /// Has this gauge ever stamped a placement? A receiver-role scheduler
    /// never does and must stay silent.
    pub fn is_sender_site(&self) -> bool {
        self.stamped_n > 0
    }

    /// The exit-flush rendering: [`SenderEta::line`] plus the ` final=1`
    /// marker the receiver block uses (`net/recv_block.rs`), or `None` for a
    /// gauge that never stamped (a receiver-role scheduler stays silent).
    pub fn final_line(&self) -> Option<String> {
        self.is_sender_site()
            .then(|| self.line() + super::recv_block::FINAL_MARK)
    }

    /// The `[ETA] site=sender` line. Cumulative: the last line is the
    /// reading — the `[SUCC]` / `[RFA]` convention.
    pub fn line(&self) -> String {
        let mut s = format!(
            "[ETA] site=sender fhat_us={} n={} zero={} place_n={} cold_r={} cold_ge={} \
             ref_fl={} w_cold={} w_n={} w_calls={} stall={} stall_mean_us={}",
            self.frontier_eta_us,
            self.stamped_n,
            optf(self.stamped_zero, self.stamped_n),
            self.place_n,
            optf(self.cold_r, self.place_n),
            optf(self.cold_ge, self.place_n),
            optf(self.ref_fl, self.w_calls),
            optf(self.w_cold, self.w_n),
            self.w_n,
            self.w_calls,
            optf(self.stall_b, self.stall_n),
            if self.stall_b > 0 { (self.stall_us / self.stall_b).to_string() } else { "-".to_string() },
        );
        for (id, p) in &self.paths {
            let tau = Duration::from_micros(p.tau_us);
            let q = |x: f64| opt(p.err_abs.quantile(x));
            s.push_str(&format!(
                " p{}:n={}/{} drop={} tau_us={} e_p50={} e_p90={} e_p99={} e_mx={} \
                 late={} sig_us={}/n{}",
                id,
                p.matched,
                p.stamped,
                p.dropped,
                p.tau_us,
                q(0.50),
                q(0.90),
                q(0.99),
                if p.err_abs.n() == 0 { "-".to_string() } else { p.err_abs.max_us().to_string() },
                optf(p.late_n, p.matched),
                opt(p.err_sig.sigma_us(tau)),
                p.err_sig.pairs(tau),
            ));
        }
        s
    }
}

/// The sender `[ETA]` exit flush, exactly once.
///
/// The sender line rides the 250 ms `[DIAG]` cadence (`net/diag.rs`), so
/// without this a run loses its last partial cadence of samples and a
/// transfer shorter than the cadence has no sender reading at all. Same
/// discipline as the receiver block (`net/recv_block.rs`): one more line at
/// the end of the sender task, marked `final=1`, through whichever door
/// reaches it first — an explicit call at the loop's clean exits, or `Drop`
/// (the perf harness ends the engine by dropping the task, reaching no exit
/// arm) — and never twice. Gate: the cadence site's own (`RWM_DIAG`).
///
/// The render reads the gauge off the scheduler (drain the placement binds,
/// then [`SenderEta::final_line`]). Threading Q2: the flush sits in the
/// sender's `TxCore` beside the scheduler it renders from — the explicit
/// door is [`Self::flush_final`] at the loop's clean exits, the `Drop` door
/// is `TxCore`'s destructor — so no lock is tried and the line is never lost
/// to a held one.
pub(crate) struct SenderEtaFlush {
    on: bool,
    done: bool,
}

impl SenderEtaFlush {
    pub(crate) fn new(on: bool) -> Self {
        Self { on, done: false }
    }

    /// `Some(line-or-none)` the first time (`None` inside when the gate is
    /// closed or the gauge never stamped), `None` ever after. `render` runs
    /// at most once, and never with the gate closed.
    pub(crate) fn take_final_with(
        &mut self,
        render: impl FnOnce() -> Option<String>,
    ) -> Option<Option<String>> {
        if self.done {
            return None;
        }
        self.done = true;
        if !self.on {
            return Some(None);
        }
        Some(render())
    }

    /// Print the final line off `sched` if it has not been taken yet.
    pub(crate) fn flush_final(&mut self, sched: &mut crate::scheduler::Scheduler) {
        let line = self.take_final_with(|| {
            sched.drain_place_bind();
            sched.eta().final_line()
        });
        if let Some(Some(l)) = line {
            crate::readout!("{l}");
        }
    }
}

// ── The receiver side ────────────────────────────────────────────────────

/// Which clock the path's SRTT came from. Printed because the τ-lag's `τ` is
/// read off it and because the Copa wire-RTT and the app echo differ by the
/// sender's own store dwell — a reading whose reference is unstated is not a
/// reading.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SrttSource {
    /// Copa's wire-clocked RTT (the removed `RWM_COPA_WIRE` option; never produced now).
    Wire,
    /// The application-level ack echo.
    Echo,
}

impl SrttSource {
    fn tag(self) -> &'static str {
        match self {
            SrttSource::Wire => "wire",
            SrttSource::Echo => "echo",
        }
    }
}

#[derive(Default)]
struct RecvPathEta {
    /// Arrivals seen on this path (the bind denominator).
    n: u64,
    /// Arrivals carrying the 0 "no prediction" sentinel.
    zero_n: u64,
    // TODO: a never-expiring running min drifts under clock skew between the
    // peers; it is a law input (same as lat.rs `min_gap`), so left as is.
    /// The running min of `d = (t_arr − send_ts) − eta_rel`. `None` until the
    /// first predicted arrival. Carries the (constant, unknown) clock offset,
    /// which is why only `d − min` is ever printed.
    min_d: Option<i64>,
    /// `ℓ = d − min_d`, µs.
    lat: Hist,
    /// `σ̂_ℓ` — the τ-lag over the same series.
    lat_sig: Tlag,
    /// `τ` for this path, µs, and where its SRTT came from.
    tau_us: u64,
    srtt_src: Option<SrttSource>,
    /// How many arrivals reset the running minimum — a warm-up witness. A
    /// path whose min is still moving has an `ℓ` distribution biased high,
    /// and this count says so rather than a hidden filter.
    min_resets: u64,
}

/// The receiver-site ETA gauge. Owned by the receiver task; no engine
/// handle, no shared state, nothing reachable from a decision site.
#[derive(Default)]
pub struct RecvEta {
    paths: BTreeMap<u32, RecvPathEta>,
    total_n: u64,
}

impl RecvEta {
    /// One data arrival. `send_ts_us` / `eta_rel_us` are the batch envelope's
    /// own fields; `arr_us` is the receiver's clock; `tau_us` is the path's
    /// reference lag (RTprop when the receiver has one, its SRTT otherwise)
    /// and `srtt_src` says which clock produced it.
    ///
    /// Always fed — including the `eta_rel = 0` sentinel, which is counted and
    /// then skipped, so the printed bind fraction is the instrument's own
    /// coverage.
    pub fn observe(
        &mut self,
        path_id: u32,
        send_ts_us: u64,
        arr_us: u64,
        eta_rel_us: u32,
        tau_us: u64,
        srtt_src: SrttSource,
    ) {
        self.total_n += 1;
        let p = self.paths.entry(path_id).or_default();
        p.n += 1;
        p.tau_us = tau_us;
        p.srtt_src = Some(srtt_src);
        if eta_rel_us == 0 {
            p.zero_n += 1;
            return;
        }
        let d = arr_us as i64 - send_ts_us as i64 - eta_rel_us as i64;
        let base = match p.min_d {
            Some(m) if m <= d => m,
            _ => {
                p.min_resets += 1;
                p.min_d = Some(d);
                d
            }
        };
        let l = (d - base).max(0) as u64;
        p.lat.add(l);
        p.lat_sig.push(crate::clock::now(), l, Duration::from_micros(tau_us));
    }

    /// Has this gauge seen any arrival — i.e. does it sit at a receiver?
    pub fn is_receiver_site(&self) -> bool {
        self.total_n > 0
    }

    /// `σ̂_ℓ` for one path, µs — the witness's right-hand side.
    pub fn sigma_us(&self, path_id: u32) -> Option<u64> {
        let p = self.paths.get(&path_id)?;
        p.lat_sig.sigma_us(Duration::from_micros(p.tau_us))
    }

    /// The `[ETA] site=receiver` line, on `[SUCC]`'s cadence and under its
    /// gate.
    pub fn line(&self) -> String {
        let mut s = format!("[ETA] site=receiver n={}", self.total_n);
        for (id, p) in &self.paths {
            let tau = Duration::from_micros(p.tau_us);
            let q = |x: f64| opt(p.lat.quantile(x));
            s.push_str(&format!(
                " p{}:n={} bind={} tau_us={} srtt_src={} l_p50={} l_p90={} l_p95={} \
                 l_p99={} l_mx={} sig_us={}/n{} minrst={}",
                id,
                p.lat.n(),
                optf(p.zero_n, p.n),
                p.tau_us,
                p.srtt_src.map_or("-", |x| x.tag()),
                q(0.50),
                q(0.90),
                q(0.95),
                q(0.99),
                if p.lat.n() == 0 { "-".to_string() } else { p.lat.max_us().to_string() },
                opt(p.lat_sig.sigma_us(tau)),
                p.lat_sig.pairs(tau),
                p.min_resets,
            ));
        }
        s
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The τ-lag admits a pair only inside `[τ, 2τ]`, and value/count come
    /// from one pair-set function so `-` iff `n = 0` holds by construction.
    #[test]
    fn tlag_pairs_only_inside_the_band_and_the_biconditional_holds() {
        let tau = Duration::from_millis(10);
        let mut t = Tlag::default();
        assert_eq!(t.sigma_us(tau), None);
        assert_eq!(t.pairs(tau), 0);
        let t0 = Instant::now();
        // Spacing 1.25 ms = τ/8, the decimation floor: every sample admitted.
        for i in 0..40u32 {
            t.push(t0 + Duration::from_micros(1250 * i as u64), (i as u64) * 100, tau);
        }
        assert_eq!(t.ring_len(), 40);
        let n = t.pairs(tau);
        assert!(n > 0, "a 50 ms series at τ = 10 ms must find pairs");
        assert!(t.sigma_us(tau).is_some());
        // Every admitted lag is in [τ, 2τ]; the series rises 100 µs per
        // 1.25 ms, so a τ-lag difference is 8·100 = 800 and a 2τ one 1600.
        let s = t.sigma_us(tau).unwrap();
        assert!((800..=1600).contains(&s), "σ̂ = {s} outside the band's own range");
        // τ = 0 (no reference) admits nothing — reported, not patched.
        assert_eq!(t.sigma_us(Duration::ZERO), None);
        assert_eq!(t.pairs(Duration::ZERO), 0);
    }

    /// Decimation: at most one sample per `τ/8`, so the ring spans `32·τ` at
    /// any offered rate.
    #[test]
    fn tlag_decimates_at_tau_over_eight() {
        let tau = Duration::from_millis(8);
        let mut t = Tlag::default();
        let t0 = Instant::now();
        for i in 0..1000u64 {
            t.push(t0 + Duration::from_micros(i * 10), i, tau);
        }
        // 10 ms of samples at a 1 ms floor ⇒ ~11 admitted, not 1000.
        assert!(t.ring_len() <= 12, "decimation did not bind: {}", t.ring_len());
    }

    /// The sender exit flush is taken exactly once through whichever door
    /// reaches it first, carries the marker as its last token, and a closed
    /// gate or a never-stamped gauge prints nothing (but is still "taken").
    #[test]
    fn the_sender_final_line_is_taken_exactly_once() {
        use std::cell::Cell;
        let mut g = SenderEta::default();
        assert_eq!(g.final_line(), None, "a receiver-role gauge stays silent");
        g.stamp(1, 1_000, 500);
        let fin = g.final_line().expect("a stamped gauge owes the line");
        assert!(fin.starts_with("[ETA] site=sender "), "{fin}");
        assert!(fin.ends_with(" final=1"), "{fin}");
        assert_eq!(fin.matches("final=").count(), 1, "{fin}");
        assert_eq!(fin.trim_end_matches(" final=1"), g.line(), "same line, plus the marker");

        let calls = Cell::new(0u32);
        let render = || {
            calls.set(calls.get() + 1);
            g.final_line()
        };
        let mut f = SenderEtaFlush::new(true);
        assert_eq!(f.take_final_with(render), Some(Some(fin.clone())));
        assert_eq!(
            f.take_final_with(|| {
                calls.set(calls.get() + 1);
                None
            }),
            None,
            "the second take must be a no-op"
        );
        let mut sched = crate::scheduler::Scheduler::new(std::sync::Arc::new(crate::scheduler::WallClock));
        f.flush_final(&mut sched);
        assert_eq!(calls.get(), 1, "rendered more than once (a later door re-fired)");

        let off_calls = Cell::new(0u32);
        let mut off = SenderEtaFlush::new(false);
        assert_eq!(
            off.take_final_with(|| {
                off_calls.set(off_calls.get() + 1);
                Some("x".to_string())
            }),
            Some(None),
            "gate closed: silent, but taken"
        );
        assert_eq!(off.take_final_with(|| Some("y".to_string())), None);
        assert_eq!(off_calls.get(), 0, "the gate-off flush must not even read the gauge");
    }

    /// The sender's `F̂` is the running max of stamped arrival times, and the
    /// zero-sentinel bind fraction is reported rather than filtered.
    #[test]
    fn sender_frontier_is_a_running_max_and_the_sentinel_is_counted() {
        let mut g = SenderEta::default();
        assert!(!g.is_sender_site());
        g.stamp(1, 1_000, 500); // arrival 1500
        g.stamp(1, 1_100, 200); // arrival 1300 — does not lower F̂
        g.stamp(2, 1_050, 900); // arrival 1950
        g.stamp(2, 1_060, 0); // the sentinel
        assert!(g.is_sender_site());
        assert_eq!(g.frontier_eta_us(), 1_950);
        let l = g.line();
        assert!(l.starts_with("[ETA] site=sender fhat_us=1950 n=4 zero=0.2500"), "{l}");
        // No ack yet ⇒ every per-path slot renders `-`, never 0.
        assert!(l.contains("p1:n=0/2"), "{l}");
        assert!(l.contains("e_p50=- e_p90=- e_p99=- e_mx=-"), "{l}");
        assert!(l.contains("late=- sig_us=-/n0"), "{l}");
    }

    /// The prediction error is `rtt − (eta + RTprop/2)`, matched by the echo,
    /// and the sentinel batches are excluded from it by construction.
    #[test]
    fn sender_error_is_the_forward_miss_and_the_sentinel_is_excluded() {
        let mut g = SenderEta::default();
        g.stamp(1, 1_000, 5_000);
        g.stamp(1, 2_000, 0);
        // rtt 20 ms, RTprop 10 ms ⇒ predicted 5000 + 5000 = 10 000, e = +10 000.
        g.on_ack(1, 1_000, 20_000, 10_000);
        // The sentinel batch: matched by echo, but excluded.
        g.on_ack(1, 2_000, 20_000, 10_000);
        // An echo that keys nothing: a no-op, never a panic.
        g.on_ack(1, 999_999, 20_000, 10_000);
        g.on_ack(7, 1_000, 20_000, 10_000);
        let l = g.line();
        assert!(l.contains("p1:n=1/2"), "only the predicted batch is a sample: {l}");
        assert!(l.contains("e_mx=10000"), "{l}");
        assert!(l.contains("late=1.0000"), "the realized RTT exceeded the prediction: {l}");
    }

    /// The receiver's lateness is offset-free: an arbitrary constant clock
    /// skew between the two ends must not move `ℓ` at all.
    #[test]
    fn receiver_lateness_is_invariant_to_the_clock_offset() {
        let read = |offset: i64| {
            let mut g = RecvEta::default();
            for (send, owd, eta) in
                [(0u64, 10_000i64, 8_000u32), (1_000, 12_000, 8_000), (2_000, 11_000, 8_000)]
            {
                let arr = (send as i64 + owd + offset) as u64;
                g.observe(1, send, arr, eta, 10_000, SrttSource::Wire);
            }
            g.line()
        };
        let a = read(0);
        let b = read(5_000_000);
        // The whole per-path slot is identical under a 5 s offset.
        let slot = |s: &str| s[s.find(" p1:").unwrap()..].to_string();
        assert_eq!(slot(&a), slot(&b), "a constant clock offset moved ℓ:\n{a}\n{b}");
        // d = owd − eta ⇒ 2000, 4000, 3000; min 2000 ⇒ ℓ = 0, 2000, 1000.
        assert!(a.contains("l_mx=2000"), "{a}");
        assert!(a.contains("p1:n=3 bind=0.0000"), "{a}");
    }

    /// The 0 sentinel is counted and skipped — an absent prediction and a
    /// zero lateness are different readings.
    #[test]
    fn receiver_counts_the_sentinel_as_bind_and_never_as_a_sample() {
        let mut g = RecvEta::default();
        assert!(!g.is_receiver_site());
        g.observe(1, 0, 10_000, 0, 10_000, SrttSource::Echo);
        g.observe(1, 0, 10_000, 8_000, 10_000, SrttSource::Echo);
        assert!(g.is_receiver_site());
        let l = g.line();
        assert!(l.starts_with("[ETA] site=receiver n=2"), "{l}");
        assert!(l.contains("p1:n=1 bind=0.5000"), "{l}");
        assert!(l.contains("srtt_src=echo"), "{l}");
        // A path with nothing but sentinels renders `-` on every quantile.
        let mut e = RecvEta::default();
        e.observe(3, 0, 1, 0, 0, SrttSource::Wire);
        let el = e.line();
        assert!(el.contains("p3:n=0 bind=1.0000 tau_us=0 srtt_src=wire"), "{el}");
        assert!(el.contains("l_p50=- l_p90=- l_p95=- l_p99=- l_mx=- sig_us=-/n0"), "{el}");
    }
}

/// Golden text: the printed lines are scraped by `tools/l1`, so the shared
/// formatting helpers must leave them byte-identical.
#[cfg(test)]
mod golden_text {
    use super::*;

    #[test]
    fn eta_lines_are_byte_stable() {
        let mut s = SenderEta::default();
        s.stamp(0, 1_000, 500);
        s.stamp(0, 2_000, 700);
        s.stamp(1, 3_000, 0);
        s.add_place_bind(1, 2, 10);
        s.add_place_wire(1, 4, 2, 1);
        s.on_ack_at(0, 1_000, 900, 200, Instant::now());
        s.on_ack_at(0, 2_000, 600, 200, Instant::now());
        assert_eq!(s.line(), "[ETA] site=sender fhat_us=3000 n=3 zero=0.3333 place_n=10 cold_r=0.1000 cold_ge=0.2000 ref_fl=0.5000 w_cold=0.2500 w_n=4 w_calls=2 stall=- stall_mean_us=- p0:n=2/2 drop=0 tau_us=200 e_p50=192 e_p90=288 e_p99=288 e_mx=300 late=0.5000 sig_us=-/n0 p1:n=0/1 drop=0 tau_us=0 e_p50=- e_p90=- e_p99=- e_mx=- late=- sig_us=-/n0");
        assert_eq!(SenderEta::default().line(), "[ETA] site=sender fhat_us=0 n=0 zero=- place_n=0 cold_r=- cold_ge=- ref_fl=- w_cold=- w_n=0 w_calls=0 stall=- stall_mean_us=-");
        let mut r = RecvEta::default();
        r.observe(0, 100, 1_000, 500, 2_000, SrttSource::Echo);
        r.observe(0, 200, 1_900, 500, 2_000, SrttSource::Echo);
        r.observe(1, 300, 2_000, 0, 0, SrttSource::Wire);
        assert_eq!(r.line(), "[ETA] site=receiver n=3 p0:n=2 bind=0.0000 tau_us=2000 srtt_src=echo l_p50=0 l_p90=768 l_p95=768 l_p99=768 l_mx=800 sig_us=-/n0 minrst=1 p1:n=0 bind=1.0000 tau_us=0 srtt_src=wire l_p50=- l_p90=- l_p95=- l_p99=- l_mx=- sig_us=-/n0 minrst=0");
        assert_eq!(RecvEta::default().line(), "[ETA] site=receiver n=0");
    }
}

#[cfg(test)]
mod send_book_tests {
    use super::*;
    use rand_chacha::rand_core::{RngCore, SeedableRng};
    use rand_chacha::ChaCha8Rng;
    use std::collections::HashMap;

    /// The book this deque replaced (`HashMap` + eviction FIFO), kept as the
    /// reference the sorted deque is differenced against.
    #[derive(Default)]
    struct RefBook {
        book: HashMap<u64, u32>,
        order: VecDeque<u64>,
    }

    impl RefBook {
        fn insert(&mut self, ts: u64, eta: u32) -> u64 {
            let mut dropped = 0;
            if self.book.insert(ts, eta).is_none() {
                self.order.push_back(ts);
            }
            while self.order.len() > SEND_BOOK_MAX {
                if let Some(old) = self.order.pop_front() {
                    if self.book.remove(&old).is_some() {
                        dropped += 1;
                    }
                }
            }
            dropped
        }
    }

    /// Random scripts of non-decreasing stamps (repeats included), acks that
    /// lag by a random amount (some for keys never stamped, some twice) and
    /// long enough for the bound to bind: every ack answer and every eviction
    /// count equals the old book's, and the live count stays under the bound.
    #[test]
    fn the_sorted_deque_matches_the_hash_book_it_replaced() {
        for seed in 0..10u64 {
            let mut rng = ChaCha8Rng::seed_from_u64(seed);
            let (mut new, mut old) = (SendBook::default(), RefBook::default());
            let (mut dn, mut dr) = (0u64, 0u64);
            let mut ts = 1_000u64;
            let mut sent: Vec<u64> = Vec::new();
            for step in 0..60_000u32 {
                if rng.next_u32() % 5 != 0 {
                    ts += (rng.next_u32() % 3) as u64;
                    let eta = rng.next_u32() % 1000;
                    dn += new.insert(ts, eta);
                    dr += old.insert(ts, eta);
                    sent.push(ts);
                } else if !sent.is_empty() {
                    // Mostly near the oldest outstanding, sometimes anywhere.
                    let n = sent.len();
                    let back = if rng.next_u32() % 4 == 0 {
                        (rng.next_u32() as usize) % n
                    } else {
                        (n - 1).min(((rng.next_u32() % 9000) as usize).min(n - 1))
                    };
                    let key = if rng.next_u32() % 50 == 0 { ts + 77 } else { sent[n - 1 - back] };
                    assert_eq!(new.remove(key), old.book.remove(&key), "seed {seed} step {step}");
                }
                assert!(new.len() <= SEND_BOOK_MAX, "seed {seed} step {step}: book over its bound");
            }
            assert_eq!(dn, dr, "seed {seed}: evictions");
            assert!(dn > 0, "seed {seed}: the bound must have bound");
            assert_eq!(new.len(), old.book.len(), "seed {seed}: records held");
        }
    }

    /// An out-of-order stamp is found by its key and acks out of order too.
    #[test]
    fn an_out_of_order_stamp_is_still_matched() {
        let mut b = SendBook::default();
        for t in [10u64, 30, 20, 40, 25] {
            assert_eq!(b.insert(t, t as u32), 0);
        }
        for t in [25u64, 10, 40, 20, 30] {
            assert_eq!(b.remove(t), Some(t as u32));
            assert_eq!(b.remove(t), None);
        }
        assert_eq!(b.len(), 0);
    }
}
