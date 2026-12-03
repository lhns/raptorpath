# Seat calibration: draft registration, revision 2 (2026-12-03, DRAFT, not registered)

Revision 2 takes the seven decisions of the review of 1184e5fd (Fable's sims: `docs/l1-raw/seatcal/review/`, copied unchanged under a header line; the sims of revision 1 are replaced by `docs/l1-raw/seatcal/seatcal_power.py`, which simulates THIS design).

Question: do identical files, installed as separate seats, read differently at c8 Auto, and does a seat mechanism with fresh installs remove it? Motive: aa5 / aa7 (`aa-calibration-result.md` §8): the guard's statistic is exact, but two identical seats differed at c8 (exact family p 0.0489 on aa5, pool p 0.0190 on aa7), and the seats differed only by file instance, path string and install order. Position in the group was balanced and flat at c8.

Form: `guard-offbulk.md` (offbulk-v2) §3.3 and §4.5. Harness (new files, pinned before rows, §9): `plan_seatcal.py`, `seatcal_score.py`, `loopdiag_seatcal.sh`.

## 1. Binary and seats

- **One binary: e0207b507c97aed7e6fe8bbbc039168a3bfd640e95f1331c0c0995b6d3654f73** (the S build, commit 2f473d83). Why this and not the stack BASE 9357557f: it is the binary aa5 and aa7 ran, so the calibration tests the observed anomaly and not a neighbour of it, and it is the only build that prints `ldm`, so `ldm[2]` (spans 61 to 7 501 on one binary) exists. If an effect is found, repeating on 9357557f is a follow-up, not part of this registration.
- **Source file:** the artefact kept in the off-Bulk A/A confirmation session's run directory (`binsob/BASE-raptorpath`, 8 491 344 bytes), uploaded as the rehearsal's `LD_BIN_PREBUILT_K`, sha-checked against the pin above (`LD_BIN_SHA_K`). Nothing is built in the session.
- **Six copies, K1 to K6**, each `install -m 0755 -o root -g root` from that one file to `<shm>/bin-K<i>/raptorpath` (equal-length paths; aa5 had 34, 34, 33 characters). Any copy whose sha256 is not the pin is `ABORT-SEAT`.
- **Re-install:** all six copies are removed and installed again from the same file to the same paths between group 6 and group 7 of K1 (no extra rows). The install epoch and `stat` inode of each copy are recorded before every group.
- The copies are the only difference between arms: `[GATES]`, the driver line and the row env are identical for every arm (witness, §4).

## 2. Cell, rows, order

- **Cell:** A c8 Auto (`c8-100`, 600 MB, Auto hint, the off-Bulk A stage's cell spec, wire sampler on every row as in aa5).
- **Seeds, deliberately reused:** K1 uses the A-stage seeds 42 and 7, K2 the confirmation's 43 and 8, so each part reads the cell it calibrates and the netem realisations are those of aa5 / aa7 / naa7.
- **Part 1, stage K1:** 12 groups x 6 copies = **72 rows**, 12 per copy. Group g (0 to 11): seed 42 for even g, 7 for odd g, rep g // 2 + 1. Install 1 for g 0 to 5, install 2 for g 6 to 11.
- **Order (`order: randomised 20261204`):** within each group the six copies run once each, in an **independent uniform permutation per group**, drawn from `random.Random(20261204)` (Python 3 Mersenne Twister): for g = 0 to 11 in turn, `shuffle` the list [K1, K2, K3, K4, K5, K6] in place. The realised table and its sha256 are printed into the ledger at session start (`SEATCAL-DRAW K1 sha256=...`) and the hash is frozen in `test_plan_seatcal.py`, so a change of Python or of the code that moves the draw fails a test, not a row. Realised K1 hash: `67e493ccc49fed5e82c61c53ffcc7ce516c87e995c33b08143e2d075a225b3c0`.
- **Part 2, stage K2:** 12 groups x 2 arms = **24 rows** (arms B and C), seeds 43 (even g) and 8 (odd g), rep g // 2 + 1.
  - **Seats:** B is the file at `<shm>/bin-K1/raptorpath`, C the file at `<shm>/bin-K2/raptorpath` (their paths fixed per arm, as the guard's seats are; K3 to K6 are unused in K2).
  - **Fresh installs:** before EACH group both files are removed and installed again from the source file, and each row carries an install witness (path, sha256, inode, install epoch; the epoch must be later than the previous group's).
  - **Order draw:** the arm order within each group is B,C or C,B, six of each over the 12 groups, drawn from `random.Random(20261204)` after the K1 draw (shuffle of the list of six "BC" and six "CB"). Realised K2 hash: `8c2c7d456edbcd29e5797d45bb4e66050043dcd505c37199e961a3c08d52d5ea`.
- **Replacement:** a row void that the form's §4 lets a slot be replaced for (`guard-offbulk.md` line 206) re-runs **the whole group** in its registered order (the voided group's rows are discarded, the re-run's are scored); at most 2 re-run groups per stage; a third reads UNSCOREABLE. The time allowance is 600 s per stage (one K1 group or three K2 groups); a second re-run in K1 draws on the 960 s slack between the 9 840 s worst case and LD_HARD, and is started only if the form's 900 s replacement rule leaves room. A crash row is a finding, is never replaced, and leaves its stage UNSCOREABLE.

## 3. What is read, and the tests (Part 1)

Clauses (six, at A c8, on every row): `goodput`, `cpu_cli/GB`, `cpu_srv/GB`, `inorder_delay_mean`, `coded_share`, and the law gauge `ldm[2]`. Values: log for the first four, raw for coded share, log1p for `ldm[2]`. `ldm[2]` is a clause of the family like the others (no separate veto).

All three tests start from the 12 x 6 table of values, **centred on its group means and on its position means** (position = place in the group). The copy and position tests take SS = sum over the levels of a label of the squared mean of the centred values with that label; the interaction test takes the statistic given in the table. The reference set is **exactly the design's draw**: within each group, labels reassigned by every permutation of the six (6!^12), sampled with 100 000 draws, `random.Random(4141)`, the same draws for the six clauses. One p per clause; the **family p** is the min-p over the six clauses calibrated on the same draws (the form's rank-minp construction).

| Test | Label | Reads | Name |
|---|---|---|---|
| copy | the 6 copies (paths), pooled over both installs | an effect that persists through the re-install | **copy-bound** (file instance, path string and install order are aliased in this design) |
| interaction | the 12 (copy, install) cell means: sum over the 6 copies of (install-1 mean - install-2 mean)^2, the pooled copy means removed | an effect that differs between the two halves of the session | labels a copy hit as **changed at the re-install** (aliased with first versus second half of the session); alone it is reported, not a finding |
| position | the 6 positions, centred on group and copy means instead | the place in the group | **position** |

Variance components (method of moments, in row-sd units) are reported per clause, not tested; so are the per-copy and per-(copy, install) means, the copy x position table of goodput, and the wire window share per copy.

**What the tests can and cannot separate.** The copy test reads an effect of the six files that is common to both installs, or one that is not separable from the re-install. The interaction test reads the difference between the two halves of the session per copy (the install and the half of the session are aliased). The label is one-sided: copy <= 0.05 and interaction <= 0.05 reads "changed at the re-install"; copy alone reads "copy-bound, persisted or not separable"; interaction alone is reported and is not a finding (the install test is not a route to a finding, so its power does not enter the chance of a finding). Against an install-bound effect the power of the registration is therefore the copy column below. The persisted-versus-changed discrimination is measured only for the two pure cases in the table (a pure copy-bound effect fires the interaction test at about its size); a mixture is unmeasured.

**Power and size of this design** (`seatcal_power.py`, 400 simulations per row, the null row apart, 299 draws, seed 20261204, row sd 1, a unit group effect; rejection rate of the family p at 0.05; the two bound columns are effects of the stated sd in row-sd units on 1 or 3 of the 6 clauses, ± 0.025):

| True situation (effect sd in row-sd units; clauses carrying it) | copy | interaction | position |
|---|---|---|---|
| nothing (2 400 simulations, seed 31) | 0.04 | 0.04 | 0.04 |
| copy-bound 0.5, 1 clause | 0.42 | 0.04 | 0.03 |
| copy-bound 0.5, 3 clauses | 0.77 | 0.02 | 0.03 |
| copy-bound 0.9, 1 clause | 0.87 | 0.03 | 0.04 |
| copy-bound 0.9, 3 clauses | 1.00 | 0.02 | 0.01 |
| install-bound 0.5, 3 clauses | 0.38 | 0.38 | 0.04 |
| install-bound 0.9, 3 clauses | 0.80 | 0.85 | 0.06 |
| position effect sd 0.5, nothing else | 0.03 | 0.04 | 0.99 |
| copy-bound 0.5, 3 clauses + position sd 0.5 | 0.81 | 0.03 | 0.99 |

The size is registered from the null rerun alone, 2 400 simulations at 299 draws (`seatcal_power_null299.out`, se about 0.004): 0.04 on each of the three tests, and 0.05 / 0.04 / 0.05 at 999 draws and 1 200 simulations (`seatcal_power_null999.out`), at or below 0.05 (the p-value counts ties against the observed draw, so it is slightly conservative). The 0.07 of the 400-simulation run above was Monte Carlo (se 0.013), not size; the position effect does not move the copy or interaction tests. The family min-p over six clauses costs power against an effect on one clause (0.42 at 0.5, against 0.66 to 0.69 for a single prespecified clause in Fable's sim); an effect on three clauses (goodput, CPU and delay moving together) is 0.77.

Sources of the 0.5 and 0.9 anchors: aa5 C minus B goodput +1.18 and cpu_cli -1.32 row sd; aa7 cpu_srv -1.59 and ldm -1.20; method-of-moments copy sd 0.4 to 0.7 on the aa5 / aa7 clauses and 1.08 on aa7 cpu_srv. They are the extremes of what was observed and were selected for being extreme, so the true size is probably lower than 0.5 on most clauses, and the power against it lower than the table. Fable's independent sims (`review/s1.out`, 1 000 simulations, single clause): size 0.047 to 0.061 and power 0.66 to 0.69 at 0.5, 0.94 at 0.9, whatever the position effect; the family p of this registration trades part of that for covering six clauses.

**Chance of some finding under the null:** each test has size 0.05, so some finding among copy and position is about 10 % (1 - 0.95^2) when nothing is wrong (the interaction test is a label, not a route to a finding; counting it as a third test would be 14 %). A hit is a lead to confirm, not a conclusion.

## 4. Execution witnesses (row voids)

Per row: bin sha equals the pin and the row's own path; the install witness of §2 (K2 every group and K1 group 7, the re-install, on a strictly later epoch; the expected step comes from the plan and a row whose install line has another step is void); `[GATES]` byte-identical across rows; the sampler null check (at least 10 samples, egress grew, TICK lines); `ldm[2]` > 0 (the gauge ran). The rehearsal smokes both stages (one row per copy for K1, one per arm for K2) and the null check.

## 5. Part 2: the A/A of record

24 rows, B against C, **exact** two-sided family p over the six clauses of §3 (ranked within seed, 853 776 labellings, min-p over clauses per labelling). **p <= 0.05 is a fail; p > 0.05 is a pass.**

- **Scorer of record:** the host re-score with `ExactPool` of `docs/l1-raw/aa5/review/common.py` at f8fa0901 (copied unchanged to `docs/l1-raw/seatcal/review/common_f8fa0901.py`) on the run copy, run by `seatcal_rescore.py`. It must first reproduce aa5's family p 0.0489 and aa7's pool p 0.0190 (a test of the re-score script); the stack worker's `rank_minp` must reproduce both when it lands. No Monte Carlo number is printed in the session: the box screen is the exact re-score when numpy is present on the VM, else nothing; the host re-score is the record.
- **What a pass shows, plainly:** that this seat mechanism (the same source file at the same paths, fresh installs before each group, the registered K2 arm order) reads two copies of one file as identical at one draw, so a seat effect that is install-bound is removed to the extent that fresh installs remove it; it does not remove a path-bound effect (the arm keeps its path) and it is one draw, not a proof (a correct design fails 1 time in 20). The K1 file is installed before the K2 file in every group, so the install order is aliased with the arm.
- **Fail route:** a fail is not a verdict on the guard. It sends the question to the form's confirmation (form lines 159 to 161): one fresh run of the failing pool alone, 12 + 12, (the form has one, FAIL iff p <= 0.05) with **seeds fixed in advance (43 and 8 again)**, in its own session on the same installed files.
- **CALIBRATION-OWED does not clear.** K2 is the A c8 pool on the S build with two paths of one file; the form's check of record is BASE as two seats (form line 167) and stays owed until that is run.

## 6. Decision rules (before any row)

No re-draw, no added rows and no change of statistic after any row is read. Part 1 reads three family p values (copy, interaction, position). The interaction test only labels the mechanism when the copy test fires; an interaction p <= 0.05 with copy p > 0.05 is reported and is not a finding, so the chance of some finding under the null is that of copy and position (about 10 %, 1 - 0.95^2).

| Part 1 reading | Reading | Action |
|---|---|---|
| copy <= 0.05 and interaction <= 0.05 | changed at the re-install (aliased with first versus second half of the session) | seat files are installed fresh before each group (Part 2's mechanism); Part 2 is its check |
| copy <= 0.05 and interaction > 0.05 | copy-bound, persisted or not separable: files read differently | seats must not be a fixed file or path per arm; K2 cannot test a draw of the path (a random B/C cannot fail), so the remedy goes to a design with the arms crossed over paths and a new registration |
| position <= 0.05 | a position effect in the group (not expected: balanced and flat at c8) | the guard's tables keep position balanced by an independent draw; read the pattern |
| none (printed whenever neither copy nor position fires, an interaction-only hit included) | not detected at the stated power (power in the table; the anomaly of aa5 / aa7 is not shown to be a seat effect) | Part 2 still decides |

Each hit names its clauses by the per-clause p and the means. Part 2: pass or fail as §5. A row set that is UNSCOREABLE (more than 2 re-run groups in a stage, a crash row, a TRUNCATED stage, an ABORT) reads UNSCOREABLE, never a pass.

## 7. Predictions

- Under no effect: each Part 1 family p is uniform on (0, 1]; Part 2 p > 0.05 with probability 0.95.
- Changed at the re-install: copy and interaction both small; the per-(copy, install) means differ between the installs for the same copy.
- Copy-bound and persistent: copy p small on goodput or the CPU clauses, interaction not; the per-copy means the same in both installs.
- `ldm[2]` is a noisy gauge: one hit on it alone, with the others quiet, is read as a lead, not a verdict.

## 8. Budget

- Row time: measured 58 s at A c8 (aa5, naa7); the form's convention is 80 s. At 58 s: 96 rows 5 568 s + install 260 s + tools tests about 700 s + two 600 s replacement allowances = 7 728 s. **At the form's 80 s: 7 680 + 260 + 700 + 1 200 = 9 840 s, under LD_HARD = launch + 3 h (10 800 s).** The rehearsal is its own session (4 500 s). Total under the 5 h cap.
- Never shorten rows or cut n.

## 9. Harness, pin, and status

New files (additive): `plan_seatcal.py` (seats K1 to K6, the K1 / K2 tables and draws with the balance counts and hashes, row specs, budget), `s_seatcal.py` (row parser: s_offbulk's reader plus the install witness and the seat path), `seatcal_score.py` (the tests of §3, host side, numpy), `seatcal_rescore.py` (the record of §5), `loopdiag_seatcal.sh` (the envelope; the stack's with six copies of one sha and the re-install and fresh-install steps), `test_plan_seatcal.py`, `test_seatcal_score.py`, `stub_rows_seatcal.py`, and the stub case. Hooks (the only edits to shared files): `loopdiag_run_all.sh` (token `seatcal-1`, CRLF guard line, the sourcing line, the test list) and `loopdiag_battery.sh` (the stage names route to the new plan and parser).

**Pin before rows:** `plan_seatcal.py`, `seatcal_score.py` and `loopdiag_seatcal.sh` are committed before the rehearsal; the commit is `644c5533` (the harness commit; this doc edit follows it), and a mismatch between the session's tools manifest and the rehearsal's re-runs the tools tests (the existing mechanism); it does not refuse the launch. The ledger prints the realised K1 table, the K2 draw and their hashes.

Status: harness built and stub-tested in Docker (11 seatcal-1 stub paths, host unit tests, the stack-1 stub baseline); not rehearsed; no rows.

## 10. Open for review

Rulings taken: (1) Part 2 seats at fixed K1 / K2 paths accepted (a path effect stays visible); (2) the interaction test labels the mechanism only when the copy test fires; (3) numpy host-side, version pinned in the record.

Nothing else is open for review.
