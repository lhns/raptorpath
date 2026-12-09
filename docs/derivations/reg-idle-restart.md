# VM guard: the sampler restarts its pipe when the connection drained (idle restart, C1), registration

Bug-fix branch (CLAUDE.md, 2026-12-09: a fix branch, no switch, tested against main, then merged). Form: `guard-offbulk.md` (offbulk-v2), law variant, one candidate, as `reg-resend-same-rules.md`. Fix: `fix-idle-restart` (`0a921c80`: `RWM_BBRRS_IDLE_RESTART` and the old path deleted, the restart always on, `qidr` kept; `3a652a98`: the unit test and `lib.sh` only). Expectations: `scratchpad/switches/expectations.md` §3.
Status: DRAFT until the tag `idle-frozen`; no VM contact before it.

## 0. Short answer

- **Arms.** B = main `c35ba0db` (the sampler tests "send ring empty", false after the first ack: the first flight after an idle gap reads (gap + RTT) / RTT, an under-rate the raise-only max filter hides; the restart is off). C = branch `fix-idle-restart`, engine commit `3a652a98` (the restart always on). Only C against B; 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7316`.
- **Scored:** the gauge `qidr=` acting (ACTS) at the frame cell and at R; **b̂ (`qbw`, the row maximum) at P against main's own baseline** (§3); the family as a no-regression check; the owner's merge rule (§5).
- **Stages:** G, the core A, R, P, M, and one added cell: the frame cell TF f200p100 (Realtime, c2, rho = 1, a 200-symbol burst every 100 ms after a 70 000-symbol lead-in).
- **Budget:** session worst 16 030 s (4.45 h), `LD_HARD` launch + 4.75 h (17 100 s); rehearsal as `reg-resend-same-rules.md` (`LD_HARD` launch + 12 600 s).

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3` | B |
| CAND | branch `fix-idle-restart`, engine commit `3a652a98654814eb5b2c75e7e9564a76421716c5` (the branch's later commits on `idle-guard` touch `tools/l1` and docs only) | C |

- Engine diff against main: `raptorpath/src/transport/{bbr_rs,bbr_rs_overread,quic}.rs`, `gates.rs` (the switch's registry line) and the tests. The release binary differs by design; the switch is gone (`RWM_BBRRS_IDLE_RESTART` is read by no build).
- Seat strings: CAND must print `qidr=` on `[QCC]`; BASE must not (the gauge is on the fix branch only; the switch's code on main prints none). Built on the VM in fresh target dirs by the rehearsal.
- Env on every row: `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`; the shipped default machine; no other switch.

## 2. The change and its witness

`bbr_rs.rs`: the delivery-rate sampler restarts its send burst and delivery clock when the pipe drained (in-flight 0 at an ACK event's end), as BBR does at `packets_in_flight == 0`; the test was "send ring empty", false after the first ack. The witness `qidr=<n>` is the count of those restarts per path on `[QCC]` (summed over paths on the last tick; no decision reads it). B has no `qidr=`: **0 by construction**, since main's sampler never restarts there.

## 3. Prediction

| reading | cells | prediction | decides |
|---|---|---|---|
| `qidr=` (last `[QCC]` tick), C against B (B reads 0 by construction), one-sided up, ACTS at p <= 0.05/k, k = 2; "ran" = present (the token printed, a 0 is valid) | TF f200p100, R c2 | **about 180 per row at the frame cell** (one per frame; may read lower), **20-38 at R** (sim); 0-6 per path at A, M, P (start-up only: those pipes never drain) | ACTS; without it `GUARD-BLIND` (reported, not a refutation) |
| **b̂ over-read at P**: the row maximum of `qbw` (bytes/s, the maximum over ticks and paths), C against B, one-sided (C larger is worse) | P c2; TF f200p100 (reported) | **main's baseline is 14.4-15.5 MB/s on a 12.5 MB/s link (1.15-1.24 x C), all 12 stored P rows** (ledger K10); the fix does not act at P (pipe never drains), so C's medians equal B's within noise; the restart cannot over-read by itself: a first-flight sample is at most Delta / (m-hat + Delta / C) < C | L5 (§5): REFUTED iff C's median row maximum exceeds 1.24 x 12.5 MB/s = 15.5 MB/s |
| the family (form §3.2: A c2, A c8, R, M goodput, both CPUs, in-order delay; P wire overhead) | all | no regression: nothing resolvable (goodput 0.2-0.6 %, delay 6-14 %, CPU 5-20 %) | the family p, one-sided |
| decision readouts (two-sided at 0.05/k) | all | none | `HOLD-UNPREDICTED` on a move (reported) |
| TF f200p100: ProbeRtt entries and m-hat (`qrn`, `qrt_us`), in-order delay | TF | none resolvable (the lead-in saturates the link and sets b̂; app-limited samples are admitted only when they raise it) | reported |

## 4. Stages and cells (form §2)

| stage | cell | arms | n | row price (s) |
|---|---|---|---|---|
| G | plan 41d (Bulk: c1s-400, c1d-400, c2-100, c8-100) | B, C | 12 per cell | 2 930 for the stage |
| A | c2-100, c8-100, Auto, rho = 1, 600 MB, timeout 200 s | B, C | 12 | 80 |
| R | c2-100, Realtime, rho = 1, 100 MB, timeout 150 s | B, C | 12 | 30 |
| P | c2-100, Auto, paced 70 Mbit/s, rho = 1 | B, C | 12 | 75 |
| M | c2-100, `RWM_DELTA=0.05`, rho = 1, 600 MB | B, C | 12 | 80 |
| TF | f200p100: c2-100, Realtime, rho = 1, `RWM_PERF_BURST=200/100+70000` | B, C | 12 | 40 |

The frame cell is the 100 ms-period variant: a 200-symbol frame is about 7.9 ms at the link rate and the pipe empties between frames for certain, where the 33 ms variant (`f200`) may not drain (c2's path RTT is about 10 ms; expectations §0.2, §3).

## 5. Merge rule and promotion lines (owner: merge unless refuted)

`tools/l1/c2_merge.py` (host side) prints:
```
PROMOTION L1 client CPU per GB, median C/B at every scored cell <= 1.12
PROMOTION L2 Realtime goodput, median C/B at R c2 >= 0.95
PROMOTION L3 every C row completes
PROMOTION L4 no C row below 0.5 x B's median goodput at its cell
PROMOTION L5 b-hat at P: the median over C's rows of the row maximum of qbw <= 1.24 x the link (15.5 MB/s at c2's 12.5 MB/s); B's median, the ratio C/B and the one-sided rank-sum p printed beside
MERGE-RULE c2=MERGE | NO-MERGE
```
MERGE iff no line is REFUTED and the guard verdict is not `FAIL`, `ABS-FAIL` or `HOLD-CONFIRM`; `GUARD-BLIND`, `HOLD-UNPREDICTED`, `NEEDS-MORE` and unread readings are reported, not blocking. The `c2=` label of the script's last line is its historical name.

## 6. Budget (form §7 row times)

| piece | rows | seconds |
|---|---|---|
| installs | | 260 |
| G (plan 41d) | 96 | 2 930 |
| A: 48 x 80 | 48 | 3 840 |
| R: 24 x 30 | 24 | 720 |
| P: 24 x 75 | 24 | 1 800 |
| M: 24 x 80 | 24 | 1 920 |
| TF f200p100: 24 x 40 | 24 | 960 |
| replacements (6 x 600) | | 3 600 |
| **session, worst** | 240 | **16 030 (4.45 h)**, `LD_HARD` launch + 4.75 h (17 100 s) |

## 7. Launch (VM worker)

As `reg-resend-same-rules.md` §6 with this document as `LD_OB_REG`, pins `c35ba0db` and `3a652a98`, session `LD_HARD` launch + 17 100 s, rehearsal `LD_HARD` launch + 12 600 s. No `RWM_*` env. Host: `offbulk_guard.py score` with `--g`, then `c2_merge.py` with the `P` and `TF` ledgers.

## 8. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: idle-restart; fixes: C1; ledger rows: K10; default-off arm: no
- BASE: main c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3; CAND: 3a652a98654814eb5b2c75e7e9564a76421716c5; engine tree: (at the rehearsal)
- Changed law: transport/bbr_rs.rs::MaxBandwidth::note_idle (the delivery-rate sampler restarts when the pipe drained)
- Law gauge: token qidr= ran present direction up; ACTS cells TF/f200p100, R/c2-100; BASE reading if the law is new 0
- Bounds in the closure: none
- Stages: core A, R, P, M; registration stages TF (frame f200p100, C v B)
- Headroom (rule 16): not claimed (no outcome moves by design)
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=none inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Absolute clauses: held cells at this date A/c8-100 (E06) if its rows read out of band (else scored); fixes an owed input? none
- Predictions: section 3
- Sessions: 1 = G, A, R, P, M, TF (replacements 6, hard 4.75)
- Seat strings: BASE forbid qidr= | CAND need qidr=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7316

## 9. Known limits and owed

- The frame cell's drain depends on ack delay (expectations §7); the 100 ms period drains for certain, at the price of a longer row (about 25 s of data).
- b̂ is read as a row maximum, which includes start-up (the baseline is main's own); a shift smaller than the baseline's spread (14.4-15.5 MB/s) reads unresolved, and only a median above 15.5 MB/s refutes.
- Owed (the coordinator's): the paper sentence for the restart rule; ledger K10; the roadmap move.
