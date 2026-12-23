# The delay rail as a function of δ (owner decision, 2026-12-23)

Paper: "Scoring a change on the goodput/delay trade" (form `offbulk-v3`). Rails there: `med g_C/med g_B ≥ f_g = 0.95` and a delay rail that was the constant 1.25 at every δ, beside `u = ln g − δ·ln d`. The owner wants the delay rail to follow δ: strict at Realtime (50), loose at Bulk (0.005), continuous, no mode switch.

## 1. What the rail is for

U prices delay at δ and goodput at 1. A change U accepts can still lose too much of one axis when the price is lopsided: at δ = 0.005 a 1 % goodput gain pays for delay ×7.4; at δ = 50 a 1 % delay cut pays for goodput ×0.61. A rail bounds what one axis may lose whatever the other gains: here, how much **utility** a delay rise may cost.

The pure-U form does not work as a rail: the contour through 1.25 at Auto, `ln d_max = 0.5·ln 1.25 / δ`, is ΔU = 0 restated at fixed goodput; it gives 1.0022 at δ = 50 and 4.9·10⁹ at δ = 0.005.

## 2. The rail

Sentence: a change may raise delay by as much as costs, at the price δ, the same utility the goodput rail lets a goodput loss cost.

```text
   ln d_max(δ)  =  ln d_A + ln(1/f_g) · (1/δ − 1/δ_A)          d_max(δ) = d_A · f_g^(1/δ_A − 1/δ)
```

| symbol | provenance |
|---|---|
| δ | the declared dial at the stage (`[GATES]` echo); named points 50 / 0.5 / 0.005 |
| f_g = 0.95 | the owner's goodput line (accepted 2026-12-09). ln(1/f_g) = 0.0513 is the utility the goodput rail lets the goodput axis cost (its weight in U is 1 at every δ). Giving delay the same utility budget is a declared choice, not a measurement |
| d_A = 1.25 at δ_A = 0.5 | the owner's Auto delay rail, kept as the anchor |

No other constant. The rail is the owner's Auto delay rail 1.25 carried along δ at the same utility price as the 0.95 goodput rail. One sum in log space, no clamp, no branch; continuous and strictly decreasing in δ > 0; tends to ∞ as δ → 0 (a pure-goodput dial has no delay rail) and to d_A·f_g^(1/δ_A) = 1.128 as δ → ∞.

| δ | 50 (Realtime) | 5 | 0.5 (Auto) | 0.05 | 0.005 (Bulk) |
|---|---|---|---|---|---|
| d_max(δ) | 1.129 | 1.140 | 1.25 | 3.15 | 3.2·10⁴ |
| before | 1.25 | 1.25 | 1.25 | 1.25 | 1.25 |

At Bulk the rail is no practical bound: δ = 0.005 says delay is nearly free, and what still bounds delay there is the engine, not the score. In practice the rail acts around Auto, and at Realtime U decides first (a +4 % ping costs 2.0 utility at δ = 50).

## 3. The goodput rail

In utility units it already follows δ: both rails state the same budget, one axis may cost at most ln(1/f_g) = 0.0513 of U. Goodput's weight in U is 1 at every δ, so its rail is `g ≥ 0.95` at every δ. A mirror in ratio space would loosen the goodput line at Realtime, against the owner's Realtime line and the promotion floor "Realtime goodput ≥ 0.95".

## 4. To land

Paper rails line (done in the paper edit), `tools/l1/uscore.py` `d_max(δ)` read by `rails(base, cand, delta)`, and its test in `tools/l1/test_uscore.py`: the rail at the three named points, strictly decreasing in δ, ±2 % continuity through each point.
