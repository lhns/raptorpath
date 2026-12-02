# Group M (wasm model / visualizer): M01, M02, M03, M04

Base read: main `5100bc6e`. Read-only on the repo; no cargo, no Docker, no VM.

What ran, all on the host under Node, all **post hoc** (a formula checked against the committed model; nothing scored):
- The four build gates on the committed pages: `test_visualizer.mjs`, `test_visualizer_ui.mjs`, `test_knobs.mjs`, `test_knobs_ui.mjs`. All four exit 0.
- Probes in `ledger-plan\M-work\` (`load.mjs`, `m01_pool`, `m01_eps_sweep`, `m01_knobs`, `m02_tail`, `m02_bulk_nudge`, `m0102_extra`, `m03_alias`, `m04_giveup`, `m04b`, `m04c`; each `.mjs` has its `.out`). They load the engine block of the committed `interactive-visualizer.html` the way `test_visualizer.mjs` does. That page was built at `c542662b`; the model source changed since only by one test and by `controller_rate_trace` (declared unchanged arithmetic).
- **Not run:** the native `raptorpath-wasm` tests and `build_visualizer.sh` (it rewrites the page in the repo; the R group found the Docker disk 99 % full). A changed model cannot be built here, so every statement about a changed model is a written prediction.

**Revised 2026-12-01 after an independent review** (`scratchpad\M-review\`, probes `a_m03.mjs` … `i_checks.mjs`). I reran its probes; the outputs are `M-work\rev_*.out`, and every number in the "After review" notes is reproduced there. Struck-through text is the original claim it replaces. M03 stands as written. Editor: `M-work\apply_review.py`.

**The main finding: all four rows describe the tree at the ledger's base `cbe2be3f` (2026-11-13).** The model fixes landed the next day (`d9a2a3d4`, `c42331e9`, `e0a2f777`; merges `0857a0cd`, `56388aee`), the tail map moved to `raptorpath-math` (`e5cef8ce`), and the three-knob model merged after (`aee1c526`). Every `loc` is stale.

| row | status | next action | how it is verified |
|---|---|---|---|
| M01 | PLAN (waits on F01's owner fork) | nothing to build now; one tests-only bound may land | Little's-law bound on the model's store, O = (1 − ε + ε²)·Σ c·RTT at Bulk (green today)~~; per fate, the absolute pool values below~~ *(After review: the form is shown for one path and for identical paths only; the per-fate values are provisional)* |
| M02 | DERIVED (the law is paper §4.1's; the model's map is a second, unprovenanced law) | model change: the sim and both pages read `clamp(1e-5·ζ(δ), 1e-9, 0.1)`; all goldens run without capture first (main's six predicted unchanged, the five knob rows unmeasured) | red today: t(0.005) = 1e-3 (model gives 0.05); slope −1 on the whole dial~~; W\* equal at Bulk~~ *(After review: the W\* test witnesses a ceiling, not the map)* |
| M03 | DERIVED and already fixed on main (re-label) | ledger, paper §11.3 and the drift doc; one display guard left | classic hints = continuum on 14 readouts × 6 golden cells (measured); `test_rate_now_has_no_beta_branch` |
| M04 | DERIVED as shipped, superseded on paper; **ADR-0084 frozen**; three knobs deletes it | no build; re-scope the DEGENERATE verdict; a gauge test | ~~red today: give-ups ≤ the run's residual (4 against 0.51, 100 against 16.9, at Auto and Realtime on harsh cells)~~ *(After review: one seed, and "residual" was the estimator's integral. What holds: G ≤ max over the run of min(1 − ρ, R)·S on 24 of 24 seeds; G = 0 at ρ = 1 by the formula)* |

---

## M01: wasm store pool, 512 per path

### 1. Triage

- **Root input:** none. The law reads no input: `STORE_PER_PATH = 512` (`raptorpath-wasm/src/lib.rs:422`), gate at `:2463`, accessor `:2798`, pin `:4516`.
- **Covered by:** no derivation of its own. The engine law it stands for is F01 (`ledger-plan\F.md`: three fates, an owner fork). `visualizer-drift-2026-11.md` §C measured the model's stall fraction; this block reproduces it and adds the demand formula.
- **Three knobs:** do not replace it. L7: at finite T the store is bounded by its age, rate·(T − ô), with no clamp; at T = ∞ the bound is B, which is F01. The knob model keeps the same 512·N gate at every T. It never binds there on the default cell (peak 95–203 of 512 on 9 runs, outages of 0.3 s and 1 s included; `m01_knobs.out`).
- **ADR-0084:** not a site.
- **The drift doc's premise "the model has no queue" is no longer structural.** `link.rs` (commit `3d71fb00`) gives the knob model a FIFO leg with a service time and a queue limit, and `srtt_meas` then holds queueing. The pool still reads none of it.

### 2. Sentence and formula

Shipped: "a new source symbol needs a store slot; the pool is 512 per path."

```text
   stall source  ⇔  O  ≥  512 · N
```

Shape: order 1 in N (agrees with the engine's ceiling N·2048); no unit link to the path (a count, with no rate or time in it); constant in δ, in RTT and in capacity. It is a resource bound, not a law. The page's wall-chain entry still calls it "the path-scaled pool (knee ≈ 2048/path) … §6.1" (`interactive-visualizer.html:3944`); the store panel and the model-vs-engine table were corrected by `0857a0cd`.

What the gate acts on, derived here for the model (Little's law, one path, pure ARQ at c slots per tick). A slot is released on the symbol's ack, or at the instant a retransmit of it arrives; forward flight is instantaneous in the model, so a lost symbol is held one own-path RTT per failed attempt: *(After review: this is a one-path derivation. At N ≥ 2 a retransmit rides `best_correction_path`, not the path that lost the symbol, so "one own-path RTT per failed attempt" does not carry over.)*

```text
   source rate            λ   =  c·(1 − ε)                         each symbol needs 1/(1 − ε) slots
   holding time           T   =  RTT·[ (1 − ε)·1 + ε·1/(1 − ε) ]   delivered: one RTT; lost: RTT per attempt
   O*  =  λ·T  =  c · RTT · (1 − ε + ε²)                           Bulk
   O*  ≈  (1 − f_rep) · Σᵢ cᵢ·RTTᵢ · (1 − L + L²)                  off Bulk; f_rep = repair share of slots, L = realized loss share
```

Shape: order 1 in N (a sum over paths) *(After review: shown only for identical paths, which cannot tell a path sum from an aggregate)*, units symbols (slots per tick × ticks), 1 at ε = 0, minimum 0.75 at ε = ½. No δ at Bulk; off Bulk δ enters only through f_rep.

*Post hoc* check on long runs (20 000 source symbols through the inert-knob constructor; `m01_eps_sweep.out`), mid-run mean occupancy over Σ c·RTT at Bulk:

| ε | N = 1 (q .5, RTT 50, cap 4) | N = 2, symmetric | 1 − ε + ε² | 1 − ε |
|---|---|---|---|---|
| .01 | 0.9933 | 0.9918 | 0.9901 | 0.990 |
| .05 | 0.9553 | 0.9550 | 0.9525 | 0.950 |
| .10 | 0.9183 | 0.9149 | 0.9100 | 0.900 |
| .20 | 0.8396 | 0.8408 | 0.8400 | 0.800 |

Also c7 0.9758 (form 0.9756), c8 0.9799 (0.9712), and ε .20 with q .1 at RTT 100: 0.8482 (0.8400). The form holds within 0.9 point on all twelve runs, ~~at N = 1 and N = 2~~ *(After review: at N = 1, on identical pairs, and on c7 and c8; on unequal pairs it misses, see below)*. "1" is 4.5 points off at ε .05 and 16 at ε .20; "1 − ε" is 4 points off at ε .20 (at ε ≤ .10 it is within 2 points and not separated from the form). Off Bulk the second line holds within 3 points on the six runs tried *(After review: L as computed is lost first transmissions over all slots, `lib.rs:2527`, which is ε·(1 − ε) at Bulk, not ε)* (default cell 0.7645 against 0.7663 at Auto; c8 0.836 against 0.813; the harsh cell 0.571 against 0.602).

Consequence, measured on the page's own 2 000-symbol runs (`m01_pool.out`): ~~**the pool stalls where Σ c·RTT reaches 512·N.** At cap 4 and Bulk: RTT 120 (BDP 480) stall 0.000; RTT 128 (512) 0.037; RTT 140 (560) 0.069.~~ *(After review: true at ε .05 and N = 1 only, and the fractions are run-length dependent; the condition is on the demand O\*, not on Σ c·RTT. See below.)* Off Bulk the same cells do not stall, because the repair share lowers demand to 0.67–0.70 of the BDP. Stall fraction 0.000 at c7, c8 and the default cell at every δ; 0.57–0.86 at RTT 200 and 500 with cap 8 (the drift doc's table, reproduced).

**The paper's §6.1 expression on the model's own inputs** (`ask = (1 + q(δ))·Σ c·RTT`, inputs configured truth):

| | model | engine (F.md item 2, netem truth) |
|---|---|---|
| ask / mean demand at Bulk | 1.11–1.31 (1.10 over the measured mean: 1.15 at ε .05, 1.31 at ε .20) | ~~0.56–0.62~~ *(After review: F.md's review keeps these for the nominal RTprop only; with the top of the jitter range as the time the same shape asks 1.00, 0.97 and 0.80 of the knee at c2, c3 and c8)* |
| loop time / RTprop | 1 + ε²/(1 − ε): 1.003 at ε .05, 1.05 at ε .20 | ~~1.6–2.2 at c2~~ *(After review: F.md struck that reading; at load the engine's pipe sits at the top of its zero-load loop, 2(D + J))* |
| peak / BDP against the ask's 1.10 | 1.02–1.09 on eleven long runs, 1.105 on one (ε .20, q .5: one symbol over) | n/a |

~~The §6.1 sentence ("one RTprop of pipe plus the queue the dial permits") is true in the model and false in the engine. The model has per-symbol oracle acks, instantaneous forward flight, no jitter and no release lag, so its echo loop is one RTT to within ε². **The model cannot show F01's form defect.** That is a model-versus-engine divergence with no bounding test today.~~ *(After review: F.md now says the rate × time × (1 + q) shape is not what fails in the engine; the holding-time statistic is (a minimum where the pipe sits at the top of the jitter range). The model has no jitter, so its minimum and its top are the same number, one RTT. It cannot show that statistic defect, and no test bounds the divergence.)*

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| 512 | **none.** "Scaled to the 2 000-symbol transfer" (page) is not a derivation |
| N | the path count; a model input |
| O | measured in the model: SACK-clocked occupancy |
| (derived here) cᵢ, RTTᵢ, ε | configured model inputs, honest by construction |

### 4. Status: PLAN

Waits on F01's fork. One prediction per fate, written now:

| F01 fate | what the model does | prediction |
|---|---|---|
| P: δ-free resource bound N·P | the form already matches; 512 becomes a declared bound outside the law, with its reason stated | no behaviour change; goldens identical; pin test unchanged |
| S: the time law n′ = n·Σw·T\*/Σw·T̂ | the model needs the window sampler; its loop times are exact, so ~~T̂ᵢ = RTTᵢ·(1 + εᵢ²/(1 − εᵢ))~~ *(After review: a one-path value; with unequal paths a symbol's loop mixes its own leg with the retransmit's leg, so the per-path T̂ᵢ is not this)* and Φᵢ = RTTᵢ | fixed point Σ λᵢ·T\*ᵢ with λᵢ = cᵢ·(1 − εᵢ) and T\*ᵢ = RTTᵢ + A: 87–95 at the c8 preset and 190–209 on the default cell at Bulk for A ∈ [0, q·RTT], against 1 024 and 512 today. The store then acts on every run, so **goldens move** (a deliberate `GOLDEN_CAPTURE=1`) |
| the ledger's own fix class, "adopt §6.1" | `clamp(⌈(1+q(δ))·Σ c·RTT⌉, 10, N·2048)` | pool ~~221~~ / 214 / 210 on the default cell *(After review: 221 is ⌈220.00000000000003⌉, a knife edge of f64; the exact product is 220)* and 352 / 342 / 336 on .10/.3/80 (Bulk / Auto / Realtime); measured peaks 211 / 164 / 159 and 318 / 218 / 217 stay below, so no stall and **goldens predicted unchanged**. ~~Not recommended: F.md withdraws that sentence for the engine~~ *(After review: F.md's revised state adds a fourth candidate, rate × top-of-loop time × (1 + q). In the model the top of the loop is the RTT, so that candidate is exactly this row. It is the model form of one live candidate, not a withdrawn sentence)* |
| K: three knobs | T = ∞ is whichever of S or P | as above |

### 5. How to verify

- **Can land now, tests only** (green today; it bounds the divergence and witnesses that the gate reads real occupancy): on a 20 000-symbol Bulk run, mid-run mean occupancy / (Σ c·RTT·(1 − ε + ε²)) ∈ [0.99, 1.02] at ε ∈ {.01, .05, .10, .20} *(After review: for one path and for identical paths only. The reviewer's held-out points agree: ε .30 0.7911 against 0.7900, ε .40 0.7558 against 0.7600, three identical paths at ε .20 0.8402 against 0.8400)*. Absolute at N = 1 (ε .05, RTT 50, cap 4: 191.1 measured, 190.5 by the form, of a BDP of 200) and at N = 2 (two such paths: 382.0 measured, 381.0 by the form, of 400).
- **Red today, fate S only:** `model_store_follows_delta`: pool(δ = 50) < pool(δ = 0.005) at a fixed cell. Today 512 = 512. A ±2 % continuity test passes trivially on a constant, so it counts only next to this one.
- ~~**Red today, "adopt §6.1" only:** `get_pool_cap()` equals the values in the table above. Today 512 and 1 024.~~ *(After review: the 221 anchor is a knife edge. Pin the unrounded product to 1e-9, or use a cell off the edge (RTT 51, cap 4: 224.4 → 225).)*
- **±2 % through the presets:** q(δ) moves ≤ 0.20 % per nudge (F.md), so the pool moves ≤ 1 slot.
- **Bind gauge:** `get_pool_stalls` exists as a count. Owed: the stall fraction (stalled source slots / source slots) on the page, as the drift doc's item 12 asked.
- ~~**Execution witness:** a cell with BDP ≥ 512·N stalls (RTT 128, cap 4, Bulk: 0.037); one below does not (RTT 120: 0.000).~~ *(After review: these two fractions are mostly boot-ramp stalls and move with run length; the witness is restated below.)*

### 6. Falsifier

- Long-run Bulk mean occupancy more than 2 points from (1 − ε + ε²)·Σ c·RTT on an unconstrained cell: the holding-time reading is wrong.
- ~~A cell with Σ c·RTT ≤ 480·N that stalls, or one ≥ 560·N at Bulk that does not: the bind condition is wrong.~~ *(After review: this falsifier fires on the model as it is: ε .20, q .1 stalls at BDP 480, and ε .20, q .5 does not stall at 560–640 on page runs. The condition was wrong, not the model; restated below.)*
- Under "adopt §6.1": a golden row moves. Then the peak-below-ask reading is wrong. *(After review: stands, with the pin taken off the knife edge.)*

### 7. Cost and order

Model only. The bounding test and the page text can land now. Everything else waits on **F01** (owner fork S or P). Fate S needs a golden re-capture.

### After review (2026-12-01)

**R1. The bind condition was stated on the wrong quantity, from one cell.** The pool binds on the demand O\*, not on Σ c·RTT, and my two fractions (0.037, 0.069) are mostly stalls in the boot ramp of a 2 000-symbol run. Reproduced (`rev_e_m01.out`, `rev_f_m01b.out`), Bulk, cap 4, stalls split into the first 4 RTT and later:

| cell | page run (2 000 symbols) | long run (20 000), stalls after the ramp |
|---|---|---|
| ε .05, q .5, BDP 512 / 528 / 560 | 0.037 / 0.020 / 0.069 of ticks, 28 + 0, 15 + 0, 39 + 20 (ramp + later) | 0.0004 / 0.068 / 0.33 of late ticks |
| ε .20, q .5, BDP 512 … 640 | **no stall at any** (peak 425–490) | none up to 560; 0.047 at 600; 0.23 at 640 |
| ε .20, q .1, BDP 480 / 508 / 560 | **stalls at 480** (0.005, all in the ramp) | 0 / 0.002 / 0.033 |
| ε .001, q .5, BDP 508 / 512 | 0.079 / 0.259 | 0.014 / 0.76 |
| two identical ε .05 paths, Σ c·RTT 1 024 … 1 280 | **no stall at any** (peak 838–905 of 1 024) | 0 at 1 024; 0.10 at 1 072; 0.30 at 1 120 |

- In demand terms the long runs agree with the form: stalls after the ramp begin where (1 − ε + ε²)·Σ c·RTT reaches 0.98–1.00 of the pool at q .5 (ε .05: 503 of 512 at BDP 528; ε .20: 504 at BDP 600; the identical pair: 1 021 of 1 024 at 1 072). With bursty loss (q .1) they begin lower (a few ticks at 427 of 512, 0.033 of late ticks at 470).
- 512·N was never measured at N = 2. A page run on two paths is over before the store fills.
- The fractions are properties of a run length, not of the cell.

**R2. The demand form at N = 2 holds on identical paths only.** Unequal pairs, long Bulk runs (`rev_f_m01b.out`), measured mean / Σ c·RTT against the form with the capacity-weighted ε, and against a per-path sum:

| pair (ε, cap, RTT) | measured | capacity-weighted form | per-path sum |
|---|---|---|---|
| .02, 6, 20 with .20, 2, 60 | 0.956 | 0.939 (+1.7) | 0.910 (+4.6) |
| .01, 4, 20 with .30, 4, 100 | 0.930 | 0.869 (+6.1) | 0.823 (+10.7) |
| .20, 4, 20 with .01, 4, 100 | 0.852 | 0.906 (−5.5) | 0.965 (−11.4) |
| .10, 4, 30 with .10, 4, 90 | 0.881 | 0.910 (−2.9) | 0.910 (−2.9) |
| .20, 4, 30 with .20, 4, 90 | 0.786 | 0.840 (−5.4) | 0.840 (−5.4) |

- Cause, from the code: a retransmit goes out on `best_correction_path` and takes that path's clock, and the source split between paths is not proportional to capacity (on the last pair path 0 carries 11 507 source and 1 039 retransmits, path 1 carries 8 493 and 3 888; `rev_i_checks.out`). A two-path form needs the source split and the retransmit path mix, both outputs of the model's placement. **Not derived here.**
- So the derived statement is: O\* = c·RTT·(1 − ε + ε²) for one path, and for N identical paths as N times that. The c7 and c8 agreement (within 0.9 point) is a property of those two cells.

**R3. What changes in the block.**
- Item 2: the form's "order 1 in N" is shown for identical paths only. The engine comparison follows F.md's revised state (the nominal-RTprop reading is one row of four).
- Item 4: the fate S values (87–95, 190–209) are provisional: they use a per-path loop that is a one-path value, and F.md's own anchors are provisional too. The "adopt §6.1" row is the model form of F.md's fourth candidate.
- Item 5, restated. Bounding test (green today): the long-run Bulk mean within [0.99, 1.02] of the form at one path and at identical paths, ε ∈ {.01, .05, .10, .20, .30, .40}. **Owed, red today as a statement:** no form predicts an unequal pair within 2 points. Execution witness: a long Bulk run at ε .001 and BDP 512 stalls on 0.76 of the ticks after the ramp, and at BDP 480 on none.
- Item 6, restated: at q .5, more than 1 % of the ticks after the first 4 RTT of a 20 000-symbol run stalled on a cell where the form puts demand below 0.93 of the pool, or none stalled where it puts demand above the pool.
- Cost and order: unchanged. The unequal-path form is a further model-side derivation, needed only under fate S.

---

## M02: wasm tail target interpolation (Bulk anchor 0.05)

### 1. Triage

- **Root input:** the dial δ. The engine's law is ledger D06 (verdict OK, a declared dial; never exercised on a measured cell).
- **Where it lives now:** `raptorpath-math/src/span_forms.rs:69` (`sim_tail_target_of_delta`), re-exported at `raptorpath-wasm/src/lib.rs:325`, read at construction `:2076`. Bound test `lib.rs:3947`. The ledger's `loc` (`lib.rs:247–261`) is gone.
- **Covered by:** `wasm-modeswitch-audit.md` W1 (class A, continuous, kink at Auto). No derivation of the 0.05 anchor anywhere.
- **Three knobs:** do not replace it (L5 keeps r(β(δ)); the knobs page reads the same map). **ADR-0084:** not a site.
- **R02's tail-target sweep does not gate this.** The model should evaluate the engine's declared law whatever that sweep finds; if R02 changes the law, both sides change through one function.

### 2. Sentence and formula

Paper §4.1: "the tail target the rate law protects is the base target scaled by the hint's price ratio."

```text
   t_tail(δ)  =  clamp( base · δ_auto/δ ,  10⁻⁹ ,  0.1 )            base = 10⁻⁵     (engine: control/fec_rate.rs:371–372)
```

The model runs a different expression:

```text
   log₁₀ t_model(δ)  =  piecewise linear in log₁₀ δ through (50, −7), (0.5, −5), (0.005, log₁₀ 0.05); flat outside
```

Shape check, sentence against the model's formula:
- **Slope: disagree.** −1 at every δ in the paper; −1 above Auto and −1.8495 below it in the model (measured). A kink at Auto: a ±2 % nudge moves t by 0.0162 decades on the Bulk side and 0.0086 on the Realtime side (continuous, not smooth).
- **Anchors:** equal at Realtime and Auto to 1 ulp (bits `…af48` against `…af49`, `…68f0` against `…68f1`); at Bulk 0.05 against 10⁻³, a factor 50.
- **Units and monotonicity:** agree (a probability, decreasing in δ).
- **Why 0.05:** it is `BULK_TAIL_BUDGET`, the end-of-stream budget t_end of the *late-is-fine* law (§4.5), used here as the *anchor* law's tail target. Two different quantities. Before the β mix existed the model needed t ≥ ε at Bulk to reach r\* = 0. The (1 − β) weight does that now, so the anchor's own glide to 0 is a second fade on top of it.
- The comment at `lib.rs:306` says "§4.1 fixes only the presets". §4.1 gives t_tail at every δ. Stale.

**Who reads t in the executed model** (every reader of `self.tail_target`, `lib.rs`):

| reader | weight at Bulk | effect of the map |
|---|---|---|
| anchor term of the rate mix (`:1577`) | (1 − β) = 0 | (1 − β)·[r\*(t_§4.1) − r\*(t_model)] on (0.005, 0.5), zero at both ends |
| completion budget `r_tail·W·dχ·(1 − β)` (`:1387`) | 0 | same weight |
| **W\* on the page, W slider at Auto (the page default)** | **1, unweighted** *(After review: but through two clamps; see below)* | W\* at the Bulk preset: 40 against 200 (default cell), 80 / 104 (c7), 67 / 90 (c8), 33 / 320 (.10/.3/80) |
| readouts `get_delta_eff`, `get_r_star_auto`, `get_derived_w`, the cartoon's r\* and caption | — | display |

*Post hoc* numbers (`m02_tail.out`, `m0102_extra.out`):
- Anchor reader, closed form at the true ε, W 64: the largest gap is 0.017 (ε .05), 0.031 (ε .10), 0.014 (ε .025), ~~0.074 (ε .20, q .1)~~ *(After review: not executed. Both r\* values there, 1.022 and 0.846, are above `MAX_OVERHEAD` = 0.5; after the cut the gap is 0.001)*, each near δ ≈ 0.026–0.035 (β ≈ 0.58–0.64). Zero at Bulk and from Auto up.
- W\* reader, Bulk preset, sim run at each W: ticks identical on all four cells (569, 269, 343, 645); repair symbols +1, +1, 0, +36; overhead +0.05, +0.05, 0, +2.2 points.
- Under §4.1, W\* sits at its latency ceiling c·RTT at every δ on all four cells. That is R07's pinned window, seen from the model.

So the existing bound (log₁₀ 50 on t) is not a bound on any executed law. At the point where it is attained the rate does not read t at all, and the one unweighted reader (W\*) has no test. *(After review: this stands. "The one unweighted reader has no test" stands too, but what a test of it can witness is limited; see below.)*

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| base 10⁻⁵ | declared (the engine's `target_tail_loss` default) |
| δ_auto 0.5 | cited (Copa) |
| ζ(δ) = δ_auto/δ | declared dial |
| clamp bounds 10⁻⁹ and 0.1 | **none stated** in §4.1. Bind fraction 0 of 466 points on the slider's 2 % grid; reached only at δ ≤ 5·10⁻⁵ or δ ≥ 5 000 |
| model: 0.05 | **none** (§11.2: "an e.g. promoted to a constant"), and it is the wrong quantity here |
| model: the log-log interpolation | declared ("the visualizer's documented choice"); no derivation |

### 4. Status: DERIVED

Nothing new to derive: the law is §4.1's, already in the paper with a formula. The model change, exactly:
- Step 1, model crate only: the wrapper at `raptorpath-wasm/src/lib.rs:325` returns `(1e-5 · zeta_of_delta(δ)).clamp(1e-9, 0.1)`, the engine's own expression. Everything that reads the map follows through that one export: the constructor (`:2076`), `warm_scan.rs:73` (repointed to the wrapper), and both pages (`interactive-visualizer.html` and `knobs-visualizer.html`, six references each: W\*, the cartoon's r\*, the readout, the r\* chart).
- Step 2, `raptorpath-math` (an engine crate, so the owner's word): delete `sim_tail_target_of_delta` (`span_forms.rs:69`) and its own test (`:184`). It has no engine caller (a grep of every `.rs` finds it only in `span_forms.rs`, the wasm `lib.rs` and `warm_scan.rs`); until then it is dead code there.
- Gates that move: `test_visualizer.mjs` §7c (`:236`, the Bulk anchor) and §7d3 (`:324`, the slope in the tolerance); in `raptorpath-wasm/src/lib.rs` the bound test (`:3947`, with its Bulk-anchor line `:3987`) becomes an equality and `test_sim_tail_target_of_delta_anchors` (`:4446`) takes 10⁻³ at Bulk; the give-up tests' `cartoon_residual` (`:4636`) follows through the wrapper. Page text: the caption "the tail target loosens toward ε (r\* gliding to 0)" on both pages and the model-vs-engine row. Paper §11.3: the "visualizer Bulk tail target" row is deleted.
- A later, separate step may make the engine call the same function (a zero-behaviour refactor under the scope rule). Not needed for this row.

Predictions, written now:
- **Main's six goldens: predicted unchanged, run without capture.** Two different reasons. The two Bulk rows: β = 1 exactly, so both t readers in the sim are weighted 0 and the rows pass W = 64. The Auto and Realtime rows: the weight is 1 and t moves by 1 ulp; what covers them is a measurement of the reverse move: the classic hints ran exactly 10⁻⁷ / 10⁻⁵ / 10⁻³ until 2026-11-14 and all six rows matched the continuum bit for bit (audit F1 table, wasm32; merge `0857a0cd` "goldens unchanged", native).
- **The five knob goldens (`test_knobs_golden`, `knob_sim_tests.rs:572`): unmeasured.** All five run the "realtime" name (weight 1, t one ulp off) at finite T under a stream, an outage or an overload, and were captured after 2026-11-14 under today's bits. If one moves, it is a deliberate re-capture in its own commit, not a defect.
- ~~**The Bulk-side nudge gates still pass, with about half the margin.**~~ *(After review: predicted to pass, untested. The proxy matched on .05/.5/50 (3.19 against 3) and missed by 2.2× on .10/.3/80 (4.43 against 2), so one agreement out of two does not validate the 4.6.)* `test_continuum_one_law_across_the_dial` and `test_visualizer.mjs:352` assert |ΔFEC@300| ≤ 10 between δ 0.005 and 0.00525 on .05/.5/50. Today 3. First-order prediction under §4.1: 4.6 (the sum of (1 − β)·r_anchor over the 1 126 source symbols sent by tick 300, anchor from the production `controller_rate` on the run's live estimator; the same sum under today's map gives 3.19 against the measured 3; `m02_bulk_nudge.out`). The off-Bulk anchor more than doubles (median 0.146 → 0.331) but carries a weight of 0.0106.
- **Interior of the dial, default cell, W 64:** mid-stream median r rises. Closed-form size at the true ε: +0.011 (δ 0.158), +0.016 (0.05), +0.017 (0.030), +0.016 (0.016), +0.010 (0.008). The sim reads p̂₉₅, so expect the same sign and 1–2.5 times the size (today's medians: 0.246, 0.145, 0.104, 0.056, 0.017). *(After review: the sim-level sizes are replaced by the live-estimator values in R2 below: at most +0.024 to +0.030 on the mild cells.)*
- **Page at the Bulk preset, W at Auto:** W\* 40 → 200 (default cell); completion ticks unchanged; overhead up by ≤ 0.1 point on the presets.

### 5. How to verify

- **Red today:** `model_tail_target_is_the_paper_law`: on the 2 % grid over [0.005, 50], |log₁₀ t(δ) − log₁₀ clamp(1e-5·ζ(δ), 1e-9, 0.1)| ≤ 10⁻¹². Today 1.699 at Bulk. It replaces `test_sim_engine_tail_anchor_divergence_is_bounded`.
- **Absolute anchors:** t = 10⁻⁷, 10⁻⁵, 10⁻³ at 50, 0.5, 0.005 (red at Bulk: 0.05). `test_visualizer.mjs` §7c pins the old Bulk anchor and moves with it.
- **±2 % through the presets:** steps of 0.0088 and 0.0086 decades on both sides of every preset. §7d3's tolerance for t tightens from 0.0477 to 0.0258 decades (slope 1 in place of 1.8495).
- ~~**Red today, the unweighted reader:** W\*(δ) from the page's own inputs equals the value under §4.1 at the Bulk preset (today 40 against 200).~~ *(After review: withdrawn as a test. It witnesses the latency ceiling, not the map.)*
- ~~**Until the change lands, a bound on the executed law** (green today): (1 − β)·|r\*(t_model) − r\*(t_§4.1)| ≤ 0.08 over the grid at the four cells above, and = 0 at the three presets.~~ *(After review: the 0.08 was set from a value that is never executed and is about 2.6 times loose. Restated below.)*
- **Bind gauge:** the clamp's bind count over the slider grid, reported (0 of 466).
- **Execution witness:** at δ = 0.05 the anchor term runs: mid-stream median r 0.145 > 0 with 297 repair symbols (today), while at δ = 0.005 r = 0 and repair = 0.
- **N:** the law takes no N.

### 6. Falsifier

- One of main's six golden rows moves when the suite runs without capture: something reads t at a preset that the reader table missed. (A knob row moving is not a falsifier; that set is unmeasured.)
- |ΔFEC@300| across the Bulk nudge above 10: the first-order sum is wrong, and the gate's bound must then be re-derived from (1 − β)·r_anchor, not loosened to fit.
- Mid-stream r at δ = 0.03 falls or does not move: the anchor term is not what sets r there.
- R02's sweep shows consumed r does not respond to t_tail at all on the tight side: then the tail target is clamp-set in the engine and this row's change is cosmetic on both sides (the law is still the declared one).

### 7. Cost and order

Step 1: model change in `raptorpath-wasm` plus both pages' text and two gate edits; no engine crate, no VM. All eleven goldens run without capture first. Step 2 touches `raptorpath-math` (dead-code removal; the owner's word, and `binid.yml` should confirm an identical binary). Waits on nothing. Do it after M03's re-label; it is independent of M01 and M04, except that the cartoon's R (M04) reads the same r\*.

### After review (2026-12-01)

**R1. The W\* red test is withdrawn.** With the page's own arguments W\* equals the latency ceiling c·RTT for every t in [10⁻⁹, 1.55·10⁻²] on the default cell (200), and likewise on c7 (104, t ≤ 1.00·10⁻²), c8 (90, t ≤ 1.17·10⁻²) and .10/.3/80 (320, t ≤ 2.51·10⁻²); today's 40 is the burst floor (`rev_b_m02.out`). The interior law sets W only for t in a narrow band (1.58–2.07·10⁻² on the default cell). So "W\* at Bulk equals the §4.1 value" passes for any map with t(0.005) below about 10⁻², and it tests two clamps, not the map. The honest red test is the first one in item 5: the map against §4.1, on the grid. The W\* change stays as a predicted consequence (40 → 200 at the Bulk preset).

**R2. The executed gap is smaller than written.** The 0.074 came from the unclamped closed form. Through the production `controller_rate` (with its 0.5 cut) and the run's live estimator (`rev_c_m02_gap.out`):

| cell | closed form at the true ε, cut at 0.5 | live estimator, largest median over ticks 150–400 | largest single tick |
|---|---|---|---|
| .05/.5/50 | 0.017 | 0.021 | 0.024 |
| .10/.3/80 | 0.026 | 0.026 | 0.030 |
| .025/.5/13 | 0.014 | 0.011 | 0.016 |
| .20/.1/100 | 0.001 | 0.000 | 0.000 |

- The bounding test, restated (green today): (1 − β)·|r_anchor(t_model) − r_anchor(t_§4.1)| ≤ 0.035 per tick, both anchors from `controller_rate` on the live estimator, over δ ∈ [0.005, 0.5] at these four cells; exactly 0 at the three presets. The measured maximum is 0.030.
- On the harsh cell the tail map changes nothing at all: r sits at the 0.5 clamp under either map. That is the rate law operating as a constant there (the same pin M04 reads R through).
- The interior prediction in item 4 (+0.010 to +0.017 at the true ε, "1–2.5 times" in the sim) is replaced by these live values: at most +0.024 to +0.030 on the mild cells, 0 on the harsh one.

**R3. The Bulk-nudge prediction is untested.** The first-order sum agreed with the measured ΔFEC on the gate's own cell and over-read by 2.2× on the other cell tried. The prediction (4.6 against a bound of 10) stays as written but carries no validation; the falsifier in item 6 stands.

**R4. What stands.** The triage, the shape check (slope, anchors, the kink, the 0.05 being the late-is-fine budget), the provenance table, the reader table, status DERIVED, the two-step change, the golden predictions (main's six by argument and by the measured reverse move; the five knob rows unmeasured), and the cost line.

---

## M03: wasm rate β-guard and the dead classic-hint machine

### 1. Triage

- **Already fixed on main.** `d9a2a3d4` (2026-11-14, merge `0857a0cd`) deleted the classic machine, the `bulkness > 0` guard, the hint-gated ρ, the stepping accessor and the page's `hint === 'fixed'`. Roadmap node `model-defect-dead-machine` is done and says "Law ledger M03 has not been re-labelled".
- **Covered by:** `wasm-modeswitch-audit.md` F1, F2, W11, W17, V1 (the fix as specified there).
- **Three knobs:** unchanged (the alias table is construction-only). **ADR-0084:** not a site.

### 2. Sentence and formula

Paper §4.5: "both laws are always computed and blended by the dial; there is no `if β == 0` fast path."

```text
   r(δ)  =  (1 − β(δ)) · r_anchor  +  β(δ) · r_late-is-fine
```

The model's `rate_now` (`lib.rs:1561–1589`) is that line: two `controller_rate` calls, one return. Shape: agrees (R01 in `ledger-plan\R.md` holds the shape check; nothing differs here). The named hints are an alias table onto δ at construction (`:2070–2075`: bulk 0.005, realtime 50, everything else 0.5) and every hint honours ρ (`:2085`).

### 3. Provenance per symbol

As R01: δ_auto cited, δ_bulk declared, β derived from the dial, linear in log δ declared. The model adds none.

### 4. Status: DERIVED, and done

Nothing to derive and nothing to build for the row's two verdicts. Measured on the committed build (`m03_alias.out`):
- "bulk", "auto", "realtime" equal continuum@δ on all 14 readouts at all six golden cells, including `get_r_star_auto` and `get_derived_w`, the two the audit found different.
- Every hint honours ρ: at .30/.05/150, ρ .95, the three names give up 86 / 100 / 100, the same as continuum@δ.
- `get_completion_exposure`: max χ 0.99865 at δ = 0.5, 0.5·(1 − 10⁻⁹), 0.5·0.98 and 0.5·1.02. No step (the audit measured 0 against 0.99865).
- Mid-stream median r across Auto ±2 %: 0.3436 / 0.3453 / 0.3454.

What was searched: the non-test part of `lib.rs` (above line 3280) and the UI script of both pages, for comparisons on `bulkness`, `rho`, the δ price or a hint; `consumer.rs`, `link.rs`, `budget.rs` and `warm_tail.rs` do not name any of those (`warm_scan.rs` is a scan tool whose "hint" is a warm-start index). T and H were not grepped by hand: `raptorpath-wasm/tests/knob_deny.rs` is the source deny test for them, and it was not run here. The residue, none of it a verdict of this row:

| site | class | note |
|---|---|---|
| `continuum_tail`: `if self.bulkness <= 0.0` (`lib.rs:1430`) | display only (audit W8) | feeds `get_delta_eff`; no step (10⁻⁵ at 0.5 and at 0.5·(1 − 10⁻⁹)). Still a β guard in the source; one line to delete |
| `hint == "fixed"` (`:2078`) and three `fixed_r` returns | audit class D | the r-override; reachable from neither page; the owner's word is still open |
| wasm export `controller_rate(…, bulk_late_is_fine: bool, …)` (`:180`) | audit W19, class A | a term selector for the two always-computed terms; a shared mix function would remove the bool |
| page captions (`dp >= 45`, `customRho < 1`, `beta >= 0.999`, …) | text only (V7–V13) | no law |
| `legacy_*` | `#[cfg(test)]` | test ablations |

### 5. How to verify

- **No red test exists for the row's verdicts, and none is invented.** The pins are green: `test_rate_now_has_no_beta_branch` (source check), `test_visualizer.mjs` §7d3 (Auto ±2 %), `test_continuum_one_law_across_the_dial`, the six goldens.
- **Red today, for the residue only:** the same source check applied to `continuum_tail` (it finds `bulkness <=`). Fix: delete the guard; the blend returns t at β = 0 to an ulp.
- **Absolute anchors:** β(50) = β(0.5) = 0 and β(0.005) = 1 exactly (pinned). **Execution witness:** the Bulk golden rows run the mix with the anchor weighted 0 (repair 0 at .05/.5/50).

### 6. Falsifier

A named hint whose fingerprint or any accessor differs from continuum@δ(hint) on a native run (measured here on wasm32 only).

### 7. Cost and order

Docs only: re-label the row (verdict OK, fix class none), correct paper §11.3 (below) and mark the drift doc as a snapshot. The one-line guard is an optional model cleanup with no golden impact. No dependency. First.

### After review (2026-12-01)

Stands as written (the reviewer's `a_m03.mjs` reproduces the alias identity).

---

## M04: wasm give-up law (cartoon and sim)

### 1. Triage

- **Root inputs:** R (R03: the `p_fec_normal` cut, provisional), D(δ), the declared ρ.
- **Where it lives now:** `giveup_budget` (`lib.rs:296`), the sim block (`:2559–2590`), readouts (`:3208–3221`), tests (`:4624`), the cartoon (`interactive-visualizer.html:3676–3682`).
- **Covered by:** `giveup-law-model.md` (the shipped law, complete, with its tests). Paper §5.6 has since been rewritten by ADR-0084: the budget is the declared 1 − ρ and R is a gauge; "the wasm model still runs min(1 − ρ, R) until its own `GOLDEN_CAPTURE=1` commit".
- **ADR-0084 frozen.** The model's move to the paper's form is part of that work. No build is proposed on it.
- **Three knobs: replaces it.** ρ becomes a reported share; the lifetime T and the floor give up. The knobs page passes no ρ (budget 0 there, gated), and the ρ code is deleted at acceptance (plan Q-V2). The engine's twin is S04 (`ledger-plan\S.md`), which the proposal also deletes.
- So the row's law is dead under either successor. It is still the law main's page runs, so it is read here as shipped.

### 2. Sentence and formula

Shipped sentence (`giveup-law-model.md`): "a hole is given up only after the deadline D(δ), and never beyond both what the contract allows and what FEC leaves unrecovered."

```text
   give up  ⇔  age > D(δ)   ∧   G + 1  ≤  min( 1 − ρ , R(t) ) · S(t)
   R(t) = ε̂(t)·(1 − P_fec(r(t), ε̂(t), W(t), σ²(t)))        G = holes given up so far,  S = source sent so far
```

Shape check:
- Continuous and non-increasing in ρ; 0 at ρ = 1 with no branch. Agrees.
- **Order in time: disagrees.** "What FEC leaves unrecovered" over a run is I = Σ R(t)·ΔS(t). The formula multiplies the *current* R by *all* source ever sent, and G never falls, so the realized bound is the running maximum of R(t)·S(t). They agree only if R is constant. This is the engine's shape too (S04, R.md R03 item on `shed_allowed`). *(After review: the shape statement stands: the only bound the formula enforces is the running maximum of min(1 − ρ, R(t))·S(t). What I called "what FEC leaves unrecovered" is the estimator's own integral of R, not the realized residual; see below.)*
- *Post hoc*, sim, W 64 (`m04b.out`):

  | cell ε/q/RTT | δ | I | given up, ρ .95 / .90 | max of budget·S |
  |---|---|---|---|---|
  | .20/.1/100 | Auto, Realtime | 0.51 | 4 / 4 | 4.97 |
  | .30/.1/100 | Auto / Realtime | 0.80 | ~~7 / 10~~ 7 at Auto and 10 at Realtime, each at both ρ *(After review: the column slipped)* | 10.8 / 10.2 |
  | .30/.05/150 | Auto, Realtime | 16.9 | 100 / 115 | 100 / 162 |
  | .30/.05/150 | Bulk | 32.2 | 86 / 86 | 100 / 120 |
  | .05/.5/50, .10/.3/80 | Auto, Realtime | 0.00 | 0 / 0 | 0.00 |

  ~~At Auto and Realtime on the harsh cells the count is 6–13 times the run's residual.~~ *(After review: one seed, and I is the estimator's integral, not a residual. Over 24 seeds G / I is not a stable ratio; against the holes FEC really left, G is far below. See below.)* R rises through the run (ε̂ 0.09 → 0.20 on .30/.05/150). On all three cells r sits at the 0.5 overhead clamp on every tick of the run (829 of 829, 916 and 942 of 916 and 942, 1 392 of 1 392; `m04c.out`): the rate law operates as a constant there, so R is read through a pinned rate.
- **The ρ dial in the sim** (`m04_giveup.out`), given up at ρ = 1 / .999 / .99 / .98 / .95 / .90: *(After review: the table below is one seed. The model's channel seed is a hash of ε, q and RTT, so the page always shows this draw)*

  | cell | Auto and Realtime |
  |---|---|
  | .05/.5/50, .10/.3/80, .20/.5/50 | 0 / 0 / 0 / 0 / 0 / 0 |
  | .20/.1/100 | 0 / 2 / 4 / 4 / 4 / 4 |
  | .30/.1/100 | 0 / 2 / 7–10 at every ρ ≤ .99 |
  | .30/.05/150 | 0 / 2 / 20 / 40 / 100 / 115 |

  So "ρ is inert at Auto and Realtime" holds for the cartoon's steady inputs and for the sim's median R (2·10⁻¹⁰ to 6·10⁻⁴). For the sim's count it needs two qualifications:
  - ~~**On the ledger's own two harsh gauge cells** (.20/.1/100, .30/.1/100) the count's ceiling is 4.97 and 10.2–10.8 of 2 000, so ρ moves the count only where 1 − ρ is below 0.0025 and 0.0054: the top 2 and the top 5 of the slider's 100 positions. Nearly inert, not inert.~~ *(After review: "top 2 and top 5 positions" is the default seed. Across 24 seeds the ceiling is 7.4 ± 8.1 and 35.5 ± 17.6 of 2 000 at ρ .95 (maximum 36 and 82), so ρ's reach is 1 − ρ below about 0.004 and 0.018 on average and up to 0.018 and 0.041.)*
  - ~~**On .30/.05/150**, which is not one of the ledger's five gauge cells but is reachable from the page (ε to 0.30, q from 0.02, RTT to 500), ρ acts over the whole slider, and 1 − ρ is the smaller term at 24 of the 100 give-ups at ρ .95.~~ *(After review: the default seed is a tail draw there (its loss share ranks 23 of 24; G 100 against a mean of 30). ρ still acts, over a narrower range: the ceiling averages 45 of 2 000 at ρ .95.)*
  - On the mild cells the law is inert in both terms: nothing is given up at any ρ.
- **The reported "bind" is not a bind gauge.** It names the smaller argument of the min. At Bulk on .05/.5/50 three holes are given up at every ρ ≤ .99 against a budget of 20–70: neither term limits the count, the age gate and ARQ do.

The successor on paper (§5.6, ADR-0084), reduced to the model (one clock, oracle feedback, no pending verdicts):

```text
   give up  ⇔  age > D(δ)   ∧   G + 1  ≤  (1 − ρ) · S          R reported, not an operand
```

Counts against counts, so the order-in-time defect goes with R.

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| D(δ) = min(b(δ)·RTT, 2·RTT) | b derived (§5.4); RTT is the model's capacity-weighted mean `srtt_meas`, where the paper says the largest RTprop over live paths. A second small divergence, untested |
| 1 − ρ | declared dial |
| R | derived (§5.6), inherits R03's cut; provisional |
| W(t) inside R | the sim's live encoder window; the cartoon uses A\*. Each site its own window (declared in `giveup-law-model.md`) |
| r(t) inside R | the live rate, at the `MAX_OVERHEAD` = 0.5 clamp on the harsh cells (**clamp with no bind gauge in this law**) |
| S(t) | counter. Multiplying it by the current R has **no provenance** (the shape defect above) |

### 4. Status: DERIVED as shipped, superseded; no build

- The shipped law's derivation is complete in `giveup-law-model.md`. Its successor's is complete in paper §5.6. Neither needs a new derivation.
- **No build is proposed.** ADR-0084 is frozen, and three knobs would delete the ρ budget. A third form (the integral I as the operand) would make the sentence true, but nobody chose it and it would be built to be deleted.
- What is owed now is docs and a gauge: re-scope the DEGENERATE verdict (below), and report I, the running maximum and the refusal count next to the existing gauge test.
- Predictions for the paper's form in the model, if it is ever built: G = min(holes that outlive D(δ), ⌊(1 − ρ)·S⌋). On .30/.05/150 at ρ .95 it stays 100 (already budget-bound); at ρ .90 it lies in [115, 200]; on .20/.1/100 at ρ .95 it lies in [4, 100]. On the mild cells at Auto it stays near 0 (no retransmit fires there today, so few holes outlive D = RTT). At ρ = 1 it is 0 everywhere. Goldens (ρ = 1) do not move.

### 5. How to verify

- ~~**Red today, the sentence:** `giveup_count_within_the_run_residual`: G ≤ ⌈I⌉ + 1 at Auto and Realtime on the three harsh cells. Today 4 against 0.51, 7–10 against 0.80, 100–115 against 16.9. It is a finding, not a to-do: it turns green only by a law nobody chose, or goes with R under either successor.~~ *(After review: not red today on .20/.1/100: G ≤ ⌈I⌉ + 1 on 14 of 24 seeds there (it fails on 22 of 24 on .30/.1/100 and 23 of 24 on .30/.05/150). And it compares G with the estimator's integral, which is not the sentence's quantity. Withdrawn.)*
- **Red today, the DEGENERATE verdict as written:** budget(ρ .95) = 5 × budget(ρ .99) > 0 at Auto and Realtime on the mild cells. Today both equal R (1.6·10⁻¹⁶ on .05/.5/50, exactly 0 on .10/.3/80). Green under the paper's form.
- **Absolute anchors (green today):** budget 0 at ρ = 1 at every preset; G = 0 at ρ = 1 on all six cells × three presets (measured).
- **±2 % (measured today):** nudging 1 − ρ by ±2 % moves G by ≤ 2 (98 / 100 / 102; 19 / 20 / 20; 12 / 13 / 13). Nudging δ by ±2 % at a preset moves G by 0 on four of six rows, 1 → 4 at Auto − 2 % on .20/.1/100 and 86 → 97 at Bulk + 2 % on .30/.05/150. Counts this small on one seed cannot carry a step claim; the law-level continuity test is on the budget function, and a seed ensemble is owed before the sim's count is gated. *(After review: the ensemble exists now. Seed means of G at δ·{0.98, 1, 1.02}, ρ .95: 31.7 / 31.7 / 30.7 at Bulk on .30/.05/150; 3.5 / 3.5 / 3.5, 28.6 / 28.8 / 29.2 and 30.9 / 30.4 / 30.4 at Auto on the three harsh cells. No step at a preset.)*
- **Bind gauge owed:** refusals (holes past D that the budget refused) and which term refused, per run; and the share of ticks with r at the 0.5 clamp (1.0 on the three harsh cells at Auto and Realtime).
- **Execution witness:** `sim_gives_up_by_the_law_at_auto_and_realtime` (given up > 0 at ρ < 1 on cells where the budget admits a symbol; every give-up older than D).

### 6. Falsifier

- ~~For the shape finding: a harsh cell at Auto where G ≤ I. Then the running-maximum reading is wrong.~~ *(After review: badly posed: a bound can be slack, and G ≤ I does happen (14 of 24 seeds on .20/.1/100). The falsifier of the shape statement is a run with G above the running maximum of min(1 − ρ, R)·S; 0 of 288 runs.)*
- ~~For the re-scoped verdict: G identical at ρ .99 and .90 on .30/.05/150 (measured 20 and 115).~~ *(After review: one seed. Restated below on the ceiling across seeds.)*
- For the paper's form: G above ⌊(1 − ρ)·S⌋ at any ρ, or above 0 at ρ = 1.

### 7. Cost and order

Docs now (ledger text, roadmap node `model-defect-rho-inert`). The gauge is tests only. Any law change waits on the owner (three knobs or ADR-0084), not on R03: R03 matters only if min(1 − ρ, R) is kept.

### After review (2026-12-01)

**R1. My counts were one seed, and on two cells a tail draw.** The sim's seed is a hash of (ε, q, RTT), so a cell always shows the same draw. The reviewer varied q by k·10⁻⁹ to change the seed and not the physics; rerun here (`rev_h_m04_seeds.out`, `rev_i_checks.out`), Auto, ρ .95, 24 seeds:

| cell | G, mean ± sd (min–max) | G on the default seed | ceiling max min(1 − ρ, R)·S, mean (max) | estimator integral I, mean (max) |
|---|---|---|---|---|
| .20/.1/100 | 3.5 ± 4.4 (0–18) | 4 | 7.4 (36) | 0.4 (1.2) |
| .30/.1/100 | 28.8 ± 16.4 (1–77) | 7 (its loss share ranks 2 of 24) | 35.5 (82) | 7.5 (50) |
| .30/.05/150 | 30.4 ± 22.3 (2–100) | 100 (ranks 23 of 24) | 45.1 (100, the 1 − ρ cap) | 3.3 (19) |

The ensemble is valid: the first-transmission loss share centres on ε (0.202, 0.292, 0.299).

**R2. "6–13 times the run's residual" is withdrawn.** I = Σ R·ΔS integrates the law's own R, and R is a poor estimate on these cells: ε̂ reads 0.02–0.11 on the true 0.20 cell (0.02–0.14 and 0.08–0.25 on the two 0.30 cells), and r sits at the 0.5 clamp on every tick. Against what FEC really left, G is small. At ρ = 1 on the default seed the sim retransmits 196, 254 and 767 times on the three cells, with 82, 121 and 176 holes pending at the peak; at ρ .95 it gives up 4, 7 and 100. So the sentence "never beyond what FEC leaves unrecovered" is met in fact, by a wide margin. What is wrong is R as an estimate of that residual: I is 0.5, 0.8 and 17 against hundreds of unrecovered holes.

**R3. The verdict's scope, restated.** ρ acts in the sim wherever 1 − ρ is below the ceiling's share, (max R·S)/S. At ρ .95 that share averages 0.004, 0.018 and 0.023 on the three harsh cells and reaches 0.018, 0.041 and the 0.05 cap on single seeds (the reviewer's figure is 0.003–0.04). So "ρ inert at Auto and Realtime" is still false there, but ρ reaches only the top few percent of the slider, not "the whole slider", and the reach is a random variable of the run. On the mild cells the law is inert in both terms (G = 0 on 24 of 24 seeds on .05/.5/50).

**R4. What stands.**
- G ≤ max over the run of min(1 − ρ, R(t))·S(t), on 24 of 24 seeds at each of the 12 conditions run (288 runs). This is the only bound the formula enforces, and it is the shape statement of item 2.
- No step in the seed mean of G across a preset ±2 % (the largest move is 1.0 symbol).
- G = 0 at ρ = 1: by the formula (budget 0), and measured on the default seed of all 18 cell and preset pairs.
- r at the 0.5 clamp on every tick of the harsh-cell runs (default seed).
- The reported "bind" names the smaller argument of the min and is not a bind gauge.
- Status, ADR-0084 frozen, three knobs deletes the law, no build proposed.

**R5. Item 5 and 6, restated.**
- One red test is left, and it is a property of the paper's form, not a defect of the shipped one: budget(ρ .95) = 5 × budget(ρ .99) > 0 on the mild cells (today both equal R: 1.2·10⁻¹⁶ and 2.3·10⁻¹⁷ on .05/.5/50, 0 on .10/.3/80; `rev_g_m04b.out`). `giveup_count_within_the_run_residual` is withdrawn.
- Bounding tests (green today, seed ensemble of 24): G ≤ the running maximum; G = 0 at ρ = 1; |seed mean of G| moves by ≤ 2 across a preset ±2 %.
- Gauges owed: the refusal count, and R's integral beside the realized residual (holes that outlive D at ρ = 1), so the estimate's error is printed. That gauge belongs to R03's row as much as to this one.
- Falsifier of the scope: a harsh cell where the seed mean of G is the same at ρ .999 and ρ .95 (then ρ is inert there after all). Not run as an ensemble at ρ .999; on the default seed G is 2 against 4, 7–10 and 100.

---

## Contradictions with the ledger and the docs

1. **M03 is fixed and not re-labelled.** The two MODE-SWITCH verdicts describe code deleted on 2026-11-14. Measured on the committed build: no difference between a named hint and the continuum on any readout.
2. **Every `loc` is stale.** M01: `lib.rs:422`, `:2463`. M02: `raptorpath-math/src/span_forms.rs:69`. M03: `lib.rs:1561`, `:2070`. M04: `lib.rs:296`, `:2559`; page `:3676`.
3. ~~**M04's verdict needs a scope.** "ρ inert at Auto and Realtime" is true of the cartoon's inputs and of the sim's median R. In the sim's count it is nearly true on the ledger's two harsh gauge cells (ρ acts on the top 2 and top 5 of 100 slider positions) and false on .30/.05/150, a cell outside the ledger's five but reachable from the page: 0 / 2 / 20 / 40 / 100 / 115 over ρ. Roadmap node `model-defect-rho-inert` quotes the same sentence.~~ *(After review: the scope is narrower than I wrote. Still false as "inert" on the harsh cells, but ρ reaches only where 1 − ρ is below the ceiling's share of the source, 0.004–0.023 on average across 24 seeds at ρ .95; my 0 / 2 / 20 / 40 / 100 / 115 is one tail draw.)*
4. ~~**M04's `formula` and `paper` columns are stale.** Paper §5.6 no longer has min(1 − ρ, R); it has the declared 1 − ρ with R as a gauge (ADR-0084).~~ *(After review: overstated. The ledger's `formula` column matches the code the model runs; only its paper pointer is stale (§5.6 now states the declared 1 − ρ with R as a gauge).)*
5. **M04's gauge is not a bind gauge.** It reports the smaller argument of the min, not whether the budget limited the count. New here: the realized budget is a running maximum of R(t)·S(t)~~, 6–13 times the run's residual at Auto and Realtime on the harsh cells~~ (the same shape S04 and R03 found in the engine). *(After review: the multiple was against the estimator's own integral on one seed. The running maximum stands on 24 of 24 seeds; R under-reads the realized residual by a large factor.)*
6. **M02's evidence bounds the wrong thing.** log₁₀ 50 is a bound on t at a point where the rate does not read t. The executed gap is (1 − β)·Δr\* ~~≤ 0.074~~ ≤ 0.030 *(After review: through `controller_rate` and the live estimator; 0.074 was above the 0.5 overhead cut)*, zero at the presets, and the page's W\* reads t unweighted with no test (40 against 200 at Bulk on the default cell) *(After review: that difference is the burst floor against the latency ceiling, so it cannot test the map)*.
7. ~~**M01's fix class ("adopt §6.1") conflicts with F01's plan**, which withdraws that sentence. In the model the sentence happens to be true (ask / mean demand 1.11–1.31), so adopting it would show a store that almost never binds while the engine's does.~~ *(After review: F.md's revised state no longer withdraws the rate × time × (1 + q) shape; it faults the time statistic, and adds a fourth candidate (rate × top-of-loop time × (1 + q)) that in the model is exactly "adopt §6.1". So the fix class is one live candidate's model form, not a conflict. What stands: the model has no jitter, so it cannot show the engine's defect, and no test bounds that.)*
8. **Paper §11.3, two wasm clauses are stale:** the "visualizer Bulk tail target" row still says the model "guards its rate mix with `if bulkness > 0`" (gone since `d9a2a3d4`)~~, and the store row still says the model "scales its pool per path with no guard" (it is a constant per path)~~. *(After review: the second clause is weak. 512·N does scale per path with no guard; the ledger already calls the wording understated, not wrong.)*
9. **`visualizer-drift-2026-11.md`** still lists W11, W14, V5/V6 and the dead machine as "still present". It is a snapshot from before the fixes; C.md reports the same for W14.
10. **`lib.rs:306`** says "§4.1 fixes only the presets". §4.1 states t_tail(δ) at every δ.
