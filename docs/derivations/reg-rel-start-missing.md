# VM registration: start with a missing leg (rel-start-missing, one fix branch, identity variant)

Status: DRAFT until the tag `start-missing-frozen`; no VM contact before it. A VM worker freezes it (pins BASE to main's engine commit at that day, fills the engine tree at the rehearsal), then runs it. Form: `guard-offbulk.md` (offbulk-v2) section 3.5 (identity variant) and section 6.1 (fix branches: CAND = main + the fix against BASE = main, no switch). Pattern: `reg-fix-stack-2.md`. One change per session.

## 0. Short answer

- **Question.** The branch changes how a session starts (ADR-0089: both ends start at the first join plus T_a or when every leg has joined; a leg that has not joined is not live; one PSK opener; the symbol size admitted at every join). On every row of this session **all legs are up at the start**, so the claim is that nothing after the start moves: same traces, same goodput, same repair, same CPU.
- **Arms.** B = main `fc5de478f8a11d0c05adea97de4a070b5e39d319` (pinned at the freeze), C = `rel-start-missing` merged with that main, `f5eea3a0b22816f76ed98bed493fdbc21aa868d7` (engine tree unchanged since `a91348f0`; later commits are docs and the roadmap). 12 + 12 per cell, seeds 42 and 7 (confirmation 43 and 8).
- **The bar** (CLAUDE.md fix branches): the host tests that fail without the fix (done: sim rows, transport, loopback, binary; kernel-TUN check in a privileged container), the gauge firing on the VM rows (section 3), and no regression against main (the identity guard, section 4).
- **Stages.** Core A (c2, c8), R, P, M; no G (Bulk 41d): the change touches no Bulk-only path and Bulk rows cannot see a start-rule difference more than the others do; no extension (the change reads no delta, rho or eviction). Worst case 11 540 s (3.2 h), `LD_HARD` launch + 4.5 h.
- **Verdict.** `IDENTICAL` (identity variant) with the absolute clauses and the precedence of section 4.4. Scored with the two-sided family and the gauge; U at delta `SAME` or better at every stage and the rails clean.

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `fc5de478f8a11d0c05adea97de4a070b5e39d319` (the head at the freeze; the draft's pin was `07856aea`) | B |
| CAND | `rel-start-missing` merged with main, `f5eea3a0b22816f76ed98bed493fdbc21aa868d7` (the engine diff against main is the branch's own: changed lines md5 67c9c875... before and after the merge) | C |

- The release binary changes by design (`binid: expected-change start with a missing leg (ADR-0089)` on the engine commits).
- **Seat strings.** CAND must hold `[START] join side=` (the readout's literal, in `transport/io_owner.rs::first_generation`); BASE must not. This uses the harness's existing `Seat strings:` verb; no new token.
- Env on every row: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`); the shipped default machine.

## 2. What the change touches on an all-up row

At the start only: the client dials in index order, each leg after the previous leg joined (as before); `run_impl`'s wait ends at the last join (as before); the server issues every accept at once (before: after the previous leg joined; no trace moved in the sim); the release timer, the opener slot, `admit_size` and the `[START]` readouts are added; `HsTxSocket::poll_recv` loads one relaxed flag per receive batch until the join, and nothing after it. The sim shows byte-identical socket traces for the preset cells (30 files), the cross-OS scenarios, the rt dumps and every existing `sim_rejoin` row (66 logs), apart from the `[START]` lines.

## 3. Gauge and witness

| reading | arms | prediction |
|---|---|---|
| the client's `[START] side=c t_ms=<n> joined=0,1 unjoined=-` (and `joined=0,1,..` at c8) with every `[START] join side=c` at `attempts=1` | C | on **every** CAND row: no release, no redial, nothing unjoined. `ran` = 1 (`offbulk_b1.start_witness`, read by `ran-via start-join`) |
| the same lines | B | none printed (the readout is the change's own); the witness reads None and BASE is not voided (the member is `on C`) |
| `t_ms` of the start line | C | reported only: tens of ms (the legs' handshakes); a value near 2 000 would mean a leg was released |

A CAND row where the witness reads 0 (a leg released or unjoined) is `VOID-INERT`'s opposite: a real finding (a first handshake that heard nothing for T_a on the VM's path), reported with its `[START]` lines, not hidden. The server's `[START]` lines are in the stored logs and read the same.

## 4. Clauses and predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| the form's family, **two-sided** (goodput, CPU per GB, in-order delay; P wire overhead; coded share per scored pool) | A c2, A c8 (a veto if held, else scored), R, P, M | no difference | `IDENTICAL` / `NOT-IDENTICAL` |
| the gauge, `start-join` | every CAND row | 1 | member ACTS; a silent member is reported |
| decision readouts (coded share, in-order delay) | A c2, A c8, R, P, M | none | `HOLD-UNPREDICTED` on a move |
| U at delta | every stage | `SAME` (or better) | a `TRADE` or `WORSE` line is a finding |

No-regression scale (as `reg-fix-stack-2.md` section 4): goodput within about 0.5 % at A and M and about 2 % at c8 and R; in-order delay within 6 to 14 %; CPU within 5 to 20 %. Nothing finer is resolvable at 12 + 12.

**What would count as a difference.** CPU under DIAG is scored, so a per-datagram cost left armed after the join would show as client CPU per GB: the `poll_recv` flag is cleared at the join (`owner_body` after `dial_first`), measured in the kernel-TUN repeats (a) as 87.4 against 85.8 Mbit/s sender mean, 0 retransmissions on 12 of 12 runs.

## 5. Stages and budget (form section 7 row times; n and row lengths unchanged)

| piece | seconds |
|---|---|
| installs | 260 |
| A (c2, c8): 48 x 80 | 3 840 |
| R: 24 x 30 | 720 |
| P: 24 x 75 | 1 800 |
| M: 24 x 80 | 1 920 |
| replacements, 5 x 600 | 3 000 |
| **session, worst** | **11 540 (3.2 h)**, `LD_HARD` launch + 4.5 h |

Rehearsal: builds both seats on the VM, smokes every stage, checks the seat strings against both binaries (`strings raptorpath | grep "\[START\] join side="` must hit CAND only); worst case as `reg-fix-stack-2.md` amendment 1 (9 340 s).

## 6. Registration block (form section 9.1; parsed by `plan_offbulk.py`; the fixture `tools/l1/fixtures/offbulk/rel_start_missing_reg.md` is this block verbatim)

```
## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: rel-start-missing (ADR-0089, always on, no switch); fixes: none; ledger rows: none; default-off arm: no
- BASE: main fc5de478f8a11d0c05adea97de4a070b5e39d319; CAND: f5eea3a0b22816f76ed98bed493fdbc21aa868d7; engine tree: (at the rehearsal)
- Arms: B, C
- Batch members: start-join: token sj= ran-via start-join ran > 0 direction none on C cells A/c2-100, A/c8-100, R/c2-100, P/c2-100, M/c2-100 readouts A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=none inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Changed law: net/mod.rs::run_impl (the start rule), transport/io_owner.rs::dial_first and connect, transport/session.rs (opener, joins, admit_size); no steady-state law
- Bounds in the closure: none
- Stages: core A, R, P, M
- Headroom (rule 16): the form's stored figures (A c2 24 %, A c8 26 %, R c2 31 %); re-read on the session's B rows
- Trade clauses: none
- Absolute clauses: held cells at this date A/c8-100 (E06) if its rows read out of band (else scored); fixes an owed input? none
- Predictions: section 4
- Sessions: 1 = A, R, P, M (replacements 5, hard 4.5)
- Seat strings: BASE forbid [START] join side= | CAND need [START] join side=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 5151
```

## 7. Harness addition (this branch, tested)

`ran-via start-join` is a new "ran" witness (`plan_offbulk.parse_members`), read from the client log by `offbulk_b1.start_witness` and stored by `s_offbulk` as `row["law"]["sj~ran"]` and `row["start_witness"]`. Tests: `tools/l1/test_offbulk_b1.py` ("the start-join member parses", three `start_witness` readings: all-up ran, a release or an unjoined leg reads 0, BASE reads None). The other offbulk test files still pass (`test_plan_offbulk`, `test_s_offbulk`, `test_offbulk_batch`, `test_offbulk_b2`).

## 8. Known limits

- The VM rows are all-up: the change's *purpose* (a leg down at start) is not exercised here. That is VM step 4b (kernel TUN, a leg down at start, then up), the coordinator's, and the privileged-container check already run (cases a-f, `scratchpad/kt-keep`).
- The serial first-phase accept at the server (ADR-0089, "known limit kept") shows in the late-leg join time at a leg that was down; not on these rows.
