//! Does the hand-off gate's spare predicate bind by turn size or by hint?
//! (`docs/derivations/gate-realtime-goodput.md` §9, branch gate-realtime-goodput.)
//!
//! On the VM's c2 link the predicate's bind (`spare_bind`, sends staged while
//! spare = 0) reads 0.020 at Realtime and 0.990 at Auto. The predicate is latched
//! per producer turn (`hoff_gate.rs` `begin_turn`), and the turn size is set by
//! `use_packing` (Realtime) and `emit_batch_on` (batching off at ρ < 1 and at
//! Realtime). These cells hold the hint fixed and move the turn size.
//!
//! * `turn_size_sweep` (`GRTG_SIM=1`, a measurement, otherwise a no-op): the
//!   witness cell (Realtime and Auto, gate on and off), the turn-size sweep at
//!   Auto (`RWM_EMIT_BURST` 1..64, the one-symbol turn through the batched path), ρ < 1, the 70 % paced
//!   headroom control and the frames-above-β cell (reg-handoff-gate §11.6).
//!   `GRTG_ONLY=a,b` selects cells by exact name; `GRTG_SEEDS=42,7` the seeds;
//!   `GRTG_DUMP=<dir>` keeps each child's log. Added after the first rows (doc
//!   §9.1): ρ < 1 gate off and on a loss-free link, frames at k = 200 and 400.
//! * `spare_bind_follows_turn_size_not_hint` (CI): the bounding test.
//!
//! The sim's clock is paused and the producer's backpressure poll is 1 ms, so
//! refusals arrive on a regular grid: the cells show which turn the predicate
//! reads and that the gate's code executes, not the VM's refusal statistics.
//!
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test
//! sim_gate_turn_size -- --nocapture` with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, ChildRun, Scenario};

#[test]
fn child() {
    sim_support::child();
}

/// c2: 100 Mbit/s, 5 ± 3 ms each way, GE 1.3 %/50 % on the data direction
/// (stationary loss 0.013/0.513 = 2.53 %, mean loss run 2), netem's default
/// 1000-packet queue (1.5 MB).
const C2: &str = "100,5,3,0.0253,1500000,2";

fn cell(seed: u64, hint: &'static str, reliable: bool, gate: bool, bytes: usize, port: u16, extra: &[(&'static str, &str)]) -> Scenario {
    let mut env: Vec<(&'static str, String)> = vec![
        ("SIM_LEG0", C2.into()),
        ("RWM_QUIC_CC", "bbr_rs".into()),
        ("SIM_WALL_S", "1800".into()),
    ];
    // Explicit both ways: unset is the gate on since ADR-0086.
    env.push(("RWM_HOFF_GATE", if gate { "1" } else { "0" }.into()));
    env.extend(extra.iter().map(|(k, v)| (*k, v.to_string())));
    Scenario {
        seed,
        paths: 1,
        bytes,
        hint,
        reliable: Some(reliable),
        loss: 0.0,
        jitter_ms: 0,
        limit_s: 120,
        port,
        env,
    }
}

fn field(line: &str, key: &str) -> Option<f64> {
    let i = line.find(key)? + key.len();
    let v: String = line[i..].chars().take_while(|c| c.is_ascii_digit() || *c == '.' || *c == '-').collect();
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

/// One run's readings. Ticks are 0.25 s; "late" is t ≥ `from_s`.
#[derive(Debug)]
struct Read {
    outcome: String,
    virt_s: f64,
    /// Median per-tick `hand_bind`, `spare_bind`, turns per tick, L (ms), β, over late ticks.
    hb: f64,
    sb: f64,
    turns: f64,
    l_ms: f64,
    beta: f64,
    /// Share of late ticks with `hand_bind` > 0, and the first tick with it.
    hb_pos: f64,
    first_hb: f64,
    /// Repair per source over the late ticks, and over t < 2 s.
    cs_late: f64,
    cs_early: f64,
    /// Source symbols sent by t = 2 s.
    src2: f64,
    /// Share of late `[SPAN]` ticks with rr < 0.05.
    rr_low: f64,
    /// The last tick at which the data sender's source total grew, and the median
    /// `spare_bind` and turns per tick over late ticks up to it (the sending phase; a
    /// ρ < 1 run whose object never completes idles to the time limit after it).
    end_s: f64,
    sb_act: f64,
    turns_act: f64,
    /// The full reading (paper §6.8): median per-tick `full_share` and
    /// `full_time` over late ticks, and `full_share` over the sending phase.
    fs: f64,
    ft: f64,
    fs_act: f64,
}

fn read(r: &ChildRun, from_s: f64) -> Read {
    let (mut hb, mut sb, mut turns, mut l, mut beta) = (vec![], vec![], vec![], vec![], vec![]);
    let (mut fs, mut ft) = (vec![], vec![]);
    let mut act: Vec<(f64, f64, f64, f64)> = vec![];
    // Both peers print `[DIAG]` then `[HOFF]` (and `[SPAN]`) from one report call
    // (`diag.rs` `report`). The receiver's sender sends only acks and its perf ack (a
    // few source symbols), so a `[DIAG]` whose source total is below the running
    // maximum is the receiver's, and the lines after it up to the next `[DIAG]` are too.
    let mut data = true;
    let mut end_s = 0.0;
    let (mut pos, mut nh, mut first_hb) = (0usize, 0usize, f64::NAN);
    let mut cum: Vec<(f64, f64, f64)> = vec![(0.0, 0.0, 0.0)];
    let (mut rr_low, mut nr) = (0usize, 0usize);
    for ln in r.log.lines() {
        if let Some(t) = tick(ln, "[HOFF]") {
            if !data {
                continue;
            }
            let Some(i) = ln.find(" p0[") else { continue };
            let p = &ln[i..];
            let h = field(p, " hand_bind=").unwrap_or(f64::NAN);
            if h > 0.0 && first_hb.is_nan() {
                first_hb = t;
            }
            if t >= from_s {
                hb.push(h);
                sb.push(field(p, " spare_bind=").unwrap_or(f64::NAN));
                turns.push(field(p, " n=").unwrap_or(f64::NAN));
                fs.push(field(p, " full_share=").unwrap_or(f64::NAN));
                ft.push(field(p, " full_time=").unwrap_or(f64::NAN));
                act.push((t, *sb.last().unwrap(), *turns.last().unwrap(), *fs.last().unwrap()));
                l.push(field(p, " L=").unwrap_or(f64::NAN));
                beta.push(field(p, " beta=").unwrap_or(f64::NAN));
                nh += 1;
                pos += usize::from(h > 0.0);
            }
        } else if let Some(t) = tick(ln, "[DIAG]") {
            if let Some(i) = ln.find(" cum=") {
                let v: Vec<f64> = ln[i + 5..].split([' ', '/']).take(2).filter_map(|x| x.parse().ok()).collect();
                if v.len() == 2 {
                    let prev = cum.last().unwrap().1;
                    data = v[0] >= prev;
                    if data {
                        if v[0] > prev {
                            end_s = t;
                        }
                        cum.push((t, v[0], v[1]));
                    }
                }
            }
        } else if let Some(t) = tick(ln, "[SPAN]") {
            if data && t >= from_s {
                if let Some(rr) = field(ln, " rr=") {
                    nr += 1;
                    rr_low += usize::from(rr < 0.05);
                }
            }
        }
    }
    let at = |t: f64| *cum.iter().rev().find(|c| c.0 <= t + 1e-9).unwrap();
    let last = *cum.last().unwrap();
    let (e, s) = (at(2.0), at(from_s));
    let ratio = |c: f64, s: f64| if s > 0.0 { c / s } else { f64::NAN };
    Read {
        outcome: r.outcome.clone(),
        virt_s: r.virt_s,
        hb: med(hb),
        sb: med(sb),
        turns: med(turns),
        l_ms: med(l),
        beta: med(beta),
        hb_pos: pos as f64 / nh.max(1) as f64,
        first_hb,
        cs_late: ratio(last.2 - s.2, last.1 - s.1),
        cs_early: ratio(e.2, e.1),
        src2: e.1,
        rr_low: rr_low as f64 / nr.max(1) as f64,
        end_s,
        sb_act: med(act.iter().filter(|a| a.0 <= end_s).map(|a| a.1).collect()),
        turns_act: med(act.iter().filter(|a| a.0 <= end_s).map(|a| a.2).collect()),
        fs: med(fs),
        ft: med(ft),
        fs_act: med(act.iter().filter(|a| a.0 <= end_s).map(|a| a.3).collect()),
    }
}

fn line(name: &str, seed: u64, x: &Read) -> String {
    format!(
        "TURN {name:<14} seed={seed} {} virt={:.2}s turns/tick={:.0} hand_bind={:.3} (>0 on {:.2} of ticks, first {:.2}s) spare_bind={:.3} L={:.2}ms beta={:.1} cod/src<2s={:.3} late={:.3} src@2s={:.0} rr<0.05={:.2} sending_to={:.2}s: turns/tick={:.0} spare_bind={:.3} full_share={:.3} full_time={:.3} full_share_sending={:.3}",
        x.outcome, x.virt_s, x.turns, x.hb, x.hb_pos, x.first_hb, x.sb, x.l_ms, x.beta, x.cs_early, x.cs_late, x.src2, x.rr_low,
        x.end_s, x.turns_act, x.sb_act, x.fs, x.ft, x.fs_act
    )
}

const MB: usize = 1_000_000;

/// The cells, by name: (name, hint, ρ = 1, gate, bytes, extra env, late-from s).
fn cells() -> Vec<(&'static str, &'static str, bool, bool, usize, Vec<(&'static str, &'static str)>, f64)> {
    let mut v = vec![
        // (a) the witness cell
        ("a_rt_gate", "realtime", true, true, 40 * MB, vec![], 2.0),
        ("a_rt_nogate", "realtime", true, false, 40 * MB, vec![], 2.0),
        ("a_auto_gate", "auto", true, true, 60 * MB, vec![], 2.0),
        ("a_auto_nogate", "auto", true, false, 60 * MB, vec![], 2.0),
        // (b) turn size at a fixed hint
        ("b_auto_b1", "auto", true, true, 60 * MB, vec![("RWM_EMIT_BURST", "1")], 2.0),
        ("b_auto_rho", "auto", false, true, 60 * MB, vec![], 2.0),
        ("b_rt_rho", "realtime", false, true, 40 * MB, vec![], 2.0),
    ];
    for (name, k) in [("b_auto_b2", "2"), ("b_auto_b4", "4"), ("b_auto_b8", "8"), ("b_auto_b16", "16"), ("b_auto_b32", "32")] {
        v.push((name, "auto", true, true, 60 * MB, vec![("RWM_EMIT_BURST", k)], 2.0));
    }
    // (c) headroom: the object fed at 70 % of the link
    v.push(("c_rt_pace70", "realtime", true, true, 30 * MB, vec![("RWM_PERF_RATE_MBIT", "70")], 2.0));
    v.push(("c_auto_pace70", "auto", true, true, 30 * MB, vec![("RWM_PERF_RATE_MBIT", "70")], 2.0));
    // (c) frames above β: a 3 s saturating lead-in (bbr_rs leaves Startup), then k datagrams every 33 ms
    // for 6 s. Realtime chunks carry 494 B; the lead is 70 000 chunks (≈ 2.8 s at 100 Mbit/s).
    for (name, burst, bytes) in [
        ("c_frames10", "10/33+70000", (70_000 + 10 * 182) * 494),
        ("c_frames20", "20/33+70000", (70_000 + 20 * 182) * 494),
        ("c_frames40", "40/33+70000", (70_000 + 40 * 182) * 494),
    ] {
        v.push((name, "realtime", true, true, bytes, vec![("RWM_PERF_BURST", burst)], 4.0));
        let nogate: &'static str = Box::leak(format!("{name}_ng").into_boxed_str());
        v.push((nogate, "realtime", true, false, bytes, vec![("RWM_PERF_BURST", burst)], 4.0));
    }
    // Post hoc, added after the seed-42 rows (doc §9.1). The ρ < 1 stall: the same cells gate off.
    v.push(("b_auto_rho_ng", "auto", false, false, 60 * MB, vec![], 2.0));
    v.push(("b_rt_rho_ng", "realtime", false, false, 40 * MB, vec![], 2.0));
    // The ρ < 1 completion control: the same cells, gate on, on a loss-free link.
    v.push(("b_auto_rho_nl", "auto", false, true, 60 * MB, vec![("SIM_LEG0", "100,5,3,0,1500000")], 2.0));
    v.push(("b_rt_rho_nl", "realtime", false, true, 40 * MB, vec![("SIM_LEG0", "100,5,3,0,1500000")], 2.0));
    // Frames above β, revised setup: k = 10..40 sat below the frame-phase β (≈ 108), so k = 200 and 400
    // (24 and 48 Mbit/s of payload every 33 ms, headroom kept).
    for (name, burst, bytes) in [
        ("c_frames200", "200/33+70000", (70_000 + 200 * 182) * 494),
        ("c_frames400", "400/33+70000", (70_000 + 400 * 182) * 494),
    ] {
        v.push((name, "realtime", true, true, bytes, vec![("RWM_PERF_BURST", burst)], 4.0));
        let nogate: &'static str = Box::leak(format!("{name}_ng").into_boxed_str());
        v.push((nogate, "realtime", true, false, bytes, vec![("RWM_PERF_BURST", burst)], 4.0));
    }
    // The full reading's registration (paper §6.8, `turn-size-full-reading.md`): the same link at
    // turn sizes 1, 8 and 64 with headroom (paced 70 %), and frames above β at the Auto hint (1196 B
    // chunks; the lead is 20 000 chunks, ≈ 1.9 s at 100 Mbit/s), so the turn size moves at one hint.
    for (k, env) in [("b1", ("RWM_EMIT_BURST", "1")), ("b8", ("RWM_EMIT_BURST", "8")), ("b64", ("RWM_EMIT_BURST", "64"))] {
        let n = |s: &str| -> &'static str { Box::leak(format!("{s}_{k}").into_boxed_str()) };
        v.push((n("f_pace70"), "auto", true, true, 30 * MB, vec![("RWM_PERF_RATE_MBIT", "70"), env], 2.0));
        v.push((n("f_frames200"), "auto", true, true, (20_000 + 200 * 182) * 1196, vec![("RWM_PERF_BURST", "200/33+20000"), env], 3.0));
        // ρ = 1 on the loss-free link, beside `b_*_rho_nl` (ρ < 1, one-symbol turns).
        v.push((n("f_nl"), "auto", true, true, 60 * MB, vec![("SIM_LEG0", "100,5,3,0,1500000"), env], 2.0));
    }
    v
}

#[test]
fn turn_size_sweep() {
    if std::env::var_os("GRTG_SIM").is_none() {
        return;
    }
    let only = std::env::var("GRTG_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("GRTG_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    for (i, (name, hint, rel, gate, bytes, extra, from)) in cells().into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        for &seed in &seeds {
            let sc = cell(seed, hint, rel, gate, bytes, 48_000 + 10 * i as u16, &extra);
            match std::panic::catch_unwind(|| run(&sc)) {
                Ok(r) => {
                    // `GRTG_DUMP=<dir>`: keep the child's log for reading outside the test.
                    if let Some(d) = std::env::var_os("GRTG_DUMP") {
                        let _ = std::fs::write(std::path::Path::new(&d).join(format!("{name}-{seed}.log")), &r.log);
                    }
                    println!("{}", line(name, seed, &read(&r, from)))
                }
                Err(_) => println!("TURN {name} seed={seed} CHILD FAILED"),
            }
        }
    }
}

/// The bounding test: on one saturated c2 cell, the predicate's bind follows the
/// turn size, not the hint. Per-symbol turns read low whether the hint is Realtime
/// or Auto; 64-symbol bursts at Auto read high. When D1 is fixed (W-pred or
/// batching at every δ and ρ) the low reading rises and this test is re-pinned.
///
/// The full reading (paper §6.8) on the same three cells is the turn-free twin:
/// it reads the same at every turn size (registered in
/// `turn-size-full-reading.md` §3, line A1: each ≥ 0.90, spread ≤ 0.05).
#[test]
fn spare_bind_follows_turn_size_not_hint() {
    let run_sb = |name: &str, hint: &'static str, extra: &[(&'static str, &str)], port: u16| {
        let r = run(&cell(42, hint, true, true, 20 * MB, port, extra));
        assert_eq!(r.outcome, "client_ok", "{name}");
        let x = read(&r, 1.0);
        println!("{}", line(name, 42, &x));
        assert!(x.hb > 0.0 && x.l_ms.is_finite(), "{name}: the gate must close and print L (executes witness): {x:?}");
        (x.sb, x.fs)
    };
    let (rt, rt_f) = run_sb("rt_symbol", "realtime", &[], 48_400);
    let (auto1, auto1_f) = run_sb("auto_symbol", "auto", &[("RWM_EMIT_BURST", "1")], 48_410);
    let (auto64, auto64_f) = run_sb("auto_burst64", "auto", &[], 48_420);
    assert!(rt <= 0.10, "Realtime per-symbol spare_bind {rt:.3} > 0.10");
    assert!(auto1 <= 0.10, "Auto per-symbol spare_bind {auto1:.3} > 0.10: the step is not turn size alone");
    assert!((rt - auto1).abs() <= 0.10, "per-symbol turns read differently by hint: {rt:.3} against {auto1:.3}");
    assert!(auto64 >= 0.80, "Auto 64-burst spare_bind {auto64:.3} < 0.80");
    // A1 (turn-size-full-reading.md §3.1): the full reading is read as a median over ten seeds, the three cells per seed
    // (seed 42's are the ones above). Main reads 0.955 / 0.955 / 0.947 and a median spread of 0.017.
    let seeds = [42u64, 7, 1, 2, 3, 301, 302, 303, 304, 305];
    let mut rows: Vec<[f64; 3]> = vec![[rt_f, auto1_f, auto64_f]];
    for (i, &seed) in seeds.iter().enumerate().skip(1) {
        let base = 48_500 + 40 * i as u16;
        let one = |hint: &'static str, extra: &[(&'static str, &str)], port: u16| {
            let r = run(&cell(seed, hint, true, true, 20 * MB, port, extra));
            assert_eq!(r.outcome, "client_ok", "seed {seed} {hint}");
            read(&r, 1.0).fs
        };
        rows.push([one("realtime", &[], base), one("auto", &[("RWM_EMIT_BURST", "1")], base + 10), one("auto", &[], base + 20)]);
    }
    let median = |mut v: Vec<f64>| {
        v.sort_by(|a, b| a.partial_cmp(b).unwrap());
        (v[v.len() / 2 - 1] + v[v.len() / 2]) / 2.0
    };
    let spreads: Vec<f64> = rows.iter().map(|r| r.iter().cloned().fold(f64::MIN, f64::max) - r.iter().cloned().fold(f64::MAX, f64::min)).collect();
    let cells: Vec<f64> = (0..3).map(|c| median(rows.iter().map(|r| r[c]).collect())).collect();
    let spread = median(spreads.clone());
    println!("A1 median over {} seeds: cells {cells:?}, per-seed spreads {spreads:.3?}, median spread {spread:.3}", seeds.len());
    assert!(cells.iter().all(|v| *v >= 0.90), "full_share on a saturated link must read full at every turn size: medians {cells:?}");
    assert!(spread <= 0.05, "full_share moved with the turn size: median spread {spread:.3} over {} seeds ({spreads:.3?})", seeds.len());
}

/// A1's full-share reading on the bounding test's three cells over several seeds (a measurement, a no-op
/// unless `GRTG_A1=1`; `GRTG_A1_SEEDS=42,7,1,301` the seeds). Prints one `A1` line per seed: the three
/// readings and their spread. The bound of `spare_bind_follows_turn_size_not_hint` is derived from these lines
/// on main (`turn-size-full-reading.md` §3).
#[test]
fn a1_full_share_spread_over_seeds() {
    if std::env::var_os("GRTG_A1").is_none() {
        return;
    }
    let seeds: Vec<u64> = std::env::var("GRTG_A1_SEEDS").unwrap_or_else(|_| "42".into()).split(',').map(|s| s.parse().unwrap()).collect();
    for (i, seed) in seeds.into_iter().enumerate() {
        let one = |hint: &'static str, extra: &[(&'static str, &str)], port: u16| {
            let r = run(&cell(seed, hint, true, true, 20 * MB, port, extra));
            assert_eq!(r.outcome, "client_ok", "seed {seed} {hint}");
            read(&r, 1.0).fs
        };
        let base = 48_500 + 40 * i as u16;
        let f = [one("realtime", &[], base), one("auto", &[("RWM_EMIT_BURST", "1")], base + 10), one("auto", &[], base + 20)];
        let spread = f.iter().cloned().fold(f64::MIN, f64::max) - f.iter().cloned().fold(f64::MAX, f64::min);
        println!("A1 seed={seed} rt_symbol={:.3} auto_symbol={:.3} auto_burst64={:.3} spread={spread:.3}", f[0], f[1], f[2]);
    }
}
