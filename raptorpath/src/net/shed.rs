//! The δ deadline D(δ) of the span law (paper §5.3).
//!
//! The ρ < 1 shedding that once read it (δ-honest overload shedding, the
//! receiver's δ-derived hold) was deleted with the ρ seat (ADR-0098 decision
//! 8 (b)); `store_cap::contract_stall_s` is the surviving reader.

/// The δ deadline D in µs: min(b(hint)·RTprop, 2·RTprop) — the span law's
/// own D (paper §5.3), measured from the symbol's original send.
pub fn shed_deadline_us(b_hint: f64, rtprop_us: u64) -> u64 {
    ((b_hint.min(2.0) * rtprop_us as f64) as u64).min(2 * rtprop_us)
}
