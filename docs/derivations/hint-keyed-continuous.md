# hint-keyed-continuous: the five preset-keyed engine behaviours as functions of the dials

Roadmap node `model-fix-hint-keyed-paths` (ledger S08, S09, K01's `queue_target_mult`, and the s51-design P6
symbol-size site, which has no ledger row). Base: main `f5b86db9`. Docs only, no engine change, no VM contact.
Companion: `burst-bound.md` (F03). The two derivations share one quantity, the sender hold allowance
τ_h(δ) = q(δ)·RTprop_min; §4.3 uses it.

## 0. Result

| behaviour | today (hint-keyed) | proposed | status of the pick |
|---|---|---|---|
| Copa queue target `queue_target_mult` | 1.08 / 1.125 / 1.25 | **m_q(δ) = 1 + q(δ)**: 1.05 / 1.0667 / 1.10 | decided (owner decision 10) |
| Realtime duplicate source send | every source symbol twice at Realtime | **deleted** (zero duplicates at every δ), shipping with or after ADR-0084 C1; alternative: duplicates as span-1 repair inside the rate law | recommended; owner confirms (a Realtime N ≥ 2 default change) |
| packing and batching scope | packing iff Realtime; batching iff ρ = 1 and not packing | **packing at every δ**: a symbol is emitted when full or after τ_h(δ); **batching at every δ**, its length set by F03's τ_b(δ) (fallback: 64 at every δ) | recommended; τ_h needs an honest RTprop (E03) |
| source-symbol size | 512 at Realtime, 1200 otherwise | **1200 at every δ** (A), a declared value; alternative (D): a declared per-stream number whose named-point default may be 512 | recommended (A); owner question (Realtime's small-packet padding) |
| default ρ | `window_reliable = hint != Realtime` | **no δ formula**: ρ is a declared coordinate of the named point, settable at every hint (ADR-0084 decision 6, Am. 1 item 7: 1 / 1 / 0.99), never read from δ | already decided by ADR-0084; no change proposed; any change is an owner question (ADR-0084) |

- §51 measured the joint step of these sites at Realtime. It shows the cost: at c2, named Realtime reads goodput
  −8.9 %, CPU/GB ×2.3–2.5 and in-order delay −53 % against δ = 50 as a number. §2 attributes the step from the
  code and the logs: the symbol size explains the CPU and goodput step to within about 10 %, and the symbol-counted
  store pin explains the delay drop. At c8 the duplicate overdrives the slow leg and shuts repair off (finding 2).
- **Scope of the evidence: ρ = 1 only.** §51 forced `--window-reliable` on every arm. At today's default
  Realtime (ρ < 1) source placement is a best-path pick (`emit_source.rs:353-362`; ADR-0084 C1), so the duplicate is
  the only first send that ever uses the second path there. Deleting it therefore ships with or after C1, and the
  "moves to the number arms" predictions below hold at ρ = 1 only (§4.2).
- **The price of continuity is stated up front.** Making named Realtime equal δ = 50 as a number moves named
  Realtime onto the number arms' §51 readings. It gains goodput (+9.7 % at c2) and CPU (−57 % per GB at c2) and
  recovers repair at c8. It loses the in-order delay that today's corner buys: c2 about 187 → 390 ms, c8 about
  1.7 → 5.5–6.4 s. Those delays came from two defects (store pin F01 counted in symbols; a duplicate that starves
  the slow leg of originals), not from a Realtime law. The fix for Realtime's delay belongs to the store/hand-off
  law and placement, not to these five sites. The owner should still see this before the engine change.
- No new dial function and no new constant. The formulas read q(δ) and b(δ) (shipped). The alternatives that need
  a Realtime-side weight use φ(δ) = clamp(−log₂ b(δ), 0, 1), a composition of the shipped b, which is 0 at Auto and
  Bulk and 1 at Realtime. It is named here only so the alternatives can be written down; no recommendation uses
  it.

## 1. The sites on f5b86db9 (re-grepped)

| # | site | what it selects |
|---|---|---|
| 1 | `raptorpath/src/net/mod.rs:181-185` `symbol_size_for_hint` (`Realtime => 512`, `Bulk \| Auto => 1200`); called at `:623`; the perf client mirrors it at `raptorpath/src/perf.rs:53` `chunk_payload_len(hint)` | source-symbol size, and with it the TUN MTU (`symbol_size − 4`) and the byte size of every limit counted in symbols |
| 1b | `net/mod.rs:606` `if config.protocol_hint == ProtocolHint::Realtime { info!(..) }` | a log echo only (paper §11.3 row 13 lists it as not counted) |
| 2 | `raptorpath/src/net/emit_source.rs:509` `if pol.protocol_hint == ProtocolHint::Realtime { .. redundant_source_path .. send_symbol(alt ..) }` | the duplicate source send (S08) |
| 3 | `raptorpath/src/net/sender_policy.rs:678` `use_packing = protocol_hint == ProtocolHint::Realtime`; `:737` `emit_batch_on = gates.emit_batch && reliable && !coded_wire && !use_packing` | packing; batching scope (S09) |
| 3b | `net/mod.rs:1929` `SymbolPacker::new(symbol_size, Duration::from_millis(1))`; `net/framing.rs:180` `push` emits a buffer only when the next packet does not fit | the packer's 1 ms flush timeout (no provenance, no ledger row); a full symbol waits for the next push or the timer |
| 4 | `raptorpath/src/scheduler/copa.rs:314-320` `queue_target_mult(hint)` 1.08 / 1.125 / 1.25 | Copa legacy backoff threshold (K01) |
| 5 | `raptorpath/src/config.rs:326-328` `window_reliable.unwrap_or(protocol_hint != ProtocolHint::Realtime)` | the default ρ |

`gates/scheduler_gates.rs:66` (`copa_compete_active`) is not this node's (triage: `cc-copa-consumers`).

Unmerged branches: `github/handoff-gate` changes `emit_source.rs` and `net/mod.rs` around these sites but leaves
all five keyed as they are (its diff adds the gate's admission and witnesses). The engine half of this node
collides with it and queues behind it (triage: behind gate-step2).

## 2. The evidence: §51's measured step, attributed

Source: status §51 block 51 Result (2026-11-19; `docs/l1-raw/s51b/`). Arms H-R (named Realtime, ρ = 1 forced by
`--window-reliable`) against R−/R+ (Auto carrier, `RWM_DELTA` 49/51). In-session resolution d80: c2 goodput 1 %,
in-order 12 %, CPU 8 %; c8 goodput 3 %, in-order 50 %, CPU 12 %.

| cell | clause | named Realtime | δ = 50 as a number | step |
|---|---|---|---|---|
| c2 | goodput Mbit/s | 68.0 | 74.6–74.7 | −8.9 % |
| c2 | CPU/GB (client / server) | 109 / 90 | 43–47 | ×2.3–2.5 |
| c2 | in-order delay | 187 ms | 388–404 ms | −53 % |
| c8 | consumed r / granted rr | 0.005 / 0.008 | 0.26–0.28 | repair shut off |
| c8 | in-order delay | 1.7 s | 5.5–6.4 s | ≈ −70 % (resolved) |
| c8 | slow leg | truth loss 0.55–0.56 on 2 rows, RTT 2.2–2.3 s on 4 | — | overdriven |

**Attribution at c2** (S08 is inert on one path: `redundant_source_path` returns `None`; so the step is the size,
packing/batching and K01). These are inferences from the code and the logs, labelled as such:

- **CPU:** a 508-byte TUN MTU carries 2.35× fewer bytes per symbol than 1196 (`1196/508`). At a fixed cost per
  symbol, the number arms' 43–47 CPU/GB becomes 101–111, against 109 measured on the client. Batching off adds up
  to +13 % (status §8: batching saves 11.8 % at c2), so the symbol count accounts for the CPU step to within
  about 10 %.
- **Goodput:** a symbol rides a ≈ 1 279-byte datagram at s = 1200 (paper §8.5), so the per-datagram overhead is
  h ≈ 79 B. On a fixed 100 Mbit link the goodput ratio is (1 279/1 196)/(591/508) = 0.919, a predicted −8.1 %
  against −8.9 % measured.
- **In-order delay:** at c2 the store sits at its N·2048-symbol clamp on 80–82 % of lines (ledger F01). That pool
  holds 2.45 MB (196 ms at 100 Mbit) at 1196 B and 1.04 MB (83 ms) at 508 B, a byte ratio of 0.42. The delay ratio
  is 187/396 = 0.47. The delay drop is the store pin measured in bytes.
- **K01** (1.08 against the number arms' 1.125): T2 Bulk compared m_q 1.25 with 1.125 and PASSed in both cells, so
  a step of that size in m_q is below resolution at Bulk. K01's share of the Realtime step is unresolved, and
  presumably small.

**At c8**, finding 2 attributes the step to S08: p1 carries 687–1 703 source placements against 272k–591k
handoffs. Its in-flight passes 9 000 at t ≈ 11–13 s, after which granted rr falls from 0.028–0.038 to 0.001–0.005
through the min-over-legs spare clamp. The lower in-order delay follows from the same cause: with p1 full of
copies, placement sends originals almost only on p0, so the stream runs as if on one path.

## 3. Shared quantities

All of these are shipped functions; none is new.

```text
   b(δ)  =  clamp( 2^(−½·log10(δ/δ_Auto)), ½, 2 )              span_horizon_b      (paper §5.4)
   q(δ)  =  (b(δ) + 1)/30   ∈ [0.05, 0.10]                     codel_setpoint_q    (RFC 8289 §3.2; paper §6.1)
   τ_h(δ) = q(δ) · RTprop_min                                   the sender hold allowance (burst-bound.md §3)
```

Values at the presets and the ±2 % nudges (`burst-bound/fit.out` §4):

| δ | b | q | 1 + q |
|---|---|---|---|
| 49 / 50 / 51 | 0.50152 / 0.5 / 0.5 | 0.050051 / 0.05 / 0.05 | 1.050051 / 1.05 / 1.05 |
| 0.49 / 0.5 / 0.51 | 1.00305 / 1 / 0.99702 | 0.066768 / 0.066667 / 0.066567 | 1.066768 / 1.066667 / 1.066567 |
| 0.0049 / 0.005 / 0.0051 | 2 / 2 / 1.99405 | 0.1 / 0.1 / 0.099802 | 1.1 / 1.1 / 1.099802 |

## 4. The five behaviours

### 4.1 Copa queue target (K01's table): decided

**Sentence** (owner decision 10, status, owner decisions 2026-11-17 item 10; held earlier with U2, item 4):
*the legacy Copa law backs off once the standing queue exceeds the dial's standing-queue share of the queue floor.*

```text
   m_q(δ)  =  1 + q(δ)          backoff  ⇔  d_q > q(δ)·queue_floor + 2·max(jitter_est, win_jitter_est)
```

- **Provenance:** q(δ) is cited (RFC 8289 via `codel_setpoint_q`), and b(δ) is a declared dial. `queue_floor` and the
  jitters are the measured statistics the law already reads (paper §8.2). The "1" is definitional: the floor
  itself.
- **Which δ (a routing choice settled here):** the contract δ, i.e. the store cap's own q:
  `1 + codel_setpoint_q(delta_budget_b_of(delta_price(hint)))`. That honours `RWM_DELTA`.
  - It does not read the legacy Copa law's update δ, which is the constant 0.5 (paper §8.2).
  - It does not read `RWM_COPA_DELTA`, which keeps moving only Copa's own δ.
  - Reason: decision 10 names "the F̂ term's dial", the q the store cap reads.
  - Without this rule an implementation could ship the constant 1.0667.
  - `CopaState::new(clock, hint)` resolves m_q once, from `delta_price(hint)`.
- **Shape:** dimensionless; reads no N (per path, as today); strictly increasing in b, so decreasing in δ on
  (0.005, 50) and flat outside. Absolute values at N = 1 and N = 2 are identical: 1.05 / 1.0667 / 1.10. It reads
  no ρ.
- **The step it introduces at the presets** (today → decided), in the backoff headroom m_q − 1: Realtime
  0.08 → 0.05 (−37.5 %), Auto 0.125 → 0.0667 (−47 %), Bulk 0.25 → 0.10 (−60 %). This is a deliberate change at every
  preset, Bulk included.
- **Evidence for its size:** T2 Bulk (named Bulk at 0.25 against the number arms at 0.125, a halving) PASSed at c2
  (p 0.628) and c8 (p 0.509). Predicted: the Bulk change is below the §51 resolution at both cells. Two reasons:
  - At c2 the summed cwnd already sits at MAX_CWND on 59–74 % of ticks (the §51 gauge, valid on one path).
  - At c8 cwnd is inflated by the 0.85·BtlBw·RTprop anchor floor (K01 regime; p0-dwell-diag §4).
  - Auto (−47 %) has never been measured. Its consumers are the spare clamp (the rate's clamp, live at Auto) and
    placement's queue term. Predicted below resolution too, but it is a repair-path change, so the guard needs Auto
    and δ = 50 stages (CLAUDE.md: no Bulk-only guard).
- **Clamp:** none in the formula. q's own clamp is the dial's range, already gauged by `[DCAP] q=`. The cwnd clamp
  [8, 10000] and the anchor floor belong to K01, which keeps its "delete or reduce" fix
  (`cc-copa-consumers`); whichever lands first removes the table.
- **Test (engine):** `queue_target_mult_is_one_plus_q`. Absolute: m_q(50) = 1.05, m_q(0.5) = 1 + 1/15,
  m_q(0.005) = 1.10, each exact to 1e-12. ±2 %: |m_q(f·δ_p) − m_q(δ_p)| ≤ 2.5e-4 for f ∈ {0.98, 1.02} at each preset
  (the largest move is 2.0e-4, the Bulk upper nudge). The function takes δ, not a hint; a source pin checks that
  `copa.rs` no longer matches on `ProtocolHint` outside `CopaState::new`'s δ resolution. **Routing test**
  (CLAUDE.md: assert the wiring routes there):
  - an Auto-carrier scheduler with `RWM_DELTA=50` reads m_q = 1.05, and with `RWM_DELTA=0.005` reads 1.10;
  - with `RWM_COPA_DELTA=50` alone, it still reads 1 + 1/15;
  - named Realtime reads the same value as the Auto carrier with `RWM_DELTA=50`.

### 4.2 The duplicate source send (S08): delete

**Sentence:** *every redundant symbol is repair, priced by the rate law and placed by the placement law; the
engine sends no unpriced copies.* Paper §3.7 already makes the argument: at equal overhead one repair covers any
single loss in a W-symbol window, while one duplicate covers one position.

```text
   n_dup(δ)  =  0          (duplicates per source symbol, at every δ, every ρ, every N)
```

- **Provenance:** nothing to provenance. The site has none today (ledger S08: "a redundancy decision priced by
  nothing").
- **Shape:** constant, so continuous in δ and ρ and identical at N = 1 and N = 2. At N = 1 it was inert already.
- **What changes:** named Realtime at N ≥ 2 stops copying. Its redundancy is then the span machine's coded repair
  at small δ (paper §5.2: "Realtime is the small-δ parameterization of the RLC span machine"), spread across paths
  by the placement law.
- **Ordering constraint (ρ < 1):** at today's default Realtime (ρ < 1), source placement is `best_source_path`, an
  argmin of `path_cost` (`emit_source.rs:353-362`; `rho-step-sites.md` §C1). So the duplicate is the only first send
  on the second path. Deleting it before C1 would turn default Realtime at N ≥ 2 into a one-path sender.
  - D0 therefore ships **with or after ADR-0084 C1**: the placement law at every ρ, owner-accepted 2026-11-21, which
    is part of the ADR-0084 sender build.
  - C1 already moves the duplicate's alt path, so the two changes touch the same lines.
- **Predicted, at c8 named Realtime at ρ = 1** (it moves to the R± readings; §51 measured only ρ = 1):
  - consumed r 0.005 → ≈ 0.25;
  - slow-leg truth loss 0.55 → about the cell's 4.1–4.9 %;
  - rx_dup 142k → ≈ 27k;
  - in-order delay 1.7 s → 5.5–6.4 s, a loss of the incidental single-path delay (§2).
  - At ρ < 1 (default Realtime after C1) nothing has been measured. The prediction there is the C1 guard's
    (`adr84-guard-registration.md` §5.4, on its branch at `a727535a`, not on main), plus this deletion.
- **Clamp, gauge:** none. The liveness witness is `symbols_sent` per path equal to the placements on every
  Realtime row (no alt-path sends), plus a source deny test that `redundant_source_path` has no production caller.
- **Test (engine):** red first on main. A sim-engine (`raptorpath/src/sim.rs`) or emission-step test at N = 2
  counts first sends per path at named Realtime and at Auto with `RWM_DELTA=50`, ρ equal. The per-path counts are
  equal, and the total wire first sends equal the source count. Through the presets, the duplicate count is
  exactly 0 at δ_p·{0.98, 1, 1.02}.

**Alternatives** (for the coordinator):

| | D0: delete (recommended) | D1: span-1 repair inside the rate budget | D2: fractional copy p_dup = φ(δ) |
|---|---|---|---|
| formula | n_dup = 0 | credit += φ(δ)·r_granted per source; send a copy on the placement law's alt path when credit ≥ 1, debiting the same repair budget | credit += φ(δ) per source; a copy when credit ≥ 1 |
| continuity | trivial | continuous; the count is ⌊n·p⌋ ± 1 | continuous; the count is ⌊n·φ⌋ ± 1 |
| priced | yes (by the rate law, as coded repair) | yes (the same budget, so it cannot overdrive a leg past r and the spare clamp) | no |
| c8 named Realtime | as R± | ≈ R±'s total repair, a share of it as copies | reproduces finding 2 (slow leg overdriven) |
| cost | the incidental delay (§2) | φ is an interpolation weight with no sentence of its own; copies are dominated by coded repair at equal overhead (§3.7) | everything finding 2 measured |
| discrete-output test | exact 0 | over n = 10⁴ synthetic sources: \|count(f·δ_p) − count(δ_p)\| ≤ 0.005·n + 1 (φ moves 0.0044 at the Realtime lower nudge and 0.0043 at the Auto upper nudge) | as D1 |

### 4.3 Packing and batching scope (S09): both at every δ

**Sentences:**
- *Packing:* the packer emits a symbol as soon as no further packet fits, and otherwise holds a partly filled
  symbol at most the sender hold allowance.
- *Batching:* the sender emits already-queued intake in bursts at every point of the dial, each burst bounded by
  F03's hold.

```text
   packing:   emit  ⇔  cap − len < 3   ∨   (pending ∧ t − t_first_push ≥ τ_h(δ)) ,    τ_h(δ) = q(δ)·RTprop_min
   batching:  emit_batch_on  =  gate ∧ ¬coded_wire        (ADR-0084 C5 removes ρ; this removes ¬use_packing)
              burst ends at elapsed ≥ τ_b(δ) = τ_h(δ)      (burst-bound.md §3; or store / tokens / intake / gate)
```

- **Provenance:**
  - `cap − len < 3` is definitional: the smallest framed packet is a 2-byte length plus 1 byte (`framing.rs`
    `put_packet`).
  - τ_h(δ) is q(δ) (cited) times RTprop_min. RTprop_min is measured, but the engine has no honest estimator
    today (burst-bound.md §3.2): Copa's `min_rtt` is E03, and quinn's smoothed `wire_rtt` reads 66–125 ms at c2.
    A high reading only lengthens the hold, and only for symbols that are not full. The packing half can ship
    before E03 with τ_h = 0 (pack what is already queued, never wait), which is the cold-start value of the same
    formula.
  - The hold is timed from the first packet in the symbol, not from the last push as today, so a slow trickle
    cannot extend it. That is definitional of "hold at most".
  - The gate is `RWM_EMIT_BATCH` (an arm), and `coded_wire` is a wire format, not a dial.
  - Under ADR-0078 (owner decisions 11/12: one framing for every symbol) the receiver cannot tell whether a sender
    packs (`framing.rs:135`), so packing at every δ changes no wire contract.
- **What it replaces:** the 1 ms flush timeout (no provenance) and the hint bit. The packer's "a full symbol waits
  for the next push" behaviour is a latency defect at today's Realtime: each full symbol waits one inter-arrival
  or 1 ms. Emit-on-full removes it.
- **Shape:**
  - τ_h is in seconds; it reads the minimum over paths (no N term) and no rate. It decreases in δ (Realtime holds
    least: 0.52–0.62 ms at c2, 0.11–0.13 ms at c1; Bulk 1.03–1.23 / 0.22–0.27 ms, on the measured floors in
    `burst-bound/fit.out` §5) and reads no ρ.
  - Packets per symbol is the discrete output, between 1 and ⌊(s − 2)/3⌋.
  - At Bulk and Auto with full-size packets (every L1 cell), a 1196-byte packet frames to 1198 = cap, so it is
    emitted at once, byte-identical to `frame_window_packet`. Only the code path changes (binid
    expected-change), not the wire.
- **Clamps and gauges:**
  - No clamp. τ_h = 0 before the first wire RTT sample, which means no hold, packing only what arrives together.
  - New gauge `pk_end=full:/hold:/burst:` (why each packed symbol left), with `pk_pkts` (mean packets per symbol).
    Predicted at the L1 cells: `full:` ≥ 0.999 and `pk_pkts` 1.00 at every δ. A row's final short chunk may end
    on `hold:` or at the flush on close. A small-packet cell would show `hold:`.
- **Tests (engine):**
  - `packer_emits_when_full`: red first, since today the full buffer waits.
  - `packer_hold_is_tau_h`: a synthetic arrival train; the hold ends at τ_h ± one tick.
  - ±2 %: |τ_h(f·δ_p) − τ_h(δ_p)| ≤ 0.004·τ_h(δ_p) at each preset.
  - The discrete output: on a fixed synthetic train of 200-byte packets at a constant spacing, mean packets per
    symbol at f·δ_p differs from δ_p's by at most one packet in any symbol, and by at most 2 % + 1/n on the mean.
  - Batching: `eb_bursts > 0` at named Realtime and at Auto with `RWM_DELTA=50`, with equal burst depths (one
    machine).
  - A source pin: `sender_policy.rs` holds no `use_packing` and no `ProtocolHint` comparison.

**Fallback if F03 stays on K (64 declared) or E03 has no fix yet:** batching still runs at every δ, at 64, so the
scope bit goes. That is continuous, since 64 is constant in δ. The cost falls on Realtime: a 64-burst holds the loop
0.40–0.60 ms at c1, against its allowance τ_h(Realtime) of 0.11–0.13 ms (3–5.5× over), and 0.60–1.04 ms at c2
against 0.52–0.62 ms. Today Realtime does not batch at all, so this fallback also removes a CPU cost
(status §8: batching saves 12–35 % of client CPU per GB). Recommended order: retire the scope bit on 64 first (S09 continuous), then
replace 64 by τ_b once the honest RTprop lands.

**Alternative P2 (not recommended):** keep today's corner as a weight: τ_pack = φ(δ)·1 ms, packing off where φ = 0.
It is continuous, and it reproduces today at the presets. But 1 ms has no provenance, and it keeps Bulk and Auto
from packing small packets for no stated reason.

**Alternative P3:** price the hold with Copa's own equilibrium, τ_pack = 1/(δ·λ̂), with λ̂ the intake packet rate
(paper §8.2: the stream accepts delay d where λ·δ·d = 1). It is cited and continuous, but it needs a new estimator
(λ̂), and it spans 10⁴ between the presets (Realtime almost never holds; Bulk would hold for 200 inter-arrivals),
so it needs a clamp, which would be τ_h. P3 then equals the recommendation wherever the clamp binds.

### 4.4 Source-symbol size (P6): one size at every δ

**Sentence:** *every point of the dial uses one symbol size, a declared wire parameter whose datagram fits inside
the engine's minimum path MTU, so a full-size tunnel packet is never fragmented.*

```text
   s(δ)  =  s_wire  =  1200 bytes      (TUN MTU s − 4 = 1196; datagram ≈ 1 279 B ≤ min_mtu 1350)
```

- **Provenance:** declared, inside a resource bound. The bound is the path-MTU budget, `min_mtu = initial_mtu =
  1350` (paper §8.5, `tests/mtu_blackhole_wedge.rs`), less the per-datagram overhead of ≈ 79 B (paper §8.5's
  ≈ 1 279-byte datagram at s = 1200). The largest symbol that fits would be ≈ 1 271 B, so 1200 is not derived either.
  It is a declared value with ≈ 71 B of margin (finding; the margin has no stated purpose). The value is today's
  Bulk/Auto size, so Bulk and Auto do not change. The 512 has no provenance: the packer's comment names small
  packets (VoIP 160 B, DNS 60 B, ACK 52 B), but no derivation sets 512.
- **Shape:** constant in δ and ρ, identical at N = 1 and N = 2, fixed at startup and announced in the v10 handshake
  (owner decision 12). `perf.rs:53` `chunk_payload_len(hint)` reads the resolved size, not the hint.
- **What changes, and what it costs:**
  - Named Realtime moves to the number arms' c2 readings: goodput +9.7 %, client CPU/GB 109 → ≈ 45, in-order delay
    187 → ≈ 390 ms (§2).
  - Every symbol-counted limit (store pool, cap, A*, store boot, burst) covers 2.35× more bytes at Realtime than
    today. That is the source of the delay loss, and the store law in bytes or time (F01, `sender-queue-law.md`) is
    where Realtime's delay belongs.
  - Sparse small-packet traffic (a 50 pps voice stream) pads each packet to 1200 B instead of 512 B, since τ_h is far
    below a 20 ms inter-arrival time, so packing does not combine them: about 2.3× its wire bytes today. No L1 cell
    measures this.
- **Discrete output:** s is an integer number of bytes and is constant, so the ±2 % test is exact equality.
- **Test (engine):** `symbol_size_is_one_number`. The resolved size is 1200 at every hint and at δ_p·{0.98, 1, 1.02}
  under `RWM_DELTA`; `symbol_size_for_hint` is deleted (a source pin); `perf.rs` reads the resolved size.

**Alternatives** (for the coordinator):

| | A: 1200 everywhere (recommended) | D: a declared per-stream number | B: δ-interpolated |
|---|---|---|---|
| formula | s = 1200 | s = config `symbol_size`; named-point defaults Bulk/Auto 1200, Realtime 512 (declared, not derived), resolved at config time like ρ | s(δ) = 4·⌊1200·(512/1200)^φ(δ) / 4⌋ |
| continuity in δ | trivial | trivial (reads no δ); T2 must set s as a number too | continuous target, a 4-byte quantum: test \|s(f·δ_p) − s(δ_p)\| ≤ 0.02·s(δ_p) + 4 |
| provenance gap | 1200 is declared (≈ 71 B inside the MTU budget), as today | 512 declared without a derivation, honestly labelled (like ρ_RT = 0.99) | 512 unprovenanced, and the interpolation has no sentence (latency price does not set packet size) |
| named Realtime | moves to the number arms (§2) | unchanged at the default; the number arm equals it when s is set | unchanged at δ = 50; every point in (0.5, 50) pays a share of the cost |
| small sparse packets | 2.3× today's padding | as today | as today at δ = 50 |

Recommendation: A, with the padding cost put to the owner. D is the honest way to keep 512, as a declared wire
parameter in the way the path MTU is one. B is not recommended.

### 4.5 Default ρ: an independent dial, not a δ formula

**Sentence** (ADR-0084 decision 6 and Amendment 1 items 1 and 7, Accepted): *ρ is a declared number per stream,
`window_rho`, settable at every hint. A hint names a point (δ, ρ), and no code derives ρ from δ or from the hint
after config resolution.*

```text
   ρ  =  window_rho  if set,   else  ρ_named(hint) ∈ {Bulk 1, Auto 1, Realtime 0.99}      (config time only)
```

- **Provenance:** a declared dial. The Realtime value 0.99 is "declared and not derived" in ADR-0084 decision 6.
- **Why there is no δ formula:** a ρ computed from δ is what CLAUDE.md forbids ("a bit derived from a dial is the
  same mode bit renamed"; ρ "must compose with δ everywhere; it never selects a machine"). Continuity across the
  Realtime preset means that nudging δ at fixed ρ shows no step (T1 at Realtime PASSed in both §51 cells, at
  ρ = 1). It does not mean ρ follows δ.
- **Today's engine** still reads the bool `window_reliable.unwrap_or(hint != Realtime)` (`config.rs:326-328`). The
  CLI can only set `true`, so ρ < 1 is unreachable at Bulk and Auto (status §3.3 additions, 695c7f4f). ADR-0084
  Amendment 1's engine change (`window_rho`, the flag removed) fixes that. This node adds nothing to it.
- **Test** (exists in part: `config.rs:661` `test_window_reliable_is_the_rho_preset_and_an_independent_dial`). After
  Amendment 1:
  - For every hint, an explicit `window_rho` wins.
  - For every `RWM_DELTA` in δ_p·{0.98, 1, 1.02}, the resolved ρ equals the named point's ρ (it reads no δ).
  - Named Realtime equals (δ = 50, ρ = 0.99) set as numbers on the Auto carrier, so a future T2 at Realtime
    compares like with like.
- **The model side:** the visualizer's wasm has the same defect. Its `"auto"` and `"realtime"` hint strings drop
  `custom_rho` (`wasm-modeswitch-audit.md` F2, site W4): realtime gives up 0 symbols in 895 ticks where continuum@50
  gives up 28 in 823, on a harsh cell at ρ 0.95. The audit's F1 alias table fixes it (every name goes through the
  continuum constructor, which honours ρ), and the goldens are unaffected. It is the model twin of this item and of
  §4.6.
- **Owner question (not decided here):** whether Realtime's named ρ stays 0.99. That is ADR-0084's decision (the
  freeze), and three-knobs §6 (a proposal, not adopted) would replace ρ by a lifetime T altogether. Nothing in this
  node needs it changed.

### 4.6 The remaining hint reads, and a deny test

After 4.1–4.5 the hint is read only at config resolution: `delta_price` / `hint_delta_price`, `tail_loss_scale`,
`SchedulingWeights::from_hint` → `from_delta`, the ρ default, `FromStr`, and the echo. The echo at `net/mod.rs:606`
becomes one line printing the resolved (δ, ρ, s), so it carries no hint comparison.

**Proposed test** (CLAUDE.md: "Hint and δ comparisons in the engine are not yet covered by any test"):
`raptorpath/tests/hint_deny_list.rs`. It fails on any `== ProtocolHint::`, `!= ProtocolHint::` or `match` on a
hint in `raptorpath/src`, except in an allow-list pinned by function name, which can shrink and never grow:
`hint_delta_price`, `tail_loss_scale`, `config::resolve`'s ρ default, `FromStr`/`Display`, and the
`SchedulingWeights::from_hint` shim. Red on main today at the five sites above, it goes green as each formula
lands. Add its path to CLAUDE.md's enforcement list when it lands (the coordinator's edit, not this doc's).

## 5. Registered prediction (the closing measurement)

**Block "hint-continuity", reported with scored T2.** It runs on the engine build carrying 4.1–4.4 (and F03's
τ_b if adopted), against main, in §51's shape (`s51-design.md` §2: c2-100 and c8-100 at 600 MB, `--window-reliable`,
`RWM_GEN=0`, `RWM_DIAG=1`). It is to be pre-registered in status before VM contact. Arms per cell: H-B, H-A, H-R on
the build; R−/R+ (Auto carrier, δ 49/51) on the build; H-R and R+ on main as the same-session reference; and the
±2 % nudges at Auto and Bulk on the build.

| reading | prediction | pass rule |
|---|---|---|
| T2 Realtime (build H-R against build R±) | PASS in both cells | family p > 0.0167 on every clause, as §51 registered |
| T1 at all three presets (build) | PASS in both cells | as §51 |
| build H-R against main R+ (named Realtime moves to the number arms) | c2: goodput 74.6 ± 1 %, client CPU/GB 43–47 ± 8 %, in-order 388–404 ms ± 12 %. c8: consumed r 0.25 ± 0.03, rx_dup ≈ 27k ± 30 %, slow-leg truth loss < 0.06, in-order 5.5–6.4 s ± 50 % | each within the §51 in-session d80 of the main R+ arm; a miss is a finding on the §2 attribution |
| build H-B against main H-B (m_q 1.25 → 1.10; packer path; F03 if adopted) | WITHIN on goodput, CPU and in-order in both cells | within d80 (Bulk-only evidence does not merge the change; the H-A and H-R rows are the off-Bulk stages) |
| build H-A against main H-A (m_q 1.125 → 1.0667) | WITHIN; granted rr within ± 10 % of main's | within d80 |
| packer gauge | `pk_end full:` = 1.000 and `pk_pkts` = 1.00 on every row | any `hold:` end on an L1 row is a finding (the cells send full-size packets) |
| duplicate witness | 0 alt-path source sends on every build row | otherwise VOID |

**Not covered by this block:** default Realtime, at ρ < 1. Every arm runs `--window-reliable`, as §51's did, and the
engine CLI cannot set a numeric ρ until ADR-0084 Amendment 1's `window_rho` lands. D0 at ρ < 1 is read by the ADR-0084
sender guard, which carries C1, or by a follow-on stage at H-R with ρ = 0.99 once `window_rho` exists. Until then the
ρ < 1 behaviour of all five items is predicted from the code, not measured.

**Attribution, if the c2 H-R prediction misses:** the build would carry each of 4.1, 4.3 and 4.4 behind its own
arm switch for this block only, and add three single-change H-R arms at c2 (size only, packing/batching only,
m_q only). That is registered as a contingency; it is not run unless the main prediction misses.

## 6. Proposed paper text

Only 4.1 is decided. Every other paragraph below is **proposed, conditional on the owner questions of §8**, and it
goes into the paper only when its engine change ships. Until then each one carries a "Proposed" bracket, as
`burst-bound.md` §8 does.

**Target: §8.2 "Copa and the δ dial"** (line 3842; decided, ships with 4.1). Replace "with the queue multiplier m_q
a three-arm hint table (1.08 / 1.125 / 1.25, a declared corner, Section 11.2)" with:

> with the queue multiplier m_q = 1 + q(δ), read from the contract δ (`delta_price`, so `RWM_DELTA` moves it and
> `RWM_COPA_DELTA` does not). The backoff fires once the queue exceeds the dial's CoDel setpoint share
> q(δ) ∈ [0.05, 0.10] of the queue floor (owner decision 10; the same q(δ) as the store cap, §6.1).

**Target: A.7** (line 5326; decided). Add the line:

> `   legacy backoff     d_q > q(δ)·queue_floor + 2·max(jitter, win_jitter) ;  m_q = 1 + q(δ)`

**Target: §11.2, the row `queue_target_mult 1.08 / 1.125 / 1.25`** (line 4810; decided). Delete it when 4.1 ships.

**Target: §5.10 "One pipeline, not mode switching"** (line 2459; proposed). Append:

> [Proposed, model-fix-hint-keyed-paths; conditional on the owner's answers to its questions 1–3.] **The named
> points carry no code path.** A hint resolves, at configuration time, to a point of the dials, δ (§4.1) and ρ (§5.1;
> Bulk and Auto 1, Realtime 0.99, ADR-0084), and to nothing else. Every behaviour reads those numbers:
> - the Copa queue target is 1 + q(δ) (§8.2);
> - packing and emission batching run at every δ, bounded by the sender hold allowance τ_h(δ) = q(δ)·RTprop_min
>   (§6.9; 64 symbols while the honest RTprop is owed);
> - one symbol size, 1200 bytes, a declared value inside the 1350-byte minimum path MTU (§8.5);
> - redundancy is the rate law's repair only, with no duplicate copies (§3.7).
>
> §51 measured the cost of the former Realtime corner: at c2, −8.9 % goodput and 2.3× CPU per byte from the
> 512-byte symbol; at c8, a repair shut-off from the duplicate. Its lower in-order delay came from the
> symbol-counted store pin (c2) and from a slow leg starved of originals (c8), not from a law.

**Target: §3.7, the paragraph "Proactive duplication versus FEC"** (line 685; proposed, conditional on owner
question 2). Replace its last sentence ("The Realtime hint still sends a duplicate source copy, ...") with:

> [Proposed.] The engine sends none: every redundant symbol is the rate law's repair, placed by the placement law
> (§5.10). The Realtime duplicate it used to send overdrove the slow leg at c8 and shut repair off through the spare
> clamp (status §51, finding 2).

**Target: §11.2, two new rows** (proposed; these record today's constants, so they can go in now):

> | packer flush 1 ms | `net/mod.rs` `SymbolPacker::new` | no derivation; a full symbol also waits for the next push. Proposed replacement: τ_h(δ) = q(δ)·RTprop_min with emit-on-full | the `pk_end` gauge (proposed) |
> | symbol size 512 at Realtime | `symbol_size_for_hint` | no derivation. §51 measured its cost (c2: −8.9 % goodput, 2.3× CPU/GB); 1200 is declared too (≈ 71 B below the min-MTU budget). Proposed: one size | the hint-continuity block |

**Target: §11.3 row 13** (line 4779). Strike each engine hint site (duplicate, `use_packing`, `queue_target_mult`,
symbol size) as it lands, and add: "the hint is read only at configuration resolution, pinned by
`tests/hint_deny_list.rs`".

## 7. Proposed ledger text

**S08** (replace `formula`, `derivation`, `fix_class`, `evidence`; keep MODE-SWITCH(live) until the engine change):

```yaml
  formula: "today: at Realtime send every source symbol twice; proposed (hint-keyed-continuous.md §4.2): n_dup = 0 at every delta"
  derivation: "none today; deletion is the derivation: duplicates are dominated by coded repair at equal overhead (paper §3.7); redundancy is the rate law's"
  regime: "c8 named Realtime (status §51 finding 2): slow leg overdriven (truth loss 0.55-0.56, RTT 2.2-2.3 s), spare pinned 0.000-0.002, granted rr 0.03 -> 0.001-0.005; T2 Realtime FAIL; inert at N = 1"
  fix_class: "delete (recommended; owner confirms the Realtime N >= 2 change) or D1 (span-1 repair inside the rate budget)"
  evidence: "status §51 block 51 Result finding 2; hint-keyed-continuous.md §2, §4.2, §5"
```

**S09** (replace `formula`, `fix_class`, `evidence`):

```yaml
  formula: "today: packing iff Realtime; batching iff reliable and not packing. proposed (§4.3): packing at every delta (emit when full or after tau_h(delta) = q(delta)*RTprop_min); emit_batch_on = gate and not coded_wire; burst bound tau_b = tau_h (F03)"
  fix_class: "law (hint-keyed-continuous.md §4.3): drop the use_packing conjunct with batching at 64 first, then tau_b (burst-bound.md §3) once E03 has an honest RTprop; the reliable conjunct goes with ADR-0084 C5"
  evidence: "§51 T2 Realtime (c2 step mixes the size, S09 and K01); the 1 ms flush timeout has no provenance (new row S12)"
```

**K01** (modeswitch field only): `"MODE-SWITCH(live): queue_target_mult 1.08/1.125/1.25 by hint; decided 1 + q(delta)
(owner decision 10, hint-keyed-continuous.md §4.1); the rest of K01 (anchor floor, P10 floor) unchanged"`.

**New row S11, source-symbol size** (the s51-design P6 record):

```yaml
- id: S11
  name: source-symbol size (symbol_size_for_hint 512 / 1200)
  area: emission
  priority: P2
  reach: Realtime only
  loc: "net/mod.rs:181-185, :623; perf.rs:53 chunk_payload_len"
  formula: "s = 512 at Realtime, 1200 otherwise; TUN MTU s - 4; every symbol-counted limit scales with s in bytes"
  paper: "§11.3 row 13"
  derivation: "none for either value: 1200 is declared, ~71 B inside the min-MTU budget (1350 less ~79 B per datagram, paper §8.5); 512 has no source"
  regime: "status §51 T2 Realtime at c2: goodput -8.9 % (predicted -8.1 % from the header overhead), client CPU/GB x2.3 (predicted x2.35 from the symbol count), in-order -53 % (store byte ratio 0.42 at the N*2048 pin)"
  clamp: "n/a"
  inputs: "n/a"
  modeswitch: "MODE-SWITCH(live): hint table"
  verdicts: ["MODE-SWITCH(live)", UNDERIVED]
  measured: "partial"
  gauge: "no"
  fix_class: "one size, 1200 (recommended), or a declared per-stream number (owner)"
  depends_on: []
  ships_with: [S08, S09]
  evidence: "hint-keyed-continuous.md §2, §4.4"
```

**New row S12, packer flush timeout** (1 ms, `net/mod.rs:1929`): `derivation: "none"`, `regime: "Realtime only today;
a full symbol also waits for the next push (framing.rs push)"`, `fix_class: "law: tau_h(delta) and emit-on-full
(§4.3)"`, `ships_with: [S09]`.

## 8. Owner questions (flagged, not decided)

1. **Realtime's measured delay.** Continuity moves named Realtime onto the δ = 50 number arms. In-order delay goes
   from 187 to ≈ 390 ms at c2 and from 1.7 to 5.5–6.4 s at c8, while goodput, CPU and repair improve (§2, §5). The
   delay came from the store pin and the starved slow leg. Accept the regression now, with the delay fix left to the
   store/hand-off law and placement? Or keep the corner until that law lands (D for the size, D1 for the duplicate)?
2. **Delete the duplicate send** (D0): a Realtime N ≥ 2 default change, of the same kind as the C1/C3 changes the
   owner accepted on 2026-11-21.
3. **Symbol size at Realtime:** one size (A), or a declared per-stream number with a 512 default (D). The cost of A
   is padding for sparse small packets, which no L1 cell measures.
4. **Default ρ:** unchanged; ADR-0084's named values stand. Any change, or adopting three-knobs, is the owner's.

## 9. Node close

- **Can it close on this doc alone?** No. The done criterion asks for each behaviour as one formula continuous in δ
  (or ρ an independent dial), with continuity tests through every preset, after §51 has measured the step. §51 has
  measured it (§2), and this doc supplies the formulas and tests. But the engine change is not built, two picks
  need the owner (§8 items 1–3), and 4.3's hold needs an honest RTprop (E03). Its fallback (batching at 64 at every δ, packing with τ_h = 0) needs neither.
- **Evidence line that closes it:**
  - the engine change merged, carrying the §4 tests and `tests/hint_deny_list.rs` green at the five sites;
  - binid `expected-change`;
  - the "hint-continuity" block's Result in status under §5's rules: T2 Realtime PASS in both cells, with named
    Realtime within d80 of the δ = 50 number arms.
- Item 4.1 alone can ship first: it is decided, it has no owner question, and its own test is in §4.1. It still
  needs the off-Bulk stages.
