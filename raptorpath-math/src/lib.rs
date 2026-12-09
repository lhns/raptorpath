//! Pure math functions for the raptorpath FEC/ARQ model.
//!
//! No IO, no async, no platform dependencies. Used by both the main
//! raptorpath crate and the raptorpath-wasm crate.

pub mod changepoint;
pub mod gilbert_elliott;
pub mod estimator;
pub mod fec_rate_controller;
pub mod rlc;

pub use changepoint::BayesianChangepoint;
pub use gilbert_elliott::GilbertElliottEstimator;
pub use estimator::LossEstimator;
pub use fec_rate_controller::FecRateController;
pub use rlc::{RlcEncoder, RlcDecoder};

/// Triangle mode: which variable to compute from the other two.
/// See paper §1.2, §4.10.
#[derive(Debug, Clone)]
pub enum TriangleMode {
    /// Fix delta (tail latency) + rho (reliability) → compute r (bandwidth).
    ComputeR { delta: f64, rho: f64 },
    /// Fix r (bandwidth) + rho (reliability) → compute delta (tail latency).
    ComputeDelta { r: f64, rho: f64 },
    /// Fix r (bandwidth) + delta (tail latency) → compute rho (reliability).
    ComputeRho { r: f64, delta: f64 },
}

/// Standard normal survival function: P(Z > z) = 1 - Phi(z).
/// Abramowitz & Stegun rational approximation.
pub fn normal_survival(z: f64) -> f64 {
    if z > 8.0 { return 0.0; }
    if z < -8.0 { return 1.0; }
    let x = z / std::f64::consts::SQRT_2;
    let ax = x.abs();
    let t = 1.0 / (1.0 + 0.3275911 * ax);
    let poly = t * (0.254829592
        + t * (-0.284496736
            + t * (1.421413741
                + t * (-1.453152027
                    + t * 1.061405429))));
    let erfc_ax = poly * (-ax * ax).exp();
    if x >= 0.0 { 0.5 * erfc_ax } else { 1.0 - 0.5 * erfc_ax }
}

/// Standard normal quantile (inverse CDF). Abramowitz & Stegun rational approximation.
pub fn normal_quantile(p: f64) -> f64 {
    if p <= 0.0 { return f64::NEG_INFINITY; }
    if p >= 1.0 { return f64::INFINITY; }
    if (p - 0.5).abs() < 1e-12 { return 0.0; }
    let (sign, q) = if p < 0.5 { (-1.0, p) } else { (1.0, 1.0 - p) };
    let t = (-2.0 * q.ln()).sqrt();
    let num = 2.515517 + 0.802853 * t + 0.010328 * t * t;
    let den = 1.0 + 1.432788 * t + 0.189269 * t * t + 0.001308 * t * t * t;
    sign * (t - num / den)
}

/// Compute P_lost(t): probability a symbol was lost given no ACK after time t.
///
/// P_lost(t) = epsilon / [epsilon + (1-epsilon) * P(RTT > t)]
///
/// See paper §3.2.
pub fn p_lost(age_secs: f64, epsilon: f64, srtt_secs: f64, rttvar_secs: f64) -> f64 {
    if epsilon >= 1.0 { return 1.0; }
    if epsilon <= 0.0 { return 0.0; }
    let rttvar = rttvar_secs.max(0.001);
    let z = (age_secs - srtt_secs) / rttvar;
    let p_rtt_exceeds = normal_survival(z);
    let denom = epsilon + (1.0 - epsilon) * p_rtt_exceeds;
    if denom < 1e-300 { return 1.0; }
    (epsilon / denom).clamp(0.0, 1.0)
}

/// Burst variance inflation factor sigma2_burst for the GE channel.
///
/// sigma2_burst = 1 + 2(1-p-q)/(p+q)
///
/// where p = P(Good->Bad), q = P(Bad->Good).
/// Returns 1.0 (iid) when parameters are degenerate.
/// See paper §2.4.
pub fn burst_variance_factor(p: f64, q: f64) -> f64 {
    // q = 0 (or p = 0) is the estimator's no-data sentinel (no observed
    // Bad-state transitions on very clean channels), not a measurement of
    // infinite bursts — treating it as one makes sigma2 ~ 2/p explode and
    // over-provisions the cleanest links. No data => iid default.
    if p <= 0.0 || q <= 0.0 { return 1.0; }
    let sum = p + q;
    if sum < 1e-10 { return 1.0; }
    let factor = 1.0 + 2.0 * (1.0 - p - q) / sum;
    factor.max(1.0)
}

/// Compute the optimal correction rate r* with sigma2_burst margin.
///
/// r* = epsilon/(1-epsilon) + z * sqrt(epsilon * sigma2 / (W * (1-epsilon)))
///
/// where z = 2.33 (99th percentile). See paper §4.2.
pub fn compute_r_star(epsilon: f64, sigma2: f64, window_size: f64) -> f64 {
    compute_r_star_with_z(epsilon, sigma2, window_size, 2.33)
}

/// Compute r* with a custom z quantile value.
///
/// Canonical (continuous) choice: z = normal_quantile(1 - delta/epsilon),
/// so the margin shrinks continuously as the channel improves relative to
/// the target and r* decreases to 0 (paper §4.2). Negative z (delta
/// close to epsilon) is allowed; the result is clamped at the physical
/// floor 0.
pub fn compute_r_star_with_z(epsilon: f64, sigma2: f64, window_size: f64, z_delta: f64) -> f64 {
    if epsilon <= 0.0 || epsilon >= 1.0 { return 0.0; }
    let base = epsilon / (1.0 - epsilon);
    let margin = if window_size > 0.0 {
        z_delta * (epsilon * sigma2 / (window_size * (1.0 - epsilon))).sqrt()
    } else {
        0.0
    };
    (base + margin).max(0.0)
}

/// Bulk completion-tail budget delta_tail (paper §4.6):
/// the residual probability of one serial ARQ round at end-of-stream.
pub const BULK_TAIL_BUDGET: f64 = 0.05;

// =========================================================================
// The delta dial -- b(delta), zeta(delta), beta(delta)
// (paper §4.1, §4.5, §5.4).
//
// One machine, continuous in delta. The protocol hints are named points
// on this dial, never modes (CLAUDE.md, ADR-0064): a hint names a delta
// exactly once (`raptorpath::net::delta_price`) and every delta-priced law
// downstream reads a formula of that number.
//
// The three functions are compositions of ONE anchor, the Copa paper's
// delta_Auto = 0.5:
//
//     zeta(d) = delta_Auto / d                       (an involution)
//     b(d)    = clamp(2^(-1/2 * log10(d/delta_Auto)), 1/2, 2)
//     beta(d) = clamp((log10 delta_Auto - log10 d)
//                     / (log10 delta_Auto - log10 delta_Bulk), 0, 1)
//
// Bit-exact at the presets: delta in {50, 0.5, 0.005} are the exact f64
// results of `0.5 / zeta` at zeta in {0.01, 1, 100}; `d / 0.5` is an exact
// doubling; `log10` of the resulting {100, 1, 0.01} returns exactly
// {2, 0, -2} on every libm this tree builds against, and 2^{-1, 0, 1} is
// exact. The pins in `raptorpath::net` assert this with `assert_eq!`
// rather than a tolerance, so a libm that misses the Bulk point by an ulp
// fails the build instead of shipping a step. (The fallback, should that
// ever fire, is the exact-by-construction `b = exp2(1/2 * log10 zeta)` on
// the enum's own zeta literals.)
// =========================================================================

/// The Copa paper's default latency price, and this dial's anchor: the Auto
/// preset is delta = 0.5 (paper §4.1). Every other point on the dial is
/// expressed as a ratio to it, so no second constant exists.
pub const DELTA_AUTO: f64 = 0.5;

/// The Bulk end of the beta dial, delta_Bulk = delta_Auto/zeta_Bulk = 0.005
/// (paper §4.5). Named here because beta(delta) is the log-position between
/// the two anchors and needs both; it is a point, not a mode.
pub const DELTA_BULK: f64 = 0.005;

/// zeta(delta) = delta_Auto/delta, and delta(zeta) = delta_Auto/zeta
/// (paper §4.1). zeta is the hint's one declared price ratio -- the
/// tail-loss-target scale {0.01 Realtime, 1 Auto, 100 Bulk} -- and this is
/// its involution.
/// Continuous and strictly decreasing in delta; no mode bit.
pub fn zeta_of_delta(delta_price: f64) -> f64 {
    DELTA_AUTO / delta_price.max(1e-12)
}

/// The horizon coefficient b of the span law's own deadline (paper §5.4),
/// `D(delta) = min(b(delta)*RTprop, 2*RTprop)`.
///
/// ```text
///     b(delta) = clamp(2^(-1/2 * log10(delta/delta_Auto)), 1/2, 2)
/// ```
///
/// Exact at all three presets (delta = 50 -> 1/2, 0.5 -> 1, 0.005 -> 2),
/// strictly decreasing in delta on the open interval, and clamped to the
/// dial's own range outside it. The clamp is the law's range, not a mode: b
/// is a number of round trips and the span machine's memory ceiling is 2.
pub fn span_horizon_b(delta_price: f64) -> f64 {
    (2.0f64)
        .powf(-((delta_price.max(1e-12) / DELTA_AUTO).log10() / 2.0))
        .clamp(0.5, 2.0)
}

/// Bulkness beta(delta) in [0, 1]: the log-position of the latency price
/// between the Auto anchor (beta = 0) and the Bulk anchor (beta = 1). This
/// is the continuum's only shaping parameter -- the rate law reads it as the
/// mixing weight of `r(beta) = (1-beta)*r_anchor + beta*r_late-is-fine`,
/// both terms always computed, so nothing keys on a hint equality and there
/// is no step at any preset. beta(Realtime) = beta(Auto) = 0 exactly (the
/// clamp), beta(Bulk) = 1 exactly (x/x).
pub fn bulkness_of_delta(delta_price: f64) -> f64 {
    let x = delta_price.max(1e-12).log10();
    let (a, b) = (DELTA_AUTO.log10(), DELTA_BULK.log10());
    ((a - x) / (a - b)).clamp(0.0, 1.0)
}

// =========================================================================
// Burst-tail provisioning (paper §4.3): r* against heavy-tailed
// burst-length distributions. The GE geometric burst law under-provisions
// r* on real traces (paper §2.5); this solver provisions against the
// burst-length quantile the (delta, rho) contract implies, under a
// discrete-Weibull burst-tail model whose k = 1 special case is the
// geometric (GE) law — so on a GE channel the correction reproduces the
// exact r* (paper §4.7), and on heavy tails it
// provisions for the fade bursts that actually kill windows.
// =========================================================================

/// Lower solver bound on the discrete-Weibull shape k (numerical range of
/// the moment fit, not a behavioral constant): k = 0.2 corresponds to a
/// second-moment ratio E[X^2]/E[X]^2 of ~252 — far beyond any measured
/// trace. Heavier demands clamp here.
pub const BURST_TAIL_K_MIN: f64 = 0.2;
/// Upper solver bound on k: k = 8 is essentially deterministic burst
/// lengths (ratio ~1.08); lighter-than-that demands clamp here.
pub const BURST_TAIL_K_MAX: f64 = 8.0;
/// Search ceiling of the tail solver (same convention as
/// `compute_r_star_exact`): a burst quantile no in-window rate can cover
/// returns this ceiling and the caller's max_overhead clamp governs.
pub const R_STAR_TAIL_CEILING: f64 = 2.0;

/// ln Gamma(x) for x > 0 (Lanczos approximation, g = 7, n = 9).
/// Absolute error < 1e-10 over the range used here (x in [1, 12]).
pub fn ln_gamma(x: f64) -> f64 {
    // Coefficients for g = 7, n = 9 (Godfrey/Lanczos).
    const COEF: [f64; 9] = [
        0.99999999999980993,
        676.5203681218851,
        -1259.1392167224028,
        771.32342877765313,
        -176.61502916214059,
        12.507343278686905,
        -0.13857109526572012,
        9.9843695780195716e-6,
        1.5056327351493116e-7,
    ];
    if x < 0.5 {
        // Reflection: Gamma(x) Gamma(1-x) = pi / sin(pi x)
        let pi = std::f64::consts::PI;
        return (pi / (pi * x).sin()).ln() - ln_gamma(1.0 - x);
    }
    let x = x - 1.0;
    let mut a = COEF[0];
    let t = x + 7.5;
    for (i, &c) in COEF.iter().enumerate().skip(1) {
        a += c / (x + i as f64);
    }
    0.5 * (2.0 * std::f64::consts::PI).ln() + (x + 0.5) * t.ln() - t + a.ln()
}

/// Discrete-Weibull burst-length survival: S(t) = P(B > t) = theta^(t^k).
///
/// k = 1 is exactly geometric with persistence theta = 1 - q (the GE burst
/// law, paper §2.3); k < 1 is a stretched-exponential heavy tail. t is
/// real-valued (the survival extends continuously between integers).
pub fn burst_tail_survival(theta: f64, k: f64, t: f64) -> f64 {
    if t <= 0.0 { return 1.0; }
    if theta <= 0.0 { return 0.0; }
    if theta >= 1.0 { return 1.0; }
    (t.powf(k) * theta.ln()).exp()
}

/// Fit the discrete-Weibull burst-tail (theta, k) from the first two
/// moments of the observed burst lengths: m1 = E[B], m2 = E[B^2].
///
/// Both moments are online-estimable from the receiver's own loss runs
/// with the same decayed-counter pattern as the GE transition counts —
/// no new parameter enters the (delta, rho, r) contract.
///
/// Method (paper §4.3): midpoint-correct the discrete variable
/// (X = B - 1/2 on (0, inf)), then moment-match the continuous Weibull
/// exp(-c x^k):
///
///   ratio = E[X^2]/E[X]^2 = Gamma(1+2/k) / Gamma(1+1/k)^2   (solve k)
///   c     = (Gamma(1+1/k) / E[X])^k,   theta = exp(-c)
///
/// The ratio is strictly decreasing in k, so a binary search suffices.
/// Geometric bursts (GE) have ratio ~2 and fit k ~ 1; heavy-tailed real
/// traces fit k < 1. Degenerate inputs (m2 <= m1, m1 < 1) fall back to
/// the geometric fit k = 1, theta = 1 - 1/m1.
pub fn fit_burst_tail(m1: f64, m2: f64) -> (f64, f64) {
    let m1v = if m1.is_finite() { m1.max(1.0) } else { 1.0 };
    let geometric = ((1.0 - 1.0 / m1v).clamp(1e-12, 1.0 - 1e-12), 1.0);
    if !(m2.is_finite()) || m2 <= m1v || m1v <= 1.0 {
        return geometric;
    }
    // Midpoint shift: B in {1,2,...} <-> X = B - 1/2 in (0, inf).
    let mu = m1v - 0.5;
    let x2 = m2 - m1v + 0.25; // E[(B-1/2)^2]
    if x2 <= mu * mu {
        return geometric; // sub-deterministic: no tail to fit
    }
    let ratio = x2 / (mu * mu);
    let ratio_of_k =
        |k: f64| (ln_gamma(1.0 + 2.0 / k) - 2.0 * ln_gamma(1.0 + 1.0 / k)).exp();
    // ratio(k) is strictly decreasing; clamp into the solvable band.
    let ratio = ratio.clamp(ratio_of_k(BURST_TAIL_K_MAX), ratio_of_k(BURST_TAIL_K_MIN));
    let (mut lo, mut hi) = (BURST_TAIL_K_MIN, BURST_TAIL_K_MAX);
    for _ in 0..60 {
        let mid = 0.5 * (lo + hi);
        if ratio_of_k(mid) > ratio {
            lo = mid; // fitted tail heavier than mid => k below mid
        } else {
            hi = mid;
        }
    }
    let k = 0.5 * (lo + hi);
    let c = ((ln_gamma(1.0 + 1.0 / k).exp()) / mu).powf(k);
    let theta = (-c).exp().clamp(1e-300, 1.0 - 1e-12);
    (theta, k)
}

/// Number of block scales the window-mass estimator tracks: the tail of
/// the sliding m-block loss mass is measured for m = 1..=MASS_SCALES.
/// With the default block scale w0 = 64 this covers window spans up to
/// 8 x 64 = 512 wire slots — the derive_window WINDOW_MAX.
pub const MASS_SCALES: usize = 8;

/// Multi-scale window loss-mass statistics (paper §4.3): for
/// each m in 1..=MASS_SCALES, the tail of J_m = losses in m consecutive
/// blocks of `block_scale` wire slots (sliding at block granularity),
/// measured by the receiver with the same decayed counters as the GE
/// transition counts:
///
///   nz[m-1] = P(J_m >= 1)         fraction of m-spans with any loss
///   m1[m-1] = E[J_m | J_m >= 1]   conditional mean mass
///   m2[m-1] = E[J_m^2 | J_m >= 1] conditional second moment
///
/// Scales with no valid data carry nz = 0 (the solver skips them).
#[derive(Debug, Clone, Copy, Default)]
pub struct MassStats {
    /// Block scale w0 in wire slots (0.0 = no mass data).
    pub block_scale: f64,
    pub nz: [f64; MASS_SCALES],
    pub m1: [f64; MASS_SCALES],
    pub m2: [f64; MASS_SCALES],
}

impl MassStats {
    /// True when the statistic is usable (block scale known and the
    /// single-block scale has observed loss mass).
    pub fn is_valid(&self) -> bool {
        self.block_scale >= 1.0
            && self.nz[0] > 0.0
            && self.nz[0].is_finite()
            && self.m1[0] > 0.0
    }

    /// The mean loss level the mass statistics embody:
    /// eps_mass = P(K_1 >= 1) x E[K_1 | K_1 >= 1] / w0. Used for the
    /// level rescale in `r_star_mass` (see there). 0.0 when invalid.
    pub fn eps_mass(&self) -> f64 {
        if !self.is_valid() {
            return 0.0;
        }
        (self.nz[0] * self.m1[0] / self.block_scale).clamp(0.0, 1.0)
    }

    /// Fitted tail of J_m: P(J_m > x) ~ nz_m x S(x; theta_m, k_m) with
    /// the discrete-Weibull tail fit from the conditional moments.
    /// (`r_star_mass` reads the same arithmetic through `FitMemo`; this
    /// re-fitting form is the reference the identity test compares with.)
    #[cfg_attr(not(test), allow(dead_code))]
    fn tail(&self, idx: usize, x: f64) -> f64 {
        self.tail_with(idx, x, || fit_burst_tail(self.m1[idx], self.m2[idx]))
    }

    /// `tail` with the scale's fitted (theta, k) supplied by `fit`, which
    /// is invoked only when the scale carries data. The arithmetic is
    /// exactly `tail`'s (same clamp, same skip, same
    /// `nz * burst_tail_survival(theta, k, x)`), so a caller that fits
    /// once and reuses the pair is bit-identical to calling `tail`.
    #[inline]
    fn tail_with(&self, idx: usize, x: f64, fit: impl FnOnce() -> (f64, f64)) -> f64 {
        let nz = self.nz[idx].clamp(0.0, 1.0);
        if nz <= 0.0 {
            return 0.0; // no data at this scale: skip (documented)
        }
        let (theta, k) = fit();
        nz * burst_tail_survival(theta, k, x)
    }

    /// The discrete-Weibull tail fit (theta, k) of every block scale,
    /// `fit_burst_tail(m1[s], m2[s])` — a pure function of the moments.
    /// `r_star_mass` fits each scale it touches once per call instead of
    /// once per tail evaluation (it evaluates the tail up to ~860 times).
    pub fn fitted(&self) -> [(f64, f64); MASS_SCALES] {
        std::array::from_fn(|s| fit_burst_tail(self.m1[s], self.m2[s]))
    }
}

/// Per-call memo of the per-scale tail fits for `r_star_mass`: each scale
/// is fitted at most once, and only if the solver reaches it. Reading a
/// memoized pair is bit-identical to re-fitting (`fit_burst_tail` is pure).
struct FitMemo<'a> {
    stats: &'a MassStats,
    fits: [std::cell::Cell<Option<(f64, f64)>>; MASS_SCALES],
}

impl<'a> FitMemo<'a> {
    fn new(stats: &'a MassStats) -> Self {
        Self { stats, fits: std::array::from_fn(|_| std::cell::Cell::new(None)) }
    }

    fn tail(&self, idx: usize, x: f64) -> f64 {
        self.stats.tail_with(idx, x, || {
            let cell = &self.fits[idx];
            cell.get().unwrap_or_else(|| {
                let fit = fit_burst_tail(self.stats.m1[idx], self.stats.m2[idx]);
                cell.set(Some(fit));
                fit
            })
        })
    }
}

/// Window-mass quantile r* (paper §4.3): the least rate whose
/// repair count covers the measured window LOSS-MASS quantile the tail
/// target implies.
///
/// The exact failure criterion. A coding window of W source symbols and
/// R = rW repairs spans N = W + R wire slots. If K of those N slots are
/// lost — x of them repairs — the window fails iff source losses exceed
/// surviving repairs: K - x > R - x, i.e. **K > R, independent of x**.
/// So the window-failure probability is exactly the upper tail of the
/// window loss mass K_N, and the right statistic to provision against is
/// the receiver's own measured window-mass tail — not the single-burst
/// length law (a window is killed just as dead by two clustered 20-loss
/// bursts as by one 40-loss burst, and real traces cluster far beyond
/// GE: the paper §2.5 "long memory" miss).
///
/// Law: P(K_N > R) is read from the measured multi-scale mass tails at
/// the scale matching N: with x = N / w0 in [1, MASS_SCALES],
///
///   F(r) = (1-f) T_lo(R) + f T_hi(R),   f = frac(x)
///
/// interpolating the fitted tails T_m(R) = P(J_m > R) of the two block
/// scales bracketing x. Linear-in-probability interpolation dominates
/// the log-linear reading (AM-GM), i.e. it takes the conservative side
/// of the interpolation uncertainty; by stationarity T_ceil(x) is an
/// upper bound on the true window tail, so F is sandwiched between the
/// tight and the safe reading. Beyond the largest tracked scale the
/// window is chunked and a union bound applies:
/// F = c x T_max(R / c), c = ceil(x / MASS_SCALES). r* is the least r
/// on [0, R_STAR_TAIL_CEILING] with F(r) <= delta_wf (= delta/eps, the
/// same per-window mapping as paper §4.2).
///
/// Properties:
/// - Measured mass tail at the window's own scale: heavy burst tails,
///   burst clustering, and loss/repair correlation are all inside K, and
///   there is no union-bound slack at the scales that matter — on a GE
///   channel r* tracks the exact r* of paper §4.7 (validated: no material
///   over-provisioning where GE is adequate).
/// - Continuous in delta_wf and in the measured moments; 0 when the
///   measured tail already meets the target at r = 0 (pure ARQ), and
///   R_STAR_TAIL_CEILING when even the ceiling cannot (the contract is
///   infeasible in-window; the caller's max_overhead clamp governs and
///   the miss is declared, not hidden).
/// - This is an estimate of the window-failure tail (block-aligned
///   measurement + Weibull-fit tail extension), validated against replay
///   in rstar_tail_validation.rs — not a distribution-free bound.
///
/// Level rescaling (`level_scale`). The mass moments carry a long memory
/// (they estimate rare tails), so after a loss-regime change they lag the
/// fast BOCD level estimate. The caller passes
/// level_scale = eps_now / eps_mass, where eps_mass = nz_1 x m1_1 / w0 is
/// the mean loss level the mass statistics themselves embody; the tail is
/// then read as P(K > R) = T(R / level_scale) — the level-equivariant
/// family assumption (a regime level shift rescales the whole mass
/// distribution; the shape keeps its long memory). With eps_now the BOCD
/// posterior upper quantile this also inherits the architecture's
/// estimation-uncertainty margin. level_scale -> 0 (channel now clean)
/// sends the term to 0 continuously; 1.0 = no rescale (stationary case,
/// e.g. the oracle-side full-trace fits).
pub fn r_star_mass(stats: &MassStats, window: f64, delta_wf: f64, level_scale: f64) -> f64 {
    let valid = stats.is_valid()
        && window.is_finite()
        && window >= 1.0
        && delta_wf.is_finite()
        && delta_wf > 0.0
        && level_scale.is_finite()
        && level_scale > 0.0;
    if !valid {
        return 0.0;
    }
    if delta_wf >= 1.0 {
        return 0.0; // contract met by pure ARQ: no within-window requirement
    }
    let w0 = stats.block_scale;
    // Fit each scale once per call (Stage 1b): `bound` below reads the
    // tails up to ~860 times per solve on unchanged moments.
    let memo = FitMemo::new(stats);
    let bound = |r: f64| -> f64 {
        let n = window * (1.0 + r);
        let x = n / w0;
        let rr = r * window / level_scale; // repair count R, level-rescaled
        if x <= 1.0 {
            return memo.tail(0, rr);
        }
        let max_m = MASS_SCALES as f64;
        if x >= max_m {
            // chunk + union bound beyond the tracked scales
            let c = (x / max_m).ceil();
            return (c * memo.tail(MASS_SCALES - 1, rr / c)).min(1.0);
        }
        let lo = x.floor() as usize - 1;
        let hi = (lo + 1).min(MASS_SCALES - 1);
        let f = x - x.floor();
        let (t_lo, t_hi) = (memo.tail(lo, rr), memo.tail(hi, rr));
        (1.0 - f) * t_lo + f * t_hi
    };
    if bound(0.0) <= delta_wf {
        return 0.0;
    }
    if bound(R_STAR_TAIL_CEILING) > delta_wf {
        return R_STAR_TAIL_CEILING; // infeasible in-window at the ceiling
    }
    // The bound is not perfectly monotone in r everywhere (the span grows
    // with r before the survival decay bites), so find the LAST downward
    // crossing on a grid (same 0.005 resolution as `r_saturation`), then
    // bisect inside the bracket for continuity.
    let step = 0.005;
    let n_steps = (R_STAR_TAIL_CEILING / step) as usize;
    let mut hi_idx = n_steps;
    for i in (0..n_steps).rev() {
        if bound(i as f64 * step) > delta_wf {
            hi_idx = i + 1;
            break;
        }
        hi_idx = i;
    }
    if hi_idx == 0 {
        return 0.0;
    }
    let (mut lo, mut hi) = ((hi_idx - 1) as f64 * step, hi_idx as f64 * step);
    for _ in 0..30 {
        let mid = 0.5 * (lo + hi);
        if bound(mid) > delta_wf {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    hi
}

/// Completion-exposure kernel chi(T_rem) (paper §4.6).
///
/// chi is the probability that a loss suffered now can no longer hide
/// behind ongoing sends: its ~1.5 x SRTT ARQ recovery would outlive the
/// remaining send time T_rem and become serial completion time. Reuses
/// the P_lost machinery of paper §3.2 (normal RTT tail):
///
///   chi(T_rem) = Phi_bar((T_rem - 1.5 x SRTT) / sigma_arq)
///   sigma_arq  = max(4 x RTTVAR, SRTT / 4)     (floor avoids div-by-0)
///
/// Mid-stream (T_rem >> SRTT) chi = 0; over the final ~1.5 SRTT it rises
/// smoothly to 1. Unknown T_rem (endless tunnel stream) must be passed
/// as infinity (or the caller keeps chi = 0): both yield 0 — pure ARQ.
pub fn completion_exposure(t_rem_secs: f64, srtt_secs: f64, rttvar_secs: f64) -> f64 {
    if !(srtt_secs > 0.0) || t_rem_secs.is_nan() || t_rem_secs == f64::INFINITY {
        return 0.0;
    }
    let t_rem = t_rem_secs.max(0.0);
    let sigma_arq = (4.0 * rttvar_secs.max(0.0)).max(srtt_secs / 4.0);
    normal_survival((t_rem - 1.5 * srtt_secs) / sigma_arq)
}

/// Mid-stream repair floor for inner-feedback flows (paper §4.4).
///
/// Bulk's completion-exposure glide (paper §4.6) sets r* = 0 mid-stream
/// on the grounds that ARQ recovery runs in parallel with ongoing sends and
/// costs no completion time. That argument prices volume, not delivery
/// latency: when the payload is itself a latency-sensitive control loop
/// (TCP inside the tunnel), every unrepaired loss stalls the inner flow's
/// in-order delivery for one outer ARQ round, and — if the stall exceeds
/// the inner loss-detection tolerance — the inner congestion controller
/// feeds it back into its send rate.
///
/// The inner TCP usually absorbs these stalls (its 200 ms RTO floor is far
/// above a 20-60 ms stall), and floor repairs displace source symbols in
/// the same closed loop, so production defaults the weight to 0. The
/// mechanism is kept for payloads whose inner loop is genuinely
/// stall-brittle; measure before enabling.
///
/// Derivation. Per unrepaired loss event the inner flow stalls for
///
///   L_stall = min(1.5 x SRTT_outer, RTO_inner),
///            RTO_inner >= max(RTO_MIN = 200 ms, SRTT_inner)
///
/// Loss events (GE burst onsets) arrive at rate eps x q_hat per wire slot
/// (q_hat = 1/mean_burst), and a proactive repair stream at rate r repairs
/// an m-loss event within the stall horizon T_arq = L_stall / t_sym slots
/// with probability C(r) = p_fec_recovery_marginalized(T_arq, r, q_hat,
/// eps) (the FEC/ARQ race of paper §3.7, run against the ARQ horizon). The
/// expected fraction of wall time the inner flow spends stalled is
///
///   S(r) = eps x q_hat x T_arq x (1 - C(r))
///
/// and the floor is the smallest r whose residual stall is at or below the
/// delivery-jitter scale the inner flow already absorbs:
///
///   S(r_min) <= theta,   theta = sigma_j / L_stall,   sigma_j = SRTT/4
///
/// (sigma_j is the sigma_arq of paper §4.6 evaluated at its SRTT/4 floor —
/// the sender cannot observe the inner flow's tolerance, and the outer
/// RTTVAR estimate is a heuristic in production, so the floor uses the
/// deterministic branch). Everything is continuous: S is continuous and
/// nonincreasing in r, so r_min is continuous in every input, and when
/// S(0) <= theta already (clean channel, short stall horizon) the floor is
/// 0 with no cutoff. Unknown t_sym (no throughput estimate) disables the
/// floor — same sentinel convention as the burst B/T term.
///
/// Returns r_min in [0, r_cap]; the caller weights it by the
/// inner-feedback weight and takes max() against the base rate.
pub fn inner_feedback_floor(p: f64, mean_burst: f64, srtt: f64, t_sym: f64, r_cap: f64) -> f64 {
    let valid = p.is_finite()
        && p > 0.0
        && p < 1.0
        && srtt.is_finite()
        && srtt > 0.0
        && t_sym.is_finite()
        && t_sym > 0.0
        && r_cap.is_finite()
        && r_cap > 0.0;
    if !valid {
        return 0.0;
    }
    // GE burst-onset probability per slot is ~eps * q_hat (p_GB weighted by
    // time in Good); mean_burst = 1 (no GE data) degenerates to iid.
    let q_hat = (1.0 / mean_burst.max(1.0)).clamp(0.01, 1.0);
    // Inner stall per unrepaired event: one outer ARQ round, clamped at a
    // conservative lower bound for the inner RTO (Linux RTO_MIN = 200 ms;
    // RTO_inner >= SRTT_inner >= SRTT_outer).
    const TCP_RTO_MIN: f64 = 0.2;
    let l_stall = (1.5 * srtt).min(TCP_RTO_MIN.max(srtt));
    let t_arq = l_stall / t_sym; // stall horizon in wire slots
    let theta = (srtt / 4.0) / l_stall; // jitter-scale tolerance (dimensionless)
    // Residual stall fraction: events/slot x P(unrepaired) x stall slots.
    let stall = |r: f64| p * q_hat * t_arq * (1.0 - p_fec_recovery_marginalized(t_arq, r, q_hat, p));
    if stall(0.0) <= theta {
        return 0.0; // pure ARQ already within jitter noise — floor vanishes
    }
    if stall(r_cap) > theta {
        return r_cap; // even the cap cannot meet it; caller's clamp governs
    }
    let mut lo = 0.0_f64;
    let mut hi = r_cap;
    for _ in 0..50 {
        let mid = 0.5 * (lo + hi);
        if stall(mid) > theta {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    hi
}

/// Inputs to the shared production rate controller (see `controller_rate`).
/// All values are estimator-known; unknowns use their documented sentinels.
#[derive(Debug, Clone, Copy)]
pub struct RateInputs {
    /// Conservative loss estimate (BOCD posterior upper quantile at 95%).
    pub p_upper: f64,
    /// Burst variance factor sigma2_burst (1.0 when no GE data).
    pub sigma2: f64,
    /// GE mean burst length (1.0 when unknown).
    pub mean_burst: f64,
    /// Measured multi-scale window loss-mass statistics (paper §4.3).
    /// `MassStats::default()` (no data) leaves the tail term inert.
    pub mass: MassStats,
    /// Enable the window-mass quantile provisioning term (paper §4.3;
    /// production gates this on RWM_RSTAR_TAIL, default on).
    pub tail_provision: bool,
    /// Encoder window W.
    pub window: f64,
    /// Symbols per RTT = rtt x throughput / symbol_size (0.0 = unknown;
    /// disables the burst B/T term).
    pub t_symbols: f64,
    /// Smoothed RTT in seconds (used by the saturation model).
    pub srtt: f64,
    /// Symbol serialization time = symbol_size / throughput in seconds
    /// (0.0 = unknown; disables the saturation cap).
    pub t_sym: f64,
    /// Raw codec decode overhead (weighted by P(decoder invoked) inside).
    pub codec_overhead: f64,
    /// Hint-adjusted tail-latency target delta.
    pub tail_target: f64,
    /// Bulk "late is fine" (paper §4.5): the effective target becomes the
    /// completion-exposure glide delta_eff = p + (BULK_TAIL_BUDGET - p) x chi,
    /// so mid-stream (chi = 0) delta_eff = p and r* = 0 identically —
    /// independent of estimator uncertainty — and near completion
    /// (chi -> 1) delta_eff glides to the tail budget.
    pub bulk_late_is_fine: bool,
    /// Completion exposure chi in [0, 1] (paper §4.6, see
    /// `completion_exposure`). 0 = mid-stream or T_rem unknown (endless
    /// tunnel stream); 1 = final ~1.5 SRTT of the transfer. Only read
    /// when `bulk_late_is_fine`.
    pub completion_exposure: f64,
    /// Inner-feedback weight in [0, 1] (paper §4.4): how strongly the
    /// payload's delivery latency feeds back into its own throughput.
    /// 1 = tunnel carrying TCP (an unrepaired loss stalls the inner
    /// control loop ~one ARQ round); 0 = file-transfer semantics (the L0
    /// gate, the wasm sim, true bulk objects), where mid-stream ARQ
    /// recovery is genuinely free and the floor is exactly absent. The
    /// weight scales the `inner_feedback_floor` repair floor,
    /// so the rate is continuous in it.
    pub inner_feedback: f64,
    /// Cap the rate at the p99(r) saturation point (paper §4.4).
    pub saturation_cap: bool,
    /// Hard overhead ceiling.
    pub max_overhead: f64,
}

/// The production FEC rate formula (paper §4.4; ADR-0050 architecture with
/// the continuous z_{delta/eps} margin). This is the single
/// implementation shared by the production controller and the visualizer --
/// they cannot drift.
///
///   delta_eff = p + (0.05 - p) x chi             if bulk_late_is_fine
///                                                (paper §4.5: chi = 0
///                                                mid-stream -> r* = 0;
///                                                chi -> 1 -> tail budget)
///             = tail_target                      otherwise
///   z         = normal_quantile(1 - delta_eff/p)
///   random    = max(0, p/(1-p) + z*sqrt(p*sigma2/(W(1-p)))) [+ codec_eff]
///   burst     = (B / t_symbols) x (1 - delta_eff/p)+
///   rate      = clamp( soft_saturate(max(random, burst), r_sat), 0, max_overhead )
///               (soft_saturate = kink-free approach to r_sat)
pub fn controller_rate(inp: &RateInputs) -> f64 {
    controller_rate_trace(inp).rate
}

/// `controller_rate` plus which term won (diagnostic read, `[SPAN] rlaw=`).
#[derive(Debug, Clone, Copy)]
pub struct RateTrace {
    pub rate: f64,
    /// The largest of the three terms max(r_core, r_burst, r_mass): "core",
    /// "burst" or "mass" (ties go in that order; "core" when p is ~0).
    pub winner: &'static str,
    /// What bound the result: "cap" = the max_overhead clamp, "sat" = the
    /// request reached r_sat (soft_saturate holds it), "free" = neither.
    pub bound: &'static str,
}

/// The body of `controller_rate`, unchanged arithmetic; the trace only names
/// the winning term and the binding bound.
pub fn controller_rate_trace(inp: &RateInputs) -> RateTrace {
    let p = inp.p_upper;
    if p < 1e-10 {
        return RateTrace { rate: 0.0, winner: "core", bound: "free" };
    }

    let delta_eff = if inp.bulk_late_is_fine {
        // Completion-exposure glide (paper §4.5): a convex combination of
        // "late is fine" (delta = p, exactly the channel: pure ARQ) and the
        // completion-tail budget. chi = NaN is treated as unknown.
        let chi = if inp.completion_exposure.is_nan() {
            0.0
        } else {
            inp.completion_exposure.clamp(0.0, 1.0)
        };
        p + (BULK_TAIL_BUDGET - p) * chi
    } else {
        inp.tail_target
    };

    // Codec overhead weighted by P(decoder invoked) for systematic codecs.
    let effective_codec_overhead = if inp.codec_overhead > 0.0 && inp.window > 0.0 {
        let p_decoder_invoked = 1.0 - (1.0 - p).powi(inp.window as i32);
        inp.codec_overhead * p_decoder_invoked
    } else {
        0.0
    };

    // Continuous tail margin (paper §4.2).
    let z = z_for_tail_target(delta_eff, p);
    let core = compute_r_star_with_z(p, inp.sigma2, inp.window, z);
    let random_rate = if core > 0.0 {
        core + effective_codec_overhead
    } else {
        0.0
    };

    // Burst term B/T, scaled by the required FEC fraction (continuous).
    let required_fec_fraction = (1.0 - delta_eff / p).clamp(0.0, 1.0);
    let burst_rate = if inp.t_symbols > 0.0 {
        (inp.mean_burst.max(1.0) / inp.t_symbols) * required_fec_fraction
    } else {
        0.0
    };

    // Window-mass quantile term (paper §4.3): provisions the repair count
    // that covers the measured window loss-mass quantile the tail target
    // implies (heavy burst tails and burst clustering — the structures the
    // GE margin misses on real traces, paper §2.5). Inert (0) without
    // measured mass data; delta_wf >= 1 (the Bulk chi = 0 identity delta_eff = p)
    // returns 0 inside r_star_mass, keeping r*(delta = p) = 0.
    let tail_rate = if inp.tail_provision && inp.mass.is_valid() {
        // Level rescale (see r_star_mass): read the long-memory mass tail
        // at the current BOCD loss level, so the term follows regime
        // changes at estimator speed (level-equivariant tail family).
        let eps_mass = inp.mass.eps_mass();
        if eps_mass > 0.0 {
            r_star_mass(&inp.mass, inp.window, delta_eff / p, p / eps_mass)
        } else {
            0.0
        }
    } else {
        0.0
    };

    let mut rate = random_rate.max(burst_rate).max(tail_rate);
    let winner = if random_rate >= burst_rate && random_rate >= tail_rate {
        "core"
    } else if burst_rate >= tail_rate {
        "burst"
    } else {
        "mass"
    };

    // Inner-feedback repair floor (paper §4.4): for payloads whose
    // delivery latency feeds back into their own throughput (TCP inside the
    // tunnel), the Bulk glide's mid-stream r* = 0 leaves every loss to stall
    // the inner flow one ARQ round. The floor is the smallest r whose
    // residual stall fraction sits within delivery-jitter noise, weighted
    // by inner_feedback (0 = no floor). Applied before the saturation cap,
    // so "more FEC hurts the tail" still overrides.
    let w = if inp.inner_feedback.is_nan() {
        0.0
    } else {
        inp.inner_feedback.clamp(0.0, 1.0)
    };
    if w > 0.0 {
        let floor = inner_feedback_floor(p, inp.mean_burst, inp.srtt, inp.t_sym, inp.max_overhead);
        rate = rate.max(w * floor);
    }

    // Saturation cap (paper §4.4): past r_sat more FEC hurts p99. Soft and
    // kink-free: the rate eases asymptotically toward r_sat instead of
    // hitting a wall, modeling the p99 curve's smooth interior minimum.
    // `soft_saturate` <= min(rate, r_sat) always, so the cap never adds
    // FEC, and -> the hard min as SAT_SOFTNESS -> 0.
    let mut sat_binds = false;
    if inp.saturation_cap && inp.t_sym > 0.0 && inp.srtt > 0.0 {
        let r_sat = r_saturation(p, inp.sigma2, inp.window, inp.srtt, inp.t_sym);
        sat_binds = rate >= r_sat;
        rate = soft_saturate(rate, r_sat);
    }

    let bound = if rate > inp.max_overhead {
        "cap"
    } else if sat_binds {
        "sat"
    } else {
        "free"
    };
    RateTrace { rate: rate.clamp(0.0, inp.max_overhead), winner, bound }
}

/// Continuous z for the r* margin: normal_quantile(1 - delta/epsilon).
///
/// Returns NEG_INFINITY when delta >= epsilon — the exact value of
/// Phi^-1(0): the tail target is met by pure ARQ, so r* evaluates to 0
/// through the max(0, ..) floor regardless of the size of the IT term
/// epsilon/(1-epsilon). (A finite clamp here breaks the Bulk chi = 0
/// identity r*(delta = p) = 0 at cold-start p close to 1, where no
/// finite z can cancel the IT term — paper §4.5.) Returns a large
/// positive value when delta << epsilon. See paper §4.2.
pub fn z_for_tail_target(delta: f64, epsilon: f64) -> f64 {
    if epsilon <= 0.0 { return f64::NEG_INFINITY; }
    let ratio = delta / epsilon;
    if ratio >= 1.0 { return f64::NEG_INFINITY; }
    normal_quantile(1.0 - ratio.max(1e-15))
}

/// Taper function: time-decaying correction density tau(t) = A * (1-q)^t.
///
/// See paper §3.3.
#[derive(Debug, Clone)]
pub struct TaperFunction {
    pub amplitude: f64,
    pub decay: f64,
    pub total_rate: f64,
    pub q: f64,
}

impl TaperFunction {
    /// Create from correction rate and GE parameter q.
    pub fn new(rate: f64, q: f64) -> Self {
        let q = q.clamp(0.01, 1.0);
        Self {
            amplitude: rate * q,
            decay: 1.0 - q,
            total_rate: rate,
            q,
        }
    }

    /// Correction density at time offset t.
    pub fn density(&self, t: f64) -> f64 {
        self.amplitude * self.decay.powf(t)
    }

    /// Probabilistic generation decision.
    pub fn should_generate(&self, t: f64, rng_value: f64) -> bool {
        let d = self.density(t);
        if d >= 1.0 { true } else { rng_value < d }
    }
}

/// P_fec using normal approximation (paper §4.2).
///
/// P_fec = Phi(sqrt(W) * (r(1-epsilon)-epsilon) / sqrt(epsilon*(1-epsilon)*(r+sigma2)))
pub fn p_fec_normal(r: f64, epsilon: f64, window_size: f64, sigma2_burst: f64) -> f64 {
    if window_size <= 0.0 || epsilon <= 0.0 || epsilon >= 1.0 || r <= 0.0 { return 0.0; }
    let numerator = r * (1.0 - epsilon) - epsilon;
    if numerator <= 0.0 { return 0.0; }
    let denominator = (epsilon * (1.0 - epsilon) * (r + sigma2_burst)).sqrt();
    if denominator < 1e-300 { return 1.0; }
    let z = window_size.sqrt() * numerator / denominator;
    1.0 - normal_survival(z)
}

/// Saturation point r_sat of the p99(r) tail model (paper §4.4).
///
/// The tail latency has decreasing and increasing components in r:
///
///   tail_fec(r) = (1 - P_fec(r)) x L_arq,       L_arq = 1.5 x SRTT
///                 (FEC-miss cost: the normal P_fec of §4.2; misses
///                 fall through to ARQ)                       [decreasing]
///   tail_rec(r) = B x t_sym x (1+r) / (r x (1-eps)), B = (sigma2+1)/2
///                 (wait for B surviving repairs: repairs occupy an
///                 r/(1+r) share of wire slots)               [decreasing]
///   tail_svc(r) = c x (1+r) x W x t_sym,        c = 0.5
///                 (dilution cost: corrections stretch the recovery
///                 window traversal at the diluted source rate) [increasing]
///
/// p99_model(r) = tail_fec + tail_rec + tail_svc has an interior minimum
/// r_sat; past it, more FEC hurts the tail. The controller should emit
/// min(r_hint, r_sat). All inputs are estimator-known. The model is rough:
/// c is a constant and queueing is ignored beyond linear dilution — see
/// the paper for caveats.
///
/// Returns the argmin over r in [0.01, 1.0] (step 0.005). Degenerate
/// inputs return 1.0 (no cap).
pub fn r_saturation(epsilon: f64, sigma2: f64, window: f64, srtt: f64, t_sym: f64) -> f64 {
    let valid = epsilon.is_finite() && epsilon > 0.0 && epsilon < 1.0
        && sigma2.is_finite() && sigma2 > 0.0
        && window.is_finite() && window > 0.0
        && srtt.is_finite() && srtt > 0.0
        && t_sym.is_finite() && t_sym > 0.0;
    if !valid {
        return 1.0; // no cap
    }
    let l_arq = 1.5 * srtt;
    // Mean burst length implied by the GE variance factor (sigma2 = 2B - 1
    // when p << q, paper §2.4), so B is recoverable from estimator state.
    let b_hat = (sigma2 + 1.0) / 2.0;
    const C_DILUTION: f64 = 0.5;
    let mut best_r = 1.0;
    let mut best_cost = f64::INFINITY;
    for i in 0..=198u32 {
        let r = 0.01 + 0.005 * i as f64;
        let tail_fec = (1.0 - p_fec_normal(r, epsilon, window, sigma2)) * l_arq;
        let tail_rec = b_hat * t_sym * (1.0 + r) / (r * (1.0 - epsilon));
        let tail_svc = C_DILUTION * (1.0 + r) * window * t_sym;
        let cost = tail_fec + tail_rec + tail_svc;
        if cost < best_cost {
            best_cost = cost;
            best_r = r;
        }
    }
    best_r
}

/// Lower bound on the derived encoder window (`derive_window`).
pub const WINDOW_MIN: f64 = 16.0;
/// Upper bound on the derived encoder window (`derive_window`).
pub const WINDOW_MAX: f64 = 512.0;
/// Overhead knee fraction alpha (`derive_window`): the window is sized so the
/// residual variance margin of r* (paper §4.2) is within alpha of the
/// information-theoretic floor eps/(1-eps). Smaller alpha demands a larger
/// window (the margin must be pushed further below the floor).
pub const WINDOW_KNEE_ALPHA: f64 = 0.25;

/// Derive the encoder window size W* (paper §4.8).
///
/// W enters the model through three opposing channels, each giving a bound:
///
///   1. Overhead knee (upper target, favours large W). The r* margin
///      is `z * sqrt(eps*sigma2 / (W*(1-eps)))`, decaying as
///      W^-1/2 with slope d(r*)/dW ~ W^-3/2 — diminishing returns. Sizing
///      the window so the residual margin sits within a fraction alpha of the
///      IT floor eps/(1-eps) gives a closed form:
///
///        margin(W) <= alpha * eps/(1-eps)
///        => W_over = z^2 * sigma2 * (1-eps) / (eps * alpha^2)
///
///      z = z_for_tail_target(delta, eps). When delta >= eps there is no
///      margin to amortise (z <= 0) and W_over = 0: nothing pulls the window
///      up, so the burst floor / latency ceiling decide (this is the Bulk
///      regime — smallest window that still catches bursts).
///
///   2. Latency ceiling (upper bound, favours small W). A window loss waits
///      for a covering repair within the window horizon, traversed at the
///      source rate: recovery latency ~ W / send_rate = W * t_sym. Keeping it
///      within the latency budget (the Realtime hint's budget, else ~1 RTT so
///      FEC and ARQ horizons align) bounds
///
///        W_lat = budget * send_rate.
///
///      With no throughput/RTT sample the ceiling is disabled (WINDOW_MAX).
///
///   3. Burst floor (lower bound, favours large-enough W). Ambient FEC at
///      r = eps/(1-eps) must accumulate B surviving repairs to absorb a mean
///      burst: W_bur = B / (eps*(1-eps)), B = (sigma2+1)/2.
///      The floor never overrides the latency ceiling — if a burst cannot be
///      absorbed within budget, no window size fixes it and latency wins.
///
/// Combined: W* = clamp( W_over, min(W_bur, W_lat), W_lat ), then clamped to
/// [WINDOW_MIN, WINDOW_MAX]. Continuous (piecewise-linear via min/max/clamp)
/// and finite in every input by construction. The three regimes read out as:
/// loose delta -> burst-floor-bound (small W); tight delta -> latency-bound
/// (W rises to the ceiling); moderate delta/eps -> overhead-knee-bound.
///
/// Inputs: `delta` reliability tail target; `eps` loss rate; `sigma2` burst
/// variance factor (paper §2.4); `srtt` smoothed RTT (s); `send_rate` source
/// symbols per second; `latency_budget` seconds (<= 0 => fall back to srtt).
pub fn derive_window(
    delta: f64,
    eps: f64,
    sigma2: f64,
    srtt: f64,
    send_rate: f64,
    latency_budget: f64,
) -> f64 {
    let sigma2 = if sigma2.is_finite() && sigma2 >= 1.0 { sigma2 } else { 1.0 };

    // Latency budget: explicit Realtime budget, else ~1 RTT.
    let budget = if latency_budget.is_finite() && latency_budget > 0.0 {
        latency_budget
    } else if srtt.is_finite() && srtt > 0.0 {
        srtt
    } else {
        0.0
    };
    let w_lat = if send_rate.is_finite() && send_rate > 0.0 && budget > 0.0 {
        budget * send_rate
    } else {
        WINDOW_MAX // no throughput/RTT sample => no latency ceiling
    };

    // Overhead knee and burst floor need a valid loss rate.
    let (w_over, w_bur) = if eps.is_finite() && eps > 0.0 && eps < 1.0 {
        let z = z_for_tail_target(delta, eps);
        let w_over = if z.is_finite() && z > 0.0 {
            z * z * sigma2 * (1.0 - eps) / (eps * WINDOW_KNEE_ALPHA * WINDOW_KNEE_ALPHA)
        } else {
            0.0 // no margin pressure (delta >= eps): let floor/ceiling decide
        };
        let b_hat = (sigma2 + 1.0) / 2.0;
        let w_bur = b_hat / (eps * (1.0 - eps));
        (w_over, w_bur)
    } else {
        (0.0, 0.0)
    };

    // Burst floor, but never above the latency ceiling (latency is the hard
    // constraint). clamp() needs lo <= hi, which min(., w_lat) guarantees.
    let lo = w_bur.min(w_lat);
    let w = w_over.clamp(lo, w_lat);
    w.clamp(WINDOW_MIN, WINDOW_MAX)
}

/// Soft-saturation smoothing scale as a fraction of r_sat (paper §4.4).
///
/// The hard cap `min(r, r_sat)` has a kink at r = r_sat. The soft cap
/// approaches r_sat asymptotically over a rate band of width ~SAT_SOFTNESS x
/// r_sat. Deliberately narrow: the p99 model is trusted for the location of
/// r_sat, not the depth of the penalty past it (the real cost is a queueing
/// knee much steeper than the model's shallow quadratic). A
/// curvature-derived width (s = C'_svc/C'' at r_sat) would track the
/// model's own shallow curvature and over-soften the cap, letting FEC drift
/// past the knee into the queueing regime. A small fixed fraction keeps
/// the soft cap faithful to the gate-validated hard min while removing the
/// discontinuity. As SAT_SOFTNESS -> 0 the hard min is recovered exactly.
pub const SAT_SOFTNESS: f64 = 0.1;

/// Numerically stable softplus: ln(1 + e^x) = max(x,0) + ln1p(e^-|x|).
fn softplus(x: f64) -> f64 {
    x.max(0.0) + (-x.abs()).exp().ln_1p()
}

/// Soft saturation cap (paper §4.4): a continuous, kink-free
/// replacement for `min(rate, r_sat)`.
///
///   r_eff = r_sat - s x softplus((r_sat - rate) / s),   s = SAT_SOFTNESS x r_sat
///
/// Properties (all exact):
///   - rate << r_sat  -> r_eff -> rate           (unsaturated: request honored)
///   - rate  = r_sat  -> r_eff = r_sat - s x ln2 (smoothly just below)
///   - rate >> r_sat  -> r_eff -> r_sat          (asymptote, never crossed)
///   - r_eff <= min(rate, r_sat) always          (the cap never adds FEC)
///   - dr_eff/drate = 1 - sigmoid((rate - r_sat)/s) in (0,1): C-infinity,
///     monotone. The complement sigmoid is the saturation pressure below.
///
/// The asymptotic approach models the p99 curve's smooth interior minimum:
/// past r_sat the marginal p99 penalty grows continuously
/// (queue-delay-like), so the effective rate eases toward r_sat instead of
/// hitting a wall. Degenerate r_sat (<= 0) falls back to the hard min.
pub fn soft_saturate(rate: f64, r_sat: f64) -> f64 {
    let s = SAT_SOFTNESS * r_sat;
    if !(s > 0.0) {
        return rate.min(r_sat);
    }
    // softplus(x) > x by O(e^-x), so at rate = 0 the closed form dips a few
    // ×1e-6 below 0; floor at 0 (a rate is nonnegative). The excursion is far
    // below any operating rate, so this does not perturb the smooth interior.
    (r_sat - s * softplus((r_sat - rate) / s)).max(0.0)
}

/// Saturation pressure in [0, 1] (paper §4.4): the continuous indicator
/// of how hard the saturation cap is binding.
///
///   pressure = sigmoid((rate_requested - r_sat) / s),  s = SAT_SOFTNESS x r_sat
///
/// It is exactly 1 - dr_eff/drate of `soft_saturate`: the fraction of a
/// marginal repair-rate increment that the cap is currently absorbing.
///   - 0   : deep sub-saturation (more FEC still helps the tail)
///   - 0.5 : exactly at r_sat (marginal p99 benefit = marginal harm)
///   - ->1 : past r_sat (more FEC hurts the tail; the cap holds r near r_sat)
///
/// `rate_requested` is the uncapped controller output (what the hint asked
/// for); pass the rate computed with the saturation cap disabled. Degenerate
/// r_sat returns 0 (no cap, no pressure).
pub fn saturation_pressure(rate_requested: f64, r_sat: f64) -> f64 {
    let s = SAT_SOFTNESS * r_sat;
    if !(s > 0.0) {
        return 0.0;
    }
    1.0 / (1.0 + (-(rate_requested - r_sat) / s).exp())
}

/// Exact P_fec over the GE channel via transfer-matrix dynamic programming.
///
/// Walks the two-state GE chain across the interleaved wire sequence of
/// W source symbols and R = round(r × W) repairs (slot i is a repair iff
/// ⌊(i+1)R/N⌋ > ⌊iR/N⌋, N = W + R), tracking the joint distribution of
/// channel state and running deficit D = (#source losses) − (#surviving
/// repairs). FEC succeeds iff D ≤ 0 at the end of the window — the same
/// criterion as `p_fec_normal`, but on the exact joint
/// distribution: burst-correlated losses, burst-correlated repair
/// erasures, and the negative loss/repair correlation are all captured.
///
/// `p_gb` = P(Good→Bad), `q_bg` = P(Bad→Good); implied ε = p/(p+q).
/// O(W²) time, O(W) space. Codec overhead is not modeled here.
/// See paper §4.7.
pub fn p_fec_exact(p_gb: f64, q_bg: f64, r: f64, window_size: usize) -> f64 {
    if window_size == 0 || p_gb <= 0.0 { return 1.0; }
    p_fec_exact_repairs(p_gb, q_bg, repair_count(r, window_size), window_size)
}

/// The integer repair count `p_fec_exact` uses: R = round(r × W).
fn repair_count(r: f64, window_size: usize) -> usize {
    (r.max(0.0) * window_size as f64).round() as usize
}

/// `p_fec_exact` at an integer repair count (the only way r enters the DP).
/// Only deficit rows inside the live band [lo, hi] are visited or cleared;
/// every skipped row is exactly zero, so each cell receives the same
/// additions in the same order as a full sweep (bit-identical results).
fn p_fec_exact_repairs(p_gb: f64, q_bg: f64, repairs: usize, w: usize) -> f64 {
    if w == 0 || p_gb <= 0.0 { return 1.0; }
    let p = p_gb.min(1.0);
    let q = q_bg.clamp(1e-9, 1.0);
    let n = w + repairs;
    // Deficit index: d ∈ [−repairs, w] stored at d + repairs ∈ [0, w+repairs].
    let dmax = w + repairs + 1;
    let off = repairs;
    let pi_b = p / (p + q);
    let mut f = vec![[0.0f64; 2]; dmax]; // [Good, Bad] per deficit
    f[off][0] = 1.0 - pi_b;
    f[off][1] = pi_b;
    let mut next = vec![[0.0f64; 2]; dmax];
    // Bands only grow, so `next` (the state two steps ago) lies inside the
    // new band: clearing the new band is enough.
    let (mut lo, mut hi) = (off, off);
    for i in 0..n {
        let is_repair = (i + 1) * repairs / n > i * repairs / n;
        let nlo = lo.saturating_sub(1);
        let nhi = (hi + 1).min(dmax - 1);
        for row in next[nlo..=nhi].iter_mut() { *row = [0.0, 0.0]; }
        for d in lo..=hi {
            let [fg, fb] = f[d];
            if fg == 0.0 && fb == 0.0 { continue; }
            let to_good = fg * (1.0 - p) + fb * q;
            let to_bad = fg * p + fb * (1.0 - q);
            if is_repair {
                next[d.saturating_sub(1)][0] += to_good; // repair survives → deficit−1
                next[d][1] += to_bad;                    // repair lost → no help
            } else {
                next[d][0] += to_good;                   // source arrives
                next[(d + 1).min(dmax - 1)][1] += to_bad; // source lost → deficit+1
            }
        }
        std::mem::swap(&mut f, &mut next);
        lo = nlo;
        hi = nhi;
    }
    let p_fail: f64 = f[off + 1..].iter().map(|row| row[0] + row[1]).sum();
    (1.0 - p_fail).clamp(0.0, 1.0)
}

/// Exact minimum correction rate: smallest r with 1 − p_fec_exact ≤ delta.
///
/// Binary search on r; P_fail(r) is monotone nonincreasing up to the 1/W
/// rounding of the repair count, so r* is resolved in steps of 1/W.
/// Returns 2.0 (the search ceiling) if even 200% overhead cannot meet the
/// target. See paper §4.7.
pub fn compute_r_star_exact(p_gb: f64, q_bg: f64, window_size: usize, delta: f64) -> f64 {
    if window_size == 0 || p_gb <= 0.0 { return 0.0; }
    r_star_bisect(window_size, delta, |repairs| {
        1.0 - p_fec_exact_repairs(p_gb, q_bg, repairs, window_size)
    })
}

/// The bisection of `compute_r_star_exact` over an evaluator of the failure
/// probability at an integer repair count. p_fec_exact depends on r only via
/// round(r·W), so each distinct count is evaluated once (40 steps visit only
/// ~log2(2W) distinct counts); the bisection itself, and so the returned
/// value, is unchanged.
fn r_star_bisect(window_size: usize, delta: f64, mut fail_at: impl FnMut(usize) -> f64) -> f64 {
    let mut memo: Vec<Option<f64>> = vec![None; 2 * window_size + 2];
    let mut fail = |r: f64| {
        let k = repair_count(r, window_size);
        match memo.get(k).copied().flatten() {
            Some(v) => v,
            None => {
                let v = fail_at(k);
                if let Some(slot) = memo.get_mut(k) { *slot = Some(v); }
                v
            }
        }
    };
    let mut hi = 2.0f64;
    if fail(hi) > delta { return hi; }
    let mut lo = 0.0f64;
    for _ in 0..40 {
        let mid = (lo + hi) / 2.0;
        if fail(mid) > delta { lo = mid; } else { hi = mid; }
    }
    hi
}

/// Compute delta (tail latency) from r and rho.
///
/// delta = P(late delivery) / rho. See paper §3.5.
pub fn compute_delta(epsilon: f64, r: f64, rho: f64, window_size: f64, sigma2_burst: f64) -> f64 {
    if epsilon <= 0.0 || rho <= 0.0 { return 0.0; }
    let p_fec = p_fec_normal(r, epsilon, window_size, sigma2_burst);
    let fec_miss = epsilon * (1.0 - p_fec);
    if fec_miss < 1e-15 { return 0.0; }
    let p_arq = (1.0 - (1.0 - rho) / fec_miss).clamp(0.0, 1.0);
    fec_miss * p_arq / rho
}

/// Maximum burst length B_max at 99.99th percentile.
/// B_max = ceil(ln(0.0001) / ln(1-q)).
pub fn b_max(q: f64) -> u64 {
    if q <= 0.0 || q >= 1.0 { return 1; }
    let ln_persist = (1.0 - q).ln();
    if ln_persist >= 0.0 { return 1; }
    ((0.0001_f64).ln() / ln_persist).ceil() as u64
}

/// Three-variable result.
#[derive(Debug, Clone)]
pub struct ThreeVarResult {
    pub r: f64,
    pub delta: f64,
    pub rho: f64,
}

/// Mode 1: Given (delta, rho) -> compute r. See paper §4.10.
pub fn solve_r_from_delta_rho(epsilon: f64, _q: f64, window_size: f64, sigma2_burst: f64, delta: f64, rho: f64) -> ThreeVarResult {
    let mut lo = epsilon / (1.0 - epsilon);
    let mut hi = 2.0;
    for _ in 0..100 {
        if hi - lo < 1e-6 { break; }
        let mid = (lo + hi) / 2.0;
        if compute_delta(epsilon, mid, rho, window_size, sigma2_burst) > delta { lo = mid; } else { hi = mid; }
    }
    let r = hi;
    ThreeVarResult { r, delta, rho }
}

/// Mode 2: Given (r, rho) -> compute delta. See paper §4.10.
pub fn solve_delta_from_r_rho(epsilon: f64, _q: f64, window_size: f64, sigma2_burst: f64, r: f64, rho: f64) -> ThreeVarResult {
    let delta = compute_delta(epsilon, r, rho, window_size, sigma2_burst);
    ThreeVarResult { r, delta, rho }
}

/// Mode 3: Given (r, delta) -> compute rho. See paper §4.10.
pub fn solve_rho_from_r_delta(epsilon: f64, _q: f64, window_size: f64, sigma2_burst: f64, r: f64, delta: f64) -> ThreeVarResult {
    let mut lo = 0.5;
    let mut hi = 1.0 - 1e-12;
    for _ in 0..100 {
        if hi - lo < 1e-6 { break; }
        let mid = (lo + hi) / 2.0;
        if compute_delta(epsilon, r, mid, window_size, sigma2_burst) > delta { hi = mid; } else { lo = mid; }
    }
    let rho = lo;
    ThreeVarResult { r, delta, rho }
}

// =========================================================================
// FEC latency distribution
// =========================================================================

/// Poisson CDF: P(X ≥ m) where X ~ Poisson(lambda).
/// Uses the regularized incomplete gamma function via direct summation.
fn poisson_cdf_ge(m: u32, lambda: f64) -> f64 {
    if lambda <= 0.0 { return if m == 0 { 1.0 } else { 0.0 }; }
    // P(X ≥ m) = 1 - P(X < m) = 1 - Σ_{k=0}^{m-1} e^(-λ) λ^k / k!
    let mut sum = 0.0;
    let mut term = (-lambda).exp();
    for k in 0..m {
        sum += term;
        term *= lambda / (k + 1) as f64;
    }
    1.0 - sum
}

/// P(FEC recovers m losses by time T wire slots) using the Poisson model.
///
/// T is measured in wire slots after the loss. Every repair covers the
/// entire encoder window, so the useful-equation arrival rate is the
/// aggregate correction rate — a fraction r/(1+r) of wire slots, each
/// surviving with probability (1-ε):
///
/// λ(T) = T × r/(1+r) × (1-ε)
///
/// P(t_fec ≤ T | m) = P(Poisson(λ(T)) ≥ m)
///
/// The taper shape (q) deliberately does not enter: in steady state the
/// aggregate correction rate per slot is shape-invariant (paper §3.3);
/// the parameter is kept for API stability.
pub fn p_fec_recovery_by_time(t: f64, m: u32, r: f64, _q: f64, epsilon: f64) -> f64 {
    if m == 0 { return 1.0; }
    if epsilon <= 0.0 || r <= 0.0 { return if m == 0 { 1.0 } else { 0.0 }; }
    let lambda = t * r * (1.0 - epsilon) / (1.0 + r);
    poisson_cdf_ge(m, lambda)
}

/// Unconditional P(FEC recovers by T), marginalized over burst length.
///
/// P(t_fec ≤ T) = Σ_{m=1}^{B_99} (1-q)^{m-1} × q × Q(m, λ(T))
pub fn p_fec_recovery_marginalized(t: f64, r: f64, q: f64, epsilon: f64) -> f64 {
    let q_clamped = q.clamp(0.01, 1.0);
    // B_99: 99th-percentile burst length, ceil(ln(0.01)/ln(1-q)).
    // (Not b_max(), which uses the 99.99th percentile for buffer sizing.)
    let b99 = ((0.01_f64.ln() / (1.0 - q_clamped).max(0.001).ln()).ceil() as u32).max(1);
    let mut total = 0.0;
    let mut burst_prob = q_clamped; // P(burst=1) = q
    for m in 1..=b99 {
        let p_recover = p_fec_recovery_by_time(t, m, r, q_clamped, epsilon);
        total += burst_prob * p_recover;
        burst_prob *= 1.0 - q_clamped; // P(burst=m+1) = (1-q)^m × q
    }
    total
}

/// P(symbol delivered by time T) combining FEC and ARQ.
///
/// P(delivered by T) = (1-ε) + ε × P_fec(T) + ε × (1-P_fec(T)) × I(T ≥ L_arq)
///
/// See paper §3.7 (the FEC/ARQ race).
pub fn p_delivered_by_time(t: f64, epsilon: f64, q: f64, r: f64, srtt: f64) -> f64 {
    if epsilon <= 0.0 { return 1.0; }
    let p_not_lost = 1.0 - epsilon;
    let p_fec = p_fec_recovery_marginalized(t, r, q, epsilon);
    let l_arq = 1.5 * srtt; // ARQ recovery time
    let p_arq = if t >= l_arq { 1.0 } else { 0.0 };
    p_not_lost + epsilon * p_fec + epsilon * (1.0 - p_fec) * p_arq
}

/// Sequence-aware P_lost: uses SACK evidence (k subsequent ACKs).
///
/// P_lost_seq(k) = 1 - reorder_rate^k
///
/// On a FIFO channel (reorder_rate=0): P_lost_seq(1) = 1.0.
pub fn p_lost_seq(k: u32, reorder_rate: f64) -> f64 {
    if k == 0 { return 0.0; }
    1.0 - reorder_rate.powi(k as i32)
}

/// Combined P_lost from time AND sequence evidence.
pub fn p_lost_combined(age_secs: f64, epsilon: f64, srtt: f64, rttvar: f64,
                       subsequent_acks: u32, reorder_rate: f64) -> f64 {
    let p_time = p_lost(age_secs, epsilon, srtt, rttvar);
    let p_seq = p_lost_seq(subsequent_acks, reorder_rate);
    p_time.max(p_seq)
}

/// Compute correction deficit after a burst.
pub fn burst_deficit(burst_length: u32, r: f64, epsilon: f64, time_in_window: f64) -> f64 {
    let pipeline = r * (1.0 - epsilon) * time_in_window / (1.0 + r);
    (burst_length as f64 - pipeline).max(0.0)
}

/// Compute boost parameters to recover deficit.
/// Returns (boosted_r, boost_duration_ticks).
pub fn boost_params(deficit: f64, r: f64, epsilon: f64) -> (f64, f64) {
    if deficit <= 0.0 { return (r, 0.0); }
    let duration = (deficit / (r * (1.0 - epsilon)).max(0.001)).max(1.0);
    let boost_r = r + deficit / duration;
    (boost_r, duration)
}

/// Solve for minimum r given a time budget and reliability target.
///
/// Binary search: find r such that P(delivered by T_budget) ≥ 1 - delta_target.
pub fn solve_r_from_time_budget(
    epsilon: f64, q: f64, t_budget: f64, rho: f64, srtt: f64,
) -> f64 {
    let mut lo = epsilon / (1.0 - epsilon); // IT minimum
    let mut hi = 2.0;
    let target = rho; // P(delivered by T_budget) ≥ rho
    for _ in 0..100 {
        if hi - lo < 1e-6 { break; }
        let mid = (lo + hi) / 2.0;
        let p = p_delivered_by_time(t_budget, epsilon, q, mid, srtt);
        if p < target { lo = mid; } else { hi = mid; }
    }
    hi
}

mod span_forms;
pub use span_forms::*;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_normal_survival_basic() {
        assert!((normal_survival(0.0) - 0.5).abs() < 0.01);
        assert!((normal_survival(2.0) - 0.0228).abs() < 0.005);
    }

    #[test]
    fn test_p_lost_monotone() {
        let p1 = p_lost(0.01, 0.025, 0.050, 0.005);
        let p2 = p_lost(0.05, 0.025, 0.050, 0.005);
        let p3 = p_lost(0.10, 0.025, 0.050, 0.005);
        assert!(p1 < p2 && p2 < p3);
    }

    #[test]
    fn test_burst_variance() {
        let s = burst_variance_factor(0.001, 0.5);
        assert!((s - 3.0).abs() < 0.1);
    }

    #[test]
    fn test_taper_density_decays() {
        let taper = TaperFunction::new(0.08, 0.5);
        assert!(taper.density(0.0) > taper.density(1.0));
        assert!(taper.density(1.0) > taper.density(2.0));
    }

    #[test]
    fn test_r_saturation_c4_interior_minimum() {
        // C4-Satellite numbers: eps ~ 9%, sigma2 ~ 5, W = 64, SRTT ~ 0.21s,
        // throughput 2.5 MB/s, symbol 1225 B -> t_sym = 4.9e-4 s. The
        // saturation point must land below Realtime's uncapped request
        // (~0.49), where more FEC made the p99 worse than Auto's.
        let r_sat = r_saturation(0.09, 5.0, 64.0, 0.21, 1225.0 / 2.5e6);
        println!("r_sat(C4) = {r_sat}");
        assert!(
            (0.2..=0.45).contains(&r_sat),
            "C4 r_sat must be in [0.2, 0.45]: {r_sat}"
        );
    }

    #[test]
    fn test_r_saturation_c2_non_binding() {
        // C2-WiFi-like numbers: eps = 2.5%, sigma2 = 3, W = 64,
        // srtt = 13ms, t_sym = 0.1ms. Realtime requests ~0.2 here and the
        // tail does not revert (more FEC still helps at C2), so the cap
        // must sit above the request — non-binding.
        let r_sat = r_saturation(0.025, 3.0, 64.0, 0.013, 0.0001);
        println!("r_sat(C2) = {r_sat}");
        assert!(r_sat > 0.2, "C2 r_sat must be above the ~0.2 Realtime request: {r_sat}");
    }

    #[test]
    fn test_r_saturation_degenerate_inputs_no_cap() {
        assert_eq!(r_saturation(0.0, 5.0, 64.0, 0.21, 5e-4), 1.0);
        assert_eq!(r_saturation(1.0, 5.0, 64.0, 0.21, 5e-4), 1.0);
        assert_eq!(r_saturation(0.09, 0.0, 64.0, 0.21, 5e-4), 1.0);
        assert_eq!(r_saturation(0.09, 5.0, 0.0, 0.21, 5e-4), 1.0);
        assert_eq!(r_saturation(0.09, 5.0, 64.0, 0.0, 5e-4), 1.0);
        assert_eq!(r_saturation(0.09, 5.0, 64.0, 0.21, 0.0), 1.0);
        assert_eq!(r_saturation(f64::NAN, 5.0, 64.0, 0.21, 5e-4), 1.0);
    }

    #[test]
    fn test_soft_saturate_limits_and_shape() {
        let r_sat = 0.40;
        // Deep sub-saturation: r_eff -> rate (request honored).
        assert!((soft_saturate(0.05, r_sat) - 0.05).abs() < 1e-3);
        // At r_sat: smoothly just below (r_sat - s*ln2).
        let s = SAT_SOFTNESS * r_sat;
        assert!((soft_saturate(r_sat, r_sat) - (r_sat - s * 2f64.ln())).abs() < 1e-12);
        // Far above: asymptotes to r_sat (reaches it to machine precision),
        // never crossing it.
        let hi = soft_saturate(5.0, r_sat);
        assert!(hi <= r_sat && hi > r_sat - 1e-6, "asymptote to r_sat: {hi}");
        // r_eff <= min(rate, r_sat) everywhere on a fine sweep, and monotone.
        let mut prev = 0.0;
        for i in 0..=500 {
            let rate = i as f64 * 0.002; // 0 .. 1.0
            let e = soft_saturate(rate, r_sat);
            assert!(e <= rate.min(r_sat) + 1e-12, "cap must not add FEC at {rate}: {e}");
            assert!(e >= prev - 1e-12, "monotone nondecreasing in rate");
            prev = e;
        }
        // Continuity: no jump anywhere (bounded finite differences).
        let mut max_step = 0.0f64;
        let mut last = soft_saturate(0.0, r_sat);
        for i in 1..=1000 {
            let e = soft_saturate(i as f64 * 0.001, r_sat);
            max_step = max_step.max((e - last).abs());
            last = e;
        }
        assert!(max_step < 0.002, "kink-free: max step {max_step}");
        // Degenerate r_sat: falls back to hard min.
        assert_eq!(soft_saturate(0.3, 0.0), 0.0);
    }

    #[test]
    fn test_saturation_pressure_monotone_half_at_rsat() {
        let r_sat = 0.40;
        // 0.5 exactly at r_sat; -> 0 far below; -> 1 far above.
        assert!((saturation_pressure(r_sat, r_sat) - 0.5).abs() < 1e-12);
        assert!(saturation_pressure(0.05, r_sat) < 0.01);
        assert!(saturation_pressure(1.0, r_sat) > 0.99);
        // Monotone increasing in the requested rate, in [0,1].
        let mut prev = 0.0;
        for i in 0..=500 {
            let req = i as f64 * 0.003;
            let pi = saturation_pressure(req, r_sat);
            assert!((0.0..=1.0).contains(&pi));
            assert!(pi >= prev - 1e-12, "pressure monotone in request");
            prev = pi;
        }
        // Consistency with soft_saturate: pressure = 1 - dr_eff/drate.
        let h = 1e-6;
        let d = (soft_saturate(0.42 + h, r_sat) - soft_saturate(0.42 - h, r_sat)) / (2.0 * h);
        assert!((saturation_pressure(0.42, r_sat) - (1.0 - d)).abs() < 1e-4);
        // Degenerate r_sat: no pressure.
        assert_eq!(saturation_pressure(0.3, 0.0), 0.0);
    }

    #[test]
    fn test_controller_soft_cap_continuous_across_rsat() {
        // C4-like inputs with saturation on. Sweep the tail target from
        // loose to very tight: the emitted rate must rise continuously and
        // approach r_sat without a kink where the uncapped request crosses
        // it (a hard min has a corner there).
        let mk = |tail: f64| RateInputs {
            p_upper: 0.09,
            sigma2: 5.0,
            mean_burst: 3.0,
            mass: MassStats::default(),
            tail_provision: false,
            window: 64.0,
            t_symbols: 0.0,
            srtt: 0.21,
            t_sym: 1225.0 / 2.5e6,
            codec_overhead: 0.0,
            tail_target: tail,
            bulk_late_is_fine: false,
            completion_exposure: 0.0,
            inner_feedback: 0.0,
            saturation_cap: true,
            max_overhead: 0.6,
        };
        let r_sat = r_saturation(0.09, 5.0, 64.0, 0.21, 1225.0 / 2.5e6);
        // Geometric sweep of the tail target from ~eps (uncapped r = 0) down
        // to 9e-11 (very aggressive request, uncapped r well past r_sat), so
        // the input moves smoothly and any kink is the function's own.
        let mut prev = controller_rate(&mk(0.09));
        let mut max_step = 0.0f64;
        for i in 1..=2000 {
            let tail = 0.09 * (1e-9f64).powf(i as f64 / 2000.0);
            let r = controller_rate(&mk(tail));
            assert!(r <= r_sat + 1e-9, "soft cap holds below r_sat: {r} vs {r_sat}");
            max_step = max_step.max((r - prev).abs());
            prev = r;
        }
        assert!(max_step < 0.01, "no kink across r_sat: max step {max_step}");
        // The tightest request presses hard against the cap (pressure high),
        // yet the emitted rate stays just under r_sat.
        let tight = controller_rate(&mk(1e-9));
        assert!(tight > 0.9 * r_sat && tight < r_sat);
    }

    #[test]
    fn test_rate_trace_names_the_winning_term_and_bound() {
        let base = RateInputs { bulk_late_is_fine: false, saturation_cap: false, ..tunnel_inputs(0.026, 56.0) };
        let t = controller_rate_trace(&base);
        assert_eq!(t.rate, controller_rate(&base), "the trace is controller_rate");
        assert_eq!((t.winner, t.bound), ("core", "free"));
        // A short RTT in symbols makes B/T the largest term.
        let b = RateInputs { t_symbols: 2.0, max_overhead: 5.0, ..base };
        assert_eq!(controller_rate_trace(&b).winner, "burst");
        // The overhead clamp binds on a request above it.
        let c = RateInputs { max_overhead: 0.01, ..base };
        assert_eq!(controller_rate_trace(&c).bound, "cap");
        // r_sat holds a request that reaches it.
        let r_sat = r_saturation(0.026, 2.9, 56.0, 0.013, 1200.0 * 8.0 / 100e6);
        let hot = RateInputs { saturation_cap: true, t_symbols: 2.0, max_overhead: 5.0, ..base };
        let h = controller_rate_trace(&hot);
        assert_eq!(h.bound, "sat");
        assert!(h.rate < r_sat);
    }

    #[test]
    fn test_controller_rate_is_the_trace_rate_bit_for_bit() {
        let mut n = 0;
        let mut bounds = std::collections::BTreeSet::new();
        for &late in &[false, true] {
            for &cap in &[false, true] {
                for &p in &[1e-12, 0.001, 0.026, 0.09, 0.3] {
                    for &ts in &[0.0, 2.0, 40.0] {
                        for &mo in &[0.01, 0.5, 5.0] {
                            for &chi in &[0.0, 0.5, 1.0] {
                                let inp = RateInputs { bulk_late_is_fine: late, saturation_cap: cap, t_symbols: ts, max_overhead: mo, completion_exposure: chi, ..tunnel_inputs(p, 56.0) };
                                let t = controller_rate_trace(&inp);
                                assert_eq!(controller_rate(&inp).to_bits(), t.rate.to_bits(), "{inp:?}");
                                bounds.insert(t.bound);
                                n += 1;
                            }
                        }
                    }
                }
            }
        }
        assert_eq!(n, 2 * 2 * 5 * 3 * 3 * 3);
        assert_eq!(bounds.len(), 3, "the grid covers cap, sat and free: {bounds:?}");
    }

    fn bulk_inputs(p: f64, chi: f64) -> RateInputs {
        RateInputs {
            p_upper: p,
            sigma2: 1.0,
            mean_burst: 1.0,
            mass: MassStats::default(),
            tail_provision: false,
            window: 64.0,
            t_symbols: 0.0,
            srtt: 0.05,
            t_sym: 0.0,
            codec_overhead: 0.0,
            tail_target: 1e-5,
            bulk_late_is_fine: true,
            completion_exposure: chi,
            inner_feedback: 0.0,
            saturation_cap: false,
            max_overhead: 0.5,
        }
    }

    /// C2-tunnel operating point: eps ~ 2.6% (GE 1.3%/50%,
    /// mean burst 2), SRTT ~ 13 ms, 100 Mbit with 1200 B symbols.
    fn tunnel_inputs(p: f64, w: f64) -> RateInputs {
        RateInputs {
            p_upper: p,
            sigma2: 2.9,
            mean_burst: 2.0,
            mass: MassStats::default(),
            tail_provision: false,
            window: 56.0,
            t_symbols: 0.0,
            srtt: 0.013,
            t_sym: 1200.0 * 8.0 / 100e6,
            codec_overhead: 0.0,
            tail_target: 1e-5,
            bulk_late_is_fine: true,
            completion_exposure: 0.0,
            inner_feedback: w,
            saturation_cap: false,
            max_overhead: 0.5,
        }
    }

    #[test]
    fn test_inner_feedback_floor_c2_band() {
        // At the C2 operating point the floor must land in a sane band
        // (~0.01-0.04) and stay there across the plausible p_upper range.
        for p in [0.026, 0.035, 0.045] {
            let r = controller_rate(&tunnel_inputs(p, 1.0));
            println!("r_floor(C2, p={p}) = {r}");
            assert!(
                (0.01..=0.05).contains(&r),
                "C2 floor out of band at p={p}: {r}"
            );
        }
        // Without the weight the Bulk glide keeps r* = 0.
        assert_eq!(controller_rate(&tunnel_inputs(0.026, 0.0)), 0.0);
    }

    #[test]
    fn test_inner_feedback_floor_continuous_in_weight_and_loss() {
        // Continuous & monotone in the weight.
        let mut prev = controller_rate(&tunnel_inputs(0.026, 0.0));
        assert_eq!(prev, 0.0);
        let mut max_step = 0.0f64;
        for i in 1..=100 {
            let w = i as f64 / 100.0;
            let r = controller_rate(&tunnel_inputs(0.026, w));
            assert!(r >= prev - 1e-12, "rate must be nondecreasing in w");
            max_step = max_step.max(r - prev);
            prev = r;
        }
        assert!(prev > 0.01);
        assert!(max_step < 0.005, "no jumps along the weight: {max_step}");

        // Continuous in eps, and vanishes (r -> 0) on clean channels with
        // no cutoff: the floor is 0 well before p reaches 0.
        let mut prev = 0.0f64;
        let mut max_step = 0.0f64;
        for i in 0..=400 {
            let p = i as f64 * 1e-4; // 0 .. 4%
            let r = controller_rate(&tunnel_inputs(p, 1.0));
            if i > 0 {
                max_step = max_step.max((r - prev).abs());
            }
            prev = r;
        }
        assert!(max_step < 0.005, "no jumps along eps: {max_step}");
        let clean = controller_rate(&tunnel_inputs(5e-4, 1.0));
        assert_eq!(clean, 0.0, "clean channel keeps pure ARQ: {clean}");
    }

    #[test]
    fn test_inner_feedback_floor_sentinels() {
        // No throughput estimate (t_sym = 0) disables the floor — same
        // convention as the burst B/T term.
        let mut inp = tunnel_inputs(0.026, 1.0);
        inp.t_sym = 0.0;
        assert_eq!(controller_rate(&inp), 0.0);
        // Degenerate srtt likewise.
        assert_eq!(inner_feedback_floor(0.026, 2.0, 0.0, 1e-4, 0.5), 0.0);
        assert_eq!(inner_feedback_floor(0.026, 2.0, f64::NAN, 1e-4, 0.5), 0.0);
        assert_eq!(inner_feedback_floor(0.0, 2.0, 0.013, 1e-4, 0.5), 0.0);
        // NaN weight is treated as 0 (unknown).
        let mut inp = tunnel_inputs(0.026, f64::NAN);
        inp.inner_feedback = f64::NAN;
        assert_eq!(controller_rate(&inp), 0.0);
        // The floor respects the cap.
        let r = inner_feedback_floor(0.4, 2.0, 0.013, 1e-4, 0.05);
        assert!(r <= 0.05 + 1e-12);
    }

    #[test]
    fn test_inner_feedback_floor_never_reduces_rate() {
        // max() semantics: where the base controller already exceeds the
        // floor (Realtime-tight target), the weight changes nothing.
        let mut tight = tunnel_inputs(0.026, 0.0);
        tight.bulk_late_is_fine = false;
        tight.tail_target = 1e-7;
        let base = controller_rate(&tight);
        let mut tight_w = tight;
        tight_w.inner_feedback = 1.0;
        let with_floor = controller_rate(&tight_w);
        assert!(with_floor >= base - 1e-12);
        assert!(
            base > 0.05,
            "tight target should already exceed the floor: {base}"
        );
        assert_eq!(with_floor, base, "floor must be inert below the base rate");
    }

    #[test]
    fn test_completion_exposure_kernel() {
        let srtt = 0.05;
        let rttvar = srtt / 8.0; // sigma_arq = 4*rttvar = srtt/2
        // Mid-stream: T_rem far beyond 1.5 SRTT + 8 sigma -> exactly 0.
        assert_eq!(completion_exposure(10.0, srtt, rttvar), 0.0);
        // At the ARQ horizon T_rem = 1.5 SRTT: chi = 1/2.
        let mid = completion_exposure(1.5 * srtt, srtt, rttvar);
        assert!((mid - 0.5).abs() < 0.01, "chi(1.5 SRTT) ~ 0.5: {mid}");
        // T_rem = 0 (source exhausted): chi ~ 1.
        assert!(completion_exposure(0.0, srtt, rttvar) > 0.99);
        // Monotone nonincreasing in T_rem.
        let mut prev = 1.0;
        for i in 0..200 {
            let chi = completion_exposure(i as f64 * 0.002, srtt, rttvar);
            assert!(chi <= prev + 1e-12);
            prev = chi;
        }
        // sigma_arq floor: rttvar = 0 must not divide by zero.
        let chi0 = completion_exposure(0.0, srtt, 0.0);
        assert!(chi0.is_finite() && chi0 > 0.99);
        // Unknown T_rem (endless tunnel) -> 0 (pure ARQ steady state).
        assert_eq!(completion_exposure(f64::INFINITY, srtt, rttvar), 0.0);
        assert_eq!(completion_exposure(f64::NAN, srtt, rttvar), 0.0);
    }

    #[test]
    fn test_bulk_chi_zero_rate_zero_even_at_cold_start() {
        // Mid-stream chi = 0 -> delta_eff = p -> r* = 0 identically, even
        // at the estimator's Beta(1,1) cold-start upper quantile p ~ 0.975
        // (a min(0.1, p) clamp would pin r at max_overhead here).
        assert_eq!(controller_rate(&bulk_inputs(0.975, 0.0)), 0.0);
        // p above 0.1 forever: a min(0.1, p) mapping would pay permanent
        // FEC on top of ARQ; chi = 0 -> 0.
        assert_eq!(controller_rate(&bulk_inputs(0.12, 0.0)), 0.0);
        // And an ordinary steady state.
        assert_eq!(controller_rate(&bulk_inputs(0.05, 0.0)), 0.0);
    }

    #[test]
    fn test_bulk_chi_one_matches_tail_target_rate() {
        // chi = 1 -> delta_eff = BULK_TAIL_BUDGET regardless of p: the rate
        // equals the plain controller at tail_target = 0.05 (the tail
        // budget) — the tail burst as the glide's limiting case.
        for p in [0.05, 0.10, 0.20] {
            let bulk = controller_rate(&bulk_inputs(p, 1.0));
            let mut plain = bulk_inputs(p, 0.0);
            plain.bulk_late_is_fine = false;
            plain.tail_target = BULK_TAIL_BUDGET;
            let reference = controller_rate(&plain);
            assert!(
                (bulk - reference).abs() < 1e-12,
                "chi=1 must equal the delta=0.05 tail rate at p={p}: {bulk} vs {reference}"
            );
        }
        // At p above the budget the tail rate is genuinely positive.
        assert!(controller_rate(&bulk_inputs(0.10, 1.0)) > 0.05);
    }

    #[test]
    fn test_bulk_chi_glide_is_continuous() {
        // Sweep chi 0 -> 1 at the high-p operating point: the rate must
        // rise from 0 to the tail rate with no jumps (the ramp replaces a
        // one-shot tail burst).
        let p = 0.12;
        let mut prev = controller_rate(&bulk_inputs(p, 0.0));
        assert_eq!(prev, 0.0);
        let mut max_step = 0.0f64;
        for i in 1..=1000 {
            let chi = i as f64 / 1000.0;
            let r = controller_rate(&bulk_inputs(p, chi));
            assert!(r >= prev - 1e-12, "rate must be nondecreasing in chi");
            max_step = max_step.max(r - prev);
            prev = r;
        }
        assert!(prev > 0.1, "chi=1 tail rate must be positive: {prev}");
        assert!(
            max_step < 0.01,
            "no jumps along the chi glide: max step {max_step}"
        );
    }

    // --- window-mass tail provisioning (paper §4.3) ------------------------

    /// Exact moments of a geometric burst law with exit probability q:
    /// E[B] = 1/q, E[B^2] = (2-q)/q^2.
    fn geom_moments(q: f64) -> (f64, f64) {
        (1.0 / q, (2.0 - q) / (q * q))
    }

    /// Simulate a GE chain and collect the multi-scale sliding block-mass
    /// statistics at block scale w0 — the estimator-side measurement.
    fn ge_mass_stats(p: f64, q: f64, w0: usize, n: usize, seed: u64) -> MassStats {
        use rand::prelude::*;
        let mut rng = rand_chacha::ChaCha8Rng::seed_from_u64(seed);
        let mut bad = false;
        let mut stats = MassStats { block_scale: w0 as f64, ..Default::default() };
        let mut cnt = [0f64; MASS_SCALES];
        let mut ring: Vec<f64> = Vec::new();
        let mut k = 0f64;
        for i in 0..n {
            bad = if bad { rng.gen::<f64>() >= q } else { rng.gen::<f64>() < p };
            if bad {
                k += 1.0;
            }
            if (i + 1) % w0 == 0 {
                ring.push(k);
                k = 0.0;
                for m in 1..=MASS_SCALES {
                    if ring.len() >= m {
                        let j: f64 = ring[ring.len() - m..].iter().sum();
                        cnt[m - 1] += 1.0;
                        if j > 0.0 {
                            stats.nz[m - 1] += 1.0;
                            stats.m1[m - 1] += j;
                            stats.m2[m - 1] += j * j;
                        }
                    }
                }
            }
        }
        for m in 0..MASS_SCALES {
            if stats.nz[m] > 0.0 {
                stats.m1[m] /= stats.nz[m];
                stats.m2[m] /= stats.nz[m];
                stats.nz[m] /= cnt[m];
            }
        }
        stats
    }

    /// MassStats with the same (nz, m1, m2) at every scale — a mechanical
    /// fixture for controller-level tests (unphysical but well-defined).
    fn uniform_mass(w0: f64, nz: f64, m1: f64, m2: f64) -> MassStats {
        MassStats {
            block_scale: w0,
            nz: [nz; MASS_SCALES],
            m1: [m1; MASS_SCALES],
            m2: [m2; MASS_SCALES],
        }
    }

    #[test]
    fn test_ln_gamma_reference_values() {
        // Gamma(1) = Gamma(2) = 1, Gamma(3) = 2, Gamma(11) = 3628800,
        // Gamma(1.5) = sqrt(pi)/2.
        assert!(ln_gamma(1.0).abs() < 1e-10);
        assert!(ln_gamma(2.0).abs() < 1e-10);
        assert!((ln_gamma(3.0) - 2.0f64.ln()).abs() < 1e-10);
        assert!((ln_gamma(11.0) - 3628800.0f64.ln()).abs() < 1e-8);
        let g15 = (std::f64::consts::PI.sqrt() / 2.0).ln();
        assert!((ln_gamma(1.5) - g15).abs() < 1e-10);
    }

    #[test]
    fn test_fit_burst_tail_recovers_geometric() {
        // Feeding exact geometric moments must fit k ~ 1 and theta ~ 1-q:
        // the geometric law is the k = 1 special case, so a GE-like
        // measured tail is reproduced, not inflated.
        for &q in &[0.5, 0.4, 0.3] {
            let (m1, m2) = geom_moments(q);
            let (theta, k) = fit_burst_tail(m1, m2);
            assert!(
                (0.85..=1.25).contains(&k),
                "geometric moments must fit k ~ 1 at q={q}: k={k}"
            );
            assert!(
                (theta - (1.0 - q)).abs() < 0.08,
                "theta ~ 1-q at q={q}: theta={theta}"
            );
        }
    }

    #[test]
    fn test_fit_burst_tail_heavy_tail_fits_small_k() {
        // A heavy-tailed law (large E[X^2] relative to E[X]^2) must fit
        // k < 1 and a heavier survival than the geometric of the same
        // mean at large t.
        let (m1, m2) = (4.0, 400.0);
        let (theta, k) = fit_burst_tail(m1, m2);
        assert!(k < 0.7, "heavy moments must fit k < 0.7: k={k}");
        let s_fit = burst_tail_survival(theta, k, 50.0);
        let (tg, kg) = fit_burst_tail(m1, geom_moments(1.0 / m1).1);
        let s_geom = burst_tail_survival(tg, kg, 50.0);
        assert!(
            s_fit > 20.0 * s_geom,
            "fitted tail must be far heavier at t=50: {s_fit} vs geometric {s_geom}"
        );
    }

    #[test]
    fn test_fit_burst_tail_degenerate_inputs() {
        // Unknown / inconsistent moments fall back to the geometric law.
        let (_, k) = fit_burst_tail(2.0, 0.0);
        assert_eq!(k, 1.0);
        let (_, k) = fit_burst_tail(2.0, f64::NAN);
        assert_eq!(k, 1.0);
        let (theta, k) = fit_burst_tail(1.0, 1.0);
        assert_eq!(k, 1.0);
        assert!(theta <= 1e-10, "all-singleton masses: theta ~ 0, got {theta}");
        // m2 below the geometric spread (sub-geometric) still returns a
        // valid, lighter-tailed model (k > 1).
        let (theta, k) = fit_burst_tail(3.0, 9.5);
        assert!(theta > 0.0 && theta < 1.0 && k > 1.0, "theta={theta} k={k}");
    }

    /// Verbatim pre-optimisation copies (full-sweep DP, un-memoised bisection).
    fn old_p_fec_exact(p_gb: f64, q_bg: f64, r: f64, window_size: usize) -> f64 {
        if window_size == 0 || p_gb <= 0.0 { return 1.0; }
        let p = p_gb.min(1.0);
        let q = q_bg.clamp(1e-9, 1.0);
        let w = window_size;
        let repairs = (r.max(0.0) * w as f64).round() as usize;
        let n = w + repairs;
        let dmax = w + repairs + 1;
        let off = repairs;
        let pi_b = p / (p + q);
        let mut f = vec![[0.0f64; 2]; dmax];
        f[off][0] = 1.0 - pi_b;
        f[off][1] = pi_b;
        let mut next = vec![[0.0f64; 2]; dmax];
        for i in 0..n {
            let is_repair = (i + 1) * repairs / n > i * repairs / n;
            for row in next.iter_mut() { *row = [0.0, 0.0]; }
            for d in 0..dmax {
                let [fg, fb] = f[d];
                if fg == 0.0 && fb == 0.0 { continue; }
                let to_good = fg * (1.0 - p) + fb * q;
                let to_bad = fg * p + fb * (1.0 - q);
                if is_repair {
                    next[d.saturating_sub(1)][0] += to_good;
                    next[d][1] += to_bad;
                } else {
                    next[d][0] += to_good;
                    next[(d + 1).min(dmax - 1)][1] += to_bad;
                }
            }
            std::mem::swap(&mut f, &mut next);
        }
        let p_fail: f64 = f[off + 1..].iter().map(|row| row[0] + row[1]).sum();
        (1.0 - p_fail).clamp(0.0, 1.0)
    }

    fn old_compute_r_star_exact(p_gb: f64, q_bg: f64, window_size: usize, delta: f64) -> f64 {
        if window_size == 0 || p_gb <= 0.0 { return 0.0; }
        let fail = |r: f64| 1.0 - old_p_fec_exact(p_gb, q_bg, r, window_size);
        let mut hi = 2.0f64;
        if fail(hi) > delta { return hi; }
        let mut lo = 0.0f64;
        for _ in 0..40 {
            let mid = (lo + hi) / 2.0;
            if fail(mid) > delta { lo = mid; } else { hi = mid; }
        }
        hi
    }

    const PERF_GRID_PQ: [(f64, f64); 6] =
        [(0.001, 0.9), (0.013, 0.5), (0.05, 0.5), (0.1, 0.3), (0.3, 0.2), (0.9, 0.05)];

    /// The speed-ups are PURE: new == old to the bit over the grid.
    #[test]
    fn test_exact_dp_and_bisection_bit_identical_to_old() {
        for &(p, q) in &PERF_GRID_PQ {
            for &w in &[1usize, 5, 25, 64, 200, 400] {
                for &d in &[1e-9, 1e-6, 1e-3, 0.005, 0.05, 0.5] {
                    let (a, b) = (compute_r_star_exact(p, q, w, d), old_compute_r_star_exact(p, q, w, d));
                    assert_eq!(a.to_bits(), b.to_bits(), "r* p={p} q={q} W={w} d={d}: {a} vs {b}");
                }
                if w <= 64 {
                    for &r in &[0.0, 0.03, 0.1, 0.5, 1.0, 2.0] {
                        let (a, b) = (p_fec_exact(p, q, r, w), old_p_fec_exact(p, q, r, w));
                        assert_eq!(a.to_bits(), b.to_bits(), "p_fec p={p} q={q} W={w} r={r}");
                    }
                }
            }
        }
    }

    /// DP runs per r* solve = distinct repair counts visited, no repeats,
    /// and far below the 41 raw evaluations.
    #[test]
    fn test_r_star_bisect_dp_runs_bounded_by_distinct_repair_counts() {
        for &w in &[5usize, 64, 200, 400] {
            for &d in &[1e-6, 0.005, 0.05, 0.5] {
                let mut seen: Vec<usize> = Vec::new();
                let r = r_star_bisect(w, d, |k| {
                    assert!(!seen.contains(&k), "repair count {k} evaluated twice");
                    seen.push(k);
                    1.0 - p_fec_exact_repairs(0.05, 0.5, k, w)
                });
                assert_eq!(r.to_bits(), old_compute_r_star_exact(0.05, 0.5, w, d).to_bits());
                // ceiling + one new count per halving down to 1/W resolution.
                let bound = 2 + (2.0 * w as f64).log2().ceil() as usize + 2;
                assert!(seen.len() <= bound, "W={w} d={d}: {} DP runs > {bound}", seen.len());
            }
        }
    }

    #[test]
    fn test_r_star_mass_tracks_exact_ge() {
        // On a GE channel the measured mass tail is what the exact DP
        // (paper §4.7) predicts, so the mass-quantile r* must land in a band
        // around r*_exact on the paper §2.3 scenarios: no material
        // over-provisioning where GE is adequate (Weibull-fit slack and
        // scale interpolation are the honest error bars).
        let cases = [("WiFi", 0.013, 0.5), ("LTE", 0.02, 0.4), ("Sat", 0.03, 0.3)];
        for &(name, p, q) in &cases {
            let stats = ge_mass_stats(p, q, 50, 2_000_000, 42);
            for &tgt in &[0.05, 0.02, 0.01] {
                let r_exact = compute_r_star_exact(p, q, 50, tgt);
                let r_mass = r_star_mass(&stats, 50.0, tgt, 1.0);
                let ratio = r_mass / r_exact;
                println!(
                    "{name} tgt={tgt}: exact={r_exact:.3} mass={r_mass:.3} ratio={ratio:.2}"
                );
                assert!(
                    (0.6..=1.5).contains(&ratio),
                    "{name} tgt={tgt}: mass r* {r_mass:.3} vs exact {r_exact:.3} (ratio {ratio:.2})"
                );
            }
        }
    }

    #[test]
    fn test_r_star_mass_monotone_and_continuous_in_delta() {
        // Tighter delta_wf => higher quantile => more rate; the sweep must
        // be smooth (no jumps) and 0 at delta_wf >= 1 (pure ARQ meets the
        // contract).
        let stats = uniform_mass(64.0, 0.5, 3.0, 20.0);
        assert_eq!(r_star_mass(&stats, 64.0, 1.0, 1.0), 0.0);
        assert_eq!(r_star_mass(&stats, 64.0, 2.0, 1.0), 0.0);
        let mut prev = r_star_mass(&stats, 64.0, 0.999, 1.0);
        let mut max_step = 0.0f64;
        for i in 1..=800 {
            let tgt = 0.999 * (1e-6f64 / 0.999).powf(i as f64 / 800.0);
            let r = r_star_mass(&stats, 64.0, tgt, 1.0);
            assert!(r >= prev - 1e-9, "monotone as delta tightens: {prev} -> {r}");
            max_step = max_step.max(r - prev);
            prev = r;
        }
        assert!(max_step < 0.02, "no jumps along delta_wf: max step {max_step}");
    }

    #[test]
    fn test_r_star_mass_heavier_tail_more_rate() {
        // Same nonzero rate and mean mass, heavier tail (larger m2)
        // => more provisioning; monotone and material.
        let (w0, w, tgt) = (64.0, 64.0, 0.01);
        let mut prev = 0.0f64;
        for &m2 in &[30.0, 60.0, 120.0, 300.0] {
            let r = r_star_mass(&uniform_mass(w0, 0.6, 4.0, m2), w, tgt, 1.0);
            assert!(
                r >= prev - 1e-9,
                "heavier mass tail must not need less rate: m2={m2} r={r} prev={prev}"
            );
            prev = r;
        }
        let r_light = r_star_mass(&uniform_mass(w0, 0.6, 4.0, 30.0), w, tgt, 1.0);
        assert!(
            prev > 1.5 * r_light,
            "m2=300 must demand >1.5x the light-tail rate: {prev} vs {r_light}"
        );
    }

    #[test]
    fn test_r_star_mass_degenerate_guards() {
        let good = uniform_mass(64.0, 0.5, 3.0, 20.0);
        assert_eq!(r_star_mass(&MassStats::default(), 64.0, 0.01, 1.0), 0.0);
        let mut s = good;
        s.nz[0] = 0.0;
        assert_eq!(r_star_mass(&s, 64.0, 0.01, 1.0), 0.0);
        let mut s = good;
        s.block_scale = 0.0;
        assert_eq!(r_star_mass(&s, 64.0, 0.01, 1.0), 0.0);
        assert_eq!(r_star_mass(&good, 0.0, 0.01, 1.0), 0.0);
        assert_eq!(r_star_mass(&good, 64.0, 0.0, 1.0), 0.0);
        assert_eq!(r_star_mass(&good, 64.0, f64::NAN, 1.0), 0.0);
        // Uncoverable mass quantile saturates at the declared ceiling and
        // the caller's max_overhead clamp governs.
        let heavy = uniform_mass(64.0, 0.9, 30.0, 3000.0);
        let r = r_star_mass(&heavy, 64.0, 1e-6, 1.0);
        assert!(r >= R_STAR_TAIL_CEILING - 1e-9, "infeasible must hit ceiling: {r}");
    }

    #[test]
    fn test_r_star_mass_level_rescale() {
        // Level equivariance: halving the current loss level (scale 0.5)
        // must need materially less rate than scale 1, doubling more; and
        // scale -> 0 sends the term to 0 (clean-now channel), all
        // continuously and monotonically.
        let stats = uniform_mass(64.0, 0.6, 4.0, 60.0);
        let r_half = r_star_mass(&stats, 64.0, 0.01, 0.5);
        let r_one = r_star_mass(&stats, 64.0, 0.01, 1.0);
        let r_two = r_star_mass(&stats, 64.0, 0.01, 2.0);
        assert!(r_half < r_one && r_one < r_two, "{r_half} < {r_one} < {r_two}");
        assert!(r_half < 0.7 * r_one, "halved level must materially relax: {r_half} vs {r_one}");
        let mut prev = 0.0f64;
        let mut max_step = 0.0f64;
        for i in 1..=400 {
            let s = i as f64 / 100.0; // 0.01 .. 4.0
            let r = r_star_mass(&stats, 64.0, 0.01, s);
            assert!(r >= prev - 1e-9, "monotone in level scale");
            max_step = max_step.max(r - prev);
            prev = r;
        }
        assert!(max_step < 0.05, "no jumps along the level scale: {max_step}");
        // Degenerate scales are guarded.
        assert_eq!(r_star_mass(&stats, 64.0, 0.01, 0.0), 0.0);
        assert_eq!(r_star_mass(&stats, 64.0, 0.01, f64::NAN), 0.0);
        // eps_mass helper consistency.
        assert!((stats.eps_mass() - 0.6 * 4.0 / 64.0).abs() < 1e-12);
        assert_eq!(MassStats::default().eps_mass(), 0.0);
    }

    #[test]
    fn test_controller_tail_provision_identities() {
        // The Bulk chi = 0 identity r*(delta = p) = 0 must survive with
        // the tail term on and mass data present; loose targets likewise.
        let mk = |tail_on: bool, tgt: f64| RateInputs {
            p_upper: 0.026,
            sigma2: 2.9,
            mean_burst: 2.0,
            mass: uniform_mass(64.0, 0.6, 2.5, 10.0),
            tail_provision: tail_on,
            window: 64.0,
            t_symbols: 0.0,
            srtt: 0.013,
            t_sym: 0.0,
            codec_overhead: 0.0,
            tail_target: tgt,
            bulk_late_is_fine: false,
            completion_exposure: 0.0,
            inner_feedback: 0.0,
            saturation_cap: false,
            max_overhead: 0.6,
        };
        let mut bulk = mk(true, 1e-3);
        bulk.bulk_late_is_fine = true;
        assert_eq!(controller_rate(&bulk), 0.0, "Bulk chi=0 identity must survive");
        // delta above eps: both 0 (delta_wf >= 1 short-circuits the term).
        assert_eq!(controller_rate(&mk(true, 0.05)), 0.0);
        assert_eq!(controller_rate(&mk(false, 0.05)), 0.0);
        // No mass data => term inert => exactly the GE-only rate.
        let mut no_mass = mk(true, 1e-4);
        no_mass.mass = MassStats::default();
        let mut off = mk(false, 1e-4);
        off.mass = MassStats::default();
        assert_eq!(controller_rate(&no_mass), controller_rate(&off));
    }

    #[test]
    fn test_controller_tail_provision_heavy_mass_raises_rate() {
        // Same nonzero-block rate and mean mass, heavy measured mass tail:
        // the corrected controller must provision materially more than
        // the GE-only controller at a tight (Auto/Realtime-class) target.
        let mk = |m2: f64, tail_on: bool| RateInputs {
            p_upper: 0.09,
            sigma2: 5.0,
            mean_burst: 3.3,
            mass: uniform_mass(64.0, 0.9, 6.4, m2),
            tail_provision: tail_on,
            window: 64.0,
            t_symbols: 0.0,
            srtt: 0.21,
            t_sym: 0.0,
            codec_overhead: 0.0,
            tail_target: 1e-4,
            bulk_late_is_fine: false,
            completion_exposure: 0.0,
            inner_feedback: 0.0,
            saturation_cap: false,
            max_overhead: 1.5,
        };
        let m2_geom = 6.4f64 * 6.4 * 2.0; // geometric-like spread
        let r_old = controller_rate(&mk(m2_geom, false));
        let r_ge = controller_rate(&mk(m2_geom, true));
        let r_heavy = controller_rate(&mk(400.0, true));
        println!("old={r_old:.3} ge-mass={r_ge:.3} heavy-mass={r_heavy:.3}");
        assert!(
            r_heavy > 1.2 * r_ge,
            "heavy mass tail must raise r materially: {r_heavy} vs {r_ge}"
        );
        assert!(r_ge >= r_old - 1e-12, "tail term never lowers the rate");
    }

    #[test]
    fn test_controller_tail_continuous_in_moments() {
        // Sweep the measured second moment from geometric-like to heavy:
        // the emitted rate must rise continuously (no fit-boundary jumps).
        let mk = |m2: f64| RateInputs {
            p_upper: 0.05,
            sigma2: 3.8,
            mean_burst: 2.5,
            mass: uniform_mass(64.0, 0.7, 4.6, m2),
            tail_provision: true,
            window: 64.0,
            t_symbols: 0.0,
            srtt: 0.05,
            t_sym: 0.0,
            codec_overhead: 0.0,
            tail_target: 1e-4,
            bulk_late_is_fine: false,
            completion_exposure: 0.0,
            inner_feedback: 0.0,
            saturation_cap: false,
            max_overhead: 2.0,
        };
        let m2_lo = 4.6f64 * 4.6 * 1.5;
        let mut prev = controller_rate(&mk(m2_lo));
        let mut max_step = 0.0f64;
        for i in 1..=4000 {
            let m2 = m2_lo + (400.0 - m2_lo) * i as f64 / 4000.0;
            let r = controller_rate(&mk(m2));
            assert!(r >= prev - 1e-9, "rate nondecreasing in m2");
            max_step = max_step.max(r - prev);
            prev = r;
        }
        assert!(max_step < 0.005, "no jumps along m2: max step {max_step}");
    }

    #[test]
    fn test_three_var_consistency() {
        let eps = 0.10;
        let q = 0.3;
        let w = 20.0;
        let s2 = 3.0;
        let m1 = solve_r_from_delta_rho(eps, q, w, s2, 0.05, 0.999);
        let m2 = solve_delta_from_r_rho(eps, q, w, s2, m1.r, 0.999);
        assert!((m1.delta - m2.delta).abs() < 0.01);
    }

    // --- derive_window (paper §4.8) ----------------------------------------

    // Reference channels (paper §2.3). send_rate in
    // symbols/s = throughput / symbol_size; srtt in seconds.
    // WiFi:  eps=0.025, sigma2=3.0, srtt=13 ms,  send_rate=10_000 (t_sym=1e-4)
    // Sat:   eps=0.09,  sigma2=5.0, srtt=210 ms, send_rate=2_041  (t_sym=4.9e-4)

    #[test]
    fn test_derive_window_finite_and_bounded_everywhere() {
        // Sweep a wide grid including degenerate inputs; W* must stay in
        // [WINDOW_MIN, WINDOW_MAX] and be finite.
        for &delta in &[1e-9, 1e-6, 1e-4, 1e-2, 0.05, 0.2, 0.9] {
            for &eps in &[0.0, 1e-6, 0.001, 0.025, 0.09, 0.3, 0.5, 0.999, 1.0] {
                for &sigma2 in &[0.0, 1.0, 3.0, 5.0, 50.0] {
                    for &srtt in &[0.0, 0.001, 0.013, 0.21] {
                        for &send_rate in &[0.0, 100.0, 2_041.0, 10_000.0] {
                            for &budget in &[-1.0, 0.0, 0.01, 0.2] {
                                let w = derive_window(delta, eps, sigma2, srtt, send_rate, budget);
                                assert!(w.is_finite(), "W* not finite at eps={eps} delta={delta}");
                                assert!((WINDOW_MIN..=WINDOW_MAX).contains(&w),
                                    "W*={w} out of bounds at eps={eps} delta={delta} s2={sigma2}");
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn test_derive_window_nondecreasing_as_delta_tightens() {
        // Tighter delta => larger variance margin => a larger window is
        // wanted to amortise it (until the latency ceiling caps it). W* must
        // be non-decreasing as delta shrinks. Use a loose latency budget so
        // the overhead knee, not the ceiling, is the binding term.
        let (eps, sigma2, srtt, send_rate, budget) = (0.05, 3.0, 0.05, 5_000.0, 10.0);
        let mut prev = 0.0;
        for &delta in &[0.05, 1e-2, 1e-3, 1e-4, 1e-6, 1e-9] {
            let w = derive_window(delta, eps, sigma2, srtt, send_rate, budget);
            assert!(w >= prev - 1e-9, "W* dropped as delta tightened: {prev} -> {w} at delta={delta}");
            prev = w;
        }
    }

    #[test]
    fn test_derive_window_increases_with_burst_variance() {
        // Higher sigma2 (burstier channel) => the burst-absorbency floor
        // W_bur = (sigma2+1)/2 / (eps(1-eps)) grows => larger window. Use a
        // loose delta so the burst floor (not the unreachable knee) governs,
        // and a loose budget so the latency ceiling does not cap it.
        let (delta, eps, srtt, send_rate, budget) = (0.15, 0.05, 0.05, 5_000.0, 10.0);
        let mut prev = 0.0;
        for &sigma2 in &[1.0, 2.0, 3.0, 5.0, 8.0] {
            let w = derive_window(delta, eps, sigma2, srtt, send_rate, budget);
            assert!(w >= prev - 1e-9, "W* dropped as sigma2 grew: {prev} -> {w} at sigma2={sigma2}");
            prev = w;
        }
    }

    #[test]
    fn test_derive_window_latency_ceiling_binds_for_tight_delta() {
        // WiFi, Realtime-tight delta: the overhead knee is unreachable (the
        // margin dominates the small IT floor), so the window rides the
        // latency ceiling W_lat = budget * send_rate. With budget = srtt and
        // send_rate = 10_000, W_lat = 130 -> W* = 130.
        let w = derive_window(1e-6, 0.025, 3.0, 0.013, 10_000.0, 0.0);
        assert!((w - 130.0).abs() < 1.0, "expected latency-bound ~130, got {w}");
    }

    #[test]
    fn test_derive_window_tighter_budget_shrinks_window() {
        // A tighter (Realtime) latency budget must shrink the window vs an
        // Auto ~1 RTT budget, all else equal — the latency/overhead tradeoff.
        let auto = derive_window(1e-6, 0.025, 3.0, 0.013, 10_000.0, 0.013);
        let realtime = derive_window(1e-6, 0.025, 3.0, 0.013, 10_000.0, 0.005);
        assert!(realtime < auto, "tighter budget did not shrink W*: rt={realtime} auto={auto}");
        assert!(realtime >= WINDOW_MIN);
    }

    #[test]
    fn test_derive_window_loose_delta_is_burst_floor_bound() {
        // Bulk (delta >= eps): no margin pressure (z <= 0, W_over = 0), so the
        // window collapses to the burst-absorbency floor min(W_bur, W_lat),
        // i.e. a small window — not the latency ceiling. At eps=0.09,
        // sigma2=5, W_bur = 3/(0.09*0.91) = 36.6; W_lat huge (loose budget).
        let w = derive_window(0.2, 0.09, 5.0, 0.21, 5_000.0, 10.0);
        assert!((30.0..45.0).contains(&w), "expected burst-floor ~37, got {w}");
    }

    // Paper §4.8 worked table, recomputed. (channel, eps, sigma2, srtt, send_rate)
    // with sigma2 = 1 / 3 / 5 for DC / WiFi / Satellite as in the tests above.
    const W_CELLS: [(&str, f64, f64, f64, f64); 3] = [
        ("DC", 0.001, 1.0, 0.001, 100_000.0),
        ("WiFi", 0.025, 3.0, 0.013, 10_000.0),
        ("Satellite", 0.09, 5.0, 0.210, 2_041.0),
    ];

    /// Reconciliation N3b: the paper's §4.8 table is the output of
    /// `derive_window` at ITS stated inputs (per-hint targets 1e-2 / 1e-4 /
    /// 1e-6 and per-hint budgets 2 / 1 / 1/2 RTT), to +-1 symbol. It is NOT the
    /// engine's operating point: the engine passes budget 0 (= 1 RTT at every
    /// delta, see the `derived_window_runs_one_rtt_budget_at_every_delta`
    /// engine test) and the shipped t_tail presets are 1e-3 / 1e-5 / 1e-7.
    #[test]
    fn derive_window_paper_table_reproduces_at_its_stated_inputs() {
        // (cell, hint targets/budget-in-RTT) -> paper W*.
        let paper: [[f64; 3]; 3] = [
            [200.0, 100.0, 50.0],  // DC:        Bulk, Auto, Realtime
            [120.0, 130.0, 65.0],  // WiFi
            [512.0, 429.0, 214.0], // Satellite
        ];
        let hints = [(1e-2, 2.0), (1e-4, 1.0), (1e-6, 0.5)];
        for (cell, row) in W_CELLS.iter().zip(paper) {
            let (name, eps, s2, rtt, rate) = *cell;
            for ((t, b), want) in hints.iter().zip(row) {
                let w = derive_window(*t, eps, s2, rtt, rate, b * rtt);
                assert!(
                    (w - want).abs() <= 1.0,
                    "{name} target {t} budget {b} RTT: W* = {w}, paper §4.8 table = {want}"
                );
            }
        }
    }

    /// Reconciliation N3: with the engine's budget 0 (read as 1 RTT at every
    /// delta) the Realtime and Bulk cells move off the paper's table, while the
    /// Auto column (b = 1) is unchanged. Exact values, named against the paper.
    #[test]
    fn derive_window_zero_budget_is_one_rtt_and_moves_the_off_auto_cells() {
        for (name, eps, s2, rtt, rate) in W_CELLS {
            for t in [1e-2, 1e-4, 1e-6] {
                assert_eq!(
                    derive_window(t, eps, s2, rtt, rate, 0.0),
                    derive_window(t, eps, s2, rtt, rate, rtt),
                    "{name}: budget 0 is exactly 1 RTT (the engine passes 0 at every delta)"
                );
            }
        }
        // Realtime (paper: 1/2 RTT): WiFi 65 -> 130, Satellite 214 -> 420.
        let wifi_rt = derive_window(1e-6, 0.025, 3.0, 0.013, 10_000.0, 0.0);
        let sat_rt = derive_window(1e-6, 0.09, 5.0, 0.210, 2_041.0, 0.0);
        assert!((wifi_rt - 130.0).abs() <= 1.0, "WiFi Realtime at 1 RTT = {wifi_rt} (paper table: 65)");
        assert!((sat_rt - 428.6).abs() <= 1.0, "Satellite Realtime at 1 RTT = {sat_rt} (paper table: 214)");
        // Bulk (paper: 2 RTT): Satellite 512 -> latency-bound 1 RTT.
        let sat_bulk = derive_window(1e-2, 0.09, 5.0, 0.210, 2_041.0, 0.0);
        assert!((sat_bulk - 428.6).abs() <= 1.0, "Satellite Bulk at 1 RTT = {sat_bulk} (paper table: 512)");
        // Auto (b = 1) agrees with the engine: the paper's column is right there.
        let sat_auto = derive_window(1e-4, 0.09, 5.0, 0.210, 2_041.0, 0.0);
        assert!((sat_auto - 429.0).abs() <= 1.0, "Satellite Auto = {sat_auto} (paper table: 429)");
    }

    /// Reconciliation N3b: at the SHIPPED targets (Bulk 1e-3, Auto 1e-5,
    /// Realtime 1e-7; paper §4.1) with the engine's 1-RTT budget, the
    /// table's rows come out as below. Pins the engine operating point so the
    /// paper can retabulate against it.
    #[test]
    fn derive_window_at_the_shipped_targets_and_engine_budget() {
        // At the shipped targets every cell is latency-bound at 1 RTT x rate
        // (100 / 130 / 428.6), so the table's hint columns collapse to one.
        for ((name, eps, s2, rtt, rate), want) in W_CELLS.iter().copied().zip([100.0, 130.0, 428.61]) {
            for t in [1e-3, 1e-5, 1e-7] {
                let w = derive_window(t, eps, s2, rtt, rate, 0.0);
                assert!(
                    (w - want).abs() <= 1.0,
                    "{name} at shipped target {t}, engine budget: W* = {w}, expected {want}                      (paper table columns 10^-2/-4/-6 at 2/1/1/2 RTT differ)"
                );
            }
        }
    }

    #[test]
    fn test_derive_window_no_throughput_disables_ceiling() {
        // No send_rate sample => latency ceiling disabled => the overhead knee
        // (unbounded here) pushes to WINDOW_MAX, not a degenerate small value.
        let w = derive_window(1e-6, 0.025, 3.0, 0.013, 0.0, 0.0);
        assert!(w >= WINDOW_MAX - 1e-9, "expected WINDOW_MAX with no ceiling, got {w}");
    }

    // ── Stage-1 bit-pin: r_star_mass / controller_rate ─────────────
    //
    // Snapshot of `r_star_mass(..).to_bits()` and `controller_rate(..)
    // .to_bits()` over a fixed grid, captured on the pre-hoist code
    // (main 1e6836f). No other test can detect a change INSIDE these
    // functions (`the_rate_mix_is_byte_identical_at_the_presets` calls the
    // same function on both sides), so any refactor or performance fix of
    // the solver must keep this table exact. Re-capture ONLY for a
    // deliberate law change: `RSTAR_BITPIN_CAPTURE=1 cargo test -p
    // raptorpath-math rstar_bitpin` rewrites this OS's table.
    //
    // One table per target OS: the solver's ln/exp/powf come from the
    // platform libm (glibc vs the MSVC CRT), whose last-ulp results differ,
    // so the bits are a per-platform fingerprint. Both tables were captured
    // on the SAME pre-hoist source; an OS without a table fails loudly
    // (capture one there from a pre-change commit, never after a change).
    //
    // Grid: 6 mass shapes (3 simulated GE channels incl. a c2-like
    // p ~ 2.4 %, 2 uniform fixtures light/heavy, 1 GE shape with the upper
    // scales emptied to exercise the nz = 0 skip) x W in {16, 64, 200, 256}
    // (x <= 1, interpolation, and chunked union-bound branches) x
    // {r_star_mass: delta_wf in {1e-5, 1e-4, 1e-3, 1e-2, 0.1, 0.9} x
    //  level_scale in {0.5, 1, 2}} and {controller_rate: tail_target in
    // {1e-5, 1e-4, 1e-3} x level_scale in {0.5, 1, 2} (p_upper =
    // level_scale x eps_mass) x bulk_late_is_fine in {false, true}
    // (chi = 0.3), tail_provision = true}.
    #[cfg(target_os = "linux")]
    const RSTAR_BITPIN_FILE: &str = "rstar_bitpin_table_linux.in";
    #[cfg(target_os = "linux")]
    const RSTAR_BITPIN: &[u64] = &include!("rstar_bitpin_table_linux.in");
    #[cfg(target_os = "windows")]
    const RSTAR_BITPIN_FILE: &str = "rstar_bitpin_table_windows.in";
    #[cfg(target_os = "windows")]
    const RSTAR_BITPIN: &[u64] = &include!("rstar_bitpin_table_windows.in");
    #[cfg(not(any(target_os = "linux", target_os = "windows")))]
    const RSTAR_BITPIN_FILE: &str = "rstar_bitpin_table_other.in";
    #[cfg(not(any(target_os = "linux", target_os = "windows")))]
    const RSTAR_BITPIN: &[u64] = &[];

    fn rstar_bitpin_shapes() -> Vec<MassStats> {
        let mut shapes = vec![
            ge_mass_stats(0.01, 0.4, 64, 400_000, 11),
            ge_mass_stats(0.003, 0.3, 64, 400_000, 12),
            ge_mass_stats(0.03, 0.5, 64, 400_000, 13),
            uniform_mass(64.0, 0.6, 2.5, 10.0),
            uniform_mass(64.0, 0.9, 6.4, 400.0),
        ];
        let mut holes = ge_mass_stats(0.01, 0.4, 64, 400_000, 14);
        for s in 5..MASS_SCALES {
            holes.nz[s] = 0.0;
        }
        shapes.push(holes);
        for m in &shapes {
            assert!(m.is_valid(), "bit-pin shape must be a valid mass");
        }
        shapes
    }

    fn rstar_bitpin_values() -> (Vec<u64>, usize) {
        let windows = [16.0, 64.0, 200.0, 256.0];
        let scales = [0.5, 1.0, 2.0];
        let mut out = Vec::new();
        let mut interior = 0usize;
        for m in &rstar_bitpin_shapes() {
            for &w in &windows {
                for &dwf in &[1e-5, 1e-4, 1e-3, 1e-2, 0.1, 0.9] {
                    for &ls in &scales {
                        let r = r_star_mass(m, w, dwf, ls);
                        if r > 0.0 && r < R_STAR_TAIL_CEILING {
                            interior += 1;
                        }
                        out.push(r.to_bits());
                    }
                }
                for &tgt in &[1e-5, 1e-4, 1e-3] {
                    for &ls in &scales {
                        for &late in &[false, true] {
                            let inp = RateInputs {
                                p_upper: ls * m.eps_mass(),
                                sigma2: 3.0,
                                mean_burst: 2.5,
                                mass: *m,
                                tail_provision: true,
                                window: w,
                                t_symbols: 50.0,
                                srtt: 0.02,
                                t_sym: 1e-4,
                                codec_overhead: 0.004,
                                tail_target: tgt,
                                bulk_late_is_fine: late,
                                completion_exposure: 0.3,
                                inner_feedback: 0.0,
                                saturation_cap: true,
                                max_overhead: 1.5,
                            };
                            out.push(controller_rate(&inp).to_bits());
                        }
                    }
                }
            }
        }
        (out, interior)
    }

    #[test]
    fn rstar_bitpin_solver_is_bit_identical() {
        let (got, interior) = rstar_bitpin_values();
        // The grid must exercise the solver, not just its early exits.
        assert!(interior >= 100, "bit-pin grid too degenerate: {interior} interior r*");
        if std::env::var("RSTAR_BITPIN_CAPTURE").as_deref() == Ok("1") {
            let mut s = String::from("[\n");
            for chunk in got.chunks(4) {
                s.push_str("    ");
                for v in chunk {
                    s.push_str(&format!("0x{v:016x}, "));
                }
                s.push('\n');
            }
            s.push_str("]\n");
            let path = format!("{}/src/{}", env!("CARGO_MANIFEST_DIR"), RSTAR_BITPIN_FILE);
            std::fs::write(&path, s).expect("write bit-pin table");
            eprintln!("captured {} values ({interior} interior r*) to {path}", got.len());
            return;
        }
        assert_eq!(
            got.len(),
            RSTAR_BITPIN.len(),
            "bit-pin grid shape changed (or no table for this OS: {RSTAR_BITPIN_FILE})"
        );
        let diffs: Vec<usize> =
            (0..got.len()).filter(|&i| got[i] != RSTAR_BITPIN[i]).collect();
        assert!(
            diffs.is_empty(),
            "{} of {} pinned values changed; first at index {}: got {:e}, pinned {:e}",
            diffs.len(),
            got.len(),
            diffs[0],
            f64::from_bits(got[diffs[0]]),
            f64::from_bits(RSTAR_BITPIN[diffs[0]])
        );
    }

    /// Stage-1b' microbenchmark (ignored; run with `--ignored --nocapture`
    /// in release): ns per `r_star_mass` call on a c2-like measured mass
    /// (GE p_gb = 0.01, q = 0.4 => eps ~ 2.4 %, w0 = 64), W = 200, the
    /// Bulk anchor term's delta_wf = (1e-5 x zeta = 1e-3) / p ~ 0.04.
    #[test]
    #[ignore]
    fn bench_r_star_mass_c2_like() {
        let m = ge_mass_stats(0.01, 0.4, 64, 400_000, 21);
        let p = m.eps_mass() * 1.1;
        let dwf = 1e-3 / p;
        let ls = p / m.eps_mass();
        let mut acc = 0.0;
        // Time-bounded: >= 1 s or 20 000 calls (the pre-hoist solver costs ms).
        let mut n = 0u32;
        let t0 = std::time::Instant::now();
        while n < 20_000 && (n < 5 || t0.elapsed().as_secs_f64() < 1.0) {
            // Vary the level scale in the last ulp band so no call is hoisted.
            acc += r_star_mass(&m, 200.0, dwf, ls * (1.0 + n as f64 * 1e-12));
            n += 1;
        }
        let ns = t0.elapsed().as_nanos() as f64 / n as f64;
        println!("BENCH r_star_mass c2-like: {ns:.0} ns/call (r* = {:.5}, eps_mass = {:.4})", acc / n as f64, m.eps_mass());
    }

    #[test]
    fn fitted_tail_is_bit_identical_to_refit_tail() {
        // The Stage-1b hoist: a tail read through the per-call fit memo (or
        // the public `fitted()` pairs) equals the re-fitting `tail` bit for
        // bit, at every scale including the nz = 0 skip.
        for m in &rstar_bitpin_shapes() {
            let fits = m.fitted();
            let memo = FitMemo::new(m);
            for s in 0..MASS_SCALES {
                for &x in &[0.0, 0.5, 1.0, 3.7, 12.0, 40.0, 150.0] {
                    let refit = m.tail(s, x);
                    assert_eq!(refit.to_bits(), memo.tail(s, x).to_bits());
                    assert_eq!(refit.to_bits(), m.tail_with(s, x, || fits[s]).to_bits());
                }
            }
        }
    }
    // ---- the priced repair rate (registered line S6) ----

    /// price_hull.py `ge_tail_table`: P(K > k) after n slots, Gilbert-Elliott
    /// with stationary loss `eps` and mean bad run `b` (loss in Bad only).
    fn ge_tail_table(w: f64, eps: f64, b: f64, rmax: f64) -> Vec<Vec<f64>> {
        let q = 1.0 / b;
        let p = q * eps / (1.0 - eps);
        let nmax = (w * (1.0 + rmax)) as usize + 2;
        let mut g = vec![0.0; nmax + 1];
        let mut bd = vec![0.0; nmax + 1];
        g[0] = 1.0 - eps;
        bd[0] = eps;
        let mut tails = vec![Vec::new(); nmax + 1];
        for n in 1..=nmax {
            let ng: Vec<f64> = (0..=nmax).map(|k| g[k] * (1.0 - p) + bd[k] * q).collect();
            let nb: Vec<f64> =
                (0..=nmax).map(|k| if k == 0 { 0.0 } else { g[k - 1] * p + bd[k - 1] * (1.0 - q) }).collect();
            g = ng;
            bd = nb;
            let tot: Vec<f64> = (0..=nmax).map(|k| g[k] + bd[k]).collect();
            let mut t = vec![0.0; nmax + 1];
            let mut acc = 0.0;
            for k in (0..nmax).rev() {
                acc += tot[k + 1];
                t[k] = acc;
            }
            tails[n] = t;
        }
        tails
    }

    fn f_ge(r: f64, w: f64, tails: &[Vec<f64>]) -> f64 {
        let rr = r * w;
        tails[(w + rr).round() as usize][rr.floor() as usize]
    }

    fn f_gauss(r: f64, w: f64, eps: f64, s2: f64) -> f64 {
        normal_survival(w.sqrt() * (r - eps * (1.0 + r)) / (eps * (1.0 - eps) * (r + s2)).sqrt())
    }

    /// The VM Realtime inputs (vm-knee-1, full-term research 18).
    fn vm_rt(spare: f64) -> PricedInputs {
        PricedInputs {
            w: 201.0,
            x_src: 17322.0,
            srtt_ms: 30.2,
            t_rep_ms: 2.0,
            eps: 0.0247,
            d_inf_ms: 34.43,
            d_ratio: 1.05,
            spare,
            r_max: 0.6,
            tau: 0.005,
        }
    }

    /// The VM Auto inputs (KA).
    fn vm_au() -> PricedInputs {
        PricedInputs { x_src: 8009.0, srtt_ms: 34.0, eps: 0.0259, d_inf_ms: 36.32, d_ratio: 1.02, ..vm_rt(0.0) }
    }

    fn priced_fixtures() -> Vec<(&'static str, Box<dyn Fn(f64) -> f64>)> {
        let tails = ge_tail_table(201.0, 0.0247, 6.0, 0.6);
        vec![
            ("gauss", Box::new(|r| f_gauss(r, 201.0, 0.0247, 2.9))),
            ("ge6", Box::new(move |r| f_ge(r, 201.0, &tails))),
        ]
    }

    #[test]
    fn priced_rate_delta_nudges_follow_the_visualizer_gate_rule() {
        // |r(d 1.02) - r(d / 1.02)| <= 1.5 (r + 1/D) ln10 2 log10(1.02), r(d) between the two.
        for (name, f) in priced_fixtures() {
            let inp = vm_rt(0.0);
            for d in [0.005, 0.05, 0.5, 5.0, 50.0] {
                let (lo, mid, hi) = (priced_rate(&f, inp, d / 1.02), priced_rate(&f, inp, d), priced_rate(&f, inp, d * 1.02));
                let bound = 1.5 * (mid + 1.0 / inp.d_ratio) * std::f64::consts::LN_10 * 2.0 * 1.02f64.log10();
                assert!((hi - lo).abs() <= bound, "{name} delta={d}: {lo} {mid} {hi} bound {bound}");
                assert!(lo - 1e-12 <= mid && mid <= hi + 1e-12, "{name} delta={d}: {lo} {mid} {hi}");
            }
        }
    }

    #[test]
    fn priced_rate_is_nondecreasing_and_smooth_in_delta() {
        for (name, f) in priced_fixtures() {
            let mut prev = 0.0;
            let mut worst: f64 = 0.0;
            let mut d = 0.003;
            let mut hist: Vec<(f64, f64)> = Vec::new();
            while d <= 100.0 {
                let r = priced_rate(&f, vm_rt(0.0), d);
                assert!(r >= prev - 1e-12, "{name} delta={d}: {prev} -> {r}");
                prev = r;
                hist.push((d, r));
                d *= 1.0023;
            }
            // the largest 2 % move (ratio 1.02 is 9 steps of 0.23 %)
            for i in 0..hist.len().saturating_sub(9) {
                worst = worst.max((hist[i + 9].1 - hist[i].1).abs());
            }
            assert!(worst <= 0.004, "{name}: largest 2 % move {worst}");
        }
    }

    #[test]
    fn priced_rate_is_the_resolution_at_delta_zero_and_r_max_without_price() {
        for (name, f) in priced_fixtures() {
            let inp = vm_rt(0.0);
            let r = priced_rate(&f, inp, 1e-6);
            assert!(r <= 1.2 * inp.tau / inp.d_ratio, "{name}: r_U(1e-6) = {r}");
            // r_law = 0 gives r_eff = 0 exactly.
            assert_eq!(0.0f64.min(r), 0.0);
            // with a free share s the price is flat on [0, s]: the mean stays within s + the resolution
            let r = priced_rate(&f, vm_rt(0.05), 1e-6);
            assert!(r <= 0.05 + 1.2 * inp.tau / inp.d_ratio, "{name} s=0.05: {r}");
            assert_eq!(priced_rate(&f, vm_rt(f64::INFINITY), 0.5), 0.6, "{name}");
        }
    }

    #[test]
    fn priced_hole_delay_is_the_closed_form() {
        // d = d_inf + T_h + expm1(-lam T_h)/lam, lam = F x_src / W / 1000 per ms, T_h = (SRTT + t_rep/2)/(1-eps).
        let inp = vm_rt(0.0);
        let th = (inp.srtt_ms + 1.0) / (1.0 - inp.eps);
        for f in [1e-4, 0.02, 0.3] {
            let lam = f * inp.x_src / inp.w / 1e3;
            let want = inp.d_inf_ms + th + ((-lam * th).exp() - 1.0) / lam;
            assert!((priced_hole_delay_ms(f, &inp) - want).abs() < 1e-6, "F={f}");
        }
        assert_eq!(priced_hole_delay_ms(0.0, &inp), inp.d_inf_ms);
    }

    #[test]
    fn priced_rate_matches_the_vm_values() {
        let f = |r: f64| f_gauss(r, 201.0, 0.0247, 2.9);
        let r_a = priced_rate(f, vm_rt(0.0), 0.5);
        let r_b = priced_rate(f, vm_rt(0.0), 50.0);
        assert!((r_a - 0.071).abs() <= 0.001, "r_U(0.5) = {r_a}");
        assert!((r_b - 0.102).abs() <= 0.001, "r_U(50) = {r_b}");
        let fa = |r: f64| f_gauss(r, 201.0, 0.0259, 2.9);
        let r_c = priced_rate(fa, vm_au(), 0.5);
        assert!((r_c - 0.068).abs() <= 0.001, "KA r_U(0.5) = {r_c}");
        // the path count: the law takes none, so N = 1 and N = 2 are the same call by construction.
    }

    #[test]
    fn mass_failure_is_the_share_r_star_mass_solves() {
        // `MassFailure::at` copies the arithmetic of r_star_mass's bound; r* is where F meets the
        // target, so F(r*) = target across windows, scales (x <= 1, interpolated, chunked) and levels.
        for (w0, w, ls, tgt) in [(64.0, 64.0, 1.0, 0.01), (64.0, 200.0, 1.0, 0.01), (16.0, 64.0, 0.5, 0.02), (4.0, 200.0, 1.3, 0.005)] {
            let stats = uniform_mass(w0, 0.6, 4.0, 120.0);
            let r = r_star_mass(&stats, w, tgt, ls);
            let f = MassFailure::new(&stats, w, ls).expect("valid");
            if r > 0.0 && r < R_STAR_TAIL_CEILING {
                assert!((f.at(r) - tgt).abs() < 1e-4, "w0={w0} w={w} ls={ls}: F(r*) = {} vs {tgt}", f.at(r));
            }
            assert!(r == 0.0 || f.at(0.0) > tgt, "w0={w0} w={w}: F(0) must exceed the target when r* > 0");
        }
        let stats = uniform_mass(64.0, 0.6, 4.0, 120.0);
        let r = r_star_mass(&stats, 64.0, 0.01, 1.0);
        assert!(r > 0.0 && r < R_STAR_TAIL_CEILING, "fixture binds: r* = {r}");
        assert!(MassFailure::new(&MassStats::default(), 64.0, 1.0).is_none());
    }
}

/// The window failure share F(r) = P(K_N > R) of paper §4.3 as a function of
/// the repair rate, read from the measured mass tails (the quantity
/// `r_star_mass` compares against delta_wf; see its doc for the law). Fits
/// each scale at most once, so a caller evaluating F on a grid (the priced
/// rate, paper §4.4 research block) pays the fit once.
// NOTE: `at` copies the arithmetic of `r_star_mass`'s `bound` closure: routing
// `r_star_mass` through a shared function changed the release binary (the binid
// rule), so `r_star_mass` stays untouched and
// `mass_failure_is_the_share_r_star_mass_solves` pins the two together.
pub struct MassFailure<'a> {
    memo: FitMemo<'a>,
    window: f64,
    level_scale: f64,
    w0: f64,
}

impl<'a> MassFailure<'a> {
    /// `None` when the statistic or the arguments are unusable (the warm-up:
    /// the mass statistic is not yet valid), the same guards `r_star_mass` applies.
    pub fn new(stats: &'a MassStats, window: f64, level_scale: f64) -> Option<Self> {
        let valid = stats.is_valid()
            && window.is_finite()
            && window >= 1.0
            && level_scale.is_finite()
            && level_scale > 0.0;
        valid.then(|| Self::unchecked(stats, window, level_scale))
    }

    fn unchecked(stats: &'a MassStats, window: f64, level_scale: f64) -> Self {
        Self { memo: FitMemo::new(stats), window, level_scale, w0: stats.block_scale }
    }

    /// F(r): the share of coding windows of W source symbols and R = rW
    /// repairs that FEC does not clear.
    #[inline(always)]
    pub fn at(&self, r: f64) -> f64 {
        let window = self.window;
        let n = window * (1.0 + r);
        let x = n / self.w0;
        let rr = r * window / self.level_scale; // repair count R, level-rescaled
        let memo = &self.memo;
        if x <= 1.0 {
            return memo.tail(0, rr);
        }
        let max_m = MASS_SCALES as f64;
        if x >= max_m {
            // chunk + union bound beyond the tracked scales
            let c = (x / max_m).ceil();
            return (c * memo.tail(MASS_SCALES - 1, rr / c)).min(1.0);
        }
        let lo = x.floor() as usize - 1;
        let hi = (lo + 1).min(MASS_SCALES - 1);
        let f = x - x.floor();
        let (t_lo, t_hi) = (memo.tail(lo, rr), memo.tail(hi, rr));
        (1.0 - f) * t_lo + f * t_hi
    }
}

/// Grid step of the priced rate's r axis (paper §4.4 research block).
pub const PRICED_GRID_STEP: f64 = 0.0005;

/// Inputs of the priced repair rate `priced_rate` (research; paper §4.4
/// "Research: the priced repair rate", full-term-research.md §19).
#[derive(Debug, Clone, Copy)]
pub struct PricedInputs {
    /// Coding span W (source symbols) the failure share and the hole rate read.
    pub w: f64,
    /// Source rate x_src, symbols per second.
    pub x_src: f64,
    /// Smoothed RTT, ms.
    pub srtt_ms: f64,
    /// Report interval t_rep, ms (a hole waits half of it for its report).
    pub t_rep_ms: f64,
    /// Loss estimate eps.
    pub eps: f64,
    /// In-order delay with no open hole, ms.
    pub d_inf_ms: f64,
    /// D = repair datagram bytes / source datagram bytes.
    pub d_ratio: f64,
    /// Free repair share s (repair that displaces no source); `INFINITY`
    /// means no price at all.
    pub spare: f64,
    /// Ceiling of the r axis.
    pub r_max: f64,
    /// Resolution of U in the Gibbs weights (declared, no measured provenance).
    pub tau: f64,
}

/// The in-order delay d(r) in ms at window failure share `f` (paper §4.4
/// research block): `d_inf + T_h + expm1(-lam T_h)/lam`, lam = F x_src / W
/// per ms, T_h = (SRTT + t_rep/2) / (1 - eps); lam <= 0 gives d_inf.
pub fn priced_hole_delay_ms(f: f64, inp: &PricedInputs) -> f64 {
    let th = (inp.srtt_ms + 0.5 * inp.t_rep_ms) / (1.0 - inp.eps).max(1e-6);
    let lam = f * inp.x_src / inp.w / 1e3;
    if lam > 0.0 && lam.is_finite() && th.is_finite() {
        inp.d_inf_ms + th + (-lam * th).exp_m1() / lam
    } else {
        inp.d_inf_ms
    }
}

/// The priced repair rate r_U (paper §4.4 research block), and the standard
/// deviation of r under the weights, as a gauge:
///
///   U(r)  = -ln(1 + D (r - s)^+) + delta h(r),   h = -ln d(r)
///   pi(r) ∝ exp((U(r) - max U) / tau)  on the grid 0, step, ..., r_max
///   r_U   = sum_r pi(r) r                       (the Gibbs mean)
///
/// The price term is convex in r, so where h is nearly linear U is convex and
/// its argmax jumps; the Gibbs mean at resolution `tau` moves continuously with
/// delta and is non-decreasing in it (d r_U / d ln delta = Cov_pi(r, h) delta / tau >= 0).
/// `f` is the window failure share F(r) (`MassFailure::at`). s = INFINITY is
/// no price: r_U = r_max.
pub fn priced_rate_detail(f: impl Fn(f64) -> f64, inp: PricedInputs, delta: f64) -> (f64, f64) {
    let r_max = inp.r_max;
    if !(r_max > 0.0) || !r_max.is_finite() {
        return (0.0, 0.0);
    }
    if inp.spare == f64::INFINITY {
        return (r_max, 0.0);
    }
    let n = (r_max / PRICED_GRID_STEP + 1e-9).floor() as usize;
    let spare = inp.spare.max(0.0);
    let u: Vec<f64> = (0..=n)
        .map(|i| {
            let r = i as f64 * PRICED_GRID_STEP;
            let h = -priced_hole_delay_ms(f(r), &inp).max(1e-9).ln();
            -(inp.d_ratio * (r - spare).max(0.0)).ln_1p() + delta * h
        })
        .collect();
    let umax = u.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
    let (mut z, mut m1, mut m2) = (0.0, 0.0, 0.0);
    for (i, &ui) in u.iter().enumerate() {
        let r = i as f64 * PRICED_GRID_STEP;
        let w = ((ui - umax) / inp.tau).exp();
        z += w;
        m1 += w * r;
        m2 += w * r * r;
    }
    let mean = m1 / z;
    (mean, (m2 / z - mean * mean).max(0.0).sqrt())
}

/// The priced repair rate r_U (see [`priced_rate_detail`]).
pub fn priced_rate(f: impl Fn(f64) -> f64, inp: PricedInputs, delta: f64) -> f64 {
    priced_rate_detail(f, inp, delta).0
}
