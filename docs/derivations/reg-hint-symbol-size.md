# VM guard: one source-symbol size at every δ (rate-hint-symbol-size), registration DRAFT

Status: **FROZEN, tag `hints-frozen`** (next commit `registration: frozen`). No VM contact before the tag; any change after it is an amendment committed before the session. A preset change (one change per VM session; never stacked with
`rate-hint-queue-target`). Form: `guard-offbulk.md` **offbulk-v3** (U at the stage's δ, paper §9.1,
`tools/l1/uscore.py`), law variant, one candidate. Node `rate-hint-symbol-size`; ledger S11; paper §5.10. Owner
2026-12-08: "yes one packet size except if we can derive something more efficient". Scoring: form offbulk-v3 (owner
2026-12-09, guard-offbulk §3.7) as applied in the coordinator's brief: a preset may move if U at its δ scores SAME or
better; a broken rail (TRADE) goes to the owner.

## Amendments at the freeze (2026-12-14)

- **Stage T is dropped and recorded as owed**: it has no battery (`plan_offbulk`: "a table and a scorer only"); nothing runs by hand. The tunnel reading (TUN MTU 508 to 1196, inner TCP) stays owed; sections 3, 4 and 6 read without T.
- **Deviation declared in the block**: `Stages: core R, Q` (the harness reads a core list without A, P, M as the registration's own core; `plan_offbulk.core_of`). G, A, P, M are omitted: Bulk and Auto are byte-identical in the host sim.
- **Seat witness**: the row witness `symbol-size` (`Row witnesses:` line) reads the start-up echo `symbol_size=` and voids a row whose echo disagrees with its seat (C 1200, B 512). There is no law gauge token and no seat string: the change is a constant. Binary identity is the rehearsal's recorded shas.
- **Arms.** B = main `f22abdf1`; C = the branch merged with that main (`hint-main`, engine tree = main + engine commit `d3a2db08`; the engine diff against main is line for line the tested `d3a2db08` against `68ad79a8`). Budget: 6 860 s worst, `LD_HARD` launch + 9 000 s, rehearsal +12 600 s.

## 0. Short answer

- **Arms.** B = main `68ad79a8`; C = branch `hint-symbol-size` (engine commit `d3a2db08`; later commits are tests,
  docs and roadmap). 12 + 12 per cell, seeds 42 and 7, exact null.
- **The change.** `symbol_size_for_hint` (512 at Realtime, 1200 otherwise) becomes `SYMBOL_SIZE = 1200` at every δ;
  perf's chunk size follows. Only named Realtime moves: Bulk, Auto and every `RWM_DELTA` on those carriers are
  unchanged by construction (host sim: byte-identical, §2).
- **Stages: Realtime only:** R (c2 ρ = 1), Q (c8 ρ = 1) and the closure's extensions E (ρ < 1), L (low rate) and T
  (the tunnel), §4. **Deviation from the form:** the core's A, P and M (Auto) and G (Bulk) are omitted. Their
  behaviour is byte-identical on the host sim, so they could only measure noise. `plan_offbulk.core_of` always
  returns the core, so the harness needs a registration-level override (or the coordinator waives the deviation and
  the core runs as reported-only, +~2 h).
- **Budget:** worst ≈ 8 060 s (2.2 h), §6.

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `68ad79a8ee695682eb6da19d921ed220019a5774` | B |
| CAND | branch `hint-symbol-size`, engine commit `d3a2db08` (main + the paper commit `36139f56` + the engine commit) | C |

- Engine diff: `raptorpath/src/net/mod.rs` (`SYMBOL_SIZE`), `raptorpath/src/perf.rs` (`chunk_payload_len`). Commit line
  `binid: expected-change`. No env switch.
- Seat witness: the start-up info line `window mode: clamping TUN MTU to fit one packet per symbol` carries
  `mtu=` and `symbol_size=` (present in stored VM client and server logs, e.g. `docs/l1-raw/anchor-diag/diag-ad/`,
  with ANSI escapes between key and value: strip them before matching). C prints `symbol_size=1200` on every row; B
  prints 512 on Realtime rows. A Realtime row whose echo disagrees with its seat is VOID-SEAT. Not printed by the sim
  harness's logs, so the host screen did not exercise this reader.
- Env on every row: `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`; the shipped default machine.

## 2. Prediction and the host sim screen

**Prediction written before any row** (`scratchpad/hqt/predict-B.txt`): Bulk/Auto/δ = 5 byte-identical; Realtime
goodput up, CPU per byte down, in-order delay up about 2× where the symbol-counted store binds (status §51, c2 ρ = 1),
so U@50 WORSE with the delay rail broken on saturating rows, SAME on the paced cell.

**Host sim** (fresh Docker volumes, main `68ad79a8` against `d3a2db08`):
- `sim_preset_identity`: the 20 Bulk and Auto cells byte-identical; all 10 Realtime cells differ. Realtime completes
  earlier in 8 of 10 (c2 N = 1 2.185 → 1.966 s virtual); `realtime_r1_n2_lossy` 0.595 → 0.705 s; the two ρ < 1 N = 2
  cells that hit the 60 s limit on main now complete (1.77 s, 0.59 s).
- `sim_full_store` c8 W256 s301–310: Bulk, Auto and δ = 5 rows 30/30 byte-identical (c.log and trace). Realtime
  rows (ρ < 1) never end on either arm (idle to the 120 s limit after the whole object is acked).
  - **First reading (whole run):** g = 600 MB / the all-acked tick, d = the in-order delay mean over every client tick
    up to 120 s: U@50 **WORSE** at p = 0.002 on the whole band, **delay rail BROKEN** (g 1.113, d 1.608).
  - **Second reading (tail cut, the one carried):** d over the ticks up to the all-acked tick only. Delay(t) =
    t − t_src(ack) grows linearly through the idle tail, and C reaches the all-acked tick ≈ 9 s earlier, so its tail
    is longer and the whole-run mean is biased against it. Goodput 64.3 → 71.6 Mbit/s (+11.3 %), in-order delay mean
    28–29 ms on both (ratio 0.982): U@50 **SAME** (dln g +0.109, dln d +0.008, no sign at the band), rails ok
    (1.113, 0.982).
  - The cut was chosen after seeing the first reading. It is reported here with both numbers for that reason.
  - These rows are ρ < 1, where the form calls in-order delay undefined (§2.2); the reading is a sim diagnostic, not
    a stage clause.
- `sim_rt_identity` (paced 6 Mbit/s, two legs, 1 % loss, ρ < 1, s301–308): goodput +1.6 % (completion 41.29 → 40.63 s),
  delay 13.7 ms on both (ρ < 1 too): U@50 **SAME**, rails ok (1.016, 0.9997).
- **Symbol-counted readings are not comparable across the arms at Realtime** (512 against 1200 B per symbol): `cum=`,
  `infl=`, `cwnd=` and every count in symbols. Compare bytes or time. Stale 494-byte mirrors in the tools:
  `tools/l1/plan68.py`, `plan51e.py`, `plan51.py` (`SYMBOL_PAYLOAD["realtime"]`), `offbulk_b2.py` (`E_SYMBOL_BYTES`),
  `plan_offbulk.py` (`TF_FRAME_B`) and `raptorpath/tests/sim_truth.rs:583` (`508.0`). A scorer reading C's Realtime
  rows through them mis-sizes by 2.39×. Each must read the row's echoed size before it scores C.
- **The prediction missed on the sim:** no delay rise at Realtime (predicted ~2×), so SAME, not WORSE. The sim has no
  CPU model and its cells are c8 (two legs, ρ < 1) and paced; §51's delay rise was measured at c2, ρ = 1, on the VM.
  The VM prediction below therefore keeps §51's reading at R and takes the sim's at Q and E.

## 3. VM predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| seat witness `symbol_size=` | every Realtime row | C 1200, B 512 | VOID-SEAT |
| U@δ (δ = 50) | R c2, Q c8 | R: **WORSE or SAME** (§51: goodput +9.7 %, in-order delay 187 → ~390 ms at c2 ρ = 1); Q: **SAME or WORSE**: no ρ = 1 sim reading supports Q (every scored sim row was ρ < 1), so Q takes R's risk | v3 family |
| rails | R, Q | R: delay rail **may break** (§51 ratio ~2.1) → TRADE to the owner; Q: hold | TRADE |
| readouts: goodput, client CPU/GB, coded share | R, Q, E | goodput **up** (R ~+10 %, Q up); CPU per GB **down** (~−55 %); coded share none | `HOLD-UNPREDICTED` on an unpredicted move |
| E (ρ < 1, paced 35 Mbit/s, evicting) | c2 | delivered fraction none or up; CPU/GB down; in-order delay undefined at ρ < 1 (form §2.2) | R2-HOLD as the form |
| L (Realtime ρ = 1, ~36 datagrams/s) | c2 | goodput the pacer's; wire bytes per datagram up (padding of small packets to 1200 B); in-order delay none | reported; the padding cost (paper §5.10) is read here |
| T (the tunnel, Realtime, kernel TCP inside) | c2 | TUN MTU 508 → 1196: inner TCP segments 2.4× larger; goodput **up**; TUNMTU witness 1196 on C, 508 on B | transfer completion scored as stage T (vm-batch-1 §3.3 clause 3); goodput reported |
| `rsf=` (resend fix witness, `reg-resend-same-rules.md`) | Q c8 | **may fall to 0 on C**: in the host sim, Realtime resends of a lost seq left on the slow leg and the packet threshold never judged them (`sim_resend_rules`, its witness moved to the Auto cell); cause not established | reported; a zero on C is not a refutation of that fix |
| absolute clauses | R, Q, E | in band | as the form |

## 4. Stages and cells (form §2; n and row lengths unchanged)

**Closure (form §2.2, by hand until `guard_stages.py` exists).** Start row S11. No ledger row lists S11 in
`depends_on`, but every symbol-counted limit scales with the size in bytes, so the readers are written by hand:
- the TUN MTU (s − 4) → `tunnel` → **T**;
- default Realtime is ρ < 1 (window_reliable = false), so the size reaches the evicting path → `rho`, `eviction` → **E**;
- symbol-counted accounting at low rate (pool, A*, store boot, burst bound in symbols; padding per datagram) →
  `low-rate-accounting` → **L**;
- the store pin and placement at two legs → `multipath` → **Q** (core extension, as `reg-resend-same-rules.md`).
- The size reads no δ, so **C** is not required. Its ±2 % continuity is exact equality
  (`f2_symbol_size_is_one_number`, `hint_deny_list.rs`), which is a property of the constant and not a waiver.

| stage | cell | arms | n |
|---|---|---|---|
| R | c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s | B, C | 12 |
| Q | c8-100, Realtime, ρ = 1, 100 MB, timeout 150 s (two legs) | B, C | 12 |
| E | c2, Realtime, evicting (no `--window-reliable`), paced 35 Mbit/s | B, C | 12 |
| L | c2, Realtime, ρ = 1, ~36 datagrams/s (68r's LR) | B, C | 12 |
| T | c2, the tunnel (`tools/l1/tun_bulk.sh`), hint realtime only, REPS 5, seed 42 | B, C | 5 transfers per seat |

Not run: G, A, P, M (Bulk and Auto, byte-identical on the host sim; a deviation, §0).

## 5. Merge rule

As the coordinator's brief (v3 rails, guard-offbulk §3.7): merge if U@50 is SAME or better at R and Q and no rail breaks. A broken rail at R (predicted
possible from §51) is TRADE: the owner reads goodput and CPU against in-order delay. `FAIL`, `ABS-FAIL` and
`HOLD-CONFIRM` block.

## 6. Budget

installs 260 s; R 24 × 30 = 720; Q 24 × 30 = 720; E 24 × 65 = 1 560; L 24 × 75 = 1 800; T 1 200 (`plan_offbulk.T_S`);
replacements 3 × 600 = 1 800 (R, Q, L); worst ≈ 8 060 s (2.2 h); `LD_HARD` launch + 9 000 s; rehearsal as
`reg-resend-same-rules.md`. T has no battery yet (`plan_offbulk`: "a table and a scorer only"); it runs on
`tun_bulk.sh` by hand, as VM batch 1 did.

## 7. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: hint-symbol-size (one source-symbol size at every delta, always on); fixes: rate-hint-symbol-size; ledger rows: S11; default-off arm: no
- BASE: main f22abdf1592564dc10f93c2621c2316b358ad62e; CAND: 320a20d60b601e2e038f610c3f9b58223e8ce66d; engine tree: (at the rehearsal)
- Changed law: net/mod.rs::SYMBOL_SIZE (a declared constant, no law); paper 5.10
- Law gauge: none (the change is a constant; its witness is the row echo `symbol_size=` under Row witnesses, 1200 on CAND and 512 on BASE at Realtime)
- Row witnesses: symbol-size
- Bounds in the closure: none
- Stages: core R, Q; extensions L, E (T owed: no battery; G, A, P, M omitted, a declared deviation: Bulk and Auto are byte-identical in the sim)
- Headroom (rule 16): not claimed
- Trade clauses: none
- Decision readouts: R/c2-100 coded_share=none inorder_delay=up goodput=up; Q/c8-100 coded_share=none inorder_delay=none goodput=up
- Absolute clauses: held cells at this date none; fixes an owed input? no
- Predictions: section 3
- Sessions: 1 = R, Q, E, L (replacements 3, hard 2.5)
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 4416
