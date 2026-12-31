//! Wire protocol definitions.

use crate::fec::{EncodingParams, FecBackend, WireSymbol};
use bincode::Options;
use bytes::{BufMut, Bytes, BytesMut};
use serde::{Deserialize, Serialize};

/// Maximum serialized message size (2 MB). Prevents OOM from crafted length fields.
const MAX_MESSAGE_SIZE: u64 = 2 * 1024 * 1024;

/// Maximum number of symbols allowed in a single batch.
const MAX_SYMBOLS_PER_BATCH: usize = 1_000;

/// Maximum number of ACK IDs in a single Ack message.
const MAX_ACK_IDS: usize = 2_000;

/// Create a size-limited bincode deserializer.
fn bincode_options() -> impl Options {
    bincode::DefaultOptions::new()
        .with_fixint_encoding()
        .with_limit(MAX_MESSAGE_SIZE)
}

/// Protocol version. Increment on breaking changes.
/// v4: `Ack` carries `batch_seq` (block-mode ARQ, P8) — the acked batch is
/// identified exactly instead of by the first symbol's block_id. Required
/// because `send_timestamp_us` is shared by every chunk of one drain call
/// and a batch may mix symbols from several blocks, so neither field keys
/// the sender-side batch ledger unambiguously.
/// v5: compact DATA framing: a one-symbol SymbolBatch
/// may ride a tag-byte + varint frame whose payload runs to the datagram
/// boundary (~14–16 B vs the 65-B magic+bincode framing). Receive support
/// is unconditional (the tag byte 0xC1 is dead space under the 'R' magic);
/// a one-symbol batch is always sent compact.
/// v6: `WindowAck` carries the receiver's per-path cumulative
/// `cum_expected`/`cum_received` symbol counters — the payload of the
/// per-batch `ControlMessage::Ack`, folded onto the SACK ack so window mode
/// can send one control datagram per data message instead of two
/// (the sender no longer sends the separate `Ack`; its parser stays).
/// Cumulative so a dropped control datagram costs nothing: the next ack
/// carries the whole outstanding delta.
/// v7: six never-sent `ControlMessage` variants removed. Because
/// `ControlMessage` rides bincode fixint encoding, the variant tag is the
/// declaration index, so removing a variant renumbers every later one.
/// `WindowSwitch` is kept despite never being sent: its receive arm is a
/// hostile-peer/version guard that warns and ignores.
/// v8: two additions in one bump:
///   (a) `SymbolBatch.eta_rel_us: u32` -- the sender's own prediction of this
///       batch's remaining delivery time, in us, relative to
///       `send_timestamp_us`. It is the placement law's `E_i` (wire base) of the
///       path the placement law just picked, stamped at the placement lock,
///       so the receiver can read every arrival as "late against the
///       sender's own model" instead of "out of sequence" (the lateness
///       coordinate of paper §7.2). **0 is the "no prediction" sentinel**
///       (the `cum_received` convention): every emitter that is not the
///       window source path leaves it 0, and the receiver's bind gauge
///       reports the zero fraction rather than hiding it. Carried in both
///       framings: one varint after `batch_seq` in the compact frame, one
///       bincode field in the bincode one.
///   (b) `ControlMessage::RepairRequest { spans, cause }` -- the receiver-seat
///       repair vocabulary (paper §7.6). Appended after `GenerationDeficit`
///       and never reordered: appending is the only non-breaking edit to a
///       fixint-tagged enum. Nothing sends it yet; the dispatch arm counts
///       and ignores, so a hostile or future peer cannot panic this binary.
/// v9: three coupled changes in one bump (plan 2c):
///   (a) `SymbolBatch.path_seq: u64` -- a PER-PATH monotonic batch sequence,
///       stamped beside the global `batch_seq` by the sender's one
///       sequencer (`net::BatchCounter::next`). The receiver's per-path gap
///       tracker (`PathBatchTracker`) keys on it. Through v8 the tracker read
///       gaps in the global `batch_seq`, so at N >= 2 every other path's
///       batches counted as this path's losses (ε̂ ≈ 0.5 at 50/50, 0.74 at
///       share 0.1). `batch_seq` stays global: the block-mode ARQ ledger is
///       keyed on it through `Ack.batch_seq`. Compact frame: one varint
///       between `batch_seq` and `eta_rel_us`.
///   (b) `WindowAck.received_up_to` -> `next_expected`: the COUNT of the
///       contiguous delivered prefix (the first seq not yet delivered).
///       `0` means nothing delivered; v8's `received_up_to = 0` meant both
///       "nothing delivered" and "seq 0 delivered", so a delivered seq 0 was
///       never acked or pruned, a held seq 0 read as delivered, and a lost
///       seq 0 needed a SACK heuristic.
///   (c) `WindowAck.received_above: u32` -- the number of DISTINCT seqs the
///       receiver has at or above `next_expected` (pooled across paths, on
///       every ack including the timer ones). The SACK list is an honest
///       prefix capped at `MAX_SACK_RANGES`, so at a stalled frontier with
///       more received runs than one report can name, the sender's store
///       gate never released past the cap. The count lets the gate converge
///       (`net::store_released_for_gate`).
/// v10: one framing for every source symbol (ADR-0078, engine defect F2).
///   (a) A source symbol is `[u16 LE length][bytes]` repeated, the zero padding
///       being the terminator (`net::framing::put_packet` / `read_packets`; v13 adds a flow stamp).
///       One-packet and packed symbols are the same format, so the receiver no
///       longer has to be told which a sender uses. v9 Realtime symbols were
///       BE-packed and read with a flag carried by one unreliable datagram; a
///       v9 peer misreads a v10 packed symbol, hence the bump. A one-packet
///       symbol (every Bulk and Auto source symbol) is byte-identical to v9's.
///   (b) `ControlMessage::WindowStart` loses `packed` (no receive-side mode bit)
///       and `symbol_size` (the reliable handshake is its one source). The
///       variant keeps its place, so no later control tag is renumbered.
///   (c) `Handshake.symbol_size` is the sender's real symbol size (512 at
///       Realtime, 1200 at Bulk and Auto). Through v9 it was a constant 1200.
/// v11: `Handshake` gains `session_token` (16 B) and `rejoin_proof` (32 B)
///   (ADR-0085: session binding for leg rejoin); TLS early data is off. Only the
///   Handshake layout changes; every other message is v10's.
/// v12: the pre-shared key (ADR-0088). Same layout as v11; a new session's
///   `rejoin_proof` is `HMAC(psk, 0x01 || exporter)` both ways instead of zero
///   (a token's proof is `HMAC(token, 0x02 || exporter)`: the domain byte keeps
///   the two keys' proofs apart), so a v11 peer would be refused as a bad
///   proof: the bump makes it a clean version refusal instead.
/// v13: per-packet flow stamp (f u16, k u64) in the source framing, ADR-0096: a packet is
///   `[u16 len][u16 f][u64 k][bytes]`, 12 B of header, and the TUN MTU clamp follows
///   (`symbol_size - 14`). A v12 peer would misread every packed symbol, hence the bump.
///   Also reserves `ControlMessage::WindowFloor { floor }` (sender -> receiver, unsent in v13)
///   for the give-up slice.
/// v14: same layout as v13 (ADR-0099). A v13 peer built before ADR-0098 ignores `WindowFloor`, so a
///   sender at a finite delivery price (Realtime's named point, λ = 124) would stall it on its first
///   give-up; the bump turns that stall into a clean version refusal.
/// Both `Handshake::deserialize` and `WireMessage::deserialize` hard-refuse a
/// version mismatch, so mixed versions fail cleanly at handshake instead of
/// silently mis-parsing control traffic. (The compact DATA frame carries no
/// version: a peer only ever sends it after a successful handshake.)
pub const PROTOCOL_VERSION: u32 = 14;
/// Magic bytes for wire format identification.
pub const WIRE_MAGIC: [u8; 4] = *b"RPTQ";

/// Compact DATA frame tag (v5). Must stay distinct from the bincode magic's
/// first byte b'R' (0x52) — the receive path classifies on byte 0.
pub const COMPACT_DATA_TAG: u8 = 0xC1;

// ── LEB128 varints for the compact frame ────────────────────────────────
fn write_varint<B: BufMut>(buf: &mut B, mut v: u64) {
    loop {
        let b = (v & 0x7f) as u8;
        v >>= 7;
        if v == 0 {
            buf.put_u8(b);
            return;
        }
        buf.put_u8(b | 0x80);
    }
}

fn read_varint(data: &[u8], pos: &mut usize) -> Option<u64> {
    let mut v: u64 = 0;
    let mut shift = 0u32;
    loop {
        let b = *data.get(*pos)?;
        *pos += 1;
        if shift >= 64 {
            return None; // overflow — malformed
        }
        v |= ((b & 0x7f) as u64) << shift;
        if b & 0x80 == 0 {
            return Some(v);
        }
        shift += 7;
    }
}

fn backend_to_u8(b: FecBackend) -> u8 {
    match b {
        FecBackend::RaptorQ => 0,
        FecBackend::ReedSolomon => 2,
        FecBackend::Rlc => 3,
    }
}

fn backend_from_u8(v: u8) -> Option<FecBackend> {
    Some(match v {
        0 => FecBackend::RaptorQ,
        2 => FecBackend::ReedSolomon,
        3 => FecBackend::Rlc,
        _ => return None,
    })
}

/// Serialize a one-symbol batch as a compact DATA frame (v5).
/// Returns None for multi-symbol batches (block-mode
/// drains keep bincode framing). Layout:
///
///   [tag 0xC1][flags: bit0 = is_repair, bits1-2 = backend]
///   [varint path_id][varint block_id][varint payload_id]
///   [varint send_timestamp_us][varint batch_seq][varint path_seq]
///   [varint eta_rel_us][payload to the datagram end]
///
/// The payload length is the datagram boundary — both 8-byte bincode
/// length fields (Vec len + data len), the 4-byte enum tags, and the 8-byte
/// magic+version header are gone: ~14–16 B total vs 65.
pub fn serialize_data_compact(batch: &SymbolBatch) -> Option<Vec<u8>> {
    if batch.symbols.len() != 1 {
        return None;
    }
    let sym = &batch.symbols[0];
    let mut buf = Vec::with_capacity(24 + sym.data.len());
    write_data_compact(
        &mut buf,
        sym,
        batch.send_timestamp_us,
        batch.batch_seq,
        batch.path_seq,
        batch.path_id,
        batch.eta_rel_us,
    );
    Some(buf)
}

/// Upper bound on the compact header: tag + flags + 7 varints (path_id and
/// eta ≤ 5 bytes each, the four u64 fields ≤ 10 each).
pub const COMPACT_HEADER_MAX: usize = 2 + 5 + 10 + 5 + 10 + 10 + 10 + 5;

/// The one compact DATA frame writer (the layout documented on
/// [`serialize_data_compact`]), over any `BufMut` — the `Vec` of the batch
/// API or the window sender's arena.
fn write_data_compact<B: BufMut>(
    buf: &mut B,
    sym: &WireSymbol,
    send_timestamp_us: u64,
    batch_seq: u64,
    path_seq: u64,
    path_id: u32,
    eta_rel_us: u32,
) {
    buf.put_u8(COMPACT_DATA_TAG);
    buf.put_u8((sym.is_repair as u8) | (backend_to_u8(sym.backend) << 1));
    write_varint(buf, path_id as u64);
    write_varint(buf, sym.block_id);
    write_varint(buf, sym.payload_id as u64);
    write_varint(buf, send_timestamp_us);
    write_varint(buf, batch_seq);
    // v9: the per-path batch sequence (the receiver's loss-gap key).
    write_varint(buf, path_seq);
    // v8: the sender's own delivery-time prediction for this batch, us,
    // relative to `send_timestamp_us`. 0 = no prediction (one byte).
    write_varint(buf, eta_rel_us as u64);
    buf.put_slice(&sym.data);
}

/// Arena chunk for [`serialize_symbol_compact_in`]: one allocation carries
/// ~50 full-size frames instead of one each.
pub const WIRE_ARENA_CHUNK: usize = 64 * 1024;

/// The compact frame of the one-symbol batch
/// `SymbolBatch::new(vec![sym], send_timestamp_us, seqs, path_id).with_eta(eta_rel_us)`
/// — byte-identical to [`serialize_data_compact`] on that batch — written
/// into the caller's arena and split off as a frozen `Bytes`: no
/// `SymbolBatch`, no symbol clone, and no per-frame allocation (the arena
/// is refilled with a fresh [`WIRE_ARENA_CHUNK`] only when its spare
/// capacity runs out; a chunk is freed when the last frame carved from it
/// is dropped by quinn).
pub fn serialize_symbol_compact_in(
    arena: &mut BytesMut,
    sym: &WireSymbol,
    send_timestamp_us: u64,
    seqs: (u64, u64),
    path_id: u32,
    eta_rel_us: u64,
) -> Bytes {
    let need = COMPACT_HEADER_MAX + sym.data.len();
    if arena.capacity() - arena.len() < need {
        *arena = BytesMut::with_capacity(WIRE_ARENA_CHUNK.max(need));
    }
    let (batch_seq, path_seq) = seqs;
    // `SymbolBatch::with_eta`'s saturation, so the field is the same u32.
    let eta = eta_rel_us.min(u32::MAX as u64) as u32;
    write_data_compact(arena, sym, send_timestamp_us, batch_seq, path_seq, path_id, eta);
    arena.split().freeze()
}

fn parse_data_compact(data: &[u8]) -> Result<WireMessage, bincode::Error> {
    let err = |m: &str| Box::new(bincode::ErrorKind::Custom(m.into()));
    if data.len() < 8 || data[0] != COMPACT_DATA_TAG {
        return Err(err("not a compact data frame"));
    }
    let flags = data[1];
    let is_repair = flags & 1 != 0;
    let backend =
        backend_from_u8((flags >> 1) & 0x7).ok_or_else(|| err("bad compact backend"))?;
    let mut pos = 2usize;
    let path_id = read_varint(data, &mut pos).ok_or_else(|| err("compact truncated"))?;
    let block_id = read_varint(data, &mut pos).ok_or_else(|| err("compact truncated"))?;
    let payload_id = read_varint(data, &mut pos).ok_or_else(|| err("compact truncated"))?;
    let send_ts = read_varint(data, &mut pos).ok_or_else(|| err("compact truncated"))?;
    let batch_seq = read_varint(data, &mut pos).ok_or_else(|| err("compact truncated"))?;
    // v9: the per-path batch sequence.
    let path_seq = read_varint(data, &mut pos).ok_or_else(|| err("compact truncated"))?;
    // v8: the ETA varint. Unconditional -- there is one compact layout per
    // protocol version and the handshake refuses a mismatch.
    let eta_rel_us = read_varint(data, &mut pos).ok_or_else(|| err("compact truncated"))?;
    if path_id > u32::MAX as u64 || payload_id > u32::MAX as u64 || eta_rel_us > u32::MAX as u64 {
        return Err(err("compact field overflow"));
    }
    Ok(WireMessage::Data(SymbolBatch {
        symbols: vec![WireSymbol {
            block_id,
            payload_id: payload_id as u32,
            is_repair,
            data: Bytes::copy_from_slice(&data[pos..]),
            backend,
        }],
        send_timestamp_us: send_ts,
        batch_seq,
        path_seq,
        path_id: path_id as u32,
        eta_rel_us: eta_rel_us as u32,
    }))
}

/// Handshake message exchanged on connection.
///
/// **v11 (ADR-0085):** `session_token` and `rejoin_proof` (48 B). The server's reply to a new session
/// carries the token (once, never again, never logged); every other Handshake carries a zero token.
/// **v12 (ADR-0088):** every `rejoin_proof` is an exporter-bound HMAC: keyed by the pre-shared key in a new
/// session's two Handshakes (domain byte 1), by the token in every later one (domain byte 2). `Debug` redacts both.
#[derive(Clone, Serialize, Deserialize)]
pub struct Handshake {
    pub version: u32,
    pub max_block_size: u32,
    pub symbol_size: u16,
    pub path_id: u32,
    pub session_token: [u8; 16],
    pub rejoin_proof: [u8; 32],
}

impl std::fmt::Debug for Handshake {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Handshake")
            .field("version", &self.version)
            .field("max_block_size", &self.max_block_size)
            .field("symbol_size", &self.symbol_size)
            .field("path_id", &self.path_id)
            .field("session_token", &if self.session_token == [0; 16] { "none" } else { "<redacted>" })
            .field("rejoin_proof", &if self.rejoin_proof == [0; 32] { "none" } else { "<redacted>" })
            .finish()
    }
}

impl Handshake {
    pub fn serialize(&self) -> Result<Vec<u8>, bincode::Error> {
        let mut data = Vec::new();
        data.extend_from_slice(&WIRE_MAGIC);
        data.extend_from_slice(&PROTOCOL_VERSION.to_be_bytes());
        data.extend(bincode::serialize(self)?);
        Ok(data)
    }

    pub fn deserialize(data: &[u8]) -> anyhow::Result<Self> {
        if data.len() < 8 {
            anyhow::bail!("handshake too short");
        }
        if &data[..4] != &WIRE_MAGIC {
            anyhow::bail!("invalid handshake magic");
        }
        let version = u32::from_be_bytes([data[4], data[5], data[6], data[7]]);
        if version != PROTOCOL_VERSION {
            anyhow::bail!("protocol version mismatch: expected {PROTOCOL_VERSION}, got {version}");
        }
        Ok(bincode_options().deserialize(&data[8..])?)
    }
}

/// A batch of symbols sent over a path.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SymbolBatch {
    /// Symbols in this batch
    pub symbols: Vec<WireSymbol>,
    /// Sending timestamp (microseconds since connection epoch) — sender's clock
    pub send_timestamp_us: u64,
    /// GLOBAL batch sequence number: one counter across every path (the
    /// sender's `BatchCounter`). It keys the block-mode ARQ ledger (echoed
    /// in `ControlMessage::Ack.batch_seq`). It is NOT a per-path sequence --
    /// at N >= 2 a path sees gaps in it that are other paths' batches, so
    /// loss detection must not read it (that was the pre-v9 defect).
    pub batch_seq: u64,
    /// **v9 -- the per-path monotonic batch sequence**: 0, 1, 2, ... on each
    /// `path_id` independently, stamped by the same sequencer call as
    /// `batch_seq`. The receiver's `PathBatchTracker` reads loss from gaps
    /// in it, so a path's ε̂ is its own and independent of the striping
    /// share.
    pub path_seq: u64,
    /// The path this batch was sent on (receiver keys its per-path
    /// `path_seq` gap tracking and loss estimation off it).
    pub path_id: u32,
    /// **v8 -- the sender's own delivery prediction**, us, relative to
    /// `send_timestamp_us`: the placement law's `E_i` (wire base) of the path the
    /// placement law just picked, stamped at the placement lock.
    ///
    /// **0 is the "no prediction" sentinel**, the `cum_received` convention.
    /// Every emitter other than the window source path leaves it 0 today, and
    /// the receiver's `[ETA]` gauge reports that bind fraction on its face
    /// rather than dropping the samples silently -- an absent prediction and a
    /// predicted-zero delivery are not the same reading, and a prediction of
    /// exactly 0 us is physically impossible (the load term carries
    /// `srtt_i/2 > 0` at every path that has ever been measured).
    ///
    /// Read by nothing in the data plane. It feeds two gauges and no law.
    pub eta_rel_us: u32,
}

impl SymbolBatch {
    /// The batch constructor every emission site goes through, so a future
    /// envelope field is one edit instead of eleven. `eta_rel_us` defaults to
    /// the 0 sentinel -- a site that has a prediction adds it with
    /// [`Self::with_eta`], which is the only way the field is ever nonzero.
    ///
    /// `seqs` is `(batch_seq, path_seq)` exactly as the sender's sequencer
    /// (`net::BatchCounter::next(path_id)`) returns it -- one argument, so no
    /// site can stamp one sequence and forget the other (a defaulted
    /// `path_seq` would read as a gap-free, loss-free path forever).
    pub fn new(
        symbols: Vec<WireSymbol>,
        send_timestamp_us: u64,
        seqs: (u64, u64),
        path_id: u32,
    ) -> Self {
        let (batch_seq, path_seq) = seqs;
        Self { symbols, send_timestamp_us, batch_seq, path_seq, path_id, eta_rel_us: 0 }
    }

    /// Stamp the sender's own delivery prediction (us, relative to
    /// `send_timestamp_us`). Saturating: the field is a `u32` and a
    /// prediction beyond ~71 min is pinned rather than wrapped.
    pub fn with_eta(mut self, eta_rel_us: u64) -> Self {
        self.eta_rel_us = eta_rel_us.min(u32::MAX as u64) as u32;
        self
    }
}

/// Control messages exchanged between peers.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum ControlMessage {
    /// Announce encoding parameters for a new block (sender → receiver).
    BlockStart {
        params: EncodingParams,
        transfer_length: u64,
        backend: FecBackend,
    },

    /// Acknowledge received symbols (receiver → sender).
    Ack {
        block_id: u64,
        /// The `batch_seq` of the SymbolBatch this Ack covers (v4, P8).
        /// Keys the sender's per-batch ledger: sent-vs-received diff tells
        /// the sender exactly which symbols died, one RTT after sending.
        batch_seq: u64,
        /// Which payload_ids were received
        received_ids: Vec<u32>,
        /// Echo the sender's timestamp for RTT calculation (sender's clock, not receiver's)
        echo_send_timestamp_us: u64,
        /// How many symbols the receiver expected (from batch_seq gaps)
        expected_count: u32,
        /// How many symbols actually received
        received_count: u32,
    },

    /// Report block decode success/failure (receiver → sender).
    BlockResult {
        block_id: u64,
        success: bool,
        symbols_received: u32,
        symbols_needed: u32,
    },

    /// Path quality report (RTCP-style, bidirectional).
    PathReport {
        path_id: u32,
        loss_rate: f64,
        avg_rtt_us: u64,
        throughput_bps: f64,
        /// Interarrival jitter in microseconds (RFC 3550 A.8)
        jitter_us: u64,
        /// Cumulative symbols sent on this path
        symbols_sent: u64,
        /// Cumulative symbols received on this path
        symbols_received: u64,
    },

    /// Keepalive / path probe.
    Ping { timestamp_us: u64 },
    Pong { echo_timestamp_us: u64 },

    /// Graceful shutdown notification.
    Shutdown,

    /// Announce that the sender is entering sliding-window FEC mode (log
    /// only: the receiver reads every symbol with the one framing, and the
    /// symbol size travels in the reliable handshake, v10).
    WindowStart { backend: FecBackend },

    /// Acknowledge received window-mode symbols with SACK (receiver → sender).
    ///
    /// Per-packet ACK with selective acknowledgment ranges, RTT echo,
    /// jitter, and cumulative received count. See paper §2.2.
    WindowAck {
        /// **v9** -- the count of the contiguous delivered prefix: every seq
        /// `< next_expected` has been received or recovered AND handed to the
        /// consumer; `next_expected` itself has not. `0` = nothing delivered.
        /// (v8's `received_up_to` was the highest delivered seq, so `0` was
        /// ambiguous between "nothing" and "seq 0".)
        next_expected: u64,
        /// Selective ACK: received ranges at or above `next_expected`,
        /// inclusive, ascending, disjoint -- an honest PREFIX of the received
        /// runs, capped at `MAX_SACK_RANGES` (seqs above the last range are
        /// "not reported", never "missing").
        sack_ranges: Vec<(u64, u64)>,
        /// Echo the sender's timestamp for RTT measurement (sender's clock).
        echo_send_timestamp_us: u64,
        /// Interarrival jitter in microseconds (RFC 3550 A.8).
        jitter_us: u32,
        /// Running total of symbols received (self-healing reliability metric).
        cumulative_received: u64,
        /// v6: the receiver's per-path cumulative expected-symbol counter
        /// (`PathBatchTracker::total_expected` — batch-gap derived). Paired
        /// with `cum_received` below, this is the entire payload of the
        /// per-batch `ControlMessage::Ack`, carried here so window mode can
        /// merge two control datagrams into one. The sender diffs it against
        /// a per-path cursor to recover `(expected, received)` for the loss
        /// estimator and the in-flight release — identical totals to the
        /// separate `Ack`, and robust to a dropped ack (the next one carries
        /// the whole delta).
        cum_expected: u64,
        /// v6: the receiver's per-path cumulative received-symbol counter
        /// (`PathBatchTracker::total_received`). See `cum_expected`.
        ///
        /// **Zero is the "no counter payload" sentinel**, exactly parallel to
        /// the existing `echo_send_timestamp_us == 0` timer-ack sentinel: the
        /// two timer-driven `WindowAck` sites (hole re-advertisement and
        /// hold-expiry unwedge) broadcast one message to every live path and
        /// therefore cannot carry a per-path counter. A data-triggered ack
        /// always reports at least the symbol that triggered it, so a real
        /// counter payload is never 0.
        cum_received: u64,
        /// **v9** -- the number of DISTINCT seqs the receiver holds at or
        /// above `next_expected` (received, recovered or held for the
        /// consumer; pooled across paths). Carried on every WindowAck,
        /// including the timer-driven ones: it is a connection-wide count,
        /// not a per-path counter, so it needs no sentinel. Uncapped where
        /// the SACK list is capped: the sender's store gate uses it to
        /// release the received seqs beyond the SACK prefix. Saturates at
        /// `u32::MAX`.
        received_above: u32,
    },

    /// Sender signals backend switch at a window flush point (sender → receiver).
    ///
    /// Never sent by this binary (there is no mid-stream FEC backend
    /// switching). The variant and its receive arm are kept deliberately as a
    /// hostile-peer / future-version guard: an inbound `WindowSwitch` is
    /// warned about and ignored rather than silently mis-parsed. Do not
    /// delete without a version bump.
    WindowSwitch {
        /// Last source sequence number under the old backend.
        flush_seq: u64,
        /// The new FEC backend to switch to.
        new_backend: FecBackend,
        /// Symbol size for the new backend.
        symbol_size: u16,
    },

    /// Per-generation deficit feedback (receiver → sender, generation coding
    /// mode; paper §5.8). For each in-flight / frontier generation the receiver
    /// still needs, carries `(anchor, deficit)` where `anchor` is the
    /// generation's stable coding anchor (= `window_start`, a multiple of the
    /// generation size) and `deficit = K_g − rank_g` is how many more independent
    /// coded symbols that generation needs to decode. This closes the rateless-
    /// with-feedback loop: the sender emits exactly the residual deficit for each
    /// generation (bounding recovery — no bursty flood) while a stalled frontier
    /// generation keeps a nonzero deficit until it decodes (funding it), which
    /// the feedback-free cumulative-ack proxy could not do simultaneously.
    GenerationDeficit {
        /// `(generation_anchor, residual_deficit)` for the frontier generations.
        deficits: Vec<(u64, u32)>,
    },

    /// **v8 -- the receiver-seat repair request** (paper §7.6, receiver ->
    /// sender). Instead of "resend seq s" (which a false repair can express)
    /// the receiver says "over this span I need this many more independent
    /// equations", which a false repair cannot express at all.
    ///
    /// Appended after `GenerationDeficit` and never to be reordered -- the
    /// bincode fixint variant tag is the declaration index (see the v7 note
    /// on `PROTOCOL_VERSION`).
    ///
    /// **Nothing sends this in v8.** The receive arm counts it
    /// (`repair_request_ignored()`) and returns; the request-law and
    /// rank-feedback arms will construct it without a second version bump.
    RepairRequest {
        /// `(start, count, deficit)` per requested span: the span
        /// `[start, start + count)` and how many more independent coded
        /// symbols over it the receiver still needs. `deficit = 1` over a
        /// one-seq span is exactly today's per-seq copy request, so the
        /// shipped machine is the `m = 1` corner of this message rather than
        /// a different one.
        spans: Vec<(u64, u16, u32)>,
        /// Why the request fired -- the `[FCAUSE]` class vocabulary, carried
        /// as a plain `u8` so a future cause never renumbers a variant.
        cause: u8,
    },

    /// **v13 -- the give-up floor** (sender -> receiver): every source seq
    /// below `floor` will never be sent again, so the receiver may pass it.
    /// Appended after `RepairRequest` and never to be reordered (bincode
    /// fixint tag = declaration index).
    ///
    /// **Nothing sends this in v13.** It is reserved in this bump for the
    /// give-up slice of the three-knobs design (ADR-0096), so that slice
    /// needs no v14; its two-path form is not yet derived. The receive arm
    /// ignores it.
    WindowFloor { floor: u64 },
}

/// Top-level wire message.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum WireMessage {
    Data(SymbolBatch),
    Control(ControlMessage),
}

impl WireMessage {
    pub fn serialize(&self) -> Result<Vec<u8>, bincode::Error> {
        // One exact-size allocation, serialized in place (no intermediate Vec).
        let body = bincode::serialized_size(self)? as usize;
        let mut data = Vec::with_capacity(WIRE_MAGIC.len() + 4 + body);
        data.extend_from_slice(&WIRE_MAGIC);
        data.extend_from_slice(&PROTOCOL_VERSION.to_be_bytes());
        bincode::serialize_into(&mut data, self)?;
        Ok(data)
    }

    pub fn deserialize(data: &[u8]) -> Result<Self, bincode::Error> {
        // v5 compact DATA frame: classified on byte 0 (0xC1 is dead space
        // under the 'R' magic — unconditional receive support, byte-identical
        // for all bincode-framed traffic).
        if data.first() == Some(&COMPACT_DATA_TAG) {
            return parse_data_compact(data);
        }
        if data.len() < 8 {
            return Err(Box::new(bincode::ErrorKind::Custom(
                "message too short for header".into(),
            )));
        }
        if &data[..4] != &WIRE_MAGIC {
            return Err(Box::new(bincode::ErrorKind::Custom(
                "invalid magic bytes — not a raptorpath message".into(),
            )));
        }
        let version = u32::from_be_bytes([data[4], data[5], data[6], data[7]]);
        if version != PROTOCOL_VERSION {
            return Err(Box::new(bincode::ErrorKind::Custom(
                format!("protocol version mismatch: expected {PROTOCOL_VERSION}, got {version}"),
            )));
        }
        let msg: Self = bincode_options().deserialize(&data[8..])?;

        // Post-deserialization validation: reject oversized collections
        match &msg {
            WireMessage::Data(batch) => {
                if batch.symbols.len() > MAX_SYMBOLS_PER_BATCH {
                    return Err(Box::new(bincode::ErrorKind::Custom(format!(
                        "symbol batch too large: {} > {}",
                        batch.symbols.len(),
                        MAX_SYMBOLS_PER_BATCH
                    ))));
                }
            }
            WireMessage::Control(ControlMessage::Ack { received_ids, .. }) => {
                if received_ids.len() > MAX_ACK_IDS {
                    return Err(Box::new(bincode::ErrorKind::Custom(format!(
                        "ack received_ids too large: {} > {}",
                        received_ids.len(),
                        MAX_ACK_IDS
                    ))));
                }
            }
            WireMessage::Control(ControlMessage::GenerationDeficit { deficits }) => {
                // Only the M frontier generations are ever reported (M ~ 2–4);
                // reject anything absurd as a malformed/hostile message.
                if deficits.len() > MAX_ACK_IDS {
                    return Err(Box::new(bincode::ErrorKind::Custom(format!(
                        "generation deficits too large: {} > {}",
                        deficits.len(),
                        MAX_ACK_IDS
                    ))));
                }
            }
            _ => {}
        }

        Ok(msg)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sym(
        block_id: u64,
        payload_id: u32,
        is_repair: bool,
        backend: FecBackend,
        n: usize,
    ) -> WireSymbol {
        WireSymbol {
            block_id,
            payload_id,
            is_repair,
            data: (0..n).map(|i| (i % 251) as u8).collect(),
            backend,
        }
    }

    /// The compact frame round-trips bit-exactly into the same SymbolBatch
    /// the bincode path would deliver — for source and
    /// repair symbols, every backend, and boundary field values.
    #[test]
    fn compact_data_frame_roundtrip_is_exact() {
        for (backend, is_repair) in [
            (FecBackend::Rlc, false),
            (FecBackend::Rlc, true),
            (FecBackend::RaptorQ, false),
            (FecBackend::ReedSolomon, false),
        ] {
            let batch = SymbolBatch::new(
                vec![sym(u64::MAX / 3, u32::MAX, is_repair, backend, 1200)],
                123_456_789_012,
                (987_654, 123_457),
                7,
            )
            // v8: a nonzero eta must survive the compact frame; the 0
            // sentinel is pinned separately below.
            .with_eta(31_415);
            let buf = serialize_data_compact(&batch).expect("one-symbol batch");
            assert_eq!(buf[0], COMPACT_DATA_TAG);
            let msg = WireMessage::deserialize(&buf).expect("compact parse");
            match msg {
                WireMessage::Data(b) => {
                    assert_eq!(b.path_id, batch.path_id);
                    assert_eq!(b.batch_seq, batch.batch_seq);
                    assert_eq!(b.path_seq, batch.path_seq, "v9 path_seq must survive");
                    assert_eq!(b.send_timestamp_us, batch.send_timestamp_us);
                    assert_eq!(b.eta_rel_us, batch.eta_rel_us, "v8 ETA must survive");
                    assert_eq!(b.symbols.len(), 1);
                    let (a, e) = (&b.symbols[0], &batch.symbols[0]);
                    assert_eq!(a.block_id, e.block_id);
                    assert_eq!(a.payload_id, e.payload_id);
                    assert_eq!(a.is_repair, e.is_repair);
                    assert_eq!(a.backend, e.backend);
                    assert_eq!(a.data, e.data);
                }
                _ => panic!("compact frame must parse as Data"),
            }
        }
    }

    /// The derivation's overhead claim, held as a law: compact framing for
    /// a typical mid-transfer symbol is <= 24 B (vs 65 bincode) and the tag
    /// never collides with the bincode magic's first byte.
    #[test]
    fn compact_frame_overhead_is_bounded_and_tag_disjoint() {
        assert_ne!(COMPACT_DATA_TAG, WIRE_MAGIC[0]);
        let batch = SymbolBatch::new(
            vec![sym(50_000, 0, false, FecBackend::Rlc, 1200)],
            30_000_000_000, // ~8.3 h session, worst plausible
            (100_000, 100_000), // v9: a single-path session's path_seq = batch_seq
            1,
        )
        // v8 worst case for the overhead bound: the widest ETA varint the
        // field can hold (u32::MAX us ~ 71 min => 5 bytes).
        .with_eta(u32::MAX as u64);
        let buf = serialize_data_compact(&batch).unwrap();
        let overhead = buf.len() - 1200;
        assert!(
            overhead <= 32,
            "compact overhead {overhead} B exceeds the derivation bound \
             (24 B through v7 + <= 5 B for the v8 ETA varint + <= 3 B for \
             the v9 path_seq varint at a 100k-batch path)"
        );
        // Bincode framing for the same batch (magic+version+bincode).
        let legacy = WireMessage::Data(batch).serialize().unwrap();
        assert!(
            legacy.len() - 1200 >= 60,
            "legacy framing measured {} B — the derivation's 65-B claim moved",
            legacy.len() - 1200
        );
    }

    /// Multi-symbol batches (block-mode drains) refuse compact framing —
    /// scope is the window-mode one-symbol datagram path.
    #[test]
    fn compact_refuses_multi_symbol_batches() {
        let batch = SymbolBatch::new(
            vec![
                sym(1, 0, false, FecBackend::Rlc, 100),
                sym(2, 1, false, FecBackend::Rlc, 100),
            ],
            1,
            (1, 1),
            0,
        );
        assert!(serialize_data_compact(&batch).is_none());
    }

    /// Bincode frames still parse unchanged (byte-identical receive path for
    /// all bincode traffic), and malformed/truncated compact frames error
    /// instead of panicking.
    #[test]
    fn legacy_parse_unchanged_and_compact_truncation_safe() {
        let batch = SymbolBatch::new(vec![sym(9, 3, true, FecBackend::Rlc, 64)], 42, (7, 3), 2);
        let legacy = WireMessage::Data(batch).serialize().unwrap();
        assert_eq!(&legacy[..4], &WIRE_MAGIC);
        assert!(WireMessage::deserialize(&legacy).is_ok());
        // Truncations of a compact frame must all error cleanly.
        let full = serialize_data_compact(&SymbolBatch::new(
            vec![sym(1000, 1, false, FecBackend::Rlc, 32)],
            5_000_000,
            (3, 3),
            0,
        ))
        .unwrap();
        // QUIC datagrams deliver atomically, so truncation is a hostile-
        // input concern: the sub-header region must error cleanly (beyond
        // it a shorter buffer is a legal shorter payload).
        for cut in 0..8 {
            assert!(
                WireMessage::deserialize(&full[..cut]).is_err(),
                "truncated compact frame (len {cut}) must not parse"
            );
        }
        // A bad backend index errors.
        let mut bad = full.clone();
        bad[1] = 0x7 << 1;
        assert!(WireMessage::deserialize(&bad).is_err());
    }

    /// Varint round-trip across the value spectrum.
    #[test]
    fn varint_roundtrip() {
        for v in [0u64, 1, 127, 128, 300, 16_383, 16_384, u32::MAX as u64, u64::MAX] {
            let mut buf = Vec::new();
            write_varint(&mut buf, v);
            let mut pos = 0;
            assert_eq!(read_varint(&buf, &mut pos), Some(v));
            assert_eq!(pos, buf.len());
        }
        // Truncated varint reads None, never panics.
        let mut buf = Vec::new();
        write_varint(&mut buf, u64::MAX);
        let mut pos = 0;
        assert_eq!(read_varint(&buf[..buf.len() - 1], &mut pos), None);
    }

    // -- v8/v9 pins ------------------------------------------------------

    /// The version itself: pinned here and in the handshake test below so
    /// moving it is a deliberate two-line edit, never a silent bump.
    #[test]
    fn protocol_version_is_fourteen() {
        assert_eq!(PROTOCOL_VERSION, 14, "the wire version moved without its pin");
    }

    /// **The compact layout, byte by byte.** The v9 `path_seq` varint sits
    /// right after `batch_seq`, and the v8 ETA varint after it, before the
    /// payload; the ETA 0 sentinel costs exactly one byte -- so the "no
    /// prediction" case pays 1 B, not 4.
    #[test]
    fn compact_layout_places_path_seq_then_eta_after_batch_seq() {
        let base = SymbolBatch::new(vec![sym(3, 4, false, FecBackend::Rlc, 8)], 5, (6, 2), 1);
        let zero = serialize_data_compact(&base).unwrap();
        let one = serialize_data_compact(&base.clone().with_eta(1)).unwrap();
        let wide = serialize_data_compact(&base.clone().with_eta(300)).unwrap();
        assert_eq!(one.len(), zero.len(), "a 1-byte varint either way");
        assert_eq!(wide.len(), zero.len() + 1, "300 us needs a second varint byte");
        // Field order: tag, flags, path, block, payload, send_ts, batch_seq,
        // path_seq (v9), eta, payload bytes. The 0 sentinel is the byte
        // immediately before the payload.
        assert_eq!(zero[0], COMPACT_DATA_TAG);
        assert_eq!(
            &zero[..zero.len() - 8],
            &[COMPACT_DATA_TAG, 3 << 1, 1, 3, 4, 5, 6, 2, 0][..],
            "the compact v9 sub-header layout moved"
        );
        assert_eq!(&zero[zero.len() - 8..], &base.symbols[0].data[..]);
        // And the sentinel survives the round trip as a sentinel.
        match WireMessage::deserialize(&zero).unwrap() {
            WireMessage::Data(b) => {
                assert_eq!(b.eta_rel_us, 0);
                assert_eq!((b.batch_seq, b.path_seq), (6, 2), "the two sequences stay distinct");
            }
            _ => panic!("expected Data"),
        }
        match WireMessage::deserialize(&wide).unwrap() {
            WireMessage::Data(b) => assert_eq!(b.eta_rel_us, 300),
            _ => panic!("expected Data"),
        }
    }

    /// `with_eta` saturates rather than wrapping: a prediction past the
    /// field's range reads as the maximum, never as a small number.
    #[test]
    fn with_eta_saturates_at_u32_max() {
        let b = SymbolBatch::new(vec![], 0, (0, 0), 0).with_eta(u64::MAX);
        assert_eq!(b.eta_rel_us, u32::MAX);
        assert_eq!(SymbolBatch::new(vec![], 0, (0, 0), 0).eta_rel_us, 0, "the constructor's sentinel");
    }

    /// **The v8 control variant round-trips, and it was appended.** The
    /// second assertion is the one that matters: bincode fixint encodes the
    /// variant tag as the declaration index, so `RepairRequest` must decode
    /// at a tag strictly greater than `GenerationDeficit`'s. A reorder would
    /// make a v8 peer mis-parse every later control message.
    /// **The v13 reserved `WindowFloor` decodes, and it was appended** after
    /// `RepairRequest` (its fixint tag is the next declaration index).
    #[test]
    fn window_floor_roundtrips_and_sits_after_repair_request() {
        let msg = WireMessage::Control(ControlMessage::WindowFloor { floor: 0x0102_0304_0506_0708 });
        let bytes = msg.serialize().unwrap();
        match WireMessage::deserialize(&bytes).unwrap() {
            WireMessage::Control(ControlMessage::WindowFloor { floor }) => assert_eq!(floor, 0x0102_0304_0506_0708),
            other => panic!("expected WindowFloor, got {other:?}"),
        }
        let tag_of = |m: &WireMessage| -> u32 {
            let b = m.serialize().unwrap();
            u32::from_le_bytes(b[12..16].try_into().unwrap())
        };
        let rr = WireMessage::Control(ControlMessage::RepairRequest { spans: vec![], cause: 0 });
        assert_eq!(tag_of(&msg), tag_of(&rr) + 1, "WindowFloor must be the variant right after RepairRequest");
    }

    #[test]
    fn repair_request_roundtrips_and_sits_after_generation_deficit() {
        let msg = WireMessage::Control(ControlMessage::RepairRequest {
            spans: vec![(100, 8, 3), (250, 1, 1)],
            cause: 2,
        });
        let bytes = msg.serialize().unwrap();
        match WireMessage::deserialize(&bytes).unwrap() {
            WireMessage::Control(ControlMessage::RepairRequest { spans, cause }) => {
                assert_eq!(spans, vec![(100u64, 8u16, 3u32), (250, 1, 1)]);
                assert_eq!(cause, 2);
            }
            other => panic!("expected RepairRequest, got {other:?}"),
        }
        // The variant tag is the first 4 bytes of the bincode body, after
        // the 8-byte magic+version header and the 4-byte WireMessage tag.
        let tag_of = |m: &WireMessage| -> u32 {
            let b = m.serialize().unwrap();
            u32::from_le_bytes(b[12..16].try_into().unwrap())
        };
        let deficit = WireMessage::Control(ControlMessage::GenerationDeficit {
            deficits: vec![(0, 0)],
        });
        assert!(
            tag_of(&msg) > tag_of(&deficit),
            "RepairRequest ({}) must be APPENDED after GenerationDeficit ({}) --              a bincode variant tag IS its declaration index",
            tag_of(&msg),
            tag_of(&deficit),
        );
    }

    /// (ADR-0096) A v12 Handshake, built byte by byte, is refused with the version-mismatch error: the framing
    /// changed, so a v12 peer would misread every packed symbol.
    #[test]
    fn a_v12_handshake_is_refused() {
        let mut v12: Vec<u8> = Vec::new();
        v12.extend_from_slice(b"RPTQ");
        v12.extend_from_slice(&12u32.to_be_bytes());
        v12.extend_from_slice(&12u32.to_le_bytes());
        v12.extend_from_slice(&64u32.to_le_bytes());
        v12.extend_from_slice(&1200u16.to_le_bytes());
        v12.extend_from_slice(&0u32.to_le_bytes());
        v12.extend_from_slice(&[0u8; 16]);
        v12.extend_from_slice(&[0u8; 32]);
        let e = Handshake::deserialize(&v12).unwrap_err().to_string();
        assert!(e.contains("version mismatch: expected 14, got 12"), "{e}");
    }

    /// (ADR-0099) A v13 Handshake, built byte by byte (v13's layout is v14's), is refused with the
    /// version-mismatch error, and so is a v13 control message: a v13 peer ignores `WindowFloor`, so at
    /// Realtime's finite delivery price it would stall on the first give-up instead.
    #[test]
    fn a_v13_handshake_is_refused() {
        let mut v13: Vec<u8> = Vec::new();
        v13.extend_from_slice(b"RPTQ");
        v13.extend_from_slice(&13u32.to_be_bytes());
        v13.extend_from_slice(&13u32.to_le_bytes());
        v13.extend_from_slice(&64u32.to_le_bytes());
        v13.extend_from_slice(&512u16.to_le_bytes());
        v13.extend_from_slice(&0u32.to_le_bytes());
        v13.extend_from_slice(&[0u8; 16]);
        v13.extend_from_slice(&[0u8; 32]);
        let e = Handshake::deserialize(&v13).unwrap_err().to_string();
        assert!(e.contains("version mismatch: expected 14, got 13"), "{e}");
        // The same bytes at v14 parse: only the version differs.
        let mut v14 = v13.clone();
        v14[4..8].copy_from_slice(&14u32.to_be_bytes());
        v14[8..12].copy_from_slice(&14u32.to_le_bytes());
        assert!(Handshake::deserialize(&v14).is_ok(), "the v14 layout is v13's");
        let mut floor = WireMessage::Control(ControlMessage::WindowFloor { floor: 7 }).serialize().unwrap();
        floor[4..8].copy_from_slice(&13u32.to_be_bytes());
        assert!(WireMessage::deserialize(&floor).is_err(), "a v13 WindowFloor must be refused");
    }

    /// The handshake refuses a mismatch, pinned at v14 -- so a v13 peer (ignores `WindowFloor`, ADR-0099), a v12 peer, a v11 peer (no
    /// pre-shared key, ADR-0088), a v10 peer (whose Handshake has no token or
    /// proof, ADR-0085), a v9 peer (BE-packed Realtime symbols) and a v8 peer
    /// fail cleanly and loudly at the handshake instead of mis-parsing traffic.
    #[test]
    fn handshake_refuses_an_old_peer_at_v14() {
        let hs = test_handshake();
        let good = hs.serialize().unwrap();
        assert_eq!(u32::from_be_bytes(good[4..8].try_into().unwrap()), 14);
        assert!(Handshake::deserialize(&good).is_ok());
        for old in [13u32, 12, 11, 10, 9, 8] {
            let mut stale = good.clone();
            stale[4..8].copy_from_slice(&old.to_be_bytes());
            let e = Handshake::deserialize(&stale).unwrap_err().to_string();
            assert!(e.contains("version mismatch"), "v{old}: {e}");
            // And the data path refuses it too.
            let mut d = WireMessage::Control(ControlMessage::Shutdown).serialize().unwrap();
            d[4..8].copy_from_slice(&old.to_be_bytes());
            assert!(WireMessage::deserialize(&d).is_err(), "v{old} control must be refused");
        }
    }

    /// `serialize` (one sized allocation, `serialize_into`) emits exactly the bytes of the original
    /// (`bincode::serialize` into a header-prefixed Vec), with no spare capacity.
    #[test]
    fn serialize_bytes_equal_the_two_pass_encoding() {
        fn legacy(m: &WireMessage) -> Vec<u8> {
            let mut data = Vec::new();
            data.extend_from_slice(&WIRE_MAGIC);
            data.extend_from_slice(&PROTOCOL_VERSION.to_be_bytes());
            data.extend(bincode::serialize(m).unwrap());
            data
        }
        let batch = SymbolBatch::new(
            vec![sym(5, 9, false, FecBackend::Rlc, 1200), sym(5, 10, true, FecBackend::RaptorQ, 3)],
            123_456,
            (77, 3),
            2,
        )
        .with_eta(900);
        let msgs = [
            WireMessage::Data(batch),
            WireMessage::Control(ControlMessage::Shutdown),
            WireMessage::Control(ControlMessage::WindowStart { backend: FecBackend::Rlc }),
            WireMessage::Control(ControlMessage::RepairRequest { spans: vec![(1, 2, 3), (u64::MAX, 7, 9)], cause: 4 }),
            WireMessage::Control(ControlMessage::GenerationDeficit { deficits: vec![(0, 3), (64, 1)] }),
        ];
        for m in &msgs {
            let (new, old) = (m.serialize().unwrap(), legacy(m));
            assert_eq!(new, old, "{m:?}");
            assert_eq!(new.capacity(), new.len(), "the size pass is exact");
        }
    }

    fn test_handshake() -> Handshake {
        Handshake {
            version: PROTOCOL_VERSION,
            max_block_size: 64,
            symbol_size: 1200,
            path_id: 0,
            session_token: [0; 16],
            rejoin_proof: [0; 32],
        }
    }

    /// **The v14 Handshake, byte by byte** (golden): magic, version, then bincode fixint fields in
    /// declaration order, the token and the proof as bare arrays (no length prefix): 8 + 14 + 48 B.
    /// A v10 Handshake is the first 22 bytes. The v11 layout (ADR-0085); v12 (ADR-0088), v13 (ADR-0096)
    /// and v14 (ADR-0099) changed only the version (and v12 what the proof is keyed by).
    #[test]
    fn handshake_golden_bytes_v14() {
        let hs = Handshake {
            version: PROTOCOL_VERSION,
            max_block_size: 65536,
            symbol_size: 1200,
            path_id: 3,
            session_token: core::array::from_fn(|i| 0xA0 + i as u8),
            rejoin_proof: core::array::from_fn(|i| 0x10 + i as u8),
        };
        let bytes = hs.serialize().unwrap();
        let mut want: Vec<u8> = Vec::new();
        want.extend_from_slice(b"RPTQ");
        want.extend_from_slice(&14u32.to_be_bytes());
        want.extend_from_slice(&14u32.to_le_bytes()); // body `version` (bincode fixint, little-endian)
        want.extend_from_slice(&65536u32.to_le_bytes());
        want.extend_from_slice(&1200u16.to_le_bytes());
        want.extend_from_slice(&3u32.to_le_bytes());
        want.extend((0..16u8).map(|i| 0xA0 + i));
        want.extend((0..32u8).map(|i| 0x10 + i));
        assert_eq!(bytes, want);
        assert_eq!(bytes.len(), 8 + 14 + 48);
        let back = Handshake::deserialize(&bytes).unwrap();
        assert_eq!(back.session_token, hs.session_token);
        assert_eq!(back.rejoin_proof, hs.rejoin_proof);
        assert_eq!(back.path_id, 3);
    }

    /// A truncated v11 Handshake (a v10 body under a v11 header) is refused, never mis-read.
    #[test]
    fn handshake_without_token_and_proof_is_refused() {
        let good = test_handshake().serialize().unwrap();
        assert!(Handshake::deserialize(&good[..good.len() - 48]).is_err());
    }

    /// `Debug` never prints the token or the proof (ADR-0085: the token is never logged).
    #[test]
    fn handshake_debug_redacts_the_secrets() {
        let mut hs = test_handshake();
        hs.session_token = [0xAB; 16];
        hs.rejoin_proof = [0xCD; 32];
        let s = format!("{hs:?}");
        assert!(!s.contains("171") && !s.to_lowercase().contains("ab") && !s.contains("205"), "{s}");
        assert!(s.contains("redacted"));
    }

    /// **v10 `WindowStart { backend }` round-trips, and its body is the
    /// backend tag alone** -- no `packed` flag, no `symbol_size` (ADR-0078):
    /// it is exactly one fixint u32 longer than a unit variant of the same enum.
    #[test]
    fn window_start_carries_only_the_backend() {
        let ws = WireMessage::Control(ControlMessage::WindowStart { backend: FecBackend::Rlc })
            .serialize()
            .unwrap();
        let unit = WireMessage::Control(ControlMessage::Shutdown).serialize().unwrap();
        assert_eq!(ws.len(), unit.len() + 4, "WindowStart body = the 4-byte backend tag");
        match WireMessage::deserialize(&ws).unwrap() {
            WireMessage::Control(ControlMessage::WindowStart { backend }) => {
                assert_eq!(backend, FecBackend::Rlc)
            }
            other => panic!("WindowStart did not round-trip: {other:?}"),
        }
    }

    /// **The v9 WindowAck round-trips its two new meanings.** `next_expected
    /// = 0` (nothing delivered) and `next_expected = 1` (seq 0 delivered) are
    /// distinct values on the wire -- the ambiguity v8's `received_up_to = 0`
    /// carried -- and `received_above` survives beside a SACK list.
    #[test]
    fn window_ack_v9_roundtrips_next_expected_and_received_above() {
        let ack = |next_expected: u64, received_above: u32| {
            WireMessage::Control(ControlMessage::WindowAck {
                next_expected,
                sack_ranges: vec![(next_expected + 2, next_expected + 9)],
                echo_send_timestamp_us: 77,
                jitter_us: 5,
                cumulative_received: 11,
                cum_expected: 13,
                cum_received: 12,
                received_above,
            })
            .serialize()
            .unwrap()
        };
        assert_ne!(ack(0, 0), ack(1, 0), "nothing delivered != seq 0 delivered");
        match WireMessage::deserialize(&ack(1, 4_000_000)).unwrap() {
            WireMessage::Control(ControlMessage::WindowAck {
                next_expected,
                sack_ranges,
                received_above,
                ..
            }) => {
                assert_eq!(next_expected, 1);
                assert_eq!(sack_ranges, vec![(3, 10)]);
                assert_eq!(received_above, 4_000_000);
            }
            other => panic!("expected WindowAck, got {other:?}"),
        }
    }

    /// **The v9 bincode DATA frame carries `path_seq` beside `batch_seq`.**
    #[test]
    fn bincode_symbol_batch_roundtrips_path_seq() {
        let b = SymbolBatch::new(
            vec![sym(1, 2, false, FecBackend::Rlc, 16), sym(1, 3, true, FecBackend::Rlc, 16)],
            99,
            (1_000, 17),
            3,
        );
        match WireMessage::deserialize(&WireMessage::Data(b).serialize().unwrap()).unwrap() {
            WireMessage::Data(d) => {
                assert_eq!((d.batch_seq, d.path_seq, d.path_id), (1_000, 17, 3));
            }
            other => panic!("expected Data, got {other:?}"),
        }
    }
}
