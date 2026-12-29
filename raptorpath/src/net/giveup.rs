//! The delivery price λ: the give-up law for a resend, the per-flow delay
//! anchor it reads, and the sender's verdict set and floor (paper §3.9,
//! ADR-0098).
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

use std::collections::BTreeSet;

/// μ = 1/(1 + λ), the form the law computes (μ = 0 at λ = ∞, IEEE), and
/// m_λ(δ) = 1 + (1 + λ)/δ, the one-flow give-up ratio the gauges and the
/// anchor tests read: closed forms of paper §3.9, evaluated in
/// `raptorpath-math` (ADR-0076 phase 6) so the engine and the L0 model read
/// one expression.
pub use raptorpath_math::{give_up_ratio, mu_of};

// The two forms above lived here as functions; this block keeps their line
// count, so the line numbers below (and the panic locations of the indexing
// in `FlowDelay`) are unchanged by the move (release-binary identity,
// viz-lambda-scope.md §1c).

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
/// stamps (µs, `crate::net::now_us` clock).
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

/// ô_p = SRTT_p − RTprop_p/2 in µs (paper §3.9; the ½ split is declared,
/// three-knobs Q18). `None` when either input is unmeasured.
pub fn one_way_us(srtt_measured_us: Option<u64>, rtprop_us: Option<u64>) -> Option<u64> {
    Some(srtt_measured_us?.saturating_sub(rtprop_us? / 2))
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
    raptorpath_math::lambda_star_of(delta_price, a, b)
}

/// The sender's per-seq record of its flow shares (an arena in seq order:
/// appended at a seq's first send, popped from the front on the cumulative
/// ack). A seq with no entry (not a framed source seq) has no shares.
#[derive(Default)]
pub struct SeqShares {
    arena: std::collections::VecDeque<(u64, FlowShare)>,
}

impl SeqShares {
    /// Record `shares` of `seq`; seqs arrive in increasing order.
    pub fn record(&mut self, seq: u64, shares: &[FlowShare]) {
        debug_assert!(self.arena.back().is_none_or(|&(s, _)| s < seq));
        self.arena.extend(shares.iter().map(|&s| (seq, s)));
    }

    /// `seq`'s shares into `out` (cleared first).
    pub fn get_into(&self, seq: u64, out: &mut Vec<FlowShare>) {
        out.clear();
        let i = self.arena.partition_point(|&(s, _)| s < seq);
        out.extend(self.arena.iter().skip(i).take_while(|&&(s, _)| s == seq).map(|&(_, f)| f));
    }

    /// Drop every seq below `bound` (the cumulative ack).
    pub fn prune_below(&mut self, bound: u64) {
        while self.arena.front().is_some_and(|&(s, _)| s < bound) {
            self.arena.pop_front();
        }
    }

    pub fn len(&self) -> usize {
        self.arena.len()
    }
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

/// The sender's `[GIVEUP]` gauge: since the last line, seqs given up, floors
/// sent (and of those repeats), and per flow the packets given up and the
/// packets a sent floor passed.
#[derive(Default)]
pub struct GiveUpGauge {
    seqs: u64,
    floors: u64,
    floor_rep: u64,
    flows: std::collections::BTreeMap<u16, (u64, u64)>,
}

impl GiveUpGauge {
    pub fn on_giveup(&mut self, shares: &[FlowShare]) {
        self.seqs += 1;
        for s in shares {
            self.flows.entry(s.flow).or_default().0 += s.k as u64;
        }
    }

    /// A floor went out; `passed` are the shares of the given-up seqs it passed.
    pub fn on_floor(&mut self, repeat: bool) {
        self.floors += 1;
        self.floor_rep += repeat as u64;
    }

    pub fn on_passed(&mut self, shares: &[FlowShare]) {
        for s in shares {
            self.flows.entry(s.flow).or_default().1 += s.k as u64;
        }
    }

    /// The line since the last call, reset; `None` when every count is 0.
    pub fn take_line(&mut self) -> Option<String> {
        if self.seqs == 0 && self.floors == 0 && self.flows.is_empty() {
            return None;
        }
        let flows: Vec<String> = self.flows.iter().map(|(f, (g, p))| format!("{f}:{g}/{p}")).collect();
        let line = format!("[GIVEUP] seqs={} floors={} floor_rep={} flows={}", self.seqs, self.floors, self.floor_rep, flows.join(","));
        *self = Self::default();
        Some(line)
    }
}

/// The sender's `[GIVEUP-L]` gauge (paper §3.9): the give-up curve, one line
/// per diag tick. Each judged seq lands in exactly one bucket: λ*(s) undefined
/// (`nan`, resent), λ*(s) < 0 (`neg`: given up at no λ of the dial's domain
/// [0, ∞]), or its exact λ*(s) ≥ 0, kept per (original path, resend path) and
/// split by verdict. So the curve "share given up at λ = share with λ* > λ"
/// is lossless on the whole domain, with no bin edge, and the law's
/// self-check (every given-up λ* above λ, every kept one at or below it)
/// stays checkable offline. `d_us`/`dbar_us` are the tick's means of the
/// k-weighted d_f(s) and d̄_f (the law-against-score divergence). A gap entry
/// the cumulative ack already passed has no flow shares and is no resend: it
/// is counted in `acked`, never in `judged` or `nan`.
#[derive(Default)]
pub struct GiveUpCurve {
    judged: u64,
    gave_up: u64,
    nan: u64,
    neg: u64,
    acked: u64,
    d_sum: f64,
    dbar_sum: f64,
    dbar_n: u64,
    /// (original path, resend path) → (kept λ*, given-up λ*), both ≥ 0.
    cls: std::collections::BTreeMap<(u32, u32), (Vec<f64>, Vec<f64>)>,
}

impl GiveUpCurve {
    /// One judged seq: its terms, paths and verdict.
    pub fn on_judged(&mut self, delta_price: f64, terms: &[Term], p1: u32, p2: u32, gave_up: bool) {
        // Every seq judged here was sent through `emit_source`, which records its shares; a symbol frames at
        // least one packet. A seq with none is a passed entry and goes to `on_acked`.
        debug_assert!(terms.iter().any(|t| t.k >= 1.0), "a judged seq with no flow terms");
        self.judged += 1;
        self.gave_up += gave_up as u64;
        let (mut kw, mut dsum, mut kb, mut bsum) = (0.0, 0.0, 0.0, 0.0);
        for t in terms {
            kw += t.k;
            dsum += t.k * t.d;
            if t.n > 0.0 {
                kb += t.k;
                bsum += t.k * t.dbar;
            }
        }
        if kb > 0.0 {
            self.d_sum += dsum / kw;
            self.dbar_sum += bsum / kb;
            self.dbar_n += 1;
        }
        let ls = lambda_star(delta_price, terms);
        if ls.is_nan() {
            self.nan += 1;
        } else if ls < 0.0 {
            self.neg += 1;
        } else {
            let c = self.cls.entry((p1, p2)).or_default();
            if gave_up { &mut c.1 } else { &mut c.0 }.push(ls);
        }
    }

    /// One verdict on a seq the cumulative ack already passed (no shares left).
    pub fn on_acked(&mut self) {
        self.acked += 1;
    }

    /// The line since the last call, reset; `None` when nothing was judged or passed.
    pub fn take_line(&mut self) -> Option<String> {
        if self.judged == 0 && self.acked == 0 {
            return None;
        }
        let list = |v: &mut Vec<f64>| {
            v.sort_by(f64::total_cmp);
            v.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(",")
        };
        let cls: Vec<String> = self
            .cls
            .iter_mut()
            .map(|((p1, p2), (k, g))| format!("{p1}>{p2}:{}|{}", list(k), list(g)))
            .collect();
        let (d, dbar) = if self.dbar_n > 0 {
            (self.d_sum / self.dbar_n as f64, self.dbar_sum / self.dbar_n as f64)
        } else {
            (f64::NAN, f64::NAN)
        };
        let line = format!(
            "[GIVEUP-L] judged={} gave_up={} nan={} neg={} acked={} d_us={d} dbar_us={dbar} cls={}",
            self.judged,
            self.gave_up,
            self.nan,
            self.neg,
            self.acked,
            cls.join(";")
        );
        *self = Self::default();
        Some(line)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// `[GIVEUP-L]`: every judged seq in exactly one bucket, λ* ≥ 0 kept exact
    /// and sorted per path class and verdict, silent with nothing judged.
    #[test]
    fn giveup_curve_line_is_lossless_on_the_domain() {
        let mut c = GiveUpCurve::default();
        assert_eq!(c.take_line(), None);
        let one = |x: f64| [Term { k: 1.0, n: 40.0, d: x * 28_000.0, dbar: 28_000.0 }];
        c.on_judged(50.0, &one(3.0), 0, 1, true); // λ* = 99
        c.on_judged(50.0, &one(2.25), 0, 1, false); // λ* = 61.5
        c.on_judged(50.0, &one(1.5), 0, 1, false); // λ* = 24
        c.on_judged(50.0, &one(1.0), 1, 0, false); // λ* = -1: neg
        c.on_judged(50.0, &[Term { k: 1.0, n: 0.0, d: 1.0, dbar: f64::NAN }], 1, 0, false); // undefined: nan
        c.on_acked();
        c.on_acked(); // passed by the ack: in neither judged nor nan
        let l = c.take_line().unwrap();
        assert!(l.starts_with("[GIVEUP-L] judged=5 gave_up=1 nan=1 neg=1 acked=2 "), "{l}");
        let ls = |x: f64| lambda_star(50.0, &one(x));
        assert!(ls(1.5) < ls(2.25), "sorted ascending");
        assert!(l.ends_with(&format!(" cls=0>1:{},{}|{}", ls(1.5), ls(2.25), ls(3.0))), "{l}");
        assert_eq!(c.take_line(), None, "reset after the line");
        c.on_acked();
        assert!(c.take_line().unwrap().starts_with("[GIVEUP-L] judged=0 gave_up=0 nan=0 neg=0 acked=1 "), "acked alone prints");
    }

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
            for lambda in [0.0, 1.0, 61.5, 99.0, 1e4] {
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

    #[test]
    fn seq_shares_arena_lookup_and_prune() {
        let mut a = SeqShares::default();
        let f = |flow, k| FlowShare { flow, k, sum_t_read_us: 10 };
        a.record(3, &[f(1, 2), f(2, 1)]);
        a.record(4, &[]);
        a.record(5, &[f(1, 1)]);
        let mut out = Vec::new();
        a.get_into(3, &mut out);
        assert_eq!(out, vec![f(1, 2), f(2, 1)]);
        a.get_into(4, &mut out);
        assert!(out.is_empty());
        a.get_into(5, &mut out);
        assert_eq!(out, vec![f(1, 1)]);
        a.get_into(99, &mut out);
        assert!(out.is_empty());
        a.prune_below(5);
        assert_eq!(a.len(), 1);
        a.get_into(3, &mut out);
        assert!(out.is_empty());
    }

    #[test]
    fn one_way_is_srtt_minus_half_rtprop() {
        assert_eq!(one_way_us(Some(50_000), Some(40_000)), Some(30_000));
        assert_eq!(one_way_us(None, Some(40_000)), None);
        assert_eq!(one_way_us(Some(50_000), None), None);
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
}
