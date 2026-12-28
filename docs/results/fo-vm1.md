# VM proof of per-flow-order (ADR-0096), VM1, scored against reg-flow-order.md (frozen)

Data: fo-vm1/fo1..fo3 (scrubbed, 0 hits for user/IP/home), fo-vm1/fo{1,2,3}.tsv (cell2.py, SEAT_KIND=icmp), fo-vm1/score.txt (fo_score_fixed.py; it only adds NO DATA verdicts to fo_score.py, no number changes).
Cells: 115 rows read, arm witness (MTU, flow_early field) OK on all, no VOID. 30 B cells, n = 6 per row and arm.
cell2.py failed on 5 R5 D4P rows (ZeroDivisionError in the seat read, single path; 2 M and 3 B cells lost): R5 D4P e.hold is on n=4 M / n=3 B; R5 D4 (what is scored) is complete, n=6.

## Per row (B vs M, means over 6 passes; ping and goodput from D4, e.hold from D4P)

| row | e.hold M -> B (ms) | C1 bound | ping p50 M -> B (ratio) | C2 band edge | goodput ratio (D4/D4P) | C3 band | dU | rails |
|---|---|---|---|---|---|---|---|---|
| R1 Realtime H | 14.01 -> -0.17 | 0.76 PASS | 62.45 -> 46.12 (0.738) | <0.942 WINS | 0.967 / 0.961 | 0.967-1.034 | 15.13 (Realtime: C2+C3) | held (d_max 1.129) |
| R2 Auto H | 22.83 -> -0.35 | 0.76 PASS | 82.70 -> 55.48 (0.671) | <0.933 WINS | 0.975 / 0.983 | 0.972-1.028 inside | +0.175 (band 0.046) WINS | held (1.25) |
| R3 Realtime S | 23.33 -> -0.29 | 0.81 PASS | 110.0 -> 86.33 (0.785) | <0.961 WINS | 0.996 / 0.970 | 0.967-1.034 inside | 12.11 (C2+C3) | held (1.129) |
| R4 Bulk H | 29.74 -> 0.10 | n/a | 80.87 -> 48.88 (0.604) | n/a | 0.999 / 1.004 | 0.980-1.020 inside | +0.002 (band 0.020) SAME | held (3.2e4) |
| R5 Auto P1 | 5.90 -> -0.05 (D4P n=4/3); D4 5.44 -> -0.07 | n/a | 60.42 -> 55.73 (0.922) | n/a | 0.983 / 0.986 | 0.972-1.028 inside | +0.023 (band 0.046) SAME | held (1.25) |

Per-pass values are in score.txt. Every B pass reads about 0 e.hold (R1 -0.45..0), every M pass reads 12.9-32.8; ranges do not overlap on any row.

- C0 (flow_early > 0 on every B cell, both ends, D4 and D4P): holds on all 30 B cells, R1-R5. Early-release witness: flow_early at exit, client/server per direction, e.g. R1 65k-141k / 57k-528k, R2 55k-184k / 125k-476k, R3 42k-109k / 91k-195k, R4 28k-124k / 74k-298k, R5 18k-181k / 72k-477k.
- C1 (mechanism): PASS on R1-R3 by about 1 ms (B reads below zero; e.hold is dlv-arr of the same packet, a negative value is the stamping order, noted in reg section 9).
- C2 (ping): WINS on R1-R3. Predicted -19..-26 % probe RTT; ping p50 fell 26 %, 33 %, 21 %.
- C3 (goodput): R1 D4 0.9668, a miss of the lower band edge 0.967 by 0.0002 (D4P 0.961); R2, R3, R4, R5 inside. Prediction was 0.992. R1 per-pass B range 25.0-28.0 vs M 27.2-28.9, so one low B pass (25.0) drives it; the 0.95 goodput rail is held on every row.
- Unloaded controls e.hold fwd/rev (ms): M ctl-a 0.79/0.72, ctl-z 0.83/0.35; B ctl-a 0.09/0.10, ctl-z 0.09/0.08 (the scorer's controls block printed nothing; read directly with seat_map.summary).
- Bulk (R4) and single path (R5), reported not scored: both show the cross-flow/loss hold removed (R4 e.hold 29.7 -> 0.10 ms, ping x0.60; R5 5.9 -> -0.05 ms, ping x0.92). R4 M hold is larger than on the mapped rows, as inferred.
- f-collision: no candidate. No B cell has an e.hold inside M's per-pass range; the scorer listed none. Section 9 re-run: not needed, nothing launched.

## Verdict
Merge-class: no row LOSES or TRADEs; no rail broken on any row; C0, C1, C2 hold; R2 dU +0.175 WINS (predicted +0.14); R4 and R5 SAME. One flag for the owner: C3 on R1 read 0.9668 against a registered edge of 0.967 (rail 0.95 held, 0.992 predicted); by the strict clause it is a marginal band miss, not a rail break, and n=6 per-pass spread is wide.
