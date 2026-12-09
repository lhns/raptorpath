//! Realtime goodput under bbr_rs + the hand-off gate: the sim screen of
//! `docs/derivations/realtime-goodput-098.md` (branch rt098-design).
//!
//! A measurement, a no-op unless `RT098_SIM=1`. Each cell runs once per seed and
//! its child log is written to `RT098_DUMP/<cell>-<seed>.log`; the readings are
//! taken from the dumps by `docs/derivations/realtime-goodput-098/read.py`.
//! `RT098_ONLY=a,b` selects cells by exact name, `RT098_SEEDS=42,7,1` the seeds.
//!
//! The same file runs on the base (rejoin-on-flip) and on the candidate binary;
//! the cells do not name the candidate.
//!
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test
//! sim_rt098 -- --nocapture` with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

/// c2: 100 Mbit/s, 5 ± 3 ms each way, GE 1.3 %/50 % on the data direction.
const C2: &str = "100,5,3,0.0253,1500000,2";
const MB: usize = 1_000_000;

/// The machines: legacy (quinn BBR, gate off), R4 (bbr_rs alone), S (the default).
fn machine(m: &str) -> [(&'static str, &'static str); 2] {
    match m {
        "leg" => [("RWM_QUIC_CC", "bbr"), ("RWM_HOFF_GATE", "0")],
        "r4" => [("RWM_QUIC_CC", "bbr_rs"), ("RWM_HOFF_GATE", "0")],
        "s" => [("RWM_QUIC_CC", "bbr_rs"), ("RWM_HOFF_GATE", "1")],
        _ => unreachable!(),
    }
}

struct Cell {
    name: &'static str,
    hint: &'static str,
    reliable: bool,
    machine: &'static str,
    bytes: usize,
    extra: Vec<(&'static str, String)>,
}

fn c(name: &'static str, hint: &'static str, reliable: bool, machine: &'static str, bytes: usize, extra: &[(&'static str, &str)]) -> Cell {
    Cell { name, hint, reliable, machine, bytes, extra: extra.iter().map(|(k, v)| (*k, v.to_string())).collect() }
}

fn cells() -> Vec<Cell> {
    // Realtime frames: chunks carry 494 B; a 70 000-chunk saturating lead-in, then k chunks every 33 ms
    // for 182 frames (6 s).
    vec![
        // R: the stage-R analogue (c2, Realtime, rho = 1, 100 MB).
        c("r_leg", "realtime", true, "leg", 100 * MB, &[]),
        c("r_r4", "realtime", true, "r4", 100 * MB, &[]),
        c("r_s", "realtime", true, "s", 100 * MB, &[]),
        // Continuity at the Realtime point: delta +-2 % at the hint, and the Auto carrier at delta = 50.
        c("r_s_d49", "realtime", true, "s", 100 * MB, &[("RWM_DELTA", "49")]),
        c("r_s_d51", "realtime", true, "s", 100 * MB, &[("RWM_DELTA", "51")]),
        c("x_auto_d50", "auto", true, "s", 100 * MB, &[("RWM_DELTA", "50")]),
        // Auto and Bulk (identity between base and candidate), Auto +-2 %.
        c("a_s", "auto", true, "s", 60 * MB, &[]),
        c("a_s_d049", "auto", true, "s", 60 * MB, &[("RWM_DELTA", "0.49")]),
        c("a_s_d051", "auto", true, "s", 60 * MB, &[("RWM_DELTA", "0.51")]),
        c("k_s", "bulk", true, "s", 60 * MB, &[]),
        // Headroom: Realtime fed at 70 Mbit/s.
        c("p70_s", "realtime", true, "s", 30 * MB, &[("RWM_PERF_RATE_MBIT", "70")]),
        // Frames above beta with headroom (reg-handoff-gate 11.6): gate on (S) and off (R4).
        c("f200_s", "realtime", true, "s", (70_000 + 200 * 182) * 494, &[("RWM_PERF_BURST", "200/33+70000")]),
        c("f200_r4", "realtime", true, "r4", (70_000 + 200 * 182) * 494, &[("RWM_PERF_BURST", "200/33+70000")]),
        c("f400_s", "realtime", true, "s", (70_000 + 400 * 182) * 494, &[("RWM_PERF_BURST", "400/33+70000")]),
        c("f400_r4", "realtime", true, "r4", (70_000 + 400 * 182) * 494, &[("RWM_PERF_BURST", "400/33+70000")]),
        // rho < 1 (loss-free so the object completes): the rho conjunct of emit_batch_on, diagnostic.
        c("rho_nl_s", "realtime", false, "s", 40 * MB, &[("SIM_LEG0", "100,5,3,0,1500000")]),
        c("rho_d5_s", "realtime", false, "s", 40 * MB, &[("SIM_LEG0", "100,5,3,0,1500000"), ("RWM_DELTA", "5")]),
        c("rho_d05_s", "realtime", false, "s", 40 * MB, &[("SIM_LEG0", "100,5,3,0,1500000"), ("RWM_DELTA", "0.5")]),
        c("rho_d005_s", "realtime", false, "s", 40 * MB, &[("SIM_LEG0", "100,5,3,0,1500000"), ("RWM_DELTA", "0.05")]),
        c("rho_d0005_s", "realtime", false, "s", 40 * MB, &[("SIM_LEG0", "100,5,3,0,1500000"), ("RWM_DELTA", "0.005")]),
        // Switch-check cells (measurement only): the Auto-hint rho < 1 cell where the turn quantum is 64.
        c("rho_auto_s", "auto", false, "s", 40 * MB, &[("SIM_LEG0", "100,5,3,0,1500000")]),
    ]
}

#[test]
fn rt098_screen() {
    if std::env::var_os("RT098_SIM").is_none() {
        return;
    }
    let only = std::env::var("RT098_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("RT098_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("RT098_DUMP").expect("RT098_DUMP=<dir>");
    for (i, cell) in cells().into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == cell.name)) {
            continue;
        }
        for &seed in &seeds {
            let mut env: Vec<(&'static str, String)> = vec![("SIM_LEG0", C2.into()), ("SIM_WALL_S", "3000".into())];
            env.extend(machine(cell.machine).iter().map(|(k, v)| (*k, v.to_string())));
            // Later entries win in the child's env (SIM_LEG0 of the loss-free cell).
            env.extend(cell.extra.iter().cloned());
            let sc = Scenario {
                seed,
                paths: 1,
                bytes: cell.bytes,
                hint: cell.hint,
                reliable: Some(cell.reliable),
                loss: 0.0,
                jitter_ms: 0,
                limit_s: 180,
                port: 49_000 + 10 * i as u16,
                env,
            };
            match std::panic::catch_unwind(|| run(&sc)) {
                Ok(r) => {
                    let _ = std::fs::write(std::path::Path::new(&dump).join(format!("{}-{seed}.log", cell.name)), &r.log);
                    println!("RT098 {} seed={seed} {} virt={:.3}s wall={:.1}s", cell.name, r.outcome, r.virt_s, r.wall_s);
                }
                Err(_) => println!("RT098 {} seed={seed} CHILD FAILED", cell.name),
            }
        }
    }
}
