//! The local-drop log (paper §11.3, "the local-drop law";
//! `docs/derivations/loss-feed-local-drops.md` §4).
//!
//! A datagram takes its per-path sequence (`path_seq`) before the sender
//! hands it to quinn, and quinn's datagram queue evicts its OLDEST entries
//! until the new one fits (quinn-proto 0.11.19 `datagrams.rs`
//! `make_space_for`: `while memory_used + len + META > cap { pop_front }`,
//! then `push_back`; `memory_used` charges each queued datagram its payload
//! plus [`QUINN_DGRAM_META`], see [`quinn_cost`]). quinn counts nothing, and
//! the receiver's tracker charges the evicted sequence as a gap.
//! The path's I/O owner — the only caller of `send_datagram` on its
//! connection — therefore keeps [`DropMirror`], a mirror of the datagrams it
//! believes quinn still queues, and replays quinn's rule on it before every
//! hand-off that could evict. Each replayed eviction of a data datagram is
//! logged with its sequence ([`DropLog`]); control datagrams carry
//! [`NO_SEQ`] and are only counted.
//!
//! The mirror is resynced from quinn before a replay: from its free space
//! (`cap − memory_used − META`, exact while it is above 0) or, when that
//! reads 0 (it saturates), from quinn's transmitted DATAGRAM count.
//!
//! **The race, and what is exact.** The connection driver is a separate
//! task and holds quinn's lock across up to 20 transmits, so it can transmit
//! between the owner's read and its hand-off. The replay then logs a
//! datagram that was in fact transmitted (a false drop) in place of the
//! eviction quinn no longer needs; quinn never sits over capacity (it makes
//! room before it pushes), so the mirror again holds quinn's queue and the
//! false drop stays an over-count. (Under quinn-proto 0.11.14, which evicted
//! only once over capacity, the mirror was left one entry short and quinn's
//! next eviction cancelled it.) A later resync from the transmitted count
//! retires one entry too many and cancels it in the COUNT, with the logged
//! SEQUENCES shifted by one. A false drop not cancelled before the queue
//! drains is found at the drain: when quinn's
//! queue reads empty, the evictions logged since the start must equal the
//! datagrams quinn accepted minus those it transmitted; the difference is
//! the net over-count `ldr`, and the mirror is reset there. So the count is
//! exact up to `ldr` (checked at every drain), and tags may shift by a few
//! sequences per race.

use std::collections::VecDeque;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// The tag of a datagram that carries no per-path sequence (control lane).
pub const NO_SEQ: u64 = u64::MAX;

/// The metadata quinn charges per queued datagram against its send buffer:
/// `size_of::<Datagram>()`, a struct of one `Bytes` (quinn-proto ≥ 0.11.17
/// `datagrams.rs` `memory_used`; ≥ 0.11.18 also in
/// `datagram_send_buffer_space()`). Pinned against a live quinn connection by
/// `quinn_reads_empty_at_cap_minus_meta`.
pub const QUINN_DGRAM_META: usize = std::mem::size_of::<bytes::Bytes>();

/// The bytes a queued datagram of payload `len` occupies in quinn's send
/// buffer.
#[inline]
pub fn quinn_cost(len: usize) -> usize {
    len + QUINN_DGRAM_META
}

/// quinn's datagram queue is empty, read off `datagram_send_buffer_space()`
/// (`cap − memory_used − META`, saturating): it reads `cap − META` exactly
/// when nothing is queued, and any queued datagram costs at least META more.
#[inline]
pub fn quinn_queue_empty(space: usize, cap: usize) -> bool {
    space.saturating_add(QUINN_DGRAM_META) >= cap
}

/// The owner's replay of quinn's datagram send queue.
#[derive(Default, Debug)]
pub struct DropMirror {
    /// `(len, tag)` of every datagram handed and not yet retired, oldest first.
    q: VecDeque<(u32, u64)>,
    /// Sum of [`quinn_cost`]`(len)` over `q`: quinn's `memory_used`.
    bytes: usize,
    /// Entries retired as transmitted, against quinn's `frame_tx.datagram`.
    retired_tx: u64,
    /// The last hand-off read quinn, so the mirror held quinn's queue when
    /// it ended (races aside): a later full read then needs no `stats()`
    /// unless [`Self::full_is_ambiguous`].
    synced: bool,
    /// Hand-offs quinn accepted (the drain check's `accepted`). Owner-local:
    /// only the owner reads it.
    pub accepted: u64,
    /// Evictions logged before this connection generation (the drain check
    /// counts this generation's only: `accepted` and quinn's `tx` restart).
    logged_base: u64,
}

impl DropMirror {
    /// Whether quinn's hand-off of a `len`-byte datagram may evict: only if
    /// it does not fit beside the queue, and the mirror never holds less
    /// than quinn does (it only lags in retiring what quinn transmitted).
    #[inline]
    pub fn may_evict(&self, cap: usize, len: usize) -> bool {
        self.bytes + quinn_cost(len) > cap
    }

    /// A datagram quinn accepted.
    #[inline]
    pub fn push(&mut self, len: usize, tag: u64) {
        self.q.push_back((len as u32, tag));
        self.bytes += quinn_cost(len);
    }

    /// Resync from quinn's free space `sp > 0`, i.e. quinn holds exactly
    /// `cap − META − sp` bytes: retire front entries as transmitted until the
    /// mirror holds that much. Returns `true` when the mirror holds less than
    /// quinn (an uncancelled false drop; counted only at the next drain).
    pub fn sync_space(&mut self, cap: usize, sp: usize) -> bool {
        let occ = cap.saturating_sub(QUINN_DGRAM_META).saturating_sub(sp);
        while self.bytes > occ {
            let (len, _) = self.q.pop_front().expect("bytes > 0 implies an entry");
            self.bytes -= quinn_cost(len as usize);
            self.retired_tx += 1;
        }
        self.bytes < occ
    }

    /// Resync from quinn's transmitted DATAGRAM count `tx` (monotone):
    /// retire `tx − retired` front entries (as many as the mirror holds).
    /// Returns the shortfall; it is not a count of false drops (a false drop
    /// can be cancelled by a later missed eviction) — `drained` is.
    pub fn sync_tx(&mut self, tx: u64) -> u64 {
        let n = tx.saturating_sub(self.retired_tx);
        let k = (n as usize).min(self.q.len());
        for _ in 0..k {
            let (len, _) = self.q.pop_front().expect("k ≤ len");
            self.bytes -= quinn_cost(len as usize);
        }
        self.retired_tx = self.retired_tx.max(tx);
        self.synced = false;
        n - k as u64
    }

    /// quinn's queue reads full (space 0, i.e. it holds at least
    /// `cap − META`) and the mirror held quinn's queue after the last
    /// hand-off, `bytes ≤ cap` (quinn makes room before it pushes). Since
    /// then the driver transmitted some `k ≥ 0` front entries. Reading full
    /// with `k ≥ 1` needs the front entry's cost within
    /// `bytes − (cap − META)`; when it is not, `k = 0` and the mirror is
    /// quinn's queue, and only otherwise is the transmitted count needed.
    /// (Every cost is above META, so with non-empty datagrams this never
    /// holds; a zero-length front entry at `bytes = cap` would.)
    pub fn full_is_ambiguous(&self, cap: usize) -> bool {
        let slack = self.bytes.saturating_sub(cap.saturating_sub(QUINN_DGRAM_META));
        self.q.front().is_some_and(|&(len, _)| quinn_cost(len as usize) <= slack)
    }

    /// quinn's own eviction loop for a `len`-byte hand-off, replayed:
    /// `while bytes + cost(len) > cap: pop_front`. `dropped` gets each
    /// evicted entry's tag.
    pub fn evict(&mut self, cap: usize, len: usize, mut dropped: impl FnMut(u64)) {
        while self.bytes + quinn_cost(len) > cap {
            let Some((l, tag)) = self.q.pop_front() else { break };
            self.bytes -= quinn_cost(l as usize);
            dropped(tag);
        }
    }

    /// quinn's queue read empty ([`quinn_queue_empty`]) at transmitted count `tx`:
    /// nothing is queued, so reset the mirror. Returns the net over-count of
    /// the evictions logged so far: `logged − (accepted − tx)`.
    pub fn drained(&mut self, tx: u64, logged: u64) -> i64 {
        self.q.clear();
        self.bytes = 0;
        self.retired_tx = tx;
        self.synced = false;
        logged.saturating_sub(self.logged_base) as i64 - self.accepted.saturating_sub(tx) as i64
    }

    /// The connection is replaced (a rejoin swap) and quinn's queue goes with
    /// it: retire what that generation transmitted (its final `tx`), log the
    /// rest as dropped (closed with the connection, never sent), and start the
    /// next generation empty, with `accepted` and the transmitted count from
    /// zero (the drain check then counts this generation's evictions only).
    pub fn close_generation(&mut self, log: &DropLog, tx: u64) {
        self.sync_tx(tx);
        for (_, tag) in self.q.drain(..) {
            log.drop(tag, DropKind::Evicted);
        }
        *self = DropMirror { logged_base: log.data.load(Relaxed) + log.ctrl.load(Relaxed), ..DropMirror::default() };
    }

    pub fn len(&self) -> usize {
        self.q.len()
    }

    pub fn is_empty(&self) -> bool {
        self.q.is_empty()
    }
}

/// One path's drop log: the sequences of data datagrams that took a
/// `path_seq` and never reached the wire, waiting for the sender's loss feed
/// (`PathState::local_drop_match`), and the `[DIAG] ld<i>` counters.
#[derive(Default)]
pub struct DropLog {
    seqs: parking_lot::Mutex<Vec<u64>>,
    /// Data datagrams quinn evicted (replayed).
    pub data: AtomicU64,
    /// Control datagrams quinn evicted (counted, never logged).
    pub ctrl: AtomicU64,
    /// Hand-offs quinn rejected (`send_datagram` Err).
    pub rejected: AtomicU64,
    /// Datagrams staged by a producer that never reached quinn (too large
    /// at staging, or orphaned with a removed path).
    pub staged: AtomicU64,
    /// `ldr`: the net over-count of logged evictions found at the latest
    /// drain (logged − (accepted − transmitted)); 0 when exact.
    pub race: std::sync::atomic::AtomicI64,
}

/// Why a datagram never reached the wire.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DropKind {
    Evicted,
    Rejected,
    Staged,
}

impl DropLog {
    /// Log one datagram with tag `tag` that will never reach the wire.
    pub fn drop(&self, tag: u64, kind: DropKind) {
        match kind {
            DropKind::Evicted if tag == NO_SEQ => {
                self.ctrl.fetch_add(1, Relaxed);
                return;
            }
            DropKind::Evicted => self.data.fetch_add(1, Relaxed),
            DropKind::Rejected => self.rejected.fetch_add(1, Relaxed),
            DropKind::Staged => self.staged.fetch_add(1, Relaxed),
        };
        if tag != NO_SEQ {
            self.seqs.lock().push(tag);
        }
    }

    /// Move the logged sequences into `out` (the sender's loss feed).
    pub fn drain_into(&self, out: &mut Vec<u64>) {
        let mut g = self.seqs.lock();
        if !g.is_empty() {
            out.append(&mut g);
        }
    }

    /// `[DIAG] ld<i>=<data>/<ctrl>/<rejected>/<staged> ldr<i>=<race>`.
    pub fn counts(&self) -> (u64, u64, u64, u64, i64) {
        (
            self.data.load(Relaxed),
            self.ctrl.load(Relaxed),
            self.rejected.load(Relaxed),
            self.staged.load(Relaxed),
            self.race.load(Relaxed),
        )
    }

    /// The drain check (see the module doc): call when quinn's queue reads
    /// empty, with its transmitted DATAGRAM count.
    pub fn on_drained(&self, m: &mut DropMirror, tx: u64) {
        let logged = self.data.load(Relaxed) + self.ctrl.load(Relaxed);
        let over = m.drained(tx, logged);
        self.race.store(over, Relaxed);
    }
}

/// One hand-off on the owner, around quinn. When the mirror says quinn may
/// evict, quinn's state is read BEFORE the hand-off (the eviction is decided
/// against the state on entry) and the mirror resynced; the eviction is
/// replayed only AFTER quinn accepted the datagram (quinn returns its errors
/// before its eviction loop). A full read after a hand-off that read quinn
/// costs no `stats()` unless [`DropMirror::full_is_ambiguous`]. `space` and `tx` read quinn
/// (`datagram_send_buffer_space()`, `stats().frame_tx.datagram`; `space` may
/// return a value the caller already read); `send` hands the datagram.
/// Returns `send`'s result.
pub fn hand_off<E>(
    m: &mut DropMirror,
    log: &DropLog,
    cap: usize,
    len: usize,
    tag: u64,
    space: impl FnOnce() -> usize,
    tx: impl FnOnce() -> u64,
    send: impl FnOnce() -> Result<(), E>,
) -> Result<(), E> {
    let read = m.may_evict(cap, len);
    if read {
        let sp = space();
        if sp > 0 {
            m.sync_space(cap, sp);
        } else if !m.synced || m.full_is_ambiguous(cap) {
            m.sync_tx(tx());
        }
    }
    let r = send();
    m.synced = read;
    match &r {
        Ok(()) => {
            m.accepted += 1;
            m.evict(cap, len, |t| log.drop(t, DropKind::Evicted));
            m.push(len, tag);
        }
        Err(_) => log.drop(tag, DropKind::Rejected),
    }
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A model of quinn's queue (quinn-proto 0.11.19 `datagrams.rs` send,
    /// `make_space_for`, write and `datagram_send_buffer_space`), to run the
    /// mirror against. `total` is quinn's `memory_used`.
    struct Quinn {
        q: VecDeque<(usize, u64)>,
        total: usize,
        cap: usize,
        tx: u64,
        evicted: Vec<u64>,
    }

    impl Quinn {
        fn new(cap: usize) -> Self {
            Self { q: VecDeque::new(), total: 0, cap, tx: 0, evicted: Vec::new() }
        }
        fn send(&mut self, len: usize, tag: u64) -> Result<(), ()> {
            if len > self.cap.saturating_sub(QUINN_DGRAM_META) {
                return Err(()); // TooLarge
            }
            while self.total + quinn_cost(len) > self.cap {
                let Some((l, t)) = self.q.pop_front() else { break };
                self.total -= quinn_cost(l);
                self.evicted.push(t);
            }
            self.total += quinn_cost(len);
            self.q.push_back((len, tag));
            Ok(())
        }
        fn transmit(&mut self, n: usize) {
            for _ in 0..n {
                if let Some((l, _)) = self.q.pop_front() {
                    self.total -= quinn_cost(l);
                    self.tx += 1;
                }
            }
        }
        fn space(&self) -> usize {
            self.cap.saturating_sub(self.total).saturating_sub(QUINN_DGRAM_META)
        }
    }

    fn run(seq: &[(usize, u64, usize)], cap: usize) -> (Vec<u64>, DropLog, Quinn) {
        let mut m = DropMirror::default();
        let log = DropLog::default();
        let mut q = Quinn::new(cap);
        for &(len, tag, transmit_before) in seq {
            q.transmit(transmit_before);
            let (sp, tx) = (q.space(), q.tx);
            let _ = hand_off(&mut m, &log, cap, len, tag, || sp, || tx, || q.send(len, tag));
        }
        let mut got = Vec::new();
        log.drain_into(&mut got);
        (got, log, q)
    }

    /// The replay logs exactly quinn's evicted data datagrams, with their
    /// sequences, when nothing transmits between the read and the hand-off.
    #[test]
    fn the_replay_logs_exactly_what_quinn_evicts() {
        // 1200-byte data datagrams with sequences, a 60-byte control datagram
        // after each (the ack lane of a two-way leg), a 12 000-byte queue, and
        // quinn transmitting 1 datagram per 3 hand-offs.
        let mut seq = Vec::new();
        for s in 0..400u64 {
            seq.push((1200, s, usize::from(s % 3 == 0)));
            seq.push((60, NO_SEQ, 0));
        }
        let (got, log, q) = run(&seq, 12_000);
        let want: Vec<u64> = q.evicted.iter().copied().filter(|&t| t != NO_SEQ).collect();
        assert!(!want.is_empty(), "the cell must evict");
        assert!(q.evicted.iter().any(|&t| t == NO_SEQ), "control datagrams must be evicted too");
        assert_eq!(got, want, "the data drop log is quinn's evicted data sequences, in order");
        let (d, c, r, s, race) = log.counts();
        assert_eq!(d as usize, want.len());
        assert_eq!(c as usize, q.evicted.len() - want.len(), "control evictions are counted, not logged");
        assert_eq!((r, s, race), (0, 0, 0));
    }

    /// The same at other capacities: with non-empty datagrams every full
    /// read after a synced hand-off skips the transmitted count (the
    /// unambiguous branch), and the log is still exactly quinn's evictions.
    #[test]
    fn the_replay_is_exact_without_the_transmitted_count_when_unambiguous() {
        for cap in [12_345usize, 4 << 20] {
            let mut seq = Vec::new();
            for s in 0..(cap as u64 / 1200 * 4) {
                seq.push((1200, s, usize::from(s % 3 == 0)));
                seq.push((60, NO_SEQ, 0));
            }
            let (got, log, q) = run(&seq, cap);
            let want: Vec<u64> = q.evicted.iter().copied().filter(|&t| t != NO_SEQ).collect();
            assert!(!want.is_empty(), "cap {cap}: the cell must evict");
            assert_eq!(got, want, "cap {cap}");
            assert_eq!(log.counts().4, 0);
        }
    }

    /// While quinn stays full with nothing transmitted, only the first full
    /// read (the mirror not yet synced) reads quinn's transmitted count.
    #[test]
    fn a_synced_full_queue_reads_no_transmitted_count() {
        // Two 1200 B entries fill it: the space reads 0.
        let cap = 2 * quinn_cost(1200) + QUINN_DGRAM_META;
        let mut m = DropMirror::default();
        let log = DropLog::default();
        let mut q = Quinn::new(cap);
        let mut tx_reads = 0;
        for s in 0..20u64 {
            let sp = q.space();
            hand_off(&mut m, &log, cap, 1200, s, || sp, || { tx_reads += 1; 0 }, || q.send(1200, s)).unwrap();
        }
        assert_eq!(tx_reads, 1);
        let mut got = Vec::new();
        log.drain_into(&mut got);
        assert_eq!(got, q.evicted);
    }

    /// A rejoin swap replaces the connection (ADR-0085): quinn's queue goes with
    /// the old one and the new one's transmitted count restarts at 0. The
    /// datagrams still queued at the swap are logged once (closed with the
    /// connection, never sent); the new generation's syncs against its own
    /// restarted count retire nothing they should not; and the next drain's
    /// check counts this generation's evictions only (`ldr` 0).
    #[test]
    fn a_replaced_connection_logs_its_queue_once_and_the_next_generation_starts_clean() {
        let cap = 6 * quinn_cost(1200);
        let mut m = DropMirror::default();
        let log = DropLog::default();
        // Generation 0: 10 hand-offs of 1200 B into a 6-entry queue, 2 transmitted
        // early: quinn evicts seqs 2 and 3, and seqs 4-9 are queued at the swap.
        let mut q = Quinn::new(cap);
        for s in 0..10u64 {
            if s == 2 {
                q.transmit(2);
            }
            let (sp, tx) = (q.space(), q.tx);
            hand_off(&mut m, &log, cap, 1200, s, || sp, || tx, || q.send(1200, s)).unwrap();
        }
        let queued: Vec<u64> = q.q.iter().map(|&(_, t)| t).collect();
        let evicted0 = q.evicted.clone();
        m.close_generation(&log, q.tx);
        let mut got = Vec::new();
        log.drain_into(&mut got);
        let mut want = evicted0.clone();
        want.extend(&queued);
        assert_eq!(evicted0, vec![2, 3]);
        assert_eq!(got, want, "quinn's evictions, then the queue closed with the connection, each once");
        assert!(m.is_empty() && m.accepted == 0);
        // Generation 1: a fresh quinn (tx from 0). The mirror's sync against
        // tx = 0 retires nothing; 4 hand-offs, 2 transmitted, then it drains.
        let mut q1 = Quinn::new(cap);
        for s in 10..14u64 {
            let (sp, tx) = (q1.space(), q1.tx);
            hand_off(&mut m, &log, cap, 1200, s, || sp, || tx, || q1.send(1200, s)).unwrap();
        }
        assert_eq!(m.sync_tx(q1.tx), 0, "the restarted count retires nothing");
        assert_eq!(m.len(), 4);
        q1.transmit(2);
        m.sync_tx(q1.tx);
        assert_eq!(m.len(), 2, "two retired against this generation's count");
        q1.transmit(100);
        log.on_drained(&mut m, q1.tx);
        let mut more = Vec::new();
        log.drain_into(&mut more);
        assert!(more.is_empty(), "nothing evicted in generation 1");
        assert_eq!(log.counts().4, 0, "ldr: the drain check counts this generation only");
    }

    /// No eviction, no read of quinn: below capacity the hand-off only pushes.
    #[test]
    fn below_capacity_quinn_is_not_read() {
        let mut m = DropMirror::default();
        let log = DropLog::default();
        for s in 0..9u64 {
            let r: Result<(), ()> = hand_off(&mut m, &log, 12_000, 1200, s, || panic!("space read"), || panic!("tx read"), || Ok(()));
            r.unwrap();
        }
        assert_eq!(m.len(), 9);
        assert_eq!(log.counts(), (0, 0, 0, 0, 0));
    }

    /// The saturated branch: with the queue byte-full the space reads 0 and
    /// the transmitted count resyncs the mirror.
    #[test]
    fn a_saturated_queue_resyncs_from_the_transmitted_count() {
        // Exactly-full queue: 10 entries cost cap − META, so space reads 0.
        let cap = 10 * quinn_cost(1200) + QUINN_DGRAM_META;
        let mut seq: Vec<(usize, u64, usize)> = (0..10u64).map(|s| (1200, s, 0)).collect();
        // Over: two more, then quinn transmits 3 and two more hand-offs.
        seq.push((1200, 10, 0));
        seq.push((1200, 11, 0));
        seq.push((1200, 12, 3));
        seq.push((1200, 13, 0));
        let (got, log, q) = run(&seq, cap);
        let want: Vec<u64> = q.evicted.clone();
        assert_eq!(got, want);
        assert_eq!(log.counts().4, 0, "no race in a single-threaded replay");
    }

    /// A rejected hand-off logs its sequence once and queues nothing.
    #[test]
    fn a_rejected_hand_off_is_a_drop() {
        let mut m = DropMirror::default();
        let log = DropLog::default();
        let r: Result<(), ()> = hand_off(&mut m, &log, 12_000, 1200, 7, || 0, || 0, || Err(()));
        assert!(r.is_err());
        let mut got = Vec::new();
        log.drain_into(&mut got);
        assert_eq!(got, vec![7]);
        assert_eq!(log.counts(), (0, 0, 1, 0, 0));
        assert!(m.is_empty());
    }

    /// The race: quinn transmits its front between the read and the
    /// hand-off. The replay logs that (transmitted) datagram as dropped (a
    /// false drop); quinn, which now has room, evicts nothing, so the mirror
    /// again holds quinn's queue.
    ///
    /// (a) Real evictions after it are replayed exactly (the mirror is not
    /// short, so nothing cancels): the log holds quinn's evictions plus the
    /// false drop, and the drain check finds the net over-count +1 (`ldr`).
    /// (b) With no eviction before the drain, the same: +1.
    #[test]
    fn a_false_drop_is_cancelled_by_the_next_eviction_or_found_at_the_drain() {
        fn race_then(evict_before_drain: bool) -> (Vec<u64>, Vec<u64>, i64) {
            let cap = 3 * quinn_cost(1200);
            let mut m = DropMirror::default();
            let log = DropLog::default();
            let mut q = Quinn::new(cap);
            let mut send = |m: &mut DropMirror, q: &mut Quinn, s: u64, race: bool| {
                let (sp, tx) = (q.space(), q.tx);
                if race {
                    q.transmit(1); // the driver, between the read and the hand-off
                }
                hand_off(m, &log, cap, 1200, s, || sp, || tx, || q.send(1200, s)).unwrap();
            };
            for s in 0..4u64 {
                send(&mut m, &mut q, s, false);
            }
            send(&mut m, &mut q, 4, true); // false drop of seq 0
            if evict_before_drain {
                for s in 5..8u64 {
                    send(&mut m, &mut q, s, false);
                }
            }
            q.transmit(100);
            log.on_drained(&mut m, q.tx);
            let mut got = Vec::new();
            log.drain_into(&mut got);
            (got, q.evicted.clone(), log.counts().4)
        }
        let (got, truth, ldr) = race_then(true);
        assert_eq!(got.len(), truth.len() + 1, "quinn's evictions plus the false drop");
        assert!(truth.iter().all(|t| got.contains(t)), "every real eviction is logged");
        assert_eq!(ldr, 1, "the false drop is the net over-count found at the drain");
        let (got, truth, ldr) = race_then(false);
        assert_eq!(got.len(), truth.len() + 1, "quinn's one eviction before the race plus the false drop");
        assert_eq!(ldr, 1, "the uncancelled false drop is the net over-count found at the drain");
    }

    /// The race on a real connection, two threads: the owner's loop hands
    /// off on one worker while quinn's driver transmits on another (a
    /// multi-thread runtime). After the queue drains, the evictions the
    /// replay logged equal those quinn made (accepted − transmitted) up to
    /// the drain check's `ldr`, which the check itself reports; and `ldr` is
    /// small against the evictions. `--ignored --nocapture` (needs loopback).
    #[test]
    #[ignore]
    fn the_replay_counts_quinns_evictions_under_a_live_driver() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let rt = tokio::runtime::Builder::new_multi_thread().worker_threads(2).enable_all().build().unwrap();
        rt.block_on(async {
            let (ep, c, _srv) = loopback(64 << 10).await;
            let cap = 64 << 10;
            let payload = bytes::Bytes::from(vec![0u8; 1200]);
            let log = std::sync::Arc::new(DropLog::default());
            let (log2, c2) = (log.clone(), c.clone());
            let owner = tokio::spawn(async move {
                let mut m = DropMirror::default();
                for s in 0..200_000u64 {
                    let _ = hand_off(&mut m, &log2, cap, 1200, s, || c2.datagram_send_buffer_space(), || c2.stats().frame_tx.datagram, || c2.send_datagram(payload.clone()));
                    if s % 64 == 0 {
                        tokio::task::yield_now().await; // let the driver run on either worker
                    }
                }
                m
            });
            let mut m = owner.await.unwrap();
            // Drain: wait until quinn's queue is empty.
            for _ in 0..2000 {
                if quinn_queue_empty(c.datagram_send_buffer_space(), cap) {
                    break;
                }
                tokio::time::sleep(std::time::Duration::from_millis(5)).await;
            }
            assert!(quinn_queue_empty(c.datagram_send_buffer_space(), cap), "the queue did not drain");
            let tx = c.stats().frame_tx.datagram;
            log.on_drained(&mut m, tx);
            let (d, ctl, _, _, ldr) = log.counts();
            let accepted = m.accepted;
            let truth = accepted - tx;
            println!("[DROPSTRESS] accepted={accepted} tx={tx} quinn_evicted={truth} logged={} ldr={ldr}", d + ctl);
            assert!(truth > 1000, "the stress must evict ({truth})");
            assert_eq!((d + ctl) as i64 - truth as i64, ldr, "logged − evicted is exactly the drain check's ldr");
            assert!(ldr.unsigned_abs() * 100 <= truth, "ldr {ldr} above 1 % of {truth} evictions");
            drop(ep);
        });
    }

    /// The accounting the mirror replays is quinn's own: on a live quinn
    /// connection the space reads `cap − META` with the queue empty, so
    /// [`quinn_queue_empty`] holds there, and each queued datagram takes
    /// [`quinn_cost`] off it (quinn 0.11.14 read `cap` and charged `len`; a
    /// quinn that changes its accounting again fails here first).
    #[tokio::test]
    async fn quinn_reads_empty_at_cap_minus_meta() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let cap = 64 << 10;
        let (ep, c, srv) = loopback(cap).await;
        let sp = c.datagram_send_buffer_space();
        assert_eq!(sp, cap - QUINN_DGRAM_META, "quinn's empty-queue space");
        assert!(quinn_queue_empty(sp, cap));
        // Two sends with no await between (the current-thread driver cannot
        // transmit): each costs its payload plus META.
        let payload = bytes::Bytes::from(vec![0u8; 1200]);
        c.send_datagram(payload.clone()).unwrap();
        assert_eq!(c.datagram_send_buffer_space(), cap - QUINN_DGRAM_META - quinn_cost(1200), "one queued");
        c.send_datagram(payload).unwrap();
        assert_eq!(c.datagram_send_buffer_space(), cap - QUINN_DGRAM_META - 2 * quinn_cost(1200), "two queued");
        assert!(!quinn_queue_empty(c.datagram_send_buffer_space(), cap));
        c.close(0u32.into(), b"");
        drop(ep);
        srv.abort();
    }

    /// A zero-length front entry at a full mirror is the one ambiguous full
    /// read (its transmission leaves quinn still reading 0); every non-empty
    /// front entry is not.
    #[test]
    fn only_a_zero_length_front_makes_a_full_read_ambiguous() {
        let cap = 2 * quinn_cost(1200);
        let mut m = DropMirror::default();
        m.push(1200, 0);
        m.push(1200, 1);
        assert!(!m.full_is_ambiguous(cap));
        let mut z = DropMirror::default();
        z.push(0, 0);
        z.push(cap - 2 * QUINN_DGRAM_META, 1);
        assert!(z.full_is_ambiguous(cap));
    }

    /// A quinn client connection to an in-process server over loopback, with
    /// the client's datagram send buffer at `cap`.
    async fn loopback(cap: usize) -> (quinn::Endpoint, quinn::Connection, tokio::task::JoinHandle<()>) {
        let (server_config, _) = super::super::quic::QuicTransport::generate_self_signed_config(None, super::super::quic::QUIC_IDLE_TIMEOUT).unwrap();
        let server = quinn::Endpoint::server(server_config, "127.0.0.1:0".parse().unwrap()).unwrap();
        let addr = server.local_addr().unwrap();
        let srv = tokio::spawn(async move {
            let mut held = Vec::new();
            while let Some(inc) = server.accept().await {
                if let Ok(c) = inc.await {
                    held.push(c);
                }
            }
        });
        let mut cfg = super::super::quic::QuicTransport::make_client_config(None, super::super::quic::QUIC_IDLE_TIMEOUT);
        let mut t = quinn::TransportConfig::default();
        t.datagram_receive_buffer_size(Some(4 << 20));
        t.datagram_send_buffer_size(cap);
        t.initial_mtu(1350);
        t.min_mtu(1350);
        cfg.transport_config(std::sync::Arc::new(t));
        let mut ep = quinn::Endpoint::client("127.0.0.1:0".parse().unwrap()).unwrap();
        ep.set_default_client_config(cfg);
        let c = ep.connect(addr, "raptorpath").unwrap().await.unwrap();
        (ep, c, srv)
    }

    /// Host ns per send on a real quinn connection over loopback, by arm
    /// (an ablation of what the replay adds to `send_datagram`):
    /// - `bare`: `send_datagram` only;
    /// - `space`: plus `datagram_send_buffer_space()` per send;
    /// - `stats`: plus `stats().frame_tx.datagram` per send;
    /// - `book`: plus the replay's bookkeeping without any quinn read (the
    ///   `accepted` count, the mirror push, and its eviction at `cap`);
    /// - `replay`: [`hand_off`], the function the owner's `send_one` calls.
    ///
    /// Every 64 sends the loop does what the owner's full publish does: it
    /// reads `stats()` (untimed, every arm: the publish reads it anyway),
    /// `book` and `replay` retire their mirror from it (`sync_tx`, timed),
    /// and it yields so quinn's driver transmits. Two runtimes: `solo`
    /// (current-thread: the driver runs only at the yields) and `contended`
    /// (2 workers: the driver runs concurrently and contends for quinn's
    /// lock). Two queues: `never-full` (1 GiB: quinn never evicts, and the
    /// mirror is bounded by the publish's retirement only) and `evicting`
    /// (64 KiB). (A 4 MiB queue evicts in the contended runtime, whose loop
    /// outruns loopback.) Each run is a fresh connection; the arms rotate order
    /// across rounds. Reports the median and the 10th/90th percentiles of
    /// the per-round ns/send, and quinn's evictions (accepted − transmitted
    /// after the queue drains). `--ignored --nocapture`; asserts nothing.
    #[test]
    #[ignore]
    fn ns_per_hand_off_with_quinn() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        const ARMS: [&str; 5] = ["bare", "space", "stats", "book", "replay"];
        const ROUNDS: usize = 25;
        const WARM: u64 = 20;
        const N: u64 = 64 * 800;
        for contended in [false, true] {
            let rt = if contended {
                tokio::runtime::Builder::new_multi_thread().worker_threads(2).enable_all().build().unwrap()
            } else {
                tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap()
            };
            rt.block_on(async {
                for (qname, cap) in [("never-full", 1usize << 30), ("evicting", 64 << 10)] {
                    let mut ns: Vec<Vec<f64>> = vec![Vec::new(); ARMS.len()];
                    let mut evicted = vec![0u64; ARMS.len()];
                    for round in 0..ROUNDS {
                        for j in 0..ARMS.len() {
                            let k = (j + round) % ARMS.len();
                            let (_ep, c, srv) = loopback(cap).await;
                            let c2 = c.clone();
                            let timed = async move {
                                let payload = bytes::Bytes::from(vec![0u8; 1200]);
                                let mut m = DropMirror::default();
                                let log = DropLog::default();
                                let mut acc = std::time::Duration::ZERO;
                                let mut sink = 0u64;
                                for b in 0..(N / 64 + WARM) {
                                    let t0 = std::time::Instant::now();
                                    for i in 0..64u64 {
                                        let seq = b * 64 + i;
                                        match k {
                                            0 => {
                                                let _ = c2.send_datagram(payload.clone());
                                            }
                                            1 => {
                                                sink += c2.datagram_send_buffer_space() as u64;
                                                let _ = c2.send_datagram(payload.clone());
                                            }
                                            2 => {
                                                sink += c2.stats().frame_tx.datagram;
                                                let _ = c2.send_datagram(payload.clone());
                                            }
                                            3 => {
                                                if c2.send_datagram(payload.clone()).is_ok() {
                                                    m.accepted += 1;
                                                    m.evict(cap, 1200, |t| log.drop(t, DropKind::Evicted));
                                                    m.push(1200, seq);
                                                }
                                            }
                                            _ => {
                                                let _ = hand_off(
                                                    &mut m,
                                                    &log,
                                                    cap,
                                                    1200,
                                                    seq,
                                                    || c2.datagram_send_buffer_space(),
                                                    || c2.stats().frame_tx.datagram,
                                                    || c2.send_datagram(payload.clone()),
                                                );
                                            }
                                        }
                                    }
                                    let mut dt = t0.elapsed();
                                    let tx = c2.stats().frame_tx.datagram;
                                    if k >= 3 {
                                        let t1 = std::time::Instant::now();
                                        m.sync_tx(tx);
                                        dt += t1.elapsed();
                                    }
                                    if b >= WARM {
                                        acc += dt;
                                    }
                                    tokio::task::yield_now().await;
                                }
                                std::hint::black_box(sink);
                                acc.as_nanos() as f64 / N as f64
                            };
                            let v = if contended { tokio::spawn(timed).await.unwrap() } else { timed.await };
                            ns[k].push(v);
                            for _ in 0..400 {
                                if quinn_queue_empty(c.datagram_send_buffer_space(), cap) {
                                    break;
                                }
                                tokio::time::sleep(std::time::Duration::from_millis(5)).await;
                            }
                            evicted[k] += (N + WARM * 64).saturating_sub(c.stats().frame_tx.datagram);
                            c.close(0u32.into(), b"");
                            srv.abort();
                        }
                    }
                    for (k, name) in ARMS.iter().enumerate() {
                        let v = &mut ns[k];
                        v.sort_by(|a, b| a.partial_cmp(b).unwrap());
                        let q = |p: f64| v[((v.len() - 1) as f64 * p).round() as usize];
                        println!(
                            "[DROPBENCH] {} {qname} {name}: ns/send median {:.0} (p10 {:.0}, p90 {:.0}; {} rounds); quinn evictions per run {}",
                            if contended { "contended" } else { "solo" },
                            q(0.5),
                            q(0.1),
                            q(0.9),
                            v.len(),
                            evicted[k] / ROUNDS as u64
                        );
                    }
                }
            });
        }
    }

    /// Host ns per hand-off of the replay's own bookkeeping (no quinn), not
    /// evicting and evicting; `--ignored --nocapture`, asserts nothing.
    #[test]
    #[ignore]
    fn ns_per_hand_off_bookkeeping() {
        let n = 2_000_000u64;
        let mut m = DropMirror::default();
        let log = DropLog::default();
        let t = std::time::Instant::now();
        for s in 0..n {
            let _: Result<(), ()> = hand_off(&mut m, &log, usize::MAX / 2, 1200, s, || 0, || 0, || Ok(()));
            if m.len() > 4096 {
                m.sync_tx(s.saturating_sub(64));
            }
        }
        let quiet = t.elapsed().as_nanos() as f64 / n as f64;
        let mut m = DropMirror::default();
        let t = std::time::Instant::now();
        for s in 0..n {
            let _: Result<(), ()> = hand_off(&mut m, &log, 12_000, 1200, s, || 0, || 0, || Ok(()));
        }
        let evicting = t.elapsed().as_nanos() as f64 / n as f64;
        let mut sink = Vec::new();
        log.drain_into(&mut sink);
        println!("[DROPBENCH] bookkeeping ns/hand-off: quiet {quiet:.1}, evicting {evicting:.1} (logged {})", sink.len());
    }
}
