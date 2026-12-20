//! Threading Q1 — the per-path I/O owner.
//!
//! **The owner rule (plan v2 rule 5).** One tokio task per path is the only
//! code that calls quinn for that path: it binds the path's `Endpoint`,
//! connects or accepts, runs the handshake, sends every datagram, reads every
//! datagram and uni stream, writes the reliable control streams, and answers
//! every MTU / RTT / stats question by *publishing* the answers into a
//! [`PathView`] the rest of the engine reads (rule 2: cross-direction reads
//! use published state). No `quinn::Connection` exists outside this module:
//! the connection is born inside the owner task and dies there.
//!
//! **Placement.** The owner is a task on the main runtime: the endpoint is
//! bound, the connection set up and quinn's drivers spawned there (quinn
//! 0.11.9 spawns its EndpointDriver and ConnectionDriver with a bare
//! `tokio::spawn`, and the socket registers with the ambient reactor). The
//! Q1 battery measured a dedicated-runtime placement (`RWM_IO_RT=own`)
//! against it; `own` failed at c1d (status §13) and was deleted.
//!
//! **Batched hops (rule 3).** Producers (the sender, the receiver, the control
//! fast path) stage serialized datagrams per path in a [`TxBatch`] they own and
//! hand each path's batch to its owner once per loop iteration — one
//! [`IoCmd::Send`] per Law-0 burst — over ONE bounded channel per path
//! ([`IO_CHANNEL_DEPTH`]); the server receiver's finished WindowAcks ride the
//! same channel in the control lane ([`Lane::Ctrl`]). The owner drains its
//! channel with `recv_many` (one coop-budget unit per call, never per
//! message) and forwards inbound datagrams to the receiver as ONE `Vec` per
//! owner poll. Wake coalescing comes from the channels themselves (rule 4): a
//! busy owner is not parked on its receiver, so a producer's send wakes
//! nothing.
//!
//! **One task per loop (rule 1).** The owner is one loop around one
//! `select!`; the uni-stream read, the control-stream write and, while a
//! generation swap is pending, the rejoin attempt and the server's accept are
//! each ONE pending future slot in it (cold), not a sub-executor; the server's
//! rejoin candidates are a short bounded list polled in a fixed order
//! (`REJOIN_CANDIDATES_MAX`). The side slots share one arm (`side_poll`).
//!
//! **The P2a lesson** (status §12 addendum): never multiplex loops into one
//! task, never charge the coop budget per message.

use std::collections::VecDeque;
use std::future::Future;
use std::net::SocketAddr;
use std::pin::Pin;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::Relaxed};
use std::sync::{Arc, OnceLock, Weak};
use std::task::Poll;
use std::time::{Duration, Instant};

use bytes::Bytes;
use quinn::{ClientConfig, Endpoint, ServerConfig};
use tokio::sync::{mpsc, oneshot};
use tracing::{debug, error, info, warn};

use super::l0_netem::L0Netem;
use super::protocol::{Handshake, WireMessage, PROTOCOL_VERSION};
use super::rcvbuf::{self, RcvbufGrant};
use super::session::{self, exporter_context, Dir, Session, EXPORTER_LABEL};
use crate::scheduler::PathId;

/// Test seam (default 0 = off, no effect): the number of client-side
/// `WindowStart` control datagrams the owner silently drops before
/// `send_datagram`. Reproduces "the one-shot announce was lost" (status,
/// Engine defect F2) in an in-process loopback. Set only by tests
/// (`test-seams`; absent from the release binary).
#[cfg(feature = "test-seams")]
pub static TEST_DROP_WINDOW_START: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);

// ───────────────────────────────────────────────────────────────────────────
// Constants (docs/fec-arq-model.md §11.2 provenance)

/// Depth of each path's owner channel, in batches.
///
/// Provenance: a resource bound stated outside any law. One batch is at most
/// one producer loop iteration's output (the sender's Law-0 burst, ≤
/// `RWM_EMIT_BURST` = 64 symbols ≈ 80 KB, plus that iteration's repairs; the
/// receiver's acks for one `recv_many` drain). A path has four producers
/// (sender, receiver, control fast path, report); 2 × 4 = 8 gives each of
/// them double buffering (one batch being consumed while the next is filled).
/// 8 × 80 KB ≈ 0.6 MB, ≤ 15 % of quinn's 4 MiB datagram send buffer
/// (`transport/quic.rs`), so queueing stays where the `RWM_DIAG` send-queue
/// audit can see it. A full channel back-pressures the producer
/// (`send().await`); it never drops.
pub const IO_CHANNEL_DEPTH: usize = 8;

/// The runtime the owners run on (`[IOWN] rt=`): the owner is a task on the main runtime.
pub const OWNER_RT: &str = "main";

/// Minimum age of the owner's full [`PathView`] snapshot (`stats()` +
/// `max_datagram_size()`) before an owner poll that did I/O refreshes it.
/// It is NOT a timer: the refresh rides on activity, so an idle owner never
/// wakes for it.
///
/// Provenance: tokio's timer resolution — every deadline is rounded up to
/// the next millisecond (tokio 1.50 `time/source.rs`), so no timer-clocked
/// reader can observe a snapshot fresher than 1 ms; every reader of the full
/// snapshot is clocked at ≥ 250 ms (`[DIAG]`, `[CTLD]`, `[WEDGE]`, the 2 s
/// report).
pub const VIEW_REFRESH: Duration = Duration::from_millis(1);

/// The most inbound datagrams one owner poll forwards as one batch.
///
/// Provenance: quinn-udp 0.5.14's `BATCH_SIZE = 32` (`unix.rs`: the most
/// datagrams one `recvmmsg` returns, i.e. the most the EndpointDriver
/// delivers per receive call). With it the inbound channel's batch depth is
/// `MSG_CHANNEL_DEPTH / INBOUND_BATCH_MAX`, so its worst case in datagrams
/// is ADR-0011's 4096, unchanged from the per-datagram channel. Binds are
/// counted (`rx_capped` on `[IOWN]`).
pub const INBOUND_BATCH_MAX: usize = 32;

/// Hard deadline on one reliable control-stream write (`open_uni` +
/// `write_all` + `finish`). Provenance: the report task's existing 500 ms
/// deadline on control sends (`net/tasks/report.rs`), now applied at the
/// operation inside the owner so a credit-starved stream cannot hold the
/// owner's single stream slot forever.
pub const CONTROL_SEND_TIMEOUT: Duration = Duration::from_millis(500);

/// The most emptied inbound `Vec`s a path keeps for reuse. The channel holds
/// at most `MSG_CHANNEL_DEPTH / INBOUND_BATCH_MAX` batches in flight, so a few
/// dozen cover the steady state; the rest are freed rather than hoarded.
pub const INBOUND_POOL_MAX: usize = 64;

/// Inbound channel item: one owner poll's datagrams, already decoded.
pub type InboundBatch = Vec<(PathId, WireMessage)>;

// ───────────────────────────────────────────────────────────────────────────
// Thread tokens (the routing probe)

/// A small, stable, nonzero id for the calling OS thread.
pub fn thread_token() -> u64 {
    static NEXT: AtomicU64 = AtomicU64::new(1);
    thread_local! {
        static T: u64 = NEXT.fetch_add(1, Relaxed);
    }
    T.with(|t| *t)
}

// ───────────────────────────────────────────────────────────────────────────
// The published view

/// The datagram send-queue audit (`RWM_DIAG`), one per path.
///
/// **The gap this closes.** `quinn::Connection::send_datagram` calls
/// `Datagrams::send(data, drop = true)` (quinn-proto 0.11.14,
/// `connection/datagrams.rs`:38–48), which silently evicts the oldest
/// queued datagrams when the 4 MB send buffer overflows — about 3 300
/// 1 200 B symbols — logging a `trace!` nobody enables and returning `Ok`.
/// The engine's `src=`/`cod=` gauges count handoffs, not transmissions, so
/// an evicted symbol is indistinguishable from a delivered one.
///
/// **It cannot be counted exactly from quinn's public API.** What is exposed
/// is `Connection::datagram_send_buffer_space()` =
/// `datagram_send_buffer_size.saturating_sub(outgoing_total)`, read by the
/// owner immediately before each send:
///
/// * quinn's eviction loop runs iff `outgoing_total > buffer_size` on entry;
/// * `space == 0` iff `outgoing_total >= buffer_size` on entry.
///
/// So `full` is an upper bound on the number of evicting calls, tight to one
/// boundary case, and a lower bound on the datagrams evicted. The
/// corroborating cross-check is `tx_frames` (quinn's own
/// `stats().frame_tx.datagram`): DATAGRAM frames are never retransmitted, so
/// in a run that ends with a drained queue `handoff − tx_frames` is the total
/// lost to eviction.
///
/// **Off-value property:** with `RWM_DIAG` unset the audit does not run and
/// every counter reads 0 (`datagram_queue_stats` returns `None`).
///
/// **Scope:** only real `send_datagram` calls are audited; the `RWM_L0_NETEM`
/// shim has its own transit ledger.
#[derive(Default)]
pub struct DatagramQueueAudit {
    /// Sends quinn accepted (returned `Ok`).
    pub handoff: AtomicU64,
    /// Sends whose `datagram_send_buffer_space()` was 0 on entry.
    pub full: AtomicU64,
    /// Sends quinn rejected (`TooLarge` / `UnsupportedByPeer` / `Disabled` /
    /// `ConnectionLost`).
    pub err: AtomicU64,
    /// `datagram_send_buffer_space()` at the most recent send, in bytes.
    pub space: AtomicU64,
}

/// The `[HOFF]` gauge's raw inputs and the hand-off gate's law inputs on one
/// path view.
///
/// The counters the gate's law reads always count: `staged`/`staged_bytes` (counted in
/// [`TxBatch::stage`], so B_i = `staged` − quinn's `tx` − `dropped` includes this
/// turn's unflushed batch and the owner's channel), `qwin`, `handed`, `dropped`,
/// `quinn_discards`, and the owner's `work` and `timer_wait` histograms (ℓ̂_o, τ̂_o).
/// `gauge` (`RWM_DIAG` only) counts what only the `[HOFF]` line reads: the
/// kinds, quinn's flight counters (`qsent`/`qacked`/`qlost`/`qinfl`, published by
/// the [`RouteProbe`] wrapper, never `congestion_state()`, which clones the
/// controller), the ack counts, the owner's timer-wake counts and drain gap.
///
/// **Layout.** The fields are grouped by the thread that writes them (the
/// producer, quinn's driver through the probe, the owner), with a [`LinePad`]
/// (an alignment marker) between groups, so a producer's per-datagram `staged` add never shares a
/// cache line with the driver's per-packet `qsent` or the owner's `handed`.
/// The layout moves no value and no decision.
#[derive(Default)]
#[repr(C)]
pub struct HoffCounters {
    _p0: LinePad,
    /// The `[HOFF]`-only counters count (`RWM_DIAG`); read-only after construction.
    pub gauge: bool,
    _p1: LinePad,
    // ── written by the producers (`TxBatch::stage`) ──
    pub staged: AtomicU64,
    pub staged_bytes: AtomicU64,
    /// Datagrams staged by kind, counted in [`TxBatch::stage`] when `gauge`
    /// (index = [`SendKind`] as usize): the `[HOFF]` witness for what the gate
    /// admits (first sends) and what it exempts (resends, repair, control).
    pub staged_kind: [AtomicU64; 4],
    _p2: LinePad,
    // ── written by quinn's driver (the `RouteProbe`) ──
    pub qinfl: AtomicU64,
    /// Cumulative bytes sent / acked / lost as the probe sees them (`on_sent`, `on_ack`,
    /// `on_congestion_event`): the live flight F = sent - acked - lost and the ack clock.
    /// Gauges: no decision reads them.
    pub qsent: AtomicU64,
    pub qacked: AtomicU64,
    pub qlost: AtomicU64,
    pub end_acks: AtomicU64,
    pub app_limited_acks: AtomicU64,
    /// The inner controller's `window()` at the last `on_end_acks` (for
    /// `bbr_rs`, min(cwnd, w_rec)). A law input (R_i).
    pub qwin: AtomicU64,
    /// Publish-order witness `qwa` (gauge; current controller only, counted with the gauge on): ack ends whose
    /// inner `on_end_acks` moved the window, and all ack ends. The moved ones are the publishes the old order
    /// would have made one batch stale.
    pub qwa_moved: AtomicU64,
    pub qwa_ends: AtomicU64,
    _p3: LinePad,
    // ── written by the owner ──
    /// Republish-timer wakes (the `owner_timer_wakes` gauge).
    pub timer_wakes: AtomicU64,
    /// Timer wakes that published nothing (`owner_timer_idle`, reported only).
    pub timer_idle: AtomicU64,
    /// Datagrams quinn accepted (`send_datagram` `Ok`), counted whenever `on`.
    pub handed: AtomicU64,
    /// The owner's work per data-drain poll, ns (log-spaced histogram).
    pub work: WorkHist,
    /// The owner's realized wait on its republish timer, ns (hand-off gate).
    pub timer_wait: WorkHist,
    _p4: LinePad,
    // ── written by the owner rarely, read by the producer's gate every look ──
    // (apart from `handed`, which the owner bumps per datagram)
    /// Datagrams the owner discarded before quinn (send errors, shim loss,
    /// orphaned batches): netted out of B_i.
    pub dropped: AtomicU64,
    /// Datagrams quinn accepted and then discarded without a tx (drop-oldest
    /// when its send buffer is full, oversize after an MTU shrink): netted out
    /// of B_i, found by the owner when quinn's queue reads empty.
    pub quinn_discards: AtomicU64,
    _p4b: LinePad,
    /// The owner's longest interval between data drains, µs since the producer
    /// last took it (`swap(0)`); read through `crate::clock`. Written by both
    /// (gauge only), so on a line of its own.
    pub own_gap_max_us: AtomicU64,
    _p5: LinePad,
}

/// Zero-size marker: the field after it starts on a 128-byte boundary (one cache
/// line pair, adjacent-line prefetch on x86), and the struct size rounds up to it.
#[derive(Default)]
#[repr(align(128))]
struct LinePad([u8; 0]);

/// What a staged datagram is, for the `[HOFF]` witness counters (reported
/// only; nothing decides on it).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum SendKind {
    /// A first send of source data: the only kind the gate admits against B < β.
    First = 0,
    /// A source resend (NACK retransmission, requested copy).
    Resend = 1,
    /// Any other data-lane datagram (repair, coded, redundant copy): the default.
    #[default]
    Repair = 2,
    /// The control lane.
    Ctrl = 3,
}

/// Interval since the owner's previous data drain, µs (0 for the first).
pub(crate) fn own_gap_us(prev: Option<Instant>, now: Instant) -> u64 {
    prev.map_or(0, |p| now.saturating_duration_since(p).as_micros() as u64)
}

/// Log-spaced (two buckets per octave) histogram of ns durations.
pub struct WorkHist {
    b: [AtomicU64; WORK_BUCKETS],
}
pub const WORK_BUCKETS: usize = 64;

impl Default for WorkHist {
    fn default() -> Self {
        Self { b: std::array::from_fn(|_| AtomicU64::new(0)) }
    }
}

impl WorkHist {
    fn bucket(ns: u64) -> usize {
        let ns = ns.max(1);
        let e = 63 - ns.leading_zeros() as usize;
        let half = if e > 0 { ((ns >> (e - 1)) & 1) as usize } else { 0 };
        (2 * e + half).min(WORK_BUCKETS - 1)
    }
    /// Upper edge of bucket `k`, ns.
    pub fn upper_ns(k: usize) -> f64 {
        2f64.powf((k as f64 + 1.0) / 2.0)
    }
    pub fn record(&self, ns: u64) {
        self.b[Self::bucket(ns)].fetch_add(1, Relaxed);
    }
    pub fn snapshot(&self) -> [u64; WORK_BUCKETS] {
        std::array::from_fn(|k| self.b[k].load(Relaxed))
    }
}

impl HoffCounters {
    /// The law inputs always count (the hand-off gate reads them); `gauge`: the
    /// `[HOFF]`-only counters count too (`RWM_DIAG`).
    pub fn new(gauge: bool) -> Self {
        Self { gauge, ..Self::default() }
    }

    /// One staged datagram of `bytes` and kind `kind` (see [`TxBatch::stage`]).
    pub(crate) fn count_stage(&self, kind: SendKind, bytes: usize) {
        self.staged.fetch_add(1, Relaxed);
        self.staged_bytes.fetch_add(bytes as u64, Relaxed);
        if self.gauge {
            self.staged_kind[kind as usize].fetch_add(1, Relaxed);
        }
    }
}

/// The owner's own counters. Each is written by the owner task only (no
/// cache line is shared with a producer's hot path); readers sum them at
/// report time.
#[derive(Default)]
pub struct OwnerCounters {
    /// Owner loop iterations (one `select!` resolution each).
    pub polls: AtomicU64,
    /// Rejoin (ADR-0085): `Incoming`s the side arm saw after the first generation (0 on every row without a
    /// second dialler: the identity witness), swaps, swaps onto a leg the engine held live, the old
    /// generation's received-unread datagrams drained into the inbound batches / dropped for want of room.
    pub incomings: AtomicU64,
    pub swaps: AtomicU64,
    pub swap_live: AtomicU64,
    pub gen_drained: AtomicU64,
    pub gen_unread_dropped: AtomicU64,
    /// Release-visible rejoin readout (`[RJ]`): dead levels the owner took (a leg's death, as the engine told
    /// it), attempts started and abandoned (the dialling end), and the datagram bytes this end sent on rejoin
    /// connections (the sim's `rj_tx`: connection `udp_tx` plus 1 200 B per attempt started).
    pub rj_deaths: AtomicU64,
    pub rj_attempts: AtomicU64,
    /// ADR-0089: the dialling end's first-phase attempts on this leg, the first included; `[RJ]` reports the
    /// redials (`sa:`), and the leg's `[START] join` line the total.
    pub start_attempts: AtomicU64,
    /// ADR-0089: while a first-phase attempt is in flight (`start_listen`), the socket stamps the clock at every
    /// datagram it receives (`start_rx_ns`, ns since [`start_epoch`], 0 = none yet): the attempt has heard the
    /// peer, so only true silence is released. Off from the join on, so the receive path pays one relaxed load.
    pub start_listen: AtomicBool,
    pub start_rx_ns: AtomicU64,
    pub rj_abandoned: AtomicU64,
    pub rj_bytes: AtomicU64,
    /// Connections refused on this leg (a stranger's, a failed check) and the leg's end by PATH_REMOVED /
    /// SESSION_END (no death, no attempt): read by the test-seams `[LIVE]` line.
    pub rj_refused: AtomicU64,
    /// `[RJ]` `dead_tx` / `dead_rx` (release-visible, rec-liveness-oneway-gap): generations this end closed DEAD at its own
    /// death verdict (the accepting end), and its own generation's losses read as a DEAD close (the dialling end). 0 on every
    /// row without an acceptor death; the off-Bulk core's merge witness (a false acceptor death prints dead_tx > 0).
    pub rj_dead_tx: AtomicU64,
    pub rj_dead_rx: AtomicU64,
    pub rj_ended: AtomicU64,
    /// `[RJ]` `cands`: the most rejoin candidates this leg held at once (the witness that a second Incoming
    /// arrived while one was pending, and was held, not displaced); `displaced`: candidates given up at the bound
    /// `REJOIN_CANDIDATES_MAX` (its bind gauge).
    pub rj_cands_max: AtomicU64,
    pub rj_displaced: AtomicU64,
    /// `[RJ]` the rejoin handshake's initial RTT (`leg-rejoin-owner-loop.md` §3.9): the last attempt's or
    /// candidate's rtt0 (`hs_rtt0`, µs), its QUIC handshake time, start or `Incoming` to established (`hs_us`,
    /// µs; `hs_max_us` the longest), and the clamp's bind counts per attempt or candidate: srtt below the floor
    /// (`rtt0_lo`), at or above the ceiling (`rtt0_hi`), none published yet (`rtt0_cold`).
    pub rj_hs_rtt0_us: AtomicU64,
    pub rj_hs_us: AtomicU64,
    pub rj_hs_max_us: AtomicU64,
    pub rj_rtt0_lo: AtomicU64,
    pub rj_rtt0_hi: AtomicU64,
    pub rj_rtt0_cold: AtomicU64,
    /// The leg's published RTT (µs) latched at this end's death verdict, 0 = unset (`leg-rejoin-owner-loop.md`
    /// §3.9 "Both ends"): the rejoin's srtt_i. Cleared when a new generation begins.
    pub rj_srtt_latch_us: AtomicU64,
    /// `[RJ]` `hs_tx`: the bytes of long-header datagrams (Initial, Handshake: a handshake's flights, probes and
    /// pre-1-RTT closes) this leg's endpoint sent after its first generation was established
    /// (`rj_hs_tx` minus `rj_hs_tx_base`). A dead attempt sends nothing else, and quinn gives a `Connecting` no
    /// statistics, so this is the gauge of B_dead (paper §5.12). Counted at the socket (`HsTxSocket`).
    pub rj_hs_tx: AtomicU64,
    pub rj_hs_tx_base: AtomicU64,
    /// Datagrams this leg's endpoint socket received (`HsTxSocket::poll_recv`, before quinn reads them): the
    /// restore grant's arrival evidence ([`RestoreGrant`]).
    pub sock_rx: AtomicU64,
    /// `[RJ]` `rgp`: restore grants spent, each one ack-eliciting packet past a full window ([`RestoreGrant`]).
    pub restore_grants: AtomicU64,
    /// Inbound datagrams that did not deserialize (dropped).
    pub undecodable: AtomicU64,
    /// `recv_many` drains of the owner channel.
    pub drains: AtomicU64,
    /// Data-lane batches and their datagrams.
    pub tx_batches: AtomicU64,
    pub tx_dgrams: AtomicU64,
    /// Control-lane batches and their datagrams.
    pub ctrl_batches: AtomicU64,
    pub ctrl_dgrams: AtomicU64,
    /// Inbound batches forwarded to the receiver, and their datagrams.
    pub rx_batches: AtomicU64,
    pub rx_dgrams: AtomicU64,
    /// Inbound batches cut at `INBOUND_BATCH_MAX` (the cap's bind count).
    pub rx_capped: AtomicU64,
    /// Threading Q2: batches of TX-direction control datagrams (the acks)
    /// forwarded to the window sender, and their datagrams.
    pub ack_batches: AtomicU64,
    pub ack_dgrams: AtomicU64,
    /// Datagrams quinn rejected at `send_datagram`.
    pub send_err: AtomicU64,
    /// Datagrams a producer's stage refused because they exceeded the path's
    /// last published `max_datagram_size` (the synchronous `TooLarge`
    /// pre-check; written by the producer, rare). A datagram that passes the
    /// pre-check but meets a smaller MTU at quinn (the MTU dropped between
    /// publications) is quinn's `TooLarge` at the owner: counted in
    /// `send_err` (and the `RWM_DIAG` audit's `err`), never silent.
    pub too_large_staged: AtomicU64,
    /// Producer batches that found no owner (path removed between stage and
    /// flush), datagrams.
    pub orphaned: AtomicU64,
    /// Identity-checked quinn calls (the owner wrapper's check count).
    pub qcalls: AtomicU64,
    /// The lock-wait gauge (`RWM_RTOBS` only): owner sections that call
    /// quinn, their wall time and their thread CPU time (ns). Wall − CPU is
    /// the owner's wall time asleep inside quinn: the connection-mutex wait,
    /// plus any involuntary preemption inside a section.
    pub q_secs: AtomicU64,
    pub q_wall_ns: AtomicU64,
    pub q_cpu_ns: AtomicU64,
    /// Set when a section's thread CPU time could not be read (non-Linux):
    /// the asleep figure is then unavailable, printed `-`.
    pub q_cpu_unavailable: AtomicBool,
    /// Threading Q3 step 1 (`RWM_RTOBS=2` only; 0 otherwise). The owner's
    /// quinn sections split by kind — the command drain (the sends), the
    /// datagram reads, the view publish — each with its context-switch
    /// classes, so a mutex wait (a voluntary switch inside a synchronous
    /// quinn call) is told apart from preemption (`task_obs` module doc).
    pub k_send: crate::task_obs::SpanCtr,
    pub k_read: crate::task_obs::SpanCtr,
    pub k_pub: crate::task_obs::SpanCtr,
    /// The inbound back-pressure witness: forwards of a poll's batch that
    /// found the receiver's (`rx`) or the sender's (`ack`) channel full, and
    /// the wall until the batch was forwarded (reads pause meanwhile).
    pub rx_full: AtomicU64,
    pub rx_full_ns: AtomicU64,
    pub ack_full: AtomicU64,
    pub ack_full_ns: AtomicU64,
    /// The outbound back-pressure witness (written by the producers in
    /// [`TxBatch::flush`]): batches handed to this owner, those that found
    /// its channel full, and the producer's wall waiting for room.
    pub fl_sends: AtomicU64,
    pub fl_full: AtomicU64,
    pub fl_full_ns: AtomicU64,
    /// Threading R1. The inbound-`Vec` pool: polls that found a recycled
    /// `Vec` and those that had to allocate (always counted).
    pub ib_hit: AtomicU64,
    pub ib_miss: AtomicU64,
    /// The owner command channel's depth at each drain (`RWM_RTOBS=2`):
    /// the drained commands plus what was still queued behind them.
    pub cmdq: crate::task_obs::DepthHist,
}

/// What the owner publishes about its path. Read by the sender, the
/// receiver, the report task and the instruments; written by the owner only
/// (and by the routing probe on the driver's thread).
pub struct PathView {
    pub path: PathId,
    /// Process-unique id (the `[IOWN]` window join key).
    pub serial: u64,
    /// `client` / `server`.
    pub side: &'static str,
    /// quinn's RTT (µs), refreshed with every full snapshot.
    rtt_us: AtomicU64,
    /// `max_datagram_size()` + 1 (0 = not yet known / unsupported).
    max_dgram_p1: AtomicU64,
    /// A full snapshot has been published.
    snap: AtomicBool,
    frame_rx_dgram: AtomicU64,
    frame_tx_dgram: AtomicU64,
    cwnd: AtomicU64,
    cong_events: AtomicU64,
    lost_packets: AtomicU64,
    sent_packets: AtomicU64,
    /// `[QCC]` request: set by the DIAG tick (`qcc_request`), taken by the
    /// owner's next full snapshot, which then reads `congestion_state()` once.
    /// Nothing else asks quinn for the controller, so the clone (the sampler's
    /// record map) is paid once per DIAG tick, never per ack or per snapshot.
    qcc_req: AtomicBool,
    /// The last `[QCC]` read: the gauge and its host cost in ns.
    qcc: parking_lot::Mutex<Option<(super::bbr_rs::Qcc, u64)>>,
    qcc_reads: AtomicU64,
    qcc_ns_sum: AtomicU64,
    /// The `RWM_DIAG` send-queue audit.
    pub audit: DatagramQueueAudit,
    /// The `[HOFF]` gauge inputs (`RWM_DIAG`; see `net::hoff`).
    pub hoff: HoffCounters,
    /// `RWM_DIAG` receive audit: datagrams the owner read from quinn.
    pub app_read: AtomicU64,
    /// Whether the readers were started (the receive audit's off value).
    pub readers_started: AtomicBool,
    pub ctr: OwnerCounters,
    /// The routing probe: the thread the owner last ran on, and the quinn
    /// ConnectionDriver's congestion-controller `on_sent` calls observed on
    /// that thread (`drv_on`) and elsewhere (`drv_off`). Armed with
    /// `RWM_RTOBS` (or explicitly by a test); 0/0 otherwise.
    pub owner_thread: AtomicU64,
    pub drv_on: AtomicU64,
    pub drv_off: AtomicU64,
    /// Emptied batch `Vec`s, returned by the owner for the producers' reuse:
    /// datagram `Vec`s, and the data lane's tag `Vec`s (the `path_seq` of
    /// each staged data datagram), under one lock so a data batch costs no
    /// more lock round trips than before the tags.
    pool: parking_lot::Mutex<BatchPool>,
    /// The local-drop log: data datagrams that took a `path_seq` and never
    /// reached the wire (paper §11.3, the local-drop law).
    pub drops: super::drop_log::DropLog,
    /// Emptied inbound batch `Vec`s, returned by the receiver (threading R1)
    /// so the owner's next poll fills a warm `Vec` instead of growing a new
    /// one from zero capacity. Bounded: see [`INBOUND_POOL_MAX`].
    inbound_pool: parking_lot::Mutex<Vec<InboundBatch>>,
    /// The loss record of the path's current connection generation: how it
    /// was lost (`LostKind`), why (quinn's `ConnectionError`, Display), and
    /// which generation. Set by the owner the first time `read_datagram`
    /// fails on a generation; a record of a later generation replaces it.
    conn_lost: parking_lot::Mutex<Option<LostRecord>>,
    /// The connection generation the owner serves (0 until the first swap).
    gen: AtomicU64,
    /// Controllers built so far on this leg's endpoint (the route probe's serials), and the serial of the
    /// one whose connection is the current generation: only that controller's writes land (0 = any).
    ctrl_built: AtomicU64,
    current_ctrl: AtomicU64,
    /// The pre-swap tallies of the controllers built so far (see [`PreSwap`]), pruned at each swap.
    pre_swap: parking_lot::Mutex<Vec<(u64, Arc<parking_lot::Mutex<PreSwap>>)>>,
}

/// What a controller counted while its connection was not yet the current generation (its handshake and any
/// send before the swap). The swap folds it into the gauges, so `qsent - qacked - qlost` starts at what the new
/// connection really has in flight and the acks that follow never exceed what was counted as sent.
#[derive(Default)]
struct PreSwap {
    sent: u64,
    acked: u64,
    lost: u64,
}

impl PathView {
    pub fn new(path: PathId, side: &'static str) -> Arc<Self> {
        Self::with_diag(path, side, crate::gates::get().diag)
    }

    /// Test seam: the `RWM_DIAG` gauges follow `on`. Not test-gated: the source-pin tests cut this file at its
    /// first test attribute.
    #[allow(dead_code)]
    fn with_hoff(path: PathId, side: &'static str, on: bool) -> Arc<Self> {
        Self::with_diag(path, side, on)
    }

    fn with_diag(path: PathId, side: &'static str, diag: bool) -> Arc<Self> {
        static SERIAL: AtomicU64 = AtomicU64::new(1);
        let v = Arc::new(Self {
            path,
            serial: SERIAL.fetch_add(1, Relaxed),
            side,
            rtt_us: AtomicU64::new(0),
            max_dgram_p1: AtomicU64::new(0),
            snap: AtomicBool::new(false),
            frame_rx_dgram: AtomicU64::new(0),
            frame_tx_dgram: AtomicU64::new(0),
            cwnd: AtomicU64::new(0),
            cong_events: AtomicU64::new(0),
            lost_packets: AtomicU64::new(0),
            sent_packets: AtomicU64::new(0),
            qcc_req: AtomicBool::new(false),
            qcc: parking_lot::Mutex::new(None),
            qcc_reads: AtomicU64::new(0),
            qcc_ns_sum: AtomicU64::new(0),
            audit: DatagramQueueAudit::default(),
            hoff: HoffCounters::new(diag),
            app_read: AtomicU64::new(0),
            readers_started: AtomicBool::new(false),
            ctr: OwnerCounters::default(),
            owner_thread: AtomicU64::new(0),
            drv_on: AtomicU64::new(0),
            drv_off: AtomicU64::new(0),
            pool: parking_lot::Mutex::new(BatchPool::default()),
            drops: super::drop_log::DropLog::default(),
            inbound_pool: parking_lot::Mutex::new(Vec::new()),
            conn_lost: parking_lot::Mutex::new(None),
            gen: AtomicU64::new(0),
            ctrl_built: AtomicU64::new(0),
            current_ctrl: AtomicU64::new(0),
            pre_swap: parking_lot::Mutex::new(Vec::new()),
        });
        registry().lock().push(Arc::downgrade(&v));
        v
    }

    /// The connection generation this leg's owner serves.
    pub fn generation(&self) -> u64 {
        self.gen.load(Relaxed)
    }

    /// The republish timer's wakes so far (`[LIVE]` `g_wakes`).
    #[cfg(feature = "test-seams")]
    pub fn gate_wakes(&self) -> u64 {
        self.hoff.timer_wakes.load(Relaxed)
    }

    /// The hand-off gate's balance inputs (`[LIVE]`, T14): (handed, transmitted, discarded), all cumulative
    /// across generations. `handed - transmitted - discarded` is what quinn still holds.
    #[cfg(feature = "test-seams")]
    pub fn gate_counts(&self) -> (u64, u64, u64) {
        (self.hoff.handed.load(Relaxed), self.frame_tx_dgram.load(Relaxed), self.hoff.quinn_discards.load(Relaxed))
    }

    /// Owner only: a new generation is current; its predecessor's loss record no longer describes the leg.
    fn begin_generation(&self, gen: u64, ctrl_serial: u64) {
        self.gen.store(gen, Relaxed);
        self.ctr.rj_srtt_latch_us.store(0, Relaxed);
        *self.conn_lost.lock() = None;
        // The window and flight gauges describe the old connection (the new one's first ack end rewrites them),
        // and what it never saw acked or lost is lost with it: the live flight sent - acked - lost restarts at 0.
        let h = &self.hoff;
        h.qwin.store(0, Relaxed);
        h.qinfl.store(0, Relaxed);
        let open = h.qsent.load(Relaxed).saturating_sub(h.qacked.load(Relaxed)).saturating_sub(h.qlost.load(Relaxed));
        h.qlost.fetch_add(open, Relaxed);
        // The new connection's own pre-swap traffic joins the gauges. Taking it and moving `current_ctrl` happen
        // under the tally's lock, which a non-current controller's calls also hold: none is counted twice or lost.
        let tally = {
            let mut t = self.pre_swap.lock();
            let mine = t.iter().find(|(s, _)| *s == ctrl_serial).map(|(_, p)| p.clone());
            t.retain(|(s, _)| *s > ctrl_serial);
            mine
        };
        let pre = tally.as_ref().map(|p| p.lock());
        self.current_ctrl.store(ctrl_serial, Relaxed);
        if let Some(p) = pre {
            h.qsent.fetch_add(p.sent, Relaxed);
            h.qacked.fetch_add(p.acked, Relaxed);
            h.qlost.fetch_add(p.lost, Relaxed);
        }
    }

    /// How the path's current connection generation was lost, `None` while it lives.
    pub fn conn_lost(&self) -> Option<LostRecord> {
        self.conn_lost.lock().clone()
    }

    /// Owner only: record the terminal error of generation `gen` and wake
    /// `QuicTransport::session_end`. The first error of a generation
    /// stands; a later generation's replaces the record.
    fn set_conn_lost(&self, gen: u64, e: &quinn::ConnectionError, lost: &tokio::sync::Notify) {
        {
            let mut rec = self.conn_lost.lock();
            if rec.as_ref().is_none_or(|r| r.gen < gen) {
                *rec = Some(LostRecord { gen, kind: LostKind::classify(e), reason: e.to_string() });
            }
        }
        lost.notify_waiters();
    }

    /// quinn's RTT for this path, `None` before the first publish.
    pub fn rtt(&self) -> Option<Duration> {
        self.snap
            .load(Relaxed)
            .then(|| Duration::from_micros(self.rtt_us.load(Relaxed)))
    }

    /// Owner only, at the death verdict: latches the published RTT as the rejoin's srtt_i (none published: no latch).
    fn latch_srtt(&self) {
        if let Some(r) = self.rtt() {
            self.ctr.rj_srtt_latch_us.store((r.as_micros() as u64).max(1), Relaxed);
        }
    }

    /// The rejoin's srtt_i: the RTT latched at the death verdict, else the published one (no death since the
    /// current generation began), else `None`.
    fn rejoin_srtt(&self) -> Option<Duration> {
        match self.ctr.rj_srtt_latch_us.load(Relaxed) {
            0 => self.rtt(),
            us => Some(Duration::from_micros(us)),
        }
    }

    /// `max_datagram_size()` at the last full snapshot.
    pub fn max_datagram_size(&self) -> Option<usize> {
        match self.max_dgram_p1.load(Relaxed) {
            0 => None,
            v => Some((v - 1) as usize),
        }
    }

    /// `(frame_rx.datagram, frame_tx.datagram)` at the last full snapshot.
    pub fn frame_stats(&self) -> Option<(u64, u64)> {
        self.snap
            .load(Relaxed)
            .then(|| (self.frame_rx_dgram.load(Relaxed), self.frame_tx_dgram.load(Relaxed)))
    }

    /// `(cwnd, congestion_events, lost_packets, sent_packets)` at the last
    /// full snapshot.
    pub fn path_stats(&self) -> Option<(u64, u64, u64, u64)> {
        self.snap.load(Relaxed).then(|| {
            (
                self.cwnd.load(Relaxed),
                self.cong_events.load(Relaxed),
                self.lost_packets.load(Relaxed),
                self.sent_packets.load(Relaxed),
            )
        })
    }

    /// The DIAG tick's `[QCC]` read: asks the owner for a fresh controller
    /// read at its next full snapshot and returns the last one,
    /// `(gauge, last read ns, reads, mean ns)`. `None` until the first read,
    /// and for a connection that does not run `bbr_rs`.
    pub(crate) fn qcc_request(&self) -> Option<(super::bbr_rs::Qcc, u64, u64, u64)> {
        self.qcc_req.store(true, Relaxed);
        let (q, ns) = (*self.qcc.lock())?;
        let n = self.qcc_reads.load(Relaxed);
        Some((q, ns, n, self.qcc_ns_sum.load(Relaxed) / n.max(1)))
    }

    /// A batch `Vec` for a producer: a recycled one when available.
    pub fn take_vec(&self) -> Vec<Bytes> {
        self.pool.lock().vecs.pop().unwrap_or_default()
    }

    /// A data-lane batch `Vec` and its tag `Vec`, in one lock.
    fn take_data(&self) -> (Vec<Bytes>, Vec<u64>) {
        let mut p = self.pool.lock();
        (p.vecs.pop().unwrap_or_default(), p.tags.pop().unwrap_or_default())
    }

    /// An inbound batch `Vec` for the owner's next poll: a recycled one when
    /// the receiver has returned one, else a fresh one sized for a full poll
    /// ([`INBOUND_BATCH_MAX`]).
    pub fn take_inbound(&self) -> InboundBatch {
        match self.inbound_pool.lock().pop() {
            Some(v) => {
                self.ctr.ib_hit.fetch_add(1, Relaxed);
                v
            }
            None => {
                self.ctr.ib_miss.fetch_add(1, Relaxed);
                Vec::with_capacity(INBOUND_BATCH_MAX)
            }
        }
    }

    /// Return a batch the receiver has drained (cleared here regardless).
    /// Dropped instead of pooled when the pool is full.
    pub fn recycle_inbound(&self, mut v: InboundBatch) {
        v.clear();
        if v.capacity() == 0 {
            return;
        }
        let mut p = self.inbound_pool.lock();
        if p.len() < INBOUND_POOL_MAX {
            p.push(v);
        }
    }

    /// Return a drained batch `Vec` and (data lane) its tag `Vec`, in one
    /// lock.
    fn recycle(&self, mut v: Vec<Bytes>, mut tags: Vec<u64>) {
        v.clear();
        tags.clear();
        if v.capacity() > 0 || tags.capacity() > 0 {
            let mut p = self.pool.lock();
            if v.capacity() > 0 {
                p.vecs.push(v);
            }
            if tags.capacity() > 0 {
                p.tags.push(tags);
            }
        }
    }

    /// Log every data tag of a batch that will never reach the wire.
    fn drop_tags(&self, tags: &[u64]) {
        for &t in tags {
            self.drops.drop(t, super::drop_log::DropKind::Staged);
        }
    }
}

/// [`PathView`]'s pool of emptied batch `Vec`s.
#[derive(Default)]
struct BatchPool {
    vecs: Vec<Vec<Bytes>>,
    tags: Vec<Vec<u64>>,
}

fn registry() -> &'static parking_lot::Mutex<Vec<Weak<PathView>>> {
    static R: OnceLock<parking_lot::Mutex<Vec<Weak<PathView>>>> = OnceLock::new();
    R.get_or_init(|| parking_lot::Mutex::new(Vec::new()))
}

/// Every live path view in the process (the `[IOWN]` readout).
pub fn live_views() -> Vec<Arc<PathView>> {
    let mut r = registry().lock();
    r.retain(|w| w.strong_count() > 0);
    r.iter().filter_map(|w| w.upgrade()).collect()
}

// ───────────────────────────────────────────────────────────────────────────
// The routing probe (a delegating congestion controller)

/// Wraps any controller factory: every controller it builds forwards each
/// call to the real controller and, on `on_sent` (called by quinn-proto's
/// `poll_transmit`, i.e. inside the ConnectionDriver's poll), records whether
/// it ran on the owner's thread. Behaviour is the inner controller's,
/// unchanged.
pub(crate) struct RouteProbeFactory {
    pub inner: Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>,
    pub view: Arc<PathView>,
    /// Count the driver-thread witness (`drv_on`/`drv_off`): `RWM_RTOBS`,
    /// `RWM_DIAG` or a test. False when the probe is installed for the gate's
    /// window read alone.
    pub route_obs: bool,
}

impl quinn::congestion::ControllerFactory for RouteProbeFactory {
    fn build(
        self: Arc<Self>,
        now: Instant,
        current_mtu: u16,
    ) -> Box<dyn quinn::congestion::Controller> {
        // The serial of this controller: the owner reads it right after `connect` / `accept` (both build
        // the controller synchronously) and makes it current at the swap, so a pending or refused
        // connection never writes over the live generation's gauges.
        let serial = self.view.ctrl_built.fetch_add(1, Relaxed) + 1;
        let pre = Arc::new(parking_lot::Mutex::new(PreSwap::default()));
        self.view.pre_swap.lock().push((serial, pre.clone()));
        let rx0 = self.view.ctr.sock_rx.load(Relaxed);
        Box::new(RouteProbe {
            inner: self.inner.clone().build(now, current_mtu),
            view: self.view.clone(),
            serial,
            pre,
            route_obs: self.route_obs,
            rg: RestoreGrant { rx0, mtu: current_mtu as u64, ..RestoreGrant::default() },
        })
    }
}

struct RouteProbe {
    inner: Box<dyn quinn::congestion::Controller>,
    view: Arc<PathView>,
    serial: u64,
    /// The driver-thread witness counts (`drv_on` / `drv_off`) only when set (the instruments).
    route_obs: bool,
    /// Shared with the view and every clone of this controller.
    pre: Arc<parking_lot::Mutex<PreSwap>>,
    rg: RestoreGrant,
}

/// The restore grant (roadmap `rec-defect-ack-after-outage`): one ack-eliciting packet past a full window on the
/// first peer arrival after a silent loss probe.
///
/// Why: quinn sends an ACK frame only after new ack-eliciting arrivals (quinn-proto `spaces.rs` `can_send`), so
/// the ACKs a peer sent during a one-way outage of the return path are lost and never repeated. A sender whose
/// window is full sends only PTO probes (connection/mod.rs: only `loss_probes` pass the window), so after the
/// restore it hears the peer at once but stays blocked until its next probe rung. quinn has no public ping, and a
/// PING would be window-gated like any ack-eliciting frame; the window this probe reports is the only lever.
///
/// The stretch: from the last newly acked packet. Within it:
/// - silent probe: quinn sent while a regular send was blocked (flight + one packet >= window) and before any
///   datagram reached this endpoint's socket in the stretch. Only a loss probe passes that gate (a delayed
///   ACK-only packet for an arrival counted before the stretch is the one other sender; reported via the gauge).
/// - grant: once a silent probe was seen, the next arrival opens the window to flight + one packet; the first
///   send through it spends the grant. At most one grant per stretch, and a stretch ends only on a newly acked
///   packet, so a dead return path costs one packet, and the grant cannot re-arm itself.
///
/// Flight is quinn's `in_flight` at the last ack end plus the bytes sent since, less the bytes lost since. Bytes of
/// packets quinn does not count in flight (ACK-only) make it an overestimate; there are none before the stretch's
/// first arrival except that delayed ACK, so the silent-probe test reads it exact, and a grant lets out at most
/// one packet plus those bytes' worth.
#[derive(Clone, Copy, Debug, Default)]
struct RestoreGrant {
    base: u64,
    sent: u64,
    lost: u64,
    /// `sock_rx` at the stretch's start.
    rx0: u64,
    silent_probe: bool,
    spent: bool,
    mtu: u64,
}

impl RestoreGrant {
    fn flight(&self) -> u64 {
        (self.base + self.sent).saturating_sub(self.lost)
    }
    fn open(&self, rx: u64) -> bool {
        self.silent_probe && !self.spent && rx > self.rx0
    }
}

impl RouteProbe {
    /// Publish the inner controller's window to `hoff.qwin` (a law input) if it changed. Stored only on change,
    /// compared with the atomic itself: a swap resets it to 0 and the next ack end republishes, and the gate's
    /// reader does not miss on a line rewritten per ack. The one store site, called after the inner `on_end_acks`
    /// so the gate reads the window that call just set (the old order published the one before it, a batch stale).
    fn store_qwin(&self) {
        let h = &self.view.hoff;
        let w = self.inner.window();
        if h.qwin.load(Relaxed) != w {
            h.qwin.store(w, Relaxed);
        }
    }

    /// Count `n` bytes into the view's gauge `q` if this controller is current, else into its pre-swap tally
    /// `pre`. The check is repeated under the tally's lock, which the swap holds while it moves the current serial.
    fn count(&self, n: u64, pre: fn(&mut PreSwap) -> &mut u64, q: fn(&HoffCounters) -> &AtomicU64) {
        let h = &self.view.hoff;
        if !h.gauge {
            return;
        }
        if !self.current() {
            let mut p = self.pre.lock();
            if !self.current() {
                *pre(&mut p) += n;
                return;
            }
        }
        q(h).fetch_add(n, Relaxed);
    }

    /// The window quinn reads: the inner controller's, or flight + one packet while a restore grant is open.
    fn granted_window(&self, w: u64) -> u64 {
        if self.rg.open(self.view.ctr.sock_rx.load(Relaxed)) && self.current() {
            w.max(self.rg.flight() + self.rg.mtu + 1)
        } else {
            w
        }
    }

    /// A newly acked packet ends the restore grant's stretch.
    fn end_stretch(&mut self) {
        self.rg.rx0 = self.view.ctr.sock_rx.load(Relaxed);
        self.rg.silent_probe = false;
        self.rg.spent = false;
    }

    /// Whether this controller's connection is the leg's current generation (0: none chosen yet).
    fn current(&self) -> bool {
        let c = self.view.current_ctrl.load(Relaxed);
        c == 0 || c == self.serial
    }
}

impl quinn::congestion::Controller for RouteProbe {
    fn on_sent(&mut self, now: Instant, bytes: u64, last_packet_number: u64) {
        let (w, rx) = (self.inner.window(), self.view.ctr.sock_rx.load(Relaxed));
        if self.rg.flight() + self.rg.mtu >= w {
            if rx == self.rg.rx0 {
                self.rg.silent_probe = true;
            } else if self.rg.open(rx) && self.current() {
                self.rg.spent = true;
                self.view.ctr.restore_grants.fetch_add(1, Relaxed);
            }
        }
        self.rg.sent = self.rg.sent.saturating_add(bytes);
        self.count(bytes, |p| &mut p.sent, |h| &h.qsent);
        if self.route_obs && self.current() {
            if self.view.owner_thread.load(Relaxed) == thread_token() {
                self.view.drv_on.fetch_add(1, Relaxed);
            } else {
                self.view.drv_off.fetch_add(1, Relaxed);
            }
        }
        self.inner.on_sent(now, bytes, last_packet_number)
    }

    fn on_ack(
        &mut self,
        now: Instant,
        sent: Instant,
        bytes: u64,
        app_limited: bool,
        rtt: &quinn_proto::RttEstimator,
    ) {
        self.count(bytes, |p| &mut p.acked, |h| &h.qacked);
        self.end_stretch();
        self.inner.on_ack(now, sent, bytes, app_limited, rtt)
    }

    fn on_end_acks(
        &mut self,
        now: Instant,
        in_flight: u64,
        app_limited: bool,
        largest_packet_num_acked: Option<u64>,
    ) {
        (self.rg.base, self.rg.sent, self.rg.lost) = (in_flight, 0, 0);
        let h = &self.view.hoff;
        if !self.current() {
            // A stale connection's acks must not write the leg's gauges.
            return self.inner.on_end_acks(now, in_flight, app_limited, largest_packet_num_acked);
        }
        if h.gauge {
            h.qinfl.store(in_flight, Relaxed);
            h.end_acks.fetch_add(1, Relaxed);
            if app_limited {
                h.app_limited_acks.fetch_add(1, Relaxed);
            }
        }
        let w0 = self.view.hoff.gauge.then(|| self.inner.window());
        self.inner
            .on_end_acks(now, in_flight, app_limited, largest_packet_num_acked);
        if let Some(w0) = w0 {
            let h = &self.view.hoff;
            h.qwa_ends.fetch_add(1, Relaxed);
            if self.inner.window() != w0 {
                h.qwa_moved.fetch_add(1, Relaxed);
            }
        }
        self.store_qwin();
    }

    fn on_congestion_event(
        &mut self,
        now: Instant,
        sent: Instant,
        is_persistent_congestion: bool,
        lost_bytes: u64,
    ) {
        self.count(lost_bytes, |p| &mut p.lost, |h| &h.qlost);
        self.rg.lost = self.rg.lost.saturating_add(lost_bytes);
        self.inner
            .on_congestion_event(now, sent, is_persistent_congestion, lost_bytes)
    }

    fn on_mtu_update(&mut self, new_mtu: u16) {
        self.rg.mtu = new_mtu as u64;
        self.inner.on_mtu_update(new_mtu)
    }

    fn window(&self) -> u64 {
        self.granted_window(self.inner.window())
    }

    fn metrics(&self) -> quinn_proto::congestion::ControllerMetrics {
        self.inner.metrics()
    }

    fn clone_box(&self) -> Box<dyn quinn::congestion::Controller> {
        Box::new(RouteProbe {
            inner: self.inner.clone_box(),
            view: self.view.clone(),
            serial: self.serial,
            pre: self.pre.clone(),
            route_obs: self.route_obs,
            rg: self.rg,
        })
    }

    fn initial_window(&self) -> u64 {
        self.inner.initial_window()
    }

    fn into_any(self: Box<Self>) -> Box<dyn std::any::Any> {
        self.inner.into_any()
    }
}

// ───────────────────────────────────────────────────────────────────────────
// Commands

/// The two lanes of the one owner channel. The lane tags the batch for the
/// counters; the owner serves both in arrival order (a control datagram never
/// overtakes the data staged before it — the sender's `Shutdown` follows its
/// last burst).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Lane {
    Data,
    Ctrl,
}

/// One message to a path's owner.
pub(crate) enum IoCmd {
    /// Datagrams to send, in order.
    /// `tags`: each data datagram's `path_seq`, parallel to `dgrams` (empty
    /// for the control lane, whose datagrams carry none).
    Send { lane: Lane, dgrams: Vec<Bytes>, tags: Vec<u64> },
    /// One reliable control message (a framed `WireMessage`) on a fresh uni
    /// stream; the reply carries the outcome.
    Stream { data: Bytes, reply: oneshot::Sender<anyhow::Result<()>> },
    /// Start forwarding inbound datagrams (`msg_tx`; the TX-direction
    /// control datagrams among them to `sender_tx`, threading Q2) and
    /// uni-stream control messages (`ctrl_tx`).
    StartReaders {
        msg_tx: mpsc::Sender<InboundBatch>,
        ctrl_tx: mpsc::Sender<(PathId, WireMessage)>,
        sender_tx: mpsc::Sender<InboundBatch>,
    },
    /// Connect to `peer` (client) or accept one connection (server), with the
    /// ADR-0010 handshake.
    /// The reply is `Some(size)` on a join, `None` when the first attempt heard nothing for T_a and was released
    /// (the leg keeps dialling, ADR-0089), an error on any other end of the first attempt.
    /// `once`: a runtime `add_path`'s single attempt: it has no silence release and keeps quinn's idle bound, as on main.
    Connect { peer: SocketAddr, reply: oneshot::Sender<anyhow::Result<Option<u16>>>, once: bool },
    Accept { reply: oneshot::Sender<anyhow::Result<u16>> },
    /// Close the connection and end the owner.
    Close,
    /// The engine is ending the session: close every pending attempt, then the generation, with SESSION_END.
    /// `ack` fires after the endpoint's flush (`wait_idle`, capped at [`END_FLUSH_CAP`]), so the sender knows the
    /// CLOSE frames have left (a dropped `ack` also means the owner is gone). A dead leg, or a generation already
    /// closed, acks without the flush (see `owner_body`).
    EndSession { ack: oneshot::Sender<()> },
    /// The engine's level for this leg (ADR-0085, owner-loop §3.8): `dead` while the scheduler holds it
    /// dead. The dialling end gets it every report tick while dead, the accepting end once at the death; both get
    /// one `false` when it is live again. The report task retries an edge the channel did not take.
    Liveness { dead: bool, gen: u64 },
}

/// A path's handle as the rest of the engine holds it: the owner's channel
/// and its published view. No quinn object.
#[derive(Clone)]
pub(crate) struct PathIo {
    pub tx: mpsc::Sender<IoCmd>,
    pub view: Arc<PathView>,
}

// ───────────────────────────────────────────────────────────────────────────
// Owner identity: the single quinn wrapper

tokio::task_local! {
    /// The path whose owner is running the current task (set by
    /// [`run_owner`] around the whole owner future).
    static OWNER: PathId;
}

static ID_VIOLATIONS: AtomicU64 = AtomicU64::new(0);
/// Identity checks of views already dropped (folded in by `PathView`'s
/// destructor), so the process count survives a transport's teardown.
static ID_CHECKS_RETIRED: AtomicU64 = AtomicU64::new(0);
static ID_FIRST: parking_lot::Mutex<Option<String>> = parking_lot::Mutex::new(None);

/// `(checks, violations)` of the owner-identity check over the process's
/// life: every live view's count plus every dropped view's.
pub fn identity_counts() -> (u64, u64) {
    let live: u64 = live_views().iter().map(|v| v.ctr.qcalls.load(Relaxed)).sum();
    (live + ID_CHECKS_RETIRED.load(Relaxed), ID_VIOLATIONS.load(Relaxed))
}

impl Drop for PathView {
    fn drop(&mut self) {
        ID_CHECKS_RETIRED.fetch_add(self.ctr.qcalls.load(Relaxed), Relaxed);
        crate::runtime_obs::retire_owner(self);
    }
}

/// The first recorded identity violation, if any.
pub fn first_identity_violation() -> Option<String> {
    ID_FIRST.lock().clone()
}

/// The identity rule the wrapper enforces: the caller runs inside the owner
/// task of `path` (`owner` = the task-local path, `None` outside any owner).
pub(crate) fn identity_ok(path: PathId, owner: Option<PathId>) -> bool {
    owner == Some(path)
}

// ───────────────────────────────────────────────────────────────────────────
// Close codes and the loss record (ADR-0085 item 7)

/// The application close codes (`leg-rejoin-owner-loop.md` §3.6). Code 0 is
/// quinn's implicit close, a dropped connection, and is not in the enum: it
/// reads as [`LostKind::App`]`(0)`. Distinct codes are wire-compatible with a
/// peer that reads none.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CloseCode {
    /// `IoCmd::Close` from `remove_path`: the leg ends, no death, no attempt.
    PathRemoved = 1,
    /// The session ends (the owner's command channel closing): every leg ends.
    SessionEnd = 2,
    /// A superseded generation, or a displaced pending rejoin.
    Replaced = 3,
    /// A rejoin whose checks failed.
    Refused = 4,
    /// A rejoin attempt the dialler abandoned after it reached 1-RTT.
    Abandoned = 5,
    /// A new client proved the key while the server held a session (ADR-0088): the server's engine restarts
    /// for it, and the client dials again.
    Superseded = 6,
    /// The accepting end's death verdict on the leg (paper §5.12): it closes the generation it judged dead,
    /// so the dialler, whose direction may still be hearing it, starts its attempts now and not H later.
    /// A peer that predates the code reads it as any unknown code: a death.
    Dead = 7,
}

impl CloseCode {
    pub const fn code(self) -> u32 {
        self as u32
    }

    /// The human-readable reason carried beside the code (quinn logs it).
    const fn reason(self) -> &'static [u8] {
        match self {
            CloseCode::PathRemoved => b"path removed",
            CloseCode::SessionEnd => b"session end",
            CloseCode::Replaced => b"replaced",
            CloseCode::Refused => b"refused",
            CloseCode::Abandoned => b"abandoned",
            CloseCode::Superseded => b"superseded",
            CloseCode::Dead => b"dead",
        }
    }

    pub fn from_code(code: u64) -> Option<CloseCode> {
        Some(match code {
            1 => CloseCode::PathRemoved,
            2 => CloseCode::SessionEnd,
            3 => CloseCode::Replaced,
            4 => CloseCode::Refused,
            5 => CloseCode::Abandoned,
            6 => CloseCode::Superseded,
            7 => CloseCode::Dead,
            _ => return None,
        })
    }
}

/// How a connection generation was lost, as its owner reads it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum LostKind {
    /// The peer's application close with one of our codes.
    Closed(CloseCode),
    /// The peer's application close with any other code; 0 is quinn's
    /// implicit close of a dropped connection.
    App(u64),
    /// A transport-level close the peer's stack sent.
    ConnectionClosed,
    TransportError,
    VersionMismatch,
    Reset,
    TimedOut,
    CidsExhausted,
    /// This end's own close.
    LocallyClosed,
}

/// What a loss means for the leg (`leg-rejoin-owner-loop.md` §3.6, "one rule").
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LossClass {
    /// The leg is dead and its dialler starts rejoin attempts.
    Death,
    /// A deliberate close (PATH_REMOVED, SESSION_END): the leg ends, no death, no attempt.
    Ended,
    /// This end's own close: not read.
    Ignored,
}

impl LostKind {
    /// Exhaustive on purpose: a new quinn variant must be classified here.
    pub fn classify(e: &quinn::ConnectionError) -> LostKind {
        use quinn::ConnectionError as E;
        match e {
            E::ApplicationClosed(c) => {
                let code: u64 = c.error_code.into();
                CloseCode::from_code(code).map_or(LostKind::App(code), LostKind::Closed)
            }
            E::ConnectionClosed(_) => LostKind::ConnectionClosed,
            E::TransportError(_) => LostKind::TransportError,
            E::VersionMismatch => LostKind::VersionMismatch,
            E::Reset => LostKind::Reset,
            E::TimedOut => LostKind::TimedOut,
            E::CidsExhausted => LostKind::CidsExhausted,
            E::LocallyClosed => LostKind::LocallyClosed,
        }
    }

    /// Every loss or close of the current generation other than PATH_REMOVED
    /// and SESSION_END is a death; `LocallyClosed` is ignored.
    pub fn class(&self) -> LossClass {
        match self {
            LostKind::Closed(CloseCode::PathRemoved | CloseCode::SessionEnd) => LossClass::Ended,
            LostKind::LocallyClosed => LossClass::Ignored,
            _ => LossClass::Death,
        }
    }

    /// A short token for the `[LIVE]` readout.
    pub fn name(&self) -> String {
        match self {
            LostKind::Closed(CloseCode::PathRemoved) => "PATH_REMOVED".into(),
            LostKind::Closed(CloseCode::SessionEnd) => "SESSION_END".into(),
            LostKind::Closed(CloseCode::Replaced) => "REPLACED".into(),
            LostKind::Closed(CloseCode::Refused) => "REFUSED".into(),
            LostKind::Closed(CloseCode::Abandoned) => "ABANDONED".into(),
            LostKind::Closed(CloseCode::Superseded) => "SUPERSEDED".into(),
            LostKind::Closed(CloseCode::Dead) => "DEAD".into(),
            LostKind::App(0) => "IMPLICIT".into(),
            LostKind::App(c) => format!("APP_{c}"),
            LostKind::ConnectionClosed => "CONNECTION_CLOSED".into(),
            LostKind::TransportError => "TRANSPORT_ERROR".into(),
            LostKind::VersionMismatch => "VERSION_MISMATCH".into(),
            LostKind::Reset => "RESET".into(),
            LostKind::TimedOut => "TIMED_OUT".into(),
            LostKind::CidsExhausted => "CIDS_EXHAUSTED".into(),
            LostKind::LocallyClosed => "LOCALLY_CLOSED".into(),
        }
    }
}

/// The loss of one connection generation of a path.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LostRecord {
    /// The generation (0 until the rejoin commits add more).
    pub gen: u64,
    pub kind: LostKind,
    /// quinn's `ConnectionError`, Display.
    pub reason: String,
}

/// The connection, reachable only through this wrapper. Every method checks
/// the caller's identity first: it must run inside the owner task of THIS
/// path (task-local). A failed check panics. (The P1 lock-order witness
/// that also ran here — no scheduler guard alive at a quinn call — went
/// with the scheduler mutex in threading Q2: the scheduler has no lock, and
/// its owner, the sender, makes no quinn call.)
pub(crate) struct OwnedConn {
    raw: quinn::Connection,
    path: PathId,
    view: Arc<PathView>,
}

impl OwnedConn {
    fn new(raw: quinn::Connection, path: PathId, view: Arc<PathView>) -> Self {
        Self { raw, path, view }
    }

    #[inline]
    #[track_caller]
    fn enter(&self, seam: &'static str) {
        self.view.ctr.qcalls.fetch_add(1, Relaxed);
        let owner = OWNER.try_with(|p| *p).ok();
        if !identity_ok(self.path, owner) {
            ID_VIOLATIONS.fetch_add(1, Relaxed);
            let at = std::panic::Location::caller();
            let msg = format!(
                "io owner: quinn seam `{seam}` ({at}) for path {} called outside its owner \
                 (running in owner {owner:?})",
                self.path
            );
            ID_FIRST.lock().get_or_insert_with(|| msg.clone());
            panic!("{msg}");
        }
    }

    fn send_datagram(&self, b: Bytes) -> Result<(), quinn::SendDatagramError> {
        self.enter("send_datagram");
        self.raw.send_datagram(b)
    }

    fn datagram_send_buffer_space(&self) -> usize {
        self.enter("datagram_send_buffer_space");
        self.raw.datagram_send_buffer_space()
    }

    fn read_datagram(&self) -> impl Future<Output = Result<Bytes, quinn::ConnectionError>> + Send + '_ {
        self.enter("read_datagram");
        self.raw.read_datagram()
    }

    fn stats(&self) -> quinn::ConnectionStats {
        self.enter("stats");
        self.raw.stats()
    }

    /// The controller's model for the `[QCC]` gauge: `Connection::
    /// congestion_state()` clones the controller under the connection lock,
    /// so it is called only for a pending DIAG request (`publish`).
    fn congestion_qcc(&self) -> Option<super::bbr_rs::Qcc> {
        self.enter("congestion_state");
        super::bbr_rs::qcc_of(self.raw.congestion_state())
    }

    fn max_datagram_size(&self) -> Option<usize> {
        self.enter("max_datagram_size");
        self.raw.max_datagram_size()
    }

    /// quinn already holds the connection closed (lost, or closed by either end).
    fn is_closed(&self) -> bool {
        self.enter("close_reason");
        self.raw.close_reason().is_some()
    }

    fn close(&self, code: CloseCode) {
        self.enter("close");
        self.raw.close(code.code().into(), code.reason());
    }

    fn remote_address(&self) -> SocketAddr {
        self.enter("remote_address");
        self.raw.remote_address()
    }

    /// Accept one uni stream and read one framed control message from it.
    /// `Err(())`: the connection's stream accept ended (the reader stops);
    /// `Ok(None)`: this stream was malformed or short (skip it).
    async fn read_uni(&self) -> Result<Option<WireMessage>, ()> {
        self.enter("accept_uni");
        let mut recv = match self.raw.accept_uni().await {
            Ok(r) => r,
            Err(e) => {
                error!(path_id = self.path, ?e, "uni stream accept error");
                return Err(());
            }
        };
        debug!(path_id = self.path, "uni stream accepted");
        let mut len_buf = [0u8; 4];
        if let Err(e) = recv.read_exact(&mut len_buf).await {
            debug!(path_id = self.path, ?e, "uni stream length read failed");
            return Ok(None);
        }
        let len = u32::from_be_bytes(len_buf) as usize;
        if len > 1_000_000 {
            return Ok(None);
        }
        let mut data = vec![0u8; len];
        if recv.read_exact(&mut data).await.is_err() {
            return Ok(None);
        }
        match WireMessage::deserialize(&data) {
            Ok(msg) => Ok(Some(msg)),
            Err(e) => {
                warn!(path_id = self.path, ?e, "failed to deserialize uni stream message");
                Ok(None)
            }
        }
    }

    /// One reliable control message on a fresh uni stream (length-prefixed).
    async fn write_uni(&self, data: Bytes) -> anyhow::Result<()> {
        self.enter("open_uni");
        let mut send = self.raw.open_uni().await?;
        send.write_all(&(data.len() as u32).to_be_bytes()).await?;
        send.write_all(&data).await?;
        send.finish()?;
        Ok(())
    }

    /// The 32-byte TLS exporter of this connection for `dir` and the leg's NAME: the path id the CLIENT
    /// announces (ADR-0085 decision 2; owner-loop §3.5.1). Each end numbers its own legs, so the server takes the
    /// name from the Handshake, never from its own index.
    fn export_keying_material(&self, dir: Dir, name: u32) -> anyhow::Result<[u8; 32]> {
        self.enter("export_keying_material");
        let mut out = [0u8; 32];
        self.raw
            .export_keying_material(&mut out, EXPORTER_LABEL, &exporter_context(dir, name))
            .map_err(|_| anyhow::anyhow!("path {name}: the TLS exporter is unavailable"))?;
        Ok(out)
    }

    /// The peer closed this connection SUPERSEDED (ADR-0088).
    fn closed_superseded(&self) -> bool {
        self.enter("close_reason");
        matches!(self.raw.close_reason(),
            Some(quinn::ConnectionError::ApplicationClosed(c)) if u64::from(c.error_code) == u64::from(CloseCode::Superseded.code()))
    }

    /// ADR-0010 handshake, client side. Returns the peer's handshake.
    async fn perform_handshake(&self, local: &Handshake) -> anyhow::Result<Handshake> {
        self.enter("open_bi");
        let (mut send, mut recv) = self.raw.open_bi().await?;
        let data = local.serialize()?;
        send.write_all(&(data.len() as u32).to_be_bytes()).await?;
        send.write_all(&data).await?;
        send.finish()?;
        let mut len_buf = [0u8; 4];
        recv.read_exact(&mut len_buf).await?;
        let len = u32::from_be_bytes(len_buf) as usize;
        if len > 10_000 {
            anyhow::bail!("handshake too large: {len} bytes");
        }
        let mut buf = vec![0u8; len];
        recv.read_exact(&mut buf).await?;
        let peer = Handshake::deserialize(&buf)?;
        info!(
            local_version = local.version,
            peer_version = peer.version,
            peer_path_id = peer.path_id,
            "handshake complete"
        );
        Ok(peer)
    }

    /// ADR-0010 handshake, server side. `reply` sees the peer's Handshake and builds ours, or refuses (nothing
    /// is written then). Returns the peer's handshake.
    async fn accept_handshake(
        &self,
        reply: impl FnOnce(&Handshake) -> Result<Handshake, Refusal>,
    ) -> Result<Handshake, HandshakeFail> {
        self.enter("accept_bi");
        // A peer that opens no stream, or sends half a Handshake, holds nothing for longer than the deadline.
        let (mut send, peer) = tokio::time::timeout(HANDSHAKE_READ_DEADLINE, async {
            let (send, mut recv) = self.raw.accept_bi().await.map_err(anyhow::Error::from)?;
            let mut len_buf = [0u8; 4];
            recv.read_exact(&mut len_buf).await.map_err(anyhow::Error::from)?;
            let len = u32::from_be_bytes(len_buf) as usize;
            if len > 10_000 {
                return Err(anyhow::anyhow!("handshake too large: {len} bytes"));
            }
            let mut buf = vec![0u8; len];
            recv.read_exact(&mut buf).await?;
            Ok((send, Handshake::deserialize(&buf)?))
        })
        .await
        .map_err(|_| anyhow::anyhow!("no Handshake within {HANDSHAKE_READ_DEADLINE:?}"))??;
        let local = reply(&peer)?;
        let data = local.serialize().map_err(anyhow::Error::from)?;
        send.write_all(&(data.len() as u32).to_be_bytes()).await.map_err(anyhow::Error::from)?;
        send.write_all(&data).await.map_err(anyhow::Error::from)?;
        send.finish().map_err(anyhow::Error::from)?;
        info!(
            local_version = local.version,
            peer_version = peer.version,
            peer_path_id = peer.path_id,
            "handshake complete (server)"
        );
        Ok(peer)
    }
}

/// The longest the server waits for a connection's Handshake once the QUIC handshake is done (T_a, the
/// rejoin attempt period, ADR-0085): a silent or garbled peer is refused and the accept goes on.
pub(crate) const HANDSHAKE_READ_DEADLINE: Duration = REJOIN_T_A;

/// The longest an owner waits for its endpoint's CLOSE frames to leave at the session's end (`wait_idle`).
pub(crate) const END_FLUSH_CAP: Duration = Duration::from_secs(3);

/// How long the first-generation accept waits for one candidate's QUIC handshake to complete (a stalled Initial
/// would otherwise hold the serial accept for quinn's idle timeout). A resource bound, not a law: several
/// Initial retransmissions fit, and a real client that misses it dials again.
pub(crate) const QUIC_HANDSHAKE_DEADLINE: Duration = Duration::from_secs(5);

/// Our handshake. `symbol_size` is the sender's REAL source-symbol size (v10;
/// through v9 a constant 1200), so a peer can tell which size our symbols have.
fn local_handshake(path_id: PathId, symbol_size: u16) -> Handshake {
    Handshake {
        version: PROTOCOL_VERSION,
        max_block_size: 64 * 1024,
        symbol_size,
        path_id,
        session_token: [0; 16],
        rejoin_proof: [0; 32],
    }
}

// ───────────────────────────────────────────────────────────────────────────
// The lock-wait gauge

use crate::task_obs::{thread_cpu_ns, Span, SpanCtr};

/// A deep-gauge span (`RWM_RTOBS=2`): `None` when off.
fn deep_begin(on: bool) -> Option<Span> {
    on.then(Span::begin)
}

fn deep_end(c: &SpanCtr, s: Option<Span>) {
    if let Some(s) = s {
        s.end(c);
    }
}

/// One measured owner section (a stretch of the owner's poll that calls
/// quinn). `None` when the gauge is off.
struct Section {
    wall: Instant,
    cpu: Option<u64>,
}

fn section_begin(on: bool) -> Option<Section> {
    on.then(|| Section { wall: crate::clock::now(), cpu: thread_cpu_ns() })
}

fn section_end(ctr: &OwnerCounters, s: Option<Section>) {
    let Some(s) = s else { return };
    let wall = s.wall.clock_elapsed().as_nanos() as u64;
    ctr.q_secs.fetch_add(1, Relaxed);
    ctr.q_wall_ns.fetch_add(wall, Relaxed);
    match (s.cpu, thread_cpu_ns()) {
        (Some(a), Some(b)) => {
            ctr.q_cpu_ns.fetch_add(b.saturating_sub(a).min(wall), Relaxed);
        }
        _ => ctr.q_cpu_unavailable.store(true, Relaxed),
    }
}

// ───────────────────────────────────────────────────────────────────────────
// The owner task

/// Bind one path's endpoint socket with the receive-buffer request
/// (transport/rcvbuf.rs), echo the grant, and hand the socket to quinn — on
/// the CURRENT runtime (the owner's), so quinn's EndpointDriver is spawned
/// there and the socket registers with its reactor.
fn bind_endpoint(
    path_id: PathId,
    addr: SocketAddr,
    server_config: Option<ServerConfig>,
    deep: bool,
    view: &Arc<PathView>,
) -> anyhow::Result<(Endpoint, std::net::UdpSocket, RcvbufGrant)> {
    let (sock, grant) = rcvbuf::bind_udp_with_rcvbuf(addr, rcvbuf::RCVBUF_REQUEST)?;
    let probe = sock.try_clone()?;
    let role = if server_config.is_some() { "server" } else { "client" };
    let local = sock.local_addr().unwrap_or(addr);
    crate::readout!("{}", rcvbuf::echo_line(path_id as u32, role, local, &grant));
    let mut runtime = quinn::default_runtime().ok_or_else(|| anyhow::anyhow!("no async runtime found"))?;
    if deep {
        // Threading Q3 step 1: time quinn's drivers and socket (delegating).
        runtime = Arc::new(crate::task_obs::TimedRuntime::new(runtime, format!("{role}-p{path_id}")));
    }
    let config = crate::clock::endpoint_config(&mut runtime, role, path_id);
    let runtime: Arc<dyn quinn::Runtime> = Arc::new(HsTxRuntime { inner: runtime, view: view.clone() });
    let ep = Endpoint::new(config, server_config, sock, runtime)?;
    Ok((ep, probe, grant))
}

/// A delegating [`quinn::Runtime`] whose socket is an [`HsTxSocket`].
struct HsTxRuntime {
    inner: Arc<dyn quinn::Runtime>,
    view: Arc<PathView>,
}

impl std::fmt::Debug for HsTxRuntime {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        self.inner.fmt(f)
    }
}

impl quinn::Runtime for HsTxRuntime {
    fn new_timer(&self, i: Instant) -> Pin<Box<dyn quinn::AsyncTimer>> {
        self.inner.new_timer(i)
    }

    fn spawn(&self, future: Pin<Box<dyn Future<Output = ()> + Send>>) {
        self.inner.spawn(future)
    }

    fn wrap_udp_socket(&self, t: std::net::UdpSocket) -> std::io::Result<Arc<dyn quinn::AsyncUdpSocket>> {
        Ok(Arc::new(HsTxSocket { inner: self.inner.wrap_udp_socket(t)?, view: self.view.clone() }))
    }

    fn now(&self) -> Instant {
        self.inner.now()
    }
}

/// A delegating UDP socket that adds the bytes of every sent long-header datagram (RFC 9000 §17.2: the first
/// byte's high bit) to `rj_hs_tx`. 1-RTT datagrams (short header) are only tested, never counted.
struct HsTxSocket {
    inner: Arc<dyn quinn::AsyncUdpSocket>,
    view: Arc<PathView>,
}

/// The bytes of the long-header datagrams in one transmit (each GSO segment is a datagram).
fn long_header_bytes(contents: &[u8], segment_size: Option<usize>) -> u64 {
    let seg = segment_size.filter(|&s| s > 0).unwrap_or(contents.len().max(1));
    contents.chunks(seg).filter(|d| d[0] & 0x80 != 0).map(|d| d.len() as u64).sum()
}

impl std::fmt::Debug for HsTxSocket {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        self.inner.fmt(f)
    }
}

impl quinn::AsyncUdpSocket for HsTxSocket {
    fn create_io_poller(self: Arc<Self>) -> Pin<Box<dyn quinn::UdpPoller>> {
        self.inner.clone().create_io_poller()
    }

    fn try_send(&self, transmit: &quinn::udp::Transmit) -> std::io::Result<()> {
        let r = self.inner.try_send(transmit);
        if r.is_ok() {
            let b = long_header_bytes(transmit.contents, transmit.segment_size);
            if b > 0 {
                self.view.ctr.rj_hs_tx.fetch_add(b, Relaxed);
            }
        }
        r
    }

    fn poll_recv(
        &self,
        cx: &mut std::task::Context,
        bufs: &mut [std::io::IoSliceMut<'_>],
        meta: &mut [quinn::udp::RecvMeta],
    ) -> Poll<std::io::Result<usize>> {
        let r = self.inner.poll_recv(cx, bufs, meta);
        if let Poll::Ready(Ok(n)) = r {
            if n > 0 {
                self.view.ctr.sock_rx.fetch_add(n as u64, Relaxed);
                if self.view.ctr.start_listen.load(Relaxed) {
                    self.view.ctr.start_rx_ns.store(start_ns(crate::clock::now()).max(1), Relaxed);
                }
            }
        }
        r
    }

    fn local_addr(&self) -> std::io::Result<SocketAddr> {
        self.inner.local_addr()
    }

    fn max_transmit_segments(&self) -> usize {
        self.inner.max_transmit_segments()
    }

    fn max_receive_segments(&self) -> usize {
        self.inner.max_receive_segments()
    }

    fn may_fragment(&self) -> bool {
        self.inner.may_fragment()
    }
}

/// Everything an owner is born with.
pub(crate) struct OwnerArgs {
    pub path: PathId,
    pub bind: SocketAddr,
    pub server_config: Option<ServerConfig>,
    pub client_config: Option<ClientConfig>,
    pub view: Arc<PathView>,
    pub cmd_rx: mpsc::Receiver<IoCmd>,
    pub bound: Option<oneshot::Sender<anyhow::Result<(std::net::UdpSocket, RcvbufGrant)>>>,
    pub(super) shim: Option<Arc<L0Netem>>,
    pub is_server: bool,
    /// `RWM_DIAG`: the per-send queue audit.
    pub dg_audit: bool,
    /// `RWM_RTOBS`: the lock-wait gauge's clock reads.
    pub gauge: bool,
    /// `RWM_RTOBS=2`: the deep gauge (`task_obs`).
    pub deep: bool,
    /// Shared by every path's owner: notified when a path's connection is
    /// lost (`PathView::conn_lost`).
    pub lost: Arc<tokio::sync::Notify>,
    /// The local source-symbol size, announced in the handshake (v10).
    pub symbol_size: u16,
    /// The session token and refusal count, shared by every path's owner (ADR-0085).
    pub session: Arc<Session>,
    /// The leg's quinn configs for its rejoin connections (`leg-rejoin-owner-loop.md` §3.9).
    pub rejoin: Arc<RejoinCfg>,
}

/// The owner task. Spawned on the main runtime; the identity task-local is
/// set around the whole future.
pub(crate) async fn run_owner(a: OwnerArgs) {
    let path = a.path;
    OWNER.scope(path, owner_body(a)).await
}

async fn owner_body(mut a: OwnerArgs) {
    a.view.owner_thread.store(thread_token(), Relaxed);
    // 1. Bind, here, on the owner's runtime.
    let ep = match bind_endpoint(a.path, a.bind, a.server_config.take(), a.deep, &a.view) {
        Ok((mut ep, probe, grant)) => {
            if let Some(cc) = a.client_config.take() {
                ep.set_default_client_config(cc);
            }
            if let Some(b) = a.bound.take() {
                let _ = b.send(Ok((probe, grant)));
            }
            ep
        }
        Err(e) => {
            if let Some(b) = a.bound.take() {
                let _ = b.send(Err(e));
            }
            return;
        }
    };
    // 2. Set up the connection, here: quinn spawns its ConnectionDriver on
    //    this runtime. A dial or an accept in this phase watches the command channel, so an engine that ends
    //    while it waits (a supersede, a stop signal, the transport dropped) releases the endpoint and the port
    //    instead of leaving them to the next engine (ADR-0088).
    let mut early_readers: Option<Readers> = None;
    let mut dial_peer: Option<SocketAddr> = None;
    // The engine's last level for this leg that phase 2 read (`IoCmd::Liveness`): a leg that joins after the
    // engine started was told dead while it was unjoined, and its first generation is a swap for that level.
    let mut engine_level: Option<(bool, u64)> = None;
    let mut cmd_rx = std::mem::replace(&mut a.cmd_rx, mpsc::channel(1).1);
    let conn = loop {
        let Some(cmd) = cmd_rx.recv().await else {
            close_endpoint_and_wait(&ep).await;
            return;
        };
        match cmd {
            IoCmd::Connect { peer, reply, once } => {
                dial_peer = Some(peer);
                let mut reply = Some(reply);
                let work = watched(&mut cmd_rx, &a.view, &mut early_readers, &mut engine_level, dial_first(&ep, &a, peer, &mut reply, once)).await;
                a.view.ctr.start_listen.store(false, Relaxed);
                // The first attempt answers the engine by itself when it joined or was released. What is left in
                // `reply` is the answer of an attempt that ended in an error, or of an engine that ended.
                let Some(reply) = reply else {
                    match work {
                        Ok(Dialled::Joined(c, _)) => {
                            a.view.ctr.rj_hs_tx_base.store(a.view.ctr.rj_hs_tx.load(Relaxed), Relaxed);
                            break c;
                        }
                        Ok(Dialled::Failed(_)) => continue,
                        Err(ended) => {
                            close_endpoint_and_wait(&ep).await;
                            if let Some(ack) = ended {
                                let _ = ack.send(());
                            }
                            return;
                        }
                    }
                };
                match work {
                    Ok(Dialled::Joined(c, size)) => {
                        let _ = reply.send(Ok(Some(size)));
                        a.view.ctr.rj_hs_tx_base.store(a.view.ctr.rj_hs_tx.load(Relaxed), Relaxed);
                        break c;
                    }
                    Ok(Dialled::Failed(e)) => {
                        let _ = reply.send(Err(e));
                        continue;
                    }
                    Err(ended) => {
                        let _ = reply.send(Err(anyhow::anyhow!("path {}: the engine ended before the leg connected", a.path)));
                        close_endpoint_and_wait(&ep).await;
                        if let Some(ack) = ended {
                            let _ = ack.send(());
                        }
                        return;
                    }
                }
            }
            IoCmd::Accept { reply } => {
                let work = watched(&mut cmd_rx, &a.view, &mut early_readers, &mut engine_level, accept(&ep, &a)).await;
                match work {
                    Ok(Ok((c, size))) => {
                        let _ = reply.send(Ok(size));
                        a.view.ctr.rj_hs_tx_base.store(a.view.ctr.rj_hs_tx.load(Relaxed), Relaxed);
                        break c;
                    }
                    Ok(Err(e)) => {
                        let _ = reply.send(Err(e));
                        continue;
                    }
                    Err(ended) => {
                        let _ = reply.send(Err(anyhow::anyhow!("path {}: the engine ended before the leg connected", a.path)));
                        close_endpoint_and_wait(&ep).await;
                        if let Some(ack) = ended {
                            let _ = ack.send(());
                        }
                        return;
                    }
                }
            }
            IoCmd::Close => {
                close_endpoint_and_wait(&ep).await;
                return;
            }
            IoCmd::EndSession { ack } => {
                close_endpoint_and_wait(&ep).await;
                let _ = ack.send(());
                return;
            }
            IoCmd::Liveness { dead, gen } => engine_level = Some((dead, gen)),
            IoCmd::Stream { reply, .. } => {
                let _ = reply.send(Err(anyhow::anyhow!("path {} is not connected", a.path)));
            }
            IoCmd::Send { dgrams, tags, .. } => {
                a.view.ctr.orphaned.fetch_add(dgrams.len() as u64, Relaxed);
                a.view.hoff.dropped.fetch_add(dgrams.len() as u64, Relaxed);
                a.view.drop_tags(&tags);
            }
            IoCmd::StartReaders { msg_tx, ctrl_tx, sender_tx } => {
                early_readers = Some(Readers { msg_tx, ctrl_tx, sender_tx });
            }
        }
    };
    a.cmd_rx = cmd_rx;
    let (ack, flush) = serve(a, conn, ep.clone(), dial_peer, early_readers, engine_level).await;
    // Let the CLOSE frames leave (SESSION_END must reach the peer), but never hold the exit past the cap. Only
    // on a live leg whose generation is still open. A closed generation sends no frame. On a dead leg nothing
    // has arrived for H, so the closing period's one job (answering the peer's packets with the close again)
    // cannot act, and `wait_idle` waits on the rejoin attempts' closing periods instead: their closes are best
    // effort (ADR-0085 item 5), and on a dead peer one is always closing (3·PTO₀ ≈ 3 s > T_a), so the wait
    // always hit the cap. Keyed on the level, not on quinn's idle timeout, which races T_end's tick (both 30 s).
    if flush {
        let _ = tokio::time::timeout(END_FLUSH_CAP, ep.wait_idle()).await;
    }
    // No wait here: a dead leg's endpoint is still closing its rejoin attempts, which is why `flush` is off for it.
    close_endpoint(&ep);
    drop(ep);
    if let Some(ack) = ack {
        let _ = ack.send(());
    }
}

/// Close the endpoint now (its connections are over or flushed), so its socket is released with the owner and
/// not whenever quinn's driver task last runs: the next engine of a restarted server binds the same port.
fn close_endpoint(ep: &Endpoint) {
    ep.close(quinn::VarInt::from_u32(0), b"");
}

/// [`close_endpoint`], then wait (bounded) for quinn's driver to finish with the sockets: the endpoint drops its
/// socket when the last connection has drained, and the next engine binds the same port.
async fn close_endpoint_and_wait(ep: &Endpoint) {
    close_endpoint(ep);
    let _ = tokio::time::timeout(Duration::from_secs(1), ep.wait_idle()).await;
}

/// Run `work`, a leg's first dial or accept, while reading the command channel. An end command, a close or the
/// channel closing (the transport dropped) cancels it: `Err(ack)`, the `EndSession` ack if that was the
/// command, for the caller to answer after it has closed the endpoint. The other commands get the answers the
/// idle loop gives them.
async fn watched<T>(
    cmd_rx: &mut mpsc::Receiver<IoCmd>,
    view: &PathView,
    early_readers: &mut Option<Readers>,
    engine_level: &mut Option<(bool, u64)>,
    work: impl Future<Output = T>,
) -> Result<T, Option<oneshot::Sender<()>>> {
    tokio::pin!(work);
    loop {
        tokio::select! {
            biased;
            r = &mut work => return Ok(r),
            cmd = cmd_rx.recv() => match cmd {
                None | Some(IoCmd::Close) => return Err(None),
                Some(IoCmd::EndSession { ack }) => return Err(Some(ack)),
                Some(IoCmd::Liveness { dead, gen }) => *engine_level = Some((dead, gen)),
                Some(IoCmd::Stream { reply, .. }) => {
                    let _ = reply.send(Err(anyhow::anyhow!("path {} is not connected", view.path)));
                }
                Some(IoCmd::Send { dgrams, .. }) => {
                    view.ctr.orphaned.fetch_add(dgrams.len() as u64, Relaxed);
                    view.hoff.dropped.fetch_add(dgrams.len() as u64, Relaxed);
                }
                Some(IoCmd::StartReaders { msg_tx, ctrl_tx, sender_tx }) => {
                    *early_readers = Some(Readers { msg_tx, ctrl_tx, sender_tx });
                }
                Some(IoCmd::Connect { reply, .. }) => {
                    let _ = reply.send(Err(anyhow::anyhow!("path {} is already connecting", view.path)));
                }
                Some(IoCmd::Accept { reply }) => {
                    let _ = reply.send(Err(anyhow::anyhow!("path {} is already connecting", view.path)));
                }
            },
        }
    }
}

/// A peer whose handshake announces a size outside the range this build
/// emits is refused at connect (ADR-0078).
fn check_peer_symbol_size(size: u16) -> anyhow::Result<u16> {
    crate::net::reconcile_peer_symbol_size(&[size])
}

/// Why the server's handshake did not complete: a refusal (the connection is closed REFUSED and counted;
/// the accept loop goes on) or any other failure (as before: the accept fails).
enum HandshakeFail {
    Refused(Refusal),
    Failed(anyhow::Error),
}

impl From<anyhow::Error> for HandshakeFail {
    fn from(e: anyhow::Error) -> Self {
        HandshakeFail::Failed(e)
    }
}

impl From<Refusal> for HandshakeFail {
    fn from(r: Refusal) -> Self {
        HandshakeFail::Refused(r)
    }
}

/// What the server's check of a Handshake refused (ADR-0085 decision 5, ADR-0088).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Refusal {
    /// The proof verifies under the pre-shared key, but the server holds a session: it ends that one and
    /// serves the newcomer after a restart (closed SUPERSEDED, not counted as a refusal).
    Superseded,
    /// A rejoin's proof, but the session has ended (SESSION_END or PATH_REMOVED read on the leg).
    SessionOver,
    /// The Handshake's `path_id` is not this leg's.
    PathMismatch,
    /// The proof verifies under neither the session's token nor the pre-shared key.
    BadProof,
    /// The Handshake announces another symbol size than the session's.
    SizeMismatch,
}

/// The server's decision on a peer's Handshake (ADR-0085 decisions 2, 3, 5; ADR-0088), pure but for the
/// session and the exporter. Returns the reply and the token it established, if any (to undo if the reply
/// never leaves). ONE rule for every accept, keyed on which key the proof verifies under: the session's token
/// is a later Handshake of that session (another path, a rejoin); the pre-shared key is a new session,
/// established if the server has none and superseding the one it has otherwise; neither is refused, with no
/// state changed. `leg` is this server leg's own index; the leg's NAME is the client's announced `path_id`
/// (owner-loop §3.5.1): once recorded, a token proof must carry it. `exporter(dir)` is the connection's
/// exporter under the peer's announced name. The reply carries this end's proof under the same key, the
/// other direction, so the client authenticates the server too.
fn server_reply(
    session: &Session,
    leg: u32,
    peer: &Handshake,
    local: Handshake,
    exporter: impl Fn(Dir) -> anyhow::Result<[u8; 32]>,
) -> Result<(Handshake, Option<session::Token>), HandshakeFail> {
    // The reply echoes the name, so the client can check it was answered for the leg it dialled.
    let local = Handshake { path_id: peer.path_id, ..local };
    let theirs = exporter(Dir::ClientToServer)?;
    if let Some(token) = session.token().filter(|t| session::verify(session::Domain::Token, t, &theirs, &peer.rejoin_proof)) {
        if session.name_of(leg).is_some_and(|n| n != peer.path_id) {
            return Err(Refusal::PathMismatch.into());
        }
        let mine = session::proof(session::Domain::Token, &token, &exporter(Dir::ServerToClient)?);
        return Ok((Handshake { rejoin_proof: mine, ..local }, None));
    }
    let psk = session.psk().bytes();
    if !session::verify(session::Domain::Psk, psk, &theirs, &peer.rejoin_proof) {
        return Err(Refusal::BadProof.into());
    }
    let mine = session::proof(session::Domain::Psk, psk, &exporter(Dir::ServerToClient)?);
    let token = session.establish_with(session::fresh_token).map_err(|()| {
        session.supersede();
        Refusal::Superseded
    })?;
    Ok((Handshake { session_token: token, rejoin_proof: mine, ..local }, Some(token)))
}

/// What the client checks of the server's reply (ADR-0085 decision 3, ADR-0088): pure, so each branch is a
/// unit test. The server's proof is checked before anything is adopted: under the pre-shared key for a new
/// session, under the token for a later Handshake. Returns the token to adopt (a first reply) or `None`.
fn client_check(
    psk: &session::Psk,
    token: Option<session::Token>,
    path: u32,
    reply: &Handshake,
    exporter: impl Fn(Dir) -> anyhow::Result<[u8; 32]>,
) -> anyhow::Result<Option<session::Token>> {
    anyhow::ensure!(reply.path_id == path, "path {path}: the server answered for leg {}", reply.path_id);
    match token {
        None => {
            anyhow::ensure!(
                session::verify(session::Domain::Psk, psk.bytes(), &exporter(Dir::ServerToClient)?, &reply.rejoin_proof),
                "path {path}: the server does not prove the pre-shared key"
            );
            anyhow::ensure!(reply.session_token != [0; session::TOKEN_LEN], "path {path}: the server returned no session token");
            Ok(Some(reply.session_token))
        }
        Some(t) => {
            anyhow::ensure!(reply.session_token == [0; session::TOKEN_LEN], "path {path}: the server sent a token on a rejoin");
            anyhow::ensure!(
                session::verify(session::Domain::Token, &t, &exporter(Dir::ServerToClient)?, &reply.rejoin_proof),
                "path {path}: the server's proof does not verify"
            );
            Ok(None)
        }
    }
}

/// The server closed our new session's connection SUPERSEDED: it is ending the session it held and restarts
/// for us (ADR-0088).
#[derive(Debug)]
struct SupersededByUs;

impl std::fmt::Display for SupersededByUs {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("the server is replacing its previous session with ours")
    }
}

impl std::error::Error for SupersededByUs {}

/// The pause between dials while the server restarts for us.
const SUPERSEDED_REDIAL: Duration = Duration::from_secs(1);

/// How long a client dials again after SUPERSEDED: a resource bound, not a law. The server's restart takes its
/// exit flush (`END_ALL_WAIT`, under 4 s) and a bind; this leaves room for several of them.
const SUPERSEDED_BUDGET: Duration = Duration::from_secs(30);

/// The base of `start_rx_ns`: ns since this instant.
fn start_epoch() -> Instant {
    static E: OnceLock<Instant> = OnceLock::new();
    *E.get_or_init(crate::clock::now)
}

fn start_ns(t: Instant) -> u64 {
    t.saturating_duration_since(start_epoch()).as_nanos() as u64
}

/// The instant the attempt last heard a datagram from the peer, or `start` if it has heard none.
fn start_heard(ctr: &OwnerCounters, start: Instant) -> Instant {
    match ctr.start_rx_ns.load(Relaxed) {
        0 => start,
        ns => (start_epoch() + Duration::from_nanos(ns)).max(start),
    }
}

/// The end of the first phase on a dialling leg ([`dial_first`]).
enum Dialled {
    /// An attempt joined: the leg's first generation.
    Joined(OwnedConn, u16),
    /// The first attempt ended in an error the engine is waiting for (the caller answers it).
    Failed(anyhow::Error),
}

/// The dialling leg's first phase (ADR-0089 decision 2): attempts, one at a time, each [`connect_admitted`]
/// unchanged and raced against a silence release. An attempt starts at the previous one's start + T_a or at its
/// end, whichever is later. One that has heard no packet by its start + T_a is dropped (quinn closes it
/// implicitly); once something was heard (QUIC established, or a SUPERSEDED close read) the release no longer
/// applies and the attempt keeps main's bounds. The first attempt answers the engine once: `Some(size)` on a
/// join, `None` on a release, the error on any other end while the engine still waits (decision 5). Later
/// attempts, and a first one the engine no longer waits for (it moved on at `t_go`), answer nobody: a failure is
/// logged, with a warning at each power of two, and the leg dials again on the clock.
async fn dial_first(
    ep: &Endpoint,
    a: &OwnerArgs,
    peer: SocketAddr,
    reply: &mut Option<oneshot::Sender<anyhow::Result<Option<u16>>>>,
    once: bool,
) -> Dialled {
    let ctr = &a.view.ctr;
    let mut start = crate::clock::now();
    loop {
        let n = ctr.start_attempts.fetch_add(1, Relaxed) + 1;
        let heard: Heard = Arc::new(parking_lot::Mutex::new(start));
        ctr.start_rx_ns.store(0, Relaxed);
        ctr.start_listen.store(true, Relaxed);
        let released = {
            let attempt = connect_admitted(ep, a, peer, &heard);
            tokio::pin!(attempt);
            let release = tokio::time::sleep_until(tokio::time::Instant::from_std(Dialler::release_at(start, start)));
            tokio::pin!(release);
            // A runtime path's single attempt (`once`) has no silence release: it keeps main's bound, quinn's idle
            // timeout, so a peer unreachable for a few seconds still joins when it returns.
            let mut armed = !once;
            loop {
                tokio::select! {
                    biased;
                    r = &mut attempt => break Ok(r),
                    _ = &mut release, if armed => {
                        // QUIC established: the attempt keeps main's bounds. Otherwise it is released T_a after
                        // the last datagram it heard (T_a after its start if it heard none): only silence.
                        let due = Dialler::release_at(start, start_heard(ctr, start).max(*heard.lock()));
                        if *heard.lock() > start {
                            armed = false;
                        } else if crate::clock::now() >= due {
                            break Err(());
                        } else {
                            release.as_mut().reset(tokio::time::Instant::from_std(due));
                        }
                    }
                }
            }
        };
        match released {
            Ok(Ok((conn, size))) => return Dialled::Joined(conn, size),
            Ok(Err(e)) => {
                if n == 1 && reply.as_ref().is_some_and(|r| !r.is_closed()) {
                    return Dialled::Failed(e);
                }
                // A later attempt that reached the server and failed ends a start no leg has joined, with its own
                // error (a refusal, another key or symbol size): main fails fast with the same error.
                a.session.note_attempt_error(&e);
                if warn_pow2(n) {
                    warn!(path_id = a.path, %peer, attempt = n, "start attempt failed, dialling again: {e:#}");
                }
            }
            // Released for silence: the attempt future is dropped above.
            Err(()) => {}
        }
        if let Some(r) = reply.take() {
            let _ = r.send(Ok(None));
        }
        let next = start + REJOIN_T_A;
        if crate::clock::now() < next {
            tokio::time::sleep_until(tokio::time::Instant::from_std(next)).await;
        }
        start = crate::clock::now().max(next);
    }
}

/// [`connect`], dialled again while the server answers SUPERSEDED: it ends its old session and restarts, which
/// takes it off the port for a moment. Each redial is bounded by the QUIC handshake deadline (a closed port
/// answers nothing), and all of them by `SUPERSEDED_BUDGET`. The first dial is [`connect`] itself.
async fn connect_admitted(ep: &Endpoint, a: &OwnerArgs, peer: SocketAddr, heard: &Heard) -> anyhow::Result<(OwnedConn, u16)> {
    let mut r = connect(ep, a, peer, heard).await;
    let until = crate::clock::now() + SUPERSEDED_BUDGET;
    while r.as_ref().is_err_and(|e| e.is::<SupersededByUs>()) && crate::clock::now() < until {
        info!(path_id = a.path, %peer, "the server is replacing its previous session; dialling again");
        tokio::time::sleep(SUPERSEDED_REDIAL).await;
        r = match tokio::time::timeout(QUIC_HANDSHAKE_DEADLINE, connect(ep, a, peer, heard)).await {
            Ok(r) => r,
            Err(_) => Err(SupersededByUs.into()),
        };
    }
    r
}

/// One attempt. `heard` is touched when the QUIC handshake completes: from then on the silence release does not
/// apply. An attempt that fails after that is closed ABANDONED, unless the server closed it SUPERSEDED.
async fn connect(ep: &Endpoint, a: &OwnerArgs, peer: SocketAddr, heard: &Heard) -> anyhow::Result<(OwnedConn, u16)> {
    let connecting = ep.connect(peer, "raptorpath")?;
    let serial = a.view.ctrl_built.load(Relaxed);
    let raw = connecting.await?;
    touch(heard);
    let conn = OwnedConn::new(raw, a.path, a.view.clone());
    match client_join(&conn, a, peer, serial).await {
        Ok(size) => Ok((conn, size)),
        Err(e) => {
            if conn.closed_superseded() {
                return Err(SupersededByUs.into());
            }
            conn.close(CloseCode::Abandoned);
            Err(e)
        }
    }
}

/// The Handshake exchange of an attempt whose QUIC handshake is complete, and the join: the key comes from the
/// opener (the token, or the one PSK slot, held until the token is adopted), the server's reply is checked, the
/// symbol size is admitted against the session's, and the first generation is recorded.
async fn client_join(conn: &OwnedConn, a: &OwnerArgs, peer: SocketAddr, serial: u64) -> anyhow::Result<u16> {
    let (peer_hs, adopt, opener) = client_handshake(conn, a.path, a.symbol_size, &a.session).await?;
    if let Some(t) = adopt {
        a.session.adopt(t);
    }
    drop(opener);
    info!(path_id = a.path, %peer, local_symbol_size = a.symbol_size,
        peer_symbol_size = peer_hs.symbol_size, "connected and handshake complete");
    let size = check_peer_symbol_size(peer_hs.symbol_size)?;
    first_generation(a, serial, size)
}

/// The client's Handshake exchange on a dialled connection: the exporter-bound proof, keyed by the session token
/// when there is one (ADR-0085) and otherwise by the pre-shared key (a new session, ADR-0088), the key being taken
/// from [`Session::opener`], here and nowhere else; the server's reply is checked. Returns it, the token to adopt
/// (a first reply's) and the opener guard, which the caller holds until it has adopted.
async fn client_handshake(
    conn: &OwnedConn,
    path: PathId,
    symbol_size: u16,
    session: &Arc<Session>,
) -> anyhow::Result<(Handshake, Option<session::Token>, Option<session::OpenerGuard>)> {
    let mut local = local_handshake(path, symbol_size);
    let (token, guard) = match session.opener().await {
        session::Key::Token(t) => (Some(t), None),
        session::Key::Psk(g) => (None, Some(g)),
    };
    let psk = session.psk();
    let (domain, key) = token.as_ref().map_or((session::Domain::Psk, psk.bytes()), |t| (session::Domain::Token, &t[..]));
    local.rejoin_proof = session::proof(domain, key, &conn.export_keying_material(Dir::ClientToServer, path)?);
    let reply = conn.perform_handshake(&local).await?;
    let adopt = client_check(psk, token, path, &reply, |d| conn.export_keying_material(d, path))?;
    Ok((reply, adopt, guard))
}

/// The server's reply to a peer's Handshake on `conn` (the first accept and a rejoin share it): `server_reply`
/// with a failed exporter read counted as a bad proof. `established` receives the token a zero-proof Handshake
/// created, for the caller to forget if the reply never leaves.
fn reply_to(
    ctx: &RejoinCtx,
    conn: &OwnedConn,
    peer: &Handshake,
    established: &mut Option<session::Token>,
) -> Result<Handshake, Refusal> {
    let (reply, est) = server_reply(&ctx.session, ctx.path, peer, local_handshake(ctx.path, ctx.symbol_size), |d| {
        conn.export_keying_material(d, peer.path_id)
    })
    .map_err(|e| match e {
        HandshakeFail::Refused(r) => r,
        // The exporter failing is a refusal of this connection too.
        HandshakeFail::Failed(_) => Refusal::BadProof,
    })?;
    *established = est;
    Ok(reply)
}

/// The first generation is the leg's current one: its controller is the route probe's, the session's symbol
/// size is admitted (the first join establishes it, every later one must equal it), and the verified Handshake
/// read is an arrival (ADR-0085 item 6) that wakes the sender: for a leg that joins after the engine started
/// (ADR-0089) the wake is what brings it in, and before the engine installs its hooks it is a no-op.
fn first_generation(a: &OwnerArgs, serial: u64, size: u16) -> anyhow::Result<u16> {
    if let Err(established) = a.session.admit_size(size) {
        anyhow::bail!("path {} announces symbol size {size}, the peer's established size is {established}", a.path);
    }
    a.view.current_ctrl.store(serial, Relaxed);
    a.session.stamp(a.path, crate::net::now_us());
    a.session.revive(a.path);
    let t_ms = crate::net::start_ms(&a.session);
    crate::readout::start_line(&format!(
        "[START] join side={} leg={} attempts={} t_ms={t_ms}",
        if a.is_server { "s" } else { "c" },
        a.path,
        a.view.ctr.start_attempts.load(Relaxed)
    ));
    Ok(size)
}

async fn accept(ep: &Endpoint, a: &OwnerArgs) -> anyhow::Result<(OwnedConn, u16)> {
    let ctx = RejoinCtx::of(a);
    loop {
        let incoming = ep.accept().await.ok_or_else(|| anyhow::anyhow!("endpoint closed"))?;
        // Every failure of a candidate connection is a refusal of that connection: counted, closed REFUSED
        // where one exists, and the accept goes on. Only a closed endpoint ends it.
        let raw = match tokio::time::timeout(QUIC_HANDSHAKE_DEADLINE, incoming).await {
            Ok(Ok(raw)) => raw,
            Ok(Err(e)) => {
                refuse(&a.session, &a.view, a.path, format_args!("QUIC handshake failed: {e}"));
                continue;
            }
            Err(_) => {
                refuse(&a.session, &a.view, a.path, format_args!("QUIC handshake not completed within {QUIC_HANDSHAKE_DEADLINE:?}"));
                continue;
            }
        };
        let serial = a.view.ctrl_built.load(Relaxed);
        let conn = OwnedConn::new(raw, a.path, a.view.clone());
        let mut established = None;
        // The size this attempt established, if it was the session's first: undone with the token if the reply
        // never leaves.
        let mut set_size = None;
        let res = conn
            .accept_handshake(|peer| {
                let reply = reply_to(&ctx, &conn, peer, &mut established)?;
                // The symbol size is admitted at every join, against the session's (ADR-0089 decision 7).
                let first = ctx.session.size() == 0;
                ctx.session.admit_size(peer.symbol_size).map_err(|_| Refusal::SizeMismatch)?;
                set_size = first.then_some(peer.symbol_size);
                Ok(reply)
            })
            .await;
        match res {
            Ok(peer_hs) => {
                a.session.record_name(a.path, peer_hs.path_id);
                return accepted(conn, a, peer_hs, serial);
            }
            Err(fail) => {
                if let Some(t) = established {
                    a.session.forget(&t);
                }
                if let Some(size) = set_size {
                    a.session.unadmit_size(size);
                }
                close_failed(&a.session, &a.view, a.path, &conn, &fail);
            }
        }
    }
}

/// A refused connection: counted (session and leg), with one warning per power-of-two refusal so a flood of
/// strangers does not flood the log (D18).
fn refuse(session: &Session, view: &PathView, path: PathId, why: std::fmt::Arguments<'_>) {
    session.count_refusal();
    view.ctr.rj_refused.fetch_add(1, Relaxed);
    if warn_pow2(session.refused()) {
        warn!(path_id = path, refused = session.refused(), "handshake refused: {why}");
    }
}

/// Close a connection whose Handshake failed: SUPERSEDED for a key holder's new session (the server restarts
/// for it; not a refusal), otherwise [`refuse`]d and closed REFUSED (a refusal names its reason, any other
/// failure its error).
fn close_failed(session: &Session, view: &PathView, path: PathId, conn: &OwnedConn, fail: &HandshakeFail) {
    match fail {
        HandshakeFail::Refused(Refusal::Superseded) => {
            info!(path_id = path, remote = %conn.remote_address(), "a client proved the key for a new session: ending this one");
            conn.close(CloseCode::Superseded);
            return;
        }
        HandshakeFail::Refused(r) => refuse(session, view, path, format_args!("{r:?}")),
        HandshakeFail::Failed(e) => refuse(session, view, path, format_args!("{e:#}")),
    }
    conn.close(CloseCode::Refused);
}

fn accepted(conn: OwnedConn, a: &OwnerArgs, peer_hs: Handshake, serial: u64) -> anyhow::Result<(OwnedConn, u16)> {
    info!(path_id = a.path, remote = %conn.remote_address(), local_symbol_size = a.symbol_size,
        peer_symbol_size = peer_hs.symbol_size, "accepted with handshake");
    let size = check_peer_symbol_size(peer_hs.symbol_size)?;
    let size = first_generation(a, serial, size)?;
    Ok((conn, size))
}

struct Readers {
    msg_tx: mpsc::Sender<InboundBatch>,
    ctrl_tx: mpsc::Sender<(PathId, WireMessage)>,
    /// Threading Q2: the window sender's input channel — the TX-direction
    /// control datagrams of each poll (the client's acks) go there, as one
    /// batch, instead of to the receiver.
    sender_tx: mpsc::Sender<InboundBatch>,
}

/// Poll `f` once with the task's own context: `Some(output)` if it is ready
/// now, `None` otherwise (its waker is then registered, harmlessly).
pub(crate) async fn poll_once<F: Future>(f: F) -> Option<F::Output> {
    let mut f = std::pin::pin!(f);
    std::future::poll_fn(|cx| {
        Poll::Ready(match f.as_mut().poll(cx) {
            Poll::Ready(v) => Some(v),
            Poll::Pending => None,
        })
    })
    .await
}

type BoxFut<'a, T> = Pin<Box<dyn Future<Output = T> + Send + 'a>>;

/// Rate-limited warning: the 1st, 2nd, 4th, 8th, … occurrence (D18: no
/// per-datagram logging on a hot task).
fn warn_pow2(n: u64) -> bool {
    n.is_power_of_two()
}

// ───────────────────────────────────────────────────────────────────────────
// Rejoin (ADR-0085; docs/derivations/leg-rejoin-owner-loop.md)

/// T_a: the attempt period and the longest an attempt or a pending rejoin is kept without hearing a packet
/// (paper §5.12; declared by the coordinator under the owner's delegation).
pub const REJOIN_T_A: Duration = Duration::from_secs(2);

/// The most rejoin candidates one leg's server holds at once. A resource bound, not a law term: each candidate is
/// one quinn connection in its handshake, released T_a after its last packet. The honest dialler has one attempt
/// pending and starts the next in the tick that releases the last, so two of its attempts can be in flight at the
/// server, and each can reach it as two `Incoming`s with no proof yet (its Initial, and, if that Initial had not
/// arrived, the padded close-only Initial of its release): 2 × 2 = 4. An unverified `Incoming` never cancels a
/// candidate below the bound; at the bound the oldest gives way (`[RJ]` `displaced`).
pub const REJOIN_CANDIDATES_MAX: usize = 4;

/// g: the floor of the rejoin handshake's initial RTT, RFC 9002 §6.1.2 kGranularity (paper §5.12).
pub const RTT0_FLOOR: Duration = Duration::from_millis(1);
/// R₀: its ceiling and its value with no measured RTT, RFC 9002 §6.2.2 kInitialRtt (quinn's default; paper §5.12).
pub const RTT0_COLD: Duration = Duration::from_millis(333);

/// Builds the leg's own quinn transport config for one rejoin connection (`QuicTransport::rejoin_transport`).
pub(crate) type TransportFn = Arc<dyn Fn() -> quinn::TransportConfig + Send + Sync>;

/// The rejoin handshake's initial RTT from the leg's last smoothed RTT (paper §5.12,
/// `leg-rejoin-owner-loop.md` §3.9):
///
///   rtt0 = clamp(srtt, g, R₀),   R₀ when no srtt was published
///
/// so the handshake's first probe timeout is 3·rtt0 instead of quinn's cold 1 s. Counts the clamp's binds.
fn rejoin_rtt0(srtt: Option<Duration>, ctr: &OwnerCounters) -> Duration {
    let Some(srtt) = srtt else {
        ctr.rj_rtt0_cold.fetch_add(1, Relaxed);
        return RTT0_COLD;
    };
    if srtt < RTT0_FLOOR {
        ctr.rj_rtt0_lo.fetch_add(1, Relaxed);
    }
    if srtt >= RTT0_COLD {
        ctr.rj_rtt0_hi.fetch_add(1, Relaxed);
    }
    srtt.clamp(RTT0_FLOOR, RTT0_COLD)
}

/// The leg's own quinn configs, kept for its rejoin connections: the client's (the dialling end) or the server's
/// (the accepting end), each given a fresh transport config with the leg's `initial_rtt` per attempt or candidate.
pub(crate) struct RejoinCfg {
    pub transport: TransportFn,
    pub client: Option<ClientConfig>,
    pub server: Option<ServerConfig>,
}

impl RejoinCfg {
    fn transport(&self, rtt0: Duration) -> Arc<quinn::TransportConfig> {
        let mut t = (self.transport)();
        t.initial_rtt(rtt0);
        Arc::new(t)
    }

    /// The client config for an attempt. A clone of the leg's own, so under the sim it draws its initial
    /// connection id from the same seeded stream as a dial on the endpoint's default config.
    pub(crate) fn client(&self, rtt0: Duration) -> Option<ClientConfig> {
        let mut c = self.client.clone()?;
        c.transport_config(self.transport(rtt0));
        Some(c)
    }

    pub(crate) fn server(&self, rtt0: Duration) -> Option<Arc<ServerConfig>> {
        let mut c = self.server.clone()?;
        c.transport_config(self.transport(rtt0));
        Some(Arc::new(c))
    }
}

/// The rejoin handshake's start, for its gauges: its rtt0 and its clock.
struct HsClock {
    rtt0: Duration,
    start: Instant,
}

impl HsClock {
    fn start(ctx: &RejoinCtx) -> Self {
        let rtt0 = rejoin_rtt0(ctx.view.rejoin_srtt(), &ctx.view.ctr);
        ctx.view.ctr.rj_hs_rtt0_us.store(rtt0.as_micros() as u64, Relaxed);
        Self { rtt0, start: crate::clock::now() }
    }

    /// The QUIC handshake completed: its time is recorded and logged.
    fn established(&self, ctx: &RejoinCtx) {
        let us = crate::clock::now().saturating_duration_since(self.start).as_micros() as u64;
        let c = &ctx.view.ctr;
        c.rj_hs_us.store(us, Relaxed);
        c.rj_hs_max_us.fetch_max(us, Relaxed);
        info!(path = ctx.path, server = ctx.is_server, hs_us = us, rtt0_us = self.rtt0.as_micros() as u64, "rejoin QUIC handshake");
    }
}

/// A rejoin connection that completed both proofs and waits to become the current generation.
struct Joined {
    conn: OwnedConn,
    /// The route-probe serial of its congestion controller.
    serial: u64,
}

enum RejoinFail {
    /// A failed check at the server: the connection was closed REFUSED.
    Refused,
    /// Any other end of the attempt or pending rejoin (a close, a timeout, a bad proof at the client).
    Lost(String),
}

/// The last packet heard on a pending attempt or rejoin (r_j / r_p, owner-loop §3.4): read by the owner's
/// deadline, written by the future at each step it can see.
type Heard = Arc<parking_lot::Mutex<Instant>>;

fn touch(h: &Heard) {
    *h.lock() = crate::clock::now();
}

/// A rejoin connection that is not (yet) a generation: if its future is dropped (abandoned at the deadline,
/// displaced, or the session ends) it is closed with `code`, and its datagram bytes are counted (`rj_tx`).
struct ConnGuard {
    conn: Option<OwnedConn>,
    code: CloseCode,
    is_server: bool,
    path: PathId,
    view: Arc<PathView>,
}

impl ConnGuard {
    fn new(conn: OwnedConn, code: CloseCode, ctx: &RejoinCtx) -> Self {
        Self { conn: Some(conn), code, is_server: ctx.is_server, path: ctx.path, view: ctx.view.clone() }
    }

    fn count_bytes(&self, c: &OwnedConn) {
        let b = c.stats().udp_tx.bytes;
        self.view.ctr.rj_bytes.fetch_add(b, Relaxed);
    }

    fn conn(&self) -> &OwnedConn {
        self.conn.as_ref().expect("held until released")
    }

    /// The connection becomes a generation: nothing to close, and its handshake bytes are counted.
    fn release(mut self) -> OwnedConn {
        let c = self.conn.take().expect("held until released");
        self.count_bytes(&c);
        c
    }
}

impl Drop for ConnGuard {
    fn drop(&mut self) {
        if let Some(c) = self.conn.take() {
            self.count_bytes(&c);
            c.close(self.code);
        }
    }
}

/// The dialler's clock (owner-loop §3.4, pure so it is a unit test): attempts start every `T_a` while the leg is
/// dead, one at a time, the first at the death; an attempt is released `T_a` after the last packet heard.
#[derive(Clone, Copy, Debug)]
struct Dialler {
    dead: bool,
    next: Instant,
}

impl Dialler {
    fn new(now: Instant) -> Self {
        Self { dead: false, next: now }
    }

    /// The engine's level or the owner's own read of a death-class loss. The edge to dead starts the schedule.
    fn set_dead(&mut self, dead: bool, now: Instant) {
        if dead && !self.dead {
            self.next = now;
        }
        self.dead = dead;
    }

    /// Whether an attempt starts now: dead, none pending, the session not ended, and the period elapsed.
    fn start_due(&self, now: Instant, pending: bool, ended: bool) -> bool {
        self.dead && !pending && !ended && now >= self.next
    }

    fn started(&mut self, now: Instant) {
        self.next = now + REJOIN_T_A;
    }

    /// When the pending attempt or rejoin (started at `start`, last packet heard at `heard`) is released.
    fn release_at(start: Instant, heard: Instant) -> Instant {
        start.max(heard) + REJOIN_T_A
    }

    /// The owner's next wake for the rejoin clock: the pending release, or the next start while dead.
    fn wake(&self, pending: Option<(Instant, Instant)>, ended: bool) -> Option<Instant> {
        match pending {
            Some((start, heard)) => Some(Self::release_at(start, heard)),
            None if self.dead && !ended => Some(self.next),
            None => None,
        }
    }
}

/// What the rejoin futures need of the owner.
#[derive(Clone)]
struct RejoinCtx {
    path: PathId,
    is_server: bool,
    symbol_size: u16,
    view: Arc<PathView>,
    session: Arc<Session>,
    cfg: Arc<RejoinCfg>,
    /// The leg's session has ended (server): a candidate can only supersede it, never rejoin it.
    over: bool,
}

impl RejoinCtx {
    fn of(a: &OwnerArgs) -> Self {
        Self {
            path: a.path,
            is_server: a.is_server,
            symbol_size: a.symbol_size,
            view: a.view.clone(),
            session: a.session.clone(),
            cfg: a.rejoin.clone(),
            over: false,
        }
    }
}

type RejoinFut = BoxFut<'static, Result<Joined, RejoinFail>>;
type AcceptFut<'a> = BoxFut<'a, Option<quinn::Incoming>>;

/// What the side arm resolved with.
enum Side {
    Uni(Result<Option<WireMessage>, ()>),
    /// The candidate at this index (of `Rejoin::pend`) resolved.
    Rejoin(usize, Result<Joined, RejoinFail>),
    Incoming(Option<quinn::Incoming>),
}

/// The side arm's future: polls the current generation's uni read, then the pending rejoin candidates oldest
/// first, then the server's accept, in this fixed order and with no draw of its own (owner-loop §3.2). Before a second dialler
/// exists only `uni` (and on the server a `Pending` accept) is there, so the arm is main's. (Polling each
/// future per pass, not per waker: the engine bans hand-rolled wakers, `q2_one_task_per_loop_no_multiplexer`.)
async fn side_poll(
    uni: &mut Option<BoxFut<'static, Result<Option<WireMessage>, ()>>>,
    rejoin: &mut VecDeque<Pending>,
    accept: &mut Option<AcceptFut<'_>>,
) -> Side {
    std::future::poll_fn(|cx| {
        if let Some(f) = uni.as_mut() {
            if let Poll::Ready(r) = f.as_mut().poll(cx) {
                return Poll::Ready(Side::Uni(r));
            }
        }
        for (i, p) in rejoin.iter_mut().enumerate() {
            if let Poll::Ready(r) = p.fut.as_mut().poll(cx) {
                return Poll::Ready(Side::Rejoin(i, r));
            }
        }
        if let Some(f) = accept.as_mut() {
            if let Poll::Ready(r) = f.as_mut().poll(cx) {
                return Poll::Ready(Side::Incoming(r));
            }
        }
        Poll::Pending
    })
    .await
}

/// The server's pending rejoin: take the `Incoming`, run the QUIC handshake, read the client's Handshake and
/// verify it (version, `path_id`, symbol size, proof: `server_reply`), write ours. A failed check closes
/// REFUSED and counts it; the current generation and the leg's liveness are untouched.
async fn server_rejoin(incoming: quinn::Incoming, ctx: RejoinCtx, heard: Heard) -> Result<Joined, RejoinFail> {
    let hs = HsClock::start(&ctx);
    let cfg = ctx.cfg.server(hs.rtt0).ok_or_else(|| RejoinFail::Lost("no server config".into()))?;
    let connecting = incoming.accept_with(cfg).map_err(|e| RejoinFail::Lost(e.to_string()))?;
    let serial = ctx.view.ctrl_built.load(Relaxed);
    let raw = connecting.await.map_err(|e| RejoinFail::Lost(e.to_string()))?;
    hs.established(&ctx);
    touch(&heard);
    let guard = ConnGuard::new(OwnedConn::new(raw, ctx.path, ctx.view.clone()), CloseCode::Replaced, &ctx);
    let conn = guard.conn();
    let res = conn
        .accept_handshake(|peer| {
            // A rejoin never establishes: the session exists, so a key holder's new session supersedes it
            // (an `Err` here, whatever its symbol size).
            let reply = reply_to(&ctx, conn, peer, &mut None)?;
            if ctx.over {
                return Err(Refusal::SessionOver);
            }
            if peer.symbol_size != ctx.session.size() {
                return Err(Refusal::SizeMismatch);
            }
            Ok(reply)
        })
        .await;
    match res {
        Ok(_) => {
            touch(&heard);
            Ok(Joined { conn: guard.release(), serial })
        }
        // Any failure of the candidate (a refusal, a garbled or missing Handshake, the read deadline) is a
        // refusal of that connection: counted, closed REFUSED; the leg is untouched.
        Err(fail) => {
            close_failed(&ctx.session, &ctx.view, ctx.path, conn, &fail);
            guard.release();
            Err(RejoinFail::Refused)
        }
    }
}

/// The client's attempt: dial the leg's server address on the leg's own endpoint, prove the session
/// (exporter-bound, the commit-4 rule), check the server's proof and the symbol size. The connection is a
/// candidate only: until the swap the leg's current generation is untouched.
async fn client_rejoin(
    ep: Endpoint,
    peer: SocketAddr,
    ctx: RejoinCtx,
    heard: Heard,
) -> Result<Joined, RejoinFail> {
    let lost = |e: &dyn std::fmt::Display| RejoinFail::Lost(e.to_string());
    ctx.session.token().ok_or_else(|| lost(&"no session token"))?;
    let hs = HsClock::start(&ctx);
    let cfg = ctx.cfg.client(hs.rtt0).ok_or_else(|| lost(&"no client config"))?;
    let connecting = ep.connect_with(cfg, peer, "raptorpath").map_err(|e| lost(&e))?;
    let serial = ctx.view.ctrl_built.load(Relaxed);
    let raw = connecting.await.map_err(|e| lost(&e))?;
    hs.established(&ctx);
    touch(&heard);
    let guard = ConnGuard::new(OwnedConn::new(raw, ctx.path, ctx.view.clone()), CloseCode::Abandoned, &ctx);
    let conn = guard.conn();
    // The session has its token, so the opener hands it back at once and takes no slot.
    let (reply, _, _) = client_handshake(conn, ctx.path, ctx.symbol_size, &ctx.session).await.map_err(|e| lost(&e))?;
    if reply.symbol_size != ctx.session.size() {
        return Err(lost(&"the server announces another symbol size"));
    }
    touch(&heard);
    Ok(Joined { conn: guard.release(), serial })
}

/// One pending attempt (client) or rejoin candidate (server): its future, when it started, the last packet it heard.
struct Pending {
    fut: RejoinFut,
    start: Instant,
    heard: Heard,
}

impl Pending {
    fn release_at(&self) -> Instant {
        Dialler::release_at(self.start, *self.heard.lock())
    }
}

/// The leg's pending attempt (the client's, one at a time) or rejoin candidates (the server's, at most
/// `REJOIN_CANDIDATES_MAX`, oldest first), each on its own clock, and the dialler's clock that starts attempts.
struct Rejoin {
    pend: VecDeque<Pending>,
    dialler: Dialler,
}

impl Rejoin {
    fn new(now: Instant) -> Self {
        Self { pend: VecDeque::new(), dialler: Dialler::new(now) }
    }

    /// A new attempt or candidate starts at `now`, with a fresh heard stamp of its own for its future to touch.
    fn push(&mut self, now: Instant, ctr: &OwnerCounters, fut: impl FnOnce(Heard) -> RejoinFut) {
        let heard = Arc::new(parking_lot::Mutex::new(now));
        self.pend.push_back(Pending { fut: fut(heard.clone()), start: now, heard });
        ctr.rj_cands_max.fetch_max(self.pend.len() as u64, Relaxed);
    }

    /// The rejoin clock, once per owner pass. Counts a death the owner took, releases a pending attempt T_a after
    /// the last packet heard, and (the dialling end) starts the next attempt when due. Returns the next wake the
    /// clock needs, if any. Nothing here reads the clock before a death: it is touched only while the leg is dead
    /// or a rejoin is pending (the release binary's polls are main's until then).
    #[allow(clippy::too_many_arguments)]
    fn tick(
        &mut self,
        a: &OwnerArgs,
        level: &mut LegLevel,
        ctr: &OwnerCounters,
        ep: &Endpoint,
        dial_peer: Option<SocketAddr>,
        rctx: &RejoinCtx,
        ended: bool,
    ) -> Option<Instant> {
        if level.rise() {
            ctr.rj_deaths.fetch_add(1, Relaxed);
            rctx.view.latch_srtt();
        }
        let dead = level.dead();
        if !a.is_server && dead != self.dialler.dead {
            self.dialler.set_dead(dead, crate::clock::now());
        }
        if dead || !self.pend.is_empty() {
            let now_c = crate::clock::now();
            // Released: T_a after the last packet each one heard (an attempt's connection, if it reached 1-RTT,
            // closes ABANDONED; a server candidate's, REPLACED).
            let before = self.pend.len();
            self.pend.retain(|p| now_c < p.release_at());
            let released = (before - self.pend.len()) as u64;
            if released > 0 {
                ctr.rj_abandoned.fetch_add(released, Relaxed);
            }
            if !a.is_server && dial_peer.is_some() && self.dialler.start_due(now_c, !self.pend.is_empty(), ended) {
                self.dialler.started(now_c);
                ctr.rj_attempts.fetch_add(1, Relaxed);
                // Whatever bytes the attempt's Initial costs: at least one padded datagram.
                ctr.rj_bytes.fetch_add(1200, Relaxed);
                let peer = dial_peer.expect("checked");
                self.push(now_c, ctr, |heard| Box::pin(client_rejoin(ep.clone(), peer, rctx.clone(), heard)));
            }
        }
        if a.is_server {
            self.pend.iter().map(Pending::release_at).min()
        } else {
            self.dialler.wake(self.pend.front().map(|p| (p.start, *p.heard.lock())), ended || dial_peer.is_none())
        }
    }
}

/// The leg's dead level as the owner holds it: the engine's level (`IoCmd::Liveness`) and the owner's own read
/// of a death-class loss are separate inputs, so neither can overwrite the other. Dead is either; the engine's
/// level clears with its own message, the owner's read only at the swap that replaces the lost generation.
///
/// A swap off a dead leg issues the engine's revive, which the engine processes later. A `dead` the report task
/// read in between carries the new generation's tag but is the pre-revive reading: `revive_pending` ignores it
/// until the engine's own `false` for the leg arrives (the report task sends one after every swap, as soon as it
/// reads the leg active). A real death of the new connection still reaches the owner by its own read (`lost`),
/// which does not pass through here.
#[derive(Default)]
struct LegLevel {
    engine_dead: bool,
    own_lost: bool,
    revive_pending: bool,
    /// The combined level at the last `rise` call.
    seen: bool,
}

impl LegLevel {
    fn dead(&self) -> bool {
        self.engine_dead || self.own_lost
    }

    /// The engine's level, tagged with the generation it was read at (`cur` is the owner's). A dead level older
    /// than the current generation describes a connection already replaced: ignored.
    fn engine(&mut self, dead: bool, tag: u64, cur: u64) {
        if dead && (tag < cur || self.revive_pending) {
            return;
        }
        if !dead {
            self.revive_pending = false;
        }
        self.engine_dead = dead;
    }

    /// The owner read a death-class loss of its own generation.
    fn lost(&mut self) {
        self.own_lost = true;
    }

    /// The swap: the new generation is live under both readings. Off a dead leg the engine's revive is pending.
    fn swap(&mut self) {
        self.revive_pending |= self.dead();
        self.engine_dead = false;
        self.own_lost = false;
    }

    /// Whether the combined level rose since the last call: a death, counted once however it was learnt.
    fn rise(&mut self) -> bool {
        let d = self.dead();
        let rose = d && !self.seen;
        self.seen = d;
        rose
    }
}

/// The owner's reading of its own generation's loss: a death-class loss makes the leg dead (its dialler
/// starts attempts); PATH_REMOVED and SESSION_END end it.
fn note_lost(view: &PathView, level: &mut LegLevel, ended: &mut bool) {
    let lost = view.conn_lost();
    if let Some(r) = &lost {
        if matches!(r.kind, LostKind::Closed(CloseCode::Dead)) && !level.own_lost {
            view.ctr.rj_dead_rx.fetch_add(1, Relaxed);
        }
    }
    match lost.map(|r| r.kind.class()) {
        Some(LossClass::Death) => level.lost(),
        Some(LossClass::Ended) => *ended = true,
        _ => {}
    }
}

/// The swap onto a joined connection (owner-loop §4), after the caller dropped the old generation's streams and
/// uni read: the old connection's received-unread datagrams are drained into the batches, its counters folded
/// into the bases, it is closed REPLACED, and the new one is the current generation (published).
#[allow(clippy::too_many_arguments)]
async fn swap_generation(
    a: &OwnerArgs,
    view: &PathView,
    j: Joined,
    conn: &mut Arc<OwnedConn>,
    gen: &mut u64,
    bases: &mut Bases,
    out: &mut Outbox,
    level: &mut LegLevel,
    mirror: &mut super::drop_log::DropMirror,
) {
    let (path, ctr) = (a.path, &view.ctr);
    // Its received-unread datagrams crossed the leg: valid arrivals, drained into the
    // batches (those that do not fit are counted, never silently lost).
    while let Some(Ok(d)) = poll_once(conn.read_datagram()).await {
        if out.len() < INBOUND_BATCH_MAX {
            out.push(view, a.dg_audit, path, d);
            ctr.gen_drained.fetch_add(1, Relaxed);
        } else {
            ctr.gen_unread_dropped.fetch_add(1, Relaxed);
        }
    }
    // Fold its counters into the bases; what it was handed and never sent is a discard.
    let s = conn.stats();
    bases.fold(&s);
    // The drop log: what the old queue still held is closed with it, never sent.
    mirror.close_generation(&view.drops, s.frame_tx.datagram);
    let unsent = bases.unsent(view.hoff.handed.load(Relaxed), view.hoff.quinn_discards.load(Relaxed));
    if unsent > 0 {
        view.hoff.quinn_discards.fetch_add(unsent, Relaxed);
    }
    conn.close(CloseCode::Replaced);
    *conn = Arc::new(j.conn);
    *gen += 1;
    view.begin_generation(*gen, j.serial);
    // A verified Handshake read is an arrival; after a death it also wakes the sender.
    a.session.stamp(path, crate::net::now_us());
    if level.dead() {
        a.session.revive(path);
    } else {
        ctr.swap_live.fetch_add(1, Relaxed);
    }
    level.swap();
    ctr.swaps.fetch_add(1, Relaxed);
    info!(path_id = path, gen = *gen, "rejoin: the leg is on a new connection");
    publish(conn, view, bases, true);
}

/// The owner's steady state: one loop around one `select!`.
async fn serve(
    mut a: OwnerArgs,
    first: OwnedConn,
    ep: Endpoint,
    dial_peer: Option<SocketAddr>,
    early_readers: Option<Readers>,
    first_level: Option<(bool, u64)>,
) -> (Option<oneshot::Sender<()>>, bool) {
    let path = a.path;
    let view = a.view.clone();
    let ctr = &view.ctr;
    let mut end_ack: Option<oneshot::Sender<()>> = None;
    let mut cmds: Vec<IoCmd> = Vec::with_capacity(IO_CHANNEL_DEPTH);
    let mut readers: Option<Readers> = None;
    if let Some(r) = early_readers {
        view.readers_started.store(true, Relaxed);
        readers = Some(r);
    }
    let mut reader_dead = false;
    // The connection generation this owner serves (0 until the first swap), and the counters of the earlier
    // ones. The futures that read the connection own an `Arc`, so a swap drops them and replaces `conn`.
    let mut conn: Arc<OwnedConn> = Arc::new(first);
    let mut gen = 0u64;
    let mut bases = Bases::default();
    // Rejoin state (owner-loop §3.1): the leg is dead by the engine's level or by this owner's own read of a
    // death-class loss (`LegLevel`); `ended` a PATH_REMOVED / SESSION_END read (no death, no attempt, no accept).
    let mut level = LegLevel::default();
    // The first generation is a swap for the engine's level of the leg (ADR-0089): a leg that joined after the
    // engine started was told dead while it was unjoined, so the dead reads still in flight for generation 0 must
    // not read as the new connection's death. With no level told (every row whose legs all joined before the
    // engine) it is the default, as before.
    // A leg that joined after the engine started is told dead at gen 0 even if no level reached phase 2.
    let first_level = first_level.or_else(|| a.session.is_late(a.path).then_some((true, 0)));
    if let Some((dead, tag)) = first_level {
        level.engine(dead, tag, 0);
        level.swap();
    }
    // The current generation's connection is lost: quinn never drains its datagram queue, so the republish rule
    // must not read that queue as unsent data.
    let mut gen_lost = false;
    let mut ended = false;
    let mut ended_reported = false;
    // The client's pending attempt, or the server's pending rejoin, and the clock that starts and releases it.
    let mut rj = Rejoin::new(crate::clock::now());
    // The server's `accept` (polled in the side arm; `Pending` with no side effect until a second dialler).
    let mut accept_fut: Option<AcceptFut<'_>> = a.is_server.then(|| Box::pin(ep.accept()) as AcceptFut<'_>);
    let rctx = RejoinCtx::of(&a);
    // How the owner ends the connection: `IoCmd::Close` is a path removal; the
    // command channel closing is the session's end (`leg-rejoin-owner-loop.md` §3.1).
    let mut end_code = CloseCode::PathRemoved;
    let mut out = Outbox::new(&view);
    let mut ctrl_pending: Option<(PathId, WireMessage)> = None;
    let mut uni: Option<BoxFut<'static, Result<Option<WireMessage>, ()>>> = None;
    let mut uni_dead = false;
    let mut streams: VecDeque<(Bytes, oneshot::Sender<anyhow::Result<()>>)> = VecDeque::new();
    let mut stream_fut: Option<BoxFut<'static, anyhow::Result<()>>> = None;
    let mut stream_reply: Option<oneshot::Sender<anyhow::Result<()>>> = None;
    // The L0 shim's per-path FIFO release queue (release µs on the shim's
    // clock, datagram) — it lives here so its delayed sends are the owner's.
    let mut shim_q: VecDeque<(u64, Bytes, u64)> = VecDeque::new();
    // The replay of quinn's datagram send queue (the local-drop log, paper
    // §11.3): every hand-off below goes through it.
    let mut mirror = super::drop_log::DropMirror::default();
    let cap = crate::transport::quic::datagram_send_cap();
    let far = tokio::time::Instant::now() + Duration::from_secs(86_400);
    let shim_sleep = tokio::time::sleep_until(far);
    tokio::pin!(shim_sleep);
    // The deadline `shim_sleep` is set to (shim release or republish, whichever is earlier).
    let mut armed_dl: Option<tokio::time::Instant> = None;
    // The view refresh is driven by activity only (no timer: an idle owner
    // never wakes for it), rate-limited by snapshot age.
    let mut last_full = crate::clock::now();
    let mut last_drain: Option<Instant> = None;
    let mut dirty = false;
    // The hand-off gate's republish timer (paper §6.8): while the owner holds
    // unsent data (what it handed to quinn exceeds quinn's `tx` at its last
    // publish) it republishes every `VIEW_REFRESH`, so a closed gate reopens
    // without inbound traffic. An idle owner never wakes.
    // It shares the shim's timer arm (below): a further `select!` branch would
    // change tokio's seeded start draw, and with it every sim trace, arm off
    // (`docs/derivations/sim-engine.md`).
    let mut republish: Option<(Instant, tokio::time::Instant)> = None;
    // The republish timer fired in this loop pass (for the idle-wake gauge).
    let mut timer_fired = false;
    publish(&conn, &view, &bases, true);

    loop {
        view.owner_thread.store(thread_token(), Relaxed);
        if readers.is_some() && !uni_dead && uni.is_none() && ctrl_pending.is_none() {
            let c = conn.clone();
            uni = Some(Box::pin(async move { c.read_uni().await }));
        }
        if stream_fut.is_none() {
            if let Some((data, reply)) = streams.pop_front() {
                let c = conn.clone();
                stream_fut = Some(Box::pin(async move {
                    tokio::time::timeout(CONTROL_SEND_TIMEOUT, c.write_uni(data))
                        .await
                        .map_err(|_| anyhow::anyhow!("control stream send timed out (stream credit?)"))?
                }));
                stream_reply = Some(reply);
            }
        }
        // One timer arm for the shim's next release, the republish timer and the rejoin clock (owner-loop
        // §3.3); the rejoin clock is armed only while a rejoin is pending or the dialler waits to start one,
        // so before a death the timer is main's.
        let rejoin_dl = rj.tick(&a, &mut level, ctr, &ep, dial_peer, &rctx, ended).map(tokio::time::Instant::from_std);
        let want_dl = owner_timer_deadline(a.shim.as_ref(), shim_q.front().map(|&(rel, _, _)| rel), republish.map(|(_, dl)| dl), rejoin_dl);
        if let Some(d) = want_dl {
            if armed_dl != Some(d) {
                shim_sleep.as_mut().reset(d);
                armed_dl = Some(d);
            }
        }
        let reading = readers.is_some() && !reader_dead && out.is_empty();
        let mut close = false;
        // `[HOFF]` ℓ̂_o: the data-drain arm's work (start stamp, real clock).
        let mut t_work: Option<Instant> = None;
        tokio::select! {
            n = a.cmd_rx.recv_many(&mut cmds, IO_CHANNEL_DEPTH) => {
                if n == 0 {
                    end_code = CloseCode::SessionEnd;
                    break; // every producer handle is gone
                }
                ctr.drains.fetch_add(1, Relaxed);
                t_work = Some(crate::clock::now());
                if let (Some(t), true) = (t_work, view.hoff.gauge) {
                    // `[HOFF]` own_gap_max: the longest interval between drains.
                    view.hoff.own_gap_max_us.fetch_max(own_gap_us(last_drain, t), Relaxed);
                    last_drain = Some(t);
                }
                if a.deep {
                    ctr.cmdq.record((n + a.cmd_rx.len()) as u64);
                }
                let sec = section_begin(a.gauge);
                let dsec = deep_begin(a.deep);
                for cmd in cmds.drain(..) {
                    match cmd {
                        IoCmd::Send { lane, mut dgrams, tags } => {
                            let n = dgrams.len() as u64;
                            match lane {
                                Lane::Data => {
                                    ctr.tx_batches.fetch_add(1, Relaxed);
                                    ctr.tx_dgrams.fetch_add(n, Relaxed);
                                }
                                Lane::Ctrl => {
                                    ctr.ctrl_batches.fetch_add(1, Relaxed);
                                    ctr.ctrl_dgrams.fetch_add(n, Relaxed);
                                }
                            }
                            for (i, b) in dgrams.drain(..).enumerate() {
                                if lane == Lane::Ctrl && !a.is_server && test_drop_window_start(&b) {
                                    continue;
                                }
                                let tag = tags.get(i).copied().unwrap_or(super::drop_log::NO_SEQ);
                                send_one(&conn, &a, &mut shim_q, &mut mirror, cap, b, tag);
                            }
                            view.recycle(dgrams, tags);
                            dirty = true;
                        }
                        IoCmd::Stream { data, reply } => streams.push_back((data, reply)),
                        IoCmd::StartReaders { msg_tx, ctrl_tx, sender_tx } => {
                            view.readers_started.store(true, Relaxed);
                            readers = Some(Readers { msg_tx, ctrl_tx, sender_tx });
                            reader_dead = false;
                        }
                        IoCmd::Connect { reply, .. } => {
                            let _ = reply.send(Err(anyhow::anyhow!("path {path} is already connected")));
                        }
                        IoCmd::Accept { reply } => {
                            let _ = reply.send(Err(anyhow::anyhow!("path {path} is already connected")));
                        }
                        IoCmd::Close => close = true,
                        IoCmd::EndSession { ack } => {
                            end_code = CloseCode::SessionEnd;
                            end_ack = Some(ack);
                            close = true;
                        }
                        IoCmd::Liveness { dead: d, gen: tag } => {
                            let was = level.dead();
                            level.engine(d, tag, gen);
                            // The accepting end's verdict crosses to the dialler (paper §5.12): it closes the
                            // generation it judged dead. A one-way outage leaves the dialler hearing this end,
                            // so without the close its own verdict would wait H of the silence this end starts.
                            if a.is_server && !was && level.dead() && !conn.is_closed() {
                                info!(path_id = path, gen, "leg dead: closing the generation (DEAD)");
                                conn.close(CloseCode::Dead);
                                view.ctr.rj_dead_tx.fetch_add(1, Relaxed);
                            }
                        }
                    }
                }
                section_end(ctr, sec);
                deep_end(&ctr.k_send, dsec);
            }
            r = conn.read_datagram(), if reading => {
                match r {
                    Ok(d) => {
                        let sec = section_begin(a.gauge);
                        let dsec = deep_begin(a.deep);
                        out.push(&view, a.dg_audit, path, d);
                        // What quinn already buffered, in this poll, up to
                        // INBOUND_BATCH_MAX (the cap's binds are counted).
                        loop {
                            if out.len() >= INBOUND_BATCH_MAX {
                                ctr.rx_capped.fetch_add(1, Relaxed);
                                break;
                            }
                            match poll_once(conn.read_datagram()).await {
                                Some(Ok(d)) => out.push(&view, a.dg_audit, path, d),
                                Some(Err(e)) => {
                                    info!(path_id = path, ?e, "datagram receive ended");
                                    view.set_conn_lost(gen, &e, &a.lost);
                                    gen_lost = true;
                                    note_lost(&view, &mut level, &mut ended);
                                    reader_dead = true;
                                    break;
                                }
                                None => break,
                            }
                        }
                        section_end(ctr, sec);
                        deep_end(&ctr.k_read, dsec);
                        dirty = true;
                        out.forward(&mut readers, &view, a.deep);
                    }
                    Err(e) => {
                        info!(path_id = path, ?e, "datagram receive ended");
                        view.set_conn_lost(gen, &e, &a.lost);
                        gen_lost = true;
                        note_lost(&view, &mut level, &mut ended);
                        reader_dead = true;
                    }
                }
            }
            p = reserve_owned(readers.as_ref().map(|r| &r.sender_tx)), if !out.tx.is_empty() => {
                out.send_acks(p, &view);
            }
            p = reserve_owned(readers.as_ref().map(|r| &r.msg_tx)), if !out.rx.is_empty() => {
                out.send_rx(p, &view, &mut readers);
            }
            side = side_poll(&mut uni, &mut rj.pend, &mut accept_fut), if uni.is_some() || !rj.pend.is_empty() || accept_fut.is_some() => {
                match side {
                    Side::Uni(r) => {
                        uni = None;
                        match r {
                            Ok(Some(m)) => ctrl_pending = Some((path, m)),
                            Ok(None) => {}
                            Err(()) => uni_dead = true,
                        }
                    }
                    Side::Incoming(inc) => {
                        // Re-arm the accept, then take the connection as a rejoin candidate next to any pending
                        // ones: an Incoming proves nothing yet (a released attempt's close-only Initial is one), so
                        // it never cancels a candidate below the bound; the first to pass both proofs swaps in.
                        accept_fut = Some(Box::pin(ep.accept()));
                        if let Some(incoming) = inc {
                            ctr.incomings.fetch_add(1, Relaxed);
                            if rj.pend.len() >= REJOIN_CANDIDATES_MAX {
                                // At the bound the oldest gives way (its guard closes it REPLACED).
                                rj.pend.pop_front();
                                ctr.rj_displaced.fetch_add(1, Relaxed);
                            }
                            // After the session's end a candidate is still read, but only a key holder's new
                            // session comes of it (it supersedes the ended one, ADR-0088); a rejoin is refused.
                            let rctx = RejoinCtx { over: ended, ..rctx.clone() };
                            rj.push(crate::clock::now(), ctr, |heard| Box::pin(server_rejoin(incoming, rctx, heard)));
                        } else {
                            accept_fut = None; // the endpoint closed
                        }
                    }
                    Side::Rejoin(i, r) => {
                        rj.pend.remove(i);
                        match r {
                            Err(RejoinFail::Refused) => {}
                            Err(RejoinFail::Lost(why)) => {
                                if !a.is_server {
                                    ctr.rj_abandoned.fetch_add(1, Relaxed);
                                }
                                debug!(path_id = path, %why, "pending rejoin ended")
                            }
                            Ok(j) => {
                                // The other candidates are closed with the swap (their guards close REPLACED).
                                rj.pend.clear();
                                // The swap (owner-loop §4). Streams and the uni read belong to the old generation.
                                uni = None;
                                uni_dead = false;
                                stream_fut = None;
                                if let Some(reply) = stream_reply.take() {
                                    let _ = reply.send(Err(anyhow::anyhow!("generation replaced")));
                                }
                                swap_generation(&a, &view, j, &mut conn, &mut gen, &mut bases, &mut out, &mut level, &mut mirror).await;
                                reader_dead = false;
                                gen_lost = false;
                                last_full = crate::clock::now();
                                dirty = true;
                            }
                        }
                    }
                }
            }
            p = reserve_owned(readers.as_ref().map(|r| &r.ctrl_tx)), if ctrl_pending.is_some() => {
                let m = ctrl_pending.take().expect("guarded");
                if let Some(permit) = p {
                    permit.send(m);
                }
            }
            r = async { stream_fut.as_mut().expect("guarded").await }, if stream_fut.is_some() => {
                stream_fut = None;
                if let Some(reply) = stream_reply.take() {
                    let _ = reply.send(r);
                }
            }
            _ = &mut shim_sleep, if !shim_q.is_empty() || republish.is_some() || rejoin_dl.is_some() => {
                if republish.is_some_and(|(_, dl)| tokio::time::Instant::now() >= dl) {
                    // The hand-off gate's republish timer (paper §6.8) fired: publish below.
                    let (t0, _) = republish.take().expect("checked");
                    if view.hoff.gauge {
                        view.hoff.timer_wakes.fetch_add(1, Relaxed);
                    }
                    timer_fired = true;
                    view.hoff.timer_wait.record(t0.clock_elapsed().as_nanos() as u64);
                }
                armed_dl = None;
                if let Some(shim) = a.shim.as_ref() {
                    let now = shim.now_us();
                    while shim_q.front().is_some_and(|(rel, _, _)| *rel <= now) {
                        let (_, b, tag) = shim_q.pop_front().expect("front");
                        let len = b.len();
                        let ok = super::drop_log::hand_off(
                            &mut mirror,
                            &view.drops,
                            cap,
                            len,
                            tag,
                            || conn.datagram_send_buffer_space(),
                            || conn.stats().frame_tx.datagram,
                            || conn.send_datagram(b),
                        )
                        .is_ok();
                        if !ok {
                            view.hoff.dropped.fetch_add(1, Relaxed); // quinn refused it
                        } else {
                            view.hoff.handed.fetch_add(1, Relaxed);
                        }
                        shim.released(path, ok);
                    }
                }
                dirty = true;
            }
        }
        ctr.polls.fetch_add(1, Relaxed);
        if ended && !ended_reported {
            // PATH_REMOVED or SESSION_END read on the current generation: the leg ends, with no death and no attempt.
            ended_reported = true;
            ctr.rj_ended.fetch_add(1, Relaxed);
            a.session.path_ended(path);
        }
        // Publish, on activity only: the per-ack RTT every poll (only its
        // consumer's gate), the full snapshot when this poll did I/O and the
        // last one is ≥ VIEW_REFRESH old. No timer: an idle owner never wakes
        // to refresh. The snapshot's age is therefore bounded by
        // max(VIEW_REFRESH, the gap since the path's last I/O) — and while a
        // path is idle quinn's datagram counters do not move with app
        // traffic (a transfer's tail still wakes the owner: the peer's acks
        // and the receiver's reads are I/O), so a stale idle snapshot reads
        // what a fresh one would, up to quinn-internal packets.
        let now = crate::clock::now();
        let full = dirty && now.duration_since(last_full) >= VIEW_REFRESH;
        if view.hoff.gauge && crate::net::hoff_gate::timer_wake_idle(timer_fired, full) {
            view.hoff.timer_idle.fetch_add(1, Relaxed);
        }
        timer_fired = false;
        if full {
            let sec = section_begin(a.gauge && full);
            let dsec = deep_begin(a.deep && full);
            publish(&conn, &view, &bases, full);
            if full && !mirror.is_empty() {
                // The drop log (paper §11.3): bound the mirror by what quinn
                // transmitted (the snapshot just read `frame_tx`), and run
                // the drain check when quinn's queue reads empty (`ldr`).
                if conn.datagram_send_buffer_space() >= cap {
                    // Empty, and only this owner adds to it: the transmitted
                    // count read now is final for everything accepted.
                    let tx = conn.stats().frame_tx.datagram;
                    view.drops.on_drained(&mut mirror, tx);
                } else {
                    // This generation's count: the view publishes `base + current`.
                    mirror.sync_tx(view.frame_tx_dgram.load(Relaxed).saturating_sub(bases.frame_tx));
                }
            }
            section_end(ctr, sec);
            deep_end(&ctr.k_pub, dsec);
        }
        if let Some(t) = t_work {
            view.hoff.work.record(t.clock_elapsed().as_nanos() as u64);
        }
        if full {
            last_full = now;
            dirty = false;
        }
        if republish.is_none()
            && crate::net::hoff_gate::owner_republishes(
                !gen_lost,
                ctr.tx_dgrams.load(Relaxed) + ctr.ctrl_dgrams.load(Relaxed),
                view.hoff.dropped.load(Relaxed) + view.hoff.quinn_discards.load(Relaxed),
                view.frame_tx_dgram.load(Relaxed),
            )
        {
            republish = Some((crate::clock::now(), tokio::time::Instant::from_std(last_full + VIEW_REFRESH)));
        }
        if close {
            break;
        }
    }
    // Answer any stream request still queued, then close.
    for (_, reply) in streams.drain(..) {
        let _ = reply.send(Err(anyhow::anyhow!("path {path} closed")));
    }
    drop(stream_fut);
    drop(uni);
    // Pending attempts close first (ABANDONED / REPLACED by their guards), then the current generation.
    drop(rj);
    publish(&conn, &view, &bases, true);
    // Whether the close below sends a frame worth flushing: a live leg whose generation is still open.
    let flush = !level.dead() && !conn.is_closed();
    conn.close(end_code);
    (end_ack, flush)
}

/// The owner's one sleep deadline: the earliest of the L0 shim's next release
/// (`shim_front`, in shim µs), the republish timer's `republish_dl` and the rejoin
/// clock's `rejoin_dl`; `None` when none is pending. Any further timer joins here.
fn owner_timer_deadline(
    shim: Option<&Arc<L0Netem>>,
    shim_front: Option<u64>,
    republish_dl: Option<tokio::time::Instant>,
    rejoin_dl: Option<tokio::time::Instant>,
) -> Option<tokio::time::Instant> {
    let shim_dl = match (shim, shim_front) {
        (Some(shim), Some(rel)) => Some(tokio::time::Instant::from_std(shim.deadline(rel))),
        _ => None,
    };
    [shim_dl, republish_dl, rejoin_dl].into_iter().flatten().min()
}

/// `reserve_owned` on an optional sender: `None` when absent or closed.
/// Takes the sender by reference and clones it in the body, so the clone happens when the arm is polled, not on
/// every loop pass that builds the (possibly guarded-off) future.
async fn reserve_owned<T>(tx: Option<&mpsc::Sender<T>>) -> Option<mpsc::OwnedPermit<T>> {
    match tx {
        Some(tx) => tx.clone().reserve_owned().await.ok(),
        None => std::future::pending().await,
    }
}

/// One poll's inbound datagrams, decoded and routed (Threading Q2): `rx` for the receiver, `tx` for the
/// window sender (the TX-direction control input, the acks). A batch whose channel is full is held, and the
/// reserve arms forward it; the `*_full_at` stamps (`RWM_RTOBS=2`) time how long it waited.
struct Outbox {
    rx: InboundBatch,
    tx: InboundBatch,
    rx_full_at: Option<Instant>,
    ack_full_at: Option<Instant>,
}

impl Outbox {
    fn new(view: &PathView) -> Self {
        Self { rx: view.take_inbound(), tx: Vec::new(), rx_full_at: None, ack_full_at: None }
    }

    fn is_empty(&self) -> bool {
        self.rx.is_empty() && self.tx.is_empty()
    }

    fn len(&self) -> usize {
        self.rx.len() + self.tx.len()
    }

    fn push(&mut self, view: &PathView, audit: bool, path: PathId, d: Bytes) {
        push_inbound(&mut self.rx, &mut self.tx, view, audit, path, d);
    }

    /// Hand both batches to their channels without waiting: the sender's share first (an ack never waits behind
    /// the receiver's channel). A full channel keeps its batch for the reserve arm (reads pause meanwhile, so
    /// quinn's own bounded buffer holds the rest); a closed receiver channel ends the readers.
    fn forward(&mut self, readers: &mut Option<Readers>, view: &PathView, deep: bool) {
        let ctr = &view.ctr;
        if !self.tx.is_empty() {
            let n = self.tx.len() as u64;
            let tx = &readers.as_ref().expect("reading implies readers").sender_tx;
            match tx.try_send(std::mem::take(&mut self.tx)) {
                Ok(()) => {
                    ctr.ack_batches.fetch_add(1, Relaxed);
                    ctr.ack_dgrams.fetch_add(n, Relaxed);
                }
                Err(mpsc::error::TrySendError::Full(b)) => {
                    self.tx = b;
                    if deep {
                        ctr.ack_full.fetch_add(1, Relaxed);
                        self.ack_full_at = Some(crate::clock::now());
                    }
                }
                Err(mpsc::error::TrySendError::Closed(_)) => {}
            }
        }
        if !self.rx.is_empty() {
            let n = self.rx.len() as u64;
            let tx = &readers.as_ref().expect("reading implies readers").msg_tx;
            let fresh = view.take_inbound();
            match tx.try_send(std::mem::replace(&mut self.rx, fresh)) {
                Ok(()) => {
                    ctr.rx_batches.fetch_add(1, Relaxed);
                    ctr.rx_dgrams.fetch_add(n, Relaxed);
                }
                Err(mpsc::error::TrySendError::Full(b)) => {
                    view.recycle_inbound(std::mem::replace(&mut self.rx, b));
                    if deep {
                        ctr.rx_full.fetch_add(1, Relaxed);
                        self.rx_full_at = Some(crate::clock::now());
                    }
                }
                Err(mpsc::error::TrySendError::Closed(_)) => {
                    *readers = None;
                }
            }
        }
    }

    /// The reserve arm for the held ack batch: send it, or drop it when the sender is gone (the tunnel is ending).
    fn send_acks(&mut self, permit: Option<mpsc::OwnedPermit<InboundBatch>>, view: &PathView) {
        let ctr = &view.ctr;
        if let Some(t) = self.ack_full_at.take() {
            ctr.ack_full_ns.fetch_add(t.clock_elapsed().as_nanos() as u64, Relaxed);
        }
        match permit {
            Some(permit) => {
                ctr.ack_batches.fetch_add(1, Relaxed);
                ctr.ack_dgrams.fetch_add(self.tx.len() as u64, Relaxed);
                permit.send(std::mem::take(&mut self.tx));
            }
            None => self.tx.clear(),
        }
    }

    /// The reserve arm for the held receiver batch: send it, or drop it and end the readers.
    fn send_rx(
        &mut self,
        permit: Option<mpsc::OwnedPermit<InboundBatch>>,
        view: &PathView,
        readers: &mut Option<Readers>,
    ) {
        let ctr = &view.ctr;
        if let Some(t) = self.rx_full_at.take() {
            ctr.rx_full_ns.fetch_add(t.clock_elapsed().as_nanos() as u64, Relaxed);
        }
        match permit {
            Some(permit) => {
                ctr.rx_batches.fetch_add(1, Relaxed);
                ctr.rx_dgrams.fetch_add(self.rx.len() as u64, Relaxed);
                permit.send(std::mem::replace(&mut self.rx, view.take_inbound()));
            }
            None => {
                self.rx.clear();
                *readers = None;
            }
        }
    }
}

fn push_inbound(
    inbound: &mut InboundBatch,
    inbound_tx: &mut InboundBatch,
    view: &PathView,
    audit: bool,
    path: PathId,
    d: Bytes,
) {
    if audit {
        view.app_read.fetch_add(1, Relaxed);
    }
    match WireMessage::deserialize(&d) {
        // Threading Q2: route by direction — TX-direction control input to
        // the window sender (which owns the scheduler's TX half), the rest
        // to the receiver.
        Ok(WireMessage::Control(cm)) if crate::net::control_msg::is_tx_control(&cm) => {
            inbound_tx.push((path, WireMessage::Control(cm)))
        }
        Ok(msg) => inbound.push((path, msg)),
        // Counted; one warning per power-of-two (D18: a hostile peer must not make the owner log per datagram).
        Err(e) => {
            if warn_pow2(view.ctr.undecodable.fetch_add(1, Relaxed) + 1) {
                warn!(path_id = path, ?e, "failed to deserialize datagram");
            }
        }
    }
}

/// `TEST_DROP_WINDOW_START`: true (and the budget spent) when `b` is a
/// `WindowStart` and the seam is armed. One relaxed load when unarmed.
#[cfg(not(feature = "test-seams"))]
fn test_drop_window_start(_: &Bytes) -> bool {
    false
}

#[cfg(feature = "test-seams")]
fn test_drop_window_start(b: &Bytes) -> bool {
    use std::sync::atomic::Ordering::Relaxed;
    if TEST_DROP_WINDOW_START.load(Relaxed) == 0 {
        return false;
    }
    let is_ws = matches!(
        WireMessage::deserialize(b),
        Ok(WireMessage::Control(crate::transport::ControlMessage::WindowStart { .. }))
    );
    is_ws
        && TEST_DROP_WINDOW_START
            .fetch_update(Relaxed, Relaxed, |n| n.checked_sub(1))
            .is_ok()
}

/// One datagram: through the L0 shim's queue when it is active, else the
/// audit (under `RWM_DIAG`) and `send_datagram`.
#[allow(clippy::too_many_arguments)]
fn send_one(
    conn: &OwnedConn,
    a: &OwnerArgs,
    shim_q: &mut VecDeque<(u64, Bytes, u64)>,
    mirror: &mut super::drop_log::DropMirror,
    cap: usize,
    b: Bytes,
    tag: u64,
) {
    if let Some(shim) = a.shim.as_ref() {
        if let Some(rel) = shim.shape(a.path, a.is_server, b.len()) {
            shim_q.push_back((rel, b, tag));
        } else {
            a.view.hoff.dropped.fetch_add(1, Relaxed); // shaped away before quinn
        }
        return;
    }
    let audit = &a.view.audit;
    // One read of quinn's free space serves the audit and the drop log's
    // replay (both read it before the hand-off).
    let mut space_read: Option<usize> = None;
    if a.dg_audit {
        // Read before the send: quinn's eviction decision is taken against
        // the state on entry.
        let space = conn.datagram_send_buffer_space();
        space_read = Some(space);
        audit.space.store(space as u64, Relaxed);
        if space == 0 {
            audit.full.fetch_add(1, Relaxed);
        }
    }
    let len = b.len();
    match super::drop_log::hand_off(
        mirror,
        &a.view.drops,
        cap,
        len,
        tag,
        || space_read.unwrap_or_else(|| conn.datagram_send_buffer_space()),
        || conn.stats().frame_tx.datagram,
        || conn.send_datagram(b),
    ) {
        Ok(()) => {
            if a.dg_audit {
                audit.handoff.fetch_add(1, Relaxed);
            }
            a.view.hoff.handed.fetch_add(1, Relaxed);
        }
        Err(e) => {
            if a.dg_audit {
                audit.err.fetch_add(1, Relaxed);
            }
            a.view.hoff.dropped.fetch_add(1, Relaxed);
            let n = a.view.ctr.send_err.fetch_add(1, Relaxed) + 1;
            if warn_pow2(n) {
                warn!(path_id = a.path, ?e, errors = n, "datagram send failed at the owner");
            }
        }
    }
}

/// The counters of the leg's earlier connection generations (ADR-0085, owner-loop §4.3): quinn's restart at 0 on
/// a new connection, so the view publishes `base + current` and every reader that takes a delta stays monotone.
/// All 0 until the first swap, so every published value is main's until then.
#[derive(Default, Clone, Copy)]
struct Bases {
    frame_rx: u64,
    frame_tx: u64,
    cong_events: u64,
    lost_packets: u64,
    sent_packets: u64,
}

impl Bases {
    /// Fold a finished generation's quinn counters in (its stats restart at 0 on the next connection).
    fn fold(&mut self, s: &quinn::ConnectionStats) {
        self.frame_rx += s.frame_rx.datagram;
        self.frame_tx += s.frame_tx.datagram;
        self.cong_events += s.path.congestion_events;
        self.lost_packets += s.path.lost_packets;
        self.sent_packets += s.path.sent_packets;
    }

    /// What the finished generation was handed and never sent (gate balance: handed = tx + discards): called
    /// after `fold`, so `frame_tx` already holds that generation's transmissions.
    fn unsent(&self, handed: u64, discards: u64) -> u64 {
        handed.saturating_sub(self.frame_tx).saturating_sub(discards)
    }
}

/// Publish the view: the full snapshot when `full`.
fn publish(conn: &OwnedConn, view: &PathView, bases: &Bases, full: bool) {
    if full {
        // Space BEFORE tx, no hand between: an empty quinn queue then means
        // every handed datagram is either in `tx` or was discarded.
        let space = conn.datagram_send_buffer_space();
        let s = conn.stats();
        let h = &view.hoff;
        let found = crate::net::hoff_gate::quinn_discards_found(
            space,
            crate::transport::quic::datagram_send_cap(),
            h.handed.load(Relaxed),
            bases.frame_tx + s.frame_tx.datagram,
            h.quinn_discards.load(Relaxed),
        );
        if found > 0 {
            h.quinn_discards.fetch_add(found, Relaxed);
        }
        view.rtt_us.store(s.path.rtt.as_micros() as u64, Relaxed);
        view.frame_rx_dgram.store(bases.frame_rx + s.frame_rx.datagram, Relaxed);
        view.frame_tx_dgram.store(bases.frame_tx + s.frame_tx.datagram, Relaxed);
        view.cwnd.store(s.path.cwnd, Relaxed);
        view.cong_events.store(bases.cong_events + s.path.congestion_events, Relaxed);
        view.lost_packets.store(bases.lost_packets + s.path.lost_packets, Relaxed);
        view.sent_packets.store(bases.sent_packets + s.path.sent_packets, Relaxed);
        let m = conn.max_datagram_size().map_or(0, |m| m as u64 + 1);
        view.max_dgram_p1.store(m, Relaxed);
        view.snap.store(true, Relaxed);
        if view.qcc_req.swap(false, Relaxed) {
            let t0 = Instant::now();
            let q = conn.congestion_qcc();
            let ns = t0.elapsed().as_nanos() as u64;
            if let Some(q) = q {
                *view.qcc.lock() = Some((q, ns));
                view.qcc_reads.fetch_add(1, Relaxed);
                view.qcc_ns_sum.fetch_add(ns, Relaxed);
            }
        }
    }
}

// ───────────────────────────────────────────────────────────────────────────
// Producer staging

/// A producer's per-path staging: serialized datagrams per (path, lane),
/// handed to each path's owner as ONE [`IoCmd::Send`] per lane at
/// [`TxBatch::flush`] — once per producer loop iteration. Owned by the
/// producer task (the sender's `SenderState`, a receiver local); never
/// shared. Path handles are cached and revalidated against the transport's
/// path epoch, so no map is touched per datagram.
#[derive(Default)]
pub struct TxBatch {
    slots: Vec<Slot>,
    epoch: u64,
    dirty: bool,
    /// The kind of the next data-lane datagram staged (`[HOFF]` witness only);
    /// consumed by `stage`, reset at `flush`.
    next_kind: SendKind,
    /// Every path's published view, for the per-ack wire-RTT mirror; valid
    /// for `views_epoch` (the transport's path epoch), `None` before the
    /// first fill.
    views: Vec<(PathId, Arc<PathView>)>,
    views_epoch: Option<u64>,
}

struct Slot {
    path: PathId,
    io: PathIo,
    data: Vec<Bytes>,
    /// Each staged data datagram's `path_seq`, parallel to `data`.
    tags: Vec<u64>,
    ctrl: Vec<Bytes>,
}

impl TxBatch {
    pub fn new() -> Self {
        Self::default()
    }

    /// Re-read the path views when the transport's path epoch moved.
    pub(crate) fn refresh_views(
        &mut self,
        epoch: u64,
        all: impl FnOnce() -> Vec<(PathId, Arc<PathView>)>,
    ) {
        if self.views_epoch != Some(epoch) {
            self.views = all();
            self.views_epoch = Some(epoch);
        }
    }

    /// quinn's RTT for `path` from the cached views (`None`: no such path or
    /// no publish yet — the same answer as `QuicTransport::wire_rtt`).
    pub(crate) fn cached_wire_rtt(&self, path: PathId) -> Option<Duration> {
        self.views.iter().find(|(p, _)| *p == path)?.1.rtt()
    }

    /// Label the next data-lane datagram staged (default: [`SendKind::Repair`]).
    pub fn mark(&mut self, kind: SendKind) {
        self.next_kind = kind;
    }

    /// Stage one serialized datagram. Fails (synchronously, as quinn's own
    /// `send_datagram` did) when the path has no owner, or when the datagram
    /// exceeds the path's last published `max_datagram_size` (`TooLarge`).
    pub(crate) fn stage(
        &mut self,
        lookup: &dyn Fn(PathId) -> Option<PathIo>,
        epoch: u64,
        path: PathId,
        lane: Lane,
        b: Bytes,
        tag: u64,
    ) -> anyhow::Result<()> {
        let i = self.slot(lookup, epoch, path)?;
        let s = &mut self.slots[i];
        if let Some(max) = s.io.view.max_datagram_size() {
            if b.len() > max {
                s.io.view.ctr.too_large_staged.fetch_add(1, Relaxed);
                s.io.view.drops.drop(tag, super::drop_log::DropKind::Staged);
                anyhow::bail!(
                    "datagram too large for path {path}: {} > max_datagram_size {max} (TooLarge)",
                    b.len()
                );
            }
        }
        // `[HOFF]` / the hand-off gate: B_i counts a datagram from its staging, so
        // it includes this turn's unflushed batch.
        let kind = match lane {
            Lane::Ctrl => SendKind::Ctrl,
            Lane::Data => std::mem::take(&mut self.next_kind),
        };
        s.io.view.hoff.count_stage(kind, b.len());
        match lane {
            Lane::Data => {
                s.data.push(b);
                s.tags.push(tag);
            }
            Lane::Ctrl => s.ctrl.push(b),
        }
        self.dirty = true;
        Ok(())
    }

    /// The slot of `path`, created on first use.
    fn slot(&mut self, lookup: &dyn Fn(PathId) -> Option<PathIo>, epoch: u64, path: PathId) -> anyhow::Result<usize> {
        if epoch != self.epoch {
            self.revalidate(lookup, epoch);
        }
        Ok(match self.slots.iter().position(|s| s.path == path) {
            Some(i) => i,
            None => {
                let io = lookup(path).ok_or_else(|| anyhow::anyhow!("no connection on path {path}"))?;
                let (data, tags) = io.view.take_data();
                let ctrl = io.view.take_vec();
                self.slots.push(Slot { path, io, data, tags, ctrl });
                self.slots.len() - 1
            }
        })
    }

    /// Drop cached handles of removed paths (their staged datagrams are
    /// counted as orphaned) and refresh the rest.
    fn revalidate(&mut self, lookup: &dyn Fn(PathId) -> Option<PathIo>, epoch: u64) {
        self.slots.retain_mut(|s| match lookup(s.path) {
            Some(io) => {
                s.io = io;
                true
            }
            None => {
                let n = (s.data.len() + s.ctrl.len()) as u64;
                s.io.view.ctr.orphaned.fetch_add(n, Relaxed);
                s.io.view.hoff.dropped.fetch_add(n, Relaxed);
                s.io.view.drop_tags(&s.tags);
                false
            }
        });
        self.epoch = epoch;
    }

    /// Hand every staged batch to its owner: data lane first, then control
    /// (a control datagram never overtakes the data staged before it). A
    /// full owner channel back-pressures here; nothing is dropped.
    pub async fn flush(&mut self) {
        self.next_kind = SendKind::default();
        if !self.dirty {
            return;
        }
        self.dirty = false;
        for s in &mut self.slots {
            for lane in [Lane::Data, Lane::Ctrl] {
                let v = match lane {
                    Lane::Data => &mut s.data,
                    Lane::Ctrl => &mut s.ctrl,
                };
                if v.is_empty() {
                    continue;
                }
                let (fresh, fresh_tags) = match lane {
                    Lane::Data => s.io.view.take_data(),
                    Lane::Ctrl => (s.io.view.take_vec(), Vec::new()),
                };
                let dgrams = std::mem::replace(v, fresh);
                let n = dgrams.len() as u64;
                let tags = match lane {
                    Lane::Data => std::mem::replace(&mut s.tags, fresh_tags),
                    Lane::Ctrl => fresh_tags,
                };
                let cmd = IoCmd::Send { lane, dgrams, tags };
                let res = if crate::task_obs::deep() {
                    // The outbound back-pressure witness (`RWM_RTOBS=2`): the
                    // same send, through `try_send` first so a full channel
                    // is counted and its wait timed. Same channel, same
                    // order, the same blocking send on Full.
                    let c = &s.io.view.ctr;
                    c.fl_sends.fetch_add(1, Relaxed);
                    match s.io.tx.try_send(cmd) {
                        Ok(()) => Ok(()),
                        Err(mpsc::error::TrySendError::Full(cmd)) => {
                            c.fl_full.fetch_add(1, Relaxed);
                            let t0 = crate::clock::now();
                            let r = s.io.tx.send(cmd).await.map_err(|e| Some(e.0));
                            c.fl_full_ns.fetch_add(t0.clock_elapsed().as_nanos() as u64, Relaxed);
                            r
                        }
                        Err(mpsc::error::TrySendError::Closed(cmd)) => Err(Some(cmd)),
                    }
                } else {
                    s.io.tx.send(cmd).await.map_err(|e| Some(e.0))
                };
                if let Err(cmd) = res {
                    s.io.view.ctr.orphaned.fetch_add(n, Relaxed);
                    s.io.view.hoff.dropped.fetch_add(n, Relaxed);
                    if let Some(IoCmd::Send { tags, .. }) = cmd {
                        s.io.view.drop_tags(&tags);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::transport::ControlMessage;

    /// A controller whose window moves to `next` inside `on_end_acks`.
    struct StepCc {
        w: u64,
        next: u64,
    }
    impl quinn::congestion::Controller for StepCc {
        fn on_congestion_event(&mut self, _: Instant, _: Instant, _: bool, _: u64) {}
        fn on_mtu_update(&mut self, _: u16) {}
        fn window(&self) -> u64 {
            self.w
        }
        fn clone_box(&self) -> Box<dyn quinn::congestion::Controller> {
            Box::new(StepCc { w: self.w, next: self.next })
        }
        fn initial_window(&self) -> u64 {
            self.w
        }
        fn into_any(self: Box<Self>) -> Box<dyn std::any::Any> {
            self
        }
        fn on_end_acks(&mut self, _: Instant, _: u64, _: bool, _: Option<u64>) {
            self.w = self.next;
        }
    }

    /// `qwin` after one `on_end_acks` that moves the window 10_000 -> 20_000.
    fn qwin_after_one_end_acks() -> u64 {
        use quinn::congestion::Controller;
        let view = PathView::with_hoff(0, "client", true);
        let mut p = RouteProbe {
            inner: Box::new(StepCc { w: 10_000, next: 20_000 }),
            view: view.clone(),
            serial: 0,
            pre: Arc::new(parking_lot::Mutex::new(PreSwap::default())),
            route_obs: false,
            rg: RestoreGrant::default(),
        };
        p.on_end_acks(Instant::now(), 0, false, None);
        view.hoff.qwin.load(Relaxed)
    }

    /// A restore-grant probe over a fixed 12 000 B window (MTU 1 200), the inner controller never moving.
    fn grant_probe() -> (Arc<PathView>, RouteProbe) {
        let view = PathView::with_hoff(0, "client", false);
        let p = RouteProbe {
            inner: Box::new(StepCc { w: 12_000, next: 12_000 }),
            view: view.clone(),
            serial: 0,
            pre: Arc::new(parking_lot::Mutex::new(PreSwap::default())),
            route_obs: false,
            rg: RestoreGrant { mtu: 1_200, ..RestoreGrant::default() },
        };
        (view, p)
    }

    /// rec-defect-ack-after-outage: a full window, a loss probe with nothing heard (the return path dark), then
    /// the peer's first arrival: the window opens by exactly one packet past the flight, the first send through
    /// it spends the grant, and nothing re-arms it until a newly acked packet; after one, no probe, no grant.
    /// Red without the grant (the window stays 12 000 on the arrival).
    #[test]
    fn restore_grant_one_packet_on_the_first_arrival_after_a_silent_probe() {
        use quinn::congestion::Controller;
        let (view, mut p) = grant_probe();
        let t = Instant::now();
        p.on_end_acks(t, 11_000, false, None); // blocked: 11 000 + 1 200 >= 12 000
        p.on_sent(t, 30, 1); // a PTO probe, nothing heard
        assert_eq!(p.window(), 12_000, "no arrival yet: no grant");
        view.ctr.sock_rx.fetch_add(1, Relaxed); // the peer's first packet after the restore
        assert_eq!(p.window(), 11_030 + 1_200 + 1, "the grant: flight + one packet");
        p.on_sent(t, 1_200, 2);
        assert_eq!((p.window(), view.ctr.restore_grants.load(Relaxed)), (12_000, 1), "spent by one send");
        view.ctr.sock_rx.fetch_add(5, Relaxed);
        p.on_sent(t, 50, 3);
        assert_eq!((p.window(), view.ctr.restore_grants.load(Relaxed)), (12_000, 1), "one per stretch");
        // The ACK ends the stretch; the next one starts clean.
        p.end_stretch(); // `on_ack`'s first step (quinn gives no public `RttEstimator` to call it with)
        p.on_end_acks(t, 11_000, false, None);
        view.ctr.sock_rx.fetch_add(1, Relaxed);
        assert_eq!(p.window(), 12_000, "a new stretch with no silent probe grants nothing");
    }

    /// The opposite outage (our sends dark, the peer heard) and a blocked steady state: every send in the
    /// stretch follows an arrival, so no send reads as a silent probe and no grant opens however long it lasts.
    #[test]
    fn restore_grant_never_opens_when_the_peer_was_heard_first() {
        use quinn::congestion::Controller;
        let (view, mut p) = grant_probe();
        let t = Instant::now();
        p.on_end_acks(t, 11_000, false, None);
        for k in 0..100 {
            view.ctr.sock_rx.fetch_add(1, Relaxed);
            p.on_sent(t, if k % 10 == 0 { 1_200 } else { 50 }, k); // probes and ACK-only packets
            assert_eq!(p.window(), 12_000, "send {k}");
        }
        assert_eq!(view.ctr.restore_grants.load(Relaxed), 0);
        // Not blocked: a send with nothing heard is a regular send, not a probe.
        let (view, mut p) = grant_probe();
        p.on_end_acks(t, 1_000, false, None);
        p.on_sent(t, 1_200, 1);
        view.ctr.sock_rx.fetch_add(1, Relaxed);
        assert_eq!(p.window(), 12_000);
    }

    /// The defect (hand-off gate review `reg-handoff-gate.md` 11.2(c)): the probe published the window from
    /// before the inner controller's update, so the gate read one ack batch stale. Red on the old order (10_000).
    #[test]
    fn qwin_is_the_window_the_end_acks_just_set() {
        assert_eq!(qwin_after_one_end_acks(), 20_000);
    }

    /// `(moved, ends)` of the `qwa` witness after one `on_end_acks` that moves the window.
    fn qwa_after_one_end_acks(gauge: bool, current: bool) -> (u64, u64) {
        use quinn::congestion::Controller;
        let view = PathView::with_hoff(0, "client", gauge);
        view.current_ctrl.store(if current { 7 } else { 8 }, Relaxed);
        let mut p = RouteProbe {
            inner: Box::new(StepCc { w: 10_000, next: 20_000 }),
            view: view.clone(),
            serial: 7,
            pre: Arc::new(parking_lot::Mutex::new(PreSwap::default())),
            route_obs: false,
            rg: RestoreGrant::default(),
        };
        p.on_end_acks(Instant::now(), 0, false, None);
        (view.hoff.qwa_moved.load(Relaxed), view.hoff.qwa_ends.load(Relaxed))
    }

    #[test]
    fn qwa_counts_the_publishes_the_old_order_would_have_made_stale() {
        assert_eq!(qwa_after_one_end_acks(true, true), (1, 1));
        // No gauge, or a stale controller: nothing counts.
        assert_eq!(qwa_after_one_end_acks(false, true), (0, 0));
        assert_eq!(qwa_after_one_end_acks(true, false), (0, 0));
    }

    /// v10: the handshake carries the sender's REAL symbol size, through the
    /// wire, not the constant 1200 of v9 (ADR-0078). 512 is Realtime's.
    #[test]
    fn local_handshake_carries_the_senders_real_symbol_size() {
        for size in [512u16, 1200, 72] {
            let hs = local_handshake(3, size);
            assert_eq!(hs.symbol_size, size);
            let back = Handshake::deserialize(&hs.serialize().unwrap()).unwrap();
            assert_eq!(back.symbol_size, size, "survives the wire");
            assert_eq!(back.path_id, 3);
        }
    }

    /// A fake exporter: the same 32 bytes for a (connection, direction) pair on both ends of one connection.
    fn fake_exporter(conn: u8) -> impl Fn(Dir) -> anyhow::Result<[u8; 32]> {
        move |d| Ok([conn ^ (d as u8) << 4; 32])
    }

    fn client_hs(path: u32, proof: [u8; 32]) -> Handshake {
        Handshake { rejoin_proof: proof, ..local_handshake(path, 1200) }
    }

    fn reply_of(
        s: &Session,
        path: u32,
        peer: &Handshake,
        conn: u8,
    ) -> Result<(Handshake, Option<session::Token>), Refusal> {
        server_reply(s, path, peer, local_handshake(path, 1200), fake_exporter(conn)).map_err(|e| match e {
            HandshakeFail::Refused(r) => r,
            HandshakeFail::Failed(e) => panic!("unexpected failure: {e}"),
        })
    }

    /// The server's check, every branch (ADR-0085, ADR-0088): a proof under the pre-shared key is a new session,
    /// established when the server has none (the token comes back once, with the server's own PSK proof) and
    /// superseding the session otherwise; a proof under the token is a later Handshake of the session and must
    /// match this connection's exporter, direction and leg; anything else is refused and changes nothing.
    #[test]
    fn server_reply_decides_by_the_key_the_proof_verifies_under() {
        let psk = session::Psk::from_hex(&"5a".repeat(32)).unwrap();
        let s = Session::new(psk.clone());
        let ex = |c: u8, d| fake_exporter(c)(d).unwrap();
        let psk_proof = |c: u8| session::proof(session::Domain::Psk, psk.bytes(), &ex(c, Dir::ClientToServer));
        // 0. No proof, the insecure key's proof, and a wrong key's: refused, no session drawn.
        assert_eq!(reply_of(&s, 0, &client_hs(0, [0; 32]), 1).unwrap_err(), Refusal::BadProof);
        let insecure = session::proof(session::Domain::Psk, session::Psk::insecure().bytes(), &ex(1, Dir::ClientToServer));
        assert_eq!(reply_of(&s, 0, &client_hs(0, insecure), 1).unwrap_err(), Refusal::BadProof);
        assert_eq!(reply_of(&s, 0, &client_hs(0, session::proof(session::Domain::Psk, &[7; 32], &ex(1, Dir::ClientToServer))), 1).unwrap_err(), Refusal::BadProof);
        assert!(s.token().is_none(), "a refusal draws no token");
        // 1. The PSK proof: a new session; the token comes back with the server's PSK proof (the other direction).
        let (r, est) = reply_of(&s, 0, &client_hs(0, psk_proof(1)), 1).unwrap();
        let token = est.expect("established");
        assert_eq!(r.session_token, token);
        assert_eq!(r.rejoin_proof, session::proof(session::Domain::Psk, psk.bytes(), &ex(1, Dir::ServerToClient)));
        assert_eq!(s.token(), Some(token));
        // 2. The right token proof on its own connection: accepted; the reply carries the server's proof and no token.
        let good = session::proof(session::Domain::Token, &token, &ex(2, Dir::ClientToServer));
        let (r, est) = reply_of(&s, 1, &client_hs(1, good), 2).unwrap();
        assert!(est.is_none());
        assert_eq!(r.session_token, [0; 16], "the token is sent once");
        assert_eq!(r.rejoin_proof, session::proof(session::Domain::Token, &token, &ex(2, Dir::ServerToClient)));
        // 3. The same proof replayed on another connection (another exporter): refused.
        assert_eq!(reply_of(&s, 1, &client_hs(1, good), 3).unwrap_err(), Refusal::BadProof);
        // 4. A proof for another direction (the server's own, echoed back): refused.
        let echoed = session::proof(session::Domain::Token, &token, &ex(2, Dir::ServerToClient));
        assert_eq!(reply_of(&s, 1, &client_hs(1, echoed), 2).unwrap_err(), Refusal::BadProof);
        // 5. A proof under another token: refused.
        let other = session::proof(session::Domain::Token, &[9; 16], &ex(2, Dir::ClientToServer));
        assert_eq!(reply_of(&s, 1, &client_hs(1, other), 2).unwrap_err(), Refusal::BadProof);
        // 6. The right proof under another name than the leg's recorded one: refused.
        s.record_name(0, 7);
        assert_eq!(reply_of(&s, 0, &client_hs(1, good), 2).unwrap_err(), Refusal::PathMismatch);
        // 6b. A leg with no recorded name takes the client's, whatever the server's own index: the reply echoes it.
        let (r, _) = reply_of(&s, 5, &client_hs(1, good), 2).unwrap();
        assert_eq!(r.path_id, 1);
        // 7. A token proof with no session at all (a restarted server): refused.
        let empty = Session::new(psk.clone());
        assert_eq!(reply_of(&empty, 1, &client_hs(1, good), 2).unwrap_err(), Refusal::BadProof);
        // 8. A second PSK proof while the session exists: the session is superseded, the token kept (the
        //    engine restarts with a fresh session; nothing is drawn here).
        assert!(!s.superseded_now());
        assert_eq!(reply_of(&s, 0, &client_hs(0, psk_proof(4)), 4).unwrap_err(), Refusal::Superseded);
        assert!(s.superseded_now());
        assert_eq!(s.token(), Some(token));
    }

    /// `--insecure` is the same rule under a public key: two insecure ends form a session, and a keyed end and an
    /// insecure one refuse each other in both directions.
    #[test]
    fn insecure_is_a_public_key_not_a_branch() {
        let psk = session::Psk::from_hex(&"a5".repeat(32)).unwrap();
        let open = session::Psk::insecure();
        let ex = |d| fake_exporter(1)(d).unwrap();
        let hs_under = |k: &session::Psk| client_hs(0, session::proof(session::Domain::Psk, k.bytes(), &ex(Dir::ClientToServer)));
        assert!(reply_of(&Session::new(open.clone()), 0, &hs_under(&open), 1).is_ok(), "insecure to insecure");
        assert_eq!(reply_of(&Session::new(psk.clone()), 0, &hs_under(&open), 1).unwrap_err(), Refusal::BadProof);
        assert_eq!(reply_of(&Session::new(open.clone()), 0, &hs_under(&psk), 1).unwrap_err(), Refusal::BadProof);
        // The client's side: a keyed client refuses an insecure server's first reply.
        let (reply, _) = reply_of(&Session::new(open.clone()), 0, &hs_under(&open), 1).unwrap();
        assert!(client_check(&open, None, 0, &reply, fake_exporter(1)).is_ok());
        let e = client_check(&psk, None, 0, &reply, fake_exporter(1)).unwrap_err().to_string();
        assert!(e.contains("does not prove the pre-shared key"), "{e}");
    }

    /// Both ends of one real QUIC connection on loopback (and their endpoints, which must outlive them).
    async fn real_conns() -> (OwnedConn, OwnedConn, [Endpoint; 2]) {
        use crate::transport::quic::QuicTransport;
        let _ = rustls::crypto::ring::default_provider().install_default();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let (sc, _) = QuicTransport::generate_self_signed_config(None, Duration::from_secs(30)).unwrap();
        let sep = Endpoint::server(sc, any).unwrap();
        let mut cep = Endpoint::client(any).unwrap();
        cep.set_default_client_config(QuicTransport::make_client_config(None, Duration::from_secs(30)));
        let addr = sep.local_addr().unwrap();
        let (c, s) = tokio::join!(
            async { cep.connect(addr, "raptorpath").unwrap().await.unwrap() },
            async { sep.accept().await.unwrap().await.unwrap() }
        );
        let v = |role: &'static str| PathView::new(0, role);
        (OwnedConn::new(c, 0, v("client")), OwnedConn::new(s, 0, v("server")), [sep, cep])
    }

    /// The real TLS exporter (not a fake): the two ends of ONE connection agree, per direction and name; two
    /// connections, two directions and two names all differ. A constant or a mis-keyed exporter fails this.
    #[tokio::test]
    async fn real_exporters_agree_across_ends_and_differ_per_connection_direction_and_name() {
        OWNER.scope(0, async {
            let (c1, s1, _e1) = real_conns().await;
            let (c2, s2, _e2) = real_conns().await;
            let (up, down) = (Dir::ClientToServer, Dir::ServerToClient);
            for name in [0u32, 3] {
                for d in [up, down] {
                    let a = c1.export_keying_material(d, name).unwrap();
                    assert_eq!(a, s1.export_keying_material(d, name).unwrap(), "ends agree ({d:?}, {name})");
                    assert_ne!(a, [0; 32]);
                    assert_eq!(a, c1.export_keying_material(d, name).unwrap(), "deterministic");
                }
            }
            let base = c1.export_keying_material(up, 3).unwrap();
            assert_ne!(base, c1.export_keying_material(down, 3).unwrap(), "direction");
            assert_ne!(base, c1.export_keying_material(up, 4).unwrap(), "name");
            assert_ne!(base, c2.export_keying_material(up, 3).unwrap(), "connection");
            assert_eq!(c2.export_keying_material(up, 3).unwrap(), s2.export_keying_material(up, 3).unwrap());
        })
        .await;
    }

    /// The decision on real connections: a proof made on connection A verifies at A's server end and is
    /// refused (BadProof) at B's; the server's proof likewise verifies only at its own client, and the client
    /// refuses a missing, wrong, replayed or token-carrying reply and one that answers for another leg.
    #[tokio::test]
    async fn a_proof_captured_on_one_connection_is_refused_on_another() {
        OWNER.scope(0, async {
            let (ca, sa, _ea) = real_conns().await;
            let (cb, sb, _eb) = real_conns().await;
            let token: session::Token = [0x42; 16];
            let s = Session::default();
            s.establish(token).unwrap();
            let name = 3;
            let hs = |c: &OwnedConn| Handshake {
                rejoin_proof: session::proof(session::Domain::Token, &token, &c.export_keying_material(Dir::ClientToServer, name).unwrap()),
                ..local_handshake(name, 1200)
            };
            let decide = |peer: &Handshake, srv: &OwnedConn| {
                server_reply(&s, 0, peer, local_handshake(0, 1200), |d| srv.export_keying_material(d, peer.path_id))
            };
            let a = hs(&ca);
            let (reply, est) = decide(&a, &sa).ok().expect("A's proof verifies at A's server end");
            assert!(est.is_none());
            assert_eq!(reply.path_id, name, "the reply names the leg as the client did");
            assert!(matches!(decide(&a, &sb), Err(HandshakeFail::Refused(Refusal::BadProof))), "replayed on B");
            assert!(matches!(decide(&hs(&cb), &sb), Ok(_)), "B's own proof verifies at B");
            // The client's side of the reply.
            let exa = |d| ca.export_keying_material(d, name);
            let exb = |d| cb.export_keying_material(d, name);
            assert_eq!(client_check(&session::Psk::insecure(), Some(token), name, &reply, &exa).unwrap(), None, "the right reply on its connection");
            let e = client_check(&session::Psk::insecure(), Some(token), name, &reply, &exb).unwrap_err().to_string();
            assert!(e.contains("does not verify"), "A's reply replayed to B's client: {e}");
            let missing = Handshake { rejoin_proof: [0; 32], ..reply.clone() };
            assert!(client_check(&session::Psk::insecure(), Some(token), name, &missing, &exa).unwrap_err().to_string().contains("does not verify"));
            let wrong_token = Handshake { session_token: [1; 16], ..reply.clone() };
            assert!(client_check(&session::Psk::insecure(), Some(token), name, &wrong_token, &exa).unwrap_err().to_string().contains("token on a rejoin"));
            let other_leg = Handshake { path_id: name + 1, ..reply.clone() };
            assert!(client_check(&session::Psk::insecure(), Some(token), name, &other_leg, &exa).unwrap_err().to_string().contains("answered for leg"));
            // A first reply: the token is adopted once the server's PSK proof verifies; a zero token is refused.
            let psk = session::Psk::from_hex(&"c3".repeat(32)).unwrap();
            let srv_psk_proof = session::proof(session::Domain::Psk, psk.bytes(), &sa.export_keying_material(Dir::ServerToClient, name).unwrap());
            let first = Handshake { session_token: token, rejoin_proof: srv_psk_proof, ..reply.clone() };
            assert_eq!(client_check(&psk, None, name, &first, &exa).unwrap(), Some(token));
            let e = client_check(&psk, None, name, &first, &exb).unwrap_err().to_string();
            assert!(e.contains("does not prove the pre-shared key"), "A's first reply replayed to B's client: {e}");
            let unproved = Handshake { rejoin_proof: [0; 32], ..first.clone() };
            assert!(client_check(&psk, None, name, &unproved, &exa).is_err(), "a first reply without the server's proof");
            let zero = Handshake { session_token: [0; 16], ..first };
            assert!(client_check(&psk, None, name, &zero, &exa).unwrap_err().to_string().contains("no session token"));
        })
        .await;
    }

    /// T6, the owner's half (a fake clock: plain `Instant` arithmetic): attempts start at the death and then every
    /// T_a, one at a time, none on a live or ended leg, and an attempt is released T_a after the last packet heard.
    /// The route-probe tag (owner-loop §4.1): two controllers built on one view (a pending or refused connection
    /// next to the live one); only the current serial's calls land in the view's gauges, and `begin_generation`
    /// moves the current serial at the swap.
    #[test]
    fn only_the_current_controllers_calls_reach_the_gauges() {
        use quinn::congestion::{Controller, ControllerFactory};
        let view = PathView::new(0, "client");
        view.owner_thread.store(thread_token(), Relaxed);
        let fac = Arc::new(RouteProbeFactory { inner: Arc::new(quinn::congestion::NewRenoConfig::default()), view: view.clone(), route_obs: true });
        let now = Instant::now();
        let mut first = fac.clone().build(now, 1200);
        assert_eq!(view.ctrl_built.load(Relaxed), 1);
        // Before any choice every controller counts (the first generation's own, built before it is current).
        first.on_sent(now, 1200, 1);
        assert_eq!(view.drv_on.load(Relaxed), 1);
        // The first generation becomes current; a second connection (a rejoin attempt) builds its controller.
        view.begin_generation(0, 1);
        let mut second = fac.clone().build(now, 1200);
        assert_eq!(view.ctrl_built.load(Relaxed), 2);
        second.on_sent(now, 1200, 1);
        assert_eq!(view.drv_on.load(Relaxed), 1, "a pending connection wrote into the live generation's gauge");
        first.on_sent(now, 1200, 2);
        assert_eq!(view.drv_on.load(Relaxed), 2);
        // The swap makes the second current: the first is now silent.
        view.begin_generation(1, 2);
        first.on_sent(now, 1200, 3);
        second.on_sent(now, 1200, 2);
        assert_eq!(view.drv_on.load(Relaxed), 3, "only the new current writes after the swap");
    }

    #[test]
    fn counter_bases_keep_every_published_counter_monotone_and_the_gate_balance_closes_across_swaps() {
        let stats = |tx: u64, rx: u64, lost: u64| {
            let mut s = quinn::ConnectionStats::default();
            s.frame_tx.datagram = tx;
            s.frame_rx.datagram = rx;
            s.path.lost_packets = lost;
            s
        };
        let cap = crate::transport::quic::DATAGRAM_SEND_BUFFER;
        let mut b = Bases::default();
        let (mut handed, mut discards) = (0u64, 0u64);
        let (mut last_tx, mut last_rx, mut last_lost) = (0, 0, 0);
        // Three generations: what each sends, receives and loses, and the datagrams quinn discarded (the ground
        // truth, fixed here and never derived from the balance asserted below). Each is handed `tx + dropped`.
        for (tx, rx, lost, dropped) in [(100u64, 80u64, 3u64, 20u64), (55, 40, 1, 5), (30, 10, 0, 0)] {
            handed += tx + dropped;
            // Mid-generation the view publishes `base + current`: never below the last published value.
            let (pub_tx, pub_rx, pub_lost) = (b.frame_tx + tx, b.frame_rx + rx, b.lost_packets + lost);
            assert!(pub_tx >= last_tx && pub_rx >= last_rx && pub_lost >= last_lost, "a counter fell at a swap");
            (last_tx, last_rx, last_lost) = (pub_tx, pub_rx, pub_lost);
            // Quinn's queue empty (space = capacity): the discards found are exactly the ones that happened.
            let found = crate::net::hoff_gate::quinn_discards_found(cap, cap, handed, b.frame_tx + tx, discards);
            assert_eq!(found, dropped, "the found-on-empty read missed or invented discards");
            discards += found;
            assert_eq!(handed, b.frame_tx + tx + discards, "the gate's handed = tx + discards balance does not close");
            // The swap.
            b.fold(&stats(tx, rx, lost));
            assert_eq!(b.unsent(handed, discards), 0, "found-on-empty already counted the unsent datagrams");
        }
        assert_eq!(discards, 25, "the discards over three generations");
        // Without the found-on-empty read (the old connection is closed, its queue gone), the swap books the
        // unsent datagrams itself, so the base the next generation reads (`B_i`) does not collapse to 0.
        let mut b2 = Bases::default();
        b2.fold(&stats(100, 80, 3));
        assert_eq!(b2.unsent(120, 5), 15);
        assert_eq!(b2.frame_tx, 100, "B_i is base + current, not reset");
    }

    #[test]
    fn the_dialler_starts_at_the_death_then_every_t_a_one_at_a_time() {
        let t0 = Instant::now();
        let at = |ms: u64| t0 + Duration::from_millis(ms);
        let mut d = Dialler::new(t0);
        assert!(!d.start_due(at(0), false, false), "a live leg dials nothing");
        assert_eq!(d.wake(None, false), None, "and holds no timer");
        d.set_dead(true, at(1_000));
        assert!(d.start_due(at(1_000), false, false), "the first attempt starts at the death");
        assert!(!d.start_due(at(1_000), true, false), "one at a time");
        assert!(!d.start_due(at(1_000), false, true), "an ended leg never dials");
        d.started(at(1_000));
        assert!(!d.start_due(at(2_999), false, false));
        assert!(d.start_due(at(3_000), false, false), "the next one T_a after the last start");
        assert_eq!(d.wake(None, false), Some(at(3_000)));
        d.set_dead(true, at(2_000));
        assert_eq!(d.wake(None, false), Some(at(3_000)), "a repeated dead level is not a new death");
        // Released T_a after the last packet heard, never before the start's own T_a.
        assert_eq!(Dialler::release_at(at(1_000), at(1_000)), at(3_000));
        assert_eq!(Dialler::release_at(at(1_000), at(2_500)), at(4_500), "a packet heard at 2.5 s extends it");
        assert_eq!(d.wake(Some((at(1_000), at(2_500))), false), Some(at(4_500)), "pending: the release, not the next start");
        // The leg is live again (revived by the engine or by the swap): no timer; a later death starts afresh.
        d.set_dead(false, at(5_000));
        assert_eq!(d.wake(None, false), None);
        assert!(!d.start_due(at(9_000), false, false));
        d.set_dead(true, at(10_000));
        assert!(d.start_due(at(10_000), false, false));
    }

    /// ADR-0089 decision 2: a first-phase attempt is released T_a after the last datagram it heard (after its start
    /// if it heard none), and one whose QUIC handshake completed is not released at all: `release_at` is the one
    /// clock, and `start_heard` is where the socket's stamp enters it.
    #[test]
    fn the_silence_release_is_t_a_after_the_start_and_later_for_a_heard_attempt() {
        let t0 = Instant::now();
        let at = |ms: u64| t0 + Duration::from_millis(ms);
        assert_eq!(Dialler::release_at(at(0), at(0)), at(0) + REJOIN_T_A, "nothing heard: start + T_a");
        assert_eq!(Dialler::release_at(at(1_000), at(1_000)), at(1_000) + REJOIN_T_A, "a later start moves it");
        assert_eq!(Dialler::release_at(at(0), at(1_500)), at(1_500) + REJOIN_T_A, "a packet heard moves it past start + T_a");
        // The socket's stamp: none heard reads as the start; a stamp moves the release; one before the start (a
        // late datagram of the previous attempt) cannot move it back.
        let ctr = OwnerCounters::default();
        let s = start_epoch() + Duration::from_secs(5);
        assert_eq!(start_heard(&ctr, s), s);
        ctr.start_rx_ns.store(start_ns(s + Duration::from_millis(900)), Relaxed);
        assert_eq!(Dialler::release_at(s, start_heard(&ctr, s)), s + Duration::from_millis(900) + REJOIN_T_A);
        ctr.start_rx_ns.store(start_ns(s - Duration::from_secs(1)).max(1), Relaxed);
        assert_eq!(start_heard(&ctr, s), s);
    }

    /// `hs_tx` counts long-header datagrams only, per GSO segment, with the short last segment at its own length.
    #[test]
    fn long_header_bytes_counts_long_header_segments_only() {
        let (long, short) = (0xC0u8, 0x40u8);
        assert_eq!(long_header_bytes(&[long; 1200], None), 1200, "an Initial");
        assert_eq!(long_header_bytes(&[short; 1300], None), 0, "a 1-RTT datagram");
        let mut gso = vec![short; 3000];
        gso[1200] = long;
        assert_eq!(long_header_bytes(&gso, Some(1200)), 1200, "the second of three segments");
        gso[2400] = long;
        assert_eq!(long_header_bytes(&gso, Some(1200)), 1800, "the 600 B last segment counts its own length");
        assert_eq!(long_header_bytes(&[], None), 0);
    }

    /// The rejoin handshake's rtt0 = clamp(srtt, g, R₀) (paper §5.12) at its anchors, and the bind gauges.
    #[test]
    fn rejoin_rtt0_is_the_legs_srtt_clamped_to_granularity_and_the_cold_start() {
        let c = OwnerCounters::default();
        let ms = Duration::from_millis;
        let binds = |c: &OwnerCounters| (c.rj_rtt0_lo.load(Relaxed), c.rj_rtt0_hi.load(Relaxed), c.rj_rtt0_cold.load(Relaxed));
        assert_eq!(rejoin_rtt0(None, &c), ms(333), "no measured RTT: the cold start");
        assert_eq!(binds(&c), (0, 0, 1));
        assert_eq!(rejoin_rtt0(Some(ms(12)), &c), ms(12), "the leg's srtt, no margin factor");
        assert_eq!(rejoin_rtt0(Some(ms(1)), &c), ms(1));
        assert_eq!(rejoin_rtt0(Some(ms(332)), &c), ms(332));
        assert_eq!(binds(&c), (0, 0, 1), "inside the clamp nothing binds");
        assert_eq!(rejoin_rtt0(Some(Duration::from_micros(80)), &c), ms(1), "floor g");
        assert_eq!(rejoin_rtt0(Some(ms(400)), &c), ms(333), "ceiling R₀");
        assert_eq!(rejoin_rtt0(Some(ms(333)), &c), ms(333));
        assert_eq!(binds(&c), (1, 2, 1));
    }

    /// srtt_i is the RTT latched at the death verdict (§3.9 "Both ends"): a later, inflated published value does not
    /// move it; with no latch the published value is read; with neither, none (the cold start); a new generation
    /// clears the latch.
    #[test]
    fn rejoin_srtt_is_latched_at_the_death_verdict_and_cleared_at_a_new_generation() {
        let ms = Duration::from_millis;
        let publish = |v: &PathView, d: Duration| {
            v.rtt_us.store(d.as_micros() as u64, Relaxed);
            v.snap.store(true, Relaxed);
        };
        let v = PathView::new(0, "server");
        assert_eq!(v.rejoin_srtt(), None, "nothing published, nothing latched: the cold start");
        v.latch_srtt();
        assert_eq!(v.rejoin_srtt(), None, "no publish to latch");
        publish(&v, ms(12));
        assert_eq!(v.rejoin_srtt(), Some(ms(12)), "no latch: the published value");
        v.latch_srtt();
        publish(&v, ms(500));
        assert_eq!(v.rejoin_srtt(), Some(ms(12)), "the latch, not the post-outage value");
        assert_eq!(rejoin_rtt0(v.rejoin_srtt(), &v.ctr), ms(12));
        assert_eq!(v.ctr.rj_rtt0_hi.load(Relaxed), 0);
        v.begin_generation(1, 2);
        assert_eq!(v.rejoin_srtt(), Some(ms(500)), "a new generation clears the latch");
    }

    fn wire(m: ControlMessage) -> Bytes {
        Bytes::from(WireMessage::Control(m).serialize().expect("serializes"))
    }

    /// Threading R1 (a): a drained inbound `Vec` the receiver returns is the
    /// very allocation the owner's next poll takes (same buffer, emptied,
    /// capacity kept), every take is counted as a hit or a miss, and the
    /// pool never holds more than `INBOUND_POOL_MAX` of them.
    #[test]
    fn a_recycled_inbound_vec_is_reused_and_the_pool_is_bounded() {
        use std::sync::atomic::Ordering::Relaxed;
        let view = PathView::new(7, "server");
        let mut v = view.take_inbound();
        assert!(v.capacity() >= INBOUND_BATCH_MAX && v.is_empty());
        assert_eq!((view.ctr.ib_hit.load(Relaxed), view.ctr.ib_miss.load(Relaxed)), (0, 1));
        let ping = WireMessage::deserialize(&wire(ControlMessage::Ping { timestamp_us: 1 })).unwrap();
        v.push((7, ping));
        let ptr = v.as_ptr();
        view.recycle_inbound(v);
        let v2 = view.take_inbound();
        assert_eq!(v2.as_ptr(), ptr, "the owner got the returned allocation back");
        assert!(v2.is_empty(), "returned batches are emptied");
        assert_eq!((view.ctr.ib_hit.load(Relaxed), view.ctr.ib_miss.load(Relaxed)), (1, 1));
        for _ in 0..INBOUND_POOL_MAX + 10 {
            view.recycle_inbound(Vec::with_capacity(4));
        }
        view.recycle_inbound(Vec::new()); // no capacity: nothing worth keeping
        let held = (0..INBOUND_POOL_MAX + 20).filter(|_| view.inbound_pool.lock().pop().is_some()).count();
        assert_eq!(held, INBOUND_POOL_MAX, "the pool is bounded");
    }

    /// An undecodable datagram is dropped and counted; its warning is rate-limited to the powers of two.
    #[test]
    fn undecodable_datagrams_are_counted() {
        let view = PathView::new(0, "client");
        let (mut rx, mut tx) = (InboundBatch::new(), InboundBatch::new());
        for _ in 0..5 {
            push_inbound(&mut rx, &mut tx, &view, false, 0, Bytes::from_static(b"not a raptorpath datagram"));
        }
        assert_eq!(view.ctr.undecodable.load(Relaxed), 5);
        assert!(rx.is_empty() && tx.is_empty());
    }

    /// Threading Q2 — the owner's inbound routing (`push_inbound`): one
    /// poll's TX-direction control datagrams (the client's acks, PathReport,
    /// Ping) go to the sender's lane, everything else to the receiver's, in
    /// arrival order within each lane. Absolute: exact lane contents.
    #[test]
    fn the_owner_routes_tx_control_to_the_sender_lane() {
        let view = PathView::new(3, "client");
        let (mut rx, mut tx) = (InboundBatch::new(), InboundBatch::new());
        let wa = |n: u64| ControlMessage::WindowAck {
            next_expected: n,
            received_above: 0,
            sack_ranges: Vec::new(),
            echo_send_timestamp_us: 0,
            jitter_us: 0,
            cumulative_received: 0,
            cum_expected: 0,
            cum_received: 0,
        };
        for d in [
            wire(wa(1)),
            wire(ControlMessage::GenerationDeficit { deficits: Vec::new() }),
            wire(ControlMessage::Ping { timestamp_us: 9 }),
            wire(wa(2)),
            wire(ControlMessage::Shutdown),
        ] {
            push_inbound(&mut rx, &mut tx, &view, false, 3, d);
        }
        let kinds = |b: &InboundBatch| -> Vec<String> {
            b.iter()
                .map(|(p, m)| {
                    assert_eq!(*p, 3);
                    match m {
                        WireMessage::Control(ControlMessage::WindowAck { next_expected, .. }) => {
                            format!("wa{next_expected}")
                        }
                        WireMessage::Control(ControlMessage::Ping { .. }) => "ping".into(),
                        WireMessage::Control(ControlMessage::GenerationDeficit { .. }) => "gd".into(),
                        WireMessage::Control(ControlMessage::Shutdown) => "shut".into(),
                        _ => "other".into(),
                    }
                })
                .collect()
        };
        assert_eq!(kinds(&tx), ["wa1", "ping", "wa2"], "the sender's lane");
        assert_eq!(kinds(&rx), ["gd", "shut"], "the receiver's lane");
    }
}

// Appended last so no existing line moves (release panic locations, sim-engine).
use crate::clock::ClockElapsed as _;

#[cfg(test)]
mod close_code_tests {
    use super::*;
    use quinn::ConnectionError as E;
    use quinn_proto::{ApplicationClose, ConnectionClose, TransportError, TransportErrorCode, VarInt};

    fn app(code: u64) -> E {
        E::ApplicationClosed(ApplicationClose { error_code: VarInt::from_u64(code).unwrap(), reason: Bytes::new() })
    }

    /// The close-code table of `leg-rejoin-owner-loop.md` §3.6, row by row: the codes, and the
    /// class of every `ConnectionError` variant a peer's close or a loss can produce.
    #[test]
    fn the_close_code_table() {
        // The numbers are wire values: pinned.
        for (c, n) in [
            (CloseCode::PathRemoved, 1),
            (CloseCode::SessionEnd, 2),
            (CloseCode::Replaced, 3),
            (CloseCode::Refused, 4),
            (CloseCode::Abandoned, 5),
            (CloseCode::Superseded, 6),
            (CloseCode::Dead, 7),
        ] {
            assert_eq!(c.code(), n);
            assert_eq!(CloseCode::from_code(n as u64), Some(c));
        }
        assert_eq!(CloseCode::from_code(0), None, "0 is quinn's implicit close, not ours");
        assert_eq!(CloseCode::from_code(8), None);

        use LossClass::*;
        let table: Vec<(&str, E, LostKind, LossClass)> = vec![
            ("0 implicit", app(0), LostKind::App(0), Death),
            ("1 PATH_REMOVED", app(1), LostKind::Closed(CloseCode::PathRemoved), Ended),
            ("2 SESSION_END", app(2), LostKind::Closed(CloseCode::SessionEnd), Ended),
            ("3 REPLACED", app(3), LostKind::Closed(CloseCode::Replaced), Death),
            ("4 REFUSED", app(4), LostKind::Closed(CloseCode::Refused), Death),
            ("5 ABANDONED", app(5), LostKind::Closed(CloseCode::Abandoned), Death),
            ("6 SUPERSEDED", app(6), LostKind::Closed(CloseCode::Superseded), Death),
            ("7 DEAD", app(7), LostKind::Closed(CloseCode::Dead), Death),
            ("any other code", app(77), LostKind::App(77), Death),
            ("TimedOut", E::TimedOut, LostKind::TimedOut, Death),
            ("Reset", E::Reset, LostKind::Reset, Death),
            ("TransportError", E::TransportError(TransportError { code: TransportErrorCode::INTERNAL_ERROR, frame: None, reason: "x".into() }), LostKind::TransportError, Death),
            (
                "ConnectionClosed",
                E::ConnectionClosed(ConnectionClose { error_code: TransportErrorCode::crypto(0x28), frame_type: None, reason: Bytes::new() }),
                LostKind::ConnectionClosed,
                Death,
            ),
            ("VersionMismatch", E::VersionMismatch, LostKind::VersionMismatch, Death),
            ("CidsExhausted", E::CidsExhausted, LostKind::CidsExhausted, Death),
            ("LocallyClosed", E::LocallyClosed, LostKind::LocallyClosed, Ignored),
        ];
        for (name, e, kind, class) in table {
            let got = LostKind::classify(&e);
            assert_eq!(got, kind, "{name}");
            assert_eq!(got.class(), class, "{name}");
        }
    }

    /// A generation's first error stands; a later generation replaces the record.
    #[test]
    fn the_loss_record_is_per_generation() {
        let v = PathView::new(0, "client");
        let n = tokio::sync::Notify::new();
        assert!(v.conn_lost().is_none());
        v.set_conn_lost(0, &E::TimedOut, &n);
        v.set_conn_lost(0, &E::Reset, &n);
        let r = v.conn_lost().unwrap();
        assert_eq!((r.gen, r.kind), (0, LostKind::TimedOut), "the first error of a generation stands");
        v.set_conn_lost(1, &app(3), &n);
        let r = v.conn_lost().unwrap();
        assert_eq!((r.gen, r.kind), (1, LostKind::Closed(CloseCode::Replaced)));
        v.set_conn_lost(0, &E::Reset, &n);
        assert_eq!(v.conn_lost().unwrap().gen, 1, "an older generation never replaces a newer record");
    }

    /// The window and flight gauges describe one generation: the swap zeroes the window and the in-flight reading
    /// and settles the bytes the old connection never saw acked or lost (sent - acked - lost) into `qlost`, so the
    /// live flight `sent - acked - lost` restarts at zero while every cumulative counter stays monotone.
    #[test]
    fn the_window_and_flight_gauges_are_per_generation() {
        let v = PathView::new(0, "client");
        let h = &v.hoff;
        h.qsent.store(10_000, Relaxed);
        h.qacked.store(6_000, Relaxed);
        h.qlost.store(1_000, Relaxed);
        h.qwin.store(48_000, Relaxed);
        h.qinfl.store(3_000, Relaxed);
        v.begin_generation(1, 2);
        assert_eq!((h.qwin.load(Relaxed), h.qinfl.load(Relaxed)), (0, 0), "the old window or flight survived the swap");
        let (s, a, l) = (h.qsent.load(Relaxed), h.qacked.load(Relaxed), h.qlost.load(Relaxed));
        assert_eq!((s, a, l), (10_000, 6_000, 4_000), "the unsettled flight is lost with its connection");
        assert_eq!(s - a - l, 0);
        // A leg with nothing in flight, or counters read mid-update (acked + lost above sent), saturates to zero.
        h.qacked.store(9_000, Relaxed);
        h.qlost.store(2_000, Relaxed);
        v.begin_generation(2, 3);
        assert_eq!(h.qlost.load(Relaxed), 2_000);
    }

    /// A controller's sends before its swap (its handshake, the first sends) are not in the gauges while another
    /// generation is current, but its acks and losses after the swap are: the new generation's flight `qf` must
    /// start at what the connection really has in flight, and acked + lost must never exceed sent.
    #[test]
    fn a_new_generations_pre_swap_sends_are_in_its_flight() {
        use quinn::congestion::{Controller, ControllerFactory};
        let view = PathView::with_hoff(0, "client", true);
        let h = &view.hoff;
        let qf = || h.qsent.load(Relaxed).saturating_sub(h.qacked.load(Relaxed).saturating_add(h.qlost.load(Relaxed)));
        let fac = Arc::new(RouteProbeFactory { inner: Arc::new(quinn::congestion::NewRenoConfig::default()), view: view.clone(), route_obs: true });
        let now = Instant::now();
        // quinn-proto offers no public RttEstimator constructor; the congestion controller under test ignores it.
        // SAFETY: every field (Durations, an Option<Duration>) is valid all-zero.
        let rtt: quinn_proto::RttEstimator = unsafe { std::mem::zeroed() };
        let mut first = fac.clone().build(now, 1200);
        view.begin_generation(0, 1);
        first.on_sent(now, 1200, 1);
        let mut second = fac.clone().build(now, 1200);
        // The new connection sends three packets before the swap; one of the old connection's is still in flight.
        for pn in 1..=3 {
            second.on_sent(now, 1200, pn);
        }
        assert_eq!(qf(), 1200, "pre-swap sends of the pending connection reached the live gauges");
        view.begin_generation(1, 2);
        assert_eq!(qf(), 3 * 1200, "the new generation starts with the flight it really has");
        // Two acked and one lost after the swap: nothing in flight, and acked + lost never exceeded sent.
        second.on_ack(now, now, 1200, false, &rtt);
        second.on_ack(now, now, 1200, false, &rtt);
        assert!(h.qacked.load(Relaxed) + h.qlost.load(Relaxed) <= h.qsent.load(Relaxed), "acked + lost above sent");
        assert_eq!(qf(), 1200);
        second.on_congestion_event(now, now, false, 1200);
        assert_eq!(qf(), 0);
        assert_eq!(h.qsent.load(Relaxed) - h.qacked.load(Relaxed) - h.qlost.load(Relaxed), 0, "the flight went negative");
        // A send after the swap counts once.
        second.on_sent(now, 1200, 4);
        assert_eq!(qf(), 1200);
    }

    /// The wire-RTT mirror's view cache is read from the map once per path epoch, answers like the transport's
    /// own read (the view's RTT; `None` for an unknown path or before the first publish), and follows a change.
    #[test]
    fn the_view_cache_refills_only_when_the_epoch_moves() {
        let v0 = PathView::new(0, "client");
        let v1 = PathView::new(1, "client");
        let mut b = TxBatch::new();
        let fills = std::cell::Cell::new(0);
        let fill = |views: Vec<(PathId, Arc<PathView>)>, b: &mut TxBatch, e: u64| {
            b.refresh_views(e, || {
                fills.set(fills.get() + 1);
                views
            });
        };
        fill(vec![(0, v0.clone()), (1, v1.clone())], &mut b, 0);
        fill(vec![], &mut b, 0);
        assert_eq!(fills.get(), 1, "same epoch: no refill");
        assert_eq!(b.cached_wire_rtt(0), None, "no publish yet");
        v1.rtt_us.store(7_000, Relaxed);
        v1.snap.store(true, Relaxed);
        assert_eq!(b.cached_wire_rtt(1), v1.rtt());
        assert_eq!(b.cached_wire_rtt(1), Some(Duration::from_micros(7_000)));
        assert_eq!(b.cached_wire_rtt(9), None, "unknown path");
        fill(vec![(0, v0)], &mut b, 1);
        assert_eq!(fills.get(), 2);
        assert_eq!(b.cached_wire_rtt(1), None, "a removed path drops out at the new epoch");
    }

    /// The swap's fold into `hoff.qlost` (bytes, read only as the flight `qf`) is not wire loss: the `[DIAG]`
    /// `qlost` column and the loss packet counters read `lost_packets`, which the swap leaves alone.
    #[test]
    fn the_swap_fold_does_not_touch_the_reported_loss_counters() {
        let v = PathView::new(0, "client");
        v.lost_packets.store(17, Relaxed);
        v.hoff.qsent.store(9_000, Relaxed);
        v.begin_generation(1, 2);
        assert_eq!(v.lost_packets.load(Relaxed), 17, "the swap changed the packets-lost reading");
        assert_eq!(v.hoff.qlost.load(Relaxed), 9_000);
    }

    /// The dead level has two writers and neither overwrites the other: the engine's `false` does not clear the
    /// owner's own read of a lost generation, a death is counted once on the combined edge however it was learnt,
    /// and an engine `dead` older than the current generation is ignored.
    #[test]
    fn the_dead_level_merges_the_engines_and_the_owners_reads() {
        let mut l = LegLevel::default();
        assert!(!l.rise() && !l.dead());
        // The owner reads the loss first; the engine's H follows: one death.
        l.lost();
        assert!(l.dead() && l.rise());
        l.engine(true, 0, 0);
        assert!(l.dead() && !l.rise(), "the engine's level for an already dead leg is not a second death");
        // The engine's `false` (a retry or its own revival) does not clear the owner's loss.
        l.engine(false, 0, 0);
        assert!(l.dead() && !l.rise());
        // The swap clears both; a dead tagged with the replaced generation is dropped, one of the new one counts.
        l.swap();
        assert!(!l.dead() && !l.rise());
        l.engine(true, 0, 1);
        assert!(!l.dead() && !l.rise(), "a stale dead revived the swapped leg");
        l.engine(false, 1, 1); // the engine's revive for the swap landed
        l.engine(true, 1, 1);
        assert!(l.dead() && l.rise());
        // The engine's `false` clears its own level.
        l.engine(false, 1, 1);
        assert!(!l.dead() && !l.rise());
        l.engine(true, 1, 1);
        assert!(l.rise(), "a new engine death after a recovery is a new death");
    }

    /// A swap off a dead leg issues the engine's revive, which the engine processes later: until its own `false`
    /// arrives, a `dead` tagged with the new generation is the pre-revive reading, not a second death.
    #[test]
    fn a_dead_read_before_the_engines_revive_lands_is_not_a_second_death() {
        let mut l = LegLevel::default();
        l.engine(true, 0, 0);
        assert!(l.rise(), "the death");
        l.swap();
        assert!(!l.dead() && !l.rise());
        // The report task read the new generation while the engine's `active` was still false.
        l.engine(true, 1, 1);
        assert!(!l.dead() && !l.rise(), "the pre-revive dead counted as a second death");
        // The engine revived: its `false`; a death after that is a new one, counted once.
        l.engine(false, 1, 1);
        assert!(!l.dead() && !l.rise());
        l.engine(true, 1, 1);
        assert!(l.dead() && l.rise());
        assert!(!l.rise());
        // A swap off a live leg issues no revive: the engine's first death of the generation counts at once.
        l.engine(false, 1, 1);
        l.rise();
        l.swap();
        l.engine(true, 2, 2);
        assert!(l.dead() && l.rise());
        // The owner's own read of a lost generation also issues a revive at the swap.
        l.swap();
        assert!(!l.rise());
        l.lost();
        assert!(l.rise());
        l.swap();
        l.engine(true, 3, 3);
        assert!(!l.dead(), "the revive after an own-read death is pending too");
    }
}

/// Test seams that need the owner's private items. At the end of the file: the source pins read the file up to
/// its first `#[cfg(test)]`.
#[cfg(test)]
pub(crate) mod test_seam {
    use super::*;

    /// Test seam: the client's rejoin Handshake (the exporter-bound proof, `client_handshake`) on a QUIC connection
    /// the test dialled itself, so a test can hold a rejoin between its QUIC handshake and its proof.
    pub(crate) async fn test_rejoin_handshake(
        raw: quinn::Connection,
        path: PathId,
        symbol_size: u16,
        token: session::Token,
    ) -> anyhow::Result<()> {
        OWNER
            .scope(path, async move {
                let conn = OwnedConn::new(raw, path, PathView::new(path, "client"));
                let session = Arc::new(Session::new(session::Psk::insecure()));
                session.adopt(token);
                client_handshake(&conn, path, symbol_size, &session).await.map(|_| ())
            })
            .await
    }
}
