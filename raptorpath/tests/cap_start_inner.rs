//! cap-law-3 screen (never merged): the closed-loop start. A CUBIC bulk flow with Linux HyStart starts after a
//! pre-phase (`p24`: a 40 kB/s trickle for 24 s; `r1`: nothing) through the real engine, per hint x kind x link x
//! arm (base, jcap2, jcap3) x seed. One `CS` line per run: flow 0's in-order bytes after 1/3/10 s, its HyStart exit,
//! and the client controller's `[QCC]` reading of path 0 around the start (`sim_support/inner.rs` header).
//!
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test --release -p raptorpath --features sim,test-seams --test
//! cap_start_inner -- --ignored --nocapture`. `CS_SEEDS=361,362`, `CS_ONLY=<substr of the cell name>`,
//! `CS_ARMS=base,jcap2`, `CS_HINTS=realtime,auto`, `CS_PAR=n`, `CS_OUT=dir` keeps every child log.
//! Links: S 20 Mbit/s 20 ms loss 0.005 + 10 Mbit/s 40 ms loss 0.01; J the same with 8 ms jitter.

mod sim_support;
use sim_support::{run, Scenario};
use std::collections::HashMap;

#[test]
fn child() {
    sim_support::child();
}

const PRE_S: u64 = 24;
const BULK_S: u64 = 12;
/// The engine starts this long before the inner clock's t = 0 (`WARMUP` in inner.rs): `[QCC] t=` = this + inner t.
const WARMUP_S: f64 = 3.0;

fn legs(link: &str) -> [String; 2] {
    let j = if link == "J" { 8 } else { 0 };
    [format!("20,20,{j},0.005,1196000"), format!("10,40,{j},0.01,1196000")]
}

fn tok<'a>(l: &'a str, k: &str) -> Option<&'a str> {
    l.split(' ').find_map(|t| t.strip_prefix(k))
}

/// The data sender's `[QCC]` lines: (t s, p0 qbw, qcap, qth). Both engines print `[QCC]` (the receiver's
/// ACK sender too, at a similar load in the pre-phase) with no side marker, two lines per 250 ms tick, one
/// from each engine. A tick's two consecutive lines (their `t=` labels within 0.2 s) are told apart by the
/// preceding `[DIAG]`'s `cum=` first field, a per-engine counter: the larger is the client's (the data direction
/// carries the loss, so its `retx` is the larger as well, which is checked on the last pair).
/// Returns (rows, whether the last pair agrees on `retx`).
fn qcc(log: &str) -> (Vec<(f64, u64, u64, u64, u64, u64)>, bool) {
    let mut diag = (0u64, 0u64);
    // (cum1, retx, t, qbw, qcap, qth) per [QCC] line, with the [DIAG] line before it.
    let mut lines: Vec<(u64, u64, f64, u64, u64, u64, u64, u64)> = vec![];
    for l in log.lines() {
        if l.starts_with("[DIAG] ") {
            let c = tok(l, "cum=").and_then(|v| v.split('/').next()?.parse().ok()).unwrap_or(0);
            diag = (c, tok(l, "retx=").and_then(|v| v.parse().ok()).unwrap_or(0));
        } else if l.starts_with("[QCC] ") {
            let t = tok(l, "t=").and_then(|v| v.trim_end_matches('s').parse().ok()).unwrap_or(0.0);
            let p0 = l.split(" p1:").next().unwrap_or(l);
            let g = |k: &str| tok(p0, k).and_then(|v| v.parse::<u64>().ok()).unwrap_or(0);
            let ph = tok(p0, "qj4=").and_then(|v| v.split('/').nth(4)?.parse().ok()).unwrap_or(0);
            // φ is a measurement only with R̄_d present (qj4's 4th field); else it reads 0 here.
            let rd: u64 = tok(p0, "qj4=").and_then(|v| v.split('/').nth(3)?.parse().ok()).unwrap_or(0);
            lines.push((diag.0, diag.1, t, g("qbw="), g("qcap="), g("qth="), if rd > 0 { ph } else { 0 }, g("qrh=")));
        }
    }
    let mut rows = vec![];
    let mut agree = true;
    let mut i = 0;
    while i + 1 < lines.len() {
        let (a, b) = (lines[i], lines[i + 1]);
        if (a.2 - b.2).abs() > 0.2 {
            i += 1;
            continue;
        }
        let (lo, hi) = if (a.0, a.1) <= (b.0, b.1) { (a, b) } else { (b, a) };
        rows.push((hi.2, hi.3, hi.4, hi.5, hi.6, hi.7));
        agree = hi.1 >= lo.1;
        i += 2;
    }
    (rows, agree)
}

#[test]
#[ignore = "cap-law-3 screen: prints CS lines"]
fn cap_start_inner() {
    let seeds: Vec<u64> = std::env::var("CS_SEEDS").unwrap_or("361,362".into()).split(',').map(|v| v.parse().unwrap()).collect();
    let only = std::env::var("CS_ONLY").ok();
    let list = |k: &str, d: &str| -> Vec<String> { std::env::var(k).unwrap_or(d.into()).split(',').map(String::from).collect() };
    let (arms, hints) = (list("CS_ARMS", "base,jcap2,jcap3"), list("CS_HINTS", "realtime,auto"));
    let mut jobs: Vec<(&'static str, &'static str, &'static str, &'static str, u64)> = vec![];
    for hint in ["realtime", "auto"] {
        for kind in ["p24", "r1", "w24"] {
            for link in ["S", "J"] {
                for arm in ["base", "jcap2", "jcap3", "jcap4", "jcap5"] {
                    for &seed in &seeds {
                        let name = format!("{hint}-{kind}-{link}-{arm}-{seed}");
                        if hints.iter().any(|h| h == hint) && arms.iter().any(|a| a == arm) && only.as_deref().is_none_or(|o| name.contains(o)) {
                            jobs.push((hint, kind, link, arm, seed));
                        }
                    }
                }
            }
        }
    }
    let par: usize = std::env::var("CS_PAR").ok().and_then(|v| v.parse().ok()).unwrap_or(4);
    let out_dir = std::env::var_os("CS_OUT").map(std::path::PathBuf::from);
    if let Some(d) = &out_dir {
        std::fs::create_dir_all(d).unwrap();
    }
    let next = std::sync::atomic::AtomicUsize::new(0);
    let lines = std::sync::Mutex::new(vec![]);
    std::thread::scope(|sc| {
        for _ in 0..par.min(jobs.len()) {
            sc.spawn(|| loop {
                let i = next.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                let Some(&(hint, kind, link, arm, seed)) = jobs.get(i) else { return };
                let [l0, l1] = legs(link);
                let mut env: Vec<(&'static str, String)> = vec![
                    ("SIM_INNER", "cubic".into()),
                    ("SIM_LEG0", l0),
                    ("SIM_LEG1", l1),
                    ("SIM_WALL_S", "3000".into()),
                    ("SIM_REV_X", "4".into()),
                    ("SIM_INNER_HYSTART", "1".into()),
                    ("SIM_INNER_PLEN", if hint == "realtime" { "508" } else { "1196" }.into()),
                    ("SIM_INNER_PRE", kind.into()),
                    ("SIM_INNER_PRE_S", PRE_S.to_string()),
                    // The inner run ends at 2.5 + SIM_INNER_S: the pre-phase, the bulk and a second of slack.
                    ("SIM_INNER_S", (PRE_S + BULK_S + 1).to_string()),
                    ("SIM_INNER_SCORE_S", "1".into()),
                    ("RWM_WD_JCAP2", ((arm == "jcap2") as u8).to_string()),
                    ("RWM_WD_JCAP3", ((arm == "jcap3") as u8).to_string()),
                    ("RWM_WD_JCAP4", ((arm == "jcap4") as u8).to_string()),
                    ("RWM_WD_JCAP5", ((arm == "jcap5") as u8).to_string()),
                ];
                env.shrink_to_fit();
                let sc = Scenario { seed, paths: 2, bytes: 0, hint, reliable: None, loss: 0.0, jitter_ms: 0, limit_s: 120, port: 51_000 + 10 * i as u16, env };
                let t0 = std::time::Instant::now();
                let r = run(&sc);
                let wall = t0.elapsed().as_secs_f64();
                if let Some(d) = &out_dir {
                    std::fs::write(d.join(format!("{hint}-{kind}-{link}-{arm}-{seed}.log")), &r.log).unwrap();
                }
                let m: HashMap<String, String> = r
                    .log
                    .lines()
                    .find_map(|l| l.find("[INSTART] ").map(|i| &l[i..]))
                    .map(|l| l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect())
                    .unwrap_or_default();
                let g = |k: &str| m.get(k).cloned().unwrap_or("na".into());
                // [QCC] around the start (the data sender's stream, see `qcc`).
                let (q, id_ok) = qcc(&r.log);
                let t_start: f64 = WARMUP_S + g("start_rel_s").parse().unwrap_or(f64::NAN);
                let pre = q.iter().filter(|x| x.0 <= t_start + 1e-9).last();
                let post: Vec<_> = q.iter().filter(|x| x.0 > t_start && x.0 <= t_start + 0.5 + 1e-9).collect();
                let th1 = if post.is_empty() { f64::NAN } else { post.iter().filter(|x| x.3 >= 1000).count() as f64 / post.len() as f64 };
                let ph1 = if post.is_empty() { f64::NAN } else { post.iter().map(|x| x.4 as f64 / 1000.0).sum::<f64>() / post.len() as f64 };
                let (pb, pc, pt, pp, prh) = pre.map_or((0, 0, 0, 0, 0), |x| (x.1, x.2, x.3, x.4, x.5));
                // the cap over the first 500 ms after the start (p0, bytes; max of the ticks)
                let cap500 = post.iter().map(|x| x.2).max().unwrap_or(0);
                let line = format!(
                    "CS hint={hint} kind={kind} link={link} arm={arm} seed={seed} b1={} b3={} b10={} exit_cwnd={} exit_det={} exit_ms={} cwnd1s={} ssthresh1s={} f1_exit={} p0_qbw={pb} p0_qcap={pc} p0_qth={pt} p0_qrh={prh} p0_qph={pp} ph1_mean500={ph1:.2} p0_cap500max={cap500} th1_share500={th1:.2} n_qcc_post500={} qcc_id={} badlen={} wall_s={wall:.1}",
                    g("b1"), g("b3"), g("b10"), g("exit_cwnd"), g("exit_det"), g("exit_ms"), g("cwnd1s"), g("ssthresh1s"), g("f1_exit"), post.len(), if id_ok { "ok" } else { "CHECK" }, g("badlen")
                );
                println!("{line}");
                lines.lock().unwrap().push(line);
            });
        }
    });
    println!("CS done runs={}", lines.lock().unwrap().len());
}
