//! Recovery-plane laws: timer granularity, multipath recovery
//! suppression, and the laws extracted from the sender loop. Re-exported from
//! `net`.

use super::*;

// ── Timer granularity ─────────────────────────────────────────────────────
//
// (The derived stall threshold `stall_threshold_us`, which re-expressed the
// 3 ms emission-gap literal as a law over a measured interval, was removed
// with its `RWM_SIDLE_DERIVED` gauge; code kept at tag pre-untangle.)

/// The engine's timer granularity (µs) — RFC 9002 §6.1.2 kGranularity,
/// derived rather than borrowed.
///
/// RFC 9002 calls kGranularity system-dependent and recommends 1 ms. Here
/// the finest interval at which any recovery clock can be evaluated is the
/// sender loop's wake period: both timer arms of the send `select!` sleep
/// exactly 1 ms (the pacing refill and the backpressure poll), so a threshold
/// below that cannot be observed. The two coincide at 1 ms.
pub const TIMER_GRANULARITY_US: u64 = 1_000;

/// The sender loop's wake period (µs) as the emission-gap gauge's
/// observation granularity. Same 1 ms, named separately because it plays a
/// different role: `TIMER_GRANULARITY_US` floors a recovery clock,
/// `LOOP_WAKE_US` bounds what the gauge can resolve.
pub(crate) const LOOP_WAKE_US: u64 = 1_000;

// ── Multipath recovery suppression ──────────────────────────────
//
// Under dual-path striping, global recovery clocks inflate the retransmit
// and repair share far above the single-path run of the same config. The
// root defect: recovery clocks are global where multipath demands they be
// per-path (ADR-0059, paper §7.1).
//
// The hole law. A SACK gap is evidence of loss on a single path (FIFO within
// the path); across paths a seq gap is normal — the scheduler created it
// (striping + inter-path delay skew). The age gate (age ≥ max-path-SRTT/2
// since the original send) fires while the symbol's own flight is still in
// the air, and after a retransmit the clock is never reset to the new
// flight, so a scheduler-created gap re-fires every cooldown while copies
// are still flying. The law here is RFC 9002 §6.1.2 time-threshold loss
// detection generalized per path (the packet-threshold channel is not used
// across paths — cross-path seq gaps are the RFC 4737 reordering caveat;
// multipath QUIC solves the same problem with per-path packet-number
// spaces): a reported gap seq is a candidate hole only once its live flight
// (the last (re)send) is older than kTimeThreshold = 9/8 of its own path's
// smoothed RTT, with the per-seq cooldown floor as the kGranularity analog.
// Suppression-only: the receiver's hole-refresh keeps re-advertising, so a
// real hole fires the moment its flight clock expires. N = 1 live path keeps
// the single-path gates bit-exactly (single-path gaps are FIFO-real).
//
// The loss serials are per-path since wire v9. Through v8 `batch_seq` was
// the only sequence on the wire, a global counter, and the receiver's
// per-path `PathBatchTracker` estimated expected symbols from its gaps, so
// under striping every path switch read the other path's run as loss. v9
// stamps a per-path `path_seq` beside it (`BatchCounter::next`) and the
// tracker keys on that, so the default arm's ε̂ is each path's own. (An
// earlier env-gated per-path serial, `RWM_RECOV_MP_SERIAL`, was measured and
// removed: the honest signal re-heated the SRTT/loss-scaled recovery
// cadences that had been tuned against the contaminated values -- sender CPU
// x2.4 and dual-c1 181 -> 134 at L1. v9 makes the honest signal the wire's
// only one, so those cadences are the first thing its VM run must read.)

/// RFC 9002 §6.1.2 time threshold for the flight path: kTimeThreshold (9/8)
/// × max of the two smoothed RTT clocks available for the path (Copa EWMA
/// srtt and the estimator's EWMA app-echo RTT — the analog of
/// `max(smoothed_rtt, latest_rtt)`), floored at `floor_us`, the kGranularity
/// analog (the engine passes `NACK_RETX_COOLDOWN_FLOOR_US`). kTimeThreshold
/// is RFC 9002's empirical recommendation (RACK uses 5/4); only the floor is
/// derived.
///
/// Returns the threshold and whether the floor term won (the `pf=` mechanism
/// gauge: "patience is derived" means the floor term stops winning).
pub fn mp_time_threshold_split(
    srtt_us: u64,
    ewma_rtt_us: u64,
    floor_us: u64,
) -> (u64, bool) {
    let s = srtt_us.max(ewma_rtt_us);
    let clock = s.saturating_mul(9) / 8;
    if clock >= floor_us {
        (clock, false)
    } else {
        (floor_us, true)
    }
}

/// RFC 9002 §6.1.1 packet threshold (kPacketThreshold = 3), generalized per
/// path: the fast loss channel. A seq's original flight on path j is declared
/// lost as soon as ≥3 later path-j symbols are known delivered — same-path
/// FIFO evidence (3 absorbs rare in-path reordering, per the RFC).
/// Scheduler-created cross-path gaps can never trigger it: their same-path
/// successors are exactly as un-arrived as they are. This keeps real-loss
/// recovery latency at about one skew, not a full RTT, under the
/// time-threshold suppression. It judges a flight, original or resend, by
/// the seqs sent after it on its path: those above its m_f
/// ([`flight_order`], paper §7.1).
pub const MP_PACKET_THRESHOLD: usize = 3;

/// m_f of a flight leaving now: the highest source seq emitted so far. Source
/// seqs are emitted in order and each path is FIFO, so the path-p seqs above
/// it are exactly those sent on p after this flight. An original's m_f is its
/// own seq (it is the highest when it leaves).
pub(crate) fn flight_order(source_path_map: &super::seq_ring::SeqRing<u32>, seq: u64) -> u64 {
    source_path_map.last_key().map_or(seq, |h| h.max(seq))
}

/// Fast-loss decision from per-path delivered evidence (sorted seq list):
/// ≥ MP_PACKET_THRESHOLD delivered path-j seqs strictly above `s`.
pub fn mp_fast_lost(delivered_on_path: &[u64], s: u64) -> bool {
    let above = delivered_on_path.len() - delivered_on_path.partition_point(|&x| x <= s);
    above >= MP_PACKET_THRESHOLD
}

/// The seqs the packet-threshold fold has already seen: disjoint,
/// non-adjacent inclusive intervals `lo -> hi`. The cumulative ack folds its
/// whole prefix into one interval ([`mp_evidence_prune`]), so the rest lies
/// between the ack and the highest seq sent.
pub(crate) type EvidenceFolded = std::collections::BTreeMap<u64, u64>;

/// Fold one gap report's SACK ranges, at their full extent, into the
/// per-path packet-threshold evidence D (sorted, ascending), keyed by each
/// seq's ORIGINAL placement path (`source_path_map`; paper §7.1). Membership,
/// not position: a seq enters at most once, on the first report that shows
/// it, whatever earlier reports said about it (`folded`), so a seq that was a
/// hole in one report and delivered in a later one is counted. A seq that has
/// a resend when first folded (`resent`) is left out: its delivery may be the
/// resend's, not the original's. Called by `serve_gaps` on every dequeued
/// report, before its budget gate and coalescing; work per report is the
/// ranges plus the seqs not folded before.
pub(crate) fn mp_ingest_evidence(
    sack_ranges: &[(u64, u64)],
    source_path_map: &super::seq_ring::SeqRing<u32>,
    resent: impl Fn(u64) -> bool,
    mp_delivered: &mut std::collections::HashMap<u32, Vec<u64>>,
    folded: &mut EvidenceFolded,
) {
    for &(lo, hi) in sack_ranges {
        if lo > hi {
            continue;
        }
        // The parts of [lo, hi] no earlier report covered.
        let mut fresh: Vec<(u64, u64)> = Vec::new();
        let mut next = lo;
        let first = folded.range(..=lo).next_back().map_or(lo, |(&a, _)| a);
        for (&a, &b) in folded.range(first..=hi) {
            if b < next {
                continue;
            }
            if a > next {
                fresh.push((next, a - 1));
            }
            next = b.saturating_add(1);
            if next > hi {
                break;
            }
        }
        if next <= hi {
            fresh.push((next, hi));
        }
        for (a, b) in fresh {
            for (q, &pj) in source_path_map.range(a, b) {
                if resent(q) {
                    continue;
                }
                let v = mp_delivered.entry(pj).or_default();
                let i = v.partition_point(|&x| x < q);
                v.insert(i, q);
            }
        }
        // Merge [lo, hi] with every interval it overlaps or touches.
        let mut m_lo = lo;
        let mut m_hi = hi;
        let touching: Vec<u64> = folded
            .range(..=hi.saturating_add(1))
            .rev()
            .take_while(|&(_, &b)| b.saturating_add(1) >= lo)
            .map(|(&a, _)| a)
            .collect();
        for a in touching {
            let b = folded.remove(&a).unwrap_or(a);
            m_lo = m_lo.min(a);
            m_hi = m_hi.max(b);
        }
        folded.insert(m_lo, m_hi);
    }
}

/// The cumulative ack `ack` (every seq ≤ it delivered) retires evidence:
/// counts are only ever taken above a live gap, and gaps are above the
/// frontier. The prefix becomes one folded interval, so a stale report's
/// ranges below the ack are not folded again.
pub(crate) fn mp_evidence_prune(
    ack: u64,
    mp_delivered: &mut std::collections::HashMap<u32, Vec<u64>>,
    folded: &mut EvidenceFolded,
) {
    for v in mp_delivered.values_mut() {
        let idx = v.partition_point(|&x| x <= ack);
        v.drain(..idx);
    }
    let mut hi = ack;
    let below: Vec<u64> = folded.range(..=ack.saturating_add(1)).map(|(&a, _)| a).collect();
    for a in below {
        if let Some(b) = folded.remove(&a) {
            hi = hi.max(b);
        }
    }
    folded.insert(0, hi);
}

/// The packet-threshold channel's decision for one reported gap seq
/// (`serve_gaps` evaluates it when the time channel is not ripe): the live
/// flight's path `orig` has ≥ [`MP_PACKET_THRESHOLD`] delivered source seqs
/// above `seq`, the flight's m_f ([`flight_order`]; for an original, the
/// seq itself). Called by `serve_gaps`.
///
/// The gap seq comes from the report being processed, the evidence from
/// every report processed so far. Reports cross the return legs out of
/// receiver order, so this is sound only on the newest snapshot: the
/// snapshot-order law (`net/snapver.rs`, paper §7.1) is what keeps a stale
/// report's re-listed holes from reaching it (docs/derivations/dup-diag.md).
pub(crate) fn mp_packet_threshold_fires(
    seq: u64,
    orig: Option<u32>,
    mp_delivered: &std::collections::HashMap<u32, Vec<u64>>,
) -> bool {
    orig.and_then(|j| mp_delivered.get(&j))
        .is_some_and(|v| mp_fast_lost(v, seq))
}

/// The skew-aware hole law (pure, unit-tested): may a reported gap seq be
/// treated as a hole (targeted retransmit eligible) right now?
///
/// * `n_live_paths <= 1`: the law is inert — single-path gaps are FIFO-real
///   and the single-path gates own the decision.
/// * Unknown flight (no send record): never suppress a seq we cannot clock —
///   the reliability backstop.
/// * Otherwise: a hole only once the live flight is at least `threshold_us`
///   old — a gap on path A while the seq's flight is still inside path B's
///   expected-arrival clock is a gap the scheduler created, not a hole.
pub fn mp_hole_ripe(
    n_live_paths: usize,
    now_us: u64,
    flight_send_us: Option<u64>,
    threshold_us: u64,
) -> bool {
    if n_live_paths <= 1 {
        return true;
    }
    time_threshold_ripe(now_us, flight_send_us, threshold_us)
}

// ── Laws extracted from the sender loop ────────────────────────────────────
//
// Each function below is an expression from the sender's gap-report handler,
// its tail-sweep arm, or the receiver's hole-refresh arm, pulled out so the
// recovery plane can be driven without a transport (`tests/recovery_bench.rs`)
// and unit-tested.

/// RFC 9002 §6.1.2 time-threshold ripeness for one flight, path-count
/// agnostic: the live flight (last (re)send) must be at least `threshold_us`
/// old. An unknown flight is ripe (never suppress a seq we cannot clock).
/// This is the body `mp_hole_ripe` applies past its N ≤ 1 bypass.
pub fn time_threshold_ripe(
    now_us: u64,
    flight_send_us: Option<u64>,
    threshold_us: u64,
) -> bool {
    match flight_send_us {
        None => true,
        Some(t) => now_us.saturating_sub(t) >= threshold_us,
    }
}

/// The age gate (the channel used when the per-flight hole law does not
/// apply: N = 1): a gap seq whose original send is younger than
/// half the pooled smoothed clock is late, not lost. Note the asymmetry —
/// this clock is `srtt/2` where the two RFC channels use `9/8·srtt`, and the
/// `srtt` fed to it is the pooled app-echo RTT (see
/// `pooled_recovery_srtt_us`).
pub fn legacy_age_ripe(now_us: u64, send_time_us: u64, srtt_us: u64) -> bool {
    now_us.saturating_sub(send_time_us) >= srtt_us / 2
}

/// The pooled recovery clock (µs): the max smoothed RTT over the live paths,
/// falling back to the cooldown floor when no path has a sample yet.
///
/// The samples are the estimator's app-echo RTT, which includes store dwell
/// (`QuicTransport::wire_rtt` is the dwell-free twin, ADR-0062) — so the age
/// gate, the per-seq cooldown and the tail sweep all inherit the dwell
/// through this one reduction.
pub fn pooled_recovery_srtt_us(path_rtt_us: &[u64]) -> u64 {
    pooled_recovery_srtt_iter(path_rtt_us.iter().copied())
}

/// The path set the sender's recovery clocks pool over: the tail-sweep
/// clock, the per-seq retransmit cooldown's pooled SRTT/jitter, the
/// repair margin's loss rate, and the hole law's N + per-path clock
/// snapshot. The channel's membership set ([`channel_paths`], live paths,
/// as the receiver's recovery timer uses): the saturation-filtered
/// `active_paths()` (`available() > 0`) is empty exactly when every path is
/// cwnd-full, which would collapse the clocks to the 10 ms floor / zero margin
/// and the hole law to its N = 1 bypass.
pub fn recovery_clock_paths(sched: &Scheduler) -> Vec<crate::scheduler::PathId> {
    channel_paths(sched)
}

/// [`pooled_recovery_srtt_us`] over [`recovery_clock_paths`]: the pooled
/// app-echo RTT the recovery clocks run on.
pub fn pooled_recovery_srtt_of(sched: &Scheduler) -> u64 {
    pooled_recovery_srtt_iter(
        recovery_clock_paths_iter(sched).map(|(_, p)| p.estimator.rtt().as_micros() as u64),
    )
}

/// [`recovery_clock_paths`] as an iterator over `(id, state)` (same set,
/// same order, no `Vec`) for the per-iteration readers.
pub fn recovery_clock_paths_iter(
    sched: &Scheduler,
) -> impl Iterator<Item = (crate::scheduler::PathId, &crate::scheduler::PathState)> + '_ {
    super::channel_set::channel_paths_iter(sched)
}

/// [`pooled_recovery_srtt_us`] over an iterator (the same max-or-floor
/// reduction, without collecting the samples first).
pub fn pooled_recovery_srtt_iter(path_rtt_us: impl Iterator<Item = u64>) -> u64 {
    path_rtt_us.max().unwrap_or(NACK_RETX_COOLDOWN_FLOOR_US)
}

/// The per-seq retransmit cooldown clock (µs): the pooled smoothed RTT,
/// floored. The engine passes `NACK_RETX_COOLDOWN_FLOOR_US` as `floor_us`.
pub fn retx_cooldown_us(srtt_us: u64, floor_us: u64) -> u64 {
    srtt_us.max(floor_us)
}

/// Has a seq's per-seq retransmit cooldown elapsed? (`false` ⇒ the service
/// is suppressed by the cooldown channel.)
pub fn cooldown_elapsed(now_us: u64, last_retx_us: u64, cooldown_us: u64) -> bool {
    now_us.saturating_sub(last_retx_us) >= cooldown_us
}

/// Tail-sweep timeout (µs): 2×SRTT clamped to
/// [`TAIL_SWEEP_MIN_US`, `TAIL_SWEEP_MAX_US`]. The last symbols of a burst
/// have no successors, so the receiver can never SACK a gap behind them —
/// this is the sender's own stall detector.
pub fn tail_sweep_timeout_us(srtt_us: u64) -> u64 {
    (srtt_us.saturating_mul(2)).clamp(TAIL_SWEEP_MIN_US, TAIL_SWEEP_MAX_US)
}

/// Receiver hole-refresh cadence: 2×SRTT clamped to
/// [`HOLE_NACK_REFRESH_MIN`, `HOLE_NACK_REFRESH_MAX`], falling back to the
/// max when no path clock exists yet. In reliable window mode this cadence —
/// not any sender timer — re-presents a stalled hole to the sender, so it
/// bounds every recovery channel's observable latency.
pub fn hole_nack_refresh(srtt: Option<Duration>) -> Duration {
    srtt.map(|s| (s * 2).clamp(HOLE_NACK_REFRESH_MIN, HOLE_NACK_REFRESH_MAX))
        .unwrap_or(HOLE_NACK_REFRESH_MAX)
}
