//! The scheduler's gate accessors (the anchor-hygiene and placement arms, and
//! the ack/release/charge gates) and the resolve-time reads behind them.
//! Re-exported from `crate::scheduler`.

/// A placement arm's flag: [`crate::config::env_flag`], default absent. A
/// value outside the strict boolean dialect (`RWM_PLACE_WDIV_DERIVED=of`) is a startup
/// error naming the gate, so a typo can never run a control row labelled as
/// a challenger.
pub(crate) fn place_arm_flag(name: &str) -> bool {
    crate::config::env_flag(name, false)
}

/// Whether the derived diversity weight is active (`RWM_PLACE_WDIV_DERIVED`,
/// experiment arm, paper §5.7): the repair diversity weight read off the
/// channel's burst persistence instead of `w_div = 1.0`,
///
/// ```text
///     V_i  =  fate_i * ( p_BB,i - eps_i )+ * srtt_i / ref
///     p_BB  =  1 - p_bg      Gilbert-Elliott bad->bad persistence
///     eps   =  the path's marginal loss rate
/// ```
///
/// A correlated repair costs the excess probability that one burst takes both,
/// which vanishes on a memoryless channel (`p_BB = eps`). Repairs only:
/// `fate_i` is zero for source symbols. A path without a valid GE estimate
/// keeps `w_div * fate_i` and is counted by the `cold_ge` bind gauge.
pub fn place_wdiv_derived_active() -> bool {
    crate::gates::get().place_wdiv_derived
}

/// The resolve-time read behind [`place_wdiv_derived_active`] (called once, from
/// [`crate::gates::RuntimeGates::resolve`]).
pub(crate) fn resolve_place_wdiv_derived() -> bool {
    let on = place_arm_flag("RWM_PLACE_WDIV_DERIVED");
    tracing::info!(
        place_wdiv_derived = on,
        "placement diversity weight (RWM_PLACE_WDIV_DERIVED, paper §5.7): \
         fate*(p_BB - eps)+ * srtt/ref from the path's Gilbert-Elliott \
         burst persistence when ON; the shipped w_div*fate when OFF"
    );
    on
}
