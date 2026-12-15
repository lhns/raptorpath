//! rel-server-reaccept on the shipped binary (ADR-0088): one `perf --server` process serves client after client
//! over two paths, whether the previous client ended normally or was killed, and still stops on SIGTERM when a
//! restart leaves it waiting in its accept with no client (after a restart tokio's process-wide signal handler
//! is installed, so a stop signal must be awaited there or it is swallowed).

#[path = "common/loopback.rs"]
mod loopback;

use loopback::{free_addrs, perf_args, perf_client_output, spawn_perf_client, spawn_perf_server};
use std::time::Duration;

const SUPERSEDED: &str = "session superseded by a new client";

#[test]
fn one_server_process_serves_restarted_clients_and_stops_on_sigterm() {
    let addrs = free_addrs(2);
    let srv = spawn_perf_server(&addrs, &[], &["--protocol-hint", "bulk", "--window-reliable"]);
    let small = perf_args("bulk", "200000", "1");
    let served = |what: &str| {
        let o = perf_client_output(&addrs, &[], &small);
        assert!(
            o.status.success(),
            "{what}: the client was not served:\n{}\n{}\nserver:\n{}",
            String::from_utf8_lossy(&o.stdout),
            String::from_utf8_lossy(&o.stderr),
            srv.log.text()
        );
    };
    served("first client");
    // 1. The previous client ended normally (SESSION_END read): the next one replaces the ended session.
    served("after a normal end");
    // 2. The previous client is killed mid-transfer (SIGKILL: no close at all): the next one replaces it.
    let big = perf_args("bulk", "2000000000", "1");
    let mut cli = spawn_perf_client(&addrs, &[], &big);
    assert!(cli.log.wait_line_after(0, "warmup", Duration::from_secs(60)), "no warm-up:\n{}", cli.finish());
    let _ = cli.child.0.kill();
    let _ = cli.child.0.wait();
    served("after a killed client");
    let restarts = srv.log.text().matches(SUPERSEDED).count();
    assert!(restarts >= 2, "the server restarted {restarts} times:\n{}", srv.log.text());
    // The TUN device is the process's: created once, however many engines served on it (ADR-0088).
    let created = srv.log.text().matches("memory TUN device created").count();
    assert_eq!(created, 1, "the device was created {created} times across {} sessions:\n{}", restarts + 1, srv.log.text());
    // 3. A newcomer supersedes the session and dies before it dials again: the restarted server waits in its
    //    accept with no client, and a stop signal still ends it.
    let mark = srv.log.len();
    let mut ghost = spawn_perf_client(&addrs, &[], &small);
    assert!(srv.log.wait_line_after(mark, SUPERSEDED, Duration::from_secs(30)), "no supersede:\n{}", srv.log.text());
    let _ = ghost.child.0.kill();
    let _ = ghost.child.0.wait();
    srv.stop_with("TERM", "[CTLD]");
}

/// A client that reached leg 0 of a two-path server and then died (it could not reach leg 1) is replaced by a
/// client that proves the key on leg 0: the supersede lands while the server's leg 1 still waits in its first
/// accept. The old engine must release leg 1's port, or the fresh engine cannot bind it and the server exits
/// (os error 98/10048). Red before: the leg-1 owner awaited its accept inline and outlived its engine.
#[test]
fn a_supersede_during_the_accept_phase_is_served() {
    let addrs = free_addrs(2);
    let dead = free_addrs(1);
    let srv = spawn_perf_server(&addrs, &[], &["--protocol-hint", "bulk", "--window-reliable"]);
    let small = perf_args("bulk", "200000", "1");
    // Client A: leg 0 is real, leg 1 is a port nobody serves.
    let mut a = spawn_perf_client(&[addrs[0], dead[0]], &[], &small);
    assert!(
        srv.log.wait_line_after(0, "accepted with handshake", Duration::from_secs(30)),
        "the server never accepted leg 0:\n{}",
        srv.log.text()
    );
    std::thread::sleep(Duration::from_secs(1));
    let _ = a.child.0.kill();
    let _ = a.child.0.wait();
    // Client B: both legs.
    let o = perf_client_output(&addrs, &[], &small);
    assert!(
        o.status.success(),
        "client B was not served:\n{}\n{}\nserver:\n{}",
        String::from_utf8_lossy(&o.stdout),
        String::from_utf8_lossy(&o.stderr),
        srv.log.text()
    );
    let log = srv.log.text();
    assert!(log.matches(SUPERSEDED).count() >= 1, "no supersede:\n{log}");
    assert!(!log.contains("in use") && !log.contains("Address already"), "a rebind failed:\n{log}");
    srv.stop_with("TERM", "[CTLD]");
}
