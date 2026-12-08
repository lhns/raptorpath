# Leg-rejoin VM guard, registration 3: O1v alone on the unchanged rejoin build, under the owner's lines

Status: **FROZEN** at tag `rejoin-guard3-frozen`, 2026-12-08, after one review round and the coordinator's decisions on the open points (section 10). No row has run. From here only the pins of section 9 are filled. Session token `rejoin-4`.

This registration re-runs ONE stage of registration 2 (`docs/derivations/rejoin-vm-guard-registration-2.md`, tag `rejoin-guard2-frozen-a1`, commit `1e53fcf4`; "R2 §n" below) on the same binary, under the scoring lines the owner set on 2026-12-08. Everything R2 says and this file does not change stays as registered there: the blackout injector, the void rules and their cap, the cell, the pacing, the onset jitter, the seat identity checks. One change is under test (`CLAUDE.md`, "One change per VM session"): rejoin (`rejoin-fix2`), against main.

## 1. Why

Session rj3 (R2 + Amendment 1) read every stage HOLDS on seat M except O1v: `REJOINSTAGE stage=o1v arm=M REFUTED -- M s534 r2: return` (M's np_act back 3.67 s after the restore against 2.52 + 0.30 s; the logged recovery is +3.203 s). Diagnosis (Fable, `scratchpad/rvrj3/NOTES.txt`): one rejoin handshake took 2.96 s where clean ones take 0.03-0.05 s. It ran on quinn's cold-start timers (initial_rtt 333 ms, so the handshake PTO is 1 s, then 2 s) and its seed's netem pattern drops skbs 8 and 14-17 right after the restore (section 4); that the handshake met those drops is not shown. The fix acted (`RJFIX` LIVE at all four stages, `displaced_sum` 0), no attempt was lost and none displaced, and the session-B signature (an attempt started after the restore ended Lost, and the next one swapped 2 s later) is absent. It is not a rejoin defect. Whether a 3 s return under double handshake loss is acceptable was the owner's call; the owner's lines below make it.

## 2. The owner's lines (2026-12-08, quoted)

- "HARD, per run: the session finishes; at most one death per end; no reconnect attempt lost or displaced after the outage ends."
- "RETURN TIME, per stage: the median within the existing 2.52 s bound, read from the logged recovery stamp (the [RJ] gen-1 / path-recovered stamp), not the sampled np_act gauge (which lags 0.37-0.68 s). Single returns of about 3 s are accepted until the faster-handshake change lands."

## 3. Build, seats, carry-over

| name | harness seat | commit | VM seat sha256 (prebuilt) | role |
|---|---|---|---|---|
| **M** | `M` | `a151e9a8` (`rejoin-fix2`) | `648c900d99dd6eec608067808a1ea6b2d214beba4dcf66bd986fffc5ec11fc02` (`~/rj3seats/bins/M-raptorpath`) | **scored** |
| **B** | `B` | main (`12c2f850`; engine of `accbe909`) | `c83829e6a836164e154cf5562932e5a77bd20046aa3ef7282f35d089b024ffda` (`~/rj3seats/bins/B-raptorpath`) | reported (BASE-DEATH) |

- **The branch that merges is `rejoin-reg3`** = `rejoin-main` (`4634a918`, rejoin-fix2 + main) + this registration's docs and `tools/l1`. `tools/l1` was taken from `1e53fcf4` (the only `tools` changes on that branch since `a151e9a8`; main has none there), except `lib.sh`'s `RWM_RATE_TSEND` forward entry: T-send's knob, which this engine does not read, so its forwarding audit fails on it. `docs/derivations/rejoin-vm-guard-registration-2.md` came with it. The T-send engine commits of `rejoin-fix3` do not come along: `git diff a151e9a8 rejoin-reg3 -- raptorpath raptorpath-math raptorpath-core raptorpath-wasm Cargo.lock` is empty. The other build inputs too: `git diff a151e9a8 rejoin-reg3 -- . ':!docs' ':!tools' ':!.github' ':!CLAUDE.md'` is empty. So the seat sha above is this branch's binary; nothing is rebuilt.
- **B = main:** `git diff accbe909 12c2f850 -- . ':!docs' ':!tools' ':!.github' ':!CLAUDE.md'` is empty, so main's binary is the B seat of rj3.
- **The other stages carry over from rj3 by the identical seat sha.** Stage T, O2, O2s and O1s read HOLDS on M in rj3 (`rjres/rj3/score.txt`), and the promotion lines read on M: L1 HOLDS (client CPU per GB M/BL 0.9105, bound 1.12), L2 HOLDS (Realtime goodput M/BL 0.9643, bound 0.95), L3 HOLDS, L4 HOLDS (0 rows below 0.5 × BL). The binary under test is byte-identical, and the owner's lines change only O1v's return reading (the other stages' return clauses held under R2's stricter per-row reading), so they are not re-run (precedent: R2 §2 carried sessions A and E). Stage T ran on seat S′ in rj3 (R2 §5: S and S′ share the handshake and the wire version, so T on S′ stands for both).
- **T-send is out.** It is its own question (stage R refuted in rj3) and is not on this branch.

## 4. The netem restart: the c2s loss pattern after the restore is fixed by the seed

**Mechanism (shown).** The c2s qdisc on `cli0` is `loss gemodel p 1.3% r 50% 1-h 100% 1-k 0% ... seed <row seed>`, and the restore is a `tc qdisc change` that carries the same seed. Linux sch_netem's `netem_change` re-seeds its PRNG and resets the Gilbert-Elliott state to GOOD, so the drop pattern by skb index after every change, the restore included, is a fixed function of the seed. The VM shows it, engine-free (coordinator 2026-12-08, `scratchpad/rj/nt_out.txt`): for seeds 534, 859 and 366 the skbs dropped after the restore are exactly the model's indices, counted from the first skb after the change. The model is `tools/l1/netem_ge.py` (Fable's, `rvrj3/netem_ge.py`); `test_netem_ge.py` pins it to those three VM lists (23, 17 and 19 indices) and to `lib.sh`'s c2 parameters. Seed 534 drops skbs 8 and 14-17 right after the restore; that s534's handshake packets were among them is **not shown**. NOTES (2, INFERRED) finds that the indices do not fit the first second, that about 1 s of the 2.96 s is unattributed, and that session B's slow O2 rows on seeds 872 and 399 have no modelled early drop. Seed 859 drops nothing early; seed 366 drops skbs 4 and 14.

**Registered in advance (reported, never a clause, a void or a verdict input).** Each drawn seed's drop indices among the first 60 skbs after the restore are part of the draw text (`netem_after_restore[60]=`, so they are in the draw sha). Each M row reports `burst=` (the indices within the first **K = 20** skbs) beside `hs=` (its handshake time: the client's logged recovery minus the later of the restore and the swapping attempt's start). Basis for K: the handshake's client datagrams (5.5-12 kB observed, at most about 10 skbs of 1.2 kB) plus up to about 10 other skbs ahead of them (ARP, the neighbour-queue flush, old-connection probes). The value was set after seeing s534 (its burst ends at 17; Fable's post-hoc window was 17). It only labels rows, so it cannot move a verdict, and the full 60-skb list lets any window be read. Which skb the handshake actually meets is not knowable from the seed alone, so the row shows the predicted class next to the observed `hs`. **No seed is dropped or redrawn**: the draws are the fresh ones of section 5.

| group | seed | arms (run order) | onset (s) | drops in skbs 1-60 after the restore | in K = 20 |
|---|---|---|---|---|---|
| 0 | 997 | M, B | 20.01 | 25 | none |
| 1 | 214 | M, B | 21.62 | none | none |
| 2 | 950 | M, B | 21.39 | 42-44, 53, 57-59 | none |
| 3 | 415 | M, B | 20.35 | 55 | none |
| 4 | 476 | M, B | 21.70 | 20, 21, 34, 35 | 20 |
| 5 | 234 | M, B | 20.87 | none | none |
| 6 | 193 | M | 20.04 | 42 | none |
| 7 | 817 | M | 20.95 | 40, 41 | none |
| 8 | 581 | M | 20.10 | none | none |
| 9 | 215 | M | 21.08 | 12 | 12 |
| 10 | 774 | M | 20.43 | none | none |
| 11 | 197 | M | 21.12 | 7 | 7 |

`REJOIN-DRAW o1v sha256=18936cce6f13e6fe8cd31a16f2d3cac168378a284697899c660b116f429b36e7` (`RJ_SESSION=rejoin-4 python3 tools/l1/plan_rejoin.py draw o1v`; slots there).

## 5. Stage O1v

- **Cell (R2 §6.1, unchanged):** c2-100 single leg, hint `auto`, ρ = 1, pacing 6 Mbit/s, 90 s of data; blackout of leg 0 client-to-server, D = 27 s fixed, onset 20 s + U[0, 2) per group (R2 §6.2: every arm of a group shares the onset and the netem seed).
- **n:** **12 M rows (scored)**, 6 B rows (groups 0-5, reported). At least **10 valid M rows**, else NOT SHOWN. Void rules and the cap of 2 replaced slots as R2 §7 / R1 §4.
- **Fresh draws:** `DRAW_SEED = 20261208` and `ORDER_SEED = 8082`, set by rule before any pattern was computed: R2's values with the date and its day digit advanced. Never re-rolled.

### 5.1 Per run, HARD (any valid M row failing one: O1v REFUTED)

- `complete`: as R2 (summary, no dnf, rc 0).
- `deaths`: at most 1 death on leg 0 at each end (the final `[RJ]` count).
- `lost`: no reconnect attempt lost or displaced after the restore. The client dials on its attempt grid: attempt k starts at its death verdict t_d + (k − 1) T_a, and starting k releases k − 1 (rj3 s534: death at −13.756 s, attempt 8 at +0.244 s). Before the restore no attempt can be established, so nothing moves the grid. With t_e the restore (the injector's `[BLACKOUT] off` `wall_after`):

      A_r  = max( floor((t_e − t_d) / T_a) + 1 , attempts on the last client [RJ] line at or before t_e )     (attempts started by the restore; 0 if the client did not die before t_e)
      lost holds  ⇔  A_end − A_r ≤ 1   and   displaced(end) − displaced(t_e) = 0 at both ends

  A_end is the client's final `attempts`. At most one attempt may start after the restore: the one that swaps. An attempt pending at the restore (its Initial lost in the blackout) that is released at the next grid tick is not counted. It was not lost after the outage ended, and counting abandonments instead would refute rj3's s534 (attempt 7, released at +0.244 s). A row where a post-restore attempt was abandoned and another one swapped has A_end − A_r = 2: session B's displacement. **This reading is literal:** a post-restore attempt lost to netem loss alone (its Initial and its 1 s retransmit both dropped, so it is released at the next tick) also reads REFUTED. The owner's line names no cause, so the netem pattern can move a verdict through `lost` (section 10). In a revival row, an attempt dialled after the restore and then released by the revival counts as that one allowed attempt. `displaced` is read where the build prints it (M does). A build without it, such as session B's, reads "unread", never 0. The `[RJ]` print lags its event by up to one print interval, so the grid is primary and the print a cross-check (the larger is used). The real start of attempt k lags its grid tick by the owner's wake latency. **`lost` reads UNKNOWN, not PASS,** in three cases:
- the restore falls less than **ε = 0.1 s** after a grid tick (phase < ε) and the verdict would differ with A_r − 1;
- `displaced` is unread at an end;
- the client died and printed no `[RJ]` line.

`deaths` reads UNKNOWN for an end with no `[RJ]` line. In rj3, s662 (phase 0.071 s) and s859 (0.157 s) were near the tick, and both pass either way.

- `return` (per row): the row's logged return r_i (section 5.2) is at most **4.5 s**. This is **the coordinator's reading** (2026-12-08) of the owner's "single returns of about 3 s are accepted": s534's 3.2 s plus one more handshake loss round. A row over 4.5 s refutes. A row with no recovery stamp, or with one before the restore, reads UNKNOWN (and so withholds HOLDS).

### 5.2 Per stage, RETURN TIME

      r_i = max( t_rec,c,i , t_rec,s,i ) − t_e,i          (t_rec = that end's first `path recovered` engine log line after the onset; no recovery line: r_i = ∞)
      O1v return holds  ⇔  median over the valid M rows of r_i  ≤  T_back_bound = T_a + 2 RTT_leg + 0.5 s = 2.52 s

A recovery stamp before the restore cannot happen at a c2s outage (neither end hears the other). If one appears, the row is an anomaly and withholds HOLDS; it is never a fast return. The bound is R1's/R2's, unchanged (c2: RTT_leg 10 ms). The stamp is the engine's own line at the moment the leg is marked active, by swap or by revival. It has no sampling term, so no sampling allowance is added. The client's line follows the server's by 5-9 ms on every replayed row. Rows above the bound are reported (`RETURN-MEDIAN ... over=`), as are the maximum and the unread count. Single rows between 2.52 s and the 4.5 s per-row cap of section 5.1 are accepted.

### 5.3 Reported, not deciding

R2's per-row np_act return (`return_np`, per end), `swap` (or revival) and `refused` are computed and printed (`REJOINREPORTED`). `RJFIX-M`, `CAPFIX`, `FSOVER-REPORT`, `REJOINBASE` (BASE-DEATH on B) and the per-row `burst=`, `hs=`, `ret[...]` and `attempts[...]` are printed too.

**Kept from R2 §6.6:** `fs_over > 0` on an M row withholds HOLDS (NOT SHOWN). It is the store-cap fix's registered prediction for this binary, not a rejoin line.

### 5.4 Predictions

From rj3 and its two rehearsals (33 attempts started after a restore on M and S′: 24 under 0.15 s, 2 in 0.5-0.63 s, 5 near 1.05 s, 1 at 1.42 s, 1 at 2.96 s) and rj3's six M rows (logged returns 0.753, 0.827, 1.292, 1.591, 1.705, 3.203 s; median 1.44 s): every M row completes; `lost` holds on every row (A_end − A_r ≤ 1, `displaced` 0); the median return falls in 0.8-1.8 s. Rows with a drop inside K (seeds 476, 215, 197) are the likeliest to show `hs` ≥ 1 s. B completes on some rows and dies on others (rj3: 2 of 3 completed).

## 6. The replay (blocking; `tools/l1/test_s_rejoin_reg3.py`, run by CI)

The rejoin-4 scorer on real rows, scrubbed to the lines it reads (`tools/l1/fixtures/rejoin/{rj3,sB}_o1v_*`; onset and duration read from each row's own `[BLACKOUT] start` stamp; session B's candidate rows scored on arm M):

| rows | lost | logged return r_i (s) | row verdict | stage |
|---|---|---|---|---|
| rj3 M s859, s534, s662, s744, s790, s694 | after-restore attempts ≤ 1, displaced 0 | 0.753, **3.203**, 0.827, 1.705, 1.591, 1.292 | PASS ×6 (s534: `return` 3.203 ≤ 4.5 s holds; its np_act `return_np` FAILs, reported only; with the cap set to 3.0 s the row refutes `return`) | **HOLDS**, median 1.442 s |
| session B s191, s875, s665, s710 (displacement) | **2 after the restore**, displaced unread | 2.928, 2.943, 2.948, 2.930 | **REFUTED on `lost` alone** | **REFUTED** (with s390, s399) |
| session B s390, s399 (controls) | 1 and 0 after the restore; displaced unread | 1.017, 0.077 (revival) | `lost` does not fail; it reads UNKNOWN because that build prints no `displaced` | |

The test also checks the following:
- The scrubbed fixtures score as rj3 did under R2 (s534 REFUTED on `return`, the rest PASS).
- Six rows at the registered minimum of 10 read NOT SHOWN.
- Every return set to 3.0 s refutes on the median.
- An UNKNOWN hard clause on any valid row withholds HOLDS.
- A row whose server `[RJ]` lines are stripped never passes `deaths` silently.
- The `fs_over` stop is kept.
- Four rows of six without a recovery stamp refute on the median (∞).
- A ledger row scored under another session's design is ABORT-SCORE.
- `burst` on s534 is 8, 14-17 and `hs` is 2.959 s.
- `final` gives MERGE / NO-MERGE / ASK.

## 7. Labels and the merge rule

- `REJOINFINAL` = M's O1v label, the first that applies:
  1. REFUTED: a valid M row fails a hard clause.
  2. GUARD-BLIND: a hard clause is UNKNOWN on so many rows that fewer than 10 read it.
  3. NOT SHOWN: below 10 valid rows, **any** valid M row with a hard clause UNKNOWN or a recovery stamp before the restore (HARD per run), or the `fs_over` stop.
  4. REFUTED: the median exceeds the bound.
  5. Else HOLDS.
- **Merge rule:** `rejoin-reg3` merges to main if O1v HOLDS under these lines **and** the promotion lines L1-L4 on M still hold. They held in rj3 on the same binary (section 3), and the session prints them as carried. `MERGE-RULE rejoin=MERGE` iff HOLDS, `NO-MERGE` iff REFUTED, else `ASK`.

## 8. Harness

`tools/l1` (`rejoin-reg3`): `plan_rejoin.py` gains session `rejoin-4`, selected by `RJ_SESSION=rejoin-4`:
- `activate()` sets seats B and M, the O1v groups, n and the minimum, the draw seeds, `OWNER_LINES`, the budget and the offsets.
- Unset, the module is rejoin-3 unchanged: its draw sha `a1906380` and every rejoin-3 test still hold.
- `session-name` is new, and a token that is not the active session refuses to price.
- `netem_early` feeds the draw text.

Other files:
- `s_rejoin.py`: `_owner_lines` (the `deaths` and `lost` clauses, `ret`, `burst`, `hs`), `return_median`, the median in `stage_label`, `final_owner`, the rows' `session` (a mismatch is ABORT-SCORE), and the reported clauses.
- `netem_ge.py`: new.
- `loopdiag_run_all.sh`: accepts `rejoin-4` and exports `RJ_SESSION`.
- `loopdiag_rejoin.sh`: hands it to every battery and refuses a launch whose `LD_PLAN` is not the active session. The lead seat is the last session seat (S in rejoin-3, M here).
- `hermetic.py`: scrubs `RJ_SESSION`, so the tools tests run the default.
- Tests: `test_s_rejoin_reg3.py`, `test_netem_ge.py`, and the stub-run cases `rejoin-4/rehearse`, `rejoin-4/full` and `rejoin-4/died` (`test_stubrun.py`, `harness_paths.py`).

## 9. Budget and launch

From `RJ_SESSION=rejoin-4 python3 tools/l1/plan_rejoin.py budget-report rejoin-4`. Row prices as R2: an M row is 134 s (90 s of data + 27 s outage slip + 15 + 2). A B row is priced at its 215 s timeout in the worst case. Measured in rj3: 92.5 s per O1v row (15 rows in 1 388 s).

| piece | rows | typical (s) | worst (s) |
|---|---|---|---|
| installs | | 260 | 260 |
| O1v: M 12, B 6 | 18 | 2 412 | 2 898 |
| replacements (R2's allowance) | | 600 | 600 |
| **session** | 18 | **3 272 (0.91 h)** | **3 758 (1.04 h)**; `LD_HARD` = launch + **5 400 s** (worst + 1 200, rounded up to 600); at the measured 92.5 s per row about 2 500 s |
| **rehearsal**: installs 260, tools tests 3 300 (rj3r2 measured 2 749 s on this harness × 1.2), real-tc check 60, one smoke row per arm (M 134, B 215) | 2 | | **3 969**; `LD_HARD` = launch + **5 400 s** |

Both are well under the 5 h cap. The O1v stage is reachable: 5 140 s left at its start against `min_stage` 3 498. "Re-scoring stored rehearsal runs where possible": the replay of section 6 re-scores rj3's stored O1v rows with this scorer inside the rehearsal's tools tests, on the VM. The rehearsal's own smoke is one M row and one B row, and its M row must read every hard clause HOLDS (the median is a stage reading, not a smoke check).

**Launch (VM worker):**
1. Check the two seat files' sha256 against section 3.
2. Rehearsal: `LD_PLAN=rejoin-4 LD_REHEARSE=1 LD_BIN_PREBUILT_B=~/rj3seats/bins/B-raptorpath LD_BIN_PREBUILT_M=~/rj3seats/bins/M-raptorpath LD_BIN_SHA_B=c83829e6… LD_BIN_SHA_M=648c900d… LD_HARD=$(( $(date +%s) + 5400 ))`. It records `BINSHA.txt` and `AMENDMENT-REJOIN.txt`, whose draw sha must be `18936cce…`.
3. Session: `LD_PLAN=rejoin-4 LD_REHEARSAL_RUN=<rehearsal dir> LD_BIN_PREBUILT_{B,M}=<same files> LD_BIN_SHA_{B,M}=<same shas> LD_HARD=$(( $(date +%s) + 5400 ))`.

No `RWM_*` env on any launch. `RJ_SESSION` is set by `loopdiag_run_all.sh` from `LD_PLAN` and need not be given.

**Pins to fill at the rehearsal:** the tools-manifest hash and the realised draw (its sha above). Nothing else changes after the freeze.

## 10. Open points and decisions (items 2 and 4-8 accepted as written, coordinator 2026-12-08)

1. **Per-row return cap: DECIDED** (coordinator, 2026-12-08). The cap is 4.5 s per row, the coordinator's reading of "about 3 s" (section 5.1).
2. **Which R2 clauses still decide.** R2's `swap`-or-revival and `refused` are reported here, not deciding. `complete` and the median return cover what `swap` did at N = 1 (a leg that never returns fails both). `refused` is trivially 0 on one build. The `fs_over` stop is kept (section 5.3).
3. **`lost` is literal.** A post-restore attempt lost to netem loss alone (two dropped handshake packets) refutes, the same as a displacement. Under quinn's cold-start timers that is a few-percent event per row (rj3 and its rehearsals: 1 of 33 post-restore attempts took 2.96 s, none was lost). **DECIDED** (coordinator, 2026-12-08): `lost` stays literal, any cause, matching the owner's words. The risk that a netem-only loss of an attempt refutes is **accepted**.
4. **The ε = 0.1 s band** reads `lost` UNKNOWN at the grid edge, which withholds HOLDS. Expected rate: about 5 % of rows, and only where the verdict would change.
5. **All six B groups drew run order M, B** (ORDER_SEED 8082; 1 in 64 by chance). B is only reported, so no pairing claim depends on it.
6. **K = 20** was set after seeing s534. It is a reporting window only.
7. **The netem restart** makes every row with a given seed meet the same post-restore pattern. That is now stated per seed. Whether the harness should restore without the fixed seed (or with a per-change seed) is a harness change for a later registration, not this one.
8. `docs/derivations` was taken from `1e53fcf4` only for the files registration 2 needs. Taking the whole directory would have reverted main's ledger rows (E03/E04 evidence and the F01 pool declaration), which are newer on `rejoin-main`.
