# VM check: main as a whole against main before the five merges, registration (reported, no merge decision)

Each fix was tested alone against a main that did not hold the others. Main now holds them together. Form: `guard-offbulk.md` (offbulk-v2), identity variant (as `reg-cleanup-cpu.md`), one candidate, as `reg-idle-restart.md` for the scoring. Nothing is merged on this reading: it is reported.
Status: DRAFT until the tag `mainwhole-frozen`; no VM contact before it.

## 0. Short answer

- **Arms.** B = main `c35ba0db` (after the sender CPU merge; before resend-same-rules, the three-fix stack, idle restart, the packer fix and cpuprof). C = github/main head `919c0e5c` (amendment 2; `7c363c1a` as frozen, `50c7628a` in amendment 1) (all five merged; the last commits since `d3ca5184` are roadmap only, so the engine is that of `148f1aab`).
- **Stages:** core A (c2, c8), R, P, M; Q (Realtime c8-100, as R); E, the one rho < 1 stage the harness has (§4). No G (Bulk), no TF: the Bulk and frame readings were taken by the single-change sessions.
- **Scored (reported):** the owner's four promotion lines L1-L4 and L5 (b-hat at P, as the idle session), `GUARD-U` per stage, T-loss, the family, E's T-complete. `MERGE-RULE` is printed by the script and means nothing here.
- **Budget:** session worst 14 420 s (4.0 h), `LD_HARD` launch + 4.75 h (17 100 s); rehearsal `LD_HARD` launch + 12 600 s; the seat builds and the tools tests as `reg-idle-restart.md` §7.

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3` (binary sha256 `930e037a...`, built for the idle session) | B |
| CAND | github/main `919c0e5ccd2261936d5b6f839ea4b4f3778d0990` (amendment 2; was `7c363c1a`, then `50c7628a`) | C |

- Env on every row: `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`; the shipped default machine; no other `RWM_*`.
- Seat strings: CAND prints `qidr=` on `[QCC]` (the idle restart is in it); BASE does not.

## 2. What differs between the arms

Resend judged by the same per-path rule as an original (`rsf=`); the window published after the inner `on_end_acks` (QWIN); Startup's plateau test skips ProbeRtt's rounds (NOFULL); the taper-cache refresh by count and age at every rho; the delivery-rate sampler restart after a drained pipe (`qidr`); one packer step emits at most one first send; the cpuprof seams (`frm` times the packer; off the hot path unless enabled). Every switch is gone from the code (always on). Sources: `scratchpad/switches/expectations.md` and the per-fix registrations.

## 3. Predictions (reported readings; none decides)

| reading | cells | prediction |
|---|---|---|
| goodput, in-order delay, client and server CPU per GB, wire overhead | A c2, A c8, M, P, R, Q | nothing resolvable per fix (goodput 0.2-0.6 %, delay 6-14 %, CPU 5-20 % at 12 + 12); the five together may reach the resolution at A and M (QWIN up 0-1 %, sim +0.55 %) |
| b-hat, the row maximum of `qbw` at P (L5) | P c2 | main's baseline 14.4-15.5 MB/s on the 12.5 MB/s link (K10); both arms inside 15.5; C may differ by NOFULL (it changes mode on 1-3 of 12 P rows) |
| `GUARD-U` per stage (U at the stage's delta, paper 9.1) | A, M, R, Q (P and E have no U) | class `SAME`; `SAME` or `WINS-PARTIAL` at A and M (QWIN) |
| `qidr=` | all | 0-6 per path at A, M, P; 20-38 at R, Q (sim); reported, not scored |
| T-loss (absolute) | all scored cells | in band 0.90..1.10, as the single-change sessions |
| E (rho < 1, Realtime, paced 35 Mbit/s) | E c2 | rows complete (T-complete); nothing else resolvable. The taper fix does not execute: the turn is 1 at `RWM_DELTA` unset, so the cache refreshes per symbol in both arms (expectations §5) |

A move outside these is a finding, reported, not a refutation.

## 4. Stages and cells

| stage | cell | arms | n | row price (s) |
|---|---|---|---|---|
| A | c2-100, c8-100, Auto, rho = 1, 600 MB, timeout 200 s | B, C | 12 | 80 |
| R | c2-100, Realtime, rho = 1, 100 MB, timeout 150 s | B, C | 12 | 30 |
| P | c2-100, Auto, paced 70 Mbit/s, rho = 1 | B, C | 12 | 75 |
| M | c2-100, `RWM_DELTA=0.05`, rho = 1, 600 MB | B, C | 12 | 80 |
| Q | c8-100, Realtime, rho = 1, 100 MB, timeout 150 s | B, C | 12 | 30 |
| E | c2-100, Realtime, `RWM_C_RELIABLE=0`, `RWM_PERF_RATE_MBIT=35`, 262.5 MB, timeout 75 s | B, C | 12 | 65 |

**rho < 1 coverage.** Stage E is the only rho < 1 stage in the harness: Realtime, one cell. There is none for Auto, so the Auto rho < 1 timeout-to-complete flip has no VM reading in this session, and none was built. E gives a VM reading of rho < 1 completing at the default machine, where the taper refresh is a no-op by construction.

## 5. Scoring

`tools/l1/c2_merge.py` prints PROMOTION L1-L5 (L1 CPU per GB, L2 Realtime goodput at R and Q, L3 completion, L4 the 0.5 floor, L5 b-hat at P), as for the idle session. They are reported against the owner's bounds; the MERGE-RULE line has no decision to make here. Host: `offbulk_guard.py score` with `A R P M Q E` and `--g` absent (no G stage), then `c2_merge.py`.

## 6. Budget (form §7 row times)

| piece | rows | seconds |
|---|---|---|
| installs | | 260 |
| A: 48 x 80 | 48 | 3 840 |
| R: 24 x 30 | 24 | 720 |
| Q: 24 x 30 | 24 | 720 |
| P: 24 x 75 | 24 | 1 800 |
| M: 24 x 80 | 24 | 1 920 |
| E: 24 x 65 | 24 | 1 560 |
| replacements (6 x 600) | | 3 600 |
| **session, worst** | 168 | **14 420 (4.0 h)**, `LD_HARD` launch + 4.75 h (17 100 s) |

## 7. Launch (VM worker)

As `reg-idle-restart.md` §7 with this document as `LD_OB_REG`, pins `c35ba0db` and `7c363c1a`, session `LD_HARD` launch + 17 100 s, rehearsal `LD_HARD` launch + 12 600 s, no `RWM_*` env.

## 8. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: main-whole (the five merged fixes together; reported); fixes: none; ledger rows: K10; default-off arm: no
- BASE: main c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3; CAND: 919c0e5ccd2261936d5b6f839ea4b4f3778d0990; engine tree: (at the rehearsal)
- Stages: core A, R, P, M, Q; extensions E
- Trade clauses: none
- Predictions: section 3
- Sessions: 1 = A, R, P, M, Q, E (replacements 6, hard 4.75)
- Seat strings: BASE forbid qidr= | CAND need qidr=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7519

## 9. Amendment 1 (2026-12-14: CAND moved to `50c7628a`; log text only)

Main gained `43690806` (hint config-branch retired): `raptorpath/src/net/mod.rs` prints the `RWM_UNIFIED` echo at every hint instead of Realtime only (bytes unchanged), and `tests/hint_deny_list.rs` drops a pin. No engine behaviour changes; `tools/l1` is byte-identical to the tag. The rehearsal of `mainwhole-frozen` (CAND `7c363c1a`) passed (all six stage smokes, tools tests, seat identity strings); the session runs CAND at `50c7628a` (binary built on the VM from that tree) with the rehearsal's tools tests reused. Pins: BASE `c35ba0db`, binary `930e037a`.

## 10. Amendment 2 (2026-12-14: CAND moved to main head `919c0e5c`; the session at `50c7628a` aborted at launch)

The launch at `50c7628a` aborted at 00:43Z with `ABORT-REHEARSAL-OB ... the rehearsal's commit 7c363c1a does not carry the registration's prefix 50c7628a; NOTHING WAS RUN`: a CAND pin must be the one the rehearsal recorded. Main then gained the fate-span fix (`77569e42`, merge of `fate-main`: a repair's fate set is its covered set, the switch deleted, `fsp` kept) and a test-only commit (`919c0e5c`). Engine diff `50c7628a..919c0e5c` is the fate-span fix only (`raptorpath/src/net/{emit_source,diag,mod,sender_policy}.rs`, test files); `tools/l1/lib.sh` differs by one line. The rehearsal is re-run at `919c0e5c` with a fresh build and the session follows it. The fate-span fix is a repair-placement change: it gets its VM reading through the same stages (A c8, Q and R carry repair), reported only. Pins: BASE `c35ba0db`, binary `930e037a`; CAND binary recorded by the rehearsal.
