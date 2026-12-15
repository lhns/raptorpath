//! Compact-wire-framing loopback (paper
//! §9.5): the reliable-window perf loopback with compact DATA framing —
//! every window-mode symbol datagram rides the tag+varint frame end-to-end.
//! The perf object protocol acks only when every chunk is present, so
//! completion is the codec-correctness check on live traffic (source +
//! repair + retransmits). Own test binary: the gate is process-global env,
//! resolved once.

#[path = "common/loopback.rs"]
mod loopback;

use std::time::Duration;

use loopback::in_process::{cfgs, ports, resolve, run};

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn wire_compact_reliable_window_loopback_completes() {
    let _ = rustls::crypto::ring::default_provider().install_default();

    let (s, c) = cfgs(&ports(1), "bulk", true);
    let (srv, cli) = (resolve(&s), resolve(&c));

    run(
        srv,
        cli,
        200_000,
        2,
        Duration::from_secs(60),
        "wire-compact loopback timed out",
    )
    .await;
}
