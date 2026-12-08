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
  c2 cell, t_sym's value would therefore be degenerate in R04: only whether it is nonzero would matter.
  **Post hoc (§7.2), this does not hold in the engine:** on the sim's c2 cell `rsat` ranges 0.13–0.84 at W = 201,
  so the live ε̂ and σ² are not always in the saturated regime the sweep assumed. The degeneracy is a hypothesis for
  R04's ledger entry, not a finding; the paper text says so.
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

- **R04's ledger entry (not edited here).** Whether t_sym's value matters to r_sat on live inputs is open (§2.1,
  §7.2). Also open: r_burst's T_rtt and `derive_window` keep the same cold
  start (they read the EWMA; 0 until the first sample, then 8× low on the first sample), which this fix does not move.
- **Shipping.** Compiling the switch into the release binary is a `binid: expected-change` and needs its own off-Bulk
  VM guard, batched with fixes that share its inputs (CLAUDE.md, process rules).

## 7. Sim screen: results (2026-12-04)

Rows ran at `ce1632fa` (the engine code is unchanged since; later commits touch tests, the L1 forwarding list and
docs). Docker `rust:1-slim-bookworm`, release, `sim,test-seams`. Rows: `rate-startup-tsend/sim-screen.out`; scored as
registered by `rate-startup-tsend/score.py` into `score.out`. All 36 runs ended `client_ok`. Tags: [sim] from the
rows, [inferred] reasoning on them.

| # | verdict | reading |
|---|---|---|
| P0 | held | switch off: `rsat` = 1.0 on every tick before 3.5 s in all 12 Realtime and Auto runs; first cap at 4.00 s everywhere |
| P1a | held | switch on: first `rsat` < 1 on the 0.5 s tick in all 15 runs, `tsend=x` 9 900–22 800 sym/s there |
| P1b | held | `rsat` < 1 on 0.944–1.000 of ticks to the end of sending |
| P1c | **failed** | H's floor binds on 1.000 of ticks in `rt_g` and `au_g` but 0.00–0.89 in `rt_ng`, `au_ng`, `rt_main`: without the gate the queue lifts SRTT past 62.5 ms, so 8·SRTT > 0.5 s. The §2.2 premise (floor always binds at c2) is wrong for those arms; the clamp's bind fraction is arm-dependent, not degenerate |
| P2a | held | `rt_g` cod/src[0, 5): 0.253 → 0.185, 0.263 → 0.186, 0.288 → 0.188 |
| P2b | held | median reduction 0.077 (≥ 0.02) |
| P2c | held | E = cod/src[0, 5) − cod/src[5, end): +0.067/+0.083/+0.098 → −0.002/+0.003/−0.006: start-up repair now sits at the steady value |
| P2d | **failed** | the anchor term is bound at `cap` on 2 of 12 ticks in [0.5, 3.5) in 3 of 9 on-runs (`rt_g`/7, `rt_ng`/1, `rt_main`/7; 0.167 > 0.05); off, 0–6 of 12. Not read further: r_sat can sit above 0.5 at small W (§2.1, 0.51 at W = 16), which would let the 0.5 clamp bind [inferred] |
| P2e | held | cod/src[0, 5) falls in every gate-off and main run (`rt_ng` −0.04, `rt_main` −0.03, `au_ng` −0.02) |
| P2f | held | `au_g` unchanged (Δ ≤ 0.0002), `spare_bind` 0.994–1.000 both arms: T-send is invisible where the gate's predicate binds |
| P3 | held | `bulk_main` bit-identical: same virt, cod/src and event count on all three seeds |
| P4 | held | `rt_g` goodput ×1.0195, ×1.0269, ×1.0342 |

- **Steady repair does not move** [sim]: cod/src[5, end) is within 0.006 between arms in every cell. T-send removes the
  start-up excess only, as §6.3 of gate-realtime-goodput predicted for "D1 kept, T-send only".
- **The owner's ratio** (reported, not predicted; the sim is not the VM) [sim]: `rt_g` against `rt_main`, 100 MB,
  both switch off 0.998/0.994/0.986 (VM: 0.972); `rt_g` on against `rt_main` off 1.017/1.021/1.020; both on
  1.006/1.011/1.008. T-send also raises main at Realtime (`rt_main` ×1.011, ×1.010, ×1.011) and `bbr_rs` gate-off
  (×1.016, ×1.015, ×1.018), so it is not a gate-only fix: it changes main on every non-Bulk arm, as stated.
- **Size against the VM** [inferred]: in the sim the switch-off start-up excess of `rt_g` (E ≈ +0.08) is smaller
  than on the VM (cod/src 0–5 s about 0.30 against 0.26 steady); the sim's 2–3 % gain is a direction, not a VM
  forecast. The VM guard (off-Bulk, CLAUDE.md) decides.
- **Tick cadence (registration error).** §5 assumed 0.25 s `[SPAN]` ticks; they are 0.5 s apart (t = 0.0, 0.5,
  1.0, …), so "by the 0.5 s tick" is the first tick after t = 0, [0.5, 3.5) holds 6 ticks and P2d's 0.167 is one tick
  of six. The verdicts stand as scored.
- **CI test** `tsend_caps_by_half_second` passes (10 MB, seed 42: off, no cap before 1 s; on, cap at 0.50 s with
  x̂ = 22 446; cod/src 0.236 → 0.175).

### 7.2 Post hoc reads of the dumps (after the rows; `rate-startup-tsend/posthoc.py`, `posthoc.out`)

- **Law-level witness** [sim]: over [0.5, 3.5) the anchor term is bound at `sat` (R04's cap) on 4–6 of 6 ticks in
  every Realtime on-run and on 0 of 6 in every off-run; the off-runs read `free` or `cap` there. Median `rr` falls
  from 0.23–0.27 to 0.18–0.21 in `rt_g`. P2d's registered form failed, but the cap acts where it was meant to.
- **The `cap` ticks with the switch on** [sim]: six ticks across `rt_g`, `rt_ng`, `rt_main` (t = 1.0–10.0 s) read
  `a:mass/cap` with x̂ ≈ 22 600–23 000 and `rsat` 0.51–1.00: there r_sat itself sits at or above the 0.5 clamp, so
  the clamp binds first. `rsat` = 1.0 with x̂ > 0 occurs once (`rt_g`/7, t = 2.5 s): the grid's top, which main also
  reads on 4–8 % of VM ticks (ledger R04).
- **The `rsat` = 1.0, x = 0 ticks** at the very end of 12 on-runs (t ≈ 8.6–9.4 s, `wsize=2`, `ack=1`) are the
  receiver's ack sender, whose `[SPAN]` line precedes its `[DIAG]` and slips past the reader; that sender has no
  window acks, so its meter is never fed. One tick per run enters P1b's denominator; no verdict moves.
- **Degeneracy check** [sim]: at matched W = 201 in [4, 6] s, off (young EWMA t_sym) and on differ by up to 0.64 in
  `rsat` on some ticks and match on others; the runs have diverged by then (different ε̂), so this neither confirms nor
  refutes a t_sym effect, but the 0.13–0.84 range refutes "P_fec = 1 at the argmin on every tick" (§2.1).

### 7.1 Identity of the off arm

- Release binary, `cargo build --release --locked --bin raptorpath` from the crate dir (binid's command), Docker:
  main `80f855f1` and this branch hash identically (§8). Nothing of T-send is compiled without `test-seams`, and every
  edit to a release-compiled file sits on an existing line or after the file's last item.
- `bulk_main` rows are bit-identical between arms (P3); the sim golden fingerprints (`sim_determinism`) pass.

## 8. Verification

- Release binary (`raptorpath/`, `cargo build --release --locked --bin raptorpath`, `CARGO_INCREMENTAL=0`, Docker
  `rust:1-slim-bookworm`): main `80f855f1` and branch heads `ce1632fa` and `592b94b3` all
  `9357557f9d0e847a3e6e41a5eb230882a7f8a3f57b68fb1582e31c63434071b5`. No `binid: expected-change` line: none is
  intended.
- Red: `rate-startup-tsend/red.log` (`d47bb06c`, `window_mean` stubbed): five of six new unit tests fail.
- Green (`--lib --features test-seams`): every test passes except the two `rcvbuf` socket tests, which fail the same
  way on main `80f855f1` in the same container (the container's socket buffer limit, not this change).
  `decision_trace_pin` and `hotpath_pin` pass with no re-capture; the gate forwarding audit passes with
  `RWM_RATE_TSEND` in `tools/l1/lib.sh` and its echo registered.
- Sim, CI's command (`cargo test -p raptorpath --features sim,test-seams`, debug, `--cfg tokio_unstable`) at
  `592b94b3`: `sim_determinism` 6 passed (golden fingerprints unchanged, no re-capture), `sim_rate_tsend` 3 passed
  (5.5 s). `sim_rate_tsend` is added to CI's sim job; the unit tests need `test-seams`, which CI's lib jobs do not
  enable.
- **The switch is not live on the VM.** `tools/l1/lib.sh` forwards `RWM_RATE_TSEND` (the forwarding audit requires
  it), but the release binary does not read it: a VM arm that sets it is the control until the switch is compiled
  into release.
- CI's other jobs at `592b94b3`: `--lib --release` (default features) passes except the same two container `rcvbuf`
  tests; `--lib gates` 14 passed; `--test rho_deny_list` 2 passed.
