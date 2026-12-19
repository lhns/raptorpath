use super::*;

/// The send ring matches the old BTreeMap semantics (first-at-instant
/// wins, floor lookup, drop-older) and its overflow rule: drop the oldest,
/// count it, never panic.
#[test]
fn send_ring_semantics_and_overflow() {
    let t0 = Instant::now();
    let at = |i: u64| t0 + Duration::from_nanos(i);
    let rec = |d: u64| SendRecord { delivered: d, delivered_time: t0, first_sent_time: t0, app_limited: false };
    let mut r = SendRing::default();
    r.insert_if_absent(at(10), rec(1));
    r.insert_if_absent(at(10), rec(2)); // same instant: first wins
    r.insert_if_absent(at(30), rec(3));
    r.insert_if_absent(at(20), rec(4)); // out of order: placed in order
    assert_eq!(r.len(), 3);
    assert_eq!(r.floor(at(10)).unwrap().1.delivered, 1);
    assert_eq!(r.floor(at(25)).unwrap().1.delivered, 4);
    assert!(r.floor(at(9)).is_none());
    r.drop_older_than(at(20));
    assert_eq!(r.len(), 2);
    assert!(r.floor(at(19)).is_none());

    let mut r = SendRing::default();
    for i in 0..(RS_MAX_TRACKED as u64 + 100) {
        r.insert_if_absent(at(i + 1), rec(i));
    }
    assert_eq!(r.len(), RS_MAX_TRACKED);
    assert_eq!(r.overflow_drops, 100);
    assert_eq!(r.floor(at(RS_MAX_TRACKED as u64 + 100)).unwrap().1.delivered, RS_MAX_TRACKED as u64 + 99);
    assert!(r.floor(at(100)).is_none(), "the oldest 100 were dropped");
    assert!(r.floor(at(101)).is_some());
}

const MS: Duration = Duration::from_millis(1);

/// The law test (mirrors the scheduler's
/// `rate_sample_anchor_reads_true_btlbw_under_aggregation_and_queue`,
/// here at the substrate controller): a token-bucket bottleneck that
/// delivers line-rate ack clusters at the true-link average must read
/// ≈ the true link, not the cluster rate — the upstream adjacent-event
/// estimator's ×10 latch is the defect under test.
#[test]
fn estimator_reads_true_link_under_token_bucket_ack_clusters() {
    let t0 = Instant::now();
    let mut est = RsBandwidthEstimation::default();
    let rtprop = 10 * MS; // shal8-class propagation floor
    let pkt: u64 = 1200;
    // True link: 100 mbit ≈ 12.5 kB/ms ≈ ~10.4 pkts/ms... model
    // 10 pkts per ms-tick delivered in ONE burst every 10 packets'
    // worth of time: sends paced ~1 pkt / 0.1 ms (sender overshoot is
    // irrelevant to the estimator law), acks arrive as 10-packet
    // clusters with intra-cluster spacing of 1 µs (line rate), one
    // cluster per ms (the token-bucket release cadence).
    let true_rate_bps: f64 = 12_000_000.0 / 8.0 * 8.0; // 12 MB/s in bytes/s ≈ 96 mbit
    // Send phase: 2000 packets, 0.1 ms apart (≈ true link input rate).
    let mut send_t = t0;
    for _ in 0..2000 {
        est.on_sent(send_t);
        send_t += Duration::from_micros(100);
    }
    // Ack phase: clusters of 10, cluster start lags send by ~RTprop,
    // intra-cluster 1 µs (the aggregation artefact), inter-cluster 1 ms.
    let mut round = 0u64;
    let mut acked = 0u64;
    let mut cluster_t = t0 + rtprop;
    let mut sent_t = t0;
    while acked < 2000 {
        let mut ack_t = cluster_t;
        for _ in 0..10 {
            if acked >= 2000 {
                break;
            }
            est.on_ack(ack_t, sent_t, pkt, round, false, rtprop);
            ack_t += Duration::from_micros(1);
            sent_t += Duration::from_micros(100);
            acked += 1;
        }
        cluster_t += MS;
        if acked % 200 == 0 {
            round += 1; // ~a round per 200 pkts; irrelevant to the law
        }
    }
    let read = est.get_estimate() as f64;
    assert!(
        read > 0.0,
        "estimator must establish under clustered acks (generated={:?})",
        est.rs_diag()
    );
    // The law: within [0.5x, 2x] of the true link, and never the
    // ×10-class over-read the adjacent-event estimator latches.
    assert!(
        read > 0.5 * true_rate_bps && read < 2.0 * true_rate_bps,
        "burst-robust estimator must read ~the true link under ack \
         clustering: read {read:.0} B/s vs true {true_rate_bps:.0} B/s \
         (diag {:?})",
        est.rs_diag()
    );
}

/// Sub-RTprop samples are the aggregation artefact and must be
/// rejected — an ack cluster acked over µs windows may not move the
/// filter at all.
#[test]
fn estimator_rejects_sub_rtprop_intervals() {
    let t0 = Instant::now();
    let mut est = RsBandwidthEstimation::default();
    let rtprop = 10 * MS;
    let pkt: u64 = 1200;
    // One instantaneous burst of sends, acked 1 µs apart 100 µs later:
    // every sample spans ≪ RTprop.
    for i in 0..20 {
        est.on_sent(t0 + Duration::from_micros(i));
    }
    let mut ack_t = t0 + Duration::from_micros(100);
    for i in 0..20 {
        est.on_ack(ack_t, t0 + Duration::from_micros(i), pkt, 0, false, rtprop);
        ack_t += Duration::from_micros(1);
    }
    assert_eq!(
        est.get_estimate(),
        0,
        "all sub-RTprop samples must be rejected (diag {:?})",
        est.rs_diag()
    );
    let (generated, rej_interval, _, _) = est.rs_diag();
    assert_eq!(generated, 0);
    assert!(rej_interval > 0, "the interval guard must have fired");
}

/// App-limited samples may only raise the filter, never depress it —
/// and a low app-limited sample is not admitted.
#[test]
fn app_limited_samples_are_raise_only() {
    let t0 = Instant::now();
    let mut est = RsBandwidthEstimation::default();
    let rtprop = 10 * MS;
    let pkt: u64 = 1200;
    // Establish a healthy estimate: 100 pkts sent 0.1 ms apart, acked
    // in-flow RTprop later at the same spacing (interval ≈ RTprop+).
    let mut send_t = t0;
    for _ in 0..300 {
        est.on_sent(send_t);
        send_t += Duration::from_micros(100);
    }
    let mut sent_t = t0;
    let mut ack_t = t0 + rtprop;
    for _ in 0..300 {
        est.on_ack(ack_t, sent_t, pkt, 1, false, rtprop);
        sent_t += Duration::from_micros(100);
        ack_t += Duration::from_micros(100);
    }
    let established = est.get_estimate();
    assert!(established > 0);
    // App-limited dribble at 1/10th the rate: filter must not drop.
    let mut send_t = ack_t + MS;
    for _ in 0..50 {
        est.on_sent(send_t);
        send_t += MS;
    }
    let mut sent_t = ack_t + MS;
    let mut ack_t2 = ack_t + MS + rtprop;
    for _ in 0..50 {
        est.on_ack(ack_t2, sent_t, pkt, 2, true, rtprop);
        sent_t += MS;
        ack_t2 += MS;
    }
    assert_eq!(
        est.get_estimate(),
        established,
        "an app-limited dribble must not depress the max filter"
    );
}

/// Recovery-window floor law: sustained per-round loss must not clamp
/// the recovery window below the rate model's 1×BDP target — a
/// loss-free round has probability ~0 at 7% per-packet loss, so
/// without the floor the conservation clamp becomes the permanent
/// window (~0.5×BDP).
#[test]
fn sustained_loss_cannot_clamp_recovery_below_the_pipe() {
    let cfg = Arc::new(BbrRsConfig::default());
    let mut bbr = BbrRs::new(cfg, 1200);
    let t0 = Instant::now();
    // Established model: RTprop 10 ms, bw 12 MB/s (~100 mbit).
    // m̂ planted through the filter, fresh now: keeps ProbeRtt out of the
    // law under test.
    bbr.plant_min_rtt(10 * MS);
    bbr.max_bandwidth.max_filter.update_max(1, 12_000_000);
    bbr.is_at_full_bandwidth = true;
    bbr.mode = Mode::ProbeBw;
    bbr.cwnd = bbr.get_target_cwnd(2.0);
    let bdp = bbr.get_target_cwnd(1.0); // = bw x RTprop = 120 kB
    // Drive rounds that each carry loss (GE + tail-drop cell class):
    // a link-consistent flight (100 x 1200 B per 10 ms = 12 MB/s, the
    // planted bw) is sent, acked, one loss recorded, batch closed —
    // recovery never sees a loss-free round.
    let mut now = t0;
    let mut pn: u64 = 0;
    for _round in 0..50 {
        now += 10 * MS;
        for _ in 0..100 {
            pn += 1;
            bbr.on_sent(now, 1200, pn);
        }
        bbr.on_congestion_event(now, now, false, 1200);
        // acks driven at the estimator directly — the Controller-level
        // on_ack needs quinn's RttEstimator, whose constructor is
        // private; the recovery law under test lives in
        // on_end_acks/calculate_recovery_window.
        for _ in 0..100 {
            bbr.max_bandwidth
                .on_ack(now, now - 10 * MS, 1200, bbr.round_count, false, 10 * MS);
        }
        bbr.on_end_acks(now, bdp, false, Some(pn));
        assert!(
            bbr.recovery_state.in_recovery(),
            "test must exercise the recovery-resident regime"
        );
        assert_eq!(bbr.mode, Mode::ProbeBw, "mode drift would void the law");
    }
    assert!(
        bbr.window() >= bdp,
        "recovery-resident window {} clamped below the 1xBDP target {}",
        bbr.window(),
        bdp
    );
}

/// The controller wires the estimator into cwnd: under clustered acks
/// the window must settle in the BDP class, not the ×10 class.
#[test]
fn controller_window_tracks_honest_bdp_under_clusters() {
    let cfg = Arc::new(BbrRsConfig::default());
    let mut bbr = BbrRs::new(cfg, 1200);
    // Drive the estimator directly (the controller's cwnd law reads
    // get_target_cwnd = gain × bw × min_rtt): plant an honest bw and a
    // floor, then check the target-cwnd arithmetic stays ~2×BDP class.
    bbr.plant_min_rtt(10 * MS);
    bbr.max_bandwidth.max_filter.update_max(1, 12_000_000); // 12 MB/s
    let target = bbr.get_target_cwnd(2.0);
    let bdp = 12_000_000u64 / 100; // bw × 10 ms = 120 kB
    assert!(
        target >= 2 * bdp * 9 / 10 && target <= 2 * bdp * 11 / 10,
        "target cwnd {target} must be ~2×BDP ({bdp})"
    );
}

// ── §48 window-law tests (identical on the pre-fix and post-fix trees) ─

use std::sync::atomic::{AtomicU64, Ordering};

/// A controller on an injectable ack clock, driven one ACK event at a
/// time. `RttEstimator` cannot be built here, so it drives `ack()`.
struct H {
    bbr: BbrRs,
    base: Instant,
    clock: Arc<AtomicU64>,
    pn: u64,
}

impl H {
    fn new() -> Self {
        Self::with_probe_rtt(1, K_PROBE_RTT_GAIN)
    }

    fn with_cfg(f: impl FnOnce(BbrRsConfig) -> BbrRsConfig) -> Self {
        let base = Instant::now();
        let clock = Arc::new(AtomicU64::new(0));
        let c = clock.clone();
        let cfg = f(BbrRsConfig::with_clock(move || base + Duration::from_nanos(c.load(Ordering::Relaxed))));
        Self { bbr: BbrRs::new(Arc::new(cfg), 1200), base, clock, pn: 0 }
    }

    fn with_probe_rtt(rounds: u32, gain: f32) -> Self {
        let base = Instant::now();
        let clock = Arc::new(AtomicU64::new(0));
        let c = clock.clone();
        let cfg = Arc::new(
            BbrRsConfig::with_clock(move || base + Duration::from_nanos(c.load(Ordering::Relaxed)))
                .with_probe_rtt(rounds, gain),
        );
        Self { bbr: BbrRs::new(cfg, 1200), base, clock, pn: 0 }
    }

    fn at(&self, t: Duration) -> Instant {
        self.base + t
    }

    /// One ACK event at time `t` (>= `rtt`): `n` 1200-B packets sent at
    /// `t - rtt` and acked together. The clock reads `t`, quinn's stamp
    /// is also `t`, quinn's `rtt.min()` is `rtt`.
    fn event(&mut self, t: Duration, rtt: Duration, n: u64, app_limited: bool, in_flight: u64) {
        self.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
        let sent = self.at(t - rtt);
        for _ in 0..n {
            self.pn += 1;
            self.bbr.on_sent(sent, 1200, self.pn);
        }
        for _ in 0..n {
            self.bbr.ack(self.at(t), sent, 1200, app_limited, rtt);
        }
        self.bbr.on_end_acks(self.at(t), in_flight, app_limited, Some(self.pn));
    }
}

/// Status §48 test 6. v1 grows the Startup window only while it is below
/// the model target. The port compared a gain with a byte count (always
/// true), so with the store keeping the flow app-limited (Startup never
/// ends) the window was the sum of the acked bytes.
#[test]
fn startup_window_is_bounded_by_the_model_target() {
    let mut h = H::new();
    h.bbr.plant_min_rtt(10 * MS);
    h.bbr.max_bandwidth.max_filter.update_max(0, 12_000_000);
    let target = h.bbr.get_target_cwnd(K_DEFAULT_HIGH_GAIN); // 2.885 x 120 kB
    assert!((340_000..=350_000).contains(&target), "plant: target {target}");
    let acked_per_event = 100 * 1200;
    let mut max_e = 0;
    for i in 0..50u32 {
        // app-limited: the full-bandwidth check is skipped, Startup stays
        h.event(10 * MS * (i + 2), 10 * MS, 100, true, 0);
        max_e = max_e.max(h.bbr.ack_aggregation.max_ack_height.get());
    }
    assert_eq!(h.bbr.mode, Mode::Startup, "the regime under test is app-limited Startup");
    let w = h.bbr.window();
    assert!(
        w <= target + max_e + acked_per_event,
        "Startup window {w} exceeds T(2.885) {target} + max excess {max_e} + one event {acked_per_event}"
    );
}

/// Status §48 test 7. With in_flight held at the window (a backlog), the
/// exit test F <= T(1) must be reachable: Drain's window is T(1).
#[test]
fn drain_exits_under_a_backlog() {
    let mut h = H::new();
    h.bbr.plant_min_rtt(10 * MS);
    h.bbr.max_bandwidth.max_filter.update_max(0, 12_000_000);
    let (mut full_at, mut bw_at) = (None, None);
    for i in 0..60u32 {
        if h.bbr.is_at_full_bandwidth {
            // a nonzero ack-aggregation term: Drain's window and exit test
            // must both leave it out (T(1), not T(1) + A)
            let round = h.bbr.round_count;
            h.bbr.ack_aggregation.max_ack_height.update_max(round, 50_000);
        }
        let backlog = h.bbr.window(); // in flight held at W
        h.event(10 * MS * (i + 2), 10 * MS, 100, false, backlog);
        assert_ne!(h.bbr.mode, Mode::ProbeRtt, "a ProbeRtt in between voids the test (event {i})");
        if full_at.is_none() && h.bbr.is_at_full_bandwidth {
            full_at = Some(i);
        }
        if full_at.is_some() && bw_at.is_none() && h.bbr.mode == Mode::ProbeBw {
            bw_at = Some(i);
        }
    }
    let f = full_at.expect("full bandwidth never reached: the scenario is broken");
    let b = bw_at.unwrap_or_else(|| {
        panic!(
            "Drain (entered at event {f}) never exited to ProbeBw under a backlog; mode {:?}, W {}, T(1) {}",
            h.bbr.mode,
            h.bbr.window(),
            h.bbr.get_target_cwnd(1.0)
        )
    });
    // events are one m̂ (10 ms) apart
    assert!(b - f <= 3, "Drain took {} m̂ (events {f} -> {b})", b - f);
}

/// Status §48 test 8. v1 enters ProbeRtt when the min filter has expired
/// (no sample at or below m̂ for 10 s), not on a timer.
#[test]
fn probe_rtt_fires_only_on_an_expired_min_filter() {
    let mut h = H::new();
    let s = Duration::from_secs;
    let mut entries: Vec<Duration> = Vec::new();
    let mut in_probe_rtt = false;
    let mut run = |h: &mut H, t: Duration, rtt: Duration| {
        h.event(t, rtt, 10, false, 0);
        let now = h.bbr.mode == Mode::ProbeRtt;
        if now && !in_probe_rtt {
            entries.push(t);
        }
        in_probe_rtt = now;
        entries.len()
    };
    // a new minimum every second for 31 s (r_e falls 1 us per second, so
    // the test holds under both `<` and `<=`), from the very first
    // non-app-limited event
    for sec in 1..=31u32 {
        let n = run(&mut h, s(sec as u64), 10 * MS - Duration::from_micros(sec as u64));
        assert_eq!(n, 0, "ProbeRtt at t={sec}s while r_e refreshes the filter every second");
    }
    // refreshes stop (r_e above m̂): exactly one ProbeRtt, when the filter expires
    for sec in 32..=45 {
        run(&mut h, s(sec), 15 * MS);
    }
    assert_eq!(entries.len(), 1, "ProbeRtt entries {entries:?}");
    assert!(
        entries[0] > s(41) && entries[0] <= s(42),
        "ProbeRtt at {:?}, expected at t_m + 10 s = 41 s (first event past it: 42 s)",
        entries[0]
    );
}

/// Status §48 follow-up (report only): TIED r_e samples, as a quantised
/// clock produces. The shipped filter refreshes t_m on `r_e <= m̂` (v1
/// `bbr_update_min_rtt`), so a recurring minimum keeps it fresh and ProbeRtt
/// never fires. The §8.4 formula line reads `r_e < m̂`; a strict filter
/// would restamp only on a new minimum, so on the same samples it expires
/// 10 s after the first sample and again after every ProbeRtt exit. That
/// second half is a model of the strict rule (`strict_entries`), not the
/// controller; the law is not changed.
#[test]
fn tied_min_rtt_samples_keep_the_filter_fresh_under_le_and_would_fire_probe_rtt_under_lt() {
    let mut h = H::new();
    let mut entries: Vec<u64> = Vec::new();
    let mut in_probe_rtt = false;
    for sec in 1..=40u64 {
        h.event(Duration::from_secs(sec), 10 * MS, 10, false, 0); // r_e == m̂ every second
        let now = h.bbr.mode == Mode::ProbeRtt;
        if now && !in_probe_rtt {
            entries.push(sec);
        }
        in_probe_rtt = now;
    }
    assert!(entries.is_empty(), "`<=`: ProbeRtt at {entries:?} while the minimum recurs every second");

    // strict `<`: t_m moves only on a new minimum (the first sample), and on ProbeRtt
    // exit one event after entry
    let (mut t_m, mut strict_entries) = (1u64, Vec::new());
    let mut sec = 2;
    while sec <= 40 {
        if sec - t_m > 10 {
            strict_entries.push(sec);
            t_m = sec + 1; // exit one event later restamps
            sec += 1;
        }
        sec += 1;
    }
    println!("[bbr_rs tie] `<=`: ProbeRtt entries {entries:?}; strict `<` (model): {strict_entries:?} over 40 s of tied samples");
    assert_eq!(strict_entries, vec![12, 24, 36]);
}

// ── W1 round 2: a one-round, delta-free ProbeRtt (derivation
//    w1-round2-probertt.md, T1-T3 and the advisor additions) ──

fn sec(s: u64) -> Duration {
    Duration::from_secs(s)
}

impl H {
    /// Plant m̂ = `d`, fresh as of clock time `t0`.
    fn plant_at(&mut self, t0: Duration, d: Duration) {
        self.clock.store(t0.as_nanos() as u64, Ordering::Relaxed);
        self.bbr.plant_min_rtt(d);
    }

    fn in_r(&self) -> bool {
        self.bbr.mode == Mode::ProbeRtt
    }

    /// A free-form ACK event at `t`: send `send` new packets at `t - rtt`,
    /// ack `samples` of them as loop-time samples of `rtt`, and report
    /// `acked` as the largest acked packet number (`None`: no `on_end_acks`
    /// call at all). `samples == 0` with `acked` set is an event without a
    /// sample.
    fn raw(&mut self, t: Duration, rtt: Duration, send: u64, samples: u64, acked: Option<u64>, in_flight: u64) {
        self.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
        let sent = self.at(t.saturating_sub(rtt));
        for _ in 0..send {
            self.pn += 1;
            self.bbr.on_sent(sent, 1200, self.pn);
        }
        for _ in 0..samples {
            self.bbr.ack(self.at(t), sent, 1200, false, rtt);
        }
        if acked.is_some() {
            self.bbr.on_end_acks(self.at(t), in_flight, false, acked);
        }
    }

    /// Events every second up to 9 s past `t0`, then every `step` until the
    /// first event in ProbeRtt (the filter has expired); the loaded `rtt`
    /// never refreshes it. Returns that event's time.
    fn drive_to_entry(&mut self, t0: Duration, step: Duration, rtt: Duration, n: u64, app_limited: bool) -> Duration {
        for k in 1..=9 {
            self.event(t0 + sec(k), rtt, n, app_limited, 0);
            assert!(!self.in_r(), "ProbeRtt at {k} s: the filter has not expired");
        }
        let mut t = t0 + sec(9);
        while t < t0 + sec(13) {
            t += step;
            self.event(t, rtt, n, app_limited, 0);
            if self.in_r() {
                assert!(t - t0 > sec(10), "ProbeRtt entered at {:?} after the plant, before expiry", t - t0);
                return t;
            }
        }
        panic!("no ProbeRtt within 13 s of the plant");
    }
}

/// W1r2 T1. In ProbeRtt the window is f x b-hat x (the pre-expiry model),
/// not f x the loaded sample the expiry event carries.
#[test]
fn probe_rtt_window_is_f_times_the_pre_expiry_model() {
    let mut h = H::new();
    h.plant_at(sec(1), 10 * MS);
    let mut t = sec(1);
    while !h.in_r() {
        t += 10 * MS;
        assert!(t < sec(13), "no ProbeRtt");
        h.event(t, 25 * MS, 100, false, 1_000_000);
    }
    assert_eq!(t, sec(1) + sec(10) + 10 * MS, "first event past the 10 s window");
    let q = h.bbr.qcc();
    assert!(q.bw >= 1_000_000, "non-vacuity: b-hat {} B/s", q.bw);
    let expect = (0.75f64 * (10_000 * q.bw) as f64 / 1e6) as u64;
    assert!(expect > 4800, "non-vacuity: expected window {expect} above min_cwnd");
    let w = h.bbr.window();
    assert!(w.abs_diff(expect) <= 1, "ProbeRtt window {w}, expected 0.75 x b-hat x 10 ms = {expect} (b-hat {})", q.bw);
    assert_eq!(q.rt_us, 10_000, "m-hat must not be reset to the loaded sample (25 ms) on entry");
}

/// W1r2 T2 (anchors 2, 10 and 40 ms): with the drain already met at entry,
/// ProbeRtt holds exactly one clean round. The entry event is the drain
/// moment, the next event sets E, the one after exits: time in ProbeRtt =
/// 2 m-hat.
#[test]
fn probe_rtt_holds_one_clean_round_at_two_rtts() {
    for a_us in [2_000u64, 10_000, 40_000] {
        let a = Duration::from_micros(a_us);
        let mut h = H::new();
        h.plant_at(sec(1), a);
        let te = h.drive_to_entry(sec(1), a, 2 * a, 10, false);
        h.event(te + a, a, 10, false, 0);
        assert!(h.in_r(), "anchor {a:?}: left ProbeRtt at entry+1 (E is set there, the exit test runs later)");
        h.event(te + 2 * a, a, 10, false, 0);
        assert!(!h.in_r(), "anchor {a:?}: still in ProbeRtt at entry+2, i.e. 2 m-hat after entry");
        assert_eq!(h.bbr.qcc().rt_us, a_us, "anchor {a:?}: fresh min installed");
    }
}

/// One rule, parameterised by the round count (the shipped count is 1). N clean
/// rounds exit at event 2N after entry.
#[test]
fn probe_rtt_round_count_parameter_holds_n_clean_rounds() {
    assert_eq!(PROBE_RTT_ROUNDS, 1);
    assert_eq!(BbrRsConfig::default().probe_rtt_rounds(), PROBE_RTT_ROUNDS, "the shipped count is the constant, no env");
    let a = 10 * MS;
    for n in 1..=3u32 {
        let mut h = H::with_probe_rtt(n, K_PROBE_RTT_GAIN);
        h.plant_at(sec(1), a);
        let te = h.drive_to_entry(sec(1), a, 2 * a, 10, false);
        let mut exit_at = None;
        for k in 1..=(2 * n + 2) {
            h.event(te + a * k, a, 10, false, 0);
            if !h.in_r() {
                exit_at = Some(k);
                break;
            }
        }
        assert_eq!(exit_at, Some(2 * n), "{n} clean round(s): exit at event 2N after entry");
    }
}

/// W1r2 T3 case A: ProbeRtt installs the min of the clean round's samples
/// (the drain-moment event's loaded sample excluded), not the loaded
/// expiry sample.
#[test]
fn probe_rtt_exit_installs_the_fresh_round_min() {
    let mut h = H::new();
    h.plant_at(Duration::ZERO, 10 * MS);
    let mut t = Duration::ZERO;
    while !h.in_r() {
        t += 100 * MS;
        assert!(t < sec(13), "no ProbeRtt");
        h.event(t, 25 * MS, 10, false, 0);
    }
    assert_eq!(h.bbr.qcc().rt_us, 10_000, "pre-expiry model kept in ProbeRtt");
    h.event(t + 100 * MS, 12 * MS, 10, false, 0);
    h.event(t + 200 * MS, Duration::from_micros(11_500), 10, false, 0);
    assert!(!h.in_r(), "exit at entry+2");
    for k in 3..6 {
        h.event(t + 100 * MS * k, Duration::from_micros(11_800), 10, false, 0);
    }
    assert_eq!(h.bbr.qcc().rt_us, 11_500, "m-hat is the clean round's min, not the 25 ms expiry sample");
}

/// W1r2 T3 case B: a latched-low model (the section 47 scale, 50 us) is
/// discarded by one drained round.
#[test]
fn probe_rtt_refreshes_a_latched_low_min() {
    // Every event here ends on a drained pipe (in-flight 0): the idle restart would re-sample b-hat on each
    // flight, which this m-hat test is not about, so it runs on the sampler without the restart.
    let mut h = H::new();
    h.plant_at(Duration::ZERO, Duration::from_micros(50));
    let mut t = Duration::ZERO;
    while !h.in_r() {
        t += 100 * MS;
        assert!(t < sec(13), "no ProbeRtt");
        h.event(t, 2 * MS, 100, false, 0);
    }
    assert_eq!(h.bbr.window(), 4800, "0.75 x b-hat x 50 us is below min_cwnd");
    h.event(t + 100 * MS, 2 * MS, 100, false, 0);
    h.event(t + 200 * MS, 2 * MS, 100, false, 0);
    assert!(!h.in_r());
    // The restart samples each drained flight at its own rate (b-hat is higher than the planted one), and the
    // window climbs toward 2 b-hat m-hat by the bytes acked: give it the events it needs.
    for k in 3..6 {
        h.event(t + 100 * MS * k, 2 * MS, 100, false, 0);
    }
    let q = h.bbr.qcc();
    assert_eq!(q.rt_us, 2_000);
    assert!(h.bbr.window() >= 2 * q.bw * 2 / 1000, "window {} < 2 b-hat m-hat", h.bbr.window());
}

/// Advisor (a): expiry on an app-limited leg. Entry reads only the filter
/// age (it needs no non-app-limited ack), and the clean round's samples
/// refresh m-hat although every event is app-limited. Before the fix the
/// expiry event itself reset m-hat to its sample.
#[test]
fn probe_rtt_expiry_on_an_app_limited_leg_still_refreshes_m_hat() {
    for idle_gap in [false, true] {
        let mut h = H::new();
        h.plant_at(sec(1), 10 * MS);
        let te = if idle_gap {
            // no ack for 20 s, then the first (app-limited) ack
            h.event(sec(2), 15 * MS, 10, true, 0);
            let t = sec(22);
            h.event(t, 15 * MS, 10, true, 0);
            assert!(h.in_r(), "idle restart: the first ack past expiry enters ProbeRtt");
            t
        } else {
            h.drive_to_entry(sec(1), 100 * MS, 15 * MS, 10, true)
        };
        assert_eq!(h.bbr.qcc().rt_us, 10_000, "idle={idle_gap}: the pre-expiry model, not the expiry sample");
        h.event(te + 100 * MS, 15 * MS, 10, true, 0);
        assert!(h.in_r());
        h.event(te + 200 * MS, 15 * MS, 10, true, 0);
        assert!(!h.in_r(), "idle={idle_gap}: an app-limited leg must still exit at entry+2");
        assert_eq!(h.bbr.qcc().rt_us, 15_000, "idle={idle_gap}: refreshed from the app-limited clean round");
        assert_eq!(h.bbr.qcc().qage_us, 0, "idle={idle_gap}: the stamp restarted at exit");
    }
}

/// Advisor (b), all samples lost: the events after the drain carry no
/// sample. m-hat is kept (never empty or zero) and the state still exits,
/// on the second event past the drain.
#[test]
fn probe_rtt_with_no_post_drain_samples_keeps_m_hat_and_exits() {
    let mut h = H::new();
    h.plant_at(sec(1), 10 * MS);
    let te = h.drive_to_entry(sec(1), 20 * MS, 25 * MS, 10, false);
    for k in 1..=2u32 {
        let top = h.pn + 5;
        h.raw(te + 20 * MS * k, 25 * MS, 5, 0, Some(top), 0);
        if k == 1 {
            assert!(h.in_r(), "E is set at the first post-drain ack");
        }
    }
    assert!(!h.in_r(), "exit at the second event past the drain even with no sample");
    let q = h.bbr.qcc();
    assert_eq!(q.rt_us, 10_000, "no sample: the model is kept");
    assert_eq!(q.qage_us, 0);
}

/// Advisor (b), nothing sent after P_d: acks that cover only packets sent
/// before the drain do not set E, so ProbeRtt waits. The wait is harmless
/// (the leg is idle) and ends exactly two events after the first
/// post-drain ack.
#[test]
fn probe_rtt_waits_for_the_first_post_drain_ack_then_exits() {
    let mut h = H::new();
    h.plant_at(sec(1), 10 * MS);
    let te = h.drive_to_entry(sec(1), 20 * MS, 25 * MS, 10, false);
    let p_d = h.pn;
    for k in 1..=50u32 {
        let t = te + 100 * MS * k;
        h.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
        h.bbr.ack(h.at(t), h.at(t - 30 * MS), 1200, false, 30 * MS);
        h.bbr.on_end_acks(h.at(t), 0, false, Some(p_d));
        assert!(h.in_r(), "event {k}: no post-drain ack yet");
    }
    let t = te + sec(6);
    h.event(t, 12 * MS, 10, false, 0);
    assert!(h.in_r());
    h.event(t + 20 * MS, 12 * MS, 10, false, 0);
    assert!(!h.in_r());
    assert_eq!(h.bbr.qcc().rt_us, 12_000);
}

/// Advisor (c): a loss burst across the markers. The packets after P_d are
/// lost, then E itself is lost; ProbeRtt still exits at the second acking
/// event past the drain, with the min over the samples that arrived.
#[test]
fn probe_rtt_exits_after_burst_loss_across_the_markers() {
    let mut h = H::new();
    h.plant_at(sec(1), 10 * MS);
    let te = h.drive_to_entry(sec(1), 20 * MS, 25 * MS, 10, false);
    // 30 packets after the drain, all lost
    h.raw(te + 5 * MS, Duration::ZERO, 30, 0, None, 0);
    // 10 more: the first ack past P_d sets E = the last of these
    let top = h.pn + 10;
    h.raw(te + 20 * MS, 12 * MS, 10, 3, Some(top - 7), 0);
    assert!(h.in_r(), "E set, not yet reached");
    let e = h.pn;
    // 30 more, lost (E is among the unacked); then 10 more, the last acked
    h.raw(te + 30 * MS, Duration::ZERO, 30, 0, None, 0);
    let top = h.pn + 10;
    h.raw(te + 60 * MS, 18 * MS, 10, 3, Some(top), 0);
    assert!(top >= e);
    assert!(!h.in_r(), "exit at the first ack >= E, the second acking event after the drain");
    assert_eq!(h.bbr.qcc().rt_us, 12_000, "the min of the samples that arrived (12 ms, 18 ms)");
}

/// NO-MODE-SWITCH witness: ProbeRtt reads no dial. The config holds no
/// delta, rho or hint, and two identical streams give identical windows.
#[test]
fn probe_rtt_window_reads_no_dial() {
    let dbg = format!("{:?}", BbrRsConfig::default()).to_lowercase();
    for k in ["delta", "rho", "hint"] {
        assert!(!dbg.contains(k), "{k} in the controller config: {dbg}");
    }
    let trace = || {
        let mut h = H::new();
        h.plant_at(sec(1), 10 * MS);
        let te = h.drive_to_entry(sec(1), 10 * MS, 25 * MS, 20, false);
        let mut v = vec![h.bbr.window()];
        for k in 1..=2 {
            h.event(te + 10 * MS * k, 10 * MS, 20, false, 0);
            v.push(h.bbr.window());
        }
        v
    };
    assert_eq!(trace(), trace());
}
// ── §12.1: per-packet app-limited marking (BBR's P.is_app_limited) ────

/// Execution witness behind `qal=`: an app-limited ack event opens a bubble and the
/// sends after it are stamped; a never-app-limited run counts 0/0/0.
#[test]
fn qal_witness_counts_marked_sends_and_bubbles() {
    let rtt = 10 * MS;
    let mut h = H::new();
    for k in 0..20u32 {
        h.event(rtt + MS * (k * 10), rtt, 10, false, 0);
    }
    assert_eq!(h.bbr.qcc().qal, (0, 0, 0), "never app-limited");

    let mut h = H::new();
    h.event(rtt, rtt, 10, true, 12_000); // bubble opens at the end of this ack event
    let b = h.bbr.qcc().qal;
    assert_eq!((b.0, b.1), (0, 1));
    h.event(rtt + 10 * MS, rtt, 10, true, 12_000); // sends in the bubble are marked
    let q = h.bbr.qcc().qal;
    assert_eq!(q.0, 1, "one record for the same-instant batch of 10 sends: {q:?}");
    assert!(q.1 >= 1, "bubbles_opened {q:?}");
}


/// A bursty app-limited flight acked while quinn's bit reads `false` (the ack-time
/// bit: quinn is still sending, or window- or pacing-blocked) must not lower the
/// max, even more than one filter window of rounds later. Today the unflagged
/// sample replaces the expired filter with one frame's delivery rate.
#[test]
fn an_app_limited_flight_acked_unflagged_cannot_lower_the_max() {
    let t0 = Instant::now();
    let mut est = RsBandwidthEstimation::default();
    let rtprop = 10 * MS;
    let pkt: u64 = 1200;
    let mut send_t = t0;
    for _ in 0..300 {
        est.on_sent(send_t);
        send_t += Duration::from_micros(100);
    }
    let mut sent_t = t0;
    let mut ack_t = t0 + rtprop;
    for _ in 0..300 {
        est.on_ack(ack_t, sent_t, pkt, 1, false, rtprop);
        sent_t += Duration::from_micros(100);
        ack_t += Duration::from_micros(100);
    }
    let established = est.get_estimate();
    assert!(established > 0);
    // The connection reports app-limited at the end of this ack event, with one flight outstanding.
    est.mark_app_limited(50 * pkt);
    // The burst: sent inside the bubble, spaced like a frame (1/10 of the rate), acked unflagged
    // 20 rounds later (the filter's window is 10).
    let mut send_t = ack_t + MS;
    for _ in 0..50 {
        est.on_sent(send_t);
        send_t += MS;
    }
    let mut sent_t = ack_t + MS;
    let mut ack_t2 = ack_t + MS + rtprop;
    for _ in 0..50 {
        est.on_ack(ack_t2, sent_t, pkt, 21, false, rtprop);
        sent_t += MS;
        ack_t2 += MS;
    }
    assert_eq!(est.get_estimate(), established, "unflagged acks of an app-limited flight depressed the max");
}

/// Startup must not leave on an app-limited round: three ack events, the first
/// reporting app-limited with a flight outstanding, then two the connection
/// reports unflagged (the second with a loss, so recovery is entered). Every packet
/// of those flights was sent inside the bubble.
#[test]
fn startup_does_not_exit_on_an_app_limited_round() {
    let mut h = H::new();
    h.bbr.plant_min_rtt(10 * MS);
    h.event(10 * MS * 2, 10 * MS, 100, true, 100 * 1200);
    h.event(10 * MS * 3, 10 * MS, 100, false, 100 * 1200);
    // a loss in the next flight: recovery, which is what ends Startup on an unflagged round
    let t = 10 * MS * 4;
    h.clock.store(t.as_nanos() as u64, Ordering::Relaxed);
    let sent = h.at(t - 10 * MS);
    for _ in 0..100 {
        h.pn += 1;
        h.bbr.on_sent(sent, 1200, h.pn);
    }
    for _ in 0..100 {
        h.bbr.ack(h.at(t), sent, 1200, false, 10 * MS);
    }
    h.bbr.on_congestion_event(h.at(t), sent, false, 1200);
    h.bbr.on_end_acks(h.at(t), 100 * 1200, false, Some(h.pn));
    assert_eq!(h.bbr.mode, Mode::Startup, "left Startup on a round whose packets were all sent app-limited");
    assert!(!h.bbr.is_at_full_bandwidth);
}

// ── bbrrs-idle-restart (C1): the sampler's pipe restart ──

/// Two flights 180 ms apart on a drained pipe, both with a 10 ms loop time: 5 packets,
/// then 10. Returns b-hat after each. The second flight reads 1.2 MB/s when its send
/// burst and delivery clock restart at its first send; otherwise its sample spans the
/// idle gap (a (gap + RTT) / RTT under-read) and the raise-only max filter never sees it.
fn idle_gap_bhat() -> (u64, u64) {
    let mut h = H::new();
    h.event(20 * MS, 10 * MS, 5, false, 0);
    let first = h.bbr.qcc().bw;
    h.event(200 * MS, 10 * MS, 10, false, 0);
    (first, h.bbr.qcc().bw)
}

/// The defect (commit `a4092695`): the sampler's restart tested `sent.is_empty()`, false after the first ack
/// (the ring keeps the last acked record), so the first flight after an idle gap read a (gap + RTT) / RTT
/// under-rate that the raise-only max filter hid. Red on the old rule (b-hat stays at the first flight's 600 000).
#[test]
fn idle_restart_reads_the_first_flight_after_an_idle_gap_at_its_own_rate() {
    let (first, after) = idle_gap_bhat();
    assert_eq!(first, 600_000, "5 x 1200 B over 10 ms");
    assert_eq!(after, 1_200_000, "10 x 1200 B over 10 ms: the gap is not in the interval");
}

/// `qidr` counts the ACK events that ended on a drained pipe, and its token always prints.
#[test]
fn qidr_counts_the_drained_ack_ends() {
    let mut h = H::new();
    h.event(20 * MS, 10 * MS, 5, false, 0);
    h.event(200 * MS, 10 * MS, 10, false, 3_000);
    h.event(400 * MS, 10 * MS, 10, false, 0);
    let q = h.bbr.qcc();
    assert_eq!(q.qidr, 2, "two ACK events ended with nothing in flight");
    assert!(q.token(0, 0, 0, 0).contains(" qidr=2"));
    assert!(H::new().bbr.qcc().token(0, 0, 0, 0).contains(" qidr=0"));
}

// ── bbrrs-probertt-nofull (C2): Startup's full-bandwidth test inside ProbeRtt ──

/// A Startup leg kept open by app-limited rounds until its min filter expires, with two
/// flat rounds already counted; then ProbeRtt's one clean round with unlimited ACK events.
/// Returns the controller after ProbeRtt's exit event.
fn startup_leg_through_probe_rtt() -> H {
    let mut h = H::new();
    h.plant_at(sec(1), 10 * MS);
    let te = h.drive_to_entry(sec(1), 10 * MS, 25 * MS, 10, true);
    assert!(h.in_r() && !h.bbr.is_at_full_bandwidth, "entered ProbeRtt still in Startup");
    let bw = h.bbr.max_bandwidth.get_estimate();
    assert!(bw > 0, "non-vacuity: b-hat {bw}");
    h.bbr.bw_at_last_round = 10 * bw; // no round counts as growth
    h.bbr.round_wo_bw_gain = 2; // one more flat round would end Startup
    h.event(te + 25 * MS, 25 * MS, 10, false, 0);
    h.event(te + 50 * MS, 25 * MS, 10, false, 0);
    assert!(!h.in_r(), "ProbeRtt's clean round is over");
    h
}

/// The defect: the plateau test ran on ProbeRtt's own rounds (their window is the ProbeRtt window, so flat
/// bandwidth there says nothing about the pipe), so a Startup leg that met ProbeRtt left Startup straight to
/// ProbeBw, never draining. Red on the old rule.
#[test]
fn probe_rtt_rounds_do_not_set_full_bandwidth_and_startup_resumes() {
    let h = startup_leg_through_probe_rtt();
    assert!(!h.bbr.is_at_full_bandwidth, "ProbeRtt's flat rounds set full bandwidth");
    assert_eq!(h.bbr.round_wo_bw_gain, 2, "ProbeRtt's rounds were counted");
    assert_eq!(h.bbr.mode, Mode::Startup, "ProbeRtt exit skipped Startup/Drain");
}

// ── the gauges' execution witnesses (`qnfs=`) ──

/// `qnfs` counts the round starts inside ProbeRtt whose full-bandwidth test was skipped; the token always prints.
#[test]
fn qnfs_counts_the_skipped_full_bandwidth_tests() {
    let q = startup_leg_through_probe_rtt().bbr.qcc();
    assert!(q.qnfs >= 1, "{q:?}");
    assert!(q.token(0, 0, 0, 0).contains(&format!(" qnfs={}", q.qnfs)));
    assert!(H::new().bbr.qcc().token(0, 0, 0, 0).contains(" qnfs=0"));
}

// ── cc-fix-startup-excess-acked: Startup's target carries no ack-aggregation term ──

/// An app-limited Startup leg at the planted rate (12 MB/s, m-hat 10 ms) until the window
/// stops growing, then one compressed ACK burst: 500 packets sent at the last event and acked
/// 1 ms later. Returns (W before, T(2.885) before, W after, T(2.885) after, the burst's excess).
fn startup_ack_burst() -> (H, u64, u64, u64, u64, u64) {
    let mut h = H::new();
    h.bbr.plant_min_rtt(10 * MS);
    h.bbr.max_bandwidth.max_filter.update_max(0, 12_000_000);
    // 100 x 1200 B per 10 ms is the planted rate: no excess, and no sample raises b-hat.
    for i in 0..4u32 {
        h.event(10 * MS * (i + 2), 10 * MS, 100, true, 0);
    }
    assert_eq!(h.bbr.ack_aggregation.max_ack_height.get(), 0, "the steady events carry no excess");
    let (w0, t0) = (h.bbr.window(), h.bbr.get_target_cwnd(K_DEFAULT_HIGH_GAIN));
    h.event(10 * MS * 5 + MS, MS, 500, true, 0);
    let (w1, t1) = (h.bbr.window(), h.bbr.get_target_cwnd(K_DEFAULT_HIGH_GAIN));
    let e = h.bbr.ack_aggregation.max_ack_height.get();
    (h, w0, t0, w1, t1, e)
}

/// The defect (quinn's port): Startup grew while W < T(2.885) + excess_acked, so each ACK burst
/// raised the target by the burst and the never-decrease rule kept it (window-diagnosis §1.1
/// step 6). v1 adds the aggregation term only once the pipe is full. Red on the old rule
/// (W grows by the burst's 600 000 B).
#[test]
fn startup_window_does_not_grow_on_an_ack_burst_above_the_model_target() {
    let (h, w0, t0, w1, t1, e) = startup_ack_burst();
    assert_eq!(h.bbr.mode, Mode::Startup, "the regime under test is app-limited Startup");
    assert!(h.bbr.acked_bytes >= h.bbr.init_cwnd, "the initial-window clause is out");
    assert!(w0 >= t0, "before the burst W {w0} is at the model target {t0}");
    assert!(e > 0 && w0 < t1 + e, "non-vacuity: the burst's excess {e} lifts the port's target {t1} + e above W {w0}");
    assert_eq!(h.bbr.max_bandwidth.get_estimate(), 12_000_000, "b-hat unmoved");
    assert_eq!(w1, w0, "Startup grew on the ACK burst (T(2.885) {t1}, excess {e})");
}

/// `qsxe` counts the Startup events the port's `+ excess_acked` target would have grown; the
/// token always prints.
#[test]
fn qsxe_counts_the_startup_events_the_excess_term_would_have_grown() {
    let q = startup_ack_burst().0.bbr.qcc();
    assert_eq!(q.qsxe, 1, "{q:?}");
    assert!(q.token(0, 0, 0, 0).contains(" qsxe=1"));
    assert!(H::new().bbr.qcc().token(0, 0, 0, 0).contains(" qsxe=0"));
}

// ── cc-iw10: W_init = 10 x 1 200 B (Linux TCP_INIT_CWND, RFC 6928) ──

/// An app-limited Startup source at `rate` B/s (m-hat 10 ms planted, b-hat planted at `rate`, no
/// sample moves it), `pkts` packets per 10 ms event, from a cold controller. Returns the held
/// state after 50 events: (W, T(2.885), bytes per event, qcc).
fn startup_held(rate: u64, pkts: u64) -> (u64, u64, u64, Qcc) {
    let mut h = H::new();
    h.bbr.plant_min_rtt(10 * MS);
    h.bbr.max_bandwidth.max_filter.update_max(0, rate);
    for i in 0..50u32 {
        h.event(10 * MS * (i + 2), 10 * MS, pkts, true, 0);
    }
    assert_eq!(h.bbr.mode, Mode::Startup, "the regime under test is app-limited Startup");
    (h.bbr.window(), h.bbr.get_target_cwnd(K_DEFAULT_HIGH_GAIN), pkts * 1200, h.bbr.qcc())
}

/// The initial window is 10 packets of 1 200 B, in the config, the controller's window at
/// construction and the no-sample fallback of the model target (ProbeRtt window, recovery floor).
#[test]
fn initial_window_is_ten_packets() {
    let h = H::new();
    assert_eq!(h.bbr.initial_window(), 12_000);
    assert_eq!(h.bbr.window(), 12_000);
    assert_eq!(h.bbr.init_cwnd, 12_000);
    assert_eq!(h.bbr.get_target_cwnd(K_DEFAULT_HIGH_GAIN), 12_000, "no sample: the target is W_init");
    // The fallback floors before the first rate sample: the ProbeRtt window and the recovery floor
    // (they were 240 kB; the floor is Linux's).
    assert_eq!(h.bbr.get_probe_rtt_cwnd(), 12_000);
    let mut h = H::new();
    h.bbr.recovery_state = RecoveryState::Conservation;
    h.bbr.recovery_window = 5_000;
    h.bbr.calculate_recovery_window(0, 0, 0);
    assert_eq!(h.bbr.recovery_window, 12_000);
}

/// The held Startup window follows max(W_init-clause floor, T(2.885)): it tracks b-hat when the
/// model target is above the clause floor, and holds near 2*W_init (ledger K17: the sum of the
/// acked bytes until W_init is delivered) when it is below. On the old 200-packet window both
/// b-hat rows sat at about 2*W_init = 480 kB, so the 2x b-hat difference did not show in W.
#[test]
fn startup_held_window_follows_the_model_target_above_the_initial_window_floor() {
    let w_init = 12_000;
    // b-hat 2 MB/s and 4 MB/s: T(2.885) = 57.7 kB and 115.4 kB, both above 2*W_init.
    let (w1, t1, a1, q1) = startup_held(2_000_000, 17);
    let (w2, t2, a2, q2) = startup_held(4_000_000, 34);
    assert!(t1 > 2 * w_init && t2 > 2 * t1 - 2000, "plant: T {t1}, {t2}");
    assert!((t1..t1 + a1).contains(&w1), "W {w1} must be in [T, T + one event) = [{t1}, {})", t1 + a1);
    assert!((t2..t2 + a2).contains(&w2), "W {w2} must be in [T, T + one event) = [{t2}, {})", t2 + a2);
    assert!(w2 as f64 > 1.8 * w1 as f64, "W follows b-hat: {w1} -> {w2} for a 2x b-hat");
    assert_eq!(q1.qsxi + q2.qsxi, 0, "the model target grew every event: the clause is never the one");
    // b-hat 0.2 MB/s: T(2.885) = 5.8 kB, below W_init. The clause grows W by the acked bytes
    // until W_init is delivered: W ends in [2*W_init - one event, 2*W_init).
    let (w3, t3, a3, q3) = startup_held(200_000, 2);
    assert!(t3 < w_init, "plant: T {t3}");
    assert!((2 * w_init - a3..2 * w_init).contains(&w3), "W {w3} must be in [2*W_init - {a3}, 2*W_init)");
    assert_eq!(q3.qsxi, 4, "{q3:?}: events 1-4 were grown by the clause alone");
    assert!(q3.token(0, 0, 0, 0).contains(" qsxi=4"));
    assert!(H::new().bbr.qcc().token(0, 0, 0, 0).contains(" qsxi=0"));
}
