//! A Realtime (rho = 0.99) cell that actually transfers, for byte identity across builds (the full_store Realtime rows
//! flood the quinn queue and idle to the limit, so they say little about the repair path). Two legs, the source
//! PACED at 6 Mbit/s for 40 s, 1 % loss per leg so that repair slots flow. With `RT_OUT=<dir>` each seed's whole
//! child log is written to `<dir>/s<seed>.log` for a byte comparison across builds; the test itself asserts that
//! the transfer completed and that leg 1 sent repair slots.
//! Run with `RUSTFLAGS="--cfg tokio_unstable" RT_OUT=/tmp/rt cargo test -p raptorpath --features sim,test-seams
//! --test sim_rt_identity`.

mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

#[test]
fn a_paced_realtime_cell_transfers_and_leg_1_sends_repair_slots() {
    let out = std::env::var("RT_OUT").ok();
    if let Some(d) = &out {
        std::fs::create_dir_all(d).unwrap();
    }
    for (i, seed) in (301..=308u64).enumerate() {
        let r = run(&Scenario {
            seed,
            paths: 2,
            bytes: (6.0e6 / 8.0 * 40.0) as usize,
            hint: "realtime",
            reliable: Some(false),
            loss: 0.01,
            jitter_ms: 4,
            limit_s: 200,
            port: 47_800 + 10 * i as u16,
            env: vec![
                ("SIM_LEG0", "100,2,6,0,1250000".to_string()),
                ("SIM_LEG1", "20,15,10,0,1250000".to_string()),
                ("SIM_PACE_MBIT", "6".to_string()),
                ("SIM_WALL_S", "900".to_string()),
            ],
        });
        if let Some(d) = &out {
            std::fs::write(format!("{d}/s{seed}.log"), &r.log).unwrap();
        }
        println!("seed {seed}: outcome={} virt_s={:.3}", r.outcome, r.virt_s);
        assert_eq!(r.outcome, "client_ok", "seed {seed}: the paced Realtime cell did not transfer: {}", r.outcome);
        let slots = r.log.lines().filter(|l| l.starts_with("[DIAG]")).filter_map(|l| l.rsplit("p1:").next().filter(|_| l.contains("p1:"))).filter_map(|v| v.split_once('/')).filter_map(|(_, b)| b.trim_end_matches(']').split(|c: char| !c.is_ascii_digit()).next().and_then(|d| d.parse::<u64>().ok())).max().unwrap_or(0);
        assert!(slots > 0, "seed {seed}: leg 1 sent no repair slots");
    }
}
