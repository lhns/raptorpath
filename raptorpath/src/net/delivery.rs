//! Window-mode hand-off of decoded packets to the consumer (the TUN inject
//! channel).
//!
//! The receiver loop cannot await the channel: one `tokio::select!` also
//! serves the peer's acks, this side's acks and the hole-refresh timer, so a
//! blocking send deadlocks the loopback. Every hand-off is a `try_send`.

use std::collections::VecDeque;

use bytes::Bytes;
use tokio::sync::mpsc;
use tracing::warn;

/// The consumer channel is closed: the receiver must stop.
#[derive(Debug, PartialEq, Eq)]
pub(crate) struct Closed;

/// The receiver's hand-off step for window-mode symbols.
///
/// On a Full channel the retention contract decides: ρ < 1 (EVICT) drops the
/// packet, as it always has; ρ = 1 HOLDS it (and every later packet, in
/// arrival order) until the channel has room. Under ρ = 1 the sender discards
/// its only copy once the cumulative ack passes a seq, so a dropped packet
/// would be a permanent loss; the receiver caps its ack below
/// [`WindowDelivery::lowest_held`] (see [`delivered_prefix`]). The hold is
/// bounded as the reliable reorder buffer is: the stalled ack caps what the
/// sender may have in flight (its retention store's back-pressure cap).
pub(crate) struct WindowDelivery {
    /// ρ, the retention contract (`recv_window_reliable`).
    hold_on_full: bool,
    /// Symbols with packets not yet accepted by the channel, in hand-off
    /// order: `(seq, remaining packets)`. Only the packets NOT yet accepted
    /// are kept, so a symbol split by a Full is never re-delivered.
    held: VecDeque<(u64, VecDeque<Bytes>)>,
    /// Sliding-window minimum of `held`'s seqs (non-decreasing; its front is
    /// the lowest held seq). Push pops larger tails, leaving the head pops the
    /// front when it is that seq, so `lowest_held` is O(1).
    mins: VecDeque<u64>,
}

impl WindowDelivery {
    pub(crate) fn new(hold_on_full: bool) -> Self {
        Self {
            hold_on_full,
            held: VecDeque::new(),
            mins: VecDeque::new(),
        }
    }

    fn hold(&mut self, seq: u64, pkts: VecDeque<Bytes>) {
        while self.mins.back().is_some_and(|&m| m > seq) {
            self.mins.pop_back();
        }
        self.mins.push_back(seq);
        self.held.push_back((seq, pkts));
    }

    fn release_head(&mut self) {
        if let Some((seq, _)) = self.held.pop_front() {
            if self.mins.front() == Some(&seq) {
                self.mins.pop_front();
            }
        }
    }

    /// Hand one symbol's packets (`seq`, in `extract_window_packets` order)
    /// to the consumer. While anything is held, the symbol queues behind it
    /// (never overtakes), then the queue is flushed from its head.
    ///
    /// Every packet MUST be a subslice of `base` (as `extract_window_packets`
    /// yields them): it is handed on as a `slice_ref` of `base`, not copied.
    pub(crate) fn offer<'a>(
        &mut self,
        tx: &mpsc::Sender<Bytes>,
        seq: u64,
        base: &Bytes,
        packets: impl IntoIterator<Item = &'a [u8]>,
    ) -> Result<(), Closed> {
        let mut packets = packets.into_iter();
        if !self.held.is_empty() {
            let pkts: VecDeque<Bytes> = packets.map(|p| base.slice_ref(p)).collect();
            self.hold(seq, pkts);
            return self.flush(tx);
        }
        // Common case: no queue is built, each packet is a view of the symbol
        // and is handed straight to the channel.
        while let Some(p) = packets.next() {
            match tx.try_send(base.slice_ref(p)) {
                Ok(()) => {}
                Err(mpsc::error::TrySendError::Full(pkt)) => {
                    if self.hold_on_full {
                        let mut pkts = VecDeque::new();
                        pkts.push_back(pkt);
                        pkts.extend(packets.map(|p| base.slice_ref(p)));
                        self.hold(seq, pkts);
                        return Ok(());
                    }
                    warn!("TUN inject channel full, dropping packet");
                }
                Err(mpsc::error::TrySendError::Closed(_)) => return Err(Closed),
            }
        }
        Ok(())
    }

    /// Retry the hand-off of anything held, from the head, until the channel
    /// is Full again or nothing is held.
    pub(crate) fn flush(&mut self, tx: &mpsc::Sender<Bytes>) -> Result<(), Closed> {
        while let Some((_, pkts)) = self.held.front_mut() {
            while let Some(pkt) = pkts.pop_front() {
                match tx.try_send(pkt) {
                    Ok(()) => {}
                    Err(mpsc::error::TrySendError::Full(pkt)) => {
                        pkts.push_front(pkt);
                        return Ok(());
                    }
                    Err(mpsc::error::TrySendError::Closed(_)) => return Err(Closed),
                }
            }
            self.release_head();
        }
        Ok(())
    }

    /// [`flush`](Self::flush) with a slot already reserved (the receiver's
    /// `reserve()` wake): the head packet takes the permit.
    pub(crate) fn flush_with_permit(
        &mut self,
        permit: mpsc::Permit<'_, Bytes>,
        tx: &mpsc::Sender<Bytes>,
    ) -> Result<(), Closed> {
        if let Some((_, pkts)) = self.held.front_mut() {
            if let Some(pkt) = pkts.pop_front() {
                permit.send(pkt);
            }
        }
        self.flush(tx)
    }

    /// Lowest seq with a packet not yet accepted by the consumer channel.
    pub(crate) fn lowest_held(&self) -> Option<u64> {
        self.mins.front().copied()
    }

    pub(crate) fn is_holding(&self) -> bool {
        !self.held.is_empty()
    }
}

/// The count of the delivered prefix -- the wire's v9 `next_expected`: every
/// seq below it has had all its packets handed to the consumer, given the
/// first seq the reorder stage has not yet released (`next_unreleased`) and
/// the lowest seq still held here. `0` = nothing delivered, which is also
/// what a HELD seq 0 reads as -- v8's `highest delivered` form could not say
/// that (it mapped a held seq 0 onto "seq 0 delivered").
pub(crate) fn delivered_prefix(next_unreleased: u64, lowest_held: Option<u64>) -> u64 {
    next_unreleased.min(lowest_held.unwrap_or(u64::MAX))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Packets of `seq`: `n` of them, each tagged (seq, index).
    fn pkts(seq: u64, n: usize) -> Vec<Vec<u8>> {
        (0..n).map(|i| vec![seq as u8, i as u8]).collect()
    }

    /// Lay the packets out in one symbol buffer (as the receiver's datagram
    /// is) and offer them as views of it.
    fn off(
        d: &mut WindowDelivery,
        tx: &mpsc::Sender<Bytes>,
        seq: u64,
        packets: Vec<Vec<u8>>,
    ) -> Result<(), Closed> {
        let base = Bytes::from(packets.concat());
        let mut at = 0;
        let views: Vec<&[u8]> = packets
            .iter()
            .map(|p| {
                let v = &base[at..at + p.len()];
                at += p.len();
                v
            })
            .collect();
        d.offer(tx, seq, &base, views)
    }

    fn n_pkts(seq: u64) -> usize {
        (seq % 3) as usize + 1
    }

    fn drain(rx: &mut mpsc::Receiver<Bytes>, out: &mut Vec<Vec<u8>>) {
        while let Ok(b) = rx.try_recv() {
            out.push(b.to_vec());
        }
    }

    /// Assert the ack invariant: every packet of every seq below the
    /// advertised prefix count (v9 `next_expected`) has been accepted by the
    /// channel (consumed so far or still queued in it).
    fn assert_ack_covers(
        acked: u64,
        consumed: usize,
        tx: &mpsc::Sender<Bytes>,
        cap: usize,
    ) {
        let accepted = consumed + (cap - tx.capacity());
        let owed: usize = (0..acked).map(n_pkts).sum();
        assert!(
            owed <= accepted,
            "ack prefix {acked} advertised but only {accepted} of the {owed} packets below it reached the consumer"
        );
    }

    /// ρ = 1: a depth-1 channel with a consumer that stalls, then drains.
    /// Every packet reaches the consumer exactly once, in order, and the
    /// cumulative point never passes an undelivered seq. Symbols carry 1-3
    /// packets, so a symbol is regularly split across a Full.
    #[test]
    fn reliable_full_channel_holds_until_drained_exactly_once_in_order() {
        const CAP: usize = 1;
        const N: u64 = 30;
        let (tx, mut rx) = mpsc::channel::<Bytes>(CAP);
        let mut d = WindowDelivery::new(true);
        let mut got = Vec::new();
        let mut acked: u64 = 0;
        for seq in 0..N {
            off(&mut d, &tx, seq, pkts(seq, n_pkts(seq))).unwrap();
            // The in-order reorder stage has released everything through seq.
            acked = acked.max(delivered_prefix(seq + 1, d.lowest_held()));
            assert_ack_covers(acked, got.len(), &tx, CAP);
            // The consumer stalls for 4 symbols, then drains what is queued.
            if seq % 5 == 4 {
                drain(&mut rx, &mut got);
                d.flush(&tx).unwrap();
                acked = acked.max(delivered_prefix(seq + 1, d.lowest_held()));
                assert_ack_covers(acked, got.len(), &tx, CAP);
            }
        }
        // Retry wakes until nothing is held.
        for _ in 0..1000 {
            drain(&mut rx, &mut got);
            d.flush(&tx).unwrap();
            acked = acked.max(delivered_prefix(N, d.lowest_held()));
            assert_ack_covers(acked, got.len(), &tx, CAP);
            if !d.is_holding() {
                break;
            }
        }
        drain(&mut rx, &mut got);
        let want: Vec<Vec<u8>> = (0..N).flat_map(|s| pkts(s, n_pkts(s))).collect();
        assert_eq!(got, want, "every packet exactly once, in order");
        assert_eq!(acked, N);
        assert!(!d.is_holding());
    }

    /// A multi-packet symbol split by a Full: the packets already accepted
    /// are never re-sent, the remainder is held, and a later symbol queues
    /// behind it even when the channel has room.
    #[test]
    fn reliable_split_symbol_resumes_at_the_held_packet() {
        let (tx, mut rx) = mpsc::channel::<Bytes>(2);
        let mut d = WindowDelivery::new(true);
        let mut got = Vec::new();
        off(&mut d, &tx, 7, pkts(7, 3)).unwrap();
        assert_eq!(d.lowest_held(), Some(7), "the 3rd packet of seq 7 is held");
        assert_eq!(delivered_prefix(8, d.lowest_held()), 7);
        // Consumer takes one: room for one packet.
        got.push(rx.try_recv().unwrap().to_vec());
        // seq 8 arrives: it must not overtake seq 7's held packet.
        off(&mut d, &tx, 8, pkts(8, 1)).unwrap();
        assert_eq!(d.lowest_held(), Some(8));
        assert_eq!(delivered_prefix(9, d.lowest_held()), 8);
        drain(&mut rx, &mut got);
        d.flush(&tx).unwrap();
        assert!(!d.is_holding());
        drain(&mut rx, &mut got);
        assert_eq!(got, vec![vec![7, 0], vec![7, 1], vec![7, 2], vec![8, 0]]);
        assert_eq!(delivered_prefix(9, d.lowest_held()), 9);
    }

    /// Unordered delivery (the H = 0 corner, reliable): held seqs arrive in
    /// any order; the cumulative point stops below the lowest one.
    #[test]
    fn reliable_unordered_ack_stops_below_lowest_held() {
        let (tx, mut rx) = mpsc::channel::<Bytes>(1);
        let mut d = WindowDelivery::new(true);
        off(&mut d, &tx, 5, pkts(5, 1)).unwrap();
        off(&mut d, &tx, 2, pkts(2, 1)).unwrap();
        off(&mut d, &tx, 9, pkts(9, 1)).unwrap();
        assert_eq!(d.lowest_held(), Some(2));
        // Received prefix is 0..=9, but 2 and 9 are still held.
        assert_eq!(delivered_prefix(10, d.lowest_held()), 2);
        let mut got = Vec::new();
        for _ in 0..4 {
            drain(&mut rx, &mut got);
            d.flush(&tx).unwrap();
        }
        drain(&mut rx, &mut got);
        assert_eq!(got, vec![vec![5, 0], vec![2, 0], vec![9, 0]]);
        assert_eq!(delivered_prefix(10, d.lowest_held()), 10);
    }

    /// ρ < 1 (EVICT): Full drops, nothing is ever held, the frontier is the
    /// reorder stage's.
    #[test]
    fn evict_full_channel_drops_and_never_holds() {
        let (tx, mut rx) = mpsc::channel::<Bytes>(1);
        let mut d = WindowDelivery::new(false);
        off(&mut d, &tx, 3, pkts(3, 3)).unwrap();
        assert!(!d.is_holding());
        assert_eq!(d.lowest_held(), None);
        assert_eq!(delivered_prefix(4, d.lowest_held()), 4);
        d.flush(&tx).unwrap();
        let mut got = Vec::new();
        drain(&mut rx, &mut got);
        assert_eq!(got, vec![vec![3, 0]]);
    }

    #[test]
    fn closed_channel_errors_on_both_contracts() {
        for hold in [false, true] {
            let (tx, rx) = mpsc::channel::<Bytes>(1);
            drop(rx);
            let mut d = WindowDelivery::new(hold);
            assert_eq!(off(&mut d, &tx, 0, pkts(0, 1)), Err(Closed));
        }
    }

    /// The receiver's retry wake: `reserve()` resolves once the consumer
    /// frees a slot, and the permit carries the held head packet.
    #[tokio::test]
    async fn reserve_wake_releases_the_held_head() {
        let (tx, mut rx) = mpsc::channel::<Bytes>(1);
        let mut d = WindowDelivery::new(true);
        off(&mut d, &tx, 0, pkts(0, 2)).unwrap();
        assert!(d.is_holding());
        let pending = tokio::time::timeout(std::time::Duration::from_millis(50), tx.reserve()).await;
        assert!(pending.is_err(), "no wake while the channel is full");
        assert_eq!(rx.recv().await.unwrap().to_vec(), vec![0, 0]);
        let permit = tx.reserve().await.unwrap();
        d.flush_with_permit(permit, &tx).unwrap();
        assert!(!d.is_holding());
        assert_eq!(rx.recv().await.unwrap().to_vec(), vec![0, 1]);
        assert_eq!(delivered_prefix(1, d.lowest_held()), 1);
    }

    /// Wire v9: a HELD seq 0 (reliable delivery hold on a full consumer
    /// channel) is expressible. What the receiver advertises for "seq 0
    /// received but still held" must differ from "seq 0 delivered" -- v8's
    /// `received_up_to` mapped both to 0, so a held seq 0 was acked as
    /// delivered and the sender discarded its only copy.
    #[test]
    fn a_held_seq_zero_is_expressible_on_the_wire() {
        let advertised = |next_unreleased: u64, lowest_held: Option<u64>| {
            delivered_prefix(next_unreleased, lowest_held)
        };
        assert_ne!(
            advertised(1, Some(0)),
            advertised(1, None),
            "held seq 0 must not read as delivered seq 0"
        );
        assert_eq!(advertised(1, Some(0)), advertised(0, None), "held 0 = nothing delivered");
    }

    #[test]
    fn delivered_prefix_counts_from_zero() {
        assert_eq!(delivered_prefix(0, None), 0, "nothing delivered");
        assert_eq!(delivered_prefix(5, Some(0)), 0, "seq 0 held: nothing delivered");
        assert_eq!(delivered_prefix(1, None), 1, "seq 0 delivered");
    }

    /// Retention bound of the `slice_ref` hand-off: a delivered packet pins
    /// exactly one symbol buffer, which is per symbol and at most the peer
    /// symbol size (`PEER_SYMBOL_SIZE_RANGE` ceiling, 1200 B) -- never a
    /// datagram or GRO batch. Evidence for "per symbol": the wire parse
    /// (`transport/protocol.rs` `parse_data_compact`) copies each symbol out of
    /// the datagram (`Bytes::copy_from_slice`), and a decoded symbol is its own
    /// `Bytes::from(Vec)` (`fec/unified.rs`). The buffer is freed when the last
    /// packet view of it is dropped, and not before.
    #[test]
    fn a_delivered_packet_pins_one_symbol_buffer_of_at_most_the_symbol_size() {
        use std::sync::atomic::{AtomicBool, Ordering};
        struct Owner(Vec<u8>, std::sync::Arc<AtomicBool>);
        impl AsRef<[u8]> for Owner {
            fn as_ref(&self) -> &[u8] {
                &self.0
            }
        }
        impl Drop for Owner {
            fn drop(&mut self) {
                self.1.store(true, Ordering::SeqCst);
            }
        }
        let ceiling = *crate::net::PEER_SYMBOL_SIZE_RANGE.end() as usize;
        let freed = std::sync::Arc::new(AtomicBool::new(false));
        let (tx, mut rx) = mpsc::channel::<Bytes>(8);
        let mut d = WindowDelivery::new(true);
        let base = Bytes::from_owner(Owner(vec![7u8; ceiling], freed.clone()));
        assert!(base.len() <= ceiling);
        d.offer(&tx, 0, &base, [&base[0..100], &base[100..200]]).unwrap();
        drop(base);
        let a = rx.try_recv().unwrap();
        let b = rx.try_recv().unwrap();
        assert!(!freed.load(Ordering::SeqCst), "the views keep the symbol buffer alive");
        drop(a);
        assert!(!freed.load(Ordering::SeqCst));
        drop(b);
        assert!(freed.load(Ordering::SeqCst), "freed with the last view, nothing else pinned");
    }

    /// The delivered packets are views into the symbol buffer, not copies:
    /// on the direct path, on the held (Full) path and on the queued-behind
    /// path.
    #[test]
    fn delivered_packets_point_into_the_symbol_buffer() {
        let (tx, mut rx) = mpsc::channel::<Bytes>(1);
        let mut d = WindowDelivery::new(true);
        let base = Bytes::from(vec![9u8; 64]);
        let (lo, hi) = (base.as_ptr() as usize, base.as_ptr() as usize + base.len());
        let inside = |b: &Bytes| (lo..hi).contains(&(b.as_ptr() as usize));
        // Packet 0 goes straight through, 1 and 2 are held behind a Full,
        // seq 4 queues behind them.
        d.offer(&tx, 3, &base, [&base[0..8], &base[8..16], &base[16..24]]).unwrap();
        d.offer(&tx, 4, &base, [&base[24..32]]).unwrap();
        let mut got = Vec::new();
        for _ in 0..10 {
            while let Ok(b) = rx.try_recv() {
                got.push(b);
            }
            d.flush(&tx).unwrap();
        }
        while let Ok(b) = rx.try_recv() {
            got.push(b);
        }
        assert_eq!(got.len(), 4);
        for b in &got {
            assert!(inside(b), "a delivered packet was copied out of the symbol buffer");
        }
    }

    /// `lowest_held` (a tracked minimum) equals the scan it replaced under
    /// random offer / consume / flush scripts with unordered seqs.
    #[test]
    fn lowest_held_equals_the_scan_under_random_scripts() {
        let mut x = 0x2545_F491_4F6C_DD1Du64;
        let mut rnd = move || {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            x
        };
        for _ in 0..200 {
            let cap = 1 + (rnd() % 3) as usize;
            let (tx, mut rx) = mpsc::channel::<Bytes>(cap);
            let mut d = WindowDelivery::new(true);
            for _ in 0..300 {
                match rnd() % 4 {
                    0 | 1 => {
                        let seq = rnd() % 12;
                        let n = 1 + (rnd() % 3) as usize;
                        off(&mut d, &tx, seq, pkts(seq, n)).unwrap();
                    }
                    2 => {
                        while rx.try_recv().is_ok() {}
                    }
                    _ => d.flush(&tx).unwrap(),
                }
                assert_eq!(d.lowest_held(), d.held.iter().map(|(s, _)| *s).min());
                assert_eq!(d.is_holding(), d.lowest_held().is_some());
            }
        }
    }
}
