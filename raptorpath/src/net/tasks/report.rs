//! RTCP-style periodic PathReport + keepalive, and the local send-rate feed
//! that keeps the estimator's throughput term non-sentinel.
//!
//! Threading Q2: the scheduler's TX half is owned by the window sender, so
//! this task reaches it by message. Per tick it computes, off the published
//! atomics alone, the per-path send rate (`symbols_sent` deltas) and reads
//! each path's MTU off its I/O owner's view; it then sends ONE
//! [`SenderCmd::ReportTick`] and awaits the sender's reply — the TX part
//! (`report_tick_tx`: the rate feed, the dead-path check, the MTU store, the
//! in-flight expiry, the PathReport build) runs in the sender, by `&mut`.
//! The report sends (reliable stream, 500 ms deadlines: this task must never
//! wedge) stay here. `sent_prev` / `sent_prev_t` are task-local state that
//! survives across ticks.

use std::sync::Arc;
use std::sync::atomic::Ordering;
use std::time::Duration;

use tokio::sync::mpsc;
use tracing::{debug, warn};

use super::super::{DEAD_PATH_TIMEOUT, REPORT_INTERVAL, SenderCmd, now_us};
use crate::monitor::stats::SharedStats;
use crate::scheduler::{PathId, Scheduler};
use crate::transport::{ControlMessage, QuicTransport};

/// RTCP-style periodic report + keepalive task.
pub(crate) async fn run_report(
    report_transport: Arc<QuicTransport>,
    report_sender: mpsc::Sender<SenderCmd>,
    report_stats: Arc<SharedStats>,
    report_symbol_size: u16,
    // T_end on the dialling end (its `quic_idle_timeout`): the session ends when no arrival came on any leg for
    // this long. `None` on the server, which outlives its client.
    t_end: Option<Duration>,
    mut report_shutdown_rx: tokio::sync::broadcast::Receiver<()>,
) {
    // Legs whose dead level this task last told their owners (so the live edge is told once).
    let mut told_dead: std::collections::BTreeSet<u32> = std::collections::BTreeSet::new();
    let mut late_seen: std::collections::BTreeSet<u32> = std::collections::BTreeSet::new();
    // The generation each leg's owner was last told the engine reads it live at. A swap moves the generation; the
    // owner holds the engine's `dead` back until it hears this `false` (the engine's revive has landed).
    let mut told_live_gen: std::collections::HashMap<u32, u64> = std::collections::HashMap::new();
    let mut interval = tokio::time::interval(REPORT_INTERVAL);
    // Local send-rate measurement state (per path): previous symbols_sent
    // counter and the last sample instant.
    let mut sent_prev: std::collections::HashMap<u32, u64> = std::collections::HashMap::new();
    let mut sent_prev_t = tokio::time::Instant::now();
    loop {
        tokio::select! {
            _ = interval.tick() => {}
            _ = report_shutdown_rx.recv() => break,
        }

        debug!("report tick");
        let ids = report_stats.path_ids();
        // The MTU per path: a read of the path owner's published view
        // (≤ `io_owner::VIEW_REFRESH` old), stored by the sender.
        let mtus: Vec<(u32, usize)> = ids
            .iter()
            .filter_map(|&pid| report_transport.max_datagram_size(pid).map(|m| (pid, m)))
            .collect();

        // The local throughput measurement — the achieved send rate over the
        // report interval. The peer's PathReport value is the peer's own
        // estimator.throughput(), which is circular (both sides would sit at
        // 0.0), and every throughput-gated rate term (t_sym: the
        // inner-feedback floor, the saturation cap and the burst B/T term,
        // paper §4.4) would be sentinel-disabled. The send rate is the right
        // t_sym semantics anyway: T_arq counts wire slots of the send process
        // the repairs are interleaved into.
        let mut rates: Vec<(u32, f64)> = Vec::new();
        {
            let now_t = tokio::time::Instant::now();
            let dt = now_t.duration_since(sent_prev_t).as_secs_f64();
            if dt > 0.2 {
                for &pid in &ids {
                    let sent = report_stats
                        .path(pid)
                        .map(|ps| ps.symbols_sent.load(Ordering::Relaxed))
                        .unwrap_or(0);
                    let prev = sent_prev.insert(pid, sent).unwrap_or(sent);
                    let delta = sent.saturating_sub(prev);
                    // Only feed while actually sending: an idle tunnel
                    // must not decay the operating-rate estimate to 0
                    // (t_sym would blow up and re-disable the floor).
                    // `RWM_CLOCK_GAP`: a report tick inside a stall
                    // quarantine measures the release flood — skip the
                    // sample (the next tick's Δ/dt spans the disturbance
                    // and averages it out).
                    let gap_q = crate::control::anchor::stall_witness()
                        .is_some_and(|w| w.quarantined_now());
                    if delta > 0 && !gap_q {
                        rates.push((pid, delta as f64 * report_symbol_size as f64 / dt));
                    }
                }
                sent_prev_t = now_t;
            }
        }

        let (reply, reply_rx) = tokio::sync::oneshot::channel();
        if report_sender
            .send(SenderCmd::ReportTick { rates, mtus, reply })
            .await
            .is_err()
        {
            break; // the sender is gone: the tunnel is ending
        }
        let reports = match reply_rx.await {
            Ok(r) => r,
            Err(_) => break,
        };

        // The engine's level per leg, for the owners' dialler (ADR-0085 item 6): nothing is sent before a leg dies.
        // `told_dead` records only what the owner has been handed: a message that did not fit its command channel
        // is retried next tick, so an edge is never lost. A removed path leaves the set.
        told_dead.retain(|pid| ids.contains(pid));
        // A leg that joined after the engine started (ADR-0089) is held dead by its owner until the engine's
        // `false` for it arrives: it counts as told dead, so the live edge below is sent once, whenever it joined.
        for pid in report_transport.late_legs() {
            if late_seen.insert(pid) {
                told_dead.insert(pid);
            }
        }
        told_live_gen.retain(|pid, _| ids.contains(pid));
        for &pid in &ids {
            // The generation first: a swap between the two reads then tags the level with the older one.
            let gen = report_transport.leg_generation(pid);
            let dead = report_stats.path(pid).is_some_and(|ps| !ps.active.load(Ordering::Relaxed));
            if dead {
                // The dialling end needs the level every tick (its attempts run while dead, and a dropped message
                // must cost at most one tick); the accepting end only needs the edge (swap_live vs Revive), and a
                // message per tick would wake its owner loop for nothing and move its timing.
                if (!told_dead.contains(&pid) || t_end.is_some()) && report_transport.leg_liveness(pid, true, gen) {
                    told_dead.insert(pid);
                }
            } else {
                // Live: once after a death, and once after each swap (the owner's revive-pending marker).
                let new_gen = *told_live_gen.entry(pid).or_insert(gen) != gen;
                if (told_dead.contains(&pid) || new_gen) && report_transport.leg_liveness(pid, false, gen) {
                    told_dead.remove(&pid);
                    told_live_gen.insert(pid, gen);
                }
            }
        }
        if let Some(t_end) = t_end {
            let silence = Duration::from_micros(report_stats.silence_us.load(Ordering::Relaxed));
            if silence >= t_end {
                report_transport.end_session(format!("no arrival for T_end ({} s)", t_end.as_secs()));
            }
        }

        for (pid, report) in reports {
            // Liveness must not share fate with the data flood: under
            // load the datagram queue is saturated by symbol batches and
            // report datagrams get dropped, so the peer would declare the
            // path dead after DEAD_PATH_TIMEOUT and QUIC would idle out.
            // The reliable control stream has its own flow control, so
            // reports and pings survive saturation.
            // Hard deadline on control sends: this task drives the report
            // tick (the sender's dead-path check rides it), so it must never
            // wedge (open_uni can block indefinitely once stream credit is
            // exhausted).
            match tokio::time::timeout(
                Duration::from_millis(500),
                report_transport.send_control(pid, report),
            )
            .await
            {
                Err(_) => warn!(pid, "PathReport send timed out (stream credit?)"),
                Ok(Err(e)) => warn!(pid, ?e, "failed to send PathReport on control stream"),
                Ok(Ok(())) => {}
            }
            match tokio::time::timeout(
                Duration::from_millis(500),
                report_transport.send_control(pid, ControlMessage::Ping { timestamp_us: now_us() }),
            )
            .await
            {
                Err(_) => warn!(pid, "Ping send timed out (stream credit?)"),
                Ok(Err(e)) => warn!(pid, ?e, "failed to send Ping on control stream"),
                Ok(Ok(())) => debug!(pid, "ping sent on control stream"),
            }
        }
    }
}

/// The report tick's TX part, run in the sender over its own scheduler
/// (threading Q2; through Q1 it ran here under one scheduler guard, in this
/// order): the local send-rate feed, the dead-path check (after applying
/// the receiver's latest arrival stamps), the MTU store, the in-flight
/// expiry, and the PathReport build — the TX values from the
/// sender's estimator, the incoming loss and jitter from its mirror of the
/// receiver's publication. Returns the reports to send, one per LIVE path.
pub(crate) fn report_tick_tx(
    sched: &mut Scheduler,
    stats: &SharedStats,
    rates: &[(PathId, f64)],
    mtus: &[(PathId, usize)],
) -> Vec<(PathId, ControlMessage)> {
    for &(pid, bps) in rates {
        if let Some(path) = sched.path_mut(pid) {
            path.estimator.record_throughput(bps);
        }
    }

    // Check for dead paths, on the freshest arrival evidence.
    sched.sync_rx(stats);
    // The dialler's T_end clock reads this (`run_report`).
    if let Some(s) = sched.silence() {
        stats.silence_us.store(s.as_micros() as u64, Ordering::Relaxed);
    }
    let deactivated = sched.check_dead_paths(DEAD_PATH_TIMEOUT);
    for pid in &deactivated {
        if let Some(ps) = stats.path(*pid) {
            ps.active.store(false, Ordering::Relaxed);
        }
    }

    // Store the MTU per path (read off the owner's view by the report task).
    for &(pid, mtu) in mtus {
        if let Some(path) = sched.path_mut(pid) {
            path.max_datagram_size = Some(mtu);
        }
    }

    // The in-flight expiry sweep on every path (stranded budget: a charge
    // whose ack or loss evidence never came). No other write: every
    // sequence is charged (`BatchCounter::next_charged`), so nothing reaches
    // the count past the charge log, and the former 25 % leak guard above
    // cwnd would cut an honest count with nothing to give it back (ledger
    // E15, inflight-count.md §6).
    for pid in sched.all_path_ids() {
        if let Some(path) = sched.path_mut(pid) {
            path.expire_in_flight();
        }
    }

    // Send PathReport + Ping on each LIVE path (not active_paths:
    // that filters by spare cwnd, and a saturated path still needs
    // its liveness heartbeats — see Scheduler::live_paths).
    let path_ids = sched.live_paths();
    path_ids
        .iter()
        .filter_map(|&pid| {
            let path = sched.path(pid)?;
            let ps = stats.path(pid)?;
            Some((
                pid,
                ControlMessage::PathReport {
                    path_id: pid,
                    // The receiver-observed INCOMING loss, as the field's
                    // meaning says (monitoring at the peer; never fed back).
                    loss_rate: path.estimator.rx_loss_rate(),
                    avg_rtt_us: path.estimator.rtt().as_micros() as u64,
                    throughput_bps: path.estimator.throughput(),
                    jitter_us: path.estimator.jitter_us() as u64,
                    symbols_sent: ps.symbols_sent.load(Ordering::Relaxed),
                    symbols_received: ps.symbols_received.load(Ordering::Relaxed),
                },
            ))
        })
        .collect()
}
