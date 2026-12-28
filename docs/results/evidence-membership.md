# evidence-membership: the packet threshold's evidence as a set (fix for `rec-defect-evidence-watermark`, 2026-12-22)

Host/Docker only. Branch `fix-evidence-membership` on github, 4 commits off main a1c56500, head e2fe49da. Not merged.
GitHub CI (`ci`, run 51096476097) on e2fe49da: **success**. `binid.yml` did not trigger. Its `paths:` filter lists only `clock.rs`, `sim.rs`, `test_seams.rs`,
`net/account.rs`, `transport/bbr_rs.rs`, `Cargo.toml` and the workflow itself, and this change touches none of them.
The fix commit still carries the `binid: expected-change` line.

Outputs: `evidence\evm\` (red-main.log, msim\ = main sims, fsim\ = fix sims + preset + deny + gates, preset-main\ +
preset-main.log, fix-lib-run2.log).

## 1. Red test (unit, fails on main)

`net::tests::packet_threshold_evidence_counts_a_passed_hole_once_delivered` (commit b40ba21a, main's API).
- **Setup.** Two legs; path 1 is every seq ≡ 3 (mod 4).
  - Snapshot A has 25 holes, so the gap cut (20) binds.
  - Snapshot B shows path-1 seqs 7..23 and 101..120 delivered. Seq 3 is lost.
- **Assertion.** Path-1 evidence = {7, 11, 15, 19, 23, 103, 107, 111, 115, 119} (passed holes, and the full extent of the
  last range), and the packet threshold fires for seq 3.
- **On main (b40ba21a):** `left: []`, `right: [7, 11, …, 119]`, FAILED (`evidence\evm\red-main.log`). It passes on the fix.
- **Sim witness on main (CI job `sim_resend_rules`, auto).**
  - Cells k2000 drops 2 and 3 resend a lost slow-leg (path-1) flight. They show `pt_resend=0` on main and 1 and 2 on the
    fix (section 4).
  - Caveat: no gauge separates which of the three changes made the difference: the passed-hole skip, the full extent past
    the last gap, or the fold ahead of the budget gate.
  - I made no dedicated seeded sim red test.

## 2. The fix (R2, as designed in feedback-law-3 section 4)

```text
   lost_pt(f)  ⇔  #{ q ∈ D : path(q) = p, q > m_f } ≥ 3
   D = ∪ over every dequeued gap report R of SACK(R) at full extent, less the seqs that had a resend when first folded
```

**Wire to fold.**
- `GapBatch` gains the report's SACK ranges as a 5th field. The tail sweep sends an empty one.
- `control_msg.rs` moves the already-owned `sack_ranges` into the batch, so there is no extra copy.

**Fold** (`recovery_laws.rs` `mp_ingest_evidence`, new type `EvidenceFolded`).
- Membership, not position. `folded` holds the merged intervals of seqs already seen, and only the uncovered parts of
  each range are walked.
- Each seq enters at most once and is inserted sorted into its original path's list.
- Re-folding, or a stale snapshot after a newer one, adds nothing (tested).

**Placement.** The fold runs inside `take_gap_batch`, through a new `on_dequeue` closure, on every dequeued batch.
That includes the batches coalescing discards, and it is ahead of the budget gate (pinned by a source test).

**Path-count gate on the fold removed.** The fold now runs whenever `pol.recov_mp`, at every N; the read stays inert at
N ≤ 1 through `mp_hole_ripe`. That leaves one fewer path-count branch, and all N = 1 preset cells are byte-identical
(section 4).

**Prune** (`mp_evidence_prune`, at the cumulative ack). It drops the per-path entries ≤ ack and folds [0, ack] into
`folded` as one interval, so stale reports below the ack are not re-folded.

**Conservative-evidence rule, now explicit (a decision I took, advisor-flagged).**
- A seq with a `nack_retx_at` record when it is first folded is not evidence, because its delivery may be the resend's.
- Main got this implicitly: every listed hole lay below the watermark. Pure membership would have counted resent seqs.
- Pinned by `packet_threshold_evidence_is_a_set_and_excludes_resent_seqs`.

**Memory and complexity.**
- **Memory.** `folded` holds one interval [0, ack] plus disjoint intervals in (ack, highest reported]. The per-path lists
  hold only `source_path_map` seqs above the ack. Both are bounded by the span from the ack to the highest seq sent,
  which is the same bound the lists had. No new constant.
- **Work per report.** O(R·log I) over at most `MAX_SACK_RANGES` ranges, plus O(log) per newly folded seq. Each seq is
  folded once per transfer, so there is no walk over the outstanding span.
- **ρ < 1.** No new branch. In EVICT the path map's floor is `win_start` rather than ack+1; seqs below the ack that are
  re-reported are already in `folded`.

**Unchanged.** Threshold 3, m_f, the time threshold, the snapshot-order law, the 20-gap cut on judging, and the budget
gate on judging.

**Behaviour notes.**
- The tail sweep used to "deliver" seq+1 through the one-seq-past-last-gap rule. That was an unproven fact; it now
  folds nothing.
- `mp_delivered_intervals` is deleted from the engine. Its only remaining reader was the bench model's store release,
  which keeps a local copy.

**Tests changed.**
- **Decision pin `recovery`** re-captured: 5d1ca0bb… (was 05e1c638…). The D7 input is now ranges, with resend and prune
  steps. The `snapver` digest is unchanged.
- **`the_gap_horizon_hides_young_holes_behind_old_losses`** (law-bypassed control) is scoped to the stall region
  (seqs ≥ 400). Under the fix, the bypassed machine also declares p1 seqs 71-87 at startup from stale snapshots.
  - Main's watermark hid these; the test's "no snapshot lists a young hole" premise was false there, and only the
    evidence blindness kept it green.
  - The shipped machine (law on) is clean: `the_law_declares_only_lost_seqs_under_report_reordering` passes.
- **`tests/common/recovery_model.rs`** now folds by membership over the report's SACK ranges (cap
  `MAX_SACK_RANGES`), with the same resend exclusion.
- **`recovery_bench` fixtures** re-pinned:

| clock | mix (time, fast) | retx | sweeps | p50 |
|---|---|---|---|---|
| wire, main | [70, 84] | 156 | 2 | 14 328 µs |
| wire, fix | [0, 154] | 155 | 1 | 13 416 µs |
| app-echo, main | [0, 154] | 154 | 1 | 14 776 µs |
| app-echo, fix | [0, 154] | 154 | 0 | 13 416 µs |

**Docs (formula first).**
- Paper §7.1: the formula gains the D line; new bullet "The delivered set is state, folded by membership"; the
  Conservative-evidence bullet is rewritten.
- Paper A.6: the D line.
- `dup-diag.md`, `perleg-clock-paper.md`, the D7 row of `shared-core-design.md`.
- **Ledger.** The evidence horizon is row **C02** (packet threshold and 20-gap horizon); **C01 is the time threshold**,
  so the node's "ledger: C01" is a mismatch. I amended C02.inputs. `render.py` and `render.py --check` are OK, and
  `tools/ci/ledger_check.py` is OK (the two K16/K17 warnings are pre-existing).

## 3. Checks (Docker, fresh volumes)

| check | result |
|---|---|
| red test | fails on main, passes on fix |
| lib tests, fix (`evidence\evm\fix-lib-run2.log`) | 846 passed, 2 failed (see below) |
| `recovery_bench`, `slack_bench` on the final commit e2fe49da | pass: 7 + 8 tests (CI builds these targets but does not run them) |
| `--lib gates` | 12/12 |
| `rho_deny_list`, `hint_deny_list` | both pass |
| CI sim job set, 21 targets, `--no-fail-fast` | all `ok` on main (a1c56500) and on fix |
| `sim_preset_identity`, `PRESET_SIM=1` | exit 0 on both |

The two lib failures are `transport::rcvbuf` and `rcvbuf_endpoint_tests`, `granted 425984 < floor 8000000`. They come
from the container's rmem_max and **fail identically on main** (`evidence\evm\msim\rcvbuf.log`); CI passes them.

**Docker note.** The shared Docker disk was at 97 % (about 3 GB free). My first parallel builds died with an `ld` Bus
error, so the jobs were re-run sequentially; nothing of others was touched.

## 4. Sim results, main vs fix

**sim_resend_rules, `pt_resend` per cell** (auto; k = injected loss position, drops = how many copies of it are dropped):

| cell (k, drops) | main | fix |
|---|---|---|
| 2000, 2 | 0 | **1** |
| 2000, 3 | 0 | **2** |
| 2500, 2 | 1 | 1 |
| 2500, 3 | 1 | **2** |
| 3000, 2 | 1 | 1 |
| 3000, 3 | 2 | 2 |
| **total** | **5** | **9** |

The packet threshold fires at least as often in every cell. The k2000 cells are lost path-1 (slow-leg) resends that
main never caught by pt.

**sim_preset_identity: which cells change.**
- **Byte-identical (21 of 27):** every N = 1 cell, every ρ < 1 (`rlt1`) cell, and all `_nodiag` cells.
- **Changed (6, all reliable N = 2), completion time main → fix:**

| cell | completion main | completion fix | Δ | trace lines main → fix |
|---|---|---|---|---|
| bulk_r1_n2_lossy | 0.510 s | 0.509 s | −0.001 s | 8 006 → 8 029 (+0.3 %) |
| bulk_r1_n2_c2 | 0.984 s | 0.985 s | +0.001 s | 42 304 → 42 438 (+0.3 %) |
| auto_r1_n2_lossy | 0.509 s | 0.506 s | −0.003 s | 8 095 → 8 176 (+1.0 %) |
| auto_r1_n2_c2 | 1.002 s | 0.998 s | −0.004 s | 42 601 → 42 863 (+0.6 %) |
| realtime_r1_n2_lossy | 0.583 s | 0.590 s | **+0.007 s (+1.2 %)** | 13 274 → 13 380 (+0.8 %) |
| realtime_r1_n2_c2 | 1.195 s | 1.202 s | **+0.007 s (+0.6 %)** | 63 586 → 63 663 (+0.1 %) |

- All six changed cells finish `client_ok`, and spare_bind is unchanged.
- **Possible regression (not diagnosed):** every changed cell sends more datagrams (trace lines +0.1-1.0 %), and the
  Realtime N = 2 cells also finish 7 ms later.
  - Extra datagrams could be extra resends, a spurious share of the added pt fires, or timing knock-on. The preset trace
    carries no retx or dup counters, so it cannot tell which.
  - It needs dup_src on VM rows before a merge.
- **resend_rules spurious-resend proxy.**
  - The flight count is drops + 1 in every cell on both arms: no extra flight for the dropped seq.
  - Resend gaps (ms, main → fix): k2000 61 → 57 and 60 → 56; k2500 72 → 69 and 32 → 13, but its third resend 38 → 52;
    k3000 unchanged.
  - The test runs only `hint=auto` cells.
- **Open, same class as resent seqs: FEC-recovered seqs.** The receiver inserts decoder-recovered seqs into
  `received_seqs` (`receiver.rs` ~901), so they are SACKed. The fold therefore counts them as delivered on their
  original path, although their original was lost.
  - Main had the same exposure for seqs folded above its watermark; the fix widens it.
  - Realtime carries the most repair, which could be connected to the Realtime cost above. Not checked.
  - Candidate rule, not built: exclude coded fills from D. That needs a receiver-side mark on the wire, so it would be
    its own change.

## 5. VM rows the proof needs (one change per session; no Bulk-only guard)

**Rows.** Off-Bulk (Auto and Realtime), reliable, N = 2 with asymmetric legs where the slow leg's packets get passed
while they are holes:
- two-auto and two-rt (5 ms / 25 ms one-way legs, the feedback-law rows);
- c8 (100 Mbit/5 ms + 20 Mbit/20 ms) at Auto;
- lossy (GE) variants, so the 20-gap cut binds;
- a Bulk row only as a no-regression control.
- n = 6 per arm against main. Full-length rows.

**Gauges.**
- **Executes witness:** `[DIAG]` fast/`mpd_fired_fast` (pt fires) and the fast-resend count. Per slow-leg flight, if
  the seam gauge is ported: `above` > 0 after the crossing.
- **Ground truth:** receiver `[RFA] dup_src`, read beside sender retx. `[SACKI]` ranges/reports gives the reach bound.

**Predictions (registered).**
1. pt fires rise on the slow leg (as in sim: 5 → 9 resends, and the bench wire mix 70/84 → 0/154). Time-channel fires
   on slow-leg holes fall.
2. Resend latency of real slow-leg losses falls from the time threshold (9/8 · SRTT_slow) toward about one slow-path
   skew. Bench p50: 14.3 → 13.4 ms.
3. Spurious resends (dup_src) do not rise. pt counts only delivered originals on the flight's own FIFO path, and resent
   seqs are excluded. A dup_src rise together with a pt rise would mean the exclusion is insufficient: a stop
   signal.
4. Goodput: SAME or better on Auto. Watch Realtime N = 2 for the sim's +0.6-1.2 % completion time.

## 6. Cleanup

- Containers dc-evm-{main,red,fixlib,msim,fsim} and volumes dctarget-evm-* are removed, and so are the src dirs.
- Worktree `evidence\wt-evm`, the local branch and the scratch scripts (`evm-*.py`, `evm-simtests.txt`, `evm\seq*.sh`) are
  removed; the branch stays on github.
