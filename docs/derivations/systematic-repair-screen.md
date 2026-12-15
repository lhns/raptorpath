# Systematic repair (ADR-0056 arm) against today's default: host sim screen

**Status:** screen done, 2026-12-09, on main `7f335704`. Owner, 2026-12-09: "delete the bad modes only and test
systematic repair". This is the test, run so the owner can decide keep or delete. Verdict: **main + flag is WORSE than
the default at every cell and every preset (9 of 9, 10 of 10 seeds each, p = 0.002). No VM registration.**

**Where the harness lives.** This write-up landed with the untangle stack (D1), which deleted the generation stack after
this screen. The harness (`raptorpath/tests/sim_systematic_screen.rs` and its `SIM_SYSTEMATIC` seam) needs the deleted
code, so it stays on branch `systematic-test` (`a063e182`); the arm itself is at tag `archive/generation-seat`
(ADR-0087).

Inputs: Fable's verdict on the generation stack (section 1), ADR-0056, ADR-0073, ADR-0086, status §3.2, ledger F05, R09,
K08, the U-at-δ method (paper §9.1, `tools/l1/uscore.py` from branch `uscore`).

## 1. What the arm is on main `7f335704`

- **Flag.** `--window-systematic-repair` (`main.rs:194`), on both ends. It needs retention: without `window_reliable`
  the config bails (`config.rs`, the object-mode retention check), so it runs at ρ = 1 only. It implies out-of-order
  object delivery, and the tunnel refuses it (`reject_tunnel_object_modes`). It is a perf/native-object mode: the
  shipped tunnel cannot run it.
- **Env.** None is needed. G = 384 (`RWM_GEN`), the M* pipeline (`RWM_GEN_PIPE`, on with the unified decoder),
  `RWM_MSTAR_ANCHOR` on, `RWM_GEN_R` unset. The VM wrapper `tools/l1/perf_rwm_c.sh` has a route:
  `RWM_GEN=0` drops `--window-generation-coding` and leaves the binary's G = 384, and
  `RWM_EXTRA=--window-systematic-repair` adds the flag.
- **Controller.** `bbr_rs` (`RWM_QUIC_CC` unset, ADR-0086), **without the hand-off gate**:
  `hoff_gate_on: gates.hoff_gate && !generation` (`sender_policy.rs:858`). Witnessed in every S row: `[HOFF] gate=off`
  while `[GATES]` echoes `RWM_HOFF_GATE=1`, `[QCC]` lines present, `[FSCC] quic_cc=-`. ADR-0086 records that `bbr_rs`
  without the gate over-reads loss at Realtime.
- **Repair floor.** `r = max(r_law, r_gen)`, `r_gen = RWM_GEN_R or 0.15` on the systematic wire
  (`sender_policy.rs:361-364`, `emit_source.rs:743-744`). It is a constant prior with no derivation (ledger R09). The arm's
  coded share reads 0.14 to 0.20 at c2 and c8 at every preset, against 0.006 to 0.012 for the default at Bulk and Auto.
- **M\*.** `clamp(ceil(rate_max·2·RTprop/G) + 1, 2, 32)`, cap `min(M*·G, store_max)` (ledger F05). No derivation, no
  bind gauge. At c2 it reads RTprop from a standing queue (`[GPIPE] M* 7→8 (rtprop=127.0ms)` on a 10 ms path).
- **The dial barely acts on it.** At c1 and c2 the S rows at Bulk and Auto have the same medians (c2: 82.23 Mbit/s,
  178.82 ms at both). The seed-301 traces differ only in the δ echo of `[LATE]`, `[ETA]` and a few `[DIAG]` ticks. The
  0.15 floor binds over `r_law` at both points. At c8 the traces differ, but the medians stay within 0.3 %.

**Can it run fairly?** It can run without a code change. But it is not "the default plus one change". Main + flag
differs from the default in three ways at once: the wire (systematic source plus generation repair, no per-seq ARQ),
the controller pairing (gate off), and the repair rate (the 0.15 floor). No env setting gives the arm the gate. A test
of the wire *with* the gate would need a code change (let a generation sender take the gate), which the brief rules
out. So the screen runs four arms from one test binary:

| arm | what | role |
|---|---|---|
| D | main default (bbr_rs + gate) | BASE: the owner's question |
| S | main + flag (both ends) | CAND |
| D0 | main default with `RWM_HOFF_GATE=0` | the arm's controller pairing on the plain window: S/D0 is the wire plus the floor, D0/D is the missing gate |
| S03 | S with `RWM_GEN_R=0.03` | sensitivity, reported only: the July "GPB stack" repair setting (goal-gate at `ac1aed1`, "Bulk gen-sys parity"); shows how much of the loss is the underived floor |

`RWM_GEN_R` is read on the generation seat only. The identity rows (c2 Bulk D with `RWM_GEN_R=0.03`, seeds 301 to 303)
are byte-identical to D apart from the `[GATES]` echo and the host-time fields (`wall_s`, `qcns`).

## 2. The screen

- **Harness.** `raptorpath/tests/sim_systematic_screen.rs` (no-op unless `SYST_SIM=1`). The one seam is test-only:
  `SIM_SYSTEMATIC=1` sets `window_systematic_repair` at both ends in `tests/sim_support` (the in-process form of the
  CLI flag). The release binary is untouched. It was built once in Docker (`rust:1-slim-bookworm`, fresh target
  volume, deleted after the build), and every arm ran from that one test binary.
- **Cells.** All ρ = 1 (`window_reliable` on both ends), unpaced (saturated):
  - c1: 1 Gbit/s, 1 ms, loss 0.1 % in runs of 2 (`scenario_params` c1, GE 0.05/50);
  - c2: 100 Mbit/s, 5 ± 3 ms, loss 2.53 % in runs of 2 (GE 1.3/50; the cell of `sim_rt098.rs`);
  - c8: leg 0 the c2 class (100 Mbit/s, 2 + U[0, 6) ms, 2.53 % in runs of 6.3) plus leg 1 the c3 class (20 Mbit/s,
    15 + U[0, 10) ms, 4.76 % in runs of 3.5), the cell of `sim_full_store.rs`.
- **Sizes.** The off-Bulk guard's stage sizes: 600 MB at Bulk and Auto, 100 MB at Realtime. c1 scales them ×4
  (2 400 / 400 MB, `SYST_MB_<HINT>`) so its rows last about 21 s, not 5 s.
- **Seeds.** 301 to 310: 10 groups per (cell, preset, arm); 360 rows in all, no DNF, no child failure.
- **Score.** `uscore.score()` at the preset's δ (Bulk 0.005, Auto 0.5, Realtime 50), group = seed. g is the object's
  goodput (bytes over client time). d is the mean in-order delay of the data sender's `[DIAG]` ticks
  (`threadp1_parse.inorder_delay_stats`, the off-Bulk family's statistic). The class is taken from the signed-rank
  signs at the band ends and at δ, with rails g ≥ 0.95, d ≤ 1.25.
- **Decision rule, fixed before the data:** the arm is competitive at a preset only on DOMINATES, or on TRADE
  reads=wins, with rails ok. WINS-PARTIAL or a broken rail is reported as borderline, not counted.
- **The delay reading is valid for the arm.** The arm has no per-seq ARQ and delivers out of order, so the third
  `cum=` field was checked on all 120 c2/c8 S and D rows. It is monotone, never above the source count, and at the
  last tick reads 0.977 to 1.0 of the source on S (0.995 to 1.0 on D).
- **Fidelity limits.** The sim steps in 1 ms, GE loss is per datagram, there is no reorder within a leg, and both ends
  share one process (`sim_full_store.rs` header). A 1 Gbit/s link with a 1 ms one-way delay is close to the clock's
  grain, so the c1 numbers are the least representative.

## 3. Results: S (main + flag) against D (main default)

Medians over 10 seeds. g in Mbit/s, d = mean in-order delay in ms.

| cell | preset (δ) | D g / d | S g / d | S/D g | S/D d | ΔU | δ\* | class | rails |
|---|---|---|---|---|---|---|---|---|---|
| c1 | Bulk (0.005) | 880.96 / 5.19 | 856.36 / 11.50 | 0.972 | 2.22 | −0.033 | none | WORSE | BROKEN delay |
| c1 | Auto (0.5) | 902.28 / 4.47 | 856.34 / 11.48 | 0.949 | 2.57 | −0.524 | none | WORSE | BROKEN goodput + delay |
| c1 | Realtime (50) | 809.31 / 4.48 | 820.20 / 5.89 | 1.014 | 1.31 | −13.5 | 0.045 | WORSE | BROKEN delay |
| c2 | Bulk (0.005) | 92.52 / 55.21 | 82.23 / 178.82 | 0.889 | 3.24 | −0.124 | none | WORSE | BROKEN goodput + delay |
| c2 | Auto (0.5) | 92.49 / 54.10 | 82.23 / 178.82 | 0.889 | 3.31 | −0.718 | none | WORSE | BROKEN goodput + delay |
| c2 | Realtime (50) | 75.36 / 32.54 | 77.68 / 51.15 | 1.031 | 1.57 | −22.8 | 0.066 | WORSE | BROKEN delay |
| c8 | Bulk (0.005) | 111.52 / 163.00 | 52.43 / 222.03 | 0.470 | 1.36 | −0.757 | none | WORSE | BROKEN goodput + delay |
| c8 | Auto (0.5) | 111.51 / 148.33 | 52.31 / 219.49 | 0.469 | 1.48 | −0.948 | none | WORSE | BROKEN goodput + delay |
| c8 | Realtime (50) | 69.34 / 24.86 | 63.08 / 171.74 | 0.910 | 6.91 | −95.0 | none | WORSE | BROKEN goodput + delay |

Every row has 10 groups, p = 0.002 at both band ends and at δ. The only goodput gains (Realtime at c1 and c2, +1.4 % and
+3.1 %) come with +31 % and +57 % delay. They break even at δ\* = 0.045 and 0.066, three orders below the Realtime
price. At c2 the Realtime gain is the gate's goodput cost (ADR-0086, −3.4 %), which the arm does not pay. D0, the same
plain window without the gate, gets +17 % (87.84 Mbit/s).

**Against July.** ADR-0056 measured single c2 at 0.92× and later 0.97 to 1.0× plain + quinn BBR, and C8 at 1.25 to 1.5×
the plain window of that day, on 25 MB objects. Today, on 600 MB rows, the arm reads 0.89× the default at c2 and
**0.47× at c8**. The c8 rows stall: the sender sits at `paused=100%`, `good=0.0Mbit` with the window full (`win=1152/768`)
and M\* at 2 to 3 for seconds at a time. The plain window has overtaken the arm on the cell where it once won.

## 4. Attribution (reported, not scored for the verdict)

| cell | preset | D0 g / d | S/D0 | D0/D | S03 g / d | S03/D |
|---|---|---|---|---|---|---|
| c1 | Bulk | 881.08 / 5.10 | WORSE (BROKEN delay) | WINS-PARTIAL (ok) | 912.79 / 9.66 | DOMINATES (BROKEN delay) |
| c1 | Auto | 902.04 / 4.47 | WORSE (BROKEN goodput + delay) | SAME (ok) | 912.94 / 9.66 | WORSE (BROKEN delay) |
| c1 | Realtime | 811.98 / 4.46 | WORSE (BROKEN delay) | SAME (ok) | 827.51 / 5.71 | WORSE (BROKEN delay) |
| c2 | Bulk | 92.43 / 1106.29 | WORSE (BROKEN goodput) | LOSES-PARTIAL (BROKEN delay) | 84.68 / 80.10 | WORSE (BROKEN goodput + delay) |
| c2 | Auto | 86.07 / 211.18 | TRADE at 0.205, wins (ok) | WORSE (BROKEN goodput + delay) | 84.71 / 80.28 | WORSE (BROKEN goodput + delay) |
| c2 | Realtime | 87.84 / 101.80 | DOMINATES (BROKEN goodput) | WORSE (BROKEN delay) | 73.63 / 56.10 | WORSE (BROKEN delay) |
| c8 | Bulk | 102.42 / 5140.69 | WORSE (BROKEN goodput) | WORSE (BROKEN goodput + delay) | 56.92 / 216.36 | WORSE (BROKEN goodput + delay) |
| c8 | Auto | 96.88 / 2250.50 | TRADE at 0.262, wins (BROKEN goodput) | WORSE (BROKEN goodput + delay) | 57.66 / 203.42 | WORSE (BROKEN goodput + delay) |
| c8 | Realtime | 85.55 / 870.77 | DOMINATES (BROKEN goodput) | WORSE (BROKEN delay) | 57.25 / 174.71 | WORSE (BROKEN goodput + delay) |

- **The gate is most of the default's delay.** Without the gate, the plain window's in-order delay reaches 0.2 to 5.1 s
  at c2 and c8 (D0/D is WORSE or LOSES-PARTIAL at every c2 and c8 point; at c1 the gate makes no difference). Against
  that machine the arm is better on delay at c2 and c8 (S/D0 wins on U at Auto and Realtime), but it still loses 4.5
  to 49 % of goodput there. At c1 it loses to D0 as it loses to D. So the arm's wire is not better than the shipped
  machine. It is better only than the machine ADR-0086 replaced.
- **The floor costs goodput but does not explain c8.** At `RWM_GEN_R=0.03` the arm's coded share falls to 0.03 to
  0.13. Single-path delay improves (c2 179 → 80 ms) and so does goodput (c2 0.92×). At c8 it stays at 0.51×. S03 is
  WORSE in 8 of 9 cells. At c1 Bulk it DOMINATES on U (goodput 1.036×) but breaks the delay rail (1.86×). Bulk's price
  makes a 1.86× delay cost almost free in U. That point is borderline under the fixed rule, at the sim's least
  faithful cell, on a setting that is not main + flag. It does not meet the bar for VM time.

## 5. Verdict

- **Main + flag: WORSE at all 9 (cell, preset) points**, 10/10 groups each, rails broken at every point. It is not
  competitive anywhere, so no VM registration is written (step 3 of the brief).
- What a keep would need is not a flag flip. The arm would need the gate on a generation sender (a code change), a
  derived repair rate in place of the 0.15 floor (R09), a derived pipeline depth (F05), and a fix for the c8 stall.
  That is a new design, not a re-test of ADR-0056's arm.
- For the owner's decision: this is delete evidence for `--window-systematic-repair` and its switches. Fable's
  re-ask clause stands as written: systematic wire only, re-registered against the current default, if the window
  machine misses a heterogeneous multipath target that block-aligned repair could meet. On today's c8 the arm reaches
  0.47× the default.

## 6. Reproduce

- Build and run: `docs/derivations/systematic-repair-screen/run.sh` inside `rust:1-slim-bookworm` with `/src` the tree,
  `CARGO_TARGET_DIR=/target`, `RUSTFLAGS="--cfg tokio_unstable"`. Then
  `CELLS="c2-bulk-D c2-bulk-S ..." SEEDS=301,...,310 PAR=<n>`. For c1 add
  `SYST_MB_BULK=2400 SYST_MB_AUTO=2400 SYST_MB_REALTIME=400`; for S03 add `RWM_GEN_R=0.03`.
- Score: `python -I docs/derivations/systematic-repair-screen/score.py tools/l1 <main> <r03>@S=S03 <c1> <r03c1>@S=S03`,
  with `uscore.py` from branch `uscore` in `tools/l1`. The output of this run is `systematic-repair-screen/score.out`.
  The row logs (213 MB) are not committed.
