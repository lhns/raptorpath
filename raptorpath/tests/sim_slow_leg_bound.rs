//! Bounding test for roadmap node `place-defect-slow-leg-horizon`.
//!
//! The reliable placement law puts most corrections on the slower leg of a
//! dual-path run; the delay there outgrows the receiver's horizon (floor =
//! next_expected - 1 - 2*recv_win_cap) and the decoder refuses the repair
//! below the floor. The defect is not fixed; this test BOUNDS it:
//!
//! 1. One path (FIFO, no slow leg): no coded symbol is refused below the
//!    floor. `pslot > 0` is the witness that proactive coded slots ran.
//! 2. Two paths, path 1 slow: coded refusals are at most the coded symbols
//!    sent on the slower leg. A fast-leg repair cannot land below the floor
//!    (FIFO), so the slow leg is the only place they can come from.
//!
//! Placement in the sim sends few corrections to the slow leg (tens, not the
//! 68 % of the c8 VM cell), so the bound is checked at a small, nonzero
//! count; it is a bound, not a measurement of the defect's size.
//!
//! Counters (test-seams only): `test_seams::on_wire` counts coded symbols per
//! path at the wire, `on_coded_below_floor` counts the decoder's repair-arm
//! refusals (source refusals are not counted). Both peers run in one process;
//! the child prints `[BOUND] below_floor_coded=<n> sent=<p0>,<p1>,...`.
//!
//! Run with `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath
//! --features sim,test-seams --test sim_slow_leg_bound -- --nocapture`.

#[path = "common/gauge.rs"]
mod gauge;
mod sim_support;
use gauge::numeric_prefix;
use sim_support::{run, ChildRun, Scenario};

#[test]
fn child() {
    sim_support::child();
}

fn max_field(log: &str, key: &str) -> u64 {
    log.split_whitespace()
        .filter_map(|t| t.strip_prefix(key))
        .filter_map(|v| numeric_prefix(v).parse::<u64>().ok())
        .max()
        .unwrap_or(0)
}

/// (coded refused below the floor, coded sent per path)
fn bound(r: &ChildRun) -> (u64, Vec<u64>) {
    let l = r.log.lines().find(|l| l.starts_with("[BOUND] ")).unwrap_or_else(|| panic!("no [BOUND] line:\n{}", r.log));
    let f = |k: &str| l.split(' ').find_map(|t| t.strip_prefix(k)).unwrap_or_else(|| panic!("no {k} in {l}"));
    (f("below_floor_coded=").parse().unwrap(), f("sent=").split(',').map(|v| v.parse().unwrap()).collect())
}

fn scenario(paths: u16, port: u16, slow: bool) -> ChildRun {
    let mut env = vec![("SIM_PACE_MBIT", "20".to_string())];
    if slow {
        env.push(("SIM_SLOW_MBIT", "1".to_string()));
        env.push(("SIM_SLOW_DELAY_MS", "50".to_string()));
    }
    run(&Scenario {
        seed: 42,
        paths,
        bytes: 40_000_000,
        hint: "auto",
        reliable: Some(true),
        loss: 0.025,
        jitter_ms: 0,
        limit_s: 40,
        port,
        env,
    })
}

#[test]
fn one_path_refuses_no_coded_symbol_below_the_floor() {
    let r = scenario(1, 47_600, false);
    let (bf, sent) = bound(&r);
    let pslot = max_field(&r.log, "pslot=");
    println!("[slow_leg_bound one path] below_floor_coded={bf} sent={sent:?} pslot={pslot} outcome={}", r.outcome);
    assert!(pslot > 0, "no proactive slot ran: the test would pass vacuously");
    assert!(sent[0] > 0, "no coded symbol was sent");
    assert_eq!(bf, 0, "{bf} coded symbols refused below the floor on one path");
}

#[test]
fn two_paths_below_floor_coded_at_most_sent_on_the_slow_leg() {
    let r = scenario(2, 47_610, true);
    let (bf, sent) = bound(&r);
    let pslot = max_field(&r.log, "pslot=");
    println!("[slow_leg_bound two paths] below_floor_coded={bf} sent={sent:?} pslot={pslot} outcome={}", r.outcome);
    assert!(pslot > 0, "no proactive slot ran");
    assert!(sent[1] > 0, "no coded symbol was sent on the slow leg (path 1)");
    assert!(bf <= sent[1], "{bf} coded refused below the floor > {} coded sent on the slow leg", sent[1]);
}
