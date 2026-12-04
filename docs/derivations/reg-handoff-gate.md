# DRAFT: the hand-off gate on `bbr_rs` against main, in two steps (pre-registration draft)

**Status.** A draft for the coordinator to register as status sections. No row has run, and nothing in it is built.
- It replaces the §48d draft (`reg-48d-draft.md` on `w1r2`), which does not run as a scored session (`sender-queue-law.md` §1.4, §6).
- Rulings (coordinator and Fable, 2026-11-26):
  - The promotion candidate is `bbrrs-r4` plus the hand-off gate.
  - The session runs in two steps: a reported-only diagnostic first, then a scored two-arm session.
  - The δ seat stays open, so the gate is δ-free and the store law is unchanged.
  - Reading cwnd and in-flight is allowed for the diagnostic, behind a default-off environment arm (Q-S10).
  - Promotion at ρ < 1 is blocked on the three-knob lifetime (Q-S11).
- The law is paper §6.8, revision 4. L uses realized timer waits, and the repair clamp is the last-turn predicate. Its derivation and the §48b evidence are in `docs/derivations/sender-queue-law.md`.

## 1. Arms and trees

| arm | tree | env | role |
|---|---|---|---|
| **BASE** | step 1: main at launch plus the gauge commit (§2 item 1, `RWM_DIAG`-gated, no law input), as a session tree pinned by amendment with both shas. Step 2: **unmodified main** at launch, so the verdict's BASE carries no new code | default (quinn's BBR) | baseline |
| **R4** | `bbrrs-r4` (`fa9947dd`: §48 window law, `[QCC]`, one-round ProbeRtt, send-record ring), merged with BASE, plus the gate commit (§2 item 2) | `RWM_QUIC_CC=bbr_rs`, the gate's arm **off** | `bbr_rs` alone. Step 1 only |
| **GATE** | the same binary as R4 | `RWM_QUIC_CC=bbr_rs`, the gate's arm **on** | the candidate |

- R4 and GATE share one binary, so the gate's effect is one environment arm wide.
  - **Behind the arm:** the gate, the owner's republish timer, the poll arming on the gate's pause, the `RouteProbe` cwnd atomic (the law's input) and the predicate clamp.
  - With the arm off, R4 runs `bbrrs-r4`'s code paths plus one branch on the arm per producer turn and per owner poll. Its CPU differs from `bbrrs-r4` only by that branch, which the host ns bench bounds before launch.
  - The `[HOFF]` gauges are `RWM_DIAG`-gated, as every row runs with `RWM_DIAG=1`. They cost equally in every step-1 arm.
- **Pre-launch diff checks.**
  - `git diff --stat BASE R4tree -- raptorpath/src` lists §48b's file list plus the gate's files.
  - With the arm off, R4's decision traces equal `bbrrs-r4`'s, byte for byte, on the host sims. That is the arm's identity check.
- **No pacing seam** in any arm. `RWM_BBR_PROBERTT_ROUNDS` is unset.

## 2. What must be built first (each its own commit, red first where marked)

1. **Gauges, reported only, in every arm**, on a new `[HOFF]` line at the `[DIAG]` cadence.
   - **The hand-off backlog B_i:** the producer's staged count minus quinn's `tx`. Printed as p50, p95 and max, beside quinn's queue depth (`hand − tx`).
   - **The gate's inputs:** β_i, R_i, L_i and its four terms: τ̂_o and τ̂_p, the realized timer waits as p99, with their floor binds; ℓ̂_o p99, which is new, since `[IOWN]` has only a mean; and ℓ̂_p p99.
   - **`owner_timer_wakes`,** and how each producer turn for a path ended (dry, or gate closed): the predicate's input.
   - **Quinn's in-flight F_i and window cwnd_i** (for `bbr_rs`, min(cwnd, w_rec)), as gauges from the `RouteProbe` wrapper's `on_end_acks` and the inner `window()`. They exist under quinn's BBR too. A read counter shows that `congestion_state()` is not used.
   - **Its `app_limited` share,** also from `RouteProbe`.
   - **`infl_vs_out`:** the engine's `in_flight` against Σ(F_i/s + B_i).
   - **The rest:** `fifo_wait_resend_i`, `reopen_i`, `starve_i`, `batch_i`, `hand_bind_i`, `spare_bind_i`, `store_pin`.
   - **A `gate=on/off` token,** the execution witness.
2. **The gate commit** (paper §6.8), behind its default-off environment arm, which is an experiment arm and not a dial. It contains:
   - first-send admission while B_i < β_i, at every hint and ρ. Control, resends and repair are exempt from the bound and count in B_i;
   - the 1 ms backpressure poll armed on the gate's pause at every ρ, not only under `tx_paused = reliable && …`;
   - the owner's republish every VIEW_REFRESH while its last published queue was non-empty;
   - the clamp's predicate at the existing `min(r, spare)` seats (`emit_source.rs` cadence, `fec_rate.rs` taper grant). spare_i is 0 if path i refused a first send in the last completed turn, else +∞. It is held through the turn, and store-full turns leave it unchanged. `Scheduler::spare_capacity` changes from the min to the max over active paths, and repair placement reads spare_i.
   - **Not in it:** placement's load term, any store-law or δ change, any ρ < 1 law.
3. **Red-first tests,** with the absolute anchors of `sender-queue-law.md` §7:
   - gate decision: β = 53.83 (hand at 53, not at 54); second leg 12.29 (hand at 12, not at 13); cold start 27.25;
   - no dial is read;
   - the predicate: 250 repairs per 1 000 dry turns, 0 when the gate closes; at N = 2, 250 repairs, all on the dry leg;
   - the two-leg burst;
   - the resend's wait;
   - **β bounded across a 1.5 s silence:** [48.4, 59.2], against ≈ 19 000 on the measured-interval form;
   - **reopen without inbound traffic:** within 2.2 ms of virtual time, against ≥ 100 ms on today's owner. This is a logic test; the realized L is read on the VM;
   - **repair at β < 1:** exactly 250 repairs per 1 000 sources;
   - **the post-outage drain witness** in the L0 netem loopback: `spare_bind` ≥ 0.5 and drain coded share ≤ 0.2 × pre-outage;
   - **the arm-off identity.**
4. **Suites** on the R4/GATE binary, as §48b item 5. The host gate `GATE-HO PASS` requires every item-3 test green, and every red-first test red on the pre-gate tree, before any VM contact.

## 3. Step 1: diagnostic (reported only, no label)

| cell | hint | size | rows per arm |
|---|---|---|---|
| c2-100 | Bulk | 600 MB | 3 |
| c8-100 | Bulk | 600 MB | 3 |
| c2-100 | Auto | 600 MB | 3 |
| c2-100, low rate | Realtime, ρ = 1 (`window_reliable: true` witnessed), the source paced at a call rate (≈ 36 datagrams/s) with §51 Block E's pacing mechanism | 60 s | 3 |
| c2-100, paced (headroom) | Auto, the source paced at ≈ 70 % of the link, with the same mechanism | 600 MB or 60 s | 3 |
| c2-100, bursty (headroom) | Realtime, ρ = 1, frames of ≈ 10 datagrams every 33 ms with the same mechanism (or `UNBUILT`) | 60 s | 3 |

- **Rows.** 6 cells × 3 arms × 3 rows (seed 42 × 3) = 54, interleaved.
  - If the harness has no source pacing, the three paced cells read `UNBUILT`. The host tests of §2 (repair at β < 1, and the predicate) are then the only witnesses, and step 2 waits for the owner.
- **Cost.** About 50 min of rows plus builds and suites.

**What step 1 reads, with a rule before step 2 for each.**

| item | reading | before step 2 |
|---|---|---|
| **c8 server CPU** (predicted failure) | `cpu_srv/GB` GATE/BASE and R4/BASE; `batch_i` and tx batches per leg; `[IOWN]` per-leg polls and drains | GATE/BASE > 1.03, or `batch_i` < 0.9 × R4's on a leg: diagnose (finer I/O from admission, or the window's pacer bursts as in §48b), then fix or register the cost as priced, with its own number |
| **c2 goodput** (predicted failure) | goodput GATE/BASE and R4/BASE; `starve_i`; `reopen_i` (p99 ≤ L); τ̂_o measured against its assumed 2 ms; ProbeRtt counters (`qrn`, `qrus`, `qrb`, `qab`); `app_limited_i` | GATE/BASE < 0.995: attribute it to starvation, reopen latency, ProbeRtt or the unattributed rest, then fix or price it |
| **Gate executes** | `gate=on` on GATE rows; `hand_bind` > 0.5 at c2 Bulk; B p95 ≤ β + one batch; RouteProbe reads > 0 and `congestion_state()` reads = 0 | any failure: harness or build fault; stop |
| **Clamp at Auto** | `spare_bind`; coded share GATE against R4 | reported; a coded share on GATE ≥ R4's while `hand_bind` > 0.5 means the clamp is inert, so stop |
| **Clamp with headroom** (paced cell) | `spare_bind` on GATE; coded share GATE against R4 | `spare_bind` > 0.05, or a coded share outside R4's ± A/A: the clamp binds with headroom, so stop |
| **Bursts with headroom** (bursty cell; the registered limit of §6.8) | frame completion time GATE against R4; repairs per source; `hand_bind` | completion + L·(frame/β − 1) or more, or repairs per source < 0.9 r: the limit binds. β then takes quinn's bucket term (re-derived and re-reviewed) before step 2 |
| **Low rate** | repairs per source against the rate law's r (from the `[DIAG]` rate echo); B max; first-send delay against R4 | repairs per source outside r ± 5 % or B max > 2: the β < 1 handling fails, so stop |
| **§8.4 step in time** | β and spare across ProbeRtt episodes (`qm = R`) | reported, for the amendment decision |

**Step 1 predictions (ratios against BASE).**

| cell | readout | R4 / BASE | GATE / BASE |
|---|---|---|---|
| c2 Bulk | goodput | 0.987–0.995 | 0.985–0.998 |
| c2 Bulk | A_x | 0.97–1.04 (≈ 206 ms) | 0.13–0.18 (≈ 28–37 ms) |
| c2 Bulk | in-order delay mean | 0.98–1.06 | 0.15–0.40 |
| c2 Bulk | cpu_cli/GB, cpu_srv/GB | 0.96–1.00, 0.94–1.00 | 0.96–1.04, 0.94–1.04 |
| c8 Bulk | goodput | 0.974–0.988 | 0.985–1.05 |
| c8 Bulk | A_x fast; slow | 0.55–0.80; 0.90–1.15 | 0.13–0.20; 0.36–0.47 |
| c8 Bulk | in-order delay mean | 1.30–1.60 | 0.30–0.90 |
| c8 Bulk | cpu_srv/GB | 1.035–1.065 | 1.03–1.07 (β ≥ 2.3 × batch, so admission is not expected to make I/O finer) |
| c2 Auto | coded share | as BASE ± 30 % | ≤ 0.3 × R4's |
| low rate (Realtime ρ = 1) | repairs per source | = r | = r (±5 %); B max ≤ 2 |
| paced (headroom) | `spare_bind`; coded share | — | ≤ 0.05; within A/A of R4's |
| bursty (headroom) | frame completion; repairs per source | — | the limit is predicted to bind in ProbeBw (β ≈ 3 against a 10-datagram frame): + 2 L to + 3 L per frame and repairs cut on most frames |

With n = 3 these are directional readings, not tests.

## 4. Step 2: the scored session, two arms (GATE against BASE)

Step 2 is registered only after step 1's rules are cleared, and with any priced cost written in.

| stage | cells | rows | role |
|---|---|---|---|
| **G, the guard** | plan 41d exactly: c1s and c1d at guard size, c2 and c8 at 600 MB, Bulk, `--window-reliable`, 12 + 12, rank-minp v2, 10 000 relabellings, seed 4141, PASS iff p > 0.05 | 96 | scored |
| **A, Auto** | c2 and c8 at 600 MB | 12 + 12 per cell, 48 | reported. Witnesses: cod > 0 on BASE (`VOID-NOREPAIR` otherwise); `hand_bind` > 0 on GATE (`VOID-INERT` otherwise) |
| **R, Realtime** | c2 at 100 MB, ρ = 1 witnessed by `window_reliable: true` on both ends (plan 64's stage R pattern) | 12 + 12, 24 | reported |
| **L, low rate** | step 1's low-rate cell (Realtime ρ = 1) | 6 + 6, 12 | reported. A witness of the β < 1 handling |
| **P, paced headroom** | step 1's paced cell | 6 + 6, 12 | reported. A witness that the clamp does not bind with headroom |
| **B, bursty** | step 1's bursty cell, if the burst limit is resolved | 6 + 6, 12 | reported |

- **ρ < 1 is not run.** Promotion there is blocked on the three-knob lifetime (Q-S11).
- **Post-outage drain.** The VM harness cannot cut a link, so the three-knob verdict's witness (`spare_bind` in a post-outage drain with repair on) is the host L0 netem test of §2, re-run on the pinned binary. A VM stage is added if the harness gains a link cut.
- **Cost.** About 3.2 h of rows. Set `LD_HARD` at launch + 5 h.

**Step 2 predictions.**

| cell | scored clause (GATE / BASE) | band |
|---|---|---|
| c1s | goodput; cpu_cli/GB; cpu_srv/GB | 0.97–1.03; 0.95–1.01; 0.96–1.02 (the gate rarely binds at c1s) |
| c1d | goodput | 0.98–1.06 |
| c2 | goodput; cpu_cli/GB; cpu_srv/GB; in-order delay mean | 0.985–0.998; 0.96–1.04; 0.94–1.04; 0.15–0.40 |
| c8 | goodput; cpu_cli/GB; cpu_srv/GB; in-order delay mean | 0.985–1.05; 1.00–1.035; 1.03–1.07; 0.30–0.90 |

- **Reported:** A_x per leg as in step 1 (c1s ≈ R4's, since β ≈ 920 exceeds its queue of 715 there); wire RTT 0.17–0.29 at c2, 0.17–0.28 and 0.35–0.45 on c8's legs, 1.15–1.60 at c1s; stage A's coded share ≤ 0.3 × BASE's under saturation; stage R's A_x 0.12–0.20.
- **The label, as predicted now:** PASS ≈ 0.35, through c8 `cpu_srv/GB` or c2 goodput. Step 1 exists to move this before scoring.
- **Witnesses and bind gauges** are as in step 1, with the same stop rules.
- **Saturating transfers off Bulk run without proactive repair under the predicate.** Stage A's coded share ≤ 0.3 × BASE's is that effect, and it is a deliberate change, not a fault.

## 5. Decision rule (step 2)

1. **NO VERDICT** if `GATE-HO` failed, a stage is incomplete, or more than 4 witness-voided slots occur in a stage.
2. **Stage G PASS**, with no step-1 stop rule firing in step 2 and stage L's witness holding: the merge question goes to the owner. The question is GATE as the new default (`bbr_rs` with the gate on), by an ADR superseding ADR-0054's default and amending paper §8.4. Promotion holds at ρ = 1 only.
3. **Anything else** goes to the owner, with step 1's R4 readings beside it.
4. **Nothing merges automatically,** and nothing merges on stage G alone (`meas-guard-bulk-blind`).

## 6. Open before registration

- **Harness work:** the plan number, the `[HOFF]` parser, step 1's three-arm interleave, stage L's pacing, and step 2's stage A and L witnesses.
- **The owner's acceptance of the §8.4 amendment** before step 2.
- **The A/A resolution** of the new readouts (A_x, `[HOFF]`).

## 7. Step 1 result and Amendment 1 (2026-11-27, post-data)

**Step 1 ran** as plan 68 on the VM: 27 of 54 rows (K2, K8, A2 at 3 rows per arm; LR, PC, BU unbuilt, because the pacer was not in either tree). Ledger in `docs/l1-raw/hoff68/`. Reported only. Readouts, GATE against BASE (medians, n = 3, one seed):

| cell | in-order delay | goodput | client CPU/GB | server CPU/GB | coded share |
|---|---|---|---|---|---|
| c2 Bulk | 344 → 41 ms | −1.0 % | +7 % | +11 % | 0.004 → 0.004 |
| c8 Bulk | 4.23 → 0.12 s | +10.1 % | +7 % | −16 % | 0.005 → 0.004 |
| c2 Auto | 392 → 45 ms | +17.5 % | −23 % | −20 % | 0.064 → 0.005 |

- **R4 alone** (`bbr_rs`, gate off) is within ±1.5 % of BASE on goodput at every cell; c8 in-order delay is +45 %.
- **Auto's goodput gain is repair switched off.** The predicate cuts proactive repair on a saturated path (§6.8, the registered "saturating transfers lose proactive repair"). So GATE at Auto equals GATE at Bulk (89.6 against 89.4 Mbit).
- **Execution witness:** 721 620 first-send refusals on GATE rows; `gate=on` and the `[GATES]` echo are 1 on both ends.
- **Reopen latency:** the maximum is 17–56 ms against L ≈ 6.2 ms, not within L as §6.8 claims. Open.
- **DIAG68 items** (registered "diagnose before step 2"):
  - c2 Bulk goodput GATE/BASE 0.990 < 0.995;
  - c8 leg-0 batch 16.7 < 0.9 × R4's 25.7.

**The stop rule "B p95 ≤ β + one batch" fired on all 9 GATE rows.** The excess is 75–170 datagrams, in 16–30 % of 0.25 s windows. The worst windows sit near t ≈ x0.3 s, where β (one end-of-window sample) is back near 100, quinn's queue `dgq` holds about 90, and B p95 reads up to 285. The current gauge cannot separate the four candidate causes:
- exempt traffic;
- β moving within the window;
- first sends past the bound (the bypass paths, or `admits` at B = 0 or an undefined β);
- an owner stall (staged but not yet handed to quinn).

Step 2 does not run on this.

**Amendment 1** (post-data, so labelled):
- **(a)** The B-over-β line is reported, not a stop. As worded, it compares a window p95 against one end sample of a moving bound, and would fire on every step-2 row.
- **(b)** The law's own witness replaces it: `fs_over`, first sends staged while B ≥ β, must be 0 on every GATE row (`STOP68` otherwise). The bypass paths are counted separately (`fs_bypass`). The exempt part of the excess, β p5/p50/p95, the owner's longest drain gap and the staged-but-unhanded maximum are reported beside it.
- **(c)** A rerun, plan 68r, carries these counters on the 9 GATE rows plus LR and PC at three arms, with the pacer restored in both trees (4ee1df9b ported).
- **(d)** Step 2 waits for 68r. If 68r shows `fs_over` > 0, the gate is at fault and is fixed before step 2. If the excess is exempt traffic or an owner stall, it goes to the derivation (§6.8's bound on exempt traffic) before step 2.

## 8. Plan 68r result (2026-11-27, post-data, reported only)

**Ran** on the VM: 36 of 36 rows, n = 3, seed 42, `stops=20`. CAND `5fd66615` (gate tree `269c11fe`, witness counters + pacer), BASE `ac46d5f1` (`4b245251` + pacer). Pre-flight: gate-tree build, release lib, loopback, `sim_determinism` and `sim_cross_os` green; gate-off sim traces identical to `f80715eb` (0 of 14 differ). Ledger and report in `docs/l1-raw/hoff68r/`.

**New arm Q** ("gate alone": the CAND binary on quinn's BBR, `RWM_HOFF_GATE=1`) separates the two changes that GATE against BASE bundles. On the K cells, BASE and R4 come from the plan-68 ledger (older binaries, cross-session); GATE's repeat is the drift witness (goodput within 1 %, K2 delay 41 → 49 ms). GATE against Q is the clean within-session pair.

| cell | in-order mean, BASE / Q / GATE | GATE p99 / max | goodput Q/BASE, GATE/BASE |
|---|---|---|---|
| c2 Bulk (K2) | 344 / 239 / 49 ms | 118 / 217 ms | 0.998, 0.994 |
| c8 Bulk (K8) | 4 233 / 1 491 / 123 ms | 293 / 445 ms | 1.073, 1.103 |
| c2 Auto (A2) | 392 / 199 / 46 ms | 110 / 248 ms | 1.151, 1.177 |

- **Attribution:** the gate alone removes 30–65 % of the delay and most of the goodput gain; the delay reaches 40–120 ms only with `bbr_rs` and the gate together. "The gain comes from the gate" stays withdrawn; both are needed. K2 goodput differences are inside cross-session drift.
- **CPU:** GATE and Q both pay +5–13 % CPU per GB on K2 and K8 client. Part of it is the new witness (a view read per first send), so it is not booked to the gate law.

**Auto with headroom (PC, Auto paced at 70 % of the link):** repair comes back. Coded share GATE 0.133 against BASE 0.136, `spare_bind` 0.018, goodput equal, in-order p99 40.5 against 41.8 ms, max 70 against 182 ms. The report's own label for the coded-share reading is A/A-UNRESOLVED. 70–100 % load is unmeasured.
- **Ledger verdict (CLAUDE.md, pinned clamp):** on a saturated path the predicate pins repair off (`spare_bind` 0.99), and GATE at Auto equals GATE at Bulk on every readout (A2 and K2 both 89.8 Mbit). Measured range: the clamp is pinned at 100 % offered load and nearly free at 70 %. With the gate, δ has no effect between Auto and Bulk on a full link. That is the predicate's registered behaviour (§6.8), recorded here as a finding with its range, not a footnote.
- **Worst-case delay:** BA2 has no percentiles (old ledger); GA2's max (248 ms) is below BA2's mean (392 ms).
- **Bursty Realtime (BU):** still unbuilt (no bursty-frame source), so unproven.

**Stops:**
- **`fs_over` (14 stops, on GATE and Q rows):** 1–13 first sends per row staged with B ≥ β through no tagged site, out of about 1.5 M first sends; `fs_bypass` (deferred intake) 0–22. Amendment 1(b) makes this the stop, so step 2 waits. The witness reads the view again after the gate's own check, so the count may be read skew; the data cannot tell skew from an untagged path.
- **Low rate (6 stops, GLR):** repairs per source 0.023–0.026 against the law's r ≈ 0.44–0.47, and B max 3 > 2. BASE and R4 read the same (0.022–0.027, B max 3–4), so it is not the gate. It is a separate finding: at 36 datagrams/s Realtime the engine sends about 2.5 % repair where its own r reads about 0.45 (or the rule compares different quantities). Open; the B ≤ 2 premise is wrong on every arm.

**What lets B exceed β (the read B-over-β line, 14 rows):** first sends are ruled out (≤ 13 + 22 per 1.5 M). Exempt traffic is 0 of the worst excess at K2 and K8 leg 0, but a real part at A2 (39 of 81) and K8 leg 1 (55 of 68). The unbooked rest lumps "β dipped" (β p5 down to 14 against p50 80) with "the owner had not drained" (`pend_max` 122–168, `own_gap_max` 43–166 ms). Narrowed to those two; a per-window join (end-sample β against p50, beside `pend_max` and `own_gap_max`) separates them.

**Other open:** Q K8 leg 1's `own_gap_max` reaches 2.0 s (an owner stall on quinn's BBR); reopen latency max 18.9 ms against L 6.3 ms; the c8 leg-0 batch DIAG68 item stands (16.8 against 25.7).

**Next:** the per-window join; decide whether `fs_over` is read skew (red-first test in `hoff_gate_tests.rs` with the check and the witness read at the same instant); then step 2's registration.

## 9. 68r diagnosis (post-data)

Read from the 68r raw `[HOFF]`, `[QCC]`, `[DIAG]` and `[SPAN]` lines in `docs/l1-raw/hoff68r/`. Engine lines cite the gate tree `269c11fe`. Nothing was rerun.

### 9.1 What lets B exceed β

**Rule, fixed before any count was taken.**
- *Population:* every gate=on window at t ≥ 2 s, per path, with E = B p95 − β(end sample) > batch. "Worst" means the top 3 by E per (row, path).
- *Flags:* all fields except `ex_max` are window extremes, so each flag means "consistent with".
  - **A**: B p95 − β p50 ≤ batch.
  - **U**: B max ≤ max(β p95 of this window, β p95 of the previous one) + batch. This means the backlog was admitted under a higher β that then fell.
  - **O**: `pend_max` ≥ 3 batches and `own_gap_max` (this window or the next) ≥ L.
  - **X**: the exempt part of `ex_max` ≥ half its total.
- *Primary class:* A or U gives "β moved"; else O gives "owner"; else X gives "exempt"; else "unexplained".

**Counts.** Over-batch windows on the GATE rows, by primary class:

| GATE rows | over-batch windows | β moved | owner | exempt | unexplained | worst 3 per row |
|---|---|---|---|---|---|---|
| A2, K2, K8 leg 0 | 436 | 412 | 18 | 1 | 5 | β moved 22, owner 5 |
| K8 leg 1 | 113 | 40 | 10 | 62 | 1 | exempt 5, β moved 3, owner 1 |

- The 18 "owner" windows on leg 0 fail U by only 1.0–3.2 batches. They are measured against β's p95, not its maximum.
- Q rows (quinn's BBR) read the same: 145 of 172 over-batch windows are "β moved".

**Answer: mostly cause (a), β moving.**
- In the worst windows β p95 is about 1.5–3 times its p50 (e.g. 257 against 87). The gate admits up to that β, then β falls back while B drains at R.
- Flag split on leg 0: U without A in 291 windows, A and U in 121, A alone in 0. So β spiked up and fell back; it did not dip below its median.
- In 412 of 436 windows B max stayed within one batch of the highest β p95 of the window (or the one before), so the gate held its bound at admission. The 18 "owner" windows exceed it by 1.0–3.2 batches.
- **Part of the excess is real.** `ex_max` total, the one same-instant reading (B − live β at a turn end), is over the 436 windows:
  - p50 16 (about 1 batch), p90 44, max 92 (5 batches), against a median E of about 1.7 times that;
  - booked at that turn end: first sends of the open turn 8 587, exempt 3 148, against a total of 9 554;
  - unbooked carry-in: p50 0.
- **So roughly 60 % of E is B standing above the live β at a turn end**, built from that turn's own first sends and exempt datagrams. Each first send passed `B < β` (`fs_over` ≈ 0), so the excess comes either from β falling within the turn or from the read skew still open for `fs_over`. The rest of E is the p95-against-end-sample artifact Amendment 1(a) named.
- **This agrees with §8's exempt split** (A2: 39 of 81). X is set on many leg-0 windows, but the rule ranks U above X.
- **The owner is a co-factor, not a cause.** O is set in 150 of 436 over-batch windows, against about 17 % of all windows. But B counts a datagram from its staging, and admission reads that B (`io_owner.rs` `stage`). An undrained owner keeps B high longer; it cannot carry B past β.
- **Exempt traffic is the cause on K8 leg 1.** That leg's batch is about 6 and its β about 15–20, so 50 resends or repairs are 3 β.
- **ProbeRtt carries much of it.**
  - GATE leg 0: 34 of the 83 windows with E > 50 lie within −0.3…+1.0 s of a `[QCC]` ProbeRtt step, against 14 % of all windows.
  - Q rows: 75 of 78 lie within 1 s after the 10 s ProbeRtt cadence. The Q rows have no `[QCC]` line, so the 10 s cadence is a proxy.
- What makes β spike is open. β = R·L/s, with R = window/srtt; window and srtt are only end samples, and L's terms refresh every turn.

**Reopen misses share these windows.**
- On GATE leg 0, 29 of 1 747 windows read reopen max > L, and 25 of the 29 are over-batch windows.
- 22 of the 29 show a wide β spread (p5 < p50/2), against about 2 % of all windows.
- 26 of the 29 carry O. That is partly by construction: a closed gate stages nothing, so the owner does not drain.
- **The reopen gauge is the shadow one.** On a gate=on line, `reopen` tests B against the previous line's shadow β (τ_o assumed 2 ms), held for 0.25 s (`hoff.rs` `turn`, `beta_prev`), not against the gate's live β. In a window where β moves, a "slow reopen" cannot be told apart from the live gate correctly still closed.
- The 19 ms maximum is therefore not yet evidence against §6.8. The gauge should time reopen on the gate's own `admits` at the live β.

**Q K8 leg 1, the 2.0 s gap (r3, t ≈ 44.3–46.2 s): the end-of-run tail, not an owner stall.**
- The source finished at 44.1 s: `[DIAG]` cum src stays at 507 616 from 44.1 to 46.2 s, and 46.2 s is the row's last `[HOFF]` line.
- Both legs then read `fs_n` 0, B 0, `pend_max` 0 and `app_limited` 1. The 2 s is idle time while the sender waits out its acks.
- **The 0.7 and 0.9 s gaps on r1 and r2 are different.** They follow a collapse of quinn's window on leg 1 (r2: 2.3 MB → 89 kB, β 0.8).
  - B stuck at 11–23, the same value as `dgq`, and the gate stayed closed (`hand_bind` 1) with `pend_max` 0.
  - This reads as quinn holding datagrams it did not send, while the owner had nothing to drain. The source of `dgq` was not checked, so this is an inference.

### 9.2 Low rate (LR): repair per source 0.024 against rr 0.45

**Answer: real, not a units mismatch.**
- `cod/src` is Δ`cum` cod / Δ`cum` src from `[DIAG]` (`mbar59_score`).
- `rr` is the median `[SPAN]` `repair_rate`, the per-source debt accrual, printed before the gate's `r_eff` (`emit_source.rs:727`, `:749`).
- Both count datagrams per source.
- The gate is not the cut. `spare_bind` is 0, and BASE, R4 and GATE all read the same.

**Where r is cut: ack cancellation of the debt.**
- Each source adds r to the debt (`emit_source.rs:767`), and a repair goes out only while the debt is ≥ 1 (`:770`).
- Each cumulative ack advance subtracts `newly_acked × r` (`sender_phases.rs:1328–1329`).
- At 36 datagrams/s a source goes out every 27.8 ms, against an RTT of about 11 ms (`[DIAG]` rtt). Each source is acked before the next is sent, so each advance cancels the r that the one source added.
- So the debt never reaches 1: `[SPAN]` debt p50 is 0.03 and its max 0.21–0.33 on all 9 rows. The W1 lower bracket, max(0, 1 − 1/(r·m̄)) with m̄ ≥ 0.33, is 0 and excludes nothing; the debt readings carry the claim.
- **The 2.4 % that is sent is consistent with reactive repair.**
  - Δcod is 44–54 per row. On the three r1 rows it matches the gap reports (`mpr rep` 51–53) and the gap-served resends (`retx` 52–55).
  - The repair margin `ceil(retransmitted × ε)` (`sender_phases.rs:1113`) rounds ε ≈ 0.001 up to one coded repair per served gap. That ceil always binds here.

**Ledger: defect finding.** Over this operating range (Realtime, ρ = 1, m̄ < 1/r) the proactive repair law is degenerate: its r is accrued and then cancelled entirely. It needs a ledger verdict (CLAUDE.md, formula-first laws). The registered LR rule "repairs per source = r ± 5 %" compares the accrual with what is emitted after cancellation, so as worded it cannot pass on any arm.

### 9.3 Open

- What drives the β spikes (window against srtt), and whether β should be smoothed or the reading taken against β at admission.
- A live-β reopen gauge.
- A verdict on the low-rate debt cancellation and on the margin's ceil.
- Whether `fs_over` is read skew (the §8 next step is unchanged).

## 10. Plan 68s result (2026-11-27, post-data, reported only)

**Ran** on the VM: 30 of 30 rows, n = 3, seed 42. CAND harness `96ad6910` (gate tree `9b3b30b3`: token witness for `fs_over`, the `RWM_PERF_BURST` source), BASE `2f884be4`. Pre-flight green (all 11 steps; gate-off sim traces identical to `f80715eb`, 0 of 14). Ledger and report in `docs/l1-raw/hoff68s/`. K-cell BASE and R4 are the plan-68 rows (cross-session).

**`fs_over` with the token witness: still 1–11 per row** (GK2, GK8, GA2, GPH, TPH; 0 on BU). So it was not read skew. The cause, found in the code before this run finished (notes in the session scratchpad, `fsover/notes.md`): `emit_source` re-reads the gate (`open_live`) after the decision that admitted the packet. When that second read finds no open path (β drops by a datagram as `qwin` moves), placement falls back to an unrestricted pick (`place.rs:116`, `scheduler/mod.rs:533`) and stages past the bound. A second route: the `RWM_EMIT_BATCH` burst loop decides only when `tun.has_queued()`. A real gate leak of one datagram per event. Fix in progress (placement obeys the admitting decision; the burst loop always decides); the next run must read `fs_over` = 0.

**Auto at 85 % of the link (PH):**
- GATE carries the offered 85 Mbit (84.9); BASE and R4 saturate at 76 Mbit (as at full load), so for them PH is a full link.
- In-order delay: GATE mean 41 ms, p99 98 ms against BASE 399 / 782 ms.
- Repair: GATE coded share 0.042 against R4 0.081, `spare_bind` 0.47. **The registered stop "clamp binds with headroom" fired**: at 85 % offered load the predicate halves repair. 85 Mbit of source plus overhead sits near the 89.8 Mbit the link carries, so the headroom is about 5 %. The clamp's range is now: nearly free at 70 %, binding half the time at 85 %, pinned at 100 %. Ledger verdict on that shape owed with the 70–85 % curve (a defect finding if the predicate cuts repair the path has room for).

**Bursty Realtime (BU, 10-datagram frames every 33 ms, ρ = 1):**
- The gate never binds (`hand_bind` 0); repairs per source 0.49 on all arms; goodput equal.
- In-order p99 37.5 ms on 8 of 9 rows. One GATE row (GBU r1) reads mean 8.1, p99 100, max 600 ms and a B-over-β excess of 52, against max 37–60 ms on every other row. One row in three; cause open. Frame completion time has no readout (UNWITNESSED68).

**A/A (GATE against its twin T on PH, same binary):** goodput 1.000, coded share 1.014, CPU 0.94–0.95, in-order delay 1.11–1.18. So at n = 3 differences under about 6 % in CPU and about 20 % in in-order delay are not readable.

**Unchanged from 68r:** B over β on most GATE rows (diagnosed in §9, β moving); c2 Bulk goodput DIAG68 0.994; c8 leg-0 batch DIAG68.

**Next:** the `fs_over` fix and a rehearsal reading 0; GBU r1's stall; the clamp's 70–85 % curve and its verdict; then step 2's registration.

**§10 correction (2026-11-27, arithmetic, no new data):**
- **PH:** at 70 % the repair rate is about 0.15 per source (coded share 0.133). Full repair at 85 Mbit of source would need about 98 Mbit of wire, against about 90 Mbit the link carries. The room allows a coded share of about 0.055; GATE sent 0.042. So the "clamp binds with headroom" stop rests on a wrong premise (as LR's did): PH has no headroom for full repair. R4 is no reference there (it carried 76 Mbit, not 85). Predicted: the clamp starts to bind near 78 Mbit offered. To check with one load on each side (75 and 80 Mbit), not a sweep; until then the 85 % reading is not a defect finding.
- **BU** runs at 1.2 Mbit with 10-datagram bursts against β ≈ 500, so the gate cannot bind there. It shows nothing about bursts near or above β, or bursts on a loaded link; a fair bursty cell needs frames larger than β.

## 11. β spikes: cause and fix (derivation)

Read from the 68s raw `[HOFF]`, `[QCC]` and `[DIAG]` lines (`docs/l1-raw/hoff68s/rep68s/diag-ld/`). The scripts and their output are in `docs/l1-raw/hoff68s/diag11/` (`out_diag11.txt`; run as `python -I <script> ../rep68s/diag-ld` from that directory). Engine lines cite the gate tree `9b3b30b3`. Nothing was rerun.

The law change this section proposes is written out in `sender-queue-law.md` §10 (Revision 5, proposed). Paper §6.8 stays the authority until the owner accepts it.

### 11.1 What the logs can and cannot show

- `[HOFF]` gives one end sample per 0.25 s window of `win` (the published `qwin`), R, L and β. It also gives β's p5/p50/p95 over the window's **producer turns** (`beta_q`). srtt is recovered from the end sample as 1.25·win/R.
- **Within a window, motion cannot be split between window and srtt.**
- **Turn quantiles over-weight open-gate time.** A closed turn sleeps on the 1 ms poll (τ̂_p ≈ 2.7 ms realized); an open one does not. So a β p95 above p50 lasts at most 5 % of the window (12.5 ms), and probably less.
- **Across windows, the end samples are random instants, so their spread decomposes.** Over t ≥ 2 s on the GATE Bulk rows (`decomp.py`):

| leg | share of var(log β): window / srtt / L | corr(log win, log srtt) | (win/srtt)/b̂, p50 and p95 | F/win, p50 |
|---|---|---|---|---|
| c2 leg 0 (A2, K2, PH, K8) | 0.20–0.83 / −0.14–0.22 / 0.14–0.63 | 0.50–0.86 | 0.94–0.96 / 1.06–1.27 | 0.94–0.96 |
| K8 leg 1 | 0.51–0.72 / 0.11–0.27 / 0.17–0.28 | 0.30–0.58 | 0.97–0.98 / 1.15–1.20 | 0.97 |

Window and srtt move together, as Little's law says they should when F ≈ W. β moves where they do not, and with L.

### 11.2 Cause

**(a) The mechanism the shape supports for the large spikes: R over-reads quinn's release whenever srtt is below the RTT of the bytes now in flight.**
- **Not proven at this resolution (§11.1).** The gauge that would settle it is the tuple (W, srtt, L) at the turn of each window's largest β, a `beta_max` field in `[HOFF]` (owed).
- **Why R over-reads.** R = 1.25·W/srtt is quinn's pacer refill (`pacing.rs:110`). On these rows the window binds (`hand_bind` ≈ 0.65, F/W ≈ 0.95), so quinn releases what the window lets out: the room W − F, plus what acks free at the ack clock ẋ. W/srtt = ẋ only while srtt is the RTT of the bytes in flight.
- **Where it breaks.** After a window restore, the queue has just drained, so srtt sits near m̂ while W is back at full size. The new RTT reaches srtt one round later. Until then, R reads up to W/(m̂·ẋ) ≈ srtt_ss/m̂ times the ack clock.
- **ProbeRtt exit is the clean case.** `window()` returns the ProbeRtt window, then the full cwnd (`bbr_rs.rs:1078`).
  - There are 136 windows at or just after a `[QCC]` ProbeRtt step (112 on leg 0, 24 on K8 leg 1; `prtt.py`). On leg 0, β p95/p50 reads 1.02–2.22, every one within its bound srtt_before/m̂ (1.5–4.1).
  - Two windows exceed their bound, both on K8 leg 1, where β ≈ 15–40: r3 at 21.3 s (3.91 against 1.88) and r2 at 31.1 s (1.61 against 1.50).
  - Over the rows, the largest spread is 2.0–2.8 against srtt/m̂ 2.5–2.8 on leg 0 (`spikes.py`).
  - B follows: K2 r1 at 10.3 s reads β p95 214 and B p95 213.
- **ProbeRtt is not the whole of it.**
  - ProbeRtt steps come every 10 s. The windows within −0.3…+1 s of one are 14 % of windows, but carry 20–37 % of leg-0 excess (21–73 % on K8 leg 1).
  - Bulk rows read 5–6 quinn congestion events per window (`recjoin.py`). Spike windows read no more than calm ones (median 5–7 against 5–6), and their end-sample F/W is the same (0.96). So recovery exits cannot be told apart from ordinary motion at this resolution.
  - By band (`spikes.py`): windows with β p95/p50 ≥ 1.5 (5–7 % of windows) carry 30–50 % of leg-0 excess, and those at 1.2–1.5 carry 26–65 %.
- **The ack-clock reading supports (a)** (`ackclock.py`; ẋ = Δ`qab`/Δt from `[QCC]`, the window's mean ack rate):
  - end-sample (W/srtt)/ẋ reads 1.09–1.17 at p50 and 1.34–1.37 at p90;
  - β p95 over the window's ack clock 1.25·ẋ·L/s reads 1.23–1.30 at p50, 1.54–1.67 at p90, and up to 4.6.

**(b) L moves in slow steps, and part of it is a quantizer.**
- **L steps are smaller than R's.** Between consecutive end samples, |Δlog L| reads p50 0.01 and p90 0.07–0.18; |Δlog R| reads p50 0.05–0.06 and p90 0.19–0.23 (`steps.py`).
- **τ̂_p moves most.** It is the p99 of the producer's poll wait over a 1 s roll. It is the most-moved term in 36 % of windows, and those windows carry 36–55 % of the excess (`recjoin.py`).
- **τ̂_o takes only the values 2.97, 4.19 and 5.93 ms.** These are the upper edges of the owner histogram's √2-spaced buckets (`hist_p99_s`, `WorkHist::upper_ns`).
  - So L can read high by up to 41 % of τ̂_o (≈ 1.2 ms, ≈ 19 % of L), and it steps by that much for at least the 1 s roll.
  - That is a quantizer inside the law with no provenance.
  - **Defect finding (MD18): the L term's τ̂_o is quantized at √2.** The fix is interpolation within the bucket. It is a gauge-resolution fix, not a law change.

**(c) `qwin` is fresh in Bulk and stale under an ack blackout.**
- `RouteProbe::on_end_acks` stores `window()` once per ACK event, before the controller's own update of that event (`io_owner.rs:628`). At bulk ack rates that lag is sub-millisecond.
- With no ACKs, `qwin` and `qinfl` freeze. On GBU r1 at 53.2–54.0 s, the gate read `win` 18.2 kB while quinn's window (`[DIAG]` `qcwnd`) was 5.8 kB (§11.5).
- That staleness errs loose: β reads too high on a dead path.
- Publishing both atomics from `on_sent` and `on_congestion_event` as well closes it. It is a wiring fix, with no law.

**(d) Most "B over β" is β's ordinary spread, tracked by B and read against one end sample.**
- β p95/p50 has a median of 1.13–1.18 per window (`lsplit.py`). B sits at β (B p50 ≈ β p50) and follows its p95.
- So E = B p95 − β_end is about β's own spread plus a batch. The registered "B p95 ≤ β + batch" fires whenever that spread exceeds batch/β ≈ 0.2.
- §9's U flag (B max within a batch of the window's highest β) holds on 412 of 436 windows. **The gate keeps its bound at admission**; what the readout calls excess is β falling after admission.

### 11.3 Is "admit up to the instantaneous β" the right law?

**The inequality is right. The rate in β is wrong when the window binds.**
- `sender-queue-law.md` §2.2's argument sizes B by what quinn **releases** before the next look, and that is the lesser of two caps:
  - the pacer refill, 1.25·(W/srtt)·L;
  - what the window lets out, (W − F)⁺ plus the bytes acks free over L.
- Revision 4 reads only the first. Under a binding window it over-reads exactly as in (a), and the over-read becomes delay for everything behind it.
- **So the fix is the second cap, not a filter:**

```text
   β_i = min( R_i·L_i ,  (W_i − F_i)⁺ + R̃_i·L_i ) / s_i ,   R_i = N·W_i/srtt_i ,   R̃_i = N·ẋ_i ,   N = 1.25
   ẋ_i = (bytes acked on path i over the last srtt_i) / srtt_i
```

- **Provenance** (in full in `sender-queue-law.md` §10). No new constant.
  - W_i and F_i are the `RouteProbe` atomics already in the view.
    - F_i is meant live: also published from `on_sent`.
    - Today `qinfl` is stored in `on_end_acks`, after the ACK's bytes leave flight and before quinn refills them. So the logged W − F (p50 ≈ 13 datagrams) is mostly the last ACK event's freed bytes, not standing room.
  - ẋ_i is measured, from an acked-bytes counter in `RouteProbe::on_ack`. Its horizon is one srtt, BBR's delivery-rate interval (one packet's send-to-ack), so it reads one window's delivery rather than one ack burst.
  - **Argued, not cited; the owner's call:**
    - N on ẋ. N is RFC 9002 §7.7's slack, reused on the ack clock for its stated reason ("variations in RTT"). That reuse is an argument.
    - Leaving out the window's growth over L. The alternative is a factor 2 on ẋ, from "growth ≤ acked" (slow start: cwnd += acked; `bbr_rs` ProbeBw: min(target, W + acked)). That factor would cap the restore spikes at ≈ 1.6× instead of ≈ 1×.
- **Shape.**
  - Units: both terms are bytes, so β is in datagrams.
  - Continuous: a min of two continuous terms, both always computed.
  - No dial: it reads no hint, no δ/ρ and no mode. The second term is +∞ while srtt or ẋ is undefined (cold start, as today).
  - Monotone: β rises with W, ẋ and L, and falls with srtt and F.
  - Per leg: N = 1 and N = 2 are each one leg's own term.
  - It is a clamp, so it carries a bind-fraction gauge: `ack_bind_i`, the share of turns where the second term is the smaller.
- **What it keeps.**
  - **App-limited bursts (GBU):** room ≈ W, so the first term binds and β is unchanged.
    - `capcheck.py`: GBU end samples read cap < β in 3 of 228 windows (r1), 0 of 227 (r2) and 12 of 226 (r3).
    - The r3 binds are where β (≈ 500) exceeds the whole window (≈ 240 datagrams), so the cap still leaves ≥ 100 datagrams against 10-datagram frames.
  - **Startup:** the room term is read live, so window growth is admitted at the next look.
    - Unlike Revision 2's ν̂, no rate term is built only from past sends, so growth has no ×1.25 ceiling.
    - The worst case is one look gap L with up to ẋ·L of unused room.
    - **But the cap does bind in Startup** (`capcheck.py`, 41 Startup end samples on the Bulk rows):
      - **The first Startup line** of K2 r2, PH r2 and PH r3 binds at cap/β 0.92, 0.89 and 0.74 with the logged room, and at 0.79, 0.84 and 0.57 with room 0.
      - **K2 r3** stays in Startup until 10.3 s. W sits at 478 kB with the link full and the gate open (`hand_bind` 0, B p50 ≈ 10). Its 38 windows never bind with the logged room (min 1.07), and bind in 19 of 38 with room 0 (min 0.60). B ≪ β there, so the bind costs nothing.
    - So Startup β falls by up to 26 % (logged room) or 43 % (room 0) on the first line.
    - **That is Revision 2's hazard, here bounded by the live room term rather than structural. It is a risk to witness, not one ruled out.** Witnesses: time to leave Startup, and `starve` in Startup.
  - **Cruise:** β at the end of each window, over one L of the ack clock (β_fix·s/(ẋ·L)), reads p5 0.97–1.02 and p50 1.25–1.44. So it covers the next L of release.
- **Rejected.**
  - **A cap at the controller's pacing rate or at b̂.** On GBU r1 (ProbeBw), `qbw` is 0.35–0.66 MB/s. With s = 536 B (R·L/β from the 53.5 s line), that gives β ≈ 4–7 against today's 19, so a 15-datagram frame plus repair would wait two to three reopens.
  - **A running min over L or srtt.** The spikes last up to 2 L, and a min over srtt reads the low srtt that causes them.
  - **A slew limit (×2 per srtt upward).** It reads the same low srtt, and it slows the refill after every ProbeRtt.

### 11.4 Predicted effect on the 68s rows (counterfactual replay)

**Model** (`replay2.py`; outputs in `out_diag11.txt` and `out_diag11b.txt`).
- **The cap.** Per window, the cap is room + 1.25·ẋ·L/s, with ẋ the window's mean ack rate. Room is taken two ways, as a bracket:
  - **logged room:** the end-sample W − F, which over-reads (§11.3);
  - **room 0:** F live, which is what Revision 5 means. On Bulk rows this is the realistic end.
- **B follows β as it does now.** `track.py`: per window, B p50 − β p50 reads −1 at the median (p10 −2 to −4) on A2, K2 and K8. B p95 − β p95 reads 0 (PH: −8 and −5). So a B quantile drops by what the cap removes from the same β quantile.
- **The readout.** E_fix = B_fix p95 − min(β_end, cap).
- **ẋ noise.** The engine's ẋ over one srtt is noisier than a 0.25 s mean, so these numbers are the optimistic end.

| row, leg (t ≥ 2 s) | E p50 / p90 / max: now → logged room → room 0 | windows with E > batch | E > 50 | B p95 median | B max p99 | β p50 median |
|---|---|---|---|---|---|---|
| A2 leg 0 | 11/37/332 → 4/24/88 → 0/16/85 | 183 → 99 → 39 | 34 → 7 → 4 | 95 → 88 → 81 | 202 → 152 → 135 | 82 → 80 → 76 |
| K2 leg 0 | 11/29/119 → 3/21/81 → 0/16/81 | 171 → 85 → 38 | 21 → 3 → 2 | 93 → 85 → 72 | 183 → 137 → 124 | 81 → 79 → 76 |
| K8 leg 0 | 12/34/137 → 4/23/69 → 1/17/69 | 159 → 84 → 56 | 26 → 3 → 3 | 96 → 88 → 81 | 189 → 152 → 146 | 82 → 80 → 76 |
| PH leg 0 | 7/23/137 → −1/14/67 → −2/10/61 | 197 → 89 → 48 | 17 → 3 → 2 | 92 → 82 → 76 | 217 → 183 → 139 | 82 → 80 → 77 |
| K8 leg 1 | 3/9/56 → 2/8/56 → 1/6/50 | 115 → 91 → 62 | 1 → 1 → 0 | 19 → 19 → 17 | 45 → 44 → 39 | 16 → 16 → 15 |

**The first model, and why it is not used** (`replay.py`, in `out_diag11b.txt`).
- It assumed B does not move with the cap: B_fix p95 = min(B p95, cap + batch), with β_end lowered.
- It reads the readout getting worse. Over-batch windows go 183 → 235 (logged room) or → 396 (room 0) on A2, and similarly on the others, while B max barely moves (p90 135 → 131).
- **Its premise contradicts the data.** B sits within one or two datagrams of β's median and p95 in every window (`track.py`), so a lower β is a lower B.
- **Its one real warning stands.** Against an end sample, a β lowered by the cap reads as more "excess" wherever B lags the cap downward. That is the same artifact as §11.2(d).

**Predicted readouts on leg 0 (logged room → room 0):**
- β median −2 → −5 to −6 datagrams (end-sample β_fix/β p50 1.00 → 0.89–0.91).
- B p95 median −7 to −10 → −14 to −21 datagrams, about −1 to −2 ms at x ≈ 9.5 k datagrams/s.
- Over-batch windows cut by about half → by 65–79 %. Windows with E > 50 cut by 79–88 % → 88–90 %.
- **`ack_bind`:**
  - leg 0: between 0.32–0.37 (windows with the cap below β p50) and 0.48–0.53 (below β p95) with logged room, and between 0.50–0.52 and 0.67–0.69 with room 0;
  - K8 leg 1: 0.11–0.22 → 0.52–0.61.
  - It binds about half the time, not always, so the law's shape stays visible.
- **GBU:** ≤ 0.05. There the room is real (F ≈ 1 kB against W ≈ 18 kB), so the room-0 bracket does not apply.
- **Goodput and `starve` unchanged.** The window term covers one L of the ack clock (p5 0.97–1.02 in both brackets).

**`ex_max` (same instant).** The windows the cap cuts hold 70–75 % of leg-0 over-batch `ex_max` and 60–80 % of its first-send booking (`exmax.py`). That is the most the fix can remove. The exempt booking (979–1 612 per arm) is untouched.

**What stays.** "B p95 ≤ β + batch" still fires on 13–16 % (logged room) or 6–11 % (room 0) of leg-0 windows, so it stays reported, not a stop. The residual is:
- one batch of granularity;
- exempt traffic: K8 leg 1 unchanged, and about a third of the booking on A2 and K2;
- L's down-steps (p90 7–18 %, so 6–15 datagrams) until the τ̂_o quantizer is fixed;
- W's real drops (recovery entry, ProbeRtt entry), which no admission law can undo;
- the p95-against-end-sample artifact.

The gate's own witness should be the U form, the law's invariant: B max ≤ the highest β of this window and the one before, plus one batch.

### 11.5 GBU r1: 600 ms in-order max and 52 of excess

**What happened: a path stall in quinn and `bbr_rs`. Exempt datagrams piled up behind a correctly closed gate. No gate mechanism was found; there is no control, because no R4 row reached ProbeBw.**

**r1 is the only BU row whose `bbr_rs` left Startup** (S → B at 15.4 s). r2 and r3 stay in S, and the RBU rows only go S → R → S.
- After that, the window is 2·b̂·m̂ + A from app-limited samples: 8.2 / 14.1 / 16.7 kB (p5 / p50 / p95), about 15–31 datagrams of 536 B. A frame plus its repair (r = 0.5) is 15 datagrams, and β is ≈ 16, so a frame meets the gate near its tail.
- The gate starts binding: `hand_bind` > 0 in 129 of 172 windows (mean 0.038), against 1 of 58 before 15.4 s.
- β falls from ≈ 440 to ≈ 16.
- That corrects §10's correction ("BU cannot bind the gate") for one row in three.

**The stall at 53.2–54.0 s:**
- `qcwnd` falls 18 238 → 5 808 (4 × 1 452, `bbr_rs`'s min window), with `qce` +1.
- `qab` (acked bytes) and `qage` freeze from 53.5 to 54.0 s: no ACK arrives.
- quinn's `tx` advances 4 per window, while `hand − tx` grows 20 → 47 → 71.
- `src` is 0, because the gate is closed (`hand_bind` 1.0) with B ≥ β.
- `retx` (444 → 520) and repair keep staging: `ex_max` 79, of which 81 exempt and 2 first sends.
- `relgap` max is 685 ms.

**Reading:** a Gilbert-Elliott loss run took the whole small flight.
- With no ACKs, quinn's sends are probe-only (≈ 2 per PTO) under PTO backoff. Four backed-off PTOs from ≈ 40 ms sum to ≈ 0.6 s.
- PTO is inferred from the frozen acks and the probe-sized `tx` steps; the logs carry no PTO counter.
- The netem loss is Gilbert-Elliott (p 1.3 %, r 50 %), so a run of ≥ 8 losses has probability ≈ 0.8 % per burst, about one per row.

**Gate attribution:**
- The gate stayed closed, and was right to. Its stale `qwin` (§11.2 c) gave β ≈ 19, where the true window gave ≈ 6.
- Its 52 of B over β is exempt traffic staged into a dead path. That is §6.8's exempt term, not a leak (`fs_over` 0).
- The trigger is `bbr_rs` leaving Startup on a bursty app-limited flow, with a window of one to two frames. RBU r1 and r3 touch the min window for one window each, but never leave Startup for ProbeBw.
- Whether the gate made that exit likelier cannot be read at n = 3. It barely binds in Startup (1 of 58 windows), so it does not shape the bursts there.

### 11.6 A fair bursty test: cell spec for the harness

As run, BU tests nothing about the gate in 2 of 3 rows: in Startup β ≈ 440–550, and no 10-datagram frame exceeds it. A fair test puts frames above β, or puts bursts on a loaded path.

| cell | source | link | condition it must reach (execution witness) | arms, n |
|---|---|---|---|---|
| **BW** (frames above β, headroom) | Realtime ρ = 1. A 5 s saturating lead-in, so that `bbr_rs` reaches ProbeBw by full-bandwidth detection, then `RWM_PERF_BURST=k/33` with k ∈ {10, 20, 40} | c2 | `[QCC]` qm = B on ≥ 90 % of burst-phase lines; ≥ 50 % of frames meet ≥ 1 refusal at k = 20 (`hand_bind` > 0 at the frame's first datagram) | BASE, R4, GATE; n ≥ 5 (r1's stall is a one-in-a-row event) |
| **BL** (bursts on a loaded path) | the same burst source plus a Bulk transfer on the same path (one connection, two objects), k = 10 | c2 | the path saturated (`hand_bind` ≥ 0.5 on GATE); ≥ 50 % of frames arrive while the gate is closed | BASE, R4, GATE; n ≥ 5 |

**Readouts (new, all owed):**
- Frame completion time per frame, from the first datagram's intake to the last datagram's delivery: p50, p99 and max, by k.
- At each frame's arrival: β, W/s, k/β and k/(W/s), so that a window-limited frame is not booked to the gate.
- Controller mode share (qm).
- An ack-blackout gauge: the longest interval without an ACK, and quinn's PTO count.
- `ack_bind` (Revision 5) and the U witness.

**Predictions to register with it:**
- **BL:** GATE's frame p99 is below BASE's by the FIFO wait (BASE c2 in-order mean 344 ms).
- **BW:** frame time on GATE rises with k/β, by about ⌈k/β⌉ − 1 reopens of at most L each.
- **k/(W/s) > 1:** the frame is window-limited, on R4 and GATE alike.

**Corrections after §11 (2026-11-27):**
- **BU can bind the gate.** The §10 correction said it cannot. In GBU r1, `bbr_rs` left Startup at 15.4 s, its window sized itself to the flow's low rate (15–31 datagrams), and the gate then bound in 129 of 172 windows with β ≈ 16, about one frame with repair. The median `hand_bind` of 0 hid it; the witness line shows 846 refusals on that row. The 600 ms stall follows (§11).
- **CPU.** §8's "part of it is the new witness" is withdrawn. Plan 68, with no witness, already read client CPU +7 % at c2 and c8, and removing the per-send read left the cost unchanged (68r +11/+13 %, 68s +9/+14 %). The CPU cost is at least partly the gate's own and must be priced before step 2's registration, with the c8 leg-0 batch drop (DIAG68).
- **Revision 5** (sender-queue-law §10) is recorded as proposed, not built: the gate holds its bound at admission (B p50 − β p50 ≈ −1), the predicted gain (1–2 ms of staged data) is below the A/A spread, and its mechanism and two choices lack provenance. The next candidate carries its gauges only (`beta_max` with W, srtt and L at that turn, and the U bound B max ≤ window β max + batch).

## 12. CPU and the controller's app-limited samples (diagnosis)

Read from the 68, 68r and 68s raw logs (`[DIAG]`, `[HOFF]`, `[QCC]`, the driver's `CPU:` and `[TRUTH]` lines, client and server). Scripts and their output are in `docs/l1-raw/hoff68s/diag12/` (run from that directory as `python -I attrib.py ../..`, `python -I srv.py ../..`, `python -I q1join.py ../rep68s/diag-ld`). Nothing was rerun.

Code citations:
- `bbr_rs.rs` is identical from `74651de2` to `a47da148`, so on every tree that ran. Lines cite `a47da148`.
- `io_owner.rs` is identical on the 68r and 68s trees and `a47da148`. The plan-68 tree differs only by the witness counters; its republish rule is the same.
- Producer reads cite the 68s gate tree `9b3b30b3`.

### 12.1 Q1: do app-limited samples shrink `bbr_rs`'s bandwidth estimate?

**Verdict: yes, in effect. The filter honours the flag, but the flag it gets is the wrong one. R4 shares the defect; it is in the controller, not the gate.**

**The flag exists, and the filter honours it.**
- quinn computes `app_limited` once per connection, at the end of each `poll_transmit`: `buf.is_empty() && !congestion_blocked` (quinn-proto 0.11.14 `connection/mod.rs:940`). A pacing block also sets `congestion_blocked` (`:617–625`).
- It passes that bit to `on_ack` (`:1596`) and `on_end_acks` (`:1508`).
- The engine does not set it. `RouteProbe` forwards it unchanged (`io_owner.rs:607–636`), and `BbrRs::on_ack` hands it to the sampler (`bbr_rs.rs:966–975`).
- The sampler rejects a flagged sample at or below the max (`bbr_rs.rs:370–373`) and admits every unflagged one (`:375`).

**The hole is the unflagged samples.**
- quinn's bit is the connection's state **at ack time**: "the last poll sent nothing and was not blocked". BBR's `P.is_app_limited` is a per-packet stamp **at send time**: the packet left inside an app-limited bubble, `C.app_limited = C.delivered + C.inflight`. That is the delivery-rate estimation draft the module header cites.
- So an ack processed while quinn is still sending a burst, or is window- or pacing-blocked, reads `app_limited = false`. This holds even when every packet it acknowledges left in an app-limited flight.
- `on_sent` records no app-limited state (`bbr_rs.rs:292–313`; `SendRecord`, `:170–177`).
- **Rejected samples never touch the filter, but rounds keep counting.** The first unflagged sample more than 10 rounds after the max replaces the whole filter (`update_max`, `bbr_rs.rs:125`).
  - On a bursty flow a round is about one frame (33 ms), so the max expires within about 0.33 s.
  - The next unflagged sample sets b̂ to one frame's delivery rate.
- The unit test `app_limited_samples_are_raise_only` (`:1493`) passes `true` for every dribble sample. It covers the filter's rule, not where the flag comes from.

**Startup exit is a second clause on the same bit.**
- `check_if_full_bw_reached` skips flagged rounds only (`:938–940`).
- One unflagged round start during recovery sets full bandwidth (`:953–955`).
- BU rows read about 3–4 quinn congestion events per second (`qce` 201–235 per 60 s row), so recovery is frequent.

**Witness** (`q1join.py`). A fall of `qbw` at a `[QCC]` line is joined if a `[HOFF]` window at most 0.35 s earlier reads `app_limited` < 1.
- **This rule is post-data.** The first rule (a window ending within −0.30…+0.05 s) joined 25 of 45 falls.
- The window was widened after reading the misses: the unflagged window sits one line before each miss.
- That `[QCC]` trails `[HOFF]` by one line is read off the alignment, not the code, so it is inferred.

| row | qbw falls | joined to an unflagged window | unflagged windows followed by a fall | first S → B |
|---|---|---|---|---|
| GBU r1 | 30 | 30 | 38 of 65 | 15.4 s |
| GBU r2, r3 | 3, 3 | 3, 3 | 3 of 3, 3 of 3 | never |
| **RBU r1, r2, r3 (R4)** | 3, 4, 2 | 3, 4, 2 | 3 of 3, 4 of 4, 2 of 2 | never |

- **Every fall of b̂ on all six rows follows a window with unflagged acks.** On the five rows that stay in Startup, every unflagged window is followed by a fall (15 of 15). Those five rows carry the witness.
- GBU r1's 30 of 30 is weak evidence: after the exit, 65 of about 172 windows are unflagged, so a join is likely by chance.
- **R4 reads the same falls.** In Startup, RBU r1 drops 1 106 → 453 kB/s, r2 866 → 334, r3 754 → 414.
- **Not witnessed on R4: the stall,** because no R4 row reached ProbeBw.

**GBU r1** (inferred: no line records the exit's cause):
- In Startup b̂ sits at 544 kB/s (4.4 Mbit/s, a burst's delivery rate against a 1.2 Mbit/s flow and a 100 Mbit/s link) for 15 s, with no unflagged window before 15.2 s.
- The 15.2 s window reads `app_limited` 0.895 and `qce` +2. Its `[QCC]` line reads ProbeBw with W 17 kB (from 478 kB). That fits the recovery clause at `:953`.
- **Feedback after the exit:** 65 unflagged windows, none before.
  - A window of 15–31 datagrams blocks each frame on window or pacing, which clears the flag.
  - The next window then admits a frame-rate sample: b̂ 501 → 247 kB/s at 17.2 s, and 30 falls in all.
  - So the window stays one to two frames wide, and §11.5's loss run then takes the whole flight.

**Fix (controller only, the same in R4 and GATE): per-packet marking, as the cited estimator does.**
- In `on_end_acks`, when quinn's bit is true, set the bubble `app_limited_until = delivered + in_flight`.
- `on_sent` stamps `SendRecord.app_limited = bubble open`.
- A sample is app-limited if its record is. The bubble closes when `delivered` passes the mark.
- `check_if_full_bw_reached` reads the latest sample's stamp, not quinn's bit.
- It reads no hint, δ or ρ.
- **Red-first test:** an app-limited burst flight acked while quinn's bit reads `false`, over more than 10 rounds, must leave b̂ unchanged. It falls today.
- **A second test:** that flight with a loss in it must not leave Startup.
- **Scope of the claim.** The fix stops the falls and the exit while the flow is app-limited. It does not restore a collapsed window: after an exit, a frame's tail blocked by the window is not app-limited under per-packet marking either. Recovery from GBU r1's state is not shown.
- It changes `bbr_rs`'s behaviour, so it carries a guard with off-Bulk stages. Bulk rows are never app-limited and cannot see it.

### 12.2 Q2: what the gate's CPU is

**Rule, fixed before any delta was computed** (the per-row counters had already been printed).
1. **Pairs:** GATE against R4 within one session only, the same binary with the gate arm off:
   - plan 68: K2, K8;
   - 68r: PC, LR;
   - 68s: BU.
   - Excluded: A2 and PH, where the gate changes the bytes sent and the run time, and every cross-session pair.
2. **Counting:** medians of the 3 rows per arm.
3. **Producer term:** Δ of Σ`busy_us` (the sender loop's body time, `[DIAG]` `wait[...]`).
4. **Off-producer residual:** Δ`CPUCLI` minus the producer term.
5. **Pricing:** price the owner timer on the cells where hand-offs and GSO sends do not change (PC, BU, LR), then apply that price to K2 and K8.
   - **Rule 5 failed.** The price from those cells (≈ 51 µs per wake) exceeds the whole K residual, leaving −0.5 s and −1.7 s. So no unit cost is published.
   - What replaces it is post-data and labelled so: the residual per wake as a range, and the server as a control (below).

| cell | client CPU R4 → GATE (row ranges) | Δ | per GB | producer | off-producer | client timer wakes | Δ hand-offs | Δ GSO sends (`egress_skbs`) | server Δ / server timer wakes |
|---|---|---|---|---|---|---|---|---|---|
| K2 (68) | 17.13–18.01 → 18.32–19.10 s | +1.48 s, +8.4 % | +2.47 s | 0.52 s (35 %) | 0.97 s | 29 574 | +3 915 | −814 | +2.56 s / 36 110 |
| K8 (68) | 19.72–20.77 → 20.70–22.05 | +1.29, +6.5 % | +2.15 | 0.48 (37 %) | 0.81 | 48 695 | +15 321 | −1 112 | −3.89 / 47 505 (run −4.8 s) |
| PC (68r) | 23.34–24.75 → 25.13–26.96 | +2.65, +11.2 % | +5.05 | 0.97 (36 %) | 1.69 | 33 007 | −795 | +50 | +1.74 / 40 923 |
| LR (68r) | 1.67–1.82 → 1.81–1.98 | +0.19, +10.9 % | — | 0.06 (32 %) | 0.13 | 2 229 | 0 | +7 | +0.12 / 2 178 |
| BU (68s) | 2.85–2.99 → 3.19–3.44 | +0.25, +8.4 % | — | 0.10 (38 %) | 0.15 | 3 849 | 0 | −2 | +0.11 / 3 788 |

**K8 breaks rule 1.** GATE's run is 4.8 s (10 %) shorter and its ack wakes 11 % fewer, so its time-proportional costs fall. It stays in the table for the batch question only, and is not clean.

**Noise.** §10's A/A reads CPU 0.94–0.95 at n = 3. K2, PC and BU separate (no overlap in row ranges); K8 and LR touch at one row each.

**Session drift.** GATE's own K rows rose from 68 to 68r and 68s: K2 19.09 → 19.77 / 19.50 s, K8 21.07 → 22.25 / 22.38 s, with `busy_us` +0.3–0.6 s. Part of that is the 68r witness re-read; the rest is not separable.
- So §11's "+11–14 %" (68r and 68s GATE against plan 68's BASE) mixes cross-session drift with the gate.
- The within-session figures are plan 68's: +6.8 % and +7.0 % against BASE, +8.4 % and +6.5 % against R4.

**The hypotheses:**
- **"Smaller batches, so more syscalls": refuted.** GSO sends are equal or lower (K2 −814, K8 −1 112), and datagrams per GSO send rise slightly (K2 6.17 → 6.25, K8 5.64 → 5.70). quinn's transmit batching does not see the hand-off batch.
- **"Smaller batches, so more owner drains": not the driver.** Hand-offs and the CPU delta rank oppositely. K8 has +15 k hand-offs and the smallest delta; PC has −0.8 k and the largest. Its per-hand-off cost is not identifiable from these logs.
  - The c8 leg-0 batch drop (25.7 → 16.7, DIAG68) is the burst loop ending at a closed gate (`BurstEnd::Drained`, `mod.rs:3301`). K8 loop iterations are +13 %, but producer time per GB is the same as K2's (0.80 against 0.86 s/GB).
- **"Refusals spin": refuted.** K2 iterations are +0.4 % (inside the row spread) and the 1 ms poll wakes are unchanged (median 13.1 k against R4's 12.5 k, rows 12.4–13.6 k). PC reads −3.8 %. A refusal sleeps on the same poll the store's pause uses.
- **Producer reads: about a third of the cost, on every cell** (32–38 %).
  - On Bulk this is 0.9–1.0 µs per first send.
  - The run trees read every view twice per first send, at the burst loop's `check_live` (`mod.rs:3301`) and placement's `open_live` (`emit_source.rs:364`/`:372`), and placement allocates a `Vec` per send.
  - Each read loads about 22 atomics per path (`HoffGauge::read`, `hoff.rs:536–558`), most of them gauges that the owner and quinn's driver are writing.
  - Per-turn work rises too, by 4–13 µs per iteration on K2, PC, BU and LR (K8 reads −3 µs, with 13 % more iterations): `sync_views` allocates and sorts `active_ids` every turn, and `end_turn_live` reads every view again.
- **The owner's republish timer: the rest, about two thirds.**
  - Residual per client wake: 17 µs (K8), 33 (K2), 40 (BU), 51 (PC), 58 (LR). It is cheaper where the owner is busy anyway (Bulk), and dearer where each wake unparks an idle thread.
  - **The server is a control with almost no producer term.**
    - Its window sender runs a live gate: `[HOFF]` prints `gate=on`, and `owner_timer_wakes` is read from that gate's views (`hoff.rs:389`).
    - But that sender is idle. It runs 3–6 turns per window and stages no first sends (`fs_n` 0), and its Σ`busy_us` is 5–9 ms per row on either arm (+1 ms on GATE).
    - Its owner still arms the timer, because the rule counts control datagrams (`io_owner.rs:1481–1490`, `ctrl_dgrams`). So the receiver's SACKs arm it, and nothing on the server ever waits on a refreshed view.
    - **Clean cells (PC, LR, BU): server ΔCPU per server wake is 43, 55 and 29 µs.** K2's +71 µs is confounded like K8 and A2, since in-order delay moves 344 → 41 ms and changes the server's reorder work.
    - **Inferred:** most of §7's server +11 % at c2 Bulk is these wakes.
  - **Why the timer fires so often:**
    - The rule arms whenever handed > `tx` at the last publish (`:1481–1490`). The publish that follows a drain runs before quinn's driver has transmitted, so it always reads `tx` short.
    - LR shows it cleanly: 2 229 wakes for about 2 296 datagrams handed and 0 refusals, so one wake per datagram on a gate that never closes.
    - **The deadline is also stale.** It is set once, to `last_full + VIEW_REFRESH`, when the timer arms (`:1490`), and is not moved by later activity publishes (`:1231–1240`). So the timer can fire under 1 ms after a publish, and then the `full` test (`:1466`) publishes nothing.
    - No counter separates those empty wakes (owed: `owner_timer_idle`).
  - **Each wake's publish locks quinn's connection three times:** `datagram_send_buffer_space`, `stats` and `max_datagram_size` (`:1603–1625`).

### 12.3 Fix: cheapest first, the law unchanged

**F1. Arm the republish only while this path's gate is closed.**
- The producer stores `view.hoff.wanted` when its decision refuses a waiting first send on path i (`begin_turn`/`check` already set `p.refused`), and clears it when it admits.
- The owner's rule becomes handed > `tx` **and** `wanted`. On the open → closed edge the producer sends one nudge on the existing command channel, so there is no new `select!` branch and arm-off traces are unchanged.
- **The formula is unchanged; τ̂_o's sample set is not.** A stale `tx` only over-reads B, so it errs closed and an open gate needs no fresher `tx`. But two of β's inputs ride on the republish:
  - τ̂_o is the p99 of `timer_wait`, recorded only when the republish timer fires (`io_owner.rs:1433–1437`) and held through silence.
    - L enters β at every decision, open or closed.
    - Under F1, a path whose gate never closes records no sample, and τ̂_o sits at its 1 ms floor.
    - On the GK2 line above (L 6.14 ms with τ̂_o 2.97 ms) that is β −32 % at the first closure, until closed-time samples arrive.
  - The view's srtt is also refreshed only by publishes, so an open, idle path reads it older.
- So F1 moves a law input. It is the owner's call, with `tau_o` and `tau_floor_bind` as witnesses.
- One variant keeps τ̂_o's sample set: record the realized wait at every full publish while unsent data is held, whichever event drove the publish.
- The reopen-without-inbound-traffic test (§2 item 3) must stay green.
- No dial is read; `wanted` is the gate's own B ≥ β state.
- **Predicted** (upper bounds, from the table):
  - server ΔCPU → about 0 on every cell (K2 −2.56 s, PC −1.74, LR −0.12, BU −0.11), since no gate runs there;
  - client off-producer residual removed where the gate rarely closes (PC, 708 edges: up to −1.69 s, −7 %; LR −0.13; BU −0.15). There the client cost falls to the producer term, about +3–4 %. **Superseded (§19.5):** at β < 1 (LR, BU) every look wants the timer, so F1 saves nothing on the client there; PC holds only where B + n stays below β.
  - On K2 and K8 the gate is closed in 66 % and 79 % of turns, with about 13.7 k / 17.9 k closed → open edges. The edges are approximate: they come from the `reopen` count, which §9 found is the shadow gauge on gate=on lines.
  - So F1 saves at most the open share of the wakes, minus the nudges. **It may save nothing on the K cells.**

**F2. Move the deadline with the last publish.**
- Recompute it from the current `last_full` each loop, not the one stored at arming. That removes the empty wakes.
- Their count is unmeasured, so the gain is bounded only by the K residual (≤ 0.97 s on K2, 1.6 s/GB). The `owner_timer_idle` counter prices it first.
- **It also moves τ̂_o.** The wait is timed from arming (`t0`, `:1435–1437`), so a deadline that keeps moving reads longer, and τ̂_o and β read higher. F2 must time the wait from the last publish, which is the staleness τ̂_o bounds.

**F3. The decision reads only its inputs, once per decision.**
- `a47da148` already drops placement's re-read (placement spends `granted()`), which halves the per-send reads.
- The rest is to read the decision's own inputs (staged, `tx`, `qwin`, srtt and size: 5 loads) instead of the 22-field gauge read, and to read the gauge fields once per turn.
- **Predicted:** at most the producer term, −0.80 to −0.86 s/GB on the K cells (about −3 %).
- `a47da148`'s own share is not predicted. It drops one read per send, but its burst loop decides on every iteration, and `granted()` still allocates and sorts per send.
- The host ns bench verifies it before the VM.

**Combined, predicted:**
- K2 client +8.4 %: F3 removes at most 2.9 points, leaving ≥ +5.5 %, which is inside the A/A spread. F2 can remove up to the 5.5 off-producer points, but that share is unmeasured;
- server about +0 % on PC, LR and BU (F1);
- PC, LR and BU client about +3–4 %.
- The next run reads `owner_timer_wakes`, the new `owner_timer_idle` and Σ`busy_us` per GB as the witnesses.

**Rejected: a minimum batch before handing over.** Hand-offs do not carry the cost, and GSO sends are already equal. A minimum adds a constant with no provenance and a wait that L does not contain.

## 13. Plan 68t result (2026-11-27, post-data, reported only)

**Ran** on the VM: 54 of 54 rows, n = 3, seed 42, `stops=0`. CAND harness `37fa4be8` (gate tree `bb7133f5`: the `fs_over` fix a47da148, the `beta_max` / U / `ack_bind` gauges, the burst lead-in), BASE `4b2a480c`. Pre-flight green (10 of 10; gate-off sim traces identical to `f80715eb`, 0 of 14). Ledger in `docs/l1-raw/hoff68t/`. The `bbr_rs` app-limited fix (d3697f66) is NOT in this tree: the bursty cells read the controller before that fix.

**Leak:** `fs_over` = 0 on every GATE row and path (closed/spent 0/0). As noted in §11 this now holds by construction; the U bound is the reading that tests B against β:
- U (`B max > β max + one batch`): K2 1/644 windows, K8 leg 0 1/531, A2 0/648, P7 0/718, P8 2/717. Exceptions: K8 leg 1 163/531 (exempt traffic on the slow leg, §9) and the bursty cells 15–25 of about 430.
- `beta_max` reaches 2 000–2 800 against a p50 of about 80 (W ≈ 241 kB with srtt 10–13 ms, L at its 2 ms floor). B does not follow it (b_max 186–616), so the spikes do not turn into staged data at these loads.

**Bursty Realtime after a 5 s saturating lead-in (W1/W2/W4: 10/20/40-datagram frames every 33 ms), BASE / R4 / GATE:**

| frame | goodput | in-order p99 | in-order max |
|---|---|---|---|
| 10 | 14.5 / 14.5 / 14.5 | 125 / 157 / 61 ms | 204 / 256 / 94 ms |
| 20 | 15.5 / 15.6 / 15.4 | 174 / 146 / 45 ms | 338 / 189 / 90 ms |
| 40 | 17.5 / 17.3 / 17.4 | 170 / 199 / 51 ms | 688 / 1 494 / 91 ms |

- All arms in ProbeBw after 10 s (share 1.00). The gate binds on bursts (5.5–6.9 refusals per frame), so the cell tests what BU could not.
- GATE has the shortest tail at every frame size (p99 2–4× lower, max under 100 ms); R4 alone has the worst tail at 40 (1.5 s). Repair share equal or higher with the gate (0.21–0.24).
- `ack_bind` reads 0.89–0.93 here: Revision 5's proposed cap would bind on almost every bursty turn. That is evidence against shipping it as drafted (it would cut admission during bursts that the gate handles well today).

**Auto at 75 and 80 % (P7, P8):**
- P7 (75 Mbit): all arms carry 75; GATE coded share 0.131 against BASE 0.138 (`spare_bind` 0.041). Repair essentially intact.
- P8 (80 Mbit): BASE and R4 saturate at 76 (in-order p99 751 / 723 ms); GATE carries 80 with p99 85 ms and coded share 0.096 (`spare_bind` 0.18).
- The clamp starts to bind between 75 and 80 Mbit, as the arithmetic in §10's correction predicted (about 78). The 85 % reading is not a defect finding.

**CPU (client per GB, GATE against BASE, cross-session on K):** K2 +8 %, K8 +13 %, A2 −19 %, P7 +4 %, P8 −1 %, W cells −1 to −11 %. The F3 decision-read trim and the `owner_timer_idle` counter are not in this tree.

**Open:** c2 Bulk goodput DIAG68 0.990; c8 leg-0 batch DIAG68 (17.1 against 25.7); reopen max 15 ms against L 6.2 ms (the §9 gauge artifact still unfixed); the `bbr_rs` app-limited fix needs its own off-Bulk reading (the W cells are the place).

## 14. Plans 68u and 68v (registration, 2026-11-28, before any row; reported only)

Fable's design (2026-11-27): the three changes since 68t are read apart, not as one tree. Harness `harness68` `b6b8b28e`; engine `handoff-gate` `43a70ae8`, `hgate-fixw` `8d6490c1` (= d3697f66 + the witness commits). Neither plan decides a merge; both feed the step-2 registration.

**Execution witness added first.** d3697f66's per-packet marking had no in-vivo counter. `[QCC]` now ends each path block with `qal=<sends_marked>/<bubbles_opened>/<rejected_app_limited>` (observation only, never read by the law; unit test `qal_witness_counts_marked_sends_and_bubbles`).

### 14.1 68u: the bbr_rs app-limited fix, off Bulk

- **Seats:** BASE `bb7133f5` (the 68t build, no per-packet marking), CAND launch tree `launch68u` `d4334177` (harness68 `b6b8b28e`'s tools with `hgate-fixw` `8d6490c1`'s engine: `git diff 8d6490c1 d4334177 -- raptorpath` and `git diff b6b8b28e d4334177 -- tools` are both empty). As an identity check, the rebuilt `bb7133f5` binary is compared with 68t's CAND sha. **Arms on both:** R4 (bbr_rs, gate off) and GATE (bbr_rs + gate). **Cells:** W1, W2, W4 as 68t (10 / 20 / 40 datagrams per 33 ms frame after the lead-in). n = 3, seed 42: 36 rows.
- **Witness (VOID if it fails):** every CAND W row shows `sends_marked` > 0 on the active legs (`WITNESS-QAL`). BASE prints no `qal=`.
- **Predictions (from §12.1's mechanism):**
  1. **b̂ after the lead-in.** BASE: `qbw` falls to about one frame's delivery rate within about 0.33 s (10 rounds of one frame). CAND: bubble samples are raise-only, so `qbw` holds near the lead-in's value. Prediction: CAND's W-phase median `qbw` is at least 3× BASE's on each cell and arm, and at least 0.5× the lead-in median.
  2. **R4 delay.** With b̂ held, the window no longer throttles a frame burst. R4's p99 and max delivered delay fall on every W cell (CAND < BASE, all three cells), and CAND-R4's p99 lands within 1.5× of BASE-GATE's.
  3. **The gate on the fixed controller.** β = R·L/s with R = 1.25·cwnd/srtt, and cwnd scales with b̂. If prediction 1 holds, β rises about as much as b̂, so the gate closes far less on the W cells. Predicted: CAND-GATE's `beta_max` at least 3× BASE-GATE's, and its closed share of turns well below BASE-GATE's, on each cell. Then CAND-GATE's p99 delay lies within ±25 % of CAND-R4's.
  - **Headline: GATE against R4 on the fixed controller (CAND).** 68t's "the gate gives the shortest bursty tail" (§13) was measured on the collapsed window. If CAND-R4 lands near CAND-GATE, that claim is corrected to "on the collapsed controller" in the report to the owner.
  - **Gate Revision 5.** Its cap's 90 % bind on bursty turns (§13) was read on the same collapsed window. `ack_bind` is read again on CAND's W rows; the roadmap note says "parked pending 68u".
  4. **Goodput.** The flow is app-limited, so goodput is equal (±2 %) on every seat-arm.
- **Falsifiers:** `WITNESS-QAL` fails → the fix does not execute here (VOID, back to the engine). Prediction 1 fails with the witness met → §12.1's diagnosis is wrong or incomplete (a defect finding). Prediction 2 fails with 1 met → b̂ was not what throttled R4.

### 14.2 68v: CPU of F3 and the timer counter

- **Seats:** BASE `hgate-fixw` `8d6490c1` (FIX), CAND `handoff-gate` `43a70ae8` (FIX + F3 + `owner_timer_idle`). **Arms:** GATE on both, plus T (CAND's GATE twin, the A/A noise reference). **Cells:** K2, K8, A2 as 68t. n = 3: 27 rows.
- **Witness:** every CAND row prints `owner_timer_idle` (`WITNESS-IDLE`).
- **Predictions (§12.3):**
  1. **F3.** Client CPU per GB, CAND against BASE, falls by 0 to 0.86 s/GB on K2 and K8 (at most about 3 %). That is likely inside the T twin's spread; it is reported beside the spread, not tested.
  2. **Unchanged:** goodput (±1 %) and the gate's decision fields (F3 is pinned to read the same inputs by a host test).
  3. **`qal=` on K2 / K8:** `sends_marked` about 0 (Bulk is never app-limited).
- **Decision rule for the timer fix (registered now, in CPU):** F2's saving is priced as S = (idle wakes per GB) × c_wake, where c_wake is the client ΔCPU per client timer wake on 68t's clean cells (§12.2's method, with its range). The need is E = CAND's client CPU per GB above BASE-of-68t, less the T twin's spread (what step 2 must recover to sit inside the A/A noise). F2 (a deadline that follows the last publish, with τ̂_o timed from the last publish, derivation first) is built only if S's lower end ≥ E on K2 or K8. Otherwise F1 and F2 are dropped, and step 2 registers the Bulk CPU cost as measured. F1 stays the owner's call either way, because it moves τ̂_o's sample set.

### 14.3 Order

Both run after VM batch 1 (Fable's order). Before the rehearsal: the unfiltered `test_stubrun.py` on harness68 (the worker could not finish it on the host), on the VM between batch-1 sessions.

### 14.4 Amendment 1 (2026-11-30, before any 68u or 68v row): the launch trees

- **68u CAND tree:** `launch68w` `862ffa01` instead of `launch68u` `d4334177`. The engine is the same: `git diff d4334177 862ffa01` over `raptorpath/src`, the Cargo files, `raptorpath-math`, `raptorpath-core`, `gf256` and `vendor` is empty. The tools differ (92 files): launch68w is launch68u with main merged in (the VM batch 1 harness) and the plan-67 tools-diff fixture fix. Harness checks on the VM with these tools: `test_harness46` 10 of 10, `test_stubrun.py` unfiltered ALL OK. The rehearsal ran on this tree.
- **68u BASE:** `bb7133f5`, rebuilt, pinned to 68t's CAND binary `e473d2503cbbb77eb6caf5845190aeca900a9377a184c23e01a10f4a32483c6e` (the identity check of §14.1). If the rebuild does not reproduce it, that is recorded as a finding and the launch uses the saved 68t binary (`LD_BIN_CONTROL`) instead.
- **68v CAND tree:** a new branch `launch68v` `7b8d6dba`: launch68w's tools with `handoff-gate` `43a70ae8`'s engine (`git diff 43a70ae8 7b8d6dba -- raptorpath/src` and `git diff 862ffa01 7b8d6dba -- tools` are both empty). **68v BASE:** the 68u CAND binary, saved from the 68u session.
- **Witness strings checked in the sources:** `qal=` in both 68v trees and the 68u CAND, absent from `bb7133f5`; `owner_timer_idle` only in the 68v CAND. Binary checksums are added below once the rehearsal records them.
- **Recorded by the 68u rehearsal (2026-11-30):** CAND binary `3c0997eb8492235768ca2c0fb88ca6f4f80145e0dd5b4a5f2d2f9462ff7d9fe3` (carries `qal=`, no `owner_timer_idle`); the rebuilt BASE `bb7133f5` equals the pin `e473d250…` (identity check passed). The CAND binary is saved on the VM for 68v's BASE seat. The launch pins `LD_BIN_SHA_CAND` and `LD_BIN_SHA_CONTROL` to these two values.
- **Recorded by the 68v rehearsal (2026-11-30, before any 68v row):** CAND binary (launch68v `7b8d6dba`) `db25829756b595fefd87433d661d78d37ef82953e3dffc6162de5271945d9393`, carrying `owner_timer_idle` and `qal=`; BASE = the saved 68u CAND binary through `LD_BIN_CONTROL`, equal to its pin `3c0997eb…`. Smoke rows: the scorer's `owner_timer_idle` (9778 on GK2) equals the raw `[HOFF]` line. The launch pins both values.

## 15. Plan 68u result (2026-11-30, post-data, reported only)

**Ran** on the VM: 36 of 36 rows LIVE, n = 3, seed 42, `stops=0`. CAND binary `3c0997eb…` (launch68w `862ffa01`), BASE `e473d250…` (`bb7133f5` rebuilt; equals 68t's CAND, so the §14.1 identity check passed). Both shas match §14.4. A first launch aborted at the idle precondition (`procs_running` 11) and ran nothing. Ledger, launch logs and the rehearsal are in `docs/l1-raw/hoff68u/`. The per-row logs are in `rep68u/diag-ld.tgz`. Post-data scripts and their output are in `post/`; run them as `python -I split.py <tools/l1> <diag-ld>`.

**Witness.** `WITNESS-QAL` is met: 18 of 18 CAND rows show `sends_marked` > 0 (5 009–14 479). BASE prints no `qal=` (18 of 18), as expected. The fix executes, so nothing is VOID.

### 15.1 The predictions, on the registered statistics (the scorer's whole-run readouts)

| # | registered statistic | value (median [row range]) | verdict |
|---|---|---|---|
| 1 | W-phase median `qbw` (t ≥ 10 s): CAND ≥ 3× BASE per cell and arm, and ≥ 0.5× the lead-in median | CAND 0.95–1.09× link against BASE 0.04–0.20×. The weakest pair is W4: CAND 12.6 against BASE 2.5 MB/s, 5.1×. CAND's frame-phase median over its own lead-in (t < 5 s) is 0.98–1.04. The scorer does not print the lead-in clause; it comes from `split.py`. | **held** |
| 2 | R4 p99 and max fall on every W cell (CAND < BASE), and CAND-R4 p99 ≤ 1.5× BASE-GATE p99 | R4 p99 BASE → CAND: W1 171 → 243 ms, W2 252 → 157, W4 147 → 132; max 209 → 257, 297 → 166, 185 → 141. Rows overlap on every cell (W1 143–285 against 163–252). CAND-R4 / BASE-GATE p99 = 5.2×, 3.7×, 2.4×. | **failed** |
| 3a | CAND-GATE `beta_max` ≥ 3× BASE-GATE's, per cell | 2 458 / 2 503 = 0.98×, 2 852 / 2 822 = 1.01×, 3 498 / 2 280 = 1.53× | **failed** |
| 3b | closed share of turns well below BASE-GATE's | No gauge is named. Scorer `hand_bind` median: CAND 0.000 on every cell against BASE 0.010 / 0.038 / 0.035. Whole-run closed turns over all turns: about 0.04 on both seats. | below on the median; not "well below" on the turn share. Reported both ways, no verdict picked |
| 3c | CAND-GATE p99 within ±25 % of CAND-R4's | 46 / 243 = 0.19, 43 / 157 = 0.27, 43 / 132 = 0.32 | **failed** (the gate is shorter) |
| 4 | goodput equal ±2 % on every seat-arm | Unrounded medians: the highest over the lowest seat-arm is +1.2 % on each cell. The GATE arms are 1.2 % lower on both seats. Rows YW1 r1 (14.12) and GW2 r3 (15.07) sit 3.4 % and 3.3 % under their cell's highest median. | **held** (on medians) |

**Falsifiers, applied literally.**
- The witness is met and prediction 1 held, so §12.1's diagnosis stands. Under per-packet marking b̂ holds at the link rate instead of collapsing to one frame's rate.
- Prediction 2 failed with 1 met, so the registered consequence fires: "b̂ was not what throttled R4". It is recorded.
- Prediction 3 has no registered falsifier.
- The headline's correction clause ("if CAND-R4 lands near CAND-GATE") does not fire on the registered statistic.

### 15.2 Defect finding (post-data): the registered delay and `beta_max` readouts are set outside the frame phase

The scorer's delay quantiles are over the whole run, and `beta_max` is over every window, cold start included. On the W cells the run opens with a 5 s saturating lead-in. These readouts are set there, not in the frame phase the predictions are about This is an observation `OUTSIDE THE PRE-REGISTERED SET`, with no verdict. Burst-phase delay is `NEEDS-MORE-<frame-phase delay readout>`. Read from `post/split.out` and `post/tmax.out` (cut at t = 10 s, the window `qbw_after` uses):

- **The delay tail is the lead-in.**
  - Every CAND-R4 delay tick over 100 ms lies at t ≤ 7.3 s. The same holds on BASE-R4, except the W2 rows and XW4 r2, which also have ticks to 26–35 s.
  - No GATE row has a tick over 100 ms.
  - During the lead-in `qbw` is 12–13 MB/s on all four seat-arms, so b̂ is not collapsed there on either seat.
  - The R4 lead-in backlog is B p95 max 1 066–2 402 datagrams on both seats, against 168–396 on GATE. With the gate off, quinn's queue fills during the saturating lead-in.
  - So prediction 2's falsifier is right about the tail it read: b̂ did not cause it. **It does not test §12.1's mechanism, and it is not a finding against §12.1.** It is a finding against §14.1's premise that R4's tail on this cell was a frame burst throttled by the window.
- **Frame-phase delay** (t ≥ 10 s, p99 row range):

  | cell | BASE-R4 | CAND-R4 | BASE-GATE | CAND-GATE |
  |---|---|---|---|---|
  | W1 | 27.5–37.5 | 25.0–30.0 | 37.5–55.0 | 26.2–37.5 |
  | W2 | 67.5–105.0 | 33.8 | 32.5–46.9 | 33.8–37.5 |
  | W4 | 37.5–75.0 | 37.5–60.0 | 39.4–41.3 | 34.7–51.6 |

  - About 104 ticks per row, so p99 is the second-largest tick, and the values are quantised (25.0, 33.8 and 37.5 recur).
  - W2 separates: R4 falls with the fix (max 112–305 → 34–38 ms, frame B p95 max 119–245 → 30–46). W1 and W4 overlap, so they give no direction.
  - In the frame phase CAND-GATE and CAND-R4 are about equal (W2 +11 %, W4 +3 % on medians; W1 37.5 against 25.0, both tick-quantised).
- **The headline, re-read.** On the fixed controller the gate's 5× shorter whole-run tail is the lead-in, where it binds on 4 % of turns and holds B near 200 datagrams against 1 000–2 400. During the bursts it barely acts: on CAND the gate's own frame-phase witness is not met (refusals per frame 0.043 against ≥ 0.5 at k = 20, below), so no burst-phase gate effect is witnessed (MEASUREMENT DISCIPLINE 1). The frame-phase delay null alone would not carry that, at n = 3 and 4 Hz ticks. So §14.1's "corrected to on the collapsed controller" case is the one the frame phase supports. This conflicts with a read that keeps "the gate gives the shortest bursty tail" on the whole-run numbers.
- **68t, re-read the same way** (`post/split68t.out`; reported, §13 not edited). Most 68t W tails also sit in t < 10 s:
  - BASE: lead-in 109–338 ms against frames 30–62;
  - R4: lead-in 95–291 ms against frames 37.5–58.
  - Only the W4 r1 rows of those two arms show a frame-phase tail (BASE 688 ms max; R4 1 494 ms), on the collapsed controller.
  - So §13's "shortest bursty tail" was mostly a lead-in reading.
- **`beta_max`.** The whole-run maxima of 2 280–3 498 (W 241 kB, L at its 2 ms floor) come from t < 2 s on both seats. From t = 2 to 10 s they read 200–742. In the frame phase, β moves as prediction 3 argued:
  - per-window β median: CAND-GATE 125–157 against BASE-GATE 16–48;
  - frame-phase `beta_max`, cell max over rows: 417 / 68 = 6.1×, 388 / 88 = 4.4×, 1 920 / 191 = 10×.
- **Closed share, frame phase:** CAND-GATE 0.0014–0.0048 of turns against BASE-GATE 0.017–0.039 (5–20× lower). On R4 arms `hand_bind` is the shadow model's reading, never a refusal.

**Parser check (asked post-data).** `hand_bind = 0.000` on every CAND arm is real, not a parser miss.
- The raw `[HOFF]` lines have the same format on both binaries (GW1, RW1, XW1 and YW1 r1 read field by field).
- On CAND most windows after the lead-in read exactly 0, so the median over windows is 0.
- The refusal counts agree too: GW1 r1 has 4 447 closed turns at t = 2–10 s and 29 after, which sums to the scorer's 4 476.
- The unfixed scorer re-run on the host reproduces `rep68u/score.txt` byte-identically.

**The defective readout is `refusals/frame`.** It divides whole-run refusals by the 909 frames, but about 98 % of those refusals are lead-in refusals.
- Fixed on `s68fix68u` `a31d72ea` (off launch68w), red first in `test_s68.py`. The fix also makes `report <ledger> <raw>` re-read the cell lines, not only ROW68.
- Re-run on this ledger (`post/score-fixed.txt`), frame-phase refusals per frame against the recorded whole-run figure:
  - CAND-GATE 0.037 / 0.043 / 0.105 against 4.565 / 4.718 / 5.140;
  - BASE-GATE 0.249 / 0.955 / 1.522 against 5.151 / 5.999 / 6.263.
- The BW cell's own condition (frames with a refusal ≥ 0.5 at k = 20) is not met on CAND W2 (0.043), and is met on BASE W2.
- Against the recorded `rep68u/score.txt`, only the `refusals/frame` lines change, plus the way the `qcc` dict prints on all 36 ROW68 lines (key order and quoting from the raw re-read; same numbers). `score-fixed.txt` needs the raw dir (`report <ld.log> <diag-ld>`); without it the new field prints `-`.

### 15.3 What it means (the frame-phase numbers here are post-data)

- **§12.1:** confirmed. Per-packet marking executes and holds b̂ (1.04× link against 0.04–0.19×). Its scope note stands.
- **Hand-off gate:** on the fixed controller these frames (10–40 datagrams per 33 ms) sit below β, and the gate closes on 0.1–0.5 % of frame-phase turns. Its measured value here is the saturating lead-in (delay 30–83 ms against R4's 99–383 ms), at about 1.2 % goodput on both seats. The cell does not show a burst-phase benefit.
- **The W cell:** the cell needs a delay readout restricted to the frame phase before it scores bursts. `beta_max` needs the same cut. Until then its whole-run tail is a lead-in reading.
- **Gate Revision 5:** `ack_bind` on CAND reads 0.536 / 0.538 / 0.678 over the whole run (scorer mean) and 0.23–0.56 / 0.51–0.56 / 0.72–0.76 in the frame phase. BASE reads 0.91–1.00. This is lower than on the collapsed window but far above `sender-queue-law.md`'s ≤ 0.05 for app-limited bursts. That prediction had no registered refuter; it reads far above it here, and the cap would still bind on about half the burst turns. Whether a binding cap closes the gate (cap < B) is not read here.

## 16. Plan 68v result (2026-12-01, post-data, reported only)

**Ran** on the VM: 27 of 27 rows LIVE, n = 3, seed 42, `stops=0`. CAND binary `db258297…` (launch68v `7b8d6dba`), BASE `3c0997eb…` (the saved 68u CAND binary through `LD_BIN_CONTROL`). Both match §14.4. Ledger in `docs/l1-raw/hoff68v/`; per-row logs in `rep68v/diag-ld.tgz`; post-data script and output in `post/` (`python -I busy.py <extracted diag-ld>`). Rows move 600 MB each (`ld.log` `bytes=600000000`), the GB used below.

**Witness.** `WITNESS-IDLE` 18 of 18: every CAND row prints `owner_timer_idle`; BASE prints it absent. Met.

| # | registered statistic | value (median [row range]) | verdict |
|---|---|---|---|
| 1 | F3: client CPU/GB, CAND against BASE, falls 0 to 0.86 s/GB on K2, K8 (reported beside the T spread) | K2 34.22 [33.73–34.85] against 33.82 [33.73–33.98]; K8 39.88 [39.50–39.98] against 39.42 [38.25–39.72]; A2 35.63 against 35.02. T−BASE on the same CAND binary: +0.08, +0.15, −0.99. | no fall seen; no change resolvable at n = 3 |
| 1w | F3's witness (§12.3: Σ`busy_us` per GB, the sender loop's body time) | K2 9.94 [9.71–10.23] against 9.80 [9.77–9.91] (T 9.82); K8 12.06 [11.83–12.13] against 11.69 [11.63–11.89] (T 11.94) | the producer time did not fall; a fall of 0.8 s/GB would be outside both row ranges. F3 executes: `52130278` switches both of §12.2's read sites (`check_live` in the burst loop, `open_live` in placement) to `read_decision`. **F3 saves about nothing**, the zero end of its range. No host ns figure for the trimmed read was recorded (the bench is an ignored test). |
| 2 | goodput ±1 % and the gate's decision fields unchanged | goodput CAND/BASE 1.000, 0.999, 1.003. `hand_bind` 0.655/0.656, 0.723/0.722, 0.653/0.656; `spare_bind` 0.988/0.989, 0.965/0.965, 0.988/0.988; batch 17.5/17.4, 16.8/16.8, 17.4/17.4 | held |
| 3 | `qal=` `sends_marked` about 0 on K2, K8 | CAND median 381 (K2) and 1 887 (K8, both legs) per row against about 506 k first sends; one row (TK2 r1) 12 569, the row with `starve` 0.071 and `app_limited` 0.155. BASE marks the same order (820, 1 786). | held on count. The tolerance (≤ 0.4 % on 17 of 18 rows) is post-data: "about 0" had no number. The premise "Bulk is never app-limited" is false: bubbles open on 18 of 18 rows, BASE too. Not caused by F3. |

**New gauge.** `owner_timer_idle / owner_timer_wakes` = 0.32 (K2), 0.29 (K8), 0.33 (A2), tight across rows: about a third of the owner's timer wakes publish nothing (§12.2's stale deadline, now counted).

**Decision rule for F2 (§14.2), as registered:**
- Idle wakes per GB: K2 9 581 / 0.6 = 16.0 k; K8 14 001 / 0.6 = 23.3 k.
- c_wake: **deviation.** §14.2 names "68t's clean cells (§12.2's method)", but 68t has no cell that meets §12.2's rule 1 (PC, LR and BU are 68r and 68s cells). The value used is §12.2's own per-wake residual on its clean cells: 40–58 µs (BU 40, PC 51, LR 58). It is an upper bound for an empty wake, since an empty wake skips the publish (three connection locks) that the residual prices.
- S = 16.0 k × 40–58 µs = 0.64–0.93 s/GB (K2); 23.3 k × 40–58 µs = 0.93–1.35 s/GB (K8).
- E = CAND client CPU/GB − BASE-of-68t − T spread: K2 34.22 − 29.78 − 0.32 = 4.12 s/GB; K8 39.88 − 32.82 − 0.32 = 6.74 s/GB.
- Break-even: E per idle wake is 258 µs (K2) and 289 µs (K8), about five times the dearest wake measured.
- **S's lower end < E on both cells (its upper end too). F2 is not built.** Step 2 registers the Bulk CPU cost as measured.
- Robustness (post-data, labelled): E is cross-session. This session's BASE-GATE already reads +1.5 s/GB (K2) and +2.2 (K8) over 68t's GATE, on the same gate engine plus the app-limited fix. Plan 68's within-session cost of the gate (+2.47 and +2.15 s/GB against R4), less the spread, still exceeds S's upper end, so drift does not carry the verdict.
- F1 is not decided by this rule: it moves τ̂_o's sample set, so it stays with the owner.

**What this changes:**
- **The gate's Bulk CPU cost stands as measured.** Cross-session it reads +15 % (K2) and +21 % (K8) against 68t's no-gate BASE; within plan 68's session it was +8.4 % and +6.5 % against R4. The scored test (step 2) needs a no-gate arm in the same session to price it.
- **§12.2's split is in doubt.** The producer reads were a third of the cost; trimming them (F3) left producer time unchanged. Either the reads were not the producer's cost or F3 does not remove them in vivo (no in-vivo read counter exists; the host test pins only that F3 reads the same inputs).
- **τ̂_o reads 2.970 ms on all 27 rows**, as in plan 68, while τ̂_p moves. 2.97 ms is the lowest of the √2 histogram edges that §11 found τ̂_o can take (roadmap `model-defect-tau-o-quantized`), so this is that known defect, not a new one: on these cells the owner's wait sits at or below the first edge, and τ̂_o cannot read lower.

## 17. Step 2 registration (Amendment 2, 2026-12-01, before any step-2 row)

§4 was drafted on 26 Nov, before plans 68 to 68v. This section replaces §4's stages, predictions and cost, and §6's open list, with what those runs measured. §5's decision rule stands except where §17.5 says otherwise. Plan number: **69**, in two sessions (69a scored, 69b reported).

### 17.1 Seats and arms

| seat | tree | identity |
|---|---|---|
| **BASE** | unmodified `main`, pinned to the engine tree `gate-step2` was merged on: `main` `3906ac6f` for everything under `raptorpath/` (and the vendored crates). **Engine freeze:** nothing under `raptorpath/` merges into main until 69b ends. At launch, `git diff 3906ac6f main -- raptorpath/` must be empty, or the merge, CI and arm-off identity are redone before any row | built on the VM by the rehearsal; sha recorded; 69a and 69b install it |
| **BASE-P** | branch `perf-knobs` `5bb8c147`: the same `main` plus the perf client's default-off offered-load knobs only (`RWM_PERF_RATE_MBIT`, `RWM_PERF_BURST`; cherry-picks of `269c11fe`, `9b3b30b3`, `05e758c9`). **The branch itself never merges** (if G2 merges `gate-step2`, the same default-off knobs reach main with it, since CAND carries them): VM batch 1's pattern (`vmb-p1` / `vmb-p2`, the pacer on S1 and S2 for stage R2 only). The pacer reached main in `4ee1df9b` and was lost in the `6d2e379b` squash; batch 1 then kept it off main. `git diff main perf-knobs -- raptorpath/src` lists `perf.rs`, `gates.rs`, `gates/tests.rs` only | built by the plan-69 rehearsal with the other two seats (17.2); sha recorded; 69b installs it. Stages L and P only (no BASE without it can offer a paced or low-rate load) |
| **CAND** | branch `gate-step2`: `handoff-gate` `43a70ae8` (the gate, the `bbr_rs` app-limited fix `d3697f66`, F3, `owner_timer_idle`) merged with the same `main` (`git merge-tree` clean before `perf-knobs`; re-checked after it). `git diff main gate-step2 -- raptorpath/src` lists only `handoff-gate`'s files, and **`git diff perf-knobs gate-step2 -- raptorpath/src/perf.rs` is empty**, so L and P compare one load source | built by the rehearsal; sha recorded; 69a and 69b install the rehearsal's binary against its pin |

| arm | seat | env beyond the stage's own | role |
|---|---|---|---|
| **B** | BASE (BASE-P in L and P) | none (quinn's BBR) | baseline, scored |
| **G** | CAND | `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` | candidate, scored |
| **R4** | CAND | `RWM_QUIC_CC=bbr_rs` (gate off) | stage K only, reported |
| **Z** | CAND | none: both arms off (quinn's BBR, no gate) | the second guard (stage G2): the candidate's code merged default-off |

- **Why Z.** The scored question for G (the gate as the new default) goes to the owner whatever its label (§5). The code itself (the gate, `bbr_rs` round 2 and the app-limited fix, all behind default-off arms) can merge onto main without changing a default, as earlier default-off arms did, if a guard shows the candidate with both arms off costs nothing. Roadmap items wait on that merge (`cc-bbrrs-r2`, `store-fix-maxbw-minrtt`, `cc-pacing-seam`). This is VM batch 1's two-guard shape (67g: G1 and G2 in one session).
- **Controller witnesses (`VOID-WITNESS` otherwise):**
  - every G and R4 row echoes `bbr_rs` ("burst-robust BBR" on the client);
  - every B and Z row echoes quinn's BBR;
  - every G row echoes `gate=on`; every B, R4 and Z row has no `gate=on`.
  - `RWM_HOFF_GATE` joins the battery's `env -u` scrub list (it is not on it today, `loopdiag_battery.sh:678`), so no launch env leaks the arm onto B.

- **`RWM_GEN=0 RWM_DIAG=1` on every row of every arm** (the battery's base env, `loopdiag_battery.sh:604`), plus plan 41d's `RWM_RTOBS=1 RWM_RDIAG=1`.
  - G's hand-off counters (`HoffCounters`) run whenever the gate is on (`io_owner.rs:447`: `diag || hoff_gate`). Their cost is part of the gate as shipped, so it belongs in the clause.
  - The `[HOFF]` line is DIAG-only: one `report()` per 250 ms tick. Its cost is not measured; predicted ≤ 0.5 % (labelled).
  - R4 under DIAG carries the counters and the line without the gate. So stage K's G/R4 isolates the gate's decision and timer, and R4/B is `bbr_rs` plus the gauges.
- The G-row witness `hand_bind` comes from G's `[HOFF]` lines; BASE prints none.
- F1 and F2 are not in CAND (§16).
- The §8.4 amendment (reading cwnd for R) moves from "accepted before step 2" (§6) to "accepted before any default change". Q-S10's ruling allows reading cwnd behind a default-off arm until the amendment is accepted, so a default-off merge (G2) is inside it, and making the gate the default (G1's question) is not. §5 already routes that question to the owner, so measuring first changes no decision.

### 17.2 Stages

**Session 69a (scored).**

| stage | cells | arms, rows | role and witnesses |
|---|---|---|---|
| **G1** | plan 41d exactly: c1s and c1d at guard size, c2 and c8 at 600 MB, Bulk, `--window-reliable`, its order, seeds and relabelling | B, G: 96 | **scored**: clause set v2, rank-minp, one-sided, N_PERM 10 000, seed 4141, PASS iff p > 0.05. Witnesses: the controller witnesses (§17.1); on c2 and c8 G rows `hand_bind` > 0 (`VOID-INERT` otherwise). G1's B arm is the same-session no-gate price of `bbr_rs` plus the gate, at n = 12 |
| **G2** | plan 41d exactly, after G1 (67g's G2 pattern, the seats rebound) | B, Z: 96 | **scored**, the same test. Witnesses: the controller witnesses; no `[HOFF]` `gate=on` and no `[QCC]` `bbr_rs` block on Z rows |

**Session 69b (reported only; the 69a binaries, BASE-P built).**

| stage | cells | arms, rows | role and witnesses |
|---|---|---|---|
| **K** | c2 and c8 Bulk at 600 MB | B, G, R4 interleaved per group: 6 + 6 + 6 per cell = 36 | reported: separates `bbr_rs` from the gate (G/R4, R4/B) in its own interleave, so no block confound with another stage |
| **A** | c2 and c8 Auto at 600 MB | B, G, Z: 6 + 6 + 6 per cell = 36 | `cod` > 0 on B and Z (`VOID-NOREPAIR`); `hand_bind` > 0 on G (`VOID-INERT`). Z is G2's off-Bulk stage (`meas-guard-bulk-blind`) |
| **RT** | c2 Realtime at 100 MB, ρ = 1 (`window_reliable: true` on both ends, plan 64's stage R pattern) | B, G, Z: 12 + 12 + 12 = 36 | delay and repair; Z is G2's off-Bulk stage |
| **L** | 68r's LR (Realtime ρ = 1, about 36 datagrams/s) | B, G: 12 | the β < 1 handling: G's repairs per source within the registered tolerance of B's (§17.5), and B max on G ≤ max(2, B's). Not against the rate law's r: 68r read about 2.5 % repair against r ≈ 0.45 on every arm, BASE included (`rate-defect-lowrate-cancel`, open), which the gate does not own |
| **P** | 68r's PC (Auto, 70 % of the link) | B, G: 12 | the clamp with headroom: `spare_bind` ≤ 0.05 on G (68r read 0.018); coded share G within the registered tolerance of B's (§17.5) |

- **The bursty stage (§4's B) is dropped.** On the fixed controller these frames sit below β (68u: closed on 0.1–0.5 % of frame-phase turns, 0.043 refusals per frame against the 0.5 witness), so it would read `VOID-INERT`. Bursts that bind need frames larger than β: a new cell, not needed for the merge question.
- ρ < 1 is not run (Q-S11).
- The scorer fix `s68fix68u` `a31d72ea` is merged into the harness.

**Budget (one basis: plan 67's, measured durations plus a registered allowance).**
- Plan 67's registered 67g budget was 10 000 s for two 41d stages against LD_HARD = launch + 3 h. They ran 52 and 49 min (`docs/l1-raw/vmb1/launch2.out`). 600 MB Bulk rows run about 65 s in plans 68–68v; paced 60 s rows about 75 s.
- **Binaries come from the rehearsal (67g's pattern).** The plan-69 rehearsal builds BASE, CAND and BASE-P, records their shas, and saves them. 69a and 69b install the saved binaries against their pins and build nothing; tools tests are reused when `tools/l1` is byte-identical. 67g did exactly this: seats installed in 1 s, then the two 41d stages ran 2 926 s and 2 932 s (`docs/l1-raw/vmb1/launch2.out`).
- **The engine freeze is checked by the operator on the host before each launch** (`git diff 3906ac6f github/main -- raptorpath/` empty); the harness does not see main.
- **69a:** no smoke of its own (the rehearsal is the smoke, as in 67g); locks, parser test and installs about 4 min; G1 and G2 about 2 930 s each; one replacement run per stage (≤ 4 slots, about 10 min each). About 6 100–7 300 s; registered worst case 10 000 s (67g's figure); `LD_HARD` = launch + 3 h.
- **69b:** installs and tests about 10 min; K 36 × 65 s, A 36 × 65 s, RT 36 × 30 s, L and P 24 × 75 s. About 2.2 h; registered worst case 12 600 s; `LD_HARD` = launch + 4 h.
- Both sit under the owner's 5 h cap. `plan69.py budget` holds these figures, and `loopdiag_run_all.sh` refuses a launch with less time left (plan 67's rule). Plan 67's truncation rules apply: a stage with under 1 800 s left is not started, and a cut stage is scored at the n it reached and reads no PASS.

### 17.3 Predictions (registered now)

- **The scored clauses** are clause set v2's 22: goodput, `cpu_cli/GB`, `cpu_srv/GB`, `lag_E_cli` and `lag_E_srv` on each of c1s, c1d, c2 and c8, plus `inorder_delay_mean` on c2 and c8.
- **The test is one-sided:** only CAND worse can flag.
- **The bands carry drift.** They come from plans 68 and 68r, whose BASE predates VM batch 1's merges.

| cell | clause (G / B) | band | source |
|---|---|---|---|
| c1s | goodput; cpu_cli/GB; cpu_srv/GB | 0.97–1.03; 1.00–1.10; 1.00–1.12 | the gate rarely binds (β ≈ 920 above its queue), but the owner timer still fires on control datagrams (§12.2) |
| c1d | goodput | 0.98–1.06 | unchanged from §4 |
| c2 | goodput; cpu_cli/GB; cpu_srv/GB; inorder_delay_mean | 0.985–1.005; 1.04–1.12; 1.05–1.15; 0.08–0.20 | plan 68 within-session +7 % / +11 %, 344 → 41 ms; 68v found no saving |
| c8 | goodput; cpu_cli/GB; cpu_srv/GB; inorder_delay_mean | 1.03–1.15; 1.03–1.12; 0.80–0.95; 0.01–0.06 | plan 68: +10.1 %, +7 %, −16 %, 4.23 → 0.12 s |
| all | lag_E_cli, lag_E_srv | no band | `lag_E` is the main runtime's scheduling lag (`[LAG]` p99 − min, `threadpd_parse.lag_E`), printed only under `RWM_RTOBS`. No gate row has run with it (68–68v rows read `cli_lag_E` null), so there is no reading to band from. Both trees print `[LAG]` under `RWM_RTOBS` (`main.rs:235`). Direction, labelled: the owner's 1 ms timer adds wakes, so `lag_E_cli` may rise. The label prediction does not rest on these clauses |

- **G2 (Z against B): PASS predicted, P(PASS) ≈ 0.9.** With both arms off, CAND runs main's paths plus the arm checks and the always-on counters that are not DIAG-gated. The arm-off decision traces equal main's (§17.7 item 3), so only CPU can move, by at most the per-turn arm branch. One known risk is labelled: `HoffCounters` are on under `RWM_DIAG` (`io_owner.rs:447`, `diag || hoff_gate`), so Z pays the counting cost under the guard's DIAG env. If it flags CPU, that cost is DIAG-only and is read from stage K's R4/B.
- **G1 label: FAIL, P(PASS) ≤ 0.05.**
  - c2 `cpu_cli/GB` reads +4 to +12 % against a BASE resolution of q95 |x| ≈ 0.016 at n = 12 (s54's guard sheet), so it is flagged with near certainty.
  - c2 `cpu_srv/GB` and c8 `cpu_cli/GB` are the second and third routes.
  - §4's 0.35 assumed the cost would be priced away. 68v measured that it is not.
- **Stage K, reported:** G/R4 cpu_cli/GB 1.04–1.10 on c2 and c8 (plan 68: +8.4 % and +6.5 %); R4/B within ±3 %.
- **69b, reported:**
  - A: G's coded share ≤ 0.3 × B's under saturation.
  - RT: an unpaced 100 MB Realtime transfer saturates the link, so the gate cuts its in-order delay as on Bulk: G/B 0.12–0.20 (§4's reported band).
  - L: delay within ±20 % of B's; repair as its witness.
  - P: as its witness.

### 17.4 Session order and stops

- 69a runs first. 69b runs only after 69a's ledger is complete, whatever its label, because it reads the off-Bulk behaviour the merge question needs (`meas-guard-bulk-blind`).
- Stop rules are §3's and Amendment 1's:
  - `fs_over` > 0 on any G row is a stop (the gate leaked);
  - `gate=on` missing on a G row is a harness or build fault: the row is `VOID-WITNESS` and replaced first (§17.1); it is a stop only if the replacement lacks `gate=on` too.
- **Which gate-off rows are stops (fixed 2026-12-01 before any scored row, from the harness review).** A slot whose final row, after its one replacement, lacks `gate=on` is a stop, whatever voided the first row and whether or not the final row finished. A never-replaced gate-off row that did not finish takes plan 41d's worst-rank rule and is reported beside the label; it can only push toward FAIL.
- **Labels of record come from a host re-score** of the saved run directory with the corrected scorer (`harness69` `1c225470`, `s69_score.py`). The VM runs the rehearsed tools (`5479dac8`); its own `score.txt` is reported beside the re-score. When no stop case occurred, the two must agree exactly on verdict and p; a difference is a finding.
- **Run directories:** every launch uses a fresh `LD_ROOT` and `LD_SHM` (checked absent before launch), because stage directories are not cleared and their markers feed the label.
- **A stop is a label, not a halt** (as in plan 68, which ran 36 of 36 rows with `stops=20`, §8). The stage runs its whole table, and its registered test (G1, G2) or report (69b) is computed and printed. A stop withholds PASS and never masks a FAIL; the ledger records the stop count and rows. Only the stop check's own stop code counts as a stop; any other failure of that check is a harness fault. (Added 2026-12-01 before any row, from the harness review: the drafted harness halted the stage, a rule §3 does not register.)

### 17.5 Decision rule

§5 as written for G1, plus the following.
- **G2 decides the default-off merge.** G2 PASS, with Z's A and RT rows within the tolerances below of B's medians on goodput, coded share and in-order delay, and the gate's law in the paper on main first (§6.8 as proposed, from `sender-queue-law`; CLAUDE.md: the formula and its derivation in the paper before the code): `gate-step2` merges into main with both arms default off. That changes no default, so it needs no owner call (as every default-off arm merged before it). Any other G2 result: no merge; the failing clause goes to the owner with the diagnosis.
- A FAIL carried only by CPU clauses goes to the owner as a CPU-for-delay trade, with stage K's in-session price beside it, provided:
  - every goodput and `inorder_delay_mean` clause is inside its band;
  - 69b's witnesses hold.
- **The reported tolerances ("within A/A"), registered now.** 69b has no twin arm, so its tolerances come from measured spreads at n = 3 between identical arms (68s: about 6 % CPU and 20 % delay; 68v's T twin: goodput 0.1–0.3 %, client CPU 0.9–4.5 %; 68r: coded share 0.133 against 0.136). Medians of a stage's rows, G or Z against B:
  - goodput ±1.5 %;
  - in-order delay mean ±25 %;
  - coded share and repairs per source ±25 % relative, or ±0.005 absolute, whichever is larger;
  - `spare_bind` on G ≤ 0.05 absolute (P's witness);
  - B max on G ≤ max(2, B max on B) (L's witness; restated 2026-12-01 before any row: 68r's stored LR rows read B max 3 on both arms, so an absolute 2 would fail on BASE too and close §17.5's CPU-trade route for a reason the gate does not own). B's B max cannot be read in plan 69: B runs BASE-P, which prints no `[HOFF]` line (§17.1 forbids it there). So the limit is 4, the highest B max the no-gate arms (BASE and R4) read on the same LR cell in 68r (§8: "B max 3–4", on builds that carried the gauge), and the line prints B as unread (amended 2026-12-01 before any row, from the harness review; a limit of 3 would sit inside the no-gate arms' own range).
- A flag on a `lag_E` clause (no band) goes to the owner as a finding, with the rows' `[LAG]` p99 and max, not as part of a trade.
- **`bbr_rs` without the gate: its route to the default** (added 2026-12-01, before any row). `bbr_rs` round 2 reaches main default-off with the G2 merge either way. G1 scores it only together with the gate and is predicted to FAIL on CPU; that label says nothing about `bbr_rs` alone, and stage K's R4/B (n = 6 per cell, reported) cannot resolve a few per cent of CPU against the twin spreads above. So:
  - **The next `bbr_rs` session is registered now, whatever K and G1 read:** a plan-41d guard of R4 against B on the 69a binaries (plan 41d exactly, clause set v2, the same seeds and env as G1, `RWM_DIAG=1`; its own registration and rehearsal before it runs), scored rank-minp, one-sided, N_PERM 10 000, seed 4141, PASS iff p > 0.05. Stage K's R4/B medians are its stated prediction; they decide nothing.
  - **Counter cost, read once.** R4 under DIAG carries the hand-off counters. G2's Z/B (same cells, n = 12) is the counters-only price; K's R4/B and the guard's clauses are reported beside it, so the price of `bbr_rs` itself is read net of it, not twice.
  - **Collapse witness on the same binary.** The promotion call goes to the owner only with §48's collapse readout on the guard's c1s and c1d rows: R2b (share of lines at t ≥ 1 s with `qcwnd` < 0.5·BDP_leg while the leg's B = `hand − tx` ≥ 98 datagrams), CAND median ≤ 0.05 per cell and no CAND row > 0.25 (§48's `NOT-CONTROLLED` rule). B's R2b is reported as the evidence that the collapse is present at all; if B reads no collapse at guard size, the witness is `UNREAD` and that session adds §48's 5 GB c1s stage. If these binaries do not print `qcwnd`, that registration adds the field first. Round 2 changed ProbeRtt and the window law, which the collapse fix rests on, and "collapse gone" was read on round-1 code only (§48b).
  - **The per-packet bench runs unconditionally**, on the VM after 69b's last row (never while rows run): `perf-bbrrs-ring-fix`'s done criterion, `bbr_rs` at most 2× quinn's BBR per packet on the release bench. It closes that node or reopens the ring fix; it does not gate the guard.
  - A guard PASS with R2b met goes to the owner as the call to make `bbr_rs` the default without the gate (`cc-user-bbrrs-promotion`), beside round 1's price (1.5–2.6 % goodput, c8 CPU; `cc-bbrrs-r1`). A FAIL goes to the owner with the failing clauses.
  - **Registration of that session (plan 69c, 2026-12-02, before any row):** [`reg-bbrrs-alone.md`](reg-bbrrs-alone.md).
- **A null on a scored clause.** A G or B row with a null in any of the 22 clause fields is `VOID-WITNESS` and is replaced under 41d's cap. The rehearsal must read all 22 non-null on a G row of each cell (§17.7).

Such a FAIL does not reopen F2, which §16 decided by its registered rule. F1 stays the owner's call (§16).

### 17.6 The "before step 2" rules of §3 and the later "Next" lines

| rule | status |
|---|---|
| c8 server CPU (GATE/BASE > 1.03 or `batch_i` < 0.9 × R4's) | `cpu_srv` read −16 %. The c8 leg-0 batch drop was diagnosed (§12.2: the burst loop ends at a closed gate; GSO sends are equal, so they are not the driver) and the cost is priced (§12, §16). Cleared |
| c2 goodput (GATE/BASE < 0.995: attribute) | plan 68 read −1.0 %; 68v's BASE-GATE about −0.5 % against 68t's BASE (cross-session). **Not attributed.** It does not block: c2 goodput is a scored clause, its band includes the shortfall, and a FAIL there goes to the owner under §5 |
| gate executes (`gate=on`, `hand_bind` > 0.5 at c2, B p95 ≤ β + one batch, RouteProbe reads > 0, `congestion_state()` reads = 0) | `gate=on` and `hand_bind` 0.65 on every row since 68. The B-over-β clause was replaced by `fs_over` = 0 (Amendment 1), which reads 0 since 68t. **`congestion_state()` = 0 is unwitnessed** (no gauge; `UNWITNESSED68`): a source read before the rehearsal (§17.7) |
| clamp at Auto | 68r: the predicate pins repair off only on a full link, where Auto equals Bulk (ledger verdict). Cleared |
| clamp with headroom (`spare_bind` > 0.05 stops) | 68r PC read 0.018; 68t put the onset between 75 and 80 %, as the arithmetic predicted. Cleared at 70 %. The curve's verdict is `rate-spare-clamp-verdict` (open; it does not block at 70 %) |
| bursts with headroom | stage dropped (§17.2) |
| low rate (repairs per source r ± 5 %, B max ≤ 2) | fired on every arm including BASE (68r): a rate-law finding, not the gate's. Stage L's witness is restated (§17.2) |
| §8.4 step in time | reported; the amendment now precedes merge, not measurement (§17.1) |
| §8 "Next": `fs_over` read skew | 68s's token witness found a real one-datagram leak; it was fixed, and 68t reads `fs_over` 0. Cleared |
| §10 "Next": the `fs_over` fix; GBU r1's stall; the clamp curve | The fix is cleared as above. GBU r1's stall sat inside quinn and `bbr_rs`, not the gate (§11), on the controller before the app-limited fix; it is not re-read and does not block (no bursty stage). The clamp curve: `rate-spare-clamp-verdict` |

### 17.7 Before the 69a rehearsal

**Status (2026-12-01, before any row).**
- **CAND head:** `gate-step2` `0522c480`. On top of the merge `9517174c` (main `3906ac6f` + `handoff-gate` `43a70ae8`) it carries:
  - `4a9e8334`: a host path in `docs/l1-raw/bbrrs-r2/red.txt` replaced by a placeholder.
  - `96b41032`: the hand-off gate's code tripped the engine rho deny test (a placement helper took the rho bit, and an intake macro re-scoped main's store-bound reader). The fix keeps main's single `if pol.reliable` at the call site, with two helpers that take no rho bit, and deletes the macro so main's reader stays in `run_window_sender`. The test's tables are unchanged.
  - `0522c480`: an unused import.
- **Checks, in Docker** (rust 1.100.1 on the remote server; CI's runners were starved). All on `96b41032`, which differs from `0522c480` only by that import:
  - `rho_deny_list` 2/2;
  - `--lib gates` 14/14;
  - `--lib hoff_gate` 46 passed, 1 ignored;
  - `cargo check --workspace --all-targets` exit 0.
- **Arm-off identity (item 3):** the seven `sim_cross_os` traces equal main `3906ac6f`'s byte for byte (7/7, same image).
- **Gate-on identity:** with `RWM_HOFF_GATE=1`, `96b41032` gives the same seven traces as the pre-fix `9517174c` (7/7). All 14 logs print `gate=on`, and every armed trace differs from its arm-off trace, so the refactor left the measured gate's behaviour (plans 68 to 68v) unchanged.
- **The final head `0522c480` itself** (Docker, same image): `rho_deny_list` 2/2, `cargo check --workspace --all-targets` exit 0, and the seven gate-off traces equal main `3906ac6f`'s (7/7).
- **Still owed before the rehearsal:**
  - CI green on `0522c480` (required before any merge);
  - the plan-69 harness and its review.

1. **Branch `perf-knobs`** (BASE-P): CI green; with every knob unset, its decision traces equal `main`'s on the host sims.
2. **Branch `gate-step2`:** the merge, then in CI: `cargo check --all-targets`, the release lib, `gates`, `hoff_gate_tests`, `sim_determinism`; `git merge-tree` re-checked; the `perf.rs` identity with `perf-knobs`.
3. **Arm-off identity on the merged tree.** With the gate off and the default controller, `gate-step2` must give `main`'s decision traces byte for byte on the host sims (the `sim_cross_os` traces, as in 80e9e945's check). A clean textual merge does not show this.
4. **`congestion_state()` source read (done 2026-12-01 on `43a70ae8`):**
   - The gate never calls it.
   - Its only runtime caller is the `[QCC]` gauge, `io_owner.rs:1655–1657`. The call runs only on a pending DIAG request (`qcc_req`) and is timed (`qcns`).
   - Its other callers are in `cc_sim.rs`, which is `#[cfg(test)]` (`transport/mod.rs:11`).
   - The gate's cwnd comes from the published path stats (`io_owner.rs:1648`).
   - Under `RWM_DIAG`, G and R4 pay that gauge's lock (about 212 reads per row); main has no such call. Stage K's R4 carries it too.
5. **The plan-69 harness** on `launch68w` + `a31d72ea`:
   - stage G with the seats rebound (plan 67g's pattern);
   - stages K, A, RT, L and P as tables, with the witnesses above;
   - `plan69.py budget` within §17.2's limit;
   - `RWM_HOFF_GATE` added to the `env -u` scrub;
   - `test_stubrun` and the harness tests green.
6. **The rehearsal smoke** holds a G row and a B row on each of c1s, c1d, c2 and c8, plus one Z row on c2, (no gate row ran on c1s or c1d in plans 68–68v), with every witness read and all 22 clause fields non-null.
7. **A pointer in `docs/status.md`** on main names this section as plan 69's registration, before VM contact.
8. **Fable review** of this section and of the harness diff before VM contact.

**Rehearsal (2026-12-01, harness `harness69` `5479dac8`, VM run dir `~/n69r2/ld/run`).** The first rehearsal (10:28Z) ended ABORT-TESTS on two plan-67 harness checks broken by a sentinel-list edit; it built BASE and BASE-P to the same shas as below. The second (16:09Z–17:00Z) ended `LD-ALL-REHEARSAL-DONE` with SMOKE-PASS and REHEARSAL-PASS on all seven stages (g1 g2 k a rt l p); every smoke row LIVE with every witness read, no STOP reading, each row's binary sha equal to its seat, all 22 clause fields non-null on G1's smoke rows. Recorded binaries (built on the VM, saved in `bins69`):
- BASE `dd0655d1a871e1c6c2f81756f22ff52d207559538f0fcdaef917c5e6401dc91a` (commit `3906ac6f`)
- CAND `cae42aff33f376d247946e389d2a4fbd6d1ea25d9867b571bd0d8e29cb6e42ef` (commit `0522c480`)
- BASE-P `3d4d1455ae0e2e251c08580a124d8d6dac50c55ff8f160f217fa6d20d8a98ad9` (commit `5bb8c147`)
- tools manifest `3da397fbeef4b0f1969dbe589daf9ebfb947b0e619019eefed9cdf6982832f0e`

Known limits of the harness, stated before any scored row: the stop and truncation sidecars append, so a re-entered stage directory would accumulate records (each launch uses a fresh run directory); no stub case covers a cut 69b stage (a static check covers the marker and rc-7 path); the rehearsal smokes 69b but does not run the report, so the TOL69 lines are first printed by 69b itself.

### 17.8 Readings added before any row (2026-12-01; reported only, decide nothing in plan 69)

The derivations batch (`derivations-batch` `c0bcb728`, docs only) and the law ledger registered predictions that plan 69's rows will also produce. They are fixed here, before the smoke rows run, so that none of them becomes a post-data reading. Each is read by a committed post-data script in the result's `post/` directory (the `busy.py` pattern), not by the harness, and each is reported beside its prediction.

| readout | stage, arms | prediction | source |
|---|---|---|---|
| proactive slots `pslot=`; repair debt max; reactive margin repairs per report | L (B and G) | `pslot=` 0 on every row; debt max < 0.5; margin ≥ 0.85 per report | `repair-debt-accounting.md` (the shipped debt emits floor(m·r) per ack cycle; m ≈ 0.41 at this cell) |
| the rate law's winning term (`[SPAN] rlaw=` shares) | A (B and Z) | window-mass term 0.65–0.85 of ticks at c2, 0.75–0.90 at c8 | VM batch 1 stage A read 0.74 and 0.83 (`docs/l1-raw/vmb1/sa/score.txt`) |
| the loss-burst variance σ² (if the field is printed) | A (B and Z) | 15–19 at c2, 18–23 at c8 | `rate-overprovision-fix.md` §9 |
| resends per hole and the decode share of closed holes | A (B and Z) | about 0.97 resends per hole at c2 Auto with about 85 % of holes closed by decode | `adr50-split-choice.md` |

If a field is not printed by these binaries, the line reads `UNREAD (no field)`; it is not a failure.

**Two more readings, added 2026-12-01 after 69a ended and before any 69b row (reported only):**
- **Our BBR alone, stage K (R4 against B, c2 and c8 Bulk 600 MB).** From the reviewed diagnosis `cc-defect-bbrrs-c2-goodput` (the ProbeBw window uses the jitter-floor m̂, so the link idles in some 10 s epochs, plus a 0.3–0.4 % sender shortfall on every row): c2 goodput R4/B median 0.989 (range 0.979–0.996); every epoch with link fill < 0.95 has m̂ ≤ 5.5 ms and B ≥ 98; c8 R4/B goodput inside ±1 % (the stored 0.994 is not resolved). c8 in-order delay R4/B above 1 (stored 1.45), from the slow leg's queue moving into quinn's send buffer (`cc-defect-bbrrs-c8-delay`).
- **Send-buffer evictions counted as loss (`rate-defect-loss-feed-local-drops`, ledger E06).** Per row and leg, `dgq<i>[full=]` and fed loss over the per-datagram truth. Prediction: on c8 B and R4 rows leg 0 reads `full` > 0 and fed/truth above 1.10; on G rows the gate bounds quinn's queue, so `full` = 0 and fed/truth 0.99–1.01. **Note added before any 69b row was read (2026-12-01, from stored rows only):** the post script `evict.py` (scratchpad post69b, tested before the data) reads `full` = 0 and fed/truth 0.995–1.002 on every stored c8 Bulk row of these binaries' kind (plan 68 stage K BK8/RK8, 6 of 6; 69a G1's c8 BASE rows, 12 of 12, the same binary as 69b's B). The eviction excess was only ever seen on VM batch 1's no-copy seat at Auto. So the eviction prediction above was scoped to the wrong cells and is expected to read FAIL on stage K's B rows; it stays as registered and is reported as such. Stage A (Auto, B/G/Z) is where the excess can show; it is read there too, reported only.

**Known candidate defects in the CAND tree, stated before data (fixed after plan 69, not in it):**
- **τ̂_o can read up to 6 % low.** The latency histogram's even buckets report below their real top (ledger K12: bucket 42 holds [2.10, 3.15) ms and reports 2.97). That lowers L and β slightly, so the gate errs closed. Any `hand_bind` reading carries this.
- **A burst ended by the gate is filed as `drained`** in the burst-end classes (`burst-bound.md`). Burst-end shares on G rows therefore over-count `drained` and need a `gate:` class; they are not read as a burst-law result.

## 18. Plan 69: result (2026-12-02, post-data)

**Ran** on the VM, each launch in a fresh run directory:
- **Rehearsals:** the first (10:28Z) ended ABORT-TESTS on two plan-67 harness checks (§17.7). The second (16:09–17:00Z) passed every stage's smoke and recorded the three seat binaries of §17.7.
- **69a:** 17:44–19:36Z. G1 ran 2 887 s and G2 2 914 s, against a budget of 10 791 s to `LD_HARD`.
- **69b:** 20:17–22:15Z. K ran 1 964 s, A 2 138 s, RT 535 s, L 760 s and P 766 s, against 14 391 s.
- **Seats:** every seat installed the rehearsal's binary, equal to its pin. That is BASE `dd0655d1…` (main `3906ac6f`), CAND `cae42aff…` (`gate-step2` `0522c480`) and, in 69b, BASE-P `3d4d1455…`. The tools tests ran on both sessions and passed.
- **Ledgers:** `docs/l1-raw/hoff69/` holds the launch logs, ledgers, scores, host re-scores, the per-row logs (`diag-ld.tgz` per stage) and its `README.md`. The post-data scripts and their outputs are in `post/`.

**Rows and witnesses.**
- There are 324 rows: G1 96, G2 96, K 36, A 36, RT 36, L 12, P 12. Every row is LIVE: no stop (`STOPS69 count=0` on every stage), no void, no DNF and no replaced slot.
- The controller witnesses of §17.1 hold on every row: the controller echo, `gate=on` only on G rows, the gate echo and the binary sha.
- `fs_over` is 0 on every G row.
- `hand_bind` on G rows: G1 median 0.65 (lowest row 0.64) at c2 and 0.78 (lowest 0.77) at c8; A 0.63–0.64 and 0.82–0.84.
- Stage A's B and Z rows all send repair.
- **Labels of record (§17.4):** the host re-score with `harness69` `1c225470` agrees exactly with the VM's own score: same verdicts, same p, same numbers on every stage. The only line that differs is the path printed in G1's and G2's RESOLUTION hint.
- **Independent review:** a review with its own parser and its own rank-minp (`post/guard.py`, `post/stage69b.py`) reproduces the scorer's numbers below. Its c8 coded-share reading differs slightly; the README explains it. The §17.8 first-table numbers come from this section's own script. The review's findings are post-hoc and labelled where used.

### 18.1 G1 (`bbr_rs` plus the gate against main): FAIL, p = 0.0009

As predicted (§17.3: P(PASS) ≤ 0.05). With other permutation seeds p is 0.0013–0.0016.

Five clauses sit at the permutation floor (p = 0.0001). G/B medians, n = 12 + 12:

| cell | clause | G / B | registered band |
|---|---|---|---|
| c1s | cpu_cli/GB | 1.034 (+3.4 %) | 1.00–1.10, inside |
| c2 | goodput | 0.9948 (−0.52 %) | 0.985–1.005, inside |
| c2 | cpu_cli/GB | 1.081 (+8.1 %, the predicted route) | 1.04–1.12, inside |
| c2 | cpu_srv/GB | 1.072 (+7.2 %) | 1.05–1.15, inside |
| c8 | cpu_cli/GB | 1.087 (+8.7 %) | 1.03–1.12, inside |

- **c2 goodput flags on its own.** All 12 G rows sit below all 12 B rows in their seed (rank sum 114 of 114). BASE's resolution on that clause is q95 |x| = 0.0033, so 0.52 % is well clear of it.
- **The FAIL is not CPU-only.** Review finding, post-hoc (`post/minp_family-g1.out`): rank-minp over the 14 non-CPU clauses alone reads p = 0.0007, carried by c2 goodput. Without that clause the other 13 read p = 0.975.
- So §17.5's proviso fails at its premise. That route to the owner was "a FAIL carried only by CPU clauses", read as a CPU-for-delay trade. The FAIL goes to the owner under §5 as written, with c2 goodput as a non-CPU failing clause.
- **c1s's bands are a secondary miss, on the better side.** c1s goodput reads 1.075 against 0.97–1.03, and c1s cpu_srv/GB 0.986 against 1.00–1.12. The proviso's "every goodput clause inside its band" also fails on c1s goodput.
  - The gate almost never closes at c1s (`hand_bind` median 0.0001 over 12 rows, from t = 2 s).
  - No `bbr_rs`-alone row exists at c1s, so whether the gain comes from `bbr_rs` is untested (the BBR-alone guard, §17.5).
- **`lag_E`:** no clause flags. The lowest p among them is 0.31.

**The trade, as measured** (G/B medians; the CPU columns of A and RT come from the review's `post/stage69b-*.out`, since the scorer prints no CPU ratio there):

| stage | cell | goodput | cpu_cli/GB | cpu_srv/GB | in-order delay mean |
|---|---|---|---|---|---|
| G1 (Bulk) | c1s | 1.075 | 1.034 | 0.986 | – |
| G1 | c1d | 1.011 | 1.035 | 1.006 | – |
| G1 | c2 | 0.995 | 1.081 | 1.072 | 0.127 (339 → 43 ms) |
| G1 | c8 | 1.081 | 1.087 | 0.841 | 0.027 (4.41 → 0.12 s) |
| K (Bulk) | c2 | 0.997 | 1.059 | 1.054 | 0.137 |
| K | c8 | 1.111 | 1.111 | 0.853 | 0.027 |
| A (Auto) | c2 | 1.175 | 0.689 | 0.781 | 0.173 |
| A | c8 | 1.208 | 0.718 | 0.714 | 0.079 |
| RT (Realtime ρ = 1) | c2 | **0.972** | 0.974 | 0.951 | 0.274 (117 → 32 ms) |

- On Bulk the gate buys most of the in-order delay for 6–11 % client CPU per GB. Stage K's in-session price against `bbr_rs` alone is G/R4 cpu_cli/GB 1.066 at c2 and 1.072 at c8.
- On Auto it also stops the repair that a standing queue made useless. Coded share is 0.032 and 0.037 of B's, so goodput rises and CPU per GB falls.
- At Realtime it costs 2.8 % goodput: G/B 0.972, rank-sum p < 0.0001 (review finding, post-hoc). §17.5's ±1.5 % goodput tolerance is written for G or Z against B, but the scorer prints it for Z/B only, so no line flags this. G/B 0.972 lies outside it.

### 18.2 G2 (both arms off against main): PASS, p = 0.0728

- As predicted (P(PASS) ≈ 0.9). With other permutation seeds p is 0.060–0.097, all above 0.05.
- The lowest clauses are c2 cpu_cli/GB +2.6 % (p 0.0045), c1s cpu_cli/GB +1.6 % (0.0105) and c2 cpu_srv/GB +2.8 % (0.048). No goodput, delay or `lag_E` clause comes near (non-CPU family p = 0.74).
- **The CPU family alone reads p = 0.026** (review finding, post-hoc, `post/minp_family-g2.out`). All 8 CPU medians of Z sit above B's, by +0.4 to +2.8 %. The registered test is the 22-clause one, so the label stands. But the arms-off build is not CPU-free under the guard's DIAG environment. §17.3 named this risk: `HoffCounters` run under `RWM_DIAG` (`io_owner.rs:447`).
- **At Realtime the arms-off build costs more CPU** (review finding, post-hoc). RT Z/B is cpu_cli/GB 1.080 (+8 %) and cpu_srv/GB 1.140 (+14 %), under DIAG, rank-sum p < 0.0001 on both.
  - The loop counters move with it (`post/iown-rt.out`): Z/B server polls 1.31, server drains 1.32, client polls 1.12, client ack batches 1.18. Datagram counts are equal (0.99–1.00).
  - Z also differs from B in the decisions read on that stage: in-order delay 0.863 and coded share 0.936, both rank-sum p 0.0002. Both are inside the tolerances.
  - With both arms off, CAND should take main's decisions (§17.7 item 3). Five of those seven `sim_cross_os` traces are Realtime, but all five run at ρ < 1. None is Realtime at ρ = 1, the RT stage's setting.

### 18.3 The §17.5 decision

- **The default-off merge is licensed.** G2 PASSes, and Z's A and RT rows are inside every registered tolerance against B's medians:

  | stage | cell | goodput Z/B | in-order delay Z/B | coded share Z/B |
  |---|---|---|---|---|
  | A | c2 | 1.002 | 1.008 | 0.993 |
  | A | c8 | 0.989 | 0.881 | 1.024 |
  | RT | c2 | 1.006 | 0.863 | 0.936 |

- **Done:** `gate-step2` merged into main as `e0cc044e` (2026-12-02), both arms default off, with a `binid: expected-change` line. The paper's §6.8 now reads "built default-off".
  - Before the merge, a Realtime trace-identity check ran: 28 of 28 runs matched main byte for byte, with diagnostics on and off (merge commit message).
  - On that check, the RT CPU cost of Z under `RWM_DIAG` is attributed to the diagnostic instruments.
  - This section's rows cannot separate the two Z/B decision differences on RT (in-order delay 0.863, coded share 0.936) from run-to-run spread. The identity check says the decisions are main's on the sim.
- **G1's FAIL goes to the owner** under §5, as above. It does not reopen F2 (§16); F1 stays the owner's call.

### 18.4 The predictions of §17.3 and §17.8, held or missed

**§17.3:**

| prediction | read | verdict |
|---|---|---|
| G2 PASS, P ≈ 0.9 | p = 0.0728 | held |
| G1 FAIL through c2 cpu_cli/GB (+4 to +12 %) | +8.1 %, p 0.0001 | held. c2 goodput also flags, unpredicted |
| G1 bands (§17.3 table) | 10 of 12 inside; c1s goodput 1.075 and c1s cpu_srv/GB 0.986 outside, both on the better side | 2 missed, better side |
| K: G/R4 cpu_cli/GB 1.04–1.10 at c2 and c8 | 1.066, 1.072 | held |
| K: R4/B within ±3 % | cpu_cli/GB 0.993 (c2), **1.037 (c8)**; cpu_srv/GB 0.996, 1.003 | c8 client CPU missed |
| A: G coded share ≤ 0.3 × B's | 0.032 (c2), 0.037 (c8) | held |
| RT: G/B in-order delay 0.12–0.20 | 0.274 | missed (less cut than on Bulk) |
| L: delay within ±20 % of B's | 0.967 | held |
| L witness: repairs per source within tolerance; B max on G ≤ 4 | 0.925 (diff 0.002 against 0.007); B max median 3, but one G row reads 5 and one reads 4 | repairs held. B max: the scorer prints `inside` on the median, while 1 of 6 rows exceeds the limit |
| P witness: `spare_bind` ≤ 0.05; coded share within tolerance | 0.017 (max 0.019); 0.989 | held |

- **L's gate is inert.** `hand_bind` is 0.000 on 6 of 6 G rows: at 36 datagrams per second the gate never closes. So L's G/B reads `bbr_rs` and the counters, not the gate's β < 1 handling.

**§17.8, "Our BBR alone, stage K"** (`post/epochfill-k.out`; R4/B medians, n = 6 + 6):

| prediction | read | verdict |
|---|---|---|
| c2 goodput 0.989 (0.979–0.996) | 0.998 (rank-sum p 0.09) | missed, better side |
| c8 goodput within ±1 % | 0.987 | missed, worse side |
| c8 in-order delay above 1 (stored 1.45) | 1.342; 6 of 6 R4 rows (6.1–6.7 s) above 6 of 6 B rows (4.2–5.2 s) | held |
| every ProbeBw epoch with fill < 0.95 has m̂ ≤ 5.5 ms and B ≥ 98 (c2, leg 0) | 0 of 36 epochs below 0.95 fill | unexercised. The script prints `HOLDS`; with no epoch in scope it tests nothing |

- The low-m̂ first epoch that the diagnosis blamed shows on 1 of 6 rows (s42 r1: m̂ 5.42 ms, fill 0.953, 0.46 s of deficit). That is also the lowest-goodput R4 row.
- At c8, 14 epochs fall below 0.95 fill, outside the witness's scope and printed beside it. Twelve are a row's last epoch, as the flow ends, and one is a Startup part. One is a first ProbeBw epoch with a low m̂: s42 r3 leg 0, m̂ 5.36 ms, fill 0.944.

**§17.8, send-buffer evictions** (`post/evict-k.out`, `post/evict-a.out`):
- **P1** (c8 B and R4 rows: leg 0 `full` > 0 and fed/truth > 1.10): **FAIL**, 0 of 12, as the note added before the read expected. On c8 Bulk no row fills quinn's send buffer: `full` = 0 and fed/truth 0.996–1.002.
- **P2** (G rows: `full` = 0, fed/truth 0.99–1.01): held on every stage-K G row and leg.
- **Stage A, reported only, no registered criterion.** `evict-a.out` prints `P1 … PASS` because it runs the stage-K test on stage A's rows, where P1 is not registered.
  - On main itself (B), c8 Auto leg 0 reads `full` 2 642–34 011 and fed/truth 1.20–3.22 (median 2.42) on 6 of 6 rows.
  - Z reads 1.39–3.76.
  - G reads `full` = 0 and 0.99–1.01 on every row and leg.
  - c2 reads 1.00 on every arm.
  - So the loss feed counts local send-buffer drops as loss on main's default at c8 Auto. The gate removes that.

**§17.8, first table** (`post/reads178.py`, written after a first look at the rows: the table named a committed script, and none existed when the rows were read):

| readout | stage, arms | prediction | read | verdict |
|---|---|---|---|---|
| `pslot=` (proactive slots, end of row) | L, B and G | 0 on every row | B: 0, 0, 0, 0, 1, 2; G: 0, 0, 0, 0, 1, 2. The steps come at 9–56 s, in steady state | **missed on 4 of 12 rows, both arms** |
| `[SPAN]` debt max | L | < 0.5 | B 0.24–0.50 (two rows print 0.50); G 0.25–0.36 | missed on 2 B rows, at the limit |
| margin per firing gap report | L | ≥ 0.85 | B 0.93–0.95, G 0.92–0.98 | held |
| resends per report; cod per source; rr p50 | L | 0.9–1.1; 0.019–0.028; 0.40–0.50 | 0.98–1.06; 0.022–0.028 (one G row 0.0282); 0.445–0.50 | held (cod per source: 11 of 12 rows) |
| window-mass share of the anchor winner (`rlaw=`, t ≥ 2 s) | A, B and Z | 0.65–0.85 (c2), 0.75–0.90 (c8) | c2 B 0.696, Z 0.727; c8 B 0.828, Z 0.806 (pooled; over all ticks 0.68, 0.71, 0.80, 0.78) | held |
| loss-burst σ² | A | 15–19 (c2), 18–23 (c8) | no field in these logs | `UNREAD (no field)` |
| resends per hole; decode share of closed holes | A, B and Z, c2 | about 0.97; about 85 % | B 0.959, 0.858; Z 0.959, 0.843 | held |

- **The `pslot` rule fires.** `repair-debt-accounting.md` §7.1 registered that any row with `pslot` > 0 refutes §1's "the floor zeroes every cycle at m̄ < 1/r". Four rows read 1–2 proactive slots, against about 2 160 sources each. That includes main's accounting (B on BASE-P), so it is not the gate's.
- So, by that rule, the accounting derivation is re-read before any engine change.
- The `[SPAN]` debt is sampled every 0.5 s. On the two G rows that emitted, it never printed above 0.30, so the debt most likely reached 1 between samples.
- A plausible reading, not checked: m̄ ≈ 0.41 is a mean, and the cycles in its tail with m·r ≥ 1 emit.

### 18.5 What it means for the BBR work

- **The c2 goodput loss of `bbr_rs` alone (1.2 % in plan 68's stored rows) is not reproduced on these binaries.** R4/B reads 0.998 at n = 6 + 6. The gap of 0.19 % is inside the twin spread (§17.5: 0.1–0.3 %).
  - The mechanism (`cc-defect-bbrrs-c2-goodput`, the jitter-floor m̂ in the first epoch) shows on 1 of 6 rows, at reduced size.
  - The stored rows predate the idle-sender fix, or n = 3 overstated the rate. These rows cannot tell which.
- **The BBR-alone guard's stated prediction is stage K's medians (§17.5):** c2 goodput 0.998, c8 goodput 0.987, c8 in-order delay 1.342, c8 cpu_cli/GB 1.037.
  - It is predicted to FAIL through c8 in-order delay, where every R4 row sits above every B row.
  - c8 client CPU is likely to flag too (R4/B 1.037, rank-sum p 0.04). G2's counters-only price at c8 is +1.3 % (Z/B), so about +2.4 % of that is `bbr_rs` itself.
  - The c2-goodput route is withdrawn.

## 19. gate-cpu: where the gate's CPU goes, and the fixes built (2026-12-02, post-data, reported only)

Roadmap `perf-handoff-gate-cpu`. Read from stored rows only (plan 69 stage K, `docs/l1-raw/hoff69/post/gatecpu.py`, output `gatecpu-k.out`), plus a host micro-bench and the sim. Branch `gate-cpu`; nothing here ran on the VM.

### 19.1 Attribution (stage K, G against R4, the same binary under `RWM_DIAG=1`)

At c2 (clean: equal run time) the gate costs +2.29 s/GB client (+6.6 %) and +2.30 s/GB server (+5.8 %). c8 is not clean (G's run is 5.6 s shorter, and the server's reorder work changes with delay) and is used only for counts.

| item | class | client c2 | server c2 |
|---|---|---|---|
| owner republish-timer wakes and their publishes (3 connection locks each) | LAW (the reopen; τ̂_o's samples) | ≤ +1.48 s/GB (the whole off-producer residual, 65 %): 49 k wakes/GB, ≈ 30 µs each. Extra owner polls 33.4 k for 29.5 k wakes | ≈ +2.30 s/GB (all of it: producer time 8 ms/row): 60 k wakes/GB, ≈ 38 µs each. The server's gate closes on 94 of 1 844 turns over the 12 G rows and stages 24 first sends |
| … of which idle wakes (fired, published nothing) | LAW, wasted (stale deadline, §12.3 F2) | 35 % of wakes, ≈ 0.5 s/GB at 30 µs | 65 % of wakes, ≈ 1.5 s/GB |
| producer gate work (Σ`busy_us`) | mixed, below | +0.81 s/GB (35 %) | ≈ 0 |
| · per turn: begin read (decision fields LAW, 14 more fields INSTRUMENT), window gauges, the end-of-turn read and gauges (INSTRUMENT) | | host bench 1.0 µs/turn with gauges, 0.3–0.37 µs without, × 130 k turns/GB ≈ 0.13 s/GB, of which ≈ 0.09 removable | |
| · per first send: decision read and `check` (LAW), `granted()` alloc and sort (LAW overhead), token spend (LAW), fs_over and spare_bind counts (INSTRUMENT) | | host bench 0.30–0.50 µs/send × 843 k/GB ≈ 0.25–0.42 s/GB; the alloc is 30–60 ns of it | |
| · unattributed (4.3 % more iterations: bursts end at a closed gate on 27 k of 78 k turns; in-vivo cache misses) | LAW consequence | ≈ 0.3 s/GB by difference | |
| `HoffCounters` adds per datagram and per packet, probe flight counters, owner drain gap | INSTRUMENT except staged, staged bytes, qwin, handed, dropped, discards and the two owner histograms (LAW) | 0 in G − R4 (both arms count under DIAG) | 0 |
| `RouteProbe` driver-thread witness (`drv_on`/`drv_off`) | INSTRUMENT (`RWM_RTOBS`) | 0 (every guard row runs `RWM_RTOBS=1`) | 0 |

- **The DIAG instruments** are in neither side of G − R4. Against main they were G2's Z/B +2.6 % client at c2 (plan 69). Plan 69c1 did not reproduce that on Bulk (G3 Z/B 1.006 / 1.004 at c2, 1.004 / 1.017 at c8). At Realtime c2 (stage D) the counters' price reads 1.040 client / 1.035 server (Z/B 1.025 / 0.985 with DIAG on, 0.985 / 0.951 off), all inside B-off's resolution (q95 0.047 / 0.104): consistent with "arms-off costs nothing, the DIAG counters about 4 %", not proof. Main has carried the counters under DIAG since `e0cc044e`, so a guard against today's main pays them on both sides.
- **The 68v sentence checked.** §16's arithmetic holds (idle wakes 0.64–0.93 s/GB at K2, 0.93–1.35 at K8), but E (4–7 s/GB) was cross-session against 68t's BASE and carries ≈ 1.5–2.2 s/GB of drift. Against the in-session price (2.29 s/GB at c2) the idle wakes are ≈ 22 % and all wakes ≤ 65 % (by subtraction, an upper bound). "Mostly the timer" stands for the client as an upper bound and for the server outright. The node's "a third is reading each path state twice per packet" is stale: placement's re-read went in `a47da148`, F3 (`52130278`) trimmed the remaining read, 68v saw no fall, and the host bench puts the lean read at 12 ns per view (35 ns full). The producer's third is per-turn and per-send work plus extra iterations, not the doubled read.

### 19.2 Built on `gate-cpu` (each red-first; release binary changes, `binid: expected-change`)

1. **(a) Gauges ride `RWM_DIAG`, the law rides the gate.** `HoffCounters::new(on, gauge)`: the kinds, quinn's flight counters, ack counts, timer-wake counts and drain gap count only under `RWM_DIAG`. The gate's turn top reads the decision's fields only and keeps no window state when the gauges are off, the end-of-turn read is skipped, and the probe counts the driver witness only under `RWM_RTOBS` or `RWM_DIAG`. Grouped by writer with 128-byte pads, so the producer's per-datagram `staged` add no longer shares a line with the driver's `qsent` (host bench: the two adds cost 58–78 ns with a writer on the line, 19–21 ns apart).
2. **(c)** Placement asks `is_granted(id)` per candidate instead of building `granted()` per send; the dead `open_live` is removed. The doubled read itself was already gone (above).
3. **(b) F1** behind `RWM_HOFF_TIMER_WANTED` (paper §6.8 "Variant F1", written first): the owner arms only while the producer's last look of its turn wants the timer, with one `IoCmd::Nudge` on the edge. As first built the look tested B ≥ β; §19.5 changes it to B + n ≥ β after review. Arming on a refusal (§12.3's draft) is refuted by the red-first model, under its assumption of no inbound traffic between sources: at β < 1 it refuses every next source and cuts its repair (`f1_keeps_repair_at_beta_below_one_with_no_inbound_traffic`). `[HOFF]` adds `timer_wanted=1 owner_nudges=` when armed.

**Identity (sim, scratch harness, seed 42, 6 scenarios: Bulk 1 and 2 paths with a slow leg, Auto, Auto paced, Realtime ρ = 1 and ρ < 1):** with F1 off, main `a3cd3044` and `gate-cpu` give byte-identical net traces on 24 of 24 runs (gate off and on, `RWM_DIAG` on and off), and DIAG on equals DIAG off on the branch. The gate closes in these runs (`hand_bind` up to 0.81). F1 changes the traces, as a law change must. Its witness: client owner timer wakes 1 451 → 565 (Bulk 1 path), 2 712 → 1 646 (slow leg), 1 100 → 562 (Auto), 1 675 → 1 326 (Realtime ρ = 1), 593 → 581 (Realtime ρ < 1), and 3 420 → 0 on paced Auto, where the gate never closes; τ̂_o reads its 1 ms floor where no closed-gate sample exists. Completion time over seeds 1–8: Bulk, Auto and the slow leg within ±5 % per seed; Realtime ρ = 1 at 2 paths is heavy-tailed on both arms (median 1.60 s gate, 1.49 s F1; worst 4.69 and 4.15 s).

### 19.3 Predicted saving per item (c2 Bulk; per GB of 35 s client, 40 s server)

| item | under the guard (`RWM_DIAG=1`) | production (DIAG off) |
|---|---|---|
| (a) gauges behind DIAG | 0 | ≈ 0.1–0.2 s/GB client (0.3–0.6 %) |
| (a) writer-grouped layout | ≈ 0.01–0.06 s/GB client (re-benched in §19.4) | the same |
| (c) `is_granted` | 0.025–0.05 s/GB (≈ 0.1 %) | the same |
| (b) F1 | server: nearly all server wakes (its gate closes on about 5 % of its few turns), ≈ 2.2–2.3 s/GB, so c2 cpu_srv G/R4 1.058 → ≈ 1.00–1.01, and server `owner_timer_wakes` from 60 k/GB to under 3 k/GB; client: c2 Bulk `owner_timer_wakes` stays within 35–55 k/GB (today 49 k; the sim's single-path Bulk fell 61 %, so a fall below 35 k/GB refutes "the last look is nearly always closed"), saving ≤ 0.05 s/GB if it holds and up to ≈ 30 µs per removed wake if it does not; at c1s, where the gate almost never closes, client and server wakes both go (G1 c1s cpu_cli 1.034 → ≈ 1.00–1.01) | the same |

- **The client's Bulk cost is not fixed by these.** Predicted c2 cpu_cli G/R4 1.066 → ≈ 1.06. What remains is the timer's productive wakes on a closed gate (the reopen itself) and the idle third. The next candidates are F2 (deadline from the last publish, ≈ 0.5 s/GB, moves τ̂_o's timing) and a timer publish that takes one connection lock instead of three (space and MTU at the activity cadence). Both touch law inputs and need the paper first.
- **To measure:** (b) with `owner_timer_wakes`, `owner_nudges` and the per-path `tau_o=…(floor|meas)` tag (`tau_floor_bind` counts τ̂_p's floor only; a τ̂_o floor share is owed), plus off-Bulk refusals, `spare_bind` and coded share, with a Realtime ρ = 1 stage: in the sim that cell is heavy-tailed on both arms and moved most (seed 42: 1.34 → 2.05 s). (a) is visible only in a DIAG-off CPU pair, so a guard under `RWM_DIAG=1` cannot see it. The bench figures are upper bounds (its writer thread spins). Owed: `RWM_HOFF_TIMER_WANTED` (and §19.4's `RWM_HOFF_TIMER_FOLLOW`) on the battery's `env -u` scrub list. The τ̂_o floor share and the unarmed-refusal count are built in §19.4.

### 19.4 Round 2 (2026-12-02): the single-lock publish, F2, two bind gauges

**The single-lock publish: not built.**
- **It cannot be a zero-behaviour refactor on this quinn.** quinn 0.11.9's `Connection::datagram_send_buffer_space`, `stats` and `max_datagram_size` each take the connection's state lock (`connection.rs:480–536`), and no public call returns more than one of them. One lock for all three needs a patched quinn, which is a dependency decision for the owner and an ADR. The forms that stay inside the API read `space` or the MTU less often. That moves when a law input is read (`space` decides quinn's discards in B), so it is paper-first.
- **Its ceiling is small.** In plan 69 stage K (`[IOWN]`, client path 0, medians), G adds 60.6 k quinn calls per row over R4. CPU inside quinn calls (`q_wall_us` − `q_asleep_us`) is 0.917 s against 0.800 s, so +0.118 s per row = 0.20 s/GB. That is 8.6 % of the gate's client cost, and it covers every added call, not only the two locks a merge would save. A single lock saves at most about two thirds of that: ≤ 0.13 s/GB, 0.4 % of client CPU. The added sleep inside quinn calls (+0.30 s per row) is wall time waiting on the driver's lock, not CPU. On the server G reads fewer quinn-call µs than R4.
- **The identity harness is committed anyway,** as the sim test `sim_gate_identity`, in CI's sim list. For the gate alone, F1 and F2 on 4 scenarios, it asserts that the net trace is byte-identical with `RWM_DIAG` on and off. The cross-tree check (main against the branch, which no in-tree test can hold) stays a scratch harness. It reads 24 of 24 traces identical with the arms off (gate off and on, DIAG on and off; main `a3cd3044` against this branch's round-2 head). `sim_cross_os`: 7 of 7 traces identical to main.

**F2 (paper §6.8 "Variant F2", written first).** Behind `RWM_HOFF_TIMER_FOLLOW`, default off and in the `[GATES]` echo and `RWM_FORWARD`. A full publish drops the armed timer, the rule re-arms it from that publish, and τ̂_o's sample is timed from the last full publish.
- Red-first virtual-time tests: `f2_removes_idle_wakes_and_keeps_the_staleness_bound` and `f2_rearms_on_a_full_publish_and_times_from_it` failed against a stub. `f2_is_todays_timer_without_inbound_traffic` (identity in silence) holds on both.
- **Sim** (seed 42, `owner_timer_idle` wakes, gate → F2): 4 → 0, 4 → 0, 15 → 0, 2 → 0, 11 → 0 and 5 → 0. The sim's timer is never late (τ̂_o 1.05 ms), so idle wakes are rare there. In vivo the timer fires about 2 ms late (τ̂_o 2.97 ms), and §19.1 reads 35 % of client wakes idle. Total wakes are unchanged in the sim except Realtime ρ = 1 at 2 paths, which ran longer.
- **Seeds 1–12, completion time (DIAG off):**
  - Bulk 1 path, Bulk with the slow leg and Auto: F2 equals the gate alone per seed (ratio 1.00 on 35 of 36, 0.97 and 0.99 on the others).
  - Realtime ρ = 1 at 2 paths: per-seed F2/gate ratios run 0.74–2.17. Median 1.64 s against 1.71 s, max 6.07 s against 4.69 s.
  - That cell is chaotic on every arm (F1: median 1.48 s, max 4.15 s), so F2's effect there is not separable at n = 12. The off-Bulk guard needs it as a stage.

**Gauges** (on the `[HOFF]` gate row, `RWM_DIAG`):
- `tau_o_floor_bind` (every gate row) is the share of turns whose τ̂_o sits at its 1 ms floor, or has no sample. It is τ̂_o's clamp bind gauge; `tau_floor_bind` stays τ̂_p's.
- `unarmed_ref` (F1 only) counts turns that **begin** refused although the last look had left the owner's timer unarmed: β fell, or another producer staged, between looks.
  - Refusals mid-turn, after the turn's own staging, are excluded: the turn's look arms the timer as today's owner would.
  - A first version counted them and read 638 on the 1-path Bulk sim, almost all of them that benign case.
  - Sim (seed 42, F1): `unarmed_ref` / `owner_nudges` = 319 / 320 (Bulk 1 path), 425 / 637 (slow leg), 316 / 317 (Auto), 430 / 436 (Realtime ρ = 1), 287 / 287 (Realtime ρ < 1), 0 / 0 (paced Auto).
  - **Finding:** under F1 almost every closure begins a turn with the timer unarmed. The end-of-turn look is not the producer's last staging (loop-top inputs, the resend phase and the wake handlers stage after it), so F1 arms one turn body late. That delay is inside L (ℓ̂_p), and completion time is unchanged in the sim (seeds 1–12, Bulk and Auto, within ±5 % per seed). But the earlier sentence "no turn that ended open can begin closed unless another producer staged" was wrong, and the paper is corrected. A nudge sent at the refusing decision itself (a `try_send` at the turn top) would remove the delay; it is not built.
  - Sim `tau_o_floor_bind`: 0.01–0.07 on the gate alone; 0.12–0.47 under F1, and 1.00 on paced Auto, where the gate never closes and τ̂_o holds its floor, as the paper says.

**Host bench** (`gate_cpu_host_bench`, Docker on this host; two runs; the writer thread spins, so these are upper bounds):

| item | run 1 | run 2 |
|---|---|---|
| turn, 2 paths, gauges on | 886 ns | 1 349 ns |
| turn, 2 paths, gauges off | 318 ns | 354 ns |
| send, `check` + `granted()` | 359 ns | 347 ns |
| send, `check` + `is_granted` | 306 ns | 311 ns |
| producer adds, writer on the same line | 31 ns | 90 ns |
| producer adds, writer 128 B away | 19.5 ns | 19.5 ns |

**Predicted c2 Bulk client cpu/GB, G/R4 (stage K 1.066 = +2.29 s/GB on 34.51), stack (a)+(c)+F1+F2:**

| item | s/GB saved under `RWM_DIAG=1` | basis |
|---|---|---|
| (a) gauges behind DIAG | 0 | DIAG on in every guard row |
| (a) writer-grouped layout | 0.01–0.06 | 12–70 ns per datagram's two adds (bench, same line against apart) × 873 k datagrams/GB |
| (c) `is_granted` | 0.03–0.05 | 36–53 ns × 843 k/GB |
| F1 | 0–0.05 | the last look is nearly always closed at c2 Bulk (27 k of 78 k bursts end drained, `hand_bind` 0.63) |
| F2 | 0.17–0.5 | 17 k idle wakes/GB × 10–30 µs (an idle wake skips the publish, so it costs less than the 30 µs average) |
| single lock (not built) | ≤ 0.13 | ceiling above |

- **Predicted stack (DIAG on): G/R4 ≈ 1.047–1.060,** central 1.054 (savings 0.21–0.66 s/GB).
- **DIAG off (production):** add (a)'s 0.1–0.2 s/GB, giving ≈ 1.041–1.057.
- **Server:** c2 cpu_srv G/R4 1.058 → ≈ 1.00–1.01, from F1.
- **What remains, about +5 %:** the productive timer wakes of a closed gate (the reopen itself, ≈ 32 k/GB at ≈ 30 µs ≈ 1 s/GB) and the producer's decision work. Removing the productive wakes would need the producer to reopen without the owner. Example: the producer reads quinn's `tx` itself, which is not reachable outside the owner (rule 2), so the owner rule would have to change. That is a design question, not a CPU fix.

**Falsifiers (registered before any row):**
- **F2:** client `owner_timer_idle` = 0 on every F2 row (the mechanism; any non-zero means it does not execute). c2 Bulk client `owner_timer_wakes` falls to 28–36 k/GB (from 49 k). If wakes fall into that band but client cpu/GB falls by less than 0.15 s/GB, an idle wake was cheaper than 10 µs and F2's saving is below its range.
- **F1:** as §19.3. Client wakes stay in 35–55 k/GB without F2, and in 20–36 k/GB with F2. `unarmed_ref` is reported beside refusals.

### 19.5 F1 second review (2026-12-02): the look forecasts the next turn

The review ported `owner_model` to several first sends per turn (`scratchpad/review2/f1_model.py`; in-tree as `burst_model`).
- **B1, decisions not identical with bursts.** The owner's publish at a drain reads `tx` short by the batch it just handed. On an open path F1 arms nothing to correct it, so the residue plus the next burst crosses β mid-turn. That gives a refusal and a one-turn spare latch where today's owner has none. With no inbound traffic at β ≈ 53.8: burst 20 identical, burst 30 gives 250 refusals and −10 % repair, burst 45 gives −33 % repair.
  - **Fix (paper first):** the look wants the timer iff B + n ≥ β, with n the turn's own staging as the forecast of the next turn. Its provenance is the last completed turn, as in the predicate.
  - In `burst_model` it takes today's decisions at bursts of 1, 20, 30 and 45 (gaps of 5 and 20 ms) and at β < 1, with wakes never above today's. The first look still loses repair at burst 30, which the test asserts as the review's case.
  - Limit: a turn that stages more than the last, or β falling between looks, can still be refused on a stale view (`unarmed_ref`).
- **B2, τ̂_o after a nudge.** A nudge-only pass did not set `dirty`, so the rule armed at an old `last_full + VIEW_REFRESH`. That fired at once and recorded a near-zero wait. On a rarely-wanting path τ̂_o's p99 is the largest of a few samples, so one such sample matters. Fix: a nudge counts as activity, so a view at least 1 ms old is published first and the timer arms from that publish (pinned in `f1_is_wired_behind_its_arm`).
- **B3, where F1 saves.** At β < 1 every look wants the timer, so the client wakes once per datagram as today (999 of 1 000 in the model). §12.3's client predictions for LR and BU are superseded. Restated: F1 removes the wakes of paths where B + n stays below β. That is the server's window sender, whose gate closes on about 5 % of its turns, and client paths with headroom and small bursts (c1s, paced Auto). At c2 Bulk, where 27 k of 78 k bursts end at a closed gate, F1 saves at most 0.05 s/GB as §19.3 said. The forecast arms more often than the first look, so that bound holds.
- **Earlier F1 numbers.** The F1 sim wake counts in §19.2 and §19.4 were taken with the first look (B ≥ β). The forecast arms at least as often, so they are upper bounds on F1's saving; not rerun.
- **B4:** the cross-tree identity harness is committed as `tests/sim_gate_tracedump.rs`, a tool that is a no-op unless `GCID_OUT` or `GCID_SEEDS` is set, beside the CI test `sim_gate_identity`.
- **Status:** F1 is a candidate for a default-off merge with these fixes and its off-Bulk guard. It is not a default candidate: its decisions equal today's only while the forecast holds.

