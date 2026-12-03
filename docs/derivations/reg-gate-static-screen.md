# reg-gate-static-screen: does the gate machine keep a fast-leg spill at fixed small stores? (registered simulator screen, 2026-12-03)

Node: `place-defect-spill-queue` (next step 2 of `place-target-machine.md` §5). Spec: `place-target-machine.md` §5.1; pattern: `sim-c8-honest-inputs.md` round 2 (§5) and `place-load-law.md` §5.3 / §9.1.
Status: **stage 0 (fidelity) run and reported, not scored (§2). Registration (§3–§9) committed and pushed before any scored row. Not run: waiting for review.** Fairness is locked here; nothing is re-scored after the rows are read.

## 0. Head

- **Question.** At c8 in the simulator, with the store held static (`RWM_STORE_PATH_POOL` = W/2), does the gate machine (`RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1`) still leave the slow leg under-fed while the fast leg queues (the spill), and how much store does it need for 95 % of main's rate, against main and against `bbr_rs` alone?
- **Arms:** M (main), R (`bbr_rs` alone), G (the gate machine). One binary, one container.
- **Cells:** W ∈ {192, 224, 256, 288, 304, 320, 336, 352, 384, 448, 512, 640, 768} and the W 2048 control.
- **Seeds:** 401–412 (n = 12) on the static cells, 401–420 (n = 20) at W 2048, top-up 421–424 (one round). All fresh.
- **Primary statistic:** W₉₅ against **main's** W 2048 goodput (one reference rate for all three machines, §6.1), bootstrap differences between arms. **Spill:** the slow leg's source share against 0.9 × its capacity share (0.150) at W 256–320.
- **Decision lines:** D1 G against M; D2 G against R (attribution); D3 R against M; D4 the spill on G (with the same reading on R and M).
- **Predicted:** G needs less store than M and than R (D1, D2), R is not separated from M (D3), G keeps a spill, reduced (D4).
- **Declared fidelity gaps (§2.3):** the sim's gate reserve L is the constant 2.05 ms (VM 6.9–10.0), so β, B and the sender wait run at ≈ 0.3× the VM's; on one of six stage-0 rows `bbr_rs` keeps leg 1 at its start-up window. Main at the default store does not reproduce the VM (every row stalls); the scored cells are static, where main's fidelity passed in round 1.
- **Budget:** 528 rows plus the identity row, ≈ 70 min at stage 0's rate; worst case with a full top-up ≈ 1.8 h. Docker only, no VM.

## 1. The question and its answers

`place-target-machine.md` §5 decided that placement's c8 fix targets the gate machine's form, and that a law for it is scored where the gate is open. Its §2 left the gate machine at a static store unmeasured: no gate-on VM row ever ran with the pool knob. In the reviewer's n = 1 simulator rows the gate opens gradually as the store shrinks (hand_bind leg 0: 0.68 at W 768, 0.10 at W 320), and its source share at W 320 is 0.124 against main's 0.087.

This screen answers three things:
1. **Does the gate machine keep the spill** at the stores where main spills (W 256–320, main's share 0.03–0.08)? If it does, the derivation of a link-queue price Q (`place-target-machine.md` §5, next step 3) has work on the gate machine too. If it does not, Q is not needed there.
2. **How does its W₉₅ compare with main's**, and with the round-2 named baseline 324.8?
3. **Is it the gate or the controller?** R isolates `bbr_rs`.

It cannot answer what the VM's gate does at these stores: its reserve is not the VM's (§2.3).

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
- **R reproduces R4** on every field: source share 0.150 against 0.152, B 970 against 885, sender wait 96 / 127 against 92 / 160 ms, wire RTT within 1–4 ms.
- **G reproduces the gate machine's split and occupancy:** source share 0.172 against 0.167–0.168, hand_bind 0.73 / 0.81 against 0.71–0.72 / 0.84–0.85, occupancy 548 against 520–549, never at cap, wire RTT within 1–4 ms on both legs (5 of 6 rows). Its reserve, β, B and sender wait are ≈ 0.3× the VM's (§2.3).
- **M does not reproduce main at the default store** (known: `place-target-machine.md` §4.3). The sim's main holds B ≈ 0 where the VM's holds 730–804, its dynamic cap swings to ≈ 1 250 and pins, and every row stalls. The screen does not score main at the default store. On the static cells main's fidelity passed in round 1 (F1–F3, `sim-c8-honest-inputs.md` §1.1), and the identity row above reproduces that row byte for byte.

### 2.3 Declared gaps, with their predicted effect

**The gate reserve L (not fixed; declared).**
- **Why.** L = τ_o + ℓ_o + τ_p + ℓ_p (`hoff.rs:84`). On the VM (69b K G rows, `vmterms.out`) τ_o ≈ 3.0 ms and τ_p ≈ 3.2–4.4 ms are the p99 of 1 ms timers firing late, and ℓ_o + ℓ_p ≈ 0.6–1.2 ms is work time, so L reads 6.9–10.0 ms (row medians, leg 0; 7.2–7.5 on four of six). In virtual time a 1 ms timer fires at 1 ms and work takes no time: τ_o 1.05, τ_p at its 1 ms floor, ℓ = 0, L = 2.05 ms. `tau_floor_bind` reads 1.00 on every G row: **rule 18, the sim's L operates as a constant.**
- **No existing knob moves it.** The gate's term override `fix_terms` is `#[cfg(test)]` inside the crate (unit tests only), and no env reads L. `SIM_CPU_US` adds per-datagram send cost, which throttles the socket for every arm and would move main off its replicated fidelity (§2.1 identity), not L. A new test seam is outside this screen (§10, open question 1).
- **Effect on β:** β = R·L/s is linear in L, so β_sim/β_VM ≈ 2.05/7.2 ≈ 0.28. Measured: 27.7 / 5.6 against 83.5–101 / 16.8–19.0 (0.27–0.33). The gate holds B ≈ β, so B (19 / 6 against 78–90 / 16–18) and the sender wait B/x ≈ L (2.3 / 3.1 against 7.8–9.5 ms) scale alike.
- **Effect on the split at saturation: none measurable** (share 0.172 against 0.167–0.168, hand_bind within 0.02).
- **Effect at static stores (predicted, not measured).** The gate closes a leg only once its backlog B reaches β. While the store, not the window, limits the sender, a leg stays open until its window plus β are full: in the sim cwnd₀ + β₀ ≈ 280 + 28 ≈ 308 and, both legs, ≈ 508; on the VM 242–246 + 84–101 ≈ 330–347 and ≈ 525–565. So the sim's gate starts to hold at a store ≈ 25–55 symbols smaller than the VM's.
  - **Direction:** at a given W the sim's gate binds at least as often as the VM's would, so the sim reads the gate's effect on the split **optimistically**.
  - **Size, on W₉₅(G):** at most the threshold shift (≈ 25–55) if the gate's binding is what lowers G's crossing. Where the gate is open with B = 0 (the reviewer's n = 1 rows at W 320 / 384: hand_bind 0.10 / 0.13, B 0 / 0) β does not enter, and the bias is smaller.
  - It is declared, not scored. Every G result of this screen is "the gate machine with a 2 ms reserve".

**`bbr_rs` keeps leg 1 at its start-up window on some rows.**
- G s7 holds leg 1's quinn window at 384 datagrams (≈ 479 kB, the controller's initial window) with wire RTT 181 ms, and its `[QCC]` leg-1 mode reads S (start-up) on 82 of 128 late reads, against 0–40 on the other five rows (B, bandwidth mode, on 85–126).
- The other five rows read 190–196 datagrams and 89–101 ms, as the VM's 177–181 and 89–92 ms. The reviewer's 300 MB s42 row (182 ms) is the same state.
- **Effect:** such a row puts a deep queue on the slow leg (≈ 130 ms more loop). At a static store that costs store on leg 1, so it lowers the row's goodput at small W. It is reported per row (`qcwnd 1 dgr`) and per cell; it is not a void, since it is the controller's own behaviour, and it would show on the VM if the VM's start-up exit were as fragile. Whether the VM's is, is not known here (§10, open question 2).

**Main's default-store stalls.** All six M rows stall late at the default store. They are not used: the scored stage has no default-store cell, and its W 2048 control is the pool ceiling 2 048 over the dynamic law (pool 1 024), which main's W 2048 rows run below part of the time (§5).

### 2.4 Fidelity verdict (reported)

At the default store the simulator reproduces the gate machine's split, occupancy, hand_bind and wire queues, and `bbr_rs` alone in full. Its gate reserve is a 2 ms constant, so its β, B and sender wait are ≈ 0.3× the VM's, and it reads the gate's effect at small stores optimistically by up to ≈ 25–55 symbols of store. Main is not reproduced at the default store and is not scored there.

## 2.5 G7: the gate at the VM's reserve; which arm decides (registered 2026-12-03, before any G7 row was read)

The review (Fable, on `bd676aa7`) asked for the reserve to be fixed rather than declared. `RWM_TEST_HOFF_L_MS` (test-seams only, `2dc69591`) pins the gate's L at the given value, split evenly over the two timer terms with ℓ = 0; arm **G7** is G with `RWM_TEST_HOFF_L_MS=7.2` (the VM's median L, `vmterms.out`).

**G7's stage 0** (`stage0b.sh`: default store, seeds 42, 7, 11, 501, 502, 503, the same binary as stage 0b). It **passes** if all of these hold, on medians over its six rows against plan 69's VM G rows (K G and G1 CAND, §2.2):
1. executes: `[HOFF]` L = 7.20 ms on every gate=on client line, every row;
2. B leg 0 within 0.75 × 78 to 1.25 × 90 (58–113) and leg 1 within 0.75 × 16 to 1.25 × 18 (12–23);
3. β leg 0 within 0.75 × 83.5 to 1.25 × 101 (63–126) and leg 1 within 0.75 × 16.8 to 1.25 × 19.0 (12.6–23.8);
4. sender wait leg 0 and leg 1 within 0.75 × 7.8 to 1.25 × 9.5 ms (5.9–11.9);
5. the leg-1 start-up exit (§2.6) before 2 s on every row.

**Which arm decides, fixed now:** if G7 passes, **G7 decides D1, D2 and D4** and G (the 2 ms reserve) is reported beside it on every line. Otherwise **G decides**, scoped to its 2 ms reserve, and G7 is reported. Prediction: W₉₅(G7) − W₉₅(G) lies in 0–55 (§2.3's threshold shift).

**Arm-off identity:** on the seam binary M, R and G at the default store s42 must be byte-equal (`-c.log`) to stage 0's rows (built without the seam), and M W 320 s42 to round 1's fidelity row. **Release identity:** `relid.sh` builds `raptorpath` in release (crate dir, same paths) at `67a5ba59` twice and at `2dc69591`; binary, `.text` and `.rodata` must be equal.

## 3. Instrument and binary

- **Binary.** `sim_full_store` built at this registration's commit (main `67a5ba59` plus test code and docs only), `--release --features sim,test-seams`, `RUSTFLAGS="--cfg tokio_unstable"`, in one Docker container with a fresh target volume. The identity row runs in the same container on the same binary (round 2 §7.1: a rebuild is not byte-reproducible).
- **The controller witness** (`c02b4448`, `tests/sim_support/mod.rs`, test code only): the sim child prints `[FSCC] quic_cc=<value>` from `raptorpath::gates::get().quic_cc`, the resolved gate value `transport/quic.rs` `quic_cc_mode` selects on (`-` = unset, quinn's BBR). quinn's own echo is an `info!`, and the sim child has no tracing subscriber.
- **Witness R (release identity).** This branch differs from `67a5ba59` only under `raptorpath/tests/` and `docs/`, neither of which enters `cargo build --release -p raptorpath`. `check_r.sh 67a5ba59 <head>` writes `identity-r.txt`; the scorer reads its `RESULT` line. The committed file is the pre-check at the registration commit; it is regenerated at the launch commit after the run.
- **Witness I (identity row).** M W 320 s42 in the grid container must be byte-equal (`-c.log`) to round 1's fidelity row (`sim-c8-honest-inputs/fid-rows.tgz`). Stage 0 already shows it on a sibling build.
- **Cell:** `sim_full_store.rs` defaults (SIM_LEG0 `100,2,6,0.0253,1250000,6.3`, SIM_LEG1 `20,15,10,0.0476,1250000,3.5`), Bulk, reliable, 600 MB, `FS_LIMIT_S` 120. Rows last 43–61 s of virtual time (stage 0), never 4 s.
- **Store:** `RWM_STORE_PATH_POOL` = W/2 (`rows.sh`, as round 2): the dynamic law runs and the pool ceiling 2·pool = W binds over it. Not `RWM_STORE`.

## 4. Arms, cells, seeds, n

| arm | env | machine |
|---|---|---|
| M | none | main: quinn's BBR, gate off |
| R | `RWM_QUIC_CC=bbr_rs` | `bbr_rs` alone, gate off |
| G | `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` | the gate machine |

- **Cells.** Static W ∈ {192, 224, 256, 288, 304, 320, 336, 352, 384, 448, 512, 640, 768}, plus W 2048 (pool 1 024), the control.
  - Up to 768 as the spec asks: the gate's transition is gradual up to there (n = 1: hand_bind 0.10 at 320, 0.27 at 512, 0.68 at 768).
  - Dense at 288–352 to bracket main's crossing (round 2: 324.8) and G's predicted one (below 320, §7).
  - 512 and 640 so that a re-dip of a non-monotone curve (the reviewer's n = 1 G rows read 0.979 at W 384 and 0.958 at W 512 of their own control) is seen.
- **Seeds.** 401–412 on every static cell (n = 12), 401–420 at W 2048 (n = 20), for every arm. Top-up 421–424 (§5.4). Fresh: used before are 7, 11, 42, 101–108, 201–216, 221–224, 231–244, 501–503 (stage 0) and 999; 301–324 are named in round 3's unregistered draft and are avoided.
- **Power** (`power0.py` → `power0.out`, round 2's M rows, not a result of this screen):
  - W₉₅(M) against M's own W 2048 control reads 320.6 on round 2's rows (324.8 against round 2's pooled control). Its 90 % bootstrap range is 312.8–331.7 with a 10-row control and 12-row static cells, 314.7–331.5 with a 20-row control: the control's n beyond 16 buys little, the static cells set the width (≈ 17).
  - So a W₉₅ difference of ≈ 20 or more between arms is resolvable; smaller differences read NOT SEPARATED.
  - The share has power: main's per-seed sd is 0.0034–0.0037 at W 256–320, so the 90 % interval of a 12-row median is ≈ ±0.003, against the 0.150 line and against arm differences of ≥ 0.01.

## 5. Voids, n and top-up (applied blind, in this order, before any scored field is read)

1. **NO_DATA:** `[FS] outcome` ≠ `client_ok` (including the lost-path `virtual_limit` rows of round 1).
2. **LOST-PATH (row):** a completed static row whose client LATE `[DIAG] win=O/C` reads C = W/2 on consecutive ticks spanning ≥ 2.0 s (the pooled cap counting one live path; `place-load-law.md` §5.3, round 2 §6.6). Void in every field.
3. **SOURCE-COLLAPSE (row, 2 s):** a completed static row whose LATE `[DIAG] src=` stays below half the row's LATE median for ≥ 2.0 s of consecutive 0.25 s ticks **with the cap at W** (C = W on every tick of the run), not starting on the first LATE tick and not touching the last four (`place-load-law.md` §5.3, `posthoc9.py`). Void in every field.
   - **Deviation, stated:** `posthoc9.py` read "the window still at W" as occupancy = cap (O = C). The gate machine runs below its cap by design (stage 0: at cap on 0.00 of ticks), so that reading would never void a G row: arm-asymmetric. Here it is read on the cap, C = W. On round 2's 2 344 rows the O = C reading flags 60 static rows and the C = W reading 52; all 52 are among the 60, and the 8 others have C ≠ W in the run (the pooled cap at W/2), which class 2 takes first.
   - **Parser:** `posthoc9.py`'s `[DIAG]` regex matches only the slim extract's line format and silently finds nothing in full logs. `sgs.py late_ticks` matches both: on round 2's extract it finds FWX W 304 s203 (7.5 s) and M W 224 s209 (7.0 s), the two collapses `place-load-law.md` §8.1 and §9.1 name, and on full logs it reads every client LATE tick (stage 0's identity row: 131 ticks).
4. **STALL by kind** (`stall2.py`, unchanged): late voids the row; pre voids its goodput fields only.
5. **Static-store witness** on the survivors: C = W on ≥ 95 % of LATE ticks, at every static W (up to 768). A failing row is void; more than one in a cell voids the cell. On the gate machine the cap is set at W while the store may not fill it: that is checked on C, and the occupancy-at-cap share is a reported gauge (§8).
6. **n per cell and field:** a static cell needs n ≥ 8 for goodput and for share; the W 2048 control needs n ≥ 16 for goodput.

**The W 2048 control takes classes 1 and 4 only** (NO_DATA, STALL), as in round 2. Classes 2, 3 and 5 are defined on a cap held at W, and at W 2048 the cap is the dynamic law under the 2 048 ceiling: on the reviewer's n = 1 rows main's W 2048 cap is at 2 048 on 0.83 of LATE ticks, R's and G's on 1.00. A dip of the control's cap is part of the reference machine's rate, not a fault of the row.

**The pass path, checked on real static rows** (not data): the reviewer's n = 1 static rows (same engine source, 300 MB, Windows build) renamed to this screen's arms and read by `sgs.py`'s own functions. Every arm's echoes pass except `[FSCC]` (absent in those rows, as expected); C = W on 1.00 of LATE ticks at W 320, 384, 512 and 768 for G and at W 320 for M and R, so the static-store witness does not void the gate machine's large-W cells by construction; no lost-path tick; source-collapse 0.25 s at most (M W 320). G's occupancy-at-cap share falls from 1.0 (W 320) through 0.9 (384) and 0.55 (512) to 0.0 (768): the cells above ≈ 512 measure the gate machine with a store that no longer binds (§8). `grid.sh` repeats the echo and cap check on this binary before any scored row (one W 512 row per arm at seed 999, rows moved out of the scored tree; a failure stops the run).

**Lost paths are expected to differ by arm.** The class comes from quinn BBR's ProbeRtt (round 2 §6.6: the window drops to 4 × MTU at each 10 s min-RTT expiry and meets a loss run). `bbr_rs` does not run quinn's 10 s min-RTT timer (round 2 §6.6), so M is expected to lose more rows to class 2 than R and G (round 2, all main-machine arms: the window halved in 40 static rows of 1 102). Expected, not shown. That is why main's cells carry n = 12 against round 2's n = 8 minimum, and why the top-up runs for every arm.

**Top-up (one round).** After the grid, `sgs.py topup` reads only the void fields and lists every cell at which any arm misses its n. Seeds 421–424 then run at those cells **for every arm** (`topup.sh`). After it, a cell short of n is unscoreable for that arm. No second round, no replacement cell.

## 6. Statistics and decision lines (`sgs.py score`, applied literally)

### 6.1 The statistic, and why main's control

- **Control:** the median goodput (600 MB / virtual completion time) of M's goodput-valid W 2048 rows (n ≥ 16).
- **W₉₅(X):** the store at which arm X's per-W median goodput reaches 0.95 of that control, by linear interpolation over the static cells with the control at W 2048 as the last point (`hi.interp_point`'s rule). **The scored W₉₅ is the last upward crossing** (the store above which X stays at ≥ 0.95); the first crossing is printed beside it, and any cell above the first crossing whose median reads below 0.95 is printed as a **RE-DIP**.
- **Off the grid:** a crossing above 768 (between 768 and the control) or below 192 is NEEDS-MORE-grid, in the point estimate and in each resample; more than 10 % of resamples off the grid is NEEDS-MORE-grid too.
- **Intervals:** a joint bootstrap, 2 000 resamples, seeded: the control's rows and every arm's static cells resampled within cell. A difference "shown" means its 90 % interval lies wholly on one side of 0.
- **Why main's control and not round 2's pooled one.** Round 2 pooled arms of one machine. Here the machines' plateaus differ (stage 0 at the default store: 90 / 102 / 112 Mbit/s; the reviewer's n = 1 W 2048 rows: late source rates 11 540 / 11 814 / 11 877 per s), and round 1 showed a 3 % control offset moves W₉₅ by 35–40. A pooled control would move every arm's W₉₅ with the arms' mix. Main's control is one fixed reference rate, the round-2 baseline machine's, so the question reads: how much store does each machine need to carry 95 % of main's rate. Each arm's W₉₅ against **its own** W 2048 median is printed beside it, with every arm's control median and its interval; it is not scored.
- **The LATE-rate reading (reported beside D1–D3, not scored).** Whole-row goodput includes start-up, and the arms here do not share a controller: in stage 0 goodput per LATE transmit rate differs by ≈ 4 % between R and G, and round 1 found a 3 % offset moves W₉₅ by 35–40. `sgs.py` therefore computes the same W₉₅ and bootstrap on the LATE source rate (Σλᵢ, share-valid rows, against M's W 2048 LATE rate) and prints it on each of D1–D3. The statement stays the goodput one, as the brief asks; if the LATE-rate difference's interval lies on another side, the line carries **LATE-RATE DISAGREES: the statement is start-up-sensitive**, and the result is reported as such, not as a store finding. On the reviewer's n = 1 rows gp/Σλ reads 0.0093–0.0094 for all three arms at W 320 and for R and G at W 2048, but 0.0105 for main's W 2048 row (its LATE rate dips), so the two readings can differ through the control as well.
- **No r with base 272.8 for R and G.** The base law Σλᵢ·R̂ᵢ is main's; arms are compared by bootstrap differences. The fraction of main's excess removed is printed for information only.

**Arm status** (before any line reads an arm): UNSCOREABLE if a global precondition fails (witness R; witness I; M's arm witness; the control's n < 16), if the arm's witness fails, if a static cell is empty or void (W₉₅ undefined), or if a cell bracketing its crossing has n < 8; NEEDS-MORE-grid as above; otherwise OK.

**Arm witnesses** (every surviving row, two-sided):

| arm | `[GATES] RWM_HOFF_GATE` | `[FSCC] quic_cc` | `[QCC]` lines | `[HOFF] gate=on` client lines | also |
|---|---|---|---|---|---|
| M | 0 | `-` | 0 | 0 | |
| R | 0 | `bbr_rs` | > 0 | 0 | |
| G | 1 | `bbr_rs` | > 0 | > 0, and no gate=off line | **the gate acts:** hand_bind leg 0 median ≥ 0.3 at W 2048 (stage 0: 0.73) |

and on every row `[GATES] RWM_STORE_PATH_POOL` = W/2 and `RWM_STORE=unset`.

### 6.2 Decision lines (each reads only the arms it names; a line whose arm is not OK prints NOT DECIDED and never falls through)

| line | reads | statement |
|---|---|---|
| D1 | G, M | W₉₅(G) − W₉₅(M) wholly < 0: **THE GATE MACHINE NEEDS LESS STORE THAN MAIN**; wholly > 0: **MORE**; else **NOT SEPARATED** |
| D2 | G, R | wholly < 0: **THE GATE, NOT `bbr_rs` ALONE, CUTS THE STORE**; wholly > 0: **THE GATE ADDS STORE OVER `bbr_rs` ALONE**; else NOT SEPARATED |
| D3 | R, M | wholly < 0: **`bbr_rs` ALONE NEEDS LESS STORE THAN MAIN**; wholly > 0: **MORE**; else NOT SEPARATED |
| D4 | G (and M's share cells) | the spill on the gate machine, below |
| D4′, D4″ | R; M | the same reading on `bbr_rs` alone, and on main (the premise check: main must read KEEPS ITS SPILL) |

**D4, the spill.** The capacity share of the slow leg is c = 20/120 = 0.167 (the legs' link rates; net of loss 0.164). The spill line is S★ = 0.9·c = 0.150, the slow leg under-fed by more than 10 % (main's VM default-store reading, `place-target-machine.md` §0). The source share S is round 2's (`[C8CONV-S] sp=` deltas over LATE). At each W ∈ {256, 288, 320} (main's spill regime), with the 90 % bootstrap interval of the median:
- **KEPT at W:** the interval lies wholly below 0.150; **GONE at W:** wholly at or above it.
- **G REMOVES THE SPILL:** GONE at all three.
- **G KEEPS A SPILL, REDUCED:** KEPT at one or more, and S_G > S_M shown at all three.
- **G KEEPS A SPILL, PARTLY REDUCED:** KEPT at one or more, and S_G > S_M shown at some but not all.
- **G KEEPS MAIN'S SPILL:** KEPT at one or more, and S_G > S_M shown at none.
- **SPILL NOT RESOLVED:** none of the above (no cell's interval wholly on either side and not all GONE).
- Needs n ≥ 8 share rows in each of the three cells for G and for M; otherwise NOT DECIDED.

The fast leg's queue q₀ = w₀ − 16 ms is reported beside D4, not a conjunct: at a static W, Little's law ties it to the share (round 1 §3.2).

**What the outcomes mean for the next step** (`place-target-machine.md` §5, step 3): REMOVES → no Q is needed on the gate machine at these stores; KEEPS (any form) → Q has work on the gate machine, scored in the gate-open regime, with the size given by the share deficit and W₉₅(G); NOT RESOLVED or NOT DECIDED → nothing is decided.

`smoke_sgs.py` (→ `smoke_sgs.out`) drives `sgs.decide` with synthetic cells through 15 scenarios and reaches every statement above in both directions, plus NOT DECIDED by an arm witness, a global precondition, an empty cell, a deciding cell with n = 7 and a share cell with n = 7, NEEDS-MORE-grid above 768 and below 192, a re-dip (the last crossing scored), and a LATE-rate reading that disagrees with the goodput reading (flagged). `fixture.out` runs `sgs.py score` end to end on real-format files (round 2's slim rows renamed to M/R/G, cells cloned): it exercises the voids, witnesses I and the arm witnesses, the bootstrap and the readouts. **Neither is a result.**

## 7. Predictions (scored three-way: HOLDS / REFUTED / NOT SHOWN or UNSCORED)

| # | prediction | source | HOLDS if | REFUTED if |
|---|---|---|---|---|
| P1a | W₉₅(M) replicates round 2 on this build | `power0.out`: round 2's M rows at M's own control, 320.6 (pooled 324.8) | point in 312.8–331.7 | interval wholly outside |
| P1b | S_M replicates round 2 | `power0.out` (d): 0.0067 / 0.0147 / 0.0326 / 0.0591 / 0.0693 / 0.0846 / 0.0932 / 0.1155 / 0.1254 at W 192–448 | within max(0.008, 15 %) at ≥ 7 of 9 cells | ≥ 3 cells outside |
| P2 | `bbr_rs` alone splits like main at small stores (the store, not the window, limits; n = 1: R 0.088 against M 0.087 at W 320) | reviewer's n = 1 rows | \|S_R − S_M\| interval within ±0.02 at W 256, 288 and 320 | an interval wholly beyond ±0.02 at any |
| P3a | the gate feeds the slow leg more than main | n = 1: G 0.124 against M 0.087 at W 320 | S_G > S_M shown at W 288 and 320 | S_G ≤ S_M shown at either |
| P3b | S_G(320) in 0.105–0.143 | n = 1 0.124 ± 15 % | point inside | interval wholly outside |
| P4 | W₉₅(G) < 320 | n = 1 late source rates against main's W 2048: G 0.977 at W 320, 1.007 at W 384 | interval wholly below 320 | interval wholly at or above 320 |
| P5 | D2 reads THE GATE (W₉₅(G) < W₉₅(R)) | P2 with P4 | shown | the difference wholly ≥ 0 |
| P6 | the gate opens as the store shrinks: hand_bind leg 0 ≤ 0.25 at W 320 and ≥ 0.5 at W 768 | n = 1: 0.10 and 0.68 | both | > 0.4 at 320 or < 0.3 at 768 |
| P7 | D4 reads G KEEPS A SPILL, REDUCED; D3 NOT SEPARATED; D1 LESS STORE (scored per line by `sgs.py`) | P3, P2, P4 | the line as predicted | a different scoreable statement (NOT DECIDED: unscored) |

The L gap (§2.3) predicts the direction of the sim–VM difference, not a number this screen measures; it is not scored.

## 8. Readouts (every row, reported; `sgs.py rows` prints one line per row)

Per row and per cell (medians, with per-seed goodput): source share and its interval; hand-off share; q₀ = w₀ − 16 ms and q₁ = w₁ − 50 ms (the queue-free loop tops of rounds 1–2); echo s₀; per leg hand_bind, starve, β, B (hand − tx), B/x̂ (x̂ = the per-tick transmit rate) with the count of ticks with x̂ = 0 and B > 0, and quinn's window in datagrams (the leg-1 start-up state of §2.3); the spill edge (the smallest W with S ≥ 0.150 shown).

**Rule 18 gauges, per arm and W:**
- the occupancy-at-cap share (O = C): on G the cap is set but stops binding as W grows (stage 0: 0.00 at the default store). Above 0.95 on a cell, the store is the binding constraint there; below 0.05, the cell measures a machine whose store does not bind, and its W₉₅ reading says so;
- hand_bind per leg (the gate's admission bind fraction);
- `tau_floor_bind`: in the sim the reserve's timer terms sit at their floor (stage 0: 1.00), so L operates as the constant 2.05 ms (§2.3). Every gate result is scoped to that constant.
- The stall rate per arm and kind.

## 9. Budget, run plan, abort classes, stopping rule

**Rows.** 3 arms × 13 static cells × 12 seeds = 468; 3 × 20 at W 2048 = 60; the identity row: **529**, plus 3 smoke rows (not data). Top-up at most 3 × 14 × 4 = 168.

**Time.** Stage 0 ran 19 concurrent rows in ≈ 2.3 min each (≈ 8 rows/min on 20 CPUs, the build ≈ 7 min). The grid needs ≈ 70 min; a full top-up ≈ 25 min more. Far inside 5 h; no VM.

**Launch.** `DRUSTFLAGS="--cfg tokio_unstable" dcargo.sh gs1 <this commit> 'bash /src/docs/derivations/reg-gate-static-screen/grid.sh'` (fresh target volume). `grid.sh` builds once and runs M, R and G concurrently (P = 6 each, port bases 20 000 / 22 000 / 24 000; the control after each arm's static cells at base + 1 000) and the identity row (port 26 000). `grid.sh` first runs the smoke (§5), then the grid, then writes `/out/GRID_DONE` and waits (up to 1 h) for `/out/TOPUP`. The host runs `sgs.py topup` on the rows and writes the listed cells, or `none`, to `/out/TOPUP`; the top-up then runs in the same container on the same binary (round 2 §7.1: a rebuild is not byte-reproducible). Then `check_r.sh 67a5ba59 <this commit> > identity-r.txt` and `sgs.py score <rows> --idm <new idM -c.log> <fid -c.log> > reg.out`, and `sgs.py rows > rows.out`.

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

## 10. Open questions for the review (before the scored stage runs)

1. **Fix L instead of declaring it?** A test seam (`RWM_TEST_HOFF_L_MS`, test-seams only, release binary unchanged) that adds a fixed term to L on G would let a fourth arm G7 run the gate at the VM's 7.2 ms. It would bound §2.3's optimism with a measurement instead of a prediction, at +169 rows (≈ 20 min). Not built: the brief allows only an existing knob or a declaration.
2. **The leg-1 start-up state** (§2.3, 1 of 6 stage-0 rows): accepted as the controller's behaviour and reported per row. Should it be a named void or a stratifier instead? It is not one here, since it would remove rows on G and R only.
3. **The control.** Main's W 2048 rows (§6.1), with each arm's own-control W₉₅ reported. If the reviewers prefer "each machine against its own plateau", the swap must happen before any row.
4. **The spill line S★ = 0.150** is main's VM default-store reading and 0.9 of capacity; its provenance is that sentence, not a derivation.

## 11. Files (`docs/derivations/reg-gate-static-screen/`)

| file | what |
|---|---|
| `rows.sh` | the per-arm runner (round 2's, unchanged) |
| `stage0.sh`, `st0.py`, `st0.out`, `stage0-rows.txz` | stage 0: runner, readout, output, rows (19, full logs) |
| `vmterms.py`, `vmterms.out` | the VM's gate latency terms per plan-69 K row (input: `docs/l1-raw/hoff69/69b/k/diag-ld.tgz`, extracted) |
| `power0.py`, `power0.out` | the control and power check on round 2's rows (`sim-c8-honest-inputs/r2-extract.txz`) |
| `sgs.py` | the scorer (voids, witnesses, W₉₅, decision lines, predictions, readouts) |
| `smoke_sgs.py`, `smoke_sgs.out` | the synthetic drive of every line |
| `fixture.out` | the end-to-end run on real-format files (not a result) |
| `identity-r.txt` | witness R pre-check at the registration commit (regenerated at launch) |
| `grid.sh`, `topup.sh`, `check_r.sh` | the scored stage's runners and the witness-R check |
