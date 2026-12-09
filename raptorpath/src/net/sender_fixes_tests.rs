//! Tests for the sender-side review fixes: the two default-off decision
//! switches (`RWM_FATE_SPAN`, `RWM_TAPER_CADENCE`) and the identity items.

use super::emit_burst::taper_recompute_for;
use super::repair_fate_set_into;
use super::seq_ring::SeqRing;
use super::sender_policy::SenderPolicy;
use crate::control::fec_rate::ProtocolHint;
use crate::gates::RuntimeGates;

fn policy(hint: ProtocolHint, reliable: bool) -> SenderPolicy {
    let mut g = RuntimeGates::resolve();
    // Routing, not the ambient environment.
    g.emit_batch = true;
    g.emit_burst = 64;
    SenderPolicy::resolve(&g, 1200, hint, reliable, false, false, false)
}

/// 2.5: the taper-cache refresh keyed on count and age alone, at every shape
/// (batching on at rho = 1, off at rho < 1: `emit_batch_on` no longer follows the hint). Absolute: with the cache
/// warm and inside the bound and the age, no recompute; at the bound or past
/// the age, one.
#[test]
fn taper_cadence_refreshes_on_count_and_age_at_every_shape() {
    for (hint, reliable) in [(ProtocolHint::Realtime, true), (ProtocolHint::Realtime, false), (ProtocolHint::Auto, true), (ProtocolHint::Auto, false), (ProtocolHint::Bulk, true)] {
        let on = policy(hint, reliable);
        assert!(taper_recompute_for(&on, false, 0, 0, 50_000), "{hint:?}: a cold cache misses");
        let b = on.emit_burst; // the bound follows the dial: 64 at Auto, 1 at Realtime
        assert!(!taper_recompute_for(&on, true, b - 1, 100, 50_000), "{hint:?}: warm, inside bound and age");
        assert!(!taper_recompute_for(&on, true, b - 1, 49_999, 50_000), "{hint:?}: last symbol of the bound");
        assert!(taper_recompute_for(&on, true, b, 100, 50_000), "{hint:?}: the bound refreshes");
        assert!(taper_recompute_for(&on, true, b - 1, 50_001, 50_000), "{hint:?}: the age refreshes");
    }
}

/// The defect: a sender with `emit_batch_on` false (rho < 1) recomputed the taper per symbol while the same
/// sender at rho = 1 refreshed on count and age: a refresh cadence that stepped at rho = 1. Red on the old rule
/// (a warm cache inside the bound recomputed). The `RWM_EMIT_BATCH=0` gate still means per symbol.
#[test]
fn the_taper_refresh_does_not_step_at_rho_below_one() {
    let lo = policy(ProtocolHint::Auto, false);
    assert!(!lo.emit_batch_on, "rho < 1 has the emission batching off");
    assert!(lo.emit_burst > 1, "Auto's turn quantum is above 1");
    assert!(!taper_recompute_for(&lo, true, 1, 100, 50_000), "rho < 1: a warm cache inside the bound is a hit");
    let hi = policy(ProtocolHint::Auto, true);
    assert_eq!(taper_recompute_for(&lo, true, 1, 100, 50_000), taper_recompute_for(&hi, true, 1, 100, 50_000), "no step across rho = 1");
    let mut g = RuntimeGates::resolve();
    g.emit_batch = false;
    g.emit_burst = 64;
    let gate_off = SenderPolicy::resolve(&g, 1200, ProtocolHint::Auto, true, false, false, false);
    assert!(taper_recompute_for(&gate_off, true, 1, 100, 50_000), "RWM_EMIT_BATCH=0: per symbol, as before");
}

/// Poll a `Sleep` once, as one `select!` pass does.
async fn poll_once(mut s: std::pin::Pin<&mut tokio::time::Sleep>) {
    use std::future::Future;
    std::future::poll_fn(|cx| {
        let _ = s.as_mut().poll(cx);
        std::task::Poll::Ready(())
    })
    .await
}

/// The packer's flush timer cost per turn, fresh `sleep` per turn (before)
/// against the one persistent `Sleep` re-armed on a push (after), polled once
/// each as the `select!` does.
///   cargo test --release -p raptorpath --lib --features sim,test-seams timer_per_turn_ns -- --ignored --nocapture
#[test]
#[ignore = "host micro-measurement: run explicitly, release build"]
fn timer_per_turn_ns() {
    use std::time::Duration;
    let rt = tokio::runtime::Builder::new_current_thread().enable_time().build().unwrap();
    rt.block_on(async {
        const N: u32 = 300_000;
        let t = std::time::Instant::now();
        for _ in 0..N {
            let s = tokio::time::sleep(Duration::from_millis(1));
            tokio::pin!(s);
            poll_once(s.as_mut()).await;
        }
        let fresh = t.elapsed().as_nanos() as f64 / N as f64;
        let s = tokio::time::sleep(Duration::from_secs(86_400));
        tokio::pin!(s);
        let t = std::time::Instant::now();
        for _ in 0..N {
            // a turn without a push: no timer operation at all
            std::hint::black_box(&s);
        }
        let idle = t.elapsed().as_nanos() as f64 / N as f64;
        let t = std::time::Instant::now();
        for _ in 0..N {
            // a turn with a push: re-arm and poll
            s.as_mut().reset(tokio::time::Instant::now() + Duration::from_millis(1));
            poll_once(s.as_mut()).await;
        }
        let rearm = t.elapsed().as_nanos() as f64 / N as f64;
        println!("TIMER_NS fresh_per_turn={fresh:.0} persistent_no_push={idle:.0} persistent_rearm={rearm:.0}");
    });
}

/// The packer emits the buffer itself, zero-padded, and starts a fresh one;
/// `pushes` moves on every push.
#[test]
fn packer_emit_is_the_padded_buffer_and_pushes_count() {
    use super::framing::SymbolPacker;
    use std::time::Duration;
    let mut p = SymbolPacker::new(32, Duration::from_millis(1));
    assert_eq!(p.pushes(), 0);
    assert!(p.push(&[7u8; 10]).is_none());
    assert_eq!(p.pushes(), 1);
    assert!(p.push(&[9u8; 3]).is_none());
    assert_eq!(p.pushes(), 2);
    let sym = p.flush().expect("pending");
    assert_eq!(sym.len(), 32);
    assert_eq!(&sym[..2], &[10, 0]);
    assert_eq!(&sym[2..12], &[7u8; 10]);
    assert_eq!(&sym[12..14], &[3, 0]);
    assert_eq!(&sym[14..17], &[9u8; 3]);
    assert!(sym[17..].iter().all(|&b| b == 0), "the padding is the terminator");
    assert!(!p.is_pending());
    assert!(p.flush().is_none());
    assert!(p.push(&[1u8; 4]).is_none());
    assert_eq!(p.pushes(), 3);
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

// ── batch-2 gauges: execution witnesses (`fsp=`, `tpc=`), printed only with the switch on ──

fn fresh_state() -> super::emit_source::SenderState {
    super::emit_source::SenderState::new(crate::fec::FecBackend::default(), 1200, 384, 2, false, false, 0.0, 0, 0)
}

/// `tpc` counts the calls the fix changed: at rho < 1 (emission batching off) a warm cache inside the bound
/// is a hit now and was a recompute under the old rule; a cold cache is a recompute either way.
#[test]
fn tpc_counts_the_calls_the_switch_changed() {
    use super::emit_burst::taper_cadence_moved;
    let on = policy(ProtocolHint::Auto, false);
    assert!(!on.emit_batch_on);
    assert!(taper_cadence_moved(&on, true, 1, 100, 50_000), "warm cache: the old rule recomputed, now a hit");
    assert!(!taper_cadence_moved(&on, false, 0, 0, 50_000), "cold cache: both recompute");
    let bulk = policy(ProtocolHint::Bulk, true);
    assert!(bulk.emit_batch_on);
    assert!(!taper_cadence_moved(&bulk, true, 1, 100, 50_000), "batching already on: nothing changed");
    let mut st = fresh_state();
    st.note_taper_cadence(true);
    st.note_taper_cadence(false);
    assert_eq!((st.tpc_moved, st.tpc_calls), (1, 2));
}

/// `fsp` counts the repairs whose generated range is not the whole window.
#[test]
fn fsp_counts_the_repairs_generated_over_less_than_the_window() {
    let mut st = fresh_state();
    st.note_fate_span((3, 8), (3, 9));
    assert_eq!((st.fsp_moved, st.fsp_repairs), (0, 1), "the repair covers the window");
    st.note_fate_span((0, 9), (5, 10));
    assert_eq!((st.fsp_moved, st.fsp_repairs), (1, 2));
}

/// `tpc` always prints; `fsp` only with its switch on.
#[test]
fn switch_witness_tokens_print_with_their_gauge() {
    let mut st = fresh_state();
    st.note_fate_span((0, 9), (5, 10));
    st.note_taper_cadence(true);
    assert_eq!(st.switch_witness_token(false), " tpc=1/1");
    assert_eq!(st.switch_witness_token(true), " fsp=1/1 tpc=1/1");
}

/// The repair's covered set, read from the coding itself (paper §5.7): the support of the repair's equation is
/// the `(start, count)` its wire header carries, every coefficient non-zero. A trailing-span repair over [5, 10)
/// of a window 0..=9 (0..=4 on path 1, 5..=9 on path 0) covers path 0 only; a leading-window repair covers the
/// window. Pinned at the default policy (reliable, Auto): red while the fate set read the whole window.
#[test]
fn the_fate_set_is_the_support_of_the_repairs_equation() {
    use crate::fec::{RlcWindowEncoder, WindowEncoder, WireSymbol};
    fn support(sym: &WireSymbol) -> (u64, u64) {
        let start = u64::from_le_bytes(sym.data[0..8].try_into().unwrap());
        let count = u16::from_le_bytes(sym.data[8..10].try_into().unwrap()) as u64;
        (start, start + count)
    }
    let pol = policy(ProtocolHint::Auto, true);
    let mut enc = RlcWindowEncoder::new(64);
    for s in 0..10u8 {
        enc.add_source(&[s; 16]);
    }
    let m = ring(&(0..10u64).map(|s| (s, if s < 5 { 1 } else { 0 })).collect::<Vec<_>>());
    let paths = |(lo, hi): (u64, u64)| (lo..hi).map(|s| m.get(&s).copied().unwrap()).collect::<Vec<u32>>();
    let mut out = Vec::new();

    let span = enc.generate_repair_range(5, 5).unwrap();
    assert_eq!(support(&span), (5, 10));
    repair_fate_set_into(pol.fate_span, enc.window_span(), support(&span), &m, &mut out);
    assert_eq!(out, paths(support(&span)), "a trailing-span repair covers its span, not the window");

    let lead = enc.generate_repair();
    assert_eq!(support(&lead), (0, 10));
    repair_fate_set_into(pol.fate_span, enc.window_span(), support(&lead), &m, &mut out);
    assert_eq!(out, paths(support(&lead)), "a leading-window repair covers the window");
}
