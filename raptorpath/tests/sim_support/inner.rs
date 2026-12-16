//! `SIM_INNER` mode of the sim child (ADR-0092 brief T5): one responsive inner flow through the real engine.
//!
//! * `SIM_INNER=cubic` / `cubic-ecn`: the client engine runs on `TunInterface::memory_stack` (a kernel-device
//!   model: stamped intake, tail drop at 4 096), the source is CUBIC (RFC 9438) and ACK-clocked, UNPACED (Linux
//!   behind a qdisc is bursty; a paced source is easier than the rig). The server engine runs on a
//!   `TunInterface::memory` device; the inner receiver reads its `delivered` channel and returns per-packet
//!   ACKs (cum, the packet's own seq, the echoed send stamp, CE) through a 60 ms virtual-time delay line outside
//!   the tunnel.
//! * `SIM_INNER=capacity`: the capacity reference, an unresponsive Not-ECT feed at 2x the legs' sum on a
//!   Blocking `memory` device, same legs and seed.
//!
//! * `SIM_INNER=feed` / `feed-blocking` (T6, `tests/intake_law_sim.rs`): an UNRESPONSIVE Not-ECT feed at
//!   `SIM_FEED_MBIT` (20) for `SIM_FEED_S` (3) s, then `SIM_FEED_DRAIN_S` (15) s of drain, into the real engine on a
//!   `memory_stack` device (`feed`) or a Blocking `memory` device (`feed-blocking`, the control). Prints `[FEED]`.
//!
//! Packet: IPv4 (valid header checksum), 1 196 B, then seq u32, send stamp u64 (engine clock; a TCP-timestamp
//! stand-in, so every transmission has its own RTT sample), tx id u32 (one per transmission, echoed in the
//! ACK: loss is judged per transmission), zero padding.
//! Env: `SIM_INNER_S` bulk duration (default 160: 150 s scored, enough for 10 CUBIC cycles at K of 10-14 s), `SIM_INNER_SCORE_S` scored from this far into the bulk (10),
//! `SIM_INNER_LEGS_MBIT` sum of the legs' rates for the capacity feed (30).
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
use tokio::sync::mpsc;
use tokio::time::Instant;

const PLEN: usize = 1196;
const IPH: usize = 20;
const ACK_DELAY: Duration = Duration::from_millis(60);
const WARMUP: Duration = Duration::from_secs(3);
const PROBE_S: f64 = 2.0;
const BULK_AT_S: f64 = 2.5;
const C: f64 = 0.4;
const BETA: f64 = 0.7;

struct Ack {
    cum: u32,
    seq: u32,
    tx: u32,
    ts_us: u64,
    ce: bool,
}

/// Shared by the two halves, in one process.
pub struct Shared {
    ack_tx: mpsc::UnboundedSender<(Instant, Ack)>,
    ack_rx: parking_lot_free::Slot<mpsc::UnboundedReceiver<(Instant, Ack)>>,
    /// The receiver's next expected seq (in-order delivery), and every packet it saw.
    cum: AtomicU32,
    count: AtomicU64,
}

mod parking_lot_free {
    pub struct Slot<T>(std::sync::Mutex<Option<T>>);
    impl<T> Slot<T> {
        pub fn new(v: T) -> Self {
            Slot(std::sync::Mutex::new(Some(v)))
        }
        pub fn take(&self) -> T {
            self.0.lock().unwrap().take().expect("taken once")
        }
    }
}

impl Shared {
    pub fn new() -> Arc<Self> {
        let (ack_tx, rx) = mpsc::unbounded_channel();
        Arc::new(Shared { ack_tx, ack_rx: parking_lot_free::Slot::new(rx), cum: AtomicU32::new(0), count: AtomicU64::new(0) })
    }
}

fn now_us() -> u64 {
    raptorpath::test_seams::engine_now_us()
}

fn env_f(k: &str, d: f64) -> f64 {
    std::env::var(k).ok().and_then(|v| v.parse().ok()).unwrap_or(d)
}

fn packet(seq: u32, ts_us: u64, tx: u32, ect0: bool) -> Bytes {
    let mut p = vec![0u8; PLEN];
    p[0] = 0x45;
    p[1] = if ect0 { 0x02 } else { 0 };
    p[2..4].copy_from_slice(&(PLEN as u16).to_be_bytes());
    p[8] = 64;
    p[9] = 253; // experimental protocol
    p[12..16].copy_from_slice(&[10, 0, 0, 1]);
    p[16..20].copy_from_slice(&[10, 0, 0, 2]);
    let mut sum: u32 = p[..IPH].chunks(2).map(|c| u16::from_be_bytes([c[0], c[1]]) as u32).sum();
    while sum > 0xffff {
        sum = (sum & 0xffff) + (sum >> 16);
    }
    p[10..12].copy_from_slice(&(!(sum as u16)).to_be_bytes());
    p[IPH..IPH + 4].copy_from_slice(&seq.to_be_bytes());
    p[IPH + 4..IPH + 12].copy_from_slice(&ts_us.to_be_bytes());
    p[IPH + 12..IPH + 16].copy_from_slice(&tx.to_be_bytes());
    p.into()
}

/// The inner receiver and the server engine.
pub async fn server(srv: PeerConfig, sh: Arc<Shared>) -> anyhow::Result<()> {
    let (tun, mut mem) = TunInterface::memory(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(srv, tun));
    let mut next = 0u32;
    let mut above = BTreeSet::new();
    loop {
        tokio::select! {
            p = mem.delivered.recv() => {
                let Some(p) = p else { return Ok(()) };
                if p.len() < IPH + 16 { continue; }
                let seq = u32::from_be_bytes(p[IPH..IPH + 4].try_into().unwrap());
                let ts_us = u64::from_be_bytes(p[IPH + 4..IPH + 12].try_into().unwrap());
                let tx = u32::from_be_bytes(p[IPH + 12..IPH + 16].try_into().unwrap());
                let ce = p[1] & 3 == 3;
                if seq == next {
                    next += 1;
                    while above.remove(&next) { next += 1; }
                } else if seq > next {
                    above.insert(seq);
                }
                sh.cum.store(next, Relaxed);
                sh.count.fetch_add(1, Relaxed);
                let _ = sh.ack_tx.send((Instant::now() + ACK_DELAY, Ack { cum: next, seq, tx, ts_us, ce }));
            }
            r = &mut engine => return r.map_err(|e| anyhow::anyhow!("{e}"))?,
        }
    }
}

pub async fn client(cli: PeerConfig, mode: &str, hint: &str, sh: Arc<Shared>) -> anyhow::Result<()> {
    let bulk_s = env_f("SIM_INNER_S", 160.0);
    let score_s = env_f("SIM_INNER_SCORE_S", 10.0);
    if mode == "capacity" {
        return capacity(cli, bulk_s, score_s, sh).await;
    }
    if mode == "feed" || mode == "feed-blocking" {
        return feed(cli, mode == "feed", sh).await;
    }
    let ecn = mode == "cubic-ecn";
    let (tun, feed, _mem) = TunInterface::memory_stack(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(cli, tun));
    let mut src = Src::new(feed, ecn);
    let mut ack_rx = sh.ack_rx.take();
    let mut pending: VecDeque<(Instant, Ack)> = VecDeque::new();
    let mut tick = tokio::time::interval(Duration::from_millis(10));
    tokio::time::sleep(WARMUP).await;
    src.t0_us = now_us();
    println!("[INCLK] engine_t0_us={}", src.t0_us);
    src.score_from_us = src.t0_us + ((BULK_AT_S + score_s) * 1e6) as u64;
    let end_s = BULK_AT_S + bulk_s;
    let score_from = BULK_AT_S + score_s;
    let mut scored0: Option<(u32, u64, u64)> = None;
    let mut next_probe_ms = 0.0f64;
    let mut next_cw_s = 0.0f64;
    loop {
        let due = pending.front().map(|x| x.0);
        tokio::select! {
            x = ack_rx.recv() => {
                match x { Some(x) => pending.push_back(x), None => anyhow::bail!("ack channel closed") }
            }
            _ = async { match due { Some(d) => tokio::time::sleep_until(d).await, None => std::future::pending().await } } => {
                while pending.front().is_some_and(|x| x.0 <= Instant::now()) {
                    let (_, a) = pending.pop_front().unwrap();
                    src.on_ack(a);
                }
            }
            _ = tick.tick() => {
                let t = src.t_s();
                if t < PROBE_S && t * 1000.0 >= next_probe_ms {
                    next_probe_ms += 10.0;
                    src.send_new();
                }
                if t >= BULK_AT_S { src.bulk = true; }
                src.on_tick();
                if t >= next_cw_s {
                    next_cw_s += 1.0;
                    println!("[INCWND] t={:.0} cwnd={:.1} pipe={} ssthresh={:.1} srtt_ms={:.1}", t, src.cwnd, src.by_tx.len(), src.ssthresh.min(1e9), src.srtt * 1e3);
                }
                if scored0.is_none() && t >= score_from {
                    scored0 = Some((sh.cum.load(Relaxed), sh.count.load(Relaxed), src.feed.chan_full()));
                }
                if t >= end_s { break; }
            }
            r = &mut engine => anyhow::bail!("client engine ended: {r:?}"),
        }
    }
    let (cum0, cnt0, full0) = scored0.expect("scored span reached");
    let span = end_s - score_from;
    let (cum1, cnt1) = (sh.cum.load(Relaxed), sh.count.load(Relaxed));
    let mbit = |pk: u64| pk as f64 * PLEN as f64 * 8.0 / span / 1e6;
    let probe: Vec<u64> = src.samples.iter().filter(|s| (s.0 - src.t0_us) as f64 / 1e6 < PROBE_S).map(|s| s.1).collect();
    let scored: Vec<(u64, u64)> = src.samples.iter().copied().filter(|s| (s.0 - src.t0_us) as f64 / 1e6 >= score_from).collect();
    let rtts: Vec<u64> = scored.iter().map(|s| s.1).collect();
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
    let lo = (src.t0_us as f64 + score_from * 1e6) as u64 / 100_000;
    let sent: Vec<u32> = (lo..lo + (span * 10.0) as u64).map(|w| *src.sent_win.get(&w).unwrap_or(&0)).collect();
    let silent = sent.iter().filter(|&&n| n <= 1).count() as f64 / sent.len() as f64;
    let tot: u64 = sent.iter().map(|&n| n as u64).sum();
    let big = sent.iter().filter(|&&n| n >= 500).map(|&n| n as u64).sum::<u64>() as f64 / tot.max(1) as f64;
    println!(
        "[INNER] mode={mode} hint={hint} base50_us={} base99_us={} rtt50_us={} rtt95_us={} rtt99_us={} n_rtt={} goodput_mbit={:.3} delivered_mbit={:.3} retx={} reductions={} rtos={} spurious_rtos={} ce_echoes={} red_scored={} burst_max={} silent100={:.3} big100={:.3} chan_full={} t_engine0_us={}",
        pct_u(&probe, 0.5),
        pct_u(&probe, 0.99),
        pct_u(&rtts, 0.5),
        pct_u(&rtts, 0.95),
        pct_u(&rtts, 0.99),
        rtts.len(),
        mbit((cum1 - cum0) as u64),
        mbit(cnt1 - cnt0),
        src.retx,
        src.reductions,
        src.rtos,
        src.spurious_rtos,
        src.ce_echoes,
        src.red_scored,
        src.burst_max,
        silent,
        big,
        src.feed.chan_full() - full0,
        src.t0_us,
    );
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

/// The capacity reference: Not-ECT feed at 2x the legs' sum through the Blocking device.
async fn capacity(cli: PeerConfig, bulk_s: f64, score_s: f64, sh: Arc<Shared>) -> anyhow::Result<()> {
    let (tun, mem) = TunInterface::memory(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(cli, tun));
    let _delivered = mem.delivered;
    let rate = 2.0 * env_f("SIM_INNER_LEGS_MBIT", 30.0) * 1e6 / 8.0 / PLEN as f64; // packets/s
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
            if mem.feed.try_send(packet(offered as u32, 0, 0, false)).is_err() {
                dropped += 1;
            }
            offered += 1;
        }
        if scored0.is_none() && t >= score_from {
            scored0 = Some(sh.count.load(Relaxed));
        }
        if t >= end_s {
            break;
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_millis(1)) => {}
            r = &mut engine => anyhow::bail!("client engine ended: {r:?}"),
        }
    }
    let span = end_s - score_from;
    let n = sh.count.load(Relaxed) - scored0.expect("scored span reached");
    println!("[INNER] mode=capacity delivered_mbit={:.3} offered={offered} not_taken={dropped}", n as f64 * PLEN as f64 * 8.0 / span / 1e6);
    Ok(())
}

/// T6's unresponsive feed: wiring, not control. `sent` counts what the device took; the conservation line is
/// the test's (sent = delivered to the peer + intake drops + channel-full drops).
async fn feed(cli: PeerConfig, stack: bool, sh: Arc<Shared>) -> anyhow::Result<()> {
    let mbit = env_f("SIM_FEED_MBIT", 20.0);
    let feed_s = env_f("SIM_FEED_S", 3.0);
    let drain_s = env_f("SIM_FEED_DRAIN_S", 15.0);
    let (tun, sf, mem) = if stack {
        let (t, f, m) = TunInterface::memory_stack(1500);
        (t, Some(f), m)
    } else {
        let (t, m) = TunInterface::memory(1500);
        (t, None, m)
    };
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(cli, tun));
    let rate = mbit * 1e6 / 8.0 / PLEN as f64; // packets/s
    tokio::time::sleep(WARMUP).await;
    let t0 = Instant::now();
    let (mut offered, mut taken) = (0u64, 0u64);
    while t0.elapsed().as_secs_f64() < feed_s + drain_s {
        let t = t0.elapsed().as_secs_f64();
        if t < feed_s {
            let owed = ((t * rate) as u64).saturating_sub(offered);
            for _ in 0..owed {
                let pkt = packet(offered as u32, 0, 0, false);
                let ok = match &sf {
                    Some(f) => f.send(pkt),
                    None => mem.feed.try_send(pkt).is_ok(),
                };
                taken += ok as u64;
                offered += 1;
            }
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_millis(1)) => {}
            r = &mut engine => anyhow::bail!("client engine ended: {r:?}"),
        }
    }
    println!(
        "[FEED] mode={} offered={offered} taken={taken} chan_full={} delivered={}",
        if stack { "stack" } else { "blocking" },
        sf.as_ref().map_or(0, |f| f.chan_full()),
        sh.count.load(Relaxed)
    );
    Ok(())
}

/// CUBIC (RFC 9438), packets, ACK-clocked, per-packet ACKs with the sender's own stamp echoed.
struct Src {
    feed: StackFeed,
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
}

impl Src {
    fn new(feed: StackFeed, ect0: bool) -> Self {
        Src {
            feed,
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
        }
    }

    fn t_s(&self) -> f64 {
        (now_us() - self.t0_us) as f64 / 1e6
    }

    fn tx(&mut self, seq: u32) {
        let now = now_us();
        let tx = self.next_tx;
        self.next_tx += 1;
        self.feed.send(packet(seq, now, tx, self.ect0));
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
                None => self.send_new(),
            }
        }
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

    /// RTO on the oldest outstanding packet: cwnd 1, everything outstanding is lost.
    fn on_tick(&mut self) {
        let now = now_us();
        if let Some((_, &(_, t_tx))) = self.by_tx.first_key_value().filter(|_| self.bulk) {
            // The timer runs from the later of the oldest transmission and the last ack that made progress.
            if (now.saturating_sub(t_tx.max(self.last_ack_us))) as f64 / 1e6 > self.rto_s() {
                self.rtos += 1;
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
