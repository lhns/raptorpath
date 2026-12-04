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

// ── Loss feed against local drops (ledger E06, node rate-defect-loss-feed-local-drops) ──
//
// `docs/derivations/loss-feed-local-drops.md` §7. One path, Auto, ρ = 1,
// unpaced (the producer outruns quinn), link loss 1.3 % plus the link's own
// queue drops. The red arm shrinks quinn's datagram send buffer
// (`RWM_TEST_DGRAM_SNDBUF`, test seam) so quinn's drop-oldest eviction runs;
// the green control keeps the shipped 4 MiB buffer.
//
// Truth: the sim trace's client-to-server datagrams of 1000 bytes or more
// (data datagrams). Every such `TX` line left the client's quinn; an evicted
// datagram never appears. Lost = every fate but `ok` (link loss, link queue,
// blackout, no socket): all of it is wire loss. Fed: the data sender's
// `p0 ... plc=` on its last `[DIAG]` line, the line with the largest
// `dgq0[hand=` (cumulative per connection, so a fresh sender's or the reply
// sender's line cannot be taken). Witness that eviction ran: that line's
// `dgq0[full=]` > 0 and `dgev0=` > 0.

struct Feed {
    plc: f64,
    hand: u64,
    full: u64,
    dgev: u64,
    wire_sent: u64,
    wire_lost: u64,
}

impl Feed {
    fn truth(&self) -> f64 {
        self.wire_lost as f64 / self.wire_sent.max(1) as f64
    }
}

fn feed_cell(sndbuf: Option<usize>, port: u16) -> Feed {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let mut env = vec![];
    if let Some(n) = sndbuf {
        env.push(("RWM_TEST_DGRAM_SNDBUF", n.to_string()));
    }
    let r = run(&Scenario {
        seed: SEED,
        paths: 1,
        bytes: 60_000_000,
        hint: "auto",
        reliable: Some(true),
        loss: 0.013,
        jitter_ms: 4,
        limit_s: 40,
        port,
        env,
    });
    assert_eq!(r.outcome, "client_ok", "the cell did not complete (outcome {}, virt {} s, wall {} s)", r.outcome, r.virt_s, r.wall_s);
    let (mut sent, mut lost) = (0u64, 0u64);
    for l in r.trace.lines() {
        let w: Vec<&str> = l.split(' ').collect();
        if w.len() < 7 || w[1] != "TX" || w[2] != "c>s" {
            continue;
        }
        let len: usize = w[5].strip_prefix("len=").and_then(|v| v.parse().ok()).unwrap_or(0);
        if len < 1000 {
            continue;
        }
        sent += 1;
        if w[6] != "ok" {
            lost += 1;
        }
    }
    let line = r
        .log
        .lines()
        .filter(|l| l.starts_with("[DIAG] t="))
        .max_by_key(|l| field(l, "dgq0[hand=").and_then(|v| v.parse::<u64>().ok()).unwrap_or(0))
        .unwrap_or_else(|| panic!("no [DIAG] line:\n{}", r.log));
    let num = |k: &str| -> u64 {
        field(line, k).and_then(|v| v.trim_end_matches(']').parse().ok()).unwrap_or_else(|| panic!("no {k} in {line}"))
    };
    let p0 = line.split(" p0:infl=").nth(1).unwrap_or_else(|| panic!("no p0 block in {line}"));
    let plc: f64 = field(p0, "plc=").and_then(|v| v.parse().ok()).unwrap_or_else(|| panic!("no plc= in {line}"));
    let f = Feed { plc, hand: num("dgq0[hand="), full: num("full="), dgev: num("dgev0="), wire_sent: sent, wire_lost: lost };
    println!(
        "[FEED] sndbuf={sndbuf:?} plc={:.4} truth={:.4} fed/truth={:.3} wire_sent={} wire_lost={} hand={} full={} dgev={} virt_s={:.1} wall_s={:.1}",
        f.plc, f.truth(), f.plc / f.truth().max(1e-9), f.wire_sent, f.wire_lost, f.hand, f.full, f.dgev, r.virt_s, r.wall_s
    );
    f
}

fn assert_feed_in_band(f: &Feed, label: &str) {
    assert!(f.wire_lost >= 300, "{label}: only {} wire losses, loss not exercised", f.wire_lost);
    let ratio = f.plc / f.truth();
    assert!(
        (0.90..=1.10).contains(&ratio),
        "{label}: fed loss {:.4} over wire loss {:.4} = {ratio:.3}, outside [0.90, 1.10] (full={} dgev={})",
        f.plc, f.truth(), f.full, f.dgev
    );
}

/// Green control: the shipped buffer does not evict here, and the fed loss
/// reads the wire loss.
#[test]
fn loss_feed_reads_wire_loss_without_local_drops() {
    let f = feed_cell(None, 47_540);
    assert_eq!(f.full, 0, "control: the shipped buffer evicted (full={}), not a control", f.full);
    assert_feed_in_band(&f, "control");
}

/// Red-first cell of `rate-defect-loss-feed-local-drops` (ledger E06):
/// datagrams quinn evicts from its full send buffer took a per-path sequence,
/// so the receiver's tracker charges them as loss. On main before the
/// local-drop law the fed loss read 1.682 × the wire loss here; the law
/// matches the owner's logged drops out of the estimator's pair.
#[test]
fn loss_feed_excludes_local_drops() {
    let f = feed_cell(Some(65_536), 47_550);
    assert!(f.full > 0 && f.dgev > 0, "witness: no eviction ran (full={} dgev={})", f.full, f.dgev);
    assert_feed_in_band(&f, "red");
}


/// The two default-off feed arms keep feeding local drops as loss (the law
/// is scoped to the `WindowAck` arm, paper §11.3). These cells BOUND that
/// divergence: the fed loss count exceeds the wire loss by at most the
/// owner's logged drops plus 10 % of the wire loss, with the witness that
/// eviction ran. Fed count = `plc` × `lfe0=` (the estimator's fed expected).
fn bound_cell(env: Vec<(&'static str, String)>, port: u16, label: &str) {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let mut env = env;
    if !env.iter().any(|e| e.0 == "RWM_TEST_DGRAM_SNDBUF") {
        env.push(("RWM_TEST_DGRAM_SNDBUF", "65536".into()));
    }
    let r = run(&Scenario {
        seed: SEED,
        paths: 1,
        bytes: 20_000_000,
        hint: "auto",
        reliable: Some(true),
        loss: 0.013,
        jitter_ms: 4,
        limit_s: 40,
        port,
        env,
    });
    assert_eq!(r.outcome, "client_ok", "{label}: the cell did not complete ({})", r.outcome);
    let (mut sent, mut lost) = (0u64, 0u64);
    for l in r.trace.lines() {
        let w: Vec<&str> = l.split(' ').collect();
        if w.len() < 7 || w[1] != "TX" || w[2] != "c>s" {
            continue;
        }
        if w[5].strip_prefix("len=").and_then(|v| v.parse::<usize>().ok()).unwrap_or(0) < 1000 {
            continue;
        }
        sent += 1;
        if w[6] != "ok" {
            lost += 1;
        }
    }
    let line = r
        .log
        .lines()
        .filter(|l| l.starts_with("[DIAG] t="))
        .max_by_key(|l| field(l, "dgq0[hand=").and_then(|v| v.parse::<u64>().ok()).unwrap_or(0))
        .unwrap_or_else(|| panic!("{label}: no [DIAG] line"));
    let p0 = line.split(" p0:infl=").nth(1).expect("p0 block");
    let plc: f64 = field(p0, "plc=").and_then(|v| v.parse().ok()).expect("plc=");
    let lfe: f64 = field(line, "lfe0=").and_then(|v| v.parse().ok()).expect("lfe0=");
    let full: u64 = field(line, "full=").and_then(|v| v.trim_end_matches(']').parse().ok()).expect("full=");
    let ld: u64 = field(line, "ld0=").and_then(|v| v.split('/').next()?.parse().ok()).expect("ld0=");
    let excess = plc * lfe - lost as f64;
    println!(
        "[FEEDBOUND] {label}: plc={plc:.4} lfe={lfe} fed_lost={:.0} wire_sent={sent} wire_lost={lost} excess={excess:.0} full={full} ld0={ld}",
        plc * lfe
    );
    assert!(full > 0 && ld > 0, "{label}: witness: no eviction ran (full={full} ld0={ld})");
    assert!(lost >= 300, "{label}: only {lost} wire losses");
    assert!(
        excess <= ld as f64 + 0.1 * lost as f64,
        "{label}: fed loss exceeds the wire loss by {excess:.0}, more than the logged drops {ld} + 10 % of {lost}"
    );
}

/// With the 64 KiB buffer the ACK_MERGE=0 cell never fills quinn's queue (it
/// finishes in 4.7 s of virtual time with `full = 0` and feeds the estimator
/// once), so the arm is exercised at 16 KiB, where it evicts (about 2 800
/// drops against about 350 wire losses) and feeds nearly every drop as loss:
/// the fed excess is 98 % of the logged drops, so the bound binds.
#[test]
fn loss_feed_bound_per_batch_ack() {
    bound_cell(vec![("RWM_ACK_MERGE", "0".into()), ("RWM_TEST_DGRAM_SNDBUF", "16384".into())], 47_560, "per-batch Ack");
}

#[test]
fn loss_feed_bound_sent_truth() {
    bound_cell(vec![("RWM_LOSS_SENT_TRUTH", "1".into())], 47_570, "sent truth");
}


// ── The local-drop law, absolute and windowed (second review, A2) ──────────
//
// The sim is deterministic, so these assert counts:
// 1. the evictions the owner logged (`ld0=` data + control, less the drain
//    check `ldr0=`) equal quinn's accepted − transmitted (`dgev0=`) on the
//    data sender's last tick, less what that tick still counts as queued
//    (exact equality on a real connection is the drop log's stress test);
// 2. the estimator's fed loss COUNT (`lfl0=`) never exceeds the wire's lost
//    data datagrams by more than the tracker's start-up offset;
// 3. windowed: at every `[DIAG]` tick of the data sender, the cumulative fed
//    loss tracks the wire loss charged by then (lost at the link at least
//    one wire RTT earlier) within a one-sided window.
// Revision 1's form (every drop released at once) is not separable here:
// the cells' drops are charged within one RTT, below the 250 ms tick. Its
// falsifier is the unit test `revision_1_fails_the_held_release_pin`.

struct Law {
    ld_data: u64,
    ldr: i64,
    /// On the data sender's last tick: logged data and control evictions,
    /// `ldr`, quinn's eviction count `dgev`, and the bound on what `dgev`
    /// still counts as queued.
    at_end: (u64, u64, i64, u64, u64),
    wire_data: u64,
    wire_lost: u64,
    lfl: u64,
    /// Per data-sender tick: (tick s, fed loss count, wire losses that must
    /// be charged by then, wire losses that can be).
    windows: Vec<(f64, u64, u64, u64)>,
}

fn law_cell(loss: f64, pace: Option<&str>, sndbuf: u64, port: u16) -> Law {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let mut env = vec![("RWM_TEST_DGRAM_SNDBUF", sndbuf.to_string())];
    if let Some(p) = pace {
        env.push(("SIM_PACE_MBIT", p.to_string()));
    }
    let r = run(&Scenario {
        seed: SEED,
        paths: 1,
        bytes: 40_000_000,
        hint: "auto",
        reliable: Some(true),
        loss,
        jitter_ms: 4,
        limit_s: 40,
        port,
        env,
    });
    assert_eq!(r.outcome, "client_ok", "the cell did not complete ({})", r.outcome);
    let mut lost_at: Vec<u64> = Vec::new(); // µs, sim clock
    let mut wire_data = 0u64;
    for l in r.trace.lines() {
        let w: Vec<&str> = l.split(' ').collect();
        if w.len() < 7 || w[1] != "TX" || w[2] != "c>s" {
            continue;
        }
        if w[5].strip_prefix("len=").and_then(|v| v.parse::<usize>().ok()).unwrap_or(0) < 1000 {
            continue;
        }
        wire_data += 1;
        if w[6] != "ok" {
            lost_at.push(w[0].parse().unwrap_or(0));
        }
    }
    let diag: Vec<&str> = r
        .log
        .lines()
        .filter(|l| l.starts_with("[DIAG] t=") && field(l, "cum=").and_then(|c| c.split('/').next()?.parse::<u64>().ok()).unwrap_or(0) > 100)
        .collect();
    let last = diag
        .iter()
        .max_by_key(|l| field(l, "dgq0[hand=").and_then(|v| v.parse::<u64>().ok()).unwrap_or(0))
        .expect("a data-sender [DIAG] line");
    let ld = |l: &str| -> (u64, u64, i64, u64) {
        let ld0: Vec<u64> = field(l, "ld0=").expect("ld0=").split('/').map(|v| v.parse().unwrap()).collect();
        // `ldr0=<over>/<drains>`: the net over-count at the latest drain, and
        // the drain checks run (0/0 reads as never checked).
        let ldr: i64 = field(l, "ldr0=").and_then(|v| v.split('/').next()?.parse().ok()).expect("ldr0=");
        let lfl: u64 = field(l, "lfl0=").and_then(|v| v.parse().ok()).expect("lfl0=");
        (ld0[0], ld0[1], ldr, lfl)
    };
    let (ld_data, _, ldr, lfl) = ld(last);
    // quinn's own eviction count, `dgev0=` (accepted − transmitted, read
    // at the tick), counts what is still queued too: at most
    // ⌈(cap − sp)/1000⌉ data datagrams, plus one for the tick's `sp`/`tx`
    // being read after the last hand-off's.
    let (e_data, e_ctrl, e_ldr, _) = ld(last);
    let dgev: u64 = field(last, "dgev0=").and_then(|v| v.parse().ok()).expect("dgev0=");
    let sp: u64 = last
        .split(" dgq0[")
        .nth(1)
        .and_then(|b| field(b, "sp="))
        .and_then(|v| v.trim_end_matches(']').parse().ok())
        .expect("sp=");
    let queued = sndbuf.saturating_sub(sp).div_ceil(1000) + 1;
    // Charged by tick t: lost at the link before t − wrtt (the next arrival
    // must reach the receiver and its ack come back).
    let mut windows = Vec::new();
    for l in &diag {
        let t: f64 = field(l, "t=").and_then(|v| v.trim_end_matches('s').parse().ok()).expect("t=");
        let wrtt_ms: f64 = l
            .split(" p0:infl=")
            .nth(1)
            .and_then(|p| field(p, "wrtt="))
            .and_then(|v| v.split('/').next()?.parse().ok())
            .unwrap_or(20.0);
        let (_, _, _, lfl_t) = ld(l);
        let now = (t + ENGINE_START_S) * 1e6;
        let must = lost_at.partition_point(|&u| (u as f64) < now - wrtt_ms * 1e3 - CHARGE_LAG_S * 1e6) as u64;
        let can = lost_at.partition_point(|&u| (u as f64) < now) as u64;
        windows.push((t, lfl_t, must, can));
    }
    let law = Law { ld_data, ldr, at_end: (e_data, e_ctrl, e_ldr, dgev, queued), wire_data, wire_lost: lost_at.len() as u64, lfl, windows };
    let dev = law.windows.iter().map(|w| w.1 as i64 - w.2 as i64);
    let ahead = law.windows.iter().map(|w| w.1 as i64 - w.3 as i64).max().unwrap_or(0);
    println!(
        "[LAW] loss={loss} pace={pace:?}: ld_data={} ldr={} at_end={:?} wire_data={} wire_lost={} lfl={} ticks={} behind_must={} ahead_of_can={}",
        law.ld_data, law.ldr, law.at_end, law.wire_data,
        law.wire_lost, law.lfl, law.windows.len(), -dev.min().unwrap_or(0), ahead
    );
    law
}

/// Tolerances, each with its source. `START_TAIL`: the tracker's start-up
/// offset (first datagram counted as received) plus the reorder credit
/// held. The window: a wire loss can be charged at the earliest when it
/// happens (`can`), and must be by one wire RTT plus `CHARGE_LAG_S` later
/// (`must`): the next arrival behind a queue-overflow burst, the
/// `WindowAck` interval, and the `[DIAG]` tick's phase against it. 150 ms is
/// calibrated, not derived: at 100 ms the unpaced cell passed by 5 losses
/// and a 50 Mbit/s-paced variant (not kept) fell 29 short at a burst.
const START_TAIL: u64 = 20;
const CHARGE_LAG_S: f64 = 0.150;

fn assert_law(law: &Law, label: &str) {
    assert!(law.ld_data > 100, "{label}: witness: only {} logged data drops", law.ld_data);
    let (d, c, ldr, dgev, queued) = law.at_end;
    let logged = (d + c) as i64 - ldr;
    assert!(
        logged <= dgev as i64 && logged >= dgev as i64 - queued as i64,
        "{label}: logged evictions {d} data + {c} control (ldr {ldr}) against quinn's accepted − transmitted {dgev} (of which at most {queued} still queued)"
    );
    // The fed count never exceeds the wire loss by the logged drops (> 100
    // by the witness, against START_TAIL = 20). Its lower side is the
    // window's: the last tick precedes the run's end.
    assert!(
        law.lfl <= law.wire_lost + START_TAIL,
        "{label}: fed loss count {} against wire-lost data datagrams {} (logged drops {})",
        law.lfl, law.wire_lost, law.ld_data
    );
    let t = START_TAIL as i64;
    let bad: Vec<_> = law.windows.iter().filter(|w| (w.1 as i64) < w.2 as i64 - t || w.1 as i64 > w.3 as i64 + t).collect();
    assert!(
        bad.is_empty(),
        "{label}: cumulative fed loss outside [must − {t}, can + {t}] at {} ticks (t, fed, must, can): {:?}",
        bad.len(),
        &bad[..bad.len().min(8)]
    );
}

#[test]
fn loss_feed_law_is_absolute_and_windowed() {
    assert_law(&law_cell(0.025, None, 65_536, 47_580), "unpaced, 2.5 % loss");
}

/// Paced under the link, so the wire loss is the link's 0.5 %; a 4 KiB quinn
/// buffer still evicts (about 320 drops against about 180 wire losses), so a
/// feed that counted the drops would read about 2.8× the wire loss.
#[test]
fn loss_feed_law_holds_at_low_loss() {
    assert_law(&law_cell(0.005, Some("38"), 4_096, 47_590), "paced 38 Mbit/s, 0.5 % loss, 4 KiB buffer");
}
