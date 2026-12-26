//! Linux TUN implementation using the `tun` crate.
//!
//! The kernel device is drained and fed by two dedicated OS threads doing blocking I/O, not by tasks on the
//! async runtime. The kernel keeps only `txqueuelen` (500) packets for a TUN; a reader task that waits for a
//! runtime worker stalls for tens of ms under load, the queue overflows and the inner sender loses packets
//! (roadmap `perf-defect-tun-ring-drops`). A thread takes each packet the moment the kernel has it.

use super::intake_gauge::IntakeShared;
use super::{TunConfig, TunDevice};
use std::io::{Read, Write};
use std::os::fd::{AsRawFd, FromRawFd, OwnedFd};
use std::sync::atomic::{AtomicBool, Ordering::{Acquire, Relaxed, Release}};
use std::sync::Arc;
use bytes::Bytes;
use tokio::sync::mpsc;
use tracing::info;

/// Wakes both TUN threads when the device is dropped. The reader waits in `poll` on the TUN fd and on `evfd`;
/// the writer waits on its channel, so it gets an empty packet as the wake-up and then sees `stopped`.
struct DrainStop {
    stopped: AtomicBool,
    evfd: OwnedFd,
    wake_writer: mpsc::Sender<Bytes>,
}

impl DrainStop {
    fn stop(&self) {
        self.stopped.store(true, Release);
        let one = 1u64.to_ne_bytes();
        // SAFETY: `evfd` is an open eventfd; `one` is 8 readable bytes.
        unsafe { libc::write(self.evfd.as_raw_fd(), one.as_ptr().cast(), one.len()) };
        // A full channel means the writer is busy and checks `stopped` on its next packet.
        let _ = self.wake_writer.try_send(Bytes::new());
    }
}

/// Blocks until the TUN fd is readable (`true`) or the device is stopped (`false`).
fn wait_readable(tun_fd: i32, stop_fd: i32) -> std::io::Result<bool> {
    let mut fds = [
        libc::pollfd { fd: tun_fd, events: libc::POLLIN, revents: 0 },
        libc::pollfd { fd: stop_fd, events: libc::POLLIN, revents: 0 },
    ];
    loop {
        // SAFETY: `fds` is a valid array of two pollfd; timeout -1 waits for an event.
        let r = unsafe { libc::poll(fds.as_mut_ptr(), 2, -1) };
        if r >= 0 {
            return Ok(fds[1].revents == 0);
        }
        let e = std::io::Error::last_os_error();
        if e.kind() != std::io::ErrorKind::Interrupted {
            return Err(e);
        }
    }
}

pub async fn create_tun(config: TunConfig) -> anyhow::Result<TunDevice> {
    let mut tun_config = tun::Configuration::default();
    tun_config
        .name(&config.name)
        .address(config.address)
        .netmask(config.netmask)
        .mtu(config.mtu as u16)
        .up();

    // A blocking fd: the threads below own all waiting.
    let dev = tun::create(&tun_config)?;
    let tun_fd = dev.as_raw_fd();
    let (mut reader, mut writer) = dev.split();

    info!(name = %config.name, "TUN interface created");
    // `[SEAT]` (net/seat.rs): armed here only, on a kernel device, under `RWM_DIAG` with `RWM_SEAT` set.
    crate::net::seat::arm_from_env()?;

    // ADR-0011: larger channel capacities to reduce stalls under load
    // The reader stamps each packet with `now_us()` as it takes it from the kernel (the `[INTAKE]` gauge).
    let (os_tx, rx) = mpsc::channel::<(u64, Bytes)>(4096);
    let shared = Arc::new(IntakeShared {
        ring: Some(format!("/sys/class/net/{}/statistics/tx_dropped", config.name)),
        ..Default::default()
    });
    let rd_shared = shared.clone();
    let (tx, mut inject_rx) = mpsc::channel::<Bytes>(4096);

    // SAFETY: eventfd returns a new fd that nothing else owns, or -1.
    let evfd = unsafe {
        let fd = libc::eventfd(0, libc::EFD_CLOEXEC);
        if fd < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        OwnedFd::from_raw_fd(fd)
    };
    let stop = Arc::new(DrainStop { stopped: AtomicBool::new(false), evfd, wake_writer: tx.clone() });

    // Read loop: OS -> raptorpath. Never yields to the runtime between packets.
    let rd_stop = stop.clone();
    let mtu = config.mtu as usize;
    std::thread::Builder::new().name("tun-read".into()).spawn(move || {
        let stop_fd = rd_stop.evfd.as_raw_fd();
        let mut buf = vec![0u8; mtu + 64];
        loop {
            match wait_readable(tun_fd, stop_fd) {
                Ok(true) => {}
                Ok(false) => break,
                Err(e) => {
                    tracing::error!(?e, "TUN poll error");
                    break;
                }
            }
            match reader.read(&mut buf) {
                Ok(n) if n > 0 => {
                    let t_read = crate::net::now_us();
                    let packet = Bytes::copy_from_slice(&buf[..n]);
                    rd_shared.sends.fetch_add(1, Relaxed);
                    let sent = match os_tx.try_send((t_read, packet)) {
                        Ok(()) => Ok(()),
                        Err(mpsc::error::TrySendError::Full(item)) => {
                            rd_shared.full.fetch_add(1, Relaxed);
                            os_tx.blocking_send(item).map_err(|_| ())
                        }
                        Err(mpsc::error::TrySendError::Closed(_)) => Err(()),
                    };
                    if sent.is_err() {
                        break;
                    }
                }
                Ok(_) => break,
                Err(e) if e.kind() == std::io::ErrorKind::Interrupted => {}
                Err(e) => {
                    tracing::error!(?e, "TUN read error");
                    break;
                }
            }
        }
    })?;

    // Write loop: raptorpath -> OS
    let wr_stop = stop.clone();
    std::thread::Builder::new().name("tun-write".into()).spawn(move || {
        // A single bad inner packet must never tear down the tunnel. When the
        // window/packing FEC path occasionally delivers a mis-framed packet,
        // the kernel rejects the write with EINVAL; breaking out of the loop
        // would drop inject_rx, close the receiver's inject channel and shut
        // the whole tunnel down (the peer's path liveness then times out).
        // Drop malformed packets and continue; only give up after a run of
        // consecutive write failures, which signals the device itself is gone.
        const MAX_CONSECUTIVE_WRITE_ERRORS: u32 = 64;
        let mut consecutive_errors: u32 = 0;
        while let Some(packet) = inject_rx.blocking_recv() {
            if wr_stop.stopped.load(Acquire) {
                break;
            }
            if !super::looks_like_ip(&packet) {
                tracing::debug!(len = packet.len(), "dropping non-IP TUN packet");
                continue;
            }
            let seat = crate::net::seat::get().and_then(|s| Some((s, s.write_stamp(&packet)?)));
            match writer.write_all(&packet) {
                Ok(()) => {
                    consecutive_errors = 0;
                    if let Some((s, t_q)) = seat {
                        s.on_write(&packet, t_q);
                    }
                }
                Err(e) => {
                    consecutive_errors += 1;
                    tracing::warn!(?e, len = packet.len(), consecutive_errors,
                        "TUN write error — dropping packet");
                    if consecutive_errors >= MAX_CONSECUTIVE_WRITE_ERRORS {
                        tracing::error!("too many consecutive TUN write errors — device gone");
                        break;
                    }
                }
            }
        }
    })?;

    Ok(TunDevice::new_stack(config.name, rx, tx, Vec::new(), Box::new(move || stop.stop()), shared, config.mtu))
}

/// Needs CAP_NET_ADMIN and /dev/net/tun (CI job `tun` runs these under sudo with `RP_REQUIRE_TUN=1`; without
/// the privilege they skip, and with the variable set a missing privilege fails instead).
#[cfg(test)]
mod tests {
    use super::*;
    use crate::tun::Rx;
    use std::net::{IpAddr, Ipv4Addr, UdpSocket};
    use std::sync::atomic::AtomicUsize;
    use std::time::{Duration, Instant};

    const PORT: u16 = 40123;
    /// The harness's own limit, so a starved reader or writer fails the test instead of hanging it.
    /// Not a bound on the engine: the assertions are on counts.
    const DEADLINE: Duration = Duration::from_secs(10);
    const WORKERS: usize = 2;

    async fn device(name: &str, net: u8) -> Option<TunDevice> {
        let config = TunConfig {
            name: name.into(),
            address: IpAddr::V4(Ipv4Addr::new(10, 250, net, 1)),
            netmask: IpAddr::V4(Ipv4Addr::new(255, 255, 255, 0)),
            mtu: 1400,
        };
        match create_tun(config).await {
            Ok(d) => Some(d),
            Err(e) if std::env::var_os("RP_REQUIRE_TUN").is_none() => {
                eprintln!("skipped: cannot create a kernel TUN here ({e})");
                None
            }
            Err(e) => panic!("RP_REQUIRE_TUN is set but the TUN cannot be created: {e}"),
        }
    }

    fn sysfs(dev: &str, file: &str) -> Option<u64> {
        std::fs::read_to_string(format!("/sys/class/net/{dev}/{file}")).ok()?.trim().parse().ok()
    }

    /// Occupies every runtime worker with a task that blocks its thread until `release` is set.
    async fn block_every_worker(release: &Arc<AtomicBool>) {
        let started = Arc::new(AtomicUsize::new(0));
        for _ in 0..WORKERS {
            let (release, started) = (release.clone(), started.clone());
            tokio::spawn(async move {
                started.fetch_add(1, Relaxed);
                while !release.load(Acquire) {
                    std::thread::sleep(Duration::from_millis(1));
                }
            });
        }
        // This thread is the test's own (block_on), not a worker.
        while started.load(Relaxed) < WORKERS {
            std::thread::sleep(Duration::from_millis(1));
        }
    }

    fn wait_until(f: impl Fn() -> bool) -> bool {
        let t0 = Instant::now();
        while !f() {
            if t0.elapsed() > DEADLINE {
                return false;
            }
            std::thread::sleep(Duration::from_millis(1));
        }
        true
    }

    fn udp_to(packet: &[u8], port: u16) -> bool {
        packet.len() >= 28 && packet[0] == 0x45 && packet[9] == 17 && u16::from_be_bytes([packet[22], packet[23]]) == port
    }

    fn udp_packet(src: Ipv4Addr, dst: Ipv4Addr, port: u16) -> Bytes {
        let mut p = vec![0u8; 20 + 8 + 64];
        p[0] = 0x45;
        let len = (p.len() as u16).to_be_bytes();
        p[2..4].copy_from_slice(&len);
        p[8] = 64;
        p[9] = 17;
        p[12..16].copy_from_slice(&src.octets());
        p[16..20].copy_from_slice(&dst.octets());
        let sum = p[..20].chunks(2).map(|c| u32::from(u16::from_be_bytes([c[0], c[1]]))).sum::<u32>();
        let sum = (sum & 0xffff) + (sum >> 16);
        let sum = !(((sum & 0xffff) + (sum >> 16)) as u16);
        p[10..12].copy_from_slice(&sum.to_be_bytes());
        p[22..24].copy_from_slice(&port.to_be_bytes());
        p[24..26].copy_from_slice(&72u16.to_be_bytes());
        Bytes::from(p)
    }

    /// The kernel keeps `txqueuelen` packets for the device. With every runtime worker blocked, the reader
    /// must still take each burst out of the kernel before the next one arrives: nothing is dropped and all
    /// packets reach the channel. Bursts are half the queue, so no drop can come from the sender outrunning
    /// a reader that is keeping up; the total is four queues, so a reader that is not running overflows it.
    #[tokio::test(flavor = "multi_thread", worker_threads = 2)]
    async fn reader_drains_the_kernel_queue_while_every_worker_is_blocked() {
        let Some(dev) = device("rpdrain0", 0).await else { return };
        let qlen = sysfs("rpdrain0", "tx_queue_len").expect("txqueuelen") as usize;
        let (burst, total) = (qlen / 2, 4 * qlen);
        let Some(Rx::Stack(mut rx)) = dev.home.lock().take() else { panic!("a kernel device has a Stack rx") };
        let got = Arc::new(AtomicUsize::new(0));
        let consumer = {
            let got = got.clone();
            std::thread::spawn(move || {
                while let Some((_, p)) = rx.blocking_recv() {
                    if udp_to(&p, PORT) {
                        got.fetch_add(1, Relaxed);
                    }
                }
            })
        };
        let dropped0 = sysfs("rpdrain0", "statistics/tx_dropped").unwrap();

        let release = Arc::new(AtomicBool::new(false));
        block_every_worker(&release).await;
        let sender = {
            let got = got.clone();
            std::thread::spawn(move || {
                let sock = UdpSocket::bind((Ipv4Addr::new(10, 250, 0, 1), 0)).unwrap();
                let mut sent = 0;
                while sent < total {
                    for _ in 0..burst {
                        sock.send_to(&[0u8; 64], (Ipv4Addr::new(10, 250, 0, 2), PORT)).unwrap();
                    }
                    sent += burst;
                    if !wait_until(|| got.load(Relaxed) >= sent) {
                        break;
                    }
                }
            })
        };
        sender.join().unwrap();
        release.store(true, Release);

        let dropped = sysfs("rpdrain0", "statistics/tx_dropped").unwrap() - dropped0;
        assert_eq!(dropped, 0, "the kernel queue overflowed: the reader did not drain it");
        assert_eq!(got.load(Relaxed), total, "packets did not reach the channel");

        // Shutdown: dropping the device ends both threads, which closes the fd and removes the interface.
        drop(dev);
        consumer.join().unwrap();
        assert!(wait_until(|| sysfs("rpdrain0", "tx_queue_len").is_none()), "the TUN threads did not exit");
    }

    /// Packets handed to the device are written to the kernel while every runtime worker is blocked.
    #[tokio::test(flavor = "multi_thread", worker_threads = 2)]
    async fn writer_feeds_the_kernel_while_every_worker_is_blocked() {
        let Some(dev) = device("rpdrain1", 1).await else { return };
        // Fewer packets than fit the default socket receive buffer, so the socket cannot be the loss.
        let count = 100;
        let sock = UdpSocket::bind((Ipv4Addr::new(10, 250, 1, 1), PORT)).unwrap();
        sock.set_read_timeout(Some(DEADLINE)).unwrap();
        let got = Arc::new(AtomicUsize::new(0));
        let receiver = {
            let got = got.clone();
            std::thread::spawn(move || {
                let mut buf = [0u8; 2048];
                while got.load(Relaxed) < count && sock.recv(&mut buf).is_ok() {
                    got.fetch_add(1, Relaxed);
                }
            })
        };

        let release = Arc::new(AtomicBool::new(false));
        block_every_worker(&release).await;
        for _ in 0..count {
            dev.tx.send(udp_packet(Ipv4Addr::new(10, 250, 1, 2), Ipv4Addr::new(10, 250, 1, 1), PORT)).await.unwrap();
        }
        receiver.join().unwrap();
        release.store(true, Release);
        assert_eq!(got.load(Relaxed), count, "the writer did not feed the kernel");

        drop(dev);
        assert!(wait_until(|| sysfs("rpdrain1", "tx_queue_len").is_none()), "the TUN threads did not exit");
    }
}
