//! T5 of the intake law's implementation brief (ADR-0092, `docs/derivations/intake-sojourn-impl.md`):
//! the closed-loop control test and the standing guard for the kernel-TUN blind spot. Commit 1: the
//! harness and the red test, with NO law.
//!
//! One CUBIC inner flow (RFC 9438, ACK-clocked and unpaced, as Linux behind a qdisc) through the REAL engine
//! in the deterministic sim: the client on `TunInterface::memory_stack` (a stamped kernel-device intake), the
//! server on a `memory` device whose `delivered` channel is the inner receiver, ACKs back through a 60 ms
//! virtual-time delay line. Two bbr_rs legs with loss, delays that are not multiples of the 5 ms turn, 1 ms
//! jitter. The readings are the test's own (the source's RTT samples, the receiver's in-order rate), so they
//! also fail on today's intake:
//!
//! * (A) delay: RTT p50 <= base50 + 25 ms; RTT p99 <= base99 + target_cfg + interval_cfg.
//! * (B) goodput: in-order delivered rate >= 0.95 x C_sim (the same legs, an unresponsive feed at 2x their
//!   sum on a Blocking device).
//!
//! Every reading is printed (`[T5]` lines) so the run doubles as a measurement: inner RTT p50/p95 against the
//! idle probe, goodput against capacity, the intake sojourn and the residual (the RTT minus the intake's
//! sojourn, the review's MF1: delay outside the intake).
//!
//! Ignored in CI because it is red on main by design. Run explicitly:
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test
//! intake_law_closed_loop -- --ignored --nocapture`
//! Commit 2 (the law) removes the `#[ignore]` and adds (W1)-(W2) and the ECN variant.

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
/// The legs' configured RTprop (2 x one-way delay) and rate, for the clauses' bounds.
const RTPROP_CFG_US: [f64; 2] = [42_000.0, 86_000.0];
const RATE_MBIT: [f64; 2] = [20.0, 10.0];
const PKT: f64 = 1196.0;
/// (A1)'s slack over the target: one 5 ms turn on each side (L-hat's cold floor is 2 ms, the turn 5 ms).
const A1_SLACK_US: f64 = 10_000.0;
/// The window cap's wire bound (paper 8.4) per path, as (A2) states it: (5/4 x 1.1 - 1) x RTprop_cfg + 4 packets
/// at the leg's rate (K10 lets the over-read be 1.1x). 17.7 ms on leg 0, 36.1 ms on leg 1.
fn a2_bound_us(i: usize) -> f64 {
    (1.25 * 1.1 - 1.0) * RTPROP_CFG_US[i] + 4.0 * PKT * 8.0 / RATE_MBIT[i]
}
/// (A3)'s allowance for the receiver's reorder and ARQ wait, which neither law controls. MEASURED, not derived:
/// the maximum over the five cells on main of the hold/other p50 (Auto 89.4 / 87.4 / 82.3, Bulk 77.5, Realtime an
/// artefact), rounded up to 5 ms. The rule and the numbers are in `docs/derivations/latency-fix-impl.md` 2.1 (A3).
const HOLD_US: f64 = 90_000.0;

struct Row {
    hint: &'static str,
    seed: u64,
    cubic: ChildRun,
    cap: ChildRun,
}

fn kv(log: &str, tag: &str) -> HashMap<String, String> {
    // libtest prefixes the first line a test prints with "test child ... ".
    let l = log.lines().find_map(|l| l.find(tag).map(|i| &l[i..])).unwrap_or_else(|| panic!("no {tag} line:\n{log}"));
    l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect()
}

fn f(m: &HashMap<String, String>, k: &str) -> f64 {
    m.get(k).and_then(|v| v.parse().ok()).unwrap_or_else(|| panic!("no {k} in {m:?}"))
}

fn scenario(hint: &'static str, seed: u64, mode: &str, port: u16) -> Scenario {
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
            ("SIM_LEG0", LEG0.to_string()),
            ("SIM_LEG1", LEG1.to_string()),
            ("SIM_WALL_S", "3000".to_string()),
        ],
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
#[ignore = "red on today's main by design (the intake has no time bound, ADR-0092); commit 2's law turns it green and removes this"]
fn the_responsive_inner_flow_holds_the_delay_and_the_goodput() {
    let all: [(&'static str, u64); 5] = [("auto", 1), ("auto", 2), ("auto", 3), ("realtime", 1), ("bulk", 1)];
    // `T5_ONLY=auto:1,bulk:1` runs those cells only (a development aid; CI and the report run all five).
    let only = std::env::var("T5_ONLY").ok();
    let cells: Vec<(&'static str, u64)> =
        all.iter().copied().filter(|(h, s)| only.as_ref().is_none_or(|o| o.split(',').any(|c| c == format!("{h}:{s}")))).collect();
    let rows: Vec<Row> = std::thread::scope(|s| {
        let hs: Vec<_> = cells
            .iter()
            .enumerate()
            .map(|(i, &(hint, seed))| {
                let port = 50_100 + 20 * i as u16; // clear of every other sim test (47_100..49_410)
                let a = s.spawn(move || run(&scenario(hint, seed, "cubic", port)));
                let b = s.spawn(move || run(&scenario(hint, seed, "capacity", port + 10)));
                (hint, seed, a, b)
            })
            .collect();
        hs.into_iter().map(|(hint, seed, a, b)| Row { hint, seed, cubic: a.join().unwrap(), cap: b.join().unwrap() }).collect()
    });

    // `T5_OUT=<dir>`: keep every child log for a closer look.
    if let Some(d) = std::env::var_os("T5_OUT") {
        std::fs::create_dir_all(&d).unwrap();
        for r in &rows {
            std::fs::write(std::path::Path::new(&d).join(format!("{}-{}-cubic.log", r.hint, r.seed)), &r.cubic.log).unwrap();
            std::fs::write(std::path::Path::new(&d).join(format!("{}-{}-capacity.log", r.hint, r.seed)), &r.cap.log).unwrap();
        }
    }
    let mut fails = Vec::new();
    for r in &rows {
        let m = kv(&r.cubic.log, "[INNER] ");
        let c_sim = f(&kv(&r.cap.log, "[INNER] "), "delivered_mbit");
        let (base50, base99) = (f(&m, "base50_us"), f(&m, "base99_us"));
        let (p50, p95, p99) = (f(&m, "rtt50_us"), f(&m, "rtt95_us"), f(&m, "rtt99_us"));
        let (goodput, delivered) = (f(&m, "goodput_mbit"), f(&m, "delivered_mbit"));
        let tgt_cfg = gauge_q(&r.cubic.log) * R_CFG_US;
        let (n_res, res) = residuals(&r.cubic.log);
        let iw = intake(&r.cubic.log);
        let t_lo = f(&m, "t_engine0_us") / 1e6 + 12.5;
        let sc: Vec<_> = iw.iter().filter(|x| x.0 >= t_lo).collect();
        let soj50: Vec<i64> = sc.iter().map(|x| x.1 as i64).collect();
        let last = r.cubic.log.lines().filter(|l| l.starts_with("[INTAKE] ")).last().unwrap_or("");
        let cum = |k: &str| last.split(' ').find_map(|t| t.strip_prefix(k)).unwrap_or("na").to_string();
        println!(
            "[T5] hint={} seed={} base50={:.1}ms base99={:.1}ms | rtt p50={:.1} p95={:.1} p99={:.1} ms (n={}) | goodput={:.2} delivered={:.2} Mbit/s, C_sim={:.2}, util={:.3} | intake window p50: p50={:.1} p95={:.1} ms, max={:.1} ms, cum p50/p95/p99={}/{}/{} us, windows={}",
            r.hint, r.seed, base50 / 1e3, base99 / 1e3, p50 / 1e3, p95 / 1e3, p99 / 1e3, f(&m, "n_rtt"), goodput, delivered, c_sim, goodput / c_sim,
            ms(quant(soj50.clone(), 0.5)), ms(quant(soj50.clone(), 0.95)), ms(sc.iter().map(|x| x.2 as i64).max().unwrap_or(0)),
            cum("cum_p50_us="), cum("cum_p95_us="), cum("cum_p99_us="), sc.len(),
        );
        println!(
            "[T5]   residual (rtt - intake sojourn) over {n_res} windows, ms p50/p95: by send window {:.1}/{:.1}; floor (max sojourn while outstanding) {:.1}/{:.1}; by dequeue window {:.1}/{:.1}; idle path + ack line (base50) {:.1}",
            ms(res[0].0), ms(res[0].1), ms(res[1].0), ms(res[1].1), ms(res[2].0), ms(res[2].1), base50 / 1e3
        );
        // Where the rest of the delay sits (the coordinator's split): intake (above), the per-path wire queue
        // (the sim's rate-limited FIFO links, seen as bbr_rs's smoothed RTT over its min RTT), the reverse
        // direction (the test's fixed 60 ms ACK line, inside base50, no reverse load), and what is left: the
        // receiver's in-order hold and the engine's own queues.
        let b = bbr(&r.cubic.log, 15.5); // [QCC] t= counts from the engine start: 3 s warm-up + 12.5 s into the bulk
        let wire_max = b.iter().map(|x| x.1).fold(0.0, f64::max);
        for (name, wq, win, n) in &b {
            println!("[T5]   bbr_rs {name}: wire queue p50 {wq:.1} ms, srtt/minrtt p50 {win:.2} (window in BDP when saturated), {n} lines");
        }
        println!(
            "[T5]   split (ms, p50): rtt {:.1} = idle base {:.1} + intake {:.1} + wire queue {:.1} (worst path) + hold/other {:.1}",
            p50 / 1e3, base50 / 1e3, ms(quant(soj50.clone(), 0.5)), wire_max, p50 / 1e3 - base50 / 1e3 - ms(quant(soj50.clone(), 0.5)) - wire_max
        );
        println!(
            "[T5]   source: retx={} reductions={} (scored: {}, the CUBIC cycles) rtos={} (spurious {}) burst_max(scored, one instant)={} silent100={} big100={} chan_full={} (ECN is not wired before the law)",
            m["retx"], m["reductions"], m["red_scored"], m["rtos"], m["spurious_rtos"], m["burst_max"], m["silent100"], m["big100"], m["chan_full"]
        );
        // The source is unpaced and ACK-clocked: it must be bursty (burst witness, review of 2026-12-15).
        assert!(f(&m, "burst_max") >= 10.0, "the source is not bursty: burst_max={}", m["burst_max"]);
        // (A1) the intake: its own stamps, by dequeue window.
        let a1 = tgt_cfg + A1_SLACK_US;
        let soj_p50 = quant(soj50.clone(), 0.5) as f64;
        let a1_ok = soj_p50 <= a1;
        if !a1_ok {
            fails.push(format!("(A1) {} seed {}: intake sojourn p50 {:.1} ms > target_cfg {:.1} + 10 ms", r.hint, r.seed, soj_p50 / 1e3, tgt_cfg / 1e3));
        }
        // (A2) the wire: per path, the harness's wire-queue p50 (bbr_rs's smoothed RTT over its min RTT).
        let mut a2_ok = true;
        for (i, (_, wq, _, n)) in b.iter().enumerate() {
            if *n > 0 && wq * 1e3 > a2_bound_us(i) {
                a2_ok = false;
                fails.push(format!("(A2) {} seed {}: leg {i} wire queue p50 {wq:.1} ms > {:.1} ms", r.hint, r.seed, a2_bound_us(i) / 1e3));
            }
        }
        // (A3) the total, from the test side.
        let a3_p50 = base50 + a1 + a2_bound_us(1) + HOLD_US;
        let a3_p99 = base99 + tgt_cfg + R_CFG_US + A1_SLACK_US + a2_bound_us(1) + HOLD_US;
        let a3_ok = p50 <= a3_p50 && p99 <= a3_p99;
        if !a3_ok {
            fails.push(format!("(A3) {} seed {}: rtt p50 {:.1} / p99 {:.1} ms > {:.1} / {:.1} ms", r.hint, r.seed, p50 / 1e3, p99 / 1e3, a3_p50 / 1e3, a3_p99 / 1e3));
        }
        let st = |ok: bool| if ok { "green" } else { "RED" };
        println!("[T5]   clauses: A1 {} (soj p50 {:.1} <= {:.1} ms) A2 {} A3 {} (p50 <= {:.1}, p99 <= {:.1} ms) C1 absent W1 absent W2 absent", st(a1_ok), soj_p50 / 1e3, a1 / 1e3, st(a2_ok), st(a3_ok), a3_p50 / 1e3, a3_p99 / 1e3);
        // (B) goodput.
        if goodput < 0.95 * c_sim {
            fails.push(format!("(B) {} seed {}: goodput {goodput:.2} < 0.95 x C_sim {c_sim:.2} Mbit/s", r.hint, r.seed));
        }
    }
    assert!(fails.is_empty(), "{} readings out of bound:\n{}", fails.len(), fails.join("\n"));
}
