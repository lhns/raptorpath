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

- **One seat, T:** branch `fixa-delay-check` (`5ed7404d` or its successor), built release with
  `--features test-seams`. That is `brake-dial` plus three research seams (`RWM_TEST_TURN`, `RWM_TEST_NO_BRAKE`,
  `RWM_TEST_R_CAP`) and the per-kind bytes gauge (`[HOFF] kc= kb=`). It is a measurement binary, never a candidate.
- Only `RWM_TEST_R_CAP` and `RWM_EMIT_BATCH=0` are used. No main seat is needed: every comparison is within T
  (cap against no cap; one-symbol turns against 64).

## 3. Stages (c2-100, ρ = 1 via `--window-reliable`, seeds 42 and 7 alternating, randomised order within a group)

| stage | hint, env | size | arms (n = 6 each) | rows | per row | seconds |
|---|---|---|---|---|---|---|
| KR | Realtime | 100 MB | caps 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, none | 42 | 30 s | 1 260 |
| KA | Auto, `RWM_EMIT_BATCH=0` (one-symbol turns) | 100 MB | the same caps | 42 | 30 s | 1 260 |
| AD | Auto, the shipped turn (64) against `RWM_EMIT_BATCH=0` uncapped | 600 MB | 2 | 12 | 80 s | 960 |
| | installs, parser test, replacements (one per stage) | | | | | 260 + 600 |
| | **session, worst case** | | | 96 | | **4 340 s (1.2 h)** |

Row times are the stack registration's measured ones (Realtime c2 100 MB 30 s; Auto c2 600 MB 80 s); a 100 MB Auto row
is priced at 30 s. Stage order: KR, AD, KA (the Realtime knee first, the Auto direction second).

## 4. Readings (reported; nothing is scored)

Per row, from the client log over the sending phase (t ≥ 2 s to the last tick at which the source total grew):
- **realised repair** r = cod/src (`[DIAG] cum=`), **in-order delay** (the VM reader, `threadp1_parse.py
  inorder_delay`), **goodput**;
- **inputs to the model:** W = median `[SPAN] a_star`, SRTT = median `[DIAG] rtt=`, x_src (source rate), and the
  link's loss read from the netem config and the receiver's own loss estimate;
- **per-kind wire bytes** (`[HOFF] kc= kb=`): the first-send, resend and repair rates at the socket, and whether the
  staged total is pinned at the link (fullness);
- **the latch** (`spare_bind`), expected ≤ 0.1 in KR and KA and about 1 in AD's 64-turn arm.

Per stage: the median delay and goodput per cap, the fitted knee (the §12 rule), and the hole-wait model's
prediction from the stage's own uncapped inputs (§14), with the per-point error. Stage AD: the delay and goodput of
the two arms, and U's sign at δ = 0.5 (Δlog x − 0.5·Δlog d).

## 5. Witnesses (a row without them is VOID-WITNESS and replaced once)

- The `[GATES]` line shows `RWM_HOFF_GATE=1` and the controller echo shows `bbr_rs` (the default machine).
- The realised repair is at or below the cap (within 0.01) in every capped row.
- `[HOFF]` lines carry `kc=` and `kb=` (this is the research build).
- The `turn from the dial` echo reads `turn=1` in KR, KA and AD's one-symbol arm, and `turn=64` in AD's other arm.

## 6. What the readings would lead to (not decided here)

- **Q1 shows the knee where the model puts it, with a flat plateau above it:** the derived rate (§12, r* just above
  the knee) goes to the paper as a candidate law, with its own registration and guard. Its sim prediction at
  Realtime saturated is about +8 % goodput at about +4 ms of in-order delay.
- **Q2 shows the sim's Auto direction:** the owner sees that a derived price would also move the Auto preset
  (repair kept near the knee on a full path), before anything is built.
- **Either shows no knee:** the research goes back to the model (T_arq, or the window W the VM actually codes over).

## 7. Owed before scheduling

- A harness plan (a single-seat plan module on the `plan_rejoin` pattern: stages, arms, draws, budget, the witness
  parser for `kc=`/`kb=` and the cap check) with tests.
- The T build's sha recorded at the rehearsal.
- Review of this draft.
