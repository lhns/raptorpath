//! Unified RLC-family decoder (paper §5.2).
//!
//! The two other RLC-family decoders compute the same closure over the
//! same wire language:
//!
//!   * `RlcWindowDecoder` — the (near-)full global closure (one incremental
//!     GE over the seq line; equations from any spans combine), but with a
//!     large cost defect (BTreeMap-of-coefficients rows + cascade).
//!   * `GenerationDecoder` — the sparse-aware cost model, but a
//!     block-restricted closure: equations are keyed by `(anchor, width)`,
//!     systems never share partial rows, and only fully-solved sources
//!     propagate between them. Valid on span-aligned wires (generation mode,
//!     block-diagonal), provably stranding on moving-span wires (the generic
//!     2-loss burst covered by two different sliding spans).
//!
//! This decoder computes the full global closure with the sparse-aware cost
//! model — one machine for every span policy the sender may derive from δ
//! (paper §5.3):
//!
//!   * Known columns never enter the matrix: received/recovered payloads live
//!     in `recovered`; an incoming row's known columns are eliminated
//!     payload-only (S bytes each). The invariant "no stored row has a
//!     nonzero at a recovered column" is maintained at insert AND at every
//!     delivery (back-elimination worklist), so — unlike the keyed machine —
//!     late sources need no special injection apparatus: a late source is a
//!     unit equation like any other.
//!   * Only coded rows are matrix rows, kept in global RREF: each row is
//!     dense over its interval span `[start, start+len)`; combining two
//!     overlapping rows yields a row spanning their (interval) union, so
//!     rows stay dense-over-span — no per-coefficient maps, no cascade
//!     allocation. Every stored row's leading coefficient is 1 at its pivot
//!     column, and no other stored row is nonzero at any pivot column
//!     (Gauss–Jordan maintained on insert).
//!   * A row that becomes unit delivers immediately and converts to a known
//!     column (dropped from the matrix) — the per-arrival incremental-decode
//!     property the realtime tail depends on.
//!   * k = 0 fast path: a repair whose span is fully known is recognized
//!     redundant in O(w) with zero GF work.
//!
//! Cost per solve involving k coded rows of span ≤ L: O(k·L·S + k²·(L+S)) —
//! the generation machine's per-generation bound when the wire is aligned
//! (the global system block-diagonalizes by itself), bounded by L ≤ W on
//! sliding wires.
//!
//! Delivered-set contract (differential-tested):
//!   * vs `RlcWindowDecoder`: identical per-call delivered sets and bytes on
//!     in-order traces; a superset-or-equal under reorder/duplication. The
//!     one divergence is a defect of the sliding decoder, not a semantics
//!     change: when a source arrives late for a seq that is already a stored
//!     row's pivot, the sliding decoder discards that row ("just confirming
//!     what we know", rlc_window.rs `cascade_from_recovered`) — but the row
//!     still carries one independent DoF over its other unknowns. This machine
//!     re-assimilates the displaced equation (exactly what the generation
//!     machine's unit-injection does), so it never loses rank.
//!   * vs `GenerationDecoder` (+ the dense `reference` oracle) on
//!     aligned generation wires: identical delivered sets when blocks are
//!     disjoint; superset-or-equal in the mixed-width same-anchor overlap
//!     the keyed machine documents as separate systems.
//!
//! Wire format: identical to `rlc_window`/`generation` (14-byte self-
//! describing repair header, FILL_FLAG variant included).

use std::collections::{BTreeMap, BTreeSet, VecDeque};

use bytes::Bytes;

use super::gf256;
use super::traits::{FecBackend, WireSymbol};
use super::window_traits::WindowDecoder;
use crate::net::seq_bits::SeqBits;

pub use gf256::generate_window_coefficients;

/// Repair header: 8 (window_start) + 2 (window_count) + 4 (coded_index).
pub(crate) const REPAIR_HEADER_SIZE: usize = 14;
/// Filling-generation marker bit (see `generation.rs`).
pub(crate) const FILL_FLAG: u32 = 0x8000_0000;

/// The fixed part of a repair's self-describing header. The one parser for
/// it: the decoder and the receiver's generation-width learning both read it
/// here.
#[derive(Clone, Copy)]
pub(crate) struct RepairHeader {
    pub anchor: u64,
    /// `window_count`: the matrix width on the wire (the full generation for a
    /// filling-generation repair).
    pub width: usize,
    wire_index: u32,
}

impl RepairHeader {
    /// `None` when `data` is shorter than [`REPAIR_HEADER_SIZE`].
    pub(crate) fn parse(data: &[u8]) -> Option<Self> {
        if data.len() < REPAIR_HEADER_SIZE {
            return None;
        }
        Some(Self {
            anchor: u64::from_le_bytes(data[0..8].try_into().unwrap()),
            width: u16::from_le_bytes(data[8..10].try_into().unwrap()) as usize,
            wire_index: u32::from_le_bytes(data[10..14].try_into().unwrap()),
        })
    }

    /// Filling-generation repair: the sender summed only a prefix.
    pub(crate) fn is_fill(&self) -> bool {
        self.wire_index & FILL_FLAG != 0
    }

    /// `(repair_index, coded_width, header_end)`; `None` for a FILL_FLAG
    /// repair too short to carry its coded width.
    fn layout(&self, data: &[u8]) -> Option<(u32, usize, usize)> {
        if !self.is_fill() {
            return Some((self.wire_index, self.width, REPAIR_HEADER_SIZE));
        }
        let cw = u16::from_le_bytes(
            data.get(REPAIR_HEADER_SIZE..REPAIR_HEADER_SIZE + 2)?.try_into().unwrap(),
        ) as usize;
        Some((self.wire_index & !FILL_FLAG, cw.min(self.width), REPAIR_HEADER_SIZE + 2))
    }
}

/// Test-only GF work counter and fast-path switch (zero cost in production).
#[cfg(test)]
thread_local! {
    static GF_WORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    static FAST_PATH_OFF: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}
#[cfg(test)]
fn gf_work() {
    GF_WORK.with(|c| c.set(c.get() + 1));
}
#[cfg(not(test))]
#[inline(always)]
fn gf_work() {}
#[cfg(test)]
fn fast_path_off() -> bool {
    FAST_PATH_OFF.with(|c| c.get())
}
#[cfg(not(test))]
#[inline(always)]
fn fast_path_off() -> bool {
    false
}

/// One coded row of the global RREF system, dense over its interval span.
struct URow {
    /// Absolute seq of `coeffs[0]`.
    start: u64,
    /// Coefficients over `[start, start + coeffs.len())`. The row's pivot is
    /// its first nonzero column (normalized to 1); columns of recovered
    /// sources and of other rows' pivots are zero (RREF invariant).
    coeffs: Vec<u8>,
    /// Payload accumulator (symbol_size bytes).
    data: Vec<u8>,
}

impl URow {
    #[inline]
    fn end(&self) -> u64 {
        self.start + self.coeffs.len() as u64
    }
    #[inline]
    fn coeff_at(&self, seq: u64) -> u8 {
        if seq < self.start || seq >= self.end() {
            0
        } else {
            self.coeffs[(seq - self.start) as usize]
        }
    }
    #[inline]
    fn zero_at(&mut self, seq: u64) {
        if seq >= self.start && seq < self.end() {
            self.coeffs[(seq - self.start) as usize] = 0;
        }
    }
    /// First nonzero column (absolute seq), if any.
    fn lead(&self) -> Option<u64> {
        self.coeffs
            .iter()
            .position(|&c| c != 0)
            .map(|i| self.start + i as u64)
    }
    /// Number of nonzero coefficients, early-exiting at 2 (unit detection).
    fn nnz_capped2(&self) -> u32 {
        let mut n = 0u32;
        for &c in &self.coeffs {
            if c != 0 {
                n += 1;
                if n > 1 {
                    break;
                }
            }
        }
        n
    }
    /// Grow the span to cover `[start, end)` (zero-padded).
    fn grow(&mut self, start: u64, end: u64) {
        if start < self.start {
            let pad = (self.start - start) as usize;
            let mut nc = vec![0u8; pad + self.coeffs.len()];
            nc[pad..].copy_from_slice(&self.coeffs);
            self.coeffs = nc;
            self.start = start;
        }
        if end > self.end() {
            let add = (end - self.end()) as usize;
            self.coeffs.extend(std::iter::repeat(0).take(add));
        }
    }
    /// self -= f × other (coeffs over the union span, payload full-width).
    fn sub_scaled(&mut self, f: u8, other: &URow) {
        if f == 0 {
            return;
        }
        self.grow(other.start.min(self.start), other.end().max(self.end()));
        let off = (other.start - self.start) as usize;
        gf256::mul_acc_slice(f, &other.coeffs, &mut self.coeffs[off..off + other.coeffs.len()]);
        gf256::mul_acc_slice(f, &other.data, &mut self.data);
    }
    /// Scale the whole row by a scalar (normalization).
    fn scale(&mut self, c: u8) {
        if c == 1 {
            return;
        }
        for x in self.coeffs.iter_mut() {
            *x = gf256::mul(c, *x);
        }
        for x in self.data.iter_mut() {
            *x = gf256::mul(c, *x);
        }
    }
}

/// Work item for the assimilation loop: a payload that became known, or a
/// coded equation to (re-)insert.
enum Item {
    Known(u64, Vec<u8>),
    Eq(URow),
}

/// Unified global sparse-aware RLC decoder. Drop-in `WindowDecoder` for both
/// the sliding-window and the generation wire (env `RWM_UNIFIED`).
pub struct UnifiedDecoder {
    symbol_size: usize,
    /// Known payloads: seq → data. Invariant: no stored row has a nonzero
    /// coefficient at any of these seqs (payload-only elimination at insert +
    /// back-elimination at every recovery), so entries below the advance
    /// frontier are freely prunable.
    recovered: BTreeMap<u64, Vec<u8>>,
    /// Seqs returned to the caller (once-only delivery).
    delivered: BTreeSet<u64>,
    /// Global RREF: pivot seq → row.
    rows: BTreeMap<u64, URow>,
    /// Wire dedup, split so `advance` prunes a prefix instead of scanning
    /// and an in-order source allocates nothing: source seqs (sources carry
    /// `payload_id` 0) in a ring bitmap, the receiver's own `SeqBits` (R1:
    /// a tree node per source symbol is what that type removed); repairs
    /// `(block_id, payload_id)` in an ordered set (one entry per repair).
    src_seen: SeqBits,
    repairs_seen: BTreeSet<(u64, u32)>,
    /// Symbols refused for lying below `floor` (paper §5.2 "Retained state").
    below_floor: u64,
    total_fed: u64,
    /// Highest `advance` frontier: seqs below it are pruned, hence never new.
    floor: u64,
    repairs_fed: u64,
    repairs_useful: u64,
}

impl UnifiedDecoder {
    pub fn new(symbol_size: u16) -> Self {
        Self {
            symbol_size: symbol_size as usize,
            recovered: BTreeMap::new(),
            delivered: BTreeSet::new(),
            rows: BTreeMap::new(),
            src_seen: SeqBits::new(),
            repairs_seen: BTreeSet::new(),
            below_floor: 0,
            total_fed: 0,
            floor: 0,
            repairs_fed: 0,
            repairs_useful: 0,
        }
    }

    /// Test accessor: the smallest retained key of each retained set
    /// (recovered, delivered, seen block_id, row pivot). A source below the
    /// floor is never in `src_seen` (pruned, and refused on insert).
    #[cfg(test)]
    fn min_retained_keys(&self) -> [Option<u64>; 4] {
        [
            self.recovered.keys().next().copied(),
            self.delivered.iter().next().copied(),
            self.repairs_seen.iter().map(|k| k.0).min(),
            self.rows.keys().next().copied(),
        ]
    }

    #[cfg(test)]
    fn recovered_len(&self) -> usize {
        self.recovered.len()
    }

    /// Drive the assimilation worklist to fixpoint. Returns
    /// `(first_eq_added_rank, deliveries)` — the flag reports whether the
    /// first `Item::Eq` (the wire equation, when called from a repair)
    /// contributed a new independent DoF (the honest `repairs_useful`
    /// signal, same semantics as the generation machine).
    fn assimilate(&mut self, initial: Vec<Item>) -> (bool, Vec<(u64, Bytes)>) {
        gf_work();
        let mut out: Vec<(u64, Bytes)> = Vec::new();
        let mut work: VecDeque<Item> = initial.into();
        let mut first_eq_rank: Option<bool> = None;
        let mut is_first_eq_pending = matches!(work.front(), Some(Item::Eq(_)));
        while let Some(item) = work.pop_front() {
            match item {
                Item::Known(s, d) => {
                    if self.recovered.contains_key(&s) {
                        continue;
                    }
                    self.recovered.insert(s, d.clone());
                    if self.delivered.insert(s) {
                        out.push((s, Bytes::from(d.clone())));
                    }
                    // A row pivoting at s is displaced, not discarded: fold
                    // the now-known payload out of it and re-assimilate the
                    // remaining equation (it still carries one DoF over its
                    // other unknowns — the sliding decoder's drop here is a
                    // rank-loss defect, see module docs).
                    if let Some(mut row) = self.rows.remove(&s) {
                        let f = row.coeff_at(s); // normalized: 1
                        row.zero_at(s);
                        gf256::mul_acc_slice(f, &d, &mut row.data);
                        if row.nnz_capped2() > 0 {
                            work.push_back(Item::Eq(row));
                        }
                    }
                    // Back-eliminate column s from every covering row,
                    // payload-only. Rows that become unit deliver in turn.
                    let covering: Vec<u64> = self
                        .rows
                        .iter()
                        .filter(|(_, r)| r.coeff_at(s) != 0)
                        .map(|(&p, _)| p)
                        .collect();
                    for p in covering {
                        let row = self.rows.get_mut(&p).expect("collected above");
                        let f = row.coeff_at(s);
                        row.zero_at(s);
                        gf256::mul_acc_slice(f, &d, &mut row.data);
                        if row.nnz_capped2() == 1 {
                            let row = self.rows.remove(&p).expect("present");
                            let ls = row.lead().expect("unit");
                            // pivot column normalized to 1 ⇒ data IS payload
                            debug_assert_eq!(ls, p);
                            work.push_back(Item::Known(ls, row.data));
                        }
                    }
                }
                Item::Eq(mut row) => {
                    let counting = is_first_eq_pending;
                    is_first_eq_pending = false;
                    // 1) eliminate known columns payload-only.
                    let (rs, re) = (row.start, row.end());
                    let known_in: Vec<u64> = self
                        .recovered
                        .range(rs..re)
                        .filter(|(&s, _)| row.coeff_at(s) != 0)
                        .map(|(&s, _)| s)
                        .collect();
                    for s in known_in {
                        let f = row.coeff_at(s);
                        row.zero_at(s);
                        let d = self.recovered.get(&s).expect("collected above");
                        gf256::mul_acc_slice(f, d, &mut row.data);
                    }
                    // 2) forward-reduce against existing pivots, left→right.
                    //    A pivot row has zeros before its pivot column, so one
                    //    scan fully reduces even as the span grows rightward.
                    let mut s = row.start;
                    while s < row.end() {
                        let c = row.coeff_at(s);
                        if c != 0 {
                            if let Some(prow) = self.rows.remove(&s) {
                                row.sub_scaled(c, &prow);
                                self.rows.insert(s, prow);
                            }
                        }
                        s += 1;
                    }
                    // 3) leading nonzero = the new pivot; none ⇒ dependent.
                    let Some(pcol) = row.lead() else {
                        if counting {
                            first_eq_rank = Some(false);
                        }
                        continue;
                    };
                    if counting {
                        first_eq_rank = Some(true);
                    }
                    let lead_c = row.coeff_at(pcol);
                    row.scale(gf256::inv(lead_c));
                    if row.nnz_capped2() == 1 {
                        // already a unit equation
                        work.push_back(Item::Known(pcol, row.data));
                        continue;
                    }
                    // 4) Gauss–Jordan: clear pcol from every other stored row.
                    let others: Vec<u64> = self
                        .rows
                        .iter()
                        .filter(|(_, r)| r.coeff_at(pcol) != 0)
                        .map(|(&p, _)| p)
                        .collect();
                    let mut touched: Vec<u64> = Vec::new();
                    for p in others {
                        let mut other = self.rows.remove(&p).expect("collected above");
                        let f = other.coeff_at(pcol);
                        other.sub_scaled(f, &row);
                        debug_assert_eq!(other.coeff_at(pcol), 0);
                        self.rows.insert(p, other);
                        touched.push(p);
                    }
                    self.rows.insert(pcol, row);
                    // 5) unit sweep over touched rows.
                    for p in touched {
                        let Some(r) = self.rows.get(&p) else { continue };
                        if r.nnz_capped2() == 1 {
                            let r = self.rows.remove(&p).expect("present");
                            let ls = r.lead().expect("unit");
                            debug_assert_eq!(ls, p);
                            work.push_back(Item::Known(ls, r.data));
                        }
                    }
                }
            }
        }
        (first_eq_rank.unwrap_or(false), out)
    }
}

impl UnifiedDecoder {
    /// Decode without the advance-floor guard; see `add_symbol`.
    fn add_symbol_inner(&mut self, symbol: &WireSymbol) -> Vec<(u64, Bytes)> {
        if symbol.backend != FecBackend::Rlc {
            return vec![];
        }
        let key = (symbol.block_id, symbol.payload_id);
        let fresh = if symbol.is_repair {
            self.repairs_seen.insert(key)
        } else {
            // `insert` also answers false for a seq it refuses to record
            // (beyond its span cap); only a recorded seq is a duplicate.
            self.src_seen.insert(symbol.block_id) || !self.src_seen.contains(symbol.block_id)
        };
        if !fresh {
            return vec![];
        }
        self.total_fed += 1;

        if !symbol.is_repair {
            let seq = symbol.block_id;
            if self.recovered.contains_key(&seq) {
                return vec![];
            }
            let mut data = vec![0u8; self.symbol_size];
            let n = symbol.data.len().min(self.symbol_size);
            data[..n].copy_from_slice(&symbol.data[..n]);
            let (_, out) = self.assimilate(vec![Item::Known(seq, data)]);
            return out;
        }

        if symbol.data.len() < REPAIR_HEADER_SIZE {
            return vec![];
        }
        self.repairs_fed += 1;

        let Some(hdr) = RepairHeader::parse(&symbol.data) else {
            return vec![];
        };
        let (anchor, width) = (hdr.anchor, hdr.width);
        if width == 0 {
            return vec![];
        }
        // A span wholly at or below the floor is decode-inert. Its dedup key
        // (block_id = span end - 1) lies below the floor too: drop it again so
        // the repair dedup set stays above the floor.
        if anchor.saturating_add(width as u64) <= self.floor {
            self.below_floor += 1; #[cfg(feature = "test-seams")] crate::test_seams::on_coded_below_floor();
            self.repairs_seen.remove(&key);
            return vec![];
        }
        // FILL_FLAG: sender summed only the prefix [anchor, anchor+cw); the
        // matrix width on the wire is the full generation (see generation.rs).
        let Some((repair_index, coded_width, header_end)) = hdr.layout(&symbol.data) else {
            return vec![];
        };
        let coded = &symbol.data[header_end..];
        // k = 0 fast path: the coded prefix is fully known ⇒ the row reduces
        // to zero, redundant, with zero GF work. Columns past `coded_width`
        // carry a zero coefficient, so only the prefix can matter.
        if !fast_path_off()
            && self.recovered.range(anchor..anchor.saturating_add(coded_width as u64)).count()
                == coded_width
        {
            return vec![];
        }
        gf_work();
        let mut coeffs = generate_window_coefficients(anchor, width as u16, repair_index);
        for c in coeffs.iter_mut().skip(coded_width) {
            *c = 0;
        }
        let row = URow {
            start: anchor,
            coeffs,
            data: {
                let mut d = vec![0u8; self.symbol_size];
                let n = coded.len().min(self.symbol_size);
                d[..n].copy_from_slice(&coded[..n]);
                d
            },
        };
        let (added, out) = self.assimilate(vec![Item::Eq(row)]);
        if added {
            self.repairs_useful += 1;
        }
        out
    }
}

impl WindowDecoder for UnifiedDecoder {
    fn add_symbol(&mut self, symbol: &WireSymbol) -> Vec<(u64, Bytes)> {
        // Below the floor the dedup state is pruned, so the floor is the dedup:
        // a late source copy is a duplicate, and a repair can only cascade
        // already-delivered seqs out.
        if !symbol.is_repair && symbol.block_id < self.floor {
            self.below_floor += 1;
            return vec![];
        }
        let mut out = self.add_symbol_inner(symbol);
        out.retain(|(s, _)| *s >= self.floor);
        out
    }

    /// Raise the floor and drop everything below it. Called once per drained
    /// batch (paper §5.2), so the cost is O(entries pruned): every set is an
    /// ordered one and is popped from the front, never scanned or collected.
    fn advance(&mut self, oldest_seq: u64) {
        self.floor = self.floor.max(oldest_seq);
        let f = self.floor;
        // Rows pivoting below the frontier: the ack contract says everything
        // below is received/recovered, so these rows are stale — mirror the
        // sliding decoder and drop them.
        while let Some(e) = self.rows.first_entry() {
            if *e.key() >= f {
                break;
            }
            e.remove();
        }
        // Stored rows never reference recovered columns (invariant), so the
        // payload store below the frontier is freely prunable.
        while let Some(e) = self.recovered.first_entry() {
            if *e.key() >= f {
                break;
            }
            e.remove();
        }
        while self.delivered.first().is_some_and(|&s| s < f) {
            self.delivered.pop_first();
        }
        self.src_seen.prune_below(f);
        while self.repairs_seen.first().is_some_and(|k| k.0 < f) {
            self.repairs_seen.pop_first();
        }
    }

    fn rank_in(&self, start: u64, count: u64) -> u64 {
        let end = start.saturating_add(count);
        let recovered = self.recovered.range(start..end).count() as u64;
        let pivots = self.rows.range(start..end).count() as u64;
        recovered + pivots
    }

    fn frontier_probe(&self, frontier: u64, horizon: u64) -> (u64, u64) {
        let end = horizon.saturating_add(1);
        if end <= frontier {
            return (0, 0);
        }
        let span = end - frontier;
        let recovered = self.recovered.range(frontier..end).count() as u64;
        let holes = span.saturating_sub(recovered);
        let pivots = self.rows.range(frontier..end).count() as u64;
        (holes, pivots)
    }

    fn seq_probe(&self, seq: u64) -> (bool, bool, bool) {
        (
            self.src_seen.contains(seq),
            self.recovered.contains_key(&seq),
            self.delivered.contains(&seq),
        )
    }

    fn total_fed(&self) -> u64 {
        self.total_fed
    }
    fn repairs_fed(&self) -> u64 {
        self.repairs_fed
    }
    fn repairs_useful(&self) -> u64 {
        self.repairs_useful
    }

    /// The live cost drivers of the global RREF — active coded-row count L,
    /// widest row span, total
    /// coefficient bytes (matrix memory), payload-store and dedup-set sizes.
    fn diag_stats(&self) -> Option<String> {
        let rows = self.rows.len();
        let (mut max_span, mut coeff_bytes) = (0usize, 0usize);
        for r in self.rows.values() {
            max_span = max_span.max(r.coeffs.len());
            coeff_bytes += r.coeffs.len();
        }
        Some(format!(
            "rows={} max_span={} coeff_kb={} recovered={} seen={} floor={} below_floor={}",
            rows,
            max_span,
            coeff_bytes / 1024,
            self.recovered.len(),
            self.src_seen.len() + self.repairs_seen.len(),
            self.floor,
            self.below_floor
        ))
    }
}

// ---------------------------------------------------------------------------
// Differential tests — unified vs the sliding machine (moving spans).
// The aligned-wire differential (vs GenerationDecoder + the dense
// reference oracle) lives in generation/tests.rs next to the sparse-vs-dense
// differential, sharing its trace generator.
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::super::rlc_window::{RlcWindowDecoder, RlcWindowEncoder};
    use super::super::window_traits::{WindowDecoder as _, WindowEncoder};
    use super::*;
    use rand::prelude::*;
    use rand_chacha::ChaCha8Rng;

    fn sorted(mut v: Vec<(u64, Bytes)>) -> Vec<(u64, Bytes)> {
        v.sort_by_key(|(s, _)| *s);
        v
    }

    /// The minimal trap: two holes covered by two different moving
    /// spans that are jointly determining. The global machine must solve
    /// both; this is exactly where the keyed machine strands.
    #[test]
    fn unified_solves_cross_span_joint_system() {
        let ss = 64u16;
        let mut enc = RlcWindowEncoder::new(ss);
        let mut dec = UnifiedDecoder::new(ss);
        let mut syms = Vec::new();
        for i in 0..20u64 {
            syms.push(enc.add_source(&vec![i as u8 + 1; 32]));
        }
        // holes at 3 and 9; feed everything else
        for (i, s) in syms.iter().enumerate() {
            if i != 3 && i != 9 {
                dec.add_symbol(s);
            }
        }
        // two repairs over two different spans, both covering {3, 9}
        let r1 = enc.generate_repair_range(0, 12).unwrap(); // span [0,12)
        let r2 = enc.generate_repair_range(2, 10).unwrap(); // span [2,12)
        let out1 = dec.add_symbol(&r1);
        assert!(out1.is_empty(), "rank 1 over 2 unknowns must not deliver");
        let out2 = sorted(dec.add_symbol(&r2));
        let seqs: Vec<u64> = out2.iter().map(|(s, _)| *s).collect();
        assert_eq!(seqs, vec![3, 9], "joint cross-span system must solve both holes");
        assert_eq!(&out2[0].1[..32], &vec![4u8; 32][..]);
        assert_eq!(&out2[1].1[..32], &vec![10u8; 32][..]);
    }

    /// In-order traces (loss only, no reorder/dup): the late-source-on-pivot
    /// corner cannot fire, so unified and sliding machines must agree
    /// exactly, per call, on delivered sets and bytes.
    #[test]
    fn unified_matches_legacy_sliding_exactly_in_order() {
        let ss = 48u16;
        for seed in 0..20u64 {
            let mut rng = ChaCha8Rng::seed_from_u64(0xA11 ^ seed);
            let mut enc = RlcWindowEncoder::new(ss);
            let mut d_leg = RlcWindowDecoder::new(ss);
            let mut d_uni = UnifiedDecoder::new(ss);
            let loss: f64 = 0.05 + 0.20 * (seed as f64 / 20.0);
            let n_src = 250usize;
            let mut acked = 0u64;
            for i in 0..n_src {
                let mut payload = vec![0u8; 40];
                rng.fill(&mut payload[..]);
                payload[0] = (i & 0xff) as u8;
                let s = enc.add_source(&payload);
                let mut feed: Vec<WireSymbol> = Vec::new();
                if rng.gen::<f64>() >= loss {
                    feed.push(s);
                }
                if rng.gen::<f64>() < 0.30 {
                    let r = enc.generate_repair();
                    if rng.gen::<f64>() >= loss {
                        feed.push(r);
                    }
                }
                if rng.gen::<f64>() < 0.25 {
                    let (ws, we) = enc.window_span();
                    if we > ws + 4 {
                        let w = 4 + (rng.gen::<u64>() % 8).min(we - ws);
                        let start = we.saturating_sub(w).max(ws);
                        let cnt = (we - start) as u16;
                        if let Some(r) = enc.generate_repair_range(start, cnt) {
                            if rng.gen::<f64>() >= loss {
                                feed.push(r);
                            }
                        }
                    }
                }
                if rng.gen::<f64>() < 0.15 && acked + 24 < i as u64 {
                    acked = i as u64 - 24;
                    enc.advance(acked);
                    d_leg.advance(acked);
                    d_uni.advance(acked);
                }
                for sym in &feed {
                    let a = sorted(d_leg.add_symbol(sym));
                    let b = sorted(d_uni.add_symbol(sym));
                    assert_eq!(
                        a.iter().map(|(s, _)| *s).collect::<Vec<_>>(),
                        b.iter().map(|(s, _)| *s).collect::<Vec<_>>(),
                        "per-call delivered sets diverged (seed {seed})"
                    );
                    for ((s1, p1), (s2, p2)) in a.iter().zip(b.iter()) {
                        assert_eq!(s1, s2);
                        assert_eq!(p1, p2, "bytes diverged at seq {s1} (seed {seed})");
                    }
                }
            }
        }
    }

    /// Adversarial traces (reorder, duplication, loss): unified must deliver
    /// a superset-or-equal of the sliding machine at every point,
    /// with identical bytes on the common seqs. Extras must be exactly the
    /// documented sliding-decoder defect (rank dropped on late-source-on-pivot) —
    /// counted and printed, never the other direction.
    #[test]
    fn unified_superset_of_legacy_sliding_under_reorder() {
        let ss = 48u16;
        let mut total_extra = 0usize;
        for seed in 0..30u64 {
            let mut rng = ChaCha8Rng::seed_from_u64(0xD1FF ^ seed);
            let mut enc = RlcWindowEncoder::new(ss);
            let mut d_leg = RlcWindowDecoder::new(ss);
            let mut d_uni = UnifiedDecoder::new(ss);

            let n_src = 300usize;
            let loss: f64 = 0.05 + 0.20 * (seed as f64 / 30.0);
            let mut wire: Vec<WireSymbol> = Vec::new();
            let mut pending: Vec<WireSymbol> = Vec::new();

            for i in 0..n_src {
                let mut payload = vec![0u8; 40];
                rng.fill(&mut payload[..]);
                payload[0] = (i & 0xff) as u8;
                let s = enc.add_source(&payload);
                if rng.gen::<f64>() >= loss {
                    pending.push(s);
                }
                if rng.gen::<f64>() < 0.30 {
                    let r = enc.generate_repair();
                    if rng.gen::<f64>() >= loss {
                        pending.push(r);
                    }
                }
                if rng.gen::<f64>() < 0.25 {
                    let (ws, we) = enc.window_span();
                    if we > ws + 4 {
                        let w = 4 + (rng.gen::<u64>() % 8).min(we - ws);
                        let start = we.saturating_sub(w).max(ws);
                        let cnt = (we - start) as u16;
                        if let Some(r) = enc.generate_repair_range(start, cnt) {
                            if rng.gen::<f64>() >= loss {
                                pending.push(r);
                            }
                        }
                    }
                }
                // reorder: flush pending in a shuffled burst now and then
                if rng.gen::<f64>() < 0.4 || i == n_src - 1 {
                    pending.shuffle(&mut rng);
                    wire.append(&mut pending);
                }
                // duplicate an already-queued symbol occasionally
                if !wire.is_empty() && rng.gen::<f64>() < 0.1 {
                    let dup = wire[rng.gen::<usize>() % wire.len()].clone();
                    wire.push(dup);
                }
            }
            pending.shuffle(&mut rng);
            wire.append(&mut pending);

            let mut leg_set: BTreeMap<u64, Bytes> = BTreeMap::new();
            let mut uni_set: BTreeMap<u64, Bytes> = BTreeMap::new();
            for sym in &wire {
                for (s, d) in d_leg.add_symbol(sym) {
                    leg_set.insert(s, d);
                }
                for (s, d) in d_uni.add_symbol(sym) {
                    uni_set.insert(s, d);
                }
                for (s, d) in &leg_set {
                    let u = uni_set.get(s);
                    assert!(
                        u.is_some(),
                        "unified must deliver everything legacy does (seed {seed}, seq {s})"
                    );
                    assert_eq!(u.unwrap(), d, "bytes diverged at seq {s} (seed {seed})");
                }
            }
            total_extra += uni_set.len() - leg_set.len();
        }
        println!(
            "unified extra deliveries over legacy sliding (rank-loss defect recovered): {total_extra}"
        );
    }

    /// Decoder-side advance parity and probe surfaces vs the sliding machine.
    #[test]
    fn unified_advance_and_probe_parity() {
        let ss = 32u16;
        let mut enc = RlcWindowEncoder::new(ss);
        let mut d_leg = RlcWindowDecoder::new(ss);
        let mut d_uni = UnifiedDecoder::new(ss);
        let mut syms = Vec::new();
        for i in 0..40u64 {
            syms.push(enc.add_source(&vec![(i + 1) as u8; 24]));
        }
        for (i, s) in syms.iter().enumerate() {
            if i % 7 != 3 {
                d_leg.add_symbol(s);
                d_uni.add_symbol(s);
            }
        }
        assert_eq!(d_uni.frontier_probe(0, 39), d_leg.frontier_probe(0, 39));
        assert_eq!(d_uni.rank_in(0, 40), d_leg.rank_in(0, 40));
        d_leg.advance(20);
        d_uni.advance(20);
        assert_eq!(d_uni.frontier_probe(20, 39), d_leg.frontier_probe(20, 39));
        // a trailing repair over the retained region still recovers the hole
        let r = enc.generate_repair_range(28, 8).unwrap(); // covers hole 31
        let a = sorted(d_leg.add_symbol(&r));
        let b = sorted(d_uni.add_symbol(&r));
        assert_eq!(
            a.iter().map(|(s, _)| *s).collect::<Vec<_>>(),
            b.iter().map(|(s, _)| *s).collect::<Vec<_>>()
        );
        assert!(b.iter().any(|(s, _)| *s == 31));
    }

    /// The sliding decoder's rank-loss defect, isolated: a repair pivots at a
    /// lost seq; the source then arrives late. Sliding discards the displaced row and
    /// cannot recover a second hole; unified re-assimilates it and can.
    #[test]
    fn unified_recovers_rank_legacy_drops_on_late_source() {
        let ss = 32u16;
        let mut enc = RlcWindowEncoder::new(ss);
        let mut d_leg = RlcWindowDecoder::new(ss);
        let mut d_uni = UnifiedDecoder::new(ss);
        let mut syms = Vec::new();
        for i in 0..10u64 {
            syms.push(enc.add_source(&vec![(i + 1) as u8; 24]));
        }
        // holes: 2 and 5. Feed everything else first.
        for (i, s) in syms.iter().enumerate() {
            if i != 2 && i != 5 {
                d_leg.add_symbol(s);
                d_uni.add_symbol(s);
            }
        }
        // one repair over [0,10): reduces to a 2-unknown row pivoting at 2.
        let r = enc.generate_repair_range(0, 10).unwrap();
        assert!(d_leg.add_symbol(&r).is_empty());
        assert!(d_uni.add_symbol(&r).is_empty());
        // seq 2's source arrives late: the pivot row is displaced. Sliding
        // discards it (rank lost); unified folds it into an equation over
        // seq 5 — recovering both.
        let a = sorted(d_leg.add_symbol(&syms[2]));
        let b = sorted(d_uni.add_symbol(&syms[2]));
        let sa: Vec<u64> = a.iter().map(|(s, _)| *s).collect();
        let sb: Vec<u64> = b.iter().map(|(s, _)| *s).collect();
        assert_eq!(sa, vec![2], "legacy: only the late source itself");
        assert_eq!(sb, vec![2, 5], "unified: displaced row recovers seq 5 too");
        assert_eq!(&b[1].1[..24], &vec![6u8; 24][..]);
    }

    /// Paper §5.2 "Retained state": below `advance`'s floor a source copy is
    /// refused and counted, not re-delivered.
    #[test]
    fn a_source_below_the_floor_is_refused_and_counted() {
        let ss = 32u16;
        let mut enc = RlcWindowEncoder::new(ss);
        let mut dec = UnifiedDecoder::new(ss);
        let syms: Vec<_> = (0..2000u64).map(|i| enc.add_source(&vec![i as u8; 24])).collect();
        for s in &syms {
            assert_eq!(dec.add_symbol(s).len(), 1);
        }
        dec.advance(1500);
        assert!(dec.add_symbol(&syms[100]).is_empty(), "below the floor: refused");
        let st = dec.diag_stats().unwrap();
        assert!(st.contains("below_floor=1"), "{st}");
    }

    /// A repair whose whole span lies at or below the floor is decode-inert:
    /// refused and counted, no rank claimed. One straddling the floor is live.
    #[test]
    fn a_repair_ending_at_or_below_the_floor_is_refused_and_counted() {
        let ss = 32u16;
        let mut enc = RlcWindowEncoder::new(ss);
        let mut dec = UnifiedDecoder::new(ss);
        for i in 0..2000u64 {
            let s = enc.add_source(&vec![i as u8; 24]);
            assert_eq!(dec.add_symbol(&s).len(), 1);
        }
        dec.advance(1500);
        let useful = dec.repairs_useful();
        let r = enc.generate_repair_range(100, 200).unwrap(); // [100, 300)
        assert!(dec.add_symbol(&r).is_empty());
        let st = dec.diag_stats().unwrap();
        assert!(st.contains("below_floor=1"), "{st}");
        assert_eq!(dec.repairs_useful(), useful, "a refused repair claims no rank");
        // [1400, 1600) straddles the floor: not below it, so not counted.
        let r = enc.generate_repair_range(1400, 200).unwrap();
        let _ = dec.add_symbol(&r);
        let st = dec.diag_stats().unwrap();
        assert!(st.contains("below_floor=1"), "a straddling repair is live: {st}");
    }

    /// One drain of fresh sources; returns what arrives (~`loss` dropped).
    fn drain_arrivals(
        enc: &mut RlcWindowEncoder,
        rng: &mut ChaCha8Rng,
        syms: &mut Vec<WireSymbol>,
        drain: usize,
        loss: f64,
    ) -> Vec<WireSymbol> {
        let mut arr = Vec::new();
        for _ in 0..drain {
            let i = syms.len();
            let mut p = vec![0u8; 40];
            rng.fill(&mut p[..]);
            p[0] = (i & 0xff) as u8;
            let s = enc.add_source(&p);
            syms.push(s.clone());
            if rng.gen::<f64>() >= loss {
                arr.push(s);
            }
        }
        arr
    }

    /// Repairs over the live window `[lo, newest]` for the current holes
    /// (one per hole plus slack).
    fn live_repairs(enc: &mut RlcWindowEncoder, lo: u64, newest: u64, holes: usize) -> Vec<WireSymbol> {
        (0..holes + 2)
            .filter_map(|_| enc.generate_repair_range(lo, (newest + 1 - lo) as u16))
            .collect()
    }

    /// Paper §5.2 "Retained state": with `advance(F)` per drain, F the
    /// decode-inert floor, no retained key sits below the last floor and the
    /// payload store stays within 2·W_cap + 1 plus what is held above the
    /// frontier, whatever duplicates arrive (copies re-fed far below, and
    /// just below, F are refused rather than re-entering the retained state).
    #[test]
    fn retained_state_stays_above_the_floor_and_within_two_w_cap_plus_one_drain() {
        let ss = 48u16;
        let (w_cap, drain, n) = (200u64, 32usize, 20_000usize);
        let mut rng = ChaCha8Rng::seed_from_u64(0x5EED_0B);
        let mut enc = RlcWindowEncoder::new(ss);
        let mut dec = UnifiedDecoder::new(ss);
        let mut syms: Vec<WireSymbol> = Vec::new();
        let mut got: BTreeSet<u64> = BTreeSet::new();
        let (mut nexp, mut floor) = (0u64, 0u64);
        let mut max_recovered = 0usize;
        while syms.len() < n {
            let mut arr = drain_arrivals(&mut enc, &mut rng, &mut syms, drain, 0.05);
            arr.shuffle(&mut rng);
            for s in &arr {
                for (q, _) in dec.add_symbol(s) {
                    got.insert(q);
                }
            }
            let newest = syms.len() as u64 - 1;
            let holes: Vec<u64> = (nexp..=newest).filter(|q| !got.contains(q)).collect();
            if let Some(&lo) = holes.first() {
                for r in live_repairs(&mut enc, lo, newest, holes.len()) {
                    for (q, _) in dec.add_symbol(&r) {
                        got.insert(q);
                    }
                }
            }
            while got.contains(&nexp) {
                nexp += 1;
            }
            floor = nexp.saturating_sub(1).saturating_sub(2 * w_cap);
            dec.advance(floor);
            enc.advance(floor);
            // Duplicate copies far below F and just below F.
            for q in [floor.checked_sub(300), floor.checked_sub(1)].into_iter().flatten() {
                let _ = dec.add_symbol(&syms[q as usize]);
            }
            let [rec, del, seen, piv] = dec.min_retained_keys();
            for (name, m) in [("recovered", rec), ("delivered", del), ("seen", seen), ("row pivot", piv)] {
                assert!(
                    m.map_or(true, |k| k >= floor),
                    "{name} holds key {m:?} below the floor {floor} (nexp {nexp})"
                );
            }
            let above = newest + 1 - nexp;
            let bound = 2 * w_cap as usize + 1 + drain + above as usize;
            assert!(
                dec.recovered_len() <= bound,
                "recovered {} > 2*W_cap+1+drain+above = {bound} (nexp {nexp})",
                dec.recovered_len()
            );
            max_recovered = max_recovered.max(dec.recovered_len());
        }
        assert!(floor > 10_000, "the floor must have advanced through the run ({floor})");
        println!("retained: max recovered {max_recovered} (2*W_cap+1 = {})", 2 * w_cap + 1);
    }

    /// Exactly-once delivery under duplicates, reordering and repairs, with
    /// the floor advancing per drain: a source copy up to 3·W_cap behind the
    /// frontier (below the floor once the frontier is past 2·W_cap) is never
    /// re-delivered, and every seq below the final frontier arrives once with
    /// its exact bytes.
    #[test]
    fn exactly_once_under_duplicates_and_repairs() {
        let ss = 48u16;
        // n is a whole number of drains: `drain_arrivals` always emits `drain`.
        let (w_cap, drain, n) = (64u64, 32usize, 2_496usize);
        for seed in 0..12u64 {
            let mut rng = ChaCha8Rng::seed_from_u64(0xE0CE ^ seed);
            let mut enc = RlcWindowEncoder::new(ss);
            let mut dec = UnifiedDecoder::new(ss);
            let mut syms: Vec<WireSymbol> = Vec::new();
            let mut got: BTreeMap<u64, Bytes> = BTreeMap::new();
            let mut nexp = 0u64;
            let deliver = |out: Vec<(u64, Bytes)>, syms: &Vec<WireSymbol>, got: &mut BTreeMap<u64, Bytes>| {
                for (q, b) in out {
                    assert_eq!(b, syms[q as usize].data, "bytes of seq {q} (seed {seed})");
                    assert!(got.insert(q, b).is_none(), "seq {q} delivered twice (seed {seed})");
                }
            };
            let mut round = 0usize;
            while syms.len() < n || nexp < n as u64 {
                round += 1;
                assert!(round < 500, "no progress (seed {seed}, nexp {nexp})");
                let mut arr = if syms.len() < n {
                    drain_arrivals(&mut enc, &mut rng, &mut syms, drain, 0.10)
                } else {
                    Vec::new()
                };
                // immediate and late duplicates (up to 3·W_cap behind)
                let newest = syms.len() as u64 - 1;
                for s in arr.clone() {
                    if rng.gen::<f64>() < 0.15 {
                        arr.push(s);
                    }
                }
                for _ in 0..8 {
                    let back = rng.gen_range(0..3 * w_cap);
                    arr.push(syms[newest.saturating_sub(back) as usize].clone());
                }
                arr.shuffle(&mut rng);
                for s in &arr {
                    deliver(dec.add_symbol(s), &syms, &mut got);
                }
                let holes: Vec<u64> = (nexp..=newest).filter(|q| !got.contains_key(q)).collect();
                if let Some(&lo) = holes.first() {
                    for r in live_repairs(&mut enc, lo, newest, holes.len()) {
                        deliver(dec.add_symbol(&r), &syms, &mut got);
                        if rng.gen::<f64>() < 0.3 {
                            deliver(dec.add_symbol(&r), &syms, &mut got); // immediate dup
                        }
                    }
                }
                while got.contains_key(&nexp) {
                    nexp += 1;
                }
                let floor = nexp.saturating_sub(1).saturating_sub(2 * w_cap);
                dec.advance(floor);
                enc.advance(floor);
            }
            assert_eq!(nexp, n as u64, "seed {seed}");
            assert_eq!(got.len(), n, "every seq delivered exactly once (seed {seed})");
        }
    }

    /// Threading R3 step 0 (status §22): the decoder's per-symbol cost on an
    /// in-order, loss-free stream at the c1d symbol size, against the prune
    /// cadence. Before R3 the receiver called `advance` once per
    /// `REPORT_INTERVAL` (2 s ≈ 140 k symbols at c1d); the arms are that
    /// cadence, every 1 000 symbols, and every 32 (one owner batch = the
    /// per-drain cadence), all to the same lag (400 = 2 × the default window
    /// cap). One proactive repair of width 200 per 20 sources (all on the
    /// k = 0 fast path: no loss). Timed: `add_symbol` and `advance` only. A
    /// readout, not a gate (the exactly-once assert is its only check).
    #[test]
    #[ignore = "measurement: run explicitly with --release --ignored --nocapture"]
    fn bench_in_order_add_symbol_against_the_prune_cadence() {
        use std::time::Instant;
        let ss = 1182u16;
        let n: u64 = 300_000;
        for every in [140_000u64, 1_000, 32] {
            let mut enc = RlcWindowEncoder::new(ss);
            let mut dec = UnifiedDecoder::new(ss);
            let payload = vec![0x5au8; ss as usize];
            let (mut src_ns, mut rep_ns, mut adv_ns, mut adv_max) = (0u128, 0u128, 0u128, 0u128);
            let (mut n_rep, mut n_adv, mut out_n) = (0u64, 0u64, 0usize);
            for i in 0..n {
                let s = enc.add_source(&payload);
                let t = Instant::now();
                out_n += dec.add_symbol(&s).len();
                src_ns += t.elapsed().as_nanos();
                if i % 20 == 19 && i >= 200 {
                    let r = enc.generate_repair_range(i - 199, 200).unwrap();
                    let t = Instant::now();
                    out_n += dec.add_symbol(&r).len();
                    rep_ns += t.elapsed().as_nanos();
                    n_rep += 1;
                }
                if i % 1_000 == 999 {
                    enc.advance(i.saturating_sub(400));
                }
                if i % every == every - 1 {
                    let t = Instant::now();
                    dec.advance(i.saturating_sub(400));
                    let d = t.elapsed().as_nanos();
                    adv_ns += d;
                    adv_max = adv_max.max(d);
                    n_adv += 1;
                }
            }
            assert_eq!(out_n as u64, n, "every source delivered exactly once");
            println!(
                "[DECBENCH] every={every} src_ns_per={:.0} rep_ns_per={:.0} adv_n={n_adv} adv_max_us={} adv_ns_per_src={:.0} total_ns_per_src={:.0} {}",
                src_ns as f64 / n as f64,
                rep_ns as f64 / n_rep.max(1) as f64,
                adv_max / 1_000,
                adv_ns as f64 / n as f64,
                (src_ns + rep_ns + adv_ns) as f64 / n as f64,
                dec.diag_stats().unwrap_or_default(),
            );
        }
    }
}

#[cfg(test)]
mod fast_path_tests {
    use super::super::rlc_window::RlcWindowEncoder;
    use super::super::window_traits::{WindowDecoder as _, WindowEncoder};
    use super::*;
    use rand::prelude::*;
    use rand_chacha::ChaCha8Rng;

    /// Re-wrap a plain repair as a filling-generation one whose coded width is
    /// `cw` (the layout `generation.rs` writes): FILL_FLAG on the index and the
    /// width as two bytes after the header.
    fn as_fill(r: &WireSymbol, cw: u16) -> WireSymbol {
        let mut d = r.data.to_vec();
        let idx = u32::from_le_bytes(d[10..14].try_into().unwrap()) | FILL_FLAG;
        d[10..14].copy_from_slice(&idx.to_le_bytes());
        d.splice(REPAIR_HEADER_SIZE..REPAIR_HEADER_SIZE, cw.to_le_bytes());
        WireSymbol { data: d.into(), ..r.clone() }
    }

    #[test]
    fn a_known_coded_prefix_is_redundant_with_zero_gf_work() {
        let ss = 32u16;
        let mut enc = RlcWindowEncoder::new(ss);
        let mut dec = UnifiedDecoder::new(ss);
        let syms: Vec<_> = (0..12u64).map(|i| enc.add_source(&vec![i as u8 + 1; 20])).collect();
        // Sources 0..8 known; 8.. unknown.
        for s in &syms[..8] {
            dec.add_symbol(s);
        }
        let wide = enc.generate_repair_range(0, 12).unwrap();
        let useful = dec.repairs_useful();
        GF_WORK.with(|c| c.set(0));
        // Coded prefix [0, 8) is all known: redundant, no GF work, even though
        // the wire width (12) covers unknown columns.
        let out = dec.add_symbol(&as_fill(&wide, 8));
        assert!(out.is_empty());
        assert_eq!(GF_WORK.with(|c| c.get()), 0, "the fast path did GF work");
        assert_eq!(dec.repairs_useful(), useful);
        // Control: a prefix reaching an unknown column does the work.
        let wide2 = enc.generate_repair_range(0, 12).unwrap();
        dec.add_symbol(&as_fill(&wide2, 9));
        assert!(GF_WORK.with(|c| c.get()) > 0, "the slow path must register GF work");
    }

    /// Fast path on vs off, over random loss/reorder/duplication with fill and
    /// plain repairs: identical per-call output, usefulness and retained state.
    #[test]
    fn the_prefix_fast_path_changes_no_output() {
        for seed in 0..25u64 {
            let mut rng = ChaCha8Rng::seed_from_u64(0xF457 ^ seed);
            let ss = 40u16;
            let mut enc = RlcWindowEncoder::new(ss);
            let mut a = UnifiedDecoder::new(ss);
            let mut b = UnifiedDecoder::new(ss);
            let mut feed: Vec<WireSymbol> = Vec::new();
            for i in 0..120u64 {
                let mut p = vec![0u8; 30];
                rng.fill(&mut p[..]);
                feed.push(enc.add_source(&p));
                if rng.gen::<f64>() < 0.5 && i > 12 {
                    let w = 3 + (rng.gen::<u64>() % 9);
                    let r = enc.generate_repair_range(i + 1 - w, w as u16).unwrap();
                    let cw = (rng.gen::<u64>() % (w + 1)) as u16;
                    feed.push(if rng.gen::<bool>() { as_fill(&r, cw) } else { r });
                }
            }
            feed.retain(|_| rng.gen::<f64>() > 0.2);
            for _ in 0..40 {
                let (i, j) = (rng.gen_range(0..feed.len()), rng.gen_range(0..feed.len()));
                feed.swap(i, j);
            }
            let dup: Vec<_> = feed.iter().filter(|_| rng.gen::<f64>() < 0.2).cloned().collect();
            feed.extend(dup);
            for (n, sym) in feed.iter().enumerate() {
                FAST_PATH_OFF.with(|c| c.set(false));
                let oa = a.add_symbol(sym);
                FAST_PATH_OFF.with(|c| c.set(true));
                let ob = b.add_symbol(sym);
                assert_eq!(oa, ob, "seed {seed} call {n}");
                assert_eq!(a.repairs_useful(), b.repairs_useful(), "seed {seed} call {n}");
            }
            FAST_PATH_OFF.with(|c| c.set(false));
            assert_eq!(a.diag_stats(), b.diag_stats(), "seed {seed}: retained state");
        }
    }
}

/// `[RFA]` probe: the receiver reads "already recovered" from its own
/// `received_seqs` instead of the decoder's `seq_probe`; the counters must not
/// move on a recorded trace.
#[cfg(test)]
mod rfa_probe_tests {
    use super::super::rlc_window::RlcWindowEncoder;
    use super::super::window_traits::{WindowDecoder as _, WindowEncoder};
    use super::*;
    use crate::net::classify_recv_repair;
    use rand::prelude::*;
    use rand_chacha::ChaCha8Rng;

    #[test]
    fn rfa_classes_are_equal_with_the_receivers_bitmap_read() {
        let mut classes = [0u64; 4];
        for seed in 0..25u64 {
            let mut rng = ChaCha8Rng::seed_from_u64(0xCFA ^ seed);
            let ss = 32u16;
            let mut enc = RlcWindowEncoder::new(ss);
            let mut dec = UnifiedDecoder::new(ss);
            let mut received = SeqBits::new();
            let mut feed: Vec<WireSymbol> = Vec::new();
            for i in 0..300u64 {
                let mut p = vec![0u8; 24];
                rng.fill(&mut p[..]);
                feed.push(enc.add_source(&p));
                if rng.gen::<f64>() < 0.4 && i > 8 {
                    let w = 3 + (rng.gen::<u64>() % 6);
                    feed.push(enc.generate_repair_range(i + 1 - w, w as u16).unwrap());
                }
            }
            feed.retain(|_| rng.gen::<f64>() > 0.2);
            for _ in 0..60 {
                let (i, j) = (rng.gen_range(0..feed.len()), rng.gen_range(0..feed.len()));
                feed.swap(i, j);
            }
            let dup: Vec<_> = feed.iter().filter(|_| rng.gen::<f64>() < 0.2).cloned().collect();
            feed.extend(dup);
            let mut highest = 0u64;
            for (n, sym) in feed.iter().enumerate() {
                if !sym.is_repair {
                    let (seen, rec_old, _) = dec.seq_probe(sym.block_id);
                    let rec_new = received.contains(sym.block_id);
                    let overdue = sym.block_id < highest;
                    let old = classify_recv_repair(seen, rec_old, overdue);
                    let new = classify_recv_repair(seen, rec_new, overdue);
                    assert_eq!(old, new, "seed {seed} call {n} seq {}", sym.block_id);
                    classes[old as usize] += 1;
                }
                for (seq, _) in dec.add_symbol(sym) {
                    received.insert(seq);
                    highest = highest.max(seq);
                }
                if !sym.is_repair {
                    highest = highest.max(sym.block_id);
                }
                // The receiver prunes both at the same floor, every wait.
                if n % 25 == 24 {
                    let mut f = 0;
                    while received.contains(f) {
                        f += 1;
                    }
                    let floor = f.saturating_sub(40);
                    received.prune_below(floor);
                    dec.advance(floor);
                }
            }
        }
        assert!(classes.iter().all(|&c| c > 0), "every class must be exercised: {classes:?}");
    }
}
