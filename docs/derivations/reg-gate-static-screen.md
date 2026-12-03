# reg-gate-static-screen: does the gate machine keep a fast-leg spill at fixed small stores? (registered simulator screen, 2026-12-03)

Node: `place-defect-spill-queue` (next step 2 of `place-target-machine.md` §5). Spec: `place-target-machine.md` §5.1; pattern: `sim-c8-honest-inputs.md` round 2 (§5) and `place-load-law.md` §5.3 / §9.1.
Status: **run and scored once (§12). Registration locked at `5092603e` (§0.1) before any scored row; grid and one top-up 08:04–09:30Z on one binary. D2 NOT SEPARATED (P5 holds); D4 G7 KEEPS A SPILL, PARTLY REDUCED (P7 refuted by a 0.002 share difference at W 256, which has no multiplicity guard); every other prediction holds. G7's gate never binds at W ≤ 448 (ledger K15).** A simulator screen of the `bbr_rs` machines; M is the share anchor only.

## 0. Head

- **Question.** At c8 in the simulator, with the store held static (`RWM_STORE_PATH_POOL` = W/2), does the gate machine (`RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1`) still leave the slow leg under-fed while the fast leg queues (the spill), and how much store does it need for 95 % of its own plateau, against the simulator's main and against `bbr_rs` alone?
- **Arms:** M (main), R (`bbr_rs` alone), G (the gate, the sim's 2 ms reserve), **G7** (the gate with its reserve pinned at the VM's 7.2 ms, `RWM_TEST_HOFF_L_MS`, §2.5). One binary, one container.
- **Deciding gate arm: G7** (registered rule §2.5; G7 passed all five of its stage-0 criteria, §2.6). G is reported beside it on every line.
- **Cells:** W ∈ {192, 224, 256, 288, 304, 320, 336, 352, 384, 448, 512, 640, 768} and the W 2048 control.
- **Seeds:** 401–412 (n = 12) on the static cells, 401–420 (n = 20) at W 2048, top-up 421–424 (one round). All fresh.
- **Statistics:** D2 is the per-cell paired goodput difference G7 − R (median of per-seed differences, seed bootstrap, n ≥ 8 pairs). W₉₅ of each machine against **its own** W 2048 goodput is reported, with the main's-control, LATE-rate and post-exit readings and per-cell (paired) goodput differences. **Spill:** the slow leg's source share against 0.9 × its capacity share (0.150, a declared line) at W 256–320, with sensitivity at 0.8 and 0.95 of capacity, the sign against main, and the deficit c − S with its interval as the main number.
- **Decision lines:** D2 (scored) G7 against R on the paired per-cell goodput difference at W 256–384; D4 (scored) the spill on G7; D1 (G7 against M) and D3 (R against M) are reported lines with every reading and no statement (§0.1). The same lines on G print beside them.
- **Predicted (re-registered after stage 0b and at the final review, §7; conditional on the held windows):** D2 reads NOT SEPARATED (P5); D4 reads G7 KEEPS MAIN'S SPILL (P7); at the VM's reserve the gate does not bind at small stores and splits like main (P3c, P6′); the 2 ms gate G feeds the slow leg more (P3a).
- **Declared gaps (§2.3, §2.6):** the sim's own reserve is 2.05 ms (fixed by G7); quinn's stock BBR (M) loses 2.2–3.2 % of its late source rate in 10 s ProbeRtt dips the VM does not have; at static stores `bbr_rs` keeps its start-up windows for the whole row on R, G and G7 alike (the seam does not remove them), and they inflate the gate's β (1.9× on leg 0, 3.6–3.9× on leg 1 at W 320), so every gate-arm result at static stores is scoped to the held windows.
- **Budget:** 704 scored rows, the identity row and 4 smoke rows, ≈ 90 min at stage 0's rate; worst case with a full top-up ≈ 2.5 h. Docker only, no VM.

## 0.1 Final review amendments (Fable on `14ef0082`; registered before any grid row)

- **Scope.** A simulator screen of the `bbr_rs` machines (R, G, G7). M carries quinn's clock-capped b̂ artefact (`quinn-bhat.md` on main; roadmap `meas-sim-main-arm-bracket`, ledger K13), so it is the **share anchor only**: its share cells feed D4 and P1b–P3c, and its W₉₅ and goodput are reported, not compared in a statement. Main `2a35f650` is merged into the branch (its engine change is doc comments in `bbr_rs.rs` and the test-only `cc_sim.rs`).
- **D2 is scored on the paired per-cell goodput difference**, not on own-control W₉₅. Per cell in the band W 256–384 (256, 288, 304, 320, 336, 352, 384; **chosen after stage 0b**, the small stores where the gate machines differ from main), the median of per-seed G7 − R with a seed bootstrap, n ≥ 8 pairs. A statement (**THE GATE (G7) CARRIES MORE / LESS THAN `bbr_rs` ALONE AT THE SAME STORE**) needs the interval on one side at two adjacent band cells and on the other side at none, and prints the size; otherwise NOT SEPARATED. W₉₅(G7) − W₉₅(R) prints beside it. Why: in stage 0b G7 − R is −0.4…+0.4 Mbit/s per seed at W 320 (median 0.0) and −0.1…+3.2 at W 512 (median +1.6). Seed 501 runs 8–10 Mbit/s low on every arm, so the unpaired spread is 3.5–4.1 against a paired 0.27 / 1.25. Own-control W₉₅ would likely read "THE GATE ADDS STORE" through G7's higher plateau.
- **Every difference between arms is paired where the arms share seeds** (`diff_ci`, `diff_point`): D4's S_X − S_M, P2, P3a, P3c and the per-cell readings.
- **D1 and D3 are reported lines with every reading and no statement.** G7 − M at W 320 is +2.2…+4.1 Mbit/s per seed pair, about the size of M's ProbeRtt artefact, and no reading separates G7 from M. The predictions that read their statements (former P7 D1, D3) are withdrawn as reported.
- **D4 prints the sign.** KEEPS MAIN'S SPILL now says whether S_X < S_M is shown, and where.
- **Every `bbr_rs` W₉₅ spans a change of controller state:** the static cells hold the start-up windows (§2.6), while the W 2048 control has left start-up (R at W 2048 reads 109.4 Mbit/s and exits start-up in 1.2–1.8 s; its control is its plateau). This is one more reason W₉₅ is reported, not scored.
- **Launch checks added to `grid.sh`** (a failure stops the run before any scored row): one G7 W 2048 row (L = 7.20 ms, and the gate acts: client hand_bind leg 0 median ≥ 0.3), since G7's control witness had never been evaluated; and G7 at the default store s42 on the launch binary must be byte-equal (`-c.log`) to stage 0b's row on `2dc69591` (`g7dyn-s42-stage0b-c.log`), which carries the five G7 criteria over to the launch binary. `fixture.out` now runs `sgs.py score` end to end with G7-named rows (`fixture3`: round 2's slim rows with G cloned to G7).
- **binid on GitHub:** the hand-triggered run 47059262191 reads the final head `999fb48b` identical to the base; the intermediate `2dc69591` differs, as `relid.out` showed.
- **P8 stands.**

## 1. The question and its answers

`place-target-machine.md` §5 decided that placement's c8 fix targets the gate machine's form, and that a law for it is scored where the gate is open. Its §2 left the gate machine at a static store unmeasured: no gate-on VM row ever ran with the pool knob. In the reviewer's n = 1 simulator rows the gate opens gradually as the store shrinks (hand_bind leg 0: 0.68 at W 768, 0.10 at W 320), and its source share at W 320 is 0.124 against main's 0.087.

This screen answers three things:
1. **Does the gate machine keep the spill** at the stores where main spills (W 256–320, main's share 0.03–0.08)? If it does, the derivation of a link-queue price Q (`place-target-machine.md` §5, next step 3) has work on the gate machine too. If it does not, Q is not needed there.
2. **How does its W₉₅ compare with main's**, and with the round-2 named baseline 324.8?
3. **Is it the gate or the controller?** R isolates `bbr_rs`.

G answers it for the sim's 2 ms reserve; G7 for the VM's 7.2 ms reserve, with the VM's B, β, sender wait and start-up exit reproduced at the default store (§2.6). Neither answers what the VM does at a static store with `bbr_rs`, whose leg-1 start-up state there has never been measured on the VM (§2.6).

## 2. Stage 0: fidelity at the default store (run first; reported, not scored)

**What ran.** `stage0.sh` at `c02b4448` (main `67a5ba59` plus the controller witness, §3), Docker (`rust:1-slim-bookworm`, fresh target volume), `sim_full_store` binary sha256 `64e4d245…a7349a0d`. The three arms at the default store (no store knob), 600 MB, seeds 42, 7, 11, 501, 502, 503, plus the identity row M W 320 s42. 19 rows, 06:20:47–06:23:16Z, all `rc=0` and `client_ok`. Readout `st0.py` → `st0.out`; rows in `stage0-rows.txz`. Window: plan 69's, 5 s ≤ t ≤ last tick − 2 s, the client sender only.

### 2.1 Witnesses

| arm | `[GATES] RWM_HOFF_GATE` | `[FSCC] quic_cc` | `[QCC]` lines | `[HOFF]` client lines |
|---|---|---|---|---|
| M | 0 on 6/6 | `-` on 6/6 | 0 on 6/6 | gate=off, 204–226 per row |
| R | 0 on 6/6 | `bbr_rs` on 6/6 | 201–210 per row | gate=off, 180–188 |
| G | 1 on 6/6 | `bbr_rs` on 6/6 | 191–192 per row | gate=on, 171–172; no gate=off line |

- Every arm executes as labelled, two-sided: the controller by `[FSCC]` (the resolved gate value) and by `[QCC]` (printed only when `quic_cc_mode()` is `BbrRs`), the gate by `[HOFF] gate=on`.
- **Identity:** M W 320 s42 on this binary is byte-equal (`-c.log`) to round 1's fidelity row on `02cf9213`. Main's simulator has not moved for that row since round 1, and the witness edit is inert there.
- **Stalls:** all six M rows are STALL-late (`stall2.stall_kind`), as round 2's dynamic cell was (9 of 10). R and G have none. M's column below is therefore a reading over stalled rows, not a fidelity reading.

### 2.2 Against plan 69's stored c8 rows (`place-target-machine.md` §1.2; sim n = 6, median [min, max])

| | M sim | main VM (K B / G1 BASE) | R sim | R4 VM (K) | G sim | G VM (K / G1 CAND) |
|---|---|---|---|---|---|---|
| goodput Mbit/s | 90.1 [78.6, 93.7] | 96.9 / 99.7 | 102.3 [92.8, 106.0] | 95.7 | 111.5 [101.1, 111.7] | 107.7 / 107.8 |
| slow share: source | 0.138 [0.130, 0.146] | 0.150 / 0.150 | 0.150 [0.149, 0.152] | 0.152 | **0.172** [0.167, 0.174] | **0.167 / 0.168** |
| slow share: hand-off | 0.159 | 0.166 / 0.164 | 0.169 | 0.169 | 0.168 | 0.170 / 0.170 |
| wire RTT ms, leg 0 / 1 (VM: floor + queue) | 68.3 / 170.0 | 104 / 234 ; 121 / 265 | 24.3 / 86.1 | 24.7 / 89.5 | **26.1 / 93.9** (s7: 181.4) | **25.2 / 92.5 ; 24.9 / 89.5** |
| sender wait ms, leg 0 / 1 | 1.4 / 3.8 | 83 / 11 ; 75 / 10 | 95.9 / 126.8 | 92 / 160 | **2.3 / 3.1** | **9.3 / 9.5 ; 7.8 / 8.6** |
| quinn queue B, leg 0 / 1 | 6 / 0 | 804 / 1 ; 730 / 1 | 970 / 259 | 885 / 318 | **19 / 6** | **90 / 18 ; 78 / 16** |
| reserve L ms | (shadow 3.00) | – | (shadow 3.00) | – | **2.05** (τ_o 1.05, τ_p 1.00, ℓ 0) | **6.9–10.0** (`vmterms.out`) |
| β, leg 0 / 1 | (shadow) | – | (shadow 41.1 / 8.2) | (shadow 80.5 / 15.7) | **27.7 / 5.6** | **101 / 19.0 ; 83.5 / 16.8** |
| hand_bind, leg 0 / 1 | – | – | (shadow 1.00 / 1.00) | (shadow 1.00 / 1.00) | **0.73 / 0.81** | **0.71 / 0.84 ; 0.72 / 0.85** |
| starve, leg 0 / 1 | – | – | – | – | 0.014 / 0.081 | – |
| B/x̂ ms, leg 0 / 1 (x̂ = per-tick transmit rate) | 0.47 / 0.46 | 89 / 0.5 ; 77 / 0.5 | 92.2 / 114.5 | 98 / 175 | 1.91 / 2.29 | 9.2 / 9.0 ; 7.9 / 8.0 |
| ticks with x̂ = 0 and B > 0, leg 0 / 1 | 0 / 3 | – | 0 / 0 | – | 0 / 0 | – |
| store occupancy / cap | 1 295 / 1 244 | 4 096 / 4 096 | 4 096 / 4 096 | 4 096 / 4 096 | **548 / 2 287** | **549 / 2 553 ; 520 / 2 282** |
| late ticks at cap | 1.00 | 0.72 / 0.78 | 0.99 | 0.70 | **0.00** | **0.00** |
| free store (cap − occupancy) | 0 | 0 | 0 | 0 | 1 764 | ≈ 1 760–2 000 |
| quinn cwnd dgr, leg 0 / 1 | 4 394 / 5 262 | 997 / 1 080 ; 1 159 / 1 164 | 264 / 186 | 242 / 178 | 280 / 194 (s7: 384) | 246 / 181 ; 242 / 177 |

**Reading.**
- **R reproduces R4** on the split and leg 0: source share 0.150 against 0.152, B₀ 970 against 885, sender wait leg 0 96 against 92 ms, wire RTT within 1–4 ms. Not on leg 1 and goodput: sender wait leg 1 127 against 160 ms, B₁ 259 against 318, goodput 102.3 against 95.7 Mbit/s (+7 %).
- **G reproduces the gate machine's split and occupancy:** source share 0.172 against 0.167–0.168, hand_bind 0.73 / 0.81 against 0.71–0.72 / 0.84–0.85, occupancy 548 against 520–549, never at cap. Its wire queues match the VM's only after leg 1 leaves its start-up window, which takes 10.5–32.2 s on every G row (§2.6), not the VM's 0.5–1.8 s; the medians above are dominated by post-exit ticks. Its reserve, β, B and sender wait are ≈ 0.3× the VM's (§2.3), and leg 1 starves (0.081 against 0.000 on the VM).
- **M does not reproduce main at the default store** (known: `place-target-machine.md` §4.3). The sim's main holds B ≈ 0 where the VM's holds 730–804, its dynamic cap swings to ≈ 1 250 and pins, and every row stalls. The screen does not score main at the default store. On the static cells main's fidelity passed in round 1 (F1–F3, `sim-c8-honest-inputs.md` §1.1), and the identity row above reproduces that row byte for byte.

### 2.3 Declared gaps, with their predicted effect

**The gate reserve L (declared at stage 0; fixed since by arm G7, §2.5–§2.6).**
- **Why.** L = τ_o + ℓ_o + τ_p + ℓ_p (`hoff.rs:84`). On the VM (69b K G rows, `vmterms.out`) τ_o ≈ 3.0 ms and τ_p ≈ 3.2–4.4 ms are the p99 of 1 ms timers firing late, and ℓ_o + ℓ_p ≈ 0.6–1.2 ms is work time, so L reads 6.9–10.0 ms (row medians, leg 0; 7.2–7.5 on four of six). In virtual time a 1 ms timer fires at 1 ms and work takes no time: τ_o 1.05, τ_p at its 1 ms floor, ℓ = 0, L = 2.05 ms. `tau_floor_bind` reads 1.00 on every G row: **rule 18, the sim's L operates as a constant.**
- **No existing knob moves it.** The gate's term override `fix_terms` is `#[cfg(test)]` inside the crate (unit tests only), and no env reads L. `SIM_CPU_US` adds per-datagram send cost, which throttles the socket for every arm and would move main off its replicated fidelity (§2.1 identity), not L. The review asked for a new test seam; it is built (`RWM_TEST_HOFF_L_MS`, §3) and runs as arm G7.
- **Effect on β:** β = R·L/s is linear in L, so β_sim/β_VM ≈ 2.05/7.2 ≈ 0.28. Measured: 27.7 / 5.6 against 83.5–101 / 16.8–19.0 (0.27–0.33). The gate holds B ≈ β, so B (19 / 6 against 78–90 / 16–18) and the sender wait B/x ≈ L (2.3 / 3.1 against 7.8–9.5 ms) scale alike.
- **Effect on the split at saturation: none measurable** (share 0.172 against 0.167–0.168, hand_bind within 0.02).
- **Effect at static stores (predicted, not measured).** The gate closes a leg only once its backlog B reaches β. While the store, not the window, limits the sender, a leg stays open until its window plus β are full: in the sim cwnd₀ + β₀ ≈ 280 + 28 ≈ 308 and, both legs, ≈ 508; on the VM 242–246 + 84–101 ≈ 330–347 and ≈ 525–565. So the sim's gate starts to hold at a store ≈ 25–55 symbols smaller than the VM's.
  - **Direction:** at a given W the sim's gate binds at least as often as the VM's would, so the sim reads the gate's effect on the split **optimistically**.
  - **Size, on W₉₅(G):** at most the threshold shift (≈ 25–55) if the gate's binding is what lowers G's crossing. Where the gate is open with B = 0 (the reviewer's n = 1 rows at W 320 / 384: hand_bind 0.10 / 0.13, B 0 / 0) β does not enter, and the bias is smaller.
  - Every G result of this screen is "the gate machine with a 2 ms reserve". Stage 0b measured the direction (§2.6): at W 320 G binds (hand_bind 0.09) and G7 does not (0.00), and G's share is 0.03 higher.

**quinn's stock BBR in the sim (M; `quinn-bhat.md` on branch `quinn-bhat`).** On the sim's 1 ms clock quinn's BBR reads b̂ ≈ 10 Mbit/s, and its 10 s ProbeRtt dips cost M 2.2–3.2 % of its late source rate, which the VM does not show. R, G and G7 run `bbr_rs` and do not have it. No quinn fix is coming; M stays the simulator's main, and D1 and D3 are scoped to it. Against its own control the artefact is in M's plateau and its static cells alike, so it partly cancels in W₉₅(M); the main's-control reading carries it into every arm.

**The leg-1 start-up state:** see §2.6 (stage 0b). Stage 0's text called it a one-row effect; it is in every G row.

**Main's default-store stalls.** All six M rows stall late at the default store. They are not used: the scored stage has no default-store cell, and its W 2048 control is the pool ceiling 2 048 over the dynamic law (pool 1 024), which main's W 2048 rows run below part of the time (§5).

### 2.4 Fidelity verdict (reported)

At the default store the simulator's G reproduces the gate machine's split, occupancy and hand_bind, but not its reserve (2 ms, so β, B and sender wait ≈ 0.3× the VM's) nor its start-up exit (10–32 s against ≤ 1.8 s). R reproduces R4 on the split and leg 0, not on leg 1's queue and goodput. Main is not reproduced at the default store and is not scored there. G7 (§2.6) fixes the reserve and the exit at the default store.

## 2.5 G7: the gate at the VM's reserve; which arm decides (registered 2026-12-03, before any G7 row was read)

The review (Fable, on `bd676aa7`) asked for the reserve to be fixed rather than declared. `RWM_TEST_HOFF_L_MS` (test-seams only, `2dc69591`) pins the gate's L at the given value, split evenly over the two timer terms with ℓ = 0; arm **G7** is G with `RWM_TEST_HOFF_L_MS=7.2` (the VM's median L, `vmterms.out`).

**G7's stage 0** (`stage0b.sh`: default store, seeds 42, 7, 11, 501, 502, 503, the same binary as stage 0b). It **passes** if all of these hold, on medians over its six rows against plan 69's VM G rows (K G and G1 CAND, §2.2):
1. executes: `[HOFF]` L = 7.20 ms on every gate=on client line, every row;
2. B leg 0 within 0.75 × 78 to 1.25 × 90 (58–113) and leg 1 within 0.75 × 16 to 1.25 × 18 (12–23);
3. β leg 0 within 0.75 × 83.5 to 1.25 × 101 (63–126) and leg 1 within 0.75 × 16.8 to 1.25 × 19.0 (12.6–23.8);
4. sender wait leg 0 and leg 1 within 0.75 × 7.8 to 1.25 × 9.5 ms (5.9–11.9);
5. the leg-1 start-up exit (§2.7) before 2 s on every row.

**Which arm decides, fixed now:** if G7 passes, **G7 decides D1, D2 and D4** and G (the 2 ms reserve) is reported beside it on every line. Otherwise **G decides**, scoped to its 2 ms reserve, and G7 is reported. Prediction: W₉₅(G7) − W₉₅(G) lies in 0–55 (§2.3's threshold shift).

**Arm-off identity:** on the seam binary M, R and G at the default store s42 must be byte-equal (`-c.log`) to stage 0's rows (built without the seam), and M W 320 s42 to round 1's fidelity row. **Release identity:** `relid.sh` builds `raptorpath` in release (crate dir, same paths) at `67a5ba59` twice and at `2dc69591`; binary, `.text` and `.rodata` must be equal.

## 2.6 Stage 0b and G7's stage 0 (run 07:02–07:15Z; reported, not scored)

**What ran.** `stage0b.sh` at `2dc69591` (the seam in four lines; `999fb48b` folds it into one line for release identity, §3, with no change under `test-seams`), one container, `sim_full_store` sha256 `cd882d23…b4db6170c1` on all 46 rows, all `rc=0`, `client_ok`, no stall, no void, C = W on 1.00 of LATE ticks on every static row. R and G at W 320 and 512; G7 at the default store and at W 320 and 512; seeds 42, 7, 11, 501, 502, 503; 600 MB. Readout `s0b.py` → `s0b.out` (plan 69's window, 5 s ≤ t ≤ last − 2 s); rows in `stage0b-rows.txz`.

**Arm-off identity: PASS.** On the seam binary M, R and G at the default store s42 are byte-equal (`-c.log`) to stage 0's rows (built without the seam), and M W 320 s42 to round 1's fidelity row. Every R, G and G7 row passes its arm witness (`sgs.arm_witness`; G7's `[HOFF]` L reads 7.20 ms on every row, G's 2.05).

**G7 at the default store against the VM (registered criteria, §2.5):**

| | G7 sim, median [min, max] | VM G rows | criterion | |
|---|---|---|---|---|
| L ms | 7.20 on all 3 577 gate=on `[HOFF]` lines of the 18 G7 rows (both endpoints) | 6.9–10.0 | = 7.20 | pass |
| B leg 0 / 1 | 89 [87, 90] / 20 [19, 20] | 78–90 / 16–18 | 58–113 / 12–23 | pass |
| β leg 0 / 1 | 97.4 [97.1, 97.9] / 19.5 [19.5, 19.8] | 83.5–101 / 16.8–19.0 | 63–126 / 12.6–23.8 | pass |
| sender wait ms, leg 0 / 1 | 9.0 [8.7, 9.3] / 10.1 [9.8, 10.4] | 7.8–9.5 | 5.9–11.9 | pass |
| leg-1 start-up exit s | 0.8 [0.5, 0.8] | 0.5–1.8 | < 2 on every row | pass |
| hand_bind leg 0 / 1 | 0.73 / 0.84 | 0.71–0.72 / 0.84–0.85 | (reported) | |
| starve leg 0 / 1 | 0.000 / 0.000 | 0.000 | (reported) | |
| source share | 0.165 [0.159, 0.167] | 0.167–0.168 | (reported) | |
| wire RTT ms, leg 0 / 1 | 26.3 / 89.5 | 24.9–25.2 / 89.5–92.5 | (reported) | |
| goodput Mbit/s | 111.4 [101.2, 111.7] | 107.7–107.8 | (reported) | |

**G7 passes; by the rule registered before its rows were read (§2.5), G7 decides D1, D2 and D4** (`sgs.DEC = "G7"`). The reserve explains the start-up stall too: with L at 7.2 ms leg 1 leaves start-up in 0.5–0.8 s and stops starving, as on the VM.

**At static stores** (medians over six rows; exit = §2.7):

| | R 320 | G 320 | G7 320 | R 512 | G 512 | G7 512 |
|---|---|---|---|---|---|---|
| goodput Mbit/s | 103.2 | 105.3 | 103.1 | 108.9 | 111.0 | 109.6 |
| source share | 0.083 | **0.115** | 0.085 | 0.124 | 0.154 | 0.151 |
| leg-1 exit s (rows in start-up past 15 s) | 46.1 (6/6) | 45.2 (6/6) | 46.1 (6/6) | 43.9 (6/6) | 42.9 (6/6) | 43.1 (5/6) |
| quinn cwnd leg 1, dgr | 381 | 383 | 380 | 383 | 383 | 383 |
| hand_bind leg 0 / 1 | (shadow) | 0.09 / 0.04 | **0.00 / 0.00** | (shadow) | 0.15 / 0.10 | 0.05 / 0.01 |
| β leg 0 / 1 | (shadow) | 53 / 20 | 183 / 76 | (shadow) | 43 / 14 | 105 / 48 |
| starve leg 0 / 1 | 0.42 / 0.41 | 0.61 / 0.73 | 0.61 / 0.70 | 0.01 / 0.47 | 0.61 / 0.70 | 0.25 / 0.69 |
| at cap (O = C) | 1.00 | 0.95 | 1.00 | 1.00 | 0.81 | 0.93 |
| LATE source rate /s | 10 957 | 11 168 | 10 949 | 11 538 | 11 825 | 11 761 |

**Reading.**
- **At static stores leg 1 never leaves `bbr_rs`'s start-up window**, on R, G and G7 alike (17 of 18 rows at W 512 and all 18 at W 320 hold it to the end of the row; `[QCC]` leg 1 in start-up on 0.82–1.00 of LATE reads on those rows). The seam does not remove it: it is the controller's, not the reserve's. The legs are store-limited, and BBR does not end start-up on app-limited samples. On the VM the state is real under app-limited sending: plan 69b's gate arm holds start-up for the whole row on L (6 of 6 rows), on P for the whole row on 2 of 6 and on 10–27 % of late reads on the other 4, and never on K (the review's `qm.py` readout of the 69b `[QCC]` rows). Store-limited sending at full rate has not been measured on the VM (a small VM stage belongs in the next batch). **Declared gap on R, G and G7**, reported per row (exit time, qm=S share, quinn cwnd on both legs); the post-exit reading (§6.1) is not computable on such rows and prints so.
- **The held windows enter the gate through β.** β = R·L/s with R = 1.25·cwnd/srtt, so it reads the held windows: at W 320 β is 53 / 20 on G and 183 / 76 on G7, against 27.7 / 5.6 and 97.4 / 19.5 at the default store (1.9× on leg 0, 3.6–3.9× on leg 1). Leg 0's window is held too (441–482 dgr against 264–280 at the default store). So G7's not closing at W 320 (hand_bind 0.00) comes from both the reserve and the held windows, and **every gate-arm result at static stores (D1, D2, D4 on G7 and on G; P3c, P6′, P7) is scoped to `bbr_rs` with its start-up windows held**. The VM holds them under app-limited sending (69b L and P); store-limited at full rate is unmeasured (§10).
- **The 2 ms gate's share gain at W 320 is the small reserve's.** G and G7 differ only in L. G reads 0.115 against R's 0.083: with β ≈ 53 the gate closes leg 0 on 9 % of turns. At the VM's reserve (β ≈ 183, inflated further by the held windows) it never closes (hand_bind 0.00), and G7 splits as R does (0.085). The earlier n = 1 G rows (0.124 at W 320) were the same 2 ms effect.
- At W 512, G and G7 read 0.151–0.154 against R's 0.124.

## 2.7 The leg-1 start-up exit (registered reading)

`sgs.leg1_exit`: the **exit time** is the last client `[DIAG]` tick (cum > 100) whose leg-1 quinn window exceeds 300 datagrams of 1 248 B (bbr_rs's start-up window is ≈ 384; post-exit ≈ 180–196); 0 if none. On M the reading means nothing, since quinn's BBR window is larger. Beside it, the share of `[QCC]` reads at 15 s ≤ t ≤ last − 2 s with leg 1 in start-up. The **post-exit source rate** is the mean `[DIAG] src` over client ticks t ≥ max(15 s, exit + 1 s), without the last four; none if fewer than 20 such ticks (5 s) remain. Every row prints its exit time; every cell prints the median exit and the share of rows still in start-up past 15 s.

## 3. Instrument and binary

- **Binary.** `sim_full_store` built at the launch commit (main `67a5ba59` plus test code, docs and the test seam), `--release --features sim,test-seams`, `RUSTFLAGS="--cfg tokio_unstable"`, in one Docker container with a fresh target volume. The identity row runs in the same container on the same binary (round 2 §7.1: a rebuild is not byte-reproducible).
- **The controller witness** (`c02b4448`, `tests/sim_support/mod.rs`, test code only): the sim child prints `[FSCC] quic_cc=<value>` from `raptorpath::gates::get().quic_cc`, the resolved gate value `transport/quic.rs` `quic_cc_mode` selects on (`-` = unset, quinn's BBR). quinn's own echo is an `info!`, and the sim child has no tracing subscriber.
- **The L seam** (`src/test_seams.rs` `hoff_l_s`, read in `HandoffGate::terms`, `src/net/hoff_gate.rs`): `RWM_TEST_HOFF_L_MS=<ms>` (≥ 2) pins L, split evenly over τ_o and τ_p with ℓ = 0, so `[HOFF]` prints the pinned terms. Compiled only with `--features test-seams`; inert unless set. It sits on an existing line. The first build (`2dc69591`) put it on four new lines, and its release binary differed in 21 bytes, the build ID and one byte of `.data.rel.ro`, though `.text` and `.rodata` were equal; that is the signature of a moved panic `Location` line number. With the seam on one line (`999fb48b`) the release binary is identical to main's (`relid.out`).
- **Witness R (release identity)** now builds the release binary: `relid.sh` (`cargo build --release` of `raptorpath` from the crate dir, same `/src` and `/target` paths) at `67a5ba59` twice (the control) and at the launch commit, then `relid_cmp.py` writes `identity-r.txt`; the scorer reads its `RESULT` line (binary, `.text` and `.rodata` equal). `check_r.sh` (only tests/ and docs/ differ) no longer applies, since `src/` changes.
- **Witness I (identity row).** M W 320 s42 in the grid container must be byte-equal (`-c.log`) to round 1's fidelity row (`sim-c8-honest-inputs/fid-rows.tgz`). Stage 0 and stage 0b show it on sibling builds.
- **Cell:** `sim_full_store.rs` defaults (SIM_LEG0 `100,2,6,0.0253,1250000,6.3`, SIM_LEG1 `20,15,10,0.0476,1250000,3.5`), Bulk, reliable, 600 MB, `FS_LIMIT_S` 120. Rows last 43–61 s of virtual time (stage 0), never 4 s.
- **Store:** `RWM_STORE_PATH_POOL` = W/2 (`rows.sh`, as round 2): the dynamic law runs and the pool ceiling 2·pool = W binds over it. Not `RWM_STORE`.

## 4. Arms, cells, seeds, n

| arm | env | machine |
|---|---|---|
| M | none | main: quinn's BBR, gate off |
| R | `RWM_QUIC_CC=bbr_rs` | `bbr_rs` alone, gate off |
| G | `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` | the gate machine, the sim's reserve (2.05 ms) |
| G7 | G's env plus `RWM_TEST_HOFF_L_MS=7.2` | the gate machine at the VM's reserve; **decides** (§2.6) |

- **Cells.** Static W ∈ {192, 224, 256, 288, 304, 320, 336, 352, 384, 448, 512, 640, 768}, plus W 2048 (pool 1 024), the control.
  - Up to 768 as the spec asks: the gate's transition is gradual up to there (n = 1: hand_bind 0.10 at 320, 0.27 at 512, 0.68 at 768).
  - Dense at 288–352 to bracket main's crossing (round 2: 320.6 at its own control) and the gate arms' predicted ones (§7).
  - 512 and 640 so that a re-dip of a non-monotone curve (the reviewer's n = 1 G rows read 0.979 at W 384 and 0.958 at W 512 of their own control) is seen.
- **Seeds.** 401–412 on every static cell (n = 12), 401–420 at W 2048 (n = 20), for every arm. Top-up 421–424 (§5). Fresh: used before are 7, 11, 42, 101–108, 201–216, 221–224, 231–244, 501–503 (stages 0 and 0b) and 999; 301–324 are named in round 3's unregistered draft and are avoided.
- **Power** (`power0.py` → `power0.out`, round 2's M rows, not a result of this screen):
  - W₉₅(M) against M's own W 2048 control reads 320.6 on round 2's rows (324.8 against round 2's pooled control). Its 90 % bootstrap range is 312.8–331.7 with a 10-row control and 12-row static cells, 314.7–331.5 with a 20-row control: the control's n beyond 16 buys little, the static cells set the width (≈ 17).
  - That width is one arm's. A difference of two own-control W₉₅s, each with its own control resampled, is ≈ √2 wider (90 % half-width ≈ 12), so a difference of ≈ 25 or more is resolvable; smaller ones read NOT SEPARATED.
  - The share has power: main's per-seed sd is 0.0034–0.0037 at W 256–320, so the 90 % interval of a 12-row median is ≈ ±0.003, against the 0.150 line and against arm differences of ≥ 0.01.

## 5. Voids, n and top-up (applied blind, in this order, before any scored field is read)

1. **NO_DATA:** `[FS] outcome` ≠ `client_ok` (including the lost-path `virtual_limit` rows of round 1).
2. **LOST-PATH (row):** a completed static row whose client LATE `[DIAG] win=O/C` reads C = W/2 on consecutive ticks spanning ≥ 2.0 s (the pooled cap counting one live path; `place-load-law.md` §5.3, round 2 §6.6). Void in every field.
3. **SOURCE-COLLAPSE (row, 2 s):** a completed static row whose LATE `[DIAG] src=` stays below half the row's LATE median for ≥ 2.0 s of consecutive 0.25 s ticks **with the cap at W** (C = W on every tick of the run), not starting on the first LATE tick and not touching the last four (`place-load-law.md` §5.3, `posthoc9.py`). Void in every field.
   - **Deviation, stated:** `posthoc9.py` read "the window still at W" as occupancy = cap (O = C). The gate machine runs below its cap by design (stage 0: at cap on 0.00 of ticks), so that reading would never void a G row: arm-asymmetric. Here it is read on the cap, C = W. On round 2's 2 344 rows the O = C reading flags 60 static rows and the C = W reading 52; all 52 are among the 60, and the 8 others have C ≠ W in the run (the pooled cap at W/2), which class 2 takes first.
   - **Parser:** `posthoc9.py`'s `[DIAG]` regex matches only the slim extract's line format and silently finds nothing in full logs. `sgs.py late_ticks` matches both: on round 2's extract it finds FWX W 304 s203 (7.5 s) and M W 224 s209 (7.0 s), the two collapses `place-load-law.md` §8.1 and §9.1 name, and on full logs it reads every client LATE tick (stage 0's identity row: 131 ticks).
4. **STALL by kind** (`stall2.py`, unchanged): late voids the row; pre voids its goodput fields only.
5. **Static-store witness** on the survivors: C = W on ≥ 95 % of LATE ticks, at every static W (up to 768). A failing row is void; more than one in a cell voids the cell. On the gate machine the cap is set at W while the store may not fill it: that is checked on C, and the occupancy-at-cap share is a reported gauge (§8).
6. **n per cell and field:** a static cell needs n ≥ 8 for goodput and for share; each arm's W 2048 control needs n ≥ 16 for goodput.

**The W 2048 control takes classes 1 and 4 only** (NO_DATA, STALL), as in round 2. Classes 2, 3 and 5 are defined on a cap held at W, and at W 2048 the cap is the dynamic law under the 2 048 ceiling: on the reviewer's n = 1 rows main's W 2048 cap is at 2 048 on 0.83 of LATE ticks, R's and G's on 1.00. A dip of the control's cap is part of the reference machine's rate, not a fault of the row.

**The pass path, checked on real static rows** (not data): the reviewer's n = 1 static rows (same engine source, 300 MB, Windows build) renamed to this screen's arms and read by `sgs.py`'s own functions. Every arm's echoes pass except `[FSCC]` (absent in those rows, as expected); C = W on 1.00 of LATE ticks at W 320, 384, 512 and 768 for G and at W 320 for M and R, so the static-store witness does not void the gate machine's large-W cells by construction; no lost-path tick; source-collapse 0.25 s at most (M W 320). G's occupancy-at-cap share falls from 1.0 (W 320) through 0.9 (384) and 0.55 (512) to 0.0 (768): the cells above ≈ 512 measure the gate machine with a store that no longer binds (§8). Stage 0b repeats this on 36 real 600 MB static rows of R, G and G7 (§2.6): every arm witness passes, no void. `grid.sh` repeats the echo, cap and (G7) L check on the grid's binary before any scored row (one W 512 row per arm at seed 999, rows moved out of the scored tree; a failure stops the run).

**Lost paths are expected to differ by arm.** The class comes from quinn BBR's ProbeRtt (round 2 §6.6: the window drops to 4 × MTU at each 10 s min-RTT expiry and meets a loss run). `bbr_rs` does not run quinn's 10 s min-RTT timer (round 2 §6.6), so M is expected to lose more rows to class 2 than R, G and G7 (round 2, all main-machine arms: the window halved in 40 static rows of 1 102). Expected, not shown. That is why main's cells carry n = 12 against round 2's n = 8 minimum, and why the top-up runs for every arm.

**Top-up (one round).** After the grid, `sgs.py topup` reads only the void fields and lists every cell at which any arm misses its n. Seeds 421–424 then run at those cells **for every arm** (`topup.sh`). After it, a cell short of n is unscoreable for that arm. No second round, no replacement cell.

## 6. Statistics and decision lines (`sgs.py score`, applied literally)

### 6.1 The statistic: each machine against its own plateau

- **Control (scored):** each arm's own W 2048 rows: the median goodput (600 MB / virtual completion time) of its goodput-valid W 2048 rows (n ≥ 16 per arm).
- **W₉₅(X):** the store at which arm X's per-W median goodput reaches 0.95 of **X's own** control, by linear interpolation over the static cells with the control at W 2048 as the last point (`hi.interp_point`'s rule). **The scored W₉₅ is the last upward crossing** (the store above which X stays at ≥ 0.95); the first crossing is printed beside it, and any cell above the first crossing whose median reads below 0.95 is printed as a **RE-DIP**.
- **Off the grid:** a crossing above 768 (between 768 and the control) or below 192 is NEEDS-MORE-grid, in the point estimate and in each resample; more than 10 % of resamples off the grid is NEEDS-MORE-grid too.
- **Intervals:** a joint bootstrap, 2 000 resamples, seeded: every arm's control rows and static cells resampled within cell. A difference "shown" means its 90 % interval lies wholly on one side of 0.
- **Why its own plateau (the review's call, before any row).** The machines' plateaus differ (stage 0: 90 / 102 / 112 Mbit/s at the default store), and M's carries quinn's b̂ artefact (2.2–3.2 % of its late rate, §2.3), which round 1's sensitivity (3 % of the control moves W₉₅ by 35–40) would put into every arm's W₉₅ if main's control were the reference. Each machine's W₉₅ is then "how much store it needs to carry 95 % of what it can carry". D1 and D3 compare that with the **simulator's** main.
- **Reported beside D1–D3 (never changing a statement; a reading whose interval lies on another side flags the line `<READING> DISAGREES`):**
  - the **main's-control** reading (goodput against M's W 2048 control, the former primary);
  - the **LATE-rate** reading (the LATE source rate Σλᵢ against the arm's own W 2048 LATE rate; whole-row goodput includes start-up and the arms do not share a controller: in stage 0 goodput per LATE rate differs by ≈ 4 % between R and G);
  - the **post-exit-rate** reading (§2.7; not computable where rows never leave start-up, which stage 0b predicts for most static cells).
- **The absolute reading (reported):** per cell, the difference of median goodputs with its 90 % interval, for G7 − R, G7 − M, G7 − G and R − M. It needs no control and shows where along W two machines differ.
- **The per-cell check on D1–D3 (a flag, registered).** Own controls can turn a plateau difference into a store difference: a machine with a higher plateau needs more store to reach 95 % of it while carrying at least as much as the other machine at every W. So on a line that reads LESS (MORE), the per-cell goodput difference x − y is read at every static cell between the two crossings. If it is shown against the statement at some cell (x − y < 0 for LESS, > 0 for MORE) and for it at none, the line carries **PER-CELL GOODPUT CONTRADICTS at [W…]: a plateau difference, not a store difference**. The statement is printed as computed, and the result is reported as a plateau difference.
- **The plateau gauge (reported):** per arm, the maximum over static W of the cell median goodput divided by its own control. Above 1.0 the own control is not the arm's plateau (R's control is its plateau: R at W 2048 reads 109.4 Mbit/s and leaves start-up in 1.2–1.8 s, against 108.9 at W 512 in stage 0b; the default store's 102.3 is not R's control).
- **n floor on the post-exit reading:** a cell with fewer than 8 rows that left start-up, or a control with fewer than 8, is emptied, and the reading prints "not computable" rather than computing on the rows that happened to exit.
- **No r with base 272.8 for R, G and G7.** The base law Σλᵢ·R̂ᵢ is main's; arms are compared by bootstrap differences.

**Arm status** (before any line reads an arm): UNSCOREABLE if a global precondition fails (witness R; witness I; M's arm witness), if the arm's own control has n < 16, if the arm's witness fails, if a static cell is empty or void (W₉₅ undefined), or if a cell bracketing its crossing has n < 8; NEEDS-MORE-grid as above; otherwise OK.

**Arm witnesses** (every surviving row, two-sided):

| arm | `[GATES] RWM_HOFF_GATE` | `[FSCC] quic_cc` | `[QCC]` lines | `[HOFF] gate=on` client lines | also |
|---|---|---|---|---|---|
| M | 0 | `-` | 0 | 0 | |
| R | 0 | `bbr_rs` | > 0 | 0 | |
| G | 1 | `bbr_rs` | > 0 | > 0, and no gate=off line | L < 3 ms on every row (seam off); **the gate acts:** hand_bind leg 0 median ≥ 0.3 at W 2048 (stage 0: 0.73) |
| G7 | 1 | `bbr_rs` | > 0 | > 0, and no gate=off line | L = 7.20 ± 0.05 ms on every row; the gate acts as for G (stage 0b default store: 0.73) |

and on every row `[GATES] RWM_STORE_PATH_POOL` = W/2 and `RWM_STORE=unset`.

### 6.2 Decision lines (each reads only the arms it names; a line whose arm is not OK prints NOT DECIDED and never falls through)

DEC = G7 (§2.6); the same lines on G print beside them, marked `[reported]`. D2 and D4 need the arms' witnesses and the global preconditions, not a W₉₅ status.

| line | reads | statement |
|---|---|---|
| D1 | G7, M | **reported, no statement**: W₉₅(G7) − W₉₅(M) with every reading and flag |
| D2 | G7, R | the paired per-cell goodput difference over W 256–384: one side at two adjacent cells and the other side at none: **THE GATE (G7) CARRIES MORE THAN `bbr_rs` ALONE AT THE SAME STORE** (or **LESS**), with its size; else **NOT SEPARATED** (shown both ways, or no two adjacent cells); n ≥ 8 pairs per cell, fewer than two readable cells: NOT DECIDED |
| D3 | R, M | **reported, no statement**: W₉₅(R) − W₉₅(M) with every reading and flag |
| D4 | G7 (and M's share cells) | the spill on the gate machine, below |
| D4 [reported], D4′, D4″ | G; R; M | the same reading on the 2 ms gate, on `bbr_rs` alone, and on main (the premise check: main must read KEEPS ITS SPILL) |

**D4, the spill.** The capacity share of the slow leg is c = 20/120 = 0.167 (the legs' link rates; net of loss 0.164). **The main number is the deficit c − S** with its 90 % interval, per arm at W 256, 288, 320, 384 and 448. The line S★ = 0.9·c = 0.150 is **declared** (the slow leg under-fed by more than 10 %; main's VM default-store reading, `place-target-machine.md` §0), not derived. The source share S is round 2's (`[C8CONV-S] sp=` deltas over LATE). At each W ∈ {256, 288, 320} (main's spill regime), with the 90 % bootstrap interval of the median:
- **KEPT at W:** the interval lies wholly below the line; **GONE at W:** wholly at or above it.
- **X REMOVES THE SPILL:** GONE at all three.
- **X KEEPS A SPILL, REDUCED:** KEPT at one or more, and S_X > S_M shown at all three.
- **X KEEPS A SPILL, PARTLY REDUCED:** KEPT at one or more, and S_X > S_M shown at some but not all.
- **X KEEPS MAIN'S SPILL:** KEPT at one or more, and S_X > S_M shown at none; the line adds where S_X < S_M is shown, or that the difference is shown neither way.
- **SPILL NOT RESOLVED:** none of the above.
- Needs n ≥ 8 share rows in each of the three cells for X and for M; otherwise NOT DECIDED.
- **Sensitivity (registered):** the same statement is computed at the lines 0.8·c = 0.133 and 0.95·c = 0.158. If either gives a different statement, the line carries **SENSITIVE TO THE LINE (…)** with the alternatives, and the deficit is the reading reported, not the statement.

The fast leg's queue q₀ = w₀ − 16 ms is reported beside D4, not a conjunct: at a static W, Little's law ties it to the share (round 1 §3.2).

**What the outcomes mean for the next step** (`place-target-machine.md` §5, step 3): REMOVES → no Q is needed on the gate machine at these stores; KEEPS (any form) → Q has work on the gate machine, scored in the gate-open regime, with the size given by the share deficit and W₉₅(G7); NOT RESOLVED or NOT DECIDED → nothing is decided.

`smoke_sgs.py` (→ `smoke_sgs.out`) drives `sgs.decide` with synthetic cells (a shared 8 % low seed, as seed 501) through 24 scenarios, reaching D2 both ways and NOT SEPARATED both ways (shown both ways; one cell only), every D4 statement including the sign, NOT DECIDED by an arm witness, a global precondition, short pairs and a short share cell, the W₉₅ status cases, the reading flags and the plateau flag on a reported line, and G deciding instead of G7; and it drives `sgs.predictions` to HOLDS and REFUTED for P3c, P4, P5, P6, P6′, P7 and P8. `fixture.out` runs `sgs.py score` end to end on real-format files with G7-named rows. **Neither is a result.**

## 7. Predictions (scored three-way: HOLDS / REFUTED / NOT SHOWN or UNSCORED; re-registered after stage 0b, before any grid row)

Stage 0b (§2.6) is a source here: its seeds are not the grid's, and it is not scored.

| # | prediction | source | HOLDS if | REFUTED if |
|---|---|---|---|---|
| P1a | W₉₅(M) at its own control replicates round 2 | `power0.out`: round 2's M rows at M's own control, 320.6 | point in 312.8–331.7 | interval wholly outside |
| P1b | S_M replicates round 2 | `power0.out` (d): 0.0067 / 0.0147 / 0.0326 / 0.0591 / 0.0693 / 0.0846 / 0.0932 / 0.1155 / 0.1254 at W 192–448 | within max(0.008, 15 %) at ≥ 7 of 9 cells | ≥ 3 cells outside |
| P2 | `bbr_rs` alone splits like main at small stores | stage 0b R W 320 0.083; round 2 M 0.085 | \|S_R − S_M\| interval within ±0.02 at W 256, 288 and 320 | an interval wholly beyond ±0.02 at any |
| P3a | the 2 ms gate feeds the slow leg more than main | stage 0b G W 320 0.115 | S_G > S_M shown at W 288 and 320 | S_G ≤ S_M shown at either |
| P3b | S_G(320) in 0.105–0.143 | stage 0b 0.115; n = 1 0.124 | point inside | interval wholly outside |
| P3c | at the VM's reserve the gate splits like main at small stores | stage 0b G7 W 320 0.085, hand_bind 0.00 | \|S_G7 − S_M\| interval within ±0.02 at W 256, 288 and 320 | an interval wholly beyond ±0.02 at any |
| P4 | W₉₅(G) at its own control in 290–350 | stage 0b G W 320 at 0.944 of its default-store goodput, W 512 at 0.995; n = 1 0.951 at W 320 | point inside | interval wholly outside |
| P5 | D2 reads NOT SEPARATED (re-registered at the final review) | stage 0b: G7 − R per seed at W 320 −0.4…+0.4 Mbit/s (median 0.0); R's control is its plateau (109.4 at W 2048) | the line reads NOT SEPARATED | a CARRIES MORE / LESS statement |
| P6 | the 2 ms gate opens as the store shrinks: hand_bind leg 0 ≤ 0.25 at W 320 and ≥ 0.5 at W 768 | stage 0b 0.09 at 320; n = 1 0.68 at 768 | both | > 0.4 at 320 or < 0.3 at 768 |
| P6′ | G7 does not close at W 320: hand_bind leg 0 ≤ 0.05 | stage 0b 0.00 | ≤ 0.05 | > 0.15 |
| P7 | D4 reads G7 KEEPS MAIN'S SPILL (D1 and D3 no longer carry statements; their former predictions are withdrawn) | P3c, P2 | the line as predicted | a different scoreable statement (NOT DECIDED: unscored) |
| P8 | W₉₅(G7) − W₉₅(G) in 0–55 | registered in §2.5 before G7's rows were read (the closing-threshold shift of §2.3) | point inside | interval wholly outside |

P3c, P6′ and P7 are conditional on the held start-up windows (§2.6): they predict the scoped machine, not the VM's. P8 stands as registered. Stage 0b puts it at risk: at W 320 G7 reads 0.925 of its default-store goodput against G's 0.944, and the crossing difference could exceed 55.

## 8. Readouts (every row, reported; `sgs.py rows` prints one line per row)

Per row and per cell (medians, with per-seed goodput): source share and its interval; hand-off share; q₀ = w₀ − 16 ms and q₁ = w₁ − 50 ms (the queue-free loop tops of rounds 1–2); echo s₀; per leg hand_bind, starve, β, B (hand − tx), B/x̂ (x̂ = the per-tick transmit rate) with the count of ticks with x̂ = 0 and B > 0, and quinn's window in datagrams on both legs; the leg-1 start-up exit, the qm=S share and the post-exit source rate (§2.7); the reserve L; the spill edge (the smallest W with S ≥ 0.150 shown); the deficit c − S with its interval; the per-cell goodput differences (§6.1).

**Rule 18 gauges, per arm and W:**
- the occupancy-at-cap share (O = C): on G the cap is set but stops binding as W grows (stage 0: 0.00 at the default store). Above 0.95 on a cell, the store is the binding constraint there; below 0.05, the cell measures a machine whose store does not bind, and its W₉₅ reading says so;
- hand_bind per leg (the gate's admission bind fraction);
- `tau_floor_bind`: in the sim the reserve's timer terms sit at their floor (stage 0: 1.00), so G's L operates as the constant 2.05 ms and G7's is pinned at 7.2 ms (§2.3, §2.5). Every gate result is scoped to its constant.
- The share of rows still in start-up past 15 s, per arm and W (§2.7).
- The plateau gauge per arm (§6.1).
- The stall rate per arm and kind.

## 9. Budget, run plan, abort classes, stopping rule

**Rows.** 4 arms × 13 static cells × 12 seeds = 624; 4 × 20 at W 2048 = 80; the identity row: **705**, plus 6 smoke rows (not data). Top-up at most 4 × 14 × 4 = 224.

**Time.** Stage 0b ran 46 rows at ≈ 18 concurrent in ≈ 12 min including four concurrent builds (≈ 8 rows/min on 20 CPUs). The grid needs ≈ 90 min; a full top-up ≈ 30 min more. Far inside 5 h; no VM.

**Launch.** `DRUSTFLAGS="--cfg tokio_unstable" dcargo.sh gs1 <launch commit> 'bash /src/docs/derivations/reg-gate-static-screen/grid.sh'` (fresh target volume). `grid.sh` builds once, runs the smoke (one W 512 row per arm at seed 999, G7's checking L = 7.20 ms; one G7 W 2048 row at seed 999 checking L and that the gate acts; G7 at the default store s42 byte-equal to stage 0b's row), then M, R, G and G7 concurrently (P = 5 each, port bases 20 000 / 22 000 / 24 000 / 34 000; the control after each arm's static cells at base + 1 000) and the identity row (port 26 000). It then writes `/out/GRID_DONE` and waits (up to 1 h) for `/out/TOPUP`. The host runs `sgs.py topup` on the rows and writes the listed cells, or `none`, to `/out/TOPUP`; the top-up then runs in the same container on the same binary (round 2 §7.1: a rebuild is not byte-reproducible). In parallel, `relid.sh` at the launch commit, compared with the two base builds of `relid.out` by `relid_cmp.py` → `identity-r.txt`. Then `sgs.py score <rows> --idm <new idM -c.log> <fid -c.log> > reg.out`, and `sgs.py rows > rows.out`.

**Abort classes (priority order).**

| class | token | action |
|---|---|---|
| build failure | `cargo test --no-run` non-zero (`build-*.txt`) | fix the build; re-run every arm on the new binary |
| binary mix-up | rows of one stage carry more than one `bin_sha` in `done` | stop; nothing is scored |
| row failure | `rc` ≠ 0 in `done` / `[FS] outcome` ≠ `client_ok` | NO_DATA, counted per arm (§5) |
| docker / host | the container exits before `all_done` | re-launch the missing rows at the same seeds, same binary (`docker exec`); recorded |
| port collision | `client_err` at set-up on many rows of one arm | delete those rows unread, fix the bases, re-run them; recorded |

**Stopping rule.** One grid, one top-up round, one scoring. No cell is replaced or rerun after any scored field is read; a void stands. If the run passes 5 h wall time, the container is stopped at that point and the rows that completed are scored at the n they reached (NEEDS-MORE or UNSCOREABLE where n falls short).

**Storage.** Rows are reduced with `sim-c8-honest-inputs/extract.py`'s method extended to the `[HOFF]`, `[QCC]`, `[FSCC]` and `[GATES]` lines `sgs.py` reads, tarred `--owner=0 --group=0 --numeric-owner` and xz-compressed, sha256 stated with the results.

## 10. Open questions for the final review (before the scored stage runs)

1. **The held start-up windows at static stores** (§2.6) are declared on R, G and G7, not fixed. The seam does not remove them, and nothing in the sim's clock explains them (BBR does not exit start-up on app-limited samples). They inflate β, so every gate-arm result at static stores is scoped to them. A VM row with `bbr_rs` and the pool knob would show whether the VM holds them too; none exists.
2. **Own controls and plateau differences** (the review's call): with own controls, D2 can read "G7 ADDS STORE" while G7 carries at least R's goodput at every W (P5 predicts that direction, and R's own control may sit below its plateau). The per-cell flag and the plateau gauge (§6.1) are registered to catch it. Should the reviewer prefer to score D2 on the absolute per-cell reading instead, that change must come before the grid.
3. **P8 against stage 0b.** P8 (W₉₅(G7) − W₉₅(G) in 0–55) was registered before G7's rows were read and stands; stage 0b suggests the difference may be larger, because G's small reserve, not a threshold shift, is what moves the 2 ms gate at W 320.
4. **Release identity** passes at `999fb48b` (`relid.out`, `identity-r.txt`: binary, `.text` and `.rodata` identical to `67a5ba59`, whose two builds agree). Later commits touch only docs; `identity-r.txt` is regenerated at the launch commit.
5. **binid on GitHub** ran red on the push of `2dc69591` (the four-line seam; run 47054846563), as `relid.out` shows locally. The fix (`999fb48b`) touches only `hoff_gate.rs` and docs, which binid's path filter does not watch, so binid will not re-run on its own. A `workflow_dispatch` run on the branch would confirm it on GitHub. The path filter not watching the engine's own files is a hole worth closing (not done here).
6. **All G7 evidence is from the `2dc69591` binary** (the four-line form). The one-line form at `999fb48b` builds with `test-seams` and passes `sim_determinism`; the grid's smoke re-checks G7's L on the launch binary.

## 11. Files (`docs/derivations/reg-gate-static-screen/`)

| file | what |
|---|---|
| `rows.sh` | the per-arm runner (round 2's, unchanged) |
| `stage0.sh`, `st0.py`, `st0.out`, `stage0-rows.txz` | stage 0: runner, readout, output, rows (19, full logs) |
| `vmterms.py`, `vmterms.out` | the VM's gate latency terms per plan-69 K row (input: `docs/l1-raw/hoff69/69b/k/diag-ld.tgz`, extracted) |
| `power0.py`, `power0.out` | the control and power check on round 2's rows (`sim-c8-honest-inputs/r2-extract.txz`) |
| `sgs.py` | the scorer (voids, witnesses, W₉₅, decision lines, predictions, readouts) |
| `smoke_sgs.py`, `smoke_sgs.out` | the synthetic drive of every line |
| `fixture.out` | the end-to-end run on real-format files with G7-named rows (not a result) |
| `g7dyn-s42-stage0b-c.log` | stage 0b's G7 default-store s42 row (the launch identity reference) |
| `relid.sh`, `relid_cmp.py`, `relid.out` | witness R: release builds at the base (twice) and at the seam commits, compared |
| `identity-r.txt` | witness R at the latest checked commit (regenerated at launch) |
| `stage0b.sh`, `s0b.py`, `s0b.out`, `stage0b-rows.txz` | stage 0b and G7's stage 0: runner, readout, output, rows (46, full logs) |
| `grid.sh`, `topup.sh` | the scored stage's runners |
| `grid-done.txt`, `grid-log.txt` | the scored stage's row ledger (`rc`, time, `bin_sha`) and timestamps |
| `extract_gs.py` | the storage extract (§12) |
| `grid-rows-{M,R,G,G7,idM}.txz`, `grid-failed-stdout.txz` | the scored rows, reduced (§12), and the failed rows' stdout |
| `reg.out`, `rows.out` | the scored output and the per-row readout |
| `review/` | the final review's post-hoc material (not a rescoring): `reg_whatif.out` (the six disk rows included), `d4sens.py`, `integ.py`, `btail.py`, `vmbeta.py`, `vmLR.py` |
| `check_r.sh` | the former witness-R check (only tests/ and docs/ differ); superseded by `relid.sh` once `src/` changed |

## 12. Result (scored once, 2026-12-03; `reg.out`, `rows.out`)

**What ran.** Registration locked at `5092603e` (pushed before any scored row). `grid.sh` in Docker on one fresh target volume: start 08:04:03Z, smoke ok 08:14:40Z, grid `all_done` 09:24:54Z, top-up done 09:30:20Z (`grid-log.txt`). Every row in `grid-done.txt` (743, smoke and identity rows included) carries one `bin_sha` `cb57e02b…26c8`. Smoke: one W 512 row per arm passed its echoes (G7 L = 7.20 ms); G7 W 2048 s999 read L = 7.20 and client hand_bind leg 0 = 0.726; G7 at the default store s42 was byte-equal (`-c.log`) to stage 0b's row. `sgs.py topup` listed W 320 and 512 (M short of n = 8 there), and seeds 421–424 ran at both for every arm. Scored once with `sgs.py score … --idm` → `reg.out` and `sgs.py rows` → `rows.out`.

**Witnesses.**
- R (release identity) PASS at `5092603e` (`identity-r.txt`).
- I (identity row) PASS: M W 320 s42 `-c.log` is byte-equal to round 1's fidelity row (`sim-c8-honest-inputs/fid-rows.tgz`).
- Arm witnesses PASS on every surviving row: M 141, R 182, G 181, G7 183.
- The gate acts at W 2048: hand_bind leg 0 median 0.73 on G and on G7.

**Voids (§5, in order), from `reg.out`.**
- NO_DATA 19: M 18 (`virtual_limit`; seed 412 at all 13 static cells and the control, plus W 320 s406, W 352 s405, W 448 s407 and W 512 s404), G7 1 (W 512 s404; an infrastructure row, below).
- LOST-PATH 14, M only.
- SOURCE-COLLAPSE 8, M only.
- STALL-late 2, M.
- STALL-pre 14, M; these void goodput fields only.
- STATIC-WITNESS 0. No cell is void.
- Every arm's control has n ≥ 17 and every static cell n ≥ 8. R, G and G7 lost no row to classes 2–5.

**Deviation, stated: infrastructure rows.** `grid-done.txt` has 25 rows with `rc` ≠ 0, not 19.
- **Six ran on a full disk.** They panicked at set-up with `No space left on device` in the container's temp dir (08:22–08:30Z) and left no row files: G W 224 s407 and s408, G W 256 s411, R W 256 s405, R W 288 s402, M W 256 s403 (`grid-failed-stdout.txz`). The Docker disk was 97 % full during the run and was freed after the grid. §9 classes them NO_DATA, and the final review accepts that; the stopping rule forbids rerunning them into the score. The scorer reads row files, so it does not list them, and they are in no n.
- **G7 W 512 s404** belongs with them: 12 events in 0.03 s of wall time, then the 30 s client time-out, with no transfer. G7's port base 34 000 lies inside Linux's default ephemeral port range (32 768–60 999); that is a possible cause, not shown.
- A row already running when the disk filled could have finished `rc=0` with a cut trace. None did: on all 730 other rows the last client `[DIAG]` tick lies within 1 s of `virt_s`, and no two consecutive client ticks are more than 0.3 s apart (the tick is 0.25 s).
- **What-if (UNSCORED; the reviewer reran the six rows on the same binary; `review/reg_whatif.out`).** Every statement and prediction reads the same with them included:

| reading | scored | with the six rows (unscored) |
|---|---|---|
| D2 | NOT SEPARATED | NOT SEPARATED |
| D2 W 256 (G7 − R) | −0.08 [−0.22, +0.05], n 11 | −0.09 [−0.18, +0.04], n 12 |
| D2 W 288 (G7 − R) | −0.13 [−0.22, +0.02], n 11 | −0.13 [−0.44, +0.05], n 12 |
| D4 | G7 KEEPS A SPILL, PARTLY REDUCED | the same |
| S_G7 − S_M at W 256 (P3c) | (+0.0007, +0.0031) | (+0.0007, +0.0039), still shown |
| D4′ | R KEEPS MAIN'S SPILL; S_R < S_M shown at [320] | the same statement; S_R < S_M shown at [288, 320] |
| predictions | P7 refuted, the rest hold | the same |

- **Recommended, not built:** a free-space and row-file check in `grid.sh`, so a full disk stops the run instead of turning rows into NO_DATA.

**Controls (own W 2048, Mbit/s):**
- M 105.71 [105.65, 106.31], n = 17
- R 109.90 [109.33, 110.42], n = 20
- G 111.49 [111.40, 111.57], n = 20
- G7 111.54 [111.51, 111.57], n = 20

Plateau gauge: M 1.016, R 1.005, G 0.999, G7 1.000, all at W 768. M's own control sits below its static plateau, as its ProbeRtt artefact predicts.

**Decision lines (verbatim from `reg.out`).**
- **D2 (G7 against R, paired, W 256–384): NOT SEPARATED (no two adjacent cells on one side).**
  - Per cell, G7 − R in Mbit/s: 256 −0.08 [−0.22, +0.05]; 288 −0.13 [−0.22, +0.02]; 304 −0.18 [−0.42, +0.04]; 320 +0.14 [−0.33, +0.40]; 336 +0.03 [−0.28, +0.14]; 352 −0.29 [−0.56, −0.11]; 384 −0.24 [−0.32, +0.14]; n 11–16 pairs.
  - Only W 352 is shown, below zero. Every median is within 0.3 Mbit/s, about 0.3 % of the plateau.
  - Beside it, W₉₅(G7) − W₉₅(R) = 29.8 [20.8, 38.1]. This is a plateau difference: G7 carries more than R from W 448 up (+0.29, +1.87, +1.51, +1.07 at 448–768; +1.56 at W 2048), so it needs more store to reach 95 % of a higher plateau. This is §10 question 2's case, which is why D2 is paired.
- **D4 (the spill on G7): G7 KEEPS A SPILL, PARTLY REDUCED: S < 0.150 shown at [256, 288, 320]; S_G7 > S_M shown at [256] only.** The same statement holds at 0.133 and 0.158.
  - The reduction is S_G7 − S_M = (+0.0007, +0.0031) at W 256 (paired).
  - The deficit c − S: G7 0.1327 / 0.1085 / 0.0870 against M 0.1345 / 0.1071 / 0.0839 at W 256 / 288 / 320.
  - The spill is kept at full size. The "partly reduced" is a shown difference of 0.002 in share at one cell.
- D4 [reported] on G: **G KEEPS A SPILL, REDUCED**: S_G > S_M shown at 256, 288 and 320; deficit 0.1051 / 0.0844 / 0.0598.
- D4′ on R: **R KEEPS MAIN'S SPILL**, with S_R < S_M shown at 320.
- D4″ on M (the premise check): **M KEEPS ITS SPILL**.
- D2 [reported] on G: **THE GATE (G) CARRIES MORE THAN bbr_rs ALONE AT THE SAME STORE, +0.29 to +2.34 Mbit/s** at every band cell.
- D1 and D3 are reported, with no statement:
  - W₉₅(G7) − W₉₅(M) = 42.8 [34.5, 50.9]. Main's-control reading −37.2, flagged MAIN'S-CONTROL DISAGREES; LATE-rate reading 45.1; post-exit not computable; PER-CELL GOODPUT CONTRADICTS at [336, 352].
  - W₉₅(R) − W₉₅(M) = 13.0 [1.7, 23.8]. Main's-control reading −38.0, DISAGREES; LATE-rate reading 21.1.
  - On G: W₉₅(G) − W₉₅(M) = 7.8 [0.6, 15.6].

**W₉₅ at each arm's own control (reported):** M 321.4 [313.7, 327.9]; R 334.4 [326.2, 341.2]; G 329.2 [327.2, 330.7]; G7 364.2 [359.4, 366.4]. All are on the grid and each is the arm's only crossing.

**Predictions (§7).**

| # | reading | result |
|---|---|---|
| P1a | W₉₅(M) 321.4 [313.7, 327.9] | HOLDS |
| P1b | S_M within band at 9 of 9 cells | HOLDS |
| P2 | \|S_R − S_M\| within ±0.02 at 256–320 | HOLDS |
| P3a | S_G > S_M shown at 288 and 320 | HOLDS |
| P3b | S_G(320) 0.1068 [0.1043, 0.1088] | HOLDS |
| P3c | \|S_G7 − S_M\| within ±0.02 at 256–320 | HOLDS |
| P4 | W₉₅(G) 329.2 | HOLDS |
| P5 | D2 NOT SEPARATED | HOLDS |
| P6 | G hand_bind leg 0: W 320 0.08, W 768 0.69 | HOLDS |
| P6′ | G7 hand_bind leg 0 at W 320: 0.00 | HOLDS |
| P7 | D4 reads PARTLY REDUCED, not KEEPS MAIN'S SPILL | **REFUTED** |
| P8 | W₉₅(G7) − W₉₅(G) = 35.0 [30.1, 37.9] | HOLDS |

P7 is refuted as scored, by the sign clause: S_G7 > S_M is shown at W 256 by 0.0007–0.0031 in share. Beside it (`review/d4sens.py`): at W 256, 7 of 9 seed pairs are positive with a mean difference of +0.0004, and dropping any one of 7 of the 9 pairs removes the result. W 288 and 320 lean the other way (medians −0.0034 and −0.0023). D4's sign clause had no multiplicity guard, unlike D2's two-adjacent-cells rule: a registration gap that both reviewers missed. P3c's ±0.02 band holds at the same cell. The spill is kept at full size.

**Readouts (`reg.out` per-cell, `rows.out` per row).**
- **The gate at VM reserve does not bind at small stores.** G7's hand_bind is 0.00 on both legs at every static W from 192 to 448. It is 0.08 / 0.14 at W 512 / 640 and 0.73 at W 768 and at the control. G's leg-0 hand_bind rises from 0.00 at W 192 to 0.17 at W 512, 0.29 at 640 and 0.69 at 768.
- **The gate's bound never binds on G7 at small stores (ledger K15).** On G7 leg 0 the per-window B p95 is 52–70 datagrams and the window max about 100–133 at W 256–448, below β₀ (135–211, held start-up window) and below even the 97 of the W 2048 control (start-up left). So an honest R would still close under 5 % of turns: the sender is store-limited first, and the held window widens the margin 2–4×; the two are not separated. The median B (0 on the gate arms, 14–20 on R) reads `tx` from the owner's published view, which an armed owner republishes more often. That caveat is confined to the median: R's tail at W 320 (p95 67, max 119) matches G7's (60, 121). The verdict is recorded as ledger row K15 (DEGENERATE in the sim at static W 192–448).
- **β is inflated.** β on G7 leg 0 is 139–240 datagrams at W ≤ 448 (G 45–70), against a per-window B p95 of 52–70. L is constant: 7.20 ms on G7 (pinned by the seam) and 2.05 ms on G (`tau_floor_bind` reads 1.00).
- **The held start-up windows (§2.6) hold on the grid.** Every R, G and G7 static row up to W 448 is still in start-up after 15 s. The leg-1 exit is at 43–54 s, so the post-exit reading is not computable there. R stays in start-up up to W 768 and G7 up to 512 (0.83 at 640, 0.00 at 768). On R (gate off) hand_bind is the gauge's shadow model, the would-be state at L = 3.00 ms; its leg 0 jumps from 0.14 to 0.98 between W 448 and 512, with B 16 → 151 and quinn's leg-0 window 467 → 270 datagrams: a controller state change on leg 0 between those cells, reported and not interpreted.
- **Store at cap:** 1.00 on M and R at every W. G falls from 1.00 to 0.11 at W 768; G7 holds 0.99–1.00 up to W 448, then 0.94 / 0.70 / 0.00.
- **Spill edge** (the smallest W with S ≥ 0.150 shown): G 448, G7 640, M and R none on the grid.

**Answers (§1, as the outcomes table maps them).**
1. **The gate machine keeps the spill at W 256–320.** No mechanism verdict comes from G7 there: with hand_bind 0.00 at every W ≤ 448, G7 is `bbr_rs` with an inactive gate, and its spill is main's size. The live-gate evidence is G: it closes on 4–14 % of turns (leg 0, W 256–448) and cuts the deficit from 0.133 / 0.109 / 0.087 to 0.105 / 0.084 / 0.060 at W 256 / 288 / 320 without removing it. There is no spill at the default store (share 0.165–0.172, §2.6), and the spill edge is W 640 on G7 and 448 on G. So "the link-queue price Q has work on the gate machine" (§6.2) applies only where a store law forces the cap below about 450–640.
2. W₉₅ of each machine against its own plateau: G7 364.2, G 329.2, R 334.4, M 321.4. The differences come with no statement (D1, D3); against round 2's 324.8 they are reported only.
3. **At W 256–384**, G7 and `bbr_rs` alone are not separated on goodput at the same store (D2). From W 448 up, G7 carries 0.3–1.9 Mbit/s more than R at four adjacent cells (448–768); G7's higher W₉₅ comes from that higher plateau. The 2 ms gate carries 0.3–2.3 Mbit/s more than R from W 256 to 384.

Scope: the simulator; the `bbr_rs` start-up windows held at static stores (§2.6); L pinned at 7.2 ms (G7) or the sim's 2.05 ms (G); M as share anchor only. G7's results at W ≤ 448 are re-scoped to `bbr_rs` with an inactive gate (K15). Nothing here measures the VM.

**Storage.** Rows were reduced by `extract_gs.py` (client `[DIAG]` ticks, `[C8CONV-S]`, `[HOFF]`, `[QCC]`, `[GATES]`, `[FSCC]`, `[FS]`, `[SIM]` and seam lines unchanged; `-drv.out` copied) and tarred `--owner=0 --group=0 --numeric-owner`, xz -6. Unpacking the five archives into an empty directory and rerunning `sgs.py score` and `rows` reproduces `reg.out` and `rows.out` byte for byte. sha256:

| file | rows | sha256 |
|---|---|---|
| `grid-rows-M.txz` | 183 | `78b7a8001b70771e9e8b589a6e372c120be285739e844fdd968099fcd6ac0e91` |
| `grid-rows-R.txz` | 182 | `7822e19d5bac168a89e2dfd4f03cdd112c8fe4bc915ccc17fdab8dfc70824cc6` |
| `grid-rows-G.txz` | 181 | `e99743893060d72efd84264f90754dac100fc7304d3b2aa612081ffd6db54386` |
| `grid-rows-G7.txz` | 184 | `8d375462e2f84b3d1e06d9b0b8729b88eb2ed2f930c1291e584f1a543fbe81c2` |
| `grid-rows-idM.txz` | identity row (full logs) | `381e4be24b8c0e06e471420dd385f146eafdbaf0253ecb737679baab243fdd51` |
| `grid-failed-stdout.txz` | stdout of the 25 `rc` ≠ 0 rows | `72a000f9fdbace25650d35ebe034365133bf7baf0b041e60312c680f822631a9` |
