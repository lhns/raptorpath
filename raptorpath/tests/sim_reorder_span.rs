//! The reorder buffer's held-span bound costs a retransmit, never a stall.
//! A symbol reaching `max_span` or more above the in-order frontier is not fed
//! to the decoder (so it is neither recorded nor acked) and the sender's loss
//! recovery re-sends it once the frontier has advanced. With the bound shrunk
//! to 256 symbols (`RWM_TEST_TS_REORDER_SPAN`) the reliable window completes
//! and the `[CTLD]` line's `reorder_refused=` token reads above 0. Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_reorder_span`.

mod sim_support;
use sim_support::{run, Scenario};

#[path = "common/gauge.rs"]
mod gauge;

#[test]
fn child() {
    sim_support::child();
}

#[test]
fn a_refused_symbol_is_resent_and_the_reliable_transfer_completes() {
    let r = run(&Scenario {
        seed: 42,
        paths: 2,
        bytes: 1_000_000,
        hint: "realtime",
        reliable: Some(true),
        loss: 0.01,
        jitter_ms: 4,
        limit_s: 60,
        port: 47_900,
        env: vec![
            ("RWM_DIAG", "1".into()),
            ("RWM_TEST_TS_REORDER_SPAN", "256".into()),
            ("SIM_WALL_S", "60".into()),
        ],
    });
    let tail: Vec<&str> = r
        .log
        .lines()
        .filter(|l| l.starts_with("[CTLD]") || l.starts_with("[WEDGE]") || l.starts_with("[ACCT"))
        .collect();
    let n = tail.len().saturating_sub(12);
    assert_eq!(
        r.outcome,
        "client_ok",
        "a refused symbol stalled the reliable transfer:
{}",
        tail[n..].join("
")
    );
    let refused = r
        .log
        .lines()
        .filter(|l| l.starts_with("[CTLD]"))
        .map(|l| gauge::u64_field(l, "reorder_refused="))
        .max()
        .expect("no [CTLD] line carries reorder_refused=");
    assert!(refused > 0, "the shrunk bound was never reached: the test holds nothing");
}
