//! The `quic_idle_timeout` option, behaviourally: with every client-to-server
//! datagram dropped from mid-transfer on, the client's connections idle out and
//! the client ends with "peer lost". At the default (30 s) that is within a
//! minute of the blackout; with the option at 120 s at both ends it is later
//! than 120 s, so the option reaches quinn on both ends and is not clamped.
//! Run with `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath
//! --features sim,test-seams --test sim_idle_timeout`.

mod sim_support;
use sim_support::{run, ChildRun, Scenario};

static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[test]
fn child() {
    sim_support::child();
}

/// A transfer far larger than the link carries in `limit_s`, cut at the
/// 3000th big client-to-server datagram for the rest of the run.
fn blackout_row(idle_s: Option<u64>, port: u16) -> ChildRun {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let mut env = vec![("SIM_BLACKOUT_DGRAM", "3000;1000;1000".to_string())];
    if let Some(s) = idle_s {
        env.push(("SIM_IDLE_S", s.to_string()));
    }
    run(&Scenario {
        seed: 7,
        paths: 1,
        bytes: 100_000_000,
        hint: "bulk",
        reliable: Some(true),
        loss: 0.0,
        jitter_ms: 0,
        limit_s: 600,
        port,
        env,
    })
}

#[test]
fn the_default_idles_out_at_30_s_and_a_120_s_row_at_120_s() {
    let d = blackout_row(None, 47_400);
    let l = blackout_row(Some(120), 47_410);
    println!("default: outcome={} virt_s={:.3}", d.outcome, d.virt_s);
    println!("120 s:   outcome={} virt_s={:.3}", l.outcome, l.virt_s);
    for r in [&d, &l] {
        assert!(r.outcome.contains("peer_lost"), "the client must end by losing its peer: {}", r.outcome);
    }
    // Observed since the dialler (T_end on the report tick, ADR-0085 item 8): the default row ends at 36.1 s
    // virtual, the 120 s row at 126.x s, each T_end after the last arrival (before it, quinn's idle timer ended
    // them at 46.8 s and 262.5 s, a multiple of the option).
    let (d_end, l_end) = (d.virt_s, l.virt_s);
    assert!((25.0..70.0).contains(&d_end), "the default row must idle out within a minute of the blackout: {d_end}");
    assert!(l_end > 120.0, "the 120 s row must outlast 120 s of silence: {l_end}");
    assert!(l_end > 3.0 * d_end, "120 s row {l_end} vs default {d_end}: the option did not reach both ends");
}
