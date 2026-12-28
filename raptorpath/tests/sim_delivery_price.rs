//! The delivery price λ (ADR-0098, paper §3.9) in the deterministic simulation: the verdict, the floor and the
//! λ = ∞ identity witness. Every cell is ρ = 1; λ goes in through the child's config
//! (`SIM_DELIVERY_PRICE`). The data sender is the client, whose direction carries the loss, so floors (client to
//! server) are lost like data. A perf client needs every byte, so at a finite λ no cell asserts `client_ok`: the
//! cells assert the mechanism. Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_delivery_price`.

mod sim_support;
use sim_support::{run, ChildRun, Scenario};

/// One child at a time per port (the scratch dir is named by port).
static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[test]
fn child() {
    sim_support::child();
}

/// `key=value` token of a `[TSEAM]` line.
fn tok<'a>(line: &'a str, key: &str) -> &'a str {
    let k = format!(" {key}=");
    let at = line.find(&k).unwrap_or_else(|| panic!("no {key}= in {line}")) + k.len();
    line[at..].split(' ').next().unwrap()
}

fn num(line: &str, key: &str) -> f64 {
    tok(line, key).parse().unwrap_or_else(|_| panic!("{key}= in {line}"))
}

fn cell(sc: Scenario) -> ChildRun {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    run(&sc)
}

fn scenario(paths: u16, hint: &'static str, lambda: Option<&str>, port: u16) -> Scenario {
    let mut env = vec![];
    if let Some(l) = lambda {
        env.push(("SIM_DELIVERY_PRICE", l.to_string()));
    }
    Scenario {
        seed: 42,
        paths,
        bytes: 6_000_000,
        hint,
        loss: 0.025,
        jitter_ms: 4,
        limit_s: 30,
        port,
        env,
    }
}

/// The last `[CTLD]` line's `floor_late=` and the last `[DIAG]`'s `mpr[.. y=..]` (fires on a flight younger
/// than its own path's law threshold: the spurious resends of the law), for the report.
fn spurious_and_late(r: &ChildRun) -> (u64, u64) {
    let late = r
        .log
        .lines()
        .filter(|l| l.starts_with("[CTLD]"))
        .last()
        .and_then(|l| l.split(' ').find_map(|t| t.strip_prefix("floor_late=")))
        .and_then(|v| v.parse().ok())
        .unwrap_or(0);
    let young = r
        .log
        .lines()
        .filter(|l| l.contains("mpr[rep="))
        .last()
        .and_then(|l| l.split(" y=").nth(1))
        .and_then(|v| v.split(' ').next())
        .and_then(|v| v.parse().ok())
        .unwrap_or(0);
    (young, late)
}

/// The evidence of a cell, printed before its asserts: the first and last events and the final gauges.
fn dump(r: &ChildRun, label: &str) {
    for ev in ["giveup", "floor_tx", "floor_rx"] {
        let l = r.tseam(ev);
        for x in l.iter().take(3).chain(l.iter().rev().take(2)) {
            println!("{label} {x}");
        }
    }
    for tag in ["[GIVEUP] ", "[CTLD]", "[ACCT]"] {
        if let Some(x) = r.log.lines().filter(|l| l.starts_with(tag)).last() {
            println!("{label} last {}", x.chars().take(700).collect::<String>());
        }
    }
}

fn assert_floor_mechanism(r: &ChildRun, label: &str) {
    dump(r, label);
    let gives = r.tseam("giveup");
    let ftx = r.tseam("floor_tx");
    let frx = r.tseam("floor_rx");
    println!("{label}: outcome={} giveups={} floor_tx={} (repeats {}) floor_rx={}", r.outcome, gives.len(), ftx.len(), ftx.iter().filter(|l| tok(l, "repeat") == "1").count(), frx.len());
    assert!(!gives.is_empty(), "{label}: no give-up at λ = 0");
    for l in &gives {
        assert!(num(l, "margin") < 0.0, "{label}: a give-up with margin >= 0: {l}");
    }
    assert!(!ftx.is_empty(), "{label}: no floor sent");
    assert!(frx.iter().any(|l| num(l, "before") < num(l, "floor")), "{label}: no floor moved next_expected");
    // Liveness: the receiver took the last floor sent (a lost floor is repeated), and it passes every seq given up.
    let max = |ls: &[&str], k: &str| ls.iter().map(|l| num(l, k) as u64).max().unwrap();
    let last_give = max(&gives, "seq");
    assert_eq!(max(&frx, "floor"), max(&ftx, "floor"), "{label}: the last floor sent never arrived");
    assert!(max(&frx, "floor") > last_give, "{label}: the floor never passed the last given-up seq {last_give}");
    // No stall: the sender's account drained (nothing outstanding at the end) after the whole object went out.
    let a = r.acct();
    assert_eq!(a.u("O_serv") + a.u("O_strand"), 0, "{label}: seqs still outstanding at the end (a stalled ack?):{}", a.0);
    assert!(a.u("S_sent") > 10_000, "{label}: the object did not go out (stalled?):{}", a.0);
}

/// 1. N = 1, λ = 0 at the Realtime δ = 50 (m_λ = 1.02: a resend past 1.02 × the mean delay is given up).
/// The verdict sits behind the flight test, the floor goes out and moves the receiver, and the run does not stall.
#[test]
fn n1_finite_lambda_gives_up_and_the_floor_passes_it() {
    // 10 % loss: at 2.5 % the proactive repair decodes every given-up seq before its floor arrives.
    let mut sc = scenario(1, "realtime", Some("0"), 47_300);
    sc.loss = 0.10;
    let r = cell(sc);
    assert_floor_mechanism(&r, "N=1");
    // Executes: every give-up came past the flight test, so its live flight has an age.
    assert!(r.tseam("giveup").iter().all(|l| num(l, "age_us") > 0.0), "a verdict before the flight test");
    let (young, late) = spurious_and_late(&r);
    println!("N=1: spurious(y)={young} floor_late={late}");
}

/// 1b. A short lost tail (`sim_lost_tail`'s seam, from seq 12350 of 12398; the long one is 1c) at λ = 0: floor datagrams ride the lossy direction, a floor that
/// does not arrive is repeated (an ack below it, or the tail timer), and the receiver reaches the last floor.
#[test]
fn n1_lost_tail_floor_repeats_and_arrives() {
    let mut sc = scenario(1, "realtime", Some("0"), 47_310);
    sc.env.extend([
        ("RWM_TEST_TS_SEQ", "12350".to_string()),
        ("RWM_TEST_TS_DROP", "dead".into()),
        ("RWM_TEST_TS_DEAD_MS", "1500".into()),
    ]);
    sc.loss = 0.10;
    let r = cell(sc);
    assert_floor_mechanism(&r, "N=1 lost tail");
    let reps = r.tseam("floor_tx").iter().filter(|l| tok(l, "repeat") == "1").count();
    assert!(reps >= 1, "no floor was repeated at 10 % loss");
}

/// 1c. A long lost tail (from seq 11800 of 12398: 598 seqs, every first copy swallowed) at λ = 0 is given up at the
/// flight test's pace, not one seq per tail-sweep fire. With no delivered seq above it only the tail sweep names
/// these seqs. A fire walks the retransmit buffer up from its first seq and goes on past every seq it gives up, so
/// each fire gives up every tail seq whose flight is judged lost by then. Every flight ages at the same rate under
/// the same flight test, so the tail's seqs turn judged-lost in the order and at the spacing of their live flights'
/// sends, and a fire comes at least once per sweep period P (`tail_sweep_timeout_us` ≤ `TAIL_SWEEP_MAX_US`). The
/// whole tail is then given up within P of the spread of those sends:
/// `g_last − g_first ≤ (s_last − s_first) + P`, with g a give-up's `now_us` and s = `now_us − age_us` its live
/// flight's send. Before the walk a fire gave up one seq, so the tail took one fire per seq (314 of these 598 were
/// still outstanding at the 30 s limit).
#[test]
fn n1_long_lost_tail_is_given_up_within_one_sweep_period() {
    const TAIL_FROM: u64 = 11_800;
    let mut sc = scenario(1, "realtime", Some("0"), 47_315);
    sc.env.extend([
        ("RWM_TEST_TS_SEQ", TAIL_FROM.to_string()),
        ("RWM_TEST_TS_DROP", "dead".to_string()),
        ("RWM_TEST_TS_DEAD_MS", "1500".into()),
    ]);
    sc.loss = 0.10;
    let r = cell(sc);
    let gives = r.tseam("giveup");
    let tail: Vec<(u64, u64, u64)> = gives
        .iter()
        .filter(|l| num(l, "seq") as u64 >= TAIL_FROM)
        .map(|l| (num(l, "seq") as u64, num(l, "now_us") as u64, (num(l, "now_us") - num(l, "age_us")) as u64))
        .collect();
    let fires: std::collections::BTreeSet<u64> = tail.iter().map(|t| t.1).collect();
    let a = r.acct();
    println!(
        "N=1 long tail: outcome={} tail_giveups={} fires_with_giveups={} O_serv={} O_strand={}",
        r.outcome,
        tail.len(),
        fires.len(),
        a.u("O_serv"),
        a.u("O_strand")
    );
    assert!(!tail.is_empty(), "no tail seq was given up");
    // Each tail seq is given up exactly once: the whole tail, no seq twice. (A walk past seqs the receiver already
    // holds would give up delivered seqs; cell 1's floor-passes check catches that.)
    assert_eq!(tail.len() as u64, a.u("S_sent") - TAIL_FROM, "not every tail seq was given up exactly once");
    let mut seqs: Vec<u64> = tail.iter().map(|t| t.0).collect();
    seqs.sort_unstable();
    seqs.dedup();
    assert_eq!(seqs.len(), tail.len(), "a tail seq was given up twice");
    let g = (tail.iter().map(|t| t.1).min().unwrap(), tail.iter().map(|t| t.1).max().unwrap());
    let s = (tail.iter().map(|t| t.2).min().unwrap(), tail.iter().map(|t| t.2).max().unwrap());
    let p = raptorpath::net::TAIL_SWEEP_MAX_US;
    println!("  give-ups span {} us, sends span {} us, P = {p} us", g.1 - g.0, s.1 - s.0);
    assert!(
        g.1 - g.0 <= (s.1 - s.0) + p,
        "the tail took {} us to give up, past its sends' spread {} us plus one sweep period {p} us",
        g.1 - g.0,
        s.1 - s.0
    );
    // Nothing of the tail is left: the sender's account drained and the floor passed the last give-up.
    assert_floor_mechanism(&r, "N=1 long tail");
}

/// 2. N = 2, one fast and one slow path, λ = 0: a first copy still in flight on its own path is never given up.
/// At every verdict either the packet threshold fired (`fast`, same-path FIFO evidence) or the live flight's age
/// is at least its own path's time threshold. `floor_late` (late fills of passed seqs) is reported beside the
/// spurious-resend count, not asserted.
#[test]
fn n2_asymmetric_never_gives_up_a_live_first_copy() {
    let mut sc = scenario(2, "realtime", Some("0"), 47_320);
    sc.env.extend([
        ("SIM_LEG0", "20,10,2,0.02,60000".to_string()),
        ("SIM_LEG1", "10,40,2,0.02,60000".into()),
    ]);
    let r = cell(sc);
    let gives = r.tseam("giveup");
    println!("N=2: giveups={} floor_tx={}", gives.len(), r.tseam("floor_tx").len());
    assert!(!gives.is_empty(), "N=2: no give-up at λ = 0");
    for l in &gives {
        assert!(num(l, "margin") < 0.0, "margin >= 0: {l}");
        assert!(
            tok(l, "fast") == "1" || num(l, "age_us") >= num(l, "thr_us"),
            "a first copy still in flight on its own path was given up: {l}"
        );
    }
    let (young, late) = spurious_and_late(&r);
    println!("N=2: spurious(y)={young} floor_late={late}");
}

/// 3. λ = ∞ never gives up: each preset hint at its named point (λ unset), N = 1 and N = 2, lossy: no verdict,
/// no floor, the transfer completes, and the estimator executed (`[GIVEUP-L]` lines exist, judged > 0, all `gave_up=0`
/// and no given-up λ* in any path class).
#[test]
fn lambda_inf_never_gives_up_at_any_named_point() {
    let mut port = 47_330;
    for hint in ["realtime", "auto", "bulk"] {
        for n in [1u16, 2] {
            let mut sc = scenario(n, hint, None, port);
            port += 2;
            sc.bytes = 2_000_000;
            sc.loss = 0.02;
            let r = cell(sc);
            let label = format!("{hint} N={n}");
            assert_eq!(r.outcome, "client_ok", "{label}: the transfer did not complete");
            assert!(r.tseam("giveup").is_empty(), "{label}: a give-up at λ = ∞");
            assert!(r.tseam("floor_tx").is_empty() && r.tseam("floor_rx").is_empty(), "{label}: a floor at λ = ∞");
            let gl: Vec<&str> = r.log.lines().filter(|l| l.starts_with("[GIVEUP-L]")).collect();
            assert!(!gl.is_empty(), "{label}: the verdict never ran (no [GIVEUP-L])");
            assert!(gl.iter().all(|l| num(l, "judged") > 0.0 || num(l, "acked") > 0.0), "{label}: an empty [GIVEUP-L] line");
            assert!(gl.iter().all(|l| l.contains(" gave_up=0 ")), "{label}: a verdict gave up at λ = ∞");
            assert!(
                gl.iter().all(|l| l.split(" cls=").nth(1).unwrap_or("").split(';').all(|c| c.is_empty() || c.ends_with('|'))),
                "{label}: a given-up λ* listed at λ = ∞"
            );
            assert!(!r.log.lines().any(|l| l.starts_with("[GIVEUP] ")), "{label}: [GIVEUP] printed at λ = ∞");
        }
    }
}

/// 4. The walk reaches only outstanding seqs. With two paths the receiver's gap entries go stale: its snapshot was
/// taken before acks the sender has processed since, so part of each range sits below the cumulative ack. Those
/// seqs are delivered (no shares, no store entry) and `serve_gaps` drops them before the walk (`mpr[.. passed=]`),
/// so none reaches the verdict: `[GIVEUP-L] acked=` (verdicts on a seq without shares) is exactly 0. Before the
/// drop they were walked one by one into the store's skip; in this cell `acked=` was > 0 and on the VM they were
/// 92-99 % of the walk (`rhodel-regression.md` §3). Every seq still outstanding was first sent through
/// `emit_source`, which records its shares, and a symbol frames at least one packet: `GiveUpCurve::on_judged`
/// asserts a flow term (debug build), so the sender dies and the cell fails if a passed entry reaches `judged`.
/// The `nan` left is the legitimate set (a resend path with no one-way estimate yet, flows with no anchor yet);
/// reported, not bounded. Wall seconds per socket datagram are printed for the CPU comparison, not asserted.
#[test]
fn walk_reaches_only_outstanding_seqs() {
    let r = cell(scenario(2, "realtime", None, 47_350));
    assert_eq!(r.outcome, "client_ok");
    // The data sender's `[DIAG] mpr[..]` counters are cumulative: the largest reading is the run's total.
    let last_mpr = |k: &str| {
        r.log
            .lines()
            .filter(|l| l.starts_with("[DIAG]"))
            .filter_map(|l| l.split(" mpr[").nth(1))
            .filter_map(|l| l.split(&format!(" {k}=")).nth(1).or_else(|| l.strip_prefix(&format!("{k}="))))
            .filter_map(|v| v.split([' ', ']']).next()?.parse::<u64>().ok())
            .max()
            .unwrap_or(0)
    };
    let (passed, stale, walked) = (last_mpr("passed"), last_mpr("stale"), last_mpr("seqs"));
    let gl: Vec<&str> = r.log.lines().filter(|l| l.starts_with("[GIVEUP-L] ")).collect();
    let sum = |k: &str| gl.iter().map(|l| num(l, k) as u64).sum::<u64>();
    let (judged, nan, acked) = (sum("judged"), sum("nan"), sum("acked"));
    let datagrams = r.trace.lines().count();
    println!(
        "N=2 rt: passed={passed} walked={walked} stale={stale} judged={judged} nan={nan} acked={acked} wall_s={:.3} datagrams={datagrams} wall_us_per_datagram={:.3}",
        r.wall_s,
        r.wall_s * 1e6 / datagrams.max(1) as f64
    );
    assert_eq!(acked, 0, "{acked} gap entries the cumulative ack had passed reached the verdict");
    // Executes: the cell has gap entries the ack had passed, and verdicts on outstanding seqs.
    assert!(passed > 0, "no gap entry below the cumulative ack in this cell");
    assert!(judged > 0, "no verdict on an outstanding seq");
    assert!(gl.iter().all(|l| num(l, "judged") > 0.0), "a [GIVEUP-L] line without a verdict on an outstanding seq");
}

/// 5. The give-up diag lines are per diag tick, not per judged resend (roadmap meas-defect-diag-brake: the per-entry
/// lines were up to 2 M per row and braked the sender). `diag.rs` takes `[GIVEUP]` and `[GIVEUP-L]` once per diag
/// tick, and a tick needs `ddt >= 250_000` us of engine time, so per tag and per engine
/// (client and server share this child) at most one line per 250 ms of virtual time, plus the first tick:
/// lines <= 2 * (virt_s / 0.25 + 1). A per-resend line count is orders above this at 10 % loss. N = 2 at λ = 0
/// so both tags print; the executes witnesses are that both appear.
#[test]
fn giveup_diag_lines_are_per_tick_not_per_resend() {
    const DIAG_TICK_S: f64 = 0.25;
    const ENGINES: f64 = 2.0;
    let mut sc = scenario(2, "realtime", Some("0"), 47_360);
    sc.loss = 0.10;
    let r = cell(sc);
    let bound = ENGINES * (r.virt_s / DIAG_TICK_S + 1.0);
    for tag in ["[GIVEUP] ", "[GIVEUP-L] "] {
        let n = r.log.lines().filter(|l| l.starts_with(tag)).count();
        println!("{tag}lines={n} virt_s={:.1} bound={bound:.0}", r.virt_s);
        assert!(n > 0, "{tag}never printed (the cell does not execute the gauge)");
        assert!((n as f64) <= bound, "{tag}{n} lines in {:.1} s virtual exceed the per-tick bound {bound}", r.virt_s);
    }
    assert!(r.tseam("giveup").len() > 2 * bound as usize, "fewer give-ups than the bound: the cell cannot tell per-tick from per-resend");
}
