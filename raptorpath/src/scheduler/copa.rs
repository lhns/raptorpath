//! Copa-lite congestion control: the δ price, the delay/jitter/anchor
//! constants and `CopaState` with its rate/RTT samplers; re-exported from
//! `scheduler`.

use super::*;

/// Copa congestion control parameter: target queue depth.
/// d_copa = 0.5 targets ~2 packets of queue (paper §8.2).
/// Units: 1/symbols — rate = 1/(d_copa [1/sym] × dq [s]) is symbols/second.
pub(crate) const COPA_DELTA: f64 = 0.5;

/// Hint→δ mapping (paper §8.2): Copa's utility is
/// U = log(throughput) − δ·log(delay), so δ is the marginal latency price.
/// The protocol hint already declares exactly one price ratio — the
/// tail-loss-target scale ζ (`ProtocolHint::tail_loss_scale`, Realtime 0.01
/// / Auto 1 / Bulk 100: Realtime prices lateness 100× dearer, Bulk 100×
/// cheaper). Anchoring Auto at the Copa-paper default δ = 0.5 gives the
/// continuous, constant-free mapping
///
/// ```text
///   δ(hint) = COPA_DELTA / ζ(hint)   ∈ {50 (Realtime), 0.5 (Auto),
///                                        0.005 (Bulk)}
/// ```
///
/// Equilibrium standing queue = 1/δ packets (rate = 1/(δ·d_q) at the
/// bottleneck rate μ ⇒ q = 1/δ), i.e. d_q* = 1/(δ·μ): Bulk tolerates 200
/// symbols of queue (≈19 ms at 10.4 k sym/s), Realtime targets an
/// essentially empty queue (jitter headroom governs), Auto reproduces the
/// classic δ = 0.5 two-packet target.
///
/// The map lives once, here, and is read through [`crate::net::delta_price`]
/// — the one place a hint names a δ (paper §4.1).
pub(crate) fn hint_delta_price(hint: ProtocolHint) -> f64 {
    COPA_DELTA / hint.tail_loss_scale()
}

/// Floor on the queuing-delay estimate dq, in seconds (0.1 ms).
///
/// Two jobs, both continuity guards (no branch cliffs):
///   - The Copa target `srtt/(δ·dq)` divides by dq; on a LAN where a sample
///     can equal the floor exactly, dq → 0 would explode the target to infinity.
///   - The backoff threshold (queue_mult − 1) × floor collapses toward 0 on
///     sub-millisecond-RTT links; flooring both dq and the threshold at the
///     same 0.1 ms means jitter at the clamp boundary cannot trigger a
///     spurious backoff (dq == threshold is not > threshold).
pub(crate) const DQ_FLOOR_SECS: f64 = 1e-4;

/// Jitter headroom multiplier k in the backoff threshold
/// (queue_mult − 1) × floor + k × jitter_est (paper §8.2, jitter-adjusted
/// queue target).
///
/// A queue target alone assumes path jitter ≪ the target. Real links
/// violate that: with a 10 ms floor and ±3 ms/direction jitter the Bulk
/// threshold is 2.5 ms while a typical RTT sample sits ~6 ms above the
/// floor, so the windowed-min queue signal measures jitter, not queue, and
/// every per-SRTT update buys a ×0.92 backoff (cwnd pinned near the floor).
/// Widening the threshold by k×jitter makes the comparison read "queue
/// above target and above what jitter alone explains". k = 2 puts the
/// false-backoff rate for a min-of-N window
/// at the few-percent level for the N ≈ 4-30 ACK batches an SRTT holds,
/// while a genuine standing queue (which shifts all samples, leaving
/// the consecutive-difference jitter estimate unchanged) still crosses
/// the widened threshold within a few updates. Continuity: jitter → 0
/// recovers the plain queue-target threshold exactly.
pub(crate) const JITTER_HEADROOM: f64 = 2.0;
/// EWMA gain for the consecutive-difference jitter estimator (RFC
/// 3550-style interarrival jitter, gain 1/8 rather than 1/16: the ramp
/// fast-exit consults the threshold from the first ACKs on, so the
/// estimate must converge within tens of samples).
pub(crate) const JITTER_GAIN: f64 = 0.125;

/// EWMA gain for the `rvar_us=` candidate dispersion gauge — RFC 6298 §2's
/// own `β`: `RTTVAR ← (1 − β)·RTTVAR + β·|SRTT − R'|`, β = 1/4, verbatim
/// (inherited by RFC 8985 §6.2 for RACK). Cited, never fitted; the shipped
/// `rtt_var_sq` EWMA uses the identical gain on the second moment.
pub(crate) const SIGMA_CAND_RVAR_GAIN: f64 = 0.25;

/// Window length `L` for the two window-class candidate dispersion gauges
/// (`qsp_us=`, `msd_us=`) — the count of most-recent raw RTT samples held.
///
/// The shipped `sig_us` EWMA at β = 1/4 has an effective memory of
/// `N_eff = (2 − β)/β = 7 samples` no matter what its `n` reads: `n` counts
/// how long the gauge has been fed, not what is in the reading. 256 is 36×
/// that memory, separating the memory axis from the functional axis by more
/// than an order of magnitude, and the `P90` these gauges take rests on
/// `L·(1 − 0.90) = 25.6` order statistics, clearing the standard ≥ 10 by
/// 2.6×.
///
/// Resource bound, stated outside the law: 256 × 4 B = 1 KiB per path, and
/// the sort that reads it is `O(L log L)` at the `[DIAG]` cadence only — the
/// feed site stays `O(1)`.
pub(crate) const SIGMA_CAND_WINDOW: usize = 256;

/// Band width `c` for the fixed-time-lag dispersion gauge `tlag_us=`
/// (paper §7.4): a pair is admitted iff its lag falls in `[τ, c·τ]`.
///
/// A declared resource bound, not a fitted constant, and it does not change
/// the estimand, which is pinned by the band's position at `τ = RTprop`. One
/// octave is the standard dyadic binning of a structure function: at 581
/// samples/s against `RTprop ≈ 38 ms` the band `[38, 76] ms` is 22 spacings
/// wide, so a partner exists for essentially every anchor; at 23.9 samples/s
/// (41.8 ms spacing) exactly one spacing fits, the boundary case the `n`
/// column exists for.
pub(crate) const SIGMA_TLAG_BAND_C: u32 = 2;

/// Decimation factor `m` for `tlag_us=`: a sample enters the gauge's ring only
/// if `τ/m` has elapsed since the last admitted one.
///
/// A declared resource bound, and a memory measure rather than a filter: it
/// caps the ring's sample rate at `m/τ` regardless of the ack rate, so a
/// `SIGMA_CAND_WINDOW`-deep ring spans `256·τ/8 = 32·τ` at every leg.
/// Without it the ring at a 20 kHz sender leg would span 12.8 ms — far less
/// than one `RTprop` — the band `[τ, 2τ]` would contain no pairs at all, and
/// the gauge would render `-` at exactly the legs it is built for.
///
/// It does not change the estimand: rate invariance comes from selecting
/// pairs by elapsed time, and any fixed `m` yields it. `m` sets only
/// the resolution of the realized lag inside the band — `τ/8`, i.e. 12.5 % of
/// `τ`.
pub(crate) const SIGMA_TLAG_DECIM_M: u32 = 8;

/// Quantile of the per-update window-min history used as the queue floor
/// (jitter-robust queue floor).
///
/// The queuing-delay signal compares a min-of-N statistic (N ≈ the ACK
/// samples in one SRTT window) against the propagation floor, a
/// min-of-thousands over 10s. On a jittery link those are different
/// statistics: the 10s floor can sit ~5 ms below a typical window min,
/// a permanent apparent dq with an empty queue (and correlated jitter
/// defeats the consecutive-difference jitter estimate). Comparing the
/// window min against a low quantile of its own recent distribution is
/// self-calibrating
/// under any jitter correlation structure: queue-free windows sit near
/// their own P10 by construction, while a genuine standing queue
/// shifts every window min up within one SRTT and the 10s-window
/// quantile lags behind — the signal survives. On a clean link every
/// window min equals the floor, the quantile equals the floor, and
/// the plain queue-target semantics are recovered exactly.
pub(crate) const QUEUE_FLOOR_QUANTILE: f64 = 0.10;

/// Startup ramp: multiplicative growth factor per window update, until the
/// first backoff (cwnd = cwnd × 1.5 + 1).
pub(crate) const RAMP_GAIN: f64 = 1.5;
/// Steady state: additive increase per window update (symbols).
pub(crate) const ADDITIVE_STEP: f64 = 2.0;
/// Backoff: multiplicative decrease when the windowed min RTT exceeds the
/// hint-coupled queue target.
pub(crate) const BACKOFF_MULT: f64 = 0.92;
/// SRTT assumed before the first RTT sample arrives (update cadence only).
pub(crate) const DEFAULT_SRTT: Duration = Duration::from_millis(50);

// --- BtlBw-anchored recovery (paper §8.3) ---
//
// The additive +2/SRTT recovery after a delay backoff crawls: from a
// ×0.92 trough it takes dozens of SRTTs to re-fill the pipe, so cwnd sits
// well below BDP. We
// already maintain a delivery-rate max-filter (`max_bw`) and a 10s min-RTT
// (`min_rtt`); their product is a BtlBw×RTprop = BDP estimate. Use it to
// (a) pull post-backoff recovery toward BDP proportionally (decaying to
// the gentle +2 probe as cwnd → BDP) and (b) floor cwnd at the estimate so
// a backoff (or a jitter false-positive) cannot crawl cwnd below the pipe.
//
// `max_bw` is a windowed max of coarse ACK-batch delivery rates — no
// per-packet sampling and no app-limited detection (BBR discards
// app-limited samples precisely because they underestimate BtlBw). For a
// warm-up-limited transfer the estimate reads low exactly when we would
// want it high. So the anchor is used only to raise cwnd — a recovery
// target and a floor, never a cap. A stale/under-
// estimated BtlBw can then only fail to help; it can never suppress cwnd.

/// Minimum delivery-rate samples in the 10s window before the BtlBw anchor
/// is trusted. A handful of coarse samples is too noisy to floor cwnd on.
///
/// Public because the store-cap bootstrap floor is derived from it
/// (`net::sender_policy::STORE_CAP_FLOOR`, paper §6.2): the floor's job is to
/// keep enough outstanding that this gate can close, and the number of
/// samples the gate wants is this constant.
pub const ANCHOR_MIN_SAMPLES: usize = 8;
/// cwnd_gain on the BtlBw×RTprop BDP estimate for the post-backoff recovery
/// target. 1.0 = aim to re-fill exactly the pipe; the gentle +2 probe (and
/// the hint-coupled queue target) still governs the standing queue above
/// BDP, so this is not BBR's cwnd_gain=2 (which deliberately buffers 1×BDP).
pub(crate) const ANCHOR_RECOVERY_GAIN: f64 = 1.0;
/// Proportional pull toward the recovery target per SRTT update: the
/// increment is max(ADDITIVE_STEP, α·(target − cwnd)). Continuous and
/// self-decaying — at α=0.25 a trough at 0.5×BDP closes ~90% of the gap in
/// ~8 SRTTs (vs ~40 SRTTs for +2), and the term vanishes into +2 as
/// cwnd → target (no discrete phase, no cliff).
pub(crate) const ANCHOR_PULL_ALPHA: f64 = 0.25;
/// cwnd floor as a multiple of the BtlBw×RTprop estimate. cwnd is never
/// driven below this once the anchor is established (floor, not cap).
///
/// 0.85, not 1.0: a floor at the full BDP estimate pins cwnd there even
/// when the delay signal reports queue-above-target, so the floor maintains
/// a standing queue the backoff can no longer drain. Flooring at 0.85×BDP
/// keeps cwnd off the 8-symbol collapse while leaving the delay
/// backoff ~15% of authority around BDP to drain a genuine queue; the
/// recovery pull (gain 1.0) still re-fills toward full BDP each clean
/// update, so cwnd oscillates just under the pipe rather than sitting in
/// standing bufferbloat. Because `max_bw` also underestimates during
/// warm-up, the realized floor sits further below true BDP — the safety
/// (see the risk note above).
pub(crate) const ANCHOR_FLOOR_GAIN: f64 = 0.85;

/// Floor on the in_flight expiry horizon (see `PathState::expire_in_flight`).
/// max(4×SRTT, this): stranded budget (lost best-effort ACK datagrams)
/// releases within ~a quarter second instead of jamming the TUN gate until
/// the (since deleted) leak-guard decay. The 4 and this floor have no
/// provenance (ledger E15, paper §5.7): recorded debt, bind-gauged as
/// `[DIAG]` `swp=`.
pub(crate) const IN_FLIGHT_EXPIRY_MIN: Duration = Duration::from_millis(250);

/// The legacy law's queue-target multiplier (paper §8.2, owner decision 10):
///
/// ```text
///   m_q(δ) = 1 + q(δ)        q = the store cap's CoDel setpoint (§6.1)
/// ```
///
/// The standing queue may raise the windowed min RTT to queue_floor × m_q
/// before Copa-lite backs off. `delta` is the contract δ
/// ([`crate::net::delta_price`]), so `RWM_DELTA` moves it and `RWM_COPA_DELTA`
/// (Copa's own δ) does not. Continuous and non-increasing in δ, no hint read:
/// Bulk 1.10, Auto 1 + 1/15, Realtime 1.05.
pub(crate) fn queue_target_mult(delta: f64) -> f64 {
    1.0 + crate::net::codel_setpoint_q(crate::net::delta_budget_b_of(delta))
}

/// Sliding window entry for bandwidth/RTT tracking.
#[derive(Clone, Debug)]
pub(crate) struct BwSample {
    /// Delivery rate in symbols per second.
    pub(crate) delivery_rate: f64,
    /// Timestamp when this sample was taken.
    timestamp: Instant,
}

#[derive(Clone, Debug)]
pub(crate) struct RttSample {
    rtt: Duration,
    timestamp: Instant,
}

/// Copa-lite delay-based congestion control state.
///
/// Copa (Arun & Balakrishnan, NSDI 2018), simplified to the semantics the
/// L0 gate suite pins (`tests/gate_suite.rs`):
///
///   - Propagation floor: min RTT sample over a sliding ~10s window
///     (windowed rather than lifetime so a route change re-learns within one
///     window).
///   - Queuing-delay signal: min RTT sample since the last cwnd update.
///   - Two-speed ramp: ×1.5+1 per update until first backoff, then +2/×0.92.
///   - Backoff when the windowed min exceeds the hint-coupled queue target
///     floor × queue_mult.
///
/// Key properties:
///   - No phases (no Startup/ProbeBw/ProbeRtt state machine)
///   - Natural rate oscillation drains queues without explicit probe phase
///   - Compatible with taper function (no FEC protection gaps)
///   - Delay-based: loss + stable RTT = channel loss (ignore)
///
/// See paper §8.
#[derive(Debug)]
pub struct CopaState {
    /// Sliding window of bandwidth samples (symbols/sec).
    pub(crate) bw_samples: VecDeque<BwSample>,
    /// Monotonic (non-increasing) max-deque maintained beside `bw_samples` —
    /// the mirror of the `rtt_samples` min-deque, on the max statistic. Fed
    /// and evicted in lockstep with `bw_samples` (`bw_push_sample` /
    /// `bw_evict_before`), so its front is always the full-window fold's
    /// value (unit-pinned); `max_bw` reads it (O(1) amortized).
    pub(crate) bw_mono: VecDeque<BwSample>,
    /// Sliding window of RTT samples.
    rtt_samples: VecDeque<RttSample>,
    /// How long to keep samples in sliding windows (10s).
    window_duration: Duration,
    /// Minimum RTT in the sliding window = estimated propagation floor.
    pub(crate) min_rtt: Option<Duration>,
    /// Maximum delivery rate seen in the current window.
    pub(crate) max_bw: f64,
    /// Smoothed RTT (EWMA 7/8 old + 1/8 new) — pacing-rate denominator and
    /// cwnd-update cadence.
    pub(crate) srtt: Option<Duration>,
    /// Minimum RTT sample since the last cwnd update — the queuing-delay
    /// signal (windowed min, not an EWMA; see module docs).
    min_rtt_since_update: Option<Duration>,
    /// Consecutive-difference jitter estimate (seconds): EWMA of
    /// |rtt_i − rtt_{i−1}| at gain 1/8 (RFC 3550-style). Shift-robust by
    /// construction — a standing queue shifts all samples and leaves the
    /// consecutive differences at jitter scale, so this measures jitter,
    /// never queue. Widens the backoff threshold (JITTER_HEADROOM).
    pub(crate) jitter_est: f64,
    /// EWMA of the squared deviation from the smoothed RTT (seconds²) —
    /// `var = (1−β)·var + β·(rtt − srtt)²` at RFC 6298 §2's own smoothing
    /// gain `β = 1/4`, the gain that RFC uses for exactly this job on the
    /// first absolute moment (`RTTVAR = (1−β)·RTTVAR + β·|SRTT − R'|`).
    ///
    /// Exists for the derived recovery clock (paper §7.4), which needs a
    /// genuine second moment: Cantelli's distribution-free bound is stated in
    /// σ, and the other dispersion signals are mean-absolute statistics
    /// (`jitter_est` on consecutive differences, the estimator's RFC 3550
    /// interarrival jitter). Converting either to σ requires assuming a
    /// distribution, which would turn the clock's distribution-free guarantee
    /// into a fitted coefficient.
    ///
    /// Observation only: read by the `[DIAG] sig_us=` and `[QCLK]` gauges.
    pub(crate) rtt_var_sq: f64,
    /// How many samples have been folded into `rtt_var_sq` — the EWMA's own
    /// warm-up denominator, and the honest half of the `sig_us=` gauge.
    ///
    /// `ANCHOR_MIN_SAMPLES` gates the delivered-rate anchor (`bw_samples`),
    /// not this statistic, which is available from the first sample that has
    /// an `srtt` to deviate from. But it is not trustworthy from the first
    /// sample: the EWMA is seeded at 0 and runs at RFC 6298's β = 1/4, so it
    /// carries ≈ 0.75^n of its seed after n samples — 24 % at n = 5, 10 % at
    /// n = 8, 1 % at n = 16. A σ read at n = 2 is biased low by roughly half.
    ///
    /// So the count is reported alongside σ rather than used to gate it (`n`
    /// in `sig_us=<µs>/n<count>`). Emitting only-when-valid would require a
    /// threshold on n, and a threshold that selects whether a gauge exists is
    /// the same defect as a threshold that selects a law: the reader could not
    /// tell "σ suppressed" from "path never sampled". The parser gets the
    /// number and the evidence about it, and decides.
    pub(crate) rtt_var_n: u64,
    /// Candidate 2 — the `rvar_us=` gauge. RFC 6298 §2's `RTTVAR`, the
    /// mean-deviation EWMA: `rvar ← (1−β)·rvar + β·|rtt − srtt|` at the RFC's
    /// own β = 1/4 (`SIGMA_CAND_RVAR_GAIN`).
    ///
    /// It is the shipped `rtt_var_sq` with the square removed and nothing else
    /// changed — same feed site, same β, same lagging `srtt` reference, same
    /// 7-sample memory: the controlled comparison that isolates outlier
    /// leverage. If `rvar`'s dispersion lands near `√(dispersion of sig_us)`,
    /// the square is the culprit; if it stays near `sig_us`'s, the memory or
    /// the reference is.
    ///
    /// Observation only: read by nothing but `[DIAG]`.
    pub(crate) rtt_mdev: f64,
    /// Samples folded into [`CopaState::rtt_mdev`] — its warm-up denominator,
    /// on the line beside it. EWMA-class, so its warm-up `n_warm` is 16
    /// (`0.75^16` = 1.00 % seed retention), the same as `rtt_var_n`'s.
    pub(crate) rtt_mdev_n: u64,
    /// The raw RTT series, last `SIGMA_CAND_WINDOW` samples, µs, FIFO.
    /// Feeds candidates 1 (`qsp_us`) and 3 (`msd_us`).
    ///
    /// This cannot reuse `rtt_samples`: that deque is monotonic — it pops
    /// from the back on every sample that is not larger than the incoming one,
    /// because it serves a windowed minimum in O(1) — so it holds a lower
    /// envelope of the series, and a dispersion taken over an envelope would
    /// read the drift and not the spread. This is a plain FIFO in arrival
    /// order, which is also what makes candidate 3's successive differences
    /// meaningful.
    pub(crate) rtt_win: VecDeque<u32>,
    /// The timestamped, time-decimated RTT series for candidate 4
    /// (`tlag_us=`): `(arrival instant, rtt µs)`, ascending in time, at most
    /// `SIGMA_CAND_WINDOW` entries.
    ///
    /// This cannot reuse `rtt_win`: that FIFO carries no timestamps, so a lag
    /// can only be counted in samples there, and a lag-1 successive difference
    /// estimates the structure function `V` at whatever the inter-sample
    /// spacing happens to be — set by the ack rate rather than by the link.
    /// Nor `rtt_samples`, which holds a lower envelope, not the series.
    ///
    /// Entries are admitted at most one per `RTprop / SIGMA_TLAG_DECIM_M`, so
    /// the ring spans `32 · RTprop` at every sample rate (see the const doc).
    /// Fed unconditionally; read by nothing but `[DIAG]`.
    pub(crate) rtt_tlag: VecDeque<(Instant, u32)>,
    /// Previous raw RTT sample (for the consecutive difference).
    prev_rtt_sample: Option<Duration>,
    /// Per-update window-min history over the sliding window: the queue
    /// floor is a low quantile of these (QUEUE_FLOOR_QUANTILE) — the same
    /// statistic as the queue signal itself, so jitter cannot open a
    /// permanent gap between signal and floor (see const docs).
    win_min_history: VecDeque<(Instant, Duration)>,
    /// RTT samples recorded since the last cwnd update — evidence count
    /// for the ramp fast-exit (a min over ≥3 samples; a min-of-1 is just
    /// one jittery sample and fires false ramp exits).
    pub(crate) samples_since_update: u32,
    /// Window-level jitter estimate (seconds): EWMA (gain 1/4) of
    /// |win_min_i − win_min_{i−1}| between consecutive cwnd updates.
    /// Under correlated jitter the raw-sample consecutive differences
    /// collapse while the window min wanders by several ms per update; this
    /// estimator sees that amplitude and stays shift-robust (a standing queue
    /// is one transition sample).
    pub(crate) win_jitter_est: f64,
    /// Previous update's window min (for the window-level difference).
    prev_win_min: Option<Duration>,
    /// True until the first congestion backoff (multiplicative ramp phase).
    pub(crate) ramping: bool,
    /// Hint-coupled queue-target multiplier: 1.08/1.125/1.25.
    pub(crate) queue_mult: f64,
    /// When the cwnd was last updated (updates run once per SRTT).
    last_cwnd_update: Instant,
    /// Delivered symbols counter for delivery rate calculation.
    delivered: u64,
    /// Timestamp of last delivery measurement.
    last_delivered_time: Instant,
    /// Delivered count at last measurement.
    last_delivered: u64,
    /// RWM_RS_TRACE: print each ack-interval rate sample above the given
    /// symbols/s threshold — the over-read forensics instrument.
    /// 0 = off (default, no cost on the sample path).
    rs_trace_thresh: f64,
    /// DIAG label for the RSTRACE prints: the owning path's id (u32::MAX
    /// until the owner stamps it). Never read by any control decision.
    pub(crate) rs_trace_path: u32,
    /// Injectable clock for time queries.
    clock: Arc<dyn Clock>,
}

impl CopaState {
    pub(crate) fn new(clock: Arc<dyn Clock>, hint: ProtocolHint) -> Self {
        let now = clock.now();
        Self {
            bw_samples: VecDeque::new(),
            bw_mono: VecDeque::new(),
            rtt_var_sq: 0.0,
            rtt_var_n: 0,
            rtt_mdev: 0.0,
            rtt_mdev_n: 0,
            rtt_win: VecDeque::with_capacity(SIGMA_CAND_WINDOW),
            rtt_tlag: VecDeque::with_capacity(SIGMA_CAND_WINDOW),
            rtt_samples: VecDeque::new(),
            window_duration: Duration::from_secs(10),
            min_rtt: None,
            max_bw: 0.0,
            srtt: None,
            min_rtt_since_update: None,
            jitter_est: 0.0,
            prev_rtt_sample: None,
            win_min_history: VecDeque::new(),
            samples_since_update: 0,
            win_jitter_est: 0.0,
            prev_win_min: None,
            ramping: true,
            queue_mult: queue_target_mult(crate::net::delta_price(hint)),
            delivered: 0,
            last_delivered_time: now,
            last_delivered: 0,
            rs_trace_thresh: crate::gates::get().rs_trace,
            rs_trace_path: u32::MAX,
            last_cwnd_update: now,
            clock,
        }
    }

    /// Admit one bandwidth sample into the sliding window: `bw_samples` gets
    /// it verbatim (its length is the anchor-establishment gate —
    /// `ANCHOR_MIN_SAMPLES` — and must not change meaning), and the
    /// monotonic max-deque `bw_mono` gets it with dominated-candidate
    /// eviction: a sample that is older and no
    /// larger than the new one can never again be the windowed max — any
    /// front-eviction cutoff that spares it spares the newer, larger sample
    /// too — so after eviction the mono deque is strictly decreasing
    /// front→back with increasing timestamps, and its front equals the
    /// full-window fold over `bw_samples` at all times (unit-pinned by
    /// `bw_mono_front_equals_full_window_fold`).
    fn bw_push_sample(&mut self, now: Instant, rate: f64) {
        self.bw_samples.push_back(BwSample {
            delivery_rate: rate,
            timestamp: now,
        });
        while self
            .bw_mono
            .back()
            .is_some_and(|s| s.delivery_rate <= rate)
        {
            self.bw_mono.pop_back();
        }
        self.bw_mono.push_back(BwSample {
            delivery_rate: rate,
            timestamp: now,
        });
    }

    /// Evict bandwidth samples older than `cutoff` from both windows (the
    /// two structures see identical push and eviction sequences — that
    /// lockstep is what makes front == fold an invariant rather than a
    /// coincidence). Called with the 10 s cutoff from
    /// `expire_old_samples`, exactly where `bw_samples` is evicted.
    fn bw_evict_before(&mut self, cutoff: Instant) {
        while self.bw_samples.front().is_some_and(|s| s.timestamp < cutoff) {
            self.bw_samples.pop_front();
        }
        while self.bw_mono.front().is_some_and(|s| s.timestamp < cutoff) {
            self.bw_mono.pop_front();
        }
    }

    /// Recompute `max_bw` after a push/evict: the mono deque's front (O(1)
    /// amortized), the same value as the full-window fold.
    fn bw_refresh_max(&mut self) {
        self.max_bw = self.bw_mono.front().map_or(0.0, |s| s.delivery_rate);
    }

    /// The full-window fold, unconditionally — the equivalence
    /// oracle for `bw_mono` (test-only).
    #[cfg(test)]
    pub(crate) fn bw_fold(&self) -> f64 {
        self.bw_samples
            .iter()
            .map(|s| s.delivery_rate)
            .fold(0.0f64, f64::max)
    }

    /// Record delivery of `count` symbols.  Returns the computed delivery rate.
    pub(crate) fn record_delivery(&mut self, count: u32) -> f64 {
        self.delivered += count as u64;
        let now = self.clock.now();
        let elapsed = now.duration_since(self.last_delivered_time).as_secs_f64();

        // Need at least 1ms of elapsed time to compute a meaningful rate
        if elapsed < 0.001 {
            // Ack-cadence gauge (`RWM_ACKDIAG`, net/ackdiag.rs): a rejected
            // sample. It carries no rate (the filter is untouched)
            // but its `count` did arrive, so it feeds the over-read
            // denominator: the normalizer must see every delivered symbol the
            // sampler saw, or x is inflated by the rejection rate.
            if let Some(g) = crate::net::ackdiag::gauge() {
                g.note_rate_sample(self.rs_trace_path, count, 0.0, false);
            }
            return self.max_bw;
        }

        let delta_delivered = self.delivered - self.last_delivered;
        let rate = delta_delivered as f64 / elapsed;

        self.last_delivered_time = now;
        self.last_delivered = self.delivered;

        if self.rs_trace_thresh > 0.0 && rate >= self.rs_trace_thresh {
            crate::readout!(
                "[RSTRACE-LEGACY] path={} rate={:.0} delta={} elapsed_ms={:.2} max_bw={:.0}",
                self.rs_trace_path,
                rate,
                delta_delivered,
                elapsed * 1e3,
                self.max_bw,
            );
        }
        // Ack-cadence gauge (`RWM_ACKDIAG`, net/ackdiag.rs): an accepted
        // ack-interval sample, i.e. exactly one of the values the windowed max
        // below folds. The gauge normalizes it at print time by the window's
        // own long-run delivered rate to give the realized over-read x
        // directly (paper §2.7).
        if let Some(g) = crate::net::ackdiag::gauge() {
            g.note_rate_sample(self.rs_trace_path, count, rate, true);
        }
        // Add to sliding window
        self.bw_push_sample(now, rate);
        self.expire_old_samples(now);

        // Update max bandwidth
        self.bw_refresh_max();

        rate
    }

    /// Record an RTT sample: SRTT EWMA, 10s floor window, and the
    /// since-last-update min (queuing-delay signal).
    pub(crate) fn record_rtt(&mut self, rtt: Duration) {
        let now = self.clock.now();

        // SRTT EWMA (RFC 6298 weights).
        self.srtt = Some(match self.srtt {
            Some(s) => s.mul_f64(0.875) + rtt.mul_f64(0.125),
            None => rtt,
        });

        // Windowed min for the queuing-delay signal.
        self.min_rtt_since_update = Some(match self.min_rtt_since_update {
            Some(m) => m.min(rtt),
            None => rtt,
        });

        // Consecutive-difference jitter EWMA (shift-robust; see field doc).
        if let Some(prev) = self.prev_rtt_sample {
            let diff = if rtt > prev { rtt - prev } else { prev - rtt };
            self.jitter_est += (diff.as_secs_f64() - self.jitter_est) * JITTER_GAIN;
        }
        self.prev_rtt_sample = Some(rtt);
        self.samples_since_update += 1;

        // The derived clock's second moment, fed against the smoothed mean the
        // same way RFC 6298 §2 feeds RTTVAR and at the same β = 1/4. Fed
        // unconditionally; read by nothing on the default arm.
        if let Some(sr) = self.srtt {
            let dev = rtt.as_secs_f64() - sr.as_secs_f64();
            self.rtt_var_sq = 0.75 * self.rtt_var_sq + 0.25 * dev * dev;
            // Counted at the same site that feeds the EWMA, so the `[DIAG]`
            // `sig_us=<µs>/n<count>` gauge's denominator can never describe a
            // different sample set than its numerator.
            self.rtt_var_n += 1;
            // Candidate 2 (`rvar_us=`): RFC 6298 §2's mean deviation, fed at
            // the same site, from the same `dev`, at the same β. Identical to
            // the line above except that the deviation enters linearly instead
            // of squared, which makes the pair a decomposition. Read by nothing.
            self.rtt_mdev += (dev.abs() - self.rtt_mdev) * SIGMA_CAND_RVAR_GAIN;
            self.rtt_mdev_n += 1;
        }
        // Candidates 1 and 3 (`qsp_us=`, `msd_us=`): the raw series, FIFO,
        // last `SIGMA_CAND_WINDOW`. Fed unconditionally and without an `srtt`
        // precondition — neither gauge takes a deviation against a reference.
        // O(1): one push, at most one pop. Read by nothing.
        if self.rtt_win.len() == SIGMA_CAND_WINDOW {
            self.rtt_win.pop_front();
        }
        self.rtt_win
            .push_back((rtt.as_micros() as u64).min(u32::MAX as u64) as u32);
        // Windowed minimum via a monotonic (non-decreasing) deque — O(1)
        // amortised instead of an O(n) rescan of the 10 s sample history on
        // every sample (with thousands of RTT samples/s that rescan dominates
        // sender CPU). A new sample evicts every pending candidate whose RTT
        // is >= its own: those can never be the window minimum while this
        // newer, smaller-or-equal sample is in the window (and it expires
        // strictly later), so the deque stays non-decreasing front→back with
        // strictly increasing timestamps. The front is always the current
        // windowed min, and time-based expiry pops from the (oldest) front.
        while self.rtt_samples.back().is_some_and(|s| s.rtt >= rtt) {
            self.rtt_samples.pop_back();
        }
        self.rtt_samples.push_back(RttSample {
            rtt,
            timestamp: now,
        });
        self.expire_old_samples(now);
        self.min_rtt = self.rtt_samples.front().map(|s| s.rtt);

        // Candidate 4 (`tlag_us=`): the timestamped, time-decimated series.
        // Fed after `min_rtt` is refreshed above, so the admission spacing
        // uses the freshest `τ = RTprop` this sample can see.
        //
        // Admission is a spacing cap applied identically at every rate — not a
        // branch on the rate. As the arrival spacing rises through `τ/m` the
        // admitted stream passes continuously from decimated to pass-through.
        // With `τ` unavailable nothing is admitted, the pair set stays empty
        // and the gauge renders `-`: there is no fallback constant, which
        // would be a free constant with no provenance and a second code path.
        //
        // O(1): one `duration_since`, at most one push and one pop.
        if let Some(tau) = self.min_rtt {
            let spacing = tau / SIGMA_TLAG_DECIM_M;
            let admit = match self.rtt_tlag.back() {
                Some((t_last, _)) => now.duration_since(*t_last) >= spacing,
                None => true,
            };
            if admit {
                if self.rtt_tlag.len() == SIGMA_CAND_WINDOW {
                    self.rtt_tlag.pop_front();
                }
                self.rtt_tlag
                    .push_back((now, (rtt.as_micros() as u64).min(u32::MAX as u64) as u32));
            }
        }
    }

    /// Smoothed RTT, defaulting to 50ms before the first sample.
    fn srtt(&self) -> Duration {
        self.srtt.unwrap_or(DEFAULT_SRTT)
    }

    /// The queue floor: QUEUE_FLOOR_QUANTILE of the recent window-min
    /// history — the same min-of-N statistic as the queue signal itself
    /// (see const docs; falls back to the propagation floor before any
    /// history accumulates). Never below the propagation floor by
    /// construction (every window min is itself an RTT sample).
    fn queue_floor(&self) -> Option<Duration> {
        if self.win_min_history.is_empty() {
            return self.min_rtt;
        }
        let mut v: Vec<Duration> = self.win_min_history.iter().map(|&(_, d)| d).collect();
        let idx = (((v.len() - 1) as f64) * QUEUE_FLOOR_QUANTILE).round() as usize;
        let (_, nth, _) = v.select_nth_unstable(idx);
        Some(*nth)
    }

    /// Whether the standing-queue signal is above the hint-coupled target:
    /// windowed-min RTT − queue_floor (= dq, clamped ≥ 0.1ms) exceeds
    /// (queue_mult − 1) × queue_floor + k × jitter_est (also clamped
    /// ≥ 0.1ms).
    ///
    /// Equivalent to `min_rtt_win > floor × queue_mult` except for three
    /// continuity guards (all vanish on a clean link, where
    /// queue_floor == floor and jitter_est == 0):
    ///   - the dq clamp keeps sub-millisecond-RTT links from backing off
    ///     on sub-clamp noise (see DQ_FLOOR_SECS),
    ///   - the queue floor is a low quantile of the window-min history
    ///     rather than the extreme-value 10s min, so jitter cannot open a
    ///     permanent gap between signal and floor (QUEUE_FLOOR_QUANTILE), and
    ///   - the k × jitter_est term covers the residual within-window
    ///     spread at small sample counts (JITTER_HEADROOM).
    pub(crate) fn queue_above_target(&self, cwnd: u32) -> bool {
        let (Some(win_min), Some(floor)) = (self.min_rtt_since_update, self.queue_floor()) else {
            return false;
        };
        let floor_s = floor.as_secs_f64();
        let dq = (win_min.as_secs_f64() - floor_s).max(DQ_FLOOR_SECS);
        // Headroom covers whichever jitter evidence is larger: per-sample
        // (consecutive raw-sample differences) or per-window (consecutive
        // window-min differences) — under correlated jitter (a slow RTT
        // wave) only the window-level estimator sees the true amplitude
        // (raw diffs stay sub-ms while window mins wander several ms between
        // updates). Both are consecutive-difference EWMAs,
        // hence shift-robust: a standing queue contributes one transition
        // sample, not a persistent inflation, so congestion detection
        // survives (unlike a quantile-spread term, which a level shift
        // would inflate for a full window).
        let jitter = self.jitter_est.max(self.win_jitter_est);
        let dq_target = ((self.queue_mult - 1.0) * floor_s + JITTER_HEADROOM * jitter)
            .max(DQ_FLOOR_SECS);
        dq > dq_target
    }

    /// Whether a cwnd window update is due (once per SRTT).
    pub(crate) fn should_update(&self, now: Instant) -> bool {
        now.duration_since(self.last_cwnd_update) >= self.srtt()
    }

    /// Per-SRTT window update:
    ///   - windowed min above the queue target → backoff ×0.92, end ramp
    ///   - ramping → ×1.5 + 1
    ///   - steady state → +2
    /// Resets the queuing-delay window. Returns the new cwnd (unclamped
    /// against MIN/MAX — the caller clamps).
    pub(crate) fn update_cwnd(&mut self, cwnd: u32) -> u32 {
        let now = self.clock.now();
        self.last_cwnd_update = now;
        // No RTT samples since the last update → no signal, hold.
        let Some(win_min) = self.min_rtt_since_update else {
            return cwnd;
        };
        let above = self.queue_above_target(cwnd);
        tracing::debug!(
            cwnd,
            above,
            win_min_us = win_min.as_micros() as u64,
            floor_us = self.min_rtt.map(|d| d.as_micros() as u64),
            qfloor_us = self.queue_floor().map(|d| d.as_micros() as u64),
            jitter_us = (self.jitter_est * 1e6) as u64,
            win_jitter_us = (self.win_jitter_est * 1e6) as u64,
            srtt_us = self.srtt().as_micros() as u64,
            n_samples = self.samples_since_update,
            max_bw = self.max_bw as u64,
            bdp_anchor = self.bdp_anchor().map(|b| b.round() as u64),
            anchor_floor = self.anchor_floor(),
            "copa cwnd update"
        );
        // Record this window's min in the queue-floor history.
        self.win_min_history.push_back((now, win_min));
        let cutoff = now.checked_sub(self.window_duration).unwrap_or(now);
        while self.win_min_history.front().is_some_and(|&(t, _)| t < cutoff) {
            self.win_min_history.pop_front();
        }
        // Window-level consecutive-difference jitter (see field doc).
        if let Some(prev) = self.prev_win_min {
            let diff = if win_min > prev { win_min - prev } else { prev - win_min };
            self.win_jitter_est += (diff.as_secs_f64() - self.win_jitter_est) * 0.25;
        }
        self.prev_win_min = Some(win_min);
        self.min_rtt_since_update = None;
        self.samples_since_update = 0;
        let c = cwnd as f64;
        let next = if above {
            self.ramping = false;
            c * BACKOFF_MULT
        } else if self.ramping {
            c * RAMP_GAIN + 1.0
        } else {
            // Steady state: gentle additive probe, but when a trusted BtlBw
            // anchor says cwnd is below the BDP target (post-backoff trough),
            // pull toward it proportionally — a fast catch-up that decays
            // into the +2 probe as cwnd → target (paper §8.3). Only ever
            // raises the step above +2 (the anchor never suppresses).
            match self.bdp_anchor() {
                Some(bdp) => {
                    let target = ANCHOR_RECOVERY_GAIN * bdp;
                    if c < target {
                        c + (ANCHOR_PULL_ALPHA * (target - c)).max(ADDITIVE_STEP)
                    } else {
                        c + ADDITIVE_STEP
                    }
                }
                None => c + ADDITIVE_STEP,
            }
        };
        next.round() as u32
    }

    /// Immediate backoff (ramp fast-exit or decode-failure congestion):
    /// ×0.92, end the ramp, restart the update window.
    pub(crate) fn backoff(&mut self, cwnd: u32) -> u32 {
        self.ramping = false;
        self.min_rtt_since_update = None;
        self.samples_since_update = 0;
        self.last_cwnd_update = self.clock.now();
        (cwnd as f64 * BACKOFF_MULT).round() as u32
    }

    /// BtlBw×RTprop BDP estimate in symbols — the active recovery anchor
    /// (paper §8.3), or None until it is trustworthy.
    ///
    /// Units: max_bw [symbols/s] × min_rtt [s] = symbols (in-flight the
    /// bottleneck rate keeps outstanding over one propagation RTT).
    ///
    /// Gated on ANCHOR_MIN_SAMPLES delivery samples and a min-RTT sample:
    /// `max_bw` is a windowed max of coarse ACK-batch rates with no
    /// per-packet/app-limited accounting, so a handful of samples (or no
    /// RTT floor yet) is not enough to steer cwnd. It structurally
    /// underestimates a warm-up/app-limited flow, which is exactly why it
    /// is only ever used to raise cwnd (recovery target + floor), never as
    /// a cap — an underestimate can only fail to help, never suppress.
    pub(crate) fn bdp_anchor(&self) -> Option<f64> {
        if self.bw_samples.len() < ANCHOR_MIN_SAMPLES || self.max_bw <= 0.0 {
            return None;
        }
        let rtprop = self.min_rtt?.as_secs_f64();
        Some(self.max_bw * rtprop)
    }

    /// The per-path bottleneck rate (symbols/s) for scheduler consumers (the
    /// percap store-cap law reads it via `btlbw_sym_per_s`): the pure
    /// windowed max `max_bw`, gated on ANCHOR_MIN_SAMPLES like `bdp_anchor`
    /// (equal to `bdp_anchor()/RTprop`). A max, not a sub-max quantile:
    /// decode-clocked samples are mostly low, so any sub-max quantile
    /// under-reads and throttles.
    pub(crate) fn effective_btlbw(&self) -> Option<f64> {
        if self.bw_samples.len() < ANCHOR_MIN_SAMPLES {
            return None;
        }
        if self.max_bw > 0.0 { Some(self.max_bw) } else { None }
    }

    /// The cwnd floor from the BtlBw anchor (symbols), or None if not yet
    /// established. A floor, not a cap — it only ratchets cwnd up toward the
    /// pipe, so a stale/underestimated BtlBw cannot suppress the window.
    /// Caller clamps against MAX_CWND.
    pub(crate) fn anchor_floor(&self) -> Option<u32> {
        self.bdp_anchor()
            .map(|bdp| (ANCHOR_FLOOR_GAIN * bdp).round() as u32)
    }

    /// Expire samples older than the sliding window.
    fn expire_old_samples(&mut self, now: Instant) {
        let cutoff = now.checked_sub(self.window_duration).unwrap_or(now);
        self.bw_evict_before(cutoff);
        while self.rtt_samples.front().is_some_and(|s| s.timestamp < cutoff) {
            self.rtt_samples.pop_front();
        }
    }

    pub(crate) fn set_queue_mult(&mut self, mult: f64) {
        self.queue_mult = mult;
    }

    pub(crate) fn reset(&mut self) {
        let clock = self.clock.clone();
        let queue_mult = self.queue_mult;
        *self = Self::new(clock, ProtocolHint::Auto);
        self.queue_mult = queue_mult; // hint survives a path reset
    }

    /// Read the current min_rtt estimate (for diagnostics/benchmarking).
    pub fn min_rtt(&self) -> Option<Duration> {
        self.min_rtt
    }
}
