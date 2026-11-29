# Build B‴ (three-knobs-revision4.md §15): results, read with the registered rules (2026-11-29)

**Status: incomplete.** Claude Code stopped the chain for low memory on this host, twice: once at 6 runs, and again during the δ = 0.05 part. As instructed, it was not retried here.
- **What ran:** CTRL in full (12 runs) and 4 of the 6 registered B‴ seeds at δ = 0.05.
- **Not run:** C03 (δ = 0.03), MID, OVL, K-OV, WIT, and the three §15.7 cells (OVEND, FALSE, GE).
- **No claim of a win is made.** Per §15.7, that waits for the §15.7 cells.
- **To resume:** `CONFIRM_OUT=<store> python confirm_rev6.py --workers 1`, on a host with memory to spare (e.g. the Linux container). Stored runs are skipped.

**Where:** the Windows host, 1 worker, in a fresh store (§15.5). Driver: `confirm_rev6.py`.

## Outcome (2026-11-29, after the advisor's ruling; three-knobs-revision4.md §15.9)

**Cause confirmed, R6 refuted by the continuity gate, band open.**
- R6 measured "dominates" at δ = 0.05, as registered.
- It fails the owner's ±2 % continuity rule: up to 1.7× at T = 2 on this link, and about 5.5× in the CL drain.
- The remaining ~90 runs are not run.
- No bounded slope can close the band. The constant δ-elasticity needed past R5's onset ranges from 1.86 to tie at δ = 0.05 (T = 0.4) to 11.5 at δ = 0.03, and to ∞ as the onset approaches the reader's median point. It grows with c/(x̄ô) too: 336 at T = 2, δ = 0.1. A slope of 1.5 gives p50 0.191 s against 0.172 s. So the direction is closed.
- The δ = 0.05 reading paired the registered seeds 0–2 on both sides.

## Verdict so far

| part | registered | measured | reading |
|---|---|---|---|
| CTRL: B″ at δ = 0.05 against the no-queue arm | share −0.0055 ± 0.0005, p50 −0.053 ± 0.003 s (stop rule 1) | −0.00549, −0.0531 s | **reproduces §14.8**, so the fresh store is comparable |
| C05: B‴ at δ = 0.05 against the no-queue arm | share −0.0062 ± 0.002, p50 +0.017 ± 0.012 s, B‴ p50 0.155 s, word **dominates** | share −0.0064, p50 **+0.0168 s** [+0.0163, +0.0179] (bar 0.0086), B‴ p50 0.1555 s | **dominates**, every number in band |
| C05: B‴ against the engine-queue arm | dominates | share −0.0076, on time +0.80, p50 0.58 s better | **dominates** |
| R6's tail, w·(δt_ov − c) = c·ô | within 3 % (median) | median 0.53 %, max 2.8 % over 244 windows | in band |

- **The reading is the full registered one.** It pairs each seed with a baseline seed, so it uses min(B‴ seeds, rt seeds) = 3 seeds. Seeds 0–2 of B‴ are stored, and the 6-seed part would give the same reading.
- **The §12.1 absolutes are clean** on the 4 stored B‴ runs.
- **The onset clamp's bind gauge** (`onset_bind`) is 0.217–0.218 for both B″ (6 seeds) and B‴ (4 seeds): R6 leaves the onset where it was, as derived. The clamp binds over the first s_b ≈ 8.3 s of the overload, so it is not degenerate.
- **The store is in the session scratchpad and is not durable.** A rerun rebuilds it from the registered seeds.
- **So the row that read "worse" under B″ (−0.053 s) reads "dominates" under B‴ at δ = 0.05.** That is one cell, one link and a 40 s overload. Whether the band's lower part (predicted worse at δ = 0.03) and the mid-price and δ = 50 cells hold as predicted is not yet measured.
- **Costs and blockers recorded before this data (§15.7):**
  - R6's onset elasticity is unbounded on short paths, so it fails the project's ±2 % no-mode-switch gate (§15.7.3; corrected in §15.8: up to 1.7× on this link at T = 2 and about 5.5× in the CL drain, against the 1.47× step the gate exists to catch). That blocks adoption until E has a bound with provenance.
  - Its faster shed costs units when an overload ends (OVEND, predicted −742 units at δ = 0.05), and more under a false overload reading (FALSE, GE). None of these is run yet.

## CTRL (driver output, unedited)

### OV-long-c, B'' (delta = 0.05)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | resends | net_bind (mean) | repair credits removed (mean) | onset_t | y_max | w_min_over_c |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 9586 | 355353 | 3600.3 | 9.53 | 4.81 | 0.1730 |
| rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.8107 | 0.8101 | 147 | 95 | 45 | - | - | - | - | - |
| rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.8247 | 0.0418 | 147 | 95 | 14 | - | - | - | - | - |

Dominance (12.3), best finite-T point per build, paired steady window:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00549 [-0.00559, -0.00538] | -0.00549 [-0.00559, -0.00538] | -0.0531 [-0.0531, -0.0531] | worse |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.0067 [-0.00677, -0.00662] | 0.802 [0.802, 0.802] | 0.517 [0.517, 0.517] | dominates |

Levels against the stored-type arm's paired window (seed means):

| build | row | steady share | steady p50 | rt share | rt p50 |
|---|---|---|---|---|---|
| B'' | Bpp; lifetime T=0p4, hold 0 (S5) | 0.8027 | 0.2254 | 0.8082 | 0.1723 |

(CTRL: 12 runs in the part, 1326 s wall at 1 workers)


## C05 (read by the driver's reader from the stored runs; no new runs)

## C05: OV-long-c, B''' (delta = 0.05; read from 4 of 6 stored seeds, see above)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | resends | net_bind (mean) | repair credits removed (mean) | onset_t | y_max | w_min_over_c |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 9586 | 355353 | 3600.3 | 9.53 | 4.81 | 0.1730 |
| Bppp; lifetime T=0p4, hold 0 (S5) | 4 | 0.8086 | 0.8086 | 198 | 147 | 10076 | 354472 | 3577.6 | 9.54 | 4.74 | 0.0573 |
| rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.8107 | 0.8101 | 147 | 95 | 45 | - | - | - | - | - |
| rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.8247 | 0.0418 | 147 | 95 | 14 | - | - | - | - | - |

Dominance (12.3), best finite-T point per build, paired steady window:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00549 [-0.00559, -0.00538] | -0.00549 [-0.00559, -0.00538] | -0.0531 [-0.0531, -0.0531] | worse |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.0067 [-0.00677, -0.00662] | 0.802 [0.802, 0.802] | 0.517 [0.517, 0.517] | dominates |
| B''' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00636 [-0.00647, -0.00621] | -0.00636 [-0.00647, -0.00621] | 0.0168 [0.0163, 0.0179] | dominates |
| B''' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.00763 [-0.00766, -0.00756] | 0.801 [0.801, 0.802] | 0.584 [0.584, 0.584] | dominates |

Levels against the stored-type arm's paired window (seed means):

| build | row | steady share | steady p50 | rt share | rt p50 |
|---|---|---|---|---|---|
| B'' | Bpp; lifetime T=0p4, hold 0 (S5) | 0.8027 | 0.2254 | 0.8082 | 0.1723 |
| B''' | Bppp; lifetime T=0p4, hold 0 (S5) | 0.8018 | 0.1555 | 0.8082 | 0.1723 |

R6's tail (15.3): |w (delta t_ov - c) / (c o) - 1| per window past 1.05 s_b: 244 windows, median 0.0053, max 0.0282

