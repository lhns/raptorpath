//! T6 of the intake law's brief (ADR-0092): the engine EXECUTES the law (wiring, not control).
//!
//! One leg, a `memory_stack` client device, Auto; the source is an unresponsive Not-ECT feed at 2 x the leg's
//! rate for 3 s (`SIM_INNER=feed`), then a 15 s drain. The engine is the real one. Asserted from the engine's
//! own `[INTAKE]` lines: `src=stack`, `tgt_us` and `ivl_us` equal the law's formulas on the line's own `r_us`
//! and `lhat_us` (formula agreement, MEASUREMENT DISCIPLINE rule 1), the law bound (`drop > 0`, `ep > 0`), and
//! conservation: packets fed = delivered + intake drops + channel-full drops. The control, the same scenario on a
//! Blocking `memory` device, prints no `[INTAKE]` line at all (the gauge is a kernel-source reading) and loses
//! nothing.

mod sim_support;
use sim_support::{run, Scenario};
use std::collections::HashMap;

#[test]
fn child() {
    sim_support::child();
}

fn scenario(mode: &str, port: u16) -> Scenario {
    Scenario {
        seed: 1,
        paths: 1,
        bytes: 0,
        hint: "auto",
        reliable: None,
        loss: 0.0,
        jitter_ms: 0,
        limit_s: 60,
        port,
        env: vec![
            ("SIM_INNER", mode.to_string()),
            ("SIM_LEG0", "10,20,0,0,2000000".to_string()),
            ("SIM_FEED_MBIT", "20".to_string()),
            ("SIM_WALL_S", "600".to_string()),
        ],
    }
}

fn kv(line: &str) -> HashMap<String, String> {
    line.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect()
}

fn find<'a>(log: &'a str, tag: &str) -> &'a str {
    // libtest prefixes the first line a test prints with "test child ... ".
    log.lines().find_map(|l| l.find(tag).map(|i| &l[i..])).unwrap_or_else(|| panic!("no {tag} line:\n{log}"))
}

#[test]
fn the_engine_executes_the_intake_law_on_a_stack_source() {
    let (a, b) = std::thread::scope(|s| {
        let a = s.spawn(|| run(&scenario("feed", 50_500)));
        let b = s.spawn(|| run(&scenario("feed-blocking", 50_510)));
        (a.join().unwrap(), b.join().unwrap())
    });
    let lines: Vec<HashMap<String, String>> = a.log.lines().filter(|l| l.starts_with("[INTAKE] ")).map(kv).collect();
    assert!(lines.iter().any(|m| m.get("src").map(String::as_str) == Some("stack")), "no src=stack [INTAKE] line");
    let q = raptorpath::net::codel_setpoint_q(raptorpath_math::span_horizon_b(0.5)); // Auto: delta = 0.5, b = 1
    let mut checked = 0;
    for m in &lines {
        let g = |k: &str| m.get(k).and_then(|v| v.parse::<u64>().ok());
        let (Some(tgt), Some(ivl), Some(r), Some(l), Some(rmax)) = (g("tgt_us"), g("ivl_us"), g("r_us"), g("lhat_us"), g("rtp_max_us")) else { continue };
        assert_eq!(tgt, (q * r as f64).round() as u64, "tgt_us = q(delta) x r_us on {m:?}");
        assert_eq!(ivl, r + l, "ivl_us = r_us + lhat_us on {m:?}");
        assert_eq!(r, rmax, "one leg, none dead: r_us = rtp_max_us");
        checked += 1;
    }
    assert!(checked >= 5, "only {checked} lines carried the law's inputs");
    let last = lines.last().unwrap();
    let n = |k: &str| last[k].parse::<u64>().unwrap_or_else(|_| panic!("{k} in {last:?}"));
    assert!(n("drop") > 0, "the law dropped nothing: {last:?}");
    assert!(n("ep") > 0 && n("sig") > 0, "no dropping episode: {last:?}");
    // Conservation: fed = delivered + intake drops + channel-full drops.
    let f = kv(find(&a.log, "[FEED] "));
    let (taken, delivered, full): (u64, u64, u64) = (f["taken"].parse().unwrap(), f["delivered"].parse().unwrap(), f["chan_full"].parse().unwrap());
    let offered: u64 = f["offered"].parse().unwrap();
    assert_eq!(offered, taken + full, "the feed's own account");
    assert_eq!(taken, delivered + n("drop"), "conserved: taken {taken} = delivered {delivered} + intake drops {}", n("drop"));
    // The control: a Blocking device has no stamp, no gauge line and no law, and loses nothing.
    assert!(!b.log.lines().any(|l| l.starts_with("[INTAKE] ")), "a memory device printed an [INTAKE] line");
    let c = kv(find(&b.log, "[FEED] "));
    assert_eq!(c["mode"], "blocking");
    assert_eq!(c["taken"], c["delivered"], "the control lost packets: {c:?}");
}
