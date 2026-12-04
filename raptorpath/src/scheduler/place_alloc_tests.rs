//! Status §41 host gate, kept after the wire base became the shipped law
//! (status §41b): `place_costs` allocates nothing beyond its one result `Vec`
//! (the wire base, its gauges and the ref-floor witness are all stack/`Cell`),
//! and its cost is measured in ns (reported, `#[ignore]`).
//!
//! The counter is thread-local so concurrent unit tests cannot add noise.

use super::*;
use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

struct Counting;
thread_local! {
    static ALLOCS: Cell<u64> = const { Cell::new(0) };
}
fn bump() {
    // `try_with`: allocation during thread teardown must not panic.
    let _ = ALLOCS.try_with(|c| c.set(c.get() + 1));
}
unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        bump();
        unsafe { System.alloc(l) }
    }
    unsafe fn alloc_zeroed(&self, l: Layout) -> *mut u8 {
        bump();
        unsafe { System.alloc_zeroed(l) }
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        bump();
        unsafe { System.realloc(p, l, n) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
}
#[global_allocator]
static GLOBAL: Counting = Counting;

fn allocs() -> u64 {
    ALLOCS.with(|c| c.get())
}

fn two_leg() -> Scheduler {
    let mut sched = Scheduler::new_with_hint(Arc::new(MockClock::new()), ProtocolHint::Auto);
    for (id, s_ms, wire_ms) in [(0, 20.0, 18.0), (1, 60.0, 55.0)] {
        sched.add_path(id);
        let p = sched.path_mut(id).unwrap();
        for _ in 0..80 {
            p.record_rtt_sample(Duration::from_secs_f64(s_ms * 1e-3));
        }
        p.set_wire_rtt(Duration::from_secs_f64(wire_ms * 1e-3));
        p.cwnd = 100;
    }
    sched
}

/// Heap blocks allocated by one `place_costs` call (after a warm-up call).
fn allocs_of_one_call(sched: &Scheduler) -> u64 {
    let _ = sched.place_costs(false, &[]);
    let a0 = allocs();
    let out = sched.place_costs(false, &[]);
    let n = allocs() - a0;
    assert_eq!(out.len(), 2);
    n
}

#[test]
fn place_costs_allocates_exactly_its_result_vec() {
    // 0 extra heap blocks beyond the result `Vec`, with the wire base live.
    assert_eq!(allocs_of_one_call(&two_leg()), 1, "exactly the result Vec");
}

/// The softmax reuses the costs' `Vec`: a placement's only heap block is its
/// result, at both the plain and the restricted entry.
#[test]
fn place_probs_allocates_exactly_its_result_vec() {
    let sched = two_leg();
    let _ = sched.place_probs(false, &[]);
    let a0 = allocs();
    let probs = sched.place_probs(false, &[]);
    let n = allocs() - a0;
    assert_eq!(probs.len(), 2);
    assert!((probs.iter().map(|(_, p)| p).sum::<f64>() - 1.0).abs() < 1e-12);
    assert_eq!(n, 1, "the probabilities are the costs' Vec, not a second one");
}

/// T -> 0 still gives the argmin all the mass.
#[test]
fn probs_from_costs_at_zero_temperature_is_the_argmin() {
    let p = Scheduler::probs_from_costs(vec![(0, 2.0), (1, 1.0), (2, 3.0)], 0.0);
    assert_eq!(p, vec![(0, 0.0), (1, 1.0), (2, 0.0)]);
}

/// Median ns per `place_costs` call on a two-leg state.
///   cargo test --release -p raptorpath --lib place_costs_ns -- --ignored --nocapture
#[test]
#[ignore = "host micro-measurement: run explicitly, release build"]
fn place_costs_ns() {
    fn median_ns(sched: &Scheduler) -> f64 {
        // Windows' `Instant` ticks at 100 ns, so time batches and divide:
        // 2000 batches x 100 calls = 2*10^5 calls, median batch.
        const BATCHES: usize = 2000;
        const PER: usize = 100;
        let mut v = Vec::with_capacity(BATCHES);
        for _ in 0..BATCHES {
            let t = std::time::Instant::now();
            for _ in 0..PER {
                std::hint::black_box(sched.place_costs(false, &[]));
            }
            v.push(t.elapsed().as_nanos() as f64 / PER as f64);
        }
        v.sort_by(|a, b| a.partial_cmp(b).unwrap());
        v[BATCHES / 2]
    }
    println!("PLACE_COSTS_NS {:.0}", median_ns(&two_leg()));
}

/// The per-ack wire-RTT mirror step (id walk + transport read per leg).
#[test]
fn wire_mirror_step_allocates_nothing() {
    let mut sched = two_leg();
    let read = |id: PathId| Some(Duration::from_millis(10 + id as u64));
    sched.mirror_wire_rtts(read);
    let a0 = allocs();
    sched.mirror_wire_rtts(read);
    let n = allocs() - a0;
    assert_eq!(sched.path(1).unwrap().wire_rtt(), Some(Duration::from_millis(11)));
    assert_eq!(n, 0, "per-ack wire mirror must not allocate");
}

/// The per-symbol `[ETA]` stamp, steady state (leg already in the ETA map).
#[test]
fn stamp_placement_eta_allocates_nothing() {
    let mut sched = two_leg();
    let _ = sched.stamp_placement_eta(0, 1_000);
    let a0 = allocs();
    let us = sched.stamp_placement_eta(0, 2_000);
    let n = allocs() - a0;
    assert!(us > 0);
    assert_eq!(n, 0, "per-symbol ETA stamp must not allocate");
}
