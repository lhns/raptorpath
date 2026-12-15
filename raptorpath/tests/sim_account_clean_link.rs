//! The quarantined loopback test `account_rho_below_1.rs`
//! (`clean_link_rho_below_1_completes_with_a_clean_account`, a load flake on
//! the real binary) on the deterministic sim: the evicting seat (Realtime, no
//! `window_reliable`), 4 MB over a clean link, read on the recovery account.
//! The sim has no host load, so the run is a function of the seed, and a
//! sender that would run at infinite speed is held to a CPU cost per datagram
//! (`SIM_CPU_US`). Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_account_clean_link -- --nocapture`.

mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

fn clean(seed: u64, port: u16) -> sim_support::ChildRun {
    run(&Scenario {
        seed,
        paths: 1,
        bytes: 4_000_000,
        hint: "realtime",
        // ADR-0090: Realtime defaults to rho = 1; this test is about rho < 1.
        reliable: Some(false),
        loss: 0.0,
        jitter_ms: 0,
        limit_s: 60,
        port,
        env: vec![("SIM_CPU_US", "100".into())],
    })
}

#[test]
#[ignore = "rec-evict-blocker-unresolved: deterministic stall at seed 1 (virtual_limit at 60 s), kept as the defect's reproduction"]
fn clean_link_rho_below_1_completes_with_a_clean_account_sim() {
    for (seed, port) in [(1, 47_800), (2, 47_801), (3, 47_802)] {
        let r = clean(seed, port);
        let a = r.acct();
        println!("seed {seed}: outcome={} virt_s={:.2}{}", r.outcome, r.virt_s, a.0);
        assert_eq!(r.outcome, "client_ok", "seed {seed}");
        assert_eq!(a.u("reliable"), 0, "this was meant to run the evicting seat:{}", a.0);
        assert_eq!(a.u("O_strand"), 0, "seed {seed}: O_strand:{}", a.0);
        assert_eq!(a.u("inert_sweeps"), 0, "seed {seed}: inert_sweeps:{}", a.0);
        assert!(a.violations().is_empty(), "seed {seed}: {:?}", a.violations());
    }
}

#[test]
fn clean_link_account_repeats_for_a_seed() {
    let (a, b) = (clean(1, 47_803), clean(1, 47_803));
    assert_eq!(a.acct().0, b.acct().0);
    assert_eq!(a.trace, b.trace);
}
