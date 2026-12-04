//! `SuccGauge::abandon_below` allocates nothing when no open hole is below
//! the frontier (every advance under the reliable window): the early return
//! skips `BTreeMap::split_off`, which allocates tree nodes even then.
//!
//!   cargo test --release --test succ_alloc_bound

use raptorpath::net::succ::{HoleOutcome, SuccGauge};
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Instant;

struct Counting;
static ALLOCS: AtomicU64 = AtomicU64::new(0);

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Ordering::Relaxed);
        unsafe { System.alloc(l) }
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Ordering::Relaxed);
        unsafe { System.realloc(p, l, n) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
}

#[global_allocator]
static GLOBAL: Counting = Counting;

#[test]
fn abandon_below_allocates_nothing_when_all_holes_are_at_or_above_the_frontier() {
    let t = Instant::now();
    let mut g = SuccGauge::new(false, false, 0);
    g.observe_high_at(0, t, 0, 1_000);
    g.observe_high_at(300, t, 0, 2_000); // opens holes 1..=299
    assert_eq!(g.open_n(), 299);
    let a0 = ALLOCS.load(Ordering::Relaxed);
    for f in [0u64, 1, 1, 1] {
        assert!(g.abandon_below(f, t).is_empty());
    }
    let n = ALLOCS.load(Ordering::Relaxed) - a0;
    assert_eq!(n, 0, "abandon_below allocated {n} times with nothing below the frontier");
    assert_eq!(g.open_n(), 299, "nothing was abandoned");

    // Control: a frontier past a hole still abandons it (the sweep runs).
    let gone = g.abandon_below(50, t);
    assert_eq!(gone.len(), 49);
    assert!(gone.iter().all(|r| r.outcome == HoleOutcome::Abandoned));
    assert_eq!(g.open_n(), 250);
}
