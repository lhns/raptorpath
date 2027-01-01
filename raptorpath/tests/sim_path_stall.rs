//! The path-failure stall (0.3.0 soak, Realtime leg, clause 2): a light flow's longest delivery gap across a
//! single-path outage. The soak's legs (`SIM_LEG0/1`, as in `intake_law_closed_loop.rs`), the inner CUBIC download,
//! the 1 Mbit/s flow and the 20 ms UDP probe (`sim_support/inner.rs`), both ends resolved as the tunnel
//! (`SIM_TUNNEL`: the hint's named λ and H). Leg 0 goes dark both ways for 20 s; `[INGAP]` reads the probe's
//! longest echo gap inside the outage. Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_path_stall`.

mod sim_support;
use sim_support::{run, Scenario};
use std::collections::HashMap;

#[test]
fn child() {
    sim_support::child();
}

/// One child at a time per port (the scratch dir is named by port).
static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

const LEG0: &str = "20,21,1,0.005,1196000";
const LEG1: &str = "10,43,1,0.01,1196000";
/// The outage in sim seconds (network install) and the same span in bulk seconds (`inner.rs`: the bulk starts
/// WARMUP + BULK_AT_S = 5.5 s after the client starts, which is 20 ms after the install).
const OUT_AT_S: f64 = 21.0;
const OUT_S: f64 = 20.0;
const WIN: (f64, f64) = (15.0, 35.0);

fn kv(log: &str, tag: &str) -> HashMap<String, String> {
    let l = log.lines().find_map(|l| l.find(tag).map(|i| &l[i..])).unwrap_or_else(|| panic!("no {tag} line:\n{log}"));
    l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect()
}

fn cell(hint: &'static str, seed: u64, port: u16, extra: &[(&'static str, &str)]) -> (HashMap<String, String>, String) {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let mut env = vec![
        ("SIM_INNER", "cubic".to_string()),
        ("SIM_LEG0", LEG0.to_string()),
        ("SIM_LEG1", LEG1.to_string()),
        ("SIM_WALL_S", "3000".to_string()),
        ("SIM_REV_X", "4".to_string()),
        ("SIM_INNER_S", "45".to_string()),
        ("SIM_INNER_WIN", format!("{},{}", WIN.0, WIN.1)),
        ("SIM_BLACKOUT0", format!("both;{OUT_AT_S};{OUT_S}")),
        ("SIM_TUNNEL", "1".to_string()),
    ];
    env.extend(extra.iter().map(|(k, v)| (*k, v.to_string())));
    let r = run(&Scenario { seed, paths: 2, bytes: 0, hint, loss: 0.0, jitter_ms: 0, limit_s: 80, port, env });
    if std::env::var_os("STALL_LOG").is_some() {
        println!("{}", r.log);
    }
    if std::env::var_os("STALL_TRACE").is_some() {
        // Leg 0's data datagrams (len > 200) per 100 ms of sim time across the outage, client-to-server and back.
        let (leg0, mut c2s, mut s2c) = (port.to_string(), std::collections::BTreeMap::new(), std::collections::BTreeMap::new());
        for l in r.trace.lines() {
            let t: Vec<&str> = l.split(' ').collect();
            if t.len() < 6 || t[1] != "TX" {
                continue;
            }
            let Some((src, dst)) = t[3].split_once('>') else { continue };
            let len: usize = t[5].trim_start_matches("len=").parse().unwrap_or(0);
            let us: u64 = t[0].parse().unwrap_or(0);
            let bin = us / 100_000;
            if len > 200 && (bin as f64) >= (OUT_AT_S - 1.0) * 10.0 && (bin as f64) < (OUT_AT_S + OUT_S) * 10.0 {
                if dst == leg0 {
                    *c2s.entry(bin).or_insert(0u32) += 1;
                } else if src == leg0 {
                    *s2c.entry(bin).or_insert(0u32) += 1;
                }
            }
        }
        let fmt = |m: &std::collections::BTreeMap<u64, u32>| m.iter().map(|(b, n)| format!("{:.1}:{n}", *b as f64 / 10.0 - 5.52)).collect::<Vec<_>>().join(",");
        println!("[STALLTX] leg0 c2s (bulk s:n) {}", fmt(&c2s));
        println!("[STALLTX] leg0 s2c (bulk s:n) {}", fmt(&s2c));
        println!("[STALLTX] giveups={} inactive={:?}", r.tseam("giveup").len(), r.log.lines().filter(|l| l.contains("marking inactive")).collect::<Vec<_>>());
        for l in r.log.lines().filter(|l| l.starts_with("[ETA] site=sender")) {
            println!("[STALLTX] {l}");
        }
    }
    let g = kv(&r.log, "[INGAP] ");
    let fnv = r.trace.bytes().fold(0xcbf29ce484222325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100000001b3));
    println!("[STALLCELL] hint={hint} seed={seed} trace={fnv:016x} {}", r.log.lines().find(|l| l.contains("[INGAP] ")).unwrap_or(""));
    (g, r.trace)
}

/// A measurement: the probe's gap and losses across the outage, Realtime and Auto.
#[test]
#[ignore = "a measurement: run explicitly"]
fn measure_the_probe_gap_across_a_single_path_outage() {
    let hints: Vec<&'static str> = match std::env::var("STALL_HINT").as_deref() {
        Ok("auto") => vec!["auto"],
        Ok("realtime") => vec!["realtime"],
        _ => vec!["realtime", "auto"],
    };
    let seeds: Vec<u64> = std::env::var("STALL_SEEDS").unwrap_or_else(|_| "1".into()).split(',').map(|v| v.parse().unwrap()).collect();
    // `STALL_ENV=K=V|K=V`: extra child env.
    let extra_s = std::env::var("STALL_ENV").unwrap_or_default();
    let extra: Vec<(&'static str, &str)> = extra_s
        .split('|')
        .filter_map(|kv| kv.split_once('='))
        .map(|(k, v)| (&*Box::leak(k.to_string().into_boxed_str()), v))
        .collect();
    for (i, h) in hints.into_iter().enumerate() {
        for &seed in &seeds {
            cell(h, seed, 52_100 + 4 * i as u16, &extra);
        }
    }
}

/// Diagnostics do not move the outage (path-stall.md, defect D1): the same Realtime outage cell with `RWM_DIAG`
/// on (as the soak and every VM row run it) and off sends the same datagrams at the same instants, byte for byte
/// in the link trace. On main the `[DIAG]` tick also ran the in-flight expiry sweep every 0.25 s on active legs, so
/// the dark leg's stalled-leg term (paper §5.7) reset eight times as often with diag on, and the 20 ms probe lost
/// 146-174 of 1 000 packets in the window against 42-47 with diag off (seeds 1-6).
#[test]
fn diag_does_not_move_the_outage_cell() {
    let (on, t_on) = cell("realtime", 1, 52_140, &[("RWM_DIAG", "1")]);
    let (off, t_off) = cell("realtime", 1, 52_140, &[("RWM_DIAG", "0")]);
    assert!(!t_on.is_empty() && t_on.lines().count() > 10_000, "no trace");
    let d = t_on.lines().zip(t_off.lines()).position(|(a, b)| a != b);
    assert!(
        d.is_none() && t_on.lines().count() == t_off.lines().count(),
        "the trace moves with RWM_DIAG (first differing line {d:?}); probe lost {} with diag on, {} off",
        on["lost"],
        off["lost"]
    );
}
