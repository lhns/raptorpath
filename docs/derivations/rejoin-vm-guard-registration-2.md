# Leg-rejoin VM guard, registration 2: the outage stages on the fixed engine, with T-send batched

Status: **DRAFT, not frozen** (2026-12-07). A Fable review comes before the freeze; the freeze is a tag on the commit that carries this file, and from then on only the pins of section 10 are filled. Nothing below is registered until the owner signs.

This registration re-runs the outage stages of registration 1 (`docs/derivations/rejoin-vm-guard-registration.md` at tag `rejoin-guard-frozen-a2`, commit `3ca34432`) on an engine with the session-B defect fixed, and carries the Realtime T-send fix in the same session as a batched cumulative arm (`CLAUDE.md`, "VM guards are batched"; the T-send VM design is `realtime-goodput-098.md` §7.8 on branch `rt098-design`). Everything registration 1 says and this file does not change stays as registered there: the blackout injector (4), the void rules and their precedence (4), the clause vocabulary (5), the execution witnesses (6), the abort classes (8). Section numbers below that cite "R1 §n" mean registration 1.

## 1. Why a second session

Session B of registration 1 read `REJOINFINAL REFUTED t=HOLDS o2=REFUTED o2s=HOLDS o1s=REFUTED o1v=REFUTED` (engine `17c10fbe`, BASE `accbe909`). Diagnosis: `scratchpad/rvB/NOTES.txt` (Fable). Four causes, two of them in the registration:

1. **Engine defect: return 2 s late (O2 2 rows, O1v 4 rows).** The dialler releases attempt k and starts k+1 in one tick; dropping k's `Connecting` sends a padded close-only Initial; at the server any Initial of at least 1 200 B with an unknown DCID is a new `Incoming`, and the owner let every new `Incoming` displace the pending rejoin. On the VM's multi-thread runtime that stale Incoming could arrive after the real attempt and displace it (the sim is single-threaded with a FIFO link and never reorders them). The client read `Lost` and waited `T_a`. **Fixed** on `rejoin-fix2` (`f9a080a0`, ADR-0085 Amendment 2): up to four candidates per leg are held side by side on their own release clocks; the first to pass both proofs swaps in. `[RJ]` gains per leg `cands` (the most candidates held at once) and `displaced` (candidates given up at the bound).
2. **Clause error: O1v `swap` (1 row).** Both ends came back on the old generation (gen 0, deaths 1, complete) by revival. The clause demanded `gen >= 1`. Fixed here (section 6.3).
3. **Clause error: O1s s2c server `deaths` (1 row).** D = 12 s = 2H is the knife edge for the server (unswept, R1 §5 limit (vi)). Swept in the sim; no D keeps the VM's client dying and its server alive, so the server may die once (section 6.4).
4. **Base behaviour: `fs_over` stops at N = 1 (9 O1s + 9 O1v rows, B and S).** With no live path the store cap fell back to its boot value 128, above the live cap, and the jump went out in one burst. **Fixed** on `rejoin-fix2` (`630e78b4`, paper §6.1): the cap holds its last value when no path is live, in both seats. B (`accbe909`) keeps the old behaviour, so the stop rule is scoped to the candidate's seat (section 6.6).

## 2. Binaries, seats and arms

Cumulative arms (`CLAUDE.md`: main, the stack without its last fix, the full stack; only the full stack is scored):

| registration name | harness seat | commit | what it is | role |
|---|---|---|---|---|
| **B** | `B` | `accbe909aa9820ae9366d287c2c62941aeb38636` (`default-flip`) | the flipped default without rejoin (v10, no `[RJ]`) | base; reported at the outage stages; with the legacy override it is stage R's scored denominator |
| **S** | `M` | `a151e9a83ebaa45e2a37b5bcd453cb2bb2572155` (`rejoin-fix2`) | B + rejoin + the fixes of section 1 (v11, `[RJ]` with `cands`/`displaced`) | the middle arm: reported, for attribution |
| **S′** | `S` | `ae4ec93dd29f027ce7dd816309dfdf0098f5df5b` (`rejoin-fix3`) | S + T-send default-on (`rt098-tsend` `39ec1943`, merged without conflict) | the candidate: **scored** |

The harness keeps the letter `S` for the scored seat (so stage T, the smoke rule "every clause HOLDS on the S row" and the scorers keep their meaning) and calls the middle arm `M`. In this file S and S′ are the registration's names; `M` and `S` are the harness's.

- **Release builds (Docker, `rust:1-slim-bookworm`, `cargo build --release --locked --bin raptorpath`):** B `476c471fcc7549d9d2b9159448ce2857480703c7822855f4139d37ff358390c0`; S `163eb859ab8fc4f0979eceb659fc1254a34ed3a459d1b5ccb4d6ceda54bf1a21`; S′ `456f0ff7e86304b8d6d2704fbac881e758d9270a6f112e6fce0e2480d14d6b10` (each from a fresh target volume; S and S′ reproduced in a second fresh volume). Recipe: empty `RUSTFLAGS` (the release build never sets `tokio_unstable`; only the sim tests do), `cargo build --release --locked --bin raptorpath` in the crate directory, as `binid.yml` builds. The S sha `fe2ff48a…` quoted in the hand-over does not reproduce from `a151e9a8` with this recipe; its build recipe is not recorded, so it is not used. Caution for host builds: a Docker target volume reused across commits can skip the rebuild (archived sources carry commit-time mtimes older than the cached artefact: `ae4ec93d` built on `a151e9a8`'s volume finished in 3.5 s with `a151e9a8`'s sha); the shas above are from fresh volumes. These are host references; the VM builds with its own toolchain (registration 1's VM sha for B was `c83829e6…`, not the Docker one), so the **registered shas are the VM rehearsal's `BINSHA.txt`**, as in R1 §9 (`PIN_SHA` stays empty).
- **CI:** S′ `ae4ec93d`: ci run 47736617576 and binid run 47736617571 green (the binid opt-out line is in the merge commit and in `39ec1943`). S `a151e9a8`: ci run 47733384608 green.
- **Seat identity (ABORT-SEAT before any row):** the pacer strings on all three; the `[RJ]` readout (`unread_dropped`, `rj_bytes`, `displaced:`) on S and S′, forbidden on B; the T-send token (` tsend=x`) on S′, forbidden on B and S. The three shas must be pairwise distinct.
- **Arm environments.** Every arm runs the shipped default with no env (`bbr_rs` plus the hand-off gate), except stage R's two legacy arms, which carry the legacy override `RWM_QUIC_CC=bbr RWM_HOFF_GATE=0` (the SG mechanism of R1: the scorer expects that echo on those arms and the default echo on every other, `VOID-MACHINE-ROW` otherwise). The battery scrubs `RWM_RATE_TSEND` with the other strays.

**Owner-delegated decision (recorded by the coordinator, 2026-12-07): sessions A and E of registration 1 are not re-run.** Basis: on rows without a death S behaves as the candidate A and E measured. Host identity, S against that candidate, `sim_full_store` rows c8-100, W256 and W304, seeds 301..325, Bulk, Auto and Realtime: **150 of 150 client logs byte-identical** (`scratchpad/dk5/rf2score.py` over `out-rf2B-*` / `out-rf2C-*`). Caveat: those run logs record only the sim binaries' shas (`511a8aaf…` and `9a64f700…`), not the git refs, so the base ref of that comparison is the coordinator's account, not verified from the logs. The two engine changes act only when a leg is dead (the candidate set) or no path is live (the store cap). T-send does change rows without a death: its non-outage evidence is §7.8's sim screens and this session's stage R; §7.8's reported stages F, H, A (identity) and ρ < 1 are not run here (section 9).

## 3. Sessions and budget

Two VM sessions, each under the 5 h cap: the rehearsal (which also builds the three binaries) and the scored session. Session token `rejoin-3`; stage order **T, R, O2, O2s, O1s, O1v**. Budget from the harness's `budget` verb (`plan_rejoin.py budget-report rejoin-3`), measured costs where they exist: tools tests measured 2 318-2 327 s (R2, R1b) on the old tree and priced here at **3 600 s** (+50 %): rejoin-3 adds a seat, stage R's scorer and their tests, and CI's wall on the branch rose from 16.7 to 28.4 min; unmeasured on the VM, and the launch reuses the rehearsal's run, so only the rehearsal carries it; B rows at the 200 s timeout + 15 s in the worst case, stage R rows 30 s (plan 64's measured `12 RC rows 360`, the stack registration's `R: 30`), stage T 1 200 s (vm-batch-1 3.3).

| piece | rows | per row (s) | typical | worst | basis |
|---|---|---|---|---|---|
| installs | | | 260 | 260 | R1 §7 |
| T (seats B and S′, two refusal rows) | 20 + 16 commands | | 1 200 | 1 200 | vm-batch-1 3.3 |
| R (BL, S, S′, B′ × 12) | 48 | 30 | 1 440 | 1 440 | plan 64 / stack R |
| O2 (S′ 12, S 6, B 6) | 24 | 127 (B worst 215) | 3 048 | 3 576 | 110 s data + 15 + 2 s onset-jitter slip |
| O2s (S′ 6, S 6, B 6) | 18 | 92 | 1 656 | 2 394 | 75 s data + 15 + 2 |
| O1s (S′ 6 + 6, S 3 + 3, B 3 + 3) | 24 | 92 | 2 208 | 2 946 | as O2s |
| O1v (S′ 6, S 3, B 3) | 12 | 134 | 1 608 | 1 851 | 90 s data + 27 s slip + 15 + 2 |
| replacements (2 slots in each table stage) | | | 1 000 | 1 000 | |
| **session** | 146 | | **12 420 (3.45 h)** | **14 667 (4.07 h)** | `LD_HARD` = launch + **16 800 s** (worst + 1 200, rounded up to 1 200; 4.67 h; reserve 2 133 s) |
| rehearsal: installs, tools tests 3 600, real-`tc` check 60, stage T smoke 420, one smoke row per (stage, arm) 2 269 | | | | **6 609** | `LD_HARD` = launch + 8 400 s |
| VM release builds of B, S, S′ (before the rehearsal, same VM session) | | | | about 1 800 (not measured on the VM; Docker: 5-10 min each) | |

Every stage is reachable in the worst case of the ones before it (`plan_rejoin.py reachable rejoin-3`). A stage with less than max(1 800, its worst + 600) s before `LD_HARD` is not started (`ABORT-BUDGET`); a cut stage reads `TRUNCATED` (R1 §2). Reachability at the worst case (seconds left / min-stage): T 16 540 / 1 800, R 15 340 / 2 040, O2 13 900 / 4 176, O2s 10 324 / 2 994, O1s 7 930 / 3 546, O1v 4 984 / 2 451. Draw shas (prefixes): r `d3a05685`, o2 `5e026e37`, o2s `1be0b3c6`, o1s `9baf614d`, o1v `91aaa581`.

**Arms dropped against registration 1, with the reason.** O2's SR99 (S at ρ 0.99, 6 rows at the 200 s timeout) and SG (S under the legacy override, 6 rows) were reported arms. Carrying them with the middle arm costs about 2 000 s and puts `LD_HARD` at 19 200 s, over the 5 h cap. Their questions were answered in session B: SR99's rejoin worked (its DNF is ρ = 0.99 abandonment, R1 §10b), and SG showed the late returns are the same on stock BBR with the gate off (NOTES item 1). The fix changes candidate handling at the server, which neither the controller nor ρ reaches. No scored n changed and no row was shortened.

## 4. Stage R: T-send's scored line (§7.8)

- **Cell:** c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s, no pacing, no blackout; 12 groups × 4 arms, randomised order and binary slots as the other stages.
- **Arms:** **BL** = B under the legacy override (§7.8's "B": the owner's 0.98 line is against the legacy machine; against B's own default it would read about 1.02-1.03 and be vacuous); **S** (seat `M`, default); **S′** (seat `S`, default); **B′** = S′ under the legacy override (§7.8: T-send moves the legacy machine too, sim g_leg 1.003-1.017).
- **Scored (TSENDFINAL):** HOLDS iff median goodput S′ / median goodput BL ≥ 0.98 **and** the paired ratio S′_g / BL_g ≥ 0.98 in at least two thirds of the groups where both are valid (8 of 12). REFUTED iff at least 10 such groups and either part fails. NOT SHOWN below 10. A valid S′ row that does not finish counts goodput 0. `fs_over > 0` on any S′ row is a stop (HOLDS becomes NOT SHOWN).
- **Reported, never deciding:** S′/B′ (median, paired count) and the flag `R-LEGACY-ONLY` when S′/BL holds and S′/B′ is under 0.98 (§7.2's rule: it goes back to the owner); S′/S; S/BL; B′/BL; in-order delay, client CPU per GB, start-up coded/source over 0-2 s, first `rsat < 1` per arm.
- **T-send's gauge (execution witness, per row; a failing row is `VOID-WITNESS`, replaced under the cap):** on every S′ and B′ row, the first client `[SPAN]` with `tsend=x<x̂>` and x̂ > 0 is printed at t ≤ 0.6 s (the 0.5 s tick plus the line's 0.1 s print resolution) and the first `rsat < 1` at t ≤ 1.1 s; on every S and BL row no `tsend=` token appears. The S and BL rows' first `rsat < 1` is reported against §7.8's D2 prediction (≥ 3.5 s), not a void: it reads the old law, and the arm's identity is already pinned by its sha.
- **Predictions (§7.8, from §7.3, §7.5 and §7.7 over 11 seeds):** S′/BL = 0.9664 · g_S with g_S 1.021-1.035, i.e. **0.987-1.000**; S′/B′ 0.974-0.990 (median about 0.984); S′ start-up coded/source (0-2 s) about 0.19 against S's 0.23-0.33; in-order delay of S′ within 5 % of S's.
- **A miss** on S′/BL means T-send alone does not carry the target; the next step is the open δ seat (§8.5 of the design). The rejoin decision does not depend on stage R (section 8).

## 5. Stage T

As R1 §3 (vm-batch-1 3.3), on seats B and S′: transfer rows c2, hints auto and realtime, 5 × 100 MB per (seat, hint), seed 42; the two mixed-version pairs B↔S′ must be refused. S never enters stage T: its handshake is S′'s.

## 6. The outage stages

### 6.1 Arms, n, draws

| stage | cell, blackout | S′ (scored) | S (reported) | B (reported) | valid S′ rows needed |
|---|---|---|---|---|---|
| O2 | c8, realtime, ρ = 1; leg 0 c2s; D = 40 s | 12 | 6 | 6 | 10 |
| O2s | c8, realtime, ρ = 1; leg 0 c2s; D = 12 s | 6 | 6 | 6 | 5 |
| O1s c2s | c2-100 single leg, auto; leg 0 c2s; D = 8 s fixed | 6 | 3 | 3 | 5 |
| O1s s2c | the same, leg 0 s2c; D = 12 s (6.4: server deaths ≤ 1) | 6 | 3 | 3 | 5 |
| O1v | c2-100 single leg, auto; leg 0 c2s; D = 27 s | 6 | 3 | 3 | 5 |

Fresh seeds: `DRAW_SEED = 20261207`, `ORDER_SEED = 7082`. Groups carry S′ with S and B paired on one netem seed where both run (groups 0-5 at O2, 0-2 at O1s and O1v, all at O2s). S rows read every `[RJ]`-based witness as S′ rows do (they are a rejoin seat) and are never scored.

### 6.2 Phase: the onset is jittered per row

The session-B failures sat at a fixed phase against the client's 2 s attempt grid (restore at +0.07 s at O2, +0.9 s at O1v), so every row tested nearly the same race. The client's attempt grid is anchored at its death verdict, and that verdict is taken on the client's own 2 s report tick, not at onset + H: in the sim (`vm2_sweep_o2_onset`, c8 realtime, D = 40, onsets 20.00-21.75 s in 0.25 s steps) the client's verdict stays at 30.123 s for an onset of 20.00 and at 32.123 s for every later onset, so the restore minus the grid steps with the onset, 127 to 1 877 ms, covering the 2 s grid. **The onset jitter therefore moves the phase that matters; D stays fixed.** Registered, per row, seeded and deterministic in (stage, arm, rep), the same for a replaced slot:

- onset = 20 s + u_on, u_on uniform on [0, 2) (`random.Random("rejoin3-onset:<DRAW_SEED>:<stage>:<arm>:<rep>")`); it also moves the phase against the server's 2 s report tick (the O1s c2s server death, R1 §5 limit (vi), swept there at D = 8 s over the same 2 s of onset: all phases pass);
- D fixed per cell, as R1: O2 40 s, O2s 12 s, O1s c2s 8 s, O1s s2c 12 s (6.4), O1v 27 s.

The draws (seeds, orders, slots, onsets) are printed by `plan_rejoin.py draw all` and registered at the rehearsal (`AMENDMENT-REJOIN.txt`); each row prints `onset=`, `dur=` and `phase=` (restore minus the client's death verdict, modulo 2 s, where the client died), so the spread the VM realised is read, not assumed.

### 6.3 O1v: `swap` becomes "swap or revival"

At each end the clause holds if (gen ≥ 1 and swaps ≥ 1) **or** (gen 0, deaths 1, and that end's `return` holds: its `np_act` back to the pre-outage value within the bound). The row reports `via=swap|revival`. Basis: session B's S s399 r5 returned at +0.07 / +0.08 s on the old generation, complete; return by revival is what R1 already registers as normal at O1s c2s. The `return` clause and its bound are unchanged, so a revival that is late still fails.

### 6.4 O1s s2c: D stays at 12 s and the server may die once

The brief was to move D off the knife edge as R1 did for c2s, or else to allow server `deaths ≤ 1` with the reason. The sweep says no D does the first on the VM.

Sim sweep (`vm2_sweep_o1s_s2c_duration` and `_seeds`, default machine, onsets 20.0 / 20.5 / 21.0 / 21.5 s, raw lines in `scratchpad/vm2sweep/sweep.txt`). The client margin is t_e minus the client's death verdict; the client must die before the restore. The server margin is H minus the server's largest arrival age before the client's swap lands; the server must not die.

| D (s) | seeds | client dies and swaps in every phase | client margin min (ms) | server margin min (ms) | server deaths |
|---|---|---|---|---|---|
| 7 / 7.5 | 301 | **no** (2 / 1 of 4 phases: the client never dies) | 436 / 437 | about 5 970 | 0 |
| 8 | 301 | yes | 437 | about 5 970 | 0 |
| 9 | 301 | yes | 1 437 | 5 413 | 0 |
| 10 | 301-303 | yes | 2 434 | 3 944 | 0 |
| 11 | 301-303 | yes | 3 433 | 3 374 | 0 |
| 12 | 301-303 | yes | 4 433 | 1 944 | 0 |

**The VM disagrees with the sim.** Session B's six S-s2c rows (`scratchpad/rvB/timeline-summary.txt`, D = 12) put the client's death at t_e − 4.09 to −4.14 s, that is onset + 7.9 s, later than the sim's onset + 6.1 to 7.6 s. Its swap landed at t_e + 0.30 to +0.96 s. The one server death came at t_e − 0.126 s, onset + 11.9 s.

Two conditions pull D in opposite directions:
- The client must die. On the VM it dies about 8 s after the onset, so D must exceed about 8 s with margin.
- The server must not die. On the VM it can die from about 10 s after the onset, and it is safe only if the swap lands first. The swap lands at the restore plus up to 2.52 s, the return bound. That needs D below about 7.4 s.

No D satisfies both, so the fallback applies. **D stays 12 s**, and the client keeps its largest margin (4.1 s on the VM). **The server may die once (`deaths ≤ 1`).** A server that dies falls under the `return` clause like any end that saw the leg die: it must come back within the bound. Session B's one such row came back at t_e + 0.93 s. Everything else is unchanged: the client dies exactly once and swaps, and the server swaps.

### 6.5 The rejoin fix's own gauge

Per outage stage, over the valid S′ rows: **`cands ≥ 2` on leg 0 at either end on at least one row**, else the stage reads **GUARD-BLIND for the fix** (a reported witness line `RJFIX`, not a clause and not part of the stage label: the fix acts only when a stale Incoming arrives while a candidate is pending, which the VM produced on 6 of 18 late-prone rows in session B and cannot be forced). `displaced` (the bound binding) is reported, predicted 0. The same is reported over S rows.

Expected: **LIVE possible at O2, O1v and O1s s2c** (a client attempt is released while the link is down, so a stale close can follow the real attempt); **GUARD-BLIND expected at O1s c2s** (no attempt at all: the client never dies) and **likely at O2s** (the first attempt is the one that succeeds, NOTES item 1). A stage with the fix GUARD-BLIND still reads its clauses; the late-return failure mode is caught by `return` either way.

### 6.6 `fs_over`: a stop on S′ rows, a registered reading on B

- **Prediction:** `fs_over = 0` on every S′ and S row of every stage, the N = 1 rows (O1s s2c, O1v) included, because the cap holds its last value when no path is live.
- **Stop (kept):** `fs_over > 0` on any S′ row of any stage withholds HOLDS (NOT SHOWN), as R1 §6.
- **B and S rows:** reported per row and per stage (`FSOVER-REPORT`), never a stop. Expected on B: `fs_over > 0` on the rows where the client dies at N = 1 (O1s s2c, O1v), as in session B (B s191: 68 → 128 = fs_over 59 + bypass 1); 0 elsewhere. A non-zero S row is a finding against the store-cap fix.

### 6.7 Other readings and predictions

- **Return (O2, O1s, O1v) and dwell (O2s):** the clauses and bounds of R1 §5 are unchanged. The bound is `T_back_bound = T_a + 2 RTT_0 + 0.5 s` (2.52 s at c8 and at c2), plus the end's sampling interval (client 0.2 s, server 2 s). With the displacement fixed, every S′ return lands at the first attempt after the restore.
  - **Sim basis** (seed 301, all runs complete, leg 1 untouched at N = 2):
    - O2 over the onset (D = 40): client back 373 to 1 123 ms after t_e, server 138 to 2 854 ms (bound 4.52 s); deaths 1 and gen 1 at both ends.
    - O2s and O1v: these were swept over D, not over the onset (`vm2_sweep_o2s_duration`, D 12 to 14 s; `vm2_sweep_o1v_duration`, D 25 to 27 s). Both death verdicts sit on their own 2 s ticks, so shifting D by up to 2 s visits the same restore-to-grid phases as shifting the onset by up to 2 s. That equivalence is argued from the tick mechanism and was not re-measured at fixed D.
    - O2s: server dwell 6.39 to 10.0 s, inside the clause window [H − 2 ticks, H + 3 T_rep + 2 RTT_0] = [2.0, 12.02] s; client dwell 2.25 to 4.25 s.
    - O1v: client back 312 to 1 062 ms, server 57 to 2 786 ms; deaths 1 and gen 1 at both ends.
  - **O1v's margin to the server's 30 s idle close:** R1's 2.96 s was the best phase (first c2s arrival 46 ms after t_e). At the worst phase the first arrival lands up to about 1.06 s after t_e, which leaves about 1.9 s. On the VM in session B, S completed 6 of 6 rows even where the swap came at t_b + 29.93 to 29.95 s (NOTES item 3). The swap carries the session, so the idle close of the old generation does not end it.
  - **Risk:** the longest sim server return (2.85 s) is inside the bound only through the server's 2 s sampling allowance. A VM row that adds a lost Initial (PTO 1 s) to an unlucky phase can reach the bound, and catching that is what the clause is for.
- **BASE-DEATH stays a reading.** On the VM, B survived the 27 s outage in session B (3 of 3 complete: client transmission resumed at 47.4 / 47.9 / 49.7 s against a server idle close at 50.06 s, margins 2.7 / 2.2 / 0.4 s; NOTES item 3). So "B dies at O1v" is not a VM fact and is never a clause, void or verdict input. 
- **T-send's echo at the outage stages (reported):** `TSEND-ECHO` per stage, the S′ rows carry the token and the S and B rows none.
- **`cands` and `displaced`** are parsed from `[RJ]` (absent on B, never read as 0 there) and printed in each row's trace.

## 7. Clauses unchanged

R1 §5's clauses and §6's witnesses apply on every valid S′ row, with the changes above: `complete`, `return`, `dwell`, `swap` (O1v as 6.3), `deaths` (O1s s2c as 6.4), `leg1`, `repair` + `repair_rx`, `bytes`, `refused`; `cap` stays a reported reading (R1 §10b). Void rules and their cap of 2 replaced slots per stage as R1 §4.

## 8. Labels and the merge rule

- **REJOINFINAL** over T, O2, O2s, O1s, O1v: REFUTED if any stage is, else UNKNOWN for an unknown label, else NOT SHOWN / GUARD-BLIND, else HOLDS (R1 §2).
- **TSENDFINAL** over R (section 4).
- **The owner's merge rule (quoted, 2026-12-05, R1 §10a):** "Merge unless refuted": merge unless any clause reads REFUTED, provided the four promotion lines hold; NOT SHOWN, UNKNOWN, GUARD-BLIND and a CPU-only NOT-IDENTICAL within 12 % do not block, and are recorded as open items.
- **The four promotion lines (the owner's lines of 2026-12-04), as read in this session:** L1 CPU: stage R median client CPU per GB, S′/S ≤ 1.12 (S′/BL reported beside it); L2 Realtime throughput: stage R median goodput S′/BL ≥ 0.95; L3 every run finishing: every valid S′ row of every stage completes (T transfers, R rows, the outage `complete` clause); L4 no collapse: no valid S′ row of stage R below 0.5 × BL's median goodput. A line that cannot be read is UNKNOWN and sends the decision to the owner (`ASK`).
- **What merges:** rejoin (`rejoin-fix2`) merges iff no rejoin stage reads REFUTED and L1-L4 hold. T-send merges with it iff, in addition, stage R HOLDS; if R is REFUTED, rejoin merges as `rejoin-fix2` and the outage evidence is S′'s with S reported beside it (S′ = S + T-send; an S′-only failure that S does not show is attributed to T-send). The scorer prints `MERGE-RULE rejoin=… tsend=…`.

## 9. Not in this session (owed, named)

- **Stage E** (ρ < 1 intake bound) does not run. Its scorer gap is owed if it ever runs again: E was never in `FAMILY_STAGES`, and goodput is unreadable on its DNF-by-design rows.
- §7.8's reported stages **F** (frames), **H** (headroom), **A identity** (Auto c2, S against S′) and **ρ < 1** for T-send.
- The O2 ρ 0.99 and legacy (SG) arms (section 3).
- Ledger items from R1 §10b (T3's vacuous cap assertion, `cap_series` mixing ends, the store-cap anchor on paced app-limited rows) stay open.

## 10. Harness, launch and pins

- **Files** (`tools/l1` on `rejoin-fix3`): `plan_rejoin.py` (session `rejoin-3`, three seats, stage R, jitter, budget), `s_rejoin.py` (the clause changes, `RJFIX`, `FSOVER-REPORT`, `TSEND-ECHO`, `final` with `TSENDFINAL`, `PROMOTION` and `MERGE-RULE`), new `s_rejoin_r.py` (stage R), `stub_rows_rejoin.py`, `loopdiag_rejoin.sh`, the PRJ paths of `loopdiag_battery.sh` and `loopdiag_run_all.sh`, tests (`test_plan_rejoin.py`, `test_s_rejoin.py`, new `test_s_rejoin_r.py`, the `rejoin-3/*` cases of `test_stubrun.py`, `test_hermetic_env.py`), `harness_paths.py`. Commits `d0148c89`, `ec336cab`, `394c8d7e`, `f11c76a4`; the sim sweeps (`#[ignore]` tests `vm2_sweep_*` in `raptorpath/tests/sim_rejoin.rs`, test code only) `e584906e`, raw output `scratchpad/vm2sweep/sweep.txt`. Stub path: the 41 `rejoin-3/*` cases of `test_stubrun.py` pass in Docker (`STUBRUN_FULL=1`).
- **Launch sequence (VM worker):** (1) build B, S and S′ from the three commits of section 2 in three clean checkouts, each with its own fresh target directory and `RUSTFLAGS` unset: `cd raptorpath && cargo build --release --locked --bin raptorpath`; check `git rev-parse HEAD` in each and that the three shas differ; (2) rehearsal `LD_PLAN=rejoin-3 LD_REHEARSE=1 LD_BIN_PREBUILT_{B,M,S}=… LD_HARD=$(( $(date +%s) + 8400 ))`: records `BINSHA.txt`, `AMENDMENT-REJOIN.txt` (the draws) and `REALTC-PASS`, smokes every (stage, arm); (3) session `LD_PLAN=rejoin-3 LD_REHEARSAL_RUN=<rehearsal dir> LD_BIN_PREBUILT_{B,M,S}=<same files> LD_BIN_SHA_{B,M,S}=<BINSHA.txt> LD_HARD=$(( $(date +%s) + 16800 ))`. No `RWM_*` env on any launch.
- **Pins to fill at the rehearsal:** the three VM shas, the tools-manifest hash, the realised draws. Nothing else changes after the freeze.
