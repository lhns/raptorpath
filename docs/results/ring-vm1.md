# Ring VM proof (VM1): `tun-ring-stage-bound` against main

Registration: `reg-ring.md` (arms M = main `e0ec518d`, B = branch `tun-ring-stage-bound`, ring `tx_queue_len` 500 vs 4096).
Delay rail in force (owner, 2026-12-23): d_max(delta) = 1.25 * 0.95^(1/0.5 - 1/delta) = Realtime 1.129, Auto 1.25, Bulk 3.2e4;
the old constant 1.25 is shown for reference. Full tables, gauges and per-prediction scoring: `reg-ring-vm1/score.md`.
Data: `reg-ring-vm1/{s1..s4}` (scrubbed), `sN-cells.tsv`.

## Executes
Four sessions, 144 cells, all `DONE`, 36 witness-OK cells each, **0 VOID** (qlen witness M 500 / B 4096 both ends; M ring drops > 0 on every H cell).
(S with a rate: M ring drops are 0 on all three presets, so the defect is absent there; that is a prediction miss, not a VOID, since the witness rule requires drops only on H.)

## Rows (n = 6, paired by pass)

| link, rate | preset | g | d | dU | + | class (new rail) | class (old rail) | B ring drops | B [ENTR] ovf |
|---|---|---|---|---|---|---|---|---|---|
| H, rate | auto | 1.067 | 1.000 | +0.065 | 5/6 | DOMINATES | DOMINATES | 0 | 0 |
| H, rate | bulk | 1.725 | 1.373 | +0.544 | 6/6 | WINS | TRADE (d > 1.25) | 0 | 0 |
| H, rate | realtime | 1.761 | 1.076 | -3.080 | 0/6 | **LOSES** | LOSES | 0 | 0 |
| H, none | auto | 1.225 | 2.701 | -0.292 | 0/6 | **TRADE** (d > 1.25) | TRADE | 0 | 0 |
| H, none | bulk | 2.060 | 3.062 | +0.717 | 6/6 | WINS | TRADE | 913 | 0 |
| H, none | realtime | 1.886 | 1.115 | -4.775 | 0/6 | **LOSES** | LOSES | 0 | 0 |
| S, rate | auto | 1.000 | 0.995 | +0.003 | 4/6 | SAME | SAME | 0 | 0 |
| S, rate | bulk | 0.987 | 0.952 | -0.013 | 1/6 | SAME | SAME | 0 | 0 |
| S, rate | realtime | 0.990 | 0.994 | +0.310 | 5/6 | SAME | SAME | 0 | 0 |
| S, none | auto | 1.006 | 0.960 | +0.027 | 5/6 | SAME | SAME | 0 | 0 |
| S, none | bulk | 1.066 | 1.313 | +0.063 | 6/6 | WINS | TRADE | 0 | 0 |
| S, none | realtime | 1.042 | 1.636 | -24.595 | 0/6 | **TRADE** (d > 1.129) | TRADE | 0 | 0 |

M ring drops (mean per row): H rate 388 / 457 / 743, H none 1437 / 459 / 956, S none 264 / 1028 / 1078, S rate 0. B inner retransmits collapse to ~ the [ENTR] drops in every cell (M rtx ~ ring drops, ratio 1.00-1.05).

## Registered predictions
Class (new rail): HIT 8 of 12 cells scored against a class (H rate bulk, H none auto, H none bulk, S none bulk, S none realtime, S rate x3). MISS 4:
- H rate auto: predicted SAME, observed DOMINATES (g 1.067, d 1.000; dU +0.065 5/6; numbers match the anchor, only the band reading differed).
- H rate realtime: predicted SAME, observed LOSES (g 1.761, d 1.076 > 0.95-1.05 band, dU -3.08, 0/6).
- H none realtime: predicted TRADE, observed LOSES (d 1.115 <= 1.129, anchor 1.65 did not reproduce).
- S none auto: predicted DOMINATES, observed SAME (g 1.006 vs 1.07, d 0.960 vs 0.77).
Old-rail predictions: same four misses plus S none bulk (predicted WINS, observed TRADE, d 1.313 > 1.25).
dU signs matched the anchor in all 9 cells with an anchor. Magnitudes: H realtime dU -3.08 / -4.78 against -1.55 / -24 anchors.
Mechanism: M ring drops > 0 on all H and S-none cells (HIT); S with rate M ring drops 0 on all presets (MISS: the "B removes M's drops" mechanism has nothing to remove; g, d unchanged, SAME).
B ring drops 0 where predicted 0: HIT on all 10 other cells. H none auto and H none bulk were predicted B ring drops > 0 with [ENTR] ovf > 0: ovf was 0 in both; auto had 0 ring drops (MISS), bulk had 913 ring drops with ovf 0 (MISS on the ovf clause, see F0).
Inner-retransmit ~ clauses: M ~ and B ~ everywhere except S rate M (no drops).

## Falsifiers
- F0 (B ring drops > 0 while [ENTR] ovf = 0): **TRIPPED** on H none bulk, 12 B rows (D4 and D4P): the ring still tail-drops (913 per row mean, passes 128-1742) with the stage not overflowing. The stated change (ring = stage bound) does not fully hold there; with a bound of 4096 packets the ring drops while the stage reports no overflow, so some other queue or burst drives it. Open for the owner/diagnosis.
- F1 (H bulk rate g < 1.40 or d > 1.60): not tripped.
- F2 (H realtime rate g < 1.30 or d > 1.05): **TRIPPED**, d 1.076 (g 1.761). This is the item the registration flagged (LOSES at Realtime, band 0.95-1.05 inside break-even 1.009 for g 1.58).
- F3, F4, F5: not tripped.

## Verdict for merging `tun-ring-stage-bound`
**Not merge-class by the rule** (merge only if no row LOSES or TRADEs). Rows that are not SAME/WINS/DOMINATES, for the owner's call:
1. H, rate, Realtime: LOSES (g 1.761 but d 1.076, dU -3.08, 0/6; rails intact).
2. H, no rate, Realtime: LOSES (g 1.886, d 1.115, dU -4.78, 0/6; rails intact, Wilcoxon p 0.031 at delta and 10 delta, 0.44 at delta/10).
3. H, no rate, Auto: TRADE (d 2.701 > 1.25; g 1.225, dU -0.292, 0/6).
4. S, no rate, Realtime: TRADE (d 1.636 > 1.129; g 1.042, dU -24.6, 0/6).
All other 8 rows are SAME, WINS or DOMINATES; the Bulk rows win on both links, with and without a rate (H bulk with rate and S none bulk are TRADEs under the old 1.25 rail only). The pattern: every Realtime row and H no-rate Auto lose on delay (more queued data, d up 8-64 %, 2.7x on H auto) against a goodput gain; the branch's goodput gain is real everywhere on H (g 1.07-2.06) but the delta=50 price on delay dominates at Realtime.
Rate set on S: ring is SAME (no drops to remove).

VM1 cleaned: `~/ring` deleted, no raptorpath process, no rp-* netns, no `/tmp/rwm-vm.lock`.
