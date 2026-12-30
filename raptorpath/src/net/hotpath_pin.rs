//! Behaviour pin for the window sender's per-symbol hot path (perf work on
//! allocation / copy / clock reads must be byte-identical).
//!
//! Pinned at the pure layer — no `RuntimeGates`, no transport, no clock, no
//! RNG — so the digests depend only on the code under test:
//!
//! * the source path: `frame_window_packet` → `WindowEncoder::add_source` →
//!   the one-symbol `SymbolBatch` → `serialize_data_compact` (wire v10
//!   compact framing) AND the bincode `WireMessage::Data` framing, for a
//!   scripted packet sequence whose lengths and envelope fields straddle the
//!   padding edge and every varint width boundary;
//! * the repair path: `generate_repair` / `generate_repair_range` /
//!   `get_source` / `advance` interleaved with the intake (RLC sliding
//!   window and the systematic generation encoder);
//! * the receiver's view: every compact frame parses back to the batch it
//!   was serialized from.
//!
//! The digests were captured on the untouched tree (main 773ca1c) before any
//! hot-path change. A deliberate wire-format change re-captures them
//! (`HOTPATH_PIN_PRINT=1` prints the live values) and must say so.

use sha2::{Digest, Sha256};

use crate::fec::{GenerationEncoder, RlcWindowEncoder, WindowEncoder, WireSymbol};
use crate::net::framing::{frame_window_packet, max_packet_len, Stamp, PKT_HEADER};
use crate::transport::{serialize_data_compact, SymbolBatch, WireMessage};

const T: u16 = 1200;

/// Scripted packet lengths: empty, tiny, mid, the padding edge (`max_packet_len(T)` = 1186
/// is the largest payload that fits) and oversize ones that `frame_window_packet` truncates.
const LENS: [usize; 9] = [0, 1, 63, 600, 1185, 1186, 1187, 1200, 1500];

/// The scripted flow stamp of packet `i` (v13): a few flows, a growing counter.
fn stamp(i: usize) -> Stamp {
    Stamp { flow: (i % 7) as u16 * 100, k: (i as u64) << 20 }
}

/// Envelope values straddling the varint width boundaries (7/14/21/28 bits
/// and the 64-bit top).
const VARINTS: [u64; 10] = [
    0,
    1,
    127,
    128,
    16_383,
    16_384,
    2_097_151,
    2_097_152,
    1_759_000_000_000_000, // an epoch-µs timestamp
    u64::MAX,
];

fn packet(i: usize, len: usize) -> Vec<u8> {
    (0..len).map(|j| (i.wrapping_mul(131) ^ j.wrapping_mul(7) ^ (j >> 3)) as u8).collect()
}

/// Hash one symbol's fields, framed so adjacent fields cannot alias.
fn hash_sym(h: &mut Sha256, s: &WireSymbol) {
    h.update(s.block_id.to_le_bytes());
    h.update(s.payload_id.to_le_bytes());
    h.update([s.is_repair as u8]);
    h.update(format!("{:?}", s.backend).as_bytes());
    h.update((s.data.len() as u64).to_le_bytes());
    h.update(&s.data[..]);
}

/// Serialize `sym` both ways for envelope variant `k`, hash both frames,
/// and check the compact frame parses back to exactly this batch.
fn hash_wire(h: &mut Sha256, sym: &WireSymbol, k: usize) {
    let ts = VARINTS[k % VARINTS.len()];
    let bseq = VARINTS[(k + 3) % VARINTS.len()];
    let pseq = VARINTS[(k + 5) % VARINTS.len()];
    let path = (VARINTS[(k + 7) % VARINTS.len()] % (u32::MAX as u64 + 1)) as u32;
    let eta = VARINTS[(k + 2) % VARINTS.len()];
    let batch = SymbolBatch::new(vec![sym.clone()], ts, (bseq, pseq), path).with_eta(eta);

    let compact = serialize_data_compact(&batch).expect("one-symbol batch is compact");
    h.update((compact.len() as u64).to_le_bytes());
    h.update(&compact[..]);

    let bin = WireMessage::Data(batch.clone()).serialize().expect("bincode frame");
    h.update((bin.len() as u64).to_le_bytes());
    h.update(&bin[..]);

    // The receiver's view of both frames is the batch that was sent.
    for frame in [&compact[..], &bin[..]] {
        match WireMessage::deserialize(frame).expect("frame parses") {
            WireMessage::Data(b) => {
                assert_eq!(b.send_timestamp_us, batch.send_timestamp_us);
                assert_eq!(b.batch_seq, batch.batch_seq);
                assert_eq!(b.path_seq, batch.path_seq);
                assert_eq!(b.path_id, batch.path_id);
                assert_eq!(b.eta_rel_us, batch.eta_rel_us);
                assert_eq!(b.symbols.len(), 1);
                let r = &b.symbols[0];
                assert_eq!(r.block_id, sym.block_id);
                assert_eq!(r.payload_id, sym.payload_id);
                assert_eq!(r.is_repair, sym.is_repair);
                assert_eq!(r.backend, sym.backend);
                assert_eq!(&r.data[..], &sym.data[..]);
            }
            WireMessage::Control(_) => panic!("data frame parsed as control"),
        }
    }
}

/// Drive one encoder through the scripted intake/repair/advance sequence.
fn drive(enc: &mut dyn WindowEncoder, h: &mut Sha256) {
    let mut k = 0usize;
    for i in 0..96usize {
        let len = LENS[i % LENS.len()];
        let framed = frame_window_packet(&packet(i, len), stamp(i), T);
        h.update((framed.len() as u64).to_le_bytes());
        h.update(&framed[..]);

        let src = enc.add_source(&framed);
        hash_sym(h, &src);
        hash_wire(h, &src, k);
        k += 1;

        // The exact source the retransmit / taper-copy paths serve.
        if let Some(back) = enc.get_source(src.block_id) {
            hash_sym(h, &back);
        }

        if i % 3 == 2 {
            let rep = enc.generate_repair();
            hash_sym(h, &rep);
            hash_wire(h, &rep, k);
            k += 1;
        }
        if i % 5 == 4 {
            let (ws, we) = enc.window_span();
            let start = ws + (we - ws) / 2;
            let count = ((we + 1 - start) as u16).max(1);
            if let Some(rep) = enc.generate_repair_range(start, count) {
                hash_sym(h, &rep);
                hash_wire(h, &rep, k);
                k += 1;
            }
        }
        if i % 16 == 15 {
            let (_, we) = enc.window_span();
            enc.advance(we.saturating_sub(10));
            let span = enc.window_span();
            h.update(span.0.to_le_bytes());
            h.update(span.1.to_le_bytes());
            h.update((enc.window_size() as u64).to_le_bytes());
        }
    }
}

fn digest(enc: &mut dyn WindowEncoder) -> String {
    let mut h = Sha256::new();
    drive(enc, &mut h);
    hex::encode(h.finalize())
}

fn check(name: &str, got: &str, want: &str) {
    if std::env::var_os("HOTPATH_PIN_PRINT").is_some() {
        println!("HOTPATH_PIN {name} = {got}");
    }
    assert_eq!(got, want, "{name}: the sender hot path's wire/encoder output changed");
}

/// RLC sliding window (the shipped window sender's encoder).
///
/// Both digests were re-captured at wire v11 (ADR-0085), v12 (ADR-0088), v13 (ADR-0096: the framing carries the flow stamp) and v14 (ADR-0099: the version alone): they hash `WireMessage::serialize()`, whose header
/// carries `PROTOCOL_VERSION`, so the bump moves them and nothing else (the encoder output is unchanged).
#[test]
fn pin_rlc_window_source_and_repair_wire_bytes() {
    let mut enc = RlcWindowEncoder::new(T);
    check(
        "rlc",
        &digest(&mut enc),
        "c216cbe8edd500fa8d70250a89c08ade8615de1f7a9f772866431d2c58074894",
    );
}

/// Systematic generation encoder (the deleted generation stack's systematic arm; a codec oracle).
#[test]
fn pin_systematic_generation_source_and_repair_wire_bytes() {
    let mut enc = GenerationEncoder::new_systematic(T, 16, 4, 0.15);
    check(
        "gen_systematic",
        &digest(&mut enc),
        "c1bfb7424fc132183ac1c73e288c8a5b17a1e9901238f6460a4e0294927a5995",
    );
}

/// A frame is exactly `symbol_size` bytes: LE u16 length, the flow stamp (u16 f, u64 k), the (truncated)
/// payload, zero padding — and the encoder stores and emits it unchanged.
#[test]
fn pin_frame_layout_and_add_source_identity() {
    let mut enc = RlcWindowEncoder::new(T);
    for (i, &len) in LENS.iter().enumerate() {
        let pkt = packet(i, len);
        let framed = frame_window_packet(&pkt, stamp(i), T);
        assert_eq!(framed.len(), T as usize);
        let n = len.min(max_packet_len(T));
        if n == 0 {
            assert!(framed.iter().all(|&b| b == 0), "an empty packet is the all-zero symbol");
        } else {
            let st = stamp(i);
            assert_eq!(u16::from_le_bytes([framed[0], framed[1]]) as usize, n);
            assert_eq!(u16::from_le_bytes([framed[2], framed[3]]), st.flow);
            assert_eq!(u64::from_le_bytes(framed[4..12].try_into().unwrap()), st.k);
            assert_eq!(&framed[PKT_HEADER..PKT_HEADER + n], &pkt[..n]);
            assert!(framed[PKT_HEADER + n..].iter().all(|&b| b == 0));
        }
        let s = enc.add_source(&framed);
        assert_eq!(&s.data[..], &framed[..]);
        assert!(!s.is_repair);
        assert_eq!(s.payload_id, 0);
        assert_eq!(&enc.get_source(s.block_id).unwrap().data[..], &framed[..]);
    }
}

/// The window sender's per-datagram serializer (`send_symbol` →
/// `serialize_symbol_compact_in`, frames carved from a reused arena) emits
/// exactly the bytes `serialize_data_compact` emits for the equivalent
/// one-symbol batch — across arena refills, for sources and repairs, at
/// every varint width and through the `with_eta` u32 saturation.
#[test]
fn arena_serializer_is_byte_identical_to_the_batch_serializer() {
    use crate::transport::serialize_symbol_compact_in;
    let mut arena = bytes::BytesMut::new();
    let mut enc = RlcWindowEncoder::new(T);
    let mut held = Vec::new();
    for i in 0..400usize {
        let framed = frame_window_packet(&packet(i, LENS[i % LENS.len()]), stamp(i), T);
        let sym = if i % 4 == 3 { enc.generate_repair() } else { enc.add_source(&framed) };
        let ts = VARINTS[i % VARINTS.len()];
        let seqs = (VARINTS[(i + 3) % VARINTS.len()], VARINTS[(i + 5) % VARINTS.len()]);
        let path = (VARINTS[(i + 7) % VARINTS.len()] % (u32::MAX as u64 + 1)) as u32;
        let eta = VARINTS[(i + 2) % VARINTS.len()];
        let want = serialize_data_compact(
            &SymbolBatch::new(vec![sym.clone()], ts, seqs, path).with_eta(eta),
        )
        .unwrap();
        let got = serialize_symbol_compact_in(&mut arena, &sym, ts, seqs, path, eta);
        assert_eq!(&got[..], &want[..], "frame {i}");
        // Hold some frames alive (quinn's queue) so refills happen while
        // earlier chunks are still referenced; they must stay intact.
        held.push((got, want));
    }
    for (i, (got, want)) in held.iter().enumerate() {
        assert_eq!(&got[..], &want[..], "held frame {i} was overwritten");
    }
}

/// `add_source_owned` (the sender's zero-copy intake) returns the same
/// symbol `add_source` does, for full-size frames (shared buffer) and for
/// short / oversize payloads (the pad / truncate copy), and leaves the
/// window serving the same bytes.
#[test]
fn add_source_owned_matches_add_source() {
    let mut a = RlcWindowEncoder::new(T);
    let mut b = RlcWindowEncoder::new(T);
    for (i, &len) in LENS.iter().enumerate() {
        for raw in [frame_window_packet(&packet(i, len), stamp(i), T), packet(i, len)] {
            let sa = a.add_source(&raw);
            let sb = b.add_source_owned(bytes::Bytes::from(raw.clone()));
            assert_eq!(sa.block_id, sb.block_id);
            assert_eq!(sa.payload_id, sb.payload_id);
            assert_eq!(sa.is_repair, sb.is_repair);
            assert_eq!(&sa.data[..], &sb.data[..]);
            assert_eq!(&a.get_source(sa.block_id).unwrap().data[..], &b.get_source(sb.block_id).unwrap().data[..]);
        }
    }
    assert_eq!(&a.generate_repair().data[..], &b.generate_repair().data[..]);
}

/// The v13 byte layout of one framed packet, explicit: `[len u16 LE][f u16 LE][k u64 LE][payload]`, zero padding.
#[test]
fn frame_window_packet_v13_byte_layout() {
    let framed = frame_window_packet(&[0xAA, 0xBB, 0xCC], Stamp { flow: 0x0102, k: 0x0A0B_0C0D_0E0F_1011 }, 32);
    let mut want = vec![
        3, 0, // len
        0x02, 0x01, // f
        0x11, 0x10, 0x0F, 0x0E, 0x0D, 0x0C, 0x0B, 0x0A, // k
        0xAA, 0xBB, 0xCC,
    ];
    want.resize(32, 0);
    assert_eq!(framed, want);
}
