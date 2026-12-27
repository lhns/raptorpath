//! TUN/TAP virtual network interface.
//!
//! Creates a virtual network interface that captures IP packets from the OS.
//! Packets written to the TUN device appear as if received from the network;
//! packets sent by the OS to the TUN subnet are captured for encoding and
//! multipath transmission.

#[cfg(target_os = "linux")]
mod linux;
#[cfg(target_os = "windows")]
mod windows;
mod session;
pub(crate) mod intake_gauge;
// The seam-only parts (form b, the shaper) are dead code in a release build until one form is named.
#[cfg_attr(not(any(test, feature = "test-seams")), allow(dead_code))]
pub(crate) mod entrance;

pub use session::{TunSession, TunSpec};

/// The entrance rate the user configured (`rate_limit_mbit`, inner IP Mbit/s). `Total`: one number for the
/// tunnel. `PerPath`: one number per path (by bind order), summed over the live paths, so a dark path takes
/// its share away at once.
#[derive(Debug, Clone, PartialEq)]
pub enum RateLimit {
    Total(f64),
    PerPath(Vec<f64>),
}

impl RateLimit {
    /// `"20"` (total) or `"20,10"` (per path); each positive and finite.
    pub fn parse(s: &str) -> anyhow::Result<Self> {
        let v: Vec<f64> = s.split(',').map(|x| x.trim().parse::<f64>()).collect::<Result<_, _>>().map_err(|e| anyhow::anyhow!("rate limit {s:?}: {e}"))?;
        Self::from_values(v, true)
    }

    pub fn from_values(v: Vec<f64>, per_path_if_many: bool) -> anyhow::Result<Self> {
        if v.is_empty() || v.iter().any(|x| !x.is_finite() || *x <= 0.0) {
            anyhow::bail!("rate_limit_mbit must be positive and finite (Mbit/s), got {v:?}");
        }
        Ok(if v.len() == 1 && per_path_if_many { RateLimit::Total(v[0]) } else { RateLimit::PerPath(v) })
    }
}

use bytes::Bytes;
use std::sync::Arc;
use tokio::sync::mpsc;
use entrance::{Deq, FlowInputs, FlowStage};
use intake_gauge::{IntakeGauge, IntakeInputs, IntakeShared};

/// Cheap sanity check that `packet` is a plausible IP datagram before we hand
/// it to the kernel TUN. A TUN in IFF_TUN mode expects a raw IP packet whose
/// first nibble is the IP version; garbage (e.g. a mis-decoded or mis-framed
/// FEC symbol) written verbatim makes the kernel reject the write with EINVAL.
/// Dropping obviously-malformed packets keeps that garbage out of the write
/// path — see the write loops, where a raw write error must not be fatal.
pub(crate) fn looks_like_ip(packet: &[u8]) -> bool {
    match packet.first().map(|b| b >> 4) {
        Some(4) => packet.len() >= 20, // minimum IPv4 header
        Some(6) => packet.len() >= 40, // fixed IPv6 header
        _ => false,
    }
}

/// Platform-agnostic TUN interface: what one engine reads and writes. A device that outlives engines
/// ([`TunDevice`]) lends it out with [`TunDevice::attach`]; the receive half goes back to the device when this
/// is dropped, however the engine ended.
pub struct TunInterface {
    /// Name of the interface
    pub name: String,
    /// Receiver for packets from the OS (to be sent over multipath)
    rx: RxLease,
    /// The `[INTAKE]` gauge (kernel-TUN sources only: the memory devices carry no read stamp).
    gauge: Option<IntakeGauge>,
    /// The entrance limiter's flow stage (`Stack` sources only; the memory devices keep today's path).
    stage: Option<FlowStage>,
    /// The configured entrance rate (`rate_limit_mbit`).
    rate_limit: Option<RateLimit>,
    /// The startup line `[ENTR] entrance=...` has been printed.
    announced: bool,
    /// Sender for packets to inject into the OS (received from multipath)
    pub tx: mpsc::Sender<Bytes>,
}

type RxHome = Arc<parking_lot::Mutex<Option<Rx>>>;

/// The receive half. `Stack` is a kernel device whose reader stamps each packet with `now_us()` as it takes
/// it from the kernel; `Blocking` is a memory device (no stamp).
pub(crate) enum Rx {
    Stack(mpsc::Receiver<(u64, Bytes)>),
    Blocking(mpsc::Receiver<Bytes>),
}

impl Rx {
    fn is_empty(&self) -> bool {
        match self {
            Rx::Stack(r) => r.is_empty(),
            Rx::Blocking(r) => r.is_empty(),
        }
    }
    fn len(&self) -> usize {
        match self {
            Rx::Stack(r) => r.len(),
            Rx::Blocking(r) => r.len(),
        }
    }
    fn drain(&mut self) {
        match self {
            Rx::Stack(r) => while r.try_recv().is_ok() {},
            Rx::Blocking(r) => while r.try_recv().is_ok() {},
        }
    }
}

/// The receive half of a TUN, handed back to its device's `home` on drop (none for a one-shot interface).
struct RxLease {
    rx: Option<Rx>,
    home: Option<RxHome>,
}

impl std::ops::Deref for RxLease {
    type Target = Rx;
    fn deref(&self) -> &Self::Target {
        self.rx.as_ref().expect("the lease holds its receiver until dropped")
    }
}

impl std::ops::DerefMut for RxLease {
    fn deref_mut(&mut self) -> &mut Self::Target {
        self.rx.as_mut().expect("the lease holds its receiver until dropped")
    }
}

impl Drop for RxLease {
    fn drop(&mut self) {
        if let (Some(rx), Some(home)) = (self.rx.take(), self.home.take()) {
            *home.lock() = Some(rx);
        }
    }
}

/// A TUN device that lives as long as the process (ADR-0088): created once, by the run entry point, and
/// attached to each engine in turn. A server restarts its engine for every new client, and a kernel device
/// cannot be created twice under one name while its reader and writer tasks still hold the first one's fd, so
/// the device, its routes and its DNS belong to the process, not to the engine.
pub struct TunDevice {
    name: String,
    /// The receive half while no engine holds it.
    home: RxHome,
    tx: mpsc::Sender<Bytes>,
    /// The device's reader and writer tasks (Windows; on Linux they are OS threads, see `stop`), stopped with the device.
    tasks: Vec<tokio::task::AbortHandle>,
    /// Wakes the OS threads that hold a kernel device's fd; run when the device is dropped (Linux).
    stop: Option<Box<dyn Fn() + Send + Sync>>,
    /// The reader's counters, for the `[INTAKE]` gauge (a `Stack` device only).
    shared: Option<Arc<IntakeShared>>,
    mtu: u16,
}

impl TunDevice {
    pub(crate) fn new(
        name: String,
        rx: mpsc::Receiver<Bytes>,
        tx: mpsc::Sender<Bytes>,
        tasks: Vec<tokio::task::AbortHandle>,
    ) -> Self {
        TunDevice { name, home: Arc::new(parking_lot::Mutex::new(Some(Rx::Blocking(rx)))), tx, tasks, stop: None, shared: None, mtu: 1500 }
    }

    /// A kernel device (its reader and writer are OS threads, woken by `stop`): the reader stamps `(now_us(), packet)` and counts its sends in `shared`.
    #[cfg(target_os = "linux")]
    pub(crate) fn new_stack(
        name: String,
        rx: mpsc::Receiver<(u64, Bytes)>,
        tx: mpsc::Sender<Bytes>,
        tasks: Vec<tokio::task::AbortHandle>,
        stop: Box<dyn Fn() + Send + Sync>,
        shared: Arc<IntakeShared>,
        mtu: u16,
    ) -> Self {
        TunDevice { name, home: Arc::new(parking_lot::Mutex::new(Some(Rx::Stack(rx)))), tx, tasks, stop: Some(stop), shared: Some(shared), mtu }
    }

    /// Create and configure the OS TUN device.
    pub async fn create(config: TunConfig) -> anyhow::Result<Self> {
        #[cfg(target_os = "linux")]
        return linux::create_tun(config).await;
        #[cfg(target_os = "windows")]
        return windows::create_tun(config).await;
        #[cfg(not(any(target_os = "linux", target_os = "windows")))]
        {
            let _ = config;
            anyhow::bail!("TUN interface not supported on this platform")
        }
    }

    /// A memory-backed device (see [`TunInterface::memory`]) that outlives engines; the [`MemTun`] is the
    /// app side, kept across sessions.
    pub fn memory(_mtu: u16) -> (Self, MemTun) {
        let (feed_tx, feed_rx) = mpsc::channel(8192);
        let (deliver_tx, deliver_rx) = mpsc::channel(8192);
        (
            TunDevice::new("mem".to_string(), feed_rx, deliver_tx, Vec::new()),
            MemTun { feed: feed_tx, delivered: deliver_rx },
        )
    }

    pub fn name(&self) -> &str {
        &self.name
    }

    /// The interface one engine runs on. Packets queued while no engine held the device are dropped: they
    /// belong to the session before, and a new session must not read them as its own. Errors while another
    /// engine still holds the device.
    pub fn attach(&self) -> anyhow::Result<TunInterface> {
        let mut rx = self
            .home
            .lock()
            .take()
            .ok_or_else(|| anyhow::anyhow!("TUN device '{}' is attached to an engine that has not ended", self.name))?;
        rx.drain();
        let stage = matches!(rx, Rx::Stack(_)).then(|| FlowStage::new(self.mtu));
        Ok(TunInterface {
            name: self.name.clone(),
            gauge: self.shared.clone().map(IntakeGauge::new),
            stage,
            rate_limit: None,
            announced: false,
            rx: RxLease { rx: Some(rx), home: Some(self.home.clone()) },
            tx: self.tx.clone(),
        })
    }
}

impl Drop for TunDevice {
    fn drop(&mut self) {
        for t in &self.tasks {
            t.abort();
        }
        if let Some(stop) = &self.stop {
            stop();
        }
        tracing::info!(name = %self.name, "cleaning up TUN device");
    }
}

/// Configuration for the TUN interface.
pub struct TunConfig {
    pub name: String,
    pub address: std::net::IpAddr,
    pub netmask: std::net::IpAddr,
    pub mtu: u16,
}

/// App-side handle for a memory-backed TUN (see [`TunInterface::memory`]).
///
/// Lets an in-process application feed "packets" into the multipath engine
/// (as if the OS emitted them) and receive packets the engine delivers (as
/// if injecting into the OS). Used by `raptorpath perf` to drive objects
/// over the real transport without a kernel TUN or an inner TCP stack —
/// the apples-to-apples comparison against native QUIC perf tools.
pub struct MemTun {
    /// Packets the app wants the engine to send (app → engine).
    pub feed: mpsc::Sender<Bytes>,
    /// Packets the engine delivered (engine → app).
    pub delivered: mpsc::Receiver<Bytes>,
}

/// The kernel channel's capacity (the Linux reader's `mpsc`, ADR-0011).
#[cfg(any(test, feature = "test-seams"))]
const STACK_CHAN: usize = 4096;

/// The OS side of [`TunInterface::memory_stack`]. Like the kernel ring it never blocks the sender: a packet
/// that finds the channel full is dropped and counted (`chan_full` in `[INTAKE]`).
#[cfg(any(test, feature = "test-seams"))]
#[derive(Clone)]
pub struct StackFeed {
    tx: mpsc::Sender<(u64, Bytes)>,
    shared: Arc<IntakeShared>,
}

#[cfg(any(test, feature = "test-seams"))]
impl StackFeed {
    /// Stamp with the engine clock and enqueue. Returns false when the packet was dropped.
    pub fn send(&self, pkt: Bytes) -> bool {
        use std::sync::atomic::Ordering::Relaxed;
        self.shared.sends.fetch_add(1, Relaxed);
        match self.tx.try_send((crate::net::now_us(), pkt)) {
            Ok(()) => true,
            Err(_) => {
                self.shared.full.fetch_add(1, Relaxed);
                false
            }
        }
    }

    /// Packets dropped so far because the channel was full.
    pub fn chan_full(&self) -> u64 {
        self.shared.full.load(std::sync::atomic::Ordering::Relaxed)
    }
}

impl TunInterface {
    /// Create a memory-backed TUN: no kernel device, no routing/DNS. The
    /// engine treats it exactly like an OS TUN (opaque `Bytes` packets in
    /// and out); the returned [`MemTun`] is the app-side of both channels.
    pub fn memory(_mtu: u16) -> (Self, MemTun) {
        // app → engine (the engine reads these via read_packet)
        let (feed_tx, feed_rx) = mpsc::channel(8192);
        // engine → app (the engine injects via self.tx)
        let (deliver_tx, deliver_rx) = mpsc::channel(8192);
        let tun = TunInterface {
            name: "mem".to_string(),
            gauge: None,
            stage: None,
            rate_limit: None,
            announced: false,
            rx: RxLease { rx: Some(Rx::Blocking(feed_rx)), home: None },
            tx: deliver_tx,
        };
        (
            tun,
            MemTun {
                feed: feed_tx,
                delivered: deliver_rx,
            },
        )
    }

    /// The sim's model of a kernel device (T5, `tests/intake_law_closed_loop.rs`): a `Stack` source, so the
    /// `[INTAKE]` gauge reads each packet's sojourn. The [`StackFeed`] is the OS side; the engine's deliveries
    /// go to the returned `MemTun.delivered` (its `feed` is unused). Returns what [`crate::net::run_with_tun`]
    /// takes.
    #[cfg(any(test, feature = "test-seams"))]
    pub fn memory_stack(mtu: u16) -> (Self, StackFeed, MemTun) {
        let (feed_tx, feed_rx) = mpsc::channel::<(u64, Bytes)>(STACK_CHAN);
        let (deliver_tx, deliver_rx) = mpsc::channel(8192);
        let shared = Arc::new(IntakeShared::default());
        let tun = TunInterface {
            name: "mem-stack".to_string(),
            gauge: Some(IntakeGauge::new(shared.clone())),
            stage: Some(FlowStage::new(mtu)),
            rate_limit: None,
            announced: false,
            rx: RxLease { rx: Some(Rx::Stack(feed_rx)), home: None },
            tx: deliver_tx,
        };
        let (dummy_tx, _) = mpsc::channel(1);
        (tun, StackFeed { tx: feed_tx, shared }, MemTun { feed: dummy_tx, delivered: deliver_rx })
    }

    /// Read a packet from the TUN device (packet sent by the OS). A `Stack` source goes through the flow stage:
    /// everything the reader has queued is handed to it first, then it dequeues (and, with the shaper seam,
    /// waits until the next admission). All state is in `self`, so a cancelled read loses nothing.
    /// Returns the packet with its fd-read stamp (µs, `crate::net::now_us` clock; a memory device has no
    /// fd, so it is stamped at the receive).
    pub async fn read_packet(&mut self) -> Option<(Bytes, u64)> {
        let (rx, stage, gauge) = (&mut self.rx, &mut self.stage, &mut self.gauge);
        match (&mut **rx, stage.as_mut()) {
            (Rx::Blocking(r), _) => r.recv().await.map(|p| (p, crate::net::now_us())),
            (Rx::Stack(r), None) => {
                let (t, p) = r.recv().await?;
                Self::sojourn(gauge, t, &p);
                Some((p, t))
            }
            (Rx::Stack(r), Some(st)) => loop {
                while let Ok((t, p)) = r.try_recv() {
                    Self::seat_enq(&p, t);
                    st.enqueue(p, t);
                }
                match st.dequeue(crate::net::now_us()) {
                    Deq::Pkt { pkt, t_read } => {
                        Self::sojourn(gauge, t_read, &pkt);
                        return Some((pkt, t_read));
                    }
                    Deq::Wait(until) => {
                        let wait = until.saturating_sub(crate::net::now_us());
                        tokio::time::sleep(std::time::Duration::from_micros(wait.max(1))).await;
                    }
                    Deq::Empty => {
                        let (t, p) = r.recv().await?;
                        Self::seat_enq(&p, t);
                        st.enqueue(p, t);
                    }
                }
            },
        }
    }

    /// The `[INTAKE]` gauge's dequeue point: the packet's time since the reader took it from the kernel.
    fn sojourn(gauge: &mut Option<IntakeGauge>, t_read: u64, pkt: &[u8]) {
        if let Some(g) = gauge.as_mut().filter(|g| g.armed()) {
            g.record(crate::net::now_us().saturating_sub(t_read));
        }
        if let Some(s) = crate::net::seat::get() {
            s.on_dequeue(pkt, t_read);
        }
    }

    /// The `[SEAT]` enqueue point: the engine drains the reader channel into the stage.
    fn seat_enq(pkt: &[u8], t_read: u64) {
        if let Some(s) = crate::net::seat::get() {
            s.on_enqueue(pkt, t_read);
        }
    }

    /// The engine's once-per-iteration `[INTAKE]` tick (called under `RWM_DIAG` only, which arms the
    /// gauge). Returns the line when a window closed; none on a memory device.
    pub(crate) fn intake_tick(&mut self, now_us: u64, inp: IntakeInputs) -> Option<String> {
        let depth = self.rx.len() + self.stage.as_ref().map_or(0, |s| s.len());
        self.gauge.as_mut()?.tick(now_us, depth, inp)
    }

    /// A stack source (the flow stage exists).
    pub(crate) fn has_stage(&self) -> bool {
        self.stage.is_some()
    }

    /// The entrance limiter's live inputs (the engine's iteration sets them; none on a memory device).
    pub(crate) fn set_entrance_inputs(&mut self, q: f64, kappa: f64, lhat_us: u64) {
        if let Some(st) = self.stage.as_mut() {
            st.set_inputs(FlowInputs { q, kappa, lhat_us });
        }
    }

    /// The configured entrance rate (kept on the interface; the engine turns it into a number each iteration).
    pub(crate) fn set_rate_limit(&mut self, r: Option<RateLimit>) {
        self.rate_limit = r;
    }

    /// The configured rate has no stage to act on (a Windows or memory source).
    pub(crate) fn rate_limit_ignored(&self) -> bool {
        self.rate_limit.is_some() && self.stage.is_none()
    }

    pub(crate) fn rate_limit(&self) -> Option<&RateLimit> {
        self.rate_limit.as_ref()
    }

    /// The admission rate A now (inner IP Mbit/s; none = the flow queues alone).
    pub(crate) fn set_entrance_rate(&mut self, mbit: Option<f64>) {
        if let (Some(st), Some(m)) = (self.stage.as_mut(), mbit) {
            st.set_rate_mbit(m);
        }
    }

    /// A source symbol was emitted (the round clock's admission record; none on a memory device).
    pub(crate) fn note_admit(&mut self) {
        // The clock is read only for a stack source: a read on a memory device could move the sim's clock.
        if let Some(st) = self.stage.as_mut() {
            st.note_admit(crate::net::now_us());
        }
    }

    /// The delivered counter D read at `now_us`.
    pub(crate) fn note_delivered(&mut self, d: u64, now_us: u64) {
        if let Some(st) = self.stage.as_mut() {
            st.note_delivered(d, now_us);
        }
    }

    /// The `[ENTR]` gauge (under `RWM_DIAG`): the startup line naming the source kind once, then one line a
    /// second on a stack source.
    pub(crate) fn entrance_tick(&mut self, now_us: u64) -> Option<String> {
        if !self.announced {
            self.announced = true;
            return Some(format!("[ENTR] entrance={}", if self.stage.is_some() { "stages" } else { "blocking" }));
        }
        let full = self.gauge.as_ref().map_or(0, |g| g.chan_full());
        let st = self.stage.as_mut()?;
        st.tick(now_us, full, "na")
    }

    /// A packet is queued and can be read now (a first send is waiting; the hand-off gate's predicate). A packet
    /// the pacer holds is not waiting on the gate: the gate would book a refusal the pacer caused. The clock is
    /// read only when the stage holds packets under a rate.
    pub fn has_queued(&self) -> bool {
        let queued = !self.rx.is_empty() || self.stage.as_ref().is_some_and(|s| !s.is_empty());
        queued && !self.stage.as_ref().is_some_and(|s| s.held(crate::net::now_us))
    }

    /// Non-blocking read (`RWM_EMIT_BATCH`): drain an already-queued packet
    /// without yielding, `None` when the queue is empty or the channel is
    /// closed (closure is then observed by
    /// the next blocking `read_packet`, which owns the shutdown path). A shaped stack source returns `None`
    /// while the next admission is not due.
    pub fn try_read_packet(&mut self) -> Option<(Bytes, u64)> {
        let (rx, stage, gauge) = (&mut self.rx, &mut self.stage, &mut self.gauge);
        match (&mut **rx, stage.as_mut()) {
            (Rx::Blocking(r), _) => r.try_recv().ok().map(|p| (p, crate::net::now_us())),
            (Rx::Stack(r), None) => {
                let (t, p) = r.try_recv().ok()?;
                Self::sojourn(gauge, t, &p);
                Some((p, t))
            }
            (Rx::Stack(r), Some(st)) => {
                while let Ok((t, p)) = r.try_recv() {
                    Self::seat_enq(&p, t);
                    st.enqueue(p, t);
                }
                match st.dequeue(crate::net::now_us()) {
                    Deq::Pkt { pkt, t_read } => {
                        Self::sojourn(gauge, t_read, &pkt);
                        Some((pkt, t_read))
                    }
                    _ => None,
                }
            }
        }
    }

    /// Write a packet to the TUN device (inject into the OS network stack).
    pub async fn write_packet(&self, data: Bytes) -> anyhow::Result<()> {
        self.tx
            .send(data)
            .await
            .map_err(|_| anyhow::anyhow!("TUN write channel closed"))
    }
}


#[cfg(test)]
mod tests {
    use super::{looks_like_ip, TunDevice, TunInterface};
    use bytes::Bytes;

    /// ADR-0088: one engine holds the device at a time, the receive half comes back however the engine ends,
    /// and a packet queued while no engine held it is not read by the next.
    #[tokio::test]
    async fn the_device_lends_its_receive_half_to_one_engine_at_a_time() {
        let (dev, mem) = TunDevice::memory(1500);
        let first = dev.attach().expect("the first engine attaches");
        assert!(dev.attach().is_err(), "a second engine cannot attach while the first holds the device");
        drop(first);
        mem.feed.send(Bytes::from_static(b"stale")).await.unwrap();
        let mut second = dev.attach().expect("the lease came back with the first engine");
        assert!(second.try_read_packet().is_none(), "the next session read a packet of the one before");
        mem.feed.send(Bytes::from_static(b"fresh")).await.unwrap();
        assert_eq!(second.read_packet().await.map(|(p, _)| p).as_deref(), Some(&b"fresh"[..]));
        // Delivery goes the other way through the same device.
        let mut mem = mem;
        second.write_packet(Bytes::from_static(b"out")).await.unwrap();
        assert_eq!(mem.delivered.recv().await.as_deref(), Some(&b"out"[..]));
    }

    /// The sim's kernel-device model (T5): packets are stamped and read through the `Stack` source, and a full
    /// channel drops the packet and counts it, as the kernel ring does.
    #[tokio::test]
    async fn memory_stack_stamps_and_drops_at_the_channel_bound() {
        let (mut tun, feed, _mem) = TunInterface::memory_stack(1500);
        let mut pkt = vec![0u8; 100];
        pkt[0] = 0x45;
        let pkt = Bytes::from(pkt);
        let n = super::STACK_CHAN + 3;
        let kept = (0..n).filter(|_| feed.send(pkt.clone())).count();
        assert_eq!(kept, super::STACK_CHAN);
        assert_eq!(feed.chan_full(), 3);
        assert!(tun.has_queued());
        assert_eq!(tun.read_packet().await.map(|(p, _)| p).as_deref(), Some(&pkt[..]));
    }

    /// The entrance target as the engine wires it (`diag::entrance_inputs` from b(δ)), absolute at N = 1 and
    /// N = 2: T = q(δ)·I + κ(δ)·R_t reads no path count (paper §6.9). R_t = 50 ms from one round.
    #[tokio::test]
    async fn the_entrance_target_is_the_same_at_one_and_two_paths() {
        use crate::control::fec_rate::ProtocolHint as H;
        for n in [1u32, 2] {
            for (h, want) in [(H::Realtime, 5_000u64), (H::Auto, 31_667), (H::Bulk, 85_000)] {
                let (mut tun, _feed, _mem) = TunInterface::memory_stack(1500);
                let st = tun.stage.as_mut().unwrap();
                st.note_admit(0);
                st.note_delivered(1, 50_000);
                let mut sched = crate::scheduler::Scheduler::new(std::sync::Arc::new(crate::scheduler::WallClock));
                for id in 0..n {
                    sched.add_path(id);
                }
                let hg = crate::net::hoff_gate::HandoffGate::new();
                let stats = crate::monitor::stats::SharedStats::new();
                let b = crate::net::delta_budget_b_of(crate::scheduler::hint_delta_price(h));
                crate::net::diag::entrance_inputs(&mut tun, &sched, &hg, b, &stats);
                assert_eq!(tun.stage.as_ref().unwrap().target_now_us(), Some(want), "{h:?} at N = {n}");
            }
        }
    }

    #[test]
    fn accepts_minimal_ipv4() {
        let mut pkt = vec![0u8; 20];
        pkt[0] = 0x45; // version 4, IHL 5
        assert!(looks_like_ip(&pkt));
    }

    #[test]
    fn accepts_minimal_ipv6() {
        let mut pkt = vec![0u8; 40];
        pkt[0] = 0x60; // version 6
        assert!(looks_like_ip(&pkt));
    }

    #[test]
    fn rejects_empty() {
        assert!(!looks_like_ip(&[]));
    }

    #[test]
    fn rejects_wrong_version_nibble() {
        // A mis-decoded FEC symbol whose first byte is not an IP version.
        let pkt = vec![0x00u8; 64];
        assert!(!looks_like_ip(&pkt));
        let pkt = vec![0xFFu8; 64];
        assert!(!looks_like_ip(&pkt));
    }

    #[test]
    fn rejects_ip_version_but_too_short() {
        // Correct version nibble but truncated below the header — exactly the
        // garbage the kernel rejects with EINVAL.
        let short_v4 = vec![0x45u8; 8];
        assert!(!looks_like_ip(&short_v4));
        let short_v6 = vec![0x60u8; 20];
        assert!(!looks_like_ip(&short_v6));
    }

    /// Review fix 3: a rate on a source without a flow stage is reported as ignored, not silently dropped.
    #[test]
    fn a_rate_on_a_source_without_a_stage_is_reported_ignored() {
        let (dev, _mem) = TunDevice::memory(1500);
        let mut blocking = dev.attach().unwrap();
        blocking.set_rate_limit(Some(super::RateLimit::Total(20.0)));
        assert!(blocking.rate_limit_ignored());
        blocking.set_rate_limit(None);
        assert!(!blocking.rate_limit_ignored());
        let (mut stack, _feed, _mem) = TunInterface::memory_stack(1500);
        stack.set_rate_limit(Some(super::RateLimit::Total(20.0)));
        assert!(!stack.rate_limit_ignored());
    }

    /// Review fix 4: while the pacer holds the next packet nothing can be sent, so the intake is not "waiting"
    /// for the hand-off gate (a closed gate must not book a refusal the pacer caused); it is again once due.
    #[tokio::test]
    async fn a_paced_stage_is_not_queued_while_the_pacer_holds_it() {
        let (mut tun, feed, _mem) = TunInterface::memory_stack(1500);
        tun.set_entrance_rate(Some(1.0)); // 1 500 B at 1 Mbit/s: 12 ms apart
        let mut pkt = vec![0u8; 1500];
        pkt[0] = 0x45;
        let pkt = Bytes::from(pkt);
        for _ in 0..3 {
            assert!(feed.send(pkt.clone()));
        }
        assert!(tun.has_queued());
        // The pacer's idle credit lets two leave at once (tau = one packet); the third is held.
        assert!(tun.try_read_packet().is_some());
        assert!(tun.try_read_packet().is_some());
        assert!(tun.try_read_packet().is_none(), "the pacer holds the third");
        assert!(!tun.has_queued(), "a paced-but-waiting stage is not a waiting first send");
        tokio::time::sleep(std::time::Duration::from_millis(40)).await;
        assert!(tun.has_queued());
        assert!(tun.try_read_packet().is_some());
    }
}
