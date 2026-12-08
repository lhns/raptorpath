# VM guards after the flip: one change per session (plan, 2026-12-08)

Owner rule (CLAUDE.md, 2026-12-08): one change per VM session, against main, scoring only what that change should move; the rest reported; full n and row lengths. This replaces VM batch 2 (`batch2-registration.md`, kept as the record: its host identity, the in-flight screen and the span-bound finding carry over).

**Base:** main (`12c2f850`; the flip alone, engine identical to `default-flip` `accbe909`). No rejoin, no T-send. When rejoin merges the base moves again; each branch below is a thin, linear stack of engine commits on main and rebases with `git rebase --onto <new main> <old main>`.

## Branches (engine only, each on main; registration on the same branch)

| branch | content | commits on main | claim |
|---|---|---|---|
| `vm-cleanup-a` | segment A: `bbr-gate-cleanup` without its switches and `recv-cleanup`'s refactors (not the span bound) | 30 | zero behaviour |
| `vm-inflight` | the in-flight count fix (E15) and its host tests; `sim_truth`'s stall cell on main's `SIM_BLACKOUT` seam | 25 | behaviour change |
| `vm-cleanup` | segment A plus the sender CPU work and the switch code (all default off): the BOCD memo, the per-batch wire mirror, the persistent shutdown future, placement's reused buffer, the five switches' code; the packer flush timer stays per-turn | 41 | zero behaviour with every switch off |
| `vm-switches` | `vm-cleanup` plus the switch gauges (`qidr`, `qnfs`, `qwa`, `fsp`, `tpc`, printed only with the switch on) | 42 | each switch a default-off arm |

The shared harness is tools-only on `tools-to-main` (merged first).

## Order (value and readiness)

| rank | change | value | readiness | registration |
|---|---|---|---|---|
| 1 | **segment A, the cleanup** (`vm-cleanup-a`) | the base every later change sits on; the gate's turn and io_owner layout CPU | host identity on main: Realtime identical; Bulk and Auto differ only by the sim seed draw of the deleted bbr_rs gain-cycle RNG (a probe restoring that one draw reads 10 of 10 identical) | `reg-cleanup-a.md`, full (identity variant, CPU one-sided; one session, worst 14 470 s) |
| 2 | **the in-flight fix** (`vm-inflight`) | fixes a dishonest count (E15): main's `infl/sout` reads 0.09-0.14 where the truth is about 1; placement's load term reads it at N ≥ 2 | screened on main: the count tests and IFD-ID pass; infl/sout 1.03-1.05 at Auto; no reader acts at N = 1 (`atcwnd` 0); Realtime outcomes unchanged | `reg-inflight-main.md`, full (law variant; two sessions, worst 14 470 + 8 780 s) |
| 3 | **the sender CPU work** (`vm-cleanup` on main after 1) | the sender's hot path | host identity: identical to segment A at every hint (the persistent packer `Sleep` that moved Realtime is out) | `reg-cleanup-cpu.md`, drafted (identity variant, KCPU with stage D) |
| 4 | `RWM_HOFF_QWIN_AFTER` | the gate read a window one ack batch stale | gauge fires at every hint (sim `qwa` 387-6 864 moved ends per row) | after 3 merges |
| 5 | `RWM_BBRRS_IDLE_RESTART` | the sampler never restarted after an idle gap (an under-rate hidden by the max filter) | gauge fires (sim `qidr` 0-6 at Bulk and Auto, 20-38 at Realtime) | after 3 merges |
| 6 | `RWM_FATE_SPAN` | repair's fate set read the whole window, not the range generated over | fires on every Auto repair (sim) | after 3 merges |
| 7 | `RWM_TAPER_CADENCE` | retires a `use_packing`-keyed refresh (a no-mode-switch debt) | fires at Realtime only (sim `tpc` 1.20 M of 1.21 M calls) | after 3 merges; needs C at the Realtime preset |
| 8 | `RWM_BBRRS_PROBERTT_NOFULL` | Startup's full-bandwidth test inside ProbeRtt | fires in the sim only because the sim's legs stay in Startup; may be blind on the VM | last; may merge on its unit test |

- The switches come after change 3 because their code is on `vm-cleanup`. Each is a default-off-arm session (form §6): B = main after the cleanup, Z = the switch off, G = the switch on; only its own gauge and the outcomes it should move are scored.
- Not in this plan: the reorder span bound (dropped: it wedges ρ < 1 after an outage, `batch2-registration.md` §13); the persistent packer `Sleep` (it moved Realtime decisions; a later default-off switch at most).
