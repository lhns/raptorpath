//! The scheduler's gate accessors (the Copa wire/compete family, the
//! anchor-hygiene and placement arms, and the ack/release/charge gates) and the
//! resolve-time reads behind them. Re-exported from `crate::scheduler`.

// --- Wire-clocked Copa signal ---
//
// Under the wire signal Copa's delay term is quinn's packet-timed path RTT
// (`Connection::rtt`), which excludes the sender's own dwell in quinn's
// datagram queue; the app-layer echo RTT includes it, so Copa backed off
// against self-inflicted delay. Copa then runs its update law around the
// target rate 1/(δ·d_q), δ mapped continuously from the hint (`copa_delta`,
// paper §8.2). Active by default only when the engine feeds the substrate
// window (`RWM_QUIC_CC=passthrough` or `RWM_COPA_FEED=1`); `RWM_COPA_WIRE`
// forces it either way. Off with the environment unset (ADR-0062).

/// Pure decision function for the wire-signal gate: `qcc` = RWM_QUIC_CC, `feed`
/// = RWM_COPA_FEED as a flag, `wire` = RWM_COPA_WIRE raw value.
pub(crate) fn copa_wire_from_env(qcc: Option<&str>, feed: bool, wire: Option<&str>) -> bool {
    let feed_active = qcc
        .map(|v| v.trim().eq_ignore_ascii_case("passthrough"))
        .unwrap_or(false)
        || feed;
    match wire {
        Some(v) => {
            let v = v.trim();
            !(v.is_empty() || v == "0" || v.eq_ignore_ascii_case("false"))
        }
        None => feed_active,
    }
}

/// Whether the wire-clocked Copa queue signal (and the δ-mapped update law) is
/// active for this process.
pub fn copa_wire_active() -> bool {
    crate::gates::get().copa_wire
}

/// The resolve-time read behind [`copa_wire_active`] (called once, from
/// [`crate::gates::RuntimeGates::resolve`]).
pub(crate) fn resolve_copa_wire() -> bool {
    let qcc = std::env::var("RWM_QUIC_CC").ok();
    let wire = std::env::var("RWM_COPA_WIRE").ok();
    let on = copa_wire_from_env(
        qcc.as_deref(),
        crate::config::env_flag("RWM_COPA_FEED", false),
        wire.as_deref(),
    );
    // Liveness echo, two-sided; the value is derived from three knobs, so the
    // inputs print beside the result.
    tracing::info!(
        copa_wire = on,
        quic_cc = qcc.as_deref().unwrap_or("unset"),
        copa_wire_env = wire.as_deref().unwrap_or("unset"),
        "Copa wire-clocked signal (RWM_COPA_WIRE / RWM_QUIC_CC / RWM_COPA_FEED)"
    );
    on
}

/// Pure decision function for the competitive-mode gate: requires both the env
/// flag and the wire-clocked law (only the wire update law consumes δ).
pub(crate) fn copa_compete_from_env(compete_flag: bool, wire_active: bool) -> bool {
    compete_flag && wire_active
}

/// Whether Copa's TCP-competitive mode switching is active for this process.
pub fn copa_compete_active() -> bool {
    crate::gates::get().copa_compete
}

/// The resolve-time read behind [`copa_compete_active`] (called once, from
/// [`crate::gates::RuntimeGates::resolve`]).
pub(crate) fn resolve_copa_compete(wire_active: bool) -> bool {
    let on = copa_compete_from_env(
        crate::config::env_flag("RWM_COPA_COMPETE", false),
        wire_active,
    );
    // Two-sided liveness echo: the off arm must be provably a control.
    tracing::info!(
        copa_compete = on,
        "Copa TCP-competitive mode (RWM_COPA_COMPETE, requires the wire signal)"
    );
    on
}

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
