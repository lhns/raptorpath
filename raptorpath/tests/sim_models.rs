//! ADR-0082 phase 2: the link's burst-loss models (Gilbert-Elliott, discrete
//! Weibull bursts: the L0 shim's, moved under the socket), the per-datagram
//! CPU cost, and the seams that make the run a function of the seed alone
//! (wall-clock stamps, rustls randomness, the NEW_TOKEN key). Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_models -- --nocapture`.

mod sim_support;
use quinn::crypto::{AeadKey, HandshakeTokenKey};
use raptorpath::sim::{Burst, LossProc, SimRandom, SimTokenKey};
use sim_support::{run, ChildRun, Scenario};

#[test]
fn child() {
    sim_support::child();
}

static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

fn run1(sc: &Scenario) -> ChildRun {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    run(sc)
}

// ── Loss processes (pure) ────────────────────────────────────────────────

/// (loss fraction, mean length of a run of consecutive losses) over `n` draws.
fn measure(mut p: LossProc, n: usize, seed: u64) -> (f64, f64) {
    let mut s = seed;
    let (mut lost, mut runs, mut cur) = (0usize, 0usize, 0usize);
    for _ in 0..n {
        if p.next_lost(&mut s) {
            lost += 1;
            cur += 1;
        } else if cur > 0 {
            runs += 1;
            cur = 0;
        }
    }
    if cur > 0 {
        runs += 1;
    }
    (lost as f64 / n as f64, lost as f64 / runs.max(1) as f64)
}

#[test]
fn gilbert_elliott_rate_and_burst_length_follow_p_and_q() {
    let (p, q) = (0.02, 0.25);
    let (rate, burst) = measure(LossProc::new(0.0, Some(Burst::GilbertElliott { p, q })), 2_000_000, 1);
    // Stationary loss p / (p + q), mean bad sojourn 1 / q.
    assert!((rate - p / (p + q)).abs() < 0.05 * p / (p + q), "rate {rate}");
    assert!((burst - 1.0 / q).abs() < 0.05 / q, "mean burst {burst}");
    // Control: Bernoulli at the same rate is not bursty (mean run 1 / (1 - rate)).
    let (r0, b0) = measure(LossProc::new(rate, None), 2_000_000, 1);
    assert!((r0 - rate).abs() < 0.05 * rate, "bernoulli rate {r0}");
    assert!(b0 < 1.2, "bernoulli mean run {b0}");
}

#[test]
fn weibull_burst_length_follows_the_discrete_weibull_law() {
    let (onset, theta, k) = (0.01, 0.55, 0.5);
    let (_, burst) = measure(LossProc::new(0.0, Some(Burst::Weibull { onset, theta, k })), 2_000_000, 2);
    // P(B > n) = theta^(n^k), so E[B] = sum_{n>=0} theta^(n^k) (the cap at
    // 10 000 is far in the tail), independent of the generator's code.
    let want: f64 = (0..10_000).map(|n: u32| theta.powf((n as f64).powf(k))).sum();
    assert!((burst - want).abs() < 0.05 * want, "mean burst {burst}, law {want}");
}

#[test]
fn loss_process_is_a_function_of_the_seed() {
    let b = Some(Burst::GilbertElliott { p: 0.02, q: 0.25 });
    assert_eq!(measure(LossProc::new(0.0, b), 100_000, 3), measure(LossProc::new(0.0, b), 100_000, 3));
    assert_ne!(measure(LossProc::new(0.0, b), 100_000, 3), measure(LossProc::new(0.0, b), 100_000, 4));
}

// ── Burst loss through the link (the socket, the engine) ─────────────────

/// Mean length of runs of consecutive `drop_loss` among client-to-server sends.
fn mean_drop_run(r: &ChildRun) -> f64 {
    let (mut drops, mut runs, mut cur) = (0usize, 0usize, false);
    for l in r.trace.lines().filter(|l| l.contains(" TX c>s ")) {
        if l.ends_with(" drop_loss") {
            drops += 1;
            if !cur {
                runs += 1;
            }
            cur = true;
        } else {
            cur = false;
        }
    }
    drops as f64 / runs.max(1) as f64
}

#[test]
fn link_gilbert_elliott_bursts_reach_the_wire() {
    let ge = run1(&Scenario { env: vec![("SIM_GE", "0.02;0.25".into())], ..Scenario::basic(5, 1, 47_700) });
    let bern = run1(&Scenario { loss: 0.074, ..Scenario::basic(5, 1, 47_701) });
    let (a, b) = (mean_drop_run(&ge), mean_drop_run(&bern));
    println!("mean drop run: GE {a:.2}, Bernoulli {b:.2}");
    assert!(a > 2.5, "GE did not burst: {a}");
    assert!(b < 1.5, "control is bursty: {b}");
    assert_eq!(ge.outcome, "client_ok", "transfer under GE loss");
}

#[test]
fn link_weibull_bursts_reach_the_wire() {
    let wb = run1(&Scenario { env: vec![("SIM_WEIBULL", "0.01;0.55;0.5".into())], ..Scenario::basic(5, 1, 47_702) });
    let a = mean_drop_run(&wb);
    println!("mean drop run: Weibull {a:.2}");
    assert!(a > 3.0, "Weibull did not burst: {a}");
}

#[test]
fn burst_loss_runs_are_deterministic() {
    let sc = |port| Scenario { env: vec![("SIM_GE", "0.02;0.25".into())], ..Scenario::basic(5, 1, port) };
    let (a, b) = (run1(&sc(47_703)), run1(&sc(47_703)));
    assert!(!a.trace.is_empty());
    assert_eq!(a.trace, b.trace);
}

// ── CPU cost ─────────────────────────────────────────────────────────────

/// Most client-to-server sends in any 100 ms window of the trace.
fn peak_c2s_per_100ms(r: &ChildRun) -> usize {
    let t: Vec<u64> = r
        .trace
        .lines()
        .filter(|l| l.contains(" TX c>s "))
        .filter_map(|l| l.split(' ').next()?.parse().ok())
        .collect();
    let mut best = 0;
    let mut lo = 0;
    for hi in 0..t.len() {
        while t[hi] - t[lo] >= 100_000 {
            lo += 1;
        }
        best = best.max(hi - lo + 1);
    }
    best
}

#[test]
fn cpu_cost_bounds_the_send_rate() {
    // 1 ms of CPU per datagram: at most ~100 per 100 ms (+ the 1 ms slot's one).
    let costly = run1(&Scenario { env: vec![("SIM_CPU_US", "1000".into())], ..Scenario::basic(5, 1, 47_704) });
    let free = run1(&Scenario::basic(5, 1, 47_705));
    let (c, f) = (peak_c2s_per_100ms(&costly), peak_c2s_per_100ms(&free));
    println!("peak c>s sends per 100 ms: with cost {c}, free {f}");
    assert!(c <= 110, "cpu cost did not bound the send rate: {c}");
    assert!(f > 150, "control: the free sender should exceed the bound: {f}");
    assert_eq!(costly.outcome, "client_ok", "the transfer must still finish under the cost");
}

// ── Clock seam: the wall-clock stamps follow virtual time ────────────────

fn wall_line(r: &ChildRun) -> Vec<(String, u64)> {
    r.simw
        .split(' ')
        .filter_map(|f| f.split_once('='))
        .filter(|(k, _)| matches!(*k, "u0" | "d_us" | "uptime_ms"))
        .map(|(k, v)| (k.to_string(), v.parse().unwrap()))
        .collect()
}

#[test]
fn wall_stamps_follow_virtual_time_and_repeat() {
    let sc = |port| Scenario { env: vec![("SIM_WALLCHK", "1".into())], ..Scenario::basic(5, 1, port) };
    let (a, b) = (run1(&sc(47_706)), run1(&sc(47_706)));
    let (wa, wb) = (wall_line(&a), wall_line(&b));
    println!("{wa:?}");
    assert_eq!(wa.len(), 3, "no wall check line: {:?}", a.simw);
    assert_eq!(wa, wb, "wall stamps differ between runs of one seed");
    let get = |k: &str| wa.iter().find(|(n, _)| n == k).unwrap().1;
    // A 5 s virtual sleep advances both reads by 5 s (1 ms timer slot).
    assert!((5_000_000..=5_002_000).contains(&get("d_us")), "unix_us moved {} us", get("d_us"));
    assert!((5_000..=5_002).contains(&get("uptime_ms")), "uptime {} ms", get("uptime_ms"));
}

// ── Seeded rustls randomness and NEW_TOKEN key ───────────────────────────

#[test]
fn rustls_random_is_a_function_of_the_seed() {
    use rustls::crypto::SecureRandom;
    let fill = |seed| {
        let r = SimRandom::new(seed);
        let (mut a, mut b) = ([0u8; 32], [0u8; 7]);
        r.fill(&mut a).unwrap();
        r.fill(&mut b).unwrap();
        (a, b)
    };
    assert_eq!(fill(1), fill(1));
    assert_ne!(fill(1), fill(2));
    let r = SimRandom::new(1);
    let (mut a, mut b) = ([0u8; 32], [0u8; 32]);
    r.fill(&mut a).unwrap();
    r.fill(&mut b).unwrap();
    assert_ne!(a, b, "the stream must advance");
}

#[test]
fn token_key_is_deterministic_and_keeps_aead_lengths() {
    let k = SimTokenKey::new(9);
    let seal = |rand: &[u8]| {
        let mut d = b"token payload".to_vec();
        k.aead_from_hkdf(rand).seal(&mut d, b"ad").unwrap();
        d
    };
    let a = seal(&[1; 32]);
    assert_eq!(a, seal(&[1; 32]));
    assert_ne!(a, seal(&[2; 32]));
    assert_eq!(a.len(), b"token payload".len() + 16, "AES-GCM tag length");
    let mut buf = a.clone();
    let open = k.aead_from_hkdf(&[1; 32]).open(&mut buf, b"ad").unwrap().to_vec();
    assert_eq!(open, b"token payload");
    let mut bad = a;
    assert!(k.aead_from_hkdf(&[1; 32]).open(&mut bad, b"other ad").is_err());
}

#[test]
fn seeded_randomness_is_reached_by_a_handshake() {
    let r = run1(&Scenario::basic(5, 1, 47_707));
    println!("{}", r.simw);
    let n = |k: &str| -> u64 {
        r.simw.split(' ').find_map(|f| f.strip_prefix(k)).and_then(|v| v.parse().ok()).unwrap_or(0)
    };
    assert!(n("rand_fills=") > 0, "rustls never drew from the seeded source: {:?}", r.simw);
    assert!(n("token_aead=") > 0, "the NEW_TOKEN key never ran: {:?}", r.simw);
}
