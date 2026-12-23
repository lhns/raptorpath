//! Jitter-tolerant cap screen (scratch, cap-law-screen, never merged; rule: scratchpad release/cap-law.md).
//! Ported from rhat-screen 12954c1f. Arms per cell: base (uncapped), jcap (`RWM_WD_JCAP=1`), p70 (uncapped,
//! the app paced to 70 % of the link: the regime witness). Readings are over the FIXED window t >= 5 s
//! (`S0F`); the own-first-ProbeRtt-exit window rides beside it (`S0E`).
//! `S0=1` runs it; `S0_ONLY=a,b` selects cells by name, `S0_SEEDS=1,2,3`, `S0_ARMS=0,1`.
mod sim_support;
use sim_support::{run, ChildRun, Scenario};

#[test]
fn child() {
    sim_support::child();
}

const C2: &str = "100,5,3,0.0253,1500000,2";
const C8_0: &str = "100,2,6,0.0253,1250000,6.3";
const C8_1: &str = "20,15,10,0.0476,1250000,3.5";
const MB: usize = 1_000_000;

struct Cell {
    name: String,
    hint: &'static str,
    paths: u16,
    bytes: usize,
    legs: Vec<&'static str>,
}

fn rate_of(leg: &str) -> f64 {
    leg.split(',').next().unwrap().parse::<f64>().unwrap() * 1e6
}

fn field(s: &str, key: &str) -> Option<f64> {
    let i = s.find(key)? + key.len();
    let v: String = s[i..].chars().take_while(|c| c.is_ascii_digit() || *c == '.' || *c == '-').collect();
    v.parse().ok()
}

fn tick(line: &str, tag: &str) -> Option<f64> {
    line.strip_prefix(tag)?.strip_prefix(" t=")?.split('s').next()?.parse().ok()
}

fn med(mut v: Vec<f64>) -> f64 {
    v.retain(|x| x.is_finite());
    if v.is_empty() {
        return f64::NAN;
    }
    v.sort_by(|a, b| a.total_cmp(b));
    v[v.len() / 2]
}

#[derive(Default, Debug)]
struct Out {
    outcome: String,
    virt_s: f64,
    t_exit: f64,
    own_exit: f64,
    end_s: f64,
    good_mbit: f64,
    good_frac: f64,
    bhat_l: f64,
    w_bdp: f64,
    r0_m: f64,
    mu: f64,
    q_ms: f64,
    q_kb: f64,
    cap_bind: f64,
    /// R-hat / m-hat (median over path-ticks with R-hat), cap-law-2.
    rh_m: f64,
    exits: usize,
}

fn read(r: &ChildRun, cell: &Cell, port: u16, force: Option<f64>) -> Out {
    if let Some(d) = std::env::var_os("S0_DUMP") {
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(std::path::Path::new(&d).join(format!("{}-{}.log", cell.name, port)), &r.log).unwrap();
    }
    let l_total: f64 = cell.legs.iter().map(|l| rate_of(l)).sum();
    let mut data = true;
    let mut prev_cum = 0.0;
    let mut end_s = 0.0;
    // per tick: (t, per-path blocks)
    let mut qcc: Vec<(f64, Vec<[f64; 8]>)> = vec![]; // qm_is_R, qrt, qsr, qbw, qw, qcap, _, _
    for ln in r.log.lines() {
        if let Some(t) = tick(ln, "[DIAG]") {
            if let Some(i) = ln.find(" cum=") {
                let v: Vec<f64> = ln[i + 5..].split([' ', '/']).take(2).filter_map(|x| x.parse().ok()).collect();
                if v.len() == 2 {
                    data = v[0] >= prev_cum;
                    if data {
                        if v[0] > prev_cum {
                            end_s = t;
                        }
                        prev_cum = v[0];
                    }
                }
            }
        } else if let Some(t) = tick(ln, "[QCC]") {
            if !data {
                continue;
            }
            let mut blocks = vec![];
            for b in ln.split(" p").skip(1) {
                let Some(qm) = b.split("qm=").nth(1).and_then(|s| s.chars().next()) else { continue };
                blocks.push([
                    if qm == 'R' { 1.0 } else { 0.0 },
                    field(b, " qrt_us=").unwrap_or(f64::NAN),
                    field(b, " qsr_us=").unwrap_or(f64::NAN),
                    field(b, " qbw=").unwrap_or(f64::NAN),
                    field(b, " qw=").unwrap_or(f64::NAN),
                    field(b, " qcap=").unwrap_or(f64::NAN),
                    field(b, " qrus=").unwrap_or(0.0),
                    field(b, " qrh=").unwrap_or(0.0),
                ]);
            }
            qcc.push((t, blocks));
        }
    }
    // First ProbeRtt exit on any path: R then not R.
    let mut t_exit = f64::NAN;
    let mut exits = 0;
    for i in 1..qcc.len() {
        for (p, b) in qcc[i].1.iter().enumerate() {
            if let Some(pb) = qcc[i - 1].1.get(p) {
                if (pb[0] == 1.0 && b[0] == 0.0) || b[6] > pb[6] {
                    exits += 1;
                    if t_exit.is_nan() {
                        t_exit = qcc[i].0;
                    }
                }
            }
        }
    }
    let own_exit = t_exit;
    if let Some(f) = force {
        t_exit = f;
    }
    let mut o = Out { own_exit, outcome: r.outcome.clone(), virt_s: r.virt_s, t_exit, end_s, exits, ..Default::default() };
    if t_exit.is_nan() {
        return o;
    }
    let win: Vec<&(f64, Vec<[f64; 8]>)> = qcc.iter().filter(|(t, _)| *t >= t_exit && *t <= end_s).collect();
    let mut bl = vec![];
    let mut wb = vec![];
    let mut r0 = vec![];
    let mut mu = vec![];
    let mut capb = vec![];
    let mut rh = vec![];
    for (_, bs) in &win {
        let (mut sum_bw, mut sum_w, mut sum_bdp) = (0.0, 0.0, 0.0);
        for b in bs {
            let (rt, sr, bw, w, cap) = (b[1], b[2], b[3], b[4], b[5]);
            sum_bw += bw;
            sum_w += w;
            sum_bdp += bw * rt / 1e6;
            if rt > 0.0 && sr > 0.0 && bw > 0.0 {
                r0.push(sr / rt);
                let wmin = cap - 1.25 * bw * rt / 1e6;
                mu.push((1.25 * rt / 1e6 + wmin / bw) / (sr / 1e6));
            }
            if b[7] > 0.0 && rt > 0.0 {
                rh.push(b[7] / rt);
            }
            if cap > 0.0 {
                capb.push(if w >= cap - 1.0 { 1.0 } else { 0.0 });
            }
        }
        bl.push(sum_bw * 8.0 / l_total);
        wb.push(sum_w / sum_bdp);
    }
    o.bhat_l = med(bl);
    o.w_bdp = med(wb);
    o.r0_m = med(r0);
    o.mu = med(mu);
    o.cap_bind = capb.iter().sum::<f64>() / capb.len().max(1) as f64;
    o.rh_m = med(rh);
    // Trace: virtual time of the first c>s TX approximates the diag clock's zero.
    let mut t0_off = f64::NAN;
    let mut ok_bytes = 0.0;
    let nl = cell.legs.len();
    let mut next_free = vec![0f64; nl];
    let mut qsum = vec![0f64; nl];
    let mut qn = vec![0f64; nl];
    for l in r.trace.lines() {
        let w: Vec<&str> = l.split(' ').collect();
        if w.len() < 7 || w[1] != "TX" || w[2] != "c>s" {
            continue;
        }
        let tus: f64 = w[0].parse().unwrap_or(0.0);
        if t0_off.is_nan() {
            t0_off = tus / 1e6;
        }
        let ts = tus / 1e6 - t0_off;
        let Some(leg) = (0..nl).find(|&i| w[3].ends_with(&format!(">{}", port + i as u16))) else { continue };
        let len: f64 = w[5].strip_prefix("len=").and_then(|x| x.parse().ok()).unwrap_or(0.0);
        let rate = rate_of(cell.legs[leg]);
        let ok = w[6] == "ok";
        if ok {
            let backlog = (next_free[leg] - ts).max(0.0);
            next_free[leg] = next_free[leg].max(ts) + len * 8.0 / rate;
            if ts >= t_exit && ts <= end_s {
                ok_bytes += len;
                qsum[leg] += backlog;
                qn[leg] += 1.0;
            }
        }
    }
    let span = (end_s - t_exit).max(1e-9);
    o.good_mbit = ok_bytes * 8.0 / span / 1e6;
    o.good_frac = ok_bytes * 8.0 / span / l_total;
    // wire queue: packet-weighted mean backlog over all legs
    let qs: f64 = qsum.iter().sum();
    let qc: f64 = qn.iter().sum();
    o.q_ms = qs / qc.max(1.0) * 1e3;
    let qkb: f64 = (0..nl).map(|i| qsum[i] / qn[i].max(1.0) * rate_of(cell.legs[i]) / 8.0 / 1e3).sum::<f64>() / nl as f64;
    o.q_kb = qkb;
    o
}

#[test]
fn s0_screen() {
    if std::env::var_os("S0").is_none() {
        return;
    }
    let only = std::env::var("S0_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("S0_SEEDS").unwrap_or("1,2,3".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let mut cells = vec![];
    for hint in ["auto", "realtime"] {
        cells.push(Cell { name: format!("c2_{hint}_n1"), hint, paths: 1, bytes: 400 * MB, legs: vec![C2] });
        cells.push(Cell { name: format!("c2_{hint}_n2"), hint, paths: 2, bytes: 700 * MB, legs: vec![C2, C2] });
    }
    cells.push(Cell { name: "c8_auto_n2".into(), hint: "auto", paths: 2, bytes: 400 * MB, legs: vec![C8_0, C8_1] });
    let mut jobs = vec![];
    let mut port = 48_000u16;
    for c in &cells {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == c.name)) {
            continue;
        }
        for &seed in &seeds {
            // arm 3 (cap-law-2): jcap2, `RWM_WD_JCAP2=1`.
            // arm 4 (cap-law-3): jcap3, `RWM_WD_JCAP3=1`.
            // arm 5 (lowdelay): jcap4, `RWM_WD_JCAP4=1`.
            // arm 6 (lowdelay): jcap5, `RWM_WD_JCAP5=1`.
            for arm in 0u8..7 {
                if std::env::var("S0_ARMS").is_ok_and(|v| !v.split(',').any(|x| x == arm.to_string())) {
                    continue;
                }
                port += 10;
                jobs.push((c, seed, arm, port));
            }
        }
    }
    let results: Vec<_> = std::thread::scope(|s| {
        let hs: Vec<_> = jobs
            .chunks(jobs.len().div_ceil(std::env::var("S0_PAR").ok().and_then(|v| v.parse().ok()).unwrap_or(8)).max(1))
            .map(|ch| {
                s.spawn(move || {
                    ch.iter()
                        .map(|&(c, seed, arm, port)| {
                            let mut env: Vec<(&'static str, String)> = vec![("SIM_WALL_S", "3000".into()), ("RWM_WD_JCAP", ((arm == 1) as u8).to_string()), ("RWM_WD_JCAP2", ((arm == 3) as u8).to_string()), ("RWM_WD_JCAP3", ((arm == 4) as u8).to_string()), ("RWM_WD_JCAP4", ((arm == 5) as u8).to_string()), ("RWM_WD_JCAP5", ((arm == 6) as u8).to_string())];
                            if arm == 2 {
                                // 70 % of the base arm's own app rate (Step 0 log, cap=0 `app=`): the app rate is
                                // what SIM_PACE_MBIT feeds, and its share of the wire differs per hint (repair).
                                let base_app = match c.name.as_str() {
                                    "c2_auto_n1" => 92.4,
                                    "c2_auto_n2" => 185.3,
                                    "c2_realtime_n1" => 75.7,
                                    "c2_realtime_n2" => 83.2,
                                    _ => 111.0,
                                };
                                env.push(("SIM_PACE_MBIT", format!("{}", 0.7 * base_app)));
                            }
                            for (i, l) in c.legs.iter().enumerate() {
                                env.push((if i == 0 { "SIM_LEG0" } else { "SIM_LEG1" }, l.to_string()));
                            }
                            let sc = Scenario { seed, paths: c.paths, bytes: c.bytes, hint: c.hint, reliable: Some(true), loss: 0.0, jitter_ms: 0, limit_s: 120, port, env };
                            let r = std::panic::catch_unwind(|| run(&sc));
                            (c, seed, arm, port, r.ok())
                        })
                        .collect::<Vec<_>>()
                })
            })
            .collect();
        hs.into_iter().flat_map(|h| h.join().unwrap()).collect()
    });
    for (c, seed, arm, port, r) in &results {
        let n = &c.name;
        let an = ["base", "jcap", "p70", "jcap2", "jcap3", "jcap4", "jcap5"][*arm as usize];
        let Some(r) = r else {
            println!("S0 {n} seed={seed} arm={an} CHILD FAILED");
            continue;
        };
        for (tag, force) in [("S0F", Some(5.0)), ("S0E", None)] {
            let o = read(r, c, *port, force);
            if tag == "S0E" && o.exits == 0 {
                println!("S0E {n} seed={seed} arm={an} outcome={} virt={:.1} exits=0 (no own ProbeRtt exit: unscored)", o.outcome, o.virt_s);
                continue;
            }
            println!(
                "{tag} {n} seed={seed} arm={an} outcome={} virt={:.1} exits={} own_exit={:.1} win_from={:.1} end={:.1} good={:.2}Mbit({:.3}L) bhat/L={:.3} W/BDP={:.3} R0/m={:.3} mu={:.3} wireq={:.1}ms/{:.0}KB capbind={:.2} rh/m={:.3}",
                o.outcome, o.virt_s, o.exits, o.own_exit, o.t_exit, o.end_s, o.good_mbit, o.good_frac, o.bhat_l, o.w_bdp, o.r0_m, o.mu, o.q_ms, o.q_kb, o.cap_bind, o.rh_m
            );
        }
    }
}
