# Seat calibration: draft registration (2026-12-03, DRAFT, not registered)

Question: do identical binaries, installed as separate seats and run in a rotating slot, read differently at c8 Auto, and does the randomised design (order and binary slot drawn per group) remove it? Motive: the aa5 / aa7 result (`aa-calibration-result.md` §8): the guard's statistic is exact, but two identical seats differed at c8 (family p 0.0489 exact on aa5, 0.0190 on aa7), cause unidentified (slot-bound or install-bound).

Form: `guard-offbulk.md` (offbulk-v2) §3.3 (same-binary check of record) and §4.5. Harness: `plan_seatcal.py`, `seatcal_score.py`, `loopdiag_seatcal.sh` (this branch, new files; hooks listed in §9). Analysis scripts and power simulation: `docs/l1-raw/seatcal/` (`power.py`, `power2.py`).

## 1. Binary and seats

- **One binary: e0207b507c97aed7e6fe8bbbc039168a3bfd640e95f1331c0c0995b6d3654f73** (the S build, commit 2f473d83). It is the binary aa5 and aa7 ran, so the calibration tests the observed anomaly itself and not a neighbour of it. The alternative, the stack BASE 9357557f, was rejected for two reasons: it prints no `ldm` gauge (the `ldm[2]` readout would be absent, and `ldm` > 0 at c8 is one of the anomaly's clues), and a different binary would leave open whether an effect found there is the one aa5 and aa7 saw. If an effect is found, repeating on 9357557f is one extra stage of the same plan (a hook, not part of this registration).
- **Six copies, K1 to K6**, installed from one source file with `install -m 0755 -o root -g root` to `<shm>/bin-K<i>/raptorpath`. Paths have equal length (aa5 §7: the seat paths were 34, 34 and 33 characters). Every copy's sha256 equals the pin above; any other value is `ABORT-SEAT`. All six are installed together, before the first row, and are not re-installed between the two parts.
- The copies are the only difference between arms. `[GATES]`, the driver line and the row env are identical for every arm (execution witness, §4).

## 2. Cell, rows and order

- **Cell:** A c8 Auto (`c8-100`, 600 MB, Auto hint, the off-Bulk A stage's cell spec; wire sampler on every row, as aa5).
- **Part 1, stage K1:** 12 groups × 6 copies = **72 rows**, 12 per copy. Group g = (seed 42 for even g, 7 for odd g; rep g // 2 + 1).
- **Order and slot (`order: randomised 20261204`).** Within a group the six copies run once each; the position in the group is the slot (1 to 6). The 12 group orders are two balanced 6 × 6 squares (Williams: every copy at every slot twice over 12 groups, every ordered neighbour pair twice), their symbols and the square order relabelled by a random permutation drawn from the registered seed 20261204. So copy and slot are crossed exactly, the order is randomised, and the first-order carry-over is balanced inside a group. (Review point: the stack worker's `order: randomised <seed>` may draw independent permutations per group, which gives the randomisation but not the exact balance. I register the relabelled Williams squares for the exact balance; the two agree in distribution over relabellings. To settle at review.)
- **Part 2, stage K2:** 12 groups × 2 arms = **24 rows** (two seats B and C), same cell, seeds 43 and 8 (even g seed 43, odd g seed 8; rep g // 2 + 1). Per group, the registered seed 20261204 draws (a) the arm order (B,C or C,B, six of each over the 12 groups, balanced) and (b) which two of K1 to K6 serve B and C (without replacement; the draw is of record in the ledger). A seat is a label: its file changes from group to group.
- Rows replaced once on a precondition-witness void (form §7, at most 4 slots per stage); a crash row is a finding and is never replaced.

## 3. What is read (Part 1)

Clauses, at A c8, on every row: `goodput`, `cpu_cli/GB`, `cpu_srv/GB`, `inorder_delay_mean`, `coded_share`, and the law gauge `ldm[2]`. Values: log for the first four, raw for coded share, log1p for `ldm[2]` (it spans 61 to 7 501 on one binary, aa5 §8). Each row's value is centred on its group's mean, which removes drift, seed and group effects before any test.

- **Between-copy test.** Statistic SS_copy = Σ over copies of (mean of the copy's 12 centred values)². The reference distribution is the design's randomisation: within each group, copy labels are reassigned uniformly (6!^12 labellings; 100 000 draws, seed 4141). One p per clause; the **family p** is the min-p over the six clauses calibrated on the same shared draws (the form's rank-minp construction), so that one number answers "any copy effect on any clause" at 0.05.
- **Between-slot test.** The same with slot (position in the group) labels reassigned within groups. Family p over the same six clauses.
- **Variance components** (reported, not tested): balanced method-of-moments estimates of σ_copy, σ_slot and σ_row from the centred values, per clause, in units of σ_row.
- **Power of the family p, by simulation** (`power.py`, `power2.py`; six clauses, row noise sd 1 plus a group effect that the centring removes; 300 and 150 simulations, so ± 0.05):

| copy sd as a multiple of σ_row | one clause, α = 0.05 | one clause, α = 0.05 / 6 | family p, effect on 1 clause | family p, effect on 3 clauses |
|---|---|---|---|---|
| 0 | 0.06 | 0.01 | 0.05 (by construction) | 0.05 |
| 0.5 | 0.72 | 0.49 | 0.55 | 0.89 |
| 0.9 | 0.95 | 0.88 | 0.87 | 0.99 |

  A real install effect that moves goodput, CPU and delay together is the three-clause column. The single-clause 0.5 × σ_row case (0.55) is the weak spot and is stated as such.
- **Reported beside:** the per-copy means of every clause; the copy × slot table of goodput; the wire sampler's window share per copy (the T-window reading) and the replacement count.

## 4. Execution witnesses (row voids)

Per row: bin_sha equals the pin and the copy's own path (`BINSHA.txt` names six lines); `[GATES]` byte-identical across rows; the sampler null check (≥ 10 samples, egress grew, TICK lines); `ldm[2]` > 0 on c8 rows (the gauge ran). The rehearsal smokes both stages (one row per copy at K1, one per arm at K2) and the null check; a sampler that writes nothing fails it.

## 5. Part 2: the A/A of record

24 rows, B against C, exact family p over the off-Bulk clause set at c8 (`goodput`, `cpu_cli/GB`, `cpu_srv/GB`, `inorder_delay_mean`, two-sided, with the coded share; ranked within seed), enumerating every labelling, not sampling (the stack worker's exact `rank_minp`; until it lands the scorer falls back to the 10 000-draw Monte Carlo and prints `p-method=MC`, which does not count as the record). **p ≤ 0.05 is a fail; p > 0.05 is a pass.** T-window is read and reported with the wrtt lag; it does not decide here.

## 6. Decision rules (before any row)

Part 1 reads two family p values (copy, slot). No re-draw and no added rows after any row is read.

| Part 1 reading | Meaning | Action |
|---|---|---|
| copy p > 0.05 and slot p > 0.05 | no copy or slot effect detectable (family power 0.55 to 0.99 for effects of 0.5 to 0.9 σ_row on 1 to 3 clauses) | aa5 / aa7 are read as draws of the statistic (aa5's exact p 0.0489 sits at the edge); Part 2 still decides the design |
| copy p ≤ 0.05 | **install-bound**: identical files read differently | the guard's seats must take their file from a per-group random draw (Part 2's design); the per-copy means name the clauses; Part 2 tests that the draw removes it |
| slot p ≤ 0.05 | **slot-bound**: the position in the group matters | slot is drawn per group (the K1 square); the guard's own tables must balance position; Part 2 tests it |
| both ≤ 0.05 | both | both actions |

Part 2: **pass** = the randomised design (order and file drawn per group) reads identical seats as identical at one draw; it is a draw, not a proof (a correct design fails 1 time in 20), and it is recorded as such, as the form §3.3 already says. **Fail** = the confound is not removed; the stack guard (and every guard on this form) does not ship with seats as it is until the cause is found; Part 1's table names the clause and Part 1's copy and slot p say which structure.

A Part 1 or Part 2 row set that is UNSCOREABLE (more than 4 voided slots, a TRUNCATED stage, an ABORT) reads UNSCOREABLE, never a pass.

## 7. Predictions

- Under no effect: copy and slot family p uniform on (0, 1]; Part 2 p > 0.05 with probability 0.95.
- Install-bound (aa7's goodput sign flip after a re-install): copy p small on goodput; the effect shows as differing per-copy means with no slot pattern.
- Slot-bound (aa5's `cpu_cli/GB` at 0.977): slot p small on `cpu_cli/GB` and `cpu_srv/GB`, with a monotone or alternating pattern over the six positions.
- `ldm[2]` separates seats by chance as often as the other clauses (aa5 P/B 0.0145, aa7 C/B 0.0125 are not found anomalous on their own: the gauge is noisy), so it is read, and it carries no veto.

## 8. Budget (aa5 and aa7 measured row times; the form's row-time convention)

- Rows: c8 rows took 54 to 58 s in aa5. K1 72 × 58 = 4 176 s, K2 24 × 58 = 1 392 s. Replacement allowance 600 s per stage.
- Session: install 260 s + tools tests (about 700 s, measured 11 to 12 min) + K1 4 776 s + K2 1 992 s ≈ 7 800 s (2.2 h) worst case; `LD_HARD` = launch + 3 h. The rehearsal 4 500 s in its own session (the three-seat builds are replaced by an install of the prebuilt binary; the rehearsal does not build). Total about 4 h under the 5 h cap.
- Never shorten rows or cut n.

## 9. Harness and tests (status)

New files: `plan_seatcal.py` (seats K1 to K6, the K1 and K2 tables with the randomised design and its balance counts, row specs, budget), `s_seatcal.py` (row parser: s_offbulk's reader with the copy and slot fields), `seatcal_score.py` (the tests of §3 and §5), `loopdiag_seatcal.sh` (the envelope; the stack's, with six seats of one sha), `test_plan_seatcal.py`, `test_seatcal_score.py`, `stub_rows_seatcal.py`. Hooks (the only edits to shared files): `loopdiag_run_all.sh` (the token `seatcal-1` and the CRLF guard line) and `loopdiag_battery.sh` (the plan names scK1, scK2 route to the new plan and parser). To do: build and stub-test in Docker; rehearse on the VM only after this registration passes review.

## 10. Open for review

1. The binary (e0207b50, §1) and whether a 9357557f stage is wanted in the same session.
2. Relabelled Williams squares or independent per-group permutations (§2).
3. "Slot" read as the position within the group; the file-per-seat draw in Part 2 is my reading of "binary slot".
4. The family min-p as the Part 1 decision statistic against per-clause α = 0.05 / 6 (§3).
5. Exact enumeration in Part 2 depends on the stack worker's commit (not on the branch yet).
