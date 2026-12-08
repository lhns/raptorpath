# VM guard: the zero-behaviour cleanup (segment A) on main (registration FROZEN, 2026-12-08)

One change per session (CLAUDE.md, 2026-12-08). Form: `guard-offbulk.md` (offbulk-v2), **identity variant** (§3.5). Order: `vm-guards-after-flip.md` (first).

**Status: FROZEN (2026-12-08), after review `rvb2` and its fixes.** No VM contact before this commit. Any change from here is an amendment committed before the session.

## 0. Short answer

- **Change.** Branch `vm-cleanup-a`: 30 commits on main, all claimed zero behaviour.
  - `bbr-gate-cleanup` without its three switches: bbr_rs splits (test machinery and unit tests into child modules), deletion of the inert pacing gain cycle and constant-held fields, `on_end_acks` split into steps; the gate's law code moved into `hoff_gate.rs`, one `decide()`, a reused p99 buffer, per-path state in a `Vec`; io_owner's counter line layout, `qwin` stored only on change, one timer deadline for the shim and the republish timer (and a refused shim send counted in `dropped`), `LinePad` as a zero-size marker.
  - `recv-cleanup`'s refactors: the receiver diag moved out of `run_receiver`, one repair-header parser, the eta / lat books, the store-cap tally, the request arm (A)'s timer (arm default off), `slice_ref` delivery, the reorder ring. **Not** the reorder span bound (it wedges ρ < 1 after an outage; `batch2-registration.md` §13).
- **Arms.** B = main; K = `vm-cleanup-a`. 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7515`.
- **Scored:** decisions and outcomes identical (the identity family two-sided, coded share included); CPU (`cpu_cli/GB`, `cpu_srv/GB`) one-sided (K worse fails; a drop is allowed). No law gauge.
- **Witness of identity (host):** §2.
- **Stages:** core A (c2, c8), R, P, M; G (41d). One session, worst **14 470 s (4.0 h)**, `LD_HARD` launch + 4.5 h; rehearsal 9 340 s, `LD_HARD` launch + 2.75 h (9 900 s).

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `e0c585c7` | B |
| CAND | branch `cleanup-a` (`70a0bb14`, 30 commits on main `e0c585c7`) | K (the harness labels it arm C on seat CAND) |

- Release binary: changed (code moved; `binid: expected-change` lines on the commits).
- Env: the form's on every row; the shipped default machine; default-off arms scrubbed.

## 2. Host identity on main

Recipe as `batch2-registration.md` §2 (the `idre` recipe: fixed `sim_full_store` harness, fresh target volume per commit, raw client `c.log`, c8-100, W256 and W304). `sim_rejoin` does not exist on main. Binaries: main `68b17a16`, `vm-cleanup-a` `ebbc7e99`, probe `vm-cleanup-a` + one line `let _ = crate::clock::std_rng();` (not for merge).

| comparison | Bulk | Auto | Realtime |
|---|---|---|---|
| `vm-cleanup-a` v main | 0 / 10 | 0 / 10 | **50 / 50** identical |
| probe v main | **10 / 10** | **10 / 10** | |

- The Bulk and Auto differences are the sim's seed stream only: `18a249d0` (`bce6a970` before the rebase onto `e0c585c7`; `66564122` on the source branch) deleted `BbrRs`'s gain-cycle RNG, whose construction drew from the sim's seeded stream (`clock::std_rng`, `clock.rs:77`), so every later draw shifts. Restoring that one draw makes every Bulk and Auto row identical (seeds 301-305, W256 and W304). In a release build that RNG was OS-seeded and fed only `metrics().pacing_rate`, which quinn reads for qlog only.
- **ρ < 1 trace identity (review rvb2, blocker A1).** The branch changes code that runs only at ρ < 1 (the receiver's hold expiry folded into `expire_hold!`, the reorder buffer's expiry on its insertion log, `WindowDelivery::offer`). Host recipe: every sim test file with a ρ < 1 cell on main (`sim_cross_os` with `reliable: false`, `sim_mixed_rho` with `reliable: None`, `sim_account_clean_link`, `sim_d_frozen`, `sim_shed_reach`), built for main `e0c585c7`, for `cleanup-a` and for the probe, each in a fresh Docker volume; each scenario's whole child log and packet trace written out by a dump hook added to `sim_support::run` identically in all three trees (host only, not committed); `sim_cross_os` also writes its own `SIM_XOS_OUT` traces. All 18 non-ignored tests pass on all three builds (5 ignored measurement tests not run).

| comparison | ρ < 1 rows | ρ = 1 rows |
|---|---|---|
| `cleanup-a` v main, packet traces (`sim_cross_os`, 5 Realtime scenarios) | **5 / 5 byte-identical** | `auto_1path` identical, `auto_2path` differs |
| `cleanup-a` v main, child logs (11 ρ < 1 scenario rows of the five files, 6 `sim_cross_os` logs) | **16 / 16 identical** with the gauge-only lines removed (below) | 2 of 4 differ |
| probe v main, same reading | 16 / 16 | **4 / 4**, and `auto_2path`'s trace identical |

The lines removed are segment A's own gauge changes, none read by a decision: `[HOFF]` (the held τ ages, `2b1cc111`), `[LAT]` (a duplicate arrival keeps the first copy, `5d772b62`'s counter), `[WIDLE]` (its first window starts at the run start, `396947fb`), `[SHEDH]` (`evals` and `dial` count fewer evaluations because the hold block now runs only while an expirable entry is buffered, `add1b116`), and the test-seams `[TSEAM] ev=frontier` witness (one print per 100 ms shared by every reorder buffer in the process, so which buffer's timeout it prints depends on call order; the in-order fast path added a call site; not compiled into a release build). Every other line, and every packet trace, is byte-identical at ρ < 1 without the probe; the ρ = 1 differences are the seed draw, removed by the probe.
- **Why Realtime is immune.** After construction the sim's seeded stream (`clock::next_u64`) is drawn only by placement's sampled picks (`clock::random_f64` in `Scheduler::place_symbol`, `place_symbol_among` and `place_repair_spare_path`), and the sender calls those only on the reliable arm (`emit_source.rs`: `if pol.reliable { place_first_send_symbol } else { place_first_send_best }`, the argmin; the repair placement sits inside `if pol.reliable`). The Realtime preset runs at ρ < 1, so its source and proactive-repair placement never draw; two other draw sites exist (the NACK copy loop's `place_symbol`, `net/mod.rs`, and the generation pipeline's repair placement, `sender_phases.rs`), and the 50 byte-identical Realtime rows show neither drew there. The shifted stream is never read, so Realtime is identical without the probe. Bulk and Auto run at ρ = 1 and sample every placement.

## 3. Clauses and predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| goodput, in-order delay, wire overhead (P), coded share; two-sided | A c2, R, P, M | identical | identity family; a move reads `NOT-IDENTICAL` |
| `cpu_cli/GB`, `cpu_srv/GB`; one-sided (K worse) | A c2, R, P, M | K/B ≤ 1.00 | in the family, one-sided |
| A c8 (a veto if its rows read held, else scored like A c2) | A c8 | identical | veto, or the identity family when scored |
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
- BASE: main e0c585c7cd841c7caa562d14ab5b4a3e5f62df4d; CAND: 70a0bb1488ea71ffe0bdae804a5f3e189b9bd300; engine tree: (at the rehearsal)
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
2. Pins: done (BASE and CAND above).

## 7. Accepted risk (review rvb2, note N1)

The coupled clauses (in-order delay, coded share, goodput) stay two-sided. A real CPU drop can move them: plan 69b's Z against B (a CPU-only difference, sim traces 28 of 28 identical) moved Realtime delay to 0.863 and coded share to 0.936 at p 0.0002. Such a move reads `NOT-IDENTICAL` here, with no owner-line exit in the identity variant. Accepted as registered: a NOT-IDENTICAL on those clauses holds the change for the owner.
