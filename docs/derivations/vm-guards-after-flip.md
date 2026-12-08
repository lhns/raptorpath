# VM guards after the flip: one change per session (plan, 2026-12-08)

Owner rule (CLAUDE.md, 2026-12-08): one change per VM session, against main, scoring only what that change should move; the rest reported; full n and row lengths. This replaces VM batch 2 (`batch2-registration.md`, kept as the record: its host identity, the in-flight screen and the span-bound finding carry over).

**Base:** main (`12c2f850`; the flip alone, engine identical to `default-flip` `accbe909`). No rejoin, no T-send. When rejoin merges the base moves again; each branch below is a thin, linear stack of engine commits on main and rebases with `git rebase --onto <new main> <old main>`.

## Branches (engine only, each on main)

| branch | content | commits on main | claim |
|---|---|---|---|
| `vm-inflight` | the in-flight count fix (E15) and its host tests (`inflight-fix` `0ab56178` + `inflight-host` `3e0c7ea6`); `sim_truth`'s stall cell on main's `SIM_BLACKOUT` seam | 25 | behaviour change |
| `vm-cleanup` | the zero-behaviour cleanup and the sender CPU work: `bbr-gate-cleanup` without its switches, `recv-cleanup`'s refactors (not the span bound), the switch code from `bbr-gate-cleanup` and `sender-fixes` (all default off), the BOCD memo, the per-batch wire mirror, the persistent shutdown future, placement's reused buffer; the packer flush timer stays per-turn | 39 | zero behaviour with every switch off |
| `vm-switches` | `vm-cleanup` plus the switch gauges (`qidr`, `qnfs`, `qwa`, `fsp`, `tpc`, printed only with the switch on) | 40 | each switch a default-off arm |

The harness and the registrations are tools and docs on `vm-guards` (main plus `tools/l1` imported from the batch-2 work, plus these documents).

## Order (value and readiness)

| rank | change | value | readiness | registration |
|---|---|---|---|---|
| 1 | **the in-flight fix** | fixes a dishonest count (E15): main's `infl=` reads 0.11-0.14 of the outstanding source where the truth is about 1; placement's load term reads it at N ≥ 2 | screened on main (§ of its registration), IFD-ID and the count tests pass, host N = 2 effect read | `reg-inflight-main.md`, full |
| 2 | **the cleanup and sender CPU work** | CPU (the sender's hot path, the gate's turn, io_owner's layout), and it is the base the five switches sit on | host trace identity: Realtime identical; Bulk and Auto differ only by the sim seed draw of the deleted gain-cycle RNG (proven by a probe) | `reg-cleanup-cpu.md`, full |
| 3 | `RWM_HOFF_QWIN_AFTER` | the gate read a window one ack batch stale | gauge fires at every hint (sim `qwa` 387-6 864 moved ends per row) | after 2 merges |
| 4 | `RWM_BBRRS_IDLE_RESTART` | the sampler never restarted after an idle gap (an under-rate hidden by the max filter) | gauge fires (sim `qidr` 0-6 at Bulk and Auto, 20-38 at Realtime) | after 2 merges |
| 5 | `RWM_FATE_SPAN` | repair's fate set read the whole window, not the range generated over | fires on every Auto repair (sim) | after 2 merges |
| 6 | `RWM_TAPER_CADENCE` | retires a `use_packing`-keyed refresh (a no-mode-switch debt) | fires at Realtime only (sim `tpc` 1.20 M of 1.21 M calls) | after 2 merges; needs C at the Realtime preset |
| 7 | `RWM_BBRRS_PROBERTT_NOFULL` | Startup's full-bandwidth test inside ProbeRtt | fires in the sim only because the sim's legs stay in Startup; may be blind on the VM | last; may merge on its unit test |

- The switches come after the cleanup because their code is on `vm-cleanup`. Each is a default-off-arm session (form §6): B = main after the cleanup, Z = the switch off, G = the switch on; only its own gauge and the outcomes it should move are scored.
- Not in this plan: the reorder span bound (dropped: it wedges ρ < 1 after an outage, `batch2-registration.md` §13); the persistent packer `Sleep` (it moved Realtime decisions; a later default-off switch at most).
