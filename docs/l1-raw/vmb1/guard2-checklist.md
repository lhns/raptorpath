# Guard 2 / S06 merge checklist (VM batch 1, sessions 2 and 3)

Sources read:
- the registration on `github/vmb-amend2` `f517c020` (§4, §4.5, §5.2–5.4, Amendments 1 and 2, Fable's conditions, the rehearsal pins);
- `tools/l1` on `github/main` `58305199`. Its `tools/l1` is byte-identical to the B0 pin `706015b5` (harness67f, the code the VM runs): `git diff 706015b5 github/main -- tools/l1` is empty.

Line numbers cite these files: `s67_score.py` (S), `loopdiag_p67.sh` (P), `plan67.py` (PL), `place38_parse.py` (PP), `loopdiag_run_all.sh` (RA) and `loopdiag_p67pre.sh` (P0). The registration's own line references are at harness67e and have shifted; use the ones here.

## 0. How to read this

- **Read the stage files, not the summary.** The files are `$RUN/g2/score.txt`, `$RUN/sa/score.txt`, `$RUN/r1/score.txt`, `$RUN/r2/score.txt` and `$RUN/pool/score.txt` (PL `STAGE_DIR`). `$RUN/score.txt` is a grep of them (P:316). It drops `BELOW-FLOOR-HOLD` and every indented line.
- **There is no positive "ELIGIBLE TO MERGE" line anywhere.** The scorer prints only `GUARD2-ELIGIBILITY NOT ELIGIBLE` (S:142) and `guard 2 NOT ELIGIBLE` suffixes (S:808, 890, 935–969, 992). Eligibility is the AND of every row below. A missing file, a missing line or a line that does not match counts as **NOT ELIGIBLE**.
- **Outcome classes used below:**
  - **GO:** mechanical pass.
  - **READ:** Fable's written read in the Result, before the merge, is the only thing that clears it.
  - **RERUN:** not a finding. The stage is re-run and the merge waits.
  - **STOP:** a finding. No merge; diagnose first.
- **Archive session 2 before launching session 3.**
  - At each launch `loopdiag_run_all.sh` deletes the top-level `$RUN/score.txt`, `all-era.txt`, `DONE-ALL` and the rest (RA:336–341).
  - `persist` then overwrites `$ROOT/run/` (RA:335).
  - The stage dirs `g1/` and `g2/` survive, but session 2's summary and era log do not. Copy `$ROOT/run` aside (for example `~/vmb1-in/s2-done/`) first.
- **Dump twins:** `DUMP67=0` (the rehearsal result in Amendment 2). No `dump` stage runs, and no `$RUN/dump/` is expected. If one exists, it was run with `LD_DUMP67=1` by hand.

## 1. Stage completeness (check first, per stage g2, a, r1, r2, pool)

- **The stage ended ok.** In `$RUN/all-era.txt`:
  - regex `^LD-ALL stage (g2|a|r1|t|r2|pool) end ok=(0|1) ` (P:257);
  - and a `$RUN/<dir>/DONE` marker (P:260).
  - `ok=1` + DONE is GO for completeness.
  - `ok=0` means the battery rc was non-zero, or the slot table check failed (`^CHECK67[arp] done=(True|False) slots=(\d+)/(\d+)`, PL `check`; for G, `^ABORT-ROWS stage g2: (\d+) P38ROW lines`, P:251). Either way the stage did not run to its design: **RERUN**.
- **Block-1 stop.** Marker `$RUN/<dir>/FAILED-<stage>`, and the era line `^FAILED-(\S+) stage \S+ stopped by the block-1 rule` (P:229).
  - **No score.txt is written** (P:229 returns before P:246), so any verdict file there is stale.
  - **RERUN.** First read the `^BLOCK1-FAIL ` and `^BLOCK1 (g2 )?(OK|FAILED)` lines (S:1090–1091, S:1113–1114). The battery appends them to the stage ledger `$RUN/<dir>/ld.log` (loopdiag_battery.sh:887 for G, :1255 for A, R1, R2 and pool).
  - Before the re-run, score the abandoned ledger by hand: `python3 tools/l1/s67_score.py score <67a|67r|67p|67o> <dir>/ld.log`, or `scoreg g2 <dir>/ld.log`. Apply §10's carry-over rule to what it finds.
  - An S2 first row that reads S06-FAIL is a **STOP**.
- **Not started.** Marker `$RUN/<dir>/NOT-STARTED`, and the era line `^ABORT-BUDGET stage (\S+): (\d+)s left before LD_HARD \(need 1800\): not started` (P:221). No score.txt: **RERUN**.
- **Cut at LD_HARD.** Marker `$RUN/<dir>/TRUNCATED`; the line `^LD-BATTERY-TRUNCATED at LD_HARD \d+` in `ld.log` (or in `repl.log` for G) (P:227, P:242; read by S:91–93).
  - Every PASS, CLEAR or ELIGIBLE verdict is rewritten to `<name> TRUNCATED (...)` (S:96–108; R1-BLIND at S:885). **RERUN.**
  - **Not rewritten:** `S06-FAIL-ROWS 0`, `BELOW-FLOOR-HOLD no` and the absence of TAPER-NONZERO lines. Those cover only the rows that ran, so on a cut ledger they are not evidence.
- **Freshness.** Each `score.txt` mtime must be later than that stage's `^LD-ALL stage <s> battery rc=` era line (P:225).
- **Session end** (stdout `all.out`; the sentinels in `$RUN`):
  - `^LD-ALL-DONE$` + `DONE-ALL`: every stage ok (P:321).
  - `^LD-ALL-TRUNCATED$` + `TRUNCATED-ALL`, exit 7: a stage was cut or not started (P:323). The `NONPASS-IN-CUT-STAGE` lines in `$RUN/score.txt` list what the cut stages found (P:318).
  - `^LD-ALL FAILED: ` + `FAILED-ALL`, exit 5 (RA:343, P:324).
  - Anything but DONE means at least one stage below is RERUN.
- **Seat and binary, sessions 2 and 3** (`all-era.txt`). The session aborts otherwise, with no rows:
  - `^LD-ALL seat S2 binary dd0655d1a871e1c6c2f81756f22ff52d207559538f0fcdaef917c5e6401dc91a equals its pin` (P:97);
  - `^LD-ALL seat identity strings hold for ` (P:117);
  - `^LD-ALL suite-reuse HIT seat S2: ` (P:147).

## 2. §4.5 bullet 1: S2's suites and repeats are green (§2.2)

No scorer line; this is session 0's record. Files: `~/vmb1-in/s0-done/run/SESSION0.txt` (P0:196–209) and `$RUN/pre/repeat/REPEAT67.txt`.
- `^SUITES seat=S2 ok \(rc=\d+, gates findings: (none|.+); ` (P0:116, copied into SESSION0.txt). GO. A non-`none` gates finding is a failure shared with B0 (GATES-FINDING-ON-MAIN): the suites count as passed, but it is reported.
- `^REPEAT67 seat=S2 reached=30 of 30 failing_runs=0 failures=\[\] sim=\[\]$` (repeat67_run.sh:140). GO.
  - `reached` < 30 needs a `^REPEAT-CUT seat=S2 ` line written into the amendment. Amendment 2 records no cut.
  - Any `^ABORT-REPEAT seat=S2` would have stopped session 0.
- `^LD-ALL-SESSION0-DONE$`: recorded (Amendment 2, "Session 0, third launch").
- Sessions 2 and 3 rest on it through the suite-reuse HIT line (§1).
- **Status: met** (recorded 2026-11-29, 0 failures, 30 of 30, sim targets twice).

## 3. §4.5 bullet 2a: G2 PASS (session 2, `$RUN/g2/score.txt`)

- **The gate line** `^GATE-67G2 (PASS|FAIL|UNSCOREABLE|NO VERDICT|TRUNCATED)\b(.*)$` (S:1466–1481):
  - `PASS`: GO.
  - `FAIL (...)`: a finding (GATE-41d FAIL, an S06-FAIL row, or G2-TAPER-NONZERO; S:1449–1464). **STOP.** Session 3 must then launch with `LD_G2_FAIL67=1`, which drops S2, R2 and the pool block (P:24–25, P:32; §5.2). The line also names any UNSCOREABLE and NO VERDICT causes; a FAIL outranks them (#157).
  - `UNSCOREABLE (...); re-run`: an abort token, `S06-DNF-RULE NOT EVALUATED`, no S2 row in a cell, S2 dropped, or an unreplaced witness failure. **RERUN** G2. It never sets `LD_G2_FAIL67`, and session 3 may still run with its S2 arms.
  - `NO VERDICT (...)`: more than 4 voided slots. **RERUN.**
  - `TRUNCATED`: **RERUN.**
- **score41d's own lines, the registered "p > 0.05"** (they must agree with the gate):
  - `^GATE-41d(\[rank-minp\])? (PASS|FAIL|NO VERDICT)\b.*\(p=([0-9.]+);` (place41b_score.py:356, :358, :373);
  - `^VERDICT (GATE-41d (PASS|FAIL)|NO VERDICT, re-run|UNSCOREABLE \(abort .*)` (PP:1577–1582).
  - GATE-67G2 PASS requires GATE-41d PASS, so they cannot disagree; read p for the Result.
- **S06-FAIL rows in G2 (§4.5 bullet 3).** There is **no column-0 count line in G**. Read all three:
  - the per-cell table `^  (c1s-400|c1d-400|c2-100|c8-100)\s+CAND\(S2\) rows \d+ .*S06-FAIL (\d+)$` (S:1402–1403): every count must be 0;
  - the indented rows `^  S06-FAIL \S+ CAND s\d+ rep\d+` (S:1428, S:1430): none;
  - the GATE line must not contain `S06-FAIL row\(s\)`.
  - Any hit is **STOP**.
- **The taper check on G2 rows.** `^  G2-TAPER-NONZERO \S+ CAND s\d+ rep\d+ ` (S:1438): none. Any hit is **STOP**. It is read on every row run, replacements included (S:1436), and a clean replacement never clears it.
  - **Absence-based:** a row with no `taper=` field reads as 0 (S:1354). G2 prints no positive taper reading.
  - Positive witness (host, from the pulled ledger):

    ```sh
    python3 -c "import json,sys;r=[json.loads(l[7:]) for l in open(sys.argv[1]) if l.startswith('P38ROW ')];c=[x for x in r if x.get('arm')=='CAND'];print(len(c),sum(1 for x in c if (x.get('w67g') or {}).get('taper')==0 and (x.get('w67g') or {}).get('plost')==0))" g2/ld.log g2/repl.log
    ```

    The scorer reads `repl.log` too (P:246), so pass both files.

    Both numbers must be equal and at least 48 (`w67g.taper` and `plost` present and 0 on every S2 row).
- **The DNF rule** (#41):
  - `^S06-DNF-RULE NOT EVALUATED (\S+)` (S:1411): UNSCOREABLE, **RERUN**;
  - `^S06-DNF-RULE not applicable (\S+)` (S:1414): an S1 row DNF'd in that cell, so S2 DNFs there are not S06-FAIL. Reported, GO.
- **Witnesses:**
  - `^  WITNESS-FAIL \S+ (CAND|BASE) .* not replaced` (S:1435): UNSCOREABLE;
  - `^  W-ROUTE ` (S:1443): rr > 0 on a Bulk row, reported with the row;
  - `^LD-PLAN67 STATE drop_s2=0$` (S:1418) must read 0.

## 4. §4.5 bullet 2b: AS PASS (session 3, `$RUN/sa/score.txt`)

- **The AS line** `^AS (PASS|FAIL|UNSCOREABLE|NO VERDICT|TRUNCATED)\b(.*)$` (S:775–776, repeated at S:803). The summary is `^VERDICT-67A (AS \S+( VERDICT)?); (A1 \S+( VERDICT)?); S06-FAIL rows (\d+)(; S2-TAPER-NONZERO rows (\d+); guard 2 NOT ELIGIBLE)?$` (S:808).
  - `PASS (p=...; PASS iff p > 0.05)` (S:774): GO.
  - `FAIL`: **STOP** (§4.5, "Any S06-FAIL or AS FAIL: no merge").
  - `UNSCOREABLE (abort ...)` (S:749): **RERUN**.
  - `UNSCOREABLE (CANDIDATE-CRASH S2 n=<k> in <cell>: ...)` (S:754): S2 crashes put a cell under 10 live rows. A finding to investigate, not cleared by a plain re-run (#152): **STOP** until diagnosed.
  - `UNSCOREABLE (fewer live rows than the minimum: ...)` (S:756): **RERUN**.
  - `NO VERDICT (more than 4 replaced slots ...)` (S:758): **RERUN**.
  - `TRUNCATED`: **RERUN**.
- **S06-FAIL rows in A (§4.5 bullet 3).** `^S06-FAIL-ROWS (\d+)$` (S:805) must be `0`. On a hit, `^S06-FAIL rows: [1-9]` (S:802) and `^  S06-FAIL (c2-100|c8-100) S2 ` (S:706, S:708) name the rows. Any hit is **STOP**.
- **The taper check on every S2 row of A:**
  - `^  S2-TAPER-NONZERO A ` (S:140) and `^GUARD2-ELIGIBILITY NOT ELIGIBLE \(S2-TAPER-NONZERO on \d+ S2-family row\(s\) of stage A` (S:142) must both be absent, with no `; S2-TAPER-NONZERO rows` suffix on VERDICT-67A. Any hit is **STOP**.
  - Absence-based as in G (S:132).
  - Positive witness: the reported line `^  (c2-100|c8-100) S2  n=\d+ .* taper 0 pslot [1-9]\d*$` (S:649–652). It is a median, so also run the ledger check of §3 on `sa/ld.log` with `P67ROW ` (`l[7:]`), `arm=='S2'` and `w67`.
- **Below-floor hold (§4.5 bullet 4).** Read in `sa/score.txt` only: P:316 and S:111 omit it, so it never reaches `$RUN/score.txt` or the NONPASS list.
  - `^BELOW-FLOOR-HOLD (no|YES \(.*\))$` (S:807): `no` is GO, subject to the next sub-item. `YES (c2-100[, c8-100])` is **READ** (§4.2 "the merge waits for a read of those rows"; Fable's condition 3).
  - Per cell: `^  (c2-100|c8-100): S2 cell median (\S+); S1 cell median (\S+) .* -> BELOW-FLOOR-HOLD \1 (HOLD|clear)$` (S:716–717). **Require `S2 cell median` to be a number, not `-`.** With no `below_floor` readings the flag reads `clear` (S:610–615; checked with synthetic rows). `-` is **RERUN**, or READ if the rows are otherwise complete.
  - Per row: `^    S2 s\d+ r\d+ below_floor=(\S+) fill_coded=(\S+) ratio=(\S+)( HOLD)?$` (S:719). **A per-row ` HOLD` can print while the cell reads `clear`** (checked: 1 row HOLD, cell clear), and it does not feed `BELOW-FLOOR-HOLD`. The registration's flag is the cell median, so a per-row HOLD with the cell clear is not a registered hold. Treat it as READ to be safe (§7, disagreement 3).
  - c8's limit uses H-B = 122, which is not registered (#66, from `acct-c8.txt`); c2's is 854.
- **A's execution witnesses** (needed only if R1 reads R1-BLIND; §6). No single line says this. They count as met iff all of the following hold:
  - AS reads PASS, so it was scored. By S:733 and S:517–520, that means at least 10 LIVE S1 rows and 10 LIVE S2 rows per cell. Each such row passed its preconditions (S:313–322): S2 `pslot > 0` with `[SPAN]` median rr > 0; S1 `taper > 0` with `plost = taper` and rr > 0. A failing row is VOID-WITNESS and is not counted.
  - **The DNF caveat:** a DNF row keeps LIVE with its precondition failures dropped (S:401). Check `^  NONLIVE ` (S:697) and the ledger's S2 DNF rows for `pslot > 0`.
  - Reported medians, `^  (c2-100|c8-100) S2  n=\d+ .* pslot [1-9]` and `^  (c2-100|c8-100) S1  n=\d+ .* taper [1-9]` (S:649–652), are consistent.
- **Reported only:**
  - `^MINIMUM-COUNTS ` (S:738);
  - `^CANDIDATE-CRASHES \(reported; .*\): S2 ` (S:745), S2 crashes in a cell that still has 10 live rows: worst rank in AS, not blocking (#152);
  - the rate table and the CPU `OWNER-FLAG YES` (S:672), an owner flag that decides no clause.
- **Abort tokens.** `^PLAN 67 STAGE A .*ABORT-TOKENS (none|.+)$` (S:691) must read `none`.

## 5. §4.5 bullet 2c: R1 PASS or R1-BLIND (session 3, `$RUN/r1/score.txt`)

- **The R1 line** `^(R1 (PASS|FAIL|UNSCOREABLE|NO VERDICT|TRUNCATED)\b.*|R1-BLIND)$` (S:883–889). The summary is `^VERDICT-67R (A1-R [^;]+); (R1[^;]*)(; S2-TAPER-NONZERO rows (\d+); guard 2 NOT ELIGIBLE)?$` (S:890).
  - `R1 PASS`: GO, subject to the vacuity checks below.
  - `R1-BLIND` (bare token, S:883): GO only with §4's A witnesses and §6's R2 witnesses met (Fable's condition 3).
  - `R1 FAIL`: **STOP**.
  - `R1 UNSCOREABLE (abort|no S1 or S2 row|INCOMPLETE: ...)` (S:870–874): **RERUN**.
  - `R1 UNSCOREABLE (unreplaced void rows leave <k> of the registered 12 S1 rows ...)` (S:878): **RERUN**.
  - `R1 NO VERDICT (more than 2 replaced slots)` (S:875): **RERUN**.
  - `R1 TRUNCATED` (including R1-BLIND on a cut ledger, S:886): **RERUN**.
- **S06-FAIL rows in R1 (§4.5 bullet 3).** There is no column-0 count line. Read:
  - the clause detail `^  S1 taper = 0 on (\d+) of (\d+) LIVE rows \(R1-BLIND iff more than half: (True|False)\); every S1 row completes: (True|False); S2 rows that did not complete: (.*); S06-FAIL rows: (\d+)$` (S:852), whose last group must be `0`;
  - `^    S06-FAIL S2 s\d+ r\d+: ` (S:854): none.
  - **Read the count even when R1 is UNSCOREABLE or NO VERDICT.** Those pre-checks outrank `R1 FAIL` (S:876, S:883), so an S06-FAIL can sit under a void verdict. Any non-zero count is **STOP**.
- **Vacuity check: R1 PASS can carry no S2 evidence.** This was checked on host Python with synthetic ledgers through `score_r1`. Each of these read `VERDICT-67R A1-R PASS; R1 PASS`:
  - 12 of 12 S2 rows NO_DATA;
  - 12 of 12 VOID-RC without `pslot=`;
  - 12 of 12 LIVE DNF without `pslot=`.

  Such rows fail `pre_ok`, so S:848 drops them from the hold set. Only an arm with zero rows trips S:865. A DNF row stays LIVE (S:401), so it also counts in `READOUT S2 n=` (S:857, S:861) and prints no NONLIVE line. No score.txt line closes this gap. Use the ledger instead:

  ```sh
  python3 -c "import json,sys;r=[json.loads(l[7:]) for f in sys.argv[1:] for l in open(f) if l.startswith('P67ROW ')];k={};[k.setdefault((x['cell'],x['seed'],str(x['rep'])),[]).append(x) for x in r if x['arm']=='S2'];print(len(k),sum(1 for v in k.values() if any(x['status']=='LIVE' and not x.get('dnf') and (x.get('w67') or {}).get('pre_ok') and ((x.get('w67') or {}).get('pslot') or 0)>0 for x in v)))" r1/ld.log
  ```

  Both numbers must be 12: each S2 slot holds a completed LIVE row with its witnesses, either the original or its replacement. Anything less is **READ** (not registered; disagreement 4). An S2 DNF row with `pslot > 0` is already an R1 FAIL whenever every S1 row completes.
- **When every S1 row does not complete, the comparison is skipped.** If S:852 reads `every S1 row completes: False`, the S2 completion comparison is skipped and R1 PASS is vacuous (plan 64's rule, as registered). Record it in the Result; **READ** recommended.
- **The taper check on every S2 row of R1:** `^  S2-TAPER-NONZERO R1 ` / `^GUARD2-ELIGIBILITY NOT ELIGIBLE \(.* of stage R1` (S:887, S:140–142) absent. Any hit is **STOP**.
- **A1-R** (`^A1-R (PASS|FAIL|UNSCOREABLE.*|NO VERDICT.*|TRUNCATED.*)$`, S:882) is guard 1's clause, not guard 2's. See §9.

## 6. §4.5 bullet 4b: R2-HOLD (session 3, `$RUN/r2/score.txt`)

- **The verdict** `^R2-HOLD (CLEAR|FIRED|UNSCOREABLE|TRUNCATED)\b(.*)$` (S:991). The summary is `^VERDICT-67P R2-HOLD .*$` (S:992).
  - `R2-HOLD CLEAR (not fired at this resolution)` (S:972): GO.
  - `R2-HOLD FIRED (holds the S06 merge until read)` (S:966): **READ** (Fable's written verdict, recorded in the Result before the merge; §4.4 "read and diagnosed").
  - `R2-HOLD UNSCOREABLE (abort ...); guard 2 NOT ELIGIBLE` (S:935): **RERUN**.
  - `R2-HOLD UNSCOREABLE (R2 VOID: the mechanism did not run; ... blind seat <S>)` (S:937): **RERUN** R2.
  - `R2-HOLD UNSCOREABLE (CANDIDATE-CRASH P2T n=<k> in twins: ...)` (S:939–941): a finding. **STOP** until diagnosed.
  - `R2-HOLD UNSCOREABLE (live twin rows P1T <n> ..., minimum 5[; more replaced slots than the cap])` (S:943): **RERUN** the twins.
  - `R2-HOLD UNSCOREABLE (a counted twin row lacks ...)` (S:945): **RERUN**.
  - `R2-HOLD UNSCOREABLE (mixed account labels: ...)` (S:968): **RERUN**.
  - `R2-HOLD TRUNCATED`: **RERUN**.
  - FIRED outranks an unread U (S:964–969).
- **Sub-readings, for the Result:**
  - `^  R2-HOLD \((i|ii)\) (U|oldest_unchanged_max): exact one-sided Mann-Whitney .* p = ([0-9.]+) \(smallest attainable p ([0-9.]+);` (S:962). FIRED iff some p ≤ 0.05.
  - `^  R2-HOLD \(i\) U: not read` (S:957).
  - `^  MIXED account labels` (S:954).
  - `^  NOTE: ACCT-LAST rows` (S:926).
  - `^LIVE TWIN ROWS: P1T (\d+) \(crashes (\d+)\), P2T (\d+) \(crashes (\d+)\) \(minimum 5 per seat` (S:929).
  - `^CANDIDATE-CRASHES .*: P2T twins n=` (S:931) is reported only.
- **R2's execution witnesses** (needed only for R1-BLIND):
  - No `^R2-BLIND (P1|P2): ` line (S:913).
  - This is a **majority** rule (S:911): up to 3 of 6 P1 or P2 rows may lack the witness without firing.
  - It reads **P1 and P2 only** (S:908). The twins P1T and P2T, which R2-HOLD tests, have no mechanism witness beyond the seat identity strings (PL `SEATS`).
  - Positive medians: `^  P1  n=\d+ .* taper [1-9]` and `^  P2  n=\d+ .* taper 0 pslot [1-9]\d* rr_med (\S+)` with rr_med > 0 (S:979–980).
  - Per-row P1/P2 values are not printed for LIVE rows; read `w67.taper`, `pslot` and `rr_med` from `r2/ld.log` for an every-row check.
  - The rehearsal's R2 smoke witness passed (Amendment 2, "Session 1, second launch").
- **The taper check on P2 and P2T:** `^  S2-TAPER-NONZERO R2 ` / `^GUARD2-ELIGIBILITY NOT ELIGIBLE \(.* of stage R2` (S:989, S:140–142) absent, with no suffix on VERDICT-67P. Any hit is **STOP**.
  - P2 rows have no S06-FAIL label (`s06_outcome` reads seat S2 only, S:344), so this line is their only taper check.

## 7. The pool block (session 3, last stage, `$RUN/pool/score.txt`)

- The verdict is reported only: `^VERDICT-67O (REPORTED-ONLY|TRUNCATED)` (S:1017). It decides nothing.
- **The taper check on S2P<pool> rows:** `^  S2-TAPER-NONZERO pool ` / `^GUARD2-ELIGIBILITY NOT ELIGIBLE \(.* of stage pool` (S:1016, S:140–142) absent. Any hit is **STOP**.
  - VERDICT-67O carries no suffix (S:1017), so read the GUARD2-ELIGIBILITY line. It does reach `$RUN/score.txt` (P:316).
- If the pool block is NOT-STARTED or TRUNCATED (it runs last), its S2 rows are partly unread. The decision is open (disagreement 7): either the merge waits for the pool session, or the bullet is read over the rows that ran.

## 8. §4.5 bullets 5 and 6, and the other merge conditions with no scorer line

- **T2 red on S1 and green on S2 (§2.1 item 3, Fable's condition 1).** No printed line in this batch. The record is:
  - Amendment 2, "VM pre-pin checks" item 2: S1 rc 101 twice at `taper=127 pslot=None`; S2 `taper=0 pslot=Some(192)` twice;
  - the carry rule: `git diff S1 S2 -- raptorpath | git patch-id --stable` = `32a5afdc…` at the final pins ("Seat heads after the session-0 abort");
  - session 0's `REPEAT67 seat=S2 ... sim=[]`, where `sim_s06_nack` ran twice and green.
  - **Met.**
- **The S2 gating command (Fable's condition 2):** met (`~/vmb1-in/gate-final.log`, Amendment 2 VM check 1).
- **The ADR-0084 Amendment 1 rewrite before the merge** (Amendment 1 item 1; Fable's condition 3). No printed line. `adr84-amend` (`45625023`) is an ancestor of `github/main`. Main's ADR-0084 reads "S06 merging on its own guard-2 PASS" (lines 47, 125, 235), and no "stacked build" string remains in `docs/adr`. **Appears met.** The coordinator should confirm ADR-0079's Status sentence and the guard-1 BASE sentence, then record it.
- **The binid check of §5.3 (after the merge).** No scorer line.
  - **References** (SESSION0.txt, written by the grep at P0:205; `$RUN/pre/binid/BINID.txt`):
    - `^BINID S2 sha256=dd0655d1a871e1c6c2f81756f22ff52d207559538f0fcdaef917c5e6401dc91a commit=150020e1`
    - `^BINID S1 sha256=1460d9441fc4a5944e8401a58da7f87286ba671ba8a06fa720ee290ab0755b8b`
    - `^BINID67 PASS$`
    - All were built at `$LD_ROOT/b67work`.
  - **The post-merge build.** It cannot use `binid67_run.sh`, which knows only the seat dirs and fails on equal shas (binid67_run.sh:41–44). Call `binid_run.sh` directly with `BI_WORK=$LD_ROOT/b67work` on a fresh work dir, `main=<merged-main.tgz>` (same layout: repo root plus a COMMIT file) and `S2=<S2.tgz>`.
  - `^BINID main sha256=(\S+)` must equal `^BINID S2 sha256=(\S+)` and the reference above. Any mismatch is a hold: revert, or give the merged tree its own guard (§5.3).
  - Also record the source-tree check: `git diff <S2 pin 150020e1> <merge> -- . ':!docs' ':!tools'` empty (roadmap files are under docs).
  - The merge commit is `--no-ff` and carries a `binid: expected-change <reason>` line (ADR-0082). `binid.yml` must be green on that push.
- **Guard 1 merges first** (§4's deviation note). S2 = S1 + `s06-delete`. If S1 does not merge, the binid rule needs S06 re-seated on main with a new Stage G2: the guard-2 result stands as ADR-0079's guard, but it does not merge as built. Guard 1's clauses, outside this checklist:
  - `^GATE-67G1 PASS$` (g1/score.txt);
  - `^A1 PASS \(p=` (sa/score.txt, S:795–797);
  - `^A1-R PASS$` (r1/score.txt, S:882);
  - `^VERDICT-67T T PASS$` (tun/score.txt, S:1285);
  - plus main == S1 under binid (`1460d944…`) before the S2 merge.

## 9. NO_DATA and crash rules (all stages)

- **Never replaced** on S1 or the S2 family (S2, P2, P2T and their pool arms): `plan67.NODATA_KEPT`, PL `replaceable`. They stay crashes: worst rank in AS and A1, crash counts in R2.
- **Replaceable** on B0, P1 and P1T (#49, #49f). VOID-RC is never replaced.
- In G, NO_DATA is not in 41d's REPLACEABLE (PP:1470), so it stays a crash at worst rank.
- `^NO_DATA ROWS: (\d+)` (S:149) is printed per stage. **Its text says "each retried once", which is false for S1 and S2-family rows** (disagreement 8).
- **Candidate crashes:**
  - `CANDIDATE-CRASH` inside an UNSCOREABLE verdict (AS: S2; R2-HOLD: P2T) is a finding: **STOP** until diagnosed.
  - `CANDIDATE-CRASHES` (reported) is not blocking.
  - In R1, crashes on S2 are not caught by any verdict (§5 vacuity check).

## 10. The decision, mechanically

**ELIGIBLE TO MERGE** iff every one of these holds:
1. §1: g2, a, r1 and r2 all `end ok=1` with DONE; none TRUNCATED, NOT-STARTED or FAILED-<stage>; score.txt fresh.
2. §2: the `SUITES seat=S2 ok` and `REPEAT67 seat=S2 ... failing_runs=0` lines (met).
3. §3: `GATE-67G2 PASS`; every per-cell S06-FAIL count 0; no `G2-TAPER-NONZERO`; the ledger taper check passes.
4. §4: `AS PASS`; `S06-FAIL-ROWS 0`; no `GUARD2-ELIGIBILITY NOT ELIGIBLE`; `BELOW-FLOOR-HOLD no` with both S2 cell medians numeric, or `YES` with Fable's written read in the Result (per-row HOLDs read too).
5. §5: `R1 PASS` with the ledger count reading 12 / 12 (else READ); or `R1-BLIND` with §4's A witnesses and §6's R2 witnesses met. The S06-FAIL count is 0 in either case, and there is no `GUARD2-ELIGIBILITY NOT ELIGIBLE`.
6. §6: `R2-HOLD CLEAR`, or `R2-HOLD FIRED` with Fable's written read that clears it; no `GUARD2-ELIGIBILITY NOT ELIGIBLE`.
7. §7: no `GUARD2-ELIGIBILITY NOT ELIGIBLE` in pool/score.txt (and a decision recorded if the pool block was cut).
8. §8: the T2 record (met), the ADR-0084 rewrite (appears met; confirm), guard 1 merged with binid main == S1, and after the merge binid main == S2 (`dd0655d1…`).

**What needs Fable's written read:**
- `BELOW-FLOOR-HOLD YES`, per-row ` HOLD` lines, or an S2 cell median of `-`;
- `R2-HOLD FIRED`;
- the R1 vacuity cases: S2 crash or void rows, or `every S1 row completes: False`;
- acceptance of `R1-BLIND` against the A and R2 witnesses;
- a pool block cut before all its S2 rows ran.

**What stops the merge as a finding:**
- GATE-67G2 FAIL, AS FAIL or R1 FAIL;
- any S06-FAIL;
- any G2-TAPER-NONZERO or S2-TAPER-NONZERO;
- `CANDIDATE-CRASH` (AS, R2-HOLD);
- a binid mismatch.

**Re-run:** any UNSCOREABLE (other than CANDIDATE-CRASH), NO VERDICT, TRUNCATED, INCOMPLETE, NOT-STARTED or block-1 stop.

**Carry-over rule.** A STOP found in any ledger of the batch survives every later re-run: an S06-FAIL, a G2- or S2-TAPER-NONZERO row, or a CANDIDATE-CRASH. That includes abandoned, blocked, cut and aborted ledgers, scored by hand per §1. The registration never clears them by replacement, and a clean re-run does not clear them either. Each one needs its diagnosis in the Result before eligibility is read.

## 11. Disagreements and gaps (text against code)

1. **No printed ELIGIBLE line.** §4.5's "ELIGIBLE TO MERGE" is never printed. The scorer prints only NOT ELIGIBLE (S:142 and the R2-HOLD suffixes). The decision is the coordinator's conjunction (§10).
2. **The §4.5 body lacks the S2-TAPER-NONZERO bullet.** It exists only as Proposed text (Amendment 2 #159, "the body does not hold it yet"). The code enforces it on A, R1, R2 and the pool block (S:126–143). Treat it as binding.
3. **Below-floor:**
   - it is missing from `$RUN/score.txt` (P:316 grep) and from the NONPASS list (S:111);
   - missing readings print `clear` (S:610–615);
   - per-row ` HOLD` (S:619, S:719) is not folded into `BELOW-FLOOR-HOLD` (S:807);
   - c8's H-B level 122 is not registered (#66).
4. **R1 PASS with crashed or DNF-without-pslot S2 rows** (checked with synthetic ledgers on host Python: NO_DATA, VOID-RC and LIVE-DNF cases all read R1 PASS). §4.3's "every S2 row whose witnesses hold" read literally admits it. Amendment 2 #77 says an S2 crash "with its preconditions met" can fail R1, but crashes usually print no `pslot=` and fall out (S:848). R1 has no S2 live minimum. The same applies to unreplaced S2 VOID-WITNESS rows inside the cap of 2.
5. **S06-FAIL counts have no column-0 line in G2 or R1** (only A has `S06-FAIL-ROWS`, S:805). In R1, the abort, INCOMPLETE and NO VERDICT pre-checks outrank `R1 FAIL` (S:876), so §4.5's "zero S06-FAIL in G2, A and R1" must be read from the detail lines.
6. **The R1-BLIND condition has no printed witness line.**
   - "Accepted only with A's and R2's witnesses met" (Fable's condition 3) is composed by hand.
   - R2-BLIND is a majority rule on P1 and P2 only (S:908–912). The twins have no mechanism witness, and P1/P2 per-row values are not printed.
   - A's witness is implied by AS being scored, except for S2 DNF rows, whose precondition failures are dropped (S:401).
7. **The pool block's place in eligibility.** The Proposed §4.5 text includes it, but it is the last stage of 67x and can be cut or not started; §5.2 moves it to its own session if session 3 runs long. Nothing says whether the S06 merge waits for it.
8. **The NO_DATA ROWS text** (S:149: "each retried once") contradicts `plan67.replaceable` / `NODATA_KEPT` for S1 and the S2 family.
9. **The taper checks are absence-based.** A missing `taper=` or `plost=` field reads 0 (S:132, S:1354; the R1 smoke at S:1058). G2 has no positive per-row print; use the ledger check.
10. **Truncation rewrites verdict lines only** (S:104–108). `S06-FAIL-ROWS 0`, `BELOW-FLOOR-HOLD no` and an absent TAPER line on a cut ledger are partial readings.
11. **Block-1 stops and NOT-STARTED leave no score.txt** (P:221, P:229 before P:246). A leftover file in the stage dir is not that session's verdict.
12. **Session 2's summary is not kept across session 3** (RA:336–341, RA:335). Archive it first.
13. **§5.3's post-merge comparison has no harness command.** `binid67_run.sh` cannot compare main against a seat (seat dirs only; equal shas are FAIL, :41–44), so `binid_run.sh` must be called directly at `b67work`.
14. **The task lists dump twins, but `DUMP67=0`:** no dump stage runs in 67x.
