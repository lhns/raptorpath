//! The lost tail, deterministically: every data send from source seq k's
//! first send on is swallowed for 1.5 s (test seam `RWM_TEST_TS_DROP=dead`,
//! as in wedge-diag),
//! Realtime hint, 2.5 % client-to-server loss. Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_lost_tail`.

mod sim_support;
use sim_support::{run, ChildRun, Scenario};

const K: u64 = 11_800;

/// One child at a time per port (the scratch dir is named by port).
static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[test]
fn child() {
    sim_support::child();
}

/// One lost-tail cell on the default machine (bbr_rs plus the hand-off gate).
fn lost_tail(port: u16) -> ChildRun {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let sc = Scenario {
        seed: 42,
        paths: 1,
        bytes: 6_000_000,
        hint: "realtime",
        loss: 0.025,
        jitter_ms: 4,
        limit_s: 30,
        port,
        env: vec![
            ("RWM_TEST_TS_SEQ", K.to_string()),
            ("RWM_TEST_TS_DROP", "dead".into()),
            ("RWM_TEST_TS_DEAD_MS", "1500".into()),
        ],
    };
    run(&sc)
}

fn k_lines<'a>(r: &'a ChildRun, ev: &str) -> Vec<&'a str> {
    let seq = format!(" seq={K} ");
    r.tseam(ev).into_iter().filter(|l| l.contains(&seq)).collect()
}

fn summary(r: &ChildRun) -> String {
    let n = |ev: &str| k_lines(r, ev).len();
    format!(
        "outcome={} virt_s={:.3} wall_s={:.3} k: send={} fill={}",
        r.outcome,
        r.virt_s,
        r.wall_s,
        n("send"),
        n("fill"),
    )
}

/// Control: the same lost tail at ρ = 1 (retain until acked) recovers: k is
/// resent, filled, and the transfer completes.
#[test]
fn control_lost_tail_recovers_at_rho_1() {
    let r = lost_tail(47_210);
    let s = summary(&r);
    println!("rho=1: {s}");
    let sends = k_lines(&r, "send");
    assert!(sends.first().is_some_and(|l| l.contains(" dropped=1 ")), "seam did not swallow k's first send: {s}");
    assert!(sends.len() >= 2, "k was never resent: {s}");
    assert!(!k_lines(&r, "fill").is_empty(), "k never reached the receiver: {s}");
    assert_eq!(r.outcome, "client_ok", "transfer did not complete: {s}");
}

/// Control: the account at rho = 1 is clean after the same lost tail, and its
/// execution witness shows the NACK gap site ran.
#[test]
fn control_account_is_clean_at_rho_1() {
    let r = lost_tail(47_210);
    let a = r.acct();
    println!("rho=1 account:{}", a.0);
    assert_eq!(r.outcome, "client_ok", "transfer did not complete: {}", summary(&r));
    assert!(a.violations().is_empty(), "account: {:?}\n{}", a.violations(), a.0);
    assert!(a.u("clamp_evals") > 0, "the NACK gap site never ran, so O_strand = 0 proves nothing:{}", a.0);
    assert_eq!((a.u("E"), a.u("O_strand")), (0, 0), "E and O_strand are 0 at rho = 1 by construction:{}", a.0);
}
