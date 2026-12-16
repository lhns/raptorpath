//! Red-first tests of the hand-off gate (paper §6.8; registration
//! `reg-handoff-gate.md` §2 item 3), with the absolute anchors of
//! `sender-queue-law.md` §7.
//!
//! The gate's decisions are pure functions of their inputs, so the tests drive
//! the real gate (`HandoffGate`, `Scheduler::place_symbol_among`) with
//! synthetic `PathIn` readings, and a small virtual-time model stands in for
//! quinn's pacer and the owner. Wiring at the engine seams (`net/mod.rs`,
//! `emit_source.rs`, the owner) is pinned by source, the repo's form for a
//! call-site invariant.

use super::emit_source::place_first_send_best;
use super::hoff::{HoffGauge, PathIn};
use super::hoff_gate::{
    admits, classify_first_send, owner_republishes, poll_armed, quinn_discards_found, r_eff, Bypass, FsClass, Grant,
    HandoffGate, Roll, Terms,
};
use crate::transport::io_owner::{own_gap_us, SendKind};
use crate::scheduler::{Scheduler, WallClock};
use crate::transport::io_owner::WorkHist;
use std::sync::Arc;

const S: u64 = 1233;

/// A reading with backlog `b`, datagram size S, window `cwnd` and RTT `srtt_us`.
fn pin(b: u64, cwnd: u64, srtt_us: u64) -> PathIn {
    PathIn { staged: 1000 + b, staged_bytes: (1000 + b) * S, tx: 1000, cwnd, qwin: cwnd, srtt_us, ..Default::default() }
}

const LEG1: Terms = Terms { tau_o: Some(0.002), l_o: 16e-6, tau_p: Some(0.00206), l_p: 96e-6 };
const LEG2: Terms = Terms { tau_o: Some(0.002), l_o: 10e-6, tau_p: Some(0.00207), l_p: 557e-6 };
const COLD: Terms = Terms { tau_o: None, l_o: 16e-6, tau_p: None, l_p: 96e-6 };

fn near(v: Option<f64>, want: f64) -> bool {
    v.is_some_and(|v| (v - want).abs() < 0.005)
}

fn flat(s: &str) -> String {
    s.split_whitespace().collect()
}

// ── 1. the gate decision, absolute ──────────────────────────────────────────

/// c2 leg 1: cwnd 280 000 B, srtt 22 ms, L = 4.172 ms → β = 53.83: hand at 53,
/// not at 54. Second leg: β = 12.29, hand at 12, not at 13. Cold start (both
/// timers at the 1 ms floor): L = 2.112 ms, β = 27.25.
#[test]
fn gate_decision_absolute_anchors() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    assert!(near(g.beta(0, &pin(0, 280_000, 22_000)), 53.83), "{:?}", g.beta(0, &pin(0, 280_000, 22_000)));
    assert!(g.admit(0, &pin(53, 280_000, 22_000)), "hands at B = 53");
    assert!(!g.admit(0, &pin(54, 280_000, 22_000)), "does not hand at B = 54");

    g.fix_terms(LEG2);
    assert!(near(g.beta(1, &pin(0, 230_000, 88_000)), 12.29), "{:?}", g.beta(1, &pin(0, 230_000, 88_000)));
    assert!(g.admit(1, &pin(12, 230_000, 88_000)), "hands at B = 12");
    assert!(!g.admit(1, &pin(13, 230_000, 88_000)), "does not hand at B = 13");

    g.fix_terms(COLD);
    assert!(near(g.beta(0, &pin(0, 280_000, 22_000)), 27.25), "{:?}", g.beta(0, &pin(0, 280_000, 22_000)));
    // The pure form agrees: B < β, never closed at B = 0 or on an undefined β.
    assert!(admits(53, Some(53.83)) && !admits(54, Some(53.83)));
    assert!(admits(0, Some(0.0)) && admits(10_000, None));
}

/// Cold start liveness: no window, no RTT or no datagram size yet is an
/// undefined β, and an undefined β admits.
#[test]
fn cold_start_admits() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(COLD);
    assert!(g.beta(0, &PathIn::default()).is_none());
    assert!(g.admit(0, &pin(500, 280_000, 0)), "no RTT yet");
    assert!(g.admit(0, &pin(500, 0, 22_000)), "no window yet");
    assert!(g.admit(0, &PathIn { staged: 0, ..pin(0, 280_000, 22_000) }), "no datagram size yet");
}

/// B_i nets out what the owner dropped before quinn (shim loss, send errors),
/// or a lost datagram would ratchet `staged − tx` upward and wedge the gate.
#[test]
fn backlog_nets_out_owner_drops() {
    let i = PathIn { staged: 100, tx: 40, dropped: 10, ..Default::default() };
    assert_eq!(i.backlog(), 50);
}

/// quinn discards queued datagrams without a tx (drop-oldest on a full send
/// buffer, oversize after an MTU shrink). Each is a permanent +1 on B_i unless
/// the owner finds it: when quinn's queue reads empty (`space == capacity`,
/// read before `tx`), `handed − tx − counted` is exactly the discarded.
/// Model: a queue of `CAP` datagrams, drop-oldest; on slow leg 2 (β = 12.29).
#[test]
fn quinn_discards_return_to_zero_and_the_gate_reopens() {
    const CAP: u64 = 10;
    let cap_bytes = (CAP * S) as usize;
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG2);
    let (mut staged, mut handed, mut tx, mut counted) = (0u64, 0u64, 0u64, 0u64);
    let mut queued = 0u64;
    let b = |staged: u64, tx: u64, counted: u64| PathIn { staged, tx, quinn_discards: counted, ..pin(0, 230_000, 88_000) }.backlog();
    for round in 0..6 {
        // A burst of 30 into a 10-deep queue: 20 evicted silently.
        for _ in 0..30 {
            staged += 1;
            handed += 1;
            queued = (queued + 1).min(CAP);
        }
        // Queue non-empty: nothing is claimed discarded.
        let space = cap_bytes - (queued * S) as usize;
        assert_eq!(quinn_discards_found(space, cap_bytes, handed, tx, counted), 0, "round {round}: queue holds data");
        // quinn transmits what is left; the queue empties.
        tx += queued;
        queued = 0;
        let found = quinn_discards_found(cap_bytes, cap_bytes, handed, tx, counted);
        assert_eq!(found, 20, "round {round}");
        counted += found;
        assert_eq!(quinn_discards_found(cap_bytes, cap_bytes, handed, tx, counted), 0, "found once");
        assert_eq!(b(staged, tx, counted), 0, "round {round}: B back to 0");
        let i = PathIn { staged, staged_bytes: staged * S, tx, quinn_discards: counted, ..pin(0, 230_000, 88_000) };
        assert!(g.admit(1, &i), "round {round}: the gate reopens");
    }
    // Without the accounting the leak closes the leg for good (B ≥ β = 12.29).
    assert!(!g.admit(1, &PathIn { staged, staged_bytes: staged * S, tx, ..pin(0, 230_000, 88_000) }));
}

/// The owner reads space, then tx, in one publish; no hand sits between.
#[test]
fn quinn_discards_are_read_space_before_tx() {
    let o = include_str!("../transport/io_owner.rs");
    let p = o.split("fn publish(").nth(1).expect("publish");
    let (sp, st, f) = (
        p.find("datagram_send_buffer_space()").expect("space"),
        p.find("conn.stats()").expect("stats"),
        p.find("quinn_discards_found(").expect("found"),
    );
    assert!(sp < st && st < f, "space, then tx, then the residue");
    assert!(include_str!("../transport/quic.rs").matches("datagram_send_buffer_size(DATAGRAM_SEND_BUFFER)").count() == 2);
}

// ── 2. no dial is read; the wiring is where the law says ───────────────────

#[test]
fn no_dial_is_read_and_the_seams_are_wired() {
    // The gate's own source names no hint, δ, ρ or reliability bit.
    let src: String = include_str!("hoff_gate.rs")
        .lines()
        .filter(|l| !l.trim_start().starts_with("//"))
        .collect::<Vec<_>>()
        .join("\n")
        .to_lowercase();
    for tok in ["hint", "delta", "rho", "reliable", "protocol", "bulk", "realtime", "window_rho", "δ", "ρ"] {
        assert!(!src.contains(tok), "hoff_gate.rs reads `{tok}`");
    }
    // Wired at the seams, behind the arm only.
    let m = flat(include_str!("mod.rs"));
    let e = flat(include_str!("emit_source.rs"));
    let o = flat(include_str!("../transport/io_owner.rs"));
    let q = flat(include_str!("../transport/quic.rs"));
    assert!(m.contains("letgate_paused=if"), "the loop top computes the gate's pause");
    assert!(m.contains("poll_armed(tx_paused,gate_paused)"), "the 1 ms poll is armed on the gate's own pause");
    assert!(m.contains("tun.read_packet(),if!tx_paused&&!gate_paused"), "the intake read honours the pause");
    assert!(m.contains("lettx_paused=reliable&&store_len>=effective_store_cap;"), "tx_paused is untouched");
    assert!(e.contains("ctx.hg.on()") && e.contains("place_symbol_among(false") && e.contains("place_symbol_among(true"));
    assert!(e.contains("ctx.hg.spare_all()"), "the clamp reads the predicate at the repair seam");
    assert!(o.contains("owner_republishes(") && o.contains("republish=Some((crate::clock::now()"), "the owner republishes while it holds unsent data");
    assert!(q.contains("g.hoff_gate"), "the arm arms the RouteProbe");
}

// ── 3. the clamp: last-turn predicate ───────────────────────────────────────

/// One 36/s call: `n` sources, one turn each. `closed(k)` says whether turn k
/// finds the path closed with a first send waiting (the source then waits for
/// the next, open, turn). Returns repairs sent, each in its source's turn.
fn call(g: &mut HandoffGate, n: usize, r_law: f64, closed_before: impl Fn(usize) -> bool) -> u64 {
    let (open, shut) = ([(0u32, pin(0, 280_000, 22_000))], [(0u32, pin(500, 280_000, 22_000))]);
    let (mut debt, mut repairs, mut t) = (0.0, 0u64, 0u64);
    for k in 0..n {
        if closed_before(k) {
            t += 1000;
            g.begin_turn(t, true, false, &shut); // refused: waiting, B ≥ β
        }
        t += 1000;
        assert!(!g.begin_turn(t, true, false, &open), "the source is handed in an open turn");
        assert!(g.check(true, &open));
        g.note_first_send(0);
        debt += r_eff(r_law, g.spare_all());
        while debt >= 1.0 {
            debt -= 1.0;
            repairs += 1;
        }
    }
    repairs
}

#[test]
fn predicate_dry_call_sends_exactly_r_and_overload_sends_none() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    assert_eq!(g.spare_all(), f64::INFINITY, "cold start reads +inf");
    assert_eq!(call(&mut g, 1000, 0.25, |_| false), 250, "each turn ends dry: r_law");
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    assert_eq!(call(&mut g, 1000, 0.25, |_| true), 0, "the path refuses first sends: no repair");
}

#[test]
fn predicate_latches_through_store_full_turns_and_resets_when_a_turn_ends_dry() {
    let (open, shut) = ([(0u32, pin(0, 280_000, 22_000))], [(0u32, pin(500, 280_000, 22_000))]);
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    // A turn that admits a source and then closes the gate refuses the next one.
    g.begin_turn(1000, true, false, &open); // A
    assert!(g.check(true, &open));
    assert!(!g.check(true, &shut), "the gate closed behind the first source");
    // B ends because the store is full: it neither refused nor updates anything.
    g.begin_turn(2000, true, true, &open);
    assert_eq!(g.spare_all(), 0.0, "spare = 0 after a turn that admitted and then closed");
    g.begin_turn(3000, true, false, &open); // C
    assert_eq!(g.spare_all(), 0.0, "a store-full turn leaves the predicate unchanged");
    // C found room for everything waiting; D (dry) reads +inf.
    g.begin_turn(4000, false, false, &open); // D
    assert_eq!(g.spare_all(), f64::INFINITY, "a turn that ended dry reads +inf");
}

/// N = 2, leg 0 saturated (every turn closed) and leg 1 dry: 250 repairs, all
/// placed on leg 1, and the scheduler-wide spare reads +inf. Both legs
/// closed: none.
#[test]
fn predicate_two_legs_repair_goes_to_the_dry_leg() {
    let mut sched = Scheduler::new(Arc::new(WallClock));
    sched.add_path(0);
    sched.add_path(1);
    let ins = [(0u32, pin(500, 280_000, 22_000)), (1u32, pin(0, 280_000, 22_000))];
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let (mut debt, mut on_leg1, mut repairs) = (0.0, 0u64, 0u64);
    for k in 0..1000u64 {
        g.begin_turn(1000 * (k + 1), true, false, &ins);
        assert_eq!(g.spare_all(), f64::INFINITY, "some live path has room");
        debt += r_eff(0.25, g.spare_all());
        while debt >= 1.0 {
            debt -= 1.0;
            repairs += 1;
            let p = sched.place_symbol_among(true, &[], &|id| g.spare_of(id) > 0.0);
            on_leg1 += (p == Some(1)) as u64;
        }
    }
    assert_eq!(repairs, 250, "r_law over 1 000 sources");
    assert_eq!(on_leg1, repairs, "every repair is placed on the dry leg");
    let shut = [(0u32, pin(500, 280_000, 22_000)), (1u32, pin(500, 280_000, 22_000))];
    g.begin_turn(2_000_000, true, false, &shut);
    g.begin_turn(2_001_000, true, false, &shut);
    assert_eq!(g.spare_all(), 0.0, "both legs closed: no repair");
}

// ── 4/5. the two-leg burst and the resend's wait (virtual-time model) ───────

struct Out {
    b1_over_beta: f64,
    b1_max: u64,
    b1_over_400_s: f64,
    starve: f64,
    resend_wait_max_ms: f64,
    beta1: f64,
}

/// Two legs at 13 100 and 2 640 datagrams/s behind a pooled store of 4 048
/// (the +2 000 step on c2's 2 048). `None` = no gate: a producer that takes
/// 64 per turn, split 5:1, every 2.06 ms. `Some(g)` = the gate: per-datagram
/// admission against B_i = staged − the owner's last published tx, the owner
/// republishing every 2.0 ms while it holds unsent data. Quinn drains each leg
/// at its rate. Exempt resends are handed to leg 1 every 10 ms.
fn two_leg_burst(mut gate: Option<&mut HandoffGate>) -> Out {
    const DT: u64 = 100; // µs
    let x = [13_100.0f64, 2_640.0];
    let srtt = [21_000u64, 88_000];
    let cwnd: Vec<u64> = (0..2).map(|i| (x[i] * S as f64 * srtt[i] as f64 / 1e6 / 1.25) as u64).collect();
    let (mut staged, mut tx_true, mut view_tx) = ([1000u64; 2], [1000.0f64; 2], [1000u64; 2]);
    let (mut next_wake, mut next_pub, mut next_resend) = (0u64, 0u64, 0u64);
    let (mut rr, mut samples, mut over_beta, mut starve, mut b1_max, mut over400) = (0u32, 0u64, 0u64, 0u64, 0u64, 0u64);
    let mut resend_wait_max = 0.0f64;
    let mut beta1 = 0.0;
    let mut refg = HandoffGate::new(true);
    refg.fix_terms(LEG2);
    let reading = |i: usize, staged: &[u64; 2], view_tx: &[u64; 2]| PathIn {
        staged: staged[i],
        staged_bytes: staged[i] * S,
        tx: view_tx[i],
        cwnd: cwnd[i],
        qwin: cwnd[i],
        srtt_us: srtt[i],
        ..Default::default()
    };
    let total_us = 6_000_000u64;
    let mut t = 0u64;
    while t < total_us {
        // quinn: each leg's pacer releases at its rate while its queue is non-empty
        for i in 0..2 {
            tx_true[i] = (tx_true[i] + x[i] * DT as f64 / 1e6).min(staged[i] as f64);
        }
        // owner: republish while it holds unsent data (the gate arm); every 2.0 ms
        if t >= next_pub {
            next_pub = t + 2000;
            for i in 0..2 {
                if owner_republishes(true, staged[i], 0, view_tx[i]) || gate.is_none() {
                    view_tx[i] = tx_true[i] as u64;
                }
            }
        }
        // exempt resend to leg 1: waits behind what quinn holds, counts in B
        if t >= next_resend {
            next_resend = t + 10_000;
            if t > 1_000_000 {
                resend_wait_max = resend_wait_max.max((staged[1] as f64 - tx_true[1]) / x[1] * 1e3);
            }
            staged[1] += 1;
        }
        // producer
        if t >= next_wake {
            let store_full = |s: &[u64; 2], tx: &[f64; 2]| (s[0] as f64 - tx[0]) + (s[1] as f64 - tx[1]) >= 4048.0;
            let mut closed_after = false;
            let mut emitted = 0;
            loop {
                let ins = [(0u32, reading(0, &staged, &view_tx)), (1u32, reading(1, &staged, &view_tx))];
                if store_full(&staged, &tx_true) {
                    closed_after = true;
                    break;
                }
                let path = match gate.as_deref_mut() {
                    Some(g) => {
                        if emitted == 0 {
                            g.begin_turn(t, true, false, &ins);
                        }
                        if !g.check(true, &ins) {
                            closed_after = true;
                            break;
                        }
                        let open = g.open_ids(&ins);
                        let b = |i: u32| (staged[i as usize] - view_tx[i as usize]) as f64 / x[i as usize];
                        *open.iter().min_by(|a, c| b(**a).total_cmp(&b(**c))).expect("an open path") as usize
                    }
                    None => {
                        rr = (rr + 1) % 6;
                        (rr == 0) as usize
                    }
                };
                staged[path] += 1;
                emitted += 1;
                if emitted >= 64 && gate.is_none() {
                    closed_after = true;
                    break;
                }
                if emitted >= 100_000 {
                    break;
                }
            }
            next_wake = if closed_after { t + 2060 } else { t };
        }
        // samples from 1 s on
        if t >= 1_000_000 && t % 1000 == 0 {
            samples += 1;
            let b1 = (staged[1] as f64 - tx_true[1]).max(0.0);
            b1_max = b1_max.max(b1 as u64);
            if gate.is_some() {
                // The bound is the law's (L = LEG2), whatever the gate under test reads.
                beta1 = refg.beta(1, &reading(1, &staged, &view_tx)).unwrap_or(f64::INFINITY);
                over_beta += (b1 > beta1 + 64.0) as u64;
            }
            starve += (b1 < 1.0) as u64;
            over400 += (b1 > 400.0) as u64;
        }
        t += DT;
    }
    Out {
        b1_over_beta: over_beta as f64 / samples as f64,
        b1_max,
        b1_over_400_s: over400 as f64 / 1000.0,
        starve: starve as f64 / samples as f64,
        resend_wait_max_ms: resend_wait_max,
        beta1,
    }
}

/// The reproduction (§1.2), green on any tree: without the gate quinn's queue
/// on the slow leg stays above 400 datagrams for seconds, and a resend handed
/// there waits about half a second.
#[test]
fn without_the_gate_the_slow_leg_queue_builds_and_resends_wait() {
    let o = two_leg_burst(None);
    assert!(o.b1_over_400_s >= 2.0, "B1 > 400 for {} s", o.b1_over_400_s);
    assert!(o.resend_wait_max_ms > 150.0, "resend wait {} ms", o.resend_wait_max_ms);
}

/// RED without the gate: with it, B1 ≤ β1 + one batch (64) on ≥ 99 % of
/// samples, and the slow leg starves ≤ 1 %.
#[test]
fn two_leg_burst_is_bounded_by_the_gate() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG2);
    let o = two_leg_burst(Some(&mut g));
    assert!(o.beta1 > 11.0 && o.beta1 < 14.0, "β1 = {}", o.beta1);
    assert!(o.b1_over_beta <= 0.01, "B1 > β1 + 64 on {:.1} % of samples (max {})", o.b1_over_beta * 100.0, o.b1_max);
    assert!(o.b1_max as f64 <= o.beta1 + 64.0);
    assert!(o.starve <= 0.01, "starve {:.3}", o.starve);
}

/// Mutation: L × 100 (β × 100) must turn the bound red.
#[test]
fn two_leg_burst_bound_is_sensitive_to_beta() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(Terms { tau_o: Some(0.2), l_o: 16e-6, tau_p: Some(0.206), l_p: 96e-6 });
    let o = two_leg_burst(Some(&mut g));
    assert!(o.b1_over_beta > 0.01, "a β 100x too large must break the bound (max B1 {})", o.b1_max);
}

/// RED without the gate (≈ 0.5 s): a resend handed to leg 1 waits ≤ β1/x1 + g.
#[test]
fn resend_waits_at_most_beta_over_rate_plus_one_loop() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG2);
    let o = two_leg_burst(Some(&mut g));
    assert!(o.beta1 > 11.0 && o.beta1 < 14.0, "β1 = {}", o.beta1);
    let bound_ms = o.beta1 / 2_640.0 * 1e3 + 2.06 + 2.0; // β/x + the producer poll + the owner's republish lag
    assert!(o.resend_wait_max_ms <= bound_ms, "resend waited {} ms > {} ms", o.resend_wait_max_ms, bound_ms);
}

// ── 6. β across a silence ───────────────────────────────────────────────────

/// At c2's inputs a 1.5 s silence (no hand-off, no ack, no inbound, no new
/// sample) is followed by β within ±10 % of its steady 53.83. Red on the
/// measured-interval form, where β ≈ 19 000.
#[test]
fn beta_is_bounded_across_a_silence() {
    let mut g = HandoffGate::new(true);
    let (work, timer) = (WorkHist::default(), WorkHist::default());
    for _ in 0..200 {
        work.record(16_000); // ℓ̂_o ≈ 16 µs
        timer.record(2_000_000); // τ̂_o ≈ 2.0 ms
    }
    for k in 0..200u64 {
        g.paused_wait(k * 4_000, 2_060); // τ̂_p
        g.iter_work(k * 4_000, 96); // ℓ̂_p
    }
    g.owner_hists(0, 800_000, &work.snapshot(), &timer.snapshot());
    let i = pin(0, 280_000, 22_000);
    g.begin_turn(800_000, false, false, &[(0, i)]);
    let steady = g.beta(0, &i);
    assert!(steady.is_some_and(|b| (48.4..=59.2).contains(&b)), "steady β = {steady:?}");
    // 1.5 s of silence: no new sample, no hand-off.
    g.begin_turn(2_300_000, false, false, &[(0, i)]);
    let after = g.beta(0, &i);
    assert!(after.is_some_and(|b| (48.4..=59.2).contains(&b)), "β after the silence = {after:?}");
}

// ── 7. reopen with no inbound traffic (virtual time, a logic test) ──────────

/// A view published 0.5 ms before the owner's last I/O closed the gate (B seen
/// 100 ≥ β 53.8). The owner then idles, no inbound datagram, while quinn drains
/// at 0.2 ms. Returns the virtual µs from the owner's last I/O to the producer's
/// next hand-off, or `None` within 100 ms. `armed` = the owner's republish rule;
/// `lat_o`/`lat_p` the timer periods.
fn reopen_us(armed: bool, poll_phase: i64, lat_o: i64, lat_p: i64) -> Option<i64> {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let (staged, handed) = (1100u64, 1100u64);
    let (mut view_tx, mut last_full, mut next_poll) = (1000u64, -500i64, poll_phase);
    let mut polling = true;
    let mut t = 0i64;
    while t < 100_000 {
        let true_tx = if t >= 200 { 1100 } else { 1000 };
        if t >= last_full + lat_o && owner_republishes(armed, handed, 0, view_tx) {
            view_tx = true_tx;
            last_full = t;
        }
        if polling && t >= next_poll {
            let i = PathIn { staged, staged_bytes: staged * S, tx: view_tx, cwnd: 280_000, qwin: 280_000, srtt_us: 22_000, ..Default::default() };
            let paused = g.begin_turn(t as u64, true, false, &[(0, i)]);
            if !paused {
                return Some(t);
            }
            polling = poll_armed(false, paused);
            next_poll = t + lat_p;
        }
        t += 10;
    }
    None
}

#[test]
fn reopen_without_inbound_traffic_within_2_2_ms() {
    for phase in [0, 250, 500, 750, 999] {
        let t = reopen_us(true, phase, 1000, 1000);
        assert!(t.is_some_and(|t| t <= 2200), "poll phase {phase}: reopened at {t:?} µs");
    }
    // Today's owner (no republish timer): the view stays stale for the whole horizon.
    assert!(reopen_us(false, 0, 1000, 1000).is_none());
    // With the realized timer latencies (2.0 ms each) the reopen stays within L.
    let t = reopen_us(true, 0, 2000, 2060);
    assert!(t.is_some_and(|t| t <= 4_172 + 100), "reopened at {t:?} µs");
}

// ── 8. repair at β < 1 ──────────────────────────────────────────────────────

/// A 36/s call, cwnd 11 datagrams, srtt 100 ms, L = 4.2 ms: β ≈ 0.58. A first
/// send is handed when quinn's queue is empty; over 1 000 sources r_law = 0.25
/// sends exactly 250 repairs, each in its source's turn. A second source staged
/// before quinn has sent the first is refused.
#[test]
fn repair_at_beta_below_one() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(Terms { tau_o: Some(0.002), l_o: 0.0, tau_p: Some(0.0022), l_p: 0.0 });
    let b = g.beta(0, &pin(0, 13_563, 100_000));
    assert!(b.is_some_and(|b| (b - 0.5775).abs() < 0.001), "β = {b:?}");
    assert!(g.admit(0, &pin(0, 13_563, 100_000)) && !g.admit(0, &pin(1, 13_563, 100_000)));
    let ins = [(0u32, pin(0, 13_563, 100_000))];
    let (mut debt, mut repairs) = (0.0, 0u64);
    for k in 0..1000u64 {
        assert!(!g.begin_turn(27_000 * (k + 1), true, false, &ins));
        assert!(g.check(true, &ins));
        g.note_first_send(0);
        debt += r_eff(0.25, g.spare_all());
        while debt >= 1.0 {
            debt -= 1.0;
            repairs += 1;
        }
    }
    assert_eq!(repairs, 250);
    // The second source waits no longer than L (≈ the republish timer plus the poll).
    let t = reopen_us_beta_below_one();
    assert!(t.is_some_and(|t| t <= 4_200 + 100), "second source handed after {t:?} µs");
}

fn reopen_us_beta_below_one() -> Option<i64> {
    let mut g = HandoffGate::new(true);
    g.fix_terms(Terms { tau_o: Some(0.002), l_o: 0.0, tau_p: Some(0.0022), l_p: 0.0 });
    let (staged, mut view_tx, mut last_full) = (1001u64, 1000u64, 0i64);
    let (mut next_poll, mut polling) = (0i64, true);
    let mut t = 0i64;
    while t < 100_000 {
        // quinn sent the first source at t = 0+ (its bucket was full)
        if t >= last_full + 2000 && owner_republishes(true, staged, 0, view_tx) {
            view_tx = 1001;
            last_full = t;
        }
        if polling && t >= next_poll {
            let i = PathIn { staged, staged_bytes: staged * S, tx: view_tx, cwnd: 13_563, qwin: 13_563, srtt_us: 100_000, ..Default::default() };
            let paused = g.begin_turn(t as u64, true, false, &[(0, i)]);
            if !paused {
                return Some(t);
            }
            polling = poll_armed(false, paused);
            next_poll = t + 2200;
        }
        t += 10;
    }
    None
}

// ── gauge and arm ───────────────────────────────────────────────────────────

/// The `[HOFF]` line prints `gate=on` when armed and `gate=off` otherwise, and
/// reads the gate's real state (the measured τ̂_o, not `(assumed)`).
#[test]
fn hoff_line_prints_gate_on_when_armed() {
    let mut gauge = HoffGauge::new(0);
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let ins = [(0u32, pin(10, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &ins);
    gauge.turn(1000, true, false, &ins);
    let l = gauge.line_gated(300_000, 40, false, Some(&mut g));
    assert!(l.contains(" gate=on "), "{l}");
    assert!(l.contains("tau_o=2.00ms(meas)") && !l.contains("(assumed)"), "{l}");
    assert!(l.contains(" beta=53.83 "), "{l}");
    let mut off = HoffGauge::new(0);
    off.turn(1000, true, false, &ins);
    let l = off.line_gated(300_000, 40, false, None);
    assert!(l.contains(" gate=off ") && l.contains("(assumed)"), "{l}");
}

// ── restricted picks ────────────────────────────────────────────────────────

/// An admitted path without Copa room (in flight at cwnd) still has room at
/// the hand-off: the restricted picks take it rather than an unadmitted path.
#[test]
fn restricted_picks_prefer_an_admitted_path_without_copa_room() {
    let mut s = Scheduler::new(Arc::new(WallClock));
    s.add_path(0);
    s.add_path(1);
    {
        let p = s.path_mut(1).unwrap();
        p.in_flight = p.cwnd;
    }
    assert_eq!(s.best_source_path_among(&|id| id == 1), Some(1));
    assert_eq!(s.best_repair_path_among(&|id| id == 1), Some(1));
    assert_eq!(s.best_source_path_among(&|_| false), s.best_source_path(), "no admitted path: the unrestricted pick");
}

// ── witness counters: what lets a first send past the bound ─────────────────

/// The classes: an admit pays for a first send, a closed path with no tag is a
/// leak, a tag names the bypass site, and a cold-start admit or a path no decision
/// covered is the cold class under any tag.
#[test]
fn first_send_classes_absolute() {
    assert_eq!(classify_first_send(Some(Grant::Admit), None), FsClass::Gated);
    assert_eq!(classify_first_send(Some(Grant::Admit), Some(Bypass::Timer)), FsClass::Gated, "a tag alone is not a leak");
    assert_eq!(classify_first_send(Some(Grant::Closed), None), FsClass::Over);
    assert_eq!(classify_first_send(Some(Grant::Spent), None), FsClass::Over);
    assert_eq!(classify_first_send(Some(Grant::Spent), Some(Bypass::Timer)), FsClass::Bypass(Bypass::Timer));
    assert_eq!(classify_first_send(Some(Grant::Closed), Some(Bypass::Defer)), FsClass::Bypass(Bypass::Defer));
    assert_eq!(classify_first_send(Some(Grant::Cold), None), FsClass::Cold);
    assert_eq!(classify_first_send(Some(Grant::Cold), Some(Bypass::Shutdown)), FsClass::Cold);
    assert_eq!(classify_first_send(None, None), FsClass::Cold, "no decision covered the path");
}

/// A turn in virtual time: the loop top opens the gate, a resend burst closes
/// it, then the deferred intake packet is staged anyway. The witness counts it
/// as a defer bypass, counts one staged under the gate's admit as nothing, an
/// untagged one with no admit as `fs_over`, and resets with the row.
#[test]
fn deferred_packet_past_a_resend_burst_is_counted_as_a_bypass() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let open = [(0u32, pin(10, 280_000, 22_000))];
    let burst = [(0u32, pin(90, 280_000, 22_000))]; // resends staged: B = 90
    let cold = [(0u32, pin(500, 280_000, 0))]; // no RTT: β undefined
    assert!(!g.begin_turn(1000, true, false, &open));
    g.stage_first_send(0); // B = 10 < 53.83: the turn-top admit
    assert!(!g.check(true, &burst), "the burst closed the path");
    g.set_bypass(Some(Bypass::Defer));
    g.stage_first_send(0);
    g.set_bypass(None);
    g.stage_first_send(0); // untagged, no admit
    g.check(true, &cold); // β undefined admits
    g.stage_first_send(0);
    let r = g.take_row(0).unwrap();
    assert_eq!((r.fs_over, r.fs_bypass), (1, [1, 0, 0, 1]), "{r:?}");
    let r = g.take_row(0).unwrap();
    assert_eq!((r.fs_over, r.fs_bypass), (0, [0; 4]), "the window resets");
}

/// `ex_max` is the window's largest end-of-turn B − β with what was staged since
/// the gate last admitted on the path, as `(total, first sends, exempt)`: the
/// rest of the excess is carry-in or drain, never booked to a kind. `ex_n` counts
/// the window's exempt datagrams by kind (control, resend, repair).
#[test]
fn end_of_turn_excess_splits_into_first_and_exempt_parts() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let at = |b: u64, kinds: [u64; 4]| [(0u32, PathIn { kinds, ..pin(b, 280_000, 22_000) })];
    g.begin_turn(1000, true, false, &at(40, [0; 4])); // open: B = 40 < 53.83
    // This turn staged 5 first sends, 2 resends, 3 repairs, 4 control: B = 100.
    g.end_turn(&at(100, [5, 2, 3, 4]));
    let (t, f, x) = g.take_row(0).unwrap().ex_max.unwrap();
    assert!((t - 46.17).abs() < 0.01 && f == 5.0 && x == 9.0, "{t} {f} {x}");
    // Closed turns follow; a resend burst lands three turns after the last open one.
    g.begin_turn(2000, true, false, &at(100, [5, 2, 3, 4]));
    g.end_turn(&at(100, [5, 2, 3, 4]));
    g.begin_turn(3000, true, false, &at(120, [5, 12, 3, 4]));
    g.end_turn(&at(140, [5, 12, 3, 4]));
    let r = g.take_row(0).unwrap();
    let (t, f, x) = r.ex_max.unwrap();
    // Booked since the last OPEN turn's start (kinds [0; 4]): 5 first sends and 19 exempt;
    // the burst is not read as first sends, and the carry-in (86.17 - 24) stays unbooked.
    assert!((t - 86.17).abs() < 0.01 && f == 5.0 && x == 19.0, "{r:?}");
    assert_eq!((r.ex_n, r.fs_n), ([0, 10, 0], 0), "control, resend, repair; first sends");
    let r = g.take_row(0).unwrap();
    assert_eq!((r.ex_max, r.ex_n), (None, [0; 3]), "the window resets");
}

/// β's spread over the window's per-turn values, not the one end sample: β is
/// proportional to cwnd here, 20 turns at cwnd k·10 000 → p5 the 1st, p50 the
/// 10th, p95 the 19th.
#[test]
fn beta_spread_covers_every_turn_of_the_window() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    for k in 1..=20u64 {
        g.begin_turn(k * 1000, false, false, &[(0, pin(0, k * 10_000, 22_000))]);
    }
    let r = g.take_row(0).unwrap();
    let b = |k: u64| g.beta(0, &pin(0, k * 10_000, 22_000)).unwrap();
    let (p5, p50, p95) = r.beta_q.unwrap();
    assert!((p5 - b(1)).abs() < 1e-9 && (p50 - b(10)).abs() < 1e-9 && (p95 - b(19)).abs() < 1e-9, "{r:?}");
    assert_eq!(r.beta, Some(b(20)), "the end sample is still the last turn's");
}

/// `pend_max` = staged − handed to quinn − dropped, at turn starts; `own_gap_max`
/// is the owner's longest drain gap the end-of-turn readings carried.
#[test]
fn pending_and_owner_gap_maxima() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let at = |staged: u64, handed: u64, dropped: u64, gap: u64| {
        [(0u32, PathIn { staged, handed, dropped, own_gap_us: gap, ..pin(0, 280_000, 22_000) })]
    };
    g.begin_turn(1000, false, false, &at(100, 90, 4, 0)); // pending 6
    g.end_turn(&at(100, 90, 4, 3_000));
    g.begin_turn(2000, false, false, &at(300, 100, 0, 0)); // pending 200
    g.end_turn(&at(300, 100, 0, 18_000));
    g.begin_turn(3000, false, false, &at(310, 305, 0, 0)); // pending 5
    g.end_turn(&at(310, 305, 0, 500));
    let r = g.take_row(0).unwrap();
    assert_eq!((r.pend_max, r.own_gap_max_us), (200, 18_000), "{r:?}");
    let r = g.take_row(0).unwrap();
    assert_eq!((r.pend_max, r.own_gap_max_us), (0, 0));
}

/// The owner's gap is read between two `crate::clock` instants: absolute at
/// 3.5 ms and 0 for the first drain.
#[test]
fn owner_gap_is_an_interval_between_clock_reads() {
    let t0 = crate::clock::now();
    assert_eq!(own_gap_us(None, t0), 0);
    assert_eq!(own_gap_us(Some(t0), t0 + std::time::Duration::from_micros(3500)), 3500);
    assert_eq!(own_gap_us(Some(t0 + std::time::Duration::from_secs(1)), t0), 0, "never negative");
}

/// The staged-by-kind index is the `[HOFF]` mapping: a data datagram defaults
/// to repair, and the engine seams label first sends and resends.
#[test]
fn send_kinds_and_their_labels_at_the_seams() {
    assert_eq!(SendKind::default(), SendKind::Repair);
    assert_eq!(
        [SendKind::First as usize, SendKind::Resend as usize, SendKind::Repair as usize, SendKind::Ctrl as usize],
        [0, 1, 2, 3]
    );
    let m = flat(include_str!("mod.rs"));
    let e = flat(include_str!("emit_source.rs"));
    let p = flat(include_str!("sender_phases.rs"));
    let o = flat(include_str!("../transport/io_owner.rs"));
    assert!(e.contains("st.tx.mark(crate::transport::io_owner::SendKind::First)") && e.contains("stage_first_send(source_path)"));
    assert!(p.contains("st.tx.mark(crate::transport::io_owner::SendKind::Resend)"));
    assert!(m.contains("st.tx.mark(crate::transport::io_owner::SendKind::Resend)"));
    for b in ["Defer", "Timer", "Shutdown"] {
        assert!(m.contains(&format!("hoff_gate::Bypass::{b}")), "{b} site is tagged");
    }
    assert!(m.contains("hg.end_turn_live()"), "the turn ends with the sample");
    assert!(o.contains("own_gap_max_us.fetch_max(own_gap_us(last_drain,t),Relaxed)"), "the owner records its gap");
    assert!(!o.contains("last_drain=Some(Instant::now())"), "owner timing reads go through crate::clock");
}

/// With the gate on the line carries the witness fields; with it off it does
/// not (arm-off output is unchanged).
#[test]
fn hoff_line_prints_the_witness_fields_only_when_armed() {
    let mut gauge = HoffGauge::new(0);
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let ins = [(0u32, PathIn { kinds: [0, 1, 2, 3], ..pin(10, 280_000, 22_000) })];
    g.begin_turn(1000, true, false, &ins);
    gauge.turn(1000, true, false, &ins);
    g.check(true, &[(0u32, pin(90, 280_000, 22_000))]); // the gate closed the path
    g.set_bypass(Some(Bypass::Timer));
    g.stage_first_send(0);
    g.end_turn(&[(0u32, PathIn { kinds: [0, 1, 2, 3], own_gap_us: 7_000, ..pin(100, 280_000, 22_000) })]);
    let l = gauge.line_gated(300_000, 40, false, Some(&mut g));
    for f in [
        " fs_over=0 fs_over_cs=0/0 ",
        " fs_bypass=0/1/0/0 ",
        " ex_max=46/0/0 ",
        " ex_n=0/0/0 fs_n=0 ",
        " beta_q=53.83/53.83/53.83 ",
        " own_gap_max=7000us ",
        " pend_max=1010 tau_o_floor_bind=0.000 full_share=1.000 full_time=0.000]",
    ] {
        assert!(l.contains(f), "missing {f}: {l}");
    }
    let mut off = HoffGauge::new(0);
    off.turn(1000, true, false, &ins);
    let l = off.line_gated(300_000, 40, false, None);
    for f in ["fs_over=", "fs_bypass=", "ex_max=", "ex_n=", "beta_q=", "own_gap_max=", "pend_max=", "full_share="] {
        assert!(!l.contains(f), "{f} printed with the gate off: {l}");
    }
}

// ── the token witness: `fs_over` is a logic witness, not a fresh read ───────

/// A first send staged after the gate closed the path, with no tag, is a leak
/// (`fs_over`); one staged under the gate's own admit is not, however the
/// path's backlog reads by then (a fresh read can be skewed against the
/// decision); each admit pays for one first send.
#[test]
fn first_send_without_a_token_counts_as_over_and_one_token_buys_one_send() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let open = [(0u32, pin(10, 280_000, 22_000))];
    let shut = [(0u32, pin(90, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &open);
    assert!(g.check(true, &open)); // admit: the token
    g.stage_first_send(0); // consumed; the path's backlog moving since is not read
    assert_eq!(g.take_row(0).unwrap().fs_over, 0, "staged under the gate's admit");
    g.begin_turn(2000, true, false, &open);
    assert!(g.check(true, &open));
    g.stage_first_send(0);
    g.stage_first_send(0); // no second admit
    assert_eq!(g.take_row(0).unwrap().fs_over, 1, "one admit buys one first send");
    assert!(!g.check(true, &shut), "the gate closed the path");
    g.stage_first_send(0);
    let r = g.take_row(0).unwrap();
    assert_eq!((r.fs_over, r.fs_bypass), (1, [0; 4]), "closed path, no token, no tag: over");
}

/// The newest decision wins: the turn-top admit does not pay for a first send
/// after `check` or the placement's candidate set found the path closed.
#[test]
fn the_latest_gate_decision_holds_the_token() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let open = [(0u32, pin(10, 280_000, 22_000))];
    let shut = [(0u32, pin(90, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &open);
    assert!(g.open_ids(&shut).is_empty());
    g.stage_first_send(0);
    assert_eq!(g.take_row(0).unwrap().fs_over, 1);
    assert_eq!(g.open_ids(&open), vec![0]);
    g.stage_first_send(0);
    assert_eq!(g.take_row(0).unwrap().fs_over, 0, "the candidate set granted it");
}

/// Tagged sites and an undefined β keep their own counters, with or without a
/// token to spend.
#[test]
fn tags_and_cold_start_classify_without_a_reading() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let shut = [(0u32, pin(90, 280_000, 22_000))];
    let cold = [(0u32, pin(500, 280_000, 0))];
    g.begin_turn(1000, true, false, &shut);
    g.set_bypass(Some(Bypass::Defer));
    g.stage_first_send(0);
    g.set_bypass(None);
    g.begin_turn(2000, true, false, &cold); // β undefined admits
    g.stage_first_send(0);
    let r = g.take_row(0).unwrap();
    assert_eq!((r.fs_over, r.fs_bypass), (0, [1, 0, 0, 1]), "{r:?}");
}

/// A path the gate never read (no view yet, so no decision covered it) is neither
/// admitted nor refused: its first sends land in the cold bucket, never in `fs_over`.
#[test]
fn a_path_with_no_reading_is_cold_never_over() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    assert!(g.begin_turn(1000, true, false, &[]) == false);
    g.stage_first_send(3);
    g.stage_first_send(3);
    let r = g.take_row(3).unwrap();
    assert_eq!((r.fs_over, r.fs_bypass), (0, [0, 0, 0, 2]), "{r:?}");
}

/// The engine's order for a first send: `check`, the placement's candidate set,
/// stage. A resend burst between the decision and the staging does not revoke the
/// token (the gate admitted it; the burst is exempt traffic), and the next first
/// send needs a new decision.
#[test]
fn engine_order_check_candidates_stage_with_a_resend_burst_between() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let open = [(0u32, pin(10, 280_000, 22_000))];
    let burst = [(0u32, pin(90, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &open);
    assert!(g.check(true, &open));
    assert_eq!(g.open_ids(&open), vec![0]);
    // resends staged here: B = 90 now, the gate is not asked
    g.stage_first_send(0);
    assert_eq!(g.take_row(0).unwrap().fs_over, 0, "admitted before the burst");
    assert!(g.open_ids(&burst).is_empty(), "the next decision sees the closed path");
    g.stage_first_send(0);
    assert_eq!(g.take_row(0).unwrap().fs_over, 1, "placement fell back to a closed path");
}

/// One decision pays for one first send on one path: a token left on the other
/// admitted path must not mask a leak there.
#[test]
fn a_decision_pays_for_one_send_on_one_path_only() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let both = [(0u32, pin(10, 280_000, 22_000)), (1u32, pin(10, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &both);
    assert_eq!(g.open_ids(&both), vec![0, 1]);
    g.stage_first_send(0);
    g.stage_first_send(1); // no new decision
    assert_eq!(g.take_row(0).unwrap().fs_over, 0);
    assert_eq!(g.take_row(1).unwrap().fs_over, 1);
}

// ── the site decides, the emission spends that decision ─────────────────────

/// Path 0 is the only admitted path (and the one without Copa room); the
/// unrestricted pick would be path 1, which the gate closed. The placement obeys
/// the decision that admitted the packet: it never re-reads, so a reading that
/// drifted since (a host gate has no views at all) cannot send it elsewhere.
#[test]
fn placement_obeys_the_sites_decision_not_a_second_read() {
    let mut s = Scheduler::new(Arc::new(WallClock));
    s.add_path(0);
    s.add_path(1);
    {
        let p = s.path_mut(0).unwrap();
        p.in_flight = p.cwnd;
    }
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let ins = [(0u32, pin(50, 280_000, 22_000)), (1u32, pin(90, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &ins);
    assert!(g.check(true, &ins), "path 0 admitted at B = 50 < 53.83");
    assert_eq!(place_first_send_best(&mut g, &s), 0);
    for id in [0u32, 1] {
        let r = g.take_row(id).unwrap();
        assert_eq!((r.fs_over, r.fs_bypass), (0, [0; 4]), "path {id}: {r:?}");
    }
}

/// `fs_over` splits by why: the newest decision closed the path, or it had
/// already paid for an earlier send.
#[test]
fn fs_over_splits_into_closed_and_spent() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let open = [(0u32, pin(10, 280_000, 22_000))];
    let shut = [(0u32, pin(90, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &shut);
    g.stage_first_send(0); // closed
    g.begin_turn(2000, true, false, &open);
    g.stage_first_send(0); // paid
    g.stage_first_send(0); // spent
    let r = g.take_row(0).unwrap();
    assert_eq!((r.fs_over, r.fs_over_cs), (2, [1, 1]), "{r:?}");
}

/// Wiring pins: the emission spends the site's decision (no second read), the
/// burst loop always decides before it reads, and the tagged flushes decide too.
#[test]
fn the_site_decides_and_emit_source_spends_that_decision() {
    let e = flat(include_str!("emit_source.rs"));
    let m = flat(include_str!("mod.rs"));
    assert!(!e.contains("open_live()"), "emit_source re-reads the views");
    assert_eq!(e.matches("hg.is_granted(id)").count(), 2, "both placements spend the site's decision");
    assert!(!e.contains("open.contains(&id)"), "placement builds the granted set per send");
    assert!(m.contains("ifhg.on()&&!hg.check_live(tun.has_queued())"), "the burst loop decides before it reads");
    assert!(!m.contains("tun.has_queued()&&!hg.check_live"), "the burst-loop check is skipped on an empty-looking intake");
    // The tagged flushes decide, then tag: the bracket is one macro (`emit_flushed!`) over
    // `begin_bypass` (check, then set the tag), at the timer flush and both shutdown flushes.
    assert!(m.contains("ifhg.on(){hg.begin_bypass(false,$site);}emit_source($packed.into(),&mutst,&pol,&mutsctx!());ifhg.on(){hg.end_bypass();}"));
    assert_eq!(m.matches("emit_flushed!(packed,hoff_gate::Bypass::Timer)").count(), 1);
    assert_eq!(m.matches("emit_flushed!(packed,hoff_gate::Bypass::Shutdown)").count(), 2);
    assert!(m.contains("hg.begin_bypass(true,hoff_gate::Bypass::Defer)"), "the deferred intake packet decides as a waiting first send");
    assert!(flat(include_str!("hoff_gate.rs")).contains("let_=self.check_live(waiting);self.set_bypass(Some(site));"));
}

// ── window gauges: beta_max, the U witness, ack_bind (reported only) ────────

fn lg() -> HandoffGate {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    g
}

/// `beta_max` keeps the tuple (β, W, srtt, L, R) at the turn of the window's largest β.
#[test]
fn beta_max_keeps_the_tuple_at_the_turn_of_the_largest_beta() {
    let mut g = lg();
    for (k, w) in [(1u64, 280_000u64), (2, 330_000), (3, 250_000)] {
        g.begin_turn(1000 * k, true, false, &[(0u32, pin(10, w, 22_000))]);
    }
    let r = g.take_row(0).unwrap();
    let (b, w, s, l, rate) = r.beta_max.expect("beta_max");
    assert!((b - 63.4).abs() < 0.1 && w == 330_000 && s == 22_000, "{:?}", r.beta_max);
    assert!((l - 0.004172).abs() < 1e-5 && (rate - 1.25 * 330_000.0 / 0.022).abs() < 1.0, "{:?}", r.beta_max);
    assert!(g.take_row(0).unwrap().beta_max.is_none(), "the window resets");
}

/// The U witness: a window whose B max exceeds its β max by more than one batch is
/// `u_over`; one within a batch is not. The batch is the window's datagrams per tx batch.
#[test]
fn u_witness_counts_a_window_whose_b_max_passes_beta_max_plus_a_batch() {
    let at = |b: u64, bat: u64, dg: u64| (0u32, PathIn { tx_batches: bat, tx_dgrams: dg, ..pin(b, 280_000, 22_000) });
    let mut g = lg();
    g.begin_turn(1000, true, false, &[at(10, 0, 0)]);
    g.begin_turn(2000, true, false, &[at(70, 10, 80)]); // beta_max 53.83, batch 8: 70 > 61.83
    let r = g.take_row(0).unwrap();
    assert_eq!((r.b_max, r.u_over), (70, 1), "{r:?}");
    g.begin_turn(3000, true, false, &[at(10, 10, 80)]);
    g.begin_turn(4000, true, false, &[at(60, 20, 160)]); // 60 <= 53.83 + 8
    let r = g.take_row(0).unwrap();
    assert_eq!((r.b_max, r.u_over), (60, 0), "{r:?}");
}

/// `ack_bind` (Revision 5's cap, computed alongside, never used): the share of turns
/// where (W - F)+ + 1.25 x_dot L is below beta s = R L. x_dot = bytes acked over the
/// last srtt / srtt; before one srtt of history there is no ack clock and no verdict.
#[test]
fn ack_bind_is_the_share_of_turns_where_the_cap_is_below_the_pacer_term() {
    let run = |qf: u64| {
        let mut g = lg();
        for k in 1..=60u64 {
            // 10 kB acked per ms (10 MB/s), W = 280 kB, srtt 22 ms: R L = 66.4 kB, 1.25 x L = 52.2 kB
            let i = PathIn { qacked: 10_000 * k, qf, ..pin(10, 280_000, 22_000) };
            g.begin_turn(1000 * k, true, false, &[(0u32, i)]);
        }
        g.take_row(0).unwrap().ack_bind
    };
    assert_eq!(run(270_000), Some(1.0), "room 10 kB: cap 62 kB < 66 kB");
    assert_eq!(run(0), Some(0.0), "no flight: cap 332 kB");
    let mut g = lg();
    g.begin_turn(1000, true, false, &[(0u32, PathIn { qacked: 10_000, ..pin(10, 280_000, 22_000) })]);
    assert_eq!(g.take_row(0).unwrap().ack_bind, None, "no ack clock yet");
}

/// The gauges read no decision: the gate's answers do not depend on the acked / flight readings.
#[test]
fn the_window_gauges_leave_the_decision_alone() {
    let mut a = lg();
    let mut b = lg();
    for k in 1..=40u64 {
        let i = pin(50 + k % 7, 280_000, 22_000);
        let j = PathIn { qacked: 99_000 * k, qf: 1_000_000, ..i };
        assert_eq!(a.begin_turn(1000 * k, true, false, &[(0u32, i)]), b.begin_turn(1000 * k, true, false, &[(0u32, j)]));
        assert_eq!(a.admit(0, &i), b.admit(0, &j));
    }
}

/// With the gate armed the line carries the window gauges; unarmed it does not.
#[test]
fn hoff_line_prints_the_window_gauges_only_when_armed() {
    let mut gauge = HoffGauge::new(0);
    let mut g = lg();
    let ins = [(0u32, pin(10, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &ins);
    gauge.turn(1000, true, false, &ins);
    let l = gauge.line_gated(300_000, 40, false, Some(&mut g));
    for f in [" beta_max=53.83/280000/22.00/4.17/", " b_max=10 ", " u_over=0 ", " ack_bind=-"] {
        assert!(l.contains(f), "missing {f}: {l}");
    }
    let mut off = HoffGauge::new(0);
    off.turn(1000, true, false, &ins);
    let l = off.line_gated(300_000, 40, false, None);
    for f in ["beta_max=", "b_max=", "u_over=", "ack_bind="] {
        assert!(!l.contains(f), "{f} printed with the gate off: {l}");
    }
}

/// The probe publishes the acked / sent / lost byte counters as gauges and leaves the
/// window on its ACK cadence: a second `qwin` store would change what the gate reads.
#[test]
fn the_probe_publishes_flight_counters_and_leaves_qwin_alone() {
    let o = flat(include_str!("../transport/io_owner.rs"));
    // Each call counts through `RouteProbe::count` into the gauge (current controller) or its pre-swap tally.
    assert!(o.contains("self.count(bytes,|p|&mutp.acked,|h|&h.qacked)"));
    assert!(o.contains("self.count(bytes,|p|&mutp.sent,|h|&h.qsent)"));
    assert!(o.contains("self.count(lost_bytes,|p|&mutp.lost,|h|&h.qlost)"));
    assert!(o.contains("q(h).fetch_add(n,Relaxed)"));
    // The ACK cadence's store, and `begin_generation`'s reset to 0 at a swap (the old connection's window must not
    // outlive it; the gate reads cwnd while it is 0). Nothing else writes it.
    let code = o.split("#[cfg(test)]").next().unwrap();
    assert_eq!(code.matches("h.qwin.store(").count(), 2, "qwin stays on the ACK cadence, plus the swap's reset");
    assert!(code.contains("h.qwin.store(0,Relaxed)"));
    let h = flat(include_str!("hoff.rs"));
    assert!(h.contains("qacked:h.qacked.load(Relaxed)"));
}

// ── F3: the decision reads its inputs, not the whole gauge ──────────────────

/// The decision's read (`HoffGauge::read_decision`) loads only what `admits`, `beta_of`
/// and `backlog` use (staged, staged bytes, tx, dropped, quinn's discards, the window,
/// the snapshot's cwnd and srtt) and nothing else; on those fields it equals the full
/// read, so the decision is unchanged.
#[test]
fn the_decision_read_loads_its_inputs_only_and_agrees_with_the_full_read() {
    use std::sync::atomic::Ordering::Relaxed;
    let v = crate::transport::io_owner::PathView::new(0, "client");
    let h = &v.hoff;
    h.staged.store(1100, Relaxed);
    h.staged_bytes.store(1100 * 1233, Relaxed);
    h.qwin.store(280_000, Relaxed);
    h.dropped.store(3, Relaxed);
    h.quinn_discards.store(2, Relaxed);
    // gauge-only fields the decision must not need
    h.qinfl.store(60_000, Relaxed);
    h.qacked.store(5, Relaxed);
    h.end_acks.store(7, Relaxed);
    h.app_limited_acks.store(2, Relaxed);
    v.ctr.polls.store(9, Relaxed);
    v.ctr.tx_batches.store(4, Relaxed);
    h.staged_kind[1].store(11, Relaxed);
    let (lean, full) = (HoffGauge::read_decision(&v), HoffGauge::read(&v));
    assert_eq!((lean.staged, lean.staged_bytes, lean.qwin, lean.dropped, lean.quinn_discards), (full.staged, full.staged_bytes, full.qwin, full.dropped, full.quinn_discards));
    assert_eq!((lean.tx, lean.cwnd, lean.srtt_us), (full.tx, full.cwnd, full.srtt_us));
    assert_eq!((lean.backlog(), lean.rate(), lean.dgram_size()), (full.backlog(), full.rate(), full.dgram_size()));
    let g = {
        let mut g = HandoffGate::new(true);
        g.fix_terms(LEG1);
        g
    };
    assert_eq!(g.admit(0, &lean), g.admit(0, &full));
    assert_eq!(g.beta(0, &lean), g.beta(0, &full));
    assert_eq!((lean.qinfl, lean.qacked, lean.end_acks, lean.polls, lean.tx_batches, lean.kinds), (0, 0, 0, 0, 0, [0; 4]), "the decision read loaded a gauge-only field");
    assert!(full.qinfl == 60_000 && full.polls == 9 && full.kinds[1] == 11, "the full read still carries the gauges");
}

/// The per-decision sites read the decision's inputs; the per-turn sites keep the full read.
#[test]
fn per_decision_sites_use_the_lean_read_and_the_turn_sites_the_full_one() {
    let g = flat(include_str!("hoff_gate.rs"));
    assert!(g.contains("fncheck_live(&mutself,waiting:bool)->bool{letins=self.read_decisions();"));
    assert!(!g.contains("fnopen_live("), "the second per-send read is gone (placement spends the decision)");
    assert!(g.contains("letins=ifself.gauges{self.read_all()}else{self.read_decisions()};letpaused=self.begin_turn("), "the turn top reads in full only for the gauges");
    assert!(g.contains("letmutins=ifself.gauges{self.read_all()}else{self.read_decisions()};ifself.gauges{for((_,i),(_,v))inins.iter_mut()"), "end_turn_live keeps the full read under the gauges");
}

/// Host ns per read, for the record (run with `--ignored --nocapture`); asserts nothing.
#[test]
#[ignore]
fn ns_per_read_decision_against_full() {
    let v = crate::transport::io_owner::PathView::new(0, "client");
    let n = 2_000_000u32;
    let t = std::time::Instant::now();
    let mut s = 0u64;
    for _ in 0..n {
        s = s.wrapping_add(std::hint::black_box(HoffGauge::read(&v)).staged);
    }
    let full = t.elapsed().as_nanos() as f64 / n as f64;
    let t = std::time::Instant::now();
    for _ in 0..n {
        s = s.wrapping_add(std::hint::black_box(HoffGauge::read_decision(&v)).staged);
    }
    let lean = t.elapsed().as_nanos() as f64 / n as f64;
    println!("read ns: full {full:.1}, decision {lean:.1} ({s})");
}

// ── owner_timer_idle: republish-timer fires that published nothing ──────────

/// A timer wake is idle when it fired and the poll after it did not publish a full
/// snapshot (an ordinary poll had published inside the refresh interval).
#[test]
fn a_timer_wake_that_published_nothing_is_idle() {
    assert!(super::hoff_gate::timer_wake_idle(true, false));
    assert!(!super::hoff_gate::timer_wake_idle(true, true));
    assert!(!super::hoff_gate::timer_wake_idle(false, false), "no timer fired: nothing to count");
    assert!(!super::hoff_gate::timer_wake_idle(false, true));
}

/// The line carries `owner_timer_idle` next to `owner_timer_wakes` with the gate armed
/// only; with it off the line is unchanged.
#[test]
fn hoff_line_prints_owner_timer_idle_only_when_armed() {
    let mut gauge = HoffGauge::new(0);
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let ins = [(0u32, pin(10, 280_000, 22_000))];
    g.begin_turn(1000, true, false, &ins);
    gauge.turn(1000, true, false, &ins);
    let l = gauge.line_gated(300_000, 40, false, Some(&mut g));
    assert!(l.contains(" owner_timer_wakes=0 owner_timer_idle=0 probe_acks="), "{l}");
    let mut off = HoffGauge::new(0);
    off.turn(1000, true, false, &ins);
    let l = off.line_gated(300_000, 40, false, None);
    assert!(l.contains(" owner_timer_wakes=0 probe_acks=") && !l.contains("owner_timer_idle"), "{l}");
}

/// The owner counts the idle wake through the rule, on the timer's own branch.
#[test]
fn the_owner_counts_idle_timer_wakes_through_the_rule() {
    let o = flat(include_str!("../transport/io_owner.rs"));
    assert!(o.contains("timer_wake_idle(timer_fired,full)"));
    assert!(o.contains("timer_idle.fetch_add(1,Relaxed)"));
}

// ── gate-cpu (a): the gauges ride RWM_DIAG, the law inputs ride the gate ────

/// With the gate on and `RWM_DIAG` off the view counts what the law reads
/// (staged, staged bytes) and not the `[HOFF]`-only kinds; `RWM_DIAG` counts both;
/// neither switch counts nothing.
#[test]
fn hoff_counters_count_the_law_with_the_gate_and_the_gauges_with_diag_only() {
    use crate::transport::io_owner::HoffCounters;
    use std::sync::atomic::Ordering::Relaxed;
    let gate_only = HoffCounters::new(true, false);
    gate_only.count_stage(SendKind::First, 1233);
    assert_eq!((gate_only.staged.load(Relaxed), gate_only.staged_bytes.load(Relaxed)), (1, 1233));
    assert_eq!(gate_only.staged_kind[0].load(Relaxed), 0, "a gauge-only counter counted with RWM_DIAG off");
    let diag = HoffCounters::new(false, true);
    assert!(diag.on && diag.gauge, "RWM_DIAG implies the law counters");
    diag.count_stage(SendKind::Resend, 500);
    assert_eq!((diag.staged.load(Relaxed), diag.staged_kind[1].load(Relaxed)), (1, 1));
    let off = HoffCounters::new(false, false);
    off.count_stage(SendKind::First, 1233);
    assert_eq!((off.staged.load(Relaxed), off.staged_kind[0].load(Relaxed)), (0, 0));
}

/// The writer groups never share a 128-byte block: the producer's staged count, the
/// driver's flight counters and the owner's hand count sit on separate lines.
#[test]
fn hoff_counters_writer_groups_sit_on_separate_lines() {
    use crate::transport::io_owner::HoffCounters;
    let h = HoffCounters::new(true, true);
    let base = &h as *const _ as usize;
    let off = |p: *const std::sync::atomic::AtomicU64| p as usize - base;
    let producer = [off(&h.staged), off(&h.staged_bytes), off(&h.staged_kind[3])];
    let driver = [off(&h.qinfl), off(&h.qsent), off(&h.qacked), off(&h.qwin)];
    let owner = [off(&h.timer_wakes), off(&h.handed)];
    // The gate's reads (dropped, quinn_discards) are not on the owner's per-datagram `handed` line.
    let reads = [off(&h.dropped), off(&h.quinn_discards)];
    let blk = |a: &[usize]| a.iter().map(|x| x / 128).collect::<std::collections::BTreeSet<_>>();
    let groups = [blk(&producer), blk(&driver), blk(&owner), blk(&reads)];
    for (i, a) in groups.iter().enumerate() {
        for b in &groups[i + 1..] {
            assert!(a.is_disjoint(b), "{producer:?} {driver:?} {owner:?} {reads:?}");
        }
    }
    let flags = &h.on as *const bool as usize - base;
    assert!(producer.iter().chain(&driver).chain(&owner).chain(&reads).all(|x| x / 128 != flags / 128), "the read-only flags share a line with a writer");
}

/// What `HoffGauge::read_decision` loads of a full reading (the decision's inputs).
fn lean_of(i: &PathIn) -> PathIn {
    PathIn {
        staged: i.staged,
        staged_bytes: i.staged_bytes,
        tx: i.tx,
        cwnd: i.cwnd,
        qwin: i.qwin,
        srtt_us: i.srtt_us,
        dropped: i.dropped,
        quinn_discards: i.quinn_discards,
        ..PathIn::default()
    }
}

/// Gauges off, the gate takes the same decisions as with them on (open/closed, the
/// grants placement spends, the latched spare), over a two-leg run that closes,
/// refuses, ends on a full store and reopens; and it keeps no window state.
#[test]
fn gate_decisions_are_identical_with_the_gauges_off() {
    let mut on = lg();
    let mut off = lg();
    off.set_gauges(false);
    for k in 1..=200u64 {
        let b0 = (k * 7) % 70; // leg 0 β ≈ 53.8: open below, closed above
        let b1 = (k * 3) % 20; // leg 1 β ≈ 12.3
        let ins = [(0u32, pin(b0, 280_000, 22_000)), (1u32, pin(b1, 60_000, 22_000))];
        let lean = ins.map(|(id, i)| (id, lean_of(&i)));
        let (waiting, store) = (k % 5 != 0, k % 11 == 0);
        assert_eq!(on.begin_turn(1000 * k, waiting, store, &ins), off.begin_turn(1000 * k, waiting, store, &lean), "turn {k}");
        assert_eq!(on.check(waiting, &ins), off.check(waiting, &lean), "turn {k}");
        assert_eq!(on.granted(), off.granted(), "turn {k}");
        if let Some(&p) = on.granted().first() {
            on.stage_first_send(p);
            off.stage_first_send(p);
        }
        for id in [0u32, 1] {
            assert_eq!(on.spare_of(id), off.spare_of(id), "turn {k} path {id}");
        }
        assert_eq!(on.spare_all(), off.spare_all(), "turn {k}");
        on.end_turn(&ins);
    }
    let r = off.take_row(0).unwrap();
    assert!(r.beta_max.is_none() && r.b_max == 0 && r.beta_q.is_none() && r.pend_max == 0, "{r:?}");
    assert!(on.take_row(0).unwrap().beta_max.is_some());
}

/// The turn sites read the decision's inputs only, and skip the end-of-turn gauge read,
/// when the gauges are off; the sender switches them with `RWM_DIAG`; the owner's and
/// the probe's gauge-only writes ride `gauge`, the law's ride `on`.
#[test]
fn gauge_only_work_is_wired_behind_diag() {
    let g = flat(include_str!("hoff_gate.rs"));
    assert!(g.contains("letins=ifself.gauges{self.read_all()}else{self.read_decisions()};letpaused=self.begin_turn("));
    assert!(g.contains("if!self.gauges&&!self.timer_wanted{return;//theendoftheturnreadsonlygaugesandF1'slastlook}"));
    assert!(g.contains("letcut=self.gauges&&self.spare_all()<=0.0;"));
    let m = flat(include_str!("mod.rs"));
    assert!(m.contains("hg.set_gauges(pol.diag_on);"));
    let o = flat(include_str!("../transport/io_owner.rs"));
    // The byte counters count through `RouteProbe::count`, whose first line is the `gauge` gate.
    assert!(o.contains("leth=&self.view.hoff;if!h.gauge{return;}"));
    for w in ["self.count(bytes,|p|&mutp.sent,|h|&h.qsent)", "self.count(bytes,|p|&mutp.acked,|h|&h.qacked)", "self.count(lost_bytes,|p|&mutp.lost,|h|&h.qlost)", "ifh.on{letw=self.inner.window();ifh.qwin.load(Relaxed)!=w{h.qwin.store(w,Relaxed);}}", "ifh.gauge{h.qinfl.store(", "h.qwa_moved.fetch_add(1,Relaxed);}}self.store_qwin();}"] {
        assert!(o.contains(w), "{w}");
    }
    assert!(o.contains("ifview.hoff.gauge{view.hoff.timer_wakes.fetch_add(1,Relaxed);}"));
    assert!(o.contains("ifview.hoff.gauge&&crate::net::hoff_gate::timer_wake_idle(timer_fired,full)"));
    assert!(o.contains("iflet(Some(t),true)=(t_work,view.hoff.gauge){"));
    assert!(o.contains("ifself.route_obs&&self.current(){ifself.view.owner_thread.load(Relaxed)==thread_token()"));
    assert!(o.contains("hoff:HoffCounters::new(gate,diag)"));
    assert!(o.contains("Self::with_gates(path,side,crate::gates::get().hoff_gate,crate::gates::get().diag)"));
    let q = flat(include_str!("../transport/quic.rs"));
    assert!(q.contains("g.rtobs||g.diag||g.hoff_gate,g.rtobs||g.diag,symbol_size"), "the gate alone does not count the driver witness");
}

// ── gate-cpu (b): variant F1, the owner's timer only while the last look was closed ──

/// The owner's arming rule under each variant: the default always lets the hand − tx
/// test decide; F1 also needs `wanted`.
#[test]
fn f1_arms_the_owner_only_while_wanted() {
    use super::hoff_gate::owner_armed;
    assert!(owner_armed(false, false) && owner_armed(false, true), "default: the rule decides");
    assert!(owner_armed(true, true) && !owner_armed(true, false), "F1: only while the last look was closed");
    assert!(!owner_republishes(owner_armed(true, false), 1001, 0, 1000), "F1 with an open look: no timer");
    assert!(owner_republishes(owner_armed(true, true), 1001, 0, 1000));
}

/// The last look: wanted follows B ≥ β at the look, and a nudge is queued on the
/// false → true edge only.
#[test]
fn f1_last_look_tracks_closed_and_nudges_on_the_edge() {
    let mut g = lg();
    g.last_look(&[(0u32, pin(10, 280_000, 22_000)), (1u32, pin(60, 280_000, 22_000))]);
    assert_eq!((g.wanted(0), g.wanted(1), g.nudges()), (false, true, &[1u32][..]), "β ≈ 53.8");
    g.last_look(&[(0u32, pin(54, 280_000, 22_000)), (1u32, pin(70, 280_000, 22_000))]);
    assert_eq!((g.wanted(0), g.wanted(1), g.nudges()), (true, true, &[0u32][..]), "path 1 stays wanted: no second nudge");
    g.last_look(&[(0u32, pin(53, 280_000, 22_000)), (1u32, pin(0, 280_000, 22_000))]);
    assert_eq!((g.wanted(0), g.wanted(1), g.nudges()), (false, false, &[][..]));
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Arm {
    /// Today's owner: armed whenever it holds unsent data.
    Always,
    /// F1 as built: armed while the producer's last look of its turn was closed.
    LastLook,
    /// F1 as first drafted (reg-handoff-gate §12.3): armed after a refusal, cleared on an admit.
    Refusal,
}

/// Owner and producer in virtual µs, no inbound traffic. One first send arrives every
/// `gap` µs on one path (window `cwnd`, srtt `srtt_us`, L = 4.2 ms); quinn transmits
/// each datagram 100 µs after the owner hands it. The owner publishes at a drain when
/// its last publish is ≥ 1 ms old (before quinn has sent the drained datagram, so `tx`
/// reads short), and arms its timer for `last_full + 1 ms` when the rule holds. The
/// producer re-polls a closed gate every 2.2 ms. Returns (refusals, repairs at
/// r_law = 0.25, owner timer wakes) over `n` sources.
fn owner_model(arm: Arm, cwnd: u64, srtt_us: u64, gap: i64, n: u64) -> (u64, u64, u64) {
    let mut g = HandoffGate::new(true);
    g.fix_terms(Terms { tau_o: Some(0.002), l_o: 0.0, tau_p: Some(0.0022), l_p: 0.0 });
    let (mut staged, mut handed) = (1000u64, 1000u64);
    let mut sent_at: Vec<i64> = Vec::new();
    let true_tx = |sent_at: &Vec<i64>, t: i64| 1000 + sent_at.iter().filter(|s| **s <= t).count() as u64;
    let (mut view_tx, mut last_full) = (1000u64, -10_000i64);
    let mut timer: Option<i64> = None;
    let mut wanted = false;
    let (mut refusals, mut repairs, mut wakes, mut debt) = (0u64, 0u64, 0u64, 0.0f64);
    let read = |staged: u64, tx: u64| [(0u32, PathIn { staged, staged_bytes: staged * S, tx, cwnd, qwin: cwnd, srtt_us, ..Default::default() })];
    let armed = |wanted: bool| super::hoff_gate::owner_armed(arm != Arm::Always, wanted);
    // One owner poll at `t` (a drain, a nudge or a timer fire): publish if stale, then the rule.
    macro_rules! owner_poll {
        ($t:expr) => {{
            let t: i64 = $t;
            if t - last_full >= 1000 {
                view_tx = true_tx(&sent_at, t);
                last_full = t;
            }
            if timer.is_none() && owner_republishes(armed(wanted), handed, 0, view_tx) {
                timer = Some((last_full + 1000).max(t));
            }
        }};
    }
    macro_rules! fire_until {
        ($t:expr) => {{
            while let Some(dl) = timer {
                if dl > $t {
                    break;
                }
                timer = None;
                wakes += 1;
                owner_poll!(dl);
            }
        }};
    }
    for k in 0..n {
        let mut t = gap * (k as i64 + 1);
        loop {
            fire_until!(t);
            let ins = read(staged, view_tx);
            let paused = g.begin_turn(t as u64, true, false, &ins);
            if !paused && g.check(true, &ins) {
                break;
            }
            refusals += 1;
            match arm {
                Arm::Always => {}
                Arm::LastLook => {
                    g.last_look(&ins);
                    wanted = g.wanted(0);
                }
                Arm::Refusal => wanted = true,
            }
            if arm != Arm::Always {
                owner_poll!(t); // the nudge
            }
            t += 2200;
        }
        g.note_first_send(0);
        debt += r_eff(0.25, g.spare_all());
        while debt >= 1.0 {
            debt -= 1.0;
            repairs += 1;
        }
        staged += 1;
        match arm {
            Arm::Always => {}
            Arm::LastLook => {
                g.last_look(&read(staged, view_tx));
                wanted = g.wanted(0);
            }
            Arm::Refusal => wanted = false, // admitted
        }
        handed += 1;
        sent_at.push(t + 100);
        owner_poll!(t); // the drain of this turn's flush
    }
    (refusals, repairs, wakes)
}

/// At a call rate (β ≈ 0.58: cwnd 13 563 B, srtt 100 ms, one source per 27 ms) every
/// first send leaves B = 1 ≥ β with no refusal. Today's owner republishes once per
/// datagram, so the next source finds B = 0: no refusal, all 250 repairs. F1 on the last
/// look keeps that exactly. F1 armed only by a refusal lets every next source read the
/// stale B, be refused, latch spare = 0 and lose its repair: the reason F1 reads the look.
#[test]
fn f1_keeps_repair_at_beta_below_one_with_no_inbound_traffic() {
    let today = owner_model(Arm::Always, 13_563, 100_000, 27_000, 1000);
    assert_eq!((today.0, today.1), (0, 250), "today: {today:?}");
    assert!((990..=1000).contains(&today.2), "one wake per datagram: {today:?}");
    let f1 = owner_model(Arm::LastLook, 13_563, 100_000, 27_000, 1000);
    assert_eq!(f1, today, "F1 (last look) takes today's decisions and wakes");
    let draft = owner_model(Arm::Refusal, 13_563, 100_000, 27_000, 1000);
    assert!(draft.0 >= 990 && draft.1 <= 10, "the refusal-armed draft refuses and cuts repair: {draft:?}");
}

/// An open gate (β ≈ 53.8: c2 leg 1, B ≤ 1) never arms the owner under F1, where today's
/// owner wakes once per datagram: the server's window sender and paths with headroom.
#[test]
fn f1_an_open_gate_never_wakes_the_owner() {
    let today = owner_model(Arm::Always, 280_000, 22_000, 5_000, 1000);
    let f1 = owner_model(Arm::LastLook, 280_000, 22_000, 5_000, 1000);
    assert_eq!((today.0, today.1), (0, 250));
    assert!(today.2 >= 990, "today wakes per datagram: {today:?}");
    assert_eq!(f1, (0, 250, 0), "F1: same decisions, no wake");
}

/// A gate closed by a stale view reopens with no inbound traffic under F1 too: the
/// producer's look wants the timer, the nudge arms it, and the reopen stays within
/// the default rule's 2.2 ms (poll phase 0..1 ms, both timers 1 ms).
#[test]
fn f1_reopens_without_inbound_traffic_within_2_2_ms() {
    for phase in [0, 250, 500, 750, 999] {
        let t = reopen_us_f1(phase);
        assert!(t.is_some_and(|t| t <= 2200), "poll phase {phase}: reopened at {t:?} µs");
    }
}

/// `reopen_us` with F1's arming: the owner is armed only after a producer look found
/// the path closed (the look's nudge wakes it at once).
fn reopen_us_f1(poll_phase: i64) -> Option<i64> {
    let mut g = lg();
    let (staged, handed) = (1100u64, 1100u64);
    let (mut view_tx, mut last_full, mut next_poll) = (1000u64, -500i64, poll_phase);
    let mut wanted = false;
    let mut t = 0i64;
    while t < 100_000 {
        let true_tx = if t >= 200 { 1100 } else { 1000 };
        if t >= last_full + 1000 && owner_republishes(super::hoff_gate::owner_armed(true, wanted), handed, 0, view_tx) {
            view_tx = true_tx;
            last_full = t;
        }
        if t >= next_poll {
            let i = PathIn { staged, staged_bytes: staged * S, tx: view_tx, cwnd: 280_000, qwin: 280_000, srtt_us: 22_000, ..Default::default() };
            let paused = g.begin_turn(t as u64, true, false, &[(0, i)]);
            if !paused {
                return Some(t);
            }
            g.last_look(&[(0, i)]);
            wanted = g.wanted(0);
            next_poll = t + 1000;
        }
        t += 10;
    }
    None
}

/// Wiring: the arm, the sender's look and nudge, the owner's rule and the command.
#[test]
fn f1_is_wired_behind_its_arm() {
    let gates = flat(include_str!("../gates.rs"));
    assert!(gates.contains("hoff_timer_wanted:env_flag(\"RWM_HOFF_TIMER_WANTED\",false),"));
    let p = flat(include_str!("sender_policy.rs"));
    assert!(p.contains("hoff_timer_wanted:gates.hoff_timer_wanted,"));
    let m = flat(include_str!("mod.rs"));
    assert!(m.contains("hg.set_timer_wanted(pol.hoff_timer_wanted);"));
    assert!(m.contains("hg.end_turn_live();//F1:waketheownerswhoserepublishtimerthisturn'slastlookwants.for&pinhg.nudges(){transport.nudge(&mutst.tx,p);}}transport.flush(&mutst.tx).await;"));
    let g = flat(include_str!("hoff_gate.rs"));
    assert!(g.contains("ifself.timer_wanted{self.last_look(&ins);"));
    assert!(g.contains("ifv.hoff.wanted.load(Relaxed)!=w{v.hoff.wanted.store(w,Relaxed);ifw{self.nudges.push(*id);"), "the nudge follows the view's flag (a reconnected path's fresh view)");
    assert!(g.contains("letmutins=ifself.gauges{self.read_all()}else{self.read_decisions()};"), "F1 alone reads the decision's inputs at the end");
    let o = flat(include_str!("../transport/io_owner.rs"));
    assert!(o.contains("lettimer_wanted=crate::gates::get().hoff_timer_wanted;"));
    assert!(o.contains("crate::net::hoff_gate::owner_armed(timer_wanted,view.hoff.wanted.load(Relaxed))&&!gen_lost,"), "one composed arming condition: the F1 arm and a lost generation (C1)");
    assert!(o.contains("IoCmd::Nudge=>dirty=true,"), "a nudge publishes a stale view before the timer arms");
    assert!(o.contains("ifstd::mem::take(&muts.nudge)&&s.data.is_empty()&&s.ctrl.is_empty(){let_=s.io.tx.send(IoCmd::Nudge).await;}"));
}

// ── gate-cpu: host micro-bench (run with `--ignored --nocapture`; asserts nothing) ──

/// Host ns for the gate's per-turn and per-send work with the gauges on and off,
/// and for a producer counter add with a writer on the same cache line or not.
/// A second thread stands in for quinn's driver and the owner, writing the
/// view's counters the way they do in vivo. The figures price the gate-cpu items;
/// they are not a VM measurement.
#[test]
#[ignore]
fn gate_cpu_host_bench() {
    use crate::transport::io_owner::PathView;
    use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::Relaxed};
    let views: Vec<(u32, Arc<PathView>)> = (0..2u32).map(|id| (id, PathView::new(id, "client"))).collect();
    for (_, v) in &views {
        v.hoff.qwin.store(280_000, Relaxed);
        v.hoff.staged.store(1000, Relaxed);
        v.hoff.staged_bytes.store(1000 * S, Relaxed);
    }
    let stop = Arc::new(AtomicBool::new(false));
    let writer = {
        let (views, stop) = (views.clone(), stop.clone());
        std::thread::spawn(move || {
            let mut k = 0u64;
            while !stop.load(Relaxed) {
                for (_, v) in &views {
                    let h = &v.hoff;
                    h.qsent.fetch_add(1233, Relaxed);
                    h.qacked.fetch_add(1233, Relaxed);
                    h.handed.fetch_add(1, Relaxed);
                    if k % 16 == 0 {
                        h.qwin.store(280_000 + k % 1000, Relaxed);
                        h.end_acks.fetch_add(1, Relaxed);
                    }
                }
                k += 1;
            }
        })
    };
    let n = 400_000u64;
    let time = |f: &mut dyn FnMut(u64)| {
        let t = std::time::Instant::now();
        for k in 0..n {
            f(k);
        }
        t.elapsed().as_nanos() as f64 / n as f64
    };
    let mut turn = |gauges: bool| {
        let mut g = lg();
        g.set_gauges(gauges);
        time(&mut |k| {
            let ins: Vec<(u32, PathIn)> = views
                .iter()
                .map(|(id, v)| (*id, if gauges { HoffGauge::read(v) } else { HoffGauge::read_decision(v) }))
                .collect();
            std::hint::black_box(g.begin_turn(1000 * (k + 1), true, false, &ins));
            if gauges {
                let ins: Vec<(u32, PathIn)> = views.iter().map(|(id, v)| (*id, HoffGauge::read(v))).collect();
                for (_, v) in &views {
                    std::hint::black_box(v.hoff.own_gap_max_us.swap(0, Relaxed));
                }
                g.end_turn(&ins);
            }
        })
    };
    let (turn_on, turn_off) = (turn(true), turn(false));
    let mut g = lg();
    let ins: Vec<(u32, PathIn)> = views.iter().map(|(id, v)| (*id, HoffGauge::read_decision(v))).collect();
    g.begin_turn(1000, true, false, &ins);
    let per_send_vec = time(&mut |_| {
        let ins: Vec<(u32, PathIn)> = views.iter().map(|(id, v)| (*id, HoffGauge::read_decision(v))).collect();
        std::hint::black_box(g.check(true, &ins));
        let open = g.granted();
        std::hint::black_box([0u32, 1].iter().filter(|id| open.contains(id)).count());
    });
    let per_send_set = time(&mut |_| {
        let ins: Vec<(u32, PathIn)> = views.iter().map(|(id, v)| (*id, HoffGauge::read_decision(v))).collect();
        std::hint::black_box(g.check(true, &ins));
        std::hint::black_box([0u32, 1].iter().filter(|id| g.is_granted(**id)).count());
    });
    stop.store(true, Relaxed);
    writer.join().unwrap();
    // False sharing: a producer add with a writer on the same 64-byte line, or 128 bytes away.
    #[repr(C, align(128))]
    struct Lines([AtomicU64; 32]);
    let lines = Arc::new(Lines(std::array::from_fn(|_| AtomicU64::new(0))));
    let mut add_with_writer_at = |j: usize| {
        let stop = Arc::new(AtomicBool::new(false));
        let w = {
            let (lines, stop) = (lines.clone(), stop.clone());
            std::thread::spawn(move || {
                while !stop.load(Relaxed) {
                    lines.0[j].fetch_add(1, Relaxed);
                }
            })
        };
        let ns = time(&mut |_| {
            lines.0[0].fetch_add(1, Relaxed);
            lines.0[1].fetch_add(1233, Relaxed);
        });
        stop.store(true, Relaxed);
        w.join().unwrap();
        ns
    };
    let (shared, apart) = (add_with_writer_at(3), add_with_writer_at(16));
    println!(
        "GATECPU-BENCH turn(2 paths) gauges on {turn_on:.0} ns, off {turn_off:.0} ns; \
         send check+granted() {per_send_vec:.0} ns, check+is_granted {per_send_set:.0} ns; \
         producer staged+bytes adds with a writer on the line {shared:.1} ns, 128 B away {apart:.1} ns"
    );
}

/// The sort-based p99 `Roll::p99_s` replaced (nearest rank over the window's samples).
fn p99_by_sort(samples: &[(u64, u32)], now_us: u64) -> Option<f64> {
    let mut v: Vec<u32> = samples.iter().filter(|(t, _)| t + 1_000_000 >= now_us).map(|(_, x)| *x).collect();
    if v.is_empty() {
        return None;
    }
    v.sort_unstable();
    let i = ((v.len() as f64 * 0.99).ceil() as usize).clamp(1, v.len()) - 1;
    Some(v[i] as f64 / 1e6)
}

/// A xorshift stream (no dependency, fixed seed).
fn xorshift(s: &mut u64) -> u64 {
    *s ^= *s << 13;
    *s ^= *s >> 7;
    *s ^= *s << 17;
    *s
}

/// `Roll::p99_s` (selection) returns exactly the value the sort-based rule gave, over
/// random sizes, duplicate-heavy and wide value ranges, window expiry and silence
/// (an empty window holds the last estimate).
#[test]
fn roll_p99_equals_the_sort_based_value() {
    let mut rng = 0x9E37_79B9_7F4A_7C15u64;
    for round in 0..300u64 {
        let mut roll = Roll::default();
        let mut all: Vec<(u64, u32)> = Vec::new();
        let (mut now, mut held) = (0u64, None);
        for _step in 0..6 {
            let n = 1 + (xorshift(&mut rng) % 400) as usize;
            let range = [3u64, 50, 5_000, u32::MAX as u64][(round % 4) as usize];
            for _ in 0..n {
                now += xorshift(&mut rng) % 4_000;
                let v = xorshift(&mut rng) % range;
                roll.push(now, v);
                all.push((now, v as u32));
            }
            // a gap that sometimes empties the window
            now += xorshift(&mut rng) % 1_600_000;
            let got = roll.p99_s(now);
            held = p99_by_sort(&all, now).or(held);
            assert_eq!(got, held, "round {round} now {now} n {}", all.len());
        }
    }
    assert_eq!(Roll::default().p99_s(5), None, "no sample yet");
}

/// Host ns of one refresh's p99 over a full window: the sort it replaced against the
/// selection (run with `--ignored --nocapture`; asserts nothing).
#[test]
#[ignore]
fn roll_p99_host_bench() {
    let mut rng = 0x2545_F491_4F6C_DD1Du64;
    for n in [256usize, 4096, 16_384] {
        let mut roll = Roll::default();
        let mut all: Vec<(u64, u32)> = Vec::new();
        for k in 0..n as u64 {
            let v = xorshift(&mut rng) % 20_000;
            roll.push(k * 50, v);
            all.push((k * 50, v as u32));
        }
        let now = n as u64 * 50;
        let reps = 2000u32;
        let t = std::time::Instant::now();
        for _ in 0..reps {
            std::hint::black_box(p99_by_sort(std::hint::black_box(&all), now));
        }
        let sort_ns = t.elapsed().as_nanos() as f64 / reps as f64;
        let t = std::time::Instant::now();
        for _ in 0..reps {
            std::hint::black_box(roll.p99_s(std::hint::black_box(now)));
        }
        let sel_ns = t.elapsed().as_nanos() as f64 / reps as f64;
        println!("ROLLP99-BENCH n={n} sort(old, with its per-call Vec) {sort_ns:.0} ns, select_nth {sel_ns:.0} ns");
    }
}

// ── gate-cpu round 2: F2, the deadline follows the last publish ─────────────

/// The owner's timer alone, in virtual µs, while it holds unsent data for the whole
/// horizon. Activity (an inbound batch) reaches the owner every `act` µs (0: none)
/// and publishes when the snapshot is ≥ 1 ms old; it is served before a timer due in
/// the same µs. The timer fires `lat` µs after its deadline (tokio's ms wheel). Returns
/// (wakes, idle wakes, τ̂_o samples, the largest view age at a fire or a decision read).
fn owner_timer_model(follow: bool, act: i64, lat: i64, horizon: i64) -> (u64, u64, Vec<i64>, i64) {
    use super::hoff_gate::{publish_rearms, timer_wait_origin};
    let (mut last_full, mut armed): (i64, Option<(i64, i64)>) = (0, None);
    let (mut wakes, mut idle, mut waits, mut age_max) = (0u64, 0u64, Vec::new(), 0i64);
    // one owner poll at `t`: `dirty` = it did I/O; the timer branch sets `fired`
    let mut poll = |t: i64, fired: Option<(i64, i64)>, last_full: &mut i64, armed: &mut Option<(i64, i64)>| {
        if let Some((t0, _)) = fired {
            wakes += 1;
            waits.push(t - timer_wait_origin(follow, t0, *last_full));
        }
        let full = t - *last_full >= 1000;
        if fired.is_some() && !full {
            idle += 1;
        }
        if full {
            *last_full = t;
        }
        if publish_rearms(follow, full) {
            *armed = None;
        }
        if armed.is_none() && owner_republishes(true, 1, 0, 0) {
            *armed = Some((t, *last_full + 1000));
        }
    };
    poll(0, None, &mut last_full, &mut armed);
    for t in 1..=horizon {
        if act > 0 && t % act == 0 {
            poll(t, None, &mut last_full, &mut armed);
        }
        if let Some((t0, dl)) = armed {
            if t >= dl + lat {
                age_max = age_max.max(t - last_full);
                armed = None;
                poll(t, Some((t0, dl)), &mut last_full, &mut armed);
            }
        }
        age_max = age_max.max((t - last_full).min(1000 + lat));
    }
    (wakes, idle, waits, age_max)
}

/// Today's deadline is set at arming, so an activity publish that lands between the
/// deadline and the late fire leaves a wake that publishes nothing (68v: about a third
/// of wakes). F2 re-arms from every full publish: no idle wake, never fewer publishes,
/// and the view is never older at a fire than today's bound (1 ms + the timer's lateness).
#[test]
fn f2_removes_idle_wakes_and_keeps_the_staleness_bound() {
    for (act, lat) in [(700i64, 1000i64), (300, 2000), (1100, 1500), (250, 970)] {
        let today = owner_timer_model(false, act, lat, 200_000);
        let f2 = owner_timer_model(true, act, lat, 200_000);
        assert!(today.1 > 0, "act {act} lat {lat}: the model shows today's idle wakes: {:?}", (today.0, today.1));
        assert_eq!(f2.1, 0, "act {act} lat {lat}: F2 left idle wakes ({} of {})", f2.1, f2.0);
        assert!(f2.0 + today.1 <= today.0, "act {act} lat {lat}: F2 wakes {} against today's {} less {} idle", f2.0, today.0, today.1);
        assert!(f2.3 <= 1000 + lat && today.3 <= 1000 + lat, "act {act} lat {lat}: view age {} / {}", today.3, f2.3);
        assert!(f2.2.iter().all(|w| *w >= 1000 + lat), "F2 times τ̂_o from the last publish: {:?}", &f2.2[..f2.2.len().min(5)]);
    }
}

/// With no inbound traffic (the reopen case of §6.8) F2 is today's timer exactly:
/// the same wakes and the same τ̂_o samples.
#[test]
fn f2_is_todays_timer_without_inbound_traffic() {
    let today = owner_timer_model(false, 0, 1970, 100_000);
    let f2 = owner_timer_model(true, 0, 1970, 100_000);
    assert_eq!(today, f2);
    assert!(today.0 > 30 && today.1 == 0 && today.2.iter().all(|w| *w == 2970), "{:?}", (today.0, today.1));
}

/// The rule's two pure parts.
#[test]
fn f2_rearms_on_a_full_publish_and_times_from_it() {
    use super::hoff_gate::{publish_rearms, timer_wait_origin};
    assert!(publish_rearms(true, true));
    assert!(!publish_rearms(true, false) && !publish_rearms(false, true) && !publish_rearms(false, false));
    assert_eq!((timer_wait_origin(false, 7, 3), timer_wait_origin(true, 7, 3)), (7, 3));
}

/// Wiring: the arm and the owner's two uses.
#[test]
fn f2_is_wired_behind_its_arm() {
    let gates = flat(include_str!("../gates.rs"));
    assert!(gates.contains("hoff_timer_follow:env_flag(\"RWM_HOFF_TIMER_FOLLOW\",false),"));
    let o = flat(include_str!("../transport/io_owner.rs"));
    assert!(o.contains("lettimer_follow=crate::gates::get().hoff_timer_follow;"));
    assert!(o.contains("letsince=crate::net::hoff_gate::timer_wait_origin(timer_follow,t0,last_full);view.hoff.timer_wait.record(since.clock_elapsed()"));
    assert!(o.contains("ifcrate::net::hoff_gate::publish_rearms(timer_follow,full){republish=None;"));
}

// ── gate-cpu round 2: bind gauges for τ̂_o's floor and F1's unarmed refusals ──

/// `tau_o_floor_bind`: the share of turns whose τ̂_o sat at its 1 ms floor (no sample
/// counts as the floor).
#[test]
fn tau_o_floor_bind_is_the_share_of_turns_at_the_floor() {
    use super::hoff_gate::tau_o_at_floor;
    assert!(tau_o_at_floor(None) && tau_o_at_floor(Some(0.001)) && !tau_o_at_floor(Some(0.00105)));
    let ins = [(0u32, pin(10, 280_000, 22_000))];
    let mut cold = HandoffGate::new(true);
    cold.fix_terms(COLD);
    let mut warm = lg();
    for k in 1..=4u64 {
        cold.begin_turn(1000 * k, true, false, &ins);
        warm.begin_turn(1000 * k, true, false, &ins);
    }
    assert_eq!(cold.take_row(0).unwrap().tau_o_floor_bind, 1.0);
    assert_eq!(warm.take_row(0).unwrap().tau_o_floor_bind, 0.0);
    let mut g = lg();
    g.begin_turn(1000, true, false, &ins);
    let mut gauge = HoffGauge::new(0);
    gauge.turn(1000, true, false, &ins);
    let l = gauge.line_gated(300_000, 0, false, Some(&mut g));
    assert!(l.contains(" tau_o_floor_bind=0.000") && !l.contains("unarmed_ref"), "{l}");
}

/// `tau_p_age` / `tau_o_age`: how long ago the held p99 was last recomputed (a window with
/// samples), printed at the end of the gate-on line; `-` before a sample; absent gate off.
/// Reported only: the held value itself is unchanged by it.
#[test]
fn held_term_ages_are_reported_at_the_end_of_the_line() {
    let ins = [(0u32, pin(10, 280_000, 22_000))];
    let mut g = HandoffGate::new(true);
    g.begin_turn(1_000, true, false, &ins);
    assert_eq!(g.tau_p_age_us(), None, "no sample yet");
    g.paused_wait(2_000, 2_000);
    g.begin_turn(30_000, true, false, &ins); // refresh: the window holds the sample
    assert_eq!(g.tau_p_age_us(), Some(0));
    g.begin_turn(1_500_000, true, false, &ins); // the sample expired: held through silence, ageing
    assert_eq!(g.tau_p_age_us(), Some(1_470_000));
    let mut gauge = HoffGauge::new(0);
    gauge.turn(1_500_000, true, false, &ins);
    let l = gauge.line_gated(1_600_000, 0, false, Some(&mut g));
    assert!(l.ends_with(" tau_p_age=1470.0 tau_o_age=-"), "{l}");
    let mut off = HoffGauge::new(0);
    off.turn(1_000, true, false, &ins);
    assert!(!off.line_gated(300_000, 0, false, None).contains("_age="));
}

/// `unarmed_ref` (F1 only): a turn that begins refused on a path whose last look had
/// found it open, so the owner's timer was not armed for it (β fell between looks).
/// A refusal mid-turn, after the turn's own staging, is not one.
#[test]
fn unarmed_refusals_count_a_refusal_after_an_open_look() {
    let mut g = lg();
    g.set_timer_wanted(true);
    let open = [(0u32, pin(40, 280_000, 22_000))]; // β ≈ 53.8: open
    let shrunk = [(0u32, pin(40, 180_000, 22_000))]; // β ≈ 34.6: the same B is closed
    g.begin_turn(1000, true, false, &open);
    g.last_look(&open);
    assert!(g.begin_turn(2000, true, false, &shrunk), "β fell: the turn is refused");
    assert!(!g.check(true, &shrunk));
    g.last_look(&shrunk);
    assert!(g.begin_turn(3000, true, false, &shrunk), "refused again, now with the timer armed");
    let r = g.take_row(0).unwrap();
    assert_eq!(r.unarmed_ref, Some(1), "{r:?}");
    let mut mid = lg();
    mid.set_timer_wanted(true);
    mid.begin_turn(1000, true, false, &open);
    mid.last_look(&open);
    assert!(!mid.begin_turn(2000, true, false, &open));
    assert!(!mid.check(true, &[(0u32, pin(60, 280_000, 22_000))]), "the turn's own staging closes it");
    assert_eq!(mid.take_row(0).unwrap().unarmed_ref, Some(0));
    let mut off = lg();
    off.begin_turn(1000, true, false, &shrunk);
    assert_eq!(off.take_row(0).unwrap().unarmed_ref, None, "F1 off: not printed");
}

// ── F1 review (B1): bursts of first sends per turn ──────────────────────────

/// The review's model (`owner_model` with `burst` first sends per turn, no inbound
/// traffic): one producer, one path, β = R·L/s at L = 4.2 ms; quinn transmits each
/// datagram 100 µs after the owner hands it; the owner publishes at a drain when its
/// snapshot is ≥ 1 ms old, so that publish reads `tx` short by the batch it just handed.
/// `look`: None = today's owner (armed while it holds unsent data); Some(false) = F1's
/// first look (B ≥ β); Some(true) = F1 as built (B + n ≥ β, n = this turn's staging).
/// Returns (refusals, repairs at r = 0.25, owner wakes).
fn burst_model(look: Option<bool>, cwnd: u64, srtt_us: u64, gap: i64, burst: u64, turns: u64) -> (u64, u64, u64) {
    let mut g = HandoffGate::new(true);
    g.fix_terms(Terms { tau_o: Some(0.0021), l_o: 0.0, tau_p: Some(0.0021), l_p: 0.0 });
    g.set_timer_wanted(look.is_some());
    let (mut staged, mut handed) = (1000u64, 1000u64);
    let mut sent_at: Vec<i64> = Vec::new();
    let (mut view_tx, mut last_full, mut timer): (u64, i64, Option<i64>) = (1000, -10_000, None);
    let (mut refusals, mut repairs, mut wakes, mut debt) = (0u64, 0u64, 0u64, 0.0f64);
    let read = |staged: u64, tx: u64| [(0u32, PathIn { staged, staged_bytes: staged * S, tx, cwnd, qwin: cwnd, srtt_us, ..Default::default() })];
    let mut t = 0i64;
    for k in 0..turns {
        t = t.max(gap * (k as i64 + 1));
        let mut left = burst;
        while left > 0 {
            // the owner's timer, then the turn
            while let Some(dl) = timer.filter(|dl| *dl <= t) {
                timer = None;
                wakes += 1;
                let _ = dl;
                if dl - last_full >= 1000 {
                    view_tx = 1000 + sent_at.iter().filter(|s| **s <= dl).count() as u64;
                    last_full = dl;
                }
                let armed = super::hoff_gate::owner_armed(look.is_some(), g.wanted(0));
                if owner_republishes(armed, handed, 0, view_tx) {
                    timer = Some((last_full + 1000).max(dl));
                }
            }
            let mut n = 0u64;
            let paused = g.begin_turn(t as u64, true, false, &read(staged, view_tx));
            if !paused {
                while left > 0 && g.check(true, &read(staged, view_tx)) {
                    g.note_first_send(0);
                    debt += r_eff(0.25, g.spare_all());
                    while debt >= 1.0 {
                        debt -= 1.0;
                        repairs += 1;
                    }
                    staged += 1;
                    left -= 1;
                    n += 1;
                }
            }
            if left > 0 {
                refusals += 1;
            }
            match look {
                Some(true) => g.last_look(&read(staged, view_tx)),
                Some(false) => {
                    // the first look's rule: B ≥ β, no forecast
                    let i = read(staged, view_tx)[0].1;
                    g.set_wanted(0, !admits(i.backlog(), g.beta(0, &i)));
                }
                None => {}
            }
            handed += n;
            sent_at.extend(std::iter::repeat_n(t + 100, n as usize));
            if t - last_full >= 1000 {
                view_tx = 1000 + sent_at.iter().filter(|s| **s <= t).count() as u64;
                last_full = t;
            }
            if timer.is_none() && owner_republishes(super::hoff_gate::owner_armed(look.is_some(), g.wanted(0)), handed, 0, view_tx) {
                timer = Some((last_full + 1000).max(t));
            }
            if left > 0 {
                t += 2200;
            }
        }
    }
    (refusals, repairs, wakes)
}

/// B1: with bursts the first look (B ≥ β) let the post-drain publish's short `tx`
/// stand on an open path, and the next burst crossed β on a stale view: refusals and
/// lost repair where today's owner has none. F1 as built (B + n ≥ β) takes today's
/// decisions while the next turn stages no more than the last; wakes never rise.
#[test]
fn f1_bursts_take_todays_decisions_when_the_look_forecasts_the_next_turn() {
    let today = burst_model(None, 280_000, 22_000, 5_000, 30, 500);
    let first = burst_model(Some(false), 280_000, 22_000, 5_000, 30, 500);
    assert!(first.0 > today.0 && first.1 < today.1, "the review's case (burst 30, β ≈ 53.8): today {today:?}, first look {first:?}");
    for (cwnd, srtt, gap, burst) in [
        (280_000u64, 22_000u64, 5_000i64, 1u64),
        (280_000, 22_000, 5_000, 20),
        (280_000, 22_000, 5_000, 30),
        (280_000, 22_000, 5_000, 45),
        (280_000, 22_000, 20_000, 45),
        (13_563, 100_000, 27_000, 1),
    ] {
        let today = burst_model(None, cwnd, srtt, gap, burst, 400);
        let f1 = burst_model(Some(true), cwnd, srtt, gap, burst, 400);
        assert_eq!((f1.0, f1.1), (today.0, today.1), "cwnd {cwnd} burst {burst} gap {gap}: today {today:?}, F1 {f1:?}");
        assert!(f1.2 <= today.2, "cwnd {cwnd} burst {burst}: wakes {} > {}", f1.2, today.2);
    }
}

// ── the full reading (paper §6.8, gauge only) ───────────────────────────────

/// The latch reads the queue, not the turn: set by a refusal, held while B > 0,
/// cleared by a reading of B = 0. One send per turn and three per turn give
/// the same share; a store-full turn refuses nothing and sets nothing.
#[test]
fn the_full_reading_follows_the_queue_not_the_turn() {
    const W: u64 = 280_000;
    const R: u64 = 22_000;
    // Three sends per turn, each after a mid-turn check.
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1); // β = 53.83
    assert!(g.begin_turn(1_000, true, false, &[(0, pin(54, W, R))]), "B ≥ β with a send waiting: refused");
    g.end_turn(&[(0, pin(54, W, R))]);
    assert!(!g.begin_turn(2_000, true, false, &[(0, pin(30, W, R))]));
    for b in [30, 31, 32] {
        assert!(g.check(true, &[(0, pin(b, W, R))]));
        g.note_first_send(0);
    }
    g.end_turn(&[(0, pin(33, W, R))]);
    assert!(!g.begin_turn(3_000, true, false, &[(0, pin(0, W, R))]), "drained: open");
    g.note_first_send(0);
    let a = g.take_row(0).unwrap();
    assert_eq!(a.full_share, 0.75, "3 of 4 first sends inside the busy period that held a refusal");
    assert_eq!(a.full_time, 0.5, "(1, 2] ms full, (2, 3] ms drained");

    // The same queue, one send per turn.
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    assert!(g.begin_turn(1_000, true, false, &[(0, pin(54, W, R))]));
    for (t, b) in [(2_000, 30), (2_300, 31), (2_600, 32)] {
        assert!(!g.begin_turn(t, true, false, &[(0, pin(b, W, R))]));
        g.note_first_send(0);
    }
    assert!(!g.begin_turn(3_000, true, false, &[(0, pin(0, W, R))]));
    g.note_first_send(0);
    let b = g.take_row(0).unwrap();
    assert_eq!(b.full_share, a.full_share, "one send per turn reads as three");
    // Time is read at turn tops, so a drain is placed at the reading that sees
    // it: here (2.6, 3] ms, against (2, 3] above. The resolution is the
    // reading spacing; the per-send share carries no such term.
    assert_eq!(b.full_time, 0.8);

    // A store-full turn: no first send waits for the path, so nothing is set.
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    g.begin_turn(1_000, true, true, &[(0, pin(54, W, R))]);
    g.begin_turn(2_000, true, false, &[(0, pin(30, W, R))]);
    g.note_first_send(0);
    assert_eq!(g.take_row(0).unwrap().full_share, 0.0);
    // Gauges off: nothing is counted.
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    g.set_gauges(false);
    g.begin_turn(1_000, true, false, &[(0, pin(54, W, R))]);
    g.begin_turn(2_000, true, false, &[(0, pin(30, W, R))]);
    g.note_first_send(0);
    assert_eq!(g.take_row(0).unwrap().full_share, 0.0);
}

/// N = 2: the latch is per path. Path 0 refuses and stays full while its queue
/// holds; path 1, open with a queue, is not full until it refuses.
#[test]
fn the_full_reading_is_per_path_at_n_2() {
    const W: u64 = 280_000;
    const R: u64 = 22_000;
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    // Path 0 closed (54 ≥ β), path 1 open: the turn proceeds, path 0 refused.
    assert!(!g.begin_turn(1_000, true, false, &[(0, pin(54, W, R)), (1, pin(20, W, R))]));
    g.note_first_send(1);
    assert!(!g.begin_turn(2_000, true, false, &[(0, pin(40, W, R)), (1, pin(54, W, R))]));
    g.note_first_send(0); // path 0: full (queue held since its refusal)
    assert!(!g.begin_turn(3_000, true, false, &[(0, pin(0, W, R)), (1, pin(40, W, R))]));
    g.note_first_send(0); // path 0 drained: not full
    g.note_first_send(1); // path 1 refused at 2 ms and held: full
    let (p0, p1) = (g.take_row(0).unwrap(), g.take_row(1).unwrap());
    assert_eq!(p0.full_share, 0.5, "{}", p0.full_share);
    assert_eq!(p1.full_share, 0.5, "{}", p1.full_share);
}

/// T8 (ADR-0092): L-hat is not circular. The interval reads `L̂ = terms(id).l_s()` from the hand-off
/// histograms; the intake law reads L̂ and never writes it. With fixed terms, `l_s()` is the same before an
/// intake that holds nothing and after one that held and signalled on 3 000 stamped packets.
#[tokio::test(start_paused = true)]
async fn lhat_is_not_circular_through_the_intake_law() {
    let mut g = HandoffGate::new(true);
    g.fix_terms(LEG1);
    let before = g.terms(0).l_s();
    let (mut tun, feed, _mem) = crate::tun::TunInterface::memory_stack(1500);
    tun.set_intake_law(Some(5_000), 100_000);
    let mut pkt = vec![0u8; 1_000];
    pkt[0] = 0x45;
    let pkt = bytes::Bytes::from(pkt);
    for _ in 0..3_000 {
        assert!(feed.send(pkt.clone()));
    }
    // Hold them past the target, then read one per virtual ms: the law signals while L̂'s terms are untouched.
    tokio::time::sleep(std::time::Duration::from_millis(20)).await;
    let mut got = 0;
    for _ in 0..3_000 {
        tokio::time::sleep(std::time::Duration::from_millis(1)).await;
        got += tun.try_read_packet().is_some() as u32;
    }
    assert!(got < 3_000, "the law never signalled (read {got} of 3000)");
    assert_eq!(g.terms(0).l_s(), before, "L̂ moved with the intake's signals");
}
