# VM measurement plan: the repair knee and the Auto delay direction on the real network (DRAFT for review)

**Status:** draft, 2026-12-08. Reported readings only: no law change, no default change, no label decides a merge.
One session, ≤ 2 h. Basis: `full-term-research.md` §11–§15 (the sim knee, the hole-wait model, the derived rate)
and §13's Auto finding (direction only in the sim, because the sim's delay witness D0 failed on this cell family).

## 1. Questions

1. **Q1 (the knee).** On the real c2 link, does the in-order delay fall with the realised repair r as the hole-wait
   model predicts? In particular: where is the knee, and is the plateau above it flat, so the shipped rate (about
   0.19 at Realtime) sits about twice past it?
2. **Q2 (the Auto direction).** At the Auto price, saturated, does keeping repair near the knee buy the in-order delay
   the sim shows (47 → 31–32 ms) for about 5 % of goodput?

## 2. Seat and builds

- **One seat, T:** branch `fixa-delay-check` (merged with brake-dial-frozen: commit `c2191e49`, which is brake-dial-frozen (main `7258b32d`) plus a one-line test fix), built release with
  `--features test-seams` (**required**: the three research seams are compiled out without it, a capped row would
  then run uncapped, and the harness refuses the build: the seat strings `RWM_TEST_R_CAP`, `RWM_TEST_TURN`,
  `RWM_TEST_NO_BRAKE` and `kc=` must be in the binary, the rehearsal's capped smoke rows must honour their caps, and a
  row without `kc=` / `kb=` is VOID-SEAT). The reference build (`cargo build --release -p raptorpath --features test-seams` on `rust:1-slim-bookworm`) has sha256 `b3bdda8bdeaf59b0e4d7561a1ffd2252e2ad9a91633d585c8e1e696228a5c92e`; it is a reference only. The binary's sha is recorded at the rehearsal (`BINSHA.txt`; `PIN_SHA`
  stays empty in the tracked tree) and a launch compares the sha it is given with that file. That is `brake-dial` plus three research seams (`RWM_TEST_TURN`, `RWM_TEST_NO_BRAKE`,
  `RWM_TEST_R_CAP`) and the per-kind bytes gauge (`[HOFF] kc= kb=`). It is a measurement binary, never a candidate.
- Only `RWM_TEST_R_CAP` and `RWM_EMIT_BATCH=0` are used. No main seat is needed: every comparison is within T
  (cap against no cap; one-symbol turns against 64).

## 3. Stages (c2-100, ρ = 1 via `--window-reliable`, netem seeds drawn per group, randomised order within a group)

Each stage has six groups; a group's arms share its netem seed (paired) and run in a randomised order, each arm on a
fresh copy of T in its own slot. The seeds and orders are pure functions of the two registered constants
(`DRAW_SEED` 20261210, `ORDER_SEED` 4217); their sha per stage is recorded at the rehearsal and compared at the launch.
The arm env: `RWM_TEST_R_CAP=<cap>` on the cap arms (unset on `none`), `RWM_EMIT_BATCH=0` on every KA row and on AD's
one-symbol arm; no `RWM_DELTA` anywhere. Plan ids `knKR`, `knAD`, `knKA`; session `vm-knee-1`.

| stage | hint, env | size | arms (n = 6 each) | rows | per row | seconds |
|---|---|---|---|---|---|---|
| KR | Realtime | 100 MB | caps 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, none | 42 | 30 s | 1 260 |
| KA | Auto, `RWM_EMIT_BATCH=0` (one-symbol turns) | 100 MB | the same caps | 42 | 30 s | 1 260 |
| AD | Auto, the shipped turn (64) against `RWM_EMIT_BATCH=0` uncapped | 600 MB | 2 | 12 | 80 s | 960 |
| | installs 260 s, one replacement per stage (200 s each: one row, the dearest 80 s) | | | | | 260 + 600 |
| | **session, worst case** | | | 96 | | **4 340 s (1.2 h)** |

Row times are the stack registration's measured ones (Realtime c2 100 MB 30 s; Auto c2 600 MB 80 s); a 100 MB Auto row
is priced at 30 s. Stage order: KR, AD, KA (the Realtime knee first, the Auto direction second). The per-row timeouts
are 150 s (KR, KA) and 200 s (AD). `plan_vm_knee.py budget vm-knee-1` computes the worst case: 260 + 3 480 + 600 = 4 340 s
(2 h cap 7 200 s; `LD_HARD` offset 6 000 s); the rehearsal 260 + 3 300 (tools tests, an assumption) + 580 smoke = 4 140 s
(offset 5 400 s). A stage with under max(1 800, its row seconds + 600) before `LD_HARD` is not started (NOT RUN); a
battery cut at `LD_HARD` reads NOT SHOWN.

## 4. Readings (reported; nothing is scored)

Per row, from the client log over the sending phase (t ≥ 2 s to the last tick at which the source total grew):
- **realised repair** r = cod/src (`[DIAG] cum=`, the delta from the first sender tick at t ≥ 2 s to `end`), **in-order
  delay** (the VM reader: the mean of `threadp1_parse.inorder_delay` over the same window), **goodput** (the summary's
  `mean_mbps`);
- **inputs to the model:** W = median `[SPAN] a_star`, SRTT = median `[DIAG] rtt=`, x_src (source rate), and the
  link's loss read from the netem config and the receiver's own loss estimate;
- **per-kind wire bytes** (`[HOFF] kc= kb=`): the first-send, resend, repair and control rates (datagrams per second and
  Mbit/s) at the socket, and the staged total in Mbit/s (whether it is pinned at the link: fullness);
- **the latch** (`spare_bind`), expected ≤ 0.1 in KR and KA and about 1 in AD's 64-turn arm.

The report lines (`s_vm_knee.py score`; no PASS / FAIL, no label): `KNREPORT` (rows, voids per arm), `KNROW` (one per
row), `KNMEDIAN` (per arm), `KNKNEE` (the fitted knee: the smallest median realised r whose median delay is at or below
d_∞ + ½(d₀ − d_∞); d₀ the smallest cap's, d_∞ the uncapped arm's), `KNMODEL` (the model's inputs, then per arm r, the
measured and the model delay and the error; then the derived rate r\* with G(r\*) = G(uncapped)·(1 + D·r_law)/(1 + D·r\*),
D = 1.05 at Realtime and 1.02 at Auto, δ = 50 and 0.5), `KNAD` (both arms' delay and goodput, and U's sign at δ = 0.5),
`KNSTAGE` (SHOWN, or NOT SHOWN with the reason: a cut battery, an arm with under 5 valid rows, an unread input).
The hole-wait model is paper §4.4's (reference implementation `full-term-research/knee_read.py`, ported in
`s_vm_knee.py`): P_fec(r) = Φ(√W·(r(1−ε) − ε)/√(ε(1−ε)(r + σ²))), ε = 0.0253, σ² = 2.90, T_h = (SRTT + 1 ms)/(1 − ε),
λ_h = (1 − P_fec)·x_src/W, d(r) = d_∞ + T_h − (1 − e^(−λ_h·T_h))/λ_h; P_fec is 0 where r(1−ε) − ε ≤ 0 (the shipped
`p_fec_normal`'s cut, as the reference reads it).

Per stage: the median delay and goodput per cap, the fitted knee (the §12 rule), and the hole-wait model's
prediction from the stage's own uncapped inputs (§14), with the per-point error. Stage AD: the delay and goodput of
the two arms, and U's sign at δ = 0.5 (Δlog x − 0.5·Δlog d).

## 5. Witnesses (a row without them is VOID-WITNESS and replaced once)

- The `[GATES]` line shows `RWM_HOFF_GATE=1` and the controller echo shows `bbr_rs` (the default machine), and
  `RWM_DELTA` reads `unset` (VOID-MACHINE-ROW / VOID-WITNESS).
- The realised repair is at or below the cap (within 0.01) in every capped row (VOID-WITNESS: the cap did not act,
  e.g. a build without `test-seams`).
- `[HOFF]` lines carry `kc=` and `kb=` (VOID-SEAT: not the research build).
- The `turn from the dial` echo reads `turn=1` in KR, KA and AD's one-symbol arm, and `turn=64` in AD's other arm, at
  both ends (VOID-WITNESS, also when the echo is missing).
- A printed `window_reliable: false` is VOID-RHO (ρ = 1 everywhere).
- A void row is replaced once per stage (one replacement); the void stays in the ledger.

## 6. What the readings would lead to (not decided here)

- **Q1 shows the knee where the model puts it, with a flat plateau above it:** the derived rate (§12, r* just above
  the knee) goes to the paper as a candidate law, with its own registration and guard. Its sim prediction at
  Realtime saturated is about +8 % goodput at about +4 ms of in-order delay.
- **Q2 shows the sim's Auto direction:** the owner sees that a derived price would also move the Auto preset
  (repair kept near the knee on a full path), before anything is built.
- **Either shows no knee:** the research goes back to the model (T_arq, or the window W the VM actually codes over).

## 7. Built, and owed before scheduling

Built (all under `tools/l1`, on the brake-dial harness's pattern; the battery runs the stages as PRJ plans through
`RJPY` / `RJSC`):

- `plan_vm_knee.py` (one seat T, the stage and arm tables, the draw, row specs, the budget, `rehearsal-check`,
  `replace`, `check`, `seams`), `s_vm_knee.py` (row parser with the witnesses and voids of §5, the readings of §4, the
  hole-wait model, the knee fit, the derived rate, Stage AD's U; `final` prints `KN-FINAL` per stage and no decision),
  `stub_rows_vm_knee.py` (synthetic logs with `kc=` / `kb=`, the echo and every defect), `loopdiag_vm_knee.sh` (the
  session envelope), edits to `loopdiag_battery.sh` (plans `knKR knAD knKA`, machine `new`) and `loopdiag_run_all.sh`
  (`LD_PLAN=vm-knee-1`); tests `test_plan_vm_knee.py`, `test_s_vm_knee.py`, the stub-run cases (`test_stubrun.py`,
  `stubrun_gen.gen_vmknee`, `harness_paths.VMKNEE_PATHS`: a clean session, a capped row above its cap, a row without
  `kc=`, a wrong turn echo, AD cut at `LD_HARD`, the launch refusals) and `test_hermetic_env.py`'s launch-env step.
- `DRAW_SEED` 20261210, `ORDER_SEED` 4217 (registered constants; `seams` reports a change); the draw's sha per stage
  (`KN-DRAW` lines) is recorded in the rehearsal's `AMENDMENT-KN.txt` and compared at the launch.
- Worst case 4 340 s (§3), computed by `plan_vm_knee.py budget`.
- `RWM_TEST_R_CAP` reaches the binary by inheritance (the battery's `env … bash perf_rwm_c.sh`; `RWM_FORWARD` does not
  list test seams, and the engine's forward-list test excludes `RWM_TEST_*`), so `[FWDENV]` does not echo it: its
  witness is the cap check on the realised repair.

Owed:

- Review of this draft.
- T's sha at the rehearsal (the build with `--features test-seams`; `BINSHA.txt`).
