//! The `quic_idle_timeout` option, behaviourally: with every client-to-server
//! datagram dropped from mid-transfer on, the client ends with "peer lost: no
//! arrival for T_end (<option> s)", T_end after its last arrival to within one
//! report tick (the law, asserted absolutely as `sim_rejoin` T1b does), and the
//! server's quinn connection idles out at the same option, so the option reaches
//! quinn at the other end too and is not clamped.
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

/// The first tick of `side` leg 0 at which the leg's connection reads closed, and the newest arrival the engine
/// had seen by then (`v_ms - age_ms` of that side's ticks).
fn first_close_and_last_arrival(r: &ChildRun, side: &str) -> Option<(u64, u64)> {
    let t: Vec<_> = r.live().into_iter().filter(|l| l.side() == side && l.u("leg") == 0).collect();
    let close = t.iter().find(|l| l.0.get("close").is_some_and(|c| c != "none"))?;
    let last = t.iter().take_while(|l| l.u("v_ms") <= close.u("v_ms")).map(|l| l.u("v_ms").saturating_sub(l.u("age_ms"))).max()?;
    Some((close.u("v_ms"), last))
}

/// T_end's law, absolutely (as T1b): the dialling end ends at T_end after its last arrival, within one report
/// tick; and the option reaches quinn on both ends, which the SERVER's connection shows by idling out at the
/// declared option after the blackout began (the client hears the server throughout, so its own quinn timer
/// never fires: the unit tests `a_declared_idle_timeout_reaches_both_transport_configs` pin its config).
#[test]
fn the_end_is_t_end_after_the_last_arrival_and_the_option_reaches_quinn() {
    const T_REP_MS: u64 = 2_000; // `REPORT_INTERVAL`
    // The harness reads the end after the engine returned, i.e. after `end_all`'s flush (an unreachable peer never
    // acks the CLOSE, so quinn drains for its closing period, capped at END_FLUSH_CAP = 3 s).
    const FLUSH_MS: u64 = 3_000;
    for (idle, port) in [(None, 47_400), (Some(120u64), 47_410)] {
        let r = blackout_row(idle, port);
        let t_end = idle.unwrap_or(30);
        println!("idle={idle:?}: outcome={} virt_s={:.3}", r.outcome, r.virt_s);
        assert!(r.outcome.contains("peer_lost"), "the client must end by losing its peer: {}", r.outcome);
        assert!(
            r.outcome.contains(&format!("no_arrival_for_T_end_({t_end}_s)")),
            "the end reason must name T_end = {t_end} s: {}",
            r.outcome
        );
        let ticks: Vec<_> = r.live().into_iter().filter(|l| l.side() == "c" && l.u("leg") == 0).collect();
        let last_arrival = ticks.iter().map(|l| l.u("v_ms").saturating_sub(l.u("age_ms"))).max().expect("client ticks");
        let ended = (r.virt_s * 1000.0) as u64;
        assert!(ended >= last_arrival + t_end * 1000, "ended before T_end: {ended} ms, last arrival {last_arrival} ms");
        assert!(
            ended <= last_arrival + t_end * 1000 + T_REP_MS + FLUSH_MS + 250,
            "ended later than one report tick (and the flush) after T_end: {ended} ms, last arrival {last_arrival} ms"
        );
        let (closed_at, srv_last) = first_close_and_last_arrival(&r, "s").expect("the server's connection idled out in the run");
        println!("  server close at {closed_at} ms, its last arrival {srv_last} ms");
        assert!(closed_at >= srv_last + t_end * 1000 - 1_000, "the server closed before its idle option {t_end} s: {closed_at} vs {srv_last}");
        assert!(closed_at <= srv_last + t_end * 1000 + 3_000, "the server's idle close is late for the option {t_end} s: {closed_at} vs {srv_last}");
    }
}
