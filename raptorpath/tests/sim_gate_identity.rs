//! The hand-off gate's instruments take no decision: with the gate on, the
//! L0 sim's net trace is byte-identical with `RWM_DIAG` on and off, for the
//! gate alone and with its default-off variants F1 and F2 (paper §6.8). The
//! gauges, the window state and the `[HOFF]`-only counters ride `RWM_DIAG`
//! (branch gate-cpu); a gauge that leaked into a decision breaks this.
//! The scenarios close the gate (`hand_bind` up to about 0.8) on one and two
//! paths, Bulk, Auto and Realtime at ρ = 1.
mod sim_support;
use sim_support::{run, Scenario};

#[test]
fn child() {
    sim_support::child();
}

fn scenarios() -> Vec<(&'static str, Scenario)> {
    let s = |hint: &'static str, paths: u16, bytes: usize, port: u16| Scenario {
        bytes,
        hint,
        limit_s: 40,
        ..Scenario::basic(42, paths, port)
    };
    vec![
        ("bulk_1p", s("bulk", 1, 8_000_000, 47_800)),
        ("bulk_2p_slow", Scenario { env: vec![("SIM_SLOW_MBIT", "8".into())], ..s("bulk", 2, 8_000_000, 47_810) }),
        ("auto_1p", s("auto", 1, 6_000_000, 47_820)),
        ("rtrel_2p", Scenario { reliable: Some(true), ..s("realtime", 2, 6_000_000, 47_830) }),
    ]
}

#[test]
fn gate_traces_do_not_depend_on_diag() {
    let arms: [(&str, &[(&'static str, &str)]); 3] = [
        ("gate", &[]),
        ("f1", &[("RWM_HOFF_TIMER_WANTED", "1")]),
        ("f2", &[("RWM_HOFF_TIMER_FOLLOW", "1")]),
    ];
    for (name, sc) in scenarios() {
        for (arm, extra) in arms {
            let trace = |diag: &str| {
                let mut sc = sc.clone();
                sc.env.push(("RWM_HOFF_GATE", "1".into()));
                sc.env.push(("RWM_DIAG", diag.into()));
                sc.env.extend(extra.iter().map(|(k, v)| (*k, v.to_string())));
                let r = run(&sc);
                assert_eq!(r.outcome, "client_ok", "{name}/{arm} DIAG={diag}");
                r.trace
            };
            let (on, off) = (trace("1"), trace("0"));
            assert!(!on.is_empty());
            assert!(on == off, "{name}/{arm}: the net trace differs with RWM_DIAG on and off");
        }
    }
}
