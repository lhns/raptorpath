//! Per-seq fault injection and event trace for the S06 reactive-recovery
//! tests (`tests/s06_reactive.rs`). Compiled only with `--features test-seams`
//! (never in the release binary); inert unless `RWM_TEST_TS_SEQ` is set.
//!
//! Env (read once per process):
//! * `RWM_TEST_TS_SEQ=<k>`: the seq under test (a source symbol's `block_id`).
//! * `RWM_TEST_TS_DROP=first:<n>` swallow the first n wire sends of source seq k;
//!   `all` swallow every wire send of source seq k; `dead` swallow every data
//!   send (source and repair) from the first send of k on.
//! * `RWM_TEST_TS_DEAD_MS=<ms>`: `dead` ends that long after k's first send
//!   (default: never).
//! * `RWM_TEST_TS_BUDGET_CLOSED=1`: the sender's shed budget fraction is forced to 0.
//! * `RWM_TEST_TS_BUDGET_FRAC=<f>`: the sender's shed budget fraction is forced to f
//!   (the sim's loss estimator is cold, so the derived fraction reads 0).
//! * `RWM_TEST_TS_SHED_ALL=1`: the shed events (`shed`, `shed_slot`, `denied`,
//!   `denied_slot`) print for every seq, and `frontier` prints without a seq k.
//!
//! Every event is printed on stderr as `[TSEAM] ev=<name> seq=<k> t_us=<µs>
//! …` so a test reads it from the process log. Times are one process's own
//! clock: a test only subtracts times from the same process.

use crate::fec::WireSymbol;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::OnceLock;

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Off,
    First(u64),
    All,
    Dead,
}

struct Cfg {
    k: u64,
    drop: Mode,
    budget_closed: bool,
    shed_all: bool,
    budget_frac: Option<f64>,
    dead_us: u64,
}

fn cfg() -> &'static Cfg {
    static C: OnceLock<Cfg> = OnceLock::new();
    C.get_or_init(|| {
        let k = std::env::var("RWM_TEST_TS_SEQ").ok().and_then(|v| v.parse().ok()).unwrap_or(u64::MAX);
        let drop = match std::env::var("RWM_TEST_TS_DROP").ok().as_deref() {
            Some("all") => Mode::All,
            Some("dead") => Mode::Dead,
            Some(s) => s
                .strip_prefix("first:")
                .and_then(|n| n.parse().ok())
                .map_or(Mode::Off, Mode::First),
            None => Mode::Off,
        };
        let budget_closed = std::env::var("RWM_TEST_TS_BUDGET_CLOSED").is_ok_and(|v| v == "1");
        let budget_frac = std::env::var("RWM_TEST_TS_BUDGET_FRAC").ok().and_then(|v| v.parse().ok());
        let shed_all = std::env::var("RWM_TEST_TS_SHED_ALL").is_ok_and(|v| v == "1");
        let dead_us = std::env::var("RWM_TEST_TS_DEAD_MS")
            .ok()
            .and_then(|v| v.parse::<u64>().ok())
            .map_or(u64::MAX, |ms| ms * 1000);
        Cfg { k, drop, budget_closed, shed_all, budget_frac, dead_us }
    })
}

fn t_us() -> u64 {
    crate::net::now_us()
}

/// Sends of source seq k seen so far (including swallowed ones).
static K_SENDS: AtomicU64 = AtomicU64::new(0);
/// Set once k's first send happened (arms `Dead`).
static K_SENT: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// `t_us` of k's first send.
static K_T0: AtomicU64 = AtomicU64::new(0);

fn dead_now(c: &Cfg) -> bool {
    c.dead_us == u64::MAX || t_us().saturating_sub(K_T0.load(Relaxed)) < c.dead_us
}

/// A wire send of `syms` through `site` (`single` = `send_symbol`, `batch` =
/// `send_symbols`). Returns true when the send must be swallowed.
pub fn on_send(syms: &[WireSymbol], site: &str) -> bool {
    let c = cfg();
    if c.k == u64::MAX {
        return false;
    }
    let is_k = syms.iter().any(|s| !s.is_repair && s.block_id == c.k);
    let mut swallow = false;
    if is_k {
        let n = K_SENDS.fetch_add(1, Relaxed) + 1;
        if n == 1 {
            K_T0.store(t_us(), Relaxed);
            K_SENT.store(true, Relaxed);
        }
        swallow = match c.drop {
            Mode::Off => false,
            Mode::First(m) => n <= m,
            Mode::All => true,
            Mode::Dead => dead_now(c),
        };
        crate::readout!("[TSEAM] ev=send seq={} n={n} site={site} dropped={} t_us={}", c.k, swallow as u8, t_us());
    } else if c.drop == Mode::Dead && K_SENT.load(Relaxed) && dead_now(c) {
        swallow = true;
    }
    if K_SENT.load(Relaxed) {
        tick_send(syms, swallow);
    }
    swallow
}

/// Liveness witness (sender): after k's first send, every 100 ms, the wire
/// sends that passed / were swallowed and the highest source seq sent.
fn tick_send(syms: &[WireSymbol], swallowed: bool) {
    static PASS: AtomicU64 = AtomicU64::new(0);
    static SWAL: AtomicU64 = AtomicU64::new(0);
    static MAXSRC: AtomicU64 = AtomicU64::new(0);
    static REP: AtomicU64 = AtomicU64::new(0);
    static LAST: AtomicU64 = AtomicU64::new(0);
    let n = syms.len() as u64;
    if swallowed { SWAL.fetch_add(n, Relaxed); } else { PASS.fetch_add(n, Relaxed); }
    for s in syms {
        if s.is_repair { REP.fetch_add(1, Relaxed); } else { MAXSRC.fetch_max(s.block_id, Relaxed); }
    }
    let now = t_us();
    let last = LAST.load(Relaxed);
    if now.saturating_sub(last) >= 100_000 && LAST.compare_exchange(last, now, Relaxed, Relaxed).is_ok() {
        crate::readout!(
            "[TSEAM] ev=txtick rel_us={} pass={} swallowed={} repair={} maxsrc={} t_us={now}",
            now.saturating_sub(K_T0.load(Relaxed)),
            PASS.load(Relaxed), SWAL.load(Relaxed), REP.load(Relaxed), MAXSRC.load(Relaxed)
        );
    }
}

/// Liveness witness (receiver): a data symbol reached the window decoder.
/// Every 100 ms after the first arrival above k: arrivals, highest source
/// seq, and whether k itself arrived as a source symbol.
pub fn on_recv(block_id: u64, is_repair: bool) {
    static N: AtomicU64 = AtomicU64::new(0);
    static REP: AtomicU64 = AtomicU64::new(0);
    static MAXSRC: AtomicU64 = AtomicU64::new(0);
    static KSRC: AtomicU64 = AtomicU64::new(0);
    static LAST: AtomicU64 = AtomicU64::new(0);
    let c = cfg();
    if c.k == u64::MAX {
        return;
    }
    N.fetch_add(1, Relaxed);
    if is_repair { REP.fetch_add(1, Relaxed); } else {
        MAXSRC.fetch_max(block_id, Relaxed);
        if block_id == c.k { KSRC.fetch_add(1, Relaxed); }
    }
    let now = t_us();
    let last = LAST.load(Relaxed);
    if now.saturating_sub(last) >= 100_000 && LAST.compare_exchange(last, now, Relaxed, Relaxed).is_ok() {
        crate::readout!(
            "[TSEAM] ev=rxtick n={} repair={} maxsrc={} k_src={} t_us={now}",
            N.load(Relaxed), REP.load(Relaxed), MAXSRC.load(Relaxed), KSRC.load(Relaxed)
        );
    }
}

/// The receiver's in-order frontier, printed when it changes by a force
/// drain (capacity) past k: the one give-up `on_give_up` does not see.
pub fn on_force_drain(before: u64, after: u64, drained: &[u64]) {
    let c = cfg();
    if c.k != u64::MAX && c.k >= before && c.k < after && !drained.contains(&c.k) {
        crate::readout!("[TSEAM] ev=pass_force seq={} t_us={}", c.k, t_us());
    }
}

/// The NACK-site shed of seq (`age_us` against deadline `d_us`).
pub fn on_shed(seq: u64, age_us: u64, d_us: u64) {
    let c = cfg();
    if seq == c.k || c.shed_all {
        crate::readout!("[TSEAM] ev=shed seq={seq} age_us={age_us} d_us={d_us} t_us={}", t_us());
    }
}

/// `shed_budget_frac` override (`RWM_TEST_TS_BUDGET_CLOSED=1` ⇒ 0).
pub fn budget_frac(frac: f64) -> f64 {
    match (cfg().budget_closed, cfg().budget_frac) {
        (true, _) => 0.0,
        (false, Some(f)) => f,
        (false, None) => frac,
    }
}

/// A shed-denied seq (`shed_denied += 1`) at the NACK site.
pub fn on_denied(seq: u64) {
    let c = cfg();
    if seq == c.k || c.shed_all {
        crate::readout!("[TSEAM] ev=denied seq={seq} t_us={}", t_us());
    }
}

/// Receiver in-order frontier witness, every 100 ms while it is fed:
/// `next_deliver_seq`, pending entries, and the hold timeout in force.
pub fn on_frontier(next_deliver: u64, pending: usize, hold_us: u64) {
    static LAST: AtomicU64 = AtomicU64::new(0);
    if cfg().k == u64::MAX && !cfg().shed_all {
        return;
    }
    let now = t_us();
    let last = LAST.load(Relaxed);
    if now.saturating_sub(last) >= 100_000 && LAST.compare_exchange(last, now, Relaxed, Relaxed).is_ok() {
        crate::readout!("[TSEAM] ev=frontier next={next_deliver} pending={pending} hold_us={hold_us} t_us={now}");
    }
}

/// The reorder buffer was offered `seq` (an arrival or a decode fill).
/// Printed for k itself and for the first seq above k.
pub fn on_arrive(seq: u64) {
    static ABOVE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    let c = cfg();
    if c.k == u64::MAX {
        return;
    }
    if seq == c.k {
        crate::readout!("[TSEAM] ev=fill seq={seq} t_us={}", t_us());
    } else if seq > c.k && !ABOVE.swap(true, Relaxed) {
        crate::readout!("[TSEAM] ev=above seq={} first={seq} t_us={}", c.k, t_us());
    }
}

/// The in-order frontier moved from `before` to `after` by a give-up; `held`
/// are the seqs it delivered. k passed when it lies in the jump undelivered.
pub fn on_give_up(before: u64, after: u64, held: &[u64]) {
    let c = cfg();
    if c.k != u64::MAX && c.k >= before && c.k < after && !held.contains(&c.k) {
        crate::readout!("[TSEAM] ev=pass seq={} t_us={}", c.k, t_us());
    }
}

/// A slot-site shed (the deleted `P_lost` branch's shed; only the pre-ADR-0079
/// tree calls it). Kept so one test file reads both trees.
pub fn on_shed_slot(seq: u64, age_us: u64, d_us: u64) {
    let c = cfg();
    if seq == c.k || c.shed_all {
        crate::readout!("[TSEAM] ev=shed_slot seq={seq} age_us={age_us} d_us={d_us} t_us={}", t_us());
    }
}

/// A slot-site shed refusal (past D, budget closed) of k.
pub fn on_denied_slot(seq: u64) {
    let c = cfg();
    if seq == c.k || c.shed_all {
        crate::readout!("[TSEAM] ev=denied_slot seq={seq} t_us={}", t_us());
    }
}

/// Evicting NACK site: a gap wholly outside the coding window was dropped
/// before any per-seq judgement (resend or shed). Every 100 ms.
pub fn on_gap_clamped(gap_start: u64, gap_end: u64, win_start: u64, win_end: u64) {
    static N: AtomicU64 = AtomicU64::new(0);
    static LAST: AtomicU64 = AtomicU64::new(0);
    if cfg().k == u64::MAX {
        return;
    }
    let n = N.fetch_add(1, Relaxed) + 1;
    let now = t_us();
    let last = LAST.load(Relaxed);
    if now.saturating_sub(last) >= 100_000 && LAST.compare_exchange(last, now, Relaxed, Relaxed).is_ok() {
        crate::readout!(
            "[TSEAM] ev=gap_clamped n={n} gap=[{gap_start},{gap_end}] win=[{win_start},{win_end}] t_us={now}"
        );
    }
}

/// Coded (repair) symbols handed to the wire, per path (index = path id, the
/// last slot takes any higher id), and the decoder's coded-only below-floor
/// refusals. Read once at the end of a sim run (`bound_summary`).
const BOUND_PATHS: usize = 8;
static CODED_SENT: [AtomicU64; BOUND_PATHS] = [const { AtomicU64::new(0) }; BOUND_PATHS];
static CODED_BELOW_FLOOR: AtomicU64 = AtomicU64::new(0);

/// A wire send of `syms` on `path`: count the coded ones.
pub fn on_wire(path: crate::scheduler::PathId, syms: &[WireSymbol]) {
    let n = syms.iter().filter(|s| s.is_repair).count() as u64;
    CODED_SENT[(path as usize).min(BOUND_PATHS - 1)].fetch_add(n, Relaxed);
}

/// The decoder refused a repair whose span lies wholly at or below its floor.
pub fn on_coded_below_floor() {
    CODED_BELOW_FLOOR.fetch_add(1, Relaxed);
}

/// `[BOUND] below_floor_coded=<n> sent=<p0>,<p1>,...`: one line, both peers of
/// an in-process sim run share these statics.
pub fn bound_summary() -> String {
    let sent: Vec<String> = CODED_SENT.iter().map(|a| a.load(Relaxed).to_string()).collect();
    format!("[BOUND] below_floor_coded={} sent={}", CODED_BELOW_FLOOR.load(Relaxed), sent.join(","))
}

// ── SACK-report and gap-cap seams (docs/derivations/full-store-holes.md) ──
//
// Test builds only; the release binary keeps the constants. Read once per
// process, like the rest of this module.
//
// * `RWM_TEST_NACK_GAPS=<n>`: the gaps one SACK report yields to the sender's
//   repair loop (`sack_to_gaps`; shipped `MAX_NACK_GAPS` = 20).
// * `RWM_TEST_SACK_RANGES=<n>`: the ranges the receiver encodes
//   (`received_sack_ranges`; shipped `MAX_SACK_RANGES` = 64). Above 64 the
//   report no longer fits one control datagram, so the wire still carries the
//   64-range prefix and the rest rides an in-process side channel keyed by
//   the wire report's own content (`sack_ext_put` / `sack_ext_get`): it
//   arrives with that datagram, is lost with it, and costs no wire bytes.

fn env_cap(key: &str) -> Option<usize> {
    std::env::var(key).ok().and_then(|v| v.parse().ok())
}

pub fn nack_gap_cap(shipped: usize) -> usize {
    static C: OnceLock<Option<usize>> = OnceLock::new();
    C.get_or_init(|| env_cap("RWM_TEST_NACK_GAPS")).unwrap_or(shipped)
}

pub fn sack_range_cap(shipped: usize) -> usize {
    static C: OnceLock<Option<usize>> = OnceLock::new();
    C.get_or_init(|| env_cap("RWM_TEST_SACK_RANGES")).unwrap_or(shipped)
}

type ExtKey = (u64, u64, u64);
const SACK_EXT_KEEP: usize = 8192;
static SACK_EXT: std::sync::Mutex<std::collections::VecDeque<(ExtKey, Vec<(u64, u64)>)>> =
    std::sync::Mutex::new(std::collections::VecDeque::new());
static SACK_EXT_PUT: AtomicU64 = AtomicU64::new(0);
static SACK_EXT_HIT: AtomicU64 = AtomicU64::new(0);
static GAP_REPORTS: AtomicU64 = AtomicU64::new(0);
static GAP_CAPPED: AtomicU64 = AtomicU64::new(0);
static GAPS_OUT: AtomicU64 = AtomicU64::new(0);
static RANGES_IN: AtomicU64 = AtomicU64::new(0);

/// Receiver side: a report longer than the wire's cap keeps its wire prefix
/// and parks the rest under that prefix's key.
pub fn sack_ext_cut(next_expected: u64, ranges: &mut Vec<(u64, u64)>, wire_cap: usize) {
    if ranges.len() > wire_cap {
        let rest = ranges.split_off(wire_cap);
        sack_ext_put(next_expected, ranges[wire_cap - 1], rest);
    }
}

/// Sender side: a full wire prefix picks up the rest of its report.
pub fn sack_ext_extend(next_expected: u64, mut ranges: Vec<(u64, u64)>, wire_cap: usize) -> Vec<(u64, u64)> {
    if ranges.len() == wire_cap {
        if let Some(rest) = sack_ext_get(next_expected, ranges[wire_cap - 1]) {
            ranges.extend(rest);
        }
    }
    ranges
}

/// The receiver cut a report at the wire's 64: keep the rest under the wire
/// prefix's key (`next_expected`, its last range).
fn sack_ext_put(next_expected: u64, last: (u64, u64), rest: Vec<(u64, u64)>) {
    SACK_EXT_PUT.fetch_add(1, Relaxed);
    let mut q = SACK_EXT.lock().unwrap();
    if q.len() >= SACK_EXT_KEEP {
        q.pop_front();
    }
    q.push_back(((next_expected, last.0, last.1), rest));
}

/// The sender received a full 64-range prefix: the rest of that report, if
/// the receiver cut one with this key.
fn sack_ext_get(next_expected: u64, last: (u64, u64)) -> Option<Vec<(u64, u64)>> {
    let q = SACK_EXT.lock().unwrap();
    let k = (next_expected, last.0, last.1);
    let hit = q.iter().rev().find(|(kk, _)| *kk == k).map(|(_, v)| v.clone());
    if hit.is_some() {
        SACK_EXT_HIT.fetch_add(1, Relaxed);
    }
    hit
}

/// One `sack_to_gaps` call: ranges in, gaps out, cut at the gap cap.
pub fn on_sack_to_gaps(ranges: usize, gaps: usize, capped: bool) {
    GAP_REPORTS.fetch_add(1, Relaxed);
    RANGES_IN.fetch_add(ranges as u64, Relaxed);
    GAPS_OUT.fetch_add(gaps as u64, Relaxed);
    GAP_CAPPED.fetch_add(capped as u64, Relaxed);
}

/// `[FSEAM] ...`: the caps in force and their bind counts (both peers).
pub fn fullstore_summary() -> String {
    format!(
        "[FSEAM] sack_cap={} gap_cap={} reports={} ranges={} gaps={} gap_capped={} ext_put={} ext_hit={}",
        sack_range_cap(crate::net::MAX_SACK_RANGES),
        nack_gap_cap(crate::net::MAX_NACK_GAPS),
        GAP_REPORTS.load(Relaxed),
        RANGES_IN.load(Relaxed),
        GAPS_OUT.load(Relaxed),
        GAP_CAPPED.load(Relaxed),
        SACK_EXT_PUT.load(Relaxed),
        SACK_EXT_HIT.load(Relaxed)
    )
}

// ── Placement's window seam (docs/derivations/sim-c8-honest-inputs.md) ──
//
// * `RWM_TEST_PLACE_WIN=<w0>,<w1>,...`: the window W_i that placement's load
//   term (I_i/W_i)·s_i reads (`PathState::expected_delivery_load_at`), per
//   path id, in place of Copa's cwnd. Nothing else reads it: `available()`,
//   the repair clamp and Copa keep the real cwnd. Unset (or a path id past
//   the list): the real cwnd, unchanged.

static PW_CALLS: [AtomicU64; 4] = [AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0)];
static PW_SET: [AtomicU64; 4] = [AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0)];

fn place_win_cfg() -> &'static Vec<f64> {
    static C: OnceLock<Vec<f64>> = OnceLock::new();
    C.get_or_init(|| {
        std::env::var("RWM_TEST_PLACE_WIN")
            .map(|v| v.split(',').filter_map(|x| x.trim().parse::<f64>().ok()).filter(|x| *x > 0.0).collect())
            .unwrap_or_default()
    })
}

/// The window placement's load term divides by: the seam's value for this
/// path if set, else the real cwnd.
pub fn place_window(path: crate::scheduler::PathId, cwnd: f64) -> f64 {
    let i = path as usize;
    if i < PW_CALLS.len() {
        PW_CALLS[i].fetch_add(1, Relaxed);
    }
    match place_win_cfg().get(i) {
        Some(w) => {
            if i < PW_SET.len() {
                PW_SET[i].fetch_add(1, Relaxed);
            }
            *w
        }
        None => cwnd,
    }
}

/// `[PWSEAM] win=<list> p<i>=<overridden>/<calls> ...`: the seam's values and
/// how many load-term reads it served per path (both peers of the process).
pub fn place_window_summary() -> String {
    let w: Vec<String> = place_win_cfg().iter().map(|x| format!("{x}")).collect();
    let mut s = format!("[PWSEAM] win={}", if w.is_empty() { "-".to_string() } else { w.join(",") });
    for i in 0..PW_CALLS.len() {
        s.push_str(&format!(" p{i}={}/{}", PW_SET[i].load(Relaxed), PW_CALLS[i].load(Relaxed)));
    }
    s
}

// ── Placement's excess-load seam (sim-c8-honest-inputs.md, round 2) ──
//
// * `RWM_TEST_PLACE_EXCESS=1`: placement's load term charges only the
//   in-flight above the window, E_i = ((I_i − W_i)⁺/W_i)·s_i + (½ + ε_i)·ŵ_i,
//   in place of (I_i/W_i)·s_i + (½ + ε_i)·ŵ_i. W_i is what the term reads
//   (the window seam's value when that is set). A test of the law's form, not
//   a candidate fix. Unset: the shipped term, unchanged.

static PX_CALLS: [AtomicU64; 4] = [AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0)];
static PX_POS: [AtomicU64; 4] = [AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0)];

fn place_excess_on() -> bool {
    static C: OnceLock<bool> = OnceLock::new();
    *C.get_or_init(|| std::env::var("RWM_TEST_PLACE_EXCESS").is_ok_and(|v| v == "1"))
}

/// The excess-load price, or `None` (the shipped term runs) when the seam is off.
pub fn place_excess(path: crate::scheduler::PathId, in_flight: f64, window: f64, srtt: f64, eps: f64, wire: f64) -> Option<f64> {
    if !place_excess_on() {
        return None;
    }
    let i = path as usize;
    let excess = (in_flight - window).max(0.0);
    if i < PX_CALLS.len() {
        PX_CALLS[i].fetch_add(1, Relaxed);
        PX_POS[i].fetch_add((excess > 0.0) as u64, Relaxed);
    }
    Some((excess / window) * srtt + (0.5 + eps) * wire)
}

/// `[PXSEAM] on=<0|1> p<i>=<excess > 0>/<calls> ...`: the excess seam's
/// execution witness, and how often the excess term is non-zero per path.
pub fn place_excess_summary() -> String {
    let mut s = format!("[PXSEAM] on={}", place_excess_on() as u8);
    for i in 0..PX_CALLS.len() {
        s.push_str(&format!(" p{i}={}/{}", PX_POS[i].load(Relaxed), PX_CALLS[i].load(Relaxed)));
    }
    s
}

// ── Placement temperature echo (sim-c8-honest-inputs.md, round 2 redesign) ──
//
// `[PTSEAM] t=<T>`: the temperature placement read, from the resolved gate
// (`place_temperature()`), not a re-parse of `RWM_PLACE_T`: it shows the value
// behaviour used, including an override that arrived too late to be read.
pub fn place_t_summary() -> String {
    format!("[PTSEAM] t={}", crate::scheduler::place::place_temperature())
}

// ── `[LIVE]`: per-leg liveness readout (leg rejoin, docs/derivations/leg-rejoin-owner-loop.md §6, §7 commit 3) ──
//
// One line per leg every 250 ms of sender time (the `[DIAG]` tick), at both ends, printed from
// `net::diag::report` (so it needs `RWM_DIAG`):
//
// `[LIVE] side=<c|s> v_ms=<virtual ms since the sim network was installed> leg=<i> active=<0|1>
//  age_ms=<since the leg's last arrival> deaths=<n> revivals=<n> att=<started> abandoned=<n> completed=<n>
//  refused=<n> rj_tx=<B> rj_rx=<B> swap_live=<n> gen=<g> close=<last close of the current generation|none>
//  n_live=<live legs> nlive0=<ticks with n_live = 0> evicted_at_death=<n>`
//
// * `deaths` / `revivals` count the `active` transitions seen at this tick (so a revival is read up
//   to one tick late; both start at 0 and never reset).
// * `att`, `abandoned`, `completed`, `refused`, `rj_tx`, `rj_rx`, `swap_live` are the rejoin
//   counters (the owner's `OwnerCounters`): 0 until the rejoin commits increment them. `gen` is the leg's connection
//   generation (0 until a swap exists).
// * `nlive0` is the `max(n_live, 1)` bind gauge (paper §11.2, ledger R10): the number of ticks at
//   which the store cap's `max(|live|, 1)` bound, i.e. no leg was live.
// * `evicted_at_death` is the growth of the sender's account `E` (seqs that left the coding window
//   before their ack) over ticks at which some leg was dead: a death evicts nothing at ρ = 1.
//
// The readout only reads: no draw, no timer, no command, so a run prints the same `[DIAG]` with and
// without it.
use std::collections::BTreeMap;
use std::sync::Mutex;

/// A leg's rejoin counters (`[LIVE]`), read from the owner's [`OwnerCounters`] at each tick. The last reading
/// is kept, so a leg whose owner is gone (removed) keeps its frozen line.
#[derive(Default, Clone, Copy)]
struct RjSnap {
    started: u64,
    abandoned: u64,
    completed: u64,
    refused: u64,
    bytes_tx: u64,
    swap_live: u64,
    incomings: u64,
    ended: u64,
    drained: u64,
    unread_dropped: u64,
}

impl RjSnap {
    fn read(c: &crate::transport::io_owner::OwnerCounters) -> Self {
        use std::sync::atomic::Ordering::Relaxed;
        Self {
            started: c.rj_attempts.load(Relaxed),
            abandoned: c.rj_abandoned.load(Relaxed),
            completed: c.swaps.load(Relaxed),
            refused: c.rj_refused.load(Relaxed),
            bytes_tx: c.rj_bytes.load(Relaxed),
            swap_live: c.swap_live.load(Relaxed),
            incomings: c.incomings.load(Relaxed),
            ended: c.rj_ended.load(Relaxed),
            drained: c.gen_drained.load(Relaxed),
            unread_dropped: c.gen_unread_dropped.load(Relaxed),
        }
    }
}

#[derive(Default)]
struct LiveLeg {
    prev_active: Option<bool>,
    deaths: u64,
    revivals: u64,
    rj: RjSnap,
}

#[derive(Default)]
struct LiveEnd {
    side: &'static str,
    legs: BTreeMap<u32, LiveLeg>,
    nlive0: u64,
    evicted_prev: u64,
    evicted_at_death: u64,
}

/// Per engine instance (keyed by its `SharedStats` address): the side and the tick state.
static ENDS: Mutex<BTreeMap<usize, LiveEnd>> = Mutex::new(BTreeMap::new());

/// Tag one engine's stats with its side, at startup.
pub fn live_register(stats: &std::sync::Arc<crate::monitor::stats::SharedStats>, is_server: bool) {
    let e = LiveEnd { side: if is_server { "s" } else { "c" }, ..Default::default() };
    ENDS.lock().unwrap().insert(std::sync::Arc::as_ptr(stats) as usize, e);
}

/// One `[LIVE]` tick of one engine: a line per leg. `evicted_total` is the sender's account `E`.
pub(crate) fn live_tick(
    stats: &std::sync::Arc<crate::monitor::stats::SharedStats>,
    sched: &crate::scheduler::Scheduler,
    transport: &crate::transport::QuicTransport,
    evicted_total: u64,
) {
    let mut ends = ENDS.lock().unwrap();
    let Some(end) = ends.get_mut(&(std::sync::Arc::as_ptr(stats) as usize)) else { return };
    let side = end.side;
    #[cfg(feature = "sim")]
    let v_ms = crate::sim::virt_us().unwrap_or(0) / 1000;
    #[cfg(not(feature = "sim"))]
    let v_ms = t_us() / 1000;
    let now = crate::clock::now();
    let mut ids = sched.all_path_ids();
    ids.sort_unstable();
    let n_live = sched.live_paths().len();
    if n_live == 0 {
        end.nlive0 += 1;
    }
    let any_dead = ids.iter().any(|id| sched.path(*id).is_some_and(|p| !p.active));
    if any_dead {
        end.evicted_at_death += evicted_total.saturating_sub(end.evicted_prev);
    }
    end.evicted_prev = evicted_total;
    // A leg that ended (PATH_REMOVED / SESSION_END) left the scheduler; it keeps its line, frozen, so a
    // readout can show the process outlived it.
    for (id, leg) in end.legs.iter_mut() {
        if let Some(v) = transport.view(*id) {
            leg.rj = RjSnap::read(&v.ctr);
        }
    }
    let ended: Vec<u32> = end.legs.iter().filter(|(id, l)| !ids.contains(id) && l.rj.ended > 0).map(|(id, _)| *id).collect();
    for id in ids.iter().copied().chain(ended) {
        let p = sched.path(id);
        let (active, age_ms) = p.map_or((false, 0), |p| (p.active, now.saturating_duration_since(p.last_report).as_millis()));
        let leg = end.legs.entry(id).or_default();
        if let Some(v) = transport.view(id) {
            leg.rj = RjSnap::read(&v.ctr);
        }
        let rj = leg.rj;
        if p.is_some() {
            match leg.prev_active {
                Some(true) if !active => leg.deaths += 1,
                Some(false) if active => leg.revivals += 1,
                _ => {}
            }
            leg.prev_active = Some(active);
        }
        let close = transport
            .view(id)
            .and_then(|v| v.conn_lost().map(|r| r.kind.name()))
            .unwrap_or_else(|| "none".into());
        let gate = transport.view(id).map_or((false, 0, 0, 0), |v| v.gate_counts());
        crate::readout!(
            "[LIVE] side={side} v_ms={v_ms} leg={id} active={} age_ms={} deaths={} revivals={} att={} abandoned={} completed={} refused={} rj_tx={} rj_rx={} swap_live={} gen={} close={close} n_live={n_live} nlive0={} evicted_at_death={} incomings={} ended={} infl={} drained={} unread_dropped={} g_on={} g_handed={} g_tx={} g_disc={} g_wakes={}",
            active as u8,
            age_ms,
            leg.deaths,
            leg.revivals,
            rj.started,
            rj.abandoned,
            rj.completed,
            rj.refused,
            rj.bytes_tx,
            0,
            rj.swap_live,
            transport.view(id).map_or(0, |v| v.generation()),
            end.nlive0,
            end.evicted_at_death,
            rj.incomings,
            rj.ended,
            p.map_or(0, |p| p.in_flight),
            rj.drained,
            rj.unread_dropped,
            gate.0 as u8,
            gate.1,
            gate.2,
            gate.3,
            transport.view(id).map_or(0, |v| v.gate_wakes()),
        );
    }
}

/// `RWM_TEST_HOFF_L_MS=<ms>` (≥ 2): the hand-off gate's reserve L pinned at
/// this value, split evenly over the two timer terms (ℓ = 0). The simulator's
/// timers fire on time, so its measured L is the 2 ms floor sum against the
/// VM's ≈ 7 ms (reg-gate-static-screen §2.3); this lets a sim arm run the gate
/// at the VM's reserve. Inert unless set; `[HOFF]` prints the pinned terms.
pub fn hoff_l_s() -> Option<f64> {
    static L: OnceLock<Option<f64>> = OnceLock::new();
    *L.get_or_init(|| {
        std::env::var("RWM_TEST_HOFF_L_MS").ok().and_then(|v| v.parse::<f64>().ok()).filter(|ms| ms.is_finite() && *ms >= 2.0).map(|ms| ms / 1e3)
    })
}

/// `RWM_TEST_R_CAP=<c>` (ported from `fixa-delay-check`): cap the per-symbol repair rate at c.
pub fn r_cap(r: f64) -> f64 {
    r_cap_value().map_or(r, |c| r.min(c))
}
/// The cap, if set (the `[PRICE]` gauge prints it).
pub fn r_cap_value() -> Option<f64> {
    static C: OnceLock<Option<f64>> = OnceLock::new();
    *C.get_or_init(|| std::env::var("RWM_TEST_R_CAP").ok().and_then(|v| v.parse().ok()))
}

/// `RWM_TEST_PRICE_GAUGE=1`: compute the priced rate and print `[PRICE]` without acting (the repair
/// path stays as with no seam). `RWM_TEST_PRICED=1` acts and wins when both are set.
pub fn price_gauge() -> bool {
    static B: OnceLock<bool> = OnceLock::new();
    *B.get_or_init(|| std::env::var("RWM_TEST_PRICE_GAUGE").is_ok_and(|v| v == "1"))
}

/// `RWM_TEST_PRICED=1`: the priced repair rate (paper §4.4 research block,
/// full-term-research.md §19–20) replaces the brake's `spare` at every repair
/// seam: `r_eff = min(r_law, r_U)`. Research only; off, the seams are today's.
pub fn priced() -> bool {
    static B: OnceLock<bool> = OnceLock::new();
    *B.get_or_init(|| std::env::var("RWM_TEST_PRICED").is_ok_and(|v| v == "1")) || r_fix().is_some()
}

/// `RWM_TEST_R_FIX=<c>`: the priced path acts as `RWM_TEST_PRICED=1` with r_U replaced by the fixed c
/// (so `r_eff = min(r_law, c)`). Wins over `RWM_TEST_PRICED`.
pub fn r_fix() -> Option<f64> {
    static C: OnceLock<Option<f64>> = OnceLock::new();
    *C.get_or_init(|| std::env::var("RWM_TEST_R_FIX").ok().and_then(|v| v.parse().ok()))
}

/// `RWM_TEST_NO_ACK_DEBT=1`: the ACK and NACK reductions of `repair_debt` are skipped.
pub fn no_ack_debt() -> bool {
    static B: OnceLock<bool> = OnceLock::new();
    *B.get_or_init(|| std::env::var("RWM_TEST_NO_ACK_DEBT").is_ok_and(|v| v == "1"))
}

/// The `[DEBT]` gauge: cumulative, from the start of the connection (research §25).
/// Identity: fired = added - ack_red - nack_red - end (`end` read before an emission adds).
#[derive(Default, Clone, Copy, Debug)]
pub struct DebtC {
    pub added: f64,
    pub emissions: u64,
    pub fired: u64,
    pub ack_red: f64,
    pub nack_red: f64,
    pub clamp: f64,
    pub blocked: u64,
    last_us: u64,
}

impl DebtC {
    /// Apply a reduction (floored at 0), counting what was applied and what the floor absorbed.
    pub fn reduce(&mut self, debt: f64, reduction: f64, ack: bool) -> f64 {
        let applied = reduction.min(debt).max(0.0);
        if ack { self.ack_red += applied } else { self.nack_red += applied }
        self.clamp += reduction - applied;
        (debt - reduction).max(0.0)
    }

    pub fn line(&self, t_s: f64, end: f64) -> String {
        format!(
            "[DEBT] t={t_s:.1}s added={:.3} emissions={} given={:.4} fired={} ack_red={:.3} nack_red={:.3} clamp={:.3} blocked={} end={end:.4} resid={:.3}",
            self.added,
            self.emissions,
            self.added / self.emissions.max(1) as f64,
            self.fired,
            self.ack_red,
            self.nack_red,
            self.clamp,
            self.blocked,
            self.fired as f64 - (self.added - self.ack_red - self.nack_red - end),
        )
    }
}

fn debt_c() -> &'static std::sync::Mutex<DebtC> {
    static D: OnceLock<std::sync::Mutex<DebtC>> = OnceLock::new();
    D.get_or_init(Default::default)
}

/// Before an emission adds: print the gauge on the RWM_DIAG cadence (`end` is the debt now).
pub fn debt_pre(end: f64, diag: bool, t0_us: u64) {
    if !diag {
        return;
    }
    let now = t_us();
    let mut d = debt_c().lock().unwrap();
    if now.saturating_sub(d.last_us) > 500_000 {
        d.last_us = now;
        let l = d.line(now.saturating_sub(t0_us) as f64 / 1e6, end);
        drop(d);
        crate::readout!("{l}");
    }
}
pub fn debt_add(r: f64) {
    let mut d = debt_c().lock().unwrap();
    d.added += r;
    d.emissions += 1;
}
pub fn debt_fired() {
    debt_c().lock().unwrap().fired += 1;
}
/// A stop condition of the slot loop (reached only with debt >= 1): count it when it stops the loop.
pub fn debt_stop(stop: bool) -> bool {
    if stop {
        debt_c().lock().unwrap().blocked += 1;
    }
    stop
}
pub fn debt_reduce(debt: f64, reduction: f64, ack: bool) -> f64 {
    if no_ack_debt() {
        return debt;
    }
    debt_c().lock().unwrap().reduce(debt, reduction, ack)
}

#[cfg(test)]
mod debt_tests {
    use super::DebtC;

    /// Replay emissions, ACK/NACK reductions and the slot loop on a local gauge: the identity holds
    /// to rounding at every step, and `clamp` is what the floor absorbed.
    #[test]
    fn debt_identity_holds() {
        let mut d = DebtC::default();
        let mut debt = 0.0f64;
        let mut x = 12345u64;
        for i in 0..5000 {
            x = x.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            let r = 0.05 + (x >> 40) as f64 / (1u64 << 24) as f64 * 0.2;
            debt += r;
            d.added += r;
            d.emissions += 1;
            while debt >= 1.0 {
                debt -= 1.0;
                d.fired += 1;
            }
            if i % 3 == 0 {
                let red = ((x >> 20) % 5) as f64 * r;
                debt = d.reduce(debt, red, i % 2 == 0);
            }
            let resid = d.fired as f64 - (d.added - d.ack_red - d.nack_red - debt);
            assert!(resid.abs() < 1e-6, "step {i}: resid {resid}");
        }
        assert!(d.clamp > 0.0, "the floor absorbed something");
    }
}
