//! PROTOTYPE (symbol-size screen, docs/derivations/reg-symbol-size-screen.md; not for merge): one cell per call,
//! parameters from `SSZ_*` env, the child log written to `SSZ_OUT`. Driven by the screen's script.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

#[test]
fn ssz_cell() {
    let Ok(out) = std::env::var("SSZ_OUT") else { return };
    let e = |k: &str| std::env::var(k).unwrap_or_else(|_| panic!("{k}"));
    let hint: &'static str = Box::leak(e("SSZ_HINT").into_boxed_str());
    let mut env = vec![("SIM_LEG0", e("SSZ_LEG")), ("SIM_WALL_S", "1800".to_string())];
    if let Ok(m) = std::env::var("SSZ_PACE_MBIT") {
        env.push(("SIM_PACE_MBIT", m));
    }
    if let Ok(c) = std::env::var("SSZ_CPU_US") {
        env.push(("SIM_CPU_US", c));
    }
    let r = run(&Scenario {
        seed: e("SSZ_SEED").parse().unwrap(),
        paths: 1,
        bytes: e("SSZ_BYTES").parse().unwrap(),
        hint,
        reliable: Some(true),
        loss: 0.0,
        jitter_ms: 0,
        limit_s: 300,
        port: e("SSZ_PORT").parse().unwrap(),
        env,
    });
    if let Ok(t) = std::env::var("SSZ_TRACE") {
        std::fs::write(t, &r.trace).unwrap();
    }
    std::fs::write(&out, format!("[SSZ] outcome={} virt_s={:.4}\n{}", r.outcome, r.virt_s, r.log)).unwrap();
}
