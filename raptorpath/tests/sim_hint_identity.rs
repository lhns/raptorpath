//! The behaviour twin of `hint_deny_list.rs`: a hint is a named point on the
//! dials (δ, ρ), so with δ and ρ set explicitly the hint must change nothing.
//! For each preset's δ (`RWM_DELTA`) and each ρ side (`window_reliable` set
//! explicitly), the three hints run the same seed and their socket traces
//! must be byte-identical. Today they are not (symbol size, packing, the
//! duplicate send, Copa's queue target): each differing field is a hint-keyed
//! site, including the ones a source scan cannot name.
//!
//! `#[ignore]`d until the debt is gone (roadmap `model-fix-hint-keyed-paths`).
//! Run it to list the divergences: `cargo test --release -p raptorpath
//! --features sim,test-seams --test sim_hint_identity -- --ignored --nocapture`
//! with `RUSTFLAGS="--cfg tokio_unstable"`. It prints, per pair, the first
//! differing trace line and the first differing log lines (lines that name
//! the hint are dropped from the log comparison: a label is not a behaviour).
mod sim_support;
use sim_support::{run, ChildRun, Scenario};

#[test]
fn child() {
    sim_support::child();
}

const HINTS: [&str; 3] = ["bulk", "auto", "realtime"];

/// An arm: (label, paths, extra env). N = 2 reaches the duplicate send and the
/// scheduler's per-path state; the legacy arm (quinn BBR, no gate) lets Copa's
/// queue target reach the wire.
const ARMS: &[(&str, u16, &[(&str, &str)])] = &[
    ("N=1", 1, &[]),
    ("N=2", 2, &[]),
    ("N=1 legacy", 1, &[("RWM_QUIC_CC", "bbr"), ("RWM_HOFF_GATE", "0")]),
];

fn cell(hint: &'static str, delta: &str, rho1: bool, paths: u16, extra: &[(&'static str, &'static str)], port: u16) -> ChildRun {
    let mut env = vec![("RWM_DELTA", delta.to_string()), ("SIM_WALL_S", "600".into())];
    env.extend(extra.iter().map(|(k, v)| (*k, v.to_string())));
    run(&Scenario {
        seed: 11,
        paths,
        bytes: 3_000_000,
        hint,
        reliable: Some(rho1),
        loss: 0.01,
        jitter_ms: 2,
        limit_s: 60,
        port,
        env,
    })
}

/// The log without lines that carry the hint's own name.
fn neutral(log: &str) -> Vec<&str> {
    log.lines()
        .filter(|l| {
            let x = l.to_lowercase();
            !HINTS.iter().any(|h| x.contains(h))
        })
        .collect()
}

fn first_diff<'a>(a: &[&'a str], b: &[&'a str], k: usize) -> Vec<String> {
    let n = a.iter().zip(b).take_while(|(x, y)| x == y).count();
    (n..(n + k).min(a.len().max(b.len())))
        .map(|i| format!("    line {i}:\n      a: {:?}\n      b: {:?}", a.get(i), b.get(i)))
        .collect()
}

#[test]
#[ignore = "fails until the hint-keyed sites are retired (roadmap model-fix-hint-keyed-paths): \
            run with --ignored to list the divergences"]
fn every_hint_is_the_same_machine_at_the_same_dial_point() {
    let mut fails = Vec::new();
    let mut port = 49_100;
    for (arm, paths, extra) in ARMS {
    for (point, delta) in [("Bulk", "0.005"), ("Auto", "0.5"), ("Realtime", "50")] {
        for rho1 in [true, false] {
            // One port per cell: the runs are sequential, and the bound port is
            // written into the trace (`BIND`), so the hints must share it.
            port += 10;
            let runs: Vec<(&str, ChildRun)> =
                HINTS.iter().map(|h| (*h, cell(h, delta, rho1, *paths, extra, port))).collect();
            let (h0, r0) = &runs[0];
            for (h, r) in &runs[1..] {
                let what = format!("{arm}, δ = {delta} ({point}), ρ {}: {h0} against {h}", if rho1 { "= 1" } else { "< 1" });
                println!(
                    "HINTID {what}: outcome {}/{} virt {:.3}/{:.3} trace {}/{} lines",
                    r0.outcome,
                    r.outcome,
                    r0.virt_s,
                    r.virt_s,
                    r0.trace.lines().count(),
                    r.trace.lines().count()
                );
                if r0.trace != r.trace {
                    let (a, b): (Vec<&str>, Vec<&str>) = (r0.trace.lines().collect(), r.trace.lines().collect());
                    let (la, lb) = (neutral(&r0.log), neutral(&r.log));
                    fails.push(format!(
                        "{what}: traces differ\n  trace:\n{}\n  log:\n{}",
                        first_diff(&a, &b, 1).join("\n"),
                        first_diff(&la, &lb, 6).join("\n")
                    ));
                }
            }
        }
    }
    }
    for f in &fails {
        println!("HINTID DIFF {f}");
    }
    assert!(fails.is_empty(), "{} hint pairs differ at the same (δ, ρ):\n{}", fails.len(), fails.join("\n"));
}
