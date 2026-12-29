//! Behaviour pin for the decision laws that the shared-core design
//! (docs/derivations/shared-core-design.md, steps 1.2-2.5) moves between
//! crates. The `hotpath_pin` pattern: a scripted input sequence through each
//! decision, a SHA-256 digest of every output, captured on the untouched
//! tree (step 0.3, before any move). A pure move must keep every digest.
//!
//! Covered (one digest each):
//!   span      `shed_deadline_us` (D12's deadline seat), `delta_budget_b_of`
//!             (b(delta)); `gen_pipe_depth` (D13) went with the generation
//!             stack and the digest was re-captured without it;
//!   recovery  D6-D8 except `mp_hole_ripe`: time threshold, packet threshold
//!             (SeqRing evidence + fast-lost), age gate, pooled clocks,
//!             cooldown, tail sweep, hole refresh;
//!   taper     D21 `TaperFunction`, `TaperBudget::accrue`;
//!   store     D1/D2 `pooled_store_cap` chain, `codel_setpoint_q`,
//!             `pool_value_multiplier`, `delta_budget_b(hint)`;
//!   snapver   D5 `SnapOrder`, `snapver_*`, `judged_gaps`, `take_gap_batch`;
//!   hole      the tail-sweep target and the intake pause, which have no
//!             function today: VERBATIM `cfg(test)` copies of the inline code
//!             (core-extraction-recovery.md, step 0). The gap clamp and the
//!             rho < 1 seat are gone (ADR-0098 (b): the store serves every
//!             un-acked seq); `hole` was re-captured for that.
//!
//! Not driveable without I/O today (listed, not pinned): the inline A*/Delta
//! seat in `emit_source.rs` (inside the emit block, needs the scheduler,
//! encoder and transport); D9 per-seq verdicts and D10 margin (inside
//! `serve_gaps`); `mp_hole_ripe` (stays in the engine by design).
//!
//! Captured on main 766d9906 (untouched tree); `hole` on main 7123c754;
//! `giveup` (the delivery-price law, `giveup_trace_pin`) on main 9e89f4e7.
//! Re-captured in untangle D1 (`span`: the D13 depth loop is gone; `hole`: the
//! intake pause lost its in-flight-brake disjunct); the other six are unchanged.
//! `recovery` re-captured by the fix rec-defect-evidence-watermark: the
//! packet-threshold evidence folds SACK ranges by membership (paper §7.1),
//! so its D7 input is ranges, not an inverted gap list.
//!
//! Determinism: no clock, no RNG, no HashMap iteration (maps are read by
//! sorted key). f64 results of pure IEEE arithmetic (+ - * / min max ceil
//! clamp) are digested by `to_bits`. Results that pass through `powf`, `log10`
//! or `exp` use the platform libm, whose last ulp may differ between
//! Windows and Linux, so they are digested at 9 significant decimals
//! (`fq`) instead; a pure move keeps those bit-identical on one platform
//! anyway.
//!
//! A deliberate law change re-captures the digests
//! (`DECISION_TRACE_PIN_PRINT=1 cargo test decision_trace_pin -- --nocapture`
//! prints the live values) and must say so.

use sha2::{Digest, Sha256};
use std::time::Duration;

use super::*;

struct Tr(Sha256);

impl Tr {
    fn new(tag: &str) -> Self {
        let mut h = Sha256::new();
        h.update(tag.as_bytes());
        Tr(h)
    }
    fn u(&mut self, x: u64) {
        self.0.update(x.to_le_bytes());
    }
    fn b(&mut self, x: bool) {
        self.0.update([x as u8]);
    }
    /// Exact: pure IEEE arithmetic only.
    fn f(&mut self, x: f64) {
        self.0.update(x.to_bits().to_le_bytes());
    }
    /// Quantised: the value passed through platform libm.
    fn fq(&mut self, x: f64) {
        self.0.update(format!("{x:.9e}").as_bytes());
    }
    fn d(&mut self, x: Duration) {
        self.0.update(x.as_nanos().to_le_bytes());
    }
    fn s(&mut self, x: &str) {
        self.0.update(x.as_bytes());
        self.0.update([0xfe]);
    }
    fn sep(&mut self) {
        self.0.update([0xff]);
    }
    fn finish(self) -> String {
        hex::encode(self.0.finalize())
    }
}

fn check(name: &str, got: String, want: &str) {
    if std::env::var_os("DECISION_TRACE_PIN_PRINT").is_some() {
        println!("DECISION_TRACE_PIN {name} = {got}");
    }
    assert_eq!(got, want, "{name}: a decision law's output changed");
}

const F_GRID: [f64; 12] = [
    f64::NEG_INFINITY,
    -1.0,
    -0.0,
    0.0,
    1e-12,
    0.005,
    0.5,
    1.0,
    2.0,
    50.0,
    1e9,
    f64::INFINITY,
];
const NAN: f64 = f64::NAN;
const US: [u64; 9] = [0, 1, 999, 1_000, 10_000, 25_000, 50_000, 100_000, 1 << 40];

// ---- span forms at their engine seats ----------------------------------

fn span_digest() -> String {
    let mut t = Tr::new("span");
    // D11/D12 deadline seat: D = min(b*rtprop, 2*rtprop) with b capped at 2.
    for &b in F_GRID.iter().chain([NAN, 0.75, 1.5].iter()) {
        for &rt in &US {
            t.u(shed_deadline_us(b, rt));
        }
    }
    t.sep();
    // b(delta): the horizon map the span seats read.
    for &p in F_GRID.iter().chain([NAN, 0.5e-2, 5.0e-3, 0.4, 0.6, 49.0, 51.0].iter()) {
        t.fq(delta_budget_b_of(p));
    }
    t.finish()
}

#[test]
fn pin_span_forms() {
    check(
        "span",
        span_digest(),
        "eb79df9774f7f6d4e0fef58d2ead7da9cd9c16e6a7721615b897236b1b80c1c3",
    );
}

// ---- D6-D8 recovery verdicts -------------------------------------------

fn recovery_digest() -> String {
    let mut t = Tr::new("recovery");
    // D6: time threshold with the floor-won cause, and the ripeness verdict.
    for &s in &US {
        for &e in &US {
            for &fl in &[0u64, 1_000, 25_000, 1 << 41] {
                let (thr, floor_won) = mp_time_threshold_split(s, e, fl);
                t.u(thr);
                t.b(floor_won);
            }
        }
    }
    t.sep();
    for &now in &US {
        for &flight in &[None, Some(0u64), Some(1), Some(now), Some(now / 2), Some(u64::MAX)] {
            for &thr in &US {
                t.b(time_threshold_ripe(now, flight, thr));
            }
        }
    }
    t.sep();
    // D7: packet threshold. mp_fast_lost on sorted delivered vectors.
    let delivered: [&[u64]; 4] = [&[], &[7], &[3, 5, 8, 9, 10], &[1, 2, 3, 4, 5, 6]];
    for d in delivered {
        for s in 0..12u64 {
            t.b(mp_fast_lost(d, s));
        }
    }
    t.u(MP_PACKET_THRESHOLD as u64);
    t.sep();
    // Evidence fold: SeqRing of seq -> path, reports' SACK ranges (a hole
    // filled later, a stale report after a newer one, an empty report), seq
    // 12 resent before it is first shown, then a prune at the ack; the
    // per-path vectors are read in sorted-key order.
    let mut ring: seq_ring::SeqRing<u32> = seq_ring::SeqRing::new();
    for q in 0..40u64 {
        ring.insert(q, (q % 3) as u32);
    }
    let mut delivered: std::collections::HashMap<u32, Vec<u64>> = std::collections::HashMap::new();
    let mut folded = EvidenceFolded::new();
    let reports: [(&[(u64, u64)], u64); 5] = [
        (&[(4, 7)], 0),
        (&[(4, 7), (10, 14), (16, 16)], 0),
        (&[(4, 7), (10, 21), (31, 39)], 0),
        (&[(4, 7), (10, 14)], 0),
        (&[], 9),
    ];
    for (ranges, ack) in reports {
        if ack > 0 {
            mp_evidence_prune(ack, &mut delivered, &mut folded);
        }
        mp_ingest_evidence(ranges, &ring, |q| q == 12, &mut delivered, &mut folded);
        for (&a, &b) in &folded {
            t.u(a);
            t.u(b);
        }
        let mut keys: Vec<u32> = delivered.keys().copied().collect();
        keys.sort_unstable();
        for k in keys {
            t.u(k as u64);
            for &q in &delivered[&k] {
                t.u(q);
            }
            t.sep();
        }
        for seq in 0..40u64 {
            for orig in [None, Some(0u32), Some(1), Some(2), Some(9)] {
                t.b(mp_packet_threshold_fires(seq, orig, &delivered));
            }
        }
    }
    t.sep();
    // D8: age gate, pooled clocks, cooldown, tail sweep, hole refresh, stall.
    for &now in &US {
        for &sent in &US {
            for &srtt in &[0u64, 1, 2, 50_000] {
                t.b(legacy_age_ripe(now, sent, srtt));
            }
        }
    }
    t.u(pooled_recovery_srtt_us(&[]));
    t.u(pooled_recovery_srtt_us(&[7]));
    t.u(pooled_recovery_srtt_us(&[30_000, 80_000, 5_000]));
    for &s in &US {
        for &fl in &[0u64, 10_000, 1 << 41] {
            t.u(retx_cooldown_us(s, fl));
        }
        for &last in &US {
            for &cd in &[0u64, 10_000, 50_000] {
                t.b(cooldown_elapsed(s, last, cd));
            }
        }
        t.u(tail_sweep_timeout_us(s));
    }
    t.d(hole_nack_refresh(None));
    for ms in [0u64, 1, 10, 12, 13, 25, 50, 51, 100, 5000] {
        t.d(hole_nack_refresh(Some(Duration::from_millis(ms))));
    }
    for c in [
        TIMER_GRANULARITY_US,
        NACK_RETX_COOLDOWN_FLOOR_US,
        TAIL_SWEEP_MIN_US,
        TAIL_SWEEP_MAX_US,
    ] {
        t.u(c);
    }
    t.d(HOLE_NACK_REFRESH_MIN);
    t.d(HOLE_NACK_REFRESH_MAX);
    t.finish()
}

#[test]
fn pin_recovery_verdicts() {
    check(
        "recovery",
        recovery_digest(),
        "5d1ca0bb09a2fba9df7d258ce19a9ec2383714b9d3526a70eee69e52858fc772",
    );
}

// ---- D21 taper -----------------------------------------------------------

fn taper_digest() -> String {
    use crate::control::{TaperBudget, TaperFunction};
    let mut t = Tr::new("taper");
    // Taper shapes: q = 0 (degenerate), small, default 0.5, and 1 (decay 0).
    let shapes: Vec<TaperFunction> = [0.0, 0.01, 0.2, 0.5, 1.0]
        .iter()
        .map(|&q| TaperFunction { amplitude: 0.1 * q, decay: 1.0 - q, total_rate: 0.1, q })
        .collect();
    for sh in &shapes {
        for off in [0.0, 1.0, 5.0, 31.0] {
            t.fq(sh.density(off));
        }
    }
    t.sep();
    // Scripted accrual: 3 budgets x (rate, spare, span) schedules x 3 shapes.
    for (si, sh) in shapes.iter().enumerate().filter(|(i, _)| [1, 3, 4].contains(i)) {
        for &(rate, spare, span) in &[
            (0.0, 1.0, 64usize),
            (0.05, 1.0, 64),
            (0.05, 0.01, 64),
            (0.3, 1.0, 8),
            (0.3, 0.0, 8),
            (1.5, 5.0, 1),
            (0.2, -1.0, 0),
            (-0.1, 1.0, 16),
        ] {
            let mut b = TaperBudget::new();
            t.u(si as u64);
            for step in 0..96u64 {
                let g = b.accrue(rate, step, sh, span, spare);
                t.fq(g);
                t.fq(b.owed());
            }
            t.sep();
        }
    }
    t.finish()
}

#[test]
fn pin_taper_budget() {
    check(
        "taper",
        taper_digest(),
        "1eff0e00f3df10d9da0b2c5787b3aca79834cfbcd53280f043bbf78ef46a2798",
    );
}

// ---- D1/D2 store-cap chain -------------------------------------------------

fn store_digest() -> String {
    let mut t = Tr::new("store");
    // The pin is on the shipped table: RWM_DELTA must not be set.
    assert!(
        crate::gates::delta_override().is_none(),
        "decision_trace_pin is captured with RWM_DELTA unset"
    );
    let hints = [ProtocolHint::Realtime, ProtocolHint::Auto, ProtocolHint::Bulk];
    for h in hints {
        t.fq(delta_budget_b(h));
        t.f(delta_price(h)); // table lookup: COPA_DELTA / scale, no libm
        t.fq(codel_setpoint_q(delta_budget_b(h)));
    }
    t.sep();
    let b_lo = delta_budget_b(ProtocolHint::Realtime);
    let b_hi = delta_budget_b(ProtocolHint::Bulk);
    let bs = [0.0, 0.25, b_lo, 0.6, 0.75, 1.0, 1.3, 1.5, b_hi, 3.0, f64::INFINITY, NAN];
    for &b in &bs {
        t.fq(codel_setpoint_q(b));
        for dc in [false, true] {
            let m = pool_value_multiplier(dc, b, 2.0);
            if dc { t.fq(m) } else { t.f(m) }
        }
    }
    t.sep();
    for &sum_cap in &[false, true] {
        for &delta_cap in &[false, true] {
            for &b in &bs {
                for n in [0usize, 1, 2, 3, 8] {
                    for &ps in &[0.0, -1.0, 3.5, 100.0, 4096.0, 1e7] {
                        let u = pooled_store_cap_unclamped(sum_cap, delta_cap, b, n, ps, 2.0);
                        if delta_cap { t.fq(u) } else { t.f(u) }
                        for &on in &[false, true] {
                            // (floor, pool): the engine's N*pool ceiling and floor.
                            for &(floor, pool) in &[(0usize, 0usize), (64, 512), (64, 2048), (512, 2048)] {
                                match pooled_store_cap(on, sum_cap, delta_cap, b, n, ps, 2.0, floor, pool) {
                                    Some(v) => {
                                        t.b(true);
                                        t.u(v as u64);
                                    }
                                    None => t.b(false),
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    t.finish()
}

#[test]
fn pin_store_cap_chain() {
    check(
        "store",
        store_digest(),
        "60ddf6275c2510002da518051b9ee06a5fcbfbd5b9a451d3dd160b5f3af015e0",
    );
}

// ---- D5 snapshot order ----------------------------------------------------

fn snap_digest() -> String {
    let mut t = Tr::new("snapver");
    let r = |n: u64, a: u32| Some(AboveReport { next_expected: n, received_above: a });
    // A scripted report stream: in order, stale, equal, regressing frontier,
    // regressing count, and no-report (None).
    let stream = [r(0, 0), r(5, 2), r(5, 1), None, r(5, 2), r(4, 9), r(9, 0), r(9, 3), None, r(8, 100), r(9, 3), r(10, 0)];
    let mut order = SnapOrder::default();
    for v in stream {
        t.b(snapver_judges(&order, v));
        t.b(order.is_stale(v));
        let gaps = [(1u64, 2u64), (7, 7)];
        t.u(judged_gaps(&order, v, &gaps).len() as u64);
        if let Some(v) = v {
            order.fold(v);
        }
        let n = order.newest();
        t.u(n.next_expected);
        t.u(n.received_above as u64);
    }
    t.sep();
    for kept in stream {
        for cand in stream {
            t.b(snapver_coalesce_keeps(kept, cand));
        }
    }
    t.sep();
    // take_gap_batch through a real mpsc channel (no runtime needed for
    // try_recv): pending first, then queue with and without coalescing.
    for coalesce in [false, true] {
        let (tx, mut rx) = tokio::sync::mpsc::channel::<GapBatch>(32);
        for (i, v) in stream.iter().enumerate() {
            tx.try_send((FireCause::GapData, i as u32, vec![(i as u64, i as u64 + 1)], *v, Vec::new())).unwrap();
        }
        let mut order = SnapOrder::default();
        let mut pending: Option<GapBatch> = Some((FireCause::Timer, 99, vec![(0, 0)], r(2, 2), Vec::new()));
        loop {
            match take_gap_batch(&mut pending, &mut rx, coalesce, &mut order, |_| {}) {
                Some(((cause, leg, gaps, v, _), coalesced)) => {
                    t.s(&format!("{cause:?}"));
                    t.u(leg as u64);
                    t.u(gaps.len() as u64);
                    t.u(gaps[0].0);
                    t.u(v.map_or(u64::MAX, |v| v.next_expected));
                    t.u(coalesced);
                    t.u(order.newest().next_expected);
                    t.u(order.newest().received_above as u64);
                    t.sep();
                }
                None => break,
            }
        }
    }
    t.finish()
}

#[test]
fn pin_snapshot_order() {
    check(
        "snapver",
        snap_digest(),
        "66b8184de91857541e5d110c9637e1602df72d45ac42f7605794b515147ed4a8",
    );
}

// ---- hole: the clamp, the tail-sweep target, the intake pause -----------
//
// Verbatim copies of inline engine code (no function exists to call), so a
// later move into `raptorpath-core::hole` must reproduce this digest through
// the core functions. Each copy names its source line; if the engine line
// changes on purpose, change the copy and say so.

/// net/mod.rs :2789 (arming: `first().map(..)`) and :3035-3042 (firing:
/// the one-seq gap `(seq, seq)`); no seat, no window input.
fn hole_tail_sweep_gap(lowest: Option<u64>) -> Option<(u64, u64)> {
    lowest.map(|seq| (seq, seq))
}

/// net/mod.rs `tx_paused`, with its store input
/// (`sack_release_outstanding(store_len, released)`, sack.rs:461). The
/// in-flight brake disjunct went with the generation stack's switches
/// (`RWM_INFL_CAP`, `RWM_INFL_BDP`; both off by default).
fn hole_tx_paused(store_len: usize, released: usize, effective_store_cap: usize) -> bool {
    let store_len = sack_release_outstanding(store_len, released);
    store_len >= effective_store_cap
}

/// net/mod.rs :3219-3229, the emit-burst copy: store disjunct only.
fn hole_burst_stops(store_len: usize, released: usize, effective_store_cap: usize) -> bool {
    sack_release_outstanding(store_len, released) >= effective_store_cap
}

fn hole_digest() -> String {
    let mut t = Tr::new("hole");
    // Tail-sweep target: empty buffer and a spread of lowest seqs.
    for lowest in [None, Some(0u64), Some(1), Some(7), Some(1 << 40), Some(u64::MAX)] {
        match hole_tail_sweep_gap(lowest) {
            Some((a, b)) => {
                t.b(true);
                t.u(a);
                t.u(b);
            }
            None => t.b(false),
        }
    }
    t.sep();
    // Intake pause: (O, B, F) at B = 0, B = O, B = O + 1 and usize::MAX, with
    // and without released seqs; then the burst copy.
    for store_len in [0usize, 1, 2, 5, 64, 512] {
        for released in [0usize, 1, 3, 64, 1000] {
            let o = store_len.saturating_sub(released);
            for cap in [0usize, 1, o, o + 1, o.saturating_sub(1), 64, usize::MAX] {
                t.b(hole_tx_paused(store_len, released, cap));
                t.b(hole_burst_stops(store_len, released, cap));
            }
        }
    }
    t.sep();
    t.finish()
}

#[test]
fn pin_hole_decisions() {
    check(
        "hole",
        hole_digest(),
        "1924ce3c831a74b593ffb945d85638194a339599cdd670500339c4322f3b2f4d",
    );
}

// ---- giveup: the delivery-price law, its anchor and the floor ----------
//
// Captured on the untouched tree before the moves of docs/results/
// viz-lambda-scope.md (step 3: `mu_of`, `give_up_ratio` and the scalar
// lambda* to `raptorpath-math`; step 4: `Term`, `resend_margin`, `give_up`,
// `lambda_star`, `FlowShare`, `FlowDelay`, `Verdicts` to `raptorpath-core`).
// Called only through `giveup::`, so this file needs no edit for either move.
// At lambda = inf the verdict never fires, so the preset traces cannot see a
// broken move; this digest runs mu = 0 and finite mu, one, two and three
// terms, and NaN / n = 0 / unmeasured inputs. All results are pure IEEE
// arithmetic, digested by `to_bits`.

/// (calls, give-ups at finite mu, keeps at finite mu, give-ups at mu = 0):
/// the executes witness for `giveup_digest`.
fn giveup_digest_counted() -> (String, [u64; 4]) {
    use giveup::{FlowDelay, FlowShare, Term, Verdicts};
    let mut t = Tr::new("giveup");
    let mut w = [0u64; 4];
    // Closed forms over the lambda and delta grids.
    let lambdas: Vec<f64> = F_GRID.iter().copied().chain([NAN, 61.5, 99.0, 180.0]).collect();
    let deltas = [0.0, 0.005, 0.5, 7.0, 50.0, f64::INFINITY, NAN];
    for &l in &lambdas {
        t.f(giveup::mu_of(l));
        for &d in &deltas {
            t.f(giveup::give_up_ratio(d, l));
        }
    }
    t.sep();
    // The law over term sets: empty, one flow at several ratios, an unanchored
    // flow, an unmeasured resend path, two and three flows.
    let dbar = 28_000.0;
    let one = |x: f64, n: f64| Term { k: 1.0, n, d: x * dbar, dbar };
    let sets: Vec<Vec<Term>> = vec![
        vec![],
        vec![one(1.0, 40.0)],
        vec![one(1.5, 40.0)],
        vec![one(2.25, 40.0)],
        vec![one(3.0, 40.0)],
        vec![one(150.0, 40.0)],
        vec![one(0.5, 1.0)],
        vec![Term { k: 1.0, n: 0.0, d: 1e12, dbar: NAN }],
        vec![Term { k: 2.0, n: 9.0, d: NAN, dbar }],
        vec![Term { k: 1.0, n: 9.0, d: 3.0 * dbar, dbar: 0.0 }],
        vec![Term { k: 2.0, n: 50.0, d: 3.0 * dbar, dbar }, Term { k: 1.0, n: 10.0, d: 1.3 * 40_000.0, dbar: 40_000.0 }],
        vec![Term { k: 1.0, n: 1000.0, d: 20_000.0, dbar: 20_000.0 }, Term { k: 1.0, n: 10.0, d: 22_000.0, dbar: 20_000.0 }],
        vec![one(2.0, 3.0), Term { k: 3.0, n: 0.0, d: 5.0, dbar: NAN }, one(1.1, 700.0)],
    ];
    let mus = [0.0, giveup::mu_of(1e4), giveup::mu_of(99.0), giveup::mu_of(61.5), giveup::mu_of(1.0), giveup::mu_of(0.0)];
    for terms in &sets {
        for &d in &deltas {
            t.f(giveup::lambda_star(d, terms));
            for &mu in &mus {
                let g = giveup::give_up(mu, d, terms);
                t.f(giveup::resend_margin(mu, d, terms));
                t.b(g);
                w[0] += 1;
                if mu == 0.0 {
                    w[3] += g as u64;
                } else if g {
                    w[1] += 1;
                } else {
                    w[2] += 1;
                }
            }
        }
    }
    t.sep();
    // FlowDelay: first sends on measured and unmeasured paths, k = 0 and an
    // out-of-range bucket; anchors; the terms of a judged seq.
    let mut fd = FlowDelay::new(16);
    let sh = |flow: u16, k: u32, sum: u64| FlowShare { flow, k, sum_t_read_us: sum };
    let sends: [(Vec<FlowShare>, u64, Option<u64>); 6] = [
        (vec![sh(7, 2, 4_000)], 5_000, Some(10_000)),
        (vec![sh(7, 1, 0)], 9_999_999, None),
        (vec![sh(3, 1, 20_000), sh(7, 3, 60_000)], 25_000, Some(30_000)),
        (vec![sh(3, 0, 1), sh(99, 4, 8)], 40_000, Some(1)),
        (vec![sh(15, 5, 5 * 50_000)], 50_000, Some(0)),
        (vec![sh(3, 2, 2 * 60_000)], 61_000, Some(12_345)),
    ];
    let mut terms = Vec::new();
    for (shares, t_send, o) in &sends {
        fd.on_first_send(shares, *t_send, *o);
        for f in [0u16, 3, 7, 15, 99] {
            let (n, m) = fd.anchor(f);
            t.u(n);
            t.f(m);
        }
        for o2 in [None, Some(0u64), Some(12_000), Some(1 << 30)] {
            for now in [0u64, 30_000, 1_000_000] {
                fd.terms(&[sh(7, 2, 4_000), sh(3, 1, 20_000), sh(8, 1, 50), sh(15, 0, 9)], now, o2, &mut terms);
                t.u(terms.len() as u64);
                for x in &terms {
                    t.f(x.k);
                    t.f(x.n);
                    t.f(x.d);
                    t.f(x.dbar);
                }
                for &mu in &mus {
                    t.b(giveup::give_up(mu, 50.0, &terms));
                }
                t.f(giveup::lambda_star(50.0, &terms));
            }
        }
    }
    t.sep();
    // Verdicts: a scripted run of inserts, acks, floors and repeats.
    let mut v = Verdicts::default();
    #[derive(Clone, Copy)]
    enum Op {
        Ins(u64),
        Ack(u64),
        Adv,
        Rep,
    }
    use Op::*;
    let script = [
        Adv, Ack(10), Adv, Ins(11), Adv, Ins(10), Adv, Adv, Rep, Ins(5), Ack(12), Rep, Ins(12), Ins(14), Adv, Ins(13), Adv,
        Ack(13), Rep, Ins(20), Ins(16), Ins(15), Adv, Ack(15), Rep, Adv, Ack(40), Rep, Ins(u64::MAX), Adv, Ins(40), Adv,
    ];
    for op in script {
        match op {
            Ins(s) => v.insert(s),
            Ack(s) => v.on_ack(s),
            Adv => match v.advance() {
                Some(f) => {
                    t.b(true);
                    t.u(f);
                }
                None => t.b(false),
            },
            Rep => match v.repeat() {
                Some(f) => {
                    t.b(true);
                    t.u(f);
                }
                None => t.b(false),
            },
        }
        t.u(v.floor());
        t.b(v.floor_owed());
        t.u(v.a_rx());
        t.u(v.sent());
        t.b(v.is_empty());
        for s in [5u64, 10, 12, 13, 14, 16, 40] {
            t.b(v.contains(s));
        }
        for s in v.range(0, u64::MAX) {
            t.u(s);
        }
        t.sep();
    }
    (t.finish(), w)
}

fn giveup_digest() -> String {
    giveup_digest_counted().0
}

#[test]
fn giveup_trace_pin() {
    let (got, w) = giveup_digest_counted();
    // Executes witness: the law ran, decided both ways at a finite mu, and
    // never gave up at mu = 0 (lambda = inf).
    assert!(w[0] > 0 && w[1] > 0 && w[2] > 0, "the law must run and decide both ways at finite mu: {w:?}");
    assert_eq!(w[3], 0, "mu = 0 gave something up");
    check("giveup", got, "4384a209b3f1fe22aa958eca5258e17ea23ae44665eac8772cb54d91e0a84ab4");
}

/// Per-verdict ns bench for the give-up law. BASE: `cfg(test)` verbatim
/// copies of the law as captured on the untouched tree (main 9e89f4e7,
/// net/giveup.rs; `FlowDelay` on 55831b8c); CAND: the engine's `giveup::`
/// path. On the untouched tree the two read the noise floor; after a move
/// the same bench reads the move.
/// Alternating pairs in one process; read CAND against the BASE spread.
///   cargo test --release -p raptorpath --lib give_up_verdict_ns -- --ignored --nocapture
#[test]
#[ignore = "host ns bench: run by hand, release"]
fn give_up_verdict_ns() {
    use giveup::Term;
    use std::hint::black_box;
    use std::time::Instant;

    // Verbatim copies (net/giveup.rs on main 9e89f4e7).
    fn base_mu_of(lambda: f64) -> f64 {
        1.0 / (1.0 + lambda)
    }
    fn base_resend_margin(mu_delivery: f64, delta_price: f64, terms: &[Term]) -> f64 {
        terms
            .iter()
            .filter(|t| t.n > 0.0)
            .map(|t| (t.k / t.n) * (1.0 - mu_delivery * delta_price * (t.d - t.dbar) / t.dbar))
            .sum()
    }
    fn base_give_up(mu_delivery: f64, delta_price: f64, terms: &[Term]) -> bool {
        base_resend_margin(mu_delivery, delta_price, terms) < 0.0
    }
    fn base_lambda_star(delta_price: f64, terms: &[Term]) -> f64 {
        let (mut a, mut b) = (0.0, 0.0);
        for t in terms.iter().filter(|t| t.n > 0.0) {
            a += t.k / t.n;
            b += (t.k / t.n) * (t.d - t.dbar) / t.dbar;
        }
        if a > 0.0 { delta_price * b / a - 1.0 } else { f64::NAN }
    }

    const CALLS: u32 = 2_000_000;
    const PAIRS: usize = 5;
    fn median(mut v: Vec<f64>) -> (f64, f64, f64) {
        v.sort_by(f64::total_cmp);
        (v[v.len() / 2], v[0], v[v.len() - 1])
    }
    fn point(name: &str, mut base: impl FnMut(), mut cand: impl FnMut()) {
        let (mut b, mut c) = (Vec::new(), Vec::new());
        for _ in 0..PAIRS {
            let t = Instant::now();
            for _ in 0..CALLS {
                base();
            }
            b.push(t.elapsed().as_nanos() as f64 / CALLS as f64);
            let t = Instant::now();
            for _ in 0..CALLS {
                cand();
            }
            c.push(t.elapsed().as_nanos() as f64 / CALLS as f64);
        }
        let (bm, blo, bhi) = median(b);
        let (cm, clo, chi) = median(c);
        println!("{name:<28} BASE {bm:7.2} [{blo:.2}-{bhi:.2}]  CAND {cm:7.2} [{clo:.2}-{chi:.2}]  ns/call");
    }

    let dbar = 28_000.0;
    let one = [Term { k: 1.0, n: 40.0, d: 2.25 * dbar, dbar }];
    let two = [Term { k: 2.0, n: 50.0, d: 3.0 * dbar, dbar }, Term { k: 1.0, n: 10.0, d: 1.3 * 40_000.0, dbar: 40_000.0 }];
    for (lname, lambda) in [("mu=0", f64::INFINITY), ("lambda=61.5", 61.5)] {
        for (tname, terms) in [("1 term", &one[..]), ("2 terms", &two[..])] {
            point(
                &format!("give_up {lname} {tname}"),
                || {
                    black_box(base_give_up(base_mu_of(black_box(lambda)), black_box(50.0), black_box(terms)));
                },
                || {
                    black_box(giveup::give_up(giveup::mu_of(black_box(lambda)), black_box(50.0), black_box(terms)));
                },
            );
        }
    }
    // The site's whole per-verdict cost (sender_phases.rs serve_gaps):
    // `FlowDelay::terms` for the seq's shares, then `give_up`. BASE: a
    // verbatim copy of `FlowDelay` (net/giveup.rs on main 55831b8c).
    struct BaseFlowDelay {
        sum_us: Vec<f64>,
        n: Vec<u64>,
    }
    impl BaseFlowDelay {
        fn new(nflows: usize) -> Self {
            Self { sum_us: vec![0.0; nflows], n: vec![0; nflows] }
        }
        fn on_first_send(&mut self, shares: &[giveup::FlowShare], t_send1_us: u64, o_hat_us: Option<u64>) {
            let Some(o) = o_hat_us else { return };
            for s in shares {
                let i = s.flow as usize;
                if i >= self.n.len() || s.k == 0 {
                    continue;
                }
                let k = s.k as f64;
                self.sum_us[i] += k * (t_send1_us as f64 + o as f64) - s.sum_t_read_us as f64;
                self.n[i] += s.k as u64;
            }
        }
        fn anchor(&self, flow: u16) -> (u64, f64) {
            let i = flow as usize;
            match self.n.get(i) {
                Some(&n) if n > 0 => (n, self.sum_us[i] / n as f64),
                _ => (0, f64::NAN),
            }
        }
        fn terms(&self, shares: &[giveup::FlowShare], now_us: u64, o_hat_us: Option<u64>, out: &mut Vec<Term>) {
            out.clear();
            let o = o_hat_us.map_or(f64::NAN, |o| o as f64);
            for s in shares {
                let (n, dbar) = self.anchor(s.flow);
                if s.k == 0 {
                    continue;
                }
                let k = s.k as f64;
                let d = now_us as f64 - s.sum_t_read_us as f64 / k + o;
                out.push(Term { k, n: n as f64, d, dbar });
            }
        }
    }
    let nq = crate::tun::entrance::NQUEUES;
    let (mut bfd, mut cfd) = (BaseFlowDelay::new(nq), giveup::FlowDelay::new(nq));
    let sh = |flow: u16, k: u32, sum: u64| giveup::FlowShare { flow, k, sum_t_read_us: sum };
    for i in 0..200u64 {
        let shares = [sh((i % 5) as u16, 1 + (i % 3) as u32, 1_000 * i)];
        bfd.on_first_send(&shares, 1_000 * i + 5_000, Some(20_000));
        cfd.on_first_send(&shares, 1_000 * i + 5_000, Some(20_000));
    }
    let (mut bt, mut ct) = (Vec::new(), Vec::new());
    for (tname, shares) in [("1 share", vec![sh(1, 2, 4_000)]), ("2 shares", vec![sh(1, 2, 4_000), sh(3, 1, 9_000)])] {
        for (lname, lambda) in [("mu=0", f64::INFINITY), ("lambda=61.5", 61.5)] {
            point(
                &format!("terms+give_up {lname} {tname}"),
                || {
                    bfd.terms(black_box(&shares), black_box(300_000), black_box(Some(25_000)), &mut bt);
                    black_box(base_give_up(base_mu_of(black_box(lambda)), black_box(50.0), &bt));
                },
                || {
                    cfd.terms(black_box(&shares), black_box(300_000), black_box(Some(25_000)), &mut ct);
                    black_box(giveup::give_up(giveup::mu_of(black_box(lambda)), black_box(50.0), &ct));
                },
            );
        }
    }
    for (tname, terms) in [("1 term", &one[..]), ("2 terms", &two[..])] {
        point(
            &format!("lambda_star {tname}"),
            || {
                black_box(base_lambda_star(black_box(50.0), black_box(terms)));
            },
            || {
                black_box(giveup::lambda_star(black_box(50.0), black_box(terms)));
            },
        );
    }
}

/// The digests are a pure function of the code: a second evaluation in the
/// same process agrees (no hidden state, no clock, no iteration order).
#[test]
fn digests_are_reproducible_within_a_process() {
    assert_eq!(giveup_digest(), giveup_digest());
    assert_eq!(span_digest(), span_digest());
    assert_eq!(recovery_digest(), recovery_digest());
    assert_eq!(taper_digest(), taper_digest());
    assert_eq!(store_digest(), store_digest());
    assert_eq!(snap_digest(), snap_digest());
    assert_eq!(hole_digest(), hole_digest());
}
