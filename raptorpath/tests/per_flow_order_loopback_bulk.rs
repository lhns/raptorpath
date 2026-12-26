//! ADR-0096 / ADR-0097, Bulk hint, H = inf at the named point, one path: per-flow delivery order through two in-process engines. See `common/pfo_rig.rs`.
//!
//! Needs `--features test-seams`.

#[path = "common/pfo_rig.rs"]
mod pfo_rig;

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn bulk_n1_other_flows_pass_a_hole_and_each_flow_keeps_its_order() {
    let g = pfo_rig::run("bulk", 1, None).await;
    pfo_rig::assert_strict(&g);
    pfo_rig::assert_cross_flow_overtake(&g);
}
