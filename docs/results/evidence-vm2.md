# VM proof of `fix-evidence-membership` (e2fe49da) on VM2, scored per `reg-evidence.md`

Sessions sA (Auto), sR (Realtime), sB (Bulk control) all finished: 120 cells, n = 6 per arm per row, ABBA, 0 FAIL in
`cell.py` (strict). Data `evidence\release\evidence-vm2\` (scrubbed, 0 hits for user/host/IP/home), cells `evidence-vm2/cells.tsv`,
tables `evidence-vm2/agg.md` (full class, gauge and STOP tables; numbers below are copied from it).
Arm witness (`bin_sha256` over all cells of the arm): M c7a83ef0ed87..., F e2eaf2058f18... (match `~/ev/bin/SHAS.txt`).

## Verdict: MERGE-CLASS (no TRADE, no LOSES, prediction 1 executes, STOP not met)

Caveats the owner should read: prediction 2 is falsified as registered (age rose, not fell); raw dup_src doubles on the
Realtime A-link rows (the STOP rule's dup/retx condition does not fire); Bulk control is not null (see below).

## Class per row (U at the preset's delta; dU = U_F - U_M, mean over passes)

| preset | row | g | d | dU | dU>0 | class |
|---|---|---|---|---|---|---|
| Auto (0.5) | A-D4 | 1.000 | 1.015 | -0.007 | 3/6 | SAME |
| Auto | A-R1 | 1.033 | 0.931 | +0.068 | 6/6 | DOMINATES |
| Auto | S-D4 | 1.028 | 0.990 | +0.033 | 4/6 | SAME |
| Auto | S-R1 | 1.031 | 1.016 | +0.022 | 4/6 | SAME |
| Realtime (50) | A-D4 | 0.984 | 1.022 | -1.120 | 2/6 | SAME |
| Realtime | A-R1 | 0.996 | 0.969 | +1.644 | 4/6 | SAME |
| Realtime | S-D4 | 1.001 | 1.033 | -1.683 | 2/6 | SAME |
| Realtime | S-R1 | 1.024 | 0.988 | +0.635 | 4/6 | SAME |
| Bulk (0.005) control | S-D4 | 1.042 | 0.985 | +0.041 | 5/6 | DOMINATES |
| Bulk control | S-R1 | 1.056 | 1.036 | +0.055 | 6/6 | DOMINATES |

Preset verdicts: Auto DOMINATES, Realtime SAME, Bulk DOMINATES. Rails: all rows ok (min g 0.984, max d 1.036).
Realtime dU is within +-5 per pass (U is dominated by 50*ln(ping), ping +-2-3 ms); no consistent sign.

## Predictions

1. **Executes, holds.** Mean data-direction `fast` F/M: Auto 2.4-3.6, Realtime 2.6-5.6, (Bulk 2.3-2.4); `tfire` F/M
   0.70-0.89 on every Auto/Realtime row (Bulk 0.80-0.89). Fires by slow-leg flight (fp1) rise on every row (e.g. Realtime
   A-D4 654 -> 2532, S-D4 408 -> 1062; Auto S-D4 1764 -> 2490). The fix executes on the wire.
2. **Falsified as registered.** Mean flight age at fire (data sender) F/M is above 1 on every Auto/Realtime row:
   Auto 1.24, 1.04, 1.05, 1.05; Realtime 1.31, 1.21, 1.10, 1.10 (only Bulk is below 1: 0.91, 0.94). Fires are not
   earlier in the flight's life on average. The reading mixes all fires (registered caveat), and the extra packet-threshold
   fires are on slow-leg flights, so this is no per-loss latency; it neither supports nor refutes the bench's 14.3 -> 13.4 ms
   p50. Not part of the verdict rule. Ping p50 d is 0.93-1.03 on Auto/Realtime: no latency gain visible in the rows.
3. **Spurious resends: no STOP.** The four conditions per row (fast F/M >= 1.10, ddup F/M >= 1.25, dup/retx F-M > +0.03,
   dup higher in F in >= 5/6 passes):
   - Auto: dup/retx F-M = +0.024, -0.049, -0.024, -0.043; ddup F/M 1.41, 0.99, 1.21, 1.10; none meets all four.
   - Realtime S rows: ddup 0.93, 1.04, dup/retx -0.035, -0.032. Spurious share falls.
   - Realtime A rows (the closest to STOP): ddup F/M 2.39 and 2.33, dup higher in F in 6/6 passes, fast 5.2-5.6x, but
     dup/retx F-M = +0.012 and +0.009 (0.142 vs 0.130, 0.135 vs 0.127): sender retx doubled (4338 vs 1984, 4261 vs 1955)
     with the spurious share flat. Conditions 1, 2, 4 met, 3 not. By the registered rule: reported, not STOP. It is
     a real signal: on the asymmetric lossy link at Realtime the fix sends about 2.2x the source retransmits and 2.3x the
     duplicates; goodput and ping are unchanged (g 0.984 / 0.996, d 1.022 / 0.969). The registration's "extra datagrams" read: sender retx
     +0.1-1.0 % trace lines in the sim; here +120 % on Realtime A, +33 % on Auto A-D4 (3266 vs 2463), +13 % Auto A-R1, +33-34 % Auto S, +5-15 % Bulk.
     Budget-gate drops (`gapdrop`) rise with it (Realtime A-D4 65 -> 277).
   - Bulk: dup/retx -0.004 and +0.043 (ddup 1.04, 1.35), not STOP, and not in scope.
4. **Goodput.** Auto g >= 0.98 on all rows (1.000-1.033), none LOSES. Realtime g 0.984-1.024, inside the noise band
   (0.98-1.02) except S-R1 at 1.024 (up); no Realtime cost of the sim's +0.6-1.2 % size is visible.

## Bulk control (not null)

SAME was expected; the rows read DOMINATES (g +4.2 %, +5.6 %; 5/6 and 6/6). No regression. But `fast` rises 2.3x on Bulk
too and inner TCP retransmits are mixed (D4 1107 vs 1564 down, R1 1536 vs 1379 up), so the registration's assumption that Bulk rows
cannot see the repair path is wrong for this fix: Bulk S rows do fire repairs here (about 580 vs 1370 fast fires per cell).
The Bulk goodput gain is therefore plausibly the fix, not noise, but with n = 6 on one link it is not claimed beyond "no
regression". This also means the Bulk-only-guard rule is not the issue for this change: the off-Bulk rows above carry it.

## Other gauges

- Cap proxy `capsec` (share of 1 s intervals with >= 21 ranges/report): Auto A 0.02-0.05, S 0.10-0.14; Realtime 0.23-0.31
  on both arms. Link A did not bind the 20-gap cap more than S on Auto (the A link was meant to); ranges/rep F vs M within
  +0.1-0.7. The cap-bound regime is not isolated by these rows.
- `fills` (receiver fill_src) within +-6 % on every row (largest +5-6 %: Realtime S-R1, Bulk S-R1).
- Inner TCP retransmits: Auto S-D4 162 vs 317 (down), A-D4 208 vs 110 (up), others within noise.

## Open

- Prediction 2 reads wrong (age up); the paper/bench latency claim for this fix has no VM support. Suggest the changelog
  claims "fewer time-threshold fires, more packet-threshold fires, goodput unchanged" and not a resend-latency gain.
- Realtime A-link retx +120 % with flat share: the owner may want a second look (a cost in datagrams, not in goodput or ping).
- Bulk improvement unexplained beyond the mechanism; no extra session needed for merge.
