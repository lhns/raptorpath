//! Request arm (A) timer cadence (paper §7.6): holding one hole open for a
//! further `dT` costs at most `dT / refresh + 2` requests, and at least one per
//! `HOLE_NACK_REFRESH_MAX`. The deadline term `earliest A_hat + l*` used to
//! stay in the past once reached, so the timer arm fired back to back (the
//! virtual clock stopped advancing: a busy loop). Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_request_refresh`.

mod sim_support;
use sim_support::{run, Scenario};

#[path = "common/gauge.rs"]
mod gauge;

const K: u64 = 2_000;

#[test]
fn child() {
    sim_support::child();
}

/// The data receiver's `[REQ] sent=` after `limit_s` virtual seconds with
/// seq `K` swallowed on every send (the hole stays open to the limit). The
/// sim is deterministic, so a longer limit replays the shorter run and adds
/// only the extra hold time.
fn requests_sent(limit_s: u64, port: u16) -> u64 {
    let r = run(&Scenario {
        seed: 42,
        paths: 1,
        bytes: 6_000_000,
        hint: "auto",
        reliable: Some(true),
        loss: 0.0,
        jitter_ms: 0,
        limit_s,
        port,
        env: vec![
            ("RWM_RECV_REQUEST_LAW", "1".into()),
            ("RWM_TEST_TS_SEQ", K.to_string()),
            ("RWM_TEST_TS_DROP", "all".into()),
            ("SIM_WALL_S", "30".into()),
        ],
    });
    assert_eq!(r.outcome, "virtual_limit", "the hole was resolved: the test holds nothing open");
    // Both peers run a receiver and print `[REQ]`; the data receiver is the
    // one that built requests.
    r.log
        .lines()
        .filter(|l| l.starts_with("[REQ] "))
        .map(|l| {
            assert_eq!(gauge::field(l, "on="), "1", "{l}");
            gauge::u64_field(l, "sent=")
        })
        .max()
        .expect("no [REQ] line")
}

#[test]
fn a_hole_held_open_costs_at_most_one_timer_request_per_refresh() {
    let (t1, t2) = (4u64, 8u64);
    let (s1, s2) = (requests_sent(t1, 47_300), requests_sent(t2, 47_310));
    let extra = s2 - s1;
    let d_ms = (t2 - t1) * 1000;
    let min = raptorpath::net::HOLE_NACK_REFRESH_MIN.as_millis() as u64;
    let max = raptorpath::net::HOLE_NACK_REFRESH_MAX.as_millis() as u64;
    println!("[REQ] sent: {s1} at {t1} s, {s2} at {t2} s; extra {extra} for {d_ms} ms");
    // Executes: the timer arm keeps asking while the hole is open.
    assert!(extra + 2 >= d_ms / max, "the timer arm went quiet: {extra} requests in {d_ms} ms");
    assert!(extra <= d_ms / min + 2, "{extra} requests in {d_ms} ms > dT/refresh + 2 (busy loop)");
}
