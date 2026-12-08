# The turn from the dial (S0): single-change VM registration (DRAFT, not frozen)

**Status:** draft, 2026-12-08, written before any VM row. Not frozen: the owed items of §7 come first. One change
in one session (CLAUDE.md: VM guards batched; this candidate has no batch partner with a shared input).
Design and sim: `turn-brake-dial.md`; paper §6.8, "The turn from the dial".

## 1. Candidate, base, arms

- **CAND:** branch `brake-dial` (head at freeze; engine as on `097970f1`), release build in Docker. Commit line:
  `binid: expected-change the producer turn and the packer hold read the dial; named points unchanged by
  construction`. What changes: `use_packing` is deleted; the producer turn is n_turn = round(64^(1 − φ)) and the
  packer hold τ_pack = φ·1 ms, φ = clamp(−log2 b(δ), 0, 1); the full reading (`[HOFF] full_share=`) is a gauge.
  The repair clamp is unchanged.
- **BASE:** main at CAND's merge base, pinned by sha256 at freeze; **B′** a second install of the same artefact
  (the same-binary A/A, which sets the identity band).

| arm | seat | env | role |
|---|---|---|---|
| B | BASE | the stage's | reference |
| B′ | BASE, second seat | the stage's | identity stages: the A/A band (decides the HARD line's band) |
| S | CAND | the stage's | scored |

## 2. Stages (c2-100; seeds 42 and 7, six groups each, n = 12 per arm and cell; randomised arm order per group as in
`reg-bbr-stack-promotion.md` §2, own `ORDER_SEED`)

| stage | cell | hint, ρ, δ, size | arms | decides |
|---|---|---|---|---|
| IA | c2-100 | Auto, ρ = 1, named point (no `RWM_DELTA`), 600 MB | B, B′, S | HARD line |
| IR | c2-100 | Realtime, ρ = 1 (`--window-reliable`), named point, 100 MB | B, B′, S | HARD line |
| Iρ | c2-100 | Realtime, ρ < 1 (the default Realtime contract), named point, 100 MB | B, S | HARD line |
| MA | c2-100 | Auto, ρ = 1, `RWM_DELTA=5`, 600 MB | B, S | scored in-between |
| MR | c2-100 | Realtime, ρ = 1, `RWM_DELTA=5`, 100 MB | B, S | scored in-between |

- Auto at ρ < 1 is not reachable in perf on the VM (`perf-config-dropped`); it is covered by the sim proof only
  (`turn-brake-dial.md` §6.1 and the final re-run, 30 cells).
- Iρ rows are the known ρ < 1 DNF on a lossy link (the object never completes); their readings are taken over the
  sending phase, as the sim's.
- No interior cell at ρ < 1: turns stay one symbol there at every δ (the ρ conjunct), so S0 moves nothing.

## 3. The HARD line: the named points do not move

The sim shows it by construction and by byte-identical traces (30 cells, both ρ, N = 1 and 2, with diagnostics off and
on the legacy machine). On the VM the inputs are not reproducible, so the line is read in two parts, both must hold:

1. **Same parameters, every S row (witness, deterministic).** The sender's echo `turn from the dial: …` reads
   `turn=64 pack_hold_us=0` on every IA row and `turn=1 pack_hold_us=1000` on every IR and Iρ row. A row without
   the echo is VOID-WITNESS; a row with other values fails the line outright.
2. **Same readings (statistical).** For goodput, coded share, in-order delay and `spare_bind` (median per arm):
   |S/B − 1| ≤ max(|B′/B − 1|, the floor) in IA and IR, with floors 1 % (goodput), 0.002 absolute (coded share),
   10 % (in-order delay), 0.02 absolute (`spare_bind`). Iρ (no B′): goodput over the sending phase within 2 %,
   coded share within 0.005 absolute, `spare_bind` within 0.01. Any failure is a finding against the hard line and
   stops the merge.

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
- **Decision:** merge if the HARD line holds in IA, IR and Iρ, and every MA and MR witness holds. A scored reading
  outside its band with the witness holding is reported to the owner as a finding (the in-between is the owner's
  choice of interpolation, not a target); a witness failure stops the merge.

## 5. Budget (row times from `reg-bbr-stack-promotion.md` §6: Auto c2 600 MB 80 s, Realtime c2 100 MB 30 s;
Iρ at the DNF row bound)

| piece | rows | per row (s) | seconds |
|---|---|---|---|
| installs (three seats), parser test | | | 260 |
| IA: 3 arms × 12 | 36 | 80 | 2 880 |
| IR: 3 arms × 12 | 36 | 30 | 1 080 |
| Iρ: 2 arms × 12 (DNF rows run to the bound) | 24 | 215 | 5 160 |
| MA: 2 arms × 12 | 24 | 80 | 1 920 |
| MR: 2 arms × 12 | 24 | 30 | 720 |
| replacements, 5 stages × 600 s | | | 3 000 |
| **session, worst case** | 144 | | **15 020 (4.2 h)** |

- Under the 5 h limit with 0.8 h to spare; stage order IA, IR, MA, MR, Iρ (the HARD line's cheap stages first, the
  DNF stage last, so a cut stage is the one with the least information per second). Plan 67's truncation rule
  applies: no stage starts with under 1 800 s left, and a cut stage reads no PASS.
- Plus the rehearsal in its own session. Never shorten rows or cut n.

## 6. Reported beside the label

`full_share` and `full_time` per stage; frame cells are not run (the frame clock's wall-time origin makes them
non-deterministic in the sim, and no frame stage is needed for a change that leaves the brake unchanged); client CPU.

## 7. Owed before freezing

- The harness plan (`tools/l1/plan_brake_dial.py` or a stage table in the existing plan module) with the order seed,
  the stage thresholds and the parser for the `turn from the dial` echo (and its VOID-WITNESS rule), with tests.
- The Iρ DNF row time measured in the rehearsal (215 s is the battery's per-row bound, not a measurement).
- The BASE and CAND shas pinned; binid on the CAND commit; CI green on every job.
- Owner sign-off on the bands of §4 and the HARD line's floors of §3.
