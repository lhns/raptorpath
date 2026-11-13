```mermaid
flowchart TB
    cod_block_pipeline["RaptorQ block FEC<br/>pipeline<br/>↷ superseded"]
    cod_mettle["METTLE swappable FEC<br/>backend<br/>✖ dead end"]
    cod_backend_switch["Mid-stream FEC<br/>backend switching<br/>✖ dead end"]
    cod_streaming_code["Streaming two-layer<br/>Realtime code<br/>↷ superseded"]
    cod_gf256_simd["SIMD GF(2^8) and<br/>gf256 crate<br/>✔ done · successful"]
    cod_rlc_all_profiles["Windowed RLC for<br/>every profile<br/>↷ superseded<br/>ext: rec-reliable-<br/>window"]
    cod_generation_coding["Generation cross-<br/>path fungible coding<br/>⏸ parked"]
    cod_coded_only_wire["Coded-only<br/>generation wire<br/>↷ superseded"]
    cod_systematic_wire["Systematic wire,<br/>sparse decoder<br/>✔ done · successful"]
    cod_fungible_window["Coded-only fungible<br/>window<br/>✖ dead end"]
    cod_fmtcp["FMTCP-class decode-<br/>on-total<br/>✖ dead end"]
    cod_legacy_rlc["Legacy sliding-<br/>window/generation<br/>decoders<br/>↷ superseded"]
    cod_unified_span["Unified span machine<br/>(ADR-0064)<br/>✔ done · successful"]
    cod_one_pipeline["One window pipeline<br/>(ADR-0069)<br/>✔ done · successful"]
    cod_wire_compact["Compact v5 DATA<br/>framing<br/>✔ done · very-successful"]
    cod_debug_stall["Decoder re-delivery<br/>stall fix (#167;31)<br/>✔ done · successful"]
    cod_user_generation_seat{{"Owner call: keep<br/>generation coding<br/>○ next"}}
    cod_block_pipeline ~~~ cod_gf256_simd
    cod_block_pipeline ~~~ cod_rlc_all_profiles
    cod_block_pipeline ~~~ cod_generation_coding
    cod_block_pipeline ~~~ cod_coded_only_wire
    cod_mettle ~~~ cod_gf256_simd
    cod_mettle ~~~ cod_rlc_all_profiles
    cod_mettle ~~~ cod_generation_coding
    cod_mettle ~~~ cod_coded_only_wire
    cod_backend_switch ~~~ cod_gf256_simd
    cod_backend_switch ~~~ cod_rlc_all_profiles
    cod_backend_switch ~~~ cod_generation_coding
    cod_backend_switch ~~~ cod_coded_only_wire
    cod_streaming_code ~~~ cod_gf256_simd
    cod_streaming_code ~~~ cod_rlc_all_profiles
    cod_streaming_code ~~~ cod_generation_coding
    cod_streaming_code ~~~ cod_coded_only_wire
    cod_gf256_simd ~~~ cod_fungible_window
    cod_gf256_simd ~~~ cod_fmtcp
    cod_gf256_simd ~~~ cod_legacy_rlc
    cod_gf256_simd ~~~ cod_wire_compact
    cod_rlc_all_profiles ~~~ cod_fungible_window
    cod_rlc_all_profiles ~~~ cod_fmtcp
    cod_rlc_all_profiles ~~~ cod_legacy_rlc
    cod_rlc_all_profiles ~~~ cod_wire_compact
    cod_generation_coding ~~~ cod_fungible_window
    cod_generation_coding ~~~ cod_fmtcp
    cod_generation_coding ~~~ cod_legacy_rlc
    cod_generation_coding ~~~ cod_wire_compact
    cod_coded_only_wire ~~~ cod_fungible_window
    cod_coded_only_wire ~~~ cod_fmtcp
    cod_coded_only_wire ~~~ cod_legacy_rlc
    cod_coded_only_wire ~~~ cod_wire_compact
    cod_fungible_window ~~~ cod_debug_stall
    cod_fungible_window ~~~ cod_systematic_wire
    cod_fungible_window ~~~ cod_user_generation_seat
    cod_fmtcp ~~~ cod_debug_stall
    cod_fmtcp ~~~ cod_systematic_wire
    cod_fmtcp ~~~ cod_user_generation_seat
    cod_legacy_rlc ~~~ cod_debug_stall
    cod_legacy_rlc ~~~ cod_systematic_wire
    cod_legacy_rlc ~~~ cod_user_generation_seat
    cod_wire_compact ~~~ cod_debug_stall
    cod_wire_compact ~~~ cod_systematic_wire
    cod_wire_compact ~~~ cod_user_generation_seat
    cod_debug_stall ~~~ cod_unified_span
    cod_systematic_wire ~~~ cod_unified_span
    cod_user_generation_seat ~~~ cod_unified_span
    cod_unified_span ~~~ cod_one_pipeline
    cod_block_pipeline -.->|replaced by| cod_one_pipeline
    cod_streaming_code -.->|replaced by| cod_unified_span
    cod_coded_only_wire -.->|replaced by| cod_systematic_wire
    cod_generation_coding --> cod_systematic_wire
    cod_legacy_rlc -.->|replaced by| cod_unified_span
    cod_systematic_wire --> cod_unified_span
    cod_unified_span --> cod_one_pipeline
    cod_generation_coding --> cod_user_generation_seat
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
    class cod_block_pipeline,cod_mettle,cod_backend_switch,cod_streaming_code,cod_rlc_all_profiles,cod_coded_only_wire,cod_fungible_window,cod_fmtcp,cod_legacy_rlc dead
    class cod_gf256_simd,cod_systematic_wire,cod_unified_span,cod_one_pipeline,cod_debug_stall succ
    class cod_generation_coding parked
    class cod_wire_compact vsucc
    class cod_user_generation_seat userdec
```

```mermaid
flowchart TB
    rec_early_arq["Early ACK, NACK and<br/>repair<br/>✔ done · successful"]
    rec_plost_sack["P_lost(t) mix and<br/>SACK WindowAck<br/>✔ done · unrated"]
    rec_bulk_arq["Bulk ARQ and batch<br/>acknowledgements<br/>✔ done · successful"]
    rec_reliable_window["Reliable window (RWM<br/>Phase A)<br/>✔ done · successful"]
    rec_fec_vs_arq["Proactive FEC versus<br/>ARQ frontier<br/>✔ done · unrated"]
    rec_proactive_repair["Proactive repair<br/>timing (3 arms)<br/>✖ dead end<br/>ext: cod-unified-<br/>span"]
    rec_per_path_clocks["Per-path recovery<br/>clocks (RECOV_MP)<br/>✔ done · successful ⚠"]
    rec_mp_serial["Global loss serials<br/>under striping<br/>↷ superseded"]
    rec_clock_candidates[/"Derived recovery-<br/>timing candidates (4<br/>arms)<br/>✖ dead end"/]
    rec_goal100["Recovery primitives<br/>and σ (goal #35;100)<br/>✔ done · successful"]
    rec_goal101[/"Recovery clock law<br/>family (4 arms)<br/>✖ dead end"/]
    rec_receiver_law[/"Receiver request law<br/>(Track C)<br/>✖ dead end<br/>ext: meas-wire-v8"/]
    rec_cost_ratio_decision{{"Cost-ratio decision<br/>(owner ruling)<br/>✔ done · n/a"}}
    rec_wire_v9["Wire v9 per-path<br/>sequence<br/>✔ done · successful"]
    rec_gap_horizon["Gap horizon lever B<br/>(#167;52)<br/>⏳ waiting<br/>ext: meas-guard-41c,<br/>cc-bbrrs-r1"]
    rec_snapver_filter["Stale gap reports,<br/>snapshot filter<br/>(#167;53)<br/>✔ done · successful ⚠"]
    rec_snapver_law[/"Snapshot-order<br/>filter as law<br/>⏳ waiting"/]
    rec_defect_qclk_clamp>"#91;QCLK#93; w_us pinned<br/>at clamp<br/>⚠ open defect"]
    rec_defect_hole_law>"c8 hole law never<br/>measured<br/>⚠ open defect"]
    rec_defect_refresh_input>"Hole refresh clock<br/>degenerate input<br/>⚠ open defect"]
    rec_p10a_repair_floor["Inner-feedback<br/>repair floor (P10a)<br/>✖ dead end"]
    rec_recov_sp["Singles hole<br/>suppression<br/>(RECOV_SP)<br/>⏸ parked"]
    rec_leverb_c1d_cost>"Lever B c1d<br/>duplicate cost<br/>⚠ open defect"]
    rec_defect_base_duplicates>"Main's duplicates<br/>mostly unexplained<br/>⚠ open defect"]
    rec_s54_session["#167;54: filter guard,<br/>store budget<br/>⛔ blocked<br/>ext: meas-<br/>guard-v2-impl,<br/>store-s54-budget"]
    rec_w0_leg_question["Retransmit leg<br/>choice with filter<br/>⛔ blocked<br/>ext: place-wdiv"]
    rec_leverb_guard["Lever-B guard v2,<br/>then merge<br/>⛔ blocked<br/>ext: meas-<br/>guard-v2-impl"]
    rec_recovery_timeouts[/"Recovery timeouts<br/>after store law<br/>⛔ blocked<br/>ext: store-engine-<br/>form-impl"/]
    rec_fix_wire_clock[/"Honest per-path wire<br/>clock<br/>○ next<br/>ext: model-law-<br/>ledger"/]
    rec_fix_pooled_clock[/"Per-path recovery<br/>clock, not pooled<br/>⛔ blocked"/]
    rec_fix_refresh_clock[/"Receiver refresh<br/>clock input<br/>⛔ blocked"/]
    rec_fix_cooldown[/"Retransmit cooldown<br/>on its leg<br/>⛔ blocked"/]
    rec_fix_time_threshold[/"Loss time threshold<br/>and age gate<br/>⛔ blocked"/]
    rec_fix_nack_throttle[/"NACK repair<br/>throttle: gauge,<br/>paper<br/>⛔ blocked"/]
    rec_early_arq ~~~ rec_fec_vs_arq
    rec_early_arq ~~~ rec_proactive_repair
    rec_early_arq ~~~ rec_per_path_clocks
    rec_early_arq ~~~ rec_mp_serial
    rec_plost_sack ~~~ rec_fec_vs_arq
    rec_plost_sack ~~~ rec_proactive_repair
    rec_plost_sack ~~~ rec_per_path_clocks
    rec_plost_sack ~~~ rec_mp_serial
    rec_bulk_arq ~~~ rec_fec_vs_arq
    rec_bulk_arq ~~~ rec_proactive_repair
    rec_bulk_arq ~~~ rec_per_path_clocks
    rec_bulk_arq ~~~ rec_mp_serial
    rec_reliable_window ~~~ rec_fec_vs_arq
    rec_reliable_window ~~~ rec_proactive_repair
    rec_reliable_window ~~~ rec_per_path_clocks
    rec_reliable_window ~~~ rec_mp_serial
    rec_fec_vs_arq ~~~ rec_clock_candidates
    rec_fec_vs_arq ~~~ rec_goal100
    rec_fec_vs_arq ~~~ rec_receiver_law
    rec_fec_vs_arq ~~~ rec_cost_ratio_decision
    rec_proactive_repair ~~~ rec_clock_candidates
    rec_proactive_repair ~~~ rec_goal100
    rec_proactive_repair ~~~ rec_receiver_law
    rec_proactive_repair ~~~ rec_cost_ratio_decision
    rec_per_path_clocks ~~~ rec_clock_candidates
    rec_per_path_clocks ~~~ rec_goal100
    rec_per_path_clocks ~~~ rec_receiver_law
    rec_per_path_clocks ~~~ rec_cost_ratio_decision
    rec_mp_serial ~~~ rec_clock_candidates
    rec_mp_serial ~~~ rec_goal100
    rec_mp_serial ~~~ rec_receiver_law
    rec_mp_serial ~~~ rec_cost_ratio_decision
    rec_clock_candidates ~~~ rec_wire_v9
    rec_clock_candidates ~~~ rec_gap_horizon
    rec_clock_candidates ~~~ rec_p10a_repair_floor
    rec_clock_candidates ~~~ rec_recov_sp
    rec_goal100 ~~~ rec_wire_v9
    rec_goal100 ~~~ rec_gap_horizon
    rec_goal100 ~~~ rec_p10a_repair_floor
    rec_goal100 ~~~ rec_recov_sp
    rec_receiver_law ~~~ rec_wire_v9
    rec_receiver_law ~~~ rec_gap_horizon
    rec_receiver_law ~~~ rec_p10a_repair_floor
    rec_receiver_law ~~~ rec_recov_sp
    rec_cost_ratio_decision ~~~ rec_wire_v9
    rec_cost_ratio_decision ~~~ rec_gap_horizon
    rec_cost_ratio_decision ~~~ rec_p10a_repair_floor
    rec_cost_ratio_decision ~~~ rec_recov_sp
    rec_wire_v9 ~~~ rec_fix_wire_clock
    rec_wire_v9 ~~~ rec_goal101
    rec_wire_v9 ~~~ rec_snapver_filter
    rec_wire_v9 ~~~ rec_defect_qclk_clamp
    rec_gap_horizon ~~~ rec_fix_wire_clock
    rec_gap_horizon ~~~ rec_goal101
    rec_gap_horizon ~~~ rec_snapver_filter
    rec_gap_horizon ~~~ rec_defect_qclk_clamp
    rec_p10a_repair_floor ~~~ rec_fix_wire_clock
    rec_p10a_repair_floor ~~~ rec_goal101
    rec_p10a_repair_floor ~~~ rec_snapver_filter
    rec_p10a_repair_floor ~~~ rec_defect_qclk_clamp
    rec_recov_sp ~~~ rec_fix_wire_clock
    rec_recov_sp ~~~ rec_goal101
    rec_recov_sp ~~~ rec_snapver_filter
    rec_recov_sp ~~~ rec_defect_qclk_clamp
    rec_fix_wire_clock ~~~ rec_fix_pooled_clock
    rec_fix_wire_clock ~~~ rec_fix_refresh_clock
    rec_fix_wire_clock ~~~ rec_fix_nack_throttle
    rec_fix_wire_clock ~~~ rec_snapver_law
    rec_goal101 ~~~ rec_fix_pooled_clock
    rec_goal101 ~~~ rec_fix_refresh_clock
    rec_goal101 ~~~ rec_fix_nack_throttle
    rec_goal101 ~~~ rec_snapver_law
    rec_snapver_filter ~~~ rec_fix_pooled_clock
    rec_snapver_filter ~~~ rec_fix_refresh_clock
    rec_snapver_filter ~~~ rec_fix_nack_throttle
    rec_snapver_filter ~~~ rec_snapver_law
    rec_defect_qclk_clamp ~~~ rec_fix_pooled_clock
    rec_defect_qclk_clamp ~~~ rec_fix_refresh_clock
    rec_defect_qclk_clamp ~~~ rec_fix_nack_throttle
    rec_defect_qclk_clamp ~~~ rec_snapver_law
    rec_fix_pooled_clock ~~~ rec_defect_hole_law
    rec_fix_pooled_clock ~~~ rec_defect_refresh_input
    rec_fix_pooled_clock ~~~ rec_leverb_c1d_cost
    rec_fix_pooled_clock ~~~ rec_defect_base_duplicates
    rec_fix_refresh_clock ~~~ rec_defect_hole_law
    rec_fix_refresh_clock ~~~ rec_defect_refresh_input
    rec_fix_refresh_clock ~~~ rec_leverb_c1d_cost
    rec_fix_refresh_clock ~~~ rec_defect_base_duplicates
    rec_fix_nack_throttle ~~~ rec_defect_hole_law
    rec_fix_nack_throttle ~~~ rec_defect_refresh_input
    rec_fix_nack_throttle ~~~ rec_leverb_c1d_cost
    rec_fix_nack_throttle ~~~ rec_defect_base_duplicates
    rec_snapver_law ~~~ rec_defect_hole_law
    rec_snapver_law ~~~ rec_defect_refresh_input
    rec_snapver_law ~~~ rec_leverb_c1d_cost
    rec_snapver_law ~~~ rec_defect_base_duplicates
    rec_defect_hole_law ~~~ rec_recovery_timeouts
    rec_defect_hole_law ~~~ rec_fix_cooldown
    rec_defect_hole_law ~~~ rec_fix_time_threshold
    rec_defect_hole_law ~~~ rec_s54_session
    rec_defect_refresh_input ~~~ rec_recovery_timeouts
    rec_defect_refresh_input ~~~ rec_fix_cooldown
    rec_defect_refresh_input ~~~ rec_fix_time_threshold
    rec_defect_refresh_input ~~~ rec_s54_session
    rec_leverb_c1d_cost ~~~ rec_recovery_timeouts
    rec_leverb_c1d_cost ~~~ rec_fix_cooldown
    rec_leverb_c1d_cost ~~~ rec_fix_time_threshold
    rec_leverb_c1d_cost ~~~ rec_s54_session
    rec_defect_base_duplicates ~~~ rec_recovery_timeouts
    rec_defect_base_duplicates ~~~ rec_fix_cooldown
    rec_defect_base_duplicates ~~~ rec_fix_time_threshold
    rec_defect_base_duplicates ~~~ rec_s54_session
    rec_recovery_timeouts ~~~ rec_w0_leg_question
    rec_recovery_timeouts ~~~ rec_leverb_guard
    rec_fix_cooldown ~~~ rec_w0_leg_question
    rec_fix_cooldown ~~~ rec_leverb_guard
    rec_fix_time_threshold ~~~ rec_w0_leg_question
    rec_fix_time_threshold ~~~ rec_leverb_guard
    rec_s54_session ~~~ rec_w0_leg_question
    rec_s54_session ~~~ rec_leverb_guard
    rec_per_path_clocks -.->|⚠ qualified by| rec_defect_qclk_clamp
    rec_per_path_clocks -.->|⚠ qualified by| rec_defect_hole_law
    rec_mp_serial -.->|replaced by| rec_wire_v9
    rec_goal100 --> rec_goal101
    rec_gap_horizon --> rec_snapver_filter
    rec_snapver_filter -.->|⚠ qualified by| rec_leverb_c1d_cost
    rec_snapver_filter --> rec_snapver_law
    rec_gap_horizon --> rec_defect_qclk_clamp
    rec_snapver_filter --> rec_defect_hole_law
    rec_snapver_filter --> rec_defect_refresh_input
    rec_snapver_filter --> rec_leverb_c1d_cost
    rec_snapver_filter --> rec_defect_base_duplicates
    rec_snapver_law --> rec_s54_session
    rec_s54_session --> rec_w0_leg_question
    rec_s54_session --> rec_leverb_guard
    rec_fix_pooled_clock --> rec_recovery_timeouts
    rec_fix_wire_clock --> rec_fix_pooled_clock
    rec_fix_wire_clock --> rec_fix_refresh_clock
    rec_fix_pooled_clock --> rec_fix_cooldown
    rec_fix_pooled_clock --> rec_fix_time_threshold
    rec_fix_wire_clock --> rec_fix_nack_throttle
    rec_s54_session -.->|then| rec_w0_leg_question
    rec_w0_leg_question -.->|then| rec_leverb_guard
    linkStyle 120,121,125 stroke:#e69500,stroke-width:2px,stroke-dasharray:2 3,color:#a86400
    linkStyle 141,142 stroke:#999,stroke-width:1px,color:#777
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
    class rec_early_arq,rec_bulk_arq,rec_reliable_window,rec_per_path_clocks,rec_goal100,rec_wire_v9,rec_snapver_filter succ
    class rec_plost_sack,rec_fec_vs_arq unrated
    class rec_proactive_repair,rec_mp_serial,rec_clock_candidates,rec_goal101,rec_receiver_law,rec_p10a_repair_floor dead
    class rec_cost_ratio_decision userdec
    class rec_gap_horizon,rec_snapver_law waiting
    class rec_defect_qclk_clamp,rec_defect_hole_law,rec_defect_refresh_input,rec_leverb_c1d_cost,rec_defect_base_duplicates defect
    class rec_recov_sp parked
    class rec_s54_session,rec_w0_leg_question,rec_leverb_guard,rec_recovery_timeouts,rec_fix_pooled_clock,rec_fix_refresh_clock,rec_fix_cooldown,rec_fix_time_threshold,rec_fix_nack_throttle blocked
    class rec_fix_wire_clock next
```

```mermaid
flowchart TB
    rate_ge_hmm[/"Gilbert-Elliott loss<br/>model (ADR-0023)<br/>✔ done · successful"/]
    rate_fec_rate_v1[/"BOCD FEC rate<br/>control (ADR-0050)<br/>✔ done · successful"/]
    rate_saturation_rstar[/"Saturation-aware r*<br/>and window<br/>✔ done · successful ⚠"/]
    rate_rstar_window_mass[/"r* window-mass<br/>provisioning<br/>(ADR-0063)<br/>✔ done · successful"/]
    rate_taper_r[/"Taper emission<br/>budget law<br/>✔ done · successful"/]
    rate_leading_taper["Leading-window taper<br/>emission<br/>↷ superseded<br/>ext: cod-unified-<br/>span"]
    rate_retention_is_rho{{"Retention is the ρ<br/>dial<br/>✔ done · n/a"}}
    rate_unified_shed[/"δ-honest overload<br/>shedding<br/>✔ done · successful<br/>ext: cod-unified-<br/>span"/]
    rate_est_cadence["Batched BOCD<br/>estimator cadence<br/>✔ done · very-successful ⚠<br/>ext: infra-defect-<br/>recorded-not-fixed"]
    rate_sender_truth_loss["Sender-truth loss<br/>estimator<br/>✖ dead end"]
    rate_r_battery["Funded coding at r #gt;<br/>0<br/>✖ dead end"]
    rate_dof_ledger[/"DoF ledger feedback<br/>leg (#167;39)<br/>⏸ parked"/]
    rate_dials_made_real["The dials made real<br/>✔ done · successful"]
    rate_defect_pfec>"P_fec truncation<br/>divergence<br/>⚠ open defect"]
    rate_user_rate_law{{"Owner calls on rate<br/>law<br/>⛔ blocked<br/>ext: model-paper-<br/>recon,<br/>meas-s51-session"}}
    rate_law_reconcile[/"Rate-law<br/>reconciliation (W22,<br/>W*)<br/>⛔ blocked<br/>ext:<br/>meas-s51-session"/]
    rate_fix_term_gauge["Rate-law term-win<br/>gauge<br/>⛔ blocked<br/>ext: rec-fix-wire-<br/>clock"]
    rate_fix_estimators[/"Loss estimator<br/>approximations<br/>⛔ blocked<br/>ext: rec-fix-wire-<br/>clock"/]
    rate_fix_rho_realtime[/"Low-latency and<br/>partial-reliability<br/>laws<br/>⛔ blocked<br/>ext: store-engine-<br/>form-impl, rec-fix-<br/>wire-clock +1"/]
    rate_ge_hmm ~~~ rate_leading_taper
    rate_ge_hmm ~~~ rate_retention_is_rho
    rate_ge_hmm ~~~ rate_sender_truth_loss
    rate_ge_hmm ~~~ rate_dials_made_real
    rate_fec_rate_v1 ~~~ rate_leading_taper
    rate_fec_rate_v1 ~~~ rate_retention_is_rho
    rate_fec_rate_v1 ~~~ rate_sender_truth_loss
    rate_fec_rate_v1 ~~~ rate_dials_made_real
    rate_saturation_rstar ~~~ rate_leading_taper
    rate_saturation_rstar ~~~ rate_retention_is_rho
    rate_saturation_rstar ~~~ rate_sender_truth_loss
    rate_saturation_rstar ~~~ rate_dials_made_real
    rate_taper_r ~~~ rate_leading_taper
    rate_taper_r ~~~ rate_retention_is_rho
    rate_taper_r ~~~ rate_sender_truth_loss
    rate_taper_r ~~~ rate_dials_made_real
    rate_leading_taper ~~~ rate_defect_pfec
    rate_leading_taper ~~~ rate_fix_estimators
    rate_leading_taper ~~~ rate_rstar_window_mass
    rate_leading_taper ~~~ rate_unified_shed
    rate_retention_is_rho ~~~ rate_defect_pfec
    rate_retention_is_rho ~~~ rate_fix_estimators
    rate_retention_is_rho ~~~ rate_rstar_window_mass
    rate_retention_is_rho ~~~ rate_unified_shed
    rate_sender_truth_loss ~~~ rate_defect_pfec
    rate_sender_truth_loss ~~~ rate_fix_estimators
    rate_sender_truth_loss ~~~ rate_rstar_window_mass
    rate_sender_truth_loss ~~~ rate_unified_shed
    rate_dials_made_real ~~~ rate_defect_pfec
    rate_dials_made_real ~~~ rate_fix_estimators
    rate_dials_made_real ~~~ rate_rstar_window_mass
    rate_dials_made_real ~~~ rate_unified_shed
    rate_defect_pfec ~~~ rate_est_cadence
    rate_defect_pfec ~~~ rate_r_battery
    rate_defect_pfec ~~~ rate_user_rate_law
    rate_defect_pfec ~~~ rate_fix_term_gauge
    rate_fix_estimators ~~~ rate_est_cadence
    rate_fix_estimators ~~~ rate_r_battery
    rate_fix_estimators ~~~ rate_user_rate_law
    rate_fix_estimators ~~~ rate_fix_term_gauge
    rate_rstar_window_mass ~~~ rate_est_cadence
    rate_rstar_window_mass ~~~ rate_r_battery
    rate_rstar_window_mass ~~~ rate_user_rate_law
    rate_rstar_window_mass ~~~ rate_fix_term_gauge
    rate_unified_shed ~~~ rate_est_cadence
    rate_unified_shed ~~~ rate_r_battery
    rate_unified_shed ~~~ rate_user_rate_law
    rate_unified_shed ~~~ rate_fix_term_gauge
    rate_est_cadence ~~~ rate_dof_ledger
    rate_est_cadence ~~~ rate_law_reconcile
    rate_r_battery ~~~ rate_dof_ledger
    rate_r_battery ~~~ rate_law_reconcile
    rate_user_rate_law ~~~ rate_dof_ledger
    rate_user_rate_law ~~~ rate_law_reconcile
    rate_fix_term_gauge ~~~ rate_dof_ledger
    rate_fix_term_gauge ~~~ rate_law_reconcile
    rate_dof_ledger ~~~ rate_fix_rho_realtime
    rate_law_reconcile ~~~ rate_fix_rho_realtime
    rate_saturation_rstar -.->|⚠ qualified by| rate_defect_pfec
    rate_ge_hmm --> rate_rstar_window_mass
    rate_fec_rate_v1 --> rate_rstar_window_mass
    rate_retention_is_rho --> rate_unified_shed
    rate_fec_rate_v1 --> rate_est_cadence
    rate_dials_made_real --> rate_r_battery
    rate_r_battery --> rate_dof_ledger
    rate_defect_pfec --> rate_user_rate_law
    rate_user_rate_law --> rate_law_reconcile
    rate_fix_estimators --> rate_fix_term_gauge
    rate_law_reconcile --> rate_fix_rho_realtime
    rate_fix_estimators --> rate_fix_rho_realtime
    linkStyle 58 stroke:#e69500,stroke-width:2px,stroke-dasharray:2 3,color:#a86400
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
    class rate_ge_hmm,rate_fec_rate_v1,rate_saturation_rstar,rate_rstar_window_mass,rate_taper_r,rate_unified_shed,rate_dials_made_real succ
    class rate_leading_taper,rate_sender_truth_loss,rate_r_battery dead
    class rate_retention_is_rho,rate_user_rate_law userdec
    class rate_est_cadence vsucc
    class rate_dof_ledger parked
    class rate_defect_pfec defect
    class rate_law_reconcile,rate_fix_term_gauge,rate_fix_estimators,rate_fix_rho_realtime blocked
```

```mermaid
flowchart TB
    store_xn_pool[/"Path-scaled pool ×N<br/>(STORE_PATHS)<br/>↷ superseded"/]
    store_percap_family["Per-path store<br/>accounts family (4<br/>arms)<br/>✖ dead end"]
    store_honest_cap_family[/"Honest floor-clock<br/>cap family (6 arms)<br/>✖ dead end"/]
    store_pool_anchor_flip["Composed cadence and<br/>pool-anchor flip<br/>✔ done · bad<br/>ext: rate-est-<br/>cadence"]
    store_sack_prune["SACK pruning of the<br/>store<br/>↷ superseded"]
    store_sack_release["SACK-clocked store<br/>release (ADR-0060)<br/>✔ done · successful"]
    store_sender_decoupling["Sender decoupling<br/>attempts (4 arms)<br/>✖ dead end"]
    store_anchor_hygiene[/"Anchor hygiene laws<br/>(ADR-0061)<br/>✔ done · successful ⚠<br/>ext: cc-defect-copa-<br/>minrtt"/]
    store_three_term[/"Three-term and<br/>composed caps (5<br/>arms)<br/>✖ dead end"/]
    store_cap_unification[/"Store-cap<br/>unification over<br/>live paths<br/>✔ done · mixed"/]
    store_honest_inputs["Honest inputs and<br/>O(1) anchor<br/>✔ done · successful"]
    store_sum_cap[/"Sum cap: ×N deletion<br/>(SUM_CAP)<br/>✔ done · successful ⚠"/]
    store_delta_cap[/"Derived setpoint 1 +<br/>q(δ)<br/>✔ done · very-successful ⚠"/]
    store_adr72_one_law[/"One store law<br/>(ADR-0072)<br/>✔ done · successful ⚠<br/>ext: meas-formula-<br/>first"/]
    store_input_search["Store-law input<br/>search (8 inputs)<br/>✖ dead end"]
    store_power_law[/"Power-seeking store<br/>law D<br/>✖ dead end"/]
    store_engine_form["Dispersion and<br/>oracle store law<br/>⏸ parked"]
    store_w1_who_limits[/"Who limits at each δ<br/>⏳ waiting<br/>ext: cc-bbrrs-r1"/]
    store_s54_budget["Store-budget test<br/>design (#167;54)<br/>⏳ waiting<br/>ext: rec-snapver-<br/>filter"]
    store_defect_cap_constant>"Store cap constant<br/>at c8<br/>⚠ open defect<br/>ext: rec-snapver-<br/>filter"]
    store_engine_form_guard[/"Store-law engine<br/>form guard<br/>⛔ blocked<br/>ext: meas-<br/>guard-v2-impl"/]
    store_s48c_session[/"δ seat diagnostic<br/>and guard (#167;48c)<br/>⛔ blocked<br/>ext:<br/>meas-s51-session,<br/>meas-guard-v2-impl"/]
    store_user_u1u3{{"Owner calls U1–U3<br/>○ next"}}
    store_engine_form_impl[/"Store-law engine<br/>form<br/>⛔ blocked<br/>ext: place-per-leg-<br/>impl, model-law-<br/>ledger"/]
    store_delta_seat[/"δ seat on the store<br/>⛔ blocked"/]
    store_fix_maxbw_minrtt[/"Honest rate and<br/>delay inputs<br/>⛔ blocked<br/>ext: model-law-<br/>ledger, cc-bbrrs-r2"/]
    store_xn_pool ~~~ store_sack_prune
    store_xn_pool ~~~ store_sack_release
    store_xn_pool ~~~ store_sender_decoupling
    store_xn_pool ~~~ store_anchor_hygiene
    store_percap_family ~~~ store_sack_prune
    store_percap_family ~~~ store_sack_release
    store_percap_family ~~~ store_sender_decoupling
    store_percap_family ~~~ store_anchor_hygiene
    store_honest_cap_family ~~~ store_sack_prune
    store_honest_cap_family ~~~ store_sack_release
    store_honest_cap_family ~~~ store_sender_decoupling
    store_honest_cap_family ~~~ store_anchor_hygiene
    store_pool_anchor_flip ~~~ store_sack_prune
    store_pool_anchor_flip ~~~ store_sack_release
    store_pool_anchor_flip ~~~ store_sender_decoupling
    store_pool_anchor_flip ~~~ store_anchor_hygiene
    store_sack_prune ~~~ store_three_term
    store_sack_prune ~~~ store_honest_inputs
    store_sack_prune ~~~ store_s54_budget
    store_sack_prune ~~~ store_defect_cap_constant
    store_sack_release ~~~ store_three_term
    store_sack_release ~~~ store_honest_inputs
    store_sack_release ~~~ store_s54_budget
    store_sack_release ~~~ store_defect_cap_constant
    store_sender_decoupling ~~~ store_three_term
    store_sender_decoupling ~~~ store_honest_inputs
    store_sender_decoupling ~~~ store_s54_budget
    store_sender_decoupling ~~~ store_defect_cap_constant
    store_anchor_hygiene ~~~ store_three_term
    store_anchor_hygiene ~~~ store_honest_inputs
    store_anchor_hygiene ~~~ store_s54_budget
    store_anchor_hygiene ~~~ store_defect_cap_constant
    store_three_term ~~~ store_fix_maxbw_minrtt
    store_three_term ~~~ store_cap_unification
    store_three_term ~~~ store_sum_cap
    store_honest_inputs ~~~ store_fix_maxbw_minrtt
    store_honest_inputs ~~~ store_cap_unification
    store_honest_inputs ~~~ store_sum_cap
    store_s54_budget ~~~ store_fix_maxbw_minrtt
    store_s54_budget ~~~ store_cap_unification
    store_s54_budget ~~~ store_sum_cap
    store_defect_cap_constant ~~~ store_fix_maxbw_minrtt
    store_defect_cap_constant ~~~ store_cap_unification
    store_defect_cap_constant ~~~ store_sum_cap
    store_fix_maxbw_minrtt ~~~ store_delta_cap
    store_cap_unification ~~~ store_delta_cap
    store_sum_cap ~~~ store_delta_cap
    store_delta_cap ~~~ store_adr72_one_law
    store_adr72_one_law ~~~ store_input_search
    store_input_search ~~~ store_power_law
    store_input_search ~~~ store_engine_form
    store_power_law ~~~ store_w1_who_limits
    store_engine_form ~~~ store_w1_who_limits
    store_w1_who_limits ~~~ store_user_u1u3
    store_user_u1u3 ~~~ store_engine_form_impl
    store_engine_form_impl ~~~ store_engine_form_guard
    store_engine_form_impl ~~~ store_delta_seat
    store_engine_form_guard ~~~ store_s48c_session
    store_delta_seat ~~~ store_s48c_session
    store_xn_pool -.->|replaced by| store_sum_cap
    store_sack_prune -.->|replaced by| store_sack_release
    store_sender_decoupling -.->|replaced by| store_percap_family
    store_anchor_hygiene -.->|⚠ qualified by| store_defect_cap_constant
    store_honest_inputs --> store_cap_unification
    store_xn_pool --> store_sum_cap
    store_sum_cap -.->|⚠ qualified by| store_defect_cap_constant
    store_sum_cap --> store_delta_cap
    store_delta_cap -.->|⚠ qualified by| store_defect_cap_constant
    store_delta_cap --> store_adr72_one_law
    store_adr72_one_law -.->|⚠ qualified by| store_defect_cap_constant
    store_adr72_one_law --> store_input_search
    store_input_search --> store_power_law
    store_input_search --> store_engine_form
    store_engine_form_impl --> store_engine_form_guard
    store_delta_seat --> store_s48c_session
    store_w1_who_limits --> store_user_u1u3
    store_user_u1u3 --> store_engine_form_impl
    store_fix_maxbw_minrtt --> store_engine_form_impl
    store_engine_form_impl --> store_delta_seat
    store_engine_form_guard -.->|then| store_s48c_session
    linkStyle 62,65,67,69 stroke:#e69500,stroke-width:2px,stroke-dasharray:2 3,color:#a86400
    linkStyle 79 stroke:#999,stroke-width:1px,color:#777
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
    class store_xn_pool,store_percap_family,store_honest_cap_family,store_sack_prune,store_sender_decoupling,store_three_term,store_input_search,store_power_law dead
    class store_pool_anchor_flip bad
    class store_sack_release,store_anchor_hygiene,store_honest_inputs,store_sum_cap,store_adr72_one_law succ
    class store_cap_unification mixed
    class store_delta_cap vsucc
    class store_engine_form parked
    class store_w1_who_limits,store_s54_budget waiting
    class store_defect_cap_constant defect
    class store_engine_form_guard,store_s48c_session,store_engine_form_impl,store_delta_seat,store_fix_maxbw_minrtt blocked
    class store_user_u1u3 userdec
```

```mermaid
flowchart TB
    place_marginal_cost[/"Marginal-cost<br/>placement law (RWM<br/>B)<br/>✔ done · successful<br/>ext: rec-reliable-<br/>window"/]
    place_daps["DAPS and rate<br/>estimator (4 arms)<br/>↷ superseded<br/>ext: store-anchor-<br/>hygiene"]
    place_slack["Place-slack<br/>✖ dead end"]
    place_stage2_battery["Placement battery<br/>(Track A)<br/>✔ done · successful<br/>ext: meas-wire-v8"]
    place_hol["Placement frontier<br/>term (PLACE_HOL)<br/>✖ dead end"]
    place_t_derived["Derived placement<br/>temperature<br/>✖ dead end"]
    place_wdiv["Derived diversity<br/>weight, leg choice<br/>⏳ waiting"]
    place_frozen_echo["Frozen app-echo srtt<br/>price<br/>↷ superseded"]
    place_wire_price["Wire-RTT placement<br/>price<br/>✔ done · successful<br/>ext: model-review-37"]
    place_per_leg_state["One per-leg state<br/>design<br/>⏳ waiting<br/>ext: infra-simplify-<br/>review"]
    place_submax_anchor["Sub-max quantile<br/>rate anchor<br/>✖ dead end"]
    place_path_event["Path event after<br/>promotion (#167;46)<br/>✔ done · unrated"]
    place_user_perleg_questions{{"Owner calls on per-<br/>leg design<br/>○ next"}}
    place_per_leg_impl["Per-leg state<br/>implementation<br/>⛔ blocked"]
    place_marginal_cost ~~~ place_wdiv
    place_marginal_cost ~~~ place_frozen_echo
    place_marginal_cost ~~~ place_wire_price
    place_marginal_cost ~~~ place_submax_anchor
    place_daps ~~~ place_wdiv
    place_daps ~~~ place_frozen_echo
    place_daps ~~~ place_wire_price
    place_daps ~~~ place_submax_anchor
    place_slack ~~~ place_wdiv
    place_slack ~~~ place_frozen_echo
    place_slack ~~~ place_wire_price
    place_slack ~~~ place_submax_anchor
    place_stage2_battery ~~~ place_wdiv
    place_stage2_battery ~~~ place_frozen_echo
    place_stage2_battery ~~~ place_wire_price
    place_stage2_battery ~~~ place_submax_anchor
    place_wdiv ~~~ place_hol
    place_wdiv ~~~ place_t_derived
    place_wdiv ~~~ place_per_leg_state
    place_wdiv ~~~ place_path_event
    place_frozen_echo ~~~ place_hol
    place_frozen_echo ~~~ place_t_derived
    place_frozen_echo ~~~ place_per_leg_state
    place_frozen_echo ~~~ place_path_event
    place_wire_price ~~~ place_hol
    place_wire_price ~~~ place_t_derived
    place_wire_price ~~~ place_per_leg_state
    place_wire_price ~~~ place_path_event
    place_submax_anchor ~~~ place_hol
    place_submax_anchor ~~~ place_t_derived
    place_submax_anchor ~~~ place_per_leg_state
    place_submax_anchor ~~~ place_path_event
    place_hol ~~~ place_user_perleg_questions
    place_t_derived ~~~ place_user_perleg_questions
    place_per_leg_state ~~~ place_user_perleg_questions
    place_path_event ~~~ place_user_perleg_questions
    place_user_perleg_questions ~~~ place_per_leg_impl
    place_stage2_battery --> place_hol
    place_stage2_battery --> place_t_derived
    place_frozen_echo -.->|replaced by| place_wire_price
    place_wire_price --> place_per_leg_state
    place_wire_price --> place_path_event
    place_per_leg_state --> place_user_perleg_questions
    place_user_perleg_questions --> place_per_leg_impl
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
    class place_marginal_cost,place_stage2_battery,place_wire_price succ
    class place_daps,place_slack,place_hol,place_t_derived,place_frozen_echo,place_submax_anchor dead
    class place_wdiv,place_per_leg_state waiting
    class place_path_event unrated
    class place_user_perleg_questions userdec
    class place_per_leg_impl blocked
```

```mermaid
flowchart TB
    cc_early_delay_cc["Delay-based CC<br/>replaces AIMD<br/>✔ done · unrated"]
    cc_copa_lite["Production Copa-lite<br/>port (P-series)<br/>✔ done · successful ⚠"]
    cc_copa_sole_substrate["Copa per path as<br/>substrate<br/>↷ superseded"]
    cc_cubic_substrate["Quinn stock Cubic<br/>substrate<br/>↷ superseded"]
    cc_copa_wire_signal["Copa wire signal,<br/>compete mode<br/>✔ done · successful"]
    cc_bbr_default["BBR as substrate<br/>default (ADR-0054)<br/>✔ done · successful ⚠"]
    cc_bbrrs_v1["bbr_rs v1 on shal8<br/>✔ done · unrated"]
    cc_adr68_fusion["Copa-BBR fusion<br/>(ADR-0068)<br/>⏸ parked"]
    cc_quinn_bbr_collapse>"Quinn BBR window<br/>collapse (#167;47)<br/>⚠ open defect<br/>ext: store-engine-<br/>form"]
    cc_bbrrs_r1["Fixed bbr_rs versus<br/>quinn BBR<br/>✔ done · bad ⚠<br/>ext: meas-guard-41c,<br/>meas-guard-v2"]
    cc_user_continue_bbrrs{{"Owner call: continue<br/>bbr_rs<br/>✔ done · n/a"}}
    cc_bbrrs_r2["bbr_rs round 2 fixes<br/>⏳ waiting"]
    cc_pacing_audit["Pacing-seam audit<br/>(W2)<br/>⏳ waiting"]
    cc_user_pacing_s3{{"Owner call: vendored<br/>pacing seam<br/>✔ done · n/a"}}
    cc_pacing_seam["Vendored quinn-proto<br/>pacing hook<br/>⏳ waiting"]
    cc_defect_copa_minrtt>"Copa min_rtt reads<br/>own queue<br/>⚠ open defect"]
    cc_s48d_session["#167;48d bbr_rs round 2<br/>⛔ blocked<br/>ext: perf-bbrrs-<br/>ring-fix, meas-<br/>guard-v2-impl"]
    cc_pacing_seam_reading["Pacing seam first<br/>reading<br/>⛔ blocked"]
    cc_user_adr68_direction{{"Owner call: ADR-0068<br/>direction<br/>○ next"}}
    cc_user_bbrrs_promotion{{"Owner call: bbr_rs<br/>promotion<br/>⛔ blocked"}}
    cc_copa_consumers["Copa consumers onto<br/>per-leg state<br/>⛔ blocked<br/>ext: place-per-leg-<br/>impl,<br/>meas-s51-session +1"]
    cc_bbrrs_promote["bbr_rs promotion<br/>(new ADR)<br/>⛔ blocked"]
    cc_hybrid["BBR/Copa hybrid<br/>build (ADR-0068)<br/>⏸ parked<br/>ext: meas-<br/>adversarial-cells-<br/>run"]
    cc_early_delay_cc ~~~ cc_bbr_default
    cc_early_delay_cc ~~~ cc_bbrrs_v1
    cc_early_delay_cc ~~~ cc_quinn_bbr_collapse
    cc_early_delay_cc ~~~ cc_defect_copa_minrtt
    cc_copa_lite ~~~ cc_bbr_default
    cc_copa_lite ~~~ cc_bbrrs_v1
    cc_copa_lite ~~~ cc_quinn_bbr_collapse
    cc_copa_lite ~~~ cc_defect_copa_minrtt
    cc_copa_sole_substrate ~~~ cc_bbr_default
    cc_copa_sole_substrate ~~~ cc_bbrrs_v1
    cc_copa_sole_substrate ~~~ cc_quinn_bbr_collapse
    cc_copa_sole_substrate ~~~ cc_defect_copa_minrtt
    cc_cubic_substrate ~~~ cc_bbr_default
    cc_cubic_substrate ~~~ cc_bbrrs_v1
    cc_cubic_substrate ~~~ cc_quinn_bbr_collapse
    cc_cubic_substrate ~~~ cc_defect_copa_minrtt
    cc_bbr_default ~~~ cc_copa_consumers
    cc_bbr_default ~~~ cc_copa_wire_signal
    cc_bbr_default ~~~ cc_bbrrs_r1
    cc_bbrrs_v1 ~~~ cc_copa_consumers
    cc_bbrrs_v1 ~~~ cc_copa_wire_signal
    cc_bbrrs_v1 ~~~ cc_bbrrs_r1
    cc_quinn_bbr_collapse ~~~ cc_copa_consumers
    cc_quinn_bbr_collapse ~~~ cc_copa_wire_signal
    cc_quinn_bbr_collapse ~~~ cc_bbrrs_r1
    cc_defect_copa_minrtt ~~~ cc_copa_consumers
    cc_defect_copa_minrtt ~~~ cc_copa_wire_signal
    cc_defect_copa_minrtt ~~~ cc_bbrrs_r1
    cc_copa_consumers ~~~ cc_adr68_fusion
    cc_copa_consumers ~~~ cc_user_continue_bbrrs
    cc_copa_wire_signal ~~~ cc_adr68_fusion
    cc_copa_wire_signal ~~~ cc_user_continue_bbrrs
    cc_bbrrs_r1 ~~~ cc_adr68_fusion
    cc_bbrrs_r1 ~~~ cc_user_continue_bbrrs
    cc_adr68_fusion ~~~ cc_bbrrs_r2
    cc_adr68_fusion ~~~ cc_pacing_audit
    cc_user_continue_bbrrs ~~~ cc_bbrrs_r2
    cc_user_continue_bbrrs ~~~ cc_pacing_audit
    cc_bbrrs_r2 ~~~ cc_user_pacing_s3
    cc_bbrrs_r2 ~~~ cc_s48d_session
    cc_bbrrs_r2 ~~~ cc_user_adr68_direction
    cc_pacing_audit ~~~ cc_user_pacing_s3
    cc_pacing_audit ~~~ cc_s48d_session
    cc_pacing_audit ~~~ cc_user_adr68_direction
    cc_user_pacing_s3 ~~~ cc_pacing_seam
    cc_user_pacing_s3 ~~~ cc_user_bbrrs_promotion
    cc_s48d_session ~~~ cc_pacing_seam
    cc_s48d_session ~~~ cc_user_bbrrs_promotion
    cc_user_adr68_direction ~~~ cc_pacing_seam
    cc_user_adr68_direction ~~~ cc_user_bbrrs_promotion
    cc_pacing_seam ~~~ cc_pacing_seam_reading
    cc_pacing_seam ~~~ cc_bbrrs_promote
    cc_user_bbrrs_promotion ~~~ cc_pacing_seam_reading
    cc_user_bbrrs_promotion ~~~ cc_bbrrs_promote
    cc_pacing_seam_reading ~~~ cc_hybrid
    cc_bbrrs_promote ~~~ cc_hybrid
    cc_copa_lite -.->|⚠ qualified by| cc_defect_copa_minrtt
    cc_copa_sole_substrate -.->|replaced by| cc_bbr_default
    cc_cubic_substrate -.->|replaced by| cc_bbr_default
    cc_copa_lite --> cc_copa_wire_signal
    cc_bbr_default -.->|⚠ qualified by| cc_quinn_bbr_collapse
    cc_bbr_default --> cc_adr68_fusion
    cc_copa_wire_signal --> cc_adr68_fusion
    cc_quinn_bbr_collapse --> cc_bbrrs_r1
    cc_bbrrs_v1 --> cc_bbrrs_r1
    cc_bbrrs_r1 --> cc_user_continue_bbrrs
    cc_user_continue_bbrrs --> cc_bbrrs_r2
    cc_adr68_fusion --> cc_pacing_audit
    cc_pacing_audit --> cc_user_pacing_s3
    cc_user_pacing_s3 --> cc_pacing_seam
    cc_bbrrs_r2 --> cc_pacing_seam
    cc_bbrrs_r2 --> cc_s48d_session
    cc_pacing_seam --> cc_pacing_seam_reading
    cc_pacing_audit --> cc_user_adr68_direction
    cc_s48d_session --> cc_user_bbrrs_promotion
    cc_user_bbrrs_promotion --> cc_bbrrs_promote
    cc_bbrrs_promote --> cc_hybrid
    cc_user_adr68_direction --> cc_hybrid
    cc_s48d_session -.->|then| cc_pacing_seam_reading
    linkStyle 56,60 stroke:#e69500,stroke-width:2px,stroke-dasharray:2 3,color:#a86400
    linkStyle 78 stroke:#999,stroke-width:1px,color:#777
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
    class cc_early_delay_cc,cc_bbrrs_v1 unrated
    class cc_copa_lite,cc_copa_wire_signal,cc_bbr_default succ
    class cc_copa_sole_substrate,cc_cubic_substrate dead
    class cc_adr68_fusion,cc_hybrid parked
    class cc_quinn_bbr_collapse,cc_defect_copa_minrtt defect
    class cc_bbrrs_r1 bad
    class cc_user_continue_bbrrs,cc_user_pacing_s3,cc_user_adr68_direction,cc_user_bbrrs_promotion userdec
    class cc_bbrrs_r2,cc_pacing_audit,cc_pacing_seam waiting
    class cc_s48d_session,cc_pacing_seam_reading,cc_copa_consumers,cc_bbrrs_promote blocked
```

```mermaid
flowchart TB
    perf_parallelisation["Engine or receiver<br/>parallelisation<br/>✖ dead end"]
    perf_emit_batch_v1["Emission batching,<br/>first attempt<br/>↷ superseded"]
    perf_ack_merge["One control datagram<br/>per message<br/>✔ done · very-successful"]
    perf_rcvbuf["Receive-buffer fix<br/>F-A (#167;7)<br/>✔ done · successful<br/>ext:<br/>meas-v4-verification"]
    perf_emit_batch_law0["Emission batching,<br/>Law 0 (#167;8)<br/>✔ done · very-successful<br/>ext: meas-gso-truth"]
    perf_quic_feeder["Per-path datagram<br/>feeder (#167;10)<br/>↷ superseded"]
    perf_threading_p0["Threading P0 thread<br/>budget (#167;9)<br/>✔ done · successful"]
    perf_threading_p1["Threading P1 defect<br/>fixes (#167;11)<br/>✔ done · successful"]
    perf_threading_p2a["Threading P2a logic<br/>actor (#167;12)<br/>✖ dead end"]
    perf_io_owner["Per-path I/O owner<br/>(Q1)<br/>✔ done · very-successful"]
    perf_sched_split["Scheduler split by<br/>direction (Q2)<br/>✔ done · successful"]
    perf_q3_investigation["Threading Q3 lock-<br/>free send<br/>✖ dead end"]
    perf_receiver_r1["Receiver per-<br/>datagram cost R1<br/>↷ superseded"]
    perf_receiver_r2["Receiver cost R2<br/>with floor fix<br/>✔ done · successful"]
    perf_threading_r3["Threading R3<br/>receiver re-profile<br/>↷ superseded"]
    perf_c8_lag["c8 client lag<br/>diagnosis<br/>✔ done · successful"]
    perf_incremental_sack["Incremental SACK<br/>marking (#167;28)<br/>✔ done · very-successful"]
    perf_decoder_prune["Decoder prune per<br/>drain (#167;32)<br/>✔ done · very-successful"]
    perf_receiver_followups["Receiver follow-ups<br/>(#167;35)<br/>✔ done · successful<br/>ext: cod-debug-stall"]
    perf_bbrrs_ns_cost["bbr_rs per-packet<br/>cost bench<br/>✔ done · unrated<br/>ext: cc-bbrrs-r1"]
    perf_bbrrs_ring_fix["bbr_rs send-record<br/>ring fix<br/>▶ in progress"]
    perf_fix_burst_bound[/"Emission burst bound<br/>derivation<br/>○ next<br/>ext: model-law-<br/>ledger"/]
    perf_parallelisation ~~~ perf_quic_feeder
    perf_parallelisation ~~~ perf_threading_p0
    perf_parallelisation ~~~ perf_threading_p1
    perf_parallelisation ~~~ perf_c8_lag
    perf_emit_batch_v1 ~~~ perf_quic_feeder
    perf_emit_batch_v1 ~~~ perf_threading_p0
    perf_emit_batch_v1 ~~~ perf_threading_p1
    perf_emit_batch_v1 ~~~ perf_c8_lag
    perf_ack_merge ~~~ perf_quic_feeder
    perf_ack_merge ~~~ perf_threading_p0
    perf_ack_merge ~~~ perf_threading_p1
    perf_ack_merge ~~~ perf_c8_lag
    perf_rcvbuf ~~~ perf_quic_feeder
    perf_rcvbuf ~~~ perf_threading_p0
    perf_rcvbuf ~~~ perf_threading_p1
    perf_rcvbuf ~~~ perf_c8_lag
    perf_quic_feeder ~~~ perf_bbrrs_ns_cost
    perf_quic_feeder ~~~ perf_fix_burst_bound
    perf_quic_feeder ~~~ perf_emit_batch_law0
    perf_quic_feeder ~~~ perf_threading_p2a
    perf_threading_p0 ~~~ perf_bbrrs_ns_cost
    perf_threading_p0 ~~~ perf_fix_burst_bound
    perf_threading_p0 ~~~ perf_emit_batch_law0
    perf_threading_p0 ~~~ perf_threading_p2a
    perf_threading_p1 ~~~ perf_bbrrs_ns_cost
    perf_threading_p1 ~~~ perf_fix_burst_bound
    perf_threading_p1 ~~~ perf_emit_batch_law0
    perf_threading_p1 ~~~ perf_threading_p2a
    perf_c8_lag ~~~ perf_bbrrs_ns_cost
    perf_c8_lag ~~~ perf_fix_burst_bound
    perf_c8_lag ~~~ perf_emit_batch_law0
    perf_c8_lag ~~~ perf_threading_p2a
    perf_bbrrs_ns_cost ~~~ perf_io_owner
    perf_bbrrs_ns_cost ~~~ perf_incremental_sack
    perf_bbrrs_ns_cost ~~~ perf_bbrrs_ring_fix
    perf_fix_burst_bound ~~~ perf_io_owner
    perf_fix_burst_bound ~~~ perf_incremental_sack
    perf_fix_burst_bound ~~~ perf_bbrrs_ring_fix
    perf_emit_batch_law0 ~~~ perf_io_owner
    perf_emit_batch_law0 ~~~ perf_incremental_sack
    perf_emit_batch_law0 ~~~ perf_bbrrs_ring_fix
    perf_threading_p2a ~~~ perf_io_owner
    perf_threading_p2a ~~~ perf_incremental_sack
    perf_threading_p2a ~~~ perf_bbrrs_ring_fix
    perf_io_owner ~~~ perf_sched_split
    perf_incremental_sack ~~~ perf_sched_split
    perf_bbrrs_ring_fix ~~~ perf_sched_split
    perf_sched_split ~~~ perf_q3_investigation
    perf_q3_investigation ~~~ perf_receiver_r1
    perf_receiver_r1 ~~~ perf_receiver_r2
    perf_receiver_r2 ~~~ perf_threading_r3
    perf_threading_r3 ~~~ perf_decoder_prune
    perf_decoder_prune ~~~ perf_receiver_followups
    perf_emit_batch_v1 -.->|replaced by| perf_emit_batch_law0
    perf_rcvbuf --> perf_emit_batch_law0
    perf_quic_feeder -.->|replaced by| perf_io_owner
    perf_threading_p0 --> perf_threading_p2a
    perf_threading_p1 --> perf_io_owner
    perf_io_owner --> perf_sched_split
    perf_sched_split --> perf_q3_investigation
    perf_q3_investigation --> perf_receiver_r1
    perf_receiver_r1 -.->|replaced by| perf_receiver_r2
    perf_receiver_r1 --> perf_receiver_r2
    perf_receiver_r2 --> perf_threading_r3
    perf_threading_r3 -.->|replaced by| perf_decoder_prune
    perf_c8_lag --> perf_incremental_sack
    perf_threading_r3 --> perf_decoder_prune
    perf_decoder_prune --> perf_receiver_followups
    perf_bbrrs_ns_cost --> perf_bbrrs_ring_fix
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
    class perf_parallelisation,perf_emit_batch_v1,perf_quic_feeder,perf_threading_p2a,perf_q3_investigation,perf_receiver_r1,perf_threading_r3 dead
    class perf_ack_merge,perf_emit_batch_law0,perf_io_owner,perf_incremental_sack,perf_decoder_prune vsucc
    class perf_rcvbuf,perf_threading_p0,perf_threading_p1,perf_sched_split,perf_receiver_r2,perf_c8_lag,perf_receiver_followups succ
    class perf_bbrrs_ns_cost unrated
    class perf_bbrrs_ring_fix inprog
    class perf_fix_burst_bound next
```

```mermaid
flowchart TB
    meas_l0_sim_bench["Netsim harness and<br/>ablation benches<br/>✔ done · unrated"]
    meas_adr51_scenarios["Canonical scenarios<br/>and goal gate<br/>✔ done · successful"]
    meas_l1_harness["L1 netns harness and<br/>baselines<br/>✔ done · unrated"]
    meas_l2_multipath["L2/L3 multipath and<br/>tail evaluation<br/>✔ done · unrated"]
    meas_c8_aggregation_arc["C8 heterogeneous<br/>aggregation arc<br/>↷ superseded<br/>ext: place-marginal-<br/>cost"]
    meas_gen_inert_era>"Generation-inert<br/>measurement era<br/>✔ fixed"]
    meas_regime_map["Hardware-honest<br/>regime map<br/>✔ done · unrated"]
    meas_adr52_discipline["L1 measurement<br/>discipline<br/>(ADR-0052)<br/>✔ done · successful"]
    meas_formula_first["Formula-first review<br/>(ADR-0070)<br/>✔ done · successful"]
    meas_pipeline_verification["Pipeline<br/>verification matrix<br/>✔ done · unrated"]
    meas_goal_0819["Era, latency-truth<br/>and c9 batteries<br/>✔ done · unrated"]
    meas_attribution_audit["Attribution audit D0<br/>✔ done · unrated"]
    meas_wire_v8["Stage-2 instruments<br/>and owed findings<br/>✔ done · successful ⚠"]
    meas_5h_cap{{"Owner rule: 5 h<br/>measurement cap<br/>✔ done · n/a"}}
    meas_gso_truth>"Per-datagram loss<br/>truth (GSO)<br/>✔ fixed"]
    meas_v4_verification["V4 verification of<br/>new main (#167;6)<br/>✔ done · successful<br/>ext: cod-one-<br/>pipeline"]
    meas_guard_41c["Rank-minp merge<br/>guard (#167;41c)<br/>✔ done · successful ⚠"]
    meas_harness_consolidation["Harness on main,<br/>rehearsal mode<br/>✔ done · successful"]
    meas_defect_rtp_floor>"Guard clause<br/>rtp_floor_p0<br/>measures drain<br/>⚠ open defect<br/>ext: rec-snapver-<br/>filter"]
    meas_guard_clause_dry["Guard clause dry run<br/>✔ done · successful"]
    meas_guard_v2{{"Merge guard v2<br/>accepted (#167;41d)<br/>✔ done · n/a"}}
    meas_defect_eta_witness>"ETA route and σ<br/>witness mismatch<br/>⚠ open defect"]
    meas_defect_c8_bimodal>"c8 control bimodal<br/>collapse<br/>⚠ open defect"]
    meas_defect_diag_rtp_ms>"#91;DIAG#93; rtp prints<br/>whole milliseconds<br/>⚠ open defect"]
    meas_guard_v2_impl["Guard v2<br/>implementation<br/>▶ in progress"]
    meas_s51_design["Off-Bulk benchmark<br/>design (#167;51)<br/>○ next"]
    meas_adversarial_cells_build["Adversarial cells:<br/>build and validate<br/>○ next"]
    meas_harness_robustness["Harness robustness<br/>for every plan<br/>○ next"]
    meas_guard_resolution["Guard CPU and lag<br/>resolution<br/>○ next"]
    meas_test_hygiene["Test hygiene fixes<br/>○ next"]
    meas_s51_session["Off-Bulk baseline<br/>and δ sweep<br/>⛔ blocked"]
    meas_adversarial_cells_run["Adversarial cells<br/>measured<br/>⛔ blocked"]
    meas_competitor_battery["Competitor battery<br/>⛔ blocked<br/>ext: cc-bbrrs-<br/>promote"]
    meas_progress_baseline["Cumulative progress<br/>benchmark<br/>○ next"]
    meas_fix_gauges_p3["Gauges for the<br/>remaining constants<br/>⛔ blocked<br/>ext: rate-fix-<br/>estimators, model-<br/>fix-paper-p2 +1"]
    meas_l0_sim_bench ~~~ meas_gen_inert_era
    meas_l0_sim_bench ~~~ meas_regime_map
    meas_l0_sim_bench ~~~ meas_adr52_discipline
    meas_l0_sim_bench ~~~ meas_formula_first
    meas_adr51_scenarios ~~~ meas_gen_inert_era
    meas_adr51_scenarios ~~~ meas_regime_map
    meas_adr51_scenarios ~~~ meas_adr52_discipline
    meas_adr51_scenarios ~~~ meas_formula_first
    meas_l2_multipath ~~~ meas_gen_inert_era
    meas_l2_multipath ~~~ meas_regime_map
    meas_l2_multipath ~~~ meas_adr52_discipline
    meas_l2_multipath ~~~ meas_formula_first
    meas_c8_aggregation_arc ~~~ meas_gen_inert_era
    meas_c8_aggregation_arc ~~~ meas_regime_map
    meas_c8_aggregation_arc ~~~ meas_adr52_discipline
    meas_c8_aggregation_arc ~~~ meas_formula_first
    meas_gen_inert_era ~~~ meas_pipeline_verification
    meas_gen_inert_era ~~~ meas_goal_0819
    meas_gen_inert_era ~~~ meas_attribution_audit
    meas_gen_inert_era ~~~ meas_wire_v8
    meas_regime_map ~~~ meas_pipeline_verification
    meas_regime_map ~~~ meas_goal_0819
    meas_regime_map ~~~ meas_attribution_audit
    meas_regime_map ~~~ meas_wire_v8
    meas_adr52_discipline ~~~ meas_pipeline_verification
    meas_adr52_discipline ~~~ meas_goal_0819
    meas_adr52_discipline ~~~ meas_attribution_audit
    meas_adr52_discipline ~~~ meas_wire_v8
    meas_formula_first ~~~ meas_pipeline_verification
    meas_formula_first ~~~ meas_goal_0819
    meas_formula_first ~~~ meas_attribution_audit
    meas_formula_first ~~~ meas_wire_v8
    meas_pipeline_verification ~~~ meas_5h_cap
    meas_pipeline_verification ~~~ meas_gso_truth
    meas_pipeline_verification ~~~ meas_v4_verification
    meas_pipeline_verification ~~~ meas_guard_41c
    meas_goal_0819 ~~~ meas_5h_cap
    meas_goal_0819 ~~~ meas_gso_truth
    meas_goal_0819 ~~~ meas_v4_verification
    meas_goal_0819 ~~~ meas_guard_41c
    meas_attribution_audit ~~~ meas_5h_cap
    meas_attribution_audit ~~~ meas_gso_truth
    meas_attribution_audit ~~~ meas_v4_verification
    meas_attribution_audit ~~~ meas_guard_41c
    meas_wire_v8 ~~~ meas_5h_cap
    meas_wire_v8 ~~~ meas_gso_truth
    meas_wire_v8 ~~~ meas_v4_verification
    meas_wire_v8 ~~~ meas_guard_41c
    meas_5h_cap ~~~ meas_harness_consolidation
    meas_5h_cap ~~~ meas_defect_rtp_floor
    meas_5h_cap ~~~ meas_defect_eta_witness
    meas_5h_cap ~~~ meas_defect_c8_bimodal
    meas_gso_truth ~~~ meas_harness_consolidation
    meas_gso_truth ~~~ meas_defect_rtp_floor
    meas_gso_truth ~~~ meas_defect_eta_witness
    meas_gso_truth ~~~ meas_defect_c8_bimodal
    meas_v4_verification ~~~ meas_harness_consolidation
    meas_v4_verification ~~~ meas_defect_rtp_floor
    meas_v4_verification ~~~ meas_defect_eta_witness
    meas_v4_verification ~~~ meas_defect_c8_bimodal
    meas_guard_41c ~~~ meas_harness_consolidation
    meas_guard_41c ~~~ meas_defect_rtp_floor
    meas_guard_41c ~~~ meas_defect_eta_witness
    meas_guard_41c ~~~ meas_defect_c8_bimodal
    meas_harness_consolidation ~~~ meas_defect_diag_rtp_ms
    meas_harness_consolidation ~~~ meas_adversarial_cells_build
    meas_harness_consolidation ~~~ meas_harness_robustness
    meas_harness_consolidation ~~~ meas_guard_resolution
    meas_defect_rtp_floor ~~~ meas_defect_diag_rtp_ms
    meas_defect_rtp_floor ~~~ meas_adversarial_cells_build
    meas_defect_rtp_floor ~~~ meas_harness_robustness
    meas_defect_rtp_floor ~~~ meas_guard_resolution
    meas_defect_eta_witness ~~~ meas_defect_diag_rtp_ms
    meas_defect_eta_witness ~~~ meas_adversarial_cells_build
    meas_defect_eta_witness ~~~ meas_harness_robustness
    meas_defect_eta_witness ~~~ meas_guard_resolution
    meas_defect_c8_bimodal ~~~ meas_defect_diag_rtp_ms
    meas_defect_c8_bimodal ~~~ meas_adversarial_cells_build
    meas_defect_c8_bimodal ~~~ meas_harness_robustness
    meas_defect_c8_bimodal ~~~ meas_guard_resolution
    meas_defect_diag_rtp_ms ~~~ meas_test_hygiene
    meas_defect_diag_rtp_ms ~~~ meas_competitor_battery
    meas_defect_diag_rtp_ms ~~~ meas_progress_baseline
    meas_defect_diag_rtp_ms ~~~ meas_l1_harness
    meas_adversarial_cells_build ~~~ meas_test_hygiene
    meas_adversarial_cells_build ~~~ meas_competitor_battery
    meas_adversarial_cells_build ~~~ meas_progress_baseline
    meas_adversarial_cells_build ~~~ meas_l1_harness
    meas_harness_robustness ~~~ meas_test_hygiene
    meas_harness_robustness ~~~ meas_competitor_battery
    meas_harness_robustness ~~~ meas_progress_baseline
    meas_harness_robustness ~~~ meas_l1_harness
    meas_guard_resolution ~~~ meas_test_hygiene
    meas_guard_resolution ~~~ meas_competitor_battery
    meas_guard_resolution ~~~ meas_progress_baseline
    meas_guard_resolution ~~~ meas_l1_harness
    meas_test_hygiene ~~~ meas_guard_clause_dry
    meas_test_hygiene ~~~ meas_adversarial_cells_run
    meas_competitor_battery ~~~ meas_guard_clause_dry
    meas_competitor_battery ~~~ meas_adversarial_cells_run
    meas_progress_baseline ~~~ meas_guard_clause_dry
    meas_progress_baseline ~~~ meas_adversarial_cells_run
    meas_l1_harness ~~~ meas_guard_clause_dry
    meas_l1_harness ~~~ meas_adversarial_cells_run
    meas_guard_clause_dry ~~~ meas_guard_v2
    meas_adversarial_cells_run ~~~ meas_guard_v2
    meas_guard_v2 ~~~ meas_guard_v2_impl
    meas_guard_v2 ~~~ meas_s51_design
    meas_guard_v2_impl ~~~ meas_s51_session
    meas_s51_design ~~~ meas_s51_session
    meas_s51_session ~~~ meas_fix_gauges_p3
    meas_adr51_scenarios --> meas_l1_harness
    meas_c8_aggregation_arc -.->|replaced by| meas_regime_map
    meas_wire_v8 -.->|⚠ qualified by| meas_defect_eta_witness
    meas_guard_41c -.->|⚠ qualified by| meas_guard_v2
    meas_defect_rtp_floor --> meas_guard_clause_dry
    meas_guard_clause_dry --> meas_guard_v2
    meas_guard_v2 --> meas_guard_v2_impl
    meas_guard_v2 --> meas_s51_design
    meas_s51_design --> meas_s51_session
    meas_adversarial_cells_build --> meas_adversarial_cells_run
    meas_s51_session --> meas_fix_gauges_p3
    meas_competitor_battery -.->|then| meas_progress_baseline
    linkStyle 113,114 stroke:#e69500,stroke-width:2px,stroke-dasharray:2 3,color:#a86400
    linkStyle 122 stroke:#999,stroke-width:1px,color:#777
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
    class meas_l0_sim_bench,meas_l1_harness,meas_l2_multipath,meas_regime_map,meas_pipeline_verification,meas_goal_0819,meas_attribution_audit unrated
    class meas_adr51_scenarios,meas_gen_inert_era,meas_adr52_discipline,meas_formula_first,meas_wire_v8,meas_gso_truth,meas_v4_verification,meas_guard_41c,meas_harness_consolidation,meas_guard_clause_dry succ
    class meas_c8_aggregation_arc dead
    class meas_5h_cap,meas_guard_v2 userdec
    class meas_defect_rtp_floor,meas_defect_eta_witness,meas_defect_c8_bimodal,meas_defect_diag_rtp_ms defect
    class meas_guard_v2_impl inprog
    class meas_s51_design,meas_adversarial_cells_build,meas_harness_robustness,meas_guard_resolution,meas_test_hygiene,meas_progress_baseline next
    class meas_s51_session,meas_adversarial_cells_run,meas_competitor_battery,meas_fix_gauges_p3 blocked
```

