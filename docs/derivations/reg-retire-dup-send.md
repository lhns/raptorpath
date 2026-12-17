# VM guard: retire the Realtime duplicate send (retire-dup-send), registration DRAFT

**Status: DRAFT, freeze tag `retire-dup-send-frozen`.** Pins: BASE main `b7671e9f67b5362c4d4d295f980da0ba5e1b74f7` (main at the freeze); CAND engine commit `6898f4d33e989d71a71a145268297586c7596afc` (branch `retire-dup-send`, forked from that main, so the merge with main is the branch itself; later commits touch tools and docs only). Order seed 2961. A carry onto the main of the merge date is owed if main has moved in the engine since.

Form: `guard-offbulk.md` **offbulk-v3** (U at the stage's delta, 3.7), two arms, one candidate. One change per VM session (CLAUDE.md): this branch deletes one Realtime-only behaviour (owner direction 2026-12-16: remove preset-specific behaviours); it adds no law term, constant or wire change. Roadmap node `rate-hint-dup-send`, ledger S08.

## 0. Short answer

- **Arms.** B = main (pin at the freeze); C = branch `retire-dup-send`. 12 + 12 per cell, seeds 42 and 7, rotated interleave, exact null, as the form.
- **The change.** At the Realtime hint, B sends every source symbol a second time on the best other path (`emit_source.rs`, `redundant_source_path`); C does not. Engine diff against main, line for line the branch's own: `git diff main..6898f4d3 -- raptorpath/src` is 71 deleted lines and 1 changed line in 4 files (emit_source.rs, scheduler/mod.rs, scheduler/tests.rs, net/tests.rs), no addition. Bulk and Auto never sent the copy: their rows are byte-identical in the sim (`sim_preset_identity` cells), so no Bulk or Auto stage runs.
- **Sim readings (not VM readings).** Realtime N = 2: goodput +40 %, inner RTT p50 -24 %, but the slow leg's wire queue grew 91 to 319 ms. N = 1 has no second path: the copy never ran, so R is an identity by construction.
- **Merge rule.** SAME, WINS or DOMINATES merges. A broken rail is a TRADE: reported to the owner, not merged on the harness's word. Merge also needs the owner's completion condition: no stall and every C run completes (client exit 0, all bytes, inside the row timeout; `c2_merge.py` L3).
- **Scored with GUARD-U at delta = 50** (the Realtime stage price, `plan_offbulk.stage_price`) and the rails (goodput C/B median >= 0.95, in-order delay <= 1.25).
- **Budget.** Registered worst case 2.9 h (5), `LD_HARD` = launch + 4.5 h, under the 5 h cap.

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main (pin at the freeze) | B |
| CAND | branch `retire-dup-send` (pin at the freeze) | C |

- No rho flag on either arm: both resolve rho = 1 at Realtime (main since the Realtime-rho1 merge); the `Arm env` line sets `RWM_C_RELIABLE=0` on both arms so the default decides, and the harness's `window_reliable: true` echo is required on both ends of every row (stages R and Q are rho = 1 stages; a missing echo is `VOID-RHO`).
- Env on every row: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`); the shipped default machine; every default-off arm scrubbed.
- The release binary differs (`binid: expected-change` on the branch).

## 2. Stages and cells

| stage | cell | hint | arms | n | what it reads |
|---|---|---|---|---|---|
| R | c2-100, 100 MB, `RWM_PERF_TIMEOUT_S=150` | Realtime | B, C | 12 + 12 | one path: the control. No second path, so the deleted send never ran; expected SAME |
| Q | c8-100 (two legs, unequal), 100 MB, `RWM_PERF_TIMEOUT_S=150` | Realtime | B, C | 12 + 12 | two paths: where the copy ran. The change's effect |

No Bulk or Auto stage (G, A, P, M): identities, checked by the sim, not by VM time. No outage stage: not part of this change. Stage list is the harness's `core R, Q` override, as in the Realtime-rho1 registration.

## 3. Witnesses and predictions

**Row witnesses.**

| witness | reading | arm | void |
|---|---|---|---|
| seat | binary sha equals the pin; string `failed to send redundant source symbol` (the deleted send's only message) present in B, absent in C | both | `VOID-SEAT` |
| hint | both ends' pipe echo names Realtime | both | `VOID-WITNESS` |
| rho | `window_reliable: true` at both ends (the harness's stage rule) | both | `VOID-RHO` |
| repair sent | sender's last `[DIAG]` cod > 0 | BASE | `VOID-NOREPAIR` |
| **slow leg share (the gauge, reported)** | the slow leg's (leg 1) share of egress datagrams, `[TRUTH] leg=<i> egress_dgrams` per row (`dupsend_share.py`, host-side, read from `ld.log`). Egress counts source and repair; the engine prints no per-path source counter, so the share of source symbols is bounded by it, not read exactly | Q | reported; the mechanism read, never a void |
| clause fields | every family field non-null | both | `VOID-WITNESS` |

**Predictions** (registered before any row; the direction of each reading on C against B).

| reading | cells | prediction | decides |
|---|---|---|---|
| slow leg share of egress | Q | C differs from B in the direction of the sim (the slow leg carries source on its own merits, not as a copy of the fast leg's); R: no second leg, n/a | the mechanism witness; B at about the copy's share, C changed |
| completion | R, Q | C completes on every row | merge condition (L3) |
| goodput | R | SAME (identity) | rail >= 0.95 |
| goodput | Q | up (sim +40 %) | rail |
| in-order delay mean and p99, inner RTT p50 | Q | down (sim inner RTT p50 -24 %), the slow leg's wire queue up (sim 91 to 319 ms): the rail may break on the slow leg's tail | rail <= 1.25; a break is a TRADE |
| U at delta = 50 | R | SAME | the verdict |
| U at delta = 50 | Q | WINS, DOMINATES or TRADE | the verdict |
| client and server CPU per GB | R, Q | within the family's d80, lower at Q (one send per source, not two) | the family, reported |
| retransmits (`retx`) | Q | reported | readout |

**Scoring.** `offbulk_guard.py score` on the offbulk-v3 family, both stages scored. A `VOID-*` row is replaced once (cap 4 per stage); a stage still void after replacement is rerun, not scored. The slow leg's tail on Q is reported whatever the verdict says.

## 4. Host checks that already ran (not VM time)

- Branch CI green at 6898f4d3: unit tests, `hint_deny_list` (DEBT_COUNT_MAX 8 to 6), `rho_deny_list`.
- Sim identity: Bulk and Auto cells byte-identical against main; Realtime moves as stated in 0 (`sim_truth`, `sim_resend_rules`).
- Tools tests (this registration's `test_offbulk_dupsend.py`, the stub cases `dupsend-rehearse` and `dupsend-full`, `test_dupsend_share.py`) run on the host, the Linux-only ones in Docker, before the freeze.

## 5. Budget (under 5 h)

| part | rows | worst seconds |
|---|---|---|
| R | 24 | 24 x 150 = 3 600 |
| Q | 24 | 24 x 150 = 3 600 |
| replaced slots (cap 4 per stage) | 12 | 1 800 |
| seat checks, rehearsal | | 1 400 |
| **worst case** | | **10 400 s = 2.9 h** |

Typical about 1.6 h. `LD_HARD` = launch + 4.5 h (16 200 s, the registered offset).

## 6. Owner lines this registration cannot decide

- A TRADE on Q (goodput and RTT win, slow-leg queue or delay rail broken): merge or not is the owner's.
- The share witness reads egress datagrams, not source symbols; a per-path source counter in the engine would make it exact (a separate change).

## 7. Registration block (form 9.1)

Harness notes. No law gauge and no row-witness token: the mechanism witness is the seat string (B has the send's message, C does not) and the reported slow-leg share. Rows carry no rho flag (`RWM_C_RELIABLE=0` on both arms) and the stage's rho = 1 echo rule applies. The merge rule is the host script `c2_merge.py` (L3: every C row completes) plus the verdict above.

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: retire-dup-send (Realtime sends no duplicate source on a second path; always on, ledger S08); fixes: rate-hint-dup-send; ledger rows: S08; default-off arm: no
- BASE: main b7671e9f67b5362c4d4d295f980da0ba5e1b74f7; CAND: 6898f4d33e989d71a71a145268297586c7596afc; engine tree: (at the rehearsal)
- Changed law: net/emit_source.rs (the Realtime redundant source send is deleted)
- Law gauge: none (the witness is the seat string and the slow leg share, under Row witnesses)
- Arm env: B RWM_C_RELIABLE=0 | C RWM_C_RELIABLE=0
- Bounds in the closure: none
- Stages: core R, Q
- Headroom (rule 16): not claimed
- Trade clauses: none
- Decision readouts: R/c2-100 coded_share=none inorder_delay=none goodput=none; Q/c8-100 coded_share=none inorder_delay=none goodput=none
- Absolute clauses: held cells at this date as the form; fixes an owed input? no
- Predictions: section 3
- Sessions: 1 = R, Q (replacements 4, hard 4.5)
- Seat strings: BASE need failed to send redundant source symbol | CAND forbid failed to send redundant source symbol
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 2961
