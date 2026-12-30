//! The model's order-hold and one-way laws (three-knobs.md, the H half;
//! plan `docs/derivations/visualizer-three-knobs-plan.md` §5) and the domain
//! checks of H and λ. The lifetime T's laws (L1, the dequeue rule and its
//! ack timeout R, L3's within-T readout) went when T was superseded (owner
//! 2026-12-30; docs/results/viz-lambda-scope.md §5 item 3).
//!
//! Pure f64 functions, written to `raptorpath-core`'s rules: no I/O, no
//! env, no hint type, no statics, imports only `std`. These are the ONLY
//! places H meets a literal or another knob (`tests/knob_deny.rs`).
//! ∞ is a value: every law is inert at H = ∞ by IEEE arithmetic, with no
//! classification of ∞ anywhere.
//!
//! Names and argument order follow `tools/toy/toy2.py` (toy-stage3-knobs);
//! `tests/knob_vectors.txt` checks them bit for bit.

/// The law revision these functions implement (three-knobs.md section).
pub const KNOB_LAW_REVISION: &str = "17 (Revision 3)";

/// §17.1 ô (Revision 3): the one-way delay of a resend, all queueing
/// assumed on the data direction (Q18). Equals srtt/2 with no queue. The
/// give-up law's ô_p (paper §3.9 "The model"). L2 (`resend_admissible`)
/// and `protected` (with its `trigger_delay`) were deleted when the λ law
/// replaced them (viz-lambda-scope step 7).
pub fn one_way_fwd(srtt: f64, rtprop: f64) -> f64 {
    srtt - rtprop / 2.0
}

/// L6 (§2.6, stable form): a hole detected at `t_detect` is released at
/// the earlier of its hold and the floor's pass. Paper §3.8.1: the floor
/// term is F, and the rule needs no second hold on it (no H_f).
pub fn release_at(t_detect: f64, h: f64, t_floor: f64) -> f64 {
    (t_detect + h).min(t_floor)
}

/// L6's bind gauge (FORMULA-FIRST: every min reports which term binds):
/// true when the hold term of `release_at` released the hole (ties go to
/// the hold). A readout, never a branch of the model.
pub fn released_by_hold(t_detect: f64, h: f64, t_floor: f64) -> bool {
    t_detect + h <= t_floor
}

/// §3 of the derivation: H ∈ [0, ∞]; NaN is rejected. The only place H
/// meets a domain literal.
pub fn validate_hold(h: f64) -> Result<(), String> {
    if !(h >= 0.0) {
        return Err(format!("order hold H must be in [0, inf], got {h}"));
    }
    Ok(())
}

/// The delivery price λ ∈ [0, ∞] (paper §3.9; ∞ = never give up). NaN or a
/// negative λ is rejected, as the engine's `config::resolve` does. The only
/// place λ meets a domain literal.
pub fn validate_delivery_price(lambda: f64) -> Result<(), String> {
    if !(lambda >= 0.0) {
        return Err(format!("delivery price lambda must be in [0, inf], got {lambda}"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    const INF: f64 = f64::INFINITY;

    /// The ±2 % continuity check at the hold's named point.
    #[test]
    fn laws_are_continuous_at_the_named_points() {
        // release_at is linear in H: a 1 % nudge of H moves it by 1 % of H.
        let h0 = 0.02;
        let base = release_at(1.0, h0, INF);
        for k in [0.98, 0.99, 1.01, 1.02] {
            let r = release_at(1.0, h0 * k, INF);
            assert!((r - base - h0 * (k - 1.0)).abs() < 1e-12);
        }
    }

    #[test]
    fn absolute_anchors_at_the_thresholds() {
        assert_eq!(one_way_fwd(0.05, 0.05), 0.025);
        assert_eq!(one_way_fwd(0.142, 0.098), 0.142 - 0.049);
        assert_eq!(release_at(1.0, 0.02, 1.5), 1.0 + 0.02);
        assert_eq!(release_at(1.0, 0.02, 1.01), 1.01);
    }

    #[test]
    fn infinity_is_evaluated_by_ieee() {
        assert_eq!(release_at(1.0, INF, INF), INF);
        assert_eq!(release_at(1.0, INF, 2.0), 2.0);
        assert_eq!(release_at(1.0, 0.0, INF), 1.0);
        assert!(validate_hold(INF).is_ok());
        assert!(validate_hold(0.0).is_ok());
    }

    #[test]
    fn validate_hold_and_lambda_reject_the_domain_errors() {
        assert!(validate_hold(f64::NAN).is_err());
        assert!(validate_hold(-0.001).is_err());
        assert!(validate_hold(0.0).is_ok());
        for bad in [f64::NAN, -1.0, -1e-300, f64::NEG_INFINITY] {
            assert!(validate_delivery_price(bad).is_err(), "λ = {bad}");
        }
        for ok in [0.0, 1e-300, 99.0, INF] {
            assert!(validate_delivery_price(ok).is_ok(), "λ = {ok}");
        }
    }
}
