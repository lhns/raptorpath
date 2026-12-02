# c8 store room × controller: plan 70 (pre-registration, 2026-12-02, before any VM row)

One VM session on main's own release binary, env-only arms: no engine change, no candidate seat, Bulk only,
so no engine change may cite it as a guard (`meas-guard-bulk-blind`). One stage:

- **Stage A, the store-room arms** (roadmap `rec-defect-full-store-holes`), carries out
  `full-store-holes.md` §4 (its registration-ready draft): the confirmation `reg-bbrrs-alone.md` §15 and
  §9.1 owe for the c8 in-order delay ("diagnosed, not confirmed … §9.1 needs a registered run before any
  fix"). Does in-order delay follow the store's hole room, D ≈ κ·(C − F)/(r·p) with one κ, at rooms the
  stored rows do not cover, and is our BBR's extra delay at c8 the room step?

**Stage C is withdrawn from this session** (§3): bbr_rs's rate estimate under a binding store
(`store-fix-maxbw-minrtt`) as registered here could not decide its question. Its redesign is a plan in
§3.2, not run. **Part B is withdrawn** (§7): the placement-temperature sweep of `store-coupling.md` §4 is
not run.

Where this file and its sources differ, it names the change and its reason (§0).

## 0. What this changes in its sources, and why

1. **No `[GATES]` echo for the controller.** `RWM_QUIC_CC` is off `[GATES]` (`raptorpath/src/gates.rs`,
   `EXTERNALLY_ECHOED`); `full-store-holes.md` §4d's "pool and CC on `[GATES]`" cannot be read literally.
   The controller witness is its own echo line ("quinn congestion controller: BBR" / "burst-robust BBR"),
   bbr_rs's `RWM_BBR_PROBERTT_ROUNDS=1` echo and its `[QCC]` block, as plan 69's witness read them.
2. **The order is a Williams square, not a cyclic one.** §4b asks for a 6 × 6 Latin square "so no arm
   always runs first or after the same neighbour". A cyclic rotation by one keeps every arm's successor
   fixed; a Williams square (base order 0, 1, 5, 2, 4, 3, shifted by one per group) puts every arm in every
   position once and every ordered pair of neighbours exactly once.
3. **The timeout is 150 s, not plan 56's 300 s.** `RWM_PERF_TIMEOUT_S` is the harness's completion
   timeout (`src/perf.rs`), not engine behaviour. Stored c8 600 MB rows took 47–55 s at pools 640–2 048
   (54b) and no c8 row at W ≥ 32 took over 97 s (60a), so neither value binds a live row; 150 s (plan 60's
   c8 value) keeps the registered worst case inside the cap (§5).
4. **The controls are already scored on stored rows** (§4a there, re-run in §6): P2048 and P1024
   replicate 54b, RP2048 replicates 69c1's R4. They are reported, not tested; P2048 and RP2048 also check
   in-session the two stored inputs the predictions rest on (§2.3).
5. **Bind gauges on every clamp read** (CLAUDE.md, rule 18): the store pin share, `[SUMCAP] pin=` and the
   Copa window's `MAX_CWND` share (`scw=` at 10 000, `PathState::MAX_CWND`) on every row (§4).
6. **Two clauses added to §4's set:** F invariance (A7), which §4c's rooms assume, and P1536's pin premise
   (A8), which §4e states as an assumption. Both enter ROOM-CONFIRMED.
7. **Two more knobs scrubbed:** `RWM_HOFF_GATE` (on `[GATES]`, witnessed off) and
   `RWM_BBR_PROBERTT_ROUNDS` (bbr_rs's own echo, witnessed at its default 1) join the per-arm `env -u`.

## 1. Seat, binary and harness

- **One seat: main's release binary.** The VM builds the branch head once, in the rehearsal; the session
  installs that binary (`LD_BIN_PREBUILT`) and checks its sha256 (`LD_BIN_SHA_EXPECT`) before any row.
  The rehearsal's sha is the registered binary.
- **Freeze check, on the host before each launch:**
  `git diff github/main <branch head> -- raptorpath/src raptorpath-math/ gf256/ Cargo.lock` must be empty,
  and so must any change to the `[package]`, `[dependencies]`, `[features]` or `[profile]` sections of
  either `Cargo.toml` (reg-bbrrs-alone §10's amended form). A non-empty diff stops the launch.
- **Harness: plan 70** (`tools/l1/plan70.py`, one table read by the battery and the scorer
  `tools/l1/s70_score.py`; `LD_PLAN=70a`). Hooks in `loopdiag_battery.sh` and `loopdiag_run_all.sh`; the
  session rides the single-seat gates plans 57 and 59 use (budget guard, `/dev/shm` pre-flight, one stage
  directory), with plan 70's own preflight and witnesses (plan 60's check `RWM_SLAW`, which main's binary
  no longer has).
  - New arm token `RP<pool>` = `P<pool>` + `RWM_QUIC_CC=bbr_rs` (the one change §4b names).
  - `perf_rwm_c.sh` prints `[FWDENV] <env>`: the forwarded env handed to both endpoints' command lines.
    `RWM_PLACE_T`, `RWM_HOFF_GATE` and `RWM_BBR_PROBERTT_ROUNDS` join the battery's per-arm `env -u`
    scrub and its `=== env` echo.
  - Engine suites are reused by a reference-manifest hit (`tools/l1/ref70-manifest.sha256`, this tree);
    a miss is ABORT-SUITES with nothing run. The tools tests run, or are reused through `LD_PRIOR_TOOLS`
    on a byte-identical `tools/l1`.
- **Base env, every row:** Bulk, `--window-reliable`, `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`,
  `RWM_PERF_TIMEOUT_S=150`.
- **Seeds and groups:** six groups g = 0…5, (seed, rep) = (42, 1), (7, 1), (42, 2), (7, 2), (42, 3),
  (7, 3); every group runs every arm once: n = 6 per arm.

## 2. Stage A: store room × controller (c8-100, 600 MB)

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

**Statistic.** Per row, `waits.row_readout` over the source phase (D, `room_rt`, `kappa`, `Csrc`, `F_rt`,
`pin_src`, `succ_open`, `r_src`, `p_loss`) and the driver's `mean_mbps`. Per arm, the median over its
scored rows. A difference or ratio is of arm medians in this session. Every clause also prints its
per-seed medians and every per-rep value (rule 4); a clause whose two per-seed medians fall on opposite
sides of a band edge is printed `EDGE` (reported; the verdict is the pooled median's).

| clause | condition (PASS) |
|---|---|
| A1 | P1536 median D in 0.9–2.3 s |
| A2 | RP1536 median D in 2.6–4.3 s |
| A3 | RP1536 − P1536 (medians of D) in 1.3–2.3 s |
| A4 | RP1024 median D in 0.7–1.3 s |
| A5 | RP1024 / P1024 (medians of D) in 0.8–1.4 |
| A6 | κ in 1.05–1.30 on every arm with median `room_rt` > 300 (κ read on rows with `room_rt` > 300) |
| A7 | F invariance (the rooms take F as fixed while C moves): P1536's median `F_rt` within ± 15 % of P2048's, and RP1536's within ± 15 % of RP2048's |
| A8 | P1536's median `[SUMCAP] pin=` ≥ 0.7 (§4e's premise that the pool sets P1536's C) |

**Falsifiers** (`full-store-holes.md` §4d, verbatim): F1 P1536's D outside 0.9–2.3 s with its room inside
270–620; F2 κ outside 1.05–1.30 on any arm with room > 300; F3 RP1536 − P1536 outside 1.3–2.3 s or
negative; F4 RP1024 / P1024 above 1.4. Any of these says D is not set by the room alone. A7 and A8 are
clauses, not falsifiers: a failure says a premise of the prediction moved, not that D is not the room.

**Label (`LABEL70A`), in precedence order:**
1. `UNSCOREABLE` if P1536 or RP1536 has fewer than 4 scored rows.
2. `ROOM-REFUTED` (REFUTED-WITH-RECORD) if any falsifier fires.
3. `NEEDS-MORE-ROOM` if P1536's median room is outside 270–620 (A1 then does not test the prediction):
   the session did not reach the middle room. The close names the pool that would, from the session's
   own C and F. This precedes ROOM-CONFIRMED: a pass on bands at a room outside the middle one confirms
   nothing about the middle room.
4. `ROOM-CONFIRMED` if A1–A8 all pass.
5. `ROOM-PARTIAL` otherwise, listing the failed clauses (a band missed with no falsifier fired).

An arm with fewer than 4 scored rows is UNSCORED and its clauses print UNSCORED.

**Input checks, in-session (printed before the clauses; each decides whether a stored input stands):**
- `CONTROL-INPUT-B HELD|MOVED`: P2048's median `F_rt` against F_B = 2 383 ± 15 %.
- `CONTROL-INPUT-R4 HELD|MOVED`: RP2048's median `F_rt` against F_R4 = 1 861 ± 15 %. Without this check
  RP2048 is a replication only; with it, RP2048 tests the input the RP rooms and the step rest on.
- On MOVED the clauses still score literally against the registered bands; the re-derived bands below
  say what the session's own inputs predict, and the close reads both.

**Re-derived predictions, always printed by `s70_score.py` (reported, no verdict; no hand computation
after rows).** With the session's r·p = P2048's median `r_src` × median `p_loss`, κ = 1.10–1.25, and each
arm's own median `Csrc`:

```text
P arms:   room' = Csrc(arm) − F(P2048)
RP arms:  room' = Csrc(arm) − min(F(RP2048), F(P arm at the same pool))      (§4c's assumption)
D'    = [1.10, 1.25] · room' / (r·p)                                        (seconds)
step' = [1.10, 1.25] · (F(P2048) − F(RP2048)) / (r·p)
```

printed as `REDERIVED70 <arm> room'=… D' in [lo, hi] s (registered …)` and `REDERIVED70 step' …`.

**Reported beside the label (decide nothing):** the goodput ratios of §2.2's last column; each control
against its stored value (P2048 D 3.7–4.9 s, P1024 D 0.75–1.0 s, P1024 / P2048 goodput 1.05–1.11,
RP2048 D 6.0–6.9 s and RP2048 / P2048 1.35–1.50); the receiver-side open-hole count `succ_open` per arm
(Little's law on the receiver's `[SUCC]` hole-seconds; under a pinned store the sender's κ is close to an
identity, so the receiver's count is the independent reading of the room), with per-seed medians and
per-rep values; the drain-tail split of every goodput ratio; CPU per arm.

## 3. Stage C withdrawn, and its redesign

### 3.1 Why it is withdrawn (Fable review of plan 70, 2026-12-02)

Stage C (BRS64/96/128/160/512 at c2-100, 300 MB, reading `[QCC] qbw` under a static store) is removed from
70a. As registered it could not decide whether b̂ is an honest rate input under a binding store:

1. **The app-limited witness was vacuous.** W-FIX required `qal` bubbles > 0 on binding rows, but
   start-up opens bubbles on every row, bound or not, so the witness could not fail.
2. **The Q bands used the wrong interval floor.** They capped every sample at n / 152.6 of the link,
   taking the round trip at the queue-free top (λ·R̂, 16 ms). A delivery-rate sample's interval floor is
   m̂, the min RTT, about half that, so the physical bound is about 2 × the registered one, and the
   CIRCULAR bands would have scored a b̂ that is not circular.
3. **`qbw` is a peak-hold while app-limited.** With app-limited samples kept out of the max filter
   (`d3697f66`), b̂ holds its last unlimited peak. A median over t ≥ 5 s can read a start-up peak, not the
   rate under the store.
4. **§27's closed-loop statistic was dropped.** §27 scored where the store's ask crosses its own cap,
   ask(n)/n against n; stage C read an open-loop ratio and lost the one statistic that locates the knee.
5. **No component bench.** bbr_rs's estimator under a flight cap was never run on the host, so the
   session would have been its first test.

### 3.2 Redesign (a plan, not run, not registered)

1. **A host component bench first:** `cc_sim` with bbr_rs under a flight cap of n datagrams and c2's
   measured RTT jitter, reading b̂ time-resolved against the delivered rate and the link, across n from
   below to above the knee. It fixes the expected bands from the bench, not from an interval guess.
2. **Then a VM stage, registered on the bench's bands:** arms at n = 96, 128, 160, 192 and 512 (static
   store, bbr_rs), scoring the ask(n)/n crossing (§27's statistic) and the goodput at the crossing.
3. **b̂ read time-resolved:** `qbw` per tick with the app-limited state beside it, so a held peak is
   separated from a fresh sample.
4. **A two-sided app-limited witness:** bubbles counted after start-up only, required on binding rows
   and required to separate them from the unbound reference, so the witness can fail either way.

## 4. Witnesses, on every row, and what each proves executed

A failed row witness (marked VOID) makes the row VOID (§4.1). Every witness and gauge prints per row.

| witness | read from | proves |
|---|---|---|
| W-POOL (VOID) | `[GATES]` `RWM_STORE_PATH_POOL` and the pool-per-path line, both ends (`pool_echo56`), equal to the arm's pool (2 048 when unset) | the pool reached the store law on both ends |
| W-LAW (VOID) | `RWM_STORE` unset and `RWM_COPA_FEED=0` on the echo, both ends | the dynamic law with the anchor-sum inputs is the seat (`full-store-holes.md` §1c), not a static override or the Σ cwnd branch |
| W-HOFF (VOID) | `[GATES]` `RWM_HOFF_GATE=0`, both ends | the hand-off gate is off on every arm |
| W-CC (VOID) | client: "quinn congestion controller: BBR" and no `[QCC]` block on P rows; "burst-robust BBR", `RWM_BBR_PROBERTT_ROUNDS=1` and a `[QCC]` block on RP rows | the controller each arm names ran, at its default ProbeRtt rounds |
| W-FWD (VOID) | `[FWDENV]`: the arm's `RWM_STORE_PATH_POOL` / `RWM_QUIC_CC` exactly, and no `RWM_STORE` | the arm env reached both endpoints' command lines |
| W-SHA (VOID) | the row's binary sha256 equals the registered binary's | one seat |
| W-LEG (VOID) | `np_act=1` ticks after t = 5 s, VOID above 20 | no leg dropped (stored 54b / 56 c8 rows: 0–4 ticks) |
| G-PIN (gauge) | the store pin share (`pin_src`: source ticks with outstanding at the cap) and `[SUMCAP] pin=` (refreshes where the law's ask is above N·pool) | which clamp sets C. Rule 18: the arms pin the law by design (the pool is the arm), so no store-law verdict is drawn from them; A reads D against the measured C (`Csrc`). P1536's `pin=` is clause A8 |
| G-CWND (gauge) | per path, the share of client `[DIAG]` ticks (t ≥ 2 s) with `scw=` at `MAX_CWND` = 10 000 | whether Copa's window clamp binds (it feeds placement, `store-coupling.md` §2.2) |
| G-OPEN (gauge) | the receiver's `succ_open` (§2.3) | the open-hole count, read on the other end from the sender's room |
| G-RTT (gauge) | per leg, the minimum and median of `[DIAG]` `rtp` and the time of its largest upward step | the min-RTT latch that puts C at the ceiling (`full-store-holes.md` §1c) |
| G-TAIL (gauge) | goodput over the source phase and the drain seconds after it | a goodput change is attributed to the steady state or the tail (§3g there). Known limit: the source end is read off the 0.25 s `[DIAG]` source counter, which on stored c8 rows lands at 44.4 s on most rows (`reg-bbrrs-alone.md` §15), so the split is coarse |
| G-CPU (gauge) | the driver's `CPU:` line, client and server | an arm that moves CPU is visible |

### 4.1 VOID and replacement

A row is VOID if a VOID witness fails, it does not finish (rc ≠ 0 or DNF), or the battery's co-tenant /
IO-pressure check flags it. Each VOID row is listed with its reason, kept in the ledger, and re-run once
at the end of the stage, in the same arm, seed and rep slot. A wrong binary is never re-run: it aborts
the session. An arm with fewer than 4 scored rows is UNSCORED. Only scored rows enter a median.

## 5. Budget and stops

Row walls from stored ledgers: c8 600 MB 47–53 s (54b, pools 640–2 048), 48–55 s (56, W 224–1 280);
RP rows taken at +2 s (69c1's R4 transfers ran 1.5 s longer).

| launch | contents | expected | registered worst case (every row at its bound, 165 s = the 150 s timeout + bring-up) | `LD_HARD` |
|---|---|---|---|---|
| 70r (rehearsal) | VM build, manifest reuse, tools tests (69c: 872 s for tests and installs), 4 rows | ≈ 1 900 s (0.5 h) | 3 600 s | launch + 1.25 h |
| 70a | tools reuse, smoke (RP1536, P1536), 36 rows ≈ 1 900 s, replacements | ≈ 2 600 s (0.7 h) | 40 × 165 + 900 = **7 500 s (2.1 h)** | launch + min(4 h, 5 h − the 70r walls) |
| **total** | | **≈ 4 500 s (1.25 h)** | 11 100 s (3.1 h) | |

- **The five-hour cap covers the rehearsals and the launch together:** 70a's `LD_HARD` is
  launch + min(4 h, 5 h − the summed wall of every 70r run that day).
- **A repeated rehearsal** costs another ≈ 1 900 s (3 600 s worst). One repeat fits: two 70r at their
  worst leave 3 h, above 70a's 7 500 s. A third rehearsal at its worst leaves 2 h, below it, and the
  budget guard refuses the launch.
- **Stops:** a group is not started with less than 6 × 165 s left before `LD_HARD`. A stopped session
  writes `TRUNCATED-70a groups=<n>/6` and is scored at the n it reached; a null at reduced n
  reads NEEDS-MORE or GUARD-UNDERPOWERED, never a refutation.
- **Budget guard:** the launch is refused with less than the registered worst case left (70r 3 600 s,
  70a 7 500 s).

## 6. Pre-score on stored rows (host, before any session)

`reg-c8-store-place/prescore.py` → `prescore.out`.

- **Stage A's baseline clauses** (`full-store-holes.md` §4a), plan 54b's c8 rows, n = 6: B2048 D 4.44 s
  (band 3.7–4.9) PASS; B1024 D 0.93 s (0.75–1.0) PASS; B1024 / B2048 goodput 1.086 (1.05–1.11) PASS;
  B2048 κ 1.19 (1.05–1.30) PASS. The session's P2048, P1024 and RP2048 are therefore controls
  (replications), reported against these values, not tests.
- **The scorer's readouts on real rows** (`s70_score.row_metrics` on 69c1 G3's stored logs, n = 12 per
  arm; a parser check, not a result): c8 B D 4.34 s and R4 6.21 s (69c1's 4.34 / 6.2); `[SUMCAP] pin=`
  0.74–0.75; leg-0 rtp minimum 8 ms, median 68–106 ms, largest step at 10.3–14.8 s (the latch); `np_act` 0.
  **The `MAX_CWND` gauge binds:** Copa's leg-0 window sits at 10 000 on 0.52–0.65 of c8 ticks, on every
  arm, and never on c8's leg 1. The clamp the placement window reads (`store-coupling.md` §2.2, K05) is
  pinned more than half the time; reported per rule 18, it decides nothing here.
- **Part B (withdrawn, kept as a finding for the next sweep's registration):** `store-coupling.md` §4's
  share clause, scored at T = 0.15 on stored main rows with the Σ cwnd lower bound (those eras log no
  `scw=`), passes at W 256–512 (0.79–1.21) but **fails at W 768 (1.58, s56 P384) and at the W 2 048
  control (1.92, s54b B1024)**, where the slow leg sits at its link cap. As worded, two failing arms refute
  (d2), so the clause would have fired on the T = 0.15 replication alone; a scope below each T's flat edge
  is needed.

## 7. Part B withdrawn

The placement-temperature sweep (`store-coupling.md` §4) is withdrawn from this registration on the
coordinator's instruction (2026-12-02), after a Fable review of `store-coupling.md` found it not ready:
closure B is not self-consistent, T = 0.075 sits on the refutation line, `RWM_PLACE_T` has no `[GATES]`
witness and falls back to 0.15 silently on a bad value, and it had no control, statistics or void rule. The
decisive test is now a simulator run (input fix against law), outside this file.
- Its simulator screen was registered in `2c84b7e6` (this file's §7 then) and started; it was stopped
  before any row finished, no row was written and nothing was read. Its readout script is removed.
- The draft's part-B text is in `6fd5fbe0` for reference; stage C's in `c0387a0e`.

## 8. Rehearsal (before 70a; nothing in it is a result)

**On the host, before VM contact:**
1. The tools suite, with `tools/l1/test_harness70.py`: the table (36 rows; the Williams square's
   properties), the armspec of every token, the scrub list, every row witness both ways, the replacement
   rule, the stops and budget guard, scorer dry runs for every `LABEL70A` value (NEEDS-MORE-ROOM over a
   would-be CONFIRMED included), both input checks both ways, and the re-derived numbers against a hand
   value.
2. **Stub runs of every rehearsal token through the real battery path** (`stubrun_gen.py` /
   `test_stubrun.py`): P2048, RP2048, P1536, RP1024. Each must carry every readout of §2.3 and §4
   **non-null** (D, `room_rt`, κ, `Csrc`, `F_rt`, `succ_open`, pin shares, `[SUMCAP] pin=`, goodput, CPU,
   per-leg rtp minimum / median / step time, the drain split, `np_act`, the `MAX_CWND` share), and every
   witness must read as the token requires.
3. The freeze check (§1) and the CR check (`tools/l1/lib.sh` 0 CR bytes, rule 10).

**On the VM (70r: `LD_PLAN=70a LD_REHEARSE=1`):** both locks; build the branch head and record its
sha256 (the registered binary); manifest hit; tools tests; then 4 rows at c8, s42 r1 each: P2048, RP2048,
P1536, RP1024. `REHEARSAL-PASS` requires every witness of §4 as each arm requires and every readout
non-null, and prints `[FWDENV]` and the controller echo of each row. A failed rehearsal launches nothing.

## 9. Abort classes (priority order; the scored section opens with this table, filled)

| class | token |
|---|---|
| lock held | the battery's lock refusal |
| CRLF in the synced tree | `crlf_guard` |
| plan or launch env invalid | `ABORT-PLAN`, `ABORT-REHEARSE` |
| too little time left | `ABORT-BUDGET` (§5) |
| binary missing a knob or echo string | `ABORT-SHA` (preflight: `RWM_STORE_PATH_POOL`, `RWM_QUIC_CC`, both controller echoes, `[SUMCAP]`, `[QCC] t=`, `qal=`) |
| binary sha not the registered one | `ABORT-BIN-SHA` |
| engine tree not the manifest's | `ABORT-SUITES` |
| tools tests fail | `ABORT-TOOLS` |
| smoke witness fails | `ABORT-SMOKE` |
| sentinel unwritable, stage non-zero exit, bring-up exhausted | the battery's existing tokens |
| a group not started for time | `TRUNCATED-70a groups=<n>/6`, with the completed group count (a label, not an abort; §5) |

## 10. What each outcome triggers (registered now; nothing here edits the roadmap)

| outcome | goes to |
|---|---|
| `ROOM-CONFIRMED` | The c8 in-order delay is the store's hole room, and our BBR's extra delay at c8 is the room step: `reg-bbrrs-alone.md` §9.1's confirmation is met for the room mechanism. The fix stays the store law (`store-law-derivation`; owner rulings of 14–20 Nov): a smaller pool constant remains a workaround. Owner: whether §9.5's c8 route (gate-on default) is re-opened on this cause |
| `ROOM-REFUTED` | D is not set by the room alone: `rec-defect-full-store-holes` records the refuted accounting with its rows; the R4 − B step needs another mechanism before any fix |
| `ROOM-PARTIAL` | Owner with the failed clauses; no fix is built on the missed cells. A7 or A8 failed: the premise that moved is named, with the re-derived bands |
| `NEEDS-MORE-ROOM` | A pool that reaches the middle room, from the session's own C and F, registered before it runs |
| stage C (withdrawn) | `store-fix-maxbw-minrtt` stays open; its next step is §3.2's bench |

The roadmap moves with each result in the same push (`rec-defect-full-store-holes`,
`cc-defect-bbrrs-c8-delay`, and stage C's withdrawal on `store-fix-maxbw-minrtt`), by the coordinator.

## 11. Owed before VM contact

1. Review of the plan-70 harness diff and of this registration (Fable, 2026-12-02: launch stage A after
   the four fixes now in this file and the harness).
2. The host rehearsal steps of §8 passing on the reviewed harness commit.
3. The VM rehearsal 70r passing; its binary sha recorded here as the registered binary.
4. The freeze check before the launch.

## 12. Files

| file | what |
|---|---|
| `reg-c8-store-place/prescore.py`, `prescore.out` | the pre-score on stored rows (§6) |
| `tools/l1/plan70.py`, `tools/l1/s70_score.py`, `tools/l1/test_harness70.py`, `tools/l1/ref70-manifest.sha256` | the plan-70 table, scorer, tests and reference manifest |
