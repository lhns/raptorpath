//! The intake's sojourn law (paper `docs/fec-arq-model.md` §6.8, ADR-0092): RFC 8289 (CoDel) at the TUN
//! intake's dequeue, sized on the paths' round trip. I/O-free: no env, no clock; the caller passes µs.
//!
//! ```text
//!    R          =  max_{i ∈ live} RTprop_i
//!    target(δ)  =  q(δ) · R                       q = codel_setpoint_q(pol.delta_b)   (net/store_cap.rs)
//!    interval   =  R  +  L̂                         L̂ = max_{i ∈ live} hg.terms(i).l_s()
//!    s(p)       =  t_deq(p) − t_read(p)            both from net::now_us()
//!    RFC 8289 §5.5–5.6 dequeue state machine, unchanged:
//!       above ⇔ s > target ∧ bytes queued after p > M   (M = largest packet seen, RFC 8289 §4.1; §5.6 `bytes() <= maxpacket`)
//!       interval/√count spacing; 16·interval re-entry
//!    signal: ECT(0) | ECT(1) | CE → mark CE (IPv4: RFC 1624 incremental checksum);  anything else → drop
//!    cold (no path has had an RTprop sample this session): no signal;  live set empty after an anchor: R holds
//!    each attach (a new session on the device) starts the state machine and R cold
//! ```
//!
//! Sources: R, L̂ and q are the paper's (§6.8); 16 is RFC 8289 §5.4's re-entry window (`16 * INTERVAL`); no
//! other constant. δ enters only through `q` read as a number: nothing here branches on a hint, δ or ρ.
//! Kernel-TUN (`Stack`) sources only; the memory devices (`Blocking`) never reach it.

use bytes::{Bytes, BytesMut};

/// RFC 8289 §5.4: a re-entry into the dropping state within `16 * INTERVAL` of the last one resumes the count.
const REENTRY_INTERVALS: u64 = 16;

/// `target = q(δ) · R`, µs (rounded). `q` is `codel_setpoint_q(pol.delta_b)`.
pub(crate) fn intake_target_us(b: f64, r_us: u64) -> u64 {
    (crate::net::codel_setpoint_q(b) * r_us as f64).round() as u64
}

/// `interval = R + L̂`, µs: the round trip of the path with the longest one, plus the hand-off loop latency.
pub(crate) fn intake_interval_us(r_us: u64, l_hat_us: u64) -> u64 {
    r_us + l_hat_us
}

/// `R = max_{i ∈ live} RTprop_i`: the max over the live paths that have a sample; `None` when none has.
pub(crate) fn live_max_rtprop(rtprops_us: impl Iterator<Item = Option<u64>>) -> Option<u64> {
    rtprops_us.flatten().max()
}

/// What the law says about one dequeued packet.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Verdict {
    Pass,
    Signal,
}

/// The law's bind and prediction counters, cumulative (the `[INTAKE]` line prints window deltas).
#[derive(Clone, Default)]
pub(crate) struct LawCounters {
    /// Dequeues decided, and those with no target yet (the cold branch).
    pub deq: u64,
    pub cold: u64,
    /// Dequeues decided while in the dropping state (the law's bind).
    pub dropping: u64,
    /// Dequeues with sojourn above the target that the byte rule exempted (`bytes_after <= max_pkt`).
    pub nostarve: u64,
    /// Dequeues with sojourn above the target (the byte rule's denominator).
    pub above: u64,
    /// Signals, of which CE marks and drops (the split is the caller's: `mark_or_drop`).
    pub sig: u64,
    pub mark: u64,
    pub drop: u64,
    /// Entries to the dropping state (episodes).
    pub ep: u64,
    pub max_pkt: usize,
}

/// RFC 8289 §5.5–5.6 as a per-packet decision. The RFC's `dequeue()` takes the head, runs `dodequeue()` on it
/// and, in the dropping state, may drop several heads in one call; here each call decides one packet and the
/// caller takes the next after a drop, which is the same sequence (the RFC's inner `while` is the caller's loop).
///
/// | RFC 8289 | here |
/// |---|---|
/// | `dodequeue`: queue empty → `first_above_time = 0` | the next packet's decision (an idle gap leaves a small sojourn) |
/// | `sojourn < TARGET or bytes() <= MAXPACKET` → `first_above_time = 0` | `below` → `first_above_us = 0` |
/// | `first_above_time == 0` → `now + INTERVAL`; `now >= first_above_time` → `ok_to_drop` | same, in µs |
/// | `dropping`: `!ok_to_drop` → leave; `now >= drop_next` → drop, `++count`, `drop_next = control_law(drop_next)` | same; the signal is `Verdict::Signal` |
/// | not dropping and `ok_to_drop` → drop, `dropping = true`, `count = delta > 1 && now - drop_next < 16·INTERVAL ? delta : 1`, `drop_next = control_law(now)`, `lastcount = count` | same |
/// | `control_law(t) = t + INTERVAL / sqrt(count)` | `t + interval_us / sqrt(count)` |
#[derive(Default)]
pub(crate) struct IntakeCodel {
    /// `None` = cold: no path has had an RTprop sample, no signal.
    target_us: Option<u64>,
    interval_us: u64,
    first_above_us: u64,
    dropping: bool,
    drop_next_us: u64,
    count: u32,
    lastcount: u32,
    max_pkt: usize,
    /// Signals in the current episode, and those of the finished ones (the `sig/ep` prediction).
    cur_ep_sigs: u32,
    done_eps: Vec<u32>,
    c: LawCounters,
}

/// Episodes kept for the `sig/ep` quantiles (older ones are forgotten; the counters stay cumulative).
const EP_KEEP: usize = 4096;

impl IntakeCodel {
    /// A new value takes effect at the next decision. It does NOT reschedule `drop_next` or `first_above`:
    /// both were set with the interval then in force (paper §6.8, "the step when a leg dies").
    pub(crate) fn set(&mut self, target_us: Option<u64>, interval_us: u64) {
        self.target_us = target_us;
        self.interval_us = interval_us;
    }

    #[cfg(test)]
    pub(crate) fn target_us(&self) -> Option<u64> {
        self.target_us
    }

    pub(crate) fn counters(&self) -> &LawCounters {
        &self.c
    }

    /// Signals per finished or running episode, ascending (the gauge's `sig/ep` quantiles).
    pub(crate) fn episode_sigs(&self) -> Vec<u32> {
        let mut v = self.done_eps.clone();
        if self.dropping {
            v.push(self.cur_ep_sigs);
        }
        v.sort_unstable();
        v
    }

    fn control_law(&self, t: u64, count: u32) -> u64 {
        t + (self.interval_us as f64 / (count.max(1) as f64).sqrt()) as u64
    }

    /// Decide the packet `pkt_len` bytes long that left the intake at `now_us`, `sojourn_us` after the reader
    /// took it, with `bytes_after` bytes still queued behind it. Updates `max_pkt` first (RFC 8289 §4.1).
    pub(crate) fn decide(&mut self, now_us: u64, sojourn_us: u64, pkt_len: usize, bytes_after: usize) -> Verdict {
        self.max_pkt = self.max_pkt.max(pkt_len);
        self.c.max_pkt = self.max_pkt;
        self.c.deq += 1;
        let Some(target) = self.target_us else {
            self.c.cold += 1;
            return Verdict::Pass;
        };
        // dodequeue()
        let mut ok_to_drop = false;
        let above = sojourn_us > target;
        let starved = bytes_after <= self.max_pkt; // `bytes() <= maxpacket`: never signal the last packet's worth
        self.c.above += above as u64;
        if above && starved {
            self.c.nostarve += 1;
        }
        if !above || starved {
            self.first_above_us = 0;
        } else if self.first_above_us == 0 {
            self.first_above_us = now_us + self.interval_us;
        } else if now_us >= self.first_above_us {
            ok_to_drop = true;
        }
        // dequeue()
        let mut signal = false;
        if self.dropping {
            self.c.dropping += 1;
            if !ok_to_drop {
                self.leave();
            } else if now_us >= self.drop_next_us {
                self.count += 1;
                self.drop_next_us = self.control_law(self.drop_next_us, self.count);
                signal = true;
            }
        } else if ok_to_drop {
            self.dropping = true;
            let delta = self.count.saturating_sub(self.lastcount);
            self.count =
                if delta > 1 && now_us.saturating_sub(self.drop_next_us) < REENTRY_INTERVALS * self.interval_us { delta } else { 1 };
            self.drop_next_us = self.control_law(now_us, self.count);
            self.lastcount = self.count;
            self.c.ep += 1;
            self.cur_ep_sigs = 0;
            signal = true;
        }
        if signal {
            self.c.sig += 1;
            self.cur_ep_sigs += 1;
            Verdict::Signal
        } else {
            Verdict::Pass
        }
    }

    fn leave(&mut self) {
        self.dropping = false;
        if self.done_eps.len() >= EP_KEEP {
            self.done_eps.remove(0);
        }
        self.done_eps.push(self.cur_ep_sigs);
    }

    /// The caller reports what it did with a signal (`mark_or_drop` returned a packet or not).
    pub(crate) fn note_signal(&mut self, marked: bool) {
        if marked {
            self.c.mark += 1;
        } else {
            self.c.drop += 1;
        }
    }

    /// The signal's identity for the test seam: (count, target, interval, episode index).
    #[cfg(any(test, feature = "test-seams"))]
    pub(crate) fn seam(&self) -> (u32, u64, u64, u64) {
        (self.count, self.target_us.unwrap_or(0), self.interval_us, self.c.ep)
    }

    #[cfg(test)]
    pub(crate) fn dropping(&self) -> bool {
        self.dropping
    }
}

/// The signal on one packet: `Some(packet with CE)` for ECT(0), ECT(1) or CE (a CE packet is returned
/// unchanged), `None` (drop) for Not-ECT and for anything `looks_like_ip` rejects.
pub(crate) fn mark_or_drop(pkt: Bytes) -> Option<Bytes> {
    if !super::looks_like_ip(&pkt) {
        return None;
    }
    if pkt[0] >> 4 == 4 {
        // IPv4: the ECN field is the low 2 bits of byte 1 (the TOS); CE is 0b11.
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
        // IPv6: the traffic class's low 2 bits are the high 2 bits of byte 1's low nibble pair: mask 0x30.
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
    use raptorpath_math::span_horizon_b;

    fn v4(tos: u8) -> Bytes {
        let mut p = vec![0u8; 40];
        p[0] = 0x45;
        p[1] = tos;
        p[3] = 40;
        p[8] = 64;
        p[9] = 6;
        p[12..16].copy_from_slice(&[10, 0, 0, 1]);
        p[16..20].copy_from_slice(&[10, 0, 0, 2]);
        let c = csum(&p[..20]);
        p[10..12].copy_from_slice(&c.to_be_bytes());
        Bytes::from(p)
    }

    /// The header checksum computed from scratch (checksum field zeroed).
    fn csum(h: &[u8]) -> u16 {
        let mut s = 0u32;
        for (i, w) in h.chunks(2).enumerate() {
            if i != 5 {
                s += u16::from_be_bytes([w[0], w[1]]) as u32;
            }
        }
        while s > 0xffff {
            s = (s & 0xffff) + (s >> 16);
        }
        !(s as u16)
    }

    fn v6(tc: u8) -> Bytes {
        let mut p = vec![0u8; 60];
        p[0] = 0x60 | (tc >> 4);
        p[1] = (tc & 0x0f) << 4;
        Bytes::from(p)
    }

    #[test]
    fn target_and_interval_at_the_presets_are_absolute() {
        // T1: R = 40 ms; b = 1/2, 1, 2 (Realtime, Auto, Bulk) → 0.050 / 0.0667 / 0.100 of R.
        for (delta, want) in [(50.0, 2_000u64), (0.5, 2_667), (0.005, 4_000)] {
            assert_eq!(intake_target_us(span_horizon_b(delta), 40_000), want, "δ = {delta}");
        }
        assert_eq!(intake_interval_us(82_000, 8_000), 90_000);
    }

    #[test]
    fn target_is_continuous_and_monotone_around_each_preset() {
        // T1 continuity: within ±2 % of δ around a preset the target moves by < 2 % and does not rise with δ.
        for delta in [50.0f64, 0.5, 0.005] {
            let mut prev: Option<u64> = None;
            let at = |d: f64| intake_target_us(span_horizon_b(d), 40_000);
            let t0 = at(delta) as f64;
            for k in -20..=20 {
                let d = delta * (1.0 + 0.001 * k as f64);
                let t = at(d);
                assert!(((t as f64 - t0) / t0).abs() < 0.02, "δ = {d}: {t} vs {t0}");
                if let Some(p) = prev {
                    assert!(t <= p, "target must not rise with δ: {t} > {p} at δ = {d}");
                }
                prev = Some(t);
            }
        }
    }

    #[test]
    fn r_follows_the_live_set_and_n_is_absolute() {
        // T2: N = 1 is the single-path expression; N = 2 at (41, 82 ms) is the slower path; none → None.
        assert_eq!(live_max_rtprop([Some(41_000)].into_iter()), Some(41_000));
        let b = span_horizon_b(0.5);
        assert_eq!(intake_target_us(b, live_max_rtprop([Some(41_000), Some(82_000)].into_iter()).unwrap()), 5_467);
        assert_eq!(live_max_rtprop([None, None].into_iter()), None);
        // The 82 ms path leaving gives 41 ms; the 41 ms path leaving leaves 82 ms.
        assert_eq!(live_max_rtprop([Some(41_000), None].into_iter()), Some(41_000));
        assert_eq!(live_max_rtprop([Some(82_000)].into_iter()), Some(82_000));
    }

    /// A law at target 5 ms, interval 100 ms.
    fn law() -> IntakeCodel {
        let mut l = IntakeCodel::default();
        l.set(Some(5_000), 100_000);
        l
    }

    const BIG: usize = 100_000;

    #[test]
    fn rfc8289_no_signal_below_target_or_before_one_interval() {
        let mut l = law();
        for t in (0..300_000).step_by(1_000) {
            assert_eq!(l.decide(t, 5_000, 1_200, BIG), Verdict::Pass, "s = target is not above");
        }
        let mut l = law();
        // Above from t = 0: first_above = 100 ms; a dequeue before it passes, at it signals.
        assert_eq!(l.decide(0, 20_000, 1_200, BIG), Verdict::Pass);
        assert_eq!(l.decide(99_000, 20_000, 1_200, BIG), Verdict::Pass);
        assert_eq!(l.decide(100_000, 20_000, 1_200, BIG), Verdict::Signal);
    }

    #[test]
    fn rfc8289_spacing_is_interval_over_sqrt_count_and_leaving_resets() {
        let mut l = law();
        l.decide(0, 20_000, 1_200, BIG);
        let mut sig = vec![];
        for t in (100_000..2_000_000).step_by(1_000) {
            if l.decide(t, 20_000, 1_200, BIG) == Verdict::Signal {
                sig.push(t);
            }
        }
        // Entering signals once at first_above + interval; then gaps interval/√2, /√3, …
        assert_eq!(sig[0], 100_000);
        for (k, w) in sig.windows(2).enumerate().take(6) {
            let want = 100_000.0 / ((k + 1) as f64).sqrt();
            assert!(((w[1] - w[0]) as f64 - want).abs() <= 1_000.0, "gap {k}: {} vs {want}", w[1] - w[0]);
        }
        // The first dequeue that is not above leaves the dropping state.
        assert!(l.dropping());
        assert_eq!(l.decide(2_000_000, 1_000, 1_200, BIG), Verdict::Pass);
        assert!(!l.dropping());
        // Re-entry within 16 intervals resumes count − lastcount (> 1 here), not 1.
        let c0 = l.seam().0;
        assert!(c0 > 2);
        l.decide(2_001_000, 20_000, 1_200, BIG);
        assert_eq!(l.decide(2_101_000, 20_000, 1_200, BIG), Verdict::Signal);
        assert_eq!(l.seam().0, c0 - 1, "count resumes at count − lastcount");
    }

    #[test]
    fn rfc8289_byte_rule_never_signals_the_last_packets_worth() {
        // s > target all the time, but bytes behind the head are at most the largest packet seen: no signal.
        let mut l = law();
        l.decide(0, 1_000, 1_500, BIG); // max_pkt = 1 500
        for t in (0..1_000_000).step_by(1_000) {
            assert_eq!(l.decide(t, 50_000, 1_200, 1_500), Verdict::Pass);
        }
        assert!(l.counters().nostarve >= 999, "the bind counter reads the exemption");
        // One small (60 B) packet behind the head: still exempt (the packet rule would have signalled).
        let mut l = law();
        l.decide(0, 1_000, 1_500, BIG);
        for t in (0..1_000_000).step_by(1_000) {
            assert_eq!(l.decide(t, 50_000, 1_200, 60), Verdict::Pass);
        }
        // max_pkt follows the largest pkt_len seen.
        l.decide(0, 0, 9_000, 0);
        assert_eq!(l.counters().max_pkt, 9_000);
    }

    #[test]
    fn rfc8289_a_halved_interval_mid_dropping_keeps_drop_next() {
        let mut l = law();
        l.decide(0, 20_000, 1_200, BIG);
        assert_eq!(l.decide(100_000, 20_000, 1_200, BIG), Verdict::Signal); // drop_next = 100 + 100/√1
        l.set(Some(5_000), 50_000); // a leg died: the interval halves
        assert_eq!(l.decide(199_000, 20_000, 1_200, BIG), Verdict::Pass, "drop_next was not rescheduled");
        assert_eq!(l.decide(200_000, 20_000, 1_200, BIG), Verdict::Signal);
        // The next gap is the NEW interval / √count (count = 2 → 35.4 ms), not the old.
        assert_eq!(l.decide(234_000, 20_000, 1_200, BIG), Verdict::Pass);
        assert_eq!(l.decide(236_000, 20_000, 1_200, BIG), Verdict::Signal);
    }

    #[test]
    fn cold_law_never_signals() {
        let mut l = IntakeCodel::default();
        for t in (0..500_000).step_by(1_000) {
            assert_eq!(l.decide(t, 900_000, 1_200, BIG), Verdict::Pass);
        }
        assert_eq!(l.counters().cold, 500);
    }

    #[test]
    fn ecn_marks_ect_and_leaves_ce_and_drops_the_rest() {
        // T4. IPv4 ECT(0) and ECT(1): CE, the incremental checksum equals the one computed from scratch.
        for ect in [0b10u8, 0b01] {
            let m = mark_or_drop(v4(0x28 | ect)).expect("ECT is marked");
            assert_eq!(m[1] & 3, 3);
            assert_eq!(m[1] & 0xfc, 0x28, "DSCP untouched");
            assert_eq!(u16::from_be_bytes([m[10], m[11]]), csum(&m[..20]), "RFC 1624 matches a fresh checksum");
        }
        // CE is returned unchanged; Not-ECT and garbage are dropped.
        let ce = v4(0x03);
        assert_eq!(mark_or_drop(ce.clone()), Some(ce));
        assert!(mark_or_drop(v4(0x28)).is_none());
        assert!(mark_or_drop(Bytes::from_static(b"garbage that is not ip")).is_none());
        // IPv6: the ECN field is the traffic class's low 2 bits.
        for ect in [0b10u8, 0b01] {
            let m = mark_or_drop(v6(0xb8 | ect)).expect("ECT is marked");
            assert_eq!(((m[0] & 0x0f) << 4) | (m[1] >> 4), 0xb8 | 0b11, "traffic class: DSCP kept, ECN = CE");
        }
        let ce = v6(0x03);
        assert_eq!(mark_or_drop(ce.clone()), Some(ce));
        assert!(mark_or_drop(v6(0xb8)).is_none());
    }
}
