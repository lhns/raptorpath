//! `[SEAT]` — the seat map of a probe flow (docs/direction.md, step 2).
//!
//! For each packet of a declared probe flow (the rig's ping and echo probes) one line per seat boundary it
//! crosses, keyed by the packet's own bytes, so a host script (`tools/soak/seat_map.py`) joins the lines of
//! both tunnel ends and the rig's packet captures into ms per seat on one clock:
//!
//! ```text
//!   enq   t_read (the reader took it from the kernel), t = the engine drained the reader channel into the stage
//!   deq   t = the flow stage handed it to the sender loop
//!   emit  t = its symbol's send stamp (`send_ts`, at the placement), with seq, path and path_seq
//!   qh    t = the path's I/O owner handed that datagram to quinn (`send_datagram`)
//!   arr   t = the receiver loop took the symbol (first copy), with its path and `send_ts`
//!   dlv   t = released from the in-order hold to the TUN inject channel
//!   wr    t_q = the TUN writer took it from the channel, t = its write returned
//! ```
//!
//! `enq`, `deq` and `dlv` also carry `hdr`, the packet's first bytes in hex (its kind and pairing without captures).
//! `t` is the engine clock (`now_us`, µs), one base per process. `clk` lines pair it with CLOCK_REALTIME (the
//! clock of the rig's captures) at arming and once a second, so the script puts both ends and the captures on
//! one timeline and nothing is min-subtracted. `owd` is the per-window one-way gap `arr − send_ts` of every source
//! symbol, per path (raw engine clocks; the script removes the two bases' offset from the `clk` lines).
//!
//! Armed once per process, only when a kernel TUN is created with `RWM_DIAG` on and `RWM_SEAT` naming the probe
//! flows (`icmp`, `udp:PORT`, `tcp:PORT`, comma-separated; a port matches either end). Unarmed, every site is
//! one `OnceLock::get` that returns `None`: no clock read, no allocation, no line. The sim's memory devices
//! never arm it. Nothing here is read by a decision.

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::OnceLock;

use parking_lot::Mutex;

use super::now_us;

/// Bytes of a packet that make its key: the IP header and the start of L4 (a TCP header with options and the
/// probes' sequence/timestamp payload fit; a probe packet is never longer than its key needs).
const KEY_BYTES: usize = 64;
/// The `clk` and `owd` cadence, µs: the rig's own samplers (netem backlog, ss, CPU) run at 1 Hz.
const WINDOW_US: u64 = 1_000_000;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Sel {
    Icmp,
    Port { proto: u8, port: u16 },
}

/// The armed tracer.
pub(crate) struct Seat {
    sel: Vec<Sel>,
    spec: String,
    /// `(path, path_seq)` of emitted probe symbols whose quinn hand-off is not yet seen.
    watch: Mutex<Vec<(u32, u64)>>,
    owd: Mutex<OwdWin>,
    last_clk: AtomicU64,
}

#[derive(Default)]
struct OwdWin {
    start: u64,
    gaps: Vec<(u32, i64)>,
}

static SEAT: OnceLock<Seat> = OnceLock::new();

/// The tracer, when armed.
#[inline]
pub(crate) fn get() -> Option<&'static Seat> {
    SEAT.get()
}

fn wall_us() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_micros() as u64)
}

fn parse(spec: &str) -> Result<Vec<Sel>, String> {
    let mut v = Vec::new();
    for item in spec.split(',').map(str::trim).filter(|s| !s.is_empty()) {
        let s = match item.split_once(':') {
            None if item == "icmp" => Sel::Icmp,
            Some((p, n)) => {
                let proto = match p {
                    "udp" => 17,
                    "tcp" => 6,
                    _ => return Err(format!("unknown protocol {p:?} in {item:?}")),
                };
                let port = n.parse::<u16>().map_err(|_| format!("bad port in {item:?}"))?;
                Sel::Port { proto, port }
            }
            None => return Err(format!("unknown selector {item:?}")),
        };
        v.push(s);
    }
    if v.is_empty() {
        return Err("empty selector list".into());
    }
    Ok(v)
}

/// Arm from the environment (the kernel TUN's creation calls this once): `RWM_DIAG` on and `RWM_SEAT` set.
/// An invalid `RWM_SEAT` is an error, as an invalid gate value is.
pub(crate) fn arm_from_env() -> anyhow::Result<()> {
    if !crate::config::env_flag("RWM_DIAG", false) {
        return Ok(());
    }
    let Ok(spec) = std::env::var("RWM_SEAT") else { return Ok(()) };
    let sel = parse(&spec).map_err(|e| anyhow::anyhow!("RWM_SEAT={spec:?}: {e}"))?;
    let seat = Seat::new(sel, spec);
    if SEAT.set(seat).is_ok() {
        if let Some(s) = get() {
            crate::readout!("[SEAT] ev=arm sel={} {}", s.spec, clk_fields());
        }
    }
    Ok(())
}

fn clk_fields() -> String {
    // The two reads bracket nothing else; their order is fixed so the script's offset has one sign convention.
    let e = now_us();
    let w = wall_us();
    format!("eng_us={e} wall_us={w}")
}

/// The packet's key: FNV-1a 64 over its first [`KEY_BYTES`] bytes with the fields forwarding, marking or checksum
/// offload may rewrite zeroed (IPv4: TOS/ECN, TTL, header checksum; IPv6: version/traffic class, hop limit; the
/// UDP, TCP and ICMP checksum, which a veth capture sees before the stack completes it). The same function runs
/// in `tools/soak/seat_map.py` on the captures.
pub(crate) fn key(p: &[u8]) -> u64 {
    let n = p.len().min(KEY_BYTES);
    let v6 = p.first().is_some_and(|b| b >> 4 == 6);
    let (proto, l4) = match (v6, p.len()) {
        (true, 40..) => (p[6], 40),
        (false, 20..) => (p[9], ((p[0] & 0x0f) as usize) * 4),
        _ => (0, usize::MAX),
    };
    let csum = match proto {
        17 => l4.saturating_add(6),
        6 => l4.saturating_add(16),
        1 | 58 => l4.saturating_add(2),
        _ => usize::MAX,
    };
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for (i, &b) in p[..n].iter().enumerate() {
        let hdr = if v6 { matches!(i, 0 | 1 | 7) } else { matches!(i, 1 | 8 | 10 | 11) };
        let skip = hdr || i == csum || i == csum.saturating_add(1);
        h ^= if skip { 0 } else { b as u64 };
        h = h.wrapping_mul(0x0100_0000_01b3);
    }
    h
}

/// The packet's first [`KEY_BYTES`] bytes in hex: the script reads the probe's kind and its request/reply pairing
/// from them when there are no captures.
fn hdr(p: &[u8]) -> String {
    use std::fmt::Write;
    p[..p.len().min(KEY_BYTES)].iter().fold(String::with_capacity(2 * KEY_BYTES), |mut s, b| {
        let _ = write!(s, "{b:02x}");
        s
    })
}

impl Seat {
    fn new(sel: Vec<Sel>, spec: String) -> Self {
        Seat { sel, spec, watch: Mutex::new(Vec::new()), owd: Mutex::new(OwdWin::default()), last_clk: AtomicU64::new(0) }
    }

    /// The packet belongs to a declared probe flow.
    fn matches(&self, p: &[u8]) -> bool {
        let (proto, l4) = match p.first().map(|b| b >> 4) {
            Some(4) if p.len() >= 20 => (p[9], ((p[0] & 0x0f) as usize) * 4),
            Some(6) if p.len() >= 40 => (p[6], 40),
            _ => return false,
        };
        let ports = (p.len() >= l4 + 4)
            .then(|| (u16::from_be_bytes([p[l4], p[l4 + 1]]), u16::from_be_bytes([p[l4 + 2], p[l4 + 3]])));
        self.sel.iter().any(|s| match *s {
            Sel::Icmp => proto == 1 || proto == 58,
            Sel::Port { proto: q, port } => q == proto && ports.is_some_and(|(a, b)| a == port || b == port),
        })
    }

    /// Once a second, a `clk` line (called from the event sites, armed only).
    fn clk_tick(&self, now: u64) {
        let last = self.last_clk.load(Relaxed);
        if now.saturating_sub(last) >= WINDOW_US
            && self.last_clk.compare_exchange(last, now, Relaxed, Relaxed).is_ok()
        {
            crate::readout!("[SEAT] ev=clk {}", clk_fields());
        }
    }

    /// The engine drained the reader channel into the flow stage (`t_read` is the reader's stamp).
    pub(crate) fn on_enqueue(&self, p: &[u8], t_read: u64) {
        if self.matches(p) {
            let t = now_us();
            self.clk_tick(t);
            crate::readout!("[SEAT] ev=enq key={:016x} len={} t_read={t_read} t={t} hdr={}", key(p), p.len(), hdr(p));
        }
    }

    /// The flow stage (or the bare channel) handed the packet to the sender loop.
    pub(crate) fn on_dequeue(&self, p: &[u8], t_read: u64) {
        if self.matches(p) {
            let t = now_us();
            crate::readout!("[SEAT] ev=deq key={:016x} t_read={t_read} t={t} hdr={}", key(p), hdr(p));
        }
    }

    /// A source symbol's first send: its probe packets get its stamp, and its datagram is watched for the hand-off.
    pub(crate) fn on_emit(&self, sym: &[u8], seq: u64, path: u32, path_seq: u64, send_ts: u64) {
        let Ok(pkts) = super::framing::unframe(sym) else { return };
        let mut hit = false;
        for p in pkts.map(|f| f.data).filter(|p| self.matches(p)) {
            hit = true;
            crate::readout!(
                "[SEAT] ev=emit key={:016x} seq={seq} path={path} pseq={path_seq} t={send_ts}",
                key(p)
            );
        }
        if hit {
            self.watch.lock().push((path, path_seq));
        }
    }

    /// The I/O owner handed a data datagram to quinn: a watched one gets a `qh` line.
    pub(crate) fn on_quinn_handoff(&self, path: u32, path_seq: u64) {
        let mut w = self.watch.lock();
        if let Some(i) = w.iter().position(|&x| x == (path, path_seq)) {
            w.swap_remove(i);
            drop(w);
            crate::readout!("[SEAT] ev=qh path={path} pseq={path_seq} t={}", now_us());
        }
    }

    /// A source symbol reached the receiver loop: the per-window one-way gap of every symbol, and an `arr` line
    /// per probe packet in it.
    pub(crate) fn on_arrival(&self, sym: &[u8], seq: u64, path: u32, send_ts: u64, arr: u64) {
        let gap = arr as i64 - send_ts as i64;
        let done = {
            let mut o = self.owd.lock();
            if o.start == 0 {
                o.start = arr;
            }
            o.gaps.push((path, gap));
            (arr.saturating_sub(o.start) >= WINDOW_US).then(|| {
                o.start = arr;
                std::mem::take(&mut o.gaps)
            })
        };
        if let Some(gaps) = done {
            for line in owd_lines(gaps, arr) {
                crate::readout!("{line}");
            }
            self.clk_tick(arr);
        }
        if let Ok(pkts) = super::framing::unframe(sym) {
            for p in pkts.map(|f| f.data).filter(|p| self.matches(p)) {
                crate::readout!(
                    "[SEAT] ev=arr key={:016x} seq={seq} path={path} send_ts={send_ts} t={arr}",
                    key(p)
                );
            }
        }
    }

    /// A packet of source symbol `seq` (flow `flow`) is released to the TUN inject channel.
    pub(crate) fn on_deliver_packet(&self, p: &[u8], seq: u64, flow: u16) {
        if self.matches(p) {
            crate::readout!("[SEAT] ev=dlv key={:016x} seq={seq} t={} hdr={} f={flow}", key(p), now_us(), hdr(p));
        }
    }

    /// The TUN writer took a packet at `t_q` and its write returned now.
    pub(crate) fn on_write(&self, p: &[u8], t_q: u64) {
        if self.matches(p) {
            let t = now_us();
            self.clk_tick(t);
            crate::readout!("[SEAT] ev=wr key={:016x} t_q={t_q} t={t}", key(p));
        }
    }

    /// The writer's dequeue stamp, read only for a probe packet.
    pub(crate) fn write_stamp(&self, p: &[u8]) -> Option<u64> {
        self.matches(p).then(now_us)
    }
}

/// One `owd` line per path: count and the window's min/p50/p95/max of the raw gap, µs (lower-edge quantiles),
/// stamped with the arrival `t` that closed the window.
fn owd_lines(mut gaps: Vec<(u32, i64)>, t: u64) -> Vec<String> {
    gaps.sort_unstable();
    let mut out = Vec::new();
    let mut i = 0;
    while i < gaps.len() {
        let path = gaps[i].0;
        let j = i + gaps[i..].iter().take_while(|g| g.0 == path).count();
        let v: Vec<i64> = gaps[i..j].iter().map(|g| g.1).collect();
        let q = |f: f64| v[((v.len() as f64 * f) as usize).min(v.len() - 1)];
        out.push(format!(
            "[SEAT] ev=owd path={path} n={} min={} p50={} p95={} max={} t={t}",
            v.len(),
            v[0],
            q(0.5),
            q(0.95),
            v[v.len() - 1]
        ));
        i = j;
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn v4(proto: u8, sport: u16, dport: u16, ttl: u8) -> Vec<u8> {
        let mut p = vec![0u8; 92];
        p[0] = 0x45;
        p[2..4].copy_from_slice(&92u16.to_be_bytes());
        p[8] = ttl;
        p[9] = proto;
        p[10] = 0xab;
        p[11] = 0xcd;
        p[12..16].copy_from_slice(&[10, 60, 1, 2]);
        p[16..20].copy_from_slice(&[10, 61, 1, 2]);
        p[20..22].copy_from_slice(&sport.to_be_bytes());
        p[22..24].copy_from_slice(&dport.to_be_bytes());
        for (i, b) in p[28..].iter_mut().enumerate() {
            *b = i as u8;
        }
        p
    }

    #[test]
    fn the_key_ignores_what_forwarding_and_marking_rewrite() {
        let a = v4(17, 40000, 5300, 64);
        let mut b = v4(17, 40000, 5300, 63);
        b[1] = 0x03; // CE
        b[10] = 0;
        b[11] = 0;
        b[26] = 0x55; // the UDP checksum (offload completes it after the app veth)
        assert_eq!(key(&a), key(&b));
        let mut c = a.clone();
        c[30] ^= 1; // payload
        assert_ne!(key(&a), key(&c));
        let mut d = a.clone();
        d[4] ^= 1; // IP ID
        assert_ne!(key(&a), key(&d));
        // Only the first KEY_BYTES count.
        let mut e = a.clone();
        e[KEY_BYTES] ^= 1;
        assert_eq!(key(&a), key(&e));
    }

    #[test]
    fn the_key_matches_the_python_mirror() {
        // tools/soak/seat_map.py `key()` prints the same value for this packet (test_seat_map.py pins it too).
        assert_eq!(format!("{:016x}", key(&v4(17, 40000, 5300, 64))), "1d81bb29f41f7d18");
        // TCP and ICMP: their checksum bytes (here nonzero payload pattern) are skipped at their own offsets.
        assert_eq!(format!("{:016x}", key(&v4(6, 40000, 5300, 64))), "dd43a66b1a315dea");
        assert_eq!(format!("{:016x}", key(&v4(1, 40000, 5300, 64))), "4422c930afb71dd0");
    }

    #[test]
    fn selectors_parse_and_match_either_port() {
        let s = Seat::new(parse("icmp, udp:5300,tcp:5300").unwrap(), String::new());
        assert!(s.matches(&v4(17, 40000, 5300, 64)));
        assert!(s.matches(&v4(17, 5300, 40000, 64)));
        assert!(s.matches(&v4(6, 5300, 40000, 64)));
        assert!(s.matches(&v4(1, 0, 0, 64)));
        assert!(!s.matches(&v4(6, 5201, 40000, 64)));
        assert!(!s.matches(&v4(17, 5201, 40000, 64)));
        assert!(!s.matches(&[0x45, 0, 0]));
        assert!(!s.matches(&[]));
        assert!(parse("").is_err());
        assert!(parse("sctp:1").is_err());
        assert!(parse("udp:x").is_err());
        assert!(parse("ping").is_err());
    }

    #[test]
    fn owd_lines_are_per_path_quantiles() {
        let mut g: Vec<(u32, i64)> = (1..=100).map(|i| (0, i)).collect();
        g.push((1, -5));
        let l = owd_lines(g, 9);
        assert_eq!(l.len(), 2);
        assert_eq!(l[0], "[SEAT] ev=owd path=0 n=100 min=1 p50=51 p95=96 max=100 t=9");
        assert_eq!(l[1], "[SEAT] ev=owd path=1 n=1 min=-5 p50=-5 p95=-5 max=-5 t=9");
    }

    #[test]
    fn emit_watches_only_probe_symbols_and_handoff_clears_the_watch() {
        let s = Seat::new(parse("udp:5300").unwrap(), String::new());
        let mut sym = vec![0u8; 1200];
        let p = v4(17, 40000, 5300, 64);
        let st = super::super::framing::Stamp::default();
        let n = super::super::framing::put_packet(&mut sym, st, &p);
        super::super::framing::put_packet(&mut sym[n..], st, &v4(6, 5201, 1, 64));
        s.on_emit(&sym, 7, 1, 3, 100);
        assert_eq!(*s.watch.lock(), vec![(1, 3)]);
        s.on_quinn_handoff(0, 3);
        assert_eq!(s.watch.lock().len(), 1);
        s.on_quinn_handoff(1, 3);
        assert!(s.watch.lock().is_empty());
        let mut bulk = vec![0u8; 1200];
        super::super::framing::put_packet(&mut bulk, super::super::framing::Stamp::default(), &v4(6, 5201, 1, 64));
        s.on_emit(&bulk, 8, 1, 4, 100);
        assert!(s.watch.lock().is_empty());
    }
}
