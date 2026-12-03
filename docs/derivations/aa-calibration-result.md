# A/A calibration result: session offbulk-2 (S against S), 2026-12-03

Registration: `aa-calibration-registration.md` (2fb1943f; text unchanged). Plan: `tools/l1/aa_calibration_plan.md`.
Form: `guard-offbulk.md` (offbulk-v2). Rows, ledgers and host re-scores: `docs/l1-raw/aa5/`.

## 1. The registered verdict

**`GUARD-VERDICT-PARTIAL ABS-FAIL`.** The plan expected `IDENTICAL`.

- The VM's `guard-session.txt` and the host re-score agree on every line but line 1, which holds the registration path.
- The host ran `offbulk_guard.py score reg-aa.md A=a/ld.log --partial --rundir <run-copy>`, the session's own invocation (`loopdiag_offbulk.sh`).
- The `tools/l1` trees at 180b478b (the VM's) and 2fb1943f are byte-identical, so the two re-scores are one scorer.

| line | reading |
|---|---|
| `GUARD-AA` | seats=equal expect=IDENTICAL |
| `GUARD-ABS T-window` A c8 | **ABS-FAIL**: CAND rows 0.688..1.000, 3 of 12 below 0.90, allow 1. 3 > 2 × allow, and one row is below the 0.75 severe line |
| `GUARD-ABS T-loss` | IN-BAND at c2 and c8 on both arms (c8: BASE 0.990..1.011, CAND 0.973..1.009) |
| `GUARD-FAMILY` | 10 clauses, **p 0.0323**, argmin A/c8-100/goodput, confirm=pending, calibration=OWED |
| `GUARD-STAGE` law gauge `ldm<i>` | c2 BLIND; c8 INERT, p 0.2657: the gauge did not move |
| `GUARD-REPORT` | S−1 vs B p 0.2399 (IDENTICAL); S vs S−1 p 0.2480 (ABS-FAIL on the same T-window rows) |
| `GUARD-READOUT` | coded share and in-order delay at c2 and c8: ok (p2 0.20–0.55) |
| `GUARD-BASE-WITNESS` | IN-BAND (B median fed/truth 0.9999). Expected in an A/A (plan, last section) |

- **The family on its own reads `HOLD-CONFIRM`.** p 0.0323 ≤ 0.05 and there is no trade. The form's next step is the confirmation run of the argmin pool (A c8, 12 + 12, seeds 43 and 8). It is owed and was not run. `ABS-FAIL` takes precedence (form §4.4, row 1).
- **`OBFAMILY p=0.0300` against `GUARD-FAMILY p=0.0323`.** The stage scorer `s_offbulk.py` draws `LD_OB_NPERM` = 2 000 permutations; the guard draws 10 000. The `--partial` file is the record.

### What the form says this family p means

`guard-offbulk.md` §3.3 names a same-binary two-seat session as the check of record: "Its family p is the A/A reading, and one session is one draw." §4.5 (known limits) adds: "Its family p ≤ 0.05 shows a structural confound in the tables (position, drift), to be fixed before any guard. Its p > 0.05 shows no gross confound, not that the rate is 5 %."

Read as registered, identical seats at family p 0.0323 is that finding: a structural confound to be fixed before any guard on this form. **The calibration is not shown** (`calibration=OWED` stays).

What this session covers:
- **Stage A only**, with three seats on the S build, not BASE as two seats on all the core tables.
- **A c8 was scored, not held.** The registration lists A c8 (E06) as a held cell. Every seat is the build that fixes the loss feed, so `truth_check` read the cell IN-BAND and the guard scored it as an ordinary pool: five two-sided clauses, no T-loss-not-worse. A guard with B = main holds that cell, which makes it a one-sided veto pool with T-loss not worse. This session did not calibrate that form of the pool.

**Member gauges** (identity variant: the scorer prints no `GUARD-MEMBER` line; `host/gauges.*`).
- `ifd` > 0 on 12 of 12 c2 rows of every arm, and at c8 on 3 (B), 5 (P) and 5 (C) of 12.
- `ldm[2]` > 0 on 12 of 12 c8 rows of every arm, and on 0 of 12 at c2. That is why the law gauge reads BLIND at c2.
- The registered "ran > 0" conditions hold at c8 for `ldm` on every row. For `ifd` they hold on every c2 row but not on every c8 row.

## 2. Did the session run as registered?

- **Rows.** 72 rows: stage A, 12 groups × 2 cells × 3 arms, 12 per arm and cell. Every row is 600 MB, LIVE, rc 0 and not DNF. `OBVOIDS none`, no replacements, `STOPS-OB count=0`.
- **Row length.** Rows took 54–66 s (c8 54–58 s, c2 62–66 s). The stage battery took 4 416 s, 12:54:43–14:08:19Z, after the seat install at 12:43Z and the suites.
- **Why it was shorter than expected.** The plan's 8 420 s is the registered worst-case budget, not an expected time. Nothing was shortened and no cell is missing.
- **Seats identical.**
  - Every one of the 72 rows carries `bin_sha` e0207b50…6d3654f73. `BINSHA.txt` and the three binaries pulled from the run copy (not stored) hash to the same value.
  - Each seat was installed from offbulk-1's binary and checked against its pin (`all-era.txt`).
  - The `[GATES]` echo is byte-identical across all 144 client and server logs. Each cell's driver line is the same for every arm.
  - The P69ROW config fields (`gates_*`, `gate_*`, `header`, `plan69`, `store`, `cad*`, `pipe*`, `pool_info*`) are equal across arms; only `seat` differs (`host/armconfig.*`).
  - `LD_OB_ARM_ENV` applies to stage G only, which did not run.
- **The windowed truth reader read real rows.**
  - All 36 c8 rows have a `-wire.txt` sidecar with 72–85 leg-0 `WIRE` samples and 77–85 `TICK` lines.
  - Each sidecar's final cumulative leg-0 loss is 0.986–1.004 of the row's `[TRUTH]` `truth_lost_p0` (12 310–13 562 against 12 313–13 562; the sidecar's last sample can precede the row's end). The client's final fed `lfl0` is 0.994–1.000 of `truth_lost_p0` (`host/witness.*`).
  - On the VM, `s_offbulk.py` derives the `twin_*` fields that the guard scores from `<row>-c.log` and `<row>-wire.txt`.
  - The host re-read all 36 rows from the raw logs with `offbulk_windows.windows`. Share, qualifying and total windows, diluted windows and the wrtt share equal the ledger's on 36 of 36 rows (`host/rewindow.*`).

## 3. The family, per clause (S = CAND against B, two-sided, as registered)

q is the clause's resolution: the guard's d80, the q95 of the relative median shift over half-per-seed splits of B. "Without" is the family p with that clause removed (same statistic and RNG seed; post hoc, `host/clauses.*`). The tolerances are `reg-handoff-gate.md` §17.5's median bands, which the form prints beside p and which decide nothing.

| clause | p | q (d80) | S/B median | \|S/B − 1\| / q | family p without it | §17.5 band |
|---|---|---|---|---|---|---|
| c2 goodput | 0.5323 | 0.0060 | 0.9972 | 0.47 | 0.0296 | ±1.5 % |
| c2 cpu_cli/GB | 1.0000 | 0.0513 | 1.0098 | 0.19 | 0.0309 | none (twin spread about 6 %) |
| c2 cpu_srv/GB | 0.6667 | 0.0632 | 1.0134 | 0.21 | 0.0309 | none |
| c2 inorder_delay_mean | 0.4640 | 0.0279 | 1.0068 | 0.24 | 0.0289 | ±25 % |
| c2 coded_share | 0.6043 | 0.0399 | 1.0155 | 0.39 | 0.0310 | ±25 % or ±0.005 |
| **c8 goodput** | **0.0044** | 0.0075 | **1.0075** | **1.01** | **0.3793** | ±1.5 % |
| c8 cpu_cli/GB | 0.0772 | 0.0355 | 0.9772 | 0.64 | 0.0283 | none |
| c8 cpu_srv/GB | 0.8587 | 0.0859 | 1.0001 | 0.00 | 0.0285 | none |
| c8 inorder_delay_mean | 0.1534 | 0.3415 | 0.8455 | 0.45 | 0.0294 | ±25 % |
| c8 coded_share | 0.2934 | 0.0187 | 0.9939 | 0.33 | 0.0287 | ±25 % or ±0.005 |

- **One clause carries the family.** c8 goodput: CAND 0.75 % above B, exactly one q, at p 0.0044. Without it the family reads 0.379. No other clause is below p 0.07.
- **The shift sits inside every median band.** The ±1.5 % band would not flag it; the rank statistic does, as designed (§3.1 reason 4).
- **c8 delay's q (34 %) is wider than its ±25 % band.** The band lies inside one arm's own spread there, as §3.1 reason 2 said.
- **q depends on which arm is the base.** c8 delay q is 0.34 against B and 0.08 against P (S vs S−1).
- **The other pairs show no such shift.** P against B: c8 goodput 0.9996, p 0.61. C against P: 1.0080, p 0.10.

**Post hoc: the form's structured splits.** These are not the registered reading and cannot replace it (`host/position.*`).
- The rotation puts each arm at each position 4 times per cell.
- c8 goodput medians by position read 90.13, 90.12 and 90.10 Mbit/s: no position effect.
- First half against second half of the session: B 89.76/89.89, C 90.47/90.66, P 89.76/89.94. No drift.
- C is the highest arm at every position.
- So these splits locate no confound at c8. The C seat's shift is an observation, not an explanation. (At c2 the review found a position effect; see §8.)
- **Both findings sit on the CAND seat.** The goodput shift and all three low T-window rows (§4) are on C. The seats differ only in their install path and their position in the rotation table, which is balanced.

## 4. The plan's four readouts (§ "What is read from it")

1. **False-fail rate of the quantifier.**
   - 3 of 36 S rows read below 0.90 (8.3 %; the resolution is 1/36 ≈ 2.8 %). By arm: B 0, P 0, C 3. One row (C, seed 42 rep 3, 0.6875) is below the 0.75 severe line. No row is UNREAD.
   - Per arm at n = 12 (allow 1), B and P read IN-BAND and C reads ABS-FAIL: one false ABS-FAIL in three identical arms.
   - The confirmation path's rate (HOLD cases that clear) is **unread**: no arm read HOLD.
   - All three low rows fall on one arm. That has chance 3 × C(12,3) / C(36,3) ≈ 0.09 if the low rows were independent of the arm, so the clustering is not evidence of a seat effect.
   - A binomial model at 1/12 per row is a model, not a reading: it gives HOLD or worse for about 26 % of 12-row arms and three or more low rows for about 7 %.
2. **rtt against wrtt.**
   - The scored lag is the leg-0 rtt, 350–422 ms. With wrtt (73–196 ms) as the lag, the 36 shares read mean 0.979, sd 0.042, min 0.867, against mean 0.964, sd 0.062, min 0.688 with rtt.
   - wrtt also has 3 of 36 below 0.90 (C 2, P 1), but none below 0.75.
   - **wrtt reads tighter on the standard deviation** (the plan names no measure): 0.042 against 0.062. Without the one severe row the gap is 0.037 against 0.040 (`host/gauges.*`).
   - So the plan's rule ("the lag that gives the tighter distribution is the one the clause keeps") points to wrtt. The margin rests mostly on one row, and 36 rows do not settle it.
   - Counterfactual, not scored: under wrtt the C arm would read HOLD (2 low rows, none severe), not ABS-FAIL.
3. **Dilution and coverage.**
   - 195 of 933 windows (21 %) are diluted (> 2 %), 2–12 per row.
   - Qualifying windows per row: 14–24 of 25–27. Minimum coverage is 0.538 (C, seed 42 rep 4), against the 0.5 floor.
   - 5 qualifying windows and 0.5 coverage are reachable on every row, but the coverage margin is thin.
4. **Sampler period and alignment.**
   - The measured period is 0.624–0.672 s (median 0.645). The requested interval is 0.5 s: `perf_rwm_c.sh` passes `RWM_WIRE_SAMPLE_S`, default 0.5, and the battery clears that variable (`-u RWM_WIRE_SAMPLE_S`).
   - The 0.1 s in the plan is the offline cadence test's interval. Its line is kept in `parser-test.log`: "leg 0: 20, leg 1: 20 samples in 4.5 s at 0.1 s".
   - No row is UNREAD for alignment or any other reason.

**Grain.** A row's share moves in steps of 1/nq, about 0.05 at 20 qualifying windows. So 0.90 means two windows out of band, and B has a row at exactly 0.9000.

## 5. What this implies

- **The off-Bulk guard's thresholds.**
  - The windowed clause as registered (rtt lag, 0.90, allowance ceil(n/12)) false-failed one of three identical arms.
  - wrtt is the lag the plan's rule keeps. The share threshold and allowance need re-deriving against 3 of 36 low rows and the 1/nq grain before any batch session scores T-window.
  - These are changes for the next registration, not for this verdict.
- **The family.** A two-seat family p ≤ 0.05 is, by the form's own words, a confound to fix before any guard. Locating it, running the registered confirmation of A c8, or drawing again are coordinator decisions.
- **`reg-bbr-stack-promotion.md`** lists "the offbulk-2 A/A read" as owed before VM contact. This is that read, and it does not clear.
  - The stack's family is one-sided (S worse), so this session's direction (CAND higher goodput) would not have flagged it. The same shift the other way would have.
  - With B = main, the stack's A c8 is a held veto pool, which this session did not exercise (§1).
  - T-window is not one of the stack's clauses. Its A8 (T-loss, row average) read IN-BAND on every arm here.

`guard-offbulk.md` and `reg-bbr-stack-promotion.md` are on main; this branch carries the harness-offbulk tree.

## 6. Seat check (stored rows only, post hoc)

The coordinator asked whether the effect is bound to the CAND seat or to the draw. Analysis files: `host/seat_rows.*` and `host/seat_order.*`.

**One event or two?** Two, as far as these rows show.
- The three low T-window rows are not the high-goodput rows. Within C (12 rows) they rank 3rd, 4th and 8th on goodput.
- Without them, C against B on c8 goodput still reads S/B 1.0072, stratified p 0.030 (12 rows: p 0.0054 on this one clause).
- Without B's lowest row (s7 r2, 86.73 Mbit/s, 3.4 % under B's median), C against B reads p 0.0094.
- So the goodput shift does not come from the T-window rows, and it does not come from one B outlier.

**What the seat changes.**
- **On disk.** The seat selects only the binary file: `/dev/shm/ldaa5/bin-<SEAT>/raptorpath`, installed by `install -m 0755 -o root` from the same source (`loopdiag_offbulk.sh`). The path is 34 characters for BASE and CAND and 33 for MID. The three files have equal sha256.
- **At run time.** `loopdiag_battery.sh` passes the path as `RWM_BIN`. `perf_rwm_c.sh` executes it in both netns as `$BIN perf --server` and `$BIN perf --client`.
- **Everything else is the same for every arm** (`plan_offbulk.py armspec obA`):
  - row env: 600 MB, timeout 200, hint auto, plus `RWM_WIRE_SAMPLE=1` at c8 on every arm;
  - netns `rp-cli` / `rp-srv`, server port 7000, client source port kernel-chosen (`:0`) per row;
  - log and temp paths;
  - no affinity, `taskset` or `nice` anywhere in the driver.
- The `[GATES]` echoes and the row config fields are equal (§2). The shm path and file are the only per-seat state.

**Start order is a carry-over confound.**
- `plan69.table` rotates the arms cyclically within a cell (P, C, B, then C, B, P, then B, P, C). Every arm takes every position 4 times, but **each arm always has the same predecessor**. At c8: C follows P on 8 of 12 rows (the other 4 follow B at c2), B follows C (8), P follows B (8).
- Any carry-over from the previous row is therefore confounded with the seat. Examples: leftover netns queue or qdisc state, page cache, CPU frequency, or the previous row's drain. These rows cannot separate "C seat" from "after P".
- The stack draft uses the same rotation for its 3-arm core stages (B, Z, S), so it carries the same confound.

**B's delay spread.** B has no single outlier on c8 delay. It is bimodal: three rows at 1 773–1 960 ms (s7 r4, s42 r5, s7 r5) against a median of 1 236 ms (MAD 185; P's MAD is 42).
- Without those three rows, B's own d80 falls from 0.34 to 0.22.
- C against B delay p goes from 0.15 to 0.64.
- P's d80 (0.08) is tight except for one row at 2 143 ms.
- B also has the lowest goodput row (86.73). So the base arm in this session is the noisiest arm on c8 delay. That widens q against B; it does not create the goodput finding.

**Does the stack session inherit T-window?** No.
- The clause enters only when a member registers `fixes T-window`: `offbulk_family.py` checks `"T-window" in fixes_list`, and `plan_offbulk.wants_wire` starts the sampler on the same condition.
- `reg-bbr-stack-promotion.md` names no such member. Its core carries A8 (T-loss, row average, [0.90, 1.10]) and the held A c8 veto pool with T-loss not worse.

## 7. Confirmation (session offbulk-c, 2026-12-03)

The form's registered confirmation of the argmin pool (§3.3): A c8 alone, B against C, 12 + 12, seeds 43 and 8, on the same binary, re-installed under a fresh `/dev/shm/ldaa7` (§8). Rows are in `docs/l1-raw/aa7/`.

**Witnesses.**
- **Rows.** All 24 rows are c8-100, 600 MB, LIVE and carry `bin_sha` e0207b50.
- **Seats.** B ran the BASE seat and C the CAND seat; seeds are 43 and 8 only.
- **Order.** The ledger order equals `confirm-order.txt` (B C | C B per group).
- **Row times.** Rows took 51–55 s.
- **Re-score.** The host re-score equals the VM's file but for the path line.

**The registered label: the confirmation fails.**
- The pool's rank-minp over its 5 two-sided clauses reads **p 0.0136 ≤ 0.05**, so the family reading is confirmed: `NOT-IDENTICAL` (FAIL), not `PASS-AFTER-CONFIRMATION`. The two p values are 0.0323 (family) and 0.0136 (confirmation).
- aa5's guard re-scored with the confirmation prints `confirm=p=0.0136` and stays `GUARD-VERDICT-PARTIAL ABS-FAIL`, since T-window still outranks the family.

| clause | p | C/B | d80 (B) |
|---|---|---|---|
| goodput | 0.2830 | 0.9950 | 0.0077 |
| cpu_cli/GB | 0.0648 | 0.9771 | 0.0218 |
| **cpu_srv/GB** | **0.0034** | **0.9442** | 0.0840 |
| inorder_delay_mean | 0.1968 | 0.9164 | 0.1880 |
| coded_share | 0.1662 | 0.9826 | 0.0252 |

- **The pool fails again, but on a different clause and with a different sign.**
  - c8 goodput, aa5's argmin (C/B 1.0075, p 0.0044), reads C/B 0.9950 at p 0.28. It did not reproduce, and its sign flipped.
  - The fresh argmin is server CPU per GB: C 5.6 % lower at p 0.0034. That is inside its own d80 of 8.4 % but resolved by rank.
- **The law gauge moved too.** `ldm[2]` reads B median 1 668 against C 363, `law_reads=ACTS` at p 0.0125. In the identity variant a moved gauge is `NOT-IDENTICAL`; the session's own file reads exactly that.

**T-window on the fresh CAND rows.**
- 1 of 12 CAND rows is below 0.90 (0.875), and none is below 0.75. B also has 1 of 12 below (0.870).
- **Under §5.2's wording** ("at least one CAND row out of band again"), the finding is seen again.
- **Under the scorer's T-window quantifier** (`window_cell`: 1 low row ≤ allow 1), the fresh rows read IN-BAND, so the finding is not reproduced.
- The confirmation route exists only for a HOLD. aa5's T-window was ABS-FAIL (3 low rows and one severe), so neither reading changes the recorded verdict.
- Across both sessions, the identical S build has 5 of 60 rows below 0.90 (aa5 3 of 36, aa7 2 of 24, on B and C alike).

**Carry-over split (post hoc).**
- Seed 43 runs C after B; seed 8 runs B after C.
- Goodput C/B is 0.9959 at seed 43 and 0.9951 at seed 8; server CPU C/B is 0.958 and 0.915.
- No order-dependent effect shows: the CAND-seat reading has the same sign whichever arm ran first. With 6 + 6 per seed this cannot exclude a small one.

**The combined verdict of the calibration.**
- **The A/A does not read IDENTICAL.**
  - Two independent draws on one binary both read p ≤ 0.05: aa5's 10-clause family (0.0323), then the A c8 pool alone (0.0136).
  - Both draws flagged a different clause (goodput +0.75 %, then server CPU −5.6 %), and the law gauge moved once (p 0.0125).
  - The windowed clause false-failed one of three identical arms.
- **Read as the form registers it** (§3.3, §4.5), this is a structural confound in the tables and the statistic, to be fixed before any guard on this form. The calibration is not shown.
- **Post hoc reading (not a registered label).** The clause that fails changes between draws, so the pattern looks less like one fixed seat effect and more like the test's false-positive rate at 12 + 12 being above its nominal 5 % on these cells. Two possible reasons, **both contradicted by the review (§8)**:
  - between-row variance that the within-seed stratification does not absorb, such as session-level drift between the arms' interleaved rows;
  - the per-row predecessor structure (§6).

## 8. Review (Fable, of 251b7081)

Scripts and outputs: `docs/l1-raw/aa5/review/` (`common.py`, `a1`–`a4` `.py` and `.out`, copied unchanged under a header line). **The registered labels stand as registered.** The numbers below are post hoc.

**The statistic.**
- It is exact under exchangeability: one `sel` per pool is shared across clauses (`offbulk_stats.py` 58–62).
- Exact enumeration (853 776 labellings per pool) gives the aa5 family **p 0.0489** and the aa7 pool **p 0.0190**. The registered Monte Carlo readings were 0.0323 and 0.0136.
- aa5 sits at the edge: the family's critical min-p is 0.0064 and the observed min-p is 0.0060. With 24 other RNG seeds, aa5's family reads 0.029–0.062, and 7 of 24 seeds are above 0.05. aa7 is at or below 0.05 on every seed.

**What the cause is not.**
- **Drift.** Simulated on the real run orders, drift makes the design conservative, not anti-conservative.
- **Seat-free structure.** Within-seat splits, and 12 + 12 relabellings orthogonal to the seat (Latin labels; aa7's rep parity and session half), show nothing.
- **Predecessor.** In an A/A, the predecessor structure (§6) is inert.
- **So both reasons given in §7 are contradicted.**

**What remains.**
- **A difference between seats at c8.** Fisher's combination over the two draws gives 0.0074 (exact); a blocked sign-flip on aa7 gives 0.0166.
- **The mechanism is unidentified.** No single model fits every clause:
  - a slot-bound effect fits `cpu_cli/GB` at 0.977 in both draws;
  - an install-bound effect fits goodput's sign flip (the seats were re-installed between sessions);
  - c8 is the cell where `ldm` > 0.
- **The `ldm[2]` gauge is noisy.** It spans 61–7 501 on one binary, and it separated identical seats twice: aa7 C/B at p 0.0125, and aa5 P/B at p 0.0145, which the identity scorer did not report.
- **aa7's gauge move and its cpu_srv clause are one event**, not two.

**Corrections to this document.**
- **§3 position splits.** At c2, rotation position 1 against 0 reads in-order delay p 0.002 (pool). It is the minimum of about 18 relabellings and the positions are balanced, so it is a note, not a finding.
- **§7 reasons.** Both stated reasons are contradicted (above).
- **§7 binaries.** The confirmation ran the same binary but re-installed under `/dev/shm/ldaa7`, not the same installed files.
- **§7 harness.** f74b0b9e, the confirmation's harness, is not in this branch's ancestry: it is on `harness-offbulk` after 2fb1943f.

**T-window.**
- Under the rtt lag, 5 of 60 S rows are below 0.90.
- Recommendation (provisional): the wrtt lag; a pooled-window quantifier ≥ 0.90; a severe row reads HOLD; an allowance of 2 per 12 if rows stay the unit.
- The defect side (how the clause reads on a build with the defect) is unmeasured.

**Recommended fixes.**
- Exact enumeration in place of Monte Carlo.
- Per-group randomised run order and slot assignment.
- The law gauges in the family.
- A confirmation on the argmin clause in its original direction.

**Calibration session (recommended).**
1. c8 Auto, one binary, 6 copies × 8–12 rows crossed with slots, in randomised order (about 47–70 min).
2. Then a 24-row A/A under the randomised design.
