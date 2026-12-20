//! The entrance limiter's flow stage (paper §6.9, ADR-0094, `docs/derivations/entrance-limiter-impl.md`):
//! RFC 8290 flow queueing (DRR++ over 1 024 salted-hash queues) with RFC 8289 CoDel per flow, at the kernel-TUN
//! intake's dequeue. Pure and I/O-free: time comes in as an argument. The rate stage is not here yet.
//!
//! ```text
//!   f      =  salted hash of (protocol, src, dst, sport, dport) into 1 024 queues; ports only for TCP and UDP
//!   serve:  DRR++ with quantum = the device MTU, new flows before old (RFC 8290 §4)
//!   I      =  the CoDel interval, ONE formula for every flow (no per-flow RTT, no fallback step):
//!               form a:  max(100 ms, R_t)         form b:  R_t + 100 ms          (test seam `ENTR_IVL=a|b`; default a)
//!             R_t = the tunnel's round trip, admission to end-to-end ack: the minimum over the last 16 rounds
//!             (undefined before the first round ends: then I = 100 ms in both forms)
//!   D      =  next_expected + received_above, read on every WindowAck (count of distinct seqs the peer holds);
//!             a round ends when D first covers a seq admitted after the round began (`RoundClock`)
//!   T      =  q(δ)·I + κ(δ)·R_t          q(δ) = (b(δ) + 1)/30   (store_cap::codel_setpoint_q, Section 6.1)
//!                                        κ(δ) = b(δ) − 1/2      (the standing share of the tunnel's round trip)
//!             (R_t undefined: the κ term is 0)
//!   CoDel(T, I) on each flow's head (RFC 8289 §5.5-5.6), sojourn from the reader's fd read, the byte rule per flow
//!   signal: CE if the packet is ECT(0), ECT(1) or CE (RFC 3168 §5); drop otherwise
//!   limit:  4 096 packets in all; on overflow drop from the head of the queue holding the most bytes (RFC 8290 §4.1)
//! ```
//!
//! Sources: 1 024 queues and the 4 096-packet limit are RFC 8290's defaults; 100 ms is RFC 8289 §4.4's interval;
//! 16 is §5.4's re-entry window; q and κ are the paper's. Nothing here reads a hint, δ or ρ: δ enters only as the
//! numbers `q` and `κ`, passed in. Kernel-TUN (`Stack`) sources only; the memory devices (`Blocking`) never reach it.
//!
//! The optional constant-rate shaper (a test seam, `ENTR_RATE_MBIT`, step 0 of the brief) gates the dequeue:
//! a packet of b bytes leaves at t >= t_next, t_next <- max(t_next, t - τ) + b/A, τ = max(MTU/A, L̂).

use bytes::{Bytes, BytesMut};
use std::collections::VecDeque;
use std::hash::Hasher;

pub(crate) const NQUEUES: usize = 1024;
pub(crate) const LIMIT_PKTS: usize = 4096;
/// RFC 8289 §5.4: a re-entry into the dropping state within `16 * INTERVAL` of the last one resumes the count.
const REENTRY_INTERVALS: u64 = 16;
/// RFC 8289 §4.4's default interval, µs.
const BASE_INTERVAL_US: u64 = 100_000;

/// How the CoDel interval is formed from R_t (one formula for every flow): A = max(100 ms, R_t), B = R_t + 100 ms.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum IvlForm {
    A,
    B,
}

/// `R_t` is `None` before the first round ends: both forms read 100 ms.
pub(crate) fn interval_us(form: IvlForm, r_t_us: Option<u64>) -> u64 {
    let r = r_t_us.unwrap_or(0);
    match form {
        IvlForm::A => r.max(BASE_INTERVAL_US),
        IvlForm::B => r + BASE_INTERVAL_US,
    }
}

/// Rounds kept for R_t's windowed minimum.
const ROUND_WINDOW: usize = 16;

/// The count-based round clock (gauge and R_t only). Per admitted source symbol (index = its seq) it keeps
/// `(admit time, inner bytes)`; D, the delivered count, retires them.
#[derive(Default)]
pub(crate) struct RoundClock {
    ring: VecDeque<(u64, u32)>,
    /// Seq index of `ring[0]`, and the count of symbols admitted.
    base: u64,
    admitted: u64,
    d: u64,
    /// The first seq admitted after the current round began, once there is one.
    mark: Option<u64>,
    began_admitted: u64,
    durations: VecDeque<u64>,
    pub rounds: u64,
    /// Inner IP bytes the delivered count has covered.
    pub d_bytes: u64,
    /// The per-round entrance-rate gauges (`[ERATE]`): diagnostics only, nothing reads them.
    g: RoundGauge,
}

/// One round's gauges (`docs/derivations`: the entrance-rate F1 note). S is Little's law on the tunnel:
/// `S = sum((t_D - t_adm) * b) / sum(b)` over the inner bytes the delivered counter D covered in the round, with
/// `t_adm` the admission of the byte's source symbol and `t_D` the read that counted it. `a` and `d` are the
/// bytes admitted and delivered over the round's duration.
#[derive(Default)]
struct RoundGauge {
    /// Set by the first `tick` (`RWM_DIAG`): until then no record is kept.
    on: bool,
    t_start: u64,
    adm_bytes: u64,
    adm_start: u64,
    d_start: u64,
    s_num: u128,
    s_bytes: u64,
    pending: Vec<RoundRec>,
}

/// A finished round: end time, duration, admitted and delivered bytes, S (µs, `-1` when no byte was covered).
#[derive(Clone, Copy)]
struct RoundRec {
    t_end: u64,
    dur: u64,
    a_bytes: u64,
    d_bytes: u64,
    s_us: i64,
}

impl RoundClock {
    /// A source symbol was admitted at `now`, framing `bytes` inner bytes since the last one.
    fn admit(&mut self, now: u64, bytes: u64) {
        self.ring.push_back((now, bytes.min(u32::MAX as u64) as u32));
        self.admitted += 1;
        self.g.adm_bytes += bytes;
        if self.g.t_start == 0 {
            self.g.t_start = now;
        }
    }

    /// D read at `now`. A lower reading than the last is ignored (D is monotone).
    fn delivered(&mut self, d: u64, now: u64) {
        let d = d.min(self.admitted);
        if d <= self.d {
            return;
        }
        // A round ends when D first covers the first seq admitted after the round began.
        if self.mark.is_none() && self.admitted > self.began_admitted {
            self.mark = Some(self.began_admitted);
        }
        let mut round_ended = false;
        if let Some(m) = self.mark {
            if d > m && m >= self.base {
                let admit_us = self.ring[(m - self.base) as usize].0;
                self.durations.push_back(now.saturating_sub(admit_us));
                if self.durations.len() > ROUND_WINDOW {
                    self.durations.pop_front();
                }
                self.rounds += 1;
                self.began_admitted = self.admitted;
                self.mark = None;
                round_ended = true;
            }
        }
        while self.base < d {
            if let Some((t, b)) = self.ring.pop_front() {
                self.d_bytes += b as u64;
                self.g.s_num += now.saturating_sub(t) as u128 * b as u128;
                self.g.s_bytes += b as u64;
            }
            self.base += 1;
        }
        self.d = d;
        if round_ended {
            self.close_round_gauge(now);
        }
    }

    /// The round ended at `now`: record its gauges (when a gauge ticks) and start the next.
    fn close_round_gauge(&mut self, now: u64) {
        let g = &mut self.g;
        if g.on && g.t_start != 0 && g.pending.len() < 4096 {
            let s_us = if g.s_bytes > 0 { (g.s_num / g.s_bytes as u128) as i64 } else { -1 };
            g.pending.push(RoundRec {
                t_end: now,
                dur: now.saturating_sub(g.t_start),
                a_bytes: g.adm_bytes - g.adm_start,
                d_bytes: self.d_bytes - g.d_start,
                s_us,
            });
        }
        g.t_start = now;
        g.adm_start = g.adm_bytes;
        g.d_start = self.d_bytes;
        g.s_num = 0;
        g.s_bytes = 0;
    }

    /// R_t: the minimum round duration over the last 16 rounds.
    pub(crate) fn r_t(&self) -> Option<u64> {
        self.durations.iter().copied().min()
    }
}

/// κ(δ) = b(δ) − 1/2 (paper §6.9, "The target"): the share of the tunnel's round trip R_t the flow may keep
/// standing above q·I. 0 at Realtime, 1/2 at Auto, 3/2 at Bulk; affine in b, as q is.
pub(crate) fn kappa_of_b(b: f64) -> f64 {
    b - raptorpath_math::SPAN_HORIZON_B_MIN
}

/// `T = q(δ)·I + κ(δ)·R_t`, µs. Before the first round (R_t `None`) the κ term is 0.
pub(crate) fn target_us(q: f64, kappa: f64, interval_us: u64, r_t_us: Option<u64>) -> u64 {
    (q * interval_us as f64 + kappa * r_t_us.unwrap_or(0) as f64).round() as u64
}

/// The live inputs, set by the engine once per iteration: `q = codel_setpoint_q(δ)`, `κ = kappa_of_b(b(δ))` and
/// `L̂` (µs).
#[derive(Clone, Copy, Debug)]
pub(crate) struct FlowInputs {
    pub q: f64,
    pub kappa: f64,
    pub lhat_us: u64,
}

/// What a dequeue gives.
#[derive(Debug)]
pub(crate) enum Deq {
    Pkt { pkt: Bytes, t_read: u64 },
    Empty,
    /// Packets wait, but the shaper admits the next at this time (µs).
    Wait(u64),
}

struct Item {
    pkt: Bytes,
    t_read: u64,
}

/// RFC 8289 §5.5-5.6 state of one flow.
#[derive(Default)]
struct Codel {
    first_above_us: u64,
    dropping: bool,
    drop_next_us: u64,
    count: u32,
    lastcount: u32,
    max_pkt: usize,
}

struct Decision {
    signal: bool,
    new_episode: bool,
    /// Sojourn above the target and the byte rule exempted it.
    nostarve: bool,
}

impl Codel {
    fn control_law(t: u64, ivl: u64, count: u32) -> u64 {
        t + (ivl as f64 / (count.max(1) as f64).sqrt()) as u64
    }

    /// The queue ran empty: RFC 8289 `dodequeue` sets `first_above_time = 0` and the dropping state ends.
    fn on_empty(&mut self) {
        self.first_above_us = 0;
        self.dropping = false;
    }

    /// One packet of `pkt_len` bytes that left at `now`, `sojourn` after the reader took it, `bytes_after` bytes
    /// of this flow still queued behind it. The RFC's inner `while` is the caller's loop after a drop.
    fn decide(&mut self, now: u64, sojourn: u64, pkt_len: usize, bytes_after: usize, target: u64, ivl: u64) -> Decision {
        self.max_pkt = self.max_pkt.max(pkt_len);
        let mut ok_to_drop = false;
        let above = sojourn > target;
        let starved = bytes_after <= self.max_pkt; // `bytes() <= maxpacket`: never signal the last packet's worth
        if !above || starved {
            self.first_above_us = 0;
        } else if self.first_above_us == 0 {
            self.first_above_us = now + ivl;
        } else if now >= self.first_above_us {
            ok_to_drop = true;
        }
        let mut d = Decision { signal: false, new_episode: false, nostarve: above && starved };
        if self.dropping {
            if !ok_to_drop {
                self.dropping = false;
            } else if now >= self.drop_next_us {
                self.count += 1;
                self.drop_next_us = Self::control_law(self.drop_next_us, ivl, self.count);
                d.signal = true;
            }
        } else if ok_to_drop {
            self.dropping = true;
            let delta = self.count.saturating_sub(self.lastcount);
            self.count = if delta > 1 && now.saturating_sub(self.drop_next_us) < REENTRY_INTERVALS * ivl { delta } else { 1 };
            self.drop_next_us = Self::control_law(now, ivl, self.count);
            self.lastcount = self.count;
            d.signal = true;
            d.new_episode = true;
        }
        d
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Where {
    Idle,
    New,
    Old,
}

struct FlowQ {
    items: VecDeque<Item>,
    bytes: usize,
    deficit: i64,
    at: Where,
    codel: Codel,
}

/// The constant-rate shaper (test seam): A in bytes/s. `probe`: admit at 1.125 x A during one round in eight.
struct Shaper {
    a_bps: f64,
    t_next_us: f64,
    probe: bool,
    /// Window gauge: bytes admitted while backlogged, the time the stage was backlogged, whether it ran empty.
    win_bytes: u64,
    win_backlog_us: u64,
    last_us: u64,
    emptied: bool,
    tau_bind: u64,
}

impl Shaper {
    fn new(mbit: f64, probe: bool) -> Self {
        Shaper { a_bps: mbit * 1e6 / 8.0, t_next_us: 0.0, probe, win_bytes: 0, win_backlog_us: 0, last_us: 0, emptied: false, tau_bind: 0 }
    }
}

#[derive(Default)]
struct Window {
    sparse: Vec<u32>,
    bulk: Vec<u32>,
}

/// The gauge's counters. Cumulative unless noted.
#[derive(Default)]
pub(crate) struct Stats {
    pub deq: u64,
    pub sparse_deq: u64,
    pub ovf: u64,
    pub sig: u64,
    pub mark: u64,
    pub drop: u64,
    pub ep: u64,
    pub nostarve: u64,
    /// Dequeues where form a's max picked R_t (R_t above the 100 ms base).
    pub ivl_rt: u64,
    /// Dequeues decided (the `ivl_rt` share's denominator).
    pub ivl_n: u64,
    pub wait: u64,
}

pub(crate) struct FlowStage {
    qs: Vec<FlowQ>,
    new_list: VecDeque<usize>,
    old_list: VecDeque<usize>,
    pkts: usize,
    bytes: usize,
    quantum: i64,
    salt: u64,
    form: IvlForm,
    inputs: Option<FlowInputs>,
    shaper: Option<Shaper>,
    clock: RoundClock,
    /// Test seam `ENTR_NO_SIGNAL=1`: CoDel runs but never marks or drops (separates the pacer from the law).
    no_signal: bool,
    /// Cumulative inner bytes dequeued, and the part not yet attributed to an admitted symbol.
    deq_bytes: u64,
    noted_bytes: u64,
    last_d_bytes: u64,
    mtu: u64,
    pub(crate) stats: Stats,
    win: Window,
    last_tick_us: u64,
    last_ivl_us: u64,
    last_tgt_us: u64,
}

/// The longest key: IPv6's protocol, two addresses and the ports.
const KEY_MAX: usize = 1 + 32 + 4;

/// A flow's hash input, on the stack.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) struct FlowKey {
    buf: [u8; KEY_MAX],
    n: usize,
}

impl FlowKey {
    fn push(&mut self, b: &[u8]) {
        self.buf[self.n..self.n + b.len()].copy_from_slice(b);
        self.n += b.len();
    }
}

impl std::ops::Deref for FlowKey {
    type Target = [u8];
    fn deref(&self) -> &[u8] {
        &self.buf[..self.n]
    }
}

/// Flow identity of an inner packet: the 5-tuple hash input (ports only for TCP and UDP, and only for an
/// unfragmented datagram: MF or a nonzero offset keys without them, so every fragment shares one key).
pub(crate) fn flow_key(p: &[u8]) -> FlowKey {
    let mut k = FlowKey { buf: [0; KEY_MAX], n: 0 };
    match p.first().map(|b| b >> 4) {
        Some(4) if p.len() >= 20 => {
            let ihl = (p[0] & 15) as usize * 4;
            let proto = p[9];
            k.push(&[proto]);
            k.push(&p[12..20]);
            let frag = u16::from_be_bytes([p[6], p[7]]) & 0x3fff;
            if (proto == 6 || proto == 17) && frag == 0 && ihl >= 20 && p.len() >= ihl + 4 {
                k.push(&p[ihl..ihl + 4]);
            }
        }
        Some(6) if p.len() >= 40 => {
            let proto = p[6];
            k.push(&[proto]);
            k.push(&p[8..40]);
            if (proto == 6 || proto == 17) && p.len() >= 44 {
                k.push(&p[40..44]);
            }
        }
        _ => {}
    }
    k
}

impl FlowStage {
    pub(crate) fn new(mtu: u16) -> Self {
        let mut s = FlowStage {
            qs: (0..NQUEUES).map(|_| FlowQ { items: VecDeque::new(), bytes: 0, deficit: 0, at: Where::Idle, codel: Codel::default() }).collect(),
            new_list: VecDeque::new(),
            old_list: VecDeque::new(),
            pkts: 0,
            bytes: 0,
            quantum: mtu.max(1) as i64,
            salt: new_salt(),
            form: IvlForm::A,
            inputs: None,
            shaper: None,
            clock: RoundClock::default(),
            no_signal: false,
            deq_bytes: 0,
            noted_bytes: 0,
            last_d_bytes: 0,
            mtu: mtu.max(1) as u64,
            stats: Stats::default(),
            win: Window::default(),
            last_tick_us: 0,
            last_ivl_us: 0,
            last_tgt_us: 0,
        };
        #[cfg(any(test, feature = "test-seams"))]
        s.apply_seams();
        s
    }

    /// The step-0 seams (`test-seams` only): `ENTR_IVL=a|b`, `ENTR_RATE_MBIT=<A>` (inner IP Mbit/s),
    /// `ENTR_RATE_SHAPE=probe` (1.125 x A for one round in eight). Each prints a witness line when set.
    #[cfg(any(test, feature = "test-seams"))]
    fn apply_seams(&mut self) {
        if let Ok(v) = std::env::var("ENTR_IVL") {
            self.form = match v.as_str() {
                "a" => IvlForm::A,
                "b" => IvlForm::B,
                other => panic!("ENTR_IVL={other}: a|b"),
            };
            crate::readout!("[ENTR] seam ENTR_IVL={v}");
        }
        if std::env::var("ENTR_NO_SIGNAL").as_deref() == Ok("1") {
            self.no_signal = true;
            crate::readout!("[ENTR] seam ENTR_NO_SIGNAL=1");
        }
        if let Some(mbit) = std::env::var("ENTR_RATE_MBIT").ok().and_then(|v| v.parse::<f64>().ok()) {
            let probe = std::env::var("ENTR_RATE_SHAPE").as_deref() == Ok("probe");
            self.shaper = Some(Shaper::new(mbit, probe));
            crate::readout!("[ENTR] seam ENTR_RATE_MBIT={mbit} shape={}", if probe { "probe" } else { "const" });
        }
    }

    #[cfg(test)]
    pub(crate) fn set_shaper_mbit(&mut self, mbit: f64) {
        self.shaper = Some(Shaper::new(mbit, false));
    }

    /// The configured admission rate A (inner IP Mbit/s), from the engine each iteration: the shaper is created
    /// on the first call and follows later ones (a per-path limit changes with the live paths).
    pub(crate) fn set_rate_mbit(&mut self, mbit: f64) {
        match &mut self.shaper {
            Some(sh) => sh.a_bps = mbit * 1e6 / 8.0,
            None => self.shaper = Some(Shaper::new(mbit, false)),
        }
    }

    pub(crate) fn set_inputs(&mut self, i: FlowInputs) {
        self.inputs = Some(i);
    }

    /// A source symbol was emitted: it frames the inner bytes dequeued since the previous one.
    pub(crate) fn note_admit(&mut self, now: u64) {
        let b = self.deq_bytes - self.noted_bytes;
        self.noted_bytes = self.deq_bytes;
        self.clock.admit(now, b);
    }

    /// The delivered counter D (max over WindowAcks), read at `now`.
    pub(crate) fn note_delivered(&mut self, d: u64, now: u64) {
        self.clock.delivered(d, now);
    }

    pub(crate) fn len(&self) -> usize {
        self.pkts
    }

    pub(crate) fn is_empty(&self) -> bool {
        self.pkts == 0
    }

    /// The pacer holds the next admission at `now`: whatever is queued cannot leave yet.
    /// `now` is read only under a rate (an unpaced stage never touches the clock).
    pub(crate) fn held(&self, now: impl FnOnce() -> u64) -> bool {
        self.shaper.as_ref().is_some_and(|sh| (now() as f64) < sh.t_next_us)
    }

    fn index(&self, pkt: &[u8]) -> usize {
        let mut h = std::collections::hash_map::DefaultHasher::new();
        h.write_u64(self.salt);
        h.write(&flow_key(pkt));
        (h.finish() % NQUEUES as u64) as usize
    }

    /// A packet the reader took from the kernel at `t_read`. Past the limit the head of the fattest queue goes.
    pub(crate) fn enqueue(&mut self, pkt: Bytes, t_read: u64) {
        let i = self.index(&pkt);
        let len = pkt.len();
        let q = &mut self.qs[i];
        if q.at == Where::Idle {
            q.deficit = self.quantum;
            q.at = Where::New;
            self.new_list.push_back(i);
        }
        q.items.push_back(Item { pkt, t_read });
        q.bytes += len;
        self.pkts += 1;
        self.bytes += len;
        if self.pkts > LIMIT_PKTS {
            let fat = (0..NQUEUES).max_by_key(|&j| self.qs[j].bytes).unwrap();
            if let Some(it) = self.qs[fat].items.pop_front() {
                self.qs[fat].bytes -= it.pkt.len();
                self.pkts -= 1;
                self.bytes -= it.pkt.len();
                self.stats.ovf += 1;
            }
        }
    }

    /// RFC 8290 §4.2 `dequeue()` with CoDel per flow, gated by the shaper when there is one.
    pub(crate) fn dequeue(&mut self, now: u64) -> Deq {
        if self.pkts == 0 {
            if let Some(sh) = &mut self.shaper {
                sh.emptied = true;
                sh.last_us = 0;
            }
            return Deq::Empty;
        }
        if let Some(sh) = &mut self.shaper {
            // Backlog time for the pacer gauge: the stage held packets over [last, now].
            if sh.last_us != 0 {
                sh.win_backlog_us += now.saturating_sub(sh.last_us);
            }
            sh.last_us = now;
            if (now as f64) < sh.t_next_us {
                self.stats.wait += 1;
                return Deq::Wait(sh.t_next_us.ceil() as u64);
            }
        }
        loop {
            let (i, from_new) = match (self.new_list.front(), self.old_list.front()) {
                (Some(&i), _) => (i, true),
                (None, Some(&i)) => (i, false),
                (None, None) => return Deq::Empty,
            };
            if self.qs[i].deficit <= 0 {
                self.qs[i].deficit += self.quantum;
                if from_new {
                    self.new_list.pop_front();
                } else {
                    self.old_list.pop_front();
                }
                self.qs[i].at = Where::Old;
                self.old_list.push_back(i);
                continue;
            }
            match self.codel_dequeue(i, now) {
                Some(it) => {
                    let len = it.pkt.len();
                    self.qs[i].deficit -= len as i64;
                    self.account(from_new, now, it.t_read);
                    self.deq_bytes += len as u64;
                    if let Some(sh) = &mut self.shaper {
                        let probing = sh.probe && self.clock.rounds % 8 == 7;
                        let a = sh.a_bps * if probing { 1.125 } else { 1.0 };
                        // tau bounds idle credit and repaid lateness alike: the producer pulls at most one loop
                        // latency L̂ late (L̂ holds its timer terms, each floored at the 1 ms tick).
                        let tau = (self.mtu as f64 * 1e6 / a).max(self.inputs.map_or(0.0, |x| x.lhat_us as f64));
                        sh.tau_bind += (now as f64 - tau > sh.t_next_us) as u64;
                        sh.t_next_us = sh.t_next_us.max(now as f64 - tau) + len as f64 * 1e6 / a;
                        sh.win_bytes += len as u64;
                    }
                    return Deq::Pkt { pkt: it.pkt, t_read: it.t_read };
                }
                None => {
                    if from_new && !self.old_list.is_empty() {
                        self.new_list.pop_front();
                        self.qs[i].at = Where::Old;
                        self.old_list.push_back(i);
                    } else {
                        if from_new {
                            self.new_list.pop_front();
                        } else {
                            self.old_list.pop_front();
                        }
                        self.qs[i].at = Where::Idle;
                    }
                }
            }
        }
    }

    fn account(&mut self, from_new: bool, now: u64, t_read: u64) {
        let soj = now.saturating_sub(t_read).min(u32::MAX as u64) as u32;
        self.stats.deq += 1;
        if from_new {
            self.stats.sparse_deq += 1;
        }
        // The windows feed the `[ENTR]` line only; until `tick` has run (it runs under `RWM_DIAG` alone) nothing
        // reads them, and nothing may pile up.
        if self.last_tick_us != 0 {
            if from_new {
                self.win.sparse.push(soj);
            } else {
                self.win.bulk.push(soj);
            }
        }
    }

    /// RFC 8289 `dequeue()` on flow `i`: heads that the law signals are marked (returned) or dropped (the next
    /// head is taken). None when the flow ran empty.
    fn codel_dequeue(&mut self, i: usize, now: u64) -> Option<Item> {
        let Some(inp) = self.inputs else {
            // No inputs yet (before the engine's first iteration): no law, no signal.
            let q = &mut self.qs[i];
            let it = q.items.pop_front()?;
            q.bytes -= it.pkt.len();
            self.pkts -= 1;
            self.bytes -= it.pkt.len();
            return Some(it);
        };
        let r_t = self.clock.r_t();
        let (ivl, tgt) = self.interval_and_target(inp);
        self.last_ivl_us = ivl;
        self.last_tgt_us = tgt;
        self.stats.ivl_n += 1;
        self.stats.ivl_rt += r_t.is_some_and(|r| r > BASE_INTERVAL_US) as u64;
        loop {
            let q = &mut self.qs[i];
            let Some(it) = q.items.pop_front() else {
                q.codel.on_empty();
                return None;
            };
            let len = it.pkt.len();
            q.bytes -= len;
            self.pkts -= 1;
            self.bytes -= len;
            let d = q.codel.decide(now, now.saturating_sub(it.t_read), len, q.bytes, tgt, ivl);
            self.stats.nostarve += d.nostarve as u64;
            self.stats.ep += d.new_episode as u64;
            if !d.signal || self.no_signal {
                return Some(it);
            }
            self.stats.sig += 1;
            match mark_or_drop(it.pkt) {
                Some(p) => {
                    self.stats.mark += 1;
                    return Some(Item { pkt: p, t_read: it.t_read });
                }
                None => self.stats.drop += 1,
            }
        }
    }

    /// (I, T) in µs, as the next dequeue uses them.
    fn interval_and_target(&self, inp: FlowInputs) -> (u64, u64) {
        let r_t = self.clock.r_t();
        let ivl = interval_us(self.form, r_t);
        (ivl, target_us(inp.q, inp.kappa, ivl, r_t))
    }

    /// The target T the next dequeue uses (µs); none before the engine's first inputs.
    pub(crate) fn target_now_us(&self) -> Option<u64> {
        self.inputs.map(|i| self.interval_and_target(i).1)
    }

    /// Flows in the dropping state, and the active queues.
    fn flow_counts(&self) -> (usize, usize) {
        let act = self.qs.iter().filter(|q| q.at != Where::Idle).count();
        let drp = self.qs.iter().filter(|q| q.codel.dropping).count();
        (act, drp)
    }

    /// The `[ERATE]` lines: one per round ended since the last call (under `RWM_DIAG`). Gauge only.
    /// `drained` = the round admitted at most ¾ of what it delivered (a <= 3/4 d, the L5 drain's gain); `w` =
    /// clamp(4(1 - a/d), 0, 1). `kappa`/`rt_ms` locate the round (R_t is the windowed minimum round time).
    pub(crate) fn erate_lines(&mut self) -> Vec<String> {
        let rt_ms = self.clock.r_t().map_or(-1.0, |r| r as f64 / 1e3);
        let tgt_ms = self.last_tgt_us as f64 / 1e3;
        let shaped = self.shaper.is_some() as u8;
        std::mem::take(&mut self.clock.g.pending)
            .into_iter()
            .map(|r| {
                let dur = r.dur.max(1) as f64;
                let (a, d) = (r.a_bytes as f64 * 8.0 / dur, r.d_bytes as f64 * 8.0 / dur);
                let w = if d > 0.0 { (4.0 * (1.0 - a / d)).clamp(0.0, 1.0) } else { 0.0 };
                let drained = (d > 0.0 && a <= 0.75 * d) as u8;
                format!(
                    "[ERATE] t={:.3}s dur_ms={:.2} a_mbit={a:.3} d_mbit={d:.3} s_ms={:.3} w={w:.3} drained={drained} rt_ms={rt_ms:.1} tgt_ms={tgt_ms:.1} shaped={shaped}",
                    r.t_end as f64 / 1e6,
                    dur / 1e3,
                    r.s_us as f64 / 1e3,
                )
            })
            .collect()
    }

    /// The `[ENTR]` line, once per second (`chan_full`, `ring_drop` and `rd_batch` are the device's, passed in).
    pub(crate) fn tick(&mut self, now_us: u64, chan_full: u64, ring_drop: &str) -> Option<String> {
        if self.last_tick_us == 0 {
            self.last_tick_us = now_us;
            self.clock.g.on = true;
            return None;
        }
        if now_us.saturating_sub(self.last_tick_us) < 1_000_000 {
            return None;
        }
        let dt_us = now_us - self.last_tick_us;
        self.last_tick_us = now_us;
        let (act, drp) = self.flow_counts();
        let q = |v: &mut Vec<u32>, p: f64| -> u32 {
            v.sort_unstable();
            if v.is_empty() { 0 } else { v[((v.len() as f64 * p).ceil() as usize).clamp(1, v.len()) - 1] }
        };
        let d_mbit = (self.clock.d_bytes - self.last_d_bytes) as f64 * 8.0 / 1e6;
        self.last_d_bytes = self.clock.d_bytes;
        let rt_ms = self.clock.r_t().map_or(-1.0, |r| r as f64 / 1e3);
        let seam = match &mut self.shaper {
            Some(sh) => {
                // Achieved over the backlogged time of the window; only meaningful when it never ran empty.
                let ach = sh.win_bytes as f64 * 8.0 / dt_us.max(1) as f64;
                let r = format!("seam_mbit={:.3} achieved_mbit={:.3} backlogged={} tau_bind={}", sh.a_bps * 8.0 / 1e6, ach, (!sh.emptied) as u8, sh.tau_bind);
                sh.win_bytes = 0;
                sh.win_backlog_us = 0;
                sh.emptied = false;
                r
            }
            None => "seam_mbit=0 achieved_mbit=0 backlogged=0 tau_bind=0".to_string(),
        };
        let s = &self.stats;
        let ivl_rt_share = if s.ivl_n > 0 { s.ivl_rt as f64 / s.ivl_n as f64 } else { 0.0 };
        let line = format!(
            "[ENTR] t={:.1}s flows={act} sparse={} ovf={} dropping={drp} sig={} mark={} drop={} ep={} nostarve={} ivl_us={} ivl_rt={:.3} tgt_us={} soj_sparse_p50_us={} soj_sparse_p99_us={} soj_bulk_p50_us={} soj_bulk_p99_us={} d_mbit={:.3} rt_ms={:.1} rounds={} {seam} deq={} wait={} chan_full={chan_full} ring_drop={ring_drop} rd_batch=na",
            now_us as f64 / 1e6,
            s.sparse_deq,
            s.ovf,
            s.sig,
            s.mark,
            s.drop,
            s.ep,
            s.nostarve,
            self.last_ivl_us,
            ivl_rt_share,
            self.last_tgt_us,
            q(&mut self.win.sparse, 0.5),
            q(&mut self.win.sparse, 0.99),
            q(&mut self.win.bulk, 0.5),
            q(&mut self.win.bulk, 0.99),
            d_mbit,
            rt_ms,
            self.clock.rounds,
            s.deq,
            s.wait,
        );
        self.win = Window::default();
        Some(line)
    }
}

/// The hash salt. A sim build draws a fixed one (the sim's runs stay reproducible and the engine's RNG stream
/// is untouched); a release build takes the standard library's per-process random keys.
fn new_salt() -> u64 {
    #[cfg(feature = "sim")]
    {
        0x9e37_79b9_7f4a_7c15
    }
    #[cfg(not(feature = "sim"))]
    {
        use std::hash::BuildHasher;
        std::collections::hash_map::RandomState::new().hash_one(0u8)
    }
}

/// The signal on one packet: `Some(packet with CE)` for ECT(0), ECT(1) or CE (a CE packet is returned
/// unchanged), `None` (drop) for Not-ECT and for anything `looks_like_ip` rejects.
pub(crate) fn mark_or_drop(pkt: Bytes) -> Option<Bytes> {
    if !super::looks_like_ip(&pkt) {
        return None;
    }
    if pkt[0] >> 4 == 4 {
        match pkt[1] & 0x03 {
            0b00 => None,
            0b11 => Some(pkt),
            _ => {
                let mut b = BytesMut::from(&pkt[..]);
                let old = u16::from_be_bytes([b[0], b[1]]);
                b[1] |= 0x03;
                let new = u16::from_be_bytes([b[0], b[1]]);
                // RFC 1624 eqn 3: HC' = ~(~HC + ~m + m')
                let hc = u16::from_be_bytes([b[10], b[11]]);
                let mut sum = (!hc) as u32 + (!old) as u32 + new as u32;
                while sum > 0xffff {
                    sum = (sum & 0xffff) + (sum >> 16);
                }
                b[10..12].copy_from_slice(&(!(sum as u16)).to_be_bytes());
                Some(b.freeze())
            }
        }
    } else {
        // IPv6: the traffic class's low 2 bits are bits 5-4 of byte 1.
        match (pkt[1] & 0x30) >> 4 {
            0b00 => None,
            0b11 => Some(pkt),
            _ => {
                let mut b = BytesMut::from(&pkt[..]);
                b[1] |= 0x30;
                Some(b.freeze())
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn v4(proto: u8, src: [u8; 4], dst: [u8; 4], sport: u16, dport: u16, len: usize, tos: u8) -> Bytes {
        let mut p = vec![0u8; len];
        p[0] = 0x45;
        p[1] = tos;
        p[2..4].copy_from_slice(&(len as u16).to_be_bytes());
        p[8] = 64;
        p[9] = proto;
        p[12..16].copy_from_slice(&src);
        p[16..20].copy_from_slice(&dst);
        p[20..22].copy_from_slice(&sport.to_be_bytes());
        p[22..24].copy_from_slice(&dport.to_be_bytes());
        let mut sum: u32 = p[..20].chunks(2).map(|c| u16::from_be_bytes([c[0], c[1]]) as u32).sum();
        while sum > 0xffff {
            sum = (sum & 0xffff) + (sum >> 16);
        }
        p[10..12].copy_from_slice(&(!(sum as u16)).to_be_bytes());
        p.into()
    }

    fn tcp(sport: u16, len: usize, tos: u8) -> Bytes {
        v4(6, [10, 0, 0, 1], [10, 0, 0, 2], sport, 80, len, tos)
    }

    fn csum_ok(p: &[u8]) -> bool {
        let mut sum: u32 = p[..20].chunks(2).map(|c| u16::from_be_bytes([c[0], c[1]]) as u32).sum();
        while sum > 0xffff {
            sum = (sum & 0xffff) + (sum >> 16);
        }
        sum == 0xffff
    }

    fn inputs(r_t: u64) -> FlowInputs {
        let _ = r_t; FlowInputs { q: 0.05, kappa: 0.0, lhat_us: 0 }
    }

    /// The tests' flow stage, with a fixed salt. The engine's salt is per process, so two given flows share a
    /// queue on 1 run in `NQUEUES` = 1 024, and every test that needs two flows apart then fails (two of them
    /// did, 1 in 30, in the 12-18 nightly repeat). Fixed, which flows share a queue is the same on every run, and
    /// [`apart`] checks the premise instead of assuming it.
    fn stage() -> FlowStage {
        let mut s = FlowStage::new(1500);
        s.salt = 0x9e37_79b9_7f4a_7c15;
        s
    }

    /// The premise of a test about two flows: they hash to different queues.
    fn apart(s: &FlowStage, a: &[u8], b: &[u8]) {
        assert_ne!(s.index(a), s.index(b), "the test's two flows share a queue under this salt");
    }

    fn pkt_of(d: Deq) -> Bytes {
        match d {
            Deq::Pkt { pkt, .. } => pkt,
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn hashing_uses_ports_for_tcp_and_udp_only() {
        let s = stage();
        assert_eq!(s.index(&tcp(1000, 100, 0)), s.index(&tcp(1000, 900, 0)));
        assert_ne!(flow_key(&tcp(1000, 100, 0)), flow_key(&tcp(1001, 100, 0)));
        // ICMP (proto 1): (proto, src, dst) only; the bytes where ports would be do not matter.
        let a = v4(1, [10, 0, 0, 1], [10, 0, 0, 2], 7, 8, 64, 0);
        let b = v4(1, [10, 0, 0, 1], [10, 0, 0, 2], 9, 10, 64, 0);
        assert_eq!(flow_key(&a), flow_key(&b));
        assert_eq!(s.index(&a), s.index(&b));
        assert_ne!(flow_key(&v4(17, [10, 0, 0, 1], [10, 0, 0, 2], 7, 8, 64, 0)), flow_key(&v4(17, [10, 0, 0, 1], [10, 0, 0, 2], 7, 9, 64, 0)));
        // IPv6.
        let mut p6 = vec![0u8; 80];
        p6[0] = 0x60;
        p6[6] = 6;
        p6[8..24].copy_from_slice(&[1; 16]);
        p6[24..40].copy_from_slice(&[2; 16]);
        p6[40..44].copy_from_slice(&[0, 80, 1, 187]);
        let k = flow_key(&p6);
        assert_eq!(k.len(), 1 + 32 + 4);
        p6[40] = 1;
        assert_ne!(flow_key(&p6), k);
    }

    /// RFC 8290 §4.2: a new sparse flow is served before an old backlogged one.
    #[test]
    fn a_new_sparse_flow_is_served_before_the_backlog() {
        let mut s = stage();
        apart(&s, &tcp(1000, 1000, 0), &tcp(2000, 100, 0));
        s.set_inputs(inputs(0));
        for _ in 0..10 {
            s.enqueue(tcp(1000, 1000, 0), 0);
        }
        // The bulk flow spends its first quantum (1500 B: two packets, the third finds the deficit gone), so it
        // is on the old list from here on.
        for _ in 0..3 {
            let first = pkt_of(s.dequeue(1));
            assert_eq!(&first[20..22], &1000u16.to_be_bytes());
        }
        s.enqueue(tcp(2000, 100, 0), 2);
        let next = pkt_of(s.dequeue(3));
        assert_eq!(&next[20..22], &2000u16.to_be_bytes(), "the sparse flow goes first");
        // Then DRR: quantum 1500 bytes lets the bulk flow send 2 packets of 1000 per 3 visits; all 9 leave.
        let mut n = 0;
        while let Deq::Pkt { .. } = s.dequeue(4) {
            n += 1;
        }
        assert_eq!(n, 7);
        assert!(s.is_empty());
    }

    #[test]
    fn drr_shares_bytes_between_backlogged_flows() {
        let mut s = stage();
        apart(&s, &tcp(1, 1500, 0), &tcp(2, 300, 0));
        s.set_inputs(inputs(0));
        for _ in 0..300 {
            s.enqueue(tcp(1, 1500, 0), 0);
            s.enqueue(tcp(2, 300, 0), 0);
        }
        let (mut a, mut b) = (0usize, 0usize);
        for _ in 0..240 {
            let p = pkt_of(s.dequeue(1));
            if p[21] == 1 { a += p.len() } else { b += p.len() }
        }
        let r = a as f64 / b as f64;
        assert!((0.9..1.1).contains(&r), "byte share {a}/{b}");
    }

    #[test]
    fn overflow_drops_from_the_head_of_the_fattest_queue() {
        let mut s = stage();
        apart(&s, &tcp(1, 1000, 0), &tcp(2, 100, 0));
        for _ in 0..LIMIT_PKTS - 1 {
            s.enqueue(tcp(1, 1000, 0), 0);
        }
        s.enqueue(tcp(2, 100, 0), 0);
        assert_eq!(s.len(), LIMIT_PKTS);
        assert_eq!(s.stats.ovf, 0);
        s.enqueue(tcp(2, 100, 0), 0);
        assert_eq!(s.len(), LIMIT_PKTS);
        assert_eq!(s.stats.ovf, 1);
        // The small flow lost nothing: both its packets are queued.
        let fat = s.index(&tcp(1, 1000, 0));
        let small = s.index(&tcp(2, 100, 0));
        assert_eq!(s.qs[small].items.len(), 2);
        assert_eq!(s.qs[fat].items.len(), LIMIT_PKTS - 2);
    }

    /// RFC 8289's schedule on a scripted sojourn: first signal one interval after the first above-target packet,
    /// then interval/sqrt(count); the 16-interval re-entry resumes the count.
    #[test]
    fn codel_follows_the_rfc_schedule() {
        let (tgt, ivl) = (5_000u64, 100_000u64);
        let mut c = Codel::default();
        let mut sig = vec![];
        let mut t = 0u64;
        while t <= 400_000 {
            if c.decide(t, 20_000, 1000, 50_000, tgt, ivl).signal {
                sig.push(t);
            }
            t += 1_000;
        }
        // first_above = 0 + 100 ms, first signal at 100 ms (count 1), then +100/sqrt(1)... per control_law(now, 1).
        assert_eq!(sig[0], 100_000);
        assert_eq!(sig[1], 200_000);
        assert_eq!(sig[2], 200_000 + (100_000.0 / 2f64.sqrt()) as u64 + 1_000 - ((100_000.0 / 2f64.sqrt()) as u64 % 1_000));
        // Leaving the dropping state and re-entering within 16 intervals resumes the count (> 1).
        let mut c = Codel::default();
        for k in 0..400 {
            c.decide(k * 1_000, 20_000, 1000, 50_000, tgt, ivl);
        }
        let count_before = c.count;
        assert!(count_before >= 3);
        c.decide(400_000, 1_000, 1000, 50_000, tgt, ivl); // below target: leaves
        assert!(!c.dropping);
        for k in 401..700 {
            c.decide(k * 1_000, 20_000, 1000, 50_000, tgt, ivl);
        }
        assert!(c.dropping && c.count > 1, "the count resumes: {}", c.count);
    }

    #[test]
    fn the_byte_rule_is_per_flow() {
        let (tgt, ivl) = (5_000u64, 100_000u64);
        let mut c = Codel::default();
        // Above target for far longer than an interval, but this flow has only one packet's worth queued.
        for k in 0..500 {
            assert!(!c.decide(k * 1_000, 50_000, 1000, 1000, tgt, ivl).signal);
        }
        assert!(!c.dropping);
        // The same sojourn with a standing backlog of the flow signals.
        assert!((0..500).any(|k| c.decide(500_000 + k * 1_000, 50_000, 1000, 10_000, tgt, ivl).signal));
    }

    #[test]
    fn a_standing_flow_is_signalled_and_a_sparse_one_beside_it_is_not() {
        let mut s = stage();
        apart(&s, &tcp(1, 1000, 0b10), &tcp(9, 100, 0b10));
        s.set_inputs(inputs(0));
        // Bulk: 200 ect(0) packets stamped long ago, drained slowly.
        for _ in 0..400 {
            s.enqueue(tcp(1, 1000, 0b10), 0);
        }
        let mut marks = 0;
        let mut t = 200_000u64;
        for k in 0..100 {
            s.enqueue(tcp(9, 100, 0b10), t); // the sparse flow, one packet at a time
            let mut got_sparse = false;
            for _ in 0..3 {
                if let Deq::Pkt { pkt, t_read } = s.dequeue(t) {
                    if pkt[21] == 9 {
                        got_sparse = true;
                        assert_eq!(t_read, t);
                        assert_eq!(pkt[1] & 3, 0b10, "the sparse flow is never marked");
                    } else if pkt[1] & 3 == 3 {
                        marks += 1;
                    }
                }
            }
            assert!(got_sparse, "round {k}");
            t += 20_000;
        }
        assert!(marks > 0 && s.stats.mark as usize >= marks);
        assert!(s.stats.sparse_deq >= 95, "the sparse flow is served from the new list: {}", s.stats.sparse_deq);
    }

    #[test]
    fn ce_marking_keeps_the_checksum_and_not_ect_is_dropped() {
        let p = tcp(1, 100, 0b10);
        let m = mark_or_drop(p.clone()).unwrap();
        assert_eq!(m[1] & 3, 3);
        assert!(csum_ok(&m), "RFC 1624 incremental checksum");
        let p = tcp(1, 100, 0b01);
        assert!(csum_ok(&mark_or_drop(p).unwrap()));
        let ce = tcp(1, 100, 0b11);
        assert_eq!(mark_or_drop(ce.clone()).unwrap(), ce);
        assert!(mark_or_drop(tcp(1, 100, 0)).is_none());
        let mut p6 = vec![0u8; 60];
        p6[0] = 0x60;
        p6[1] = 0x02 << 4; // ECT(0) in the traffic class's low bits
        let m = mark_or_drop(p6.clone().into()).unwrap();
        assert_eq!(m[1] & 0x30, 0x30);
        p6[1] = 0;
        assert!(mark_or_drop(p6.into()).is_none());
    }

    /// Underload is identity: one flow with no standing queue leaves in order, unchanged, with no signal.
    #[test]
    fn underload_is_identity() {
        let mut s = stage();
        s.set_inputs(inputs(80_000));
        let sent: Vec<Bytes> = (0..500u32).map(|i| tcp(1, 200 + (i as usize % 7) * 100, 0b10)).collect();
        let mut t = 0;
        let mut out = vec![];
        for p in &sent {
            s.enqueue(p.clone(), t);
            t += 1_000;
            out.push(pkt_of(s.dequeue(t)));
        }
        assert_eq!(out, sent);
        assert_eq!((s.stats.sig, s.stats.ovf), (0, 0));
    }

    #[test]
    fn the_interval_forms_and_the_target() {
        assert_eq!(interval_us(IvlForm::A, None), 100_000);
        assert_eq!(interval_us(IvlForm::B, None), 100_000);
        for (r_t, a, b) in [(50_000u64, 100_000, 150_000), (150_000, 150_000, 250_000)] {
            assert_eq!(interval_us(IvlForm::A, Some(r_t)), a);
            assert_eq!(interval_us(IvlForm::B, Some(r_t)), b);
        }
        // T = q(δ)·I at the presets' q = (b + 1)/30: 0.0500, 0.0667, 0.1000.
        assert_eq!(target_us(0.05, 0.0, 100_000, None), 5_000);
        assert_eq!(target_us(2.0 / 30.0, 0.0, 150_000, Some(150_000)), 10_000);
        assert_eq!(target_us(0.1, 0.0, 250_000, Some(150_000)), 25_000);
    }

    /// U11: T is q's own law: continuous and monotone in δ, at every preset and ±2 % around it.
    #[test]
    fn the_target_is_continuous_in_delta() {
        use crate::net::{codel_setpoint_q, delta_budget_b_of};
        use crate::scheduler::hint_delta_price;
        use crate::control::fec_rate::ProtocolHint as H;
        for h in [H::Realtime, H::Auto, H::Bulk] {
            let b0 = delta_budget_b_of(hint_delta_price(h));
            let at = |x: f64| target_us(codel_setpoint_q(x), 0.0, 100_000, None) as f64;
            let (lo, mid, hi) = (at(b0 * 0.98), at(b0), at(b0 * 1.02));
            assert!(lo <= mid && mid <= hi, "monotone at {h:?}");
            assert!((hi - lo) / mid < 0.05, "continuous at {h:?}: {lo} {mid} {hi}");
        }
    }

    /// T = q(δ)·I + κ(δ)·R_t at the three presets, absolute (paper §6.9, "The target"): with R_t = 50 ms
    /// (I = 100 ms) Realtime 5, Auto 6.67 + 25, Bulk 10 + 75 ms; with R_t = 150 ms (I = 150 ms) 7.5, 10 + 75,
    /// 15 + 225 ms. Before the first round (R_t none) T = q·100 ms.
    #[test]
    fn the_target_is_q_times_i_plus_kappa_times_r_t_at_the_presets() {
        use crate::control::fec_rate::ProtocolHint as H;
        use crate::net::{codel_setpoint_q, delta_budget_b_of};
        use crate::scheduler::hint_delta_price;
        let at = |h: H, r_t: Option<u64>| {
            let b = delta_budget_b_of(hint_delta_price(h));
            target_us(codel_setpoint_q(b), kappa_of_b(b), interval_us(IvlForm::A, r_t), r_t)
        };
        assert_eq!(kappa_of_b(delta_budget_b_of(hint_delta_price(H::Realtime))), 0.0);
        assert_eq!(kappa_of_b(delta_budget_b_of(hint_delta_price(H::Auto))), 0.5);
        assert_eq!(kappa_of_b(delta_budget_b_of(hint_delta_price(H::Bulk))), 1.5);
        for (h, t50, t150, none) in [(H::Realtime, 5_000, 7_500, 5_000), (H::Auto, 31_667, 85_000, 6_667), (H::Bulk, 85_000, 240_000, 10_000)] {
            assert_eq!(at(h, Some(50_000)), t50, "{h:?} at R_t = 50 ms");
            assert_eq!(at(h, Some(150_000)), t150, "{h:?} at R_t = 150 ms");
            assert_eq!(at(h, None), none, "{h:?} before the first round");
        }
    }

    /// T(δ) is continuous and monotone through every preset (±2 % in δ), at an R_t below and above 100 ms.
    #[test]
    fn the_target_is_continuous_and_monotone_in_delta_with_the_kappa_term() {
        use crate::control::fec_rate::ProtocolHint as H;
        use crate::net::{codel_setpoint_q, delta_budget_b_of};
        use crate::scheduler::hint_delta_price;
        for r_t in [50_000u64, 150_000] {
            let at = |d: f64| {
                let b = delta_budget_b_of(d);
                target_us(codel_setpoint_q(b), kappa_of_b(b), interval_us(IvlForm::A, Some(r_t)), Some(r_t)) as f64
            };
            for h in [H::Realtime, H::Auto, H::Bulk] {
                let d0 = hint_delta_price(h);
                let (lo, mid, hi) = (at(d0 * 1.02), at(d0), at(d0 * 0.98)); // T falls as the delay price rises
                assert!(lo <= mid && mid <= hi, "monotone at {h:?}, R_t {r_t}: {lo} {mid} {hi}");
                assert!((hi - lo) / mid < 0.05, "continuous at {h:?}, R_t {r_t}: {lo} {mid} {hi}");
            }
        }
    }

    /// Agreement with the paper's expression (§6.9, "The target"), transcribed in its own symbols, over δ from
    /// beyond Realtime to beyond Bulk and R_t from 20 to 300 ms: equal to the µs rounding.
    #[test]
    fn the_target_agrees_with_the_published_formula() {
        use crate::net::{codel_setpoint_q, delta_budget_b_of};
        fn published(b: f64, r_t_s: f64) -> f64 {
            let q = (b + 1.0) / 30.0;
            let i = r_t_s.max(0.100);
            q * i + (b - 0.5) * r_t_s
        }
        for d in [100.0, 50.0, 10.0, 2.0, 0.5, 0.1, 0.02, 0.005, 0.001] {
            for r_t in [20_000u64, 45_000, 90_000, 100_000, 150_000, 300_000] {
                let b = delta_budget_b_of(d);
                let got = target_us(codel_setpoint_q(b), kappa_of_b(b), interval_us(IvlForm::A, Some(r_t)), Some(r_t)) as f64;
                let want = published(b, r_t as f64 / 1e6) * 1e6;
                assert!((got - want).abs() <= 0.5 + 1e-6, "δ {d}, R_t {r_t}: {got} vs {want}");
            }
        }
    }

    /// The per-round gauges: S is the byte-weighted admission-to-count time, a and d are bytes over the round.
    #[test]
    fn the_round_gauge_reads_sojourn_admitted_and_delivered_bytes() {
        let mut c = RoundClock::default();
        c.g.on = true;
        // Seq 0 (100 B) admitted at 10 ms, seq 1 (300 B) at 20 ms; D covers both at 60 ms: round 1 ends.
        c.admit(10_000, 100);
        c.admit(20_000, 300);
        c.delivered(2, 60_000);
        assert_eq!(c.g.pending.len(), 1);
        let r = c.g.pending[0];
        // S = (50 ms * 100 + 40 ms * 300) / 400 = 42.5 ms; the round ran from the first admission (10 ms) to 60 ms.
        assert_eq!((r.s_us, r.dur, r.a_bytes, r.d_bytes), (42_500, 50_000, 400, 400));
        // With the gauge off nothing is kept.
        let mut c = RoundClock::default();
        c.admit(0, 100);
        c.delivered(1, 10_000);
        assert!(c.g.pending.is_empty() && c.rounds == 1);
    }

    /// U12: D drives rounds, R_t is the minimum over the last 16, a lower D is ignored, bytes are summed.
    #[test]
    fn the_round_clock_counts_rounds_and_keeps_a_16_round_window() {
        let mut c = RoundClock::default();
        // Round 1: seq 0..3 admitted at t=0, 1ms, 2ms (100 bytes each). D=1 covers seq 0 at t=50 ms.
        for i in 0..3u64 {
            c.admit(i * 1_000, 100);
        }
        c.delivered(1, 50_000);
        assert_eq!((c.rounds, c.r_t()), (1, Some(50_000)));
        assert_eq!(c.d_bytes, 100);
        // A lower reading is ignored.
        c.delivered(0, 60_000);
        assert_eq!(c.d_bytes, 100);
        // The next round's mark is the first seq admitted after round 1 ended: seq 3.
        c.admit(70_000, 100);
        c.delivered(3, 80_000); // covers seq 1, 2 only: no round ends
        assert_eq!(c.rounds, 1);
        c.delivered(4, 120_000); // covers seq 3, admitted at 70 ms
        assert_eq!((c.rounds, c.r_t()), (2, Some(50_000)));
        assert_eq!(c.d_bytes, 400);
        // The frontier stalled behind a hole: D still advances through received_above, rounds still end.
        // 16 further rounds of 200 ms push the 50 ms rounds out of the window.
        let mut t = 200_000u64;
        for _ in 0..16 {
            c.admit(t, 100);
            let d = c.admitted;
            c.delivered(d, t + 200_000);
            t += 300_000;
        }
        assert_eq!(c.rounds, 18);
        assert_eq!(c.r_t(), Some(200_000), "a 17th-oldest short round no longer counts");
    }

    /// The engine's smallest L̂: `loop_latency` with every measured term zero, its two timer terms at the 1 ms
    /// floor. A quiet hand-off loop reads this, never 0, so 1 ms-late wakes are within tau.
    fn lhat_floor_us() -> u64 {
        (crate::net::hoff_gate::loop_latency(0.0, 0.0, 0.0, 0.0).0 * 1e6).round() as u64
    }

    /// Drive the stage as the producer does with a 1 ms timer: a `Wait` wakes at the next millisecond tick (a
    /// tokio sleep rounds up) and every packet that is due leaves at that wake.
    /// Returns the bytes admitted per second over `secs`.
    fn admitted_mbit(s: &mut FlowStage, feed: &mut dyn FnMut(&mut FlowStage, u64), secs: u64) -> f64 {
        let (mut now, mut bytes) = (0u64, 0u64);
        let end = secs * 1_000_000;
        while now < end {
            feed(s, now);
            match s.dequeue(now) {
                Deq::Pkt { pkt, .. } => bytes += pkt.len() as u64,
                Deq::Wait(t) => now = t.div_ceil(1_000) * 1_000,
                Deq::Empty => now += 1_000,
            }
        }
        bytes as f64 * 8.0 / secs as f64 / 1e6
    }

    /// The pacer keeps the rate it is set to under real timers: a backlog drains at >= 0.97 A even when every
    /// wake is up to a millisecond late (late wakes must not lose credit).
    #[test]
    fn a_backlogged_pacer_keeps_its_rate_with_late_wakes() {
        let a = 22.5;
        let mut s = stage();
        s.set_inputs(FlowInputs { q: 0.05, kappa: 0.0, lhat_us: lhat_floor_us() });
        s.set_shaper_mbit(a);
        let mut feed = |s: &mut FlowStage, now: u64| {
            while s.len() < 1000 {
                s.enqueue(tcp(1, 1196, 0), now);
            }
        };
        let got = admitted_mbit(&mut s, &mut feed, 3);
        assert!(got >= 0.97 * a, "admitted {got:.2} Mbit/s of {a}");
        assert!(got <= 1.02 * a, "and not above it: {got:.2}");
    }

    /// An on/off source at 0.9 A (30 packets at once) is not backlogged; the pacer delivers all of it.
    #[test]
    fn a_bursty_source_below_the_rate_is_delivered_in_full() {
        let a = 22.5;
        let mut s = stage();
        s.set_inputs(FlowInputs { q: 0.05, kappa: 0.0, lhat_us: lhat_floor_us() });
        s.set_shaper_mbit(a);
        let period = (30.0 * 1196.0 * 8.0 / (0.9 * a * 1e6) * 1e6) as u64;
        let mut next = 0u64;
        let mut feed = |s: &mut FlowStage, now: u64| {
            while now >= next {
                for _ in 0..30 {
                    s.enqueue(tcp(1, 1196, 0), next);
                }
                next += period;
            }
        };
        let got = admitted_mbit(&mut s, &mut feed, 3);
        assert!(got >= 0.97 * 0.9 * a, "admitted {got:.2} of an offered {:.2}", 0.9 * a);
    }

    #[test]
    fn the_shaper_spaces_admissions_and_caps_the_idle_credit() {
        let mut s = stage();
        s.set_inputs(inputs(0));
        s.set_shaper_mbit(8.0); // 1 MB/s: a 1000-byte packet every 1 ms
        for _ in 0..20 {
            s.enqueue(tcp(1, 1000, 0), 0);
        }
        // t_next starts at 0: the first packet leaves at once, the next waits 1 ms.
        pkt_of(s.dequeue(0));
        match s.dequeue(0) {
            Deq::Wait(t) => assert_eq!(t, 1_000),
            other => panic!("{other:?}"),
        }
        pkt_of(s.dequeue(1_000));
        // A backlogged pacer that wakes late (here 100 ms, a paused producer) repays at most tau = MTU/A = 1.5 ms
        // of it (L̂ = 0 here): the one due plus one, not the whole gap as a burst.
        let mut n = 0;
        while let Deq::Pkt { .. } = s.dequeue(100_000) {
            n += 1;
        }
        assert_eq!(n, 2, "lateness is repaid up to tau, not as a burst of the whole gap");
        // With L̂ = 4 ms the producer pulls at most one loop latency late: a 100 ms late wake repays L̂ (4 packets
        // at 1 ms each, plus the one due), the same tau as idle credit. One formula, no second bound.
        let mut s = stage();
        s.set_inputs(FlowInputs { q: 0.05, kappa: 0.0, lhat_us: 4_000 });
        s.set_shaper_mbit(8.0);
        for _ in 0..20 {
            s.enqueue(tcp(1, 1000, 0), 0);
        }
        pkt_of(s.dequeue(0));
        assert!(matches!(s.dequeue(0), Deq::Wait(1_000)));
        pkt_of(s.dequeue(1_000));
        let mut n = 0;
        while let Deq::Pkt { .. } = s.dequeue(100_000) {
            n += 1;
        }
        assert_eq!(n, 5, "lateness is repaid up to tau = max(MTU/A, L̂), not a separate catch-up constant");
        // Idle time earns credit up to tau = MTU/A = 1.5 ms only: the stage ran dry, then a gap, then a burst.
        let mut s = stage();
        s.set_inputs(inputs(0));
        s.set_shaper_mbit(8.0);
        s.enqueue(tcp(1, 1000, 0), 0);
        pkt_of(s.dequeue(0));
        assert!(matches!(s.dequeue(0), Deq::Empty));
        for _ in 0..20 {
            s.enqueue(tcp(1, 1000, 0), 100_000);
        }
        let mut n = 0;
        while let Deq::Pkt { .. } = s.dequeue(100_000) {
            n += 1;
        }
        assert_eq!(n, 2, "one packet of credit beyond the one due at the gap: tau = 1.5 packets");
    }
    /// Review fix 1: the sojourn windows exist for the `[ENTR]` line only; with no gauge ticking (`RWM_DIAG` off)
    /// nothing may accumulate, however many packets leave.
    #[test]
    fn the_sojourn_windows_do_not_grow_without_the_gauge() {
        let mut s = stage();
        s.set_inputs(inputs(0));
        let mut t = 0u64;
        for k in 0..1_000_000u64 {
            s.enqueue(tcp(1000 + (k % 8) as u16, 100, 0), t);
            t += 10;
            assert!(matches!(s.dequeue(t), Deq::Pkt { .. }));
        }
        assert_eq!(s.stats.deq, 1_000_000);
        assert!(s.win.sparse.len() + s.win.bulk.len() <= 1024, "{} + {}", s.win.sparse.len(), s.win.bulk.len());
        // With the gauge ticking the window still fills and the line reports it.
        assert!(s.tick(1_000_000, 0, "na").is_none());
        for k in 0..100u64 {
            s.enqueue(tcp(1000, 100, 0), t);
            t += 10;
            assert!(matches!(s.dequeue(t), Deq::Pkt { .. }), "{k}");
        }
        assert_eq!(s.win.sparse.len() + s.win.bulk.len(), 100);
        assert!(s.tick(2_000_000, 0, "na").unwrap().contains("soj_sparse_p50_us=10"));
    }

    fn frag(more: bool, off8: u16) -> Bytes {
        let mut p = v4(17, [10, 0, 0, 1], [10, 0, 0, 2], 5000, 6000, 200, 0).to_vec();
        let f = (if more { 0x2000 } else { 0 }) | off8;
        p[6..8].copy_from_slice(&f.to_be_bytes());
        p.into()
    }

    /// Review fix 2: every fragment of one datagram (MF set, or a nonzero offset) keys without ports, so they
    /// share one queue; an unfragmented datagram still keys with them.
    #[test]
    fn all_fragments_of_a_datagram_share_one_queue() {
        let s = stage();
        let (first, mid, last) = (frag(true, 0), frag(true, 185), frag(false, 370));
        assert_eq!(s.index(&first), s.index(&mid));
        assert_eq!(s.index(&first), s.index(&last));
        assert_eq!(&flow_key(&first)[..], &flow_key(&last)[..]);
        assert_eq!(flow_key(&first).len(), 9);
        assert_eq!(flow_key(&frag(false, 0)).len(), 13, "an unfragmented datagram keeps its ports");
    }

    /// Review fix 5: the key's bytes are the documented ones (proto, src, dst, ports), IPv4 and IPv6.
    #[test]
    fn the_flow_key_bytes_are_the_documented_ones() {
        let p = v4(6, [1, 2, 3, 4], [5, 6, 7, 8], 0x0102, 0x0304, 60, 0);
        assert_eq!(&flow_key(&p)[..], &[6, 1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4]);
        let mut p6 = vec![0u8; 60];
        p6[0] = 0x60;
        p6[6] = 17;
        p6[8..24].copy_from_slice(&[9; 16]);
        p6[24..40].copy_from_slice(&[8; 16]);
        p6[40..44].copy_from_slice(&[0, 53, 0, 54]);
        let mut want = vec![17u8];
        want.extend_from_slice(&[9; 16]);
        want.extend_from_slice(&[8; 16]);
        want.extend_from_slice(&[0, 53, 0, 54]);
        assert_eq!(&flow_key(&p6)[..], &want[..]);
        assert!(flow_key(&[]).is_empty());
    }
}
