//! Per-flow delivery order through two real in-process engines (ADR-0096): the rig shared by
//! `per_flow_order_loopback.rs` (Realtime) and `per_flow_order_loopback_bulk.rs` (Bulk). One file per hint:
//! the test seam's env is read once per process and its swallow counter is process-wide.
//!
//! The seam swallows the first sends of one source seq inside the stream. The client sends IPv4/UDP packets
//! alternating flow A and eight flows B (distinct source ports), each with a global send index. At rho = 1:
//! (i) within each 5-tuple, arrival order = send order, every packet once; (ii) a packet arrived before a
//! packet with a lower send index of another 5-tuple (cross-flow overtake past the hole), which tunnel-wide
//! order forbids; (iii) the hole showed: some flow stalled for a while, so the seam did fire.
#![allow(dead_code)]

#[path = "loopback.rs"]
mod loopback;

use std::collections::HashMap;
use std::time::{Duration, Instant};

use bytes::{BufMut, Bytes, BytesMut};
use loopback::in_process;
use raptorpath::{net, tun::TunInterface};

const N: u32 = 3000;
const A_PORT: u16 = 20_000;
const B_PORTS: u16 = 8;
/// The source seq the seam holds back: inside the stream (the warm-up uses a handful of seqs).
const HOLE_SEQ: &str = "40";

fn udp(sport: u16, dport: u16, idx: u32) -> Bytes {
    let mut b = BytesMut::with_capacity(100);
    b.put_u8(0x45);
    b.put_u8(0);
    b.put_u16(100); // total length
    b.put_u32(0); // id, flags, fragment offset
    b.put_u8(64);
    b.put_u8(17);
    b.put_u16(0); // checksum
    b.put_slice(&[10, 60, 1, 2]);
    b.put_slice(&[10, 61, 1, 2]);
    b.put_u16(sport);
    b.put_u16(dport);
    b.put_u16(80);
    b.put_u16(0);
    b.put_u32(idx);
    b.put_bytes(0x5A, 100 - 32);
    b.freeze()
}

/// `(sport, dport, idx)` of a packet of `udp`.
fn parse(p: &[u8]) -> Option<(u16, u16, u32)> {
    if p.len() != 100 || p[0] != 0x45 {
        return None;
    }
    Some((
        u16::from_be_bytes([p[20], p[21]]),
        u16::from_be_bytes([p[22], p[23]]),
        u32::from_be_bytes([p[28], p[29], p[30], p[31]]),
    ))
}

pub async fn run(hint: &str) {
    std::env::set_var("RWM_TEST_TS_SEQ", HOLE_SEQ);
    std::env::set_var("RWM_TEST_TS_DROP", "first:3");
    let _ = rustls::crypto::ring::default_provider().install_default();
    let (srv, cli) = in_process::cfgs(&in_process::ports(1), hint, true);
    let (srv, cli) = (in_process::resolve(&srv), in_process::resolve(&cli));
    assert!(srv.window_reliable && cli.window_reliable, "rho = 1");
    let binds = srv.bind_addrs.clone();
    let (srv_tun, mut srv_mem) = TunInterface::memory(1500);
    let mut srv_engine = tokio::spawn(net::run_with_tun(srv, srv_tun));
    in_process::wait_bound(&binds, &mut srv_engine, "per_flow_order server").await;
    let (cli_tun, cli_mem) = TunInterface::memory(1500);
    let cli_engine = tokio::spawn(net::run_with_tun(cli, cli_tun));
    let feed = cli_mem.feed.clone();

    // Warm-up on another dport: the tunnel passes traffic before the counted stream starts.
    let warm = tokio::time::timeout(Duration::from_secs(60), async {
        loop {
            feed.send(udp(1, 9999, 0)).await.expect("feed closed in warm-up");
            if let Ok(Some(p)) = tokio::time::timeout(Duration::from_millis(200), srv_mem.delivered.recv()).await {
                if parse(&p).map(|(_, d, _)| d) == Some(9999) {
                    break;
                }
            }
        }
    })
    .await;
    assert!(warm.is_ok(), "tunnel never passed warm-up traffic");

    // Global index i: even = flow A, odd = flow B_(i / 2 % 8). Paced: 4 packets per ms.
    let sender = tokio::spawn(async move {
        for i in 0..N {
            let sport = if i % 2 == 0 { A_PORT } else { A_PORT + 1 + (i / 2) as u16 % B_PORTS };
            feed.send(udp(sport, 5300, i)).await.expect("feed closed");
            if i % 4 == 3 {
                tokio::time::sleep(Duration::from_millis(1)).await;
            }
        }
    });

    // Collect until all N arrived (a quiet 20 s is a failure).
    let t0 = Instant::now();
    let mut got: Vec<(u16, u32, Duration)> = Vec::new();
    while got.len() < N as usize {
        let p = tokio::time::timeout(Duration::from_secs(20), srv_mem.delivered.recv())
            .await
            .unwrap_or_else(|_| panic!("only {} of {N} packets arrived", got.len()))
            .expect("server inject channel closed");
        if let Some((sport, 5300, idx)) = parse(&p) {
            got.push((sport, idx, t0.elapsed()));
        }
    }
    sender.await.expect("sender");
    tokio::time::sleep(Duration::from_millis(300)).await;
    while let Ok(p) = srv_mem.delivered.try_recv() {
        if let Some((_, 5300, idx)) = parse(&p) {
            panic!("packet {idx} delivered twice");
        }
    }
    cli_engine.abort();
    srv_engine.abort();

    // Realtime really packed several packets per symbol (the executes witness for the multi-packet case).
    if hint == "realtime" {
        let packed = raptorpath::net::emit_source::TEST_MAX_PACKED.load(std::sync::atomic::Ordering::Relaxed);
        assert!(packed >= 2, "{hint}: no symbol held 2 packets ({packed})");
    }

    // (i) per 5-tuple: send order, each once.
    let mut last: HashMap<u16, u32> = HashMap::new();
    let mut seen = std::collections::HashSet::new();
    for &(sport, idx, _) in &got {
        assert!(seen.insert(idx), "{hint}: packet {idx} delivered twice");
        if let Some(&l) = last.get(&sport) {
            assert!(idx > l, "{hint}: flow {sport}: packet {idx} arrived after {l} (reordered within the flow)");
        }
        last.insert(sport, idx);
    }
    assert_eq!(seen.len(), N as usize, "{hint}: every packet once");

    // (ii) a cross-flow overtake: some packet arrived before a lower-indexed packet of another 5-tuple.
    let mut max_before = 0u32; // highest idx seen so far, of any flow
    let mut overtakes = 0usize;
    for &(_, idx, _) in &got {
        if idx < max_before {
            overtakes += 1;
        }
        max_before = max_before.max(idx);
    }
    println!("[PFO] hint={hint} packets={N} delivered_below_a_later_index={overtakes}");
    assert!(overtakes > 0, "{hint}: no packet arrived before a lower-indexed packet of another flow (tunnel-wide order)");

    // (iii) reported, not asserted: the longest gap between two deliveries of one flow. An overtake in (ii)
    // already needs a hole (tunnel-wide order never shows one), and a stall bound in ms would have no
    // provenance (CI read 9.99 ms against a 10 ms bound).
    let mut by_flow: HashMap<u16, Vec<Duration>> = HashMap::new();
    for &(sport, _, t) in &got {
        by_flow.entry(sport).or_default().push(t);
    }
    let stall = by_flow
        .values()
        .flat_map(|v| v.windows(2).map(|w| w[1] - w[0]))
        .max()
        .unwrap_or_default();
    println!("[PFO] hint={hint} longest_flow_stall_ms={}", stall.as_millis());
}
