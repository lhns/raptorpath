//! The delivery price λ: the give-up law for a resend, the per-flow delay
//! anchor it reads, and the sender's verdict set and floor (paper §3.9,
//! ADR-0098). Moved from the engine's `net/giveup.rs`, which re-exports it
//! (scope docs/results/viz-lambda-scope.md §1b, step 4).
//!
//! U = ln g − δ·ln d̄ + λ·ln σ_dlv. Its per-packet marginal says a packet of
//! flow f judged lost is worth resending while its predicted delay is at most
//! m_λ·d̄_f, m_λ = 1 + (1 + λ)/δ. A seq carries packets of one or more flows;
//! it is given up when the sum of its packets' marginals is negative:
//!
//! ```text
//!   give up s  ⇔  G(s) < 0 ,   G(s) = Σ_{f ∈ s, n_f > 0} (k_f/n_f)·[1 − μ·δ·(d_f(s) − d̄_f)/d̄_f] ,   μ = 1/(1 + λ)
//! ```
//!
//! At λ = ∞, μ = 0 and every term is k_f/n_f > 0, so nothing is given up, by
//! arithmetic: no test on ∞ and no branch on λ, δ, ρ or the hint. An
//! undefined term (NaN: a zero or unmeasured anchor at μ = 0, an unmeasured
//! path) makes G NaN, and `NaN < 0` is false, so an undefined input resends.
//!
//! Class A: no hint type, no δ- or path-count-selected branch, no env or
//! clock read; times are µs arguments. No function here takes the path
//! count: N enters only through the caller's one-way estimate ô.

use std::collections::BTreeSet;

use raptorpath_math::lambda_star_of;

/// One flow's term of a seq: k_f packets of the flow in the seq, the flow's
/// anchor count n_f and mean d̄_f, and the seq's predicted delay d_f(s), all
/// delays in the same unit.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Term {
    pub k: f64,
    pub n: f64,
    pub d: f64,
    pub dbar: f64,
}

/// G(s): the summed per-packet marginal of resending s, divided by 1 + λ.
/// Flows with no anchor yet (n = 0) contribute nothing; the empty sum is 0.
pub fn resend_margin(mu_delivery: f64, delta_price: f64, terms: &[Term]) -> f64 {
    terms
        .iter()
        .filter(|t| t.n > 0.0)
        .map(|t| (t.k / t.n) * (1.0 - mu_delivery * delta_price * (t.d - t.dbar) / t.dbar))
        .sum()
}

/// The law: give s up iff its summed marginal is negative. NaN resends.
/// δ sits inside this comparison on purpose (`hint_deny_list.rs` `law` row,
/// ADR-0098 decision 6): a δ-priced level, continuous in δ, not a mode bit.
pub fn give_up(mu_delivery: f64, delta_price: f64, terms: &[Term]) -> bool {
    resend_margin(mu_delivery, delta_price, terms) < 0.0
}

/// One flow's share of a source seq, recorded at framing: the flow bucket,
/// how many of its packets the seq carries, and the sum of their fd-read
/// stamps (µs, on the caller's clock).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct FlowShare {
    pub flow: u16,
    pub k: u32,
    pub sum_t_read_us: u64,
}

/// d̄_f per flow bucket: the cumulative mean over the flow's first copies of
/// d̂₁(u) = (t_send1 − t_read(u)) + ô_p1. Cumulative from the session start,
/// so it carries no window constant.
pub struct FlowDelay {
    sum_us: Vec<f64>,
    n: Vec<u64>,
}

impl FlowDelay {
    pub fn new(nflows: usize) -> Self {
        Self { sum_us: vec![0.0; nflows], n: vec![0; nflows] }
    }

    /// Fold a seq's first send: each share's k packets read at their stamps,
    /// sent at `t_send1_us` on a path whose one-way estimate is `o_hat_us`.
    /// An unmeasured path (`None`) leaves the send out of the estimate.
    pub fn on_first_send(&mut self, shares: &[FlowShare], t_send1_us: u64, o_hat_us: Option<u64>) {
        let Some(o) = o_hat_us else { return };
        for s in shares {
            let i = s.flow as usize;
            if i >= self.n.len() || s.k == 0 {
                continue;
            }
            // Σ_u (t_send1 − t_read(u) + ô) over the share's k packets.
            let k = s.k as f64;
            self.sum_us[i] += k * (t_send1_us as f64 + o as f64) - s.sum_t_read_us as f64;
            self.n[i] += s.k as u64;
        }
    }

    /// (n_f, d̄_f in µs); d̄_f is NaN while n_f = 0 (the law skips such a term).
    pub fn anchor(&self, flow: u16) -> (u64, f64) {
        let i = flow as usize;
        match self.n.get(i) {
            Some(&n) if n > 0 => (n, self.sum_us[i] / n as f64),
            _ => (0, f64::NAN),
        }
    }

    /// The law's terms for a seq judged lost at `now_us`, to be resent on a
    /// path whose one-way estimate is `o_hat_us` (`None`: unmeasured, every
    /// term NaN, so the law resends).
    pub fn terms(&self, shares: &[FlowShare], now_us: u64, o_hat_us: Option<u64>, out: &mut Vec<Term>) {
        out.clear();
        let o = o_hat_us.map_or(f64::NAN, |o| o as f64);
        for s in shares {
            let (n, dbar) = self.anchor(s.flow);
            if s.k == 0 {
                continue;
            }
            let k = s.k as f64;
            // d_f(s) = (now − mean t_read of the share) + ô_p′
            let d = now_us as f64 - s.sum_t_read_us as f64 / k + o;
            out.push(Term { k, n: n as f64, d, dbar });
        }
    }
}

/// λ* = δ·B/A − 1, A = Σ k/n, B = Σ (k/n)·(d − d̄)/d̄ over terms with n > 0:
/// the delivery price at which this seq's verdict flips. For λ ≥ 0 and
/// B > 0, `give_up(mu_of(λ), δ, terms)` ⇔ λ < λ*; for B ≤ 0 nothing is
/// given up (λ* ≤ −1). NaN when A = 0 or a term is NaN. A gauge, not read by
/// the law; the scalar form is `raptorpath_math::lambda_star_of`.
pub fn lambda_star(delta_price: f64, terms: &[Term]) -> f64 {
    let (mut a, mut b) = (0.0, 0.0);
    for t in terms.iter().filter(|t| t.n > 0.0) {
        a += t.k / t.n;
        b += (t.k / t.n) * (t.d - t.dbar) / t.dbar;
    }
    lambda_star_of(delta_price, a, b)
}

/// The sender's verdict set V and floor F_w = min{s ≥ A_rx : s ∉ V}.
#[derive(Default)]
pub struct Verdicts {
    v: BTreeSet<u64>,
    /// A_rx: the greatest next_expected seen acked.
    a_rx: u64,
    /// The last floor sent (0 before any).
    sent: u64,
}

impl Verdicts {
    pub fn contains(&self, seq: u64) -> bool {
        self.v.contains(&seq)
    }

    pub fn is_empty(&self) -> bool {
        self.v.is_empty()
    }

    /// The last floor sent (0 before any).
    pub fn sent(&self) -> u64 {
        self.sent
    }

    /// The given-up seqs in `[lo, hi)`.
    pub fn range(&self, lo: u64, hi: u64) -> impl Iterator<Item = u64> + '_ {
        self.v.range(lo..hi).copied()
    }

    pub fn insert(&mut self, seq: u64) {
        if seq >= self.a_rx {
            self.v.insert(seq);
        }
    }

    /// An ack: A_rx rises to `next_expected`, V is pruned below it.
    pub fn on_ack(&mut self, next_expected: u64) {
        if next_expected > self.a_rx {
            self.a_rx = next_expected;
            self.v = self.v.split_off(&next_expected);
        }
    }

    pub fn a_rx(&self) -> u64 {
        self.a_rx
    }

    /// F_w = min{s ≥ A_rx : s ∉ V}.
    pub fn floor(&self) -> u64 {
        let mut f = self.a_rx;
        for &s in self.v.range(self.a_rx..) {
            if s != f {
                break;
            }
            f += 1;
        }
        f
    }

    /// True while the receiver still needs the floor (F_w > A_rx): the tail
    /// timer stays armed and acks below it trigger a repeat.
    pub fn floor_owed(&self) -> bool {
        self.floor() > self.a_rx
    }

    /// The floor to send now, if it advanced past the last one sent.
    pub fn advance(&mut self) -> Option<u64> {
        let f = self.floor();
        (f > self.a_rx && f > self.sent).then(|| {
            self.sent = f;
            f
        })
    }

    /// The floor to repeat (an ack below it, a tail-timer fire), if owed.
    pub fn repeat(&mut self) -> Option<u64> {
        let f = self.floor();
        (f > self.a_rx).then(|| {
            self.sent = self.sent.max(f);
            f
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use raptorpath_math::{give_up_ratio, mu_of};

    const PRESETS: [f64; 3] = [50.0, 0.5, 0.005];

    fn one(d: f64, dbar: f64) -> [Term; 1] {
        [Term { k: 1.0, n: 100.0, d, dbar }]
    }

    /// The law's anchors, absolute: m_λ = 1 + (1 + λ)/δ at each preset δ, and
    /// a one-flow seq is given up exactly past m_λ·d̄ (paper §3.9).
    #[test]
    fn one_flow_gives_up_exactly_past_m_dbar() {
        let dbar = 28_000.0;
        for (delta, lambda, m) in [
            (50.0, 0.0, 1.02),
            (0.5, 0.0, 3.0),
            (0.005, 0.0, 201.0),
            (50.0, 99.0, 3.0),
            (50.0, 61.5, 2.25),
            (0.5, 99.0, 201.0),
            // Realtime's named point (ADR-0099): λ = 124, m_λ = 3.5 at δ = 50.
            (50.0, 124.0, 3.5),
        ] {
            assert!((give_up_ratio(delta, lambda) - m).abs() < 1e-9, "m({delta},{lambda})");
            let mu = mu_of(lambda);
            let edge = m * dbar;
            assert!(!give_up(mu, delta, &one(edge * (1.0 - 1e-9), dbar)), "δ={delta} λ={lambda}: inside");
            assert!(give_up(mu, delta, &one(edge * (1.0 + 1e-9), dbar)), "δ={delta} λ={lambda}: past");
            assert!(resend_margin(mu, delta, &one(edge, dbar)).abs() < 1e-9, "margin 0 at the edge");
        }
    }

    /// Band edges of paper §3.9: a symmetric unqueued path (resend at 3·ô,
    /// d̄ = ô) gives λ_edge = 2δ − 1 = 99 at Realtime; the soak path-0 resend
    /// (63 ms against 28 ms) 61.5.
    #[test]
    fn band_edges_at_realtime() {
        let edge = |x: f64| 50.0 * (x - 1.0) - 1.0;
        assert!((edge(3.0) - 99.0).abs() < 1e-9);
        assert!((edge(63.0 / 28.0) - 61.5).abs() < 1e-9);
        for (x, lam) in [(3.0, 99.0), (63.0 / 28.0, 61.5)] {
            let dbar = 20_000.0;
            assert!(give_up(mu_of(lam * 0.98), 50.0, &one(x * dbar, dbar)));
            assert!(!give_up(mu_of(lam * 1.02), 50.0, &one(x * dbar, dbar)));
        }
    }

    /// λ = ∞ never gives up, whatever the inputs: finite, zero, infinite or
    /// NaN delays and anchors, at every preset δ and at δ = 0 and ∞.
    #[test]
    fn lambda_inf_never_gives_up() {
        let mu = mu_of(f64::INFINITY);
        assert_eq!(mu, 0.0);
        let vals = [0.0, 1.0, 28_000.0, 1e12, f64::INFINITY, f64::NAN];
        for delta in [0.0, 0.005, 0.5, 50.0, f64::INFINITY] {
            for &d in &vals {
                for &dbar in &vals {
                    for n in [0.0, 1.0, 5.0] {
                        let t = [Term { k: 1.0, n, d, dbar }, Term { k: 2.0, n: 3.0, d: 5.0, dbar: 1.0 }];
                        assert!(!give_up(mu, delta, &t), "δ={delta} d={d} d̄={dbar} n={n}");
                        assert!(!give_up(mu, delta, &t[..1]), "one term δ={delta} d={d} d̄={dbar} n={n}");
                    }
                }
            }
        }
        assert!(!give_up(mu, 50.0, &[]), "empty");
    }

    /// An undefined input resends at a finite λ too: no anchor (n = 0), an
    /// unmeasured resend path (d NaN), an empty seq.
    #[test]
    fn undefined_inputs_resend() {
        let mu = mu_of(0.0);
        assert!(!give_up(mu, 50.0, &[]));
        assert!(!give_up(mu, 50.0, &[Term { k: 1.0, n: 0.0, d: 1e12, dbar: f64::NAN }]));
        assert!(!give_up(mu, 50.0, &[Term { k: 1.0, n: 9.0, d: f64::NAN, dbar: 28_000.0 }]));
    }

    /// Monotone: raising λ never turns a resend into a give-up; raising δ never
    /// turns a give-up into a resend (paper §3.9 shape).
    #[test]
    fn monotone_in_lambda_and_delta() {
        let dbar = 28_000.0;
        let lams = [0.0, 1.0, 10.0, 61.5, 99.0, 1e3, 1e6, f64::INFINITY];
        let deltas = [0.005, 0.05, 0.5, 5.0, 50.0, 500.0];
        for x in [1.0, 1.5, 2.25, 3.0, 10.0, 300.0] {
            let t = one(x * dbar, dbar);
            for &delta in &deltas {
                let g: Vec<bool> = lams.iter().map(|&l| give_up(mu_of(l), delta, &t)).collect();
                assert!(g.windows(2).all(|w| w[0] || !w[1]), "x={x} δ={delta}: {g:?}");
            }
            for &l in &lams {
                let g: Vec<bool> = deltas.iter().map(|&d| give_up(mu_of(l), d, &t)).collect();
                assert!(g.windows(2).all(|w| !w[0] || w[1]), "x={x} λ={l}: {g:?}");
            }
        }
    }

    /// CLAUDE.md core rule: continuity through every preset δ (±2 %) and in μ
    /// (±2 % around finite λ; one-sided at μ = 0, where a multiplicative nudge
    /// is vacuous: μ = 0 against μ = 2 % of the smallest finite μ tested).
    #[test]
    fn continuous_through_presets_in_delta_and_mu() {
        let dbar = 28_000.0;
        let terms = [Term { k: 2.0, n: 50.0, d: 2.0 * dbar, dbar }, Term { k: 1.0, n: 10.0, d: 1.3 * 40_000.0, dbar: 40_000.0 }];
        for &delta in &PRESETS {
            for lambda in [0.0, 1.0, 61.5, 99.0, 124.0, 1e4] {
                let mu = mu_of(lambda);
                let g0 = resend_margin(mu, delta, &terms);
                for f in [0.98, 1.02] {
                    let gd = resend_margin(mu, delta * f, &terms);
                    let gm = resend_margin(mu * f, delta, &terms);
                    // G is affine in δ and in μ, so a 2 % nudge moves G by 2 % of its δ·μ part.
                    let part = (g0 - resend_margin(0.0, delta, &terms)).abs();
                    assert!((gd - g0).abs() <= 0.0201 * part + 1e-12, "δ={delta} λ={lambda} f={f}");
                    assert!((gm - g0).abs() <= 0.0201 * part + 1e-12, "δ={delta} λ={lambda} f={f}");
                }
            }
            let g_inf = resend_margin(0.0, delta, &terms);
            let g_eps = resend_margin(0.02 * mu_of(1e4), delta, &terms);
            assert!(g_inf > 0.0 && g_eps > 0.0, "δ={delta}: μ = 0 and its one-sided nudge both resend");
        }
    }

    /// Realtime's named point (ADR-0099), absolute and continuous in a finite λ (CLAUDE.md core rule, the
    /// ±2 % nudge at the named point itself). At δ = 50, λ = 124: a one-flow resend is given up exactly past
    /// 3.5·d̄; the symmetric unqueued first resend (3·ô against d̄ = ô, λ_edge = 99) and the soak path-0
    /// resend (63 against 28 ms, λ_edge = 61.5) are kept; a resend at 4·d̄ (λ* = 149) is given up. A ±2 %
    /// nudge of λ moves the edge by exactly 0.02·λ/δ = 0.0496 of d̄ and the margin by at most 2 % of its
    /// μ·δ part, so no verdict steps at the point: only seqs within that sliver of the edge change.
    #[test]
    fn realtime_named_point_lambda_124_absolute_and_continuous() {
        const D: f64 = 50.0;
        const L: f64 = 124.0;
        let dbar = 20_000.0;
        assert_eq!(give_up_ratio(D, L), 3.5);
        let mu = mu_of(L);
        assert!(!give_up(mu, D, &one(3.5 * dbar * (1.0 - 1e-9), dbar)), "inside 3.5·d̄");
        assert!(give_up(mu, D, &one(3.5 * dbar * (1.0 + 1e-9), dbar)), "past 3.5·d̄");
        assert!(resend_margin(mu, D, &one(3.5 * dbar, dbar)).abs() < 1e-12);
        assert!(!give_up(mu, D, &one(3.0 * dbar, dbar)), "symmetric unqueued resend: λ_edge 99 < 124, kept");
        assert!(!give_up(mu, D, &one(63.0 / 28.0 * dbar, dbar)), "soak path-0 resend: λ_edge 61.5, kept");
        assert!(give_up(mu, D, &one(4.0 * dbar, dbar)), "a resend at 4·d̄ (λ* = 149) is given up");
        assert!((lambda_star(D, &one(4.0 * dbar, dbar)) - 149.0).abs() < 1e-9);
        let terms = [Term { k: 2.0, n: 50.0, d: 3.2 * dbar, dbar }, Term { k: 1.0, n: 10.0, d: 4.1 * 40_000.0, dbar: 40_000.0 }];
        let g0 = resend_margin(mu, D, &terms);
        let part = (g0 - resend_margin(0.0, D, &terms)).abs();
        for f in [0.98, 1.02] {
            let lf = L * f;
            assert!((give_up_ratio(D, lf) - 3.5).abs() <= 0.02 * L / D + 1e-12, "edge moves by 0.02·λ/δ");
            assert!((give_up_ratio(D, lf) - 3.5).abs() >= 0.02 * L / D - 1e-12);
            let gf = resend_margin(mu_of(lf), D, &terms);
            // G is affine in μ, so the step is exactly |μ(λf)/μ(λ) − 1| of the μ·δ part, and
            // |μ(λf)/μ(λ) − 1| = |1 − f|·λ/(1 + fλ) ≤ 0.02·λ/(1 + 0.98·λ) (≈ 2.04 % at λ = 124).
            let r = (mu_of(lf) / mu - 1.0).abs();
            assert!(((gf - g0).abs() - r * part).abs() <= 1e-12, "f = {f}: G affine in μ");
            assert!(r <= 0.02 * L / (1.0 + 0.98 * L) + 1e-15, "f = {f}: μ step {r}");
            // Only seqs inside the moved sliver flip; one well inside and one well outside do not.
            assert!(!give_up(mu_of(lf), D, &one(3.3 * dbar, dbar)) && give_up(mu_of(lf), D, &one(3.7 * dbar, dbar)));
        }
        assert!(give_up_ratio(D, L * 0.98) < 3.5 && 3.5 < give_up_ratio(D, L * 1.02), "monotone through the point");
    }

    /// Two flows in one seq: each packet is priced against its own flow. A
    /// stale packet of a small flow can outweigh a fresh one of a large flow.
    #[test]
    fn multi_flow_sum_weights_by_k_over_n() {
        let mu = mu_of(0.0);
        // flow A: 1 of 1000 packets, fresh; flow B: 1 of 10, 1.1× its anchor at δ = 50.
        let a = Term { k: 1.0, n: 1000.0, d: 20_000.0, dbar: 20_000.0 };
        let b = Term { k: 1.0, n: 10.0, d: 22_000.0, dbar: 20_000.0 };
        assert!(!give_up(mu, 50.0, &[a]));
        assert!(give_up(mu, 50.0, &[b]));
        assert!(give_up(mu, 50.0, &[a, b]), "B's term dominates: 1/10·(1 − 5) ≪ 1/1000");
        assert!(!give_up(mu, 50.0, &[Term { k: 1.0, n: 1.0, ..a }, b]), "A at n = 1 outweighs");
    }

    #[test]
    fn flow_delay_anchor_and_terms() {
        let mut fd = FlowDelay::new(1024);
        // Two packets of flow 7 read at 1000 and 3000, sent at 5000 on a path with ô = 10_000:
        // d̂ = (5000 − 1000 + 10000) and (5000 − 3000 + 10000) → mean 13_000.
        fd.on_first_send(&[FlowShare { flow: 7, k: 2, sum_t_read_us: 4000 }], 5000, Some(10_000));
        assert_eq!(fd.anchor(7), (2, 13_000.0));
        // An unmeasured path is left out.
        fd.on_first_send(&[FlowShare { flow: 7, k: 1, sum_t_read_us: 0 }], 9_999_999, None);
        assert_eq!(fd.anchor(7), (2, 13_000.0));
        assert_eq!(fd.anchor(8).0, 0);
        let mut out = Vec::new();
        fd.terms(&[FlowShare { flow: 7, k: 2, sum_t_read_us: 4000 }, FlowShare { flow: 8, k: 1, sum_t_read_us: 50 }], 30_000, Some(12_000), &mut out);
        assert_eq!(out[0], Term { k: 2.0, n: 2.0, d: 30_000.0 - 2000.0 + 12_000.0, dbar: 13_000.0 });
        assert_eq!(out[1].n, 0.0);
        fd.terms(&[FlowShare { flow: 7, k: 2, sum_t_read_us: 4000 }], 30_000, None, &mut out);
        assert!(out[0].d.is_nan());
        assert!(!give_up(mu_of(0.0), 50.0, &out), "unmeasured resend path resends");
    }

    /// λ* is the verdict's flip point: for B > 0, give up ⇔ λ < λ*; one flow
    /// λ* = δ·(d/d̄ − 1) − 1.
    #[test]
    fn lambda_star_is_the_flip_point() {
        let one_flow = |x: f64| [Term { k: 1.0, n: 40.0, d: x * 28_000.0, dbar: 28_000.0 }];
        for x in [1.5, 2.25, 3.0, 10.0] {
            assert!((lambda_star(50.0, &one_flow(x)) - (50.0 * (x - 1.0) - 1.0)).abs() < 1e-9);
        }
        let two = [
            Term { k: 2.0, n: 50.0, d: 3.0 * 28_000.0, dbar: 28_000.0 },
            Term { k: 1.0, n: 10.0, d: 1.3 * 40_000.0, dbar: 40_000.0 },
        ];
        for delta in [50.0, 0.5, 0.005, 7.0] {
            for terms in [&one_flow(3.0)[..], &one_flow(150.0)[..], &two[..]] {
                let ls = lambda_star(delta, terms);
                for lam in [0.0, 1.0, 61.5, 99.0, 1e4, f64::INFINITY] {
                    let b_pos = ls > -1.0;
                    if b_pos {
                        assert_eq!(give_up(mu_of(lam), delta, terms), lam < ls, "δ={delta} λ={lam} λ*={ls}");
                    } else {
                        assert!(!give_up(mu_of(lam), delta, terms));
                    }
                }
            }
        }
        assert!(lambda_star(50.0, &[]).is_nan());
        assert!(lambda_star(50.0, &[Term { k: 1.0, n: 0.0, d: 1.0, dbar: f64::NAN }]).is_nan());
    }

    /// F_w = min{s ≥ A_rx : s ∉ V}; sent only while it is above A_rx.
    #[test]
    fn floor_is_the_first_seq_not_given_up() {
        let mut v = Verdicts::default();
        assert_eq!(v.floor(), 0);
        assert_eq!(v.advance(), None, "nothing given up: no floor");
        v.on_ack(10);
        assert_eq!(v.advance(), None);
        v.insert(11);
        assert_eq!(v.floor(), 10, "11 is given up but 10 is not resolved");
        assert_eq!(v.advance(), None);
        v.insert(10);
        assert_eq!(v.floor(), 12);
        assert_eq!(v.advance(), Some(12));
        assert_eq!(v.advance(), None, "sent once per advance");
        assert_eq!(v.repeat(), Some(12), "owed until acked");
        v.insert(5);
        assert!(!v.contains(5), "below A_rx: already delivered");
        v.on_ack(12);
        assert!(!v.floor_owed() && v.is_empty());
        assert_eq!(v.repeat(), None);
        v.insert(12);
        v.insert(14);
        assert_eq!(v.advance(), Some(13));
        v.insert(13);
        assert_eq!(v.advance(), Some(15));
    }

    /// CLAUDE.md core rule for `lambda_star`, which takes δ: through every
    /// preset ±2 %, exact in form (λ* + 1 = δ·B/A is linear in δ), rising in
    /// δ for B > 0; one and two terms.
    #[test]
    fn lambda_star_continuous_through_presets_in_delta() {
        let dbar = 28_000.0;
        let one = [Term { k: 1.0, n: 40.0, d: 3.0 * dbar, dbar }];
        let two = [Term { k: 2.0, n: 50.0, d: 3.0 * dbar, dbar }, Term { k: 1.0, n: 10.0, d: 1.3 * 40_000.0, dbar: 40_000.0 }];
        for &delta in &PRESETS {
            for terms in [&one[..], &two[..]] {
                let l0 = lambda_star(delta, terms) + 1.0;
                for f in [0.98, 1.02] {
                    let l = lambda_star(delta * f, terms) + 1.0;
                    assert!((l - f * l0).abs() <= 1e-12 * l0.abs().max(1.0), "δ = {delta} f = {f}");
                }
                assert!(lambda_star(delta * 0.98, terms) < lambda_star(delta, terms));
                assert!(lambda_star(delta, terms) < lambda_star(delta * 1.02, terms));
            }
        }
    }

    /// Absolute edges the other tests leave open (the weekly mutants job runs
    /// this crate): the `n > 0` filter of the law and of λ* against an
    /// unanchored term with a finite anchor value, the bucket and k = 0 skips
    /// of `on_first_send`, the unmeasured anchor's NaN, and every `Verdicts`
    /// accessor.
    #[test]
    fn unanchored_terms_skips_and_verdict_accessors() {
        let dbar = 28_000.0;
        let a = Term { k: 1.0, n: 40.0, d: 3.0 * dbar, dbar };
        let unanchored = Term { k: 1.0, n: 0.0, d: 3.0 * dbar, dbar };
        let mu = mu_of(0.0);
        assert_eq!(resend_margin(mu, 50.0, &[unanchored]), 0.0, "an unanchored term adds nothing");
        assert_eq!(resend_margin(mu, 50.0, &[a, unanchored]), resend_margin(mu, 50.0, &[a]));
        assert_eq!(lambda_star(50.0, &[a, unanchored]), lambda_star(50.0, &[a]));
        assert!((lambda_star(50.0, &[a]) - 99.0).abs() < 1e-9);

        let mut fd = FlowDelay::new(16);
        // An out-of-range bucket and a k = 0 share are skipped, not folded.
        fd.on_first_send(&[FlowShare { flow: 99, k: 1, sum_t_read_us: 5 }, FlowShare { flow: 3, k: 0, sum_t_read_us: 50 }], 1_000, Some(10));
        assert_eq!(fd.anchor(3).0, 0);
        assert_eq!(fd.anchor(3).1.to_bits(), f64::NAN.to_bits(), "unmeasured: the NaN constant");
        assert_eq!(fd.anchor(99).0, 0);
        fd.on_first_send(&[FlowShare { flow: 3, k: 0, sum_t_read_us: 50 }, FlowShare { flow: 3, k: 1, sum_t_read_us: 400 }], 1_000, Some(10));
        assert_eq!(fd.anchor(3), (1, 1_000.0 + 10.0 - 400.0), "the k = 0 share leaves the sum alone");

        let mut v = Verdicts::default();
        assert!(v.is_empty() && v.sent() == 0 && v.a_rx() == 0 && !v.floor_owed());
        v.on_ack(10);
        assert_eq!(v.a_rx(), 10);
        v.insert(11);
        assert!(v.contains(11) && !v.contains(10) && !v.is_empty());
        assert!(!v.floor_owed(), "11 given up, 10 not resolved: nothing owed");
        v.insert(10);
        assert!(v.floor_owed());
        assert_eq!(v.range(0, 100).collect::<Vec<_>>(), vec![10, 11]);
        assert_eq!(v.range(11, 12).collect::<Vec<_>>(), vec![11]);
        assert_eq!(v.advance(), Some(12));
        assert_eq!(v.sent(), 12);
        v.on_ack(9);
        assert_eq!(v.a_rx(), 10, "an older ack does not lower A_rx");
    }
}
