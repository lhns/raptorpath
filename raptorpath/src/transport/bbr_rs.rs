//! Burst-robust BBR substrate congestion controller (`RWM_QUIC_CC=bbr_rs`).
//!
//! ADR-0054/0061. An experiment arm, not the default.
//!
//! This is quinn-proto 0.11.14's `congestion::bbr` ported into the engine
//! tree (quinn is Apache-2.0/MIT dual-licensed; the port keeps the upstream
//! structure, gains, mode machine, recovery window, ProbeRTT, and
//! ack-aggregation cwnd term verbatim, so a measurement attributes the
//! changed mechanisms only), with the bandwidth estimator replaced.
//!
//! Why: upstream `bw_estimation.rs` samples both of its rates over
//! adjacent-event gaps — `ack_rate` = one acked
//! packet's bytes / gap to the previous ack event, `send_rate` = the last
//! two send events' delta (and `u64::MAX` when they share a timestamp,
//! which quinn's own ≥10-packet pacer bursts and GSO batches guarantee).
//! A token-bucket bottleneck drains its bucket at line rate, delivering
//! ~11-packet clusters; the resulting ack clusters make `ack_rate` read
//! the line rate, `min(send, ack)` admits it (the send side is vacuous
//! inside a burst), and the 10-round windowed-max filter latches a
//! bottleneck estimate ~10x the true link — after which pacing_rate and
//! cwnd (both derived from the estimate) never bind, and the controller
//! sustains overshoot into a shallow buffer indefinitely.
//!
//! The fix is the same one the engine's own delivery anchor received in
//! ADR-0061 (`CopaState::rs_on_delivered`, scheduler — the
//! Cardwell/Cheng draft-cheng-iccrg-delivery-rate-estimation sampler,
//! law-tested by `rate_sample_anchor_reads_true_btlbw_under_aggregation_
//! and_queue`): per-flight rate samples
//!     rate = delta_delivered / max(send_elapsed, ack_elapsed)
//! taken against a snapshot of the delivery state at the acked packet's
//! send time, with samples spanning < RTprop rejected (an interval below
//! one propagation RTT cannot estimate the bottleneck — it is the
//! ack-aggregation artefact itself) and app-limited samples admitted
//! raise-only. The `Controller` trait hands `on_ack` the acked packet's
//! send `Instant`, which keys the snapshot map (packets of one GSO batch
//! share the timestamp and therefore the snapshot — same send state by
//! construction).

//!
//! Window law (status §48, paper §8.4 "The substrate's window law, fixed").
//! Three defects of the port are fixed, each against v1 (`tcp_bbr.c`):
//! - Own ack clock: every ack-side time is a_e, read once per ACK event
//!   (`BbrRsConfig::clock`; quinn's runtime clock in production), because
//!   quinn's `now` is a per-poll stamp that can precede a datagram's arrival.
//!   m̂ is the 10 s windowed minimum of r_e = a_e - max time_sent, not quinn's
//!   lifetime `rtt.min()`; the sampler's interval guard is max(m̂, 1 ms).
//! - Startup grows only while W < T(2.885) + e (the port compared a gain
//!   with a byte count); Drain's window and exit test are both T(1);
//!   ProbeBw is min(T(2) + A, W + a).
//! - ProbeRtt is entered when the min filter expires, not on a 10 s timer. Its
//!   window is f x b-hat x the pre-expiry m-hat (f = 0.75); it holds one clean
//!   round (`RWM_BBR_PROBERTT_ROUNDS` rounds), then m-hat := the min of that
//!   round's loop times and the filter stamp restarts
//!   (docs/derivations/w1-round2-probertt.md).

use std::any::Any;
use std::collections::VecDeque;
use std::fmt::Debug;
use std::sync::Arc;
use std::time::{Duration, Instant};

use quinn_proto::RttEstimator;
use quinn_proto::congestion::{Controller, ControllerFactory, ControllerMetrics};

use rand::Rng;

/// quinn-proto's `BASE_DATAGRAM_SIZE` (private upstream; copied).
const BASE_DATAGRAM_SIZE: u64 = 1200;

// ---------------------------------------------------------------------------
// Windowed max filter — verbatim port of quinn-proto bbr/min_max.rs
// (Kathleen Nichols' algorithm; round-count windowed, window = 10 rounds).
// ---------------------------------------------------------------------------

#[derive(Copy, Clone, Debug)]
struct MinMaxSample {
    /// round number, not a timestamp
    time: u64,
    value: u64,
}

impl Default for MinMaxSample {
    fn default() -> Self {
        Self { time: 0, value: 0 }
    }
}

#[derive(Copy, Clone, Debug)]
pub(crate) struct MinMax {
    /// round count, not a timestamp
    window: u64,
    samples: [MinMaxSample; 3],
}

impl Default for MinMax {
    fn default() -> Self {
        Self {
            window: 10,
            samples: [Default::default(); 3],
        }
    }
}

impl MinMax {
    pub(crate) fn get(&self) -> u64 {
        self.samples[0].value
    }

    fn fill(&mut self, sample: MinMaxSample) {
        self.samples.fill(sample);
    }

    pub(crate) fn reset(&mut self) {
        self.fill(Default::default())
    }

    pub(crate) fn update_max(&mut self, current_round: u64, measurement: u64) {
        let sample = MinMaxSample {
            time: current_round,
            value: measurement,
        };

        if self.samples[0].value == 0  /* uninitialised */
            || /* found new max? */ sample.value >= self.samples[0].value
            || /* nothing left in window? */ sample.time - self.samples[2].time > self.window
        {
            self.fill(sample); /* forget earlier samples */
            return;
        }

        if sample.value >= self.samples[1].value {
            self.samples[2] = sample;
            self.samples[1] = sample;
        } else if sample.value >= self.samples[2].value {
            self.samples[2] = sample;
        }

        self.subwin_update(sample);
    }

    fn subwin_update(&mut self, sample: MinMaxSample) {
        let dt = sample.time - self.samples[0].time;
        if dt > self.window {
            self.samples[0] = self.samples[1];
            self.samples[1] = self.samples[2];
            self.samples[2] = sample;
            if sample.time - self.samples[0].time > self.window {
                self.samples[0] = self.samples[1];
                self.samples[1] = self.samples[2];
                self.samples[2] = sample;
            }
        } else if self.samples[1].time == self.samples[0].time && dt > self.window / 4 {
            self.samples[2] = sample;
            self.samples[1] = sample;
        } else if self.samples[2].time == self.samples[1].time && dt > self.window / 2 {
            self.samples[2] = sample;
        }
    }
}

// ---------------------------------------------------------------------------
// The changed mechanism: interval-guarded per-flight delivery-rate sampler
// (replaces upstream bw_estimation.rs; the rs_* design of ADR-0061).
// ---------------------------------------------------------------------------

/// Snapshot of the delivery state at a packet's send time (BBR
/// `SendPacket`): everything needed to form a per-flight rate sample when
/// that packet is acked.
#[derive(Clone, Copy, Debug)]
struct SendRecord {
    /// `C.delivered` at send time (bytes acked so far).
    delivered: u64,
    /// `C.delivered_time` at send time.
    delivered_time: Instant,
    /// `C.first_sent_time` at send time (start of the in-flight send burst).
    first_sent_time: Instant,
    /// BBR `P.is_app_limited`: the packet left inside an app-limited bubble.
    app_limited: bool,
    /// Test variant `k2`/`k2min` (bbrrs-overread-cause.md §5): the start of the previous
    /// flight's sample (delivered, delivered_time, first_sent_time) at this send.
    #[cfg(test)]
    prev: Option<(u64, Instant, Instant)>,
}

/// Bound on retained send records — the engine's `RS_MAX_TRACKED` constant
/// (scheduler/mod.rs), reused: records for packets that are lost (never
/// acked) are pruned by the next ack at a later send time anyway; this
/// bounds the pathological no-ack case.
const RS_MAX_TRACKED: usize = 8192;

/// Send-state snapshots in send order: a ring (`VecDeque`) bounded at
/// `RS_MAX_TRACKED`, replacing a `BTreeMap<Instant, _>` that allocated per
/// record and on every `split_off`.
///
/// Quinn's `Controller::on_ack` carries the acked packet's send `Instant`,
/// not its number, so lookup is by send time. Send times are monotone in
/// packet number, so the ring is sorted by key and a lookup is a binary
/// search; an out-of-order `on_sent` (not expected) is inserted in place.
/// Sizing: `RS_MAX_TRACKED` packets is ~9.8 MB in flight at 1200 B (1 Gbit/s
/// x 80 ms), above any window the controller is run with. Overflow drops the
/// oldest record and counts it (`overflow_drops`); a later ack older than
/// every kept record then yields no sample, as before. Never panics. The
/// buffer grows by doubling up to the bound, so steady state does not
/// allocate per packet.
#[derive(Clone, Debug, Default)]
struct SendRing {
    buf: VecDeque<(Instant, SendRecord)>,
    overflow_drops: u64,
}

impl SendRing {
    fn len(&self) -> usize {
        self.buf.len()
    }

    fn is_empty(&self) -> bool {
        self.buf.is_empty()
    }

    /// Record `rec` at `at`; the first record at an instant wins. Whether `rec` was inserted.
    fn insert_if_absent(&mut self, at: Instant, rec: SendRecord) -> bool {
        match self.buf.back() {
            Some(&(k, _)) if k == at => return false,
            Some(&(k, _)) if k > at => {
                let i = self.buf.partition_point(|e| e.0 < at);
                if self.buf.get(i).is_some_and(|e| e.0 == at) {
                    return false;
                }
                self.buf.insert(i, (at, rec));
            }
            _ => self.buf.push_back((at, rec)),
        }
        while self.buf.len() > RS_MAX_TRACKED {
            self.buf.pop_front();
            self.overflow_drops += 1;
        }
        true
    }

    /// The latest record with key <= `at`.
    fn floor(&self, at: Instant) -> Option<(Instant, SendRecord)> {
        // Acks arrive close to the front (older records were just dropped),
        // so gallop from the front, then binary-search the bracket.
        let n = self.buf.len();
        let (mut lo, mut hi) = (0usize, 1usize);
        while hi < n && self.buf[hi].0 <= at {
            lo = hi;
            hi = hi.saturating_mul(2).min(n);
        }
        let hi = hi.min(n);
        // Invariant: every index < lo has key <= at (when lo > 0); find the
        // first index in [lo, hi) with key > at, else hi.
        let (mut a, mut b) = (lo, hi);
        while a < b {
            let m = a + (b - a) / 2;
            if self.buf[m].0 <= at {
                a = m + 1;
            } else {
                b = m;
            }
        }
        a.checked_sub(1).map(|j| self.buf[j])
    }

    /// Drop records with key strictly older than `key`.
    fn drop_older_than(&mut self, key: Instant) {
        while self.buf.front().is_some_and(|e| e.0 < key) {
            self.buf.pop_front();
        }
    }
}

/// The engine rs_* sampler's absolute interval floor (1 ms) — used until a
/// real RTprop sample exists (scheduler/mod.rs `rs_on_delivered`).
const RS_MIN_INTERVAL: Duration = Duration::from_millis(1);

#[derive(Clone, Debug, Default)]
pub(crate) struct RsBandwidthEstimation {
    /// Total bytes acked (BBR `C.delivered`).
    delivered: u64,
    /// When `delivered` last advanced (BBR `C.delivered_time`).
    delivered_time: Option<Instant>,
    /// Send time of the packet that started the current in-flight send
    /// burst (BBR `C.first_sent_time`); advances to each acked packet's
    /// send time.
    first_sent_time: Option<Instant>,
    /// Outstanding send-state snapshots keyed by packet send `Instant`
    /// (one record per transmit timestamp; a GSO batch shares one).
    sent: SendRing,
    max_filter: MinMax,
    acked_at_last_window: u64,
    /// BBR `C.app_limited`: the bubble's end mark in `delivered` bytes (`C.delivered +
    /// C.inflight` when the connection reported app-limited); open while `delivered`
    /// has not passed it. Packets sent while it is open are stamped app-limited.
    app_limited_until: Option<u64>,
    /// The latest acked packet's send-time stamp (read by the Startup full-bandwidth clause).
    last_ack_app_limited: bool,
    // DIAG counters (test/observability only — never gate control).
    samples_generated: u64,
    samples_rejected_interval: u64,
    samples_rejected_app_limited: u64,
    /// SendRecords inserted stamped app-limited (a same-instant batch shares one record).
    sends_marked: u64,
    /// Test switch `rev.sampler`: quinn's estimator runs beside, and its filter is read.
    #[cfg(test)]
    quinn: Option<QuinnBw>,
    /// Test switch `rev.al`: ignore the per-packet app-limited stamp.
    #[cfg(test)]
    rev_al: bool,
    /// `mark_app_limited` calls that found no bubble open.
    bubbles_opened: u64,
    /// Over-read witness (bbrrs-overread-cause.md): admitted samples within 2 % of the filter, logged.
    #[cfg(test)]
    log: Option<SampleSink>,
    /// Bytes handed to `on_sent` (the controller's unit, against the link's bytes).
    #[cfg(test)]
    sent_bytes: u64,
    /// Variant k2 (1: the two-flight sample; 2: min of the one- and two-flight samples).
    #[cfg(test)]
    k2: u8,
    /// The start of the latest acked packet's own sample (chained into the next send record).
    #[cfg(test)]
    prev_start: Option<(u64, Instant, Instant)>,
}

/// One admitted sample near the filter's maximum (bbrrs-overread-cause.md): the span's ends
/// on both clocks, the bytes, the rate, the filter before it, and the app-limited bit.
#[cfg(test)]
#[derive(Clone, Copy, Debug)]
pub(crate) struct SampleLog {
    pub t0: Instant,
    pub t1: Instant,
    pub s0: Instant,
    pub s1: Instant,
    pub bytes: u64,
    pub rate: u64,
    pub filt: u64,
    pub al: bool,
}

#[cfg(test)]
pub(crate) type SampleSink = Arc<std::sync::Mutex<Vec<SampleLog>>>;

impl RsBandwidthEstimation {
    pub(crate) fn on_sent(&mut self, now: Instant, _bytes: u64) {
        #[cfg(test)]
        {
            if let Some(q) = self.quinn.as_mut() {
                q.on_sent(now, _bytes);
            }
        }
        // Pipe (re)start: nothing tracked in flight -> the send burst and
        // the delivery clock restart here (BBR: if packets_in_flight == 0,
        // C.first_sent_time = C.delivered_time = P.time_sent).
        if self.sent.is_empty() {
            self.first_sent_time = Some(now);
            self.delivered_time = Some(now);
        }
        #[cfg(test)]
        {
            self.sent_bytes += _bytes;
        }
        let first_sent_time = self.first_sent_time.unwrap_or(now);
        let delivered_time = self.delivered_time.unwrap_or(now);
        // First packet of a same-instant batch wins (shared send state).
        let marked = self.app_limited_until.is_some();
        let inserted = self.sent.insert_if_absent(
            now,
            SendRecord {
                delivered: self.delivered,
                delivered_time,
                first_sent_time,
                app_limited: marked,
                #[cfg(test)]
                prev: self.prev_start,
            },
        );
        if inserted && marked {
            self.sends_marked += 1;
        }
    }

    /// One acked packet (BBR `UpdateRateSample` + `GenerateRateSample`).
    /// `sent` is the acked packet's transmit time (the snapshot key);
    /// `min_interval` is the RTprop guard (caller: the controller's own m̂,
    /// floored at `RS_MIN_INTERVAL`).
    pub(crate) fn on_ack(
        &mut self,
        now: Instant,
        sent: Instant,
        bytes: u64,
        round: u64,
        app_limited: bool,
        min_interval: Duration,
    ) {
        self.delivered += bytes;
        self.delivered_time = Some(now);
        if self.app_limited_until.is_some_and(|m| self.delivered > m) {
            self.app_limited_until = None; // the bubble drained: delivered passed its mark
        }

        // Snapshot for this packet: exact send instant, or the nearest
        // earlier one (older shared/pruned records still carry valid —
        // strictly older — send state, making the sample span LONGER,
        // never shorter: safe for a max filter).
        let Some((key, rec)) = self.sent.floor(sent) else {
            return;
        };
        // Advance the burst-window start (BBR: C.first_sent_time =
        // P.sent_time) and drop records strictly older than this packet's
        // (acked or presumed lost — a later ack proves the wire moved on).
        self.first_sent_time = Some(sent);
        self.sent.drop_older_than(key);
        #[cfg(test)]
        {
            self.prev_start = Some((rec.delivered, rec.delivered_time, rec.first_sent_time));
        }
        // A sample is app-limited if its packet was sent app-limited (per-packet, as
        // BBR specifies); quinn's ack-time bit still counts, as before.
        #[cfg(test)]
        let rec_al = rec.app_limited && !self.rev_al;
        #[cfg(not(test))]
        let rec_al = rec.app_limited;
        let app_limited = app_limited || rec_al;
        self.last_ack_app_limited = rec_al;

        // send_elapsed spans the send spacing from the burst start to this
        // packet; ack_elapsed spans the same deliveries in wall time. The
        // max() is what makes the sample ack-aggregation robust: a batched
        // ack collapses ack_elapsed, but send_elapsed preserves the true
        // spacing (draft-cheng-iccrg-delivery-rate-estimation).
        let send_elapsed = sent.saturating_duration_since(rec.first_sent_time);
        let ack_elapsed = now.saturating_duration_since(rec.delivered_time);
        let interval = send_elapsed.max(ack_elapsed);

        // Interval guard (the load-bearing piece vs upstream): a sample
        // spanning less than one propagation RTT is the aggregation
        // artefact itself — a cluster of queued packets acked over a tiny
        // window reads many multiples of the true link.
        let min_interval = min_interval.max(RS_MIN_INTERVAL);
        if interval < min_interval {
            self.samples_rejected_interval += 1;
            return;
        }
        let delivered_delta = self.delivered.saturating_sub(rec.delivered);
        if delivered_delta == 0 {
            return;
        }
        let Some(rate) = Self::bw_from_delta(delivered_delta, interval) else {
            return;
        };
        // Variant k2/k2min (bbrrs-overread-cause.md §5): the sample over two chained flights.
        #[cfg(test)]
        let rate = match (self.k2, rec.prev) {
            (1 | 2, Some((d0, t0, s0))) => {
                let span2 = sent.saturating_duration_since(s0).max(now.saturating_duration_since(t0));
                match Self::bw_from_delta(self.delivered.saturating_sub(d0), span2) {
                    Some(r2) if self.k2 == 1 => r2,
                    Some(r2) => rate.min(r2),
                    None => rate,
                }
            }
            _ => rate,
        };
        // App-limited samples underestimate the pipe (it was starved, not
        // full): admit them only when they raise the filter (BBR
        // §app-limited; the engine rs_* semantics).
        if app_limited && rate <= self.max_filter.get() {
            self.samples_rejected_app_limited += 1;
            return;
        }
        #[cfg(test)]
        if let Some(l) = &self.log {
            let filt = self.max_filter.get();
            if rate as u128 * 100 >= filt as u128 * 98 {
                l.lock().unwrap().push(SampleLog {
                    t0: rec.delivered_time,
                    t1: now,
                    s0: rec.first_sent_time,
                    s1: sent,
                    bytes: delivered_delta,
                    rate,
                    filt,
                    al: app_limited,
                });
            }
        }
        self.samples_generated += 1;
        self.max_filter.update_max(round, rate);
    }

    /// The connection reported app-limited at the end of an ack event with `in_flight`
    /// bytes outstanding: open the bubble (BBR `C.app_limited = C.delivered + C.inflight`,
    /// or 1). It lasts until that much more has been delivered.
    pub(crate) fn mark_app_limited(&mut self, in_flight: u64) {
        if self.app_limited_until.is_none() {
            self.bubbles_opened += 1;
        }
        self.app_limited_until = Some((self.delivered + in_flight).max(1));
    }

    /// Witness counters `(sends_marked, bubbles_opened, rejected_app_limited)`. Observation only.
    pub(crate) fn al_witness(&self) -> (u64, u64, u64) {
        (self.sends_marked, self.bubbles_opened, self.samples_rejected_app_limited)
    }

    /// Whether the latest acked packet was sent app-limited.
    pub(crate) fn last_ack_app_limited(&self) -> bool {
        self.last_ack_app_limited
    }

    pub(crate) fn bytes_acked_this_window(&self) -> u64 {
        self.delivered - self.acked_at_last_window
    }

    pub(crate) fn end_acks(&mut self, _current_round: u64, _app_limited: bool) {
        self.acked_at_last_window = self.delivered;
    }

    /// Estimated bottleneck bandwidth, bytes/second.
    pub(crate) fn get_estimate(&self) -> u64 {
        #[cfg(test)]
        {
            if let Some(q) = &self.quinn {
                return q.max_filter.get();
            }
        }
        self.max_filter.get()
    }

    pub(crate) const fn bw_from_delta(bytes: u64, delta: Duration) -> Option<u64> {
        let window_duration_ns = delta.as_nanos();
        if window_duration_ns == 0 {
            return None;
        }
        let b_ns = bytes as u128 * 1_000_000_000;
        let bytes_per_second = b_ns / window_duration_ns;
        if bytes_per_second > u64::MAX as u128 {
            return Some(u64::MAX);
        }
        Some(bytes_per_second as u64)
    }

    /// Bytes handed to `on_sent` so far (test witness of the controller's unit).
    #[cfg(test)]
    pub(crate) fn sent_bytes(&self) -> u64 {
        self.sent_bytes
    }

    /// DIAG snapshot: (samples_generated, rejected_interval,
    /// rejected_app_limited, tracked_records). Observation only.
    #[cfg(test)]
    pub(crate) fn rs_diag(&self) -> (u64, u64, u64, usize) {
        (
            self.samples_generated,
            self.samples_rejected_interval,
            self.samples_rejected_app_limited,
            self.sent.len(),
        )
    }
}

// ---------------------------------------------------------------------------
// Test-only reversion switches (experiment `bbrrs-std`): each reverts ONE
// difference from quinn-proto 0.11.14's BBR. Everything here is `cfg(test)`;
// the default `Rev` is today's code.
// ---------------------------------------------------------------------------

/// One flag per difference; `Rev::default()` changes nothing.
#[cfg(test)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct Rev {
    /// quinn's adjacent-event estimator instead of the per-flight sampler.
    pub sampler: bool,
    /// m̂ := quinn's lifetime `rtt.min()` (refreshed as quinn's `on_ack` does).
    pub minrtt: bool,
    /// quinn's ProbeRtt (10 s timer, 200 ms hold, no m̂ reset on exit).
    pub probertt: bool,
    /// quinn's Startup growth test (`cwnd_gain < target_window as f32`).
    pub startup: bool,
    /// Drain's window gain 2.885 (quinn) instead of 1.0.
    pub drain: bool,
    /// Drop the recovery-window floor at T(1).
    pub recfloor: bool,
    /// App-limited from the ack-time bit only.
    pub al: bool,
    /// Candidate fix: ProbeBw's window reads max(m̂, m_ld).
    pub fix_loaded_floor: bool,
    /// D17 diagnostic: A := 0 in ProbeBw's target.
    pub a_off: bool,
    /// D12: the ack-aggregation update reads quinn's per-poll `now`, not a_e.
    pub aclock: bool,
    /// A as Linux v6.6 bbr_update_ack_aggregation / bbr_ack_aggregation_cwnd.
    pub a_linux: bool,
    /// Candidate law: W = min(max(T(2) + A, b-hat R_u), W + acked), literal
    /// window-limited test (prev_in_flight + mtu >= window).
    pub fill_evidence: bool,
    /// fill_evidence with the window-limited test on the in-flight before the
    /// event's acks (in_flight + acked + mtu >= window).
    pub fill_evidence_pk: bool,
    /// Reviewer's alternative: W = b-hat (m-hat + max(m-hat, m_ld)) + A.
    pub alt_sum: bool,
    /// Textbook Linux v1 (use with `a_linux`; `Rev::only("textbook")` sets both):
    /// strict min-RTT filter, Linux ProbeRtt (4-packet window, max(200 ms, one
    /// round) hold, m̂ by the filter rule meanwhile, stamp restart on exit).
    pub textbook: bool,
    /// Loop upper-bound candidates (bbrrs-upper-loop-registration.md): ProbeBw's
    /// target reads R-hat, the latest drained round's loop bound.
    /// ub_rep: b-hat R-hat + A.
    pub ub_rep: bool,
    /// ub_max: b-hat max(2 m-hat, R-hat) + A.
    pub ub_max: bool,
    /// ub_sum: b-hat (m-hat + max(m-hat, R-hat)) + A.
    pub ub_sum: bool,
    /// R-hat = 2 mean - min of the round's r_e (else its max).
    pub ub_mirror: bool,
    /// Drain is not held for its drained round: R-hat's first round is the
    /// first ProbeBw round after Drain's exit (diagnostic).
    pub ub_open: bool,
    /// Round 4 (bbrrs-upper-loop-r4-registration.md): ub_rep without A, W = b-hat R-hat.
    pub ub_noa: bool,
    /// bbrrs-overread-cause.md §5: the rate sample spans two chained flights.
    pub k2: bool,
    /// bbrrs-overread-cause.md §5: the rate sample is the min of the one- and two-flight samples.
    pub k2min: bool,
}

#[cfg(test)]
impl Rev {
    /// Every switch on except `minrtt`: quinn's BBR with only the min-RTT filter changed.
    pub(crate) fn minimal() -> Self {
        Self { sampler: true, probertt: true, startup: true, drain: true, recfloor: true, al: true, ..Self::default() }
    }

    pub(crate) fn only(name: &str) -> Self {
        let mut r = Self::default();
        match name {
            "default" => {}
            "rev_sampler" => r.sampler = true,
            "rev_minrtt" => r.minrtt = true,
            "rev_probertt" => r.probertt = true,
            "rev_startup" => r.startup = true,
            "rev_drain" => r.drain = true,
            "rev_recfloor" => r.recfloor = true,
            "rev_al" => r.al = true,
            "minimal" => r = Self::minimal(),
            "fix_loaded_floor" => r.fix_loaded_floor = true,
            "a_off" => r.a_off = true,
            "rev_aclock" => r.aclock = true,
            "a_linux" => r.a_linux = true,
            "fill_evidence" => r.fill_evidence = true,
            "fill_evidence_pk" => r.fill_evidence_pk = true,
            "alt_sum" => r.alt_sum = true,
            "ub_rep" => r.ub_rep = true,
            "ub_max" => r.ub_max = true,
            "ub_sum" => r.ub_sum = true,
            "ub_mirror" => {
                r.ub_rep = true;
                r.ub_mirror = true;
            }
            "ub_noa" => {
                r.ub_rep = true;
                r.ub_noa = true;
            }
            "ub_rep_open" => {
                r.ub_rep = true;
                r.ub_open = true;
            }
            "textbook" => {
                r.a_linux = true;
                r.textbook = true;
            }
            "k2" => r.k2 = true,
            "k2min" => r.k2min = true,
            n => panic!("unknown variant {n}"),
        }
        r
    }
}

/// Quinn's `BandwidthEstimation` (bw_estimation.rs), verbatim apart from types.
#[cfg(test)]
#[derive(Clone, Debug, Default)]
struct QuinnBw {
    total_acked: u64,
    prev_total_acked: u64,
    acked_time: Option<Instant>,
    prev_acked_time: Option<Instant>,
    total_sent: u64,
    prev_total_sent: u64,
    sent_time: Option<Instant>,
    prev_sent_time: Option<Instant>,
    max_filter: MinMax,
}

#[cfg(test)]
impl QuinnBw {
    fn on_sent(&mut self, now: Instant, bytes: u64) {
        self.prev_total_sent = self.total_sent;
        self.total_sent += bytes;
        self.prev_sent_time = self.sent_time;
        self.sent_time = Some(now);
    }

    fn on_ack(&mut self, now: Instant, bytes: u64, round: u64, app_limited: bool) {
        self.prev_total_acked = self.total_acked;
        self.total_acked += bytes;
        self.prev_acked_time = self.acked_time;
        self.acked_time = Some(now);
        let Some(prev_sent_time) = self.prev_sent_time else { return };
        let send_rate = match self.sent_time {
            Some(sent_time) if sent_time > prev_sent_time => {
                RsBandwidthEstimation::bw_from_delta(self.total_sent - self.prev_total_sent, sent_time - prev_sent_time)
                    .unwrap_or(0)
            }
            _ => u64::MAX,
        };
        let ack_rate = match self.prev_acked_time {
            Some(prev) => {
                RsBandwidthEstimation::bw_from_delta(self.total_acked - self.prev_total_acked, now - prev).unwrap_or(0)
            }
            None => 0,
        };
        let bandwidth = send_rate.min(ack_rate);
        if !app_limited && self.max_filter.get() < bandwidth {
            self.max_filter.update_max(round, bandwidth);
        }
    }
}

/// Extra controller state of the switches (all idle at the default `Rev`).
#[cfg(test)]
#[derive(Clone, Debug, Default)]
struct RevState {
    /// quinn's ProbeRtt: when the last one started / when to leave it.
    probe_started: Option<Instant>,
    probe_exit_at: Option<Instant>,
    /// fix_loaded_floor: 0 idle, 1 measuring, 2 done; the round's bookkeeping.
    ld_stage: u8,
    ld_drain_pn: Option<u64>,
    ld_end_pn: Option<u64>,
    ld_min: Option<Duration>,
    /// m_ld (ZERO before the first loaded round has been measured).
    m_ld: Duration,
    /// a_linux: extra_acked[2], the slot in use, rounds since rotation, the epoch.
    lx_extra: [u64; 2],
    lx_idx: usize,
    lx_rtts: u32,
    lx_epoch_acked: u64,
    lx_epoch_start: Option<Instant>,
    /// textbook ProbeRtt: when the hold ends (`None` until in-flight drained),
    /// the packet number whose ack is the hold's round, and whether it was acked.
    lx_done_at: Option<Instant>,
    lx_round_pn: u64,
    lx_round_done: bool,
    /// A (bytes) as the last ProbeBw window computation used it.
    last_a: u64,
    /// Events where quinn's per-poll `now` differed from a_e.
    now_ne: u64,
    /// fill_evidence: R_u (ZERO until a qualifying round), the open round's
    /// start, bytes delivered and app-limited flag.
    ru: Duration,
    rd_start: Option<Instant>,
    rd_delivered: u64,
    rd_al: bool,
    /// Rounds judged in ProbeBw: [total, (i) not app-limited, (i)&(ii)
    /// window-limited, (i)&(ii)&(iii) under-delivered].
    ev_rounds: [u64; 4],
    /// R_u restarts (m-hat's stamp changed).
    ev_restarts: u64,
    /// ProbeBw window computations / those where b-hat R_u > T(2) + A.
    ev_bind_n: u64,
    ev_bind_d: u64,
    /// m-hat's stamp at the start of the event.
    stamp_before: Option<Instant>,
    /// ub_*: R-hat (None until a drained round with a sample ended).
    ub_r: Option<Duration>,
    /// The open drained round's r_e accumulators: max, sum (us), count, min.
    ub_max_r: Duration,
    ub_sum_us: u64,
    ub_n: u32,
    ub_min_r: Option<Duration>,
    /// Drain's drained round: measuring, P_d, E, ended.
    ub_active: bool,
    ub_pd: Option<u64>,
    ub_end: Option<u64>,
    ub_done: bool,
    /// Last finished round's sample count and the number of rounds finished.
    ub_last_n: u32,
    ub_rounds: u32,
    /// BBRGP_UBDBG=1: the open round's (r_e us, in-flight, mode) for a stderr dump.
    ub_dbg: Vec<(u64, u64, char)>,
}

/// Test-only readout of the variants' state (observation only).
#[cfg(test)]
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct EvDiag {
    pub a_bytes: u64,
    pub bind_n: u64,
    pub bind_d: u64,
    pub ru_us: u64,
    pub rounds: [u64; 4],
    pub restarts: u64,
    pub now_ne: u64,
    /// ub_*: R-hat (us, 0 = none yet), last round's event count, rounds finished.
    pub ub_r_us: u64,
    pub ub_n: u32,
    pub ub_k: u32,
}

// ---------------------------------------------------------------------------
// The controller — verbatim port of quinn-proto bbr/mod.rs `Bbr` except the
// `max_bandwidth` field type and its two call sites (on_sent / on_ack).
// ---------------------------------------------------------------------------

/// Burst-robust BBR congestion controller (see module docs).
#[derive(Debug, Clone)]
pub struct BbrRs {
    config: Arc<BbrRsConfig>,
    current_mtu: u64,
    max_bandwidth: RsBandwidthEstimation,
    acked_bytes: u64,
    mode: Mode,
    loss_state: LossState,
    recovery_state: RecoveryState,
    recovery_window: u64,
    is_at_full_bandwidth: bool,
    pacing_gain: f32,
    high_gain: f32,
    drain_gain: f32,
    cwnd_gain: f32,
    high_cwnd_gain: f32,
    last_cycle_start: Option<Instant>,
    current_cycle_offset: u8,
    init_cwnd: u64,
    min_cwnd: u64,
    prev_in_flight_count: u64,
    /// ProbeRtt's clean-round state. m̃: the min of r_e over the events after
    /// the drain moment (`None` until one carries a sample).
    probe_rtt_min: Option<Duration>,
    /// P_d: the largest sent packet number at the drain moment (`None`
    /// before it).
    probe_rtt_drain_pn: Option<u64>,
    /// E: the largest sent packet number when the first packet past P_d was
    /// acked (`None` before it).
    probe_rtt_end_pn: Option<u64>,
    /// Clean rounds completed in this ProbeRtt.
    probe_rtt_rounds_done: u32,
    /// When the current ProbeRtt was entered.
    probe_rtt_entered_at: Option<Instant>,
    /// `[QCC]` counters: entries, µs in ProbeRtt (completed episodes), bytes
    /// acked in events that began in ProbeRtt.
    probe_rtt_entries: u64,
    probe_rtt_us_done: u64,
    probe_rtt_bytes: u64,
    /// a_e of the last ACK event (observation only: the filter age gauge).
    last_event_at: Option<Instant>,
    /// m̂: the 10 s windowed minimum of the ack-event loop time r_e (ZERO
    /// until the first event).
    min_rtt: Duration,
    /// t_m: when m̂ was last refreshed (`None` until the first event).
    min_rtt_stamp: Option<Instant>,
    /// The ACK event in progress (first `ack()` .. `on_end_acks`).
    event: Option<AckEvent>,
    /// Smoothed r_e (gain 1/8), observation only: the `[QCC]` `qsr_us`.
    smoothed_loop: Duration,
    /// quinn's own `rtt.min()` as last seen by `on_ack`: observation only
    /// (the `[QCC]` gauge reads it beside `min_rtt`), never read by the law.
    quinn_min_rtt: Duration,
    pacing_rate: u64,
    max_acked_packet_number: u64,
    max_sent_packet_number: u64,
    end_recovery_at_packet_number: u64,
    cwnd: u64,
    current_round_trip_end_packet_number: u64,
    round_count: u64,
    bw_at_last_round: u64,
    round_wo_bw_gain: u64,
    ack_aggregation: AckAggregationState,
    random_number_generator: rand::rngs::StdRng,
    #[cfg(test)]
    rs: RevState,
}

impl BbrRs {
    /// Construct a state using the given `config` and current time `now`
    pub fn new(config: Arc<BbrRsConfig>, current_mtu: u16) -> Self {
        let initial_window = config.initial_window;
        #[cfg_attr(not(test), allow(unused_mut))]
        let mut this = Self {
            config,
            current_mtu: current_mtu as u64,
            max_bandwidth: RsBandwidthEstimation::default(),
            acked_bytes: 0,
            mode: Mode::Startup,
            loss_state: Default::default(),
            recovery_state: RecoveryState::NotInRecovery,
            recovery_window: 0,
            is_at_full_bandwidth: false,
            pacing_gain: K_DEFAULT_HIGH_GAIN,
            high_gain: K_DEFAULT_HIGH_GAIN,
            drain_gain: 1.0 / K_DEFAULT_HIGH_GAIN,
            cwnd_gain: K_DEFAULT_HIGH_GAIN,
            high_cwnd_gain: K_DEFAULT_HIGH_GAIN,
            last_cycle_start: None,
            current_cycle_offset: 0,
            init_cwnd: initial_window,
            min_cwnd: calculate_min_window(current_mtu as u64),
            prev_in_flight_count: 0,
            probe_rtt_min: None,
            probe_rtt_drain_pn: None,
            probe_rtt_end_pn: None,
            probe_rtt_rounds_done: 0,
            probe_rtt_entered_at: None,
            probe_rtt_entries: 0,
            probe_rtt_us_done: 0,
            probe_rtt_bytes: 0,
            last_event_at: None,
            min_rtt: Default::default(),
            min_rtt_stamp: None,
            event: None,
            smoothed_loop: Default::default(),
            quinn_min_rtt: Default::default(),
            pacing_rate: 0,
            max_acked_packet_number: 0,
            max_sent_packet_number: 0,
            end_recovery_at_packet_number: 0,
            cwnd: initial_window,
            current_round_trip_end_packet_number: 0,
            round_count: 0,
            bw_at_last_round: 0,
            round_wo_bw_gain: 0,
            ack_aggregation: AckAggregationState::default(),
            // rand 0.8 API (upstream uses 0.9's from_os_rng): OS-seeded.
            random_number_generator: crate::clock::std_rng(),
            #[cfg(test)]
            rs: RevState::default(),
        };
        #[cfg(test)]
        {
            if this.config.rev.sampler {
                this.max_bandwidth.quinn = Some(QuinnBw::default());
            }
            this.max_bandwidth.rev_al = this.config.rev.al;
            this.max_bandwidth.log = this.config.sample_log.clone();
            // OR_FORCE_VAR=k2|k2min: the variant on in every test build of the controller
            // (runs the default suites under it; bbrrs-overread-cause.md §5).
            let force = std::env::var("OR_FORCE_VAR").unwrap_or_default();
            this.max_bandwidth.k2 = if this.config.rev.k2min || force == "k2min" {
                2
            } else if this.config.rev.k2 || force == "k2" {
                1
            } else {
                0
            };
        }
        this
    }

    /// One acked packet. The `Controller::on_ack` body, split out because
    /// `RttEstimator` has no public constructor: unit tests drive this with
    /// `quinn_min` (quinn's `rtt.min()`) directly.
    ///
    /// Every ack-side time is the event clock a_e, read once at the event's
    /// first callback (paper §8.4): quinn's `now` is a per-poll stamp that can
    /// precede the datagram's arrival. `now` is that stamp (read only by the test switches).
    pub(crate) fn ack(
        &mut self,
        now: Instant,
        sent: Instant,
        bytes: u64,
        app_limited: bool,
        quinn_min: Duration,
    ) {
        let a_e = match &mut self.event {
            Some(e) => {
                e.max_sent = e.max_sent.max(sent);
                e.a_e
            }
            None => {
                let a_e = self.config.clk();
                self.event = Some(AckEvent { a_e, max_sent: sent });
                a_e
            }
        };
        // Per-flight sample; the interval guard is max(m̂, 1 ms) (the sampler
        // floors at RS_MIN_INTERVAL).
        self.max_bandwidth
            .on_ack(a_e, sent, bytes, self.round_count, app_limited, self.min_rtt);
        self.acked_bytes += bytes;
        self.quinn_min_rtt = quinn_min;
        #[cfg(test)]
        {
            let round = self.round_count;
            if let Some(q) = self.max_bandwidth.quinn.as_mut() {
                q.on_ack(now, bytes, round, app_limited);
            }
            if self.config.rev.minrtt && (self.rev_min_rtt_expired(now, app_limited) || self.min_rtt > quinn_min) {
                self.min_rtt = quinn_min;
            }
        }
        #[cfg(not(test))]
        let _ = now;
    }

    /// quinn's `is_min_rtt_expired`, on the shared ProbeRtt start stamp.
    #[cfg(test)]
    fn rev_min_rtt_expired(&self, now: Instant, app_limited: bool) -> bool {
        !app_limited
            && self
                .rs
                .probe_started
                .map(|l| now.saturating_duration_since(l) > Duration::from_secs(10))
                .unwrap_or(true)
    }

    /// Test accessor: (unbounded cwnd, recovery window, in recovery).
    #[cfg(test)]
    pub(crate) fn win_diag(&self) -> (u64, u64, bool) {
        (self.cwnd, self.recovery_window, self.recovery_state.in_recovery())
    }

    /// m̂ as the window law reads it (fix_loaded_floor: max(m̂, m_ld) in ProbeBw).
    #[cfg(test)]
    fn model_min_rtt(&self) -> Duration {
        if self.config.rev.fix_loaded_floor && self.mode == Mode::ProbeBw {
            self.min_rtt.max(self.rs.m_ld)
        } else if self.config.rev.alt_sum && self.mode == Mode::ProbeBw {
            (self.min_rtt + self.min_rtt.max(self.rs.m_ld)) / 2
        } else {
            self.min_rtt
        }
    }

    /// m̂'s refresh on an ACK event, per the switches.
    #[cfg(test)]
    fn rev_min_update(&mut self, a_e: Instant, r_e: Duration) {
        let rev = self.config.rev;
        if rev.textbook {
            // Linux v1 bbr_update_min_rtt: r_e < m̂ STRICTLY, or the 10 s window expired
            // (the expiry test is the same one that enters ProbeRtt). Runs in every mode.
            let expired = self.min_rtt_stamp.is_some_and(|t| a_e.saturating_duration_since(t) > MIN_RTT_WINDOW);
            if self.min_rtt_stamp.is_none() || r_e < self.min_rtt || expired {
                self.min_rtt = r_e;
                self.min_rtt_stamp = Some(a_e);
            }
        } else if rev.minrtt {
            // m̂ is set in `ack()`; the stamp only drives our own ProbeRtt trigger.
            if self.mode != Mode::ProbeRtt && (self.min_rtt_stamp.is_none() || r_e <= self.min_rtt) {
                self.min_rtt_stamp = Some(a_e);
            }
        } else if rev.probertt {
            // v1 10 s windowed minimum: refresh at r_e <= m̂ or when the window expired.
            let expired = self.min_rtt_stamp.is_some_and(|t| a_e.saturating_duration_since(t) > MIN_RTT_WINDOW);
            if self.min_rtt_stamp.is_none() || r_e <= self.min_rtt || expired {
                self.min_rtt = r_e;
                self.min_rtt_stamp = Some(a_e);
            }
        } else if self.mode != Mode::ProbeRtt && (self.min_rtt_stamp.is_none() || r_e <= self.min_rtt) {
            self.min_rtt = r_e;
            self.min_rtt_stamp = Some(a_e);
        }
    }

    /// quinn's `maybe_enter_or_exit_probe_rtt` (10 s timer, 200 ms hold).
    #[cfg(test)]
    fn rev_probe_rtt(&mut self, now: Instant, a_e: Instant, is_round_start: bool, in_flight: u64, app_limited: bool) {
        if self.rev_min_rtt_expired(now, app_limited) && self.mode != Mode::ProbeRtt {
            self.mode = Mode::ProbeRtt;
            self.pacing_gain = 1.0;
            self.rs.probe_exit_at = None;
            self.rs.probe_started = Some(now);
            self.probe_rtt_entered_at = Some(a_e);
            self.probe_rtt_entries += 1;
        }
        if self.mode == Mode::ProbeRtt {
            match self.rs.probe_exit_at {
                None => {
                    if in_flight < self.get_probe_rtt_cwnd() + self.current_mtu {
                        self.rs.probe_exit_at = Some(now + Duration::from_millis(200));
                    }
                }
                Some(x) if is_round_start && now >= x => {
                    if let Some(entered) = self.probe_rtt_entered_at.take() {
                        self.probe_rtt_us_done += a_e.saturating_duration_since(entered).as_micros() as u64;
                    }
                    if !self.is_at_full_bandwidth {
                        self.enter_startup_mode();
                    } else {
                        self.enter_probe_bandwidth_mode(a_e);
                    }
                }
                Some(_) => {}
            }
        }
    }

    /// textbook: Linux v1 ProbeRtt (bbr_update_min_rtt's second half). `expired`
    /// is the filter test taken before this event's refresh, as Linux's
    /// `filter_expired`. Window 4 packets (`window()`), hold max(200 ms, one
    /// round) after in-flight <= 4 packets, the stamp restarts on exit.
    #[cfg(test)]
    fn lx_probe_rtt(&mut self, a_e: Instant, in_flight: u64, expired: bool) {
        if expired && self.mode != Mode::ProbeRtt {
            self.mode = Mode::ProbeRtt;
            self.pacing_gain = 1.0;
            self.rs.lx_done_at = None;
            self.rs.lx_round_done = false;
            self.probe_rtt_entered_at = Some(a_e);
            self.probe_rtt_entries += 1;
        }
        if self.mode != Mode::ProbeRtt {
            return;
        }
        // Linux marks the connection app-limited for the whole of ProbeRtt.
        self.max_bandwidth.mark_app_limited(in_flight);
        match self.rs.lx_done_at {
            None => {
                if in_flight <= self.min_cwnd {
                    self.rs.lx_done_at = Some(a_e + Duration::from_millis(200));
                    self.rs.lx_round_pn = self.max_sent_packet_number;
                    self.rs.lx_round_done = false;
                }
            }
            Some(done_at) => {
                if self.max_acked_packet_number > self.rs.lx_round_pn {
                    self.rs.lx_round_done = true;
                }
                if self.rs.lx_round_done && a_e > done_at {
                    self.min_rtt_stamp = Some(a_e);
                    if let Some(entered) = self.probe_rtt_entered_at.take() {
                        self.probe_rtt_us_done += a_e.saturating_duration_since(entered).as_micros() as u64;
                    }
                    if !self.is_at_full_bandwidth {
                        self.enter_startup_mode();
                    } else {
                        self.enter_probe_bandwidth_mode(a_e);
                    }
                }
            }
        }
    }

    /// fix_loaded_floor: m_ld = the min r_e of the first full round after Drain
    /// ends, taken like ProbeRtt's m̃ (events after the drain moment).
    #[cfg(test)]
    fn ld_update(&mut self, r_e: Option<Duration>) {
        if !(self.config.rev.fix_loaded_floor || self.config.rev.alt_sum) || self.rs.ld_stage != 1 {
            return;
        }
        let Some(p_d) = self.rs.ld_drain_pn else { return };
        if let Some(r) = r_e {
            self.rs.ld_min = Some(self.rs.ld_min.map_or(r, |m| m.min(r)));
        }
        match self.rs.ld_end_pn {
            None => {
                if self.max_acked_packet_number > p_d {
                    self.rs.ld_end_pn = Some(self.max_sent_packet_number);
                }
            }
            Some(e) if self.max_acked_packet_number >= e => {
                if let Some(m) = self.rs.ld_min {
                    self.rs.m_ld = m;
                }
                self.rs.ld_stage = 2;
            }
            Some(_) => {}
        }
    }

    /// ub_*: clear the open drained round's accumulators.
    #[cfg(test)]
    fn ub_reset(&mut self) {
        let s = &mut self.rs;
        s.ub_max_r = Duration::ZERO;
        s.ub_sum_us = 0;
        s.ub_n = 0;
        s.ub_min_r = None;
    }

    /// ub_*: one r_e of the open drained round.
    #[cfg(test)]
    fn ub_add(&mut self, r: Duration, in_flight: u64) {
        if std::env::var_os("BBRGP_UBDBG").is_some() {
            let m = match self.mode {
                Mode::Startup => 'S',
                Mode::Drain => 'D',
                Mode::ProbeBw => 'B',
                Mode::ProbeRtt => 'R',
            };
            self.rs.ub_dbg.push((r.as_micros() as u64, in_flight, m));
        }
        let s = &mut self.rs;
        s.ub_max_r = s.ub_max_r.max(r);
        s.ub_sum_us += r.as_micros() as u64;
        s.ub_n += 1;
        s.ub_min_r = Some(s.ub_min_r.map_or(r, |m| m.min(r)));
    }

    /// ub_*: the drained round ended; R-hat := its bound (kept when it had no sample).
    #[cfg(test)]
    fn ub_finish(&mut self) {
        let mirror = self.config.rev.ub_mirror;
        if std::env::var_os("BBRGP_UBDBG").is_some() {
            let t1 = self.get_target_cwnd(1.0);
            let v: Vec<String> = self.rs.ub_dbg.iter().map(|(r, f, m)| format!("{r}/{f}{m}")).collect();
            crate::readout!("UBDBG round={} m_hat={}us T1={t1} n={} r_e/inflight: {}", self.rs.ub_rounds, self.min_rtt.as_micros(), v.len(), v.join(" "));
            self.rs.ub_dbg.clear();
        }
        let s = &mut self.rs;
        if s.ub_n > 0 {
            s.ub_r = Some(if mirror {
                let mean = Duration::from_micros(s.ub_sum_us / s.ub_n as u64);
                (2 * mean).saturating_sub(s.ub_min_r.unwrap_or(mean))
            } else {
                s.ub_max_r
            });
        }
        s.ub_last_n = s.ub_n;
        s.ub_rounds += 1;
    }

    /// ub_*: Drain's drained round (P_d, E], the same bookkeeping as ProbeRtt's;
    /// sampled are events acking a packet past P_d (amendment 1).
    #[cfg(test)]
    fn ub_round(&mut self, r_e: Option<Duration>, in_flight: u64) {
        if !self.rs.ub_active {
            return;
        }
        let Some(p_d) = self.rs.ub_pd else { return };
        // only events that ack a packet past P_d: earlier ones carry the pre-drain queue
        if let Some(r) = r_e.filter(|_| self.max_acked_packet_number > p_d) {
            self.ub_add(r, in_flight);
        }
        match self.rs.ub_end {
            None => {
                if self.max_acked_packet_number > p_d {
                    self.rs.ub_end = Some(self.max_sent_packet_number);
                }
            }
            Some(e) if self.max_acked_packet_number >= e => {
                self.ub_finish();
                self.rs.ub_active = false;
                self.rs.ub_done = true;
            }
            Some(_) => {}
        }
    }

    /// Test accessors for the variants' state.
    #[cfg(test)]
    pub(crate) fn ev_diag(&self) -> EvDiag {
        EvDiag {
            a_bytes: self.rs.last_a,
            bind_n: self.rs.ev_bind_n,
            bind_d: self.rs.ev_bind_d,
            ru_us: self.rs.ru.as_micros() as u64,
            rounds: self.rs.ev_rounds,
            restarts: self.rs.ev_restarts,
            now_ne: self.rs.now_ne,
            ub_r_us: self.rs.ub_r.map_or(0, |d| d.as_micros() as u64),
            ub_n: self.rs.ub_last_n,
            ub_k: self.rs.ub_rounds,
        }
    }

    /// a_linux: Linux v6.6 `bbr_update_ack_aggregation`, once per ACK event
    /// (there is no per-ACK granularity here). The epoch reset falls through:
    /// the event's bytes are counted into the fresh epoch. Not modelled: the
    /// idle-restart epoch reset (CA_EVENT_TX_START), the u16 slot width.
    #[cfg(test)]
    fn linux_update(&mut self, acked: u64, a_e: Instant, round_start: bool) {
        if acked == 0 {
            return;
        }
        let bw = self.max_bandwidth.get_estimate();
        let mtu = self.current_mtu;
        let cwnd = self.cwnd;
        let s = &mut self.rs;
        if round_start {
            s.lx_rtts = (s.lx_rtts + 1).min(0x1F);
            if s.lx_rtts >= 5 {
                s.lx_rtts = 0;
                s.lx_idx ^= 1;
                s.lx_extra[s.lx_idx] = 0;
            }
        }
        let epoch_us = a_e.saturating_duration_since(s.lx_epoch_start.unwrap_or(a_e)).as_micros();
        let mut expected = (bw as u128 * epoch_us / 1_000_000) as u64;
        if s.lx_epoch_acked <= expected || s.lx_epoch_acked + acked >= (1u64 << 20) * mtu {
            s.lx_epoch_acked = 0;
            s.lx_epoch_start = Some(a_e);
            expected = 0;
        }
        s.lx_epoch_acked = (s.lx_epoch_acked + acked).min(0xFFFFF * mtu);
        let extra = s.lx_epoch_acked.saturating_sub(expected).min(cwnd);
        if extra > s.lx_extra[s.lx_idx] {
            s.lx_extra[s.lx_idx] = extra;
        }
    }

    /// Linux `bbr_ack_aggregation_cwnd`: min(max(slots), b-hat x 100 ms).
    #[cfg(test)]
    fn linux_term(&self) -> u64 {
        let bw = self.max_bandwidth.get_estimate();
        self.rs.lx_extra[0].max(self.rs.lx_extra[1]).min(bw / 10)
    }

    /// ProbeBw's target under the variants (identical to `default_target`
    /// when none applies). `default_target` = T(g_c) + A of the shipped law.
    #[cfg(test)]
    fn rev_target(&mut self, default_target: u64) -> u64 {
        let rev = self.config.rev;
        self.rs.last_a = self.ack_aggregation.max_ack_height.get();
        if self.mode != Mode::ProbeBw {
            return default_target;
        }
        let t = self.get_target_cwnd(self.cwnd_gain);
        let a = if rev.a_off {
            0
        } else if rev.a_linux {
            self.linux_term()
        } else {
            self.ack_aggregation.max_ack_height.get()
        };
        self.rs.last_a = a;
        let mut target = t + a;
        if rev.ub_rep || rev.ub_max || rev.ub_sum {
            let bw = self.max_bandwidth.get_estimate() as u128;
            let m = self.min_rtt;
            let r = self.rs.ub_r.unwrap_or(2 * m);
            let bytes = |d: Duration| (bw * d.as_micros() / 1_000_000) as u64;
            let v1 = bytes(2 * m);
            let (term, binds) = if rev.ub_max {
                (bytes(r.max(2 * m)), r > 2 * m)
            } else if rev.ub_sum {
                (bytes(m + r.max(m)), r > m)
            } else {
                (bytes(r), bytes(r) > v1)
            };
            self.rs.ev_bind_d += 1;
            if binds {
                self.rs.ev_bind_n += 1;
            }
            if bw > 0 {
                target = if rev.ub_noa { term } else { term + a };
            }
        }
        if rev.fill_evidence || rev.fill_evidence_pk {
            let bru = (self.max_bandwidth.get_estimate() as u128 * self.rs.ru.as_micros() / 1_000_000) as u64;
            self.rs.ev_bind_d += 1;
            if bru > target {
                self.rs.ev_bind_n += 1;
                target = bru;
            }
        }
        target
    }

    /// fill_evidence: judge the round that just ended (this event starts the
    /// next one) and keep the open round's accumulators. Runs before the
    /// window is recomputed and before `prev_in_flight_count` is overwritten.
    #[cfg(test)]
    fn evidence_round(&mut self, a_e: Instant, is_round_start: bool, bytes_acked: u64, in_flight: u64, al: bool) {
        let rev = self.config.rev;
        if !(rev.fill_evidence || rev.fill_evidence_pk) {
            return;
        }
        if is_round_start {
            if let (Some(t0), true) = (self.rs.rd_start, self.mode == Mode::ProbeBw && self.is_at_full_bandwidth) {
                let dur = a_e.saturating_duration_since(t0);
                self.rs.ev_rounds[0] += 1;
                if !self.rs.rd_al {
                    self.rs.ev_rounds[1] += 1;
                    let before = if rev.fill_evidence_pk { in_flight + bytes_acked } else { self.prev_in_flight_count };
                    if before + self.current_mtu >= self.window() {
                        self.rs.ev_rounds[2] += 1;
                        let b = self.max_bandwidth.get_estimate() as u128;
                        if (self.rs.rd_delivered as u128) * 1_000_000 < b * dur.as_micros() {
                            self.rs.ev_rounds[3] += 1;
                            self.rs.ru = self.rs.ru.max(dur);
                        }
                    }
                }
            }
            self.rs.rd_start = Some(a_e);
            self.rs.rd_delivered = bytes_acked;
            self.rs.rd_al = al;
        } else {
            if self.rs.rd_start.is_none() {
                self.rs.rd_start = Some(a_e);
            }
            self.rs.rd_delivered += bytes_acked;
            self.rs.rd_al |= al;
        }
    }

    /// The `[QCC]` gauge: the controller's own model, read off a clone.
    pub(crate) fn qcc(&self) -> Qcc {
        Qcc {
            mode: match self.mode {
                Mode::Startup => 'S',
                Mode::Drain => 'D',
                Mode::ProbeBw => 'B',
                Mode::ProbeRtt => 'R',
            },
            rt_us: self.min_rtt.as_micros() as u64,
            sr_us: self.smoothed_loop.as_micros() as u64,
            bw: self.max_bandwidth.get_estimate(),
            quinn_min_us: self.quinn_min_rtt.as_micros() as u64,
            qrn: self.probe_rtt_entries,
            qrus: self.probe_rtt_us_done
                + match (self.mode, self.probe_rtt_entered_at, self.last_event_at) {
                    (Mode::ProbeRtt, Some(a), Some(b)) => b.saturating_duration_since(a).as_micros() as u64,
                    _ => 0,
                },
            qrb: self.probe_rtt_bytes,
            qab: self.acked_bytes,
            qal: self.max_bandwidth.al_witness(),
            qage_us: match (self.min_rtt_stamp, self.last_event_at) {
                (Some(t), Some(a)) => a.saturating_duration_since(t).as_micros() as u64,
                _ => 0,
            },
        }
    }

    /// Outstanding send-state snapshots (what `congestion_state()` clones).
    #[cfg(test)]
    pub(crate) fn tracked_records(&self) -> usize {
        self.max_bandwidth.sent.len()
    }

    /// Bytes the controller was told were sent (the unit witness).
    #[cfg(test)]
    pub(crate) fn ctl_sent_bytes(&self) -> u64 {
        self.max_bandwidth.sent_bytes()
    }

    /// DIAG snapshot of the sampler (nsbench48).
    #[cfg(test)]
    pub(crate) fn max_bandwidth_diag(&self) -> (u64, u64, u64, usize) {
        self.max_bandwidth.rs_diag()
    }

    /// Test seam: plant the min-RTT model `d`, fresh as of the controller's
    /// clock. Pre-fix this sets `min_rtt` and the ProbeRtt stamp; post-fix it
    /// seeds the windowed filter. Tests using it are identical on both trees.
    #[cfg(test)]
    pub(crate) fn plant_min_rtt(&mut self, d: Duration) {
        self.min_rtt = d;
        self.min_rtt_stamp = Some(self.config.clk());
    }

    fn enter_startup_mode(&mut self) {
        self.mode = Mode::Startup;
        self.pacing_gain = self.high_gain;
        self.cwnd_gain = self.high_cwnd_gain;
    }

    fn enter_probe_bandwidth_mode(&mut self, now: Instant) {
        self.mode = Mode::ProbeBw;
        self.cwnd_gain = K_DERIVED_HIGH_CWNDGAIN;
        self.last_cycle_start = Some(now);
        // Pick a random offset for the gain cycle out of {0, 2..7} range. 1 is
        // excluded because in that case increased gain and decreased gain would not
        // follow each other.
        let mut rand_index = self
            .random_number_generator
            .gen_range(0..K_PACING_GAIN.len() as u8 - 1);
        if rand_index >= 1 {
            rand_index += 1;
        }
        self.current_cycle_offset = rand_index;
        self.pacing_gain = K_PACING_GAIN[rand_index as usize];
    }

    fn update_recovery_state(&mut self, is_round_start: bool) {
        // Exit recovery when there are no losses for a round.
        if self.loss_state.has_losses() {
            self.end_recovery_at_packet_number = self.max_sent_packet_number;
        }
        match self.recovery_state {
            // Enter conservation on the first loss.
            RecoveryState::NotInRecovery if self.loss_state.has_losses() => {
                self.recovery_state = RecoveryState::Conservation;
                // This will cause the |recovery_window| to be set to the
                // correct value in CalculateRecoveryWindow().
                self.recovery_window = 0;
                // Since the conservation phase is meant to be lasting for a whole
                // round, extend the current round as if it were started right now.
                self.current_round_trip_end_packet_number = self.max_sent_packet_number;
            }
            RecoveryState::Growth | RecoveryState::Conservation => {
                if self.recovery_state == RecoveryState::Conservation && is_round_start {
                    self.recovery_state = RecoveryState::Growth;
                }
                // Exit recovery if appropriate.
                if !self.loss_state.has_losses()
                    && self.max_acked_packet_number > self.end_recovery_at_packet_number
                {
                    self.recovery_state = RecoveryState::NotInRecovery;
                }
            }
            _ => {}
        }
    }

    fn update_gain_cycle_phase(&mut self, now: Instant, in_flight: u64) {
        // In most cases, the cycle is advanced after an RTT passes.
        let mut should_advance_gain_cycling = self
            .last_cycle_start
            .map(|last_cycle_start| now.duration_since(last_cycle_start) > self.min_rtt)
            .unwrap_or(false);
        // If the pacing gain is above 1.0, the connection is trying to probe the
        // bandwidth by increasing the number of bytes in flight to at least
        // pacing_gain * BDP.  Make sure that it actually reaches the target, as
        // long as there are no losses suggesting that the buffers are not able to
        // hold that much.
        if self.pacing_gain > 1.0
            && !self.loss_state.has_losses()
            && self.prev_in_flight_count < self.get_target_cwnd(self.pacing_gain)
        {
            should_advance_gain_cycling = false;
        }

        // If pacing gain is below 1.0, the connection is trying to drain the extra
        // queue which could have been incurred by probing prior to it.  If the
        // number of bytes in flight falls down to the estimated BDP value earlier,
        // conclude that the queue has been successfully drained and exit this cycle
        // early.
        if self.pacing_gain < 1.0 && in_flight <= self.get_target_cwnd(1.0) {
            should_advance_gain_cycling = true;
        }

        if should_advance_gain_cycling {
            self.current_cycle_offset = (self.current_cycle_offset + 1) % K_PACING_GAIN.len() as u8;
            self.last_cycle_start = Some(now);
            // Stay in low gain mode until the target BDP is hit.  Low gain mode
            // will be exited immediately when the target BDP is achieved.
            if DRAIN_TO_TARGET
                && self.pacing_gain < 1.0
                && (K_PACING_GAIN[self.current_cycle_offset as usize] - 1.0).abs() < f32::EPSILON
                && in_flight > self.get_target_cwnd(1.0)
            {
                return;
            }
            self.pacing_gain = K_PACING_GAIN[self.current_cycle_offset as usize];
        }
    }

    fn maybe_exit_startup_or_drain(&mut self, now: Instant, in_flight: u64) {
        if self.mode == Mode::Startup && self.is_at_full_bandwidth {
            self.mode = Mode::Drain;
            self.pacing_gain = self.drain_gain;
            self.cwnd_gain = K_DRAIN_CWND_GAIN;
            #[cfg(test)]
            {
                self.rs.ub_active = false;
                self.rs.ub_done = false;
            }
            #[cfg(test)]
            {
                if self.config.rev.drain {
                    self.cwnd_gain = self.high_cwnd_gain;
                }
            }
        }
        #[cfg(test)]
        let drained = self.mode == Mode::Drain && in_flight <= self.get_target_cwnd(1.0);
        #[cfg(test)]
        {
            let rev = self.config.rev;
            let ub = rev.ub_rep || rev.ub_max || rev.ub_sum;
            if drained && ub && !self.rs.ub_active && !self.rs.ub_done {
                // the drain moment: Drain's drained round starts (P_d)
                self.ub_reset();
                self.rs.ub_active = true;
                self.rs.ub_pd = Some(self.max_sent_packet_number);
                self.rs.ub_end = None;
                if !rev.ub_open {
                    return;
                }
            }
            if ub && !rev.ub_open && self.mode == Mode::Drain && !self.rs.ub_done {
                return;
            }
        }
        #[cfg(test)]
        let exit = drained || (self.mode == Mode::Drain && self.rs.ub_done && !self.config.rev.ub_open);
        #[cfg(not(test))]
        let exit = self.mode == Mode::Drain && in_flight <= self.get_target_cwnd(1.0);
        if exit {
            self.enter_probe_bandwidth_mode(now);
            #[cfg(test)]
            {
                if (self.config.rev.fix_loaded_floor || self.config.rev.alt_sum) && self.rs.ld_stage == 0 {
                    self.rs.ld_stage = 1;
                    self.rs.ld_drain_pn = Some(self.max_sent_packet_number);
                }
            }
        }
    }

    /// ProbeRtt: entered when the min filter expires, held for
    /// `probe_rtt_rounds` clean rounds, then m̂ := m̃.
    ///
    /// A clean round is the span between P_d (the largest sent packet number at
    /// the drain moment, the first event with in-flight below the ProbeRtt
    /// window) and E (the largest sent packet number once a packet past P_d
    /// has been acked): every packet in (P_d, E] was sent at the drained
    /// window. The event that sets E does not also end the round.
    fn maybe_enter_or_exit_probe_rtt(
        &mut self,
        a_e: Instant,
        bytes_in_flight: u64,
        min_rtt_expired: bool,
        r_e: Option<Duration>,
    ) {
        if min_rtt_expired && self.mode != Mode::ProbeRtt {
            self.mode = Mode::ProbeRtt;
            self.pacing_gain = 1.0;
            self.probe_rtt_min = None;
            self.probe_rtt_drain_pn = None;
            self.probe_rtt_end_pn = None;
            self.probe_rtt_rounds_done = 0;
            #[cfg(test)]
            self.ub_reset();
            self.probe_rtt_entered_at = Some(a_e);
            self.probe_rtt_entries += 1;
        }
        if self.mode != Mode::ProbeRtt {
            return;
        }
        let Some(p_d) = self.probe_rtt_drain_pn else {
            // The window is kMinimumCongestionWindow-scaled, but we allow an
            // extra packet since QUIC checks CWND before sending a packet. The
            // drain-moment event's own sample is not taken: its packets were
            // sent before the drain.
            if bytes_in_flight < self.get_probe_rtt_cwnd() + self.current_mtu {
                self.probe_rtt_drain_pn = Some(self.max_sent_packet_number);
            }
            return;
        };
        if let Some(r) = r_e {
            self.probe_rtt_min = Some(self.probe_rtt_min.map_or(r, |m| m.min(r)));
            // ub_*: only events that ack a packet past P_d (sent at the drained window)
            #[cfg(test)]
            if self.max_acked_packet_number > p_d {
                self.ub_add(r, bytes_in_flight);
            }
        }
        match self.probe_rtt_end_pn {
            None => {
                if self.max_acked_packet_number > p_d {
                    self.probe_rtt_end_pn = Some(self.max_sent_packet_number);
                }
            }
            Some(e) if self.max_acked_packet_number >= e => {
                self.probe_rtt_rounds_done += 1;
                if self.probe_rtt_rounds_done < self.config.probe_rtt_rounds {
                    self.probe_rtt_drain_pn = Some(e);
                    self.probe_rtt_end_pn = None;
                    return;
                }
                // The fresh minimum replaces whatever m̂ held; with no sample
                // in the round the model is kept.
                if let Some(m) = self.probe_rtt_min {
                    #[cfg(not(test))]
                    {
                        self.min_rtt = m;
                    }
                    #[cfg(test)]
                    {
                        if !self.config.rev.minrtt {
                            self.min_rtt = m;
                        }
                        self.rs.m_ld = m;
                    }
                }
                #[cfg(test)]
                self.ub_finish();
                self.min_rtt_stamp = Some(a_e);
                if let Some(entered) = self.probe_rtt_entered_at.take() {
                    self.probe_rtt_us_done += a_e.saturating_duration_since(entered).as_micros() as u64;
                }
                if !self.is_at_full_bandwidth {
                    self.enter_startup_mode();
                } else {
                    self.enter_probe_bandwidth_mode(a_e);
                }
            }
            Some(_) => {}
        }
    }

    fn get_target_cwnd(&self, gain: f32) -> u64 {
        let bw = self.max_bandwidth.get_estimate();
        // The release expression stays main's verbatim: routing it through a local
        // reorders the inlined loads and changes .text (binid), though not behaviour.
        #[cfg(test)]
        let bdp = self.model_min_rtt().as_micros() as u64 * bw;
        #[cfg(not(test))]
        let bdp = self.min_rtt.as_micros() as u64 * bw;
        let bdpf = bdp as f64;
        let cwnd = ((gain as f64 * bdpf) / 1_000_000f64) as u64;
        // BDP estimate will be zero if no bandwidth samples are available yet.
        if cwnd == 0 {
            return self.init_cwnd;
        }
        cwnd.max(self.min_cwnd)
    }

    /// f: ProbeRtt's window as a fraction of the model target.
    fn probe_rtt_gain(&self) -> f32 {
        #[cfg(test)]
        return self.config.probe_rtt_gain;
        #[cfg(not(test))]
        K_PROBE_RTT_GAIN
    }

    fn get_probe_rtt_cwnd(&self) -> u64 {
        if PROBE_RTT_BASED_ON_BDP {
            return self.get_target_cwnd(self.probe_rtt_gain());
        }
        self.min_cwnd
    }

    fn calculate_pacing_rate(&mut self) {
        let bw = self.max_bandwidth.get_estimate();
        if bw == 0 {
            return;
        }
        let target_rate = (bw as f64 * self.pacing_gain as f64) as u64;
        if self.is_at_full_bandwidth {
            self.pacing_rate = target_rate;
            return;
        }

        // Pace at the rate of initial_window / RTT as soon as RTT measurements are
        // available.
        if self.pacing_rate == 0 && self.min_rtt.as_nanos() != 0 {
            self.pacing_rate =
                RsBandwidthEstimation::bw_from_delta(self.init_cwnd, self.min_rtt).unwrap();
            return;
        }

        // Do not decrease the pacing rate during startup.
        if self.pacing_rate < target_rate {
            self.pacing_rate = target_rate;
        }
    }

    fn calculate_cwnd(&mut self, bytes_acked: u64, excess_acked: u64) {
        #[cfg(test)]
        let (rev_drain, rev_startup) = (self.config.rev.drain, self.config.rev.startup);
        #[cfg(not(test))]
        let (rev_drain, rev_startup) = (false, false);
        match self.mode {
            Mode::ProbeRtt => return,
            // Drain: W = T(1), and the exit test is on the same T(1), the only
            // window form whose exit is reachable under a backlog.
            Mode::Drain if !rev_drain => self.cwnd = self.get_target_cwnd(self.cwnd_gain),
            _ if self.is_at_full_bandwidth => {
                // ProbeBw: W <- min(T(g_c) + A, W + a), A the 10-round max ack height.
                let target_window =
                    self.get_target_cwnd(self.cwnd_gain) + self.ack_aggregation.max_ack_height.get();
                #[cfg(test)]
                let target_window = self.rev_target(target_window);
                self.cwnd = target_window.min(self.cwnd + bytes_acked);
            }
            _ => {
                // Startup (v1 bbr_set_cwnd): grow by the acked bytes only while
                // the window is below the model target (plus the most recent
                // excess acked) or the initial window has not been delivered.
                // Never decreases.
                let target_window = self.get_target_cwnd(self.cwnd_gain) + excess_acked;
                // (rev_startup: quinn compares the gain, not the window, with the byte target.)
                let below = if rev_startup { self.cwnd_gain < target_window as f32 } else { self.cwnd < target_window };
                if below || self.acked_bytes < self.init_cwnd {
                    self.cwnd += bytes_acked;
                }
            }
        }

        // Enforce the limits on the congestion window.
        if self.cwnd < self.min_cwnd {
            self.cwnd = self.min_cwnd;
        }
    }

    fn calculate_recovery_window(&mut self, bytes_acked: u64, bytes_lost: u64, in_flight: u64) {
        if !self.recovery_state.in_recovery() {
            return;
        }
        // Set up the initial recovery window.
        if self.recovery_window == 0 {
            self.recovery_window = self.min_cwnd.max(in_flight + bytes_acked);
            return;
        }

        // Remove losses from the recovery window, while accounting for a potential
        // integer underflow.
        if self.recovery_window >= bytes_lost {
            self.recovery_window -= bytes_lost;
        } else {
            // k_max_segment_size = current_mtu
            self.recovery_window = self.current_mtu;
        }
        // In CONSERVATION mode, just subtracting losses is sufficient.  In GROWTH,
        // release additional |bytes_acked| to achieve a slow-start-like behavior.
        if self.recovery_state == RecoveryState::Growth {
            self.recovery_window += bytes_acked;
        }

        // Sanity checks.  Ensure that we always allow to send at least an MSS or
        // |bytes_acked| in response, whichever is larger.
        self.recovery_window = self
            .recovery_window
            .max(in_flight + bytes_acked)
            .max(self.min_cwnd);
        // Second changed mechanism: floor the recovery window at the rate
        // model's own 1×BDP target once a bandwidth estimate exists.
        // Upstream's quiche-style recovery window requires a loss-free
        // round to exit recovery; with ~7% per-packet GE loss a loss-free
        // round has probability ≈ 0, so the conservation clamp becomes the
        // permanent window and ratchets the controller to ~0.5×BDP —
        // loss-limited Reno-class behavior on a rate-model controller.
        // Linux BBRv1 holds cwnd at the model target through channel loss
        // (loss is not a model signal in v1); this floor restores exactly
        // that semantic: conservation may hold the window at the measured
        // pipe, never clamp it below (paper §8.1 at the substrate: channel
        // loss is the recovery plane's job; congestion
        // evidence is the model's falling bw estimate). When no bandwidth
        // estimate exists yet, get_target_cwnd returns init_cwnd — the
        // floor then keeps startup loss from wedging the handshake window,
        // matching upstream's init_cwnd fallback semantics.
        #[cfg(test)]
        {
            if self.config.rev.recfloor {
                return;
            }
        }
        self.recovery_window = self.recovery_window.max(self.get_target_cwnd(1.0));
    }

    /// <https://datatracker.ietf.org/doc/html/draft-cardwell-iccrg-bbr-congestion-control#section-4.3.2.2>
    fn check_if_full_bw_reached(&mut self, app_limited: bool) {
        if app_limited {
            return;
        }
        let target = (self.bw_at_last_round as f64 * K_STARTUP_GROWTH_TARGET as f64) as u64;
        let bw = self.max_bandwidth.get_estimate();
        if bw >= target {
            self.bw_at_last_round = bw;
            self.round_wo_bw_gain = 0;
            self.ack_aggregation.max_ack_height.reset();
            return;
        }

        self.round_wo_bw_gain += 1;
        if self.round_wo_bw_gain >= K_ROUND_TRIPS_WITHOUT_GROWTH_BEFORE_EXITING_STARTUP as u64
            || (self.recovery_state.in_recovery())
        {
            self.is_at_full_bandwidth = true;
        }
    }
}

impl Controller for BbrRs {
    fn on_sent(&mut self, now: Instant, bytes: u64, last_packet_number: u64) {
        self.max_sent_packet_number = last_packet_number;
        self.max_bandwidth.on_sent(now, bytes);
    }

    fn on_ack(
        &mut self,
        now: Instant,
        sent: Instant,
        bytes: u64,
        app_limited: bool,
        rtt: &RttEstimator,
    ) {
        self.ack(now, sent, bytes, app_limited, rtt.min());
    }

    fn on_end_acks(
        &mut self,
        now: Instant,
        in_flight: u64,
        app_limited: bool,
        largest_packet_num_acked: Option<u64>,
    ) {
        #[cfg(test)]
        {
            let planted = self.config.plant.as_ref().and_then(|p| p.lock().unwrap().take());
            if let Some(d) = planted {
                self.plant_min_rtt(d);
            }
        }
        let event = self.event.take();
        let a_e = event.map_or_else(|| self.config.clk(), |e| e.a_e);
        #[cfg(test)]
        {
            self.rs.stamp_before = self.min_rtt_stamp;
            if now != a_e {
                self.rs.now_ne += 1;
            }
        }

        // v1 bbr_update_min_rtt on the event clock: r_e = a_e - max s_k.
        let min_rtt_expired = self
            .min_rtt_stamp
            .is_some_and(|t| a_e.saturating_duration_since(t) > MIN_RTT_WINDOW);
        if let Some(e) = event {
            let r_e = a_e.saturating_duration_since(e.max_sent);
            self.smoothed_loop = if self.smoothed_loop.is_zero() {
                r_e
            } else {
                // 7/8 old + 1/8 new
                (self.smoothed_loop * 7 + r_e) / 8
            };
            // In ProbeRtt the minimum is m̃ alone; m̂ stays the pre-expiry model
            // the window is built on.
            #[cfg(not(test))]
            {
                if self.mode != Mode::ProbeRtt && (self.min_rtt_stamp.is_none() || r_e <= self.min_rtt) {
                    self.min_rtt = r_e;
                    self.min_rtt_stamp = Some(a_e);
                }
            }
            #[cfg(test)]
            self.rev_min_update(a_e, r_e);
        }

        #[cfg(test)]
        if self.min_rtt_stamp != self.rs.stamp_before {
            // fill_evidence: R_u restarts with m-hat's stamp
            self.rs.ru = Duration::ZERO;
            self.rs.ev_restarts += 1;
        }
        if app_limited {
            self.max_bandwidth.mark_app_limited(in_flight);
        }
        let bytes_acked = self.max_bandwidth.bytes_acked_this_window();
        if self.mode == Mode::ProbeRtt {
            self.probe_rtt_bytes += bytes_acked;
        }
        #[cfg(test)]
        let agg_clock = if self.config.rev.aclock { now } else { a_e };
        #[cfg(not(test))]
        let agg_clock = a_e;
        let excess_acked = self.ack_aggregation.update_ack_aggregation_bytes(
            bytes_acked,
            agg_clock,
            self.round_count,
            self.max_bandwidth.get_estimate(),
        );
        self.max_bandwidth.end_acks(self.round_count, app_limited);
        if let Some(largest_acked_packet) = largest_packet_num_acked {
            self.max_acked_packet_number = largest_acked_packet;
        }

        let mut is_round_start = false;
        if bytes_acked > 0 {
            is_round_start =
                self.max_acked_packet_number > self.current_round_trip_end_packet_number;
            if is_round_start {
                self.current_round_trip_end_packet_number = self.max_sent_packet_number;
                self.round_count += 1;
            }
        }

        #[cfg(test)]
        {
            if self.config.rev.a_linux {
                self.linux_update(bytes_acked, a_e, is_round_start);
            }
            let al = app_limited || self.max_bandwidth.last_ack_app_limited();
            self.evidence_round(a_e, is_round_start, bytes_acked, in_flight, al);
        }

        self.update_recovery_state(is_round_start);

        if self.mode == Mode::ProbeBw {
            self.update_gain_cycle_phase(a_e, in_flight);
        }

        if is_round_start && !self.is_at_full_bandwidth {
            // an app-limited round, by quinn's ack-time bit or by its packets' send-time stamp
            let round_app_limited = app_limited || self.max_bandwidth.last_ack_app_limited();
            self.check_if_full_bw_reached(round_app_limited);
        }

        #[cfg(test)]
        self.ld_update(event.map(|e| a_e.saturating_duration_since(e.max_sent)));
        #[cfg(test)]
        self.ub_round(event.map(|e| a_e.saturating_duration_since(e.max_sent)), in_flight);
        self.maybe_exit_startup_or_drain(a_e, in_flight);

        #[cfg(test)]
        let rev_probertt = self.config.rev.probertt;
        #[cfg(not(test))]
        let rev_probertt = false;
        #[cfg(test)]
        let textbook = self.config.rev.textbook;
        #[cfg(not(test))]
        let textbook = false;
        if textbook {
            #[cfg(test)]
            self.lx_probe_rtt(a_e, in_flight, min_rtt_expired);
        } else if rev_probertt {
            #[cfg(test)]
            self.rev_probe_rtt(now, a_e, is_round_start, in_flight, app_limited);
        } else {
            self.maybe_enter_or_exit_probe_rtt(
                a_e,
                in_flight,
                min_rtt_expired,
                event.map(|e| a_e.saturating_duration_since(e.max_sent)),
            );
        }
        #[cfg(not(test))]
        let _ = now;
        self.last_event_at = Some(a_e);

        // After the model is updated, recalculate the pacing rate and congestion window.
        self.calculate_pacing_rate();
        self.calculate_cwnd(bytes_acked, excess_acked);
        self.calculate_recovery_window(bytes_acked, self.loss_state.lost_bytes, in_flight);

        self.prev_in_flight_count = in_flight;
        self.loss_state.reset();
    }

    fn on_congestion_event(
        &mut self,
        _now: Instant,
        _sent: Instant,
        _is_persistent_congestion: bool,
        lost_bytes: u64,
    ) {
        self.loss_state.lost_bytes += lost_bytes;
    }

    fn on_mtu_update(&mut self, new_mtu: u16) {
        self.current_mtu = new_mtu as u64;
        self.min_cwnd = calculate_min_window(self.current_mtu);
        self.init_cwnd = self.config.initial_window.max(self.min_cwnd);
        self.cwnd = self.cwnd.max(self.min_cwnd);
    }

    fn window(&self) -> u64 {
        #[cfg(test)]
        if self.mode == Mode::ProbeRtt && self.config.rev.textbook {
            return self.min_cwnd;
        }
        if self.mode == Mode::ProbeRtt {
            return self.get_probe_rtt_cwnd();
        } else if self.recovery_state.in_recovery() && self.mode != Mode::Startup {
            return self.cwnd.min(self.recovery_window);
        }
        self.cwnd
    }

    fn metrics(&self) -> ControllerMetrics {
        let mut m = ControllerMetrics::default();
        m.congestion_window = self.window();
        m.ssthresh = None;
        m.pacing_rate = Some(self.pacing_rate * 8);
        m
    }

    fn clone_box(&self) -> Box<dyn Controller> {
        Box::new(self.clone())
    }

    fn initial_window(&self) -> u64 {
        self.config.initial_window
    }

    fn into_any(self: Box<Self>) -> Box<dyn Any> {
        self
    }
}

/// The controller's own model, for the `[QCC]` gauge line.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Qcc {
    /// `S`tartup, `D`rain, `B` (ProbeBw), `R` (ProbeRtt).
    pub mode: char,
    /// m̂ (µs): the controller's min-RTT model.
    pub rt_us: u64,
    /// Smoothed ack-event loop time r_e (µs).
    pub sr_us: u64,
    /// b̂ (bytes/s): the windowed-max delivery rate.
    pub bw: u64,
    /// quinn's own `rtt.min()` (µs), beside m̂.
    pub quinn_min_us: u64,
    /// Cumulative ProbeRtt entries.
    pub qrn: u64,
    /// Cumulative µs spent in ProbeRtt, drain included.
    pub qrus: u64,
    /// Cumulative bytes acked in events that began in ProbeRtt.
    pub qrb: u64,
    /// Cumulative bytes acked in total.
    pub qab: u64,
    /// The min filter's age (µs) at the last ACK event: a_e - t_m.
    pub qage_us: u64,
    /// App-limited witness: sends stamped / bubbles opened / samples rejected as app-limited.
    pub qal: (u64, u64, u64),
}

/// The `[QCC]` read of a connection's controller (`congestion_state()`'s
/// clone): `None` when the connection runs another controller.
pub(crate) fn qcc_of(c: Box<dyn Controller>) -> Option<Qcc> {
    c.into_any().downcast::<BbrRs>().ok().map(|b| b.qcc())
}

impl Qcc {
    /// One path's `[QCC]` block: `p<id>:qm=<S|D|B|R> qrt_us=<m̂> qsr_us=<smoothed
    /// r_e> qbw=<b̂ B/s> qmin_us=<quinn's rtt.min()> qcns=<last>/<reads>/<mean>`,
    /// the last field the host cost (ns) of the `congestion_state()` read.
    pub(crate) fn token(&self, path: u32, last_ns: u64, reads: u64, mean_ns: u64) -> String {
        format!(
            " p{path}:qm={} qrt_us={} qsr_us={} qbw={} qmin_us={} qcns={last_ns}/{reads}/{mean_ns}              qrn={} qrus={} qrb={} qab={} qage_us={} qal={}/{}/{}",
            self.mode, self.rt_us, self.sr_us, self.bw, self.quinn_min_us,
            self.qrn, self.qrus, self.qrb, self.qab, self.qage_us,
            self.qal.0, self.qal.1, self.qal.2
        )
    }
}

/// The ack-side clock: quinn's runtime clock in production, injectable for
/// host tests.
#[derive(Clone)]
pub(crate) struct Clock(Arc<dyn Fn() -> Instant + Send + Sync>);

impl Debug for Clock {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Clock")
    }
}

/// Configuration for the [`BbrRs`] congestion controller (mirrors upstream
/// `BbrConfig`: `initial_window` is the only knob, same default; `clock` is
/// the test seam, inert before the §48 fix).
#[derive(Debug, Clone)]
pub struct BbrRsConfig {
    initial_window: u64,
    /// `None`: `tokio::time::Instant::now().into_std()`, quinn's own runtime
    /// clock (quinn `runtime/tokio.rs`), so it shares a time base with the
    /// send stamps under paused test time.
    clock: Option<Clock>,
    /// `RWM_BBR_PROBERTT_ROUNDS`: the clean rounds ProbeRtt samples before it
    /// installs its minimum (default 1). A diagnostic arm: one rule,
    /// parameterised by the count.
    probe_rtt_rounds: u32,
    /// Test-only override of the ProbeRtt window factor f (mutation checks).
    #[cfg(test)]
    probe_rtt_gain: f32,
    /// Test-only reversion switches (experiment `bbrrs-std`); default = today's code.
    #[cfg(test)]
    pub(crate) rev: Rev,
    /// Test seam: a slot the sim fills; the next ACK event plants it as m̂.
    #[cfg(test)]
    pub(crate) plant: Option<Arc<std::sync::Mutex<Option<Duration>>>>,
    /// Test seam: the over-read witness's sample sink (bbrrs-overread-cause.md).
    #[cfg(test)]
    pub(crate) sample_log: Option<SampleSink>,
}

/// Name of the env var behind [`BbrRsConfig::probe_rtt_rounds`].
const PROBE_RTT_ROUNDS_ENV: &str = "RWM_BBR_PROBERTT_ROUNDS";

/// `RWM_BBR_PROBERTT_ROUNDS` resolved: a positive integer, else 1.
pub(crate) fn resolve_probe_rtt_rounds(raw: Option<&str>) -> u32 {
    raw.and_then(|s| s.trim().parse::<u32>().ok()).filter(|n| *n >= 1).unwrap_or(1)
}

impl Default for BbrRsConfig {
    fn default() -> Self {
        Self {
            initial_window: K_MAX_INITIAL_CONGESTION_WINDOW * BASE_DATAGRAM_SIZE,
            clock: None,
            probe_rtt_rounds: resolve_probe_rtt_rounds(std::env::var(PROBE_RTT_ROUNDS_ENV).ok().as_deref()),
            #[cfg(test)]
            probe_rtt_gain: K_PROBE_RTT_GAIN,
            #[cfg(test)]
            rev: Rev::default(),
            #[cfg(test)]
            plant: None,
            #[cfg(test)]
            sample_log: None,
        }
    }
}

impl BbrRsConfig {
    /// A config whose ack clock is `f` (host tests).
    #[cfg(test)]
    pub(crate) fn with_clock(f: impl Fn() -> Instant + Send + Sync + 'static) -> Self {
        Self { clock: Some(Clock(Arc::new(f))), probe_rtt_rounds: 1, ..Self::default() }
    }

    /// The ProbeRtt round count and window factor under test.
    #[cfg(test)]
    pub(crate) fn with_probe_rtt(mut self, rounds: u32, gain: f32) -> Self {
        self.probe_rtt_rounds = rounds;
        self.probe_rtt_gain = gain;
        self
    }

    /// The reversion switches under test.
    #[cfg(test)]
    pub(crate) fn with_rev(mut self, rev: Rev) -> Self {
        self.rev = rev;
        self
    }

    /// The ProbeRtt round count, for the construction echo.
    pub(crate) fn probe_rtt_rounds(&self) -> u32 {
        self.probe_rtt_rounds
    }

    fn clk(&self) -> Instant {
        match &self.clock {
            Some(c) => (c.0)(),
            None => tokio::time::Instant::now().into_std(),
        }
    }
}

impl ControllerFactory for BbrRsConfig {
    fn build(self: Arc<Self>, _now: Instant, current_mtu: u16) -> Box<dyn Controller> {
        Box::new(BbrRs::new(self, current_mtu))
    }
}

/// One ACK event: a_e = the event clock (read once, at its first callback);
/// `max_sent` = the latest send stamp of a packet newly acked in it.
#[derive(Debug, Clone, Copy)]
struct AckEvent {
    a_e: Instant,
    max_sent: Instant,
}

#[derive(Debug, Default, Copy, Clone)]
struct AckAggregationState {
    max_ack_height: MinMax,
    aggregation_epoch_start_time: Option<Instant>,
    aggregation_epoch_bytes: u64,
}

impl AckAggregationState {
    fn update_ack_aggregation_bytes(
        &mut self,
        newly_acked_bytes: u64,
        now: Instant,
        round: u64,
        max_bandwidth: u64,
    ) -> u64 {
        // Compute how many bytes are expected to be delivered, assuming max
        // bandwidth is correct.
        let expected_bytes_acked = max_bandwidth
            * now
                .saturating_duration_since(self.aggregation_epoch_start_time.unwrap_or(now))
                .as_micros() as u64
            / 1_000_000;

        // Reset the current aggregation epoch as soon as the ack arrival rate is
        // less than or equal to the max bandwidth.
        if self.aggregation_epoch_bytes <= expected_bytes_acked {
            // Reset to start measuring a new aggregation epoch.
            self.aggregation_epoch_bytes = newly_acked_bytes;
            self.aggregation_epoch_start_time = Some(now);
            return 0;
        }

        // Compute how many extra bytes were delivered vs max bandwidth.
        // Include the bytes most recently acknowledged to account for stretch acks.
        self.aggregation_epoch_bytes += newly_acked_bytes;
        let diff = self.aggregation_epoch_bytes - expected_bytes_acked;
        self.max_ack_height.update_max(round, diff);
        diff
    }
}

#[derive(Debug, Clone, Copy, Eq, PartialEq)]
enum Mode {
    // Startup phase of the connection.
    Startup,
    // After achieving the highest possible bandwidth during the startup, lower
    // the pacing rate in order to drain the queue.
    Drain,
    // Cruising mode.
    ProbeBw,
    // Temporarily slow down sending in order to empty the buffer and measure
    // the real minimum RTT.
    ProbeRtt,
}

// Indicates how the congestion control limits the amount of bytes in flight.
#[derive(Debug, Clone, Copy, Eq, PartialEq)]
enum RecoveryState {
    // Do not limit.
    NotInRecovery,
    // Allow an extra outstanding byte for each byte acknowledged.
    Conservation,
    // Allow two extra outstanding bytes for each byte acknowledged (slow
    // start).
    Growth,
}

impl RecoveryState {
    fn in_recovery(&self) -> bool {
        !matches!(self, Self::NotInRecovery)
    }
}

#[derive(Debug, Clone, Default)]
struct LossState {
    lost_bytes: u64,
}

impl LossState {
    fn reset(&mut self) {
        self.lost_bytes = 0;
    }

    fn has_losses(&self) -> bool {
        self.lost_bytes != 0
    }
}

fn calculate_min_window(current_mtu: u64) -> u64 {
    4 * current_mtu
}

// The gain used for the STARTUP, equal to 2/ln(2).
const K_DEFAULT_HIGH_GAIN: f32 = 2.885;
// The newly derived CWND gain for STARTUP, 2.
const K_DERIVED_HIGH_CWNDGAIN: f32 = 2.0;
// Drain's window gain: T(1) (v1 drains with a pacing gain quinn ignores).
const K_DRAIN_CWND_GAIN: f32 = 1.0;
// v1 `bbr_min_rtt_win_sec`.
const MIN_RTT_WINDOW: Duration = Duration::from_secs(10);
// The cycle of gains used during the ProbeBw stage.
const K_PACING_GAIN: [f32; 8] = [1.25, 0.75, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0];

const K_STARTUP_GROWTH_TARGET: f32 = 1.25;
const K_ROUND_TRIPS_WITHOUT_GROWTH_BEFORE_EXITING_STARTUP: u8 = 3;

// Do not allow initial congestion window to be greater than 200 packets.
const K_MAX_INITIAL_CONGESTION_WINDOW: u64 = 200;

const PROBE_RTT_BASED_ON_BDP: bool = true;
// ProbeRtt's window factor f (quinn's "moderate" multiplier).
const K_PROBE_RTT_GAIN: f32 = 0.75;
const DRAIN_TO_TARGET: bool = true;

#[cfg(test)]
mod tests {
    use super::*;

    /// The send ring matches the old BTreeMap semantics (first-at-instant
    /// wins, floor lookup, drop-older) and its overflow rule: drop the oldest,
    /// count it, never panic.
    #[test]
    fn send_ring_semantics_and_overflow() {
        let t0 = Instant::now();
        let at = |i: u64| t0 + Duration::from_nanos(i);
        let rec = |d: u64| SendRecord { delivered: d, delivered_time: t0, first_sent_time: t0, app_limited: false, prev: None };
        let mut r = SendRing::default();
        r.insert_if_absent(at(10), rec(1));
        r.insert_if_absent(at(10), rec(2)); // same instant: first wins
        r.insert_if_absent(at(30), rec(3));
        r.insert_if_absent(at(20), rec(4)); // out of order: placed in order
        assert_eq!(r.len(), 3);
        assert_eq!(r.floor(at(10)).unwrap().1.delivered, 1);
        assert_eq!(r.floor(at(25)).unwrap().1.delivered, 4);
        assert!(r.floor(at(9)).is_none());
        r.drop_older_than(at(20));
        assert_eq!(r.len(), 2);
        assert!(r.floor(at(19)).is_none());

        let mut r = SendRing::default();
        for i in 0..(RS_MAX_TRACKED as u64 + 100) {
            r.insert_if_absent(at(i + 1), rec(i));
        }
        assert_eq!(r.len(), RS_MAX_TRACKED);
        assert_eq!(r.overflow_drops, 100);
        assert_eq!(r.floor(at(RS_MAX_TRACKED as u64 + 100)).unwrap().1.delivered, RS_MAX_TRACKED as u64 + 99);
        assert!(r.floor(at(100)).is_none(), "the oldest 100 were dropped");
        assert!(r.floor(at(101)).is_some());
    }

    const MS: Duration = Duration::from_millis(1);

    /// The law test (mirrors the scheduler's
    /// `rate_sample_anchor_reads_true_btlbw_under_aggregation_and_queue`,
    /// here at the substrate controller): a token-bucket bottleneck that
    /// delivers line-rate ack clusters at the true-link average must read
    /// ≈ the true link, not the cluster rate — the upstream adjacent-event
    /// estimator's ×10 latch is the defect under test.
    #[test]
    fn estimator_reads_true_link_under_token_bucket_ack_clusters() {
        let t0 = Instant::now();
        let mut est = RsBandwidthEstimation::default();
        let rtprop = 10 * MS; // shal8-class propagation floor
        let pkt: u64 = 1200;
        // True link: 100 mbit ≈ 12.5 kB/ms ≈ ~10.4 pkts/ms... model
        // 10 pkts per ms-tick delivered in ONE burst every 10 packets'
        // worth of time: sends paced ~1 pkt / 0.1 ms (sender overshoot is
        // irrelevant to the estimator law), acks arrive as 10-packet
        // clusters with intra-cluster spacing of 1 µs (line rate), one
        // cluster per ms (the token-bucket release cadence).
        let true_rate_bps: f64 = 12_000_000.0 / 8.0 * 8.0; // 12 MB/s in bytes/s ≈ 96 mbit
        // Send phase: 2000 packets, 0.1 ms apart (≈ true link input rate).
        let mut send_t = t0;
        for _ in 0..2000 {
            est.on_sent(send_t, pkt);
            send_t += Duration::from_micros(100);
        }
        // Ack phase: clusters of 10, cluster start lags send by ~RTprop,
        // intra-cluster 1 µs (the aggregation artefact), inter-cluster 1 ms.
        let mut round = 0u64;
        let mut acked = 0u64;
        let mut cluster_t = t0 + rtprop;
        let mut sent_t = t0;
        while acked < 2000 {
            let mut ack_t = cluster_t;
            for _ in 0..10 {
                if acked >= 2000 {
                    break;
                }
                est.on_ack(ack_t, sent_t, pkt, round, false, rtprop);
                ack_t += Duration::from_micros(1);
                sent_t += Duration::from_micros(100);
                acked += 1;
            }
            cluster_t += MS;
            if acked % 200 == 0 {
                round += 1; // ~a round per 200 pkts; irrelevant to the law
            }
        }
        let read = est.get_estimate() as f64;
        assert!(
            read > 0.0,
            "estimator must establish under clustered acks (generated={:?})",
            est.rs_diag()
        );
        // The law: within [0.5x, 2x] of the true link, and never the
        // ×10-class over-read the adjacent-event estimator latches.
        assert!(
            read > 0.5 * true_rate_bps && read < 2.0 * true_rate_bps,
            "burst-robust estimator must read ~the true link under ack \
             clustering: read {read:.0} B/s vs true {true_rate_bps:.0} B/s \
             (diag {:?})",
            est.rs_diag()
        );
    }

    /// Sub-RTprop samples are the aggregation artefact and must be
    /// rejected — an ack cluster acked over µs windows may not move the
    /// filter at all.
    #[test]
    fn estimator_rejects_sub_rtprop_intervals() {
        let t0 = Instant::now();
        let mut est = RsBandwidthEstimation::default();
        let rtprop = 10 * MS;
        let pkt: u64 = 1200;
        // One instantaneous burst of sends, acked 1 µs apart 100 µs later:
        // every sample spans ≪ RTprop.
        for i in 0..20 {
            est.on_sent(t0 + Duration::from_micros(i), pkt);
        }
        let mut ack_t = t0 + Duration::from_micros(100);
        for i in 0..20 {
            est.on_ack(ack_t, t0 + Duration::from_micros(i), pkt, 0, false, rtprop);
            ack_t += Duration::from_micros(1);
        }
        assert_eq!(
            est.get_estimate(),
            0,
            "all sub-RTprop samples must be rejected (diag {:?})",
            est.rs_diag()
        );
        let (generated, rej_interval, _, _) = est.rs_diag();
        assert_eq!(generated, 0);
        assert!(rej_interval > 0, "the interval guard must have fired");
    }

    /// App-limited samples may only raise the filter, never depress it —
    /// and a low app-limited sample is not admitted.
    #[test]
    fn app_limited_samples_are_raise_only() {
        let t0 = Instant::now();
        let mut est = RsBandwidthEstimation::default();
        let rtprop = 10 * MS;
        let pkt: u64 = 1200;
        // Establish a healthy estimate: 100 pkts sent 0.1 ms apart, acked
        // in-flow RTprop later at the same spacing (interval ≈ RTprop+).
        let mut send_t = t0;
        for _ in 0..300 {
            est.on_sent(send_t, pkt);
            send_t += Duration::from_micros(100);
        }
        let mut sent_t = t0;
        let mut ack_t = t0 + rtprop;
        for _ in 0..300 {
            est.on_ack(ack_t, sent_t, pkt, 1, false, rtprop);
            sent_t += Duration::from_micros(100);
            ack_t += Duration::from_micros(100);
        }
        let established = est.get_estimate();
        assert!(established > 0);
        // App-limited dribble at 1/10th the rate: filter must not drop.
        let mut send_t = ack_t + MS;
        for _ in 0..50 {
            est.on_sent(send_t, pkt);
            send_t += MS;
        }
        let mut sent_t = ack_t + MS;
        let mut ack_t2 = ack_t + MS + rtprop;
        for _ in 0..50 {
            est.on_ack(ack_t2, sent_t, pkt, 2, true, rtprop);
            sent_t += MS;
            ack_t2 += MS;
        }
        assert_eq!(
            est.get_estimate(),
            established,
            "an app-limited dribble must not depress the max filter"
        );
    }

    /// Recovery-window floor law: sustained per-round loss must not clamp
    /// the recovery window below the rate model's 1×BDP target — a
    /// loss-free round has probability ~0 at 7% per-packet loss, so
    /// without the floor the conservation clamp becomes the permanent
    /// window (~0.5×BDP).
    #[test]
    fn sustained_loss_cannot_clamp_recovery_below_the_pipe() {
        let cfg = Arc::new(BbrRsConfig::default());
        let mut bbr = BbrRs::new(cfg, 1200);
        let t0 = Instant::now();
        // Established model: RTprop 10 ms, bw 12 MB/s (~100 mbit).
        // m̂ planted through the filter, fresh now: keeps ProbeRtt out of the
        // law under test.
        bbr.plant_min_rtt(10 * MS);
        bbr.max_bandwidth.max_filter.update_max(1, 12_000_000);
        bbr.is_at_full_bandwidth = true;
        bbr.mode = Mode::ProbeBw;
        bbr.cwnd = bbr.get_target_cwnd(2.0);
        let bdp = bbr.get_target_cwnd(1.0); // = bw x RTprop = 120 kB
        // Drive rounds that each carry loss (GE + tail-drop cell class):
        // a link-consistent flight (100 x 1200 B per 10 ms = 12 MB/s, the
        // planted bw) is sent, acked, one loss recorded, batch closed —
        // recovery never sees a loss-free round.
        let mut now = t0;
        let mut pn: u64 = 0;
        for _round in 0..50 {
            now += 10 * MS;
            for _ in 0..100 {
                pn += 1;
                bbr.on_sent(now, 1200, pn);
            }
            bbr.on_congestion_event(now, now, false, 1200);
            // acks driven at the estimator directly — the Controller-level
            // on_ack needs quinn's RttEstimator, whose constructor is
            // private; the recovery law under test lives in
            // on_end_acks/calculate_recovery_window.
            for _ in 0..100 {
                bbr.max_bandwidth
                    .on_ack(now, now - 10 * MS, 1200, bbr.round_count, false, 10 * MS);
            }
            bbr.on_end_acks(now, bdp, false, Some(pn));
            assert!(
                bbr.recovery_state.in_recovery(),
                "test must exercise the recovery-resident regime"
            );
            assert_eq!(bbr.mode, Mode::ProbeBw, "mode drift would void the law");
        }
        assert!(
            bbr.window() >= bdp,
            "recovery-resident window {} clamped below the 1xBDP target {}",
            bbr.window(),
            bdp
        );
    }

    /// The controller wires the estimator into cwnd: under clustered acks
    /// the window must settle in the BDP class, not the ×10 class.
    #[test]
    fn controller_window_tracks_honest_bdp_under_clusters() {
        let cfg = Arc::new(BbrRsConfig::default());
        let mut bbr = BbrRs::new(cfg, 1200);
        // Drive the estimator directly (the controller's cwnd law reads
        // get_target_cwnd = gain × bw × min_rtt): plant an honest bw and a
        // floor, then check the target-cwnd arithmetic stays ~2×BDP class.
        bbr.plant_min_rtt(10 * MS);
        bbr.max_bandwidth.max_filter.update_max(1, 12_000_000); // 12 MB/s
        let target = bbr.get_target_cwnd(2.0);
        let bdp = 12_000_000u64 / 100; // bw × 10 ms = 120 kB
        assert!(
            target >= 2 * bdp * 9 / 10 && target <= 2 * bdp * 11 / 10,
            "target cwnd {target} must be ~2×BDP ({bdp})"
        );
    }

    // ── §48 window-law tests (identical on the pre-fix and post-fix trees) ─

    use std::sync::atomic::{AtomicU64, Ordering};

    /// A controller on an injectable ack clock, driven one ACK event at a
    /// time. `RttEstimator` cannot be built here, so it drives `ack()`.
    struct H {
        bbr: BbrRs,
        base: Instant,
        clock: Arc<AtomicU64>,
        pn: u64,
    }

    impl H {
        fn new() -> Self {
            Self::with_probe_rtt(1, K_PROBE_RTT_GAIN)
        }

        fn with_probe_rtt(rounds: u32, gain: f32) -> Self {
            let base = Instant::now();
            let clock = Arc::new(AtomicU64::new(0));
            let c = clock.clone();
            let cfg = Arc::new(
                BbrRsConfig::with_clock(move || base + Duration::from_nanos(c.load(Ordering::Relaxed)))
                    .with_probe_rtt(rounds, gain),
            );
            Self { bbr: BbrRs::new(cfg, 1200), base, clock, pn: 0 }
        }

        fn at(&self, t: Duration) -> Instant {
            self.base + t
        }

        /// One ACK event at time `t` (>= `rtt`): `n` 1200-B packets sent at
        /// `t - rtt` and acked together. The clock reads `t`, quinn's stamp
        /// is also `t`, quinn's `rtt.min()` is `rtt`.
        fn event(&mut self, t: Duration, rtt: Duration, n: u64, app_limited: bool, in_flight: u64) {
            self.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
            let sent = self.at(t - rtt);
            for _ in 0..n {
                self.pn += 1;
                self.bbr.on_sent(sent, 1200, self.pn);
            }
            for _ in 0..n {
                self.bbr.ack(self.at(t), sent, 1200, app_limited, rtt);
            }
            self.bbr.on_end_acks(self.at(t), in_flight, app_limited, Some(self.pn));
        }
    }

    /// Status §48 test 6. v1 grows the Startup window only while it is below
    /// the model target. The port compared a gain with a byte count (always
    /// true), so with the store keeping the flow app-limited (Startup never
    /// ends) the window was the sum of the acked bytes.
    #[test]
    fn startup_window_is_bounded_by_the_model_target() {
        let mut h = H::new();
        h.bbr.plant_min_rtt(10 * MS);
        h.bbr.max_bandwidth.max_filter.update_max(0, 12_000_000);
        let target = h.bbr.get_target_cwnd(K_DEFAULT_HIGH_GAIN); // 2.885 x 120 kB
        assert!((340_000..=350_000).contains(&target), "plant: target {target}");
        let acked_per_event = 100 * 1200;
        let mut max_e = 0;
        for i in 0..50u32 {
            // app-limited: the full-bandwidth check is skipped, Startup stays
            h.event(10 * MS * (i + 2), 10 * MS, 100, true, 0);
            max_e = max_e.max(h.bbr.ack_aggregation.max_ack_height.get());
        }
        assert_eq!(h.bbr.mode, Mode::Startup, "the regime under test is app-limited Startup");
        let w = h.bbr.window();
        assert!(
            w <= target + max_e + acked_per_event,
            "Startup window {w} exceeds T(2.885) {target} + max excess {max_e} + one event {acked_per_event}"
        );
    }

    /// Status §48 test 7. With in_flight held at the window (a backlog), the
    /// exit test F <= T(1) must be reachable: Drain's window is T(1).
    #[test]
    fn drain_exits_under_a_backlog() {
        let mut h = H::new();
        h.bbr.plant_min_rtt(10 * MS);
        h.bbr.max_bandwidth.max_filter.update_max(0, 12_000_000);
        let (mut full_at, mut bw_at) = (None, None);
        for i in 0..60u32 {
            if h.bbr.is_at_full_bandwidth {
                // a nonzero ack-aggregation term: Drain's window and exit test
                // must both leave it out (T(1), not T(1) + A)
                let round = h.bbr.round_count;
                h.bbr.ack_aggregation.max_ack_height.update_max(round, 50_000);
            }
            let backlog = h.bbr.window(); // in flight held at W
            h.event(10 * MS * (i + 2), 10 * MS, 100, false, backlog);
            assert_ne!(h.bbr.mode, Mode::ProbeRtt, "a ProbeRtt in between voids the test (event {i})");
            if full_at.is_none() && h.bbr.is_at_full_bandwidth {
                full_at = Some(i);
            }
            if full_at.is_some() && bw_at.is_none() && h.bbr.mode == Mode::ProbeBw {
                bw_at = Some(i);
            }
        }
        let f = full_at.expect("full bandwidth never reached: the scenario is broken");
        let b = bw_at.unwrap_or_else(|| {
            panic!(
                "Drain (entered at event {f}) never exited to ProbeBw under a backlog; mode {:?}, W {}, T(1) {}",
                h.bbr.mode,
                h.bbr.window(),
                h.bbr.get_target_cwnd(1.0)
            )
        });
        // events are one m̂ (10 ms) apart
        assert!(b - f <= 3, "Drain took {} m̂ (events {f} -> {b})", b - f);
    }

    /// Status §48 test 8. v1 enters ProbeRtt when the min filter has expired
    /// (no sample at or below m̂ for 10 s), not on a timer.
    #[test]
    fn probe_rtt_fires_only_on_an_expired_min_filter() {
        let mut h = H::new();
        let s = Duration::from_secs;
        let mut entries: Vec<Duration> = Vec::new();
        let mut in_probe_rtt = false;
        let mut run = |h: &mut H, t: Duration, rtt: Duration| {
            h.event(t, rtt, 10, false, 0);
            let now = h.bbr.mode == Mode::ProbeRtt;
            if now && !in_probe_rtt {
                entries.push(t);
            }
            in_probe_rtt = now;
            entries.len()
        };
        // a new minimum every second for 31 s (r_e falls 1 us per second, so
        // the test holds under both `<` and `<=`), from the very first
        // non-app-limited event
        for sec in 1..=31u32 {
            let n = run(&mut h, s(sec as u64), 10 * MS - Duration::from_micros(sec as u64));
            assert_eq!(n, 0, "ProbeRtt at t={sec}s while r_e refreshes the filter every second");
        }
        // refreshes stop (r_e above m̂): exactly one ProbeRtt, when the filter expires
        for sec in 32..=45 {
            run(&mut h, s(sec), 15 * MS);
        }
        assert_eq!(entries.len(), 1, "ProbeRtt entries {entries:?}");
        assert!(
            entries[0] > s(41) && entries[0] <= s(42),
            "ProbeRtt at {:?}, expected at t_m + 10 s = 41 s (first event past it: 42 s)",
            entries[0]
        );
    }

    /// Status §48 follow-up (report only): TIED r_e samples, as a quantised
    /// clock produces. The shipped filter refreshes t_m on `r_e <= m̂` (v1
    /// `bbr_update_min_rtt`), so a recurring minimum keeps it fresh and ProbeRtt
    /// never fires. The §8.4 formula line reads `r_e < m̂`; a strict filter
    /// would restamp only on a new minimum, so on the same samples it expires
    /// 10 s after the first sample and again after every ProbeRtt exit. That
    /// second half is a model of the strict rule (`strict_entries`), not the
    /// controller; the law is not changed.
    #[test]
    fn tied_min_rtt_samples_keep_the_filter_fresh_under_le_and_would_fire_probe_rtt_under_lt() {
        let mut h = H::new();
        let mut entries: Vec<u64> = Vec::new();
        let mut in_probe_rtt = false;
        for sec in 1..=40u64 {
            h.event(Duration::from_secs(sec), 10 * MS, 10, false, 0); // r_e == m̂ every second
            let now = h.bbr.mode == Mode::ProbeRtt;
            if now && !in_probe_rtt {
                entries.push(sec);
            }
            in_probe_rtt = now;
        }
        assert!(entries.is_empty(), "`<=`: ProbeRtt at {entries:?} while the minimum recurs every second");

        // strict `<`: t_m moves only on a new minimum (the first sample), and on ProbeRtt
        // exit one event after entry
        let (mut t_m, mut strict_entries) = (1u64, Vec::new());
        let mut sec = 2;
        while sec <= 40 {
            if sec - t_m > 10 {
                strict_entries.push(sec);
                t_m = sec + 1; // exit one event later restamps
                sec += 1;
            }
            sec += 1;
        }
        println!("[bbr_rs tie] `<=`: ProbeRtt entries {entries:?}; strict `<` (model): {strict_entries:?} over 40 s of tied samples");
        assert_eq!(strict_entries, vec![12, 24, 36]);
    }

    // ── W1 round 2: a one-round, delta-free ProbeRtt (derivation
    //    w1-round2-probertt.md, T1-T3 and the advisor additions) ──

    fn sec(s: u64) -> Duration {
        Duration::from_secs(s)
    }

    impl H {
        /// Plant m̂ = `d`, fresh as of clock time `t0`.
        fn plant_at(&mut self, t0: Duration, d: Duration) {
            self.clock.store(t0.as_nanos() as u64, Ordering::Relaxed);
            self.bbr.plant_min_rtt(d);
        }

        fn in_r(&self) -> bool {
            self.bbr.mode == Mode::ProbeRtt
        }

        /// A free-form ACK event at `t`: send `send` new packets at `t - rtt`,
        /// ack `samples` of them as loop-time samples of `rtt`, and report
        /// `acked` as the largest acked packet number (`None`: no `on_end_acks`
        /// call at all). `samples == 0` with `acked` set is an event without a
        /// sample.
        fn raw(&mut self, t: Duration, rtt: Duration, send: u64, samples: u64, acked: Option<u64>, in_flight: u64) {
            self.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
            let sent = self.at(t.saturating_sub(rtt));
            for _ in 0..send {
                self.pn += 1;
                self.bbr.on_sent(sent, 1200, self.pn);
            }
            for _ in 0..samples {
                self.bbr.ack(self.at(t), sent, 1200, false, rtt);
            }
            if acked.is_some() {
                self.bbr.on_end_acks(self.at(t), in_flight, false, acked);
            }
        }

        /// Events every second up to 9 s past `t0`, then every `step` until the
        /// first event in ProbeRtt (the filter has expired); the loaded `rtt`
        /// never refreshes it. Returns that event's time.
        fn drive_to_entry(&mut self, t0: Duration, step: Duration, rtt: Duration, n: u64, app_limited: bool) -> Duration {
            for k in 1..=9 {
                self.event(t0 + sec(k), rtt, n, app_limited, 0);
                assert!(!self.in_r(), "ProbeRtt at {k} s: the filter has not expired");
            }
            let mut t = t0 + sec(9);
            while t < t0 + sec(13) {
                t += step;
                self.event(t, rtt, n, app_limited, 0);
                if self.in_r() {
                    assert!(t - t0 > sec(10), "ProbeRtt entered at {:?} after the plant, before expiry", t - t0);
                    return t;
                }
            }
            panic!("no ProbeRtt within 13 s of the plant");
        }
    }

    /// W1r2 T1. In ProbeRtt the window is f x b-hat x (the pre-expiry model),
    /// not f x the loaded sample the expiry event carries.
    #[test]
    fn probe_rtt_window_is_f_times_the_pre_expiry_model() {
        let mut h = H::new();
        h.plant_at(sec(1), 10 * MS);
        let mut t = sec(1);
        while !h.in_r() {
            t += 10 * MS;
            assert!(t < sec(13), "no ProbeRtt");
            h.event(t, 25 * MS, 100, false, 1_000_000);
        }
        assert_eq!(t, sec(1) + sec(10) + 10 * MS, "first event past the 10 s window");
        let q = h.bbr.qcc();
        assert!(q.bw >= 1_000_000, "non-vacuity: b-hat {} B/s", q.bw);
        let expect = (0.75f64 * (10_000 * q.bw) as f64 / 1e6) as u64;
        assert!(expect > 4800, "non-vacuity: expected window {expect} above min_cwnd");
        let w = h.bbr.window();
        assert!(w.abs_diff(expect) <= 1, "ProbeRtt window {w}, expected 0.75 x b-hat x 10 ms = {expect} (b-hat {})", q.bw);
        assert_eq!(q.rt_us, 10_000, "m-hat must not be reset to the loaded sample (25 ms) on entry");
    }

    /// W1r2 T2 (anchors 2, 10 and 40 ms): with the drain already met at entry,
    /// ProbeRtt holds exactly one clean round. The entry event is the drain
    /// moment, the next event sets E, the one after exits: time in ProbeRtt =
    /// 2 m-hat.
    #[test]
    fn probe_rtt_holds_one_clean_round_at_two_rtts() {
        for a_us in [2_000u64, 10_000, 40_000] {
            let a = Duration::from_micros(a_us);
            let mut h = H::new();
            h.plant_at(sec(1), a);
            let te = h.drive_to_entry(sec(1), a, 2 * a, 10, false);
            h.event(te + a, a, 10, false, 0);
            assert!(h.in_r(), "anchor {a:?}: left ProbeRtt at entry+1 (E is set there, the exit test runs later)");
            h.event(te + 2 * a, a, 10, false, 0);
            assert!(!h.in_r(), "anchor {a:?}: still in ProbeRtt at entry+2, i.e. 2 m-hat after entry");
            assert_eq!(h.bbr.qcc().rt_us, a_us, "anchor {a:?}: fresh min installed");
        }
    }

    /// The diagnostic arm: one rule, parameterised by the round count. N clean
    /// rounds exit at event 2N after entry.
    #[test]
    fn probe_rtt_round_count_parameter_holds_n_clean_rounds() {
        assert_eq!(resolve_probe_rtt_rounds(None), 1);
        assert_eq!(resolve_probe_rtt_rounds(Some("0")), 1);
        assert_eq!(resolve_probe_rtt_rounds(Some("x")), 1);
        assert_eq!(resolve_probe_rtt_rounds(Some(" 3 ")), 3);
        let a = 10 * MS;
        for n in 1..=3u32 {
            let mut h = H::with_probe_rtt(n, K_PROBE_RTT_GAIN);
            h.plant_at(sec(1), a);
            let te = h.drive_to_entry(sec(1), a, 2 * a, 10, false);
            let mut exit_at = None;
            for k in 1..=(2 * n + 2) {
                h.event(te + a * k, a, 10, false, 0);
                if !h.in_r() {
                    exit_at = Some(k);
                    break;
                }
            }
            assert_eq!(exit_at, Some(2 * n), "{n} clean round(s): exit at event 2N after entry");
        }
    }

    /// W1r2 T3 case A: ProbeRtt installs the min of the clean round's samples
    /// (the drain-moment event's loaded sample excluded), not the loaded
    /// expiry sample.
    #[test]
    fn probe_rtt_exit_installs_the_fresh_round_min() {
        let mut h = H::new();
        h.plant_at(Duration::ZERO, 10 * MS);
        let mut t = Duration::ZERO;
        while !h.in_r() {
            t += 100 * MS;
            assert!(t < sec(13), "no ProbeRtt");
            h.event(t, 25 * MS, 10, false, 0);
        }
        assert_eq!(h.bbr.qcc().rt_us, 10_000, "pre-expiry model kept in ProbeRtt");
        h.event(t + 100 * MS, 12 * MS, 10, false, 0);
        h.event(t + 200 * MS, Duration::from_micros(11_500), 10, false, 0);
        assert!(!h.in_r(), "exit at entry+2");
        for k in 3..6 {
            h.event(t + 100 * MS * k, Duration::from_micros(11_800), 10, false, 0);
        }
        assert_eq!(h.bbr.qcc().rt_us, 11_500, "m-hat is the clean round's min, not the 25 ms expiry sample");
    }

    /// W1r2 T3 case B: a latched-low model (the section 47 scale, 50 us) is
    /// discarded by one drained round.
    #[test]
    fn probe_rtt_refreshes_a_latched_low_min() {
        let mut h = H::new();
        h.plant_at(Duration::ZERO, Duration::from_micros(50));
        let mut t = Duration::ZERO;
        while !h.in_r() {
            t += 100 * MS;
            assert!(t < sec(13), "no ProbeRtt");
            h.event(t, 2 * MS, 100, false, 0);
        }
        assert_eq!(h.bbr.window(), 4800, "0.75 x b-hat x 50 us is below min_cwnd");
        h.event(t + 100 * MS, 2 * MS, 100, false, 0);
        h.event(t + 200 * MS, 2 * MS, 100, false, 0);
        assert!(!h.in_r());
        let q = h.bbr.qcc();
        assert_eq!(q.rt_us, 2_000);
        assert!(h.bbr.window() >= 2 * q.bw * 2 / 1000, "window {} < 2 b-hat m-hat", h.bbr.window());
    }

    /// Advisor (a): expiry on an app-limited leg. Entry reads only the filter
    /// age (it needs no non-app-limited ack), and the clean round's samples
    /// refresh m-hat although every event is app-limited. Before the fix the
    /// expiry event itself reset m-hat to its sample.
    #[test]
    fn probe_rtt_expiry_on_an_app_limited_leg_still_refreshes_m_hat() {
        for idle_gap in [false, true] {
            let mut h = H::new();
            h.plant_at(sec(1), 10 * MS);
            let te = if idle_gap {
                // no ack for 20 s, then the first (app-limited) ack
                h.event(sec(2), 15 * MS, 10, true, 0);
                let t = sec(22);
                h.event(t, 15 * MS, 10, true, 0);
                assert!(h.in_r(), "idle restart: the first ack past expiry enters ProbeRtt");
                t
            } else {
                h.drive_to_entry(sec(1), 100 * MS, 15 * MS, 10, true)
            };
            assert_eq!(h.bbr.qcc().rt_us, 10_000, "idle={idle_gap}: the pre-expiry model, not the expiry sample");
            h.event(te + 100 * MS, 15 * MS, 10, true, 0);
            assert!(h.in_r());
            h.event(te + 200 * MS, 15 * MS, 10, true, 0);
            assert!(!h.in_r(), "idle={idle_gap}: an app-limited leg must still exit at entry+2");
            assert_eq!(h.bbr.qcc().rt_us, 15_000, "idle={idle_gap}: refreshed from the app-limited clean round");
            assert_eq!(h.bbr.qcc().qage_us, 0, "idle={idle_gap}: the stamp restarted at exit");
        }
    }

    /// Advisor (b), all samples lost: the events after the drain carry no
    /// sample. m-hat is kept (never empty or zero) and the state still exits,
    /// on the second event past the drain.
    #[test]
    fn probe_rtt_with_no_post_drain_samples_keeps_m_hat_and_exits() {
        let mut h = H::new();
        h.plant_at(sec(1), 10 * MS);
        let te = h.drive_to_entry(sec(1), 20 * MS, 25 * MS, 10, false);
        for k in 1..=2u32 {
            let top = h.pn + 5;
            h.raw(te + 20 * MS * k, 25 * MS, 5, 0, Some(top), 0);
            if k == 1 {
                assert!(h.in_r(), "E is set at the first post-drain ack");
            }
        }
        assert!(!h.in_r(), "exit at the second event past the drain even with no sample");
        let q = h.bbr.qcc();
        assert_eq!(q.rt_us, 10_000, "no sample: the model is kept");
        assert_eq!(q.qage_us, 0);
    }

    /// Advisor (b), nothing sent after P_d: acks that cover only packets sent
    /// before the drain do not set E, so ProbeRtt waits. The wait is harmless
    /// (the leg is idle) and ends exactly two events after the first
    /// post-drain ack.
    #[test]
    fn probe_rtt_waits_for_the_first_post_drain_ack_then_exits() {
        let mut h = H::new();
        h.plant_at(sec(1), 10 * MS);
        let te = h.drive_to_entry(sec(1), 20 * MS, 25 * MS, 10, false);
        let p_d = h.pn;
        for k in 1..=50u32 {
            let t = te + 100 * MS * k;
            h.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
            h.bbr.ack(h.at(t), h.at(t - 30 * MS), 1200, false, 30 * MS);
            h.bbr.on_end_acks(h.at(t), 0, false, Some(p_d));
            assert!(h.in_r(), "event {k}: no post-drain ack yet");
        }
        let t = te + sec(6);
        h.event(t, 12 * MS, 10, false, 0);
        assert!(h.in_r());
        h.event(t + 20 * MS, 12 * MS, 10, false, 0);
        assert!(!h.in_r());
        assert_eq!(h.bbr.qcc().rt_us, 12_000);
    }

    /// Advisor (c): a loss burst across the markers. The packets after P_d are
    /// lost, then E itself is lost; ProbeRtt still exits at the second acking
    /// event past the drain, with the min over the samples that arrived.
    #[test]
    fn probe_rtt_exits_after_burst_loss_across_the_markers() {
        let mut h = H::new();
        h.plant_at(sec(1), 10 * MS);
        let te = h.drive_to_entry(sec(1), 20 * MS, 25 * MS, 10, false);
        // 30 packets after the drain, all lost
        h.raw(te + 5 * MS, Duration::ZERO, 30, 0, None, 0);
        // 10 more: the first ack past P_d sets E = the last of these
        let top = h.pn + 10;
        h.raw(te + 20 * MS, 12 * MS, 10, 3, Some(top - 7), 0);
        assert!(h.in_r(), "E set, not yet reached");
        let e = h.pn;
        // 30 more, lost (E is among the unacked); then 10 more, the last acked
        h.raw(te + 30 * MS, Duration::ZERO, 30, 0, None, 0);
        let top = h.pn + 10;
        h.raw(te + 60 * MS, 18 * MS, 10, 3, Some(top), 0);
        assert!(top >= e);
        assert!(!h.in_r(), "exit at the first ack >= E, the second acking event after the drain");
        assert_eq!(h.bbr.qcc().rt_us, 12_000, "the min of the samples that arrived (12 ms, 18 ms)");
    }

    /// NO-MODE-SWITCH witness: ProbeRtt reads no dial. The config holds no
    /// delta, rho or hint, and two identical streams give identical windows.
    #[test]
    fn probe_rtt_window_reads_no_dial() {
        let dbg = format!("{:?}", BbrRsConfig::default()).to_lowercase();
        for k in ["delta", "rho", "hint"] {
            assert!(!dbg.contains(k), "{k} in the controller config: {dbg}");
        }
        let trace = || {
            let mut h = H::new();
            h.plant_at(sec(1), 10 * MS);
            let te = h.drive_to_entry(sec(1), 10 * MS, 25 * MS, 20, false);
            let mut v = vec![h.bbr.window()];
            for k in 1..=2 {
                h.event(te + 10 * MS * k, 10 * MS, 20, false, 0);
                v.push(h.bbr.window());
            }
            v
        };
        assert_eq!(trace(), trace());
    }
    // ── §12.1: per-packet app-limited marking (BBR's P.is_app_limited) ────

    /// Execution witness behind `qal=`: an app-limited ack event opens a bubble and the
    /// sends after it are stamped; a never-app-limited run counts 0/0/0.
    #[test]
    fn qal_witness_counts_marked_sends_and_bubbles() {
        let rtt = 10 * MS;
        let mut h = H::new();
        for k in 0..20u32 {
            h.event(rtt + MS * (k * 10), rtt, 10, false, 0);
        }
        assert_eq!(h.bbr.qcc().qal, (0, 0, 0), "never app-limited");

        let mut h = H::new();
        h.event(rtt, rtt, 10, true, 12_000); // bubble opens at the end of this ack event
        let b = h.bbr.qcc().qal;
        assert_eq!((b.0, b.1), (0, 1));
        h.event(rtt + 10 * MS, rtt, 10, true, 12_000); // sends in the bubble are marked
        let q = h.bbr.qcc().qal;
        assert_eq!(q.0, 1, "one record for the same-instant batch of 10 sends: {q:?}");
        assert!(q.1 >= 1, "bubbles_opened {q:?}");
    }


    /// A bursty app-limited flight acked while quinn's bit reads `false` (the ack-time
    /// bit: quinn is still sending, or window- or pacing-blocked) must not lower the
    /// max, even more than one filter window of rounds later. Today the unflagged
    /// sample replaces the expired filter with one frame's delivery rate.
    #[test]
    fn an_app_limited_flight_acked_unflagged_cannot_lower_the_max() {
        let t0 = Instant::now();
        let mut est = RsBandwidthEstimation::default();
        let rtprop = 10 * MS;
        let pkt: u64 = 1200;
        let mut send_t = t0;
        for _ in 0..300 {
            est.on_sent(send_t, pkt);
            send_t += Duration::from_micros(100);
        }
        let mut sent_t = t0;
        let mut ack_t = t0 + rtprop;
        for _ in 0..300 {
            est.on_ack(ack_t, sent_t, pkt, 1, false, rtprop);
            sent_t += Duration::from_micros(100);
            ack_t += Duration::from_micros(100);
        }
        let established = est.get_estimate();
        assert!(established > 0);
        // The connection reports app-limited at the end of this ack event, with one flight outstanding.
        est.mark_app_limited(50 * pkt);
        // The burst: sent inside the bubble, spaced like a frame (1/10 of the rate), acked unflagged
        // 20 rounds later (the filter's window is 10).
        let mut send_t = ack_t + MS;
        for _ in 0..50 {
            est.on_sent(send_t, pkt);
            send_t += MS;
        }
        let mut sent_t = ack_t + MS;
        let mut ack_t2 = ack_t + MS + rtprop;
        for _ in 0..50 {
            est.on_ack(ack_t2, sent_t, pkt, 21, false, rtprop);
            sent_t += MS;
            ack_t2 += MS;
        }
        assert_eq!(est.get_estimate(), established, "unflagged acks of an app-limited flight depressed the max");
    }

    /// Startup must not leave on an app-limited round: three ack events, the first
    /// reporting app-limited with a flight outstanding, then two the connection
    /// reports unflagged (the second with a loss, so recovery is entered). Every packet
    /// of those flights was sent inside the bubble.
    #[test]
    fn startup_does_not_exit_on_an_app_limited_round() {
        let mut h = H::new();
        h.bbr.plant_min_rtt(10 * MS);
        h.event(10 * MS * 2, 10 * MS, 100, true, 100 * 1200);
        h.event(10 * MS * 3, 10 * MS, 100, false, 100 * 1200);
        // a loss in the next flight: recovery, which is what ends Startup on an unflagged round
        let t = 10 * MS * 4;
        h.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
        let sent = h.at(t - 10 * MS);
        for _ in 0..100 {
            h.pn += 1;
            h.bbr.on_sent(sent, 1200, h.pn);
        }
        for _ in 0..100 {
            h.bbr.ack(h.at(t), sent, 1200, false, 10 * MS);
        }
        h.bbr.on_congestion_event(h.at(t), sent, false, 1200);
        h.bbr.on_end_acks(h.at(t), 100 * 1200, false, Some(h.pn));
        assert_eq!(h.bbr.mode, Mode::Startup, "left Startup on a round whose packets were all sent app-limited");
        assert!(!h.bbr.is_at_full_bandwidth);
    }
}
