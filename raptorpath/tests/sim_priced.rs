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

/// Step 2d (research §23): the cap sweep at Realtime. Gauge arms `c010 .. c030` cap the law's rate
/// (`RWM_TEST_R_CAP`), `cN` is gauge-only, `P` is the priced rate acting. Env `PC_SIM`, `PC_ONLY`, `PC_SEEDS`,
/// `PC_DUMP`, `PC_PORT_BASE`, `PC_MB` (default 200). Dump `<cell>-<seed>.log`; cells `rt_b8_c025` etc.
#[test]
fn cap_sweep() {
    if std::env::var_os("PC_SIM").is_none() {
        return;
    }
    let caps: [(&str, Option<&str>); 9] = [
        ("c010", Some("0.10")),
        ("c015", Some("0.15")),
        ("c020", Some("0.20")),
        ("c0225", Some("0.225")),
        ("c025", Some("0.25")),
        ("c0275", Some("0.275")),
        ("c030", Some("0.30")),
        ("cN", None),
        ("P", None),
    ];
    let only = std::env::var("PC_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("PC_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("PC_DUMP");
    let mb: usize = std::env::var("PC_MB").ok().and_then(|v| v.parse().ok()).unwrap_or(200);
    let base: u16 = std::env::var("PC_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(43_000);
    let mut i = 0u16;
    for (r, leg0) in RUNS {
        for (arm, cap) in caps {
            i += 1;
            let name = format!("rt_{r}_{arm}");
            if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
                continue;
            }
            let mut env: Vec<(&'static str, String)> =
                vec![("SIM_LEG0", leg0.into()), ("SIM_WALL_S", "3000".into()), ("RWM_DIAG", "1".into())];
            if arm == "P" {
                env.push(("RWM_TEST_PRICED", "1".into()));
            } else {
                env.push(("RWM_TEST_PRICE_GAUGE", "1".into()));
            }
            if let Some(c) = cap {
                env.push(("RWM_TEST_R_CAP", c.into()));
            }
            for &seed in &seeds {
                let sc = Scenario {
                    seed,
                    paths: 1,
                    bytes: mb * MB,
                    hint: "realtime",
                    reliable: Some(true),
                    loss: 0.0,
                    jitter_ms: 0,
                    limit_s: 180,
                    port: base + 10 * i,
                    env: env.clone(),
                };
                match std::panic::catch_unwind(|| run(&sc)) {
                    Ok(res) => {
                        if let Some(d) = &dump {
                            let _ = std::fs::write(std::path::Path::new(d).join(format!("{name}-{seed}.log")), &res.log);
                        }
                        let price = res.log.lines().filter(|l| l.contains("[PRICE]")).count();
                        println!("PRICED {name} seed={seed} {} virt={:.3}s wall={:.1}s price_lines={price}", res.outcome, res.virt_s, res.wall_s);
                    }
                    Err(_) => println!("PRICED {name} seed={seed} CHILD FAILED"),
                }
            }
        }
    }
}

/// Research §25: the given-to-sent repair gap. M is the shipped debt, N removes the ACK/NACK reductions
/// (`RWM_TEST_NO_ACK_DEBT=1`). Cells `rt_b8_{M,N}` (Realtime, run 8) and `au_b2_{M,N}` (Auto, run 2). Env
/// `PD_SIM`, `PD_ONLY`, `PD_SEEDS`, `PD_DUMP`, `PD_PORT_BASE`, `PD_MB` (default 200). Prints the last `[DEBT]`
/// line and asserts the identity fired = added - ack_red - nack_red - end to 1 slot on it.
#[test]
fn debt_check() {
    if std::env::var_os("PD_SIM").is_none() {
        return;
    }
    let only = std::env::var("PD_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("PD_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("PD_DUMP");
    let mb: usize = std::env::var("PD_MB").ok().and_then(|v| v.parse().ok()).unwrap_or(200);
    let base: u16 = std::env::var("PD_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(44_000);
    let cells = [("rt_b8_M", "realtime", RUNS[1].1, false), ("rt_b8_N", "realtime", RUNS[1].1, true), ("au_b2_M", "auto", RUNS[0].1, false), ("au_b2_N", "auto", RUNS[0].1, true)];
    for (i, (name, hint, leg0, no_ack)) in cells.into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        let mut env: Vec<(&'static str, String)> = vec![("SIM_LEG0", leg0.into()), ("SIM_WALL_S", "3000".into()), ("RWM_DIAG", "1".into())];
        if no_ack {
            env.push(("RWM_TEST_NO_ACK_DEBT", "1".into()));
        }
        for &seed in &seeds {
            let sc = Scenario { seed, paths: 1, bytes: mb * MB, hint, reliable: Some(true), loss: 0.0, jitter_ms: 0, limit_s: 180, port: base + 10 * i as u16, env: env.clone() };
            match std::panic::catch_unwind(|| run(&sc)) {
                Ok(res) => {
                    if let Some(d) = &dump {
                        let _ = std::fs::write(std::path::Path::new(d).join(format!("{name}-{seed}.log")), &res.log);
                    }
                    let last = res.log.lines().filter(|l| l.contains("[DEBT]")).last().unwrap_or("").to_string();
                    println!("DEBT {name} seed={seed} {} | {last}", res.outcome);
                    let resid: f64 = last.split("resid=").nth(1).and_then(|v| v.trim().parse().ok()).expect("a [DEBT] line with resid");
                    assert!(resid.abs() <= 1.0, "{name}: identity residual {resid}");
                }
                Err(_) => println!("DEBT {name} seed={seed} CHILD FAILED"),
            }
        }
    }
}

/// Research §27: the Auto cap sweep. Hint auto, `RWM_EMIT_BATCH=0`, gauge only (`RWM_TEST_PRICE_GAUGE=1`), arms
/// `a002 .. a012` cap the law's rate (`RWM_TEST_R_CAP` 0.02 .. 0.12), `aN` is uncapped. Env `PA_SIM`, `PA_ONLY`,
/// `PA_SEEDS`, `PA_DUMP`, `PA_PORT_BASE`, `PA_MB` (default 200). Cells like `au_b8_a004`; dumps `<cell>-<seed>.log`.
#[test]
fn auto_sweep() {
    if std::env::var_os("PA_SIM").is_none() {
        return;
    }
    let arms: [(&str, Option<&str>); 7] = [
        ("a002", Some("0.02")),
        ("a004", Some("0.04")),
        ("a006", Some("0.06")),
        ("a008", Some("0.08")),
        ("a010", Some("0.10")),
        ("a012", Some("0.12")),
        ("aN", None),
    ];
    let only = std::env::var("PA_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("PA_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("PA_DUMP");
    let mb: usize = std::env::var("PA_MB").ok().and_then(|v| v.parse().ok()).unwrap_or(200);
    let base: u16 = std::env::var("PA_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(45_000);
    let mut i = 0u16;
    for (r, leg0) in RUNS {
        for (arm, cap) in arms {
            i += 1;
            let name = format!("au_{r}_{arm}");
            if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
                continue;
            }
            let mut env: Vec<(&'static str, String)> = vec![
                ("SIM_LEG0", leg0.into()),
                ("SIM_WALL_S", "3000".into()),
                ("RWM_DIAG", "1".into()),
                ("RWM_EMIT_BATCH", "0".into()),
                ("RWM_TEST_PRICE_GAUGE", "1".into()),
            ];
            if let Some(c) = cap {
                env.push(("RWM_TEST_R_CAP", c.into()));
            }
            for &seed in &seeds {
                let sc = Scenario { seed, paths: 1, bytes: mb * MB, hint: "auto", reliable: Some(true), loss: 0.0, jitter_ms: 0, limit_s: 180, port: base + 10 * i, env: env.clone() };
                match std::panic::catch_unwind(|| run(&sc)) {
                    Ok(res) => {
                        if let Some(d) = &dump {
                            let _ = std::fs::write(std::path::Path::new(d).join(format!("{name}-{seed}.log")), &res.log);
                        }
                        let last = res.log.lines().filter(|l| l.contains("[DEBT]")).last().unwrap_or("").to_string();
                        println!("AUTO {name} seed={seed} {} | {last}", res.outcome);
                    }
                    Err(_) => println!("AUTO {name} seed={seed} CHILD FAILED"),
                }
            }
        }
    }
}

/// The fixed-rate sweep: `RWM_TEST_R_FIX=c` acts as the priced path with r_U := c. Cells `au_{b2,b8}_{M,P,f008..f024}`
/// (Auto, shipped turn) and `rt_{b2,b8}_{M,P}` (Realtime). Env `PF_SIM`, `PF_ONLY`, `PF_SEEDS`, `PF_DUMP`,
/// `PF_PORT_BASE`, `PF_MB` (default 200); every cell sets `RWM_DIAG=1`; dumps `<cell>-<seed>.log`.
#[test]
fn fix_sweep() {
    if std::env::var_os("PF_SIM").is_none() {
        return;
    }
    let fixes: [(&str, &str); 8] = [("f008", "0.08"), ("f010", "0.10"), ("f012", "0.12"), ("f014", "0.14"), ("f016", "0.16"), ("f018", "0.18"), ("f020", "0.20"), ("f024", "0.24")];
    let mut cells: Vec<(String, &'static str, &'static str, Vec<(&'static str, String)>)> = Vec::new();
    for (r, leg0) in RUNS {
        cells.push((format!("au_{r}_M"), "auto", leg0, vec![]));
        cells.push((format!("au_{r}_P"), "auto", leg0, vec![("RWM_TEST_PRICED", "1".into())]));
        for (n, c) in fixes {
            cells.push((format!("au_{r}_{n}"), "auto", leg0, vec![("RWM_TEST_R_FIX", c.into())]));
        }
    }
    for (r, leg0) in RUNS {
        cells.push((format!("rt_{r}_M"), "realtime", leg0, vec![]));
        cells.push((format!("rt_{r}_P"), "realtime", leg0, vec![("RWM_TEST_PRICED", "1".into())]));
    }
    let only = std::env::var("PF_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("PF_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("PF_DUMP");
    let mb: usize = std::env::var("PF_MB").ok().and_then(|v| v.parse().ok()).unwrap_or(200);
    let base: u16 = std::env::var("PF_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(46_000);
    for (i, (name, hint, leg0, extra)) in cells.into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        let mut env: Vec<(&'static str, String)> = vec![("SIM_LEG0", leg0.into()), ("SIM_WALL_S", "3000".into()), ("RWM_DIAG", "1".into())];
        env.extend(extra);
        for &seed in &seeds {
            let sc = Scenario { seed, paths: 1, bytes: mb * MB, hint, reliable: Some(true), loss: 0.0, jitter_ms: 0, limit_s: 180, port: base + 10 * i as u16, env: env.clone() };
            match std::panic::catch_unwind(|| run(&sc)) {
                Ok(res) => {
                    if let Some(d) = &dump {
                        let _ = std::fs::write(std::path::Path::new(d).join(format!("{name}-{seed}.log")), &res.log);
                    }
                    let last = res.log.lines().filter(|l| l.contains("[DEBT]")).last().unwrap_or("").to_string();
                    println!("FIX {name} seed={seed} {} | {last}", res.outcome);
                }
                Err(_) => println!("FIX {name} seed={seed} CHILD FAILED"),
            }
        }
    }
}
