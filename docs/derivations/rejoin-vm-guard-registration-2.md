# Leg-rejoin VM guard, registration 2: the outage stages on the fixed engine, with T-send batched

Status: **FROZEN** at tag `rejoin-guard2-frozen` (`a536c270`), 2026-12-07; **Amendment 1** (section 11, the O1s c2s return) at tag `rejoin-guard2-frozen-a1`, signed by the coordinator before any scored row. From here only the pins of section 10 are filled.

This registration re-runs the outage stages of registration 1 (`docs/derivations/rejoin-vm-guard-registration.md` at tag `rejoin-guard-frozen-a2`, commit `3ca34432`) on an engine with the session-B defect fixed, and carries the Realtime T-send fix in the same session as a batched cumulative arm (`CLAUDE.md`, "VM guards are batched"; the T-send VM design is `realtime-goodput-098.md` §7.8 on branch `rt098-design`). Everything registration 1 says and this file does not change stays as registered there: the blackout injector (4), the void rules and their precedence (4), the clause vocabulary (5), the execution witnesses (6), the abort classes (8). Section numbers below that cite "R1 §n" mean registration 1.

## 1. Why a second session

Session B of registration 1 read `REJOINFINAL REFUTED t=HOLDS o2=REFUTED o2s=HOLDS o1s=REFUTED o1v=REFUTED` (engine `17c10fbe`, BASE `accbe909`). Diagnosis: `scratchpad/rvB/NOTES.txt` (Fable). Four causes, two of them in the registration:

1. **Engine defect: return 2 s late (O2 2 rows, O1v 4 rows).** The dialler releases attempt k and starts k+1 in one tick; dropping k's `Connecting` sends a padded close-only Initial; at the server any Initial of at least 1 200 B with an unknown DCID is a new `Incoming`, and the owner let every new `Incoming` displace the pending rejoin. On the VM's multi-thread runtime that stale Incoming could arrive after the real attempt and displace it (the sim is single-threaded with a FIFO link and never reorders them). The client read `Lost` and waited `T_a`. **Fixed** on `rejoin-fix2` (`f9a080a0`, ADR-0085 Amendment 2): up to four candidates per leg are held side by side on their own release clocks; the first to pass both proofs swaps in. `[RJ]` gains per leg `cands` (the most candidates held at once) and `displaced` (candidates given up at the bound).
2. **Clause error: O1v `swap` (1 row).** Both ends came back on the old generation (gen 0, deaths 1, complete) by revival. The clause demanded `gen >= 1`. Fixed here (section 6.3).
3. **Clause error: O1s s2c server `deaths` (1 row).** D = 12 s = 2H is the knife edge for the server (unswept, R1 §5 limit (vi)). Swept in the sim; no D keeps the VM's client dying and its server alive, so the server may die once (section 6.4).
4. **Base behaviour: `fs_over` stops at N = 1 (9 O1s + 9 O1v rows, B and S).** With no live path the store cap fell back to its boot value 128, above the live cap, and the jump went out in one burst. **Fixed** on `rejoin-fix2` (`630e78b4`, paper §6.1): the cap holds its last value when no path is live or every live path's anchor is cold (`sender_phases.rs` 213-216), in both seats. B (`accbe909`) keeps the old behaviour, so the stop rule is scoped to the candidate's seat (section 6.6).

## 2. Binaries, seats and arms

Cumulative arms (`CLAUDE.md`: main, the stack without its last fix, the full stack). Departure from "only the full stack is scored", made so that a failure of the last fix alone cannot block the fixes under it: **S is scored for the rejoin decision and S′ for T-send's**, each at full n at every outage stage.

| registration name | harness seat | commit | what it is | role |
|---|---|---|---|---|
| **B** | `B` | `accbe909aa9820ae9366d287c2c62941aeb38636` (`default-flip`) | the flipped default without rejoin (v10, no `[RJ]`) | base; reported at the outage stages; with the legacy override it is stage R's scored denominator |
| **S** | `M` | `a151e9a83ebaa45e2a37b5bcd453cb2bb2572155` (`rejoin-fix2`) | B + rejoin + the fixes of section 1 (v11, `[RJ]` with `cands`/`displaced`) | **scored for rejoin** (outage stages, full n) |
| **S′** | `S` | `ae4ec93dd29f027ce7dd816309dfdf0098f5df5b` (`rejoin-fix3`) | S + T-send default-on (`rt098-tsend` `39ec1943`, merged without conflict) | **scored for T-send** (outage stages at full n, stage R, stage T) |

The harness keeps the letter `S` for S′ (so stage T and the scorers keep their seat names) and calls rejoin-fix2 `M`. In this file S and S′ are the registration's names; `M` and `S` are the harness's.

- **Release builds (Docker, `rust:1-slim-bookworm`, `cargo build --release --locked --bin raptorpath`):** B `476c471fcc7549d9d2b9159448ce2857480703c7822855f4139d37ff358390c0`; S `163eb859ab8fc4f0979eceb659fc1254a34ed3a459d1b5ccb4d6ceda54bf1a21`; S′ `456f0ff7e86304b8d6d2704fbac881e758d9270a6f112e6fce0e2480d14d6b10` (each from a fresh target volume; S and S′ reproduced in a second fresh volume). Recipe: empty `RUSTFLAGS` (the release build never sets `tokio_unstable`; only the sim tests do), `cargo build --release --locked --bin raptorpath` in the crate directory, as `binid.yml` builds. The S sha `fe2ff48a…` quoted in the hand-over does not reproduce from `a151e9a8` with this recipe; its build recipe is not recorded, so it is not used. Caution for host builds: a Docker target volume reused across commits can skip the rebuild (archived sources carry commit-time mtimes older than the cached artefact: `ae4ec93d` built on `a151e9a8`'s volume finished in 3.5 s with `a151e9a8`'s sha); the shas above are from fresh volumes. These are host references; the VM builds with its own toolchain (registration 1's VM sha for B was `c83829e6…`, not the Docker one), so the **registered shas are the VM rehearsal's `BINSHA.txt`**, as in R1 §9 (`PIN_SHA` stays empty).
- **CI:** S′ `ae4ec93d`: ci run 47736617576 and binid run 47736617571 green (the binid opt-out line is in the merge commit and in `39ec1943`). S `a151e9a8`: ci run 47733384608 green.
- **Seat identity (ABORT-SEAT before any row):** the pacer strings on all three; the `[RJ]` readout (`unread_dropped`, `rj_bytes`, `displaced:`) on S and S′, forbidden on B; the T-send token (` tsend=x`) on S′, forbidden on B and S. The three shas must be pairwise distinct.
- **Arm environments.** Every arm runs the shipped default with no env (`bbr_rs` plus the hand-off gate), except stage R's two legacy arms, which carry the legacy override `RWM_QUIC_CC=bbr RWM_HOFF_GATE=0` (the SG mechanism of R1: the scorer expects that echo on those arms and the default echo on every other, `VOID-MACHINE-ROW` otherwise). The battery scrubs `RWM_RATE_TSEND` with the other strays.

**Owner-delegated decision (recorded by the coordinator, 2026-12-07): sessions A and E of registration 1 are not re-run.** Basis: on rows without a death S behaves as the candidate A and E measured. Host identity, re-verified with a fresh target volume per commit: **`17c10fbe` (the candidate A and E measured) against S `a151e9a8`, `sim_full_store` rows c8-100, W256 and W304, seeds 301..325: Bulk 50/50, Auto 50/50, Realtime 50/50 raw `c.log` byte-identical** (evidence `scratchpad/idre`; sim binaries `511a8aaf…` and `b0fc8af7…` differ, as do the `tokio_unstable` release builds `0f137faa…` and `42d1e913…`, so two distinct builds produced the same traces). An earlier run of the same comparison had tested `f9a080a0` (the commit before the test-seam move) and read the same. Limit: every Realtime row ends at `virtual_limit` in both arms, so the Realtime identity covers the limit-truncated trace, not a completed transfer. The two engine changes act only when a leg is dead (the candidate set) or no live anchor is warm (the store cap). **The A and E evidence therefore transfers to S (seat `M`) only, not to S′.** T-send changes rows without a death; its VM evidence in this session is stage R, stage T and the paced outage rows. There is no Bulk row and no ρ < 1 row of S′: **an accepted gap**, recorded with §7.8's unrun reported stages F, H, A identity and ρ < 1 (section 9).

## 3. Sessions and budget

Two VM sessions, each under the 5 h cap: the rehearsal and the scored session. The three seats are already built on the VM (section 10), so neither session builds. Session token `rejoin-3`; stage order **T, R, O2, O2s, O1s, O1v**. Budget from the harness's `budget` verb (`plan_rejoin.py budget-report rejoin-3`), measured costs where they exist: tools tests measured 2 318-2 327 s (R2, R1b) on the old tree and priced here at **3 940 s** (2 314 s × 1.70, the growth of CI's wall on the branch from 16.7 to 28.4 min, assumed to be the tools tests' growth); unmeasured on the VM, and the launch reuses the rehearsal's run, so only the rehearsal carries it; B rows at the 200 s timeout + 15 s in the worst case, stage R rows 30 s (plan 64's measured `12 RC rows 360`, the stack registration's `R: 30`), stage T 1 200 s (vm-batch-1 3.3).

| piece | rows | per row (s) | typical | worst | basis |
|---|---|---|---|---|---|
| installs | | | 260 | 260 | R1 §7 |
| T (seats B and S′, two refusal rows) | 20 + 16 commands | | 1 200 | 1 200 | vm-batch-1 3.3 |
| R (BL, S, S′, B′ × 12) | 48 | 30 | 1 440 | 1 440 | plan 64 / stack R |
| O2 (S′ 12, S 12, B 6) | 30 | 127 (B worst 215) | 3 810 | 4 338 | 110 s data + 15 + 2 s onset-jitter slip |
| O2s (S′ 6, S 6, B 6) | 18 | 92 | 1 656 | 2 394 | 75 s data + 15 + 2 |
| O1s (S′ 6 + 6, S 6 + 6, B 3 + 3) | 30 | 92 | 2 760 | 3 498 | as O2s |
| O1v (S′ 6, S 6, B 3) | 15 | 134 | 2 010 | 2 253 | 90 s data + 27 s slip + 15 + 2 |
| replacements | | | 600 | 600 | R1's allowance |
| **session** | 161 | | **13 736 (3.82 h)** | **15 983 (4.44 h)** | `LD_HARD` = launch + **17 400 s** (worst + 1 200, rounded up to 600; 4.83 h; reserve 1 417 s; 600 s under the cap) |
| rehearsal: installs, tools tests 3 940, real-`tc` check 60, stage T smoke 420, one smoke row per (stage, arm) 2 269 | | | | **6 949** | `LD_HARD` = launch + 8 400 s |

Every stage is reachable in the worst case of the ones before it (`plan_rejoin.py reachable rejoin-3`). A stage with less than max(1 800, its worst + 600) s before `LD_HARD` is not started (`ABORT-BUDGET`); a cut stage reads `TRUNCATED` (R1 §2). Reachability at the worst case (seconds left / min-stage): T 17 140 / 1 800, R 15 940 / 2 040, O2 14 500 / 4 938, O2s 10 162 / 2 994, O1s 7 768 / 4 098, O1v 4 270 / 2 853. Draw shas (prefixes, jitter keyed per group; full values in `plan_rejoin.py draw all`): r `d3a05685`, o2 `091e0dd4`, o2s `f949bbc8`, o1s `4edc161f`, o1v `a1906380`. **Measured walls** (session B, Fable's `rvreg2/walls.py`): O2 113 s per row, O2s 78, O1s 77.5, O1v 92.5 (B rows completed, none at the timeout), T 279 s; stage R 15.4 s per row (session A, 24 rows). At those prices the session runs about 9 300 s (2.6 h); the table above is the worst case, which sets `LD_HARD`.

**Arms against registration 1.** O2's SR99 (ρ 0.99) and SG (legacy override) reported arms are dropped. With S at full n beside S′ the session needs their 1 290 + 774 s to stay under the 5 h cap. Session B answered their questions: SR99's rejoin worked (its DNF is ρ = 0.99 abandonment, R1 §10b), and SG showed the late returns are the same on stock BBR with the gate off (NOTES item 1). The fix changes candidate handling at the server, which neither the controller nor ρ reaches. No scored n changed and no row was shortened.

## 4. Stage R: T-send's scored line (§7.8)

- **Cell:** c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s, no pacing, no blackout; 12 groups × 4 arms, randomised order and binary slots as the other stages.
- **Arms:** **BL** = B under the legacy override (§7.8's "B": the owner's 0.98 line is against the legacy machine; against B's own default it would read about 1.02-1.03 and be vacuous); **S** (seat `M`, default); **S′** (seat `S`, default); **B′** = S′ under the legacy override (§7.8: T-send moves the legacy machine too, sim g_leg 1.003-1.017).
- **Scored (TSENDFINAL):** HOLDS iff median goodput S′ / median goodput BL ≥ 0.98 **and** the paired ratio S′_g / BL_g ≥ 0.98 in at least two thirds of the groups where both are valid (8 of 12). REFUTED iff at least 10 such groups and either part fails. NOT SHOWN below 10. A valid S′ row that does not finish counts goodput 0. `fs_over > 0` on any S′ row is a stop (HOLDS becomes NOT SHOWN).
- **Reported, never deciding:** S′/B′ (median, paired count) and the flag `R-LEGACY-ONLY` when S′/BL holds and S′/B′ is under 0.98 (§7.2's rule: it goes back to the owner); S′/S; S/BL; B′/BL; in-order delay, client CPU per GB, start-up coded/source over 0-2 s, first `rsat < 1` per arm.
- **T-send's gauge (execution witness, per row; a failing row is `VOID-WITNESS`, replaced under the cap):** on every S′ and B′ row, the first client `[SPAN]` with `tsend=x<x̂>` and x̂ > 0 is printed at t ≤ 0.6 s (the 0.5 s tick plus the line's 0.1 s print resolution) and the first `rsat < 1` at t ≤ 1.1 s; on every S and BL row no `tsend=` token appears. The S and BL rows' first `rsat < 1` is reported against §7.8's D2 prediction (≥ 3.5 s), not a void: it reads the old law, and the arm's identity is already pinned by its sha.
- **Predictions (§7.8, from §7.3, §7.5 and §7.7 over 11 seeds):** S′/BL = 0.9664 · g_S with g_S 1.021-1.035, i.e. **0.987-1.000**; S′/B′ 0.974-0.990 (median about 0.984); S′ start-up coded/source (0-2 s) about 0.19 against S's 0.23-0.33; in-order delay of S′ within 5 % of S's.
- **A miss** on S′/BL means T-send alone does not carry the target; the next step is the open δ seat (§8.5 of the design). The rejoin decision does not depend on stage R (section 8).

## 5. Stage T

As R1 §3 (vm-batch-1 3.3), on seats B and S′: transfer rows c2, hints auto and realtime, 5 × 100 MB per (seat, hint), seed 42; the two mixed-version pairs B↔S′ must be refused. S never enters stage T: S and S′ share the handshake and the wire version (T-send touches neither), so stage T on S′ stands for both and feeds the rejoin label.

## 6. The outage stages

### 6.1 Arms, n, draws

| stage | cell, blackout | S (scored: rejoin) | S′ (scored: T-send) | B (reported) | valid rows needed per scored arm |
|---|---|---|---|---|---|
| O2 | c8, realtime, ρ = 1; leg 0 c2s; D = 40 s | 12 | 12 | 6 | 10 |
| O2s | c8, realtime, ρ = 1; leg 0 c2s; D = 12 s | 6 | 6 | 6 | 5 |
| O1s c2s | c2-100 single leg, auto; leg 0 c2s; D = 8 s fixed (return bound and client death: Amendment 1, section 11) | 6 | 6 | 3 | 5 |
| O1s s2c | the same, leg 0 s2c; D = 12 s (6.4: server deaths ≤ 1) | 6 | 6 | 3 | 5 |
| O1v | c2-100 single leg, auto; leg 0 c2s; D = 27 s | 6 | 6 | 3 | 5 |

Fresh seeds: `DRAW_SEED = 20261207`, `ORDER_SEED = 7082`. Every group carries S and S′ on one netem seed and one onset, with B where it runs (groups 0-5 at O2, 0-2 at O1s and O1v, all at O2s). Each outage stage has **two labels**, one per scored seat, computed by the same clauses over that seat's rows: S's decides rejoin, S′'s feeds T-send. A seat's `fs_over` stop and its smoke row (every clause HOLDS) are its own.

### 6.2 Phase: the onset is jittered per row

The session-B failures sat at a fixed phase against the client's 2 s attempt grid (restore at +0.07 s at O2, +0.9 s at O1v), so every row tested nearly the same race. The client's attempt grid is anchored at its death verdict, and that verdict is taken on the client's own 2 s report tick, not at onset + H: in the sim (`vm2_sweep_o2_onset`, c8 realtime, D = 40, onsets 20.00-21.75 s in 0.25 s steps) the client's verdict stays at 30.123 s for an onset of 20.00 and at 32.123 s for every later onset, so the restore minus the grid steps with the onset, 127 to 1 877 ms, covering the 2 s grid. **The onset jitter therefore moves the phase that matters; D stays fixed.** Registered, per group, seeded and deterministic in (stage, rep) (plus the direction at O1s), so **every arm of a group runs at the same phase** and the paired readings (S′ against S and B) are not confounded with phase; a replaced slot gets the same onset:

- onset = 20 s + u_on, u_on uniform on [0, 2) (`random.Random("rejoin3-onset:<DRAW_SEED>:<stage>:<rep>")`, at O1s `"...:<stage>:<dir>:<rep>"`); it also moves the phase against the server's 2 s report tick (the O1s c2s server death, R1 §5 limit (vi), swept there in the sim at D = 8 s over the same 2 s of onset: all phases pass in the sim; on the VM the cell's return also depends on quinn's PTO ladder, which the onset does not move: section 11);
- D fixed per cell, as R1: O2 40 s, O2s 12 s, O1s c2s 8 s, O1s s2c 12 s (6.4), O1v 27 s.

The draws (seeds, orders, slots, onsets) are printed by `plan_rejoin.py draw all` and registered at the rehearsal (`AMENDMENT-REJOIN.txt`); each row prints `onset=`, `dur=` and `phase=`, so the spread the VM realised is read, not assumed. `phase=` is the restore time from the injector's `[BLACKOUT]` off stamp (`wall_after` of the first off call) minus the client engine's own death line ("path timed out") in its log, modulo T_a; on session B's s872 and s574 it reads 0.074 and 0.118 s, equal to `rvB/tl.py`'s restore minus the last attempt start. It is not taken from the `[RJ]` print, which lags by up to a print interval (session B: a true 0.07 s printed as 1.95 s). A client that never dies prints `phase=-`.

### 6.3 O1v: `swap` becomes "swap or revival"

At each end the clause holds if (gen ≥ 1 and swaps ≥ 1) **or** (gen 0, deaths 1, and that end's `return` holds: its `np_act` back to the pre-outage value within the bound). The row reports `via=swap|revival`. Basis: session B's S s399 r5 returned at +0.07 / +0.08 s on the old generation, complete; return by revival is what R1 already registers as normal at O1s c2s. The `return` clause and its bound are unchanged, so a revival that is late still fails.

### 6.3b O2s and O1s s2c: a client that never died, and swap or revival at every end

At D = 12 s the client's death verdict lands within a tick of the restore: on the VM in session B at t_e − 0.057 to −0.088 s (6 of 6 rows, onset 20.00), and in the sim the verdict moves from 30.123 s to 32.123 s as the onset passes about 20.1 s (`vm2_sweep_o2_onset`). With the onset jittered some rows will put the restore before the client's verdict, and the client then never dies. **That is a correct build's outcome and is registered as valid:** at O2s the client may have `deaths 0` (no `[RJ]` death) with its leg active after the restore; `swap` and `deaths` are then not asked of the client, and its dwell is reported `-`. The server still dies exactly once. A client that dies twice still fails.

**Swap or revival per end wherever the old generation can outlive the outage:** both ends at O2s and the client at O1s s2c, as at O1v (6.3). Revival = gen 0, deaths 1, and that end's `return` holding within the bound. Mechanism: the dialler starts an attempt only while the leg is dead (`io_owner.rs:1885`), and the engine's live-again level goes out on the next report tick (`net/tasks/report.rs:129-135`); if the old connection recovers before the next attempt starts and no attempt has landed, the end stays on generation 0. Seen on the VM in session B: O1v S s399 (leg back at +0.077 s, gen 0 at both ends, complete), and O2s, where the client's old leg recovered before the swap in 3 of 6 rows (+0.073, +0.237, +0.63 s); those rows swapped only because the attempt started at the death had its 1 s retransmit land at +0.93 s. Under the onset jitter that retransmit can fall before the restore and be lost, so revival becomes common at O2s (Fable's estimate from the round-3 draws: at least one S row more often than not). The sim never shows it (all 60 O2s onset runs swap). Scorer test: session B's O2s S s557 r3 with the swap removed from both ends' `[RJ]` lines reads VALID PASS, via revival at both ends, on S and on S′ (it read REFUTED on `swap` under round 3). D stays 12 s. In the sim at fixed D = 12 the client still died in every phase (`vm2_sweep_o2s_onset`, 6.7), down to a verdict 23 ms after the restore, because the first post-restore arrival takes longer than that; the VM's timing is not the sim's (6.4), so the rule covers the case the sim does not show.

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

No D satisfies both, so the fallback applies. **D stays 12 s**, and the client keeps its largest margin (4.1 s on the VM). **The server may die once (`deaths ≤ 1`).** A server that dies must come back: a **per-end return rule for the server end at this cell**, witnessed by its own `[RJ]` death, reads its return as the first server `[DIAG]` at or after the restore that shows `np_act` at its pre-outage value, within the bound plus the server's 2 s cadence (the O1s c2s reading, applied to that end only; the cell's other readings are unchanged). Its dead window can be shorter than two 2 s `[DIAG]` lines, so the ordinary `np_act` series would read UNKNOWN; the scorer test uses session B's real row S-s2c s574 r2 (server death at t_e − 0.126 s, back at t_e + 0.93 s), which must read VALID with `return` HOLDS. Everything else is unchanged: the client dies exactly once and swaps, and the server swaps.

### 6.5 The fixes' own gauges

**Rejoin fix (`RJFIX`).** Per outage stage and per scored seat (S and S′, both carry the fix), over that seat's valid rows: `cands ≥ 2` on leg 0 at either end, **counted only when the first `[RJ]` line showing it is at or after the restore**, on at least one row; else the stage reads GUARD-BLIND for the fix. Each row prints the time (`cands2_at=`). The restore condition is there because a second candidate during the blackout is not the race the fix is for: in session B the server took Incomings during an s2c blackout (S-s2c s742: incomings 1 at 30.0 s, 2 at 32.0 s, 3 at 33.1 s), and those show arrivals, not two candidates held across the restore. `RJFIX` is a reported witness line, not a clause and not part of the stage label: the fix acts only when a stale Incoming arrives while a candidate is pending, which cannot be forced. `displaced` (the bound binding) is reported, predicted 0. 

Expected: LIVE possible at O2, O1v and O1s s2c; GUARD-BLIND expected at O1s c2s (on the usual route no attempt exists: the old connection revives on a PTO rung; when the client does die after the restore, Amendment 1, it dials once and a second candidate is possible but not expected) and likely at O2s (the first attempt is the one that succeeds, NOTES item 1). A stage with the fix GUARD-BLIND still reads its clauses; a late return is caught by `return` either way. **If `RJFIX` reads GUARD-BLIND at every stage, the VM did not test the candidate fix**: the session then shows the fixed engine returning in the bound, not that the fix removed the race, and the label says so.

**Store-cap fix (`CAPFIX`).** Per outage stage: LIVE only if at least one B row where the client dies at N = 1 (O1s s2c, O1v) reads `fs_over > 0` while every S and S′ row of the stage reads 0; else GUARD-BLIND (printed per seat). Each row also reports the client's store cap on the last `[DIAG]` line before and the first after its death verdict (B is expected to jump to 128, S and S′ to hold).

No arm lacks both fixes except B, which also lacks rejoin; the guard cannot separate the candidate-set fix from the rest of rejoin on the VM beyond these two witnesses.

### 6.6 `fs_over`: a stop on the scored seats' rows, a registered reading on B

- **Prediction:** `fs_over = 0` on every S′ and S row of every stage, the N = 1 rows (O1s s2c, O1v) included, because the cap holds its last value when no path is live.
- **Stop (kept):** `fs_over > 0` on any row of a scored seat (S or S′) withholds HOLDS (NOT SHOWN) from that seat's label at that stage, as R1 §6.
- **B rows:** reported per row and per stage (`FSOVER-REPORT`), never a stop. Expected on B: `fs_over > 0` on the rows where the client dies at N = 1 (O1s s2c, O1v), as in session B (B s191: 68 → 128 = fs_over 59 + bypass 1); 0 elsewhere.

### 6.7 Other readings and predictions

- **Return (O2, O1s, O1v) and dwell (O2s):** the clauses and bounds of R1 §5 are unchanged, except at O1s c2s (Amendment 1, section 11: server H + T_back_bound; a client that died after the restore read from its own death). The bound is `T_back_bound = T_a + 2 RTT_0 + 0.5 s` (2.52 s at c8 and at c2), plus the end's sampling interval (client 0.2 s, server 2 s). With the displacement fixed, every S′ return lands at the first attempt after the restore.
  - **Sim basis** (seed 301, all runs complete, leg 1 untouched at N = 2):
    - O2 over the onset (D = 40): client back 373 to 1 123 ms after t_e, server 138 to 2 854 ms (bound 4.52 s); deaths 1 and gen 1 at both ends.
    - O2s at the registered D = 12 over the onset (`vm2_sweep_o2s_onset`: seed 301 at onsets 20.00-21.95 s in 0.05 s steps, seed 302 in 0.10 s steps, 60 runs, `scratchpad/vm2sweep/sweep-o2s-onset.txt`): all complete; both ends die once and swap (gen 1) in every run; leg 1 untouched. The client's verdict ranges from 1 927 ms before the restore to 23 ms after it; client back 73-1 173 ms after t_e, client dwell 0.25-2.25 s; server back 42-2 899 ms (bound 4.52 s), server dwell 4.33-8.00 s, inside the window [H − 2 ticks, H + 3 T_rep + 2 RTT_0] = [2.0, 12.02] s with 2.3 s to the lower edge and 4.0 s to the upper.
    - O1v was swept over D (`vm2_sweep_o1v_duration`, D 25 to 27 s), not over the onset at D = 27. Both death verdicts sit on 2 s ticks, so shifting D by up to 2 s visits the same restore-to-grid phases as shifting the onset; argued from the tick mechanism (the O2s onset sweep above reads the same phase spread as the O2s D sweep did), not re-measured at fixed D.
    - O1v: client back 312 to 1 062 ms, server 57 to 2 786 ms; deaths 1 and gen 1 at both ends.
  - **O1v's margin to the server's 30 s idle close:** R1's 2.96 s was the best phase (first c2s arrival 46 ms after t_e). At the worst phase the first arrival lands up to about 1.06 s after t_e, which leaves about 1.9 s. On the VM in session B, S completed 6 of 6 rows even where the swap came at t_b + 29.93 to 29.95 s (NOTES item 3). The swap carries the session, so the idle close of the old generation does not end it.
  - **Risk:** the longest sim server return (2.85 s) is inside the bound only through the server's 2 s sampling allowance. A VM row that adds a lost Initial (PTO 1 s) to an unlucky phase can reach the bound, and catching that is what the clause is for.
- **BASE-DEATH stays a reading.** On the VM, B survived the 27 s outage in session B (3 of 3 complete: client transmission resumed at 47.4 / 47.9 / 49.7 s against a server idle close at 50.06 s, margins 2.7 / 2.2 / 0.4 s; NOTES item 3). So "B dies at O1v" is not a VM fact and is never a clause, void or verdict input. 
- **T-send's echo at the outage stages (reported):** `TSEND-ECHO` per stage, the S′ rows carry the token and the S and B rows none.
- **`cands` and `displaced`** are parsed from `[RJ]` (absent on B, never read as 0 there) and printed in each row's trace.

## 7. Clauses unchanged

R1 §5's clauses and §6's witnesses apply on every valid row of a scored seat (S and S′), with the changes above: `complete`, `return`, `dwell`, `swap` (swap or revival at O1v, O2s and the O1s s2c client: 6.3, 6.3b), `deaths` (O2s as 6.3b, O1s s2c as 6.4), `return` (the O1s s2c server end as 6.4), `leg1`, `repair` + `repair_rx`, `bytes`, `refused`; `cap` stays a reported reading (R1 §10b). Void rules and their cap of 2 replaced slots per stage as R1 §4.

## 8. Labels and the merge rule

- **REJOINFINAL** (the rejoin and flip decision) over stage T and **S's** labels at O2, O2s, O1s, O1v: REFUTED if any is, else UNKNOWN for an unknown label, else NOT SHOWN / GUARD-BLIND, else HOLDS (R1 §2).
- **TSENDFINAL** over stage R (section 4) and **S′'s** outage labels: an S′ outage stage REFUTED makes it REFUTED. S′ against S is reported per stage (the pair report).
- **The owner's merge rule (quoted, 2026-12-05, R1 §10a):** "Merge unless refuted": merge unless any clause reads REFUTED, provided the four promotion lines hold; NOT SHOWN, UNKNOWN, GUARD-BLIND and a CPU-only NOT-IDENTICAL within 12 % do not block, and are recorded as open items.
- **The four promotion lines (the owner's lines of 2026-12-04), against BL, the old main machine, read per candidate:**
  - L1 CPU: stage R median client CPU per GB ≤ 1.12 × BL's;
  - L2 Realtime throughput: stage R median goodput ≥ 0.95 × BL's;
  - L3 every run finishing: every valid row of the candidate's seat completes (R rows, the outage `complete` clause; stage T's S′ transfers for both, since T runs on S′);
  - L4 no collapse: no valid stage R row below 0.5 × BL's median goodput.
  Read on S for rejoin and on S′ for T-send (S′/S printed beside). A line that cannot be read is UNKNOWN.
- **`MERGE-RULE`:**
  - rejoin = NO-MERGE if REJOINFINAL is REFUTED or an S line fails; MERGE if nothing is REFUTED and all S lines hold; ASK on an UNKNOWN in that set.
  - tsend = MERGE iff rejoin is MERGE, TSENDFINAL is not REFUTED, stage R HOLDS and all S′ lines hold; NO-MERGE if TSENDFINAL or R is REFUTED or an S′ line fails; else ASK.
  - **Stage T runs on B and S′ only.** Where stage T is the only REFUTED input to REJOINFINAL, or the only failing part of L3 on S, rejoin reads **ASK**, not NO-MERGE: a T-send-only failure there cannot be told from a rejoin one.
  - So a clause that fails only on S′ elsewhere blocks T-send and leaves rejoin (`rejoin-fix2`) to merge on S's evidence.

## 9. Not in this session (owed, named)

- **Stage E** (ρ < 1 intake bound) does not run. Its scorer gap is owed if it ever runs again: E was never in `FAMILY_STAGES`, and goodput is unreadable on its DNF-by-design rows.
- §7.8's reported stages **F** (frames), **H** (headroom), **A identity** (Auto c2, S against S′) and **ρ < 1** for T-send.
- The O2 legacy (SG) arm (section 3).
- **Engine note, not changed here:** at the candidate bound the oldest candidate gives way. Evicting a never-heard candidate (one whose handshake has made no progress) before the oldest would keep a real attempt that is older than a stale close; that is an engine change and is left for a later batch.
- Ledger items from R1 §10b (T3's vacuous cap assertion, `cap_series` mixing ends, the store-cap anchor on paced app-limited rows) stay open.

## 10. Harness, launch and pins

- **Files** (`tools/l1` on `rejoin-fix3`; round-2 commit `7e6fae2e`, round 3 (S scored at full n, two labels per stage) `83c5fb73` and `9a796f64`, O2s onset sweep `bca737f0`; session-B fixture rows for the O1s s2c server-return test in `tools/l1/fixtures/rejoin/`): `plan_rejoin.py` (session `rejoin-3`, three seats, stage R, jitter, budget), `s_rejoin.py` (the clause changes, `RJFIX`, `FSOVER-REPORT`, `TSEND-ECHO`, `final` with `TSENDFINAL`, `PROMOTION`, `PROMOTION-M`, `M-REFUTED`, `RJFIX`/`CAPFIX` summaries and `MERGE-RULE`), new `s_rejoin_r.py` (stage R), `stub_rows_rejoin.py`, `loopdiag_rejoin.sh`, the PRJ paths of `loopdiag_battery.sh` and `loopdiag_run_all.sh`, tests (`test_plan_rejoin.py`, `test_s_rejoin.py`, new `test_s_rejoin_r.py`, the `rejoin-3/*` cases of `test_stubrun.py`, `test_hermetic_env.py`), `harness_paths.py`. Commits `d0148c89`, `ec336cab`, `394c8d7e`, `f11c76a4`; the sim sweeps (`#[ignore]` tests `vm2_sweep_*` in `raptorpath/tests/sim_rejoin.rs`, test code only) `e584906e`, raw output `scratchpad/vm2sweep/sweep.txt`. Stub path: the 46 `rejoin-3/*` cases of `test_stubrun.py` pass in Docker (`STUBRUN_FULL=1`).
- **VM seats (built, each in a clean target dir under `~/rj3seats`, installed as prebuilt seats from `~/rj3seats/bins/<B|M|S>-raptorpath`):** B `accbe909` → `c83829e6a836164e154cf5562932e5a77bd20046aa3ef7282f35d089b024ffda` (reproduces R1b's); M (S) `a151e9a8` → `648c900d99dd6eec608067808a1ea6b2d214beba4dcf66bd986fffc5ec11fc02`; S (S′) `ae4ec93d` → `4d7bfbed689f57a250b09471a2122ffdceb009aa0f4971431283cfe13d5e7dc5`. The rehearsal records them in `BINSHA.txt`; a mismatch is `ABORT-SEAT` / `ABORT-BUILD`.
- **Launch sequence (VM worker):** (1) check the three files' sha256 against the values above; (2) rehearsal `LD_PLAN=rejoin-3 LD_REHEARSE=1 LD_BIN_PREBUILT_{B,M,S}=~/rj3seats/bins/{B,M,S}-raptorpath LD_BIN_SHA_{B,M,S}=<the shas above> LD_HARD=$(( $(date +%s) + 8400 ))`: records `BINSHA.txt`, `AMENDMENT-REJOIN.txt` (the draws) and `REALTC-PASS`, smokes every (stage, arm); (3) session `LD_PLAN=rejoin-3 LD_REHEARSAL_RUN=<rehearsal dir> LD_BIN_PREBUILT_{B,M,S}=<same files> LD_BIN_SHA_{B,M,S}=<BINSHA.txt> LD_HARD=$(( $(date +%s) + 17400 ))`. No `RWM_*` env on any launch.
- **Pins to fill at the rehearsal:** the tools-manifest hash and the realised draws (the three VM shas are given above). Nothing else changes after the freeze.

## 11. Amendment 1 (2026-12-07, tag `rejoin-guard2-frozen-a1`): the O1s c2s return

**Cause.** The rehearsal `rj3r` failed at the O1s smoke: S′-c2s s715 (onset 20.54, D = 8.03 s measured) read the server back 7.32 s after the restore against 2.52 + 2.00 s, and a client death where the clause wanted none. Fable's diagnosis: `scratchpad/rvrj3r/NOTES.txt`. Nothing in the rejoin path was late: the client's dial took 31 ms. The 2.52 s bound priced a dial, but at this cell no dial happens on the usual route. The old connection comes back on the first rung of quinn's PTO ladder after the restore (PTO = (srtt + max(4 rttvar, 1 ms) + max_ack_delay) · 2^k after the last ack-eliciting packet, quinn-proto 0.11.14 `connection/mod.rs:1806-1842`), and that rung lands in time only if the time F to fill the quinn window exceeds about D − 127 p0 = 2.05 to 3.1 s. In session B, F was 3.99 to 4.78 s and the rung landed at +1.4 to +2.0 s. In this row F was 1.66 to 1.91 s (the store cap had stepped 49 → 194 just before the onset), rung 7 fell before the restore, and the next one was due at +4.6 to +5.9 s. The client learnt of the server's death only through its own H of heartbeat silence (a dead leg sends no heartbeat), died at +5.31 s and dialled. M in the same group, at the same onset, came back by revival at +2.11 s and passed. Neither the jitter nor T-send is shown as the cause; exposure is estimated at about 1 row in 33, about 30 % for some row of a 12-row stage. No D fixes it: the rungs double, so the band of F that returns inside 2.52 s is narrow and moves with p0.

**Change (docs and `tools/l1` only; no engine, arm, cell, draw or pin change; no scored row has run).**
- `return`, server, at O1s c2s: back within **H + T_back_bound = 8.52 s** of the restore, plus its 2 s sampling, by revival or by a client swap. One bound, no branch on the route. The liveness design gives it: the server's verdict lands in (o + H, o + H + TICK]; its last heartbeat is one tick earlier; so the client's verdict lands in (t_e + 2 s, t_e + 6 s] at D = 8, and then one dial follows.
- `return`, client: an end that died **after** the restore is read from its own death verdict (back within T_back_bound plus sampling of it), not from the first `[DIAG]` after the restore. As built, the `free` read took a line that precedes the death and passed vacuously (`s_rejoin.py` `_end_view`).
- `deaths`: the server exactly 1 (unchanged); the client at most 1, and only later than t_e + 2 s (earlier means it died while the server's heartbeats still reached it: REFUTED).
- `swap`: a client that died must swap (gen ≥ 1, swaps ≥ 1) or revive; `plan_rejoin.swap_ends("o1s", "c2s")` now names the client, asked only if it died. Each row reports `route=revival|client-swap`; a `ROUTE` line per seat counts them.
- Registration 1's row for this cell (R1 §5: the client has deaths 0 and no `[RJ]` line; the return is the first server `[DIAG]` within 2.52 s plus sampling) is superseded here for this session.
- **Tripwire (reported):** more than half of a seat's valid O1s c2s rows by client swap reads `ASK` and sends that seat's merge decision to the owner (M for rejoin, S′ for T-send).
- **Tests:** `test_s_rejoin.py` scores the rehearsal's real rows S′-c2s and M-c2s s715 (`tools/l1/fixtures/rejoin/r3r_*`): both VALID PASS, S′ by client swap and M by revival. With the H term removed, S′ fails `return`; a client death before t_e + 2 s fails `deaths`. The stub knob `c2sdial` (and `c2searly`) covers both routes.

**Risk, accepted.** The cell no longer separates a 2.5 s return from an 8.5 s one, so a build that broke the old connection's revival would pass by the client-swap route. The per-seat route report and its tripwire cover that: in the rows so far, 11 of 12 came back by revival. Little is lost on the rejoin side: `RJFIX` is GUARD-BLIND at this cell by registration, so the old bound never tested the dialler here.

**For the owner, separate from this amendment (Fable, NOTES section 6).** At N = 1 an 8 s one-way c2s outage can leave the leg down about 5.3 s after the restore. The server cannot dial, its death is not signalled, and quinn's PTO backoff is the only faster route. One 29.5 ms owner gap was followed by a fourfold btlbw and store cap (49 → 194) that held through the outage.

**Rehearsal.** Re-run in full: this one ended `FAILED` at O1s, O1v was never smoked, and the tools manifest changes, so the tools tests re-run too.
