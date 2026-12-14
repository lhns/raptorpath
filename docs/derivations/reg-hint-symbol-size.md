# VM guard: one source-symbol size at every δ (rate-hint-symbol-size), registration DRAFT

Status: **DRAFT, not frozen, not launched.** A preset change (one change per VM session; never stacked with
`rate-hint-queue-target`). Form: `guard-offbulk.md` **offbulk-v3** (U at the stage's δ, paper §9.1,
`tools/l1/uscore.py`), law variant, one candidate. Node `rate-hint-symbol-size`; ledger S11; paper §5.10. Owner
2026-12-08: "yes one packet size except if we can derive something more efficient". Owner rule 2026-12-14 (via the
coordinator): a preset may move if U at its δ scores SAME or better; a broken rail (TRADE) goes to the owner.

## 0. Short answer

- **Arms.** B = main `68ad79a8`; C = branch `hint-symbol-size` (engine commit `d3a2db08`; later commits are tests,
  docs and roadmap). 12 + 12 per cell, seeds 42 and 7, exact null.
- **The change.** `symbol_size_for_hint` (512 at Realtime, 1200 otherwise) becomes `SYMBOL_SIZE = 1200` at every δ;
  perf's chunk size follows. Only named Realtime moves: Bulk, Auto and every `RWM_DELTA` on those carriers are
  unchanged by construction (host sim: byte-identical, §2).
- **Stages: Realtime only** (R c2 ρ = 1, Q c8 ρ = 1, E c2 ρ < 1 paced). The Bulk/Auto stages (G, A, P, M) are omitted:
  their behaviour is byte-identical on the host sim, so they could only measure noise.
- **Budget:** worst ≈ 5 060 s (1.4 h).

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `68ad79a8ee695682eb6da19d921ed220019a5774` | B |
| CAND | branch `hint-symbol-size`, engine commit `d3a2db08` (main + the paper commit `36139f56` + the engine commit) | C |

- Engine diff: `raptorpath/src/net/mod.rs` (`SYMBOL_SIZE`), `raptorpath/src/perf.rs` (`chunk_payload_len`). Commit line
  `binid: expected-change`. No env switch.
- Seat witness: the start-up line `window mode: clamping TUN MTU to fit one packet per symbol` carries
  `symbol_size=`: C prints 1200 on every row, B prints 512 on Realtime rows. A Realtime row whose echo disagrees with
  its seat is VOID-SEAT.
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
  rows (ρ < 1) never end on either arm (idle to the 120 s limit after the whole object is acked); read up to the tick
  the object is all acked: goodput 64.3 → 71.6 Mbit/s (+11.3 %), in-order delay mean 28–29 ms on both (ratio 0.982):
  U@50 **SAME** (dln g +0.109, dln d +0.008, no sign at the band), rails ok (1.113, 0.982).
- `sim_rt_identity` (paced 6 Mbit/s, two legs, 1 % loss, ρ < 1, s301–308): goodput +1.6 % (completion 41.29 → 40.63 s),
  delay 13.7 ms on both: U@50 **SAME**, rails ok (1.016, 0.9997).
- **The prediction missed on the sim:** no delay rise at Realtime (predicted ~2×), so SAME, not WORSE. The sim has no
  CPU model and its cells are c8 (two legs, ρ < 1) and paced; §51's delay rise was measured at c2, ρ = 1, on the VM.
  The VM prediction below therefore keeps §51's reading at R and takes the sim's at Q and E.

## 3. VM predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| seat witness `symbol_size=` | every Realtime row | C 1200, B 512 | VOID-SEAT |
| U@δ (δ = 50) | R c2, Q c8 | R: **WORSE or SAME** (§51: goodput +9.7 %, in-order delay 187 → ~390 ms at c2 ρ = 1); Q: **SAME** (sim) | v3 family |
| rails | R, Q | R: delay rail **may break** (§51 ratio ~2.1) → TRADE to the owner; Q: hold | TRADE |
| readouts: goodput, client CPU/GB, coded share | R, Q, E | goodput **up** (R ~+10 %, Q up); CPU per GB **down** (~−55 %); coded share none | `HOLD-UNPREDICTED` on an unpredicted move |
| E (ρ < 1, paced 35 Mbit/s, evicting) | c2 | delivered fraction none or up; CPU/GB down; in-order delay undefined at ρ < 1 (form §2.2) | reported (R2-HOLD as the form) |
| absolute clauses | R, Q, E | in band | as the form |

## 4. Stages and cells (form §2; n and row lengths unchanged)

| stage | cell | arms | n |
|---|---|---|---|
| R | c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s | B, C | 12 |
| Q | c8-100, Realtime, ρ = 1, 100 MB, timeout 150 s (two legs) | B, C | 12 |
| E | c2, Realtime, evicting (no `--window-reliable`), paced 35 Mbit/s | B, C | 12 |

Not run: G, A, P, M (Bulk and Auto; byte-identical on the host sim by construction) and extension C (the size is a
constant: the ±2 % test is exact equality, `f2_symbol_size_is_one_number` plus `hint_deny_list.rs`).

## 5. Merge rule

Owner, 2026-12-14: merge if U@50 is SAME or better at R and Q and no rail breaks. A broken rail at R (predicted
possible from §51) is TRADE: the owner reads goodput and CPU against in-order delay. `FAIL`, `ABS-FAIL` and
`HOLD-CONFIRM` block.

## 6. Budget

installs 260 s; R 24 × 30 = 720; Q 24 × 30 = 720; E 24 × 65 = 1 560; replacements 3 × 600 = 1 800; worst ≈ 5 060 s
(1.4 h); `LD_HARD` launch + 6 000 s; rehearsal as `reg-resend-same-rules.md`.

## 7. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: hint-symbol-size d3a2db08; fixes: rate-hint-symbol-size; ledger rows: S11; default-off arm: no
- BASE: main 68ad79a8ee695682eb6da19d921ed220019a5774 (merge base); CAND: d3a2db08; engine tree: (at the rehearsal)
- Changed law: net/mod.rs::SYMBOL_SIZE (a declared constant, no law); paper §5.10 (CLAUDE.md formula-first)
- Law gauge: the start-up echo symbol_size= (on main); "ran" = printed on each arm; CAND 1200, BASE 512 at Realtime
- Bounds in the closure: the 1350-byte min path MTU (§8.5); none bound by the change
- Stages: R, Q, E (Realtime only); G, A, P, M omitted (byte-identical behaviour)
- Headroom (rule 16): as reg-resend-same-rules.md §3 for R and Q; E as VM batch 1 R2
- Trade clauses: none (v3 rails)
- Decision readouts: goodput up; client CPU/GB down; coded share none; in-order delay up at R (§51), none at Q
- Absolute clauses: held cells at this date as the form; fixes an owed input? no
- Predictions: U@50 WORSE-or-SAME at R (delay rail may break: TRADE), SAME at Q
- Budget: §6; worst ≈ 5 060 s; sessions 1
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; N_PERM 10 000; seed 4141
