//! Burst-robust BBR substrate congestion controller, the only controller (ADR-0086, ADR-0091).
//!
//! ADR-0054/0061. quinn's own BBR, NewReno and Cubic are no longer selectable (tag `archive/bl-machine`).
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
//! ADR-0061 (`CopaState::rs_on_delivered`, scheduler, since removed with
//! the Copa feed — the Cardwell/Cheng draft-cheng-iccrg-delivery-rate-estimation
//! sampler): per-flight rate samples
//!     rate = delta_delivered / max(send_elapsed, ack_elapsed)
//! taken against a snapshot of the delivery state at the acked packet's
//! send time, with samples spanning < RTprop rejected (an interval below
//! one propagation RTT cannot estimate the bottleneck — it is the
//! ack-aggregation artefact itself) and app-limited samples admitted
//! raise-only. The `Controller` trait hands `on_ack` the acked packet's
//! send `Instant`, which keys the snapshot ring (packets of one GSO batch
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
//!   round (`PROBE_RTT_ROUNDS` rounds), then m-hat := the min of that
//!   round's loop times and the filter stamp restarts
//!   (docs/derivations/w1-round2-probertt.md).

use std::any::Any;
use std::collections::VecDeque;
use std::fmt::Debug;
use std::sync::Arc;
use std::time::{Duration, Instant};

use quinn_proto::RttEstimator;
use quinn_proto::congestion::{Controller, ControllerFactory, ControllerMetrics};

#[cfg(test)]
mod rev;
#[cfg(test)]
pub(crate) use rev::{EvDiag, Rev};
#[cfg(test)]
use rev::{QuinnBw, RevState};

/// quinn-proto's `BASE_DATAGRAM_SIZE` (private upstream; copied).
const BASE_DATAGRAM_SIZE: u64 = 1200;

// ---------------------------------------------------------------------------
// Windowed max filter — verbatim port of quinn-proto bbr/min_max.rs
// (Kathleen Nichols' algorithm; round-count windowed, window = 10 rounds).
// ---------------------------------------------------------------------------

#[derive(Copy, Clone, Debug, Default)]
struct MinMaxSample {
    /// round number, not a timestamp
    time: u64,
    value: u64,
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
    #[cfg(test)]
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
/// real RTprop sample exists (the former scheduler `rs_on_delivered`).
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
    /// The pipe was found empty at the end of an ACK event: the next send restarts it.
    pipe_idle: bool,
    // DIAG counters (test/observability only — never gate control).
    samples_generated: u64,
    samples_rejected_interval: u64,
    samples_rejected_app_limited: u64,
    /// SendRecords inserted stamped app-limited (a same-instant batch shares one record).
    sends_marked: u64,
    /// Test slot: quinn's estimator (`rev.sampler`) or the over-read shadow sampler (`overread`).
    #[cfg(test)]
    quinn: Option<overread::Hook>,
    /// Test switch `rev.al`: ignore the per-packet app-limited stamp.
    #[cfg(test)]
    rev_al: bool,
    /// `mark_app_limited` calls that found no bubble open.
    bubbles_opened: u64,
}

impl RsBandwidthEstimation {
    pub(crate) fn on_sent(&mut self, now: Instant) {
        // Pipe (re)start: nothing tracked in flight -> the send burst and
        // the delivery clock restart here (BBR: if packets_in_flight == 0,
        // C.first_sent_time = C.delivered_time = P.time_sent). The ring is
        // never empty after the first ack (it keeps the last acked record),
        // so a drained pipe is reported by `note_idle`.
        let idle = std::mem::take(&mut self.pipe_idle);
        if self.sent.is_empty() || idle {
            self.first_sent_time = Some(now);
            self.delivered_time = Some(now);
        }
        let first_sent_time = self.first_sent_time.unwrap_or(now);
        let delivered_time = self.delivered_time.unwrap_or(now);
        // First packet of a same-instant batch wins (shared send state).
        let marked = self.app_limited_until.is_some();
        let inserted = self.sent.insert_if_absent(
            now,
            SendRecord { delivered: self.delivered, delivered_time, first_sent_time, app_limited: marked },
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
        // App-limited samples underestimate the pipe (it was starved, not
        // full): admit them only when they raise the filter (BBR
        // §app-limited; the engine rs_* semantics).
        if app_limited && rate <= self.max_filter.get() {
            self.samples_rejected_app_limited += 1;
            return;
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

    /// The connection had nothing in flight at the end of an ACK event: the next
    /// send restarts the pipe.
    pub(crate) fn note_idle(&mut self) {
        self.pipe_idle = true;
    }

    /// Whether the latest acked packet was sent app-limited.
    pub(crate) fn last_ack_app_limited(&self) -> bool {
        self.last_ack_app_limited
    }

    pub(crate) fn bytes_acked_this_window(&self) -> u64 {
        self.delivered - self.acked_at_last_window
    }

    pub(crate) fn end_acks(&mut self) {
        self.acked_at_last_window = self.delivered;
    }

    /// Estimated bottleneck bandwidth, bytes/second.
    pub(crate) fn get_estimate(&self) -> u64 {
        #[cfg(test)]
        {
            if let Some(e) = self.quinn.as_ref().and_then(|q| q.estimate(self.max_filter.get())) {
                return e;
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
// The controller — quinn-proto bbr/mod.rs `Bbr` with the module docs' changes:
// the estimator, the ack clock and the window law. The ProbeBw gain cycle and
// the pacing rate are dropped (quinn's pacer reads neither).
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
    cwnd_gain: f32,
    init_cwnd: u64,
    min_cwnd: u64,
    /// In-flight before the event's acks (read by the test variants only).
    #[cfg(test)]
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
    /// Gauges (no decision reads them): `qidr`, `note_idle` calls, i.e. ACK events that ended with nothing in
    /// flight, each marking the pipe for a restart at the next send; `qnfs`, round starts inside ProbeRtt whose
    /// full-bandwidth test was skipped.
    idle_restarts: u64,
    nofull_skips: u64,
    /// Gauge (no decision reads it): `qsxe`, Startup ACK events that did not grow the window
    /// but would have under the port's target T(2.885) + excess_acked.
    startup_excess_holds: u64,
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
    max_acked_packet_number: u64,
    max_sent_packet_number: u64,
    /// DIAG (cap-seam, never merged): ACK events with the cap below the model window / all ACK events.
    cap_bound: u64,
    cap_total: u64,
    /// SCREEN (jcap): the cap's state and gauges (`JCap`).
    jc: JCap,
    end_recovery_at_packet_number: u64,
    cwnd: u64,
    current_round_trip_end_packet_number: u64,
    round_count: u64,
    bw_at_last_round: u64,
    round_wo_bw_gain: u64,
    ack_aggregation: AckAggregationState,
    #[cfg(test)]
    rs: RevState,
}

impl BbrRs {
    /// Construct a state using the given `config` and path MTU
    pub fn new(config: Arc<BbrRsConfig>, current_mtu: u16) -> Self {
        let initial_window = config.initial_window;
        #[cfg_attr(not(test), allow(unused_mut))]
        let mut this = Self {
            config,
            current_mtu: current_mtu as u64,
            max_bandwidth: RsBandwidthEstimation::default(),
            cap_bound: 0,
            cap_total: 0,
            // θ = 1 until a round has measured b̂'s growth (jcap2 reads θ before the first round start).
            jc: JCap { theta: 1.0, theta2: 1.0, phi: 1.0, ..JCap::default() },
            acked_bytes: 0,
            mode: Mode::Startup,
            loss_state: Default::default(),
            recovery_state: RecoveryState::NotInRecovery,
            recovery_window: 0,
            is_at_full_bandwidth: false,
            cwnd_gain: K_DEFAULT_HIGH_GAIN,
            init_cwnd: initial_window,
            min_cwnd: calculate_min_window(current_mtu as u64),
            #[cfg(test)]
            prev_in_flight_count: 0,
            probe_rtt_min: None,
            probe_rtt_drain_pn: None,
            probe_rtt_end_pn: None,
            probe_rtt_rounds_done: 0,
            probe_rtt_entered_at: None,
            probe_rtt_entries: 0,
            probe_rtt_us_done: 0,
            probe_rtt_bytes: 0,
            idle_restarts: 0,
            nofull_skips: 0,
            startup_excess_holds: 0,
            last_event_at: None,
            min_rtt: Default::default(),
            min_rtt_stamp: None,
            event: None,
            smoothed_loop: Default::default(),
            quinn_min_rtt: Default::default(),
            max_acked_packet_number: 0,
            max_sent_packet_number: 0,
            end_recovery_at_packet_number: 0,
            cwnd: initial_window,
            current_round_trip_end_packet_number: 0,
            round_count: 0,
            bw_at_last_round: 0,
            round_wo_bw_gain: 0,
            ack_aggregation: AckAggregationState::default(),
            #[cfg(test)]
            rs: RevState::default(),
        };
        #[cfg(test)]
        {
            // The slot carries rev.sampler's QuinnBw or the over-read shadow
            // (bbrrs-overread-cause.md); `Hook::new` picks from the config.
            this.max_bandwidth.quinn = overread::Hook::new(&this.config);
            this.max_bandwidth.rev_al = this.config.rev.al;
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
                // quinn closes every ACK batch with `on_end_acks` at once; an event
                // open for seconds missed its close and would carry a stale a_e.
                debug_assert!(
                    self.config.clk().saturating_duration_since(e.a_e) < Duration::from_secs(1),
                    "ACK event left open: on_end_acks did not close it"
                );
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
                q.on_ack(now, a_e, sent, bytes, round, app_limited, self.min_rtt);
            }
            if self.config.rev.minrtt && (self.rev_min_rtt_expired(now, app_limited) || self.min_rtt > quinn_min) {
                self.min_rtt = quinn_min;
            }
        }
        #[cfg(not(test))]
        let _ = now;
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
            qidr: self.idle_restarts,
            qage_us: match (self.min_rtt_stamp, self.last_event_at) {
                (Some(t), Some(a)) => a.saturating_duration_since(t).as_micros() as u64,
                _ => 0,
            },
            qnfs: self.nofull_skips,
            qsxe: self.startup_excess_holds,
            wd_w: self.window(),
            wd_cap: self.wd_cap().unwrap_or(0),
            wd_capb: self.cap_bound,
            wd_capt: self.cap_total,
            wd_capw: self.jc.bind_w,
            wd_rh: self.jc.r_hat.map_or(0, |d| d.as_micros() as u64),
            wd_th: (self.jc.theta * 1000.0) as u64,
            wd_jg: [self.jc.ev, self.jc.cold, self.jc.th_pos, self.jc.upd, self.jc.lowered, self.jc.al_rounds, self.jc.last_n as u64],
            wd_j2: [self.jc.floor_ev, self.jc.th_sum, self.jc.step.0, self.jc.step.1, self.jc.cold_bind, self.jc.j3_gt],
            wd_j4: [self.jc.ph_one, self.jc.ph_zero, self.jc.ph_sum, self.jc.rbar_d.map_or(0, |r| (r * 1e6) as u64), (self.jc.phi * 1000.0) as u64],
        }
    }

    /// The window as the base branch computes it (before the DIAG cap seam).
    fn model_window(&self) -> u64 {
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

    /// DIAG cap: (5/4)·b̂·m̂ + min_cwnd; `None` before the first bandwidth sample.
    fn wd_cap(&self) -> Option<u64> {
        let bw = self.max_bandwidth.get_estimate();
        if bw == 0 || self.min_rtt.is_zero() {
            return None;
        }
        if self.config.wd_jcap2 || self.config.wd_jcap3 || self.config.wd_jcap4 || self.config.wd_jcap5 {
            return Some(self.jcap2(bw).0);
        }
        if self.config.wd_jcap {
            return Some(self.jcap(bw));
        }
        Some((WD_CAP_GAIN * bw as f64 * self.min_rtt.as_secs_f64()) as u64 + self.min_cwnd)
    }

    /// SCREEN jcap: C = b̂·(R̂ + (g(θ) − 1)·m̂) + W_min, g(θ) = g_p + θ·(g_s − g_p).
    /// No R̂ yet: R̂ := m̂ and θ := 1 (the Startup gain), i.e. C = g_s·b̂·m̂ + W_min.
    fn jcap(&self, bw: u64) -> u64 {
        let m = self.min_rtt.as_secs_f64();
        let (r, th) = match self.jc.r_hat {
            Some(r) => (r.as_secs_f64(), self.jc.theta),
            None => (m, 1.0),
        };
        let g = WD_CAP_GAIN + th * (K_DEFAULT_HIGH_GAIN as f64 - WD_CAP_GAIN);
        (bw as f64 * (r + (g - 1.0) * m)) as u64 + self.min_cwnd
    }

    /// SCREEN jcap2 (cap-law-2): C = max(b̂·(R̂ + (g(θ) − 1)·m̂), θ·W_s) + W_min, W_s = 2·init_cwnd: the window
    /// main's Startup reaches regardless of b̂ (it grows by every acked byte until init_cwnd is delivered).
    /// No R̂ yet: R̂ + (g(θ) − 1)·m̂ := g_s·m̂ (J's cold margin); θ is measured in both states (1 until a round
    /// has measured b̂'s growth). So with no R̂ and b̂ still growing, C = max(g_s·b̂·m̂, W_s) + W_min.
    /// Returns (C, whether the floor term is the larger).
    ///
    /// jcap4 (lowdelay-round): the probe gain's gate is φ, not θ: g(φ) = g_p + φ·(g_s − g_p), with
    /// φ = clamp(1 − (r̄ − R̄_d)/((g_p − 1)·m̂), 0, 1), r̄ the last round's mean loop and R̄_d the latest drained
    /// round's mean loop (`JCap::round_phi`). The floor θ·W_s is J2's.
    fn jcap2(&self, bw: u64) -> (u64, bool) {
        let m = self.min_rtt.as_secs_f64();
        let th = self.jc.theta;
        let tg = if self.config.wd_jcap4 { self.jc.phi } else { th };
        let span = match self.jc.r_hat {
            Some(r) => r.as_secs_f64() + (WD_CAP_GAIN + tg * (K_DEFAULT_HIGH_GAIN as f64 - WD_CAP_GAIN) - 1.0) * m,
            None => K_DEFAULT_HIGH_GAIN as f64 * m,
        };
        let rate = (bw as f64 * span) as u64;
        // jcap5: the floor's gate is max(θ, φ) once R̂ (and with it R̄_d) exists; the cold form keeps θ.
        let tf = if self.config.wd_jcap5 && self.jc.r_hat.is_some() && self.jc.rbar_d.is_some() { th.max(self.jc.phi) } else { th };
        let floor = (tf * (2 * self.init_cwnd) as f64) as u64;
        (rate.max(floor) + self.min_cwnd, floor > rate)
    }

    /// DIAG bind gauge, once per ACK event (computed with the seam on or off): bound = the cap is
    /// below the model window.
    fn wd_cap_gauge(&mut self) {
        self.cap_total += 1;
        if self.wd_cap().is_some_and(|c| c < self.model_window()) {
            self.cap_bound += 1;
            if !self.jc.ev_al {
                self.jc.bind_w += 1;
            }
        }
        self.jc.ev += 1;
        self.jc.th_sum += (self.jc.theta * 1000.0) as u64;
        let bw = self.max_bandwidth.get_estimate();
        if self.config.wd_jcap4 || self.config.wd_jcap5 {
            self.jc.ph_sum += (self.jc.phi * 1000.0) as u64;
            self.jc.ph_one += (self.jc.phi >= 0.999) as u64;
            self.jc.ph_zero += (self.jc.phi <= 0.001) as u64;
        }
        if (self.config.wd_jcap2 || self.config.wd_jcap3 || self.config.wd_jcap4 || self.config.wd_jcap5) && bw > 0 && !self.min_rtt.is_zero() {
            let (c, fl) = self.jcap2(bw);
            self.jc.floor_ev += fl as u64;
            if self.jc.r_hat.is_none() && c < self.model_window() {
                self.jc.cold_bind += 1;
            }
        }
        match self.jc.r_hat {
            None => self.jc.cold += 1,
            Some(_) if self.jc.theta > 0.0 => self.jc.th_pos += 1,
            Some(_) => {}
        }
    }

    fn enter_startup_mode(&mut self) {
        self.mode = Mode::Startup;
        self.cwnd_gain = K_DEFAULT_HIGH_GAIN;
    }


    fn enter_probe_bandwidth_mode(&mut self) {
        self.mode = Mode::ProbeBw;
        self.cwnd_gain = K_DERIVED_HIGH_CWNDGAIN;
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

    fn maybe_exit_startup_or_drain(&mut self, in_flight: u64) {
        if self.mode == Mode::Startup && self.is_at_full_bandwidth {
            self.mode = Mode::Drain;
            self.cwnd_gain = K_DRAIN_CWND_GAIN;
            #[cfg(test)]
            {
                self.rs.ub_active = false;
                self.rs.ub_done = false;
            }
            #[cfg(test)]
            {
                if self.config.rev.drain {
                    self.cwnd_gain = K_DEFAULT_HIGH_GAIN;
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
            self.enter_probe_bandwidth_mode();
            // jcap: Drain's exit is a drain moment; the round of packets sent after it is a drained round.
            self.jc.start(self.max_sent_packet_number);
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
            self.probe_rtt_min = None;
            self.probe_rtt_drain_pn = None;
            self.probe_rtt_end_pn = None;
            self.probe_rtt_rounds_done = 0;
            #[cfg(test)]
            self.ub_reset();
            self.probe_rtt_entered_at = Some(a_e);
            self.probe_rtt_entries += 1;
            self.jc.open = false;
            self.jc.reset_acc();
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
            if self.max_acked_packet_number > p_d {
                self.jc.add(r);
            }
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
                self.jc.finish();
                if let Some(entered) = self.probe_rtt_entered_at.take() {
                    self.probe_rtt_us_done += a_e.saturating_duration_since(entered).as_micros() as u64;
                }
                if !self.is_at_full_bandwidth {
                    self.enter_startup_mode();
                } else {
                    self.enter_probe_bandwidth_mode();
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
        self.get_target_cwnd(self.probe_rtt_gain())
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
                // the window is below the model target or the initial window has
                // not been delivered. Never decreases. No ack-aggregation term:
                // v1 adds it only once the pipe is full (bbr_ack_aggregation_cwnd),
                // Chromium's enable_ack_aggregation_during_startup defaults off;
                // quinn's port added the event's excess, so every ACK burst raised
                // the target and the never-decrease rule kept it.
                let target_window = self.get_target_cwnd(self.cwnd_gain);
                // (rev_startup: quinn compares the gain, not the window, with its byte target.)
                let below = if rev_startup {
                    self.cwnd_gain < (target_window + excess_acked) as f32
                } else {
                    self.cwnd < target_window
                };
                let grow = below || self.acked_bytes < self.init_cwnd;
                // `qsxe`: the events the port's excess term would have grown.
                if !grow && self.cwnd < target_window + excess_acked {
                    self.startup_excess_holds += 1;
                }
                if grow {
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

    /// v1 `bbr_update_min_rtt` on the event clock, plus the smoothed loop time.
    /// Returns whether the min filter had expired before this event's refresh.
    fn update_min_rtt(&mut self, a_e: Instant, r_e: Option<Duration>) -> bool {
        #[cfg(test)]
        {
            self.rs.stamp_before = self.min_rtt_stamp;
        }
        let min_rtt_expired = self
            .min_rtt_stamp
            .is_some_and(|t| a_e.saturating_duration_since(t) > MIN_RTT_WINDOW);
        if let Some(r_e) = r_e {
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
        min_rtt_expired
    }

    /// The event's delivery accounting and round clock. Returns
    /// `(bytes acked in the event, excess acked, is_round_start)`.
    fn update_round(
        &mut self,
        now: Instant,
        a_e: Instant,
        in_flight: u64,
        app_limited: bool,
        largest_packet_num_acked: Option<u64>,
    ) -> (u64, u64, bool) {
        if app_limited {
            self.max_bandwidth.mark_app_limited(in_flight);
        }
        if in_flight == 0 {
            self.max_bandwidth.note_idle();
            self.idle_restarts += 1;
        }
        let bytes_acked = self.max_bandwidth.bytes_acked_this_window();
        if self.mode == Mode::ProbeRtt {
            self.probe_rtt_bytes += bytes_acked;
        }
        #[cfg(test)]
        let agg_clock = if self.config.rev.aclock { now } else { a_e };
        #[cfg(not(test))]
        let agg_clock = {
            let _ = now;
            a_e
        };
        let excess_acked = self.ack_aggregation.update_ack_aggregation_bytes(
            bytes_acked,
            agg_clock,
            self.round_count,
            self.max_bandwidth.get_estimate(),
        );
        self.max_bandwidth.end_acks();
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
        (bytes_acked, excess_acked, is_round_start)
    }

    /// The mode machine: recovery state, Startup's full-bandwidth test, Drain's
    /// exit, ProbeRtt.
    #[allow(clippy::too_many_arguments)]
    fn update_model(
        &mut self,
        now: Instant,
        a_e: Instant,
        r_e: Option<Duration>,
        in_flight: u64,
        app_limited: bool,
        is_round_start: bool,
        min_rtt_expired: bool,
    ) {
        self.update_recovery_state(is_round_start);

        // Rounds inside ProbeRtt run at the ProbeRtt window: flat bandwidth there says
        // nothing about the pipe (the app-limited mark is not affected).
        let nofull = self.mode == Mode::ProbeRtt;
        if is_round_start && !self.is_at_full_bandwidth && !nofull {
            // an app-limited round, by quinn's ack-time bit or by its packets' send-time stamp
            let round_app_limited = app_limited || self.max_bandwidth.last_ack_app_limited();
            self.check_if_full_bw_reached(round_app_limited);
        } else if nofull && is_round_start && !self.is_at_full_bandwidth {
            self.nofull_skips += 1;
        }

        #[cfg(test)]
        self.ld_update(r_e);
        #[cfg(test)]
        self.ub_round(r_e, in_flight);
        self.maybe_exit_startup_or_drain(in_flight);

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
            self.maybe_enter_or_exit_probe_rtt(a_e, in_flight, min_rtt_expired, r_e);
        }
        #[cfg(not(test))]
        let _ = now;
        self.last_event_at = Some(a_e);
    }

    /// After the model is updated: the congestion window and the recovery window.
    fn update_window(&mut self, bytes_acked: u64, excess_acked: u64, in_flight: u64) {
        self.calculate_cwnd(bytes_acked, excess_acked);
        self.calculate_recovery_window(bytes_acked, self.loss_state.lost_bytes, in_flight);

        #[cfg(test)]
        {
            self.prev_in_flight_count = in_flight;
        }
        self.loss_state.reset();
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
        #[cfg(test)]
        {
            let app_limited = self.max_bandwidth.app_limited_until.is_some();
            let restart = self.max_bandwidth.pipe_idle; // the main sampler's drained-pipe restart, mirrored by the shadow
            if let Some(q) = self.max_bandwidth.quinn.as_mut() {
                q.on_sent(now, bytes, app_limited, restart);
            }
        }
        #[cfg(not(test))]
        let _ = bytes;
        self.max_bandwidth.on_sent(now);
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
        // r_e: the event's loop time, a_e - max s_k (`None` for an event with no ack callback).
        let r_e = event.map(|e| a_e.saturating_duration_since(e.max_sent));
        #[cfg(test)]
        if now != a_e {
            self.rs.now_ne += 1;
        }

        let min_rtt_expired = self.update_min_rtt(a_e, r_e);
        let (bytes_acked, excess_acked, is_round_start) =
            self.update_round(now, a_e, in_flight, app_limited, largest_packet_num_acked);
        self.jc.ev_al = app_limited || self.max_bandwidth.last_ack_app_limited();
        if is_round_start {
            self.jc.round(self.max_bandwidth.get_estimate(), self.config.wd_jcap3);
        }
        if self.config.wd_jcap3 {
            self.jc.j3(self.max_bandwidth.get_estimate());
        }
        if is_round_start {
            self.jc.round_phi(self.min_rtt.as_secs_f64());
        }
        if let Some(r) = r_e {
            self.jc.rsum += r.as_secs_f64();
            self.jc.rn += 1;
        }
        let open_before = self.jc.open;
        let pre = (self.jc.r_hat.is_none(), self.wd_cap());
        self.update_model(now, a_e, r_e, in_flight, app_limited, is_round_start, min_rtt_expired);
        // jcap: an open Drain-exit round samples from the event after the one that opened it.
        if open_before && self.mode != Mode::ProbeRtt {
            self.jc.sample(r_e, self.max_acked_packet_number, self.max_sent_packet_number);
        }
        // jcap2 gauge: the cap's step when the first R̂ replaces the cold margin (before, after).
        if pre.0 && self.jc.r_hat.is_some() {
            self.jc.step = (pre.1.unwrap_or(0), self.wd_cap().unwrap_or(0));
        }
        self.update_window(bytes_acked, excess_acked, in_flight);
        self.wd_cap_gauge();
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
        let w = self.model_window();
        match self.wd_cap() {
            Some(c) if self.config.wd_cap || self.config.wd_jcap || self.config.wd_jcap2 || self.config.wd_jcap3 || self.config.wd_jcap4 || self.config.wd_jcap5 => w.min(c),
            _ => w,
        }
    }

    fn metrics(&self) -> ControllerMetrics {
        let mut m = ControllerMetrics::default();
        m.congestion_window = self.window();
        m.ssthresh = None;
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
    /// `note_idle` calls: the ACK events that ended with nothing in flight.
    pub qidr: u64,
    /// Round starts inside ProbeRtt whose full-bandwidth test was skipped.
    pub qnfs: u64,
    /// Startup ACK events the port's `+ excess_acked` target would have grown.
    pub qsxe: u64,
    /// DIAG (cap-seam): window() bytes, cap bytes (0 = none), cap-bound ACK events, ACK events.
    pub wd_w: u64,
    pub wd_cap: u64,
    pub wd_capb: u64,
    pub wd_capt: u64,
    /// SCREEN (jcap): ACK events with the cap below the model window and quinn not app-limited
    /// (the bind-fraction gauge's numerator; the denominator is `wd_capt`).
    pub wd_capw: u64,
    /// SCREEN (jcap): R̂ in µs (0 = none), θ × 1000, and the counts
    /// [events, cold events (no R̂), events with θ > 0 and R̂, R̂ updates, updates that lowered R̂,
    /// app-limited (raise-only) rounds, samples in the latest round].
    pub wd_rh: u64,
    pub wd_th: u64,
    pub wd_jg: [u64; 7],
    /// SCREEN (jcap2): [events with the floor θ·W_s the larger term, Σ θ×1000 over events,
    /// cap just before / just after the first R̂ (bytes), cold events with the cap below the model window].
    /// jcap3 appends the count of events with θ_J3 > θ_J2.
    pub wd_j2: [u64; 6],
    /// SCREEN (jcap4): [events with φ = 1, events with φ = 0, Σ φ×1000 over events, R̄_d in µs (0 = none), φ×1000 now].
    pub wd_j4: [u64; 5],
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
        let mut t = format!(
            " p{path}:qm={} qrt_us={} qsr_us={} qbw={} qmin_us={} qcns={last_ns}/{reads}/{mean_ns}              qrn={} qrus={} qrb={} qab={} qage_us={} qal={}/{}/{}",
            self.mode, self.rt_us, self.sr_us, self.bw, self.quinn_min_us,
            self.qrn, self.qrus, self.qrb, self.qab, self.qage_us,
            self.qal.0, self.qal.1, self.qal.2
        );
        // Appended only with the switch on: the switch-off line is unchanged.
        t.push_str(&format!(" qidr={}", self.qidr));
        t.push_str(&format!(" qnfs={}", self.qnfs));
        t.push_str(&format!(" qsxe={}", self.qsxe));
        t.push_str(&format!(" qw={} qcap={} qcapb={} qcapt={}", self.wd_w, self.wd_cap, self.wd_capb, self.wd_capt));
        let g = self.wd_jg;
        t.push_str(&format!(
            " qcapw={} qrh={} qth={} qjg={}/{}/{}/{}/{}/{}/{}",
            self.wd_capw, self.wd_rh, self.wd_th, g[0], g[1], g[2], g[3], g[4], g[5], g[6]
        ));
        let h = self.wd_j2;
        t.push_str(&format!(" qj2={}/{}/{}/{}/{}/{}", h[0], h[1], h[2], h[3], h[4], h[5]));
        let f = self.wd_j4;
        t.push_str(&format!(" qj4={}/{}/{}/{}/{}", f[0], f[1], f[2], f[3], f[4]));
        t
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

/// Configuration for the [`BbrRs`] congestion controller: upstream
/// `BbrConfig`'s `initial_window` (same default), the ProbeRtt round count, and
/// the ack `clock` (injectable for host tests).
#[derive(Debug, Clone)]
pub struct BbrRsConfig {
    initial_window: u64,
    /// `None`: `tokio::time::Instant::now().into_std()`, quinn's own runtime
    /// clock (quinn `runtime/tokio.rs`), so it shares a time base with the
    /// send stamps under paused test time.
    clock: Option<Clock>,
    /// The clean rounds ProbeRtt samples before it installs its minimum
    /// ([`PROBE_RTT_ROUNDS`], 1). One rule, parameterised by the count (tests vary it).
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
    /// Test seam: the over-read shadow sampler's variant and output (bbrrs-overread-cause.md).
    #[cfg(test)]
    pub(crate) overread: Option<overread::OverreadCfg>,
    /// DIAG BRANCH ONLY (cap-seam, never merged): `RWM_WD_CAP=1`, read once, caps window() at
    /// (5/4)·b̂·m̂ + min_cwnd. Off = main's behaviour.
    pub(crate) wd_cap: bool,
    /// SCREEN BRANCH ONLY (cap-law-screen, never merged): `RWM_WD_JCAP=1`, read once: the
    /// jitter-tolerant cap C = b̂·(R̂ + (g(θ) − 1)·m̂) + min_cwnd (scratchpad release/cap-law.md).
    pub(crate) wd_jcap: bool,
    /// SCREEN BRANCH ONLY (cap-law-2-screen, never merged): `RWM_WD_JCAP2=1`, read once: J with the Startup
    /// floor, C = max(b̂·(R̂ + (g(θ) − 1)·m̂), θ·2·init_cwnd) + min_cwnd (scratchpad release/cap-law-2.md).
    pub(crate) wd_jcap2: bool,
    /// SCREEN BRANCH ONLY (cap-law-3-screen, never merged): `RWM_WD_JCAP3=1`: jcap2's cap with θ read on every
    /// ACK event from b̂'s growth over the last K_ROUND_TRIPS_WITHOUT_GROWTH_BEFORE_EXITING_STARTUP rounds.
    pub(crate) wd_jcap3: bool,
    /// SCREEN BRANCH ONLY (lowdelay-screen, never merged): `RWM_WD_JCAP4=1`: jcap2 with the probe gain gated by
    /// φ, the share of the cap's probe margin the last round's mean loop left unused (scratchpad
    /// release/lowdelay-round.md).
    pub(crate) wd_jcap4: bool,
    /// SCREEN BRANCH ONLY (lowdelay-screen, never merged): `RWM_WD_JCAP5=1`: jcap2 with the Startup floor gated by
    /// max(θ, φ) once R̂ exists (scratchpad release/lowdelay-round.md).
    pub(crate) wd_jcap5: bool,
}

/// SCREEN (jcap, never merged): the jitter-tolerant cap's state (scratchpad release/cap-law.md).
#[derive(Debug, Clone, Default)]
struct JCap {
    /// R̂: the largest r_e of the latest drained round (`None` before the first).
    r_hat: Option<Duration>,
    /// The open Drain-exit round: P_d, E, and the accumulator (shared with ProbeRtt's round).
    open: bool,
    pd: u64,
    end: Option<u64>,
    max: Duration,
    n: u32,
    al: bool,
    /// The current event carries quinn's app-limited bit or a stamped app-limited packet.
    ev_al: bool,
    /// θ, set at each round start from b̂'s growth over the round; b̂ at the previous round start.
    theta: f64,
    bw_prev: u64,
    // gauges
    ev: u64,
    cold: u64,
    th_pos: u64,
    bind_w: u64,
    upd: u64,
    lowered: u64,
    al_rounds: u64,
    last_n: u32,
    // jcap2 gauges
    floor_ev: u64,
    th_sum: u64,
    step: (u64, u64),
    cold_bind: u64,
    // jcap3: J2's round-start θ (the comparison), b̂ at the last k+1 round starts, events with θ_J3 > θ_J2
    theta2: f64,
    hist: [u64; J3_HIST],
    hist_n: usize,
    j3_gt: u64,
    // jcap4: the drained round's loop sum, R̄_d (s), the current round's loop sum and count, φ, gauges
    sum: f64,
    rbar_d: Option<f64>,
    rsum: f64,
    rn: u32,
    phi: f64,
    ph_one: u64,
    ph_zero: u64,
    ph_sum: u64,
}

/// b̂ records kept by jcap3: the current round's start and the k rounds before it.
const J3_HIST: usize = K_ROUND_TRIPS_WITHOUT_GROWTH_BEFORE_EXITING_STARTUP as usize + 1;

impl JCap {
    fn reset_acc(&mut self) {
        self.max = Duration::ZERO;
        self.sum = 0.0;
        self.n = 0;
        self.al = false;
    }
    fn start(&mut self, pd: u64) {
        self.reset_acc();
        self.open = true;
        self.pd = pd;
        self.end = None;
    }
    fn add(&mut self, r: Duration) {
        self.max = self.max.max(r);
        self.sum += r.as_secs_f64();
        self.n += 1;
        self.al |= self.ev_al;
    }
    /// One event of the open Drain-exit round (the ProbeRtt round's rule: samples from events that ack a
    /// packet past P_d; E is the largest sent when the first such packet is acked; the round ends once E is acked).
    fn sample(&mut self, r_e: Option<Duration>, max_acked: u64, max_sent: u64) {
        if max_acked > self.pd {
            if let Some(r) = r_e {
                self.add(r);
            }
        }
        match self.end {
            None if max_acked > self.pd => self.end = Some(max_sent),
            Some(e) if max_acked >= e => self.finish(),
            _ => {}
        }
    }
    /// The round ended: R̂ := its largest sample; a round that carried an app-limited event only raises R̂
    /// (it under-reads a dense flight's loop, as an app-limited rate sample under-reads b).
    fn finish(&mut self) {
        self.open = false;
        if self.n == 0 {
            return;
        }
        let new = match (self.al, self.r_hat) {
            (true, Some(r)) => r.max(self.max),
            _ => self.max,
        };
        // jcap4: R̄_d, the same round's mean loop, under R̂'s rule (an app-limited round only raises it).
        let mean = self.sum / self.n as f64;
        self.rbar_d = Some(match (self.al, self.rbar_d) {
            (true, Some(r)) => r.max(mean),
            _ => mean,
        });
        if self.r_hat.is_some_and(|r| new < r) {
            self.lowered += 1;
        }
        self.al_rounds += self.al as u64;
        self.r_hat = Some(new);
        self.upd += 1;
        self.last_n = self.n;
        self.reset_acc();
    }
    /// θ = clamp((b̂(r)/b̂(r−1) − 1)/(g_f − 1), 0, 1), g_f = 5/4; 1 while b̂(r−1) is none.
    /// With `j3` the per-round θ only feeds the comparison gauge (`theta2`); `j3()` owns θ.
    fn round(&mut self, bw: u64, j3: bool) {
        self.theta2 = if self.bw_prev == 0 {
            1.0
        } else {
            ((bw as f64 / self.bw_prev as f64 - 1.0) / (K_STARTUP_GROWTH_TARGET as f64 - 1.0)).clamp(0.0, 1.0)
        };
        if !j3 {
            self.theta = self.theta2;
        }
        self.bw_prev = bw;
        if self.hist_n < J3_HIST {
            self.hist[self.hist_n] = bw;
            self.hist_n += 1;
        } else {
            self.hist.rotate_left(1);
            self.hist[J3_HIST - 1] = bw;
        }
    }
    /// jcap4, at each round start: φ = clamp(1 − (r̄ − R̄_d)/((g_p − 1)·m̂), 0, 1) from the round that just ended
    /// (r̄ its mean loop); φ is held through a round without samples and is 1 until R̄_d exists.
    fn round_phi(&mut self, m: f64) {
        if self.rn > 0 {
            self.phi = match self.rbar_d {
                Some(rd) if m > 0.0 => (1.0 - (self.rsum / self.rn as f64 - rd) / ((WD_CAP_GAIN - 1.0) * m)).clamp(0.0, 1.0),
                _ => 1.0,
            };
        }
        self.rsum = 0.0;
        self.rn = 0;
    }
    /// jcap3: θ = clamp((b̂_now / b̂(r − k) − 1)/(g_f − 1), 0, 1) on every ACK event; the reference is the
    /// oldest of the last k+1 round-start records; θ = 1 with no record or a zero reference.
    fn j3(&mut self, bw: u64) {
        let r = if self.hist_n == 0 { 0 } else { self.hist[0] };
        self.theta = if r == 0 {
            1.0
        } else {
            ((bw as f64 / r as f64 - 1.0) / (K_STARTUP_GROWTH_TARGET as f64 - 1.0)).clamp(0.0, 1.0)
        };
        self.j3_gt += (self.theta > self.theta2) as u64;
    }
}

/// The cap's (5/4) gain: BBR's ProbeBw up-probe pacing gain, used as a window gain.
const WD_CAP_GAIN: f64 = 1.25;


/// The clean rounds ProbeRtt samples before it installs its minimum: a declared count (it was an env diagnostic
/// whose only non-default setter was a closed plan).
pub(crate) const PROBE_RTT_ROUNDS: u32 = 1;

impl Default for BbrRsConfig {
    fn default() -> Self {
        Self {
            initial_window: K_MAX_INITIAL_CONGESTION_WINDOW * BASE_DATAGRAM_SIZE,
            clock: None,
            probe_rtt_rounds: PROBE_RTT_ROUNDS,
            #[cfg(test)]
            probe_rtt_gain: K_PROBE_RTT_GAIN,
            #[cfg(test)]
            rev: Rev::default(),
            #[cfg(test)]
            plant: None,
            #[cfg(test)]
            overread: None,
            wd_cap: std::env::var("RWM_WD_CAP").map(|v| v.trim() == "1").unwrap_or(false),
            wd_jcap: std::env::var("RWM_WD_JCAP").map(|v| v.trim() == "1").unwrap_or(false),
            wd_jcap2: std::env::var("RWM_WD_JCAP2").map(|v| v.trim() == "1").unwrap_or(false),
            wd_jcap3: std::env::var("RWM_WD_JCAP3").map(|v| v.trim() == "1").unwrap_or(false),
            wd_jcap4: std::env::var("RWM_WD_JCAP4").map(|v| v.trim() == "1").unwrap_or(false),
            wd_jcap5: std::env::var("RWM_WD_JCAP5").map(|v| v.trim() == "1").unwrap_or(false),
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
        self.wd_cap |= rev.mcap;
        self.wd_jcap |= rev.jcap;
        self.wd_jcap2 |= rev.jcap2;
        self.wd_jcap3 |= rev.jcap3;
        self.wd_jcap4 |= rev.jcap4;
        self.wd_jcap5 |= rev.jcap5;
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

const K_STARTUP_GROWTH_TARGET: f32 = 1.25;
const K_ROUND_TRIPS_WITHOUT_GROWTH_BEFORE_EXITING_STARTUP: u8 = 3;

// Do not allow initial congestion window to be greater than 200 packets.
const K_MAX_INITIAL_CONGESTION_WINDOW: u64 = 200;

// ProbeRtt's window factor f (quinn's "moderate" multiplier).
const K_PROBE_RTT_GAIN: f32 = 0.75;

#[cfg(test)]
mod tests;

// The over-read shadow sampler (bbrrs-overread-cause.md), test-only.
#[cfg(test)]
#[path = "bbr_rs_overread.rs"]
pub(crate) mod overread;
