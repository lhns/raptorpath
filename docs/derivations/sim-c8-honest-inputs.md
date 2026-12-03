# sim-c8-honest-inputs: does the c8 fast-leg queue go with honest placement inputs, or does placement's law need changing? (registered simulator experiment, 2026-12-02)

Node: `place-defect-spill-queue`. Background: `store-coupling.md` (the spill queue), ledger K05/K06 (`ledger-wave/K.md`), `inflight-count.md` (E15, branch `inflight-fix` 8082d61a).
Status: §1 fidelity pass clause (written and committed before any fidelity row was read; amended once before any row existed: the store knob, the first launch with `RWM_STORE` was stopped during its build); §1.1 fidelity result: PASS; §2 registration, committed and pushed before its first row; §3 results: decision UNSCOREABLE (one deciding cell VOID by its witness; W₉₅ has no power at this control); P3 (the two-input fluid model) REFUTED; P5 holds. §4: round-2 registration (5 arms incl. the excess-load law test; share curve primary; STALL void class; pooled control), committed before any round-2 row; its decision (§4.4's H criterion and §4.7) **withdrawn on review before any row ran**. §5: round 2 redesigned (W₉₅ against the pooled control in round 1's pre-data bands, verdicts per arm, temperature arms as the positive control, fluid model re-taken from measured inputs), committed before any round-2 row; second review: run after the changes of §5.11, applied in one commit before any row. §6: round-2 results: FW UNSCOREABLE (its W 256 cell VOID by the static-store witness, a store-halving event on a 10 s grid, §6.6), so D3/D4/D6 (FWX) are NOT DECIDED; F LEAVES, MW and FWX PARTIAL, hotter T does not remove the queue; post hoc (§6.7, not a result) FW would read LEAVES. §6.6 diagnosis: the halving is the lost-path class (ProbeRtt on the fast leg meets a loss run; dead-path timers on both ends; pooled cap counts one live path). §7: the void FW W 256 cell replaced once under unchanged rules (registered before its rows): FW LEAVES; D3 honest inputs leave the queue; D4 LOAD-TERM FORM (part); D6 NOT T EITHER.

*2026-12-03 (`copa-cwnd-maxclamp.md` §6, rule 18):* the simulator's leg-0 window never reaches MAX_CWND here,
while on VM main c8 it sits at the ceiling on 0.86 of LATE ticks (ledger K01 `PINNED(c2, c8)`). The window arms'
results therefore do not transfer to VM main as "replace a pinned W" without a VM row.

## 1. Fidelity first: the simulator must reproduce the stored c8 static map (pass clause, written before reading any row)

**Instrument.** `raptorpath/tests/sim_full_store.rs` on main (`02cf9213`, built at `02cf9213` itself), default legs (SIM_LEG0 `100,2,6,0.0253,1250000,6.3`, SIM_LEG1 `20,15,10,0.0476,1250000,3.5`), Bulk, reliable, 600 MB, static store W set as the stored arms set it: `RWM_STORE_PATH_POOL` = W/2 (`tools/l1/plan60.py:70`, `loopdiag_battery.sh` P arms), so the dynamic law runs and the pool ceiling 2·pool = W binds over it, as on the VM where the law latched at its ceiling. Not `RWM_STORE`: that switches the dynamic cap off and with it the per-path store gauge `sout=` (`sender_policy.rs:524`, `percap_track`), which this experiment reads, W ∈ {160, 224, 256, 320, 384, 512, 768, 2048}, seeds 42, 7, 11 (n = 3 per W).

**Reference.** The stored T = 0.15 c8 map, `store-coupling/legs.out` (s56 P / s60a G arms) and `coupling.out`: slow-leg share 0.004 / 0.018 / 0.034 / 0.077 / 0.111 / 0.128 / 0.136 at W 160 / 224 / 256 / 320 / 384 / 512 / 768; W₉₅ = 333.6, W₉₈ = 414.1 (goodput over the session's largest static arm).

**Readout** (per row, LATE = t ≥ 15 s, the client sender's ticks only: `[DIAG]` with `cum` > 100 and the `[C8CONV-S]` that follows them, from `-all.log`): slow-leg share λ₁/(λ₀ + λ₁) from `[C8CONV-S] sp=` deltas (as `legs.py`); goodput = 600 MB / virtual completion time; gp/ctl with ctl = the W 2048 median; W₉₅/W₉₈ by linear interpolation of the per-W medians (as `coupling.py`).

**Pass clause** (all must hold):
- (F1) slow-leg share, median over seeds, within ×0.7–1.4 of the stored value at every W with a stored share ≥ 0.01 (W 224, 256, 320, 384, 512, 768);
- (F2) W₉₅ within 15 % of 333.6 (283.6–383.6) and W₉₈ within 15 % of 414.1 (352.0–476.2);
- (F3) the static cap is the one set: `[DIAG] win=…/C` reads C = W on ≥ 95 % of LATE ticks of every row at W ≤ 768 (at W 2048 the sim's own law may sit below the ceiling; reported, and the control is then the law's cap, which the stored map shows is past the goodput plateau from W 768 on).

Reported beside the clause, not part of it (they decide whether the fix arms can act in the simulator at all): per-leg `infl/sout` (stored c8: 0.26–0.30) and the share of LATE ticks with the per-path window `scw=` at MAX_CWND = 10 000 (stored pinned rows: 0.75–0.90); the fast leg's echo loop s₀ against its 16 ms top.

**If F1–F3 fail, the experiment stops here and the gap is reported.**

### 1.1 Fidelity result (24 rows, ref `02cf9213`, binary sha256 `8ee682f6…a055b8d7`; `sim-c8-honest-inputs/fid.out`, rows in `fid-rows.tgz`)

22 of 24 rows completed. **Two rows are NO_DATA**: W 160 s11 and W 256 s11 hit the 120 s virtual limit. In both the fast leg stops taking placements at t ≈ 32 s (`[C8CONV-S] p0:sp` frozen at 293 308 in W 256 s11) and the transfer crawls on leg 1 at ~2 k sym/s under the boot cap 128: the lost-path class of roadmap node d1fdb8d8 ("lost paths are never re-dialled"). Recorded, not retried (the simulator is deterministic per seed).

| W | slow-leg share, sim (median; per seed) | stored | sim / stored | gp/ctl sim | stored | s₀ / s₁ ms sim | stored |
|---|---|---|---|---|---|---|---|
| 160 | 0.0034 (n = 2) | 0.004 | 0.85 | 0.749 | 0.745 | 16 / 45 | 16 / 45.5 |
| 224 | 0.0154 (0.017 0.014 0.015) | 0.018 | **0.86** | 0.860 | 0.869 | 19 / 46 | 20 / 46 |
| 256 | 0.0347 (n = 2) | 0.034 | **1.02** | 0.888 | 0.898 | 21 / 46.5 | 22 / 46 |
| 320 | 0.0827 (0.082 0.083 0.086) | 0.077 | **1.07** | 0.947 | 0.943 | 24 / 48 | 26 / 48 |
| 384 | 0.1135 (0.111 0.114 0.113) | 0.111 | **1.02** | 0.983 | 0.976 | 28 / 51 | 30 / 50.5 |
| 512 | 0.1285 (0.128 0.129 0.129) | 0.128 | **1.00** | 1.003 | 0.994 | 36 / 61 | 39 / 61.8 |
| 768 | 0.1353 (0.137 0.134 0.135) | 0.136 | **0.99** | 1.001 | 0.999 | 57 / 91 | 56.8 / 92.5 |

- **F1 passes:** the share ratio is 0.86–1.07 at every scored W (band 0.7–1.4).
- **F2 passes:** W₉₅ = 325.9 (bootstrap 90 % 307–355) against 333.6, −2.3 %; W₉₈ = 378.7 (352–557) against 414.1, −8.5 % (band ±15 %).
- **F3 passes:** C = W on 100 % of LATE ticks at every W ≤ 768. At W 2048 the sim's law sits below the ceiling on 41 % of ticks (C median 2 048); the goodput there is flat with W 512 and 768.
- The fast leg's queue reproduces too: s₀ rises from its 16 ms floor to 24 ms at W 320 and 28 ms at W 384 (VM 26 and 30), with the slow leg at its top.

**The dishonest inputs, in the sim** (reported, not scored):
- **The count is dishonest, as on the VM:** fast-leg `infl/sout` 0.34–0.42 at W 160–768 (stored 0.26–0.30), slow leg 0.25–0.51. So the count fix has something to act on.
- **The window is dishonest, but not pinned:** `scw` never sits at MAX_CWND on leg 0 (bind share 0.00 at every W; leg 1 0.73 at W 160 only). Its median on leg 0 is 620–1 950 at W 320–768 (3 390 at W 160), against the oracle BDP 152.6: 4–13× the pipe, where the stored pinned rows read 10 000 (65×). The window arms therefore replace a window that is too large by a smaller factor than on the VM; on the VM they would move the term more, not less.

**Verdict: FIDELITY PASS.** The simulator reproduces the stored T = 0.15 c8 static map (share by W, W₉₅, W₉₈, the fast-leg queue) and the in-flight under-read; its window is dishonest by 4–13× instead of 65×. The experiment proceeds to §2.

## 2. Registration (committed and pushed before the first registered row)

### 2.1 The question and its three answers

At c8 (c2 + c3 legs), placement's load term `(I_i/W_i)·s_i` (`scheduler/path.rs` `expected_delivery_load_at`) reads two dishonest inputs on the stored rows (Fable review of `store-coupling.md`, recorded on roadmap node `place-defect-spill-queue`):
- **I_i** (the in-flight count) reads 0.26–0.30 of the per-leg store gauge `sout=` (ledger E15, first c8 reading). Fix: branch `inflight-fix` (8082d61a, `inflight-count.md`), which charges every per-path sequence and deletes the leak guard.
- **W_i** is Copa's window via the window-ack arm (`control_msg.rs` → `copa.rs:1263` → `clamp_cwnd_with_anchor`, `path.rs:1092`), at MAX_CWND = 10 000 on 75–90 % of late ticks on pinned rows, against a pipe of Σλᵢ·R̂ᵢ = 248. `inflight-count.md` §9: it stays dishonest after the count fix. No engine fix exists; this experiment substitutes an oracle (§2.2).

With both inputs dishonest the term is small, so T alone splits the load, and the slow leg is fed only once the fast leg queues (`store-coupling.md` §0, (d2)). The store has to fund that queue: the c8 0.95 point sits at W₉₅ = 333.6 against the base law Σλᵢ·R̂ᵢ = 272.8.

The three answers this experiment can give:
- **INPUTS SUFFICE**: with honest inputs (the count fix, and the window too if needed), placement's own load term feeds the slow leg before the fast leg queues. The store then needs only about the base law. Fix the inputs; the law stays.
  - **COUNT-FIX SUFFICES**: the count fix alone does it.
  - **WINDOW ALSO NEEDED**: only with the honest window as well. An honest per-path window is then owed (K05/K01).
- **LAW CHANGE NEEDED**: even with both inputs honest the fast leg still queues before the slow leg is fed, and W₉₅ stays near main's. Placement's law (T, K06; the ½ + ε base or the I/W form, K05) has to change.

### 2.2 Arms: 2 × 2 from two binaries, same cell, same seeds

| arm | binary (ref) | env | count I | window W |
|---|---|---|---|---|
| **M** | `sim-c8-honest-inputs` at `3810c3e8` (main `02cf9213` + the window seam) | none | dishonest (main) | Copa (main) |
| **MW** | same | `RWM_TEST_PLACE_WIN=152.6,95.4` | dishonest | oracle |
| **F** | `sim-c8-honest-inputs-fix` at `9ef57143` (`3810c3e8` + `inflight-fix` 8082d61a merged; roadmap files kept at main's) | none | honest (fix) | Copa |
| **FW** | same | `RWM_TEST_PLACE_WIN=152.6,95.4` | honest | oracle |

- **The window seam** (`test_seams::place_window`, test-seams builds only; the release binary is unchanged and the `path.rs` line count is kept): `RWM_TEST_PLACE_WIN=<w0>,<w1>` replaces Copa's cwnd in placement's load term only, per path id. `available()`, the repair clamp, the store law and Copa itself keep the real cwnd. Both peers of the process read it; the reply sender places a handful of symbols.
- **The oracle values** are the per-path BDP at the link source rate and the queue-free loop top, the same values as `store-coupling/queueterm.py`'s counterfactual: W₀ = 9 538 × 16 ms = 152.6 and W₁ = 1 908 × 50 ms = 95.4 symbols (λ = link datagrams/s ÷ 1.032; R̂ = 2(D + J) of the sim legs: 2·(2 + 6) and 2·(15 + 10) ms). The sim's own source rates at W 2048 are reported beside them as a check.
- **The fix arm** is `inflight-fix` as it stands (8082d61a), merged onto the same main as M: the charge on every sequence, the leak guard deleted. It needs no env.
- **Cell:** `sim_full_store.rs` defaults (the fidelity cell of §1), 600 MB, Bulk, reliable.
- **Store:** static W ∈ {192, 224, 256, 288, 320, 384, 448} (`RWM_STORE_PATH_POOL` = W/2, as §1), plus W 2048 as each arm's goodput control, plus the **shipped dynamic law** (no store knob) as a reported control.
  - The grid is wider than 256 / 320 / 384 so that it brackets every predicted W₉₅ (263, 272.8, 306, main's 333.6) and a sim baseline up to 15 % off.
  - The dynamic control is report-only: the sim's law swings (`full-store-holes.md` §2), and the count fix also feeds that law.
- **Seeds:** 101–108, fresh (none used in §1 or by `full-store-holes`): 8 per cell, so that the lost-path class of §1.1 (2 of 24 fidelity rows) still leaves n ≥ 6. 9 cells × 4 arms × 8 seeds = 288 rows. Every arm runs the same seeds; the simulator is deterministic per seed. A cell is scored on all its completing rows and needs n ≥ 6.
- **Identity witness for the seam:** one M row at a fidelity seed (W 320, s42) must equal §1's row at that seed byte for byte in its `-c.log` (the seam unset is inert).

### 2.3 Readout

`sim-c8-honest-inputs/hi.py` (committed with this registration), per row over LATE (t ≥ 15 s to the drain), the client sender only:
- **slow-leg share** S = λ₁/(λ₀ + λ₁), from `[C8CONV-S] sp=` deltas;
- **the fast leg's queue** q₀ = s₀ − 16 ms, with s₀ the fast leg's echo SRTT median (`rtt=`), against its queue-free top of 16 ms; the slow leg's s₁ beside it;
- **goodput** = 600 MB / virtual completion time; gp/ctl against the arm's own W 2048 median; **W₉₅ and W₉₈** by linear interpolation of the per-W medians;
- **inputs:** per leg `infl/sout`, I, sout, `scw` and its MAX_CWND bind share (the share of LATE ticks with `scw` ≥ 10 000), ε (`pl=`).

**Statistics.** The cell statistic is the median over the 6 seeds, with every per-seed value printed. W₉₅ and the ratios carry a 90 % interval from a seeded bootstrap over seeds (2 000 resamples, rows resampled within each W). A clause "A < B" holds when the bootstrap 90 % interval of A − B (or of A/B against 1) lies wholly below 0; "within ×a–b" is read on the medians.

### 2.4 Witnesses (each arm must show its mechanism acting, or its rows are VOID)

| witness | condition | if it fails |
|---|---|---|
| seam on (MW, FW) | `[PWSEAM]` p0 and p1 overridden = calls > 0, win = 152.6,95.4, on every row | the row is VOID |
| seam off (M, F) | `[PWSEAM]` overridden = 0 on every row | the row is VOID |
| count fix (F, FW) | fast-leg `infl/sout` median ≥ 0.6 and ≥ 1.5× M's at the same W, at every static W ≤ 448 (M reads 0.34–0.42 in §1.1; `sout` holds retained holes, so an honest count sits below it) | the F and FW arms are VOID (the fix did not reach the count in the sim) |
| static store | C = W on ≥ 95 % of LATE ticks at every static W ≤ 448 | the cell is VOID |
| slow leg live | leg 1 gets placements in ≥ 95 % of LATE seconds at W ≥ 320 | reported (not a void: a starved slow leg is an outcome) |
| identity | the M s42 W 320 row equals §1's | the seam is not inert: the experiment stops |
| completion | every row `client_ok` | a row without it is NO_DATA; a cell with n < 6 is UNSCOREABLE |

**Rule 18 gauge:** the MAX_CWND bind share of `scw` per arm and W. Above 0.5 the report says "placement's window operates as the constant 10 000" for that arm (on M and F that is the dishonest input itself, the premise; on MW and FW it does not matter, as the seam replaces it).

### 2.5 Predictions (registered; their sources)

The review's fluid model (Fable review of `store-coupling.md`, 2026-12-02; cited as that review's model, not derived here) and the count fix's open-loop reading:

| # | quantity | prediction | source |
|---|---|---|---|
| P1 | slow-leg share at W 320, F against M | open-loop 0.077 → 0.089–0.285 with the count fix | review (open loop at the logged state) |
| P2 | W₉₅, MW (honest window, count still dishonest) | ≈ 306 | review's fluid model |
| P3 | W₉₅, FW (both inputs honest) | ≈ 263 | review's fluid model |
| P4 | W₉₅ with no spill queue | the base law Σλᵢ·R̂ᵢ = 272.8 | `store-coupling.md` §0 (F0) |
| P5 | M reproduces §1 at fresh seeds | W₉₅(M) within 15 % of 333.6; S(M, 320) within ×0.7–1.4 of 0.077 | §1.1 (sim: 325.9 and 0.083) |

**How P1 is scored, decided now.** The sim's M is the control, so P1 is scored as a ratio: S(F, 320)/S(M, 320) in **[1.16, 3.70]** (= 0.089/0.077 and 0.285/0.077). The absolute S(F, 320) is reported against 0.089–0.285 but does not score. The ratio wins if the two disagree. It is an open-loop number tested closed-loop; the closed loop is expected toward the low end, because a slow leg that takes load lowers the fast leg's queue term again.

**How P2 and P3 are scored, decided now.** Both absolute and relative to the sim's own M, because the sim's M may sit off 333.6 (§1 allows 15 %):
- absolute: W₉₅(MW) within ±10 % of 306 (275–337); W₉₅(FW) within ±10 % of 263 (237–289);
- relative: W₉₅(MW)/W₉₅(M) within 0.917 ± 0.08 (306/333.6); W₉₅(FW)/W₉₅(M) within 0.788 ± 0.08 (263/333.6).
- A prediction holds if either form holds; both are reported.

### 2.6 The decision (scored literally, in this order)

Let **B = 313.7**, the base law plus 15 % (272.8 × 1.15): a W₉₅ at or below B means the store needs no more than the base law within the map's resolution, i.e. no spill queue to fund. Let **r(X) = (W₉₅(M) − W₉₅(X)) / (W₉₅(M) − 272.8)**, the fraction of main's spill excess that arm X removes (defined only if W₉₅(M) > 290; otherwise the sim has no excess to remove and the decision is UNSCOREABLE).

An arm X **removes the spill queue** when all three hold:
- (a) W₉₅(X) ≤ B, and W₉₅(X) < W₉₅(M) by the bootstrap rule;
- (b) r(X) ≥ 0.7;
- (c) the fast leg's queue at W 320 shrinks: q₀(X, 320) ≤ 0.5 × q₀(M, 320), and S(X, 320) > S(M, 320) by the bootstrap rule (the slow leg is fed instead).

An arm **leaves the queue** when r(X) ≤ 0.3 or W₉₅(X) is not below W₉₅(M) by the bootstrap rule. Between the two it is **PARTIAL**.

| outcome | condition | meaning |
|---|---|---|
| **COUNT-FIX SUFFICES** (an INPUTS SUFFICE outcome) | F removes the spill queue | the in-flight fix alone lets placement's own load term feed the slow leg; the window can wait |
| **WINDOW ALSO NEEDED** (an INPUTS SUFFICE outcome) | F does not remove it, FW does | honest inputs suffice, but both are needed; an honest per-path window is owed. If MW also removes it, the window alone suffices too; the record says so |
| **LAW CHANGE NEEDED** | FW leaves the queue | with both inputs honest the fast leg still queues first; placement's law must change (T, K06; the ½ + ε base or the I/W form, K05) |
| **NEEDS-MORE-grid-or-power** | FW is PARTIAL, or W₉₅ of a deciding arm falls off the grid (below 192 or above 448) | the decision needs a finer W grid around the arms' knees or more seeds; nothing is decided |
| **UNSCOREABLE** | W₉₅(M) ≤ 290, any deciding cell has n < 6, or the identity witness fails | nothing is decided |
| **VOID** (per arm) | its witness of §2.4 fails | the arm is excluded; if F or FW is void the decision is NEEDS-MORE-fix-witness |

**Refutation lines for the registered predictions** (each scored separately from the decision):
- P1 refuted if S(F, 320)/S(M, 320) < 1.16 by the bootstrap rule (its interval wholly below 1.16), or > 3.70 likewise.
- P2 refuted if both its forms fail; P3 likewise.
- P4 (the base law is the no-queue store) is supported if some arm removes the queue with W₉₅ within 15 % of 272.8, and refuted if FW removes the queue (by (b) and (c)) with W₉₅ outside 232–314.
- An arm whose W₉₅ moves while its share does not (S within ±15 % of M's at W 320) is OUTSIDE THE PRE-REGISTERED SET: the store moved by something other than placement's split.

### 2.7 Abort classes (priority order)

| class | token | action |
|---|---|---|
| build failure | `cargo test --no-run` non-zero | fix the build, re-run every arm on the new binaries |
| binary mix-up | the two arms' copied binaries have the same sha256 | stop; nothing is scored |
| lost path (§1.1) | `[FS] outcome=virtual_limit` with leg 0's `sp` frozen | NO_DATA, counted per arm and reported; not retried (deterministic) |
| row panic or other timeout | `[FS] outcome` not `client_ok`, or `rc` ≠ 0 in `done` | NO_DATA; reported with its cause |
| docker / host | container exits early | re-launch the missing rows at the same seeds |

**Runner aborts after registration (recorded; nothing measured or scored changed):**
- 20:44Z: the first launch was stopped during its build: the two arms of one container shared `/out/build.txt` (fixed: `build-<arm>.txt`).
- 20:49Z: the second launch ran 25 rows with the two arms of one container on the same `FS_PORT` sequence. 17 rows failed at connection set-up (`client_err:…timed_out` after 0.3 s, 9 datagrams), because the sim binds a real socket per row. All rows were deleted unread and re-run from 20:52Z with a port base per arm (`rows.sh` 6th argument). Only the `[PWSEAM]` lines were looked at, to see the seam act.

### 2.8 Files

- `sim-c8-honest-inputs/hi.py` (readout), `score.py` (§2.4–2.6 applied literally; smoke-tested on the §1.1 rows renamed to the four arms, before any registered row), `rows.sh` (the in-container runner: build once, copy the binary to `/out/bin-<arm>`, run the rows 5 per arm at a time, log each row's binary sha256), `dcargo.sh` (the Docker launcher; `HI_DIR`, `HI_REPO`).
- Launch: one container per binary, two arms each, run concurrently: `dcargo.sh m 3810c3e8 'bash /out/rows.sh M "<cells>" "101 … 108" "" 5 & bash /out/rows.sh MW "<cells>" "101 … 108" "RWM_TEST_PLACE_WIN=152.6,95.4" 5; wait'` and the same on `9ef57143` for F and FW; then the identity row `rows.sh idM "320" "42" "" 1` on `3810c3e8`. Cells: `192 224 256 288 320 384 448 2048 dyn`.
- Outputs: `fid.out` (§1), `reg.out` (§2), and the rows as tars (`--owner=0 --group=0 --numeric-owner`). The full `-all.log` files of the registered rows are too large for the repository (≈ 1 MB each); the committed tars hold, per row, the lines `hi.py` reads (`[DIAG]`, `[C8CONV-S]`, `[PWSEAM]`, `[FSEAM]`, `[FS]`, `[SIM]`) and the `drv.out`.

## 3. Results (scored against §2 as registered)

**Times.** The registration was committed and pushed at 20:42:04Z (`058dfe75`). An aborted launch (port collision, §2.7) ran rows from 20:49:12Z; all of them were deleted unread. The valid rows ran from 20:52:33Z to 21:30:06Z. The 20:55Z commit (`41661487`) changed only the runner and the abort record, no clause.

**Rows.** 288 registered rows plus the identity row.
- Binaries: M/MW sha256 `09cf49fe…8d580412` (ref `3810c3e8`), F/FW `2f4415b3…d2f6d4ff` (ref `9ef57143`). The two differ.
- 4 rows are NO_DATA, all of the lost-path class (`virtual_limit`, leg 0's `sp` frozen): FW 2048 s102, F 384 s108, FW 288 s108, MW 2048 s105. Every cell keeps n ≥ 7.
- Outputs: `reg.out` (the registered `score.py`, unmodified), `reg-{m,f}.{done,log}`, rows in `reg-rows-{M,MW,F,FW}.tgz` (slim, §2.8).

### 3.1 Witnesses (§2.4)

| witness | result |
|---|---|
| seam on (MW, FW) | **PASS**: `[PWSEAM]` overridden = calls on both paths on every row (≈ 0.95–1.01 M reads on leg 0, 0.55–0.62 M on leg 1, per row) |
| seam off (M, F) | **PASS**: overridden = 0 on every row |
| count fix (F, FW) | **PASS**: fast-leg `infl/sout` is 0.87–0.92, against M's 0.36–0.42, at every static W ≤ 448 |
| identity | **PASS**: M at W 320 s42 on `3810c3e8` reproduces §1.1's row on `02cf9213` byte for byte (`-c.log`) |
| static store | **FAIL in one cell: F W 320.** Row s107 holds C = W on only 82 % of LATE ticks: a 9.7 s source stall from t = 62.8 s, during which C falls to 160. Every other cell at W ≤ 448 passes. **By §2.4 the F W 320 cell is VOID.** `score.py` printed the FAIL but did not void the cell (a scorer omission), so the rule is applied here by hand |
| slow leg live | reported: ≥ 0.81 of LATE seconds in every cell at W ≥ 320, except F W 320 (0.55, the same s107 row) |
| rule 18 (MAX_CWND bind of `scw`) | leg 0 reads 0.00 in every cell of every arm; leg 1 reads 0.82 (FW) and 0.18 (MW) at W 192 only. In this simulator the window does not operate as the constant 10 000 (§1.1) |

### 3.2 The decision: **UNSCOREABLE**

> **Qualifier (2026-12-03, `quinn-bhat.md`).** The voiding row, F W 320 s107, is a leg-0 stall entered at the ProbeRtt floor
> (`leg-liveness.md` §2.1), a simulator artifact: quinn's b̂ reads one packet per 1 ms clock step, so the ProbeRtt window is 4–6 datagrams (VM: 256–729).
> The verdict stands as scored; the void is not a VM event.

- **Why.** The F W 320 cell is VOID (above). It is one of the deciding cells in the registered scorer's list (W 256, 288, 320, 384, 2048), so a deciding cell has n = 0 < 6, and §2.6 reads **UNSCOREABLE: nothing is decided.**
- **The printed line is not the verdict.** `reg.out` prints "DECISION: LAW CHANGE NEEDED" because the scorer did not apply the void.
- **Superseded (after round 1):** `score.py` now applies the §2.4 void (a VOID cell leaves the arm's map and counts n = 0). Re-run on the same rows it prints "a deciding cell has n < 6 -> UNSCOREABLE" and P1 UNSCORED (`reg-voidfix.out`). `reg.out` is kept as the registered scorer's original output; its DECISION line is superseded by UNSCOREABLE.
- **That line would not have decided anything either.** It fired through the "leaves" branch (no arm's W₉₅ lies below M's), and that comparison has no power here:
  - M's and F's bootstrap intervals on W₉₅ run to −∞ (M: −∞ to 341.7; F: −∞ to 371.9), and M reads gp/ctl 1.023 at W 448.
  - The goodput control is a per-arm median of 7 or 8 rows at W 2048. M's includes two slow rows (seeds 101 and 105: 80.8 and 82.9 Mbit/s), so it reads 103.6 against MW's 106.8.
  - A 3 % offset in the control moves W₉₅ by 35–40 seqs, which is the size of every predicted effect. So W₉₅ at n = 8 with this normaliser cannot separate 263, 273, 306 and 330.
- **q₀ is not an independent decider.** This corrects §2.6 (c) for a re-registration; it is not applied here.
  - At a pinned static W, Little's law ties the fast leg's loop to the share: W ≈ λ₀s₀ + λ₁s₁ + residual.
  - So halving q₀ at W 320 needs the slow leg near its full link rate.
  - "The queue persists in every arm" is therefore the same fact as "the share at W 320 stays below 0.15", not separate evidence.

### 3.3 Predictions (§2.5)

| # | registered | measured | result |
|---|---|---|---|
| P1 | S(F, 320)/S(M, 320) in 1.16–3.70 | 1.150 (bootstrap 1.10–1.22); S(F, 320) = 0.096 | **unscored** (the F W 320 cell is VOID); reported only |
| P2 | W₉₅(MW) ≈ 306 (±10 %), or MW/M = 0.917 ± 0.08 | 299.8 (283.9–311.5); MW/M = 1.013 | **HOLDS through its absolute form only**, and that form cannot tell MW from M: M itself reads 296.1, also inside 275–337. The relative form fails |
| P3 | W₉₅(FW) ≈ 263 (±10 %), or FW/M = 0.788 ± 0.08 | 329.1 (307.6–349.3; a clean control: 8 rows, no stall); FW/M = 1.11 | **REFUTED** (both forms) |
| P4 | the base law 272.8 is the no-queue store | no arm removes the queue | not decided |
| P5 | M reproduces §1 at fresh seeds | W₉₅(M) = 296.1 (−11 % of 333.6); S(M, 320) = 0.0835 (×1.08 of 0.077) | **HOLDS** |

**P3 stands on its own.** With both inputs honest (the count fixed, the window at the oracle BDP):
- the c8 0.95 point sits at 329 (308–349), not at 263;
- the fast leg still runs at 24 ms at W 320 against its 16 ms top, as on main.

The review's fluid model of the two-input fix is refuted in the simulator.

### 3.4 Post hoc, no verdict (labelled; not registered)

From the same rows (`posthoc.out`, `stall.out`):

| W | 192 | 224 | 256 | 288 | 320 | 384 | 448 | 2048 | dyn |
|---|---|---|---|---|---|---|---|---|---|
| slow-leg share M | 0.007 | 0.014 | 0.032 | 0.059 | 0.083 | 0.116 | 0.125 | 0.136 | 0.141 |
| MW | 0.043 | 0.064 | 0.086 | 0.107 | 0.127 | 0.147 | 0.151 | 0.152 | 0.151 |
| F | 0.008 | 0.021 | 0.045 | 0.069 | 0.096 | 0.123 | 0.127 | 0.144 | 0.144 |
| FW | 0.042 | 0.052 | 0.062 | 0.078 | 0.093 | 0.122 | 0.140 | 0.150 | 0.146 |
| raw goodput / M's: MW | 0.99 | 0.97 | 1.01 | 1.03 | 1.03 | 1.04 | 1.02 | 1.03 | 1.11 |
| F | 0.99 | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 0.99 | 1.01 | 1.12 |
| FW | 1.00 | 0.99 | 1.01 | 1.01 | 1.01 | 1.01 | 1.01 | 1.03 | 1.08 |
| s₀ / s₁ ms, M | 17/46 | 19/46 | 21/47 | 22/48 | 24/48 | 28/52 | 32/58 | | |
| MW | 16/46 | 18/48 | 19/49 | 20/49 | 22/51 | 26/58 | 29/68 | | |
| FW | 17/46 | 18/48 | 20/48 | 22/49 | 24/49 | 28/52 | 32/57 | | |

- **The honest window alone moves the split most.**
  - MW feeds the slow leg at every W: ×6 the share at W 192, ×1.5 at W 320.
  - The fast leg's loop drops by 2 ms.
  - Raw goodput is about 3 % above M's at W 288–448.
- **The count fix alone moves it a little:** ×1.15 at W 320, with no change in goodput.
- **Both together move it less than the window alone:** FW reads 0.093 at W 320 against MW's 0.127, with s₀ back at main's values.
  - A candidate reason, not checked: the fixed count charges recovery sends too. On the slow leg the count reads 1.4–4× its store gauge (I₁/sout₁ is 66/42 at W 320 in FW, against 12/60 in MW).
  - With an honest small window (95.4), that makes the slow leg's own load term large, which pushes load back onto the fast leg.
  - What fills I₁ beyond sout₁ (retransmits or coded repairs placed on leg 1) is not located here.
- **A reading of the law, from these numbers (not a derivation):**
  - With both inputs honest, a leg whose in-flight equals its BDP pays (I/W)·s = s, a full extra loop on top of (½ + ε)·ŵ. That prices pipe occupancy as if it were queue.
  - At c8 the slow leg's loop is 3× the fast leg's, so the softmax keeps preferring the fast leg until it queues.
  - Evaluated at FW's W 320 medians, `place_costs` gives the slow leg 0.11 against the measured 0.093.
  - This would point to "law change needed" rather than "inputs suffice", but it reads one cell's medians, and the registered decision is UNSCOREABLE.
- **A stall class this registration did not name.** Completed rows with a source stall of ≥ 2 s (source rate 0 for at least 2 s before the drain): M 17/71, F 3/70, FW 3/71, MW 0/72.
  - In M seed 101 it is a 6–9 s stall in the first 15 s, at every W. It drags M's control median down, and with it M's W₉₅.
  - Whether the honest window removes this class is a separate question.

### 3.5 What would decide it (for the caller; not run here)

A round 2, registered fresh with fresh seeds, would need:
- **a named stall-row class** (a source stall ≥ 2 s before the drain): the row is VOID, and the cell is kept if n ≥ 6;
- **a goodput control that is not a per-arm median at one W**, e.g. the cell's link capacity or a pooled all-arm W 2048 median, so that W₉₅ differences reflect the arms;
- **the share curve S(W) as the primary score**, with W₉₅ secondary. The share has power: per-seed spreads are about ±0.005 at W 320;
- **an arm that tests the law reading above:** honest inputs, with the load term charged only for the excess over the pipe, ((I − W)⁺/W)·s, as a test seam.
  - If that arm feeds the slow leg before the fast leg queues while FW does not, the law, not the inputs, is what holds the queue.

## 4. Round 2: registration (committed and pushed before any round-2 row; to be reviewed before it runs)

> **Withdrawn in part before any round-2 row ran (review, 2026-12-02).** §4.4's H criterion and the §4.7 decision are withdrawn and replaced by §5. The rest of §4 (arms, seams, void order, stall class, pooled control) stands as amended in §5. §4.5's predictions are superseded by §5.7.

### 4.1 What changes from round 1, and why

| round 1 defect (§3) | round 2 |
|---|---|
| W₉₅ against a per-arm 7–8-row W 2048 median had no power (a 3 % control offset is 35–40 seqs) | **the share curve S(W) is the primary score**; W₉₅ is secondary, against a **pooled control** |
| stall rows dragged medians and voided a deciding cell | **a stall void class, defined now from the round-1 readout and applied blind** (§4.3) |
| q₀ treated as independent of the share | dropped as a decider (Little ties it to S at a static W); reported only |
| no arm tested the law's form | **arm FWX: the load term charged only for the excess over the pipe** (§4.2) |
| the scorer did not apply the cell void | fixed (`score.py`, `62e6117f`); round 2 has its own scorer `score2.py` |

### 4.2 Arms (5), cells, seeds

| arm | binary (ref) | env | count | window | load term |
|---|---|---|---|---|---|
| M | `sim-c8-honest-inputs` at `3a94ad8e` | none | main | Copa | (I/W)·s |
| MW | same | `RWM_TEST_PLACE_WIN=152.6,95.4` | main | oracle | (I/W)·s |
| F | `sim-c8-honest-inputs-fix` at `0caab882` | none | fixed | Copa | (I/W)·s |
| FW | same | `RWM_TEST_PLACE_WIN=152.6,95.4` | fixed | oracle | (I/W)·s |
| **FWX** | same | `RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1` | fixed | oracle | **((I − W)⁺/W)·s** |

- **The excess seam** (`test_seams::place_excess`, `3a94ad8e`): `RWM_TEST_PLACE_EXCESS=1` replaces placement's E_i by ((I_i − W_i)⁺/W_i)·s_i + (½ + ε_i)·ŵ_i, with W_i the window the term reads (here the oracle).
  - It tests one reading of the law (§3.4): the shipped term charges a leg whose in-flight equals its BDP a full extra loop s_i, pricing pipe occupancy as queue. It is not a candidate fix.
  - It is inserted on the existing seam line of `path.rs` (no line moves). Under `test-seams` only, so the release binary is unchanged: **witness R** below.
  - It prints `[PXSEAM] on=<0|1> p<i>=<excess > 0>/<calls>`.
- **The fix stack** `0caab882` is `9ef57143` (round 1's F/FW binary) plus the excess seam merged in. M/MW's `3a94ad8e` is `3810c3e8` plus that seam. With the excess seam unset, both are round 1's binaries in behaviour (witness I).
- **Cells:** static W ∈ {192, 224, 256, 288, 320, 384, 448} (`RWM_STORE_PATH_POOL` = W/2), W 2048, and the dynamic law (report-only).
- **Seeds:** 201–210, fresh: 10 per cell, so that a cell keeps n ≥ 8 after voids. 5 × 9 × 10 = 450 rows.
- **Run:** as round 1 (`rows.sh`, a port base per concurrent arm), with M+MW in one container and F+FW+FWX in another. The identity rows of witness I (M W 320 s42, FW W 320 s101) run in the same containers after the grid.

### 4.3 Void classes, applied blind and in this order, before any scored field is read

1. **NO_DATA:** `[FS] outcome` ≠ `client_ok` (round 1: all four were the lost-path class).
2. **STALL (new, defined from round 1's `stall.out`):** a completed row whose client sender reports `src=0` on consecutive `[DIAG]` ticks spanning ≥ 2.0 s, at t ≥ 1 s, within the first 90 % of its client ticks.
   - The row is VOID for every scored and secondary field except the stall count (§4.6, S1).
   - `stall2.py` computes it from the stall fields alone. It writes the void list before `score2.py` reads anything else.
3. **Static-store witness, on the surviving rows:** C = W on ≥ 95 % of LATE ticks at W ≤ 448. A row that fails is VOID. Round 1's only failure was a stall row, which class 2 now catches. If more than 1 row of a cell fails, the cell is VOID.
4. **A cell with n < 8 surviving rows is UNSCOREABLE.**
5. **Arm witnesses.** If one fails, the arm is VOID:

| witness | condition |
|---|---|
| seam W on (MW, FW, FWX) / off (M, F) | as round 1 (`[PWSEAM]`) |
| seam X on (FWX) | `[PXSEAM] on=1`, calls > 0 on both paths on every row, and the excess term non-zero on leg 0 in ≥ 5 % of calls at W ≥ 288 |
| seam X off (M, MW, F, FW) | `[PXSEAM] on=0`, calls = 0 |
| count fix (F, FW, FWX) | as round 1 (fast-leg `infl/sout` ≥ 0.6 and ≥ 1.5× M's) |
| **R: release identity** | `cargo build --release -p raptorpath` at `3a94ad8e` gives the same `raptorpath` sha256 as at `02cf9213` (main). Checked once, before the run, and recorded in §4.9 |
| **I: identity** | M at W 320 s42 on `3a94ad8e` equals round 1's §1.1 row byte for byte (`-c.log`); FW at W 320 s101 on `0caab882` equals round 1's FW row |

### 4.4 Scores

- **Primary: the share curve.** S_X(W) is the median over surviving rows of λ₁/(λ₀ + λ₁) (round 1's readout), at W ∈ {192, 224, 256, 288, 320, 384, 448}.
  - Arm comparisons are per W: "X > Y at W" holds when the 90 % bootstrap interval of S_X − S_Y (rows resampled per arm, 2 000 resamples, seeded) lies wholly above 0.
  - Round 1's per-seed spread at W 320 was about ±0.005, so these comparisons have power.
- **The H criterion: queue-free feeding.** It asks whether the slow leg is fed before the fast leg queues:

  ```text
  H(X):  S_X(288) ≥ 0.12   and   s₀,X(288) ≤ 18.5 ms
  ```

  - At W 288 the base law Σλᵢ·R̂ᵢ + R fits, with the slow leg at 70 % of its capacity share 0.167 and the fast leg at its floor (16.5 ms) plus 2 ms.
  - Round 1 had no arm near it: MW was best at 0.107 and 20 ms.
- **Secondary:**
  - W₉₅ and W₉₈, against **one pooled control** for every arm: the median goodput of all surviving W 2048 rows of all five arms (n ≈ 45), with gp/ctl per arm and W.
  - Raw goodput per W.
  - s₀ and s₁.
  - The stall count (§4.6).

### 4.5 Predictions, with their source

**Source.** `fluid2.py` (`fluid2.out`), a two-equation closed-loop model: placement's softmax plus Little's law at a static W, with inputs fixed from round-1 medians and nothing fitted. Checked against round 1 before use:
- It reproduces every round-1 arm's share at W 224–320 within ×0.8–1.45, over-reading M and F by ×1.3–1.45 (the per-tick law over-reads by ×1.2–1.7 too: `pred2.out`).
- It reproduces round 1's ordering FW < MW. In the model that ordering comes from the fixed count reading 1.6× the slow leg's own outstanding, which an honest small window turns into a slow-leg penalty.
- Its FWX column is the prediction.

| arm | W 192 | 224 | 256 | 288 | 320 | 384 | 448 | source |
|---|---|---|---|---|---|---|---|---|
| M | 0.007 | 0.014 | 0.032 | 0.059 | 0.084 | 0.116 | 0.125 | round 1 (replication) |
| MW | 0.043 | 0.064 | 0.086 | 0.107 | 0.127 | 0.147 | 0.151 | round 1 |
| F | 0.008 | 0.021 | 0.045 | 0.069 | 0.096 | 0.123 | 0.127 | round 1 |
| FW | 0.042 | 0.052 | 0.062 | 0.078 | 0.093 | 0.122 | 0.140 | round 1 |
| **FWX** | **0.003** | **0.020** | **0.057** | **0.102** | **0.126** | **0.153** | **≈ 0.16** | `fluid2.py` |
| FWX fast queue q₀ (ms) | 0.9 | 3.4 | 4.9 | 5.7 | 7.7 | 12.7 | — | `fluid2.py` |

**Registered predictions and their refutation lines** (shares are medians; "within" uses the per-cell tolerance max(0.01, 30 %)):

| # | prediction | refuted if |
|---|---|---|
| R1 (replication) | M, MW, F and FW each within tolerance of their round-1 value at ≥ 5 of 7 W | ≥ 3 of the scoreable W outside, for any of the four arms |
| R2 (the window feeds the slow leg) | MW > M at every W ≤ 320 | MW ≤ M (interval wholly ≤ 0) at any W ≤ 320 |
| R3 (the count fix alone moves the split a little) | F > M at W 224–320, with S_F/S_M in 1.05–1.6 | F ≤ M at ≥ 2 of those 4 W, or the median ratio > 2 |
| R4 (both inputs together move it less than the window alone) | FW < MW at W 224–384 | FW ≥ MW (interval wholly ≥ 0) at any of them |
| **X1 (the excess form helps only once the fast leg queues)** | FWX < FW at W 192 and 224; FWX > FW at W 288, 320 and 384 | FWX > FW (interval wholly above 0) at W 192, or FWX ≤ FW (interval wholly ≤ 0) at W 320 |
| **X2 (the excess form still queues the fast leg)** | s₀,FWX(320) in 21–26 ms (model q₀ 7.7 ms over the 16.5 floor, ±2.5); H(FWX) fails | s₀,FWX(320) ≤ 19 ms, or H(FWX) holds |
| X3 (FWX's split, by W) | S_FWX within ×0.6–1.6 of the FWX row above at W 256–384 | outside at ≥ 2 of those 4 W |
| H0 (no arm feeds before queueing) | H fails for every arm | H holds for any arm |

### 4.6 Secondary registered readout: does the honest window remove source stalls?

- **Round 1** (static and dynamic cells, completed rows): stall rows in M 17/71, F 3/70, FW 3/71, MW 0/72. M's are concentrated in seed 101 (6 of 7 static cells) and in the dynamic cell (8/8).
- **Readout:** `stall2.py`. The stall share per arm, over static cells and over the dynamic cell separately.

| # | prediction | refuted if |
|---|---|---|
| S1 | stall rows in MW (all cells) ≤ 3 % and in M ≥ 8 %; M > MW by one-sided Fisher exact p < 0.05 | MW > 3 %, or M ≤ MW |
| S2 | F, FW and FWX each ≤ 8 % | any > 8 % |

- **Reading:** S1 holding says the honest window removes a source-stall class that main shows. Its mechanism is not claimed; the next step would be one stall timeline per class.
- If M's rate at fresh seeds is below 8 % (round 1's was seed-concentrated), S1 is **NEEDS-MORE-stall-power**, not a refutation.

### 4.7 The decision (scored literally, in this order)

| outcome | condition | what it decides |
|---|---|---|
| UNSCOREABLE | any arm witness fails for M or FW; witness R or I fails; a cell at W 256–384 is UNSCOREABLE for any arm | nothing |
| **INPUTS SUFFICE** | H holds for MW, F or FW | the queue goes with honest inputs; the law stays. Ship the input fixes (the count; the window if it is the arm that holds) |
| **LOAD-TERM FORM** | H fails for MW, F and FW, and holds for FWX | the queue is held by the load term pricing pipe occupancy. Change K05's term to the excess form (with honest inputs); T and the propagation base can stay |
| **LAW BEYOND THE LOAD TERM** | H fails for every arm, including FWX | with honest inputs and the excess form, placement still queues the fast leg before feeding the slow one. What holds it is the propagation price (½ + ε)·ŵ/ref at T = 0.15 (K05's base, K06's T): the next test is T or the base, not the inputs |

- **The model's prediction is LAW BEYOND THE LOAD TERM** (H0 plus X2).
- If X1 holds as well, the excess form moves the split in the predicted direction without removing the queue.

### 4.8 Abort classes

As round 1 (§2.7), plus:
- **STALL** (§4.3), counted and not retried.
- **A port collision:** every concurrent arm in a container gets its own port base (20 000 / 40 000 / 60 000).

### 4.9 Pre-run checks (done before this commit; no row ran)

- **R (release identity): PASS.** `cargo build --release -p raptorpath` (Docker, rust:1-slim-bookworm, fresh target volumes) gives `raptorpath` sha256 `803667165f5c064c7b9f1d706dc38629fa419bb3fc3ef891d5afa2a2407eac77` at both `02cf9213` (main) and `3a94ad8e` (both seams). Log: `r2-identity.log`.
- The test build at `0caab882` (the fix stack with both seams) compiles.
- `score2.py` and `stall2.py` were smoke-tested on the round-1 rows, with FW's rows copied as a stand-in FWX. That output is not a result.

## 5. Round 2, redesigned after review (supersedes §4.4's H and §4.7; committed and pushed before any round-2 row; to be reviewed again before it runs)

### 5.1 Why §4's decision was withdrawn (review, 2026-12-02)

- **H could not hold, by the law's own formula.**
  - The rows report `rtt=` in whole milliseconds, so s₀ ≤ 18.5 means s₀ ≤ 18 ms. That asks for a share S(288) of about 0.133–0.144, which is 90–100 % of the plateau.
  - Under the excess form, s₀ = 18.5 ms gives S ≈ 0.006–0.024 (the review's `fv.py`).
  - So "LAW BEYOND THE LOAD TERM" was the fall-through, not an outcome the data could select.
- **The decision did not name its arms.** "INPUTS SUFFICE" could fire on MW, which still reads main's undercount.
  - A void arm fell through to the next row.
  - "LOAD-TERM FORM" told K05 to change, but the excess seam is a reading of the law, not a fix candidate.
  - R1 was two-way.
  - The scorer did not read witnesses R and I itself.
- **The fluid model's inputs were not the measured ones.**
  - The slow leg's fixed count is additive (I₁ − λ₁s₁ = 7–35 symbols), not 1.6×.
  - The fast leg's count factor is 1.06–1.11 (fixed) and 0.50 (main).
  - R is 35–42, not 25; λ₀ is 9 610–9 830, not 9 538.
- **Kept, with the fixes below:**
  - the five arms and their seams;
  - the void order;
  - the stall class, now split by kind;
  - the pooled control;
  - fresh seeds 201–210.

### 5.2 The primary statistic, locked before any row: W₉₅ against the pooled control, read in round 1's pre-data bands

**The statistic.** W₉₅(X) is the store W at which arm X's median goodput first reaches 0.95 of the pooled control. It is linear interpolation over the static cells, with the control at W 2048 as the last point (`hi.interp_point`).
- **The pooled control** is the median goodput of every goodput-valid W 2048 row of **M, MW, F and FW** (locked in §5.11; n ≈ 40). It needs n ≥ 30. The FWX-included control is printed as a sensitivity.
- **The fraction removed** is r(X) = (W₉₅(M) − W₉₅(X)) / (W₉₅(M) − 272.8). Both W₉₅ and r carry a 90 % interval from a joint bootstrap (2 000 resamples, seeded): rows are resampled within each cell and within the pool.

**Why W₉₅ and not a share crossing.**
1. **Its bands were written before any data.** B = 313.7 and the r bands (≥ 0.7 removes, ≤ 0.3 leaves) were registered in §2.6, on W₉₅, before round 1 ran. A share threshold S★ has no such ground: 0.107 is a round-1 reading, and 0.12 was §4's own operationalisation.
2. **It measures the question.** The question is how much store c8 needs. The share is the mechanism, and it enters the verdict as a witness (§5.5).
3. **On round 1 the two statistics disagree on MW's verdict**, so the choice could not be made by seeing which one "works". The post hoc reading below shows it.

**Post hoc, on round 1's rows under round 2's remedies.** This is labelled post hoc and is not a result (`power2.py`, `power2.out`). It uses the stall void by kind and the pooled control (n = 29, 105.8 Mbit/s).

| arm | W₉₅ [90 %] | r [90 %] | share-crossing analogue r (S★ 0.107 / 0.12) |
|---|---|---|---|
| M | 319.4 [309.0, 347.5] | — | — |
| MW | 289.0 [278.0, 303.1] | 0.65 [0.45, 0.89] | 0.83 / 0.74 |
| F | 316.9 [307.6, 379.0] | 0.05 [−1.08, 0.39] | 0.23 / 0.26 |
| FW | 312.6 [283.8, 330.3] | 0.15 [−0.07, 0.76] | 0.16 / 0.23 |

- **MW is the outcome to watch.** On round 1's rows it sits under B (289 ≤ 313.7), below M, at r = 0.65, just under the 0.7 line.
  - The review read this as MW clearing round 1's bar. On this script, and on the review's own `chk.py` numbers (W₉₅ 289.0 against M's 319.4), r is 0.65: PARTIAL under §5.5, not REMOVES. Which criterion the review meant is an open question for it.
  - MW's call between PARTIAL and REMOVES sits inside its own interval: the n = 10 proxy gives [0.46, 0.87] around 0.65, so the point estimate alone picks the side of 0.7. The scorer prints the straddle with the verdict.
  - Either share crossing would have put it above 0.7.
  - This is why the pre-data W₉₅ bands are the fair choice. It is also why the registration does not let MW's outcome stand for "inputs suffice": MW reads main's count.
- **Power.** The n proxy in `power2.out` draws n rows per cell from round 1's rows. It gives these 90 % ranges of r:

  | n | MW | FW | F |
  |---|---|---|---|
  | 10 | [0.46, 0.87] | [−0.02, 0.52] | [−0.75, 0.28] |
  | 16 | [0.48, 0.84] | [0.01, 0.40] | [−0.50, 0.21] |

  - Beyond n = 10 the width barely shrinks. It comes from interpolating between coarse cells, where M's median sits at 0.950 on the W 320 cell.
  - So n stays at 10 (8 minimum), and the cells **W 272, 304 and 336** are added to bracket every predicted crossing.
  - **Corrected (§5.11):** at round 1's own n (8) FW's interval [−0.07, 0.76] reads NEEDS-MORE-power under §5.5, not LEAVES; only the n = 10 proxy range [−0.02, 0.52] reads LEAVES. So M and FW get a fixed n = 16 at W 272–336 (§5.11), registered now and not triggered by voids.

### 5.3 Cells, seeds, top-ups and voids

**Cells.**
- Static W ∈ {192, 224, 256, 272, 288, 304, 320, 336, 384, 448}, with `RWM_STORE_PATH_POOL` = W/2.
- W 2048 (the control).
- The dynamic law, for the base arms only and report-only.

**Seeds.** 201–210 for every arm and cell.

**Top-up seeds, registered now: 221, 222, 223, 224** (moved from 211–214 in §5.11, since 211–216 are now M's and FW's fixed extension).
- **The trigger.** After the grid, `score3.py topup` reads only the void fields: NO_DATA, the stall kind and the static-store witness. It lists every cell (W) at which any arm has fewer than 8 rows valid for goodput or for share.
- **The run.** Seeds 221–224 then run at those cells **for every arm**, so the arms stay paired on seeds. This covers seed-correlated stalls; round 1's M stalls sat in seed 101 at every W.
- **One round only.** After it, a cell with n < 8 is unscoreable for that arm.

**Void order, applied before any scored field is read.**
1. **NO_DATA:** `[FS] outcome` ≠ `client_ok`.
2. **STALL, by kind** (`stall2.py`; the class of §4.3 is unchanged, only the kind is new). A qualifying run is `src=0` on consecutive client ticks spanning ≥ 2.0 s, at t ≥ 1 s, within the first 90 % of the ticks.
   - **late:** some qualifying run reaches t ≥ 15 s (LATE). A run that straddles 15 s counts as late. **The row is void.**
   - **pre:** every qualifying run ends before t = 15 s. **Only the row's goodput fields are void** (W₉₅, the control). Its LATE share fields stay valid.
   - Round 1 under this split (`stall2.py` on the round-1 rows): 8 pre-LATE (M 6, all seed 101 at W 192–320 and 2048; FW 2, in the dynamic cell) and 15 late (M 11, 8 of them in the dynamic cell; F 3; FW 1). MW had none.
3. **The static-store witness** (C = W on ≥ 95 % of LATE ticks, W ≤ 448). A failing row is void; with more than one failing row, the cell is void.
4. **n per cell and per field** (goodput, share). A field with n < 8 is unscoreable in that cell.

### 5.4 Arms (9), witnesses and scope

| arm | binary (ref) | env | count | window | load term | T |
|---|---|---|---|---|---|---|
| M | `sim-c8-honest-inputs` at `b87dedbc` | none | main | Copa | (I/W)·s | 0.15 |
| MW | same | `RWM_TEST_PLACE_WIN=152.6,95.4` | main | oracle | (I/W)·s | 0.15 |
| MWT30 | same | MW's + `RWM_PLACE_T=0.30` | main | oracle | (I/W)·s | 0.30 |
| MWT60 | same | MW's + `RWM_PLACE_T=0.60` | main | oracle | (I/W)·s | 0.60 |
| F | `sim-c8-honest-inputs-fix` at `b2193de6` | none | fixed | Copa | (I/W)·s | 0.15 |
| FW | same | `RWM_TEST_PLACE_WIN=152.6,95.4` | fixed | oracle | (I/W)·s | 0.15 |
| FWX | same | FW's + `RWM_TEST_PLACE_EXCESS=1` | fixed | oracle | ((I − W)⁺/W)·s | 0.15 |
| FWXT30 | same | FWX's + `RWM_PLACE_T=0.30` | fixed | oracle | ((I − W)⁺/W)·s | 0.30 |
| FWXT60 | same | FWX's + `RWM_PLACE_T=0.60` | fixed | oracle | ((I − W)⁺/W)·s | 0.60 |

**The refs.**
- `b87dedbc` is `3a94ad8e` plus a test-seams echo, and `b2193de6` is `0caab882` plus the same commit, merged (no rebase).
- The echo: at the end of each row, `[PTSEAM] t=<T>` prints `place_temperature()`, the resolved gate placement read, not a re-parse of the env. `[GATES]` prints the gate line.
- It is test-seams and test code only. Witness R is re-checked at `b87dedbc` (§5.10).

**The temperature arms.**
- `RWM_PLACE_T` is read by the release binary (`gates.rs` `place_t`), so these arms need no new seam.
- **The direction is hotter only, and it is the positive control for "law beyond the load term".** If the propagation price (½ + ε)·ŵ/ref at T = 0.15 is what keeps the slow leg unfed until the fast leg queues, a hotter T must feed it sooner.
- K06 points the other way: its law-route derivation gives T* = 0.037–0.072, colder than 0.15. Colder is **not run**. The model predicts it raises W₉₅ (FWX 297, MW 288; `fluid3.out`, model only).
- A REMOVES on a hotter arm is therefore evidence about what holds the queue, not a fix direction. It conflicts with K06 and needs an owner ruling.

**Scope.** These results hold for the gate-off machine only: the shipped placement with no hand-off gate, as `store-coupling.md` R1.4 scopes its own results (`[GATES] RWM_HOFF_GATE=0`, a witness on every row). They also hold only for the static store, Bulk and reliable delivery, at c8 in the simulator.

**Arm witnesses.** If any fails, the arm is UNSCOREABLE (§5.5), and so is every decision line that reads it.

| witness | condition |
|---|---|
| seam W on / off | as round 1 (`[PWSEAM]`); on for MW, FW, FWX and the four T arms |
| seam X on / off | `[PXSEAM] on=1`, calls > 0 on both paths, and the excess non-zero on leg 0 in ≥ 5 % of calls at W ≥ 288 (FWX, FWXT30, FWXT60); `on=0` and calls = 0 elsewhere |
| T echo | `[PTSEAM] t=` equals the arm's T on every row |
| gate-off | `[GATES] … RWM_HOFF_GATE=0` on every row |
| count fix (F, FW, FWX, FWXT30, FWXT60) | at every static W: as round 1 (fast-leg `infl/sout` ≥ 0.6 and ≥ 1.5× M's), **and** the fast leg's count witness k₀ = I₀/(λ₀s₀) in 0.9–1.3 (round 1 read 1.04–1.11) |
| **R: release identity** (read by the scorer from `r2-identity.log`, `r2b-identity.log`) | `raptorpath` sha256 at `02cf9213`, `3a94ad8e` and `b87dedbc` all equal `80366716…2a2407eac77` |
| **I: identity rows** (compared by the scorer) | M W 320 s42 on `b87dedbc`: `-c.log` byte-identical to §1.1's row on `02cf9213` (`fid-rows.tgz`). FW W 320 s101 on `b2193de6`: its client `[DIAG]` lines (cum > 100) byte-identical to round 1's FW row (`reg-rows-FW.tgz`). Round 1's full logs were not kept; the slim tree holds every client tick |

**The excess seam's witness passes without a queue.**
- The fixed count reads I₀ ≈ 1.07·λ₀·16.5 ms ≈ 171 queue-free, against the oracle's W₀ = 152.6. So FWX charges about 2.0 ms on leg 0 with no queue at all (`fluid3.out`).
- The oracle is **not** recalibrated to the count. Doing so would change FW too, and break witness I and the R1/R4 replication.
- Instead the charge is in the model's predictions (k₀ = 1.07), and the scorer reports **I₀/W₀ and the excess-positive share at W 192** for each excess arm.

**Readouts (not voids).**
- The count witness per leg: k_i = I_i/(λ_i·s_i), and the slow leg's additive offset a₁ = I₁ − λ₁s₁, per arm and W.
- The FWX stall rate, a named readout (§5.8).

### 5.5 Per-arm verdict (scored literally by `score3.py`, in this order)

**Global preconditions.** If any of these fails, every arm is UNSCOREABLE:
- witness R;
- witness I;
- M's arm witness;
- the pooled control has n ≥ 30;
- 290 < W₉₅(M) < ∞;
- M's deciding cells have n ≥ 8.

**Deciding cells** of an arm X:
- the two static cells that bracket X's 0.95 crossing on the point estimate, needing n ≥ 8 for goodput;
- W 288 and W 320, needing n ≥ 8 for share (the mechanism comparison).

**Verdict V(X)** for X ≠ M, taking the first rule that applies. **The interval conditions are new.** Round 1 (§2.6) used the bands on the point estimate plus "below M by the bootstrap rule". The conditions on r's interval below were set in this redesign, with round 1's post hoc intervals (§5.2) in view. They are disclosed as such. When r's interval straddles 0.3 or 0.7, the scorer prints that beside the verdict.

| # | verdict | condition |
|---|---|---|
| 1 | UNSCOREABLE | a global precondition fails, X's arm witness fails, a static cell of X is empty or void (W₉₅ undefined), or a deciding cell of X has n < 8 |
| 2 | NEEDS-MORE-grid | W₉₅(X) lies off the grid (below 192 or above 448), or more than 10 % of the bootstrap resamples put W₉₅(X) or W₉₅(M) off the grid. Off-grid resamples are left out of r's interval, which would narrow it, so the dropped share is printed with every verdict |
| 3 | **LEAVES** | r ≤ 0.3, and r's interval lies wholly below 0.7 |
| 4 | OUTSIDE-SET | r > 0.3, but S_X > S_M is not shown at both W 288 and W 320 (90 % bootstrap interval of the median difference wholly above 0): the store moved without the split |
| 5 | **REMOVES** | r ≥ 0.7, r's lower bound > 0.3, and W₉₅(X) ≤ B = 313.7 |
| 6 | **PARTIAL** | r > 0.3, r's interval within (0, 1), and not REMOVES |
| 7 | NEEDS-MORE-power | otherwise |

### 5.6 Decision lines (each reads only the arms it names; every line is printed)

A line that reads an arm whose verdict is UNSCOREABLE or NEEDS-MORE prints **NOT DECIDED (arm, verdict)**. It never falls through to another line.

| line | reads | statement |
|---|---|---|
| D1 | F | the count fix alone removes / partly removes / leaves the spill queue |
| D2 | MW | the honest window removes / partly removes / leaves the spill queue **while placement reads main's count**. Not an inputs-suffice outcome |
| D3 | FW | REMOVES: **INPUTS SUFFICE** (both inputs honest). Otherwise: with both inputs honest, placement partly removes / leaves the queue |
| D4 | FW, FWX | see the outcomes below |
| D5 | MW, FWX | W₉₅(FWX) − W₉₅(MW) with its interval: FWX needs less store (wholly < 0), more (wholly > 0), or not separated |
| D6 (FWX machine) | FW, FWX, FWXT30, FWXT60 | see the outcomes below |
| D6 (MW machine) | MW, MWT30, MWT60 | its own arm-level sentence: **T ON THE WINDOW-ONLY MACHINE** (a hotter arm REMOVES what MW does not) or **T DOES NOT REMOVE IT** there. MW does not test the load term's form, so this line never reads "law beyond the load term" |

**D4 outcomes (the load term's form):**
- **FW REMOVES:** moot, the inputs suffice.
- **FW LEAVES and FWX REMOVES or PARTIAL:** **LOAD-TERM FORM.** Charging pipe occupancy as queue holds all (or part) of the queue under honest inputs. This is a reading of the law, not a fix candidate: a candidate needs its own formula-first derivation and registration.
- **FW LEAVES and FWX LEAVES:** **NOT THE FORM.**
- **FW PARTIAL and FWX REMOVES or PARTIAL**, decided by the interval of W₉₅(FWX) − W₉₅(FW):
  - wholly below 0: **LOAD-TERM FORM (beyond the inputs)**, the excess form removing the rest (REMOVES) or more (PARTIAL);
  - otherwise: **FORM NOT SHOWN beyond the inputs**.
- **Anything else:** OUTSIDE THE REGISTERED SET.

**D6 outcomes on the FWX machine (temperature, the positive control).** The line also reads FW:
- **FW REMOVES:** moot, the inputs suffice.
- **FWX REMOVES:** moot at T 0.15; the T arms are reported.
- **FWX OUTSIDE-SET:** OUTSIDE THE REGISTERED SET.
- **FWX LEAVES or PARTIAL, and a hotter arm REMOVES:** **LAW BEYOND THE LOAD TERM, positive control met.** T, against the propagation price, holds the rest. This is against K06's direction: an owner ruling, not a fix.
- **FWX LEAVES or PARTIAL, and both hotter arms LEAVE or are PARTIAL:** **NOT T EITHER (to 0.60).** The cause is outside this experiment.
- **Anything else:** OUTSIDE THE REGISTERED SET.

`smoke3.py` (`smoke3.out`) drives the scorer with synthetic rows through 15 scenarios and reaches every verdict and every line above. After each scenario it checks that "law beyond the load term" never prints on the MW machine, nor beside INPUTS SUFFICE or a form that holds all of the queue (15 of 15 consistent). The scenarios include:
- a void arm giving NOT DECIDED on exactly the lines that read it;
- M's witness failing, which makes everything UNSCOREABLE;
- a deciding cell with n = 7;
- OUTSIDE-SET;
- NEEDS-MORE-power and NEEDS-MORE-grid;
- an empty FWX cell, which gives UNSCOREABLE;
- FW PARTIAL with FWX PARTIAL, both separated and not.

### 5.7 Predictions (each scored three-way: HOLDS / REFUTED / NOT SHOWN or UNSCORED)

**Source.** `fluid3.py` (`fluid3.out`) supersedes `fluid2.py`. Both regimes are solved as 1-D roots, so a point either closes or is flagged; flagged ('*') points (the slow leg above its link) are not predictions. Its inputs are the measured ones (§5.1):

| input | value | provenance |
|---|---|---|
| R | 38 | measured 35–42 |
| L₀ | 9 700 | measured 9 610–9 830 |
| fast-leg count factor k₀ | 1.07 fixed; 0.50 (M) / 0.54 (MW) main | measured |
| slow-leg count | λ₁s₁ + 15 fixed; × 0.22 / 0.16 main | measured |
| goodput | (λ₀ + λ₁)/11 360 | round-1 W 2048 source rate |

- **Bands** are the min–max over R 35/42, L₀ 9 610/9 830 and a 8/35.
- **Checked against round 1 before use:**

  | arm | model W₉₅ | round-1 post hoc |
  |---|---|---|
  | M | 322.0 | 319.4 |
  | MW | 272.9 | 289.0 |
  | F | 302.8 | 316.9 |
  | FW | 316.3 | 312.6 |

  So the measured W₉₅ lies at the model value plus −3.7 to +16.1.
- **The registered W₉₅ band for an arm the model alone predicts** is its model band widened by that residual: [model_lo − 3.7, model_hi + 16.1].
- **The shares** at W ≤ 320 sit at 0.9–1.25 × round 1's (MW and F over-read at W 288–320).

| # | prediction | HOLDS if | REFUTED if |
|---|---|---|---|
| R1 (replication, M, MW, F, FW) | the share at round 1's 7 cells within max(0.008, 15 %) of round 1's (§3.4) | ≥ 5 cells inside | ≥ 3 scoreable cells outside |
| R2 | MW > M at every W ≤ 320 | shown at every one of them | MW ≤ M (interval wholly ≤ 0) at any |
| R3 | F > M at W 224–320, ratio 1.05–1.6 | shown at all four, ratio in band | not shown at ≥ 2, or ratio > 2 |
| R4 | FW < MW at W 224–384 | shown at all eight | FW ≥ MW (interval wholly ≥ 0) at any |
| W-rep | W₉₅ within round 1's post hoc 90 % intervals: M 309.0–347.5, MW 278.0–303.1, F 307.6–379.0, FW 283.8–330.3 | point inside | the interval wholly outside |
| W-FWX | W₉₅(FWX) in 273.7–304.4 (model 277.4–288.3, central 283.9) | point inside | the interval wholly outside |
| W-T30 | W₉₅(MWT30) in 244.1–270.9 (model 247.8–254.8); W₉₅(FWXT30) in 249.0–281.7 (model 252.7–265.6) | point inside | the interval wholly outside |
| V | MW PARTIAL; F LEAVES; FW LEAVES; FWX PARTIAL or REMOVES (model r 0.71–0.89; with the residual, 0.32–0.98 against M at 319.4); MWT30 and FWXT30 REMOVES | the verdict as predicted | a different scoreable verdict (UNSCOREABLE or NEEDS-MORE: unscored) |
| **X1** (the sharp one: the excess form costs below the crossover and pays above it) | FWX < FW at W 192 and 224, and FWX > FW at W 288, 304, 320 and 336. The model crosses between 224 and 272 (FWX 0.003 / 0.021 against FW 0.018 / 0.032; 0.084 against 0.068 at W 272) | all six shown | FWX > FW at W 192, or FWX < FW at W 304 or 320 (intervals wholly beyond 0) |
| X2 | the excess form shortens the fast leg's queue against FW: s₀,FWX(320) < s₀,FW(320) by the bootstrap rule (model q₀ 4.2 against FW's 7.1 ms), at 20–23.5 ms (model 4.0–5.5 ms over 16.5, plus round 1's integer-ms offset 0.1–1.3) | both | the interval of s₀,FWX − s₀,FW (W 320) lies wholly at or above 0 (FWX queues like FW), or s₀,FWX(320) ≤ 19 ms |
| X3 | S_FWX/model in 0.8–1.25 at W 256, 272, 288, 304 and 320 (model 0.061, 0.084, 0.107, 0.130, 0.151) | ≥ 4 inside | ≥ 3 outside |
| T1 | at T 0.60 the slow leg is fed at once: S(192) ≥ 0.15 for MWT60 and FWXT60 (model 0.182 / 0.171, the slow leg at its capacity share). Their W₉₅ is **not predicted**: the model's points near the crossing are flagged | both ≥ 0.15 | either ≤ 0.12 |

**Predicted outcome.**
- D1 and D3 LEAVE.
- D2 is PARTIAL.
- D4 is **LOAD-TERM FORM**: FWX PARTIAL or REMOVES, while FW LEAVES.
- D5 is not separated or FWX ≤ MW.
- D6 depends on FWX:
  - if FWX is PARTIAL, **the positive control is met** through FWXT30; on the MW machine, MWT30 removes it (T ON THE WINDOW-ONLY MACHINE);
  - if FWX REMOVES, D6 on the FWX machine is moot.
- **This reverses §4.5's predicted LAW BEYOND THE LOAD TERM.** That prediction rested on the H criterion and on the model's old inputs. Both are withdrawn.

### 5.8 Stall readout (registered; not a void beyond §5.3)

- **S1 and S2** are as §4.6: MW ≤ 3 % and M ≥ 8 %, with M > MW by one-sided Fisher p < 0.05; F, FW and FWX each ≤ 8 %.
- **The FWX stall rate is a named readout.** The prediction is ≤ 8 % (S2). If it is above F's and FW's both, the excess form brings stalls of its own: reported, not a verdict.
- **The T arms' stall rates** are reported with their kind, pre-LATE or late.
- **Round 1, by kind:** M 11 late and 6 pre; F 3 late; FW 1 late and 2 pre; MW none.

### 5.9 Budget and run plan

**Rows.**

| part | arithmetic | rows |
|---|---|---|
| base arms | 5 × 12 cells (10 static, 2048, dynamic) × 10 seeds | 600 |
| T arms | 4 × 11 cells × 10 | 440 |
| identity rows | | 2 |
| **total** | | **1 042** |
| top-ups, at most | 9 arms × 11 cells × 4 seeds | 396 |

- Round 1's lost-path and stall classes (about 3 % and 6 % of rows) leave n ≥ 8 in almost every cell. The expected top-up is 0–3 cells, about 36–108 rows.

**Time.** Round 1 ran 288 rows in 37.5 min with 20 concurrent rows on 16 cores, about 7.7 rows/min.
- At 18 concurrent rows (2 per arm), the grid needs about 2.3 h of wall time.
- A worst-case top-up adds about 50 min.
- The VM is not used.

**Launch.**
- Both containers run `dcargo.sh` with `DRUSTFLAGS="--cfg tokio_unstable"` (the sim tests need it) and a fresh target volume each, removed after.
- **Container m** (`b87dedbc`): arms M, MW, MWT30, MWT60, with port bases 20 000 / 22 000 / 24 000 / 26 000 (all below 32 768, §5.11).
- **Container f** (`b2193de6`): arms F, FW, FWX, FWXT30, FWXT60, with port bases 20 000 / 22 000 / 24 000 / 26 000 / 28 000. Containers have separate network namespaces.
- Each arm runs `rows.sh <arm> "<cells>" "201 … 210" "<env>" 2 <port base>`, with cells `192 224 256 272 288 304 320 336 384 448 2048` plus `dyn` for the base arms.
- After the grid: the identity rows `rows.sh idM "320" "42" "" 1` (m) and `rows.sh idFW "320" "101" "RWM_TEST_PLACE_WIN=152.6,95.4" 1` (f).
- Then `score3.py topup`. Then, at the listed cells, seeds `221 222 223 224` for every arm.
- Rows are slimmed (`slim.py`, which now keeps `[PXSEAM]`, `[PTSEAM]` and `[GATES]`) and tarred with `--owner=0 --group=0 --numeric-owner`.
- **Scoring:** `score3.py score <rows> --idm <new -c.log> <fid -c.log> --idfw <new -all.log> <round-1 slim -all.log>`, output to `reg3.out`.

### 5.10 Pre-run checks (done before this commit; no round-2 row ran)

**Amended before any row, after a review of `4b9c2702`.** The changes:
- D6 on the MW machine has its own sentence;
- D4 decides FW PARTIAL with FWX PARTIAL;
- an empty cell is UNSCOREABLE;
- the dropped-resample share is bounded;
- the straddle is printed;
- X2 is scored against FW;
- the fixture run was added.

- **Witness R at `b87dedbc`: PASS.** `cargo build --release -p raptorpath` (Docker, fresh target volume) gives `raptorpath` sha256 `803667165f5c064c7b9f1d706dc38629fa419bb3fc3ef891d5afa2a2407eac77`, the same as at `02cf9213` and `3a94ad8e` (`r2b-identity.log`; the scorer reads it).
- **Both test binaries build** with `--cfg tokio_unstable`: `b87dedbc` (M arms) and `b2193de6` (F arms).
- **The echo, on smoke rows** (`r2b-smoke.log`): 20 MB, seed 999 (outside the registered set), only the echo lines read, the rows then deleted; not data.
  - On both binaries: `[PTSEAM] t=0.15` with no env, `t=0.6` with `RWM_PLACE_T=0.60`.
  - On `b2193de6` with `RWM_PLACE_T=0.30` plus both seams: `t=0.3`, `[PWSEAM]` set on every call, `[PXSEAM] on=1`.
  - `[GATES] … RWM_HOFF_GATE=0` and one `[GATES]` line per row everywhere.
  - So the override reaches the gate in the child process, and the witnesses read what behaviour used.
- **Witness I's comparators were exercised:** `score3.witness_i` returns PASS on identical files and FAIL on a different seed's, and witness R's parser reads all three refs.
- **`smoke3.py`:** every verdict and decision line is reachable (§5.6).
- **`fixture3.py` → `fixture3.out`:** `score3.py topup` and `score` run end to end on real-format files. This is **not a result.**
  - The fixture is round 1's slim rows put in round 2's layout: the nine arms filled from round 1's four, cells 272/304/336 cloned from 256/288/320, and the echo lines appended.
  - It exercises `hi.py`, `stall2.py`, witnesses R and I, the arm witnesses and the bootstrap.
  - With 8 seeds, M's W 384 cell has n = 6, so every verdict reads UNSCOREABLE through the global precondition, as registered.
- **`power2.py`:** post hoc, labelled (§5.2).
- **`fluid3.py`:** the model check against round 1 (§5.7).
- **Superseded:**
  - `score2.py` by `score3.py`;
  - `fluid2.py` / `fluid2.out` by `fluid3.py` / `fluid3.out`;
  - `pred2.py` stays as round 1's per-tick law check.
- **Changed before any row:**
  - `stall2.py` now returns the stall kind (the class itself is unchanged);
  - `hi.py` now reads k, a₁, `[PTSEAM]` and `[GATES]`;
  - `slim.py` keeps the new lines.

### 5.11 Changes after the second review (one commit, before any round-2 row)

The second review (Fable, 2026-12-03) cleared the run after these changes. It confirmed MW on W₉₅ at r = 0.65 as PARTIAL and kept W₉₅. It read the 97 % leg-1 excess in the smoke rows as the deep-queue regime, which does not undermine FWX.

**Decision lines.**
- **D4, FW LEAVES branch.** LOAD-TERM FORM needs W₉₅(FWX) − W₉₅(FW) wholly below 0; otherwise it reads **FORM NOT SHOWN**. FWX's straddle note is carried onto the line.
- **D6, LAW BEYOND THE LOAD TERM** (and the MW machine's line) needs W₉₅(hot) − W₉₅(base) wholly below 0 for the removing hot arm. Otherwise it reads **HOTTER T NOT SEPARATED**. The base arm's straddle note is carried onto the line.
- **D6 gating.**
  - The positive branch fires on **any scoreable hot arm that REMOVES**, even if the other hot arm is unscoreable.
  - "NOT T EITHER" (and "T DOES NOT REMOVE IT") needs both hot arms scoreable.
  - Otherwise the line prints NOT DECIDED.

**The verdict (§5.5).**
- **A crossing between W 448 and the control W 2048 is off the grid:** NEEDS-MORE-grid, in the point estimate and in every resample. Before, the scorer interpolated it (for example to 1510, bracket [448]) and could read it as LEAVES. W₉₅(M) must lie in (290, 448].
- **r ≥ 0.7 with r's lower bound ≤ 0.3 is NEEDS-MORE-power**, not PARTIAL. The rule now sits in one function, `score3.classify`, tested by a table in `smoke3.py` (scenario 17).

**Seeds and the control.**
- **Fixed n = 16 for M and FW at W 272, 288, 304, 320 and 336:** seeds 211–216 run there in addition to 201–210. This is registered now and not triggered by any void. The other arms stay at n = 10.
- **Top-up seeds move to 221–224.**
- **The control pool is locked to M, MW, F and FW** (n ≈ 40). The FWX-included control and the W₉₅ at it are printed as a sensitivity.

**Smaller changes.**
- W-rep's M band is round 1's post hoc interval, 309.0–347.5 (`power2.out`).
- Port bases are moved below 32 768.

**A registered readout for leg 1.** Per excess arm (FWX, FWXT30, FWXT60) and W, the share of LATE ticks with I₁ > W₁ = 95.4 (`hi.py` field `x1`). `[PXSEAM]` counts calls over the whole row, so it cannot show this. Reported, not scored.

**Storage.**
- The full slim tars (about 100 MB) are kept in the scratchpad, not committed.
- The repository gets a **re-scoring extract** (`extract.py`): per row, the client `[DIAG]` ticks reduced to the fields `hi.py`, `stall2.py` and `score3.py` read; the `[C8CONV-S]` counters; the seam and gate echoes; and `-drv.out`. It is tarred `--owner=0 --group=0 --numeric-owner` and compressed with xz, and its sha256 is stated with the results.
- Checked on round 1's 288 slim rows: `hi.py` prints the same output on the extract as on the slim tree, apart from the order of its NO_DATA lines, and `stall2.py` prints identical output. Round 1's rows give 1.8 MB, so round 2 is expected at about 7–8 MB.

**Run plan (supersedes §5.9's launch lines where they differ).**
- **Container m** (`b87dedbc`):
  - M, MW, MWT30 and MWT60 on the grid, with seeds 201–210, P = 2 and port bases 20 000 / 22 000 / 24 000 / 26 000;
  - alongside, M at W 272–336 with seeds 211–216 (port base 28 000, `rows.sh` tag `Mx`);
  - alongside, the identity row M W 320 s42 (port base 30 000).
- **Container f** (`b2193de6`):
  - F, FW, FWX, FWXT30 and FWXT60 on the grid, with port bases 20 000 / 22 000 / 24 000 / 26 000 / 28 000;
  - alongside, FW at W 272–336 with seeds 211–216 (port base 30 000, tag `FWx`);
  - alongside, the identity row FW W 320 s101 (port base 31 000).
- `rows.sh` gained a 7th argument, the tag, which names its build log, binary copy and job list. With it, one arm can run two invocations at once; the row file names are unchanged.
- Then `score3.py topup`, and the top-up seeds 221–224 if any cell needs them.
- **Rows:** 1 042 plus 60 fixed extension rows.

## 6. Round 2 results (scored against §5 as registered, with §5.11)

### 6.1 Timeline and what ran

| when (UTC) | what |
|---|---|
| 23:22:02 | Registration final: `f1a799d9` committed (pushed 23:22:06). |
| 23:22:43 | A first launch was stopped within seconds, before any row ran. A shell setting had emptied the source tree; the containers were removed. |
| 23:23:25 | Relaunch: containers `m2` (`b87dedbc`) and `f2` (`b2193de6`), each running `run-m.sh` / `run-f.sh` unchanged. |
| 23:34:12 | First row done (after cold builds). |
| 01:22:51 | Grid done: 1 102 rows. 19 of them hit the virtual-time limit (`rc=101`) and are NO_DATA. |
| 01:25–01:34 | Top-up round (one, per §5.3), run by `topup-m.sh` / `topup-f.sh`: 72 rows. |

- **Binaries.** Every row's binary is one sha per container: `ae92686f…` (m), `567ae4cf…` (f) (`r2-done-*.txt`).
- **Top-up.** `topup.out` listed cells 256 and 2048 (M 256 and FWXT30 2048 had n = 7). Seeds 221–224 ran there for every arm. Afterwards `topup2.out` still lists 256, because FW's 256 cell is VOID (below). It was not re-run: §5.3 allows one round only.
- **Added after rows existed.** `topup-m.sh` and `topup-f.sh` (mechanical, per §5.3), plus `posthoc3.py` and `halving3.py`, both post hoc. In `score3.py`, one print loop now iterates in sorted order; its output had depended on the hash seed. No rule changed.
- **Data.**
  - The committed re-scoring extract `r2-extract.txz` is 7.7 MB, sha256 `adf24f700f443fd2c42ff956997df85fff06cd2d211e9eede70013e7d205743d`, tarred `--owner=0 --group=0 --numeric-owner`.
  - Its `rows/` hold the grid and top-up rows. Its `ident/` holds the four witness-I inputs: new idM and fid `-c.log`; new idFW and round-1 FW W 320 s101 `-all.log`, reduced.
  - `score3.py score` on the extract prints `reg3.out` exactly. The one difference is the two identity rows in the stall table, which the extract keeps in `ident/`.
  - The full slim tars are not committed.

### 6.2 Witnesses

- **R (release identity): PASS.** `02cf9213`, `3a94ad8e` and `b87dedbc` all give sha `803667165f5c`.
- **I (identity rows): PASS.**
  - The new idM W 320 s42 `-c.log` is byte-equal to the fidelity run's.
  - The new idFW W 320 s101 client `[DIAG]` lines equal round 1's.
- **Arm witnesses: PASS for all 9 arms** (seam W, seam X, T echo, gate-off, count).
- **Pooled control: 106.11 Mbit/s, n = 50** (M/MW/F/FW). With FWX included it is 106.36 Mbit/s, n = 64, and no W₉₅ moves by more than 2.7.

### 6.3 Per-arm verdicts (registered)

| arm | W₉₅ [90 %] | r [90 %] | verdict |
|---|---|---|---|
| M | 324.8 [318.8, 336.9] | — | — |
| MW | 298.8 [286.4, 305.7] | 0.50 [0.42, 0.77] | **PARTIAL** (interval straddles 0.7) |
| F | 322.2 [316.2, 330.8] | 0.05 [−0.08, 0.23] | **LEAVES** |
| FW | undefined | — | **UNSCOREABLE**: the W 256 cell is VOID (§5.3 step 3) |
| FWX | 299.2 [296.6, 307.0] | 0.49 [0.38, 0.58] | **PARTIAL** |
| MWT30 | 305.4 [297.4, 315.5] | 0.37 [0.16, 0.57] | **PARTIAL** (straddles 0.3) |
| MWT60 | 319.0 [314.7, 340.8] | 0.11 [−0.23, 0.28] | **LEAVES** |
| FWXT30 | 299.9 [293.4, 304.4] | 0.48 [0.42, 0.64] | **PARTIAL** |
| FWXT60 | 304.3 [300.8, 308.8] | 0.39 [0.33, 0.51] | **PARTIAL** |

**Why FW is unscoreable.** Two of FW's W 256 rows fail the static-store witness: s209 (capw 0.47) and top-up s221 (0.47). Neither has a stall kind. By §5.3 step 3, more than one failing row voids the cell. With a static cell empty, W₉₅(FW) is undefined, and §5.5 reads UNSCOREABLE. The failure is an event in the engine (§6.6); the scorer behaved as registered.

> **Qualifier (2026-12-03, `quinn-bhat.md`).** "An event in the engine" falls: s209 and s221 lost leg 0 through the ProbeRtt chain,
> which needs the sim's 1 ms-clock b̂. FW's UNSCOREABLE stands as scored; the voided cell is the artifact.

### 6.4 Decision lines (registered)

- **D1 count fix alone (F):** the count fix alone **leaves** the spill queue.
- **D2 window alone (MW):** the honest window **partly removes** the spill queue while placement reads main's count. This is not an inputs-suffice outcome.
- **D3 both inputs honest (FW):** **NOT DECIDED** (FW UNSCOREABLE).
- **D4 load-term form (FWX against FW):** **NOT DECIDED** (FW UNSCOREABLE).
- **D5 FWX against MW:** W₉₅(FWX) − W₉₅(MW) = 0.4 [−3.5, 14.5]: **not separated.**
- **D6 on the FWX machine (positive control):** **NOT DECIDED** (FW UNSCOREABLE).
- **D6 on the MW machine:** **T DOES NOT REMOVE IT** on the window-only machine (to 0.60).

**The experiment's question is not answered.** It asked whether honest placement inputs fix the fast-leg queue at c8, or whether placement's law must change. That reading is D3/D4, and FW is unscoreable.

What does stand:
- Neither input alone removes the queue: F leaves it, MW removes part.
- The excess form on honest inputs (FWX) removes part and is not separated from MW.
- Hotter T does not remove the queue on either machine.

### 6.5 Predictions (registered, three-way)

| prediction | result |
|---|---|
| R1 M, MW, F, FW | HOLDS (FW on 6 scoreable cells) |
| R2 MW > M at W ≤ 320 | HOLDS |
| R3 F > M at 224–320, ratio 1.05–1.6 | NOT SHOWN (not shown at 224; ratio 1.22) |
| R4 FW < MW at 224–384 | NOT SHOWN |
| W-rep M, MW, F | HOLDS |
| W-rep FW | NOT SHOWN |
| W-band FWX | HOLDS |
| W-band MWT30 (244.1–270.9) | **REFUTED** (305.4) |
| W-band FWXT30 (249.0–281.7) | **REFUTED** (299.9) |
| V MW PARTIAL, F LEAVES, FWX PARTIAL/REMOVES | HOLDS |
| V FW | UNSCORED |
| V MWT30 REMOVES, V FWXT30 REMOVES | **REFUTED** (both PARTIAL) |
| X1 crossover, X2 s₀ ordering, X3 S_FWX/model, T1 | HOLDS |
| S1 (stall rate M vs MW) | **REFUTED** (0.155 vs 0.056, p = 0.006) |
| S2 (F, FW, FWX stall rates) | **REFUTED** |

> **Qualifier (2026-12-03, `quinn-bhat.md`).** The stall rates behind S1 and S2 are simulator rates: near-mark stalls follow quinn's
> 4–6 datagram ProbeRtt window, which the VM does not have. They are not VM predictions.

**The temperature arms did not act as the intended positive control.**
- Hotter T raises the share monotonically: at W 192, S rises from 0.044 (MW) to 0.090 (MWT30) and 0.160 (MWT60).
- Yet W₉₅ gets worse at T 0.60 on both machines: MWT60 319.0 against MW 298.8, and FWXT60 304.3 against FWX 299.2.
- At T 0.60 the share is flat in W (≈ 0.165 at every W): placement no longer tracks the queue, and goodput at low W falls (gp/ctl 0.70–0.72 at W 192).
- The fluid model's T predictions (§5.7) are refuted at both temperatures.

**Leg-1 LATE readout (§5.11; reported, not scored).** The share of LATE ticks with I₁ > W₁ = 95.4:
- FWX: 0.00 at W 192 rising to 0.38 at 320 and 0.99 at 448.
- FWXT60: already 0.46 at W 256.

So below W ≈ 300 the excess form's leg-1 term is mostly zero on FWX; the 97 % of the smoke rows is the deep-queue end of this curve.

**M's dynamic cell has n = 1** for goodput (9 of 10 rows are late stalls). It is not scored by any rule.

### 6.6 Finding: the store window halves on a 10 s grid (post hoc readout, `halving3.py`)

> **Erratum (2026-12-03, `leg-liveness.md` §2.1 and §3.4).**
> - The "leg 1" rows below are leg-0 stalls. In round 2 (M W 224 s202, M W 256 s202, MW W 224 s210, FW W 256 s204,
>   FWX W 288 s201) and in round 1 (F W 320 s107, F W 384 s108), leg 0 stalls at a 10 s mark 11.5–14.0 s before
>   the onset.
> - `lostpath3.py` takes the latest floor entry on either leg, and leg 1's 5 400 B floor recurs during the
>   collapse, so it printed leg 1.
> - Corrected tally: round 2, 37 of 40 rows at a mark, 3 off the grid; round 1, 3 of 3 on leg 0.
> - The ProbeRtt window is max(0.75·b̂·RTT_min, 4·MTU) (quinn-proto `bbr/mod.rs:275`), not exactly 4 × MTU. The
>   b̂ it implies on leg 0 (about 10 Mbit/s) is an open defect.

> **Qualifier (2026-12-03, `quinn-bhat.md`).** That defect is diagnosed: on the sim's 1 ms clock quinn's b̂ is one packet per ms, and
> the chain below is a simulator artifact (VM: 0 leg deaths in 474 stock-quinn c8 rows). The halvings and the
> near-mark stall rates of this section fall as VM predictions; 120 of 148 round-2 silences ≥ 1 s are near a mark.

**The event.**
- In 40 static rows of round 2 (23 that survive the earlier voids, plus rows NO_DATA or stalled), the store window C leaves W during LATE.
- In most of them it drops to exactly W/2, with O = C. Since W/2 is the static path pool (`RWM_STORE_PATH_POOL`), C most likely falls to the pool, but that is not shown.
- Often it never returns.

**Its timing.**
- The onsets cluster at t = 22.2, 32.2, 42.2, 52.2 and 62.2 s (29 of 40 within 0.3 s of 10 k + 2.2 s).
- `src` dips at the onset tick.
- FW W 256 s209 and s221, two different seeds, both halve at exactly t = 52.2 s.

This is a scenario-timed engine event, not noise. The rows are deterministic per seed: idM reproduced byte-equal.

**How often.**

| arm | M | MW | F | FW | FWX | MWT30 | MWT60 | FWXT30 | FWXT60 |
|---|---|---|---|---|---|---|---|---|---|
| rows | 6 | 1 | 1 | 7 | 5 | 4 | 7 | 5 | 4 |

- Round 1 had 3 such rows in 288 (`halving3-r1.out`).
- Round 1's F W 320 s107, the row that voided round 1's deciding cell, is the same event: onset 24.2 s, C to W/2.
- So the event voided a deciding cell in both rounds.

**Diagnosis (added after the coordinator's review, corrected after the third review; host-side, from the kept full rows and a traced re-run).** The halving is the **lost-path class**: one leg is declared dead, and the pooled store cap loses that leg's pool.

**The cap.**
- The static store is the pooled cap with `RWM_STORE_PATH_POOL` = W/2 per live path (`rows.sh`). It reads n_live from `live_paths()`, i.e. paths with `active` set (`net/sender_phases.rs`).
- With two live paths C = W; with one, C = W/2.
- `np_act` in `[DIAG]` is a saturation-filtered count, not this one.

**Engine facts, verified in code at `b2193de6`.**
- `DEAD_PATH_TIMEOUT` = 6 s (`net/mod.rs:500`), checked on the 2 s report tick (`net/tasks/report.rs`, `report_tick_tx`).
- PathReports and pings go only on live paths ("one per LIVE path").
- A path is reactivated only by an arrival on it (`touch_path_at`, `scheduler/mod.rs`). So a path dead at both ends stays dead: neither end sends on it the traffic that would revive it at the other.

**The transport controller.**
- The rows ran quinn's **stock BBR**, main's default: no `RWM_QUIC_CC` and no `[QCC]` line.
- `qcwnd` in `[DIAG]` is that controller's window. Its ProbeRtt is entered when the 10 s min-RTT timer expires: `quinn-proto-0.11.14/src/congestion/bbr/mod.rs:212–216`, `is_min_rtt_expired`.
- (`transport/bbr_rs.rs` is a different controller with no such timer. An earlier version of this section attributed the timer to it, wrongly.)
- In ProbeRtt the window reads exactly 4 × MTU, and the MTU varies by row (5 400–7 602 B: 5 701, 6 651, 7 602 …). That 4 × MTU is **observed, not explained** from quinn's source here.

**Reproduction (traced on 2 rows).**
- FW W 256 s209 and s221 were re-run on `b2193de6` plus a diagnosis-only tracing subscriber in the sim child (`diag-tracing.patch`, committed here; the local branch is deleted), with the original ports and env.
- Both rows' client `[DIAG]` lines are byte-identical to the scored rows.
- With the engine's warnings visible, both rows log "path timed out — marking inactive path_id=0" twice: at 48.1 s (the server's report tick, phase .113) and at 52.1 s (the client's, phase .134).
- `trace-excerpt.txt` holds both rows' warning and error lines and their leg-0 wire trace from 40.15 s.

**The chain, FW W 256 s209** (leg 0 = the 100 Mbit/s fast leg; s221 is the same within 0.1 s):
1. **40.2 s.** Leg 0's BBR enters ProbeRtt, as it does at every 10 s mark (10.2, 20.2, 30.2, 40.2 s), and its window drops to the 4 × MTU floor (5 701 B). It normally leaves within about 0.3 s.
2. **40.27–40.44 s.** With only a few datagrams in flight on leg 0, one Gilbert-Elliott loss run takes all of them; the last delivery is at 40.444 s. With no ACKs, the transport sends PTO probes at doubling intervals (16, 47, 94, 188, 376, 752, 1 503, 3 006, 6 012 ms). The loss chain advances per datagram, so a run of a few datagrams lasts more than 12 s of virtual time and every probe is lost. This is the full-store study's lost-path mechanism: a sim loss chain holding a probing sender in one loss run.
3. **48.1 s.** The server has received nothing on path 0 for more than 6 s and marks it inactive. It then stops sending PathReports on it.
4. **52.1 s.** The client's last report on path 0 is now more than 6 s old, so it marks path 0 inactive: n_live = 1 and C = 128.
5. **Afterwards.** A probe at 64.5 s is lost too. The path-0 connection ends at 70.45 s (quinn idle timeout, `TimedOut`), 30 s after the last delivery.

So the onset sits 12.0 s after a 10 s ProbeRtt mark: 10k + 0.2 s + about 6 s + about 6 s, landing on the 2 s report grid. That is the 10k + 2.2 s clustering.

**Across all halving rows** (`lostpath3.py` on the kept full logs, `lostpath3.out` and `lostpath3-r1.out`). The floor state is qcwnd < 9 000 B; each row's own floor is printed. An earlier version used a fixed ≤ 6 000 B threshold, which missed rows whose floor is higher. Of round 2's 40 rows:

| what the row shows before its onset | rows |
|---|---|
| **Exact chain:** leg 0 enters the floor at a 10k + 0.2 s ProbeRtt mark, onset 11.8–12.0 s later, leg-0 in-flight frozen from the onset (both FW W 256 rows among them) | **27** |
| Leg 0 at a 10k + 0.2 s mark, onset 14.0 s later (one report tick later) | 5 |
| Leg 0 entering the floor off the 10 s grid (2.7–13.4 s before the onset) | 3 |
| Leg 1 entering its floor (5 400 B) 1.0–11.5 s before the onset; not on a 10 s mark, mechanism not shown | 5 |

- Every halving row has a floor-state entry before its onset.
- **Round 1:** FW W 288 s108 is the exact chain (7 602 B at 10.2 s, onset 22.2 s). The other two rows, F W 320 s107 (round 1's voided deciding cell) and F W 384 s108, are leg-1 entries 8.2 and 2.0 s before.
- Not shown: why FW and FWX lose a leg more often than MW. A leg holding fewer datagrams when ProbeRtt starts is the obvious candidate.

**The VM.**
- `vmsweep.py` (the review's) reads the 39 stored c8-100 MAIN client logs on main. A leg's qcwnd is below 9 000 B on 10 of 558 ticks at t ≥ 5 s, in 5 rows, and there are no "marking inactive" lines.
- Those logs may not carry the warning at all: the sim child has no subscriber, and the VM's log level is not checked here. So the VM shows the floor state, but neither shows nor excludes the lost path.
- **VM sessions that use the pooled cap should carry the static-store witness.**

**Status.** This is an engine and sim-scenario mechanism (quinn BBR ProbeRtt × per-datagram GE loss × PTO backoff × the 6 s dead-path timer on both ends), not an artefact of the scorer. Under §5.3 the void stands as registered.

### 6.7 Post hoc sensitivity: FW with the cell-void rule lifted (not a result)

`posthoc3.py` reruns `score3.py` with one change: a cell keeps its rows that pass the static-store witness, even when more than one row fails. The only cell this changes is FW W 256, which goes from n = 0 to n = 11. That cell lies far below FW's crossing (304–320). `posthoc3.out`:

- **FW:** W₉₅ 318.7 [313.1, 329.7], r = 0.12 [−0.02, 0.28]: would read LEAVES.
- **D3** would read "with both inputs honest, placement leaves the spill queue".
- **D4** would read LOAD-TERM FORM (part): W₉₅(FWX) − W₉₅(FW) = −19.5 [−27.2, −13.0].
- **D6 (FWX machine)** would read NOT T EITHER.
- Every other arm's verdict is unchanged.

**This is not a decision.** The registered rule makes FW unscoreable. Whether to re-register the cell-void rule (for example, to treat the halving as its own void class) and rescore, or to rerun FW W 256, is an owner/coordinator call.

### 6.8 Files

- **Scorer output:** `reg3.out` (registered score) and `posthoc3.out` (post hoc).
- **Top-up and readouts:** `topup.out`, `topup2.out`, `halving3.out`, `halving3-r1.out`.
- **Run records:** `r2-done-{m2,f2,m3,f3}.txt` (per-row rc, time, binary sha) and `r2-run-*.log` (container start and end).
- **Data:** `r2-extract.txz` (re-scoring extract).

## 7. Replacement for the void FW W 256 cell (registered before any replacement row)

**Why.**
- FW is UNSCOREABLE only because its W 256 cell is VOID (§6.3).
- The coordinator's decision: do **not** change the void rule after seeing results, since that would steer the verdict.
- Instead, the void cell is replaced once, with fresh seeds, under unchanged rules. §6.6 shows the void's rows are the lost-path class (a leg declared dead after a ProbeRtt episode meets a loss run). That is stated here and changes no rule.

**What runs.**
- Arm FW, binary `b2193de6` (the same sha `567ae4cf…` as §6), env `RWM_TEST_PLACE_WIN=152.6,95.4`, static W 256 (`RWM_STORE_PATH_POOL=128` by `rows.sh`).
- **Seeds 231–240** (n = 10, as every grid cell), P = 2, port base 20 000 (`replace7.sh`), in Docker, container label `r7`.
- No other cell or arm runs.

**Rules, unchanged from §5.3–§5.7 and §5.11.**
- The same void order: NO_DATA, then STALL by kind, then the static-store witness. More than one witness-failing row voids the cell.
- The same per-field n ≥ 8.
- The same top-up rule, one round only: if `score3.py topup` then lists FW at W 256, seeds 241–244 run there (`topup7.sh`). They run for FW only, since the replacement covers one arm's cell. That is a forced deviation from "every arm", stated here.
- The same scorer: `score3.py`, unmodified since `41224f03`.
- The same pooled control, from §6's W 2048 rows.

**How it is scored.**
- The scoring tree is the §6 extract's `rows/` with FW's W 256 rows removed (file names `def-FWW256-s2*`, seeds 201–210 and 221–224), plus the replacement rows, slimmed and extracted the same way.
- `score3.py score <tree> --idm … --idfw …` runs on it, with the same identity inputs as §6. Output: `reg7.out`.
- Every other arm's cell is byte-for-byte what §6 scored. Only FW's W 256 cell and anything that reads FW change.

**If the replacement cell voids again** (more than one witness-failing row, or n < 8 after its one top-up round):
- FW stays **UNSCOREABLE**, and D3, D4 and D6 (FWX machine) stay **NOT DECIDED**.
- There is no second replacement.
- At FW's static-cell rate of the halving in §6 (7 of 146 rows), P(more than one of 10 fails) is about 9 %.

**Prediction for FW (registered now, from §6.7's post hoc only as a reading, not as data).** The replacement cell's gp/ctl is near 0.89, which leaves W₉₅(FW) essentially where §6.7 put it (about 319). FW would then read LEAVES, D3 "with both inputs honest, placement leaves the spill queue", D4 LOAD-TERM FORM (part), and D6 (FWX machine) NOT T EITHER. FW's W 256 cell lies far below its crossing (304–320), so this prediction is weak by construction: it says the replacement can decide, not what it adds.

### 7.1 Replacement result (scored by `score3.py` as registered in §7)

**Timeline.**
- §7 was committed as `90ff7d3a` at 02:04:26Z (pushed at once).
- Replacement rows ran 02:04:59–02:09:56Z (`r7-run.log`, `r7-done.txt`); the first row finished at 02:06:11Z.
- All 10 rows completed (`rc=0`).

**A deviation, with its witness.**
- The binary's sha is `3e6e59ca…`, not §6's `567ae4cf…`. It is the same source ref (`b2193de6`), but it was built in the diagnosis container's target volume, so the build was not byte-reproducible there. I registered "the same sha", and that did not hold.
- **`reg7.out`'s witness I covers §6's identity rows**, run under the old binary `567ae4cf…`.
- **The replacement binary is covered by a separate artefact.** The identity row FW W 320 s101, re-run with `3e6e59ca…` on §6's port and env (`id7.sh`), gives a `-c.log` (`r7-idFWW320-s101-c.log`, committed) byte-equal to §6's: both sha256 `b192155f…8c92` (`r7-identity.txt`).

**The replacement cell.**
- FW W 256, seeds 231–240: n = 10 for goodput and share, no witness-failing row, no stall, no NO_DATA.
- `topup7.out` lists no cells, so no top-up ran. The cell is not VOID.
- gp/ctl at 256 is 0.890; §7 predicted about 0.89.

**Scoring.** `reg7.out` scores the §6 extract with FW's W 256 rows (seeds 201–210 and 221–224) replaced by these. Witness R, witness I and all 9 arm witnesses PASS. The pooled control is unchanged (106.11 Mbit/s, n = 50).

- **FW: W₉₅ 318.7 [312.7, 329.8], r = 0.12 [−0.02, 0.28]: LEAVES.**
- Every other arm's W₉₅ and verdict is unchanged from §6.3. Their bootstrap intervals move in the last digit, because the resampling stream now also draws FW's cells.

**Final decision lines:**
- **D1 count fix alone (F):** the count fix alone **leaves** the spill queue.
- **D2 window alone (MW):** the honest window **partly removes** the spill queue while placement reads main's count. This is not an inputs-suffice outcome.
- **D3 both inputs honest (FW):** **with both inputs honest, placement leaves the spill queue.** Honest inputs are not enough.
- **D4 load-term form (FWX against FW):** **LOAD-TERM FORM.** Charging pipe occupancy as queue holds part of the queue under honest inputs: W₉₅(FWX) − W₉₅(FW) = −19.5 [−27.2, −12.5]. This is a reading of the law, not a fix candidate. FWX itself is PARTIAL (r 0.49 [0.38, 0.58]), so the excess form removes part, not all.
- **D5 FWX against MW:** W₉₅(FWX) − W₉₅(MW) = 0.4 [−3.6, 13.7]: not separated.
- **D6 on the FWX machine (positive control):** **NOT T EITHER (to 0.60).** Neither the excess form nor a hotter T removes the queue, so the remainder's cause is outside this experiment.
- **D6 on the MW machine:** T does not remove it on the window-only machine (to 0.60).

**FW's predictions.**
- R1 FW HOLDS (7 of 7 cells).
- R4 (FW < MW at 224–384) HOLDS.
- W-rep FW HOLDS (318.7 within 283.8–330.3).
- V FW (LEAVES) HOLDS.
- The other predictions read as in §6.5.

**Answer to the experiment's question.**
- At c8, honest placement inputs (in_flight and cwnd) do not fix the fast-leg queue: FW leaves it.
- The load term's form holds part of it: the excess form needs W₉₅ about 19.5 lower.
- The rest is held by something outside the inputs, the load-term form and the temperature.

So placement's law needs changing, and the form of its load term is one identified part of that. It is not the whole answer. The temperature arms were not a working positive control (§6.5), so "outside this experiment" is a bound, not a location.

§6.7's post hoc reading matched this registered result, but it was not used to reach it.

**Qualifiers.**
- **Simulator only, c8 only.** No VM row was run; the scenario is c8's two-leg model (§5.4).
- **No arm reached r ≥ 0.7, and the positive control failed** (§6.5: hotter T made W₉₅ worse). So "the rest" above is only the distance between W₉₅ and the 272.8 reference. No placement change is shown able to close it.

**Reviewer's note (post hoc, labelled; Fable's third review; not a result).** MW is PARTIAL while FW LEAVES and FWX ≈ MW. That suggests the count fix cancels the honest window's gain unless the load-term form changes with it.
