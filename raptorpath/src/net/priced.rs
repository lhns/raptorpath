//! The priced repair rate at the sender's repair seams (research, behind
//! `RWM_TEST_PRICED`, `test-seams` builds only; paper §4.4 "Research: the
//! priced repair rate", full-term-research.md §19–20):
//!
//! ```text
//! r_eff = min(r_law, r_U),   r_U = priced_rate(F, inputs, delta)
//! ```
//!
//! `r_U` replaces the brake's `spare` at each seam that took `min(r, spare)`.
//! It is evaluated once per rate-cache evaluation (the cadence the law runs
//! at, at most every SRTT/4), never per symbol; the seams read the held value.
//!
//! Inputs, each read from the engine:
//! * F(r): `MassFailure` over the rate snapshot's mass statistics, the same
//!   statistic `r_star_mass` provisions against, at the coding span W = A*.
//! * W: the span the repair law uses, A* of the previous symbol (the span is
//!   computed after the rate, so one symbol old; the window fill before the
//!   first one).
//! * x_src: source symbols sent per second over the last SRTT.
//! * SRTT, eps: the snapshot's (`srtt`, `p_upper`, the loss the law reads).
//! * t_rep: `GAP_ACK_MIN_INTERVAL` (2 ms).
//! * D: repair over source datagram bytes at the policy's symbol size.
//! * d_inf := SRTT (declared stand-in, paper §4.4 "Open": the sender has no
//!   reading of the in-order delay with no open hole yet).
//! * s = max(0, R_cc - x_wire) / x_src, graded: R_cc the congestion
//!   controller's allowed rate (Σ cwnd_i / SRTT_i over live paths, the rate the
//!   pacer reads), x_wire the symbols actually sent per second (source +
//!   repair), x_src as above, all over the last SRTT.
//! * r_max: the law's `max_overhead` ceiling.
//!
//! While F is not valid (the mass statistic's warm-up) or the rates are not
//! yet measured, r_U = r_max, so the min is r_law; those reads are counted.

use std::collections::VecDeque;

use raptorpath_math::{priced_hole_delay_ms, priced_rate_detail, MassFailure, PricedInputs};

use crate::control::RateSnapshot;

/// `GAP_ACK_MIN_INTERVAL` (net/mod.rs), ms.
const T_REP_MS: f64 = 2.0;
/// The r points of the `dcurve=` gauge: the model's d(r) near the law's rate.
const DCURVE_R: [f64; 9] = [0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.20, 0.30];
/// Resolution of U in the Gibbs weights: declared, no measured provenance.
const TAU: f64 = 0.005;
/// Datagram header of a data frame ahead of the symbol payload (tag, flags and
/// the varints), a typical size; the repair adds `REPAIR_HEADER_SIZE` and a
/// wider payload id.
const DATA_HEADER_TYP: f64 = 20.0;
const REPAIR_PAYLOAD_ID_EXTRA: f64 = 4.0;

#[derive(Default)]
pub(crate) struct Priced {
    /// `rate_cache.evaluations` this was last refreshed at.
    evals_seen: u64,
    /// A* of the last emitted symbol (0 = none yet).
    pub a_star: f64,
    /// (t_us, source total, repair total, R_cc) samples, newest last.
    ring: VecDeque<(u64, u64, u64, u64, f64)>,
    /// The held r_U (the seams' `spare`).
    pub r_u: f64,
    pi_sd: f64,
    dlaw: f64,
    dcurve: [f64; 9],
    bind_price: u64,
    s: f64,
    r_cc: f64,
    btlbw: f64,
    s_cwnd: f64,
    s_btl: f64,
    x_base: f64,
    x_src: f64,
    d_ratio: f64,
    d_inf_ms: f64,
    f_eff: f64,
    r_law: f64,
    eps: f64,
    w: f64,
    srtt_ms: f64,
    sig2: f64,
    mean_burst: f64,
    warm_now: bool,
    reads: u64,
    bind_law: u64,
    warm: u64,
    last_print_us: u64,
}

impl Priced {
    /// One seam read at rate `r_law`: refresh on a new rate evaluation, count
    /// the read, print the gauge; returns the held r_U.
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn tick(
        &mut self,
        evals: u64,
        snap: Option<&RateSnapshot>,
        r_law: f64,
        now_us: u64,
        totals: (u64, u64, u64),
        r_cc: f64,
        btlbw: f64,
        delta: f64,
        symbol_size: u16,
        diag: Option<u64>,
        acting: bool,
    ) -> f64 {
        if evals != self.evals_seen {
            self.evals_seen = evals;
            self.btlbw = btlbw;
            self.refresh(snap, r_law, now_us, totals, r_cc, delta, symbol_size);
        }
        if let Some(c) = crate::test_seams::r_fix() {
            self.r_u = c;
        }
        self.reads += 1;
        self.warm += self.warm_now as u64;
        self.bind_law += (r_law < self.r_u) as u64;
        self.bind_price += (r_law.min(self.r_u) > self.s) as u64;
        if let Some(t0) = diag {
            if now_us.saturating_sub(self.last_print_us) > 500_000 {
                self.last_print_us = now_us;
                crate::readout!(
                    "[PRICE] t={:.1}s r_law={:.4} r_u={:.4} r_eff={:.4} s={:.4} s_cwnd={:.4} s_btl={:.4} r_cc={:.0} btlbw={:.0} x_base={:.0} D={:.4} d_inf={:.2}ms F={:.3e} pi_sd={:.4} bind_law={:.3} bind_price={:.3} warm={:.3} eps={:.4} sig2={:.3} mean_burst={:.2} w={:.0} x_src={:.0} srtt={:.2}ms r_fix={} r_cap={} dlaw={:.2} dcurve={}",
                    now_us.saturating_sub(t0) as f64 / 1e6,
                    r_law,
                    self.r_u,
                    r_eff_of(r_law, self.r_u, acting),
                    self.s,
                    self.s_cwnd,
                    self.s_btl,
                    self.r_cc,
                    self.btlbw,
                    self.x_base,
                    self.d_ratio,
                    self.d_inf_ms,
                    self.f_eff,
                    self.pi_sd,
                    self.bind_law as f64 / self.reads.max(1) as f64,
                    self.bind_price as f64 / self.reads.max(1) as f64,
                    self.warm as f64 / self.reads.max(1) as f64,
                    self.eps,
                    self.sig2,
                    self.mean_burst,
                    self.w,
                    self.x_src,
                    self.srtt_ms,
                    crate::test_seams::r_fix().map_or("none".to_string(), |c| format!("{c}")),
                    crate::test_seams::r_cap_value().map_or("none".to_string(), |c| format!("{c}")),
                    self.dlaw,
                    self.dcurve_str(),
                );
            }
        }
        self.r_u
    }

    #[allow(clippy::too_many_arguments)]
    fn dcurve_str(&self) -> String {
        DCURVE_R.iter().zip(self.dcurve).map(|(r, d)| format!("{r}:{d:.2}")).collect::<Vec<_>>().join(",")
    }

    #[allow(clippy::too_many_arguments)]
    fn refresh(
        &mut self,
        snap: Option<&RateSnapshot>,
        r_law: f64,
        now_us: u64,
        totals: (u64, u64, u64),
        r_cc: f64,
        delta: f64,
        symbol_size: u16,
    ) {
        self.r_law = r_law;
        // The rates over the last SRTT: the oldest sample at least one SRTT old
        // (or the oldest held) to now.
        let srtt_us = snap.map_or(0.0, |s| s.priced_view().srtt * 1e6);
        self.ring.push_back((now_us, totals.0, totals.1, totals.2, r_cc));
        while self.ring.len() > 2 && now_us.saturating_sub(self.ring[1].0) as f64 >= srtt_us.max(2_000.0) {
            self.ring.pop_front();
        }
        let (t0, s0, _, c0, _) = self.ring[0];
        let dt = now_us.saturating_sub(t0) as f64 / 1e6;
        let n = self.ring.len() as f64;
        self.r_cc = self.ring.iter().map(|e| e.4).sum::<f64>() / n;
        // x_base: source + resend/copy datagrams per second, never the repair being priced.
        let (x_src, x_base) = if dt >= 1e-3 {
            (
                totals.0.saturating_sub(s0) as f64 / dt,
                (totals.0.saturating_sub(s0) + totals.2.saturating_sub(c0)) as f64 / dt,
            )
        } else {
            (0.0, 0.0)
        };
        self.x_src = x_src;
        self.x_base = x_base;
        let v = snap.map(|s| s.priced_view());
        if let Some(v) = &v {
            self.sig2 = v.sigma2;
            self.mean_burst = v.mean_burst;
        }
        let mf = v.as_ref().and_then(|v| {
            let w = if self.a_star >= 1.0 { self.a_star } else { v.window };
            v.level_scale.and_then(|ls| MassFailure::new(&v.mass, w, ls))
        });
        let (Some(v), Some(mf)) = (v.as_ref(), mf) else {
            self.warm_now = true;
            self.r_u = v.as_ref().map_or(f64::INFINITY, |v| v.max_overhead);
            self.pi_sd = 0.0;
            self.f_eff = f64::NAN;
            return;
        };
        if !(x_src > 0.0) || !(v.srtt > 0.0) {
            self.warm_now = true;
            self.r_u = v.max_overhead;
            self.pi_sd = 0.0;
            self.f_eff = f64::NAN;
            return;
        }
        self.warm_now = false;
        let w = if self.a_star >= 1.0 { self.a_star } else { v.window };
        let srtt_ms = v.srtt * 1e3;
        // Graded readings, gauges only: neither measures spare link capacity (cwnd stays far above
        // the link rate on a full path; btlbw reads 8x x_src on the VM).
        self.s_cwnd = (self.r_cc - x_base).max(0.0) / x_src;
        self.s_btl = (self.btlbw - x_base).max(0.0) / x_src;
        // Declared stand-in for the saturated screen cells: no free repair (s = 0), the price applies in full.
        let s = 0.0;
        let sz = symbol_size.max(1) as f64;
        self.d_ratio = (sz + DATA_HEADER_TYP + crate::fec::unified::REPAIR_HEADER_SIZE as f64 + REPAIR_PAYLOAD_ID_EXTRA) / (sz + DATA_HEADER_TYP);
        self.d_inf_ms = srtt_ms; // declared stand-in
        self.s = s;
        self.w = w;
        self.eps = v.p_upper;
        self.srtt_ms = srtt_ms;
        let inp = PricedInputs {
            w,
            x_src,
            srtt_ms,
            t_rep_ms: T_REP_MS,
            eps: v.p_upper,
            d_inf_ms: self.d_inf_ms,
            d_ratio: self.d_ratio,
            spare: s,
            r_max: v.max_overhead,
            tau: TAU,
        };
        let (r_u, pi_sd) = priced_rate_detail(|r| mf.at(r), inp, delta);
        self.r_u = r_u;
        self.pi_sd = pi_sd;
        self.f_eff = mf.at(r_law.min(r_u));
        self.dlaw = priced_hole_delay_ms(mf.at(r_law), &inp);
        for (d, r) in self.dcurve.iter_mut().zip(DCURVE_R) {
            *d = priced_hole_delay_ms(mf.at(r), &inp);
        }
    }
}

/// Σ cwnd_i / SRTT_i over the live paths, datagrams per second (the CC rate
/// `run_window_sender`'s pacer reads).
pub(crate) fn cc_rate(sched: &crate::scheduler::Scheduler) -> (f64, f64) {
    let cwnd = sched
        .live_paths_iter()
        .map(|(_, p)| {
            let s = p.srtt().as_secs_f64();
            if s > 1e-4 { p.cwnd as f64 / s } else { 0.0 }
        })
        .sum();
    let btl = sched.live_paths_iter().map(|(_, p)| p.btlbw_sym_per_s().unwrap_or(0.0)).sum();
    (cwnd, btl)
}

/// The rate the repair path uses: `min(r_law, r_U)` when the seam acts
/// (`RWM_TEST_PRICED`), the law's own rate in gauge mode.
pub(crate) fn r_eff_of(r_law: f64, r_u: f64, acting: bool) -> f64 {
    if acting { r_law.min(r_u) } else { r_law }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gauge_alone_leaves_the_law_untouched() {
        for (r_law, r_u) in [(0.2, 0.05), (0.05, 0.2), (0.0, 0.1)] {
            assert_eq!(r_eff_of(r_law, r_u, false), r_law);
            assert_eq!(r_eff_of(r_law, r_u, true), r_law.min(r_u));
        }
    }
}
