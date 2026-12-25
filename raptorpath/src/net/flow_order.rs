//! Per-flow delivery order (ADR-0096): the receiver layer on top of the reorder buffer.
//!
//! Every framed packet carries `(f, k)` (`net::framing`): the sender's flow-queue index and that flow's packet
//! counter. A packet is released when its own symbol is available and either every earlier packet of its flow
//! has been released, or the tunnel-wide frontier `F` (the reorder buffer's `next_deliver_seq`, give-up
//! included) has passed its seq:
//!
//! ```text
//! t_rel(p) = max( t_avail(p), min( F(s_p), t_rel(f_p, k_p - 1) ) )        t_rel(f, -1) = -inf
//! ```
//!
//! The frontier, the ACK and the retention stay tunnel-wide and unchanged. This file reads no ρ, δ, hint,
//! path count or env: one rule for every flow.

use std::collections::HashMap;

use bytes::Bytes;

use super::framing::{unframe, Unframable};

/// A packet released to the consumer, with the seq of the symbol it came in and its flow.
pub(crate) struct Released {
    pub seq: u64,
    pub flow: u16,
    pub pkt: Bytes,
}

#[derive(Default)]
pub(crate) struct FlowOrder {
    /// 1 + the highest k released, per flow (absent = 0).
    next_k: HashMap<u16, u64>,
    /// `(f, k)` -> (seq, packet index, payload) of an unreleased packet of a buffered symbol.
    held: HashMap<(u16, u64), (u64, u16, Bytes)>,
    /// Seq of a buffered symbol -> the packet indices released before `F` passed it. An entry exists for every
    /// buffered seq until `F` passes it.
    early: HashMap<u64, Vec<u16>>,
    /// Packets released ahead of the frontier (executes witness).
    pub early_n: u64,
    /// Packets released by the frontier passing their symbol.
    pub frontier_n: u64,
}

impl FlowOrder {
    pub(crate) fn new() -> Self {
        Self::default()
    }

    /// A symbol entered the reorder buffer above the frontier: release each packet whose flow predecessor is
    /// out, hold the rest.
    pub(crate) fn on_buffered(&mut self, seq: u64, sym: &Bytes, out: &mut Vec<Released>) -> Result<(), Unframable> {
        let pkts = unframe(sym)?;
        if self.early.contains_key(&seq) {
            return Ok(()); // a duplicate of a buffered symbol
        }
        self.early.insert(seq, Vec::new());
        for (i, p) in pkts.enumerate() {
            let (i, payload) = (i as u16, sym.slice_ref(p.data));
            let next = self.next_k.get(&p.flow).copied().unwrap_or(0);
            if p.k <= next {
                out.push(Released { seq, flow: p.flow, pkt: payload });
                self.next_k.insert(p.flow, next.max(p.k + 1));
                self.early.get_mut(&seq).expect("inserted above").push(i);
                self.early_n += 1;
                self.cascade(p.flow, out);
            } else {
                self.held.insert((p.flow, p.k), (seq, i, payload));
            }
        }
        Ok(())
    }

    /// The frontier passed `seq` (in-order arrival, contiguous drain, give-up, force-drain, late fill, no
    /// buffer): release every packet of it not already out.
    pub(crate) fn on_frontier(&mut self, seq: u64, sym: &Bytes, out: &mut Vec<Released>) -> Result<(), Unframable> {
        let pkts = unframe(sym)?;
        // A cascade below can release a later packet of THIS symbol (a held successor): it lands in
        // `early[seq]`, so the check is live per packet and the entry goes at the end.
        self.early.entry(seq).or_default();
        for (i, p) in pkts.enumerate() {
            if self.early[&seq].contains(&(i as u16)) {
                continue;
            }
            self.held.remove(&(p.flow, p.k));
            out.push(Released { seq, flow: p.flow, pkt: sym.slice_ref(p.data) });
            let next = self.next_k.get(&p.flow).copied().unwrap_or(0);
            self.next_k.insert(p.flow, next.max(p.k + 1));
            self.frontier_n += 1;
            self.cascade(p.flow, out);
        }
        self.early.remove(&seq);
        Ok(())
    }

    /// Release the held successors of `flow`'s newest release, as far as they are consecutive.
    fn cascade(&mut self, flow: u16, out: &mut Vec<Released>) {
        loop {
            let next = self.next_k.get(&flow).copied().unwrap_or(0);
            let Some((seq, i, pkt)) = self.held.remove(&(flow, next)) else { return };
            out.push(Released { seq, flow, pkt });
            self.early.entry(seq).or_default().push(i);
            self.early_n += 1;
            self.next_k.insert(flow, next + 1);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::net::framing::{put_packet, Stamp};
    use crate::net::reorder::ReorderBuffer;
    use std::time::{Duration, Instant};

    const SYM: usize = 512;

    struct Rng(u64);
    impl Rng {
        fn next(&mut self) -> u64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            self.0
        }
        fn below(&mut self, n: u64) -> u64 {
            self.next() % n
        }
    }

    /// A packet of the test: its payload names (seq, index).
    #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
    struct Id {
        seq: u64,
        idx: u16,
    }

    fn payload(id: Id) -> Vec<u8> {
        let mut v = id.seq.to_le_bytes().to_vec();
        v.extend_from_slice(&id.idx.to_le_bytes());
        v
    }

    fn id_of(pkt: &[u8]) -> Id {
        Id { seq: u64::from_le_bytes(pkt[..8].try_into().unwrap()), idx: u16::from_le_bytes([pkt[8], pkt[9]]) }
    }

    /// The stream: per seq, the (flow, k) of each of its packets (1-4), k consecutive per flow in seq order.
    fn stream(rng: &mut Rng, nsym: u64, nflows: u64) -> Vec<Vec<(u16, u64)>> {
        let mut next = vec![0u64; nflows as usize];
        (0..nsym)
            .map(|_| {
                (0..1 + rng.below(4))
                    .map(|_| {
                        let f = rng.below(nflows) as usize;
                        next[f] += 1;
                        (f as u16 + 3, next[f] - 1)
                    })
                    .collect()
            })
            .collect()
    }

    fn symbol(seq: u64, pk: &[(u16, u64)]) -> Bytes {
        let mut buf = vec![0u8; SYM];
        let mut at = 0;
        for (i, &(f, k)) in pk.iter().enumerate() {
            at += put_packet(&mut buf[at..], Stamp { flow: f, k }, &payload(Id { seq, idx: i as u16 }));
        }
        Bytes::from(buf)
    }

    /// One release: at `step`, packet `id` of flow `flow` with counter `k`; `late` = its symbol arrived with the
    /// frontier already past it.
    #[derive(Clone, Copy, Debug)]
    struct Ev {
        step: usize,
        id: Id,
        flow: u16,
        k: u64,
        late: bool,
    }

    /// The receiver's wiring (`receiver.rs`), over a bare `ReorderBuffer`. `layered` off = main: the buffer
    /// alone, expanded to packets.
    struct Rig {
        rb: ReorderBuffer,
        fo: FlowOrder,
        layered: bool,
        stamps: Vec<Vec<(u16, u64)>>,
        t0: Instant,
        out: Vec<Ev>,
    }

    impl Rig {
        fn new(rb: ReorderBuffer, layered: bool, stamps: Vec<Vec<(u16, u64)>>) -> Self {
            Self { rb, fo: FlowOrder::new(), layered, stamps, t0: Instant::now(), out: Vec::new() }
        }

        fn at(&self, ms: u64) -> Instant {
            self.t0 + Duration::from_millis(ms)
        }

        fn emit(&mut self, step: usize, rel: Vec<Released>, late_seq: Option<u64>) {
            for r in rel {
                let id = id_of(&r.pkt);
                let (flow, k) = self.stamps[id.seq as usize][id.idx as usize];
                assert_eq!(flow, r.flow);
                self.out.push(Ev { step, id, flow, k, late: late_seq == Some(id.seq) });
            }
        }

        fn deliver(&mut self, step: usize, list: Vec<(u64, Bytes, Instant)>, late_seq: Option<u64>) {
            for (dseq, ddata, _) in list {
                let mut rel = Vec::new();
                if self.layered {
                    self.fo.on_frontier(dseq, &ddata, &mut rel).unwrap();
                } else {
                    for p in unframe(&ddata).unwrap() {
                        rel.push(Released { seq: dseq, flow: p.flow, pkt: ddata.slice_ref(p.data) });
                    }
                }
                self.emit(step, rel, late_seq);
            }
        }

        fn arrive(&mut self, step: usize, seq: u64, ms: u64) {
            let sym = symbol(seq, &self.stamps[seq as usize].clone());
            let before = self.rb.next_deliver_seq();
            let late = (seq < before).then_some(seq);
            let pushed = self.rb.push_with_time(seq, sym.clone(), self.at(ms));
            let buffered = seq >= before && !pushed.iter().any(|(s, ..)| *s == seq);
            self.deliver(step, pushed, late);
            if buffered && self.layered {
                let mut rel = Vec::new();
                self.fo.on_buffered(seq, &sym, &mut rel).unwrap();
                self.emit(step, rel, None);
            }
        }

        fn expire(&mut self, step: usize, ms: u64) {
            let list = self.rb.drain_expired(self.at(ms));
            self.deliver(step, list, None);
        }
    }

    fn shuffle(rng: &mut Rng, v: &mut [u64]) {
        for i in (1..v.len()).rev() {
            v.swap(i, rng.below(i as u64 + 1) as usize);
        }
    }

    fn run(
        mk: &dyn Fn() -> ReorderBuffer,
        layered: bool,
        stamps: &[Vec<(u16, u64)>],
        order: &[u64],
        expiring: bool,
    ) -> Vec<Ev> {
        let mut rig = Rig::new(mk(), layered, stamps.to_vec());
        for (step, &seq) in order.iter().enumerate() {
            let ms = step as u64 * 2;
            rig.arrive(step, seq, ms);
            if expiring {
                rig.expire(step, ms + 1);
            }
        }
        if expiring {
            rig.expire(order.len(), order.len() as u64 * 2 + 1000);
        }
        rig.out
    }

    fn reliable() -> ReorderBuffer {
        ReorderBuffer::new_reliable()
    }
    fn evict() -> ReorderBuffer {
        ReorderBuffer::new(6, 5)
    }

    fn key(e: &Ev) -> (usize, u64, u16) {
        (e.step, e.id.seq, e.id.idx)
    }

    /// (b) One flow: the layer is the identity on (seq, index, step), reliable and evicting.
    #[test]
    fn single_flow_is_the_reorder_buffer_alone() {
        for seed in 1..=300u64 {
            let mut rng = Rng(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1);
            let nsym = 3 + rng.below(20);
            let stamps = stream(&mut rng, nsym, 1);
            let mut order: Vec<u64> = (0..nsym).collect();
            shuffle(&mut rng, &mut order);
            let mk: [(&dyn Fn() -> ReorderBuffer, bool); 3] = [(&reliable, false), (&evict, true), (&evict, false)];
            for (mk, expiring) in mk {
                let a = run(mk, true, &stamps, &order, expiring);
                let b = run(mk, false, &stamps, &order, expiring);
                assert_eq!(
                    a.iter().map(key).collect::<Vec<_>>(),
                    b.iter().map(key).collect::<Vec<_>>(),
                    "seed {seed} expiring {expiring} order {order:?}"
                );
            }
        }
    }

    /// (c) 2-5 flows, random arrival, rho = 1: every packet once, k order per flow, never later than main.
    #[test]
    fn multi_flow_exactly_once_in_flow_order_never_later_than_main() {
        let mut early_total = 0;
        for seed in 1..=400u64 {
            let mut rng = Rng(seed.wrapping_mul(0xD1B5_4A32_D192_ED03) | 1);
            let nsym = 4 + rng.below(30);
            let nflows = 2 + rng.below(4);
            let stamps = stream(&mut rng, nsym, nflows);
            let mut order: Vec<u64> = (0..nsym).collect();
            shuffle(&mut rng, &mut order);
            let a = run(&reliable, true, &stamps, &order, false);
            let b = run(&reliable, false, &stamps, &order, false);
            let total: usize = stamps.iter().map(Vec::len).sum();
            assert_eq!(a.len(), total, "seed {seed}: every packet released");
            let mut seen = std::collections::HashSet::new();
            let mut last: HashMap<u16, u64> = HashMap::new();
            for e in &a {
                assert!(seen.insert(e.id), "seed {seed}: {:?} released twice", e.id);
                if let Some(&l) = last.get(&e.flow) {
                    assert_eq!(e.k, l + 1, "seed {seed}: flow {} out of order", e.flow);
                } else {
                    assert_eq!(e.k, 0);
                }
                last.insert(e.flow, e.k);
            }
            let main: HashMap<Id, usize> = b.iter().map(|e| (e.id, e.step)).collect();
            for e in &a {
                assert!(e.step <= main[&e.id], "seed {seed}: {:?} later than main", e.id);
                early_total += (e.step < main[&e.id]) as usize;
            }
        }
        assert!(early_total > 0, "the property test never released a packet ahead of main");
    }

    /// (d) rho < 1: a hole in flow A that is never filled is given up by the frontier; A's later packets then
    /// release once, in k order, and B's were out before.
    #[test]
    fn a_given_up_hole_releases_later_packets_of_its_flow_once() {
        // seq 0: A0 (never arrives); 1: B0; 2: A1; 3: B1; 4: A2.
        let stamps: Vec<Vec<(u16, u64)>> =
            vec![vec![(10, 0)], vec![(20, 0)], vec![(10, 1)], vec![(20, 1)], vec![(10, 2)]];
        let mut rig = Rig::new(ReorderBuffer::new(10, 100), true, stamps);
        for (step, seq) in [1u64, 2, 3, 4].into_iter().enumerate() {
            rig.arrive(step, seq, step as u64);
        }
        let at = |rig: &Rig, f: u16| rig.out.iter().filter(|e| e.flow == f).map(|e| e.k).collect::<Vec<_>>();
        assert_eq!(at(&rig, 20), vec![0, 1], "B is released before the give-up");
        assert!(at(&rig, 10).is_empty(), "A waits behind its hole");
        rig.expire(9, 50);
        assert_eq!(at(&rig, 10), vec![1, 2], "after the give-up A's later packets release once, in k order");
        assert_eq!(rig.out.len(), 4, "exactly once");
        rig.expire(10, 500);
        assert_eq!(rig.out.len(), 4);
    }

    /// (d) the property test with expiry: seqs may be lost for good; every arrived packet is released once, and
    /// k order holds among packets whose symbol was not late.
    #[test]
    fn expiry_exactly_once_and_k_order_except_late_fills() {
        for seed in 1..=400u64 {
            let mut rng = Rng(seed.wrapping_mul(0xA24B_AED4_963E_E407) | 1);
            let nsym = 4 + rng.below(30);
            let nflows = 2 + rng.below(4);
            let stamps = stream(&mut rng, nsym, nflows);
            let mut order: Vec<u64> = (0..nsym).filter(|_| rng.below(5) != 0).collect();
            shuffle(&mut rng, &mut order);
            let a = run(&evict, true, &stamps, &order, true);
            let total: usize = order.iter().map(|&s| stamps[s as usize].len()).sum();
            assert_eq!(a.len(), total, "seed {seed}: every arrived packet released");
            let mut seen = std::collections::HashSet::new();
            let mut last: HashMap<u16, u64> = HashMap::new();
            for e in a.iter().filter(|e| !e.late) {
                assert!(seen.insert(e.id), "seed {seed}: {:?} twice", e.id);
                if let Some(&l) = last.get(&e.flow) {
                    assert!(e.k > l, "seed {seed}: flow {} k {} after {l}", e.flow, e.k);
                }
                last.insert(e.flow, e.k);
            }
            let all: std::collections::HashSet<Id> = a.iter().map(|e| e.id).collect();
            assert_eq!(all.len(), a.len(), "seed {seed}: duplicates");
        }
    }

    /// A symbol with two packets of one flow, buffered behind a given-up hole: the frontier's release of the first
    /// cascades the second; each goes out once and nothing leaks.
    #[test]
    fn two_packets_of_a_flow_in_a_symbol_behind_a_hole_release_once() {
        // seq 0: A0 (never arrives); seq 1: A1, A2 (both held behind A0).
        let stamps: Vec<Vec<(u16, u64)>> = vec![vec![(10, 0)], vec![(10, 1), (10, 2)]];
        let mut rig = Rig::new(ReorderBuffer::new(10, 100), true, stamps);
        rig.arrive(0, 1, 0);
        assert!(rig.out.is_empty());
        rig.expire(1, 50);
        let ks: Vec<u64> = rig.out.iter().map(|e| e.k).collect();
        assert_eq!(ks, vec![1, 2], "each once, in order");
        assert!(rig.fo.early.is_empty() && rig.fo.held.is_empty(), "no leaked state");
    }

    #[test]
    fn unframable_symbol_is_an_error_and_changes_nothing() {
        let mut fo = FlowOrder::new();
        let bad = Bytes::from(vec![5u8, 0, 0, 0]);
        let mut out = Vec::new();
        assert!(fo.on_buffered(3, &bad, &mut out).is_err());
        assert!(fo.on_frontier(3, &bad, &mut out).is_err());
        assert!(out.is_empty() && fo.early.is_empty());
    }
}
