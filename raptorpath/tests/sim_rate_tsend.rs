//! T-send's sim screen (`docs/derivations/rate-startup-tsend.md` §5, registered before any row).
//!
//! R04's cap reads t_sym from the 2 s report tick's EWMA, so `rsat` reads 1.0 ("no cap") until
//! about 3.5 s (defect D2, `gate-realtime-goodput.md` §3.3). `RWM_RATE_TSEND` (default on; `=0` is the off arm) reads t_sym from
//! the path's send counter over the A* anchor's horizon (paper §4.4).
//!
//! * `tsend_screen` (`RTS_SIM=1`, a measurement, otherwise a no-op): the c2 cells of §5, each with
//!   the switch off and on. `RTS_ONLY=a,b` selects cells by exact name, `RTS_SEEDS=42,7,1` the
//!   seeds, `RTS_TSEND=0` or `1` one arm, `RTS_DUMP=<dir>` keeps each child's log.
//! * `tsend_caps_by_half_second` (the executes test): Realtime, gate on, 10 MB, seed 42; off, the
//!   cap is absent through 1 s; on, it exists by the 0.5 s tick and the meter reads.
//!
//! Run: `cargo test --release -p raptorpath --features sim,test-seams --test sim_rate_tsend --
//! --nocapture` with `RUSTFLAGS="--cfg tokio_unstable"`.
mod sim_support;
use sim_support::{run, ChildRun, Scenario};

#[test]
fn child() {
    sim_support::child();
}

/// c2: 100 Mbit/s, 5 ± 3 ms each way, GE 1.3 %/50 % on the data direction, 1.5 MB queue.
const C2: &str = "100,5,3,0.0253,1500000,2";
const MB: usize = 1_000_000;

fn cell(seed: u64, hint: &'static str, bbr: bool, gate: bool, tsend: bool, bytes: usize, port: u16) -> Scenario {
    let mut env: Vec<(&'static str, String)> = vec![("SIM_LEG0", C2.into()), ("SIM_WALL_S", "1800".into())];
    if bbr {
        env.push(("RWM_QUIC_CC", "bbr_rs".into()));
    }
    if gate {
        env.push(("RWM_HOFF_GATE", "1".into()));
    }
    // T-send is the default: the on arm leaves the env unset, so the executes test below
    // witnesses the default itself; the off arm sets `=0`.
    if !tsend {
        env.push(("RWM_RATE_TSEND", "0".into()));
    }
    Scenario { seed, paths: 1, bytes, hint, reliable: Some(true), loss: 0.0, jitter_ms: 0, limit_s: 120, port, env }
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

fn share(v: &[bool]) -> f64 {
    if v.is_empty() {
        return f64::NAN;
    }
    v.iter().filter(|&&b| b).count() as f64 / v.len() as f64
}

/// A data-sender `[SPAN]` tick.
#[derive(Debug, Clone)]
struct Span {
    t: f64,
    rsat: f64,
    /// The anchor term's bound (`rlaw=a:<winner>/<bound>`).
    a_bound: String,
    /// `tsend=x<x̂>/h<H ms>/s<8·SRTT ms>`; NaN with the switch off.
    x: f64,
    h: f64,
    s8: f64,
}

#[derive(Debug)]
struct Read {
    outcome: String,
    virt_s: f64,
    /// First tick with rsat < 1, and x̂ on it.
    first_cap: f64,
    x_first: f64,
    /// rsat = 1.0 on every tick with t < 3.5 s (P0).
    nocap_to_3_5: bool,
    /// Share of ticks in [0.5 s, end of sending] with rsat < 1 (P1b), and with H's floor binding (P1c).
    cap_share: f64,
    h_floor: f64,
    /// Share of ticks in [0.5, 3.5) whose anchor term is bound at `cap` (P2d).
    cap_bound: f64,
    /// Repair per source over [0, 2), [0, 5), [5, end), [0, end).
    cs02: f64,
    cs05: f64,
    cs5e: f64,
    cs_all: f64,
    /// Source sent by 2 s and 5 s.
    src2: f64,
    src5: f64,
    /// Median `[HOFF] spare_bind` over ticks at t ≥ 2 s (gate cells).
    sb: f64,
    end_s: f64,
}

fn read(r: &ChildRun) -> Read {
    // Both peers print `[DIAG]` then `[HOFF]`/`[SPAN]` from one report call; a `[DIAG]` whose
    // source total is below the running maximum is the receiver's, and so are the lines after it.
    let mut data = true;
    let mut end_s = 0.0;
    let mut cum: Vec<(f64, f64, f64)> = vec![(0.0, 0.0, 0.0)];
    let mut spans: Vec<Span> = vec![];
    let mut sb: Vec<f64> = vec![];
    for ln in r.log.lines() {
        if let Some(t) = tick(ln, "[DIAG]") {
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
            if !data {
                continue;
            }
            let Some(rsat) = field(ln, " rsat=") else { continue };
            let a_bound = ln
                .find(" rlaw=a:")
                .map(|i| ln[i + 8..].split(',').next().unwrap_or("").split('/').nth(1).unwrap_or("").to_string())
                .unwrap_or_default();
            spans.push(Span {
                t,
                rsat,
                a_bound,
                x: field(ln, " tsend=x").unwrap_or(f64::NAN),
                h: ln.find(" tsend=").and_then(|i| field(&ln[i..], "/h")).unwrap_or(f64::NAN),
                s8: ln.find(" tsend=").and_then(|i| field(&ln[i..], "/s")).unwrap_or(f64::NAN),
            });
        } else if let Some(t) = tick(ln, "[HOFF]") {
            if data && t >= 2.0 {
                if let Some(i) = ln.find(" p0[") {
                    sb.push(field(&ln[i..], " spare_bind=").unwrap_or(f64::NAN));
                }
            }
        }
    }
    let at = |t: f64| *cum.iter().rev().find(|c| c.0 <= t + 1e-9).unwrap();
    let last = *cum.last().unwrap();
    let ratio = |c: f64, s: f64| if s > 0.0 { c / s } else { f64::NAN };
    let (c2, c5) = (at(2.0), at(5.0));
    let first = spans.iter().find(|s| s.rsat < 1.0);
    let act: Vec<&Span> = spans.iter().filter(|s| s.t >= 0.5 - 1e-9 && s.t <= end_s + 1e-9).collect();
    let early: Vec<&Span> = spans.iter().filter(|s| s.t >= 0.5 - 1e-9 && s.t < 3.5 - 1e-9).collect();
    Read {
        outcome: r.outcome.clone(),
        virt_s: r.virt_s,
        first_cap: first.map_or(f64::NAN, |s| s.t),
        x_first: first.map_or(f64::NAN, |s| s.x),
        nocap_to_3_5: spans.iter().any(|s| s.t < 3.5) && spans.iter().filter(|s| s.t < 3.5 - 1e-9).all(|s| s.rsat == 1.0),
        cap_share: share(&act.iter().map(|s| s.rsat < 1.0).collect::<Vec<_>>()),
        h_floor: share(&act.iter().map(|s| s.h == 500.0 && s.s8 < 500.0).collect::<Vec<_>>()),
        cap_bound: share(&early.iter().map(|s| s.a_bound == "cap").collect::<Vec<_>>()),
        cs02: ratio(c2.2, c2.1),
        cs05: ratio(c5.2, c5.1),
        cs5e: ratio(last.2 - c5.2, last.1 - c5.1),
        cs_all: ratio(last.2, last.1),
        src2: c2.1,
        src5: c5.1,
        sb: med(sb),
        end_s,
    }
}

fn line(name: &str, tsend: bool, seed: u64, x: &Read) -> String {
    format!(
        "RTS {name:<10} tsend={} seed={seed} {} virt={:.3}s first_cap={:.2}s x_first={:.0} nocap<3.5={} cap_share={:.3} h_floor={:.3} cap_bound={:.3} cs02={:.4} cs05={:.4} cs5e={:.4} cs_all={:.4} src2={:.0} src5={:.0} spare_bind={:.3} end={:.2}s",
        u8::from(tsend), x.outcome, x.virt_s, x.first_cap, x.x_first, x.nocap_to_3_5, x.cap_share, x.h_floor, x.cap_bound,
        x.cs02, x.cs05, x.cs5e, x.cs_all, x.src2, x.src5, x.sb, x.end_s
    )
}

/// The cells of §5: (name, hint, `bbr_rs`, gate).
const CELLS: [(&str, &str, bool, bool); 6] = [
    ("rt_g", "realtime", true, true),
    ("rt_ng", "realtime", true, false),
    ("au_g", "auto", true, true),
    ("au_ng", "auto", true, false),
    ("rt_main", "realtime", false, false),
    ("bulk_main", "bulk", false, false),
];

#[test]
fn tsend_screen() {
    if std::env::var_os("RTS_SIM").is_none() {
        return;
    }
    let only = std::env::var("RTS_ONLY").ok();
    let seeds: Vec<u64> = std::env::var("RTS_SEEDS").unwrap_or_else(|_| "42,7,1".into()).split(',').map(|s| s.parse().unwrap()).collect();
    let arms: Vec<bool> = match std::env::var("RTS_TSEND").ok().as_deref() {
        Some("0") => vec![false],
        Some("1") => vec![true],
        _ => vec![false, true],
    };
    for (i, (name, hint, bbr, gate)) in CELLS.into_iter().enumerate() {
        if only.as_deref().is_some_and(|o| !o.split(',').any(|p| p == name)) {
            continue;
        }
        for &seed in &seeds {
            for &ts in &arms {
                let sc = cell(seed, hint, bbr, gate, ts, 100 * MB, 49_000 + 10 * i as u16 + u16::from(ts));
                match std::panic::catch_unwind(|| run(&sc)) {
                    Ok(r) => {
                        if let Some(d) = std::env::var_os("RTS_DUMP") {
                            let _ = std::fs::write(std::path::Path::new(&d).join(format!("{name}-t{}-{seed}.log", u8::from(ts))), &r.log);
                        }
                        println!("{}", line(name, ts, seed, &read(&r)));
                    }
                    Err(_) => println!("RTS {name} tsend={} seed={seed} CHILD FAILED", u8::from(ts)),
                }
            }
        }
    }
}

/// The executes test: on the c2 Realtime cell with the gate on, the shipped law has no cap
/// through 1 s (D2 reproduces), and T-send's cap exists by the 0.5 s tick, read off a fed meter.
#[test]
fn tsend_caps_by_half_second() {
    let off = run(&cell(42, "realtime", true, true, false, 10 * MB, 49_400));
    let on = run(&cell(42, "realtime", true, true, true, 10 * MB, 49_410));
    assert_eq!(off.outcome, "client_ok");
    assert_eq!(on.outcome, "client_ok");
    let (xo, xn) = (read(&off), read(&on));
    println!("{}\n{}", line("ci", false, 42, &xo), line("ci", true, 42, &xn));
    assert!(xo.first_cap.is_nan() || xo.first_cap >= 1.0, "RWM_RATE_TSEND=0: the cap must be absent before 1 s (D2): {xo:?}");
    assert!(xo.x_first.is_nan(), "RWM_RATE_TSEND=0: no tsend token: {xo:?}");
    assert!(xn.first_cap <= 0.5 + 1e-9, "default (env unset): the cap must exist by the 0.5 s tick: {xn:?}");
    assert!(xn.x_first > 0.0, "default (env unset): the meter must read on that tick (executes witness of the default): {xn:?}");
}
