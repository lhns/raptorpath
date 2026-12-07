# Group F (flow control): F01, F02, F03, F04, F05, F07

Base read: main `a3aecd6e`. Docs and Python only; no cargo, no VM, no repo write.
Scratch scripts and outputs: `ledger-plan\F-work\` (`honest_readout.py`, `closed_loop_knee.py` + `.out`, `toy_checks.py` + `.out`).
Every number marked *post hoc* is a check of a formula against stored statistics, not a scored run.
Disclosure: the toy (`closed_loop_knee.py`, stdlib Python, one process) ran on the host for about six minutes, not in Docker.

**Revised 2026-12-01 after an independent review** (`scratchpad\F-review\`). Each row ends with an "After review" section. Struck-through text is the original claim it replaces. Added scratch: `ask_by_time.py` + `.out`, `finegrid.out` (the reviewer's fine grid, rerun), `apply_review.py`.

| row | status | next action | how it is verified |
|---|---|---|---|
| F01 | PLAN | paper §6.1 rewrite (shipped sentence withdrawn), then M1 + the c1s arm set, then the owner fork | ~~closed-loop red tests: pin < 0.5, cap moves with δ, store time invariant in r, absolute anchors c2 188–203 / c8 ≈ 510~~ After review: LATE-tick pin share < 0.5; δ moves the store *time* at fixed r; r does not move it at fixed δ; two starts, one point; bands from the measured maps (c2 168–256, c8 340–1 280 total). None is yet shown red on engine code |
| F02 | DERIVED, build frozen (ADR-0084) | none until ADR-0084 thaws; one premise to check in a sim (a stalled frontier under the bound) | ~~ρ < 1 overload sim: O ≤ cap + burst (unbounded today); per-tick O = store_len at ρ = 1~~ After review: the registered T7a / T7b (O ≤ cap + 1) and T7c; one blackout test to add at step 5 |
| F03 | PLAN | the registered sweep (`burst-bound.md` §6), with one added pool arm | MODEL / FLAT rules of that sweep; `burst_hold_us` anchors 100.0 / 133.3 / 200.0 µs for form T |
| F04 | PLAN (deletion, nothing to derive) | delete after F01's battery; keep `RWM_STORE=<n>` as the one control | deny test on the four env reads; default-path pins; `binid: expected-change` |
| F05 | PLAN (formula, shape, provenance written here) | owner disposition of the seat first; then a bind gauge | absolute N = 1 / N = 2 values; a `[GPIPE]` bind gauge; static-depth falsifier |
| F07 | PLAN | M1 as registered, plus two reported-only readings from the same dump rows | replay crossing ≥ W₉₅ on §60 rows (red today, 6 of 6 below W 160); g_R ∈ [0.84, 1.06]. After review: the toy's own IQR gives g_R 1.15 at c2, outside that band |

---

## F01: pooled store cap

### 1. Triage

- **Root inputs:** E04 (`max_bw`, 6–19× the link) and E03 (`min_rtt`, 5–25× the floor). Their product is 3–34× the ceiling, so the clamp answers on 97–100 % of LATE ticks.
- **But the inputs are not the only defect.** ~~The form is wrong too. On honest inputs the shipped formula asks 0.56–0.62 of the measured knee (table in item 2, *post hoc*).~~ *(After review R1: the holding-time statistic is wrong, not the rate × time shape; 0.56–0.62 holds for the nominal RTprop only.)* Fed its own delivery it contracts to the floor (g = T*/T₀ = 0.5–0.6 at c2; status §23: 41 → 10 in 3 s). Fixing E03/E04 alone turns a pinned law into a collapsing one.
- **Covered by:**
  - `store-law.md` §1–§3, R3–R6: the replacement's form is derived (a time law, G = 1, uniqueness, holes implicit, coupled floor).
  - `store-law-r67.md` (floor candidate C), `store-law-r68.md` (allowance SHORT, ℓ̂ dishonest).
  - `store-law-state.md` (2026-11-19): δ is inert today; the candidate evaluated on stored data; the report-fit condition; c1s cost.
  - `sender-queue-law.md` §2.5, §4, §9: an alternative fate (store δ-free).
  - How far: the form is complete, every input of T* is missing, and nothing of it is in the paper (§6.1 still carries the shipped law; `store-law.md` §11's draft predates R6).
- **Three knobs:** do not replace it. L7: at finite T the store is bounded by rate·(T − ô) with no clamp; at T = ∞ (Bulk, Auto, objects) the bound is still B = this law. Rev 4 kept the pause `O ≥ B` with no exclusion (Q6 answered "no" after defect D1). What the three-knob line may replace is **δ's seat**: `sender-queue-law.md` recommends δ on the intake wait limit and a δ-free store (Q-S4, Q-S5, open).
- **ADR-0084:** the law is not an ADR-0084 site. Its scope is (A4–A6, row F02), frozen.
- **Dependents (3):** F02 (the cap it gates on), F04 (its control arms), M01 (the wasm pool constant).

**Three fates. This is an owner fork, not chosen here:**

| fate | F01 becomes | what is still owed |
|---|---|---|
| S: the time law (owner 2026-11-19, "the proper solution") | n′ = n·Σwᵢ·T*ᵢ/Σwᵢ·T̂ᵢ, δ through T* | sampler, floor estimator, allowance (F07), receiver-bound cells |
| P: δ-free resource bound (Q-S4; also the fallback of node `store-fix-maxbw-minrtt`) | cap = N·P, declared outside the law; the hand-off gate (paper §6.8) keeps occupancy below it | P's provenance. N·2048 fails the horizon condition at c8 today (1 289 old holes at W 4 096; edge 1.9–2.5 k total), so 2048 is not a safe bound wherever it is reached |
| K: three knobs L7 | the same B at T = ∞ | whichever of S or P |

**Order hazard (from `sender-queue-law.md` §2.5):** the hand-off gate (plan 69 is running) empties quinn's queue, so Copa's echo `min_rtt` falls from ≈ 190 ms toward the wire RTT at c2. The pin then releases and the shipped law starts acting on over-read inputs. The gate must ship with the store at N·P and `store_pin` gauged, or after F01.

**Excluded fixes (owner, 2026-11-19):** a smaller pool constant, lever B (64-gap horizon), and τ_rel as a law term (it is mostly `LOOP_WAKE_US` = 1 ms).

### 2. Sentence and formula

**(a) The shipped law** (paper §6.1): "per path the store holds one RTprop of pipe plus the standing queue the dial permits".

```text
   cap  =  clamp( (1 + q(δ)) · Σᵢ bwᵢ · RTpropᵢ ,  10 ,  N·2048 )          q(δ) = (b(δ) + 1)/30
```

Shape check:
- Order in N: 1 (a sum; linear ceiling). Agrees.
- Monotone in bw, RTprop, q. Continuous in δ. Agrees.
- **Units: disagree.** bw counts every wire datagram, the store counts source seqs: ×(1 + r) = 1.03 (Bulk), 1.22–1.32 (Auto).
- ~~**The sentence is wrong, so agreement with it proves nothing.** The store holds a symbol for the echo loop T₀ (propagation + jitter + release lag + hole residence), not for RTprop. Little's law needs T₀. T₀/RTprop is 1.6–2.2 at c2 and ≈ 1.2 at c1s; q ≤ 0.10 never covers that.~~ *(After review R1: the sentence's time is the wrong statistic; hole residence is a small part at c2.)*
- Behaviour at the anchors, on netem truth (`honest_readout.py`, *post hoc*), source units, Bulk:

  | cell | shipped ask, honest inputs | measured knee | ask / knee |
  |---|---|---|---|
  | c2 | 105 | 168 (§60 W₉₅) | 0.62 |
  | c8 (total) | 189 | 340 (§56 0.95 point) | 0.56 |
  | c1s | 217 | no plateau (W 384 → 0.79 of control) | below the map |

  Off Bulk it is lower still (q falls, r rises). *(After review R1: this table is the "nominal 2D" row of a four-row table.)*

**(b) The derived replacement** (`store-law.md` §3, R6.2; `store-law-state.md` §3.1): "once per window, scale the store by the ratio of each leg's target loop to its measured loop, weighted by delivered share".

```text
   n_{k+1}  =  clamp( n_k · Σᵢ wᵢ·T*ᵢ(δ) / Σᵢ wᵢ·T̂ᵢ ,  floor ,  N·knee )          T*ᵢ = Φᵢ + Aᵢ(δ) + Ŝᵢ

   fixed point:   n*  =  Σᵢ λᵢ · T*ᵢ(δ)  +  H
```

Shape check:
- Order in N: the update is a weighted mean, order 0; the fixed point is order 1; the clamp is linear. At N = 1 the sums have one term and Φ = F̂. No path-count branch.
- Units: time ÷ time; n stays in source seqs, so no (1 + r) factor can enter.
- Monotone, continuous in δ through q (and through A's δ part, if any).
- No ρ input. Holes are funded implicitly (they change the loop gain 1 − (1 − H′)·n/(n − H), not the fixed point).
- At the anchors (S60 inputs, 1 200 B symbols, Bulk; **predicted, in sample**): c2 188–203 total; c8 508–514 total (254–257 per path; per-leg split 385 / 122); c1s ≈ 398; c1d ≤ 192 per path. *(After review R2: provisional. These use decision 8's allowance, which F07 says does not stand.)*
- The sentence and the formula agree. What the sentence does not yet say is what Aᵢ is (row F07).

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| (a) bwᵢ | measured, **dishonest** (E04) and in the wrong unit (wire) |
| (a) RTpropᵢ | measured, **dishonest** (E03: a 10 s minimum of a loop that never drains) |
| q(δ) | cited: RFC 8289 §3.2, 5–10 % of RTT; the affine map onto b(δ) is declared |
| floor 10 | resource bound, derived (max of anchor samples × cadence and RFC 6928 IW); gauge `[SUMCAP] floor=` |
| knee 2048 per path | resource bound; its value is a stale static sweep (2026-07-14). ~~**No current provenance**~~ *(2026-12-07: declared by the owner, paper Section 6.1: `5cace520`, c7, N = 2, 1024 → 103, 2048 → 123, 4096 → 141, 8192 → 144 Mbit/s; good to a factor of two, stale, N ≥ 3 open (`store-pool-n3`); not a memory limit. E03, E04 stay DISHONEST-INPUT, the store law stays open)* |
| boot 128 | **none** ("a fit to one cell", §11.2); no gauge |
| (b) T̂ᵢ, T̂minᵢ, wᵢ | measured by a 250 ms window sampler. **No engine source on main** (`slaw-gauge` only) |
| (b) F̂ᵢ, Φᵢ | F̂: candidate C (median of the K lowest-store window minima), not adopted; E13, E14 convicted. The ½ in Φ: derived from symmetric shaping, **untested** off it |
| (b) Aᵢ(δ) | **none** (F07, UNDERIVED) |
| (b) T_w = 250 ms, n₀ = 128, K | declared, no provenance (Q7, Q8). T_w sits below its own lower bound Tp50/q off Bulk (285 ms at Auto, 380 ms at Realtime, c2) |
| (b) λᵢ | not read by the law. It appears in the fixed point only |

### 4. Status: PLAN

The form is derived on main; no input of T* is. Exact work, in order, each with its prediction written now:

1. **Docs (now): paper §6.1.** Withdraw the shipped sentence as a wrong holding time; state form (b) with the table above and every open symbol marked open; state the unit. FORMULA-FIRST puts this before any code. No prediction.
2. **Host, engine sim (`raptorpath/tests/sim_*`, `--features sim,test-seams`): cell SIM-40.** The harness's default link, because `sim_support` has no knob for path 0's rate or delay: one path, 40 Mbit/s, 10 ms each way, `SIM_JITTER_MS=4` (uniform 0–4 ms), `SIM_LOSS=0.013` (Bernoulli per datagram), Bulk, `--window-reliable`, ~~40 s virtual~~, `RWM_DIAG=1`. ~~Read `[SUMCAP]`/`[DCAP]`.~~ *(After review R3: 20 s virtual on a 100 MB object, read per LATE tick; the wall time is unmeasured.)*
   - It is not a replica of c2: the sim serves the rate first and adds delay and jitter after (netem does the reverse), its clock is 1 ms, and c2's loss is Gilbert-Elliott (the docs give both 1.3 % and ≈ 2.6 % at datagram level for it).
   - Prediction: LATE `pin=` ≥ 0.9 and ask/ceiling ≥ 3, if the sim reproduces the ack-bunching over-read.
   - If `pin=` < 0.5 the sim does not model E04's mechanism. Then the closed-loop red tests of item 5 run as a replay on stored `[SLAW]` rows instead, and the test's header says so.
   - Then a static sweep in the same cell (`RWM_STORE` ∈ {64, 96, 112, 128, 160, 2048}) gives the sim's own knee for the absolute test. Prediction: the 0.95 knee sits at 95–125 (`toy_checks.out` §2 gives 103 for this link with no engine quantum; holes and batching add up to ≈ 20, as at c2 and c3).
3. **VM: M1 (plan 66) and the c1s arm set 66c**, as written in `m1-plan.md` §A and §C. Binary `e410d640`, no build, ≈ 1 h + ≈ 45 min. Waits on the owner's Ceph clearance and the plan-66 harness code.
   - M1 predictions (registered text): g_R ∈ [0.84, 1.06] at c2 and c3; IQR_F 2.77–3.49 ms (c2), 4.22–5.33 ms (c3); D12 median drift ≤ 0.3 ms, minimum drift ≥ 7 ms. *(After review R4: the g_R band and the IQR band are one prediction.)*
   - 66c (c1s-400, W 256 / 384 / 640 / 1 024, n = 3): the candidate lands at W ≈ 398, goodput ≈ 0.80 of control; loop gain G ≈ 0.85.
4. **Owner:** S or P (Q-S4, Q-S5), and the c1s price.
5. **Derivation: the receiver-bound term** (only under fate S). c1s and c1d have no knee; the candidate costs ≈ −20 % there. Status calls c1s "a falsifier, not an owner question". No candidate term exists (τ_rel was withdrawn).
6. **Engine (fate S):** the window sampler in the per-leg state (`place-per-leg-impl`, Phase B), then the law, with the gauges of item 5. `binid: expected-change`.
7. **VM battery.** Cells c2-100, c8-100, c1s-400, c1d-400. Arms: MAIN (pinned), LAW, and static stores at the knee, the candidate and 640 per path. The static arms use `RWM_STORE=<n>` (a total, law off): `RWM_STORE_PATH_POOL` is only the law's ceiling, so on the LAW binary a 640 pool would not bind. Hints: Bulk, Auto, and δ = 50 as a number at ρ = 1. n = 6.
   - *(After review R2: the n* values in this line are provisional; the delay and old-hole readings come from §56/§54b's static arms and stand.)* Predictions (LAW against MAIN): c2 Bulk n* 188–203, goodput −0.7 to −2 %, in-order delay ≈ 0.02 s against 0.41 s; c8 Bulk n* ≈ 510, goodput −0.5 %, in-order late mean ≈ 0.09 s against 4.4 s, 0 old holes, 16–20 ranges per report; Auto n* falls with λ_src (c2 0.83, c8 0.78 of Bulk) at an unchanged store time; c1s ≈ 0.80 of control, which fails guard v2 unless step 5 lands.
   - No Bulk-only guard: the Auto and δ = 50 stages carry execution witnesses (repair slots sent > 0).

### 5. How to verify correctness

Closed-loop tests on the realized cap, not pure-function pins (every pure-function pin passes today). These are fate S's tests. Under fate P `store_follows_delta` is wrong by design; its place is taken by "`store_pin` ≈ 0 and delivered delay ≈ wrtt + β/x" (`sender-queue-law.md` §7), and the other four stand. *(After review: this table is replaced by the one in R3 below; tests 2, 3 and 5 here are withdrawn.)*

| test | asserts | red today because |
|---|---|---|
| `store_cap_is_not_a_constant_at_load` (SIM-40, or replay) | ~~LATE `[SUMCAP] pin` < 0.5 and LATE `floor` < 0.5~~ the share of LATE `[DIAG]` ticks at the ceiling, and at the floor, each < 0.5 *(R3: `[SUMCAP] pin=` is whole-run)* | pin is 0.97–1.00 on LATE ticks at c2 and c8 (VM); *predicted red by reading* in the sim |
| ~~`store_follows_delta` (two runs, `RWM_DELTA` 0.005 and 50, ρ = 1)~~ | ~~cap(δ = 50) < cap(δ = 0.005), strictly~~ | ~~the ratio is 1.000 (2 048 / 2 048 at every sweep arm). A ±2 % continuity test passes trivially on a constant, so it is only valid paired with this one~~ *(R3: goes green on a law with no δ term)* |
| ~~`store_time_is_invariant_in_r`~~ | ~~store time W/λ_src equal at Bulk and Auto within 5 %~~ | ~~*post hoc* on the §51 sweep: c2 214 → 254 ms (+19 %), c8 358 → 457 ms (+28 %)~~ *(R3: confounds r with δ; the red numbers are the pin restated)* |
| `store_lands_between_knee_and_flat_edge` (replay of stored `[SLAW]` rows, a Rust port of `store-law/s60replay.py`) | Bulk crossing in [168, 256] at c2 and ~~[340, 640]~~ [340, 1 280] total at c8 *(R3)* | the shipped ask is 8 804–57 740 on logged inputs; the R6.7 line crosses below W 160 on 6 of 6 replicates |
| ~~`store_ask_is_in_source_units`~~ | ~~the ask does not change when repair share r goes 0 → 0.3 at a fixed link~~ | ~~×1.22–1.32 at Auto today~~ *(R3: dropped)* |

Pure-function tests the new law carries (rule 17):
- **N = 1 and N = 2, absolute.** Legs at T̂ = 20 ms, T* = 22 ms: R = 1.100 at N = 1 and at N = 2. Fixed point at λ = 9 500 /s per leg: 209 and 418.
- **Unclamped apart from the clamp:** the ratio form over n from 1 to 10⁶, T̂ from 0.1 ms to 10 s.
- **±2 % through Realtime, Auto, Bulk** on T*(δ): q moves ≤ 0.20 % per nudge, so T* moves ≤ 0.02 % (q part); the same bound is asserted on A(δ) once F07 fixes it. *(After review: Bulk and Realtime sit on b(δ)'s clamp edges, so one nudge at each moves nothing. Assert continuity and non-strict monotonicity there; strict only between presets.)*

Bind gauge per clamp: `[SUMCAP] pin=` (ceiling) and `floor=` exist. Owed: a boot-fraction gauge; `wbind=` (windows with Tp50/T_w > q(δ)); the SACK-prefix bind fraction and the horizon ripe-overflow fraction (`store-law-state.md` §4.5); quinn's backlog as the authority gauge.

Execution witness: `[SLAW]` window lines with a sample count > 0 on every live leg in every LATE window; `[SUMCAP] eng` equal to the refresh count; exactly one R = 1 crossing per row.

### 6. Falsifier

- Closed loop at c2 does not settle to one point from a low and a high start (§43 read BISTABLE with an oracle rate).
- n* outside [knee, flat-region edge] at c2 or c8 with the built sampler.
- ~~n*(Realtime)/n*(Bulk) not below 1, or the store time moving with r.~~ *After review:* the store time at δ = 50 not below the store time at δ = 0.005 at equal r, or the store time moving with r at a fixed δ.
- An asymmetric two-leg cell (c8a/c8b) where the ½ coupling misses the knee.
- **Already predicted:** c1s at ≈ 0.80 of control. If 66c reads ≥ 0.95 at W 384 the cost claim is wrong; if it reads ≈ 0.80, form (b) is wrong for receiver-bound cells as it stands.

### 7. Cost and order

- Step 1 docs-only. Step 2 host cargo (sim job). Step 3 VM, ≈ 1 h 45 min, no build. Steps 6–7 engine change and VM battery.
- Waits on: F07 (the allowance), the sampler and floor estimator (E13, E14's successors), `place-per-leg-impl`. Under fate S it does **not** wait on E04, and on E03 only through the anchor m̃, which `sampler-design.md` removes.
- Order against the hand-off gate: see the hazard above.
- F02, F04 and M01 wait on it.

### After review (2026-12-01)

**R1. The diagnosis, restated (items 1 and 2a).** "The form is wrong" was too broad. The rate × time × (1 + q) shape is not what fails; the holding-time statistic is. The shipped shape on the source rate, by time input (`ask_by_time.out`, *post hoc* arithmetic, Bulk):

| time input per leg | c2 ask / knee | c3 | c8 |
|---|---|---|---|
| true minimum, 2(D − J) | 0.25 | 0.58 | 0.31 |
| measured floor F̂ (§60, §61) | 0.54 | 0.75 | 0.50 |
| nominal, 2D | 0.62 | 0.77 | 0.56 |
| top of the jitter range, 2(D + J) | 1.00 | 0.97 | 0.80 |

- My 0.62 and 0.56 are the "nominal" row only. On the floor the engine could actually measure it is 0.54 and 0.50.
- At c2 and c3 the gap is jitter under a link that keeps order: at load the pipe sits at the top of the zero-load loop. It is not a missing hole term (holes are 5–6 of 168 slots at c2).
- c8's remaining 0.20 is where the time law's coupled floor would act (the fast leg queues toward the slow leg). Not shown here.
- The same reading in time: (1 + q)·2(D + J) at Bulk is 17.60 ms at c2 and 55.00 ms at c3, against measured knee medians of 17.31 and 55.65 ms.
- Limits: two single-leg cells, post hoc, and "top" is netem truth; no engine statistic reads it. That q(Bulk) = 0.10 lands on the 0.95 knee may be a coincidence of two cells.
- What stands from the original: a minimum-type RTprop gives T* < T₀, so the law contracts when fed its own delivery (g 0.5–0.6 at c2); the (1 + r) unit; both inputs dishonest; fixing E03/E04 to honest *minima* still collapses the law.
- What changes: the row's "needs its hole/dwell term" is not the main gap at c2, and a rate × time law fed a top-of-loop time is a fourth candidate beside the fates. It would still need an honest rate (E04), which the time form avoids: there it reads T* = (1 + q(δ))·T_top (F07, after review).

**R2. The anchors are provisional (item 2b, step 7).** 188–203, 508–514, ≈ 398 and ≤ 192 are where decision 8's allowance at g = 1 lands. F07 says that allowance does not stand, so they are one withdrawn candidate's landing, not the law's anchors. The absolute tests use the measured maps instead: c2 knee 168 and flat to 192–256; c8 knee 340 total and flat region 512–1 280 total (`store-law-state.md` §7.2).

**R3. The tests, redone (item 5).**

| test | asserts | state |
|---|---|---|
| 1. `store_cap_is_not_a_constant_at_load` | the share of `[DIAG]` ticks at t ≥ 15 s whose store window equals the ceiling is < 0.5; the same for the floor | **not yet shown red on engine code.** On the VM the pin appears at t ≈ 10.3 s (Copa's 10 s window turning over), so the sim needs ≈ 20 s virtual at load: a 100 MB object at 40 Mbit/s, 2.5× the largest sim cell (40 MB), wall time unmeasured, and the child aborts at 60 s wall. My "40 s" was 200 MB. If it does not fit, a link-rate knob in `sim_support` comes first (a tools change) |
| 2. `store_time_follows_delta_at_fixed_r` (replaces `store_follows_delta`) | store time n̄/λ_src at δ = 50 is below store time at δ = 0.005, with r equal in both runs. Zero-loss cell, both at ρ = 1 with `RWM_DELTA` as a number; witness: repair slots sent = 0 and λ_src equal within 1 % in both, else the pair is void | red today as the pin (2 048/λ in both). The original asserted on the cap, which falls off Bulk under any time law because repair lowers λ_src (Auto/Bulk 0.83 at c2, 0.78 at c8), so a law with no δ term passed it |
| 3. `store_time_is_invariant_in_r_at_fixed_delta` (replaces `store_time_is_invariant_in_r`) | at one δ (Auto, as a number), two tail targets (`--target-tail-loss`) that put the repair share ≥ 0.10 apart; store time equal within 5 %. Witness: the two shares | red today only as the pin restated (a fixed 2 048 over a falling λ_src), so it is no independent evidence now. Its use is after the fix: it catches a law that reads a wire-unit rate. The original compared Bulk with Auto, so it would have failed a correct law with a real g(δ) (the review puts r68's form at −16 % in time). Needs the tail target passed through the sim harness |
| 4. `store_lands_between_knee_and_flat_edge` | Bulk crossing in [168, 256] at c2 and [340, 1 280] total at c8 | **not an engine test today:** main has no `[SLAW]` sampler. Two honest seats: Python on the stored rows (`s60replay.py`, a model check, exists), and a pure-function test of the law fed a fixture of window statistics cut from stored `[SLAW]` rows of the gauge binary (exists only once the law function is written) |
| 5. `two_starts_one_point` (replaces `store_ask_is_in_source_units`) | a low start (boot) and a high start (held at the ceiling for 15 s, then released) end within ±10 % of each other on LATE ticks, and both pass test 1 | not red today on its own: both starts end at the ceiling. It guards the new law against §43's c2 BISTABLE (≥ 2 start-high rows did not return, with an oracle rate). Needs a start-high seam; the oracle arm's hold is archived |

- **Why test 5 of the original is dropped.** Its reason was wrong: from Bulk to Auto the logged ask moves ×1.34 at c2 and ×2.85 at c8, which is `rtp` and `btlbw` drifting and q going 1.10 → 1.067, not the unit. And after any fate the law reads no rate, so the test is green by construction. The unit stays a formula finding (item 2a), with no test.
- **So nothing in this list is red-then-green on engine code today.** The evidence that the law is pinned is the VM rows. Step 2's first job is to show test 1 red in the sim; until then the list is a design.

**R4. M1's bands (step 3).** The IQR band is the g_R band divided through: (need₅₀ − 0.05·F̂₅₀)/[1.06, 0.84] = 2.76–3.48 ms (c2) and 4.23–5.34 ms (c3). One prediction per cell, not two.

---

## F07: the store-law allowance

### 1. Triage

- **Root inputs:** E13 (ℓ̂, load-dependent) in the row's formula. Decision 8 already replaced ℓ̂ by F̂, so the live defect is the allowance's form, not ℓ̂.
- **Covered by:** `store-law-r68.md` §1 (SHORT 1.69 ms at c2), `knee-margin-rederive.md` (the label depends on the statistic), `count-rule.md`, `sampler-design.md` (median + IQR proposed, conditional on M1), `m1-plan.md` (the measurement). How far: three forms tried, none stands; the next step is registered and has not run.
- **Three knobs:** not replaced. If δ moves to the intake (Q-S4), the δ parts (q·F̂, g(δ)) drop out and a δ-free knee margin remains. That margin still needs this derivation.
- **ADR-0084:** not a site.

### 2. Sentence and formula

No allowance stands, so there is no "the formula". The three on record:

```text
   row's form (R6.2/R6.7):     A  =  σ + q(δ)·ℓ̂                      σ = P90 − P50 of the last 256 echoes
   decision 8:                 A  =  g(δ)·S_F + q(δ)·F̂ ,  g(Bulk) = 1   S_F = floor windows' median − minimum
   sampler-design (b):         A  =  g(δ)·IQR_F + q(δ)·F̂₅₀            on a window-median law
```

Sentence each must implement: "the target loop sits at the smallest standing queue that keeps the bottleneck busy, plus a δ-priced share of the floor".

Shape check:
- Row's form: σ *falls* with load (2.50 → 1.78 ms at c2) while the need rises with utilisation. No term has the sentence's shape. Supplies 2.34 ms against a need of 4.05 ms.
- Decision 8: need₃/need₂ is [0.85, 1.10] on the engine's own windows, while S_F's ratio is 1.88–1.91. Fails in shape at c3 (ρ 0.46 against 0.80).
- The median form: the median's rise over S_F is 0.711 (c2) and 0.713 / 0.750 (c3). Shape-free on two cells, chosen post hoc, untested.
- Units ms in all three; monotone in δ through q and g; no N, no ρ. At N = 1 nothing changes; at N = 2 the allowance is per leg and enters the weighted mean.

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| σ | measured (`qsp_us`); the quantile pair was adopted because it existed, **not derived** |
| ℓ̂ | measured, **dishonest** (E13) |
| S_F | measured on floor windows; **count-dependent** (the minimum is never count-free) |
| IQR_F | **not logged anywhere**; M1 measures it |
| g(δ) | **none.** g(Bulk) = 1 is an owner declaration; the Realtime end is unmeasured |
| q(δ) | cited, RFC 8289 §3.2 |
| F̂, F̂₅₀ | measured on near-empty pools in §60/§61 only; no engine estimator |

### 4. Status: PLAN

1. **VM: M1**, exactly as `m1-plan.md` §A (8 rows + smoke, Bulk, one replicate, `e410d640`, ≈ 1 h). Prediction as registered: g_R = (need₅₀ − 0.05·F̂₅₀)/IQR_F ∈ [0.84, 1.06] at c2 and c3, with need₅₀ / F̂₅₀ frozen at 3.61 / 13.70 (c2) and 6.92 / 48.73 (c3).
2. **Two reported-only readings from the same dump rows** (no extra VM time). Written now, from the toy's floor arms (`toy_checks.out` §1) widened by the engine's own spread (c2's measured floor p90 − p50 is 2.51 ms against 2.01 in the toy):
   - Zero-load top, P99 − P50 of the raw echo samples: 2.9–3.9 ms on D16 (c2; toy 2.89) and 6.0–7.6 ms on D12 (c3; toy 6.0–6.6). need₅₀ (3.61, 6.92) lies inside both.
   - The toy's own IQR at zero load is 2.55 ms (c2) and 5.05–5.30 ms (c3). M1's registered bands are 2.77–3.49 and 4.22–5.33, so the toy sits just under c2's band and inside c3's. *(After review: "just under" means g_R = 1.15 at c2, outside M1's band.)*
3. **Toy cell (tools/toy, Python, host): the closed network of `closed_loop_knee.py`, extended** with the measured batching (≈ 6 datagrams per skb, ≈ 4.4 datagrams per ack packet, `kmr.out` lines 70–71), Gilbert-Elliott loss with hole residence, and the two engine timers (1 ms wake, 2 ms gap-report floor). Cells c2, c3 (J = 5), c3 (J = 0). Prediction: W₉₅ within ±5 % of 168.0 (c2) and 108.7 (c3), and r68 §1.2's c2 table (tmin, p50 by W) within 1 ms. If it passes, the allowance can be read off a model with no fitted constant; if it fails by more than 10 % the mechanism below is wrong.
4. **Owner (after M1):** the statistic and S together (sampler-design O1), and g's Realtime end.

**The toy, as run here (*post hoc*, `closed_loop_knee.out`).** n slots circulate through netem as the paper states it (tᵢ = max(tᵢ₋₁, aᵢ + dᵢ) + b/R, both directions); a slot is re-sent when its ack returns. No engine quantum, no fitted number.

| | c2 (100 Mbit, 5 ± 3 ms) | c3 (20 Mbit, 20 ± 5 ms) |
|---|---|---|
| toy saturation store, L·2(D + J) | 158 | 99 |
| toy W₉₅ | 145–151 | 92–93 |
| measured W₉₅ (§60, §61) | 168.0 | 108.7 |
| measured − toy | ~~+17 to +23 slots (1.7–2.3 ms)~~ | ~~+16 to +17 slots (8.0–8.5 ms)~~ *(after review: unit mismatch, see below)* |
| toy zero-load median loop (n = 16) | 13.0 ms | 44.2 ms |
| measured floor median | 13.70 ms | 48.73 ms |

What it shows:
- **The knee is close to the pipe at the top of the jitter range.** netem keeps order, so at load every packet waits behind the largest recent delay draw. The toy saturates at n ≈ L·2(D + J) with no standing queue.
- The gap to the measured knee is about equal **in slots** at the two cells (~~≈ 17–23 against ≈ 16–17~~; after review 22–28 against 19–20) and 4× apart in ms. Slot-constant causes exist and are measured: holes (recovery rate × hole lifetime ≈ 5–6 slots at both cells) and batching (≈ 6 datagrams per skb, ≈ 4.4 per ack packet, `kmr.out` lines 68–71).
- Qualitatively it has r68 §1.2's FIFO effect (the low end of the loop distribution rises with load and the spread narrows) with no queue in it.

What it does not reproduce (c2, toy against measured):
- The minimum's rise from the floor arm to the knee: 6.3 ms against 3.65–4.05. In the rows the minimum and the median rise about equally (3.65 and 3.1 ms); in the toy the minimum rises 2.5× the median.
- p50 − minimum at the knee: 2.4 ms against 4.45.
- The floor arm's window minimum: 6.8 ms against 8.68.
- The knee window minimum sitting ≈ 1.0 ms below the floor median; in the toy they are equal. The toy has no post-loss drain and no engine timer.

So the toy supports one claim only, on two cells and post hoc: where the knee is in slots. It is not evidence for any statistic.

What it suggests, as a hypothesis: the allowance's sentence is "the top of the zero-load loop distribution, plus holes and one batch", not "floor plus a fraction of a spread". S_F, IQR and σ would then be proxies for the distance from a low statistic to that top, which would explain why each fits one cell.

**A reading on g(δ) from the map (*post hoc*, r68 §1.2's six c2 rows; `toy_checks.out` §3).** Below the knee, delay is almost flat while goodput is linear in the store: W 48 reads u 0.32, p50 14.59 ms; W 160 reads u 0.93, p50 16.81 ms. Copa's utility ln(rate) − δ·ln(delay), maximised over the six rows, picks W 256 at Bulk (δ 0.005), W 176 at Auto (0.5) and W 16, the grid's lower edge, at Realtime (50). The break-even prices between neighbouring rows are 0.035 (192 ↔ 256), 0.29, 0.73 and 7.5 (48 ↔ 160). So a utility reading puts Bulk and Auto one or two grid steps above the knee and sends Realtime to the bottom of any map. This is one way to derive g(δ) instead of declaring it; it is not a law here, and status §29 found the online version of it too noisy.

### 5. How to verify correctness

- **Red today:** `allowance_reaches_the_knee` on the stored §60 c2 rows (replay): the R = 1 crossing is ≥ W₉₅ = 168 at Bulk. The row's form crosses below W 160 on 6 of 6 replicates at every δ. `store-law/test_caplog_replay.py` is the existing Python seat; the engine form needs the Rust port.
- **Out of sample, same test on §61's c3 rows:** crossing within [W₉₅, W₉₅ + 10 %] (108.7–120). Decision 8 over-allocates there by 2–10 ms.
- **Absolute anchors:** A(Realtime) + F̂₅₀ equals the knee median within the registered band: 17.31 ms at c2 (13.70 + 3.61) and 55.65 ms at c3.
- **±2 % through each preset** on A(δ), and monotone in δ, once the form is fixed. Paired with an authority test: A(Bulk) − A(Realtime) is at least one slot at c2 (today δ's whole authority is 0.28 ms, about 5 slots, against a 31-slot shortfall).
- **Bind gauge:** the allowance has no clamp of its own. The window bound gets `wbind=`.
- **Execution witness:** `[SLAW]` lines with nk > 0; on M1, dump coverage ≥ 0.95 and no `[RTTDUMP-CAP]`.

### 6. Falsifier

- g_R outside [0.84, 1.06] at either cell: the IQR form is not shape-free.
- The median drifting more than 0.3 ms with the sample count on D12: the median law is not count-free.
- For the toy's hypothesis: the extended toy missing W₉₅ by more than 10 % at either cell, or P99 − P50 at zero load not scaling with need₅₀ across c2 and c3.

### 7. Cost and order

VM ≈ 1 h (M1), no build; the toy is host Python. Waits on Ceph clearance and the plan-66 harness. Ships with F01 and E13. It is the critical-path item for F01 under fate S.

### After review (2026-12-01)

- **Units.** The toy's slots are wire datagrams; W₉₅ is in source seqs. Divided by 1.032 (wire per source at Bulk), the toy's c2 knee is 140–146 and the gap to 168.0 is 22–28 slots (2.3–2.9 ms). At c3, if the same factor holds there (not checked), the toy reads 88–90 and the gap is 19–20 slots (9.7–10.6 ms). Still about equal in slots and 4× apart in ms.
- **Fine grid** (`finegrid.out`, the reviewer's script rerun): toy W₉₅ in wire datagrams is 144.4–146.7 at c2, 91.2–92.6 at c3 and 75.8 at c3 with J = 0. My coarse-grid 145–151 and 92–93 stand; the J = 0 value I had seen on the coarse grid (88) was an interpolation artefact and was not cited.
- **The toy against M1's registered reading.** With the toy's own zero-load IQR, g_R = (need₅₀ − 0.05·F̂₅₀)/IQR is **1.15 at c2** (IQR 2.55 ms), outside [0.84, 1.06], and 0.85–0.89 at c3 (IQR 5.30–5.05 ms), inside. So the toy does not support M1's band at c2. M1 passes there only if the engine's own spread widens the IQR from 2.55 to at least 2.76 ms. The measured floor is wider than the toy's (p90 − p50 2.51 against 2.01 ms), so I do not predict a fail; I only say the toy is no evidence for a pass.
- **M1's IQR bands and its g_R band are one prediction per cell** (F01, R4). Items 1 and 2 above listed them as if they were separate.
- **The hypothesis in formula form** (from F01 R1; *post hoc*, two cells, netem truth for the top):

  ```text
     T*(δ)  =  (1 + q(δ)) · T_top ,        i.e.   A(δ)  =  (T_top − F̂)  +  q(δ)·T_top
  ```

  T_top is the top of the zero-load loop, 2(D + J) on netem. At Bulk it reads 17.60 ms (c2) and 55.00 ms (c3) against knee medians 17.31 and 55.65 ms; at Realtime 16.80 and 52.50 ms, which is 0.5 and 3.2 ms under the knee median. No engine statistic for T_top exists. The P99 reading added to M1 (item 4, step 2) is its first check; the toy's zero-load P99 is 15.90 ms (c2) and 50.1–50.2 ms (c3).

---

## F02: store gate scope (`tx_paused` and `plain_dyn_cap` require `reliable`)

### 1. Triage

- **Root input:** none. It is a bit derived from ρ that selects whether any outstanding bound exists.
- **Covered by:** paper §6.1 "The source bound at every ρ" and A.5; ADR-0084 decision 3 and Amendment 1 group A; `adr84-engine-brief.md` §1 (A4 intake pause, A5 the burst loop's copy, A6 the cap's scope); `rho-step-sites.md`. Complete as a derivation.
- **Three knobs:** replaces ρ by the lifetime T here. The pause applies at every T (rev 4 §3.3, §11.4); at finite T verdicts also bound the store by rate·(T − ô). The `− |V|` exclusion of `three-knobs.md` §2.8 was withdrawn (Q6 "no"), so the formula below is unchanged by it.
- **ADR-0084: frozen.** Derive and plan only.

### 2. Sentence and formula

"The sender stops reading source while the seqs it has sent and the receiver's frontier has not yet passed, net of SACK-released ones, reach the pooled cap."

```text
   pause  ⇔  O ≥ cap  ∨  cwnd_full ,        O  =  (H + 1 − F) − |released|
```

Shape check:
- Units: counts of source seqs on both sides.
- Order in N: O has none; cap is order 1 (F01).
- No ρ and no δ in the expression (δ only through the cap's q). One expression at every ρ.
- Monotone: the pause set grows with O and shrinks with cap.
- At the anchors: at ρ = 1 on the plain seat the store holds exactly [F, H], so O = `store_len` (today's gate). At ρ < 1 `released` = ∅ until site C2 is rewritten, so O over-counts received seqs above the frontier: the safe side.
- **Residual step at ρ = 1, through the input:** ΔO = |released| ∈ [0, received_above]. Recorded debt (C2, ledger G02), bounded by ADR-0084's T7.
- Agrees with the sentence.

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| H | sender state (highest seq sent) |
| F | measured: the newest `next_expected` on the wire |
| released | paper §6.3's count (F06, OK) |
| cap | F01. **Pinned**, so at ρ < 1 too the bound acts as the constant N·2048 until F01 lands |
| cwnd_full | per-path gate, unarmed by default |

### 4. Status: DERIVED (build frozen)

The formula and its derivation are in the paper. Not built; ADR-0084's build is frozen by the owner. Two things the derivation does not close:
- **No shedding law at ρ < 1.** Under overload the pause delays the source ("ρ over δ"). `sender-queue-law.md` Q-S11 keeps promotion at ρ < 1 blocked on the three-knob lifetime T.
- **A premise to check (inferred, not shown).** The paper says the bound "cannot deadlock on a lost seq" because hold expiry advances the frontier. On main a lost tail at ρ < 1 strands the frontier (`sim_lost_tail`, known defect `rec-evict-blocker-unresolved`), but there the source has already finished, so it does not show O filling. The case that would: a blackout longer than cap/λ at ρ < 1 with the bound on (the `sim_shed_reach` shape). If the frontier can stall there, the pause holds the source for as long as it does. ADR-0084's verdict floor (brief steps 6–8) is what guarantees it cannot, so the bound and the floor belong in one build. *(After review: the bound is step 5, three commits before the floor at step 8; see below.)*

### 5. How to verify correctness

- ~~**Red today:** engine sim, Realtime (ρ < 1), offered load ≈ 5× the link. Assert max over ticks of O ≤ cap + one burst (64). Today nothing bounds O (node text: "no source-rate bound on the evicting seat").~~ *(After review: already registered, and tighter, as T7a and T7b.)*
- **Absolute at ρ = 1:** per tick, O = `store_len` (the pin the paper owes). *(After review: the exact form may go red benignly; see below.)*
- **Continuity:** the pause law at ρ = 0.98 and ρ = 1.0 is the same expression; the measured step is ≤ received_above (T7). A source pin that neither site reads `reliable`, a ρ value or `rho1_debt` (`tests/rho_deny_list.rs` then drops rows A4–A6).
- **N = 1 and N = 2:** ceilings 2 048 and 4 096; O counts the same.
- **Bind gauge:** `[SUMCAP] pin=` reported at ρ < 1; the paused share of ticks at ρ < 1.
- **Execution witness:** paused ticks > 0 in the overload cell at ρ < 1, and the frontier still advancing (O drains by hold expiry).

### 6. Falsifier

With the bound on at ρ < 1: O exceeds ~~cap + burst~~ cap + 1; or, in the blackout case above, the frontier stalls and the source does not resume within one hold after the blackout ends; or the ρ = 1 trace changes.

### 7. Cost and order

Engine change, inside the ADR-0084 build (frozen). Waits on F01 only for the cap's value, not for the form; on the verdict floor (same build; after review: the bound is step 5 and the floor step 8, so not the same commit); on the three-knob T for shedding.

### After review (2026-12-01)

- **The bound's tests are already registered** (`adr84-engine-brief.md` §4, steps 1 and 5), and they are tighter than mine:
  - T7a `intake_bounded_at_rho_below_1`: the pause executes (paused share on the `O ≥ B` disjunct > 0, read first), then `O_hwm ≤ cap_at_hwm + 1`. Red on the base: `O_hwm` 12 146 against a cap of 1 024.
  - T7b `overload_breach_is_printed`: unpaced source at ρ = 0.99, `O ≤ B + 1` at every DIAG tick.
  - T7c `sack_release_step_is_bounded`: `released ≡ 0` at ρ = 0.99, `released ≤ received_above` at ρ = 1.
  - My "cap + one burst (64)" is withdrawn; the burst loop's copy of the pause (A5) checks per symbol.
- **Step order.** The brief puts the bound at step 5, the store at step 6, the verdict rule at step 7 and the floor at step 8, one commit each, every commit green. So the bound exists for three commits without the floor. T7a cannot see a stall there: its tail is 347 seqs against a cap of 1 024, so the pause never has to hold through the strand.
- **One test to register with step 5, red first:** `blackout_does_not_hold_the_source` (matched cell, ρ < 1). A blackout longer than (cap − O₀)/λ, so the pause must engage (witness: paused share > 0 inside the blackout). Assert O ≤ cap + 1 throughout, and that the frontier passes the blackout's seqs and the source resumes within T1's bound (T_sweep_max, owd_max and H_max terms) after the blackout ends.
  - Red on the base through the frontier clause, as T1 is.
  - If it is still red at step 5 and green from step 8, the premise of item 4 holds and the bound must not be released between those commits.
  - If it is green at step 5, the premise is wrong and the paper's "cannot deadlock" stands as written.
- **The ρ = 1 pin.** `O == store_len` exactly at every tick may fail for a harmless reason: the store is pruned only as a prefix, so acked seqs below F can sit in it between prunes (|S ∩ [0, F)| is small, not zero). Either show it is zero at the sampling point, or assert |O − store_len| ≤ |S ∩ [0, F)|.

---

## F03: emission burst bound (Law 0, 64)

### 1. Triage

- **Root input:** none today (a constant). The derived form reads RTprop_min, so it waits on E03.
- **Covered by:** `burst-bound.md` in full: the CPU model, the hold, form T, the registered sweep, tests, paper and ledger text. Complete as a plan.
- **Three knobs:** not replaced.
- **ADR-0084:** the scope bit (`emit_batch_on` requires `reliable`, site C5, ledger S09) is frozen. The bound itself is not a site.

### 2. Sentence and formula

Benefit: "each wake costs a fixed amount, a burst of b symbols pays it once". Cost: "while a burst runs the loop reads no ack".

```text
   cpu(b)   =  c_s + c_w / b                                     [s per symbol]
   shipped:    b ≤ 64
   form T:     a burst ends at elapsed ≥ τ_b(δ) = q(δ) · RTprop_min     (floor: the wake's own symbol; backstop 512)
```

Shape check:
- Units: τ_b in seconds against elapsed seconds. Agrees.
- Order in N: a minimum over paths, order 0. The burst block reads no path count (pinned).
- Monotone: increasing in RTprop, ~~decreasing~~ non-increasing in δ *(after review)*. No ρ.
- At the anchors (RTprop 2 ms): 100.0 / 133.3 / 200.0 µs at Realtime / Auto / Bulk. In symbols at c1s 17–22 / 22–29 / 33–43.
- The shipped 64 against the sentence: CPU side past the knee (0.2–0.8 % overhead left); hold side 0.40–0.60 ms at c1 against 0.22–0.27 ms allowed.
- **One point the doc does not flag:** q(δ) is cited for the standing queue at the bottleneck. Using the same q for the sender's hold is a declared re-use, not a citation. If the store grants q·RTprop of queue and the burst another q·RTprop of hold (mean ack wait τ_b/2), the dial's allowance is spent about 1.5 times.

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| 64 | **none** ("≈ 64 KB") |
| c_s, c_w | measured: status §8's two arms, an exact two-point fit per cell (no residual to check) |
| q(δ) | cited for queue; **declared** for the hold |
| RTprop_min | measured, **no honest estimator** (E03) |
| 512 | declared backstop |
| `cc_pace` depth clamp(src_rate·4 ms, 8, 64) | **none**, and no ledger row (proposed F08) |

### 4. Status: PLAN

The sweep of `burst-bound.md` §6, unchanged: c1s-400 and c1d-400, Bulk, b ∈ {4, 16, 32, 128} at n = 16 and b = 64 as two arms of n = 8; Auto b ∈ {16, 64} at c1s reported only. ≈ 176 rows, ≈ 3.9 h, no build.

Predictions (registered text): b = 4 raises client CPU per datagram by +8.1 % (c1s) and +12.3 % (c1d); b ∈ {16, 32, 128} within tolerance of 64; so K-CLOSE, 64 recorded as a declared constant in a flat region [16, 128].

**One addition.** The cap's bind fraction follows the store pool: 0.05 at pool 192, 0.77 at 2 048 (c1s, `anchor-diag`). F01's fix puts c1s near W 400, where the cap ends a third of the bursts. So the sweep at the shipped pool measures a regime F01 removes. Add a reported-only pair at `RWM_STORE_PATH_POOL=384`, b ∈ {16, 64}, c1s. Prediction: `cap:` 0.25–0.40 at b = 64 (`eb_end.out`: 0.331 at S384, depth 42) and no CPU difference between the two.

### 5. How to verify correctness

- **K (the constant):** no red test exists for a declared constant; the sweep's MODEL rule is its positive control.
- **Form T, red today** (the function does not exist): `burst_hold_us(δ, rtprop_min)` returns 100.0 / 133.3 / 200.0 µs at the presets for 2 ms; ±2 % nudges move it ~~≤ 0.4 %~~ ≤ 0.20 % *(after review)*; equal at N = 1 and at N = 2 with equal legs, and taken from the 2 ms leg at legs of 2 and 10 ms; τ_b = 0 gives depth 1, bit-identical to `RWM_EMIT_BATCH=0`.
- **Bind gauges:** `eb_end cap:` exists. Owed: `time:`, `gate:` (gate-ended bursts are filed as `drained` today, 0.98–0.995 on 68t), `eb_floor`, `eb_tau_us`.
- **Execution witness:** `[GATES]` echoes the row's `RWM_EMIT_BURST`; realised `eb_depth` ≤ b; `cap:` ≥ 0.9 at b ∈ {4, 16}.
- K-CLOSE reads CPU and goodput on Bulk only. It does not test the hold; any engine change to the burst still needs an off-Bulk guard.

### 6. Falsifier

b = 4 outside +4 … +12 % (c1s) or +6 … +18 % (c1d): the cpu(b) model is wrong and every number above is void. b = 128 better than 64 beyond tolerance: 64 is not in a flat region.

### 7. Cost and order

VM ≈ 3.9 h, no build, waits on nothing. Form T is an engine change and waits on E03, on S09/C5 (ADR-0084, frozen) and on the hand-off gate's step 2.

### After review (2026-12-01)

- **The nudge bound is ≤ 0.20 %.** That is the largest move `fit.py` §4 finds (Auto ±0.15 %, Bulk's upper nudge −0.20 %, Realtime's lower nudge +0.10 %). 0.4 % was the doc's test tolerance, not the bound.
- **No strict-monotone assertion at Bulk or Realtime.** b(δ) is clamped at both, so one nudge at each preset moves τ_b by exactly 0. τ_b is strictly decreasing only on δ ∈ (0.005, 50); the test asserts non-increasing everywhere and strict at Auto.

---

## F04: store-cap control and off arms

### 1. Triage

- **Root inputs:** as F01. The arms are experiment gates.
- **Covered by:** paper §6.2 (control), §6.1 "The count multiplier" (the quadratic arm), §10 (three-term, refuted).
- **Three knobs:** not replaced. **ADR-0084:** `three_term_on` and `percap_track` follow A6's scope change (frozen); the three-term arm reads `contract_rho` in a term linear in ρ, so it is not a mode switch.

### 2. Sentence and formula

There is no sentence to implement; each is a retired predecessor kept for A/B:

```text
   RWM_STORE_PATHS=0:   clamp( ⌈2.0·Σ bw·RTprop⌉ , 10 , 1024 ) ,  boot 128
   RWM_DELTA_CAP=0:     gain 2.0 in place of 1 + q(δ)
   RWM_SUM_CAP=0:       gain · N · Σ   (N²·a at symmetric legs, under a linear ceiling)
   RWM_THREE_TERM:      Σ rate·K·RTprop + Σ rate·stall(δ, ρ) + 2·rate_fast·skew ,  clamped to the store maximum
```

Shape: the quadratic arm is order 2 in N against a sentence of order 1 (a documented defect, pinned by a test). The control's 1024 bound in every post-warm-up c1s window while it shipped.

### 3. Provenance per symbol

gain 2.0: none. 1024: none. boot 128: none. The three-term's K, stall and skew: derived in their own doc comments; the arm is refuted (§10).

### 4. Status: PLAN (deletion; no derivation owed)

- Delete with F01's fix: the `RWM_STORE_PATHS=0` chain, `RWM_SUM_CAP=0`, `RWM_DELTA_CAP=0`, `RWM_THREE_TERM` with its K tracker, and ~~the constants 2.0 and 1024 where nothing else reads them~~ the gain 2.0 *(after review: 1024 cannot go yet)*.
- **Keep one control: `RWM_STORE=<n>`** (a static total, law off). `RWM_STORE_PATH_POOL` is not a control once F01 lands: it is the law's ceiling and binds only while the ask exceeds it, which is why it worked as a static cap in every session since §54b. It stays as the declared resource bound.
  - To check before relying on it: with `RWM_STORE` set, `plain_dyn_cap` is false, so `[SUMCAP]` prints nothing and `three_term_on` / `percap_track` are off; the witness is the `[GATES]` echo and store_len ≤ n.
- Delete **after** F01's battery, because MAIN (pinned) is that battery's comparison arm.
- **Unowned seat found while reading `refresh_store_cap`:** the Copa-feed seat (Σ cwnd in place of Σ anchor). ~~and the two fall-through branches (`gain·bdp` clamped to `store_max`, and the boot cap). No ledger row names them. `RWM_STORE_GAIN` and 1024 are also read where `plain_dyn_cap` is false (generation coding, an explicit `RWM_STORE`).~~ *(After review: see below.)*

### 5. How to verify correctness

- **Red today:** a source deny test that `gates.rs` reads none of the four env names (they are read today).
- Default-path decision pins and loopbacks unchanged; the `[GATES]` echo test and the harness updated in the same change. About 20 files under `tools/l1` name these gates (plans 60–62 and their tests, the batteries, the scrub lists); M1's witness 2 asserts `RWM_THREE_TERM` off.
- The release binary changes: `binid: expected-change`.
- No δ, ρ or N test is owed for deleted code; the pin `path_scaled_store_cap_value_is_quadratic_in_n_the_documented_defect` goes with its arm.

### 6. Falsifier

Not a law. What would stop the deletion: a registered session that still needs one of the arms.

### 7. Cost and order

Small engine change. Waits on F01. *(After review: the 1024 part waits on ADR-0084's A6, frozen.)*

### After review (2026-12-01)

- **`RWM_STORE_GAIN` is read only inside `refresh_store_cap`** (all of it under `plain_dyn_cap`: the Copa-feed seat, the `RWM_STORE_PATHS=0` chain, `RWM_DELTA_CAP=0`) and in one log line. My claim that seats with `plain_dyn_cap` false read it was wrong (paper §11.2's row says the same and is stale there). So the gain goes with the arms.
- **1024 cannot be deleted before ADR-0084's A6.** It is `store_max`, the effective cap wherever `plain_dyn_cap` is false. That includes every ρ < 1 run today (ADR-0084's lost-tail run reads "a cap of 1 024"). Only A6 gives ρ < 1 the pooled cap. So the deletion splits: the four arms and the gain after F01's battery; 1024 after A6.
- **Only the Copa-feed Σ cwnd seat is unowned.** The fall-through chain is the `RWM_STORE_PATHS=0` control itself (this row), and the boot cap is in F01's formula.

---

## F05: generation pipeline depth M*

### 1. Triage

- **Root input:** E03 (RTprop = max over live paths of Copa `min_rtt`). The rate is the ack frontier's advance, which is honest in kind.
- **Covered by:** paper §5.3 and A.4 (one formula line), §5.8, §11.2; the code comment. No derivation doc.
- **Three knobs:** not replaced. **ADR-0084:** A1 touches the generation seat's store fill, not M*.
- **Blocked by an owner decision:** the seat is opt-in with no keep-or-remove decision (status §3.2; node `cod-user-generation-seat`, parked).

### 2. Sentence and formula

"The generations in flight must cover the time from a generation's first emission to its ack: one delivery round plus one deficit-feedback round."

```text
   M*  =  clamp( ⌈ rate_max · 2 · RTprop_max / G ⌉ + 1 ,  2 ,  32 ) ,        store cap  =  min( M*·G , store_max )
```

Shape check:
- Units: (sym/s · s) / (sym/generation) = generations. Agrees.
- Order in N: rate is the aggregate (order 1), RTprop is a maximum (order 0), so order 1 at symmetric legs. At unequal legs it is aggregate × max ≥ Σ rateᵢ·RTpropᵢ, which is right for the sentence because a generation spread over legs is acked on the slowest.
- Monotone in rate and RTprop. No δ and no ρ input.
- ~~**Sentence, paper formula and code do not all agree.** §5.3 says "between the limits δ moves A* and M* smoothly". The paper's formula divides by A*_q, which it never defines.~~
  - ~~If A*_q is the span A* (which carries δ through D), the paper's M* is ≈ 2/b(δ) + 1: it moves with δ and has no rate in it. The code divides by the constant G, so the code is DIVERGENT from the paper.~~
  - ~~If A*_q is the generation width, the formula has no δ (its "2" is D's Bulk cap written as a constant) and the sentence is wrong off Bulk.~~
  - *(After review: A*_q is G. The formula equals the code; only §5.3's sentence is wrong.)*
- At the anchors (`honest_readout.py`, *post hoc* arithmetic; the plain seat's rates, not generation-seat rows): honest inputs give M* = 2 at c2 (unclamped 1.5), 2–3 at c1s, 4 at c8. The law sits on or next to its floor, and the cap M*·G = 768–1 536 symbols is 4–8 BDPs: at these cells **G and the "+1" set the depth, not the rate × delay term**. On the logged `min_rtt` it reads 11 (c2) and 14 (c8 Auto). The ceiling binds only above rate·RTprop = 5 952 symbols.

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| rate_max | measured: the maximum over 4 buckets of 2 s (8 of 500 ms under `RWM_MSTAR_ANCHOR`) of the ack frontier's advance. **The bucket constants have no provenance and are not in the ledger's formula** |
| RTprop_max | measured, **dishonest** (E03) |
| 2 | "delivery plus one feedback round": argued in a code comment and listed as derived in §5.3. The report cadence inside that round is not shown |
| + 1 | structural: the generation being filled |
| G = 384 | declared (`RWM_GEN`) |
| floor 2 | declared (cold start). Equals the law's honest value at c2, so a bind gauge cannot tell them apart there |
| 32 | declared memory backstop (≈ 15 MB) |

### 4. Status: PLAN

1. **Owner:** keep or archive the seat. Nothing below runs before that.
2. If kept, **docs:** fix the §5.3 sentence (M* does not move with δ), name the bucket constants, and say that at BDP < G the depth is G-quantised.
3. If kept, **engine:** a bind gauge on `[GPIPE]` (share of refreshes at 2 and at 32, and the unclamped value).
4. If kept, **VM, one generation cell** (`--window-generation-coding`, c2-100 and c1s-400, static depth M ∈ {2, 3, 4, 8} against the law, n = 6). Prediction: with an honest RTprop the law reads 2 at c2 and 2–3 at c1s on ≥ 90 % of refreshes; goodput is flat across M ≥ 2 at c2.

### 5. How to verify correctness

- **Red today:** a gauge-reachability test that `[GPIPE]` prints floor and ceiling bind fractions (it prints changes only).
- **Absolute, N = 1 and N = 2** (pure function, exists in part as `gen_pipe_depth_covers_bdp_plus_one_deficit_round`): (9 538 /s, 10 ms, 384) → 2; two such legs (19 076 /s) → 2; (98 425 /s, 2 ms) → 3; two such legs → 4.
- **Unclamped apart from the clamp:** rate·2·RTprop/G is degree 1 in rate and in RTprop over ranges no cell reaches.
- No δ or ρ input, so no preset nudge test; a source pin that the function reads neither.
- **Execution witness:** `[GPIPE]` lines present with the seat's `[GATES]` echo.

### 6. Falsifier

On a generation cell, goodput keeps rising for static M above M* + 1, or is unchanged at M below M*.

### 7. Cost and order

Docs-only now. Engine and VM only after the owner's disposition. Waits on E03.

### After review (2026-12-01)

- **A*_q is the generation width G.** The doc comment on `gen_pipe_depth` says M* is the window advance "quantized to generations". So the paper's formula and the code are the same expression, and the row is not DIVERGENT. What is wrong is §5.3's sentence "δ moves A* and M* smoothly": it holds for A* and not for M*, whose "2" is D's Bulk cap written as a constant.
- **A self-feeding loop, as a hypothesis (unverified).** The cap M*·G holds about 2·RTprop of data, so the echo loop is about 2·RTprop + G/rate. The RTprop input is Copa's `min_rtt`, a 10 s minimum of that same loop (E03). Each time the window turns over the anchor could about double (gain ≈ 2) until M* reaches 32. The code comment claims the opposite ("the in-flight cap holds the actual RTT near RTprop"). No generation-seat `[GPIPE]` series was read here. The bind gauge at 32 (item 4, step 3) is its witness: if the hypothesis holds, a store-bound generation cell reads M* = 32 within a few 10 s windows, not the 2–4 that honest inputs give.

---

## Contradictions with the ledger

1. **F01 "PINNED(c8, c1s, c2 at every δ)".** The every-δ evidence is the §51 sweep (152 rows), which has c2 and c8 only. c1s's pin readings (§19: 70 % of windows; §48b: 100 % of lines) are Bulk only.
2. *(After review: with F01 R1, also note that "needs its hole/dwell term" is not the main gap at c2; the main part is jitter under a FIFO link.)* **F01's fix direction is out of date.** `depends_on: [E03, E04]`, "the law needs its hole/dwell term", "b0 offset has no engine source", and node `store-engine-form-impl`'s "reads an engine L̂" all describe the shipped form with better inputs. The derivation on main says the law reads no rate, funds holes implicitly, and convicted the b₀ estimator (E14). Under the time law the real prerequisites are F07, a window sampler and a floor estimator, and the per-leg state.
3. ~~**F01 is not only DISHONEST-INPUT.** With honest inputs the formula asks 0.56–0.62 of the knee (*post hoc*, item 2). The sentence uses RTprop where Little's law needs the echo loop. The knee value (a stale sweep) and boot 128 ("a fit to one cell") have no provenance, which meets the ledger's own UNDERIVED criterion; the row does not carry that tag.~~ **After review:** F01 is not only DISHONEST-INPUT. On an honest *minimum* the formula asks 0.25–0.54 of the knee at c2 (0.62 on the nominal RTT, 1.00 on the top of the jitter range): the sentence names a minimum where the loop at load sits at the top. Boot 128 ("a fit to one cell") meets the ledger's UNDERIVED criterion and the row does not carry the tag. The knee does not: a resource bound stated outside the law counts as provenance, though its value is a stale sweep.
4. **F01's `clamp` field** still gives pin 0.74–0.98 at c8; that is the whole row with the boot ramp. From the first pin it is 0.88–1.00, and 0.97–1.00 on LATE ticks (the evidence field has it).
5. **F02's fix class** says the ADR-0084 change removes the switch. It removes the scope bit; the bound still steps at ρ = 1 through `released` (site C2), which the paper states. Inferred, not shown: the bound is safe at ρ < 1 only together with the verdict floor (F02 item 4).
6. **F03 `depends_on: []`.** True for the sweep (K). The derived form T reads RTprop_min, so it depends on E03. Also the `cc_pace` bucket depth has no row.
7. **F04's formula** omits ~~two seats in the same function: the Copa-feed Σ cwnd base and the fall-through chain to `store_max` and the boot cap~~ one seat in the same function, the Copa-feed Σ cwnd base *(after review: the fall-through chain is F04's own control and the boot cap is in F01's formula)*.
8. **F05:** ~~the paper's "δ moves M* smoothly", its formula (÷ an undefined A*_q) and the code (÷ G) do not all agree; depending on what A*_q is, the row is DIVERGENT or the sentence is wrong.~~ *After review:* the formula equals the code (A*_q = G); the row is not DIVERGENT. Paper §5.3's sentence "δ moves A* and M* smoothly" is wrong for M*. The rate filter's bucket constants are missing from the row.
9. **F07's formula field** still shows σ + q(δ)·ℓ̂. Decision 8 replaced it and §61a refuted decision 8's shape; no form stands.
10. **`loc` drift (base `cbe2be3f`):** `tx_paused` is at `net/mod.rs:2472`; `pooled_store_cap_unclamped` `store_cap.rs:182`; `pool_value_multiplier` `:167`; `three_term_store_cap` `:557`; `store_cap_pool_inputs` `channel_set.rs:113`; `gen_pipe_depth` `net/mod.rs:475`, refresh `:2317–2345`.
11. *(After review.)* **F02's fields are stale against ADR-0084.** `formula`, `paper` and `derivation` describe the hole-residence term of §6.1's "where ρ enters" (stall = (1 − ρ)·D + ρ·17/8·SRTT), while `fix_class` cites the source bound `pause ⇔ O ≥ cap`, which is a different derivation (§6.1 "The source bound at every ρ", A.5). `measured: "no"` although the unbounded state is measured in the sim (`O_hwm` 12 146 against a cap of 1 024). `gauge: "no"` although T7a–T7c are registered in the brief. `loc` has `tx_paused` at `:2393` and `:2473`; it is at `net/mod.rs:2472`.
