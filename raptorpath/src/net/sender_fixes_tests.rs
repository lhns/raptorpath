//! Tests for the sender-side review fixes: the two default-off decision
//! switches (`RWM_FATE_SPAN`, `RWM_TAPER_CADENCE`) and the identity items.

use super::emit_burst::taper_recompute_for;
use super::repair_fate_set_into;
use super::seq_ring::SeqRing;
use super::sender_policy::SenderPolicy;
use crate::control::fec_rate::ProtocolHint;
use crate::gates::RuntimeGates;

fn policy(hint: ProtocolHint, taper_cadence: bool) -> SenderPolicy {
    let mut g = RuntimeGates::resolve();
    // Routing, not the ambient environment.
    g.emit_batch = true;
    g.emit_burst = 64;
    g.taper_cadence = taper_cadence;
    SenderPolicy::resolve(&g, 1200, hint, true, false, false, false)
}

/// 2.5: the taper-cache refresh keyed on count and age alone, at the packed
/// (Realtime) shape where `emit_batch_on` is false. Absolute: with the cache
/// warm and inside the bound and the age, no recompute; at the bound or past
/// the age, one.
#[test]
fn taper_cadence_refreshes_on_count_and_age_at_every_shape() {
    for hint in [ProtocolHint::Realtime, ProtocolHint::Auto, ProtocolHint::Bulk] {
        let on = policy(hint, true);
        assert!(!taper_recompute_for(&on, false, 0, 0, 50_000), "{hint:?}: a cold cache misses");
        assert!(!taper_recompute_for(&on, true, 1, 100, 50_000), "{hint:?}: warm, inside bound and age");
        assert!(!taper_recompute_for(&on, true, 63, 49_999, 50_000), "{hint:?}: last symbol of the bound");
        assert!(taper_recompute_for(&on, true, 64, 100, 50_000), "{hint:?}: the bound refreshes");
        assert!(taper_recompute_for(&on, true, 1, 50_001, 50_000), "{hint:?}: the age refreshes");
    }
}

/// The default is unchanged: a sender with `emit_batch_on` false (Realtime
/// packing) recomputes per symbol.
#[test]
fn taper_cadence_off_keeps_the_per_symbol_refresh_where_batching_is_off() {
    let rt = policy(ProtocolHint::Realtime, false);
    assert!(!rt.emit_batch_on, "Realtime packing has batching off");
    assert!(taper_recompute_for(&rt, true, 1, 100, 50_000));
    let on = policy(ProtocolHint::Realtime, true);
    assert!(!on.emit_batch_on, "the switch does not touch the batching bit");
}

fn ring(paths: &[(u64, u32)]) -> SeqRing<u32> {
    let mut r = SeqRing::new();
    for &(s, p) in paths {
        r.insert(s, p);
    }
    r
}

/// 1.1: a same-path burst at the trailing span. Window seqs 0..=9: 0..=4 on
/// path 1, 5..=9 on path 0; the repair is generated over [5, 10), all path 0.
/// Fate set under `RWM_FATE_SPAN` is the generated range (fate_0 = 1); off it
/// is the whole window (fate_0 = 0.5).
#[test]
fn fate_span_reads_the_generated_range_not_the_window() {
    let m = ring(&(0..10u64).map(|s| (s, if s < 5 { 1 } else { 0 })).collect::<Vec<_>>());
    let mut out = Vec::new();
    let frac0 = |v: &[u32]| v.iter().filter(|&&p| p == 0).count() as f64 / v.len() as f64;

    repair_fate_set_into(true, (0, 9), (5, 10), &m, &mut out);
    assert_eq!(out, vec![0; 5]);
    assert_eq!(frac0(&out), 1.0);

    repair_fate_set_into(false, (0, 9), (5, 10), &m, &mut out);
    assert_eq!(out.len(), 10);
    assert_eq!(frac0(&out), 0.5);
}

/// A repair generated over the leading window covers the window: the two
/// readings agree (no step where the span law is not in force).
#[test]
fn fate_span_equals_the_window_when_the_repair_covers_the_window() {
    let m = ring(&(3..9u64).map(|s| (s, (s % 2) as u32)).collect::<Vec<_>>());
    let (mut a, mut b) = (Vec::new(), Vec::new());
    repair_fate_set_into(true, (3, 8), (3, 9), &m, &mut a);
    repair_fate_set_into(false, (3, 8), (3, 9), &m, &mut b);
    assert_eq!(a, b);
}
