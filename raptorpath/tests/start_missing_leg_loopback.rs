//! rel-start-with-missing-path, engine level on loopback (ADR-0089; implementation brief section 4, row 3): leg 1's
//! client peer is a relay that drops everything until t = 20 s. Both in-process engines start on leg 0 within
//! T_a + T_hs, leg 1 is unjoined (no placement, not counted) until it comes up, joins within T_a + T_hs of coming
//! up, and carries traffic after. The assertions are those of sim row `start_leg_1_down_*` with 500 ms of wall
//! clock on each bound, read from the `[START]` lines through `test_seams::start_lines`. Red on main: the
//! client ends after quinn's idle timeout ("timed out") and the server never starts its engine.
//!
//! Needs `--features test-seams`.

#[path = "common/loopback.rs"]
mod loopback;

use loopback::in_process::{cfgs, ports, resolve, start_server};
use loopback::spawn_gated_relay;
use raptorpath::perf;
use std::time::Duration;

/// T_a, ms (`REJOIN_T_A`).
const T_A_MS: u64 = 2_000;
/// T_hs on loopback plus the 500 ms of wall-clock slack, ms.
const T_HS_MS: u64 = 500 + 250;

fn field(line: &str, key: &str) -> Option<u64> {
    line.split(' ').find_map(|t| t.strip_prefix(key)).and_then(|v| v.parse().ok())
}

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn leg_1_down_until_20_s_both_ends_start_on_leg_0_and_leg_1_joins_when_it_comes_up() {
    // The pacer reads its env at the first engine's start: 8 Mbit/s for 30 MB keeps the transfer past 20 s.
    std::env::set_var("RWM_PERF_RATE_MBIT", "8");
    let _ = rustls::crypto::ring::default_provider().install_default();
    let (s, mut c) = cfgs(&ports(2), "bulk", true);
    let srv_pc = resolve(&s);
    let binds = srv_pc.bind_addrs.clone();
    let srv = start_server(srv_pc, "start with a missing leg").await;
    let relay = spawn_gated_relay(binds[1], Duration::from_secs(20));
    c.peer = Some(vec![binds[0].to_string(), relay.addr.to_string()]);
    let cli_pc = resolve(&c);
    tokio::time::timeout(Duration::from_secs(150), perf::client(cli_pc, 30_000_000, 1))
        .await
        .expect("the transfer timed out (150 s)")
        .expect("the client failed");
    srv.abort();

    let lines = raptorpath::test_seams::start_lines();
    let go = |side: &str| {
        lines
            .iter()
            .find(|l| l.starts_with("[START] ") && l.contains(&format!("side={side} ")) && l.contains(" joined="))
            .unwrap_or_else(|| panic!("no [START] line for side {side}: {lines:?}"))
            .clone()
    };
    for side in ["c", "s"] {
        let l = go(side);
        assert!(l.contains(" joined=0 ") && l.ends_with("unjoined=1"), "side {side} did not start on leg 0 alone: {l}");
        let t = field(&l, "t_ms=").unwrap();
        assert!(t <= T_A_MS + T_HS_MS, "side {side}: the start took {t} ms, bound {} ms: {l}", T_A_MS + T_HS_MS);
        let join = lines
            .iter()
            .find(|l| l.starts_with("[START] join ") && l.contains(&format!("side={side} ")) && l.contains("leg=1 "))
            .unwrap_or_else(|| panic!("side {side}: leg 1 never joined: {lines:?}"));
        let at = field(join, "t_ms=").unwrap();
        assert!((18_500..=20_000 + T_A_MS + T_HS_MS + 1_000).contains(&at), "side {side}: leg 1 joined at {at} ms: {join}");
        if side == "c" {
            let k = field(join, "attempts=").unwrap();
            assert!(k >= 9, "leg 1 made {k} attempts in the 20 s outage: {join}");
        }
    }
    let n = relay.after_open.load(std::sync::atomic::Ordering::Relaxed);
    assert!(n > 100, "leg 1 carried {n} datagrams after the join");
}

/// A late refusal ends the start with its own error (ADR-0089 decision 5). The client starts before its server; its
/// first attempt is released at T_a; the server then comes up with another pre-shared key and refuses the next
/// attempt. Main fails at once with the refusal; the client must not redial until T_end and lose the cause.
#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn a_late_refusal_fails_fast_with_its_real_error() {
    // The gates read their env once per process: the same pacer as the other row, whichever runs first.
    std::env::set_var("RWM_PERF_RATE_MBIT", "8");
    let _ = rustls::crypto::ring::default_provider().install_default();
    let port = loopback::free_port();
    let (mut s, c) = cfgs(&[port], "bulk", true);
    let dir = std::env::temp_dir().join(format!("rp-late-refusal-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let key = dir.join("key");
    std::fs::write(&key, "ab".repeat(32)).unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&key, std::fs::Permissions::from_mode(0o600)).unwrap();
    }
    s.insecure = None;
    s.psk_file = Some(key.to_string_lossy().into_owned());
    let (tun, _mem) = raptorpath::tun::TunInterface::memory(1500);
    let t0 = std::time::Instant::now();
    let client = tokio::spawn(raptorpath::net::run_with_tun(resolve(&c), tun));
    // After the first attempt's release (T_a = 2 s), before the second one's retransmissions give up.
    tokio::time::sleep(Duration::from_millis(3_000)).await;
    let srv = start_server(resolve(&s), "late refusal").await;
    let r = tokio::time::timeout(Duration::from_secs(20), client).await.expect("the client waited out T_end").unwrap();
    let e = format!("{:#}", r.expect_err("the keyed server refuses the insecure client"));
    srv.abort();
    let _ = std::fs::remove_dir_all(&dir);
    assert!(!e.contains("no leg joined"), "the refusal's cause was lost: {e}");
    assert!(t0.elapsed() < Duration::from_secs(15), "the refusal took {:?}: {e}", t0.elapsed());
    println!("[LATE-REFUSAL] after {:?}: {e}", t0.elapsed());
}
