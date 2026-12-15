//! The Copa queue target m_q = 1 + q(δ) reads the CONTRACT δ through the
//! engine's wiring (paper §8.2): `RWM_DELTA` moves it, `RWM_COPA_DELTA` (Copa's
//! own δ) does not, and a named point reads exactly what its δ as a number
//! reads. Gates resolve once per process, so each case runs in a child process
//! of this binary with its own environment.

use std::process::Command;
use std::sync::Arc;

use raptorpath::control::fec_rate::ProtocolHint;
use raptorpath::scheduler::{MockClock, Scheduler};

const CHILD: &str = "QTR_CHILD_HINT";

/// The m_q a freshly built scheduler's path reads under this process's env.
fn m_q(hint: ProtocolHint) -> f64 {
    let mut s = Scheduler::new_with_hint(Arc::new(MockClock::new()), hint);
    s.add_path(0);
    s.path(0).unwrap().copa_queue_mult()
}

/// Child: print m_q at the hint named in `CHILD`, at a fresh path and after
/// `set_protocol_hint` (the two places the engine resolves it).
#[test]
fn child_print_m_q() {
    let Ok(h) = std::env::var(CHILD) else { return };
    let hint: ProtocolHint = h.parse().expect("hint");
    let mut s = Scheduler::new_with_hint(Arc::new(MockClock::new()), ProtocolHint::Auto);
    s.add_path(0);
    s.set_protocol_hint(hint);
    println!("MQ {} {}", m_q(hint), s.path(0).unwrap().copa_queue_mult());
}

fn run(hint: &str, env: &[(&str, String)]) -> f64 {
    let mut c = Command::new(std::env::current_exe().unwrap());
    c.args(["child_print_m_q", "--exact", "--nocapture", "--test-threads=1", "--quiet"])
        .env(CHILD, hint)
        .env_remove("RWM_DELTA")
        .env_remove("RWM_COPA_DELTA");
    for (k, v) in env {
        c.env(k, v);
    }
    let out = c.output().unwrap();
    assert!(out.status.success(), "child failed: {}", String::from_utf8_lossy(&out.stderr));
    let text = String::from_utf8_lossy(&out.stdout);
    let line = text.lines().find(|l| l.starts_with("MQ ")).unwrap_or_else(|| panic!("no MQ line in {text}"));
    let v: Vec<f64> = line[3..].split(' ').map(|x| x.parse().unwrap()).collect();
    assert_eq!(v[0], v[1], "{hint} {env:?}: a fresh path and set_protocol_hint disagree");
    v[0]
}

fn near(got: f64, want: f64, what: &str) {
    assert!((got - want).abs() < 1e-12, "{what}: m_q {got}, want {want}");
}

#[test]
fn m_q_reads_the_contract_delta() {
    let delta = |d: f64| vec![("RWM_DELTA", d.to_string())];
    // The named points, no override.
    near(run("bulk", &[]), 1.10, "named Bulk");
    near(run("auto", &[]), 1.0 + 1.0 / 15.0, "named Auto");
    near(run("realtime", &[]), 1.05, "named Realtime");
    // RWM_DELTA moves it: an Auto carrier at δ = 50 reads named Realtime's value, at 0.005 named Bulk's.
    near(run("auto", &delta(50.0)), 1.05, "Auto carrier at RWM_DELTA=50");
    near(run("auto", &delta(0.005)), 1.10, "Auto carrier at RWM_DELTA=0.005");
    // RWM_COPA_DELTA moves only Copa's own δ, never the queue target.
    near(run("auto", &[("RWM_COPA_DELTA", "50".into())]), 1.0 + 1.0 / 15.0, "RWM_COPA_DELTA=50 alone");
    // ±2 % through the wiring at every named point: no step.
    for (p, want) in [(50.0, 1.05), (0.5, 1.0 + 1.0 / 15.0), (0.005, 1.10)] {
        near(run("auto", &delta(p)), want, "Auto carrier at a named δ");
        for f in [0.98, 1.02] {
            let m = run("auto", &delta(f * p));
            assert!((m - want).abs() <= 2.5e-4, "m_q steps at RWM_DELTA={}: {m} vs {want}", f * p);
        }
    }
}
