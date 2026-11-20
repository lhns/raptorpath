//! Reorder buffer for window-mode receiver.
//!
//! Holds out-of-order recovered symbols and delivers them in sequence order.
//! Expired entries are force-delivered after a timeout.

use bytes::Bytes;
use std::collections::BTreeMap;
use std::time::{Duration, Instant};

/// Reorder buffer that holds out-of-order recovered symbols and delivers them
/// in sequence order. Expired entries are force-delivered after a timeout.
pub struct ReorderBuffer {
    /// Pending out-of-order entries: seq → (data, buffered_at)
    pending: BTreeMap<u64, (Bytes, Instant)>,
    /// Next sequence to deliver in order
    next_deliver_seq: u64,
    /// How long to hold an entry before force-delivering
    timeout: Duration,
    /// Maximum entries to buffer before force-draining
    max_buffered: usize,
    /// Retain-until-acked (ρ = 1, paper §5.1): when true, the buffer never
    /// delivers past a hole — no expiry force-delivery, no
    /// capacity force-drain. Holes are recovered by NACK/repair (the sender
    /// retains sent bytes in its ARQ store and retransmits until
    /// delivered); memory stays bounded by that store's backpressure cap
    /// (un-acked in flight ≤ RELIABLE_STORE_MAX), not by this buffer.
    reliable: bool,
}

impl ReorderBuffer {
    pub fn new(timeout_ms: u64, max_buffered: usize) -> Self {
        Self {
            pending: BTreeMap::new(),
            next_deliver_seq: 0,
            timeout: Duration::from_millis(timeout_ms),
            max_buffered,
            reliable: false,
        }
    }

    /// Reliable-policy buffer: in-order delivery with holes
    /// held until recovered — never force-delivered, never force-drained.
    pub fn new_reliable() -> Self {
        Self {
            pending: BTreeMap::new(),
            next_deliver_seq: 0,
            timeout: Duration::ZERO, // unused: expiry never gives up on a hole
            max_buffered: usize::MAX,
            reliable: true,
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
            // The in-order gate has already advanced past this sequence (an
            // expiry gave up on the hole). Holding a late fill buys no
            // ordering — it would only strand for a full extra timeout
            // until the next drain_expired sweep. Deliver immediately.
            // Never buffered: `buffered_at = now` makes its wait exactly 0.
            return vec![(seq, data, now)];
        }
        self.pending.insert(seq, (data, now));

        // Force-drain oldest if over capacity (EVICT policy only — the
        // reliable policy never delivers past a hole; its memory bound is
        // the sender's sent-data store cap, enforced by backpressure there).
        if !self.reliable && self.pending.len() > self.max_buffered {
            return self.force_drain_oldest();
        }

        let out = self.drain_contiguous();
        #[cfg(feature = "test-seams")]
        crate::test_seams::on_frontier(
            self.next_deliver_seq,
            self.pending.len(),
            self.timeout.as_micros() as u64,
        );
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

    /// Deliver entries held longer than `timeout`, plus any contiguous prefix.
    ///
    /// Expiring seq k means giving up on the holes before it — so every
    /// pending entry up to k is released too, in order. Advancing
    /// `next_deliver_seq` past k while younger entries were still pending
    /// would strand them: a hole filled just after a later entry expired
    /// would sit for a full extra timeout.
    pub fn drain_expired(&mut self, now: Instant) -> Vec<(u64, Bytes, Instant)> {
        let mut result = Vec::new();

        // Reliable policy: a hole is never given up on — recovery (NACK /
        // repair / sender tail sweep) fills it, and delivery resumes via
        // the contiguous drain in push. Nothing ever "expires".
        if self.reliable {
            return result;
        }

        // The largest expired sequence determines how far we give up.
        let max_expired = self
            .pending
            .iter()
            .filter(|(_, (_, buffered_at))| now.duration_since(*buffered_at) >= self.timeout)
            .map(|(&seq, _)| seq)
            .max();

        let Some(k) = max_expired else {
            return result;
        };

        // Release every pending entry up to and including k, in order.
        let to_deliver: Vec<u64> = self.pending.range(..=k).map(|(&seq, _)| seq).collect();
        #[cfg(feature = "test-seams")]
        crate::test_seams::on_give_up(self.next_deliver_seq, k + 1, &to_deliver);
        for seq in to_deliver {
            if let Some((data, at)) = self.pending.remove(&seq) {
                result.push((seq, data, at));
            }
        }
        self.next_deliver_seq = self.next_deliver_seq.max(k + 1);

        // Also drain any newly contiguous entries
        result.extend(self.drain_contiguous());
        result
    }

    /// Force-drain the oldest entries to get back under capacity.
    pub fn force_drain_oldest(&mut self) -> Vec<(u64, Bytes, Instant)> {
        #[cfg(feature = "test-seams")]
        let before = self.next_deliver_seq;
        let mut result = Vec::new();
        while self.pending.len() > self.max_buffered / 2 {
            if let Some((&seq, _)) = self.pending.iter().next() {
                if let Some((data, at)) = self.pending.remove(&seq) {
                    result.push((seq, data, at));
                    if seq >= self.next_deliver_seq {
                        self.next_deliver_seq = seq + 1;
                    }
                }
            } else {
                break;
            } } #[cfg(feature = "test-seams")] { let d: Vec<u64> = result.iter().map(|(s, _, _)| *s).collect(); crate::test_seams::on_force_drain(before, self.next_deliver_seq, &d);
        }
        #[cfg(feature = "test-seams")]
        {
            let d: Vec<u64> = result.iter().map(|(s, _, _)| *s).collect();
            crate::test_seams::on_force_drain(before, self.next_deliver_seq, &d);
        }
        result.extend(self.drain_contiguous());
        result
    }

    /// Number of pending entries in the buffer.
    pub fn pending_count(&self) -> usize {
        self.pending.len()
    }

    /// Update the hold timeout (the EVICT hold is SRTT-adaptive: the hole
    /// must survive two repair rounds ≈ 4×SRTT, or the δ-honest shed hold).
    pub fn set_timeout(&mut self, timeout: Duration) {
        self.timeout = timeout;
    }

    /// When the oldest pending entry expires (drives the drain timer).
    /// None if nothing is pending — or under the reliable policy, where
    /// nothing ever expires (the recovery timer is armed separately).
    pub fn oldest_deadline(&self) -> Option<Instant> {
        if self.reliable {
            return None;
        }
        self.pending
            .values()
            .map(|&(_, buffered_at)| buffered_at + self.timeout)
            .min()
    }

    /// The next sequence number expected for in-order delivery.
    pub fn next_deliver_seq(&self) -> u64 {
        self.next_deliver_seq
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn b(x: u8) -> Bytes {
        Bytes::from(vec![x])
    }

    /// The reliable receiver holds delivery at a hole until the
    /// hole is recovered — expiry never force-delivers past it.
    #[test]
    fn reliable_holds_past_hole_until_recovered() {
        let mut rb = ReorderBuffer::new_reliable();
        assert_eq!(rb.push(0, b(0)).len(), 1); // in order → delivered
        // seq 1 lost: 2..=5 arrive and must be held
        for seq in 2..=5u64 {
            assert!(rb.push(seq, b(seq as u8)).is_empty(), "seq {seq} must be held behind the hole");
        }
        // No amount of elapsed time gives up on the hole
        let far_future = Instant::now() + Duration::from_secs(3600);
        assert!(rb.drain_expired(far_future).is_empty());
        assert!(rb.oldest_deadline().is_none(), "reliable buffer never arms an expiry");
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
        let mut rb = ReorderBuffer::new_reliable();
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
        let mut rb = ReorderBuffer::new_reliable();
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
        // A late fill below the frontier is delivered immediately and its
        // stamp is the delivery instant, so its wait is 0 and not the age of
        // a hole the buffer already gave up on.
        let mut ev = ReorderBuffer::new(10, 500);
        assert!(ev.push_with_time(1, b(1), t0).is_empty());
        let _ = ev.drain_expired(t0 + Duration::from_millis(20));
        let late = ev.push_with_time(0, b(0), t3);
        assert_eq!(late.len(), 1);
        assert_eq!(late[0].2, t3);
    }

    /// Contrast: the EVICT-policy buffer force-delivers past holes on expiry
    /// (correct for Realtime's δ — a stale packet is worthless).
    #[test]
    fn evict_policy_force_delivers_on_expiry() {
        let mut rb = ReorderBuffer::new(10, 500);
        let now = Instant::now();
        assert!(rb.push_with_time(1, b(1), now).is_empty()); // hole at 0
        let out = rb.drain_expired(now + Duration::from_millis(20));
        assert_eq!(out.len(), 1, "lossy policy gives up on the hole");
        assert_eq!(rb.next_deliver_seq(), 2);
    }

    /// The count bound force-drains on entries, never on bytes, and the
    /// reliable constructor never force-drains.
    #[test]
    fn count_bounded_policy_bounds_entries_not_bytes() {
        let now = Instant::now();
        // 4 × 2 MiB = 8 MiB held behind a hole: only the entry count binds.
        let mut rb = ReorderBuffer::new(1000, 4);
        for seq in 1..=4u64 {
            assert!(rb.push_with_time(seq, Bytes::from(vec![0u8; 2 << 20]), now).is_empty());
        }
        assert_eq!(rb.pending_count(), 4);
        // 5th entry crosses the COUNT bound: the force-drain gives up on the
        // hole and releases everything (1..=3 drained, 4..=5 now contiguous).
        let out = rb.push_with_time(5, Bytes::from(vec![0u8; 2 << 20]), now);
        assert_eq!(out.iter().map(|e| e.0).collect::<Vec<_>>(), vec![1, 2, 3, 4, 5]);
        assert_eq!(rb.pending_count(), 0);

        let mut rb = ReorderBuffer::new_reliable();
        for seq in 1..=200u64 {
            assert!(rb.push_with_time(seq, Bytes::from(vec![0u8; 64 * 1024]), now).is_empty());
        }
        assert_eq!(rb.pending_count(), 200, "reliable never force-drains");
    }
}
