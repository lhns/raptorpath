//! T-send (paper §4.4 "t_sym, the send slot time"; `docs/derivations/rate-startup-tsend.md`):
//! R04's t_sym from path i's `symbols_sent` counter read over the A* anchor's horizon,
//!
//! ```text
//! t_sym = 1 / x̂,   x̂ = Σ c_b / Σ Δt_b over path i's buckets closed in (t − H, t],   H = clamp(8·SRTT, 0.5 s, 10 s)
//! ```
//!
//! instead of the 2 s report tick's EWMA. `RWM_RATE_TSEND` (default off) gates only the feed:
//! an unfed meter reads 0 and the rate law falls back to the EWMA, so the off arm is the
//! shipped law. Compiled with `test-seams` only, so the release binary is unchanged.

use std::time::{Duration, Instant};

use super::anchor::SendRateAnchor;
use super::estimator::LossEstimator;

/// Path i's send-rate meter: the anchor's buckets, horizon and clock-gap quarantine, read as
/// the windowed mean (the anchor itself reads the windowed max for A*).
#[derive(Debug, Default)]
pub struct SendMeter {
    anchor: SendRateAnchor,
    /// The counter at the previous feed (None before the first feed, which only seeds it).
    last_sent: Option<u64>,
    /// The last valid windowed mean, symbols/s (0 before the first: the law reads the EWMA).
    xhat: f64,
    /// H and 8·SRTT at the last feed, seconds (the `tsend=` gauge's clamp reading).
    h_s: f64,
    srtt8_s: f64,
}

impl SendMeter {
    /// Feed path i's cumulative `symbols_sent` at `now`. The first call only seeds the
    /// previous count; calls with no new sends are skipped (the report feed's idle rule).
    pub fn feed(&mut self, now: Instant, sent_total: u64, srtt: Duration) {
        let Some(prev) = self.last_sent.replace(sent_total) else {
            self.anchor.on_send(now, 0, srtt);
            return;
        };
        let n = sent_total.saturating_sub(prev);
        if n == 0 {
            return;
        }
        self.anchor.on_send(now, n, srtt);
        // Hold: no valid mean (idle longer than H, quarantine) keeps the last value.
        if let Some(x) = self.anchor.window_mean(now, srtt) {
            self.xhat = x;
        }
        self.h_s = SendRateAnchor::horizon_s(srtt);
        self.srtt8_s = 8.0 * srtt.as_secs_f64();
    }

    /// x̂ in symbols/s; 0 before the first valid mean.
    pub fn xhat(&self) -> f64 {
        self.xhat
    }

    /// The throughput (bytes/s) R04's t_sym reads: x̂·s once valid, else the shipped EWMA.
    pub fn law_tput(&self, ewma_bytes_per_s: f64, symbol_size: u16) -> f64 {
        if self.xhat > 0.0 {
            self.xhat * symbol_size as f64
        } else {
            ewma_bytes_per_s
        }
    }

    /// `[SPAN]` gauge token: ` tsend=x<x̂>/h<H ms>/s<8·SRTT ms>`.
    pub fn token(&self) -> String {
        format!(" tsend=x{:.0}/h{:.0}/s{:.0}", self.xhat, self.h_s * 1e3, self.srtt8_s * 1e3)
    }
}

/// The feed site's call (`net/control_msg.rs`, the ADR-0013 stats blocks): a no-op unless
/// `RWM_RATE_TSEND` is set.
pub fn feed(est: &mut LossEstimator, sent_total: u64) {
    if crate::gates::get().rate_tsend {
        let srtt = est.rtt();
        est.tsend.feed(crate::clock::now(), sent_total, srtt);
    }
}

/// The `[SPAN]` token for the worst-ε path the law reads; empty with the switch off, so the
/// off arm's log is unchanged.
pub fn span_token(est: Option<&LossEstimator>) -> String {
    match est {
        Some(e) if crate::gates::get().rate_tsend => e.tsend.token(),
        _ => String::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const SRTT: Duration = Duration::from_millis(20);

    /// Feed `rate` symbols/s as a cumulative counter every `step` from `t0` for `dur`;
    /// returns the end instant and counter.
    fn run(m: &mut SendMeter, t0: Instant, sent0: u64, rate: f64, step: Duration, dur: Duration) -> (Instant, u64) {
        let (mut t, mut sent, mut acc) = (t0, sent0, 0.0f64);
        let n = (dur.as_secs_f64() / step.as_secs_f64()).round() as u64;
        for _ in 0..n {
            t += step;
            acc += rate * step.as_secs_f64();
            let whole = acc.floor();
            acc -= whole;
            sent += whole as u64;
            m.feed(t, sent, SRTT);
        }
        (t, sent)
    }

    #[test]
    fn mean_of_a_constant_feed_is_its_rate() {
        let mut m = SendMeter::default();
        let t0 = Instant::now();
        m.feed(t0, 0, SRTT);
        run(&mut m, t0, 0, 10_000.0, Duration::from_millis(1), Duration::from_millis(600));
        let x = m.xhat();
        assert!((x - 10_000.0).abs() <= 50.0, "x̂ {x} != 10 000 ± 0.5 %");
        // The law reads 1/x̂ per symbol: x̂·s bytes/s.
        assert_eq!(m.law_tput(123.0, 1200), x * 1200.0);
        assert!(m.token().starts_with(" tsend=x"), "{}", m.token());
        // SRTT 20 ms: 8·SRTT = 160 ms < 0.5 s, the floor binds.
        assert!(m.token().ends_with("/h500/s160"), "{}", m.token());
    }

    #[test]
    fn cold_until_a_quarter_horizon() {
        // H = 0.5 s at SRTT 20 ms, so the mean needs 125 ms of closed buckets (10 ms each).
        let mut m = SendMeter::default();
        let t0 = Instant::now();
        m.feed(t0, 0, SRTT);
        let (t, s) = run(&mut m, t0, 0, 10_000.0, Duration::from_millis(1), Duration::from_millis(100));
        assert_eq!(m.xhat(), 0.0, "warm before H/4");
        assert_eq!(m.law_tput(777.0, 1200), 777.0, "cold reads the EWMA");
        run(&mut m, t, s, 10_000.0, Duration::from_millis(1), Duration::from_millis(60));
        assert!(m.xhat() > 0.0, "cold after H/4 + one bucket");
    }

    #[test]
    fn holds_through_idle() {
        let mut m = SendMeter::default();
        let t0 = Instant::now();
        m.feed(t0, 0, SRTT);
        let (t, s) = run(&mut m, t0, 0, 10_000.0, Duration::from_millis(1), Duration::from_millis(600));
        let before = m.xhat();
        assert!(before > 0.0, "warm before the idle gap");
        // 3 s with acks but no sends: every feed is skipped.
        let mut tt = t;
        for _ in 0..300 {
            tt += Duration::from_millis(10);
            m.feed(tt, s, SRTT);
        }
        assert_eq!(m.xhat(), before, "idle must not move x̂");
        // One resume send after the gap: the bucket spans the gap (clock-gap discard), no valid mean: hold.
        m.feed(tt + Duration::from_millis(1), s + 1, SRTT);
        assert_eq!(m.xhat(), before, "a resume holds x̂, never back to the no-cap value");
    }

    #[test]
    fn first_feed_only_seeds() {
        let mut m = SendMeter::default();
        let t0 = Instant::now();
        m.feed(t0, 1_000_000, SRTT);
        run(&mut m, t0, 1_000_000, 10_000.0, Duration::from_millis(1), Duration::from_millis(300));
        let x = m.xhat();
        assert!((x - 10_000.0).abs() <= 50.0, "the seeded count leaked into the mean: {x}");
    }

    #[test]
    fn n1_and_n2_each_path_reads_its_own_rate() {
        let t0 = Instant::now();
        let mut a = SendMeter::default();
        a.feed(t0, 0, SRTT);
        run(&mut a, t0, 0, 10_000.0, Duration::from_millis(1), Duration::from_millis(600));
        let alone = a.xhat();
        // N = 2: a second path at 30 000 sym/s, fed on its own acks (2 ms apart).
        let mut a2 = SendMeter::default();
        let mut b = SendMeter::default();
        a2.feed(t0, 0, SRTT);
        b.feed(t0, 0, SRTT);
        run(&mut a2, t0, 0, 10_000.0, Duration::from_millis(1), Duration::from_millis(600));
        run(&mut b, t0, 0, 30_000.0, Duration::from_millis(2), Duration::from_millis(600));
        assert!((alone - 10_000.0).abs() <= 50.0, "N = 1: {alone}");
        assert_eq!(a2.xhat(), alone, "N = 2: path a's meter does not see path b");
        assert!((b.xhat() - 30_000.0).abs() <= 150.0, "N = 2: path b {}", b.xhat());
    }
}
