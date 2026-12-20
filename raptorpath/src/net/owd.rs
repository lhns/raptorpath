//! `[OWD]`: the receiver's one-way-delay gauge (screen G of the entrance-rate note, rev 3 §6.1).
//! Diagnostics only (`RWM_DIAG`): nothing reads it, nothing branches on it, and with the gate off
//! `observe` returns before touching any state.
//!
//! Per path, for every data batch: `o = arrival_us - batch_send_ts` (signed, offset included; the sim has
//! one clock, so the offset is 0 there). Two things are kept:
//!
//! * the floor `F = min over the last 5 buckets of 2 s of o` (H = 10 s), and
//! * per report window (`OWD_WIN_US`, default 50 ms, the note's T_fb), reset each window: n, min, p10 and
//!   mean of `o`, and of the excess `e = o - F` (F read after the window's last sample), plus the RFC 3550
//!   jitter `j` at that sample. A window is printed when the next arrival opens a later one, so every line
//!   has n > 0.
//!
//! `min` here is per window. The old `[WSTAMP] min=` was an all-time minimum; this is not.
//!
//! The ĵ witness (screen G4', `owd-screen4-rule.md`): per window, the RFC 3550 transit difference
//! `D = (arrival - prev arrival) - (send - prev send)` of consecutive batches on the path, split by the send gap:
//! `d0_*` for batches sent in the same clock tick as the previous one (back to back), `d1_*` for the rest;
//! `*_n` counts, `*_abs` the mean |D| (µs), `dsum` the signed sum of D (µs).

use std::collections::BTreeMap;
use std::sync::atomic::{AtomicU32, Ordering};

/// Bucket length of the floor, µs (`REPORT_INTERVAL`), and the number of buckets (H = 5 × 2 s).
const BUCKET_US: u64 = 2_000_000;
const BUCKETS: usize = 5;
/// Samples kept per window; past it the window counts but does not store (a bound, never reached at the sim's rates).
const WIN_MAX: usize = 1 << 16;

static NEXT_ID: AtomicU32 = AtomicU32::new(0);

#[derive(Default)]
struct PathOwd {
    win: u64,
    samples: Vec<i64>,
    n: u64,
    sum: i128,
    last_j_us: f64,
    /// (bucket index, min o in it), oldest first, at most `BUCKETS`.
    buckets: Vec<(u64, i64)>,
    /// The bucket the last sample fell in.
    bucket: u64,
    /// (send, arrival) of the previous batch on the path, for D.
    prev: Option<(u64, u64)>,
    /// Per window: back-to-back and spaced pairs: (count, sum |D|); signed sum of D.
    d0: (u64, i64),
    d1: (u64, i64),
    dsum: i64,
}

pub struct OwdGauge {
    on: bool,
    id: u32,
    win_us: u64,
    paths: BTreeMap<u32, PathOwd>,
}

impl OwdGauge {
    pub fn new(on: bool) -> Self {
        let win_us = std::env::var("OWD_WIN_US").ok().and_then(|v| v.parse().ok()).filter(|&w| w > 0).unwrap_or(50_000);
        Self { on, id: NEXT_ID.fetch_add(1, Ordering::Relaxed), win_us, paths: BTreeMap::new() }
    }

    pub fn on(&self) -> bool {
        self.on
    }

    /// One data arrival on `path_id`; `jitter_us` is the path's RFC 3550 estimate after this arrival.
    pub fn observe(&mut self, path_id: u32, send_ts_us: u64, arrival_us: u64, jitter_us: f64) {
        if !self.on {
            return;
        }
        let win = arrival_us / self.win_us;
        let p = self.paths.entry(path_id).or_default();
        if p.n > 0 && win != p.win {
            if let Some(l) = Self::close(self.id, path_id, self.win_us, p) {
                crate::readout!("{}", l);
            }
        }
        let o = arrival_us as i64 - send_ts_us as i64;
        if let Some((ps, pa)) = p.prev {
            let d = (arrival_us as i64 - pa as i64) - (send_ts_us as i64 - ps as i64);
            let acc = if send_ts_us == ps { &mut p.d0 } else { &mut p.d1 };
            acc.0 += 1;
            acc.1 += d.abs();
            p.dsum += d;
        }
        p.prev = Some((send_ts_us, arrival_us));
        let b = arrival_us / BUCKET_US;
        match p.buckets.last_mut() {
            Some((bi, m)) if *bi == b => *m = (*m).min(o),
            _ => {
                p.buckets.push((b, o));
                if p.buckets.len() > BUCKETS {
                    p.buckets.remove(0);
                }
            }
        }
        p.bucket = b;
        p.win = win;
        p.n += 1;
        p.sum += o as i128;
        p.last_j_us = jitter_us;
        if p.samples.len() < WIN_MAX {
            p.samples.push(o);
        }
    }

    /// The finished window of one path as a line; resets the window.
    fn close(id: u32, path_id: u32, win_us: u64, p: &mut PathOwd) -> Option<String> {
        if p.samples.is_empty() {
            return None;
        }
        // F: the minimum of the buckets inside the last `BUCKETS` ending at the last sample's bucket.
        let lo = p.bucket.saturating_sub(BUCKETS as u64 - 1);
        let f = p.buckets.iter().filter(|(bi, _)| *bi >= lo).map(|(_, m)| *m).min()?;
        p.samples.sort_unstable();
        let m = p.samples.len();
        let o_min = p.samples[0];
        let o_p10 = p.samples[(m - 1) / 10];
        let o_mean = (p.sum / p.n as i128) as i64;
        let line = format!(
            "[OWD] rx={id} p={path_id} t={:.3}s n={} o_min={o_min} o_p10={o_p10} o_mean={o_mean} f={f} e_min={} e_p10={} e_mean={} j_us={:.0} b={} d0_n={} d0_abs={} d1_n={} d1_abs={} dsum={}",
            (p.win + 1) as f64 * win_us as f64 / 1e6,
            p.n,
            o_min - f,
            o_p10 - f,
            o_mean - f,
            p.last_j_us,
            p.bucket,
            p.d0.0,
            p.d0.1 / p.d0.0.max(1) as i64,
            p.d1.0,
            p.d1.1 / p.d1.0.max(1) as i64,
            p.dsum,
        );
        p.samples.clear();
        p.n = 0;
        p.sum = 0;
        p.d0 = (0, 0);
        p.d1 = (0, 0);
        p.dsum = 0;
        Some(line)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Window statistics are per window and reset; the floor slides over 5 buckets of 2 s.
    #[test]
    fn the_window_resets_and_the_floor_slides() {
        let mut g = OwdGauge::new(true);
        let mut p = PathOwd::default();
        let w = 50_000u64;
        // Feed by hand through the same state `observe` keeps, without printing.
        let mut feed = |p: &mut PathOwd, t: u64, o: i64| {
            let b = t / BUCKET_US;
            match p.buckets.last_mut() {
                Some((bi, m)) if *bi == b => *m = (*m).min(o),
                _ => {
                    p.buckets.push((b, o));
                    if p.buckets.len() > BUCKETS {
                        p.buckets.remove(0);
                    }
                }
            }
            p.bucket = b;
            p.win = t / w;
            p.n += 1;
            p.sum += o as i128;
            p.samples.push(o);
        };
        for (i, o) in [20_000, 21_000, 30_000, 22_000, 25_000, 26_000, 27_000, 28_000, 29_000, 31_000].into_iter().enumerate() {
            feed(&mut p, 1_000_000 + i as u64 * 100, o);
        }
        let l = OwdGauge::close(0, 0, w, &mut p).unwrap();
        assert!(l.contains(" n=10 o_min=20000 o_p10=20000 o_mean=25900 f=20000 e_min=0 e_p10=0 e_mean=5900 "), "{l}");
        assert!(p.samples.is_empty() && p.n == 0);
        // The next window holds only its own samples; the floor still sees the old bucket (same 2 s bucket).
        feed(&mut p, 1_100_000, 40_000);
        let l = OwdGauge::close(0, 0, w, &mut p).unwrap();
        assert!(l.contains(" n=1 o_min=40000 ") && l.contains(" f=20000 e_min=20000 "), "{l}");
        // 10 s later every old bucket has left the horizon.
        feed(&mut p, 11_500_000, 40_000);
        let l = OwdGauge::close(0, 0, w, &mut p).unwrap();
        assert!(l.contains(" f=40000 e_min=0 "), "{l}");
        // The D witness: back-to-back sends that arrive 1 ms apart read |D| = 1 ms; a spaced pair arriving on time reads 0.
        let mut g2 = OwdGauge::new(true);
        g2.observe(0, 10_000, 30_000, 0.0);
        g2.observe(0, 10_000, 31_000, 0.0);
        g2.observe(0, 12_000, 32_000, 0.0);
        let q = g2.paths.get_mut(&0).unwrap();
        assert_eq!((q.d0, q.d1, q.dsum), ((1, 1_000), (1, 1_000), 0));
        let l = OwdGauge::close(0, 0, w, q).unwrap();
        assert!(l.ends_with(" d0_n=1 d0_abs=1000 d1_n=1 d1_abs=1000 dsum=0"), "{l}");
        // Gate off: nothing is kept.
        g.on = false;
        g.observe(0, 0, 1_000, 0.0);
        assert!(g.paths.is_empty());
    }
}
