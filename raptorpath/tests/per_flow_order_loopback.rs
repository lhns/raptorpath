//! ADR-0096, Realtime hint (the packer packs several packets per symbol): per-flow delivery order through two
//! in-process engines. See `common/pfo_rig.rs`. Red on main: tunnel-wide order never lets a packet pass the hole.
//!
//! Needs `--features test-seams`.

#[path = "common/pfo_rig.rs"]
mod pfo_rig;

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn realtime_other_flows_pass_a_hole_and_each_flow_keeps_its_order() {
    pfo_rig::run("realtime").await;
}
