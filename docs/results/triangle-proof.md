# The whole-design proof: main `45d99d94` against v0.2.0 on VM1 (2026-12-31)

Registration: `reg-triangle-proof-frozen.md` (rev 3, frozen 2026-12-31T02:19:28Z before any row; sha256
`299ea941bce442ce5d07a2cb90dd35320427980ed2e5f0f810e581867a1422d5`). Reading R (Realtime judged with a rate set). Scored with
`tools/soak/proof_score.py score --reading R` through `scoreall.sh` over the packs of S0 to S7.

**Verdict: `COMPLETE: 13 of 13 cells scored, each at its frozen n_final`. Criterion 2 under reading R: HOLDS.** Both scored Realtime
cells WIN with C2 and C3 held; every Auto and Bulk cell is SAME, WINS or DOMINATES; no cell LOSES, TRADEs or is UNRESOLVED; the family
(Holm step-down, 36 tests, alpha 0.05) rejected 0 tests. Criterion 1 (each slice merged on its own proof) is the registration's section 6
and is not re-measured here.

Caveat (added 2027-01-01): the rows of this proof ran with the diagnostics sweep defect of `docs/derivations/path-stall.md` (the `RWM_DIAG` tick expiring active legs' in-flight charges). The D1 guard's main-against-fix SAME lines (`docs/results/path-stall-vm.md`) bound its effect on these cells.

## Arms and witness

- A = v0.2.0 `abd0f670`, binary sha256 `c7a83ef0ed87b87856112d20b9a57d91599496b853d3ddd3865d301b98ab072e` (wire 12).
  B = main `45d99d94`, binary sha256 `79ed9f4a6da83d4145a46d1182e01c56e714f9e97cb62becbd8ea38a8ed37e87` (wire 14, Realtime lambda 124).
  Both shas read from `bin.sha` in the S0 and S5 packs; they equal the registered A sha and the sha of the lambda-rt-2 proof's B.
- 356 scored-session rows attempted (S1 to S5), plus 10 smoke rows in S0 (unscored): **0 VOID, 0 unwitnessed**
  (`VOID or unwitnessed rows skipped: 0`). Every `frozen/ledger.tsv` line is WIT.
- Sessions (UTC, one chained run, VM1 only): S0 02:19-02:57 (builds, smoke), S1 03:00-06:02, S2 06:02-09:36, S3 09:36-13:10,
  S4 13:10-17:25, S5 17:25-20:41, S6 and S7 20:42 (`NO-TOPUPS owed`, nothing run). 18.4 h wall clock; S1 to S5 are 16.5 h of rows. Every
  session `rc=0`, `CHAIN-DONE` last.
- Packs scrubbed (0 hits for the VM user, host name, IP and home path); the VM run dir deleted and the VM left idle.

## Family and intervals

Family: C1 (U below A) and C5 (sigma below A) as LOSES tests, C2, C3, C4 as rail-breaking tests, over each scored cell's clauses = 36
tests. Every interval below is the family one: `band` = t(1 - 0.05/72, df) times the band's standard error, the wider of the
session's own pooled-within-block band and the registered-source band (registration section 5). Rail values: Realtime delay and ping
+0.1216 (ln 1.129), Auto delay +0.2231 (ln 1.25), Bulk delay +10.38 (not breakable), goodput -0.0513 (0.95).
All numbers are B - A on arm means (ln units; dU in nats of U).

## Verdict table (13 cells)

n is per arm at the cell's frozen n_final (rows attempted = scored; no VOID). "reported" cells (Realtime without a rate, RT-1p) carry no
verdict under reading R; their numbers are given because the registration promised them.

| cell | n/arm | verdict | C1 dU +- band | C2 delay d ln d +- band (rail) | C3 ping +- band (rail) | C4 goodput d ln gp +- band (rail) | C5 dsigma +- band |
|---|---|---|---|---|---|---|---|
| RT-H-r | 6 | **WINS** | +22.0211 +- 0.5521 WIN | -0.4411 +- 0.0110 (+0.1216) held | -0.3054 +- 0.0115 (+0.1216) held | reported | in U |
| RT-S-r | 6 | **WINS** | +20.3863 +- 1.2984 WIN | -0.4084 +- 0.0259 (+0.1216) held | -0.2834 +- 0.0181 (+0.1216) held | reported | in U |
| AU-H-n | 44 | SAME | reported | reported | reported | +0.1266 +- 0.0224 (-0.0513) held | +0.00012 +- 0.00004 not below |
| AU-H-r | 14 | **DOMINATES** | +0.2605 +- 0.0314 WIN | -0.2321 +- 0.0089 (+0.2231) held | reported | +0.1444 +- 0.0321 held | 0.00000 +- 0.00000 not below |
| AU-S-n | 13 | **DOMINATES** | +0.0995 +- 0.0713 WIN | -0.1537 +- 0.1284 (+0.2231) held | reported | +0.0227 +- 0.0121 held | 0.00000 +- 0.00000 not below |
| AU-S-r | 6 | **DOMINATES** | +0.0796 +- 0.0219 WIN | -0.0980 +- 0.0146 (+0.2231) held | reported | +0.0306 +- 0.0226 held | 0.00000 +- 0.00000 not below |
| BU-H-n | 14 | **WINS** | +0.5212 +- 0.0276 WIN | +0.2216 +- 0.0337 (+10.3792) held | reported | +0.5223 +- 0.0287 held | +0.00003 +- 0.00007 not below |
| BU-H-r | 9 | **DOMINATES** | +0.5518 +- 0.0302 WIN | -0.4027 +- 0.0188 (+10.3792) held | reported | +0.5498 +- 0.0302 held | 0.00000 +- 0.00000 not below |
| BU-S-n | 6 | **WINS** | +0.1409 +- 0.0286 WIN | -0.0865 +- 0.1539 (+10.3792) held | reported | +0.1405 +- 0.0285 held | +0.00003 +- 0.00009 not below |
| BU-S-r | 6 | **DOMINATES** | +0.1572 +- 0.0267 WIN | -0.1314 +- 0.0190 (+10.3792) held | reported | +0.1565 +- 0.0267 held | 0.00000 +- 0.00000 not below |

Reported cells (no verdict; the full clause set with the rails crossed or not):

| cell | n/arm | C1 dU +- band | C2 delay +- band (rail +0.1216) | C3 ping +- band (rail +0.1216) |
|---|---|---|---|---|
| RT-H-n | 6 | -2.2658 +- 19.8352 SAME | +0.0447 +- 0.6087 unresolved | -0.1961 +- 0.4698 unresolved |
| RT-S-n | 6 | +32.2613 +- 15.1547 WIN | -0.6456 +- 0.3028 unresolved | -0.5805 +- 0.2953 unresolved |
| RT-1p | 6 | -38.7381 +- 17.0170 SAME | +0.7749 +- 0.3403 unresolved | +0.5600 +- 0.2406 unresolved |

No LOSES, no TRADE, no UNRESOLVED among the 10 scored cells. The "unresolved" lines above are in reported cells (bands wider than the
rail at n = 6, as the registration predicted: no-rate Realtime delay is set by how hard the inner TCP pushes, `rate-pin.md`); they gate
nothing. RT-1p's point estimates are beyond the delay and ping rails (+0.77, +0.56) and its dU is -38.7 +- 17.0: with the rail's test not
rejected they stay UNRESOLVED and unscored; P5 (one path: download and delay SAME) is not borne out on the point estimate and is the
cell the owner may want to read. RT-H-n's delay point +0.0447 differs from P3's +0.238 (the ladder's M - V), inside a +- 0.61 band.

## Criteria as read

- **Criterion 2: HOLDS** (`scoreall.sh` COMPLETE, so the HOLDS line counts). Realtime: RT-H-r and RT-S-r WIN on content U with the lambda
  term (+22.0 and +20.4, bands 0.55 and 1.30), C2 and C3 held and resolved (bands 0.011 to 0.026 against margins 0.1216). Auto and Bulk: all
  eight cells SAME or better on C1 (AU-H-n reported by registration, scored on C4 and C5: SAME); every goodput rail held and resolved; sigma
  never below A beyond band (the only nonzero dsigma, AU-H-n +0.00012, BU-H-n and BU-S-n +0.00003, are above A). AU-H-n carries the
  owner-accepted drain-fix delay trade (reported, not a clause). The inner-TCP download at Auto and Bulk is within its rail in every cell
  (goodput is higher in B everywhere: +0.02 to +0.55).
- Criterion 3 (rho < 1 path deleted, paper and ledger rows, visualizer gates, deny lists) is checked on the freeze commit, not by this run.
  Criterion 4 (soak) is its own later session.

## n per cell and what stage 1 changed

Frozen n_final (`frozen/nfinal.txt`, written at each group's stage 1, never recomputed): RT cells 6; AU-H-n **44** (registered
source gave 8: A's own spread is larger, the audit's caveat), AU-H-r 14, AU-S-n 13, AU-S-r 6, BU-H-n 14, BU-H-r 9, BU-S 6 both. Rows
attempted per arm equal n_final in every cell (`size.txt` empty). Calibration rows (unscored, `CAL-*`): AUH 12, AUS 6, BUH 12 (S3 and S5
blocks), BUS 6 per arm.

## Calibration R (rate limit = 0.95 x the arm's mean calibration payload goodput, Mbit/s; n = 6 each)

| session / group | A: R (mean) | B: R (mean) |
|---|---|---|
| S1 RTH (RT-H-n rows) | 28.70 (30.21) | 56.60 (59.58) |
| S1 RTS (RT-S-n rows) | 15.36 (16.17) | 14.58 (15.35) |
| S2 AUH | 77.62 (81.71) | 89.01 (93.69) |
| S2 AUS | 17.25 (18.15) | 17.60 (18.52) |
| S3 BUH | 41.91 (44.11) | 70.23 (73.92) |
| S3 BUS | 15.95 (16.79) | 18.26 (19.22) |
| S4 AUH (top-up block) | 78.74 (82.88) | 89.11 (93.80) |
| S5 BUH (top-up block) | 41.98 (44.19) | 71.67 (75.44) |

Each block's rate rows carry that block's R (cells in two sessions are scored with the session as a block).

## What was cut, and what was not

- S4 (top-ups) stopped on time: `TIME-STOP` for AUH (30 of 38 rows), AUS (1 of 7) and the BUH calibration. By the registration's rule a
  rig- or clock-caused stop is repaired by running the same mode again: S5 ran the owed rows (AU-H-n 9, AU-S-n 7, BU-H-n 8, BU-H-r 3
  per arm, plus BUH calibration) with 0 VOID, and S6 and S7 printed `NO-TOPUPS owed`. So **nothing was left UNRESOLVED by time**; the
  cost was one extra 5 h session over the registration's S4 to S6 plan.
- Not run: reading N (every Realtime cell scored), VM2, the soak, outage rows, the stale-gap-walk fix (not in B).
- The Realtime download (inner TCP, PAWS) and the other reported gauges (goodput over R in payload and IP bytes, retrans, d_p95/p99,
  lost, reorder, CPU per packet, bind seconds, per-row log line counts) are in the packs' rows and were not read for this verdict.

## Raw data

Evidence archive `evidence\release\triangle-proof\`: `S0.pack.tar.gz` to `S7.pack.tar.gz` (rows `pass_<S>_<G>_<NN><arm>`, `frozen/`,
`driver.log`, `chain.log`, `bin.sha`, `kit.sha`), `final.out` (the `scoreall.sh` run), `score.txt`, `reg-triangle-proof.md.frozen`.
Re-score: `scoreall.sh <tools/soak of B> OUT S0..S7 packs` (S7 last).
