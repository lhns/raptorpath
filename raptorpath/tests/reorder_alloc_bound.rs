//! Allocation bound for the reorder buffer's in-order fast path: a symbol
//! that arrives in order with nothing buffered is delivered without touching
//! the buffer, so a push costs exactly the one result `Vec`.
//!
//!   cargo test --release --test reorder_alloc_bound

use bytes::Bytes;
use raptorpath::net::reorder::ReorderBuffer;
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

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
fn in_order_push_allocates_only_the_result_vec() {
    for reliable in [false, true] {
        let mut rb = if reliable { ReorderBuffer::new_reliable() } else { ReorderBuffer::new(30, 500) };
        let t0 = Instant::now();
        let data: Vec<Bytes> = (0..1000).map(|_| Bytes::from_static(&[7u8; 8])).collect();
        // Warm up (first-use allocations of the buffer itself).
        let mut seq = 0u64;
        for d in data.iter().take(10) {
            assert_eq!(rb.push_with_time(seq, d.clone(), t0).len(), 1);
            seq += 1;
        }
        let a0 = ALLOCS.load(Ordering::Relaxed);
        for (i, d) in data.iter().enumerate() {
            let out = rb.push_with_time(seq, d.clone(), t0 + Duration::from_micros(i as u64));
            assert_eq!(out.len(), 1);
            seq += 1;
        }
        let per = (ALLOCS.load(Ordering::Relaxed) - a0) as f64 / data.len() as f64;
        println!("REORDER_ALLOC reliable={reliable} allocs/push={per:.3}");
        assert!(per <= 1.0, "in-order push allocated {per} per message (bound 1: the result Vec)");
    }
}
