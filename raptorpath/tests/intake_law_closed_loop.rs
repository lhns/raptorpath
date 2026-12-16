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
/// the maximum over the five cells on main of the hold/other p50 (Auto 89.4 / 87.4 / 82.3, Bulk 77.5, Realtime
/// -32.0, cause untested), rounded up to 5 ms. The rule and the numbers are in `docs/derivations/latency-fix-impl.md` 2.1 (A3).
const HOLD_US: f64 = 90_000.0;

struct Row {
    hint: &'static str,
    seed: u64,
    /// `cubic` or `cubic-ecn`.
    mode: &'static str,
    cubic: ChildRun,
    /// The capacity reference's child (the ECN rows share the Auto cell's), and its delivered rate.
    cap: Option<ChildRun>,
    c_sim: f64,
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

/// The law's b per hint (`span_horizon_b` at the preset delta: Realtime 50, Auto 0.5, Bulk 0.005).
fn hint_b(hint: &str) -> f64 {
    raptorpath_math::span_horizon_b(match hint {
        "realtime" => 50.0,
        "bulk" => 0.005,
        _ => 0.5,
    })
}

/// The client's `[INTAKE]` lines in the scored span (engine seconds `t_lo` on), as key/value maps.
fn intake_lines(log: &str, t_lo: f64) -> Vec<HashMap<String, String>> {
    log.lines()
        .filter(|l| l.starts_with("[INTAKE] "))
        .map(|l| l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect::<HashMap<_, _>>())
        .filter(|m| m.get("t").and_then(|v| v.trim_end_matches('s').parse::<f64>().ok()).is_some_and(|t| t >= t_lo))
        .collect()
}

#[test]
#[ignore = "red on the intake law alone: (B) goodput (util 0.68-0.72 on Auto/Bulk), Realtime (A1, W2: R reads 1.9 s), ECN retx. Long (13 children of 160 s virtual). A2 and A3 are reported, not asserted: they need the window cap"]
fn the_responsive_inner_flow_holds_the_delay_and_the_goodput() {
    let all: [(&'static str, u64); 5] = [("auto", 1), ("auto", 2), ("auto", 3), ("realtime", 1), ("bulk", 1)];
    // `T5_ONLY=auto:1,bulk:1` runs those cells only (a development aid; CI and the report run all five).
    let only = std::env::var("T5_ONLY").ok();
    let sel = |h: &str, s: u64| only.as_ref().is_none_or(|o| o.split(',').any(|c| c == format!("{h}:{s}")));
    let cells: Vec<(&'static str, u64)> = all.iter().copied().filter(|&(h, s)| sel(h, s)).collect();
    // The ECN variant (Auto, the same three seeds): its capacity reference is the Auto cell's.
    let ecn_cells: Vec<(&'static str, u64)> = all.iter().copied().filter(|&(h, s)| h == "auto" && sel(h, s)).collect();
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
        let es: Vec<_> = ecn_cells
            .iter()
            .enumerate()
            .map(|(i, &(hint, seed))| (hint, seed, s.spawn(move || run(&scenario(hint, seed, "cubic-ecn", 50_300 + 10 * i as u16)))))
            .collect();
        let mut rows: Vec<Row> = hs
            .into_iter()
            .map(|(hint, seed, a, b)| {
                let cap = b.join().unwrap();
                let c_sim = f(&kv(&cap.log, "[INNER] "), "delivered_mbit");
                Row { hint, seed, mode: "cubic", cubic: a.join().unwrap(), cap: Some(cap), c_sim }
            })
            .collect();
        for (hint, seed, e) in es {
            let c_sim = rows.iter().find(|r| r.hint == hint && r.seed == seed && r.mode == "cubic").unwrap().c_sim;
            rows.push(Row { hint, seed, mode: "cubic-ecn", cubic: e.join().unwrap(), cap: None, c_sim });
        }
        rows
    });

    // `T5_OUT=<dir>`: keep every child log for a closer look.
    if let Some(d) = std::env::var_os("T5_OUT") {
        std::fs::create_dir_all(&d).unwrap();
        for r in &rows {
            std::fs::write(std::path::Path::new(&d).join(format!("{}-{}-{}.log", r.hint, r.seed, r.mode)), &r.cubic.log).unwrap();
            if let Some(c) = &r.cap {
                std::fs::write(std::path::Path::new(&d).join(format!("{}-{}-capacity.log", r.hint, r.seed)), &c.log).unwrap();
            }
        }
    }
    let mut fails = Vec::new();
    for r in &rows {
        let ecn = r.mode == "cubic-ecn";
        let m = kv(&r.cubic.log, "[INNER] ");
        let c_sim = r.c_sim;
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
            "[T5] mode={} hint={} seed={} base50={:.1}ms base99={:.1}ms | rtt p50={:.1} p95={:.1} p99={:.1} ms (n={}) | goodput={:.2} delivered={:.2} Mbit/s, C_sim={:.2}, util={:.3} | intake window p50: p50={:.1} p95={:.1} ms, max={:.1} ms, cum p50/p95/p99={}/{}/{} us, windows={}",
            r.mode, r.hint, r.seed, base50 / 1e3, base99 / 1e3, p50 / 1e3, p95 / 1e3, p99 / 1e3, f(&m, "n_rtt"), goodput, delivered, c_sim, goodput / c_sim,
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
        let hold = p50 / 1e3 - base50 / 1e3 - ms(quant(soj50.clone(), 0.5)) - wire_max;
        println!("[T5]   split (ms, p50): rtt {:.1} = idle base {:.1} + intake {:.1} + wire queue {:.1} (worst path) + hold/other {hold:.1}", p50 / 1e3, base50 / 1e3, ms(quant(soj50.clone(), 0.5)), wire_max);
        println!(
            "[T5]   source: retx={} reductions={} (scored: {}, the CUBIC cycles) rtos={} (spurious {}) ce_echoes={} burst_max(scored, one instant)={} silent100={} big100={} chan_full={}",
            m["retx"], m["reductions"], m["red_scored"], m["rtos"], m["spurious_rtos"], m["ce_echoes"], m["burst_max"], m["silent100"], m["big100"], m["chan_full"]
        );
        let tag = format!("{} {} seed {}", r.mode, r.hint, r.seed);
        // The source is unpaced and ACK-clocked: it must be bursty (burst witness, review of 2026-12-15).
        assert!(f(&m, "burst_max") >= 10.0, "the source is not bursty: burst_max={}", m["burst_max"]);
        // (A1) the intake: its own stamps, by dequeue window.
        let a1 = tgt_cfg + A1_SLACK_US;
        let soj_p50 = quant(soj50.clone(), 0.5) as f64;
        let a1_ok = soj_p50 <= a1;
        if !a1_ok {
            fails.push(format!("(A1) {tag}: intake sojourn p50 {:.1} ms > target_cfg {:.1} + 10 ms", soj_p50 / 1e3, tgt_cfg / 1e3));
        }
        // (A2) the wire: per path, the harness's wire-queue p50 (bbr_rs's smoothed RTT over its min RTT).
        let mut a2_ok = true;
        for (i, (_, wq, _, n)) in b.iter().enumerate() {
            a2_ok &= !(*n > 0 && wq * 1e3 > a2_bound_us(i));
        }
        // (A3) the total, from the test side.
        let a3_p50 = base50 + a1 + a2_bound_us(1) + HOLD_US;
        let a3_p99 = base99 + tgt_cfg + R_CFG_US + A1_SLACK_US + a2_bound_us(1) + HOLD_US;
        let a3_ok = p50 <= a3_p50 && p99 <= a3_p99;
        // (B) goodput.
        let b_ok = goodput >= 0.95 * c_sim;
        if !b_ok {
            fails.push(format!("(B) {tag}: goodput {goodput:.2} < 0.95 x C_sim {c_sim:.2} Mbit/s"));
        }
        // (W1), (W2): the law's wiring, from the engine's own [INTAKE] lines in the scored span.
        let il = intake_lines(&r.cubic.log, t_lo);
        let num = |m: &HashMap<String, String>, k: &str| m.get(k).and_then(|v| v.parse::<f64>().ok());
        let q = raptorpath::net::codel_setpoint_q(hint_b(r.hint));
        let (mut w1_bad, mut w2_n, mut w2_ok) = (0, 0, 0);
        for m in &il {
            if let (Some(tgt), Some(ivl), Some(rr), Some(l)) = (num(m, "tgt_us"), num(m, "ivl_us"), num(m, "r_us"), num(m, "lhat_us")) {
                if tgt != (q * rr).round() || ivl != rr + l {
                    w1_bad += 1;
                }
                if let Some(sm) = num(m, "smin_us") {
                    w2_n += 1;
                    w2_ok += (sm <= tgt) as u32;
                }
            }
        }
        let (sig, mark) = (num(last_map(&r.cubic.log), "sig").unwrap_or(0.0), num(last_map(&r.cubic.log), "mark").unwrap_or(0.0));
        let w1_ok = il.len() >= 25 && w1_bad == 0;
        let w2_ok_all = w2_n >= 25 && w2_ok as f64 >= 0.9 * w2_n as f64 && if ecn { mark > 0.0 } else { sig > 0.0 };
        if !w1_ok {
            fails.push(format!("(W1) {tag}: {w1_bad} of {} [INTAKE] lines break tgt_us = q(delta) x r_us or ivl_us = r_us + lhat_us", il.len()));
        }
        if !w2_ok_all {
            fails.push(format!("(W2) {tag}: smin <= tgt on {w2_ok} of {w2_n} lines (need 90 %), sig {sig}, mark {mark}"));
        }
        // The ECN variant: zero retransmissions by the source.
        let retx_ok = !ecn || m["retx"] == "0";
        if !retx_ok {
            fails.push(format!("(ECN) {tag}: {} retransmissions with ECT packets (law drops {}, chan_full {}, rtos {}, spurious rtos {})", m["retx"], num(last_map(&r.cubic.log), "drop").unwrap_or(0.0), m["chan_full"], m["rtos"], m["spurious_rtos"]));
        }
        let st = |ok: bool| if ok { "green" } else { "RED" };
        let ep = num(last_map(&r.cubic.log), "ep").unwrap_or(0.0);
        println!(
            "[T5]   clauses: A1 {} (soj p50 {:.1} <= {:.1} ms) W1 {} W2 {} (smin<=tgt {w2_ok}/{w2_n}) B {} | not enforced before the cap: A2 {} A3 {} (p50 <= {:.1}, p99 <= {:.1} ms) C1 absent{}",
            st(a1_ok), soj_p50 / 1e3, a1 / 1e3, st(w1_ok), st(w2_ok_all), st(b_ok), st(a2_ok), st(a3_ok), a3_p50 / 1e3, a3_p99 / 1e3,
            if ecn { format!(" | ECN retx {}", st(retx_ok)) } else { String::new() }
        );
        let ep_p50 = last_map(&r.cubic.log).get("ep_sig_p50").cloned().unwrap_or_default();
        let ep_mean = last_map(&r.cubic.log).get("ep_sig_mean").cloned().unwrap_or_default();
        println!(
            "[T5]   law: signals={sig} marks={mark} drops={} episodes={ep} sig/ep p50={ep_p50} mean={ep_mean} dropping share(last window)={} nostarve={} cold={} chan_full(intake)={}",
            num(last_map(&r.cubic.log), "drop").unwrap_or(0.0), last_map(&r.cubic.log).get("dropping").cloned().unwrap_or_default(),
            last_map(&r.cubic.log).get("nostarve").cloned().unwrap_or_default(), last_map(&r.cubic.log).get("cold").cloned().unwrap_or_default(),
            last_map(&r.cubic.log).get("chan_full").cloned().unwrap_or_default()
        );
    }
    assert!(fails.is_empty(), "{} readings out of bound:\n{}", fails.len(), fails.join("\n"));
}

/// The last `[INTAKE]` line of a child's log as a map (the cumulative counters).
fn last_map(log: &str) -> &'static HashMap<String, String> {
    // Leaked: a test-process lifetime map of a few dozen strings per call.
    let l = log.lines().filter(|l| l.starts_with("[INTAKE] ")).last().unwrap_or("");
    Box::leak(Box::new(l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect()))
}

// ---------------------------------------------------------------------------------------------------------
// T5d: the leg-death step (review MF3; `docs/derivations/latency-fix-impl.md` 2.2).

/// The `[TSEAM] ev=<ev>` lines of a child's log as key/value maps.
fn events(log: &str, ev: &str) -> Vec<HashMap<String, f64>> {
    let tag = format!("[TSEAM] ev={ev} ");
    log.lines()
        .filter_map(|l| l.find(&tag).map(|i| &l[i + tag.len()..]))
        .map(|l| l.split(' ').filter_map(|t| t.split_once('=')).filter_map(|(k, v)| Some((k.to_string(), v.parse().ok()?))).collect())
        .collect()
}

const EPOCH_US: f64 = 1.7e15;

/// A leg pair: (rate Mbit/s, one-way delay ms) per leg, leg 0 the fast one.
struct Pair {
    name: &'static str,
    legs: [&'static str; 2],
    delay_ms: [f64; 2],
}

const PAIRS: [Pair; 2] = [
    Pair { name: "T5 legs (2x step)", legs: [LEG0, LEG1], delay_ms: [21.0, 43.0] },
    Pair { name: "asymmetric (8x step)", legs: ["20,5,1,0.005,1196000", "10,40,1,0.01,1196000"], delay_ms: [5.0, 40.0] },
];

fn scenario_d(p: &Pair, kill: usize, mode: &str, port: u16) -> Scenario {
    let mut s = scenario("auto", 1, mode, port);
    s.env.retain(|(k, _)| *k != "SIM_LEG0" && *k != "SIM_LEG1");
    s.env.push(("SIM_LEG0", p.legs[0].to_string()));
    s.env.push(("SIM_LEG1", p.legs[1].to_string()));
    s.env.push((if kill == 0 { "SIM_BLACKOUT0" } else { "SIM_BLACKOUT1" }, "both;40;200".to_string()));
    // Score from 50 s into the bulk: past t_d + 5 s (the engine drops a dark leg after about 7 s).
    s.env.push(("SIM_INNER_SCORE_S", "50".to_string()));
    s
}

#[test]
#[ignore = "red on the intake law alone: the survivor goodput clause (0.65-0.89 of the surviving leg's reference). Long (8 children of 160 s virtual). The survivor RTT bound needs the cap and is reported"]
fn a_leg_death_steps_r_without_a_burst_or_an_oscillation() {
    let jobs: Vec<(usize, usize)> = (0..2).flat_map(|p| (0..2).map(move |k| (p, k))).collect();
    let runs: Vec<(usize, usize, ChildRun, ChildRun)> = std::thread::scope(|s| {
        let hs: Vec<_> = jobs
            .iter()
            .enumerate()
            .map(|(i, &(p, k))| {
                let port = 50_400 + 20 * i as u16;
                let a = s.spawn(move || run(&scenario_d(&PAIRS[p], k, "cubic", port)));
                let b = s.spawn(move || run(&scenario_d(&PAIRS[p], k, "capacity", port + 10)));
                (p, k, a, b)
            })
            .collect();
        hs.into_iter().map(|(p, k, a, b)| (p, k, a.join().unwrap(), b.join().unwrap())).collect()
    });
    if let Some(d) = std::env::var_os("T5_OUT") {
        std::fs::create_dir_all(&d).unwrap();
        for (p, k, a, b) in &runs {
            std::fs::write(std::path::Path::new(&d).join(format!("t5d-p{p}-kill{k}-cubic.log")), &a.log).unwrap();
            std::fs::write(std::path::Path::new(&d).join(format!("t5d-p{p}-kill{k}-capacity.log")), &b.log).unwrap();
        }
    }
    let q = raptorpath::net::codel_setpoint_q(hint_b("auto"));
    let mut fails = Vec::new();
    for (pi, kill, a, cap) in &runs {
        let pair = &PAIRS[*pi];
        let tag = format!("{} kill leg {kill}", pair.name);
        let m = kv(&a.log, "[INNER] ");
        let eng0 = f(&m, "t_engine0_us");
        // The sim's engine clock is the virtual clock plus a fixed 1.7e15 us epoch (the source starts at about 3 s).
        assert!((2.5e6..3.6e6).contains(&(eng0 - EPOCH_US)), "{tag}: the engine clock is not the virtual clock + epoch (t0 {eng0} us)");
        let live = events(&a.log, "intake_live");
        let rs = events(&a.log, "intake_r");
        let sigs = events(&a.log, "intake_sig");
        let kill_us = EPOCH_US + 40.0e6;
        let Some(t_d) = live.iter().find(|e| e["t_us"] >= kill_us && e["n"] < 2.0).map(|e| e["t_us"]) else {
            fails.push(format!("{tag}: the engine never dropped the dark leg"));
            continue;
        };
        let drop_s = (t_d - kill_us) / 1e6;
        if drop_s > 8.0 {
            fails.push(format!("{tag}: the leg was dropped {drop_s:.1} s after the cut (> H + T_rep = 8 s)"));
        }
        let il = intake_lines(&a.log, 0.0);
        let at = |t_us: f64| il.iter().rev().find(|m| m["t"].trim_end_matches('s').parse::<f64>().unwrap() * 1e6 <= t_us);
        let ivl_of = |m: &HashMap<String, String>| m["ivl_us"].parse::<f64>().unwrap();
        let i_old = at(t_d).map(ivl_of).expect("an [INTAKE] line before t_d");
        let after = il.iter().find(|m| m["t"].trim_end_matches('s').parse::<f64>().unwrap() * 1e6 >= t_d + 300_000.0).expect("an [INTAKE] line after t_d");
        let i_new = ivl_of(after);
        let r_old = at(t_d).unwrap()["r_us"].parse::<f64>().unwrap();
        // R follows the live set.
        let r_after: Vec<f64> = rs.iter().filter(|e| e["t_us"] >= t_d && e["t_us"] <= t_d + 5.0e6).map(|e| e["r_us"]).collect();
        if *kill == 1 {
            // Slow-leg death: R takes the fast leg's RTprop within one 5 ms refresh of t_d.
            let ok = rs.iter().any(|e| e["t_us"] >= t_d && e["t_us"] <= t_d + 5_500.0 && e["r_us"] < 0.7 * r_old);
            if !ok {
                fails.push(format!("{tag}: R did not step to the fast leg's RTprop within 5 ms of t_d (R_old {r_old}, events {r_after:?})"));
            }
        } else if r_after.iter().any(|&r| r < 0.9 * r_old) {
            fails.push(format!("{tag}: R moved on the fast leg's death (R_old {r_old}, events {r_after:?})"));
        }
        // The bound the expression gives: N in (t_d, t_d + I_old] satisfies N <= 1 + (I_old/I_new) sqrt(c_d + N).
        let before: Vec<&HashMap<String, f64>> = sigs.iter().filter(|e| e["t_us"] <= t_d).collect();
        let c_d = before.last().map_or(0.0, |e| e["count"]);
        let n_win = sigs.iter().filter(|e| e["t_us"] > t_d && e["t_us"] <= t_d + i_old).count() as f64;
        let bound = 1.0 + (i_old / i_new) * (c_d + n_win).sqrt();
        if n_win > bound {
            fails.push(format!("{tag}: {n_win} signals in (t_d, t_d + I_old] > bound {bound:.2} (I_old {i_old}, I_new {i_new}, c_d {c_d})"));
        }
        // The first signal after t_d is not earlier than the drop_next carried from before t_d.
        if let Some(last) = before.last().filter(|e| t_d - e["t_us"] < i_old) {
            let next = last["t_us"] + last["ivl_us"] / last["count"].max(1.0).sqrt() - 10_000.0;
            if let Some(first) = sigs.iter().find(|e| e["t_us"] > t_d) {
                if first["t_us"] < next {
                    fails.push(format!("{tag}: the first signal after t_d at {:.0} precedes the carried drop_next {next:.0}", first["t_us"]));
                }
            }
        }
        // No oscillation: entries to the dropping state in (t_d, t_d + 3 s] are one interval in force apart.
        let mut entries: Vec<f64> = vec![];
        let mut ep_seen = sigs.iter().rev().find(|e| e["t_us"] <= t_d).map_or(0.0, |e| e["ep"]);
        for e in sigs.iter().filter(|e| e["t_us"] > t_d && e["t_us"] <= t_d + 3.0e6) {
            if e["ep"] > ep_seen {
                entries.push(e["t_us"]);
                ep_seen = e["ep"];
            }
        }
        for w in entries.windows(2) {
            if w[1] - w[0] < i_new - 10_000.0 {
                fails.push(format!("{tag}: dropping-state entries {:.0} us apart < the interval in force {i_new}", w[1] - w[0]));
            }
        }
        // From the test side, over (t_d + 5 s, end).
        let surv = 1 - kill;
        let r_surv_cfg = 2.0 * pair.delay_ms[surv] * 1e3;
        let tgt_surv = q * r_surv_cfg;
        let post: Vec<_> = intake(&a.log).into_iter().filter(|x| x.0 * 1e6 >= t_d + 5.0e6).collect();
        let soj50 = quant(post.iter().map(|x| x.1 as i64).collect(), 0.5) as f64;
        if soj50 > tgt_surv + A1_SLACK_US {
            fails.push(format!("{tag}: survivor intake sojourn p50 {:.1} ms > target {:.1} + 10 ms", soj50 / 1e3, tgt_surv / 1e3));
        }
        let (goodput, c_surv) = (f(&m, "goodput_mbit"), f(&kv(&cap.log, "[INNER] "), "delivered_mbit"));
        if goodput < 0.9 * c_surv {
            fails.push(format!("{tag}: goodput {goodput:.2} < 0.9 x the surviving leg's reference {c_surv:.2} Mbit/s"));
        }
        // The survivor's RTT bound (needs the cap for the wire term): reported, not enforced before commit 3.
        let d = |i: usize| pair.delay_ms[i] * 1e3;
        let base50 = f(&m, "base50_us");
        let base50_surv = if *kill == 1 { base50 } else { base50 + (d(1) - d(0)) };
        let rtt50 = f(&m, "rtt50_us");
        let a2_surv = (1.25 * 1.1 - 1.0) * r_surv_cfg + 4.0 * PKT * 8.0 / RATE_MBIT[surv];
        let rtt_bound = base50_surv + tgt_surv + A1_SLACK_US + a2_surv;
        println!(
            "[T5d] {tag}: t_d={drop_s:.2}s after the cut, R {r_old:.0} -> {:.0} us, I_old {i_old:.0} I_new {i_new:.0}, signals in (t_d, t_d+I_old] = {n_win} (bound {bound:.2}, c_d {c_d}), entries in 3 s = {} | survivor: sojourn p50 {:.1} ms (target {:.1}), goodput {goodput:.2} vs ref {c_surv:.2} | rtt p50 {:.1} ms vs bound {:.1} (needs the cap: {})",
            r_after.last().copied().unwrap_or(r_old), entries.len(), soj50 / 1e3, tgt_surv / 1e3, rtt50 / 1e3, rtt_bound / 1e3,
            if rtt50 <= rtt_bound { "green" } else { "RED" }
        );
    }
    assert!(fails.is_empty(), "{} readings out of bound:\n{}", fails.len(), fails.join("\n"));
}
