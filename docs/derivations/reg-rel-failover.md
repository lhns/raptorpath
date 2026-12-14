# VM registration (DRAFT, not frozen): the stalled-leg term, `rel-failover` (place-defect-auto-leg-dark)

Status: **DRAFT**, 2026-12-14. Not reviewed, not frozen, no VM contact. Release blocker H3 (`place-defect-auto-leg-dark`).

One change under test (`CLAUDE.md`, "One change per VM session"): the placement law's stalled-leg term (paper §5.7, "The stalled-leg term"). BASE = main, CAND = `rel-failover`. **Classification: a law change, not a fix branch.** It adds a term to the price (no new constant: its horizon is the existing tail-sweep clock), so per `CLAUDE.md` it is not stacked with fixes and gets its own session. It is always on, with no switch and no off path, like a fix branch, because there is nothing to compare it against on CAND.

## 1. The change and its law

```text
   E_i  =  (I_i / W_i)·s_i  +  (½ + ε̂_i)·ŵ_i  +  (a_i − τ_i)⁺
   a_i  =  age of leg i's oldest outstanding in-flight charge (0 when none)
   τ_i  =  max(2·s_i, 25 ms)        the tail-sweep clock per leg, without its 100 ms ceiling
```

The term is exactly 0 while a leg's releases keep pace and at idle, so rows without a stall price as on BASE. Provenance and shape: paper §5.7.

## 2. The defect and the prediction

- **Mechanism on BASE** (sim, `sim_rejoin`, c8 legs, N = 2, Auto, ρ = 1, 6 Mbit/s): a dark leg's RTTs freeze at their last value and its charges expire, so it prices as an idle leg at its best RTT. Resends go back onto it (93 of 117 in the first 10 s), the store stays full, and goodput stays below half the reachable rate until the dialler's death verdict (H after the acceptor's) plus the tail sweep's drain of the stranded window, one sequence per sweep.
- **Sim readings** (recovery = first instant from which goodput holds at least half of min(pre-outage rate, surviving leg's rate) for 3 s; `[DIAG]` resolution 0.25 s; Auto, seed 301 unless named):

| cell | BASE | CAND |
|---|---|---|
| N = 2, leg 0 c2s 27 s, 6 Mbit/s, seeds 301 / 302 / 303 | 14.3 / 14.5 / 12.0 s | 0.00 / 0.00 / 0.00 s |
| the same at 19 Mbit/s | 23.5 s | 1.5 s |
| the same at 40 Mbit/s | 10.5 s | 0.5 s |
| the same with leg 1 at 60 ms one way, 6 Mbit/s | 10.5 s | 0.5 s |
| both directions cut 27 s, 15 Mbit/s | 19.0 s | 0.00 s |
| c2s cut 3 s, 15 Mbit/s | 3.5 s | 0.00 s (leg 0 back in use after the restore) |
| red test (c2s 12 s, 6 Mbit/s): Auto s301-303, Bulk, `RWM_DELTA` 0.51 and 5 | 13.5 s at Auto s301 | 0.00 s on all six |

- **Prediction (VM):** the dark leg leaves the price within about τ_0 + (E_1 − E_0) of its first unconfirmed charge, plus the receiver's first report of the holes over leg 1, so goodput holds at least half the reachable rate from **1.0 s** after the onset on every CAND row of the outage stage (the host test's bound, `DARK_BOUND_S`). BASE is predicted at or above 6 s on at least 8 of 12 rows (its verdict needs H plus the client's tick phase, and its drain scales with the window).

## 3. Arms, stages, clauses (bug-fix pattern: B, C, the gauge on C, no regression)

- **Arms:** B = main (pin at freeze), C = `rel-failover` (pin at freeze). 12 + 12 per cell.
- **Stage O2a (new cell, the rejoin harness's O2 with the Auto hint):** c8, hint `auto`, ρ = 1, pacing 6 Mbit/s, leg 0 blackout client-to-server, D = 27 s, onset 20 s + U[0, 2) per group (the rejoin harness's onset jitter and netem-seed pairing: every arm of a group shares both). Witness: the outage-to-recovery time read from the client's `[DIAG]` acked series as defined in section 2. **Clause (C):** recovery ≤ 1.0 s + one `[DIAG]` interval on every valid row; any row above it reads REFUTED. **Reported (B):** the same reading per row.
- **Stage O2 (as registered, Realtime):** reported only; the Realtime hint's duplicate send (`rate-hint-dup-send`) puts a copy of every source on leg 1, so the stage cannot show the term's effect (it reads 0 on BASE in the sim).
- **Gauge (C only):** `[ETA] site=sender stall=` above 0 on every O2a row (the term bound during the outage), and `stall_mean_us=` reported. BASE prints neither token (seat string).
- **No regression (the off-Bulk core, form `guard-offbulk.md`):** stages A (c2, c8), R, P, M at their registered n, family clauses one-sided (C worse) on goodput, in-order delay and CPU. Prediction: no move; the gauge `stall=` is reported per cell, and a cell where it reads above 0.01 is the cell to read first if a clause moves (the term priced a non-outage stall there).
- **Off-Bulk requirement:** the outage stage is at Auto, and the host test also runs Bulk and two off-preset δ under the Auto hint (0.51, 5), so the term is shown acting across the dial.

## 4. Host evidence before VM contact

- Red test: `sim_rejoin::t_dark_leg_at_two_paths_fails_over_within_the_bound` (Auto s301-303, Bulk s301, Auto `RWM_DELTA` 0.51 and 5), red on main, green on the branch.
- The gauge on the red test's rows: `stall=` 0.09-0.10 of leg evaluations, `stall_mean_us=` about 218 000 (12 s of a 45 s row dark).
- Identity at the named points without an outage, main against the branch: `sim_preset_identity` 30 of 30 cells byte-identical; `sim_full_store` B/A/R W256 s301-310 29 of 30 rows (Bulk s302 differs late in the row and completes 0.03 s sooner; the Realtime rows end at the virtual limit on both arms, identically); every `sim_rejoin` row without an outage identical. Every outage row differs: at N = 2 by placement, at N = 1 only by the `[ETA]` stamp E_i, which rides the wire (final accounts identical).
- Non-outage bind rate: 0.1-0.2 % of leg evaluations at c8 full load; 0.02-0.09 % with leg 1 at 60 or 120 ms one way.
- **Probe cost:** the dark leg re-enters the price each time the in-flight expiry sweep empties its log (report tick 2 s; also every `[DIAG]` tick, 0.25 s, for active legs when `RWM_DIAG` is on, an existing diagnosis-gated release in `net/diag.rs`), for about τ_0 each time. Red test rows: 430-436 datagrams dropped into the dark leg over the 12 s cut against 246 on main.

## 5. Open before freeze

- The O2a cell in `tools/l1` (`plan_rejoin.py`, `s_rejoin.py`): a new stage name, the recovery reading (section 2) in the scorer, with a scorer test on a stored O2 row.
- Budget: O2a 12 + 12 rows at about 113 s (O2's measured wall) ≈ 2 700 s, plus the core stages as the form.
- Review (Fable) of this draft and the paper paragraph.
