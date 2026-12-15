//! rel-start-with-missing-path on the shipped binary (ADR-0089): a client whose second leg is down at start (a UDP
//! relay drops everything until t = 20 s) starts on leg 0, reaches the end of its transfer, and takes leg 1 in when
//! it comes up; with leg 1 never up it completes on leg 0 alone. Red on main: the client ends after quinn's idle
//! timeout with `Error: timed out` and never brings the session up.

#[path = "common/loopback.rs"]
mod loopback;

use loopback::{free_addrs, perf_args, spawn_gated_relay, spawn_perf_client, spawn_perf_server};
use std::time::{Duration, Instant};

/// The offered load, Mbit/s: with it, 30 MB take about 30 s, so the transfer outlives the 20 s outage.
const RATE: &str = "8";

/// T_a + T_hs with the loopback's slack, ms (ADR-0089's start bound; T_hs is a few ms here).
const START_BOUND_MS: u64 = 2_000 + 1_000;

fn field(line: &str, key: &str) -> Option<String> {
    line.split(' ').find_map(|t| t.strip_prefix(key)).map(str::to_string)
}

/// `[START]` lines of the client's log (`side=c`), in print order.
fn start_lines(log: &str) -> Vec<String> {
    log.lines().filter(|l| l.starts_with("[START] ") && l.contains("side=c")).map(str::to_string).collect()
}

fn run_client(log_wait: Duration, peers: &[std::net::SocketAddr], bytes: &str) -> (bool, String) {
    let mut cli = spawn_perf_client(peers, &[("RWM_PERF_RATE_MBIT", RATE)], &perf_args("bulk", bytes, "1"));
    let t0 = Instant::now();
    let status = loop {
        if let Some(st) = cli.exited() {
            break Some(st);
        }
        if t0.elapsed() > log_wait {
            break None;
        }
        std::thread::sleep(Duration::from_millis(100));
    };
    let ok = status.is_some_and(|s| s.success());
    (ok, cli.finish())
}

#[test]
fn leg_1_down_for_20_s_the_client_starts_on_leg_0_and_takes_leg_1_in_when_it_comes_up() {
    let addrs = free_addrs(2);
    let srv = spawn_perf_server(&addrs, &[], &["--protocol-hint", "bulk", "--window-reliable"]);
    let relay = spawn_gated_relay(addrs[1], Duration::from_secs(20));
    let (ok, log) = run_client(Duration::from_secs(150), &[addrs[0], relay.addr], "30000000");
    assert!(ok, "the client did not exit 0:\n{log}\nserver:\n{}", srv.log.text());
    let starts = start_lines(&log);
    let go = starts.iter().find(|l| l.contains(" joined=")).unwrap_or_else(|| panic!("no [START] line:\n{log}"));
    assert!(go.contains("unjoined=1"), "leg 1 was not unjoined at start: {go}");
    let t_ms: u64 = field(go, "t_ms=").and_then(|v| v.parse().ok()).expect("t_ms");
    assert!(t_ms <= START_BOUND_MS, "the start took {t_ms} ms, bound {START_BOUND_MS} ms: {go}");
    let join = starts.iter().find(|l| l.contains("join ") && l.contains("leg=1")).unwrap_or_else(|| panic!("leg 1 never joined:\n{log}"));
    let joined_at: u64 = field(join, "t_ms=").and_then(|v| v.parse().ok()).expect("t_ms");
    assert!((18_500..=20_000 + START_BOUND_MS).contains(&joined_at), "leg 1 joined at {joined_at} ms: {join}");
    let attempts: u64 = field(join, "attempts=").and_then(|v| v.parse().ok()).expect("attempts");
    assert!(attempts >= 9, "leg 1 made {attempts} attempts in the 20 s outage: {join}");
    let n = relay.after_open.load(std::sync::atomic::Ordering::Relaxed);
    assert!(n > 100, "leg 1 carried {n} datagrams after the join");
    // The server's own start reads the same facts, and it never superseded its own client.
    let slog = srv.log.text();
    assert!(slog.lines().any(|l| l.starts_with("[START] ") && l.contains("side=s") && l.contains("unjoined=1")), "server start:\n{slog}");
    assert!(!slog.contains("session superseded by a new client"), "the server superseded its own client:\n{slog}");
}

#[test]
fn leg_1_never_up_the_client_completes_on_leg_0_alone() {
    let addrs = free_addrs(2);
    let srv = spawn_perf_server(&addrs, &[], &["--protocol-hint", "bulk", "--window-reliable"]);
    let relay = spawn_gated_relay(addrs[1], Duration::from_secs(100_000));
    let (ok, log) = run_client(Duration::from_secs(90), &[addrs[0], relay.addr], "4000000");
    assert!(ok, "the client did not exit 0:\n{log}\nserver:\n{}", srv.log.text());
    let starts = start_lines(&log);
    assert!(starts.iter().any(|l| l.contains(" joined=0") && l.contains("unjoined=1")), "start lines: {starts:?}\n{log}");
    assert!(!starts.iter().any(|l| l.contains("join ") && l.contains("leg=1")), "leg 1 joined through a closed relay: {starts:?}");
    assert_eq!(relay.after_open.load(std::sync::atomic::Ordering::Relaxed), 0);
}
