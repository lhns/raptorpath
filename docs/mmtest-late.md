```mermaid
flowchart TB
    model_paper_v1["Unified FEC/ARQ<br/>model paper<br/>✔ done · unrated"]
    model_math_verification["Mathematical<br/>verification of the<br/>model<br/>✔ done · unrated"]
    model_wasm_l0["raptorpath-math and<br/>wasm L0 model<br/>✔ done · successful ⚠<br/>ext: rate-defect-<br/>pfec"]
    model_vis_continuum["Visualizer as one<br/>continuum law<br/>✔ done · successful ⚠<br/>ext: cod-unified-<br/>span"]
    model_mode_switch_debts>"Engine NO-MODE-<br/>SWITCH debts (#167;3.3)<br/>⚠ open defect"]
    model_open_constants>"Open-constants<br/>register (#167;3.4)<br/>⚠ open defect"]
    model_review_37["Model review (#167;37)<br/>✔ done · successful"]
    model_paper_recon["Paper versus engine<br/>reconciliation<br/>⏳ waiting"]
    model_bound_tests["Bounding tests for<br/>divergences<br/>✔ done · unrated ⚠"]
    model_wasm_audit["Wasm mode-switch<br/>audit<br/>⏳ waiting<br/>ext: infra-<br/>restructure"]
    model_defect_tcut>"T_cut give-up law<br/>pinned<br/>⚠ open defect"]
    model_defect_dead_machine>"Wasm dead second<br/>machine<br/>⚠ open defect"]
    model_bound_tests_unrun>"Erratum: pre-flight<br/>tests not run<br/>⚠ open defect"]
    model_law_ledger["Law ledger<br/>✔ done · unrated"]
    model_user_wasm_calls{{"Owner calls on wasm<br/>audit<br/>○ next"}}
    model_wasm_fixes["Wasm model fixes<br/>⛔ blocked<br/>ext: rate-law-<br/>reconcile, store-<br/>engine-form-impl"]
    model_fix_paper_p2["Paper text for<br/>placement and bbr_rs<br/>○ next"]
    model_fix_paper_p3["Paper-only law<br/>records<br/>⛔ blocked<br/>ext:<br/>meas-s51-session,<br/>rec-fix-wire-clock"]
    model_paper_v1 ~~~ model_open_constants
    model_paper_v1 ~~~ model_review_37
    model_paper_v1 ~~~ model_paper_recon
    model_paper_v1 ~~~ model_bound_tests_unrun
    model_math_verification ~~~ model_open_constants
    model_math_verification ~~~ model_review_37
    model_math_verification ~~~ model_paper_recon
    model_math_verification ~~~ model_bound_tests_unrun
    model_wasm_l0 ~~~ model_open_constants
    model_wasm_l0 ~~~ model_review_37
    model_wasm_l0 ~~~ model_paper_recon
    model_wasm_l0 ~~~ model_bound_tests_unrun
    model_mode_switch_debts ~~~ model_open_constants
    model_mode_switch_debts ~~~ model_review_37
    model_mode_switch_debts ~~~ model_paper_recon
    model_mode_switch_debts ~~~ model_bound_tests_unrun
    model_open_constants ~~~ model_law_ledger
    model_open_constants ~~~ model_fix_paper_p3
    model_open_constants ~~~ model_vis_continuum
    model_open_constants ~~~ model_bound_tests
    model_review_37 ~~~ model_law_ledger
    model_review_37 ~~~ model_fix_paper_p3
    model_review_37 ~~~ model_vis_continuum
    model_review_37 ~~~ model_bound_tests
    model_paper_recon ~~~ model_law_ledger
    model_paper_recon ~~~ model_fix_paper_p3
    model_paper_recon ~~~ model_vis_continuum
    model_paper_recon ~~~ model_bound_tests
    model_bound_tests_unrun ~~~ model_law_ledger
    model_bound_tests_unrun ~~~ model_fix_paper_p3
    model_bound_tests_unrun ~~~ model_vis_continuum
    model_bound_tests_unrun ~~~ model_bound_tests
    model_law_ledger ~~~ model_fix_paper_p2
    model_law_ledger ~~~ model_wasm_audit
    model_fix_paper_p3 ~~~ model_fix_paper_p2
    model_fix_paper_p3 ~~~ model_wasm_audit
    model_vis_continuum ~~~ model_fix_paper_p2
    model_vis_continuum ~~~ model_wasm_audit
    model_bound_tests ~~~ model_fix_paper_p2
    model_bound_tests ~~~ model_wasm_audit
    model_fix_paper_p2 ~~~ model_defect_tcut
    model_fix_paper_p2 ~~~ model_defect_dead_machine
    model_fix_paper_p2 ~~~ model_user_wasm_calls
    model_wasm_audit ~~~ model_defect_tcut
    model_wasm_audit ~~~ model_defect_dead_machine
    model_wasm_audit ~~~ model_user_wasm_calls
    model_defect_tcut ~~~ model_wasm_fixes
    model_defect_dead_machine ~~~ model_wasm_fixes
    model_user_wasm_calls ~~~ model_wasm_fixes
    model_wasm_l0 -.->|⚠ qualified by| model_defect_tcut
    model_wasm_l0 --> model_vis_continuum
    model_vis_continuum -.->|⚠ qualified by| model_defect_dead_machine
    model_vis_continuum -.->|⚠ qualified by| model_defect_tcut
    model_paper_recon --> model_bound_tests
    model_bound_tests -.->|⚠ qualified by| model_bound_tests_unrun
    model_vis_continuum --> model_wasm_audit
    model_wasm_audit --> model_defect_tcut
    model_wasm_audit --> model_defect_dead_machine
    model_wasm_audit --> model_user_wasm_calls
    model_user_wasm_calls --> model_wasm_fixes
    model_law_ledger --> model_fix_paper_p2
    linkStyle 49,51,52,54 stroke:#e69500,stroke-width:2px,stroke-dasharray:2 3,color:#a86400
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
    classDef userdec fill:#d9c2f0,stroke:#7b3fb5,color:#111
    classDef defect fill:#ffe0b2,stroke:#d84315,stroke-width:2px,color:#111
    classDef waiting fill:#e3f2fd,stroke:#1f6fc5,stroke-dasharray:5 5,color:#111
    class model_paper_v1,model_math_verification,model_bound_tests,model_law_ledger unrated
    class model_wasm_l0,model_vis_continuum,model_review_37 succ
    class model_mode_switch_debts,model_open_constants,model_defect_tcut,model_defect_dead_machine,model_bound_tests_unrun defect
    class model_paper_recon,model_wasm_audit waiting
    class model_user_wasm_calls userdec
    class model_wasm_fixes,model_fix_paper_p3 blocked
    class model_fix_paper_p2 next
```

```mermaid
flowchart TB
    obs_status_endpoint["Runtime status<br/>endpoint (ADR-0013)<br/>✔ done · successful"]
    obs_gates_echo["#91;GATES#93; liveness<br/>echo<br/>✔ done · unrated"]
    obs_readout_macro["Readouts as one<br/>write<br/>✔ done · unrated"]
    obs_otel_design["Metrics registry and<br/>OTel design<br/>⏳ waiting"]
    obs_user_otel_answers{{"Owner answers on<br/>OTel Q1–Q6<br/>✔ done · n/a"}}
    obs_impl["Observability<br/>implementation<br/>⛔ blocked<br/>ext: place-per-leg-<br/>impl, meas-harness-<br/>consolidation"]
    obs_status_endpoint ~~~ obs_otel_design
    obs_gates_echo ~~~ obs_otel_design
    obs_readout_macro ~~~ obs_otel_design
    obs_otel_design ~~~ obs_user_otel_answers
    obs_user_otel_answers ~~~ obs_impl
    obs_status_endpoint --> obs_otel_design
    obs_otel_design --> obs_user_otel_answers
    obs_user_otel_answers --> obs_impl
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
    classDef userdec fill:#d9c2f0,stroke:#7b3fb5,color:#111
    classDef defect fill:#ffe0b2,stroke:#d84315,stroke-width:2px,color:#111
    classDef waiting fill:#e3f2fd,stroke:#1f6fc5,stroke-dasharray:5 5,color:#111
    class obs_status_endpoint succ
    class obs_gates_echo,obs_readout_macro unrated
    class obs_otel_design waiting
    class obs_user_otel_answers userdec
    class obs_impl blocked
```

```mermaid
flowchart TB
    infra_early_platform["Tunnel platform:<br/>handshake, TLS,<br/>migration<br/>✔ done · successful"]
    infra_mtu_floor["MTU floor 1350 (PMTU<br/>wedge)<br/>✔ done · successful"]
    infra_consolidation["Deprecation register<br/>and consolidation<br/>✔ done · successful"]
    infra_net_seams["Net seams and dead-<br/>code refactor<br/>✔ done · successful"]
    infra_cleanup_0927["Whole-project<br/>cleanup pass<br/>✔ done · successful"]
    infra_fix_program["Defect fix program<br/>✔ done · successful ⚠"]
    infra_simplify_review["Simplification<br/>review (#167;44–#167;45)<br/>✔ done · successful"]
    infra_adr73{{"Promote or archive<br/>at verdict<br/>✔ done · n/a<br/>ext: meas-<br/>adr52-discipline"}}
    infra_simplify_batch1["Simplify batch 1<br/>(#167;49)<br/>✔ done · successful<br/>ext: meas-guard-41c"]
    infra_simplify_batch2["Simplify batches<br/>1b–3 (#167;50)<br/>✔ done · successful"]
    infra_restructure["Workspace<br/>restructure<br/>(ADR-0076)<br/>⏳ waiting"]
    infra_defect_recorded_not_fixed>"Recorded, not fixed<br/>(#167;3.7)<br/>⚠ open defect"]
    infra_inventory_merges["Inventory merges to<br/>main<br/>○ next"]
    infra_tech_tree_skill["tech-tree skill PR<br/>⛔ blocked<br/>ext: model-law-<br/>ledger"]
    infra_early_platform ~~~ infra_cleanup_0927
    infra_early_platform ~~~ infra_fix_program
    infra_early_platform ~~~ infra_simplify_review
    infra_early_platform ~~~ infra_restructure
    infra_mtu_floor ~~~ infra_cleanup_0927
    infra_mtu_floor ~~~ infra_fix_program
    infra_mtu_floor ~~~ infra_simplify_review
    infra_mtu_floor ~~~ infra_restructure
    infra_consolidation ~~~ infra_cleanup_0927
    infra_consolidation ~~~ infra_fix_program
    infra_consolidation ~~~ infra_simplify_review
    infra_consolidation ~~~ infra_restructure
    infra_net_seams ~~~ infra_cleanup_0927
    infra_net_seams ~~~ infra_fix_program
    infra_net_seams ~~~ infra_simplify_review
    infra_net_seams ~~~ infra_restructure
    infra_cleanup_0927 ~~~ infra_defect_recorded_not_fixed
    infra_cleanup_0927 ~~~ infra_inventory_merges
    infra_cleanup_0927 ~~~ infra_adr73
    infra_fix_program ~~~ infra_defect_recorded_not_fixed
    infra_fix_program ~~~ infra_inventory_merges
    infra_fix_program ~~~ infra_adr73
    infra_simplify_review ~~~ infra_defect_recorded_not_fixed
    infra_simplify_review ~~~ infra_inventory_merges
    infra_simplify_review ~~~ infra_adr73
    infra_restructure ~~~ infra_defect_recorded_not_fixed
    infra_restructure ~~~ infra_inventory_merges
    infra_restructure ~~~ infra_adr73
    infra_defect_recorded_not_fixed ~~~ infra_tech_tree_skill
    infra_defect_recorded_not_fixed ~~~ infra_simplify_batch1
    infra_inventory_merges ~~~ infra_tech_tree_skill
    infra_inventory_merges ~~~ infra_simplify_batch1
    infra_adr73 ~~~ infra_tech_tree_skill
    infra_adr73 ~~~ infra_simplify_batch1
    infra_tech_tree_skill ~~~ infra_simplify_batch2
    infra_simplify_batch1 ~~~ infra_simplify_batch2
    infra_fix_program -.->|⚠ qualified by| infra_defect_recorded_not_fixed
    infra_simplify_review --> infra_adr73
    infra_adr73 --> infra_simplify_batch1
    infra_simplify_batch1 --> infra_simplify_batch2
    infra_inventory_merges --> infra_tech_tree_skill
    linkStyle 36 stroke:#e69500,stroke-width:2px,stroke-dasharray:2 3,color:#a86400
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
    classDef userdec fill:#d9c2f0,stroke:#7b3fb5,color:#111
    classDef defect fill:#ffe0b2,stroke:#d84315,stroke-width:2px,color:#111
    classDef waiting fill:#e3f2fd,stroke:#1f6fc5,stroke-dasharray:5 5,color:#111
    class infra_early_platform,infra_mtu_floor,infra_consolidation,infra_net_seams,infra_cleanup_0927,infra_fix_program,infra_simplify_review,infra_simplify_batch1,infra_simplify_batch2 succ
    class infra_adr73 userdec
    class infra_restructure waiting
    class infra_defect_recorded_not_fixed defect
    class infra_inventory_merges next
    class infra_tech_tree_skill blocked
```

