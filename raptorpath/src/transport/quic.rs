//! QUIC transport implementation using quinn.
//!
//! Each path gets its own QUIC connection. We use:
//! - DATAGRAM frames for symbol data (unreliable, low overhead)
//! - A bidirectional stream for the handshake, and one unidirectional stream
//!   per reliable control message
//!
//! TLS modes:
//! - Default: self-signed cert, skip verification (dev/testing)

use super::io_owner::{
    self, InboundBatch, IoCmd, Lane, PathIo, PathView, TxBatch,
};
use super::l0_netem::L0Netem;
use super::rcvbuf::{self, RcvbufGrant};
use super::session::{Psk, Session};
use super::protocol::{ControlMessage, SymbolBatch, WireMessage};
use crate::scheduler::PathId;
use dashmap::DashMap;
use quinn::{ClientConfig, ServerConfig};
use rustls::pki_types::{CertificateDer, PrivatePkcs8KeyDer};
use std::net::SocketAddr;
use std::sync::Arc;
use std::time::Duration;
use tokio::sync::mpsc;
use tracing::{info, warn};

// ───────────────────────────────────────────────────────────────────────────
// QUIC substrate congestion-controller choice (env `RWM_QUIC_CC`, default
// unset ⇒ in-tree bbr_rs, ADR-0086; ADR-0054, paper §8.4).
//
// Why: quinn gates every packet send — including the DATAGRAM frames that
// carry all raptorpath wire symbols — on its own congestion window
// (quinn-proto connection/mod.rs "blocked by congestion control"). A
// loss-reactive Cubic window is a hard per-connection (= per-path) ceiling
// underneath raptorpath's loss-tolerant FEC/CC design on a GE-lossy path,
// so the default is BBR (since ADR-0086 the in-tree bbr_rs) and Cubic is the
// explicit opt-out. BBR takes a
// 0.95–0.96 share against a competing Cubic flow — mildly aggressive,
// within the deployed-BBRv1 envelope.
//   RWM_QUIC_CC=bbr          quinn BBR (the legacy default before ADR-0086)
//   RWM_QUIC_CC=bbr_rs       in-tree burst-robust BBR (transport/bbr_rs.rs:
//                            quinn's Bbr with the interval-guarded per-flight
//                            rate sampler; ADR-0054/0061; the default)
//   RWM_QUIC_CC=newreno
//   RWM_QUIC_CC=cubic        quinn stock Cubic (the fairness arm)
//   RWM_QUIC_CC=passthrough  our engine owns the window (see below)
// Unrecognized values warn and keep the bbr_rs default.
// Applied to both client and server configs (each direction's sends are
// governed by the sender-side controller of that connection).
//
// Passthrough (ADR-0062): substrate CC as policy. quinn's controller
// becomes a pass-through shim whose window() simply reads an
// Arc<AtomicU64> (bytes) that the raptorpath engine writes per path — the
// engine's own Copa-lite per-path cwnd becomes the congestion window of the
// substrate (per connection = per path), instead of min(app CC, quinn CC)
// double control. quinn's loss events are recorded (stats only), never acted
// on — loss handling is the FEC layer's job (paper §8); congestion safety is
// Copa's delay backoff, which the engine writes into the atomic. quinn's own
// pacer derives its rate from this window, so pacing stays consistent with
// the engine's cwnd. The atomic starts at PASSTHROUGH_INITIAL_WINDOW so the
// TLS handshake and pre-feed traffic are never starved before Copa's first
// cwnd write; connections that never get a Copa feed (ack-only reverse
// direction) simply keep that static window.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum QuicCcMode {
    /// Explicit `bbr`: quinn BBR — the legacy default (override).
    Bbr,
    /// Env unset/unrecognized/explicit `bbr_rs`: the in-tree burst-robust BBR
    /// (one changed mechanism vs quinn's: the bandwidth estimator — see
    /// transport/bbr_rs.rs module docs) — the shipped default.
    BbrRs,
    NewReno,
    /// Explicit `cubic`: quinn stock Cubic — the fairness arm.
    Cubic,
    Passthrough,
}

fn quic_cc_mode() -> QuicCcMode {
    quic_cc_mode_of(crate::gates::get().quic_cc.as_deref())
}

/// The mode a raw `RWM_QUIC_CC` value selects; unset is the bbr_rs default
/// (ADR-0086), `bbr` the legacy quinn controller.
pub(crate) fn quic_cc_mode_of(raw: Option<&str>) -> QuicCcMode {
    let Some(name) = raw else {
        return QuicCcMode::BbrRs;
    };
    match name.trim().to_ascii_lowercase().as_str() {
        "bbr" => QuicCcMode::Bbr,
        "bbr_rs" => QuicCcMode::BbrRs,
        "newreno" => QuicCcMode::NewReno,
        "cubic" => QuicCcMode::Cubic,
        "passthrough" => QuicCcMode::Passthrough,
        other => {
            warn!(%other, "RWM_QUIC_CC unrecognized — keeping the bbr_rs default");
            QuicCcMode::BbrRs
        }
    }
}

/// Initial pass-through window (bytes). Generous on purpose: it covers the
/// TLS handshake and the first RTTs before the engine's first Copa cwnd
/// write (a starved handshake would deadlock the tunnel), and it is the
/// permanent window for connections whose direction carries only control
/// traffic (no Copa feed). Once the engine writes, Copa owns the value.
const PASSTHROUGH_INITIAL_WINDOW: u64 = 256 * 1024;

/// Absolute floor for the pass-through window: never below two datagrams, so
/// a zero/garbage write can never wedge the connection entirely (ACK and
/// control packets keep flowing at a trickle).
const PASSTHROUGH_MIN_WINDOW_MTUS: u64 = 2;

/// Record-only counters for what quinn would have reacted to (RWM_DIAG-class
/// observability; never gates anything).
#[derive(Debug, Default)]
pub struct PassthroughCcStats {
    pub congestion_events: std::sync::atomic::AtomicU64,
    pub lost_bytes: std::sync::atomic::AtomicU64,
    pub persistent_congestion: std::sync::atomic::AtomicU64,
}

/// The pass-through `quinn::congestion::Controller`: `window()` reads the
/// shared atomic; every congestion signal is a recorded no-op.
struct PassthroughController {
    window: Arc<std::sync::atomic::AtomicU64>,
    stats: Arc<PassthroughCcStats>,
    mtu: u16,
}

impl quinn::congestion::Controller for PassthroughController {
    fn on_congestion_event(
        &mut self,
        _now: std::time::Instant,
        _sent: std::time::Instant,
        is_persistent_congestion: bool,
        lost_bytes: u64,
    ) {
        use std::sync::atomic::Ordering;
        self.stats.congestion_events.fetch_add(1, Ordering::Relaxed);
        self.stats.lost_bytes.fetch_add(lost_bytes, Ordering::Relaxed);
        if is_persistent_congestion {
            self.stats.persistent_congestion.fetch_add(1, Ordering::Relaxed);
        }
    }

    fn on_mtu_update(&mut self, new_mtu: u16) {
        self.mtu = new_mtu;
    }

    fn window(&self) -> u64 {
        self.window
            .load(std::sync::atomic::Ordering::Relaxed)
            .max(PASSTHROUGH_MIN_WINDOW_MTUS * self.mtu as u64)
    }

    fn clone_box(&self) -> Box<dyn quinn::congestion::Controller> {
        Box::new(Self {
            window: self.window.clone(),
            stats: self.stats.clone(),
            mtu: self.mtu,
        })
    }

    fn initial_window(&self) -> u64 {
        PASSTHROUGH_INITIAL_WINDOW
    }

    fn into_any(self: Box<Self>) -> Box<dyn std::any::Any> {
        self
    }
}

/// Factory handing every connection built from it the same per-path window
/// atomic (one factory per path/endpoint — per-connection = per-path).
struct PassthroughFactory {
    window: Arc<std::sync::atomic::AtomicU64>,
    stats: Arc<PassthroughCcStats>,
}

impl quinn::congestion::ControllerFactory for PassthroughFactory {
    fn build(
        self: Arc<Self>,
        _now: std::time::Instant,
        current_mtu: u16,
    ) -> Box<dyn quinn::congestion::Controller> {
        Box::new(PassthroughController {
            window: self.window.clone(),
            stats: self.stats.clone(),
            mtu: current_mtu,
        })
    }
}

fn quic_cc_factory(
) -> Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>> {
    match quic_cc_mode() {
        QuicCcMode::Bbr => {
            info!("quinn congestion controller: BBR (RWM_QUIC_CC=bbr; the legacy default, overridden by the bbr_rs default, ADR-0086)");
            Some(Arc::new(quinn::congestion::BbrConfig::default()))
        }
        QuicCcMode::BbrRs => {
            // Mechanism-liveness echo (docs/measurement-discipline.md rule
            // 1): the battery greps for "burst-robust BBR".
            info!(
                "RWM_QUIC_CC=bbr_rs (default): burst-robust BBR (in-tree controller, \
                 interval-guarded per-flight rate sampler — ADR-0061 family)"
            );
            let cfg = super::bbr_rs::BbrRsConfig::default();
            // Diagnostic arm echo (measurement-discipline rule 1).
            info!("RWM_BBR_PROBERTT_ROUNDS={} (bbr_rs ProbeRtt clean rounds)", cfg.probe_rtt_rounds());
            Some(Arc::new(cfg))
        }
        QuicCcMode::NewReno => {
            info!("RWM_QUIC_CC=newreno: quinn congestion controller overridden to NewReno");
            Some(Arc::new(quinn::congestion::NewRenoConfig::default()))
        }
        QuicCcMode::Cubic => {
            info!("RWM_QUIC_CC=cubic: quinn stock Cubic (legacy wire / fairness arm)");
            Some(Arc::new(quinn::congestion::CubicConfig::default()))
        }
        // Passthrough needs a per-path handle — built in cc_factory_for_path.
        QuicCcMode::Passthrough => None,
    }
}

/// The default `quic_idle_timeout`: how long a QUIC connection may be silent
/// before quinn closes it. quinn 0.11's own default (30 s), explicit so the
/// dead-peer fail-fast bound can cite it. Each end sets its own from the
/// `quic_idle_timeout` config option; quinn closes at the minimum of the two
/// (RFC 9000 §10.1), and the client's own value is T_end (ADR-0085 item 8).
pub const QUIC_IDLE_TIMEOUT: Duration = Duration::from_secs(30);

/// quinn's datagram send buffer, bytes. The I/O owner compares
/// `datagram_send_buffer_space()` with it to see quinn's queue empty (the
/// hand-off gate's discard accounting), so one constant feeds both.
pub(crate) const DATAGRAM_SEND_BUFFER: usize = 4 * 1024 * 1024;

/// The datagram send buffer the endpoints are configured with: the I/O
/// owner's drop-log replay (`transport::drop_log`) needs quinn's capacity.
/// `DATAGRAM_SEND_BUFFER`, or the `test-seams` override.
pub(crate) fn datagram_send_cap() -> usize {
    #[cfg(feature = "test-seams")]
    if let Some(n) = crate::test_seams::dgram_send_buffer_override() {
        return n;
    }
    DATAGRAM_SEND_BUFFER
}

/// A QUIC-based multipath transport.
///
/// Threading Q1: every path is served by its I/O owner
/// (`transport/io_owner.rs`), the only code that calls quinn for that path.
/// This struct holds, per path, the owner's channel and its published view —
/// never a `quinn::Connection` — plus the non-quinn per-path state (the
/// pass-through CC windows, the receive-buffer probe sockets).
pub struct QuicTransport {
    /// Per path: the owner's channel and its published view.
    paths: DashMap<PathId, PathIo>,
    /// Bumped on every path add/remove: producers' cached handles revalidate
    /// against it (`TxBatch`), so no map is read per datagram.
    epoch: std::sync::atomic::AtomicU64,
    /// Whether this transport is a server
    is_server: bool,
    /// L0 netem shim (env `RWM_L0_NETEM`; None = shipped path, byte-identical).
    l0_netem: Option<Arc<L0Netem>>,
    /// `RWM_QUIC_CC=passthrough`: the engine owns the substrate window.
    cc_passthrough: bool,
    /// Per-path pass-through window handles (bytes) — one per endpoint/path,
    /// created when that path's endpoint config is built; the engine writes
    /// its Copa cwnd here via `set_cc_window_bytes`.
    cc_windows: DashMap<PathId, Arc<std::sync::atomic::AtomicU64>>,
    /// Per-path record-only pass-through congestion stats (diagnostics).
    cc_stats: DashMap<PathId, Arc<PassthroughCcStats>>,
    /// `RWM_DIAG`: run the datagram send-queue audit in the owner. Resolved
    /// once, here, so the shipped default pays neither the extra
    /// connection-lock take nor the atomics.
    dg_audit: bool,
    /// Per path: a clone of the endpoint's UDP socket (same kernel socket,
    /// second fd), kept to read the socket's live `SO_RCVBUF` and its
    /// kernel drop count (`SO_MEMINFO`) — quinn does not expose the fd.
    /// Removed with the path so the port is released with the endpoint.
    rx_probe: DashMap<PathId, std::net::UdpSocket>,
    /// Per path: the `SO_RCVBUF` request and the read-back grant at bind
    /// (transport/rcvbuf.rs; echoed once as `[RCVBUF]`).
    rcvbuf_grants: DashMap<PathId, RcvbufGrant>,
    /// The main runtime, captured at construction: every owner is a task
    /// on it.
    rt: tokio::runtime::Handle,
    /// The driver-routing probe (`RWM_RTOBS`, or a test): wrap each path's
    /// congestion controller to record which thread quinn's driver polls on.
    route_probe: bool,
    /// The probe also counts the driver-thread witness (false when it is
    /// installed for the hand-off gate's window read alone).
    route_obs: bool,
    /// The lock-wait gauge's clock reads (`RWM_RTOBS`).
    gauge: bool,
    /// The local source-symbol size, announced in every path's handshake (v10).
    symbol_size: u16,
    /// This end's declared QUIC idle timeout (`quic_idle_timeout`), set on
    /// every endpoint's transport config; on the client it is T_end.
    idle_timeout: Duration,
    /// The size the peer's initial paths announced (0 until
    /// [`Self::set_peer_symbol_size`]); a path added at runtime must match it.
    peer_symbol_size: std::sync::atomic::AtomicU16,
    /// Notified by any owner whose connection is lost and by `end_session` (see
    /// [`QuicTransport::session_end`]).
    lost: Arc<tokio::sync::Notify>,
    /// Why the session ended, when the report tick says so (T_end).
    end_reason: Arc<parking_lot::Mutex<Option<String>>>,
    /// The session token and the refusal count (ADR-0085), shared by every path's owner.
    session: Arc<Session>,
    /// Per path: the owner's task, so the engine's end can wait for it and stop it (`shutdown`).
    owners: DashMap<PathId, tokio::task::JoinHandle<()>>,
}

/// The longest `shutdown` waits for an owner that was told to end.
const OWNER_EXIT_WAIT: Duration = Duration::from_secs(2);

/// The longest `end_all` waits for every owner's flush: the owners' own cap plus a margin.
const END_ALL_WAIT: Duration = Duration::from_millis(io_owner::END_FLUSH_CAP.as_millis() as u64 + 500);

impl QuicTransport {
    /// Create a new transport with endpoints bound to the given addresses, with this end's QUIC idle timeout
    /// and the pre-shared key every new session's Handshake proves (ADR-0088; [`Psk::insecure`] for
    /// `--insecure`). The key is explicit: nothing here defaults to the public one.
    ///
    /// Every path's owner is a task on the current (main) runtime.
    pub async fn with_idle_timeout(
        bind_addrs: &[SocketAddr],
        is_server: bool,
        symbol_size: u16,
        idle_timeout: Duration,
        psk: Psk,
    ) -> anyhow::Result<Self> {
        let g = crate::gates::get();
        // The gate alone installs the probe for its window read (`qwin`); the
        // driver-thread witness counts only under the instruments.
        Self::new_with_probe(
            bind_addrs,
            is_server,
            g.rtobs || g.diag || g.hoff_gate,
            g.rtobs || g.diag,
            symbol_size,
            idle_timeout,
            psk,
        )
        .await
    }

    /// [`Self::with_idle_timeout`] at the default idle timeout.
    pub async fn new(bind_addrs: &[SocketAddr], is_server: bool, symbol_size: u16, psk: Psk) -> anyhow::Result<Self> {
        Self::with_idle_timeout(bind_addrs, is_server, symbol_size, QUIC_IDLE_TIMEOUT, psk).await
    }

    /// The constructor, with the driver-thread witness switched apart from the routing probe itself
    /// (`route_obs` implies nothing unless `route_probe`).
    async fn new_with_probe(
        bind_addrs: &[SocketAddr],
        is_server: bool,
        route_probe: bool,
        route_obs: bool,
        symbol_size: u16,
        idle_timeout: Duration,
        psk: Psk,
    ) -> anyhow::Result<Self> {
        let cc_passthrough = quic_cc_mode() == QuicCcMode::Passthrough;
        if cc_passthrough {
            info!(
                initial_window = PASSTHROUGH_INITIAL_WINDOW,
                "RWM_QUIC_CC=passthrough: quinn congestion window is engine-owned (per path)"
            );
        }
        let t = Self {
            paths: DashMap::new(),
            epoch: std::sync::atomic::AtomicU64::new(0),
            is_server,
            l0_netem: L0Netem::from_env(),
            cc_passthrough,
            cc_windows: DashMap::new(),
            cc_stats: DashMap::new(),
            // Resolved once, at construction: the audit's per-datagram cost
            // (one connection-lock take for `datagram_send_buffer_space`)
            // must not exist on the shipped path. `RWM_DIAG` is already in
            // `RWM_FORWARD` and the `[GATES]` echo, so this adds no name to
            // the gate surface.
            dg_audit: crate::gates::get().diag,
            rx_probe: DashMap::new(),
            rcvbuf_grants: DashMap::new(),
            rt: tokio::runtime::Handle::current(),
            route_probe,
            route_obs,
            gauge: crate::gates::get().rtobs,
            symbol_size,
            idle_timeout,
            peer_symbol_size: std::sync::atomic::AtomicU16::new(0),
            lost: Arc::new(tokio::sync::Notify::new()),
            end_reason: Arc::new(parking_lot::Mutex::new(None)),
            session: Arc::new(Session::new(psk)),
            owners: DashMap::new(),
        };
        for (i, addr) in bind_addrs.iter().enumerate() {
            t.spawn_path(i as PathId, *addr).await?;
        }
        Ok(t)
    }

    /// Spawn `path_id`'s owner on the main runtime and wait until it has
    /// bound the path's endpoint there.
    async fn spawn_path(&self, path_id: PathId, bind_addr: SocketAddr) -> anyhow::Result<()> {
        let side = if self.is_server { "server" } else { "client" };
        let view = PathView::new(path_id, side);
        let mut cc = Self::cc_factory_for_path(
            self.cc_passthrough,
            &self.cc_windows,
            &self.cc_stats,
            path_id,
        );
        if self.route_probe {
            cc = cc.map(|inner| {
                Arc::new(io_owner::RouteProbeFactory { inner, view: view.clone(), route_obs: self.route_obs })
                    as Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>
            });
        }
        let transport = Self::rejoin_transport(self.is_server, cc.clone(), self.idle_timeout);
        let (server_config, client_config) = if self.is_server {
            let (server_config, _cert_der) = Self::generate_self_signed_config(cc, self.idle_timeout)?;
            info!(addr = %bind_addr, path_id, "server endpoint bound");
            (Some(server_config), None)
        } else {
            info!(addr = %bind_addr, path_id, "client endpoint bound");
            (None, Some(Self::make_client_config(cc, self.idle_timeout)))
        };
        let rejoin = Arc::new(io_owner::RejoinCfg {
            transport,
            client: client_config.clone(),
            server: server_config.clone(),
        });
        let (tx, cmd_rx) = mpsc::channel(io_owner::IO_CHANNEL_DEPTH);
        let (bound_tx, bound_rx) = tokio::sync::oneshot::channel();
        let args = io_owner::OwnerArgs {
            path: path_id,
            bind: bind_addr,
            server_config,
            client_config,
            view: view.clone(),
            cmd_rx,
            bound: Some(bound_tx),
            shim: self.l0_netem.clone(),
            is_server: self.is_server,
            dg_audit: self.dg_audit,
            gauge: self.gauge,
            deep: crate::task_obs::deep(),
            lost: self.lost.clone(),
            symbol_size: self.symbol_size,
            session: self.session.clone(),
            rejoin,
        };
        let side = if self.is_server { "server" } else { "client" };
        let owner = self
            .rt
            .spawn(crate::task_obs::timed(format!("owner-{side}-p{path_id}"), io_owner::run_owner(args)));
        self.owners.insert(path_id, owner);
        let (probe, grant) = bound_rx
            .await
            .map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner ended before binding"))??;
        self.paths.insert(path_id, PathIo { tx, view });
        self.rx_probe.insert(path_id, probe);
        self.rcvbuf_grants.insert(path_id, grant);
        self.epoch.fetch_add(1, std::sync::atomic::Ordering::Release);
        Ok(())
    }

    /// The engine's side of a verified rejoin (ADR-0085 item 6): `stamp(path, wall_us)` records the verified
    /// Handshake read as an arrival; `revive(path)` wakes the sender after a death. Stamps taken before the
    /// call (the initial paths') are replayed.
    pub(crate) fn set_engine_hooks(
        &self,
        stamp: Arc<dyn Fn(u32, u64) + Send + Sync>,
        revive: Arc<dyn Fn(u32) + Send + Sync>,
        ended: Arc<dyn Fn(u32) + Send + Sync>,
    ) {
        self.session.set_hooks(stamp, revive, ended);
    }

    /// Hold the session `other` holds. For tests that stand several servers in for one: a runtime path's proof
    /// verifies only at a server that has the session (ADR-0085), and one server announces one symbol size.
    #[cfg(any(test, feature = "test-seams"))]
    #[doc(hidden)]
    pub fn use_session_of(&self, other: &QuicTransport) {
        if let Some(t) = other.session.token() {
            let _ = self.session.establish(t);
        }
    }

    /// Connections this end refused as a SERVER (a stranger's, ADR-0085, ADR-0088): a proof under neither the session's
    /// token nor the pre-shared key, a malformed or missing Handshake. A supersede is not counted. Zero on a client.
    pub fn refused_handshakes(&self) -> u64 {
        self.session.refused()
    }

    /// This end's declared QUIC idle timeout. On the client it is T_end, the
    /// silence after which the session ends (ADR-0085 item 8).
    pub fn idle_timeout(&self) -> Duration {
        self.idle_timeout
    }

    /// The path's owner handle (a cold lookup: producers cache it).
    fn io(&self, path_id: PathId) -> Option<PathIo> {
        self.paths.get(&path_id).map(|p| p.value().clone())
    }

    /// Bumped on every path add/remove: a cached read of the path set revalidates against it.
    pub(crate) fn path_epoch(&self) -> u64 {
        self.epoch.load(std::sync::atomic::Ordering::Acquire)
    }

    /// The path's published view.
    pub(crate) fn view(&self, path_id: PathId) -> Option<Arc<PathView>> {
        self.paths.get(&path_id).map(|p| p.value().view.clone())
    }

    /// The local-drop log of `path_id` (paper §11.3, the local-drop law):
    /// move the `path_seq`s of data datagrams that never reached the wire
    /// into `out`. A DashMap read and an uncontended lock per call.
    pub fn drain_local_drops(&self, path_id: PathId, out: &mut Vec<u64>) {
        if let Some(p) = self.paths.get(&path_id) {
            p.value().view.drops.drain_into(out);
        }
    }

    /// `[DIAG] ld<i>=<data>/<ctrl>/<rejected>/<staged> ldr<i>=<race>`: the
    /// local-drop counters of `path_id` (always counted; printed under
    /// `RWM_DIAG`).
    pub fn local_drop_counts(&self, path_id: PathId) -> Option<(u64, u64, u64, u64, i64)> {
        self.paths.get(&path_id).map(|p| p.value().view.drops.counts())
    }

    /// The `SO_RCVBUF` request and the kernel's grant for `path_id`'s
    /// endpoint socket, read back at bind.
    pub fn rcvbuf_grant(&self, path_id: PathId) -> Option<RcvbufGrant> {
        self.rcvbuf_grants.get(&path_id).map(|g| *g)
    }

    /// `path_id`'s endpoint socket's local address (from the probe clone).
    pub fn local_addr(&self, path_id: PathId) -> Option<SocketAddr> {
        self.rx_probe.get(&path_id)?.local_addr().ok()
    }

    /// `path_id`'s endpoint socket's live `SO_RCVBUF` (getsockopt now).
    pub fn rx_socket_rcvbuf(&self, path_id: PathId) -> Option<usize> {
        rcvbuf::recv_buffer_size(&*self.rx_probe.get(&path_id)?).ok()
    }

    /// `path_id`'s endpoint socket's kernel drop count (`sk_drops`,
    /// cumulative; unit: skbs, i.e. GRO superpackets — transport/rcvbuf.rs).
    /// `None` off Linux or without a socket; never a substituted zero.
    pub fn rx_socket_drops(&self, path_id: PathId) -> Option<u64> {
        rcvbuf::socket_drops(&*self.rx_probe.get(&path_id)?)
    }

    /// Per-path congestion-controller factory. Passthrough mode gets a
    /// per-path factory sharing that path's window atomic (per-connection =
    /// per-path: each endpoint serves exactly one path, and any reconnect on
    /// it correctly inherits the same engine-owned window); the other modes
    /// use the stock env-selected factory.
    fn cc_factory_for_path(
        cc_passthrough: bool,
        cc_windows: &DashMap<PathId, Arc<std::sync::atomic::AtomicU64>>,
        cc_stats: &DashMap<PathId, Arc<PassthroughCcStats>>,
        path_id: PathId,
    ) -> Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>> {
        if !cc_passthrough {
            return quic_cc_factory();
        }
        let window = cc_windows
            .entry(path_id)
            .or_insert_with(|| {
                Arc::new(std::sync::atomic::AtomicU64::new(PASSTHROUGH_INITIAL_WINDOW))
            })
            .clone();
        let stats = cc_stats
            .entry(path_id)
            .or_insert_with(|| Arc::new(PassthroughCcStats::default()))
            .clone();
        Some(Arc::new(PassthroughFactory { window, stats }))
    }

    /// Engine write side of the pass-through window: set path `path_id`'s
    /// substrate congestion window in bytes. No-op unless
    /// `RWM_QUIC_CC=passthrough` created a handle for this path.
    pub fn set_cc_window_bytes(&self, path_id: PathId, bytes: u64) {
        if !self.cc_passthrough {
            return;
        }
        if let Some(w) = self.cc_windows.get(&path_id) {
            w.store(bytes, std::sync::atomic::Ordering::Relaxed);
        }
    }

    /// Whether the pass-through substrate CC is active (the engine owns the
    /// per-path quinn window and should be feeding it).
    pub fn cc_passthrough_active(&self) -> bool {
        self.cc_passthrough
    }

    /// Packet-timed path RTT for `path_id` from quinn's RFC 9002 estimator
    /// (ADR-0062): measured at the QUIC packet layer — send of an
    /// ack-eliciting packet to receipt of its ACK, ack-delay corrected — so
    /// it excludes the sender's own app-layer store/reservoir dwell in the
    /// datagram queue (which sits before packetization). This is the
    /// wire clock for Copa's queue term d_q = wire_rtt − wire_RTTmin; the
    /// app-layer echo RTT stays with the reliability/tail machinery where
    /// end-to-end (pipeline-inclusive) delay is the right quantity.
    ///
    /// Threading Q1: read from the owner's published view (refreshed every
    /// owner poll under `RWM_COPA_WIRE`, every `VIEW_REFRESH` otherwise).
    pub fn wire_rtt(&self, path_id: PathId) -> Option<std::time::Duration> {
        self.view(path_id)?.rtt()
    }

    /// Mirror every leg's wire RTT into `sched` (see
    /// `Scheduler::mirror_wire_rtts`) through the producer's cached path
    /// views: the map is read only when the path epoch moved, not per call.
    pub(crate) fn mirror_wire_rtts(&self, out: &mut TxBatch, sched: &mut crate::scheduler::Scheduler) {
        let epoch = self.epoch.load(std::sync::atomic::Ordering::Acquire);
        out.refresh_views(epoch, || {
            self.paths.iter().map(|e| (*e.key(), e.value().view.clone())).collect()
        });
        sched.mirror_wire_rtts(|id| out.cached_wire_rtt(id));
    }

    /// Quinn-level DATAGRAM frame counters for `path_id`:
    /// `(datagram_frames_rx, datagram_frames_tx)` from `Connection::stats()`
    /// (the owner's published snapshot, ≤ `VIEW_REFRESH` old).
    ///
    /// Wedge forensics: `frame_rx.datagram` counts every DATAGRAM frame quinn
    /// accepted at the packet layer — before the app's read and before
    /// quinn's bounded incoming datagram buffer (which silently drops the
    /// oldest buffered datagram on overflow). If this counter advances while
    /// the app-level receive loop sees nothing, arriving datagrams are being
    /// destroyed between quinn's packet layer and the application (buffer
    /// overflow), not lost on the wire.
    pub fn datagram_frame_stats(&self, path_id: PathId) -> Option<(u64, u64)> {
        self.view(path_id)?.frame_stats()
    }

    /// Quinn substrate congestion gauge for `path_id` (a diagnosis
    /// instrument — read only at the RWM_DIAG print, never gates anything):
    /// `(cwnd_bytes, congestion_events, lost_packets, sent_packets)` from
    /// `Connection::stats().path` (the owner's published snapshot). Under the
    /// shipped BBR default the cwnd IS 2 × quinn's internal BtlBŵ × RTprop,
    /// so a cwnd many multiples of the true BDP·MTU is direct in-vivo
    /// evidence of the max-filter over-read.
    pub fn quinn_path_stats(&self, path_id: PathId) -> Option<(u64, u64, u64, u64)> {
        self.view(path_id)?.path_stats()
    }

    /// The `[QCC]` gauge for `path_id` (a diagnosis instrument, read only at
    /// the DIAG tick): `(gauge, last read ns, reads, mean ns)`. Only under
    /// `RWM_QUIC_CC=bbr_rs` (the only controller with a model to read); `None`
    /// before the owner's first read, which the call itself requests.
    pub(crate) fn qcc_gauge(&self, path_id: PathId) -> Option<(super::bbr_rs::Qcc, u64, u64, u64)> {
        if quic_cc_mode() != QuicCcMode::BbrRs {
            return None;
        }
        self.view(path_id)?.qcc_request()
    }

    /// L0 shim transit counters, None when the shim is off —
    /// (enq, ge_drops, tail_drops, sent_ok, send_errs, queued_now).
    pub fn l0_transit_stats(&self) -> Option<(u64, u64, u64, u64, u64, usize)> {
        self.l0_netem.as_ref().map(|s| s.transit_stats())
    }

    /// Read back the pass-through window (bytes) for diagnostics; None when
    /// passthrough is off or the path has no handle.
    pub fn cc_window_bytes(&self, path_id: PathId) -> Option<u64> {
        self.cc_windows
            .get(&path_id)
            .map(|w| w.load(std::sync::atomic::Ordering::Relaxed))
    }

    /// Record-only pass-through congestion stats for diagnostics:
    /// (congestion_events, lost_bytes, persistent_congestion).
    pub fn cc_passthrough_stats(&self, path_id: PathId) -> Option<(u64, u64, u64)> {
        use std::sync::atomic::Ordering;
        self.cc_stats.get(&path_id).map(|s| {
            (
                s.congestion_events.load(Ordering::Relaxed),
                s.lost_bytes.load(Ordering::Relaxed),
                s.persistent_congestion.load(Ordering::Relaxed),
            )
        })
    }

    /// Datagram send-queue audit readout for a path (`RWM_DIAG` only):
    /// `(handoff, full, err, space_bytes, tx_frames)`. `None` when the audit
    /// is off or the path has never sent a datagram — which is the off-value
    /// property: no audit, no gauge, rather than a gauge reading zero for two
    /// different reasons.
    ///
    /// `tx_frames` is quinn's `stats().frame_tx.datagram` from the owner's
    /// snapshot — DATAGRAM frames actually transmitted. See
    /// `io_owner::DatagramQueueAudit` for why `handoff − tx_frames` is the
    /// eviction estimate that does not depend on the `full` predicate.
    pub fn datagram_queue_stats(&self, path_id: PathId) -> Option<(u64, u64, u64, u64, u64)> {
        use std::sync::atomic::Ordering::Relaxed;
        if !self.dg_audit {
            return None;
        }
        let v = self.view(path_id)?;
        let a = &v.audit;
        let (handoff, err) = (a.handoff.load(Relaxed), a.err.load(Relaxed));
        if handoff + err == 0 {
            return None;
        }
        let tx_frames = v.frame_stats().map_or(0, |(_, tx)| tx);
        Some((handoff, a.full.load(Relaxed), err, a.space.load(Relaxed), tx_frames))
    }

    /// Receive-side datagram audit for a path (`RWM_DIAG` only):
    /// `(frame_rx, app_read)` — DATAGRAM frames quinn accepted at the packet
    /// layer, and datagrams the owner's reader read. `frame_rx − app_read`
    /// is what quinn's bounded incoming buffer dropped (oldest first) plus
    /// what is still buffered at the read: a local drop, which the loss
    /// tracker cannot tell from wire loss. `None` when the audit is off or
    /// the path's readers were never started.
    pub fn datagram_rx_audit(&self, path_id: PathId) -> Option<(u64, u64)> {
        if !self.dg_audit {
            return None;
        }
        let v = self.view(path_id)?;
        if !v.readers_started.load(std::sync::atomic::Ordering::Relaxed) {
            return None;
        }
        let read = v.app_read.load(std::sync::atomic::Ordering::Relaxed);
        let (frame_rx, _) = v.frame_stats()?;
        Some((frame_rx, read))
    }

    /// Record the size the peer's initial paths announced, which a path added
    /// at runtime must also announce.
    pub fn set_peer_symbol_size(&self, size: u16) {
        self.peer_symbol_size.store(size, std::sync::atomic::Ordering::Relaxed);
    }

    /// Connect to a peer on a specific path (in the path's owner). Returns the symbol size the peer announced in
    /// its handshake (range-checked there), or `None` when the first attempt heard nothing for T_a and was
    /// released (ADR-0089): the leg is not joined, and its owner keeps dialling. Any other end of the first
    /// attempt is an error, as before.
    pub async fn connect(&self, path_id: PathId, peer_addr: SocketAddr) -> anyhow::Result<Option<u16>> {
        self.connect_inner(path_id, peer_addr, false).await
    }

    /// [`Self::connect`] for a runtime path (`add_path`): one attempt, and a release leaves the leg idle.
    async fn connect_once(&self, path_id: PathId, peer_addr: SocketAddr) -> anyhow::Result<Option<u16>> {
        self.connect_inner(path_id, peer_addr, true).await
    }

    async fn connect_inner(&self, path_id: PathId, peer_addr: SocketAddr, once: bool) -> anyhow::Result<Option<u16>> {
        let io = self
            .io(path_id)
            .ok_or_else(|| anyhow::anyhow!("no endpoint for path {path_id}"))?;
        let (reply, rx) = tokio::sync::oneshot::channel();
        io.tx
            .send(IoCmd::Connect { peer: peer_addr, reply, once })
            .await
            .map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner is gone"))?;
        rx.await.map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner ended during connect"))?
    }

    /// Start leg `path_id`'s dialling without waiting for its first attempt: what the client does at `t_go` for a
    /// leg its ordered round has not reached. The owner answers nobody; the leg joins when an attempt does.
    pub async fn dial(&self, path_id: PathId, peer_addr: SocketAddr) -> anyhow::Result<()> {
        let io = self
            .io(path_id)
            .ok_or_else(|| anyhow::anyhow!("no endpoint for path {path_id}"))?;
        let (reply, _) = tokio::sync::oneshot::channel();
        io.tx
            .send(IoCmd::Connect { peer: peer_addr, reply, once: false })
            .await
            .map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner is gone"))
    }

    /// The engine starts (ADR-0089): the legs joined so far. A leg that joins later is late.
    pub fn begin_engine(&self, initial: &[PathId]) -> Vec<PathId> {
        self.session.begin_engine(initial)
    }

    /// The legs that first joined after the engine started.
    pub fn late_legs(&self) -> Vec<PathId> {
        self.session.late_legs()
    }

    /// Resolves with the error of a first-phase attempt that ended a start no leg had joined.
    pub async fn start_failure(&self) -> String {
        self.session.start_failure().await
    }

    /// The latest first-phase attempt's error, if any attempt failed.
    pub fn last_attempt_error(&self) -> Option<String> {
        self.session.last_attempt_error()
    }

    /// Whether leg `path_id` has joined (a verified Handshake read).
    pub fn is_joined(&self, path_id: PathId) -> bool {
        self.session.is_joined(path_id)
    }

    /// Resolves with the first leg that joined.
    pub async fn first_join(&self) -> PathId {
        self.session.first_join().await
    }

    /// Resolves once at least `n` legs have joined.
    pub async fn all_joined(&self, n: usize) {
        self.session.all_joined(n).await
    }

    /// The symbol size the peer's joined legs announced (0 until the first join); every join was admitted
    /// against it.
    pub fn session_size(&self) -> u16 {
        self.session.size()
    }

    /// Accept an incoming connection on a specific path (in the path's
    /// owner). Returns the peer's announced symbol size, as [`Self::connect`].
    pub async fn accept(&self, path_id: PathId) -> anyhow::Result<u16> {
        let io = self
            .io(path_id)
            .ok_or_else(|| anyhow::anyhow!("no endpoint for path {path_id}"))?;
        let (reply, rx) = tokio::sync::oneshot::channel();
        io.tx
            .send(IoCmd::Accept { reply })
            .await
            .map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner is gone"))?;
        rx.await.map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner ended during accept"))?
    }

    /// Add a new path at runtime: spawn its owner (which binds the endpoint
    /// on its own runtime), then connect or accept there.
    pub async fn add_path(
        &self,
        path_id: PathId,
        bind_addr: SocketAddr,
        peer_addr: Option<SocketAddr>,
    ) -> anyhow::Result<()> {
        // One peer, one symbol size: refuse every runtime path until the
        // initial paths' size is stored, never admit one unchecked.
        let established = self.peer_symbol_size.load(std::sync::atomic::Ordering::Relaxed);
        if established == 0 {
            anyhow::bail!("path {path_id}: no peer symbol size is stored yet (the initial paths are not reconciled)");
        }
        self.spawn_path(path_id, bind_addr).await?;
        // A failed connect or accept leaves a spawned owner and a registered leg: remove them, so the id and the
        // address are free again.
        let size = match if let Some(peer) = peer_addr { self.connect_once(path_id, peer).await } else { self.accept(path_id).await.map(Some) } {
            Ok(Some(size)) => size,
            // A runtime path whose first attempt was released for silence is removed, as a failed one is.
            Ok(None) => {
                self.remove_path(path_id);
                anyhow::bail!("path {path_id}: the peer answered nothing within {:?}", io_owner::REJOIN_T_A);
            }
            Err(e) => {
                self.remove_path(path_id);
                return Err(e);
            }
        };
        // ... and refuse a path that announces another.
        if size != established {
            self.remove_path(path_id);
            anyhow::bail!(
                "path {path_id} announces symbol size {size}, the peer's established size is {established}"
            );
        }
        Ok(())
    }

    /// Resolves when the session is over (the dialling end; ADR-0085 item 8, owner-loop §3.8): the report tick
    /// found no arrival on any leg for T_end (`end_session`), or every current leg's current generation ended
    /// by PATH_REMOVED or SESSION_END. It replaces `all_connections_lost`: every leg's QUIC connection dying
    /// is a death, no longer an end, since the dialler is still trying until T_end. Paths removed by
    /// `remove_path` do not count; a transport with no path never ends.
    pub async fn session_end(&self) -> String {
        loop {
            // Enable before checking, so an event between the check and the await still wakes us.
            let notified = self.lost.notified();
            tokio::pin!(notified);
            notified.as_mut().enable();
            if let Some(r) = self.end_reason.lock().clone() {
                return r;
            }
            let mut reasons = Vec::new();
            let mut all = !self.paths.is_empty();
            for p in self.paths.iter() {
                match p.value().view.conn_lost() {
                    // SESSION_END is sent by each of the peer's owners but says the peer's session is over: one
                    // leg reading it ends ours, whatever state the other legs are in (a dead leg would otherwise
                    // keep dialling until T_end). PATH_REMOVED is per leg: all legs must have read an end.
                    Some(r) if r.kind == io_owner::LostKind::Closed(io_owner::CloseCode::SessionEnd) => {
                        return format!("path {}: {}", p.key(), r.reason);
                    }
                    Some(r) if r.kind.class() == io_owner::LossClass::Ended => reasons.push(format!("path {}: {}", p.key(), r.reason)),
                    _ => {
                        all = false;
                        break;
                    }
                }
            }
            if all {
                reasons.sort();
                return reasons.join("; ");
            }
            notified.await;
        }
    }

    /// Server: resolves when a client proved the pre-shared key for a new session while this one exists
    /// (ADR-0088). The engine then ends, and a fresh one serves the newcomer.
    pub async fn superseded(&self) {
        self.session.superseded().await
    }

    /// End the session with `reason` (the first call wins): T_end, from the report tick.
    pub fn end_session(&self, reason: String) {
        let mut r = self.end_reason.lock();
        if r.is_none() {
            *r = Some(reason);
            drop(r);
            self.lost.notify_waiters();
        }
    }

    /// The engine's level for a leg, to its owner (`IoCmd::Liveness`): sent to the dialling end every report tick while the leg is
    /// dead and to the accepting end once at the death, and to both once when it is live again. Never blocks. Returns whether the owner's channel took it: the caller
    /// records an edge as told only then, and retries on the next tick otherwise.
    /// `gen` is the leg's generation ([`Self::leg_generation`]) read BEFORE the engine's level it tags, so a swap
    /// between the two reads leaves the tag older, never newer; the owner drops a `dead` older than its generation.
    pub fn leg_liveness(&self, path_id: PathId, dead: bool, gen: u64) -> bool {
        self.paths.get(&path_id).is_some_and(|p| p.tx.try_send(IoCmd::Liveness { dead, gen }).is_ok())
    }

    /// The connection generation `path_id`'s owner serves (0 until its first swap).
    pub fn leg_generation(&self, path_id: PathId) -> u64 {
        self.view(path_id).map_or(0, |v| v.generation())
    }

    /// The `[RJ]` readout's body, or `None` while no leg has seen a rejoin event (a death, a second generation, an
    /// `Incoming` after the first, a refusal): per leg `gen`, `deaths`, `attempts`, `abandoned`, `rj_bytes`, `swaps`, `swap_live`, `incomings`, `drained`,
    /// `unread_dropped`, `cands` (the most rejoin candidates held at once), `displaced` (candidates given up at the
    /// bound), the handshake's `hs_rtt0`, `hs_us`, `hs_max_us` and its clamp binds `rtt0_lo`, `rtt0_hi`, `rtt0_cold`
    /// (`leg-rejoin-owner-loop.md` §3.9), `hs_tx` (long-header bytes sent after the first generation: B_dead's
    /// gauge), then the process's `refused`.
    pub fn rejoin_readout(&self) -> Option<String> {
        use std::sync::atomic::Ordering::Relaxed;
        let mut ids: Vec<PathId> = self.paths.iter().map(|p| *p.key()).collect();
        ids.sort_unstable();
        let refused = self.refused_handshakes();
        let mut any = refused > 0;
        let mut s = String::new();
        for id in ids {
            let Some(p) = self.paths.get(&id) else { continue };
            let (v, c) = (&p.view, &p.view.ctr);
            let g = v.generation();
            // Printed from the first death, even if every attempt fails: a leg that never comes back is the
            // case the readout is for.
            // A leg that dialled again at start (ADR-0089) reads as one that never came up: `sa:`, printed only then.
            let sa = c.start_attempts.load(Relaxed).saturating_sub(1);
            any |= g > 0 || c.incomings.load(Relaxed) > 0 || c.rj_deaths.load(Relaxed) > 0 || sa > 0;
            s.push_str(&format!(
                " leg{id}=gen:{g},deaths:{},attempts:{},abandoned:{},rj_bytes:{},swaps:{},swap_live:{},incomings:{},drained:{},unread_dropped:{},cands:{},displaced:{},hs_rtt0:{},hs_us:{},hs_max_us:{},rtt0_lo:{},rtt0_hi:{},rtt0_cold:{},hs_tx:{}",
                c.rj_deaths.load(Relaxed),
                c.rj_attempts.load(Relaxed),
                c.rj_abandoned.load(Relaxed),
                c.rj_bytes.load(Relaxed),
                c.swaps.load(Relaxed),
                c.swap_live.load(Relaxed),
                c.incomings.load(Relaxed),
                c.gen_drained.load(Relaxed),
                c.gen_unread_dropped.load(Relaxed),
                c.rj_cands_max.load(Relaxed),
                c.rj_displaced.load(Relaxed),
                c.rj_hs_rtt0_us.load(Relaxed),
                c.rj_hs_us.load(Relaxed),
                c.rj_hs_max_us.load(Relaxed),
                c.rj_rtt0_lo.load(Relaxed),
                c.rj_rtt0_hi.load(Relaxed),
                c.rj_rtt0_cold.load(Relaxed),
                c.rj_hs_tx.load(Relaxed).saturating_sub(c.rj_hs_tx_base.load(Relaxed)),
            ));
            if sa > 0 {
                s.push_str(&format!(",sa:{sa}"));
            }
        }
        any.then(|| format!("{s} refused={refused}"))
    }

    /// The engine's exit (owner-loop §3.8): every leg's owner closes its pending attempt first, then its
    /// connection, with SESSION_END, and flushes its endpoint (`wait_idle`, capped at `END_FLUSH_CAP`; skipped on a
    /// dead leg or a closed generation, which have no frame for a reader). Waits for
    /// each owner's ack that the flush is done, at most `END_ALL_WAIT` in all, so the CLOSE frames leave before
    /// the process does.
    pub async fn end_all(&self) {
        let mut sends = Vec::new();
        for p in self.paths.iter() {
            let (ack, done) = tokio::sync::oneshot::channel();
            sends.push((p.value().tx.clone(), ack, done));
        }
        // A full command channel waits for room (inside the same END_ALL_WAIT bound): the owner is saturated,
        // not gone, and the command must reach it or the peer reads a death after H instead of the end.
        let all = async {
            // Every owner gets its command first so the flushes run side by side, then the acks are collected.
            let mut acks = Vec::new();
            for (tx, ack, done) in sends {
                if tx.send(IoCmd::EndSession { ack }).await.is_ok() {
                    acks.push(done);
                }
            }
            for d in acks {
                let _ = d.await; // a dropped ack: the owner is gone
            }
        };
        let _ = tokio::time::timeout(END_ALL_WAIT, all).await;
    }

    /// After `end_all`: wait for every owner to finish (its endpoint is closed and its socket released with
    /// it), and stop any that has not within [`OWNER_EXIT_WAIT`], so the ports are free when the next engine of
    /// a restarted server binds them (ADR-0088). An owner ends itself on `EndSession`, or when the transport
    /// is dropped; this is the bound on both.
    pub async fn shutdown(&self) {
        // Each path's probe is a second fd on the endpoint's socket: the port is free only once it is closed too.
        self.rx_probe.clear();
        self.paths.clear();
        self.epoch.fetch_add(1, std::sync::atomic::Ordering::Release);
        let keys: Vec<PathId> = self.owners.iter().map(|o| *o.key()).collect();
        for k in keys {
            let Some((_, mut h)) = self.owners.remove(&k) else { continue };
            if tokio::time::timeout(OWNER_EXIT_WAIT, &mut h).await.is_err() {
                warn!(path_id = k, "an I/O owner did not end within {OWNER_EXIT_WAIT:?}; aborting it");
                h.abort();
                let _ = h.await;
            }
        }
    }

    /// Remove a path at runtime: its owner closes the connection and ends.
    pub fn remove_path(&self, path_id: PathId) {
        self.owners.remove(&path_id); // detached: the owner ends itself on the command below
        if let Some((_, io)) = self.paths.remove(&path_id) {
            if let Err(mpsc::error::TrySendError::Full(cmd)) = io.tx.try_send(IoCmd::Close) {
                let tx = io.tx.clone();
                tokio::spawn(crate::task_obs::timed("close-fwd", async move {
                    let _ = tx.send(cmd).await;
                }));
            }
        }
        self.rx_probe.remove(&path_id);
        self.rcvbuf_grants.remove(&path_id);
        self.epoch.fetch_add(1, std::sync::atomic::Ordering::Release);
        info!(path_id, "path removed");
    }

    /// Start every path's readers: the owner forwards inbound datagrams to
    /// `tx` (one batch per owner poll), the TX-direction control datagrams
    /// among them (threading Q2: WindowAck / Ack / PathReport / Ping —
    /// `net::control_msg::is_tx_control`) to the window sender's input
    /// `sender_tx` instead (one batch per poll too), and uni-stream control
    /// messages to `ctrl_tx`.
    pub async fn start_readers(
        &self,
        tx: mpsc::Sender<InboundBatch>,
        ctrl_tx: mpsc::Sender<(PathId, WireMessage)>,
        sender_tx: mpsc::Sender<InboundBatch>,
    ) {
        let ids: crate::clock::PathIds<PathId> = self.paths.iter().map(|e| *e.key()).collect();
        for path_id in ids {
            self.start_readers_for_path(path_id, tx.clone(), ctrl_tx.clone(), sender_tx.clone()).await;
        }
    }

    /// Start one path's readers (see [`Self::start_readers`]). Stream-origin
    /// control messages go to their own channel: the data channel backs up
    /// under symbol floods, and liveness (PathReport/Ping) queued behind it
    /// would starve the dead-path check and kill the tunnel under bulk
    /// transfers.
    pub async fn start_readers_for_path(
        &self,
        path_id: PathId,
        tx: mpsc::Sender<InboundBatch>,
        ctrl_tx: mpsc::Sender<(PathId, WireMessage)>,
        sender_tx: mpsc::Sender<InboundBatch>,
    ) {
        if let Some(io) = self.io(path_id) {
            let _ = io.tx.send(IoCmd::StartReaders { msg_tx: tx, ctrl_tx, sender_tx }).await;
        }
    }

    /// Stage one serialized datagram for `path_id` in the producer's batch.
    /// `tag`: a data datagram's `path_seq` (the local-drop log's key),
    /// `drop_log::NO_SEQ` for control.
    fn stage(&self, out: &mut TxBatch, path_id: PathId, lane: Lane, b: bytes::Bytes, tag: u64) -> anyhow::Result<()> {
        let epoch = self.epoch.load(std::sync::atomic::Ordering::Acquire);
        out.stage(&|p| self.io(p), epoch, path_id, lane, b, tag)
    }

    /// Variant F1: wake `path_id`'s owner at the producer's next flush.
    pub(crate) fn nudge(&self, out: &mut TxBatch, path_id: PathId) {
        let epoch = self.epoch.load(std::sync::atomic::Ordering::Acquire);
        let _ = out.nudge(&|p| self.io(p), epoch, path_id);
    }

    /// Hand the producer's staged batches to their owners (one `IoCmd` per
    /// path and lane). Call once per producer loop iteration, before the
    /// producer waits.
    pub async fn flush(&self, out: &mut TxBatch) {
        out.flush().await
    }

    /// Send a symbol batch over a path using QUIC datagrams (staged in `out`).
    ///
    /// With `RWM_WIRE_COMPACT` (default ON, v5 framing), one-symbol batches
    /// — the window-mode data path, one symbol per datagram — ride the
    /// compact tag+varint frame (~14–16 B vs the 65-B magic+bincode
    /// framing). Multi-symbol (block-mode) batches and everything else keep
    /// the bincode framing.
    pub fn send_symbols(&self, out: &mut TxBatch, path_id: PathId, batch: SymbolBatch) -> anyhow::Result<()> {
        // The two `RWM_CPUPROF` seams of the send path, adjacent rather than
        // nested so their shares add rather than over-count:
        //   `ser`  the wire serialization (compact v5, or bincode)
        //   `hand` the datagram handoff — since threading Q1 the staging into
        //          the producer's batch for the path's I/O owner, not quinn's
        //          `send_datagram` (which the owner calls; see
        //          `net::cpuprof` module docs).
        #[cfg(feature = "test-seams")]
        if { crate::test_seams::on_wire(path_id, &batch.symbols); crate::test_seams::on_send(&batch.symbols, "batch") } {
            return Ok(());
        }
        use crate::net::cpuprof::{timed, Seam};
        if crate::transport::protocol::wire_compact_active() {
            let compact = timed(Seam::Ser, || {
                crate::transport::protocol::serialize_data_compact(&batch)
            });
            if let Some(buf) = compact {
                return timed(Seam::Hand, || self.stage(out, path_id, Lane::Data, buf.into(), batch.path_seq));
            }
        }
        let tag = batch.path_seq;
        let msg = WireMessage::Data(batch);
        let data = timed(Seam::Ser, || msg.serialize())?;

        timed(Seam::Hand, || self.stage(out, path_id, Lane::Data, data.into(), tag))
    }

    /// [`Self::send_symbols`] for ONE symbol without building a
    /// `SymbolBatch` — the window sender's per-datagram path. Stages exactly
    /// what `send_symbols(out, path_id, SymbolBatch::new(vec![sym.clone()],
    /// send_timestamp_us, seqs, path_id).with_eta(eta_rel_us))` stages, byte
    /// for byte (the compact frame through the same writer; the bincode
    /// fallback through that very call), and fails the same way on a
    /// missing path. The compact frame is carved from the caller's `arena`
    /// (see `protocol::serialize_symbol_compact_in`).
    #[allow(clippy::too_many_arguments)]
    pub fn send_symbol(
        &self,
        out: &mut TxBatch,
        path_id: PathId,
        sym: &crate::fec::WireSymbol,
        send_timestamp_us: u64,
        seqs: (u64, u64),
        eta_rel_us: u64,
        arena: &mut bytes::BytesMut,
    ) -> anyhow::Result<()> {
        #[cfg(feature = "test-seams")]
        if { crate::test_seams::on_wire(path_id, std::slice::from_ref(sym)); crate::test_seams::on_send(std::slice::from_ref(sym), "single") } {
            return Ok(());
        }
        if !crate::transport::protocol::wire_compact_active() {
            let batch = SymbolBatch::new(vec![sym.clone()], send_timestamp_us, seqs, path_id)
                .with_eta(eta_rel_us);
            return self.send_symbols(out, path_id, batch);
        }
        use crate::net::cpuprof::{timed, Seam};
        let buf = timed(Seam::Ser, || {
            crate::transport::protocol::serialize_symbol_compact_in(
                arena,
                sym,
                send_timestamp_us,
                seqs,
                path_id,
                eta_rel_us,
            )
        });
        timed(Seam::Hand, || self.stage(out, path_id, Lane::Data, buf, seqs.1))
    }

    /// Send a control message as a datagram (best-effort, low latency),
    /// staged in `out`'s control lane.
    pub fn send_control_datagram(&self, out: &mut TxBatch, path_id: PathId, msg: ControlMessage) -> anyhow::Result<()> {
        let wire = WireMessage::Control(msg);
        let data = wire.serialize()?;
        self.stage(out, path_id, Lane::Ctrl, data.into(), super::drop_log::NO_SEQ)
    }

    /// Send a control message over a path's reliable stream (the owner opens
    /// a uni stream, bounded by `io_owner::CONTROL_SEND_TIMEOUT`).
    pub async fn send_control(
        &self,
        path_id: PathId,
        msg: ControlMessage,
    ) -> anyhow::Result<()> {
        let io = self
            .io(path_id)
            .ok_or_else(|| anyhow::anyhow!("no connection on path {path_id}"))?;
        let wire = WireMessage::Control(msg);
        let data = wire.serialize()?;
        let (reply, rx) = tokio::sync::oneshot::channel();
        io.tx
            .send(IoCmd::Stream { data: data.into(), reply })
            .await
            .map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner is gone"))?;
        rx.await.map_err(|_| anyhow::anyhow!("path {path_id}: the I/O owner ended"))?
    }

    /// The max datagram size for a path (PMTU-based), from the owner's
    /// published snapshot.
    pub fn max_datagram_size(&self, path_id: PathId) -> Option<usize> {
        self.view(path_id)?.max_datagram_size()
    }

    /// Apply the symbol-datagram MTU floor to a quinn transport config
    /// (ADR-0055).
    ///
    /// The wedge: every wire symbol rides one QUIC datagram of ~1261–1275
    /// bytes (1200-byte symbol + repair header + bincode/batch framing).
    /// quinn's defaults are `initial_mtu = min_mtu = 1200`; PMTUD raises the
    /// path MTU to ~1452 right after the handshake, which is the only reason
    /// those datagrams are sendable at all. quinn also runs an MTU
    /// black-hole detector: a burst of lost large packets (GE loss looks
    /// exactly like an MTU black hole) resets `current_mtu` to `min_mtu`
    /// (1200) and pauses discovery for `black_hole_cooldown` (default 60 s).
    /// During that window `max_datagram_size` ≈ 1170 < every symbol
    /// datagram, so every data send — source, repair, and every targeted
    /// retransmit of the frontier blocker — fails at the sender with
    /// `SendDatagramError::TooLarge`, while small control datagrams (acks)
    /// still flow and keep the wire RTT fresh. The transfer freezes for
    /// exactly the cooldown. It is below the CC layer, so every CC arm hits it.
    ///
    /// The fix: the engine structurally requires ~1275-byte datagrams (a
    /// symbol is never fragmented), so declare that floor to quinn:
    /// `min_mtu = initial_mtu = MTU_FLOOR`. A (possibly spurious)
    /// black-hole reset then lands at the floor and symbol sends keep
    /// working; PMTUD and the black-hole detector otherwise stay active.
    /// A path that truly cannot carry MTU_FLOOR-byte UDP payloads could
    /// never carry a symbol anyway; it now fails loudly as persistent
    /// large-packet loss instead of a silent send blackout.
    ///
    /// `RWM_MTU_FLOOR` overrides (A/B instrument): `0` restores stock quinn
    /// defaults (the wedge-prone control arm), any other value sets the
    /// floor explicitly.
    fn apply_mtu_floor(transport: &mut quinn::TransportConfig) {
        let floor = Self::mtu_floor();
        match floor {
            None => info!("MTU floor OFF (RWM_MTU_FLOOR=0): stock quinn MTUD — black-hole reset lands at 1200 < symbol datagram (wedge-reproduction arm)"),
            Some(floor) => info!(floor, "MTU floor: min_mtu=initial_mtu — quinn black-hole reset keeps symbol datagrams sendable (ADR-0055)"),
        }
        Self::set_mtu_floor(transport, floor);
        // Mechanism-liveness echo (docs/measurement-discipline.md rule 1):
        // the compact-framing gate, resolved once.
        if floor.is_some() && crate::transport::protocol::wire_compact_active() {
            info!(
                "compact DATA framing ACTIVE (RWM_WIRE_COMPACT v5: one-symbol                  datagrams ride the tag+varint frame, ~14-16 B vs 65-B legacy                  framing; receive support unconditional; datagrams SHRINK —                  no MTU-floor interaction)"
            );
        }
    }

    /// The MTU floor `apply_mtu_floor` sets, read without its log lines: `None` is stock quinn (`RWM_MTU_FLOOR=0`).
    fn mtu_floor() -> Option<u16> {
        // A max-size repair-symbol batch serializes to 1279 datagram bytes
        // (1200 symbol + 14 repair header + 65 magic/bincode-fixint batch
        // framing — measured by `mtu_floor_covers_symbol_batch`), + ~33
        // QUIC 1-RTT overhead (short header + CID + PN + AEAD tag +
        // DATAGRAM frame header) = ~1312 minimum UDP payload; 1350 leaves
        // margin for CID/PN-length variation.
        const MTU_FLOOR: u16 = 1350;
        let floor: u16 = crate::gates::get()
            .mtu_floor_raw
            .as_deref()
            .and_then(|s| s.parse().ok())
            .unwrap_or(MTU_FLOOR);
        (floor != 0).then_some(floor)
    }

    fn set_mtu_floor(transport: &mut quinn::TransportConfig, floor: Option<u16>) {
        if let Some(floor) = floor {
            transport.initial_mtu(floor);
            transport.min_mtu(floor);
        }
    }

    pub(super) fn generate_self_signed_config(
        cc: Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>>,
        idle_timeout: Duration,
    ) -> anyhow::Result<(ServerConfig, Vec<CertificateDer<'static>>)> {
        let cert = crate::clock::self_signed(vec!["raptorpath".into()])?;
        let cert_der = CertificateDer::from(cert.cert);
        let key_der = PrivatePkcs8KeyDer::from(cert.key_pair.serialize_der());

        let mut server_config = crate::clock::server_config(
            vec![cert_der.clone()],
            key_der.into(),
        )?;

        let mut transport = Self::server_transport(cc, idle_timeout);
        Self::apply_mtu_floor(&mut transport);
        server_config.transport_config(Arc::new(transport));

        Ok((server_config, vec![cert_der]))
    }

    /// The server's quinn transport config without its MTU floor (the caller sets that).
    fn server_transport(
        cc: Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>>,
        idle_timeout: Duration,
    ) -> quinn::TransportConfig {
        // Enable datagrams
        let mut transport = quinn::TransportConfig::default();
        transport.max_concurrent_bidi_streams(100u32.into());
        transport.max_concurrent_uni_streams(100u32.into());
        transport.max_idle_timeout(Some(idle_timeout.try_into().expect("idle timeout fits a VarInt")));
        transport.datagram_receive_buffer_size(Some(4 * 1024 * 1024));
        transport.datagram_send_buffer_size(DATAGRAM_SEND_BUFFER); #[cfg(feature = "test-seams")] crate::test_seams::dgram_send_buffer(&mut transport);
        if let Some(cc) = cc {
            transport.congestion_controller_factory(cc);
        }
        transport
    }

    /// The leg's own transport config for a rejoin connection, built per attempt or candidate with no log line:
    /// the first connection's (`generate_self_signed_config` or `client_transport_config`, from the same
    /// congestion factory, idle timeout and MTU floor), so only the caller's `initial_rtt` differs
    /// (`leg-rejoin-owner-loop.md` §3.9).
    pub(super) fn rejoin_transport(
        is_server: bool,
        cc: Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>>,
        idle_timeout: Duration,
    ) -> io_owner::TransportFn {
        let floor = Self::mtu_floor();
        Arc::new(move || {
            let mut t = if is_server {
                Self::server_transport(cc.clone(), idle_timeout)
            } else {
                Self::client_transport(cc.clone(), idle_timeout)
            };
            Self::set_mtu_floor(&mut t, floor);
            t
        })
    }

    /// Build a client config. The server's certificate is not checked: a self-signed one is generated per
    /// path and per engine start, so there is nothing to pin. The server is authenticated by its pre-shared-key
    /// proof over the connection's TLS exporter (ADR-0088), or not at all under `--insecure`.
    pub(super) fn make_client_config(
        cc: Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>>,
        idle_timeout: Duration,
    ) -> ClientConfig {
        let verifier: Arc<dyn rustls::client::danger::ServerCertVerifier> = Arc::new(SkipCertVerification);

        let crypto = rustls::ClientConfig::builder()
            .dangerous()
            .with_custom_certificate_verifier(verifier)
            .with_no_client_auth();

        let mut config = ClientConfig::new(Arc::new(
            quinn::crypto::rustls::QuicClientConfig::try_from(crypto)
                .expect("rustls config should be valid"),
        ));

        config.transport_config(Arc::new(Self::client_transport_config(cc, idle_timeout)));
        crate::clock::client_config(config)
    }

    /// The client's quinn transport config (split out so a test can read it:
    /// `ClientConfig` does not expose its transport).
    pub(super) fn client_transport_config(
        cc: Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>>,
        idle_timeout: Duration,
    ) -> quinn::TransportConfig {
        let mut transport = Self::client_transport(cc, idle_timeout);
        Self::apply_mtu_floor(&mut transport);
        transport
    }

    /// The client's quinn transport config without its MTU floor (the caller sets that).
    fn client_transport(
        cc: Option<Arc<dyn quinn::congestion::ControllerFactory + Send + Sync + 'static>>,
        idle_timeout: Duration,
    ) -> quinn::TransportConfig {
        let mut transport = quinn::TransportConfig::default();
        transport.max_idle_timeout(Some(idle_timeout.try_into().expect("idle timeout fits a VarInt")));
        transport.datagram_receive_buffer_size(Some(4 * 1024 * 1024));
        transport.datagram_send_buffer_size(DATAGRAM_SEND_BUFFER); #[cfg(feature = "test-seams")] crate::test_seams::dgram_send_buffer(&mut transport);
        if let Some(cc) = cc {
            transport.congestion_controller_factory(cc);
        }
        transport
    }
}

/// Skip certificate verification (for self-signed certs in testing/dev).
#[derive(Debug)]
struct SkipCertVerification;

impl rustls::client::danger::ServerCertVerifier for SkipCertVerification {
    fn verify_server_cert(
        &self,
        _end_entity: &CertificateDer<'_>,
        _intermediates: &[CertificateDer<'_>],
        _server_name: &rustls::pki_types::ServerName<'_>,
        _ocsp_response: &[u8],
        _now: rustls::pki_types::UnixTime,
    ) -> Result<rustls::client::danger::ServerCertVerified, rustls::Error> {
        Ok(rustls::client::danger::ServerCertVerified::assertion())
    }

    fn verify_tls12_signature(
        &self,
        _message: &[u8],
        _cert: &CertificateDer<'_>,
        _dss: &rustls::DigitallySignedStruct,
    ) -> Result<rustls::client::danger::HandshakeSignatureValid, rustls::Error> {
        Ok(rustls::client::danger::HandshakeSignatureValid::assertion())
    }

    fn verify_tls13_signature(
        &self,
        _message: &[u8],
        _cert: &CertificateDer<'_>,
        _dss: &rustls::DigitallySignedStruct,
    ) -> Result<rustls::client::danger::HandshakeSignatureValid, rustls::Error> {
        Ok(rustls::client::danger::HandshakeSignatureValid::assertion())
    }

    fn supported_verify_schemes(&self) -> Vec<rustls::SignatureScheme> {
        vec![
            rustls::SignatureScheme::RSA_PKCS1_SHA256,
            rustls::SignatureScheme::RSA_PKCS1_SHA384,
            rustls::SignatureScheme::RSA_PKCS1_SHA512,
            rustls::SignatureScheme::ECDSA_NISTP256_SHA256,
            rustls::SignatureScheme::ECDSA_NISTP384_SHA384,
            rustls::SignatureScheme::ED25519,
        ]
    }
}

#[cfg(test)]
mod passthrough_cc_tests {
    use super::*;
    use quinn::congestion::{Controller, ControllerFactory};
    use std::sync::atomic::{AtomicU64, Ordering};
    use std::time::Instant;

    fn build(window: &Arc<AtomicU64>, mtu: u16) -> Box<dyn Controller> {
        let f = Arc::new(PassthroughFactory {
            window: window.clone(),
            stats: Arc::new(PassthroughCcStats::default()),
        });
        f.build(Instant::now(), mtu)
    }

    /// The shim's window() follows the engine-owned atomic: what our engine
    /// writes is the substrate congestion window.
    #[test]
    fn window_follows_the_atomic() {
        let w = Arc::new(AtomicU64::new(PASSTHROUGH_INITIAL_WINDOW));
        let c = build(&w, 1200);
        assert_eq!(c.window(), PASSTHROUGH_INITIAL_WINDOW);
        w.store(37_500, Ordering::Relaxed); // Copa cwnd 30 sym x 1250 B
        assert_eq!(c.window(), 37_500);
        w.store(1_000_000, Ordering::Relaxed);
        assert_eq!(c.window(), 1_000_000);
    }

    /// The handshake is never starved: the initial window is generous (the
    /// atomic starts at PASSTHROUGH_INITIAL_WINDOW, well above quinn's stock
    /// RFC-9002 initial ~14 720 B) and a zero/garbage write floors at two
    /// datagrams instead of wedging the connection.
    #[test]
    fn handshake_not_starved_and_zero_write_floors() {
        let w = Arc::new(AtomicU64::new(PASSTHROUGH_INITIAL_WINDOW));
        let c = build(&w, 1500);
        assert!(c.initial_window() >= 64 * 1024);
        assert!(c.window() >= 64 * 1024, "pre-feed window must cover the handshake");
        w.store(0, Ordering::Relaxed);
        assert_eq!(c.window(), 2 * 1500, "zero write floors at 2 MTUs, never 0");
    }

    /// clone_box (quinn clones controllers for path state) keeps sharing the
    /// same engine-owned atomic.
    #[test]
    fn clone_box_shares_the_atomic() {
        let w = Arc::new(AtomicU64::new(50_000));
        let c = build(&w, 1200);
        let c2 = c.clone_box();
        w.store(80_000, Ordering::Relaxed);
        assert_eq!(c.window(), 80_000);
        assert_eq!(c2.window(), 80_000);
    }

    /// Congestion events are recorded, never acted on: window unchanged.
    #[test]
    fn congestion_events_are_recorded_noops() {
        let w = Arc::new(AtomicU64::new(100_000));
        let stats = Arc::new(PassthroughCcStats::default());
        let f = Arc::new(PassthroughFactory { window: w.clone(), stats: stats.clone() });
        let mut c = f.build(Instant::now(), 1200);
        let now = Instant::now();
        c.on_congestion_event(now, now, false, 3_600);
        c.on_congestion_event(now, now, true, 1_200);
        assert_eq!(c.window(), 100_000, "loss must not move the engine-owned window");
        assert_eq!(stats.congestion_events.load(Ordering::Relaxed), 2);
        assert_eq!(stats.lost_bytes.load(Ordering::Relaxed), 4_800);
        assert_eq!(stats.persistent_congestion.load(Ordering::Relaxed), 1);
    }
}

#[cfg(test)]
mod datagram_queue_audit_tests {
    use super::*;

    /// **The off-value property** for the datagram send-queue audit.
    ///
    /// The audit costs one connection-lock take per datagram, so it must not
    /// exist on the shipped path. `dg_audit` resolves `RWM_DIAG` once at
    /// construction, and with it off `datagram_queue_stats` must return
    /// `None` for every path — not `Some((0,0,0,0,0))`, which would be
    /// indistinguishable from "the audit ran and saw nothing".
    ///
    /// **Written to be correct in both process conditions.** A test that
    /// mutated `RWM_DIAG` would race every other test in the process (and is
    /// `unsafe` in edition 2024), so this reads the ambient value and asserts
    /// the branch that value selects. Run it in a process with `RWM_DIAG`
    /// unset and again with `RWM_DIAG=1` and both arms are covered — which is
    /// the multi-process discipline this repo already applies to env gates.
    #[tokio::test]
    async fn datagram_queue_audit_follows_rwm_diag_and_is_absent_when_off() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let addr: std::net::SocketAddr = "127.0.0.1:0".parse().unwrap();
        let t = QuicTransport::new(&[addr], false, 1200, Psk::insecure())
            .await
            .expect("client endpoint binds on loopback");

        let diag_on = crate::config::env_flag("RWM_DIAG", false);
        assert_eq!(
            t.dg_audit, diag_on,
            "dg_audit must be RWM_DIAG resolved at construction"
        );

        // No path has sent a datagram, so the readout is `None` either way —
        // the two reasons are distinguished by `dg_audit`, never by a zero.
        assert!(
            t.datagram_queue_stats(0).is_none(),
            "no handoff has happened: the gauge must be absent, not zero"
        );
        assert!(
            t.datagram_rx_audit(0).is_none(),
            "no receive loop exists: the rx audit must be absent, not zero"
        );

        if !diag_on {
            // The stronger off claim: the owner never ran the audit, so every
            // per-path audit counter is untouched.
            use std::sync::atomic::Ordering::Relaxed;
            let v = t.view(0).expect("path 0 has an owner");
            let a = &v.audit;
            assert_eq!(
                (a.handoff.load(Relaxed), a.full.load(Relaxed), a.err.load(Relaxed), a.space.load(Relaxed)),
                (0, 0, 0, 0),
                "the audit must not run when RWM_DIAG is off"
            );
        }
    }

    /// The eviction predicate's semantics, asserted against quinn's actual
    /// source so the bound in `DatagramQueueAudit`'s docs is checked rather
    /// than merely claimed.
    ///
    /// quinn-proto's `Datagrams::send(_, drop = true)` pops while
    /// `outgoing_total > buffer_size`, and `send_buffer_space()` is
    /// `buffer_size.saturating_sub(outgoing_total)`. Therefore
    /// `space == 0  <=>  outgoing_total >= buffer_size`, which contains the
    /// eviction condition `outgoing_total > buffer_size` and exceeds it only
    /// on the exact tie. This test states that containment as arithmetic.
    #[test]
    fn the_full_predicate_contains_the_eviction_condition_and_differs_only_at_the_tie() {
        const SIZE: usize = 4 * 1024 * 1024;
        let space = |total: usize| SIZE.saturating_sub(total);
        let evicts = |total: usize| total > SIZE;
        let full = |total: usize| space(total) == 0;

        for total in [0, 1, SIZE / 2, SIZE - 1, SIZE, SIZE + 1, SIZE + 1_200, SIZE * 2] {
            assert!(
                !evicts(total) || full(total),
                "every evicting state must be counted by `full` (total={total})"
            );
        }
        // The one over-count, named explicitly rather than left implicit.
        assert!(full(SIZE) && !evicts(SIZE), "the tie is the only over-count");
        assert!(!full(SIZE - 1), "a queue with room must not be counted");
    }
}

#[cfg(all(test, target_os = "linux"))]
mod rcvbuf_endpoint_tests {
    use super::*;

    /// Every endpoint socket the transport binds — server and client role,
    /// at construction and through `add_path`'s bind — carries the
    /// receive-buffer request: the live `getsockopt(SO_RCVBUF)` on the
    /// endpoint's own socket reaches `2 × min(req, rmem_max)` (Linux doubles
    /// the request; as root `2 × req`). A socket bound the way quinn's
    /// `Endpoint::server`/`client` bind it reads `rmem_default` (212 992)
    /// and fails here.
    #[tokio::test]
    async fn every_endpoint_socket_reads_back_the_rcvbuf_floor() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let floor = super::super::rcvbuf::tests::linux_floor(rcvbuf::RCVBUF_REQUEST);
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        for is_server in [true, false] {
            let t = QuicTransport::new(&[any, any], is_server, 1200, Psk::insecure())
                .await
                .expect("endpoints bind on loopback");
            t.spawn_path(7, any).await.expect("add_path's bind");
            for pid in [0, 1, 7] {
                let live = t.rx_socket_rcvbuf(pid).expect("probe socket per path");
                let g = t.rcvbuf_grant(pid).expect("grant recorded per path");
                assert_eq!(g.requested, rcvbuf::RCVBUF_REQUEST);
                assert_eq!(g.granted, live, "the recorded grant is the live read-back");
                assert!(
                    live >= floor,
                    "server={is_server} p{pid}: SO_RCVBUF {live} < floor {floor}"
                );
                assert_eq!(t.rx_socket_drops(pid), Some(0), "fresh socket, SO_MEMINFO drops");
            }
            t.remove_path(7);
            assert!(t.rx_socket_rcvbuf(7).is_none(), "the probe leaves with the path");
        }
    }
}

#[cfg(test)]
mod owner_rule_tests {
    /// Non-comment source lines of `src/**.rs` before each file's first
    /// `#[cfg(test)]`, as `(path relative to src/, line)`.
    fn code_lines() -> Vec<(String, String)> {
        fn walk(dir: &std::path::Path, root: &std::path::Path, out: &mut Vec<(String, String)>) {
            for e in std::fs::read_dir(dir).expect("read src dir").flatten() {
                let p = e.path();
                if p.is_dir() {
                    walk(&p, root, out);
                } else if p.extension().is_some_and(|x| x == "rs") {
                    let src = std::fs::read_to_string(&p).expect("read source");
                    let lines: Vec<&str> = src.lines().collect();
                    // The non-test part ends at the first column-0 test
                    // attribute that opens a test MODULE (an item-level
                    // `#[cfg(test)]` — a test-only enum variant or helper
                    // fn — does not end it).
                    let end = (0..lines.len())
                        .find(|&i| {
                            (lines[i].starts_with("#[cfg(test)]") || lines[i].starts_with("#[cfg(all(test"))
                                && lines.get(i + 1).is_some_and(|n| {
                                    let n = n.trim_start_matches("pub(crate) ").trim_start_matches("pub ");
                                    n.starts_with("mod ")
                                })
                        })
                        .unwrap_or(lines.len());
                    let rel = p.strip_prefix(root).unwrap().to_string_lossy().replace('\\', "/");
                    for l in &lines[..end] {
                        let t = l.trim_start();
                        if !t.starts_with("//") {
                            out.push((rel.clone(), l.to_string()));
                        }
                    }
                }
            }
        }
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
        let mut out = Vec::new();
        walk(&root, &root, &mut out);
        assert!(out.len() > 10_000, "the scan read too little source to mean anything");
        out
    }

    /// Threading Q1, rule 5: no `quinn::Connection` is reachable outside the
    /// path's I/O owner. Source scan over every non-test, non-comment line of
    /// `src/`:
    ///
    /// * the type `quinn::Connection` and every connection-level quinn call
    ///   (`send_datagram`, `read_datagram`, the stream opens/accepts,
    ///   `datagram_send_buffer_space`) appear in `transport/io_owner.rs`
    ///   only;
    /// * inside it, the raw connection (`.raw.`) is touched only inside
    ///   `impl OwnedConn` — the single, identity-checked wrapper — and every
    ///   one of its quinn calls sits behind a `self.enter(..)` check;
    /// * the `connections` DashMap and its `conn()` accessor are gone from
    ///   the transport (P1's `connections_are_reached_through_one_guard_
    ///   dropping_accessor` asserted the map's existence; this test replaces
    ///   it).
    ///
    /// Red on main 69fd846: `quic.rs` holds `connections:
    /// DashMap<PathId, Arc<quinn::Connection>>` and calls `send_datagram`
    /// itself; `l0_netem.rs` calls `conn.send_datagram` from its own task.
    #[test]
    fn no_quinn_connection_is_reachable_outside_the_owner() {
        let lines = code_lines();
        let owner = "transport/io_owner.rs";
        let calls = [
            "quinn::Connection",
            ".send_datagram(",
            ".read_datagram(",
            ".open_uni(",
            ".accept_uni(",
            ".open_bi(",
            ".accept_bi(",
            ".datagram_send_buffer_space(",
        ];
        let outside: Vec<String> = lines
            .iter()
            .filter(|(f, l)| f != owner && calls.iter().any(|c| l.contains(c)))
            .map(|(f, l)| format!("{f}: {}", l.trim()))
            .collect();
        assert!(
            outside.is_empty(),
            "connection-level quinn use outside the owner:\n{}",
            outside.join("\n")
        );

        let quic: String = lines
            .iter()
            .filter(|(f, _)| f == "transport/quic.rs")
            .map(|(_, l)| l.as_str())
            .collect::<Vec<_>>()
            .join("\n");
        let squashed: String = quic.chars().filter(|c| !c.is_whitespace()).collect();
        assert!(!squashed.contains("connections:DashMap"), "the connections map must be gone");
        assert!(!squashed.contains("fnconn("), "the conn() accessor must be gone");

        // The raw connection only inside the wrapper's impl block.
        let own: Vec<&str> = lines
            .iter()
            .filter(|(f, _)| f == owner)
            .map(|(_, l)| l.as_str())
            .collect();
        let start = own
            .iter()
            .position(|l| l.starts_with("impl OwnedConn {"))
            .expect("the wrapper impl exists");
        let end = start
            + own[start..]
                .iter()
                .position(|l| *l == "}")
                .expect("the wrapper impl closes");
        let stray: Vec<&str> = own
            .iter()
            .enumerate()
            .filter(|(i, l)| (*i < start || *i > end) && l.contains(".raw."))
            .map(|(_, l)| *l)
            .collect();
        assert!(
            stray.is_empty(),
            "raw connection use outside `impl OwnedConn`:\n{}",
            stray.join("\n")
        );
        // Every method of the wrapper that reaches the raw connection opens
        // with the identity check.
        let body = &own[start..=end];
        let mut fns = 0;
        let mut i = 0;
        while i < body.len() {
            if body[i].trim_start().starts_with("fn ") || body[i].trim_start().starts_with("async fn ") {
                let j = (i + 1..body.len())
                    .find(|&j| body[j].trim_start().starts_with("fn ") || body[j].trim_start().starts_with("async fn "))
                    .unwrap_or(body.len());
                let f = &body[i..j];
                if f.iter().any(|l| l.contains("self.raw.")) {
                    fns += 1;
                    assert!(
                        f.iter().any(|l| l.contains("self.enter(")),
                        "wrapper method without the identity check: {}",
                        body[i].trim()
                    );
                }
                i = j;
            } else {
                i += 1;
            }
        }
        assert!(fns >= 10, "the wrapper must carry the quinn calls ({fns} methods found)");
    }
}

#[cfg(test)]
mod owner_runtime_tests {
    use super::*;

    /// The identity check is what the wrapper runs: inside the owner task of
    /// the path the check passes; outside any owner, or inside another
    /// path's owner, it fails.
    #[test]
    fn the_identity_rule_admits_only_the_owner() {
        use io_owner::identity_ok;
        assert!(identity_ok(3, Some(3)));
        assert!(!identity_ok(3, None), "outside any owner task");
        assert!(!identity_ok(3, Some(4)), "inside another path's owner");
    }
}

#[cfg(test)]
mod idle_timeout_tests {
    use super::*;

    fn idle_ms(debug: &str) -> String {
        let i = debug.find("max_idle_timeout: ").expect("max_idle_timeout in the transport config's Debug");
        debug[i..].split(',').next().unwrap().to_string()
    }

    /// The default reaches both ends' quinn `TransportConfig`: 30 s, today's value.
    #[test]
    fn the_default_idle_timeout_reaches_both_transport_configs() {
        assert_eq!(QUIC_IDLE_TIMEOUT, Duration::from_secs(30));
        let (server, _) = QuicTransport::generate_self_signed_config(None, QUIC_IDLE_TIMEOUT).unwrap();
        let client = QuicTransport::client_transport_config(None, QUIC_IDLE_TIMEOUT);
        assert_eq!(idle_ms(&format!("{:?}", server.transport)), "max_idle_timeout: Some(30000)");
        assert_eq!(idle_ms(&format!("{client:?}")), "max_idle_timeout: Some(30000)");
    }

    /// A declared value reaches both, and is not clamped back to 30 s.
    #[test]
    fn a_declared_idle_timeout_reaches_both_transport_configs() {
        let d = Duration::from_secs(120);
        let (server, _) = QuicTransport::generate_self_signed_config(None, d).unwrap();
        let client = QuicTransport::client_transport_config(None, d);
        assert_eq!(idle_ms(&format!("{:?}", server.transport)), "max_idle_timeout: Some(120000)");
        assert_eq!(idle_ms(&format!("{client:?}")), "max_idle_timeout: Some(120000)");
    }

    /// `QuicTransport::new` keeps the default; `with_idle_timeout` records the
    /// declared value, which is what the client reads as T_end.
    #[tokio::test]
    async fn the_transport_carries_its_declared_idle_timeout() {
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let t = QuicTransport::new(&[any], false, 1200, Psk::insecure()).await.unwrap();
        assert_eq!(t.idle_timeout(), QUIC_IDLE_TIMEOUT);
        let t = QuicTransport::with_idle_timeout(&[any], false, 1200, Duration::from_secs(120), Psk::insecure()).await.unwrap();
        assert_eq!(t.idle_timeout(), Duration::from_secs(120));
    }
}

#[cfg(test)]
mod close_code_loopback_tests {
    use super::*;
    use crate::transport::io_owner::{CloseCode, LossClass, LostKind};

    /// A connected client/server pair on loopback with both readers started (the owner reads the
    /// close only while its readers run). Returns both transports and the readers' channel ends.
    pub(super) async fn pair() -> (QuicTransport, QuicTransport, Vec<mpsc::Receiver<super::super::io_owner::InboundBatch>>) {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let server = QuicTransport::new(&[any], true, 1200, Psk::insecure()).await.unwrap();
        let client = QuicTransport::new(&[any], false, 1200, Psk::insecure()).await.unwrap();
        let addr = SocketAddr::new("127.0.0.1".parse().unwrap(), server.local_addr(0).unwrap().port());
        let (c, s) = tokio::join!(client.connect(0, addr), server.accept(0));
        c.unwrap();
        s.unwrap();
        let mut keep = vec![];
        for t in [&server, &client] {
            let (tx, rx) = mpsc::channel(64);
            let (ctrl_tx, ctrl_rx) = mpsc::channel(64);
            let (sender_tx, sender_rx) = mpsc::channel(64);
            std::mem::forget(ctrl_rx);
            t.start_readers(tx, ctrl_tx, sender_tx).await;
            keep.push(rx);
            keep.push(sender_rx);
        }
        (server, client, keep)
    }

    pub(super) async fn peer_loss(t: &QuicTransport) -> LostKind {
        let v = t.view(0).unwrap();
        tokio::time::timeout(Duration::from_secs(10), async {
            loop {
                if let Some(r) = v.conn_lost() {
                    return r.kind;
                }
                tokio::time::sleep(Duration::from_millis(20)).await;
            }
        })
        .await
        .expect("the peer's close was never observed")
    }

    /// `remove_path` reaches the peer as PATH_REMOVED, which ends the leg (no death).
    #[tokio::test]
    async fn remove_path_reaches_the_peer_as_path_removed() {
        let (server, client, _keep) = pair().await;
        client.remove_path(0);
        let k = peer_loss(&server).await;
        assert_eq!(k, LostKind::Closed(CloseCode::PathRemoved));
        assert_eq!(k.class(), LossClass::Ended);
    }

    /// The end of a session (every producer handle gone: the transport dropped) reaches the peer as
    /// SESSION_END.
    #[tokio::test]
    async fn the_end_of_a_session_reaches_the_peer_as_session_end() {
        let (server, client, _keep) = pair().await;
        drop(client);
        let k = peer_loss(&server).await;
        assert_eq!(k, LostKind::Closed(CloseCode::SessionEnd));
        assert_eq!(k.class(), LossClass::Ended);
    }

    /// The peer's engine exit reaches our `session_end()` as a reason naming SESSION_END, without waiting for T_end.
    #[tokio::test]
    async fn a_session_end_close_ends_the_other_sides_session_at_once() {
        let (server, client, _keep) = pair().await;
        server.end_all().await;
        let reason = tokio::time::timeout(Duration::from_secs(5), client.session_end()).await.expect("session_end resolves");
        assert!(reason.contains("session end (code 2)"), "{reason}");
    }

    /// `end_all` returns only after each owner's flush: the peer's close is SESSION_END and arrives within a
    /// bounded time of the call returning (the owner's `wait_idle` ran before the ack), with the transport still
    /// alive (the commands, not the drop, ended the session).
    #[tokio::test]
    async fn end_all_acks_after_the_flush_and_the_peer_reads_session_end() {
        let (server, client, _keep) = pair().await;
        let t0 = std::time::Instant::now();
        client.end_all().await;
        let held = t0.elapsed();
        assert!(held < END_ALL_WAIT, "end_all held past its bound: {held:?}");
        // The ack follows the owner's `wait_idle` (the closing period). Measured over five loopback runs on a
        // loaded host: 84-170 ms. An `end_all` that returned at once (the old fire-and-forget: one channel send)
        // takes microseconds, so 20 ms separates them with a 4x margin to the fastest wait.
        assert!(held >= Duration::from_millis(20), "end_all returned without waiting for the flush: {held:?}");
        let k = peer_loss(&server).await;
        assert_eq!(k, LostKind::Closed(CloseCode::SessionEnd));
        assert_eq!(k.class(), LossClass::Ended);
    }
}

/// ADR-0085: the session token, the proof on later paths, refusals and early data.
#[cfg(test)]
mod session_binding_tests {
    use super::*;

    pub(super) async fn two_path_pair() -> (QuicTransport, QuicTransport, Vec<SocketAddr>) {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let server = QuicTransport::new(&[any, any], true, 1200, Psk::insecure()).await.unwrap();
        let client = QuicTransport::new(&[any, any], false, 1200, Psk::insecure()).await.unwrap();
        let addrs = (0..2)
            .map(|i| SocketAddr::new("127.0.0.1".parse().unwrap(), server.local_addr(i).unwrap().port()))
            .collect();
        (server, client, addrs)
    }

    /// A client that holds another pre-shared key than the server's (`--insecure`'s public one): a stranger.
    pub(super) async fn stranger(paths: usize) -> QuicTransport {
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let key = Psk::from_hex(&"0b".repeat(32)).unwrap();
        QuicTransport::with_idle_timeout(&vec![any; paths], false, 1200, QUIC_IDLE_TIMEOUT, key).await.unwrap()
    }

    /// ADR-0088: a client that proves the server's key for a new session while the server holds one supersedes
    /// it. The newcomer's connection is closed SUPERSEDED (the client then dials again while the server
    /// restarts, `serve_sessions`), the server's `superseded()` resolves, and nothing is counted as refused.
    #[tokio::test]
    async fn a_key_holders_new_session_supersedes_the_one_the_server_holds() {
        let (server, client, addrs) = two_path_pair().await;
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let newcomer = QuicTransport::new(&[any, any], false, 1200, Psk::insecure()).await.unwrap();
        let dial = tokio::spawn(async move { newcomer.connect(0, addrs[0]).await.map(|_| ()) });
        tokio::time::timeout(Duration::from_secs(10), server.superseded()).await.expect("the session is superseded");
        assert_eq!(server.refused_handshakes(), 0, "a supersede is not a refusal");
        assert!(!dial.is_finished(), "the newcomer dials again while the server restarts");
        dial.abort();
        // A stranger with another key supersedes nothing: refused and counted.
        let (srv2, cli2, addrs2) = two_path_pair().await;
        let (c, s) = tokio::join!(cli2.connect(0, addrs2[0]), srv2.accept(0));
        c.unwrap();
        s.unwrap();
        assert!(stranger(1).await.connect(0, addrs2[0]).await.is_err());
        assert!(!srv2.session.superseded_now());
        assert_eq!(srv2.refused_handshakes(), 1);
    }

    /// A server whose second leg still waits in its first accept (the client reached leg 0 only) ends cleanly:
    /// `end_all` is not held up by the waiting owner, and the leg's port is free once the transport is gone, so
    /// the engine a supersede starts next can bind it again (ADR-0088). Red before: the owner awaited its
    /// accept inline, never read the end command, and kept the endpoint and the port for the life of the process.
    #[tokio::test]
    async fn a_leg_waiting_in_its_first_accept_ends_with_the_engine_and_frees_its_port() {
        let (server, client, addrs) = two_path_pair().await;
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        let server = Arc::new(server);
        let waiting = {
            let s = server.clone();
            tokio::spawn(async move { s.accept(1).await })
        };
        tokio::time::sleep(Duration::from_millis(200)).await;
        let t0 = std::time::Instant::now();
        server.end_all().await;
        let held = t0.elapsed();
        assert!(held < Duration::from_secs(2), "end_all waited on the owner that sits in its accept: {held:?}");
        let r = tokio::time::timeout(Duration::from_secs(2), waiting).await.expect("the accept is released").unwrap();
        assert!(r.is_err(), "the waiting accept ends with an error, not a connection");
        drop(server);
        // The port is free for the next engine (a short grace for the endpoint driver's own task to drop the socket).
        let mut bound = false;
        for _ in 0..50 {
            if std::net::UdpSocket::bind(addrs[1]).is_ok() {
                bound = true;
                break;
            }
            tokio::time::sleep(Duration::from_millis(100)).await;
        }
        assert!(bound, "leg 1's port {} is still held after the engine ended", addrs[1]);
    }

    /// The first path returns the token once; the second initial path carries a proof (not the token)
    /// and is accepted under the same session. The two ends hold the same token.
    #[tokio::test]
    async fn the_second_initial_path_joins_the_session_by_proof() {
        let (server, client, addrs) = two_path_pair().await;
        assert!(client.session.token().is_none() && server.session.token().is_none());
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        let token = client.session.token().expect("the client adopted the token");
        assert_eq!(server.session.token(), Some(token));
        let (c, s) = tokio::join!(client.connect(1, addrs[1]), server.accept(1));
        c.unwrap();
        s.unwrap();
        assert_eq!(server.refused_handshakes(), 0);
    }

    /// A second client that dials the second leg with another key (a new session it cannot prove) or a wrong
    /// token is refused (REFUSED, counted) while the server keeps waiting; the real client's connect then lands.
    #[tokio::test]
    async fn a_stranger_on_the_second_leg_is_refused_and_the_real_client_still_joins() {
        let (server, client, addrs) = two_path_pair().await;
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        // Another key (a new session it cannot prove).
        let zero = stranger(2).await;
        let wrong = QuicTransport::new(&[any, any], false, 1200, Psk::insecure()).await.unwrap();
        // A client that holds a token, just not this session's.
        wrong.session.adopt([0x5a; 16]);
        let stranger_runs = async {
            let e0 = zero.connect(1, addrs[1]).await.expect_err("another key must be refused");
            let e1 = wrong.connect(1, addrs[1]).await.expect_err("a wrong proof must be refused");
            (e0.to_string(), e1.to_string())
        };
        let (errs, acc, real) = tokio::join!(stranger_runs, server.accept(1), async {
            // The real client dials after the strangers have been refused.
            while server.refused_handshakes() < 2 {
                tokio::time::sleep(Duration::from_millis(10)).await;
            }
            client.connect(1, addrs[1]).await
        });
        acc.unwrap();
        real.unwrap();
        assert_eq!(server.refused_handshakes(), 2, "{errs:?}");
    }

    /// A raw QUIC client (no Handshake logic) to a server leg: what a stranger or a broken peer does.
    async fn raw_peer(addr: SocketAddr) -> quinn::Connection {
        let mut ep = quinn::Endpoint::client("127.0.0.1:0".parse().unwrap()).unwrap();
        ep.set_default_client_config(QuicTransport::make_client_config(None, Duration::from_secs(30)));
        let c = ep.connect(addr, "raptorpath").unwrap().await.expect("the QUIC handshake completes");
        std::mem::forget(ep); // the connection's endpoint lives as long as the test process
        c
    }

    async fn sees_refused(c: &quinn::Connection) {
        let e = tokio::time::timeout(Duration::from_secs(5), c.closed()).await.expect("the server closes it");
        match e {
            quinn::ConnectionError::ApplicationClosed(ac) => {
                assert_eq!(u64::from(ac.error_code), u64::from(io_owner::CloseCode::Refused.code()), "{ac:?}")
            }
            other => panic!("expected an application close REFUSED, got {other:?}"),
        }
    }

    /// Everything a broken or hostile peer can do at the Handshake is a refusal of that connection (counted,
    /// closed REFUSED), never an error out of `accept`: a silent peer (deadline), garbage, an oversized length,
    /// a v10 Handshake. The real client then still joins.
    #[tokio::test]
    async fn a_broken_peer_is_refused_counted_and_the_accept_goes_on() {
        use crate::transport::protocol::Handshake;
        let (server, client, addrs) = two_path_pair().await;
        let srv = Arc::new(server);
        let acc = { let s = srv.clone(); tokio::spawn(async move { s.accept(0).await }) };
        // 1. Silent: a QUIC connection that opens no stream.
        let silent = raw_peer(addrs[0]).await;
        // 2. Garbage Handshake bytes.
        let garbage = raw_peer(addrs[0]).await;
        {
            let (mut tx, _rx) = garbage.open_bi().await.unwrap();
            let body = [0xAB; 11];
            tx.write_all(&(body.len() as u32).to_be_bytes()).await.unwrap();
            tx.write_all(&body).await.unwrap();
            tx.finish().unwrap();
        }
        sees_refused(&garbage).await;
        // 3. An oversized length.
        let big = raw_peer(addrs[0]).await;
        {
            let (mut tx, _rx) = big.open_bi().await.unwrap();
            tx.write_all(&1_000_000u32.to_be_bytes()).await.unwrap();
            tx.write_all(&[0u8]).await.unwrap();
        }
        sees_refused(&big).await;
        // 4. A v10 peer: a well-formed Handshake with the previous version.
        let old = raw_peer(addrs[0]).await;
        {
            let (mut tx, _rx) = old.open_bi().await.unwrap();
            let hs = Handshake {
                version: 10,
                max_block_size: 64 * 1024,
                symbol_size: 1200,
                path_id: 0,
                session_token: [0; 16],
                rejoin_proof: [0; 32],
            };
            let mut data = hs.serialize().unwrap();
            data[4..8].copy_from_slice(&10u32.to_be_bytes());
            tx.write_all(&(data.len() as u32).to_be_bytes()).await.unwrap();
            tx.write_all(&data).await.unwrap();
            tx.finish().unwrap();
        }
        sees_refused(&old).await;
        // The accept is serial: the silent peer held it until the handshake-read deadline, then the rest followed.
        sees_refused(&silent).await;
        assert_eq!(srv.refused_handshakes(), 4);
        assert!(!acc.is_finished(), "the accept is still waiting");
        // The real client joins.
        client.connect(0, addrs[0]).await.unwrap();
        acc.await.unwrap().unwrap();
        assert_eq!(srv.refused_handshakes(), 4);
    }

    /// A stalled Initial (the first flight arrives, nothing follows) must not hold the serial accept for quinn's
    /// idle timeout: the real client behind it joins within the QUIC handshake deadline, and the stall is a
    /// counted refusal.
    #[tokio::test]
    async fn a_stalled_initial_is_dropped_at_the_deadline_and_the_real_client_still_joins() {
        let (server, client, addrs) = two_path_pair().await;
        let srv = Arc::new(server);
        let acc = { let s = srv.clone(); tokio::spawn(async move { s.accept(0).await }) };
        // A proxy that forwards only the first datagram of a client (its Initial) to the server and drops the rest.
        let proxy = tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap();
        let paddr = proxy.local_addr().unwrap();
        let out = tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap();
        let target = addrs[0];
        tokio::spawn(async move {
            let mut buf = [0u8; 2048];
            let mut first = true;
            loop {
                let Ok((n, _)) = proxy.recv_from(&mut buf).await else { break };
                if first {
                    first = false;
                    let _ = out.send_to(&buf[..n], target).await;
                }
            }
        });
        let mut ep = quinn::Endpoint::client("127.0.0.1:0".parse().unwrap()).unwrap();
        ep.set_default_client_config(QuicTransport::make_client_config(None, Duration::from_secs(30)));
        let _stalled = tokio::spawn(async move {
            let _ = ep.connect(paddr, "raptorpath").unwrap().await;
        });
        tokio::time::sleep(Duration::from_millis(300)).await;
        let t0 = std::time::Instant::now();
        // The real client dials while the stalled candidate holds the accept; it is served once the deadline drops it.
        client.connect(0, addrs[0]).await.unwrap();
        acc.await.unwrap().unwrap();
        let waited = t0.elapsed();
        assert!(waited < io_owner::QUIC_HANDSHAKE_DEADLINE + Duration::from_secs(4), "the stalled Initial held the accept for {waited:?}");
        // The stalled candidate is one counted refusal. The real client's attempts that the serial accept had not
        // reached when they were released (T_a, ADR-0089) are stale Initials the server then takes one by one: a
        // known limit (at most one more counted refusal per attempt, one attempt per T_a), not a loss.
        let refused = srv.refused_handshakes();
        let attempts = waited.as_secs() / io_owner::REJOIN_T_A.as_secs() + 2;
        assert!((1..=1 + attempts).contains(&refused), "refusals {refused}, bound {} after {waited:?}", 1 + attempts);
    }

    /// Early data is off at the TLS layer (ADR-0085 decision 4): the shared server TLS builder, which the
    /// real and the sim server configs both use, sets `max_early_data_size = 0` (quinn's default is `u32::MAX`).
    #[test]
    fn early_data_is_off() {
        let ck = rcgen::generate_simple_self_signed(vec!["raptorpath".into()]).unwrap();
        let key = rustls::pki_types::PrivatePkcs8KeyDer::from(ck.key_pair.serialize_der());
        let tls = crate::clock::server_tls(
            Arc::new(rustls::crypto::ring::default_provider()),
            vec![ck.cert.der().clone()],
            key.into(),
        )
        .unwrap();
        assert_eq!(tls.max_early_data_size, 0);
        // And the real server config builds through it.
        let key = rustls::pki_types::PrivatePkcs8KeyDer::from(ck.key_pair.serialize_der());
        crate::clock::server_config(vec![ck.cert.der().clone()], key.into()).unwrap();
    }
}

/// The server's side of rejoin (ADR-0085; owner-loop §3.2, §3.5, §4): a verified second connection becomes the
/// leg's current generation, a stranger is refused, and pending candidates are held side by side (bounded) until
/// one proves the session.
/// The "rejoining client" is a second transport that holds the client's session, since the client's own
/// attempts are the next commit.
#[cfg(test)]
mod rejoin_server_tests {
    use super::close_code_loopback_tests::{pair, peer_loss};
    use super::*;
    use crate::transport::io_owner::{CloseCode, LossClass, LostKind};

    async fn until(what: &str, mut f: impl FnMut() -> bool) {
        tokio::time::timeout(Duration::from_secs(10), async {
            while !f() {
                tokio::time::sleep(Duration::from_millis(10)).await;
            }
        })
        .await
        .unwrap_or_else(|_| panic!("timed out waiting for {what}"));
    }

    fn server_addr(server: &QuicTransport) -> SocketAddr {
        SocketAddr::new("127.0.0.1".parse().unwrap(), server.local_addr(0).unwrap().port())
    }

    async fn dialler(client: &QuicTransport) -> QuicTransport {
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let t = QuicTransport::new(&[any], false, 1200, Psk::insecure()).await.unwrap();
        t.use_session_of(client);
        t
    }

    /// A proof-bearing second connection on leg 0 replaces the first: the server's generation is 1, its loss
    /// record is clear, counters did not go backwards, and the old connection's peer reads REPLACED (a death).
    #[tokio::test]
    async fn a_verified_second_connection_becomes_the_current_generation() {
        let (server, client, _keep) = pair().await;
        let v = server.view(0).unwrap();
        let before = v.frame_stats();
        assert_eq!(v.generation(), 0);
        let d = dialler(&client).await;
        d.connect(0, server_addr(&server)).await.expect("the rejoin handshake verifies");
        until("the swap", || v.generation() == 1).await;
        assert!(v.conn_lost().is_none(), "the new generation is not lost");
        let k = peer_loss(&client).await;
        assert_eq!(k, LostKind::Closed(CloseCode::Replaced));
        assert_eq!(k.class(), LossClass::Death, "a close of the current generation other than PATH_REMOVED / SESSION_END");
        use std::sync::atomic::Ordering::Relaxed;
        assert_eq!(v.ctr.swaps.load(Relaxed), 1);
        assert_eq!(v.ctr.swap_live.load(Relaxed), 1, "no liveness level was dead: a swap onto a live leg");
        assert_eq!(server.refused_handshakes(), 0);
        if let (Some((rx0, tx0)), Some((rx1, tx1))) = (before, v.frame_stats()) {
            assert!(rx1 >= rx0 && tx1 >= tx0, "published counters stay monotone across the swap");
        }
    }

    /// A stranger (another key) is refused and counted; the leg's generation, loss record and connection are
    /// untouched (T10's half at loopback).
    #[tokio::test]
    async fn a_stranger_leaves_the_current_generation_untouched() {
        let (server, _client, _keep) = pair().await;
        let v = server.view(0).unwrap();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let key = Psk::from_hex(&"0b".repeat(32)).unwrap();
        let stranger = QuicTransport::with_idle_timeout(&[any], false, 1200, QUIC_IDLE_TIMEOUT, key).await.unwrap();
        assert!(stranger.connect(0, server_addr(&server)).await.is_err());
        until("the refusal", || server.refused_handshakes() == 1).await;
        assert_eq!((v.generation(), v.conn_lost().is_none()), (0, true));
        assert_eq!(v.ctr.swaps.load(std::sync::atomic::Ordering::Relaxed), 0);
    }

    /// A connection that never sends its Handshake does not hold the leg: the next one is held beside it, proves
    /// the session and swaps in, and the silent one is closed with the swap.
    #[tokio::test]
    async fn a_silent_pending_connection_is_closed_at_the_next_ones_swap() {
        let (server, client, _keep) = pair().await;
        let v = server.view(0).unwrap();
        // A QUIC connection that never sends its Handshake: a candidate that never proves anything.
        let mut ep = quinn::Endpoint::client("127.0.0.1:0".parse().unwrap()).unwrap();
        ep.set_default_client_config(QuicTransport::make_client_config(None, Duration::from_secs(30)));
        let stuck = ep.connect(server_addr(&server), "raptorpath").unwrap().await.expect("the QUIC handshake completes");
        let d = dialler(&client).await;
        d.connect(0, server_addr(&server)).await.expect("the newer rejoin verifies");
        until("the swap", || v.generation() == 1).await;
        tokio::time::timeout(Duration::from_secs(5), stuck.closed()).await.expect("the silent connection is closed");
        use std::sync::atomic::Ordering::Relaxed;
        assert_eq!((v.ctr.rj_cands_max.load(Relaxed), v.ctr.rj_displaced.load(Relaxed)), (2, 0), "held, not displaced");
    }

    fn raw_client() -> quinn::Endpoint {
        let mut ep = quinn::Endpoint::client("127.0.0.1:0".parse().unwrap()).unwrap();
        ep.set_default_client_config(QuicTransport::make_client_config(None, Duration::from_secs(30)));
        ep
    }

    /// The rejoin VM guard's displacement (session B, 6 of 18 returns 2 s late): an Incoming that cannot prove
    /// anything yet (there a released attempt's padded close-only Initial) arrives while a real rejoin is between
    /// its QUIC handshake and its proof. It must not displace the real one: the real rejoin proves the session and
    /// swaps in, and the other candidate is closed with the swap.
    #[tokio::test]
    async fn an_unverified_incoming_does_not_displace_a_pending_rejoin() {
        use std::sync::atomic::Ordering::Relaxed;
        let (server, client, _keep) = pair().await;
        let v = server.view(0).unwrap();
        let (ep_real, ep_junk) = (raw_client(), raw_client());
        let real = ep_real.connect(server_addr(&server), "raptorpath").unwrap().await.expect("the real QUIC handshake");
        until("the real Incoming", || v.ctr.incomings.load(Relaxed) == 1).await;
        let junk = ep_junk.connect(server_addr(&server), "raptorpath").unwrap().await.expect("the junk QUIC handshake");
        until("the junk Incoming", || v.ctr.incomings.load(Relaxed) == 2).await;
        let token = client.session.token().expect("the client holds the session");
        let r = crate::transport::io_owner::test_seam::test_rejoin_handshake(real.clone(), 0, 1200, token).await;
        assert!(r.is_ok(), "the real rejoin was displaced by an unverified Incoming: {r:?}");
        until("the swap", || v.generation() == 1).await;
        assert_eq!(v.ctr.swaps.load(Relaxed), 1);
        tokio::time::timeout(Duration::from_secs(5), junk.closed()).await.expect("the other candidate is closed at the swap");
        assert!(real.close_reason().is_none(), "the swapped-in connection stays open");
        assert_eq!((v.ctr.rj_cands_max.load(Relaxed), v.ctr.rj_displaced.load(Relaxed)), (2, 0), "the gauges");
        let line = server.rejoin_readout().expect("a swap prints the readout");
        assert!(line.contains(",cands:2,displaced:0,"), "{line}");
    }

    /// The bound and its bind gauge: `REJOIN_CANDIDATES_MAX` silent candidates fill the leg; one more Incoming
    /// (the real rejoin) displaces the oldest, is held, proves the session and swaps in.
    #[tokio::test]
    async fn at_the_candidate_bound_the_oldest_gives_way() {
        use crate::transport::io_owner::REJOIN_CANDIDATES_MAX as K;
        use std::sync::atomic::Ordering::Relaxed;
        let (server, client, _keep) = pair().await;
        let v = server.view(0).unwrap();
        let mut silent = vec![];
        for k in 1..=K {
            let ep = raw_client();
            let c = ep.connect(server_addr(&server), "raptorpath").unwrap().await.expect("the QUIC handshake");
            until("the Incoming", || v.ctr.incomings.load(Relaxed) == k as u64).await;
            silent.push((ep, c));
        }
        assert_eq!((v.ctr.rj_cands_max.load(Relaxed), v.ctr.rj_displaced.load(Relaxed)), (K as u64, 0));
        let d = dialler(&client).await;
        d.connect(0, server_addr(&server)).await.expect("the rejoin past the bound verifies");
        until("the swap", || v.generation() == 1).await;
        assert_eq!((v.ctr.rj_cands_max.load(Relaxed), v.ctr.rj_displaced.load(Relaxed)), (K as u64, 1), "one gave way");
        for (_, c) in &silent {
            tokio::time::timeout(Duration::from_secs(5), c.closed()).await.expect("every silent candidate is closed");
        }
    }
}

/// Lost-leg behaviour on loopback: the peer's runtime is frozen after the handshake, so the client's datagram
/// queue stays full and its generation ends by the idle timeout, with data quinn will never transmit.
#[cfg(test)]
mod lost_leg_tests {
    use super::*;
    use crate::transport::io_owner::{Lane, LossClass, TxBatch};
    use std::sync::atomic::Ordering::Relaxed;

    struct Frozen {
        client: QuicTransport,
        _server: Arc<QuicTransport>,
        _keep: Vec<mpsc::Receiver<crate::transport::io_owner::InboundBatch>>,
        rt: Option<tokio::runtime::Runtime>,
    }

    impl Drop for Frozen {
        fn drop(&mut self) {
            if let Some(rt) = self.rt.take() {
                rt.shutdown_background();
            }
        }
    }

    /// A connected pair whose server lives on its own one-thread runtime, blocked for 20 s right after the
    /// handshake (its socket stays open and unanswered). The client's idle timeout is `idle`.
    async fn frozen_pair(idle: Duration) -> Frozen {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let rt = tokio::runtime::Builder::new_multi_thread().worker_threads(1).enable_all().build().unwrap();
        let server = rt
            .spawn(async move { QuicTransport::new(&[any], true, 1200, Psk::insecure()).await.map(Arc::new) })
            .await
            .unwrap()
            .unwrap();
        let client = QuicTransport::with_idle_timeout(&[any], false, 1200, idle, Psk::insecure()).await.unwrap();
        let addr = SocketAddr::new("127.0.0.1".parse().unwrap(), server.local_addr(0).unwrap().port());
        let srv = server.clone();
        let accepted = rt.spawn(async move { srv.accept(0).await });
        client.connect(0, addr).await.unwrap();
        accepted.await.unwrap().unwrap();
        let (tx, rx) = mpsc::channel(64);
        let (ctrl_tx, ctrl_rx) = mpsc::channel(64);
        let (sender_tx, sender_rx) = mpsc::channel(64);
        std::mem::forget(ctrl_rx);
        client.start_readers(tx, ctrl_tx, sender_tx).await;
        rt.spawn(async { std::thread::sleep(Duration::from_secs(20)) });
        tokio::time::sleep(Duration::from_millis(100)).await;
        Frozen { client, _server: server, _keep: vec![rx, sender_rx], rt: Some(rt) }
    }

    /// Hand `n` 1000-byte datagrams to the path's owner (the window is 10 packets, so most stay queued in quinn).
    async fn fill(t: &QuicTransport, n: usize) {
        let mut out = TxBatch::new();
        for _ in 0..n {
            t.stage(&mut out, 0, Lane::Data, bytes::Bytes::from(vec![0u8; 1000]), crate::transport::drop_log::NO_SEQ).unwrap();
        }
        t.flush(&mut out).await;
    }

    async fn until_lost(t: &QuicTransport) -> crate::transport::io_owner::LostKind {
        let v = t.view(0).unwrap();
        tokio::time::timeout(Duration::from_secs(15), async {
            loop {
                if let Some(r) = v.conn_lost() {
                    return r.kind;
                }
                tokio::time::sleep(Duration::from_millis(20)).await;
            }
        })
        .await
        .expect("the frozen peer never cost the client its generation")
    }

    /// Run `name` in a child process with the hand-off gate on (the gate is read once per process): the parent
    /// returns `false` after asserting the child passed, the child returns `true`.
    fn gate_child(name: &str) -> bool {
        if std::env::var_os("RP_GATE_CHILD").is_some() {
            return true;
        }
        let name = format!("{}::{name}", module_path!().split_once("::").expect("crate prefix").1);
        let out = std::process::Command::new(std::env::current_exe().unwrap())
            .args(["--exact", &name, "--nocapture", "--test-threads=1"])
            .env("RWM_HOFF_GATE", "1")
            .env("RP_GATE_CHILD", "1")
            .output()
            .unwrap();
        let log = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
        assert!(out.status.success() && log.contains("1 passed"), "the gate-on child failed:\n{log}");
        false
    }

    /// C1 (loopback half): a lost generation with datagrams quinn will never send stops the republish timer.
    #[tokio::test]
    async fn a_lost_generation_with_queued_datagrams_stops_the_republish_timer() {
        if !gate_child("a_lost_generation_with_queued_datagrams_stops_the_republish_timer") {
            return;
        }
        let f = frozen_pair(Duration::from_secs(1)).await;
        fill(&f.client, 3500).await;
        let v = f.client.view(0).unwrap();
        assert!(v.hoff.on, "the gate is off in the child");
        let kind = until_lost(&f.client).await;
        assert_eq!(kind.class(), LossClass::Death, "{kind:?}");
        tokio::time::sleep(Duration::from_millis(300)).await;
        // Rule 1: the state the republish rule reads is stuck (handed beyond what quinn transmitted).
        let (_, tx) = v.frame_stats().unwrap();
        let unsent = v.hoff.handed.load(Relaxed).saturating_sub(v.hoff.dropped.load(Relaxed) + v.hoff.quinn_discards.load(Relaxed)).saturating_sub(tx);
        assert!(unsent > 0, "no datagram was left queued at the loss: the case did not execute");
        let w0 = v.hoff.timer_wakes.load(Relaxed);
        tokio::time::sleep(Duration::from_millis(500)).await;
        let moved = v.hoff.timer_wakes.load(Relaxed) - w0;
        assert!(moved <= 1, "a lost generation woke the republish timer {moved} times in 500 ms ({unsent} datagrams unsent)");
    }

    /// C3 (loopback half): the peer is gone before the engine's H. The owner's own read of the loss is the leg's
    /// first death; the engine's level that follows (`Liveness { dead: true }`) is the same death, counted once.
    #[tokio::test]
    async fn a_loss_before_the_engines_death_counts_one_death() {
        let f = frozen_pair(Duration::from_secs(1)).await;
        let kind = until_lost(&f.client).await;
        assert_eq!(kind.class(), LossClass::Death, "{kind:?}");
        let v = f.client.view(0).unwrap();
        let wait = async {
            while v.ctr.rj_deaths.load(Relaxed) == 0 {
                tokio::time::sleep(Duration::from_millis(10)).await;
            }
        };
        let _ = tokio::time::timeout(Duration::from_millis(500), wait).await;
        assert!(f.client.leg_liveness(0, true, f.client.leg_generation(0)));
        tokio::time::sleep(Duration::from_millis(300)).await;
        assert_eq!(v.ctr.rj_deaths.load(Relaxed), 1);
    }

    /// C4: a failed `add_path` leaves no leg behind: the path id is gone and its address binds again.
    #[tokio::test]
    async fn a_failed_add_path_leaves_no_zombie_leg() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let client = QuicTransport::with_idle_timeout(&[any], false, 1200, Duration::from_secs(1), Psk::insecure()).await.unwrap();
        client.set_peer_symbol_size(1200);
        // A peer that never answers: the first attempt is released after T_a (ADR-0089) and the call fails.
        let blackhole = std::net::UdpSocket::bind(any).unwrap();
        let bind = {
            let s = std::net::UdpSocket::bind(any).unwrap();
            s.local_addr().unwrap()
        };
        let r = client.add_path(1, bind, Some(blackhole.local_addr().unwrap())).await;
        assert!(r.is_err(), "the connect to a silent peer succeeded");
        assert!(client.view(1).is_none(), "the failed path's leg is still registered");
        // The runtime path's single attempt has no silence release, so it ends by quinn's idle timeout (1 s here) as on
        // main: no connection is left draining on the endpoint, and the address binds again at once (measured 50 ms
        // after `add_path` returned). The bound is a second.
        let rebound = tokio::time::timeout(Duration::from_secs(1), async {
            loop {
                if std::net::UdpSocket::bind(bind).is_ok() {
                    return;
                }
                tokio::time::sleep(Duration::from_millis(50)).await;
            }
        })
        .await;
        assert!(rebound.is_ok(), "the failed path's owner still holds {bind}");
    }
}

#[cfg(test)]
mod quic_cc_default_tests {
    use super::{quic_cc_mode_of, QuicCcMode};

    /// ADR-0086: unset selects bbr_rs; every named controller, `bbr` (the
    /// legacy default) included, still selects itself. Absolute at the
    /// default, no hint, δ or ρ in sight.
    #[test]
    fn unset_is_bbr_rs_and_every_override_survives() {
        assert_eq!(quic_cc_mode_of(None), QuicCcMode::BbrRs);
        assert_eq!(quic_cc_mode_of(Some("bbr_rs")), QuicCcMode::BbrRs);
        assert_eq!(quic_cc_mode_of(Some(" BBR ")), QuicCcMode::Bbr);
        assert_eq!(quic_cc_mode_of(Some("newreno")), QuicCcMode::NewReno);
        assert_eq!(quic_cc_mode_of(Some("cubic")), QuicCcMode::Cubic);
        assert_eq!(quic_cc_mode_of(Some("passthrough")), QuicCcMode::Passthrough);
        assert_eq!(quic_cc_mode_of(Some("nonsense")), QuicCcMode::BbrRs, "unrecognized keeps the default");
    }
}

/// The rejoin handshake's initial RTT (`leg-rejoin-owner-loop.md` §3.9) on loopback: a relay between a client and
/// a server endpoint drops the first datagram one way, so the handshake recovers on the end's first probe timeout,
/// PTO₀ = 3·rtt0. With quinn's cold rtt0 (333 ms, what every rejoin dial used before §3.9) that is 1 s; with the
/// leg's rtt0 it is 3·rtt0. Each end is exercised alone: the lost c2s Initial is the client's PTO, the lost first
/// s2c flight the server's (the client keeps the cold rtt0 there, so its own probe cannot come first).
#[cfg(test)]
mod rejoin_rtt0_tests {
    use super::*;
    use crate::transport::io_owner::{RejoinCfg, RTT0_COLD};
    use std::time::Instant;

    const LEG: Duration = Duration::from_millis(10);

    fn cfg(is_server: bool) -> RejoinCfg {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let idle = Duration::from_secs(30);
        let (server, client) = if is_server {
            (Some(QuicTransport::generate_self_signed_config(None, idle).unwrap().0), None)
        } else {
            (None, Some(QuicTransport::make_client_config(None, idle)))
        };
        RejoinCfg { transport: QuicTransport::rejoin_transport(is_server, None, idle), client, server }
    }

    /// One handshake through a relay that drops the first datagram in `drop_c2s` (else s2c) direction: the
    /// client's time from the dial to established.
    async fn handshake(client_rtt0: Duration, server_rtt0: Duration, drop_c2s: bool) -> Duration {
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let sep = quinn::Endpoint::server(cfg(true).server(RTT0_COLD).unwrap().as_ref().clone(), any).unwrap();
        let s_addr = sep.local_addr().unwrap();
        let relay = Arc::new(tokio::net::UdpSocket::bind(any).await.unwrap());
        let r_addr = relay.local_addr().unwrap();
        let r = relay.clone();
        let fwd = tokio::spawn(async move {
            let (mut client, mut dropped, mut buf) = (None, false, vec![0u8; 65536]);
            loop {
                let (n, from) = r.recv_from(&mut buf).await.unwrap();
                let c2s = from != s_addr;
                if c2s {
                    client = Some(from);
                }
                if !dropped && c2s == drop_c2s {
                    dropped = true;
                    continue;
                }
                let to = if c2s { s_addr } else { client.unwrap() };
                r.send_to(&buf[..n], to).await.unwrap();
            }
        });
        let srv = tokio::spawn(async move {
            let inc = sep.accept().await.unwrap();
            let conn = inc.accept_with(cfg(true).server(server_rtt0).unwrap()).unwrap().await.unwrap();
            conn.closed().await;
            drop(sep);
        });
        let cep = quinn::Endpoint::client(any).unwrap();
        let t0 = Instant::now();
        let conn = cep.connect_with(cfg(false).client(client_rtt0).unwrap(), r_addr, "raptorpath").unwrap().await.unwrap();
        let t = t0.elapsed();
        conn.close(0u32.into(), b"");
        let _ = tokio::time::timeout(Duration::from_secs(2), srv).await;
        fwd.abort();
        t
    }

    #[tokio::test]
    async fn a_lost_initial_costs_one_cold_pto_and_one_leg_pto_with_the_legs_rtt0() {
        let cold = handshake(RTT0_COLD, RTT0_COLD, true).await;
        let leg = handshake(LEG, RTT0_COLD, true).await;
        println!("[RTT0] lost c2s Initial: cold {cold:?}, leg rtt0 {LEG:?}: {leg:?}");
        assert!(cold >= Duration::from_millis(950) && cold < Duration::from_millis(1500), "cold PTO₀ = 3·333 ms: {cold:?}");
        assert!(leg >= 3 * LEG && leg < Duration::from_millis(500), "PTO₀ = 3·{LEG:?}: {leg:?}");
    }

    #[tokio::test]
    async fn a_lost_server_flight_costs_one_cold_pto_and_one_leg_pto_with_the_legs_rtt0() {
        let cold = handshake(RTT0_COLD, RTT0_COLD, false).await;
        let leg = handshake(RTT0_COLD, LEG, false).await;
        println!("[RTT0] lost s2c first flight: cold {cold:?}, server leg rtt0 {LEG:?}: {leg:?}");
        assert!(cold >= Duration::from_millis(950) && cold < Duration::from_millis(1500), "cold PTO₀ = 3·333 ms: {cold:?}");
        assert!(leg >= 3 * LEG && leg < Duration::from_millis(500), "the server's PTO₀ = 3·{LEG:?}: {leg:?}");
    }
}

/// ADR-0089: a leg that is down at start is released after T_a and keeps dialling; it joins when its path comes up;
/// and two token-less legs dialled at once never make the server supersede the client's own session.
#[cfg(test)]
mod start_missing_leg_tests {
    use super::session_binding_tests::two_path_pair;
    use super::*;
    use crate::transport::io_owner::REJOIN_T_A;
    use std::sync::atomic::{AtomicBool, Ordering::Relaxed};

    /// A UDP proxy to `server` that drops every datagram, both ways, until `open` is set.
    async fn gated_proxy(server: SocketAddr) -> (SocketAddr, Arc<AtomicBool>) {
        let open = Arc::new(AtomicBool::new(false));
        let client_side = Arc::new(tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap());
        let listen = client_side.local_addr().unwrap();
        let server_side = Arc::new(tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap());
        server_side.connect(server).await.unwrap();
        let from: Arc<parking_lot::Mutex<Option<SocketAddr>>> = Default::default();
        {
            let (cs, ss, open, from) = (client_side.clone(), server_side.clone(), open.clone(), from.clone());
            tokio::spawn(async move {
                let mut buf = vec![0u8; 65536];
                while let Ok((n, a)) = cs.recv_from(&mut buf).await {
                    *from.lock() = Some(a);
                    if open.load(Relaxed) {
                        let _ = ss.send(&buf[..n]).await;
                    }
                }
            });
        }
        {
            let open = open.clone();
            tokio::spawn(async move {
                let mut buf = vec![0u8; 65536];
                while let Ok(n) = server_side.recv(&mut buf).await {
                    let to = *from.lock();
                    if let (true, Some(to)) = (open.load(Relaxed), to) {
                        let _ = client_side.send_to(&buf[..n], to).await;
                    }
                }
            });
        }
        (listen, open)
    }

    /// The first attempt through a dropping path is released after T_a (`Ok(None)`: not joined, not an error);
    /// the leg keeps dialling, so once the path is up the server's `accept` resolves within T_a, and the leg
    /// carries a control message each way. Red on main: `connect` waits for quinn's idle timeout (30 s).
    #[tokio::test]
    async fn a_silent_leg_is_released_after_t_a_and_joins_when_its_path_comes_up() {
        let (server, client, addrs) = two_path_pair().await;
        let (server, client) = (Arc::new(server), Arc::new(client));
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        let (proxy, open) = gated_proxy(addrs[1]).await;
        let mut rx = vec![];
        for t in [&server, &client] {
            let (tx, data_rx) = mpsc::channel(64);
            let (ctrl_tx, ctrl_rx) = mpsc::channel(64);
            let (sender_tx, sender_rx) = mpsc::channel(64);
            t.start_readers_for_path(1, tx, ctrl_tx, sender_tx).await;
            rx.push((data_rx, ctrl_rx, sender_rx));
        }
        let acc = {
            let s = server.clone();
            tokio::spawn(async move { s.accept(1).await })
        };
        let slack = Duration::from_millis(500);
        let r = tokio::time::timeout(REJOIN_T_A + slack, client.connect(1, proxy)).await;
        let r = r.expect("connect(1) through a dropping path resolves within T_a + 500 ms (the silence release)");
        assert_eq!(format!("{r:?}"), "Ok(None)", "a released first attempt is not a join and not an error");
        open.store(true, Relaxed);
        let joined = tokio::time::timeout(REJOIN_T_A + slack, acc).await.expect("accept(1) resolves within T_a + 500 ms of the path coming up");
        joined.unwrap().expect("the server accepts leg 1");
        // The client's owner learns of the join from its own attempt, a moment after the server's accept.
        tokio::time::timeout(slack, client.all_joined(2)).await.expect("the client's leg 1 joins");
        client.send_control(1, ControlMessage::Ping { timestamp_us: 1 }).await.unwrap();
        server.send_control(1, ControlMessage::Ping { timestamp_us: 2 }).await.unwrap();
        for (i, (_, ctrl_rx, _)) in rx.iter_mut().enumerate() {
            let m = tokio::time::timeout(Duration::from_secs(5), ctrl_rx.recv()).await.unwrap_or_else(|_| panic!("end {i}: no message on leg 1"));
            assert!(matches!(m, Some((1, _))), "end {i}: {m:?}");
        }
    }

    /// Two token-less legs dialled at once (bypassing the ordered round) both join, and the server never
    /// supersedes: one connection proves the pre-shared key at a time (the opener), the other waits for the token.
    /// Red on main: both legs prove the key, the server supersedes the second and the client redials.
    #[tokio::test]
    async fn two_token_less_legs_dialled_at_once_both_join_and_the_server_never_supersedes() {
        let (server, client, addrs) = two_path_pair().await;
        let all = async { tokio::join!(client.connect(0, addrs[0]), client.connect(1, addrs[1]), server.accept(0), server.accept(1)) };
        let (c0, c1, s0, s1) = tokio::time::timeout(Duration::from_secs(20), all).await.expect("both legs join");
        c0.unwrap();
        c1.unwrap();
        s0.unwrap();
        s1.unwrap();
        assert!(tokio::time::timeout(Duration::from_millis(300), server.superseded()).await.is_err(), "the server superseded the client's own session");
        assert_eq!(server.refused_handshakes(), 0);
    }

    /// Decision 5: only silence keeps a start waiting. A first attempt that reaches the server and is refused (a
    /// wrong key, a symbol size other than the session's) still ends at once with its error, as on main: an
    /// error of the first attempt is the engine's, never a release.
    #[tokio::test]
    async fn old_fast_errors_stay_fast() {
        let (server, client, addrs) = two_path_pair().await;
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        let server = Arc::new(server);
        let waiting = {
            let s = server.clone();
            tokio::spawn(async move { s.accept(1).await })
        };
        // Another key.
        let t0 = std::time::Instant::now();
        let r = tokio::time::timeout(Duration::from_secs(2), super::session_binding_tests::stranger(2).await.connect(1, addrs[1])).await;
        assert!(r.expect("a wrong key is refused at once, not released after T_a").is_err());
        // The session's key and token, another symbol size than the one the server's session holds.
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let odd = QuicTransport::new(&[any, any], false, 512, Psk::insecure()).await.unwrap();
        odd.use_session_of(&client);
        let r = tokio::time::timeout(Duration::from_secs(2), odd.connect(1, addrs[1])).await;
        assert!(r.expect("a symbol size refusal ends the attempt at once").is_err());
        assert!(t0.elapsed() < Duration::from_secs(3), "{:?}", t0.elapsed());
        assert_eq!(server.refused_handshakes(), 2, "both were refused at the server and counted");
        waiting.abort();
    }

    /// KNOWN LIMIT (same on main): the server's reply to the first Handshake is lost for good, so the server has
    /// stamped leg 0 and holds the session token while the client never adopted it. The client's attempt ends at
    /// its idle timeout; a later leg then proves the pre-shared key again and the server, which holds a session,
    /// supersedes it (ADR-0088). The server restarts for the client's next dial: slow, not wedged. The test pins
    /// that shape; it is not a promise that the case is closed.
    #[tokio::test]
    async fn a_lost_psk_reply_ends_in_a_supersede_not_a_wedge() {
        let _ = rustls::crypto::ring::default_provider().install_default();
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let server = Arc::new(QuicTransport::new(&[any, any], true, 1200, Psk::insecure()).await.unwrap());
        let client = QuicTransport::with_idle_timeout(&[any, any], false, 1200, Duration::from_secs(2), Psk::insecure()).await.unwrap();
        let addrs: Vec<SocketAddr> =
            (0..2).map(|i| SocketAddr::new("127.0.0.1".parse().unwrap(), server.local_addr(i).unwrap().port())).collect();
        // A path that carries the QUIC handshake (long headers) and loses everything the server sends after it.
        let lost_cs = tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap();
        let proxy = lost_cs.local_addr().unwrap();
        let out = tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap();
        out.connect(addrs[0]).await.unwrap();
        let (lost_cs, out) = (Arc::new(lost_cs), Arc::new(out));
        let from: Arc<parking_lot::Mutex<Option<SocketAddr>>> = Default::default();
        {
            let (cs, o, from) = (lost_cs.clone(), out.clone(), from.clone());
            tokio::spawn(async move {
                let mut buf = vec![0u8; 65536];
                while let Ok((n, a)) = cs.recv_from(&mut buf).await {
                    *from.lock() = Some(a);
                    let _ = o.send(&buf[..n]).await;
                }
            });
        }
        tokio::spawn(async move {
            let mut buf = vec![0u8; 65536];
            while let Ok(n) = out.recv(&mut buf).await {
                let to = *from.lock();
                // Long header (QUIC handshake) passes; short header (the Handshake reply and all after) is lost.
                if let (true, Some(to)) = (buf[0] & 0x80 != 0, to) {
                    let _ = lost_cs.send_to(&buf[..n], to).await;
                }
            }
        });
        let acc = {
            let s = server.clone();
            tokio::spawn(async move { s.accept(0).await })
        };
        let first = tokio::time::timeout(Duration::from_secs(10), client.connect(0, proxy)).await.expect("the attempt ends at the idle timeout");
        assert!(first.is_err(), "the reply never arrived, so the attempt cannot have joined: {first:?}");
        acc.await.unwrap().expect("the server answered and stamped leg 0");
        assert!(server.session.token().is_some() && client.session.token().is_none(), "the server holds the session, the client never adopted it");
        let dial = tokio::spawn({
            let s = server.clone();
            async move { s.accept(1).await }
        });
        let _ = tokio::time::timeout(Duration::from_secs(3), client.connect(1, addrs[1])).await;
        tokio::time::timeout(Duration::from_secs(5), server.superseded()).await.expect("the second proof under the key supersedes");
        dial.abort();
    }

    /// A runtime path whose peer is unreachable for 5 s joins when it returns: its single attempt has no silence
    /// release (it keeps quinn's idle bound, as on main), so quinn's own retransmissions land once the path is up.
    #[tokio::test]
    async fn a_runtime_path_joins_when_its_peer_is_back_after_5_s() {
        let (server, client, addrs) = two_path_pair().await;
        let (server, client) = (Arc::new(server), Arc::new(client));
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        client.set_peer_symbol_size(1200);
        let (proxy, open) = gated_proxy(addrs[1]).await;
        let acc = {
            let s = server.clone();
            tokio::spawn(async move { s.accept(1).await })
        };
        let any: SocketAddr = "127.0.0.1:0".parse().unwrap();
        let add = {
            let c = client.clone();
            tokio::spawn(async move { c.add_path(2, any, Some(proxy)).await })
        };
        tokio::time::sleep(Duration::from_secs(5)).await;
        assert!(!add.is_finished(), "add_path gave up while the peer was unreachable (a release after T_a)");
        open.store(true, Relaxed);
        tokio::time::timeout(Duration::from_secs(12), add).await.expect("add_path resolves once the peer is back").unwrap().expect("the path joins");
        acc.await.unwrap().expect("the server accepts the runtime path");
        assert!(client.is_joined(2));
    }

    /// An attempt that hears the peer before T_a but whose QUIC handshake completes after start + T_a is not
    /// released: the socket's stamp moves the release to T_a after the last datagram heard, and the completed
    /// handshake disarms it. The server's first datagram arrives at 0.5 s, the rest of its flight at 2.4 s.
    #[tokio::test]
    async fn an_attempt_that_hears_the_peer_early_and_completes_after_t_a_is_not_released() {
        let (server, client, addrs) = two_path_pair().await;
        let server = Arc::new(server);
        let (c, s) = tokio::join!(client.connect(0, addrs[0]), server.accept(0));
        c.unwrap();
        s.unwrap();
        let client_side = Arc::new(tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap());
        let proxy = client_side.local_addr().unwrap();
        let server_side = Arc::new(tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap());
        server_side.connect(addrs[1]).await.unwrap();
        let from: Arc<parking_lot::Mutex<Option<SocketAddr>>> = Default::default();
        {
            let (cs, ss, from) = (client_side.clone(), server_side.clone(), from.clone());
            tokio::spawn(async move {
                let mut buf = vec![0u8; 65536];
                while let Ok((n, a)) = cs.recv_from(&mut buf).await {
                    *from.lock() = Some(a);
                    let _ = ss.send(&buf[..n]).await;
                }
            });
        }
        {
            let (cs, ss) = (client_side.clone(), server_side.clone());
            tokio::spawn(async move {
                let mut buf = vec![0u8; 65536];
                let mut first = true;
                while let Ok(n) = ss.recv(&mut buf).await {
                    let (to, d) = (*from.lock(), if first { 500 } else { 2_400 });
                    first = false;
                    let (cs, data) = (cs.clone(), buf[..n].to_vec());
                    tokio::spawn(async move {
                        tokio::time::sleep(Duration::from_millis(d)).await;
                        if let Some(to) = to {
                            let _ = cs.send_to(&data, to).await;
                        }
                    });
                }
            });
        }
        let acc = {
            let s = server.clone();
            tokio::spawn(async move { s.accept(1).await })
        };
        let t0 = std::time::Instant::now();
        let r = tokio::time::timeout(Duration::from_secs(8), client.connect(1, proxy)).await.expect("the attempt resolves");
        let took = t0.elapsed();
        assert_eq!(format!("{r:?}"), "Ok(Some(1200))", "joined, not released");
        assert!(took > REJOIN_T_A, "the handshake completed in {took:?}: the row did not exercise a completion after T_a");
        assert_eq!(client.view(1).unwrap().ctr.start_attempts.load(Relaxed), 1, "at attempt 1");
        acc.await.unwrap().unwrap();
    }
}
