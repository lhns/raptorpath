//! The `[INTAKE]` gauge: the sojourn of a packet in the kernel-TUN intake (paper §6.8, "the δ seat" is open).
//!
//! Gauge only: it reads, it signals nothing and it drops nothing. The Linux reader stamps each packet when it
//! takes it from the kernel (`t_read`); the engine's dequeue takes `now − t_read` as the packet's sojourn.
//! Armed by the first engine tick (which runs under `RWM_DIAG` only), so the shipped path adds one clock
//! read per packet in the reader and nothing at the dequeue. Kernel-TUN sources only: the memory devices
//! carry no stamp and print nothing.
//!
//! Per 100 ms window one line: count, `smin` (the window's minimum sojourn: the standing-queue signal, a
//! CoDel-style test), window p50/p95/p99/max, the channel's depth max (sampled every engine iteration, so
//! it is seen while the intake is paused too), the reader's `chan_full` count, and the ring's `tx_dropped`
//! from sysfs. `smin_ivl` is the minimum over the last completed `interval = R + L̂` (R = max RTprop over live paths, L̂ = max
//! loop latency); `ep` counts the episodes (runs of intervals with smin_ivl > `tgt_us` = q(δ)·R) the law would
//! see, `ivl_above=<n>/<intervals>`. Would-signal counts only. `cum_*` are
//! quantiles over everything since the first tick (1/8-octave buckets, ≤ 12.5 % low).

use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::Relaxed};
use std::sync::Arc;

/// Window length, µs.
const WINDOW_US: u64 = 100_000;
/// Samples kept per window (a packet beyond it still counts).
const MAX_SAMPLES: usize = 1 << 15;
const BUCKETS: usize = 256;

/// What the reader task and the sysfs name share with the engine's gauge.
#[derive(Default)]
pub(crate) struct IntakeShared {
    /// Packets the reader sent to the channel.
    pub sends: AtomicU64,
    /// Sends that found the channel full (the reader then waits: today's blocking).
    pub full: AtomicU64,
    /// `/sys/class/net/<name>/statistics/tx_dropped`, the tun ring's tail drops.
    pub ring: Option<String>,
    /// Set by the engine's first `[INTAKE]` tick (`RWM_DIAG`): arms the writer's `[TUNW]` gauge.
    pub armed: AtomicBool,
}

/// The `[TUNW]` gauge, in the TUN writer task: per 100 ms window of the delivery side, the packets written to
/// the kernel (`n`), the writer channel's largest depth seen at a write (`dmax`, packets delivered but not yet
/// written) and the largest gap between two writes (`gap_max_us`). A window is closed by the first write after
/// it ends, so `span_us` (window start to that write) exceeds 100 ms exactly when the delivery side stalled.
/// Gauge only: it reads the clock and the channel length, nothing else.
#[derive(Default)]
pub(crate) struct WriteGauge {
    win_start: u64,
    last: u64,
    n: u64,
    dmax: usize,
    gap_max: u64,
}

impl WriteGauge {
    /// One write, with the channel depth behind it. Returns the line of the window it closed, if any.
    pub(crate) fn write(&mut self, shared: &IntakeShared, now_us: u64, depth: usize) -> Option<String> {
        if !shared.armed.load(Relaxed) {
            return None;
        }
        let mut out = None;
        if self.win_start == 0 {
            self.win_start = now_us;
            self.last = now_us;
        } else if now_us.saturating_sub(self.win_start) >= WINDOW_US {
            out = Some(format!(
                "[TUNW] t_us={} span_us={} n={} dmax={} gap_max_us={}",
                self.win_start,
                now_us - self.win_start,
                self.n,
                self.dmax,
                self.gap_max.max(now_us.saturating_sub(self.last))
            ));
            self.win_start = now_us;
            self.n = 0;
            self.dmax = 0;
            self.gap_max = 0;
            self.last = now_us;
        }
        self.gap_max = self.gap_max.max(now_us.saturating_sub(self.last));
        self.last = now_us;
        self.n += 1;
        self.dmax = self.dmax.max(depth);
        out
    }
}

/// The live inputs of the interval law, µs (`None` = no sample).
#[derive(Clone, Copy, Default)]
pub(crate) struct IntakeInputs {
    pub rtp_min_us: Option<u64>,
    pub rtp_max_us: Option<u64>,
    pub lhat_us: Option<u64>,
    /// The would-be target, `q(δ)·R` (read-only: nothing is signalled).
    pub tgt_us: Option<u64>,
}

pub(crate) struct IntakeGauge {
    shared: Arc<IntakeShared>,
    armed: bool,
    win_start: u64,
    soj: Vec<u32>,
    count: u64,
    smin: u64,
    depth_max: usize,
    ivl_start: u64,
    ivl_min: u64,
    ivl_last: Option<u64>,
    /// Intervals whose min sojourn was above the target, and the episodes (runs of such intervals) among them:
    /// what the law would count, as a would-signal gauge only.
    ivl_above: u64,
    ivl_n: u64,
    ep: u64,
    prev_above: bool,
    cum: [u32; BUCKETS],
    cum_n: u64,
    last_sends: u64,
    last_full: u64,
    last_ring: Option<u64>,
}

fn bucket(v: u64) -> usize {
    if v < 8 {
        return v as usize;
    }
    let l = 63 - v.leading_zeros() as usize;
    (((l - 2) * 8) + ((v >> (l - 3)) & 7) as usize).min(BUCKETS - 1)
}

fn bucket_low(i: usize) -> u64 {
    if i < 8 {
        return i as u64;
    }
    let l = i / 8 + 2;
    (8 + (i % 8) as u64) << (l - 3)
}

/// Nearest-rank quantile of an ascending slice (`q` in 0..=1); 0 when empty.
fn quantile(sorted: &[u32], q: f64) -> u32 {
    if sorted.is_empty() {
        return 0;
    }
    let i = ((sorted.len() as f64 * q).ceil() as usize).clamp(1, sorted.len()) - 1;
    sorted[i]
}

impl IntakeGauge {
    pub(crate) fn new(shared: Arc<IntakeShared>) -> Self {
        IntakeGauge {
            shared,
            armed: false,
            win_start: 0,
            soj: Vec::new(),
            count: 0,
            smin: u64::MAX,
            depth_max: 0,
            ivl_start: 0,
            ivl_min: u64::MAX,
            ivl_last: None,
            ivl_above: 0,
            ivl_n: 0,
            ep: 0,
            prev_above: false,
            cum: [0; BUCKETS],
            cum_n: 0,
            last_sends: 0,
            last_full: 0,
            last_ring: None,
        }
    }

    pub(crate) fn armed(&self) -> bool {
        self.armed
    }

    /// One packet taken by the engine, `sojourn_us` after the reader took it from the kernel.
    pub(crate) fn record(&mut self, sojourn_us: u64) {
        self.count += 1;
        self.smin = self.smin.min(sojourn_us);
        self.ivl_min = self.ivl_min.min(sojourn_us);
        if self.soj.len() < MAX_SAMPLES {
            self.soj.push(sojourn_us.min(u32::MAX as u64) as u32);
        }
        self.cum[bucket(sojourn_us)] += 1;
        self.cum_n += 1;
    }

    fn cum_q(&self, q: f64) -> u64 {
        let rank = ((self.cum_n as f64 * q).ceil() as u64).max(1);
        let mut acc = 0u64;
        for (i, c) in self.cum.iter().enumerate() {
            acc += *c as u64;
            if acc >= rank {
                return bucket_low(i);
            }
        }
        0
    }

    fn ring_now(&self) -> Option<u64> {
        let p = self.shared.ring.as_ref()?;
        std::fs::read_to_string(p).ok()?.trim().parse().ok()
    }

    /// Called every engine iteration (under `RWM_DIAG`): samples the depth, and closes the window when due,
    /// returning the `[INTAKE]` line (none for a window with no traffic).
    pub(crate) fn tick(&mut self, now_us: u64, depth: usize, inp: IntakeInputs) -> Option<String> {
        if !self.armed {
            self.armed = true;
            self.shared.armed.store(true, Relaxed);
            self.win_start = now_us;
            self.ivl_start = now_us;
            self.last_ring = self.ring_now();
            self.last_sends = self.shared.sends.load(Relaxed);
            self.last_full = self.shared.full.load(Relaxed);
        }
        self.depth_max = self.depth_max.max(depth);
        let ivl = match (inp.rtp_max_us, inp.lhat_us) {
            (Some(r), Some(l)) => Some(r + l),
            _ => None,
        };
        if let Some(iv) = ivl {
            if now_us.saturating_sub(self.ivl_start) >= iv {
                self.ivl_last = (self.ivl_min != u64::MAX).then_some(self.ivl_min);
                if let (Some(m), Some(t)) = (self.ivl_last, inp.tgt_us) {
                    self.ivl_n += 1;
                    let above = m > t;
                    self.ivl_above += above as u64;
                    self.ep += (above && !self.prev_above) as u64;
                    self.prev_above = above;
                }
                self.ivl_min = u64::MAX;
                self.ivl_start = now_us;
            }
        }
        if now_us.saturating_sub(self.win_start) < WINDOW_US {
            return None;
        }
        let sends = self.shared.sends.load(Relaxed);
        let full = self.shared.full.load(Relaxed);
        let (d_sends, d_full) = (sends - self.last_sends, full - self.last_full);
        self.last_sends = sends;
        self.last_full = full;
        let ring = self.ring_now();
        let ring_s = match (ring, self.last_ring) {
            (Some(r), Some(l)) => (r.saturating_sub(l)).to_string(),
            _ => "na".into(),
        };
        self.last_ring = ring;
        let line = if self.count == 0 && d_sends == 0 && self.depth_max == 0 {
            None
        } else {
            self.soj.sort_unstable();
            let na = |v: Option<u64>| v.map_or("na".to_string(), |x| x.to_string());
            let smin = (self.count > 0).then_some(self.smin);
            Some(format!(
                "[INTAKE] t={:.1}s n={} smin_us={} p50_us={} p95_us={} p99_us={} max_us={} depth_max={} chan_full={}/{} ring_drop={} smin_ivl_us={} ivl_us={} tgt_us={} r_us={} rtp_min_us={} rtp_max_us={} lhat_us={} ivl_above={}/{} ep={} cum_p50_us={} cum_p95_us={} cum_p99_us={} cum_n={}",
                now_us as f64 / 1e6,
                self.count,
                na(smin),
                quantile(&self.soj, 0.50),
                quantile(&self.soj, 0.95),
                quantile(&self.soj, 0.99),
                self.soj.last().copied().unwrap_or(0),
                self.depth_max,
                d_full,
                d_sends,
                ring_s,
                na(self.ivl_last),
                na(ivl),
                na(inp.tgt_us),
                na(inp.rtp_max_us),
                na(inp.rtp_min_us),
                na(inp.rtp_max_us),
                na(inp.lhat_us),
                self.ivl_above,
                self.ivl_n,
                self.ep,
                self.cum_q(0.50),
                self.cum_q(0.95),
                self.cum_q(0.99),
                self.cum_n,
            ))
        };
        self.win_start = now_us;
        self.soj.clear();
        self.count = 0;
        self.smin = u64::MAX;
        self.depth_max = 0;
        line
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn g() -> IntakeGauge {
        IntakeGauge::new(Arc::new(IntakeShared::default()))
    }

    #[test]
    fn buckets_are_monotone_and_close() {
        let mut last = 0;
        for v in 0..200_000u64 {
            let b = bucket(v);
            assert!(b >= last);
            last = b;
            let lo = bucket_low(b);
            assert!(lo <= v && v - lo <= (v / 8).max(0), "v={v} lo={lo}");
        }
    }

    #[test]
    fn window_reports_min_and_quantiles_and_depth() {
        let mut g = g();
        assert!(g.tick(0, 3, IntakeInputs::default()).is_none());
        for s in [5_000u64, 9_000, 7_000, 100_000] {
            g.record(s);
        }
        assert!(g.tick(50_000, 40, IntakeInputs::default()).is_none(), "window not due");
        let inp = IntakeInputs { rtp_min_us: Some(40_000), rtp_max_us: Some(80_000), lhat_us: Some(5_000), tgt_us: Some(5_000) };
        let l = g.tick(100_000, 7, inp).expect("a line");
        for want in ["n=4 ", "smin_us=5000 ", "p50_us=7000 ", "max_us=100000 ", "depth_max=40 ", "ivl_us=85000 ", "rtp_min_us=40000 ", "lhat_us=5000 "] {
            assert!(l.contains(want), "{want} in {l}");
        }
        assert!(g.tick(200_000, 0, inp).is_none(), "an idle window prints nothing");
    }

    #[test]
    fn interval_min_is_the_last_completed_interval() {
        let mut g = g();
        let inp = IntakeInputs { rtp_min_us: Some(40_000), rtp_max_us: Some(80_000), lhat_us: Some(5_000), tgt_us: Some(5_000) };
        g.tick(0, 0, inp);
        g.record(3_000);
        g.record(9_000);
        g.tick(85_000, 0, inp);
        g.record(20_000);
        let l = g.tick(100_000, 0, inp).unwrap();
        assert!(l.contains("smin_ivl_us=3000 "), "{l}");
        // 3 ms is below the 5 ms target: no episode; a later interval at 20 ms is one, and stays one.
        assert!(l.contains("ep=0 "), "{l}");
        g.tick(170_000, 0, inp);
        g.record(20_000);
        g.record(30_000);
        let l = g.tick(260_000, 0, inp).unwrap();
        assert!(l.contains("ep=1 "), "{l}");
    }
}
