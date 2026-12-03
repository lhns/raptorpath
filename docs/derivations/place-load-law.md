# place-load-law: what placement's load term must price so that c8's slow leg is fed before the fast leg queues (formula first, 2026-12-03)

Nodes: `place-defect-spill-queue`, `place-fix-load-term`, `model-defect-placement-blind`. Follows `sim-c8-honest-inputs.md` §6–7 (round 2: honest inputs leave the queue; the excess form removes part; hotter T does not; no arm reached r ≥ 0.7).
Background: `store-coupling.md` (corrected), ledger K05/K06 (`ledger-wave/K.md`), `sender-queue-law.md` §1–2.7, `store-law.md` R3.3, paper §5.7 "Fixed point, c8", `scheduler/place.rs`, `scheduler/path.rs:441–445`.
Base: github/main `2f6a2067`. Docs and host Python only: no cargo, no engine change, no VM. Every number is post hoc, read off the committed round-2 extracts (`r2-extract.txz`, `r7-extract.txz`; tree built by `place-load-law/mktree.py`). Scripts and outputs are in `place-load-law/` (§7).

## 0. Result in short

- **The shipped law implements the wrong sentence for this target.** Its load term prices "when would a symbol handed to leg i now arrive" (an arrival time). With the propagation base (½ + ε)·ŵ, a leg's arrival-time price is equalised across the used legs. That is the Wardrop (user) equilibrium, and at c8 it **requires** a fast-leg queue: one-way gap G = (½+ε)(ŵ₁ − ŵ₀) ≈ 13–15 ms, less what the softmax needs, ≈ 6 ms at T = 0.15. No honest input changes that (§2).
- **Round 2, read off the formula** (`decomp4.out`, ms at the crossing cells):
  - FW charges both legs their pipe occupancy ((I/W)·s ≈ k·s²/R̂ with honest inputs: the queue is read twice on the fast leg, and the slow leg pays ≈ its own RTT × its fill as soon as it is fed). The two charges cancel to −4 ms, so FW's cost gap D ≈ 9 ms equals M's: FW leaves the queue.
  - The excess form drops pipe occupancy from both legs. Its clamp binds at 0 on the slow leg on ≥ 86 % of ticks up to W 304 (a rule-18 finding), so only the fast leg's queue is charged: D ≈ 6.3 ms. It removes part.
  - MW lands on the same D because main's count reads the slow leg at 0.16×: the under-read does by accident what the excess form does by construction. That is why FWX ≈ MW (D5) and why "the count fix cancels the honest window's gain" (§7's reviewer note).
  - Temperature widens the softmax at every load, including W 192–256 where the fast leg is below its link: hot T spends store on the 46 ms leg where it buys a third of the rate per symbol. It is not saturation-aware.
  - "The rest" at T 0.15 is G against the queue price: the fast leg must pay ≈ G − T·ref·ln((1−S)/S) ≈ 8 ms of queue charge before the slow leg reaches S ≈ 0.11.
  - The srtt input does read the fast leg's own queue (three times: in I, in s and in ref = s₀). All three are negative feedback or soften the softmax; none holds the queue.
- **The sentence placement must implement instead** (§1): *each symbol goes to the leg where it costs the stream least: its own expected arrival there, plus the delay it adds to every symbol queued behind it on that leg.* That is the marginal (system-optimal) delay, Naor's toll, not the average.

  ```text
  E_i  =  q_i + λ̂_i·q_i²  +  (½ + ε_i)·ŵ_i ,    q_i = (ŵ_i − ŵ⁰_i)⁺ ,   λ̂_i = I_i / s_i
  ```

- **No law change is model-certified to reach r ≥ 0.7 at c8, and none can be.**
  - `fluid3.py` fails its check against round 2: T 0.30 was predicted at W₉₅ ≈ 250 and measured 305; MW was predicted 273 and measured 299.
  - Its successor `fluid4.py` reads each leg's delay off the simulator's measured delay-rate envelope. It reproduces every round-2 share within ×0.91–1.32 (54 cells), but its W₉₅ is optimistic by **+15.0 to +38.6** on all nine arms.
  - Even the split-only bound (the best split at every W, legs on their envelopes) is W₉₅ = 277.0. Plus the smallest residual that is 292, r = 0.63; r ≥ 0.7 needs ≤ 288.4.
  - The remaining distance is not the split. At W 304 every arm runs 14–24 symbols of fast-leg queue above that leg's envelope (`offenv4.out`), and R = 35–46. The fluid model has no time structure, so it cannot predict either, and no split law is shown able to move them.
- **The proposal anyway** (§4): the toll is the change with the fewest moving parts. It is one term on a measured queue wait, the window is no longer read, and it adds one owed input, ŵ⁰.
  - The model puts it at the split bound: W₉₅ 277.8 against FWX's 284.2, with the split no longer depending on T (0.075–0.30: 277.5–278.4).
  - **Predicted measured W₉₅: 292.8–307.9, r ≈ 0.33–0.62: PARTIAL, not REMOVES.** The model put FWXT30 and MWT30 at the bound too, and they measured 299.9 and 305.4. So the predicted gain over FWX is weak.
  - Round 3 (§5) tests the sentence: the share curve and the fast-leg queue, where the model is validated. It also measures whether the toll's gain moves the off-envelope queue, the one place r ≥ 0.7 could still come from.
- **K05's recorded fix (B/x, the split done by the hand-off gate)** is a different machine.
  - On this gate-off machine, where the queue sits on the link, B/x reads only the 1.6 ms local dwell, and the load term then prices nothing: model W₉₅ 351.7, worse than main.
  - Under the gate, the admission is the toll's sharp limit on a sender-side queue (§4.4).

## 1. The sentence, the formula, its symbols and its shape

### 1.1 What the shipped law implements

```text
   shipped:   E_i = (I_i/W_i)·s_i + (½ + ε_i)·ŵ_i ,    c_i = E_i/ref + w_bw(δ)·r_i + V_i ,   P(i) ∝ exp(−c_i/T)
```

- **Its sentence** (K05 item 2): *the expected time for a symbol handed to leg i now to complete.* That is an arrival time.
- **Equalising arrival times across used legs** is Wardrop's first principle, the user equilibrium.
  - A symbol on a queued fast leg still arrives sooner than on the slow leg until the queue wait reaches the one-way propagation gap.
  - So the law is behaving as its sentence says when it builds c8's fast-leg queue. The spill queue is not a malfunction of the law; it is the law's equilibrium.
- **The system optimum differs.** It minimises the total delay of all symbols in flight, which at a static store is the same as maximising goodput (Little: mean delay = W/Λ). It equalises marginal costs, not average costs (Beckmann, McGuire & Winsten 1956).
  - For a queue the marginal cost of one more symbol is its own wait plus the wait it adds to the symbols behind it.
  - A self-optimising arrival joins a queue that the social optimum would keep shorter; a toll of exactly that externality closes the gap (Naor 1969, "The regulation of queue size by levying tolls").
  - `sender-queue-law.md` §2.2 reaches the same conclusion for the sender's own queue from U = log x − δ·log d: a queue above what keeps the link busy buys no throughput **at any δ**. So the system-optimal sentence is δ-free, and no blend in δ is needed.

### 1.2 The sentence placement's cost must implement

*Each symbol goes to the leg where it costs the stream least: its own expected arrival there, plus the delay it adds to every symbol queued behind it on that leg. A leg that is not queueing costs its arrival; a leg that is costs its marginal delay, so the next leg is fed before the first one's queue grows.*

**The formula** (the load term only changes; the base, ref, T, w_bw·r and V are the shipped ones):

```text
   E_i  =  q_i + λ̂_i·q_i²  +  (½ + ε_i)·ŵ_i
   q_i  =  (ŵ_i − ŵ⁰_i)⁺          λ̂_i  =  I_i / s_i
```

The marginal-delay part reads on one line: for an M/M/1 queue with arrival rate λ and sojourn time d = 1/(μ − λ), the delay one more arrival adds to the others is λ·∂d/∂λ = λ·d² (M/M/1 algebra, Kleinrock 1975). With the queue wait q in place of d, that is λ̂·q².

| symbol | meaning | provenance |
|---|---|---|
| ŵ_i | quinn's packet-timed smoothed RTT of leg i (`wire_rtt`), already the base's input | measured (paper §5.7 table). Live on an idle leg (quinn's own traffic), so q_i does not freeze |
| ŵ⁰_i | leg i's queue-free wire RTT, the mean, not the minimum: jitter puts the minimum below the mean, and that difference would read as a phantom queue | **owed**. No engine input holds it. quinn's `min_rtt` and BBR's RTprop are minima. Round 3's seam sets it as an oracle: 15.4 / 43.8 ms, the round-2 W 192 cells with that leg unloaded (MWT60 leg 0 at λ₀ = 6 772/s; M leg 1 at λ₁ = 62/s) |
| q_i | the queue wait a symbol handed to leg i now meets in the network | derived: (I2) of `sender-queue-law.md` §2.1 (echo = wire + B/x) with the network part ŵ − ŵ⁰. It omits the sender-side dwell (B/x and the rest of s − ŵ), 1.6 / 2.6 ms median on legs 0 / 1 here; see §4.4 |
| λ̂_i | leg i's rate | measured: Little on the leg's own count. Honest only with E15's fix (`inflight-fix`). Round 2 read k₀ = I₀/(λ₀s₀) = 1.06–1.17, so λ̂₀ over-reads λ₀ by that factor |
| (·)⁺ | no negative wait | a clamp: **bind gauge owed** (share of evaluations with ŵ_i ≤ ŵ⁰_i, per leg). On round-2 ticks it binds on 2–42 % (leg 0) and 0–57 % (leg 1), most at W 192 (`floor4.out`) |
| (½ + ε_i)·ŵ_i, ref, T, w_bw(δ)·r_i, V_i | unchanged | as shipped, with their recorded debts (K05: ε̂ under-read, the cold-r 10.0; K06: T = 0.15 underived, ref carries dwell) |

**What the formula drops.** The window W_i is no longer read by placement. K01's dishonest window (Copa at `MAX_CWND` on 75–90 % of pinned VM ticks) leaves the price, and its seat moves to ŵ⁰.

### 1.3 Shape, read before any number

- **Units.** q in s; λ̂·q² is [1/s]·[s²] = s. E_i in s; c_i = E_i/ref dimensionless, as shipped.
- **Order in N.** Per leg: E_i reads only leg i's state. The only cross-leg quantity is ref = min_j s_j, unchanged from shipped. Evaluation is O(N).
  - **N = 1:** P = 1 whatever E holds (the softmax over one candidate). c2 and c3 are unchanged by construction. The `[ETA]` stamp reads the same E (`place_e`, one seat), so the stamp gauge changes at N = 1 too. The stamp feeds only gauges and the default-off X_i (§5.7), so no behaviour changes.
  - **N = 2, equal legs (c1d's shape):** equal states give equal costs, so P = ½. Each c_i rises strictly with its own load wherever q_i > 0 (∂E/∂q = 1 + 2λ̂q > 0; ∂E/∂λ̂ = q² ≥ 0), so the one-crossing argument of §5.7 "Fixed point, c1d" still gives one fixed point, at ½. Only the gain around it changes.
  - **N = 3:** adding a leg adds one cost and changes no other leg's cost (except through ref, as shipped). Absolute anchor: c8's two legs plus a copy of the slow leg, fast queue 0.5 ms (state B of §6), gives P = (0.96967, 0.01516, 0.01516). The two copies split what one slow leg took (0.0154 at N = 2): the toll has no path-count term.
- **Monotone** in each leg's own queue and rate. Not strictly monotone in I_i at q_i = 0. The shipped test `place_shifts_monotonically_with_load` sweeps in_flight at zero queue and asserts a strict shift: it pins pipe-occupancy pricing, the thing this law retires (§6).
- **Continuity.**
  - In δ: E takes no δ, so c_i − w_bw(δ)·r_i is bit-identical at every preset and at ±2 %.
  - In ρ: not read.
  - Across rate crossings: when one leg's rate passes another's, nothing changes form.
  - At the floor: E is continuous, with a kink (slope 0 → 1) at ŵ = ŵ⁰. It is a clamp, not a branch, and it is gauged.
- **No branch** on a hint, δ, ρ, the path count, or a derived bit. No new constant: the M/M/1 form has none, and ŵ⁰ is a measured input (owed), not a tuned number.
- **Idle.** The toll part is exactly 0 at I_i = 0 (λ̂ = 0). The wait q_i is not 0 at idle: an idle leg with a live network queue (cross traffic) pays it. §5.7's idle constraint was written against a frozen s_i, and ŵ does not freeze.
- **Gain.** At c8's fast leg (λ̂ ≈ 10⁴/s) the toll's slope is 1 + 2λ̂q ≈ 41 at q = 2 ms, against about 1–2 for the excess form. With T·ref ≈ 3 ms that is ≈ 15 nats per ms of queue (state C of §6: P(slow) = 1 − 9·10⁻⁶ at 2 ms).
  - **This is a risk the static model cannot see.** A high-gain price on an RTT-lagged, EWMA-smoothed input can oscillate between legs. Round 3 carries a registered oscillation readout and falsifier (§5.6).

## 2. Why round 2 came out as it did, from the formula

### 2.1 The cost gap, term by term (`decomp4.py`, medians over LATE ticks then rows, ms)

D = E₁ − E₀ is the cost gap; L_i the load terms; G = (½+ε₁)ŵ₁ − (½+ε₀)ŵ₀ the propagation gap; T·ref the softmax's width in ms.
- **The law fits at the median state.** D equals T·ref·ln((1−S)/S) at the measured share S within 1.3 ms in every cell of every arm (W 256–336).
- The per-tick mean of the softmax over-reads S by 1.1–1.6× (Jensen over the tick spread), so the medians are the right closure. fluid4 uses them (§3).

| arm, W 288 | L0 | L1 | G | D | T·ref | logit at measured S | S |
|---|---|---|---|---|---|---|---|
| M | 3.7 | 0.2 | 12.6 | 9.4 | 3.30 | 9.1 | 0.059 |
| F | 7.1 | 2.0 | 13.8 | 8.6 | 3.22 | 8.2 | 0.073 |
| FW | 32.1 | 28.1 | 13.3 | 9.2 | 3.30 | 8.2 | 0.077 |
| MW | 13.5 | 4.9 | 14.6 | 6.2 | 3.00 | 6.3 | 0.109 |
| FWX | 8.4 | 0.0 | 14.3 | 6.3 | 3.08 | 6.9 | 0.097 |
| MWT30 | 12.0 | 6.8 | 15.5 | 10.5 | 5.70 | 10.7 | 0.134 |
| MWT60 | 10.6 | 10.1 | 17.5 | 17.1 | 10.80 | 16.9 | 0.173 |
| FWXT30 | 5.9 | 0.0 | 15.4 | 10.4 | 6.00 | 11.3 | 0.133 |
| FWXT60 | 3.9 | 4.4 | 16.8 | 17.6 | 11.40 | 18.5 | 0.165 |

### 2.2 Honest count plus honest window LEAVES the queue (FW)

Substitute the honest inputs into the shipped term: I_i = k_i·λ_i·s_i and W_i = λ_i·R̂_i (the oracle is the queue-free pipe):

```text
   (I_i/W_i)·s_i  =  k_i · s_i² / R̂_i
```

- **On the fast leg the queue is read twice** (through I and through s). The term is ≈ 1.08·s₀²/16 ms: 26–42 ms at W 256–336.
- **On the slow leg** it is ≈ (λ₁s₁ + a₁)/95.4 × s₁ (a₁ = 11–16 symbols of the fixed count above λ₁s₁): the leg's own RTT times its fill. It is 22–38 ms as soon as the leg is fed, and it rises with its share.
- So feeding the slow leg raises its own price almost as fast as queueing raises the fast leg's. L1 − L0 ≈ −4 ms, and D stays at 8.7–9.5 ms, M's value (8.5–10.7). FW's share curve sits on M's (0.077 against 0.059 at W 288) and its W₉₅ (318.7) is not separated from M's: LEAVES, as registered.
- **The pricing error is pipe occupancy charged as wait.** A leg carrying exactly its pipe pays a full extra loop. That is §3.4's reading of round 1, here checked on every cell.

### 2.3 The excess form removes part, and MW lands in the same place by accident

- **FWX:** ((I − W)⁺/W)·s drops the pipe from both legs.
  - **On the slow leg the clamp binds at 0** on ≥ 86 % of ticks up to W 304 (the leg-1 excess is positive on 0–14 % of LATE ticks at W 192–304, `reg7.out` §5.11 readout). So over the deciding range the slow leg's load term is the constant 0. **That is a rule-18 finding: the term is degenerate over its operating range.**
  - On the fast leg the term is the queue's wait times (1 + q/R̂₀), plus a standing charge from the count's k₀ = 1.07–1.11 above the oracle (≈ 2 ms at zero queue). L0 = 6.4–12.2 ms.
  - D falls to 6.1–7.6 ms: the slow leg is fed at a smaller fast-leg queue (s₀ 20.5 against 22 ms at W 288).
- **MW:** main's count reads the slow leg at 0.15–0.18× its outstanding at W 192–336 (`reg7.out` count witness). L1 is 4–7 ms where FW's is 28, while the fast leg pays 13.5 ms. D = 6.2 ms, FWX's value.
  - The under-read removes the slow leg's pipe charge, which is what the excess form does on purpose. This is the reading behind D5 (FWX − MW = 0.4, not separated).
  - It also explains §7's reviewer note. The count fix restores the slow leg's pipe charge, so under the shipped form it cancels the honest window's gain. Only with the form changed (FWX) does the honest count stop costing.

### 2.4 Temperature does not remove it

T sets the softmax's width (T·ref = 3 ms at 0.15, 6 ms at 0.30, 11 ms at 0.60). It raises the slow leg's share at **every** load:
- **MWT60 at W 192:** S = 0.160 while the fast leg runs at λ₀ = 6 772/s with s₀ = 16 ms, far below its link. The slow leg carries 1 287/s at 48 ms.
  - At a static store each unit of rate on the slow leg costs about 3× the store of one on the unsaturated fast leg (48 against 16 ms of residence). So gp/ctl falls to 0.716 (FWX: 0.810).
- **At the crossing,** goodput is flat in the split: at W 304, gp/ctl is 0.948–0.957 across MW, FWX, MWT30, FWXT30 and FWXT60, with S from 0.113 to 0.164.
  - Hotter T moves the split along that flat top and adds the low-W loss above, so W₉₅ cannot fall by T. At 0.60 the split is pinned near the slow leg's capacity share at every W (0.160–0.173), the fast leg runs below its link up to W 336 (λ₀ 8 472/s at W 288), gp/ctl at W 288 is 0.891, and W₉₅ rises to 319.
- **The price is not saturation-aware.** It feeds the slow leg in proportion to a fixed cost gap, whether or not the fast leg has room.

### 2.5 What holds "the rest"

- **The propagation price.** Under FWX, G = 13.8–14.9 ms; at the oracle floors, (½+ε)·(43.8 − 15.4) = 14.65 ms.
  - The softmax needs T·ref·ln((1−S)/S) ≈ 6.4–6.9 ms for S ≈ 0.10–0.12.
  - So the fast leg must carry ≈ 8 ms of queue **charge** before the slow leg reaches that share.
  - Under the excess form that charge is ≈ (1 + q/R̂)·q plus the 2 ms count offset, so q₀ ≈ 4–5 ms, ≈ 40–50 symbols of store at 9 600/s. That is about the distance between FWX's W₉₅ (299.2) and the split bound plus residual (§3).
- **It is not the softmax as such.** The softmax only converts the gap into a share. At any T the queue charge needed is G − T·ref·ln(…), and T cannot exceed ~0.3 without the low-W loss of §2.4.
- **It is not a loop on the srtt input, but the input does read the fast leg's own queue,** three times:
  1. In the load term (s₀ and, through Little, I₀). That is negative feedback: the cost rises with the queue (∂c₀/∂q₀ > 0, §5.7's one-crossing argument).
  2. In ref = min s = s₀. T·ref grows with the fast queue (MW: 2.85 → 3.30 ms from W 256 to 336), which **softens** the softmax and so feeds the slow leg sooner. Its sign helps; it does not hold the queue.
  3. In the base, through ŵ₀: half the queue is charged as arrival.
  - None is a positive loop. The queue is priced, but at a gain of 1–2 per ms against a 15 ms gap. A law reading its own queue is what a congestion price must do; the defect is the size of the price, not the read.
- **What no split removes** (§3.2): at W 304 every arm runs 14–24 symbols of fast-leg queue above that leg's measured delay-rate envelope, and R = 35–46 symbols of Little residual (holes and ACK runway, `sender-queue-law.md` (I1)).

## 3. The model: fluid3's check, fluid4, and what it can certify

### 3.1 fluid3 against rounds 1–2

`fluid3.py` (`sim-c8-honest-inputs/fluid3.out`) was checked against round 1 before round 2 (−3.7 to +16.1). Against round 2 (`reg7.out`):

| arm | fluid3 W₉₅ | measured | residual |
|---|---|---|---|
| M | 322.0 | 324.8 | +2.8 |
| MW | 272.9 | 298.8 | +25.9 |
| F | 302.8 | 322.2 | +19.4 |
| FW | 316.3 | 318.7 | +2.4 |
| FWX | 283.9 | 299.2 | +15.3 |
| MWT30 | 250.8 | 305.4 | **+54.6** |
| MWT60 | 277.3 | 319.0 | **+41.7** |
| FWXT30 | 260.4 | 299.9 | **+39.5** |
| FWXT60 | 269.9 | 304.3 | **+34.4** |

**It fails.** It got the direction of T wrong (better, measured worse), and its MW residual is +26. Two structural causes are visible in `cells4.out`:
- **The slow leg has no cap and no queue in fluid3** (s₁ fixed at 47 ms). Measured λ₁ tops out at 1 890/s, and s₁ climbs to 54–80 ms as the leg nears it (MWT60: 48 → 79.5 ms over W 192–448). fluid3's hot-T points sit above the slow leg's link ('*') and were still summed into its W₉₅.
- **The fast leg in fluid3 has a hard knee** (16.5 ms to L₀, then a free queue). Measured s₀ rises before λ₀ saturates: 17 ms at 9 100/s, 19 at 9 540, 20.8 at 9 800.

### 3.2 fluid4: a measured plant and the law at the median state

`fluid4.py` keeps fluid3's closure (the softmax plus Little at a static W, goodput = (λ₀ + λ₁)/C) and changes the plant:
- **Each leg's echo RTT is read off its measured delay-rate envelope.** That is the least echo RTT at which the simulator has carried that rate, over all 90 round-2 cells at W ≤ 448 (`cells4.out`), piecewise linear between corners and infinite past the largest carried rate (9 889 and 1 890/s).
- **Inputs, all measured on round 2:**
  - C = 11 319/s (gp/ctl = (λ₀ + λ₁)/C within ±0.01 on 83 of 90 cells, worst −0.034);
  - R = 38 (sensitivity 35/42);
  - local dwell s − ŵ = 1.6 / 2.6 ms;
  - counts k₀ = 1.08, a₁ = 15 (fixed); 0.53/0.17 (main, window arms); 0.50/0.20 (M);
  - floors 15.4 / 43.8 ms.

**Check against round 2 (the gate before any proposal).**

- **The law side passes.** Model share / measured share is 0.91–1.32 over all 54 cells at W 256–336 of the nine arms (`fit4.out`); the T 0.30 and 0.60 arms are at 0.91–1.02. Model s₀ is within +0.4 / −1.4 ms of the measured, mostly below.
- **The plant side is optimistic on every arm:**

  | arm | fluid4 W₉₅ [R 35, 42] | measured | residual |
  |---|---|---|---|
  | M | 309.1 [306.1, 313.1] | 324.8 | +15.7 |
  | MW | 281.1 [278.1, 285.1] | 298.8 | +17.7 |
  | F | 292.1 [289.1, 296.1] | 322.2 | +30.1 |
  | FW | 299.3 [296.3, 303.3] | 318.7 | +19.4 |
  | FWX | 284.2 [281.2, 288.2] | 299.2 | +15.0 |
  | MWT30 | 278.5 [275.5, 282.5] | 305.4 | +26.9 |
  | MWT60 | 280.4 [277.4, 284.4] | 319.0 | +38.6 |
  | FWXT30 | 277.4 [274.3, 281.4] | 299.9 | +22.5 |
  | FWXT60 | 278.0 [275.0, 282.0] | 304.3 | +26.3 |

  - The residual is +15.0 to +38.6, always positive.
  - The model does not reproduce the ordering at the hot-T arms. It puts MWT60 near MW; measured MWT60 is 20 worse.
  - **So fluid4 fails the gate the brief set** (all nine arms, including W₉₅ getting worse at T 0.60). Its W₉₅ is a lower bound with a law-dependent offset, not a prediction.

**Where the offset sits** (`offenv4.out`, store at the crossing cells, W = pipe on the envelopes + fast-leg queue above its envelope + slow-leg queue above its envelope + R):

| W 304 | pipe | off₀ | off₁ | R | gp/ctl |
|---|---|---|---|---|---|
| M | 243.7 | 16.1 | 0.8 | 42.8 | 0.933 |
| MW | 245.0 | 17.1 | 2.6 | 39.5 | 0.956 |
| FW | 243.0 | 23.9 | 1.6 | 35.4 | 0.941 |
| FWX | 245.7 | 13.9 | 2.6 | 41.6 | 0.957 |
| MWT30 | 245.5 | 17.0 | 2.0 | 39.8 | 0.948 |
| FWXT30 | 249.2 | 14.8 | 0.9 | 37.8 | 0.956 |
| FWXT60 | 245.2 | 23.2 | 0.0 | 34.9 | 0.950 |

- Every arm carries 14–24 symbols of fast-leg queue above the least the simulator has shown at that rate. It does not follow the split (S 0.07–0.16 here) or the form.
- It is queue at a given mean rate, so it comes from the time structure, which a fluid model does not hold. Candidates, not located here: the producer's hand-off batches (25.6 datagrams per hand-off on c8 leg 0, `sender-queue-law.md` §2.3, ≈ 2.6 ms of that leg's service), quinn BBR's pacing-gain cycle, and per-tick split oscillation.
- R (35–46) is not placement's either.

### 3.3 The split-only bound, and why no law is certified at r ≥ 0.7

- **The bound.** The best split at every W, with both legs on their envelopes, gives W₉₅ = **277.0** [274.0 at R 35, 281.0 at R 42] (`fluid4.out`). Add the smallest measured residual (+15.0, FWX's) and it is **292.0, r = 0.63**.
- **r ≥ 0.7 needs W₉₅ ≤ 288.4.** That is only 10.8 below FWX, about 1 ms of fast-leg loop.
- **The measured data say the same without a model.** Across all nine arms gp/ctl at W 288 is at most 0.937 (MW) and at W 304 at most 0.957, flat over S ∈ [0.10, 0.16] (§2.4). r ≥ 0.7 needs gp/ctl ≥ 0.95 at W 288.
- **So:** no law that only moves the split is predicted to reach r ≥ 0.7 in this simulator. The fluid model, whose law side is validated, puts the best possible split at r ≈ 0.63 after the residual. Getting past 0.7 would need the off-envelope queue (§3.2) or R to shrink, and no arm has shown either moving.
- Whether a high-gain price changes the time structure is open; round 3 measures it (§5).

## 4. The proposal: the marginal-delay load term (the toll)

### 4.1 Why this one

- **Fewest moving parts.** It changes one term of E, and the base, ref, T and the burden stay.
  - It removes one dishonest input from the price: the window.
  - It adds one owed input, ŵ⁰.
  - It keeps the count (via λ̂), which needs E15's fix as every honest-input arm did.
- **It implements §1.2's sentence.** That is the only sentence under which "feed the slow leg before the fast leg queues" is the equilibrium rather than a tuning outcome.
- **Each alternative the model ranks is worse or degenerate** (`fluid4.out`, R 38):

| law (fixed count, oracle inputs) | model W₉₅ | comment |
|---|---|---|
| shipped (FW) | 299.3 | pipe occupancy on both legs (§2.2) |
| K05's B/x on a link-queued leg (load term ≈ 0) | 351.7 | only ½ŵ prices the queue |
| honest wait, no toll: q + (½+ε)ŵ | 302.5 | the arrival-time law with honest parts: Wardrop, gain 1.5 per ms |
| excess form (FWX) | 284.2 | gain ≈ 2 per ms (q·(1+q/R̂) plus the count offset); slow-leg term degenerate |
| **toll** | **277.8** | at the split-only bound (277.0) |
| toll, T 0.075 / 0.30 | 277.5 / 278.4 | the split no longer depends on T at W ≥ 256: the "split does not need T" half of K06's host-cell prediction, in the model. Its other half (the share at the capacity share) is a different cell and is not claimed |
| toll, floor −1.0 / −0.5 / +1.0 ms | 280.1 / 279.0 / 277.3 | a floor read low charges a phantom queue: at −1.0 the slow share at W 192 rises 0.003 → 0.021, gp 0.799 → 0.784 |

- **"Honest wait, no toll" is worse than FWX**, though it is the honest arrival time. That is the clearest sign the sentence, not the inputs, is at fault. FWX beats it only through two dishonesties that raise its gain: s/R̂ and the count offset.

### 4.2 What it is predicted to do (fluid4 state, `fit4.out`)

| W | 224 | 256 | 272 | 288 | 304 | 320 | 336 |
|---|---|---|---|---|---|---|---|
| S, toll | 0.051 | 0.105 | 0.124 | 0.132 | 0.143 | 0.151 | 0.156 |
| S, FWX | 0.029 | 0.067 | 0.087 | 0.108 | 0.123 | 0.136 | 0.143 |
| s₀ ms, toll / FWX | 17.8 / 18.4 | 18.1 / 19.4 | 18.3 / 19.8 | 18.8 / 20.1 | 19.3 / 20.5 | 19.9 / 20.8 | 20.6 / 21.8 |
| fast queue above 16.5 ms, symbols, toll / FWX | 12 / 18 | 14 / 28 | 17 / 32 | 22 / 35 | 27 / 39 | 33 / 42 | 40 / 52 |

- **Measured W₉₅ predicted 292.8–307.9** (model 277.8 plus round 2's T 0.15 residuals, +15.0 to +30.1); r 0.33–0.62. **PARTIAL.**
- **The gain over FWX is weak.** The model's −6.4 is the same size as its −6.8 for FWXT30 against FWX, and that measured +0.7.

### 4.3 What it does not do, and its risks

- **It does not reach r ≥ 0.7 in the model (§3.3).** It is proposed as the law with the right sentence, not as the c8 store fix. If round 3 shows r ≥ 0.7, that is a finding about the off-envelope queue (the toll's gain tightening the time structure), outside the model's band.
- **ŵ⁰ is owed.** The engine has only minima (quinn `min_rtt`, BBR RTprop), which sit below the mean floor under jitter.
  - The toll magnifies a floor error ×(1 + λ̂q): on round-2 ticks at W 192 the toll would read 1.9–4.9 ms on the fast leg from jitter alone (`floor4.out`).
  - Not shippable until a queue-free mean RTT exists. The same seat stood empty in the excess form (the honest window, K01).
- **Gain and lag (§1.3).** Oscillation is possible. It is gauged and has a falsifier in round 3.
- **Tests that pin the old sentence.** `place_shifts_monotonically_with_load` and `place_backlog_waterfills_proportional_to_capacity` assert pipe-occupancy pricing (strict response to in_flight at zero queue; fill ∝ cwnd). A build must rewrite them, an owner decision recorded here, not done silently.

### 4.4 Against K05's recorded fix (I/W → B/x, under the hand-off gate)

Compared by formula and scope; the extracts carry no B.
- **K05's load term is E_i = B_i/x̂_i + (½ + ε̂_i)·ŵ_i**, B_i the sender's staged backlog. Under the gate, B_i ≤ β_i, so the term is at most L_i ≈ 4–7 ms; the split is done by the gate's admission (hand to leg i only while B_i < β_i), not by the price. On the gate rows the slow-leg share is 0.164 (`store-coupling.md` R1.4).
- **On this machine (gate off, quinn BBR, queue on the link) it reads the local dwell (s − ŵ: 1.6 / 2.6 ms on legs 0 / 1)** and prices almost nothing that moves. That is the "load term 0" row of §4.1: 351.7, worse than main.
  - K05 itself records B ≈ 1 where the queue sits on the link (c8 BASE leg 1).
  - So K05's fix is a gate-on result. It does not transfer to the price on the gate-off machine.
- **Under the gate the two compose rather than compete.** The admission B_i < β_i is the toll's sharp limit (T → 0, infinite gain) on a **sender-side** queue. The toll's q_i is the **network** part, ŵ − ŵ⁰.
  - A sender with the gate and the toll would price q_i^total = B_i/x̂_i + (ŵ_i − ŵ⁰_i)⁺. Not derived here.
- **Moving parts.**
  - K05's route needs the gate (β_i from R_i, L_i with the owner timer τ̂_o, ℓ̂, p̂), `bbr_rs` so the queue sits in the sender, and B on the default path (K11).
  - The toll needs one term and one owed input (ŵ⁰).
  - Both leave the fast leg a residual: the gate's reserve β₀ ≈ 63 datagrams (B averages ≈ batch/2 ≈ 13); the toll's off-envelope queue.

## 5. Simulator round 3 (specification for registration; not registered, nothing run)

### 5.1 The seam and the binaries

- **The new seam is `test_seams::place_toll`**, on the existing seam line of `path.rs:443` so that no line moves; test-seams builds only.
  - `RWM_TEST_PLACE_FLOOR=<ŵ⁰₀>,<ŵ⁰₁>` (ms) replaces the load term by q_i, with q_i = (ŵ_i − ŵ⁰_i)⁺, ŵ_i the `wire` argument.
  - `RWM_TEST_PLACE_TOLL=1` adds λ̂_i·q_i², λ̂_i = in_flight/srtt.
  - The base (½ + ε)·ŵ is unchanged.
- **The witness line** is `[PQSEAM] floor=<list> toll=<0|1> p<i>=<q>0>/<calls> t<i>=<toll>0>`.
- **Binaries.**
  - **m:** round 2's `b87dedbc` plus the seam (arm M).
  - **f:** `b2193de6` (main's base for round 2 plus `inflight-fix` plus seams) plus the seam (all other arms).
  - Rebuilt with fresh target volumes. The build must be byte-reproducible per container (round 2's §7 deviation), or the identity rows run on the binary that ran the grid.

### 5.2 Arms (5 plus 2 identity arms)

| arm | binary | env | load term | T |
|---|---|---|---|---|
| M | m | none | shipped (I/W)·s, main's count, Copa | 0.15 |
| FWX | f | `RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1` | excess (round 2's law, replication) | 0.15 |
| FWQ | f | `RWM_TEST_PLACE_FLOOR=15.4,43.8` | q (honest wait, no toll: attribution) | 0.15 |
| **FWT** | f | `RWM_TEST_PLACE_FLOOR=15.4,43.8 RWM_TEST_PLACE_TOLL=1` | **q + λ̂q² (the proposal)** | 0.15 |
| FWT30 | f | FWT's + `RWM_PLACE_T=0.30` | toll | 0.30 |
| EQ-FWX, EQ-FWT | f | FWX's / FWT's, plus `FS_LEG1` = leg 0's parameters (`100,2,6,0.0253,1250000,6.3`) | equal legs, c1d's shape | 0.15 |

- **N = 1** is not run: `sim_full_store` builds two legs. The N = 1 claim rests on the formula (§1.3) and the red-first test of §6.
- **Cells:** static W ∈ {192, 224, 256, 272, 288, 304, 320, 336, 384, 448} (`RWM_STORE_PATH_POOL` = W/2) and W 2048 for the five base arms; W 320 and 2048 for the EQ arms.
  - The grid brackets the predicted band (292.8–307.9) and the r ≥ 0.7 region (≤ 288.4); W 192 carries the low-W cost readout.
- **Seeds:** 301–310 for every arm and cell (fresh: 42, 7, 11, 101–108, 201–216, 221–224, 231–244 and 999 are used).
  - Fixed n = 16 for M, FWX and FWT at W 272–336 (seeds 311–316), registered and not triggered by voids.
  - Top-up seeds 321–324, one round, at any cell where an arm has n < 8, for every arm.
- **Rows:** 5 × 11 × 10 + 3 × 5 × 6 + 2 × 2 × 10 + 2 identity = 682. About 1.5 h at round 2's 7.7 rows/min. No VM.

### 5.3 Void classes, in order, applied before any scored field is read

1. **NO_DATA:** `[FS] outcome` ≠ `client_ok`.
2. **LOST-PATH (named, row level, new).** Either of:
   - `[FS] outcome=virtual_limit` with leg 0's `sp` frozen (round 1's class); or
   - a completed row whose LATE `[DIAG] win=O/C` has C = W/2 on ticks spanning ≥ 1 s (the pooled cap counting one live path, round 2 §6.6).
   - Decided from those fields alone. The row is void in every field, counted per arm, and reported. It is not retried (deterministic per seed), and it is never a cell void.
3. **STALL by kind** (`stall2.py`, unchanged from round 2 §5.3): late voids the row; pre voids its goodput fields.
4. **Static-store witness** on the survivors (C = W on ≥ 95 % of LATE ticks, W ≤ 448). A failing row is void; more than one in a cell voids the cell. With class 2 first, a halving can no longer void a cell.
5. **n per cell and per field ≥ 8**, else that field is unscoreable in that cell.

### 5.4 Witnesses (an arm whose witness fails is UNSCOREABLE)

- **R (release identity):** `cargo build --release -p raptorpath` at both new refs gives the same `raptorpath` sha256 as at their base refs (round 2: `80366716…`). Checked before any row.
- **I (identity rows):** M W 320 s42 on m is byte-equal (`-c.log`) to the fidelity row. FWX W 320 s201 on f has client `[DIAG]` lines equal to round 2's FWX W 320 s201 row (the new seam unset is inert).
- **Seams:**
  - `[PWSEAM]` and `[PXSEAM]` on for FWX and off elsewhere, as round 2.
  - `[PQSEAM]`: on for FWQ, FWT and FWT30 with q > 0 on leg 0 in ≥ 5 % of calls at W ≥ 288, and (FWT, FWT30) toll > 0 likewise; `floor=-` and calls = 0 elsewhere.
- **T echo, gate-off, count fix:** as round 2 (`[PTSEAM]`, `[GATES] RWM_HOFF_GATE=0`, k₀ in 0.9–1.3 on the f arms).
- **Control pool:** the median goodput of every goodput-valid W 2048 row of M, FWX, FWQ, FWT and FWT30, locked now, needing n ≥ 30. M + FWX only is printed as a sensitivity.
  - Pooling the tested arms is acceptable here: at W 2048 round 2 moved no W₉₅ by more than 2.7 when FWX entered the pool. The sensitivity line shows it.

### 5.5 Scores and decision lines

Primary: W₉₅ against the pooled control, r(X) = (W₉₅(M) − W₉₅(X))/(W₉₅(M) − 272.8), joint bootstrap (2 000, seeded). Verdicts by round 2's `score3.classify` (REMOVES needs r ≥ 0.7, lower bound > 0.3 and W₉₅ ≤ 313.7). Secondary: share curves S(W), s₀, s₁. Every line reads only the arms it names, and a NOT-DECIDED never falls through.

| line | reads | statement |
|---|---|---|
| D1 | FWT, FWX | W₉₅(FWT) − W₉₅(FWX): wholly < 0 **THE TOLL NEEDS LESS STORE THAN THE EXCESS FORM**; wholly > 0 **MORE**; else **NOT SEPARATED** |
| D2 | FWT | REMOVES / PARTIAL / LEAVES the spill queue (the marginal-delay law, honest inputs, oracle floor) |
| D3 | FWQ, FWT | W₉₅(FWQ) − W₉₅(FWT) wholly > 0: **THE EXTERNALITY TERM DOES IT** (not the honest wait); else NOT SHOWN |
| D4 | FWT, FWT30 | the bootstrap interval of W₉₅(FWT30) − W₉₅(FWT) lies inside ±8, **and** \|S_FWT30 − S_FWT\| ≤ 0.01 at W 256–336: **THE SPLIT DOES NOT NEED T** (K06's host-cell prediction met on this machine); else T STILL MATTERS |
| D5 | EQ-FWX, EQ-FWT | S within 0.50 ± 0.03 for both, and goodput EQ-FWT/EQ-FWX within ±3 % at W 320 and 2048: **EQUAL-LEG SPLIT UNCHANGED**; else the c1d claim fails |

### 5.6 Predictions (registered with their source; scored three-way: HOLDS / REFUTED / NOT SHOWN)

| # | prediction | source | refuted if |
|---|---|---|---|
| P-rep | W₉₅(M) in 318.7–336.5 and W₉₅(FWX) in 296.6–306.5 (round 2's intervals); shares within max(0.008, 15 %) of round 2 at ≥ 5 of 7 cells | round 2 | interval wholly outside, or ≥ 3 cells outside |
| P-S | S_FWT / model in 0.80–1.35 at W 256, 272, 288, 304, 320 (model 0.105, 0.124, 0.132, 0.143, 0.151) | fluid4 law side (round 2: 0.91–1.32) | ≥ 3 of 5 outside |
| P-order | S_FWT > S_FWX at W 224–304, and S_FWQ < S_FWX at W 256–320 (bootstrap rule) | fluid4 | the opposite shown (interval wholly beyond 0) at any of them |
| P-q | s₀,FWT(304) < s₀,FWX(304) by the bootstrap rule, s₀,FWT(304) in 19–21 ms (model 19.3; round 2's model-to-measured s₀ offset 0–1.4 ms) | fluid4 | s₀,FWT − s₀,FWX wholly ≥ 0, or s₀,FWT(304) > 22 ms |
| P-W | W₉₅(FWT) in 292.8–307.9 (r 0.33–0.62): **PARTIAL**; W₉₅(FWQ) in 317.5–332.6 | fluid4 + round 2's T 0.15 residuals (+15.0 to +30.1) | interval wholly outside |
| P-D1 | NOT SEPARATED or FWT < FWX (model −6.4; weak, see §4.2) | fluid4 | FWT > FWX (wholly) |
| P-T | D4 holds at W ≥ 256; at W 192, S_FWT30 ≈ 0.047 against S_FWT ≈ 0.003 (the toll is 0 at low load, so T still spreads there) | fluid4 | D4 fails at W 256–336 |
| P-EQ | D5 holds | formula (§1.3) | D5 fails |

- **r ≥ 0.7 on FWT lies outside P-W.** If it occurs, it is a finding that the toll moved the off-envelope queue (§3.2), not a confirmation of the model.

**Registered readouts (not scored):**
- off₀ and R at W 288–320 per arm (`offenv4.py` on the new cells);
- **the oscillation readout:** per row, the standard deviation of the per-tick share (from `[C8CONV-S]` deltas) and s₀'s p90 − p50, at W 288–320;
- the `[PQSEAM]` clamp bind fraction per leg and W (rule 18);
- gp/ctl at W 192 (the phantom-floor cost: `floor4.out` reads 1.9–4.9 ms of jitter toll there).

**Falsifier of the form:** FWT's oscillation readout at least 2× FWX's at W 288–320 while P-W fails high. That would mean the gain is too high for its lagged input, and the form needs a dynamic term before any build.

## 6. Red-first tests (for a build; the seam round needs none beyond witness R)

All absolute, T = 0.15, ε = 0 unless stated, in the shapes `scheduler/tests.rs` already uses (`set_rtt`, `prob_of`). Expected values are from §1.2's formula, computed in `fit4.py`'s arithmetic; each is red on main because main's term reads (I/W)·s.

1. **`place_toll_prices_wait_plus_externality`** (N = 1 cost, no softmax): ŵ = ŵ⁰ + 2 ms, I = 200, s = 20 ms gives a load term of 2 + 10 000 × 0.002² s = **42.0 ms ± 0.1 %**.
2. **`place_toll_is_zero_without_queue`:** ŵ ≤ ŵ⁰ gives a load term of exactly 0 whatever I and cwnd hold (main: (I/W)·s > 0), and the clamp gauge increments by one per evaluation.
3. **`place_toll_single_leg_is_identity`** (N = 1): P = 1 at q = 0 and at q = 5 ms with I = 10 000.
4. **`place_toll_c8_anchor`** (N = 2; leg 0 s = 16.5, ŵ = 15.0; leg 1 s = 46, ŵ = 43.4; floors 15.4 / 43.8; I = (171, 0)):
   - (A) no queue: P(1) = **0.0032129**;
   - (B) leg 0 at s = 17.0, ŵ = 15.9, I = 180: P(1) = **0.0153978**;
   - (C) leg 0 at s = 18.5, ŵ = 17.4, I = 200: P(1) = **0.9999910**.
   - Each ± 1 % relative (C: 1 − P(1) within ±1 %).
5. **`place_toll_equal_legs_split_half`** (N = 2): identical states at any q give P = 0.5 exactly.
6. **`place_toll_three_legs_no_count_term`** (N = 3, B plus a copy of leg 1): P = (0.969671, 0.015164, 0.015164) ± 1 %.
7. **`place_toll_is_not_a_dial`:** c_i − w_bw(δ)·r_i bit-identical at Bulk, Auto and Realtime, and at each ±2 % (extends `scheduling_weights_are_the_dial_not_a_mode`); no ρ input.
8. **Rewritten, not deleted** (owner decision, §4.3): `place_shifts_monotonically_with_load` becomes strict in ŵ above the floor and non-decreasing in I; `place_backlog_waterfills_proportional_to_capacity` becomes the marginal-cost fixed point (equal marginal E at the split).

## 7. Files (`docs/derivations/place-load-law/`)

- `mktree.py`: builds the round-2 scoring tree (§7's replacement applied) from `r2-extract.txz` (sha256 `adf24f70…205743d`) and `r7-extract.txz` (`3e8b1c5d…3f20cb`) into an empty directory; 2 336 files.
- `cells4.py` → `cells4.out`: per-cell medians (rates, RTTs, counts, gp/ctl, R) under `score3.load`'s voids.
- `decomp4.py` → `decomp4.out`: the cost gap term by term (§2.1), with the per-tick softmax and the leg-wise excess bind share.
- `fluid4.py` → `fluid4.out`: the model (§3.2), the candidates (§4.1), the split-only bound (§3.3).
- `fit4.py` → `fit4.out`: the model's shares and s₀ against round 2; the state per W for the round-3 arms (§4.2).
- `offenv4.py` → `offenv4.out`: the store at the crossing cells split into envelope pipe, off-envelope queue and R (§3.2).
- `floor4.py` → `floor4.out`: the toll's clamp and its open-loop charge on round-2 ticks (§1.2, §4.3).
- Run: `python -I mktree.py <dir>`, then `python -I cells4.py <dir> > cells4.out` (and `decomp4.py`, `floor4.py` likewise); `python -I fluid4.py > fluid4.out`; `python -I fit4.py cells4.out > fit4.out`; `python -I offenv4.py cells4.out > offenv4.out`. `fluid3.py` is unchanged.

**References.** M. Beckmann, C. B. McGuire, C. B. Winsten, *Studies in the Economics of Transportation* (1956), the system optimum as equilibrium under marginal-cost prices. P. Naor, "The regulation of queue size by levying tolls", *Econometrica* 37 (1969). L. Kleinrock, *Queueing Systems* vol. 1 (1975), M/M/1 sojourn time. J. G. Wardrop, "Some theoretical aspects of road traffic research" (1952), the user equilibrium.
