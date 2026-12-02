# sim-c8-honest-inputs: does the c8 fast-leg queue go with honest placement inputs, or does placement's law need changing? (registered simulator experiment, 2026-12-02)

Node: `place-defect-spill-queue`. Background: `store-coupling.md` (the spill queue), ledger K05/K06 (`ledger-wave/K.md`), `inflight-count.md` (E15, branch `inflight-fix` 8082d61a).
Status: §1 fidelity pass clause (written and committed before any fidelity row was read; amended once before any row existed: the store knob, the first launch with `RWM_STORE` was stopped during its build); §1.1 fidelity result: PASS; §2 registration, committed and pushed before its first row; §3 results: decision UNSCOREABLE (one deciding cell VOID by its witness; W₉₅ has no power at this control); P3 (the two-input fluid model) REFUTED; P5 holds. §4: round-2 registration (5 arms incl. the excess-load law test; share curve primary; STALL void class; pooled control), committed before any round-2 row, pending review.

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
