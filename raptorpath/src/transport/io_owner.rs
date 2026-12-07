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
//! `select!`; the uni-stream read and the control-stream write are each ONE
//! pending future slot in it (cold: every 2 s), not a sub-executor.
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
use crate::scheduler::PathId;

/// Test seam (default 0 = off, no effect): the number of client-side
/// `WindowStart` control datagrams the owner silently drops before
/// `send_datagram`. Reproduces "the one-shot announce was lost" (status,
/// Engine defect F2) in an in-process loopback. Set only by tests.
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

/// Minimum age of the owner's full [`PathView`] snapshot (`stats()` +
/// `max_datagram_size()`) before an owner poll that did I/O refreshes it.
/// It is NOT a timer: the refresh rides on activity, so an idle owner never
/// wakes for it.
///
/// Provenance: tokio's timer resolution — every deadline is rounded up to
/// the next millisecond (tokio 1.50 `time/source.rs`), so no timer-clocked
/// reader can observe a snapshot fresher than 1 ms; every reader of the full
/// snapshot is clocked at ≥ 250 ms (`[DIAG]`, `[CTLD]`, `[WEDGE]`, the 2 s
/// report). The per-ack reader (`wire_rtt` under `RWM_COPA_WIRE`) is
/// refreshed every owner poll instead.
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
/// Two switches, fixed at construction. `on` (`RWM_DIAG` or `RWM_HOFF_GATE`)
/// counts what the gate's law reads: `staged`/`staged_bytes` (counted in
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
    /// Read-only after construction.
    pub on: bool,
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
    /// `RWM_HOFF_QWIN_AFTER` witness (gauge; current controller only, counted with the switch on): ack ends whose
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
    // ── variant F1 (`RWM_HOFF_TIMER_WANTED`): written by the producer on edges ──
    /// The producer's last look found this path closed (B ≥ β): the owner's
    /// republish timer is wanted. Read by the owner once per poll under F1.
    pub wanted: AtomicBool,
    /// Nudges the producer sent on a false → true edge of `wanted` (gauge).
    pub nudges: AtomicU64,
    _p6: LinePad,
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
    /// `on`: the law inputs count (the gate or `RWM_DIAG`); `gauge`: the
    /// `[HOFF]`-only counters count too (`RWM_DIAG`). `gauge` implies `on`.
    pub fn new(on: bool, gauge: bool) -> Self {
        Self { on: on || gauge, gauge, ..Self::default() }
    }

    /// One staged datagram of `bytes` and kind `kind` (see [`TxBatch::stage`]).
    pub(crate) fn count_stage(&self, kind: SendKind, bytes: usize) {
        if self.on {
            self.staged.fetch_add(1, Relaxed);
            self.staged_bytes.fetch_add(bytes as u64, Relaxed);
            if self.gauge {
                self.staged_kind[kind as usize].fetch_add(1, Relaxed);
            }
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
    /// The runtime the owner runs on (`main`: the owner is a task on the
    /// main runtime).
    pub rt: String,
    /// quinn's RTT (µs), refreshed every owner poll under `RWM_COPA_WIRE` and
    /// with every full snapshot otherwise.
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
    /// Emptied batch `Vec`s, returned by the owner for the producers' reuse.
    pool: parking_lot::Mutex<Vec<Vec<Bytes>>>,
    /// Emptied inbound batch `Vec`s, returned by the receiver (threading R1)
    /// so the owner's next poll fills a warm `Vec` instead of growing a new
    /// one from zero capacity. Bounded: see [`INBOUND_POOL_MAX`].
    inbound_pool: parking_lot::Mutex<Vec<InboundBatch>>,
    /// The path's QUIC connection is terminally lost (quinn's
    /// `ConnectionError`, Display). Set once, by the owner, the first time
    /// `read_datagram` fails; never cleared.
    conn_lost: std::sync::OnceLock<String>,
}

impl PathView {
    pub fn new(path: PathId, side: &'static str, rt: String) -> Arc<Self> {
        let hoff = HoffCounters::new(crate::gates::get().hoff_gate, crate::gates::get().diag);
        Self::with_hoff(path, side, rt, hoff)
    }

    /// [`Self::new`] with the `[HOFF]` counters given (a test turns them on without the gate).
    pub(crate) fn with_hoff(path: PathId, side: &'static str, rt: String, hoff: HoffCounters) -> Arc<Self> {
        static SERIAL: AtomicU64 = AtomicU64::new(1);
        let v = Arc::new(Self {
            path,
            serial: SERIAL.fetch_add(1, Relaxed),
            side,
            rt,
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
            hoff,
            app_read: AtomicU64::new(0),
            readers_started: AtomicBool::new(false),
            ctr: OwnerCounters::default(),
            owner_thread: AtomicU64::new(0),
            drv_on: AtomicU64::new(0),
            drv_off: AtomicU64::new(0),
            pool: parking_lot::Mutex::new(Vec::new()),
            inbound_pool: parking_lot::Mutex::new(Vec::new()),
            conn_lost: std::sync::OnceLock::new(),
        });
        registry().lock().push(Arc::downgrade(&v));
        v
    }

    /// Why the path's QUIC connection is lost, `None` while it lives.
    pub fn conn_lost(&self) -> Option<&str> {
        self.conn_lost.get().map(String::as_str)
    }

    /// Owner only: record the terminal connection error and wake
    /// `QuicTransport::all_connections_lost`.
    fn set_conn_lost(&self, e: &quinn::ConnectionError, lost: &tokio::sync::Notify) {
        let _ = self.conn_lost.set(e.to_string());
        lost.notify_waiters();
    }

    /// quinn's RTT for this path, `None` before the first publish.
    pub fn rtt(&self) -> Option<Duration> {
        self.snap
            .load(Relaxed)
            .then(|| Duration::from_micros(self.rtt_us.load(Relaxed)))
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
        self.pool.lock().pop().unwrap_or_default()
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

    fn recycle(&self, mut v: Vec<Bytes>) {
        v.clear();
        if v.capacity() > 0 {
            self.pool.lock().push(v);
        }
    }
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
        Box::new(RouteProbe {
            inner: self.inner.clone().build(now, current_mtu),
            view: self.view.clone(),
            route_obs: self.route_obs,
            last_qwin: 0,
            qwin_after: crate::gates::get().hoff_qwin_after,
        })
    }
}

struct RouteProbe {
    inner: Box<dyn quinn::congestion::Controller>,
    view: Arc<PathView>,
    route_obs: bool,
    /// The last window stored to `hoff.qwin`: the atomic is written only on change,
    /// so the gate's reader does not miss on a line the driver rewrote per ack.
    last_qwin: u64,
    /// `RWM_HOFF_QWIN_AFTER`: publish `qwin` after the inner `on_end_acks`.
    qwin_after: bool,
}

impl RouteProbe {
    /// Publish the inner controller's window to `hoff.qwin` (a law input) if it changed.
    /// The one store site: `RWM_HOFF_QWIN_AFTER` moves the call, not the store.
    fn store_qwin(&mut self) {
        let h = &self.view.hoff;
        if h.on {
            let w = self.inner.window();
            if w != self.last_qwin {
                h.qwin.store(w, Relaxed);
                self.last_qwin = w;
            }
        }
    }
}

impl quinn::congestion::Controller for RouteProbe {
    fn on_sent(&mut self, now: Instant, bytes: u64, last_packet_number: u64) {
        let h = &self.view.hoff;
        if h.gauge {
            h.qsent.fetch_add(bytes, Relaxed);
        }
        if self.route_obs {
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
        let h = &self.view.hoff;
        if h.gauge {
            h.qacked.fetch_add(bytes, Relaxed);
        }
        self.inner.on_ack(now, sent, bytes, app_limited, rtt)
    }

    fn on_end_acks(
        &mut self,
        now: Instant,
        in_flight: u64,
        app_limited: bool,
        largest_packet_num_acked: Option<u64>,
    ) {
        if !self.qwin_after {
            self.store_qwin();
        }
        let h = &self.view.hoff;
        if h.gauge {
            h.qinfl.store(in_flight, Relaxed);
            h.end_acks.fetch_add(1, Relaxed);
            if app_limited {
                h.app_limited_acks.fetch_add(1, Relaxed);
            }
        }
        let w0 = (self.qwin_after && self.view.hoff.gauge).then(|| self.inner.window());
        self.inner
            .on_end_acks(now, in_flight, app_limited, largest_packet_num_acked);
        if self.qwin_after {
            if let Some(w0) = w0 {
                let h = &self.view.hoff;
                h.qwa_ends.fetch_add(1, Relaxed);
                if self.inner.window() != w0 {
                    h.qwa_moved.fetch_add(1, Relaxed);
                }
            }
            self.store_qwin();
        }
    }

    fn on_congestion_event(
        &mut self,
        now: Instant,
        sent: Instant,
        is_persistent_congestion: bool,
        lost_bytes: u64,
    ) {
        let h = &self.view.hoff;
        if h.gauge {
            h.qlost.fetch_add(lost_bytes, Relaxed);
        }
        self.inner
            .on_congestion_event(now, sent, is_persistent_congestion, lost_bytes)
    }

    fn on_mtu_update(&mut self, new_mtu: u16) {
        self.inner.on_mtu_update(new_mtu)
    }

    fn window(&self) -> u64 {
        self.inner.window()
    }

    fn metrics(&self) -> quinn_proto::congestion::ControllerMetrics {
        self.inner.metrics()
    }

    fn clone_box(&self) -> Box<dyn quinn::congestion::Controller> {
        Box::new(RouteProbe { inner: self.inner.clone_box(), view: self.view.clone(), route_obs: self.route_obs, last_qwin: self.last_qwin, qwin_after: self.qwin_after })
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
    Send { lane: Lane, dgrams: Vec<Bytes> },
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
    Connect { peer: SocketAddr, reply: oneshot::Sender<anyhow::Result<u16>> },
    Accept { reply: oneshot::Sender<anyhow::Result<u16>> },
    /// Close the connection and end the owner.
    Close,
    /// Variant F1: the producer's look just turned `hoff.wanted` true. Carries
    /// nothing; the owner's poll that drains it evaluates the republish rule.
    Nudge,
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

    fn rtt(&self) -> Duration {
        self.enter("rtt");
        self.raw.rtt()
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

    fn close(&self, reason: &[u8]) {
        self.enter("close");
        self.raw.close(0u32.into(), reason);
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

    /// ADR-0010 handshake, server side. Returns the peer's handshake.
    async fn accept_handshake(&self, local: &Handshake) -> anyhow::Result<Handshake> {
        self.enter("accept_bi");
        let (mut send, mut recv) = self.raw.accept_bi().await?;
        let mut len_buf = [0u8; 4];
        recv.read_exact(&mut len_buf).await?;
        let len = u32::from_be_bytes(len_buf) as usize;
        if len > 10_000 {
            anyhow::bail!("handshake too large: {len} bytes");
        }
        let mut buf = vec![0u8; len];
        recv.read_exact(&mut buf).await?;
        let peer = Handshake::deserialize(&buf)?;
        let data = local.serialize()?;
        send.write_all(&(data.len() as u32).to_be_bytes()).await?;
        send.write_all(&data).await?;
        send.finish()?;
        info!(
            local_version = local.version,
            peer_version = peer.version,
            peer_path_id = peer.path_id,
            "handshake complete (server)"
        );
        Ok(peer)
    }
}

/// Our handshake. `symbol_size` is the sender's REAL source-symbol size (v10;
/// through v9 a constant 1200), so a peer can tell which size our symbols have.
fn local_handshake(path_id: PathId, symbol_size: u16) -> Handshake {
    Handshake { version: PROTOCOL_VERSION, max_block_size: 64 * 1024, symbol_size, path_id }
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
    let ep = Endpoint::new(crate::clock::endpoint_config(&mut runtime, role, path_id), server_config, sock, runtime)?;
    Ok((ep, probe, grant))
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
    let ep = match bind_endpoint(a.path, a.bind, a.server_config.take(), a.deep) {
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
    //    this runtime.
    let mut early_readers: Option<Readers> = None;
    let conn = loop {
        let Some(cmd) = a.cmd_rx.recv().await else { return };
        let (res, reply) = match cmd {
            IoCmd::Connect { peer, reply } => (connect(&ep, &a, peer).await, reply),
            IoCmd::Accept { reply } => (accept(&ep, &a).await, reply),
            IoCmd::Close => return,
            IoCmd::Nudge => continue,
            IoCmd::Stream { reply, .. } => {
                let _ = reply.send(Err(anyhow::anyhow!("path {} is not connected", a.path)));
                continue;
            }
            IoCmd::Send { dgrams, .. } => {
                a.view.ctr.orphaned.fetch_add(dgrams.len() as u64, Relaxed);
                a.view.hoff.dropped.fetch_add(dgrams.len() as u64, Relaxed);
                continue;
            }
            IoCmd::StartReaders { msg_tx, ctrl_tx, sender_tx } => {
                early_readers = Some(Readers { msg_tx, ctrl_tx, sender_tx });
                continue;
            }
        };
        match res {
            Ok((c, peer_symbol_size)) => {
                let _ = reply.send(Ok(peer_symbol_size));
                break c;
            }
            Err(e) => {
                let _ = reply.send(Err(e));
            }
        }
    };
    serve(a, &conn, early_readers).await;
    drop(conn);
    drop(ep);
}

/// A peer whose handshake announces a size outside the range this build
/// emits is refused at connect (ADR-0078).
fn check_peer_symbol_size(size: u16) -> anyhow::Result<u16> {
    crate::net::reconcile_peer_symbol_size(&[size])
}

async fn connect(ep: &Endpoint, a: &OwnerArgs, peer: SocketAddr) -> anyhow::Result<(OwnedConn, u16)> {
    let raw = ep.connect(peer, "raptorpath")?.await?;
    let conn = OwnedConn::new(raw, a.path, a.view.clone());
    let peer_hs = conn.perform_handshake(&local_handshake(a.path, a.symbol_size)).await?;
    info!(path_id = a.path, %peer, local_symbol_size = a.symbol_size,
        peer_symbol_size = peer_hs.symbol_size, "connected and handshake complete");
    let size = check_peer_symbol_size(peer_hs.symbol_size)?;
    Ok((conn, size))
}

async fn accept(ep: &Endpoint, a: &OwnerArgs) -> anyhow::Result<(OwnedConn, u16)> {
    let incoming = ep.accept().await.ok_or_else(|| anyhow::anyhow!("endpoint closed"))?;
    let raw = incoming.await?;
    let conn = OwnedConn::new(raw, a.path, a.view.clone());
    let peer_hs = conn.accept_handshake(&local_handshake(a.path, a.symbol_size)).await?;
    info!(path_id = a.path, remote = %conn.remote_address(), local_symbol_size = a.symbol_size,
        peer_symbol_size = peer_hs.symbol_size, "accepted with handshake");
    let size = check_peer_symbol_size(peer_hs.symbol_size)?;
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

/// The owner's steady state: one loop around one `select!`.
async fn serve(mut a: OwnerArgs, conn: &OwnedConn, early_readers: Option<Readers>) {
    let path = a.path;
    let view = a.view.clone();
    let ctr = &view.ctr;
    let copa_wire = crate::scheduler::copa_wire_active();
    let mut cmds: Vec<IoCmd> = Vec::with_capacity(IO_CHANNEL_DEPTH);
    let mut readers: Option<Readers> = None;
    if let Some(r) = early_readers {
        view.readers_started.store(true, Relaxed);
        readers = Some(r);
    }
    let mut reader_dead = false;
    let mut inbound: InboundBatch = view.take_inbound();
    // Threading Q2: the same poll's TX-direction control datagrams, for the
    // sender.
    let mut inbound_tx: InboundBatch = Vec::new();
    let mut ctrl_pending: Option<(PathId, WireMessage)> = None;
    // The back-pressure witness's clocks (`RWM_RTOBS=2`): when the held
    // inbound / ack batch first found its channel full.
    let mut rx_full_at: Option<Instant> = None;
    let mut ack_full_at: Option<Instant> = None;
    let mut uni: Option<BoxFut<'_, Result<Option<WireMessage>, ()>>> = None;
    let mut uni_dead = false;
    let mut streams: VecDeque<(Bytes, oneshot::Sender<anyhow::Result<()>>)> = VecDeque::new();
    let mut stream_fut: Option<BoxFut<'_, anyhow::Result<()>>> = None;
    let mut stream_reply: Option<oneshot::Sender<anyhow::Result<()>>> = None;
    // The L0 shim's per-path FIFO release queue (release µs on the shim's
    // clock, datagram) — it lives here so its delayed sends are the owner's.
    let mut shim_q: VecDeque<(u64, Bytes)> = VecDeque::new();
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
    // without inbound traffic. Off unless `RWM_HOFF_GATE`: an idle owner never wakes.
    // It shares the shim's timer arm (below): a further `select!` branch would
    // change tokio's seeded start draw, and with it every sim trace, arm off
    // (`docs/derivations/sim-engine.md`).
    let hoff_gate = crate::gates::get().hoff_gate;
    // Variant F1 (`RWM_HOFF_TIMER_WANTED`): arm only while the producer's last look was closed.
    let timer_wanted = crate::gates::get().hoff_timer_wanted;
    // Variant F2 (`RWM_HOFF_TIMER_FOLLOW`): a full publish re-arms the timer from itself.
    let timer_follow = crate::gates::get().hoff_timer_follow;
    let mut republish: Option<(Instant, tokio::time::Instant)> = None;
    // The republish timer fired in this loop pass (for the idle-wake gauge).
    let mut timer_fired = false;
    publish(conn, &view, true, copa_wire);

    loop {
        view.owner_thread.store(thread_token(), Relaxed);
        if readers.is_some() && !uni_dead && uni.is_none() && ctrl_pending.is_none() {
            uni = Some(Box::pin(conn.read_uni()));
        }
        if stream_fut.is_none() {
            if let Some((data, reply)) = streams.pop_front() {
                stream_fut = Some(Box::pin(async move {
                    tokio::time::timeout(CONTROL_SEND_TIMEOUT, conn.write_uni(data))
                        .await
                        .map_err(|_| anyhow::anyhow!("control stream send timed out (stream credit?)"))?
                }));
                stream_reply = Some(reply);
            }
        }
        // One timer arm for both the shim's next release and the republish timer.
        let want_dl = owner_timer_deadline(a.shim.as_ref(), shim_q.front().map(|&(rel, _)| rel), republish.map(|(_, dl)| dl));
        if let Some(d) = want_dl {
            if armed_dl != Some(d) {
                shim_sleep.as_mut().reset(d);
                armed_dl = Some(d);
            }
        }
        let reading = readers.is_some() && !reader_dead && inbound.is_empty() && inbound_tx.is_empty();
        let mut close = false;
        // `[HOFF]` ℓ̂_o: the data-drain arm's work (start stamp, real clock).
        let mut t_work: Option<Instant> = None;
        tokio::select! {
            n = a.cmd_rx.recv_many(&mut cmds, IO_CHANNEL_DEPTH) => {
                if n == 0 {
                    break; // every producer handle is gone
                }
                ctr.drains.fetch_add(1, Relaxed);
                t_work = view.hoff.on.then(crate::clock::now);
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
                        IoCmd::Send { lane, mut dgrams } => {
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
                            for b in dgrams.drain(..) {
                                if lane == Lane::Ctrl && !a.is_server && test_drop_window_start(&b) {
                                    continue;
                                }
                                send_one(conn, &a, &mut shim_q, b);
                            }
                            view.recycle(dgrams);
                            dirty = true;
                        }
                        IoCmd::Stream { data, reply } => streams.push_back((data, reply)),
                        IoCmd::StartReaders { msg_tx, ctrl_tx, sender_tx } => {
                            view.readers_started.store(true, Relaxed);
                            readers = Some(Readers { msg_tx, ctrl_tx, sender_tx });
                            reader_dead = false;
                        }
                        IoCmd::Connect { reply, .. } | IoCmd::Accept { reply } => {
                            let _ = reply.send(Err(anyhow::anyhow!("path {path} is already connected")));
                        }
                        IoCmd::Close => close = true,
                        // F1: the rule below reads the new `wanted`. A nudge is
                        // activity: a view ≥ VIEW_REFRESH old is published now, so the
                        // timer arms from a fresh publish, not from a stale one that
                        // would fire at once and record a near-zero τ̂_o sample.
                        IoCmd::Nudge => dirty = true,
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
                        push_inbound(&mut inbound, &mut inbound_tx, &view, a.dg_audit, path, d);
                        // What quinn already buffered, in this poll, up to
                        // INBOUND_BATCH_MAX (the cap's binds are counted).
                        loop {
                            if inbound.len() + inbound_tx.len() >= INBOUND_BATCH_MAX {
                                ctr.rx_capped.fetch_add(1, Relaxed);
                                break;
                            }
                            match poll_once(conn.read_datagram()).await {
                                Some(Ok(d)) => push_inbound(&mut inbound, &mut inbound_tx, &view, a.dg_audit, path, d),
                                Some(Err(e)) => {
                                    error!(path_id = path, ?e, "datagram receive error");
                                    view.set_conn_lost(&e, &a.lost);
                                    reader_dead = true;
                                    break;
                                }
                                None => break,
                            }
                        }
                        section_end(ctr, sec);
                        deep_end(&ctr.k_read, dsec);
                        dirty = true;
                        // The sender's share first: an ack never waits behind
                        // the receiver's channel.
                        if !inbound_tx.is_empty() {
                            let n = inbound_tx.len() as u64;
                            let tx = &readers.as_ref().expect("reading implies readers").sender_tx;
                            match tx.try_send(std::mem::take(&mut inbound_tx)) {
                                Ok(()) => {
                                    ctr.ack_batches.fetch_add(1, Relaxed);
                                    ctr.ack_dgrams.fetch_add(n, Relaxed);
                                }
                                // Full: keep it; the reserve arm forwards it
                                // (reads pause meanwhile).
                                Err(mpsc::error::TrySendError::Full(b)) => {
                                    inbound_tx = b;
                                    if a.deep {
                                        ctr.ack_full.fetch_add(1, Relaxed);
                                        ack_full_at = Some(crate::clock::now());
                                    }
                                }
                                Err(mpsc::error::TrySendError::Closed(_)) => {}
                            }
                        }
                        if !inbound.is_empty() {
                            let n = inbound.len() as u64;
                            let tx = &readers.as_ref().expect("reading implies readers").msg_tx;
                            let fresh = view.take_inbound();
                            match tx.try_send(std::mem::replace(&mut inbound, fresh)) {
                                Ok(()) => {
                                    ctr.rx_batches.fetch_add(1, Relaxed);
                                    ctr.rx_dgrams.fetch_add(n, Relaxed);
                                }
                                // Full: keep the batch; the reserve arm
                                // forwards it (reads pause meanwhile, so
                                // quinn's own bounded buffer holds the rest).
                                Err(mpsc::error::TrySendError::Full(b)) => {
                                    view.recycle_inbound(std::mem::replace(&mut inbound, b));
                                    if a.deep {
                                        ctr.rx_full.fetch_add(1, Relaxed);
                                        rx_full_at = Some(crate::clock::now());
                                    }
                                }
                                Err(mpsc::error::TrySendError::Closed(_)) => {
                                    readers = None;
                                }
                            }
                        }
                    }
                    Err(e) => {
                        error!(path_id = path, ?e, "datagram receive error");
                        view.set_conn_lost(&e, &a.lost);
                        reader_dead = true;
                    }
                }
            }
            p = reserve_owned(readers.as_ref().map(|r| r.sender_tx.clone())), if !inbound_tx.is_empty() => {
                if let Some(t) = ack_full_at.take() {
                    ctr.ack_full_ns.fetch_add(t.clock_elapsed().as_nanos() as u64, Relaxed);
                }
                match p {
                    Some(permit) => {
                        ctr.ack_batches.fetch_add(1, Relaxed);
                        ctr.ack_dgrams.fetch_add(inbound_tx.len() as u64, Relaxed);
                        permit.send(std::mem::take(&mut inbound_tx));
                    }
                    // The sender is gone (the tunnel is ending): drop them.
                    None => inbound_tx.clear(),
                }
            }
            p = reserve_owned(readers.as_ref().map(|r| r.msg_tx.clone())), if !inbound.is_empty() => {
                if let Some(t) = rx_full_at.take() {
                    ctr.rx_full_ns.fetch_add(t.clock_elapsed().as_nanos() as u64, Relaxed);
                }
                match p {
                    Some(permit) => {
                        ctr.rx_batches.fetch_add(1, Relaxed);
                        ctr.rx_dgrams.fetch_add(inbound.len() as u64, Relaxed);
                        permit.send(std::mem::replace(&mut inbound, view.take_inbound()));
                    }
                    None => {
                        inbound.clear();
                        readers = None;
                    }
                }
            }
            r = async { uni.as_mut().expect("guarded").await }, if uni.is_some() => {
                uni = None;
                match r {
                    Ok(Some(m)) => ctrl_pending = Some((path, m)),
                    Ok(None) => {}
                    Err(()) => uni_dead = true,
                }
            }
            p = reserve_owned(readers.as_ref().map(|r| r.ctrl_tx.clone())), if ctrl_pending.is_some() => {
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
            _ = &mut shim_sleep, if !shim_q.is_empty() || republish.is_some() => {
                if republish.is_some_and(|(_, dl)| tokio::time::Instant::now() >= dl) {
                    // The hand-off gate's republish timer (paper §6.8) fired: publish below.
                    let (t0, _) = republish.take().expect("checked");
                    if view.hoff.gauge {
                        view.hoff.timer_wakes.fetch_add(1, Relaxed);
                    }
                    timer_fired = true;
                    let since = crate::net::hoff_gate::timer_wait_origin(timer_follow, t0, last_full);
                    view.hoff.timer_wait.record(since.clock_elapsed().as_nanos() as u64);
                }
                armed_dl = None;
                if let Some(shim) = a.shim.as_ref() {
                    let now = shim.now_us();
                    while shim_q.front().is_some_and(|(rel, _)| *rel <= now) {
                        let (_, b) = shim_q.pop_front().expect("front");
                        let ok = conn.send_datagram(b).is_ok();
                        if !ok {
                            view.hoff.dropped.fetch_add(1, Relaxed); // quinn refused it
                        } else if view.hoff.on {
                            view.hoff.handed.fetch_add(1, Relaxed);
                        }
                        shim.released(path, ok);
                    }
                }
                dirty = true;
            }
        }
        ctr.polls.fetch_add(1, Relaxed);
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
        if full || copa_wire {
            let sec = section_begin(a.gauge && full);
            let dsec = deep_begin(a.deep && full);
            publish(conn, &view, full, copa_wire);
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
        if crate::net::hoff_gate::publish_rearms(timer_follow, full) {
            republish = None; // F2: re-armed below from this publish, if still wanted
        }
        if hoff_gate
            && republish.is_none()
            && crate::net::hoff_gate::owner_republishes(
                crate::net::hoff_gate::owner_armed(timer_wanted, view.hoff.wanted.load(Relaxed)),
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
    publish(conn, &view, true, copa_wire);
    conn.close(b"path removed");
}

/// The owner's one sleep deadline: the earlier of the L0 shim's next release
/// (`shim_front`, in shim µs) and the republish timer's `republish_dl`; `None`
/// when neither is pending. Any further timer joins here.
fn owner_timer_deadline(
    shim: Option<&Arc<L0Netem>>,
    shim_front: Option<u64>,
    republish_dl: Option<tokio::time::Instant>,
) -> Option<tokio::time::Instant> {
    let shim_dl = match (shim, shim_front) {
        (Some(shim), Some(rel)) => Some(tokio::time::Instant::from_std(shim.deadline(rel))),
        _ => None,
    };
    [shim_dl, republish_dl].into_iter().flatten().min()
}

/// `reserve_owned` on an optional sender: `None` when absent or closed.
async fn reserve_owned<T>(tx: Option<mpsc::Sender<T>>) -> Option<mpsc::OwnedPermit<T>> {
    match tx {
        Some(tx) => tx.reserve_owned().await.ok(),
        None => std::future::pending().await,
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
        Err(e) => warn!(path_id = path, ?e, "failed to deserialize datagram"),
    }
}

/// `TEST_DROP_WINDOW_START`: true (and the budget spent) when `b` is a
/// `WindowStart` and the seam is armed. One relaxed load when unarmed.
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
fn send_one(conn: &OwnedConn, a: &OwnerArgs, shim_q: &mut VecDeque<(u64, Bytes)>, b: Bytes) {
    if let Some(shim) = a.shim.as_ref() {
        if let Some(rel) = shim.shape(a.path, a.is_server, b.len()) {
            shim_q.push_back((rel, b));
        } else {
            a.view.hoff.dropped.fetch_add(1, Relaxed); // shaped away before quinn
        }
        return;
    }
    let audit = &a.view.audit;
    if a.dg_audit {
        // Read before the send: quinn's eviction decision is taken against
        // the state on entry.
        let space = conn.datagram_send_buffer_space() as u64;
        audit.space.store(space, Relaxed);
        if space == 0 {
            audit.full.fetch_add(1, Relaxed);
        }
    }
    match conn.send_datagram(b) {
        Ok(()) => {
            if a.dg_audit {
                audit.handoff.fetch_add(1, Relaxed);
            }
            if a.view.hoff.on {
                a.view.hoff.handed.fetch_add(1, Relaxed);
            }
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

/// Publish the view: RTT (every call under `RWM_COPA_WIRE`), and the full
/// snapshot when `full`.
fn publish(conn: &OwnedConn, view: &PathView, full: bool, copa_wire: bool) {
    if full {
        // Space BEFORE tx, no hand between: an empty quinn queue then means
        // every handed datagram is either in `tx` or was discarded.
        let space = view.hoff.on.then(|| conn.datagram_send_buffer_space());
        let s = conn.stats();
        if let Some(space) = space {
            let h = &view.hoff;
            let found = crate::net::hoff_gate::quinn_discards_found(
                space,
                crate::transport::quic::DATAGRAM_SEND_BUFFER,
                h.handed.load(Relaxed),
                s.frame_tx.datagram,
                h.quinn_discards.load(Relaxed),
            );
            if found > 0 {
                h.quinn_discards.fetch_add(found, Relaxed);
            }
        }
        view.rtt_us.store(s.path.rtt.as_micros() as u64, Relaxed);
        view.frame_rx_dgram.store(s.frame_rx.datagram, Relaxed);
        view.frame_tx_dgram.store(s.frame_tx.datagram, Relaxed);
        view.cwnd.store(s.path.cwnd, Relaxed);
        view.cong_events.store(s.path.congestion_events, Relaxed);
        view.lost_packets.store(s.path.lost_packets, Relaxed);
        view.sent_packets.store(s.path.sent_packets, Relaxed);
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
    } else if copa_wire {
        view.rtt_us.store(conn.rtt().as_micros() as u64, Relaxed);
        view.snap.store(true, Relaxed);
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
}

struct Slot {
    path: PathId,
    io: PathIo,
    data: Vec<Bytes>,
    ctrl: Vec<Bytes>,
    /// F1: send the owner an [`IoCmd::Nudge`] at the flush if nothing else goes.
    nudge: bool,
}

impl TxBatch {
    pub fn new() -> Self {
        Self::default()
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
    ) -> anyhow::Result<()> {
        let i = self.slot(lookup, epoch, path)?;
        let s = &mut self.slots[i];
        if let Some(max) = s.io.view.max_datagram_size() {
            if b.len() > max {
                s.io.view.ctr.too_large_staged.fetch_add(1, Relaxed);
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
            Lane::Data => s.data.push(b),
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
                let data = io.view.take_vec();
                let ctrl = io.view.take_vec();
                self.slots.push(Slot { path, io, data, ctrl, nudge: false });
                self.slots.len() - 1
            }
        })
    }

    /// Variant F1: wake `path`'s owner at this flush. A batch for the path is
    /// nudge enough (the owner evaluates its rule after every drain); with none
    /// staged, the flush sends one [`IoCmd::Nudge`].
    pub(crate) fn nudge(&mut self, lookup: &dyn Fn(PathId) -> Option<PathIo>, epoch: u64, path: PathId) -> anyhow::Result<()> {
        let i = self.slot(lookup, epoch, path)?;
        self.slots[i].nudge = true;
        self.dirty = true;
        Ok(())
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
            if std::mem::take(&mut s.nudge) && s.data.is_empty() && s.ctrl.is_empty() {
                let _ = s.io.tx.send(IoCmd::Nudge).await;
            }
            for lane in [Lane::Data, Lane::Ctrl] {
                let v = match lane {
                    Lane::Data => &mut s.data,
                    Lane::Ctrl => &mut s.ctrl,
                };
                if v.is_empty() {
                    continue;
                }
                let fresh = s.io.view.take_vec();
                let dgrams = std::mem::replace(v, fresh);
                let n = dgrams.len() as u64;
                let cmd = IoCmd::Send { lane, dgrams };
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
                            let r = s.io.tx.send(cmd).await.map_err(|_| ());
                            c.fl_full_ns.fetch_add(t0.clock_elapsed().as_nanos() as u64, Relaxed);
                            r
                        }
                        Err(mpsc::error::TrySendError::Closed(_)) => Err(()),
                    }
                } else {
                    s.io.tx.send(cmd).await.map_err(|_| ())
                };
                if res.is_err() {
                    s.io.view.ctr.orphaned.fetch_add(n, Relaxed);
                    s.io.view.hoff.dropped.fetch_add(n, Relaxed);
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

    /// `qwin` after one `on_end_acks` that moves the window 10_000 -> 20_000:
    /// the old window by default, the new one under `RWM_HOFF_QWIN_AFTER`.
    fn qwin_after_one_end_acks(qwin_after: bool) -> u64 {
        use quinn::congestion::Controller;
        let view = PathView::with_hoff(0, "client", "main".to_string(), HoffCounters::new(true, false));
        let mut p = RouteProbe {
            inner: Box::new(StepCc { w: 10_000, next: 20_000 }),
            view: view.clone(),
            route_obs: false,
            last_qwin: 0,
            qwin_after,
        };
        p.on_end_acks(Instant::now(), 0, false, None);
        view.hoff.qwin.load(Relaxed)
    }

    #[test]
    fn qwin_is_published_before_the_inner_end_acks_by_default() {
        assert_eq!(qwin_after_one_end_acks(false), 10_000);
    }

    #[test]
    fn qwin_after_publishes_the_window_the_end_acks_just_set() {
        assert_eq!(qwin_after_one_end_acks(true), 20_000);
    }

    /// `(moved, ends)` of the `qwa` witness after one `on_end_acks` that moves the window.
    fn qwa_after_one_end_acks(qwin_after: bool, gauge: bool, current: bool) -> (u64, u64) {
        use quinn::congestion::Controller;
        let view = PathView::with_hoff(0, "client", gauge);
        view.current_ctrl.store(if current { 7 } else { 8 }, Relaxed);
        let mut p = RouteProbe {
            inner: Box::new(StepCc { w: 10_000, next: 20_000 }),
            view: view.clone(),
            serial: 7,
            pre: Arc::new(parking_lot::Mutex::new(PreSwap::default())),
            route_obs: false,
            qwin_after,
        };
        p.on_end_acks(Instant::now(), 0, false, None);
        (view.hoff.qwa_moved.load(Relaxed), view.hoff.qwa_ends.load(Relaxed))
    }

    #[test]
    fn qwa_counts_the_publishes_the_old_order_would_have_made_stale() {
        assert_eq!(qwa_after_one_end_acks(true, true, true), (1, 1));
        // Off, no gauge, or a stale controller: nothing counts.
        assert_eq!(qwa_after_one_end_acks(false, true, true), (0, 0));
        assert_eq!(qwa_after_one_end_acks(true, false, true), (0, 0));
        assert_eq!(qwa_after_one_end_acks(true, true, false), (0, 0));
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
        let view = PathView::new(7, "server", "main".to_string());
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

    /// Threading Q2 — the owner's inbound routing (`push_inbound`): one
    /// poll's TX-direction control datagrams (the client's acks, PathReport,
    /// Ping) go to the sender's lane, everything else to the receiver's, in
    /// arrival order within each lane. Absolute: exact lane contents.
    #[test]
    fn the_owner_routes_tx_control_to_the_sender_lane() {
        let view = PathView::new(3, "client", "main".to_string());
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
