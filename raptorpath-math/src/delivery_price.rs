//! Closed forms of the delivery price λ (paper §3.9, ADR-0098; ADR-0076
//! phase 6): shared by the engine's give-up law (`net/giveup.rs`) and the L0
//! model. Kept in their own file, below the engine-callable code in lib.rs,
//! so adding them does not shift the line numbers of the code above.
//!
//! None of them takes the path count: N enters the give-up law only through
//! the resend path's one-way estimate, an input of the caller.

/// μ = 1/(1 + λ), the form the law computes (paper §3.9, "The law", symbol
/// table): μ ∈ [0, 1] on λ ∈ [0, ∞]; μ = 0 at λ = ∞ by IEEE arithmetic, so no
/// test on ∞ is needed.
pub fn mu_of(lambda: f64) -> f64 {
    1.0 / (1.0 + lambda)
}

/// m_λ(δ) = 1 + (1 + λ)/δ (paper §3.9, "The per-packet marginal"): a one-flow
/// resend is given up past m_λ·d̄_f. Not read by the law, which uses μ so that
/// λ = ∞ never forms ∞·0; read by gauges and by the tests that state the
/// law's anchors.
pub fn give_up_ratio(delta_price: f64, lambda: f64) -> f64 {
    1.0 + (1.0 + lambda) / delta_price
}

/// λ* = δ·B/A − 1 (paper §3.9, "The λ at which a seq would be given up"):
/// the delivery price at which a seq's verdict flips, from the seq's sums
/// A = Σ k_f/n_f and B = Σ (k_f/n_f)·(d_f(s) − d̄_f)/d̄_f over its anchored
/// terms. Undefined (NaN) at A = 0, where no term has an anchor and G(s) = 0
/// resends; the test is on the term sum A, not on a dial.
pub fn lambda_star_of(delta_price: f64, a: f64, b: f64) -> f64 {
    if a > 0.0 { delta_price * b / a - 1.0 } else { f64::NAN }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The preset δ of paper §3.9's anchors (Realtime, Auto, Bulk).
    const PRESETS: [f64; 3] = [50.0, 0.5, 0.005];

    fn close(a: f64, b: f64) -> bool {
        (a - b).abs() <= 1e-12 * b.abs().max(1.0)
    }

    /// Absolute values: μ at λ = 0, 1, 99 and ∞ (exactly 0), NaN in, NaN out.
    #[test]
    fn mu_of_absolute() {
        assert_eq!(mu_of(0.0), 1.0);
        assert_eq!(mu_of(1.0), 0.5);
        assert!(close(mu_of(99.0), 0.01));
        assert!(close(mu_of(3.0), 0.25));
        assert_eq!(mu_of(f64::INFINITY), 0.0);
        assert!(mu_of(f64::NAN).is_nan());
    }

    /// The paper's anchors: m_λ = 1 + 1/δ at λ = 0 (×1.02 Realtime, ×3 Auto,
    /// ×201 Bulk) and the Realtime band edges λ = 99 (m = 3) and 61.5
    /// (m = 2.25).
    #[test]
    fn give_up_ratio_absolute_at_the_paper_anchors() {
        for (delta, lambda, m) in [
            (50.0, 0.0, 1.02),
            (0.5, 0.0, 3.0),
            (0.005, 0.0, 201.0),
            (50.0, 99.0, 3.0),
            (50.0, 61.5, 2.25),
            (0.5, 99.0, 201.0),
            // Realtime's named point (ADR-0099): the owner's m_λ = 3.5 at δ = 50.
            (50.0, 124.0, 3.5),
        ] {
            assert!(close(give_up_ratio(delta, lambda), m), "m({delta}, {lambda})");
        }
        assert_eq!(give_up_ratio(50.0, 124.0), 3.5, "exact at Realtime's named point");
        // The ends of §3.9's "Shape": λ = ∞ never gives up (m = ∞); δ → 0
        // resends (m = ∞); δ = ∞ gives m = 1.
        assert_eq!(give_up_ratio(50.0, f64::INFINITY), f64::INFINITY);
        assert_eq!(give_up_ratio(0.0, 0.0), f64::INFINITY);
        assert_eq!(give_up_ratio(f64::INFINITY, 0.0), 1.0);
    }

    /// One flow: λ* = δ·(d/d̄ − 1) − 1 = λ_edge (99 on the symmetric path,
    /// 61.5 on the soak path 0 at Realtime). Two flows: the sums by hand.
    #[test]
    fn lambda_star_of_absolute_at_one_and_two_terms() {
        // One flow, k = 1, n = 40: A = 1/40, B = (x − 1)/40.
        for (x, want) in [(3.0, 99.0), (2.25, 61.5), (1.5, 24.0), (1.0, -1.0)] {
            assert!(close(lambda_star_of(50.0, 1.0 / 40.0, (x - 1.0) / 40.0), want), "x = {x}");
        }
        // Two flows: (k, n, d/d̄) = (2, 50, 3) and (1, 10, 1.3):
        // A = 0.04 + 0.1 = 0.14, B = 0.04·2 + 0.1·0.3 = 0.11; λ* = 50·11/14 − 1.
        assert!(close(lambda_star_of(50.0, 0.14, 0.11), 38.285_714_285_714_285));
        assert!(close(lambda_star_of(0.5, 0.14, 0.11), -0.607_142_857_142_857_1));
        // B ≤ 0 (no later than the anchor): λ* ≤ −1, never given up on [0, ∞].
        assert_eq!(lambda_star_of(50.0, 0.14, 0.0), -1.0);
        assert!(lambda_star_of(50.0, 0.14, -0.01) < -1.0);
    }

    /// A = 0 is undefined whatever B is, so a caller's empty sum resends; a
    /// NaN sum stays NaN.
    #[test]
    fn lambda_star_of_undefined_at_zero_anchor_sum() {
        for b in [0.0, 1.0, -1.0, f64::INFINITY] {
            assert!(lambda_star_of(50.0, 0.0, b).is_nan(), "A = 0, B = {b}");
        }
        assert!(lambda_star_of(50.0, f64::NAN, 1.0).is_nan());
        assert!(lambda_star_of(50.0, 1.0, f64::NAN).is_nan());
    }

    /// CLAUDE.md core rule, δ: through every preset with ±2 % nudges. Both
    /// forms are exact in δ, so the nudge's effect is stated, not bounded:
    /// m − 1 ∝ 1/δ and λ* + 1 ∝ δ. Monotone: m falls with δ, λ* rises.
    #[test]
    fn continuous_through_presets_in_delta() {
        for &delta in &PRESETS {
            for lambda in [0.0, 1.0, 61.5, 99.0, 124.0, 1e4] {
                let m0 = give_up_ratio(delta, lambda) - 1.0;
                for f in [0.98, 1.02] {
                    assert!(close((give_up_ratio(delta * f, lambda) - 1.0) * f, m0), "m: δ = {delta} λ = {lambda} f = {f}");
                }
                assert!(give_up_ratio(delta * 1.02, lambda) < give_up_ratio(delta, lambda));
                assert!(give_up_ratio(delta, lambda) < give_up_ratio(delta * 0.98, lambda));
            }
            let (a, b) = (0.14, 0.11);
            let l0 = lambda_star_of(delta, a, b) + 1.0;
            for f in [0.98, 1.02] {
                assert!(close(lambda_star_of(delta * f, a, b) + 1.0, f * l0), "λ*: δ = {delta} f = {f}");
            }
            assert!(lambda_star_of(delta * 0.98, a, b) < lambda_star_of(delta, a, b));
            assert!(lambda_star_of(delta, a, b) < lambda_star_of(delta * 1.02, a, b));
        }
    }

    /// λ: a ±2 % nudge of a finite λ moves μ by at most 2 %, and m by 2 % of
    /// its (1 + λ) part's λ share; m rises with λ. At λ = ∞ a multiplicative
    /// nudge is vacuous, so it is one-sided: μ(λ) → 0 = μ(∞) from above, and
    /// m(δ, λ) → ∞ = m(δ, ∞), monotone, with no step at ∞.
    #[test]
    fn continuous_in_lambda_and_one_sided_at_infinity() {
        for lambda in [0.0, 1.0, 61.5, 99.0, 124.0, 1e4] {
            let mu = mu_of(lambda);
            for f in [0.98, 1.02] {
                let r = mu_of(lambda * f) / mu;
                assert!((1.0 / 1.02..=1.0 / 0.98).contains(&r), "μ: λ = {lambda} f = {f}: {r}");
            }
            assert!(mu_of(lambda * 1.02) <= mu && mu <= mu_of(lambda * 0.98));
            for &delta in &PRESETS {
                let m = give_up_ratio(delta, lambda);
                assert!(close(give_up_ratio(delta, lambda * 1.02) - m, 0.02 * lambda / delta));
                assert!(give_up_ratio(delta, lambda * 0.98) <= m && m <= give_up_ratio(delta, lambda * 1.02));
            }
        }
        // One-sided at ∞: μ(λ) ≤ 1/λ for λ > 0, falling to μ(∞) = 0.
        let mut prev = mu_of(1e4);
        for lambda in [1e6, 1e9, 1e15, 1e300] {
            let mu = mu_of(lambda);
            assert!(mu > 0.0 && mu < prev && mu <= 1.0 / lambda, "λ = {lambda}");
            prev = mu;
        }
        assert_eq!(mu_of(f64::INFINITY), 0.0);
        for &delta in &PRESETS {
            assert!(give_up_ratio(delta, 1e300) > give_up_ratio(delta, 1e15));
            assert_eq!(give_up_ratio(delta, f64::INFINITY), f64::INFINITY);
        }
    }
}
