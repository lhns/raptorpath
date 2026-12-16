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
pub(crate) mod intake_law;

pub use session::{TunSession, TunSpec};

use bytes::Bytes;
use std::sync::Arc;
use tokio::sync::mpsc;
use intake_gauge::{IntakeGauge, IntakeInputs, IntakeShared};
use intake_law::{mark_or_drop, IntakeCodel, Verdict};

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
    /// The intake's sojourn law (paper §6.8, ADR-0092): `Stack` sources only, fresh per attach (a client's
    /// redial gets count 0, not dropping, target cold). Its inputs arrive through [`Self::set_intake_law`].
    law: Option<IntakeCodel>,
    /// The reader's shared counters (`Stack` only): the channel's byte count the law's byte rule reads.
    shared: Option<Arc<IntakeShared>>,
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
    /// Drop what is queued. A `Stack` receiver's byte count (`IntakeShared::qbytes`) follows.
    fn drain(&mut self, shared: Option<&IntakeShared>) {
        match self {
            Rx::Stack(r) => {
                while let Ok((_, p)) = r.try_recv() {
                    if let Some(s) = shared {
                        s.qbytes.fetch_sub(p.len(), std::sync::atomic::Ordering::Relaxed);
                    }
                }
            }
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
    /// The device's reader and writer tasks (the OS fd lives in them), stopped with the device.
    tasks: Vec<tokio::task::AbortHandle>,
    /// The reader's counters, for the `[INTAKE]` gauge (a `Stack` device only).
    shared: Option<Arc<IntakeShared>>,
}

impl TunDevice {
    pub(crate) fn new(
        name: String,
        rx: mpsc::Receiver<Bytes>,
        tx: mpsc::Sender<Bytes>,
        tasks: Vec<tokio::task::AbortHandle>,
    ) -> Self {
        TunDevice { name, home: Arc::new(parking_lot::Mutex::new(Some(Rx::Blocking(rx)))), tx, tasks, shared: None }
    }

    /// A kernel device: the reader stamps `(now_us(), packet)` and counts its sends in `shared`.
    #[cfg(any(target_os = "linux", target_os = "windows"))]
    pub(crate) fn new_stack(
        name: String,
        rx: mpsc::Receiver<(u64, Bytes)>,
        tx: mpsc::Sender<Bytes>,
        tasks: Vec<tokio::task::AbortHandle>,
        shared: Arc<IntakeShared>,
    ) -> Self {
        TunDevice { name, home: Arc::new(parking_lot::Mutex::new(Some(Rx::Stack(rx)))), tx, tasks, shared: Some(shared) }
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
        rx.drain(self.shared.as_deref());
        Ok(TunInterface {
            name: self.name.clone(),
            gauge: self.shared.clone().map(IntakeGauge::new),
            law: self.shared.as_ref().map(|_| IntakeCodel::default()),
            shared: self.shared.clone(),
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
        let len = pkt.len();
        self.shared.qbytes.fetch_add(len, Relaxed);
        match self.tx.try_send((crate::net::now_us(), pkt)) {
            Ok(()) => true,
            Err(_) => {
                self.shared.qbytes.fetch_sub(len, Relaxed);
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
            law: None,
            shared: None,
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
    pub fn memory_stack(_mtu: u16) -> (Self, StackFeed, MemTun) {
        let (feed_tx, feed_rx) = mpsc::channel::<(u64, Bytes)>(STACK_CHAN);
        let (deliver_tx, deliver_rx) = mpsc::channel(8192);
        let shared = Arc::new(IntakeShared::default());
        let tun = TunInterface {
            name: "mem-stack".to_string(),
            gauge: Some(IntakeGauge::new(shared.clone())),
            law: Some(IntakeCodel::default()),
            shared: Some(shared.clone()),
            rx: RxLease { rx: Some(Rx::Stack(feed_rx)), home: None },
            tx: deliver_tx,
        };
        let (dummy_tx, _) = mpsc::channel(1);
        (tun, StackFeed { tx: feed_tx, shared }, MemTun { feed: dummy_tx, delivered: deliver_rx })
    }

    /// Read a packet from the TUN device (packet sent by the OS).
    pub async fn read_packet(&mut self) -> Option<Bytes> {
        loop {
            match &mut *self.rx {
                Rx::Blocking(r) => return r.recv().await,
                Rx::Stack(r) => {
                    let (t, p) = r.recv().await?;
                    if let Some(p) = self.dequeue(t, p) {
                        return Some(p);
                    }
                    // Dropped by the law: take the next packet.
                }
            }
        }
    }

    /// The intake's dequeue point (`Stack` sources): the packet's sojourn since the reader took it from the
    /// kernel, the `[INTAKE]` gauge's reading, and the sojourn law's verdict. `Some` goes on (marked CE when
    /// the law signalled an ECT packet); `None` was dropped by the law.
    fn dequeue(&mut self, t_read: u64, p: Bytes) -> Option<Bytes> {
        use std::sync::atomic::Ordering::Relaxed;
        let now = crate::net::now_us();
        let sojourn = now.saturating_sub(t_read);
        if let Some(g) = self.gauge.as_mut().filter(|g| g.armed()) {
            g.record(sojourn);
        }
        let len = p.len();
        let after = self.shared.as_ref().map_or(0, |s| s.qbytes.fetch_sub(len, Relaxed).saturating_sub(len));
        let Some(law) = self.law.as_mut() else { return Some(p) };
        match law.decide(now, sojourn, len, after) {
            Verdict::Pass => Some(p),
            Verdict::Signal => {
                let out = mark_or_drop(p);
                law.note_signal(out.is_some());
                #[cfg(any(test, feature = "test-seams"))]
                {
                    let (count, tgt, ivl, ep) = law.seam();
                    crate::readout!(
                        "[TSEAM] ev=intake_sig t_us={now} count={count} tgt_us={tgt} ivl_us={ivl} ep={ep} mark={}",
                        out.is_some() as u8
                    );
                }
                out
            }
        }
    }

    /// Does this device carry the sojourn law (a `Stack` source)?
    pub(crate) fn has_intake_law(&self) -> bool {
        self.law.is_some()
    }

    /// The law's inputs (`target`, `interval`, µs; `None` target = cold), refreshed by the engine every 5 ms.
    /// A no-op on a memory device.
    pub(crate) fn set_intake_law(&mut self, target_us: Option<u64>, interval_us: u64) {
        if let Some(l) = self.law.as_mut() {
            l.set(target_us, interval_us);
        }
    }

    /// The engine's once-per-iteration `[INTAKE]` tick (called under `RWM_DIAG` only, which arms the
    /// gauge). Returns the line when a window closed; none on a memory device.
    pub(crate) fn intake_tick(&mut self, now_us: u64, inp: IntakeInputs) -> Option<String> {
        let depth = self.rx.len();
        self.gauge.as_mut()?.tick(now_us, depth, inp, self.law.as_ref())
    }

    /// A packet is queued (a first send is waiting; the hand-off gate's predicate).
    pub fn has_queued(&self) -> bool {
        !self.rx.is_empty()
    }

    /// Non-blocking read (`RWM_EMIT_BATCH`): drain an already-queued packet
    /// without yielding, `None` when the queue is empty or the channel is
    /// closed (closure is then observed by
    /// the next blocking `read_packet`, which owns the shutdown path).
    pub fn try_read_packet(&mut self) -> Option<Bytes> {
        loop {
            match &mut *self.rx {
                Rx::Blocking(r) => return r.try_recv().ok(),
                Rx::Stack(r) => {
                    let (t, p) = r.try_recv().ok()?;
                    if let Some(p) = self.dequeue(t, p) {
                        return Some(p);
                    }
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
    use super::{looks_like_ip, Arc, TunDevice, TunInterface};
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
        assert_eq!(second.read_packet().await.as_deref(), Some(&b"fresh"[..]));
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
        assert_eq!(tun.read_packet().await.as_deref(), Some(&pkt[..]));
    }

    /// T9: the law is fresh per attach. A session that ended in the dropping state leaves nothing to the next:
    /// its law starts cold (no target), count 0, not dropping.
    #[cfg(target_os = "linux")]
    #[tokio::test(start_paused = true)]
    async fn the_law_is_fresh_per_attach() {
        use std::sync::atomic::Ordering::Relaxed;
        let (os_tx, rx) = tokio::sync::mpsc::channel::<(u64, Bytes)>(4096);
        let (tx, _inject_rx) = tokio::sync::mpsc::channel::<Bytes>(8);
        let shared = Arc::new(super::IntakeShared::default());
        let dev = TunDevice::new_stack("t".into(), rx, tx, Vec::new(), shared.clone());
        let mut a = dev.attach().unwrap();
        a.set_intake_law(Some(5_000), 100_000);
        let mut pkt = vec![0u8; 1_000];
        pkt[0] = 0x45;
        let pkt = Bytes::from(pkt);
        // 1 500 packets stamped at 0, read one per virtual ms: a standing 1 s queue behind the head.
        for _ in 0..1_500 {
            shared.qbytes.fetch_add(pkt.len(), Relaxed);
            os_tx.send((0, pkt.clone())).await.unwrap();
        }
        tokio::time::sleep(std::time::Duration::from_millis(20)).await;
        for _ in 0..1_000 {
            tokio::time::sleep(std::time::Duration::from_millis(1)).await;
            a.try_read_packet();
        }
        let l = a.law.as_ref().unwrap();
        assert!(l.dropping() && l.seam().0 >= 3, "the first session did not reach the dropping state (count {})", l.seam().0);
        assert!(l.counters().drop >= 3);
        drop(a);
        let b = dev.attach().unwrap();
        let l = b.law.as_ref().unwrap();
        assert!(l.target_us().is_none(), "the next session starts cold");
        assert!(!l.dropping() && l.seam().0 == 0 && l.counters().sig == 0, "the next session inherited the dropping state");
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
}
