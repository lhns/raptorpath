//! The delivery price λ, engine side (paper §3.9, ADR-0098). The law
//! (`Term`, `resend_margin`, `give_up`, `lambda_star`), the per-flow delay
//! anchor (`FlowShare`, `FlowDelay`) and the verdict set and floor
//! (`Verdicts`) live in `raptorpath_core::giveup`, shared with the L0 model,
//! and the closed forms in `raptorpath_math` (scope
//! docs/results/viz-lambda-scope.md §1a-1b). This file keeps the engine
//! bookkeeping (`SeqShares`), the `[GIVEUP]` and `[GIVEUP-L]` gauges, and
//! `one_way_us`.

pub use raptorpath_core::giveup::{give_up, lambda_star, resend_margin, FlowDelay, FlowShare, Term, Verdicts};
pub use raptorpath_math::{give_up_ratio, mu_of};

/// ô_p = SRTT_p − RTprop_p/2 in µs (paper §3.9; the ½ split is declared,
/// three-knobs Q18). `None` when either input is unmeasured.
pub fn one_way_us(srtt_measured_us: Option<u64>, rtprop_us: Option<u64>) -> Option<u64> {
    Some(srtt_measured_us?.saturating_sub(rtprop_us? / 2))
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
}
