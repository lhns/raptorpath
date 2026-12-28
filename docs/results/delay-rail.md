# The delay rail as a function of δ (owner decision (a), 2026-12-23)

Today (paper, "Scoring a change on the goodput/delay trade", form `offbulk-v3`): rails `med g_C/med g_B ≥ f_g = 0.95` and `med d_C/med d_B ≤ f_d = 1.25`, the same at every δ, beside `u = ln g − δ·ln d`. Provenance there: f_g is the owner's Realtime line (2026-12-04); f_d "sits above the 10–12 % delay resolution of a 6 v 6 arm". The owner now wants the delay rail to follow δ: strict at Realtime (50), loose at Bulk (0.005), continuous, no mode switch.

## 0. Two owner calls first

- **Form A leaves Bulk with no effective delay rail** (32 200×): tput-diag Q4 Bulk (ping 79 → 280 ms for goodput ×1.82) becomes a WIN. That is what δ = 0.005 says, but it is not a "guard". Form B (section 2) keeps a finite Bulk rail of 3.15× at the cost of moving Auto's 1.25 to 1.14.
- **At Realtime the verdict is U's, not the rail's**, and on the ring cell it turns on under 1 % of ping (break-even g^(1/δ) = 1.009 at g ×1.58), inside the delay noise band.

## 1. What the rail is for

U prices delay at δ and goodput at 1. A change U accepts can still lose too much of one axis when the price is lopsided: at δ = 0.005 a 1 % goodput gain pays for delay ×7.4; at δ = 50 a 1 % delay cut pays for goodput ×0.61. A rail bounds what one axis may lose whatever the other gains. Under the owner's direction (strict where delay is dear) the delay rail is not a cover for U's Bulk blind spot (that rail would be strict at Bulk); it is a cap on how much **utility** a delay rise may cost, which is small where δ is large.

**The pure-U form fails, so a separate rail needs its own provenance.** The fixed-U contour through 1.25 at Auto, `ln d_max = 0.5·ln 1.25 / δ`, is ΔU = 0 restated at a fixed goodput: it gives d_max = 1.0022 at δ = 50 (far below the 10–12 % resolution; the cap-ring s0 same-binary spread is 113–128 ms at S realtime, so it breaks on noise in every Realtime cell) and 4.9·10⁹ at δ = 0.005 (no rail).

## 2. The rail (recommended form A)

Sentence: **a change may raise delay by what the measurement cannot resolve, plus as much delay as costs, at the price δ, the same utility the goodput rail lets a goodput loss cost.**

```text
   ln d_max(δ)  =  ln f_res  +  ln(1/f_g) / δ          i.e.   δ·ln(d / f_res)  ≤  ln(1/f_g)
   f_res        =  f_d · f_g^(1/δ_A)  =  1.25 · 0.95²  =  1.128
```

| symbol | provenance |
|---|---|
| δ | the declared dial at the stage (`[GATES]` echo); named points 50 / 0.5 / 0.005 |
| f_g = 0.95 | owner's goodput line (paper, accepted 2026-12-09). ln(1/f_g) = 0.0513 is the utility the goodput rail lets the goodput axis cost (goodput's weight in U is 1 at every δ). **Giving delay the same utility budget is a declared choice** (the symmetry of the two rails in U units), not a measurement |
| f_d = 1.25 at δ_A = 0.5 | owner-accepted rail, kept as the Auto anchor |
| f_res = 1.128 | **back-solved** from the two above and the Auto anchor; it is the rail's limit as δ → ∞, the delay resolution below which no rail may sit. 12.8 % is just above the paper's stated 10–12 % resolution of a 6 v 6 arm, not equal to it; with the measured 1.12 instead, d_max(0.5) = 1.24 (the owner's choice which of the two to pin) |

No new constant. Shape: one sum in log space, no clamp, no branch; continuous and strictly decreasing in δ on δ > 0; → f_res as δ → ∞, → ∞ as δ → 0 (a pure-goodput dial has no delay rail). Units: ln d and ln(1/f_g)/δ are both dimensionless logs (δ is a ratio of log prices).

| δ | 50 (Realtime) | 5 | 0.5 (Auto) | 0.05 | 0.005 (Bulk) |
|---|---|---|---|---|---|
| d_max(δ) | **1.129** | 1.140 | **1.25** | 3.15 | **32 200** (no practical rail) |
| today | 1.25 | 1.25 | 1.25 | 1.25 | 1.25 |

**Where the rail decides anything U does not.** The rail breaks while U accepts only if `δ·ln f_res + ln(1/f_g) < δ·Δln d < Δln g`, i.e. only for a goodput gain above ×e^(0.0513 + δ·0.1205): ×432 at Realtime (never), ×1.118 at Auto, and at Bulk only with delay above ×32 000 (never). So under the owner's direction the rail acts around Auto; at Realtime U decides first (a +4 % ping costs 2.0 utility, needing goodput ×7.4), and at Bulk nothing in the scoring bounds delay: δ = 0.005 itself says delay is nearly free. What still bounds delay at Bulk is the engine (the flow stage's T(δ) and its 4 096 bound), not the score. The paper's band class (signs at δ/10, δ, δ·10) also does not catch Bulk: at its top end, 0.05, every Bulk cell below still wins.

**Is a separate rail still needed?** Yes, but only as this one formula: without it the Auto region (where both U terms are comparable and δ is least certain) would accept, e.g., delay ×1.5 for goodput ×1.23. The rail is cheap and keeps the owner's 1.25 there.

**Alternative B (owner's call, if Bulk should keep a finite rail):** evaluate form A at the band's top end, `d_max(δ·k)` with k = 10 (paper's band constant, so still no new constant): 1.129 / 1.140 / 3.15 at Realtime / Auto / Bulk. It moves the Auto rail from 1.25 to 1.14, so it changes an owner-accepted value; not recommended without his word. A free exponent on 1/δ would be a new declared dial with no derivation; not proposed.

## 3. Should the goodput rail follow δ symmetrically?

In utility units it already does: form A states both rails as the same budget, "one axis may cost at most ln(1/f_g) = 0.0513 of U beyond noise". Goodput's weight in U is 1 at every δ, so its rail is δ-independent: `g ≥ 0.95`. A mirror in ratio space (`ln g_min = ln f_g − c·δ`, loose at Realtime, strict at Bulk) would loosen the goodput line at Realtime, against the paper's f_g ("the owner's Realtime line") and the promotion floor "Realtime goodput ≥ 0.95". Recommendation: keep f_g = 0.95 at every δ; a δ-dependent goodput rail is the owner's call.

## 4. What it would have decided

Delay = ping p50 (the registered rows' statistic; the paper's d is the in-order delay row mean, owner item 11). Means of n = 2, no paired test, so these are classes by the point values; "rail" is goodput and delay together.

| source, cell (vs main) | g × | d × | ΔU at δ | old rail 1.25 | new rail d_max(δ) | verdict old → new |
|---|---|---|---|---|---|---|
| ring-rl Auto RR (ring 4096 + rate) | 1.057 | 1.012 | +0.050 | ok | ok (1.25) | WIN (in noise) → same |
| ring-rl Auto CRR | 1.061 | 0.979 | +0.070 | ok | ok | WIN → same |
| ring-rl Bulk RR | 1.691 | 1.320 | +0.524 | **broken** | ok (32 200) | TRADE → **WIN** (+ at δ/10 and δ·10: DOMINATES on the band) |
| ring-rl Bulk CRR | 1.601 | 1.320 | +0.469 | **broken** | ok | TRADE → **WIN** |
| ring-rl Realtime RR | 1.581 | 1.041 | −1.550 | ok | ok (1.129) | LOSES at δ = 50 (δ* = 11.4; + at δ/10) → same: U decides, not the rail |
| ring-rl Realtime CRR | 1.553 | 1.026 | −0.854 | ok | ok | same |
| cap-ring H Auto CR (no rate) | 1.146 | 1.549 | −0.083 | broken | broken | TRADE → same |
| cap-ring H Bulk CR | 2.122 | 2.175 | +0.749 | broken | ok | TRADE → WIN |
| cap-ring H Realtime CR | 2.468 | 1.246 | −10.1 | ok (on the line) | **broken** | loses → loses + rail |
| cap-ring S (20+10) CR, all presets | 1.03–1.14 | 0.43–0.69 | + | ok | ok | WIN → same |
| tput-diag Q4 Bulk (ring alone) | 1.824 | 3.544 | +0.595 | broken | ok | TRADE → WIN |
| tput-diag Q4 Auto / Realtime | 0.99 / 2.40 | 3.51 / 1.65 | −0.64 / −24.2 | broken | broken | same |
| tput-diag QA (20+10) Realtime | 1.047 | 1.870 | −31.3 | broken | broken | same |
| tput-diag QA Auto / Bulk | 1.07 / 1.12 | 0.77 / 1.17 | +0.20 / +0.12 | ok | ok | same |

So the δ-rail changes one decision class on the ring with a set rate: Bulk's ping ×1.32 for goodput ×1.69 goes from a TRADE to a WIN. Realtime is decided by U at δ = 50 either way (+4 % ping, inside resolution, against +58 % goodput: a loss at the named point, a win at δ/10; at n = 6 the paired test, not the mean, says whether that +4 % is a sign at all). Under form B the ring-rl Bulk cells are still WINS (1.32 < 3.15) and Q4 Bulk (3.54) becomes a TRADE.

Arithmetic: `python -c` over the tables of `ring-rl.md`, `cap-ring.md`, `tput-diagnosis.md` §2 (ping p50 and D4 goodput as printed there).

## 5. To land

A paper edit to the `offbulk-v3` rails line (replace `f_d = 1.25` by `d_max(δ)` above, with its provenance rows), `tools/l1/uscore.py` rail check reading δ, and its test (`tools/l1/test_uscore.py`) asserting d_max at the three named points and ±2 % continuity through each (CLAUDE.md). Not done here (step 1 is the derivation only).
