//! The displacement ratio D (`docs/derivations/full-term-research.md` §5): does a
//! repair symbol displace a source symbol one for one on a full path, and not at
//! all with headroom? The repair floor (`RWM_MIN_R`) forces a repair rate r_f per
//! source symbol on top of the law; D = −Δ(source rate)/Δ(repair rate) across the
//! floor sweep, per cell.
//!
//! Cells (c2: 100 Mbit/s, 5 ± 3 ms, GE 2.53 %; `bbr_rs` + the gate, the default):
//! the turn is one symbol in every cell (Realtime hint, or Auto with
//! `RWM_EMIT_BATCH=0`), so the spare latch rarely binds and the floor reaches the
//! wire (the proactive-slot guard stops spending debt while the latch reads 0).
//! Saturated cells are full (F ≈ 0.95); cells fed at 70 Mbit/s have headroom.
//!
//! A measurement, a no-op unless `FP_SIM=1`. Dumps to `FP_DUMP/<cell>-<seed>.log`,
//! one `RT098` line per run (the `realtime-goodput-098/read.py` format).
//! `FP_ONLY=a,b` selects cells, `FP_SEEDS=42,7` the seeds, `FP_PORT_BASE` the ports.
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test
//! sim_full_price -- --nocapture` with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

const C2: &str = "100,5,3,0.0253,1500000,2";
const C2_NL: &str = "100,5,3,0,1500000";
const MB: usize = 1_000_000;
pub const FLOORS: [&str; 6] = ["0", "0.05", "0.1", "0.2", "0.3", "0.4"];

/// (name, hint, bytes, extra env).
fn cells() -> Vec<(String, &'static str, usize, Vec<(&'static str, String)>)> {
    let mut v = Vec::new();
    for f in FLOORS {
        let fl = |extra: &[(&'static str, &str)]| {
            let mut e: Vec<(&'static str, String)> = vec![("RWM_MIN_R", f.to_string())];
            e.extend(extra.iter().map(|(k, v)| (*k, v.to_string())));
            e
        };
        // Full: saturated c2, Realtime hint and Auto with one-symbol turns; and the loss-free link.
        v.push((format!("full_rt_f{f}"), "realtime", 40 * MB, fl(&[])));
        v.push((format!("full_a1_f{f}"), "auto", 40 * MB, fl(&[("RWM_EMIT_BATCH", "0")])));
        v.push((format!("fullnl_a1_f{f}"), "auto", 40 * MB, fl(&[("RWM_EMIT_BATCH", "0"), ("SIM_LEG0", C2_NL)])));
        // Headroom: fed at 70 Mbit/s.
        v.push((format!("head_rt_f{f}"), "realtime", 30 * MB, fl(&[("RWM_PERF_RATE_MBIT", "70")])));
        v.push((format!("head_a1_f{f}"), "auto", 30 * MB, fl(&[("RWM_EMIT_BATCH", "0"), ("RWM_PERF_RATE_MBIT", "70")])));
    }
    v
}

#[test]
fn full_price_sweep() {
    if std::env::var_os("FP_SIM").is_none() {
        return;
    }
    let only = std::env::var("FP_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("FP_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let dump = std::env::var_os("FP_DUMP").expect("FP_DUMP=<dir>");
    let base: u16 = std::env::var("FP_PORT_BASE").ok().and_then(|v| v.parse().ok()).unwrap_or(41_000);
    for (i, (name, hint, bytes, extra)) in cells().into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        for &seed in &seeds {
            let mut env: Vec<(&'static str, String)> = vec![("SIM_LEG0", C2.into()), ("SIM_WALL_S", "3000".into())];
            env.extend(extra.iter().cloned());
            let sc = Scenario {
                seed,
                paths: 1,
                bytes,
                hint,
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
