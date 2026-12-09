//! The `×N` deletion (`RWM_SUM_CAP`, paper §6.1) routes end to end
//! (`docs/measurement-discipline.md` rule 1; the law arithmetic is pinned in
//! the store-cap benches and `formula_agreement`). The test proves: the gate
//! resolves and is echoed; no new constant reaches the mechanism (the pool
//! keeps its shipped knee/gain/boot); and a window-reliable loopback
//! completes — a real liveness check, since a starved admission gate would
//! hang.
//! Loopback has one path, so the pooled law is not engaged; this checks that
//! the N = 1 chain is untouched, and the multipath effect is a bench and VM
//! question. One test function: the gates are process-global env.

#[path = "common/loopback.rs"]
mod loopback;

use std::time::Duration;

use loopback::in_process::{cfgs, ports, resolve, run};

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn sum_cap_routes_and_the_loopback_completes() {
    let _ = rustls::crypto::ring::default_provider().install_default();

    std::env::set_var("RWM_SUM_CAP", "1");
    let g = raptorpath::gates::RuntimeGates::resolve();

    // ── 1. The gate resolves, and is scrapeable ──────────────────────────
    assert!(g.sum_cap, "RWM_SUM_CAP must resolve ON for this test");
    assert!(
        g.echo_line().contains("RWM_SUM_CAP=1"),
        "the arm's [GATES] echo must NAME the gate with its ON value: {}",
        g.echo_line()
    );
    // The Σ-set is not a dial: `RWM_SUM_CAP` changes the MULTIPLIER, and the
    // SET is the channel's membership unconditionally (plan 2b retired
    // `RWM_STORE_CAP_UNIFIED`), so no arm can move it.
    assert!(
        !g.echo_line().contains("RWM_STORE_CAP_UNIFIED"),
        "the retired Σ-set gate must not reappear on the echo: {}",
        g.echo_line()
    );

    // ── 2. No new constant reached the mechanism ─────────────────────────
    assert_eq!(g.infl_cap, 0, "this arm must not set RWM_INFL_CAP");
    assert!(
        g.infl_bdp.is_none(),
        "this arm must not set RWM_INFL_BDP: {:?}",
        g.infl_bdp
    );
    // The corrected law is the old expression minus one factor: every other
    // symbol must be untouched, so the gain and knee are identical on both
    // arms and cancel out of the comparison rather than confounding it.
    assert_eq!(g.store_path_pool, 2048, "the ×N deletion must not re-fit the knee");
    assert!(
        (g.store_gain - 2.0).abs() < 1e-12,
        "the ×N deletion must not re-fit the gain"
    );
    assert_eq!(
        g.store_boot, 128,
        "the ×N deletion must not carry the boot cap's derived value — paper §6.2 \
         records that as DERIVED and NOT SHIPPED, blocked on the cliff"
    );
    assert!(
        g.echo_line().contains("RWM_STORE_GAIN=2")
            && g.echo_line().contains("RWM_STORE_PATH_POOL=2048")
            && g.echo_line().contains("RWM_STORE_BOOT=128"),
        "the echo must carry the untouched pool constants: {}",
        g.echo_line()
    );

    // ── 3. Routing, executed ─────────────────────────────────────────────
    let (s, c) = cfgs(&ports(1), "bulk", true);
    let (srv, cli) = (resolve(&s), resolve(&c));
    assert!(srv.window_reliable);

    // A pool the deletion under-provisioned stalls the sender, so this
    // timeout is the liveness check, not a formality.
    run(
        srv,
        cli,
        2_000_000,
        2,
        Duration::from_secs(120),
        "sum-cap loopback timed out — the corrected pool law starved the admission gate",
    )
    .await;
}
