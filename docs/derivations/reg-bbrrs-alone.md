# Our BBR alone against main, scored: plan 69c (pre-registration, 2026-12-02, before any row)

Roadmap node `cc-vm-bbrrs-alone-guard`. This registration carries out `reg-handoff-gate.md` §17.5, "`bbr_rs` without the gate: its route to the default". Where the two differ, §17.5 wins unless this file names the change and gives its reason (§0).

## 0. What this adds to or changes in §17.5, and why

1. **Stage K is the stated prediction, and only it** (§17.5: "Stage K's R4/B medians are its stated prediction"). Earlier drafts predicted a c2 goodput failure from stored n = 3 rows. Stage K (69b) read c2 goodput R4/B 0.998, so that route is withdrawn (§8).
2. **A separate 5 GB collapse stage (C).** §17.5 reads the collapse witness R2b on the guard's c1 rows and adds §48's 5 GB stage if B shows no collapse there. That condition is already met, so the stage is registered now:
   - plan 41d's c1 rows are 400 MB and end at about 4 s (69a G1: c1s B median 4.09 s, 16 `[DIAG]` lines per row);
   - quinn's first ProbeRtt fires at about 10 s (status §48, claim "+": 10.0 / 20.1 / 30.1 s);
   - re-read post hoc with `bbr48_score.row_readouts` on 69a's logs: c1s B R2b is 0.000 on all 24 rows; c1d B has one row above 0.25 per stage, with medians of 0.
3. **C covers c1s and c1d.** The witness is per cell. §48b's BASE collapsed at 5 GB on 4 of 12 c1s rows and 5 of 12 c1d rows above 0.25 (`docs/l1-raw/bbr48b/run/bbr48/score.txt`, BASE-COLLAPSE).
4. **The guard keeps plan 41d's sizes.** At 5 GB, B's collapsed rows blind the c1s clauses: §48b's c1s goodput resolution was q95 |x| = 0.476, against 0.028 at 400 MB in 69a G1.
   - c1d is near-blind even at 400 MB: q95 |x| = 0.124 against §21's tolerance of 0.056 (69a G1 host score). A c1d goodput clause cannot flag a few per cent.
5. **Two reported additions** read in the same session: a Z arm on c2 and c8 (§3), and a diagnostics-off Realtime stage (stage D, §6).
6. **A stopping rule for further optimisation (§9).**
7. **The §48 ladder is transposed onto clause set v2** (§4).
   - §48's ladder was written for §41c's 26 clauses. Its p_rest drops the c2 and c8 goodput clauses, leaving 24 clauses with `rtp_floor` and no in-order delay.
   - This guard scores v2's 22 clauses, so its rest family has 20 clauses and keeps c2 and c8 `inorder_delay_mean`.
   - Both p_rest values are printed. The v2 one is the one this ladder reads.
8. **The per-packet bench is not part of this session.** It ran after 69b: net ratio 1.59 against the limit 2.00, PASS (`docs/l1-raw/bench69/README.md`). `perf-bbrrs-ring-fix` is done.

**What is new here, and what is replication.** G3's seeds are G1's and stage K's (42 and 7). A c8 in-order delay result that holds is therefore a replication of K at n = 12, not independent evidence. The new information is:
- the c1 cells with our BBR alone;
- the CPU price at n = 12;
- the scored label;
- stage C.

## 1. Harness

**Plan 48 (`LD_PLAN=48`) cannot run this unchanged.**
- It scores §41c's 26 clauses with `bbr48_score.py`, not v2.
- Its scored stage runs c1 at 5 GB (`p48_bytes`, `tools/l1/loopdiag_battery.sh`).
- It builds both trees and runs the full engine suites (51 min in §48b, `docs/l1-raw/bbr48b/launch.out`), instead of installing the 69a binaries by sha.
- It has no gate-off witness and no plan-69 re-score.

**Choice: a new session `69c` in the plan-69 harness** (branch off `harness69` `1c225470`). That harness already has:
- the R4 arm (`plan69.ARM_ENV`) and its witnesses (`s69_score.witness_problems`: the `bbr_rs` echo, no `gate=on`);
- seat pins and install-by-sha;
- stop-as-label (reg-handoff-gate §17.4).

The change is listed here; it is not built yet:
- `plan69.py`:
  - sessions `69c1 = (g3, d)` and `69c2 = (c,)`;
  - stage g3: plan 41d with `G_CAND_ENV["g3"] = ["RWM_QUIC_CC=bbr_rs"]` and `G_CAND_ARM["g3"] = "R4"`, plus the Z rows of §3 in their own ledger;
  - stage c: c1s and c1d at 5 GB, timeout 200 s, B and R4, 12 groups, plan 41c's pair rotation;
  - stage d (§6);
  - budgets, hard offsets and per-stage start thresholds (§7).
- `loopdiag_battery.sh`:
  - the g3 CAND env line;
  - `g3` accepted wherever `g1|g2` is;
  - the plan ids of C, D and the Z rows in the `P69` case and plan whitelist, so the plan-69 scrub and instrument env apply;
  - a per-arm diagnostics switch for stage D. Today the base env hard-codes `RWM_GEN=0 RWM_DIAG=1`.
- `loopdiag_run_all.sh`: the 69c1 and 69c2 tokens in the `P69` case, the plan list, the `LD_REHEARSE` list and the budget guard.
- `loopdiag_p69.sh`:
  - 69c seats must equal 69a's shas (`LD_RUN69A`);
  - the rehearsal-pass check covers only the launched session's stages;
  - a 69c rehearsal installs the saved binaries instead of building them.
- `place38_parse.py` and `s69_score.py`:
  - C rows carry `row["b48"]` from `bbr48_score.row_readouts`, with B read as BASE and R4 as CAND;
  - `bbr48_score._QCC_BLOCK` parses `qrn` (round 2's ProbeRtt round counter) and the row's last `qmin_us` per leg, for C's exposure witnesses (§5);
  - stage D's on/off witnesses read the `[GATES]` echo of `RWM_DIAG`, `RWM_RDIAG` and `RWM_RTOBS` on both ends, and count `[DIAG]` and `[HOFF]` lines (§6);
  - `GATE-69G3`;
  - the C report (§5), the D report (§6), and the Z and family lines (§3, §4).
- Tests: `test_plan69.py` and the stub-run cases for every new stage.

**Parser check already done.** `row_readouts` with arms BASE and CAND on all 96 of 69a G1's logs raises nothing but `diag-span`, which is expected on 4 s rows. The CAND logs carry round 2's longer `[QCC]` line and `[HOFF]` lines, so §48's witnesses parse these binaries without a fix.

**Abort classes:** plan 69's, inherited unchanged: ABORT-SEAT, -BUILD, -TESTS, -SMOKE, -BUDGET, -ORDER, -SEAM and -REHEARSAL69.

## 2. Seats and arms

| arm | seat (binary) | env beyond the base env | role |
|---|---|---|---|
| **B** | BASE: main before the gate-step2 merge, `3906ac6f`, sha `dd0655d1a871e1c6c2f81756f22ff52d207559538f0fcdaef917c5e6401dc91a`. Pinned; `LD_BASE_SHA=3906ac6f3cce166d6d9f4181b94fbad1e8252f9f` | none (quinn's BBR) | baseline |
| **R4** | CAND: `gate-step2` `0522c480`, sha `cae42aff33f376d247946e389d2a4fbd6d1ea25d9867b571bd0d8e29cb6e42ef` | `RWM_QUIC_CC=bbr_rs` (the gate unset) | candidate: our BBR alone |
| **Z** | CAND, the same binary | none (both arms off) | reported: main's code today |

- **Why B stays pinned while main has moved.** `gate-step2` merged into main as `e0cc044e`.
  - Main's engine today equals CAND's: `git diff 0522c480 <main at launch> -- raptorpath/ raptorpath-math/ gf256/ Cargo.toml Cargo.lock` is empty, which holds at `f140839b`. The pathspec covers the engine crate, the math crate, the vendored `gf256` and the workspace manifest and lockfile, so a dependency change cannot slip past it.
  - That replaces §17.2's freeze check. The operator runs it on the host before each launch, and a non-empty diff stops the launch.
  - B keeps the 69a pin so that G3 is comparable with G1, G2 and K.
  - The default-flip question is R4 against today's main, which is Z. So R4/B = (R4/Z) · (Z/B), and both factors are printed (§3).
- **Base env, every row except stage D's diagnostics-off arms:** `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1` (plan 41d's) and `--window-reliable`. G3, Z and C rows run Bulk; stage D runs Realtime (§6).
  - Timeouts: 150 s on 400 MB c1 rows, 200 s on 600 MB and 5 GB rows.
- **Scrub.** Every row runs under the battery's `env -u` list: `RWM_QUIC_CC`, `RWM_HOFF_GATE`, `RWM_BBR_PROBERTT_ROUNDS`, the store, place and reliability knobs, and plan 69's `RWM_PERF_RATE_MBIT` and `RWM_PERF_BURST`.
  - For 69c the session also scrubs `RWM_CC_PACE`, `RWM_DELTA`, `RWM_MIN_R`, `RWM_COPA_DELTA`, `RWM_COPA_WIRE`, `RWM_COMPLETION_EXPOSURE`, `RWM_CC_PACE_HR`, `RWM_COPA_FEED`, `RWM_COPA_COMPETE`, `RWM_INFL_CAP`, `RWM_INFL_BDP` and `RWM_REACT_CAP`. Today only plans 51, 51e, 63 and 67 carry these (`SCRUB_EXTRA`).
  - With the session scrub, no launch env can set the gate, a pacer or a controller knob on any arm.
- **Controller witnesses (`VOID-WITNESS` otherwise, one replacement):**
  - R4 rows echo "burst-robust BBR" and carry a `[QCC]` block per active leg;
  - B and Z rows echo "quinn congestion controller: BBR";
  - Z rows carry no `[QCC]` block;
  - B rows carry no `qm=` or `[QCC]`;
  - no row prints `gate=on`.

## 3. Stages, cells, sizes, seeds and order

| session | stage | cells and sizes | rows | role |
|---|---|---|---|---|
| 69c1 | **G3** (scored) | plan 41d exactly: c1s and c1d at 400 MB, c2 and c8 at 600 MB, Bulk | B 12 + R4 12 per cell = 96 | the guard |
| 69c1 | **Z rows** (reported) | c2 and c8 at 600 MB, interleaved with G3 | Z 12 per cell = 24 | R4/Z and Z/B in one session |
| 69c1 | **D** (reported, with a trigger) | c2 Realtime 100 MB, ρ = 1 | 4 arms × 12 = 48 | the cost of diagnostics (§6) |
| 69c2 | **C** (reported witness) | c1s and c1d at 5 GB | B 12 + R4 12 per cell = 48 | the collapse witness (§5) |

- **Seeds and order.** Plan 41c's twelve groups, rep-major: (42,1), (7,1), … (7,6).
  - Inside a group each cell runs the pair B, R4 on even groups and R4, B on odd groups.
  - G3's cells run c1s, c1d, c2, c8; C's run c1s, c1d.
  - Each group holds one Z row at c2 and one at c8, placed next to that cell's B, R4 pair: after the pair when the rep parity (g // 2) is even, before it when odd. So Z holds no fixed slot.
  - Z rows go to their own ledger and never enter G3's pools.
- **Order of stages and sessions.**
  - 69c1 runs G3 with its Z rows, then D.
  - 69c2 runs only after 69c1's ledgers are complete, whatever its label.
  - The owner gets the label when both sessions exist.
- **Replacement:** plan 41d's rule per stage. At most 4 witness-voided slots, each re-run once. More than that makes G3 NO VERDICT, C UNREAD and D UNREAD. Exception: C's NOT MET outranks the cap. An R4 row above 0.25, or an R4 DNF or crash, reads NOT MET however many slots were voided.
- **Run directories:** fresh `LD_ROOT` and `LD_SHM` for every launch, checked absent before launch.

## 4. The scored test (G3), and the readings beside it

- **Clauses:** clause set v2's 22. Goodput, `cpu_cli/GB`, `cpu_srv/GB`, `lag_E_cli` and `lag_E_srv` on each of c1s, c1d, c2 and c8, plus `inorder_delay_mean` on c2 and c8.
- **Statistic:** rank-minp, one-sided (only R4 worse can flag), N_PERM 10 000, RNG seed 4141, stratified by seed (`score41d`, unchanged).
- **PASS iff p > 0.05.**
  - A null in any clause field on a completed row is `VOID-WITNESS`.
  - A DNF or crash row takes the worst rank on every clause of its cell.
- **Label of record:** a host re-score of the saved run directory with the reviewed 69c harness commit. The VM's `score.txt` is reported beside it; with no stop, the two must agree exactly.
- **Reported beside the label** (registered now, decide nothing):
  - the family split, as `docs/l1-raw/hoff69/post/minp_family.py` computes it: the CPU-only family (8 clauses), the non-CPU family (14), and "all but c2 goodput" (21);
  - R4/Z and Z/B medians per clause at c2 and c8 (Z/B against 69a G2's);
  - **the §48 ladder.**

**The §48 ladder**, with its row sources:
1. **`NOT-CONTROLLED`:**
   - c2 and c8: R2b on G3's R4 rows (600 MB);
   - c1s and c1d: R2b on C's 5 GB R4 rows;
   - limits: median ≤ 0.05 per cell, no row > 0.25.
2. **`PROMOTE-ELIGIBLE`:** G3 PASS, and the tail clause holds (R4's lowest row ≥ 0.8 × R4's cell median):
   - c2 and c8 from G3's rows;
   - c1s and c1d from C's 5 GB rows.
3. **`CONTROLLED-WITH-COST`:** p_rest (v2, 20 clauses) > 0.05, R4 goodput ≥ 0.90 × B's at c2 and c8, R4 `wrtt` p50 ≤ 0.7 × B's at c2 and on c8's slow leg, and the tail clause.
4. **`REGRESSION`:** otherwise.

Both p_rest values are printed: v2's 20 clauses, and §48's 24-clause v1 set, which the rows carry through `rtp_floor_p*`.

**If C is cut or absent:** steps 1 and 2 read their c1 parts as UNREAD. The ladder prints a label only where its c2 and c8 parts decide it alone: `NOT-CONTROLLED` from G3's rows, or `REGRESSION` when step 3 fails on G3's rows. Otherwise it prints `LADDER INCOMPLETE (C cut or absent)`, never `PROMOTE-ELIGIBLE` or `CONTROLLED-WITH-COST`.

**No in-session R4/Z at c1.** Z rows run only at c2 and c8. At c1s and c1d, R4/Z is (R4/B) / (Z/B from 69a G2): a cross-session ratio, labelled so.

## 5. The collapse witness (stage C)

- **R2b** (status §48 Step 1, `bbr48_score.py`): per row and active leg, the share of `[DIAG]` lines at t ≥ 1 s with `qcwnd` < 0.5 · BDP_leg (250 000 B on a c1 leg) **and** B = `hand − tx` ≥ 98 datagrams. A row reads the maximum over its active legs. Both binaries print the inputs (69a logs).
- **Row witnesses:** ≥ 20 s of post-warm-up span, plus §2's controller witnesses.
- **A crash row** at C is a row with rc ≠ 0 or no data (`s69_score.CRASH`: VOID-RC, NO_DATA).
  - An R4 crash is never replaced (`plan69.NODATA_KEPT`) and counts as an R4 DNF: NOT MET.
  - A B crash is replaced once under the cap.
- **Exposure witnesses (R4, per cell).** These show that R4 met the conditions under which quinn's BBR collapses:
  - **Latched minimum.** At least 3 of the 12 R4 rows read a last `qmin_us` on an active leg ≤ 500 µs. `qmin_us` is quinn's `rtt.min()`, logged beside m̂.
    - Derivation of the 500 µs: quinn's ProbeBw window is about 2 · b̂ · min_rtt. With b̂ at the link rate L and the extra-acked term left out, it falls under R2b's 0.5 · BDP = 0.5 · L · R_base exactly when min_rtt < R_base / 4. On c1 (R_base = 2 ms) that is 500 µs.
    - The bound errs toward exposure: a b̂ below L or any extra-acked allowance moves the threshold lower, not higher.
    - §48b read this on 7 of 12 c1s and 10 of 12 c1d CAND rows.
    - `qmin_us` = 0 is a real latched sample, not a missing value.
  - **ProbeRtt executed.** On every R4 row, `qrn` ≥ 2 on the row's last `[QCC]` line, per active leg.
    - The share of `qm = R` lines cannot serve. Round 2's ProbeRtt lasts one round, and `[QCC]` prints every 0.25 s. In stage K, 4 of 18 R4 leg-rows had no R line while `qrn` read 3–5.
- **B shows the collapse** at a cell iff at least 3 of its 12 B rows read R2b > 0.25, or a B row is a DNF.
  - **Discriminating power,** if B collapses at §48b's rate: P(≥ 3 of 12) = 0.82 at c1s (p = 4/12) and 0.93 at c1d (p = 5/12), so about 0.76 that both cells read.
  - **Assumption, stated:** B (`3906ac6f`) collapses as §48b's BASE (`0a1ddb88`) did. 69a's 400 MB c1d rows read one B collapse per stage, so the collapse is still present on this BASE.
- **The witness, per cell:**
  - **NOT MET** if R4's median R2b > 0.05, or any R4 row reads R2b > 0.25, or any R4 row is a DNF (a failed tail at 5 GB). This holds whatever B reads.
  - **MET** iff it is not NOT MET, B shows the collapse, and both exposure witnesses hold.
  - **UNREAD** otherwise.
- **The witness overall:** MET iff MET at both cells. NOT MET if NOT MET at either cell. UNREAD otherwise.
- **Truncation:** a cut C reads at the rows it reached. NOT MET evidence already seen survives a cut; MET does not.
- **Printed beside it** (reported only):
  - 5 GB goodput medians R4/B;
  - the tail clause;
  - R2a for both arms;
  - `qm` occupancy, median `qrt_us` and the loop margin on R4;
  - the discriminating-power line.

## 6. Stage D: what the diagnostics cost (reported, with a registered trigger)

- **Why.** 69b's RT stage, under DIAG, read Z/B `cpu_cli/GB` 1.080 and `cpu_srv/GB` 1.140, rank-sum p < 0.0001 (`docs/l1-raw/hoff69/post/stage69b-rt.out`). The loop counters moved with it (`post/iown-rt.out`). `HoffCounters` run whenever `RWM_DIAG` is set (`io_owner.rs`, `diag || hoff_gate`). So the guard env cannot say what the arms-off code costs a user.
- **Cell and arms:** c2 Realtime, 100 MB, ρ = 1 (`window_reliable` on both ends; plan 64's stage R), timeout 150 s. Four arms, 12 rows each, interleaved per group with the arm order rotated (plan69's `_rot`):
  - **B-off, Z-off:** diagnostics off, meaning `RWM_DIAG`, `RWM_RDIAG` and `RWM_RTOBS` all unset;
  - **B-on, Z-on:** plan 69's DIAG env.
- `RWM_GEN=0` stays on the off rows. It is the driver-mode sentinel, not a diagnostic.
- **On/off witnesses (`VOID-WITNESS` otherwise, one replacement):**
  - off rows: `[GATES]` reads `RWM_DIAG`, `RWM_RDIAG` and `RWM_RTOBS` all off, on both ends, and the row has zero `[DIAG]` and zero `[HOFF]` lines;
  - on rows: `[GATES]` reads all three on, on both ends, and the row has at least one `[DIAG]` line.
- **Witnesses on every D row:**
  - the controller echo (quinn's BBR on both seats);
  - the row's binary sha equals its seat's;
  - the echoed arm env is empty of `RWM_QUIC_CC` and `RWM_HOFF_GATE`;
  - `cpu_cli` and `cpu_srv` are non-null.
- The rehearsal must show the echo, the `[GATES]` fields and the CPU fields on a diagnostics-off row, or stage D aborts (ABORT-SMOKE).
- **Trigger, registered now:**
  - Per CPU clause (`cpu_cli/GB`, `cpu_srv/GB`), with r = the diagnostics-off Z/B median and q = B-off's q95 |x| over half-per-seed splits, printed:
    - **FIRED** iff r − 1 > max(0.03, q);
    - **NOT FIRED** iff r − 1 ≤ 0.03 and q ≤ 0.03;
    - **UNRESOLVED** otherwise, sent to the owner with the numbers.
  - **FIRED** means the work the arms-off build does is moved behind the arm (made to run only when an arm is on) before any default change.
  - Every clause also prints its rank-sum p, Z-off against B-off.
  - **Basis, this cell's own resolution:** on 69b RT's B rows (DIAG on, n = 12), q95 |x| is 0.0385 for `cpu_cli` and 0.0744 for `cpu_srv`. 69b's Z/B (+8.0 % / +14.0 %) clears both.
    - The spread with diagnostics off is unmeasured; q is read from this stage's B-off rows.
    - If q stays near the DIAG-on values, a cost between 3 % and q reads UNRESOLVED, not NOT FIRED.
- The DIAG-on pair reports the counter price on this cell, Z/B on against Z/B off.

## 7. Budget and wall time

| session | part | basis | expected | registered worst case |
|---|---|---|---|---|
| 69c1 | tests, installs | 69a: 872 s | 900 s | 900 s |
| 69c1 | G3 + Z (120 rows) | 69a G1 2 887 s and G2 2 914 s per 96 rows; Z rows like B's, about 55 s | 4 270 s | 6 250 s (67g's 5 000 s per 96-row stage, scaled) + 600 s replacements |
| 69c1 | D (48 rows) | 69b RT: 535 s for 36 rows | 720 s | 1 440 s (30 s a row) + 600 s |
| 69c1 | **total** | | **≈ 5 900 s (1.6 h)** | **10 000 s; `LD_HARD` = launch + 3 h** |
| 69c2 | tests, installs | as above | 900 s | 900 s |
| 69c2 | C (48 rows) | §48b's 5 GB c1 rows: 2 562 s of row walls (B c1s max 153 s on a collapsed row) | 2 600 s | **every row at the battery's row bound (`LD_BLOCK_ROW_S` = 215 s: the 200 s timeout plus bring-up): 10 320 s** + 860 s replacements |
| 69c2 | **total** | | **≈ 3 500 s (1 h)** | **12 100 s; `LD_HARD` = launch + 3.5 h (12 600 s)** |

- **Start thresholds:**
  - G3 is not started with under 7 000 s left before `LD_HARD`;
  - D under 2 100 s;
  - C under 11 200 s.
  - A cut G3 is scored at the n it reached and reads no PASS (TRUNCATED). A cut C or D reads at the rows it reached (§5).
- **One session or two.** One session would expect about 2.6 h, but its worst case is about 20 600 s (5.7 h), above the owner's 5 h cap. The split is forced: two sessions, each under the cap. The budget guard refuses a launch with less than the session's registered worst case left.
- **Rehearsal:** its own short session before 69c1.
  - Tools tests.
  - Installs by sha.
  - Smoke rows:
    - G3: a B and an R4 row on each of c1s, c1d, c2 and c8, with all 22 clause fields non-null on R4;
    - Z: a row each on c2 and c8;
    - D: one row of each of its four arms;
    - C: a B and an R4 row at c1s 5 GB, with R2b, span and both exposure fields read (`qrn` and the last `qmin_us` parsed per leg).
  - Every witness is read and no `gate=on` appears.
  - Worst case 3 600 s; `LD_HARD` = launch + 1.25 h.

## 8. Predictions (registered now: stage K's medians only)

- **Source:** stage K (69b, 600 MB Bulk, n = 6 per arm, seeds 42 and 7, `docs/l1-raw/hoff69/post/stage69b-k.out`).
- **B resolution:** 69a G1's host score (`docs/l1-raw/hoff69/69a/g1/host-score.txt`, q95 |x| at n = 12).
- **One prediction per clause.** c1 clauses have no bbr_rs-alone reading behind them.

| cell | clause | prediction (R4/B) | B's q95 |x| | reads as |
|---|---|---|---|---|
| c2 | goodput | 0.998 | 0.0033 | inside resolution |
| c2 | `cpu_cli/GB` | 0.993 | 0.0214 | no flag |
| c2 | `cpu_srv/GB` | 0.996 | 0.0337 | no flag |
| c2 | `inorder_delay_mean` | 1.017 (K rank-sum p 0.04) | 0.0177 | **borderline** |
| c8 | goodput | 0.987 | 0.0141 | **borderline** |
| c8 | `cpu_cli/GB` | 1.037 (K p 0.04) | 0.0266 | **likely flags** |
| c8 | `cpu_srv/GB` | 1.003 | 0.0750 | no flag |
| c8 | `inorder_delay_mean` | **1.342: 6 of 6 R4 rows above 6 of 6 B rows** (6.43 s against 4.79 s) | 0.0849 | **flags** |
| c1s | goodput | 1.04–1.10. **Hypothesis**, not a K reading: 69a G1's c1s G/B was 1.075 with `hand_bind` 0.000 on 12 of 12, but no R4 row has run at c1s, and the gate-idle reading covers only t ≥ 2 s of 3.8 s rows | 0.0280 | cannot flag (one-sided) |
| c1s, c1d | other clauses | no prediction | — | — |
| all | `lag_E_cli`, `lag_E_srv` | no prediction | — | — |

- **Label predicted:** FAIL through c8 in-order delay (1.342, 6 of 6 above 6 of 6). c8 `cpu_cli` is likely to flag too (+3.7 %). c8 goodput (0.987) and c2 in-order delay (1.017) are borderline.
- **Delay gauges** (K's logs re-read with `bbr48_score.row_readouts`, reported):
  - **`wrtt`:** R4's p50 is 0.21 × B's at c2 (25.5 against 120.5 ms) and 0.38 × B's on c8's slow leg (89.5 against 235.75 ms). That meets the ladder's ≤ 0.7 condition.
  - **Quinn's send queue B per leg:** R4 1 768 at c2; 857 and 322 on c8's legs. B (main) 792 at c2; 720 and 1 on c8's legs. The queue moved off the wire into quinn's send buffer.
- **Ladder predicted:** REGRESSION. p_rest (v2) keeps c8 `inorder_delay_mean`, which is predicted to flag; `wrtt` is not what blocks the route.
- **Z (reported):** Z/B as 69a G2's medians at c2 and c8 (`cpu_cli` 1.026 and 1.013, `cpu_srv` 1.028 and 1.014, goodput and in-order delay within ±1.1 %; `docs/l1-raw/hoff69/69a/g2/host-score.txt`).
- **D (reported):** under DIAG, Z/B CPU as 69b RT (1.08 / 1.14). With diagnostics off, no prediction.
- **C:** MET predicted, with the about 0.24 chance of UNREAD from B's discriminating power (§5).
  - R4's R2b reads 0 on all of K's c2 and c8 rows.
  - §48b's round 1 read median 0.011 and 0.012 at c1, max 0.017.

## 9. Stopping rule for further optimisation of `bbr_rs` (registered now, before any row)

A FAIL must not start an open-ended tuning loop.

**1. Confirm the cause first.** For every clause the guard flags, the cause must be confirmed by a registered run (prediction fixed first, with an executes witness, measurement discipline rule 1) before any fix is built.
- **The c2 epoch-fill witness** (reg-handoff-gate §17.8) needs a non-vacuity condition: at least one ProbeBw epoch with fill < 0.95 in scope, else it reads UNREAD.
- Stage K had 36 epochs and none in scope (`post/epochfill-k.out`), so its "HOLDS" was vacuous.

**2. The allowed delay.** It is how much queue `bbr_rs` may hold to win the last per cent. It is the owner's call.
- **Default until the owner rules:** no more queue than R4 holds today, on **both** gauges.
- `wrtt` p50 per leg: 25.5 ms at c2; 24 and 89.5 ms on c8's legs (stage K).
- Quinn's send queue B per leg: 1 768 at c2; 857 and 322 on c8's legs. These are replaced by G3's R4 medians once read.

**3. The oracle** is the fixed-window run, registered in `docs/derivations/bbrrs-control-oracle-registration.md` (`ca55c3de`, before any run; branch `bbrrs-std4`, code at `d100abf0`).
- Its result is recorded in roadmap node `cc-fix-bbrrs-loaded-floor`. `bbrrs-std4` holds no result document: its docs are unchanged since `ca55c3de`.
- **Scope:** c2-type cells in `cc_sim` (d, j, rate). It reads goodput, link fill and one-way delay; it has no in-order delay readout and no c8 (two-leg) cell.
- Result: FEASIBLE in all 20 cells, at k = 1.0–1.1 (W ≈ k · L · 2(d + j)), with about half of default's one-way delay.

**4. Headroom and stop, per clause type:**

| clause type | headroom | stop when |
|---|---|---|
| goodput | R4 against the oracle's best goodput at the allowed delay | the headroom is inside the twin spread, 0.1–0.3 % goodput (68v's T twin, reg-handoff-gate §17.5) |
| in-order delay | R4 against the oracle's best in-order delay at equal goodput | the headroom is inside B's resolution: q95 |x| 0.085 at c8, 0.018 at c2. **Today the oracle has neither in-order delay nor c8, so no headroom can be shown, and by point 6 no fix round follows on this clause.** An oracle that reads it would need its own registration first |
| `lag_E` | no oracle | no fix round. A `lag_E` flag goes to the owner as a finding, with the rows' `[LAG]` p99 and max (reg-handoff-gate §17.5) |
| CPU | no oracle | `bbr_rs` is inside the per-packet bench limit (≤ 2.0 × quinn). That is already met (1.59, `docs/l1-raw/bench69`), so a CPU flag never starts a `bbr_rs` fix round. It goes to stage D's reading and the owner |

**5. A cause outside the controller stops the loop.** If the confirmed cause lies outside the controller, no `bbr_rs` fix round follows on that clause.
- **The c8 in-order delay, decided now:** if its confirmed cause is the queue moving into quinn's send buffer (`cc-defect-bbrrs-c8-delay`), it is **not** a BBR fix-round trigger.
- Its remedy is the hand-off gate, which is already on main default-off (`e0cc044e`). That FAIL routes to the owner's default call: the gate on or off with `bbr_rs`.

**6. A further fix round** happens only if the oracle shows headroom above the clause's stop threshold at the allowed delay. It carries its own paper derivation first (FORMULA-FIRST) and its own guard.

## 10. Stops (labels, not halts, as in reg-handoff-gate §17.4)

- A slot fails a witness of §2, §5 or §6 a second time after its one replacement: that slot is a **STOP**, a harness or seat fault.
  - Examples: `gate=on` on any row, a wrong controller echo, a wrong sha.
  - A STOP withholds PASS and MET and never masks a FAIL or NOT MET.
- A seat sha different from 69a's: ABORT-SEAT before any row.
- A non-empty `git diff 0522c480 <main at launch> -- raptorpath/src raptorpath-math/ gf256/ Cargo.lock`, or a change to the `[package]`, `[dependencies]`, `[features]` or `[profile]` sections of either `Cargo.toml`: no launch. (Amended 2026-12-02 before any row: main has since gained test-only files, `raptorpath/tests/sim_truth.rs` and its `[[test]]` stanza, which do not enter the release binary.)
- A stage runs its whole table whatever the stops, and its test or report is printed. The ledger records the stop count and rows.

## 11. What each outcome triggers

| G3 | C | goes to |
|---|---|---|
| PASS | MET | **Owner call `cc-user-bbrrs-promotion`:** `bbr_rs` the default without the gate (a new ADR superseding ADR-0054's default). Before any default change, an off-Bulk R4 stage (Auto and Realtime) runs, because Bulk rows send no repair (`meas-guard-bulk-blind`). Beside it: R4/Z and Z/B, stage D, the family split, the §48 ladder, round 1's price (`cc-bbrrs-r1`) and the bench (1.59) |
| PASS | NOT MET | No promotion. Owner with R4's R2b rows and bind gauges: round 2 does not hold the pipe in vivo |
| PASS | UNREAD | No promotion yet. Owner told the witness is unread (B or exposure absent), with the discriminating-power line; the owner chooses a longer C or more rows |
| PASS withheld by a STOP | any | No promotion. The stop rows, with the computed label, go to the owner as a harness or seat fault; the slot is re-run in a new session after the fault is fixed |
| FAIL (or TRUNCATED, NO VERDICT) | any | **Owner** with the failing clauses (x, p), the family split, the §48 ladder label, C's witness and §9's verdict per clause. A c8 delay FAIL with the send-buffer cause confirmed routes to the gate-on/off default call (§9.5). A c2 goodput flag routes with the jitter-sweep diagnosis (`cc-defect-bbrrs-c2-goodput`) and the oracle's headroom |
| any | any, with D's trigger fired | Beside the above: the arms-off work moves behind the arm before any default change (§6) |

The roadmap moves with each result in the same push: `cc-vm-bbrrs-alone-guard`, `cc-user-bbrrs-promotion`, and `cc-defect-bbrrs-c8-delay` once its cause is read.

## 12. Owed before VM contact

1. The 69c harness change (§1), its tests and two independent reviews (plan 69's pattern).
2. Fable review of this registration and of the harness diff.
3. A pointer in `docs/status.md` naming this file as plan 69c's registration.
4. The rehearsal (§7) passed, with stage D's diagnostics-off witnesses shown on a real row.
5. The freeze check (§2) on the host before each launch.

69b's ledger is complete (`docs/l1-raw/hoff69/69b`). Stage K's prediction is fixed above. The bench has run.

## 13. Rehearsal (2026-12-02, before any scored row)

- **Run:** 08:35:50Z to 08:58:56Z on the VM, harness `harness69c` `b93c019e` (two reviews), run dir `~/n69cr/ld/run`. It built nothing: the plan-69 binaries installed by sha and matched 69a's `BINSHA.txt`: BASE `dd0655d1a871e1c6c2f81756f22ff52d207559538f0fcdaef917c5e6401dc91a` (commit `3906ac6f`), CAND `cae42aff33f376d247946e389d2a4fbd6d1ea25d9867b571bd0d8e29cb6e42ef` (commit `0522c480`).
- **Result:** `LD-ALL-REHEARSAL-DONE`, SMOKE-PASS and REHEARSAL-PASS on g3, d and c. D's diagnostics-off rows showed the controller echo, `[GATES]` with `RWM_DIAG`, `RWM_RDIAG` and `RWM_RTOBS` all 0 on both ends, no `[DIAG]` and no `[HOFF]` line, and both CPU fields. C's smoke read R2b, the span, and on R4 `qrn` and the last `qmin_us` per leg, on c1s only (c1d's two-leg parse is not smoked).
- **Freeze check:** `git diff 0522c480 main -- raptorpath/ …` is non-empty only through the test-only `sim_truth.rs` and its `[[test]]` stanza; amended in §10 to the paths that feed the release binary.
- **Known limits from the second harness review, stated before any row:** a cut G3 mid-table reads NO VERDICT rather than TRUNCATED (both non-PASS); the Z replacement run lies outside §7's arithmetic (worst case leaves D short of its threshold); a cut or unstarted G3 or D blocks 69c2 by §3's order rule; 69c2's start margin is thin (launch it with the full +3.5 h and `LD_PRIOR_TOOLS`); the stop and truncation markers travel with the run directory; `TRIGGER69D` carries no cut or STOP qualifier; the ladder can read PROMOTE-ELIGIBLE while the C witness is UNREAD (it reads R2b and tails only, as §4 says).

## 14. Session 69c1 result (interim: stage C runs in 69c2)

- **Run:** tools tests 09:24Z, G3 to 10:35:29Z (4 264 s), D to 10:47:19Z; `DONE-ALL`, no stops, no replaced slots, 96/96 G3 rows LIVE, 48/48 D rows. Seats and harness as §13. Host re-score with harness `b93c019e` equals the VM's: G3 p = 0.0017 and the same clause table; D's ratios and trigger identical. Rows and re-scores: `docs/l1-raw/bbrrs69c/69c1/`.
- **GATE-69G3: FAIL** (rank-minp p = 0.0017, min-p 0.0001 at c8 goodput). The failure is non-CPU: the non-CPU family reads p = 0.0010, CPU-only p = 0.039 — the opposite of the gate plus bbr_rs in plan 69 (CPU-led).
- **Ladder: REGRESSION, pending stage C.** Steps 1 and 2 read the c1 parts as UNREAD until 69c2's 5 GB rows; NOT-CONTROLLED at c1 would outrank this label.

| cell | clause | predicted (§8) | R4/B read | p | verdict |
|---|---|---|---|---|---|
| c2 | goodput | 0.998 | 0.997 | 0.0049 | **flags** (predicted inside resolution: a small loss, real at n = 12, inside the 1.4 % tolerance) |
| c2 | `cpu_cli/GB` | 0.993 | 0.997 | 0.66 | held |
| c2 | `cpu_srv/GB` | 0.996 | 0.991 | 0.74 | held |
| c2 | `inorder_delay_mean` | 1.017 | 1.017 | 0.026 | held (borderline, flags) |
| c8 | goodput | 0.987 | **0.973** | **0.0001** | **missed: worse than predicted, the min-p clause.** Diagnosis (`bbrrs-69c1-c8.md`): measured, most of R4's extra 1.5 s per transfer is the drain after the last new symbol (roughly 75–100 %, given the 0.25 s tick phase of the split), and the source phase runs at the same rate (0.997) with the same pause share. Inferred: the link to the hole excess, and that the 0.987 rode on stage K's low B draw (B's c8 median 96.9 at K against 98.3 here). §15 has the limits. |
| c8 | `cpu_cli/GB` | 1.037 | 1.030 | 0.0066 | held (flags) |
| c8 | `cpu_srv/GB` | 1.003 | 1.033 | 0.061 | missed upward, no flag |
| c8 | `inorder_delay_mean` | 1.342 | 1.430 | 0.0001 | held (flags) |
| c1s | goodput | 1.04–1.10 | 1.056 | — (one-sided) | held: bbr_rs alone carries the c1s gain |

- **Z (both arms off, reported):** Z/B 1.00–1.02 in CPU at c2 and c8 (`cpu_cli` 1.006 / 1.004, `cpu_srv` 1.004 / 1.017), against 69a G2's 1.026 / 1.013 and 1.028 / 1.014 predicted: plan 69's switched-off CPU excess did not reproduce. Goodput and in-order delay Z/B within 1.001–1.034.
- **D (reported):** Realtime c2, 12 rows per arm. Under DIAG, Z/B CPU 1.025 client / 0.985 server, against 69b RT's 1.08 / 1.14 predicted (missed, lower). Diagnostics off: Z/B 0.985 / 0.951. **TRIGGER69D UNRESOLVED**: r − 1 ≤ 0.03 on both, but B-off's resolution q is 0.047 (client) and 0.104 (server), above 0.03. By §6 this goes to the owner with the numbers: an arms-off cost up to about 5 % client / 10 % server is not excluded by this session. The DIAG counters' price (Z/B on against off) reads 1.040 client / 1.035 server, inside the same resolution.
- **c8 delay prediction from `docs/derivations/bbrrs-c8-delay.md`** (R4/B 1.35–1.50): held at 1.430. This is a replication, not a §9.1 confirmation: G3 ran K's binaries on K's seeds, §8 had already registered 1.342, the witness bands were set from K's values, and 2 of its 12 clauses missed (the two absolute row ranges). Its first commit is `789922d9` at 10:51:49Z (merged 11:17:52Z), after G3's rows were complete (10:35:29Z). "Not read before 11:25Z" is the coordinator's record; the repo cannot check it. Its witnesses are scored in `docs/derivations/bbrrs-69c1-c8.md`.
- **69c2:** launched 11:29Z (`LD_PRIOR_TOOLS` reused), first stage C row 11:33:13Z. The host pull of 69c1's run copy (a tar on the VM) ran during 69c2's tools-reuse step, before its first row; from here no heavy command runs on the VM during a session.
- **Engine merges stay held until 69c2 ends `DONE-ALL`** (a relaunch after an abort re-runs the §10 diff check).

## 15. Session 69c2 result and the plan's outcome

- **Run:** 11:29Z to 12:24:51Z, `DONE-ALL`, stage C 48/48 rows (12 B + 12 R4 per cell, 5 GB, c1s and c1d), no stops. Host re-score with `b93c019e` equals the VM's line for line. Rows: `docs/l1-raw/bbrrs69c/69c2/`.
- **WITNESS69C MET** (predicted MET, §8), at §5's minimum count in both cells.
  - **Main collapses on 6 of 24 c1 rows.** c1s: 3 B rows read R2b > 0.25 (0.291, 0.899 and 0.957). The last two are the two rows that did not finish, so the DNFs are among the three, not in addition. c1d: 3 rows (0.285, 0.312, 0.949). Each cell reads exactly the 3 rows §5 requires.
  - **At c1d the collapse is a gauge reading with little cost.** Its three flagged rows ran 669, 669 and 754 Mbit/s against B's median of 746: at most about 10 % lost per row.
  - **Our BBR does not collapse:** R2b 0.000 on 23 of 24 R4 rows (max 0.005). ProbeRtt executed on every leg of every row.
  - **Exposure.** The minimum latched (last `qmin_us` ≤ 500 µs) on 12 of 12 c1d R4 rows and 7 of 12 c1s rows. At c1s, 5 of the 7 read `qmin_us` = 0, which §5 counts as a real latched sample; without them c1s reads 2 of 12, under §5's 3. So c1s exposure rests on the zero readings.
  - **"Discriminating power 0.76"** is §5's prior, computed before any row. It is not a result.
  - **Goodput at 5 GB:** c1s R4/B 1.144, c1d 0.998; R4's lowest row 0.905 and 0.937 × its median. The c1s median drops B's two DNFs; against B's 9 non-collapsed rows it reads 1.12. B's c1s resolution at 5 GB is q95 |x| 0.16 (DNFs dropped).
- **Ladder (§4, G3 with C): REGRESSION.** Steps 1 and the tail hold in all four cells; step 2 fails on G3's FAIL; step 3 fails on p_rest (v2) 0.0016, carried by c8's in-order delay. Under v1's family (no in-order delay) p_rest reads 0.117.
- **R4/Z, the default-flip question (§2: R4 against main's code today):** c8 goodput 0.969, c8 in-order delay 1.383, c8 `cpu_cli` 1.026, c2 goodput 0.996 (`69c1/g3/host-score.txt`, RATIO69C).
- **§9.2's allowed-delay defaults, replaced by G3's R4 medians** as §9.2 provides (median over 12 rows of each row's median, `bbr48_score.row_readouts` on `69c1/g3/diag-ld.tgz`):
  - `wrtt` p50 per leg: 24.0 ms at c2; 24.0 and 87.5 ms on c8's legs;
  - quinn's send queue B per leg: 1 780 datagrams at c2; 854 and 335 on c8's legs.
- **Outcome (§11, FAIL, C MET): to the owner** with: the failing clauses (§14's table); the family split (non-CPU p 0.0010, CPU-only 0.039); the ladder label; C MET; D UNRESOLVED; and §9's verdict per clause:
  - **c8 in-order delay** (x +43 %, p 0.0001): cause **diagnosed, not confirmed.** The diagnosis is hole wait under a full sender store, which main shows too (`bbrrs-c8-delay.md`, `bbrrs-69c1-c8.md`); the send-buffer move that §9.5 names is seen but nets about zero (`bbrrs-c8-delay.md` §3.2: NOT SUPPORTED). §9.1 needs a registered run before any fix; the store-cap sweep (`bbrrs-c8-delay.md` §6) is owed, under `rec-defect-full-store-holes`.
    - §9.5 is not applied. Its clause and §11's gate route are both conditional on the send-buffer cause, which the rows do not support.
    - No `bbr_rs` fix round follows on this clause, by §9.4: the oracle has no in-order delay readout and no c8 cell, so no headroom can be shown (§9.6).
    - Routing is the owner's call (`docs/owner/pending-decisions.md` item 13). The gate-on default is a recommendation, not §11's route.
  - **c8 goodput** (x +2.7 %, p 0.0001): measured, the drain after the last new symbol carries most of the loss, roughly 75–100 % given the split's tick phase (T_src reads 44.400 s on 10 of 12 B rows). Inferred: the link to the hole excess. Its size does not replicate on K: dT_tail/dD_src is 0.72 on G3 against 0.27 on K; within an arm on K, r is −0.32 (B) and −0.60 (R4), n = 6; and B's tail moved 0.86 s between K and G3 on the same binary. No fix round, by §9.3's scope (the oracle has no c8 cell) and §9.6.
  - **c2 goodput** (x +0.3 %, p 0.005): §9.4's headroom is R4 against the oracle's best goodput at the allowed delay; the twin spread (0.1–0.3 %) is only the stop threshold for that headroom. The oracle's headroom on this cell is not read yet; the window rounds (`cc-fix-bbrrs-loaded-floor`) are scored on the simulator's c2 cells. §11 sends this clause with the jitter-sweep diagnosis (`cc-defect-bbrrs-c2-goodput`) alongside.
  - **c2 in-order delay** (x +1.7 %, p 0.026, flags as a clause): R4/B 1.017, R4/Z 1.001, Z/B 1.016. No fix round, by §9.4 and §9.6: the oracle has no in-order delay readout, so no headroom can be shown. Inferred, not tested: R4/Z 1.001 suggests the excess comes with the binary rather than with our BBR, but Z/B 1.016 sits inside c2's B resolution (q95 |x| 0.024) and has no p of its own.
  - **c8 `cpu_cli`** (x +3.0 %, p 0.007): §9.4, no fix round (bench 1.59 within 2.0).
- **What our BBR alone is, on this evidence:**
  - It removes the single-path collapse: main collapsed on 6 of 24 c1 rows at 5 GB, R4 on none.
  - c1s goodput: +5.6 % at 400 MB (solid: B's resolution 0.043). +14 % at 5 GB holds in direction, but B's resolution there is 0.16 and the median drops B's two DNFs (1.12 against B's non-collapsed rows).
  - c1d goodput: 0.998 at 5 GB; +5.2 % at 400 MB, inside B's resolution (0.081).
  - It costs 2.7 % goodput and 43 % in-order delay at c8 (R4/Z 0.969 and 1.383), through an engine defect it amplifies (diagnosed, unregistered), and 0.3 % goodput at c2.
- **Corrections (2026-12-02, after an independent result review).** Commit `c49161cf`'s subject and this section's first version said main collapsed on 8 of 24 rows; it is 6 (the two DNFs are among c1s's three). The same review moved the c8 cause from "confirmed" to "diagnosed", withdrew §9.5's application, and added the R4/Z column, the c2 in-order delay verdict and §9.2's G3 medians.
