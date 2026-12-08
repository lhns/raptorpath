# The turn from the dial (S0): single-change VM registration (FROZEN)

**Status:** frozen 2026-12-09, before any VM row (tag `brake-dial-frozen`). Harness built (§7); the bands of §4 and
the floors of §3 are signed off by the coordinator (2026-12-08). CI green on every job on `b3b7d496` (run 48169167136).
Owed at the rehearsal (§7): the binary shas (`BINSHA.txt`) and the Iρ row time read from the smoke rows. One change in one session
(CLAUDE.md: VM guards batched; this candidate has no batch partner with a shared input).
Design and sim: `turn-brake-dial.md`; paper §6.8, "The turn from the dial".
Main's engine moved (the rejoin handshake: `transport/io_owner.rs`, `quic.rs`) after the sim proof was made, so the sim proof was
re-run on the new main: base `049beec3` (main `7258b32d` + `sim_preset_identity.rs`, local) against CAND `b3b7d496`, all 30
cells byte-identical (Bulk, Auto, Realtime at their own δ; ρ = 1 and ρ < 1; N = 1 and 2; lossy and saturated c2;
`RWM_DIAG=0`; the legacy machine). Witness: `spare_bind` 1.000 (Auto c2), 0.006 / 0.011 (Realtime c2, N = 1 / 2).

## 1. Candidate, base, arms

- **CAND:** the merge commit `fe94e23bbaec8861ea2304292b1b3b4df4cc4367` on branch `brake-dial-reg` (`brake-dial` merged with main `7258b32d`), release build
  in Docker; its engine is `brake-dial`'s (`ac97977c`) on the new main. Its engine diff against main is `raptorpath/src/net/{emit_burst.rs, hoff.rs, hoff_gate.rs, hoff_gate_tests.rs, mod.rs,
  sender_policy.rs}`: the turn and the hold from the dial, and the full-reading gauge (no decision reads it). Commit line:
  `binid: expected-change the producer turn and the packer hold read the dial; named points unchanged by
  construction`. What changes: `use_packing` is deleted; the producer turn is n_turn = round(64^(1 − φ)) and the
  packer hold τ_pack = φ·1 ms, φ = clamp(−log2 b(δ), 0, 1); the full reading (`[HOFF] full_share=`) is a gauge.
  The repair clamp is unchanged.
- **BASE:** main at `7258b32deff08b6355c3fac3fa15135af4959569` (the rejoin handshake merged), release build; the binary shas are recorded at the
  rehearsal (`BINSHA.txt`, the rejoin convention: `PIN_SHA` stays empty in the tracked tree and a launch compares the
  shas it is given with the rehearsal's). **B′** a second install of the same artefact (seat P, arm `Bp`; the
  same-binary A/A, which sets the identity band; the envelope aborts unless P is B's sha and S differs from both).

| arm | seat | env | role |
|---|---|---|---|
| B | BASE | the stage's | reference |
| B′ | BASE, second seat | the stage's | identity stages: the A/A band (decides the HARD line's band) |
| S | CAND | the stage's | scored |

## 2. Stages (c2-100; 12 groups per stage, n = 12 per arm; one netem seed per group drawn from `DRAW_SEED` 20261209,
the group's arms share it; arm order and binary slot per group randomised from `ORDER_SEED` 9091, plan_rejoin's
rule with the prefixes `bd-order` / `bd-slot`; the draw's sha is recorded at the rehearsal and compared at the launch)

| stage | cell | hint, ρ, δ, size | arms | decides |
|---|---|---|---|---|
| IA | c2-100 | Auto, ρ = 1, named point (no `RWM_DELTA`), 600 MB | B, B′, S | HARD line |
| IR | c2-100 | Realtime, ρ = 1 (`--window-reliable`), named point, 100 MB | B, B′, S | HARD line |
| Iρ | c2-100 | Realtime, ρ < 1 (`RWM_C_RELIABLE=0`: no `--window-reliable`, the default Realtime contract), named point, 100 MB | B, S | HARD line |
| MA | c2-100 | Auto, ρ = 1, `RWM_DELTA=5`, 600 MB | B, S | scored in-between |
| MR | c2-100 | Realtime, ρ = 1, `RWM_DELTA=5`, 100 MB | B, S | scored in-between |

- Auto at ρ < 1 is not reachable in perf on the VM (`perf-config-dropped`); it is covered by the sim proof only
  (`turn-brake-dial.md` §6.1 and the final re-run, 30 cells).
- Iρ rows are the known ρ < 1 DNF on a lossy link (the object never completes); their readings are taken over the
  sending phase, as the sim's.
- No interior cell at ρ < 1: turns stay one symbol there at every δ (the ρ conjunct), so S0 moves nothing.

## 3. The HARD line: the named points do not move

The sim shows it by construction and by byte-identical traces (30 cells, both ρ, N = 1 and 2, with diagnostics off and
on the legacy machine). On the VM the inputs are not reproducible, so the line is read in two parts, both must hold
(the third item is the row rules they stand on):

1. **Same parameters, every S row (witness, deterministic).** The sender's echo `turn from the dial: …` reads
   `turn=64 pack_hold_us=0` on every IA row and `turn=1 pack_hold_us=1000` on every IR and Iρ row (the `info!` line of
   `net/mod.rs`, read from the client log with the colour codes stripped; every echo line of either end must hold). A
   row without the echo is VOID-WITNESS (replaced once); a row with other values is VALID and fails the line
   outright (never replaced). B and B′ rows must print no echo (nor `full_share=`): one that does is VOID-SEAT.
2. **Same readings (statistical).** For goodput, coded share, in-order delay and `spare_bind` (median per arm):
   |S/B − 1| ≤ max(|B′/B − 1|, the floor) in IA and IR, with floors 1 % (goodput), 0.002 absolute (coded share),
   10 % (in-order delay), 0.02 absolute (`spare_bind`; for the absolute readings |S − B| ≤ max(|B′ − B|, floor)).
   Iρ (no B′): goodput over the sending phase within 2 %, coded share within 0.005 absolute, `spare_bind` within
   0.01. Any failure is HARD-FAIL and stops the merge. Readings (client log, the data sender; medians per arm over
   valid rows): goodput = the summary's `mean_mbps` (a DNF counts 0); coded share = cod / (src + cod) from the last
   `[DIAG] cum=` at `end`, the last tick at which the sender's source total grew (`read.py`'s `cs_whole`; it is
   `s67_score.py`'s `coded_share` formula taken at `end` instead of the last line, so a DNF row reads its sending phase); in-order delay = `threadp1_parse.inorder_delay_stats`; `spare_bind` = the median of the
   `[HOFF]` p0 `spare_bind` at t ≥ 2 s up to `end`; `full_share` / `full_time` the last `[HOFF]` values (reported).
   Iρ rows never complete, so their goodput is the sending-phase rate (source symbols at `end` / `end`; only the
   ratio S/B is read). A reading that cannot be formed (a zero denominator) is UNREAD and the stage reads NOT SHOWN.
3. **Rows and voids.** Every arm of a stage needs 10 valid rows of 12, else the stage reads NOT SHOWN (as does a
   battery cut at LD_HARD). The rejoin guard's row voids apply (binary sha, harness fault, `[GATES]` / controller
   echo of the shipped default at both ends, `[HOFF] gate=on`), plus VOID-SEAT above, the δ witness (`[GATES]
   RWM_DELTA` is `unset` at the named points and 5 at MA and MR, on B rows too: otherwise VOID-WITNESS) and VOID-RHO (a
   `perf configuration` line that says the other ρ than the stage's, `window_reliable: true` at ρ = 1 and false at Iρ;
   a log without the line is counted in the report, not voided).

## 4. Scored in-between (δ = 5), with the sim's predictions

Sim, c2, seeds 42 / 7 / 1, S against main at the same δ (`turn-brake-dial.md` §8 and the final S0 rows):

| cell | reading | sim S | sim B (main) | sim S/B | registered band (VM) |
|---|---|---|---|---|---|
| MA (Auto, δ = 5) | turn (echo) | 8 | 64 | | exactly 8 (witness) |
| MA | `spare_bind` | 0.52 (0.515–0.522) | 1.00 | | S in [0.35, 0.70] |
| MA | coded share | 0.043 (0.039–0.047) | 0.012 | ×3.6 | S/B in [1.8, 6] |
| MA | goodput | 88.2 (87.9–88.7) Mbit/s | 90.5 | 0.974 (0.971–0.980) | S/B in [0.94, 0.995] |
| MA | in-order delay | 39 ms | 47 ms | 0.83 | reported (direction: S ≤ B) |
| MR (Realtime, δ = 5) | turn (echo) | 8 | 1 | | exactly 8 (witness) |
| MR | `spare_bind` | 0.265 (0.263–0.268) | 0.005 | | S in [0.12, 0.45] |
| MR | coded share | 0.105 (0.101–0.108) | 0.153 | 0.69 | S/B in [0.45, 0.90] |
| MR | goodput | 78.7 (78.5–78.9) Mbit/s | 74.6 | 1.055 (1.052–1.075) | S/B in [1.01, 1.12] |
| MR | in-order delay | 30.8 ms | 30.6 ms | 1.01 | reported |

- Bands are wider than the sim's seed range on purpose: the sim's paused clock puts refusals on a 1 ms grid, and the
  latch's bind at a given turn depends on the VM's refusal statistics (`gate-realtime-goodput.md` §6.1: the VM's
  one-symbol bind is 0.020 against the sim's 0.006). The witness (turn = 8) and `spare_bind` inside its band are
  what show the change acting; goodput and coded share are scored.
- **The witness of the mechanism**: at δ = 5 the S rows echo `turn=8 pack_hold_us=500`, and `spare_bind` (the
  latch's bind: under S0 the brake's cut is exactly the latch) lies in its band, while B reads 1.00 (Auto) and ≈ 0
  (Realtime). `[HOFF] full_share=` is reported beside it (sim 0.93–0.97 saturated), never scored.
- **Decision:** merge if the HARD line holds in IA, IR and Iρ, and every MA and MR witness holds. The witness of
  a stage is the echo (turn = 8, pack_hold_us = 500 on every S row) AND the S `spare_bind` median inside its band
  ([0.35, 0.70] at MA, [0.12, 0.45] at MR): either failing is WITNESS-FAIL and stops the merge. Coded share and goodput
  outside their bands (and the reported in-order delay) are findings for the owner (the in-between is the owner's
  choice of interpolation, not a target), never a fail.

## 5. Budget (row times from `reg-bbr-stack-promotion.md` §6: Auto c2 600 MB 80 s, Realtime c2 100 MB 30 s;
Iρ at the DNF row bound)

| piece | rows | per row (s) | seconds |
|---|---|---|---|
| installs (three seats) | | | 260 |
| IA: 3 arms × 12 | 36 | 80 | 2 880 |
| IR: 3 arms × 12 | 36 | 30 | 1 080 |
| MA: 2 arms × 12 | 24 | 80 | 1 920 |
| MR: 2 arms × 12 | 24 | 30 | 720 |
| Iρ: 2 arms × 12 (DNF rows run to the row timeout 150 s + overhead 15 s) | 24 | 165 | 3 960 |
| replacements, 5 stages × 600 s (two replaced rows at most per stage, the dearest 2 × 165 s) | | | 3 000 |
| **session, worst case** (`plan_brake_dial.py budget brake-dial-1`) | 144 | | **13 820 (3.84 h)** |

- Under the 5 h limit (18 000 s) with 1.16 h to spare; `LD_HARD` = launch + 15 600 s (the worst case + 1 200 s,
  rounded up to 600 s). Stage order IA, IR, MA, MR, Iρ (the HARD line's cheap stages first, the DNF stage last, so a
  cut stage is the one with the least information per second). A stage with under max(1 800, its seconds + 600) s
  left before LD_HARD is not started, and a cut stage reads NOT SHOWN, never a pass.
- Plus the rehearsal in its own session: 4 440 s (installs 260, the tools tests 3 300 (an assumption, rejoin-4's
  figure), one row per (stage, arm) 880), `LD_HARD` = rehearsal + 6 000 s. Never shorten rows or cut n.

## 6. Reported beside the label

`full_share` and `full_time` per stage; frame cells are not run (the frame clock's wall-time origin makes them
non-deterministic in the sim, and no frame stage is needed for a change that leaves the brake unchanged); client CPU.

## 7. Harness, and what is owed before freezing

Built (all under `tools/l1`, shaped on the rejoin guard; the battery runs the stages as PRJ plans through `RJPY` /
`RJSC`):

- `plan_brake_dial.py` (seats B / P / S, stage tables, draw, row specs, budget, `rehearsal-check`, `replace`, `check`),
  `s_brake_dial.py` (row parser with the echo witness and the voids of §3, the clauses, `BDSTAGE` labels,
  `BD-DECISION MERGE-OK | STOP -- <why>`), `stub_rows_brake_dial.py` (synthetic logs for every (stage, arm) and defect),
  `loopdiag_brake_dial.sh` (the session envelope: rehearsal, `rehearsal-check` and `ABORT-*` rules, seams, budget,
  truncation), edits to `loopdiag_battery.sh` (plans `bdIA bdIR bdMA bdMR bdIrho`, machine `new`) and
  `loopdiag_run_all.sh` (`LD_PLAN=brake-dial-1`); tests `test_plan_brake_dial.py`, `test_s_brake_dial.py`
  (and `test_hermetic_env.py`'s launch-env step).
- `ORDER_SEED` 9091, `DRAW_SEED` 20261209 (registered constants; `seams` reports a change). The draw's sha per stage
  (`BD-DRAW` lines) is recorded in the rehearsal's `AMENDMENT-BD.txt` and compared at the launch.
- Decision (`s_brake_dial.py final`): MERGE-OK iff IA, IR, Iρ HOLD and MA, MR read WITNESS-HOLDS; a HARD-FAIL, a
  witness failure, a NOT SHOWN stage or a stage that did not run is STOP with the reason; band misses are
  `BDFINDING` lines carried to the owner.
- The Iρ row time: priced at its per-row bound (150 s timeout + 15 s overhead = 165 s); the rehearsal's smoke rows
  print their measured `RUNTIME`, to be read before freezing.

The envelope is executed end to end by `test_stubrun.py` (nightly; plan `brake-dial-1`, 18 paths in
`harness_paths.BRAKEDIAL_PATHS`: rehearsal, a clean launch, each void, a wrong echo, a HARD-FAIL, a finding, NOT SHOWN, the
budget and seat refusals; fast mode, 3 groups per stage, all green).

Owed: the Iρ DNF row time measured in the rehearsal; the BASE and CAND shas recorded (`BINSHA.txt`) and binid on the CAND
commit; CI green on every job.
