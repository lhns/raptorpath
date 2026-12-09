# VM guard: Startup's full-bandwidth test skipped inside ProbeRtt (C2), registration

One change per session (CLAUDE.md, 2026-12-08). Form: `guard-offbulk.md` (offbulk-v2), law variant, one candidate, as `reg-inflight-main.md`.
The other worker's C1 (`RWM_BBRRS_IDLE_RESTART`) runs on the other VM; the two do not share an input in this session.
Status: DRAFT until the tag `c2-frozen`; no VM contact before it.

## 0. Short answer

- **Change.** `RWM_BBRRS_PROBERTT_NOFULL` (code on main since `cpu-main2`, default off) is **on by default** in CAND; `=0` restores the old rule. Nothing else differs: CAND adds the gauge below, which no decision reads.
- **Arms.** B = main `c35ba0db` (switch off); C = the engine commit `e9efeb08` on main (switch on, `qnfs=` printed). Only C against B; 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7314`.
- **Scored:** its gauge `qnfs=` acting (ACTS); the family as a no-regression check; the owner's merge rule (§5): merge unless refuted, four promotion lines. No outcome is claimed (§3).
- **Budget:** session worst 14 470 s (4.0 h), `LD_HARD` launch + 4.5 h (16 200 s); rehearsal: the plan's own minimum 4 500 s, plus the two seat builds (about 15 min) and the tools tests (about 55 min); `LD_HARD` launch + 9 900 s (as `reg-inflight-main.md`).

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3` | B |
| CAND | branch `c2`, engine commit `e9efeb085212dcad591eb2d2303f720bc961f3eb` (main + the gauge + the default; the commits after it on the branch touch `tools/l1` and docs only) | C |

- Engine diff against main: `raptorpath/src/transport/bbr_rs.rs` (the `nofull_skips` counter, the `Qcc.qnfs` field and token, the default `true`) and its tests. No decision reads the counter.
- Commit line: `binid: expected-change` (the default and the `[QCC]` token). The release binary is changed by design.
- Seat strings: CAND must print `qnfs=` (on every `[QCC]` path block); BASE must not. Both builds are made on the VM in fresh target dirs (the rehearsal builds them from the pinned trees and records the shas).
- Env on every row: `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`; the shipped default machine (`bbr_rs` and the gate, no pin); every default-off arm scrubbed. **No `RWM_BBRRS_PROBERTT_NOFULL` on any row**: the arms differ by the binary alone.

## 2. The change

`bbr_rs.rs` (`on_ack_event`): `nofull = switch && mode == ProbeRtt`; `if is_round_start && !is_at_full_bandwidth && !nofull { check_if_full_bw_reached(..) }`.
Rounds taken inside ProbeRtt run at ProbeRtt's window, so flat measured bandwidth there is not evidence of a full pipe. With the switch off, a leg still in Startup that enters ProbeRtt (its min filter expired before Startup ended) can count three flat ProbeRtt rounds, set full bandwidth, and exit ProbeRtt straight to ProbeBw without a Drain. The unit tests bound both sides (`probe_rtt_rounds_do_not_set_full_bandwidth_and_startup_resumes`, `without_probe_rtt_nofull_flat_probe_rtt_rounds_end_startup`). The switch can only act on a leg that is still in Startup when ProbeRtt begins: the first ProbeRtt follows a 10 s min-filter expiry, and a c2 leg (100 Mbit, 15 ms) normally leaves Startup in its first RTTs. **The VM gauge may therefore read 0 on every row** (§3).

## 3. Gauge, prediction, clauses

| reading | cells | prediction | decides |
|---|---|---|---|
| `qnfs=` (round starts whose full-bandwidth test was skipped; the sum over paths on the last `[QCC]` tick), C against B (B has no gauge: its reading is 0 by construction, one-sided up, ACTS at p <= 0.05/k, k = 2) | A c2, M c2 | **> 0 on the C rows** (sim, switch on: `qnfs` 2-7 per path at Bulk and Auto, 0 at Realtime; the sim's legs stay in Startup, a known sim limit, so the VM count may be lower or 0) | ACTS; without it `GUARD-BLIND` (reported, not a refutation; `reg-batch2 §open 3`: merge on the unit tests) |
| the family (form §3.2: A c2, R, M goodput, both CPUs, in-order delay; P wire overhead; A c8 a veto if held, else scored) | all | no regression: no outcome is claimed | the family p, one-sided, as the form |
| decision readouts (coded share, in-order delay; two-sided at 0.05/k, k = the scored cells) | A c2, A c8, R, P, M | none | `HOLD-UNPREDICTED` on any move (reported to the owner; not a refutation) |
| absolute clauses (T-loss, T-complete, A1, A2, A8 as the form) | all | in band | as the form |

- No outcome is predicted: where the switch acts it prevents an early Startup exit, which the sim reads as unchanged completion time (the screen of `batch2-registration.md` §5.3 is the only host evidence). A moved outcome is therefore a finding, scored by the family one-sided and read by the owner.
- **Rule 18 / the clamp rule:** the change adds no clamp; the existing gauges at its cells are unchanged.
- **Bulk stage (G):** plan 41d at its four cells, B against C (the 41d rule); `qnfs` is read there too and reported.

## 4. Stages and cells (form §2; n and row lengths unchanged)

| stage | cell | arms | n | session |
|---|---|---|---|---|
| G | plan 41d (Bulk: c1s-400, c1d-400, c2-100, c8-100) | B, C | 12 per cell | 1 |
| A | c2-100, c8-100, Auto, rho = 1, 600 MB, timeout 200 s | B, C | 12 | 1 |
| R | c2-100, Realtime, rho = 1, 100 MB, timeout 150 s | B, C | 12 | 1 |
| P | c2-100, Auto, paced 70 Mbit/s, rho = 1 | B, C | 12 | 1 |
| M | c2-100, `RWM_DELTA=0.05`, rho = 1, 600 MB | B, C | 12 | 1 |

The core is A, R, P, M plus G (form: a law-variant change always runs them); there is no extension (E, C stages are not claimed: the switch does not touch rho < 1 or the presets' continuity).

## 5. Merge rule and promotion lines (owner, 2026-12-09: merge unless refuted)

`c2_merge.py` (host side, `tools/l1`) reads the guard's verdict line and the stage ledgers and prints:

```
PROMOTION L1 client CPU per GB, median C/B, at every scored cell (A c2, A c8, R c2, P c2, M c2): each <= 1.12
PROMOTION L2 Realtime goodput, median C/B at R c2: >= 0.95
PROMOTION L3 every C row completes (LIVE, no dnf, rc 0; voids replaced as the form)
PROMOTION L4 no C row below 0.5 x B's median goodput at its cell
MERGE-RULE c2=MERGE | NO-MERGE
```

- **MERGE** iff no line is REFUTED: no L1-L4 line fails, and the guard verdict is not `FAIL`, `ABS-FAIL` or `HOLD-CONFIRM` (a family p <= 0.05 waits for the form's confirmation run; the coordinator decides whether to run it).
- **Not blocking (reported):** `GUARD-BLIND` (the gauge silent on every cell), `HOLD-UNPREDICTED`, `NEEDS-MORE`, any NOT SHOWN or UNKNOWN reading.
- This is a host script over the session's ledgers; no run depends on it. The merge itself stays the coordinator's (`No merge to main` in this session's brief).

## 6. Budget (form §7 row times; as `reg-inflight-main.md` session 1)

| session | content | worst (s) | `LD_HARD` |
|---|---|---|---|
| R | the two builds (about 15 min), one smoke row per (stage, arm), seat strings, tools tests (about 55 min); the plan's minimum 4 500 s | 9 900 | launch + 9 900 s (2.75 h) |
| 1 | installs 260; G 2 930; A 48 x 80 = 3 840; R 24 x 30 = 720; P 24 x 75 = 1 800; M 24 x 80 = 1 920; replacements 5 x 600 | **14 470 (4.0 h)** | launch + 4.5 h |

## 7. Launch (VM worker)

1. Upload the tag's harness tree and the two seat source trees (main `c35ba0db`, engine `e9efeb08`).
2. Rehearsal: `LD_PLAN=offbulk-1 LD_REHEARSE=1 LD_OB_REG=<this doc> LD_PIN_BASE=c35ba0db... LD_PIN_CAND=e9efeb08...`, seats provisioned at `seats/BASE` and `seats/CAND` with their COMMIT files; it builds both and records the shas (`BINSHA.txt`, `AMENDMENT-OB.txt`). `LD_HARD` = launch + 9 900 s.
3. Session: `LD_PLAN=offbulk-1 LD_RUN_OBR=<rehearsal run dir> LD_OB_REG=<this doc>`, the pins, `LD_BIN_PREBUILT_{BASE,CAND}` from the rehearsal's `binsob` and the recorded shas, `LD_PRIOR_TOOLS` = the rehearsal run. `LD_HARD` = launch + 16 200 s. No `RWM_*` env.
4. Host: `offbulk_guard.py score` over the pulled run dir with `--g` (the G stage's `g.json`), then `c2_merge.py`.

## 8. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: c2-probertt-nofull; fixes: none; ledger rows: none; default-off arm: no
- BASE: main c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3; CAND: e9efeb085212dcad591eb2d2303f720bc961f3eb; engine tree: (at the rehearsal)
- Changed law: transport/bbr_rs.rs::BbrRs::on_ack_event (Startup full-bandwidth test skipped inside ProbeRtt)
- Law gauge: token qnfs= ran > 0 direction up; ACTS cells A/c2-100, M/c2-100; BASE reading if the law is new 0
- Bounds in the closure: none
- Stages: core A, R, P, M
- Headroom (rule 16): not claimed (no outcome moves by design)
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=none inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Absolute clauses: held cells at this date A/c8-100 (E06) if its rows read out of band (else scored); fixes an owed input? none
- Predictions: section 3
- Sessions: 1 = G, A, R, P, M (replacements 5, hard 4.5)
- Seat strings: BASE forbid qnfs= | CAND need qnfs=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7314

## 9. Known limits and owed

- The VM gauge may read 0 (§2): `GUARD-BLIND`, reported. The sim's `qnfs` evidence and the unit tests stand for the mechanism.
- Owed before the merge (the coordinator's, not this session's): the paper derivation of the rule (FORMULA-FIRST LAWS) and the roadmap move.
- `reg-inflight-main.md` carries the same block and harness; this registration adds only the gauge reader (`s_offbulk.py` reads a member token as the law gauge), a `;`-terminated `ACTS cells` / `BASE reading` parse, and `c2_merge.py`.
