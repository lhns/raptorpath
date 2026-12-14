//! Roadmap node `rec-resend-same-rules` (owner, 2026-12-08: a lost resend is
//! resent by the same rules as the original packet; paper §7.1).
//!
//! Two legs, 40 Mbit/s each, one-way 5 ms (path 0) and 25 ms (path 1), no
//! random loss and no jitter. The first sends of source seq k are swallowed
//! (`RWM_TEST_TS_DROP=first:<n>`, n = 2: the original and the first resend;
//! n = 3: also the second). Each lost flight of k, original or resend, must be
//! followed by k's next flight within the bound of an original on the lost
//! flight's own leg:
//!
//! ```text
//!   bound(f) = max( thr(f), first_report(f) ) + SLACK
//! ```
//!
//! thr(f) is the time threshold of the flight's own path, 9/8 ·
//! max(SRTT_p, EWMA_p), as the law read it while judging k's reports (the
//! largest value printed between the flight and the next one; `ev=judge`).
//! first_report(f) is the age of f when a gap report first named k after f
//! left (`ev=reported`, before any suppression): the sender cannot act
//! before it is told.
//! SLACK (10 ms) covers the receiver's gap-report cadence while data flows
//! (2 ms) and the 1 ms sim step. The bound is the same for an original and a
//! resend; a resend-only gate (the pooled-SRTT cooldown) breaks it on the
//! fast leg, where the pooled clock is the slow leg's.
//!
//! The unpaced client: with `SIM_PACE_MBIT` the proactive repair slots decode
//! k before a lost resend matters (sim_s06_nack's scenario), and no test seam
//! suppresses repair, so the rho < 1 cell is not covered here (reported on
//! the roadmap node).
//!
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_resend_rules -- --nocapture`

#[path = "common/gauge.rs"]
mod gauge;
mod sim_support;
use gauge::{numeric_prefix, raw_field};
use sim_support::{run, ChildRun, Scenario};

const K: u64 = 2000;
/// One-way delay of path 0 and path 1, ms (`SIM_LEG<i>` below).
const ONE_WAY_MS: [u64; 2] = [5, 25];
const SLACK_US: u64 = 10_000;

#[test]
fn child() {
    sim_support::child();
}

fn num(l: &str, k: &str) -> u64 {
    raw_field(l, k).and_then(|v| numeric_prefix(v).parse().ok()).unwrap_or(0)
}

fn scenario(hint: &'static str, drops: u64, port: u16) -> ChildRun {
    let leg = |ms: u64| format!("40,{ms},0,0,500000");
    run(&Scenario {
        seed: 42,
        paths: 2,
        // 12 146 chunks of 1 182 B at the one symbol size (paper §5.10): the seq count of the 6 MB
        // this scenario was built on at Realtime's former 494-byte chunks, so source sends still
        // flow above k when its resends are judged (the packet threshold's input).
        bytes: 14_357_000,
        hint,
        reliable: Some(true),
        loss: 0.0,
        jitter_ms: 0,
        limit_s: 40,
        port,
        env: vec![
            ("SIM_LEG0", leg(ONE_WAY_MS[0])),
            ("SIM_LEG1", leg(ONE_WAY_MS[1])),
            ("RWM_DIAG", "1".to_string()),
            ("RWM_TEST_TS_SEQ", K.to_string()),
            ("RWM_TEST_TS_DROP", format!("first:{drops}")),
        ],
    })
}

/// Runs one cell and asserts the per-flight bound. Returns the number of
/// packet-threshold fires judged on a resend flight of k.
fn cell(hint: &'static str, drops: u64, port: u16) -> usize {
    let r = scenario(hint, drops, port);
    let tag = format!(" seq={K} ");
    let ks: Vec<&str> = r.log.lines().filter(|l| l.starts_with("[TSEAM] ") && l.contains(&tag)).collect();
    let is = |l: &str, ev: &str| raw_field(l, "ev=") == Some(ev);
    // (t, path) of each flight of k; (t, dropped) of each wire send of k.
    let flights: Vec<(u64, u32)> = ks.iter().filter(|l| is(l, "flight")).map(|l| (num(l, "t_us="), num(l, "path=") as u32)).collect();
    let sends: Vec<(u64, bool)> = ks.iter().filter(|l| is(l, "send")).map(|l| (num(l, "t_us="), raw_field(l, "dropped=") == Some("1"))).collect();
    let pt_resend = ks.iter().filter(|l| is(l, "judge") && raw_field(l, "pt=") == Some("1") && raw_field(l, "resend=") == Some("1")).count();
    // The law's own-path threshold for each flight, read off the judge events
    // between it and the next flight (0: never judged).
    let judged: Vec<(u64, u64)> = ks.iter().filter(|l| is(l, "judge")).map(|l| (num(l, "t_us="), num(l, "thr_us="))).collect();
    let reported: Vec<u64> = ks.iter().filter(|l| is(l, "reported")).map(|l| num(l, "t_us=")).collect();
    let thr = |a: u64, b: u64| judged.iter().filter(|j| j.0 > a && j.0 <= b).map(|j| j.1).max().unwrap_or(0);
    let told = |a: u64| reported.iter().find(|&&t| t >= a).map_or(0, |t| t - a);
    let gaps: Vec<(u32, u64, u64)> = flights
        .windows(2)
        .map(|w| (w[0].1, w[1].0 - w[0].0, thr(w[0].0, w[1].0).max(told(w[0].0)) + SLACK_US))
        .collect();
    // The release witness: the largest cumulative `rsf=` over the [DIAG] lines (the sender's; the receiver's lines read 0) (packet-threshold firings on a resend flight)
    // counts at least the firings judged on k's resends.
    let rsf = r.log.lines().filter(|l| l.starts_with("[DIAG] ")).filter_map(|l| raw_field(l, "rsf=")).filter_map(|v| numeric_prefix(v).parse::<u64>().ok()).max();
    let diag_ticks: Vec<(Option<&str>, Option<&str>)> = r.log.lines().filter(|l| l.starts_with("[DIAG] ")).map(|l| (raw_field(l, "fast="), raw_field(l, "rsf="))).collect();
    println!("[resend-rules] diag (fast, rsf) per tick: {diag_ticks:?}");
    assert!(rsf.is_some(), "no [DIAG] line carries rsf=");
    assert!(rsf.unwrap_or(0) >= pt_resend as u64, "rsf={rsf:?} counts fewer resend firings than the {pt_resend} judged on k");
    println!(
        "[resend-rules] hint={hint} drops={drops} rsf={rsf:?} outcome={} flights={flights:?} sends={sends:?} (lost path, gap us, bound us)={gaps:?} pt_resend={pt_resend}",
        r.outcome
    );
    assert_eq!(r.outcome, "client_ok", "the transfer did not complete");
    assert!(ks.iter().any(|l| is(l, "fill")), "the receiver never got k");
    // Every swallowed send belongs to a flight that must be followed by another. Sends of k
    // at one instant are one flight: at Realtime the source send carries a duplicate copy on
    // the other path (ledger S08, node rate-hint-dup-send), and the seam counts both copies.
    let lost = sends.iter().filter(|s| s.1).count();
    assert_eq!(lost as u64, drops, "the seam swallowed {lost} sends of k, expected {drops}");
    let mut times: Vec<u64> = sends.iter().map(|s| s.0).collect();
    times.dedup();
    assert_eq!(times.len(), flights.len(), "a send instant of k with no flight record (or the reverse)");
    let lost_flights = times.iter().filter(|&&t| sends.iter().filter(|s| s.0 == t).all(|s| s.1)).count();
    assert!(flights.len() > lost_flights, "k was not resent after its last swallowed flight: {flights:?}");
    for (i, &(path, gap, bound)) in gaps.iter().take(lost_flights).enumerate() {
        let kind = if i == 0 { "the original" } else { "resend" };
        assert!(thr(flights[i].0, flights[i + 1].0) > 0, "flight {i} ({kind}) of k was never judged by the per-path law");
        assert!(
            gap <= bound,
            "flight {i} ({kind}) of k on path {path} was lost and k's next flight left {gap} us later; the bound of an original on that path (max(its time threshold, first report) + slack) is {bound} us"
        );
    }
    pt_resend
}

/// Also the packet threshold's "executes" witness: the packet threshold judges
/// a resend flight of k lost (one per cell here). The rule reads no hint.
#[test]
fn a_lost_resend_is_redetected_like_an_original_auto() {
    let pt: usize = [2, 3].iter().enumerate().map(|(i, &d)| cell("auto", d, 47_900 + 4 * i as u16)).sum();
    println!("[resend-rules] auto pt_resend={pt}");
    assert!(pt > 0, "the packet threshold never judged a resend flight of k lost: the channel does not execute for resends");
}

/// The per-flight bound at Realtime. The witness moved to the Auto cell with
/// the one symbol size (paper §5.10): at Realtime the resends of k now leave on
/// the slow leg (path 1) and the time threshold judges them before the packet
/// threshold does (pt_resend = 0); why placement moved them there is not
/// established (node rate-hint-symbol-size). The bound holds on every lost
/// flight either way.
#[test]
fn a_lost_resend_is_redetected_like_an_original_realtime() {
    let pt: usize = [2, 3].iter().enumerate().map(|(i, &d)| cell("realtime", d, 47_920 + 4 * i as u16)).sum();
    println!("[resend-rules] realtime pt_resend={pt}");
}
