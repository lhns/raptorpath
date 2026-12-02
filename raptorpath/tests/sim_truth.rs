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
    /// The in-flight ledger gauges of path 0 (`ifd=`, `rwz=`, `swp=`), as
    /// printed; a readout, not asserted.
    ledger: String,
}

fn cell(loss: f64, port: u16) -> (Vec<Tick>, usize) {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let r = run(&Scenario {
        seed: SEED,
        paths: 1,
        bytes: 50_000_000,
        hint: "bulk",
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
    for l in r.log.lines().filter(|l| l.starts_with("[DIAG] t=")) {
        let src: u64 = field(l, "cum=").and_then(|c| c.split('/').next()?.parse().ok()).unwrap_or(0);
        if src <= 1 {
            continue; // the server's reply sender
        }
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
        out.push(Tick { t, infl, retx, wire, ledger });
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
        bytes: 20_000_000,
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

/// Red arm, KNOWN DEFECT `rate-defect-loss-feed-local-drops` (ledger E06):
/// datagrams quinn evicts from its full send buffer took a per-path sequence,
/// so the receiver's tracker charges them as loss and the fed loss exceeds
/// the wire loss by about the evictions.
#[test]
#[ignore = "rate-defect-loss-feed-local-drops: evicted datagrams are fed as wire loss (docs/derivations/loss-feed-local-drops.md)"]
fn loss_feed_excludes_local_drops() {
    let f = feed_cell(Some(65_536), 47_550);
    assert!(f.full > 0 && f.dgev > 0, "witness: no eviction ran (full={} dgev={})", f.full, f.dgev);
    assert_feed_in_band(&f, "red");
}
