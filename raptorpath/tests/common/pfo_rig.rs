//! Per-flow delivery order through two real in-process engines (ADR-0096) and the order hold H (ADR-0097): the rig
//! shared by the `per_flow_order_loopback*.rs` files (Realtime and Bulk at the named point H = inf, and either at H = 0 by `order_hold_s`; N = 1 and N = 2). One file per
//! case: the test seam's env is read once per process and its swallow counter is process-wide.
//!
//! The seam swallows the first sends of one source seq inside the stream. The client sends IPv4/UDP packets
//! alternating flow A and eight flows B (distinct source ports), each with a global send index. At rho = 1, every
//! packet arrives exactly once and some packet arrives before a lower-indexed packet of another 5-tuple (cross-flow
//! overtake past the hole, which tunnel-wide order forbids). Within each 5-tuple, [`assert_strict`] (H = inf) checks
//! send order, and [`assert_hold_zero`] (H = 0) that a flow's later packets passed its own gap and the gap packet
//! arrived after them.
#![allow(dead_code)]

#[path = "loopback.rs"]
mod loopback;

use std::collections::HashMap;
use std::time::{Duration, Instant};

use bytes::{BufMut, Bytes, BytesMut};
use loopback::in_process;
use raptorpath::{control::fec_rate::ProtocolHint, net, tun::TunInterface};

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

/// What the server delivered: `(sport, idx, at)` in delivery order, and its resolved order hold.
pub struct Got {
    pub hint: String,
    pub paths: usize,
    pub hold_s: f64,
    pub got: Vec<(u16, u32, Duration)>,
}

/// `hold_s`: `None` takes the hint's named point; `Some(h)` sets `order_hold_s` at both ends (the engine reads the
/// number, not the hint).
pub async fn run(hint: &str, paths: usize, hold_s: Option<f64>) -> Got {
    std::env::set_var("RWM_TEST_TS_SEQ", HOLE_SEQ);
    std::env::set_var("RWM_TEST_TS_DROP", "first:3");
    let _ = rustls::crypto::ring::default_provider().install_default();
    let (mut srv, mut cli) = in_process::cfgs(&in_process::ports(paths), hint, true);
    srv.order_hold_s = hold_s;
    cli.order_hold_s = hold_s;
    let (srv, cli) = (in_process::resolve(&srv), in_process::resolve(&cli));
    assert!(srv.window_reliable && cli.window_reliable, "rho = 1");
    // The receiver's H: the override, else the hint's named point.
    let named = hint.parse::<ProtocolHint>().unwrap().named_point().order_hold_s;
    assert_eq!(srv.order_hold_s, hold_s.unwrap_or(named), "{hint}: H resolved");
    let hold_s = srv.order_hold_s;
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

    Got { hint: hint.to_string(), paths, hold_s, got }
}

/// Every packet exactly once; the cross-flow overtakes and the longest per-flow stall are reported (returned).
fn assert_common(g: &Got) -> usize {
    let (hint, paths) = (&g.hint, g.paths);
    let mut seen = std::collections::HashSet::new();
    for &(_, idx, _) in &g.got {
        assert!(seen.insert(idx), "{hint} N={paths}: packet {idx} delivered twice");
    }
    assert_eq!(seen.len(), N as usize, "{hint} N={paths}: every packet once");

    // A cross-flow overtake: some packet arrived after a higher-indexed packet of ANOTHER 5-tuple.
    let mut max: HashMap<u16, u32> = HashMap::new(); // per sport, the highest idx delivered so far
    let mut overtakes = 0usize;
    for &(sport, idx, _) in &g.got {
        if max.iter().any(|(&f, &m)| f != sport && m > idx) {
            overtakes += 1;
        }
        let e = max.entry(sport).or_insert(idx);
        *e = (*e).max(idx);
    }
    println!("[PFO] hint={hint} N={paths} packets={N} delivered_below_a_later_index={overtakes}");

    // Reported, not asserted: the longest gap between two deliveries of one flow (a stall bound in ms would have
    // no provenance; CI read 9.99 ms against a 10 ms bound).
    let mut by_flow: HashMap<u16, Vec<Duration>> = HashMap::new();
    for &(sport, _, t) in &g.got {
        by_flow.entry(sport).or_default().push(t);
    }
    let stall = by_flow.values().flat_map(|v| v.windows(2).map(|w| w[1] - w[0])).max().unwrap_or_default();
    println!("[PFO] hint={hint} N={paths} longest_flow_stall_ms={}", stall.as_millis());
    overtakes
}

/// ADR-0096's witness: some packet passed another flow's hole (tunnel-wide order forbids it). Asserted at N = 1,
/// where only the seam's hole can reorder; at N = 2 a repair can fill the hole before any other flow's packet
/// arrives (CI read 0 once), so the two-path strict cases report it only.
pub fn assert_cross_flow_overtake(g: &Got) {
    let overtakes = assert_common(g);
    assert!(overtakes > 0, "{} N={}: no packet arrived before a lower-indexed packet of another flow", g.hint, g.paths);
}

/// Per 5-tuple, RFC 4737 §3.3: the packets that arrived after a later packet of their own flow.
fn within_flow_late(g: &Got) -> Vec<(u16, u32)> {
    let mut max: HashMap<u16, u32> = HashMap::new();
    let mut late = Vec::new();
    for &(sport, idx, _) in &g.got {
        match max.get(&sport) {
            Some(&m) if idx < m => late.push((sport, idx)),
            _ => {
                max.insert(sport, idx);
            }
        }
    }
    late
}

/// H = inf (ADR-0096): within each 5-tuple, send order.
pub fn assert_strict(g: &Got) {
    assert_eq!(g.hold_s, f64::INFINITY, "{}: the strict case runs at H = inf", g.hint);
    assert_common(g);
    let late = within_flow_late(g);
    assert!(late.is_empty(), "{} N={}: reordered within a flow at H = inf: {late:?}", g.hint, g.paths);
}

/// H = 0 (ADR-0097): a flow's later packets passed its own gap, and the gap packet arrived afterwards (every packet
/// once, so it was delivered late, not dropped).
pub fn assert_hold_zero(g: &Got) {
    assert_eq!(g.hold_s, 0.0, "{}: the hold-zero case runs at H = 0", g.hint);
    assert_common(g);
    let late = within_flow_late(g);
    println!("[PFO] hint={} N={} within_flow_late={} first={:?}", g.hint, g.paths, late.len(), late.first());
    assert!(!late.is_empty(), "{} N={}: no packet passed a gap of its own flow at H = 0", g.hint, g.paths);
}
