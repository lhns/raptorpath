//! Did C1's Realtime in-order delay rise (33 → 59 ms, `realtime-goodput-098.md` §6.1) come from the batching or
//! from the repair it removed? (`full-term-research.md` §9.) Realtime hint, δ = 50, saturated c2, ρ = 1; the turn,
//! the spare latch and the repair rate set apart by research seams (test-seams only):
//! `RWM_TEST_TURN` (the turn quantum), `RWM_TEST_NO_BRAKE=1` (the latch never cuts), `RWM_TEST_R_CAP` (a cap on
//! the per-symbol repair rate). A measurement, a no-op unless `FX_SIM=1`; dumps and `RT098` lines as sim_rt098.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

const C2: &str = "100,5,3,0.0253,1500000,2";

fn cells() -> Vec<(&'static str, Vec<(&'static str, &'static str)>)> {
    vec![
        // The knee sweep (full-term-research.md §12): the cap and the feed come from the caller's env
        // (`RWM_TEST_R_CAP`, `RWM_PERF_RATE_MBIT`); `kn_rt` the Realtime hint, `kn_a1` the Auto hint with
        // one-symbol turns (`RWM_EMIT_BATCH=0`), so the latch rarely binds on either.
        ("kn_rt", vec![]),
        ("kn_a1", vec![("RWM_EMIT_BATCH", "0"), ("FX_HINT", "auto")]),
        ("t1", vec![]),
        ("t1_cap", vec![("RWM_TEST_R_CAP", "0.01")]),
        ("t1_nb", vec![("RWM_TEST_NO_BRAKE", "1")]),
        ("t64", vec![("RWM_TEST_TURN", "64")]),
        ("t64_nb", vec![("RWM_TEST_TURN", "64"), ("RWM_TEST_NO_BRAKE", "1")]),
        ("t64_cap", vec![("RWM_TEST_TURN", "64"), ("RWM_TEST_NO_BRAKE", "1"), ("RWM_TEST_R_CAP", "0.01")]),
    ]
}

#[test]
fn fixa_check() {
    if std::env::var_os("FX_SIM").is_none() {
        return;
    }
    let only = std::env::var("FX_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("FX_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("FX_DUMP").expect("FX_DUMP=<dir>");
    let base: u16 = std::env::var("FX_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(39_000);
    for (i, (name, extra)) in cells().into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        for &seed in &seeds {
            let mut env: Vec<(&'static str, String)> = vec![("SIM_LEG0", C2.into()), ("SIM_WALL_S", "3000".into())];
            env.extend(extra.iter().map(|(k, v)| (*k, v.to_string())));
            let sc = Scenario {
                seed,
                paths: 1,
                bytes: 40_000_000,
                hint: if extra.iter().any(|(k, v)| *k == "FX_HINT" && *v == "auto") { "auto" } else { "realtime" },
                reliable: Some(true),
                loss: 0.0,
                jitter_ms: 0,
                limit_s: 180,
                port: base + 10 * i as u16,
                env,
            };
            match std::panic::catch_unwind(|| run(&sc)) {
                Ok(r) => {
                    let _ = std::fs::write(std::path::Path::new(&dump).join(format!("{name}-{seed}.log")), &r.log);
                    println!("RT098 {name} seed={seed} {} virt={:.3}s wall={:.1}s", r.outcome, r.virt_s, r.wall_s);
                }
                Err(_) => println!("RT098 {name} seed={seed} CHILD FAILED"),
            }
        }
    }
}
