//! The receiver's per-message hold evaluation (`shed_recv_hold`, counted by
//! `[SHEDH] evals=`) never runs at rho = 1: the reliable reorder buffer never
//! expires a hole, so there is no hold to set. It runs only while an
//! expirable entry is buffered (rho < 1). The gauge is wired: before the guard
//! this arm read evals > 0 on every message. (No evicting-seat control here:
//! that seat's loopback is quarantined as a load flake, ADR-0080.)
//!
//!   cargo test --release --test shedh_rho1_reachability

#[path = "common/gauge.rs"]
mod gauge;
#[path = "common/loopback.rs"]
mod loopback;

use gauge::{last_line, u64_field};

const ARM: [(&str, &str); 2] = [("RWM_DIAG", "1"), ("RUST_LOG", "raptorpath=info")];

fn shedh_evals() -> u64 {
    let (_cli, srv) = loopback::transfer(loopback::Transfer {
        env: &ARM,
        bytes: "3000000",
        runs: "2",
        srv_tag: Some("[SHEDH]"),
        ..Default::default()
    });
    let line = last_line(&srv, "[SHEDH]").expect("the server never emitted [SHEDH]");
    println!("[shedh-rho1] {line}");
    u64_field(line, "evals=")
}

#[test]
fn no_hold_evaluation_at_rho_1() {
    assert_eq!(shedh_evals(), 0, "the hold ran at rho = 1");
}
