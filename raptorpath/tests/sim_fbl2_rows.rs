//! SCRATCH (feedback-law-2, never merged): parameterised sim rows for the
//! screen. Env: ROW_SEEDS (comma list), ROW_PATHS, ROW_LEG0/ROW_LEG1 (SIM_LEG
//! specs), ROW_HINT, ROW_RELIABLE (true/false), ROW_LOSS, ROW_JITTER, ROW_BYTES,
//! ROW_PACE (Mbit, optional), ROW_LIMIT, ROW_OUT (dir for logs/traces), ROW_TAG.
//! One `[ROW]` line per seed.

mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

fn env<T: std::str::FromStr>(k: &str, d: T) -> T {
    std::env::var(k).ok().and_then(|v| v.parse().ok()).unwrap_or(d)
}

fn field<'a>(l: &'a str, k: &str) -> Option<&'a str> {
    l.split(' ').find_map(|w| w.strip_prefix(k))
}

/// (t, src, ack, retx) of the data sender's `[DIAG]` ticks.
fn ticks(log: &str) -> Vec<(f64, u64, u64, u64)> {
    let mut out = Vec::new();
    let mut last = 0;
    for l in log.lines().filter(|l| l.starts_with("[DIAG] t=")) {
        let t = field(l, "t=").and_then(|v| v.trim_end_matches('s').parse().ok()).unwrap_or(0.0);
        let c: Vec<u64> = field(l, "cum=").map(|v| v.split('/').filter_map(|x| x.parse().ok()).collect()).unwrap_or_default();
        let retx = field(l, "retx=").and_then(|v| v.parse().ok()).unwrap_or(0);
        if c.len() != 3 || c[0] <= 1 || c[0] < last {
            continue;
        }
        last = c[0];
        out.push((t, c[0], c[2], retx));
    }
    out
}

fn q(v: &mut [f64], p: f64) -> f64 {
    if v.is_empty() {
        return f64::NAN;
    }
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[((v.len() - 1) as f64 * p).round() as usize]
}

#[test]
fn row() {
    let seeds: Vec<u64> = std::env::var("ROW_SEEDS").unwrap_or("201".into()).split(',').map(|x| x.parse().unwrap()).collect();
    let tag = std::env::var("ROW_TAG").unwrap_or_default();
    let bytes: usize = env("ROW_BYTES", 6_000_000);
    let hint: &'static str = Box::leak(std::env::var("ROW_HINT").unwrap_or("auto".into()).into_boxed_str());
    let boot: f64 = env("ROW_BOOT", 0.0);
    for (k, seed) in seeds.into_iter().enumerate() {
        let mut e: Vec<(&'static str, String)> = Vec::new();
        for (n, v) in [("SIM_LEG0", "ROW_LEG0"), ("SIM_LEG1", "ROW_LEG1")] {
            if let Ok(s) = std::env::var(v) {
                e.push((n, s));
            }
        }
        if let Ok(p) = std::env::var("ROW_PACE") {
            e.push(("SIM_PACE_MBIT", p));
        }
        let r = run(&Scenario {
            seed,
            paths: env("ROW_PATHS", 1),
            bytes,
            hint,
            reliable: std::env::var("ROW_RELIABLE").ok().and_then(|v| v.parse().ok()),
            loss: env("ROW_LOSS", 0.0),
            jitter_ms: env("ROW_JITTER", 0),
            limit_s: env("ROW_LIMIT", 40),
            port: env::<u16>("ROW_PORT", 46_000) + 4 * k as u16,
            env: e,
        });
        if let Ok(d) = std::env::var("ROW_OUT") {
            std::fs::create_dir_all(&d).unwrap();
            let p = std::path::Path::new(&d);
            std::fs::write(p.join(format!("{tag}_s{seed}.log")), &r.log).unwrap();
            std::fs::write(p.join(format!("{tag}_s{seed}.trace")), &r.trace_q).unwrap();
        }
        let tk = ticks(&r.log);
        let t_src = |a: u64| -> Option<f64> {
            let i = tk.partition_point(|d| d.1 < a);
            if i == 0 {
                return tk.first().map(|d| d.0);
            }
            let (p, n) = (&tk[i - 1], tk.get(i)?);
            let f = if n.1 > p.1 { (a - p.1) as f64 / (n.1 - p.1) as f64 } else { 0.0 };
            Some(p.0 + (n.0 - p.0) * f)
        };
        let mut dly: Vec<f64> = tk.iter().filter(|d| d.0 >= boot && d.2 > 0).filter_map(|d| Some((d.0 - t_src(d.2)?).max(0.0))).collect();
        let retx = tk.last().map_or(0, |d| d.3);
        let sums: Vec<String> = r.log.lines().filter(|l| l.starts_with("[FBL2] ev=sum")).map(|l| l["[FBL2] ev=sum ".len()..].replace(' ', ",")).collect();
        let chan: Vec<&str> = r.log.lines().filter(|l| l.starts_with("[FBL2] ev=chan")).collect();
        let last_ch = |c: &str| chan.iter().rev().find(|l| l.contains(&format!("ch={c} "))).and_then(|l| field(l, "full=")).unwrap_or("0").to_string();
        println!(
            "[ROW] tag={tag} seed={seed} outcome={} virt_s={:.4} good_mbit={:.3} ticks={} dly_p50_ms={:.1} dly_p99_ms={:.1} retx={retx} sack_full={} nack_full={} fbl2={}",
            r.outcome,
            r.virt_s,
            bytes as f64 * 8.0 / 1e6 / r.virt_s.max(1e-9),
            tk.len(),
            q(&mut dly.clone(), 0.5) * 1e3,
            q(&mut dly, 0.99) * 1e3,
            last_ch("sack"),
            last_ch("nack"),
            sums.join("|"),
        );
    }
}
