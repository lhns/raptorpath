# VM guard: the sender CPU work on main after the cleanup (registration, 2026-12-08)

**Base:** main `d7fb6f6d`, which holds the cleanup (`reg-cleanup-a.md`), the rejoin work, T-send and the in-flight fix. Branch `cpu-main`: 11 engine commits on that main (the sender CPU work and the switch code, rebased from `vm-cleanup`; the persistent packer `Sleep` stays out). Order: change 3 of `vm-guards-after-flip.md`.

One change per session (CLAUDE.md, 2026-12-08). Form: `guard-offbulk.md` (offbulk-v2), **identity variant** (§3.5) for decisions, with the CPU clauses read one-sided because CPU is what this change should move. Plan and order: `vm-guards-after-flip.md`.

**Status: registered at the freeze commit (tag `cpu-frozen`).** No VM contact before it. Any change from here is an amendment committed before the session.

## 0. Short answer

- **Arms.** B = main; K = `cpu-main` (main plus the sender CPU work, every default-off switch off). 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7414`.
- **What it should move:** CPU (`cpu_cli/GB`, `cpu_srv/GB`) down or equal, read with diagnostics on (the core stages) and off (stage D). **Scored:** CPU one-sided (K worse fails); every other family clause and coded share two-sided (identity of decisions and outcomes).
- **Witness of identity (host, required beside the rows):** `batch2-registration.md` §2 re-run on main (§2 here).
- **Stages:** core A (c2, c8), R, P, M; D (A c2, diagnostics off); G (41d). No law gauge (identity variant). One session.
- **Budget:** at most 5 h per session (owner): worst **16 390 s (4.55 h)**, `LD_HARD` launch + 4.75 h; rehearsal 9 340 s.

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `d7fb6f6dfa98f22da678f8a33459f669cd3c82d2` | B |
| KCPU | branch `cpu-main` (`c1d9f17e04f9d1bdbcf5b5da825e8747d3b35c94`, 11 commits on main) | K (the harness labels it CAND) |

- Seat strings: KCPU echoes the five switch names at 0 (`RWM_FATE_SPAN=0` in `[GATES]`); BASE does not know them.
- Arm env: none beyond the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`); stage D runs `LD_DIAGS=off` on both arms. The five switches are scrubbed on every row.

## 2. Host identity on main

Recipe as `reg-cleanup-a.md` §2. `vm-cleanup` (`8d61bb96` binary, segment A plus this change) against `vm-cleanup-a` (`ebbc7e99`): Bulk **10 / 10**, Auto **10 / 10**, Realtime **50 / 50** identical. The persistent packer `Sleep` of `98812e89` moved Realtime decisions and is out of this change (`batch2-registration.md` §2.1).

## 3. Clauses and predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| `cpu_cli/GB`, `cpu_srv/GB`, K against B, one-sided (K worse) | A c2, R, P, M (diagnostics on); D (off) | `cpu_cli/GB` K/B ≤ 1.00 (down; magnitude not claimed); `cpu_srv/GB` K/B in [0.97, 1.03] | in the family, one-sided; D: FIRED if r − 1 > max(0.03, q) (§3.6 item 3), a fail |
| goodput, in-order delay, wire overhead (P), coded share, two-sided | A c2, R, P, M | identical | identity family (§3.5); a move reads `NOT-IDENTICAL` |
| A c8 (held veto) | A c8 | identical | veto, as the form |
| G (41d) | Bulk | identical | 41d's rule |

- **The form's §3.5 reads any CPU difference as `NOT-IDENTICAL`.** This registration takes CPU out of the two-sided family and scores it one-sided, because a CPU drop is the change's purpose; a CPU rise still fails. That is a stated deviation for the owner (§6).
- The sim seed draw (§2) has no VM counterpart: in a release build the deleted gain-cycle RNG was OS-seeded and fed only `pacing_rate`, which quinn reads for qlog only.

## 4. Stages and budget (form §7 row times; n and row lengths unchanged)

| stage | cell | arms | n | rows × s |
|---|---|---|---|---|
| G | plan 41d | B, K | 12 per cell | 2 930 |
| A | c2-100, c8-100, Auto, 600 MB | B, K | 12 | 48 × 80 = 3 840 |
| R | c2-100, Realtime, 100 MB | B, K | 12 | 24 × 30 = 720 |
| P | c2-100, Auto, paced 70 | B, K | 12 | 24 × 75 = 1 800 |
| M | c2-100, `RWM_DELTA=0.05` | B, K | 12 | 24 × 80 = 1 920 |
| D | c2-100, Auto, 600 MB, diagnostics off | B, K | 12 | 24 × 80 = 1 920 |
| | installs 260; replacements 5 × 600 = 3 000 | | | |
| **session** | | | | **16 390 s (4.55 h)**, `LD_HARD` launch + 4.75 h |

The owner's cap is 5 h per session: one session, G inside it.

## 5. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: cpu-main (the sender-fixes CPU work and the default-off switch code; switches off); fixes: none; ledger rows: none; default-off arm: no
- BASE: main d7fb6f6dfa98f22da678f8a33459f669cd3c82d2; CAND: c1d9f17e04f9d1bdbcf5b5da825e8747d3b35c94; engine tree: (at the rehearsal)
- Stages: core A, R, P, M; registration stage D (A c2 cell, diagnostics off)
- One-sided clauses: cpu_cli/GB, cpu_srv/GB (K worse)
- Trade clauses: none
- Predictions: section 3
- Sessions: 1 = G, A, R, P, M, D (replacements 5, hard 4.75)
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7414

## 6. Owed before the registration commit

1. Owner: the one-sided CPU clauses inside an identity variant (§3), and the 4.75 h `LD_HARD` (or G split out).
2. Harness: identity variant with a one-sided clause set, single candidate (K), stage D on the identity variant.
3. Pins at the rehearsal.
