//! Host sim screen of the systematic-repair arm (`--window-systematic-repair`, ADR-0056) against today's
//! default engine (`docs/derivations/systematic-repair-screen.md`, branch systematic-test).
//!
//! A measurement, a no-op unless `SYST_SIM=1`. Each (cell, hint, arm) runs once per seed; the child log is
//! written to `SYST_DUMP/<cell>-<hint>-<arm>-<seed>.log` and one `SYST` line per row is printed.
//! `SYST_ONLY=c2-bulk-S,...` selects rows by `<cell>-<hint>-<arm>`, `SYST_SEEDS=301,302` the seeds.
//!
//! Arms (one test binary, so every arm runs the same engine build):
//! - `D`: the default (bbr_rs and the hand-off gate, ADR-0086);
//! - `S`: the arm, both ends `window_systematic_repair` (the in-process form of the CLI flag, `main.rs`);
//!   `SenderPolicy::resolve` turns the gate off on a generation sender, so it runs bbr_rs without the gate;
//! - `D0`: the default with `RWM_HOFF_GATE=0`, the arm's controller pairing on the plain window. S against D0
//!   is the wire; D0 against D is the missing gate.
//!
//! Every row is rho = 1 (`window_reliable` on both ends, which the arm requires), unpaced (saturated).
//!
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test sim_systematic_screen --
//! --nocapture` with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

const MB: usize = 1_000_000;

/// The cells, `SIM_LEG<i>` = rate_mbit,delay_ms,jitter_ms,loss,queue_bytes[,mean loss run]. c1 and c2 are
/// `tools/l1/lib.sh` `scenario_params` (GE p/q: loss p/(p+q), run 1/q); c8 is the two-leg cell of
/// `tests/sim_full_store.rs` (leg 0 the c2 class, leg 1 the c3 class, its per-datagram runs).
fn legs(cell: &str) -> Vec<(&'static str, String)> {
    match cell {
        // 1 Gbit/s, 1 ms, GE 0.05 %/50 %: loss 0.000999, run 2.
        "c1" => vec![("SIM_LEG0", "1000,1,0,0.000999,1500000,2".into())],
        // 100 Mbit/s, 5 +- 3 ms, GE 1.3 %/50 %: loss 0.0253, run 2 (as tests/sim_rt098.rs).
        "c2" => vec![("SIM_LEG0", "100,5,3,0.0253,1500000,2".into())],
        "c8" => vec![
            ("SIM_LEG0", "100,2,6,0.0253,1250000,6.3".into()),
            ("SIM_LEG1", "20,15,10,0.0476,1250000,3.5".into()),
        ],
        _ => unreachable!(),
    }
}

/// Object size per hint: the off-Bulk guard's stage sizes (`guard-offbulk.md` section 2: A and M 600 MB,
/// R 100 MB), Bulk as Auto. `SYST_MB_<HINT>` overrides (the c1 timing row).
fn bytes(hint: &str) -> usize {
    let def = match hint {
        "realtime" => 100,
        _ => 600,
    };
    std::env::var(format!("SYST_MB_{}", hint.to_uppercase())).ok().and_then(|v| v.parse().ok()).unwrap_or(def) * MB
}

fn arm_env(arm: &str) -> Vec<(&'static str, String)> {
    match arm {
        "D" => vec![],
        "S" => vec![("SIM_SYSTEMATIC", "1".into())],
        "D0" => vec![("RWM_HOFF_GATE", "0".into())],
        _ => unreachable!(),
    }
}

#[test]
fn systematic_screen() {
    if std::env::var_os("SYST_SIM").is_none() {
        return;
    }
    let only = std::env::var("SYST_ONLY").ok();
    let seeds: Vec<u64> =
        std::env::var("SYST_SEEDS").unwrap_or_else(|_| "301".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("SYST_DUMP").expect("SYST_DUMP=<dir>");
    let mut i = 0u16;
    for cell in ["c1", "c2", "c8"] {
        for hint in ["bulk", "auto", "realtime"] {
            for arm in ["D", "S", "D0"] {
                i += 1;
                let name = format!("{cell}-{hint}-{arm}");
                if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
                    continue;
                }
                for &seed in &seeds {
                    let mut env = legs(cell);
                    env.push(("SIM_WALL_S", "6000".into()));
                    env.extend(arm_env(arm));
                    let sc = Scenario {
                        seed,
                        paths: if cell == "c8" { 2 } else { 1 },
                        bytes: bytes(hint),
                        hint: match hint {
                            "bulk" => "bulk",
                            "auto" => "auto",
                            _ => "realtime",
                        },
                        reliable: Some(true),
                        loss: 0.0,
                        jitter_ms: 0,
                        limit_s: 400,
                        port: 40_000 + 20 * i + (seed % 20) as u16,
                        env,
                    };
                    match std::panic::catch_unwind(|| run(&sc)) {
                        Ok(r) => {
                            let _ = std::fs::write(std::path::Path::new(&dump).join(format!("{name}-{seed}.log")), &r.log);
                            println!(
                                "SYST {name} seed={seed} bytes={} outcome={} virt={:.3}s wall={:.1}s",
                                sc.bytes, r.outcome, r.virt_s, r.wall_s
                            );
                        }
                        Err(_) => println!("SYST {name} seed={seed} bytes={} CHILD FAILED", sc.bytes),
                    }
                }
            }
        }
    }
}
