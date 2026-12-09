//! The priced repair rate screen (`docs/derivations/full-term-research.md` §20): arms M (the shipped
//! brake) and P (`RWM_TEST_PRICED=1`: `r_eff = min(r_law, r_U)`, paper §4.4 research block).
//!
//! Cells: c2 saturated (100 Mbit/s, 5 +- 3 ms, GE 2.53 %), rho = 1, N = 1, 200 MB (PR_MB), at mean loss run 2 and 8
//! (`b2`, `b8`), hints Realtime (`rt`), Auto at the shipped turn (`au`), Auto at delta = 5 (`d5`), Bulk
//! (`bu`). Names are `<hint>_<run>_<arm>`, e.g. `rt_b2_M`, `au_b8_P`.
//!
//! A measurement, a no-op unless `PR_SIM=1`. `PR_ONLY=a,b` selects cells, `PR_SEEDS=42,7` the seeds
//! (default 42), `PR_DUMP=<dir>` writes `<cell>-<arm>-<seed>.log` (the cell name already carries the arm,
//! so the file is `<cell>-<seed>.log`), `PR_PORT_BASE` the ports.
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test sim_priced -- --nocapture`
//! with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

const MB: usize = 1_000_000;
/// (suffix, SIM_LEG0): c2 with mean loss run 2 and 8.
const RUNS: [(&str, &str); 2] = [("b2", "100,5,3,0.0253,1500000,2"), ("b8", "100,5,3,0.0253,1500000,8")];
/// (prefix, hint, extra env).
const HINTS: [(&str, &str, &[(&str, &str)]); 4] = [
    ("rt", "realtime", &[]),
    ("au", "auto", &[]),
    ("d5", "auto", &[("RWM_DELTA", "5")]),
    ("bu", "bulk", &[]),
];

fn cells() -> Vec<(String, &'static str, &'static str, Vec<(&'static str, String)>)> {
    let mut v = Vec::new();
    for (p, hint, extra) in HINTS {
        for (r, leg0) in RUNS {
            for arm in ["M", "P"] {
                let mut env: Vec<(&'static str, String)> =
                    vec![("SIM_LEG0", leg0.into()), ("SIM_WALL_S", "3000".into()), ("RWM_DIAG", "1".into())];
                env.extend(extra.iter().map(|(k, v)| (*k, v.to_string())));
                if arm == "P" {
                    env.push(("RWM_TEST_PRICED", "1".into()));
                }
                v.push((format!("{p}_{r}_{arm}"), hint, leg0, env));
            }
        }
    }
    v
}

#[test]
fn priced_screen() {
    if std::env::var_os("PR_SIM").is_none() {
        return;
    }
    let only = std::env::var("PR_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("PR_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("PR_DUMP");
    let mb: usize = std::env::var("PR_MB").ok().and_then(|v| v.parse().ok()).unwrap_or(200);      // research 20 amendment 4: 200 MB rows
    let base: u16 = std::env::var("PR_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(42_000);
    for (i, (name, hint, _leg0, env)) in cells().into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        for &seed in &seeds {
            let sc = Scenario {
                seed,
                paths: 1,
                bytes: mb * MB,
                hint,
                reliable: Some(true),
                loss: 0.0,
                jitter_ms: 0,
                limit_s: 180,
                port: base + 10 * i as u16,
                env: env.clone(),
            };
            match std::panic::catch_unwind(|| run(&sc)) {
                Ok(r) => {
                    if let Some(d) = &dump {
                        let _ = std::fs::write(std::path::Path::new(d).join(format!("{name}-{seed}.log")), &r.log);
                    }
                    let price = r.log.lines().filter(|l| l.contains("[PRICE]")).count();
                    println!("PRICED {name} seed={seed} {} virt={:.3}s wall={:.1}s price_lines={price}", r.outcome, r.virt_s, r.wall_s);
                }
                Err(_) => println!("PRICED {name} seed={seed} CHILD FAILED"),
            }
        }
    }
}
