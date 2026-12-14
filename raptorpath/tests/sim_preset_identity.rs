//! The named points do not move: the proof cells of `turn-brake-dial.md` §4.
//!
//! Each cell runs at a hint's own named point (no `RWM_DELTA`), with ρ set both
//! ways and N = 1 and 2, on a lossy 40 Mbit/s link and on the saturated c2 link
//! (where the gate refuses and the spare latch binds, at Realtime too). The same
//! file runs on the base and on a candidate; with `PRESET_OUT=<dir>` each cell's
//! socket trace is written to `<dir>/<cell>.trace`, and the two directories must
//! be byte-identical. Each cell prints one `PRESET` line: outcome, virtual time,
//! a hash of the trace, and the latch's bind (`spare_bind`, the executes
//! witness: it must be > 0 on the saturated cells). The legacy machine (quinn
//! BBR, gate off) runs the same matrix in its own `_legacy` cells.
//!
//! A measurement, a no-op unless `PRESET_SIM=1`; `PRESET_ONLY=a,b` selects cells.
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test
//! sim_preset_identity -- --nocapture` with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

/// c2: 100 Mbit/s, 5 ± 3 ms each way, GE 1.3 %/50 % on the data direction.
const C2: &str = "100,5,3,0.0253,1500000,2";

fn fnv(s: &str) -> u64 {
    s.bytes().fold(0xcbf29ce484222325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100000001b3))
}

/// The median per-tick `spare_bind` of the data sender's path 0 (the sender
/// with the larger source total prints the larger `fs_n`; read the max).
fn spare_bind(log: &str) -> f64 {
    let mut v: Vec<f64> = log
        .lines()
        .filter(|l| l.starts_with("[HOFF]") && l.contains(" p0["))
        .filter_map(|l| {
            let i = l.find(" spare_bind=")? + " spare_bind=".len();
            l[i..].split(' ').next()?.parse().ok()
        })
        .collect();
    v.sort_by(|a, b| a.total_cmp(b));
    v.last().copied().unwrap_or(f64::NAN)
}

#[test]
fn preset_identity_cells() {
    if std::env::var_os("PRESET_SIM").is_none() {
        return;
    }
    let only = std::env::var("PRESET_ONLY").ok();
    let out = std::env::var_os("PRESET_OUT");
    let mut cells: Vec<(String, Scenario)> = Vec::new();
    let mut port = 46_000u16;
    let mut add = |name: String, mut sc: Scenario| {
        port += 10;
        sc.port = port;
        cells.push((name, sc));
    };
    for hint in ["bulk", "auto", "realtime"] {
        for rho1 in [true, false] {
            for n in [1u16, 2] {
                let r = if rho1 { "r1" } else { "rlt1" };
                // Lossy 40 Mbit/s (the harness default link), 3 MB.
                add(
                    format!("{hint}_{r}_n{n}_lossy"),
                    Scenario {
                        seed: 11,
                        paths: n,
                        bytes: 3_000_000,
                        hint,
                        reliable: Some(rho1),
                        loss: 0.01,
                        jitter_ms: 2,
                        limit_s: 60,
                        port: 0,
                        env: vec![("SIM_WALL_S", "900".into())],
                    },
                );
                // Saturated c2 (both legs at N = 2), 20 MB.
                add(
                    format!("{hint}_{r}_n{n}_c2"),
                    Scenario {
                        seed: 42,
                        paths: n,
                        bytes: 20_000_000,
                        hint,
                        reliable: Some(rho1),
                        loss: 0.0,
                        jitter_ms: 0,
                        limit_s: 60,
                        port: 0,
                        env: vec![("SIM_LEG0", C2.into()), ("SIM_LEG1", C2.into()), ("SIM_WALL_S", "1800".into())],
                    },
                );
            }
        }
        // Diagnostics off (the brake must not read a gauge), saturated c2, ρ = 1.
        add(
            format!("{hint}_r1_n1_c2_nodiag"),
            Scenario {
                seed: 42,
                paths: 1,
                bytes: 20_000_000,
                hint,
                reliable: Some(true),
                loss: 0.0,
                jitter_ms: 0,
                limit_s: 60,
                port: 0,
                env: vec![("SIM_LEG0", C2.into()), ("RWM_DIAG", "0".into()), ("SIM_WALL_S", "1800".into())],
            },
        );
        // The legacy machine (quinn BBR, gate off): the turn and the packer act, the brake does not.
        add(
            format!("{hint}_r1_n1_lossy_legacy"),
            Scenario {
                seed: 11,
                paths: 1,
                bytes: 3_000_000,
                hint,
                reliable: Some(true),
                loss: 0.01,
                jitter_ms: 2,
                limit_s: 60,
                port: 0,
                env: vec![("RWM_QUIC_CC", "bbr".into()), ("RWM_HOFF_GATE", "0".into()), ("SIM_WALL_S", "900".into())],
            },
        );
    }
    // The legacy machine across the default matrix (gen-copa.md §4): rho both ways, N = 1 and 2,
    // lossy and saturated c2. Appended after the cells above so their ports stay put; the
    // r1/n1/lossy cell is the one above.
    let legacy = || vec![("RWM_QUIC_CC", "bbr".to_string()), ("RWM_HOFF_GATE", "0".to_string())];
    for hint in ["bulk", "auto", "realtime"] {
        for rho1 in [true, false] {
            for n in [1u16, 2] {
                let r = if rho1 { "r1" } else { "rlt1" };
                if !(rho1 && n == 1) {
                    let mut env = legacy();
                    env.push(("SIM_WALL_S", "900".into()));
                    add(
                        format!("{hint}_{r}_n{n}_lossy_legacy"),
                        Scenario { seed: 11, paths: n, bytes: 3_000_000, hint, reliable: Some(rho1), loss: 0.01, jitter_ms: 2, limit_s: 60, port: 0, env },
                    );
                }
                let mut env = legacy();
                env.extend([("SIM_LEG0", C2.to_string()), ("SIM_LEG1", C2.to_string()), ("SIM_WALL_S", "1800".to_string())]);
                add(
                    format!("{hint}_{r}_n{n}_c2_legacy"),
                    Scenario { seed: 42, paths: n, bytes: 20_000_000, hint, reliable: Some(rho1), loss: 0.0, jitter_ms: 0, limit_s: 60, port: 0, env },
                );
            }
        }
    }
    for (name, sc) in &cells {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        match std::panic::catch_unwind(|| run(sc)) {
            Ok(r) => {
                if let Some(d) = &out {
                    std::fs::create_dir_all(d).unwrap();
                    std::fs::write(std::path::Path::new(d).join(format!("{name}.trace")), &r.trace).unwrap();
                }
                println!(
                    "PRESET {name} {} virt={:.3}s trace={:016x} lines={} spare_bind={:.3}",
                    r.outcome,
                    r.virt_s,
                    fnv(&r.trace),
                    r.trace.lines().count(),
                    spare_bind(&r.log)
                );
            }
            Err(_) => println!("PRESET {name} CHILD FAILED"),
        }
    }
}
