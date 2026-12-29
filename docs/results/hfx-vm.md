# Result: VM guard for the stacked host fixes (stale gap walk + tail-sweep pace) against main

Registration: `reg-hostfixes.md` (frozen 2026-12-28 19:30 UTC). A = main `9bea4b3b`, B = `fix-tail-sweep-pace` `64cf9621`.
Rows: D4 + content-udp 600, 120 s, ABBA, n = 35 per arm per cell, 70 rows each; Realtime H on VM1, Auto H on VM2. Both chains clean
(`BUILD-DONE`, `SMOKE-OK`, `driver rc=0`, `CHAIN-DONE`; 70 rows rc=0 each). Data: per-row files plus chain/launch/build/smoke logs (not
the large logs) kept with the session; scorer `hfx-score.py` (host). Differences are B - A.

## C0 arm witness
70/70 rows witnessed on both VMs; **0 VOID rows**. Both arms: lambda=inf, no GIVEUP, every GIVEUP-L gave_up=0; B carries `passed=`.

## G, the gauge (client log, last reading per row)
| | Realtime H (VM1) | Auto H (VM2) |
|---|---|---|
| G1 A `acked` > 0 | 35/35 rows (mean 1.78 M) | 35/35 (mean 0.317 M) |
| G1 B `acked` = 0 | **35/35 rows** (max 0) | **35/35** (max 0) |
| G2 B `passed` > 0 | 35/35 (min 1.08 M, mean 1.88 M) | 35/35 (min 0.15 M, mean 0.31 M) |
| G3 seqs walked A / B | 25.91 M / 30.16 M, **B/A 1.164** | 2.93 M / 2.61 M, **B/A 0.890** |
| G3 A stale share | 0.069 | 0.108 |
| G4 B `stale` | 0 | 0 |

G1, G2, G4 hold on every row of both cells: the drop executes (B passed ~ A acked and stale; B stale 0).
**G3 fails on Realtime H as registered (B not below A).** The loaded VM1 rows walk far fewer stale seqs than the 92-99 % the
registration expected from earlier runs: stale was 6.9 % of A's walk (1.78 M of 25.9 M), so the expected drop is ~7 %, while the row sd
of seqs is 12.2 M (47 %; seqs correlates with goodput, r 0.58). The observed +4.2 M is about 1.5 standard errors (se 2.9 M): not a
resolved rise, but not the registered fall either; seqs per Mbit also B > A (465 k vs 413 k). On Auto H the drop is resolved in
size: expected 0.317 M of 2.93 M (10.8 %), observed 10.9 %.

## C1 / C2 (band95 = wider of registered and session's own)
| | Realtime H | Auto H |
|---|---|---|
| C1 ln goodput, B-A | +0.042 (+1.0 %), band 0.082: inside (SAME) | -0.009 (-0.2 %), band 0.032: inside (SAME) |
| C2 ln d_mean, B-A | +0.143 (+3.7 %), band 0.163: inside | +0.048 (+1.0 %), band 0.209: inside |

No rail regression on either cell. Realtime H delay is positive and near its band (pooled own band 0.122 would put it above; the
registered 0.163 is the wider and is used per the rule). Reported metrics, Realtime H: d_p50 +7.4 ms (+20 %, above its own band),
d_p95 +14 ms (+11 %, inside), d_p99 +8 ms, reorder +18 % (above), goodput +4.3 % Mbit (inside), lost +0.5 (inside). Auto H: all
inside (d_p50 +3 %, d_p95 +9 %, d_p99 -3 %, lost -8 %).

## C3 CPU per packet (ticks per rpath0 tx+rx packet x 1e4; bound = t * sd(A) * sqrt(2/n))
| | A | B | B-A | bound | |
|---|---|---|---|---|---|
| Realtime H client | 49.31 | 48.71 | -0.60 (-1.2 %) | 0.79 | inside |
| Realtime H server | 57.84 | 59.07 | +1.23 (+2.1 %) | 0.96 | **above** |
| Realtime H client busiest thread share | 0.175 | 0.185 | +0.010 | 0.011 | inside |
| Realtime H server busiest thread share | 0.193 | 0.208 | +0.015 | 0.015 | above (pooled band; at the sd(A) bound) |
| Auto H client | 153.19 | 154.28 | +1.09 (+0.7 %) | 6.73 | inside |
| Auto H server | 180.53 | 181.88 | +1.35 (+0.7 %) | 7.48 | inside |
| Auto H thread shares | | | within +-2 % | | inside |

## Predictions
- P1: G1, G2 hold everywhere; G3 holds on Auto H, fails on Realtime H (see above).
- P2: client CPU per packet B < A beyond the bound on Realtime H: **not met** (-1.2 %, inside). Registered text calls a B cost above
  the bound a defect finding: Realtime H server is +2.1 % above its bound (B also had +4 % goodput and +5-8 % process share, so per-packet
  cost is the contested quantity, not resolved by this n). Auto H: B <= A inside the bound, met.
- P3: delay <= 0 on both: **not met** (Realtime H +3.7 %, Auto H +1.0 %, both inside band).
- P4: goodput SAME on both: met.

## Fix-branch bar (CLAUDE.md)
1. Test fails without the fix: done on host (registration section 6).
2. Gauge fires on the VM rows: G1/G2/G4 on 140/140 rows; G3 on Auto H, not resolved on Realtime H (stale share too small there).
3. No regression against main: C1 and C2 inside on both cells; Realtime H server CPU per packet above the registered bound and the
   Realtime H delay median and reorder reported above their own bands, all with B carrying 4 % more goodput.

## Verdict
**Not merge-class on a strict reading of the registered rule**: G3 fails on Realtime H, P2 is not met, and Realtime H server CPU per packet
is above its bound (a registered defect finding). The decision-relevant bar (no goodput or delay regression beyond the registered
bands, gauges G1/G2/G4 firing on every row, 0 VOID) is met on both cells. The fix is a correctness fix whose measurable effect on
the loaded Realtime VM is smaller than the row-to-row noise; the owner/coordinator decides whether that clears the bar or whether a
re-registration with a G3 expectation matched to the observed 7 % stale share (and the CPU clause against the pooled sd) is needed.
Scorer note: `hfx-score.py` divided by zero on Auto H `reorder` (all zeros); a guarded copy was used, no result changed.
