//! Mixed retention config, deterministically (ADR-0082): a Realtime client
//! (the evicting seat, ρ < 1) sends to a Bulk server (ρ = 1) over one path
//! with 2.5 % client-to-server loss, seed 42, 6 MB. Each end resolves its own
//! retention from its own config (`net/mod.rs` `recv_window_reliable =
//! window_reliable`), so the Bulk server's receiver runs the never-pass
//! reorder buffer on a stream whose sender evicts and sheds. Run with
//! `RUSTFLAGS="--cfg tokio_unstable" cargo test -p raptorpath --features sim,test-seams --test sim_mixed_rho`.
//!
//! Liveness is read on the sender's final cumulative ack (`[DIAG] cum=`),
//! not on completion: at ρ < 1 the perf server needs every chunk, which the
//! contract does not promise.

mod sim_support;
use sim_support::{run, ChildRun, Scenario};

#[test]
fn child() {
    sim_support::child();
}

static ONE_AT_A_TIME: std::sync::Mutex<()> = std::sync::Mutex::new(());

/// Client (data sender) at Realtime, rho < 1; server (data receiver) at `srv_hint`, rho = 1 for bulk and rho < 1 for realtime.
fn pair(srv_hint: &str, port: u16) -> ChildRun {
    let _g = ONE_AT_A_TIME.lock().unwrap_or_else(|e| e.into_inner());
    let sc = Scenario {
        seed: 42,
        paths: 1,
        bytes: 6_000_000,
        hint: "realtime",
        // ADR-0090: Realtime defaults to rho = 1, so the rho < 1 sender is set explicitly.
        reliable: Some(false),
        loss: 0.025,
        jitter_ms: 4,
        limit_s: 40,
        port,
        env: vec![("SIM_SRV_HINT", srv_hint.to_string()), ("SIM_SRV_RELIABLE", (srv_hint == "bulk").to_string())],
    };
    run(&sc)
}

/// The data sender's final `(src, cumulative ack)` from `[DIAG] cum=src/cod/ack`,
/// on the line with the largest src (as `sim_shed_reach::final_cum_ack`).
fn final_cum_ack(r: &ChildRun) -> (u64, u64) {
    let cum = |l: &str| -> Option<(u64, u64)> {
        let c = l.split(' ').find_map(|w| w.strip_prefix("cum="))?;
        let v: Vec<u64> = c.split('/').filter_map(|x| x.parse().ok()).collect();
        (v.len() == 3).then(|| (v[0], v[2]))
    };
    r.log
        .lines()
        .filter(|l| l.starts_with("[DIAG]"))
        .filter_map(cum)
        .fold(None, |best: Option<(u64, u64)>, c| match best {
            Some(b) if b.0 > c.0 => Some(b),
            _ => Some(c),
        })
        .expect("no [DIAG] cum= line")
}

/// The pair of the proposed roadmap node `rec-mixed-rho-stall`: a Realtime sender against a Bulk
/// receiver. The pre-ADR-0086 machine (tag `archive/bl-machine`) evicted and shed against the
/// never-pass receiver and stalled the frontier for good; on the default (bbr_rs plus the gate)
/// the same pair completes (client_ok in about 1.7 s virtual, measured), because back-pressure at
/// intake means nothing is evicted. This asserts the completion on the default.
#[test]
fn mixed_realtime_sender_bulk_receiver_completes_on_the_default() {
    let r = pair("bulk", 47_600);
    let (src, ack) = final_cum_ack(&r);
    println!("mixed (realtime -> bulk): outcome={} virt_s={:.2} src={src} ack={ack}", r.outcome, r.virt_s);
    assert!(src > 0, "the data sender sent nothing");
    assert_eq!(r.outcome, "client_ok", "the mixed pair did not complete (src={src} ack={ack})");
}

/// Control: the same sender against a matched Realtime receiver, on the default
/// machine (ADR-0086). The matched pair completes: client_ok. `final_cum_ack` is
/// NOT the assertion here: the default finishes in about 1.7 s virtual, before the
/// sender's last 250 ms `[DIAG]` tick, so the last line it reads is mid-run
/// (src 11851 of 12147, ack 11420 measured). Measured 2x2 of controller {bbr, bbr_rs}
/// x gate {0, 1}, matched receiver, seed 42: only bbr_rs with the gate completes
/// (client_ok, 1.66 s); the other three run to the 40 s limit with ack == src at the
/// last tick (the legacy reading this test used to take). Back-pressure at intake
/// means nothing is evicted, so the never-pass frontier has nothing to wait for.
#[test]
fn control_matched_realtime_completes_on_the_default() {
    let r = pair("realtime", 47_610);
    let (src, ack) = final_cum_ack(&r);
    println!("matched (realtime -> realtime): outcome={} virt_s={:.2} src={src} ack={ack}", r.outcome, r.virt_s);
    assert!(src > 0, "the data sender sent nothing");
    assert_eq!(r.outcome, "client_ok", "the matched pair did not complete (src={src} ack={ack})");
    assert!(ack <= src, "the ack ({ack}) is past the source count ({src})");
}
