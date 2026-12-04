# T-send: R04's t_sym from a fast send-rate reading (fix for D2)

**Status:** derivation and sim screen registration, 2026-12-04, written before any sim row. Paper first: the formula
and its provenance are in `docs/fec-arq-model.md` §4.4 ("t_sym, the send slot time"). Branch `rate-startup-tsend`
from `main` `80f855f1`. Built behind `RWM_RATE_TSEND` (default off), compiled only with `test-seams`, so the release
binary does not change. No VM.

**Source.** `docs/derivations/gate-realtime-goodput.md` (branch `gate-realtime-goodput`, `bf9bd478`) §3.3 and §6.2:
defect D2 and fix candidate T-send, with the review corrections of §10 (the A* anchor is a windowed max, only its
horizon is reused; mean or max stated; every other reader of `throughput()` named; changes main on every arm).

## 1. The defect

R04's cap `r_sat` (`raptorpath_math::r_saturation`) reads `t_sym = s / throughput`, with `throughput` the report
task's send-rate EWMA (`control/estimator.rs` `record_throughput`, α = 0.125 from 0; fed by
`net/tasks/report.rs` every 2 s, the first tick only seeding the previous count). `t_sym = 0` until the first sample,
and `controller_rate` skips the cap at `t_sym = 0` (`r_sat` reads 1.0, "no cap"). On the VM the cap is absent through
3.5 s on every arm, and the anchor term sits at its 0.5 `max_overhead` cap on 28–30 of 48 first-2-s ticks
(gate-realtime-goodput §3.3).

## 2. The fix (paper §4.4)

```text
t_sym = 1 / x̂_send,i(t),    x̂_send,i(t) = Σ_{b ∈ B_i(t)} c_b / Σ_{b ∈ B_i(t)} Δt_b   once Σ Δt_b ≥ H/4
H = clamp(8·SRTT, 0.5 s, 10 s)
```

Per-symbol provenance is the paper's table. The choices the review asked to be stated:

- **Counter.** Path i's `symbols_sent` (source, repair and retransmissions), the counter the report feed already
  differences, not the A* anchor's input (one per sender, source symbols only, summed over paths at N = 2). It is
  differenced at each window ack of path i (`net/control_msg.rs`, the ADR-0013 stats block of `on_window_ack`, and the
  same block of the per-batch `on_ack`), with the engine clock (`crate::clock::now`, so the sim's paused clock
  drives it). The first feed only seeds the previous count, so the first bucket does not carry the sends made before
  it opened. Feeds with no new sends are skipped, as the report feed skips idle ticks.
- **Statistic.** The windowed **mean** Σc/ΣΔt over the buckets closed in (t − H, t]: r_sat's terms sum slot times, so
  they need the mean slot time. The A* anchor's windowed max is not used; neither is `mean_rate`'s max of two
  half-window means (its ratchet breaks the store cap's anchor-cap loop, which has no counterpart here). Bucket,
  horizon and clock-gap quarantine are the anchor's (`SendRateAnchor`, `control/anchor.rs`); the mean is a new
  method on it (`window_mean`), appended at the end of the file.
- **Cold and idle.** Before the first valid mean the law reads the shipped EWMA (0: no cap, as today). After it,
  x̂ holds its last valid value when the window has none (idle longer than H, quarantine).
- **Readers.** Only `RateInputs.t_sym` moves (r_sat and the inner-feedback floor, weight 0 by default). Unchanged, on
  the EWMA: `t_symbols` (r_burst's T_rtt, `fec_rate.rs` `rate_snapshot`), `derive_window` (`fec_rate.rs`, called from
  `sender_phases.rs`), `PathState::effective_goodput` (`scheduler/path.rs`), the two `throughput_bps` stores
  (`control_msg.rs`), the PathReport's `throughput_bps` (`report.rs`), and the A* rate with the anchor off
  (`emit_source.rs`, `(est.throughput() / s)`).
- **One switch, one site.** `RWM_RATE_TSEND` gates only the feed. With it off the meter is never fed, x̂ stays 0
  and the law reads the EWMA, so the off arm is the shipped law.

### 2.1 Shape (paper §4.4, checked here)

- **Units:** Σc/ΣΔt in symbols/s, t_sym in s/symbol; r_sat's tail_rec and tail_svc are seconds.
- **Monotonicity:** grid sweep of `r_saturation` (a Python copy of the Rust loop, `rate-startup-tsend/rsat_ts.py`):
  non-increasing in t_sym at every tested point; at ε̂ = 0.1, W = 128: 0.335 → 0.195 for t_sym 1 µs → 10 ms.
- **Degeneracy (a finding, not a fix).** Where P_fec has reached 1 at the argmin (ε̂ ≤ 0.03 with W ≥ 16 at c2's
  SRTTs), both remaining terms are t_sym times a function of r, so r_sat = √(B̂/(c(1−ε̂)W)) on the grid whatever
  t_sym is (0.255 at W = 64, 0.180 at W = 128, 0.125 at W = 256, for t_sym from 0.125× to 64× the c2 value). On the
  c2 cell, t_sym's value is therefore degenerate in R04: only whether it is nonzero matters. D2 is a presence
  defect, and mean against max cannot move r_sat there. CLAUDE.md (FORMULA-FIRST, MEASUREMENT DISCIPLINE 17/18) makes
  a law degenerate over its operating range a defect finding needing a ledger verdict on R04; this branch does not
  edit the ledger (§6).
- **N = 1 and N = 2:** per path, fed on the path's own acks; the law reads the worst-ε path's x̂ as it reads that
  path's EWMA today. Unit pins at N = 1 and N = 2 (§4).
- **δ, ρ:** not inputs; no branch on either, on a hint or on N. H reads SRTT only.

### 2.2 Warm time (prediction 1's arithmetic)

The first feed comes with the first window ack, about one SRTT after the first send. Before any RTT sample SRTT is
the 50 ms constructor value, so buckets are 25 ms and H = 0.5 s (8·50 ms = 0.4 s, floor). The mean is valid once
closed buckets span H/4 = 125 ms: about SRTT + 125 ms + one bucket ≈ 0.2 s on c2 (5 ± 3 ms each way). The first
0.25 s `[SPAN]` tick may or may not see it; the 0.5 s tick should. With c2's SRTT (≈ 10–40 ms under the queue), 8·SRTT
< 0.5 s, so the H floor is expected to bind on every tick (gauge `h`, §3).

## 3. Gauge

With the switch on, the data sender's `[SPAN]` line carries ` tsend=x<x̂ sym/s>/h<H ms>/s<8·SRTT ms>` (the worst-ε
path's meter; absent with the switch off, so the off arm's log is unchanged). H's floor bind fraction is the share of
ticks with `h500` and `s` < 500. `rsat=` already reads the law's own snapshot (`diag_r_sat` → `rate_snapshot`, the
same function `cadenced_repair_rate` reads), so the gauge and the law read one t_sym (pinned, §4).

## 4. Tests (red first)

Unit (`raptorpath/src/control/tsend.rs`, `--features test-seams`):
- `mean_of_a_constant_feed_is_its_rate`: 10 000 sym/s fed every 1 ms at SRTT 20 ms reads 10 000 ± 0.5 % once warm.
- `cold_until_a_quarter_horizon`: no reading before ΣΔt ≥ H/4, a reading after.
- `holds_through_idle`: after 3 s with no sends, x̂ is the last value, not 0.
- `first_feed_only_seeds`: a counter starting at 1 000 000 does not inflate the first bucket.
- `law_reads_one_over_xhat` (`fec_rate`): with x̂ set and the EWMA 0, `rate_snapshot`'s `t_sym` is s/(x̂·s) and
  `r_sat()` equals `r_saturation(…, t_sym)` < 1; with the meter unfed, the snapshot is bit-identical to the shipped one.
- `n1_and_n2`: two estimators fed at 10 000 and 30 000 sym/s each read their own rate (N = 2), one alone reads its
  own (N = 1).

Sim (`raptorpath/tests/sim_rate_tsend.rs`): the screen below (`RTS_SIM=1`, otherwise a no-op) and a CI test
`tsend_caps_by_half_second` (Realtime, gate on, 10 MB, seed 42: switch off rsat = 1.0 on every tick before 1 s; switch
on rsat < 1 by the 0.5 s tick and `tsend=x` > 0, the executes witness).

The existing pins run with the switch off and must pass unchanged: `decision_trace_pin`, `hotpath_pin`, the sim
golden fingerprints (`sim_determinism`), the lib tests in release.

## 5. Sim screen: registration (before any row)

**Cells.** c2 as in gate-realtime-goodput §9: `SIM_LEG0=100,5,3,0.0253,1500000,2`, one path, ρ = 1, 100 MB (a steady
phase past 5 s: 40 MB ended at 4.4–4.7 s in §11), seeds 42, 7, 1. Each cell runs with `RWM_RATE_TSEND` off and on.

| cell | hint | CC | gate | role |
|---|---|---|---|---|
| `rt_g` | Realtime | `bbr_rs` | on | the stack the owner goal is about |
| `rt_ng` | Realtime | `bbr_rs` | off | gate's share |
| `au_g` | Auto | `bbr_rs` | on | the clamp binds: T-send should be invisible |
| `au_ng` | Auto | `bbr_rs` | off | |
| `rt_main` | Realtime | main's default | off | main at Realtime (T-send changes main on every arm) |
| `bulk_main` | Bulk | main's default | off | main at Bulk |

**Readings** (data sender only, the §9.1 reader: a `[DIAG]` whose source total is below the running maximum is the
receiver's, and so are the lines after it). Ticks are 0.25 s. cod/src over a phase from `[DIAG] cum=` differences;
phases [0, 2), [0, 5), [5, end). `rsat` per `[SPAN]` tick; the `rlaw` anchor-term bound (`a:…/cap`); `rr`;
`[HOFF] spare_bind` median (gate cells); completion `virt` and outcome.

**Predictions** (each per seed unless named; all registered now):

| # | reading | prediction |
|---|---|---|
| P0 | setup: switch off, `rt_*`, `au_*` | `rsat` = 1.0000 on every tick with t < 3.5 s (D2 reproduces in the sim). If it fails, P1 and P2 read nothing |
| P1a | switch on, `rt_*`, `au_*`, `rt_main` | first tick with `rsat` < 1 at t ≤ 0.5 s, and `tsend=x` > 0 on that tick (executes witness) |
| P1b | same | `rsat` < 1 on ≥ 0.9 of ticks from 0.5 s to the end of sending |
| P1c | same, gauge | H's floor binds (`h500`, `s` < 500) on ≥ 0.9 of those ticks (reported as the clamp's bind fraction) |
| P2a | `rt_g` | cod/src over [0, 5) lower with the switch on, every seed |
| P2b | `rt_g` | median over seeds of that reduction ≥ 0.02 |
| P2c | `rt_g` | toward steady: \|E_on\| ≤ \|E_off\| + 0.01, E = cod/src[0, 5) − cod/src[5, end) |
| P2d | `rt_g`, `rt_ng`, `rt_main` | share of ticks in [0.5, 3.5) whose anchor term is bound at `cap`: ≤ 0.05 with the switch on (reported with the off value) |
| P2e | `rt_ng`, `rt_main`, `au_ng` | cod/src over [0, 5) not higher with the switch on, by more than 0.005 |
| P2f | `au_g` (invisible) | \|Δ cod/src[0, 5)\| ≤ 0.01; witness: `spare_bind` median ≥ 0.9 both arms |
| P3 | `bulk_main` | \|virt_on / virt_off − 1\| ≤ 0.005 and \|Δ cod/src[0, end)\| ≤ 0.005 |
| P4 | `rt_g` | goodput (100 MB / virt) not lower with the switch on, on ≥ 2 of 3 seeds |

**Reported, not predicted:** `rt_g` on against `rt_main` off (the owner's ratio, ≥ 0.98 wanted; the sim is not the VM,
§11.4 of gate-realtime-goodput), the same with the switch on in both, and source sent by 2 s and 5 s.

**What a pass shows, and what it does not.** P0–P1 show the mechanism (the cap is on by 0.5 s instead of 3.5 s) and
that the new reading executes. P2–P4 show the direction and rough size of the start-up repair change in the engine's
own code on a paused clock. They do not stand in for the off-Bulk VM guard the default flip needs
(`guard-offbulk.md`), and P3 says nothing about Bulk's goodput on the VM.

## 6. Open

- **Ledger verdict on R04 (not edited here).** t_sym is degenerate in r_sat at c2 (§2.1); after T-send, R04's
  start-up value is set by ε̂, σ² and W alone. Also open: r_burst's T_rtt and `derive_window` keep the same cold
  start (they read the EWMA; 0 until the first sample, then 8× low on the first sample), which this fix does not move.
- **Shipping.** Compiling the switch into the release binary is a `binid: expected-change` and needs its own off-Bulk
  VM guard, batched with fixes that share its inputs (CLAUDE.md, process rules).
