//! Deterministic simulation network under quinn (ADR-0082, test-detection
//! plan S8; feasibility in `docs/derivations/sim-spike.md`). `--features sim`
//! only; never in the release binary.
//!
//! [`SimRuntime`] wraps quinn's tokio runtime. Its `wrap_udp_socket` keeps
//! the real bound socket alive (never polled) and returns a [`SimSocket`] on
//! a deterministic virtual address: a configured server address, or
//! 127.0.0.1:50000+n for each client bind in bind order. Each direction is
//! one FIFO link: serialization at `rate_bps`, a fixed one-way `delay`, a
//! seeded jitter, a drop-tail queue and seeded Bernoulli loss (both streams
//! keyed by the seed and the direction, not by the server's real port), plus an
//! optional client-to-server blackout. A link may instead lose in bursts
//! ([`Burst`]: Gilbert-Elliott, or discrete-Weibull bursts: the L0 shim's
//! models, `transport/l0_netem.rs`), and a send may cost CPU
//! ([`SimNet::set_send_cost`]): a sender that outruns its budget gets
//! `WouldBlock`, like a real socket under backpressure. Every send (with its fate) and every
//! receive goes into the trace as `virt_us TX|RX dir src>dst ord len fate`.
//!
//! **Determinism.** The runtime is current-thread with paused time, so time
//! advances only when every task is idle; tokio's `select!` order is seeded
//! ([`runtime`], which needs `--cfg tokio_unstable`); the engine clock and
//! RNG (`crate::clock`) follow the paused clock and one seed; quinn's RNG is
//! seeded per endpoint ([`endpoint_config`]); per-path maps are ordered.
//! Process-global statics (the clock's RNG, `net::now_us`'s base, the test
//! seams) make it one scenario per process.
//!
//! **Time resolution: 1 ms.** tokio's timer wheel has 1 ms slots and the
//! paused clock auto-advances to the next timer deadline, so every virtual
//! timestamp is a multiple of 1 ms. Sub-ms serialization and pacing collapse
//! into 1 ms bursts. Jitter therefore needs an amplitude of several ms to
//! show up as RTT variance; with jitter off, a fixed-delay link has zero RTT
//! variance (the spike measured srtt exactly 22 000 µs, sigma 0).
//!
//! **Jitter does not reorder.** A datagram's delivery time is clamped to be
//! no earlier than the previous one's on the same direction (FIFO), so
//! jitter moves RTT samples but never reorders the link. The jitter draws
//! come from their own stream, so turning jitter on does not change which
//! datagrams the Bernoulli loss drops.

// `cfg(tokio_unstable)` is set only by sim builds (RUSTFLAGS), so rustc's
// check-cfg does not know it.
#![allow(unexpected_cfgs)]

use quinn::udp::{RecvMeta, Transmit};
use quinn::{ConnectionId, ConnectionIdGenerator};
use std::collections::{BTreeMap, VecDeque};
use std::fmt;
use std::future::Future;
use std::io::{self, IoSliceMut};
use std::net::SocketAddr;
use std::pin::Pin;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::{Arc, Mutex};
use std::task::{Context, Poll, Waker};
use std::time::Duration;
use tokio::time::{Instant, Sleep};

/// Per-datagram delay jitter, added to the fixed one-way delay.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Jitter {
    None,
    /// Uniform in [0, max).
    Uniform { max: Duration },
    /// Normal with this standard deviation, truncated so the total one-way
    /// delay never goes below zero.
    Normal { sigma: Duration },
}

/// One direction's link parameters.
#[derive(Clone, Debug)]
pub struct LinkCfg {
    pub rate_bps: f64,
    pub delay: Duration,
    pub jitter: Jitter,
    /// Bernoulli loss probability per datagram (used when `burst` is `None`).
    pub loss: f64,
    pub queue_bytes: usize,
    /// Burst loss instead of Bernoulli.
    pub burst: Option<Burst>,
}

/// A bursty loss process, one datagram per step. Ported from the L0 shim
/// (`transport/l0_netem.rs`), same draws and same laws.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Burst {
    /// Two states, loss in Bad (the state before the step transition, as
    /// in the shim): P(Good to Bad) = `p`, P(Bad to Good) = `q` per
    /// datagram. Stationary loss p / (p + q), mean burst 1 / q.
    GilbertElliott { p: f64, q: f64 },
    /// Geometric Good sojourns (burst onset probability `onset` per
    /// datagram), discrete-Weibull Bad sojourns by inverse transform:
    /// B = ceil((ln U / ln theta)^(1/k)), P(B > n) = theta^(n^k), capped at
    /// 10 000. Heavy-tailed for k < 1.
    Weibull { onset: f64, theta: f64, k: f64 },
}

/// One direction loss process: its state and its law.
#[derive(Clone, Debug)]
pub struct LossProc {
    loss: f64,
    burst: Option<Burst>,
    bad: bool,
    left: u64,
}

impl LossProc {
    pub fn new(loss: f64, burst: Option<Burst>) -> Self {
        LossProc { loss, burst, bad: false, left: 0 }
    }

    /// Whether the next datagram is lost; `rng` is the stream state.
    pub fn next_lost(&mut self, rng: &mut u64) -> bool {
        match self.burst {
            None => uniform(rng) < self.loss,
            Some(Burst::GilbertElliott { p, q }) => {
                let lost = self.bad;
                let u = uniform(rng);
                if self.bad {
                    if u < q {
                        self.bad = false;
                    }
                } else if u < p {
                    self.bad = true;
                }
                lost
            }
            Some(Burst::Weibull { onset, theta, k }) => {
                if self.left > 0 {
                    self.left -= 1;
                    return true;
                }
                if uniform(rng) < onset {
                    let uu = uniform(rng).max(1e-300);
                    let b = (uu.ln() / theta.ln()).powf(1.0 / k).ceil().clamp(1.0, 10_000.0) as u64;
                    self.left = b - 1; // this datagram is the burst first
                    true
                } else {
                    false
                }
            }
        }
    }
}

/// CPU-cost slot: the timer wheel resolution, 1 ms.
const SLOT: Duration = Duration::from_millis(1);

impl LinkCfg {
    /// 40 Mbit/s, 10 ms one-way, uniform 0-4 ms jitter, 500 kB queue.
    pub fn default_40m(loss: f64) -> Self {
        LinkCfg {
            rate_bps: 40e6,
            delay: Duration::from_millis(10),
            jitter: Jitter::Uniform { max: Duration::from_millis(4) },
            loss,
            queue_bytes: 500_000,
            burst: None,
        }
    }
}

/// Drop every client-to-server datagram from its `start_dgram`-th one
/// (counting only datagrams of at least `min_len` bytes) for `dur`.
#[derive(Clone, Debug)]
pub struct Blackout {
    pub start_dgram: u64,
    pub min_len: usize,
    pub dur: Duration,
}

/// Which direction of one leg a [`LegBlackout`] cuts.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BlackDir {
    ClientToServer,
    ServerToClient,
    Both,
}

/// Drop every datagram of one leg, in the given direction(s), from virtual
/// time `start` (since [`SimNet::install`]) for `dur`. Time-keyed, unlike
/// [`Blackout`], which counts datagrams (the leg-rejoin screen's outages,
/// `docs/derivations/leg-liveness.md` §8.6).
#[derive(Clone, Debug)]
pub struct LegBlackout {
    pub server: SocketAddr,
    pub dir: BlackDir,
    pub start: Duration,
    pub dur: Duration,
}

/// From virtual time `at`, one leg's one-way delay is `one_way` in both
/// directions (T9: an RTT above the attempt period T_a).
#[derive(Clone, Debug)]
struct LegDelayAt {
    server: SocketAddr,
    at: Duration,
    one_way: Duration,
}

pub struct SimNet {
    t0: Instant,
    seed: u64,
    st: Mutex<NetState>,
    trace: Mutex<Vec<String>>,
    /// Virtual µs of the last event (read by a wall-clock watchdog thread).
    pub last_virt_us: AtomicU64,
    pub events: AtomicU64,
}

struct Dir {
    cfg: LinkCfg,
    next_free: Instant,
    last_at: Instant,
    loss_rng: u64,
    loss: LossProc,
    jitter_rng: u64,
    ord: u64,
    big: u64,
    black_until: Option<Instant>,
}

struct NetState {
    socks: BTreeMap<SocketAddr, Arc<SockQ>>,
    servers: Vec<SocketAddr>,
    next_port: u16,
    c2s: LinkCfg,
    s2c: LinkCfg,
    /// Per-server link override (c2s, s2c), by the server's address.
    per_server: BTreeMap<SocketAddr, (LinkCfg, LinkCfg)>,
    dirs: BTreeMap<(SocketAddr, SocketAddr), Dir>,
    blackout: Option<Blackout>,
    /// Per-leg, per-direction, time-keyed blackouts (empty: none).
    leg_blackouts: Vec<LegBlackout>,
    /// Per-leg one-way delay overrides from a time on (empty: none).
    leg_delays: Vec<LegDelayAt>,
    /// Sender CPU per datagram (zero: free).
    send_cost: Duration,
}

#[derive(Default)]
struct SockQ {
    /// The virtual time this socket CPU is busy until.
    cpu_free: Mutex<Option<Instant>>,
    q: Mutex<VecDeque<(Instant, SocketAddr, Vec<u8>, u64)>>,
    waker: Mutex<Option<Waker>>,
    sleep: Mutex<Option<Pin<Box<Sleep>>>>,
}

/// SplitMix64's output mix (also the engine RNG's, `crate::clock`).
pub fn splitmix_mix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

fn next_u64(state: &mut u64) -> u64 {
    *state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
    splitmix_mix(*state)
}

fn uniform(state: &mut u64) -> f64 {
    (next_u64(state) >> 11) as f64 / (1u64 << 53) as f64
}

fn jitter_us(j: Jitter, state: &mut u64) -> f64 {
    match j {
        Jitter::None => 0.0,
        Jitter::Uniform { max } => uniform(state) * max.as_micros() as f64,
        Jitter::Normal { sigma } => {
            // Box-Muller; u1 in (0, 1].
            let u1 = 1.0 - uniform(state);
            let u2 = uniform(state);
            (-2.0 * u1.ln()).sqrt() * (std::f64::consts::TAU * u2).cos() * sigma.as_micros() as f64
        }
    }
}

static NET: Mutex<Option<Arc<SimNet>>> = Mutex::new(None);

impl SimNet {
    /// Install the network and seed the engine clock's RNG. Must be called
    /// inside the paused runtime, before any endpoint binds.
    pub fn install(seed: u64, servers: Vec<SocketAddr>, c2s: LinkCfg, s2c: LinkCfg, blackout: Option<Blackout>) -> Arc<SimNet> {
        crate::clock::activate_sim(seed);
        let net = Arc::new(SimNet {
            t0: Instant::now(),
            seed,
            st: Mutex::new(NetState {
                socks: BTreeMap::new(),
                servers,
                next_port: 50_000,
                c2s,
                s2c,
                per_server: BTreeMap::new(),
                dirs: BTreeMap::new(),
                blackout,
                leg_blackouts: Vec::new(),
                leg_delays: Vec::new(),
                send_cost: Duration::ZERO,
            }),
            trace: Mutex::new(Vec::new()),
            last_virt_us: AtomicU64::new(0),
            events: AtomicU64::new(0),
        });
        *NET.lock().unwrap() = Some(net.clone());
        net
    }

    /// Give one server's path its own link in each direction (a slow leg).
    /// Call before the first datagram of that path is sent.
    pub fn set_server_link(&self, server: SocketAddr, c2s: LinkCfg, s2c: LinkCfg) {
        self.st.lock().unwrap().per_server.insert(server, (c2s, s2c));
    }

    /// Cut leg `server` in `dir` from virtual time `start` (since install) for `dur`.
    /// May be called any time before the blackout starts; several may overlap.
    pub fn add_leg_blackout(&self, server: SocketAddr, dir: BlackDir, start: Duration, dur: Duration) {
        self.st.lock().unwrap().leg_blackouts.push(LegBlackout { server, dir, start, dur });
    }

    /// From virtual time `at` (since install), leg `server`'s one-way delay is
    /// `one_way` in both directions. The link stays FIFO.
    pub fn set_leg_delay_at(&self, server: SocketAddr, at: Duration, one_way: Duration) {
        self.st.lock().unwrap().leg_delays.push(LegDelayAt { server, at, one_way });
    }

    /// CPU cost per datagram sent, per socket: each send makes the socket
    /// CPU busy for `cost`; a socket busy for a full timer slot ahead returns
    /// `WouldBlock` and its poller wakes when it is free. The sender rate
    /// is then bounded by 1 / `cost` instead of the engine speed.
    pub fn set_send_cost(&self, cost: Duration) {
        self.st.lock().unwrap().send_cost = cost;
    }

    /// The trace so far, one event per line.
    pub fn trace(&self) -> String {
        let t = self.trace.lock().unwrap();
        let mut s = t.join("\n");
        s.push('\n');
        s
    }

    fn us(&self, t: Instant) -> u64 {
        t.saturating_duration_since(self.t0).as_micros() as u64
    }

    fn log(&self, line: String) {
        self.events.fetch_add(1, Relaxed);
        self.trace.lock().unwrap().push(line);
    }

    fn send(&self, src: SocketAddr, dst: SocketAddr, data: &[u8]) {
        let now = Instant::now();
        let tus = self.us(now);
        self.last_virt_us.store(tus, Relaxed);
        let mut st = self.st.lock().unwrap();
        let to_server = st.servers.contains(&dst);
        let own = st.per_server.get(if to_server { &dst } else { &src });
        let cfg = match (own, to_server) {
            (Some((c, _)), true) => c.clone(),
            (Some((_, s)), false) => s.clone(),
            (None, true) => st.c2s.clone(),
            (None, false) => st.s2c.clone(),
        };
        // Stream key per direction: a server by its index, a client by its
        // virtual port. Never the server's real port: that is a harness
        // choice, and keying on it redrew every loss and jitter sample.
        let key = |a: &SocketAddr| st.servers.iter().position(|s| s == a).map_or(a.port() as u64, |i| i as u64);
        let base = self.seed ^ (key(&src) << 16) ^ key(&dst);
        let blackout = st.blackout.clone();
        let dq = st.socks.get(&dst).cloned();
        // The leg seams: read before `dirs` is borrowed; both are no-ops when unset.
        let leg = if to_server { dst } else { src };
        let el = now.saturating_duration_since(self.t0);
        let leg_cut = st.leg_blackouts.iter().any(|b| {
            b.server == leg
                && match b.dir {
                    BlackDir::ClientToServer => to_server,
                    BlackDir::ServerToClient => !to_server,
                    BlackDir::Both => true,
                }
                && el >= b.start
                && el < b.start + b.dur
        });
        let leg_delay = st.leg_delays.iter().filter(|r| r.server == leg && el >= r.at).last().map(|r| r.one_way);
        let d = st.dirs.entry((src, dst)).or_insert_with(|| Dir {
            loss: LossProc::new(cfg.loss, cfg.burst),
            cfg,
            next_free: now,
            last_at: now,
            loss_rng: splitmix_mix(base),
            jitter_rng: splitmix_mix(base ^ 0x6A09_E667_F3BC_C908),
            ord: 0,
            big: 0,
            black_until: None,
        });
        if let Some(ow) = leg_delay {
            d.cfg.delay = ow;
        }
        d.ord += 1;
        let ord = d.ord;
        let tag = if to_server { "c>s" } else { "s>c" };
        let mut black_start = None;
        if to_server {
            if let Some(b) = &blackout {
                if data.len() >= b.min_len {
                    d.big += 1;
                    if d.big == b.start_dgram && d.black_until.is_none() {
                        d.black_until = Some(now + b.dur);
                        black_start = Some(b.dur);
                    }
                }
            }
        }
        // Draw both streams for every datagram, so each stream's sequence
        // depends only on the datagram count, not on the other's outcomes.
        let lost = d.loss.next_lost(&mut d.loss_rng);
        let jit = jitter_us(d.cfg.jitter, &mut d.jitter_rng);
        let q_us = d.next_free.saturating_duration_since(now).as_micros() as u64;
        let fate = if d.black_until.is_some_and(|u| now < u) || leg_cut {
            "drop_black"
        } else if lost {
            "drop_loss"
        } else {
            let backlog = d.next_free.saturating_duration_since(now);
            let qbytes = (backlog.as_secs_f64() * d.cfg.rate_bps / 8.0) as usize;
            if qbytes + data.len() > d.cfg.queue_bytes {
                "drop_queue"
            } else {
                let ser = Duration::from_secs_f64(data.len() as f64 * 8.0 / d.cfg.rate_bps);
                d.next_free = d.next_free.max(now) + ser;
                let one_way = (d.cfg.delay.as_micros() as f64 + jit).max(0.0);
                let at = (d.next_free + Duration::from_micros(one_way as u64)).max(d.last_at);
                d.last_at = at;
                if let Some(q) = &dq {
                    q.q.lock().unwrap().push_back((at, src, data.to_vec(), ord));
                    if let Some(w) = q.waker.lock().unwrap().take() {
                        w.wake();
                    }
                    "ok"
                } else {
                    "drop_nosock"
                }
            }
        };
        drop(st);
        if let Some(dur) = black_start {
            self.log(format!("{tus} BLACKOUT_START {tag} ord={ord} dur_ms={}", dur.as_millis()));
        }
        self.log(format!("{tus} TX {tag} {}>{} ord={ord} len={} {fate} q_us={q_us}", src.port(), dst.port(), data.len()));
    }
}

/// The installed network, if any.
pub fn net() -> Option<Arc<SimNet>> {
    NET.lock().unwrap().clone()
}

/// Virtual µs since the network was installed (the clock the leg seams and
/// the trace use), `None` without a network. The `[LIVE]` readout stamps it.
pub fn virt_us() -> Option<u64> {
    net().map(|n| n.us(Instant::now()))
}

/// A second client in the same process (the harness's stranger) would draw the real client's seeded
/// connection ids and initial destination id: its Initial would then be routed to the real client's live
/// connection and never reach `Endpoint::accept`. `set_stream_salt(n)` moves the streams of every endpoint
/// and client config built afterwards; 0 (the default) is the unsalted run, so no existing trace moves.
static STREAM_SALT: AtomicU64 = AtomicU64::new(0);

pub fn set_stream_salt(salt: u64) {
    STREAM_SALT.store(salt, Relaxed);
}

/// `crate::clock::endpoint_config` under `sim`: with a network installed,
/// put the endpoint on it and seed quinn's RNG from the scenario seed.
pub(crate) fn endpoint_config(
    runtime: &mut Arc<dyn quinn::Runtime>,
    role: &str,
    path_id: crate::scheduler::PathId,
) -> quinn::EndpointConfig {
    let Some(net) = net() else { return quinn::EndpointConfig::default() };
    *runtime = Arc::new(SimRuntime(runtime.clone()));
    let mut s = net.seed ^ ((path_id as u64) << 8) ^ if role == "server" { 0x5a } else { 0xa5 } ^ splitmix_mix(STREAM_SALT.load(Relaxed));
    // quinn's default reset key and connection-id generator draw from the OS
    // RNG; under the sim both come from the endpoint's seed stream.
    let mut cfg = quinn::EndpointConfig::new(Arc::new(SimHmac(next_u64(&mut s))));
    let cids = Arc::new(AtomicU64::new(next_u64(&mut s)));
    cfg.cid_generator(move || Box::new(SimCid(splitmix_mix(cids.fetch_add(0x9E37_79B9_7F4A_7C15, Relaxed)))));
    let mut seed = [0u8; 32];
    for c in seed.chunks_mut(8) {
        c.copy_from_slice(&next_u64(&mut s).to_le_bytes());
    }
    cfg.rng_seed(Some(seed));
    cfg
}

/// `crate::clock::client_config` under an active simulation: the client's
/// initial destination connection id (20 bytes, quinn's default length) from
/// the scenario seed instead of the OS RNG.
pub(crate) fn client_config(mut config: quinn::ClientConfig) -> quinn::ClientConfig {
    if let Some(net) = net() {
        let state = Arc::new(AtomicU64::new(splitmix_mix(net.seed ^ 0x1D_C1D0 ^ splitmix_mix(STREAM_SALT.load(Relaxed)))));
        config.initial_dst_cid_provider(Arc::new(move || {
            let mut b = [0u8; 24];
            for c in b.chunks_mut(8) {
                c.copy_from_slice(&splitmix_mix(state.fetch_add(0x9E37_79B9_7F4A_7C15, Relaxed)).to_le_bytes());
            }
            ConnectionId::new(&b[..20])
        }));
    }
    config
}

/// Seeded 8-byte connection ids (quinn's default length, no lifetime).
struct SimCid(u64);

impl ConnectionIdGenerator for SimCid {
    fn generate_cid(&mut self) -> ConnectionId {
        ConnectionId::new(&next_u64(&mut self.0).to_le_bytes())
    }
    fn cid_len(&self) -> usize {
        8
    }
    fn cid_lifetime(&self) -> Option<Duration> {
        None
    }
}

/// A keyed, deterministic, NOT cryptographic stand-in for quinn's
/// stateless-reset HMAC: tokens only need to be stable per key and data.
struct SimHmac(u64);

impl SimHmac {
    fn mac(&self, data: &[u8]) -> [u8; 32] {
        let mut h = self.0;
        for c in data.chunks(8) {
            let mut w = [0u8; 8];
            w[..c.len()].copy_from_slice(c);
            h = splitmix_mix(h ^ u64::from_le_bytes(w)).wrapping_add(c.len() as u64);
        }
        let mut out = [0u8; 32];
        for o in out.chunks_mut(8) {
            o.copy_from_slice(&next_u64(&mut h).to_le_bytes());
        }
        out
    }
}

impl quinn::crypto::HmacKey for SimHmac {
    fn sign(&self, data: &[u8], out: &mut [u8]) {
        out.copy_from_slice(&self.mac(data)[..out.len()]);
    }
    fn signature_len(&self) -> usize {
        32
    }
    fn verify(&self, data: &[u8], sig: &[u8]) -> Result<(), quinn::crypto::CryptoError> {
        if sig.len() <= 32 && self.mac(data)[..sig.len()] == *sig {
            Ok(())
        } else {
            Err(quinn::crypto::CryptoError)
        }
    }
}

/// A fixed Ed25519 key (PKCS#8 v1: the RFC 8410 prefix and a constant seed),
/// so the server certificate is the same every run, and its TLS signature
/// (Ed25519 is deterministic, 64 bytes) has a fixed length.
const SIM_ED25519_PKCS8: [u8; 48] = {
    let mut k = [0x5a; 48];
    let prefix = [0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20];
    let mut i = 0;
    while i < prefix.len() {
        k[i] = prefix[i];
        i += 1;
    }
    k
};

/// `crate::clock::self_signed` under an active simulation.
pub(crate) fn self_signed(names: Vec<String>) -> Result<rcgen::CertifiedKey, rcgen::Error> {
    let der = rustls::pki_types::PrivatePkcs8KeyDer::from(&SIM_ED25519_PKCS8[..]);
    let key_pair = rcgen::KeyPair::try_from(&der)?;
    let cert = rcgen::CertificateParams::new(names)?.self_signed(&key_pair)?;
    Ok(rcgen::CertifiedKey { cert, key_pair })
}

/// The simulation runtime: current-thread, paused time, `select!` order
/// seeded. Needs `--cfg tokio_unstable` (tokio's `Builder::rng_seed`); sim
/// builds set it in `RUSTFLAGS`, never the release build.
#[cfg(tokio_unstable)]
pub fn runtime(seed: u64) -> tokio::runtime::Runtime {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .start_paused(true)
        .rng_seed(tokio::runtime::RngSeed::from_bytes(&seed.to_le_bytes()))
        .build()
        .expect("sim runtime")
}

#[derive(Debug)]
pub struct SimRuntime(pub Arc<dyn quinn::Runtime>);

impl quinn::Runtime for SimRuntime {
    fn new_timer(&self, i: std::time::Instant) -> Pin<Box<dyn quinn::AsyncTimer>> {
        self.0.new_timer(i)
    }
    fn spawn(&self, future: Pin<Box<dyn Future<Output = ()> + Send>>) {
        self.0.spawn(future)
    }
    fn wrap_udp_socket(&self, t: std::net::UdpSocket) -> io::Result<Arc<dyn quinn::AsyncUdpSocket>> {
        let net = net().ok_or_else(|| io::Error::other("no sim net"))?;
        let real = t.local_addr()?;
        let mut st = net.st.lock().unwrap();
        let addr = if st.servers.contains(&real) {
            real
        } else {
            let p = st.next_port;
            st.next_port += 1;
            SocketAddr::from(([127, 0, 0, 1], p))
        };
        let q = Arc::new(SockQ::default());
        st.socks.insert(addr, q.clone());
        drop(st);
        net.log(format!("0 BIND {addr}"));
        Ok(Arc::new(SimSocket { net, addr, q, _real: t }))
    }
    fn now(&self) -> std::time::Instant {
        self.0.now()
    }
}

pub struct SimSocket {
    net: Arc<SimNet>,
    addr: SocketAddr,
    q: Arc<SockQ>,
    _real: std::net::UdpSocket,
}

impl fmt::Debug for SimSocket {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "SimSocket({})", self.addr)
    }
}

/// Writable once the socket CPU is less than a timer slot ahead (always,
/// with no send cost).
struct CpuPoller {
    sock: Arc<SimSocket>,
    sleep: Option<Pin<Box<Sleep>>>,
}

impl fmt::Debug for CpuPoller {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "CpuPoller({})", self.sock.addr)
    }
}

impl quinn::UdpPoller for CpuPoller {
    fn poll_writable(mut self: Pin<&mut Self>, cx: &mut Context) -> Poll<io::Result<()>> {
        loop {
            let free = *self.sock.q.cpu_free.lock().unwrap();
            let now = Instant::now();
            let Some(f) = free.filter(|f| *f >= now + SLOT) else { return Poll::Ready(Ok(())) };
            // Writable once now + SLOT > f.
            let at = f - SLOT + Duration::from_micros(1);
            match self.sleep.as_mut() {
                Some(s) => s.as_mut().reset(at),
                None => self.sleep = Some(Box::pin(tokio::time::sleep_until(at))),
            }
            if self.sleep.as_mut().unwrap().as_mut().poll(cx).is_pending() {
                return Poll::Pending;
            }
        }
    }
}

impl quinn::AsyncUdpSocket for SimSocket {
    fn create_io_poller(self: Arc<Self>) -> Pin<Box<dyn quinn::UdpPoller>> {
        Box::pin(CpuPoller { sock: self, sleep: None })
    }

    fn try_send(&self, t: &Transmit) -> io::Result<()> {
        let cost = self.net.st.lock().unwrap().send_cost;
        if !cost.is_zero() {
            let now = Instant::now();
            let mut free = self.q.cpu_free.lock().unwrap();
            let f = free.unwrap_or(now).max(now);
            if f >= now + SLOT {
                return Err(io::ErrorKind::WouldBlock.into());
            }
            let n = match t.segment_size {
                Some(s) if s > 0 && s < t.contents.len() => t.contents.len().div_ceil(s) as u32,
                _ => 1,
            };
            *free = Some(f + cost * n);
        }
        match t.segment_size {
            Some(s) if s > 0 && s < t.contents.len() => {
                for c in t.contents.chunks(s) {
                    self.net.send(self.addr, t.destination, c);
                }
            }
            _ => self.net.send(self.addr, t.destination, t.contents),
        }
        Ok(())
    }

    fn poll_recv(&self, cx: &mut Context, bufs: &mut [IoSliceMut<'_>], meta: &mut [RecvMeta]) -> Poll<io::Result<usize>> {
        loop {
            let now = Instant::now();
            let mut got = Vec::new();
            let head;
            {
                let mut q = self.q.q.lock().unwrap();
                while got.len() < bufs.len().min(meta.len()) {
                    match q.front() {
                        Some((at, ..)) if *at <= now => got.push(q.pop_front().unwrap()),
                        _ => break,
                    }
                }
                head = q.front().map(|e| e.0);
            }
            if !got.is_empty() {
                let tus = self.net.us(now);
                self.net.last_virt_us.store(tus, Relaxed);
                let n = got.len();
                for (i, (_, src, data, ord)) in got.into_iter().enumerate() {
                    let len = data.len().min(bufs[i].len());
                    bufs[i][..len].copy_from_slice(&data[..len]);
                    let mut m = RecvMeta::default();
                    m.addr = src;
                    m.len = len;
                    m.stride = len;
                    m.dst_ip = Some(self.addr.ip());
                    meta[i] = m;
                    let tag = if src.port() >= 50_000 { "c>s" } else { "s>c" };
                    self.net.log(format!("{tus} RX {tag} {}>{} ord={ord} len={len}", src.port(), self.addr.port()));
                }
                return Poll::Ready(Ok(n));
            }
            *self.q.waker.lock().unwrap() = Some(cx.waker().clone());
            let Some(at) = head else { return Poll::Pending };
            let mut sl = self.q.sleep.lock().unwrap();
            match sl.as_mut() {
                Some(s) => s.as_mut().reset(at),
                None => *sl = Some(Box::pin(tokio::time::sleep_until(at))),
            }
            if sl.as_mut().unwrap().as_mut().poll(cx).is_pending() {
                return Poll::Pending;
            }
            // The head is due now: loop and take it.
        }
    }

    fn local_addr(&self) -> io::Result<SocketAddr> {
        Ok(self.addr)
    }
}

// ── Seeded rustls randomness and the NEW_TOKEN key ───────────────────────

static RAND_FILLS: AtomicU64 = AtomicU64::new(0);
static TOKEN_AEAD: AtomicU64 = AtomicU64::new(0);

/// How often the seeded seams ran (an executes-witness for the tests).
#[derive(Clone, Copy, Debug)]
pub struct Witness {
    pub rand_fills: u64,
    pub token_aead: u64,
}

pub fn witness() -> Witness {
    Witness { rand_fills: RAND_FILLS.load(Relaxed), token_aead: TOKEN_AEAD.load(Relaxed) }
}

/// rustls `SecureRandom` from a seed stream: client and server random, session
/// ids, ticket keys. NOT secure. The key-exchange shares come from ring own
/// RNG and stay unseeded (ring `SecureRandom` is sealed): content, never a length.
pub struct SimRandom(AtomicU64);

impl SimRandom {
    pub fn new(seed: u64) -> Self {
        SimRandom(AtomicU64::new(splitmix_mix(seed ^ 0x7255_7354_5f52_4e44)))
    }
}

impl fmt::Debug for SimRandom {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "SimRandom")
    }
}

impl rustls::crypto::SecureRandom for SimRandom {
    fn fill(&self, buf: &mut [u8]) -> Result<(), rustls::crypto::GetRandomFailed> {
        RAND_FILLS.fetch_add(1, Relaxed);
        for c in buf.chunks_mut(8) {
            let w = splitmix_mix(self.0.fetch_add(0x9E37_79B9_7F4A_7C15, Relaxed)).to_le_bytes();
            c.copy_from_slice(&w[..c.len()]);
        }
        Ok(())
    }
}

static TOKEN_DRAWS: AtomicU64 = AtomicU64::new(0);

/// The session token (ADR-0085) from its own stream, keyed by the scenario seed and the draw count, so the
/// draw moves no other stream (`clock::session_token`). NOT secure.
pub fn session_token() -> [u8; 16] {
    let seed = net().map_or(0, |n| n.seed);
    let n = TOKEN_DRAWS.fetch_add(1, Relaxed);
    let base = splitmix_mix(seed ^ 0x5e55_1017_70c3_0000) ^ n.wrapping_mul(0x9E37_79B9_7F4A_7C15);
    let mut t = [0u8; 16];
    t[..8].copy_from_slice(&splitmix_mix(base).to_le_bytes());
    t[8..].copy_from_slice(&splitmix_mix(base ^ 0xA5A5_A5A5_A5A5_A5A5).to_le_bytes());
    t
}

static PROVIDER: std::sync::OnceLock<Arc<rustls::crypto::CryptoProvider>> = std::sync::OnceLock::new();

/// Install the ring provider with [`SimRandom`] as the process default
/// rustls provider (the engine client config builds on the default), and
/// remember it for [`server_config`]. Call before the network is installed.
pub fn install_rustls_provider(seed: u64) {
    let random: &'static SimRandom = Box::leak(Box::new(SimRandom::new(seed)));
    let provider = Arc::new(rustls::crypto::CryptoProvider { secure_random: random, ..rustls::crypto::ring::default_provider() });
    let _ = PROVIDER.set(provider.clone());
    let _ = rustls::crypto::CryptoProvider::install_default((*provider).clone());
}

/// A deterministic stand-in for quinn token key (a ring HKDF salt over a
/// random master key): the AEAD keys derive from the seed and the token random
/// bytes, and seal appends a 16-byte tag, so token lengths are the real ones.
/// NOT secure (the token is plain text with a keyed tag).
pub struct SimTokenKey(u64);

impl SimTokenKey {
    pub fn new(seed: u64) -> Self {
        SimTokenKey(splitmix_mix(seed ^ 0x544f_4b45_4e5f_4b59))
    }
}

struct SimAead(SimHmac);

impl SimAead {
    fn tag(&self, data: &[u8], ad: &[u8]) -> [u8; 16] {
        let mut m = Vec::with_capacity(8 + ad.len() + data.len());
        m.extend_from_slice(&(ad.len() as u64).to_le_bytes());
        m.extend_from_slice(ad);
        m.extend_from_slice(data);
        let mut t = [0u8; 16];
        t.copy_from_slice(&self.0.mac(&m)[..16]);
        t
    }
}

impl quinn::crypto::AeadKey for SimAead {
    fn seal(&self, data: &mut Vec<u8>, additional_data: &[u8]) -> Result<(), quinn::crypto::CryptoError> {
        let t = self.tag(data, additional_data);
        data.extend_from_slice(&t);
        Ok(())
    }

    fn open<'a>(&self, data: &'a mut [u8], additional_data: &[u8]) -> Result<&'a mut [u8], quinn::crypto::CryptoError> {
        let n = data.len().checked_sub(16).ok_or(quinn::crypto::CryptoError)?;
        if self.tag(&data[..n], additional_data)[..] != data[n..] {
            return Err(quinn::crypto::CryptoError);
        }
        Ok(&mut data[..n])
    }
}

impl quinn::crypto::HandshakeTokenKey for SimTokenKey {
    fn aead_from_hkdf(&self, random_bytes: &[u8]) -> Box<dyn quinn::crypto::AeadKey> {
        TOKEN_AEAD.fetch_add(1, Relaxed);
        let mut h = self.0;
        for c in random_bytes.chunks(8) {
            let mut w = [0u8; 8];
            w[..c.len()].copy_from_slice(c);
            h = splitmix_mix(h ^ u64::from_le_bytes(w));
        }
        Box::new(SimAead(SimHmac(h)))
    }
}

/// quinn token time source on the virtual wall clock (it defaults to
/// `SystemTime::now()`).
struct SimTime;

impl quinn::TimeSource for SimTime {
    fn now(&self) -> std::time::SystemTime {
        crate::clock::system_time()
    }
}

/// `crate::clock::server_config` under an active simulation: the provider
/// with the seeded random, the seeded token key and the virtual time source.
pub(crate) fn server_config(
    cert_chain: Vec<rustls::pki_types::CertificateDer<'static>>,
    key: rustls::pki_types::PrivateKeyDer<'static>,
) -> Result<quinn::ServerConfig, rustls::Error> {
    let (Some(provider), Some(net)) = (PROVIDER.get(), net()) else {
        // No simulation: the shared server TLS (early data off) on the ring provider, as `clock::server_config`.
        let tls = crate::clock::server_tls(Arc::new(rustls::crypto::ring::default_provider()), cert_chain, key)?;
        let crypto = quinn::crypto::rustls::QuicServerConfig::try_from(tls)
            .map_err(|e| rustls::Error::General(e.to_string()))?;
        return Ok(quinn::ServerConfig::with_crypto(Arc::new(crypto)));
    };
    // As quinn QuicServerConfig::new: TLS 1.3 only; early data off (ADR-0085, `clock::server_tls`).
    let inner = crate::clock::server_tls(provider.clone(), cert_chain, key)?;
    let crypto = quinn::crypto::rustls::QuicServerConfig::try_from(inner)
        .map_err(|e| rustls::Error::General(e.to_string()))?;
    let mut cfg = quinn::ServerConfig::new(Arc::new(crypto), Arc::new(SimTokenKey::new(net.seed)));
    cfg.time_source(Arc::new(SimTime));
    Ok(cfg)
}
