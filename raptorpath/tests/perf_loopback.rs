//! In-process loopback test for the rp-native perf mode: a perf server
//! and perf client, each running the real engine over a memory TUN,
//! exchange a small object over 127.0.0.1 (real QUIC, no kernel TUN,
//! no routes/DNS). Guards the run_with_tun seam and the perf object
//! protocol end to end.

#[path = "common/loopback.rs"]
mod loopback;

use std::time::Duration;

use loopback::in_process::{cfgs, ports, resolve, run};

/// The shipped default end to end: no flags at the Auto named point routes
/// to the window pipeline (ADR-0069) with retain-until-acked retention, and
/// the object round-trips. The client bails if the warm-up object is never
/// acked and only returns Ok after every run completed or timed out;
/// bounding the whole thing well under the 300 s run timeout means Ok == the
/// object round-tripped (chunks delivered, reassembled, acked).
#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn perf_loopback_default_config() {
    let (mut s, mut c) = cfgs(&ports(1), "auto", false);
    s.window_reliable = None;
    c.window_reliable = None;
    let (srv, cli) = (resolve(&s), resolve(&c));
    assert!(srv.window_reliable && cli.window_reliable, "Auto's ρ preset is retain-until-acked");
    assert_eq!(srv.fec_backend, raptorpath::fec::FecBackend::Rlc);
    run(srv, cli, 200_000, 2, Duration::from_secs(60), "default-config perf loopback").await;
}

/// The same loopback exchange over the reliable sliding-window pipeline
/// (`window_reliable`, bulk hint → windowed RLC). Guards the retention path
/// end to end: the sent-data store fills and drains on real peer WindowAcks
/// (removal by ack only), the receiver's reliable reorder buffer delivers in
/// order, and the transfer completes, i.e. the retention plumbing never
/// wedges a clean link.
#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn perf_loopback_reliable_window() {
    loopback::in_process_loopback("bulk", true, 200_000, 2, "reliable-window perf loopback").await;
}

/// Out-of-order object delivery (`window_out_of_order`, the H → ∞ corner of
/// paper §4.11) over the reliable-window loopback. The receiver hands each
/// decoded symbol to the consumer the instant it decodes (bypassing the
/// in-order frontier) and the sender's retention backpressure is relaxed;
/// the perf server reassembles by offset and acks on total-decoded. It must
/// complete without wedging (the object protocol only acks when
/// st.got.len() == total, so completion is the all-bytes-present check).
#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn perf_loopback_out_of_order_object() {
    let (mut s, mut c) = cfgs(&ports(1), "bulk", true);
    s.window_out_of_order = Some(true);
    c.window_out_of_order = Some(true);
    let (srv, cli) = (resolve(&s), resolve(&c));
    assert!(srv.window_reliable && srv.window_out_of_order);

    // A larger object (spans many windows, so out-of-order delivery is
    // actually exercised across window boundaries) still completes.
    run(srv, cli, 1_000_000, 2, Duration::from_secs(60), "out-of-order perf loopback").await;
}
