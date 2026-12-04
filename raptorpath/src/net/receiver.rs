//! The engine's receiver task: one datagram/stream message in, decode →
//! reassemble → in-order (or unordered) delivery to the TUN, plus every
//! control message the peer sends back.
//!
//! One `loop` around a `tokio::select!` over the message channel, the in-order
//! hold deadline, the deficit deadline and shutdown, preceded by the
//! receiver-local state. `run_impl` keeps setup and spawns; the captures are
//! cloned in `run_impl` and passed at the spawn
//! (`tokio::spawn(receiver::run_receiver(…))` builds the future on the
//! caller's thread; the body runs when the runtime first polls it).
//!
//! Threading Q2 (ownership by direction): the task owns the scheduler's RX
//! half (`RxScheduler`: arrival jitter, incoming loss) as a local and
//! publishes its outputs per path (`PathStats::xdir`); it reads the TX
//! values it needs (SRTT, RTprop, RTT jitter / σ, liveness) from the sender's
//! publication, and hands TX-state inputs to the sender as messages (the
//! decoder's FEC feedback, a dead-path revival nudge). No lock, no shared
//! scheduler.
//!
//! Ordering constraints:
//!   * the `rdiag` idle stopwatch brackets exactly the `select!`;
//!   * every way out of the loop (the channel closing, the shutdown
//!     broadcast, and the seven `break 'recv` exits: an unframable symbol or a
//!     closed TUN-inject channel on a window delivery path) falls through the
//!     one exit-flush site at the loop's end, and then the function ends.
//!
//! Exit flush: the `[SUCC]`/`[ETA]`/`[LAT]`/`[LATE]`/`[REQ]`/`[RANK]` gauges
//! live in one `RecvDiagBlock` (`net/recv_block.rs`) whose destructor prints
//! the block a last time marked `final=1`, so an object that completes in
//! under a second still reports; the loop's exit site calls the same
//! exactly-once flush first, while the decoder is still in scope for a fresh
//! `[RANK]` probe. Diagnostic only.
//!
//! Not covered here: `spawn_receiver_for_path` (the per-path datagram/stream
//! readers that feed this task's channel) and the control fast-path task
//! (`net/tasks/control_fastpath.rs`).
//!
//! The receiver's locals stay locals: no other phase reads them, so a
//! `ReceiverState` struct would add a `st.` prefix everywhere and buy nothing.
//! The exception is the diagnostic gauges' counters and printing, which live
//! in `receiver/diag.rs` as one struct per gauge.

use std::collections::BTreeMap;
use std::sync::Arc;
use std::sync::atomic::Ordering;
use std::time::Duration;

use bytes::Bytes;
use dashmap::DashMap;
use tracing::{debug, error, info, warn};

mod diag;

use self::diag::WIDLE_GAP_MIN_US;
use super::control_msg::{RxControlCtx, handle_rx_control_message};
use super::delivery::{WindowDelivery, delivered_prefix};
use super::reorder::ReorderBuffer;
use super::seq_bits::{ReceivedSeqs, SeqBits};
use super::{
    SenderCmd,
    GAP_ACK_MIN_INTERVAL, GEN_PIPE_MAX_GENS, PathBatchTracker, REPORT_INTERVAL,
    collect_gen_deficits, create_window_decoder, extract_window_packets, log_unframable,
    hole_nack_refresh, now_us, received_sack_ranges,
    shed_armed, shed_recv_budget_ok, shed_recv_hold, window_ack_emission,
};
use crate::fec::unified::RepairHeader;
use crate::fec::{FecBackend, WindowDecoder};
use crate::monitor::stats::{SharedStats, TxPublished};
use crate::scheduler::RxScheduler;
use crate::task_obs::RxSec;
use crate::transport::{ControlMessage, QuicTransport, WireMessage};

/// The engine's receiver task. Consumes `(path_id, WireMessage)` from the
/// shared inbound channel until the channel closes or shutdown fires.
///
/// Parameters are the task's captures, in the order `run_impl` declares
/// them.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn run_receiver(
    mut recv_shutdown_rx: tokio::sync::broadcast::Receiver<()>,
    mut msg_rx: tokio::sync::mpsc::Receiver<crate::transport::InboundBatch>,
    recv_tun_tx: tokio::sync::mpsc::Sender<Bytes>,
    // Threading Q2: the sender's input channel (a TX-direction control
    // message that reached this task anyway is handed on) and its command
    // channel (the FEC feedback, the revival nudge).
    recv_sender_in: tokio::sync::mpsc::Sender<crate::transport::InboundBatch>,
    recv_sender_cmd: tokio::sync::mpsc::Sender<SenderCmd>,
    recv_fec_backend: FecBackend,
    recv_transport: Arc<QuicTransport>,
    recv_path_tracking: Arc<DashMap<u32, PathBatchTracker>>,
    recv_stats: Arc<SharedStats>,
    recv_symbol_size: u16,
    recv_window_reliable: bool,
    recv_window_ooo: bool,
    recv_win_cap: u64,
    recv_window_generation: bool,
    recv_deficit_tx: tokio::sync::mpsc::Sender<Vec<(u64, u32)>>,
    // Request arms (A)/(B) (paper §7.6). `Some(..)` iff a request arm is live
    // on a plain reliable window; the local sender's own consumer sits on the
    // far end. `None` by default, where an arriving `RepairRequest` is counted
    // and dropped.
    recv_request_tx: Option<tokio::sync::mpsc::Sender<super::RepairRequestBatch>>,
    // Arm (A): the receiver requests at `l >= l*_recv`, and the per-seq
    // SACK->gap producer is suppressed by the collision seam. Resolved in
    // `run_impl` beside that seam so the two can never disagree.
    recv_request_law: bool,
    // Arm (B): the request carries the derived `m` instead of `m = 1`.
    // Composes with (A); alone it is the vocabulary-only wiring test.
    recv_rank_feedback: bool,
    ack_merge_recv: bool,
    recv_diag_on: bool,
    rdiag_probe: tokio::sync::mpsc::WeakSender<crate::transport::InboundBatch>,
    recv_gates: crate::gates::RuntimeGates,
    // `config.reorder_timeout_ms` / `config.reorder_max_size`.
    recv_reorder_timeout_ms: u64,
    recv_reorder_max_size: usize,
    // The contract's dial position (`config.protocol_hint`), the same value
    // `SenderPolicy::resolve` reads.
    recv_protocol_hint: crate::control::fec_rate::ProtocolHint,
) {
    // Window decoder: created once, long-lived (codec pinned at startup —
    // never rebuilt).
    let mut window_decoder: Box<dyn WindowDecoder> =
        create_window_decoder(recv_fec_backend, recv_symbol_size, recv_window_generation);
    // Threading Q2: the scheduler's RX half, owned here (plain `&mut`).
    let mut rx_sched = RxScheduler::new();
    // Paths whose revival nudge was sent while the sender's published flag
    // read dead (one nudge per dead spell, cleared when it reads live).
    let mut revive_sent: std::collections::HashSet<u32> = std::collections::HashSet::new();
    // Threading Q1: every control datagram this task sends (the WindowAcks —
    // still computed after decode, one per data datagram as before — the
    // deficit / request reports, the Pong) is staged here per path and handed
    // to the path's I/O owner once per inbound batch, right before the loop
    // waits: one control-lane batch per `recv_many` drain. A `RefCell` so the
    // shared `ControlCtx` can stage into it; no borrow crosses an `.await`.
    let acks = std::cell::RefCell::new(crate::transport::TxBatch::new());
    // The inbound batch being worked through (the owners' one-`Vec`-per-poll
    // batches, drained together by one `recv_many`).
    let mut inbox: Vec<crate::transport::InboundBatch> = Vec::new();
    let mut queued: std::collections::VecDeque<(u32, WireMessage)> =
        std::collections::VecDeque::new();
    // Messages processed since the last flush of `acks`.
    let mut since_flush: usize = 0;
    // The cumulative point for the window ACK (wire v9 `next_expected`): the
    // COUNT of the contiguous delivered prefix -- every seq below it has
    // been handed to the consumer; 0 = nothing delivered. (Through v8 this
    // was `highest_delivered_seq`, where 0 meant both "nothing" and "seq 0".)
    let mut next_expected: u64 = 0;
    // `[ACCT-RX]` frontier readout (account tests; a no-op in release).
    let acct_rx = diag::AcctRx::spawn();
    // The `next_expected` we last advertised in a WindowAck (dedupe for ack
    // sends; the shared window_ack_seq atomic carries the PEER's acks for the
    // local sender and must not be conflated with this). 0 = nothing yet, so
    // a delivered seq 0 alone (`next_expected = 1`) is advertised.
    let mut last_advertised_ack: u64 = 0;
    // Reorder buffer for window mode — delivers packets in sequence order.
    // Reliable policy (ρ = 1): holes are held until recovered, never
    // force-delivered past (in-order delivery is the reliability contract at
    // the receiver).
    //
    // Ordering is a per-stream delivery policy, independent of the codec
    // triangle. Two limits of the reorder horizon H:
    //   - in-order (H = ∞): hold at holes → the reorder buffer.
    //   - unordered (H = 0): emit each decoded unit the instant it decodes →
    //     no reorder buffer at all. Correct and lowest-latency for any
    //     consumer that does not need byte-stream order (objects reassembled
    //     by offset, datagrams, RPC/telemetry).
    // The in-order received prefix (for retention/ack) is then tracked by a
    // lightweight frontier over `received_seqs`.
    let mut reorder_buf = if recv_window_ooo {
        None
    } else if recv_window_reliable {
        Some(ReorderBuffer::new_reliable())
    } else if recv_reorder_timeout_ms > 0 {
        Some(ReorderBuffer::new(recv_reorder_timeout_ms, recv_reorder_max_size))
    } else {
        None
    };
    // Hand-off of window symbols to the consumer channel (`net/delivery.rs`):
    // ρ = 1 holds on a full channel (never drops), ρ < 1 drops.
    let mut window_delivery = WindowDelivery::new(recv_window_reliable);
    // δ-honest overload shedding, receiver arm (paper §5.6): the in-order hold
    // for the window EVICT path becomes the δ-derived H = b·SRTT (the reorder
    // timeout is the δ dial; b(Realtime) = ½ — this path exists only for the
    // Realtime hint) instead of the bulk-shaped 4×SRTT ∈ [60, 300] ms clamp,
    // while the give-up budget holds: holes given up ≤ ε̂_recv × frontier
    // (give-up is holes-only, so the realized fraction stays in the
    // FEC-residual class). Budget spent ⇒ the hold reverts to the 4×SRTT clamp
    // (serialize: ρ wins over δ). Armed only on the EVICT in-order path under
    // RWM_UNIFIED (the ρ = 1 reliable buffer never gives up);
    // `RWM_UNIFIED_SHED=0` = the serializing arm.
    let recv_shed_on = !recv_window_reliable
        && !recv_window_ooo
        && reorder_buf.is_some()
        && shed_armed(recv_gates.unified, false, recv_gates.unified_shed);
    if recv_shed_on {
        // Mechanism-liveness echo (`docs/measurement-discipline.md` rule 1).
        info!(
            "unified overload shedding ACTIVE at receiver (RWM_UNIFIED_SHED: in-order hold = delta-derived b*SRTT within the eps-class give-up budget)"
        );
    }
    // Holes given up (seqs the in-order frontier passed undelivered) and
    // the diag throttle for the [SHED-R] gauge.
    let mut recv_shed_holes: u64 = 0;
    let mut recv_shed_budget_open = true;
    let recv_shed_diag = recv_gates.diag;
    // `[QCLK]` at the receiver — the hole-refresh cadence this site realizes.
    // The harness SIGKILLs the server, so a `Drop` never reaches a server log;
    // this gauge is therefore also emitted on the same 1 s cadence, last line
    // wins.
    let mut recv_qclk_echo = crate::net::QuantileClockGauge::new("receiver");
    // `[RACK]` / `[RFA]` fire accounting at the receiver site (paper §7.1).
    let mut recv_rack_echo = crate::net::RackClockGauge::new();
    // `[RFA]` is a PLAIN-WINDOW instrument (the same configuration scope the
    // sender's `fa=` has — `recv_nack_tx` is None under generation). The line
    // echoes which machine it measured so no row is ever read out of scope.
    recv_rack_echo.set_recv_generation(recv_window_generation);
    // `[SUCC]`: the same-flow successor-arrival distribution — per hole,
    // detection → resolution, in three disjoint outcomes. See `net/succ.rs`
    // for the measurand, the origin event, and why it is detection rather
    // than hole creation. Always fed, on every arm: the datum must exist
    // wherever `gap_data` fires do. Only the raw dump is gated.
    //
    // `[ETA]` (`net/eta.rs`): per path, how late each arrival was against the
    // sender's own prediction, relative to that path's running best. Always
    // fed — including the `eta_rel = 0` sentinel, which is counted as the
    // bind fraction rather than filtered. Read-only; nothing branches on it.
    //
    // This gauge and the four below it (`[LAT]`, `[LATE]`, `[RANK]`,
    // `[SUCC]`) plus the `[REQ]` counters live in one `RecvDiagBlock`
    // (`net/recv_block.rs`), whose destructor prints the block a last time,
    // marked `final=1`, when the task ends. They are fed through
    // `blk.<gauge>`.
    let recv_eta = crate::net::eta::RecvEta::default();
    // `[LAT]` (`net/lat.rs`): delivered latency, decomposed. Per delivered
    // source symbol on the in-order window path: `A_x` (queue + sender dwell
    // above this path's floor), the reorder wait `R` classed by the `[SUCC]`
    // resolution record of the hole that released it, and the repair wait
    // `P`. Always fed; read-only.
    let recv_lat = crate::net::lat::LatGauge::default();
    // `[LATE]` / `[RANK]` (`net/late.rs`): the receiver's own seat. `[LATE]`
    // brackets every hole's lateness, classes it, and computes the request
    // law's hypothetical threshold `l*_recv` (paper §7.6) read-only from the
    // receiver's own heal density, with both its clamps' bind fractions.
    // `[RANK]` re-reads `frontier_probe` as (holes, pivots, deficit,
    // tail_overcount) unconditionally. Neither decides anything.
    // The contract's price at this seat: `delta_price` is the one surface a
    // hint names a δ on, and `RWM_DELTA` stands between the presets on it.
    // It enters `[LATE]` through the request bar and nowhere else.
    let recv_delta = crate::net::delta_price(recv_protocol_hint);
    let recv_late = crate::net::late::LateGauge::new(recv_delta);
    // `[LATE]`: the observed knee `H`. An arrival gap taken while the
    // frontier is frozen is the store-cap headroom running out — the
    // `[WIDLE]` measurand, read here ungated so `H` exists on every
    // diagnosed run.
    let mut late_last_arrival_us: u64 = 0;
    // `[LATE]`: whether the 2 ms `GAP_ACK_MIN_INTERVAL` floor, rather than
    // the lateness, decided when a hole could be reported at all — the
    // `sampler_bind` fraction, `blk.late_sampler_bound`.
    // `[REQ]` (paper §7.6 arms (A)/(B)): what this receiver asked for.
    // Reports built and put on the wire, spans in them, the widest `m` and the
    // acting threshold at the last build. Cumulative, printed on the `[LATE]`
    // cadence, last line wins — on both arms, so `on=0 sent=0` is the
    // control's own reading rather than a missing line. The counters are
    // `blk.req_*`.
    // `[RFA] late_after_aban`'s exact denominator: the seqs the in-order
    // frontier moved past without delivering — read off `[SUCC]`'s own
    // abandonment sweep. A later source copy for one of these is the EVICT
    // seat's repair waste; a copy for a seq that was delivered is an ordinary
    // duplicate. Bounded (a declared resource bound, oldest-first).
    const ABANDONED_TRACK_MAX: usize = 65_536;
    let mut abandoned_seqs: std::collections::BTreeSet<u64> = std::collections::BTreeSet::new();
    let recv_succ = crate::net::succ::SuccGauge::new(
        recv_window_generation,
        recv_gates.succ_dump,
        crate::net::succ::dump_max(),
    );
    // The block. Gate = the cadence site's own (`RWM_DIAG || RWM_FDIAG`),
    // captured once so the destructor keys on the same predicate the cadence
    // does.
    let mut blk = crate::net::recv_block::RecvDiagBlock::new(
        recv_gates.diag || recv_gates.fdiag,
        recv_succ,
        recv_eta,
        recv_lat,
        recv_late,
        recv_request_law,
        recv_rank_feedback,
    );
    let mut cadence = diag::Cadence::new(recv_gates.diag || recv_gates.fdiag);
    let mut recv_shed_diag_at = crate::clock::now();
    // Unordered delivery: next in-order seq not yet received (the frontier).
    // Walks `received_seqs` to drive the cumulative WindowAck (retention
    // pruning) while delivery itself is unordered.
    let mut ooo_frontier: u64 = 0;
    // Reliable mode: when delivery is stalled on a hole, periodically
    // re-advertise the gap (SACK-bearing WindowAck) — acks are
    // best-effort datagrams, and a lost gap report must not leave
    // recovery to the sender's single-seq tail sweep alone.
    let mut last_hole_nack_at = crate::clock::now();
    // When the receiver last asked for a repair (arm (A)/(B) request, data or
    // timer arm): the next timer-driven request is due one refresh later.
    let mut last_request_at: Option<std::time::Instant> = None;
    // Track received seqs for WindowNack gap reporting
    // A ring bitmap (threading R1; `net/seq_bits.rs`), not a tree: no node
    // allocation per seq, O(words) range reads.
    let mut received_seqs = SeqBits::new();
    // Wire v9 `received_above`: |received_seqs ∩ [next_expected, ∞)|,
    // maintained incrementally (every WindowAck carries it, including one per
    // data message under the ack merge).
    let mut recv_above = crate::net::ReceivedAbove::new();
    // Ack-merge control-datagram density gauge `[CTLD]` (RWM_DIAG only).
    let mut ctld = diag::Ctld::new(recv_diag_on);
    // Slow-path conversion gauges (RWM_DIAG only): `[C8CONV-R]`.
    let mut c8r = diag::C8r::new(recv_gates.diag);
    // Generation-deficit feedback, receiver arm (paper §5.8).
    // `gen_widths[anchor]` = the generation's K_g, learned from the wire
    // header (`window_count`) of any coded symbol for that anchor.
    // Deficit_g = K_g − rank_in(anchor, K_g). `last_deficit_send` paces the
    // reports to ~once per SRTT (plus an immediate report on decode progress).
    let mut gen_widths: BTreeMap<u64, u16> = BTreeMap::new();
    // Generation size G (mirrors the sender's RWM_GEN default). Lets the
    // receiver seed a provably-full generation's width (G) from the primary
    // seqs alone — see the seeding in `send_gen_deficits`. This closes the
    // small-G frontier-advance deadlock: a generation whose entire proactive
    // repair budget was lost on the wire would otherwise never enter
    // `gen_widths` (learned only from repair headers), so the receiver would
    // report zero deficit for it while the in-order frontier wedged on its
    // hole. At large G the whole ceil(G·r) budget is never fully lost.
    let recv_gen_size: u64 = recv_gates.gen_size as u64;
    // Number of outstanding generations whose deficit is reported (and
    // anti-wedge-seeded) per round. Default 6 (frontier-first serial tail);
    // `RWM_REPORT_GENS` lifts it to cover the whole in-flight range so every
    // hole is repaired in one round trip. Clamped to the wire cap
    // (MAX_ACK_IDS = 2000). Under the derived-depth pipeline (gen_pipe) the
    // whole M*-generation in-flight range must be reportable in one round, or
    // a frontier-first report re-serializes the deeper pipeline's recovery.
    let report_gens: usize = recv_gates
        .report_gens
        .unwrap_or(if recv_gates.gen_pipe { GEN_PIPE_MAX_GENS + 1 } else { 6 })
        .clamp(1, 2000);
    let mut last_deficit_send = crate::clock::now() - Duration::from_secs(1);
    // One past the highest seq seen (0 = nothing seen), so "a seq above the
    // cumulative point has been seen" is `seen_end > next_expected` with no
    // seq-0 ambiguity. The inclusive form is `highest_seen_seq(seen_end)`.
    let mut seen_end: u64 = 0;
    let mut last_nack_time = crate::clock::now();
    // Dupack analog: highest_seen at the last gap-advertising ack, and when
    // it was sent (rate limit) — see GAP_ACK_MIN_INTERVAL.
    let mut last_gap_ack_seen: u64 = 0;
    let mut last_gap_ack_time = crate::clock::now() - GAP_ACK_MIN_INTERVAL;
    // Controller feedback tracking for window mode (repairs fed / useful).
    let mut last_pi_repairs_fed: u64 = 0;
    let mut last_pi_repairs_useful: u64 = 0;

    // ── Proactive-frontier diagnosis (RWM_FDIAG) ──────────────────────
    // When the in-order frontier stalls on a hole p, is there already
    // buffered proactive repair covering p (→ the receiver should decode
    // now), or is it absent (→ the hole waits on a reactive ARQ source
    // retransmit)? For each stall we record how long the frontier sat on p
    // and how p was resolved: DECODE (a repair solved it, no round trip) vs
    // SOURCE (a retransmitted source symbol arrived, a ~1-RTT ARQ round).
    let mut fdiag = diag::Fdiag::new(recv_gates.fdiag);

    // ── Receiver wedge forensics (RWM_DIAG) ──────────────────────────────
    // Names the mechanism when the in-order frontier freezes while the
    // sender keeps retransmitting the blocker. Reported from the reliable
    // hole-refresh timer arm (which fires every 25–100 ms during any stall),
    // once per second after the frontier has been frozen > 1 s:
    //   * blocker seq + its decoder state (seen-as-source / recovered /
    //     output) + received_seqs membership → dup-filter wedge if
    //     seen && hole persists;
    //   * Data batches/symbols processed since the previous report → the
    //     intake rate, distinguishing "retransmits reach the decoder and
    //     are eaten" from "retransmits never reach the receive loop";
    //   * quinn DATAGRAM frame rx/tx per path → whether the wire is
    //     delivering frames that then die before `read_datagram()`.
    let mut wdiag = diag::Wdiag::new(recv_gates.diag);

    // Generation-deficit report (paper §5.8). Compute each frontier
    // generation's residual deficit from the decoder's current rank and send
    // it to the sender. `$force` sends even an empty vector (used on decode
    // progress so the sender clears wants for just-completed generations, and
    // on the periodic timer so a stalled/silent sender is re-pulled). Shared
    // by the data arm (progress) and the timer arm (liveness), so a sender
    // that has gone quiet keeps being told the true deficit until every
    // generation decodes.
    macro_rules! send_gen_deficits {
        ($dec:expr, $force:expr) => {{
            if recv_window_generation {
                // Anti-wedge seeding (small-G frontier-advance deadlock). Seed
                // the width (= G) of every generation that is provably full —
                // one whose end lies at or below the highest seq seen, so its
                // G source symbols certainly exist — starting at the frontier
                // generation (where `ooo_frontier` is stuck on a hole). The
                // deficit for such a generation is then computable from the
                // primary seqs alone (`rank_in`'s recovered-count branch),
                // without ever having seen a repair for it. Without this, a
                // generation whose entire ceil(G·r) proactive repair was lost
                // would never enter `gen_widths`, so the receiver would report
                // zero deficit while its hole wedged the frontier. The final
                // (possibly partial) generation is left to repair-header
                // learning (its true width is not yet known to be G). Seeds
                // the whole reportable range, so a generation whose proactive
                // budget was lost is NACKed in the same round as the frontier.
                let g_front = ooo_frontier / recv_gen_size;
                let g_top = highest_seen_seq(seen_end) / recv_gen_size;
                let g_hi = g_top.min(g_front + report_gens as u64);
                let mut g = g_front;
                while g <= g_hi {
                    let anchor = g * recv_gen_size;
                    if anchor + recv_gen_size <= highest_seen_seq(seen_end) + 1 {
                        gen_widths.entry(anchor).or_insert(recv_gen_size as u16);
                    }
                    g += 1;
                }
            }
            if recv_window_generation && !gen_widths.is_empty() {
                gen_widths.retain(|&a, &mut k| a + k as u64 > ooo_frontier);
                // Report every outstanding generation's deficit (up to
                // report_gens = the whole in-flight range) in one report, so
                // the sender repairs all holes in a single round trip rather
                // than frontier-first serially.
                let deficits = collect_gen_deficits(&gen_widths, report_gens, |anchor, k| {
                    $dec.rank_in(anchor, k)
                });
                if !deficits.is_empty() || $force {
                    last_deficit_send = crate::clock::now();
                    if recv_gates.trace {
                        let total: u32 = deficits.iter().map(|(_, d)| d).sum();
                        crate::readout!(
                            "[RCV] frontier={} gens_tracked={} deficits={:?} total_deficit={}",
                            ooo_frontier, gen_widths.len(), deficits, total
                        );
                    }
                    let msg = ControlMessage::GenerationDeficit { deficits };
                    let live_now = recv_stats.live_path_ids();
                    for pid in live_now {
                        let _ = recv_transport.send_control_datagram(&mut acks.borrow_mut(), pid, msg.clone());
                    }
                }
            }
        }};
    }

    // `[SUCC]` abandonment sweep: every hole the in-order frontier `$frontier`
    // moved past is stamped and remembered (bounded, oldest-first) for the
    // `[RFA] late_after_aban` denominator. Read-only.
    macro_rules! sweep_abandoned {
        ($frontier:expr) => {{
            for rec in blk.succ.abandon_below($frontier, crate::clock::now()) {
                blk.late.note_hole(rec.outcome, rec.cross, rec.us, rec.hi_us);
                abandoned_seqs.insert(rec.seq);
            }
            while abandoned_seqs.len() > ABANDONED_TRACK_MAX {
                if let Some(&oldest) = abandoned_seqs.iter().next() {
                    abandoned_seqs.remove(&oldest);
                }
            }
        }};
    }

    // EVICT hold expiry on `$reorder`: drain the expired entries, account the
    // holes the frontier gave up (δ-honest shed: seqs the frontier passed
    // minus entries actually delivered; `$gate` is the call site's own
    // `recv_shed_on` read, `$in_shed` its extra shed-gated gauge), run
    // `$after` (the timer arm's `[SUCC]` sweep, which sees the advanced
    // frontier), then force-deliver the entries. `$label` is the receive
    // loop's label (macro labels are hygienic): an unframable entry fails
    // closed (ADR-0078).
    macro_rules! expire_hold {
        ($label:lifetime, $reorder:ident, $gate:expr, $in_shed:block, $after:block) => {{
            let shed_frontier_before = $reorder.next_deliver_seq();
            let expired = $reorder.drain_expired(crate::clock::now());
            if $gate {
                recv_shed_holes += $reorder
                    .next_deliver_seq()
                    .saturating_sub(shed_frontier_before)
                    .saturating_sub(expired.len() as u64);
                $in_shed
            }
            $after
            for (dseq, ddata, _) in expired {
                debug!(seq = dseq, "window hold expired — force-delivering");
                // Read before `next_expected` moves.
                let pkts = match extract_window_packets(&ddata) {
                    Ok(p) => p,
                    Err(_) => {
                        log_unframable(dseq, &ddata);
                        break $label;
                    }
                };
                for pkt_data in pkts {
                    let _ = recv_tun_tx.try_send(ddata.slice_ref(pkt_data));
                }
                next_expected = next_expected.max(dseq + 1);
            }
        }};
    }

    // The timer-driven WindowAck: ONE message broadcast to every live path
    // (hole re-advertisement, hold-expiry unwedge, retry-wake ack), so it
    // cannot carry a per-path counter. `cum_expected = cum_received = 0` is
    // the "no counter payload" sentinel, parallel to the echo == 0 timer-ack
    // sentinel.
    macro_rules! broadcast_window_ack {
        ($received_above:expr, $sack_ranges:expr) => {{
            let ack_msg = ControlMessage::WindowAck {
                next_expected,
                received_above: $received_above,
                sack_ranges: $sack_ranges,
                echo_send_timestamp_us: 0,
                jitter_us: 0,
                cumulative_received: 0,
                cum_expected: 0,
                cum_received: 0,
            };
            let live_now = recv_stats.live_path_ids();
            for pid in live_now {
                let _ = recv_transport.send_control_datagram(&mut acks.borrow_mut(), pid, ack_msg.clone());
            }
        }};
    }

    // ── Request arms (A)/(B): the receiver-seat repair request (paper §7.6)
    //
    // `REQUEST <=> l >= l*_recv`. `l*_recv` is `[LATE]`'s own threshold — the
    // acting name and the hypothetical name are one function, so the number
    // this arm requests at and the number the gauge prints can never be two
    // laws — and the hole set is `[SUCC]`'s own open map, the only place the
    // receiver's holes and their exposure instants exist.
    //
    // An unestimable `l*` acts as 0, and `[LATE]` still prints `-`: the two
    // states stay distinguishable on the line; the decision takes the
    // conservative limit — with no evidence at all, request immediately.
    // Requesting nothing until the first hole closes would make the arm's
    // bootstrap depend on the very backstop it is measuring.
    //
    // One path, not a broadcast. A request is a state snapshot of the
    // receiver's open holes and is re-built on every report; broadcasting it
    // would hand the sender N identical snapshots whose in-flight baselines
    // have not moved between them, and it would serve each one. A dropped
    // datagram costs one cadence, the same contract the SACK gap report runs
    // under.
    //
    // `$dec` is the window decoder (for `frontier_probe`'s rank deficit),
    // `$pid` the path to send on, `$cause` the `[FCAUSE]` class of the arm
    // that built it — the DATA arm or the timer-driven REFRESH arm. The tag
    // is carried, not acted on.
    macro_rules! send_repair_request {
        ($dec:expr, $pid:expr, $cause:expr) => {{
            // The arm, read off the two resolved predicates rather than off
            // `recv_request_tx`: that channel is the local sender's seat (it
            // rides in `ControlCtx` so an inbound request reaches this
            // process's own window sender), and the request this macro builds
            // goes on the wire to the peer.
            if recv_request_law || recv_rank_feedback {
                let (lstar_opt, _knee_bound) = blk.late.request_lateness();
                let lstar = lstar_opt.unwrap_or(0);
                blk.req_lstar_us = lstar;
                let now_rq = crate::clock::now();
                let holes = blk.succ.holes_at_least(
                    now_rq,
                    lstar,
                    crate::net::MAX_NACK_GAPS,
                );
                blk.req_holes_n = holes.len() as u64;
                if !holes.is_empty() {
                    // `A*` at the receiver — a declared resource bound. The
                    // sender's retained trailing span is not observable from
                    // here, so `m` is bounded by the two quantities that are:
                    // the receiver's own outstanding span (asking about seqs
                    // it has not seen is meaningless) and the retained window
                    // both ends share (`generate_repair_range` refuses beyond
                    // what the encoder holds). The refusal is still counted
                    // (`[REQS] wa1_none`).
                    let a_star = seen_end
                        .saturating_sub(next_expected)
                        .min(recv_win_cap);
                    let m = crate::net::late::request_m(
                        blk.late.pi0(),
                        recv_rank_feedback,
                        a_star,
                    );
                    let mut spans: Vec<(u64, u16, u32)> = Vec::new();
                    if m <= 1 {
                        // The copy — `(s, 1, 1)` is 'resend seq s' exactly, so
                        // arm (A) changes only the timing of the bytes on the
                        // wire.
                        for &h in &holes {
                            spans.push((h, 1, 1));
                        }
                    } else {
                        // The span. `k = holes - pivots` over `[a, a+m)` from
                        // `frontier_probe`. Spans do not overlap: a hole
                        // already covered by the previous span is already
                        // asked for.
                        let mut cursor = 0u64;
                        for &h in &holes {
                            if h < cursor {
                                continue;
                            }
                            let end = h.saturating_add(m as u64);
                            let (hn, pv) = $dec.frontier_probe(h, end.saturating_sub(1));
                            let k = hn.saturating_sub(pv).max(1).min(u32::MAX as u64) as u32;
                            spans.push((h, m, k));
                            cursor = end;
                        }
                    }
                    blk.req_m_max = blk.req_m_max.max(m as u64);
                    blk.req_span_n += spans.len() as u64;
                    let msg = ControlMessage::RepairRequest {
                        spans,
                        cause: $cause.as_u8(),
                    };
                    if recv_transport.send_control_datagram(&mut acks.borrow_mut(), $pid, msg).is_ok() {
                        blk.req_sent += 1;
                        last_request_at = Some(now_rq);
                    }
                }
            }
        }};
    }
    // `[RDIAG]`: idle time, message count and queue depth per ~500 ms window.
    let mut rdiag = diag::Rdiag::new(recv_gates.rdiag);

    // Threading R1 (`RWM_RTOBS=2`): the loop's per-section CPU and backlog.
    let rxp = crate::task_obs::RxProbe::new();

    'recv: loop {
        // Threading Q1 (plan rule 3, batch at the consumer): the messages of
        // one `recv_many` drain are processed back to back; the loop only
        // waits — flushing its staged control datagrams to the owners, then
        // evaluating the hold/deficit deadlines and entering the `select!` —
        // once the drained batch is exhausted. (Known effect, declared: the
        // deadlines and their `[QCLK]` sample are evaluated once per wait,
        // not once per message of a batch.)
        let waiting = queued.is_empty();
        if waiting {
            // Prune old entries from received_seqs tracking and the window
            // decoder's recovered/pivot/dedup state. Everything below the
            // decode-inert floor (delivered prefix minus two windows) is
            // inert: repairs only reference the sender's current window,
            // which sits at or above its ack (= our delivered point).
            // Evaluated at every wait (once per drained `recv_many` batch),
            // not on the 2 s report tick (paper §5.2 "Retained state"): the
            // decoder then holds 2·W_cap plus one drain instead of ~2 s of
            // payloads.
            // RWM_RDIAG only: count and time the prune (measurement; the
            // prune itself never reads these).
            let rdiag_prune_t = rdiag.prune_start();
            let prune_before = decode_inert_floor(next_expected, recv_win_cap);
            // Sync the `received_above` counter first: the prune
            // removes only seqs below the cumulative point, which
            // a synced counter no longer counts.
            recv_above.sync(&received_seqs, next_expected);
            received_seqs.prune_below(prune_before);
            window_decoder.advance(prune_before);
            rdiag.prune_end(rdiag_prune_t);
        }
        // The staged control datagrams go to the owners before every wait
        // AND at least every INBOUND_BATCH_MAX processed messages: an ack is
        // never held behind more than one owner batch's worth of processing
        // (≤ 32 messages), however deep the drain — without the second
        // clause the first message's ack would wait for the whole drain (up
        // to MSG_CHANNEL_BATCHES × 32 messages) and its RTT sample with it.
        if waiting || since_flush >= crate::transport::io_owner::INBOUND_BATCH_MAX {
            since_flush = 0;
            let mut b = std::mem::take(&mut *acks.borrow_mut());
            recv_transport.flush(&mut b).await;
            *acks.borrow_mut() = b;
        }
        since_flush += 1;
        // Periodic generation-deficit report deadline: re-report the frontier
        // deficit ~once per SRTT even absent new data, so a sender that
        // emitted its budget and went quiet is always re-pulled and a lost
        // report is retransmitted. Only armed once a generation is known.
        let deficit_deadline: Option<tokio::time::Instant> =
            if waiting && recv_window_generation && !gen_widths.is_empty() {
                let srtt = live_tx_views(&recv_stats).iter().map(|v| v.srtt).max();
                let interval = srtt
                    .map(|s| s.clamp(Duration::from_millis(3), Duration::from_millis(50)))
                    .unwrap_or(Duration::from_millis(10));
                let elapsed = last_deficit_send.clock_elapsed();
                let remaining = interval.saturating_sub(elapsed);
                Some(tokio::time::Instant::now() + remaining)
            } else {
                None
            };

        // In-order hold drain timer (both modes): refresh the SRTT-adaptive
        // timeout and compute the oldest-entry expiry. Only when entries are
        // pending — the common case skips the SRTT reads. Window mode needs this
        // timer too: a drain that ran only on symbol arrival lets a hole
        // deadlock the whole tunnel (hole → no delivery advance → no
        // WindowAck → sender window full → no sends → no arrivals → no drain).
        let reorder_deadline: Option<tokio::time::Instant> = {
            let pending = if recv_window_ooo {
                // Unordered delivery holds nothing, but a hole in the
                // received prefix still needs the tail-recovery timer to
                // re-advertise the gap (SACK WindowAck) so the sender
                // retransmits it — the same reliability backstop the
                // in-order buffer's pending_count provided.
                seen_end > next_expected
            } else {
                reorder_buf.as_ref().is_some_and(|rb| rb.pending_count() > 0)
            };
            if waiting && pending {
                let (srtt, sigma_us) = {
                    let live = live_tx_views(&recv_stats);
                    // σ feeds only the `[QCLK]` readout.
                    (
                        live.iter().map(|p| p.srtt).max(),
                        live.iter().filter_map(|p| p.rtt_sigma_us).max(),
                    )
                };
                let deadline = if recv_window_reliable {
                    // Reliable policy: the hole is never given up on — this
                    // timer instead re-advertises the gap (SACK WindowAck) at
                    // 2×SRTT cadence until recovered.
                    let refresh = hole_nack_refresh(srtt);
                    // Every arm, control included — see the sender's twin.
                    recv_qclk_echo.record(
                        refresh.as_micros() as u64,
                        srtt.map_or(0, |s| s.as_micros() as u64),
                        sigma_us,
                    );
                    // ── Request arm (A): the deadline term (paper §7.6) ──
                    //
                    //     deadline = min( refresh ,
                    //                     max( earliest A_hat + l* ,
                    //                          last_request_at + refresh ) )
                    //
                    // The refresh cadence is clocked by the last report, so a
                    // hole that gets no further arrivals — exactly the case
                    // the request law exists for, since an arrival is what
                    // exposes a hole — would wait a whole refresh before it
                    // could be asked for. `earliest A_hat + l*` is the instant
                    // the oldest open hole becomes requestable, and taking the
                    // `min` makes `l >= l*` the binding condition rather than
                    // an upper bound on it. The `max` keeps a hole that stays
                    // open past `A_hat + l*` from pulling the deadline into
                    // the past on every pass (a busy loop): once a request has
                    // gone, the next is due one refresh later.
                    //
                    // Arm absent ⇒ this reduces to `last_hole_nack_at +
                    // refresh`, with no allocation and no clock read.
                    let mut hole_deadline = last_hole_nack_at + refresh;
                    if recv_request_law {
                        if let Some(a_hat) = blk.succ.oldest_open_at() {
                            let mut due = a_hat
                                + Duration::from_micros(
                                    blk.late.request_lateness().0.unwrap_or(0),
                                );
                            if let Some(last) = last_request_at {
                                due = due.max(last + refresh);
                            }
                            if due < hole_deadline {
                                hole_deadline = due;
                            }
                        }
                    }
                    Some(hole_deadline)
                } else {
                    // δ-honest shed (paper §5.6): under the unified realtime
                    // machine the EVICT hold is the δ dial b·SRTT while the
                    // ε̂-class give-up budget is open; the 4×SRTT clamp
                    // otherwise (always with the law off).
                    if recv_shed_on {
                        let eps_recv = live_rx_loss_max(&recv_stats, &rx_sched);
                        let frontier = reorder_buf
                            .as_ref()
                            .map(|rb| rb.next_deliver_seq())
                            .unwrap_or(0);
                        recv_shed_budget_open =
                            shed_recv_budget_ok(recv_shed_holes, frontier, eps_recv);
                    }
                    let hold = srtt.map(|s| {
                        shed_recv_hold(s, recv_shed_on, recv_shed_budget_open)
                    });
                    let rb = reorder_buf.as_mut().expect("pending implies Some");
                    if let Some(h) = hold {
                        rb.set_timeout(h);
                    }
                    rb.oldest_deadline()
                };
                deadline.map(|d| {
                    let remaining = d.saturating_duration_since(crate::clock::now());
                    tokio::time::Instant::now() + remaining
                })
            } else {
                None
            }
        };

        // ADR-0015: select between message arrival, in-order-hold expiry,
        // and shutdown signal
        let rdiag_t0 = rdiag.wait_start(waiting);
        let (path_id, msg) = match queued.pop_front() {
            Some(m) => m,
            None => tokio::select! {
            // One coop-budget unit per drain, never per message (the P2a
            // lesson); the owners' batches are flattened into `queued`.
            n = msg_rx.recv_many(&mut inbox, super::MSG_CHANNEL_BATCHES) => {
                if n == 0 {
                    break; // channel closed
                }
                for mut b in inbox.drain(..) {
                    // The owner's one-`Vec`-per-poll batch: flattened into
                    // `queued`, then handed back to its path's owner for the
                    // next poll (threading R1; a batch carries one path).
                    let path = b.first().map(|m| m.0);
                    queued.extend(b.drain(..));
                    if let Some(v) = path.and_then(|p| recv_transport.view(p)) {
                        v.recycle_inbound(b);
                    }
                }
                rxp.backlog(queued.len());
                match queued.pop_front() {
                    Some(m) => m,
                    None => continue, // only empty batches
                }
            }
            _ = async {
                match deficit_deadline {
                    Some(d) => tokio::time::sleep_until(d).await,
                    None => std::future::pending().await,
                }
            } => {
                // Periodic generation-deficit report (liveness): re-tell the
                // sender the true residual deficit for every frontier
                // generation, even with no new arrivals, so a sender that
                // emitted its budget and stalled is re-pulled to completion.
                {
                    let dec = &window_decoder;
                    send_gen_deficits!(dec, true);
                }
                continue;
            }
            _ = async {
                match reorder_deadline {
                    Some(d) => tokio::time::sleep_until(d).await,
                    None => std::future::pending().await,
                }
            } => {
                // Reliable window (ρ = 1): never give up on a hole.
                // Re-advertise the gap with a SACK-bearing WindowAck so the
                // sender's targeted-retransmit / repair machinery races it
                // until recovered — the hold-expiry force-delivery below is
                // the EVICT policy's move and is structurally skipped here.
                if recv_window_reliable {
                    last_hole_nack_at = crate::clock::now();
                    last_request_at = Some(last_hole_nack_at);
                    // Wedge forensics: the frontier is stalled (this arm only
                    // fires with a pending hole).
                    wdiag.wedge_report(
                        next_expected,
                        reorder_buf.as_ref(),
                        ooo_frontier,
                        window_decoder.as_ref(),
                        &received_seqs,
                        seen_end,
                        &recv_stats,
                        &recv_transport,
                    );
                    let sack_ranges = received_sack_ranges(
                        &received_seqs,
                        next_expected,
                        highest_seen_seq(seen_end),
                    );
                    let received_above = recv_above.sync(&received_seqs, next_expected);
                    debug!(
                        next_expected,
                        seen = highest_seen_seq(seen_end),
                        ranges = sack_ranges.len(),
                        received_above,
                        "reliable window: hole stalled — re-advertising gap"
                    );
                    broadcast_window_ack!(received_above, sack_ranges);
                    // Request arms (A)/(B): the timer arm's request. This is
                    // the arm the deadline term above pulls forward to
                    // `earliest A_hat + l*`, and it is the only producer for a
                    // hole that gets no further arrivals. Cause tag: the
                    // receiver's timer-driven refresh, in `[FCAUSE]`'s own
                    // vocabulary.
                    if recv_request_law || recv_rank_feedback {
                        let pid_rq = recv_stats.live_path_ids().first().copied();
                        if let Some(pid) = pid_rq {
                            let dec = &window_decoder;
                            send_repair_request!(
                                dec,
                                pid,
                                crate::net::FireCause::GapRefresh
                            );
                        }
                    }
                    continue;
                }
                // Give up on the hole(s): force-deliver expired entries
                // (plus everything they unblock) so the tunnel never
                // stalls on an unrecoverable symbol.
                if let Some(ref mut reorder) = reorder_buf {
                    expire_hold!('recv, reorder, recv_shed_on, {
                        if recv_shed_diag
                            && recv_shed_diag_at.clock_elapsed() >= Duration::from_millis(500)
                        {
                            recv_shed_diag_at = crate::clock::now();
                            crate::readout!(
                                "[SHED-R] holes={} frontier={} budget_open={}",
                                recv_shed_holes,
                                reorder.next_deliver_seq(),
                                recv_shed_budget_open,
                            );
                        }
                    }, {
                        // `[SUCC]`: the hold-expiry give-up is the OTHER site
                        // the frontier can jump a hole at, and it is swept
                        // here rather than at the next arrival so an
                        // abandoned hole's age is stamped when it was
                        // abandoned. Read-only.
                        sweep_abandoned!(reorder.next_deliver_seq());
                    });
                    // Advertise the advanced cumulative point to the
                    // PEER so its sender-side ack state (retransmit
                    // buffer, window advance) opens even with no
                    // further arrivals (the deadlock cycle above) —
                    // send a bare WindowAck now in case none comes.
                    if next_expected > last_advertised_ack {
                        last_advertised_ack = next_expected;
                        broadcast_window_ack!(
                            recv_above.sync(&received_seqs, next_expected),
                            Vec::new()
                        );
                    }
                }
                continue;
            }
            // ρ = 1 retry wake: packets held on a full consumer channel go
            // out the moment it has room (event-driven, never blocks the
            // loop), and the ack they unblock is advertised right away.
            // While held, the cumulative ack stalls, so the sender's tail sweep
            // retransmits the blocker: back-pressure, expected (not loss).
            permit = recv_tun_tx.reserve(), if window_delivery.is_holding() => {
                let flushed = match permit {
                    Ok(p) => window_delivery.flush_with_permit(p, &recv_tun_tx),
                    Err(_) => Err(super::delivery::Closed),
                };
                if flushed.is_err() {
                    error!("TUN inject channel closed");
                    break 'recv;
                }
                let next_unreleased = reorder_buf
                    .as_ref()
                    .map(|rb| rb.next_deliver_seq())
                    .unwrap_or(ooo_frontier);
                next_expected = next_expected.max(delivered_prefix(
                    next_unreleased,
                    window_delivery.lowest_held(),
                ));
                if next_expected > last_advertised_ack {
                    last_advertised_ack = next_expected;
                    broadcast_window_ack!(
                        recv_above.sync(&received_seqs, next_expected),
                        Vec::new()
                    );
                }
                continue;
            }
            _ = recv_shutdown_rx.recv() => {
                info!("receiver shutting down");
                break;
            }
        },
        };
        rdiag.wait_end(rdiag_t0, queued.len(), &rdiag_probe, window_decoder.as_ref(), recv_win_cap);
        let rxp_is_data = matches!(msg, WireMessage::Data(_));
        let rxp_t_msg = rxp.begin();
        match msg {
            WireMessage::Data(batch) => {
                let batch_send_ts = batch.send_timestamp_us;
                // v8: the sender's own delivery prediction for this batch,
                // us relative to `batch_send_ts`. 0 = no prediction.
                let batch_eta_rel_us = batch.eta_rel_us;
                let batch_seq = batch.batch_seq;
                let symbol_count = batch.symbols.len() as u32;
                wdiag.on_data_batch(symbol_count);

                // Record arrival for RTCP-style jitter calculation, and the
                // keepalive (received data = path is alive). Threading Q2:
                // the jitter is the RX half's (owned here); liveness is the
                // sender's state, so the arrival is STAMPED for it
                // (`xdir.rx_seen_us`, applied by the sender's `sync_rx` as a
                // `touch_path` at that instant) and, if the sender's
                // published flag reads the path dead, it is nudged once so
                // the revival does not wait for its next natural wake.
                {
                    let arrival_us = now_us();
                    // `[ETA]`'s reference lag: RTprop when this endpoint has
                    // one, its SRTT otherwise — the sender's published values
                    // (threading Q2) — and the source of that SRTT (Copa's
                    // wire clock vs the app echo, which differ by the
                    // sender's own reservoir dwell). Both are printed; the
                    // gauge never picks silently.
                    let ps = recv_stats.path_ref(path_id);
                    let (eta_tau_us, eta_src) = match ps.as_ref().and_then(|ps| ps.xdir.tx()) {
                        Some(v) => (
                            v.min_rtt
                                .map(|d| d.as_micros() as u64)
                                .unwrap_or_else(|| v.srtt.as_micros() as u64),
                            if crate::scheduler::copa_wire_active() {
                                crate::net::eta::SrttSource::Wire
                            } else {
                                crate::net::eta::SrttSource::Echo
                            },
                        ),
                        None => (0, crate::net::eta::SrttSource::Echo),
                    };
                    let est = &mut rx_sched.path_mut(path_id).estimator;
                    est.record_arrival(batch_send_ts, arrival_us);
                    if let Some(ps) = ps.as_ref() {
                        // Update jitter in monitoring stats
                        ps.jitter_us.store(est.jitter_us() as u64, Ordering::Relaxed);
                        ps.xdir.publish_rx(est.rx_loss_rate(), est.jitter_us());
                        ps.xdir.rx_seen_us.store(arrival_us, Ordering::Relaxed);
                        if ps.active.load(Ordering::Relaxed) {
                            revive_sent.remove(&path_id);
                        } else if revive_sent.insert(path_id) {
                            let _ = recv_sender_cmd.try_send(SenderCmd::Revive(path_id));
                        }
                    }
                    drop(ps);
                    let rxp_t = rxp.begin();
                    blk.eta.observe(
                        path_id,
                        batch_send_ts,
                        arrival_us,
                        batch_eta_rel_us,
                        eta_tau_us,
                        eta_src,
                    );
                    // `[LAT]`'s `A_x`, on the same instant and the same two
                    // clock readings the `[ETA]` gauge just used — one
                    // arrival, one pair of timestamps, so the two gauges can
                    // never describe different events. Source symbols only: a
                    // seq the decoder reconstructs never rode a wire as itself
                    // and has no queueing time of its own, so it is absent
                    // from `ax` rather than credited a zero.
                    // The batch's SOURCE seqs, read before the decoder
                    // consumes it (a repair symbol's `block_id` is its window
                    // anchor, not a seq it delivers). Iterated in place: the
                    // per-message `Vec` this used to collect is gone
                    // (threading R1).
                    for sym in batch.symbols.iter().filter(|sym| !sym.is_repair) {
                        blk.lat.note_arrival(sym.block_id, path_id, batch_send_ts, arrival_us);
                    }
                    // `[LATE]`'s knee: the gap since the previous arrival,
                    // counted only while the in-order frontier is behind the
                    // highest seq seen. A gap with the frontier caught up is
                    // the application idling; a gap with the frontier frozen
                    // is the store running out of headroom, which is what `H`
                    // is. Ungated — the `[WIDLE]` machinery's own 3 ms floor.
                    if late_last_arrival_us > 0 && seen_end > next_expected {
                        let gap = arrival_us.saturating_sub(late_last_arrival_us);
                        if gap >= WIDLE_GAP_MIN_US {
                            blk.late.note_knee(gap);
                        }
                    }
                    late_last_arrival_us = arrival_us;
                    rxp.end(RxSec::Book, rxp_t);
                }

                // Track batch sequences for loss detection (ADR-0003).
                // Ack-merge (RWM_ACK_MERGE): read the tracker's cumulative
                // totals in the same borrow — they are the WindowAck counter
                // payload, the (expected, received) pair carried as running
                // sums so the sender can diff them. Cumulative, not per-ack:
                // a dropped control datagram then costs nothing.
                let (expected, _received_total, cum_expected, cum_received) = {
                    let mut tracker = recv_path_tracking
                        .entry(path_id)
                        .or_insert_with(PathBatchTracker::new);
                    // v9: keyed on the batch's per-path sequence
                    // (`path_seq`), never the global `batch_seq` -- the
                    // other paths' batches are not this path's losses.
                    let (e, r) = tracker.record(&batch);
                    (e, r, tracker.total_expected, tracker.total_received)
                };

                // The window receive path (the one pipeline, ADR-0069).
                {
                    let win_dec = &mut window_decoder;
                    // Generation-deficit feedback: learn each generation's
                    // K_g self-describingly from the wire header (window_start
                    // = anchor, window_count = K_g) of every coded symbol, and
                    // note whether this batch made any decode progress (drives
                    // an immediate deficit report).
                    let mut recovered_any = false;
                    if recv_window_generation {
                        for symbol in &batch.symbols {
                            let hdr = symbol
                                .is_repair
                                .then(|| RepairHeader::parse(&symbol.data))
                                .flatten();
                            if let Some(hdr) = hdr {
                                // Filling-generation repair (proactive pacer):
                                // its wire `window_count` is the full generation
                                // width G even though the generation is only
                                // partially sent, so it must not teach
                                // `gen_widths` — that would make the receiver
                                // report a K_g−rank deficit of (G − current fill)
                                // and flood reactive recovery for a generation
                                // that is not fully sent yet. The FILL_FLAG is
                                // bit 31 of the 4-byte coded-index. A filling
                                // generation enters `gen_widths` only once it is
                                // provably full (anti-wedge seeding) or a
                                // sealed/deficit repair arrives. Present-at-stall
                                // recovery of its holes is proactive (no deficit
                                // needed).
                                if hdr.is_fill() {
                                    continue;
                                }
                                let count = hdr.width as u16;
                                if count > 0 {
                                    let e = gen_widths.entry(hdr.anchor).or_insert(0);
                                    if count > *e {
                                        *e = count;
                                    }
                                }
                            }
                        }
                    }
                    for symbol in &batch.symbols {
                        // The reorder buffer's held-span bound, enforced
                        // BEFORE the decoder sees the symbol: a refused one is
                        // neither recorded nor acked (a decoder that has output
                        // a seq never emits it again), so it reads as lost and
                        // the sender's recovery re-sends it once the frontier
                        // has advanced -- a retransmit, never a stall.
                        if let Some(rb) = reorder_buf.as_mut() {
                            if !rb.admits_through(wire_top_seq(symbol)) {
                                rb.note_refused();
                                continue;
                            }
                        }
                        // Conversion DIAG: a source arrival for a seq already
                        // received = a displacement-only delivery on this path
                        // (its goodput was already banked by the other copy).
                        c8r.note_dup(path_id, || {
                            !symbol.is_repair && received_seqs.contains(symbol.block_id)
                        });
                        // `[RFA]`: the realized false-repair class, read before
                        // the symbol is fed (the probe is about the state this
                        // arrival is about to change). See the event-class
                        // definition in `net/mod.rs` beside
                        // `RACK_SPURIOUS_BUDGET`. `seq_probe` is `&self` and the
                        // counters feed nothing but the gauge: read-only, no
                        // gate, always fed so the datum exists on every arm.
                        // `rec` is the receiver's own `received_seqs`: every
                        // seq the decoder has output is in it (the class only
                        // reads `rec` when no source copy was seen).
                        let rfa_class = (!symbol.is_repair).then(|| {
                            let (seen_src, _rec, _out) = win_dec.seq_probe(symbol.block_id);
                            let rec = received_seqs.contains(symbol.block_id);
                            crate::net::classify_recv_repair(
                                seen_src,
                                rec,
                                symbol.block_id < highest_seen_seq(seen_end),
                            )
                        });
                        #[cfg(feature = "test-seams")]
                        crate::test_seams::on_recv(symbol.block_id, symbol.is_repair);
                        let rxp_t = rxp.begin();
                        let recovered = fdiag.add_symbol(&mut **win_dec, symbol);
                        rxp.end(RxSec::Decode, rxp_t);
                        if !recovered.is_empty() {
                            recovered_any = true;
                        }
                        match rfa_class {
                            Some(c) => recv_rack_echo.record_recv_source(c),
                            None => recv_rack_echo.record_recv_repair_arrival(),
                        }
                        // `[SUCC]`, in two passes, and the order is the
                        // semantics. One `add_symbol` can emit several seqs in
                        // arbitrary order; if the batch's high-water mark were
                        // raised while some of its own seqs were still
                        // unresolved, the gauge would open a hole for a seq
                        // this very batch is closing and then close it at 0 µs
                        // — a manufactured sample at the bottom of the
                        // histogram. So: resolve the whole batch first, then
                        // advance the mark. Read-only; see `net/succ.rs`.
                        let rxp_t = rxp.begin();
                        let mut lat_release: crate::net::lat::Release = None;
                        {
                            let succ_now = crate::clock::now();
                            // `path_id` is the path this arrival landed on —
                            // the exposer at `observe_high`, the closer at
                            // `resolve`. Nothing branches on it.
                            for (seq, _) in &recovered {
                                // `[LAT]`: the record of the hole this arrival
                                // closed classes every reorder wait the
                                // arrival releases. The last resolution of the
                                // batch is the releasing one (the deliverable
                                // prefix starts at the frontier), and `None` —
                                // the ordinary in-order case — classes as no
                                // wait at all.
                                if let Some(rec) = blk.succ.resolve_at(
                                    *seq,
                                    symbol.is_repair || *seq != symbol.block_id,
                                    succ_now,
                                    path_id,
                                    batch_send_ts,
                                ) {
                                    lat_release = Some(rec);
                                    blk.late.note_hole(
                                        rec.outcome,
                                        rec.cross,
                                        rec.us,
                                        rec.hi_us,
                                    );
                                    // `d` — the `[FDIAG]` SOURCE class: a hole
                                    // closed by its own source symbol
                                    // (original or the sender's copy) is the
                                    // ARQ/late-reorder resolution whose mean
                                    // time the knee cap subtracts.
                                    if matches!(
                                        rec.outcome,
                                        crate::net::succ::HoleOutcome::Original
                                            | crate::net::succ::HoleOutcome::Retransmit
                                    ) {
                                        blk.late.note_source_resolution(rec.us);
                                    }
                                }
                            }
                            for (seq, _) in &recovered {
                                blk.succ.observe_high_at(
                                    *seq,
                                    succ_now,
                                    path_id,
                                    batch_send_ts,
                                );
                            }
                        }
                        rxp.end(RxSec::Book, rxp_t);
                        for (seq, sym_data) in recovered {
                            // A seq that came out of the decoder rather than
                            // off its own source arrival was reconstructed
                            // from coded repair — `[RFA]`'s `fill_coded`, a
                            // repair that worked. (A source arrival can
                            // cascade other seqs out of the row space; those
                            // are coded fills too, hence the seq test rather
                            // than `symbol.is_repair` alone.)
                            if symbol.is_repair || seq != symbol.block_id {
                                recv_rack_echo.record_recv_coded_fill();
                            }
                            let newly = received_seqs.insert(seq);
                            recv_above.on_insert(seq, newly);
                            seen_end = seen_end.max(seq + 1);
                            // Conversion DIAG: first copy of this seq,
                            // credited to the arrival path, with its lead
                            // over the in-order frontier (symbols).
                            if c8r.on() {
                                let frontier = reorder_buf
                                    .as_ref()
                                    .map(|r| r.next_deliver_seq())
                                    .unwrap_or(ooo_frontier);
                                c8r.note_first(path_id, seq.saturating_sub(frontier));
                            }

                            // Unordered delivery (the H = 0 corner): hand each
                            // decoded symbol to the consumer the instant it
                            // decodes, in any order. The native object API
                            // reassembles by offset and completes on
                            // total-decoded, so no in-order frontier gates
                            // delivery. Reliability is unchanged: the in-order
                            // received prefix still drives the cumulative
                            // WindowAck, so the sender keeps retaining +
                            // retransmitting every hole until acked. The
                            // completion time equals an in-order buffer deep
                            // enough to hold to completion — the frontier
                            // only costs an incremental, low-latency consumer
                            // (inner TCP), never a file.
                            if recv_window_ooo {
                                // Deliver immediately (any order). This arm
                                // is reliable (ρ = 1), so a full channel
                                // HOLDS the packets (`window_delivery`),
                                // never drops and never blocks: blocking
                                // here would deadlock the loopback's
                                // client-feeds-and-drains feedback loop, and
                                // a drop would be permanent (the ack below
                                // lets the sender discard its only copy).
                                // Held packets go out on the `reserve()`
                                // wake in the select above.
                                // Fail closed (ADR-0078): an unframable symbol
                                // is never delivered; the receiver ends.
                                let pkts = match extract_window_packets(&sym_data) {
                                    Ok(p) => p,
                                    Err(_) => {
                                        log_unframable(seq, &sym_data);
                                        break 'recv;
                                    }
                                };
                                let rxp_t = rxp.begin();
                                let offered = window_delivery.offer(&recv_tun_tx, seq, &sym_data, pkts);
                                rxp.end(RxSec::Deliv, rxp_t);
                                if offered.is_err() {
                                    error!("TUN inject channel closed");
                                    break 'recv;
                                }
                                // Advance the in-order received prefix for the
                                // cumulative WindowAck (retention pruning) —
                                // no reorder buffer: the frontier walks
                                // `received_seqs` (seq was inserted just
                                // above). Delivery happened out of order;
                                // this tells the sender what it may prune,
                                // so holes stay retained + retransmitted.
                                // The ack stops below the lowest seq still
                                // held for the consumer (a received seq is
                                // not yet a delivered one).
                                while received_seqs.contains(ooo_frontier) {
                                    ooo_frontier += 1;
                                }
                                next_expected = next_expected.max(delivered_prefix(
                                    ooo_frontier,
                                    window_delivery.lowest_held(),
                                ));
                                continue;
                            }

                            // ----- in-order delivery (default: TCP-in-
                            // tunnel and Realtime need the frontier) -----
                            // `[LAT]`'s late declaration: with a reorder buffer, a
                            // push below its frontier returns exactly that one
                            // item (a fill of a hole it gave up on) and every
                            // other returned item is in order; without one, each
                            // item is judged against `next_expected` below.
                            let mut buf_late: Option<bool> = None;
                            let deliverable = if let Some(ref mut reorder) = reorder_buf {
                                // `[RFA] late_after_aban`: this seq's copy
                                // arrived for a seq the frontier had already
                                // moved past without delivering — the EVICT
                                // seat's repair waste, a counter
                                // `tail_matrix.sh` scrapes by name.
                                //
                                // The `abandoned_seqs` test is what makes it
                                // that: a copy for a seq that was delivered is
                                // an ordinary duplicate (already `[RFA]
                                // dup_src`), and conflating the two would
                                // report waste on the reliable window, where
                                // the reorder buffer never delivers past a
                                // hole and the count is structurally zero.
                                if abandoned_seqs.remove(&seq) {
                                    recv_rack_echo.record_late_after_aban();
                                }
                                buf_late = Some(seq < reorder.next_deliver_seq());
                                let rxp_t = rxp.begin();
                                let pushed = reorder.push(seq, sym_data);
                                rxp.end(RxSec::Deliv, rxp_t);
                                pushed
                            } else {
                                // Never buffered: the delivery instant is
                                // its own stamp, so `[LAT]`'s reorder wait is
                                // exactly 0.
                                vec![(seq, sym_data, crate::clock::now())]
                            };

                            // Conversion DIAG: this arrival advanced the
                            // in-order frontier — if it had been stalled
                            // ≥ 5 ms, credit the unblock (and the stall it
                            // ended) to this path.
                            if !deliverable.is_empty() {
                                c8r.note_advance(path_id);
                            }

                            let lat_now = crate::clock::now();
                            for (dseq, ddata, dbuf) in deliverable {
                                // `[LAT]`: the reorder wait is
                                // `t_deliver - buffered_at`, which only the
                                // buffer ever held; its class is the release
                                // record above. Fed before the packet leaves,
                                // so a full TUN channel cannot lose the datum.
                                // Fail closed (ADR-0078): read before the
                                // delivery is recorded; an unframable symbol
                                // is never recorded, delivered or passed by
                                // `next_expected`.
                                let pkts = match extract_window_packets(&ddata) {
                                    Ok(p) => p,
                                    Err(_) => {
                                        log_unframable(dseq, &ddata);
                                        break 'recv;
                                    }
                                };
                                let rxp_t = rxp.begin();
                                blk.lat.note_delivery(
                                    dseq,
                                    lat_now.saturating_duration_since(dbuf).as_micros() as u64,
                                    lat_release,
                                    buf_late.unwrap_or(dseq < next_expected),
                                );
                                rxp.end(RxSec::Book, rxp_t);
                                let rxp_t = rxp.begin();
                                let offered = window_delivery.offer(&recv_tun_tx, dseq, &ddata, pkts);
                                rxp.end(RxSec::Deliv, rxp_t);
                                if offered.is_err() {
                                    error!("TUN inject channel closed");
                                    break 'recv;
                                }
                                next_expected = next_expected.max(dseq + 1);
                            }
                            // ρ = 1: never ack past a seq still held for the
                            // consumer (EVICT never holds: a no-op there). v9:
                            // a held seq 0 reads `next_expected = 0` --
                            // expressible, where v8 clamped it onto "seq 0
                            // delivered".
                            next_expected =
                                delivered_prefix(next_expected, window_delivery.lowest_held());

                            // `[SUCC]` abandonment, read off the frontier
                            // itself rather than off any give-up decision: a
                            // hole the in-order frontier has moved past was
                            // given up, whatever moved it. Under the reliable
                            // window this is structurally unreachable
                            // (`ReorderBuffer::new_reliable` never delivers
                            // past a hole) — so `aban_n = 0` there is a
                            // configuration fact, and a nonzero reading is a
                            // finding about the engine. Read-only.
                            let rxp_t = rxp.begin();
                            if let Some(ref reorder) = reorder_buf {
                                sweep_abandoned!(reorder.next_deliver_seq());
                            }
                            rxp.end(RxSec::Book, rxp_t);
                        }
                    }

                    // Conversion DIAG: the receiver-side conversion gauges, ~1/s.
                    c8r.tick();

                    // Generation-deficit feedback (paper §5.8, receiver arm):
                    // on decode progress, report each frontier generation's
                    // residual deficit immediately (the deficit shrank → tell
                    // the sender promptly so it stops over-sending). The
                    // periodic timer arm drives it otherwise — even when no
                    // data is arriving, so a sender that emitted its budget
                    // and went quiet is still re-pulled.
                    if recv_window_generation && recovered_any {
                        send_gen_deficits!(win_dec, true);
                    }

                    // Drain expired reorder buffer entries. SRTT-adaptive hold
                    // (the EVICT delivery contract): a static 20 ms
                    // hold sits below one NACK/repair round, so holes would be
                    // force-delivered just before their repair arrived and the
                    // inner TCP would retransmit them.
                    // Only while something is buffered (and can expire): with
                    // nothing pending the hold has nothing to act on, and the
                    // reliable buffer never expires. The timer arm re-derives
                    // the hold before it reads a deadline.
                    if let Some(reorder) =
                        reorder_buf.as_mut().filter(|r| r.oldest_deadline().is_some())
                    {
                        let (srtt, eps_recv) = {
                            let srtt = live_tx_views(&recv_stats).iter().map(|v| v.srtt).max();
                            // δ-honest shed: ε̂_recv for the give-up
                            // budget (only read when the law is armed).
                            let eps = if recv_shed_on {
                                live_rx_loss_max(&recv_stats, &rx_sched)
                            } else {
                                0.0
                            };
                            (srtt, eps)
                        };
                        if recv_shed_on {
                            recv_shed_budget_open = shed_recv_budget_ok(
                                recv_shed_holes,
                                reorder.next_deliver_seq(),
                                eps_recv,
                            );
                        }
                        if let Some(s) = srtt {
                            reorder.set_timeout(shed_recv_hold(
                                s,
                                recv_shed_on,
                                recv_shed_budget_open,
                            ));
                        }
                        expire_hold!('recv, reorder, recv_shed_on, {}, {});
                    }

                    // ── Proactive-frontier diagnosis (RWM_FDIAG) ──────
                    fdiag.tick(next_expected, &batch.symbols, &**win_dec, seen_end);

                    // ── `[RFA]` / `[QCLK]` / `[SUCC]`-block periodic readouts ──
                    cadence.tick(
                        &mut recv_rack_echo,
                        &recv_qclk_echo,
                        &mut blk,
                        &**win_dec,
                        next_expected,
                        seen_end,
                    );

                    // Send SACK-extended WindowAck to sender. Also send while
                    // the cumulative point is stalled on a hole but new
                    // (higher) seqs keep arriving — the dupack analog. The
                    // SACK ranges are the sender's only gap signal; without
                    // them a hole would be repaired solely by proactive FEC or
                    // the hold-expiry force-delivery.
                    let rxp_t_ack = rxp.begin();
                    let cumulative_advanced = next_expected > last_advertised_ack;
                    let gap_pending = seen_end > next_expected
                        && highest_seen_seq(seen_end) > last_gap_ack_seen;
                    let gap_report_due =
                        gap_pending && last_gap_ack_time.clock_elapsed() >= GAP_ACK_MIN_INTERVAL;
                    // `[LATE] sampler_bind`: a hole was ready to be reported
                    // and the 2 ms floor — not its lateness — is what held the
                    // report back. A threshold that always binds turns the law
                    // it gates into a constant, so it is counted.
                    blk.late_sampler_bound |= gap_pending && !gap_report_due;
                    // Ack-merge (RWM_ACK_MERGE): what the ack advertises (the
                    // cumulative point + SACK ranges) is unchanged —
                    // `advertise` is the gap-report predicate, so
                    // GAP_ACK_MIN_INTERVAL still rate-limits gap reports and
                    // the depth-16 nack/sack channels see no new pressure.
                    // What changes is only whether a datagram is sent: under
                    // the merge this ack also carries the suppressed per-batch
                    // Ack's payload, so it must go out once per data message —
                    // the per-batch Ack's cadence. Gate off ⇒
                    // `emit == advertise`.
                    let (emit_ack, advertise) = window_ack_emission(
                        cumulative_advanced,
                        gap_report_due,
                        ack_merge_recv,
                    );
                    if emit_ack {
                        if cumulative_advanced {
                            last_advertised_ack = next_expected;
                            acct_rx.store(next_expected);
                        }
                        // SACK ranges: what was received beyond the cumulative
                        // point (not what's missing). Only on an advertising
                        // ack — a merge-only ack carries the counters and the
                        // echo, never a gap report (that is what preserves the
                        // gap rate limit).
                        let sack_ranges = if advertise {
                            last_gap_ack_seen = highest_seen_seq(seen_end);
                            last_gap_ack_time = crate::clock::now();
                            // A gap-bearing ack is a hole re-advertisement:
                            // push the reliable-mode refresh timer out.
                            last_hole_nack_at = last_gap_ack_time;
                            received_sack_ranges(
                                &received_seqs,
                                next_expected,
                                highest_seen_seq(seen_end),
                            )
                        } else {
                            Vec::new()
                        };

                        let jitter = rx_sched
                            .path(path_id)
                            .map(|p| p.estimator.jitter_us() as u32)
                            .unwrap_or(0);

                        let ack_msg = ControlMessage::WindowAck {
                            next_expected,
                            // v9: on every ack, merge-only ones included.
                            received_above: recv_above.sync(&received_seqs, next_expected),
                            sack_ranges,
                            echo_send_timestamp_us: batch_send_ts,
                            jitter_us: jitter,
                            // Unordered delivery carries `received_seqs.len()`:
                            // the received seqs still held, which undercounts
                            // the total decode progress once the decode-inert
                            // prune has dropped the old ones. In-order modes
                            // carry the per-path received symbol count. A
                            // wire-format/debug-trace datum; no sender-side
                            // flow control consumes it.
                            cumulative_received: if recv_window_ooo {
                                received_seqs.len() as u64
                            } else {
                                recv_stats.path_ref(path_id)
                                    .map(|ps| ps.symbols_received.load(Ordering::Relaxed))
                                    .unwrap_or(0)
                            },
                            // Ack-merge counters: the per-batch Ack's
                            // (expected, received) pair as per-path running
                            // sums. Always populated on a data-triggered ack
                            // (one wire format per binary); the sender only
                            // consumes them under RWM_ACK_MERGE.
                            cum_expected,
                            cum_received,
                        };
                        if let Err(e) = recv_transport.send_control_datagram(&mut acks.borrow_mut(), path_id, ack_msg) {
                            debug!(?e, path_id, "failed to send WindowAck");
                        }
                        // Request arms (A)/(B) (paper §7.6): the data arm's
                        // request, on exactly the cadence the gap report it
                        // replaces runs on. `advertise` is the gap-report
                        // predicate, so `GAP_ACK_MIN_INTERVAL` still
                        // rate-limits this — the 2 ms literal stands, and
                        // `[LATE] sampler_bind` says whether it, rather than
                        // `l*`, set the time.
                        if advertise {
                            send_repair_request!(
                                win_dec,
                                path_id,
                                crate::net::FireCause::GapData
                            );
                        }
                    }

                    rxp.end(RxSec::Ack, rxp_t_ack);

                    // `[CTLD]` (see `diag::Ctld`).
                    ctld.tick(
                        &recv_stats,
                        &recv_transport,
                        reorder_buf.as_ref().map_or(0, |r| r.refused()),
                    );

                    // Periodic FEC-controller feedback (rate-limited by
                    // REPORT_INTERVAL). Gap reports ride the SACK WindowAck above.
                    let now = crate::clock::now();
                    if now.duration_since(last_nack_time) >= REPORT_INTERVAL
                        && highest_seen_seq(seen_end) > 0
                    {
                        last_nack_time = now;

                        // Controller feedback for the window decoder.
                        {
                            let win_dec = &window_decoder;
                            let fed = win_dec.repairs_fed();
                            let useful = win_dec.repairs_useful();
                            let delta_fed = fed - last_pi_repairs_fed;
                            let delta_useful = useful - last_pi_repairs_useful;
                            if delta_fed > 0 {
                                // Threading Q2: the FEC controller is the
                                // sender's (TX state); its one receiver-side
                                // input reaches it as a cold message (2 s).
                                let _ = recv_sender_cmd.try_send(SenderCmd::FecFeedback {
                                    fed: delta_fed,
                                    useful: delta_useful,
                                });
                            }
                            last_pi_repairs_fed = fed;
                            last_pi_repairs_useful = useful;
                        }

                        // (The prune of `received_seqs` and the window decoder
                        // moved to the loop's wait point — see there.)
                    }
                }

                // ADR-0005: send ACK with echo timestamp for RTT.
                //
                // Ack-merge (RWM_ACK_MERGE): this is the second control
                // datagram per data message: one per-batch Ack for every SACK
                // WindowAck. Under the merge it is suppressed entirely: its
                // payload rides the WindowAck's cumulative counters and its
                // consumers use the counter diff.
                let suppress_legacy_ack = ack_merge_recv;
                let rxp_t = rxp.begin();

                // ADR-0003: update path loss stats with actual sent/received
                record_incoming_loss(&mut rx_sched, path_id, expected, symbol_count);
                if let Some(ps) = recv_stats.path_ref(path_id) {
                    if let Some(p) = rx_sched.path(path_id) {
                        ps.xdir.publish_rx(p.estimator.rx_loss_rate(), p.estimator.jitter_us());
                    }
                }

                // ADR-0005: send ACK as datagram (best-effort, low overhead)
                if !suppress_legacy_ack {
                    // Built only when it is sent: under the merge (the
                    // default) the old code collected `received_ids` and
                    // dropped the whole message (threading R1).
                    let ack = ControlMessage::Ack {
                        block_id: batch
                            .symbols
                            .first()
                            .map(|s| s.block_id)
                            .unwrap_or(0),
                        batch_seq,
                        received_ids: batch.symbols.iter().map(|s| s.payload_id).collect(),
                        echo_send_timestamp_us: batch_send_ts,
                        expected_count: expected,
                        received_count: symbol_count,
                    };
                    match recv_transport.send_control_datagram(&mut acks.borrow_mut(), path_id, ack) {
                        Err(e) => debug!(?e, path_id, "failed to send ACK datagram"),
                        Ok(()) => debug!(path_id, batch_seq, symbol_count, "ack sent"),
                    }
                }
                rxp.end(RxSec::Ack, rxp_t);
            }
            WireMessage::Control(ctrl_msg) => {
                // Mid-stream backend switching is not supported (paper §5.10):
                // no peer running this code sends WindowSwitch, and acting on
                // one (rebuilding the decoder mid-stream) is a
                // seq-space/state hazard. Ignore it, loudly.
                if let ControlMessage::WindowSwitch { flush_seq, new_backend, .. } = &ctrl_msg {
                    warn!(
                        flush_seq,
                        ?new_backend,
                        "ignoring WindowSwitch: mid-stream FEC backend switching \
                         was removed (codec is pinned at stream setup; paper §5.10)"
                    );
                }

                // Threading Q2: the receiver's own control messages; a
                // TX-direction one (routed to the sender by the owners and
                // the fast path) is handed on, never handled here.
                handle_rx_control_message(
                    path_id,
                    ctrl_msg,
                    &RxControlCtx {
                        deficit_tx: if recv_window_generation { Some(&recv_deficit_tx) } else { None },
                        request_tx: recv_request_tx.as_ref(),
                        to_sender: &recv_sender_in,
                    },
                );
            }
        }
        rxp.end_msg(rxp_t_msg, rxp_is_data);
    }

    // ── The exit flush ────────────────────────────────────────────────────
    // Every way out of the loop lands here: the channel closing, the shutdown
    // broadcast, and the seven failure exits (`break 'recv` above: unframable
    // symbols and closed TUN-inject channels) — they all end the task at this
    // one site, and nothing runs after it. The block
    // prints once more, marked `final=1`, off a fresh `[RANK]` probe while the
    // decoder is still in scope. A task whose future is dropped instead
    // (runtime teardown) never reaches this line; `RecvDiagBlock`'s destructor
    // flushes it then, without a probe. The two share one flag, so exactly one
    // final block is ever printed.
    //
    // Threading Q1: whatever the last messages staged goes to the owners
    // first (best effort; an owner that is gone just drops it).
    {
        let mut b = std::mem::take(&mut *acks.borrow_mut());
        recv_transport.flush(&mut b).await;
    }
    let probe = Some(cadence.rank_probe(window_decoder.as_ref(), next_expected, seen_end));
    blk.flush_final(probe);
    acct_rx.exit_line(next_expected, recv_shed_holes);
}

/// The decode-inert floor (paper §5.2 "Retained state"): everything below the
/// delivered prefix minus two windows is decode-inert, since repairs only
/// reference the sender's current window, which sits at or above its ack
/// (= our delivered point). `next_expected − 1` is the last delivered seq.
pub(crate) fn decode_inert_floor(next_expected: u64, recv_win_cap: u64) -> u64 {
    next_expected.saturating_sub(1).saturating_sub(recv_win_cap * 2)
}

/// The receiver's own loss feed (feed D): one arrived batch's
/// `(expected, received)` from `PathBatchTracker`, i.e. loss on the
/// INCOMING direction of `path_id`. It feeds the RX half only
/// (`RxEstimator::record_rx_batch`, threading Q2: owned by this task); the
/// TX estimator belongs to this endpoint's sender and the outgoing
/// direction, and sees this value only as its published mirror.
pub(crate) fn record_incoming_loss(
    rx: &mut RxScheduler,
    path_id: u32,
    expected: u32,
    received: u32,
) {
    rx.path_mut(path_id).estimator.record_rx_batch(expected, received);
}

/// Threading Q2: the TX values of every live path, as the sender last
/// published them (`PathStats::xdir`). A path not yet published is absent,
/// as a path missing from the scheduler was.
fn live_tx_views(stats: &SharedStats) -> Vec<TxPublished> {
    stats
        .live_path_ids()
        .into_iter()
        .filter_map(|pid| stats.path_ref(pid).and_then(|ps| ps.xdir.tx()))
        .collect()
}

/// Threading Q2: ε̂_recv — the largest incoming-loss EWMA over the live
/// paths, read off this task's own RX half (0.0 for a path with no arrival
/// yet, the estimator's initial value).
fn live_rx_loss_max(stats: &SharedStats, rx: &RxScheduler) -> f64 {
    stats
        .live_path_ids()
        .into_iter()
        .filter_map(|pid| rx.path(pid).map(|p| p.estimator.rx_loss_rate()))
        .fold(0.0_f64, f64::max)
}

/// The inclusive form of `seen_end` (one past the highest seq seen, 0 = none).
/// Seq 0 seen and nothing seen both read 0: callers that must tell them apart
/// use `seen_end` itself.
/// The highest seq a wire symbol can put into the decoder's output: a source
/// symbol's own seq, a repair's span end. An unparsable repair reads 0 (the
/// decoder drops it).
fn wire_top_seq(symbol: &crate::fec::WireSymbol) -> u64 {
    if !symbol.is_repair {
        return symbol.block_id;
    }
    RepairHeader::parse(&symbol.data)
        .map_or(0, |h| h.anchor.saturating_add(h.width as u64).saturating_sub(1))
}

fn highest_seen_seq(seen_end: u64) -> u64 {
    seen_end.saturating_sub(1)
}
// Appended last so no existing line moves (release panic locations, sim-engine).
use crate::clock::ClockElapsed as _;

#[cfg(test)]
mod wire_top_seq_tests {
    use super::wire_top_seq;
    use crate::fec::{FecBackend, WireSymbol};

    fn sym(block_id: u64, is_repair: bool, data: &[u8]) -> WireSymbol {
        WireSymbol {
            block_id,
            payload_id: 0,
            is_repair,
            data: bytes::Bytes::copy_from_slice(data),
            backend: FecBackend::Rlc,
        }
    }

    /// A source symbol reaches its own seq; a repair that does not parse
    /// reads 0 (the decoder drops it, so nothing can be output above it).
    #[test]
    fn a_source_reaches_its_seq_and_a_short_repair_reads_zero() {
        assert_eq!(wire_top_seq(&sym(77, false, b"x")), 77);
        assert_eq!(wire_top_seq(&sym(77, true, b"short")), 0);
    }
}

#[cfg(test)]
mod seen_end_tests {
    use super::highest_seen_seq;

    /// The merged twin of the old `highest_seen_seq` counter: for every
    /// arrival order it equals the running max of seq (0 before any arrival),
    /// including the seq-0 ambiguity, while `seen_end > frontier` still tells
    /// "seq 0 seen" from "nothing seen".
    #[test]
    fn seen_end_reproduces_the_old_highest_seen_seq() {
        for order in [vec![], vec![0], vec![0, 0], vec![3, 0, 7, 5], vec![0, 1], vec![9, 2]] {
            let (mut old, mut seen_end) = (0u64, 0u64);
            for &seq in &order {
                if seq > old {
                    old = seq;
                }
                seen_end = seen_end.max(seq + 1);
                assert_eq!(highest_seen_seq(seen_end), old, "{order:?}");
            }
            assert_eq!(highest_seen_seq(seen_end), old, "{order:?}");
        }
        // Nothing seen vs seq 0 seen: same inclusive value, distinct seen_end.
        assert_eq!(highest_seen_seq(0), highest_seen_seq(1));
        assert!(1 > 0 && !(0 > 0), "seen_end > next_expected(0) separates them");
    }
}
