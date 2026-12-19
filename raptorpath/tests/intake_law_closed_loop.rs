//! The closed-loop control test: T5 of the intake law's brief (ADR-0092), extended for the entrance limiter
//! (paper §6.9, `docs/derivations/entrance-limiter-impl.md` §2.2). The harness, with NO law on main.
//!
//! Three inner flows (`sim_support/inner.rs`) through the REAL engine in the deterministic sim: a CUBIC bulk flow
//! (RFC 9438, ACK-clocked and unpaced, as Linux behind a qdisc), a CUBIC flow application-limited at 1 Mbit/s,
//! and a sparse UDP probe (64 B every 20 ms). Real TCP headers with timestamps; the ACKs travel back THROUGH the
//! tunnel (server feed to client egress). The client is on `TunInterface::memory_stack` (a stamped kernel-device
//! intake), the server on a `memory` device. Two bbr_rs legs with loss, delays that are not multiples of the 5 ms
//! turn, 1 ms jitter. The 60 ms outside delay sits on the receiver side, or (cell `:src`) on the source side, as
//! the review's MF3 asks. The readings are the test's own, so they also fail on today's intake:
//!
//! * (A) delay: the probe's RTT p50 <= base50 + 50 ms, p95 <= base95 + 100 ms.
//! * (B) goodput: the bulk flow's in-order rate >= 0.89 x main's ratio x C_sim (the same legs, an unresponsive
//!   feed at 2x their sum on a Blocking device).
//! * (C) isolation: the 1 Mbit/s flow gets >= 0.98 of its rate and RTT p50 <= base50 + 50 ms.
//!
//! Every reading is printed (`[T5]` lines) so the run doubles as a measurement: inner RTT p50/p95 against the
//! idle probe, goodput against capacity, the intake sojourn and the residual (the RTT minus the intake's
//! sojourn, the review's MF1: delay outside the intake).
//!
//! Ignored in CI because it is red on main by design. Run explicitly:
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test
//! intake_law_closed_loop -- --ignored --nocapture`
//! `T5_ONLY=auto:1,bulk:1,auto:2:src` picks cells (hint:seed[:place]); `T5_ENV=K=V,K=V` adds env to every run
//! (`ENTR_*` seams, `SIM_REV_X`); `T5_PAR=n` bounds the parallel children; `T5_OUT=dir` keeps the logs.

mod sim_support;
use sim_support::{run, ChildRun, Scenario};
use std::collections::HashMap;

#[test]
fn child() {
    sim_support::child();
}

/// The configured legs' RTprop on the slow leg (2 x 43 ms), the law's R on the configured legs.
const R_CFG_US: f64 = 86_000.0;
const LEG0: &str = "20,21,1,0.005,1196000";
const LEG1: &str = "10,43,1,0.01,1196000";

struct Row {
    hint: &'static str,
    seed: u64,
    place: &'static str,
    cubic: ChildRun,
    cap: String,
}

/// Main's bulk goodput over C_sim on this harness (the bar (B) is 0.89 of it): 0.957-0.958 on the three Auto seeds (it read 1.02 before the ACKs crossed the tunnel).
const MAIN_RATIO: f64 = 0.958;

fn kv(log: &str, tag: &str) -> HashMap<String, String> {
    // libtest prefixes the first line a test prints with "test child ... ".
    let l = log.lines().find_map(|l| l.find(tag).map(|i| &l[i..])).unwrap_or_else(|| panic!("no {tag} line:\n{log}"));
    l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect()
}

fn f(m: &HashMap<String, String>, k: &str) -> f64 {
    m.get(k).and_then(|v| v.parse().ok()).unwrap_or_else(|| panic!("no {k} in {m:?}"))
}

fn scenario(hint: &'static str, seed: u64, mode: &str, place: &str, port: u16) -> Scenario {
    Scenario {
        seed,
        paths: 2,
        bytes: 0,
        hint,
        reliable: None,
        loss: 0.0,
        jitter_ms: 0,
        limit_s: 190,
        port,
        env: vec![
            ("SIM_INNER", mode.to_string()),
            // `T5_LEG0` / `T5_LEG1` override the legs (their values hold commas, which `T5_ENV` cannot carry).
            ("SIM_LEG0", std::env::var("T5_LEG0").unwrap_or_else(|_| LEG0.to_string())),
            ("SIM_LEG1", std::env::var("T5_LEG1").unwrap_or_else(|_| LEG1.to_string())),
            ("SIM_WALL_S", "3000".to_string()),
            // The ACKs cross the tunnel back: give that direction room, so it does not bind.
            ("SIM_REV_X", "4".to_string()),
            ("SIM_INNER_PLACE", place.to_string()),
        ]
        .into_iter()
        .chain(std::env::var("T5_ENV").ok().iter().flat_map(|e| e.split(',').filter_map(|kv| kv.split_once('=')).map(|(k, v)| (&*Box::leak(k.to_string().into_boxed_str()), v.to_string())).collect::<Vec<_>>()))
        .collect(),
    }
}

/// `[INTAKE]` windows of the client: (t_end s, p50 us, max us).
fn intake(log: &str) -> Vec<(f64, u64, u64)> {
    log.lines()
        .filter(|l| l.starts_with("[INTAKE] "))
        .filter_map(|l| {
            let g = |k: &str| l.split(' ').find_map(|t| t.strip_prefix(k));
            Some((g("t=")?.trim_end_matches('s').parse().ok()?, g("p50_us=")?.parse().ok()?, g("max_us=")?.parse().ok()?))
        })
        .collect()
}

/// target/R as the intake gauge prints it (`tgt_us / r_us`, q(delta) of the run's own hint), median over lines.
fn gauge_q(log: &str) -> f64 {
    let mut v: Vec<f64> = log
        .lines()
        .filter(|l| l.starts_with("[INTAKE] "))
        .filter_map(|l| {
            let g = |k: &str| l.split(' ').find_map(|t| t.strip_prefix(k))?.parse::<f64>().ok();
            Some(g("tgt_us=")? / g("r_us=")?)
        })
        .collect();
    assert!(!v.is_empty(), "no [INTAKE] line with tgt_us and r_us");
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[v.len() / 2]
}

/// The data sender's `[QCC]` lines after `t_lo` (engine s): per path, the shares of bbr_rs's modes
/// (S startup, D drain, B probe_bw, R probe_rtt), the median wire-queue delay `qsr - qrt` (smoothed RTT over
/// the path's min RTT, ms) and the median `qsr / qrt`, which on a saturated path is the window in BDP.
fn bbr(log: &str, t_lo: f64) -> Vec<(String, f64, f64, usize)> {
    let mut per: Vec<(HashMap<char, usize>, Vec<f64>, Vec<f64>)> = vec![Default::default(); 2];
    for l in log.lines().filter(|l| l.starts_with("[QCC] ")) {
        let tok: Vec<&str> = l.split(' ').collect();
        let t: f64 = tok.iter().find_map(|x| x.strip_prefix("t=")).and_then(|v| v.trim_end_matches('s').parse().ok()).unwrap_or(0.0);
        let mut cur = usize::MAX;
        let (mut qm, mut qrt, mut qsr, mut qbw) = ('?', 0.0, 0.0, 0.0);
        let mut rows = vec![];
        for x in &tok {
            if let Some(i) = x.strip_prefix('p').and_then(|r| r.split_once(":qm=")) {
                if cur != usize::MAX { rows.push((cur, qm, qrt, qsr, qbw)); }
                cur = i.0.parse().unwrap_or(usize::MAX);
                qm = i.1.chars().next().unwrap_or('?');
            } else if let Some(v) = x.strip_prefix("qrt_us=") { qrt = v.parse().unwrap_or(0.0) }
            else if let Some(v) = x.strip_prefix("qsr_us=") { qsr = v.parse().unwrap_or(0.0) }
            else if let Some(v) = x.strip_prefix("qbw=") { qbw = v.parse().unwrap_or(0.0) }
        }
        if cur != usize::MAX { rows.push((cur, qm, qrt, qsr, qbw)); }
        if t < t_lo { continue; }
        for (i, qm, qrt, qsr, qbw) in rows {
            if i < 2 && qbw > 500_000.0 && qrt > 0.0 {
                *per[i].0.entry(qm).or_default() += 1;
                per[i].1.push((qsr - qrt) / 1e3);
                per[i].2.push(qsr / qrt);
            }
        }
    }
    per.into_iter().enumerate().map(|(i, (m, mut q, mut w))| {
        let n: usize = m.values().sum();
        q.sort_by(|a, b| a.partial_cmp(b).unwrap());
        w.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let modes = ['S', 'D', 'B', 'R'].iter().map(|c| format!("{c}={:.0}%", 100.0 * *m.get(c).unwrap_or(&0) as f64 / n.max(1) as f64)).collect::<Vec<_>>().join(" ");
        (format!("p{i} modes {modes}"), q.get(q.len() / 2).copied().unwrap_or(0.0), w.get(w.len() / 2).copied().unwrap_or(0.0), n)
    }).collect()
}

fn quant(mut v: Vec<i64>, q: f64) -> i64 {
    if v.is_empty() {
        return 0;
    }
    v.sort_unstable();
    v[((v.len() as f64 * q).ceil() as usize).clamp(1, v.len()) - 1]
}

fn ms(us: i64) -> f64 {
    us as f64 / 1000.0
}

/// Residual = the source's RTT minus the intake's sojourn, per 100 ms window of send time over the scored
/// span. Three joins: the intake window closing at the send window (p50), the same with the window's max (a
/// floor, as the second review's), and the window one sojourn later (the packet's dequeue time).
fn residuals(log: &str) -> (usize, [(i64, i64); 3]) {
    let w = intake(log);
    let at = |t: f64| w.iter().find(|x| x.0 >= t - 1e-6);
    let (mut a, mut b, mut c) = (vec![], vec![], vec![]);
    for l in log.lines().filter(|l| l.starts_with("[INRTT] ")) {
        let g = |k: &str| l.split(' ').find_map(|t| t.strip_prefix(k)).and_then(|v| v.parse::<f64>().ok()).unwrap();
        let (t, n, p50) = (g("t="), g("n="), g("p50_us=") as i64);
        if n < 3.0 {
            continue;
        }
        let Some(&(_, s50, _)) = at(t + 0.1) else { continue };
        // The floor: the largest sojourn of any intake window overlapping [send, send + rtt] (review MF1).
        let hi = t + 0.1 + p50 as f64 / 1e6;
        let smax = w.iter().filter(|x| x.0 >= t && x.0 - 0.1 <= hi).map(|x| x.2).max().unwrap_or(0);
        a.push(p50 - s50 as i64);
        b.push(p50 - smax as i64);
        if let Some(&(_, s2, _)) = at(t + 0.1 + s50 as f64 / 1e6) {
            c.push(p50 - s2 as i64);
        }
    }
    let n = a.len();
    (n, [(quant(a.clone(), 0.5), quant(a, 0.95)), (quant(b.clone(), 0.5), quant(b, 0.95)), (quant(c.clone(), 0.5), quant(c, 0.95))])
}

#[test]
#[ignore = "red on today's main by design (no entrance limiter, ADR-0094); the entrance build turns it green"]
fn the_responsive_inner_flow_holds_the_delay_and_the_goodput() {
    let all = ["auto:1", "auto:2", "auto:3", "realtime:1", "bulk:1"];
    let spec = std::env::var("T5_ONLY").unwrap_or_else(|_| all.join(","));
    let cells: Vec<(&'static str, u64, &'static str)> = spec
        .split(',')
        .map(|c| {
            let f: Vec<&str> = c.split(':').collect();
            let hint = ["auto", "realtime", "bulk"].into_iter().find(|h| *h == f[0]).expect("hint");
            (hint, f[1].parse().expect("seed"), if f.get(2) == Some(&"src") { "src" } else { "recv" })
        })
        .collect();
    // One capacity run per (hint, seed); one CUBIC run per cell.
    let mut jobs: Vec<(&'static str, u64, &'static str, &'static str)> = vec![];
    for &(h, s, pl) in &cells {
        jobs.push((h, s, "cubic", pl));
        if !jobs.iter().any(|j| j.0 == h && j.1 == s && j.2 == "capacity") {
            jobs.push((h, s, "capacity", "recv"));
        }
    }
    let par: usize = std::env::var("T5_PAR").ok().and_then(|v| v.parse().ok()).unwrap_or(jobs.len());
    // `T5_CAPS=<dir>`: capacity logs are read from (or, when missing, written to) this directory, so the arms of
    // one screen share them (the capacity run is on a Blocking device: no arm changes it).
    let caps_dir = std::env::var_os("T5_CAPS").map(std::path::PathBuf::from);
    let cap_path = |h: &str, s: u64| caps_dir.as_ref().map(|d| d.join(format!("cap-{h}-{s}.log")));
    let mut results: Vec<Option<ChildRun>> = (0..jobs.len()).map(|_| None).collect();
    let mut cap_logs: HashMap<(&str, u64), String> = HashMap::new();
    for pass in ["capacity", "cubic"] {
        let todo: Vec<usize> = (0..jobs.len())
            .filter(|&i| jobs[i].2 == pass)
            .filter(|&i| {
                let cached = (pass == "capacity").then(|| cap_path(jobs[i].0, jobs[i].1)).flatten().and_then(|p| std::fs::read_to_string(p).ok());
                if let Some(c) = cached {
                    cap_logs.insert((jobs[i].0, jobs[i].1), c);
                    false
                } else {
                    true
                }
            })
            .collect();
        // `T5_K=<k>`: the step-0 constant shaper at k x C_sim (`ENTR_RATE_MBIT`), per cell.
        let k: Option<f64> = std::env::var("T5_K").ok().and_then(|v| v.parse().ok());
        let next = std::sync::atomic::AtomicUsize::new(0);
        let out: std::sync::Mutex<Vec<(usize, ChildRun)>> = std::sync::Mutex::new(vec![]);
        std::thread::scope(|sc| {
            for _ in 0..par.min(todo.len()) {
                sc.spawn(|| loop {
                    let n = next.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                    let Some(&i) = todo.get(n) else { return };
                    let (h, s, mode, pl) = jobs[i];
                    let mut scn = scenario(h, s, mode, pl, 50_100 + 10 * i as u16); // clear of every other sim test (47_100..49_410)
                    if let (Some(k), "cubic") = (k, mode) {
                        let c = f(&kv(&cap_logs[&(h, s)], "[INNER] "), "delivered_mbit");
                        scn.env.push(("ENTR_RATE_MBIT", format!("{:.4}", k * c)));
                    }
                    let r = run(&scn);
                    out.lock().unwrap().push((i, r));
                });
            }
        });
        for (i, r) in out.into_inner().unwrap() {
            if pass == "capacity" {
                if let Some(p) = cap_path(jobs[i].0, jobs[i].1) {
                    std::fs::create_dir_all(p.parent().unwrap()).unwrap();
                    std::fs::write(p, &r.log).unwrap();
                }
                cap_logs.insert((jobs[i].0, jobs[i].1), r.log.clone());
            }
            results[i] = Some(r);
        }
    }
    let mut rows: Vec<Row> = vec![];
    for &(hint, seed, place) in &cells {
        let ci = jobs.iter().position(|j| j.0 == hint && j.1 == seed && j.2 == "cubic" && j.3 == place).unwrap();
        let cubic = results[ci].take().unwrap();
        rows.push(Row { hint, seed, place, cubic, cap: cap_logs[&(hint, seed)].clone() });
    }

    // `T5_OUT=<dir>`: keep every child log for a closer look.
    if let Some(d) = std::env::var_os("T5_OUT") {
        std::fs::create_dir_all(&d).unwrap();
        for r in &rows {
            std::fs::write(std::path::Path::new(&d).join(format!("{}-{}-{}-cubic.log", r.hint, r.seed, r.place)), &r.cubic.log).unwrap();
            std::fs::write(std::path::Path::new(&d).join(format!("{}-{}-capacity.log", r.hint, r.seed)), &r.cap).unwrap();
        }
    }
    let mut fails = Vec::new();
    for r in &rows {
        let m = kv(&r.cubic.log, "[INNER] ");
        let c_sim = f(&kv(&r.cap, "[INNER] "), "delivered_mbit");
        let (base50, base99) = (f(&m, "base50_us"), f(&m, "base99_us"));
        let (p50, p95, p99) = (f(&m, "rtt50_us"), f(&m, "rtt95_us"), f(&m, "rtt99_us"));
        let (goodput, delivered) = (f(&m, "goodput_mbit"), f(&m, "delivered_mbit"));
        let (pb50, pb95) = (f(&m, "pbase50_us"), f(&m, "pbase95_us"));
        let (q50, q95, q99) = (f(&m, "probe50_us"), f(&m, "probe95_us"), f(&m, "probe99_us"));
        let (f2g, f250, f295) = (f(&m, "f2_goodput_mbit"), f(&m, "f2_rtt50_us"), f(&m, "f2_rtt95_us"));
        let iw = intake(&r.cubic.log);
        let t_lo = f(&m, "t_engine0_us") / 1e6 + 12.5;
        let sc: Vec<_> = iw.iter().filter(|x| x.0 >= t_lo).collect();
        let soj50: Vec<i64> = sc.iter().map(|x| x.1 as i64).collect();
        let last = r.cubic.log.lines().filter(|l| l.starts_with("[INTAKE] ")).last().unwrap_or("");
        let cum = |k: &str| last.split(' ').find_map(|t| t.strip_prefix(k)).unwrap_or("na").to_string();
        let tag = format!("hint={} seed={} place={}", r.hint, r.seed, r.place);
        // One machine-readable line per cell: the step-0 table is made of these.
        println!(
            "[T5ARM] {tag} c_sim={c_sim:.3} goodput={goodput:.3} ratio={:.3} probe_base50_ms={:.1} probe_base95_ms={:.1} probe50_ms={:.1} probe95_ms={:.1} probe99_ms={:.1} f2_goodput={f2g:.3} f2_rtt50_ms={:.1} f2_rtt95_ms={:.1} bulk_rtt50_ms={:.1} bulk_rtt95_ms={:.1} rev50_ms={:.1} rev99_ms={:.1} ack_drop={}",
            goodput / c_sim, pb50 / 1e3, pb95 / 1e3, q50 / 1e3, q95 / 1e3, q99 / 1e3, f250 / 1e3, f295 / 1e3, p50 / 1e3, p95 / 1e3,
            f(&m, "rev50_us") / 1e3, f(&m, "rev99_us") / 1e3, m["ack_drop"]
        );
        println!(
            "[T5] {tag} base50={:.1}ms base99={:.1}ms | bulk rtt p50={:.1} p95={:.1} p99={:.1} ms (n={}) | goodput={:.2} delivered={:.2} Mbit/s, C_sim={:.2}, util={:.3} | probe rtt p50={:.1} p95={:.1} p99={:.1} ms (n={}, idle {:.1}/{:.1}) | f2 goodput={:.3} Mbit/s rtt p50={:.1} p95={:.1} ms (n={}) | intake window p50: p50={:.1} p95={:.1} ms, max={:.1} ms, cum p50/p95/p99={}/{}/{} us, windows={}",
            base50 / 1e3, base99 / 1e3, p50 / 1e3, p95 / 1e3, p99 / 1e3, f(&m, "n_rtt"), goodput, delivered, c_sim, goodput / c_sim,
            q50 / 1e3, q95 / 1e3, q99 / 1e3, f(&m, "probe_n"), pb50 / 1e3, pb95 / 1e3, f2g, f250 / 1e3, f295 / 1e3, f(&m, "f2_n"),
            ms(quant(soj50.clone(), 0.5)), ms(quant(soj50.clone(), 0.95)), ms(sc.iter().map(|x| x.2 as i64).max().unwrap_or(0)),
            cum("cum_p50_us="), cum("cum_p95_us="), cum("cum_p99_us="), sc.len(),
        );
        // Where the rest of the delay sits: intake (above), the per-path wire queue (the sim's rate-limited FIFO
        // links, seen as bbr_rs's smoothed RTT over its min RTT), and what is left (the receiver's in-order hold
        // and the engine's own queues). The reverse direction is read from the ACKs' transit (rev50/rev99).
        let b = bbr(&r.cubic.log, 15.5); // [QCC] t= counts from the engine start: 3 s warm-up + 12.5 s into the bulk
        let wire_max = b.iter().map(|x| x.1).fold(0.0, f64::max);
        for (name, wq, win, n) in &b {
            println!("[T5]   bbr_rs {name}: wire queue p50 {wq:.1} ms, srtt/minrtt p50 {win:.2} (window in BDP when saturated), {n} lines");
        }
        println!(
            "[T5]   split (ms, p50): bulk rtt {:.1} = idle base {:.1} + intake {:.1} + wire queue {:.1} (worst path) + hold/other {:.1}",
            p50 / 1e3, base50 / 1e3, ms(quant(soj50.clone(), 0.5)), wire_max, p50 / 1e3 - base50 / 1e3 - ms(quant(soj50.clone(), 0.5)) - wire_max
        );
        println!(
            "[T5]   source: retx={} reductions={} (scored: {}, the CUBIC cycles) rtos={} (spurious {}) burst_max(scored, one instant)={} silent100={} big100={} chan_full={} f2_retx={}; reverse (ACK/echo transit through the tunnel) p50={:.1} p99={:.1} ms, server feed refused {} (a reverse queue near zero and no refusal: the ACK path does not bind)",
            m["retx"], m["reductions"], m["red_scored"], m["rtos"], m["spurious_rtos"], m["burst_max"], m["silent100"], m["big100"], m["chan_full"], m["f2_retx"],
            f(&m, "rev50_us") / 1e3, f(&m, "rev99_us") / 1e3, m["ack_drop"]
        );
        // The source is unpaced and ACK-clocked: it must be bursty (burst witness, review of 2026-12-15).
        assert!(f(&m, "burst_max") >= 10.0, "the source is not bursty: burst_max={}", m["burst_max"]);
        // (A) delay, from the test side, on the sparse probe.
        if q50 > pb50 + 50_000.0 {
            fails.push(format!("(A) {tag}: probe rtt p50 {:.1} ms > base50 {:.1} + 50 ms", q50 / 1e3, pb50 / 1e3));
        }
        if q95 > pb95 + 100_000.0 {
            fails.push(format!("(A) {tag}: probe rtt p95 {:.1} ms > base95 {:.1} + 100 ms", q95 / 1e3, pb95 / 1e3));
        }
        // (B) goodput.
        if goodput < 0.89 * MAIN_RATIO * c_sim {
            fails.push(format!("(B) {tag}: goodput {goodput:.2} < {:.3} x C_sim {c_sim:.2} Mbit/s", 0.89 * MAIN_RATIO));
        }
        // (C) isolation, the test-side half (the engine witness is the flow stage's).
        if f2g < 0.98 * 1.0 || f250 > pb50 + 50_000.0 {
            fails.push(format!("(C) {tag}: 1 Mbit/s flow goodput {f2g:.3}, rtt p50 {:.1} ms (base50 {:.1})", f250 / 1e3, pb50 / 1e3));
        }
    }
    assert!(fails.is_empty(), "{} readings out of bound:\n{}", fails.len(), fails.join("\n"));
}

/// (H) pacer: with the constant-rate seam at A and a permanent backlog (an unresponsive feed into a `Stack`
/// intake), the delivered rate is >= 0.97 x A. `T5_PACER_MBIT` sets A (default 21).
#[test]
#[ignore = "needs the entrance build's seam (ENTR_RATE_MBIT); run explicitly"]
fn the_pacer_achieves_its_rate() {
    let a: f64 = std::env::var("T5_PACER_MBIT").ok().and_then(|v| v.parse().ok()).unwrap_or(21.0);
    let mut sc = scenario("auto", 1, "pacer", "recv", 50_900);
    sc.env.push(("ENTR_RATE_MBIT", format!("{a}")));
    sc.env.push(("SIM_INNER_S", "60".to_string()));
    let r = run(&sc);
    let d = f(&kv(&r.log, "[INNER] "), "delivered_mbit");
    println!("[T5H] A={a} delivered={d:.3} ratio={:.3}", d / a);
    assert!(d >= 0.97 * a, "(H) pacer: delivered {d:.3} < 0.97 x A {a}");
}

/// The outage cell: path 0 goes dark for bulk seconds 60-90. Three arms (`T5_OUT_ARM`): `none` (the flow queues
/// only), `total` (`rate_limit_mbit` = 0.9 x C_sim (22.7)) and `perpath` (0.9 x C_sim split 2:1 (15.1, 7.6)).
/// Reports the probe's RTT inside the outage and the bulk goodput; no assertion (a measurement).
#[test]
#[ignore = "a measurement of the entrance build: run explicitly"]
fn the_outage_cell_reports_the_probe_delay_for_each_rate_form() {
    let arm = std::env::var("T5_OUT_ARM").unwrap_or_else(|_| "perpath".into());
    let mut sc = scenario("auto", 1, "cubic", "recv", 50_950);
    sc.env.push(("SIM_INNER_S", "120".to_string()));
    sc.env.push(("SIM_INNER_WIN", "62,88".to_string()));
    // Bulk t = 60 s is 5.5 s after the engine starts; the sim clock counts from the network's install.
    sc.env.push(("SIM_BLACKOUT0", "both;66;30".to_string()));
    match arm.as_str() {
        "total" => sc.env.push(("SIM_RATE_LIMIT", "22.7".to_string())),
        "perpath" => sc.env.push(("SIM_RATE_LIMIT", "15.1,7.6".to_string())),
        _ => {}
    }
    let r = run(&sc);
    let m = kv(&r.log, "[INNER] ");
    println!(
        "[T5OUT] arm={arm} probe in outage p50={:.1} p95={:.1} ms (n={}), bulk goodput={:.2} Mbit/s, probe overall p50={:.1} p95={:.1} ms",
        f(&m, "pw50_us") / 1e3, f(&m, "pw95_us") / 1e3, f(&m, "pw_n"), f(&m, "goodput_mbit"), f(&m, "probe50_us") / 1e3, f(&m, "probe95_us") / 1e3
    );
}

/// (H) with a bursty source: an on/off feed (30 packets at once) averaging `T5_PACER_OFFER` (default 0.9 x A) is
/// not backlogged, and the pacer must still deliver >= 0.97 of what is offered (it never holds credit back).
#[test]
#[ignore = "needs the entrance build's seam (ENTR_RATE_MBIT); run explicitly"]
fn the_pacer_delivers_a_bursty_source_up_to_its_rate() {
    let a: f64 = std::env::var("T5_PACER_MBIT").ok().and_then(|v| v.parse().ok()).unwrap_or(21.0);
    let offer: f64 = std::env::var("T5_PACER_OFFER").ok().and_then(|v| v.parse().ok()).unwrap_or(0.9 * a);
    let mut sc = scenario("auto", 1, "pacer", "recv", 50_920);
    sc.env.push(("ENTR_RATE_MBIT", format!("{a}")));
    sc.env.push(("SIM_PACER_OFFER_MBIT", format!("{offer}")));
    sc.env.push(("SIM_PACER_BURST", "30".to_string()));
    sc.env.push(("SIM_INNER_S", "60".to_string()));
    let r = run(&sc);
    let d = f(&kv(&r.log, "[INNER] "), "delivered_mbit");
    println!("[T5H] bursty A={a} offered={offer:.2} delivered={d:.3} ratio={:.3}", d / offer);
    assert!(d >= 0.97 * offer, "(H) bursty: delivered {d:.3} < 0.97 x offered {offer:.2}");
}
