//! Inbound control-message handling, split by direction (threading Q2).
//!
//! * [`handle_control_message`] — the TRANSMIT direction's control input:
//!   `WindowAck`, the per-batch `Ack`, `PathReport` and `Ping` (its
//!   keepalive touch). It runs in the window SENDER task, which owns the
//!   scheduler's TX half and takes it here as plain `&mut` (no mutex): the
//!   client's acks reach the sender from the per-path I/O owners over the
//!   sender's input channel (drained with `recv_many`, `net/mod.rs`), the
//!   PathReport / Ping from the control fast path over the same channel.
//! * [`handle_rx_control_message`] — everything the RECEIVER consumes
//!   (`WindowStart`, `GenerationDeficit`, `RepairRequest`, `Shutdown`,
//!   `WindowSwitch`): it touches no scheduler state.
//!
//! Ordering constraint: the `WindowAck` arm runs its whole re-homed Ack
//! payload (delivery → RTT → loss/pool/stats/cc-window) in one pass over the
//! sender's scheduler, before `copa_feed_attribute`. The `Option` handles are
//! capabilities: `None` means "this pipeline has no such consumer".

use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use tracing::{debug, info};

use super::{
    COPA_SOLE_BYTES_PER_SYMBOL, CopaFeed, copa_feed_attribute, now_us, sack_to_gaps,
};
use crate::monitor::stats::SharedStats;
use crate::scheduler::Scheduler;
use crate::transport::{ControlMessage, QuicTransport};

/// Everything an inbound TX-direction control message may need, resolved
/// once by the sender. For the `Option` capability handles, `None` means
/// "the running pipeline has no such consumer".
pub(crate) struct ControlCtx<'a> {
    /// The scheduler's TX half — the sender's own, by `&mut`.
    pub scheduler: &'a mut Scheduler,
    pub transport: &'a Arc<QuicTransport>,
    pub stats: &'a Arc<SharedStats>,
    /// The SACK→gap producer. The batch rides with its [`super::FireCause`]
    /// tag so the sender's `[FCAUSE]` gauge can say which receiver arm
    /// caused each fire. Label only — no arm branches on it.
    pub nack_tx: Option<&'a tokio::sync::mpsc::Sender<super::GapBatch>>,
    /// Some(..) in window mode: the peer's cumulative WindowAck point, read
    /// by the local window sender (ack-driven advance, retransmit-buffer and
    /// sent-store pruning). It must be the peer's ack, not the local
    /// receiver's delivery counter (a different seq space): the retention
    /// contract removes a symbol by ack only.
    pub peer_window_ack: Option<&'a Arc<AtomicU64>>,
    /// Some(..) in plain-reliable mode: forwards the WindowAck's received-above-
    /// frontier ranges, with the v9 `(next_expected, received_above)` pair, to
    /// the local window sender so its store gate can release out-of-order
    /// deliveries (SACK flow control). None disables it.
    pub sack_tx: Option<&'a tokio::sync::mpsc::Sender<super::SackReport>>,
    /// Some(..) in plain in-order window-reliable mode when
    /// the Copa delivery feed is enabled (RWM_QUIC_CC=passthrough or
    /// RWM_COPA_FEED=1). Each WindowAck's frontier/SACK diff is attributed
    /// per path into the send-interval rate sampler + the Copa cwnd dynamics
    /// (`copa_feed_attribute`), and the resulting per-path cwnd is written
    /// into the pass-through substrate window. None on the shipped path.
    pub copa_feed: Option<&'a Arc<CopaFeed>>,
    /// `RWM_MSTAR_ANCHOR` (ADR-0061): suppress the peer-report RTT
    /// pseudo-sample feed.
    pub mstar_anchor: bool,
    /// The sender's own staging for the paths' I/O owners (the Pong a Ping
    /// answers); the sender flushes it before it waits.
    pub out: &'a mut crate::transport::TxBatch,
    /// The wire-RTT mirror (`Scheduler::mirror_wire_rtts`) already ran for
    /// this drained batch. The first ack or report of a batch mirrors; the
    /// rest read the same published view, so they skip the per-path lookup.
    /// The batch driver clears it at each batch start.
    pub wire_mirrored: bool,
}

/// The receiver's control context: no scheduler (threading Q2 — nothing the
/// receiver handles here touches the TX half).
pub(crate) struct RxControlCtx<'a> {
    /// Some(..) in generation mode: forwards an inbound GenerationDeficit's
    /// (anchor, deficit) vector to the local window sender's recovery loop.
    pub deficit_tx: Option<&'a tokio::sync::mpsc::Sender<Vec<(u64, u32)>>>,
    /// The v8 receiver-seat repair request (paper §7.6), forwarded to the
    /// local window sender's own recovery loop — the parallel of
    /// [`Self::deficit_tx`] one line above: the receiver's report is the
    /// authority in both vocabularies, and the sender is a server of it.
    ///
    /// `Some(..)` only when `RWM_RECV_REQUEST_LAW` (or `RWM_RANK_FEEDBACK`) is
    /// armed on a plain reliable window; `None` on every shipped path, where
    /// an arriving `RepairRequest` is counted (`repair_request_ignored()`)
    /// and dropped, never acted on.
    pub request_tx: Option<&'a tokio::sync::mpsc::Sender<super::RepairRequestBatch>>,
    /// The sender's input channel: a TX-direction message that reached the
    /// receiver anyway (the owners and the fast path route them to the
    /// sender directly) is handed on, never handled here.
    pub to_sender: &'a tokio::sync::mpsc::Sender<crate::transport::InboundBatch>,
}

/// Whether `msg` is TX-direction control input — consumed by the window
/// sender, which owns the scheduler's TX half (threading Q2). The per-path
/// I/O owner and the control fast path route these to the sender's input
/// channel; everything else goes to the receiver.
pub(crate) fn is_tx_control(msg: &ControlMessage) -> bool {
    matches!(
        msg,
        ControlMessage::WindowAck { .. }
            | ControlMessage::Ack { .. }
            | ControlMessage::PathReport { .. }
            | ControlMessage::Ping { .. }
    )
}

/// The receiver's control dispatch (threading Q2): the messages it consumes
/// itself, with no scheduler; a TX-direction message is handed on to the
/// sender (counted by the caller's routing, never handled twice).
pub(crate) fn handle_rx_control_message(path_id: u32, msg: ControlMessage, ctx: &RxControlCtx<'_>) {
    match msg {
        m if is_tx_control(&m) => {
            if ctx.to_sender.try_send(vec![(path_id, crate::transport::WireMessage::Control(m))]).is_err() {
                debug!(path_id, "sender input full/closed — TX control message dropped at the receiver");
            }
        }
        ControlMessage::BlockStart { .. } | ControlMessage::BlockResult { .. } => {
            debug!(path_id, "block-pipeline control message ignored (block pipeline removed, ADR-0069)");
        }
        ControlMessage::Shutdown => {
            info!(path_id, "peer is shutting down");
        }
        ControlMessage::WindowStart { backend } => {
            debug!(path_id, ?backend, "peer entered window mode");
        }
        ControlMessage::GenerationDeficit { deficits } => {
            on_generation_deficit(ctx, path_id, deficits)
        }
        // v8: the receiver-seat repair request. Forwarded when a consumer is
        // armed; otherwise counted and dropped (see `on_repair_request`).
        ControlMessage::RepairRequest { spans, cause } => {
            on_repair_request(ctx, path_id, spans, cause)
        }
        // Never sent by this binary; the real guard (warn + ignore) lives in
        // the receiver loop.
        ControlMessage::WindowSwitch { flush_seq, new_backend, symbol_size } => {
            debug!(path_id, flush_seq, ?new_backend, symbol_size, "window switch request (handled in receiver loop)");
        }
        _ => {}
    }
}

/// The sender's control dispatch (threading Q2): the TX-direction messages
/// ([`is_tx_control`]), run in the sender task over its own scheduler. Any
/// other message is not the sender's and is ignored here (the routing never
/// sends one).
pub(crate) fn handle_control_message(path_id: u32, msg: ControlMessage, ctx: &mut ControlCtx<'_>) {
    match msg {
        // ADR-0005 + ADR-0007: handle ACK with echo-based RTT
        ControlMessage::Ack {
            block_id: _,
            batch_seq,
            received_ids,
            echo_send_timestamp_us,
            expected_count,
            received_count,
        } => on_ack(
            ctx,
            path_id,
            batch_seq,
            &received_ids,
            echo_send_timestamp_us,
            expected_count,
            received_count,
        ),

        ControlMessage::PathReport {
            path_id: report_path_id,
            loss_rate,
            avg_rtt_us,
            throughput_bps,
            jitter_us,
            symbols_sent: _,
            symbols_received: _,
        } => on_path_report(
            ctx,
            report_path_id,
            loss_rate,
            avg_rtt_us,
            throughput_bps,
            jitter_us,
        ),

        ControlMessage::Ping { timestamp_us } => {
            debug!(path_id, timestamp_us, "ping received");
            ctx.scheduler.touch_path(path_id);
            let _ = ctx.transport.send_control_datagram(ctx.out, path_id, ControlMessage::Pong { echo_timestamp_us: timestamp_us });
        }

        ControlMessage::WindowAck { next_expected, sack_ranges, echo_send_timestamp_us, jitter_us, cumulative_received, cum_expected, cum_received, received_above } => on_window_ack(
            ctx,
            path_id,
            next_expected,
            received_above,
            sack_ranges,
            echo_send_timestamp_us,
            jitter_us,
            cumulative_received,
            cum_expected,
            cum_received,
        ),

        other => {
            debug!(path_id, msg = ?std::mem::discriminant(&other), "non-TX control message at the sender ignored");
        }
    }
}

/// v8 `RepairRequest` arrivals this process has counted and dropped
/// because no consumer was armed.
static REPAIR_REQUEST_IGNORED: AtomicU64 = AtomicU64::new(0);

/// Read the ignored-`RepairRequest` count. Observation only.
pub fn repair_request_ignored() -> u64 {
    REPAIR_REQUEST_IGNORED.load(Ordering::Relaxed)
}

/// ADR-0005 + ADR-0007: handle ACK with echo-based RTT
fn on_ack(
    ctx: &mut ControlCtx<'_>,
    path_id: u32,
    batch_seq: u64,
    received_ids: &[u32],
    echo_send_timestamp_us: u64,
    expected_count: u32,
    received_count: u32,
) {
    let (transport, stats) = (ctx.transport, ctx.stats);
    let copa_feed = ctx.copa_feed;

    // The transport reads (published owner view / pass-through CC atomics)
    // and the pass-through window write; neither depends on scheduler state.
    let wire = wire_reads(transport, path_id, true);
    let mut cc_window: Option<u64> = None;
    let sched = &mut *ctx.scheduler;
    sched.touch_path(path_id);
    if !std::mem::replace(&mut ctx.wire_mirrored, true) {
        transport.mirror_wire_rtts(&mut *ctx.out, sched);
    }
    // `RWM_CLOCK_GAP` (ADR-0061): samples processed in a stall's
    // release-flood quarantine measured the stall, not the path — the
    // RTT/delivered-rate feeds below are skipped (budget release and loss
    // accounting are not: counts stay valid).
    let gap_q = crate::control::anchor::stall_witness()
        .is_some_and(|w| w.quarantined_now());
    // These per-batch Acks are sent by the receiver's data arm in window
    // mode too, so plain window mode drives `on_ack → record_delivery`
    // here — with the ack-interval Δt estimator, whose windowed max
    // over-reads (~×10) under ack bunching and pins cwnd/the plain store
    // cap via the anchor floor. When the plain-mode Copa feed is active it
    // owns delivery accounting + cwnd dynamics with clean send-interval
    // samples (WindowAck frontier/SACK attribution), so this arm must
    // release the wire-level in-flight budget without polluting the max
    // filter through `record_delivery`.
    // A paused N1-scoped feed must behave as absent here: otherwise this arm
    // suppresses the `record_delivery` anchor feed while the paused feed
    // supplies no samples either, and the anchor never establishes (dyn cap
    // stuck at boot 128).
    if copa_feed.is_some() {
        if let Some(p) = sched.path_mut(path_id) {
            p.release_in_flight(received_ids.len() as u32);
            // The Copa-sole feed runs its dynamics in `copa_feed_attribute`.
        }
    } else if gap_q {
        // Quarantined: release budget + run the cwnd dynamics at the
        // per-batch cadence, but do not feed the ack-interval rate
        // sample (`record_delivery`) — the flood's collapsed Δt
        // over-reads BtlBw. The first post-quarantine
        // sample spans the whole disturbance (large Δt ⇒ an average,
        // not a spike), so skipping is self-healing.
        if let Some(w) = crate::control::anchor::stall_witness() {
            w.note_discard();
        }
        if let Some(p) = sched.path_mut(path_id) {
            p.release_in_flight(received_ids.len() as u32);
            p.on_delivery_signal();
        }
    } else {
        sched.ack(path_id, received_ids.len() as u32);
    }
    if let Some(p) = sched.path(path_id) {
        debug!(
            path_id,
            acked = received_ids.len(),
            expected_count,
            in_flight = p.in_flight,
            cwnd = p.cwnd,
            "ack processed"
        );
    }

    // ADR-0007: RTT from echoed sender timestamp (same clock, no skew)
    let now = now_us();
    let rtt_us = now.saturating_sub(echo_send_timestamp_us);
    debug!(path_id, rtt_us, batch_seq, "ack rtt sample");
    if let Some(path) = sched.path_mut(path_id) {
        let rtt_duration = Duration::from_micros(rtt_us);
        // `RWM_CLOCK_GAP`: a quarantined echo measured the stall, not the
        // path — discard, don't average.
        if !gap_q {
            path.estimator.record_rtt(rtt_duration);
            // `RWM_COPA_WIRE` (ADR-0062): the CC delay term is wire-clocked
            // (quinn packet-timed RTT — excludes the sender's own store
            // dwell); the estimator above keeps the app-echo RTT for
            // the reliability/tail machinery. Gate off ⇒ app echo.
            let cc_rtt = if crate::scheduler::copa_wire_active() {
                wire.rtt.unwrap_or(rtt_duration)
            } else {
                rtt_duration
            };
            path.record_rtt_sample(cc_rtt);
        }
        // Wire-level loss evidence for the competitive AIMD (the per-batch
        // Ack arm; the WindowAck feed path has its own call). No-op unless
        // RWM_COPA_COMPETE (read before the scheduler borrow: `wire_reads`).
        if let Some(ev) = wire.cong_events {
            path.on_wire_congestion_events(ev);
        }

        // ADR-0003: update loss stats from ACK.
        //
        // `RWM_LOSS_SENT_TRUTH` (default off): the wire's `expected_count` is
        // `PathBatchTracker`'s gap estimate. Through wire v8 it read gaps in
        // the global batch_seq, so at N >= 2 the other path's symbols counted
        // as this path's loss; v9 keys it on the per-path `path_seq`, which
        // removes that contamination in the default arm. Under the gate
        // the estimator is fed the sender's own per-path `symbols_sent` delta
        // instead. The release below keeps the wire's `expected_count` in both
        // arms: the gate changes only what the estimator reads.
        //
        // The local-drop law (paper §11.3) is not applied in this arm: a lost
        // per-batch `Ack` loses its charge, so there is no frontier to
        // release a drop against. The owner's log is drained and discarded
        // so it stays bounded; the arm feeds drops as loss (bounded by
        // `tests/sim_truth.rs` `loss_feed_bound_per_batch_ack`).
        {
            let mut logged = Vec::new();
            transport.drain_local_drops(path_id, &mut logged);
        }
        let (le, lr) = if crate::scheduler::loss_sent_truth_active() {
            let sent = stats
                .path_ref(path_id)
                .map(|ps| ps.symbols_sent.load(Ordering::Relaxed))
                .unwrap_or(0);
            path.sender_truth_loss_batch(sent, received_count)
        } else {
            // A late arrival's Ack reads `(0, received)`: the credit is
            // carried, never skipped (`PathState::credit_ack_pair`).
            path.credit_ack_pair(expected_count, received_count)
        };
        if le > 0 {
            path.estimator.record_batch(le, lr);
        }
        // Lost symbols also left the wire: release them from in_flight (the
        // delivery arm above only subtracts received), otherwise losses leak
        // budget and the Copa gate jams.
        //
        // `RWM_RELEASE_1TO1` (default off): `expected_count` is the same
        // gap estimate, here driving the ledger. Through wire v8 it read the
        // global `batch_seq` and over-released at N >= 2 (the in-flight gauge
        // leaked open); v9 reads the per-path `path_seq`, and the model now
        // pins the ledger closed
        // (`v9_counter_delta_release_closes_the_ledger_at_n2`).
        // Under the gate this term is deleted and the lost-symbol release is
        // `expire_in_flight`'s RFC 9002 sweep of the charge log, which is 1:1
        // with the charge by construction.
        if !crate::scheduler::release_1to1_active() && expected_count > 0 {
            path.release_in_flight(expected_count.saturating_sub(received_count));
        }

        // ADR-0013: update path monitoring stats
        if let Some(ps) = stats.path_ref(path_id) {
            ps.rtt_us.store(rtt_us, Ordering::Relaxed);
            ps.loss_rate_e6.store((path.estimator.loss_rate() * 1_000_000.0) as u64, Ordering::Relaxed);
            ps.throughput_bps.store(path.estimator.throughput() as u64, Ordering::Relaxed); crate::control::tsend::feed(&mut path.estimator, ps.symbols_sent.load(Ordering::Relaxed));
            ps.cwnd.store(path.cwnd as u64, Ordering::Relaxed);
            ps.in_flight.store(path.in_flight as u64, Ordering::Relaxed);
            ps.in_slow_start.store(path.in_slow_start, Ordering::Relaxed);
            ps.symbols_received.fetch_add(received_ids.len() as u64, Ordering::Relaxed);
        }

        // The per-batch Ack arm drives Copa via
        // `sched.ack` above — publish its cwnd as the pass-through
        // substrate window too (no-op unless RWM_QUIC_CC=passthrough),
        // after the scheduler borrow ends.
        cc_window = Some(path.cwnd as u64 * COPA_SOLE_BYTES_PER_SYMBOL);
    }
    if let Some(bytes) = cc_window {
        transport.set_cc_window_bytes(path_id, bytes);
    }
}

/// Threading P1, D2: the per-ack transport reads, taken before the scheduler
/// is borrowed (`wire_rtt` is a quinn call; the congestion counter is the
/// pass-through CC's atomics). Each is `None` unless its gate is on, so the
/// shipped default makes no call at all.
struct WireReads {
    rtt: Option<Duration>,
    cong_events: Option<u64>,
}

fn wire_reads(transport: &QuicTransport, path_id: u32, compete_here: bool) -> WireReads {
    WireReads {
        rtt: if crate::scheduler::copa_wire_active() {
            transport.wire_rtt(path_id)
        } else {
            None
        },
        cong_events: if compete_here && crate::scheduler::copa_compete_active() {
            transport.cc_passthrough_stats(path_id).map(|(ev, _, _)| ev)
        } else {
            None
        },
    }
}

fn on_path_report(
    ctx: &mut ControlCtx<'_>,
    report_path_id: u32,
    loss_rate: f64,
    avg_rtt_us: u64,
    throughput_bps: f64,
    jitter_us: u64,
) {
    let (transport, stats) = (ctx.transport, ctx.stats);
    let mstar_anchor = ctx.mstar_anchor;

    let wire = wire_reads(transport, report_path_id, false);
    let sched = &mut *ctx.scheduler;
    // Touch path — this doubles as keepalive
    sched.touch_path(report_path_id);
    if !std::mem::replace(&mut ctx.wire_mirrored, true) {
        transport.mirror_wire_rtts(&mut *ctx.out, sched);
    }
    if let Some(path) = sched.path_mut(report_path_id) {
        let rtt_duration = Duration::from_micros(avg_rtt_us);
        // `RWM_MSTAR_ANCHOR` (ADR-0061): the peer's `avg_rtt_us` is the
        // peer's estimator value (its own EWMA — seeded at the 50-ms
        // DEFAULT_SRTT class and, on a pure receiver, never fed by a
        // measurement), not an RTT measurement. Recording it as a sample
        // every ~2 s would plant a perpetual 50-ms "sample" in the 10-s
        // min-RTT floor window. Under the gate the local RTT estimators are
        // fed only by locally measured echo samples (Ack/WindowAck arms);
        // the report keeps its keepalive/monitoring/loss roles, and floors
        // expire with their min-window. (`RWM_CLOCK_GAP`: reports processed
        // in a stall quarantine are skipped too.)
        let gap_q = crate::control::anchor::stall_witness()
            .is_some_and(|w| w.quarantined_now());
        if !mstar_anchor && !gap_q {
            path.estimator.record_rtt(rtt_duration);
            // Wire-clocked CC delay term (see the Ack arm above).
            let cc_rtt = if crate::scheduler::copa_wire_active() {
                wire.rtt.unwrap_or(rtt_duration)
            } else {
                rtt_duration
            };
            path.record_rtt_sample(cc_rtt);
        }
        // Do not feed the peer's reported throughput into the
        // estimator. The field carries the peer's own send rate,
        // which for an
        // asymmetric workload (bulk up, ACK trickle down) would
        // drag this side's t_sym estimate toward the reverse
        // direction's rate. Local send-rate measurement in the
        // report task is the sole throughput feed.
        let _ = throughput_bps;
        // The peer's reported loss is NOT fed to the estimator (the same cut
        // as throughput above and RTT under `mstar_anchor`): it is the peer's
        // own estimate of the direction it receives, already seen here
        // through the ack counters, and feeding it back looped the two
        // endpoints' estimators into each other. Monitoring value only.
    }
    // Update monitoring stats with the peer's jitter and reported loss.
    if let Some(ps) = stats.path_ref(report_path_id) {
        ps.rtt_us.store(avg_rtt_us, Ordering::Relaxed);
        ps.jitter_us.store(jitter_us, Ordering::Relaxed);
        ps.peer_loss_rate_e6
            .store((loss_rate.clamp(0.0, 1.0) * 1_000_000.0) as u64, Ordering::Relaxed);
    }
}

#[allow(clippy::too_many_arguments)]
fn on_window_ack(
    ctx: &mut ControlCtx<'_>,
    path_id: u32,
    next_expected: u64,
    received_above: u32,
    sack_ranges: Vec<(u64, u64)>,
    echo_send_timestamp_us: u64,
    jitter_us: u32,
    cumulative_received: u64,
    cum_expected: u64,
    cum_received: u64,
) {
    #[cfg(feature = "test-seams")] let sack_ranges = crate::test_seams::sack_ext_extend(next_expected, sack_ranges, super::MAX_SACK_RANGES); let (transport, stats) = (ctx.transport, ctx.stats);
    let (copa_feed, peer_window_ack) = (ctx.copa_feed, ctx.peer_window_ack);
    let (nack_tx, sack_tx) = (ctx.nack_tx, ctx.sack_tx);

    debug!(path_id, next_expected, received_above, sack_count = sack_ranges.len(), cumulative_received, "SACK window ACK received");
    // Publish the peer's cumulative ack point for the window sender
    // (fetch_max: acks arrive on multiple paths, out of order). v9: the
    // value is the COUNT of the delivered prefix, so `0` is "nothing
    // delivered" and the sender prunes everything `< next_expected`.
    if let Some(pa) = peer_window_ack {
        pa.fetch_max(next_expected, Ordering::Relaxed);
    }
    // (`cumulative_received` — the peer's total decoded count — is used
    // only by the debug trace above.)
    // Update RTT from echoed timestamp. echo == 0 is the sentinel
    // for timer-driven acks (hold-expiry unwedge) that echo no
    // batch — recording now−0 would poison SRTT with a huge sample.
    // `RWM_ACK_MERGE` (default on): in window mode the per-batch `Ack` is
    // suppressed, so every consumer of its arm is re-homed here, driven by
    // the diff of the v6 cumulative counters. The whole arm runs under one
    // pass over the sender's scheduler in the Ack arm's own order
    // (delivery → RTT → loss/pool/stats/cc-window).
    let am_on = crate::scheduler::ack_merge_active();
    let now = now_us();
    let rtt_us = now.saturating_sub(echo_send_timestamp_us);
    let wire = wire_reads(transport, path_id, copa_feed.is_none());
    let mut cc_window: Option<u64> = None;
    {
        let sched = &mut *ctx.scheduler;
        sched.touch_path(path_id);
        if !std::mem::replace(&mut ctx.wire_mirrored, true) {
            transport.mirror_wire_rtts(&mut *ctx.out, sched);
        }
        // `RWM_CLOCK_GAP`: quarantined echoes (stall release flood)
        // measured the stall — discard.
        let gap_q = crate::control::anchor::stall_witness()
            .is_some_and(|w| w.quarantined_now());
        if gap_q {
            if let Some(w) = crate::control::anchor::stall_witness() {
                w.note_discard();
            }
        }

        // ── Re-homing part 1: the delivery signal ────────────────
        // Mirrors the Ack arm's three-way branch (feed-present /
        // quarantined / neither). `record_delivery` (inside `sched.ack`)
        // is kept on purpose: with no feed constructed (the shipped
        // default) it is the only window-mode rate anchor, and without
        // it max_bw = 0 ⇒ the anchor floor never establishes ⇒ the
        // dynamic store cap sticks at boot 128. The merged ack arrives
        // on the cadence the Ack did, so its ack-interval Δt statistic
        // is unperturbed. `note_discard` is not repeated here — the
        // quarantine block above already charged it once for this ack.
        let (d_expected, d_received) = if am_on {
            sched
                .path_mut(path_id)
                .map(|p| p.ack_merge_counter_delta(cum_expected, cum_received))
                .unwrap_or((0, 0))
        } else {
            (0, 0)
        };
        // Ack-cadence gauge feed (`RWM_ACKDIAG`, net/ackdiag.rs). Every
        // WindowAck arrival is noted, including the (0, 0) sentinel/stale
        // class below: that class is the zero-delta fraction, and skipping
        // it would report a cadence the sender does not have. Absent with
        // the gate off (a null check — no clock read, no lock, no
        // allocation), and the gauge owns all of its state.
        //
        // Under `RWM_ACK_MERGE=0` the (expected, received) payload rides the
        // per-batch `Ack`, so `ack_merge_counter_delta` is never called and
        // the delta readouts are structurally zero. The spacing readout is
        // valid in both arms.
        if let Some(g) = crate::net::ackdiag::gauge() {
            g.note_ack(path_id, d_expected, d_received);
        }
        let am_live = d_expected > 0 || d_received > 0;
        if am_live {
            if copa_feed.is_some() {
                if let Some(p) = sched.path_mut(path_id) {
                    p.release_in_flight(d_received);
                }
            } else if gap_q {
                if let Some(p) = sched.path_mut(path_id) {
                    p.release_in_flight(d_received);
                    p.on_delivery_signal();
                }
            } else {
                sched.ack(path_id, d_received);
            }
        }

        if echo_send_timestamp_us > 0 && !gap_q {
            if let Some(path) = sched.path_mut(path_id) {
                let rtt_duration = Duration::from_micros(rtt_us);
                path.estimator.record_rtt(rtt_duration);
                // Wire-clocked CC delay term: the app-echo RTT reads the
                // sender's own reservoir dwell as network queue. The
                // estimator keeps the app echo (end-to-end tail
                // machinery); Copa gets the packet-timed RTT.
                let cc_rtt = if crate::scheduler::copa_wire_active() {
                    wire.rtt.unwrap_or(rtt_duration)
                } else {
                    rtt_duration
                };
                path.record_rtt_sample(cc_rtt);
            }
            // ── `[ETA]`: the prediction error ──────────────────────────
            // `e = rtt_us - (eta_rel + RTprop/2)`, keyed by the echo, which
            // is the batch's own `send_timestamp_us`. A no-op unless this
            // echo keys a stamped placement (`net/eta.rs`), so repairs and
            // the tail sweep — which carry the 0 sentinel — contribute
            // nothing. Read-only: `on_ack` touches only the gauge.
            //
            // Placed after `record_rtt_sample` so `min_rtt()` is this ack's
            // own RTprop and not the previous one's.
            let rtprop_us = sched
                .path(path_id)
                .and_then(|p| p.min_rtt())
                .map(|d| d.as_micros() as u64)
                .unwrap_or(0);
            sched.eta_mut().on_ack(path_id, echo_send_timestamp_us, rtt_us, rtprop_us);
        }

        // ── Re-homing part 2: loss, pool, stats, cc window ───────
        // The remainder of the Ack arm, in its own order and with its
        // own guards. The loss feed is the sender's only loss signal
        // and the counter diff is what makes it survive the merge
        // exactly (sums, not events).
        if am_live {
            if let Some(path) = sched.path_mut(path_id) {
                // Wire-level loss evidence for the competitive AIMD, only
                // when no live feed exists — `copa_feed_attribute` below
                // carries its own call, so the event is exactly-once in
                // both configurations.
                // (Read before the scheduler borrow: `wire_reads`, gated on
                // `copa_compete_active() && copa_feed.is_none()`.)
                if let Some(ev) = wire.cong_events {
                    path.on_wire_congestion_events(ev);
                }
                // ADR-0003: loss stats from the ack's counter delta.
                //
                // `RWM_LOSS_SENT_TRUTH` (default off). `d_expected` is the
                // diff of `cum_expected` = `PathBatchTracker::total_expected`,
                // summed from `gap x received`. Through wire v8 the gap was
                // read in the global `batch_seq` and carried the cross-path
                // inflation; v9 reads it in the per-path `path_seq`, so the
                // default pair is per-path honest. The gate's pair is the
                // sender's own `symbols_sent` against the receiver's
                // `cum_received`. Release keeps `d_expected` in both arms.
                //
                // The local-drop law (paper §11.3): datagrams this sender
                // dropped before the wire (quinn's eviction, a rejected or
                // never-handed datagram) are matched out of the ESTIMATOR's
                // pair once the acked frontier has passed their sequence.
                // The release below and the delivery signal above keep
                // `(d_expected, d_received)`. Not applied in the
                // `RWM_LOSS_SENT_TRUTH` arm (bounded by
                // `loss_feed_bound_sent_truth`); the log is still released
                // there so it stays bounded.
                let mut logged = Vec::new();
                transport.drain_local_drops(path_id, &mut logged);
                let (fe, fr) = path.local_drop_match(d_expected, d_received, &mut logged);
                let (le, lr) = if crate::scheduler::loss_sent_truth_active() {
                    let sent = stats
                        .path_ref(path_id)
                        .map(|ps| ps.symbols_sent.load(Ordering::Relaxed))
                        .unwrap_or(0);
                    path.sender_truth_loss_delta(sent, cum_received)
                } else {
                    (fe, fr)
                };
                if le > 0 {
                    path.estimator.record_batch(le, lr);
                }
                // Lost symbols also left the wire: release them from in_flight
                // (the delivery branch above only subtracts received),
                // otherwise losses leak budget and the Copa gate jams.
                //
                // `RWM_RELEASE_1TO1` (default off): the same contaminated
                // `d_expected` leaks the budget gauge here as in the Ack arm.
                // Under the gate the term is deleted and `expire_in_flight`'s
                // RFC 9002 sweep of the charge log is the whole lost-symbol
                // release.
                if !crate::scheduler::release_1to1_active() && d_expected > 0 {
                    path.release_in_flight(d_expected.saturating_sub(d_received));
                }
                // ADR-0013: path monitoring stats.
                if let Some(ps) = stats.path_ref(path_id) {
                    ps.loss_rate_e6.store(
                        (path.estimator.loss_rate() * 1_000_000.0) as u64,
                        Ordering::Relaxed,
                    );
                    ps.throughput_bps
                        .store(path.estimator.throughput() as u64, Ordering::Relaxed); crate::control::tsend::feed(&mut path.estimator, ps.symbols_sent.load(Ordering::Relaxed));
                    ps.cwnd.store(path.cwnd as u64, Ordering::Relaxed);
                    ps.in_flight.store(path.in_flight as u64, Ordering::Relaxed);
                    ps.in_slow_start.store(path.in_slow_start, Ordering::Relaxed);
                    ps.symbols_received
                        .fetch_add(d_received as u64, Ordering::Relaxed);
                }
                // Publish the cwnd as the
                // pass-through substrate window (no-op unless
                // RWM_QUIC_CC=passthrough) — after the scheduler borrow ends.
                cc_window = Some(path.cwnd as u64 * COPA_SOLE_BYTES_PER_SYMBOL);
            }
        }
    }
    if let Some(bytes) = cc_window {
        transport.set_cc_window_bytes(path_id, bytes);
    }
    // Plain-mode Copa delivery feed. Diff this
    // ack's cumulative frontier + SACK ranges against the attribution
    // cursor and drive the per-path Copa machinery (send-interval
    // rate samples, in-flight release, cwnd dynamics, pass-through
    // window write). After the RTT recording above so the cwnd
    // update sees the freshest queue signal.
    if let Some(feed) = copa_feed {
        copa_feed_attribute(
            feed,
            path_id,
            next_expected,
            &sack_ranges,
            ctx.scheduler,
            transport,
            stats,
        );
    }
    // Update monitoring stats
    if echo_send_timestamp_us > 0 {
        if let Some(ps) = stats.path_ref(path_id) {
            ps.rtt_us.store(rtt_us, Ordering::Relaxed);
            ps.jitter_us.store(jitter_us as u64, Ordering::Relaxed);
        }
    }
    // The sender reads window_ack_seq via AtomicU64 in the sender loop.
    // SACK ranges drive reactive repair. Sacked-but-undelivered seqs
    // imply the seqs between them are missing at the receiver — invert
    // the ranges into gaps and feed the window sender's NACK repair
    // machinery (exact source retransmission, NACK budgets, per-seq
    // cooldown). This is window mode's only reactive-repair producer
    // (WindowNack is never sent).
    if !sack_ranges.is_empty() {
        // SACK flow control: the received ranges themselves let the
        // plain-reliable sender prune its sent-store for out-of-order
        // deliveries, so its flow-control window tracks true
        // outstanding rather than freezing on the
        // in-order cumulative frontier. Forward before inverting to
        // gaps (which drive the orthogonal targeted-retransmit path).
        //
        // v9: the report also carries `(next_expected, received_above)` --
        // the store gate's convergence evidence past the SACK prefix cap.
        // It rides the SACK-bearing acks only (the channel's existing
        // cadence: `GAP_ACK_MIN_INTERVAL` while the frontier is stalled, plus
        // the timer re-advertisement), so the depth-16 channel sees no new
        // pressure; a merge-only ack's count is superseded by the next
        // SACK-bearing one.
        if let Some(tx) = sack_tx {
            let _ = tx.try_send(super::SackReport {
                next_expected,
                received_above,
                ranges: sack_ranges.clone(),
            });
        }
        let gaps = sack_to_gaps(next_expected, &sack_ranges);
        if !gaps.is_empty() {
            debug!(path_id, gap_count = gaps.len(), first_gap = ?gaps.first(), "SACK gaps → NACK repair");
            if let Some(tx) = nack_tx {
                // `[FCAUSE]`: tag which receiver arm sent
                // this gap report, read off a field already in scope. The
                // receiver's timer-driven hole re-advertisement broadcasts one
                // message to every live path and so cannot carry a per-path
                // echo — it stamps `echo_send_timestamp_us: 0`, the same "no
                // counter payload" sentinel this handler already branches on
                // for its RTT update above. The data arm carries the real
                // batch timestamp. Classification only: both tags take the
                // identical path from here on.
                let cause = if echo_send_timestamp_us == 0 {
                    super::FireCause::GapRefresh
                } else {
                    super::FireCause::GapData
                };
                // `path_id` — the path this ack arrived on — rides with
                // the batch so the sender can say whether a hole was
                // resolved by a report from the path its original flew
                // on or from another. A label, like `cause`.
                // The snapshot's version rides with its gaps (`[SNAPV]`,
                // docs/derivations/dup-diag.md): the gap path orders reports by
                // it, never by arrival.
                let _ = tx.try_send((
                    cause,
                    path_id,
                    gaps,
                    Some(super::AboveReport { next_expected, received_above }),
                ));
            }
        }
    }
}

/// The v8 receiver-seat repair request (paper §7.6).
///
/// With no consumer armed it is counted and dropped, never acted on and
/// never panicked on, so a peer that speaks the arm to a binary that does
/// not is read off `repair_request_ignored()` rather than inferred from a
/// silence. With the arm armed it is forwarded to the local window sender
/// exactly as a `GenerationDeficit` is — one
/// channel, best-effort, and a dropped report is re-sent by the receiver on
/// its next cadence.
fn on_repair_request(
    ctx: &RxControlCtx<'_>,
    path_id: u32,
    spans: Vec<(u64, u16, u32)>,
    cause: u8,
) {
    debug!(
        path_id,
        spans = spans.len(),
        first = ?spans.first(),
        cause,
        "receiver-seat repair request"
    );
    match ctx.request_tx {
        // Best-effort, the `deficit_tx` contract exactly: the receiver
        // re-reports on its own cadence and the sender's want bookkeeping
        // self-corrects against the in-flight baseline.
        Some(tx) => {
            let _ = tx.try_send((cause, spans));
        }
        // No consumer: the arm is absent (or this is a generation seat,
        // where the span vocabulary has no server). Count it so the
        // absence is a reading.
        None => {
            REPAIR_REQUEST_IGNORED.fetch_add(1, Ordering::Relaxed);
        }
    }
}

fn on_generation_deficit(ctx: &RxControlCtx<'_>, path_id: u32, deficits: Vec<(u64, u32)>) {
    debug!(
        path_id,
        gen_count = deficits.len(),
        first = ?deficits.first(),
        "generation deficit feedback received"
    );
    // Forward to the local window sender's recovery loop (generation
    // mode only). Best-effort: a dropped report is re-sent by the
    // receiver next SRTT, and the in-flight accounting self-corrects.
    if let Some(tx) = ctx.deficit_tx {
        let _ = tx.try_send(deficits);
    }
}
