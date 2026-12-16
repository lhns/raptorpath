//! The over-read shadow sampler (docs/derivations/bbrrs-overread-cause.md), test-only.
//!
//! It sits in `RsBandwidthEstimation`'s test slot (beside `rev.sampler`'s `QuinnBw`) and
//! re-runs the per-flight sampler on the same inputs: the send instant and the app-limited
//! mark at `on_sent`, and a_e, the send instant, bytes, round, quinn's app-limited bit and
//! m̂ at the ack. Variant 0 only watches (b̂ is the main sampler's; the shadow's filter must
//! equal it, counted at every read); variants 1 (k2) and 2 (k2min) replace b̂ with the
//! shadow's filter. Kept out of the controller's file so the release binary does not change.

use std::collections::BTreeMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use super::{BbrRsConfig, MinMax, QuinnBw, RsBandwidthEstimation, SendRecord, SendRing, RS_MIN_INTERVAL};

/// One admitted sample near the filter's maximum: the span's ends on both clocks, the bytes,
/// the rate, and the app-limited bit.
#[derive(Clone, Copy, Debug)]
pub(crate) struct SampleLog {
    pub t0: Instant,
    pub t1: Instant,
    pub s0: Instant,
    pub s1: Instant,
    pub bytes: u64,
    pub rate: u64,
    pub al: bool,
}

/// What the shadow reports back to the harness.
#[derive(Debug, Default)]
pub(crate) struct Out {
    /// Admitted samples within 2 % of the filter (filled only when `log` is set).
    pub log: Mutex<Vec<SampleLog>>,
    pub log_on: bool,
    /// Bytes handed to `on_sent` (the controller's unit, against the link's bytes).
    pub sent_bytes: AtomicU64,
    /// b̂ reads checked against the main filter (variant 0), and how many differed.
    pub checks: AtomicU64,
    pub mismatches: AtomicU64,
}

/// `BbrRsConfig::overread`: the variant (0 = watch, 1 = k2, 2 = k2min) and the output.
#[derive(Clone, Debug)]
pub(crate) struct OverreadCfg {
    pub var: u8,
    pub out: Arc<Out>,
}

/// Variant code from its name (`default`, `k2`, `k2min`).
pub(crate) fn var_code(name: &str) -> u8 {
    match name {
        "default" | "" => 0,
        "k2" => 1,
        "k2min" => 2,
        n => panic!("unknown over-read variant {n}"),
    }
}

#[derive(Clone, Debug)]
pub(crate) enum Hook {
    Quinn(QuinnBw),
    Shadow(Box<Shadow>),
}

impl Hook {
    /// `rev.sampler` wins; else the shadow when the config asks for it or `OR_FORCE_VAR`
    /// names a variant (runs the default suites under it).
    pub(crate) fn new(c: &BbrRsConfig) -> Option<Hook> {
        if c.rev.sampler {
            return Some(Hook::Quinn(QuinnBw::default()));
        }
        let force = std::env::var("OR_FORCE_VAR").ok().filter(|v| !v.is_empty());
        let (var, out) = match (&c.overread, force) {
            (Some(o), _) => (o.var, Some(o.out.clone())),
            (None, Some(v)) => (var_code(&v), None),
            (None, None) => return None,
        };
        Some(Hook::Shadow(Box::new(Shadow { var, out, rev_al: c.rev.al, ..Shadow::default() })))
    }

    pub(crate) fn on_sent(&mut self, now: Instant, bytes: u64, marked: bool, restart: bool) {
        match self {
            Hook::Quinn(q) => q.on_sent(now, bytes),
            Hook::Shadow(s) => s.on_sent(now, bytes, marked, restart),
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub(crate) fn on_ack(
        &mut self,
        now: Instant,
        a_e: Instant,
        sent: Instant,
        bytes: u64,
        round: u64,
        app_limited: bool,
        min_rtt: Duration,
    ) {
        match self {
            Hook::Quinn(q) => q.on_ack(now, bytes, round, app_limited),
            Hook::Shadow(s) => s.on_ack(a_e, sent, bytes, round, app_limited, min_rtt),
        }
    }

    /// b̂ when the slot replaces it; `main` is the main sampler's filter.
    pub(crate) fn estimate(&self, main: u64) -> Option<u64> {
        match self {
            Hook::Quinn(q) => Some(q.max_filter.get()),
            Hook::Shadow(s) => s.estimate(main),
        }
    }
}

/// The per-flight sampler of `RsBandwidthEstimation::on_ack`, re-run, plus the two-flight chain
/// (keyed by send instant).
#[derive(Clone, Debug, Default)]
pub(crate) struct Shadow {
    var: u8,
    rev_al: bool,
    out: Option<Arc<Out>>,
    delivered: u64,
    delivered_time: Option<Instant>,
    first_sent_time: Option<Instant>,
    sent: SendRing,
    /// The start (delivered, delivered_time, first_sent_time) of the latest acked packet's own
    /// sample when each record was sent: the previous flight, chained.
    prev_at: BTreeMap<Instant, Option<(u64, Instant, Instant)>>,
    prev_start: Option<(u64, Instant, Instant)>,
    max_filter: MinMax,
}

impl Shadow {
    fn on_sent(&mut self, now: Instant, bytes: u64, marked: bool, restart: bool) {
        if let Some(o) = &self.out {
            o.sent_bytes.fetch_add(bytes, Ordering::Relaxed);
        }
        if self.sent.is_empty() || restart {
            self.first_sent_time = Some(now);
            self.delivered_time = Some(now);
        }
        let rec = SendRecord {
            delivered: self.delivered,
            delivered_time: self.delivered_time.unwrap_or(now),
            first_sent_time: self.first_sent_time.unwrap_or(now),
            app_limited: marked,
            prev: None,
        };
        if self.sent.insert_if_absent(now, rec) {
            self.prev_at.insert(now, self.prev_start);
        }
    }

    fn on_ack(&mut self, now: Instant, sent: Instant, bytes: u64, round: u64, app_limited: bool, min_rtt: Duration) {
        self.delivered += bytes;
        self.delivered_time = Some(now);
        let Some((key, rec)) = self.sent.floor(sent) else {
            return;
        };
        let prev = self.prev_at.get(&key).copied().flatten();
        self.first_sent_time = Some(sent);
        self.sent.drop_older_than(key);
        self.prev_at = self.prev_at.split_off(&key);
        self.prev_start = Some((rec.delivered, rec.delivered_time, rec.first_sent_time));
        let app_limited = app_limited || (rec.app_limited && !self.rev_al);
        let send_elapsed = sent.saturating_duration_since(rec.first_sent_time);
        let ack_elapsed = now.saturating_duration_since(rec.delivered_time);
        let interval = send_elapsed.max(ack_elapsed);
        if interval < min_rtt.max(RS_MIN_INTERVAL) {
            return;
        }
        let delivered_delta = self.delivered.saturating_sub(rec.delivered);
        if delivered_delta == 0 {
            return;
        }
        let Some(rate) = RsBandwidthEstimation::bw_from_delta(delivered_delta, interval) else {
            return;
        };
        // k2 / k2min (bbrrs-overread-cause.md §5): the sample over two chained flights.
        let rate = match (self.var, prev) {
            (1 | 2, Some((d0, t0, s0))) => {
                let span2 = sent.saturating_duration_since(s0).max(now.saturating_duration_since(t0));
                match RsBandwidthEstimation::bw_from_delta(self.delivered.saturating_sub(d0), span2) {
                    Some(r2) if self.var == 1 => r2,
                    Some(r2) => rate.min(r2),
                    None => rate,
                }
            }
            _ => rate,
        };
        if app_limited && rate <= self.max_filter.get() {
            return;
        }
        if let Some(o) = self.out.as_ref().filter(|o| o.log_on) {
            if rate as u128 * 100 >= self.max_filter.get() as u128 * 98 {
                o.log.lock().unwrap().push(SampleLog {
                    t0: rec.delivered_time,
                    t1: now,
                    s0: rec.first_sent_time,
                    s1: sent,
                    bytes: delivered_delta,
                    rate,
                    al: app_limited,
                });
            }
        }
        self.max_filter.update_max(round, rate);
    }

    fn estimate(&self, main: u64) -> Option<u64> {
        if self.var != 0 {
            return Some(self.max_filter.get());
        }
        if let Some(o) = &self.out {
            o.checks.fetch_add(1, Ordering::Relaxed);
            if self.max_filter.get() != main {
                o.mismatches.fetch_add(1, Ordering::Relaxed);
            }
        }
        None
    }
}
