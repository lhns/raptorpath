//! Linux TUN implementation using the `tun` crate.

use super::intake_gauge::IntakeShared;
use super::{TunConfig, TunDevice};
use std::sync::atomic::Ordering::Relaxed;
use std::sync::Arc;
use bytes::Bytes;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::sync::mpsc;
use tracing::info;

pub async fn create_tun(config: TunConfig) -> anyhow::Result<TunDevice> {
    let mut tun_config = tun::Configuration::default();
    tun_config
        .name(&config.name)
        .address(config.address)
        .netmask(config.netmask)
        .mtu(config.mtu as u16)
        .up();

    let dev = tun::create_as_async(&tun_config)?;
    let (mut reader, mut writer) = tokio::io::split(dev);

    info!(name = %config.name, "TUN interface created");
    // `[SEAT]` (net/seat.rs): armed here only, on a kernel device, under `RWM_DIAG` with `RWM_SEAT` set.
    crate::net::seat::arm_from_env()?;
    // `[RBURST]` (net/rburst.rs): armed here only, under `RWM_DIAG` with `RWM_RBURST`.
    crate::net::rburst::arm_from_env()?;

    // ADR-0011: larger channel capacities to reduce stalls under load
    // The reader stamps each packet with `now_us()` as it takes it from the kernel (the `[INTAKE]` gauge).
    let (os_tx, rx) = mpsc::channel::<(u64, Bytes)>(4096);
    let shared = Arc::new(IntakeShared {
        ring: Some(format!("/sys/class/net/{}/statistics/tx_dropped", config.name)),
        ..Default::default()
    });
    let rd_shared = shared.clone();
    let (tx, mut inject_rx) = mpsc::channel::<Bytes>(4096);

    // Read loop: OS → raptorpath
    let reader_task = tokio::spawn(async move {
        let mut buf = vec![0u8; config.mtu as usize + 64];
        let mut rb = crate::net::rburst::get().map(|_| crate::net::rburst::MsSeries::timed("rd"));
        loop {
            let rb_t0 = rb.is_some().then(std::time::Instant::now);
            match reader.read(&mut buf).await {
                Ok(n) if n > 0 => {
                    let t_read = crate::net::now_us();
                    if let (Some(s), Some(t0)) = (rb.as_mut(), rb_t0) {
                        s.add_timed(crate::net::rburst::wall_us(), 1, t0.elapsed().as_micros() as u64);
                    }
                    let packet = Bytes::copy_from_slice(&buf[..n]);
                    rd_shared.sends.fetch_add(1, Relaxed);
                    let sent = match os_tx.try_send((t_read, packet)) {
                        Ok(()) => Ok(()),
                        Err(mpsc::error::TrySendError::Full(item)) => {
                            rd_shared.full.fetch_add(1, Relaxed);
                            os_tx.send(item).await.map_err(|_| ())
                        }
                        Err(mpsc::error::TrySendError::Closed(_)) => Err(()),
                    };
                    if sent.is_err() {
                        break;
                    }
                }
                Ok(_) => break,
                Err(e) => {
                    tracing::error!(?e, "TUN read error");
                    break;
                }
            }
        }
    });

    // Write loop: raptorpath → OS
    let writer_task = tokio::spawn(async move {
        // A single bad inner packet must never tear down the tunnel. When the
        // window/packing FEC path occasionally delivers a mis-framed packet,
        // the kernel rejects the write with EINVAL; breaking out of the loop
        // would drop inject_rx, close the receiver's inject channel and shut
        // the whole tunnel down (the peer's path liveness then times out).
        // Drop malformed packets and continue; only give up after a run of
        // consecutive write failures, which signals the device itself is gone.
        const MAX_CONSECUTIVE_WRITE_ERRORS: u32 = 64;
        let mut consecutive_errors: u32 = 0;
        let mut rb = crate::net::rburst::get().map(|_| crate::net::rburst::MsSeries::timed("wr"));
        while let Some(packet) = inject_rx.recv().await {
            if !super::looks_like_ip(&packet) {
                tracing::debug!(len = packet.len(), "dropping non-IP TUN packet");
                continue;
            }
            let seat = crate::net::seat::get().and_then(|s| Some((s, s.write_stamp(&packet)?)));
            let rb_t0 = rb.is_some().then(std::time::Instant::now);
            match writer.write_all(&packet).await {
                Ok(()) => {
                    consecutive_errors = 0;
                    if let (Some(s), Some(t0)) = (rb.as_mut(), rb_t0) {
                        s.add_timed(crate::net::rburst::wall_us(), 1, t0.elapsed().as_micros() as u64);
                    }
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
    });

    Ok(TunDevice::new_stack(config.name, rx, tx, vec![reader_task.abort_handle(), writer_task.abort_handle()], shared, config.mtu))
}
