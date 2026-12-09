//! The owner's table for the brake's shape between the named points
//! (`docs/derivations/turn-brake-dial.md` §5): the c2 link at δ = 0.5, 1.6, 5,
//! 16 and 50, on both carriers (the Auto hint, 1200 B symbols; the Realtime
//! hint, 512 B symbols: the symbol size is still hint-keyed), for each shape
//! (`RWM_BRAKE_SHAPE` = turn | lin | sq, set by the caller).
//!
//! A measurement, a no-op unless `BRAKE_SIM=1`. Each cell's child log goes to
//! `BRAKE_DUMP/<cell>-<seed>.log` and one `RT098` line is printed, so the
//! `realtime-goodput-098/read.py` reader reads the dumps unchanged.
//! `BRAKE_ONLY=a,b` selects cells by exact name, `BRAKE_SEEDS=42,7` the seeds.
//!
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test
//! sim_brake_dial -- --nocapture` with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

/// c2: 100 Mbit/s, 5 ± 3 ms each way, GE 1.3 %/50 % on the data direction.
const C2: &str = "100,5,3,0.0253,1500000,2";
const MB: usize = 1_000_000;
pub const DELTAS: [&str; 5] = ["0.5", "1.6", "5", "16", "50"];

/// (name, hint, ρ = 1, bytes, extra env).
fn cells() -> Vec<(String, &'static str, bool, usize, Vec<(&'static str, String)>)> {
    let mut v = Vec::new();
    for (c, hint, chunk, lead) in [("a", "auto", 1196usize, 30_000usize), ("r", "realtime", 494, 70_000)] {
        for d in DELTAS {
            let dl = || vec![("RWM_DELTA", d.to_string())];
            // Saturated, ρ = 1.
            v.push((format!("s_{c}_d{d}"), hint, true, 40 * MB, dl()));
            // Saturated, ρ < 1 (turns stay one symbol here at every δ: the ρ conjunct). The
            // object does not complete (the known ρ < 1 DNF); the reader takes the sending phase.
            v.push((format!("rho_{c}_d{d}"), hint, false, 20 * MB, dl()));
            // Frames above β with headroom: a saturating lead-in, then 200 chunks every 33 ms for 182 frames.
            let mut e = dl();
            e.push(("RWM_PERF_BURST", format!("200/33+{lead}")));
            v.push((format!("f200_{c}_d{d}"), hint, true, (lead + 200 * 182) * chunk, e));
        }
    }
    v
}

#[test]
fn brake_dial_table() {
    if std::env::var_os("BRAKE_SIM").is_none() {
        return;
    }
    let only = std::env::var("BRAKE_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("BRAKE_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("BRAKE_DUMP").expect("BRAKE_DUMP=<dir>");
    for (i, (name, hint, rho1, bytes, extra)) in cells().into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        for &seed in &seeds {
            let mut env: Vec<(&'static str, String)> = vec![("SIM_LEG0", C2.into()), ("SIM_WALL_S", "3000".into())];
            // Later entries win in the child's env (the loss-free leg).
            env.extend(extra.iter().cloned());
            let sc = Scenario {
                seed,
                paths: 1,
                bytes,
                hint,
                reliable: Some(rho1),
                loss: 0.0,
                jitter_ms: 0,
                limit_s: if rho1 { 180 } else { 20 },
                // `BRAKE_PORT_BASE`: runs of the same cell in parallel need their own ports.
                port: std::env::var("BRAKE_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(44_000u16) + 10 * i as u16,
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
