//! A client whose server dies (SIGKILL: no CONNECTION_CLOSE, a silent peer)
//! must fail fast: once no leg has had an arrival for T_end (the client's
//! `quic_idle_timeout`, `QUIC_IDLE_TIMEOUT` by default; ADR-0085 item 8) the
//! engine ends with "peer lost" and the perf client exits non-zero, instead of
//! running to the 300 s run timeout.
//!
//! The bound, from the kill (the last arrival is at or before it):
//!
//!   T_end + T_rep + T_exit
//!
//! - T_end + T_rep: the T_end check runs on the report tick (`REPORT_INTERVAL`),
//!   so it fires within one tick after T_end of silence. The test kills right
//!   after the warm-up, close to a tick, so the full tick is spent in practice.
//! - Rejoin does keep dialling the gone peer: the legs die at H (6 s + one
//!   tick) and the client starts an attempt every T_a (2 s) until T_end. Neither
//!   enters the bound: T_end counts silence on every leg, not the death
//!   verdicts, and an attempt never answered is not an arrival.
//! - The end's flush adds nothing: every leg has been dead since H, so no
//!   owner waits for its close to drain (quinn's idle timeout, also 30 s, may
//!   or may not have closed the generation first; either way there is no
//!   reader). Before that fix the flush waited on the attempts' closing periods
//!   (3·PTO₀ ≈ 3 s, longer than T_a, so one is always closing) and hit its 3 s
//!   cap: 35.0 s.
//! - T_exit: process teardown and this loop's 50 ms poll. Kept well under the
//!   3 s flush cap, so a flush that waits on a dead peer fails here again.

#[path = "common/loopback.rs"]
mod loopback;

use loopback::{free_addrs, perf_args, spawn_perf_client, spawn_perf_server};
use raptorpath::net::REPORT_INTERVAL;
use raptorpath::transport::QUIC_IDLE_TIMEOUT;
use std::net::SocketAddr;
use std::time::{Duration, Instant};

/// The client's teardown after the session's end, and this test's poll period.
const T_EXIT: Duration = Duration::from_millis(500);

fn kill_server_mid_transfer(addrs: &[SocketAddr]) {
    // The red run (no fail-fast) ends at the DNF timeout: keep it bounded.
    let run_timeout = (3 * QUIC_IDLE_TIMEOUT).as_secs().to_string();
    let mut srv = spawn_perf_server(addrs, &[], &["--protocol-hint", "bulk", "--window-reliable"]);
    // Large enough that the transfer is still under way when the server dies.
    let args = perf_args("bulk", "2000000000", "1");
    let mut cli = spawn_perf_client(addrs, &[("RWM_PERF_TIMEOUT_S", &run_timeout)], &args);
    if !cli.log.wait_line_after(0, "warmup", Duration::from_secs(60)) {
        panic!("client never finished its warm-up; it said:\n{}", cli.finish());
    }
    srv.kill();
    let killed = Instant::now();

    // Bound: T_end, one report tick, and the teardown (module doc).
    let bound = QUIC_IDLE_TIMEOUT + REPORT_INTERVAL + T_EXIT;
    let mut status = None;
    while killed.elapsed() < 3 * QUIC_IDLE_TIMEOUT {
        if let Some(s) = cli.exited() {
            status = Some(s);
            break;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    let took = killed.elapsed();
    let log = cli.finish();
    eprintln!("[DEADPEER] paths={} took_ms={} bound_ms={}", addrs.len(), took.as_millis(), bound.as_millis());
    let status = status.unwrap_or_else(|| {
        panic!("client still running {took:?} after its server was killed (bound {bound:?}):\n{log}")
    });
    assert!(took <= bound, "client took {took:?} to exit, bound {bound:?} (status {status:?}):\n{log}");
    assert!(!status.success(), "client must exit non-zero on a dead peer ({status:?}):\n{log}");
    assert!(log.contains("peer lost"), "the peer-lost route must have executed:\n{log}");
}

#[test]
fn single_path_client_fails_fast_when_server_is_killed() {
    kill_server_mid_transfer(&free_addrs(1));
}

#[test]
fn two_path_client_fails_fast_when_server_is_killed() {
    kill_server_mid_transfer(&free_addrs(2));
}
