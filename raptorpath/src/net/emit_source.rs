//! The window sender's source-symbol emission step: one framed packet in,
//! encoder intake + wire placement + accounting + proactive repair out.
//!
//! The mutable sender locals live in [`SenderState`], the resolve-once
//! configuration in [`SenderPolicy`](super::sender_policy::SenderPolicy),
//! and the shared engine handles in [`SenderCtx`]; `run_window_sender` calls
//! [`emit_source`] from each of its source-emission sites.
//!
//! Ordering constraints:
//!   * the scheduler (the sender's own TX half, threading Q2: plain `&mut`,
//!     no lock) is read and written in this order: the source placement pick, the ETA stamp, the
//!     in-flight charge (taken with the sequence, `BatchCounter::next_charged`),
//!     the Copa `on_sent`/`charge_src`/`on_src_sent` block,
//!     the redundant-source pick and its charge, the worst-loss ε read, the
//!     taper `spare_capacity`/estimator read, the
//!     per-correction worst-loss read, the correction placement pick, and the
//!     correction's charge;
//!   * in the taper block the FEC controller is read before the scheduler;
//!   * the `RWM_EMIT_BATCH` taper cache short-circuits the derived
//!     recomputation but still feeds the A* send-rate anchor per symbol;
//!   * no `P_lost` retransmit branch remains (ADR-0079): every proactive slot
//!     is coded, so no copy decision, and no shed decision, sits in this step.
//!
//! The paced generation coded-emission block, the deficit recovery loop, the
//! NACK/gap repair dispatch, the tail ARQ sweep, the ack/SACK drains and the
//! dynamic store-cap refresh live elsewhere in the sender and read the same
//! `SenderState` fields, which is why they are `pub(crate)`.

use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use tracing::warn;

use super::sender_policy::SenderPolicy;
use super::seq_ring::SeqRing;
use super::{
    BatchCounter,
    CopaFeed, create_window_encoder, now_pair, now_us, percap_charge, select_repair_path,
    select_source_path, shed_deadline_us, window_source_paths_into,
};
use crate::control::{FecRateController, RepairRateCache, SendRateAnchor, TaperBudget};
use crate::fec::{FecBackend, WindowEncoder, WireSymbol};
use crate::monitor::stats::SharedStats;
use crate::transport::QuicTransport;
use crate::control::fec_rate::ProtocolHint;

/// Staleness bound for the cached taper/span math (µs): one burst at
/// the service wall is ~3 ms; 50 ms only binds on low-rate paths.
const TAPER_CACHE_MAX_AGE_US: u64 = 50_000;

/// The engine handles the emission step needs. The scheduler's TX half and
/// the FEC controller are the sender's own (threading Q2: owned by the
/// sender task, lent here as `&mut` — no mutex); the rest are shared
/// handles. Built by the sender at each emission site.
pub(crate) struct SenderCtx<'a> {
    pub scheduler: &'a mut crate::scheduler::Scheduler,
    pub fec_controller: &'a mut FecRateController,
    pub transport: &'a Arc<QuicTransport>,
    pub stats: &'a Arc<SharedStats>,
    pub batch_counter: &'a BatchCounter,
    pub window_ack_seq: &'a Arc<AtomicU64>,
    /// `Some(..)` in plain in-order mode when the Copa delivery feed is on.
    /// `None` = shipped path.
    pub copa_feed: Option<&'a Arc<CopaFeed>>,
    /// The hand-off gate (paper §6.8; inert unless `RWM_HOFF_GATE`).
    pub hg: &'a mut super::hoff_gate::HandoffGate,
}

/// The window sender's mutable state — the encoder and every local the
/// emission step writes.
///
/// The rest of `run_window_sender` (the ack/SACK drains, the NACK repair
/// dispatch, the DIAG print, the tail sweep) reads and writes these fields
/// too; the struct lets the emission step be an ordinary function.
pub(crate) struct SenderState {
    /// Codec pinned at startup — created once, never rebuilt.
    pub encoder: Box<dyn WindowEncoder>,

    /// Sent-data store (reliable mode only): seq → the exact source
    /// WireSymbol as sent. This is the retention contract — bytes retained
    /// until the peer's cumulative ack passes them (removal by ack only), so
    /// an aged SACK-confirmed hole that slid out of the coding window is
    /// recovered by a targeted retransmit of exactly this symbol. Bounded by
    /// RELIABLE_STORE_MAX via TUN-read backpressure, never by eviction.
    pub sent_store: SeqRing<WireSymbol>,
    /// Retransmit buffer: maps seq → (send_time_us, path_id). Feeds the NACK
    /// path, the shed law and the tail sweep. Symbols are removed on ACK.
    /// Metadata only — under EVICT the source bytes die with window eviction.
    pub retransmit_buffer: SeqRing<(u64, u32)>,
    /// Maps source seq → path it was sent on (for cross-path retransmission).
    /// Ordered (not HashMap) so the per-path ack attribution can range-query
    /// the seqs in a SACK / cumulative-ack span.
    ///
    /// The three per-seq maps above are [`SeqRing`]s, not `BTreeMap`s: their
    /// keys are the encoder's consecutive source seqs, inserted in order and
    /// pruned only as a prefix (cumulative ack / window floor), so a ring
    /// indexed by `seq − base` has the map's exact semantics without a node
    /// allocation per insert or a tree rebuild per ack. The retransmit
    /// buffer's individual removals (shed, NACK) leave holes the ring handles.
    pub source_path_map: SeqRing<u32>,
    /// The newest receiver gap-snapshot version the gap path has dequeued
    /// (`V*`, `net/snapver.rs`). Here, beside the encoder, because the
    /// version counts this transfer's seq space and must die with it.
    pub snap_order: super::SnapOrder,
    /// seq → last NACK-retransmit time (µs). Repeated gap acks for the same
    /// hole (they arrive every GAP_ACK_MIN_INTERVAL while it persists) must
    /// not resend the symbol more than once per SRTT — but may resend after
    /// an SRTT, which escalates naturally if the retransmit itself dies.
    /// Value = (last retransmit time µs, path the retransmit flew on). The
    /// path is the `RWM_RECOV_MP` live-flight input (the retransmit inherits
    /// the in-flight clock of its own path); with the gate off only the time
    /// is read.
    pub nack_retx_at: std::collections::HashMap<u64, (u64, u32)>,

    /// Last source path used (for NACK repair path selection outside the
    /// emission step).
    pub last_source_path: u32,
    /// Wall-clock (µs) of the last new source-symbol send (idle-triggered
    /// recovery). Initialized to "now" so a transfer that stalls before
    /// sending anything is treated as active until it idles.
    pub last_source_send_us: u64,
    /// Last source-intake time (generation-mode pacing input).
    pub gen_last_source_us: u64,
    /// Source symbols sent in the current reporting period.
    pub source_symbols_this_period: u64,
    /// Source pacing token bucket (symbols). Refilled at the link rate each
    /// loop iteration; one token is consumed per source symbol on the wire.
    pub src_tokens: f64,

    // ── Per-path store attribution (the `[DIAG] sout=` gauge) ────────────
    /// seq → account path, in lockstep with `sent_store` (charge on insert,
    /// release on ack-removal only — the retention contract).
    pub percap_acct: BTreeMap<u64, u32>,
    /// path → outstanding gauge (Σ over `percap_acct`; DIAG `sout=`).
    pub percap_out: std::collections::HashMap<u32, usize>,

    // ── Proactive-repair emission state ──────────────────────────────────
    /// Fractional repair accumulator: tracks sub-symbol repair debt.
    /// Driven by TaperFunction density when GE data is available,
    /// falls back to flat rate from compute_repair_rate_capped.
    pub repair_debt: f64,
    /// Source symbol counter for taper time offset (symbols since window
    /// start).
    pub taper_offset: u64,
    /// Budget-conserving taper (`RWM_TAPER_R`): emission consumes r as
    /// computed (a per-window budget) instead of r per ack cycle.
    pub taper_budget: TaperBudget,
    /// Windowed-max send-rate anchor (`RWM_ASTAR_ANCHOR`), fed by the
    /// sender's own send events, with gap-spanning buckets discarded.
    pub astar_anchor: SendRateAnchor,
    /// RWM_EMIT_BATCH per-burst cache: (repair_rate, span_params, estimator
    /// RTT at refresh).
    pub taper_cache: Option<(f64, Option<(u64, u64)>, Duration)>,
    pub taper_cache_syms: usize,
    pub taper_cache_at_us: u64,
    /// Stage 1c: the cadenced repair rate every window-path reader shares
    /// (see [`RepairRateCache`] and [`cadenced_repair_rate`]).
    pub rate_cache: RepairRateCache,

    // ── δ-honest overload shedding ──────────────────────────────────────
    /// Seqs shed by the δ law (never served again; pruned at the cumulative
    /// frontier — the split_off twin).
    pub shed_seqs: BTreeSet<u64>,
    pub shed_total: u64, #[cfg(any(debug_assertions, feature = "test-seams"))] pub acct: super::account::Account, #[cfg(feature = "test-seams")] pub priced: super::priced::Priced,
    /// Past-deadline candidates the ρ budget refused (the serialize arm of
    /// the law — visible in DIAG so the budget's bite is measurable).
    pub shed_denied: u64,
    /// `shed_total` split by decision site: the P_lost slot path / the NACK path.
    pub shed_slot: u64,
    pub shed_nack: u64,
    /// The live derived 1−ρ budget fraction and δ deadline (µs), refreshed
    /// per source symbol alongside the span parameters.
    pub shed_budget_frac: f64,
    pub shed_deadline_us_live: u64,

    // ── Instruments (RWM_DIAG only; behaviour-inert) ─────────────────────
    /// GLIFE per-generation lifecycle: anchor → (first_src, sealed,
    /// last_emit) µs.
    pub gl: std::collections::HashMap<u64, (u64, u64, u64)>,
    /// Cumulative first source placements per path.
    pub c8c_src_placed: std::collections::HashMap<u32, u64>,
    /// Last ~500 ms span-law trace stamp.
    pub span_diag_last_us: u64,
    /// The taper-copy count under `RWM_DIAG` (`plost=`): always 0 since
    /// ADR-0079. Kept so `[DIAG] plost=` parses.
    pub mpd_plost_retx: u64,

    /// Reused scratch for `window_source_paths_into` (the repair placement's
    /// covered-path list), so a correction symbol allocates nothing for it.
    pub covered_scratch: Vec<u32>,
    /// The wire-frame arena the emission step's compact DATA frames are
    /// carved from (`QuicTransport::send_symbol`): one allocation per
    /// `WIRE_ARENA_CHUNK` instead of one per datagram.
    pub wire_arena: bytes::BytesMut,
    /// Threading Q1: the sender's per-path staging for the I/O owners —
    /// every datagram this task emits is staged here and handed to its
    /// path's owner once per loop iteration (`QuicTransport::flush`, right
    /// before the loop waits): one batch per Law-0 burst.
    pub tx: crate::transport::TxBatch,
}

impl SenderState {
    /// Build the sender's mutable state. Every initializer is pure (empty
    /// collections, zeroed counters, and the startup-pinned encoder); the two
    /// wall-clock stamps are passed in so the caller controls when in setup
    /// they are sampled.
    #[allow(clippy::too_many_arguments)]
    pub fn new(
        fec_backend: FecBackend,
        symbol_size: u16,
        gen_size: usize,
        pipeline: usize,
        systematic: bool,
        generation: bool,
        gen_repair_floor: f64,
        gen_last_source_us: u64,
        last_source_send_us: u64,
    ) -> Self {
        // Codec pinned at startup — created once, never rebuilt.
        let encoder: Box<dyn WindowEncoder> = if systematic {
            Box::new(crate::fec::GenerationEncoder::new_systematic(
                symbol_size,
                gen_size,
                pipeline,
                gen_repair_floor,
            ))
        } else if generation {
            Box::new(crate::fec::GenerationEncoder::new(
                symbol_size,
                gen_size,
                pipeline,
                gen_repair_floor,
            ))
        } else {
            create_window_encoder(fec_backend, symbol_size)
        };
        Self {
            encoder,
            sent_store: SeqRing::new(),
            retransmit_buffer: SeqRing::new(),
            source_path_map: SeqRing::new(),
            snap_order: super::SnapOrder::default(),
            nack_retx_at: std::collections::HashMap::new(),
            last_source_path: 0,
            last_source_send_us,
            gen_last_source_us,
            source_symbols_this_period: 0,
            src_tokens: 0.0,
            percap_acct: BTreeMap::new(),
            percap_out: std::collections::HashMap::new(),
            repair_debt: 0.0,
            taper_offset: 0,
            taper_budget: TaperBudget::new(),
            astar_anchor: SendRateAnchor::new(),
            taper_cache: None,
            taper_cache_syms: 0,
            taper_cache_at_us: 0,
            rate_cache: RepairRateCache::default(),
            shed_seqs: BTreeSet::new(),
            shed_total: 0, #[cfg(any(debug_assertions, feature = "test-seams"))] acct: Default::default(), #[cfg(feature = "test-seams")] priced: Default::default(),
            shed_denied: 0,
            shed_slot: 0,
            shed_nack: 0,
            shed_budget_frac: 0.0,
            shed_deadline_us_live: 0,
            gl: std::collections::HashMap::new(),
            c8c_src_placed: std::collections::HashMap::new(),
            span_diag_last_us: 0,
            mpd_plost_retx: 0,
            covered_scratch: Vec::new(),
            wire_arena: bytes::BytesMut::new(),
            tx: crate::transport::TxBatch::new(),
        }
    }
}

/// Test seam (ADR-0078, fail-closed test): the framed source buffer with this
/// index (counted from arming) has its first u16 replaced by 0xFFFF, a length
/// no symbol can hold, just before the encoder stores it. The encoder then
/// keeps the corrupted bytes, so every copy (duplicate send, retransmit, every
/// repair covering it) carries the same unframable symbol. `u64::MAX` = off.
/// Compiled only for tests and `--features test-seams`: the release binary
/// never contains it.
#[cfg(any(test, feature = "test-seams"))]
pub static TEST_CORRUPT_SEQ: AtomicU64 = AtomicU64::new(u64::MAX);
/// The original (uncorrupted) payload of the buffer `TEST_CORRUPT_SEQ` hit.
#[cfg(any(test, feature = "test-seams"))]
pub static TEST_CORRUPTED_PAYLOAD: std::sync::Mutex<Option<Vec<u8>>> = std::sync::Mutex::new(None);
/// When the seam fired, so a test can bound "ends within N s of the corruption"
/// without racing a polling loop.
#[cfg(any(test, feature = "test-seams"))]
pub static TEST_CORRUPTED_AT: std::sync::Mutex<Option<std::time::Instant>> = std::sync::Mutex::new(None);
/// Source buffers seen since arming; a test resets it with `TEST_CORRUPT_SEQ`.
#[cfg(any(test, feature = "test-seams"))]
pub static TEST_CORRUPT_COUNT: AtomicU64 = AtomicU64::new(0);

/// The most packets any framed source buffer has held since the process
/// started (observation only): proves a test really packed a symbol.
#[cfg(any(test, feature = "test-seams"))]
pub static TEST_MAX_PACKED: AtomicU64 = AtomicU64::new(0);

#[cfg(any(test, feature = "test-seams"))]
fn test_corrupt_framed(framed: bytes::Bytes) -> bytes::Bytes {
    if let Ok(p) = super::framing::unframe(&framed) {
        TEST_MAX_PACKED.fetch_max(p.count() as u64, Ordering::Relaxed);
    }
    let k = TEST_CORRUPT_SEQ.load(Ordering::Relaxed);
    if k == u64::MAX || TEST_CORRUPT_COUNT.fetch_add(1, Ordering::Relaxed) != k {
        return framed;
    }
    *TEST_CORRUPTED_PAYLOAD.lock().unwrap() = Some(framed.to_vec());
    *TEST_CORRUPTED_AT.lock().unwrap() = Some(crate::clock::now());
    let mut bad = framed.to_vec();
    bad[..2].copy_from_slice(&0xFFFFu16.to_le_bytes());
    bytes::Bytes::from(bad)
}

/// The hand-off gate's candidate step for one first send: with the gate on, the
/// paths the site's own decision admitted (`check` before the read), so one
/// decision pays for one send and there is no second read. Placement asks
/// `is_granted` per candidate (the same set as `granted()`, without building it).
/// Takes no retention bit; the caller's one `reliable` branch picks the placement law.
fn first_send_open(hg: &super::hoff_gate::HandoffGate) {
    debug_assert!(
        !hg.on() || hg.bypass().is_some() || !hg.has_views() || !hg.granted().is_empty(),
        "an untagged first send reached placement with no admitted path"
    );
}

/// Placement of one first send by the per-symbol law (the reliable arm), and its
/// witness staging.
pub(crate) fn place_first_send_symbol(
    hg: &mut super::hoff_gate::HandoffGate,
    sched: &crate::scheduler::Scheduler,
) -> u32 {
    first_send_open(hg);
    let source_path = if hg.on() {
        sched.place_symbol_among(false, &[], &|id| hg.is_granted(id)).unwrap_or(0)
    } else {
        sched.place_symbol(false, &[]).unwrap_or(0)
    };
    if hg.on() {
        hg.stage_first_send(source_path);
    }
    source_path
}

/// Placement of one first send on the single best path (the non-reliable arm),
/// and its witness staging.
pub(crate) fn place_first_send_best(
    hg: &mut super::hoff_gate::HandoffGate,
    sched: &crate::scheduler::Scheduler,
) -> u32 {
    first_send_open(hg);
    let source_path = if hg.on() {
        sched.best_source_path_among(&|id| hg.is_granted(id)).unwrap_or(0)
    } else {
        select_source_path(sched)
    };
    if hg.on() {
        hg.stage_first_send(source_path);
    }
    source_path
}

/// Feed one framed packet to the encoder, place it on the wire, account for
/// it, and emit the proactive repair its taper budget owes.
#[allow(clippy::too_many_arguments)]
pub(crate) fn emit_source(
    framed: bytes::Bytes,
    st: &mut SenderState,
    pol: &SenderPolicy,
    ctx: &mut SenderCtx<'_>,
) {
    // The framed buffer becomes the symbol's payload: the encoder window,
    // the retention store and the wire send below all share it (refcount
    // clones), and the wire frame is carved from `st.wire_arena`.
    #[cfg(any(test, feature = "test-seams"))]
    let framed = test_corrupt_framed(framed);
    let wire_sym = st.encoder.add_source_owned(framed);
    // GDIAG/GLIFE fill tracking: stamp the generation's first-source
    // and sealed instants (RWM_DIAG only; no-op on the shipped path).
    if pol.diag_on && pol.generation {
        let seq = wire_sym.block_id;
        let anchor = seq - (seq % pol.gen_size as u64);
        let e = st.gl.entry(anchor).or_insert((0, 0, 0));
        if e.0 == 0 {
            e.0 = now_us();
        }
        if seq % pol.gen_size as u64 == pol.gen_size as u64 - 1 {
            e.1 = now_us();
        }
    }

    // Retention: the store keeps the sent bytes until the peer acks them —
    // the coding window may slide past this symbol, but the data can no
    // longer be destroyed by eviction. Generation coding turns per-seq ARQ
    // off, so it needs no sent store (recovery is more coded symbols for the
    // generation, never an exact-seq resend); backpressure uses the
    // encoder's retained size instead.
    if pol.reliable && !pol.generation {
        st.sent_store.insert(wire_sym.block_id, wire_sym.clone());
    }

    // Send the source symbol. In reliable multipath mode, stripe by the
    // per-symbol placement law (softmax over marginal cost, paper §5.7);
    // a single path collapses to that path. Non-reliable (realtime/EVICT)
    // mode keeps the single best-path pick + redundant duplicate.
    //
    // Hand-off gate (paper §6.8): a first send goes to a path with room
    // (B_i < β_i), through the same placement law restricted to those paths.
    let source_path = if pol.reliable {
        place_first_send_symbol(&mut *ctx.hg, &*ctx.scheduler)
    } else {
        place_first_send_best(&mut *ctx.hg, &*ctx.scheduler)
    };
    st.last_source_path = source_path;
    // ── `[ETA]`: stamp the sender's own prediction ───────────────────────
    // `E_picked` is `E_i` (`Scheduler::place_e`) of the path the placement
    // law just chose. It is the same quantity the law's `load` term is built
    // from (there de-dimensionalised by `ref_srtt` and offset by the
    // deadline; here in raw seconds), so the receiver is told the sender's
    // own model rather than a second one.
    //
    // Read before `charge_in_flight` below, which is why it is its own short
    // acquisition: charging first would price this symbol's own backlog into
    // its own prediction.
    //
    // The same call updates `F-hat` (the running max of stamped arrival
    // times). Neither feeds a decision: the wire field feeds two gauges.
    //
    // Clock: this is the emission step's ONE clock read for the source
    // symbol (`src_now_i` is the same read as an `Instant`). The wire stamp
    // and the ETA stamp need it fresh, so it is taken here, after the
    // placement. Every other "now" of this symbol's decisions below (the
    // intake / last-send stamps, the retransmit-buffer send time, the taper
    // cache age, the cadenced-rate clock, the A* anchor feed) reuses it
    // instead of re-reading the clock; each of those sat between this point
    // and the end of the source send, so the reuse moves them by at most one
    // `send_symbols` (serialize + quinn handoff, incl. its connection-mutex
    // wait: mean 55 µs off-CPU in the P1 profile) plus a few short
    // scheduler reads — well inside one loop iteration (≈ 50–150 µs at
    // the measured rates). The correction loop's own reads and every other
    // wire stamp stay fresh.
    let (src_send_ts_us, src_now_i) = now_pair();
    // Last source-intake time (generation-mode pacing input).
    st.gen_last_source_us = src_send_ts_us;
    let eta_rel_us = ctx.scheduler.stamp_placement_eta(source_path, src_send_ts_us);
    // Idle-triggered recovery: stamp the last new-source send so the NACK
    // throttle can tell "actively pushing data" (repairs would load a
    // congested path) from "idle except for a hole" (targeted recovery is
    // free).
    st.last_source_send_us = src_send_ts_us;
    // Fungible frontier (paper §5.2): in coded-only mode the wire carries a
    // fresh random linear combination over the current window (which now
    // includes this source) instead of the raw systematic symbol. Any K
    // independent such combinations, from any path, reconstruct the K window
    // sources — so a coded symbol lost on the slow path is one
    // interchangeable degree of freedom, not a fixed in-order position. The
    // systematic bytes remain in the encoder window + retention store for the
    // targeted-ARQ backstop on aged holes.
    //
    // Generation coding decouples coded emission from source intake:
    // add_source only fills the generation here, and the paced token-bucket
    // block in the main loop does all wire sends (so coded symbols keep
    // flowing to complete buffered generations even while TUN reads are
    // paused by backpressure). Systematic-repair: the raw source rides the
    // wire as primary here (striped by the place_symbol pick above, delivered
    // out of order with zero decode); coded repair is emitted in the paced
    // generation block (ceil(len·r) per generation + deficit top-up).
    // Coded-only generation mode skips the per-source send. Both generation
    // submodes keep per-seq ARQ / sent_store / taper repair off (gated on
    // `!generation` below).
    if pol.systematic || !pol.generation {
        let coded;
        let on_wire: &WireSymbol = if pol.systematic {
            &wire_sym // raw systematic source is the primary
        } else if pol.coded_wire {
            coded = st.encoder.generate_repair();
            &coded
        } else {
            &wire_sym
        };
        let seqs = ctx.batch_counter.next_charged(&mut *ctx.scheduler, source_path);
        st.tx.mark(crate::transport::io_owner::SendKind::First);
        // The batch's `send_timestamp_us` is the key the ack's echo will
        // carry, so it must be the same instant the ETA stamp registered —
        // hence `src_send_ts_us` rather than a second `now_us()`.
        if let Err(e) = ctx.transport.send_symbol(
            &mut st.tx,
            source_path,
            on_wire,
            src_send_ts_us,
            seqs,
            eta_rel_us,
            &mut st.wire_arena,
        ) {
            warn!(source_path, ?e, "failed to send window source symbol");
        }
        {
            let sched = &mut *ctx.scheduler;
            if let Some(p) = sched.path_mut(source_path) {
                // Record the seq→path commitment + the BBR rate-sample send
                // snapshot so this seq's eventual WindowAck attribution
                // yields a clean send-interval delivery-rate sample on this
                // path. (Bulk back-to-back sends: app_limited = false; an
                // under-read sample can never lower the max filter.) A
                // paused feed must behave as absent: charging src_inflight
                // without the attribution to release it leaks src_inflight
                // and starves the anchor.
                if let Some(feed) = ctx.copa_feed.as_ref() {
                    feed.on_sent(wire_sym.block_id, source_path);
                    p.charge_src(1);
                    p.on_src_sent(wire_sym.block_id, false);
                }
            }
        }
        if let Some(ps) = ctx.stats.path_ref(source_path) {
            ps.symbols_sent.fetch_add(1, Ordering::Relaxed);
        }
        ctx.stats.fec.total_source_symbols.fetch_add(1, Ordering::Relaxed);
        st.source_symbols_this_period += 1;
        // Charge the paced source send against the link-rate token bucket
        // (the TUN-read gate refills + admits it).
        if pol.cc_pace {
            st.src_tokens -= 1.0;
        }
    }

    // Track which path this source was sent on (for cross-path retransmission)
    st.source_path_map.insert(wire_sym.block_id, source_path);
    // DIAG: per-path first source placement count.
    if pol.diag_on {
        *st.c8c_src_placed.entry(source_path).or_insert(0) += 1;
    }

    // The `[DIAG] sout=` gauge: charge this seq to its placement path's
    // outstanding account, in lockstep with the sent_store insert above
    // (percap_track ⊆ plain_dyn_cap ⊆ the reliable && !generation retention
    // mode, under RWM_DIAG only). Released only by the ack that removes it
    // from the store. A cross-path retransmit does not re-attribute.
    if pol.percap_track {
        percap_charge(&mut st.percap_acct, &mut st.percap_out, wire_sym.block_id, source_path);
    }

    // Add to the retransmit buffer (NACK, shed, tail sweep).
    // Generation coding disables per-seq ARQ entirely — no retransmit
    // buffer (so the tail ARQ sweep never arms) and no per-seq deficit
    // accounting. Recovery is generation-level (more coded symbols for a
    // short generation).
    if !pol.generation {
        st.retransmit_buffer.insert(wire_sym.block_id, (src_send_ts_us, source_path)); #[cfg(any(debug_assertions, feature = "test-seams"))] { st.acct.on_sent(&st.retransmit_buffer); }
    }

    // Redundant send for Realtime: duplicate source on second-best path
    if pol.protocol_hint == ProtocolHint::Realtime {
        let alt_path = {
            let sched = &*ctx.scheduler;
            sched.redundant_source_path(source_path)
        };
        if let Some(alt) = alt_path {
            let seqs = ctx.batch_counter.next_charged(&mut *ctx.scheduler, alt);
            if let Err(e) =
                ctx.transport.send_symbol(&mut st.tx, alt, &wire_sym, now_us(), seqs, 0, &mut st.wire_arena)
            {
                warn!(alt, ?e, "failed to send redundant source symbol");
            }
            if let Some(ps) = ctx.stats.path_ref(alt) {
                ps.symbols_sent.fetch_add(1, Ordering::Relaxed);
            }
        }
    }

    // Taper-driven repair accumulator with cwnd budget gate (ADR-0050,
    // paper §3.3).
    // Uses TaperFunction density τ(t) = A×(1-q)^t when GE data is available,
    // capped by spare capacity. Falls back to flat rate otherwise.
    // Generation coding does all coded emission in the ack-clocked
    // flow-control block in the main loop, so the per-source taper repair
    // is disabled here (it would double-emit and fight the flow control).
    if !pol.generation && st.encoder.window_size() > 1 {
        // RWM_EMIT_BATCH: the derived taper/span math refreshes at
        // burst granularity; per-symbol (bit-identical) when OFF.
        // The refresh follows the burst bound in force (Law 0:
        // `emit_burst_bound`), see `net::emit_burst::taper_recompute_due`.
        let taper_recompute = super::emit_burst::taper_recompute_due(
            pol.emit_batch_on,
            st.taper_cache.is_some(),
            st.taper_cache_syms,
            super::emit_burst::emit_burst_bound(pol.emit_burst),
            src_send_ts_us.saturating_sub(st.taper_cache_at_us),
            TAPER_CACHE_MAX_AGE_US,
        );
        let (repair_rate, span_params) = if !taper_recompute {
            let (rr, span, rtt) = st.taper_cache.unwrap();
            st.taper_cache_syms += 1;
            // The A* send-rate anchor is FED per symbol regardless —
            // the cache amortizes only the derived recomputation.
            if pol.unified_span && pol.astar_anchor_on {
                st.astar_anchor.on_send(src_now_i, 1, rtt);
            }
            (rr, span)
        } else {
        // The cadenced rate (Stage 1c): evaluated only on a
        // miss, at most once per `RepairRateCache` period.
        let window_rate = cadenced_repair_rate(
            &mut st.rate_cache,
            ctx.fec_controller,
            ctx.scheduler,
            st.encoder.window_size(),
            src_send_ts_us,
        );
        let (repair_rate, span_params, taper_rtt) = {
            let sched = &*ctx.scheduler;
            // The hand-off gate's predicate replaces the Copa-cwnd spare (the max over
            // the active paths of spare_i, paper §6.8).
            let spare = if ctx.hg.on() { ctx.hg.spare_all() } else { sched.spare_capacity() }; #[cfg(feature = "test-seams")] let spare = if crate::test_seams::priced() || crate::test_seams::price_gauge() { let r_u = priced_tick(st, pol, &*ctx, window_rate, src_send_ts_us); if crate::test_seams::priced() { r_u } else { spare } } else { spare };
            let path_estimator = super::worst_eps_estimator(&sched);
            match path_estimator {
                Some(est) => {
                    // `compute_repair_rate_capped`'s spare-capacity clamp,
                    // applied per symbol to the cadenced rate.
                    let flat_rate = window_rate.min(spare.max(0.0));
                    let taper = crate::control::TaperFunction::from_estimator(est, flat_rate);
                    let rr = if pol.taper_r_budget {
                        // Budget law (see `TaperBudget`): emission tracks
                        // r × source per coding window — the computed r* is
                        // consumed at the wire.
                        st.taper_budget.accrue(
                            flat_rate,
                            st.taper_offset,
                            &taper,
                            st.encoder.window_size(),
                            spare,
                        )
                    } else {
                        // `RWM_TAPER_R=0`: taper density at the current
                        // offset; Σ over an ack cycle = r once.
                        let density = taper.density(st.taper_offset as f64);
                        // Cap by spare capacity (never exceed link headroom)
                        density.min(spare.max(0.0))
                    };
                    // Span parameters (A*, Δ) from the same measured anchors
                    // (paper §5.3).
                    let span = if pol.unified_span {
                        let rate_sym = if pol.astar_anchor_on {
                            // This block runs once per source symbol send —
                            // feed the windowed-max send-rate anchor here and
                            // read it back (sym/s directly). None before the
                            // first measured bucket ⇒ A* clamps to 1, the
                            // cold start, ~SRTT/2 long.
                            let now_i = src_now_i;
                            st.astar_anchor.on_send(now_i, 1, est.rtt());
                            st.astar_anchor.rate(now_i, est.rtt()).unwrap_or(0.0)
                        } else {
                            (est.throughput() / pol.symbol_size.max(1) as f64).max(0.0)
                        };
                        let rtprop = est.rtt().as_secs_f64();
                        // The δ dial's named points, once (see
                        // `net::delta_budget_b`): the three-term store law
                        // reads the same map.
                        let b = super::delta_budget_b(pol.protocol_hint);
                        let d = (b * rtprop).min(2.0 * rtprop);
                        let a_star = ((rate_sym * d).ceil() as u64)
                            .clamp(1, st.encoder.window_size() as u64);
                        let delta = ((rate_sym * (est.jitter_us() / 1e6)).ceil()
                            as u64)
                            .clamp(1, 64);
                        // δ-honest shed law: refresh the derived
                        // deadline D(δ) and the 1−ρ budget at the
                        // live operating point (ε̂, r*, A*, σ²) —
                        // same anchors, no new constants.
                        if pol.shed_on {
                            st.shed_deadline_us_live = shed_deadline_us(
                                b,
                                est.rtt().as_micros() as u64,
                            );
                            st.shed_budget_frac =
                                crate::control::fec_rate::residual_loss_after_fec(
                                    est.loss_rate(),
                                    flat_rate,
                                    a_star as f64,
                                    crate::control::fec_rate::burst_variance_factor(est),
                                );
                            #[cfg(feature = "test-seams")]
                            {
                                st.shed_budget_frac =
                                    crate::test_seams::budget_frac(st.shed_budget_frac);
                            }
                        }
                        #[cfg(feature = "test-seams")] { st.priced.a_star = a_star as f64; } Some((a_star, delta))
                    } else {
                        None
                    };
                    (rr, span, est.rtt())
                }
                None => (0.0, None, Duration::from_millis(50)),
            }
        };
        st.taper_cache = Some((repair_rate, span_params, taper_rtt));
        st.taper_cache_syms = 1;
        st.taper_cache_at_us = src_send_ts_us;
        (repair_rate, span_params)
        };
        // Span-law sender trace (RWM_DIAG only).
        if pol.diag_on && pol.unified_span {
            let dnow = now_us();
            if dnow.saturating_sub(st.span_diag_last_us) > 500_000 {
                st.span_diag_last_us = dnow;
                let (ws, we) = st.encoder.window_span();
                let ack = ctx.window_ack_seq.load(Ordering::Relaxed);
                let transit = ctx.transport
                    .l0_transit_stats()
                    .map(|(e, g, td, ok, er, q)| {
                        format!(
                            " | shim enq={e} ge={g} tail={td} ok={ok} err={er} q={q}"
                        )
                    })
                    .unwrap_or_default();
                let dg = ctx.transport
                    .datagram_frame_stats(source_path)
                    .map(|(rx, tx)| format!(" dg_rx={rx} dg_tx={tx}"))
                    .unwrap_or_default();
                // The A* anchor gauge (windowed-max send rate + gap-discard
                // counters) when active.
                let ah = if pol.astar_anchor_on {
                    let (g, d) = st.astar_anchor.stats();
                    format!(
                        " ar={:.0} agap={}/{}",
                        st.astar_anchor
                            .rate(crate::clock::now(), Duration::from_millis(50))
                            .unwrap_or(0.0),
                        g,
                        d
                    )
                } else {
                    String::new()
                };
                // δ-honest shed gauge: cumulative shed / budget-refused
                // counts, the live 1−ρ fraction and deadline — the law's
                // liveness at the sender.
                let shg = if pol.shed_on {
                    format!(
                        " shed={}/{} bud={:.4} D={}ms",
                        st.shed_total,
                        st.shed_denied,
                        st.shed_budget_frac,
                        st.shed_deadline_us_live / 1000,
                    )
                } else {
                    String::new()
                }; let shg = format!("{shg}{}", crate::control::tsend::span_token(worst_eps_path(ctx.scheduler).map(|(_, e)| e)));
                let (rsat, rlaw, pfec) = diag_r_sat(ctx.fec_controller, ctx.scheduler, st.encoder.window_size());
                crate::readout!(
                    "[SPAN] t={:.1}s ack={} win=[{},{}] wsize={} a_star={:?} delta={:?} owed={:.2} rr={:.3} debt={:.2} retx_buf={}{}{}{}{} rsat={:.4} rlaw={} pfec={:.4}",
                    dnow.saturating_sub(pol.span_diag_start_us) as f64 / 1e6,
                    ack,
                    ws,
                    we,
                    st.encoder.window_size(),
                    span_params.map(|(a, _)| a),
                    span_params.map(|(_, d)| d),
                    st.taper_budget.owed(),
                    repair_rate,
                    st.repair_debt,
                    st.retransmit_buffer.len(),
                    shg,
                    ah,
                    transit,
                    dg,
                    rsat,
                    rlaw,
                    pfec,
                );
            }
        }
        // The predicate holds for the whole turn and outside the taper cache: a
        // rate cached in an open turn must not leak repair into a closed one.
        let repair_rate = if ctx.hg.on() {
            super::hoff_gate::r_eff(repair_rate, brake_spare(&*ctx.hg, st))
        } else {
            repair_rate
        };
        // `repair_rate_floor` (`RWM_MIN_R`): floor the per-symbol
        // repair rate. Applied after the spare cap on purpose — the arm
        // forces the bandwidth spend.
        let repair_rate = repair_rate.max(pol.repair_rate_floor); #[cfg(feature = "test-seams")] let repair_rate = crate::test_seams::r_cap(repair_rate); // one line: no panic Location below moves (release identity)
        // Generation coding: a small proactive overhead per generation so a
        // generation carries K_G(1+r) coded symbols and decodes without
        // waiting on a recovery round for the expected loss. Beyond this, the
        // frontier retention keeps coding any still-short generation until it
        // decodes. RWM_GEN_R overrides.
        let repair_rate = if pol.generation {
            repair_rate.max(pol.gen_repair_floor)
        } else {
            repair_rate
        };
        #[cfg(feature = "test-seams")] crate::test_seams::debt_pre(st.repair_debt, pol.diag_on, pol.span_diag_start_us); st.repair_debt += repair_rate; #[cfg(feature = "test-seams")] crate::test_seams::debt_add(repair_rate);
        st.taper_offset += 1;

        while st.repair_debt >= 1.0
            && !debt_stop(st.encoder.window_size() == 0)
            && !debt_stop(ctx.hg.on() && brake_spare(&*ctx.hg, st) <= 0.0)
        {
            st.repair_debt -= 1.0; #[cfg(feature = "test-seams")] crate::test_seams::debt_fired();
            ctx.stats.fec.proactive_slots.fetch_add(1, Ordering::Relaxed);

            // Every proactive slot carries a coded symbol (ADR-0079): the
            // trailing span when the window allows it, otherwise the leading
            // window. A named hole is recovered reactively (NACK, the
            // receiver's refresh, the tail sweep) or by decoding; no slot
            // copies a source symbol.
            let correction_kind = crate::monitor::stats::CorrectionKind::Coded;
            let correction_sym = if let Some((a_star, delta)) = span_params {
                // Trailing solvable-span placement (paper §5.3): code
                // over [max(ws, end−A*), end) with end = newest+1−Δ —
                // every member has already landed when the repair does
                // (FIFO + jitter guard), so the receiver's incremental GE
                // solves a covered hole at arrival instead of entangling
                // it with in-flight symbols. Falls back to the
                // leading-window repair when the window is too young to
                // trail.
                let (ws, we) = st.encoder.window_span();
                let end = (we + 1).saturating_sub(delta);
                let start = end.saturating_sub(a_star).max(ws);
                if end > start {
                    st.encoder
                        .generate_repair_range(
                            start,
                            (end - start).min(u16::MAX as u64) as u16,
                        )
                        .unwrap_or_else(|| st.encoder.generate_repair())
                } else {
                    st.encoder.generate_repair()
                }
            } else {
                // Repair: a new FEC symbol over the leading window.
                st.encoder.generate_repair()
            };

            // Reliable multipath places the correction by the law with the
            // ρ_fate penalty against the paths that carried the window
            // symbols it covers (the continuous form of
            // best_repair_path_avoiding). Single path ⇒ that path.
            // Non-reliable keeps the best-goodput pick.
            let correction_path = {
                let sched = &*ctx.scheduler;
                if pol.reliable {
                    window_source_paths_into(
                        &*st.encoder,
                        &st.source_path_map,
                        &mut st.covered_scratch,
                    );
                    if ctx.hg.on() {
                        // Repair placement reads the per-path predicate.
                        let hg = &*ctx.hg;
                        sched
                            .place_symbol_among(true, &st.covered_scratch, &|id| hg.spare_of(id) > 0.0)
                            .unwrap_or(source_path)
                    } else {
                        sched.place_symbol(true, &st.covered_scratch).unwrap_or(source_path)
                    }
                } else if ctx.hg.on() {
                    let hg = &*ctx.hg;
                    sched.best_repair_path_among(&|id| hg.spare_of(id) > 0.0).unwrap_or(source_path)
                } else {
                    select_repair_path(&sched, source_path)
                }
            };
            let seqs = ctx.batch_counter.next_charged(&mut *ctx.scheduler, correction_path);
            let sent = match ctx.transport.send_symbol(
                &mut st.tx,
                correction_path,
                &correction_sym,
                now_us(),
                seqs,
                0,
                &mut st.wire_arena,
            ) {
                Ok(()) => true,
                Err(e) => {
                    warn!(correction_path, ?e, "failed to send correction symbol");
                    false
                }
            };
            if let Some(ps) = ctx.stats.path_ref(correction_path) {
                ps.symbols_sent.fetch_add(1, Ordering::Relaxed);
            }
            ctx.stats.fec.record_correction(correction_kind, sent);
        }
    }

}

/// The live r_sat (`[SPAN] rsat=`), rate-law term gauge (`rlaw=`) and the
/// law's P_fec at its own rate (`pfec=`) of the worst-ε path, read from the
/// snapshot the rate mix evaluates. 1.0 / "-" / 0.0 when there is no path.
fn diag_r_sat(
    fec_controller: &FecRateController,
    scheduler: &crate::scheduler::Scheduler,
    window: usize,
) -> (f64, String, f64) {
    match worst_eps_path(scheduler) {
        Some((_, est)) => {
            let snap = fec_controller.rate_snapshot(est, window);
            (snap.r_sat(), snap.rlaw(), snap.p_fec())
        }
        None => (1.0, "-".to_string(), 0.0),
    }
}

/// The worst-ε channel path and its estimator — the path every window-path
/// rate reader provisions for ([`super::worst_eps_channel_path`]: max
/// `loss_rate()` over [`super::channel_paths`], ties to the last maximum).
pub(crate) fn worst_eps_path(
    sched: &crate::scheduler::Scheduler,
) -> Option<(u32, &crate::control::LossEstimator)> {
    super::worst_eps_channel_path(sched).map(|(id, p)| (id, &p.estimator))
}

/// The window sender's repair rate on the Stage-1c cadence (see
/// [`RepairRateCache`]): source emission, `serve_gaps` and the
/// cumulative-ack advance all read it here. On a hit (the entry is younger
/// than its period — age is the only key) no evaluation runs; W and the worst-ε path are inputs sampled at the
/// evaluation instant (see [`RepairRateCache`]). On a miss the inputs are
/// snapshotted from the controller and scheduler and the ~0.1 ms rate mix is
/// evaluated from that snapshot. 0.0 only when the channel has no path at all.
pub(crate) fn cadenced_repair_rate(
    cache: &mut RepairRateCache,
    fec_controller: &FecRateController,
    scheduler: &crate::scheduler::Scheduler,
    window: usize,
    now_us: u64,
) -> f64 {
    if let Some(rate) = cache.hit(now_us) {
        return rate;
    }
    let (path, period, snap) = {
        let ctrl = &*fec_controller;
        let sched = &*scheduler;
        let Some((path, est)) = worst_eps_path(&sched) else {
            return 0.0;
        };
        (path, RepairRateCache::period_us(est.rtt()), ctrl.rate_snapshot(est, window))
    };
    let t0 = crate::clock::now();
    let rate = snap.rate();
    cache.add_eval_ns(t0.clock_elapsed().as_nanos() as u64);
    cache.store(now_us, window, path, period, rate); #[cfg(feature = "test-seams")] { cache.snap = Some(snap); }
    rate
}

// Appended last so no existing line moves (release panic locations, sim-engine).
use crate::clock::ClockElapsed as _;

/// The account line at sender exit, on every way the sender can end (clean
/// shutdown, task abort): independent of `RWM_DIAG`, so a test can assert it.
/// Printed even when nothing was sent (generation coding keeps no buffer).
#[cfg(any(debug_assertions, feature = "test-seams"))]
impl Drop for SenderState {
    fn drop(&mut self) {
        let (ws, _) = self.encoder.window_span();
        self.acct.note_window(ws, self.shed_budget_frac);
        crate::readout!("{}", self.acct.line(&self.retransmit_buffer, ws, true));
    }
}

/// The brake's `spare` at the post-cache seam and the proactive-slot guard:
/// `spare_all()`, or under `RWM_TEST_PRICED` the held priced rate r_U (so
/// `r_eff` is `min(r_law, r_U)` and the guard does not skip on the latch).
#[inline(always)]
#[allow(unused_variables)]
fn brake_spare(hg: &super::hoff_gate::HandoffGate, st: &SenderState) -> f64 {
    #[cfg(feature = "test-seams")]
    if crate::test_seams::priced() {
        return st.priced.r_u;
    }
    hg.spare_all()
}

/// Research seam: the priced rate at the cadenced rate seam (see `net::priced`).
#[cfg(feature = "test-seams")]
fn priced_tick(st: &mut SenderState, pol: &SenderPolicy, ctx: &SenderCtx<'_>, r_law: f64, now_us: u64) -> f64 {
    let totals = (
        ctx.stats.fec.total_source_symbols.load(Ordering::Relaxed),
        ctx.stats.fec.total_repair_symbols.load(Ordering::Relaxed),
        ctx.stats.fec.total_copy_symbols.load(Ordering::Relaxed),
    );
    let delta = super::store_cap::delta_price(pol.protocol_hint);
    let cc = super::priced::cc_rate(&*ctx.scheduler);
    st.priced.tick(
        st.rate_cache.evaluations,
        st.rate_cache.snap.as_ref(),
        r_law,
        now_us,
        totals,
        cc.0,
        cc.1,
        delta,
        pol.symbol_size,
        pol.diag_on.then_some(pol.span_diag_start_us),
        crate::test_seams::priced(),
    )
}

/// A stop condition of the proactive-slot loop (`[DEBT] blocked=` counts the stops with debt >= 1).
#[inline(always)]
fn debt_stop(stop: bool) -> bool {
    #[cfg(feature = "test-seams")]
    if stop {
        crate::test_seams::debt_blocked();
    }
    stop
}

/// `debt - reduction`, floored at 0 (the ACK and NACK reductions of `repair_debt`;
/// `[DEBT] ack_red=/nack_red=/clamp=` count what the floor leaves of it).
/// `RWM_TEST_NO_ACK_DEBT=1` skips both.
#[inline(always)]
pub(crate) fn debt_reduce(debt: f64, reduction: f64, ack: bool) -> f64 {
    #[cfg(feature = "test-seams")]
    return crate::test_seams::debt_reduce(debt, reduction, ack);
    #[cfg(not(feature = "test-seams"))]
    {
        let _ = ack;
        (debt - reduction).max(0.0)
    }
}
