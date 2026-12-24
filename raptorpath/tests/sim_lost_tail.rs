//! The lost tail, deterministically: every data send from source seq k's
//! first send on is swallowed for 1.5 s (test seam `RWM_TEST_TS_DROP=dead`,
//! as in wedge-diag's `lost_tail_longer_than_window_strands_k_evicting`),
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
fn lost_tail(reliable: bool, port: u16) -> ChildRun {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let sc = Scenario {
        seed: 42,
        paths: 1,
        bytes: 6_000_000,
        hint: "realtime",
        reliable: Some(reliable),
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
        "outcome={} virt_s={:.3} wall_s={:.3} k: send={} fill={} pass={} pass_force={} shed={} shed_slot={} gap_clamped_lines={}",
        r.outcome,
        r.virt_s,
        r.wall_s,
        n("send"),
        n("fill"),
        n("pass"),
        n("pass_force"),
        n("shed"),
        n("shed_slot"),
        r.tseam("gap_clamped").len()
    )
}

/// KNOWN DEFECT, roadmap node `rec-evict-blocker-unresolved`: at ρ < 1 the
/// seat strands k. The NACK site clamps gaps to the coding window
/// before the shed check, so once k is below the window it is neither
/// resent nor shed, and the receiver never resolves it (no fill, no pass).
/// This test asserts that the stall EXISTS. FLIP WHEN FIXED: once the fix
/// lands, k must resolve here, and this test must be inverted (assert a
/// fill or a pass of k, as `control_lost_tail_recovers_at_rho_1` does).
#[test]
fn known_defect_lost_tail_strands_k_at_rho_below_1() {
    let r = lost_tail(false, 47_200);
    let s = summary(&r);
    println!("rho<1: {s}");
    // The account reads the same stall (ADR-0081): O_strand 147, inert sweeps, the oldest un-acked seq
    // unchanged. Thresholds, not exact numbers. On the default (bbr_rs plus the gate) the intake stays
    // within the store cap (O_hwm 845 (start-up ramp; see the ignored test above for the measured reading), cap_at_hwm 1024: `default_gate_keeps_intake_within_the_store_cap_at_rho_below_1`),
    // so the legacy sender's O_hwm > 4 x cap and H+E > budget readings are not asserted here.
    let a = r.acct();
    println!("rho<1 account:{}", a.0);
    assert!(a.u("clamp_evals") > 0 && a.u("clamp_excl") > 0, "the clamp site never excluded a gap:{}", a.0);
    assert!(a.u("O_strand") > 0, "D1a: no outstanding seq below the clamp bound (defect fixed? flip):{}", a.0);
    assert!(a.u("O_serv") + a.u("O_strand") > 0, "D1d: nothing outstanding at the end (defect fixed? flip):{}", a.0);
    assert!(a.u("inert_sweeps") > 0, "D1c: no inert sweep (defect fixed? flip):{}", a.0);
    assert!(a.u("oldest_unchanged_max") >= 100, "D1d: the oldest un-acked seq did change (defect fixed? flip):{}", a.0);
    // Executes: the seam fired on k and the evicting NACK site ran.
    let sends = k_lines(&r, "send");
    assert!(sends.first().is_some_and(|l| l.contains(" dropped=1 ")), "seam did not swallow k's first send: {s}");
    assert!(!r.tseam("gap_clamped").is_empty(), "the evicting NACK site never clamped a gap: {s}");
    // The defect: k is never resent, shed or resolved within 30 s virtual.
    assert_eq!(sends.len(), 1, "k was resent (the defect may be fixed: flip this test): {s}");
    for ev in ["shed", "shed_slot", "fill", "pass", "pass_force"] {
        assert!(k_lines(&r, ev).is_empty(), "k saw ev={ev} (the defect may be fixed: flip this test): {s}");
    }
}

/// Asserts O_hwm <= cap_at_hwm at rho < 1, a bound no shipped law keeps (ledger row F02): `tx_paused` is
/// reliable-only and the hand-off gate bounds the quinn backlog, not outstanding seqs. It held by chunk-size
/// luck. Measured: O_hwm = max(start-up ramp, N - F(t_k)). On main (494 B payload, N = 12147) O_hwm is the
/// start-up ramp, 845 at t ~ 0.153 s; the tail burst at k's first send is 797 = 12147 - 11350. With 10 B
/// shorter chunks (N = 12398) the tail is 1071 = 12398 - 11327 and exceeds the cap of 1024. The dead seam
/// returns before `stage`, so the gate's input reads 0 and the unpaced source takes the whole tail at once.
/// Withdrawn as sim evidence for an intake bound at rho < 1 until ADR-0084 decision 3 (T7a) ships its
/// pause-executes witness; the assertion belongs there.
#[test]
#[ignore = "F02: no source bound at rho < 1 until ADR-0084 decision 3 (T7a); the asserted cap held by chunk-size luck"]
fn default_gate_keeps_intake_within_the_store_cap_at_rho_below_1() {
    let r = lost_tail(false, 47_220);
    let a = r.acct();
    println!("rho<1 default account:{}", a.0);
    assert!(a.u("clamp_evals") > 0, "the clamp site never ran:{}", a.0);
    assert!(a.u("O_hwm") > 0, "no outstanding seq was ever counted:{}", a.0);
    assert!(a.u("O_hwm") <= a.u("cap_at_hwm"), "intake exceeded the store cap on the default (the gate's bound):{}", a.0);
}

/// Control: the same lost tail at ρ = 1 (retain until acked) recovers: k is
/// resent, filled, and the transfer completes.
#[test]
fn control_lost_tail_recovers_at_rho_1() {
    let r = lost_tail(true, 47_210);
    let s = summary(&r);
    println!("rho=1: {s}");
    let sends = k_lines(&r, "send");
    assert!(sends.first().is_some_and(|l| l.contains(" dropped=1 ")), "seam did not swallow k's first send: {s}");
    assert!(sends.len() >= 2, "k was never resent: {s}");
    assert!(!k_lines(&r, "fill").is_empty(), "k never reached the receiver: {s}");
    assert_eq!(r.outcome, "client_ok", "transfer did not complete: {s}");
}

/// KNOWN DEFECT `rec-evict-blocker-unresolved`: once fixed, the account of a
/// completed lost-tail transfer at rho < 1 is clean (O = 0, O_strand = 0,
/// no inert sweeps, H + E within the budget). Red on main.
#[test]
#[ignore = "rec-evict-blocker-unresolved: at rho < 1 the lost tail is stranded (O_strand, inert sweeps, oldest_unchanged grow)"]
fn account_is_clean_after_lost_tail_at_rho_below_1() {
    let r = lost_tail(false, 47_200);
    let a = r.acct();
    println!("rho<1 account:{}", a.0);
    assert!(a.violations().is_empty(), "account: {:?}\n{}", a.violations(), a.0);
    // No client_ok gate at rho < 1: the perf server needs every chunk and the link abandons some by design.
}

/// Control: the account at rho = 1 is clean after the same lost tail, and its
/// execution witness shows the gap clamp ran.
#[test]
fn control_account_is_clean_at_rho_1() {
    let r = lost_tail(true, 47_210);
    let a = r.acct();
    println!("rho=1 account:{}", a.0);
    assert_eq!(r.outcome, "client_ok", "transfer did not complete: {}", summary(&r));
    assert!(a.violations().is_empty(), "account: {:?}\n{}", a.violations(), a.0);
    assert!(a.u("clamp_evals") > 0, "the clamp site never ran, so O_strand = 0 proves nothing:{}", a.0);
    assert_eq!((a.u("E"), a.u("O_strand")), (0, 0), "E and O_strand are 0 at rho = 1 by construction:{}", a.0);
}
