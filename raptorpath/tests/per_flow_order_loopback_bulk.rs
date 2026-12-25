//! ADR-0096, Bulk hint: per-flow delivery order through two
//! in-process engines. See `common/pfo_rig.rs`. Red on main: tunnel-wide order never lets a packet pass the hole.
//!
//! Needs `--features test-seams`.

#[path = "common/pfo_rig.rs"]
mod pfo_rig;

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn bulk_other_flows_pass_a_hole_and_each_flow_keeps_its_order() {
    pfo_rig::run("bulk").await;
}
