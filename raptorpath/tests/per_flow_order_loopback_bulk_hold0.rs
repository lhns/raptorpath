//! ADR-0097, Bulk hint with order_hold_s = 0, two paths (at one path Bulk packs one packet per symbol and the hole fills before its flow sends again): the engine reads H as a number, not the hint (each hint at the other end of the dial).
//! See `common/pfo_rig.rs`.
//!
//! Needs `--features test-seams`.

#[path = "common/pfo_rig.rs"]
mod pfo_rig;

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn bulk_n2_with_h_0_lets_a_flow_pass_its_own_gap() {
    let g = pfo_rig::run("bulk", 2, Some(0.0)).await;
    pfo_rig::assert_hold_zero(&g);
}
