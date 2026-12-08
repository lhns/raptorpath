# VM guard: the zero-behaviour cleanup (segment A) on main (registration DRAFT, 2026-12-08)

One change per session (CLAUDE.md, 2026-12-08). Form: `guard-offbulk.md` (offbulk-v2), **identity variant** (§3.5). Order: `vm-guards-after-flip.md` (first).

**Status: DRAFT, not registered.** No VM contact.

## 0. Short answer

- **Change.** Branch `vm-cleanup-a`: 30 commits on main, all claimed zero behaviour.
  - `bbr-gate-cleanup` without its three switches: bbr_rs splits (test machinery and unit tests into child modules), deletion of the inert pacing gain cycle and constant-held fields, `on_end_acks` split into steps; the gate's law code moved into `hoff_gate.rs`, one `decide()`, a reused p99 buffer, per-path state in a `Vec`; io_owner's counter line layout, `qwin` stored only on change, one timer deadline for the shim and the republish timer (and a refused shim send counted in `dropped`), `LinePad` as a zero-size marker.
  - `recv-cleanup`'s refactors: the receiver diag moved out of `run_receiver`, one repair-header parser, the eta / lat books, the store-cap tally, the request arm (A)'s timer (arm default off), `slice_ref` delivery, the reorder ring. **Not** the reorder span bound (it wedges ρ < 1 after an outage; `batch2-registration.md` §13).
- **Arms.** B = main; K = `vm-cleanup-a`. 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7515`.
- **Scored:** decisions and outcomes identical (the identity family two-sided, coded share included); CPU (`cpu_cli/GB`, `cpu_srv/GB`) one-sided (K worse fails; a drop is allowed). No law gauge.
- **Witness of identity (host):** §2.
- **Stages:** core A (c2, c8), R, P, M; G (41d). One session, worst **14 470 s (4.0 h)**, `LD_HARD` launch + 4.5 h; rehearsal 9 340 s.

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `12c2f850` | B |
| CAND | `vm-cleanup-a` (`c6432067` today) | K |

- Release binary: changed (code moved; `binid: expected-change` lines on the commits).
- Env: the form's on every row; the shipped default machine; default-off arms scrubbed.

## 2. Host identity on main

Recipe as `batch2-registration.md` §2 (the `idre` recipe: fixed `sim_full_store` harness, fresh target volume per commit, raw client `c.log`, c8-100, W256 and W304). `sim_rejoin` does not exist on main. Binaries: main `68b17a16`, `vm-cleanup-a` `ebbc7e99`, probe `vm-cleanup-a` + one line `let _ = crate::clock::std_rng();` (not for merge).

| comparison | Bulk | Auto | Realtime |
|---|---|---|---|
| `vm-cleanup-a` v main | 0 / 10 | 0 / 10 | **17 / 17** identical (seeds 301-325 running; rows read so far) |
| probe v main | **10 / 10** | **10 / 10** | |

- The Bulk and Auto differences are the sim's seed stream only: `cc2aa727` deleted `BbrRs`'s gain-cycle RNG, whose construction drew from the sim's seeded stream (`clock::std_rng`, `clock.rs:77`), so every later draw shifts. Restoring that one draw makes every Bulk and Auto row identical (seeds 301-305, W256 and W304). In a release build that RNG was OS-seeded and fed only `metrics().pacing_rate`, which quinn reads for qlog only.
- Realtime is byte-identical without the probe.

## 3. Clauses and predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| goodput, in-order delay, wire overhead (P), coded share; two-sided | A c2, R, P, M | identical | identity family; a move reads `NOT-IDENTICAL` |
| `cpu_cli/GB`, `cpu_srv/GB`; one-sided (K worse) | A c2, R, P, M | K/B ≤ 1.00 | in the family, one-sided |
| A c8 (held veto) | A c8 | identical | veto |
| G (41d) | Bulk | identical | 41d's rule |

The form's §3.5 reads any CPU difference as `NOT-IDENTICAL`; this registration scores CPU one-sided, since moved hot-path code may legitimately cost less. A CPU rise still fails. Stated for the owner.

## 4. Budget (form §7 row times; n and row lengths unchanged)

| piece | seconds |
|---|---|
| installs | 260 |
| G (41d) | 2 930 |
| A (c2, c8): 48 × 80 | 3 840 |
| R: 24 × 30 | 720 |
| P: 24 × 75 | 1 800 |
| M: 24 × 80 | 1 920 |
| replacements, 5 × 600 | 3 000 |
| **session, worst** | **14 470 (4.0 h)**, `LD_HARD` launch + 4.5 h |

## 5. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: vm-cleanup-a (bbr-gate-cleanup and recv-cleanup refactors, zero behaviour); fixes: none; ledger rows: none; default-off arm: no
- BASE: main 376ea33c8c80e327207e91d7e91adf2aebb0a6af; CAND: c64320670ce28c9f14d25fc1ea8e6a13ad1e9f7b; engine tree: (at the rehearsal)
- Stages: core A, R, P, M
- One-sided clauses: cpu_cli/GB, cpu_srv/GB (K worse)
- Trade clauses: none
- Predictions: section 3
- Sessions: 1 = G, A, R, P, M (replacements 5, hard 4.5)
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7515

## 6. Owed before the registration commit

1. Owner: CPU one-sided inside the identity variant.
2. Pins at the rehearsal.
