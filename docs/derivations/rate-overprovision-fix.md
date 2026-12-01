# rate-overprovision-fix: which term sets r off Bulk, and a conditional fix direction

Status: DERIVATION, no code, no VM. Node `rate-overprovision-verdict`. Code read at `f5b86db9`
(`raptorpath/src` is identical to plan 69's BASE pin `3906ac6f`). This is part one of one account
with `repair-debt-accounting.md` (node `rate-defect-lowrate-cancel`) and `adr50-split-choice.md`
(node `rate-adr50-split-unwired`); §1 below is the shared budget all three use. It supersedes
nothing in `rate-overprovision.md` (not edited); it corrects two of that doc's inferences with a
measurement that did not exist when it was written.

Scripts and outputs: `docs/derivations/rate-overprovision-fix/` (each script takes a log directory;
the VM batch 1 Stage A logs are `docs/l1-raw/vmb1/sa-diag-ld.tgz`, extracted to a fresh directory;
plan 68r's LR rows are `docs/l1-raw/hoff68r/rep68r/diag-ld`).

## 0. Answer in plain words

- **The term-win gauge has already been read.** `[SPAN] rlaw=` is on main (`057f7ad7`) and VM batch
  1 Stage A printed it on 24 no-copy rows (`docs/l1-raw/vmb1/sa/score.txt`). The window-mass term
  wins, not the core term: 0.72 of ticks at c2 and 0.80 at c8. The saturation cap r_sat binds on
  0.39 / 0.50 of ticks and the 0.5 cap on 0.08 / 0.21. So `rate-overprovision.md` §2's "core wins
  at every off-Bulk point; z·S is 85–90 % of r" is refuted, and R02's "c2 undecided" is decided.
- **The terms compute their sentence; the sentence is what over-provisions.**
  - The mass term is the one designed to ask for the exact window-tail requirement of the declared
    lateness target (0.32 at c2, 0.39–0.42 at c8, `need.py`). Its own request is not printed, so that
    it does so here is an inference from its validation, not a reading.
  - r_sat and the cap hold what reaches the wire to 0.19 / 0.25 consumed.
  - Against the δ dial at ρ = 1 (ARQ delivers every byte) that is more than delivery needs. Against
    its own target it is short and clamp-held.
- **r_sat barely reads srtt in this regime (port-derived).** At W = 201 its argmin is about
  `√((σ²+1)/(W(1−ε)))`: the 1.5·srtt term multiplies a P_fec miss that is ≈ 0 at the knee.
  - The port moves r_sat by ≤ 5 % over srtt 10–600 ms. The c8 data rise with rtt (0.265 → 0.32) but
    cannot separate srtt from σ² drift.
  - If §9.1's σ² readout confirms the closed form, R04's DISHONEST-INPUT(srtt) and Addendum 3's
    "c8 above r_sat is srtt" are wrong here. The input that sets r_sat is then σ² (E08), and its
    value is set by `C_DILUTION = 0.5`, which has no provenance.
- **What r buys without copies is now measured.**
  - At c2 Auto, decode closes 85 % of holes at a p50 of 7.7 ms; resend-closed holes take 229 ms.
  - The price is goodput: 76.4 Mbit/s at Auto against 90.2 at Bulk on the same no-copy binary (VM
    batch 1 G2).
  - The resend still fires 0.97 times per hole (node 3).
  - (S1 → S2's in-order 392 → 281 ms compares copies with coded repair at the same r. It is not a
    reading of what r buys, and the store sets in-order delay anyway.)
- **The fix direction is conditional** (§7): on the tail-target sweep for the sentence, on a σ² and
  term-value readout for r_sat, and on an honest ε̂ feed for the inputs. Predicted now: the tight side
  of the dial (10⁻⁶, 10⁻⁷, or δ = 5, 50) moves r by at most +25 % at c2 and +10 % at c8 because r_sat
  holds it, while the loose side moves it down by 30–65 %. The δ-number half of that test needs no
  new binary.
- **The gate and three-knobs B″ do not fix the law.** Both are clamps on r. The gate pins repair to
  0 on a saturated path and leaves it unchanged with headroom; B″ is inert at ρ = 1.

## 1. One budget: the per-source wire identity

Every symbol the sender puts on the wire is a first send, a proactive repair, a resend or a margin
repair. Per first send:

```text
   w  =  1  +  p  +  x  +  g
   G  ≈  C / ((1 + h)·w)          (wire-bound cells: c2 and c8 run at the link rate)
```

| symbol | meaning | provenance |
|---|---|---|
| p | proactive slots per source: the bank's emission (`emit_source.rs:748–751`) | measured: `pslot=` / `cum` src (no-copy binaries) |
| x | NACK resends per source (`serve_gaps`, `sender_phases.rs:790–1106`) | measured: `[DIAG] retx=` |
| g | margin repairs per source, `ceil(retransmitted·ε)` (`sender_phases.rs:1111–1117`) | measured: (`cum` cod − `pslot`) / src |
| C, h | link rate and per-symbol header | resource bound outside the law |

| row | p | x | g | holes closed by decode | goodput (Mbit/s) |
|---|---|---|---|---|---|
| c2 Bulk H-B (§51 s51b, copy era) | 0 | 0.0273 | 0.0038 | 0.05 | 90.0 |
| c2 Auto S1 (VM batch 1, with copies) | coded 0.077 + copies 0.117 | 0.0262 | ≈ 0.004 | 0.44 | 76.1 |
| c2 Auto S2 (VM batch 1, no copies) | 0.180 | 0.0245 | 0.0039 | 0.85 | 76.4 |
| c8 Auto S2 | 0.245 | 0.0237 | 0.0030 | 0.42 | 88.6 |
| LR, Realtime 36 sym/s (plan 68r, 9 rows) | 0.000 | 0.024 | 0.0227 | (too few holes) | link not saturated |
| c2 Auto, plan 68 A2 (copy-era BASE → GATE) | coded share 0.064 → 0.005 | | | | +17.5 % |
| c2 Auto at 70 % load, plan 68r PC (BASE / GATE) | coded share 0.136 / 0.133 | | | | equal |

(S1, S2: medians of 12 rows; `sa_read.out`, `margin.out`. The identity checks: H-B's w = 1.031
against S2's 1.208 predicts 90.0 × 1.031/1.208 = 76.8 against 76.4 measured.)

Each node owns one term:
- **p's size** is the rate law r: this doc.
- **p's accounting**, the map from r to p, is the repair debt: `repair-debt-accounting.md`. At LR it
  maps r ≈ 0.45 to p = 0.
- **x's coupling to p** (a resend for a hole the decoder already closed) and the ADR-0050 split:
  `adr50-split-choice.md`. At c2 S2, 85 % of holes close by decode and x stays 0.97 per hole.
- **g** (ledger C10) is shared by nodes 2 and 3: its replacement is r accrued per resend into the
  same bank.

## 2. The term-win reading (VM batch 1 Stage A, no-copy S2)

Joint shares of the anchor term's winner and binding bound, `[SPAN] rlaw=` at t ≥ 2 s, pooled over
12 rows per cell (`sa_read.py`; the registered scorer's all-tick shares are in `score.txt` and agree
within 0.02):

| c2 S2 | free | sat (soft_sat at r_sat) | cap (0.5) | all |
|---|---|---|---|---|
| core | 0.243 | 0.001 | 0.003 | 0.247 |
| burst | 0.010 | 0 | 0 | 0.010 |
| mass | 0.270 | 0.404 | 0.069 | 0.743 |
| all | 0.523 | 0.405 | 0.072 | |

| c8 S2 | free | sat | cap | all |
|---|---|---|---|---|
| core | 0.129 | 0.011 | 0.024 | 0.164 |
| burst | 0.002 | 0 | 0 | 0.002 |
| mass | 0.155 | 0.506 | 0.173 | 0.834 |
| all | 0.286 | 0.517 | 0.197 | |

- **The output is set by a clamp on 0.48 of c2 ticks and 0.71 of c8 ticks.** The scorer's
  registered r_sat bind fraction is 0.392 (c2) and 0.498 (c8), over all ticks; from t ≥ 2 s it is
  0.405 / 0.517. The ledger's PINNED threshold is 0.5 for one clamp. r_sat at c8 sits on it; sat and
  cap together are above it.
- **The cap ticks** are of two kinds: 4.3 % (c2) / 8.5 % (c8) of ticks print `rsat=1.0000`, r_sat's
  degenerate-input "no cap" value, and the rest are ticks where r_sat itself exceeds 0.5
  (`rsat_join.out`). Both are plu spikes or cold inputs, as `rate-overprovision.md` §2 inferred.
- **With copies (S1) the shares are the same** (mass 0.70, sat 0.39 at c2). So the copy deletion
  changed what the slots carry, not which term sizes them.
- **Corrections to `rate-overprovision.md`.** §2's "core wins at every off-Bulk point" and "z·S is
  85–90 % of r_anchor" came from a port at median inputs with the mass term excluded (its stats are
  not printed). The tick gauge refutes both. §2's "c2 needs σ² ≈ 30 if core wins" is answered: core
  does not win; mass does.

## 3. r_sat, derived (ledger R04)

**The sentence** (paper §4.4): r_sat is "the p99 knee past which extra repairs displace source and
stretch recovery faster than the shrinking FEC-miss cost pays back".

```text
   r_sat  =  argmin_r  (1 − P_fec(r))·1.5·srtt  +  B·t_sym·(1+r)/(r(1−ε))  +  C·(1+r)·W·t_sym ,   B = (σ²+1)/2 ,  C = 0.5
```

(`raptorpath-math/src/lib.rs:952`.) Where `1 − P_fec(r)` is negligible at the minimum, the first
term drops out, and setting the derivative of the other two to zero gives

```text
   r_sat  ≈  √( B / (C·W·(1−ε)) )  =  √( (σ²+1) / (2C·W·(1−ε)) )      ( = √((σ²+1)/(W(1−ε))) at C = 0.5 )
```

| symbol | provenance |
|---|---|
| σ² | E08 GE estimate (lumped batch feed; DIVERGENT) |
| B = (σ²+1)/2 | derived from σ² in code; the paper writes the estimate B̂. A small paper–code divergence |
| W | `encoder.window_size()`, 201 on every off-Bulk tick (R07's clip) |
| ε | E07 plu |
| C = 0.5 | **none** (`C_DILUTION`; R04 already lists it) |
| t_sym, srtt | cancel (t_sym) or drop out (srtt) in this regime |

**Checks.**
- **The closed form matches the grid.** At ε 0.025 and σ² 16.5 both give 0.300. At c8's ε 0.048 and
  σ² 20, the closed form gives 0.331 and the grid 0.330–0.345 for srtt from 10 to 600 ms
  (`rsat.out`). At c2 the grid gives the same r_sat from 10 to 263 ms.
- **On the data the srtt effect is small.** At c2, r_sat's median is 0.285 for ticks with rtt < 100
  ms and 0.300 at 200–300 ms. At c8 it rises from 0.265 to 0.32 between 200 and 900 ms, which is
  confounded with σ² drift; σ² is not printed (`rsat_join.out`).
- **Inverting the readings:** c2 r_sat p50 0.300 reads σ² ≈ 16.6, the per-datagram GE fit of the
  netem channel (16.5, `rate-overprovision.md` §1). c8's 0.33 reads σ² ≈ 20. The design's predicted
  0.245–0.250 corresponds to σ² ≈ 11.5. So c8's r above the predicted r_sat is in σ², not in srtt.
- **Shape.**
  - Order in N: none. The window and the bank are per sender, and ε̂ is the worst path's.
  - Absolute values: N = 1 (c2: σ² 16.6, ε 0.025, W 201) gives 0.300. N = 2 (c8: σ² 20, worst-leg
    ε 0.048, W 201) gives 0.331.
  - Units: dimensionless (t_sym cancels).
  - Monotonicity: rising in σ², falling as W^(−1/2), and so flat in δ and ρ. r_sat is a δ-independent
    clamp on a δ-dependent law. Where it binds, the dial does nothing (§7).
- **Where srtt does enter:** small W or large σ². At the LR cell's W = 18 the grid returns 1.0 (no
  cap) at W ≤ 5 and about 0.84 at W = 20.

**Finding (FORMULA-FIRST).** The clamp that sets r on 0.39–0.52 of ticks is a declared balance of
two cost terms whose weight C has no provenance; r_sat ∝ C^(−1/2). The knee's own claim ("past it,
more FEC hurts p99") has never been measured. No production caller turns the cap off
(`set_saturation_cap` has test callers only), so testing it needs an arm.

## 4. The law against its sentence, on the no-copy reading

- **The sentence** (§4.2): provision so that a source symbol is late (falls to ARQ) with probability
  at most t_tail = 10⁻⁵·ζ(δ), enforced per window as P(K_N > R) ≤ t_tail/ε̂.
- **What the mass term asks for.** It is the measured window-mass tail at that allowance (§4.3, with
  its validation at 0.95–1.1× the exact optimum). `need.py` gives the exact requirement on the
  honest netem channel: 0.32 at c2 (m = 4·10⁻⁴), 0.39 on c8's slow leg and 0.36 on its two-leg
  window. Mass winning on 74–83 % of ticks fits the law doing what its sentence says. This is an
  inference: r_mass's value is not printed, which §9.1 fixes.
- **What reaches the wire.** r_sat (0.30 / 0.33) and the cap hold the request. The granted rr p50 is
  0.234 / 0.280 and the consumed r 0.188 / 0.249. So against its own target r is short by
  0.59–0.64×, and the shortfall is the clamp's.
- **What it delivers, per source, at c2 S2.**
  - Holes 0.0253, closed by decode 85.4 %, so P(late) ≈ 0.0037 against 10⁻⁵, a miss of about 370×.
    With copies (S1) it was 0.014, so the copy deletion cut the miss by 3.8×.
  - Decode-closed holes p50 7.7 ms against 229 ms for resend-closed ones.
  - In-order mean is not used here. S1 → S2 (392 → 281 ms at c2, 5.73 → 1.33 s at c8) is the
    copies-to-coded change at equal r, and the store sets the level.
- **Against the δ dial at ρ = 1.** Delivery needs p = 0, and p = 0.18 costs goodput 90.2 → 76.4 Mbit/s
  at c2 (no-copy Bulk G2 against Auto S2). What it buys is that 85 % of holes close about 220 ms
  sooner.
  Whether that is worth 15 % of goodput at Auto is the price question of `rate-overprovision.md` §7
  owner question 1 (the definition of d). It is still open; these are now its no-copy inputs.

## 5. The inputs, separately from the shape

| input | ledger | where it enters r | reading | lever for r here? |
|---|---|---|---|---|
| ε̂ = plu | E07 | the core term's z and floor ε̂/(1−ε̂); the mass term's level rescale s = ε̂/ε_mass (`lib.rs:808`); r_burst's (1 − t/ε̂)⁺; r_sat as (1−ε)^(−1/2) | below truth on 54–65 % of ticks and above 2× on 15–25 % (`rate-overprovision.md`); 0.07–0.08 against a wire truth of 0.025 at LR (`lr_read.out`) | **Yes.** Mass and core together win ≥ 98 % of ticks, and the cap ticks are plu spikes. Direction of an honest feed: up on most ticks, down on spike ticks; the net sign is not derivable without the mass stats (registered, §9) |
| σ² | E08 | r_core's S; r_sat's B; the mass term only through its own stats | 16.6 (c2) / 20 (c8), read by inverting r_sat; honest dispersion 13 / 12 | **Yes, through r_sat** on 0.4–0.5 of ticks |
| srtt (dwell-inclusive) | E01 | r_sat's 1.5·srtt term; r_burst's T_rtt | 263 ms at c2 S2, 0.3–0.9 s on c8 | **Probably not (port-derived).** The port moves r_sat ≤ 5 % over 10–600 ms (§3), and burst wins ≤ 1.5 % of ticks. The c8 join cannot separate srtt from σ²; §9.1 decides. Still dishonest for its other readers |
| W | R07 | every term | 201 on every tick (clip); at LR 18, of which about 17 are acknowledged keep-behind members | at LR, yes (node 2) |
| spare (main's Copa-lite clamp) | K04 | `flat_rate = min(r, spare)` (`emit_source.rs:580`) | aggregate (cwnd − infl)/infl below 0.3 on 1.1 % (c2) and 0.3 % (c8) of S2 `[DIAG]` ticks at t ≥ 2 s (inline count); per-leg spare is not printed at c8 | **No** at Auto c2/c8: slack. Its first binding regime is named Realtime at c8 (status §51 Finding 2) |

So the input work for this node is E07's feed and E08's σ². E01 comes off the list if §9.1
confirms §3. The R04 edit (§10) is conditional on that.

## 6. The new evidence: two clamps, neither a fix

**The hand-off gate** (branch `handoff-gate` `43a70ae8`, plan 69 CAND `gate-step2` `0522c480`):
- The predicate is `r_eff = min(r, spare_all)` (`hoff_gate.rs:130`), applied before the debt
  accrual. `spare_of` is 0 if the last turn refused a first send on the path, else +∞ (`:630`), and
  `spare_all` is the max over active paths. The emission loop also stops while `spare_all ≤ 0`.
- **On a saturated path it pins repair to 0.** `spare_bind` was 0.99 at A2, and the coded share fell
  0.064 → 0.005 (plan 68; BASE was the copy-era binary, so its 0.064 is coded only, with copies on
  top). GATE at Auto equals GATE at Bulk on every readout (`reg-handoff-gate.md` §8, ledger finding).
- **With headroom the law runs unclamped.** At PC (70 % load) `spare_bind` was 0.018 and the coded
  share 0.133 against 0.136.
- So the over-provision cost disappears on a full link only because a clamp makes r a constant 0,
  and it returns wherever there is headroom. Measurement discipline 17: a clamp may never be the
  only thing that makes a law sane. The gate is evidence that the law's r is not needed for
  delivery on a full link; it is not a derived r.

**Three-knobs B″** (`three-knobs-revision4.md` §14.2, model only):
- `r_eff = min(r, (spare − σ)⁺)`, with σ = sheds per first send over 8·srtt. Exactly the shipped
  clamp wherever nothing is shed, so at T = ∞ (ρ = 1) it is identical bit for bit.
- It acts only at finite T under intake shedding and has no effect at the cells of this node. Its
  `net_bind` count is the bind gauge.

**Composition.** Both clamps act on the rate the bank accrues, so a closed turn banks nothing
(node 2). Neither reads δ or ρ, so neither is a mode switch. Both make δ inert where they bind, and
their bind gauges (`spare_bind`, `net_bind`) must be reported beside any δ reading.

## 7. The conditional fix direction

| reading (decided by) | what is wrong | fix direction |
|---|---|---|
| **The flag or δ sweep (§9.2): P(late) falls with the target by ≥ 10× across 10⁻³…10⁻⁷, and hole-close time falls** | not the law: the dial works. The over-provision is the default 10⁻⁵, which is unpriced at ρ = 1 | keep ADR-0050's dial (option A of `rate-overprovision.md` §9.0). Make the law meet its target (r_sat derived or removed, so the mass term's request reaches the wire). Price the default: an owner call |
| **The sweep: P(late) moves < 2×, or only on the loose side, while goodput falls** (predicted on the tight side, §9.2) | the tight half of the dial is clamp-pinned by r_sat; the loose half may still work | R04 first: derive C or delete the soft cap (the knee is untested), then re-read. If the dial is still inert, supersede ADR-0050's hint → tail mapping with a priced allowance (the §6 fractile family stays NOT ADOPTED until d is defined) |
| **The σ² readout (§9.1): r_sat tracks √((σ²+1)/(W(1−ε̂))) and σ² reads 15–23** | r_sat's binding value is set by C and by E08's lumped σ² | derive C from a measured p99(r) curve, or delete the cap; E08's lumping fixed first (its own row) |
| **An honest ε̂ feed (E07 per-datagram weighting) moves the mean r by more than ±10 %** | the input, not the shape | the E07 fix ships with its own guard. Its direction is registered (§9.3) |
| **Always** | the law gives ARQ no credit at ρ = 1 | the coupling of node 3 (count, not rate). It changes x, not r |

Not in the direction: E01 (inert for r here, §5), the §6 fractile (NOT ADOPTED; it needs d), and the
gate (a clamp).

## 8. Continuity, presets, and the tests any engine change carries

- **No branch on δ, ρ or a hint** in any item above. The flag sweep holds δ fixed, so it separates
  t_tail from β.
- **Test (r_sat shape, red-first if C changes):** `r_saturation` equals √((σ²+1)/(2C·W(1−ε))) within
  one grid step wherever 1 − P_fec(r_sat) < 10⁻³. Absolute values at N = 1 (0.300 at σ² 16.6,
  ε 0.025, W 201) and N = 2 (0.331 at σ² 20, ε 0.048), on the shared math path. Property test of the
  degree in σ² (½) and in W (−½) over W = 16…512 (measurement discipline 17).
- **Any change to the law carries the ±2 % preset continuity test** (CLAUDE.md enforcement list):
  `r(δ·0.98)`, `r(δ)` and `r(δ·1.02)` at Bulk, Auto and Realtime, no step above the f64 slope bound,
  in `raptorpath-math` and through `test_continuum_one_law_across_the_dial` and the two visualizer
  gates. It is a deliberate model change with a `GOLDEN_CAPTURE=1` re-capture.
- **Clamp bind gauges:** r_sat (`rlaw` bound `sat`), cap (`cap`), spare (`spare_bind`), B″
  (`net_bind`). Each is reported per arm.

## 9. Registered predictions

### 9.1 The rate readout (`rate-fix-rate-readout`; σ² and the term values)

- **What is missing.** `rlaw=` prints the winner and the bound, not the term values, σ² or the mass
  statistics, so the mass term cannot be ported and r_sat cannot be checked against σ².
- **Readout:** `[SPAN]` gains σ², r_core, r_mass and r_burst (diagnostic, behaviour-neutral, with a
  bit-identical trace test).
- **Cell:** a c2-100 and c8-100 Auto no-copy row set at n ≥ 6 (main's binary plus the print).
- **Predictions:**
  - σ² p50 15–19 at c2 and 18–23 at c8.
  - On ticks with rsat < 1, |rsat − √((σ²+1)/(201·(1−plu)))| ≤ 0.01 on ≥ 90 % of ticks.
  - On free ticks where mass wins, r_mass p50 0.20–0.30 at c2 and 0.24–0.33 at c8.
  - Term shares within ±0.05 of §2's.
- **Fail rule:** fewer than 80 % of ticks within 0.01 refutes §3's closed form as the operating
  regime. Then srtt matters, and R04's E01 item is restored.

### 9.2 The tail-target sweep (blocked on `perf-config-dropped` for the loose side only)

- **Arms.** As in `rate-overprovision.md` §9.6, no-copy binary, Auto, c2-100 and c8-100.
- **The tight side runs today with no new binary.** δ = 5 and δ = 50 set by `RWM_DELTA` give
  t_tail = 10⁻⁶ and 10⁻⁷ at β = 0. β is clamped to 0 above Auto (`bulkness_of_delta`), so r is the
  anchor term alone. The copy-era sweep already ran these points: c2 net r Auto 0.193, I4 0.210,
  R+ 0.217 (+12 %); c8 0.236 → 0.257 (+9 %). That flatness is the r_sat prediction below, measured
  with copies.
- **The loose side** (10⁻³, 10⁻⁴ at δ = 0.5) needs the perf pass-through. δ < 0.5 is not a
  substitute, because β > 0 mixes in r_late.
- **Predictions (consumed r = (cod − margin)/src; ratio to the 10⁻⁵ arm).** Each ratio is the
  soft-cap of the exact need at m = t/ε̂ against the soft-cap at the default, with r_sat at its
  measured p50. Ticks spread around the operating point, so each is a bracket:

| target (or δ) | c2 ratio | c2 consumed r | c8 ratio | c8 consumed r | r_sat bind share (c2 / c8) |
|---|---|---|---|---|---|
| 10⁻³ | 0.35–0.70 | 0.07–0.13 | 0.50–0.80 | 0.12–0.20 | ≤ 0.15 / ≤ 0.25 |
| 10⁻⁴ | 0.70–0.90 | 0.13–0.17 | 0.85–0.97 | 0.21–0.24 | 0.15–0.35 / 0.30–0.50 |
| 10⁻⁵ (control) | 1 | 0.188 | 1 | 0.249 | 0.39 / 0.50 (S2) |
| 10⁻⁶ (δ = 5) | 1.00–1.15 | 0.19–0.22 | 1.00–1.06 | 0.25–0.26 | 0.45–0.60 / 0.55–0.70 |
| 10⁻⁷ (δ = 50) | 1.00–1.25 | 0.19–0.24 | 1.00–1.10 | 0.25–0.27 | 0.50–0.70 / 0.60–0.80 |

- **P(late) per source** (holes × (1 − decode share), `[SUCC]`) at c2:
  - 0.009–0.015 at 10⁻³;
  - 0.003–0.005 at 10⁻⁵ (S2 read 0.0037);
  - 0.0025–0.0045 at 10⁻⁷.
  So P(late) falls by 2.5–6× in total, and by under 1.5× on the tight side.
- **Goodput at c2** (§1 identity, x and g fixed): 80–84 Mbit/s at 10⁻³, 76.4 at the control,
  73–76.5 at 10⁻⁷.
- **Rules:**
  - The prediction holds if every arm's consumed r lies in its bracket and the tight-side P(late)
    ratio is < 1.5.
  - `rate-overprovision.md` §9.6's core-port table predicted 10⁻⁷ at 0.26 (c2), +30 %. A c2
  tight-side ratio above 1.25 refutes the clamp reading and supports that table.
  - r not moving between 10⁻⁵ and 10⁻³ is NO VERDICT (wiring), as §9.6 says.
- **Readouts beyond §9.6:** the term and bound shares per arm, and the hole-close times (`[SUCC]`
  rep/orig p50 and p90) rather than in-order delay, which the store sets (status, store-law entry).

### 9.3 An honest ε̂ feed (E07)

- **The change:** `record_batch` weighted per datagram, with BOCD fed per datagram, not per ack.
- **Prediction at c2 and c8 Auto no-copy:**
  - plu above the wire truth on ≥ 80 % of ticks (today 35–46 %);
  - the cap share falls below 0.03 (today 0.07 / 0.20, the spike ticks);
  - the mean consumed r moves by −10 % to +10 %. Fewer spikes push it down, and a higher typical ε̂
    pushes free ticks up.
- **Fail rule:** a mean move outside ±15 % means the input dominates the shape at these cells. Then
  the E07 fix comes before any law change.

## 10. Proposed ledger text

- **R01:** add to evidence: "2026-12-01 (`rate-overprovision-fix.md` §2): no-copy reading (VM batch
  1 Stage A S2) r_anchor's output is clamp-set on 0.48 (c2) / 0.71 (c8) of ticks; the mix is
  correct and inherits R02's clamps." No verdict change.
- **R02:**
  - Replace "the core term's margin z·S is 85–90 % of r at c8" and "Which term wins at c2 is
    undecided" with: "Measured by the term gauge (VM batch 1 Stage A, no copies): mass wins 0.74
    (c2) / 0.83 (c8) of ticks, core 0.25 / 0.16, burst ≤ 0.01. The output is set by soft_sat on
    0.41 / 0.52 and by the 0.5 cap on 0.07 / 0.20 of ticks."
  - Proposed verdict **PINNED(c8-100 Auto: the output at a bound, soft_sat or the cap, on 0.71 of
    ticks)**.
    - `law-ledger.md` §1 says "the output sits at a bound (floor, ceiling or search cap) … bind
      fraction ≥ 0.5". Reading the law's two clamps as its bounds gives 0.71. Reading per clamp
      gives 0.52 (sat) at t ≥ 2 s and 0.498 by the registered reader. That reading is the
      coordinator's call.
  - Keep UNDERIVED (the target is not priced at ρ = 1; why max) and DISHONEST-INPUT (E07, E08).
  - Conditional on §9.1: remove E01 from DISHONEST-INPUT's list for this row, since the port says
    r_sat and r_burst do not read it measurably here.
  - Fix direction: `rate-overprovision-fix.md` §7 (conditional, reviewed: pending).
- **R04:**
  - Add now (measured): "Bind fraction 0.392 (c2) / 0.498 (c8) by the registered reader (0.405 /
    0.517 at t ≥ 2 s), VM batch 1 Stage A S2. Its no-cap fallback (1.0) prints on 4.3 % / 8.5 % of
    ticks. C_DILUTION = 0.5 sets the clamp's value where it binds (r_sat ∝ C^(−½), port-derived)
    and has no provenance." Set `gauge: yes`, `measured: yes`.
    PINNED is not tagged: 0.498 < 0.5 by the registered reader, so it is flagged as at the threshold.
  - Add conditionally (after §9.1 confirms the closed form): replace the evidence sentence "r_sat
    reads a dwell-inclusive srtt … live r_sat near 0.32 … is in r_sat's inputs" with: "At W = 201
    r_sat ≈ √((σ²+1)/(2C·W(1−ε))). The 1.5·srtt term multiplies a P_fec miss ≈ 0 at the knee, so
    srtt moves r_sat by ≤ 5 % over 10–600 ms. The live 0.30 (c2) and 0.33 (c8) read σ² ≈ 16.6 / 20."
    DISHONEST-INPUT then names σ² (E08), not srtt.
  - Until then: "port-derived: the srtt term is inert at the knee; the c8 data (r_sat 0.265 → 0.32
    over rtt 0.2 → 0.9 s) cannot separate srtt from σ² drift".
- **R06:** regime "not measured (r ~ 0)" becomes "measured: wins 0.74 (c2) / 0.83 (c8) of anchor
  ticks at Auto, no copies; its requests above r_sat are held on 0.40 / 0.51 of ticks". Verdict OK
  (shape) stays. The ceiling 2.0 has no bind gauge.
- **E07:** add "at LR (Realtime 36 sym/s, plan 68r) plu p50 0.070–0.083 against a wire truth of
  0.025 (3×), consistent with the one-symbol-per-update floor (`bocd_floor.py`)".
- **Node verdict line** (for `rate-overprovision-verdict`): "The over-provision against the δ dial
  at ρ = 1 is in the law's sentence (an unpriced lateness target), not in a term. The window-mass
  term, built to compute that target, wins 74–83 % of ticks; its value is not printed. The clamps
  (r_sat, set by an unprovenanced C and E08's σ²; the 0.5 cap) set the output on 48–71 % of ticks. Fix direction
  conditional on the tail-target sweep (§9.2), the σ² readout (§9.1) and E07's feed (§9.3)."

## 11. Proposed paper text

**§4.4 (exists), after the r_sat bullet:**

> In the operating regime of the measured cells (W = 201, P_fec(r_sat) ≈ 1) the FEC-miss term
> vanishes at the minimum and r_sat ≈ √(B/(C·W·(1−ε))) = √((σ²+1)/(2C·W(1−ε))). There it reads σ² and W,
> not SRTT or the throughput. This is derived from the formula; a σ² readout is owed to confirm it on
> data. Its value is set by the dilution weight C = 0.5, which has no
> derivation. The knee's claim, that past it more FEC raises p99, has not been measured. Measured at
> Auto without copies, r_sat binds on 39–52 % of evaluations and the window-mass term wins 74–83 %
> (VM batch 1 Stage A).

**§11.2 (exists), new row:**

| constant | where | provenance | what would derive it |
|---|---|---|---|
| r_sat's 1.5·SRTT, `C_DILUTION = 0.5`, grid [0.01, 1] step 0.005, `SAT_SOFTNESS = 0.1` | `r_saturation`, `soft_saturate` (`raptorpath-math`) | none. C sets r_sat ∝ C^(−½) where the cap binds (0.4–0.5 of Auto ticks) | a measured p99(r) curve at fixed channel (an arm with the cap off) |

## 12. Node close

The node's "done when" is a recorded ledger verdict plus a reviewed derived fix direction.
- The verdicts are in the ledger (Addendum 3 tags). §10 proposes their correction from the term
  reading.
- The fix direction is §7.
- It closes when the coordinator and Fable review §7 and the §10 edits land in the ledger yaml with
  this doc as evidence. No measurement is needed for that.
- §9's runs decide which branch of §7 applies; they belong to follow-up nodes:
  - `rate-fix-rate-readout` for §9.1;
  - `perf-config-dropped` then the sweep for §9.2's loose side (the δ-number tight side can run in
    any no-copy session);
  - `rate-fix-estimators` for §9.3.
- **Stale node:** `rate-fix-term-gauge` (state `blocked`) is done in substance (`057f7ad7`, read in
  VM batch 1 Stage A). It can close on `docs/l1-raw/vmb1/sa/score.txt` (repair-rate split table) with
  §2 here as the reading.
