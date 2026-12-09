# VM measurement plan: the repair knee and the Auto delay direction on the real network (FROZEN)

**Status:** frozen 2026-12-09, before any VM row (tag `vm-knee-frozen`). Reviewed (one blocker, the turn witness, and four
fixes, all in `1cd7bcbf`); CI green on every job on `1cd7bcbf` (run 48214562259). Owed at the rehearsal (§7): T's sha.
Reported readings only: no law change, no default change, no label decides a merge.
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
  row without `kc=` / `kb=` is VOID-SEAT). The reference build (`cargo build --release -p raptorpath --features test-seams` on `rust:1-slim-bookworm`) has sha256 `b3bdda8bdeaf59b0e4d7561a1ffd2252e2ad9a91633d585c8e1e696228a5c92e`
  (`plan_vm_knee.T_COMMIT` = `c2191e49`, `T_REF_SHA`). The operator hands `LD_BIN_SHA_T` = the reference sha when the build reproduces it; otherwise the built sha is recorded with the build commit. The rehearsal writes
  `KN-SEAT commit=c2191e49 sha=<built sha> ref=<T_REF_SHA> reproduces=<yes|no>` into `AMENDMENT-KN.txt`. The binary's sha is recorded at the rehearsal (`BINSHA.txt`; `PIN_SHA`
  stays empty in the tracked tree) and a launch compares the sha it is given with that file. That is `brake-dial` plus three research seams (`RWM_TEST_TURN`, `RWM_TEST_NO_BRAKE`,
  `RWM_TEST_R_CAP`) and the per-kind bytes gauge (`[HOFF] kc= kb=`). It is a measurement binary, never a candidate.
- Only `RWM_TEST_R_CAP` and `RWM_EMIT_BATCH=0` are used (the sim's one-symbol cell used `RWM_EMIT_BATCH=0`, not `RWM_TEST_TURN`). No main seat is needed: every comparison is within T
  (cap against no cap; one-symbol emission against the shipped batching).

## 3. Stages (c2-100, ρ = 1 via `--window-reliable`, netem seeds drawn per group, randomised order within a group)

Each stage has six groups; a group's arms share its netem seed (paired) and run in a randomised order, each arm on a
fresh copy of T in its own slot. The seeds and orders are pure functions of the two registered constants
(`DRAW_SEED` 20261210, `ORDER_SEED` 4217); their sha per stage is recorded at the rehearsal and compared at the launch.
The arm env: `RWM_TEST_R_CAP=<cap>` on the cap arms (unset on `none`), `RWM_EMIT_BATCH=0` on every KA row and on AD's
one-symbol arms; no `RWM_DELTA` anywhere. AD has three arms: `t64` (the shipped turn), `t1` (`RWM_EMIT_BATCH=0`, uncapped) and `t1c02` (`RWM_EMIT_BATCH=0` with `RWM_TEST_R_CAP=0.02`). `t1` against `t64` confounds three things
(repair 0.012 to about 0.10, per-symbol emission, and the GSO factor the loss burst is seen through); `t1c02` gives one-symbol emission at `t64`'s repair on the same seeds and size, so the attribution does not lean on KA's r02 (100 MB, other seeds). Plan ids `knKR`, `knAD`, `knKA`; session `vm-knee-1`.

| stage | hint, env | size | arms (n = 6 each) | rows | per row | seconds |
|---|---|---|---|---|---|---|
| KR | Realtime | 100 MB | caps 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, none | 42 | 30 s | 1 260 |
| KA | Auto, `RWM_EMIT_BATCH=0` (one-symbol turns) | 100 MB | the same caps | 42 | 30 s | 1 260 |
| AD | Auto: the shipped turn (64), `RWM_EMIT_BATCH=0` uncapped, `RWM_EMIT_BATCH=0` capped at 0.02 | 600 MB | 3 | 18 | 80 s | 1 440 |
| | installs 260 s, one replacement per stage (200 s each: one row, the dearest 80 s) | | | | | 260 + 600 |
| | **session, worst case** | | | 102 | | **4 820 s (1.3 h)** |

Row times are the stack registration's measured ones (Realtime c2 100 MB 30 s; Auto c2 600 MB 80 s); a 100 MB Auto row
is priced at 30 s. Stage order: KR, AD, KA (the Realtime knee first, the Auto direction second). The per-row timeouts
are 150 s (KR, KA) and 200 s (AD). `plan_vm_knee.py budget vm-knee-1` computes the worst case: 260 + 3 960 + 600 = 4 820 s
(2 h cap 7 200 s; `LD_HARD` offset 6 600 s); the rehearsal 260 + 3 300 (tools tests, an assumption) + 660 smoke = 4 220 s
(offset 6 000 s). Both offsets are plan_rejoin's rule: the worst case + 1 200 s, rounded up to 600 s. A stage with under max(1 800, its row seconds + 600) before `LD_HARD` is not started (NOT RUN); a
battery cut at `LD_HARD` reads NOT SHOWN.

## 4. Readings (reported; nothing is scored)

Per row, from the client log over the sending phase (t ≥ 2 s to the last tick at which the source total grew):
- **realised repair** r = cod/src (`[DIAG] cum=`, the delta from the first sender tick at t ≥ 2 s to `end`), split into
  r_pro = Δpslot/Δsrc (the proactive slots, the quantity `RWM_TEST_R_CAP` caps; the cumulative `pslot=` of `[DIAG] mpr[...]`) and r_react = (Δcod − Δpslot)/Δsrc (the NACK-driven coded repair, uncapped), **in-order
  delay** (the VM reader: the mean of `threadp1_parse.inorder_delay` over the same window), **goodput** (the summary's
  `mean_mbps`);
- **inputs to the model:** W = median `[SPAN] a_star`, SRTT = median `[DIAG] rtt=`, x_src (source rate), and the
  path's loss and GSO factor from the driver output's `[TRUTH]` line (`loss` = datagrams lost / sent, `gso` = datagrams per skb; reported per row, per arm median). netem drops skbs and an skb carries g datagrams, so the VM's loss
  burst in datagrams is longer than the sim's per-packet GE run;
- **the cap's bind gauge:** the share of `[SPAN] rr=` samples in the window above the row's cap (`rr` is printed before the latch and the cap), per row and per arm median. A capped row whose share is 0 (the law's own rate never
  reached the cap) behaves as no cap (`r.min(c)`): it is labelled `uncapped-replicate` in `KNROW`, counted in `KNREPORT`, and stays in its arm's readings (it is not void);
- **per-kind wire bytes** (`[HOFF] kc= kb=`): the first-send, resend, repair and control rates (datagrams per second and
  Mbit/s) at the socket, the bytes per datagram of each kind (`kb`/`kc` deltas), and the staged total in Mbit/s and as a share of the link rate (fullness). D (the displacement ratio at the socket) is read as
  fullness plus the per-kind datagram size, printed per arm in `KNMEDIAN` (`full`, `*_bpd`, `*_mbit`); the slope of first-send plus resend bytes on repair bytes is not scored, and no decision uses it (arm medians against
  ±1 Mbit/s separate D = 1 from 0.75 at Realtime only, not 1.05 from 1.02). G(r\*) keeps the sim's D (1.05 Realtime, 1.02 Auto);
- **the latch** (`spare_bind`), expected ≤ 0.1 in KR and KA and about 1 in AD's 64-turn arm.

The report lines (`s_vm_knee.py score`; no PASS / FAIL, no label): `KNREPORT` (rows, voids per arm), `KNROW` (one per
row), `KNMEDIAN` (per arm), `KNKNEE` (the fitted knee: the smallest median realised r whose median delay is at or below
d_∞ + ½(d₀ − d_∞); d₀ the smallest cap's, d_∞ the uncapped arm's), `KNMODEL` (twice per stage: the REGISTERED line, then the same lines labelled `sim-constants`; each prints the model's inputs, per arm r, the
measured and the model delay and the error, then the derived rate r\* with G(r\*) = G(uncapped)·(1 + D·r_law)/(1 + D·r\*),
D = 1.05 at Realtime and 1.02 at Auto, δ = 50 and 0.5), `KNAD` (all three arms' delay, goodput, r, r_pro, r_react and bind, and U's sign at δ = 0.5 for `t1` against `t64` and for `t1c02` against `t64`),
`KNSTAGE` (SHOWN, or NOT SHOWN with the reason: a cut battery, an arm with under 5 valid rows, an unread input, `[TRUTH]` (gso, loss) of the uncapped arm included).
The hole-wait model is paper §4.4's (reference implementation `full-term-research/knee_read.py`, ported in
`s_vm_knee.py`): P_fec(r) = Φ(√W·(r(1−ε) − ε)/√(ε(1−ε)(r + σ²))), T_h = (SRTT + 1 ms)/(1 − ε),
λ_h = (1 − P_fec)·x_src/W, d(r) = d_∞ + T_h − (1 − e^(−λ_h·T_h))/λ_h; P_fec is 0 where r(1−ε) − ε ≤ 0 (the shipped
`p_fec_normal`'s cut, as the reference reads it).

Which ε and σ² the VM model line uses: the REGISTERED line takes ε = the uncapped arm's median `[TRUTH]` datagram loss and σ² = 2.90·ḡ, ḡ = that arm's median `gso`. The 2.90 is the sim's GE mean run of 2 per
PACKET (`burst_variance_factor`); netem drops skbs and an skb takes g datagrams, so the per-packet run scales by g in datagrams. That scaling is a DECLARED ASSUMPTION, not measured (stored saturated c2 rows read g about 2.1–2.9
at Realtime and 4.6–5.6 at Auto's 64-turn; g with this seat's controller and at one-symbol turns is in no stored row). The second line (`sim-constants`) keeps ε = 0.0253, σ² = 2.90, so a model that fails only on the input
mismatch reads as that and not as a model failure. If `[TRUTH]` cannot be read for the uncapped arm the stage reads NOT SHOWN like any unread input.

Per stage: the median delay and goodput per cap, the fitted knee (the §12 rule), and the hole-wait model's
prediction from the stage's own uncapped inputs (§14), with the per-point error. Stage AD: the delay and goodput of
the three arms, and U's sign at δ = 0.5 (Δlog x − 0.5·Δlog d) for t1 and t1c02 against t64.

## 5. Witnesses (a row without them is VOID-WITNESS and replaced once)

- The `[GATES]` line shows `RWM_HOFF_GATE=1` and the controller echo shows `bbr_rs` (the default machine), and
  `RWM_DELTA` reads `unset` (VOID-MACHINE-ROW / VOID-WITNESS).
- The proactive repair r_pro = Δpslot/Δsrc is at or below the cap (within 0.01) in every capped row (VOID-WITNESS: the cap did not act,
  e.g. a build without `test-seams`, or `pslot=` unreadable). The cap acts on proactive slots only; the reactive coded repair (about 0.013 of src on a stored Auto VM row) is not capped, so the witness is not cod/src.
  A capped row whose bind share is 0 is not void: it is a valid `uncapped-replicate` (§4).
- `[HOFF]` lines carry `kc=` and `kb=` (VOID-SEAT: not the research build).
- The `turn from the dial` echo prints the dial's quantum, `turn_quantum(emit_burst, phi)` (`net/sender_policy.rs`; `RWM_EMIT_BATCH` is not an input): `turn=1` in KR (Realtime) and `turn=64` in every Auto row
  (KA and all three AD arms), at both ends (VOID-WITNESS, also when the echo is missing).
- The emission mode has its own witness: `[GATES]` shows `RWM_EMIT_BATCH=0` at both ends in every KA arm and in AD's `t1` and `t1c02`, and the client log carries
  `emission batching OFF (RWM_EMIT_BATCH=0: per-symbol emission)` (`net/mod.rs`); KR rows and AD's `t64` show `RWM_EMIT_BATCH=1`, and `t64` also carries `emission batching ACTIVE ... burst=64`
  (VOID-WITNESS when missing or wrong).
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
  `stub_rows_vm_knee.py` (synthetic logs with `kc=` / `kb=`, `pslot=`, `rr=`, the echoes, `[TRUTH]` and every defect), `loopdiag_vm_knee.sh` (the
  session envelope), edits to `loopdiag_battery.sh` (plans `knKR knAD knKA`, machine `new`) and `loopdiag_run_all.sh`
  (`LD_PLAN=vm-knee-1`); tests `test_plan_vm_knee.py`, `test_s_vm_knee.py`, the stub-run cases (`test_stubrun.py`,
  `stubrun_gen.gen_vmknee`, `harness_paths.VMKNEE_PATHS`: a clean session, a capped row above its cap, a row without
  `kc=`, a wrong turn echo, a wrong `RWM_EMIT_BATCH` gate, AD cut at `LD_HARD`, the launch refusals) and `test_hermetic_env.py`'s launch-env step.
- `DRAW_SEED` 20261210, `ORDER_SEED` 4217 (registered constants; `seams` reports a change); the draw's sha per stage
  (`KN-DRAW` lines) is recorded in the rehearsal's `AMENDMENT-KN.txt` and compared at the launch.
- Worst case 4 820 s (§3), computed by `plan_vm_knee.py budget`.
- `RWM_TEST_R_CAP` reaches the binary by inheritance (the battery's `env … bash perf_rwm_c.sh`; `RWM_FORWARD` does not
  list test seams, and the engine's forward-list test excludes `RWM_TEST_*`), so `[FWDENV]` does not echo it: its
  witness is the cap check on the proactive repair (`pslot`).

Owed:

- T's sha at the rehearsal (the build with `--features test-seams`; `BINSHA.txt`, and the `KN-SEAT` line against the reference sha).
