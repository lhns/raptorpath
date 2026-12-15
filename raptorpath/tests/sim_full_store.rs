//! Measurement harness for roadmap node `rec-defect-full-store-holes`
//! (`docs/derivations/full-store-holes.md`): a c8-like two-leg Bulk cell in
//! the deterministic simulator, written out as the VM battery's per-row logs
//! so `docs/derivations/bbrrs-c8-delay/waits.py` reads it unchanged.
//!
//! Not a gate: `#[ignore]`, run on demand, one row per invocation:
//!
//! ```text
//! FS_OUT=<dir> FS_ARM=<name> FS_SEED=42 FS_ENV="RWM_TEST_NACK_GAPS=64 ..." \
//!   RUSTFLAGS="--cfg tokio_unstable" cargo test --release -p raptorpath \
//!   --features sim,test-seams --test sim_full_store -- --ignored --nocapture row
//! ```
//!
//! The cell (VM c8 = leg 0 the c2 netem class, leg 1 the c3 class;
//! `tools/l1/lib.sh` `scenario_params`, `tools/l1/test_topo.sh`):
//! leg 0 100 Mbit/s, one-way 2 + U[0, 6) ms, loss 2.53 % in runs of mean 6.3
//! datagrams; leg 1 20 Mbit/s, one-way 15 + U[0, 10) ms, loss 4.76 % in runs of
//! mean 3.5, per-datagram Gilbert-Elliott (stored c8 `[TRUTH]` reads 6.3 and 3.5
//! datagrams lost per dropped GSO skb, medians of 12 BASE rows; netem's bursts are
//! ~2 skbs, so the VM's runs are about twice these); drop-tail queues of 1.25 MB
//! (netem's limit is 1000 skbs, several times that in bytes); the reverse direction
//! shaped and delayed alike, no loss. `FS_LEG0` / `FS_LEG1`, or `SIM_LEG<i>` in
//! `FS_ENV`, override. Differences from the VM by construction: GE per datagram, not
//! per skb; no reordering within a leg; 1 ms time steps; one process.
//! quinn's stock BBR reads b-hat = one packet per ms (about 10 Mbit/s) on every
//! leg (docs/derivations/quinn-bhat.md). Its ProbeRtt window is 4-6 datagrams
//! on leg 0, where the VM's is 256-729. Any result that depends on quinn's
//! ProbeRtt window or b-hat (leg death through the ProbeRtt chain, near-mark
//! stalls) is a simulator artifact on the stock controller.
//!
//! Output, in `FS_OUT`: `c8-100@def-<ARM>-s<seed>-r1-a1-{c.log,s.log,drv.out}`
//! (client sender's `[DIAG]`/`[SACKI]`, the data receiver's `[SUCC]`/`[LAT]`,
//! and `[TRUTH]` per leg from the sim trace), plus `...-all.log` (the whole
//! child log, with `[FSEAM]`).

mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

fn num_after(l: &str, key: &str) -> Option<u64> {
    let i = l.find(key)? + key.len();
    l[i..].split(|c: char| !c.is_ascii_digit()).next()?.parse().ok()
}

#[test]
#[ignore = "measurement harness (docs/derivations/full-store-holes.md), one row per run"]
fn row() {
    let out = std::path::PathBuf::from(std::env::var("FS_OUT").expect("FS_OUT"));
    let arm = std::env::var("FS_ARM").expect("FS_ARM");
    let seed: u64 = std::env::var("FS_SEED").ok().and_then(|v| v.parse().ok()).unwrap_or(42);
    let bytes: usize = std::env::var("FS_BYTES").ok().and_then(|v| v.parse().ok()).unwrap_or(600_000_000);
    let port: u16 = std::env::var("FS_PORT").ok().and_then(|v| v.parse().ok()).unwrap_or(47_700);
    let limit_s: u64 = std::env::var("FS_LIMIT_S").ok().and_then(|v| v.parse().ok()).unwrap_or(120);
    let mut env: Vec<(&'static str, String)> = vec![
        ("SIM_LEG0", std::env::var("FS_LEG0").unwrap_or_else(|_| "100,2,6,0.0253,1250000,6.3".into())),
        ("SIM_LEG1", std::env::var("FS_LEG1").unwrap_or_else(|_| "20,15,10,0.0476,1250000,3.5".into())),
        ("RWM_RTOBS", "1".into()),
        ("RWM_RDIAG", "1".into()),
        ("SIM_WALL_S", std::env::var("FS_WALL_S").unwrap_or_else(|_| "3000".into())),
    ];
    for kv in std::env::var("FS_ENV").unwrap_or_default().split_whitespace() {
        let (k, v) = kv.split_once('=').expect("FS_ENV K=V");
        env.push((Box::leak(k.to_string().into_boxed_str()), v.to_string()));
    }
    let r = run(&Scenario {
        seed,
        paths: 2,
        bytes,
        // `FS_HINT=realtime` / `auto` runs that named point (realtime at rho < 1 explicitly, auto at its preset); the default is Bulk (rho = 1).
        hint: match std::env::var("FS_HINT").as_deref() {
            Ok("realtime") => "realtime",
            Ok("auto") => "auto",
            _ => "bulk",
        },
        reliable: match std::env::var("FS_HINT").as_deref() {
            Ok("realtime") => Some(false), // ADR-0089: rho < 1 explicit (the preset is rho = 1 now)
            Ok("auto") => None,
            _ => Some(true),
        },
        loss: 0.0, // per leg, from SIM_LEG<i>
        jitter_ms: 0,
        limit_s,
        port,
        env,
    });
    println!("[FS] arm={arm} seed={seed} outcome={} virt_s={:.1} wall_s={:.1}", r.outcome, r.virt_s, r.wall_s);

    // Client sender: its [DIAG] ticks carry a source count above 1 (the
    // server's reply sender reads cum=1/... or 2/...); its [SACKI] counts thousands of
    // reports, the reply sender's a handful.
    let c: Vec<&str> = r
        .log
        .lines()
        .filter(|l| {
            (l.starts_with("[DIAG] t=") && num_after(l, "cum=").unwrap_or(0) > 100)
                || (l.starts_with("[SACKI] ") && num_after(l, "reports=").unwrap_or(0) >= 1000)
        })
        .collect();
    // Data receiver: the [SUCC] line with the most detected holes, every [LAT].
    let succ = r
        .log
        .lines()
        .filter(|l| l.starts_with("[SUCC] "))
        .max_by_key(|l| num_after(l, "det=").unwrap_or(0));
    let s: Vec<&str> = succ.into_iter().chain(r.log.lines().filter(|l| l.starts_with("[LAT] "))).collect();
    // [TRUTH] per leg from the trace: client-to-server datagrams queued or
    // dropped, and those dropped (loss or queue: both are wire loss on the VM).
    let mut eg = [0u64; 2];
    let mut lost = [0u64; 2];
    for l in r.trace.lines() {
        let w: Vec<&str> = l.split(' ').collect();
        if w.len() < 7 || w[1] != "TX" || w[2] != "c>s" {
            continue;
        }
        let leg = if w[3].ends_with(&format!(">{port}")) { 0 } else if w[3].ends_with(&format!(">{}", port + 1)) { 1 } else { continue };
        eg[leg] += 1;
        if w[6] == "drop_loss" || w[6] == "drop_queue" {
            lost[leg] += 1;
        }
    }
    let drv: String = (0..2)
        .map(|i| format!("    [TRUTH] leg={i} dev=sim{i} egress_dgrams={} x lost={} loss={:.6}\n", eg[i], lost[i], lost[i] as f64 / eg[i].max(1) as f64))
        .collect();
    std::fs::create_dir_all(&out).unwrap();
    let base = out.join(format!("c8-100@def-{arm}-s{seed}-r1-a1"));
    let w = |suf: &str, body: String| std::fs::write(format!("{}-{suf}", base.display()), body).unwrap();
    w("c.log", c.join("\n") + "\n");
    w("s.log", s.join("\n") + "\n");
    w("drv.out", format!("[FS] outcome={} virt_s={:.3}\n{drv}", r.outcome, r.virt_s));
    w("all.log", r.log.clone());
    if std::env::var_os("FS_TRACE").is_some() {
        w("trace.txt", r.trace.clone());
    }
    println!("{drv}");
    assert!(r.outcome == "client_ok", "row did not complete: {}", r.outcome);
}
