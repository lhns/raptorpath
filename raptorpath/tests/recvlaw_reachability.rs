//! The receiver-seat request law (paper §7.6) is gone (untangle U1; code kept
//! at tag `pre-untangle`). What stays is the control's reading: no receiver
//! builds a request, the sender serves none, and the per-seq SACK->gap
//! producer is what recovers holes (`[FCAUSE] gap_data > 0`).

#[path = "common/gauge.rs"]
mod gauge;
#[path = "common/loopback.rs"]
mod loopback;

use gauge::{field, u64_field};

/// The base arm. `RWM_DIAG` carries `[REQ]`, `[REQS]`, `[LATE]`, `[FCAUSE]`
/// and `[RFA]`; no gate here changes a law.
const ARM: [(&str, &str); 2] = [
    ("RWM_DIAG", "1"),
    ("RUST_LOG", "raptorpath=info"),
];

/// One loopback transfer under `extra`. Returns `(sender log, receiver log)`:
/// the arm has a seat at each end, and a one-sided reading cannot tell
/// "never built" from "never served". Clause 5 is `run_perf_client`'s
/// success assertion — a request law that touched `sack_tx` would wedge the
/// sender's flow control. The receiver log is taken once a `[REQ]` readout
/// post-dating the transfer landed.
fn run(paths: usize, netem: Option<&str>, bytes: &str, extra: &[(&str, &str)]) -> (String, String) {
    let mut env = ARM.to_vec();
    env.extend_from_slice(extra);
    loopback::transfer(loopback::Transfer {
        paths,
        env: &env,
        client_env: &loopback::shaped(netem),
        bytes,
        srv_tag: Some("[REQ] "),
        ..Default::default()
    })
}

// ── READERS ─────────────────────────────────────────────────────────────

fn last_with<'a>(log: &'a str, pat: &str) -> &'a str {
    gauge::require(
        log,
        pat,
        "the gauge is unreachable, which is the DEAD-GAUGE reading this test \
         exists to fail on",
    )
}

/// The sender's serving seat reads the arm off `[REQS] on=`; it is never live.
fn assert_gates(cli: &str) {
    let r = last_with(cli, "[REQS] ");
    assert_eq!(
        field(r, "on="),
        "0",
        "sender: the serving seat resolved a live arm:\n{r}"
    );
}

// ── The control ─────────────────────────────────────────────────────────

/// Nothing is built, nothing is served, and the shipped gap machinery
/// recovers holes.
#[test]
fn the_control_builds_no_request_and_the_gap_producer_is_what_recovers() {
    let (cli, srv) = run(2, Some("c2,c3"), "24000000", &[]);
    assert_gates(&cli);

    let req = last_with(&srv, "[REQ] ");
    println!("[recvlaw-reach] CTL receiver {req}");
    assert_eq!(field(req, "on="), "0", "{req}");
    assert_eq!(field(req, "rank="), "0", "{req}");
    assert_eq!(
        u64_field(req, "sent="),
        0,
        "the CONTROL built a RepairRequest — the arm is not absent: {req}"
    );
    assert_eq!(u64_field(req, "spans="), 0, "{req}");

    let reqs = last_with(&cli, "[REQS] ");
    println!("[recvlaw-reach] CTL sender {reqs}");
    assert_eq!(field(reqs, "on="), "0", "{reqs}");
    assert_eq!(
        u64_field(reqs, "served="),
        0,
        "the CONTROL served a request — the consumer is not disarmed: {reqs}"
    );
    assert_eq!(
        field(reqs, "wa1_none_frac="),
        "-",
        "an absent fraction renders `-`, never 0: {reqs}"
    );

    // Clause 2: the per-seq SACK→gap producer is the shipped recovery path;
    // a control with `gap_data = 0` would make clause 4 vacuous.
    let fc = last_with(&cli, "[FCAUSE] ");
    println!("[recvlaw-reach] CTL {fc}");
    assert!(
        u64_field(fc, "gap_data=") > 0,
        "[FCAUSE] gap_data = 0 on the CONTROL over a c2,c3-lossy dual transfer \
         — the shipped gap producer never fired, so the treatment arm's \
         `gap_data → 0` would prove nothing:\n{fc}"
    );
}
