# VM registration (DRAFT, not frozen): the stalled-leg term, `rel-failover` (place-defect-auto-leg-dark)

Status: DRAFT until the tag `failover-frozen`; no VM contact before it (2026-12-15: reviewed, the harness built, section 6). Release blocker H3 (`place-defect-auto-leg-dark`).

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

## 5. Sessions, pins and budget (settled at the freeze; supersedes the draft's "Open before freeze")

**Two sessions, one change**, because the two harnesses are separate envelopes (`loopdiag_rejoin.sh`, `loopdiag_offbulk.sh`): session O2a first (it carries the clause), then the core. G (Bulk) stays out: Bulk has no outage reading and the term reads 0 without a stall.

| session | harness | content | worst case | `LD_HARD` |
|---|---|---|---|---|
| 1 = O2a | `LD_PLAN=rejoin-6` (`plan_rejoin.py`, `s_rejoin.py`) | stage O2 at Auto: c8, rho 1, 6 Mbit/s, leg 0 client-to-server dark 27 s, onset 20 s + U[0, 2); arms MR1 = CAND (scored, 12 rows) and BR1 = BASE (reported, 12 rows) in the same 12 groups | 3 908 s (1.09 h) | launch + 5 400 s; rehearsal + 6 000 s |
| 2 = core | `LD_PLAN=offbulk-1` (`offbulk-v3`, law variant) | core A (c2, c8), R, P, M | 12 140 s (3.4 h) | launch + 4.0 h (14 400 s) |

- **Seat strings.** The gauge token `stall=` also occurs in main's binary (`[WEDGE] stall=`), so the strings are `stall_mean_us=` (only the stalled-leg term prints it); the first rehearsal launch aborted on that (ABORT-SEAT, nothing ran).
- **Seats.** BASE = main `6046ca71d0e95b8ef3cc90095f022963fd20ab2d` (head at the freeze); CAND = branch `failover`, the merge of that main into `rel-failover` (`a5269fdf`); the engine diff against main is the branch's own (changed lines of `git diff -U0` over `raptorpath/src`, `raptorpath/tests`, the Cargo files: md5 `6107b63d...` before and after the merge). Binaries are built on the VM in fresh target dirs; session 1's rehearsal records their shas, session 2 reuses the same binaries.
- **O2a rows.** Clause (M): `recovery` <= 1.0 s + one `[DIAG]` interval, read from the client's acked series (`cum=<source>/<coded>/<acked>`, the third field, source > 1) as the host test reads it (`sim_rejoin.rs recovery_s`): the first instant t >= the measured onset from which every interval in [t, t + 3 s] carries an acked rate of at least half of min(pre-outage rate, leg 1's rate 2 000 sym/s); the pre-outage rate is the mean over the 5 s before the onset. Witness (M): `[ETA] site=sender stall=` above 0 on the row, else the clause reads UNKNOWN and the stage GUARD-BLIND. B rows: the same readings, reported; their per-row recovery times print as `FOROW` lines and `FOSUM`. A row's void rules are the rejoin harness's (injector stamps, VOID-SHORT, VOID-STALL, VOID-NO-OUTAGE on the stamps).
- **Why O2 at Auto, not the Realtime O2.** The Realtime hint's duplicate send puts a copy of every source on leg 1, so the stage cannot show the term (it reads 0 on BASE in the sim).
- **Core session.** Law gauge `stall=` (the `[ETA] site=sender` line, a share of leg evaluations), `ran` = present, direction up, BASE reading 0 (BASE prints none), ACTS cell A c8 (the term acts only where a stall binds; the host rows read 0.1-0.2 % bind at c8 full load). Scored: offbulk-v3 U at the stage's delta (paper 9.1), rails, T-loss, the family one-sided; the gauge is reported per cell. Merge is not decided on session 2 alone (section 1: the clause is session 1's).
- **Reading note (as the hint-queue-target amendment):** both sessions report; no merge decision here beyond the clause.

## 6. Registration block (form 9.1) for session 2 (the off-Bulk core)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: rel-failover (the stalled-leg term, paper 5.7); fixes: place-defect-auto-leg-dark; ledger rows: none; default-off arm: no
- BASE: main 6046ca71d0e95b8ef3cc90095f022963fd20ab2d; CAND: 96f9c3fabcbb68c97c9f77f7c4c14b1018d62531; engine tree: (at the rehearsal)
- Changed law: scheduler/place.rs::E_i, the stalled-leg term (a_i - tau_i)+ (paper 5.7)
- Law gauge: token stall= ran present direction up; ACTS cells A/c8-100; BASE reading if the law is new 0
- Bounds in the closure: none
- Stages: core A, R, P, M
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=none inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Predictions: no move at any cell; stall= reads 0 at A c2, R, P, M and a small positive share at A c8
- Sessions: 1 = A, R, P, M (replacements 6, hard 4.0)
- Seat strings: BASE forbid stall_mean_us= | CAND need stall_mean_us=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7728
