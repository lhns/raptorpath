//! Leg rejoin, deterministically: the scenarios T1-T14 of `docs/derivations/leg-liveness.md` §8.6 and
//! `docs/derivations/leg-rejoin-owner-loop.md` §6, on the c8 leg shapes with the time-keyed per-leg
//! blackout seam (`SimNet::add_leg_blackout`) and the `[LIVE]` readout (`test_seams::live_tick`).
//!
//! These were red first (ignored under the node id `rec-defect-leg-no-redial`, run by CI's `defects` job); the
//! rejoin build (commits 5 and 6) turned them green and un-ignored them, so all of them now gate the build.
//!
//! Every row asserts first that the outage executed (the blackout killed the leg at the end the
//! scenario names), so a red is the missing rejoin and not a dead harness.
//!
//! Not written here: T6's owner half (the fake-clock `rejoin_deadline` unit test needs the owner's
//! state machine), T10's wrong and replayed proofs (they need the proof, wire commit), T11 N = 2
//! (path removal through the status API has no sim route), and T14's in-flight, gate-balance and
//! drain counters (owned by the swap commit). Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_rejoin`.

mod sim_support;
use sim_support::{run, ChildRun, Live, Scenario};

/// One child at a time per port (the scratch dir is named by port).
static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[test]
fn child() {
    sim_support::child();
}

/// c8's leg 0 (the c2 class) and leg 1 (the c3 class), with the Gilbert-Elliott loss off: `SIM_LEG<i>` =
/// `rate_mbit,delay_ms,jitter_ms,loss,queue_bytes`.
const LEG0: &str = "100,2,6,0,1250000";
const LEG1: &str = "20,15,10,0,1250000";
/// Blackouts start here (after LATE begins), s.
const T_B: f64 = 20.0;
/// H, the death horizon, and the sender's report tick, ms.
const T_A_MS: u64 = 2_000;
/// The bound on a leg's return: T_a + 2·RTT + one `[LIVE]` tick (0.25 s) at the c8 leg-0 shape, ms.
const BACK_MS: u64 = 2_300;

/// A leg spec with its loss field (the fourth) replaced.
fn with_loss(leg: &str, loss: f64) -> String {
    let mut f: Vec<String> = leg.split(',').map(String::from).collect();
    f[3] = loss.to_string();
    f.join(",")
}

struct Cell {
    paths: u16,
    hint: &'static str,
    reliable: bool,
    /// Offered load, Mbit/s, and its duration, s (the object is `mbit · secs / 8` MB).
    mbit: f64,
    secs: f64,
    /// Gilbert-Elliott loss off, but a flat per-leg loss rate here (the off-Bulk cells: repair slots need loss).
    leg_loss: f64,
    /// `SIM_IDLE_S`: the `quic_idle_timeout` at both ends (None: the 30 s default).
    idle_s: Option<u64>,
    /// The seed (None: `RJ_SEED`, else 301).
    seed: Option<u64>,
    /// Extra env: blackouts, delays, strangers.
    env: Vec<(&'static str, String)>,
    port: u16,
}

impl Cell {
    fn new(paths: u16, port: u16) -> Self {
        Cell { paths, hint: "bulk", reliable: true, mbit: 6.0, secs: 100.0, leg_loss: 0.0, idle_s: None, seed: None, env: vec![], port }
    }
    fn black(mut self, leg: usize, dir: &str, start_s: f64, dur_s: f64) -> Self {
        let k: &'static str = ["SIM_BLACKOUT0", "SIM_BLACKOUT1"][leg];
        self.env.push((k, format!("{dir};{start_s};{dur_s}")));
        self
    }
    fn env(mut self, k: &'static str, v: impl ToString) -> Self {
        self.env.push((k, v.to_string()));
        self
    }
    fn run(self) -> ChildRun {
        let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
        let mut env = vec![
            ("SIM_LEG0", with_loss(LEG0, self.leg_loss)),
            ("SIM_PACE_MBIT", self.mbit.to_string()),
            ("SIM_WALL_S", "900".to_string()),
        ];
        if self.paths > 1 {
            env.push(("SIM_LEG1", with_loss(LEG1, self.leg_loss)));
        }
        if let Some(s) = self.idle_s {
            env.push(("SIM_IDLE_S", s.to_string()));
        }
        env.extend(self.env);
        let port = self.port;
        let seed = self.seed;
        let r = run(&Scenario {
            // `RJ_SEED`: the screen's scenario rows run at seeds 301-305 (leg-liveness §8.6); the gate is 301.
            seed: seed.or_else(|| std::env::var("RJ_SEED").ok().and_then(|s| s.parse().ok())).unwrap_or(301),
            paths: self.paths,
            bytes: (self.mbit * 1e6 / 8.0 * self.secs) as usize,
            hint: self.hint,
            reliable: Some(self.reliable),
            loss: 0.0,
            jitter_ms: 4,
            limit_s: 500,
            port,
            env,
        });
        // `RJ_DUMP=<dir>`: keep each row's whole log for a look (`<dir>/<port>.log`, and the socket trace `<dir>/<port>.trace`).
        if let Ok(d) = std::env::var("RJ_DUMP") {
            let _ = std::fs::create_dir_all(&d);
            let _ = std::fs::write(format!("{d}/{port}.log"), &r.log);
            let _ = std::fs::write(format!("{d}/{port}.trace"), &r.trace);
        }
        r
    }
}

/// The `[LIVE]` lines of `side` ("c" or "s") for `leg`, in time order.
fn ticks(r: &ChildRun, side: &str, leg: u32) -> Vec<Live> {
    r.live().into_iter().filter(|l| l.side() == side && l.u("leg") == leg as u64).collect()
}

/// The ticks of `side` where the rejoin counters or the close changed, as (leg, v_ms, incomings, refused, deaths, close):
/// what a failing assertion needs to show when the readout moved.
fn changes(r: &ChildRun, side: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut prev: std::collections::BTreeMap<u64, (u64, u64, u64, String)> = Default::default();
    for l in r.live().into_iter().filter(|l| l.side() == side) {
        let k = (l.u("incomings"), l.u("refused"), l.u("deaths"), l.0.get("close").cloned().unwrap_or_default());
        if prev.get(&l.u("leg")) != Some(&k) {
            out.push(format!("leg{} t={}ms inc={} ref={} deaths={} close={}", l.u("leg"), l.u("v_ms"), k.0, k.1, k.2, k.3));
            prev.insert(l.u("leg"), k);
        }
    }
    out
}

/// First tick at or after `t_ms` where the leg is active again after a death.
fn back_at(t: &[Live], t_ms: u64) -> Option<u64> {
    t.iter().find(|l| l.u("v_ms") >= t_ms && l.u("active") == 1 && l.u("deaths") >= 1).map(|l| l.u("v_ms"))
}

/// The outage executed: `side` saw leg `leg` die.
fn assert_died(r: &ChildRun, side: &str, leg: u32) {
    let t = ticks(r, side, leg);
    assert!(!t.is_empty(), "no [LIVE] line for side {side} leg {leg}: the readout did not run:\n{}", &r.log[..r.log.len().min(2000)]);
    assert!(t.last().unwrap().u("deaths") >= 1, "side {side} never saw leg {leg} die: the outage did not execute");
}

/// The transfer completed with exact bytes (the perf object is acked end to end).
fn assert_complete(r: &ChildRun) {
    assert_eq!(r.outcome, "client_ok", "the transfer did not complete: {}", r.outcome);
}

/// Leg `leg` is live again within `BACK_MS` of `t_e` at each of `sides` (T1-T3, T7, T8). A side that never
/// saw the leg die is not asked (it never lost the leg); the others must have, and be back in time.
fn assert_back_at(r: &ChildRun, leg: u32, t_e_ms: u64, sides: &[&str]) {
    for side in sides {
        assert_died(r, side, leg);
        let t = ticks(r, side, leg);
        let back = back_at(&t, t_e_ms);
        println!("[BACK] side={side} leg={leg} t_e={t_e_ms} back={back:?} delay={:?}", back.map(|b| b - t_e_ms));
        let back = back.unwrap_or_else(|| panic!("side {side}: leg {leg} never came back after t_e = {t_e_ms} ms"));
        assert!(back - t_e_ms <= BACK_MS, "side {side}: leg {leg} back {} ms after t_e, bound {BACK_MS} ms", back - t_e_ms);
    }
}

/// Both ends (T1, T2, T3, T8).
fn assert_back(r: &ChildRun, leg: u32, t_e_ms: u64) {
    assert_back_at(r, leg, t_e_ms, &["c", "s"]);
}

/// A single-leg outage, 120 s idle timeout at both ends so that the connection outlives the outage.
fn one_leg_outage(dir: &str, port: u16) -> (ChildRun, u64) {
    let mut c = Cell::new(1, port).black(0, dir, T_B, 40.0);
    c.idle_s = Some(120);
    (c.run(), ((T_B + 40.0) * 1000.0) as u64)
}

// ── Harness witnesses (green) ───────────────────────────────────────────────────────────────────────

/// The readout and the seam run: with no blackout nothing dies, no rejoin counter moves, and the
/// `max(n_live, 1)` bind gauge reads 0 on a run that always has a live leg. Also T5 for N = 1, D = 0.
#[test]
fn live_readout_runs_and_a_quiet_row_has_no_death_and_no_attempt() {
    let mut c = Cell::new(1, 47_500);
    c.secs = 30.0;
    let r = c.run();
    assert_complete(&r);
    for side in ["c", "s"] {
        let t = ticks(&r, side, 0);
        // The server's sender loop wakes about once per report tick (2 s) when idle, so its ticks are
        // sparser than the client's 250 ms; a state change always prints at the iteration that makes it.
        let min = if side == "c" { 20 } else { 8 };
        assert!(t.len() > min, "side {side}: only {} [LIVE] ticks", t.len());
        let last = t.last().unwrap();
        assert_eq!((last.u("deaths"), last.u("att"), last.u("nlive0")), (0, 0, 0), "side {side}: {last:?}");
    }
}

/// The time-keyed seam cuts the named direction at the named time: a 10 s client-to-server blackout is
/// in the trace, and only as `drop_black` on `c>s`.
#[test]
fn leg_blackout_seam_cuts_only_its_direction_and_window() {
    let mut c = Cell::new(1, 47_510).black(0, "c2s", T_B, 10.0);
    c.secs = 40.0;
    c.idle_s = Some(120);
    let r = c.run();
    let cut = |dir: &str| {
        r.trace
            .lines()
            .filter(|l| l.contains(&format!(" TX {dir} ")) && l.ends_with("drop_black"))
            .map(|l| l.split(' ').next().unwrap().parse::<u64>().unwrap())
            .collect::<Vec<_>>()
    };
    let c2s = cut("c>s");
    assert!(c2s.len() > 50, "the c2s blackout dropped only {} datagrams", c2s.len());
    // Virtual time is since install; T_B = 20 s, D = 10 s.
    assert!(c2s.iter().all(|&us| (20_000_000..30_001_000).contains(&us)), "a drop outside the window");
    assert!(cut("s>c").is_empty(), "the s2c direction was cut");
}

/// T5, N = 2 and N = 1: an outage below H (D = 3 s) kills nothing and starts no attempt.
#[test]
fn t5_an_outage_below_h_has_no_death_and_no_attempt() {
    for (n, port) in [(1u16, 47_520u16), (2, 47_530)] {
        let r = Cell::new(n, port).black(0, "c2s", T_B, 3.0).run();
        assert_complete(&r);
        for side in ["c", "s"] {
            for leg in 0..n as u32 {
                let last = ticks(&r, side, leg).pop().expect("ticks");
                assert_eq!((last.u("deaths"), last.u("att")), (0, 0), "N={n} side {side} leg {leg}: {last:?}");
            }
        }
    }
}

/// T4's store half (green on main, pins it): at rho = 1 a 20 s client-to-server outage on leg 0 evicts
/// nothing, and the transfer's bytes are exact over leg 1.
#[test]
fn t4_store_half_a_death_evicts_nothing_at_rho_1() {
    let r = Cell::new(2, 47_540).black(0, "c2s", T_B, 20.0).run();
    assert_complete(&r);
    assert_died(&r, "c", 0);
    let last = ticks(&r, "c", 0).pop().unwrap();
    assert_eq!(last.u("evicted_at_death"), 0, "{last:?}");
    let a = r.acct();
    assert!(a.violations().is_empty(), "account: {:?}\n{}", a.violations(), a.0);
    assert_eq!((a.u("E"), a.u("O_strand")), (0, 0), "{}", a.0);
}

// ── Red (the defect: a dead leg is never re-dialled) ────────────────────────────────────────────────

/// T1: N = 1, client-to-server D = 40 s, T_end = 120 s. The design expected this red on main (the leg
/// back only at quinn's next PTO after t_e, about 8 s late). MEASURED in the sim, for D from 30 to 50 s:
/// the leg is back 67 ms (client) and about 20 ms (server) after t_e, because the engine keeps sending
/// on a sole dead leg (nothing else to place on), so the first datagram after t_e is an arrival. Green
/// today; it must stay green once rejoin lands (the bound is the same). T1, T2, T7 and T8 are therefore
/// guards here, not defect tests; the red N = 1 rows are T1b and T11, and the dead-leg rows are N = 2.
#[test]
fn t1_client_to_server_outage_returns_within_the_attempt_bound() {
    let (r, t_e) = one_leg_outage("c2s", 47_550);
    assert_complete(&r);
    assert_back(&r, 0, t_e);
    assert_rtt0_from_the_leg(&r);
}

/// Every leg token of every `[RJ]` line, as key -> value (`leg0=gen:1,deaths:1,...`).
fn rj_tokens(r: &ChildRun) -> Vec<std::collections::BTreeMap<String, u64>> {
    r.log
        .lines()
        .filter(|l| l.starts_with("[RJ] "))
        .flat_map(|l| l.split(' ').filter_map(|t| t.split_once('=')).filter(|(k, _)| k.starts_with("leg")).map(|(_, v)| v.to_string()).collect::<Vec<_>>())
        .map(|v| v.split(',').filter_map(|kv| kv.split_once(':')).map(|(k, n)| (k.to_string(), n.parse().unwrap_or(0))).collect())
        .collect()
}

/// The rejoin handshake took its initial RTT from the leg at both ends (`leg-rejoin-owner-loop.md` §3.9): the
/// dialling end's attempt and the accepting end's candidate each report an rtt0 inside c8 leg 0's RTT range
/// (2 x 2 ms delay plus up to 2 x 6 ms jitter and its queue), never quinn's cold 333 ms, and no clamp bound.
fn assert_rtt0_from_the_leg(r: &ChildRun) {
    let toks = rj_tokens(r);
    type Tok = std::collections::BTreeMap<String, u64>;
    let ends: [(&str, fn(&Tok) -> bool); 2] =
        [("client", |t| t["attempts"] >= 1), ("server", |t| t["attempts"] == 0 && t["incomings"] >= 1)];
    for (end, is_end) in ends {
        let done: Vec<_> = toks.iter().filter(|t| t.get("hs_us").is_some_and(|&u| u > 0) && is_end(t)).collect();
        let last = done.last().unwrap_or_else(|| panic!("no completed rejoin handshake at the {end} in [RJ]: {toks:?}"));
        println!("[RTT0] {end} hs_rtt0={} hs_us={} hs_max_us={}", last["hs_rtt0"], last["hs_us"], last["hs_max_us"]);
        assert!((4_000..=40_000).contains(&last["hs_rtt0"]), "{end}: rtt0 {} us is not leg 0's RTT: {last:?}", last["hs_rtt0"]);
        assert_eq!((last["rtt0_lo"], last["rtt0_hi"], last["rtt0_cold"]), (0, 0, 0), "{end}: the clamp bound: {last:?}");
    }
}

/// T7: as T1, server-to-client.
#[test]
fn t7_server_to_client_outage_returns_within_the_attempt_bound() {
    let (r, t_e) = one_leg_outage("s2c", 47_560);
    assert_complete(&r);
    // The server keeps hearing the client's acks, so only the client must die and come back.
    assert_back_at(&r, 0, t_e, &["c"]);
}

/// One outage is one death at each end that saw it: the dead read the report task takes while the engine's revive
/// for the swap is still pending must not count again (`LegLevel::revive_pending`). The race itself is timing
/// (the report tick against the sender's revive command), so this pins the outcome over a whole outage, not the
/// interleaving; the interleaving is pinned by the `LegLevel` unit test.
#[test]
fn t_one_outage_is_one_death_per_side() {
    let (r, t_e) = one_leg_outage("c2s", 47_830);
    assert_complete(&r);
    assert_back(&r, 0, t_e);
    for side in ["c", "s"] {
        let last = ticks(&r, side, 0).into_iter().last().expect("a [LIVE] line");
        assert_eq!(last.u("deaths"), 1, "side {side}: one outage counted {} deaths:
{:#?}", last.u("deaths"), changes(&r, side));
    }
}

/// The leg's death verdict and its return, in `[LIVE]` ms, at `side`: the first tick with `deaths >= 1` and the
/// first later tick with the leg active again.
fn dwell_ms(r: &ChildRun, side: &str, leg: u32) -> Option<(u64, u64)> {
    let t = ticks(r, side, leg);
    let death = t.iter().find(|l| l.u("deaths") >= 1)?.u("v_ms");
    let back = t.iter().find(|l| l.u("v_ms") > death && l.u("active") == 1)?.u("v_ms");
    Some((death, back))
}

/// The short outage, N = 1, H < D < T_end (D = 12 s, default 30 s T_end), both directions in turn (the VM
/// guard's N = 1 short stage, owner-loop 7.2): the leg that died is back within the bound of t_e and the
/// transfer completes. Nothing in the session ends.
#[test]
fn t_short_outage_at_n1_returns_and_completes() {
    for (dir, port, sides) in [("c2s", 47_800u16, ["s"]), ("s2c", 47_810, ["c"])] {
        let r = Cell::new(1, port).black(0, dir, T_B, 12.0).run();
        println!("[SHORT-N1 {dir}] outcome={} virt_s={:.1}", r.outcome, r.virt_s);
        assert_complete(&r);
        assert_back_at(&r, 0, ((T_B + 12.0) * 1000.0) as u64, &sides);
    }
}

/// The accept-first cell, N = 2, c2s D = 12 s (leg-liveness 8.1, "Return time per side"; paper §5.12 `d_accept`): the
/// server dies first and closes the generation DEAD; the client, which still hears the server's other traffic, reads
/// the close one RTT later and dials at once, so the server's dwell is the rest of the outage plus T_back:
/// d_accept <= max(t_e - t_v, RTT) + T_a + 2 RTT. Before the DEAD close it was H + delta_tick + 2 RTT after the
/// verdict whatever the outage (the client's own verdict came H after the server went silent). Measured on `[LIVE]`
/// ticks (the server's are 2 s apart), so the bound carries one server tick of quantization.
#[test]
fn t_short_outage_at_n2_the_accepting_end_returns_t_back_after_the_restore() {
    let r = Cell::new(2, 47_820).black(0, "c2s", T_B, 12.0).run();
    println!("[SHORT-N2] outcome={} virt_s={:.1}", r.outcome, r.virt_s);
    assert_complete(&r);
    let (s_dead, s_back) = dwell_ms(&r, "s", 0).expect("the server's verdict and return");
    let c = dwell_ms(&r, "c", 0);
    let read = ticks(&r, "c", 0).iter().find(|l| l.0.get("close").is_some_and(|c| c == "DEAD")).map(|l| l.u("v_ms"));
    let t_e = ((T_B + 12.0) * 1000.0) as u64;
    println!("[SHORT-N2] server dead {s_dead} back {s_back} dwell {}; client {c:?}; client read DEAD at {read:?}", s_back - s_dead);
    assert!(read.is_some_and(|v| v >= s_dead && v < t_e), "the client did not read the server's DEAD close between its verdict and the restore: {read:?}");
    let bound = t_e.saturating_sub(s_dead) + BACK_MS + T_A_MS;
    assert!(s_back - s_dead <= bound, "the server's dwell {} ms is above the rest of the outage + T_back + one tick ({bound} ms)", s_back - s_dead);
}

/// T8: as T1, two-way.
#[test]
fn t8_two_way_outage_returns_within_the_attempt_bound() {
    let (r, t_e) = one_leg_outage("both", 47_570);
    assert_complete(&r);
    assert_back(&r, 0, t_e);
}

/// The engine's exit flushes the close (`end_all`, up to `END_FLUSH_CAP` = 3 s) before the harness reads the end.
const END_FLUSH_MS: u64 = 3_000;

/// T1b: the same with the default T_end (30 s): the client ends cleanly, with the reason "no arrival
/// for T_end", within one report tick after its last arrival + T_end. Red on main: it ends with
/// "peer lost" when quinn closes the connection.
#[test]
fn t1b_default_t_end_ends_the_client_cleanly() {
    let r = Cell::new(1, 47_580).black(0, "c2s", T_B, 40.0).run();
    assert!(r.outcome.contains("no_arrival_for_T_end"), "outcome: {}", r.outcome);
    // The client's last arrival: the newest tick's `v_ms - age_ms`.
    let t = ticks(&r, "c", 0);
    let last_arrival = t.iter().map(|l| l.u("v_ms").saturating_sub(l.u("age_ms"))).max().expect("ticks");
    let ended = (r.virt_s * 1000.0) as u64;
    assert!(ended <= last_arrival + 30_000 + T_A_MS + END_FLUSH_MS + 250, "ended at {ended} ms, last arrival {last_arrival} ms");
    assert!(ended >= last_arrival + 30_000, "ended before T_end: {ended} ms, last arrival {last_arrival} ms");
    assert_eq!(t.last().unwrap().u("att"), t.iter().map(|l| l.u("att")).max().unwrap(), "an attempt started after the end");
}

/// T2: as T1 with the default T_end (D = 27 s leaves the client 3 s from its own idle close). Green
/// today for the reason given at T1.
#[test]
fn t2_late_pto_returns_within_the_attempt_bound() {
    let r = Cell::new(1, 47_590).black(0, "c2s", T_B, 27.0).run();
    assert_complete(&r);
    assert_back(&r, 0, ((T_B + 27.0) * 1000.0) as u64);
}

/// T3: N = 2, client-to-server D = 40 s on leg 0, default T_end: leg 0 is back within the bound, the
/// store cap returns to its pre-outage value one tick later, and leg 1 carries the transfer.
#[test]
fn t3_two_legs_leg_0_returns_and_the_cap_recovers() {
    let r = Cell::new(2, 47_600).black(0, "c2s", T_B, 40.0).run();
    assert_complete(&r);
    let t_e = ((T_B + 40.0) * 1000.0) as u64;
    assert_back(&r, 0, t_e);
    let caps = cap_series(&r);
    let pre: Vec<u64> = caps.iter().filter(|(v, _)| (T_B as u64 * 1000 - 5_000..T_B as u64 * 1000).contains(v)).map(|(_, c)| *c).collect();
    assert!(!pre.is_empty(), "no [DIAG] tick before the outage");
    let pre_cap = pre.iter().sum::<u64>() / pre.len() as u64;
    let back = back_at(&ticks(&r, "c", 0), t_e).unwrap();
    let after = caps.iter().find(|(v, _)| *v >= back + 250).map(|(_, c)| *c).expect("a [DIAG] tick after the return");
    assert!(after as f64 >= 0.9 * pre_cap as f64, "the cap one tick after the return is {after}, before the outage {pre_cap}");
}

/// The `[ETA] site=sender` stalled-leg gauge of the newest line: (`stall=` share, `stall_mean_us=`), `None` on a
/// build without the term.
fn stall_gauge(r: &ChildRun) -> Option<(f64, f64)> {
    let l = r.log.lines().filter(|l| l.starts_with("[ETA] site=sender")).last()?;
    let f = |k: &str| l.split(' ').find_map(|t| t.strip_prefix(k)).and_then(|v| v.parse::<f64>().ok());
    Some((f("stall=")?, f("stall_mean_us=")?))
}

/// place-defect-auto-leg-dark: with two legs, leg 0 (the fast leg, which carries nearly all of a 6 Mbit/s load) is
/// cut client-to-server at T_B for 12 s. Leg 1 (20 Mbit/s) can carry the load, so goodput must stay at or above half
/// the reachable rate, min(pre-outage rate, leg 1's rate), from within `DARK_BOUND_S` of the outage on (paper §5.7,
/// the stalled-leg term: the dark leg leaves the price about tau_0 + (E_1 - E_0) after its first unconfirmed charge).
/// On main the dark leg kept its frozen, cheapest price until the dialler's death verdict and the tail sweep's drain:
/// 12.0-14.5 s at seeds 301-303 (13.5 s at seed 301 with this D, the whole outage and 1.5 s after it). Run at the Auto
/// point (seeds 301-303), at the Bulk point, and off-preset under the Auto hint (`RWM_DELTA` 0.51 and 5), so the
/// rule is shown acting across the dial and not at one preset. The Realtime hint is not a witness: its duplicate send
/// (`rate-hint-dup-send`) already puts a copy of every source on the second leg.
const DARK_BOUND_S: f64 = 1.0;

#[test]
fn t_dark_leg_at_two_paths_fails_over_within_the_bound() {
    let cells: [(&str, &'static str, u64, Option<&str>, u16); 6] = [
        ("auto/s301", "auto", 301, None, 47_960),
        ("auto/s302", "auto", 302, None, 47_961),
        ("auto/s303", "auto", 303, None, 47_962),
        ("bulk/s301", "bulk", 301, None, 47_963),
        ("auto-d0.51/s301", "auto", 301, Some("0.51"), 47_964),
        ("auto-d5/s301", "auto", 301, Some("5"), 47_965),
    ];
    let d = 12.0;
    for (name, hint, seed, delta, port) in cells {
        let mut c = Cell::new(2, port).black(0, "c2s", T_B, d);
        c.hint = hint;
        c.reliable = true;
        c.seed = Some(seed);
        c.secs = 45.0;
        if let Some(v) = delta {
            c = c.env("RWM_DELTA", v);
        }
        let r = c.run();
        assert_complete(&r);
        // The outage executed: the seam dropped leg 0's client-to-server datagrams.
        let dropped = r.trace.lines().filter(|l| l.contains(" TX c>s ") && l.ends_with("drop_black")).count();
        assert!(dropped > 0, "{name}: the blackout dropped nothing");
        let (t, thr) = recovery_s(&r, T_B, T_B, leg_sym_rate(LEG1));
        let gauge = stall_gauge(&r);
        println!("[DARK] {name}: recovery {t:.2} s (threshold {thr:.0} sym/s), dropped {dropped}, stall gauge {gauge:?}");
        assert!(t <= DARK_BOUND_S, "{name}: goodput below half the reachable rate until {t:.2} s after the outage, bound {DARK_BOUND_S} s");
        // The mechanism executed: the stalled-leg term priced the dark leg.
        let (share, _) = gauge.unwrap_or_else(|| panic!("{name}: no stalled-leg gauge on [ETA]"));
        assert!(share > 0.0, "{name}: the stalled-leg term never bound");
    }
}

/// The cumulative coded (repair) symbols the client has sent at the newest `[DIAG]` line at or before `t_s`
/// (virtual s since the engine started): the second field of `cum=<source>/<coded>/<acked>`.
fn coded_symbols(r: &ChildRun, t_s: f64) -> u64 {
    let mut y = 0;
    for l in r.log.lines().filter(|l| l.starts_with("[DIAG] t=")) {
        let t: f64 = l["[DIAG] t=".len()..].split('s').next().and_then(|v| v.parse().ok()).unwrap_or(f64::MAX);
        if t > t_s {
            break;
        }
        if let Some(c) = l.split(" cum=").nth(1).and_then(|v| v.split(' ').next()).and_then(|v| v.split('/').nth(1)).and_then(|v| v.parse().ok()) {
            y = c;
        }
    }
    y
}

/// The repair witness: coded symbols sent between 2 s after the client's own death verdict on leg 0 and 2 s
/// before the outage ends, so the window holds no pre-death or post-return slot. At T3 (N = 2) the leg is dead
/// for the whole window, so every symbol in it left on leg 1; at T7 (N = 1) they left on the half-dead leg.
fn assert_repair_flows_while_dead(r: &ChildRun, tag: &str) {
    let death_ms = ticks(r, "c", 0).iter().find(|l| l.u("deaths") >= 1).map(|l| l.u("v_ms")).expect("a client death");
    let (from, to) = (death_ms as f64 / 1000.0 + 2.0, T_B + 38.0);
    assert!(from < to, "{tag}: no window after the death ({from} s >= {to} s)");
    let (start, end) = (coded_symbols(r, from), coded_symbols(r, to));
    println!("[{tag}] coded symbols {start} -> {end} over {from:.1}..{to:.1} s (dead leg 0)");
    assert!(end > start, "{tag}: no repair slots were sent while leg 0 was dead: {start} -> {end}");
}

/// T3 at Realtime (rho = 0.99, not reliable; the off-Bulk stage CLAUDE.md asks for: no engine merge on a Bulk-only
/// guard), 2 % loss per leg so that repair slots flow: leg 0 is back within the bound after the 40 s
/// client-to-server outage, and the witness that the repair path EXECUTED during the outage (coded symbols were sent
/// between its start and its end, with a leg dead). Completion is not asserted: a lost tail at rho < 1 stalls
/// the frontier on main already (`rec-evict-blocker-unresolved`); the outcome is printed.
#[test]
fn t3_at_realtime_leg_0_returns_and_repair_slots_flow_meanwhile() {
    let mut c = Cell::new(2, 47_700).black(0, "c2s", T_B, 40.0);
    c.hint = "realtime";
    c.reliable = false;
    c.leg_loss = 0.02;
    c.idle_s = Some(120);
    let r = c.run();
    println!("[T3-RT] outcome={} virt_s={:.1}", r.outcome, r.virt_s);
    assert_back(&r, 0, ((T_B + 40.0) * 1000.0) as u64);
    assert_repair_flows_while_dead(&r, "T3-RT");
    // The stalled-leg term acts at Realtime through the stamp seat (`stamp_placement_eta`), not `place_costs`:
    // the gauge prints a number and it bound while leg 0 was dark.
    let (share, _) = stall_gauge(&r).expect("T3-RT: the stall gauge printed `-` at Realtime");
    assert!(share > 0.0, "T3-RT: the stalled-leg term never bound at Realtime");
    // And `place_costs` never ran there (`w_calls` counts its calls): the stamp is the only caller.
    let eta = r.log.lines().filter(|l| l.starts_with("[ETA] site=sender")).last().unwrap();
    assert!(eta.contains(" w_calls=0 "), "T3-RT: place_costs ran at Realtime: {eta}");
}

/// T7 at Realtime, N = 1, 2 % loss: the server-to-client outage returns within the bound (completion not asserted,
/// as at T3).
#[test]
fn t7_at_realtime_server_to_client_outage_returns_within_the_attempt_bound() {
    let mut c = Cell::new(1, 47_710).black(0, "s2c", T_B, 40.0);
    c.idle_s = Some(120);
    c.hint = "realtime";
    c.reliable = false;
    c.leg_loss = 0.02;
    let r = c.run();
    println!("[T7-RT] outcome={} virt_s={:.1}", r.outcome, r.virt_s);
    assert_back_at(&r, 0, ((T_B + 40.0) * 1000.0) as u64, &["c"]);
    // Measured (m1, 2026-12-03): while the sole leg is half dead the sender gets no acks, its window is full and
    // no coded symbol leaves (5040 -> 5040 over 28..58 s), so a witness "during the outage" would be vacuous
    // here. The repair path's witness at N = 1 is that it runs again once the leg is back.
    let t_e = T_B + 40.0;
    let (start, end) = (coded_symbols(&r, t_e + 3.0), coded_symbols(&r, t_e + 30.0));
    println!("[T7-RT] coded symbols {start} -> {end} over {:.0}..{:.0} s (after the return)", t_e + 3.0, t_e + 30.0);
    assert!(end > start, "T7-RT: no repair slots after the leg came back: {start} -> {end}");
}

/// The client's store cap per tick: the `win=<len>/<cap>` of each client `[DIAG]` line, stamped with the
/// `v_ms` of the client `[LIVE]` tick printed just before it (the same report pass).
fn cap_series(r: &ChildRun) -> Vec<(u64, u64)> {
    let mut v_ms = None;
    let mut out = vec![];
    for l in r.log.lines() {
        if let Some(rest) = l.strip_prefix("[LIVE] side=c ") {
            v_ms = rest.split(' ').find_map(|t| t.strip_prefix("v_ms=")).and_then(|v| v.parse().ok());
        } else if l.starts_with("[DIAG] ") {
            let cap = l.split(' ').find_map(|t| t.strip_prefix("win=")).and_then(|w| w.split('/').nth(1)).and_then(|c| c.parse().ok());
            if let (Some(v), Some(c)) = (v_ms, cap) {
                out.push((v, c));
            }
        }
    }
    out
}

/// The datagrams a dead attempt sends before its release at T_a (paper §5.12 B_dead): its Initial, two probes per
/// PTO round j at PTO₀·(2^j − 1) < T_a with PTO₀ = 3·rtt0, and the padded close-only Initial at its release.
fn dead_attempt_dgrams(rtt0_us: u64) -> u64 {
    let (pto0, t_a) = (3 * rtt0_us, T_A_MS * 1000);
    let rounds = (1..).take_while(|j| pto0 * ((1u64 << j) - 1) < t_a).count() as u64;
    2 + 2 * rounds
}

/// The dialling end's last `[RJ]` token for leg 0 (the one with attempts).
fn client_rj(r: &ChildRun) -> std::collections::BTreeMap<String, u64> {
    rj_tokens(r).into_iter().filter(|t| t.get("attempts").is_some_and(|&a| a >= 1)).last().expect("no [RJ] token with attempts")
}

/// T4's attempt half: attempts on leg 0 are at most ceil((t_e - t_dead)/T_a) + 1, none on leg 1, and the
/// client's handshake bytes (`[RJ]` `hs_tx`) stay within B_dead's datagrams per attempt at the leg's rtt0 (each at
/// most the 1 350 B MTU floor) plus one completed handshake. t_dead is the client's first reason to attempt: its own
/// verdict, or the server's DEAD close when that came first (paper §5.12; in this c2s cell it does, one RTT after the
/// server's verdict and H before the client's own).
#[test]
fn t4_attempt_half_attempts_and_bytes_are_bounded() {
    let r = Cell::new(2, 47_610).black(0, "c2s", T_B, 20.0).run();
    assert_complete(&r);
    assert_died(&r, "c", 0);
    let t0 = ticks(&r, "c", 0);
    let death_ms = t0
        .iter()
        .find(|l| l.u("deaths") >= 1 || l.0.get("close").is_some_and(|c| c == "DEAD"))
        .map(|l| l.u("v_ms"))
        .unwrap();
    let t_e = ((T_B + 20.0) * 1000.0) as u64;
    let last = t0.last().unwrap();
    let max_att = (t_e.saturating_sub(death_ms)).div_ceil(T_A_MS) + 1;
    assert!(last.u("att") >= 1, "no attempt on the dead leg: {last:?}");
    assert!(last.u("att") <= max_att, "{} attempts, bound {max_att}", last.u("att"));
    assert_eq!(ticks(&r, "c", 1).last().unwrap().u("att"), 0, "attempts on the live leg");
    let k = client_rj(&r);
    let d = dead_attempt_dgrams(k["hs_rtt0"]);
    let hs_tx = k.get("hs_tx").copied().unwrap_or(0);
    let bound = k["attempts"] * d * 1_350 + 6_000;
    println!("[T4] attempts={} hs_rtt0={} d={d} hs_tx={hs_tx} bound={bound}", k["attempts"], k["hs_rtt0"]);
    assert!(hs_tx >= 1_200, "no handshake byte counted for {} attempts: {k:?}", k["attempts"]);
    assert!(hs_tx <= bound, "client handshake bytes {hs_tx} > {bound}: {k:?}");
}

/// T9: leg 0's RTT is 2.5 s (above T_a) from the outage's end: every attempt is abandoned with nothing
/// heard, one pending at a time, and the session lives on leg 1. B_dead, both ways: every released attempt sent
/// its `dead_attempt_dgrams` padded datagrams (≥ 1 200 B each), the pending one at most as many (≤ 1 350 B each).
#[test]
fn t9_rtt_above_the_attempt_period_keeps_the_leg_dead() {
    let r = Cell::new(2, 47_620).black(0, "c2s", T_B, 40.0).env("SIM_DELAY0", format!("{};1250", T_B + 40.0)).run();
    assert_complete(&r);
    assert_died(&r, "c", 0);
    let last = ticks(&r, "c", 0).pop().unwrap();
    assert!(last.u("att") >= 2, "{last:?}");
    assert_eq!(last.u("completed"), 0, "{last:?}");
    assert!(last.u("abandoned") + 1 >= last.u("att"), "more than one attempt pending: {last:?}");
    assert_eq!(last.u("revivals"), 0, "{last:?}");
    let k = client_rj(&r);
    let d = dead_attempt_dgrams(k["hs_rtt0"]);
    let hs_tx = k.get("hs_tx").copied().unwrap_or(0);
    let (lo, hi) = (k["abandoned"] * d * 1_200, k["attempts"] * d * 1_350);
    println!("[T9] attempts={} abandoned={} hs_rtt0={} d={d} hs_tx={hs_tx} per_attempt={:.2} dgrams of 1200 B", k["attempts"], k["abandoned"], k["hs_rtt0"], hs_tx as f64 / 1_200.0 / k["attempts"].max(1) as f64);
    assert!(hs_tx >= lo && hs_tx <= hi, "client handshake bytes {hs_tx} outside B_dead's [{lo}, {hi}]: {k:?}");
}

/// T10 (the stranger holds another key; the wrong and replayed proofs are the unit and loopback tests of the server decision): a second client dials
/// leg 0's endpoint mid-transfer. It is refused (REFUSED close, counted at the server), and leg 0's
/// connection and liveness are unchanged.
#[test]
fn t10_a_stranger_mid_transfer_is_refused_and_the_leg_is_untouched() {
    let r = Cell::new(2, 47_630).env("SIM_STRANGER", 40).env("SIM_LINGER_S", 40).run();
    assert_complete(&r);
    let s = r.strangers();
    assert!(s.len() == 1 && s[0].0 && s[0].1.starts_with("err:"), "the stranger must end with an error: {s:?}");
    // Read while the transfer runs: after the client's normal end the server still marks its legs dead until
    // SESSION_END is read (T11).
    let end_ms = (r.virt_s * 1000.0) as u64;
    let at_end = |leg| ticks(&r, "s", leg).into_iter().filter(|l| l.u("v_ms") <= end_ms).last().unwrap();
    let (l0, l1) = (at_end(0), at_end(1));
    assert!(l0.u("refused") + l1.u("refused") >= 1, "no refusal counted at the server: {l0:?} {l1:?} stranger={s:?}\n{:#?}", changes(&r, "s"));
    assert_eq!(l0.u("deaths") + l1.u("deaths"), 0, "the stranger disturbed a leg: {l0:?} {l1:?}");
}

/// T11, N = 1: the transfer ends normally. The client ends at the SESSION_END close, the server ends every
/// leg with no death and no attempt, and stays up. Red on main: the server's leg dies (H) after the client
/// closes with code 0.
#[test]
fn t11_a_normal_end_is_not_a_death_at_the_server() {
    let mut c = Cell::new(1, 47_640);
    c.secs = 20.0;
    let r = c.env("SIM_LINGER_S", 20).run();
    assert_complete(&r);
    let last = ticks(&r, "s", 0).pop().unwrap();
    assert!(last.u("v_ms") as f64 / 1000.0 > r.virt_s, "the server's readout did not outlast the client: {last:?}");
    assert_eq!((last.u("deaths"), last.u("att")), (0, 0), "{last:?}");
}

/// T13: the client is torn down mid-transfer; a stranger (another key) dials 5 s later and another at the
/// killed client's last arrival + T_end + 2 s. Both are refused and exit: with its client gone the server's
/// session still cannot be taken without the key (ADR-0088; a key holder's restart is `rel_*` below), and
/// nothing re-dials on a fresh client's behalf.
#[test]
fn t13_a_stranger_cannot_take_an_abandoned_session() {
    let r = Cell::new(1, 47_650)
        .env("SIM_KILL_CLIENT_S", 40)
        .env("SIM_STRANGER", "45;75")
        .env("SIM_LINGER_S", 60)
        .run();
    let s = r.strangers();
    assert!(s.len() == 2 && s.iter().all(|(done, o)| *done && o.starts_with("err:")), "both strangers must be refused and exit: {s:?}");
    let srv = ticks(&r, "s", 0).pop().unwrap();
    assert!(srv.u("refused") >= 2, "{srv:?}\n{:#?}", changes(&r, "s"));
    assert_eq!(srv.u("att"), 0, "the server dialled: {srv:?}");
}

/// T14, N = 1: a server-to-client outage of 9 s on leg 0 ends after the client's death and before the
/// server's. The server swaps onto a leg its engine still holds live (`swap_live` = 1), and the client's
/// death ends on a new generation. The swap's books: `in_flight` back in its pre-outage range at the end, the
/// hand-off gate's balance (handed = transmitted + discarded + what quinn holds) never negative and its counters
/// monotone across the swap, and the old generation's unread datagrams counted (`drained`), none lost silently.
#[test]
fn t14_an_outage_that_ends_between_the_two_deaths_swaps_onto_a_live_leg() {
    let mut c = Cell::new(1, 47_660).black(0, "s2c", T_B, 9.0);
    c.idle_s = Some(120);
    let r = c.run();
    assert_complete(&r);
    assert_died(&r, "c", 0);
    let s = ticks(&r, "s", 0).pop().unwrap();
    assert_eq!(s.u("swap_live"), 1, "{s:?}");
    let c = ticks(&r, "c", 0).pop().unwrap();
    assert!(c.u("gen") >= 1, "the client's death did not end on a new generation: {c:?}");
    for side in ["s", "c"] {
        let t = ticks(&r, side, 0);
        let t_b_ms = (T_B * 1000.0) as u64;
        // In flight: the pre-outage range (the last 5 s before the blackout) bounds the final reading.
        let pre = t.iter().filter(|l| l.u("v_ms") < t_b_ms && l.u("v_ms") + 5_000 >= t_b_ms).map(|l| l.u("infl")).max().unwrap_or(0);
        let last = t.last().unwrap();
        assert!(last.u("infl") <= 2 * pre.max(8), "{side}: in_flight {} after the swap, {pre} before the outage", last.u("infl"));
        // The hand-off gate's balance and its monotone counters across the swap.
        let (mut h0, mut x0) = (0, 0);
        for l in t.iter().filter(|l| l.u("g_on") == 1) {
            let (h, x, d) = (l.u("g_handed"), l.u("g_tx"), l.u("g_disc"));
            assert!(h >= x + d, "{side}: gate balance negative at {}ms: handed {h} < tx {x} + discards {d}", l.u("v_ms"));
            assert!(h >= h0 && x >= x0, "{side}: a gate counter fell at {}ms (handed {h0}->{h}, tx {x0}->{x})", l.u("v_ms"));
            (h0, x0) = (h, x);
        }
    }
    // The old generation's received-unread datagrams: drained into the batches, none dropped uncounted.
    let (drained, dropped) = (s.u("drained"), s.u("unread_dropped"));
    assert_eq!(dropped, 0, "datagrams of the replaced generation were dropped: drained {drained}, dropped {dropped}");
    println!("[T14] server drained={drained} unread_dropped={dropped}");
}

/// C1 (sim half, a guard): with the hand-off gate on, a lost generation moves the republish-wake counter by at
/// most one until the swap or the end. Quinn never drains a lost connection's datagram queue, so the owner's
/// "handed exceeds transmitted" rule used to stay true and its timer re-armed every `VIEW_REFRESH` (about 1000
/// wakes/s per lost leg). The sim cannot make it red: its gate hands only what quinn sends at once, so the queue
/// is empty at every loss (`unsent=0` below, measured also at 90 Mbit/s); the red witness is the loopback test
/// `a_lost_generation_with_queued_datagrams_stops_the_republish_timer`. This row pins the wiring through the
/// whole engine: a 14 s client-to-server outage at a 10 s idle timeout loses both ends' generation, and the
/// counter stays flat meanwhile.
#[test]
fn c1_a_lost_generation_stops_republishing_until_the_swap() {
    let mut c = Cell::new(1, 47_670).black(0, "c2s", T_B, 14.0);
    c.idle_s = Some(10);
    let r = c.run();
    let mut judged = 0;
    for side in ["c", "s"] {
        let t = ticks(&r, side, 0);
        // The ticks of the first lost generation: `close` set and `gen` as at the first such tick.
        let Some(g0) = t.iter().find(|l| l.0.get("close").is_some_and(|c| c != "none")).map(|l| l.u("gen")) else { continue };
        let lost: Vec<&Live> = t.iter().filter(|l| l.u("gen") == g0 && l.0.get("close").is_some_and(|c| c != "none") && l.u("g_on") == 1).collect();
        // Judged on at least 1 s of lost ticks (the server ticks every 2 s). The row has no swap: the client ends
        // at T_end (10 s after its last arrival, the 34 s tick). The server's fourth lost tick (36 s) came only from
        // the end flush waiting out the pending attempt's closing period, 3·PTO at quinn's cold rtt0 (about 3 s,
        // capped by END_FLUSH_CAP); with the leg's rtt0 (`leg-rejoin-owner-loop.md` §3.9) that period is about
        // 0.1 s, the process exits at 34 s, and the server holds 3 lost ticks (30-34 s).
        let (Some(&first), Some(&last)) = (lost.first(), lost.last()) else { continue };
        if last.u("v_ms") - first.u("v_ms") < 1_000 {
            continue;
        }
        let moved = last.u("g_wakes") - first.u("g_wakes");
        let unsent = last.u("g_handed").saturating_sub(last.u("g_tx") + last.u("g_disc"));
        println!("[C1] side={side} gen={g0} lost ticks={} span_ms={} wakes={moved} unsent={unsent}", lost.len(), last.u("v_ms") - first.u("v_ms"));
        assert!(moved <= 1, "{side}: the republish timer woke {moved} times over a lost generation ({} ms, {unsent} unsent)", last.u("v_ms") - first.u("v_ms"));
        judged += 1;
    }
    // Rule 1: the lost state ran: at least one end held a lost generation for >= 1 s of ticks.
    assert!(judged >= 1, "no end held a lost generation: the outage did not execute as designed (changes: {:?})", changes(&r, "c"));
}

/// O1s c2s's blackout length, s. D must exceed H (the server's death verdict comes at t_b + 6.04 s) and leave the
/// client's last arrival (t_b + 4.04 s, when the paused server goes quiet) younger than H at the first
/// post-outage arrival (age = D - 4.04 s). D = 8 splits the two margins evenly (about 1.96 s each; no D gives
/// both 2 s); D = 12 = 2H sat on a knife edge where the controller decided whether the client died, D = 10
/// already failed at seed 302 under bbr_rs. Sweep: D 7, 8, 9 pass under the default, bbr_rs and bbr_rs + gate
/// at seed 301, D = 8 also at seeds 302 and 303.
const O1S_D: f64 = 8.0;

/// The return readout per registered VM-guard cell (rejoin registration, return basis): which ends die and which
/// swap. O1s c2s swaps at both ends (the server dies once and closes DEAD, paper §5.12; the client dials on the close
/// and never reaches its own verdict; before the DEAD close the server flipped back by revival with no swap); O1s s2c swaps
/// at both ends (the client dies once; the server swaps and may die once, registration 2 §6.4); O2s and O2 swap at both
/// ends with one death each; leg 1 is untouched in every N = 2 cell. The VM reads the same facts from [DIAG] np_act and
/// [RJ] deaths/gen/swaps.
///
/// O1s s2c's server end: during an s2c blackout the client gets no ACKs, so its old connection carries c>s datagrams
/// only until its congestion window is full and then only PTO probes at doubling gaps; the server's liveness evidence
/// ends there. Whether its verdict (H after the last evidence) falls before the client's swap lands depends on the held
/// window at the onset: at quinn's 200-packet initial window the 2*W_init pin (ledger K17, about 479 kB) took about
/// 9 s to fill with tail sweeps and kept the server alive past t_e; at the model's window (about 38 kB) the verdict
/// falls about onset + 11.7 s, so at D = 12 the server dies in some onset phases and not others (sim sweep: 8 of 12,
/// 34 ms to 1.04 s after t_e, always followed by the swap). Either side of that edge is a correct build, so the clause
/// is the registered one:
/// deaths <= 1, generation 1, and a server that died is back within `BACK_MS` + `T_A_MS` of t_e (its ticks are 2 s
/// apart when idle), as at O1s c2s.
#[test]
fn t_return_readout_basis_per_registered_cell() {
    // (name, paths, hint, dir, D, port, [(side, leg, deaths min, deaths max, gen)])
    type Want = (&'static str, u32, u64, u64, u64);
    let cells: [(&str, u16, &str, &str, f64, u16, Vec<Want>); 4] = [
        ("O1s-c2s", 1, "auto", "c2s", O1S_D, 47_900, vec![("s", 0, 1, 1, 1), ("c", 0, 0, 0, 1)]),
        ("O1s-s2c", 1, "auto", "s2c", 12.0, 47_910, vec![("c", 0, 1, 1, 1), ("s", 0, 0, 1, 1)]),
        ("O2s", 2, "realtime", "c2s", 12.0, 47_920, vec![("c", 0, 1, 1, 1), ("s", 0, 1, 1, 1), ("c", 1, 0, 0, 0), ("s", 1, 0, 0, 0)]),
        ("O2", 2, "realtime", "c2s", 40.0, 47_930, vec![("c", 0, 1, 1, 1), ("s", 0, 1, 1, 1), ("c", 1, 0, 0, 0), ("s", 1, 0, 0, 0)]),
    ];
    for (name, paths, hint, dir, d, port, want) in cells {
        let mut c = Cell::new(paths, port).black(0, dir, T_B, d);
        c.hint = hint;
        c.reliable = true;
        c.idle_s = if d > 30.0 { Some(120) } else { None };
        let r = c.run();
        assert_complete(&r);
        let t_e_ms = ((T_B + d) * 1000.0) as u64;
        for (side, leg, lo, hi, gen) in want {
            let t = ticks(&r, side, leg);
            let last = t.last().unwrap_or_else(|| panic!("{name}: no [LIVE] line at {side} leg {leg}"));
            let deaths = last.u("deaths");
            println!("[READOUT] {name} side={side} leg={leg} deaths={deaths} gen={} swap_live={}", last.u("gen"), last.u("swap_live"));
            assert!((lo..=hi).contains(&deaths), "{name}: side {side} leg {leg} deaths {deaths}, registered {lo}..={hi}");
            assert_eq!(last.u("gen"), gen, "{name}: side {side} leg {leg} gen");
            // A death the clause allows but does not require must come back (registration 2 §6.4's per-end return rule).
            if lo < hi && deaths >= 1 {
                let back = back_at(&t, t_e_ms).unwrap_or_else(|| panic!("{name}: side {side} leg {leg} died and never came back"));
                println!("[READOUT] {name} side={side} leg={leg} back {} ms after t_e", back as i64 - t_e_ms as i64);
                assert!(back <= t_e_ms + BACK_MS + T_A_MS, "{name}: side {side} leg {leg} back {} ms after t_e, bound {} ms", back as i64 - t_e_ms as i64, BACK_MS + T_A_MS);
            }
        }
    }
}

/// O1s c2s on the default machine (the legacy and gate-off variants are gone with the BL machine): the server dies once, before the outage ends, and closes the
/// generation DEAD (paper §5.12); the client reads the close before the restore, dials, and both ends return on
/// generation 1 within `BACK_MS` of the outage end; the client's own verdict never comes (H after the close, past the
/// swap). Before the DEAD close the server returned by revival on generation 0 and the client never learnt of its
/// death (the extra H, `rec-liveness-oneway-gap`). Seeds 301-303.
#[test]
fn t_o1s_c2s_return_on_the_default_machine() {
    let t_e_ms = ((T_B + O1S_D) * 1000.0) as u64;
    for seed in 301..=303u64 {
        let name = format!("default/seed{seed}");
        // Ports 48_220..: the slots after the removed legacy and gate-off variants.
        let mut c = Cell::new(1, 48_220 + (seed - 301) as u16).black(0, "c2s", T_B, O1S_D);
        c.hint = "auto";
        c.seed = Some(seed);
        let r = c.run();
        assert_complete(&r);
        for (side, deaths, gen) in [("s", 1, 1), ("c", 0, 1)] {
            let t = ticks(&r, side, 0);
            let last = t.last().unwrap_or_else(|| panic!("{name}: no [LIVE] line at {side}"));
            assert_eq!((last.u("deaths"), last.u("gen"), last.u("swap_live")), (deaths, gen, 0), "{name}: side {side} (deaths, gen, swap_live)");
        }
        // The server's death verdict falls before the outage ends; the client reads its DEAD close before the
        // restore; the server is back within the bound.
        let s = ticks(&r, "s", 0);
        let died = s.iter().find(|l| l.u("deaths") >= 1).map(|l| l.u("v_ms")).expect("server never died");
        assert!(died + 1_000 < t_e_ms, "{name}: server death at {died} ms is too close to the outage end {t_e_ms} ms");
        let read = ticks(&r, "c", 0).iter().find(|l| l.0.get("close").is_some_and(|c| c == "DEAD")).map(|l| l.u("v_ms"));
        assert!(read.is_some_and(|v| v < t_e_ms), "{name}: the client did not read the server's DEAD close before the restore ({read:?})");
        let back = back_at(&s, died).unwrap_or_else(|| panic!("{name}: server never back"));
        // The client never dies here (it dials on the close), so its return is the swap: the first tick on generation 1.
        let c_back = ticks(&r, "c", 0).iter().find(|l| l.u("v_ms") >= t_e_ms && l.u("gen") >= 1).map(|l| l.u("v_ms") - t_e_ms);
        println!("[O1S] {name}: server died at {died} ms, client read DEAD at {read:?} ms, server back {} ms after t_e, client {c_back:?}", back as i64 - t_e_ms as i64);
        // The client's 250 ms ticks read T_back; the server's ticks are 2 s apart when idle (one tick of quantization).
        assert!(c_back.is_some_and(|b| b <= BACK_MS), "{name}: client back {c_back:?} ms after the outage end, bound {BACK_MS} ms");
        assert!(back <= t_e_ms + BACK_MS + T_A_MS, "{name}: server back {} ms after the outage end, bound {} ms", back as i64 - t_e_ms as i64, BACK_MS + T_A_MS);
    }
}

/// O1s c2s (D = 8 s) over the outage's onset phase against the server's 2 s report tick (the death check runs
/// in that task, so the server's death-to-t_e margin is anywhere in (0, 2] s; the earlier "1.96 s" was one
/// phase): T_B 20.0 .. 21.75 in 0.25 s steps, seed 301, the default machine. Every phase completes, the server
/// dies once before t_e and closes the generation DEAD (paper §5.12), the client reads the close before t_e, never
/// reaches its own verdict, and both ends return on generation 1 (`swap_live` counts swaps onto a still-live leg,
/// T14's case, and is 0 here), the client within `BACK_MS` of t_e and the server within one of its 2 s ticks more.
/// Prints per phase the server's margin (t_e - its death tick, ms) and the client's (t_e - its read of the close, ms).
#[test]
fn t_o1s_c2s_onset_phase_sweep_keeps_both_margins() {
    let (mut srv_m, mut cli_m) = (Vec::new(), Vec::new());
    for i in 0..8u16 {
        let t_b = T_B + 0.25 * i as f64;
        let t_e_ms = ((t_b + O1S_D) * 1000.0).round() as u64;
        let mut c = Cell::new(1, 48_300 + i).black(0, "c2s", t_b, O1S_D);
        c.hint = "auto";
        c.seed = Some(301);
        let r = c.run();
        let name = format!("T_B={t_b}");
        assert_complete(&r);
        for (side, deaths, gen) in [("s", 1, 1), ("c", 0, 1)] {
            let last = ticks(&r, side, 0).into_iter().last().unwrap_or_else(|| panic!("{name}: no [LIVE] line at {side}"));
            assert_eq!((last.u("deaths"), last.u("gen"), last.u("swap_live")), (deaths, gen, 0), "{name}: side {side} (deaths, gen, swap_live)");
        }
        let s = ticks(&r, "s", 0);
        let died = s.iter().find(|l| l.u("deaths") >= 1).map(|l| l.u("v_ms")).expect("server never died");
        let back = back_at(&s, died).unwrap_or_else(|| panic!("{name}: server never back"));
        let read = ticks(&r, "c", 0).iter().find(|l| l.0.get("close").is_some_and(|c| c == "DEAD")).map_or(u64::MAX, |l| l.u("v_ms"));
        let (sm, cm) = (t_e_ms as i64 - died as i64, t_e_ms as i64 - read as i64);
        // The client never dies here (it dials on the close), so its return is the swap: the first tick on generation 1.
        let c_back = ticks(&r, "c", 0).iter().find(|l| l.u("v_ms") >= t_e_ms && l.u("gen") >= 1).map(|l| l.u("v_ms") - t_e_ms);
        println!("[O1S-SWEEP] {name}: server died {died} ms, t_e {t_e_ms} ms, server margin {sm} ms, client read DEAD {cm} ms before t_e, server back {} ms after t_e, client {c_back:?}", back as i64 - t_e_ms as i64);
        assert!(sm > 0, "{name}: the server's death verdict fell after the outage end ({sm} ms)");
        assert!(cm > 0, "{name}: the client did not read the server's DEAD close before the outage end");
        // The client's 250 ms ticks read T_back; the server's are 2 s apart when idle (one tick of quantization).
        assert!(c_back.is_some_and(|b| b <= BACK_MS), "{name}: client back {c_back:?} ms after t_e, bound {BACK_MS} ms");
        assert!(back <= t_e_ms + BACK_MS + T_A_MS, "{name}: server back {} ms after t_e, bound {} ms", back as i64 - t_e_ms as i64, BACK_MS + T_A_MS);
        srv_m.push(sm);
        cli_m.push(cm);
    }
    println!("[O1S-SWEEP] server margin ms min {} max {}; client DEAD-read margin ms min {} max {}", srv_m.iter().min().unwrap(), srv_m.iter().max().unwrap(), cli_m.iter().min().unwrap(), cli_m.iter().max().unwrap());
}

/// The knife edge of the same cell, printed (no phase shows a missing death): the server's death check runs on its 2 s
/// report tick and reads the leg dead from the first tick at or after t_b + H, so the verdict tick is the one tick of
/// the 2 s grid inside [t_b + 6, t_b + 8) = [t_b + H, t_e): it exists for every phase and its margin to t_e runs from
/// 2 s down to the limit of 0 just after the tick moves to the next grid point. Fine steps around the jump (the verdict
/// tick moves from 26.036 s to 28.036 s between T_B 20.03 and 20.04) measure how small the margin gets.
#[test]
fn t_o1s_c2s_onset_phase_knife_edge_is_measured() {
    for (i, t_b) in [20.01, 20.03, 20.032, 20.034, 20.036, 20.038, 20.04, 20.1].into_iter().enumerate() {
        let t_e_ms = ((t_b + O1S_D) * 1000.0).round() as u64;
        let mut c = Cell::new(1, 48_320 + i as u16).black(0, "c2s", t_b, O1S_D);
        c.hint = "auto";
        c.seed = Some(301);
        let r = c.run();
        assert_complete(&r);
        let s = ticks(&r, "s", 0);
        let last = s.last().unwrap();
        let died = s.iter().find(|l| l.u("deaths") >= 1).map(|l| l.u("v_ms") as i64);
        println!("[O1S-EDGE] T_B={t_b}: server deaths={} gen={} died at {died:?} ms, t_e {t_e_ms} ms, margin {:?} ms", last.u("deaths"), last.u("gen"), died.map(|d| t_e_ms as i64 - d));
    }
}

/// rec-liveness-oneway-gap: N = 1 at Auto, 40 Mbit/s offered, the leg cut client-to-server at T_B for `O1S_D` s. At
/// this load the client's quinn window fills within the first second of the outage, so it sends only PTO probes at
/// doubling gaps (the witness below), and on main the leg came back on the first probe rung after the restore and
/// then drained its stranded window one sequence per tail sweep: goodput back 4.5 s after the restore at seed 301.
/// The server's death verdict falls inside the outage; with its DEAD close (paper §5.12) the client learns of it one
/// RTT later and dials at once, so a fresh generation carries the leg within T_back = T_a + 2·RTT of the restore.
/// Bound: `BACK_MS` (T_back plus one `[LIVE]` tick) on the goodput itself.
#[test]
fn t_oneway_outage_at_n1_goodput_returns_within_t_back() {
    for (seed, port) in [(301u64, 47_970u16), (302, 47_971)] {
        let mut c = Cell::new(1, port).black(0, "c2s", T_B, O1S_D);
        c.hint = "auto";
        c.mbit = 40.0;
        c.secs = 45.0;
        c.seed = Some(seed);
        let r = c.run();
        assert_complete(&r);
        let t_e = T_B + O1S_D;
        // The witness that the mechanism is in play: the client's transmit froze before the restore (PTO probes
        // only over the last 4 s of the outage, against thousands per second before it).
        let tx = |a: f64, b: f64| {
            r.trace
                .lines()
                .filter(|l| l.contains(" TX c>s "))
                .filter_map(|l| l.split(' ').next()?.parse::<u64>().ok())
                .filter(|&us| (us as f64 / 1e6) >= a && (us as f64 / 1e6) < b)
                .count()
        };
        let (frozen, before) = (tx(t_e - 4.0, t_e), tx(T_B - 4.0, T_B));
        let (t, thr) = recovery_s(&r, T_B, t_e, leg_sym_rate(LEG0));
        let closed = ticks(&r, "c", 0).iter().any(|l| l.0.get("close").is_some_and(|c| c == "DEAD"));
        println!("[ONEWAY] seed {seed}: client c>s datagrams {before} in the 4 s before the outage, {frozen} in its last 4 s; goodput back {t:.2} s after the restore (threshold {thr:.0} sym/s); client read DEAD: {closed}");
        assert!(frozen * 20 < before, "seed {seed}: the client's transmit did not freeze ({frozen} vs {before}): the cell does not exercise the probe ladder");
        assert!(t <= BACK_MS as f64 / 1000.0, "seed {seed}: goodput back {t:.2} s after the restore, bound {} s", BACK_MS as f64 / 1000.0);
    }
}

/// rec-defect-ack-after-outage: a server-to-client outage shorter than H with the client window-blocked at the restore,
/// at `iw10-outage.md` 3b's cell (N = 1, auto, rho = 1, 6 Mbit/s, onset 20 s, seed 301). With the model's window the
/// client's quinn window is full within the onset second and it sends only PTO probes (the witness: fewer than 10 sends
/// a second from onset + 1 s to t_e, where its tail sweeps alone hand quinn about 38 a second). After the restore the
/// server's packets reach the client at once but carry no ACK (quinn acks only new ack-eliciting arrivals, and the
/// ACKs it sent in the dark were lost), so without the restore grant the client waited for its next probe rung
/// (0.87 s / 1.73 s at D = 2 / 4 s). With it, the server's first arrival lets one data packet out, the server acks it,
/// and the window drains. Bound, from the first s>c arrival after t_e: two RTTs at the leg-0 shape's largest delay
/// (2 · 2 · (2 + 6) ms) plus quinn's default max_ack_delay (25 ms, RFC 9000 §18.2) = 57 ms, taken as 100 ms; the
/// defect's stall is the rest of a rung gap, hundreds of ms. "Resumed" = the tenth data-size c>s arrival (a lone
/// probe carrying one datagram is not delivery). Main's 2·W_init window does not fill within an outage below H at
/// this load, so the cell needs the model's window (cc-iw10).
#[test]
fn t_short_s2c_outage_resumes_within_an_rtt_of_the_peer() {
    const BOUND_MS: f64 = 100.0;
    for (d, port) in [(2.0, 48_800u16), (4.0, 48_801)] {
        let mut c = Cell::new(1, port).black(0, "s2c", T_B, d);
        c.hint = "auto";
        c.seed = Some(301);
        let r = c.run();
        assert_complete(&r);
        let t_e = T_B + d;
        // (t_s, len) of the trace's `RX <dir>` lines.
        let rx = |dir: &str| -> Vec<(f64, u64)> {
            r.trace
                .lines()
                .filter(|l| l.contains(&format!(" RX {dir} ")))
                .filter_map(|l| {
                    let t = l.split(' ').next()?.parse::<u64>().ok()? as f64 / 1e6;
                    let len = l.rsplit("len=").next()?.split(' ').next()?.parse::<u64>().ok()?;
                    Some((t, len))
                })
                .collect()
        };
        let sends = r
            .trace
            .lines()
            .filter(|l| l.contains(" TX c>s "))
            .filter_map(|l| l.split(' ').next()?.parse::<u64>().ok())
            .filter(|&us| (T_B + 1.0..t_e).contains(&(us as f64 / 1e6)))
            .count();
        let per_s = sends as f64 / (t_e - T_B - 1.0);
        let first_sc = rx("s>c").into_iter().map(|(t, _)| t).find(|&t| t >= t_e).expect("no s>c arrival after the restore");
        let resumed = rx("c>s").into_iter().filter(|&(t, len)| t >= t_e && len >= 1_000).nth(9).map(|(t, _)| t);
        let gap_ms = resumed.map_or(f64::INFINITY, |t| (t - first_sc) * 1e3);
        let rgp = rj_tokens(&r).iter().map(|m| m.get("rgp").copied().unwrap_or(0)).max().unwrap_or(0);
        println!("[ACKRESTORE] D={d}: client c>s sends {per_s:.1}/s from onset+1 s to t_e; first s>c after t_e +{:.0} ms; c>s resumed {gap_ms:.0} ms after it; rgp {rgp}", (first_sc - t_e) * 1e3);
        assert!(per_s < 10.0, "D={d}: the client sent {per_s:.1}/s in the outage: not window-blocked, no probe ladder to test");
        assert!(gap_ms <= BOUND_MS, "D={d}: c>s delivery resumed {gap_ms:.0} ms after the server was first heard, bound {BOUND_MS} ms");
        assert!(rgp >= 1, "D={d}: no restore grant spent ([RJ] rgp): the mechanism did not execute");
    }
}

/// O2 at the VM's idle timeout: c8, realtime, rho = 1, leg 0 c2s outage at 20 s for D = 40 s with NO `idle_s`
/// (the 30 s default), so the generation is lost at both ends (the VM row runs this; the sim's other O2 rows run
/// idle 120 s). The registration's O2 clauses: complete; both ends die exactly once and swap onto generation 1,
/// back within the bound of t_e (client 0.5 s, server `BACK_MS`); leg 1 untouched (deaths 0, gen 0, active).
#[test]
fn t_o2_with_the_default_idle_timeout_loses_the_generation_and_returns() {
    let mut c = Cell::new(2, 48_400 + 50).black(0, "c2s", T_B, 40.0);
    c.hint = "realtime";
    c.reliable = true;
    let r = c.run();
    println!("[O2-30S] outcome={} virt_s={:.1}", r.outcome, r.virt_s);
    assert_complete(&r);
    let t_e_ms = ((T_B + 40.0) * 1000.0) as u64;
    let mut lost = 0;
    for (side, bound) in [("c", 500), ("s", BACK_MS)] {
        let t = ticks(&r, side, 0);
        let last = t.last().unwrap_or_else(|| panic!("no [LIVE] line at {side} leg 0"));
        let back = back_at(&t, t_e_ms).map(|b| b.saturating_sub(t_e_ms));
        let closed = t.iter().find(|l| l.0.get("close").is_some_and(|c| c != "none")).map(|l| (l.u("v_ms"), l.0["close"].clone()));
        println!("[O2-30S] side={side} deaths={} gen={} swap_live={} back_after_t_e_ms={back:?} first_close={closed:?}", last.u("deaths"), last.u("gen"), last.u("swap_live"));
        lost += closed.is_some() as u32;
        // `swap_live` counts swaps onto a leg that is already live (T14's case): it stays 0 on a rejoin swap, so `gen` carries the swap here; printed above, not asserted.
        assert_eq!((last.u("deaths"), last.u("gen")), (1, 1), "side {side} (deaths, gen):\n{:#?}", changes(&r, side));
        let back = back.unwrap_or_else(|| panic!("side {side}: leg 0 never came back after t_e = {t_e_ms} ms"));
        assert!(back <= bound, "side {side}: leg 0 back {back} ms after t_e, bound {bound} ms");
        let l1 = ticks(&r, side, 1).into_iter().last().unwrap_or_else(|| panic!("no [LIVE] line at {side} leg 1"));
        assert_eq!((l1.u("deaths"), l1.u("gen"), l1.u("active")), (0, 0, 1), "side {side} leg 1 must be untouched");
    }
    assert!(lost >= 1, "no end lost its generation: the 30 s idle timeout did not bite ({:?})", changes(&r, "c"));
}

/// The new default (bbr_rs + the hand-off gate, ADR-0086) with leg rejoin: a long client-to-server outage at
/// N = 1 no longer ends the session. Without rejoin the default died at about 20.4-30 s outages (the peer's
/// 30 s idle timeout, with the window full of unacked data); the stock controller completed. The same cell as
/// the O1s cells (hint auto, reliable, no env at all, seed 301) with D = 27 s and D = 22 s: the transfer
/// completes, each end dies at most once (one outage is one death) and its generation is 1 after the swap, and
/// the return is prompt: the first client-to-server datagram reaches the server within 0.5 s of the outage end
/// (the trace, about 45 ms), the client (250 ms ticks) is active again within 0.5 s, and the server (its sender
/// loop ticks every 2 s while idle, so its readout is coarse) within `BACK_MS`.
#[test]
fn t_outage_survival_at_n1_27s_and_22s_complete_under_the_default() {
    for (d, port) in [(27.0, 47_950u16), (22.0, 47_951)] {
        let mut c = Cell::new(1, port).black(0, "c2s", T_B, d);
        c.hint = "auto";
        c.reliable = true;
        let r = c.run();
        assert_complete(&r);
        let t_e_ms = ((T_B + d) * 1000.0) as u64;
        // The first c>s datagram delivered after t_e (trace: `<us> RX c>s ...`).
        let first_rx_ms = r
            .trace
            .lines()
            .filter_map(|l| {
                let f: Vec<&str> = l.split(' ').collect();
                (f.len() > 2 && f[1] == "RX" && f[2] == "c>s").then(|| f[0].parse::<u64>().ok()).flatten()
            })
            .map(|us| us / 1000)
            .find(|&ms| ms >= t_e_ms)
            .unwrap_or_else(|| panic!("D={d}: no c>s datagram after t_e"));
        // The 46 ms is the attempt phase, not a property of the leg: the client's redial attempt goes out at
        // 46.0 s and its 1 s Initial retransmit is the first c>s datagram to arrive, at t_e on the sim. On the VM
        // the first incoming lands up to 1-2 s after t_e: inside the bound, and 1-2 s before the server's 30 s idle
        // close. The margin to that close is measured here: the server's last c>s arrival before the outage + 30 s
        // against the first one after it.
        let last_rx_before_ms = r
            .trace
            .lines()
            .filter_map(|l| {
                let f: Vec<&str> = l.split(' ').collect();
                (f.len() > 2 && f[1] == "RX" && f[2] == "c>s").then(|| f[0].parse::<u64>().ok()).flatten()
            })
            .map(|us| us / 1000)
            .filter(|&ms| ms < t_e_ms)
            .max()
            .unwrap_or_else(|| panic!("D={d}: no c>s datagram before t_e"));
        let idle_margin = (last_rx_before_ms + 30_000) as i64 - first_rx_ms as i64;
        println!("[SURVIVE] D={d} first c>s arrival {} ms after t_e; last c>s arrival before the outage at {last_rx_before_ms} ms, margin to the server's 30 s idle close {idle_margin} ms", first_rx_ms - t_e_ms);
        assert!(idle_margin > 0, "D={d}: the first c>s arrival after t_e came {} ms after the server's idle close", -idle_margin);
        assert!(first_rx_ms - t_e_ms <= 500, "D={d}: first c>s arrival {} ms after t_e", first_rx_ms - t_e_ms);
        for (side, bound) in [("c", 500), ("s", BACK_MS)] {
            let t = ticks(&r, side, 0);
            let last = t.last().unwrap_or_else(|| panic!("D={d}: no [LIVE] line at {side}"));
            let (deaths, gen, swaps) = (last.u("deaths"), last.u("gen"), last.u("swap_live"));
            let back = back_at(&t, t_e_ms).map(|b| b.saturating_sub(t_e_ms));
            println!("[SURVIVE] D={d} side={side} deaths={deaths} gen={gen} swap_live={swaps} back_after_t_e_ms={back:?}");
            assert_eq!(deaths, 1, "D={d} side {side}: one outage must count exactly one death:
{:#?}", changes(&r, side));
            assert_eq!(gen, 1, "D={d} side {side}: generation after one death");
            let back = back.unwrap_or_else(|| panic!("D={d} side {side}: the leg never came back after t_e = {t_e_ms} ms"));
            assert!(back <= bound, "D={d} side {side}: leg back {back} ms after t_e, bound {bound} ms");
        }
    }
}

// ── Goodput recovery after an outage (place-defect-auto-leg-dark, rec-liveness-oneway-gap) ──────────

/// The data sender's acked-symbol series: (virtual s, cumulative acked) from the client's `[DIAG]` lines (the
/// third field of `cum=<source>/<coded>/<acked>`; the server's lines carry only the warm-up object, source <= 1).
/// It ends where the count falls (the engine's exit, whose last lines restart from the warm-up object).
fn acked_series(r: &ChildRun) -> Vec<(f64, u64)> {
    let mut s: Vec<(f64, u64)> = r
        .log
        .lines()
        .filter_map(|l| l.strip_prefix("[DIAG] t="))
        .filter_map(|l| {
            let t: f64 = l.split('s').next()?.parse().ok()?;
            let cum: Vec<u64> = l.split(" cum=").nth(1)?.split(' ').next()?.split('/').filter_map(|v| v.parse().ok()).collect();
            (cum.len() == 3 && cum[0] > 1).then_some((t, cum[2]))
        })
        .collect();
    if let Some(k) = s.windows(2).position(|w| w[1].1 < w[0].1) {
        s.truncate(k + 1);
    }
    s
}

/// A c8 leg's rate in symbols per second: its link rate over 1 250 B per symbol on the wire
/// (`COPA_SOLE_BYTES_PER_SYMBOL`).
fn leg_sym_rate(leg: &str) -> f64 {
    leg.split(',').next().unwrap().parse::<f64>().unwrap() * 1e6 / 8.0 / 1250.0
}

/// Recovery time, s: from `from_s` to the first `[DIAG]` instant t >= `from_s` from which every interval in
/// [t, t + 3 s] carries an acked rate of at least half the reachable rate, min(pre-outage rate, `ceiling`) (the
/// pre-outage rate is the mean over the 5 s before `t_b_s`). "Recovered" means recovered and held, not one lucky
/// interval. Returns (time, the threshold in sym/s); the time is infinite if the series never recovers.
fn recovery_s(r: &ChildRun, t_b_s: f64, from_s: f64, ceiling: f64) -> (f64, f64) {
    let s = acked_series(r);
    let pre: Vec<&(f64, u64)> = s.iter().filter(|(t, _)| (t_b_s - 5.0..t_b_s).contains(t)).collect();
    assert!(pre.len() >= 2, "no [DIAG] series before the outage: {s:?}");
    let pre_rate = (pre.last().unwrap().1 - pre[0].1) as f64 / (pre.last().unwrap().0 - pre[0].0);
    let thr = 0.5 * pre_rate.min(ceiling);
    let iv: Vec<(f64, f64, f64)> =
        s.windows(2).filter(|w| w[1].0 > w[0].0).map(|w| (w[0].0, w[1].0, (w[1].1 - w[0].1) as f64 / (w[1].0 - w[0].0))).collect();
    for (i, &(t0, t1, _)) in iv.iter().enumerate() {
        if t1 <= from_s {
            continue;
        }
        let start = t0.max(from_s);
        let ahead: Vec<&(f64, f64, f64)> = iv[i..].iter().take_while(|(a, _, _)| *a < start + 3.0).collect();
        if ahead.last().is_some_and(|(_, b, _)| *b >= start + 2.5) && ahead.iter().all(|(_, _, q)| *q >= thr) {
            return (start - from_s, thr);
        }
    }
    (f64::INFINITY, thr)
}

// ── Release 0.1: authenticated peers and server re-accept (rel-auth-psk, rel-server-reaccept) ──

/// rel-auth-psk: a stranger that reaches the server before the real client must not become the session.
/// Red on main: the server takes the first host that completes a handshake, then refuses the real client.
#[test]
fn rel_a_stranger_first_does_not_take_the_session() {
    let mut c = Cell::new(1, 48_600).env("SIM_STRANGER", 0).env("SIM_CLIENT_DELAY_S", 2);
    c.secs = 10.0;
    let r = c.run();
    assert_complete(&r);
    let s = r.strangers();
    assert!(s.len() == 1 && s[0].0 && s[0].1.starts_with("err:"), "the stranger must be refused and exit: {s:?}");
}

/// rel-server-reaccept: the client ends normally (SESSION_END); a restarted client later completes a transfer
/// through the same server process. Red on main: the server keeps its one session and refuses the newcomer.
#[test]
fn rel_a_restarted_client_is_served_after_a_normal_end() {
    let mut c = Cell::new(1, 48_610).env("SIM_SECOND_CLIENT", 20);
    c.secs = 10.0;
    let r = c.run();
    assert_complete(&r);
    assert_eq!(r.second(), "ok", "the restarted client was not served");
}

/// As above at N = 2: the newcomer's second leg joins the new session, not the old one.
#[test]
fn rel_a_restarted_client_is_served_after_a_normal_end_n2() {
    let mut c = Cell::new(2, 48_620).env("SIM_SECOND_CLIENT", 20);
    c.secs = 10.0;
    let r = c.run();
    assert_complete(&r);
    assert_eq!(r.second(), "ok", "the restarted client was not served");
}

/// rel-server-reaccept: an outage on every path outlasts T_end, so the client ends and its close is lost; the
/// server still holds the session (no SESSION_END was read). A restarted client completes a transfer.
#[test]
fn rel_a_restarted_client_is_served_after_an_outage_past_t_end() {
    let r = Cell::new(1, 48_630).black(0, "both", 10.0, 60.0).env("SIM_SECOND_CLIENT", 80).run();
    assert!(r.outcome.starts_with("client_err"), "the first client must end at T_end: {}", r.outcome);
    assert_eq!(r.second(), "ok", "the restarted client was not served");
}

/// rel-server-reaccept: the client is torn down mid-transfer (its engine dropped) and restarted 5 s later.
#[test]
fn rel_a_client_killed_mid_transfer_is_replaced() {
    let r = Cell::new(1, 48_640).env("SIM_KILL_CLIENT_S", 20).env("SIM_SECOND_CLIENT", 25).run();
    assert_eq!(r.second(), "ok", "the restarted client was not served");
}

// ── Start with a missing leg (ADR-0089; roadmap rel-start-with-missing-path) ────────────────────────
//
// Red on main: with a leg down at start the client ends after quinn's idle timeout (`timed out`) and the server
// never starts its engine. The start rule is `t_go = min(all joined, first join + T_a)` at both ends, so the start
// bound is T_a + T_hs with leg 1 down and 2 T_a + T_hs with leg 0 down (owner decision 2026-12-15: accept it; the
// "2 s" of the design note is T_a + T_hs, not a bound below T_a). `[START]` carries the facts.

/// T_hs, the QUIC and Handshake round trips, with the sim's jitter and scheduling: 4·RTT + 250 ms, RTT <= 60 ms
/// on these legs, ms.
const T_HS_MS: u64 = 500;

type Fields = std::collections::HashMap<String, String>;

fn fields(l: &str) -> Fields {
    l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect()
}

/// The `[START]` line of `side` ("c" or "s") that reports the engine's start (`t_ms=`, `joined=`, `unjoined=`).
fn start_go(r: &ChildRun, side: &str) -> Fields {
    r.log
        .lines()
        .filter_map(|l| l.strip_prefix("[START] "))
        .filter(|l| !l.starts_with("join "))
        .map(fields)
        .find(|f| f.get("side").map(String::as_str) == Some(side))
        .unwrap_or_else(|| panic!("no [START] line for side {side}: the engine never started:\noutcome {}\n{}", r.outcome, &r.log[..r.log.len().min(1500)]))
}

/// The `[START] join` line of `side` for `leg`, if the leg joined: `attempts=`, `t_ms=` (virtual ms).
fn start_join(r: &ChildRun, side: &str, leg: u32) -> Option<Fields> {
    r.log
        .lines()
        .filter_map(|l| l.strip_prefix("[START] join "))
        .map(fields)
        .find(|f| f.get("side").map(String::as_str) == Some(side) && f.get("leg").map(String::as_str) == Some(leg.to_string().as_str()))
}

fn num(f: &Fields, k: &str) -> u64 {
    f.get(k).and_then(|v| v.parse().ok()).unwrap_or_else(|| panic!("no numeric {k}= in {f:?}"))
}

/// Leg `leg` was unjoined at both ends' start and joined at `at_ms` (`[START] join`) within `T_a + T_hs`; the
/// engine started within `bound_ms` with exactly `joined` joined.
fn assert_started_without(r: &ChildRun, leg: u32, joined: &str, bound_ms: u64, at_ms: u64) {
    // The engine's own clock first: its first `[LIVE]` tick (every 250 ms) is within a tick of the start. On main
    // the client waits for the down leg and the engine starts only when it comes up, after the outage.
    let first = r.live().iter().filter(|l| l.side() == "c").map(|l| l.u("v_ms")).min();
    assert!(first.is_some_and(|f| f <= bound_ms + 500), "the client engine's first tick is at {first:?} ms, bound {} ms: it waited for leg {leg}", bound_ms + 500);
    for side in ["c", "s"] {
        let go = start_go(r, side);
        assert_eq!(go["joined"], joined, "side {side}: {go:?}");
        assert_eq!(go["unjoined"], leg.to_string(), "side {side}: {go:?}");
        assert!(num(&go, "t_ms") <= bound_ms, "side {side}: the start took {} ms, bound {bound_ms} ms: {go:?}", num(&go, "t_ms"));
        let j = start_join(r, side, leg).unwrap_or_else(|| panic!("side {side}: leg {leg} never joined"));
        let t = num(&j, "t_ms");
        println!("[START-TIMES] side={side} leg={leg} start_ms={} bound_ms={bound_ms} join_ms={t} attempts={}", num(&go, "t_ms"), j.get("attempts").map_or("-", String::as_str));
        assert!((at_ms..=at_ms + T_A_MS + T_HS_MS).contains(&t), "side {side}: leg {leg} joined at {t} ms, window {at_ms}..{} ms: {j:?}", at_ms + T_A_MS + T_HS_MS);
        if side == "c" {
            assert!(num(&j, "attempts") >= 9, "leg {leg} made {} attempts in the 20 s outage: {j:?}", num(&j, "attempts"));
        }
    }
}

/// Rows (a) and (b): leg 1 is down until 20 s (both ways), leg 0 is up; N = 2.
fn start_leg_1_down(port: u16, hint: &'static str, loss: f64) -> ChildRun {
    let mut c = Cell::new(2, port).black(1, "both", 0.0, 20.0);
    c.hint = hint;
    c.leg_loss = loss;
    c.secs = 40.0;
    c.idle_s = Some(120);
    let r = c.run();
    assert_complete(&r);
    assert_started_without(&r, 1, "0", T_A_MS + T_HS_MS, 20_000);
    for side in ["c", "s"] {
        let t = ticks(&r, side, 1);
        assert!(!t.is_empty(), "side {side}: no [LIVE] line for leg 1");
        // The store-cap guard: an unjoined leg is not live and does not count in N before it joins.
        for l in t.iter().filter(|l| l.u("v_ms") < 20_000) {
            assert_eq!((l.u("active"), l.u("n_live") < 2), (0, true), "side {side}: leg 1 counted before its join: {l:?}");
        }
        // It never lived, so nothing about it is a death or a rejoin.
        let last = t.last().unwrap();
        assert_eq!((last.u("deaths"), last.u("att"), last.u("gen")), (0, 0, 0), "side {side}: {last:?}");
    }
    // Leg 0 carries the start: the client has handed it datagrams by its first tick after the start, and leg 1
    // carries traffic after the join (client side: datagrams handed to quinn on leg 1 grow past 20 s).
    let c0 = ticks(&r, "c", 0);
    let go_ms = num(&start_go(&r, "c"), "t_ms");
    let first = c0.iter().find(|l| l.u("v_ms") >= go_ms + 20).expect("a client tick after the start");
    assert!(first.u("g_handed") > 0, "leg 0 carried nothing by the first tick after the start: {first:?}");
    let c1 = ticks(&r, "c", 1);
    let at_join = c1.iter().find(|l| l.u("v_ms") >= 20_000).expect("a tick at the join").u("g_handed");
    // At Bulk and 6 Mbit/s the cost-based placement keeps most of the load on the fast leg 0, so leg 1's share is
    // small; the witness is that leg 1 is live and carries data after the join, not how much.
    assert!(c1.last().unwrap().u("g_handed") > at_join, "leg 1 carried nothing after the join: {at_join} -> {}", c1.last().unwrap().u("g_handed"));
    assert_eq!(c1.last().unwrap().u("active"), 1, "leg 1 is not live at the end");
    r
}

/// (a) Bulk, rho = 1: leg 1 down until 20 s. Both ends start within T_a + T_hs on leg 0 alone.
#[test]
fn start_leg_1_down_bulk_starts_on_leg_0_and_leg_1_joins_at_20_s() {
    start_leg_1_down(48_700, "bulk", 0.0);
}

/// (b) The same at Auto with its preset rho: off Bulk, so repair slots are sent (2 % loss per leg), the stage
/// CLAUDE.md asks for before an engine merge.
#[test]
fn start_leg_1_down_auto_starts_on_leg_0_and_repair_flows_after_the_join() {
    let r = start_leg_1_down(48_710, "auto", 0.02);
    let (before, end) = (coded_symbols(&r, 20.0), coded_symbols(&r, 38.0));
    assert!(end > before, "no repair slots were sent after leg 1 joined: {before} -> {end}");
}

/// (c) Leg 0 down until 20 s, leg 1 up: the start is 2 T_a + T_hs at both ends, leg 1 opened the session (the
/// opener was not stuck on the silent leg 0), and leg 0 joins after 20 s on a token proof without a supersede.
#[test]
fn start_leg_0_down_starts_on_leg_1_and_leg_0_joins_at_20_s() {
    let mut c = Cell::new(2, 48_720).black(0, "both", 0.0, 20.0);
    c.secs = 40.0;
    c.idle_s = Some(120);
    let r = c.run();
    assert_complete(&r);
    assert_started_without(&r, 0, "1", 2 * T_A_MS + T_HS_MS, 20_000);
    let refused: u64 = ticks(&r, "s", 1).last().map_or(0, |l| l.u("refused"));
    assert_eq!(refused, 0, "leg 1 (the opener) was refused");
    // Leg 0 is the cheap leg: once it is in it takes the bulk, at both ends. The client hands it thousands of
    // datagrams after the join, and the server reads arrivals on it within a tick of that.
    let c0 = ticks(&r, "c", 0);
    let at_join = c0.iter().find(|l| l.u("v_ms") >= 20_000).expect("a client tick at the join").u("g_handed");
    let end = c0.last().unwrap().u("g_handed");
    assert!(end > at_join + 1_000, "leg 0 carried only {} datagrams after its join", end - at_join);
    let s0 = ticks(&r, "s", 0);
    let later = s0.iter().find(|l| l.u("v_ms") >= 23_000).expect("a server tick after the join");
    assert_eq!((later.u("active"), later.u("age_ms") < 1_000), (1, true), "the server hears leg 0 after its join: {later:?}");
    // Observations for the report (brief section 6): the server's own start against the client's, leg 0's refusals
    // (attempts that reached the server before the token was proved; a refusal is counted at most once per T_a), and the
    // datagrams the client had handed on leg 1 by the server's start (what an unstarted server could have buffered).
    let (cs, ss) = (num(&start_go(&r, "c"), "t_ms"), num(&start_go(&r, "s"), "t_ms"));
    let c1 = ticks(&r, "c", 1);
    let handed = c1.iter().rev().find(|l| l.u("v_ms") <= ss + 20).map_or(0, |l| l.u("g_handed"));
    println!("[START-OBS] client_start_ms={cs} server_start_ms={ss} leg0_refused_at_server={} leg1_handed_by_server_start={handed}", ticks(&r, "s", 0).last().map_or(0, |l| l.u("refused")));
    assert!(!r.log.contains("replacing its previous session"), "the server superseded the client's own session");
}

/// (d) Leg 1 never up: the transfer completes on leg 0, leg 1 is still attempting at the end (the `sa:` counter of
/// `[RJ]`, redials of the first phase), and T_end never fires early.
#[test]
fn start_leg_1_never_up_completes_on_leg_0_and_keeps_attempting() {
    let mut c = Cell::new(2, 48_730).black(1, "both", 0.0, 10_000.0);
    c.secs = 40.0;
    let r = c.run();
    assert_complete(&r);
    let go = start_go(&r, "c");
    assert_eq!((go["joined"].as_str(), go["unjoined"].as_str()), ("0", "1"), "{go:?}");
    assert!(start_join(&r, "c", 1).is_none(), "leg 1 joined through a blackout");
    let sa = rj_tokens(&r).iter().filter_map(|t| t.get("sa").copied()).max().unwrap_or(0);
    assert!(sa >= 9, "leg 1 made {sa} redials in a 40 s run: the leg did not keep attempting");
}

/// (e) Both legs down, `T_end` = 10 s: the client fails with "no leg joined within T_end" between 10 s and 10 s + T_a
/// after its first dial (the engine's own `[START] ... end=no_leg_joined` line: the perf client may report the engine's
/// end as a closed delivery channel instead of its error, so the outcome text is not the witness).
#[test]
fn start_both_legs_down_the_client_fails_at_t_end_with_no_leg_joined() {
    let mut c = Cell::new(2, 48_740).black(0, "both", 0.0, 10_000.0).black(1, "both", 0.0, 10_000.0);
    c.secs = 10.0;
    c.idle_s = Some(10);
    let r = c.run();
    assert!(r.outcome.starts_with("client_err"), "outcome: {}", r.outcome);
    let end = r
        .log
        .lines()
        .filter_map(|l| l.strip_prefix("[START] "))
        .map(fields)
        .find(|f| f.get("side").map(String::as_str) == Some("c") && f.get("end").map(String::as_str) == Some("no_leg_joined"))
        .unwrap_or_else(|| panic!("no `[START] side=c ... end=no_leg_joined` line: outcome {}", r.outcome));
    let t = num(&end, "t_ms");
    assert!((10_000..=10_000 + T_A_MS).contains(&t), "the client gave up at {t} ms after its first dial: {end:?}");
}

/// Join race (ADR-0089 decision 1, brief section 9 item 7): leg 1 comes up 0.15 s after t_go, inside the first
/// report tick (2 s). It must join without a rejoin attempt, a swap or a death: its owner holds the engine's dead
/// level for it from the join, whatever the report task read before the sender's revive. Then leg 1 is cut again past H
/// (10 s to 30 s): it dies and a rejoin is dialled, which proves the held level was cleared by the engine's live edge
/// (a leg stuck in `revive_pending` would ignore the engine's dead level and never rejoin).
#[test]
fn start_leg_joining_inside_the_first_report_tick_does_not_rejoin() {
    let mut c = Cell::new(2, 48_750).env("SIM_BLACKOUT1", "both;0;2.2,both;10;20");
    c.secs = 40.0;
    c.idle_s = Some(120);
    let r = c.run();
    assert_complete(&r);
    let go = start_go(&r, "c");
    assert_eq!((go["joined"].as_str(), go["unjoined"].as_str()), ("0", "1"), "{go:?}");
    let j = start_join(&r, "c", 1).expect("leg 1 joined");
    let (t_go, t_join) = (num(&go, "t_ms"), num(&j, "t_ms"));
    assert!(t_join > t_go + 20 && t_join < t_go + 2_000, "the join at {t_join} ms is not inside the first report tick after t_go = {t_go} ms");
    for side in ["c", "s"] {
        let t = ticks(&r, side, 1);
        let before = t.iter().rev().find(|l| l.u("v_ms") < 9_000).expect("a tick before the second outage");
        assert_eq!((before.u("deaths"), before.u("att"), before.u("gen"), before.u("active")), (0, 0, 0, 1), "side {side}: {before:?}");
        let last = t.last().unwrap();
        assert!(last.u("deaths") >= 1, "side {side}: leg 1 never died in the second outage: {last:?}");
        if side == "c" {
            assert!(last.u("att") >= 1, "the client never dialled a rejoin for leg 1: {last:?}");
        }
    }
}

/// All-up start with the server's first flight lost (leg 0, server to client, first 50 ms): the client hears its
/// retransmitted answer about a second later, both legs join on their first attempt and both ends start with both
/// legs joined. Its log is the same as main's apart from the `[START]` lines (read from `RJ_DUMP` in the identity run).
#[test]
fn start_all_up_with_a_lost_server_flight_joins_both_legs_on_the_first_attempt() {
    let mut c = Cell::new(2, 48_760).black(0, "s2c", 0.0, 0.05);
    c.secs = 10.0;
    let r = c.run();
    assert_complete(&r);
    for side in ["c", "s"] {
        let go = start_go(&r, side);
        assert_eq!((go["joined"].as_str(), go["unjoined"].as_str()), ("0,1", "-"), "side {side}: {go:?}");
    }
    assert_eq!(num(&start_join(&r, "c", 0).unwrap(), "attempts"), 1, "the lost flight was recovered by quinn, not by a redial");
}
