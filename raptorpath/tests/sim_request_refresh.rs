//! Request arm (A) timer cadence (paper §7.6): one hole held open for T must
//! cost at most T / refresh + 2 timer-driven requests. The deadline term
//! `earliest A_hat + l*` used to stay in the past once reached, so the timer
//! arm fired back to back (a busy loop). Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_request_refresh`.

mod sim_support;
use sim_support::{run, Scenario};

#[path = "common/gauge.rs"]
mod gauge;

/// Virtual seconds the hole is held open (the client's limit).
const T_S: u64 = 4;
const K: u64 = 2_000;

#[test]
fn child() {
    sim_support::child();
}

#[test]
fn a_hole_held_open_costs_at_most_one_timer_request_per_refresh() {
    let r = run(&Scenario {
        seed: 42,
        paths: 1,
        bytes: 6_000_000,
        hint: "auto",
        reliable: Some(true),
        loss: 0.0,
        jitter_ms: 0,
        limit_s: T_S,
        port: 47_300,
        env: vec![
            ("RWM_RECV_REQUEST_LAW", "1".into()),
            ("RWM_TEST_TS_SEQ", K.to_string()),
            // Every wire send of k (first send and every resend) is swallowed.
            ("RWM_TEST_TS_DROP", "all".into()),
            ("SIM_WALL_S", "30".into()),
        ],
    });
    let k_ev = |ev: &str| r.tseam(ev).into_iter().filter(|l| l.contains(&format!(" seq={K} "))).count();
    println!(
        "k: send={} fill={} pass={} outcome={} | {}",
        k_ev("send"),
        k_ev("fill"),
        k_ev("pass"),
        r.outcome,
        r.log.lines().filter(|l| l.starts_with("[SUCC]")).last().unwrap_or("-")
    );
    for tag in ["[WEDGE]", "[RANK]", "[LATE]", "[ACCT-RX]"] {
        println!("{}", r.log.lines().filter(|l| l.starts_with(tag)).last().unwrap_or("-"));
    }
    println!("{}", r.log.lines().filter(|l| l.starts_with("[DIAG]")).last().unwrap_or("-"));
    // Executes: arm on, and the request path ran.
    let req = gauge::require(&r.log, "[REQ] ", "no [REQ] line");
    println!("{req}\n{}", r.log.lines().filter(|l| l.starts_with("[FCAUSE]")).collect::<Vec<_>>().join("\n"));
    assert_eq!(gauge::field(req, "on="), "1", "{req}");
    assert!(gauge::u64_field(req, "sent=") > 0, "no request was built: {req}");
    let refresh_min_ms = raptorpath::net::HOLE_NACK_REFRESH_MIN.as_millis() as u64;
    let bound = T_S * 1000 / refresh_min_ms + 2;
    let refreshes = r
        .log
        .lines()
        .filter(|l| l.starts_with("[FCAUSE] "))
        .map(|l| gauge::u64_field(l, "gap_refresh="))
        .max()
        .expect("no [FCAUSE] line");
    assert!(
        refreshes <= bound,
        "timer-driven requests {refreshes} > T/refresh + 2 = {bound} (busy loop)"
    );
}
