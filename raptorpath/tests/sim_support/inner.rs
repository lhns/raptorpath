//! `SIM_INNER` mode of the sim child (ADR-0092 brief T5, extended for the entrance limiter, paper §6.9): inner
//! flows through the real engine, as real TCP/UDP packets whose ACKs travel back THROUGH the tunnel.
//!
//! * `SIM_INNER=cubic` / `cubic-ecn`: the client engine runs on `TunInterface::memory_stack` (a kernel-device
//!   model: stamped intake, tail drop at 4 096). Three flows share it: the bulk flow (CUBIC, RFC 9438, ACK-clocked
//!   and UNPACED, as Linux behind a qdisc), a second CUBIC flow application-limited at 1 Mbit/s (own ports), and
//!   a sparse UDP probe (64 B every 20 ms, echoed by the receiver). The server engine runs on a `memory` device;
//!   the inner receiver reads its `delivered` channel and returns one ACK per data packet (TCP with a timestamp
//!   option: TSval = the engine clock in ms, TSecr = the TSval of the segment that triggered it) and the probe's
//!   echo, through a delay line, into the server engine's feed. They cross the tunnel and arrive on the client's
//!   `memory_stack` egress, where the source reads them. ACKs are per packet and carry the harness's own loss
//!   model fields (cum, seq, tx id, send stamp, CE) as a 32 B body: a stand-in for SACK blocks.
//! * `SIM_INNER_PLACE=recv` (default): the 60 ms outside delay sits on the RECEIVER side (data and ACKs meet it
//!   between the server engine and the receiver). `src`: it sits on the SOURCE side, 60 ms between the source and
//!   the client engine's intake (the ACKs return undelayed), so the entrance sees only the tunnel's own round
//!   (the review's MF3, the download topology). The idle RTT is the same.
//! * `SIM_INNER=capacity`: the capacity reference, an unresponsive Not-ECT feed at 2x the legs' sum on a Blocking
//!   `memory` device, same legs and seed, the same receiver and ACK load.
//!
//! Data packet: IPv4 + TCP (32 B: the timestamp option), 1 196 B, then seq u32, send stamp u64 (engine clock), tx
//! id u32 (one per transmission, echoed in the ACK: loss is judged per transmission), zero padding.
//! Env: `SIM_INNER_S` bulk duration (default 160: 150 s scored), `SIM_INNER_SCORE_S` scored from this far into the
//! bulk (10), `SIM_INNER_LEGS_MBIT` sum of the legs' rates for the capacity feed (30), `SIM_INNER_PLACE`.
//! Start-up screen (cap-law-3, never merged), all off by default: `SIM_INNER_HYSTART=1` Linux tcp_cubic HyStart on
//! both CUBIC flows (ACK train and delay detectors, exit = ssthresh := cwnd); `SIM_INNER_PLEN=<bytes>` the data
//! packet size (default 1 196; 508 at Realtime); `SIM_INNER_PRE=p24|r1` (`SIM_INNER_PRE_S` 24, `SIM_INNER_PRE_BPS`
//! 40000): flow 0 starts that long after today's start as a fresh connection; `p24` runs flow 1 app-limited at
//! PRE_BPS until then and stops it, `r1` runs no flow 1. One `[INSTART]` line when any is set.
//! Output lines (printed by the child, read by the parent): `[INNER]` summary, `[INCWND]` per second,
//! `[INRTT]` per 100 ms window of send time (scored span only), `[INCLK]` the engine clock at source t = 0.
#![allow(dead_code)]

use bytes::Bytes;
use raptorpath::net::PeerConfig;
use raptorpath::tun::{StackFeed, TunInterface};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering::Relaxed};
use std::sync::Arc;
use std::time::Duration;
use tokio::time::Instant;

const PLEN: usize = 1196;

/// The data packet size: `SIM_INNER_PLEN` (default `PLEN`).
fn plen() -> usize {
    std::env::var("SIM_INNER_PLEN").ok().and_then(|v| v.parse().ok()).unwrap_or(PLEN)
}
const IPH: usize = 20;
const TCPH: usize = 32;
const UDPH: usize = 8;
/// The outside round trip, split by `SIM_INNER_PLACE`.
const OUTSIDE: Duration = Duration::from_millis(60);
const WARMUP: Duration = Duration::from_secs(3);
const PROBE_S: f64 = 2.0;
const BULK_AT_S: f64 = 2.5;
/// lowdelay w24: the bulk phase before the trickle (s).
const W24_BULK_S: f64 = 4.0;
const C: f64 = 0.4;
const BETA: f64 = 0.7;
/// The inner source ports: flow 0 (bulk), flow 1 (the 1 Mbit/s flow); the UDP probe's source port.
const SPORT: [u16; 2] = [40_000, 40_001];
const PROBE_PORT: u16 = 40_002;
const DPORT: u16 = 5201;
const PROBE_DPORT: u16 = 5202;
const ACK_BODY: usize = 32;
const PROBE_LEN: usize = 64;
const PROBE_MS: f64 = 20.0;
/// The second flow's application rate, packets/s (1 Mbit/s of 1 196 B).
fn f2_pps() -> f64 {
    1e6 / 8.0 / plen() as f64
}

struct Ack {
    flow: usize,
    cum: u32,
    seq: u32,
    tx: u32,
    ts_us: u64,
    ce: bool,
}

/// Shared by the two halves, in one process: per flow, the receiver's in-order frontier and its packet count.
pub struct Shared {
    cum: [AtomicU32; 2],
    count: [AtomicU64; 2],
    /// ACKs and echoes the server's feed could not take.
    ack_drop: AtomicU64,
    /// Data packets that reached the receiver with a length other than `plen()`.
    badlen: AtomicU64,
}

impl Shared {
    pub fn new() -> Arc<Self> {
        Arc::new(Shared { cum: Default::default(), count: Default::default(), ack_drop: AtomicU64::new(0), badlen: AtomicU64::new(0) })
    }
}

fn now_us() -> u64 {
    raptorpath::test_seams::engine_now_us()
}

fn env_f(k: &str, d: f64) -> f64 {
    std::env::var(k).ok().and_then(|v| v.parse().ok()).unwrap_or(d)
}

/// The outside delay: (receiver side, source side before the intake): `SIM_INNER_PLACE`. At `src` the data waits
/// the whole 60 ms before it enters the client's intake and the ACKs return without extra delay (the download
/// topology: the inner round trip holds a leg the tunnel never sees).
fn placement() -> (Duration, Duration) {
    match std::env::var("SIM_INNER_PLACE").as_deref() {
        Ok("src") => (Duration::ZERO, OUTSIDE),
        _ => (OUTSIDE, Duration::ZERO),
    }
}

fn ip_header(p: &mut [u8], proto: u8, tos: u8, src: [u8; 4], dst: [u8; 4]) {
    let total = p.len() as u16;
    p[0] = 0x45;
    p[1] = tos;
    p[2..4].copy_from_slice(&total.to_be_bytes());
    p[8] = 64;
    p[9] = proto;
    p[12..16].copy_from_slice(&src);
    p[16..20].copy_from_slice(&dst);
    let mut sum: u32 = p[..IPH].chunks(2).map(|c| u16::from_be_bytes([c[0], c[1]]) as u32).sum();
    while sum > 0xffff {
        sum = (sum & 0xffff) + (sum >> 16);
    }
    p[10..12].copy_from_slice(&(!(sum as u16)).to_be_bytes());
}

/// TCP header with the timestamp option (NOP NOP TS), 32 B. The checksum stays 0: nothing in the sim checks it.
fn tcp_header(p: &mut [u8], sport: u16, dport: u16, seq: u32, ack: u32, tsval_ms: u32, tsecr_ms: u32) {
    let t = &mut p[IPH..IPH + TCPH];
    t[0..2].copy_from_slice(&sport.to_be_bytes());
    t[2..4].copy_from_slice(&dport.to_be_bytes());
    t[4..8].copy_from_slice(&seq.to_be_bytes());
    t[8..12].copy_from_slice(&ack.to_be_bytes());
    t[12] = ((TCPH / 4) as u8) << 4;
    t[13] = 0x10;
    t[14..16].copy_from_slice(&65535u16.to_be_bytes());
    t[20..24].copy_from_slice(&[1, 1, 8, 10]);
    t[24..28].copy_from_slice(&tsval_ms.to_be_bytes());
    t[28..32].copy_from_slice(&tsecr_ms.to_be_bytes());
}

const CLI: [u8; 4] = [10, 0, 0, 1];
const SRV: [u8; 4] = [10, 0, 0, 2];

fn ms32(us: u64) -> u32 {
    (us / 1000) as u32
}

/// A data segment of flow `flow` (client to server).
fn packet(flow: usize, seq: u32, ts_us: u64, tx: u32, ect0: bool) -> Bytes {
    let mut p = vec![0u8; plen()];
    ip_header(&mut p, 6, if ect0 { 0x02 } else { 0 }, CLI, SRV);
    tcp_header(&mut p, SPORT[flow], DPORT, seq, 0, ms32(now_us()), 0);
    let b = IPH + TCPH;
    p[b..b + 4].copy_from_slice(&seq.to_be_bytes());
    p[b + 4..b + 12].copy_from_slice(&ts_us.to_be_bytes());
    p[b + 12..b + 16].copy_from_slice(&tx.to_be_bytes());
    p.into()
}

fn probe_packet(seq: u32, ts_us: u64) -> Bytes {
    let mut p = vec![0u8; IPH + UDPH + PROBE_LEN - IPH - UDPH];
    ip_header(&mut p, 17, 0, CLI, SRV);
    p[IPH..IPH + 2].copy_from_slice(&PROBE_PORT.to_be_bytes());
    p[IPH + 2..IPH + 4].copy_from_slice(&PROBE_DPORT.to_be_bytes());
    p[IPH + 4..IPH + 6].copy_from_slice(&((PROBE_LEN - IPH) as u16).to_be_bytes());
    p[IPH + UDPH..IPH + UDPH + 4].copy_from_slice(&seq.to_be_bytes());
    p[IPH + UDPH + 4..IPH + UDPH + 12].copy_from_slice(&ts_us.to_be_bytes());
    p.into()
}

/// What `parse` reads of an inner packet.
struct Hdr {
    proto: u8,
    sport: u16,
    dport: u16,
    /// Payload offset.
    off: usize,
    tsval: u32,
    ce: bool,
}

fn parse(p: &[u8]) -> Option<Hdr> {
    if p.len() < IPH + UDPH || p[0] >> 4 != 4 {
        return None;
    }
    let ihl = (p[0] & 15) as usize * 4;
    let proto = p[9];
    let ce = p[1] & 3 == 3;
    let ports = |o: usize| Some((u16::from_be_bytes([p[o], p[o + 1]]), u16::from_be_bytes([p[o + 2], p[o + 3]])));
    match proto {
        6 if p.len() >= ihl + 20 => {
            let (sport, dport) = ports(ihl)?;
            let doff = (p[ihl + 12] >> 4) as usize * 4;
            let mut tsval = 0;
            let mut i = ihl + 20;
            while i + 1 < ihl + doff && i < p.len() {
                match p[i] {
                    0 => break,
                    1 => i += 1,
                    k => {
                        let l = p[i + 1] as usize;
                        if k == 8 && l == 10 && i + 10 <= p.len() {
                            tsval = u32::from_be_bytes(p[i + 2..i + 6].try_into().ok()?);
                        }
                        i += l.max(2);
                    }
                }
            }
            Some(Hdr { proto, sport, dport, off: ihl + doff, tsval, ce })
        }
        17 => {
            let (sport, dport) = ports(ihl)?;
            Some(Hdr { proto, sport, dport, off: ihl + UDPH, tsval: 0, ce })
        }
        _ => None,
    }
}

/// An ACK of flow `flow` (server to client): the TSecr echoes the triggering segment's TSval.
fn ack_packet(flow: usize, a: &Ack, tsecr: u32) -> Vec<u8> {
    let mut p = vec![0u8; IPH + TCPH + ACK_BODY];
    ip_header(&mut p, 6, 0, SRV, CLI);
    tcp_header(&mut p, DPORT, SPORT[flow], 0, a.cum, ms32(now_us()), tsecr);
    let b = IPH + TCPH;
    p[b..b + 4].copy_from_slice(&a.cum.to_be_bytes());
    p[b + 4..b + 8].copy_from_slice(&a.seq.to_be_bytes());
    p[b + 8..b + 12].copy_from_slice(&a.tx.to_be_bytes());
    p[b + 12..b + 20].copy_from_slice(&a.ts_us.to_be_bytes());
    p[b + 20] = a.ce as u8;
    p
}

/// The probe's echo: the same body from the receiver back to the probe's source port.
fn echo_packet(seq: u32, ts_us: u64) -> Vec<u8> {
    let mut p = vec![0u8; PROBE_LEN];
    ip_header(&mut p, 17, 0, SRV, CLI);
    p[IPH..IPH + 2].copy_from_slice(&PROBE_DPORT.to_be_bytes());
    p[IPH + 2..IPH + 4].copy_from_slice(&PROBE_PORT.to_be_bytes());
    p[IPH + 4..IPH + 6].copy_from_slice(&((PROBE_LEN - IPH) as u16).to_be_bytes());
    p[IPH + UDPH..IPH + UDPH + 4].copy_from_slice(&seq.to_be_bytes());
    p[IPH + UDPH + 4..IPH + UDPH + 12].copy_from_slice(&ts_us.to_be_bytes());
    p
}

/// Where the server stamps the reply's entry into the tunnel (the reverse-transit reading): the last 8 bytes.
fn stamp_fed(p: &mut [u8]) {
    let n = p.len();
    p[n - 8..].copy_from_slice(&now_us().to_be_bytes());
}

fn fed_stamp(p: &[u8]) -> u64 {
    u64::from_be_bytes(p[p.len() - 8..].try_into().unwrap())
}

/// A delay line: items leave at their due instant, in order.
struct Line<T>(VecDeque<(Instant, T)>);

impl<T> Line<T> {
    fn new() -> Self {
        Line(VecDeque::new())
    }
    fn due(&self) -> Option<Instant> {
        self.0.front().map(|x| x.0)
    }
    fn pop_due(&mut self) -> Option<T> {
        (self.0.front()?.0 <= Instant::now()).then(|| self.0.pop_front().unwrap().1)
    }
}

async fn due(d: Option<Instant>) {
    match d {
        Some(d) => tokio::time::sleep_until(d).await,
        None => std::future::pending().await,
    }
}

/// The inner receiver and the server engine.
pub async fn server(srv: PeerConfig, sh: Arc<Shared>) -> anyhow::Result<()> {
    let (tun, mut mem) = TunInterface::memory(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(srv, tun));
    let delay = placement().0;
    let mut next = [0u32; 2];
    let mut above: [BTreeSet<u32>; 2] = Default::default();
    let mut line: Line<Vec<u8>> = Line::new();
    loop {
        tokio::select! {
            p = mem.delivered.recv() => {
                let Some(p) = p else { return Ok(()) };
                let Some(h) = parse(&p) else { continue };
                let b = h.off;
                if h.proto == 17 && h.dport == PROBE_DPORT && p.len() >= b + 12 {
                    let seq = u32::from_be_bytes(p[b..b + 4].try_into().unwrap());
                    let ts = u64::from_be_bytes(p[b + 4..b + 12].try_into().unwrap());
                    line.0.push_back((Instant::now() + delay, echo_packet(seq, ts)));
                    continue;
                }
                let Some(flow) = SPORT.iter().position(|&s| s == h.sport) else { continue };
                if h.proto != 6 || p.len() < b + 16 { continue; }
                if p.len() != plen() { sh.badlen.fetch_add(1, Relaxed); }
                let seq = u32::from_be_bytes(p[b..b + 4].try_into().unwrap());
                let ts_us = u64::from_be_bytes(p[b + 4..b + 12].try_into().unwrap());
                let tx = u32::from_be_bytes(p[b + 12..b + 16].try_into().unwrap());
                if seq == next[flow] {
                    next[flow] += 1;
                    while above[flow].remove(&next[flow]) { next[flow] += 1; }
                } else if seq > next[flow] {
                    above[flow].insert(seq);
                }
                sh.cum[flow].store(next[flow], Relaxed);
                sh.count[flow].fetch_add(1, Relaxed);
                let a = Ack { flow, cum: next[flow], seq, tx, ts_us, ce: h.ce };
                line.0.push_back((Instant::now() + delay, ack_packet(flow, &a, h.tsval)));
            }
            _ = due(line.due()) => {
                while let Some(mut p) = line.pop_due() {
                    stamp_fed(&mut p);
                    if mem.feed.try_send(p.into()).is_err() { sh.ack_drop.fetch_add(1, Relaxed); }
                }
            }
            r = &mut engine => return r.map_err(|e| anyhow::anyhow!("{e}"))?,
        }
    }
}

/// The sparse UDP probe: 64 B every 20 ms from 0.5 s, echoed by the receiver.
struct Probe {
    seq: u32,
    next_ms: f64,
    /// (send stamp us, rtt us)
    samples: Vec<(u64, u64)>,
}

fn pkt_ack(p: &[u8], h: &Hdr) -> Option<(Ack, u64)> {
    let b = h.off;
    if p.len() < b + ACK_BODY {
        return None;
    }
    let u = |o: usize| u32::from_be_bytes(p[b + o..b + o + 4].try_into().unwrap());
    let flow = SPORT.iter().position(|&s| s == h.dport)?;
    let ts_us = u64::from_be_bytes(p[b + 12..b + 20].try_into().unwrap());
    Some((Ack { flow, cum: u(0), seq: u(4), tx: u(8), ts_us, ce: p[b + 20] != 0 }, fed_stamp(p)))
}

pub async fn client(cli: PeerConfig, mode: &str, hint: &str, sh: Arc<Shared>) -> anyhow::Result<()> {
    let bulk_s = env_f("SIM_INNER_S", 160.0);
    let score_s = env_f("SIM_INNER_SCORE_S", 10.0);
    if mode == "capacity" {
        return capacity(cli, bulk_s, score_s, sh).await;
    }
    if mode == "pacer" {
        return pacer(cli, bulk_s, score_s, sh).await;
    }
    let ecn = mode == "cubic-ecn";
    let (tun, feed, mut mem) = TunInterface::memory_stack(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(cli, tun));
    let side = placement().1;
    // Start-up screen knobs (all unset: today's run).
    let hystart = std::env::var("SIM_INNER_HYSTART").is_ok_and(|v| v == "1");
    let pre = std::env::var("SIM_INNER_PRE").ok();
    let pre_s = if pre.is_some() { env_f("SIM_INNER_PRE_S", 24.0) } else { 0.0 };
    let pre_pps = env_f("SIM_INNER_PRE_BPS", 40_000.0) / plen() as f64;
    let instart = hystart || pre.is_some() || std::env::var_os("SIM_INNER_PLEN").is_some();
    let bulk_at = BULK_AT_S + pre_s;
    let mut flows = [Src::new(0, ecn, None), Src::new(1, ecn, Some(if matches!(pre.as_deref(), Some("p24" | "w24")) { pre_pps } else { f2_pps() }))];
    for f in flows.iter_mut() {
        f.hs.on = hystart;
    }
    let mut st = StartLog::default();
    let mut probe = Probe { seq: 0, next_ms: 500.0, samples: Vec::new() };
    let mut probe_out: Vec<Bytes> = Vec::new();
    let mut acks: Line<Ack> = Line::new();
    let mut outq: Line<Bytes> = Line::new();
    // Reverse transit of the ACKs and echoes: server feed entry to the client's egress (us).
    let mut rev: Vec<u64> = Vec::new();
    let mut tick = tokio::time::interval(Duration::from_millis(10));
    tokio::time::sleep(WARMUP).await;
    let t0_us = now_us();
    for f in flows.iter_mut() {
        f.t0_us = t0_us;
    }
    println!("[INCLK] engine_t0_us={t0_us}");
    let score_from_us = t0_us + ((BULK_AT_S + score_s) * 1e6) as u64;
    for f in flows.iter_mut() {
        f.score_from_us = score_from_us;
    }
    let end_s = BULK_AT_S + bulk_s;
    let score_from = BULK_AT_S + score_s;
    let mut scored0: Option<([u32; 2], [u64; 2], u64)> = None;
    let mut next_cw_s = 0.0f64;
    let mut done = false;
    while !done {
        tokio::select! {
            p = mem.delivered.recv() => {
                let Some(p) = p else { anyhow::bail!("client delivery closed") };
                let Some(h) = parse(&p) else { continue };
                let now = Instant::now();
                if h.proto == 17 && h.dport == PROBE_PORT && p.len() >= h.off + 12 {
                    let ts = u64::from_be_bytes(p[h.off + 4..h.off + 12].try_into().unwrap());
                    let rtt = now_us() - ts;
                    probe.samples.push((ts, rtt));
                    rev.push(now_us().saturating_sub(fed_stamp(&p)));
                } else if let Some((a, fed)) = pkt_ack(&p, &h) {
                    rev.push(now_us().saturating_sub(fed));
                    acks.0.push_back((now, a));
                }
            }
            _ = due(acks.due()) => {
                while let Some(a) = acks.pop_due() {
                    let f = a.flow;
                    flows[f].on_ack(a);
                }
            }
            _ = due(outq.due()) => {
                while let Some(p) = outq.pop_due() { feed.send(p); }
            }
            _ = tick.tick() => {
                let t = flows[0].t_s();
                if t < PROBE_S && t * 1000.0 >= flows[0].next_probe_ms {
                    flows[0].next_probe_ms += 10.0;
                    flows[0].send_new();
                }
                if t * 1000.0 >= probe.next_ms {
                    probe.next_ms += PROBE_MS;
                    probe_out.push(probe_packet(probe.seq, now_us()));
                    probe.seq += 1;
                }
                match pre.as_deref() {
                    None => if t >= BULK_AT_S { flows[0].bulk = true; flows[1].bulk = true; },
                    Some(kind) => {
                        // p24: flow 1 trickles from today's start until flow 0 starts; r1: it never runs.
                        if kind == "p24" && t >= BULK_AT_S && t < bulk_at { flows[1].bulk = true; }
                        // lowdelay w24: flow 1 is an unlimited bulk for the first W24_BULK_S (bbr_rs leaves Startup and
                        // measures a drained round, so R-hat exists, as on the VM), then trickles as p24 until flow 0 starts.
                        if kind == "w24" && t >= BULK_AT_S && t < bulk_at {
                            flows[1].bulk = true;
                            let warm = t < BULK_AT_S + W24_BULK_S;
                            if warm && flows[1].app_pps.is_some() { flows[1].app_pps = None; }
                            if !warm && flows[1].app_pps.is_none() { flows[1].app_pps = Some(pre_pps); flows[1].credit = 0.0; }
                        }
                        if t >= bulk_at && !flows[0].bulk {
                            flows[0].fresh_start();
                            flows[0].bulk = true;
                            flows[1].app_pps = Some(0.0);
                            flows[1].credit = 0.0;
                        }
                    }
                }
                if instart { st.tick(&flows[0], &sh, t, bulk_at); }
                for f in flows.iter_mut() { f.on_tick(); }
                if t >= next_cw_s {
                    next_cw_s += 1.0;
                    let s = &flows[0];
                    println!("[INCWND] t={:.0} cwnd={:.1} pipe={} ssthresh={:.1} srtt_ms={:.1}", t, s.cwnd, s.by_tx.len(), s.ssthresh.min(1e9), s.srtt * 1e3);
                }
                if scored0.is_none() && t >= score_from {
                    scored0 = Some(([sh.cum[0].load(Relaxed), sh.cum[1].load(Relaxed)], [sh.count[0].load(Relaxed), sh.count[1].load(Relaxed)], feed.chan_full()));
                }
                if t >= end_s { done = true; }
            }
            r = &mut engine => anyhow::bail!("client engine ended: {r:?}"),
        }
        // Everything the sources produced goes through the source-side delay (none at `recv`) into the intake.
        let now = Instant::now();
        let out = flows.iter_mut().flat_map(|f| f.outbox.drain(..)).chain(probe_out.drain(..));
        for p in out {
            if side.is_zero() { feed.send(p); } else { outq.0.push_back((now + side, p)); }
        }
    }
    let (cum0, cnt0, full0) = scored0.expect("scored span reached");
    let span = end_s - score_from;
    let mbit = |pk: u64| pk as f64 * plen() as f64 * 8.0 / span / 1e6;
    let src = &flows[0];
    let probe_idle: Vec<u64> = src.samples.iter().filter(|s| (s.0 - t0_us) as f64 / 1e6 < PROBE_S).map(|s| s.1).collect();
    let scored: Vec<(u64, u64)> = src.samples.iter().copied().filter(|s| (s.0 - t0_us) as f64 / 1e6 >= score_from).collect();
    let rtts: Vec<u64> = scored.iter().map(|s| s.1).collect();
    let f2: Vec<u64> = flows[1].samples.iter().copied().filter(|s| (s.0 - t0_us) as f64 / 1e6 >= score_from).map(|s| s.1).collect();
    let pr_idle: Vec<u64> = probe.samples.iter().filter(|s| (s.0 - t0_us) as f64 / 1e6 < BULK_AT_S - 0.1).map(|s| s.1).collect();
    // `SIM_INNER_WIN=<from>,<to>` (bulk seconds): the probe's RTT inside that window (an outage).
    let win: Option<(f64, f64)> = std::env::var("SIM_INNER_WIN").ok().and_then(|v| v.split_once(',').map(|(a, b)| (a.parse().unwrap(), b.parse().unwrap())));
    let prw: Vec<u64> = probe
        .samples
        .iter()
        .filter(|s| win.is_some_and(|(a, b)| {
            let t = (s.0 - t0_us) as f64 / 1e6 - BULK_AT_S;
            t >= a && t < b
        }))
        .map(|s| s.1)
        .collect();
    let gw: Vec<u64> = Vec::new();
    let _ = gw;
    let pr: Vec<u64> = probe.samples.iter().filter(|s| (s.0 - t0_us) as f64 / 1e6 >= score_from).map(|s| s.1).collect();
    // The 100 ms windows of send time (engine clock) over the scored span, for the parent's join with [INTAKE].
    let mut wins: BTreeMap<u64, Vec<u64>> = BTreeMap::new();
    for (ts, rtt) in &scored {
        wins.entry(ts / 100_000).or_default().push(*rtt);
    }
    for (w, v) in wins.iter_mut() {
        v.sort_unstable();
        println!("[INRTT] t={:.1} n={} p50_us={} max_us={}", *w as f64 / 10.0, v.len(), pct(v, 0.5), v[v.len() - 1]);
    }
    // Source burstiness over the scored span, per 100 ms window of packets sent (engine clock).
    let lo = (t0_us as f64 + score_from * 1e6) as u64 / 100_000;
    let sent: Vec<u32> = (lo..lo + (span * 10.0) as u64).map(|w| *src.sent_win.get(&w).unwrap_or(&0)).collect();
    let silent = sent.iter().filter(|&&n| n <= 1).count() as f64 / sent.len() as f64;
    let tot: u64 = sent.iter().map(|&n| n as u64).sum();
    let big = sent.iter().filter(|&&n| n >= 500).map(|&n| n as u64).sum::<u64>() as f64 / tot.max(1) as f64;
    let (cum1, cnt1) = ([sh.cum[0].load(Relaxed), sh.cum[1].load(Relaxed)], [sh.count[0].load(Relaxed), sh.count[1].load(Relaxed)]);
    println!(
        "[INNER] mode={mode} hint={hint} base50_us={} base99_us={} rtt50_us={} rtt95_us={} rtt99_us={} n_rtt={} goodput_mbit={:.3} delivered_mbit={:.3} retx={} reductions={} rtos={} spurious_rtos={} ce_echoes={} red_scored={} burst_max={} silent100={:.3} big100={:.3} chan_full={} t_engine0_us={} pbase50_us={} pbase95_us={} probe50_us={} probe95_us={} probe99_us={} probe_n={} f2_goodput_mbit={:.3} f2_rtt50_us={} f2_rtt95_us={} f2_n={} f2_retx={} rev50_us={} rev99_us={} rev_n={} ack_drop={} pw50_us={} pw95_us={} pw_n={}",
        pct_u(&probe_idle, 0.5),
        pct_u(&probe_idle, 0.99),
        pct_u(&rtts, 0.5),
        pct_u(&rtts, 0.95),
        pct_u(&rtts, 0.99),
        rtts.len(),
        mbit((cum1[0] - cum0[0]) as u64),
        mbit(cnt1[0] - cnt0[0]),
        src.retx,
        src.reductions,
        src.rtos,
        src.spurious_rtos,
        src.ce_echoes,
        src.red_scored,
        src.burst_max,
        silent,
        big,
        feed.chan_full() - full0,
        t0_us,
        pct_u(&pr_idle, 0.5),
        pct_u(&pr_idle, 0.95),
        pct_u(&pr, 0.5),
        pct_u(&pr, 0.95),
        pct_u(&pr, 0.99),
        pr.len(),
        mbit((cum1[1] - cum0[1]) as u64),
        pct_u(&f2, 0.5),
        pct_u(&f2, 0.95),
        f2.len(),
        flows[1].retx,
        pct_u(&rev, 0.5),
        pct_u(&rev, 0.99),
        rev.len(),
        sh.ack_drop.load(Relaxed),
        pct_u(&prw, 0.5),
        pct_u(&prw, 0.95),
        prw.len(),
    );
    if instart {
        st.print(&flows, bulk_at, sh.badlen.load(Relaxed), t0_us);
    }
    Ok(())
}

fn pct(sorted: &[u64], q: f64) -> u64 {
    if sorted.is_empty() {
        return 0;
    }
    sorted[((sorted.len() as f64 * q).ceil() as usize).clamp(1, sorted.len()) - 1]
}

fn pct_u(v: &[u64], q: f64) -> u64 {
    let mut s = v.to_vec();
    s.sort_unstable();
    pct(&s, q)
}

/// The pacer check (entrance brief (H)): the same unresponsive feed as `capacity`, but into a `Stack` intake, so
/// the flow stage and its constant-rate seam (`ENTR_RATE_MBIT`) stand in front of the engine with a permanent
/// backlog. The delivered rate should equal the seam's rate.
async fn pacer(cli: PeerConfig, bulk_s: f64, score_s: f64, sh: Arc<Shared>) -> anyhow::Result<()> {
    let (tun, feed, mut mem) = TunInterface::memory_stack(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(cli, tun));
    // `SIM_PACER_OFFER_MBIT` (default: 2x the legs, a backlog) and `SIM_PACER_BURST=<n>`: an on/off source that
    // hands over n packets at once, as often as the offered rate needs (a bursty TCP source is not backlogged).
    let offer = env_f("SIM_PACER_OFFER_MBIT", 2.0 * env_f("SIM_INNER_LEGS_MBIT", 30.0));
    let rate = offer * 1e6 / 8.0 / plen() as f64;
    let burst = env_f("SIM_PACER_BURST", 0.0) as u64;
    tokio::time::sleep(WARMUP).await;
    let t0 = Instant::now();
    let (end_s, score_from) = (BULK_AT_S + bulk_s, BULK_AT_S + score_s);
    let (mut offered, mut dropped, mut scored0) = (0u64, 0u64, None);
    loop {
        let t = t0.elapsed().as_secs_f64();
        let mut owed = ((t * rate) as u64).saturating_sub(offered);
        if burst > 0 {
            owed = if owed >= burst { burst * (owed / burst) } else { 0 };
        }
        for _ in 0..owed {
            if !feed.send(packet(0, offered as u32, 0, 0, false)) {
                dropped += 1;
            }
            offered += 1;
        }
        if scored0.is_none() && t >= score_from {
            scored0 = Some(sh.count[0].load(Relaxed));
        }
        if t >= end_s {
            break;
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_millis(1)) => {}
            _ = mem.delivered.recv() => {}
            r = &mut engine => anyhow::bail!("client engine ended: {r:?}"),
        }
    }
    let span = end_s - score_from;
    let n = sh.count[0].load(Relaxed) - scored0.expect("scored span reached");
    println!("[INNER] mode=pacer delivered_mbit={:.3} offered={offered} not_taken={dropped} offered_mbit={offer:.3}", n as f64 * plen() as f64 * 8.0 / span / 1e6);
    Ok(())
}

/// The capacity reference: Not-ECT feed at 2x the legs' sum through the Blocking device. The receiver answers
/// as in the CUBIC arm, so the reverse load is the same; the ACKs are read and dropped.
async fn capacity(cli: PeerConfig, bulk_s: f64, score_s: f64, sh: Arc<Shared>) -> anyhow::Result<()> {
    let (tun, mut mem) = TunInterface::memory(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(cli, tun));
    let rate = 2.0 * env_f("SIM_INNER_LEGS_MBIT", 30.0) * 1e6 / 8.0 / plen() as f64; // packets/s
    tokio::time::sleep(WARMUP).await;
    let t0 = Instant::now();
    let end_s = BULK_AT_S + bulk_s;
    let score_from = BULK_AT_S + score_s;
    let mut offered = 0u64;
    let mut dropped = 0u64;
    let mut scored0 = None;
    // The offered load is a rate, not a debt: what the channel will not take at once is dropped, so the loop
    // keeps its virtual-time marks however far the engine falls behind.
    loop {
        let t = t0.elapsed().as_secs_f64();
        let owed = ((t * rate) as u64).saturating_sub(offered);
        for _ in 0..owed {
            if mem.feed.try_send(packet(0, offered as u32, 0, 0, false)).is_err() {
                dropped += 1;
            }
            offered += 1;
        }
        if scored0.is_none() && t >= score_from {
            scored0 = Some(sh.count[0].load(Relaxed));
        }
        if t >= end_s {
            break;
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_millis(1)) => {}
            _ = mem.delivered.recv() => {}
            r = &mut engine => anyhow::bail!("client engine ended: {r:?}"),
        }
    }
    let span = end_s - score_from;
    let n = sh.count[0].load(Relaxed) - scored0.expect("scored span reached");
    println!("[INNER] mode=capacity delivered_mbit={:.3} offered={offered} not_taken={dropped}", n as f64 * plen() as f64 * 8.0 / span / 1e6);
    Ok(())
}

/// CUBIC (RFC 9438), packets, ACK-clocked, per-packet ACKs with the sender's own stamp echoed.
struct Src {
    flow: usize,
    /// Packets produced since the last flush, in order.
    outbox: Vec<Bytes>,
    /// Application limit (packets/s) and the credit it has accrued.
    app_pps: Option<f64>,
    credit: f64,
    last_credit_us: u64,
    next_probe_ms: f64,
    ect0: bool,
    t0_us: u64,
    bulk: bool,
    cwnd: f64,
    ssthresh: f64,
    w_max: f64,
    w_last_max: f64,
    k: f64,
    epoch_s: Option<f64>,
    last_reduce_s: f64,
    srtt: f64,
    rttvar: f64,
    have_rtt: bool,
    next_seq: u32,
    una: u32,
    /// Outstanding and neither acked nor marked lost: seq -> its latest transmission id.
    unsacked: BTreeMap<u32, u32>,
    /// The same packets by transmission id: (seq, time µs). Loss is judged per transmission.
    by_tx: BTreeMap<u32, (u32, u64)>,
    next_tx: u32,
    max_acked_tx: u32,
    lost: BTreeSet<u32>,
    backoff: u32,
    samples: Vec<(u64, u64)>,
    sent_win: BTreeMap<u64, u32>,
    burst_max: u32,
    inst: (u64, u32),
    red_scored: u64,
    score_from_us: u64,
    retx: u64,
    reductions: u64,
    rtos: u64,
    spurious_rtos: u64,
    ce_echoes: u64,
    /// The window state before the last RTO and when it fired (Eifel undo, as Linux with timestamps).
    rto_saved: Option<(u64, f64, f64, f64, f64)>,
    last_ack_us: u64,
    hs: Hs,
}

/// Linux tcp_cubic HyStart (net/ipv4/tcp_cubic.c, v6.x), per flow; `on` = `SIM_INNER_HYSTART`.
#[derive(Default)]
struct Hs {
    on: bool,
    found: bool,
    /// The smallest RTT sample seen (us; 0 = none).
    delay_min: u64,
    end_seq: u32,
    round_start: u64,
    last_ack: u64,
    curr_rtt: u64,
    samples: u32,
    /// Exit: (cwnd in segments, detector, engine clock us).
    exit: Option<(f64, &'static str, u64)>,
}

impl Hs {
    fn reset_round(&mut self, now: u64, snd_nxt: u32) {
        self.round_start = now;
        self.last_ack = now;
        self.end_seq = snd_nxt;
        self.curr_rtt = u64::MAX;
        self.samples = 0;
    }
}

impl Src {
    fn new(flow: usize, ect0: bool, app_pps: Option<f64>) -> Self {
        Src {
            flow,
            outbox: Vec::new(),
            app_pps,
            credit: 0.0,
            last_credit_us: 0,
            next_probe_ms: 0.0,
            ect0,
            t0_us: 0,
            bulk: false,
            cwnd: 10.0,
            ssthresh: f64::INFINITY,
            w_max: 0.0,
            w_last_max: 0.0,
            k: 0.0,
            epoch_s: None,
            last_reduce_s: -1e9,
            srtt: 0.1,
            rttvar: 0.05,
            have_rtt: false,
            next_seq: 0,
            una: 0,
            unsacked: BTreeMap::new(),
            by_tx: BTreeMap::new(),
            next_tx: 0,
            max_acked_tx: 0,
            lost: BTreeSet::new(),
            backoff: 0,
            samples: Vec::new(),
            sent_win: BTreeMap::new(),
            burst_max: 0,
            inst: (0, 0),
            red_scored: 0,
            score_from_us: u64::MAX,
            retx: 0,
            reductions: 0,
            rtos: 0,
            spurious_rtos: 0,
            ce_echoes: 0,
            rto_saved: None,
            last_ack_us: 0,
            hs: Hs::default(),
        }
    }

    fn t_s(&self) -> f64 {
        (now_us() - self.t0_us) as f64 / 1e6
    }

    fn tx(&mut self, seq: u32) {
        let now = now_us();
        let tx = self.next_tx;
        self.next_tx += 1;
        self.outbox.push(packet(self.flow, seq, now, tx, self.ect0));
        if let Some(old) = self.unsacked.insert(seq, tx) {
            self.by_tx.remove(&old);
        }
        self.by_tx.insert(tx, (seq, now));
        *self.sent_win.entry(now / 100_000).or_default() += 1;
        // Packets sent at one virtual instant.
        self.inst = if self.inst.0 == now { (now, self.inst.1 + 1) } else { (now, 1) };
        if now >= self.score_from_us {
            self.burst_max = self.burst_max.max(self.inst.1);
        }
    }

    fn send_new(&mut self) {
        let s = self.next_seq;
        self.next_seq += 1;
        self.tx(s);
    }

    /// Send while the pipe is below cwnd: retransmissions first. One call is one burst.
    fn pump(&mut self) {
        if !self.bulk {
            return;
        }
        while (self.by_tx.len() as f64) < self.cwnd.floor().max(1.0) {
            match self.lost.pop_first() {
                Some(s) => {
                    self.retx += 1;
                    self.tx(s);
                }
                None => {
                    if !self.take_credit() {
                        break;
                    }
                    self.send_new()
                }
            }
        }
    }

    /// The application hands over one packet per credit (none: unlimited).
    fn take_credit(&mut self) -> bool {
        if self.app_pps.is_none() {
            return true;
        }
        if self.credit >= 1.0 {
            self.credit -= 1.0;
            return true;
        }
        false
    }

    fn rto_s(&self) -> f64 {
        // Linux: srtt + max(4 mdev, 200 ms), doubled per consecutive timeout.
        (self.srtt + (4.0 * self.rttvar).max(0.2)) * (1u64 << self.backoff.min(6)) as f64
    }

    /// One reduction per RTT (RFC 9438 §4.6 with fast convergence §4.7).
    fn reduce(&mut self, t: f64) {
        if t - self.last_reduce_s < self.srtt {
            return;
        }
        self.last_reduce_s = t;
        self.reductions += 1;
        if now_us() >= self.score_from_us {
            self.red_scored += 1;
        }
        if self.cwnd < self.w_last_max {
            self.w_last_max = self.cwnd;
            self.w_max = self.cwnd * (1.0 + BETA) / 2.0;
        } else {
            self.w_last_max = self.cwnd;
            self.w_max = self.cwnd;
        }
        self.cwnd = (self.cwnd * BETA).max(2.0);
        self.ssthresh = self.cwnd;
        self.epoch_s = None;
    }

    fn grow(&mut self, t: f64) {
        if self.cwnd < self.ssthresh {
            self.cwnd += 1.0;
            return;
        }
        let epoch = *self.epoch_s.get_or_insert_with(|| {
            if self.cwnd < self.w_max {
                self.k = ((self.w_max - self.cwnd) / C).cbrt();
            } else {
                self.k = 0.0;
                self.w_max = self.cwnd;
            }
            t
        });
        let dt = t - epoch;
        let w_cubic = |x: f64| C * (x - self.k).powi(3) + self.w_max;
        let w_est = self.w_max * BETA + 3.0 * (1.0 - BETA) / (1.0 + BETA) * dt / self.srtt;
        let target = if w_cubic(dt) < w_est { w_est } else { w_cubic(dt + self.srtt).clamp(self.cwnd, 1.5 * self.cwnd) };
        if target > self.cwnd {
            self.cwnd += (target - self.cwnd) / self.cwnd;
        }
    }

    fn on_ack(&mut self, a: Ack) {
        let now = now_us();
        let t = self.t_s();
        let rtt_us = now.saturating_sub(a.ts_us);
        self.samples.push((a.ts_us, rtt_us));
        let r = rtt_us as f64 / 1e6;
        if self.have_rtt {
            self.rttvar = 0.75 * self.rttvar + 0.25 * (self.srtt - r).abs();
            self.srtt = 0.875 * self.srtt + 0.125 * r;
        } else {
            self.srtt = r;
            self.rttvar = r / 2.0;
            self.have_rtt = true;
        }
        let was = self.unsacked.remove(&a.seq);
        if let Some(tx) = was {
            self.by_tx.remove(&tx);
        }
        let newly = was.is_some() | self.lost.remove(&a.seq);
        self.max_acked_tx = self.max_acked_tx.max(a.tx);
        if newly {
            self.backoff = 0;
            self.last_ack_us = now;
        }
        // Eifel (RFC 3522, via the echoed stamp): an ack of a transmission sent before the timeout means the
        // timeout was spurious (a delivery stall, not a loss); the window comes back.
        if let Some((at, cwnd, ssthresh, w_max, w_last)) = self.rto_saved {
            if a.ts_us < at {
                self.rto_saved = None;
                self.spurious_rtos += 1;
                (self.cwnd, self.ssthresh, self.w_max, self.w_last_max) = (self.cwnd.max(cwnd), ssthresh, w_max, w_last);
                self.epoch_s = None;
            }
        }
        if a.cum > self.una {
            self.una = a.cum;
            self.lost = self.lost.split_off(&self.una);
            while let Some((&s, &tx)) = self.unsacked.first_key_value() {
                if s >= self.una {
                    break;
                }
                self.unsacked.remove(&s);
                self.by_tx.remove(&tx);
            }
        }
        if newly && self.hs.on {
            self.hs_acked(now, rtt_us.max(1), t);
        }
        // A transmission is lost once three later transmissions have been acked.
        let mut loss = false;
        while let Some((&tx, &(s, _))) = self.by_tx.first_key_value() {
            if tx + 3 > self.max_acked_tx {
                break;
            }
            self.by_tx.remove(&tx);
            self.unsacked.remove(&s);
            self.lost.insert(s);
            loss = true;
        }
        let before = self.reductions;
        if self.bulk {
            if a.ce {
                self.ce_echoes += 1;
                self.reduce(t);
            } else if loss {
                self.reduce(t);
            }
        }
        if loss {
            // Fast retransmit: the first hole goes out at detection, whatever the reduced window says.
            if let Some(s) = self.lost.pop_first() {
                self.retx += 1;
                self.tx(s);
            }
        }
        if newly && self.reductions == before && self.bulk {
            self.grow(t);
        }
        self.pump();
    }

    /// A new connection: Linux's initial window, ssthresh and CUBIC state; HyStart re-armed (delay_min kept: the
    /// handshake's RTT).
    fn fresh_start(&mut self) {
        self.cwnd = 10.0;
        self.ssthresh = f64::INFINITY;
        self.w_max = 0.0;
        self.w_last_max = 0.0;
        self.k = 0.0;
        self.epoch_s = None;
        self.last_reduce_s = -1e9;
        self.backoff = 0;
        self.rto_saved = None;
        self.last_ack_us = now_us();
        self.hs.found = false;
        self.hs.exit = None;
        let (now, nxt) = (now_us(), self.next_seq);
        self.hs.reset_round(now, nxt);
    }

    /// `bictcp_acked` + `hystart_update`: one call per ACK that newly acks a packet (Linux's pkts_acked).
    fn hs_acked(&mut self, now: u64, delay: u64, t: f64) {
        const ACK_DELTA_US: u64 = 2000;
        const MIN_SAMPLES: u32 = 8;
        // Discard delay samples right after a loss (the first second of a congestion-avoidance epoch).
        if self.epoch_s.is_some_and(|e| t - e < 1.0) {
            return;
        }
        let h = &mut self.hs;
        if h.delay_min == 0 || h.delay_min > delay {
            h.delay_min = delay;
        }
        if h.found || self.cwnd >= self.ssthresh || self.cwnd < 16.0 {
            return;
        }
        if self.una > h.end_seq {
            h.reset_round(now, self.next_seq);
        }
        let mut found = None;
        // ACK train.
        if now.saturating_sub(h.last_ack) <= ACK_DELTA_US {
            h.last_ack = now;
            if now.saturating_sub(h.round_start) > (h.delay_min + ACK_DELTA_US) / 2 {
                found = Some("train");
            }
        }
        // Delay increase: the min of the first 8 samples of the round against delay_min + clamp(delay_min / 8, 4 ms, 16 ms).
        if found.is_none() {
            h.curr_rtt = h.curr_rtt.min(delay);
            if h.samples < MIN_SAMPLES {
                h.samples += 1;
            } else if h.curr_rtt > h.delay_min + (h.delay_min >> 3).clamp(4000, 16000) {
                found = Some("delay");
            }
        }
        if let Some(d) = found {
            h.found = true;
            h.exit = Some((self.cwnd, d, now));
            self.ssthresh = self.cwnd;
        }
    }

    /// RTO on the oldest outstanding packet: cwnd 1, everything outstanding is lost.
    fn on_tick(&mut self) {
        let now = now_us();
        if let Some(r) = self.app_pps {
            self.credit = (self.credit + r * now.saturating_sub(self.last_credit_us.max(self.t0_us)) as f64 / 1e6).min(4.0);
            self.last_credit_us = now;
        }
        if let Some((_, &(_, t_tx))) = self.by_tx.first_key_value().filter(|_| self.bulk) {
            // The timer runs from the later of the oldest transmission and the last ack that made progress.
            if (now.saturating_sub(t_tx.max(self.last_ack_us))) as f64 / 1e6 > self.rto_s() {
                self.rtos += 1;
                if self.hs.on {
                    // bictcp_state(TCP_CA_Loss): bictcp_reset + hystart reset.
                    self.hs = Hs { on: true, exit: self.hs.exit, ..Hs::default() };
                    let (n, nxt) = (now, self.next_seq);
                    self.hs.reset_round(n, nxt);
                }
                self.rto_saved = Some((now, self.cwnd, self.ssthresh, self.w_max, self.w_last_max));
                self.backoff += 1;
                self.last_reduce_s = self.t_s();
                self.w_last_max = self.cwnd;
                self.w_max = self.cwnd;
                self.ssthresh = (self.cwnd * BETA).max(2.0);
                self.cwnd = 1.0;
                self.epoch_s = None;
                let all: Vec<u32> = self.unsacked.keys().copied().collect();
                self.unsacked.clear();
                self.by_tx.clear();
                self.lost.extend(all);
            }
        }
        self.pump();
    }
}

/// The start-up screen's readings of flow 0 (`[INSTART]`): in-order bytes delivered 1/3/10 s after its start,
/// its window and ssthresh at 1 s.
#[derive(Default)]
struct StartLog {
    start_us: Option<u64>,
    cum0: u32,
    b: [Option<u64>; 3],
    cw1: Option<(f64, f64)>,
}

impl StartLog {
    fn tick(&mut self, f0: &Src, sh: &Shared, t: f64, bulk_at: f64) {
        if self.start_us.is_none() && f0.bulk {
            self.start_us = Some(now_us());
            self.cum0 = sh.cum[0].load(Relaxed);
        }
        let Some(s0) = self.start_us else { return };
        let _ = (t, bulk_at);
        let el = (now_us() - s0) as f64 / 1e6;
        for (i, at) in [1.0, 3.0, 10.0].into_iter().enumerate() {
            if self.b[i].is_none() && el >= at {
                self.b[i] = Some((sh.cum[0].load(Relaxed) - self.cum0) as u64 * plen() as u64);
            }
        }
        if self.cw1.is_none() && el >= 1.0 {
            self.cw1 = Some((f0.cwnd, f0.ssthresh.min(1e9)));
        }
    }

    fn print(&self, flows: &[Src; 2], bulk_at: f64, badlen: u64, t0_us: u64) {
        let s0 = self.start_us.unwrap_or(0);
        let b = |i: usize| self.b[i].map_or("na".to_string(), |v| v.to_string());
        let ex = |f: &Src| match f.hs.exit {
            Some((c, d, at)) => (format!("{c:.1}"), d.to_string(), format!("{:.0}", at.saturating_sub(s0) as f64 / 1e3)),
            None => ("none".into(), "none".into(), "none".into()),
        };
        let (c0, d0, m0) = ex(&flows[0]);
        let (c1, d1, m1) = ex(&flows[1]);
        let (cw, ss) = self.cw1.map_or(("na".to_string(), "na".to_string()), |(c, s)| (format!("{c:.1}"), format!("{s:.1}")));
        println!(
            "[INSTART] b1={} b3={} b10={} exit_cwnd={c0} exit_det={d0} exit_ms={m0} cwnd1s={cw} ssthresh1s={ss} f1_exit={c1}/{d1}/{m1} bulk_at_s={bulk_at:.1} plen={} badlen={badlen} start_rel_s={:.3}",
            b(0), b(1), b(2), plen(), s0.saturating_sub(t0_us) as f64 / 1e6
        );
    }
}
