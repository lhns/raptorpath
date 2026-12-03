# place-load-law: what placement's load term must price so that c8's slow leg is fed before the fast leg queues (formula first, 2026-12-03)

Nodes: `place-defect-spill-queue`, `place-fix-load-term`, `model-defect-placement-blind`. Follows `sim-c8-honest-inputs.md` §6–7 (round 2: honest inputs leave the queue; the excess form removes part; hotter T does not; no arm reached r ≥ 0.7).
Background: `store-coupling.md` (corrected), ledger K05/K06 (`ledger-wave/K.md`), `sender-queue-law.md` §1–2.7, `store-law.md` R3.3, paper §5.7 "Fixed point, c8", `scheduler/place.rs`, `scheduler/path.rs:441–445`.
Base: github/main `2f6a2067`. Docs and host Python only: no cargo, no engine change, no VM. Every number is post hoc, read off the committed round-2 extracts (`r2-extract.txz`, `r7-extract.txz`; tree built by `place-load-law/mktree.py`) and round 1's post hoc W₉₅ (`power2.out`). Scripts and outputs are in `place-load-law/` (§7).

## 0. Result in short

- **The shipped law implements the wrong sentence for this target.** Its load term prices "when would a symbol handed to leg i now arrive" (an arrival time). With the propagation base (½ + ε)·ŵ, the arrival-time price is equalised across the used legs. That is the Wardrop (user) equilibrium, and at c8 it **requires** a fast-leg queue: one-way gap G = (½+ε)(ŵ₁ − ŵ₀) ≈ 13–15 ms, less what the softmax needs, ≈ 6 ms at T = 0.15. No honest input changes that (§2).
- **Round 2, read off the formula** (`decomp4.out`, ms at the crossing cells):
  - FW charges both legs their pipe occupancy ((I/W)·s ≈ k·s²/R̂ with honest inputs: the queue is read twice on the fast leg, and the slow leg pays ≈ its own RTT × its fill as soon as it is fed). The two charges cancel to −4 ms, so FW's cost gap D ≈ 9 ms equals M's: FW leaves the queue.
  - The excess form drops pipe occupancy from both legs. Its clamp binds at 0 on the slow leg on ≥ 86 % of ticks up to W 304 (a rule-18 finding), so only the fast leg's queue is charged: D ≈ 6.3 ms. It removes part.
  - MW lands on the same D because main's count reads the slow leg at 0.15–0.18×: the under-read does by accident what the excess form does by construction. That is why FWX ≈ MW (D5) and why "the count fix cancels the honest window's gain" (§7's reviewer note).
  - Temperature widens the softmax at every load, including W 192–256 where the fast leg is below its link. It is not saturation-aware.
  - "The rest" at T 0.15 is G against the queue price: the fast leg must pay ≈ G − T·ref·ln((1−S)/S) ≈ 8 ms of queue charge before the slow leg reaches S ≈ 0.11.
  - The srtt input does read the fast leg's own queue (in I, in s and in ref = s₀). All three reads are negative feedback or soften the softmax; none holds the queue.
- **The sentence placement must implement instead** (§1): *each symbol goes to the leg where it costs the stream least: its own expected arrival there, plus the delay it adds to every symbol queued behind it on that leg.* That is the marginal (system-optimal) delay, Naor's toll, not the average.

  ```text
  E_i  =  q_i + λ̂_i·q_i²  +  (½ + ε_i)·ŵ_i ,    q_i = (ŵ_i − ŵ⁰_i)⁺ ,   λ̂_i = I_i / s_i
  ```

- **No law is certified either way at r ≥ 0.7** (W₉₅ ≤ 288.4).
  - `fluid3.py` fails its check against round 2: T 0.30 was predicted at W₉₅ ≈ 250 and measured 305; MW was predicted 273 and measured 299.
  - Its successor `fluid4.py` reads each leg's delay off the simulator's measured delay-rate envelope. It reproduces every round-2 share within ×0.91–1.32 (54 cells), but its W₉₅ is optimistic on all 13 arm-rounds, by +7.9 to +38.6. That residual is wider than the distance to the line.
  - The split-only bound (the best split at every W, legs on their envelopes) is 277.0. Plus the residual of the arms with oracle inputs (+7.9 to +19.4) it is 284.9–296.4, straddling 288.4.
  - **The model-free reading.** Across all nine round-2 laws gp/ctl at W 288 is at most 0.937 (r ≥ 0.7 needs 0.95 there), flat over slow-leg shares 0.10–0.16. No law seen so far has come within 1.4 % of the line.
  - What separates every arm from the bound is not the split: at W 304 every arm runs 14–24 symbols of fast-leg queue above that leg's envelope, plus R = 35–46 (`offenv4.out`). The fluid model has no time structure for either.
- **The proposal** (§4): the toll is the law change with the fewest moving parts. It is one term on a measured queue wait; the window is no longer read; it adds one owed input, ŵ⁰.
  - ŵ⁰ is each leg's loop top 2(D + J). That is the same R̂ the round-2 oracle window used. A floor below it reads the harness's no-reordering hold as queue.
  - The model puts the toll at the split bound: W₉₅ 277.3 against FWX's 284.2.
  - It holds the fast leg's loop flat at ≈ 18.6 ms from W 256 to 304 while the slow share rises 0.09 → 0.15. That is the sentence's signature.
  - Its split no longer depends on T at W ≥ 256 (T 0.075–0.30: 277.1–279.5).
  - **Predicted measured W₉₅: 285.2–296.7, r ≈ 0.54–0.76, central 292.3 (r 0.62): PARTIAL, possibly REMOVES at the band's edge.** The model also put FWXT30 at the bound (277.4), and it measured 299.9; the gain over FWX is weak.
- **c1d is not shown unchanged.** Only its symmetric fixed point (P = ½) is. c1d's queue is sender dwell (paper §5.7: s ≈ 20–45 ms against ŵ ≈ 2–8 ms), which q does not read, so the toll removes c1d's load feedback. One-path cells (c2, c3) are unchanged by construction.
- **K05's recorded fix (B/x, the split done by the hand-off gate) is a different machine.**
  - On this gate-off machine, where the queue sits on the link, B/x reads only the local dwell, and the load term then prices nothing that moves: model W₉₅ 351.7, worse than main.
  - Under the gate, the admission is the toll's sharp limit on a sender-side queue, and the two compose (§4.4).

## 1. The sentence, the formula, its symbols and its shape

### 1.1 What the shipped law implements

```text
   shipped:   E_i = (I_i/W_i)·s_i + (½ + ε_i)·ŵ_i ,    c_i = E_i/ref + w_bw(δ)·r_i + V_i ,   P(i) ∝ exp(−c_i/T)
```

- **Its sentence** (K05 item 2): *the expected time for a symbol handed to leg i now to complete.* That is an arrival time.
- **Equalising arrival times across used legs** is Wardrop's first principle, the user equilibrium.
  - A symbol on a queued fast leg still arrives sooner than on the slow leg until the queue's wait reaches the one-way propagation gap.
  - So when the law builds c8's fast-leg queue it is doing what its sentence says. The spill queue is the law's equilibrium, not a malfunction.
- **The system optimum** minimises the total delay of all symbols, by equalising marginal rather than average costs (Beckmann, McGuire & Winsten 1956).
  - For a queue, the marginal cost of one more symbol is its own wait plus the wait it adds to the symbols behind it.
  - A self-optimising arrival joins a queue that the social optimum would keep shorter, and a toll of exactly that externality closes the gap (Naor 1969).
  - `sender-queue-law.md` §2.2 reaches the same conclusion for the sender's own queue from U = log x − δ·log d: a queue above what keeps the link busy buys no throughput **at any δ**. So the marginal sentence is δ-free, and no blend in δ is needed.
- **Which delay.** The sentence keeps the shipped one: the arrival (one-way) delay, the base's ½·ŵ.
  - At a static store the quantity that funds the queue is the residence (the full loop), and Little ties mean residence to the store.
  - The externality term is the same under either reading: a symbol in a FIFO delays the arrival and the residence of every later symbol by the same amount. Only the base would differ (ŵ against ½·ŵ), and changing the base is not proposed.

### 1.2 The sentence placement's cost must implement

*Each symbol goes to the leg where it costs the stream least: its own expected arrival there, plus the delay it adds to every symbol queued behind it on that leg. A leg that is not queueing costs its arrival; a leg that is costs its marginal delay, so the next leg is fed before the first one's queue grows.*

**The formula.** Only the load term changes; the base, ref, T, w_bw·r and V are the shipped ones.

```text
   E_i  =  q_i + λ̂_i·q_i²  +  (½ + ε_i)·ŵ_i
   q_i  =  (ŵ_i − ŵ⁰_i)⁺          λ̂_i  =  I_i / s_i
```

**The marginal-delay part, on one line.** For an M/M/1 queue with arrival rate λ and sojourn d = 1/(μ − λ), the delay one more arrival adds to the others is λ·∂d/∂λ = λ·d² (M/M/1 algebra, Kleinrock 1975). With the queue wait q in place of d it is λ̂·q². That drops the service time, ≤ 0.1 ms on leg 0 and ≤ 0.5 ms on leg 1.

| symbol | meaning | provenance |
|---|---|---|
| ŵ_i | quinn's packet-timed smoothed RTT of leg i (`wire_rtt`), already the base's input | measured (paper §5.7 table). Live on an idle leg (quinn's own traffic), so q_i does not freeze |
| ŵ⁰_i | leg i's queue-free wire RTT **at the rate it carries** | **owed**: no engine input holds it. quinn's `min_rtt` and BBR's RTprop are minima, below the mean under jitter |
| q_i | the queue wait a symbol handed to leg i now meets in the network | derived: (I2) of `sender-queue-law.md` §2.1 (echo = wire + B/x) with the network part ŵ − ŵ⁰. It omits the sender-side dwell (B/x and the rest of s − ŵ), 1.6 / 2.6 ms median on legs 0 / 1 here (§4.4, and c1d in §1.3) |
| λ̂_i | leg i's rate | measured: Little on the leg's own count. Honest only with E15's fix (`inflight-fix`). Round 2 read k₀ = I₀/(λ₀s₀) = 1.06–1.17, so λ̂₀ over-reads λ₀ by that factor |
| (·)⁺ | no negative wait | a clamp: **bind gauge owed** (the share of evaluations with ŵ_i ≤ ŵ⁰_i, per leg). See the rule-18 reading below |
| (½ + ε_i)·ŵ_i, ref, T, w_bw(δ)·r_i, V_i | unchanged | as shipped, with their recorded debts (K05: ε̂ under-read, the cold-r 10.0; K06: T = 0.15 underived, ref carries dwell) |

**The floor in the simulator.** The harness's legs delay each datagram one way by D + U[0, J), with no reordering within a leg (`sim_full_store.rs` header).
- So a datagram cannot overtake the one before it, and a leg's delay rises with its rate toward the top D + J: each datagram waits for the slowest one sent just before it. That hold is not a queue.
- **ŵ⁰ is therefore the loop top 2(D + J): 16.0 / 50.0 ms.** That is the R̂ round 2's oracle window already uses (152.6 = 9 538 × 16 ms; 95.4 = 1 908 × 50 ms).
- **The measured unloaded floors (15.4 / 43.8 ms, the round-2 W 192 cells with that leg idle) read the hold as queue.**
  - On the slow leg they charge a phantom toll of 11–55 ms at W 288–320 (`floor4.out`, second table), where the loop-top floor charges 0 (w₁ = 46–49 ms is the hold, not queue).
  - The model is insensitive to the choice at the split (W₉₅ 277.0–280.3 over five floor pairs, §4.1), but the toll's charge on round-2 ticks is not.

**The clamp, read as rule 18 requires** (`floor4.out`, loop-top floors):
- **Leg 1:** binds on 91–100 % of ticks at W ≤ 288 in every arm, and on 66–94 % at W 320. Over most of the range where the slow leg is being fed, its term is the constant 0.
  - That is the intended reading: the leg holds no queue there, so its marginal delay is its arrival. The term's shape shows only where the slow leg queues (W ≥ 320).
  - It is still a degenerate-range finding and owes a ledger verdict. The proposed verdict: "binds because q is 0 by definition below the leg's top; the gauge must read < 0.5 wherever s₁ exceeds 2(D+J) + dwell".
- **Leg 0:** binds on 45–59 % of ticks at W 192 and 4–19 % at W ≥ 256.

**What the formula drops.** The window W_i is no longer read by placement. K01's dishonest window leaves the price (Copa at `MAX_CWND` on 75–90 % of pinned VM ticks), and its seat moves to ŵ⁰.

### 1.3 Shape, read before any number

- **Units.** q in s; λ̂·q² is [1/s]·[s²] = s. E_i in s; c_i = E_i/ref dimensionless, as shipped.
- **Order in N.** Per leg: E_i reads only leg i's state. The only cross-leg quantity is ref = min_j s_j, unchanged from shipped. Evaluation is O(N).
  - **N = 1:** P = 1 whatever E holds (the softmax over one candidate). c2 and c3 are unchanged by construction. The `[ETA]` stamp reads the same E (`place_e`, one seat), so the stamp gauge changes at N = 1 too. The stamp feeds only gauges and the default-off X_i (§5.7), so no behaviour changes.
  - **N = 2, equal legs:** equal states give equal costs, so P = ½. Each c_i rises strictly with its own load wherever q_i > 0 (∂E/∂q = 1 + 2λ̂q > 0; ∂E/∂λ̂ = q² ≥ 0), so the one-crossing argument of §5.7 "Fixed point, c1d" still gives one fixed point, at ½.
  - **c1d itself is not shown unchanged.** Paper §5.7 records c1d's legs at s ≈ 20–45 ms against ŵ ≈ 2–8 ms: its queue is sender dwell, which q_i does not read.
    - There q_i ≈ 0 on both legs. The load term is ≈ 0 and the split is held at ½ by symmetry only, with no load feedback. The shipped term's feedback came through s (the dwell) and I.
    - The toll does not bring back the frozen-base lock-out: ŵ does not freeze. But it removes the water-filling against a transiently slower leg or receiver.
    - What would show c1d: a c1d-shaped cell whose queue sits in the sender. Round 3's equal-leg arm is link-queued under quinn's BBR and cannot.
    - What would fix it: the composed wait q_i = B_i/x̂_i + (ŵ_i − ŵ⁰_i)⁺ of §4.4, which needs B on the default path (K11). Reading q from the echo s instead would price the dwell, but s freezes on an idle leg (§5.7's idle constraint). Not proposed.
  - **N = 3:** adding a leg adds one cost and changes no other leg's cost (except through ref, as shipped). Absolute anchor: c8's two legs plus a copy of the slow leg, fast queue 0.5 ms (state B of §6), gives P = (0.96244, 0.01878, 0.01878). The two copies split about what one slow leg took at N = 2 (0.01914): the toll has no path-count term.
- **Monotone** in each leg's own queue and rate, but not strictly monotone in I_i at q_i = 0. The shipped test `place_shifts_monotonically_with_load` sweeps in_flight at zero queue and asserts a strict shift: it pins pipe-occupancy pricing, the thing this law retires (§6).
- **Continuity.**
  - In δ: E takes no δ, so c_i − w_bw(δ)·r_i is bit-identical at every preset and at ±2 %.
  - In ρ: not read.
  - Across rate crossings: when one leg's rate passes another's, nothing changes form.
  - At the floor: E is continuous, with a kink (slope 0 → 1) at ŵ = ŵ⁰. It is a clamp, not a branch, and it is gauged.
- **No branch** on a hint, δ, ρ, the path count, or a derived bit. No new constant: the M/M/1 form has none, and ŵ⁰ is an input (owed), not a tuned number.
- **Idle.** The toll part is exactly 0 at I_i = 0 (λ̂ = 0). The wait q_i is not 0 at idle: an idle leg with a live network queue (cross traffic) pays it. §5.7's idle constraint was written against a frozen s_i, and ŵ does not freeze.
- **Gain.** At c8's fast leg (λ̂ ≈ 10⁴/s) the toll's slope is 1 + 2λ̂q ≈ 41 at q = 2 ms, against about 1–2 for the excess form. With T·ref ≈ 3 ms that is ≈ 14 nats per ms of queue (state C of §6: P(slow) = 1 − 2·10⁻⁵ at 2 ms).
  - **This is a risk the static model cannot see.** A high-gain price on an RTT-lagged, EWMA-smoothed input can oscillate between legs. Round 3 carries an oscillation readout and falsifier (§5.6).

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

Substitute the honest inputs into the shipped term: I_i = k_i·λ_i·s_i, and W_i = λ_i·R̂_i (the oracle is the queue-free pipe):

```text
   (I_i/W_i)·s_i  =  k_i · s_i² / R̂_i
```

- **On the fast leg the queue is read twice** (through I and through s). The term is ≈ 1.08·s₀²/16 ms: 26–42 ms at W 256–336.
- **On the slow leg** it is ≈ (λ₁s₁ + a₁)/95.4 × s₁ (a₁ = 11–16 symbols of the fixed count above λ₁s₁): the leg's own RTT times its fill. It is 22–38 ms as soon as the leg is fed, and it rises with its share.
- So feeding the slow leg raises its own price almost as fast as queueing raises the fast leg's. L1 − L0 ≈ −4 ms, and D stays at 8.7–9.5 ms, which is M's value (8.5–10.7).
  - FW's share curve sits on M's (0.077 against 0.059 at W 288), and its W₉₅ (318.7) is not separated from M's: LEAVES, as registered.
- **The pricing error is pipe occupancy charged as wait.** A leg carrying exactly its pipe pays a full extra loop. That is §3.4's reading of round 1, here checked on every cell.

### 2.3 The excess form removes part; MW lands in the same place by accident

- **FWX:** ((I − W)⁺/W)·s drops the pipe from both legs.
  - **On the slow leg the clamp binds at 0** on ≥ 86 % of ticks up to W 304 (the leg-1 excess is positive on 0–14 % of LATE ticks at W 192–304, `reg7.out` §5.11 readout). So over the deciding range the slow leg's load term is the constant 0: **a rule-18 finding, the term is degenerate over its operating range.**
  - On the fast leg the term is the queue's wait times (1 + q/R̂₀), plus a standing charge from the count's k₀ = 1.07–1.11 above the oracle (≈ 2 ms at zero queue). L0 = 6.4–12.2 ms.
  - D falls to 6.1–7.6 ms: the slow leg is fed at a smaller fast-leg queue (s₀ 20.5 against 22 ms at W 288).
- **MW:** main's count reads the slow leg at 0.15–0.18× its outstanding at W 192–336 (`reg7.out` count witness). L1 is 4–7 ms where FW's is 28, while the fast leg pays 13.5 ms. D = 6.2 ms, FWX's value.
  - The under-read removes the slow leg's pipe charge, which is what the excess form does on purpose. That is the reading behind D5 (FWX − MW = 0.4, not separated).
  - It also explains §7's reviewer note. The count fix restores the slow leg's pipe charge, so under the shipped form it cancels the honest window's gain. Only with the form changed (FWX) does the honest count stop costing.

### 2.4 Temperature does not remove it

T sets the softmax's width: T·ref = 3 ms at 0.15, 6 ms at 0.30, 11 ms at 0.60. It raises the slow leg's share at **every** load.
- **MWT60 at W 192:** S = 0.160 while the fast leg runs at λ₀ = 6 772/s with s₀ = 16 ms, far below its link; the slow leg carries 1 287/s at 48 ms.
  - At a static store each unit of rate on the slow leg costs about 3× the store of one on the unsaturated fast leg (48 against 16 ms of residence). So gp/ctl falls to 0.716 (FWX: 0.810).
- **At the crossing, goodput is flat in the split.** At W 304, gp/ctl is 0.948–0.957 across MW, FWX, MWT30, FWXT30 and FWXT60, with S from 0.113 to 0.164.
  - Hotter T moves the split along that flat top and adds the low-W loss above, so W₉₅ cannot fall by T.
  - At 0.60 the split is pinned near the slow leg's capacity share at every W (0.160–0.173), and the fast leg runs below its link up to W 336 (λ₀ 8 472/s at W 288). gp/ctl at W 288 is 0.891, and W₉₅ rises to 319.
- **The price is not saturation-aware.** It feeds the slow leg in proportion to a fixed cost gap, whether or not the fast leg has room.

### 2.5 What holds "the rest"

- **The propagation price.** Under FWX, G = 13.8–14.9 ms; at the loop tops, (½+ε)·(50 − 16) ≈ 17 ms.
  - The softmax needs T·ref·ln((1−S)/S) ≈ 6.4–6.9 ms for S ≈ 0.10–0.12.
  - So the fast leg must carry ≈ 8 ms of queue **charge** before the slow leg reaches that share.
  - Under the excess form that charge is ≈ (1 + q/R̂)·q plus the 2 ms count offset, so q₀ ≈ 4–5 ms: ≈ 40–50 symbols of store at 9 600/s.
- **It is not the softmax as such.** The softmax only converts the gap into a share. At any T the queue charge needed is G − T·ref·ln(…), and T cannot rise past ~0.3 without the low-W loss of §2.4.
- **It is not a loop on the srtt input, but the input does read the fast leg's own queue,** three times:
  1. **In the load term** (s₀, and through Little I₀). That is negative feedback: the cost rises with the queue (∂c₀/∂q₀ > 0, §5.7's one-crossing argument).
  2. **In ref = min s = s₀.** T·ref grows with the fast queue (MW: 2.85 → 3.30 ms from W 256 to 336). That **softens** the softmax and feeds the slow leg sooner: its sign helps, and it does not hold the queue.
  3. **In the base, through ŵ₀:** half the queue is charged as arrival.
  - None is a positive loop. The queue is priced, but at a gain of 1–2 per ms against a ≈ 15 ms gap. A law reading its own queue is what a congestion price must do; the defect is the size of the price, not the read.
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

**It fails.** It gets the direction of T wrong (predicted better, measured worse), and its MW residual is +26. Two structural causes are visible in `cells4.out`:
- **The slow leg has no cap and no queue in fluid3** (s₁ fixed at 47 ms). Measured λ₁ tops out at 1 890/s, and s₁ climbs to 54–80 ms near it (MWT60: 48 → 79.5 ms over W 192–448). fluid3's hot-T points sit above the slow leg's link ('*') and were still summed into its W₉₅.
- **The fast leg in fluid3 has a hard knee** (16.5 ms up to L₀, then a free queue). Measured s₀ rises before λ₀ saturates: 17 ms at 9 100/s, 19 at 9 540, 20.8 at 9 800.

### 3.2 fluid4: a measured plant, and the law at the median state

`fluid4.py` keeps fluid3's closure (the softmax plus Little at a static W; goodput = (λ₀ + λ₁)/C) and changes the plant.
- **Each leg's echo RTT is read off its measured delay-rate envelope.** That is the least echo RTT at which the simulator has carried that rate, over all 90 round-2 cells at W ≤ 448 (`cells4.out`). It is piecewise linear between corners and infinite past the largest carried rate (9 889 and 1 890/s).
- **Inputs, all measured on round 2:**
  - C = 11 319/s (gp/ctl = (λ₀ + λ₁)/C within ±0.01 on 83 of 90 cells, worst −0.034);
  - R = 38 (sensitivity 35/42);
  - local dwell s − ŵ = 1.6 / 2.6 ms;
  - counts k₀ = 1.08, a₁ = 15 (fixed); 0.53 / 0.17 (main count, window arms); 0.50 / 0.20 (M; its Copa windows 620 / 1 300 are round 1's `scw` medians, not re-taken);
  - floors 16.0 / 50.0 ms (§1.2).

**The check before any proposal:** reproduce all nine round-2 arms, including W₉₅ getting worse at T 0.60, and round 1's four.

- **The law side passes.** Model share / measured share is 0.91–1.32 over all 54 cells at W 256–336 of the nine arms (`fit4.out`); the T 0.30 and 0.60 arms read 0.91–1.02. Model s₀ is within +0.4 / −1.4 ms of the measured, mostly below.
- **The plant side is optimistic on every arm.** Model W₉₅ (`fluid4.out`, R 38 [35, 42]) against measured:

  | arm | fluid4 W₉₅ | round 2 measured, residual | round 1 post hoc, residual |
  |---|---|---|---|
  | M | 309.1 [306.1, 313.1] | 324.8, +15.7 | 319.4, +10.3 |
  | MW | 281.1 [278.1, 285.1] | 298.8, +17.7 | 289.0, +7.9 |
  | F | 292.1 [289.1, 296.1] | 322.2, +30.1 | 316.9, +24.8 |
  | FW | 299.3 [296.3, 303.3] | 318.7, +19.4 | 312.6, +13.3 |
  | FWX | 284.2 [281.2, 288.2] | 299.2, +15.0 | — |
  | MWT30 | 278.5 [275.5, 282.5] | 305.4, +26.9 | — |
  | MWT60 | 280.4 [277.4, 284.4] | 319.0, +38.6 | — |
  | FWXT30 | 277.4 [274.3, 281.4] | 299.9, +22.5 | — |
  | FWXT60 | 278.0 [275.0, 282.0] | 304.3, +26.3 | — |

  - The residual is +7.9 to +38.6 and always positive.
  - The model does not reproduce the ordering at the hot-T arms: it puts MWT60 near MW, and MWT60 measured 20 worse. **So fluid4 fails the check.** Its W₉₅ is a lower bound with a law-dependent offset, not a prediction. Its shares are predictions.

**Where the offset sits** (`offenv4.out`). Store at the crossing cells: W = pipe on the envelopes + off₀ (fast-leg queue above its envelope) + off₁ (slow leg likewise) + R.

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
- It is queue at a given mean rate, so it comes from the time structure, which a fluid model does not hold. Candidates, not located here:
  - the producer's hand-off batches (25.6 datagrams per hand-off on c8 leg 0, `sender-queue-law.md` §2.3, ≈ 2.6 ms of that leg's service);
  - quinn BBR's pacing-gain cycle;
  - per-tick oscillation of the split.
- R (35–46) is not placement's either.

### 3.3 The split-only bound, and why nothing is certified at r ≥ 0.7

- **The bound.** The best split at every W, with both legs on their envelopes, gives W₉₅ = **277.0** [274.0 at R 35, 281.0 at R 42] (`fluid4.out`).
- **Adding the residual.** With the residual of the T 0.15 arms whose inputs were oracles (MW, FW, FWX in round 2; MW, FW in round 1: +7.9 to +19.4) it is **284.9–296.4**, r 0.54–0.77. With all 13 residuals it is 284.9–315.6.
- **r ≥ 0.7 needs W₉₅ ≤ 288.4.** That is 10.8 below FWX, about 1 ms of fast-leg loop. It lies inside the band, so the model certifies neither "reachable" nor "unreachable".
- **The smallest residual is not a floor for a new law.** The envelope is the minimum of the same data, and a law with a different time structure could run nearer it.
- **The model-free statement stands on its own.** Across all nine round-2 laws gp/ctl is at most 0.937 at W 288 (MW) and 0.957 at W 304 (FWX), flat over S ∈ [0.10, 0.16] (§2.4). r ≥ 0.7 needs 0.95 at W 288.
  - So no law seen so far has come within 1.4 % of the line, and no split it chose moved the off-envelope queue or R.
  - Whether a high-gain price changes the time structure is open; round 3 measures it (§5).

## 4. The proposal: the marginal-delay load term (the toll)

### 4.1 Why this one

- **Fewest moving parts.**
  - It changes one term of E; the base, ref, T and the burden stay.
  - It removes one dishonest input from the price (the window) and adds one owed input (ŵ⁰).
  - It keeps the count (via λ̂), which needs E15's fix, as every honest-input arm did.
- **It implements §1.2's sentence.** Only under that sentence is "feed the slow leg before the fast leg queues" the equilibrium rather than a tuning outcome.
- **Every alternative the model ranks is worse or degenerate** (`fluid4.out`, R 38):

| law (fixed count, oracle inputs) | model W₉₅ | comment |
|---|---|---|
| shipped (FW) | 299.3 | pipe occupancy on both legs (§2.2) |
| K05's B/x on a link-queued leg (load term ≈ 0) | 351.7 | only ½ŵ prices the queue |
| honest wait, no toll: q + (½+ε)ŵ | 301.0 | the arrival-time law with honest parts: Wardrop, gain 1.5 per ms |
| excess form (FWX) | 284.2 | gain ≈ 2 per ms (q·(1+q/R̂) plus the count offset); slow-leg term degenerate |
| **toll, floors 16.0 / 50.0** | **277.3** | at the split-only bound (277.0) |
| toll, T 0.075 / 0.30 | 277.1 / 279.5 | the split no longer depends on T at W ≥ 256: the "split does not need T" half of K06's host-cell prediction, in the model. Its other half (the share at the capacity share) is a different cell and is not claimed |
| toll, floors 15.4/43.8, 16.0/43.8, 15.0/50.0, 16.0/52.0 | 277.8, 277.0, 280.3, 277.3 | the split is insensitive to the floor within ±1 ms of the top; a fast floor 1 ms low (15.0) feeds the slow leg too early (S 0.155 at W 288) |

- **"Honest wait, no toll" is worse than FWX,** though it is the honest arrival time. That is the clearest sign the sentence, not the inputs, is at fault. FWX beats it only through two dishonesties that raise its gain: s/R̂ and the count offset.

### 4.2 What it is predicted to do (fluid4 state, `fit4.out`)

| W | 224 | 256 | 272 | 288 | 304 | 320 | 336 |
|---|---|---|---|---|---|---|---|
| S, toll | 0.036 | 0.091 | 0.117 | 0.136 | 0.153 | 0.160 | 0.161 |
| S, FWX | 0.029 | 0.067 | 0.087 | 0.108 | 0.123 | 0.136 | 0.143 |
| s₀ ms, toll / FWX | 18.3 / 18.4 | 18.5 / 19.4 | 18.5 / 19.8 | 18.6 / 20.1 | 18.6 / 20.5 | 19.1 / 20.8 | 20.0 / 21.8 |
| fast queue above 16.5 ms, symbols, toll / FWX | 16 / 18 | 18 / 28 | 19 / 32 | 20 / 35 | 20 / 39 | 25 / 42 | 34 / 52 |

- **The sentence's signature:** under the toll the fast leg's loop stays at 18.5–18.6 ms from W 256 to 304 while the slow share rises from 0.091 to 0.153. Under FWX the loop rises 19.4 → 20.5 ms over the same cells.
- **Measured W₉₅ predicted 285.2–296.7**: the model's 277.3 plus the oracle-input residuals +7.9 to +19.4. That is r 0.54–0.76; central, at FWX's round-2 residual, 292.3 (r 0.62).
- **The gain over FWX is weak.** The model's −6.9 against FWX is the same size as its −6.8 for FWXT30, and FWXT30 measured +0.7.

### 4.3 What it does not do, and its risks

- **It is not certified at r ≥ 0.7 (§3.3).** It is proposed as the law with the right sentence. If round 3 shows r ≥ 0.7, part of that will be the toll's gain moving the off-envelope queue, which the model cannot predict.
- **ŵ⁰ is owed.**
  - The engine has only minima (quinn `min_rtt`, BBR RTprop), which sit below the mean under jitter, and on a no-reordering link the right floor depends on the rate (§1.2).
  - The toll magnifies a floor error by 1 + λ̂q. With the measured unloaded floors it would charge the slow leg 11–55 ms of hold at W 288–320 (`floor4.out`).
  - Not shippable until an honest floor exists. The same seat stood empty in the excess form (the honest window, K01).
- **Gain and lag (§1.3).** Oscillation is possible; round 3 gauges it and carries a falsifier.
- **c1d (§1.3).** The load feedback is lost where the queue is sender dwell.
- **Tests that pin the old sentence.** `place_shifts_monotonically_with_load` and `place_backlog_waterfills_proportional_to_capacity` assert pipe-occupancy pricing (a strict response to in_flight at zero queue; fill ∝ cwnd). A build must rewrite them. That is an owner decision, recorded here, not done silently.

### 4.4 Against K05's recorded fix (I/W → B/x, under the hand-off gate)

This is a comparison by formula and scope; the extracts carry no B.
- **K05's load term is E_i = B_i/x̂_i + (½ + ε̂_i)·ŵ_i**, B_i the sender's staged backlog. Under the gate, B_i ≤ β_i, so the term is at most L_i ≈ 4–7 ms. The split is done by the gate's admission (hand to leg i only while B_i < β_i), not by the price: on the gate rows the slow-leg share is 0.164 (`store-coupling.md` R1.4).
- **On this machine (gate off, quinn BBR, queue on the link) it reads the local dwell** (s − ŵ: 1.6 / 2.6 ms on legs 0 / 1) and prices almost nothing that moves. That is the "load term 0" row of §4.1: 351.7, worse than main.
  - K05 itself records B ≈ 1 where the queue sits on the link (c8 BASE leg 1).
  - So K05's fix is a gate-on result and does not transfer to the price on the gate-off machine.
- **Under the gate the two compose rather than compete.** The admission B_i < β_i is the toll's sharp limit (T → 0, infinite gain) on a **sender-side** queue; the toll's q_i is the **network** part, ŵ − ŵ⁰.
  - A sender with the gate and the toll would price q_i = B_i/x̂_i + (ŵ_i − ŵ⁰_i)⁺. That is also the form that would restore c1d's load feedback (§1.3). Not derived here.
- **Moving parts.**
  - K05's route needs the gate (β_i from R_i, and L_i with the owner timer τ̂_o, ℓ̂ and p̂), `bbr_rs` so that the queue sits in the sender, and B on the default path (K11).
  - The toll needs one term and one owed input.
  - Both leave the fast leg a residual: the gate's reserve β₀ ≈ 63 datagrams (B averages ≈ batch/2 ≈ 13); the toll's off-envelope queue.

## 5. Simulator round 3 (specification for registration; not registered, nothing run)

### 5.1 The seam and the binaries

- **The seam:** `test_seams::place_toll`, on the existing seam line of `path.rs:443` so that no line moves; test-seams builds only.
  - `RWM_TEST_PLACE_FLOOR=<ŵ⁰₀>,<ŵ⁰₁>` (ms) replaces the load term by q_i, with q_i = (ŵ_i − ŵ⁰_i)⁺ and ŵ_i the `wire` argument.
  - `RWM_TEST_PLACE_TOLL=1` adds λ̂_i·q_i², with λ̂_i = in_flight/srtt.
  - The base (½ + ε)·ŵ is unchanged.
  - Witness line: `[PQSEAM] floor=<list> toll=<0|1> p<i>=<q>0>/<calls> t<i>=<toll>0>`.
- **Binaries.**
  - **m** = github/main (`2f6a2067`, which already carries the window and excess seams) plus the toll seam. It runs arm M.
  - **f** = `b2193de6` (on `github/sim-c8-honest-inputs-fix`: round 2's main plus `inflight-fix` plus the seams) with the toll seam merged in. It runs every other arm.
  - Between `02cf9213` (round 1's fidelity ref) and main, `raptorpath/src` differs only in `test_seams.rs` and the seam line, so witness I can pass.
  - Fresh target volumes. The identity rows run on the very binary that ran the grid (round 2's §7 deviation: a rebuild was not byte-reproducible).

### 5.2 Arms, cells, seeds

| arm | binary | env | load term | T |
|---|---|---|---|---|
| M | m | none | shipped (I/W)·s, main's count, Copa | 0.15 |
| FWX | f | `RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1` | excess (round 2's law, replication) | 0.15 |
| FWQ | f | `RWM_TEST_PLACE_FLOOR=16.0,50.0` | q (honest wait, no toll: attribution) | 0.15 |
| **FWT** | f | `RWM_TEST_PLACE_FLOOR=16.0,50.0 RWM_TEST_PLACE_TOLL=1` | **q + λ̂q² (the proposal)** | 0.15 |
| FWT30 | f | FWT's + `RWM_PLACE_T=0.30` | toll | 0.30 |
| EQ-FWX, EQ-FWT | f | FWX's / FWT's, plus `FS_LEG1` = leg 0's parameters (`100,2,6,0.0253,1250000,6.3`) | equal legs (link-queued; a symmetry check, **not** c1d, §1.3) | 0.15 |

- **N = 1** is not run: `sim_full_store` builds two legs. The N = 1 claim rests on the formula (§1.3) and the pin of §6.
- **Cells.**
  - Static W ∈ {192, 224, 256, 272, 288, 304, 320, 336, 384, 448} (`RWM_STORE_PATH_POOL` = W/2) for the five base arms, plus W 2048 for M and FWX (the control).
  - W 320 for the EQ arms.
  - The grid brackets the predicted band (285.2–296.7), the r ≥ 0.7 region (≤ 288.4) and the low-W cost (W 192).
- **Seeds.** 301–310 for every arm and cell. Fresh: 42, 7, 11, 101–108, 201–216, 221–224, 231–244 and 999 are used.
  - **Fixed n = 16** for M, FWX and FWT at W 272–336, and for M and FWX at W 2048 (seeds 311–316), registered now and not triggered by voids.
  - Top-up seeds 321–324, one round, at any cell where an arm has n < 8, for every arm in that cell.
- **Rows:** 5 × 10 × 10 + 2 × 10 (W 2048) + 3 × 5 × 6 + 2 × 6 (W 2048 extension) + 2 × 10 (EQ) + 2 identity = 644. About 1.4 h at round 2's 7.7 rows/min. No VM.

### 5.3 Void classes, in order, applied before any scored field is read

1. **NO_DATA:** `[FS] outcome` ≠ `client_ok`.
2. **LOST-PATH (named, row level, new).** Either of:
   - `[FS] outcome=virtual_limit` with leg 0's `sp` frozen (round 1's class);
   - a completed row whose LATE `[DIAG] win=O/C` reads C = W/2 on consecutive ticks spanning ≥ 2.0 s. That is one 2 s report tick, the cadence of the dead-path check (`net/tasks/report.rs`): the pooled cap counting one live path (round 2 §6.6).
   - Decided from those fields alone. The row is void in every field, counted per arm and reported. It is not retried (deterministic per seed) and is never a cell void.
   - **Dry run on the round-2 tree** (`voids5.py` → `voids5.out`): the class takes 37 static rows. Afterwards **no** static-store witness failure is left, so the cell-void rule can no longer be reached by the halving.
3. **STALL by kind** (`stall2.py`, unchanged from round 2 §5.3): late voids the row; pre voids its goodput fields.
4. **The static-store witness** on the survivors (C = W on ≥ 95 % of LATE ticks, W ≤ 448). A failing row is void; more than one in a cell voids the cell.
5. **n per cell and per field ≥ 8**, else that field is unscoreable in that cell.

### 5.4 Witnesses (an arm whose witness fails is UNSCOREABLE)

- **R (release identity):** `cargo build --release -p raptorpath` at both new refs gives the same `raptorpath` sha256 as at their bases (`2f6a2067`, `b2193de6`). Checked before any row.
- **I (identity rows):**
  - M W 320 s42 on m is byte-equal (`-c.log`) to the fidelity row.
  - FWX W 320 s201 on f has client `[DIAG]` lines equal to round 2's FWX W 320 s201 row (the new seam unset is inert).
- **Seams.**
  - `[PWSEAM]` and `[PXSEAM]`: on for FWX, off elsewhere, as round 2.
  - `[PQSEAM]`: on for FWQ, FWT and FWT30, with q > 0 on leg 0 in ≥ 5 % of calls at W ≥ 288, and (FWT, FWT30) toll > 0 likewise; `floor=-` and calls = 0 elsewhere.
- **T echo, gate-off, count fix:** as round 2 (`[PTSEAM]`, `[GATES] RWM_HOFF_GATE=0`, k₀ in 0.9–1.3 on the f arms).
- **Control pool:** the median goodput of every goodput-valid W 2048 row of **M and FWX** (16 seeds each), locked now, needing n ≥ 24. The toll arms are left out, as round 2 left out its untested law: at W 2048 the fast leg runs near 100 ms, where the toll's behaviour is unknown.

### 5.5 Scores and decision lines

- **Primary score: W₉₅** against the pooled control, with r(X) = (W₉₅(M) − W₉₅(X))/(W₉₅(M) − 272.8) and a joint bootstrap (2 000 resamples, seeded).
  - Verdicts are by round 2's `score3.classify`: REMOVES needs r ≥ 0.7, a lower bound > 0.3 and W₉₅ ≤ 313.7.
- **Secondary, scored as mechanism predictions (§5.6):** the share curves S(W), s₀ and s₁.
- **"Not separated"** throughout means the 90 % bootstrap interval of the difference contains 0.
- Every line reads only the arms it names, and a NOT-DECIDED never falls through.

| line | reads | statement |
|---|---|---|
| D1 | FWT, FWX | W₉₅(FWT) − W₉₅(FWX): wholly < 0 **THE TOLL NEEDS LESS STORE THAN THE EXCESS FORM**; wholly > 0 **MORE**; else **NOT SEPARATED** |
| D2 | FWT | REMOVES / PARTIAL / LEAVES the spill queue (the marginal-delay law, honest count, oracle floor) |
| D3 | FWQ, FWT | W₉₅(FWQ) − W₉₅(FWT) wholly > 0: **THE EXTERNALITY TERM DOES IT** (not the honest wait); else NOT SHOWN |
| D4 | FWT, FWT30 | W₉₅ not separated, **and** \|S_FWT30 − S_FWT\| ≤ 0.01 at W 256–336 (twice round 2's per-seed share spread of ±0.005): **THE SPLIT DOES NOT NEED T** on this machine; else T STILL MATTERS |
| D5 | EQ-FWX, EQ-FWT | both shares' intervals inside 0.50 ± 0.03 (§38's share clause), and the goodput ratio EQ-FWT/EQ-FWX not separated from 1: **EQUAL-LEG SYMMETRY HOLDS**; else it fails |

### 5.6 Predictions (registered with their source; scored three-way: HOLDS / REFUTED / NOT SHOWN)

| # | prediction | source | refuted if |
|---|---|---|---|
| P-rep | W₉₅(M) in 318.7–336.5 and W₉₅(FWX) in 296.6–306.5 (round 2's intervals); shares within max(0.008, 15 %) of round 2 at ≥ 5 of 7 cells | round 2 | an interval wholly outside, or ≥ 3 cells outside |
| P-S | S_FWT/model in 0.80–1.35 at W 256, 272, 288, 304, 320 (model 0.091, 0.117, 0.136, 0.153, 0.160) | fluid4's law side (round 2: 0.91–1.32) | ≥ 3 of 5 outside |
| P-order | S_FWT > S_FWX at W 256–304, and S_FWQ < S_FWX at W 256–320 | fluid4 | the opposite shown at any of them |
| **P-flat** (the signature) | s₀,FWT(304) − s₀,FWT(256) ≤ 1.0 ms (model 0.1), while s₀,FWX(304) − s₀,FWX(256) ≥ 1.5 ms (round 2: 2.0) | fluid4, §1.2's sentence | FWT's rise > 2.0 ms |
| P-q | s₀,FWT(304) < s₀,FWX(304), s₀,FWT(304) in 18.5–20.0 ms (model 18.6, plus round 2's 0 to +1.4 ms model offset) | fluid4 | the difference wholly ≥ 0, or s₀,FWT(304) > 21 ms |
| P-W | W₉₅(FWT) in 285.2–296.7 (r 0.54–0.76): PARTIAL or REMOVES at the edge; W₉₅(FWQ) in 308.9–320.4 | fluid4 + the oracle-input residuals (+7.9 to +19.4) | the interval wholly outside |
| P-D1 | NOT SEPARATED or FWT < FWX (model −6.9; weak, §4.2) | fluid4 | FWT > FWX (wholly) |
| P-T | D4 holds; at W 192, S_FWT30 ≈ 0.047 against S_FWT ≈ 0.003 (the toll is 0 at low load, so T still spreads there) | fluid4 | D4 fails |
| P-EQ | D5 holds | formula (§1.3) | D5 fails |

**Registered readouts (not scored):**
- off₀ and R at W 288–320 per arm (`offenv4.py` on the new cells);
- **the oscillation readout:** per row, the standard deviation of the per-tick share (from `[C8CONV-S]` deltas) and s₀'s p90 − p50, at W 288–320;
- the `[PQSEAM]` clamp bind fraction per leg and W (rule 18; expected ≥ 0.9 on leg 1 at W ≤ 288, §1.2);
- gp/ctl at W 192.

**Falsifier of the form:** the oscillation readout of FWT above FWX's (interval wholly above 0) at every W 288–320 while P-W fails high. That would mean the gain is too high for its lagged input, and the form needs a dynamic term before any build.

## 6. Tests for a build (the seam round needs none beyond witness R)

All are absolute, at T = 0.15 and ε = 0 unless stated, in the shapes `scheduler/tests.rs` already uses (`set_rtt`, `prob_of`). Floors are 16.0 / 50.0 ms.

**Like K05's after review, these are build specs.** None compiles on main: each needs the floor input ŵ⁰, which main's scheduler does not hold. Each is marked by what it would read on main's term, (I/W)·s.

1. **`place_toll_prices_wait_plus_externality`** (red: main reads (I/W)·s). ŵ = ŵ⁰ + 2 ms, I = 200, s = 20 ms → load term 2 + 10 000 × 0.002² s = **42.0 ms ± 0.1 %**.
2. **`place_toll_is_zero_without_queue`** (red). ŵ ≤ ŵ⁰ → load term exactly 0 whatever I and cwnd hold (main: (I/W)·s > 0), and the clamp gauge increments by one per evaluation.
3. **`place_toll_c8_anchor`** (N = 2, red at B and C; leg 1 at s = 46, ŵ = 43.4, I = 0 in all three):
   - (A) leg 0 at s = 16.5, ŵ = 15.0, I = 171 (no queue): P(1) = **0.0032129**;
   - (B) leg 0 at s = 17.6, ŵ = 16.5, I = 180: P(1) = **0.0191370**;
   - (C) leg 0 at s = 19.1, ŵ = 18.0, I = 200: P(1) = **0.9999813**.
   - Each ± 1 % relative (C: 1 − P(1) within ±1 %).
4. **`place_toll_three_legs_no_count_term`** (N = 3, B plus a copy of leg 1; red): P = (0.962445, 0.018778, 0.018778) ± 1 %.
5. **`place_toll_single_leg_is_identity`** (N = 1; a pin, which main also passes): P = 1 at q = 0 and at q = 5 ms with I = 10 000.
6. **`place_toll_equal_legs_split_half`** (N = 2; a pin): identical states at any q give P = 0.5 exactly.
7. **`place_toll_is_not_a_dial`** (a pin; extends `scheduling_weights_are_the_dial_not_a_mode`): c_i − w_bw(δ)·r_i is bit-identical at Bulk, Auto and Realtime and at each ±2 %; there is no ρ input.
8. **Rewritten, not deleted** (owner decision, §4.3):
   - `place_shifts_monotonically_with_load` becomes strict in ŵ above the floor and non-decreasing in I;
   - `place_backlog_waterfills_proportional_to_capacity` becomes the marginal-cost fixed point (equal marginal E at the split).

## 7. Files (`docs/derivations/place-load-law/`)

- `mktree.py`: builds the round-2 scoring tree (§7's replacement applied) from `r2-extract.txz` (sha256 `adf24f70…205743d`) and `r7-extract.txz` (`3e8b1c5d…3f20cb`) into an empty directory; 2 336 files.
- `cells4.py` → `cells4.out`: per-cell medians (rates, RTTs, counts, gp/ctl, R) under `score3.load`'s voids.
- `decomp4.py` → `decomp4.out`: the cost gap term by term (§2.1), with the per-tick softmax and the leg-wise excess bind share.
- `fluid4.py` → `fluid4.out`: the model (§3.2), its round-1 and round-2 residuals, the candidates (§4.1), the split-only bound (§3.3).
- `fit4.py` → `fit4.out`: the model's shares and s₀ against round 2, and the state per W for the round-3 arms (§4.2).
- `offenv4.py` → `offenv4.out`: the store at the crossing cells split into envelope pipe, off-envelope queue and R (§3.2).
- `floor4.py` → `floor4.out`: the toll's clamp and its open-loop charge on round-2 ticks, at the loop-top and the measured unloaded floors (§1.2).
- `voids5.py` → `voids5.out`: round 3's void order dry-run on round 2 (§5.3).
- **Run:**
  - `python -I mktree.py <dir>`;
  - then `python -I cells4.py <dir> > cells4.out`, and `decomp4.py`, `floor4.py` and `voids5.py` likewise;
  - `python -I fluid4.py > fluid4.out`;
  - `python -I fit4.py cells4.out > fit4.out`;
  - `python -I offenv4.py cells4.out > offenv4.out`.
- `fluid3.py` is unchanged.

**References.**
- M. Beckmann, C. B. McGuire, C. B. Winsten, *Studies in the Economics of Transportation* (1956): the system optimum as the equilibrium under marginal-cost prices.
- P. Naor, "The regulation of queue size by levying tolls", *Econometrica* 37 (1969).
- L. Kleinrock, *Queueing Systems*, vol. 1 (1975): the M/M/1 sojourn time.
- J. G. Wardrop, "Some theoretical aspects of road traffic research" (1952): the user equilibrium.
