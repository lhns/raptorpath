# burst-bound: the emission burst bound, derived (Law 0, ledger F03)

Roadmap node `perf-fix-burst-bound`. Base: main `f5b86db9`. Docs only, no engine change, no VM contact.
Companion: `hint-keyed-continuous.md` (node `model-fix-hint-keyed-paths`). F03's scope excludes ρ < 1 and
Realtime packing. That exclusion is ledger S09, and §4.3 of the companion removes it with the law derived here.

Evidence scripts (inputs copied from committed ledgers; run from the repo root):
- `burst-bound/fit.py` → `fit.out`: the CPU fit, the sweep predictions, q(δ), and the hold allowance.
- `burst-bound/loop_cost.py` → `loop_cost.out`: the loop time per symbol and the round-trip floors per cell.
- `burst-bound/eb_end.py` → `eb_end.out`: what ends bursts, per ledger.

## 0. Result

- **What it is for.** The burst bound amortises the sender loop's per-wake cost over several symbols. Its price
  is the hold: while the loop emits a burst it reads no ack, gap report or timer. So it is a CPU/latency
  quantum, and its natural unit is time.
- **Derived form (alternative T).** A burst ends once it has held the loop for the dial's standing-queue share of
  the propagation round trip:

  ```text
     τ_b(δ)  =  q(δ) · RTprop_min ;    end the burst  ⇔  elapsed ≥ τ_b(δ)  (or store, tokens, intake, gate)
  ```

  q(δ) is the shipped setpoint cited from RFC 8289 (paper §6.1), the same function the store cap reads and owner
  decision 10 gives Copa. No new constant. In symbols, τ_b/ĉ is 33–43 at c1s and 24–29 at c1d at Bulk (ĉ = the
  loop's measured time per symbol), against the shipped 64.
- **64 against the derivation.**
  - CPU: 64 is past the knee. The per-wake overhead left at 64 is 0.2–0.8 % of a symbol's CPU (fit on status §8).
  - Latency at c1: 64 is over the allowance. A 64-burst holds the loop 0.40–0.43 ms at c1s and 0.54–0.60 ms at c1d,
    against τ_b(Bulk) = 0.22–0.27 ms (1.6–2.6× over).
  - Latency at c2: within the allowance (0.60–1.04 ms against 1.03–1.23 ms).
  - Latency at c8: mixed, because the loop time spreads 10–45 µs.
  - The c1 headline rests on the measured RTprop floor of 2.2–2.7 ms. At RTprop ≥ 4.3 ms, 64 would fit at c1s too.
- **The sweep (§6).** The paper cannot say whether the c1 excess, or T's CPU cost, is measurable, so a sweep is
  registered. It predicts:
  - b = 4 raises CPU by a predicted, measurable amount (a test of the overhead model);
  - no clause moves between b = 16 and b = 128.
  - On that result F03 closes as **K, 64 recorded as a declared constant with its bind fraction**, the done
    criterion's second branch, because the sweep shows 64 is in a flat region. T is not executed by the sweep (it has
    no time bound). T's adoption is the companion node's decision (S09: batching at every δ needs a δ-continuous
    bound) on its own build and guard.
- **Binding at c1 is correct in kind.** The bound is meant to end every burst while the intake is backlogged and
  the store has room, and at c1 the intake is always backlogged. What F03's PINNED names is that the binding
  quantity is an unprovenanced constant (§4).
- **Input dependency (blocking for T).** No honest RTprop is read by the engine today:
  - Copa's app-echo `min_rtt` is DISHONEST at c8 (ledger E03: 7–33× propagation after the 10 s window turns over).
  - quinn's `wire_rtt` is a smoothed RTT that carries the bottleneck queue: its minimum over a row reads
    66–125 ms at c2 on a 10 ms path (`loop_cost.out`).
  - T needs a minimum filter on raw wire samples, a new estimator. So T `depends_on` E03's fix route.
  - A dishonest (high) RTprop only lengthens bursts, up to the 512 backstop.
- **Unmerged branches** do not change the bound (§1.3). The hand-off gate adds a burst end that its gauge files
  as `drained` (a gauge defect, §9).

## 1. The code on f5b86db9 (re-grepped)

### 1.1 Sites

| what | where |
|---|---|
| the law: `emit_burst_bound(q) = q` (no path-count, dial or rate input) | `raptorpath/src/net/emit_burst.rs:28` |
| the knob: `RWM_EMIT_BURST`, default 64, `.clamp(2, 512)` on the env value | `raptorpath/src/gates.rs:194` (doc), `:363-365` (parse), `:443/:473` (echo) |
| the loop: first symbol, then `while burst < bound` with per-symbol ends store / tokens / drained | `raptorpath/src/net/mod.rs:3187-3264` (between `[EMIT-BURST-BEGIN]` and `[EMIT-BURST-END]`) |
| the scope: `emit_batch_on = emit_batch && reliable && !coded_wire && !use_packing` | `raptorpath/src/net/sender_policy.rs:737` |
| the taper cache refreshes once per `bound` symbols or 50 ms | `emit_burst.rs:40` `taper_recompute_due`, called at `net/emit_source.rs:546-552` |
| the gauge: `eb_bursts eb_syms eb_depth eb_end=cap:/store:/tokens:/drained: eb_maxrun` on `[DIAG]` | `emit_burst.rs:170` `diag_token` |
| the source pin: no `live_paths` read in the burst block | `emit_burst.rs` test `the_batching_path_reads_no_path_count` |

The sender owns ack handling (paper §8.8: `on_window_ack` runs in the sender loop, drained at the loop top and in an
always-armed `select!` arm). It hands each path's I/O owner one batch per Law-0 burst. So a burst's length is also
the time in which no ack is processed, and it sets the size of the owner hand-off batch.

### 1.2 A second, separate quantum (finding)

The `cc_pace` token bucket has its own depth: `burst = (src_rate · 0.004).clamp(8.0, 64.0)` tokens
(`net/mod.rs:2767`), that is, 4 ms of source rate clamped to [8, 64]. None of the three constants has
provenance, and no ledger row lists them. `cc_pace` is off by default (`gates.rs:354`: `RWM_CC_PACE` defaults
to `copa_wire`), and the `tokens` end reads 0.000 on every row read (§2.3). Proposed as a new ledger row (§9).

### 1.3 Unmerged branches

- `github/perf-knobs` (4 commits) carries only the perf client's offered-load knobs (`RWM_PERF_RATE_MBIT`,
  `RWM_PERF_BURST`: raw fields and echo in `gates.rs`, and `perf.rs`). It does not touch the emission burst.
- `github/handoff-gate` (36 commits) changes the burst loop in `net/mod.rs` (diff against the merge base):
  - `hg.set_bypass(None)` after the first symbol ("the burst below re-checks the gate before every first send");
  - `hg.note_store_end()` on the store end;
  - a new end, `if hg.on() && !hg.check_live(tun.has_queued()) { why = BurstEnd::Drained; break; }`.
  - Its `gates.rs` diff adds `RWM_HOFF_GATE` (default off, an arm) and the two perf knobs. `RWM_EMIT_BURST` and
    `emit_burst_bound` are unchanged.
  - **Gauge defect:** a burst that the gate closes is counted as `drained`. On the 68t ledgers at c2, the gate-on
    full-load arms GA2 and GK2 (`RWM_HOFF_GATE=1`, no offered-load pacer, read from each row's `[GATES]`) read
    `drained` 0.98–0.99. GK8 at c8 reads 0.995. Main at full load reads 0.001 (`eb_end.out`). The arms with an
    offered-load pacer (P7 at 75 Mbit, with or without the gate) drain for real, because the intake is paced. Rule
    18 needs a `gate:` class to tell the two causes apart.
  - Under the gate, β_i bounds quinn's per-path queue (paper §6.8). So the gate, not this law, bounds the wire time
    a burst puts ahead of a repair (§2.2, cost 2).

## 2. What the burst is for

### 2.1 The benefit: one wake's overhead per burst

The sentence: *each loop wake costs a fixed amount, and each symbol costs its own work; a burst of b symbols pays
the wake once.* The fixed amount is the `select!` iteration, the tail-deadline scan, the SACK drain, the pacing
refresh, the owner hand-off and the taper/span recompute.

```text
   cpu(b)  =  c_s  +  c_w / b                     [s of client CPU per symbol]
   overhead share left at b:   e(b)  =  x / (x + b),     x = c_w / c_s
```

- **c_s and c_w:** measured from the status §8 re-run (`docs/l1-raw/emitscope/rerun-927bb00/score.txt`, Bulk hint),
  using the two arms' `cpu_us/dgram`: the per-symbol control (b = 1) and batching on (b = realised `eb_depth`).
  - That is two equations in two unknowns per cell, so each cell is an exact fit.
  - The 1/b shape is the sentence's; it is not fitted.
  - The client CPU covers the whole process.

| cell | N | c_s µs | c_w µs | x | e(16) | e(32) | e(64) | e(512) |
|---|---|---|---|---|---|---|---|---|
| c1s-400 | 1 | 16.44 | 5.75 | 0.350 | 0.021 | 0.011 | 0.005 | 0.001 |
| c1d-400 | 2 | 31.63 | 16.92 | 0.535 | 0.032 | 0.016 | 0.008 | 0.001 |
| c2-100 | 1 | 34.59 | 4.57 | 0.132 | 0.008 | 0.004 | 0.002 | 0.000 |
| c8-100 | 2 | 52.51 | 12.77 | 0.243 | 0.015 | 0.008 | 0.004 | 0.001 |

- **Shape in N:** x roughly doubles from N = 1 to N = 2 (0.13–0.35 against 0.24–0.54). The per-wake work includes
  per-path scans and one owner hand-off per path, so that is the expected direction. Only two N values support it.
- **Check against §57a** (c1s, b̄ 48.9 → 78.9 by `RWM_EMIT_BURST=256`): the model predicts CPU −0.27 %. §57a measured
  −1.4 % (17.20 → 16.96 s/GB), inside that block's 5 % gate. The sign agrees, and the size is not resolved.
- **On CPU alone, 64 is past the knee:** going from 64 to 512 saves 0.4–0.7 % of a symbol's CPU at every cell.
- **Transfer assumption:** x is fitted on Bulk rows. The sweep (§6) therefore runs at Bulk, and its Auto arms are
  reported only.

### 2.2 The costs: the hold

1. **Loop hold.** While a burst runs, acks, gap reports and timers wait.
   - The hold is c_w + b·ĉ, where ĉ is the loop's own time per emitted symbol: sender `busy` over the source rate
     `src` on `[DIAG]`, over ticks t ≥ 5 s (`loop_cost.out`).
   - ĉ reads 6.2–6.7 µs at c1s, 8.4–9.4 µs at c1d, 9.4–16.2 µs at c2 and 10.4–45.2 µs at c8, on the MAIN rows of
     three ledgers.
   - An ack that arrives during a burst waits half of it on average. That wait enters the app-echo RTT sample
     (ledger E01: the echo clock includes sender dwell), and it delays SACK release and NACK service.
2. **Wire time ahead of repair.** A burst puts b first sends into quinn's per-path FIFO at once. A repair or resend
   made in the next iteration then waits behind them (`sender-queue-law.md`: first sends, resends, repair and
   control share one FIFO).
   - At c2, a 64-burst is 6.9 ms of wire time against a 10 ms round trip. On main the store ends c2 bursts at depth
     ≈ 20 (2.2 ms).
   - Under the hand-off gate, β_i bounds this independently of b (§1.3). This derivation treats cost 2 as the gate's;
     the law below prices cost 1 only.
3. **Store held without transit** (§57a's hypothesis): about (b − 1)/2 store slots hold symbols that are still in
   quinn's queue. §57a read it UNDERPOWERED at c1s (paired −2.7 %, n = 6). This is cost 2 seen from the store.

### 2.3 What ends bursts today (bind fractions)

The §8 row comes from its `score.txt`, since no per-row logs were committed. The other rows are medians over rows of
the last `[DIAG]` `eb_end` line per client log (`eb_end.out`).

| ledger | cell / arm | depth | cap | store | tokens | drained |
|---|---|---|---|---|---|---|
| §8 re-run (927bb00), n = 16 | c1s-400 | 58.6 | 0.838 | 0.162 | 0.000 | 0.000 |
| | c1d-400 | 57.8 | 0.831 | 0.169 | 0.000 | 0.000 |
| | c2-100 | 20.5 | 0.005 | 0.994 | 0.000 | 0.000 |
| | c8-100 | 33.3 | 0.118 | 0.881 | 0.000 | 0.001 |
| `store-law-n1/same-session/final` MAIN, n = 5–6 | c1s / c1d / c2 / c8 | 53.6 / 47.5 / 21.4 / 35.9 | 0.684 / 0.529 / 0.008 / 0.140 | the rest | 0.000 | ≤ 0.001 |
| `anchor-diag` c1s by store pool, n = 3 | S192 → S2048 | 27.1 → 56.2 | 0.054 → 0.772 | the rest | 0.000 | 0.000 |
| `hoff68t` gate-on, full load (branch binary), n = 3 | c2 GA2 / GK2; c8 GK8 | 18.3 / 18.2; 17.5 | ≤ 0.003 | ≤ 0.016 | 0.000 | 0.98–0.995 (gate ends, filed as drained) |

The cap's bind fraction at c1 follows the store pool: 0.05 at a 192 pool, 0.77 at 2 048. At c2 and c8 the store (on
main) or the gate (on the branch) ends bursts before 64.

## 3. The law (alternative T)

### 3.1 Sentence and formula

*A burst may hold the sender loop for at most the share of the propagation round trip that the latency dial grants
to standing queue.* The bound is a time, checked per symbol, in the way quinn's time-bounded `WorkLimiter` works.

```text
   τ_b(δ)   =  q(δ) · RTprop_min                                    [s]
   q(δ)     =  (b(δ) + 1) / 30 ,   b(δ) = clamp( 2^(−½·log10(δ/δ_Auto)), ½, 2 )
   a burst ends at the first symbol boundary with   t − t_burst_start ≥ τ_b(δ),
              or at depth B_max = 512, or at store / tokens / intake / gate (the existing ends)
   floor: the symbol that woke the loop is always sent (depth ≥ 1)
```

The count equivalent, for comparison with today's constant, is (τ_b − c_w)/ĉ ≈ τ_b/ĉ.

### 3.2 Provenance per symbol

| symbol | provenance |
|---|---|
| q(δ) | cited: RFC 8289 §3.2, the 5–10 %-of-RTT setpoint band, mapped affinely onto b(δ) (`net/store_cap.rs:130` `codel_setpoint_q`; paper §6.1, A.5). The store cap already ships it, and owner decision 10 gives it to Copa's queue target |
| b(δ), δ_Auto = 0.5 | a declared dial and its anchor (`raptorpath-math` `span_horizon_b`, `DELTA_AUTO`; paper §5.4) |
| RTprop_min | measured, but **no honest estimator exists today**. It must be the minimum over live paths of a 10 s windowed minimum of raw wire RTT samples (BBR's filter, as cited for E03). Neither current clock qualifies: Copa's `min_rtt` reads the app-echo clock (E03 DISHONEST at c8), and `wire_rtt` is quinn's smoothed RTT (its row minimum reads 66–125 ms at c2). The minimum is over paths because one hold delays every path's acks |
| t − t_burst_start | measured: the emission step already stamps every symbol (`src_send_ts_us`), so no new clock read is needed |
| B_max = 512 | a resource bound stated outside the law: the largest burst batch staged per hand-off, carried over from today's env clamp. Declared, not derived, and gauged (§3.4) |
| floor 1 | definitional: the wake's own symbol. At depth 1 the law is the per-symbol control arm (`RWM_EMIT_BATCH=0`), so the gate's off arm is a point of the law |
| cold start | until the first RTprop sample, τ_b = 0 and the depth is 1. This lasts one round trip |

The shipped 64, the env clamp's floor of 2 and the "≈ 64 KB" comment leave the law. 512 stays as a declared backstop.

### 3.3 Shape

- **Units:** q is dimensionless and RTprop is in seconds, so τ_b is in seconds and is compared with elapsed
  seconds. The count equivalent is seconds over seconds per symbol, so symbols.
- **Order in N:** τ_b takes a minimum over paths, not a sum, so it does not grow with N.
  - At equal legs, N = 1 (c1s) and N = 2 (c1d) get the same τ_b: 0.11–0.13 ms (Realtime), 0.15–0.18 ms (Auto) and
    0.22–0.27 ms (Bulk) on the measured c1 floors of 2.2–2.7 ms.
  - The count equivalent falls from N = 1 to N = 2 (Bulk 33–43 → 24–29), because the loop's time per symbol rises
    from 6.2–6.7 to 8.4–9.4 µs. That is a measured property of the loop, not a term of the law.
  - The burst block reads no path count, so the pin `the_batching_path_reads_no_path_count` holds. RTprop_min is read
    outside the block's markers.
- **In path rate:** τ_b does not depend on rate. Its count equivalent depends on CPU speed, not on the link. A
  slow link still gets a long burst in count, and the wire time of that burst is cost 2, which belongs to the gate.
- **Monotonicity:** τ_b increases with RTprop. It decreases with δ, strictly on δ ∈ (0.005, 50), and is flat outside
  that range, where b(δ) is clamped. Realtime, which prices delay highest, gets the shortest hold.
- **In ρ:** τ_b reads no ρ. Batching at ρ < 1 is ADR-0084 site C5 (`rho-step-sites.md` §C5: the pause moves into the
  burst loop at every ρ), and τ_b composes with it unchanged.
- **Count equivalents at the presets** (Realtime / Auto / Bulk, `fit.out` §5):

  | cell | Realtime | Auto | Bulk |
  |---|---|---|---|
  | c1s | 17–22 | 22–29 | 33–43 |
  | c1d | 12–15 | 16–20 | 24–29 |
  | c2 | 32–66 | 42–87 | 64–131 |
  | c8 | 10–51 | 13–69 | 20–103 |

- **Sanity check, not provenance:** quinn bounds its own endpoint iteration at about 100 µs (`RECV_TIME_BOUND = 50 µs`
  per direction, quinn 0.11.9 `lib.rs:136`: "an endpoint iteration with a 50us sendmsg limit blocks the runtime for
  a maximum of about 100us"). τ_b at c1 falls in that range.

### 3.4 Clamps and gauges

The gauges change as follows:
- `eb_end` gains a `time:` class (the law's own end) and a `gate:` class (§1.3).
- `cap:` now counts B_max = 512 ends.
- A new `eb_floor` counts the depth-1 bursts that the law ended, where τ_b had already elapsed after the first
  symbol.
- A new `eb_tau_us` prints τ_b each tick.

A bind fraction is a class count over `eb_bursts`, on `[DIAG]`.

| gauge | predicted, Bulk: c1s / c1d / c2 / c8 | why |
|---|---|---|
| `time:` (the law) | 0.85–0.95 / 0.90–0.97 / ≤ 0.01 / 0.05–0.40 | c1: the counts (33–43, 24–29) sit below today's realised depth (≈ 58), so the law ends what 64 ended, and more. c2: the counts (≥ 64) sit above the store-ended depth (≈ 20). c8: the counts (20–103) straddle the depth (≈ 33) |
| `cap:` (B_max 512) | 0.000 everywhere | at Bulk the backstop binds only once RTprop_min ≥ 512·ĉ/q: 32–34 ms at c1s, 43–48 ms at c1d, 48–83 ms at c2 and 53–231 ms at c8 (`fit.out` §5). The measured cells sit at 2–12 ms. A WAN path past that boundary would bind it, and the gauge shows it |
| `eb_floor` (depth-1 law ends) | 0.000 everywhere, at every preset | τ_b ≥ 112 µs exceeds one symbol's loop time (≤ 45 µs) at all four cells |
| `tokens:` | 0.000 (cc_pace off by default) | as measured |

## 4. Is binding at c1 correct, or a defect?

- **Correct in kind.** A quantum exists to end the run while the intake still has more to give. At c1 the TUN
  intake is always backlogged and the store usually has room, so any quantum ends nearly every burst there. The
  `store` and `drained` ends are the cases where the quantum is slack. The analogy is a scheduler time slice that a
  CPU-bound task always uses up.
- **Rule 18 still applies to the constant.** Today the whole law is the number 64, and every c1 measurement of the
  emission path is taken through that number, which has no provenance. That is F03's PINNED: what binds is an
  arbitrary constant, not the fact that it binds.
  - Under T, the binding quantity is derived and moves with δ, RTprop and the loop's cost, and each of those is
    gauged. Its clamps are predicted at 0.000.
  - Under K, after the sweep, 64 becomes a declared constant whose flat region is measured. The c1 results taken
    through it then stand for any b in that region.
- **Earlier results:** §8's verdict stands (batching BETTER on CPU everywhere, goodput +41 % at c1d). That verdict
  is b ≈ 58 against b = 1; T lands between the two at c1 (24–43).

## 5. Alternatives, side by side

| | **T: time quantum q(δ)·RTprop** | **C: Copa queue, b = 1 + 2/δ** | **K: declared constant 64** |
|---|---|---|---|
| sentence | the hold is the dial's standing-queue share of the round trip | a b-burst's mean extra queue, (b − 1)/2, is at most Copa's equilibrium queue of 1/δ packets (paper A.7: `queue* = 1/δ`) | 64 is declared; no law |
| values (Realtime / Auto / Bulk) | c1s 17–22 / 22–29 / 33–43; c1d 12–15 / 16–20 / 24–29 | 1 / 5 / 401 at every cell | 64 / 64 / 64 |
| inputs | an honest RTprop (not available today, §3.2), and elapsed time | none | none |
| continuity in δ | yes (q is smooth, and clamped flat outside the presets) | yes (∝ 1/δ, integer part) | trivially (constant) |
| effect on S09 | retires the Realtime batching exclusion: Realtime batches with the shortest hold | reproduces the exclusion (b = 1 at Realtime) as a value, with no bit | batching at 64 at every δ: continuous, but Realtime's hold is 0.40–0.60 ms at c1 against its allowance of 0.11–0.13 ms (3–5.5× over) |
| predicted cost vs today | Bulk CPU +0.3 % (c1s, b ≈ 38) and +1.1 % (c1d, b ≈ 26); c1d goodput −1.1 % if CPU-bound. All inside §8's MDE | Auto, the default hint: CPU +6.3 % (c1s) and +9.7 % (c1d), c1d goodput ≈ −9 %. Bulk at 401 is §57a's "larger burst" direction (−2.7 %, unpowered) | none |
| provenance gap | the RTprop estimator (E03) | Copa's queue is the bottleneck's equilibrium, not the sender's FIFO; the substrate is BBR, and the legacy Copa ignores δ (paper §8.2) | 64 has none ("≈ 64 KB") |

**Recommendation:**
- **F03 closes on K, swept:** the done criterion's second branch, on the §6 Result.
- **T becomes the S09 mechanism** (companion §4.3) once an honest RTprop exists. T then needs its own build and an
  off-Bulk guard.
- C is not recommended.
- The advisor reviewed this framing at the end of the derivation. The pick is still the coordinator's.

**A fourth form was dropped.** Copa's utility, U = log(throughput) − δ·log(delay), maximised over b, gives
b* ≈ √(2·x·D/(δ·ĉ)) where throughput is CPU-bound and b* = 1 where it is not. CPU efficiency has no price in the
(δ, ρ, r) triangle, so this form throws away §8's CPU gain at link-bound cells. That is the underlying finding: the
dial prices delay against throughput, not CPU. Any burst law must therefore declare either a CPU tolerance or a
latency allowance. T declares the latency allowance, which is already cited.

## 6. Registered prediction (the deciding sweep)

**Block "F03 sweep": reported with scored rules, no build.** `RWM_EMIT_BURST` exists, and the values 4–128 lie
inside today's [2, 512] env clamp. Copy this block into `docs/status.md` as a pre-registration before any VM
contact (rule 11).

**Setup:**
- **Cells:** c1s-400 and c1d-400, the cells where the cap binds. §8's settings: Bulk (where x was fitted),
  `--window-reliable` (ρ = 1), `RWM_DIAG=1`.
- **Scored arms (Bulk):** b ∈ {4, 16, 32, 128} at n = 16 each, plus the control b = 64 as two arms, 64a and 64b, at
  n = 8 each, interleaved. The control pools to n = 16, and 64a against 64b is the in-session A/A.
  - Seeds 42/7, interleaved by replicate.
  - That is 80 rows per cell.
- **Reported-only arms (Auto, off-Bulk):** b ∈ {16, 64} at n = 8, at c1s only (16 rows). Bulk sends no repair
  slots, so it cannot see the hold's effect on the repair path. These arms show the direction.
- **Liveness (rule 1):** each row's `[GATES]` must echo its `RWM_EMIT_BURST`; otherwise the row is VOID.
- **Witness:** realised `eb_depth` ≤ b on every row, and at b ∈ {4, 16} the `cap:` end ≥ 0.9 at both cells.
  Otherwise the arm is VOID-NOT-BINDING.

**Predictions,** relative to the pooled b = 64 control (`fit.out` §2):

| clause | c1s b=4 | c1s b=16 | c1s b=32 | c1s b=128 | c1d b=4 | c1d b=16 | c1d b=32 | c1d b=128 |
|---|---|---|---|---|---|---|---|---|
| client CPU/dgram | +8.1 % | +1.6 % | +0.5 % | −0.2 … 0 % | +12.3 % | +2.4 % | +0.7 % | −0.35 … 0 % |
| goodput | WITHIN (c1s is not CPU-bound: §8 gave +4 % goodput for −25 % CPU) | WITHIN | WITHIN | WITHIN | −11 % (∝ 1/CPU) | −2.3 % | −0.7 % | WITHIN |
| mean ack delay from the hold | −0.18 ms | −0.14 ms | −0.09 ms | ≈ 0 | −0.24 ms | −0.19 ms | −0.12 ms | ≈ 0 |

**Tolerance per clause:** the larger of the in-session A/A difference (64a against 64b medians) and §8's relative MDE
(CPU 0.024 at c1s and 0.065 at c1d; goodput 0.049 and 0.056). Hold effects are REPORTED only; they are predicted
below resolution against a 14–20 ms operating RTT.

**Rules, read in order:**
1. **MODEL (positive control).** b = 4 CPU/dgram lies in +4 … +12 % at c1s and +6 … +18 % at c1d, that is, half to
   1.5× the prediction. If not, the overhead model of §2.1 is wrong, every number in §2 and §5 is void, and the law
   choice waits for a component bench of c_w and c_s.
2. **FLAT.** At b ∈ {16, 32, 128}, CPU and goodput are WITHIN tolerance of b = 64 at both cells. This is predicted
   for all six.
3. **K-CLOSE.** If MODEL and FLAT hold, F03 closes: 64 is recorded as a declared constant in a measured flat region
   [16, 128], with its bind fraction (§9). That region contains T's c1 values (24–43), so T's CPU cost at c1 is shown
   to be below resolution. T's adoption is the companion node's decision.
4. **CPU-FLOOR.** If FLAT fails at b = 16 (CPU or goodput WORSE beyond tolerance) but holds at 32, the CPU side binds
   above T's c1d Realtime and Auto values (12–20). F03 closes on K. T would then need a declared CPU floor
   b ≥ x(1 − ε)/ε, a new declared constant priced outside the dial, and that goes to the owner.
5. **RISING.** If b = 128 is BETTER than 64 beyond tolerance on goodput, longer bursts keep paying (fewer wakes, or
   receiver batching). F03 does not close on 64. The numbers go to the owner, with a follow-up arm at 256.

**Session:** about 176 rows at §8's ≈ 80 s per row, ≈ 3.9 h plus smoke and suites. Split it by cell if `LD_HARD`
requires.

**Post-gate note:** the hand-off gate has no c1 rows. If the gate merges before this block, one gate-on c1s smoke
row at b = 64 must show `cap:` ≥ 0.8. Otherwise the block re-registers.

## 7. Continuity tests that T's engine change carries (CLAUDE.md enforcement)

Pure-function tests on an extracted `burst_hold_us(δ, rtprop_min_us)`, or on its raptorpath-core home if the decision
moves there under ADR-0077:

- **±2 % through every preset:** for δ_p ∈ {50, 0.5, 0.005} and f ∈ {0.98, 1.02},
  `|τ_b(f·δ_p) − τ_b(δ_p)| ≤ 0.004·τ_b(δ_p)`. From `fit.py` §4, q moves at most 0.20 % at a nudge: Auto ±0.15 %, the
  Bulk upper nudge −0.20 %, the Realtime lower nudge +0.10 %. The other two nudges move 0, where b(δ) is clamped.
- **Absolute anchors at the presets** (RTprop 2 ms): τ_b = 100.0, 133.3 and 200.0 µs (q = 1/20, 1/15, 1/10).
- **N:** `burst_hold_us` takes the minimum RTprop. Tests at N = 1 and at N = 2 with equal legs (identical τ_b), and at
  N = 2 with legs of 2 and 10 ms (τ_b from 2 ms). No path count in the burst block (the existing pin).
- **Floor and ceiling:** τ_b = 0 gives depth 1, bit-identical to the `RWM_EMIT_BATCH=0` per-symbol path (the
  existing `t4_*` test, extended). A synthetic loop with ĉ = 0 stops at 512.
- **Unclamped shape (rule 17):** τ_b/RTprop equals q(δ) over δ ∈ [10⁻⁴, 10³], monotone non-increasing in δ, at RTprop
  from 0.1 ms to 1 s. These ranges go beyond any cell.
- **No hint, no ρ:** a source pin that the burst block and `burst_hold_us` read no `ProtocolHint`, no `reliable` and
  no ρ.

## 8. Proposed paper text

**Target: a new §6.9 "The emission burst (Law 0)", after §6.8** (`### 6.8 The hand-off reserve`, line 3149 on
f5b86db9; §7 starts at line 3290). Proposed text:

> ### 6.9 The emission burst (Law 0)
>
> The sender drains already-queued intake in bursts, so one loop wake (the `select!` iteration, the tail-deadline
> scan, the SACK drain, the pacing refresh, the owner hand-off, the taper/span recompute) is paid once per burst
> rather than once per symbol: `cpu(b) = c_s + c_w/b`. Status §8's two arms fit `x = c_w/c_s` at 0.13–0.35 at one
> path and 0.24–0.54 at two, so the overhead left at b = 64 is 0.2–0.8 % of a symbol. The price is the hold: while a
> burst runs, the loop reads no ack, gap report or timer. An ack that arrives meanwhile waits half the burst on
> average, a wait that enters the echo RTT and delays release and recovery. The bound is therefore a time, the dial's
> standing-queue share of the propagation round trip:
>
> ```text
>    τ_b(δ) = q(δ) · RTprop_min        a burst ends at the first symbol with  elapsed ≥ τ_b
> ```
>
> q(δ) is §6.1's CoDel setpoint, and RTprop_min the minimum over live paths of a windowed minimum of raw wire RTT
> samples. τ_b reads no path count, no rate and no ρ. On c1's 2.2–2.7 ms floor it is 0.11–0.13, 0.15–0.18 and
> 0.22–0.27 ms at Realtime, Auto and Bulk. The floor is the wake's own symbol (depth 1 is the per-symbol arm), and 512
> symbols is a declared backstop. The hand-off gate (§6.8), not τ_b, bounds the wire time a burst puts ahead of a
> repair in quinn's queue. Where the intake is always backlogged (c1), the bound ends most bursts, and that is its
> operating point. The dial prices delay against throughput, not CPU, so a burst law has to declare one allowance;
> this one declares the latency allowance the store law already cites. **Shipped:** b = 64 symbols, a declared
> constant (status §8; flat region per the F03 sweep). τ_b waits for an honest RTprop (ledger E03) and is the
> δ-continuous bound that batching at every δ needs (§5.10).

**Target: A.5, the line `burst b = emit_burst ...`** (line 5295). Replace it with:

> `   burst        b = 64 declared (flat region: F03 sweep);  derived form: ends at elapsed ≥ τ_b(δ) = q(δ)·RTprop_min (floor 1, backstop 512; every N, every ρ)   §6.9`

**Target: §11.2, the row `RWM_EMIT_BURST = 64`** (line 4814). Replace its middle columns with:

> | `RWM_EMIT_BURST = 64` (the burst bound b, Law 0) | `emit_burst_bound` (`net/emit_burst.rs`) | declared. The derived form is §6.9's τ_b(δ) = q(δ)·RTprop_min (33–43 / 24–29 symbols at c1s / c1d, Bulk). At 64 the overhead left is 0.2–0.8 % of a symbol (status §8 fit), and the loop hold is 0.40–0.60 ms at c1 against τ_b's 0.22–0.27 ms. The cap's bind fraction (`eb_end cap:`, 0.84 at c1) is the quantum's operating point; at c2/c8 the store (main) or the gate (branch) ends bursts first | the F03 sweep (b ∈ {4, 16, 32, 64, 128} at c1s/c1d, Bulk) |

**Target: §9.1's default-stack paragraph** (line 4433, "burst bound b = `RWM_EMIT_BURST` = 64, Law 0, A.5"): append
"declared; §6.9".

## 9. Proposed ledger text

**F03** (replace these fields):

```yaml
  formula: "burst <= 64 symbols (declared); derived form (burst-bound.md §3): end at elapsed >= tau_b(delta) = q(delta)*RTprop_min, floor 1, backstop 512"
  derivation: "burst-bound.md: a CPU/latency quantum. cpu(b) = c_s + c_w/b fitted on status §8 (x = c_w/c_s 0.13-0.54; overhead left at 64: 0.2-0.8 %); the hold priced by q(delta) (RFC 8289 §3.2 via codel_setpoint_q). 64 itself has no provenance"
  regime: "cap ends 0.838 (c1s), 0.831 (c1d), 0.005 (c2), 0.118 (c8) at §8; 0.05-0.77 at c1s across store pools 192-2048 (anchor-diag); at c1 the quantum's operating point (intake backlogged). Loop hold of 64: 0.40-0.60 ms at c1 against tau_b(Bulk) 0.22-0.27 ms"
  clamp: "today the law is the constant (gauge eb_end cap:). Derived form: floor 1 (definitional), backstop 512 (declared); gauges eb_end time:/cap:/gate:, eb_floor, eb_tau_us (proposed); both clamps predicted 0.000 at c1s/c1d/c2/c8"
  verdicts: ["PINNED(c1s,c1d)", UNDERIVED]   # after the F03 sweep reads K-CLOSE: [OK] as a declared constant in a measured flat region
  fix_class: "sweep (burst-bound.md §6) closes it as a declared constant; the derived time form ships with S09 once E03's honest RTprop exists"
  depends_on: []          # the sweep needs nothing; the time form depends on E03
  evidence: "burst-bound.md §2 (fit), §2.3 (bind table across ledgers), §6 (registered sweep); §57a b=256 UNDERPOWERED (paired -2.7 %, n = 6)"
```

**New row F08, the `cc_pace` token-bucket depth** (area flow control; P3, opt-in):

```yaml
- id: F08
  name: cc_pace token-bucket depth (src_rate * 4 ms, clamp [8, 64])
  loc: "net/mod.rs:2767"
  formula: "burst = clamp(src_rate * 0.004, 8, 64) tokens"
  derivation: "none (three constants)"
  regime: "cc_pace off by default (RWM_CC_PACE defaults to copa_wire); the tokens end reads 0.000 on every eb_end row read (burst-bound.md §2.3)"
  clamp: "[8, 64], no gauge"
  verdicts: [UNDERIVED]
  fix_class: "derive with the wire-mode pacer (§8.2) or delete with the arm"
```

**Hand-off gate gauge** (for the gate's merge, not this node): the burst loop's gate end
(`hg.check_live(..) == false`) needs its own `eb_end gate:` class. Today it is filed as `drained`, which reads
0.98–0.995 on the 68t gate-on full-load arms and hides which mechanism ends bursts under the gate.

## 10. Node close

- **Can it close on this doc alone?** No. The done criterion reads "derived as a CPU/latency quantum in the paper,
  or swept and recorded as a declared constant with its bind fraction." The derivation exists (§3), but it needs an
  estimator that the engine does not have, and its predicted cost turns on a measurement.
- **The evidence line that closes it** is the F03 sweep's Result in status, read under §6's rules:
  - On MODEL + FLAT (K-CLOSE), 64 is recorded as a declared constant in a measured flat region, with its bind
    fraction (the §11.2 row and the ledger F03 above), and §6.9's text goes into the paper. That is the done
    criterion's second branch, so the node closes.
  - On CPU-FLOOR, the node also closes on K, and the CPU floor goes to the owner with T.
  - On RISING, it does not close.
- **T's engine work belongs to the companion node** (S09) and queues behind gate-step2 and E03's honest RTprop:
  - `burst_hold_us` and the elapsed check in the burst block;
  - the `time:`, `gate:`, `eb_floor` and `eb_tau_us` gauges;
  - the taper-cache refresh at each burst start instead of every `bound` symbols.

  It changes the binary (`binid: expected-change`) and needs a guard with off-Bulk stages (Auto, and δ = 50 as a
  number), because the hold moves the repair path.

## Coordinator review note

- K-CLOSE is decided by CPU and goodput clauses on Bulk arms only; the loop-hold effect is REPORTED only
  (predicted below resolution). So a K-close records 64 as a declared constant on CPU evidence; it does
  not test the latency side of the model (§3 found 64 over τ_b at c1). That side stays with T and its
  honest-RTprop input (E03), and any engine change to the burst still needs an off-Bulk guard.
