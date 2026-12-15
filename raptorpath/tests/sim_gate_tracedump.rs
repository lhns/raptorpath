//! The hand-off gate's cross-tree trace dump (reg-handoff-gate §19), a tool, not a
//! gate: both tests return at once unless their variable is set, so `cargo test`
//! runs them as no-ops.
//!
//! * `GCID_OUT=<dir>` (`write_gcid`): writes every scenario's L0 net trace and log
//!   under `<dir>/<variant>/` for the variants of `write_gcid` (`GCID_ONLY=a,b`
//!   selects). Run it on two trees, e.g. main and a candidate, and compare the
//!   `.trace` files byte for byte: with the gate's variants off, an
//!   instrument-only change must leave every one identical (the 24-trace identity
//!   of reg §19: `nogate_*` and `gate_*`, `RWM_DIAG` on and off, 6 scenarios).
//!   ADR-0086: `nogate_*` pins the legacy default (`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`) and
//!   `gate_*` the gate on quinn BBR, so both stay comparable with pre-flip trees;
//!   `default_*` sets no gate or controller env and is the flipped default. Its
//!   identity proof: `default_*` here against a pre-flip tree's `nogate_*` run with
//!   `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` in the process environment (the child inherits it).
//!   The same-tree half (DIAG on against off) is the CI test `sim_gate_identity`.
//! * `GCID_SEEDS=1,2,…` (`seeds_gcid`): completion time per seed, gate alone
//!   against F1 and F2, `RWM_DIAG` off.
//!
//! Example: `GCID_OUT=/out/gcid cargo test --release -p raptorpath --features
//! sim,test-seams --test sim_gate_tracedump -- write_gcid --nocapture`.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

fn scenarios() -> Vec<(&'static str, Scenario)> {
    let s = |hint: &'static str, paths: u16, bytes: usize, loss: f64, port: u16| Scenario {
        bytes,
        hint,
        loss,
        limit_s: 40,
        ..Scenario::basic(42, paths, port)
    };
    vec![
        ("bulk_1p_1pct_8mb", s("bulk", 1, 8_000_000, 0.01, 47_700)),
        ("bulk_2p_slow_8mb", Scenario { env: vec![("SIM_SLOW_MBIT", "8".into())], ..s("bulk", 2, 8_000_000, 0.01, 47_710) }),
        ("auto_1p_1pct_6mb", s("auto", 1, 6_000_000, 0.01, 47_720)),
        ("auto_2p_paced_6mb", Scenario { env: vec![("SIM_PACE_MBIT", "20".into())], ..s("auto", 2, 6_000_000, 0.01, 47_730) }),
        ("rtrel_2p_1pct_6mb", Scenario { reliable: Some(true), ..s("realtime", 2, 6_000_000, 0.01, 47_740) }),
        ("rt_1p_1pct_2mb", Scenario { reliable: Some(false), ..s("realtime", 1, 2_000_000, 0.01, 47_750) }), // ADR-0089: rho < 1 explicit
    ]
}

#[test]
fn seeds_gcid() {
    let Ok(seeds) = std::env::var("GCID_SEEDS") else { return };
    let g = |f1: &str| vec![("RWM_HOFF_GATE", "1".to_string()), ("RWM_QUIC_CC", "bbr".to_string()), ("RWM_DIAG", "0".to_string()), ("RWM_HOFF_TIMER_WANTED", f1.to_string())];
    for (name, sc) in scenarios() {
        if !["rtrel_2p_1pct_6mb", "bulk_2p_slow_8mb", "bulk_1p_1pct_8mb", "auto_1p_1pct_6mb"].contains(&name) {
            continue;
        }
        for seed in seeds.split(',').map(|s| s.parse::<u64>().unwrap()) {
            let mut out = String::new();
            let mut f2 = g("0");
            f2.push(("RWM_HOFF_TIMER_FOLLOW", "1".to_string()));
            for (v, env) in [("gate", g("0")), ("f1", g("1")), ("f2", f2)] {
                let mut sc = Scenario { seed, ..sc.clone() };
                sc.env.extend(env);
                let r = run(&sc);
                out.push_str(&format!(" {v}={}:{:.3}", r.outcome, r.virt_s));
            }
            println!("SEEDS {name} seed={seed}{out}");
        }
    }
}

#[test]
fn write_gcid() {
    let Ok(base) = std::env::var("GCID_OUT") else { return };
    let base = std::path::PathBuf::from(base);
    let g = |d: &str, f1: &str| {
        vec![("RWM_HOFF_GATE", "1".to_string()), ("RWM_QUIC_CC", "bbr".to_string()), ("RWM_DIAG", d.to_string()), ("RWM_HOFF_TIMER_WANTED", f1.to_string())]
    };
    let legacy = |d: &str| vec![("RWM_HOFF_GATE", "0".to_string()), ("RWM_QUIC_CC", "bbr".to_string()), ("RWM_DIAG", d.to_string())];
    let variants: Vec<(&str, Vec<(&'static str, String)>)> = vec![
        ("nogate_diag", legacy("1")),
        ("nogate_off", legacy("0")),
        ("default_diag", vec![("RWM_DIAG", "1".into())]),
        ("default_off", vec![("RWM_DIAG", "0".into())]),
        ("gate_diag", g("1", "0")),
        ("gate_off", g("0", "0")),
        ("f1_diag", g("1", "1")),
        ("f1_off", g("0", "1")),
        ("f2_diag", { let mut v = g("1", "0"); v.push(("RWM_HOFF_TIMER_FOLLOW", "1".to_string())); v }),
        ("f12_diag", { let mut v = g("1", "1"); v.push(("RWM_HOFF_TIMER_FOLLOW", "1".to_string())); v }),
    ];
    let only = std::env::var("GCID_ONLY").ok();
    for (vname, venv) in &variants {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|x| x == *vname)) {
            continue;
        }
        let d = base.join(vname);
        std::fs::create_dir_all(&d).unwrap();
        for (name, sc) in scenarios() {
            let mut sc = sc.clone();
            sc.env.extend(venv.iter().cloned());
            let r = std::panic::catch_unwind(|| run(&sc));
            match r {
                Ok(r) => {
                    println!("{vname}/{name}: outcome={} virt_s={:.3} wall_s={:.1} events={}", r.outcome, r.virt_s, r.wall_s, r.trace.lines().count());
                    std::fs::write(d.join(format!("{name}.trace")), &r.trace).unwrap();
                    std::fs::write(d.join(format!("{name}.log")), &r.log).unwrap();
                }
                Err(_) => println!("{vname}/{name}: CHILD FAILED"),
            }
        }
    }
}
