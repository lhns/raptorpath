//! The receiver task's diagnostic state (RWM_DIAG / RWM_FDIAG / RWM_RDIAG):
//! each gauge's counters and its printing, as a struct whose methods
//! `run_receiver` calls from the loop. Moved out of the loop body unchanged:
//! every printed line is byte-identical, and every method returns at its top
//! when its flag is off, so the shipped path pays one predictable branch.
//!
//! Read-only: nothing here feeds a decision of the receiver. The
//! `[SUCC]`/`[ETA]`/`[LAT]`/`[LATE]`/`[REQ]`/`[RANK]` block itself lives in
//! `net/recv_block.rs`; `Cadence` only decides when it prints.

use std::collections::HashMap;
use std::time::{Duration, Instant};

use bytes::Bytes;

use crate::clock::ClockElapsed as _;
use crate::fec::{WindowDecoder, WireSymbol};
use crate::monitor::stats::SharedStats;
use crate::net::recv_block::RecvDiagBlock;
use crate::net::reorder::ReorderBuffer;
use crate::net::seq_bits::SeqBits;
use crate::net::{LOOP_WAKE_US, QuantileClockGauge, RackClockGauge, now_us, stall_threshold_us};
use crate::transport::QuicTransport;

/// An arrival gap at least this long, while the frontier is behind, is wire
/// idle rather than a loss shadow (`[WIDLE]`, and `[LATE]`'s knee).
pub(super) const WIDLE_GAP_MIN_US: u64 = 3_000;

// ── [C8CONV-R] ────────────────────────────────────────────────────────────

/// Per arrival path: first = seqs whose first copy this path delivered
/// (source arrival or repair-decode output) = the path's real conversion;
/// dup = source arrivals for an already-received seq (displacement-only);
/// lead = sum of (seq - in-order frontier) at first-copy arrival, symbols;
/// unb_n/unb_ms = frontier unblocks credited to the path (an arrival that
/// advanced a frontier stalled >= 5 ms) and the stall time they ended.
#[derive(Default)]
struct C8rPath {
    first: u64,
    dup: u64,
    lead: u64,
    unb_n: u64,
    unb_ms: u64,
}

pub(super) struct C8r {
    on: bool,
    paths: HashMap<u32, C8rPath>,
    last_adv: Instant,
    last_print: Instant,
}

impl C8r {
    pub(super) fn new(on: bool) -> Self {
        Self {
            on,
            paths: HashMap::new(),
            last_adv: crate::clock::now(),
            last_print: crate::clock::now(),
        }
    }

    #[inline]
    pub(super) fn on(&self) -> bool {
        self.on
    }

    /// A source arrival for a seq already received: a displacement-only
    /// delivery on this path. `already` is read only when the gauge is on.
    #[inline]
    pub(super) fn note_dup(&mut self, path_id: u32, already: impl FnOnce() -> bool) {
        if self.on && already() {
            self.paths.entry(path_id).or_default().dup += 1;
        }
    }

    /// The first copy of a seq, credited to the arrival path, with its lead
    /// over the in-order frontier (symbols).
    #[inline]
    pub(super) fn note_first(&mut self, path_id: u32, lead: u64) {
        if self.on {
            let p = self.paths.entry(path_id).or_default();
            p.first += 1;
            p.lead += lead;
        }
    }

    /// An arrival advanced the in-order frontier: if it had been stalled
    /// >= 5 ms, credit the unblock (and the stall it ended) to this path.
    #[inline]
    pub(super) fn note_advance(&mut self, path_id: u32) {
        if self.on {
            let gap = self.last_adv.clock_elapsed();
            if gap >= Duration::from_millis(5) {
                let p = self.paths.entry(path_id).or_default();
                p.unb_n += 1;
                p.unb_ms += gap.as_millis() as u64;
            }
            self.last_adv = crate::clock::now();
        }
    }

    /// Cumulative, ~1/s, keys sorted for stable scraping. fst/dup = first-copy
    /// vs displacement deliveries; lead = mean first-copy frontier lead
    /// (symbols); unb = frontier unblocks credited / stall ms ended.
    #[inline]
    pub(super) fn tick(&mut self) {
        if self.on && self.last_print.clock_elapsed() >= Duration::from_secs(1) {
            self.last_print = crate::clock::now();
            let mut keys: Vec<u32> = self.paths.keys().copied().collect();
            keys.sort_unstable();
            if !keys.is_empty() {
                let mut s = String::new();
                for k in keys {
                    let p = &self.paths[&k];
                    s.push_str(&format!(
                        " p{}:fst={} dup={} lead={:.0} unb={}/{}ms",
                        k,
                        p.first,
                        p.dup,
                        p.lead as f64 / p.first.max(1) as f64,
                        p.unb_n,
                        p.unb_ms,
                    ));
                }
                crate::readout!("[C8CONV-R]{}", s);
            }
        }
    }
}

// ── [FDIAG] ───────────────────────────────────────────────────────────────

/// Proactive-frontier diagnosis. When the in-order frontier stalls on a hole,
/// is buffered proactive repair already covering it (the receiver should
/// decode now), or is it absent (the hole waits on a reactive ARQ source
/// retransmit)? Per stall: how long the frontier sat, and how it resolved,
/// DECODE (a repair solved it) vs SOURCE (a retransmitted source symbol).
pub(super) struct Fdiag {
    on: bool,
    /// The frontier hole being tracked: (seq, stall start, saw a buffered
    /// equation during the stall, source arrived for it). None = not stalled.
    hole: Option<(u64, Instant, bool, bool)>,
    report_at: Instant,
    decode_n: u64,
    source_n: u64,
    decode_us: u64,
    source_us: u64,
    /// DECODE resolutions whose covering equation was already buffered when
    /// the stall began (present, waiting for rank), vs arriving mid-stall.
    present_at_stall: u64,
    /// Wall time inside `add_symbol` (GF(256) elimination) and the call
    /// count, against the per-hole wall time: compute vs waiting-for-rank.
    addsym_us: u64,
    addsym_n: u64,
    /// Worst single call in the current report interval (a mean hides a
    /// per-arrival cost blowup).
    addsym_max_us: u64,
}

impl Fdiag {
    pub(super) fn new(on: bool) -> Self {
        Self {
            on,
            hole: None,
            report_at: crate::clock::now(),
            decode_n: 0,
            source_n: 0,
            decode_us: 0,
            source_us: 0,
            present_at_stall: 0,
            addsym_us: 0,
            addsym_n: 0,
            addsym_max_us: 0,
        }
    }

    /// `dec.add_symbol`, timed when the gauge is on.
    #[inline]
    pub(super) fn add_symbol(
        &mut self,
        dec: &mut dyn WindowDecoder,
        symbol: &WireSymbol,
    ) -> Vec<(u64, Bytes)> {
        if !self.on {
            return dec.add_symbol(symbol);
        }
        let t_dec = crate::clock::now();
        let r = dec.add_symbol(symbol);
        let call_us = t_dec.clock_elapsed().as_micros() as u64;
        self.addsym_us += call_us;
        self.addsym_max_us = self.addsym_max_us.max(call_us);
        self.addsym_n += 1;
        r
    }

    /// After a batch: resolve / arm the tracked hole and print the ~500 ms
    /// aggregate. `f` = the first undelivered seq (v9 count form).
    #[inline]
    pub(super) fn tick(
        &mut self,
        f: u64,
        batch_symbols: &[WireSymbol],
        win_dec: &dyn WindowDecoder,
        seen_end: u64,
    ) {
        if !self.on {
            return;
        }
        // The highest seq seen, inclusive (`seen_end` is its exclusive twin).
        let highest_seen_seq = seen_end.saturating_sub(1);
        // Resolve a tracked hole once the frontier passes it.
        if let Some((hp, t0, present, saw_src)) = self.hole {
            if f > hp {
                let by_source = saw_src
                    || batch_symbols.iter().any(|s| !s.is_repair && s.block_id == hp);
                let dt = t0.clock_elapsed().as_micros() as u64;
                if by_source {
                    self.source_n += 1;
                    self.source_us += dt;
                } else {
                    self.decode_n += 1;
                    self.decode_us += dt;
                    if present {
                        self.present_at_stall += 1;
                    }
                }
                self.hole = None;
            } else if batch_symbols.iter().any(|s| !s.is_repair && s.block_id == hp) {
                // Still stalled, but the hole's source symbol (a retransmit)
                // just arrived — mark so the eventual resolution is ARQ, not
                // proactive decode.
                self.hole = Some((hp, t0, present, true));
            }
        }
        // Arm a new hole when stalled with none tracked.
        if self.hole.is_none() && seen_end > f {
            let (_h, buffered) = win_dec.frontier_probe(f, highest_seen_seq);
            self.hole = Some((f, crate::clock::now(), buffered > 0, false));
        }
        // Periodic aggregate report (~500 ms).
        if self.report_at.clock_elapsed() >= Duration::from_millis(500) {
            self.report_at = crate::clock::now();
            let (holes, buffered) = win_dec.frontier_probe(f, highest_seen_seq);
            let dec_avg = if self.decode_n > 0 { self.decode_us / self.decode_n } else { 0 };
            let src_avg = if self.source_n > 0 { self.source_us / self.source_n } else { 0 };
            // Mean raw decode-call compute time (µs) and total compute over
            // the transfer — contrast with the per-hole DECODE wall time.
            let addsym_avg = if self.addsym_n > 0 { self.addsym_us / self.addsym_n } else { 0 };
            crate::readout!(
                "[FDIAG] frontier={} seen={} gap={} probe_holes={} probe_buffered={} | DECODE n={} avg={}us present_at_stall={} | SOURCE n={} avg={}us | COMPUTE calls={} avg={}us max={}us total={}ms | rf={} ru={}{}",
                f, highest_seen_seq,
                seen_end.saturating_sub(f),
                holes, buffered,
                self.decode_n, dec_avg, self.present_at_stall,
                self.source_n, src_avg,
                self.addsym_n, addsym_avg,
                std::mem::take(&mut self.addsym_max_us),
                self.addsym_us / 1000,
                win_dec.repairs_fed(), win_dec.repairs_useful(),
                // Decoder-internal cost drivers (active rows L, span, memory).
                win_dec
                    .diag_stats()
                    .map(|s| format!(" | {s}"))
                    .unwrap_or_default(),
            );
        }
    }
}

// ── [WIDLE] ───────────────────────────────────────────────────────────────

/// Receiver inter-arrival gap gauge: cumulative time in Data arrival gaps
/// >= 3 ms. The wire-truth idle gauge: a loss burst pauses arrivals for far
/// less than 3 ms at these packet rates, so stall-class gaps here are genuine
/// wire idle (sender/CC-caused), not loss shadows. Printed once per second as
/// `[WIDLE] idle=<cum ms>/<n>/mx<max ms> arr=<cum Data messages>`; the
/// counters are cumulative, so the last line is the run's total.
///
/// Under `RWM_SIDLE_DERIVED` it also runs the derived stall gauge (same law,
/// `stall_threshold_us`, over the Data-arrival stream: the fixed 3 ms is 3 x
/// an assumed nominal inter-arrival interval, the measured one is what the
/// law substitutes). `idle=` is printed unchanged; `idle2=` is added beside
/// it, re-derived once per 1 s print window from that window's own arrivals.
pub(super) struct Widle {
    last_arrival_us: u64,
    us: u64,
    n: u64,
    max_us: u64,
    arrivals: u64,
    last_print_us: u64,
    derived: bool,
    evt_us: u64,
    thr_us: u64,
    evt_n: u64,
    us2: u64,
    n2: u64,
    max2_us: u64,
}

impl Widle {
    /// `start_us`: the run start on the `now_us` base the arrivals are
    /// stamped with, so the first print window is one second, not the whole
    /// process uptime.
    pub(super) fn new(start_us: u64, derived: bool) -> Self {
        Self {
            last_arrival_us: 0,
            us: 0,
            n: 0,
            max_us: 0,
            arrivals: 0,
            last_print_us: start_us,
            derived,
            evt_us: LOOP_WAKE_US,
            thr_us: stall_threshold_us(LOOP_WAKE_US),
            evt_n: 0,
            us2: 0,
            n2: 0,
            max2_us: 0,
        }
    }

    /// One Data arrival at `wnow` (µs). Returns the `[WIDLE]` line when a 1 s
    /// window closed with it.
    pub(super) fn on_arrival(&mut self, wnow: u64) -> Option<String> {
        self.arrivals += 1;
        if self.last_arrival_us > 0 {
            let gap = wnow.saturating_sub(self.last_arrival_us);
            if gap >= WIDLE_GAP_MIN_US {
                self.us += gap;
                self.n += 1;
                self.max_us = self.max_us.max(gap);
            }
        }
        // The same gap against the derived threshold.
        if self.derived {
            self.evt_n += 1;
            if self.last_arrival_us > 0 {
                let gap = wnow.saturating_sub(self.last_arrival_us);
                if gap >= self.thr_us {
                    self.us2 += gap;
                    self.n2 += 1;
                    self.max2_us = self.max2_us.max(gap);
                }
            }
        }
        self.last_arrival_us = wnow;
        if wnow.saturating_sub(self.last_print_us) >= 1_000_000 {
            let wdt = wnow.saturating_sub(self.last_print_us);
            self.last_print_us = wnow;
            let w2 = if self.derived {
                // Re-derive from this window's measured arrival rate.
                if self.evt_n > 0 {
                    self.evt_us = wdt / self.evt_n;
                    self.thr_us = stall_threshold_us(self.evt_us);
                }
                self.evt_n = 0;
                format!(
                    " idle2={}ms/{}/mx{}ms evt={}us sthr={}us",
                    self.us2 / 1000,
                    self.n2,
                    self.max2_us / 1000,
                    self.evt_us,
                    self.thr_us,
                )
            } else {
                String::new()
            };
            return Some(format!(
                "[WIDLE] idle={}ms/{}/mx{}ms arr={}{}",
                self.us / 1000,
                self.n,
                self.max_us / 1000,
                self.arrivals,
                w2,
            ));
        }
        None
    }
}

// ── [WEDGE] + [WIDLE] (RWM_DIAG) ──────────────────────────────────────────

/// Receiver wedge forensics. Names the mechanism when the in-order frontier
/// freezes while the sender keeps retransmitting the blocker. Reported from
/// the reliable hole-refresh timer arm (which fires every 25-100 ms during any
/// stall), once per second after the frontier has been frozen > 1 s: the
/// blocker seq and its decoder state (seen-as-source / recovered / output) and
/// `received_seqs` membership (a dup-filter wedge if seen and the hole
/// persists); Data batches/symbols since the previous report (the intake rate:
/// "retransmits reach the decoder and are eaten" vs "never reach the loop");
/// quinn DATAGRAM frame rx/tx per path.
pub(super) struct Wdiag {
    on: bool,
    frontier_val: u64,
    frontier_at: Instant,
    last_report: Instant,
    batches: u64,
    syms: u64,
    batches_last: u64,
    syms_last: u64,
    widle: Widle,
}

impl Wdiag {
    pub(super) fn new(on: bool) -> Self {
        Self {
            on,
            frontier_val: 0,
            frontier_at: crate::clock::now(),
            last_report: crate::clock::now(),
            batches: 0,
            syms: 0,
            batches_last: 0,
            syms_last: 0,
            widle: Widle::new(
                if on { now_us() } else { 0 },
                crate::scheduler::sidle_derived_active(),
            ),
        }
    }

    /// One Data batch processed: the intake counters and the `[WIDLE]` gauge.
    #[inline]
    pub(super) fn on_data_batch(&mut self, symbol_count: u32) {
        if !self.on {
            return;
        }
        self.batches += 1;
        self.syms += symbol_count as u64;
        if let Some(line) = self.widle.on_arrival(now_us()) {
            crate::readout!("{line}");
        }
    }

    /// The reliable hole-refresh timer fired (the frontier is stalled): once
    /// frozen > 1 s, name the blocker's receiver-side state once per second.
    #[allow(clippy::too_many_arguments)]
    #[inline]
    pub(super) fn wedge_report(
        &mut self,
        next_expected: u64,
        reorder: Option<&ReorderBuffer>,
        ooo_frontier: u64,
        dec: &dyn WindowDecoder,
        received_seqs: &SeqBits,
        seen_end: u64,
        stats: &SharedStats,
        transport: &QuicTransport,
    ) {
        if !self.on {
            return;
        }
        if next_expected != self.frontier_val {
            self.frontier_val = next_expected;
            self.frontier_at = crate::clock::now();
        }
        let stall = self.frontier_at.clock_elapsed();
        if stall >= Duration::from_secs(1)
            && self.last_report.clock_elapsed() >= Duration::from_secs(1)
        {
            self.last_report = crate::clock::now();
            let highest_seen_seq = seen_end.saturating_sub(1);
            let blocker = reorder.map(|rb| rb.next_deliver_seq()).unwrap_or(ooo_frontier);
            let (b_seen, b_rec, b_out) = dec.seq_probe(blocker);
            let pending = reorder.map(|rb| rb.pending_count()).unwrap_or(0);
            let d_batches = self.batches - self.batches_last;
            let d_syms = self.syms - self.syms_last;
            self.batches_last = self.batches;
            self.syms_last = self.syms;
            let mut dg = String::new();
            for pid in stats.live_path_ids() {
                if let Some((rx, tx)) = transport.datagram_frame_stats(pid) {
                    dg.push_str(&format!(" p{pid}:dg_rx={rx}/dg_tx={tx}"));
                }
            }
            crate::readout!(
                "[WEDGE] stall={:.1}s frontier={} blocker={} \
                 seen_src={} recovered={} output={} in_rseqs={} \
                 pending={} highest_seen={} span={} \
                 batches/s={} syms/s={}{}",
                stall.as_secs_f64(),
                next_expected,
                blocker,
                b_seen,
                b_rec,
                b_out,
                received_seqs.contains(blocker),
                pending,
                highest_seen_seq,
                seen_end.saturating_sub(next_expected),
                d_batches,
                d_syms,
                dg,
            );
        }
    }
}

// ── [CTLD] ────────────────────────────────────────────────────────────────

/// Ack-merge control-datagram density gauge (RWM_DIAG only). `[CTLD] p<id>
/// tx=<n> rx=<n>` = quinn's own `frame_tx.datagram` / `frame_rx.datagram` for
/// the path, read at the receiver: a window-mode receiver sends nothing but
/// control datagrams, so `tx` is the control-frame count. Frames, not
/// packets: the ack-direction packet counters are dominated by quinn's own
/// transport-level ACK cadence, and control datagrams ride coalesced inside
/// those packets. Cumulative per path, 1 Hz.
pub(super) struct Ctld {
    on: bool,
    last_report: Instant,
}

impl Ctld {
    pub(super) fn new(on: bool) -> Self {
        Self { on, last_report: crate::clock::now() }
    }

    #[inline]
    pub(super) fn tick(&mut self, stats: &SharedStats, transport: &QuicTransport, reorder_refused: u64) {
        if self.on && self.last_report.clock_elapsed() >= Duration::from_secs(1) {
            self.last_report = crate::clock::now();
            let mut line = String::from("[CTLD]");
            let live = stats.live_path_ids();
            for &pid in &live {
                if let Some((rx, tx)) = transport.datagram_frame_stats(pid) {
                    line.push_str(&format!(" p{pid} tx={tx} rx={rx}"));
                }
            }
            // S10 local-drop token, appended after the pairs:
            // `dgrx<id>[fr=<quinn frame_rx> rd=<app read> ev=<fr - rd>]` —
            // datagrams quinn accepted but the app never read (its incoming
            // buffer dropped them, plus what is still buffered). The tracker
            // reads them as loss; they are not wire loss.
            for &pid in &live {
                if let Some((fr, rd)) = transport.datagram_rx_audit(pid) {
                    line.push_str(&format!(
                        " dgrx{pid}[fr={fr} rd={rd} ev={}]",
                        fr.saturating_sub(rd)
                    ));
                }
            }
            // Kernel receive-buffer drops on the path's endpoint socket,
            // cumulative: `rxdrop<id>=<sk_drops>` (unit: skbs = GRO
            // superpackets; transport/rcvbuf.rs). An instrument only — not
            // subtracted from the loss feed.
            for &pid in &live {
                if let Some(d) = transport.rx_socket_drops(pid) {
                    line.push_str(&format!(" rxdrop{pid}={d}"));
                }
            }
            line.push_str(&format!(" undeliv={}", crate::net::undeliverable_symbols()));
            // Symbols the reorder buffer's held-span bound kept out of the
            // decoder (retransmitted later, never a stall); 0 on a healthy run.
            line.push_str(&format!(" reorder_refused={reorder_refused}"));
            crate::readout!("{line}");
        }
    }
}

// ── [RDIAG] (RWM_RDIAG) ───────────────────────────────────────────────────

/// Idle time awaiting the select, message count and queue-depth samples over
/// each ~500 ms window, plus the decoder-prune witness (paper §5.2 "Retained
/// state"): prunes since the last line and the longest single prune.
/// Measured only under RWM_RDIAG; never read by the prune itself.
pub(super) struct Rdiag {
    on: bool,
    idle_us: u64,
    msgs: u64,
    qsum: u64,
    qmax: usize,
    qn: u64,
    last: Instant,
    prune_n: u64,
    prune_max_us: u64,
}

impl Rdiag {
    pub(super) fn new(on: bool) -> Self {
        Self {
            on,
            idle_us: 0,
            msgs: 0,
            qsum: 0,
            qmax: 0,
            qn: 0,
            last: crate::clock::now(),
            prune_n: 0,
            prune_max_us: 0,
        }
    }

    /// Start of the wait-point prune, when timed.
    #[inline]
    pub(super) fn prune_start(&self) -> Option<Instant> {
        self.on.then(crate::clock::now)
    }

    #[inline]
    pub(super) fn prune_end(&mut self, t0: Option<Instant>) {
        if let Some(t0) = t0 {
            self.prune_n += 1;
            self.prune_max_us = self.prune_max_us.max(t0.clock_elapsed().as_micros() as u64);
        }
    }

    /// Start of the select's idle time (only at a real wait).
    #[inline]
    pub(super) fn wait_start(&self, waiting: bool) -> Option<Instant> {
        if self.on && waiting { Some(crate::clock::now()) } else { None }
    }

    /// The select returned a message: book the idle time, sample the queue
    /// depth and print the ~500 ms line.
    #[inline]
    pub(super) fn wait_end(
        &mut self,
        t0: Option<Instant>,
        queued: usize,
        probe: &tokio::sync::mpsc::WeakSender<crate::transport::InboundBatch>,
        dec: &dyn WindowDecoder,
        win_cap: u64,
    ) {
        let Some(t0) = t0 else { return };
        self.idle_us += t0.clock_elapsed().as_micros() as u64;
        // This wait's whole drain (the message in hand + the queued rest).
        self.msgs += 1 + queued as u64;
        // Queue depth (in owner batches) sampled once per wait.
        if let Some(s) = probe.upgrade() {
            let q = s.max_capacity().saturating_sub(s.capacity());
            self.qsum += q as u64;
            self.qmax = self.qmax.max(q);
            self.qn += 1;
        }
        let w = self.last.clock_elapsed();
        if w >= Duration::from_millis(500) {
            let wall_us = w.as_micros() as u64;
            let busy = 100.0 * (1.0 - self.idle_us as f64 / wall_us.max(1) as f64);
            // Decoder retained state (paper §5.2): `recovered=` stays within
            // 2*W_cap + one drain when the prune runs per drain.
            let dec = dec.diag_stats().unwrap_or_default();
            crate::readout!(
                "[RDIAG] busy={:.0}% msgs={}/s q_avg={:.0} q_max={} cap={} dec[{}] wcap={} prune_n={} prune_max_us={}",
                busy,
                self.msgs * 1_000_000 / wall_us.max(1),
                self.qsum as f64 / self.qn.max(1) as f64,
                self.qmax,
                probe.upgrade().map(|s| s.max_capacity()).unwrap_or(0),
                dec,
                win_cap,
                self.prune_n,
                self.prune_max_us,
            );
            self.prune_n = 0;
            self.idle_us = 0;
            self.msgs = 0;
            self.qsum = 0;
            self.qmax = 0;
            self.qn = 0;
            self.last = crate::clock::now();
        }
    }
}

// ── The 1 s cadence readouts: [RFA], [QCLK], the [SUCC] block ─────────────

/// The L1 harnesses SIGKILL the server, so a `Drop` never reaches a server
/// log; these gauges are therefore also emitted on a 1 s cadence under
/// `RWM_DIAG || RWM_FDIAG`, cumulative, last line wins. A site with no event
/// stays silent, so an absent line reads as an unreached feed and never as an
/// unset gate.
pub(super) struct Cadence {
    on: bool,
    rfa_at: Instant,
    qclk_at: Instant,
    succ_at: Instant,
    /// `[RANK]`: the highest seq seen at the previous readout. The span above
    /// it arrived within this interval and is legitimately still in flight
    /// rather than missing — the `tail_overcount` correction, reported and
    /// never silently subtracted.
    rank_prev_seen: u64,
}

impl Cadence {
    pub(super) fn new(on: bool) -> Self {
        Self {
            on,
            rfa_at: crate::clock::now(),
            qclk_at: crate::clock::now(),
            succ_at: crate::clock::now(),
            rank_prev_seen: 0,
        }
    }

    #[inline]
    pub(super) fn tick(
        &mut self,
        rack: &mut RackClockGauge,
        qclk: &QuantileClockGauge,
        blk: &mut RecvDiagBlock,
        win_dec: &dyn WindowDecoder,
        next_expected: u64,
        seen_end: u64,
    ) {
        if !self.on {
            return;
        }
        // `[RFA]` (paper §7.1): the repair-class counters.
        if rack.is_receiver_site() && self.rfa_at.clock_elapsed() >= Duration::from_secs(1) {
            self.rfa_at = crate::clock::now();
            crate::readout!("{}", rack.rfa_line());
        }
        // `[QCLK]`: a run that never evaluated a recovery clock stays silent.
        if qclk.evals() > 0 && self.qclk_at.clock_elapsed() >= Duration::from_secs(1) {
            self.qclk_at = crate::clock::now();
            crate::readout!("{}", qclk.line());
        }
        // The block (`net/recv_block.rs`): `[SUCC]`, then `[ETA]` / `[LAT]` /
        // `[LATE]` beside it under its gate, `[REQ]`, and `[RANK]` off a fresh
        // `frontier_probe`. The block also prints once more at the task's exit,
        // marked `final=1`, so a transfer shorter than this cadence and the
        // last partial second of a longer one are not lost.
        if blk.succ.is_receiver_site() && self.succ_at.clock_elapsed() >= Duration::from_secs(1) {
            self.succ_at = crate::clock::now();
            // `[RANK]`: `frontier_probe` re-read unconditionally (otherwise
            // reachable only under `RWM_FDIAG`), plus the tail correction.
            let probe = self.rank_probe(win_dec, next_expected, seen_end);
            for l in blk.render_cadence(Some(probe)) {
                crate::readout!("{l}");
            }
            // `[RFA] rep_redundant`: repairs fed minus repairs that recovered
            // anything — the false measurand under coded answers, where "the
            // original arrived anyway" is inexpressible and waste shows up as
            // an equation that added no rank. Read off the decoder at the
            // readout so the gauge holds no second copy.
            rack.set_rep_redundant(win_dec.repairs_fed().saturating_sub(win_dec.repairs_useful()));
        }
    }

    /// `[RANK]`'s frontier reading `(holes, pivots, tail_overcount)` over the
    /// span `[next_expected, seen_end)`, with the tail correction. Shared by
    /// the cadence readout and the exit flush so the two can never disagree on
    /// what a probe is. Advances `rank_prev_seen`.
    pub(super) fn rank_probe(
        &mut self,
        win_dec: &dyn WindowDecoder,
        next_expected: u64,
        seen_end: u64,
    ) -> (u64, u64, u64) {
        // v9 exclusive forms: the span is `[next_expected, seen_end)`, empty
        // when nothing above the cumulative point has been seen.
        // `rank_prev_seen` keeps its inclusive "highest seen" meaning.
        let highest_seen_seq = seen_end.saturating_sub(1);
        if seen_end <= next_expected {
            self.rank_prev_seen = highest_seen_seq;
            return (0, 0, 0);
        }
        let (holes, pivots) = win_dec.frontier_probe(next_expected, highest_seen_seq);
        let tail_lo = self.rank_prev_seen.saturating_add(1).max(next_expected);
        let tail_holes = if highest_seen_seq >= tail_lo {
            win_dec.frontier_probe(tail_lo, highest_seen_seq).0
        } else {
            0
        };
        self.rank_prev_seen = highest_seen_seq;
        (holes, pivots, tail_holes)
    }
}

// ── [ACCT-RX] (debug builds and test-seams) ───────────────────────────────

/// The receiver's delivered-frontier readout for the account tests: a task
/// prints `[ACCT-RX] frontier=<n>` on change (50 ms poll) and once more,
/// marked `final=1`, when the loop is gone. A no-op type in release builds
/// without `test-seams`.
#[cfg(any(debug_assertions, feature = "test-seams"))]
pub(super) struct AcctRx(std::sync::Arc<std::sync::atomic::AtomicU64>);

#[cfg(any(debug_assertions, feature = "test-seams"))]
impl AcctRx {
    pub(super) fn spawn() -> Self {
        let a = std::sync::Arc::new(std::sync::atomic::AtomicU64::new(0));
        let t = a.clone();
        tokio::spawn(async move {
            let mut last = u64::MAX;
            loop {
                tokio::time::sleep(Duration::from_millis(50)).await;
                let f = t.load(std::sync::atomic::Ordering::Relaxed);
                let dead = std::sync::Arc::strong_count(&t) == 1;
                if f != last || dead {
                    crate::readout!("[ACCT-RX] frontier={}{}", f, if dead { " final=1" } else { "" });
                    last = f;
                }
                if dead {
                    break;
                }
            }
        });
        Self(a)
    }

    pub(super) fn store(&self, frontier: u64) {
        self.0.store(frontier, std::sync::atomic::Ordering::Relaxed);
    }

    pub(super) fn exit_line(&self, frontier: u64, holes_given_up: u64) {
        crate::readout!("[ACCT-RX] frontier={} holes_given_up={} final=1", frontier, holes_given_up);
    }
}

#[cfg(not(any(debug_assertions, feature = "test-seams")))]
pub(super) struct AcctRx;

#[cfg(not(any(debug_assertions, feature = "test-seams")))]
impl AcctRx {
    #[inline(always)]
    pub(super) fn spawn() -> Self {
        Self
    }
    #[inline(always)]
    pub(super) fn store(&self, _frontier: u64) {}
    #[inline(always)]
    pub(super) fn exit_line(&self, _frontier: u64, _holes_given_up: u64) {}
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A process-uptime-sized clock base: the print window must be measured
    /// from the run start, not from zero.
    const START: u64 = 5_000_000_000;

    /// The first `[WIDLE]` window is one second long, not the process uptime:
    /// no line at the first arrival, one a second after the start, and the
    /// derived inter-arrival estimate is that window over its arrivals.
    #[test]
    fn widle_first_window_is_measured_from_the_run_start() {
        let mut w = Widle::new(START, true);
        assert_eq!(w.on_arrival(START + 1_000), None, "first arrival closes no window");
        assert_eq!(w.on_arrival(START + 500_000), None);
        let line = w.on_arrival(START + 1_000_500).expect("window closes after 1 s");
        assert!(line.contains(" evt=333500us "), "evt = 1_000_500 us / 3 arrivals: {line}");
    }

    /// The printed line, byte for byte, with the derived gauge off.
    #[test]
    fn widle_line_text_is_pinned() {
        let mut w = Widle::new(START, false);
        assert_eq!(w.on_arrival(START + 1_000), None);
        assert_eq!(w.on_arrival(START + 5_000), None);
        assert_eq!(
            w.on_arrival(START + 1_000_000).as_deref(),
            Some("[WIDLE] idle=999ms/2/mx995ms arr=3"),
        );
    }
}
