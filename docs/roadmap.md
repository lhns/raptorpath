# Roadmap

**Status: draft. Ratings are not yet confirmed by the owner. The forward order follows the law ledger (status §55): correctness first, inputs before the laws that read them.**

Tech tree of the Raptorpath work: what is done, what failed, what comes next. Everything between the
`GENERATED` markers is rebuilt from `docs/roadmap/nodes.yaml`; do not edit it by hand.

## How to update

1. Edit `docs/roadmap/nodes.yaml` (the one source of truth; fields and enums: `tools/roadmap/skill/schema.md` and `docs/roadmap/NODE-SCHEMA.md`, names and kinds: `docs/roadmap/tech-tree.yaml`).
2. Run `python tools/roadmap/build.py` to rewrite the generated regions below.
3. Run `python tools/roadmap/check.py`; it fails on dangling edges, cycles, bad enums, a rating without a quoted verdict, a recorded field no page shows, and stale pages.
4. Tests for the tools: `python tools/roadmap/test_wrappers.py` and `python -m unittest discover -s tools/roadmap/skill/scripts/tests`.

Text outside the markers is hand-written and is preserved by the build. The scripts are a vendored copy of the design-skills `tech-tree` skill (`tools/roadmap/skill/VERSION`). Work reviewed and left out of the tree: [dropped.md](roadmap/dropped.md).

## Legend

<!-- BEGIN GENERATED: legend -->
```mermaid
flowchart TB
    %% legend
    subgraph lg_g0["Done: colour is the rating"]
        direction LR
        lg_s0["✔ very successful"]
        lg_s1["✔ successful, or fixed"]
        lg_s2["✔ mixed"]
        lg_s3["✔ bad (regression)"]
        lg_s4["✔ done, not rated"]
    end
    subgraph lg_g1["Closed"]
        direction LR
        lg_s5["✖ dead end"]
        lg_s6["↷ superseded"]
    end
    subgraph lg_g2["Open: colour is the state"]
        direction LR
        lg_s7["▶ in progress"]
        lg_s8["⏳ built, waiting"]
        lg_s9["○ next"]
        lg_s10["⛔ blocked"]
        lg_s11["⏸ parked"]
        lg_s12>"⚠ open, never rated"]
    end
    subgraph lg_shape["Shape: kind"]
        direction LR
        lg_k0[/"○ law"/]
        lg_k1["○ mechanism"]
        lg_k2["○ instrument"]
        lg_k3["○ infra"]
        lg_k4["○ research"]
        lg_k5["○ simplification"]
        lg_k6>"⚠ defect-verdict"]
        lg_k7{{"○ user-decision (open,<br/>not drawn)"}}
        lg_k8{{"✔ user-decision<br/>(decided)"}}
    end
    subgraph lg_edge["Arrow (in the trees every arrow points down, forward in time)"]
        direction LR
        lg_e0a["prerequisite"]
        lg_e0b["depends on it"]
        lg_e1a["old design"]
        lg_e1b["replaced by"]
        lg_e2a["rated node"]
        lg_e2b["qualified by a later finding"]
    end
    lg_g0 ~~~ lg_g1 ~~~ lg_g2 ~~~ lg_shape ~~~ lg_edge
    lg_e0a --> lg_e0b
    lg_e1a -.-> lg_e1b
    lg_e2a -.-> lg_e2b
    linkStyle 6 stroke:#e69500,stroke-width:3px,stroke-dasharray:2 3
    classDef vsucc fill:#2e9e4f,stroke:#1b6b34,color:#fff
    classDef succ fill:#bfe8c8,stroke:#2e9e4f,color:#111
    classDef mixed fill:#ffd37a,stroke:#c98a00,color:#111
    classDef bad fill:#f28b82,stroke:#b3261e,color:#111
    classDef dead fill:#e6e6e6,stroke:#777,stroke-dasharray:5 5,color:#555
    classDef inprog fill:#a8cdf5,stroke:#1f6fc5,color:#111
    classDef next fill:#fff,stroke:#333,color:#111
    classDef blocked fill:#fff,stroke:#b3261e,stroke-dasharray:2 2,color:#111
    classDef parked fill:#f3f3f3,stroke:#999,color:#555
    classDef unrated fill:#fff,stroke:#333,stroke-dasharray:1 3,color:#111
    classDef gate fill:#d9c2f0,stroke:#7b3fb5,color:#111
    classDef decided fill:#ece0f7,stroke:#7b3fb5,stroke-dasharray:2 2,color:#111
    classDef finding fill:#ffe0b2,stroke:#d84315,stroke-width:2px,color:#111
    classDef waiting fill:#e3f2fd,stroke:#1f6fc5,stroke-dasharray:5 5,color:#111
    class lg_s0 vsucc
    class lg_s1 succ
    class lg_s2 mixed
    class lg_s3 bad
    class lg_s4 unrated
    class lg_s5,lg_s6 dead
    class lg_s7 inprog
    class lg_s8 waiting
    class lg_s9,lg_k0,lg_k1,lg_k2,lg_k3,lg_k4,lg_k5,lg_e0a,lg_e0b,lg_e1a,lg_e1b,lg_e2a,lg_e2b next
    class lg_s10 blocked
    class lg_s11 parked
    class lg_s12,lg_k6 finding
    class lg_k7 gate
    class lg_k8 decided
```

Owner calls are the purple shape. A decided owner call is drawn; an open one is not, and is listed under *Waiting on the owner*. The prefix on an overview box is its track. A prerequisite implied by a longer chain is not drawn; the node tables keep every edge.
<!-- END GENERATED: legend -->

## Overview

<!-- BEGIN GENERATED: overview -->
```mermaid
flowchart TB
    subgraph bd_0["Mar 2026"]
        cod_block_pipeline["cod · ↷ First design:<br/>fixed FEC blocks"]
        infra_early_platform["infra · ✔ Base<br/>connection layer"]
        rate_fec_rate_v1[/"rate · ✔ First<br/>automatic repair-rate<br/>control"/]
        rec_plost_sack["rec · ✔ Loss-<br/>probability resends<br/>and selective acks"]
        model_paper_v1["model · ✔ Unified<br/>FEC/ARQ model paper"]
        model_user_three_dials{{"model · ✔ Owner call:<br/>three dials"}}
    end
    subgraph bd_1["Apr 2026"]
        model_wasm_l0["model · ✔ Shared math<br/>library and browser<br/>simulator"]
    end
    subgraph bd_2["Jul 2026"]
        meas_adr51_scenarios["meas · ✔ Standard test<br/>scenarios and pass<br/>criteria"]
        model_user_no_mode_switch{{"model · ✔ Owner rule:<br/>no mode switches"}}
        meas_l1_harness["meas · ✔ Emulated-<br/>network test rig and<br/>baselines"]
        rec_reliable_window["rec · ✔ Window keeps<br/>packets until<br/>confirmed"]
        place_marginal_cost[/"place · ✔ Packets go<br/>to the cheapest path"/]
        rate_retention_is_rho{{"rate · ✔ Owner call:<br/>retention is ρ"}}
        meas_c8_aggregation_arc["meas · ↷ Combining a<br/>fast and slow path"]
        meas_user_consolidate_arc{{"meas · ✔ Owner call:<br/>stop, consolidate two-<br/>path results"}}
        cc_bbr_default["cc · ✔ Switch to BBR<br/>congestion control"]
        cod_unified_span["cod · ✔ One decoder<br/>for every latency<br/>setting"]
        meas_regime_map["meas · ✔ What works<br/>where, on real<br/>hardware"]
        meas_adr52_discipline["meas · ✔ Measurement<br/>discipline"]
        model_vis_continuum["model · ✔ Visualizer<br/>rebuilt on one smooth<br/>law"]
    end
    subgraph bd_3["Aug 2026"]
        cod_one_pipeline["cod · ✔ One sliding<br/>window for all traffic"]
        meas_formula_first["meas · ✔ Formula-first<br/>review"]
        rec_cost_ratio_decision{{"rec · ✔ Owner ruling:<br/>derive the timer ratio"}}
        store_delta_cap[/"store · ✔ In-flight<br/>limit: derived factor<br/>replaces doubling"/]
        rec_goal101[/"rec · ✖ Derived<br/>retransmit timer:<br/>candidates refuted"/]
    end
    subgraph bd_4["Sep 2026"]
        meas_attribution_audit["meas · ✔ What actually<br/>fills each gap"]
        rate_dials_made_real["rate · ✔ Latency dial<br/>becomes a formula"]
        rate_r_battery["rate · ✖ Sending<br/>repair ahead of losses"]
        infra_fix_program["infra · ✔ Defect fix<br/>program"]
    end
    subgraph bd_5["Oct 2026"]
        perf_threading_p2a["perf · ✖ All control<br/>logic on one task"]
        perf_io_owner["perf · ✔ One I/O task<br/>per path"]
        store_adr72_one_law[/"store · ✔ One in-<br/>flight limit, any path<br/>count"/]
        store_power_law[/"store · ✖ Self-tuning<br/>in-flight limit"/]
    end
    subgraph bd_6["Nov 2026"]
        cc_quinn_bbr_collapse>"cc · ✔ Default BBR<br/>sending window<br/>collapses"]
        cc_bbrrs_r1["cc · ✔ Our own BBR<br/>against the default"]
        place_wire_price["place · ✔ Paths priced<br/>by measured network<br/>delay"]
        cc_bbrrs_r2["cc · ✔ Our own BBR:<br/>second round fixes"]
        rec_snapver_law[/"rec · ✔ Outdated loss<br/>reports ignored, by<br/>rule"/]
        model_law_ledger["model · ✔ Audit of<br/>every formula"]
        rec_defect_realtime_framing>"rec · ✔ Realtime<br/>receiver misread<br/>packets (fixed)"]
        meas_s51_session["meas · ✔ First<br/>measurements away from<br/>bulk setting"]
        rate_s06_plost_derivation["rate · ✔ Repair slots<br/>send only coded repair"]
        model_three_knobs[/"model · ↷ Knob design<br/>v1: lifetime seconds"/]
        model_ordering_hold[/"model · ✔ Order hold H<br/>per stream"/]
        model_viz_three_knobs["model · ✔ Visualizer<br/>on the delivery price"]
    end
    subgraph bd_7["Dec 2026"]
        store_fix_maxbw_minrtt[/"store · ✔ Honest link-<br/>rate and delay<br/>measurements"/]
        rel_0_2["rel · ✔ Release 0.2"]
        place_defect_tunnel_wide_order>"place · ✔ Tunnel-wide<br/>delivery order holds<br/>other flows"]
        model_lambda_inf[/"model · ✔ Delivery<br/>price at infinity"/]
        meas_defect_diag_brake>"meas · ✔ Diag logging<br/>braked the client"]
        model_lambda_sweep["model · ✔ Realtime<br/>lambda sweep"]
        model_rho_seat_delete["model · ✔ Retention<br/>dial rho removed"]
        model_lambda_change_c[/"model · ✔ Realtime<br/>finite lambda"/]
        meas_triangle_proof["meas · ✔ Whole design<br/>against 0.2.0"]
        cc_bbrrs_promote["cc · ✔ Our own BBR<br/>made the default"]
    end
    subgraph bd_8["Jan 2027"]
        rel_0_3["rel · ✔ Release 0.3"]
    end
    subgraph bd_9["Now (in progress)"]
        model_delivery_triangle[/"model · ▶ Two prices<br/>and order dial"/]
    end
    subgraph bd_10["Next"]
        perf_defect_tun_ring_drops>"perf · ⚠ Kernel TUN<br/>ring drops before the<br/>flow stage"]
    end
    subgraph bd_11["Later (blocked or parked)"]
        model_fix_hint_keyed_paths["model · ⛔ Hints as<br/>named points only"]
        rel_law_entrance_rate["rel · ⏸ Entrance rate<br/>stage"]
    end
    cod_block_pipeline ~~~ rec_plost_sack
    infra_early_platform ~~~ model_paper_v1
    rate_fec_rate_v1 ~~~ model_user_three_dials
    rec_plost_sack ~~~ model_wasm_l0
    model_paper_v1 ~~~ model_wasm_l0
    model_user_three_dials ~~~ model_wasm_l0
    model_wasm_l0 ~~~ meas_adr51_scenarios
    model_wasm_l0 ~~~ model_user_no_mode_switch
    meas_adr51_scenarios ~~~ meas_l1_harness
    model_user_no_mode_switch ~~~ rec_reliable_window
    meas_l1_harness ~~~ place_marginal_cost
    rec_reliable_window ~~~ rate_retention_is_rho
    place_marginal_cost ~~~ meas_c8_aggregation_arc
    rate_retention_is_rho ~~~ meas_c8_aggregation_arc
    meas_c8_aggregation_arc ~~~ meas_user_consolidate_arc
    meas_c8_aggregation_arc ~~~ cc_bbr_default
    meas_c8_aggregation_arc ~~~ cod_unified_span
    meas_user_consolidate_arc ~~~ meas_regime_map
    cc_bbr_default ~~~ meas_adr52_discipline
    cod_unified_span ~~~ model_vis_continuum
    meas_regime_map ~~~ cod_one_pipeline
    meas_adr52_discipline ~~~ meas_formula_first
    model_vis_continuum ~~~ rec_cost_ratio_decision
    cod_one_pipeline ~~~ store_delta_cap
    meas_formula_first ~~~ rec_goal101
    rec_cost_ratio_decision ~~~ rec_goal101
    store_delta_cap ~~~ meas_attribution_audit
    rec_goal101 ~~~ rate_dials_made_real
    meas_attribution_audit ~~~ rate_r_battery
    rate_dials_made_real ~~~ infra_fix_program
    rate_r_battery ~~~ perf_threading_p2a
    infra_fix_program ~~~ perf_io_owner
    infra_fix_program ~~~ store_adr72_one_law
    perf_threading_p2a ~~~ store_power_law
    perf_io_owner ~~~ store_power_law
    store_adr72_one_law ~~~ store_power_law
    store_power_law ~~~ cc_quinn_bbr_collapse
    store_power_law ~~~ cc_bbrrs_r1
    store_power_law ~~~ place_wire_price
    cc_quinn_bbr_collapse ~~~ cc_bbrrs_r2
    cc_bbrrs_r1 ~~~ rec_snapver_law
    place_wire_price ~~~ model_law_ledger
    cc_bbrrs_r2 ~~~ rec_defect_realtime_framing
    rec_snapver_law ~~~ meas_s51_session
    model_law_ledger ~~~ rate_s06_plost_derivation
    rec_defect_realtime_framing ~~~ model_three_knobs
    meas_s51_session ~~~ model_ordering_hold
    rate_s06_plost_derivation ~~~ model_viz_three_knobs
    model_three_knobs ~~~ store_fix_maxbw_minrtt
    model_ordering_hold ~~~ rel_0_2
    model_viz_three_knobs ~~~ place_defect_tunnel_wide_order
    store_fix_maxbw_minrtt ~~~ model_lambda_inf
    rel_0_2 ~~~ meas_defect_diag_brake
    place_defect_tunnel_wide_order ~~~ model_lambda_sweep
    model_lambda_inf ~~~ model_rho_seat_delete
    meas_defect_diag_brake ~~~ model_lambda_change_c
    model_lambda_sweep ~~~ model_lambda_change_c
    model_rho_seat_delete ~~~ meas_triangle_proof
    model_lambda_change_c ~~~ cc_bbrrs_promote
    meas_triangle_proof ~~~ rel_0_3
    cc_bbrrs_promote ~~~ rel_0_3
    rel_0_3 ~~~ model_delivery_triangle
    model_delivery_triangle ~~~ perf_defect_tun_ring_drops
    perf_defect_tun_ring_drops ~~~ model_fix_hint_keyed_paths
    perf_defect_tun_ring_drops ~~~ rel_law_entrance_rate
    cod_block_pipeline -.-> cod_one_pipeline
    meas_adr51_scenarios --> meas_l1_harness
    rec_reliable_window --> place_marginal_cost
    model_user_three_dials --> rate_retention_is_rho
    place_marginal_cost --> meas_c8_aggregation_arc
    meas_c8_aggregation_arc -.-> meas_regime_map
    meas_c8_aggregation_arc --> meas_user_consolidate_arc
    cc_bbr_default -.-> cc_quinn_bbr_collapse
    model_user_no_mode_switch --> cod_unified_span
    meas_user_consolidate_arc --> meas_regime_map
    cod_unified_span --> model_vis_continuum
    model_wasm_l0 --> model_vis_continuum
    cod_unified_span --> cod_one_pipeline
    rate_dials_made_real --> rate_r_battery
    model_three_knobs -.-> model_delivery_triangle
    model_law_ledger --> store_fix_maxbw_minrtt
    cc_bbrrs_r2 --> store_fix_maxbw_minrtt
    model_ordering_hold --> meas_triangle_proof
    model_lambda_change_c --> meas_triangle_proof
    model_viz_three_knobs --> meas_triangle_proof
    meas_triangle_proof --> rel_0_3
    linkStyle 72 stroke:#e69500,stroke-width:3px,stroke-dasharray:2 3
    classDef vsucc fill:#2e9e4f,stroke:#1b6b34,color:#fff
    classDef succ fill:#bfe8c8,stroke:#2e9e4f,color:#111
    classDef mixed fill:#ffd37a,stroke:#c98a00,color:#111
    classDef bad fill:#f28b82,stroke:#b3261e,color:#111
    classDef dead fill:#e6e6e6,stroke:#777,stroke-dasharray:5 5,color:#555
    classDef inprog fill:#a8cdf5,stroke:#1f6fc5,color:#111
    classDef next fill:#fff,stroke:#333,color:#111
    classDef blocked fill:#fff,stroke:#b3261e,stroke-dasharray:2 2,color:#111
    classDef parked fill:#f3f3f3,stroke:#999,color:#555
    classDef unrated fill:#fff,stroke:#333,stroke-dasharray:1 3,color:#111
    classDef gate fill:#d9c2f0,stroke:#7b3fb5,color:#111
    classDef decided fill:#ece0f7,stroke:#7b3fb5,stroke-dasharray:2 2,color:#111
    classDef finding fill:#ffe0b2,stroke:#d84315,stroke-width:2px,color:#111
    classDef waiting fill:#e3f2fd,stroke:#1f6fc5,stroke-dasharray:5 5,color:#111
    class cod_block_pipeline,rec_goal101,rate_r_battery,store_power_law,perf_threading_p2a,meas_c8_aggregation_arc,model_three_knobs dead
    class cod_unified_span,cod_one_pipeline,rec_reliable_window,rate_fec_rate_v1,rate_dials_made_real,store_adr72_one_law,rec_defect_realtime_framing,place_marginal_cost,place_wire_price,cc_bbr_default,cc_quinn_bbr_collapse,meas_adr51_scenarios,meas_adr52_discipline,meas_formula_first,model_wasm_l0,model_vis_continuum,infra_early_platform,infra_fix_program,rate_s06_plost_derivation,meas_s51_session,cc_bbrrs_promote,place_defect_tunnel_wide_order,meas_triangle_proof,meas_defect_diag_brake succ
    class rec_plost_sack,rec_snapver_law,cc_bbrrs_r2,meas_l1_harness,meas_regime_map,meas_attribution_audit,model_paper_v1,model_law_ledger,model_viz_three_knobs,model_ordering_hold,rel_0_2,rel_0_3,model_lambda_inf,model_rho_seat_delete,model_lambda_sweep unrated
    class rec_cost_ratio_decision,rate_retention_is_rho,model_user_three_dials,model_user_no_mode_switch,meas_user_consolidate_arc decided
    class store_delta_cap,perf_io_owner,model_lambda_change_c vsucc
    class cc_bbrrs_r1 bad
    class model_fix_hint_keyed_paths blocked
    class store_fix_maxbw_minrtt mixed
    class rel_law_entrance_rate parked
    class perf_defect_tun_ring_drops finding
    class model_delivery_triangle inprog
```
<!-- END GENERATED: overview -->

## In plain words

<!-- BEGIN GENERATED: plain-words -->
| title | status | in plain words |
|---|---|---|
| First design: fixed FEC blocks | ↷ superseded | The original design sent data in fixed blocks protected by forward error correction (FEC: extra coded packets from which the receiver rebuilds lost ones); it was replaced by one sliding window for every kind of traffic. |
| One decoder for every latency setting | ✔ done · successful | Merged two separate decoders into one machine that slides smoothly from low-delay to bulk traffic, with no switch between modes. |
| One sliding window for all traffic | ✔ done · successful | Deleted the old block path so that every kind of traffic now goes through the same window, which was at least as fast everywhere. |
| Loss-probability resends and selective acks | ✔ done · unrated | The paper's recovery design was built into the engine in phases: a packet is re-sent according to the probability that it is lost (P_lost) instead of after a fixed timeout, and acknowledgements list exactly which packets arrived (SACK), replacing separate loss reports. |
| Window keeps packets until confirmed | ✔ done · successful | Made the window keep every packet until the receiver confirms it, so one design can serve bulk transfers without a separate mode. |
| Delay-spread estimators for the timer | ⏸ parked | Estimators of the delay spread that a derived recovery clock would need; all failed their bar, and the paper keeps the question open. |
| Derived retransmit timer: candidates refuted | ✖ dead end | A search for a derived formula for the retransmit timer ended with the whole family of candidates refuted; the hand-set timer limit stayed. |
| Owner ruling: derive the timer ratio | ✔ done · n/a | The owner ruled on the one number the derived retransmit timer depends on, its cost ratio: shared machinery is fine, but the ratio must be derived from what it really depends on, both candidate routes stay open until a measurement separates them, and a constant is allowed only with measured provenance. |
| Wider loss reports from the receiver | ⏸ parked | Letting the sender hear about many more missing packets at once removed most of the end-of-transfer wait on the hardest test, but raised duplicate packets; the merge is still pending. |
| Outdated loss reports ignored, by rule | ✔ done · unrated | Turned the fix for outdated loss reports into a permanent rule, written into the paper first, then passed its merge check. |
| Retransmit timer stuck at its limit | ⚠ open | Open problem: on the hardest two-path test the retransmit timer always sits at its hand-set upper limit, so the formula behind it never acts. |
| Loss-detection rule never measured in use | ⚠ open | Open problem: the rule that decides when a missing packet is lost had never been measured in the conditions where it matters most. |
| Re-report timer reads a fixed delay | ⚠ open | Open problem: the receiver timer that re-reports missing packets reads a fixed default delay instead of a measured one. |
| Possible extra server delay after fix | ⏸ parked | In two low-latency runs the fixed program's server-side delay read about a fifth higher than the old one's. It is a side reading, not a scored result, so nothing runs on it unless it shows up again. |
| Realtime receiver misread packets (fixed) | ✔ fixed | Fixed: on the low-latency setting, losing one start-up message made the receiver misread all data for the whole connection, while every counter looked fine. |
| Framing fix leftovers | ○ next | Closing what the framing fix left open: peers on different presets still connect without any check, which needs an owner call; the sender still picks packing by preset; and some status text names the wrong protocol version for a planned field. |
| Wider loss reports add duplicates | ⏸ parked | Open problem: the end-of-transfer fix adds about thirteen percent more duplicate packets on the fast two-path test, and the loss-report fix does not remove them. |
| Unexplained duplicate packets on main | ⚠ open | Open problem: even the current main version receives a thousand or more duplicate packets per run, and most of them are unexplained. |
| Which path carries retransmissions | ⏸ parked | Checking, with the loss-report fix in place, whether retransmissions should be spread across paths like normal data. |
| Wider loss reports: check, then merge | ⏸ parked | Checking and merging the change that lets the sender hear about more missing packets at once, which removed most of the end-of-transfer wait. |
| Retransmit timers re-derived | ⛔ blocked | Re-deriving the retransmit timers from the new in-flight limit, so they stop sitting at a fixed hand-set ceiling. |
| Per-path loss timer, one rule | ○ next | Making each missing packet's timer follow its own path, using the same loss rule on one path as on many, and keeping the re-send cooldown only until a counter proves it never acts. |
| Re-report timer gets a real delay | ⛔ blocked | Giving the receiver a real delay for its re-report timer; it waits for the in-flight limit fix, because until then the timer's limits decide its value anyway. |
| Hidden re-send limit: measure, then justify | ○ next | First measuring how often a hidden rule that limits re-sends per loss report actually bites, then justifying it in the paper or removing it. |
| Do re-sends wait behind new data | ○ next | Checking whether re-sent packets have to wait behind new data in each path's send queue, which would slow the recovery of lost packets. |
| Recovery timer that is a timeout, not a poll | ○ next | The tail-sweep timer is capped at 100 ms below a 180-2 268 ms loop, so it expires 361-572 times a run as a poll. |
| Span deadline from the path delay, not the queue | ⛔ blocked | The span deadline reads a delay 15-27 times the path delay on saturated cells, and the span width is pinned at its maximum on every stored tick. |
| Main's c8 in-order delay sits at seconds under a pinned sender store | ⚠ open | At c8 Bulk, main and our BBR both run with the sender store at its cap on 71-84 % of ticks, the SACK report at its 64-range maximum in 96-98 % of reports, and lost-packet holes living 5-7 s; the in-order delay is a standing out-of-order backlog of 4-6 s, against 0.13 s with the hand-off gate. The latency log keeps only 16 384 records, so it misses exactly these waits. |
| Auto hole-life classes | ⛔ blocked | Derive the hole-life model for Auto with coded-fill, drop-born and reorder hole classes (coded fills 35-46 % of fills, original-order share 0.47-0.59), formula in the paper first; then register a test of D = max(slow-leg delay, hole frontier) on rows not used so far. Waits on the send-buffer fix, since 23-79 % of today's Auto holes come from that defect. |
| Packet-threshold loss detection almost never fires | ⚠ open | The fast loss check (three later packets on the same path delivered) fired zero times in every sim cell, for originals too, so loss is detected only by the slower time threshold. |
| Resend cooldown at one path breaks the same-rules requirement | ⚠ open | With one path, a resent packet still waits a cooldown an original never waits, so it is not resent by the same rules as the original. |
| server_reaccept_binary is load-flaky | ⚠ open | The binary test for serving a restarted client fails in about a third of local runs under load (warm-up and 60 s stalls), though it passes in CI. |
| Derive the dead-path horizon | ○ next | A path is declared dead after 6 s without arrivals, a number with no derivation; derive it from the loss and probe timing now that dead paths re-dial. |
| No ACK after a one-way outage | ⚠ open | After a short outage on the return path, a sender whose window is full waits for its next timeout probe before anything moves, because the peer has nothing new to acknowledge; a small window makes this a stall of up to about 3 seconds. |
| Feedback lane law | ⏸ parked | Loss reports have no law: one acknowledgement per data packet back on the arrival path, a 2 ms constant when stalled; derive when and on which path the receiver reports so its feedback fits each path's starting window. |
| Stale gap entries walked | ⏸ parked | With two paths the sender walks millions of gap entries per row for packets the cumulative ack already passed (about 92-99 %); a likely cause of sender dwell. Drop them before the walk, simulator traces identical. |
| First automatic repair-rate control | ✔ done · successful | The first automatic way to decide how much error-correcting (FEC) data to send, driven by an estimator that detects changes in the loss rate (BOCD). |
| Owner call: retention is ρ | ✔ done · n/a | The owner decided that how long data is kept for resending is the reliability dial ρ, one of the three main dials, not a separate setting. |
| Sending repair ahead of losses | ✖ dead end | Tested sending extra repair data ahead of losses; in one small run it made the lossy single-path transfer slower, so the system keeps repairing on demand. |
| Repair-result feedback into repair rate | ⏸ parked | An analysis found that feeding repair results back into the repair rate is sound in principle but cannot help measurably today, so it is on hold. |
| Latency dial becomes a formula | ✔ done · successful | The engine's latency dial became a formula instead of a three-way switch on the preset, and the repair rate a blend of two always-computed terms; the three presets behave as before, and every setting between them is now defined. |
| Repair-success estimate jumps, not curves | ⚠ open | Open problem: the code that estimates how often extra repair data helps jumps from zero to one half at one point, where the paper describes a smooth curve. |
| Reference test of repair success | ⏸ parked | A test that runs the engine's real encoder and decoder to measure how often repair data recovers a loss, to settle the repair-rate formula. |
| Jitter margin reads wrong direction | ○ next | The sender sizes a jitter safety margin from the jitter of traffic coming back to it, not of the traffic it sends, so the margin is always at its minimum. The fix reads the jitter the receiver reports, with a derivation and a guard. |
| Repair-rate readout | ○ next | Adding a readout of how much repair data the formula asks for and which limit is in control, without changing behaviour. |
| Too much repair sent: verdict | ⚠ open | The repair rate spends about a fifth of the link on repair where real loss is about 3 %; decide whether that is a defect and derive the fix, in parallel with the re-send fix, since this is where the lost throughput is. |
| Repair slots send only coded repair | ✔ done · successful | S06 removed the copy path for repair, so repair goes as coded slots: on the hardest cell in-order delay fell from 5.7 s to 1.3 s and speed rose 6.6 %, at 16 to 21 % more sender CPU. It is merged to main. |
| Decided repair-budget split never wired | ⚠ open | An earlier architecture decision (ADR-0050) set the repair sent ahead of losses to the total budget minus the expected re-sends; that code is called only from tests, and a re-send is not cancelled when decoding has already recovered its packet. |
| Owner calls on repair-rate mismatches | ⛔ blocked | Owner decision on five mismatches between the paper and the code in how much repair data to send. |
| Repair rate: paper and code agree | ⛔ blocked | Making the paper and the code agree on how much repair data to send, with a test for every remaining difference. |
| Loss estimator approximations | ⛔ blocked | Checking and tightening three approximations inside the loss and delay estimators. |
| Repair success law against the engine's own outcomes | ○ next | The repair success formula predicts certainty (1.000) where the engine closes fewer holes by repair (reviewed brackets: c2 about 0.43-0.77, c8 0.43-0.78 once reordering holes are excluded); the comparison is not yet the same event, so build a same-event readout first, then fix the law. |
| Repair window law that responds to loss | ○ next | The repair window law never responds to the loss estimate or its variance, and at c2 and c8 its output has no effect at all: a separate head-side cap of 200 sets the window (review: wsize 201 was the wrong witness). |
| Loss estimator that reads bursty loss | ○ next | The loss-rate estimator reads below the true loss on about 60 % of ticks because it treats each loss burst as a new regime; the registered per-datagram feed fix is wrong. |
| Loss-burst variance as its sentence defines it | ○ next | The burst-variance estimator computes 2g/(p+r) - 1 where the sentence needs g* + g(2/(p+r) - 2), an over-read of 1.05-1.28x. |
| Proactive repair slots fire in steady state | ⚠ open | On plan 69's low-rate stage the proactive repair slot counter steps above zero on 4 of 12 rows at 9-56 s, in steady state, where the repair-debt derivation predicted zero; that derivation is to be re-read before any engine change to the debt rule. |
| Loss feed over-reads at low rate | ⚠ open | On the low-rate Realtime cell (about 36 datagrams a second) the loss the rate laws are fed reads 1.10-1.48 times the wire loss on every stored row, on main and on the gate build alike; the cause is not yet diagnosed. |
| One symbol size at every delta | ○ next | The source symbol size changes with the preset; use one size for every setting. |
| Repair slots send less than the rate given | ⚠ open | The repair path puts only 68-92 % of the repair rate the law asks for on the wire, and the share falls as the rate rises, so every law rate is a rate asked for, not a rate sent. |
| Realtime one-path delay doubled | ⚠ open | Open problem: Realtime on a single path without a rate shows about twice the delay and ping of v0.2.0 in the proof's reported cell. |
| Read lambda bands in proof packs | ○ next | Check from the finished proof rows whether the delivery price acts in steps on unqueued paths, as its ledger row predicts. |
| In-flight limit: derived factor replaces doubling | ✔ done · very-successful ⚠ | Replaced a hand-picked doubling factor in the in-flight data limit with one derived from the latency dial, cutting queueing delay at equal throughput. |
| One in-flight limit, any path count | ✔ done · successful ⚠ | Made one in-flight data limit rule apply to any number of paths, removing a special case for single-path links. |
| Self-tuning in-flight limit | ✖ dead end | Tried a self-tuning in-flight limit that hunts for the best throughput-to-delay balance; its measurements were too noisy to work. |
| Deriving the in-flight data limit | ○ next | Working out the formula for how much unconfirmed data the sender may hold, from the link and the delay dial, instead of a fixed number that is far too big. |
| Readout for the in-flight limit | ⏸ parked | Engine logging that shows, per window, the inputs and outputs of the in-flight data limit, so the session can read its floors. |
| How the in-flight limit samples delay | ○ next | Work out how the in-flight data limit should sample delay, since the no-queue delay shows up mostly after retransmissions and a quarter-second window usually misses it. |
| In-flight limit stuck at its ceiling | ⚠ open | Open problem: on the hardest two-path test the in-flight data limit is stuck at its ceiling, because both of its inputs read far too high. |
| Network check of rebuilt in-flight limit | ⛔ blocked | Real-network check of the rebuilt in-flight data limit, confirming it no longer sits stuck at its ceiling. |
| Network test: limit follows latency dial | ⛔ blocked | Real-network test of tying the in-flight limit to the latency dial, including one low-latency row. |
| In-flight limit rebuilt on measured inputs | ⛔ blocked | Rebuilding the in-flight data limit on measured link rate and delay, written as a derived formula first. |
| In-flight limit follows the latency dial | ⛔ blocked | Making the in-flight data limit follow the latency dial smoothly, so lower-latency settings queue less. |
| Honest link-rate and delay measurements | ✔ done · mixed | An open research problem: nobody has yet found an honest way to measure link speed and minimum delay for the in-flight data limit, after seven failed attempts, so this node may end with a declared fallback instead of a fix. |
| Honest inputs for the store allowance | ○ next | The store allowance and its two echo-based inputs (the lifetime minimum and the boot brake) ship together with the store law and have no derivation yet. |
| Store limit from the right holding time | ○ next | The store limit fed the top of the queue-free loop fits only the one-path jittered cells. At the two-path cell and the fast receiver-bound cell the store must hold more than one loop, so the holding time needs two more terms. |
| Store pool at three paths | ○ next | The 2048-symbols-per-path store ceiling was only ever measured with two paths; check whether it still holds with three and four paths. |
| Store cap anchor reads noise | ⚠ open | On paced traffic the store limit's input is a held peak of noisy samples, so the limit swings without reason. |
| Packets go to the cheapest path | ✔ done · successful | One continuous rule decides which path carries each packet, the one where adding it costs least, instead of equal striping or switching between load regimes. |
| Slow-leg repair arrives too late | ⚠ open | On the dual-path c8 cell the placement law sends about 68 % of corrections to the slow leg, whose delay then grows past the receiver horizon (2 x W_cap), so about 40 k repair symbols with S06, or 90 k source copies on the old path, arrive too late to use. |
| Paths priced by measured network delay | ✔ done · successful | Fixed a bug where an idle path could stay priced too high and never be used again, by pricing each path on its measured network delay. |
| Path measurements moved into one record | ⏸ parked | Moving each path's measurements into one per-path record with no change in behaviour; it is built and waits for its merge check. |
| One record per path: build | ⛔ blocked | Keeping all of each path's measurements in one place instead of in several slightly different copies. |
| Placement temperature re-derived | ○ next | The placement law's fixed temperature 0.15 reads two to four times too hot against the spread the network actually shows, on the law's own delay reference. Correct the paper sentence and re-derive the temperature from measured inputs once the in-flight count and the network-library queue are honest. |
| Placement load term that reads the real queue | ○ next | The placement cost's load term reads 0.7 ms where the staged wait is about 190 ms; the honest quantity is quinn's send queue divided by the rate, bounded and made visible by the hand-off gate. |
| Per-path below-floor gauge session | ○ next | A real-network session that prints, per path, how many repair symbols were refused below the floor, to show which path takes them in the two-path test. |
| At c8 placement queues the fast leg because both inputs of its load term are dishonest | ⚠ open | At c8 placement sends too much to the fast path, so it queues and the store must hold that queue. Both inputs of placement's load term read wrong: the in-flight count reads about a quarter of the truth and the window sits far above the pipe. A simulator test decides whether honest inputs are enough or the law must change. |
| Reorder hold at full capacity | ⚠ open | With the window capped, a saturating download still waits 40-45 ms per packet at the receiver for earlier packets on the other path, which neither latency law touches. |
| Tunnel-wide delivery order holds other flows | ✔ fixed | The receiver releases packets in one order for the whole tunnel, so a ping that has arrived waits for a download's packets still on the slower path; with a rate set this hold is the whole loaded-ping rise on main. |
| Switch to BBR congestion control | ✔ done · successful ⚠ | Switched the underlying congestion controller to BBR, which removed a hidden speed ceiling and raised throughput about four times. |
| Copa-BBR fusion | ⏸ parked | A proposed design for a controller that blends the speed of BBR with the low queues of Copa; prerequisite measurements are done but nothing is built. |
| Default BBR sending window collapses | ✔ fixed | Open problem: the default congestion controller can shrink its sending window to almost nothing on fast links because it remembers one unrealistically low delay sample. |
| Our own BBR against the default | ✔ done · bad ⚠ | Our own fixed BBR controller stopped the default controller's window collapse but cost a little throughput and CPU, so it was not adopted; a later check also found it delayed delivery. |
| Our own BBR: second round fixes | ✔ done · unrated | Second round of fixes to our own BBR controller, aimed at keeping the collapse fix without its costs. |
| Can our controller set the pace | ⏸ parked | Checked what our controller would need in order to set the sending pace itself; the standard library ignores the pace a controller asks for. |
| Pacing hook in our library copy | ⏸ parked | Adding a small hook to our own copy of the network library so our controller can set the sending pace. |
| Minimum delay includes our own queue | ⚠ open | Open problem: the minimum delay the system measures includes time spent in its own send queue, so it reads ten or more times too high. |
| Copa readers use shared path records | ⛔ blocked | Moving the parts that read the Copa controller onto the shared per-path measurements and replacing its per-setting table with one smooth rule. |
| Our own BBR made the default | ✔ done · successful | Making our BBR controller the default, recorded as a new architecture decision. |
| BBR/Copa hybrid build | ⏸ parked | Designing a controller that blends BBR's speed with Copa's low queues, with pass or fail targets fixed before anything is built. |
| Copa minimum delay that does not feed on its own queue | ⛔ blocked | Copa's minimum-delay filter sits inside the store's own loop and grows or collapses; it needs a queue-free sample class, not only a better input. |
| Copa queue detector that sees a long queue | ○ next | Copa's queue floor is a quantile of its own signal, so a queue held for more than 10 s is never detected, and its window sits at the 10 000 clamp on most c2 ticks. |
| Gauge and provenance for our BBR's ack-height term | ○ next | Our BBR's ack-height term is 12-25 % of its window at the median (40-48 % at p95) with no gauge and no provenance beyond the port. |
| Our BBR's window covers the loaded loop time | ⏸ parked | Our BBR's ProbeBw window must cover the bottleneck rate over the loop time a backlogged flow sees on an empty queue; today it uses the jitter floor of sparse packets and leaves the link idle on jittery paths. |
| Our BBR's rate estimate over-reads under jitter | ⚠ open | Under delay jitter our BBR's max-filtered bandwidth estimate reads 2-12 % above the wire rate, rising with jitter over delay; default and every round-4 candidate share it. It is honest on jitter-free paths. Needs a ledger verdict: defect, or the headroom that keeps the window alive under jitter. |
| Start-up window held at twice init | ⏸ parked | When the sender, not the link, is the limit, our BBR holds its start-up window at about twice its 200-packet initial window, a constant inherited from quinn with no derivation; on the VM it ratchets higher and inflates the hand-off gate's input. |
| Gate spare test follows send size | ⚠ open | The gate's link-full test follows the sender's turn size; at Realtime the turn is one packet, so the test almost never fires and extra repair goes out at start-up. The hint no longer selects the turn size (packing merged 2026-12-09), but the test still follows it, so the defect is open. |
| Resend rate into silent leg | ○ next | Limit how fast the engine resends into a direction that has gone silent, so the in-flight window does not fill. |
| Price repair on a full path | ⏸ parked | Work out, from first principles, how much repair a path that is completely full should send, so the brake can read the real fullness at every setting. |
| Realtime holds a standing queue | ⚠ open | Once Realtime's sender can fill the link it builds a standing queue of about 13 ms on a 100 Mbit/s path, although its delay setting says delay matters most; small symbols only hid this because the sender ran out of CPU first. |
| Two-flight minimum for the rate sample | ○ next | Taking the smaller of two consecutive rate samples removed our BBR's rate over-read on the test rig, but it failed its earlier simulator rule, so it needs a fresh registration before it could ship. |
| Startup window above its target | ⚠ open | After the burst fix, path 1 on one held row still grew its start-up window past the formula's bound in 2 of 6 runs; find the growth path. |
| Window cap law | ⏸ parked | Cap each path's in-flight data near its bandwidth-delay product so a download cannot fill the link queues; the screened jitter-tolerant form failed its stop rule, so it waits on an owner decision to reopen. |
| All control logic on one task | ✖ dead end | Tried moving all control logic onto one task; the sender then spun far more often and lost a third of its speed, so it was deleted. |
| One I/O task per path | ✔ done · very-successful | Gave each network path its own input and output task, which raised single-path throughput by about half. |
| Deriving the send-burst size | ○ next | Working out how many packets the sender should send in one burst instead of using a hand-picked sixty-four. |
| Send buffer bound in step with the pooled store | ○ next | quinn's datagram send buffer is 4 MiB per path while the store is pooled; at c8 our BBR reached 92 % of it. |
| Tunnel top speed unmeasured | ⚠ open | One download gets about 22 (Auto), 19 (Bulk), 17.5 (Realtime) of 30 Mbit/s emulated paths, and the tunnel's speed on faster links was never measured on the real kernel tunnel. |
| Rate control caps fast paths | ⚠ open | On fast paths with a little random loss, one download uses only a fraction of the links: Auto about half of 150 Mbit/s, Bulk and Realtime a third or less, and they barely use the second path. |
| Kernel TUN ring drops before the flow stage | ⚠ open | The kernel's 500-packet TUN queue, which we never set, drops the download's bursts before our own entrance limiter sees them; it is the main brake on Bulk and Realtime downloads on fast links. |
| Collapse detector misfires on large limits | ⚠ open | The rule that tells a collapsed run from a healthy one wrongly flags healthy comparison runs with a large in-flight limit on the slower test link; the wide delay tail there is not yet explained. |
| Standard test scenarios and pass criteria | ✔ done · successful | Fixed a set of standard test scenarios with falsifiable win conditions, and got the simulated gate suite to pass them. |
| Emulated-network test rig and baselines | ✔ done · unrated | A test rig with emulated links gave the first real-network numbers, with QUIC, MPTCP and CUBIC as baselines; over the first improvement loop the standard lossy transfer went from 7.97 s to 1.05 s. |
| Combining a fast and slow path | ↷ superseded | Early attempts to add up the speed of a fast and a slow path were judged a failure, but the tests were later shown to be blocked by three hidden problems. |
| What works where, on real hardware | ✔ done · unrated | After the picture of what works where had been overturned three times, the settled real-hardware evidence was consolidated into one verdict; its recommendation became the default settings. |
| Measurement discipline | ✔ done · successful ⚠ | Wrote down the measurement rules every real-network result must follow, such as fixing predictions before a run. |
| Formula-first review | ✔ done · successful ⚠ | After a limit rule turned out to be wrong in shape despite passing every test, every rule must now be written as a formula and derived before it is coded. |
| What actually fills each gap | ✔ done · unrated | An audit of what actually fills each gap left by a missing packet showed that a headline counter averaged two different cases: on one path under 1 % of gaps fill by themselves, on two paths over 92 % do. |
| Every test plan rehearsable offline | ○ next | Making sure every test plan can be rehearsed end to end without the real network, so a long test session does not die on a script bug. |
| Merge check sees smaller changes | ○ next | Making the merge check sensitive to smaller CPU and delay changes, which it currently cannot see. |
| Test hygiene fixes | ○ next | Fixing tests that pass for the wrong reason or depend on which machine they run on. |
| First measurements away from bulk setting | ✔ done · successful | First real-network measurement of the system away from the bulk setting, checking that behaviour changes smoothly as the latency dial moves. |
| Harder network conditions measured | ○ next | Measuring the current system, our BBR controller and the Copa controller on the harder network conditions. |
| Cumulative progress benchmark | ○ next | One measurement of the current system against the early-July version, showing how much each result has improved since. |
| Readouts for the last hand-set numbers | ⛔ blocked | Adding readouts or derivations for the last hand-set numbers, so none hides inside a formula. |
| Owner call: stop, consolidate two-path results | ✔ done · n/a | The owner stopped the chase for aggregating two unequal paths and asked for the results to be consolidated into one verdict. |
| Comparison with QUIC, MPTCP and TCP | ○ next | Measure our tunnel against QUIC, MPTCP and plain TCP on the same tests, as the owner asked. |
| Reviews that recompute a number | ○ next | Before a derivation, a registration or a formula verdict counts, a second agent recomputes its numbers with its own committed script, must find a wrong number planted in the copy it reads, and writes the verdict line itself. |
| Every stored log set is read | ○ next | A check that every archive of stored test-run logs is either read by the standing checks or listed as left out with a reason, so a new set of runs cannot be skipped without anyone noticing. |
| Estimates checked against wire truth | ○ next | On every stored test run, the loss rate the engine feeds its formulas is compared with the loss counted on the wire, per path; a run where they differ by more than a tenth fails, and nothing can be concluded about a formula from a run whose input was wrong. |
| Estimator memory in round trips | ○ next | Each smoothed estimate states how many round trips it remembers, and a test drives a sudden change at the engine's real sample rate and checks how many round trips the estimate takes to follow. |
| Every law runs and moves | ⛔ blocked | For every new set of test runs, a check that each formula actually ran, that its output moved, and that it was not stuck at a limit after start-up, naming which limit set the value. |
| Merge check gets absolute clauses | ⛔ blocked | The merge check compares a change with main, so a fault present in both passes; it gains checks against the truth on each side (fed loss against wire loss, in-flight count against outstanding) alongside the comparison. |
| Predictions fixed before simulator runs | ○ next | Results from the simulators that feed a decision follow the same rule as real-network runs: the cells, the scoring and the prediction are committed first, and the random seeds are derived from that commit so they cannot be picked afterwards. |
| Measurement rules followed by hand | ⚠ open | The rules that would have caught today's faults already existed (prove the mechanism ran, a gauge per limit, formula first, no bulk-only merge check), but nothing checks them, so they held only where someone remembered. |
| Delay scripts read in-flight 4 % high | ⚠ open | waits.py stamps ticks to 0.1 s on 250 ms ticks, so its per-tick in-flight count reads 3.9-4.3 % high on every c8 row; scored room and kappa values carry it. Fix in a new reader, not in waits.py, whose outputs are pinned. |
| Void class for late source collapses | ⚠ open | Simulator rounds void a row only when the source stops for 2 s; 43 of round 2's 928 valid rows had the source rate collapse below half for 2 s or more with the store still full (most with the fast leg silent: the lost-path chain recovering inside the 6 s timer). Register a source-collapse void (2 s) with the next simulator round. |
| Delay scripts correct off Bulk | ⚠ open | Fix the c8 delay scripts (reread.py, law.py, waits.py): in-flight from first placements plus retransmits with coded datagrams out, holes including send-buffer drops, sender backlog only where drops are flat, and the 4 % tick-stamp bias. Re-score the merged c8 delay numbers on the corrected reader and re-set the VM draft's S3 band before registration. |
| VM stage: our BBR at fixed stores | ○ next | A small VM stage running our BBR with and without the hand-off gate at fixed per-path pools, to see whether the VM also holds BBR's start-up windows when the store limits the legs at full rate, and whether the gate's admission bound ever closes there. Goes into the next batched VM session. |
| Stage C harness table | ○ next | VM tests of laws that read the delay setting need stage C (preset nudges, CAND only), but the harness only has its scorer, not its run table, so the simulator stood in for it. |
| No guard sees laws on the kernel tunnel's intake | ○ next | The speed tests and the simulator feed the tunnel through an in-memory device that waits instead of losing packets, so they cannot see anything that acts on the real kernel device's queue; a simulated TCP-like sender against the real engine becomes the standing check. |
| Gauge for the receiver's resequencing wait | ○ next | The tunnel cannot yet measure how long the receiving end holds packets back to put them in order, so the intake law's look-back time stays a lower bound of the real round trip. |
| Real-network run | ⚠ open | Run the tunnel over real internet paths, not only emulated ones. |
| Whole design against 0.2.0 | ✔ done · successful | The success test for the two-prices-and-order-dial design: the finished machine against the 0.2.0 machine at every preset, registered before the run. |
| Diag logging braked the client | ✔ fixed | Main's per-entry gap-verdict diag lines (up to 2 M per row under --diag 1) slowed the client sender, so VM rows with diagnostics on measured a braked engine at Realtime on fast links. |
| Visualizer and engine share one code | ⏸ parked | Letting the visualizer call the same code as the engine, so the model cannot drift from it. Formulas live in raptorpath-math; the give-up decision lives in raptorpath-core, which the model calls. |
| Unified FEC/ARQ model paper | ✔ done · unrated | The first full write-up of the model that combines forward error correction (FEC, repair data sent ahead) with ARQ (re-sending what was lost). |
| Shared math library and browser simulator | ✔ done · successful ⚠ | A browser simulator that runs the same math as the real code. |
| Visualizer rebuilt on one smooth law | ✔ done · successful ⚠ | Rebuilt the visualizer around one smooth law across the latency dial, with an automatic test that forbids any mode switch. |
| Hand-picked numbers without derivation | ⚠ open | Open problem: about twenty numbers in the code were picked by hand and have no derivation behind them. |
| Paper versus engine reconciliation | ⏸ parked | Compared every claim in the paper with what the code actually does and listed the mismatches; a few questions wait on the owner. |
| Audit of every formula | ✔ done · unrated ⚠ | Audited every formula in the system for where it comes from and whether it has been checked in real conditions, and ranked the fixes. |
| Hints as named points only | ⛔ blocked | Removing the places where the engine still changes behaviour by the name of the preset instead of following the latency dial smoothly. Two remain open: one symbol size at every delta, and the gate's spare test that follows the send size. |
| Visualizer model fixes | ⛔ blocked | Applying the owner's calls to the visualizer's model and proving it stays smooth across the dial. |
| Paper fixes: path choice, our BBR | ○ next | Correcting two places where the paper does not match the code. |
| Four unstated rules added to paper | ○ next | Writing four small rules into the paper that the code uses but the paper never states. |
| Owner call: three dials | ✔ done · n/a | The owner made reliability a third dial beside bandwidth and tail latency: the use case fixes two of them and the channel decides the third. |
| Owner rule: no mode switches | ✔ done · n/a | The owner ruled out hard cutoffs and any switch between codes or pipeline modes in mid-stream: behaviour has to change smoothly out of one set of formulas. This became the standing no-mode-switch rule. |
| Hand-off latency read in coarse steps | ⚠ open | The sender measures how long the network thread takes to pick up waiting data, but it only ever reads one of three values, so the gate limit is up to about a fifth too high and jumps in steps. |
| Gate limit capped by the acknowledgement rate | ⏸ parked | A proposed change to the hand-off gate: cap its limit by the rate at which the network actually acknowledges data, so the limit cannot jump to two or three times its normal value after the controller restores its window. |
| Knob design v1: lifetime seconds | ↷ superseded | Replace the delivery share as a setting with three numbers the application states: how long data stays worth sending (lifetime, in seconds), how much each millisecond costs, and how long the receiver may hold data behind a gap. The share delivered becomes a reported result, never a promise. |
| Honest clocks for every law | ○ next | Decide which measured round trip each law needs (queue-free, smoothed, per path) and feed it from an estimator that measures it honestly; thirteen laws read the app-echo round trip today. |
| Smoothed round trip that actually smooths | ⛔ blocked | The smoothed round-trip time applies its 1/8 gain per sample at thousands of samples a second, so it remembers well under one round trip; make it smooth over round trips as RFC 6298 assumes. |
| Delete laws that no longer run | ▶ in progress | Several ledger rows describe code that is already gone or never decides anything: the taper copy (deleted by ADR-0079), the browser model's cut-time function, four static store switches, the cross-path repair opt-in. |
| Correct the formula ledger against the code | ○ next | The derivation workers found about 35 places where the formula ledger disagrees with the code or the stored data (missing pinned tags, stale gauges, wrong dependencies, stale line numbers). |
| Outage backlog kept at Realtime | ⚠ open | On main, Realtime (delta 50) still runs lambda = inf, so the late data of a path outage is kept and delivered: 145 ms mean delay inside a 30 s dark window against 45 ms at a finite lambda, everything delivered (docs/results/lambda-sweep.md, O1-S). The fix is Realtime's finite lambda (model-lambda-change-c); closes when its proof shows the dark-window drop. |
| Repair rate sized for a wider window than each repair covers | ⚠ open | Open problem, found while planning the repair stage and confirmed by an independent read: the repair rate is sized as if each repair protects a whole window, but each repair only covers about half of it (3 units against a window floor of 16 at call rates), so the promised protection (99.7 %) is far above what the coding delivers (about 80 %). The window floor of 16 and the saturation knee also bind over the operating range; each needs a ledger verdict. |
| Visualizer on the delivery price | ✔ done · unrated | Update the interactive simulator to the delivery price lambda: the delay price delta, lambda (how much complete delivery is worth) and the order hold H as dials, with the give-up decision taken by the engine's own code; the retention dial and the lifetime are gone. Step 9 (the page's lambda dial) is left. |
| Order hold H per stream | ✔ done · unrated | How long the receiver should wait for a missing packet before delivering the ones behind it out of order, as one smooth function of the latency price. Whether Bulk and Auto keep strict order depends on a new number, the price of one out-of-order delivery, to be measured. |
| Units checked along ledger edges | ⛔ blocked | Each formula's inputs state their unit and what they are counted per (handed over or sent, per sample or per round trip), and a check fails when a formula reads an estimate in a different unit from the one it is produced in. |
| Ledger rows after the flip | ○ next | Update the law ledger's quinn BBR rows now that our BBR is the default and quinn's BBR is only the legacy override. |
| Retire ledger row K13 | ○ next | The simulator's stock-quinn arm that ledger row K13 describes was removed with the switches; record the row's verdict as retired instead of leaving it open. |
| Two prices and order dial | ▶ in progress | The owner's second knob design: the delay price (bandwidth against latency), a delivery price (how much complete delivery is worth) and the order hold (how long a stream waits behind its own gap). The correction rate, the give-up age and the delivered share are results, never set. |
| Delivery price at infinity | ✔ done · unrated | The delivery price lambda built into the engine at lambda = infinity at every preset, proven identical to main on the VM. |
| Retention dial rho removed | ✔ done · unrated | The old rho < 1 code is deleted; lambda = infinity is the old rho = 1; old window_reliable settings are refused at startup. |
| Realtime lambda sweep | ✔ done · unrated | Measure the Realtime delivery-price curve (delivered share against delay, steady rows and a one-path outage) on current main, so the owner can declare Realtime's lambda. |
| Realtime finite lambda | ✔ done · very-successful | ADR-0098 change (c): Realtime's finite delivery price at the owner's value, with its protocol version bump and VM proof. |
| Optional application-set lifetime | ⏸ parked | After 0.3: let an application state how long its data stays worth sending, as an optional cap beside the delivery price. It needs its own derivation with lambda first, because two deciders on one hole are refused (ADR-0098 decision 8). |
| One metrics system: design | ⏸ parked | A design for one metrics system that feeds the status page, the logs and standard monitoring tools, including a packet-level recorder. |
| Observability implementation | ⛔ blocked | Building one metrics system that feeds the status page, the logs and standard monitoring tools. |
| User docs and known limits | ○ next | Keep README, status page and known-limits in step with the code (wire version 13, full delivery at every preset, no partial-delivery setting). The 0.1 setup guide and known-limits page exist. |
| TCP proxy mode | ○ next | Optionally end the user's TCP connections at the tunnel and carry only their data, so a full tunnel pauses the sender directly instead of dropping; UDP and QUIC still go through the entrance limiter. |
| Entrance rate stage | ⏸ parked | Find, without a hand-set number, the rate just under what the tunnel delivers, and follow it when a path fails, so the per-flow queues at the entrance are not overrun. |
| Entrance drop state after an outage | ⚠ open | After a path outage the entrance's per-flow drop logic treats the backlog that waited out the outage as a standing queue and drops it in a burst. |
| Longer soak | ⚠ open | Run the real tunnel for 24 hours to show memory settles. |
| Release 0.2 | ✔ done · unrated | Second preview: lower delay near capacity, shorter stalls after one-way outages, a fixed restart race; same scope as 0.1. |
| Release 0.3 | ✔ done · unrated | Third preview: one machine set by two prices and an order hold; Realtime gives up late resends (lambda 124) and releases packets as they arrive; proven against 0.2 on every preset and soaked 4 h. |
| Base connection layer | ✔ done · successful | The base connection layer the engine runs on: handshake and versioning, TLS certificate pinning, moving a live connection between paths, packet sizes fitted to each path (MTU), keepalive and dead-path detection, and routing set-up through the Windows tunnel driver (wintun). |
| Defect fix program | ✔ done · successful ⚠ | A two-day program fixed self-caused defects, including a clean single path that could not finish a transfer, truncated loss reports and wrong loss-estimator feeds; two findings were recorded but not fixed. |
| Workspace restructure | ⏸ parked | Reorganising the repository layout in stages; the documentation and tools moves are done and the code splits are still open. |
| Three known defects left unfixed | ⚠ open | Open problems recorded but not fixed: a loss estimate that never drops below a small floor, extra sender CPU when spreading over two paths, and an old acknowledgement option that releases too much. |
| Tests for unused code and config | ⏸ parked | Tests that fail when a function has no production caller, a passed parameter is ignored, or a config key does not reach the entry point that should read it. |
| Model check over the real code | ○ next | Point the recovery model at the engine's own decision functions, once those are extracted: the tail-sweep target and the intake pause. The give-up decision already lives in raptorpath-core. |
| Make the compiler report dead code | ⛔ blocked | Make most of the engine's items crate-private so the compiler reports dead code. |
| Remove 24 dead functions | ○ next | Delete code the audit found dead (22 functions, 2 parameters) and the tests that only test those dead copies. |
| Ledger and rule claims checked | ○ next | A check on every push that what the formula list and the project rules claim is true of the code: each named function and test exists, each named check really runs, and each item marked as owed points at open work. |
| Leftover lists get owners | ○ next | Every list of known failures that a check tolerates (surviving mutants, pinned formulas, quarantined and ignored tests) needs a class, an open work item and a date on each line, and a nightly job left red for two nights fails the build. |
| Push-range merge rule for law fixes | ⛔ blocked | A CI check over each pushed range: a commit that changes an engine law must name the defect it fixes, have shown that defect red first, and name a stored guard result with an off-Bulk stage; a change touching a law's code without that must say why no law changes. |
| Red tests proven red | ○ next | A test may be called failing-on-today's-code only when CI has run it and seen it fail with the message it names; a failure for any other reason, or a test the scanner cannot classify, fails the build. |
| Every surviving mutant classed | ○ next | Each mutation of the maths code that no test notices is labelled as harmless, dead code to delete, or a missing test with an open work item, and the list may only shrink. |
| No claimed-tested function survives mutation | ⛔ blocked | If the rules or the formula list say a function is covered by a test, a mutation of that function that no test notices fails the weekly check. |
| Simulator truth checks, full set | ○ next | The simulator's truth checks widened to two unequal paths, all three delay settings and every estimator the formulas read: fed loss against dropped packets, round-trip clocks against the configured delay, and delivered rate against the link for each congestion controller. |
| Mutation runs on engine laws | ⛔ blocked | The weekly mutation run is extended from the maths library to the engine's own formula files, and only those, so a formula or an accounting step that no test pins shows up. |
| Pinned-formula check reads old logs | ⚠ open | The check that flags formulas stuck at a limit reads only the log sets it was built on; the runs committed since are never read, and 104 cells it tolerates have no owner or date. |
| Surviving mutants listed, never read | ⚠ open | The weekly mutation run tolerates 380 known survivors and fails only on a new one, so 20 survivors in a function the project rules call tested went unread for eleven days. |
| Coverage job red nine nights | ⚠ open | The nightly per-setting coverage job failed nine nights in a row and nobody acted on it; its table is only a report, so code that never runs does not fail anything. |
| Sim orders same-tick events nondeterministically | ⚠ open | One simulator test row (a refused stranger on two paths) can produce two different packet traces from the same binary, because events at the same virtual instant sometimes swap order. |
| Remove disarmed select arms | ○ next | A few never-firing branches were kept in the sender and receiver event loops only so the simulator's seeded poll order, and with it every pinned trace, stays unchanged; they should go together with one deliberate trace re-capture. |
<!-- END GENERATED: plain-words -->

## Ready now

<!-- BEGIN GENERATED: ready-now -->
**vm**

- `meas-adversarial-cells-run`: Harder network conditions measured
- `meas-progress-baseline`: Cumulative progress benchmark
- `place-vm-below-floor-gauge`: Per-path below-floor gauge session
- `meas-compare-quic-mptcp-tcp`: Comparison with QUIC, MPTCP and TCP
- `rec-defect-full-store-holes`: Main's c8 in-order delay sits at seconds under a pinned sender store
- `meas-vm-bbrrs-static-store-stage`: VM stage: our BBR at fixed stores
- `store-pool-n3`: Store pool at three paths
- `place-defect-reorder-hold-at-capacity`: Reorder hold at full capacity
- `perf-throughput-ceiling`: Tunnel top speed unmeasured
- `rel-entrance-reset-after-outage`: Entrance drop state after an outage
- `rel-soak-long`: Longer soak
- `meas-real-network-run`: Real-network run
- `perf-defect-rate-control-cap`: Rate control caps fast paths
- `perf-defect-tun-ring-drops`: Kernel TUN ring drops before the flow stage
- `cc-defect-bbrrs-startup-residual-growth`: Startup window above its target

**host-cargo**

- `rate-delta-jitter-fix`: Jitter margin reads wrong direction
- `place-defect-slow-leg-horizon`: Slow-leg repair arrives too late
- `rate-fix-rate-readout`: Repair-rate readout
- `meas-guard-resolution`: Merge check sees smaller changes
- `meas-test-hygiene`: Test hygiene fixes
- `rec-fix-perleg-clock-n1`: Per-path loss timer, one rule
- `rec-fix-nack-throttle`: Hidden re-send limit: measure, then justify
- `infra-test-model-real-decisions`: Model check over the real code
- `infra-dead-code-batch`: Remove 24 dead functions
- `cc-fix-copa-floor-ratchet`: Copa queue detector that sees a long queue
- `rate-fix-loss-estimator`: Loss estimator that reads bursty loss
- `rate-fix-burst-variance`: Loss-burst variance as its sentence defines it
- `rec-fix-recovery-timer`: Recovery timer that is a timeout, not a poll
- `place-fix-load-term`: Placement load term that reads the real queue
- `cc-fix-bbrrs-ack-height`: Gauge and provenance for our BBR's ack-height term
- `perf-fix-send-buffer-bound`: Send buffer bound in step with the pooled store
- `infra-gate-sim-truth-matrix`: Simulator truth checks, full set
- `meas-gate-estimator-memory`: Estimator memory in round trips
- `cc-defect-gate-spare-turn-size`: Gate spare test follows send size
- `rate-hint-symbol-size`: One symbol size at every delta
- `rec-defect-pthresh-never-fires`: Packet-threshold loss detection almost never fires
- `rec-resend-cooldown-n1`: Resend cooldown at one path breaks the same-rules requirement
- `rate-defect-slot-path-under-sends`: Repair slots send less than the rate given
- `infra-defect-sim-same-tick-order`: Sim orders same-tick events nondeterministically
- `infra-disarmed-select-arms`: Remove disarmed select arms
- `cc-defect-realtime-standing-queue`: Realtime holds a standing queue
- `meas-stage-c-harness`: Stage C harness table
- `rec-defect-reaccept-test-flaky`: server_reaccept_binary is load-flaky
- `rel-proxy-mode`: TCP proxy mode
- `cc-fix-bbrrs-k2min`: Two-flight minimum for the rate sample
- `meas-guard-kernel-tun-blind`: No guard sees laws on the kernel tunnel's intake
- `meas-receiver-hold-gauge`: Gauge for the receiver's resequencing wait

**no-cargo**

- `store-law-derivation`: Deriving the in-flight data limit
- `store-sampler-design`: How the in-flight limit samples delay
- `meas-defect-cr61-large-pool`: Collapse detector misfires on large limits
- `rec-framing-followups`: Framing fix leftovers
- `rate-overprovision-verdict`: Too much repair sent: verdict
- `rate-adr50-split-unwired`: Decided repair-budget split never wired
- `meas-harness-robustness`: Every test plan rehearsable offline
- `rec-retx-behind-source`: Do re-sends wait behind new data
- `model-fix-paper-p2`: Paper fixes: path choice, our BBR
- `perf-fix-burst-bound`: Deriving the send-burst size
- `model-fix-paper-p3`: Four unstated rules added to paper
- `model-defect-tau-o-quantized`: Hand-off latency read in coarse steps
- `place-fix-temperature`: Placement temperature re-derived
- `model-fix-clocks`: Honest clocks for every law
- `store-fix-allowance-inputs`: Honest inputs for the store allowance
- `store-fix-holding-time`: Store limit from the right holding time
- `rate-fix-pfec-engine-gap`: Repair success law against the engine's own outcomes
- `rate-fix-window-clamp`: Repair window law that responds to loss
- `model-ledger-corrections`: Correct the formula ledger against the code
- `model-defect-stale-backlog-high-delta`: Outage backlog kept at Realtime
- `model-defect-rate-vs-span`: Repair rate sized for a wider window than each repair covers
- `meas-gate-review-repro`: Reviews that recompute a number
- `meas-gate-archive-manifest`: Every stored log set is read
- `meas-gate-truth-ratios`: Estimates checked against wire truth
- `infra-gate-ledger-claims`: Ledger and rule claims checked
- `infra-gate-residue-reader`: Leftover lists get owners
- `infra-gate-defect-test-scanner`: Red tests proven red
- `infra-gate-mutants-classed`: Every surviving mutant classed
- `meas-gate-sim-registration`: Predictions fixed before simulator runs
- `rate-defect-pslot-steady`: Proactive repair slots fire in steady state
- `rate-defect-loss-feed-low-rate`: Loss feed over-reads at low rate
- `place-defect-spill-queue`: At c8 placement queues the fast leg because both inputs of its load term are dishonest
- `meas-defect-waits-f-bias`: Delay scripts read in-flight 4 % high
- `cc-defect-bbrrs-bhat-overread`: Our BBR's rate estimate over-reads under jitter
- `meas-void-source-collapse`: Void class for late source collapses
- `meas-reader-off-bulk`: Delay scripts correct off Bulk
- `model-ledger-after-flip`: Ledger rows after the flip
- `store-defect-anchor-noise`: Store cap anchor reads noise
- `cc-law-resend-silent-leg`: Resend rate into silent leg
- `rel-user-docs`: User docs and known limits
- `rec-law-dead-path-horizon`: Derive the dead-path horizon
- `model-ledger-k13-retire`: Retire ledger row K13

**none**

- `rec-defect-qclk-clamp`: Retransmit timer stuck at its limit
- `rec-defect-hole-law`: Loss-detection rule never measured in use
- `rec-defect-refresh-input`: Re-report timer reads a fixed delay
- `rate-defect-pfec`: Repair-success estimate jumps, not curves
- `store-defect-cap-constant`: In-flight limit stuck at its ceiling
- `cc-defect-copa-minrtt`: Minimum delay includes our own queue
- `model-open-constants`: Hand-picked numbers without derivation
- `infra-defect-recorded-not-fixed`: Three known defects left unfixed
- `rec-defect-base-duplicates`: Unexplained duplicate packets on main
- `infra-defect-pinned-check-frozen`: Pinned-formula check reads old logs
- `infra-defect-mutants-baseline-unread`: Surviving mutants listed, never read
- `infra-defect-seat-coverage-unread`: Coverage job red nine nights
- `meas-defect-rules-by-hand`: Measurement rules followed by hand
- `rate-defect-one-path-delay`: Realtime one-path delay doubled
- `rate-lambda-bands-read`: Read lambda bands in proof packs
<!-- END GENERATED: ready-now -->

## Running

<!-- BEGIN GENERATED: running -->
**host-cargo**

- `model-delete-dead-laws`: Delete laws that no longer run

**no-cargo**

- `model-delivery-triangle`: Two prices and order dial
<!-- END GENERATED: running -->

## Built, waiting

<!-- BEGIN GENERATED: built-waiting -->
_None._
<!-- END GENERATED: built-waiting -->

## Waiting on the owner

<!-- BEGIN GENERATED: waiting-on-owner -->
- `rate-user-rate-law`: Owner calls on repair-rate mismatches
<!-- END GENERATED: waiting-on-owner -->

## VM queue

<!-- BEGIN GENERATED: queue -->
1. `cc-vm-68u-app-limited`: Check of the idle-sender BBR fix. First: the fix is built and its rehearsal is running; later sessions read the controller it changes.
2. `perf-vm-68v-gate-cpu`: Gate CPU and timer counter session. Second: it follows plan 68u and prices the gate cost that blocks the scored hand-off test.
3. `model-vm-handoff-gate-guard`: Scored test of the hand-off gate. Third: the guard scores CPU, so it waits for plan 68v, and it needs the fixed controller from plan 68u.
4. `cc-vm-bbrrs-alone-guard`: Scored test of our BBR without the gate. Right after plan 69: it runs on the plan-69 binaries, and the owner asked where our BBR stands (2026-12-01).
5. `place-vm-below-floor-gauge`: Per-path below-floor gauge session. Fourth: a diagnostic of an existing defect, after the sessions that gate engine changes.
<!-- END GENERATED: queue -->

## Timeline

<!-- BEGIN GENERATED: timeline -->
[The timeline](roadmap/timeline.md) shows every dated node as a bar from its start to its end.

Generated on 2027-01-02.
<!-- END GENERATED: timeline -->

History before November 2026 is reconstructed from commits, status sections and ADRs, plus a few items from the session record (each says so in its notes); dates marked as placeholders in a node's notes are approximate. May and June 2026 have no commits, so no node starts or ends in them.

## Done, by month

<!-- BEGIN GENERATED: done-by-month -->
<details><summary><b>Jan 2027</b>: 4 done</summary>

- `meas-leak-0-3`: Leak test on the 0.3.0 soak binary (✔ done · mixed). The 0.3.0 memory growth after both-path outages is bounded (plateaus at 15 to 25 MiB per process, below the earlier binary); the single-path Realtime step was not covered.
- `meas-rt-tcp-cost`: Realtime held-TCP cost, seat by seat (✔ done · successful). Both dials hold the Realtime held-TCP cost together: removing lambda or H alone recovers 59 to 73 % of the 0.39 ln loss, removing both 96 %; the loss also shows on a 9 Mbit/s paced flow, and the local sender is not the seat.
- `rec-defect-path-stall`: Single-path outage stall at Realtime (✔ fixed). Fixed: the diagnostics tick no longer expires live charges; on VM1 the Realtime one-path ping gap fell from up to 6.2 s (8 of 12 outages over 3 s) to at most 2.2 s (0 of 12).
- `rel-0-3`: Release 0.3 (✔ done · unrated). Third preview: one machine set by two prices and an order hold; Realtime gives up late resends (lambda 124) and releases packets as they arrive; proven against 0.2 on every preset and soaked 4 h.

</details>

<details><summary><b>Dec 2026</b>: 118 done, 20 abandoned</summary>

- `infra-test-ci-gate`: CI on every push (✔ done · unrated). Run the gate tests, the math and core tests and the harness tests on GitHub Actions for every push, plus a nightly full run with a repeat job for flaky tests.
- `meas-defect-c8-bimodal`: Two-path baseline runs sometimes collapse (✔ fixed). Open problem: on the hardest two-path test, the control runs sometimes fall back to using only the fast path, which makes results very noisy.
- `meas-defect-diag-rtp-ms`: Delay readout prints whole milliseconds (✔ fixed). Open problem: one diagnostic line rounds the delay to whole milliseconds, which hides small delays on fast links.
- `meas-defect-eta-witness`: Finish-time check uses the wrong delay (✔ fixed). Open problem: the script that checks the finish-time prediction uses a different delay than the formula itself, and one of its checks fails.
  - Sender ETA exit flush (2026-09-30)
- `meas-defect-rtp-floor`: Merge check misreads start and end (✔ fixed). Open problem: one reading in the merge check measured the start or the end of a run rather than the network path, so it scored good fixes as worse.
- `meas-validation-gap-review`: Why the tests missed the formula defects (✔ done · unrated). Review the testing and review setup with Fable once the ledger derivations and their reviews are complete, and write an improvement plan so defects like a law reading its own queue, a count that never charges recovery, or a law pinned at its clamp are caught when the code lands, not months later.
- `model-bound-tests-unrun`: Three planned checks never ran (✔ fixed). Open problem: three checks planned for the last test session, including the visualizer build, were never run and move to the next session.
- `model-defect-ge-after-outage`: Burst estimate explodes after a long outage (✔ fixed). Open problem, found in the simulator, which uses the engine's shared burst estimator: after a long total outage at a high send rate the estimator's memory of good-after-bad transitions decays to nearly zero, so the first good packet makes the estimated burst length about a hundred million and the loss variance about 2 000. The repair rate then sits at its cap until the estimate settles (about 3 s at 1 000/s, 0.1 s at 10 000/s). Whether the engine reaches this state depends on how it feeds the estimator after an outage (one lump on the first ack).
- `model-defect-inflight-count`: Engine in-flight count reads low (✔ fixed). The engine's per-path in-flight count, read by the send gate, the repair clamp and placement, is about 60 times below what is actually outstanding, so those three never see the real load.
- `model-defect-placement-blind`: Placement blind to the send queue (✔ fixed). Placement chooses a path by its network round trip and an in-flight count that reads near zero, so it cannot see data already waiting in the send queue and overloads the slow path.
- `model-defect-quinn-queue`: Network library queue unmanaged (✔ fixed). Everything the sender hands over waits in one first-in first-out queue in the network library, with no priority and no deadline, so resends and control messages wait behind hundreds of new datagrams.
- `place-per-leg-state`: One record per path: design (✔ done · unrated). A design for keeping all of each path's measurements in one place instead of in several slightly different copies.
- `place-user-perleg-questions`: Owner calls on per-path record design (✔ done · n/a). Owner decision on five open design questions for keeping each path's measurements in one place.
- `rate-defect-lowrate-cancel`: Low-rate repair cancelled by acks (✔ fixed). At a low sending rate each packet is acknowledged before the next one goes out, and every acknowledgement cancels the repair it owed, so Realtime at 36 packets a second sends about 2.5 % repair where its own law asks for about 45 %, on every design.
- `rate-defect-taper-inert`: Repair-timing shape has no effect (✔ fixed). Open problem: the law that shapes when repairs are sent has no effect as the code calls it, so repairs go out at the flat rate.
- `rate-k4-input-checks`: Two repair-test readings explained (✔ fixed). Two readings from the paced repair test needed explaining before the comparison with the model. The jitter allowance reads the jitter of the wrong direction, so it always sits at its minimum (an engine defect to fix). The repair share only looked too high because the bound it was checked against forgot one kind of repair slot.
- `rec-defect-shedh-frozen`: Receiver hold clamp runs as a constant (✔ fixed). First report of the receiver in-order hold bind fraction (VM batch 1, stages A and R1, one-way bulk rows): the clamp input is frozen there, because the receiver takes the largest path SRTT seen by a sender that sends almost nothing, so the hold is 60 ms (the floor) at c2 and 200 ms (an unmeasured 50 ms default times 4) at c8 on every row. The dial branch never ran (shedding is off at rho = 1) and the hold has no effect at rho = 1. A law measured pinned over its range: needs a ledger verdict.
- `store-defect-allowance-short`: In-flight safety margin too small (✔ fixed). Open problem: with correctly measured delay floors, the in-flight data limit's safety margin is too small on the 100 Mbit single-path test, so it would set the limit below the point where throughput tops out.
- `store-w1-who-limits`: What enforces the latency setting (✔ done · unrated). Working out whether the congestion controller or the in-flight data limit should carry the latency setting; the answer so far is the limit.
- `cc-bbrrs-r2`: Our own BBR: second round fixes (✔ done · unrated). Second round of fixes to our own BBR controller, aimed at keeping the collapse fix without its costs.
- `cc-defect-bbrrs-app-limited`: Our BBR forgets the link rate when the sender idles (✔ fixed). When the application sends little, our BBR controller still trusts the low delivery rate it measures and shrinks its estimate of the link, so its window can shrink to about one video frame and a short loss run then stalls the path.
- `cc-defect-bbrrs-c8-goodput`: Our BBR loses 2.7 % goodput at c8 against main (✔ fixed). In plan 69c1, our BBR alone moved 2.7 % less data at c8 than main (p 0.0001). Most of the lost time is the drain after the last new data, which starts with more open holes; the link to the full-store defect is inferred and its size did not replicate on stage K.
- `infra-defect-recovery-account-scope`: Recovery account misses in-flight count (✔ fixed). The bookkeeping check proves every stored packet ends acked, dropped or owed, but the separate count of data in flight has no such check, and it read about 60 times low without any test failing.
- `infra-gate-offbulk-harness`: Harness for the off-Bulk guard (✔ done · unrated). Build the pieces the off-Bulk merge guard needs before its first use: the family scorer over stage and cell pools, the changed law's gauge witness, the truth-ratio checks, the guard file writer, the stage rule script over the ledger, a registration-driven plan driver, and a same-binary calibration session.
- `infra-gate-sim-truth-slice`: Simulator checks count against truth (✔ done · unrated). In the simulated network, where the truth is known exactly, a single-path run with loss checks on every tick that the engine's count of data in flight is at least what is on the link, and the same run without loss shows the check stays quiet when nothing is wrong.
- `infra-test-sim-engine`: Deterministic simulation of the engine (✔ done · unrated). Run both ends of a transfer in one process on a virtual clock, so a stall or timeout test replays exactly and runs in a fraction of a second.
- `meas-guard-bulk-blind`: Merge check only tests bulk (✔ done · unrated). The standard merge check runs only at the bulk setting, which sends no repair, so it cannot see any change to the repair path; it gets stages at the other settings, and until then no engine change merges on it alone.
- `model-ledger-derivation-wave`: Derive every open ledger law (✔ done · unrated). Derive or plan every law in the formula ledger that does not read OK, each with how its correctness is verified: a test failing on today's code, anchor values, continuity through presets, a bind gauge per clamp, an execution witness.
- `model-vm-handoff-gate-guard`: Scored test of the hand-off gate (✔ done · unrated). The scored real-network test of the hand-off gate against main, after the controller fix and the gate cost are measured.
- `perf-bbrrs-ring-fix`: Cheaper bookkeeping in our BBR (✔ done · unrated). Cutting the per-packet bookkeeping cost of our own BBR controller to at most twice that of the standard one.
- `cc-defect-bbrrs-c2-goodput`: Our BBR loses about 1 % goodput at c2 (✔ fixed). On stored side-by-side rows our own BBR without the gate delivers about 1.2 % less than the standard BBR at c2 Bulk, and the gate adds nothing on top; find why.
- `cc-defect-copa-cwnd-maxclamp`: Copa's window sits at its ceiling on most c8 ticks (✔ fixed). On main's c8 runs Copa's per-path window sits at its fixed 10 000 ceiling on about half to nine tenths of the ticks, so every law that reads the window (placement's load term among them) reads a clamp, not a measurement.
- `cc-defect-quinn-bhat-low`: Quinn BBR bandwidth estimate follows clock (✔ fixed). quinn estimates link speed from one packet over the time since the previous driver poll, so the estimate follows the clock: about 10 Mbit/s on the simulator's 1 ms clock, several times too high on real machines. The tiny window that let the simulator lose its fast leg every 10 s exists only in the simulator; 474 VM rows show no leg death.
- `cc-defect-quinn-bhat-vm-overread`: Quinn BBR over-reads bandwidth on VM (✔ fixed). On real machines quinn's bandwidth estimate is several times the link, set by a host-timing extreme, so main's fast-leg queue sits at a different level in every run (69-203 ms round trip on a 10 ms path); any result scored on main's round trip or in-order delay inherits that spread.
- `meas-defect-auto-store-identity`: Auto c8 in-flight exceeds the store (✔ fixed). On the 12 pinned Auto rows of plan 69b, the round-trip occupancy reads 5 300-7 300 against about 4 086 outstanding, so the store identity has no solution and the delay law fails; the same binary at Bulk replicates. Find why.
- `meas-defect-quinn-rttmin-below-prop`: Quinn minimum RTT stamped too early (✔ fixed). quinn times an acknowledgement from a clock reading taken before the acknowledgement arrived, and keeps the smallest such sample forever, so its minimum round-trip time can read below the link's own delay, down to zero; main's default controller reads that value.
- `meas-defect-sim-store-halving`: The simulator's store cap halves on a 10 s grid in some rows (✔ fixed). In 40 simulator rows the fixed store cap dropped to half, mostly at 10k + 2.2 s; it voided cells in both placement rounds. Being diagnosed: likely one path going inactive.
- `meas-quinn-rttmin-main-effect`: Effect of the early stamp on main (✔ done · successful). Screen stored long runs of main on single- and two-path cells for quinn's probe window at each 10 s mark, to see whether main's controller actually runs on the latched-low minimum round trip, before spending VM time.
- `meas-quinn-stamp-age`: Measure how stale quinn's stamp is (✔ done · mixed). Read how long quinn's endpoint driver spends inside one poll (the time that ages its receive stamp) from the existing task-observation line, before building any new gauge.
- `place-sim-gate-static-store`: Simulator screen: gate at fixed stores (✔ done · mixed). Run the c8 simulator with main, our BBR alone, and our BBR plus the hand-off gate at fixed per-path pools (W up to 768 and a 2048 control), after a fidelity stage that matches the stored gated VM runs, to see whether the gate machine keeps a fast-leg spill queue at small stores.
- `cc-vm-bbr-stack-session`: Scored VM session: BBR plus gate (✔ done · successful). The next scored real-network test of our BBR together with the hand-off gate against main, under a revised clause set that drops the measures that cannot judge (c2 throughput at the link ceiling, CPU across stages) and adds absolute checks (every run finishes, no window collapse, honest loss feed), with the gate's CPU fix reported.
- `store-fix-maxbw-minrtt`: Honest link-rate and delay measurements (✔ done · mixed). An open research problem: nobody has yet found an honest way to measure link speed and minimum delay for the in-flight data limit, after seven failed attempts, so this node may end with a declared fallback instead of a fix.
- `cc-bbrrs-promote`: Our own BBR made the default (✔ done · successful). Making our BBR controller the default, recorded as a new architecture decision.
- `cc-quinn-bbr-collapse`: Default BBR sending window collapses (✔ fixed). Open problem: the default congestion controller can shrink its sending window to almost nothing on fast links because it remembers one unrealistically low delay sample.
- `cc-user-bbrrs-promotion`: Owner call: make our BBR default (✔ done · successful). Owner decision on whether our BBR controller replaces the standard one by default.
- `model-fix-inflight-count`: Honest in-flight count (✔ done · successful). The engine's count of data in flight reads about 35 where about 2 000 datagrams are outstanding on the single c2 path, because two recovery senders do not charge it; two placement laws read it. Fix it.
- `model-sender-queue-law`: Sender hand-off gate (✔ done · successful). Everything the sender hands to the network waits in one unmanaged first-in first-out queue in the network library, so with our own BBR controller the waiting data moved from the link into the sender instead of going away. A hand-off gate keeps only a few milliseconds staged per path, so data waits in the sender's own queue where the lifetime and delay price can act on it.
- `rate-hint-inventory`: Count every hint-keyed site (✔ done · unrated). Find every place where behaviour depends on the preset name, and lock the list so it can only shrink.
- `rec-defect-leg-no-redial`: A path whose connection idles out is never re-dialled (✔ fixed). When one path's QUIC connection closes on its idle timeout, the engine marks the path inactive and finishes the transfer on the remaining paths; nothing ever brings the lost path back.
- `rec-fix-leg-rejoin`: Re-dial dead legs (✔ done · successful). Build the leg rejoin designed in leg-liveness section 8: re-dial a dead leg every 2 s on its own endpoint and path id, revive on a verified handshake, distinct close codes, client session end after its own declared idle timeout, with the tests of leg-liveness section 8.6 (T1-T14) and the six build commits of leg-rejoin-owner-loop.md.
- `rec-rejoin-hs-rtt`: Rejoin handshake from leg RTT (✔ done · successful). Make the reconnect handshake use the path's measured round-trip time, so a lost handshake packet costs about one round trip instead of one to three seconds.
- `cc-fix-stack-qwin-probertt-taper`: Three switched-off fixes made default (✔ fixed). Three small bug fixes that had been merged switched off (the gate reads the fresh window, no full-bandwidth verdict while BBR measures the round trip, taper refresh from the dial) are now always on, with their switches deleted.
- `cod-user-generation-seat`: Owner call: keep cross-path coding (✔ done · successful). Owner decision on whether to keep or archive the optional cross-path coding feature that has never been switched on by default.
- `meas-score-u-at-delta`: Score guards by U at the stage's delay price (✔ done · unrated). VM checks score one number per preset (log goodput minus the delay price times log delay) with the break-even price printed beside it, instead of separate goodput and delay clauses, so a change that slides along the trade-off is judged at the preset's own exchange rate.
- `rate-defect-packer-double-send`: Packer sends two symbols per gate grant (✔ fixed). Off the preset points, one packing step could send two symbols after the gate granted only one, so an occasional extra first send leaked past the gate.
- `rate-hint-packing`: Packing at every delay setting (✔ done · successful). Only Realtime packs small packets together; pack at every setting, with the hold time from the delay dial.
- `rec-resend-same-rules`: Resends follow original rules (✔ fixed). A lost resend must be detected and resent by the same rules as the original packet; with two paths it currently is not.
- `rate-defect-loss-feed-local-drops`: Loss feed counts local send-buffer drops as wire loss (✔ fixed). At c8 the loss the rate laws are fed is 1.26-2.12 times the real wire loss on the fast leg, because datagrams dropped from quinn's full send buffer look like wire loss to the receiver; the formula ledger marks this input OK.
- `rate-hint-config-branch`: Remove Realtime setup branch (✔ done · unrated). A Realtime-only branch in connection setup; delete it if it guards a legacy path, or fold it into the dial.
- `rel-0-1-scope`: First release 0.1 preview (✔ done · n/a). The owner fixed the first release: the Linux tunnel and perf tool over up to two paths, full delivery at every preset (partial delivery experimental), same build at both ends, CLI and config file as the documented settings, authenticated peers by default, Windows only with a recorded working run.
- `perf-config-dropped`: Benchmark tool ignores the config file (✔ fixed). The built-in benchmark client and server never read the config file, so the tail target, the repair overhead cap, certificate pinning and the retention dial ρ cannot be set for a benchmark run.
- `place-defect-auto-leg-dark`: Auto stalls when a leg darkens (✔ fixed). With two paths in Auto, goodput nearly stops for about 13 seconds when one path goes dark, though the other path could carry it.
- `place-defect-stall-gauge-misses-stamp`: Stall gauge misses the stamp seat (✔ fixed). The fail-over term also acts through the Realtime stamp seat and on lossy legs without an outage; its gauge now counts both and the paper says when it binds.
- `rate-hint-queue-target`: Queue target from the dial (✔ done · unrated). A per-preset table of queue targets; replace it with one formula of the delay setting.
- `rate-hint-rho-default`: Preset table for the rho default (✔ done · unrated). The preset picks the default delivery setting; keep it, but read the hint in exactly one place: the preset table.
- `rec-liveness-oneway-gap`: One-way outage liveness gap (✔ done · unrated). After a one-way outage on a single path the path can stay down 5-6 seconds, because the server cannot tell the client it has given up.
- `rel-auth-psk`: Peer authentication by pre-shared key (✔ done · unrated). Both ends share one secret from the config and refuse any peer that does not prove it; today the client accepts any server without a pin and the server accepts whoever connects first.
- `rel-realtime-rho1-default`: Realtime defaults to full delivery (✔ done · unrated). For 0.1 Realtime delivers everything by default like the other presets; partial delivery stays available as an experimental setting.
- `rel-server-reaccept`: Server accepts a restarted client (✔ fixed). After a client restart or an all-path outage over 30 s the server keeps its old session and refuses the client until it is restarted itself.
- `rel-start-with-missing-path`: Client starts with a path down (✔ fixed). A client exits after 30 s if any configured path is down when it starts, even though the session would run fine on the paths that are up; the owner's model is that n-1 of n paths just continues.
- `store-defect-stalled-leg-holds-store`: Stalled live leg holds the store (✔ fixed). During a fast-leg loss stall the stuck generations hold the store window and the source collapses for 1-14 s before any path death (round 2: 90 / 43 / 14 rows at 1 / 2 / 6 s); liveness changes cannot shorten it. Needs a derivation: an earlier cheap death, or placement that stops feeding a leg whose acks stopped.
- `cc-pacing-seam-reading`: First measurement of controller-set pacing (✔ done · unrated). First measurement of letting our controller set the sending pace itself, watching how much data then waits in the send queue.
- `rate-hint-dup-send`: Remove Realtime duplicate send (✔ done · unrated). Realtime alone sends a duplicate of each packet on a second path; make that depend on the dial or remove it.
- `rel-law-intake-delta-seat`: A time bound on the tunnel's intake queue (↷ superseded). Packets waiting to enter the tunnel get a time limit set by the latency dial, so a download no longer makes every other connection wait half a second or more.
- `rel-law-window-cap`: Cap the window at probing need (✖ dead end). Each path may keep only a quarter of a round trip of data queued in the network, so a download's backlog waits in the tunnel's intake, where the latency law can act on it, instead of on the wire.
- `cc-defect-bbrrs-c8-delay`: Our BBR without the gate moves the slow leg's queue into quinn (✔ fixed). At c8 our BBR without the gate reads 1.35-1.45 times the in-order delay of the standard BBR. The slow leg's queue does move into quinn's send queue, but that adds about nothing. The extra delay is time spent waiting for lost packets, while both BBRs keep the sender's store full: under the same full store ours holds more unrepaired holes, because its fast leg's round trip is shorter. The hand-off gate avoids the full store and cuts the delay about 40 times.
- `infra-flags-gone`: Release engine without feature switches (✔ done · unrated). Every behaviour switch in the shipped engine is either made permanent and deleted, deleted with its dead branch, or tied to a named decision that ends it; test hooks live only in test builds.
- `rel-entrance-delta-target`: Entrance target set by the delay dial (✔ done · unrated). How much queue a download may keep at the entrance now follows the delay setting, so a bulk download keeps the pipe fuller and a realtime one keeps today's short queue.
- `cc-vm-bbrrs-alone-guard`: Scored test of our BBR without the gate (✖ dead end). The scored real-network test of our own BBR controller alone (no hand-off gate) against main, with the window-collapse check on the same binary, so the owner can decide whether it becomes the default.
- `meas-sim-main-arm-bracket`: Bracket sim main with bbr_rs (↷ superseded). The simulator cannot model main's controller honestly: on its 1 ms clock quinn's bandwidth estimate is pinned at 10 Mbit/s. Each simulator round keeps main's arm as the fidelity anchor, runs our BBR beside it, names artifact voids as such, uses a large-store control per arm, and claims only what holds in both (or goes to the VM).
- `meas-w1-bracket-fix`: Repair-share bound counts every slot (✔ done · unrated). The check on the measured repair share forgot that some repair slots are spent re-sending old data instead of new repair symbols. The fix adds them, and the model's definition is checked to mean the same thing.
- `model-mode-switch-debts`: Engine still switches on presets (✔ fixed). Open problem: seven places in the engine still switch behaviour on the chosen preset instead of following one smooth rule.
- `perf-handoff-gate-cpu`: Gate costs CPU through a timer (↷ superseded). The hand-off gate costs about 7 % more client CPU per gigabyte; about a third is reading each path state twice per packet, and most of the rest is a 1 ms timer that keeps firing even when the gate is open, on the server too.
- `place-wdiv`: Spreading retransmissions across paths (✖ dead end). A wiring change that lets retransmissions be spread across paths differently has been built but never fully measured.
- `rel-defect-tunnel-standing-queue`: Tunnel builds a seconds-long queue under moderate load (✔ fixed). Through the real tunnel at 60 % of the paths' rate, ping takes half a second on median and up to 2.5 s; after a single path outage replies wait 4-6 s.
- `rel-law-entrance-limiter`: Entrance limiter with flow queues (✔ done · unrated). The tunnel admits traffic just below its own measured delivery rate, keeps one queue per connection and drops or marks early, so a full-speed download no longer makes everything else wait.
- `rel-packaging`: License, changelog, release build (✔ done · unrated). The repo has no license files, version tag, changelog or packaged build, and two tracked files contain the owner's Windows user name.
- `rel-soak`: Long soak of the real tunnel (✔ done · unrated). No test has run the real kernel tunnel for hours; all rows are transfers of seconds to minutes.
- `cc-defect-bbrrs-startup-excess-acked`: Start-up target adds the ACK-burst excess (✔ fixed). During start-up our BBR raises its window target by each burst of acknowledgements, which BBR v1 does only once the pipe is full, so bursty acknowledgements ratchet the start-up window up.
- `infra-defect-nightly-reds`: Nightly test failures (✔ fixed). Three tests fail only in the nightly run: a store-cap band not re-derived after the queue-target change, an intermittent server re-accept test, and two entrance-limiter tests that flake 1 in 30.
- `infra-defect-shed-reach-assert`: Shed-reach test reads a stale sample (✔ fixed). The paced shed-reach test checks the last periodic sample instead of the final books, so a run that finishes early fails and a run that stalls passes.
- `meas-delay-rail-delta`: Delay rail follows the delay price (✔ done · unrated). The scoring rule's delay limit now follows the delay price: strict at Realtime, the old 1.25 at Auto, practically none at Bulk.
- `rec-defect-evidence-watermark`: Loss evidence skips slow-path arrivals (✔ fixed). The loss judge counts later arrivals with a forward-only watermark past the 20th reported hole, so packets on the slower path that arrive after it passed them are never counted and the packet-count loss test can stay silent.
- `rel-0-2`: Release 0.2 (✔ done · unrated). Second preview: lower delay near capacity, shorter stalls after one-way outages, a fixed restart race; same scope as 0.1.
- `meas-content-row`: Content row: paced UDP beside a download (✔ done · unrated). A paced one-way UDP stream next to the download that measures per-packet delay, delivered share and reordering, so the order hold and the delivery price can be scored; with its noise bands on main.
- `meas-seat-map`: Per-seat probe delay map (✔ done · unrated). A diagnostics-only instrument that shows how many milliseconds a probe packet spends in each place inside the tunnel, and the VM map that found the receiver's tunnel-wide order hold as the shared delay.
- `place-defect-tunnel-wide-order`: Tunnel-wide delivery order holds other flows (✔ fixed). The receiver releases packets in one order for the whole tunnel, so a ping that has arrived waits for a download's packets still on the slower path; with a rate set this hold is the whole loaded-ping rise on main.
- `meas-disorder-price`: Measure the price of disorder ω on a TCP-in-tunnel test (✔ done · unrated). Force late, out-of-order deliveries in the tunnel and measure what each one costs an inner TCP flow, so the receiver's ordering hold has a measured price instead of a guess. Runs after VM batch 1. 2026-11-22: the measurement harness is being built on branch omega-harness (new files only, stub-run tested, no VM contact), so it is ready when the VM is free during the sender build.
- `model-ordering-hold`: Order hold H per stream (✔ done · unrated). How long the receiver should wait for a missing packet before delivering the ones behind it out of order, as one smooth function of the latency price. Whether Bulk and Auto keep strict order depends on a new number, the price of one out-of-order delivery, to be measured.
- `model-lambda-inf`: Delivery price at infinity (✔ done · unrated). The delivery price lambda built into the engine at lambda = infinity at every preset, proven identical to main on the VM.
- `infra-defect-lost-evidence`: Lost evidence write-ups (✔ fixed). About 30 write-ups from the temporary work folder (2026-12-17 to 12-24, listed in the notes) were lost before they could be committed; citations of them now say so, and the results stand only on the node notes and commit messages that quote them.
- `meas-defect-diag-brake`: Diag logging braked the client (✔ fixed). Main's per-entry gap-verdict diag lines (up to 2 M per row under --diag 1) slowed the client sender, so VM rows with diagnostics on measured a braked engine at Realtime on fast links.
- `meas-ladder-0-3`: VM1 ladder: v0.2.0 to main (✔ done · unrated). One VM1 session comparing v0.2.0, pre-lambda main, the TUN drain fix and current main at Realtime 100+50, with and without a rate, plus main with diagnostics off: where the Realtime fast-link delay came from, and the proof's pilot.
- `meas-soak-realtime-leg`: Soak with a Realtime leg (✔ done · unrated). The 4 h soak runs only Auto today; add a Realtime leg (and the content row) so the release soak covers the changed preset.
- `model-law-delivery-price`: Delivery price lambda (✔ done · unrated). A second price beside the delay price: how much one percent more delivered data is worth; a resend is sent only while it can arrive within 1 + (1 + lambda)/delta times the stream's normal delay, otherwise the packet is given up and reported.
- `model-rho-seat-delete`: Retention dial rho removed (✔ done · unrated). The old rho < 1 code is deleted; lambda = infinity is the old rho = 1; old window_reliable settings are refused at startup.
- `rate-defect-realtime-rate-pin`: Rate limit pins Realtime (✔ fixed). With --rate-limit set, Realtime on 100+50 links carries only about 20 Mbit/s whatever the limit (30-36 % of its no-rate speed) while the limiter itself never binds; the known-limits advice to set a rate rests on this.
- `model-lambda-sweep`: Realtime lambda sweep (✔ done · unrated). Measure the Realtime delivery-price curve (delivered share against delay, steady rows and a one-path outage) on current main, so the owner can declare Realtime's lambda.
- `infra-stage-e-scorer`: Stage E scorer gap (✖ dead end). The test scorer never scores the partial-delivery stage and cannot read its goodput.
- `meas-defect-entr-bind-gauge`: Entrance bind gauge misreads (✔ fixed). The [ENTR] gauge's backlogged flag turns off whenever the stage empties once in a second, win_backlog_us is never printed and achieved_mbit divides by the whole window, so it cannot show whether the rate limiter binds; the ladder and the tdseat bind fractions were read from it.
- `meas-s51b-rho`: Measurements with droppable data (↷ superseded). A follow-up test at retention settings where some data may be dropped (ρ below 1), which first needs ρ to be adjustable by itself.
- `model-defect-rho-inert`: Visualizer: retention dial has no effect (✔ fixed). Open problem: in the visualizer's give-up rule the retention dial has no effect at the Auto and Realtime settings, because the other limit is always smaller.
- `model-defect-three-knobs-delta-band`: Three-knob Revision 5 slower at low-mid delay price (✔ fixed). Between a delay price of about 0.005 and 0.078 the three-knob design delivers later than a no-queue Realtime sender; no fix found yet that avoids a step or an unexplained constant.
- `model-fix-drain-backlog`: One wait law across the overload edge (↷ superseded). Extend the three-knob wait law so its delay trade also prices a backlog that is draining with spare capacity, as one formula continuous across the overload edge and inert when the lifetime is infinite.
- `model-fix-drain-evidence-lag`: Rate evidence soon after an outage (↷ superseded). After an outage the three-knob model's rate estimate needs ten flow-limited rounds before any wait law may act on the drain, and that delay, not the wait law, is where the remaining drain loss sits; derive how soon a drain's rate can be evidenced and what a false early reading costs.
- `model-fix-seat-rho-branches`: Retire the retention-selected seat branches (✔ done · unrated). Eleven places in the engine pick a different behaviour from the retention dial (the seat split); each must become one formula continuous in the dial, or be retired.
- `model-floor-hold`: How long the floor pass waits (↷ superseded). How long a receiver waits after the sender's skip message before passing the holes below it.
- `model-rho-step-sites`: Make all twelve ρ splits continuous (↷ superseded). Twelve places in the engine behave one way when no data may be dropped (ρ = 1) and another way below it. Each is checked for a reason; each split is replaced by one formula continuous in ρ that keeps today's ρ = 1 behaviour, and the reliable flag is deleted.
- `model-skip-rule-efficiency`: The most efficient give-up rule below ρ = 1 (↷ superseded). Which lost packets a ρ < 1 stream should give up on, when, and on which side. Every give-up should still send one last copy; whether the receiver may stop waiting on its own depends on whether a packet that arrives after its successors counts as delivered; the owner decided it does (2026-11-21).
- `model-tail-and-hold`: Fix the lost tail; re-derive the hold (↷ superseded). The owner rejected two parts of the sender-first plan: a lost packet at the end of a transfer may wait without limit once the receiver's old early skips have used up the allowance, and the receiver waits a fixed-window delay before honouring the sender's skip message. This derivation prices the ways to fix the first before the sender build ships, and re-derives the second without the borrowed 10 s window.
- `model-three-knobs`: Knob design v1: lifetime seconds (↷ superseded). Replace the delivery share as a setting with three numbers the application states: how long data stays worth sending (lifetime, in seconds), how much each millisecond costs, and how long the receiver may hold data behind a gap. The share delivered becomes a reported result, never a promise.
- `model-three-knobs-proof-rest`: Rest of the three-knob proof plan (↷ superseded). The rest of the plan that proves the three-knob design: the two-path stage, the robustness and smoothness checks, and an engine test with a finite lifetime. Green also needs an engine build and a scored real-network test.
- `model-toy-stage2-plan`: Offline simulation stage 2: plan (↷ superseded). Rewrite the plan for the second run of the offline simulation, which compares receiver rules (how long to hold out-of-order packets), fixing the weak spots stage 1 exposed before anything runs.
- `model-user-realtime-lambda`: Owner call: Realtime delivery price (✔ done · n/a). The owner declares Realtime's delivery price from the measured curve of the lambda sweep (delay, delivered share and inner-TCP speed at each value).
- `model-viz-retire-ref-deadline`: Retire the model's 0.4 s readouts (✔ done · unrated). The visualizer model still reads a fixed 0.4 s deadline (REF_DEADLINE_S, the superseded Realtime-call lifetime) for its share-by-deadline and recovery-time readouts; with the lifetime gone it has no provenance, so the readouts go (and the probably dead skip_below_floor / floor_recheck with them, if a probe shows they never fire).
- `model-viz-three-knobs`: Visualizer on the delivery price (✔ done · unrated). Update the interactive simulator to the delivery price lambda: the delay price delta, lambda (how much complete delivery is worth) and the order hold H as dials, with the give-up decision taken by the engine's own code; the retention dial and the lifetime are gone. Step 9 (the page's lambda dial) is left.
- `rate-fix-rho-realtime`: Rules for droppable data made smooth (↷ superseded). Fixing the rules that only act when data may be dropped, so they follow the dials smoothly and read honest delays.
- `rate-hint-shed-hold-half`: Receiver hold from the dial (↷ superseded). The receiver's give-up hold uses a fixed Realtime half of the round trip; take it from the delay dial instead.
- `rate-shed-budget-rho`: Late-data drop budget ignores ρ (✔ fixed). The budget for dropping late data when retention is partial (ρ below 1) is computed from a flawed loss estimate and does not use ρ at all; decide whether that is a defect and derive the budget from ρ.
- `rec-adr84-guard`: Merge guard for the ADR-0084 sender side (↷ superseded). The test the sender-side give-up change must pass before it merges: the usual settings behave exactly as before, and at the low-latency setting each new part is shown to have actually run.
- `rec-defect-deadline-hold-mismatch`: Sender deadline and receiver hold disagree (✔ fixed). On paced runs the sender gives up after 5-7 ms while the receiver holds 60 ms; on overloaded runs the sender gives up after 110-120 ms while the receiver holds at most 60 ms.
- `rec-defect-reorder-span-wedge`: Reorder bound wedges partial delivery (✔ fixed). The receiver's proposed reorder limit stalls a partial-delivery transfer for good after a long outage.
- `rec-defect-tail-sweep-pace`: Lost tail given up slowly (✔ fixed). At a finite delivery price a lost tail is given up one packet per tail sweep (314 of 598 left after 30 s); must be fixed before Realtime gets a finite lambda.
- `rec-evict-blocker-unresolved`: Lost packet neither resent nor dropped (✔ fixed). When late data may be dropped (ρ below 1), a lost packet can be neither re-sent nor dropped, and the transfer then waits for the receiver to skip it; a lost final packet with nothing after it is never resolved.
- `rec-mixed-rho-stall`: Mixed retention settings stall a transfer (✔ fixed). A sender that may drop late data talking to a receiver that never skips a missing packet stalls almost at once (ack 49 of 12 147 in the simulation); matched settings finish.
- `rec-shed-d-defects`: Give-up deadline D defects on main (✔ fixed). Three faults in how the engine sets the age before a lost packet may be given up: on two paths it follows whichever path currently looks lossiest, so it jumps between the fast and slow path; before the first round-trip sample it uses a 50 ms placeholder; and it is only refreshed when new data is sent, so it freezes during the end of a transfer.
- `meas-triangle-proof`: Whole design against 0.2.0 (✔ done · successful). The success test for the two-prices-and-order-dial design: the finished machine against the 0.2.0 machine at every preset, registered before the run.
- `model-lambda-change-c`: Realtime finite lambda (✔ done · very-successful). ADR-0098 change (c): Realtime's finite delivery price at the owner's value, with its protocol version bump and VM proof.

</details>

<details><summary><b>Nov 2026</b>: 99 done, 2 abandoned</summary>

- `perf-s33-timer`: Lag tail timer hand-off (✔ done · unrated)
- `perf-receiver-followups`: Receiver follow-ups (✔ done · successful)
- `store-s34-input`: Store-law input after the anchor fix (✖ dead end). Looked for what should feed the store-size law after the earlier anchor fix; none of the candidate inputs settled it, and the knee sat at 1 024 in both test cases, so the question stayed open.
  - Loop-delay instrument on a run branch (2026-10-26)
- `infra-adr73`: Promote or archive at verdict (✔ done · n/a). The owner ruled that every experiment is either promoted or archived once its result is in, instead of lingering switched off.
- `infra-simplify-review`: Simplification review (✔ done · successful)
- `model-review-37`: Model review (✔ done · successful)
- `place-frozen-echo`: Frozen app-echo srtt price (↷ superseded)
- `place-path-event`: Path event after promotion (✔ done · unrated)
- `place-s38-wire`: Wire-clocked placement base (✔ done · bad). Tried placing traffic by the measured wire delay; it used about 2.5 % more client CPU per gigabyte than the 2.4 % allowed, so it was not shipped.
- `place-s41-iteration`: Wire price, iteration once (✔ done · mixed)
- `store-engine-form`: Oracle store law, closed loop (✔ done · unrated). Tests of how the in-flight data limit could read the real link rate and delay found no reliable source yet, so the work is on hold until better measurements exist.
- `store-s36-dispersion`: Receiver dispersion as link rate (✔ done · unrated)
- `store-s40-p90`: p90 dispersion estimator (✔ done · unrated)
- `store-s42-engine-path`: Engine path for dispersion (✔ done · unrated)
- `store-s43b-retuned`: Oracle store law re-tuned (✔ done · unrated)
- `cc-s48-host-gate`: bbr_rs host gate (✔ done · unrated)
- `meas-guard-41c`: Statistical merge check (✔ done · successful). Built the statistical check that every change must pass before merging, calibrated against identical runs.
- `cc-bbrrs-r1`: Our own BBR against the default (✔ done · bad). Our own fixed BBR controller stopped the default controller's window collapse but cost a little throughput and CPU, so it was not adopted; a later check also found it delayed delivery.
- `cc-user-continue-bbrrs`: Owner call: continue bbr_rs (✔ done · n/a)
- `cc-user-pacing-s3`: Owner call: vendored pacing seam (✔ done · n/a)
- `infra-simplify-batch1`: Simplify batch 1 (✔ done · successful). A first cleanup that removed about 2 700 lines of code; the guard confirmed that behaviour did not change (p = 0.9566).
- `infra-simplify-batch2`: Later simplify batches (✔ done · successful). Later cleanup rounds, merged after the same guard confirmed that behaviour did not change (p = 0.1716).
- `meas-harness-consolidation`: Harness on main, rehearsal mode (✔ done · successful)
- `model-bound-tests`: Bounding tests for divergences (✔ done · unrated)
- `obs-user-otel-answers`: Owner answers on OTel design (✔ done · n/a)
- `perf-bbrrs-ns-cost`: bbr_rs per-packet cost bench (✔ done · unrated)
- `place-wire-price`: Paths priced by measured network delay (✔ done · successful). Fixed a bug where an idle path could stay priced too high and never be used again, by pricing each path on its measured network delay.
- `infra-inventory-merges`: Inventory merges (first batch) (✔ done · unrated). Merged the first batch of finished design documents and small test fixes that were sitting on side branches.
- `meas-guard-clause-dry`: Guard clause dry run (✔ done · successful)
- `meas-guard-v2`: Merge guard v2 accepted (✔ done · n/a)
- `meas-guard-v2-impl`: Guard v2 implementation (✔ done · unrated). Built the new merge check, which drops a misleading delay reading and adds a proper measure of how long data waits before delivery.
- `meas-s51-design`: Off-Bulk benchmark design (✔ done · unrated). Planned the first real-network test of the low-latency and default settings, to check the system behaves smoothly across the latency dial.
- `model-law-ledger`: Audit of every formula (✔ done · unrated). Audited every formula in the system for where it comes from and whether it has been checked in real conditions, and ranked the fixes.
- `rec-s54-session`: Snapshot filter guard, store budget (✔ done · unrated). Real-network session that checks and merges the fix for outdated loss reports, and tests whether a smaller in-flight budget cuts waiting in the send queue.
- `rec-snapver-filter`: Stale gap reports, snapshot filter (✔ done · successful). Ignores repair requests built from an out-of-date view of the receiver, which cut duplicate packets from about 4 000 to about 1 300 per run.
- `rec-snapver-law`: Outdated loss reports ignored, by rule (✔ done · unrated). Turned the fix for outdated loss reports into a permanent rule, written into the paper first, then passed its merge check.
- `rec-wire-clock-derivation`: Recovery-clock derivation (wire clock) (✔ done · unrated). Worked out which delay the retransmit timers need, and found they should keep the round trip the sender already measures, read per path, instead of switching to the network-only delay.
- `store-s54-budget`: Store-budget test design (✔ done · unrated). Designed a test of whether a smaller in-flight budget stops data from piling up in the send queue after the end-of-transfer fix.
- `meas-s58-session`: Dial-pin fix suites, binary identity (✔ done · successful). Checked on Linux that the delay-dial fix passes every engine test, and that model-only changes leave the engine binary byte-identical.
- `model-defect-dead-machine`: Wasm dead second machine (✔ fixed). Fixed: the visualizer's unused second copy of the machine is removed.
- `model-defect-tcut`: T_cut give-up law pinned (✔ fixed). Fixed: the visualizer's give-up rule no longer uses the two-valued cut-off time.
- `model-endspeed`: Phase-6 forms and end-of-run speed (✔ done · successful)
- `model-giveup-law`: Model give-up law (✔ done · successful)
- `model-shared-core-0`: Shared core steps 0.1–0.3 (✔ done · successful)
- `model-user-wasm-calls`: Owner calls on wasm audit (✔ done · n/a). The owner ruled on how to clean up the visualizer's model, including the second, unused copy of the machine.
- `model-viz-fix`: Visualizer fixes (✔ done · successful)
- `model-wasm-audit`: Wasm mode-switch audit (✔ done · successful). Checked the visualizer's model for hidden mode switches before its formulas move into the shared library.
- `rate-pfec-continuous`: Continuous P_fec derivation (✔ done · unrated)
- `store-defect-delta-nan`: Latency-dial setting pinned the store cap (✔ fixed). Fixed a bug where setting the delay dial by number made the in-flight data limit collapse to its minimum.
- `store-s56-sweep`: Store-pool sweep (✔ done · unrated). Measured how throughput and delay change as the in-flight data limit shrinks, on three test links, to find where throughput starts to drop.
- `store-s57a-burst`: Emission-burst test, 400 Mbit path (✔ done · unrated). Testing whether the number of packets the sender releases at once holds extra queue on the fast single-path link.
- `store-s57b-c1d`: 400 Mbit two-path pool sweep (✔ done · unrated). Measured the 400 Mbit two-path link at six store sizes to see whether its throughput depends on standing queue the way the single-path link's does.
- `model-warm-start`: Warm-started tail solve (visualizer) (✔ done · successful)
- `store-law-r67`: Lowest-store floor candidate (✔ done · unrated)
- `store-s60-pre`: Gauge suites and reference binary (✔ done · successful). Prepared the measurement suites and a fixed reference build before the next test session; every suite passed, including the first Linux run of the gauge's tests.
- `store-s60a`: Queue-free floor on small stores (✔ done · mixed). Measured on the test network where the queue-free floor of the in-flight data limit lies on very small stores, and tested the limit's target form against it.
- `store-s60b`: Floor sign test, 400 Mbit path (✔ done · mixed). The second half of the floor measurement: the fast link's sign test and the gauge's own cost, now without the rows that overloaded the link.
- `meas-s51-harness`: Off-Bulk sweep harness and scorer (✔ done · unrated). Built the scripts that run and score the off-Bulk test; they pass their offline tests, and the session's rehearsal is their first live run.
- `rate-evict-registration`: Evicting-seat m̄ registration (✔ done · unrated). Wrote down, before any run, how to measure the repair loop on a link that may drop late data, this time with the sender paced below the link rate so that sending lasts through the measured window.
- `rec-s63-f2-first-contact`: Framing fix on failed rows (✔ done · very-successful). Re-ran the low-latency test runs that had failed at start-up, on the old program and on the fixed one: the old one still failed sometimes, the fixed one never did.
- `store-law-g-rederive`: Re-derive the knee-margin term (✔ done · mixed). Tried to work out what the knee margin scales with; the existing runs could not settle it, which led to the slow-link run without jitter.
- `store-s61a`: Slow-link knee sweep, first try (✔ done · bad). The second-link-shape measurement of the knee margin ran cleanly but could not be scored: the collapse rule flagged every healthy control and the pilot placed the knee arms too high.
- `store-s61a-rerun`: Slow-link knee sweep, re-run (✔ done · mixed). The registered knee test disagreed at the second link shape, but the reading mixes two sample counts, so what the margin scales with is not settled.
- `store-s61b`: 100 Mbit price below the knee (✔ done · successful). Measured how much speed and delay the 100 Mbit test link trades below its knee; it matches the earlier session, so the two combine into one table.
- `store-user-jitter-sweep`: Owner call on the jitter sweep (✔ done · n/a). The owner approved measuring the slow link with its delay jitter switched off, queued behind the framing fix check.
- `store-user-u1u3`: Owner calls on who sets latency (✔ done · n/a). The owner decided that the in-flight limit, not the congestion controller, is in charge of delay, that the latency dial scales a measured margin, and that a small bulk-speed cost is worth about ten times less delay.
- `meas-blocke-steady-rule`: Steady-window check passed untested windows (✔ fixed). The evicting-seat test only scores windows where the pacing value stayed put. The check passed any window holding a single sample, about half of them, so it saw no change where there was one. It now compares each window with the samples on both sides.
- `meas-harness-reuse`: Cheaper sessions by reuse (✔ done · successful). VM sessions now reuse test runs and builds already done on the same source, and host builds use a compiler cache, so a session spends its time on the measurement.
- `meas-user-test-cost`: Owner call on test cost (✔ done · n/a). The owner approved a compiler cache for host builds as a trial; a reduced regression test was not taken.
- `rate-evict-epre`: Evicting-seat test suites and binary (✔ done · unrated). Running the engine's full test suites on the fixed test tree and recording the exact program build that every later step of the evicting-seat test must use.
- `rec-defect-realtime-framing`: Realtime receiver misread packets (fixed) (✔ fixed). Fixed: on the low-latency setting, losing one start-up message made the receiver misread all data for the whole connection, while every counter looked fine.
- `rec-f2-merge-guard`: Framing fix regression test (✔ done · very-successful). The full regression test for the framing fix: the fast and slow links behave as before, the low-latency setting no longer dies at start-up, and the fix is now on main.
- `rec-realtime-delay-recheck`: Realtime delay re-check (✔ done · unrated). A registered repeat of the guard's low-latency runs, 24 pairs of the old and fixed programs, to see whether the framing fix really adds delivery delay. It did not show up; a cost up to about a quarter is not ruled out.
- `rec-s64-delay-lean`: Realtime delay lean, post-hoc read (✔ done · unrated). Checking the existing data on why the low-latency delay numbers leaned slightly worse after the framing fix; the analysis is written and waits for review.
- `rec-user-framing-fix`: Owner calls on the framing fix (✔ done · n/a). The owner chose one packet framing for every setting, closing the connection on any undecodable packet, and merging the fix after its regression test.
- `store-count-rule`: Fixed delay-sample count: none stable (✔ done · unrated). Checked on the existing runs whether a fixed number of delay samples gives a stable floor: none does, and the in-flight limit's start-up estimate of one of its terms turned out to be faulty.
- `store-s62-j0`: Slow link measured without jitter (✔ done · mixed). Measured the slow link with its delay jitter switched off: the delay floor still depended on how many samples were counted, so the point where throughput tops out (the knee) could not be read.
- `infra-derivation-merges`: Derivation and harness branches to main (✔ done · unrated). Merging to main the finished design documents and test scripts that sessions were registered from but that still sit on side branches.
- `meas-s51-session`: First measurements away from bulk setting (✔ done · successful). First real-network measurement of the system away from the bulk setting, checking that behaviour changes smoothly as the latency dial moves.
- `rate-c8-frontier-recopy`: c8 repair budget re-copies (✔ done · successful). Most repair slots re-send old data instead of sending a coded repair symbol (about two thirds on one path, nearly all on two); find out why and whether it is a defect.
- `rate-evict-session`: Repair test with droppable late data (✔ done · unrated). Measuring the repair loop on a low-latency path that may drop late data, with the sender paced below the link rate: a rehearsal, then the measured runs, to feed the reference test of repair success.
- `rate-spare-cwnd`: Is spare's cwnd enforced? (✔ done · unrated). Checked whether the congestion window that the repair cap reads is enforced on the path that may drop late data: it is not, by reading the code and on both measured overload runs.
- `infra-tech-tree-skill`: Roadmap tool packaged for reuse (✔ done · successful). Packaging this roadmap tool so other projects can use it, offered as a proposal to the shared skills repository.
- `infra-test-mutation`: Mutation testing of the laws (✔ done · successful). Weekly mutation runs on the maths crates on CI, to find laws no test pins.
- `infra-test-pinned-law-check`: Pinned-law check from logs (✔ done · successful). A test over the committed logs that fails when a law reads pinned or never runs at a seat and the ledger has no verdict for it.
- `infra-test-recovery-counters`: Recovery bookkeeping counters (✔ done · successful). Counters that prove every sent packet ends acked, dropped or still owed, and flag sweeps that do nothing.
- `infra-test-recovery-model`: Exhaustive check of resend logic (✔ done · successful). A small model of the resend and drop logic, checked over every loss pattern at tiny sizes, so stuck states show up without a run.
- `infra-test-seat-coverage`: Coverage per seat (✔ done · unrated). Line coverage per hint and per seat on CI, mapped to ledger rows, so code no test runs shows up.
- `infra-test-sim-spike`: Deterministic simulation spike (✔ done · successful). Try running both ends in one process on a virtual clock and check that two runs with the same seed match exactly.
- `infra-roadmap-on-skill`: Roadmap moved onto the tech-tree skill (✔ done · unrated). The roadmap pages, checker and history scan now run on the shared tech-tree skill, with all 412 nodes kept and the old scripts reduced to thin wrappers.
- `infra-scrub-vm-user`: VM login name removed from the repository (✔ done · unrated). The test machine's login name was replaced in 164 tracked files (logs now say VMUSER, scripts use the home directory), and CI now fails if it reappears; history was not rewritten, by owner decision.
- `model-adr84-amend2`: Owner call: last copy, ack pairs (✔ done · n/a). The owner accepted two changes to the verdict rule: every give-up sends one last copy of the packet with the floor (a give-up forced by eviction has no copy and sends the floor alone), and the sender pairs the receiver's frontier and loss count from the ack that reached furthest, because acks arrive reordered on two paths.
- `model-adr84-sender-first`: Owner call: sender side first (✔ done · n/a). The owner chose to build the sender half of the lost-packet fix right after VM batch 1, and the receiver half once, together with the out-of-order release rule, after the disorder price is measured. Until then a Realtime receiver keeps its old local give-up, so its 1 % promise is still not kept.
- `model-toy-stage1`: Toy stage 1: sender give-up rules (✔ done · dead-end). A small offline simulation tested two extra sender rules for giving up on lost packets. Giving up on a whole run of missing packets at once saved budget in outages but never cut delay; a time-based give-up deadline cut one worst case but doubled repair traffic and made bursty loss worse. Both are dropped, so the accepted rule stays.
- `model-defect-store-law-constant`: Store law sits at its clamp (✔ fixed). The store law's cap is pinned at its resource bound most of the time, because its inputs over-read 7 to 15 times, so its delay-price term has no effect.
- `infra-tunnel-inorder-guard`: Tunnel must deliver in order (✔ fixed). The tunnel used to apply four perf-only settings from a config file without saying so; it now refuses them with a clear message. Guard 1 of VM batch 1 passed and it is merged to main.
- `meas-s51-c8-gauges`: Per-path readouts for two-path runs (✔ done · successful). Diagnostic gauges for the hardest test cell now print on main; VM batch 1 found no cost to speed or CPU from them.
- `meas-vm-batch-1`: VM batch 1: S06 merge guard (✔ done · successful). The four-session VM batch ran to the end after four stopped launches; both guards passed and both merged to main, with the c8 below-floor hold diagnosed as a placement defect main already has.
- `rate-s06-plost-derivation`: Repair slots send only coded repair (✔ done · successful). S06 removed the copy path for repair, so repair goes as coded slots: on the hardest cell in-order delay fell from 5.7 s to 1.3 s and speed rose 6.6 %, at 16 to 21 % more sender CPU. It is merged to main.
- `cc-vm-68u-app-limited`: Check of the idle-sender BBR fix (✔ done · unrated). A real-network session that checks the fix that keeps our BBR controller from shrinking its link estimate when the sender idles; off Bulk. It held the estimate; done.
- `perf-vm-68v-gate-cpu`: Gate CPU and timer counter session (✔ done · unrated). A real-network session that measured the CPU the hand-off gate costs after trimming its per-send reads, and counted how often its owner timer wakes for nothing. The trim saved no measurable CPU; about a third of timer wakes are empty, but fixing them would recover far less than the gate costs, so that fix is not built.

</details>

<details><summary><b>Oct 2026</b>: 20 done, 12 abandoned</summary>

- `cod-block-pipeline`: First design: fixed FEC blocks (↷ superseded). The original design sent data in fixed blocks protected by forward error correction (FEC: extra coded packets from which the receiver rebuilds lost ones); it was replaced by one sliding window for every kind of traffic.
  - Block sizing, handshake and graceful shutdown (2026-03-12)
  - Block interleaving for burst loss resilience (2026-03-13)
  - Block-mode in-order delivery and interleave depth 1 (2026-07-04)
- `cod-one-pipeline`: One sliding window for all traffic (✔ done · successful). Deleted the old block path so that every kind of traffic now goes through the same window, which was at least as fast everywhere.
  - ADR-0069: block mode deprecated, default kept pinned (2026-08-10)
  - Window pipeline only, block pipeline deleted (2026-10-04)
- `rate-est-cadence`: Loss estimator updates in batches (✔ done · very-successful). Made the loss estimator update in batches instead of on every packet, which raised two-path throughput by about 40 percent and cut sender CPU.
  - Sender CPU profile with call graphs (2026-10-02)
  - AVX and SIMD for the sender judged not worth it (2026-10-02)
  - Batched estimator updates on by default (2026-10-04)
- `meas-v4-verification`: Verification of the new main (✔ done · successful). Verified the new main build against the old one on six cells; it was better at all six in one check, better at two cells in another, and a flip was recommended on sender CPU.
  - V4 verification of the new main (2026-10-04)
- `perf-emit-batch-law0`: Packets sent in small bursts (✔ done · very-successful). Sent packets in small bursts instead of one at a time, which raised throughput by about 40 percent on the fast two-path test and cut CPU everywhere.
  - Batched emission scope battery before the buffer fix (2026-10-05)
  - Batched emission re-run after the buffer fix (2026-10-05)
  - Batched emission on by default (2026-10-05)
- `perf-quic-feeder`: Per-path datagram feeder (↷ superseded). A per-path packet feeder queue raised one test from 292.4 to 491.4 Mbit/s, but neither test battery recommended switching it on, so it was never merged and the threading redesign replaced it.
  - QUIC feeder queue per path (2026-10-05)
- `perf-rcvbuf`: Receive-buffer fix F-A (✔ done · successful). Fixed the receive buffer size on every endpoint socket; on the fast single path it now holds in all 16 rows with goodput up about 1.7 percent, so the problem is fixed.
  - Receive-buffer fix on every endpoint socket (2026-10-05)
- `perf-threading-p0`: Named runtime and thread budget (✔ done · successful). Added named runtime threads and per-thread usage readouts, then used them to refute a suspected receiver bottleneck, since the receiver task was only 79 percent busy and no thread was saturated.
  - Threading P0 per-thread instruments (2026-10-05)
- `perf-threading-p1`: Threading lock and wake fixes (✔ done · successful). Fixed lock and wake-up problems in the threading code; the result was the same everywhere, with no test cell worse and every check holding, so it counts as delivered.
- `perf-d9-attribution`: Attribution of one sender change (✔ done · successful). Tested one sender change alone to see what it caused; removing it made the fast single path worse, with goodput down 11.4 percent, and it was better nowhere, so the change stays.
  - Perf generator attribution (D9) (2026-10-06)
- `perf-io-owner`: One I/O task per path (✔ done · very-successful). Gave each network path its own input and output task, which raised single-path throughput by about half.
  - Per-path I/O owner for quinn (2026-10-06)
- `perf-q3-investigation`: Lock-free send investigation (✖ dead end). Looked into a lock-free send path and decided against building it, because neither of the pre-registered conditions for a critical-path problem held; lock waiting was only 0.16 to 0.19 of elapsed time.
  - Quinn lock wait and the c1d receiver ceiling (2026-10-06)
- `perf-sched-split`: Scheduler split by direction (✔ done · successful). Split the scheduler by direction; the change passed at every test cell with nothing worse, the feed unmoved and no run failing to finish, so it is delivered.
  - Scheduler split by direction (2026-10-06)
- `perf-threading-p2a`: All control logic on one task (✖ dead end). Tried moving all control logic onto one task; the sender then spun far more often and lost a third of its speed, so it was deleted.
  - Single scheduler-owning task (P2a) (2026-10-05)
- `perf-c8-lag`: Two-path client lag spread (✔ done · unrated). A diagnosis of why the two-path client lags found that long task polls cover about a third of late ticks and placement is not the cause, leaving the question unsettled with nothing to ship.
  - Two-path client lag spread diagnosis (2026-10-26)
- `perf-receiver-r1`: Receiver per-datagram cost, first try (↷ superseded). A first rewrite of the receiver's per-packet work collapsed fast single-path speed by 69.6 percent and was refuted, with nothing shipped; the cause was later traced and fixed in the second attempt.
  - Receiver per-datagram rewrite (R1) (2026-10-26)
- `perf-receiver-r2`: Receiver cost with floor fix (✔ done · successful). The second receiver rewrite, with the latency-floor fix, passed every test cell and shipped; fast single-path speed held at 717 Mbit/s, level with before, and two paths improved by 7.3 percent.
  - Receiver rewrite with latency floor fix (R2) (2026-10-26)
- `perf-s20-r1-collapse`: First receiver rewrite collapse diagnosis (✔ done · successful). Diagnosed why the first receiver rewrite collapsed on the fast single path; the cause is its pending latency store, and swapping that one file proved it both ways, with the fix in the next version.
  - R1 c1s collapse diagnosis (section 20) (2026-10-26)
- `store-adr72-one-law`: One in-flight limit, any path count (✔ done · successful). Made one in-flight data limit rule apply to any number of paths, removing a special case for single-path links.
- `store-input-search`: Single-path anchor over-read (✔ done · unrated). Searched for why the single-path limit input over-reads; the mechanism was confirmed and the send-interval anchor reads too low, and the headroom was missing, but no input change was built.
  - Store-cap input diagnosis (section 23) (2026-10-26)
- `store-plain-rs`: Plain-mode send-interval sampler (✖ dead end). Tried a plain sampler of send intervals as a clock input; a diagnostic run collapsed the law to its floor on two test links, so it was dropped and its code removed in the cleanup.
- `store-s18-one-law`: One store law, first session (✔ done · superseded). Tried a single in-flight limit law in its first session; it was refuted because the controls moved, blamed on a design weakness in the control, so nothing shipped and it was superseded by a later re-read.
- `store-s24-inputs`: Loop time and quinn rate (✖ dead end). Tested loop time and the quinn rate as inputs to the limit law across 46 rows; none passed, since one inflates, the other over-reads about 7.6 times on one link, and its ask misses the knee.
- `perf-incremental-sack`: Incremental SACK marking (✔ done · very-successful). Marking acknowledged packets incrementally instead of all at once passed every test cell, cut the cost by about 30 percent, and shipped.
  - Incremental SACK marking (2026-10-27)
- `perf-s26-long-polls`: Lag tail and long polls (✔ done · successful). Traced the client lag tail to long polls, partly from the operating system and mostly from the runtime, finding that 81 percent of long-poll time was draining acknowledgements, which led to a bounded fix.
- `perf-threading-r3`: Receiver re-profile for threading (↷ superseded). Tried to re-profile the receiver for a threading redesign; the key reading failed to come back in three attempts, the operator allowed no fourth, and no design was selected, so it was superseded.
  - Receiver re-profile for threading (R3) (2026-10-26)
- `store-power-law`: Self-tuning in-flight limit (✖ dead end). Tried a self-tuning in-flight limit that hunts for the best throughput-to-delay balance; its measurements were too noisy to work.
  - Power-seeking store law and spread premises (2026-10-27)
- `store-s27-premises`: Spread law premises (✖ dead end). Tested the premises of a spread-based limit law; they failed because our BBR controller reads the delivered rate rather than the link, and the spread grows with the limit, so the law was dropped.
- `cod-debug-stall`: Decoder re-delivery stall fix (✔ done · successful). Fixed a decoder stall in the debug test suite where redelivery hung for 300 seconds; after the fix, none of 40 repeated runs stalled and none hit a floor panic.
  - Decoder re-delivery stall in debug suite (2026-10-28)
- `store-dw-window`: Noise-sized window (✖ dead end). Tried sizing the limit's noise window from the measured noise; the noise is correlated, so a decision would take at least six seconds against a four to five second transfer, and the idea was dropped.
  - Delay-closed store law D with a noise-sized window (2026-10-28)
- `store-probe-gain`: Probe-gain store law (✖ dead end). Worked out a probe-gain version of the limit law on paper; it reduces to a constant delay ratio that misses the knee on at least three of four cells, so it was closed by derivation and never built.
- `perf-decoder-prune`: Receiver clears decoder work more often (✔ done · very-successful). Made the receiver clean up finished decoding work more often, which raised fast two-path throughput by about a fifth.

</details>

<details><summary><b>Sep 2026</b>: 17 done, 4 abandoned</summary>

- `meas-attribution-audit`: What actually fills each gap (✔ done · unrated). An audit of what actually fills each gap left by a missing packet showed that a headline counter averaged two different cases: on one path under 1 % of gaps fill by themselves, on two paths over 92 % do.
- `rec-seqclass-law`: Sequential-classification repair law (§16.80) (✔ done · unrated). The repair decision was written as one sequential test whose corner is a theorem with a bounded value; its two levers were specified as predictions and never built.
  - Three plans for false repairs and the formula that came out (2026-09-06)
- `meas-5h-cap`: Owner rule: 5 h measurement cap (✔ done · n/a). The owner ruled that every measurement run be capped at five hours, so several batteries were truncated to fewer repetitions or a single seed to fit.
- `meas-crown-spot-v8`: Crown no-regression spot (wire v8) (✔ done · unrated). A pre-registered check confirmed that the newly merged repair changes left the best historic single-path results unchanged.
  - Crown spot: invariant repairs inert at the presets (2026-09-08)
- `rate-dials-made-real`: Latency dial becomes a formula (✔ done · successful). The engine's latency dial became a formula instead of a three-way switch on the preset, and the repair rate a blend of two always-computed terms; the three presets behave as before, and every setting between them is now defined.
  - Where bulk and auto sit for r above zero (2026-09-08)
- `rate-r-battery`: Sending repair ahead of losses (✖ dead end). Tested sending extra repair data ahead of losses; in one small run it made the lossy single-path transfer slower, so the system keeps repairing on demand.
  - r greater than zero battery: pre-registration, harness, calibration and launch (2026-09-08)
  - S4 first field point (single-path crown cells) (2026-09-08)
  - r-battery report: W7 void propagation (2026-09-30)
- `rec-receiver-law`: Receiver request law (✖ dead end). Tested a rule for when the receiver should request repairs; it was refuted on every variant at both two-path test setups and was limited by a knee in the store law, so it was dropped.
  - Receiver-seat repair decision (paper 16.83) (2026-09-08)
  - Receiver request-law arms and their battery (2026-09-08)
- `meas-wire-v8`: Wire v8 instruments and owed findings (✔ done · successful). Shipped a new wire version with extra readouts for latency, timing, lateness and ranking plus a pinned cost table, and closed the stage that needed them, leaving two findings tracked separately.
- `place-hol`: Placement frontier term (✖ dead end). A placement term for the sending frontier changed nothing on delivered latency and cost speed under the merge check, since placement-caused waiting is only about 6 percent of latency; it was dropped and archived.
- `place-stage2-battery`: Placement battery (✔ done · successful). A placement test battery found cross-path waiting is only about 6 percent of delivered latency, mostly queueing, and the new placement options changed nothing on latency while costing speed under the merge check.
  - Placement battery: four default-absent placement arms (2026-09-08)
- `place-t-derived`: Derived placement temperature (✖ dead end). A placement temperature derived from first principles was not wrong but did nothing useful and was costly to compute, cutting speed to 0.78 to 0.85 times on one path; the code was archived and the formula kept.
- `cod-s4-block-retest`: Block default re-test (✔ done · unrated). Re-tested whether the old block coding should remain the default; block was better at five test links and repairs were inert on the crown spot check, so it stayed the default and nothing flipped.
  - Block re-test arm switch in the benchmark script (2026-09-27)
- `infra-cleanup-0927`: Whole-project cleanup pass (✔ done · successful). A whole-project cleanup: refuted options and dead code removed, large files split, the paper cut from about 22,600 to 3,000 lines, and the running ledger replaced by a status document.
  - Cleanup: DESIGN, README, status and discipline docs, CLAUDE.md (2026-09-27)
  - Cleanup: re-point comments and research docs to the renumbered paper (2026-09-27)
- `meas-formula-first`: Formula-first review (✔ done · successful). After a limit rule turned out to be wrong in shape despite passing every test, every rule must now be written as a formula and derived before it is coded.
  - Law-shape prevention kit: shape tests, bind-fraction readout, four-path bench (2026-08-12)
- `model-paper-rewrite`: Concise rewrite of the model paper (✔ done · unrated). The paper was rewritten from about 22,600 lines of dated narrative to about 3,000 lines that state each law once; the earlier text stays in git.
- `obs-readout-macro`: Readouts as one write (✔ done · unrated). Fixed the readouts so that each one is written in a single piece, which stops logging output from getting glued onto readout lines.
- `cod-s5-stage3-baseline`: Stage-3 baseline: block versus window (✔ done · unrated). A pre-registered noise floor and block-versus-window comparison found the window pipeline not worse, which licensed deleting the block pipeline.
- `infra-fix-program`: Defect fix program (✔ done · successful). A two-day program fixed self-caused defects, including a clean single path that could not finish a transfer, truncated loss reports and wrong loss-estimator feeds; two findings were recorded but not fixed.
  - Loss-estimator feed: receiver incoming loss and its laws (2026-09-30)
  - Chi feed remaining-drain count (reachability flake) (2026-09-30)
- `meas-gso-truth`: Per-datagram loss truth (GSO) (✔ fixed). Found that the network emulator undercounted lost packets several times over, and changed the harness to count every packet.
- `rec-wire-v9`: Wire v9 per-path sequence (✔ done · successful). Gave each path its own sequence numbering in a new wire version, fixing a bug where packet zero was delivered but never cleaned up.
- `store-cap-unification`: Store-cap unification over live paths (✔ done · mixed). Using one in-flight allowance rule across all live paths.
  - Store-cap triplication: unify the honest cap law (2026-08-09)

</details>

<details><summary><b>Aug 2026</b>: 44 done, 20 abandoned</summary>

- `cod-wire-compact`: Compact v5 DATA framing (✔ done · very-successful). Switched to a compact framing for data packets, which earned its preset bar on both test seeds with gains of 2.6 and 3.6 Mbit/s, and made it the default.
- `meas-adversarial-b1`: Adversarial policer map (✔ done · unrated). Mapped how the transport breaks against a hostile rate limiter and shallow buffers; the map inverts the earlier shallow-buffer story and shows the limiter sits outside what the congestion controller can affect.
- `model-user-no-mode-switch`: Owner rule: no mode switches (✔ done · n/a). The owner ruled out hard cutoffs and any switch between codes or pipeline modes in mid-stream: behaviour has to change smoothly out of one set of formulas. This became the standing no-mode-switch rule.
  - Owner rule: no hard cutoffs (2026-07-02)
  - Owner rule: no mid-stream protocol switch (2026-07-06)
- `place-slack`: Place-slack (✖ dead end). Letting slower paths take extra slack in packet placement was refuted: on two unequal paths speed fell as the slow path's share grew, and on two equal paths it reached only 0.86 to 0.90 of the sum.
- `store-sender-decoupling`: Window decoupling (✖ dead end). Decoupling the sender window cut queue delay from 108 to 27 ms but did not raise throughput, because re-sends stay tied to the send clock, so it was dropped while compact framing shipped.
  - winmtu battery: diagnosis instruments, scope fix and crown-gate arms (2026-08-06)
- `cc-bbrrs-v1`: bbr_rs first version (✔ done · unrated). Built the first version of our own BBR controller and tested it at 21 to 22 Mbit; it failed its target twice, nothing was switched on and the default stayed unchanged.
- `cod-mettle`: METTLE swappable FEC backend (✖ dead end). An experimental lighter error-correcting code that needed more spare data than the standard one, so it was dropped.
  - Projected real-world scenarios in benchmark results (2026-03-13)
  - METTLE swappable FEC backend and its edge-probability fix (2026-03-13)
- `perf-recv-msg-wall`: Receiver per-message wall battery (✔ done · mixed). Measured the receiver's per-message speed limit; one test link gained about 62 percent and throughput roughly doubled, but the interaction with the anchor on the unequal-path link did not flip, so results were mixed.
  - Engine-receiver saturation probe (2026-07-19)
- `store-pool-anchor-flip`: Composed store flip (✔ done · bad). The combined default switch for the pooled in-flight limit was flipped on, then reverted when its preset check on two equal paths failed at 0.959 to 0.968; the pooled anchor was the binding cap.
- `store-pool-deliv`: Delivery-clocked pool anchors (✖ dead end). Basing pooled in-flight limits on delivery timing worked as designed but moved the two-equal-paths result the wrong way, to 0.931 to 0.958 of the sum, so it was refuted.
  - Ship The Wins 1b: delivery-clocked pool anchor (2026-08-07)
- `cod-backend-switch`: Mid-stream FEC backend switching (✖ dead end). Switching the error-correcting code in the middle of a transfer, which strands the data already in flight.
  - Runtime FEC backend switching on loss (2026-03-16)
- `meas-adr52-discipline`: Measurement discipline (✔ done · successful). Wrote down the measurement rules every real-network result must follow, such as fixing predictions before a run.
  - Discipline checklist: CRLF sync item (2026-07-19)
  - Discipline item 12: VM lock covers all VM activity (2026-08-06)
  - Measurement discipline item 13: lock holder's own polling is co-tenancy (2026-08-07)
  - Measurement runs moved to in-memory storage (2026-10-26)
- `perf-ack-merge`: One control datagram per message (✔ done · very-successful). Sending one control datagram per message became the default after a full test: single-path throughput rose about 13 % and receiver CPU per bit fell about 9 %.
  - ack-merge: density premise refuted; first battery no flip (2026-08-07)
  - ack-merge flip: default ON after full battery (2026-08-08)
- `rec-patience-derived`: Unlock The Default 2: patience (✖ dead end). Tried replacing the hand-set patience constant with a derived one; the old value never lost in 177,543 comparisons and matched the shipped one across 192 cells, so the idea was closed as a structural limit.
  - Unlock The Default 2: derived stall and patience constants (2026-08-07)
- `rec-recovery-bench`: Recovery-plane component bench (✔ done · unrated). A deterministic bench drives the recovery logic on its own, after its formulas were moved into pure functions; it showed recovery patience is set by the clock input, not by the constants being tuned.
- `meas-gate-audit`: Gate-forwarding audit (✔ done · unrated). An audit of which engine gates reached the test binary only by accident found twelve missing from the harness list, but no recorded result was voided; the list became one shared source.
- `obs-gates-echo`: Gate-setting liveness echo (✔ done · unrated). Fixed a readout so the delay setting the controller actually uses now shows up in the engine's printed settings, making it possible to confirm the setting took effect.
- `infra-net-seams`: Net seams and dead-code refactor (✔ done · successful). Cleaned up the networking code by splitting handlers into functions and deleting dead code, including a scheduler snapshot removed unmeasured because the problem it claimed to fix could not occur.
  - Net seams 3/3: control-message handler split (2026-08-08)
  - Dead-code batch 1: delete unused accessors and BackendSelector (2026-08-08)
  - Shared-worktree collision: net-seams-3 work-in-progress rescued (2026-08-09)
  - Net seams 2: send macro and resolve-once policy become functions (2026-08-09)
- `store-coverage-term`: Coverage: the fourth store term (✖ dead end). Tested whether coverage could serve as a fourth term in the in-flight limit formula; the verdict was that it cannot be derived, so the term was refuted and not added.
- `store-latency-lever`: Three-term cap as latency control (✔ done · mixed). Measured a way to trade delay for throughput; it works as predicted but was not worth turning on by default.
- `store-three-term`: Three-term outstanding law (✖ dead end). Candidate formulas for the in-flight allowance that were tested and did not earn a place.
  - Three-Term Law loopback: the gate routes in the composed arm (2026-08-10)
- `meas-ack-cadence`: Ack-cadence over-read checks (✔ done · unrated). Two checks on acknowledgement timing found that the rate over-read comes from the estimator's floor clocking, not from acknowledgements bunching on the wire.
- `meas-anchor-era-suspect`: Anchor-era suspect ruled out (✔ done · dead-end). A suspect from the pipeline review, that the rate-anchor change caused the regression, was checked and ruled out: the anchor cancels out of the saturation ratio.
- `meas-sf-accounting`: SF accounting axis (✔ done · mixed). Re-ran the store-and-forward accounting measurement; the pattern at one test cell reproduced but the level at another did not, so the verdict was not reproduced and the fallback plan took over.
- `store-honest-cap-family`: Honest floor-clock cap (✖ dead end). A store limit sized from more honest clock readings; it was never adopted, and the law family it fed was archived.
- `store-honest-inputs`: Honest inputs and O(1) anchor (✔ done · successful). Fixed a slow rate measurement so it stops holding up the sender; now on by default.
- `meas-coupling-model`: Coupling model (frontier span) (✔ done · dead-end). Tested a model of how the frontier span couples to behaviour; the span is real but the earlier in-flight fix already neutralizes it, and the refutation is plain arithmetic, so it was not validated.
- `meas-pipeline-verification`: Pipeline verification matrix (✔ done · unrated). Walked through the whole encoder-to-decoder pipeline stage by stage, scoring 24 stages, ranking the suspects and recommending the single next check to run.
- `rec-clock-candidates`: Derived recovery sweep (✖ dead end). A derived formula for the recovery timer was argued correctly but did nothing where it should act and cut speed by 23 to 28 percent when armed, so it was removed and the question parked.
- `store-deadwall-modehunt`: Deadwall and mode-hunt batteries (✔ done · unrated). Ran two batteries hunting for a dead-wall stall and hidden operating modes; both hit their own stop rules, the stall belongs to the cap-unification work and vanishes at eight times the transfer size.
- `store-queue-fix-premise`: Queue fix premise refuted (✔ done · dead-end). A proposed queue fix assumed the store cap limits queueing on two-path links; measurement refuted that twice, because the wire itself queues more.
- `store-sf-latency-feedback`: SF latency feedback (✔ done · dead-end). Tested whether delay feedback explains a collapse; it does not, the cause is idle time at the end.
  - Sf latency feedback: closed-loop Reno source and its pre-registration (2026-08-12)
- `store-composed-cap`: Composed cap (✖ dead end). A combined in-flight limit formula had the right shape but the wrong size, losing where it applied, with a 2.4 times headline; it was removed, though its per-path sending-window brake survives under another name.
  - Composed cap law: formula stated in the paper before the code (2026-08-12)
  - Composed cap gate and dead-wall onset instrument (ADR-0070 steps 2-3) (2026-08-12)
- `place-quad-lockin`: Four-path lock-in defect retracted (✔ fixed). A suspected placement lock-in on four-path links turned out to be the bench's own gauge guards; placement was fine, and the cold-start gate stays off for the unmeasured late-join case.
  - Placement cold-start defect does not exist (retracted) (2026-08-18)
- `store-cap-law-cluster`: Cap-law cluster: formulas first (✔ done · unrated). Wrote the in-flight limit formulas into the paper before any code and settled the open items; two issues were fixed, one idea was refuted with a record, and the wire questions were listed rather than run.
  - Boot cap derived as 128 and found to dissolve into the floor (2026-08-18)
  - Cap-law cluster: derived store floor and formula agreement tests (2026-08-18)
- `store-slack-clock`: Slack-bench: queue-free slack clock (✖ dead end). Tested a queue-free slack clock for the in-flight limit; by its own arithmetic it removes only 1.7 percent of a 90 percent overshoot on unequal paths, so it was refuted and never shipped.
  - Slack bench: recovery-model driver moved to shared test module (2026-08-09)
- `meas-c9-battery`: Four-path validation battery (✔ done · unrated). Ran a four-path validation battery with all 24 runs completing and none aborting, and found a third specification failure, since the span field it was scored on never existed.
  - c9 quad-cell pre-registration: contract skeleton and corrected rebase (2026-08-19)
- `meas-cpuprof`: cpuprof: the sender's CPU ceiling (✔ done · unrated). Profiled the sender's CPU limit and found it spread thinly across many places, not one hot spot, so the planned second phase of profiling was not run.
  - Measurement truth item 2: instrument pair for the sender CPU ceiling (2026-08-19)
- `meas-defect-shared-seed`: Shared loss seed across legs (✔ fixed). Both paths of the test harness drew packet loss from the same random seed, so their losses were perfectly correlated for a whole era of runs; each path now has its own seed.
- `meas-eppen-c8`: Eppen's condition on unequal paths (✔ done · unrated). Checked a known inventory-style condition on unequal paths; the ordering it predicts holds partly, its named reference was refuted, and the test harness had been fixing the loss correlation by construction.
  - Eppen at c8: ordering confirmed, partially; loss correlation partly an output (2026-08-19)
  - Eppen condition at the c8 cell (2026-08-19)
- `meas-gap-phases`: Gap battery phases 1 and 2 (✔ done · unrated). Ran two phases of a gap battery; the first showed the drift is real but the measured ratio survived it, and the second found no interaction worth naming.
  - Era ledger P1 reading bounded; gap phase 1 scored ledgers committed (2026-08-19)
- `meas-goal-0819`: Era battery: cumulative shipped effect (✔ done · unrated). Measured the combined effect of everything shipped so far by running two program versions against a pre-registered plan, and closed the first item of the era ledger with the scored result.
  - Measurement truth item 3: driver for the missing fast-path half (2026-08-19)
- `meas-latency-truth`: Latency Truth battery (✔ done · unrated). Re-checked the delivered-latency numbers and withdrew the earlier reading from the era battery; the win it seemed to contradict also did not survive re-measurement.
  - Latency probe fixed: one probe per leg, loss-accounted, gated (2026-08-19)
- `meas-sigma-c8`: Measured σ on unequal paths (✔ done · unrated). Measured the delay spread on two unequal paths; the check failed by a factor of 75, and the previously assumed delta value of 0.4838 was retired.
- `meas-span-run`: Span run: span instrument, anchors (✔ done · unrated). Ran the span instrument for the first time; the instrument itself works, but the anchor values it was meant to check did not hold, so span-based forms were left unadopted.
  - Span run: anchor falsifier fired, span forms left unadopted (2026-08-19)
- `model-tier0-corrections`: Tier-0 paper claim corrections (✔ done · successful). Three paper claims that were stronger than their sources were weakened, as dated corrections at every place they appeared.
- `model-tier1-rescores`: Tier-1 literature re-scores (✔ done · unrated). Two readings suggested by the literature were re-scored on existing data: the CoDel-derived setpoint was supported but reached in no arm, and an explanation for the loss estimator's error failed on the code.
- `rate-sender-truth-loss`: Sender-truth loss estimator (✖ dead end). A loss estimate based on what the sender knows moved the loss figure about 20 times in the wrong direction, even on a single path, so it was refuted and left off.
  - Per-path loss estimate stated as a formula, then fixed (paper 16.58) (2026-08-18)
- `rec-cantelli-clock`: Cantelli quantile recovery clock (✖ dead end). Derived a recovery timer from a statistical tail bound; it would need about 316 standard deviations and 100,000 samples, so the idea was refuted on paper before any test was run.
- `rec-rack-clocks`: RACK-shaped recovery clocks (✖ dead end). Tried recovery timers shaped like the standard RACK method; they exceeded RACK's own spurious-resend budget on every test link and its ceiling never bound in 108,847 checks, so they were dropped.
- `store-delta-cap`: In-flight limit: derived factor replaces doubling (✔ done · very-successful). Replaced a hand-picked doubling factor in the in-flight data limit with one derived from the latency dial, cutting queueing delay at equal throughput.
  - Derived setpoint laws and the delta cap (2026-08-19)
- `store-sum-cap`: Ladder battery: ×N deletion (✔ done · successful). Removing a multiplier from the in-flight allowance that grew with path count without reason.
  - Ladder battery contract: pre-registered before any VM contact (2026-08-18)
  - Ladder item 1: x-N deletion of the store cap, late brake extracted (2026-08-18)
  - FULL-arm expressibility check before the ladder pre-registration (2026-08-18)
  - Ladder item 5: srtt RFC assert and two zero-assertion CI tests (2026-08-18)
  - Composition ladder on the store cap (2026-08-19)
- `store-xn-pool`: Path-scaled pool ×N (↷ superseded). Scaling the in-flight data allowance with the number of paths, later replaced by a simpler rule.
- `meas-defect-31mbit`: 31 Mbit/s cap: generation coding on (✔ fixed). Two measurement passes capped at about 31 Mbit/s on every cell because a missing setting left generation coding on; they measured a different machine and were set aside.
  - 31 Mbit/s throughput anomaly: generation coding left on (2026-08-20)
- `rec-alpha-sweep`: Alpha-sweep of the recovery clock (✔ done · unrated). Swept the recovery clock's confidence setting across test cells; at all 50 treatment pairs the results could not be told apart, so no verdict was reached and the related items closed on their own preconditions.
- `rec-cost-ratio-decision`: Owner ruling: derive the timer ratio (✔ done · n/a). The owner ruled on the one number the derived retransmit timer depends on, its cost ratio: shared machinery is fine, but the ratio must be derived from what it really depends on, both candidate routes stay open until a measurement separates them, and a constant is allowed only with measured provenance.
  - Cost-ratio decision memo (2026-08-19)
- `rate-rho-not-input`: ρ not an engine input (✔ fixed). The retention dial turned out to be an input nowhere in the shipped engine, so the recovery goals could not read it; wiring it in was left to the owner.
- `rec-fire-cause`: Recovery fire cause table (✔ done · unrated). Counting what triggers each recovery repair showed that under one percent come from the sender's timer and the rest from the receiver's gap reports, so tuning the timer moved almost nothing.
  - Recovery fire cause: timer versus gap reports (2026-08-21)
- `rec-goal100`: Recovery primitives and σ (✔ done · successful). Re-measured the recovery building blocks, added a new instrument, and found a 287-fold spread among estimators; the goal closed as needing more, with the delay-spread estimator named as the missing tool.
  - Recovery loss function and goal 100 closures (2026-08-20)
  - Repair-timing inequality against the shipped rate law (2026-08-20)
  - Realized false-repair gauge at the receiver (2026-08-20)
- `rec-goal101`: Derived retransmit timer: candidates refuted (✖ dead end). A search for a derived formula for the retransmit timer ended with the whole family of candidates refuted; the hand-set timer limit stayed.
- `rec-holddown-clock`: Hold-down clock sweep (✖ dead end). Tried a hold-down timer on recovery; it suppressed 97 to 99.6 percent of fires yet moved the real false-alarm rate by at most 1.66 times, since fires are driven by gaps, so it was removed.
  - Hold-down clock: derivation, engine arm, calibration and sweep (2026-08-21)
- `rec-qnative-clock`: Quantile-native clock sweep (✖ dead end). Tried a recovery clock built directly on quantiles; the false-alarm rate it commanded did not follow its setting at any of five test cells, so the measurement idea was wrong and it was dropped.
  - Quantile-native recovery clock (2026-08-21)
- `rec-refresh-floor`: Refresh-floor lift (q, refresh) sweep (✖ dead end). Tried lowering the floor on how often missing-packet requests refresh; at all three test cells it found nothing, and faster holding only raised repair volume, so it was dropped and removed.
  - Recovery refresh floor lift and sweep (2026-08-21)
- `rec-successor-arrival`: Successor-arrival distribution measured (✔ done · unrated). Measured when the next packet arrives after a gap; the anchor assumed in advance does not exist, the original packet leads at every horizon, and the real boundary is a level of 98 percent.
  - Successor-arrival distribution measurement (2026-08-21)

</details>

<details><summary><b>Jul 2026</b>: 46 done, 32 abandoned</summary>

- `meas-adr51-scenarios`: Standard test scenarios and pass criteria (✔ done · successful). Fixed a set of standard test scenarios with falsifiable win conditions, and got the simulated gate suite to pass them.
  - ADR-0051 evaluation scenarios, win conditions and SimQuic class (2026-07-02)
  - L0 goal gate suite green, production bugs fixed (2026-07-02)
  - Quality sweep and per-improvement ablation table (2026-07-02)
  - quality_hint_sweep diagnostic across the hints (2026-07-02)
  - LinkModel timeline made purely virtual (2026-07-02)
- `rate-pfec-exact`: Exact P_fec by transfer matrix (✔ done · unrated). An exact calculation of how often repair data recovers a loss on a bursty link; it showed the closed form under-provisions the tail by 30–50 %.
  - Normal-approximation r* under-provisions on bursty channels (2026-07-06)
- `perf-liveness-split`: Path liveness split from capacity (✔ done · successful). A saturated path stopped sending its heartbeats and was declared dead; heartbeats now go out whatever the spare capacity, which ended the path deaths on the real link.
- `cc-btlbw-recovery`: BtlBw-anchored window recovery (✔ done · mixed). After a backoff the congestion window was pulled back toward the bandwidth-delay product; the window recovered, but transfer completion time did not improve.
- `cc-copa-lite`: Production Copa-lite port (✔ done · successful). Ported a lightweight version of Copa congestion control to production, with a hint-coupled queue target, a measured delay floor and jitter-robust signals, and merged it after its behaviour was proven in the model.
  - Jitter-robust Copa queue signal and window-level jitter headroom (2026-07-04)
- `cod-rlc-index`: RLC decoder recovered-symbol index (✔ done · successful). The sliding-window decoder found recovered symbols by linear scan; a hash index made decoding about five times faster and removed the visualizer slowdown at high load.
- `meas-l1-harness`: Emulated-network test rig and baselines (✔ done · unrated). A test rig with emulated links gave the first real-network numbers, with QUIC, MPTCP and CUBIC as baselines; over the first improvement loop the standard lossy transfer went from 7.97 s to 1.05 s.
  - C5 CUBIC median measured at 131 s (2026-07-03)
  - Detached phase-2 sweep: quinn and MPTCP runs (2026-07-03)
  - rp-native object mode without inner TCP (2026-07-04)
  - In-memory TUN seam for native perf mode (2026-07-04)
  - L1 convergence assessment of the P6-P10 loop (2026-07-04)
  - Realtime window-mode L1 numbers and root causes (2026-07-04)
  - Realtime window-mode tunnel bring-up fixes (2026-07-04)
  - L1 harness bring-up log, pre-P8 baseline and unified sweep driver (2026-07-04)
  - Harness per-invocation CPU accounting (2026-07-13)
  - Harness plumbing for queued batteries (2026-07-19)
- `meas-l2-multipath`: Multipath and tail evaluation (✔ done · unrated). Evaluated multipath and tail behaviour: one multipath claim held, beating MPTCP at 23.9 against 15.4, another was refuted at 8.81, the tail claim held on two paths, and a path-liveness bug was fixed.
  - quinn message-tail benchmark vs raptorpath (2026-07-04)
  - Latency-percentile harness and warm-flow object mode (2026-07-04)
  - Warm-geometry diagnostics and re-issued L2 claim table (2026-07-04)
- `perf-native-geometry`: Inner-TCP geometry hypothesis (✔ done · dead-end). Removing the inner TCP connection moved completion time only about 13 percent, so the gap to native QUIC lies in the pipeline itself, not in the tunnel geometry.
- `perf-realtime-path-death`: Realtime path deaths in window mode (✔ fixed). A tail matrix showed the 513 ms realtime tail came from the realtime path dying under low-rate traffic; one malformed inner packet tore the tunnel down, and the write loop now drops it and continues.
- `place-early-window-sched`: Loss-ranked multipath window scheduling (↷ superseded). An early way of picking paths that ranked them by loss rate, later replaced by pricing each path's marginal cost.
  - Multipath simulation test suite with dynamic paths (2026-03-13)
  - Multipath: per-path correction mix tilted by the scheduler, not symbols moved between paths (2026-03-21)
- `rec-blockstart-orphan`: Lost BlockStart orphans idle objects (✔ fixed). A lost block-start datagram left a block with an empty retransmit ledger, so large objects stalled when the sender went idle; an idle re-announce fixed it.
- `rec-bulk-arq`: Bulk ARQ and batch acknowledgements (✔ done · successful). Added re-sending for bulk transfers using batched acknowledgements, together with related July changes, and merged it as a working part of the transport.
- `rec-p10a-repair-floor`: Inner-feedback repair floor (✖ dead end). A repair floor driven by inner feedback was derived and measured, then refuted; the work was merged as a negative result, and a related reactive-repair change merged the same day.
- `rec-p10b-reactive-repair`: Window-mode reactive repair (P10b) (✔ done · successful). Reactive repair in window mode had no working producer, so lost packets waited; the restored acknowledgement-driven retransmits more than halved the realtime median time.
- `cod-rlc-all-profiles`: Windowed RLC for every profile (↷ superseded). An experiment applying windowed random linear coding to every traffic type was recorded as a negative result: it broke bulk transfers, taking one test from 10 of 10 successes to 0 of 10.
  - Reliable windowed RLC for bulk breaks: 10 of 10 to 0 of 10 (2026-07-05)
  - Windowed RLC for all hints: bulk single-path fails (2026-07-05)
  - RLC encode and decode throughput against bulk needs (2026-07-06)
  - Measured RLC decode throughput at three window sizes (2026-07-06)
- `model-s16-fountain`: Fountain aggregation claim (paper §16) (↷ superseded). The first multipath section of the paper claimed out-of-order delivery was the key to combining unequal paths; the owner challenged it, per-path affinity turned out to be the real limit, and the section was rewritten two days later.
- `model-wasm-l0`: Shared math library and browser simulator (✔ done · successful). A browser simulator that runs the same math as the real code.
  - Visualizer runs the shared production controller (2026-07-02)
  - Sim ARQ driven by P_lost so Bulk beats Realtime (2026-07-02)
  - Visualizer v2 custom delta-rho mode and build-time engine tests (2026-07-02)
  - Per-symbol delivery latency and jitter in the engine (2026-07-02)
  - Visualizer latency readouts and hover explanations (2026-07-02)
  - Visualizer overhead split into channel floor and excess (2026-07-03)
  - Visualizer Auto window slider and saturation-pressure gauge (2026-07-04)
- `place-marginal-cost`: Packets go to the cheapest path (✔ done · successful). One continuous rule decides which path carries each packet, the one where adding it costs least, instead of equal striping or switching between load regimes.
  - Owner rule: no equal-weight striping (2026-07-06)
  - RWM Phase B: multipath striping with the placement law (2026-07-06)
  - Placement as one marginal-cost law, not regimes (2026-07-06)
- `rate-retention-is-rho`: Owner call: retention is ρ (✔ done · n/a). The owner decided that how long data is kept for resending is the reliability dial ρ, one of the three main dials, not a separate setting.
  - Retention moves to the ARQ layer (2026-07-06)
- `rec-reliable-window`: Window keeps packets until confirmed (✔ done · successful). Made the window keep every packet until the receiver confirms it, so one design can serve bulk transfers without a separate mode.
  - RWM Phase A: reliable window with ARQ-layer retention (2026-07-06)
- `rec-rwm-phase-c`: Out-of-order object delivery (Phase C) (✔ done · mixed). Unordered object delivery was built and measured; it gave steadier throughput, but two unequal paths still did not beat the fast path alone.
- `cod-fungible-window`: Coded-only fungible window (✖ dead end). A window that sent only coded data, interchangeable across paths, was correct but slower on the real stack: 3.9 Mbit/s on two unequal paths against 15.7 for the fast path alone, so it was dropped.
  - Coded-only fungible window refuted (2026-07-07)
- `cod-systematic-deficit`: Systematic plus deficit repair (✔ done · mixed). Source packets went out as-is with coded repair only for holes; the oracle predicted aggregation and the build completed every run without drag, but two unequal paths still did not beat the fast path.
- `perf-rtt-rescan`: Per-ACK RTT minimum rescan removed (✔ done · successful). The sender rescanned its whole window of round-trip samples on every acknowledgement; keeping the minimum incrementally removed a large per-packet CPU cost.
- `rate-deadline-rstar`: Deadline-constrained r* for N paths (✔ done · successful). One repair-rate formula covers one or many paths and reduces exactly to the single-path formula when there is one path.
- `rate-ge-hmm`: Gilbert-Elliott loss model (✔ done · successful). Adopted the Gilbert-Elliott burst-loss model for loss estimation; it was accepted, but real-trace tests in July found it inadequate for real loss, and a later decision replaced its burst multiplier.
- `rate-ge-real-trace`: Real-trace check of the loss model (✔ done · unrated). On five real cellular traces the loss model under-provisioned repair by up to 12.8 times the target; a better channel model was recommended and not built.
- `rate-saturation-rstar`: Saturation-aware r* and window (✔ done · successful). Made the repair-rate and window choices aware of link saturation, with a soft saturation cap and a derived window, and merged it as a working improvement.
  - Soft saturation cap and continuous end-of-stream taper (2026-07-04)
  - Encoder window derived from the channel instead of hand-set (2026-07-04)
- `rec-c2-collapse-diag`: Single-path loss collapse diagnosis (✔ done · unrated). Throughput collapsed on a lossy single path; congestion control was ruled out as the cause, a buffer bloat in the reliable window was fixed, and the in-order delivery frontier was left as the limit.
- `store-sack-flowctl`: SACK sender flow control (✖ dead end). Limiting the sender with acknowledgement-based flow control was refuted and left off, because the real limit sits at the receiver; the experiment sharpened that diagnosis.
- `cod-gen-decoder-fix`: Generation decoder late-source fix (✔ done · successful). The receiver ignored source packets that arrived after the first repair, so the sender kept sending useless repair; fixing it made proactive repair useful again.
- `meas-rerun-0708`: Full benchmark re-run (8 July) (✔ done · unrated). A full re-run showed the CPU fix held for clean throughput and tail latency, but lossy completion did not improve and the high-delay lossy cell now stalled.
  - Full benchmark re-run, 2026-07-08 (2026-07-08)
- `meas-user-consolidate-arc`: Owner call: stop, consolidate two-path results (✔ done · n/a). The owner stopped the chase for aggregating two unequal paths and asked for the results to be consolidated into one verdict.
  - Owner decision to consolidate the aggregation arc (2026-07-08)
- `place-spare-repair`: Proactive repair on the spare path (✖ dead end). Proactive repair was sent on the slower spare path to keep the fast path for new data; it lowered throughput in every arm and stayed off by default.
- `rec-arq-overrequest-bound`: Bounded ARQ over-request (✔ done · successful). A broken probe was fixed and the reactive resend bounded to once per round trip, which removed an over-request flood and brought coded repair to parity with plain retransmission on one path.
- `rec-fec-vs-arq`: Proactive FEC versus ARQ frontier (✔ done · unrated). A study of where repair data beats re-sending found that re-sending is best at low round-trip times; along the way it fixed a repair recovery bug, sender bugs and a store-bloat problem.
  - Receiver-tail parallelization and FEC regime sweep (2026-07-08)
  - Proactive FEC versus ARQ at high RTT (2026-07-08)
- `rec-present-at-stall`: Present-at-stall proactive pacer (✖ dead end). Sending repair data at the moment of a stall was refuted: repairs showed up but speed did not rise, because a full single path has no spare bandwidth to buy back a round trip.
- `rec-proactive-repair`: Repair-wait before ARQ (✖ dead end). Waiting for repair data before re-sending was refuted, since the covering repair was missing rather than late, with 7 useful out of 4,600 fed; the test also exposed that proactive repair recovery was nearly dead.
- `store-reasm-bdp`: Never-evict reassembly clamp (✖ dead end). A reassembly clamp that never evicts undelivered data made sender decoupling safe but changed nothing, since the clamp never binds and the real limit is recovery latency; it was archived.
- `cod-coded-only-wire`: Coded-only generation wire (↷ superseded). The coded-only wire format was dropped after the so-called decode ceiling turned out to come from that format, not the solver; a wire carrying plain data plus repairs doubled single-path speed from 33.9 to 70.9 Mbit/s.
- `cod-generation-coding`: Optional cross-path group coding (✖ dead end). An optional feature that codes data across paths in groups has never been switched on by default, and nobody has yet decided whether to keep it.
  - Stable-anchor generation coding build (2026-07-07)
  - Dense GF(256) generation decoder (2026-07-07)
- `cod-systematic-wire`: Systematic wire, sparse decoder (✔ done · successful). Switched to sending plain data with repairs on top and added a decoder that exploits sparse repairs, doubling single-path speed from 33.9 to 70.9 Mbit/s; accepted, though the grouped-coding option stays opt-in.
  - Sparse-aware generation decoder with reference oracle (2026-07-13)
- `infra-mtu-floor`: MTU floor 1350 (PMTU wedge) (✔ done · successful). Set a minimum packet size of 1350 bytes to stop a path-size discovery stall that hit 7.6 percent of historic runs; none of the 68 runs with the fix collapsed, and it ships on by default.
- `meas-gen-inert-era`: Tests ran with cross-path coding off (✔ fixed). A period when the test rig never switched on cross-path group coding, so results that were meant to measure it cannot be trusted; fixed by a new baseline with a check that the feature is live.
  - Audit corrections to voided verdicts (2026-07-13)
  - Generation-ON re-baseline (2026-07-13)
- `place-anchor-consolidate`: Slow-path anchor diagnosis (✔ done · unrated). A diagnostic traced the slow path's rate anchor end to end: contrary to the paper's reading the anchor does establish, but its bandwidth estimate swings about 4000-fold because it is clocked by decoding; the consolidation proposal was refuted and the anchor judged fixable.
- `rate-rstar-window-mass`: r* window-mass provisioning (✔ done · successful). Sized the amount of repair data to cover the tail of the loss window, tested it on bursty links, accepted it and turned it on by default, where it now drives the real wire.
- `rate-taper-r`: Taper emission budget law (✔ done · successful). Built a law that tapers how much repair data is sent and checked that the wire really sends what the law computes; it works and is on by default, and the write-up names what limits it next.
- `meas-c8-aggregation-arc`: Combining a fast and slow path (↷ superseded). Early attempts to add up the speed of a fast and a slow path were judged a failure, but the tests were later shown to be blocked by three hidden problems.
  - Paper section 16 rewritten as reliable windowed multipath (2026-07-06)
  - Corrected temporal multipath oracle (2026-07-07)
- `rate-leading-taper`: Leading-window taper emission (↷ superseded). Sending repairs over data still in flight at the window front was dropped because they cannot be decoded on arrival, cutting delivered reliability by 22 points; sending them over the trailing span replaced it.
- `store-borrow`: Bounded account borrowing (✖ dead end). Tried letting one path borrow in-flight data allowance from another within bounds; the loans come out at zero on symmetric links and add nothing on unequal ones, so the idea was dropped.
- `store-percap-family`: Per-path store accounts (✖ dead end). Giving each path its own in-flight data limit helped two equal paths (0.89 to 0.94 of the sum) but lost on two unequal paths against the pooled limit, so the idea was refuted and removed.
  - Remove refuted per-path store accounts (2026-09-27)
- `cc-bbr-default`: Switch to BBR congestion control (✔ done · successful). Switched the underlying congestion controller to BBR, which removed a hidden speed ceiling and raised throughput about four times.
- `cc-cubic-substrate`: Quinn stock Cubic substrate (↷ superseded). Quinn's stock Cubic congestion controller, used under the engine from the start, was found in July to be the hidden loss-reactive cap behind the apparent 15-17 Mbit/s link ceiling, and it was replaced.
- `cod-legacy-rlc`: Legacy sliding-window/generation decoders (↷ superseded). The older decoders for the sliding-window code, replaced by one decoder that handles every case.
- `cod-unified-span`: One decoder for every latency setting (✔ done · successful). Merged two separate decoders into one machine that slides smoothly from low-delay to bulk traffic, with no switch between modes.
  - Paper section 15 unified sliding-window model (2026-07-04)
  - Window advance derived from the latency budget (planned) (2026-07-08)
- `perf-parallelisation`: Engine or receiver parallelisation (✖ dead end). Trying more threads to go faster; measurement showed the limit was elsewhere.
- `rate-unified-shed`: δ-honest overload shedding (✔ done · successful). Made overload shedding honest about the delay target by deriving it from the delay dial and the retention budget, with the sender dropping re-sends and the receiver holding; it passed and is on by default.
  - Shed law as built and consolidation battery (2026-07-21)
- `rec-per-path-clocks`: Per-path recovery clocks (✔ done · successful). Gave each path its own recovery timers, which raised the share of repair data by about 2.2 to 2.5 times; accepted and on by default, while a per-path serial-number variant was refuted and deleted.
- `store-anchor-hygiene`: Anchor hygiene laws (✔ done · successful). Added rules for keeping rate estimates honest, such as a windowed-maximum anchor and a stall check on the process clock, gaining about 31 percent; accepted and switched on by default.
- `store-sack-release`: SACK-clocked store release (✔ done · successful). Made the sender free in-flight data when selective acknowledgements arrive instead of on a separate timer; it was accepted and turned on the same day, replacing an earlier refuted pruning experiment.
  - SACK-clocked store release (2026-07-21)
- `cc-copa-wire-signal`: Copa wire signal, compete mode (✔ done · successful). Built Copa's wire signal and a competing mode, which reached 0.4 to 0.6 times BBR's bulk throughput; it was accepted as the queue and tail-latency option, with the competing mode left off by default.
  - Copa wire-signal fixes (2026-07-13)
- `cc-copa-sole-substrate`: Copa per path as substrate (↷ superseded). Using Copa on every path as the base congestion controller was dropped: on a clean base it reached only 0.57 to 0.97 times BBR's bulk speed, and its earlier win came from a broken setup, so BBR became the default.
  - Copa-sole on the clean substrate (2026-07-27)
- `meas-regime-map`: What works where, on real hardware (✔ done · unrated). After the picture of what works where had been overturned three times, the settled real-hardware evidence was consolidated into one verdict; its recommendation became the default settings.
  - Default-stack smoke and paper 17.7 (2026-07-21)
- `perf-emit-batch-v1`: Emission batching, first attempt (↷ superseded). A first attempt at sending packets in batches gained 10 to 16 percent but missed its preset bar, and the receiver-side versions raised echo delay from 11 to 76 ms, so they were removed.
  - Sender-side emission burst (2026-07-27)
  - Receiver-side emission batching arms (2026-07-27)
  - Dual-path emission bursting (2026-07-27)
- `place-daps`: DAPS queue-management chain (↷ superseded). A delay-aware way of picking which path carries each packet, which failed when retested.
  - Pace all per-path traffic at BtlBw (2026-07-12)
  - DAPS queue management with per-path cap and pacing (2026-07-12)
  - DAPS and BDP glossary entries (2026-07-12)
- `place-rate-sample`: Per-path rate-sample estimator (↷ superseded). A per-path rate-sample estimator fixed the fast path over-reading its rate by 158 times, but two unequal paths did not speed up under the scheduling scheme, an honest negative; its useful ideas lived on in later laws.
- `place-submax-anchor`: Sub-max quantile rate anchor (✖ dead end). Using a lower percentile instead of the maximum for the path rate estimate was refuted: with decode-paced samples it under-reads by about 65 times, so the windowed maximum stayed and the switches were deleted.
  - Delete RATE_WIRE and RATE_Q (2026-07-27)
- `rec-inline-repair`: Frontier-anchored proactive repair (↷ superseded). Sending repair data anchored at the window front lost to plain re-sending, with only 4 useful repairs out of 718; it was deleted, and the trailing-span design of the unified machine replaced it.
  - Reactive-repair chain forensics counters (2026-07-13)
- `rec-mp-serial`: Global loss serials under striping (↷ superseded). A global loss counter across striped paths was diagnosed correctly but refuted in practice, because small honest values kept reheating every cycle and raised sender CPU 2.4 times; the code was deleted.
  - Recovery under striping: snapshot coalescing and packet-threshold channel (2026-07-21)
  - Delete recovery serial chain (2026-07-27)
- `rec-recov-sp`: Fewer loss reports on single paths (↷ superseded). A switched-off option that suppresses some loss reports on single paths gave a tiny gain on one test and a tie on another, and is kept but unused.
  - Lossy-single residual accounting (2026-07-27)
- `store-capw`: Capacity-weighted pool (✖ dead end). Tried sizing the shared in-flight pool by each path's capacity; it was refuted, because the real limit on unequal paths is how slowly the slow path converts, not the pool size.
  - C8-aware capacity-weighted pool law (2026-07-27)
- `store-sack-prune`: SACK pruning of the store (↷ superseded). Pruning the in-flight store using acknowledgements was dropped because it destroyed the only copy available for re-sending, wedging ordered two-path runs and doing nothing on one path; acknowledgement-clocked release replaced it.
  - Delete SACK prune chain (2026-07-27)
- `store-src-bp`: Source backpressure (↷ superseded). Holding back the source to apply backpressure cut speed by 53 percent on two unequal paths, because the source is the pipeline clock and cannot be paused; it was deleted in favour of per-path accounts, also refuted.
- `cod-fmtcp`: FMTCP-class decode-on-total (✖ dead end). A design from the literature that decodes only once enough total data has arrived was tested twice on a clean base, confirmed refuted at 0.48 times the baseline, and its code was deleted.
  - Literature map for the recovery-latency findings (2026-07-08)
  - FMTCP-class decode-on-total aggregation (2026-07-08)
  - Literature map of FEC transport findings (2026-07-08)
  - FMTCP re-test and deletion (2026-07-27)
- `cod-streaming-code`: Streaming two-layer Realtime code (↷ superseded). A two-layer code built for real-time traffic, made unnecessary by the single unified design.
  - Streaming backend auto-selection and multipath window scheduling (2026-03-14)
  - Streaming crown re-test (2026-07-27)
  - Crown re-test harness hardening (2026-07-27)
  - Delete streaming machine (2026-07-28)
- `infra-consolidation`: Deprecation register and consolidation (✔ done · successful). A cleanup that retired refuted features and made the best-measured settings the default.
  - ADR migration and vision triage (2026-07-21)
  - Scar cleanup after deletions (2026-07-27)
  - Consolidation 2 wrap-up (2026-07-28)
  - Deprecation register: removal schedule for three closed A/B arms (2026-08-09)
  - Scheduler snapshot adjudication and its register row (2026-08-10)
- `model-vis-continuum`: Visualizer rebuilt on one smooth law (✔ done · successful). Rebuilt the visualizer around one smooth law across the latency dial, with an automatic test that forbids any mode switch.
  - Visualizer refresh to the unified machine (2026-07-28)

</details>

<b>May 2026 to Jun 2026</b>: nothing finished

<details><summary><b>Apr 2026</b>: 5 done</summary>

- `model-open-points`: Resolve the paper's open points (✔ done · unrated). Worked through the paper's list of open questions, auditing 21 items by difficulty, resolving the easy ones first, then the numbered rest, and replacing the Poisson repair-rate model with a binomial one.
  - Poisson per-symbol repair-rate model superseded by the binomial/normal one (2026-04-02)
- `rec-plost-sack`: Loss-probability resends and selective acks (✔ done · unrated). The paper's recovery design was built into the engine in phases: a packet is re-sent according to the probability that it is lost (P_lost) instead of after a fixed timeout, and acknowledgements list exactly which packets arrived (SACK), replacing separate loss reports.
  - Source preemption (C.1) resolved and paper glossary (2026-03-21)
  - Retransmit timeout and time-to-FEC-recovery formulas (2026-03-21)
  - Burst discount e_burst added, then dropped as a simplification (2026-04-01)
  - Concurrent-loss divisor for the retransmit probability, rejected; no commit records it (2026-03-21)
- `model-visualizer-v1`: First visualizer: triangle and BOCD (✔ done · unrated). Built the first interactive visualizer in April, linked to the main trade-off triangle, with adaptive repair rate using change-point detection, the real repair codec compiled to wasm, and a calibrated channel.
  - Visualizer moved into raptorpath-visualizer/ with camelCase wasm wrappers (2026-04-10)
- `model-math-verification`: Mathematical verification of the model (✔ done · unrated). Checked the model mathematically with 23 tests, which found three errors in the paper; the remaining April commits were folded in with no separate development.
  - Paper model errors and arithmetic fixed (2026-07-02)
- `model-paper-v1`: Unified FEC/ARQ model paper (✔ done · unrated). The first full write-up of the model that combines forward error correction (FEC, repair data sent ahead) with ARQ (re-sending what was lost).
  - Research approaches for reliability and performance (2026-03-13)
  - ASCII packet-flow visualization document (2026-03-17)
  - Finite encoder window truncation resolved by retransmit buffer (2026-03-21)
  - Progressive explanation of FEC and ARQ in the model paper (2026-03-21)
  - Related work and model extensions in the paper (2026-03-21)
  - Extract conversation transcripts tool (2026-03-22)
  - Three-stream conceptual view of the paper model (2026-03-22)
  - Paper abstract and Gilbert-Elliott channel rationale (2026-03-22)

</details>

<details><summary><b>Mar 2026</b>: 12 done, 1 abandoned</summary>

- `obs-status-endpoint`: Runtime status endpoint (✔ done · successful). Added a runtime status endpoint with shared counters for per-path, repair and block metrics, an HTTP server on a configurable port, and a status command that prints readable or JSON output.
  - Platform setup UX and runtime status endpoint (2026-03-12)
- `cc-aimd-v1`: AIMD congestion control (first CC) (↷ superseded). The first congestion control backed off on loss like classic TCP and was replaced a day later by a delay-based one.
  - ACK delivery, AIMD congestion control and channel backpressure (2026-03-12)
- `infra-early-platform`: Base connection layer (✔ done · successful). The base connection layer the engine runs on: handshake and versioning, TLS certificate pinning, moving a live connection between paths, packet sizes fitted to each path (MTU), keepalive and dead-path detection, and routing set-up through the Windows tunnel driver (wintun).
  - Optional TLS certificate pinning (2026-03-13)
  - Runtime connection migration with path management API (2026-03-13)
  - MTU-aware symbol sizing from path discovery (2026-03-13)
  - Production-grade test suite for FEC, pipeline, shutdown and congestion (2026-03-13)
  - RTCP-style keepalive, jitter tracking and dead path detection (2026-03-13)
  - Automatic routing, DNS management and wintun setup (2026-03-13)
- `cod-gf256-simd`: SIMD GF(2^8) and gf256 crate (✔ done · successful). Rewrote the finite-field arithmetic behind repair-data decoding with fast SIMD routines in a separate crate, making the decode hot path roughly 15 to 25 times faster; the change was accepted.
  - SIMD GF(2^8) multiply-accumulate kernels (2026-03-18)
- `meas-transport-comparison`: QUIC/MPTCP comparison and overhead taxonomy (✔ done · unrated). A benchmark comparing the system with reliable QUIC and MPTCP, and a breakdown of where its 38-50% overhead came from.
  - Transport comparison benchmark: RaptorQ FEC against QUIC and MPTCP (2026-03-17)
- `cod-overhead-reduction`: Overhead reduction (packing, repair alignment) (✔ done · unrated). Cutting the extra data the protocol sent: a benchmark fix, packing symbols tighter, and a per-batch repair cap.
  - Overhead taxonomy and symbol packing for small packets (2026-03-18)
  - FEC overhead reduction: budget cap, NACK age gate, fractional repair (2026-03-20)
- `meas-l0-sim-bench`: Netsim harness and ablation benches (✔ done · unrated). A simulated network and benchmarks that switch each feature off in turn to see what it is worth.
  - Network simulation harness with Gilbert-Elliott channel and ablation benches (2026-03-17)
- `meas-matrix-bench`: Matrix benchmark, audit and dashboard (✔ done · unrated). One benchmark grid covering every backend and scenario, an audit of its methods, and a page to browse the results.
  - Benchmark dashboard: Trend tab, Plotly performance and shadow DOM fixes (2026-03-20)
- `rec-early-arq`: Early ACK, NACK and repair (✔ done · successful). The first ways to acknowledge packets and ask for the missing ones to be sent again.
  - Fix eight critical ADRs: framing, block start, loss estimate, ACKs (2026-03-12)
  - Reorder buffer and network/FEC module refactor (2026-03-17)
- `rec-nack-congestion`: Congestion-aware NACK throttle (first form) (✔ done · unrated). The first version of slowing resend requests when the network looks congested.
  - NACK congestion awareness and consolidated bench suite (2026-03-20)
- `model-user-three-dials`: Owner call: three dials (✔ done · n/a). The owner made reliability a third dial beside bandwidth and tail latency: the use case fixes two of them and the channel decides the third.
- `rate-fec-rate-v1`: First automatic repair-rate control (✔ done · successful). The first automatic way to decide how much error-correcting (FEC) data to send, driven by an estimator that detects changes in the loss rate (BOCD).
  - Principled FEC rate control: BOCD estimator, budget allocator, taper model (2026-03-21)
- `cc-early-delay-cc`: Delay-based CC replaces AIMD (✔ done · unrated). The first congestion control was replaced by one that reacts to delay instead of waiting for loss.
  - BBR-style delay-based congestion control (2026-03-13)
  - Copa recommended over BBR for the paper; ECN and L4S set aside (2026-03-22)

</details>

<details><summary><b>Undated</b>: 8 done, 1 abandoned</summary>

- `cc-s48d-session`: Our BBR round 2: network test (↷ superseded). Real-network test of the second round of fixes to our own BBR controller, now also measuring how long data waits before delivery.
- `cc-user-adr68-direction`: Owner call: hybrid controller direction (✔ done · n/a). The owner accepted that the future hybrid controller grows out of our BBR controller instead of being a second one, on condition of its round-two result.
- `meas-adversarial-cells-build`: Adversarial cells: build and validate (✔ done · unrated). Built harder network test conditions (variable delay, very small router buffers and a rate limiter) and checked offline that each behaves as intended.
- `meas-blocke-pacing-gate`: Pacer late-send check replaced (✔ fixed). The planned test of loss repair on a low-latency link required its rate pacer to send almost nothing late, against a limit set without data. Lateness turned out to be ordinary timer delay on both programs, so the limit was replaced by a check for gross stalls, and lateness is now reported instead of voiding runs.
- `meas-defect-tloss-final-tick`: T-loss reads evictions at the final tick (✔ fixed). The VM truth check subtracts an eviction count read from the last diagnostic tick, but that count is not cumulative and can spike at teardown, so a clean run can read as losing 17 % of its data loss.
- `model-user-weak-identity`: Owner call: weaker binary identity (✔ done · n/a). The owner declined to let a model-only change skip the merge check when its engine build differs only in embedded line numbers.
- `rate-fix-term-gauge`: Readout: which repair-rate term controls (✔ done · unrated). Adding a readout that shows which part of the repair-rate formula is actually in control.
- `rate-spare-clamp-verdict`: Full-path repair cap: verdict (✔ done · unrated). Deciding, from a run that does not overload the link, whether the cap that zeroes the repair rate on a full path is a defect.
- `store-defect-b0p-brake`: Start-up sample skews the in-flight limit (✔ fixed). The in-flight data limit estimates its delay floor from the first few quarter-seconds of a connection, so one odd early sample can skew it for the whole run.

</details>
<!-- END GENERATED: done-by-month -->

## Tracks

<!-- BEGIN GENERATED: tracks -->
Each track has its own page with its tree, node table and per-node details.

- [cod - coding core](roadmap/tracks/cod.md): 23 nodes (13 done, 10 abandoned)
- [rec - recovery](roadmap/tracks/rec.md): 87 nodes (44 done, 1 in progress, 14 next, 4 blocked, 8 parked, 16 abandoned)
- [rate - rate law](roadmap/tracks/rate.md): 60 nodes (35 done, 15 next, 3 blocked, 2 parked, 5 abandoned)
- [store - store law](roadmap/tracks/store.md): 76 nodes (42 done, 7 next, 4 blocked, 1 parked, 22 abandoned)
- [place - placement](roadmap/tracks/place.md): 32 nodes (14 done, 6 next, 1 blocked, 1 parked, 10 abandoned)
- [cc - congestion control](roadmap/tracks/cc.md): 51 nodes (27 done, 9 next, 2 blocked, 8 parked, 5 abandoned)
- [perf - performance](roadmap/tracks/perf.md): 38 nodes (25 done, 5 next, 8 abandoned)
- [meas - measurement](roadmap/tracks/meas.md): 103 nodes (76 done, 21 next, 3 blocked, 3 abandoned)
- [model - model and paper](roadmap/tracks/model.md): 80 nodes (50 done, 2 in progress, 10 next, 4 blocked, 4 parked, 10 abandoned)
- [obs - observability](roadmap/tracks/obs.md): 6 nodes (4 done, 1 blocked, 1 parked)
- [rel - releases](roadmap/tracks/rel.md): 19 nodes (12 done, 4 next, 1 parked, 2 abandoned)
- [infra - repo and simplification](roadmap/tracks/infra.md): 51 nodes (31 done, 13 next, 4 blocked, 2 parked, 1 abandoned)
<!-- END GENERATED: tracks -->

## How far the ratings are confirmed

<!-- BEGIN GENERATED: ratings -->
0 of 233 rated nodes are confirmed by the owner.

Not yet confirmed: `cod-block-pipeline`, `cod-mettle`, `cod-backend-switch`, `cod-streaming-code`, `cod-gf256-simd`, `cod-rlc-all-profiles`, `cod-generation-coding`, `cod-coded-only-wire`, `cod-systematic-wire`, `cod-fungible-window`, `cod-fmtcp`, `cod-legacy-rlc`, `cod-unified-span`, `cod-one-pipeline`, `cod-wire-compact`, `cod-debug-stall`, `rec-early-arq`, `rec-bulk-arq`, `rec-reliable-window`, `rec-proactive-repair`, `rec-present-at-stall`, `rec-inline-repair`, `rec-per-path-clocks`, `rec-mp-serial`, `rec-clock-candidates`, `rec-patience-derived`, `rec-rack-clocks`, `rec-cantelli-clock`, `rec-qnative-clock`, `rec-holddown-clock`, `rec-refresh-floor`, `rec-goal100`, `rec-goal101`, `rec-receiver-law`, `rec-wire-v9`, `rec-gap-horizon`, `rec-snapver-filter`, `rate-ge-hmm`, `rate-fec-rate-v1`, `rate-saturation-rstar`, `rate-rstar-window-mass`, `rate-taper-r`, `rate-leading-taper`, `rate-unified-shed`, `rate-est-cadence`, `rate-sender-truth-loss`, `rate-r-battery`, `rate-dials-made-real`, `store-xn-pool`, `store-percap-family`, `store-borrow`, `store-capw`, `store-honest-cap-family`, `store-plain-rs`, `store-pool-deliv`, `store-pool-anchor-flip`, `store-sack-prune`, `store-sack-release`, `store-sender-decoupling`, `store-sack-flowctl`, `store-reasm-bdp`, `store-src-bp`, `store-anchor-hygiene`, `store-three-term`, `store-coverage-term`, `store-slack-clock`, `store-composed-cap`, `store-cap-unification`, `store-honest-inputs`, `store-sum-cap`, `store-delta-cap`, `store-s18-one-law`, `store-adr72-one-law`, `store-s24-inputs`, `store-s27-premises`, `store-probe-gain`, `store-power-law`, `store-dw-window`, `store-s34-input`, `store-s60-pre`, `store-s60a`, `store-s60b`, `store-s61a`, `store-s61b`, `store-s61a-rerun`, `store-law-g-rederive`, `rec-s63-f2-first-contact`, `store-s62-j0`, `rec-f2-merge-guard`, `meas-harness-reuse`, `model-shared-core-0`, `model-endspeed`, `model-warm-start`, `place-marginal-cost`, `place-daps`, `place-rate-sample`, `place-slack`, `place-stage2-battery`, `place-hol`, `place-t-derived`, `place-wdiv`, `place-frozen-echo`, `place-s38-wire`, `place-s41-iteration`, `place-wire-price`, `cc-copa-lite`, `cc-copa-sole-substrate`, `cc-cubic-substrate`, `cc-copa-wire-signal`, `cc-bbr-default`, `cc-bbrrs-r1`, `perf-parallelisation`, `perf-emit-batch-v1`, `perf-ack-merge`, `perf-recv-msg-wall`, `perf-rcvbuf`, `perf-emit-batch-law0`, `perf-quic-feeder`, `perf-threading-p0`, `perf-threading-p1`, `perf-threading-p2a`, `perf-io-owner`, `perf-d9-attribution`, `perf-sched-split`, `perf-q3-investigation`, `perf-receiver-r1`, `perf-s20-r1-collapse`, `perf-receiver-r2`, `perf-threading-r3`, `perf-s26-long-polls`, `perf-incremental-sack`, `perf-decoder-prune`, `perf-receiver-followups`, `meas-adr51-scenarios`, `meas-c8-aggregation-arc`, `meas-adr52-discipline`, `meas-formula-first`, `meas-coupling-model`, `meas-sf-accounting`, `meas-wire-v8`, `meas-v4-verification`, `meas-guard-41c`, `meas-harness-consolidation`, `meas-guard-clause-dry`, `meas-s58-session`, `model-wasm-l0`, `model-vis-continuum`, `model-review-37`, `model-wasm-audit`, `obs-status-endpoint`, `infra-early-platform`, `infra-mtu-floor`, `infra-consolidation`, `infra-net-seams`, `infra-cleanup-0927`, `infra-fix-program`, `infra-simplify-review`, `infra-simplify-batch1`, `infra-simplify-batch2`, `rec-p10a-repair-floor`, `place-submax-anchor`, `rec-recov-sp`, `meas-s51b-rho`, `rate-c8-frontier-recopy`, `rate-s06-plost-derivation`, `meas-s51-c8-gauges`, `meas-s51-session`, `cc-s48d-session`, `model-giveup-law`, `model-viz-fix`, `cc-vm-bbrrs-alone-guard`, `cc-user-bbrrs-promotion`, `cod-user-generation-seat`, `cc-bbrrs-promote`, `infra-tech-tree-skill`, `store-fix-maxbw-minrtt`, `rate-fix-rho-realtime`, `cc-aimd-v1`, `place-early-window-sched`, `store-latency-lever`, `store-sf-latency-feedback`, `infra-test-pinned-law-check`, `infra-test-recovery-model`, `infra-test-sim-spike`, `infra-test-recovery-counters`, `infra-test-mutation`, `perf-liveness-split`, `rate-deadline-rstar`, `perf-rtt-rescan`, `cod-gen-decoder-fix`, `cod-rlc-index`, `perf-native-geometry`, `model-s16-fountain`, `place-spare-repair`, `cc-btlbw-recovery`, `meas-anchor-era-suspect`, `store-queue-fix-premise`, `model-tier0-corrections`, `rec-p10b-reactive-repair`, `rec-rwm-phase-c`, `cod-systematic-deficit`, `rec-arq-overrequest-bound`, `model-rho-step-sites`, `model-skip-rule-efficiency`, `model-toy-stage1`, `meas-vm-batch-1`, `rec-adr84-guard`, `model-toy-stage2-plan`, `model-tail-and-hold`, `model-fix-inflight-count`, `perf-handoff-gate-cpu`, `model-sender-queue-law`, `model-three-knobs`, `model-fix-drain-evidence-lag`, `model-fix-drain-backlog`, `model-floor-hold`, `model-three-knobs-proof-rest`, `place-sim-gate-static-store`, `rec-fix-leg-rejoin`, `meas-sim-main-arm-bracket`, `meas-quinn-stamp-age`, `meas-quinn-rttmin-main-effect`, `cc-vm-bbr-stack-session`, `rec-rejoin-hs-rtt`, `infra-stage-e-scorer`, `rate-hint-packing`, `rate-hint-shed-hold-half`, `rel-law-intake-delta-seat`, `rel-law-window-cap`, `meas-triangle-proof`, `model-lambda-change-c`, `meas-leak-0-3`, `meas-rt-tcp-cost`.
<!-- END GENERATED: ratings -->
