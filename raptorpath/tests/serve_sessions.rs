//! ADR-0088: the process's TUN device is created once and every engine of a restarted server attaches to it;
//! one stop-signal listener serves every restart. The kernel-TUN restart itself runs in a VM row (needs root
//! and a device); here the memory device stands in, through the same `serve_sessions`.

use raptorpath::net::{serve_sessions, SessionSuperseded};
use raptorpath::tun::TunDevice;
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::Arc;

/// Two supersedes then a normal end: the device is created once, attached three times (each attach needs the
/// previous engine's lease back), and what one session left queued is not read by the next.
#[tokio::test]
async fn the_device_is_created_once_across_sessions() {
    let created = Arc::new(AtomicU32::new(0));
    let attached = Arc::new(AtomicU32::new(0));
    let (c, a) = (created.clone(), attached.clone());
    let r = serve_sessions(
        move || {
            c.fetch_add(1, Ordering::SeqCst);
            async { Ok(TunDevice::memory(1500)) }
        },
        move |dev, _shutdown| {
            let (dev, a) = (dev.clone(), a.clone());
            async move {
                let n = a.fetch_add(1, Ordering::SeqCst);
                let mut tun = dev.0.attach()?;
                if n > 0 {
                    // The stale packet the first session left in the feed is gone.
                    assert!(tun.try_read_packet().is_none(), "session {n} read a packet of the one before");
                }
                if n == 0 {
                    dev.1.feed.send(bytes::Bytes::from_static(b"left behind")).await.unwrap();
                }
                if n < 2 {
                    Err(SessionSuperseded.into())
                } else {
                    Ok(())
                }
            }
        },
    )
    .await;
    assert!(r.is_ok(), "{r:?}");
    assert_eq!(created.load(Ordering::SeqCst), 1, "the device is created once per process");
    assert_eq!(attached.load(Ordering::SeqCst), 3, "three engines served on it");
}

/// A stop signal that arrives while the server restarts its engine (no engine is listening) is not lost: the
/// next engine reads it. Unix only (it raises SIGTERM at its own process, which the listener handles).
#[cfg(all(target_os = "linux", not(feature = "sim")))]
#[tokio::test]
async fn a_signal_during_a_restart_reaches_the_next_engine() {
    let runs = Arc::new(AtomicU32::new(0));
    let r = serve_sessions(
        || async { Ok(()) },
        move |_dev, shutdown| {
            let n = runs.fetch_add(1, Ordering::SeqCst);
            async move {
                if n == 0 {
                    // The signal lands between engines: this one has ended, the next has not started.
                    unsafe { libc::raise(libc::SIGTERM) };
                    tokio::time::sleep(std::time::Duration::from_millis(300)).await;
                    return Err(SessionSuperseded.into());
                }
                tokio::time::timeout(std::time::Duration::from_secs(5), shutdown.fired())
                    .await
                    .map_err(|_| anyhow::anyhow!("the signal sent during the restart never reached the next engine"))
            }
        },
    )
    .await;
    assert!(r.is_ok(), "{r:?}");
}
