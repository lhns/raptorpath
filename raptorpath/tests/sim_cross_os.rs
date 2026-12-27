//! Cross-OS determinism (ADR-0082, `docs/derivations/sim-engine.md` "What a
//! seed fixes"): this test writes the socket trace and filtered engine log
//! of a fixed scenario set to `SIM_XOS_OUT`; CI runs it on Linux and Windows
//! and diffs the two directories (`ci.yml` job `sim-cross-os`). Without
//! `SIM_XOS_OUT` it only checks that every scenario runs. Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_cross_os`.
//!
//! The scenarios cover 1 and 2 paths at the Auto hint with loss (rho = 1, the
//! only retention). The Realtime rho < 1 and shed scenarios, where a reordered
//! `select!` first showed (a 24-byte DATAGRAM frame coalesced into a different
//! packet), went with the rho < 1 seat (ADR-0098).

mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

fn scenarios() -> Vec<(&'static str, Scenario)> {
    vec![
        ("auto_1path", Scenario::basic(5, 1, 47_500)),
        ("auto_2path", Scenario::basic(5, 2, 47_510)),
    ]
}

#[test]
fn write_traces() {
    let out = std::env::var_os("SIM_XOS_OUT").map(std::path::PathBuf::from);
    if let Some(d) = &out {
        std::fs::create_dir_all(d).unwrap();
    }
    for (name, sc) in scenarios() {
        let r = run(&sc);
        assert!(!r.trace.is_empty(), "{name}: empty trace");
        println!("{name}: outcome={} virt_s={:.3} events={}", r.outcome, r.virt_s, r.trace.lines().count());
        if let Some(d) = &out {
            std::fs::write(d.join(format!("{name}.trace")), &r.trace).unwrap();
            std::fs::write(d.join(format!("{name}.log")), &r.log).unwrap();
        }
    }
}
