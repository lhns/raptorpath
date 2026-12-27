//! Reorder buffer for the window-mode receiver.
//!
//! Holds out-of-order recovered symbols and delivers them in sequence order.
//! It never delivers past a hole by itself: a hole is recovered by NACK/repair
//! or passed by the sender's floor ([`ReorderBuffer::pass_below`], ADR-0098).

use bytes::Bytes;
use super::seq_ring::SeqRing;
use std::time::Instant;

/// Reorder buffer that holds out-of-order recovered symbols and delivers them
/// in sequence order.
///
/// Retain-until-acked (paper §5.1): the buffer never delivers past a hole, no
/// expiry and no capacity drain. Holes are recovered by NACK/repair (the
/// sender retains sent bytes in its ARQ store and retransmits until
/// delivered); memory stays bounded by that store's backpressure cap
/// (un-acked in flight <= RELIABLE_STORE_MAX), not by this buffer.
pub struct ReorderBuffer {
    /// Pending out-of-order entries: seq -> (data, buffered_at)
    pending: SeqRing<(Bytes, Instant)>,
    /// Next sequence to deliver in order
    next_deliver_seq: u64,
}

impl ReorderBuffer {
    pub fn new() -> Self {
        Self {
            pending: SeqRing::new(),
            next_deliver_seq: 0,
        }
    }

    /// Push a recovered symbol. Returns a contiguous prefix of deliverable
    /// entries as `(seq, data, buffered_at)`.
    ///
    /// `buffered_at` is the third element on every return path (`[LAT]`,
    /// `net/lat.rs`): the reorder wait is `t_deliver - buffered_at`, and the
    /// receiver cannot reconstruct it afterwards because the buffer is the
    /// only place that instant is held. A symbol that was never buffered —
    /// the in-order case, and the below-frontier late fill — reports the
    /// delivery instant itself, so its wait is exactly 0. Read by the gauge
    /// and by nothing else.
    pub fn push(&mut self, seq: u64, data: Bytes) -> Vec<(u64, Bytes, Instant)> {
        self.push_with_time(seq, data, crate::clock::now())
    }

    /// Push a recovered symbol with an explicit timestamp (for MockClock-driven tests).
    /// Returns a contiguous prefix of deliverable entries.
    pub fn push_with_time(
        &mut self,
        seq: u64,
        data: Bytes,
        now: Instant,
    ) -> Vec<(u64, Bytes, Instant)> {
        #[cfg(feature = "test-seams")]
        crate::test_seams::on_arrive(seq);
        if seq < self.next_deliver_seq {
            // The frontier has already passed this sequence (the sender's
            // floor gave up on the hole). Holding a late fill buys no
            // ordering. Deliver immediately.
            // Never buffered: `buffered_at = now` makes its wait exactly 0.
            return vec![(seq, data, now)];
        }
        if seq == self.next_deliver_seq && self.pending.is_empty() {
            // In-order with nothing buffered: deliver without touching the
            // buffer (`buffered_at = now`, wait exactly 0). Same result as
            // insert + drain_contiguous.
            self.next_deliver_seq += 1;
            #[cfg(feature = "test-seams")]
            crate::test_seams::on_frontier(self.next_deliver_seq, 0);
            return vec![(seq, data, now)];
        }
        self.pending.insert(seq, (data, now));

        let out = self.drain_contiguous();
        #[cfg(feature = "test-seams")]
        crate::test_seams::on_frontier(self.next_deliver_seq, self.pending.len());
        out
    }

    /// Drain the contiguous prefix starting from `next_deliver_seq`.
    pub fn drain_contiguous(&mut self) -> Vec<(u64, Bytes, Instant)> {
        let mut result = Vec::new();
        while let Some((data, at)) = self.pending.remove(&self.next_deliver_seq) {
            result.push((self.next_deliver_seq, data, at));
            self.next_deliver_seq += 1;
        }
        result
    }

    /// The sender's floor (ADR-0098): every seq below `floor` that is not here was given up. Deliver every
    /// held entry below it in seq order, raise the next-deliver seq to `max(current, floor)` and drain what is
    /// contiguous from there. Reads no retention bit: the sender decided. A floor at or below the frontier is a
    /// no-op; a later push of a seq below the floor is delivered at once (the late fill of `push`).
    pub fn pass_below(&mut self, floor: u64) -> Vec<(u64, Bytes, Instant)> {
        if floor <= self.next_deliver_seq {
            return Vec::new();
        }
        let to_deliver: Vec<u64> = self.pending.range(0, floor - 1).map(|(seq, _)| seq).collect();
        let mut result = Vec::with_capacity(to_deliver.len());
        for seq in to_deliver {
            if let Some((data, at)) = self.pending.remove(&seq) {
                result.push((seq, data, at));
            }
        }
        self.next_deliver_seq = floor;
        result.extend(self.drain_contiguous());
        result
    }

    /// Number of pending entries in the buffer.
    pub fn pending_count(&self) -> usize {
        self.pending.len()
    }

    /// The next sequence number expected for in-order delivery.
    pub fn next_deliver_seq(&self) -> u64 {
        self.next_deliver_seq
    }
}

impl Default for ReorderBuffer {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    fn b(x: u8) -> Bytes {
        Bytes::from(vec![x])
    }

    /// ADR-0098: the floor passes the holes below it, releases held entries in order, drains the contiguous
    /// run above it, and a late fill of a passed seq is delivered at once. At or below the frontier: no-op.
    #[test]
    fn pass_below_passes_holes_and_drains_contiguous() {
        let mut rb = ReorderBuffer::new();
        assert_eq!(rb.push(0, b(0)).len(), 1);
        // 1 and 3 lost; 2, 4, 5 and 8 held.
        for seq in [2u64, 4, 5, 8] {
            assert!(rb.push(seq, b(seq as u8)).is_empty());
        }
        // A floor at or below the frontier does nothing.
        assert!(rb.pass_below(1).is_empty());
        assert!(rb.pass_below(0).is_empty());
        assert_eq!(rb.next_deliver_seq(), 1);
        // Floor 4 (1 and 3 given up): 2 is released in order, then the run 4, 5 from the floor.
        let out: Vec<u64> = rb.pass_below(4).into_iter().map(|(s, ..)| s).collect();
        assert_eq!(out, vec![2, 4, 5]);
        assert_eq!(rb.next_deliver_seq(), 6);
        assert_eq!(rb.pending_count(), 1, "8 is still held behind the hole at 6, 7");
        // A floor past held entries releases them too, in order, and raises the frontier to the floor.
        let out: Vec<u64> = rb.pass_below(10).into_iter().map(|(s, ..)| s).collect();
        assert_eq!(out, vec![8]);
        assert_eq!(rb.next_deliver_seq(), 10);
        // A late fill of a passed seq is delivered at once.
        let late = rb.push(3, b(3));
        assert_eq!(late.len(), 1);
        assert_eq!(late[0].0, 3);
        assert_eq!(rb.next_deliver_seq(), 10);
        // The frontier continues from the floor.
        assert_eq!(rb.push(10, b(10)).len(), 1);
    }

    /// The reliable receiver holds delivery at a hole until the
    /// hole is recovered — expiry never force-delivers past it.
    #[test]
    fn reliable_holds_past_hole_until_recovered() {
        let mut rb = ReorderBuffer::new();
        assert_eq!(rb.push(0, b(0)).len(), 1); // in order → delivered
        // seq 1 lost: 2..=5 arrive and must be held
        for seq in 2..=5u64 {
            assert!(rb.push(seq, b(seq as u8)).is_empty(), "seq {seq} must be held behind the hole");
        }
        // No amount of elapsed time gives up on the hole: the buffer has no clock.
        assert_eq!(rb.next_deliver_seq(), 1);
        // The hole is recovered → everything drains in order
        let out = rb.push(1, b(1));
        let seqs: Vec<u64> = out.iter().map(|(s, _, _)| *s).collect();
        assert_eq!(seqs, vec![1, 2, 3, 4, 5]);
        assert_eq!(rb.next_deliver_seq(), 6);
    }

    /// The reliable receiver never force-drains on capacity —
    /// buffering is bounded by the sender's ack-gated window, not evicted here.
    #[test]
    fn reliable_never_force_drains_at_capacity() {
        let mut rb = ReorderBuffer::new();
        // hole at seq 0; buffer far more than the lossy default cap (500)
        for seq in 1..=800u64 {
            assert!(rb.push(seq, b(0)).is_empty());
        }
        assert_eq!(rb.pending_count(), 800);
        assert_eq!(rb.next_deliver_seq(), 0, "no eviction may skip the hole");
        let out = rb.push(0, b(0));
        assert_eq!(out.len(), 801, "recovering the hole releases the whole prefix");
    }

    /// The `buffered_at` contract (`[LAT]`): a symbol that waited reports the
    /// instant it entered the buffer, and one that never waited reports the
    /// delivery instant — so `t_deliver - buffered_at` is the reorder wait
    /// exactly, and is exactly 0 for an in-order arrival.
    #[test]
    fn every_delivery_carries_the_instant_it_was_buffered() {
        let mut rb = ReorderBuffer::new();
        let t0 = Instant::now();
        // In order: never buffered, so its stamp is the delivery instant.
        let out = rb.push_with_time(0, b(0), t0);
        assert_eq!(out.len(), 1);
        assert_eq!(out[0].2, t0, "an in-order symbol must report zero wait");
        // Held behind a hole, then released 30 ms later: each entry keeps its
        // own arrival stamp, not the releasing one's.
        let t1 = t0 + Duration::from_millis(10);
        let t2 = t0 + Duration::from_millis(20);
        assert!(rb.push_with_time(2, b(2), t1).is_empty());
        assert!(rb.push_with_time(3, b(3), t2).is_empty());
        let t3 = t0 + Duration::from_millis(30);
        let out = rb.push_with_time(1, b(1), t3);
        assert_eq!(
            out.iter().map(|(s, _, at)| (*s, *at)).collect::<Vec<_>>(),
            vec![(1, t3), (2, t1), (3, t2)],
            "each released entry keeps its own buffered_at"
        );
        // A late fill below the frontier (the floor passed it) is delivered
        // immediately and its stamp is the delivery instant, so its wait is 0
        // and not the age of a hole the sender already gave up on.
        let mut ev = ReorderBuffer::new();
        assert!(ev.push_with_time(1, b(1), t0).is_empty());
        let _ = ev.pass_below(2);
        let late = ev.push_with_time(0, b(0), t3);
        assert_eq!(late.len(), 1);
        assert_eq!(late[0].2, t3);
    }
}
