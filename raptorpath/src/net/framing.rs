//! Packet framing for the window pipeline's source symbols (ADR-0078).
//!
//! One format for every source symbol, at every hint: packets back to back,
//! each `[u16 LE len][u16 LE f][u64 LE k][len bytes]`, in a symbol of
//! `symbol_size` bytes (wire v13, ADR-0096). `(f, k)` is the packet's flow
//! stamp: `f` the entrance's flow-queue index of the packet, `k` that flow's
//! packet counter; the receiver orders delivery per flow with it. Zero
//! padding is the terminator: a length of 0, or fewer than 2 bytes left,
//! ends the symbol. A one-packet symbol is a packed symbol with one packet, so
//! "packed" is only how many packets a sender puts in a symbol, never a format
//! the receiver must be told about.
//!
//! [`put_packet`] is the only writer (used by `frame_window_packet` and
//! `SymbolPacker`) and [`unframe`] the only reader ([`read_packets`] only copies
//! its packets out). Every writer
//! zero-fills the symbol and every decoder hands out a full zero-padded
//! symbol, so no separate sentinel is written. (The block pipeline that once
//! used a BE length-prefixed form is gone, ADR-0069.)

/// A symbol the reader cannot unframe: a length that overruns the symbol, or
/// non-zero bytes that yield no packet. No writer produces one, so it is an
/// engine bug (or a symbol-size disagreement), never a loss.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Unframable;

impl std::fmt::Display for Unframable {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("unframable source symbol")
    }
}

impl std::error::Error for Unframable {}

/// Per-packet framing overhead: `[u16 len][u16 f][u64 k]`.
pub const PKT_HEADER: usize = 12;

/// The largest packet one symbol of `symbol_size` carries: the symbol less the
/// 2-byte terminator room and the packet header. THE one overhead constant:
/// the packer, `frame_window_packet` and the TUN MTU clamp all read it.
pub const fn max_packet_len(symbol_size: u16) -> usize {
    (symbol_size as usize).saturating_sub(2 + PKT_HEADER)
}

/// A packet's flow stamp: `flow` is the sender's flow-queue index of the packet
/// (`tun::entrance::bucket`), `k` that flow's packet counter (0, 1, 2, ...).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Stamp {
    pub flow: u16,
    pub k: u64,
}

/// Write `[len LE][f LE][k LE][pkt]` at the start of `dst` and return
/// `PKT_HEADER + pkt.len()`. `dst` must hold at least that many bytes and the
/// packet at most `u16::MAX`; callers clamp to the symbol capacity first.
pub fn put_packet(dst: &mut [u8], stamp: Stamp, pkt: &[u8]) -> usize {
    assert!(pkt.len() <= u16::MAX as usize, "packet too large to frame: {} bytes", pkt.len());
    let n = PKT_HEADER + pkt.len();
    dst[..2].copy_from_slice(&(pkt.len() as u16).to_le_bytes());
    dst[2..4].copy_from_slice(&stamp.flow.to_le_bytes());
    dst[4..12].copy_from_slice(&stamp.k.to_le_bytes());
    dst[PKT_HEADER..n].copy_from_slice(pkt);
    n
}

/// One framed packet: its stamp and its bytes.
#[derive(Clone, Copy, Debug)]
pub struct Framed<'a> {
    pub flow: u16,
    pub k: u64,
    pub data: &'a [u8],
}

impl Framed<'_> {
    pub fn stamp(&self) -> Stamp {
        Stamp { flow: self.flow, k: self.k }
    }
}

/// The packets of one validated source symbol, as slices of it (no
/// allocation). Made only by [`unframe`], which has checked the whole chain.
#[derive(Clone)]
pub struct Packets<'a> {
    rest: &'a [u8],
}

impl<'a> Iterator for Packets<'a> {
    type Item = Framed<'a>;

    fn next(&mut self) -> Option<Framed<'a>> {
        let r = self.rest;
        if r.len() < 2 {
            return None;
        }
        let len = u16::from_le_bytes([r[0], r[1]]) as usize;
        if len == 0 || PKT_HEADER + len > r.len() {
            return None; // terminator (an overrun cannot occur after `unframe`)
        }
        let flow = u16::from_le_bytes([r[2], r[3]]);
        let k = u64::from_le_bytes(r[4..12].try_into().expect("8 bytes"));
        self.rest = &r[PKT_HEADER + len..];
        Some(Framed { flow, k, data: &r[PKT_HEADER..PKT_HEADER + len] })
    }
}

/// The one reader: walk the chain of one source symbol once and return its
/// packets as slices. Stops at a zero length or when fewer than 2 bytes remain.
/// `Err` when a length overruns the symbol, or when no packet comes out of a
/// symbol with a non-zero byte. An all-zero symbol yields no packets (the frame
/// of an empty TUN packet). Bytes after the terminator are not checked: no
/// writer leaves any. Allocation-free: the receiver copies each packet out
/// once, where it needs an owned one.
pub fn unframe(sym: &[u8]) -> Result<Packets<'_>, Unframable> {
    let (mut cursor, mut n) = (0usize, 0usize);
    while cursor + 2 <= sym.len() {
        let len = u16::from_le_bytes([sym[cursor], sym[cursor + 1]]) as usize;
        if len == 0 {
            break;
        }
        if cursor + PKT_HEADER + len > sym.len() {
            return Err(Unframable);
        }
        cursor += PKT_HEADER + len;
        n += 1;
    }
    if n == 0 && sym.iter().any(|&b| b != 0) {
        return Err(Unframable);
    }
    Ok(Packets { rest: sym })
}

/// [`unframe`], with every packet copied into its own `Vec` (tests, tools).
pub fn read_packets(sym: &[u8]) -> Result<Vec<Vec<u8>>, Unframable> {
    Ok(unframe(sym)?.map(|p| p.data.to_vec()).collect())
}

/// [`read_packets`] with each packet's stamp (tests).
pub fn read_framed(sym: &[u8]) -> Result<Vec<(Stamp, Vec<u8>)>, Unframable> {
    Ok(unframe(sym)?.map(|p| (p.stamp(), p.data.to_vec())).collect())
}

// ---------------------------------------------------------------------------
// One-packet symbols
// ---------------------------------------------------------------------------

/// Frame a single packet as a source symbol: a zeroed buffer of `symbol_size`
/// bytes holding `[len LE][stamp][packet]` (truncated to [`max_packet_len`]).
pub fn frame_window_packet(data: &[u8], stamp: Stamp, symbol_size: u16) -> Vec<u8> {
    let size = symbol_size as usize;
    let mut buf = vec![0u8; size];
    let len = data.len().min(max_packet_len(symbol_size));
    // An empty packet is the all-zero symbol (a zero length ends the symbol, so a stamp would be junk).
    if len > 0 {
        put_packet(&mut buf, stamp, &data[..len]);
    }
    buf
}

// ---------------------------------------------------------------------------
// SymbolPacker: accumulate multiple small packets into one symbol
// ---------------------------------------------------------------------------

use std::time::{Duration, Instant};

use super::giveup::FlowShare;

/// Packs multiple small packets into a single FEC symbol with the one framing
/// (`put_packet`: length, flow stamp and data per packet; the zero padding of
/// the symbol is the terminator). The packer owns the stamping: every packet
/// gets `f = bucket(salt, pkt)` and its flow's next `k`.
///
/// This dramatically reduces padding waste for small packets (VoIP 160B,
/// DNS 60B, TCP ACK 52B) that would otherwise each consume a full 512B symbol.
///
/// A symbol with one packet is exactly what `frame_window_packet` writes, and
/// `read_packets` reads both; the receiver never learns whether a sender packs.
pub struct SymbolPacker {
    symbol_size: u16,
    buffer: Vec<u8>,
    flush_timeout: Duration,
    last_push: Instant,
    /// Pushes so far: the key the sender's persistent flush timer is re-armed
    /// on (`last_push` can repeat on a clock that has not moved).
    pushes: u64,
    stamp: FlowStamp,
    /// The flow shares of the symbol being filled, and of the symbol last
    /// emitted (swapped at `emit`; both keep their capacity, so a warm packer
    /// allocates nothing for them).
    shares_fill: Vec<FlowShare>,
    shares_out: Vec<FlowShare>,
}

/// The sender's per-flow packet counters: `k` counts a flow's packets in
/// framing order, which is seq order (one packer, one sender task).
pub struct FlowStamp {
    salt: u64,
    next: Vec<u64>,
}

impl FlowStamp {
    pub fn new(salt: u64) -> Self {
        Self { salt, next: vec![0; crate::tun::entrance::NQUEUES] }
    }

    /// The stamp of `pkt`: its flow's queue index and that flow's next counter value.
    pub fn stamp(&mut self, pkt: &[u8]) -> Stamp {
        let flow = crate::tun::entrance::bucket(self.salt, pkt);
        let k = &mut self.next[flow as usize];
        let stamp = Stamp { flow, k: *k };
        *k += 1;
        stamp
    }
}

impl SymbolPacker {
    /// Create a new packer with the given symbol size and flush timeout.
    pub fn new(symbol_size: u16, flush_timeout: Duration) -> Self {
        Self {
            symbol_size,
            buffer: Vec::with_capacity(symbol_size as usize),
            flush_timeout,
            last_push: crate::clock::now(),
            pushes: 0,
            stamp: FlowStamp::new(crate::tun::entrance::flow_salt()),
            shares_fill: Vec::new(),
            shares_out: Vec::new(),
        }
    }

    /// A packer with its own flow salt (tests that need two flows apart).
    pub fn with_salt(symbol_size: u16, flush_timeout: Duration, salt: u64) -> Self {
        let mut p = Self::new(symbol_size, flush_timeout);
        p.stamp = FlowStamp::new(salt);
        p
    }

    /// Maximum framed bytes per symbol (symbol_size minus 2 bytes, which
    /// always leave room for a zero length field as the terminator).
    fn capacity(&self) -> usize {
        (self.symbol_size as usize).saturating_sub(2)
    }

    /// Bytes needed to frame a packet: header + packet data.
    fn framed_len(packet: &[u8]) -> usize {
        PKT_HEADER + packet.len()
    }

    /// Frame `packet` onto the end of the buffer under `stamp`. The buffer only
    /// grows by appending and is cleared at `emit`, so no stale byte can ever
    /// sit where a terminator is read.
    fn append(&mut self, stamp: Stamp, packet: &[u8], t_read_us: u64) {
        match self.shares_fill.last_mut() {
            Some(s) if s.flow == stamp.flow => {
                s.k += 1;
                s.sum_t_read_us += t_read_us;
            }
            _ => self.shares_fill.push(FlowShare { flow: stamp.flow, k: 1, sum_t_read_us: t_read_us }),
        }
        let at = self.buffer.len();
        self.buffer.resize(at + PKT_HEADER + packet.len(), 0);
        put_packet(&mut self.buffer[at..], stamp, packet);
    }

    /// Append a packet to the buffer. If adding this packet would exceed the
    /// symbol capacity, the current buffer is flushed as a packed symbol first,
    /// and the new packet starts a fresh buffer.
    ///
    /// Returns `Some(packed_symbol)` if the buffer was flushed, `None` otherwise.
    /// `t_read_us` is the packet's fd-read stamp (the `crate::net::now_us` clock).
    pub fn push(&mut self, packet: &[u8], t_read_us: u64) -> Option<Vec<u8>> {
        // `frm` seam (`RWM_CPUPROF`, default OFF): the per-packet copy out of
        // the TUN read buffer into the symbol being framed. Every source
        // packet takes this path since the turn-from-the-dial change.
        crate::net::cpuprof::timed(crate::net::cpuprof::Seam::Frm, || self.push_inner(packet, t_read_us))
    }

    fn push_inner(&mut self, packet: &[u8], t_read_us: u64) -> Option<Vec<u8>> {
        // An empty packet frames nothing and takes no k (its zero length
        // would be the terminator and silently cut the rest of the symbol).
        if packet.is_empty() {
            return None;
        }
        let stamp = self.stamp.stamp(packet);
        let framed = Self::framed_len(packet);
        let cap = self.capacity();

        // Packet too large to fit even in an empty symbol — emit it solo
        if framed > cap {
            let result = if !self.buffer.is_empty() {
                Some(self.emit())
            } else {
                None
            };
            // Buffer the truncated framed packet (truncated to capacity).
            let truncated_len = packet.len().min(max_packet_len(self.symbol_size));
            self.append(stamp, &packet[..truncated_len], t_read_us);
            self.last_push = crate::clock::now();
            self.pushes += 1;
            // The buffer now has exactly one (possibly truncated) packet.
            // It will be flushed on the next push or flush call.
            return result.or_else(|| Some(self.emit()));
        }

        // If adding this packet would exceed capacity, flush first
        let result = if self.buffer.len() + framed > cap {
            Some(self.emit())
        } else {
            None
        };

        self.append(stamp, packet, t_read_us);
        self.last_push = crate::clock::now();
        self.pushes += 1;
        result
    }

    /// One emission step: push `packet` and return at most ONE symbol, the one
    /// it displaced, or else the one it completes when the hold is spent. A
    /// displaced symbol leaves the new packet buffered even if its hold is
    /// already spent (it goes on the next push or the flush timer): the sender
    /// gate's decision before the read admits one first send, not two.
    pub fn push_emit(&mut self, packet: &[u8], t_read_us: u64) -> Option<Vec<u8>> {
        let displaced = self.push(packet, t_read_us);
        if displaced.is_some() {
            return displaced;
        }
        if self.should_flush() { self.flush() } else { None }
    }

    /// Force-emit the current buffer as a padded symbol (even if partially full).
    /// Returns `None` if the buffer is empty.
    pub fn flush(&mut self) -> Option<Vec<u8>> {
        if self.buffer.is_empty() {
            return None;
        }
        Some(crate::net::cpuprof::timed(crate::net::cpuprof::Seam::Frm, || self.emit()))
    }

    /// Returns true if the flush timeout has elapsed since the last push.
    pub fn should_flush(&self) -> bool {
        !self.buffer.is_empty() && self.last_push.clock_elapsed() >= self.flush_timeout
    }

    /// Pushes so far; changes whenever `time_until_flush`'s deadline moves.
    pub fn pushes(&self) -> u64 {
        self.pushes
    }

    /// Returns true if the buffer contains data waiting to be emitted.
    pub fn is_pending(&self) -> bool {
        !self.buffer.is_empty()
    }

    /// Returns the duration until the flush timeout expires, or zero if already expired.
    pub fn time_until_flush(&self) -> Duration {
        if self.buffer.is_empty() {
            self.flush_timeout
        } else {
            self.flush_timeout
                .checked_sub(self.last_push.clock_elapsed())
                .unwrap_or(Duration::ZERO)
        }
    }

    /// The flow shares of the symbol last returned by `push`, `push_emit` or
    /// `flush`: per flow, how many of its packets the symbol carries and the
    /// sum of their fd-read stamps (consecutive packets of a flow merged).
    pub fn emitted_shares(&self) -> &[FlowShare] {
        &self.shares_out
    }

    /// Emit the current buffer as a zero-padded symbol (the padding is the terminator).
    fn emit(&mut self) -> Vec<u8> {
        // The buffer becomes the symbol (zero-padded), and a fresh one takes
        // its place: one allocation per symbol, no copy.
        let size = self.symbol_size as usize;
        std::mem::swap(&mut self.shares_fill, &mut self.shares_out);
        self.shares_fill.clear();
        let mut symbol = std::mem::replace(&mut self.buffer, Vec::with_capacity(size));
        symbol.resize(size, 0);
        symbol
    }
}

#[cfg(test)]
mod tests;

// Appended last so no existing line moves (release panic locations, sim-engine).
use crate::clock::ClockElapsed as _;
