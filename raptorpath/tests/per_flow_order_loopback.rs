//! ADR-0096 / ADR-0097, Realtime hint (the packer packs several packets per symbol), order_hold_s = 0 (the named point is H = inf), one path: per-flow delivery order through two in-process engines. See `common/pfo_rig.rs`.
//!
//! Needs `--features test-seams`.

#[path = "common/pfo_rig.rs"]
mod pfo_rig;

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn realtime_n1_other_flows_pass_a_hole_and_a_flow_passes_its_own_gap() {
    let g = pfo_rig::run("realtime", 1, Some(0.0)).await;
    pfo_rig::assert_hold_zero(&g);
    pfo_rig::assert_cross_flow_overtake(&g);
}
