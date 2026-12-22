//! Two-peer harness for the deterministic simulation (`src/sim.rs`).
//!
//! One scenario per process: the engine's statics (the clock's RNG, the
//! `now_us` base, the test seams' env) are process-global. A parent test
//! therefore re-runs its own test binary as a child (`child` test, gated on
//! `SIM_CHILD`), one child at a time, and reads back the child's trace file
//! and log. Each concurrent scenario needs its own server port: the real
//! socket is still bound (never polled) under the sim socket. The port is
//! not an input of the run (the link streams are keyed by server index).
#![allow(dead_code, unexpected_cfgs)]

#[cfg(not(tokio_unstable))]
compile_error!("sim tests need RUSTFLAGS=\"--cfg tokio_unstable\" (seeded select! order, src/sim.rs)");

pub mod inner;

use raptorpath::config::{self, RaptorpathConfig};
use raptorpath::perf;
use raptorpath::sim::{BlackDir, Blackout, Burst, Jitter, LinkCfg, SimNet};
use std::process::Command;
use std::sync::atomic::Ordering::Relaxed;
use std::time::Duration;

/// A scenario, passed to the child as env.
#[derive(Clone, Debug)]
pub struct Scenario {
    pub seed: u64,
    pub paths: u16,
    pub bytes: usize,
    pub hint: &'static str,
    /// `window_reliable`: Some(true) is ρ = 1, Some(false) ρ < 1, None the hint's preset.
    pub reliable: Option<bool>,
    /// Client-to-server Bernoulli loss.
    pub loss: f64,
    /// Uniform jitter amplitude, ms (0: none).
    pub jitter_ms: u64,
    /// Virtual-time limit for the client, s.
    pub limit_s: u64,
    pub port: u16,
    /// Extra env for the child (seams, gates). `SIM_PACE_MBIT=<f>` feeds the
    /// object at f Mbit/s through [`paced_client`] instead of `perf::client`.
    pub env: Vec<(&'static str, String)>,
}

impl Scenario {
    pub fn basic(seed: u64, paths: u16, port: u16) -> Self {
        Scenario {
            seed,
            paths,
            bytes: 2_000_000,
            hint: "auto",
            reliable: None,
            loss: 0.01,
            jitter_ms: 4,
            limit_s: 30,
            port,
            env: vec![],
        }
    }

}

pub struct ChildRun {
    /// The trace in main's line format: the seam's scratch ` q_us=` suffix on
    /// `TX` lines is stripped so every trace parser reads main's tokens.
    pub trace: String,
    /// SEAM (never merge): the trace as written, `TX` lines ending ` q_us=<n>`.
    pub trace_q: String,
    /// stdout + stderr, minus lines that carry wall time or a real port.
    pub log: String,
    pub outcome: String,
    /// The child's `[SIMW]` line: seam witnesses (`rand_fills=`, `token_aead=`) and, with
    /// `SIM_WALLCHK=1`, the wall-stamp readings.
    pub simw: String,
    pub virt_s: f64,
    pub wall_s: f64,
}

/// One `[LIVE]` line (`raptorpath::test_seams`): key=value tokens.
#[derive(Clone, Debug)]
pub struct Live(pub std::collections::HashMap<String, String>);

impl Live {
    pub fn u(&self, k: &str) -> u64 {
        self.0.get(k).and_then(|v| v.parse().ok()).unwrap_or_else(|| panic!("no numeric {k}= in {:?}", self.0))
    }
    pub fn side(&self) -> &str {
        &self.0["side"]
    }
}

impl ChildRun {
    /// Every `[LIVE]` line, in print order.
    pub fn live(&self) -> Vec<Live> {
        self.log
            .lines()
            .filter_map(|l| l.strip_prefix("[LIVE] "))
            .map(|l| Live(l.split(' ').filter_map(|t| t.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect()))
            .collect()
    }

    /// The `[STRANGER]` lines (`SIM_STRANGER`): (done, outcome) per stranger.
    pub fn strangers(&self) -> Vec<(bool, String)> {
        self.log
            .lines()
            .filter_map(|l| l.strip_prefix("[STRANGER] "))
            .map(|l| {
                let f = |k: &str| l.split(' ').find_map(|t| t.strip_prefix(k)).unwrap_or("").to_string();
                (f("done=") == "1", f("outcome="))
            })
            .collect()
    }

    /// The `[SECOND]` line's outcome (`SIM_SECOND_CLIENT`), empty when there is none.
    pub fn second(&self) -> String {
        self.log
            .lines()
            .find_map(|l| l.strip_prefix("[SECOND] "))
            .and_then(|l| l.split(' ').find_map(|t| t.strip_prefix("outcome=")))
            .unwrap_or("")
            .to_string()
    }

    /// The `[TSEAM]` lines whose `ev=` is `ev`.
    pub fn tseam(&self, ev: &str) -> Vec<&str> {
        let tag = format!("[TSEAM] ev={ev} ");
        self.log.lines().filter(|l| l.starts_with(&tag)).collect()
    }
}

/// The data sender's exit account (`[ACCT] ... final=1`, ADR-0081).
pub struct Acct(pub String);

impl Acct {
    pub fn f(&self, key: &str) -> f64 {
        let pat = format!(" {key}=");
        let i = self.0.find(&pat).unwrap_or_else(|| panic!("no {key}= in {}", self.0));
        self.0[i + pat.len()..].split(' ').next().and_then(|v| v.parse().ok()).unwrap_or_else(|| panic!("bad {key}= in {}", self.0))
    }

    pub fn u(&self, key: &str) -> u64 {
        self.f(key) as u64
    }

    /// The account's end-of-transfer checks; empty = clean. Same rules as
    /// `tests/common/loopback.rs` `AcctLine::violations`.
    pub fn violations(&self) -> Vec<String> {
        let (sent, a, h, e) = (self.u("S_sent"), self.u("A"), self.u("H"), self.u("E"));
        let (o_serv, o_strand) = (self.u("O_serv"), self.u("O_strand"));
        let mut v = Vec::new();
        if sent != a + h + e + o_serv + o_strand {
            v.push(format!("identity does not close: S_sent={sent} != {}", a + h + e + o_serv + o_strand));
        }
        if o_serv + o_strand != 0 {
            v.push(format!("O = {}", o_serv + o_strand));
        }
        if o_strand != 0 {
            v.push(format!("O_strand = {o_strand}"));
        }
        if self.u("inert_sweeps") != 0 {
            v.push(format!("inert_sweeps = {}", self.u("inert_sweeps")));
        }
        let budget = self.f("bud") * sent as f64;
        if (h + e) as f64 > budget + 1e-9 {
            v.push(format!("H+E = {} > budget {budget:.3} (E is an upper bound on abandonment: seqs that left the window before their ack, most of them delivered)", h + e));
        }
        v
    }
}

impl ChildRun {
    /// The exit line of the sender that sent the most source seqs (the data
    /// sender; the peer's ack-only sender sends none and prints nothing).
    pub fn acct(&self) -> Acct {
        self.log
            .lines()
            .filter(|l| l.starts_with("[ACCT] ") && l.ends_with(" final=1"))
            .map(|l| Acct(format!(" {}", &l["[ACCT] ".len()..])))
            .max_by_key(|a| a.u("S_sent"))
            .unwrap_or_else(|| panic!("no `[ACCT] ... final=1` line (build without the recovery account?):\n{}", self.log))
    }
}

/// SEAM: drop the scratch ` q_us=<n>` suffix the seam's sim appends to `TX`
/// lines, so `ends_with(" drop_loss")` and positional parsers see main's line.
fn strip_q_us(t: &str) -> String {
    let mut o = String::with_capacity(t.len());
    for l in t.split_inclusive('\n') {
        let (body, nl) = l.strip_suffix('\n').map_or((l, ""), |b| (b, "\n"));
        match body.rfind(" q_us=") {
            Some(i) if body.contains(" TX ") => o.push_str(&body[..i]),
            _ => o.push_str(body),
        }
        o.push_str(nl);
    }
    o
}

/// Run `sc` in a child process of this test binary.
pub fn run(sc: &Scenario) -> ChildRun {
    let dir = std::env::temp_dir().join(format!("rp-sim-{}-{}", std::process::id(), sc.port));
    std::fs::create_dir_all(&dir).unwrap();
    let out = dir.join(format!("trace-{}.txt", sc.seed));
    let _ = std::fs::remove_file(&out);
    let mut cmd = Command::new(std::env::current_exe().unwrap());
    cmd.args(["child", "--exact", "--nocapture", "--test-threads=1"])
        .env("SIM_CHILD", "1")
        .env("SIM_OUT", &out)
        .env("SIM_SEED", sc.seed.to_string())
        .env("SIM_PATHS", sc.paths.to_string())
        .env("SIM_BYTES", sc.bytes.to_string())
        .env("SIM_HINT", sc.hint)
        .env("SIM_RELIABLE", sc.reliable.map_or("-".into(), |r| r.to_string()))
        .env("SIM_LOSS", sc.loss.to_string())
        .env("SIM_JITTER_MS", sc.jitter_ms.to_string())
        .env("SIM_LIMIT_S", sc.limit_s.to_string())
        .env("SIM_PORT", sc.port.to_string())
        .env("RWM_DIAG", "1");
    for (k, v) in &sc.env {
        cmd.env(k, v);
    }
    let o = cmd.output().expect("spawn child");
    let raw = format!("{}{}", String::from_utf8_lossy(&o.stdout), String::from_utf8_lossy(&o.stderr));
    assert!(o.status.success(), "child failed ({:?}):\n{raw}", o.status);
    let sim = raw.lines().find(|l| l.starts_with("[SIM] ")).unwrap_or_else(|| panic!("no [SIM] line:\n{raw}"));
    let field = |k: &str| sim.split(' ').find_map(|f| f.strip_prefix(k)).unwrap_or("").to_string();
    let log = raw
        .lines()
        .filter(|l| !(l.contains("RCVBUF") || l.contains("finished in") || l.starts_with("[SIM] ") || l.starts_with("[SIMW] ") || l.starts_with("[SIMWD]")))
        .map(host_independent)
        .collect::<Vec<_>>()
        .join("\n");
    let trace_q = std::fs::read_to_string(&out).unwrap_or_default();
    let run = ChildRun {
        trace: strip_q_us(&trace_q),
        trace_q,
        log,
        outcome: field("outcome="),
        simw: raw.lines().find_map(|l| l.strip_prefix("[SIMW] ")).unwrap_or("").to_string(),
        virt_s: field("virt_s=").parse().unwrap_or(0.0),
        wall_s: field("wall_s=").parse().unwrap_or(0.0),
    };
    println!("{sim}");
    // The stalled-leg term's bind gauge of the row (the newest `[ETA] site=sender` line), one line per row.
    if let Some(l) = run.log.lines().filter(|l| l.starts_with("[ETA] site=sender")).last() {
        let f = |k: &str| l.split(' ').find_map(|t| t.strip_prefix(k)).unwrap_or("?");
        println!("[STALL] port={} stall={} stall_mean_us={} w_calls={}", sc.port, f("stall="), f("stall_mean_us="), f("w_calls="));
    }
    let _ = std::fs::remove_dir_all(&dir);
    run
}

fn env<T: std::str::FromStr>(k: &str) -> T {
    std::env::var(k).ok().and_then(|v| v.parse().ok()).unwrap_or_else(|| panic!("child env {k}"))
}

/// The child side: run the scenario from env, write the trace, print one
/// `[SIM]` line. A no-op unless `SIM_CHILD` is set (a plain `cargo test`
/// run passes it trivially).
pub fn child() {
    if std::env::var_os("SIM_CHILD").is_none() {
        return;
    }
    let seed: u64 = env("SIM_SEED");
    let npaths: u16 = env("SIM_PATHS");
    let bytes: usize = env("SIM_BYTES");
    let hint: String = env("SIM_HINT");
    let reliable: Option<bool> = std::env::var("SIM_RELIABLE").ok().and_then(|v| v.parse().ok());
    let loss: f64 = env("SIM_LOSS");
    let jitter_ms: u64 = env("SIM_JITTER_MS");
    let limit = Duration::from_secs(env("SIM_LIMIT_S"));
    let port: u16 = env("SIM_PORT");
    let out: String = env("SIM_OUT");
    let pace_mbit: Option<f64> = std::env::var("SIM_PACE_MBIT").ok().and_then(|v| v.parse().ok());
    let srv_hint: Option<String> = std::env::var("SIM_SRV_HINT").ok();
    let srv_reliable: Option<bool> = std::env::var("SIM_SRV_RELIABLE").ok().and_then(|v| v.parse().ok());

    // Under the sim the rustls provider draws its randomness from the seed.
    raptorpath::sim::install_rustls_provider(seed);
    let wall0 = std::time::Instant::now();
    // Runaway guard: a scenario that stops advancing virtual time would
    // otherwise hang CI.
    // `SIM_WALL_S` raises it for long measurement cells (tests/sim_full_store.rs).
    let wall_s: u64 = std::env::var("SIM_WALL_S").ok().and_then(|v| v.parse().ok()).unwrap_or(60);
    std::thread::spawn(move || {
        std::thread::sleep(Duration::from_secs(wall_s));
        eprintln!("[SIMWD] wall limit ({wall_s} s) hit: aborting");
        std::process::abort();
    });

    let key_dir = std::path::Path::new(&out).parent().unwrap().to_path_buf();
    let rt = raptorpath::sim::runtime(seed);
    let srv_addrs: Vec<std::net::SocketAddr> =
        (0..npaths).map(|i| std::net::SocketAddr::from(([127, 0, 0, 1], port + i))).collect();
    let (outcome, virt_s, net, wallchk) = rt.block_on(async move {
        let jitter = if jitter_ms == 0 { Jitter::None } else { Jitter::Uniform { max: Duration::from_millis(jitter_ms) } };
        // `SIM_GE=p;q` or `SIM_WEIBULL=onset;theta;k`: burst loss on the client-to-server
        // direction instead of the Bernoulli `loss`.
        let nums = |k: &str| -> Option<Vec<f64>> {
            std::env::var(k).ok().map(|v| v.split(';').map(|x| x.parse().unwrap()).collect())
        };
        let burst = match (nums("SIM_GE"), nums("SIM_WEIBULL")) {
            (Some(v), _) => Some(Burst::GilbertElliott { p: v[0], q: v[1] }),
            (_, Some(v)) => Some(Burst::Weibull { onset: v[0], theta: v[1], k: v[2] }),
            _ => None,
        };
        let link = |loss: f64| LinkCfg { jitter, ..LinkCfg::default_40m(loss) };
        // `SIM_BLACKOUT_DGRAM=<start>,<min_len>,<dur_s>`: drop every client-to-server datagram of at
        // least min_len bytes from the start-th one, for dur_s.
        let blackout = nums("SIM_BLACKOUT_DGRAM").map(|v| Blackout {
            start_dgram: v[0] as u64,
            min_len: v[1] as usize,
            dur: Duration::from_secs_f64(v[2]),
        });
        let net = SimNet::install(seed, srv_addrs.clone(), LinkCfg { burst, ..link(loss) }, link(0.0), blackout);
        // `SIM_CPU_US=<n>`: n microseconds of sender CPU per datagram.
        if let Some(us) = std::env::var("SIM_CPU_US").ok().and_then(|v| v.parse::<u64>().ok()) {
            net.set_send_cost(Duration::from_micros(us));
        }
        // `SIM_WALLCHK=1`: read the engine's wall stamps across a 5 s virtual sleep.
        let wallchk = if std::env::var_os("SIM_WALLCHK").is_some() {
            let stats = raptorpath::monitor::stats::SharedStats::new();
            let u0 = raptorpath::task_obs::unix_us();
            tokio::time::sleep(Duration::from_secs(5)).await;
            let d_us = raptorpath::task_obs::unix_us() - u0;
            let uptime_ms = (stats.snapshot().uptime_secs * 1000.0).round() as u64;
            format!(" u0={u0} d_us={d_us} uptime_ms={uptime_ms}")
        } else {
            String::new()
        };
        // `SIM_SLOW_MBIT=<f>` (+ `SIM_SLOW_DELAY_MS`): path 1's server gets a slow
        // link in both directions (the dual-path slow-leg case).
        if let (Some(mbit), true) = (std::env::var("SIM_SLOW_MBIT").ok().and_then(|v| v.parse::<f64>().ok()), npaths > 1) {
            let delay_ms: u64 = std::env::var("SIM_SLOW_DELAY_MS").ok().and_then(|v| v.parse().ok()).unwrap_or(10);
            let slow = |loss: f64| LinkCfg { rate_bps: mbit * 1e6, delay: Duration::from_millis(delay_ms), ..link(loss) };
            net.set_server_link(srv_addrs[1], slow(loss), slow(0.0));
        }
        // `SIM_LEG<i>=<rate_mbit>,<delay_ms>,<jitter_ms>,<loss>,<queue_bytes>[,<mean loss run>]`: path i's
        // server gets this link, client-to-server with the loss, server-to-client without (a netem cell:
        // both directions shaped and delayed, loss on the data direction only). With the sixth field the
        // loss is a Gilbert-Elliott chain (`Burst::GilbertElliott`) of that stationary loss and mean run:
        // q = 1/run, p = loss·q/(1 − loss). Overrides SIM_SLOW_*.
        for (i, a) in srv_addrs.iter().enumerate() {
            let Ok(spec) = std::env::var(format!("SIM_LEG{i}")) else { continue };
            let f: Vec<f64> = spec.split(',').map(|v| v.parse().expect("SIM_LEG field")).collect();
            assert!(f.len() == 5 || f.len() == 6, "SIM_LEG{i}=rate_mbit,delay_ms,jitter_ms,loss,queue_bytes[,run]");
            let burst = f.get(5).map(|&run| {
                let q = 1.0 / run;
                Burst::GilbertElliott { p: f[3] * q / (1.0 - f[3]), q }
            });
            // `SIM_REV_X=<x>`: the server-to-client rate is x times the leg's (default 1), for rigs whose
            // reverse direction carries load of its own (the inner ACKs, `inner.rs`).
            let rev_x: f64 = std::env::var("SIM_REV_X").ok().and_then(|v| v.parse().ok()).unwrap_or(1.0);
            let leg = |loss: f64, burst: Option<Burst>, x: f64| LinkCfg {
                rate_bps: f[0] * 1e6 * x,
                delay: Duration::from_millis(f[1] as u64),
                jitter: if f[2] == 0.0 { Jitter::None } else { Jitter::Uniform { max: Duration::from_millis(f[2] as u64) } },
                loss,
                queue_bytes: f[4] as usize,
                burst,
            };
            net.set_server_link(*a, leg(f[3], burst, 1.0), leg(0.0, None, rev_x));
        }
        // `SIM_BLACKOUT<i>=<c2s|s2c|both>;<start_s>;<dur_s>`: leg i is cut in that direction from
        // virtual time start_s (since the network was installed) for dur_s. `SIM_DELAY<i>=<at_s>;<one_way_ms>`:
        // from at_s, leg i's one-way delay is that (both directions).
        for (i, a) in srv_addrs.iter().enumerate() {
            // Several windows on one leg are written `;`-separated fields, `,` between windows.
            for spec in std::env::var(format!("SIM_BLACKOUT{i}")).iter().flat_map(|s| s.split(',').map(str::to_string).collect::<Vec<_>>()) {
                let f: Vec<&str> = spec.split(';').collect();
                assert!(f.len() == 3, "SIM_BLACKOUT{i}=dir;start_s;dur_s");
                let dir = match f[0] {
                    "c2s" => BlackDir::ClientToServer,
                    "s2c" => BlackDir::ServerToClient,
                    "both" => BlackDir::Both,
                    d => panic!("SIM_BLACKOUT{i}: direction {d}"),
                };
                net.add_leg_blackout(*a, dir, Duration::from_secs_f64(f[1].parse().unwrap()), Duration::from_secs_f64(f[2].parse().unwrap()));
            }
            if let Some(v) = nums(&format!("SIM_DELAY{i}")) {
                net.set_leg_delay_at(*a, Duration::from_secs_f64(v[0]), Duration::from_secs_f64(v[1] / 1000.0));
            }
        }
        // Both ends hold one pre-shared key (ADR-0088); a stranger holds another.
        let key_file = |name: &str, hex: &str| {
            let p = key_dir.join(name);
            std::fs::write(&p, hex).unwrap();
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                std::fs::set_permissions(&p, std::fs::Permissions::from_mode(0o600)).unwrap();
            }
            p.to_string_lossy().into_owned()
        };
        let psk = key_file("psk", &"5e".repeat(32));
        let stranger_psk = key_file("psk-stranger", &"0b".repeat(32));
        let peer_with = |server: bool, psk: &str| RaptorpathConfig {
            psk_file: Some(psk.to_string()),
            // `SIM_RATE_LIMIT=<x>|<x>,<y>`: the config's `rate_limit_mbit` (a total, or one per path) on the client.
            rate_limit_mbit: std::env::var("SIM_RATE_LIMIT").ok().filter(|_| !server).map(|s| {
                let v: Vec<f64> = s.split(',').map(|x| x.parse().unwrap()).collect();
                if v.len() == 1 { raptorpath::config::RateLimitCfg::One(v[0]) } else { raptorpath::config::RateLimitCfg::Many(v) }
            }),
            server: server.then_some(true),
            bind: Some(if server {
                srv_addrs.iter().map(|a| a.to_string()).collect()
            } else {
                vec!["127.0.0.1:0".to_string(); npaths as usize]
            }),
            peer: (!server).then(|| srv_addrs.iter().map(|a| a.to_string()).collect()),
            // `SIM_SRV_HINT` / `SIM_SRV_RELIABLE` override the server (the
            // data receiver) only: a mixed-config pair (`tests/sim_mixed_rho.rs`).
            // Unset, both ends take the scenario's values.
            protocol_hint: Some(if server { srv_hint.clone().unwrap_or_else(|| hint.clone()) } else { hint.clone() }),
            window_reliable: if server { srv_reliable.or(reliable) } else { reliable },
            // `SIM_IDLE_S=<s>`: the `quic_idle_timeout` option at both ends.
            quic_idle_timeout: std::env::var("SIM_IDLE_S").ok().and_then(|v| v.parse().ok()),
            ..Default::default()
        };
        let peer = |server: bool| peer_with(server, &psk);
        let srv = config::resolve(&peer(true)).unwrap().0;
        let cli = config::resolve(&peer(false)).unwrap().0;
        let t0 = tokio::time::Instant::now();
        // `SIM_INNER=cubic|cubic-ecn|capacity`: the closed-loop inner flow (`inner.rs`) in place of the perf object.
        let inner_mode: Option<String> = std::env::var("SIM_INNER").ok();
        let inner_sh = inner::Shared::new();
        let server = match &inner_mode {
            None => tokio::spawn(perf::server(srv)),
            Some(_) => tokio::spawn(inner::server(srv, inner_sh.clone())),
        };
        tokio::time::sleep(Duration::from_millis(20)).await;
        // `SIM_STRANGER=<at_s>[;<at_s>...]`: a second client that holds another key (a fresh session it
        // cannot prove) dials the same server legs at each virtual time, as a host that reaches the endpoint
        // would (ADR-0085 item 5, ADR-0088; T10, T13). Its fate is printed as `[STRANGER] i= done= outcome= virt_s=`.
        let strangers: Vec<_> = nums("SIM_STRANGER")
            .unwrap_or_default()
            .into_iter()
            .enumerate()
            .map(|(i, at)| {
                let cfg = config::resolve(&peer_with(false, &stranger_psk)).unwrap().0;
                tokio::spawn(async move {
                    tokio::time::sleep(Duration::from_secs_f64(at)).await;
                    // Its own connection-id streams: the real client's would route its Initial to the live connection.
                    raptorpath::sim::set_stream_salt(i as u64 + 1);
                    let (tun, mem) = raptorpath::tun::TunInterface::memory(1500);
                    let r = raptorpath::net::run_with_tun(cfg, tun).await;
                    drop(mem);
                    (t0.elapsed().as_secs_f64(), r.map_err(|e| format!("{e:#}")))
                })
            })
            .collect();
        let kill_s: Option<f64> = std::env::var("SIM_KILL_CLIENT_S").ok().and_then(|v| v.parse().ok());
        // `SIM_CLIENT_DELAY_S=<s>`: the client starts this late (a stranger can then reach the server first).
        if let Some(s) = std::env::var("SIM_CLIENT_DELAY_S").ok().and_then(|v| v.parse::<f64>().ok()) {
            tokio::time::sleep(Duration::from_secs_f64(s)).await;
        }
        let r = match pace_mbit {
            _ if inner_mode.is_some() => {
                tokio::time::timeout(limit, inner::client(cli, inner_mode.as_deref().unwrap(), &hint, inner_sh.clone())).await
            }
            None => tokio::time::timeout(limit, perf::client(cli, bytes, 1)).await,
            Some(mbit) => tokio::time::timeout(limit, paced_client(cli, bytes, &hint, mbit, kill_s)).await,
        };
        let virt = t0.elapsed().as_secs_f64();
        // `SIM_LINGER_S=<s>`: keep the server (and any stranger) running this long after the client
        // ended, to read what the server does once its client is gone (T11, T13).
        if let Some(s) = std::env::var("SIM_LINGER_S").ok().and_then(|v| v.parse::<f64>().ok()) {
            tokio::time::sleep(Duration::from_secs_f64(s)).await;
        }
        // `SIM_SECOND_CLIENT=<at_s>`: once the first client has ended, a new client process (its own
        // connection-id streams) starts at that virtual time and sends one `SIM_SECOND_BYTES` object (default
        // 200 kB) within 60 s of virtual time: a client restart. Its fate is printed as `[SECOND] outcome= virt_s=`.
        if let Some(at) = std::env::var("SIM_SECOND_CLIENT").ok().and_then(|v| v.parse::<f64>().ok()) {
            let bytes2: usize = std::env::var("SIM_SECOND_BYTES").ok().and_then(|v| v.parse().ok()).unwrap_or(200_000);
            let wait = Duration::from_secs_f64(at).saturating_sub(t0.elapsed());
            tokio::time::sleep(wait).await;
            raptorpath::sim::set_stream_salt(1_000);
            let cfg = config::resolve(&peer(false)).unwrap().0;
            let r2 = tokio::time::timeout(Duration::from_secs(60), perf::client(cfg, bytes2, 1)).await;
            let outcome = match r2 {
                Err(_) => "virtual_limit".to_string(),
                Ok(Ok(())) => "ok".to_string(),
                Ok(Err(e)) => format!("err:{}", format!("{e:#}").replace(' ', "_")),
            };
            println!("[SECOND] outcome={outcome} virt_s={:.3}", t0.elapsed().as_secs_f64());
        }
        for (i, h) in strangers.into_iter().enumerate() {
            if h.is_finished() {
                let (at, res) = h.await.unwrap();
                println!("[STRANGER] i={i} done=1 virt_s={at:.3} outcome={}", res.map_or_else(|e| format!("err:{}", e.replace(' ', "_")), |_| "ok".into()));
            } else {
                println!("[STRANGER] i={i} done=0 virt_s=0 outcome=pending");
                h.abort();
            }
        }
        server.abort();
        let outcome = match r {
            Err(_) => "virtual_limit".to_string(),
            Ok(Ok(())) => "client_ok".to_string(),
            Ok(Err(e)) => format!("client_err:{}", format!("{e:#}").replace(' ', "_")),
        };
        (outcome, virt, net, wallchk)
    });
    drop(rt);
    std::fs::write(&out, net.trace()).unwrap();
    println!("{}", raptorpath::test_seams::bound_summary());
    println!("{}", raptorpath::test_seams::fullstore_summary());
    println!("{}", raptorpath::test_seams::place_window_summary());
    println!("{}", raptorpath::test_seams::place_excess_summary());
    println!("{}", raptorpath::test_seams::place_t_summary());
    println!("{}", raptorpath::gates::get().echo_line());
    let w =raptorpath::sim::witness();
    println!("[SIMW] rand_fills={} token_aead={}{wallchk}", w.rand_fills, w.token_aead);
    println!(
        "[SIM] seed={seed} outcome={outcome} virt_s={virt_s:.6} wall_s={:.3} events={}",
        wall0.elapsed().as_secs_f64(),
        net.events.load(Relaxed)
    );
}

/// Drops the two diagnostic fields that read the host, not the seed, so the
/// cross-OS log diff stays a determinism check once bbr_rs and the gate are the
/// default (ADR-0086): `[QCC]`'s `qcns=` (the wall-clock cost of the controller
/// read, ns) and `[CTLD]`'s `rxdrop<path>=` (the kernel socket drop counter,
/// Linux only). Other lines pass untouched.
fn host_independent(l: &str) -> String {
    if !(l.contains(" qcns=") || l.contains(" rxdrop")) {
        return l.to_string();
    }
    l.split_whitespace()
        .filter(|t| !(t.starts_with("qcns=") || (t.starts_with("rxdrop") && t.contains('='))))
        .collect::<Vec<_>>()
        .join(" ")
}

// ── Paced source ─────────────────────────────────────────────────────────
//
// `perf::client` hands the whole object to the memory TUN at once, and on the
// evicting seat nothing bounds the sender's intake, so every source symbol is
// emitted at one virtual instant: no ack, no loss sample and no age between
// the first and the last emission. `paced_client` feeds the same perf object
// protocol (`src/perf.rs`: magic, obj_id, chunk_idx, total, all big-endian;
// ack chunk index u32::MAX) at a fixed rate, so emission interleaves with
// acks the way a paced application does. Test-only: engine untouched.

const PERF_MAGIC: u16 = 0x5250;
const PERF_HDR: usize = 14;

fn perf_chunk(obj: u32, idx: u32, total: u32, len: usize) -> bytes::Bytes {
    let mut b = Vec::with_capacity(PERF_HDR + len);
    b.extend_from_slice(&PERF_MAGIC.to_be_bytes());
    b.extend_from_slice(&obj.to_be_bytes());
    b.extend_from_slice(&idx.to_be_bytes());
    b.extend_from_slice(&total.to_be_bytes());
    b.resize(PERF_HDR + len, 0xA5);
    b.into()
}

async fn await_ack(mem: &mut raptorpath::tun::MemTun, obj: u32) -> anyhow::Result<()> {
    loop {
        let p = mem.delivered.recv().await.ok_or_else(|| anyhow::anyhow!("delivery channel closed"))?;
        if p.len() >= PERF_HDR
            && p[..2] == PERF_MAGIC.to_be_bytes()
            && p[2..6] == obj.to_be_bytes()
            && p[6..10] == u32::MAX.to_be_bytes()
        {
            return Ok(());
        }
    }
}

/// Warm-up object (one chunk, acked), then one `nbytes` object fed at
/// `mbit` Mbit/s, then its ack. Chunk payload size as `perf::client`'s
/// (`chunk_payload_len`: 508 B symbols at Realtime, 1196 B otherwise, minus
/// the header).
async fn paced_client(
    cfg: raptorpath::net::PeerConfig,
    nbytes: usize,
    hint: &str,
    mbit: f64,
    kill_s: Option<f64>,
) -> anyhow::Result<()> {
    let plen = if hint == "realtime" { 508 - PERF_HDR } else { 1196 - PERF_HDR };
    let (tun, mut mem) = raptorpath::tun::TunInterface::memory(1500);
    let mut engine = tokio::spawn(raptorpath::net::run_with_tun(cfg, tun));
    let body = async {
        mem.feed.send(perf_chunk(0, 0, 1, 64)).await?;
        await_ack(&mut mem, 0).await?;
        let total = nbytes.max(1).div_ceil(plen) as u32;
        let dt_ns = ((plen + PERF_HDR) as f64 * 8.0 / (mbit * 1e6) * 1e9) as u64;
        let t0 = tokio::time::Instant::now();
        let mut left = nbytes.max(1);
        for i in 0..total {
            let due = t0 + Duration::from_nanos(dt_ns * i as u64);
            if due > tokio::time::Instant::now() {
                tokio::time::sleep_until(due).await;
            }
            let k = left.min(plen);
            left -= k;
            mem.feed.send(perf_chunk(1, i, total, k)).await?;
        }
        await_ack(&mut mem, 1).await
    };
    // `SIM_KILL_CLIENT_S`: tear the client's engine down at that virtual time (T13's killed client).
    let kill = async {
        match kill_s {
            Some(s) => tokio::time::sleep(Duration::from_secs_f64(s)).await,
            None => std::future::pending().await,
        }
    };
    tokio::select! {
        r = body => r,
        r = &mut engine => Err(anyhow::anyhow!("engine ended: {r:?}")),
        _ = kill => {
            engine.abort();
            Err(anyhow::anyhow!("client killed"))
        }
    }
}
