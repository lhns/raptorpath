//! The delivery-price law in the model (paper §3.9 "The model";
//! docs/results/viz-lambda-scope.md step 7): the verdict at the resend site
//! is `raptorpath_core::giveup`'s, so these tests assert what the WIRING
//! must give, absolutely: the law witness, the one-sided identity at λ = ∞,
//! the band edges from the model's own d and d̄, and the bound on the one
//! clamp between the model's f64 ô and the core's µs.

use super::*;
use crate::knob_sim_tests::{
    build, fingerprint, link_cells_n1, link_cells_n2, link_cells_swinging, run, run_link, Cell,
    Knobs, GOLDEN_CELLS, OBJECT, TWO_PATH,
};

const INF: f64 = f64::INFINITY;

/// The outage row of `test_knobs_golden` at T = ∞: a stream at 0.5·C with
/// a 0.3 s outage at 0.3 s on the 1-path Realtime cell. An outage stretches
/// d(s), so λ acts continuously there (paper §3.9, "Degenerate").
fn outage_cell() -> (&'static str, Vec<Cell>, Knobs) {
    ("realtime", vec![GOLDEN_CELLS[4].1], Knobs { h: 0.0, load: 0.5, outage_start: 0.3, outage_len: 0.3, ..OBJECT })
}

/// The absolute law witness (paper §3.9): every give-up has λ*(s) > λ and
/// every kept resend λ*(s) ≤ λ (NaN, undefined, is kept); one entry per
/// verdict.
pub(crate) fn assert_law_witness(s: &Simulation, label: &str) {
    let l = s.get_delivery_price();
    let (kept, given) = (s.get_lambda_stars_kept(), s.get_lambda_stars_given_up());
    for x in &given {
        assert!(*x > l, "{label}: given up with λ* {x} at λ {l}");
    }
    for x in &kept {
        assert!(!(*x > l), "{label}: resent with λ* {x} > λ {l}");
    }
    assert_eq!(given.len() as u32, s.get_given_up(), "{label}");
    assert_eq!((kept.len() + given.len()) as u32, s.get_judged(), "{label}");
    // The executes witness, absolute: every due resend that drew a loss was
    // judged, and a kept one was sent or braked by the resend budget.
    assert_eq!(
        s.get_judged(),
        s.get_total_arq() + s.get_given_up() + s.get_resend_braked_attempts(),
        "{label}: judged = resent + given up + braked"
    );
}

/// The largest defined λ* over a run's verdicts (−∞ if none).
fn max_lstar(s: &Simulation) -> f64 {
    s.get_lambda_stars_kept().into_iter().chain(s.get_lambda_stars_given_up()).fold(-INF, f64::max)
}

/// The cells the λ gates run on: the six golden cells, the 2-path cell at
/// Auto and Realtime, and the outage cell.
fn gate_cells() -> Vec<(&'static str, Vec<Cell>, Knobs)> {
    let mut v: Vec<_> = GOLDEN_CELLS.iter().map(|(h, c)| (*h, vec![*c], OBJECT)).collect();
    v.push(("auto", TWO_PATH.to_vec(), OBJECT));
    v.push(("realtime", TWO_PATH.to_vec(), OBJECT));
    v.push(outage_cell());
    v
}

/// One-sided continuity at λ = ∞ (paper §3.9 "The model", lambda-prereqs
/// §7.3): λ = ∞ is a named point at the end of the dial, so the nudge is
/// one-sided. The run at μ = 0 and the run at μ = 0.98·μ_safe, μ_safe =
/// 1/(1 + max λ*(s)) read off the μ = 0 run's own verdicts, are identical
/// on every accessor; 0.98 is CLAUDE.md's ±2 %. Where every λ* < 0, μ'
/// exceeds 1 and λ' is the dial's end 0. The verdict executes on every row
/// that resends (judged = resent + given up + braked, `assert_law_witness`),
/// λ = ∞ included, and the set's rows judge something.
#[test]
fn one_sided_continuity_at_lambda_infinity() {
    let mut judged = 0;
    for (hint, paths, k) in gate_cells() {
        let mut a = build(&paths, hint, None, k);
        run(&mut a);
        judged += a.get_judged();
        assert_eq!(a.get_given_up(), 0);
        assert_law_witness(&a, hint);
        let m = max_lstar(&a);
        assert!(m < INF, "{hint} {k:?}: λ* unbounded, the nudge is vacuous");
        if a.get_judged() == 0 {
            println!("one-sided {hint} {} paths {k:?}: no resend, no verdict", paths.len());
            continue;
        }
        let mu = 0.98 / (1.0 + m);
        let lam = (1.0 / mu - 1.0).max(0.0);
        let mut b = build(&paths, hint, None, Knobs { lambda: lam, ..k });
        run(&mut b);
        println!("one-sided {hint} {} paths {k:?}: judged {} max λ* {m:.3} -> λ' {lam:.3}", paths.len(), a.get_judged());
        assert_eq!(fingerprint(&a), fingerprint(&b), "{hint} {k:?}: λ = ∞ vs λ' = {lam}");
        let keys = |s: &Simulation| s.verdict_log.iter().map(key).collect::<Vec<_>>();
        assert_eq!(keys(&a), keys(&b), "{hint} {k:?}: the verdicts");
    }
    assert!(judged > 0, "no gate row judged a resend");
}

/// The law witness at a finite λ on the outage cell, non-vacuous: λ is the
/// median of the λ = ∞ run's own defined λ*(s) (the value that splits its
/// verdicts in two), so the run both gives up and resends. Every seq lands
/// in one class and no copy goes below the floor.
#[test]
fn the_law_witness_holds_at_a_finite_lambda() {
    let (hint, paths, k) = outage_cell();
    let mut a = build(&paths, hint, None, k);
    run(&mut a);
    let mut ls: Vec<f64> = a.get_lambda_stars_kept().into_iter().filter(|x| !x.is_nan()).collect();
    ls.sort_by(|x, y| x.partial_cmp(y).unwrap());
    let lam = ls[ls.len() / 2].max(0.0);
    let mut s = build(&paths, hint, None, Knobs { lambda: lam, ..k });
    run(&mut s);
    assert!(s.is_finished(), "λ = {lam}: did not finish");
    assert_law_witness(&s, "outage cell");
    let kept = s.get_judged() - s.get_given_up();
    println!("witness λ = {lam:.3}: judged {} given up {} kept {kept}", s.get_judged(), s.get_given_up());
    assert!(s.get_given_up() > 0 && kept > 0, "the witness must see both outcomes");
    assert_eq!(s.get_commit_viol(), 0, "a copy below the floor");
    // The verdict resolves a seq it gives up, so the floor passes only
    // resolved seqs: every seq is decoded or given up (the commitment that
    // resolved a passed hole went with `protected`, its one trigger).
    assert_eq!(s.get_cum_decoded() + s.get_given_up(), s.get_num_source(), "every seq in one class");
    for i in 0..s.next_seq as usize {
        let d = !s.lat_by_seq[i].is_nan();
        let g = s.given_up_seqs.contains(&(i as u64));
        assert!(!(d && g), "seq {i} both decoded and given up");
    }
    // The page's give-up curve re-judges these verdicts with the core law:
    // at the run's own λ it counts exactly the seqs given up, at every λ it
    // counts exactly the verdicts with λ*(s) > λ, and at λ = ∞ none.
    let n = s.get_judged() as f64;
    let all: Vec<f64> = s.get_lambda_stars_kept().into_iter().chain(s.get_lambda_stars_given_up()).collect();
    assert_eq!((s.get_give_up_share_at(lam) * n).round(), s.get_given_up() as f64, "the curve at the run's λ");
    for l in [0.0, lam / 2.0, lam, 2.0 * lam, 1e3, INF] {
        let above = all.iter().filter(|x| **x > l).count() as f64;
        assert_eq!((s.get_give_up_share_at(l) * n).round(), above, "the curve at λ = {l}");
    }
}

/// Bits of one verdict-log entry (λ* may be NaN).
fn key(v: &(u32, u64, usize, f64, f64, f64, bool, f64, f64)) -> (u32, u64, usize, u64, u64, u64, bool) {
    (v.0, v.1, v.2, v.3.to_bits(), v.4.to_bits(), v.5.to_bits(), v.6)
}

/// λ_edge(s) = δ·(d(s)/d̄ − 1) − 1 (paper §3.9, one flow), rebuilt here
/// from the model's own logs, not from the core's terms: d(s) = (now − h_s)
/// + RTprop_p′/2 and d̄ the mean over the first sends before the verdict of
/// (t_send1 − h_u) + RTprop_p1/2. On an unqueued row ô_p = RTprop_p/2
/// exactly (the srtt belief is the base, `the_measured_rtt_is_inert_without_a_queue`),
/// asserted here per verdict. d̄ is the mean over the first sends of seqs
/// 0..n (seqs are assigned in send order, so these are the n folds the
/// verdict read, n its anchor count), from the leg log's source entries. The
/// bound is the core's µs rounding: d and d̄ each within 1 µs, so
/// |Δλ*| ≤ δ·1 µs·(1/d̄ + d/d̄²). Returns the verdicts checked (all).
fn lambda_edges_from_logs(s: &Simulation, paths: &[Cell]) -> usize {
    let delta = s.dprice;
    let half = |p: usize| paths[p].rtt.max(2) as f64 * TICK_SECS / 2.0;
    let mut first = vec![f64::NAN; s.next_seq as usize];
    for e in s.leg_log.iter().filter(|e| e.3 == 0) {
        first[e.5 as usize] = e.0 as f64 * TICK_SECS - s.h_seq[e.5 as usize] + half(e.2);
    }
    let mut checked = 0;
    for v in &s.verdict_log {
        assert_eq!(v.7, 0.0, "unqueued row: ô_p′ − RTprop/2 must be 0, got {}", v.7);
        let n = v.8 as usize;
        assert!(n > 0 && n <= first.len(), "seq {}: anchor count {n}", v.1);
        let dbar = first[..n].iter().sum::<f64>() / n as f64;
        let d = v.0 as f64 * TICK_SECS - s.h_seq[v.1 as usize] + half(v.2);
        let edge = delta * (d / dbar - 1.0) - 1.0;
        let tol = delta * 1e-6 * (1.0 / dbar + d / (dbar * dbar)) + 1e-12 * edge.abs();
        assert!((edge - v.5).abs() <= tol, "seq {}: λ_edge {edge} (d {d}, d̄ {dbar}) vs the core's λ* {} (tol {tol})", v.1, v.5);
        checked += 1;
    }
    checked
}

/// The resend flips at its band edge under a ±2 % μ nudge (paper §3.9):
/// for the first verdict on each resend path p′ whose λ* > 0 exceeds every
/// earlier verdict's (so the run is the λ = ∞ run up to it), the run at
/// μ = 1.02·μ_edge keeps every earlier verdict and gives that seq up, and
/// the run at 0.98·μ_edge keeps it. Returns the resend paths that flipped.
fn band_edges_flip(hint: &str, paths: &[Cell], k: Knobs) -> std::collections::BTreeSet<usize> {
    let mut a = build(paths, hint, None, k);
    run(&mut a);
    let log = a.verdict_log.clone();
    let checked = lambda_edges_from_logs(&a, paths);
    assert_eq!(checked, log.len(), "{hint}: every verdict's λ_edge rebuilt");
    let pos: Vec<f64> = log.iter().map(|v| v.5).filter(|x| *x >= 0.0).collect();
    println!(
        "band row {hint} {} paths: arq {} judged {} λ* ≥ 0: {} (min {:.3} max {:.3}), λ_edge checked {checked}",
        paths.len(), a.get_total_arq(), a.get_judged(), pos.len(),
        pos.iter().cloned().fold(INF, f64::min), pos.iter().cloned().fold(-INF, f64::max)
    );
    let (mut prev, mut flipped) = (-INF, std::collections::BTreeSet::new());
    let used: std::collections::BTreeSet<usize> = log.iter().map(|v| v.2).collect();
    for (i, v) in log.iter().enumerate() {
        let e = v.5;
        let mu_e = math::mu_of(e);
        let (lam_give, lam_keep) = (1.0 / (1.02 * mu_e) - 1.0, 1.0 / (0.98 * mu_e) - 1.0);
        if e > 0.0 && lam_give >= 0.0 && prev <= lam_give && !flipped.contains(&v.2) {
            let mut g = build(paths, hint, None, Knobs { lambda: lam_give, ..k });
            run(&mut g);
            let gk: Vec<_> = g.verdict_log.iter().take(i + 1).map(key).collect();
            let mut want: Vec<_> = log.iter().take(i + 1).map(key).collect();
            want[i].6 = true;
            assert_eq!(gk, want, "{hint} p′ {}: μ = 1.02·μ_edge must give seq {} up, and only it", v.2, v.1);
            let mut kp = build(paths, hint, None, Knobs { lambda: lam_keep, ..k });
            run(&mut kp);
            let kk: Vec<_> = kp.verdict_log.iter().take(i + 1).map(key).collect();
            assert_eq!(kk, log.iter().take(i + 1).map(key).collect::<Vec<_>>(), "{hint} p′ {}: μ = 0.98·μ_edge keeps it", v.2);
            println!("band edge {hint} {} paths: p′ {} seq {} tick {}: λ_edge {e:.3}", paths.len(), v.2, v.1, v.0);
            flipped.insert(v.2);
            if flipped == used {
                break;
            }
        }
        prev = prev.max(e);
    }
    println!("band edges {hint} {} paths: resend paths used {used:?}, flipped {flipped:?}", paths.len());
    flipped
}

/// N = 1 and N = 2 absolutes (paper §3.9, viz-lambda-scope §3) on unqueued
/// stream rows (λ_in = 0.5·C, no outage: d̄ ≈ the first-copy delay, so the
/// edges are the paper's bands), at Realtime and Auto. The golden cells and
/// the 2-path cell resend (almost) nothing on a stream at those points (the
/// FEC covers; reported), so the rows add the harsh cell of
/// `test_named_hints_are_points_on_the_continuum` (ε 0.20, q 0.1, RTT
/// 100 ms) alone and beside the 2-path cell's second path. Each N needs one
/// row with a flipping edge.
#[test]
fn band_edges_flip_at_n1_and_n2() {
    let stream = Knobs { load: 0.5, ..OBJECT };
    let harsh = Cell { eps: 0.20, q: 0.1, rtt: 100, cap: 4 };
    let (mut n1, mut n2) = (0, 0);
    for hint in ["realtime", "auto"] {
        for c in GOLDEN_CELLS.iter().filter(|(h, _)| *h == "auto").map(|x| x.1).chain([harsh]) {
            n1 += band_edges_flip(hint, &[c], stream).len();
        }
        n2 = n2.max(band_edges_flip(hint, &TWO_PATH, stream).len());
        n2 = n2.max(band_edges_flip(hint, &[harsh, TWO_PATH[1]], stream).len());
    }
    assert!(n1 > 0, "N = 1: no stream row has a flipping band edge");
    assert_eq!(n2, 2, "N = 2: some stream row must flip at both resend paths' edges");
}

/// The bound owed by paper §11.3's one-way row: at every model verdict,
/// and at every first send that feeds d̄, the ô_p passed to the core is at
/// least RTprop_p/2 (so the saturating µs conversion never binds), on the
/// gate cells and on the standing- and swinging-queue link cells.
#[test]
fn o_hat_at_every_verdict_is_at_least_half_rtprop() {
    let mut runs: Vec<(String, Simulation)> = Vec::new();
    for (hint, paths, k) in gate_cells() {
        let mut s = build(&paths, hint, None, k);
        run(&mut s);
        runs.push((format!("{hint} {} paths {k:?}", paths.len()), s));
    }
    for c in link_cells_n1().into_iter().chain(link_cells_n2()).chain(link_cells_swinging()) {
        let label = format!("link {} {} paths", c.0, c.1.len());
        runs.push((label, run_link(&c).0));
    }
    let mut verdicts = 0;
    for (label, s) in &runs {
        assert!(s.first_send_o_slack >= 0.0, "{label}: ô_p1 − RTprop/2 = {}", s.first_send_o_slack);
        for v in &s.verdict_log {
            assert!(v.7 >= 0.0, "{label}: ô_p′ − RTprop/2 = {} at seq {}", v.7, v.1);
        }
        verdicts += s.verdict_log.len();
        let least = s.verdict_log.iter().map(|v| v.7).fold(INF, f64::min);
        println!("ô slack {label}: first sends {:.6} s, verdicts {least:.6} s", s.first_send_o_slack);
    }
    assert!(verdicts > 0, "the bound must see verdicts");
}

/// Realtime's named point λ = 124 (ADR-0099) in the model: the alias takes
/// it (no λ passed gives the run of λ = 124 declared), the law witness holds
/// there on the outage cell and gives up (it executes), and the run is
/// continuous in λ at the point (CLAUDE.md core rule, ±2 %): a nudge changes a
/// verdict only for a seq whose λ*(s) lies between 0.98·124 and 1.02·124, so
/// when the 124 run has none there, the nudged runs are identical to it.
#[test]
fn realtime_named_point_lambda_124_executes_and_is_continuous() {
    let (hint, paths, k) = outage_cell();
    let lam = hint_point(hint, None).2;
    assert_eq!(lam, 124.0);
    let n = paths.len();
    let mut alias = Simulation::multipath_knobs(
        paths.iter().map(|c| c.eps).collect(),
        paths.iter().map(|c| c.q).collect(),
        paths.iter().map(|c| c.rtt).collect(),
        paths.iter().map(|c| c.cap).collect(),
        64, hint.into(), None, None, None,
        k.t, k.h, k.load * paths.iter().map(|c| c.cap as f64 * (1.0 - c.eps) * 1000.0).sum::<f64>(), k.units,
        vec![k.outage_start; n], vec![k.outage_len; n],
    )
    .expect("valid knobs");
    assert_eq!(alias.get_delivery_price(), 124.0, "the alias takes the named λ");
    let mut s = build(&paths, hint, None, Knobs { lambda: lam, ..k });
    run(&mut alias);
    run(&mut s);
    assert_eq!(fingerprint(&alias), fingerprint(&s), "alias vs λ = 124 declared");
    assert_law_witness(&s, "λ = 124");
    println!("λ = 124 outage cell: judged {} given up {}", s.get_judged(), s.get_given_up());
    assert!(s.get_given_up() > 0, "λ = 124 gives nothing up on the outage cell: the point does not act here");
    let in_band = s
        .get_lambda_stars_kept()
        .into_iter()
        .chain(s.get_lambda_stars_given_up())
        .filter(|&x| x >= 0.98 * lam && x <= 1.02 * lam)
        .count();
    println!("λ* within ±2 % of 124: {in_band}");
    for f in [0.98, 1.02] {
        let mut b = build(&paths, hint, None, Knobs { lambda: lam * f, ..k });
        run(&mut b);
        assert_law_witness(&b, "nudged");
        if in_band == 0 {
            assert_eq!(fingerprint(&s), fingerprint(&b), "λ = 124 vs {}: a step with no λ* in the band", lam * f);
        } else {
            // A seq inside the band may flip; the given-up count moves by at most the band's seqs.
            let d = (b.get_given_up() as i64 - s.get_given_up() as i64).unsigned_abs() as usize;
            assert!(d <= in_band, "f = {f}: {d} verdicts moved, {in_band} λ* in the band");
        }
    }
}
