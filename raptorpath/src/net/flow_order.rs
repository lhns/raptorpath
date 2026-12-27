//! Per-flow delivery order (ADR-0096) with the order hold H (ADR-0097): the receiver layer on top of the reorder
//! buffer.
//!
//! Every framed packet carries `(f, k)` (`net::framing`): the sender's flow-queue index and that flow's packet
//! counter. A packet is released when its own symbol is available and either every earlier packet of its flow
//! has been released, or the tunnel-wide frontier `F` (the reorder buffer's `next_deliver_seq`, give-up
//! included) has passed its seq, or the gap in front of it has been open for H (paper §3.8.1):
//!
//! ```text
//! t_rel(p) = max( t_avail(p), min( F(s_p), t_rel(f_p, k_p - 1), t_det(f_p, k_p) + H ) )     t_rel(f, -1) = -inf
//! t_det(f, k) = min{ t_avail(q) : q of flow f, k_q >= k }
//! ```
//!
//! H = inf is ADR-0096's rule; H = 0 releases every packet on arrival. A gap packet that arrives after its gap was
//! passed is released on arrival (late, out of order). The frontier, the ACK and the retention stay tunnel-wide
//! and unchanged. This file reads no ρ, δ, hint, path count, env or clock (the caller passes `now`), and
//! compares H with no literal: one rule for every flow and every H.

use std::collections::{BTreeSet, HashMap, VecDeque};
use std::time::{Duration, Instant};

use bytes::Bytes;

use super::framing::{unframe, Unframable};

/// A packet released to the consumer, with the seq of the symbol it came in and its flow.
pub(crate) struct Released {
    pub seq: u64,
    pub flow: u16,
    pub pkt: Bytes,
}

pub(crate) struct FlowOrder {
    /// The order hold H in seconds, on [0, inf] (`PeerConfig::order_hold_s`).
    hold_s: f64,
    /// 1 + the highest k released, per flow (absent = 0).
    next_k: HashMap<u16, u64>,
    /// `(f, k)` -> (seq, packet index, payload) of an unreleased packet of a buffered symbol.
    held: HashMap<(u16, u64), (u64, u16, Bytes)>,
    /// Seq of a buffered symbol -> the packet indices released before `F` passed it. An entry exists for every
    /// buffered seq until `F` passes it.
    early: HashMap<u64, Vec<u16>>,
    /// Held packets in arrival order, `(t_avail, f, k)`: the hold timers. The front live entry is the oldest
    /// open gap's `t_det`. An entry whose packet has left `held` is stale and dropped when it reaches the front.
    arrivals: VecDeque<(Instant, u16, u64)>,
    /// Per flow, the k's the hold passed that have not arrived yet (absent = none).
    gaps: HashMap<u16, BTreeSet<u64>>,
    /// Packets released ahead of the frontier (ADR-0096 executes witness).
    pub early_n: u64,
    /// Packets released by the frontier passing their symbol.
    pub frontier_n: u64,
    /// Packets released while an earlier packet of their flow that the hold passed was still missing
    /// (ADR-0097 witness: 0 at H = inf).
    pub ahead_n: u64,
    /// Packets released after a later packet of their flow: RFC 4737 §3.3's reordered packets (k below the
    /// flow's next expected), summed over flows. 0 at H = inf and ρ = 1.
    pub late_n: u64,
}

impl FlowOrder {
    pub(crate) fn new(hold_s: f64) -> Self {
        Self {
            hold_s,
            next_k: HashMap::new(),
            held: HashMap::new(),
            early: HashMap::new(),
            arrivals: VecDeque::new(),
            gaps: HashMap::new(),
            early_n: 0,
            frontier_n: 0,
            ahead_n: 0,
            late_n: 0,
        }
    }

    /// A symbol entered the reorder buffer above the frontier at `now`: release each packet whose flow
    /// predecessor is out, hold the rest, then release whatever the hold makes due.
    pub(crate) fn on_buffered(
        &mut self,
        seq: u64,
        sym: &Bytes,
        now: Instant,
        out: &mut Vec<Released>,
    ) -> Result<(), Unframable> {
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
                self.note_release(p.flow, p.k);
                self.early.get_mut(&seq).expect("inserted above").push(i);
                self.early_n += 1;
                self.cascade(p.flow, out);
            } else {
                self.held.insert((p.flow, p.k), (seq, i, payload));
                self.arrivals.push_back((now, p.flow, p.k));
            }
        }
        self.sweep(now, out);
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
            self.note_release(p.flow, p.k);
            self.frontier_n += 1;
            self.cascade(p.flow, out);
        }
        self.early.remove(&seq);
        Ok(())
    }

    /// The hold term: release, in k order, every held packet whose gap has been open for H at `now`. A held
    /// packet's timer is its own arrival; when it fires, its flow is passed up to its k (every held packet below
    /// it shares that `t_det`), then the consecutive successors follow.
    pub(crate) fn sweep(&mut self, now: Instant, out: &mut Vec<Released>) {
        while let Some(&(t, f, k)) = self.arrivals.front() {
            if !self.held.contains_key(&(f, k)) {
                self.arrivals.pop_front();
                continue;
            }
            // One due instant for the sweep and the timer (`next_due`): at H = inf there is none.
            if self.due_at(t).is_none_or(|d| now < d) {
                return;
            }
            self.arrivals.pop_front();
            self.pass(f, k, out);
        }
    }

    /// The instant the oldest open gap's hold ends: `t_det + H`. `None` when nothing is held, and when the
    /// instant is not representable (H = inf, by arithmetic): no timer is armed.
    pub(crate) fn next_due(&mut self) -> Option<Instant> {
        while let Some(&(_, f, k)) = self.arrivals.front() {
            if self.held.contains_key(&(f, k)) {
                break;
            }
            self.arrivals.pop_front();
        }
        let &(t, ..) = self.arrivals.front()?;
        self.due_at(t)
    }

    /// `t + H`, or `None` when it is not representable (H = inf): the one computation of a hold's end, so the
    /// timer never wakes before the sweep would release.
    fn due_at(&self, t: Instant) -> Option<Instant> {
        t.checked_add(Duration::try_from_secs_f64(self.hold_s).ok()?)
    }

    /// Pass `flow`'s gaps up to `k`: release its held packets up to `k` in k order, remember the missing ones.
    fn pass(&mut self, flow: u16, k: u64, out: &mut Vec<Released>) {
        let next = self.next_k.get(&flow).copied().unwrap_or(0);
        for j in next..=k {
            match self.held.remove(&(flow, j)) {
                Some((seq, i, pkt)) => {
                    out.push(Released { seq, flow, pkt });
                    self.early.entry(seq).or_default().push(i);
                    self.early_n += 1;
                    self.note_release(flow, j);
                }
                None => {
                    self.gaps.entry(flow).or_default().insert(j);
                }
            }
        }
        self.cascade(flow, out);
    }

    /// Book one release of `(flow, k)`: the flow's next k and the order gauges.
    fn note_release(&mut self, flow: u16, k: u64) {
        let next = self.next_k.get(&flow).copied().unwrap_or(0);
        if k < next {
            self.late_n += 1;
            if let Some(g) = self.gaps.get_mut(&flow) {
                g.remove(&k);
                if g.is_empty() {
                    self.gaps.remove(&flow);
                }
            }
        } else {
            self.ahead_n += self.gaps.contains_key(&flow) as u64;
            self.next_k.insert(flow, k + 1);
        }
    }

    /// Release the held successors of `flow`'s newest release, as far as they are consecutive.
    fn cascade(&mut self, flow: u16, out: &mut Vec<Released>) {
        loop {
            let next = self.next_k.get(&flow).copied().unwrap_or(0);
            let Some((seq, i, pkt)) = self.held.remove(&(flow, next)) else { return };
            out.push(Released { seq, flow, pkt });
            self.early.entry(seq).or_default().push(i);
            self.early_n += 1;
            self.note_release(flow, next);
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
            Self::with_hold(rb, layered, stamps, f64::INFINITY)
        }

        fn with_hold(rb: ReorderBuffer, layered: bool, stamps: Vec<Vec<(u16, u64)>>, hold_s: f64) -> Self {
            Self { rb, fo: FlowOrder::new(hold_s), layered, stamps, t0: Instant::now(), out: Vec::new() }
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
                self.fo.on_buffered(seq, &sym, self.at(ms), &mut rel).unwrap();
                self.emit(step, rel, None);
            }
        }

        /// The receiver's hold timer firing at `ms`.
        fn sweep(&mut self, step: usize, ms: u64) {
            let mut rel = Vec::new();
            self.fo.sweep(self.at(ms), &mut rel);
            self.emit(step, rel, None);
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
            rig.sweep(step, ms + 1);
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
        let mut fo = FlowOrder::new(f64::INFINITY);
        let bad = Bytes::from(vec![5u8, 0, 0, 0]);
        let mut out = Vec::new();
        assert!(fo.on_buffered(3, &bad, Instant::now(), &mut out).is_err());
        assert!(fo.on_frontier(3, &bad, &mut out).is_err());
        assert!(out.is_empty() && fo.early.is_empty());
    }
    // ── The order hold H (ADR-0097) ─────────────────────────────────────────────────────────────────────────

    /// Arrival at `2·i` ms for the i-th seq of `order`, the hold timer swept every ms; returns each released
    /// packet's (id, flow, k, release ms, arrival ms) in release order, and the rig.
    fn timeline(
        mk: &dyn Fn() -> ReorderBuffer,
        stamps: &[Vec<(u16, u64)>],
        order: &[u64],
        hold_s: f64,
        expiring: bool,
    ) -> (Vec<(Id, u16, u64, u64, u64)>, Rig) {
        let mut rig = Rig::with_hold(mk(), true, stamps.to_vec(), hold_s);
        let mut arr: HashMap<u64, u64> = HashMap::new();
        let end = order.len() as u64 * 2 + 1100;
        let mut next = order.iter().copied().enumerate().peekable();
        for ms in 0..=end {
            rig.sweep(ms as usize, ms);
            while let Some(&(i, seq)) = next.peek() {
                if (i as u64) * 2 != ms {
                    break;
                }
                arr.insert(seq, ms);
                rig.arrive(ms as usize, seq, ms);
                next.next();
            }
            if expiring {
                rig.expire(ms as usize, ms);
            }
        }
        let out = rig.out.iter().map(|e| (e.id, e.flow, e.k, e.step as u64, arr[&e.id.seq])).collect();
        (out, rig)
    }

    /// RFC 4737 §3.3 per flow: a packet is reordered when its k is below 1 + the highest k released before it.
    fn reordered(out: &[(Id, u16, u64, u64, u64)]) -> u64 {
        let mut next: HashMap<u16, u64> = HashMap::new();
        let mut n = 0;
        for &(_, f, k, ..) in out {
            let e = next.entry(f).or_insert(0);
            if k < *e {
                n += 1;
            } else {
                *e = k + 1;
            }
        }
        n
    }

    /// H = inf: no timer is ever armed, the hold never fires, and every release is ADR-0096's (the property
    /// tests above run at H = inf through the same sweep).
    #[test]
    fn hold_inf_arms_no_timer_and_is_adr_0096() {
        for seed in 1..=200u64 {
            let mut rng = Rng(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1);
            let nsym = 4 + rng.below(30);
            let nflows = 2 + rng.below(4);
            let stamps = stream(&mut rng, nsym, nflows);
            let mut order: Vec<u64> = (0..nsym).collect();
            shuffle(&mut rng, &mut order);
            let (a, mut rig) = timeline(&reliable, &stamps, &order, f64::INFINITY, false);
            assert!(rig.fo.next_due().is_none(), "seed {seed}: a timer at H = inf");
            assert_eq!((rig.fo.ahead_n, rig.fo.late_n), (0, 0), "seed {seed}");
            assert_eq!(reordered(&a), 0, "seed {seed}: strict per-flow order");
            // The same arrivals without any sweep: identical releases, at identical instants.
            let mut bare = Rig::new(reliable(), true, stamps.clone());
            for (i, &seq) in order.iter().enumerate() {
                bare.arrive(i * 2, seq, i as u64 * 2);
            }
            let b: Vec<(Id, u64)> = bare.out.iter().map(|e| (e.id, e.step as u64)).collect();
            assert_eq!(a.iter().map(|e| (e.0, e.3)).collect::<Vec<_>>(), b, "seed {seed}");
        }
    }

    /// H = 0, ρ = 1 and ρ < 1: every packet is released at its own symbol's arrival, exactly once; the only
    /// out-of-k-order packets are gap packets that arrived after a successor (counted by `late_n`).
    #[test]
    fn hold_zero_releases_every_packet_on_arrival() {
        let mut late_total = 0;
        for seed in 1..=300u64 {
            let mut rng = Rng(seed.wrapping_mul(0xD1B5_4A32_D192_ED03) | 1);
            let nsym = 4 + rng.below(30);
            let nflows = 1 + rng.below(5);
            let stamps = stream(&mut rng, nsym, nflows);
            let mut order: Vec<u64> = (0..nsym).collect();
            shuffle(&mut rng, &mut order);
            for (mk, expiring) in [(&reliable as &dyn Fn() -> ReorderBuffer, false), (&evict, true)] {
                let (a, rig) = timeline(mk, &stamps, &order, 0.0, expiring);
                let total: usize = stamps.iter().map(Vec::len).sum();
                assert_eq!(a.len(), total, "seed {seed}: every packet once");
                let ids: std::collections::HashSet<Id> = a.iter().map(|e| e.0).collect();
                assert_eq!(ids.len(), total, "seed {seed}: duplicates");
                for e in &a {
                    assert_eq!(e.3, e.4, "seed {seed}: {:?} not released on arrival", e.0);
                }
                assert_eq!(rig.fo.late_n, reordered(&a), "seed {seed}: late_n is RFC 4737's count");
                assert!(rig.fo.held.is_empty() && rig.fo.arrivals.is_empty(), "seed {seed}: H = 0 holds nothing");
                assert!(rig.fo.gaps.is_empty(), "seed {seed}: every passed gap was filled (all arrive)");
                late_total += rig.fo.late_n;
            }
        }
        assert!(late_total > 0, "the property test never delivered a gap packet late");
    }

    /// The timer belongs to the gap: k0 missing, k2 arrives at 10 ms, k1 at 11 ms, H = 5 ms. Both go at 15 ms,
    /// in k order; k0 arriving at 20 ms is delivered at once, late.
    #[test]
    fn the_hold_timer_belongs_to_the_gap_and_the_gap_packet_is_delivered_late() {
        let stamps: Vec<Vec<(u16, u64)>> = vec![vec![(10, 0)], vec![(10, 1)], vec![(10, 2)]];
        let mut rig = Rig::with_hold(reliable(), true, stamps, 0.005);
        rig.arrive(10, 2, 10);
        assert_eq!(rig.fo.next_due(), Some(rig.at(15)));
        rig.arrive(11, 1, 11);
        assert_eq!(rig.fo.next_due(), Some(rig.at(15)), "k1's wait is counted from k2's arrival");
        rig.sweep(14, 14);
        assert!(rig.out.is_empty(), "held before t_det + H");
        rig.sweep(15, 15);
        let got: Vec<(u64, usize)> = rig.out.iter().map(|e| (e.k, e.step)).collect();
        assert_eq!(got, vec![(1, 15), (2, 15)], "released together, in k order");
        assert_eq!(rig.fo.next_due(), None);
        rig.arrive(20, 0, 20);
        let got: Vec<(u64, usize)> = rig.out.iter().map(|e| (e.k, e.step)).collect();
        assert_eq!(got, vec![(1, 15), (2, 15), (0, 20)], "the gap packet on arrival");
        assert_eq!((rig.fo.ahead_n, rig.fo.late_n), (2, 1));
        assert!(rig.fo.gaps.is_empty() && rig.fo.held.is_empty() && rig.fo.early.is_empty());
    }

    /// A hold that is not a whole number of nanoseconds: the timer's instant is exactly when the sweep releases,
    /// so a wake at `next_due` never finds nothing due.
    #[test]
    fn the_timer_and_the_sweep_agree_on_the_due_instant() {
        for h in [1.5e-9, 0.0015000000001, 0.0123456789012, 1.0 / 3.0] {
            let stamps: Vec<Vec<(u16, u64)>> = vec![vec![(10, 0)], vec![(10, 1)]];
            let mut rig = Rig::with_hold(reliable(), true, stamps, h);
            rig.arrive(0, 1, 3);
            let due = rig.fo.next_due().expect("a held packet arms the timer");
            let mut rel = Vec::new();
            rig.fo.sweep(due - Duration::from_nanos(1), &mut rel);
            assert!(rel.is_empty(), "H {h}: released before its due instant");
            rig.fo.sweep(due, &mut rel);
            assert_eq!(rel.len(), 1, "H {h}: the wake at next_due releases");
            assert_eq!(rig.fo.next_due(), None);
        }
    }

    /// Between the ends, at ρ = 1: each packet's release is non-decreasing in H, never more than H after its
    /// arrival, equal to its arrival at H = 0 and to ADR-0096's at H = inf; every packet exactly once.
    #[test]
    fn release_is_monotone_in_h_and_waits_at_most_h() {
        let grid_ms = [0.0, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 40.0, f64::INFINITY];
        for seed in 1..=150u64 {
            let mut rng = Rng(seed.wrapping_mul(0xA24B_AED4_963E_E407) | 1);
            let nsym = 4 + rng.below(30);
            let nflows = 1 + rng.below(5);
            let stamps = stream(&mut rng, nsym, nflows);
            let mut order: Vec<u64> = (0..nsym).collect();
            shuffle(&mut rng, &mut order);
            let total: usize = stamps.iter().map(Vec::len).sum();
            let mut prev: Option<HashMap<Id, u64>> = None;
            for &h in &grid_ms {
                let (a, rig) = timeline(&reliable, &stamps, &order, h / 1000.0, false);
                assert_eq!(a.len(), total, "seed {seed} H {h}: every packet");
                let rel: HashMap<Id, u64> = a.iter().map(|e| (e.0, e.3)).collect();
                assert_eq!(rel.len(), total, "seed {seed} H {h}: exactly once");
                for e in &a {
                    assert!((e.3 - e.4) as f64 <= h, "seed {seed} H {h}: {:?} waited {} ms", e.0, e.3 - e.4);
                }
                if let Some(p) = &prev {
                    for (id, t) in &rel {
                        assert!(*t >= p[id], "seed {seed} H {h}: {id:?} released earlier than at a smaller H");
                    }
                }
                assert!(rig.fo.held.is_empty() && rig.fo.gaps.is_empty(), "seed {seed} H {h}: leaked state");
                prev = Some(rel);
            }
        }
    }

    /// ADR-0098: the sender's floor passes a seq that never arrives. Flow A's packet is in seq 0 (lost); A's later
    /// packets (seqs 2 and 4) are held behind it at H = inf, flow B's (seqs 1 and 3) are already out. The floor
    /// (`pass_below` + `on_frontier`) releases A's held packets in k order, at H = inf, without the hold timer.
    #[test]
    fn floor_releases_a_flow_held_behind_a_passed_seq() {
        let stamps: Vec<Vec<(u16, u64)>> = vec![vec![(3, 0)], vec![(4, 0)], vec![(3, 1)], vec![(4, 1)], vec![(3, 2)]];
        let mut rb = ReorderBuffer::new_reliable();
        let mut fo = FlowOrder::new(f64::INFINITY);
        let t0 = Instant::now();
        let mut out = Vec::new();
        for seq in 1..=4u64 {
            let sym = symbol(seq, &stamps[seq as usize]);
            assert!(rb.push(seq, sym.clone()).is_empty(), "held behind the hole at seq 0");
            fo.on_buffered(seq, &sym, t0, &mut out).unwrap();
        }
        let ids: Vec<Id> = out.iter().map(|r| id_of(&r.pkt)).collect();
        assert_eq!(ids, vec![Id { seq: 1, idx: 0 }, Id { seq: 3, idx: 0 }], "only flow B is out");
        assert_eq!(fo.held.len(), 2, "flow A's two later packets wait behind A's missing k = 0");
        out.clear();
        // The floor: seq 0 was given up.
        let passed = rb.pass_below(5);
        assert_eq!(passed.iter().map(|(s, ..)| *s).collect::<Vec<_>>(), vec![1, 2, 3, 4]);
        for (seq, data, _) in passed {
            fo.on_frontier(seq, &data, &mut out).unwrap();
        }
        let ids: Vec<Id> = out.iter().map(|r| id_of(&r.pkt)).collect();
        assert_eq!(ids, vec![Id { seq: 2, idx: 0 }, Id { seq: 4, idx: 0 }], "A's packets, in k order");
        assert!(fo.held.is_empty() && fo.early.is_empty(), "no state left behind the floor");
        assert_eq!(rb.next_deliver_seq(), 5);
    }
}
