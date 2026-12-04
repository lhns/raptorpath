//! Gate 6a (`docs/derivations/validation-gaps-plan.md`, node
//! `infra-gate-sim-truth-slice`): the engine's in-flight count against the
//! simulated link's own truth. Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_truth -- --nocapture`.
//!
//! Cell pair: one path, the harness default link (40 Mbit/s, 10 ms each way,
//! 4 ms jitter), Bulk, reliable, source paced at 20 Mbit/s, seed 42, 50 MB
//! (20 s of virtual time). Lossy arm: link loss 1.3 %. Green arm: loss 0, with
//! the witness `retx = 0` (an unpaced "loss-free" run retransmits, so loss 0
//! alone is not a control).
//!
//! Asserted on post-boot (t >= 5 s) `[DIAG]` ticks of the client's data
//! sender: the in-flight count `infl=` is at least the datagrams on the link
//! at that instant, read from the sim's socket trace (client-to-server
//! datagrams of 1000 bytes or more that were queued, minus those received).
//! That is a lower bound on "sent and not yet acked or declared lost", so it
//! needs no band. `sout=` is not used.
//!
//! The sim runs both endpoints in one process, so the log also holds the
//! perf server's reply sender (`cum=1/0/1`, `cwnd=10`, `infl=0`, every 2 s).
//! The parser keeps lines with `cum=` source count above 1 only.
//!
//! Tick alignment: `[DIAG] t=` is seconds since the client engine's start
//! (about 20 ms after the sim's t0: the harness sleeps 20 ms before starting
//! the client) and is printed to 0.1 s. The link count is therefore taken as
//! the MINIMUM over the tick time +- 60 ms, which can only loosen the bound.
//!
//! What this cell cannot show: the link is a FIFO (no reordering), the clock
//! steps in 1 ms, the child has a 60 s wall limit, one seed and one path, and
//! the count is bounded below only (an over-count passes). The unpaced cell is
//! not used: it drops about 14 % of its sends at the link queue.
//!
//! Lossy arm: `model-fix-inflight-count` (`docs/derivations/inflight-count.md`):
//! two recovery senders did not charge `in_flight`, so with loss the count
//! read about 0.2 of the link. Green since every sequence is charged.

mod sim_support;
use sim_support::{run, ChildRun, Scenario};

const BOOT_S: f64 = 5.0;
const ENGINE_START_S: f64 = 0.020;
const WINDOW_S: f64 = 0.060;
const SEED: u64 = 42;

static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[test]
fn child() {
    sim_support::child();
}

struct Tick {
    t: f64,
    infl: u64,
    retx: u64,
    /// Fewest datagrams on the link within the tick's window.
    wire: u64,
    /// The closed form's count `n_i − E_i` (`ifd=`, summed over the sender's
    /// paths), to read against `infl`.
    nme: i64,
    /// The in-flight ledger gauges of path 0 (`ifd=`, `rwz=`, `swp=`), as
    /// printed; a readout, not asserted.
    ledger: String,
}

fn cell(loss: f64, port: u16) -> (Vec<Tick>, usize) {
    cell_at(loss, port, "bulk", 1)
}

/// The paced cell at a hint and a path count. At N = 2 the sim trace does not
/// tell the paths apart, so `wire` is the datagrams on both links and `infl`
/// and `nme` sum over the paths.
fn cell_at(loss: f64, port: u16, hint: &'static str, paths: u16) -> (Vec<Tick>, usize) {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let r = run(&Scenario {
        seed: SEED,
        paths,
        bytes: 50_000_000,
        hint,
        reliable: Some(true),
        loss,
        jitter_ms: 4,
        limit_s: 40,
        port,
        env: vec![("SIM_PACE_MBIT", "20".into())],
    });
    let lost = r.trace.lines().filter(|l| l.contains(" c>s ") && l.ends_with(" drop_loss")).count();
    println!("[TRUTH] loss={loss}: {lost} client-to-server datagrams dropped by the link");
    (ticks(&r), lost)
}

fn field<'a>(l: &'a str, key: &str) -> Option<&'a str> {
    l.split(' ').find_map(|w| w.strip_prefix(key))
}

/// Link events from the trace: (time us, +1 queued / -1 received) for
/// client-to-server datagrams of 1000 bytes or more.
fn wire_events(r: &ChildRun) -> Vec<(u64, i64)> {
    let mut ev = Vec::new();
    for l in r.trace.lines() {
        let w: Vec<&str> = l.split(' ').collect();
        if w.len() < 6 || w[1].len() != 2 || w[2] != "c>s" {
            continue;
        }
        let len: usize = w[5].strip_prefix("len=").and_then(|v| v.parse().ok()).unwrap_or(0);
        if len < 1000 {
            continue;
        }
        let Ok(t) = w[0].parse::<u64>() else { continue };
        match (w[1], w.get(6).copied()) {
            ("TX", Some("ok")) => ev.push((t, 1)),
            ("RX", _) => ev.push((t, -1)),
            _ => {}
        }
    }
    ev.sort_by_key(|e| e.0);
    ev
}

fn ticks(r: &ChildRun) -> Vec<Tick> {
    let ev = wire_events(r);
    // Prefix sums: level[i] = datagrams on the link after event i.
    let mut level = Vec::with_capacity(ev.len());
    let mut acc = 0i64;
    for e in &ev {
        acc += e.1;
        level.push(acc);
    }
    let at = |t_us: u64| -> (usize, i64) {
        let i = ev.partition_point(|e| e.0 <= t_us);
        (i, if i == 0 { 0 } else { level[i - 1] })
    };
    let mut out = Vec::new();
    let mut last_src = 0u64;
    for l in r.log.lines().filter(|l| l.starts_with("[DIAG] t=")) {
        let src: u64 = field(l, "cum=").and_then(|c| c.split('/').next()?.parse().ok()).unwrap_or(0);
        if src <= 1 {
            continue; // the server's reply sender
        }
        if src < last_src {
            continue; // a fresh sender (its counters restarted): not the data sender's count
        }
        last_src = src;
        let t: f64 = field(l, "t=").and_then(|v| v.trim_end_matches('s').parse().ok()).expect("t=");
        let infl: u64 = field(l, "infl=").and_then(|v| v.parse().ok()).expect("infl=");
        let retx: u64 = field(l, "retx=").and_then(|v| v.parse().ok()).expect("retx=");
        let mid = ((t + ENGINE_START_S) * 1e6) as u64;
        let (lo, hi) = (mid.saturating_sub((WINDOW_S * 1e6) as u64), mid + (WINDOW_S * 1e6) as u64);
        let (i0, v0) = at(lo);
        let i1 = ev.partition_point(|e| e.0 <= hi);
        let wire = level[i0..i1].iter().copied().chain(std::iter::once(v0)).min().unwrap().max(0) as u64;
        let ledger = ["ifd=", "rwz=", "swp="]
            .iter()
            .map(|k| field(l, k).map_or(format!("{k}-"), |v| format!("{k}{v}")))
            .collect::<Vec<_>>()
            .join(" ");
        let nme: i64 = l.split(' ').filter_map(|w| w.strip_prefix("ifd=")?.parse::<i64>().ok()).sum();
        out.push(Tick { t, infl, retx, wire, nme, ledger });
    }
    out
}

/// Post-boot ticks, after checking the cell reached the regime (so a pass or
/// a failure is about the count, not about missing input).
fn late<'a>(ticks: &'a [Tick], label: &str) -> Vec<&'a Tick> {
    let v: Vec<&Tick> = ticks.iter().filter(|t| t.t >= BOOT_S).collect();
    assert!(v.len() >= 30, "{label}: only {} post-boot client [DIAG] ticks (parser or cell broken)", v.len());
    let mut w: Vec<u64> = v.iter().map(|t| t.wire).collect();
    w.sort();
    assert!(w[w.len() / 2] >= 10, "{label}: median datagrams on the link {} < 10: the cell does not reach the regime", w[w.len() / 2]);
    v
}

fn summary(v: &[&Tick], label: &str) -> usize {
    let below: Vec<&&Tick> = v.iter().filter(|t| t.infl < t.wire).collect();
    let mut ratio: Vec<f64> = v.iter().map(|t| t.infl as f64 / t.wire.max(1) as f64).collect();
    ratio.sort_by(|a, b| a.partial_cmp(b).unwrap());
    println!(
        "[TRUTH] {label}: ticks={} below_bound={} count/link median={:.2} p05={:.2} final_retx={} max_retx={}",
        v.len(),
        below.len(),
        ratio[ratio.len() / 2],
        ratio[ratio.len() / 20],
        v.last().map_or(0, |t| t.retx),
        v.iter().map(|t| t.retx).max().unwrap_or(0)
    );
    // Mid-run, not the last tick: the last post-boot lines can come from a
    // fresh sender once the transfer is done (its counters restart).
    let t = v[v.len() / 2];
    println!("[TRUTH] {label}: mid tick t={}s infl={} link={} retx={} {}", t.t, t.infl, t.wire, t.retx, t.ledger);
    for t in v.iter().rev().take(4).rev() {
        println!("[TRUTH] {label}: tail t={}s infl={} link={} nme={} retx={}", t.t, t.infl, t.wire, t.nme, t.retx);
    }
    for t in below.iter().take(5) {
        println!("[TRUTH] {label}: BELOW t={}s infl={} link={} nme={} retx={}", t.t, t.infl, t.wire, t.nme, t.retx);
    }
    below.len()
}

/// Green arm: no loss, and no retransmission (the witness that nothing
/// recovered). The count must hold at least the link's datagrams on every
/// post-boot tick (probe: count/link 2.05, p05 1.77).
#[test]
fn clean_paced_count_covers_the_link() {
    let (t, lost) = cell(0.0, 47_520);
    assert_eq!(lost, 0, "clean arm: the link dropped datagrams");
    let v = late(&t, "clean");
    assert_eq!(v.iter().map(|t| t.retx).max(), Some(0), "clean arm retransmitted: not a control");
    let below = summary(&v, "clean");
    assert_eq!(below, 0, "clean arm: in-flight count below the datagrams on the link");
}

/// Lossy arm, the defect test of `model-fix-inflight-count`: with link loss
/// 1.3 % the recovery senders used to send without charging `in_flight`, so
/// the count fell below what is on the link (before the fix: 62 of 63
/// ticks below, count/link median 0.27). Every sequence is now charged.
#[test]
fn lossy_paced_count_covers_the_link() {
    let (t, lost) = cell(0.013, 47_530);
    let v = late(&t, "lossy");
    assert!(lost > 100, "lossy arm: the link dropped only {lost} datagrams, loss was not exercised");
    let below = summary(&v, "lossy");
    assert_eq!(below, 0, "lossy arm: in-flight count below the datagrams on the simulated link on {below} of {} post-boot ticks", v.len());
    count_matches_closed_form(&v, "lossy");
}

/// The same cell off Bulk (Auto, rho = 1): a Bulk row sends no repair slots,
/// so it cannot see a recovery send that is not charged.
#[test]
fn lossy_paced_count_covers_the_link_off_bulk() {
    let (t, lost) = cell_at(0.013, 47_531, "auto", 1);
    let v = late(&t, "lossy auto");
    assert!(lost > 100, "lossy auto: the link dropped only {lost} datagrams");
    let below = summary(&v, "lossy auto");
    assert_eq!(below, 0, "lossy auto: count below the link on {below} of {} ticks", v.len());
    count_matches_closed_form(&v, "lossy auto");
}

/// N = 2: the sum of the two paths' counts against the datagrams on both
/// links (the trace does not tell the paths apart), and against the sum of
/// their closed forms.
#[test]
fn lossy_paced_count_covers_the_link_at_two_paths() {
    let (t, lost) = cell_at(0.013, 47_532, "bulk", 2);
    let v = late(&t, "lossy N=2");
    assert!(lost > 100, "lossy N=2: the link dropped only {lost} datagrams");
    let below = summary(&v, "lossy N=2");
    assert_eq!(below, 0, "lossy N=2: count below the link on {below} of {} ticks", v.len());
    count_matches_closed_form(&v, "lossy N=2");
}

/// The count against the closed form `n_i - E_i` (paper 5.7), from both
/// sides, with recovery witnessed (`retx > 0`, so the recovery senders ran).
/// `I = n - E - T - S`, `T` the lost tail the receiver has not charged yet and
/// `S` the swept-then-acked mass, so `I - (n - E)` is at most 0 (above it is
/// a release dropped) and not below `-(T + S)` (below it is a charge
/// dropped). Measured on these cells: exactly 0 at every post-boot tick
/// (`swp=` mass 0), so the slack is calibrated, not derived: 2 % of the
/// closed form plus 2.
fn count_matches_closed_form(v: &[&Tick], label: &str) {
    assert!(v.iter().map(|t| t.retx).max().unwrap_or(0) > 0, "{label}: retx = 0, the recovery senders did not run");
    let slack = |t: &Tick| t.nme.max(0) / 50 + 2;
    let over: Vec<_> = v.iter().filter(|t| t.infl as i64 - t.nme > 0).map(|t| (t.t, t.infl, t.nme)).collect();
    let under: Vec<_> = v.iter().filter(|t| (t.infl as i64) < t.nme - slack(t)).map(|t| (t.t, t.infl, t.nme)).collect();
    let (dmin, dmax) = v.iter().fold((i64::MAX, i64::MIN), |a, t| (a.0.min(t.infl as i64 - t.nme), a.1.max(t.infl as i64 - t.nme)));
    println!("[TRUTH] {label}: I - (n - E) over {} ticks: min {dmin} max {dmax}", v.len());
    assert!(over.is_empty(), "{label}: count above n - E at {} ticks (t, infl, n-E): {:?}", over.len(), &over[..over.len().min(5)]);
    assert!(under.is_empty(), "{label}: count more than the slack below n - E at {} ticks (t, infl, n-E): {:?}", under.len(), &under[..under.len().min(5)]);
}
