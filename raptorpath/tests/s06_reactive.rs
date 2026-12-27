//! ADR-0079 / S06: retransmission is reactive only. Per-seq, from the
//! `test-seams` trace (`src/test_seams.rs`), never inferred from counters.
//!
//! T2 `stalled_blocker_recovered_by_nack` (red on main: copies of k go out
//! through the slot path). It gates in the deterministic sim now
//! (`sim_s06_nack.rs`); this loopback version is record-only (`#[ignore]`,
//! 9/10 on the candidate: a decode fill of k, not a NACK).
//! The T3 `past_deadline_blocker_*` cells ran on the evicting (rho < 1) seat and
//! went with it (ADR-0098).
//!
//! Needs `--features test-seams`; run with `--test-threads=1`.

#[path = "common/gauge.rs"]
mod gauge;
#[path = "common/loopback.rs"]
mod loopback;

use gauge::{numeric_prefix, raw_field};

/// The seq under test: far enough in that ε̂ is warm, early enough that every
/// run reaches it.
const K: &str = "2000";
/// Seeded i.i.d. ~2.4 % loss; one-way 10 ms, so RTT >= 20 ms.
const CELL: &str = "custom:40;10;0;2.5;100";
const SRTT_MIN_US: u64 = 20_000;
/// `HOLE_NACK_REFRESH_MAX` (`net/mod.rs`).
const HOLE_REFRESH_MAX_US: u64 = 100_000;
/// Scheduling slack on a loaded host.
const SLACK_US: u64 = 50_000;

#[derive(Debug, Clone)]
struct Ev {
    ev: String,
    n: u64,
    site: String,
    dropped: bool,
    t: u64,
}

fn events(log: &str) -> Vec<Ev> {
    let num = |l: &str, k: &str| {
        raw_field(l, k).and_then(|v| numeric_prefix(v).parse::<u64>().ok()).unwrap_or(0)
    };
    log.lines()
        .filter(|l| l.contains("[TSEAM] "))
        .map(|l| Ev {
            ev: raw_field(l, "ev=").unwrap_or("").to_string(),
            n: num(l, "n="),
            site: raw_field(l, "site=").unwrap_or("").to_string(),
            dropped: raw_field(l, "dropped=") == Some("1"),
            t: num(l, "t_us="),
        })
        .collect()
}

fn max_field(log: &str, key: &str) -> u64 {
    log.split_whitespace()
        .filter_map(|t| t.strip_prefix(key))
        .filter_map(|v| numeric_prefix(v).parse::<u64>().ok())
        .max()
        .unwrap_or_else(|| panic!("`{key}` never appeared in the log"))
}

fn first(evs: &[Ev], name: &str) -> Option<Ev> {
    evs.iter().find(|e| e.ev == name).cloned()
}

// ── T2 ──────────────────────────────────────────────────────────────────

/// Reliable seat, N = 1, Auto (slots exist), warm ε̂. k's original and its
/// first resend are swallowed on the wire. A stalled blocker must be
/// recovered by the NACK path alone: no copy of k goes out through a
/// proactive slot, and the NACK resends are spaced by the clock.
#[test]
#[ignore = "records, does not gate: T2 gates in sim_s06_nack.rs (deterministic); this loopback run reads 9/10 on the candidate"]
fn stalled_blocker_recovered_by_nack() {
    let drop = ("RWM_TEST_TS_DROP", "first:2");
    let seq = ("RWM_TEST_TS_SEQ", K);
    let diag = [("RWM_DIAG", "1"), ("RUST_LOG", "raptorpath=info")];
    let cli_env = [
        ("RWM_L0_NETEM", CELL),
        ("RWM_L0_SEED", "42"),
        seq,
        drop,
    ];
    let srv_env = [seq];
    let (cli, srv) = loopback::transfer(loopback::Transfer {
        env: &diag,
        client_env: &cli_env,
        server_env: &srv_env,
        hint: "auto",
        bytes: "12000000",
        runs: "1",
        ..Default::default()
    });
    let sent = events(&cli);
    let rx = events(&srv);
    let t0 = first(&sent, "send").unwrap_or_else(|| panic!("k={K} was never sent:\n{cli}")).t;
    let fill = first(&rx, "fill").unwrap_or_else(|| panic!("the receiver never got k={K}:\n{srv}"));

    let sends: Vec<&Ev> = sent.iter().filter(|e| e.ev == "send").collect();
    let copies = sends.iter().filter(|e| e.n > 1 && e.site == "single").count();
    let nacks: Vec<&&Ev> = sends.iter().filter(|e| e.site == "batch" && e.t <= fill.t).collect();
    let taper = max_field(&cli, "taper=");
    let pslot = max_field(&cli, "pslot=");
    println!(
        "[s06 T2] sends of k: {} (copies via slot path {copies}, NACK/sweep resends before fill {}), \
         taper={taper} pslot={pslot}, stall {} us",
        sends.len(),
        nacks.len(),
        fill.t.saturating_sub(t0)
    );

    // Witness: slots were being taken, so a copy WAS possible.
    assert!(pslot > 0, "no proactive slot was taken: the test cannot see a copy");
    // The absolute claim.
    assert_eq!(copies, 0, "a proactive slot sent {copies} copies of the stalled blocker");
    assert_eq!(taper, 0, "taper={taper}");
    // NACK(k) >= 1 within the time threshold (9/8 x an SRTT bounded at
    // 200 ms) plus one hole-refresh period.
    // A decode fill of k is a pass only with its witness: the receiver's
    // `fill` event for k (asserted above, `fill` unwrapped) and NO delivered
    // source send of k before it (every send of k before the fill was
    // swallowed by the seam), so only the decoder can have produced k.
    let delivered_before_fill = sends.iter().any(|e| !e.dropped && e.t <= fill.t);
    let Some(first_nack) = nacks.first() else {
        assert!(
            !delivered_before_fill,
            "k={K} filled with no NACK resend, yet a delivered send of k preceded the fill:              not a decode fill, and a NACK resend is required"
        );
        println!("[s06 T2] k filled by the decoder (witness: fill event, no delivered send of k before it)");
        return;
    };
    let bound = 200_000 * 9 / 8 + HOLE_REFRESH_MAX_US + SLACK_US;
    assert!(
        first_nack.t.saturating_sub(t0) <= bound,
        "first NACK resend {} us after the original, bound {bound}",
        first_nack.t.saturating_sub(t0)
    );
    // At most one resend per SRTT over the stall T.
    let stall = fill.t.saturating_sub(t0);
    let cap = stall.div_ceil(SRTT_MIN_US) + 1;
    assert!(
        (nacks.len() as u64) <= cap,
        "{} NACK resends of k over a {stall} us stall, cap {cap}",
        nacks.len()
    );
}
