//! Bayesian Online Changepoint Detection (BOCD).
//!
//! Implements Adams & MacKay (2007) with Beta-Binomial sufficient statistics.
//! Maintains a run-length distribution P(r_t | data) truncated at MAX_RUN_LENGTH.
//!
//! Key properties:
//! - Steady state: tight posterior → small margin → low overhead
//! - Changepoint: wide posterior → large margin → conservative protection
//! - Prediction: integrates over run-length uncertainty automatically
//!
//! Cost: O(MAX_RUN_LENGTH) per update — negligible.

/// Maximum run length tracked (truncation point for the distribution).
const MAX_RUN_LENGTH: usize = 200;

/// Sufficient statistics for a Beta-Binomial segment.
#[derive(Debug, Clone)]
struct BetaBinomialStats {
    /// Prior + observed successes (received symbols)
    alpha: f64,
    /// Prior + observed failures (lost symbols)
    beta: f64,
}

impl BetaBinomialStats {
    fn new(alpha: f64, beta: f64) -> Self {
        Self { alpha, beta }
    }

    /// Predictive probability of observing `lost` losses in `total` trials
    /// under this Beta-Binomial model (integrated over the Beta posterior).
    ///
    /// For a single Bernoulli trial: P(loss) = beta / (alpha + beta)
    fn predictive_loss_prob(&self) -> f64 {
        self.beta / (self.alpha + self.beta)
    }

    /// Update stats with new observation.
    fn update(&mut self, received: u32, lost: u32) {
        self.alpha += received as f64;
        self.beta += lost as f64;
    }

    /// Loss rate quantile using normal approximation to the Beta posterior,
    /// at the standard-normal quantile `z` of the confidence level.
    fn loss_quantile(&self, z: f64) -> f64 {
        let a = self.beta; // losses = "successes" in this Beta
        let b = self.alpha; // receives = "failures" in this Beta
        let total = a + b;
        if total < 2.0 {
            return 0.5; // uninformative
        }
        let mean = a / total;
        let var = (a * b) / (total * total * (total + 1.0));
        let std = var.sqrt();
        (mean + z * std).clamp(0.0, 1.0)
    }
}

/// Bayesian Online Changepoint Detector.
///
/// Tracks a distribution over run lengths (how long since the last changepoint).
/// Each run length has associated Beta-Binomial sufficient statistics.
/// On each update, the distribution is updated via message passing:
///
/// 1. Growth: each run length grows by 1 (accumulating evidence)
/// 2. Changepoint: probability mass flows to run length 0 (fresh start)
/// 3. Normalization: the distribution is renormalized
#[derive(Debug)]
pub struct BayesianChangepoint {
    /// Run-length probabilities: run_probs[r] = P(run_length = r | data)
    run_probs: Vec<f64>,
    /// Sufficient statistics for each run length
    stats: Vec<BetaBinomialStats>,
    /// Hazard rate: P(changepoint) per time step. Higher = more sensitive.
    /// 1/200 means expected segment length of 200 batches.
    hazard: f64,
    /// Prior parameters for new segments
    prior_alpha: f64,
    prior_beta: f64,
    /// Total updates processed
    updates: u64,
    /// The last `predictive_quantile` as `(updates, confidence bits, value)`.
    /// The posterior changes only in `update`, so a repeat query at the same
    /// update count and confidence is the same number: callers on the ack path
    /// ask once per ack, the posterior moves at the estimator's 10 ms cadence.
    memo: std::cell::Cell<Option<(u64, u64, f64)>>,
    /// How many times the quantile was computed rather than served from `memo`.
    evals: std::cell::Cell<u64>,
}

impl BayesianChangepoint {
    /// Create a new BOCD detector.
    ///
    /// - `hazard`: probability of a changepoint at each step (1/expected_segment_length)
    /// - `prior_alpha`, `prior_beta`: Beta prior for new segments (weak: 1.0, 1.0)
    pub fn new(hazard: f64, prior_alpha: f64, prior_beta: f64) -> Self {
        let mut run_probs = vec![0.0; MAX_RUN_LENGTH + 1];
        run_probs[0] = 1.0; // start with run length 0

        let mut stats = Vec::with_capacity(MAX_RUN_LENGTH + 1);
        for _ in 0..=MAX_RUN_LENGTH {
            stats.push(BetaBinomialStats::new(prior_alpha, prior_beta));
        }

        Self {
            run_probs,
            stats,
            hazard,
            prior_alpha,
            prior_beta,
            updates: 0,
            memo: std::cell::Cell::new(None),
            evals: std::cell::Cell::new(0),
        }
    }

    /// Create with default parameters suitable for FEC rate control.
    pub fn default_fec() -> Self {
        // hazard = 1/100: expect regime changes every ~100 batches (200s at 2s intervals)
        // Weak prior: Beta(1,1) = uniform
        Self::new(0.01, 1.0, 1.0)
    }

    /// Update with a new batch observation.
    ///
    /// `received`: number of symbols received in this batch
    /// `lost`: number of symbols lost in this batch
    pub fn update(&mut self, received: u32, lost: u32) {
        self.updates += 1;
        let total = received + lost;
        if total == 0 {
            return;
        }

        // Step 1: Compute predictive probabilities for each run length
        let mut predictive = vec![0.0f64; MAX_RUN_LENGTH + 1];
        for r in 0..=MAX_RUN_LENGTH {
            if self.run_probs[r] < 1e-300 {
                continue;
            }
            // Predictive probability of this observation under run length r's model
            // Using Beta-Binomial predictive: for batch of `total` with `lost` losses,
            // approximate as product of independent Bernoulli trials
            let p_loss = self.stats[r].predictive_loss_prob();
            // Log-likelihood for binomial observation (avoid underflow)
            let ll = if lost == 0 {
                total as f64 * (1.0 - p_loss).max(1e-300).ln()
            } else if received == 0 {
                total as f64 * p_loss.max(1e-300).ln()
            } else {
                lost as f64 * p_loss.max(1e-300).ln()
                    + received as f64 * (1.0 - p_loss).max(1e-300).ln()
            };
            predictive[r] = ll.exp();
        }

        // Step 2: Compute growth probabilities (run length increases by 1)
        let mut new_probs = vec![0.0f64; MAX_RUN_LENGTH + 1];
        let mut changepoint_mass = 0.0;

        for r in 0..MAX_RUN_LENGTH {
            let joint = self.run_probs[r] * predictive[r];
            // Growth: this run continues
            new_probs[r + 1] += joint * (1.0 - self.hazard);
            // Changepoint: mass flows to r=0
            changepoint_mass += joint * self.hazard;
        }
        // Run length at MAX: stays at MAX (absorbing state)
        let joint_max = self.run_probs[MAX_RUN_LENGTH] * predictive[MAX_RUN_LENGTH];
        new_probs[MAX_RUN_LENGTH] += joint_max * (1.0 - self.hazard);
        changepoint_mass += joint_max * self.hazard;

        // Step 3: Changepoint creates fresh run length 0
        new_probs[0] = changepoint_mass;

        // Step 4: Normalize
        let total_mass: f64 = new_probs.iter().sum();
        if total_mass > 1e-300 {
            for p in &mut new_probs {
                *p /= total_mass;
            }
        } else {
            // Numerical underflow — reset to uniform
            new_probs[0] = 1.0;
        }

        // Step 5: Update sufficient statistics
        // Shift stats: stats[r+1] inherits from stats[r] (then update)
        // Work backwards to avoid overwriting
        for r in (1..=MAX_RUN_LENGTH).rev() {
            if r > 0 {
                self.stats[r] = self.stats[r - 1].clone();
            }
            self.stats[r].update(received, lost);
        }
        // Fresh stats for run length 0 (new segment)
        self.stats[0] = BetaBinomialStats::new(
            self.prior_alpha + received as f64,
            self.prior_beta + lost as f64,
        );

        self.run_probs = new_probs;
    }

    /// Compute the predictive quantile of the loss rate.
    ///
    /// Integrates over the run-length distribution to produce a single
    /// loss rate estimate at the given confidence level.
    ///
    /// `confidence`: e.g., 0.95 for 95th percentile upper bound
    pub fn predictive_quantile(&self, confidence: f64) -> f64 {
        if self.updates == 0 {
            return 0.5; // no data yet — uninformative
        }
        if let Some((u, c, v)) = self.memo.get() {
            if u == self.updates && c == confidence.to_bits() {
                return v;
            }
        }
        self.evals.set(self.evals.get() + 1);
        let z = normal_quantile(confidence);

        // Mixture of Beta posteriors weighted by run-length probabilities
        // For each run length, compute the quantile, then take weighted average
        //
        // More precisely: we want the quantile of the mixture distribution.
        // The weighted-average-of-quantiles is an approximation, but for
        // the FEC use case it's sufficiently accurate (and O(MAX_RUN_LENGTH)).
        let mut weighted_quantile = 0.0;
        let mut total_weight = 0.0;

        for r in 0..=MAX_RUN_LENGTH {
            let w = self.run_probs[r];
            if w < 1e-300 {
                continue;
            }
            let q = self.stats[r].loss_quantile(z);
            weighted_quantile += w * q;
            total_weight += w;
        }

        let v = if total_weight > 1e-300 {
            weighted_quantile / total_weight
        } else {
            0.5
        };
        self.memo.set(Some((self.updates, confidence.to_bits(), v)));
        v
    }

    /// Quantile computations performed (memo misses). Test gauge.
    pub fn quantile_evals(&self) -> u64 {
        self.evals.get()
    }

    /// Point estimate: expected loss rate (mixture mean).
    pub fn predictive_mean(&self) -> f64 {
        let mut weighted_mean = 0.0;
        let mut total_weight = 0.0;

        for r in 0..=MAX_RUN_LENGTH {
            let w = self.run_probs[r];
            if w < 1e-300 {
                continue;
            }
            let mean = self.stats[r].predictive_loss_prob();
            weighted_mean += w * mean;
            total_weight += w;
        }

        if total_weight > 1e-300 {
            weighted_mean / total_weight
        } else {
            0.0
        }
    }

    /// Changepoint probability: how much mass is at short run lengths.
    /// High value = recent regime change detected.
    pub fn changepoint_probability(&self) -> f64 {
        // Sum mass at run lengths 0..5 (recent changepoint)
        self.run_probs[..5.min(self.run_probs.len())]
            .iter()
            .sum()
    }

    /// Number of updates processed.
    pub fn updates(&self) -> u64 {
        self.updates
    }
}

// Use the shared normal_quantile from lib.rs
fn normal_quantile(p: f64) -> f64 {
    crate::normal_quantile(p)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The memo and the hoisted z change nothing: the value is the
    /// per-run-length recomputation, bit for bit, over varied posteriors.
    #[test]
    fn quantile_memo_and_hoisted_z_are_bit_identical() {
        let mut bocd = BayesianChangepoint::default_fec();
        let mut x: u64 = 0x9E3779B97F4A7C15;
        for i in 0..120 {
            x = x.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            let lost = ((x >> 33) % 30) as u32;
            bocd.update(100 - lost.min(99), lost);
            for conf in [0.5, 0.9, 0.95, 0.999] {
                let mut wq = 0.0;
                let mut tw = 0.0;
                for r in 0..=MAX_RUN_LENGTH {
                    let w = bocd.run_probs[r];
                    if w < 1e-300 {
                        continue;
                    }
                    // the pre-memo form: the normal quantile inside every term
                    let s = &bocd.stats[r];
                    let (a, b) = (s.beta, s.alpha);
                    let total = a + b;
                    let q = if total < 2.0 {
                        0.5
                    } else {
                        let var = (a * b) / (total * total * (total + 1.0));
                        (a / total + normal_quantile(conf) * var.sqrt()).clamp(0.0, 1.0)
                    };
                    wq += w * q;
                    tw += w;
                }
                let old = if tw > 1e-300 { wq / tw } else { 0.5 };
                assert_eq!(bocd.predictive_quantile(conf).to_bits(), old.to_bits(), "i={i} conf={conf}");
                assert_eq!(bocd.predictive_quantile(conf).to_bits(), old.to_bits(), "memo hit, i={i} conf={conf}");
            }
        }
    }

    /// N queries between two updates evaluate once.
    #[test]
    fn quantile_is_evaluated_once_per_update() {
        let mut bocd = BayesianChangepoint::default_fec();
        bocd.update(90, 10);
        let base = bocd.quantile_evals();
        for _ in 0..50 {
            bocd.predictive_quantile(0.95);
        }
        assert_eq!(bocd.quantile_evals() - base, 1);
        bocd.update(90, 10);
        for _ in 0..50 {
            bocd.predictive_quantile(0.95);
        }
        assert_eq!(bocd.quantile_evals() - base, 2);
        bocd.predictive_quantile(0.9);
        assert_eq!(bocd.quantile_evals() - base, 3, "another confidence is another value");
    }

    /// ns per `predictive_quantile` query with the posterior unchanged between
    /// queries (the ack path: one query per ack, one update per 10 ms).
    ///   cargo test --release -p raptorpath-math predictive_quantile_ns -- --ignored --nocapture
    #[test]
    #[ignore = "host micro-measurement: run explicitly, release build"]
    fn predictive_quantile_ns() {
        let mut bocd = BayesianChangepoint::default_fec();
        for i in 0..300u32 {
            bocd.update(95, i % 7);
        }
        const N: u32 = 200_000;
        let t = std::time::Instant::now();
        let mut s = 0.0;
        for _ in 0..N {
            s += std::hint::black_box(&bocd).predictive_quantile(0.95);
        }
        println!("PREDICTIVE_QUANTILE_NS {:.0} ({s})", t.elapsed().as_nanos() as f64 / N as f64);
    }

    #[test]
    fn test_bocd_steady_state() {
        let mut bocd = BayesianChangepoint::default_fec();

        // Feed steady 10% loss for 100 batches
        for _ in 0..100 {
            bocd.update(90, 10);
        }

        let mean = bocd.predictive_mean();
        assert!(
            (mean - 0.1).abs() < 0.02,
            "Expected ~10% loss mean, got {mean}"
        );

        let upper = bocd.predictive_quantile(0.95);
        assert!(
            upper > mean,
            "95th percentile ({upper}) should exceed mean ({mean})"
        );
        assert!(
            upper < 0.2,
            "95th percentile should be reasonable: {upper}"
        );
    }

    #[test]
    fn test_bocd_changepoint_detection() {
        let mut bocd = BayesianChangepoint::default_fec();

        // Phase 1: steady 1% loss
        for _ in 0..50 {
            bocd.update(99, 1);
        }
        let mean_before = bocd.predictive_mean();

        // Phase 2: jump to 10% loss
        for _ in 0..15 {
            bocd.update(90, 10);
        }
        let mean_after = bocd.predictive_mean();

        assert!(
            mean_after > mean_before * 2.0,
            "Mean should increase significantly after changepoint: {mean_before} → {mean_after}"
        );
    }

    #[test]
    fn test_bocd_zero_loss() {
        let mut bocd = BayesianChangepoint::default_fec();

        for _ in 0..100 {
            bocd.update(100, 0);
        }

        let mean = bocd.predictive_mean();
        assert!(mean < 0.02, "Zero-loss mean should be near zero: {mean}");

        let upper = bocd.predictive_quantile(0.95);
        assert!(
            upper < 0.05,
            "Zero-loss upper bound should be small: {upper}"
        );
    }

    #[test]
    fn test_bocd_high_loss() {
        let mut bocd = BayesianChangepoint::default_fec();

        for _ in 0..50 {
            bocd.update(70, 30);
        }

        let mean = bocd.predictive_mean();
        assert!(
            (mean - 0.3).abs() < 0.05,
            "Expected ~30% loss mean, got {mean}"
        );
    }

    #[test]
    fn test_bocd_adaptation_speed() {
        let mut bocd = BayesianChangepoint::default_fec();

        // Steady state
        for _ in 0..50 {
            bocd.update(99, 1);
        }

        // Changepoint: jump to 10%
        for i in 0..20 {
            bocd.update(90, 10);
            if i >= 10 {
                let mean = bocd.predictive_mean();
                // After 10 samples of 10% loss, BOCD should have adapted
                assert!(
                    mean > 0.03,
                    "BOCD should adapt within 10 samples: mean={mean} at step {i}"
                );
            }
        }
    }

    #[test]
    fn test_normal_quantile() {
        let z50 = normal_quantile(0.5);
        assert!(z50.abs() < 1e-10, "z(0.5) should be 0, got {z50}");

        let z95 = normal_quantile(0.95);
        assert!(
            (z95 - 1.645).abs() < 0.01,
            "z(0.95) should be ~1.645, got {z95}"
        );
    }

    /// Paper §11.3, "BOCD quantile" row (divergence): `predictive_quantile` is the
    /// run-length-weighted AVERAGE of the per-run-length quantiles, not the
    /// quantile of the run-length MIXTURE the paper's §3 text names. This pins
    /// (a) the exact identity Σwᵢqᵢ/Σwᵢ, and (b) the gap to the true mixture
    /// quantile on a two-regime posterior, so a switch to the mixture quantile
    /// (or any drift in the approximation) fails here.
    #[test]
    fn bocd_quantile_is_the_weighted_average_of_quantiles_not_the_mixture_quantile() {
        let mut bocd = BayesianChangepoint::default_fec();
        for _ in 0..50 {
            bocd.update(99, 1); // 1 % regime
        }
        for _ in 0..4 {
            bocd.update(90, 10); // fresh 10 % regime: posterior is bimodal in run length
        }
        let conf = 0.95;

        // (a) exact identity, recomputed from the public formula's inputs.
        let mut num = 0.0;
        let mut den = 0.0;
        // (b) components of the normal-approximated mixture.
        let mut comps: Vec<(f64, f64, f64)> = Vec::new(); // (w, mean, std)
        for r in 0..=MAX_RUN_LENGTH {
            let w = bocd.run_probs[r];
            if w < 1e-300 {
                continue;
            }
            let st = &bocd.stats[r];
            num += w * st.loss_quantile(normal_quantile(conf));
            den += w;
            let (a, b) = (st.beta, st.alpha);
            let tot = a + b;
            comps.push((w, a / tot, ((a * b) / (tot * tot * (tot + 1.0))).sqrt()));
        }
        let avg = num / den;
        assert_eq!(
            bocd.predictive_quantile(conf),
            avg,
            "predictive_quantile must be exactly the run-length-weighted average of quantiles              (paper §3 names the mixture quantile; this pins the divergence, §11.3, BOCD quantile row)"
        );

        // Φ via Abramowitz-Stegun 7.1.26 erf (|err| < 1.5e-7).
        let phi = |x: f64| {
            let t = 1.0 / (1.0 + 0.3275911 * (x.abs() / std::f64::consts::SQRT_2));
            let y = 1.0
                - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t
                    + 0.254829592)
                    * t
                    * (-(x * x) / 2.0).exp();
            if x >= 0.0 { 0.5 * (1.0 + y) } else { 0.5 * (1.0 - y) }
        };
        let cdf = |q: f64| comps.iter().map(|&(w, m, s)| w * phi((q - m) / s)).sum::<f64>() / den;
        let (mut lo, mut hi) = (0.0f64, 1.0f64);
        for _ in 0..60 {
            let mid = 0.5 * (lo + hi);
            if cdf(mid) < conf { lo = mid } else { hi = mid }
        }
        let mixture = 0.5 * (lo + hi);
        let gap = (avg - mixture).abs();
        // Measured: avg 0.10749, mixture 0.11132, gap 0.00383.
        let (gap_lo, gap_hi) = (0.003, 0.0045);
        assert!(
            gap > gap_lo && gap < gap_hi,
            "weighted-average vs mixture quantile gap {gap} (avg {avg}, mixture {mixture}) must stay              in ({gap_lo}, {gap_hi}); outside means the approximation changed"
        );
    }
}
