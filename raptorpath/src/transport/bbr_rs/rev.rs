//! Test-only variant machinery of the controller (experiment `bbrrs-std`): the
//! reversion switches, quinn's estimator and the diagnostic variants. The default
//! `Rev` is the shipped code; nothing here is compiled outside `cfg(test)`.

use super::*;

/// One flag per difference; `Rev::default()` changes nothing.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct Rev {
    /// quinn's adjacent-event estimator instead of the per-flight sampler.
    pub sampler: bool,
    /// m̂ := quinn's lifetime `rtt.min()` (refreshed as quinn's `on_ack` does).
    pub minrtt: bool,
    /// quinn's ProbeRtt (10 s timer, 200 ms hold, no m̂ reset on exit).
    pub probertt: bool,
    /// quinn's Startup growth test (`cwnd_gain < target_window as f32`).
    pub startup: bool,
    /// Drain's window gain 2.885 (quinn) instead of 1.0.
    pub drain: bool,
    /// Drop the recovery-window floor at T(1).
    pub recfloor: bool,
    /// App-limited from the ack-time bit only.
    pub al: bool,
    /// Candidate fix: ProbeBw's window reads max(m̂, m_ld).
    pub fix_loaded_floor: bool,
    /// D17 diagnostic: A := 0 in ProbeBw's target.
    pub a_off: bool,
    /// D12: the ack-aggregation update reads quinn's per-poll `now`, not a_e.
    pub aclock: bool,
    /// A as Linux v6.6 bbr_update_ack_aggregation / bbr_ack_aggregation_cwnd.
    pub a_linux: bool,
    /// Candidate law: W = min(max(T(2) + A, b-hat R_u), W + acked), literal
    /// window-limited test (prev_in_flight + mtu >= window).
    pub fill_evidence: bool,
    /// fill_evidence with the window-limited test on the in-flight before the
    /// event's acks (in_flight + acked + mtu >= window).
    pub fill_evidence_pk: bool,
    /// Reviewer's alternative: W = b-hat (m-hat + max(m-hat, m_ld)) + A.
    pub alt_sum: bool,
    /// Textbook Linux v1 (use with `a_linux`; `Rev::only("textbook")` sets both):
    /// strict min-RTT filter, Linux ProbeRtt (4-packet window, max(200 ms, one
    /// round) hold, m̂ by the filter rule meanwhile, stamp restart on exit).
    pub textbook: bool,
    /// Loop upper-bound candidates (bbrrs-upper-loop-registration.md): ProbeBw's
    /// target reads R-hat, the latest drained round's loop bound.
    /// ub_rep: b-hat R-hat + A.
    pub ub_rep: bool,
    /// ub_max: b-hat max(2 m-hat, R-hat) + A.
    pub ub_max: bool,
    /// ub_sum: b-hat (m-hat + max(m-hat, R-hat)) + A.
    pub ub_sum: bool,
    /// R-hat = 2 mean - min of the round's r_e (else its max).
    pub ub_mirror: bool,
    /// Drain is not held for its drained round: R-hat's first round is the
    /// first ProbeBw round after Drain's exit (diagnostic).
    pub ub_open: bool,
    /// Round 4 (bbrrs-upper-loop-r4-registration.md): ub_rep without A, W = b-hat R-hat.
    pub ub_noa: bool,
    /// cap-law-screen: the m-hat cap (cap-seam's `RWM_WD_CAP`), the ramp rows' positive control.
    pub mcap: bool,
    /// cap-law-screen: the jitter-tolerant cap (`RWM_WD_JCAP`).
    pub jcap: bool,
    /// cap-law-2-screen: J with the Startup floor (`RWM_WD_JCAP2`).
    pub jcap2: bool,
    /// cap-law-3-screen: J2 with θ read per ACK event over k rounds (`RWM_WD_JCAP3`).
    pub jcap3: bool,
    /// lowdelay-screen: J2 with the probe gain gated by the unused probe margin φ (`RWM_WD_JCAP4`).
    pub jcap4: bool,
    /// lowdelay-screen: J2 with the floor gated by max(θ, φ) (`RWM_WD_JCAP5`).
    pub jcap5: bool,
}

impl Rev {
    /// Every switch on except `minrtt`: quinn's BBR with only the min-RTT filter changed.
    pub(crate) fn minimal() -> Self {
        Self { sampler: true, probertt: true, startup: true, drain: true, recfloor: true, al: true, ..Self::default() }
    }

    pub(crate) fn only(name: &str) -> Self {
        let mut r = Self::default();
        match name {
            "default" => {}
            "rev_sampler" => r.sampler = true,
            "rev_minrtt" => r.minrtt = true,
            "rev_probertt" => r.probertt = true,
            "rev_startup" => r.startup = true,
            "rev_drain" => r.drain = true,
            "rev_recfloor" => r.recfloor = true,
            "rev_al" => r.al = true,
            "minimal" => r = Self::minimal(),
            "fix_loaded_floor" => r.fix_loaded_floor = true,
            "a_off" => r.a_off = true,
            "rev_aclock" => r.aclock = true,
            "a_linux" => r.a_linux = true,
            "fill_evidence" => r.fill_evidence = true,
            "fill_evidence_pk" => r.fill_evidence_pk = true,
            "alt_sum" => r.alt_sum = true,
            "ub_rep" => r.ub_rep = true,
            "ub_max" => r.ub_max = true,
            "ub_sum" => r.ub_sum = true,
            "ub_mirror" => {
                r.ub_rep = true;
                r.ub_mirror = true;
            }
            "ub_noa" => {
                r.ub_rep = true;
                r.ub_noa = true;
            }
            "ub_rep_open" => {
                r.ub_rep = true;
                r.ub_open = true;
            }
            "mcap" => r.mcap = true,
            "jcap" => r.jcap = true,
            "jcap2" => r.jcap2 = true,
            "jcap3" => r.jcap3 = true,
            "jcap4" => r.jcap4 = true,
            "jcap5" => r.jcap5 = true,
            "textbook" => {
                r.a_linux = true;
                r.textbook = true;
            }
            n => panic!("unknown variant {n}"),
        }
        r
    }
}

/// Quinn's `BandwidthEstimation` (bw_estimation.rs), verbatim apart from types.
#[derive(Clone, Debug, Default)]
pub(super) struct QuinnBw {
    total_acked: u64,
    prev_total_acked: u64,
    acked_time: Option<Instant>,
    prev_acked_time: Option<Instant>,
    total_sent: u64,
    prev_total_sent: u64,
    sent_time: Option<Instant>,
    prev_sent_time: Option<Instant>,
    pub(super) max_filter: MinMax,
}

impl QuinnBw {
    pub(super) fn on_sent(&mut self, now: Instant, bytes: u64) {
        self.prev_total_sent = self.total_sent;
        self.total_sent += bytes;
        self.prev_sent_time = self.sent_time;
        self.sent_time = Some(now);
    }

    pub(super) fn on_ack(&mut self, now: Instant, bytes: u64, round: u64, app_limited: bool) {
        self.prev_total_acked = self.total_acked;
        self.total_acked += bytes;
        self.prev_acked_time = self.acked_time;
        self.acked_time = Some(now);
        let Some(prev_sent_time) = self.prev_sent_time else { return };
        let send_rate = match self.sent_time {
            Some(sent_time) if sent_time > prev_sent_time => {
                RsBandwidthEstimation::bw_from_delta(self.total_sent - self.prev_total_sent, sent_time - prev_sent_time)
                    .unwrap_or(0)
            }
            _ => u64::MAX,
        };
        let ack_rate = match self.prev_acked_time {
            Some(prev) => {
                RsBandwidthEstimation::bw_from_delta(self.total_acked - self.prev_total_acked, now - prev).unwrap_or(0)
            }
            None => 0,
        };
        let bandwidth = send_rate.min(ack_rate);
        if !app_limited && self.max_filter.get() < bandwidth {
            self.max_filter.update_max(round, bandwidth);
        }
    }
}

/// Extra controller state of the switches (all idle at the default `Rev`).
#[derive(Clone, Debug, Default)]
pub(super) struct RevState {
    /// quinn's ProbeRtt: when the last one started / when to leave it.
    pub(super) probe_started: Option<Instant>,
    pub(super) probe_exit_at: Option<Instant>,
    /// fix_loaded_floor: 0 idle, 1 measuring, 2 done; the round's bookkeeping.
    pub(super) ld_stage: u8,
    pub(super) ld_drain_pn: Option<u64>,
    pub(super) ld_end_pn: Option<u64>,
    pub(super) ld_min: Option<Duration>,
    /// m_ld (ZERO before the first loaded round has been measured).
    pub(super) m_ld: Duration,
    /// a_linux: extra_acked[2], the slot in use, rounds since rotation, the epoch.
    pub(super) lx_extra: [u64; 2],
    pub(super) lx_idx: usize,
    pub(super) lx_rtts: u32,
    pub(super) lx_epoch_acked: u64,
    pub(super) lx_epoch_start: Option<Instant>,
    /// textbook ProbeRtt: when the hold ends (`None` until in-flight drained),
    /// the packet number whose ack is the hold's round, and whether it was acked.
    pub(super) lx_done_at: Option<Instant>,
    pub(super) lx_round_pn: u64,
    pub(super) lx_round_done: bool,
    /// A (bytes) as the last ProbeBw window computation used it.
    pub(super) last_a: u64,
    /// Events where quinn's per-poll `now` differed from a_e.
    pub(super) now_ne: u64,
    /// fill_evidence: R_u (ZERO until a qualifying round), the open round's
    /// start, bytes delivered and app-limited flag.
    pub(super) ru: Duration,
    pub(super) rd_start: Option<Instant>,
    pub(super) rd_delivered: u64,
    pub(super) rd_al: bool,
    /// Rounds judged in ProbeBw: [total, (i) not app-limited, (i)&(ii)
    /// window-limited, (i)&(ii)&(iii) under-delivered].
    pub(super) ev_rounds: [u64; 4],
    /// R_u restarts (m-hat's stamp changed).
    pub(super) ev_restarts: u64,
    /// ProbeBw window computations / those where b-hat R_u > T(2) + A.
    pub(super) ev_bind_n: u64,
    pub(super) ev_bind_d: u64,
    /// m-hat's stamp at the start of the event.
    pub(super) stamp_before: Option<Instant>,
    /// ub_*: R-hat (None until a drained round with a sample ended).
    pub(super) ub_r: Option<Duration>,
    /// The open drained round's r_e accumulators: max, sum (us), count, min.
    pub(super) ub_max_r: Duration,
    pub(super) ub_sum_us: u64,
    pub(super) ub_n: u32,
    pub(super) ub_min_r: Option<Duration>,
    /// Drain's drained round: measuring, P_d, E, ended.
    pub(super) ub_active: bool,
    pub(super) ub_pd: Option<u64>,
    pub(super) ub_end: Option<u64>,
    pub(super) ub_done: bool,
    /// Last finished round's sample count and the number of rounds finished.
    pub(super) ub_last_n: u32,
    pub(super) ub_rounds: u32,
    /// BBRGP_UBDBG=1: the open round's (r_e us, in-flight, mode) for a stderr dump.
    pub(super) ub_dbg: Vec<(u64, u64, char)>,
}

/// Test-only readout of the variants' state (observation only).
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct EvDiag {
    pub a_bytes: u64,
    pub bind_n: u64,
    pub bind_d: u64,
    pub ru_us: u64,
    pub rounds: [u64; 4],
    pub restarts: u64,
    pub now_ne: u64,
    /// ub_*: R-hat (us, 0 = none yet), last round's event count, rounds finished.
    pub ub_r_us: u64,
    pub ub_n: u32,
    pub ub_k: u32,
}

impl BbrRs {
    /// quinn's `is_min_rtt_expired`, on the shared ProbeRtt start stamp.
    pub(super) fn rev_min_rtt_expired(&self, now: Instant, app_limited: bool) -> bool {
        !app_limited
            && self
                .rs
                .probe_started
                .map(|l| now.saturating_duration_since(l) > Duration::from_secs(10))
                .unwrap_or(true)
    }

    /// Test accessor: (unbounded cwnd, recovery window, in recovery).
    pub(crate) fn win_diag(&self) -> (u64, u64, bool) {
        (self.cwnd, self.recovery_window, self.recovery_state.in_recovery())
    }

    /// m̂ as the window law reads it (fix_loaded_floor: max(m̂, m_ld) in ProbeBw).
    pub(super) fn model_min_rtt(&self) -> Duration {
        if self.config.rev.fix_loaded_floor && self.mode == Mode::ProbeBw {
            self.min_rtt.max(self.rs.m_ld)
        } else if self.config.rev.alt_sum && self.mode == Mode::ProbeBw {
            (self.min_rtt + self.min_rtt.max(self.rs.m_ld)) / 2
        } else {
            self.min_rtt
        }
    }

    /// m̂'s refresh on an ACK event, per the switches.
    pub(super) fn rev_min_update(&mut self, a_e: Instant, r_e: Duration) {
        let rev = self.config.rev;
        if rev.textbook {
            // Linux v1 bbr_update_min_rtt: r_e < m̂ STRICTLY, or the 10 s window expired
            // (the expiry test is the same one that enters ProbeRtt). Runs in every mode.
            let expired = self.min_rtt_stamp.is_some_and(|t| a_e.saturating_duration_since(t) > MIN_RTT_WINDOW);
            if self.min_rtt_stamp.is_none() || r_e < self.min_rtt || expired {
                self.min_rtt = r_e;
                self.min_rtt_stamp = Some(a_e);
            }
        } else if rev.minrtt {
            // m̂ is set in `ack()`; the stamp only drives our own ProbeRtt trigger.
            if self.mode != Mode::ProbeRtt && (self.min_rtt_stamp.is_none() || r_e <= self.min_rtt) {
                self.min_rtt_stamp = Some(a_e);
            }
        } else if rev.probertt {
            // v1 10 s windowed minimum: refresh at r_e <= m̂ or when the window expired.
            let expired = self.min_rtt_stamp.is_some_and(|t| a_e.saturating_duration_since(t) > MIN_RTT_WINDOW);
            if self.min_rtt_stamp.is_none() || r_e <= self.min_rtt || expired {
                self.min_rtt = r_e;
                self.min_rtt_stamp = Some(a_e);
            }
        } else if self.mode != Mode::ProbeRtt && (self.min_rtt_stamp.is_none() || r_e <= self.min_rtt) {
            self.min_rtt = r_e;
            self.min_rtt_stamp = Some(a_e);
        }
    }

    /// quinn's `maybe_enter_or_exit_probe_rtt` (10 s timer, 200 ms hold).
    pub(super) fn rev_probe_rtt(&mut self, now: Instant, a_e: Instant, is_round_start: bool, in_flight: u64, app_limited: bool) {
        if self.rev_min_rtt_expired(now, app_limited) && self.mode != Mode::ProbeRtt {
            self.mode = Mode::ProbeRtt;
            self.rs.probe_exit_at = None;
            self.rs.probe_started = Some(now);
            self.probe_rtt_entered_at = Some(a_e);
            self.probe_rtt_entries += 1;
        }
        if self.mode == Mode::ProbeRtt {
            match self.rs.probe_exit_at {
                None => {
                    if in_flight < self.get_probe_rtt_cwnd() + self.current_mtu {
                        self.rs.probe_exit_at = Some(now + Duration::from_millis(200));
                    }
                }
                Some(x) if is_round_start && now >= x => {
                    if let Some(entered) = self.probe_rtt_entered_at.take() {
                        self.probe_rtt_us_done += a_e.saturating_duration_since(entered).as_micros() as u64;
                    }
                    if !self.is_at_full_bandwidth {
                        self.enter_startup_mode();
                    } else {
                        self.enter_probe_bandwidth_mode();
                    }
                }
                Some(_) => {}
            }
        }
    }

    /// textbook: Linux v1 ProbeRtt (bbr_update_min_rtt's second half). `expired`
    /// is the filter test taken before this event's refresh, as Linux's
    /// `filter_expired`. Window 4 packets (`window()`), hold max(200 ms, one
    /// round) after in-flight <= 4 packets, the stamp restarts on exit.
    pub(super) fn lx_probe_rtt(&mut self, a_e: Instant, in_flight: u64, expired: bool) {
        if expired && self.mode != Mode::ProbeRtt {
            self.mode = Mode::ProbeRtt;
            self.rs.lx_done_at = None;
            self.rs.lx_round_done = false;
            self.probe_rtt_entered_at = Some(a_e);
            self.probe_rtt_entries += 1;
        }
        if self.mode != Mode::ProbeRtt {
            return;
        }
        // Linux marks the connection app-limited for the whole of ProbeRtt.
        self.max_bandwidth.mark_app_limited(in_flight);
        match self.rs.lx_done_at {
            None => {
                if in_flight <= self.min_cwnd {
                    self.rs.lx_done_at = Some(a_e + Duration::from_millis(200));
                    self.rs.lx_round_pn = self.max_sent_packet_number;
                    self.rs.lx_round_done = false;
                }
            }
            Some(done_at) => {
                if self.max_acked_packet_number > self.rs.lx_round_pn {
                    self.rs.lx_round_done = true;
                }
                if self.rs.lx_round_done && a_e > done_at {
                    self.min_rtt_stamp = Some(a_e);
                    if let Some(entered) = self.probe_rtt_entered_at.take() {
                        self.probe_rtt_us_done += a_e.saturating_duration_since(entered).as_micros() as u64;
                    }
                    if !self.is_at_full_bandwidth {
                        self.enter_startup_mode();
                    } else {
                        self.enter_probe_bandwidth_mode();
                    }
                }
            }
        }
    }

    /// fix_loaded_floor: m_ld = the min r_e of the first full round after Drain
    /// ends, taken like ProbeRtt's m̃ (events after the drain moment).
    pub(super) fn ld_update(&mut self, r_e: Option<Duration>) {
        if !(self.config.rev.fix_loaded_floor || self.config.rev.alt_sum) || self.rs.ld_stage != 1 {
            return;
        }
        let Some(p_d) = self.rs.ld_drain_pn else { return };
        if let Some(r) = r_e {
            self.rs.ld_min = Some(self.rs.ld_min.map_or(r, |m| m.min(r)));
        }
        match self.rs.ld_end_pn {
            None => {
                if self.max_acked_packet_number > p_d {
                    self.rs.ld_end_pn = Some(self.max_sent_packet_number);
                }
            }
            Some(e) if self.max_acked_packet_number >= e => {
                if let Some(m) = self.rs.ld_min {
                    self.rs.m_ld = m;
                }
                self.rs.ld_stage = 2;
            }
            Some(_) => {}
        }
    }

    /// ub_*: clear the open drained round's accumulators.
    pub(super) fn ub_reset(&mut self) {
        let s = &mut self.rs;
        s.ub_max_r = Duration::ZERO;
        s.ub_sum_us = 0;
        s.ub_n = 0;
        s.ub_min_r = None;
    }

    /// ub_*: one r_e of the open drained round.
    pub(super) fn ub_add(&mut self, r: Duration, in_flight: u64) {
        if std::env::var_os("BBRGP_UBDBG").is_some() {
            let m = match self.mode {
                Mode::Startup => 'S',
                Mode::Drain => 'D',
                Mode::ProbeBw => 'B',
                Mode::ProbeRtt => 'R',
            };
            self.rs.ub_dbg.push((r.as_micros() as u64, in_flight, m));
        }
        let s = &mut self.rs;
        s.ub_max_r = s.ub_max_r.max(r);
        s.ub_sum_us += r.as_micros() as u64;
        s.ub_n += 1;
        s.ub_min_r = Some(s.ub_min_r.map_or(r, |m| m.min(r)));
    }

    /// ub_*: the drained round ended; R-hat := its bound (kept when it had no sample).
    pub(super) fn ub_finish(&mut self) {
        let mirror = self.config.rev.ub_mirror;
        if std::env::var_os("BBRGP_UBDBG").is_some() {
            let t1 = self.get_target_cwnd(1.0);
            let v: Vec<String> = self.rs.ub_dbg.iter().map(|(r, f, m)| format!("{r}/{f}{m}")).collect();
            crate::readout!("UBDBG round={} m_hat={}us T1={t1} n={} r_e/inflight: {}", self.rs.ub_rounds, self.min_rtt.as_micros(), v.len(), v.join(" "));
            self.rs.ub_dbg.clear();
        }
        let s = &mut self.rs;
        if s.ub_n > 0 {
            s.ub_r = Some(if mirror {
                let mean = Duration::from_micros(s.ub_sum_us / s.ub_n as u64);
                (2 * mean).saturating_sub(s.ub_min_r.unwrap_or(mean))
            } else {
                s.ub_max_r
            });
        }
        s.ub_last_n = s.ub_n;
        s.ub_rounds += 1;
    }

    /// ub_*: Drain's drained round (P_d, E], the same bookkeeping as ProbeRtt's;
    /// sampled are events acking a packet past P_d (amendment 1).
    pub(super) fn ub_round(&mut self, r_e: Option<Duration>, in_flight: u64) {
        if !self.rs.ub_active {
            return;
        }
        let Some(p_d) = self.rs.ub_pd else { return };
        // only events that ack a packet past P_d: earlier ones carry the pre-drain queue
        if let Some(r) = r_e.filter(|_| self.max_acked_packet_number > p_d) {
            self.ub_add(r, in_flight);
        }
        match self.rs.ub_end {
            None => {
                if self.max_acked_packet_number > p_d {
                    self.rs.ub_end = Some(self.max_sent_packet_number);
                }
            }
            Some(e) if self.max_acked_packet_number >= e => {
                self.ub_finish();
                self.rs.ub_active = false;
                self.rs.ub_done = true;
            }
            Some(_) => {}
        }
    }

    /// Test accessors for the variants' state.
    pub(crate) fn ev_diag(&self) -> EvDiag {
        EvDiag {
            a_bytes: self.rs.last_a,
            bind_n: self.rs.ev_bind_n,
            bind_d: self.rs.ev_bind_d,
            ru_us: self.rs.ru.as_micros() as u64,
            rounds: self.rs.ev_rounds,
            restarts: self.rs.ev_restarts,
            now_ne: self.rs.now_ne,
            ub_r_us: self.rs.ub_r.map_or(0, |d| d.as_micros() as u64),
            ub_n: self.rs.ub_last_n,
            ub_k: self.rs.ub_rounds,
        }
    }

    /// a_linux: Linux v6.6 `bbr_update_ack_aggregation`, once per ACK event
    /// (there is no per-ACK granularity here). The epoch reset falls through:
    /// the event's bytes are counted into the fresh epoch. Not modelled: the
    /// idle-restart epoch reset (CA_EVENT_TX_START), the u16 slot width.
    pub(super) fn linux_update(&mut self, acked: u64, a_e: Instant, round_start: bool) {
        if acked == 0 {
            return;
        }
        let bw = self.max_bandwidth.get_estimate();
        let mtu = self.current_mtu;
        let cwnd = self.cwnd;
        let s = &mut self.rs;
        if round_start {
            s.lx_rtts = (s.lx_rtts + 1).min(0x1F);
            if s.lx_rtts >= 5 {
                s.lx_rtts = 0;
                s.lx_idx ^= 1;
                s.lx_extra[s.lx_idx] = 0;
            }
        }
        let epoch_us = a_e.saturating_duration_since(s.lx_epoch_start.unwrap_or(a_e)).as_micros();
        let mut expected = (bw as u128 * epoch_us / 1_000_000) as u64;
        if s.lx_epoch_acked <= expected || s.lx_epoch_acked + acked >= (1u64 << 20) * mtu {
            s.lx_epoch_acked = 0;
            s.lx_epoch_start = Some(a_e);
            expected = 0;
        }
        s.lx_epoch_acked = (s.lx_epoch_acked + acked).min(0xFFFFF * mtu);
        let extra = s.lx_epoch_acked.saturating_sub(expected).min(cwnd);
        if extra > s.lx_extra[s.lx_idx] {
            s.lx_extra[s.lx_idx] = extra;
        }
    }

    /// Linux `bbr_ack_aggregation_cwnd`: min(max(slots), b-hat x 100 ms).
    pub(super) fn linux_term(&self) -> u64 {
        let bw = self.max_bandwidth.get_estimate();
        self.rs.lx_extra[0].max(self.rs.lx_extra[1]).min(bw / 10)
    }

    /// ProbeBw's target under the variants (identical to `default_target`
    /// when none applies). `default_target` = T(g_c) + A of the shipped law.
    pub(super) fn rev_target(&mut self, default_target: u64) -> u64 {
        let rev = self.config.rev;
        self.rs.last_a = self.ack_aggregation.max_ack_height.get();
        if self.mode != Mode::ProbeBw {
            return default_target;
        }
        let t = self.get_target_cwnd(self.cwnd_gain);
        let a = if rev.a_off {
            0
        } else if rev.a_linux {
            self.linux_term()
        } else {
            self.ack_aggregation.max_ack_height.get()
        };
        self.rs.last_a = a;
        let mut target = t + a;
        if rev.ub_rep || rev.ub_max || rev.ub_sum {
            let bw = self.max_bandwidth.get_estimate() as u128;
            let m = self.min_rtt;
            let r = self.rs.ub_r.unwrap_or(2 * m);
            let bytes = |d: Duration| (bw * d.as_micros() / 1_000_000) as u64;
            let v1 = bytes(2 * m);
            let (term, binds) = if rev.ub_max {
                (bytes(r.max(2 * m)), r > 2 * m)
            } else if rev.ub_sum {
                (bytes(m + r.max(m)), r > m)
            } else {
                (bytes(r), bytes(r) > v1)
            };
            self.rs.ev_bind_d += 1;
            if binds {
                self.rs.ev_bind_n += 1;
            }
            if bw > 0 {
                target = if rev.ub_noa { term } else { term + a };
            }
        }
        if rev.fill_evidence || rev.fill_evidence_pk {
            let bru = (self.max_bandwidth.get_estimate() as u128 * self.rs.ru.as_micros() / 1_000_000) as u64;
            self.rs.ev_bind_d += 1;
            if bru > target {
                self.rs.ev_bind_n += 1;
                target = bru;
            }
        }
        target
    }

    /// fill_evidence: judge the round that just ended (this event starts the
    /// next one) and keep the open round's accumulators. Runs before the
    /// window is recomputed and before `prev_in_flight_count` is overwritten.
    pub(super) fn evidence_round(&mut self, a_e: Instant, is_round_start: bool, bytes_acked: u64, in_flight: u64, al: bool) {
        let rev = self.config.rev;
        if !(rev.fill_evidence || rev.fill_evidence_pk) {
            return;
        }
        if is_round_start {
            if let (Some(t0), true) = (self.rs.rd_start, self.mode == Mode::ProbeBw && self.is_at_full_bandwidth) {
                let dur = a_e.saturating_duration_since(t0);
                self.rs.ev_rounds[0] += 1;
                if !self.rs.rd_al {
                    self.rs.ev_rounds[1] += 1;
                    let before = if rev.fill_evidence_pk { in_flight + bytes_acked } else { self.prev_in_flight_count };
                    if before + self.current_mtu >= self.window() {
                        self.rs.ev_rounds[2] += 1;
                        let b = self.max_bandwidth.get_estimate() as u128;
                        if (self.rs.rd_delivered as u128) * 1_000_000 < b * dur.as_micros() {
                            self.rs.ev_rounds[3] += 1;
                            self.rs.ru = self.rs.ru.max(dur);
                        }
                    }
                }
            }
            self.rs.rd_start = Some(a_e);
            self.rs.rd_delivered = bytes_acked;
            self.rs.rd_al = al;
        } else {
            if self.rs.rd_start.is_none() {
                self.rs.rd_start = Some(a_e);
            }
            self.rs.rd_delivered += bytes_acked;
            self.rs.rd_al |= al;
        }
    }

    /// Outstanding send-state snapshots (what `congestion_state()` clones).
    pub(crate) fn tracked_records(&self) -> usize {
        self.max_bandwidth.sent.len()
    }

    /// DIAG snapshot of the sampler (nsbench48).
    pub(crate) fn max_bandwidth_diag(&self) -> (u64, u64, u64, usize) {
        self.max_bandwidth.rs_diag()
    }

    /// Test seam: plant the min-RTT model `d`, fresh as of the controller's
    /// clock (sets m̂ and the filter stamp).
    pub(crate) fn plant_min_rtt(&mut self, d: Duration) {
        self.min_rtt = d;
        self.min_rtt_stamp = Some(self.config.clk());
    }
}
