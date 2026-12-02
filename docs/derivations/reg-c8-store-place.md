# c8 store room and placement temperature: plan 70 (pre-registration, 2026-12-02, before any VM row)

Roadmap nodes `rec-defect-full-store-holes` (part A) and `place-defect-spill-queue` (part B). An env-only
diagnosis on main's own release binary: no engine change, no candidate seat, Bulk only, so no engine
change may cite it as a guard (`meas-guard-bulk-blind`).

- **Part A, the store-room arms**, carries out `full-store-holes.md` §4 (registration-ready draft), the
  confirmation `reg-bbrrs-alone.md` §15 and §9.1 owe for the c8 in-order delay: "diagnosed, not confirmed …
  §9.1 needs a registered run before any fix". It asks whether in-order delay follows the store's hole room,
  D ≈ κ·(C − F)/(r·p) with one κ, at rooms the stored rows do not cover, and whether our BBR's extra delay
  is a room step.
- **Part B, the placement-temperature sweep**, carries out `store-coupling.md` §4: under (d2) the c8 knee
  moves with T, under (d1) and (a) it does not. **Part B's text is not final** (§3.6, the review slot).

Where this file and its sources differ, this file names the change and its reason (§0). Section 7 (the
simulator screen) was committed on its own before any screen row (`2c84b7e6`).

## 0. What this changes in its sources, and why

1. **No `[GATES]` echo exists for two of the knobs.** `RWM_QUIC_CC` and `RWM_PLACE_T` are off `[GATES]`
   (`raptorpath/src/gates.rs`, `EXTERNALLY_ECHOED`). The controller has its own echo line ("quinn congestion
   controller: BBR" / "burst-robust BBR") plus bbr_rs's `[QCC]` block, ported from plan 69's witness.
   `RWM_PLACE_T` has **no echo at all** in the release binary, so rule 15(b) cannot be met without a build
   (§4, W-T). This is the main item owed review.
2. **`RWM_SLAW` is gone from main's binary**, so plan 60's harness ("the §60 harness" of `store-coupling.md`
   §4) cannot run unchanged: its preflight and row witnesses check that knob. Part B runs plan 60's cell
   and pool knob (W = 2·pool, `RWM_STORE_PATH_POOL = W/2`) and timeout in a new plan-70 table, with
   plan 70's own witnesses.
3. **The order is a Williams square, not a cyclic one.** `full-store-holes.md` §4b asks for a 6 × 6 Latin
   square "so no arm always runs first or after the same neighbour". A cyclic rotation by one keeps every
   arm's successor fixed; a Williams square (base order 0, 1, 5, 2, 4, 3, shifted by one per group) puts
   every arm in every position once and every ordered pair of neighbours exactly once.
4. **Part A's controls are already scored on stored rows** (`full-store-holes.md` §4a, re-run here in §6):
   P2048 and P1024 replicate 54b, RP2048 replicates 69c1's R4. They are reported, not tested.
5. **Part B: T = 0.15 runs explicitly** (`RWM_PLACE_T=0.15` set, not left at the default), so every part-B
   row carries the knob on its recorded command line, and **each T has its own W 2048 control**, so each
   T's map is read against its own plateau. W₉₈ is also printed against T = 0.15's control.
6. **Two sessions, A first** (§5): A and B together exceed the five-hour cap at their registered worst
   cases.
7. **The pre-score found a clause problem in part B** (§6): the share clause as worded already fails on two
   arms of stored main rows at T = 0.15 (W 768 and the W 2048 control, both at the slow leg's link cap).
   It is carried to the review slot (§3.6), not changed here.

## 1. Seat, binary and harness

- **One seat: main's release binary.** The VM builds the branch head once, in the rehearsal, and every
  later launch installs that binary (`LD_BIN_PREBUILT`) and checks its sha256 (`LD_BIN_SHA_EXPECT`)
  before any row. The rehearsal's sha is the registered binary.
- **Freeze check, on the host before each launch:**
  `git diff github/main <branch head> -- raptorpath/src raptorpath-math/ gf256/ Cargo.lock` must be empty,
  and so must any change to the `[package]`, `[dependencies]`, `[features]` or `[profile]` sections of
  either `Cargo.toml` (reg-bbrrs-alone §10's amended form). A non-empty diff stops the launch.
- **Harness: plan 70** (`tools/l1/plan70.py`, one table read by the battery and the scorer
  `tools/l1/s70_score.py`). Hooks in `loopdiag_battery.sh` and `loopdiag_run_all.sh` as plan 60's.
  - New arm tokens: `RP<pool>` = `P<pool>` + `RWM_QUIC_CC=bbr_rs` (the one change `full-store-holes.md`
    §4b names), and `T<ttt>W<W>` = `RWM_PLACE_T=<ttt/1000>` + `RWM_STORE_PATH_POOL=<W/2>`.
  - `RWM_PLACE_T` joins the battery's per-arm `env -u` scrub, so no launch env can leak a temperature
    into a row (rule 15d). `RWM_QUIC_CC` and `RWM_STORE_PATH_POOL` are already scrubbed.
  - `perf_rwm_c.sh` prints `[FWDENV] <env>`: the forwarded env handed to both endpoints' command lines.
  - Engine suites are reused by a reference-manifest hit (`tools/l1/ref70-manifest.sha256`, this tree);
    a miss is ABORT-SUITES with nothing run. The tools tests run in every launch, or are reused through
    `LD_PRIOR_TOOLS` on a byte-identical `tools/l1`.
- **Cell, both parts:** c8-100, Bulk, 600 MB, `--window-reliable`, base env `RWM_GEN=0 RWM_DIAG=1`, plus
  `RWM_RTOBS=1 RWM_RDIAG=1`. Timeout: 300 s in part A (plan 56's env, as §4b), 150 s in part B (plan 60's
  c8 grid). Stored c8 600 MB rows took 47–55 s of wall time at W ≥ 224 and 63 s at W 160 (54b, 56, 60a
  ledgers), so neither timeout binds a live row.
- **Seeds and groups, both parts:** six groups g = 0…5, (seed, rep) = (42, 1), (7, 1), (42, 2), (7, 2),
  (42, 3), (7, 3); every group runs every arm of its part once: n = 6 per arm.

## 2. Part A: store room × controller (session 70a)

### 2.1 Arms

| arm | env beyond the base | role | expected C (source phase) |
|---|---|---|---|
| P2048 | (shipped pool) | control, replicates 54b B2048 | ≈ 3 550 (ceiling 4 096) |
| P1536 | `RWM_STORE_PATH_POOL=1536` | **test: the middle room** | 2 650–3 000 (ceiling 3 072) |
| P1024 | `RWM_STORE_PATH_POOL=1024` | control, replicates 54b B1024 | ≈ 2 000 (ceiling 2 048) |
| RP2048 | `RWM_QUIC_CC=bbr_rs` | control, replicates 69c1 R4 | ≈ 3 700 |
| RP1536 | `RWM_QUIC_CC=bbr_rs RWM_STORE_PATH_POOL=1536` | **test** | 2 650–3 000 |
| RP1024 | `RWM_QUIC_CC=bbr_rs RWM_STORE_PATH_POOL=1024` | **test** | ≈ 2 000 |

**Order.** Arm list L = [P2048, P1536, P1024, RP2048, RP1536, RP1024]; group g runs
L[(b + g) mod 6] for b in (0, 1, 5, 2, 4, 3). 36 rows.

### 2.2 Predictions (verbatim from `full-store-holes.md` §4c)

Inputs, all stored: F_B = 2 383 (54b B2048), F_R4 = 1 861 (69b R4), r·p = 331/s (54b), κ = 1.10–1.25.
C at pool 1536 ≈ 2 650–3 000 (stored mean C / ceiling 0.87–0.98). Assumption, stated so it can fail:
F_R4(C) = min(1 861, F_B(C)).

```text
room = C − F                    D = κ · room / (r·p)                 R4 − B step = κ · (F_B − F_R4) / (r·p)
```

| arm | room | D | other |
|---|---|---|---|
| P2048 | ≈ 1 170 (control) | 3.7–4.9 s | goodput 1 (the reference) |
| **P1536** | 270–620 | **0.9–2.3 s** | goodput / P2048 1.02–1.09 |
| P1024 | ≈ 120 (control) | 0.75–1.0 s | goodput / P2048 1.05–1.11 |
| RP2048 | ≈ 1 850 (control) | 6.0–6.9 s | RP2048 / P2048 1.35–1.50 |
| **RP1536** | 790–1 140 | **2.6–4.3 s** | **RP1536 − P1536 = 1.3–2.3 s** |
| **RP1024** | ≈ 140 | **0.7–1.3 s** | **RP1024 / P1024 0.8–1.4** |

### 2.3 Clauses, statistic and label

**Statistic.** Per row, `waits.row_readout` over the source phase (D, `room_rt`, `kappa`, `Csrc`,
`pin_src`) and the driver's `mean_mbps`. Per arm, the median over its scored rows. A difference or ratio is
of arm medians in this session. Every clause also prints its per-seed medians and every per-rep value
(rule 4), and the arm's q95 |x| over half-per-seed splits; a clause whose two per-seed medians fall on
opposite sides of a band edge is printed `EDGE` (reported; the verdict is the pooled median's).

| clause | condition (PASS) |
|---|---|
| A1 | P1536 median D in 0.9–2.3 s |
| A2 | RP1536 median D in 2.6–4.3 s |
| A3 | RP1536 − P1536 (medians of D) in 1.3–2.3 s |
| A4 | RP1024 median D in 0.7–1.3 s |
| A5 | RP1024 / P1024 (medians of D) in 0.8–1.4 |
| A6 | κ in 1.05–1.30 on every arm with median `room_rt` > 300 (κ read on rows with `room_rt` > 300) |

**Falsifiers** (`full-store-holes.md` §4d, verbatim): F1 P1536's D outside 0.9–2.3 s with its room inside
270–620; F2 κ outside 1.05–1.30 on any arm with room > 300; F3 RP1536 − P1536 outside 1.3–2.3 s or
negative; F4 RP1024 / P1024 above 1.4. Any of these says D is not set by the room alone.

**Label (`LABEL70A`), in precedence order:**
1. `UNSCOREABLE` if P1536 or RP1536 has fewer than 4 scored rows.
2. `ROOM-REFUTED` (REFUTED-WITH-RECORD) if any falsifier fires.
3. `ROOM-CONFIRMED` if A1–A6 all pass.
4. `NEEDS-MORE-ROOM` if P1536's median room is outside 270–620 (A1 then does not test the prediction):
   the session did not reach the middle room. The close names the pool that would.
5. `ROOM-PARTIAL` otherwise, listing the failed clauses (a band missed with no falsifier fired, e.g. A2 or A4).

An arm with fewer than 4 scored rows is UNSCORED and its clauses print UNSCORED.

**Reported beside the label (decide nothing):** the goodput ratios of §2.2's last column; each control
against its stored value (P2048 D 3.7–4.9 s, P1024 D 0.75–1.0 s, P1024 / P2048 goodput 1.05–1.11,
RP2048 D 6.0–6.9 s and RP2048 / P2048 1.35–1.50); the drain-tail split of every goodput ratio; CPU per arm.
- **Control input.** The rooms of §2.2 rest on F_B = 2 383. If P2048's in-session median F_rt is outside
  2 383 ± 15 %, the score prints `CONTROL-INPUT-MOVED` and re-derives each test arm's predicted D from
  the session's own F and r·p beside the registered band (reported); the clauses still score literally.
- **Premise of P1536's C.** §4e assumes `[SUMCAP] pin=` ≥ 0.7 on P1536. Below that, the score prints
  `PREMISE-PIN-FAILED` beside A1; A1 still reads D against the band, and F1 still conditions on the
  measured room.

## 3. Part B: placement temperature × static store (session 70b)

### 3.1 Arms

`T<ttt>W<W>` with T ∈ {0.075, 0.15, 0.30} and total W ∈ {192, 256, 320, 384, 448, 512, 640, 768}, plus
W 2 048 per T as that T's control: 27 arms, n = 6 each, 162 rows. Env: `RWM_PLACE_T=<T>`
`RWM_STORE_PATH_POOL=<W/2>`.
- **Why the pool and not `RWM_STORE`.** `RWM_STORE` switches the dynamic law off, a different machine.
  At c8 the law asks thousands of seqs after the min-RTT latch (`full-store-holes.md` §1c), so a pool
  ceiling of W ≤ 768 binds on almost every refresh and the map is static. W-pool rows of plan 60a and
  plan 56 are exactly the stored maps `store-coupling.md` reads. The bind fraction is a witness (§4).
- **The control** is W 2 048 (pool 1 024), on the plateau: 54b's B1024 read goodput 107.0 against 106.7
  at pool 640.

**Order.** Each group runs all 27 arms in W blocks (the three T's of one W adjacent, so every T contrast
at a given W is at most two rows apart). Block order: the W list ascending with 2 048 last, rotated left by
⌊3g/2⌋, reversed on odd g. Inside a block the T order (0.075, 0.15, 0.30) rotated left by g mod 3.

### 3.2 Predictions (verbatim from `store-coupling.md` §4)

| T | (d2) cap | (d2) τ | (d2) predicts W₉₈ | (d1) and (a) predict W₉₈ |
|---|---|---|---|---|
| 0.075 | 527.5 | 40.3 ms | **moves up, 476–728** | 414 ± the d80 |
| 0.15 | 458.7 | 33.7 ms | 414 (as stored) | 414 |
| 0.30 | 371.8 | 25.4 ms | **moves down, 250–336** | 414 ± the d80 |

The bands come from two closures (`store-coupling/coupling.out`, last block): A, the cap formula with the
slow leg held at its top, W₉₈(T) = 414 · X_d2(T)/X_d2(0.15); B, the measured gap ŵ₁ − ŵ₀ ≈ 20.4 ms held
fixed with the share condition ½·gap/s₀ = T·ln(λ₀/λ₁) and Little at G384's λ, s₁ and residual.

### 3.3 Statistic

- **Map.** Per T, gp/ctl = the arm-median goodput over that T's W 2 048 control median, against W.
- **W₉₈(T)** = the first upward crossing of 0.98 in W order, linearly interpolated (`coupling.py`
  `point`, the method that gave the stored 414). The last crossing is printed beside it; if they differ by
  more than one grid step the map is printed `NON-MONOTONE` (the first crossing still decides). A map that
  never reaches 0.98 by W 768 reads `> 768`; a map already at 0.98 at W 192 reads `< 192`.
- **Share clause** (`queueterm.py <root> <T>`, the column with the term at its lower bound, with `scw=` in
  place of Σ cwnd where logged): per arm, the share law evaluated at the arm's T on its LATE (t ≥ 15 s)
  client ticks, mean over ticks, median over rows, against the measured slow-leg share
  (`[C8CONV-S] sp=` deltas over LATE). It tracks within × 0.6–1.5 for shares ≥ 0.01.
- W₉₈ per T is also printed per session group (seed × rep), so drift inside the session is visible.

### 3.4 Clauses (verbatim from `store-coupling.md` §4)

| reading | refuted if |
|---|---|
| (d2) | W₉₈(0.30) ≥ 393 **or** W₉₈(0.075) ≤ 435, or the per-arm share clause fails on ≥ 2 arms |
| (d1) | W₉₈ moves more than 15 % at either T |

- **NEEDS-MORE:** W₉₈(0.30) in 337–392, or W₉₈(0.075) in 436–475.
- **(d2) CONFIRMED:** both inside their bands and the share clause passes.

### 3.5 Witnesses specific to part B

- **W-T, the temperature acts** (the knob has no echo, §0.1): at ≥ 2 of W ∈ {256, 320, 384} the
  arm-median slow-leg share is ordered share(0.075) < share(0.15) < share(0.30). Placement's softmax
  sharpens toward the cheaper leg as T falls, and below the flat edge a static store keeps the fast leg
  from queueing its way around that. If W-T fails, `LABEL70B` is `NEEDS-MORE-PLACE-T-ECHO` and no (d1) or
  (d2) verdict is recorded: an unmoved knee cannot be told from an unread knob.
- **Execution gauge** (`store-coupling.md` §4, reported): `[C8CONV-S] sp=` shows slow-leg placements > 0
  in every LATE second at W ≥ 320.

### 3.6 REVIEW SLOT: required changes from the Fable review of `store-coupling.md` (pending)

**Part B is not final.** A Fable review of `store-coupling.md` is running. Its required changes go here
and into §3.1–§3.5 before part B's registration commit; part B is not launched before that commit.
Items this registration already carries to that review:
1. **The share clause as worded fails on stored main rows at T = 0.15** (§6): pred / meas is 1.58 at
   W 768 (s56 P384) and 1.92 at the W 2 048 control (s54b B1024), where the slow leg sits at its link
   cap (`store-coupling.md` §2.2: "above W 512 the slow leg is capped by its own link at a share of about
   0.14"). Two failing arms refute (d2) by the clause, so as worded it can fire on the T = 0.15 replication
   alone. A scope below each T's flat edge (W ≤ 512 at T = 0.15; the edge itself moves with T) is the
   evident repair; the review decides the scope.
2. **W₉₈(0.15) in session is not checked against the stored 414.** The refutation thresholds (393, 435)
   are scaled from a knee read across three sessions and binaries' eras (s56, s60a, s54b). A CONTROL-MOVED
   rule (for example: in-session W₉₈(0.15) outside 414 ± the d80, then the bands are rescaled by the
   in-session value, or (d2) reads on the ratios only) is for the review.
3. **Outcomes no clause names:** W₉₈(0.075) above 728 (or `> 768`), and W₉₈(0.30) below 250 (or
   `< 192`). Both move the knee in (d2)'s direction by more than its bands. Neither refutes (d2), and
   both refute (d1) by the 15 % rule, so as registered they would read OUTSIDE THE PRE-REGISTERED SET.
4. **The share clause's statistic with `scw=`.** The stored eras logged no `scw=`, so the pre-score could
   only read the Σ cwnd lower bound. With `scw=` (a per-path window) the queue term is larger than at its
   lower bound; whether the 0.6–1.5 band still holds for the clause is not checked on any stored row.
5. **W-T** (§3.5) is this registration's own addition; the review may sharpen or replace it.

## 4. Witnesses, on every row, and what each proves executed

A failed row witness makes the row VOID (rule: §4.1). Every witness prints per row in the score.

| witness | read from | proves |
|---|---|---|
| W-POOL | `[GATES]` `RWM_STORE_PATH_POOL` and the pool-per-path line, both ends (`pool_echo56`), equal to the arm's pool (2 048 when unset) | the pool reached the store law on both ends |
| W-STORE | `RWM_STORE` unset, `RWM_COPA_FEED=0` on the echo, both ends | the dynamic law with the anchor-sum inputs is the seat (`full-store-holes.md` §1c), not a static override or the Σ cwnd branch |
| W-CC | client: "quinn congestion controller: BBR" and no `[QCC]` block on P and T rows; "burst-robust BBR" and a `[QCC]` block on RP rows | the controller each arm names ran |
| W-FWD | `[FWDENV]`: `RWM_PLACE_T=<T>` on T rows and absent elsewhere; `RWM_QUIC_CC=bbr_rs` iff RP | the knob reached both endpoints' command lines (for `RWM_PLACE_T`, the only per-row record; W-T is its behavioural check) |
| W-BIND | `[SUMCAP] pin=` and `pin_src`, reported per arm | the clamp N·pool is what sets C. Rule 18: these arms pin the store law by design (the arm is the cap), so no store-law verdict is drawn from them; part A reads D against the measured C (`Csrc`), which does not depend on the law |
| W-RTT | per leg, the minimum and median of `[DIAG]` `rtp` and the time of its largest upward step | the min-RTT latch that puts C at the ceiling (§1c); a row with no step reads a C below the ceiling, which `Csrc` shows |
| W-TAIL | goodput over the source phase and drain seconds after it | a goodput change is attributed to the steady state or the tail (`full-store-holes.md` §3g) |
| W-LEG | `np_act=1` ticks after t = 5 s | no leg dropped (stored 54b / 56 c8 rows: 0–4 ticks) |
| W-CPU | the driver's `CPU:` line, client and server | a cap arm that moves CPU is visible |
| W-SHA | the row's binary sha256 equals the registered binary's | one seat |

### 4.1 VOID and replacement (both parts)

A row is VOID if: W-POOL, W-STORE, W-CC, W-FWD or W-SHA fails; it does not finish (rc ≠ 0 or DNF);
W-LEG reads more than 20 `np_act=1` ticks after t = 5 s; or the battery's co-tenant / IO-pressure check
flags it. Each VOID row is listed in a void table with its reason, kept in the ledger, and re-run once, at
the end of the session, in the same arm, seed and rep slot. A wrong binary is never re-run: it aborts the
session. An arm with fewer than 4 scored rows is UNSCORED. Scored rows only enter any median.

## 5. Budget, sessions and stops

Row walls from stored c8 600 MB ledgers: 47–53 s (54b, pools 640–2 048), 48–55 s (56, W 224–1 280), 63 s
(56, W 160), 49–54 s (60a, W 256–1 280). RP rows are taken at +2 s (69c1's R4 transfers ran 1.5 s longer).

| session | part | expected | registered worst case | `LD_HARD` |
|---|---|---|---|---|
| 70r (rehearsal) | VM build, manifest reuse, tools tests (69c: 872 s for tests and installs), 7 smoke rows | ≈ 2 200 s (0.6 h) | 3 600 s | launch + 1.25 h |
| 70a | tools reuse, 2 smoke rows, 36 rows at ≈ 52 s, ≤ 4 replacements | ≈ 2 400 s (0.7 h) | every row at its bound, 315 s (the 300 s timeout + bring-up), 40 rows + 900 s: **13 500 s (3.75 h)** | launch + 4 h |
| 70b | tools reuse, 2 smoke rows, 162 rows at ≈ 55 s, ≤ 8 replacements | ≈ 9 900 s (2.75 h) | 1.25 × the slowest stored grid row (64 s): 80 s × 172 rows + 900 s: **14 700 s (4.1 h)** | launch + 5 h |
| **total** | | **≈ 14 500 s (4.0 h)** | | |

- **Why two sessions.** One session holding A and B would expect about 3.5 h, but its registered worst
  case is 13 500 + 14 700 − 900 ≈ 27 300 s (7.6 h), above the five-hour cap. A goes first, B after A's
  ledger is complete and after part B's registration commit (§3.6).
- **70b's bound.** At every row's own bound (165 s: the 150 s timeout plus bring-up) 70b would need
  28 400 s. No stored c8 row on these arms came near its timeout (the slowest, W 32–96 floor arms, took
  89–97 s), so 70b is budgeted on measured walls, as reg-bbrrs-alone §7 budgeted G3, and carries a stop:
  a group (27 rows) is not started with less than 27 × 80 s = 2 160 s left before `LD_HARD`. A stopped
  70b writes the named sentinel `TRUNCATED-70b` with its completed group count, and is scored at the n it
  reached; a null at reduced n reads NEEDS-MORE or GUARD-UNDERPOWERED, never a refutation. **The owner may
  prefer three sessions instead** (70b split into groups 0–2 and 3–5, each with every arm, each under the
  cap at the row bound: 81 × 165 + 900 ≈ 14 300 s); that changes no row, only the launch count.
- **70a's stop:** a group (6 rows) is not started with less than 6 × 315 s left.
- **Budget guard:** the launch is refused with less than the registered worst case left before `LD_HARD`
  (70r 3 600 s, 70a 13 500 s, 70b 14 700 s).

## 6. Pre-score on stored rows (host, before any session)

`reg-c8-store-place/prescore.py` → `prescore.out`.

- **Part A's baseline clauses** (`full-store-holes.md` §4a), plan 54b's c8 rows, n = 6: B2048 D 4.44 s
  (band 3.7–4.9) PASS; B1024 D 0.93 s (0.75–1.0) PASS; B1024 / B2048 goodput 1.086 (1.05–1.11) PASS;
  B2048 κ 1.19 (1.05–1.30) PASS. The session's P2048, P1024 and RP2048 are therefore controls
  (replications), reported against these values, not tests.
- **Part B, the clauses stored rows can reach** (all at T = 0.15; no stored row ran another temperature):
  - W₉₈(0.15) = 414.1 from the stored map (s56, s60a, s54b): the "414 (as stored)" of §3.2, by definition.
  - The share clause, P_lb column (Σ cwnd: these eras log no `scw=`), arms with share ≥ 0.01 on part B's
    grid: W 256 0.79, W 320 0.88 and 0.83, W 384 0.89, W 512 1.21 and 1.16 PASS; **W 768 1.58 and the
    W 2 048 control 1.92 FAIL** (and lever B's L1024 at W 2 048, 1.56, another binary). W 192 and W 448
    and W 640 have no stored row. The failures sit at and above the flat edge, where the slow leg is at its
    link cap; carried to §3.6 item 1.

## 7. Simulator screen for part B (registered before any screen row)

`store-coupling.md` §4 asks for a simulator screen before the VM sweep: `sim_full_store.rs` with
`RWM_STORE_PATH_POOL` and `RWM_PLACE_T`, 2 seeds per arm. It runs on github/main `d1fdb8d8` (which carries
`sim_full_store.rs` since the full-store merge `b96bfebf`), in Docker, `--release --features sim,test-seams`.

**Arms.** T ∈ {0.075, 0.15, 0.30} × W ∈ {96, 128, 160, 192, 256, 320, 384, 448, 512, 640, 768}, arm
`T<ttt>W<W>` = `RWM_PLACE_T=<T> RWM_STORE_PATH_POOL=<W/2>`, plus one control per T, `T<ttt>CTL` =
`RWM_PLACE_T=<T> RWM_STORE=2048`. Seeds 42 and 7: 36 arms × 2 = 72 rows, 600 MB, the harness's default cell.
- **Why W below 192 here.** The sim's legs are shorter than the VM's (leg 0 one-way 2 + U[0, 6) ms against
  5 ± 3 ms), so its knee is expected lower; W 96–160 keep a T = 0.30 knee inside the grid.
- **Why a static control here and not the VM's pool control.** The sim's law does not latch: its cap swings
  between about 1 100 and the 4 096 ceiling and pauses the source on 0.11–0.20 of source ticks
  (`full-store-holes.md` §2, §3g), so a pool control would put the swing into the plateau. `RWM_STORE=2048`
  is a static store above every grid W. A grid W ≤ 768 is below the swing's floor (≈ 1 100), so the pool
  ceiling binds there all the time and those arms are static too (checked by S2).

**Readout** (`reg-c8-store-place/screen.py`): per row the goodput (600 MB over the virtual completion time),
the slow leg's LATE (t ≥ 15 s) share of first-source placements from `[C8CONV-S] sp=`, and `pin_src` and C
(`waits.row_readout`). Arm medians over the two seeds; per T the map gp/ctl against W and W₉₈, the first
upward 0.98 crossing (`coupling.py` `point`).

**Clauses:**
- **S1, T acts on the split (the premise, measurement discipline 14).** At ≥ 2 of W ∈ {256, 320, 384}
  the arm-median slow-leg share is ordered share(0.075) < share(0.15) < share(0.30). Placement's softmax
  sharpens toward the cheaper leg as T falls; at a static store below the flat edge the fast leg cannot
  queue its way around that.
- **S2, the grid is static.** Every grid arm reads arm-median `pin_src` ≥ 0.9.
- **S3, the knee (reported).** (d2) predicts W₉₈(0.30) < W₉₈(0.15) < W₉₈(0.075), with the ratios to
  W₉₈(0.15) inside the ratios of `store-coupling.md` §4's VM bands: 0.075 → 476/414–728/414 = 1.15–1.76,
  0.30 → 250/414–336/414 = 0.60–0.81. (d1) and (a) predict both ratios inside 0.85–1.15.

**Go/no-go.** Part B goes to the VM iff S1 holds. If S1 fails, the knob does not move the split in the
model and a VM sweep would measure noise: part B is not run and the owner gets the rows. S2 failing makes
S3 UNREAD; S3 decides nothing (the sim is not the VM, below), and no VM prediction changes with it.

**What the screen cannot show.** The sim's loss is per-datagram GE at about half the VM's run length, its
queues are 1.25 MB against netem's skb-counted limit (about 6× and 3.5× that in bytes), it adds about
1.7 points of drop-tail loss on leg 0, and its cap does not latch (`full-store-holes.md` §2, §3g). So the
sim's knee location and the size of its shift are not the VM's; only the direction and the ordering carry.

## 8. Rehearsal (before 70a; nothing in it is a result)

**On the host, before VM contact:**
1. The tools suite, with `tools/l1/test_harness70.py` (tables, Williams and block-rotation properties,
   armspec of every token, the scrub list, every row witness both ways, the replacement rule, the stops
   and budget guard, scorer dry runs for every label value).
2. **Stub runs of every new token through the real battery path** (`stubrun_gen.py` / `test_stubrun.py`):
   P2048, P1536, RP2048, RP1024, T075W256, T150W2048, T300W192. Each must carry every readout of §2.3,
   §3.3 and §4 **non-null** (D, `room_rt`, κ, `Csrc`, `pin_src`, goodput, CPU, `[SUMCAP] pin=`, per-leg
   rtp min / median / step time, the drain split, `np_act`, and on T rows the LATE share and the share law
   at the arm's T and at 0.15), and every witness must read as the token requires.
3. The freeze check (§1) and the CR check (`tools/l1/lib.sh` 0 CR bytes, rule 10).

**On the VM (session 70r, `LD_PLAN=70a LD_REHEARSE=1`):** both locks; build the branch head (record the
sha256: the registered binary); manifest hit; tools tests; then 7 rows, s42 r1 each: P2048, RP2048,
P1536, RP1024, T075W256, T300W2048, T150W192. `REHEARSAL-PASS` requires on every row every witness of §4
as its arm requires and every readout non-null; it prints `[FWDENV]` and the controller echo of each row.
A failed rehearsal launches nothing.

## 9. Abort classes (priority order; the scored sections open with this table, filled)

| class | token |
|---|---|
| lock held | the battery's lock refusal |
| CRLF in the synced tree | `crlf_guard` |
| plan or launch env invalid | `ABORT-PLAN`, `ABORT-REHEARSE` |
| too little time left | `ABORT-BUDGET` (§5) |
| binary missing a knob or echo string | `ABORT-SHA` (preflight: `RWM_STORE_PATH_POOL`, `RWM_QUIC_CC`, `RWM_PLACE_T`, both controller echoes, `[SUMCAP]`, `[C8CONV-S]`) |
| binary sha not the registered one | `ABORT-BIN-SHA` |
| engine tree not the manifest's | `ABORT-SUITES` |
| tools tests fail | `ABORT-TOOLS` |
| smoke witness fails | `ABORT-SMOKE` |
| sentinel unwritable, stage non-zero exit, bring-up exhausted | the battery's existing tokens |
| a group not started for time | `TRUNCATED-70a` / `TRUNCATED-70b` (a label, not an abort; §5) |

## 10. What each outcome triggers (registered now; nothing here edits the roadmap)

| part | outcome | goes to |
|---|---|---|
| A | `ROOM-CONFIRMED` | The c8 in-order delay is the store's hole room, and our BBR's extra delay at c8 is the room step: `reg-bbrrs-alone.md` §9.1's confirmation is met for the room mechanism. The fix stays the store law (`store-law-derivation`, owner rulings of 14–20 Nov); a smaller pool constant remains a workaround. Owner: whether §9.5's c8 route (gate-on default) is re-opened on this cause |
| A | `ROOM-REFUTED` | D is not set by the room alone: `rec-defect-full-store-holes` records the refuted accounting with its rows; the R4 − B step needs another mechanism before any fix |
| A | `ROOM-PARTIAL` | Owner with the failed clauses; the room law holds in the cells that passed; no fix is built on the missed cells |
| A | `NEEDS-MORE-ROOM` | A pool that reaches the middle room, from the session's own C and F, registered before it runs |
| B | (d2) CONFIRMED | `place-defect-spill-queue`: the c8 store excess is placement's temperature-set spill queue; owner question 1 of `store-coupling.md` §6 (store or placement) is decidable on it; the honest-window arm (needs a build, sim first) is next |
| B | (d2) REFUTED | (d2) goes to the deprecation register with its rows; `store-fix-holding-time` loses its c8 term |
| B | (d1) REFUTED | `store-law.md` R3.3's forward equalisation is refuted at c8 as a mechanism (already refuted by the code, §2.2 of store-coupling) |
| B | NEEDS-MORE | The T grid or W grid that would decide, named in the close |
| B | `NEEDS-MORE-PLACE-T-ECHO` | An echo of the effective temperature, which needs a build: its own registration |

The roadmap moves with each result in the same push (`rec-defect-full-store-holes`,
`place-defect-spill-queue`, `cc-defect-bbrrs-c8-delay`), by the coordinator.

## 11. Owed before VM contact

1. Part B's review-slot changes (§3.6) and part B's registration commit. 70a may launch before it.
2. Review of the plan-70 harness diff and of this registration (part A now; part B after §3.6).
3. The host rehearsal steps of §8 passing on the reviewed harness commit.
4. The VM rehearsal 70r passing; its binary sha recorded here as the registered binary.
5. The freeze check before each launch.
6. Part B only: the simulator screen's go (§7).

## 12. Files

| file | what |
|---|---|
| `reg-c8-store-place/screen.py` | the simulator screen's readout (§7) |
| `reg-c8-store-place/prescore.py`, `prescore.out` | the pre-score on stored rows (§6) |
| `tools/l1/plan70.py`, `tools/l1/s70_score.py`, `tools/l1/test_harness70.py`, `tools/l1/ref70-manifest.sha256` | the plan-70 table, scorer, tests and reference manifest |
