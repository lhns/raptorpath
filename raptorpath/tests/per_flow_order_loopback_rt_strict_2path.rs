//! ADR-0097, Realtime hint with order_hold_s = inf, two paths: the engine reads H as a number, not the hint (each hint at the other end of the dial).
//! See `common/pfo_rig.rs`.
//!
//! Needs `--features test-seams`.

#[path = "common/pfo_rig.rs"]
mod pfo_rig;

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn realtime_n2_with_h_inf_keeps_each_flow_in_order() {
    let g = pfo_rig::run("realtime", 2, Some(f64::INFINITY)).await;
    pfo_rig::assert_strict(&g);
}
