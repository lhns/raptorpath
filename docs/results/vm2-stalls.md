# VM2 stalls: were earlier results contaminated? (host-only, 2026-12-27)

Data: every `iperf.json` under `release/` (2801 rows) plus the two `release-burst` `rows.tgz` (182 rows), extracted to `rb-x/`. Scripts: `vm2_stalls.py`, `vm2_an.py` in SP (stdlib + scipy t quantile).
Stall interval = a 1 s iperf interval inside the loaded window (start >= 5 s) with goodput 0 or < 1 % of that row's window median. Stall row = any such interval. VM is read from the session path (rows with no VM in the path, tput-diag/fo-vm/content-row2, were taken on VM1 per their names; confirm if it matters).

## Headline

1. VM2 shows the stall signature at Auto and Bulk, VM1 does not, on the same cell types: Auto rows with a stall: VM2 128/388 (33 %), VM1 5/389 (1 %). Bulk: VM2 17/48 (35 %), VM1 6/317 (2 %).
2. The stalls in the archive are SHORT: longest contiguous zero run is 3 s at Auto/Bulk, 10 s at Realtime, 11 s once (ohold-tcp-diag vm2). No row before today has the ~17 s saturation stall. Typical Auto stall row has 2.2 s of zeros (277 s in 128 rows). So the old data carry a 1-3 s stall tax on a third of VM2 Auto rows, not the 17 s episodes.
3. Realtime is confounded by protocol: Realtime-H shows zero-goodput seconds on VM1 as well (rhoid-vm1: 56/56 rows, 627 s; dpid-vm2 56/56, 608 s; tdrain-vm2 realtime-H 55/56). Realtime-H zeros are not attributable to VM2 alone; Realtime stall share on VM2 is 55 % (363/660 rows, 2789 s) vs 19 % on VM1 (56/297, all of it rhoid-vm1 Realtime-H); VM1 Realtime-S rows (cap-ring, seatmap) show 0 but are a different rig, so there is no like-for-like VM1 Realtime-S control. Treat the Realtime columns as unresolved.
4. content-null2 bands (stall rows excluded, same band formula, unequal n): the bands do NOT shrink in general. Only the delay band of the H cells shrinks (RT-H ln_d_mean 0.1295 -> 0.0459, Auto-H 0.2144 -> 0.1564); goodput and the S-cell bands get wider (fewer rows, n 5-13 per arm instead of 9/23). Stalled rows have higher mean ln d_mean in H cells (Auto-H +0.27, RT-H +0.25) and slightly lower ln gp (-0.04, -0.07), so stalls inflate the H-cell delay band and bias the H-cell means; they are about equally spread over arms (A/B stall rows: Auto-H 4/3, RT-H 10/15, RT-S 13/14, Auto-S 3/2), so the null diffs stay unbiased in expectation but the H delay bands were too wide, i.e. the rails were conservative, not optimistic.
5. Consequence: no past verdict flips from this alone (a too-wide band only hides effects, it cannot create a SAME/WINS). Cells that remain at risk are VM2 Auto/Bulk H and S rows used as a difference of small effects: a candidate whose goodput/delay diff sits within the (now smaller) delay band in H cells was reported undecided and could be decided with stall rows excluded. VM1-only sessions (tdrain-vm1, tdseat-vm1, dpid-vm1, ohold-vm1) are clean (0-1 stall rows per 20-40 except Bulk-S 3/24 and ohold auto-S 1/8).

## content-null2 bands, with and without stall rows

Band95 = t(0.975, nA+nB-2) x sd_pooled x sqrt(1/nA+1/nB) (reproduces `bands05.txt`/`bands50.txt` for the full rows). Stall rows are dropped per cell and arm.

| cell | metric | n A,B (all) | n A,B (clean) | band95 all | band95 clean | ratio | mean clean | mean stalled rows |
|---|---|---|---|---|---|---|---|---|
| auto-H | ln_gp | 9,9 | 5,6 | 0.0765 | 0.0835 | 1.09 | 4.037 | 3.993 |
| auto-H | ln_d_mean | 9,9 | 5,6 | 0.2144 | 0.1564 | 0.73 | 3.933 | 4.205 |
| auto-S | ln_gp | 9,9 | 6,7 | 0.0131 | 0.0153 | 1.17 | 2.911 | 2.896 |
| auto-S | ln_d_mean | 9,9 | 6,7 | 0.1034 | 0.1144 | 1.11 | 5.132 | 5.175 |
| realtime-H | ln_gp | 23,23 | 13,8 | 0.0442 | 0.0617 | 1.40 | 3.145 | 3.075 |
| realtime-H | ln_d_mean | 23,23 | 13,8 | 0.1295 | 0.0459 | 0.35 | 3.701 | 3.949 |
| realtime-S | ln_gp | 23,23 | 10,9 | 0.0124 | 0.0137 | 1.10 | 2.729 | 2.707 |
| realtime-S | ln_d_mean | 23,23 | 10,9 | 0.0810 | 0.1161 | 1.43 | 4.437 | 4.483 |

Caveats: the clean subsets are small (RT-H 13 vs 8), so the RT-H 0.046 delay band is itself noisy (sd estimated on 8 rows); selecting on zero goodput is correlated with the outcome (a stall row has the stall inside its ln gp and d_mean), so this is a sensitivity bound, not a replacement band. A stall of 1-3 s is also possibly protocol (Realtime) rather than VM; for Auto/Bulk the VM1 contrast (1-2 %) makes VM2 the cause.

## Per session, VM

| session | VM | rows | stall rows | share | stall seconds | longest zero run (s) |
|---|---|---|---|---|---|---|
| cap-j2-vm2 | vm2 | 276 | 112 | 41 % | 221 | 5 |
| cap-ring-vm1 | vm1 | 148 | 1 | 1 % | 0 | 1 |
| content-null-vm2 | vm2 | 48 | 24 | 50 % | 51 | 4 |
| content-null2-vm2 | vm2 | 128 | 64 | 50 % | 130 | 4 |
| content-row2 | vm1 | 1 | 0 | 0 % | 0 | 0 |
| dpid-vm1 | vm1 | 64 | 0 | 0 % | 0 | 0 |
| dpid-vm2 | vm2 | 56 | 56 | 100 % | 607 | 8 |
| entr-outage-vm2 | vm2 | 36 | 3 | 8 % | 3 | 1 |
| evidence-vm2 | vm2 | 120 | 30 | 25 % | 56 | 4 |
| fo-vm | vm1 | 2 | 0 | 0 % | 0 | 0 |
| fo-vm1 | vm1 | 120 | 0 | 0 % | 0 | 0 |
| iw10-v4-vm2 | vm2 | 144 | 45 | 31 % | 99 | 6 |
| iw10-vm1 | vm1 | 96 | 4 | 4 % | 4 | 1 |
| ohold-tcp-diag | vm1 | 72 | 26 | 36 % | 275 | 2 |
| ohold-tcp-diag | vm2 | 40 | 30 | 75 % | 164 | 11 |
| ohold-vm1 | vm1 | 32 | 1 | 3 % | 0 | 1 |
| ohold-vm2 | vm2 | 104 | 64 | 62 % | 423 | 6 |
| quinn-bump-vm2 | vm2 | 160 | 48 | 30 % | 812 | 10 |
| reg-ring-vm1 | vm1 | 288 | 4 | 1 % | 4 | 1 |
| rhoid-vm1 | vm1 | 56 | 56 | 100 % | 626 | 3 |
| rhoid-vm2 | vm2 | 64 | 22 | 34 % | 34 | 3 |
| ring-rl-vm1 | vm1 | 36 | 0 | 0 % | 0 | 0 |
| rt-symbol-vm2 | vm2 | 96 | 37 | 39 % | 69 | 4 |
| rt1200-cap-vm2 | vm2 | 36 | 18 | 50 % | 49 | 4 |
| seatmap-vm1 | vm1 | 72 | 0 | 0 % | 0 | 0 |
| sxa-vm1 | vm1 | 96 | 12 | 12 % | 43 | 1 |
| tdrain-vm1 | vm1 | 106 | 4 | 4 % | 4 | 1 |
| tdrain-vm2 | vm2 | 104 | 70 | 67 % | 705 | 8 |
| tdseat-vm1 | vm1 | 90 | 0 | 0 % | 0 | 0 |
| tput-diag | vm1 | 62 | 1 | 2 % | 1 | 1 |
| tput-vm1 | vm1 | 48 | 0 | 0 % | 0 | 0 |
| release-burst | vm1 | 95 | 13 | 14 % | 143 | 2 |
| release-burst | vm2 | 87 | 44 | 51 % | 240 | 4 |

## Per session, VM, cell

| session | VM | cell | rows | stall rows | stall seconds |
|---|---|---|---|---|---|
| cap-j2-vm2 | vm2 | auto-HD4-J | 6 | 3 | 4 |
| cap-j2-vm2 | vm2 | auto-HD4-M | 6 | 3 | 5 |
| cap-j2-vm2 | vm2 | auto-HD4P-J | 6 | 1 | 1 |
| cap-j2-vm2 | vm2 | auto-HD4P-M | 6 | 4 | 15 |
| cap-j2-vm2 | vm2 | auto-JD4-J | 6 | 1 | 1 |
| cap-j2-vm2 | vm2 | auto-JD4-M | 6 | 4 | 4 |
| cap-j2-vm2 | vm2 | auto-JP24-J | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | auto-JP24-M | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | auto-SD4-J | 6 | 3 | 4 |
| cap-j2-vm2 | vm2 | auto-SD4-M | 6 | 3 | 4 |
| cap-j2-vm2 | vm2 | auto-SH22-J | 6 | 1 | 1 |
| cap-j2-vm2 | vm2 | auto-SH22-M | 6 | 4 | 8 |
| cap-j2-vm2 | vm2 | auto-SH23-J | 6 | 5 | 12 |
| cap-j2-vm2 | vm2 | auto-SH23-M | 6 | 5 | 5 |
| cap-j2-vm2 | vm2 | auto-SH24-J | 6 | 4 | 9 |
| cap-j2-vm2 | vm2 | auto-SH24-M | 6 | 5 | 7 |
| cap-j2-vm2 | vm2 | auto-SP24-J | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | auto-SP24-M | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | auto-SR1-J | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | auto-SR1-M | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | auto-SU2-J | 6 | 2 | 5 |
| cap-j2-vm2 | vm2 | auto-SU2-M | 6 | 1 | 2 |
| cap-j2-vm2 | vm2 | realtime-HD4-J | 6 | 3 | 3 |
| cap-j2-vm2 | vm2 | realtime-HD4-M | 6 | 3 | 3 |
| cap-j2-vm2 | vm2 | realtime-HD4P-J | 6 | 1 | 3 |
| cap-j2-vm2 | vm2 | realtime-HD4P-M | 6 | 3 | 5 |
| cap-j2-vm2 | vm2 | realtime-JD4-J | 6 | 3 | 2 |
| cap-j2-vm2 | vm2 | realtime-JD4-M | 6 | 1 | 4 |
| cap-j2-vm2 | vm2 | realtime-JP24-J | 6 | 3 | 2 |
| cap-j2-vm2 | vm2 | realtime-JP24-M | 6 | 3 | 2 |
| cap-j2-vm2 | vm2 | realtime-SD4-J | 6 | 2 | 6 |
| cap-j2-vm2 | vm2 | realtime-SD4-M | 6 | 2 | 2 |
| cap-j2-vm2 | vm2 | realtime-SH22-J | 6 | 5 | 6 |
| cap-j2-vm2 | vm2 | realtime-SH22-M | 6 | 5 | 7 |
| cap-j2-vm2 | vm2 | realtime-SH23-J | 6 | 3 | 4 |
| cap-j2-vm2 | vm2 | realtime-SH23-M | 6 | 2 | 2 |
| cap-j2-vm2 | vm2 | realtime-SH24-J | 6 | 2 | 2 |
| cap-j2-vm2 | vm2 | realtime-SH24-M | 6 | 4 | 10 |
| cap-j2-vm2 | vm2 | realtime-SP24-J | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | realtime-SP24-M | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | realtime-SR1-J | 6 | 0 | 0 |
| cap-j2-vm2 | vm2 | realtime-SR1-M | 6 | 1 | 0 |
| cap-j2-vm2 | vm2 | realtime-SU2-J | 6 | 5 | 18 |
| cap-j2-vm2 | vm2 | realtime-SU2-M | 6 | 4 | 16 |
| cap-j2-vm2 | vm2 | po1-auto-SOW2-J | 1 | 0 | 0 |
| cap-j2-vm2 | vm2 | po1-auto-SOW2-M | 1 | 1 | 0 |
| cap-j2-vm2 | vm2 | po1-auto-SOW4-J | 1 | 1 | 0 |
| cap-j2-vm2 | vm2 | po1-auto-SOW4-M | 1 | 1 | 3 |
| cap-j2-vm2 | vm2 | po2-auto-SOW2-J | 1 | 1 | 1 |
| cap-j2-vm2 | vm2 | po2-auto-SOW2-M | 1 | 1 | 4 |
| cap-j2-vm2 | vm2 | po2-auto-SOW4-J | 1 | 0 | 0 |
| cap-j2-vm2 | vm2 | po2-auto-SOW4-M | 1 | 1 | 4 |
| cap-j2-vm2 | vm2 | po3-auto-SOW2-J | 1 | 0 | 0 |
| cap-j2-vm2 | vm2 | po3-auto-SOW2-M | 1 | 1 | 2 |
| cap-j2-vm2 | vm2 | po3-auto-SOW4-J | 1 | 0 | 0 |
| cap-j2-vm2 | vm2 | po3-auto-SOW4-M | 1 | 1 | 2 |
| cap-ring-vm1 | vm1 | H-auto-C | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-auto-CR | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-auto-M | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-bulk-C | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-bulk-CR | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-bulk-M | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-realtime-C | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-realtime-CR | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | H-realtime-M | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-auto-C | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-auto-CR | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-auto-M | 8 | 1 | 0 |
| cap-ring-vm1 | vm1 | S-bulk-C | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-bulk-CR | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-bulk-M | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-realtime-C | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-realtime-CR | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | S-realtime-M | 8 | 0 | 0 |
| cap-ring-vm1 | vm1 | sm-H-auto-C | 2 | 0 | 0 |
| cap-ring-vm1 | vm1 | sm-H-auto-M | 2 | 0 | 0 |
| content-null-vm2 | vm2 | auto-H | 12 | 3 | 6 |
| content-null-vm2 | vm2 | auto-S | 12 | 6 | 9 |
| content-null-vm2 | vm2 | realtime-H | 12 | 8 | 18 |
| content-null-vm2 | vm2 | realtime-S | 12 | 7 | 16 |
| content-null2-vm2 | vm2 | auto-H | 18 | 7 | 12 |
| content-null2-vm2 | vm2 | auto-S | 18 | 5 | 7 |
| content-null2-vm2 | vm2 | realtime-H | 46 | 25 | 53 |
| content-null2-vm2 | vm2 | realtime-S | 46 | 27 | 57 |
| content-row2 | vm1 | realtime-S | 1 | 0 | 0 |
| dpid-vm1 | vm1 | auto-H | 40 | 0 | 0 |
| dpid-vm1 | vm1 | bulk-H | 24 | 0 | 0 |
| dpid-vm2 | vm2 | realtime-H | 56 | 56 | 607 |
| entr-outage-vm2 | vm2 | a10p1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a10r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a10r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a10r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a30r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a30r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a30r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a3r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a3r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | a3r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b10p1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b10r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b10r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b10r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b30r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b30r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b30r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b3r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b3r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | b3r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | bns10r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | bns10r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | bns10r3 | 1 | 1 | 0 |
| entr-outage-vm2 | vm2 | bns30r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | bns30r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | bns30r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r10p1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r10r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r10r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r10r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r30r1 | 1 | 1 | 1 |
| entr-outage-vm2 | vm2 | r30r2 | 1 | 1 | 1 |
| entr-outage-vm2 | vm2 | r30r3 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r3r1 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r3r2 | 1 | 0 | 0 |
| entr-outage-vm2 | vm2 | r3r3 | 1 | 0 | 0 |
| evidence-vm2 | vm2 | auto-AD4-F | 6 | 2 | 2 |
| evidence-vm2 | vm2 | auto-AD4-M | 6 | 1 | 0 |
| evidence-vm2 | vm2 | auto-AR1-F | 6 | 0 | 0 |
| evidence-vm2 | vm2 | auto-AR1-M | 6 | 0 | 0 |
| evidence-vm2 | vm2 | auto-SD4-F | 6 | 1 | 0 |
| evidence-vm2 | vm2 | auto-SD4-M | 6 | 3 | 6 |
| evidence-vm2 | vm2 | auto-SR1-F | 6 | 0 | 0 |
| evidence-vm2 | vm2 | auto-SR1-M | 6 | 0 | 0 |
| evidence-vm2 | vm2 | bulk-SD4-F | 6 | 2 | 4 |
| evidence-vm2 | vm2 | bulk-SD4-M | 6 | 3 | 5 |
| evidence-vm2 | vm2 | bulk-SR1-F | 6 | 1 | 2 |
| evidence-vm2 | vm2 | bulk-SR1-M | 6 | 0 | 0 |
| evidence-vm2 | vm2 | realtime-AD4-F | 6 | 3 | 8 |
| evidence-vm2 | vm2 | realtime-AD4-M | 6 | 2 | 3 |
| evidence-vm2 | vm2 | realtime-AR1-F | 6 | 2 | 1 |
| evidence-vm2 | vm2 | realtime-AR1-M | 6 | 1 | 0 |
| evidence-vm2 | vm2 | realtime-SD4-F | 6 | 4 | 8 |
| evidence-vm2 | vm2 | realtime-SD4-M | 6 | 2 | 6 |
| evidence-vm2 | vm2 | realtime-SR1-F | 6 | 1 | 1 |
| evidence-vm2 | vm2 | realtime-SR1-M | 6 | 2 | 2 |
| fo-vm | vm1 | smk-R1-B | 1 | 0 | 0 |
| fo-vm | vm1 | smk-R1-M | 1 | 0 | 0 |
| fo-vm1 | vm1 | R1-B | 12 | 0 | 0 |
| fo-vm1 | vm1 | R1-M | 12 | 0 | 0 |
| fo-vm1 | vm1 | R2-B | 12 | 0 | 0 |
| fo-vm1 | vm1 | R2-M | 12 | 0 | 0 |
| fo-vm1 | vm1 | R3-B | 12 | 0 | 0 |
| fo-vm1 | vm1 | R3-M | 12 | 0 | 0 |
| fo-vm1 | vm1 | R4-B | 12 | 0 | 0 |
| fo-vm1 | vm1 | R4-M | 12 | 0 | 0 |
| fo-vm1 | vm1 | R5-B | 12 | 0 | 0 |
| fo-vm1 | vm1 | R5-M | 12 | 0 | 0 |
| iw10-v4-vm2 | vm2 | I-D4 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | I-H20 | 6 | 1 | 0 |
| iw10-v4-vm2 | vm2 | I-H21 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | I-H22 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | I-H23 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | I-H24 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | I-OW2 | 10 | 9 | 12 |
| iw10-v4-vm2 | vm2 | I-OW4 | 10 | 10 | 22 |
| iw10-v4-vm2 | vm2 | I-OW8 | 4 | 4 | 13 |
| iw10-v4-vm2 | vm2 | I-R1 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | I-U2 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | M-D4 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | M-H20 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | M-H21 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | M-H22 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | M-H23 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | M-H24 | 6 | 1 | 1 |
| iw10-v4-vm2 | vm2 | M-OW2 | 10 | 6 | 7 |
| iw10-v4-vm2 | vm2 | M-OW4 | 10 | 10 | 25 |
| iw10-v4-vm2 | vm2 | M-OW8 | 4 | 4 | 17 |
| iw10-v4-vm2 | vm2 | M-R1 | 6 | 0 | 0 |
| iw10-v4-vm2 | vm2 | M-U2 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-D4 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-H20 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-H21 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-H22 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-H23 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-H24 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-R1 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | I-U2 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | M-D4 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | M-H20 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | M-H21 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | M-H22 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | M-H23 | 6 | 2 | 1 |
| iw10-vm1 | vm1 | M-H24 | 6 | 2 | 3 |
| iw10-vm1 | vm1 | M-R1 | 6 | 0 | 0 |
| iw10-vm1 | vm1 | M-U2 | 6 | 0 | 0 |
| ohold-tcp-diag | vm1 | vm1/A | 12 | 0 | 0 |
| ohold-tcp-diag | vm1 | vm1/Ar | 12 | 0 | 0 |
| ohold-tcp-diag | vm1 | vm1/B0 | 12 | 12 | 144 |
| ohold-tcp-diag | vm1 | vm1/B0r | 12 | 12 | 129 |
| ohold-tcp-diag | vm1 | vm1/Binf | 12 | 0 | 0 |
| ohold-tcp-diag | vm1 | vm1/Bn | 12 | 2 | 2 |
| ohold-tcp-diag | vm2 | vm2/A | 8 | 4 | 13 |
| ohold-tcp-diag | vm2 | vm2/An | 8 | 7 | 19 |
| ohold-tcp-diag | vm2 | vm2/B0 | 8 | 8 | 89 |
| ohold-tcp-diag | vm2 | vm2/Bg | 8 | 5 | 23 |
| ohold-tcp-diag | vm2 | vm2/Bn | 8 | 6 | 16 |
| ohold-vm1 | vm1 | run-c/auto-H | 8 | 0 | 0 |
| ohold-vm1 | vm1 | run-c/auto-S | 8 | 1 | 0 |
| ohold-vm1 | vm1 | run-c/bulk-H | 8 | 0 | 0 |
| ohold-vm1 | vm1 | run-c/bulk-S | 8 | 0 | 0 |
| ohold-vm2 | vm2 | run-h/realtime-H | 56 | 42 | 359 |
| ohold-vm2 | vm2 | run-s/realtime-S | 48 | 22 | 64 |
| quinn-bump-vm2 | vm2 | auto-SD4rl-B | 4 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SD4rl-M | 4 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SO1-B | 4 | 4 | 18 |
| quinn-bump-vm2 | vm2 | auto-SO1-M | 4 | 4 | 28 |
| quinn-bump-vm2 | vm2 | auto-SOW2-B | 4 | 3 | 3 |
| quinn-bump-vm2 | vm2 | auto-SOW2-M | 4 | 4 | 4 |
| quinn-bump-vm2 | vm2 | auto-SOW4-B | 4 | 4 | 7 |
| quinn-bump-vm2 | vm2 | auto-SOW4-M | 4 | 4 | 6 |
| quinn-bump-vm2 | vm2 | auto-SOW8-B | 4 | 4 | 14 |
| quinn-bump-vm2 | vm2 | auto-SOW8-M | 4 | 4 | 12 |
| quinn-bump-vm2 | vm2 | auto-SR1rl-B | 4 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SR1rl-M | 4 | 0 | 0 |
| quinn-bump-vm2 | vm2 | realtime-SD4rl-B | 4 | 1 | 1 |
| quinn-bump-vm2 | vm2 | realtime-SD4rl-M | 4 | 0 | 0 |
| quinn-bump-vm2 | vm2 | realtime-SLRrl-B | 4 | 4 | 347 |
| quinn-bump-vm2 | vm2 | realtime-SLRrl-M | 4 | 4 | 352 |
| quinn-bump-vm2 | vm2 | auto-SD4-B | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SD4-M | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SH23-B | 6 | 1 | 0 |
| quinn-bump-vm2 | vm2 | auto-SH23-M | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SR1-B | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SR1-M | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SU2-B | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | auto-SU2-M | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | realtime-SD4-B | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | realtime-SD4-M | 6 | 2 | 2 |
| quinn-bump-vm2 | vm2 | realtime-SH23-B | 6 | 2 | 3 |
| quinn-bump-vm2 | vm2 | realtime-SH23-M | 6 | 1 | 1 |
| quinn-bump-vm2 | vm2 | realtime-SR1-B | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | realtime-SR1-M | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | realtime-SU2-B | 6 | 0 | 0 |
| quinn-bump-vm2 | vm2 | realtime-SU2-M | 6 | 2 | 5 |
| reg-ring-vm1 | vm1 | H-R-auto-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-R-auto-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-R-bulk-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-R-bulk-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-R-realtime-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-R-realtime-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-N-auto-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-N-auto-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-N-bulk-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-N-bulk-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-N-realtime-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | H-N-realtime-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-N-auto-B | 12 | 1 | 1 |
| reg-ring-vm1 | vm1 | S-N-auto-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-N-bulk-B | 12 | 3 | 3 |
| reg-ring-vm1 | vm1 | S-N-bulk-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-N-realtime-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-N-realtime-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-R-auto-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-R-auto-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-R-bulk-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-R-bulk-M | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-R-realtime-B | 12 | 0 | 0 |
| reg-ring-vm1 | vm1 | S-R-realtime-M | 12 | 0 | 0 |
| rhoid-vm1 | vm1 | Realtime-H | 56 | 56 | 626 |
| rhoid-vm2 | vm2 | Auto-H | 40 | 11 | 17 |
| rhoid-vm2 | vm2 | Bulk-H | 24 | 11 | 16 |
| ring-rl-vm1 | vm1 | H-auto-CRR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-auto-MR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-auto-RR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-bulk-CRR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-bulk-MR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-bulk-RR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-realtime-CRR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-realtime-MR | 4 | 0 | 0 |
| ring-rl-vm1 | vm1 | H-realtime-RR | 4 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p1-a-B | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph1-p1-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p1-b-B | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph1-p1-b-C | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph1-p2-a-B | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p2-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p2-b-B | 2 | 1 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p2-b-C | 2 | 2 | 5 |
| rt-symbol-vm2 | vm2 | ph1-p3-a-B | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph1-p3-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p3-b-B | 2 | 1 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p3-b-C | 2 | 1 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p4-a-B | 2 | 1 | 4 |
| rt-symbol-vm2 | vm2 | ph1-p4-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p4-b-B | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph1-p4-b-C | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph1-p5-a-B | 2 | 1 | 2 |
| rt-symbol-vm2 | vm2 | ph1-p5-a-C | 2 | 2 | 4 |
| rt-symbol-vm2 | vm2 | ph1-p5-b-B | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p5-b-C | 2 | 2 | 2 |
| rt-symbol-vm2 | vm2 | ph1-p6-a-B | 2 | 2 | 7 |
| rt-symbol-vm2 | vm2 | ph1-p6-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph1-p6-b-B | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph1-p6-b-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p1-a-B | 2 | 1 | 3 |
| rt-symbol-vm2 | vm2 | ph2-p1-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p1-b-B | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph2-p1-b-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p2-a-B | 2 | 2 | 1 |
| rt-symbol-vm2 | vm2 | ph2-p2-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p2-b-B | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p2-b-C | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph2-p3-a-B | 2 | 2 | 2 |
| rt-symbol-vm2 | vm2 | ph2-p3-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p3-b-B | 2 | 1 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p3-b-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p4-a-B | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p4-a-C | 2 | 1 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p4-b-B | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph2-p4-b-C | 2 | 1 | 1 |
| rt-symbol-vm2 | vm2 | ph2-p5-a-B | 2 | 2 | 3 |
| rt-symbol-vm2 | vm2 | ph2-p5-a-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p5-b-B | 2 | 1 | 2 |
| rt-symbol-vm2 | vm2 | ph2-p5-b-C | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p6-a-B | 2 | 2 | 7 |
| rt-symbol-vm2 | vm2 | ph2-p6-a-C | 2 | 1 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p6-b-B | 2 | 0 | 0 |
| rt-symbol-vm2 | vm2 | ph2-p6-b-C | 2 | 0 | 0 |
| rt1200-cap-vm2 | vm2 | H-realtime-B | 6 | 4 | 14 |
| rt1200-cap-vm2 | vm2 | H-realtime-C0 | 6 | 3 | 8 |
| rt1200-cap-vm2 | vm2 | H-realtime-C1 | 6 | 4 | 14 |
| rt1200-cap-vm2 | vm2 | S-realtime-B | 6 | 2 | 5 |
| rt1200-cap-vm2 | vm2 | S-realtime-C0 | 6 | 3 | 4 |
| rt1200-cap-vm2 | vm2 | S-realtime-C1 | 6 | 2 | 1 |
| seatmap-vm1 | vm1 | H-N-auto-B | 12 | 0 | 0 |
| seatmap-vm1 | vm1 | H-N-auto-M | 12 | 0 | 0 |
| seatmap-vm1 | vm1 | H-R-realtime-B | 12 | 0 | 0 |
| seatmap-vm1 | vm1 | H-R-realtime-M | 12 | 0 | 0 |
| seatmap-vm1 | vm1 | S-N-realtime-B | 12 | 0 | 0 |
| seatmap-vm1 | vm1 | S-N-realtime-M | 12 | 0 | 0 |
| sxa-vm1 | vm1 | F-D4 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | F-H20 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | F-H21 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | F-H22 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | F-H23 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | F-H24 | 6 | 1 | 0 |
| sxa-vm1 | vm1 | F-R1 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | F-U2 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | M-D4 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | M-H20 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | M-H21 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | M-H22 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | M-H23 | 6 | 6 | 13 |
| sxa-vm1 | vm1 | M-H24 | 6 | 5 | 29 |
| sxa-vm1 | vm1 | M-R1 | 6 | 0 | 0 |
| sxa-vm1 | vm1 | M-U2 | 6 | 0 | 0 |
| tdrain-vm1 | vm1 | auto-S | 18 | 1 | 1 |
| tdrain-vm1 | vm1 | bulk-H | 24 | 0 | 0 |
| tdrain-vm1 | vm1 | auto-H | 40 | 0 | 0 |
| tdrain-vm1 | vm1 | bulk-S | 24 | 3 | 2 |
| tdrain-vm2 | vm2 | realtime-S | 48 | 15 | 49 |
| tdrain-vm2 | vm2 | realtime-H | 56 | 55 | 655 |
| tdseat-vm1 | vm1 | auto-H-85.7 | 42 | 0 | 0 |
| tdseat-vm1 | vm1 | auto-H-none | 12 | 0 | 0 |
| tdseat-vm1 | vm1 | bulk-H-66.9 | 24 | 0 | 0 |
| tdseat-vm1 | vm1 | bulk-H-none | 12 | 0 | 0 |
| tput-diag | vm1 | ML-auto | 2 | 0 | 0 |
| tput-diag | vm1 | ML-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | ML-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | MZ-auto | 2 | 0 | 0 |
| tput-diag | vm1 | MZ-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | MZ-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | QL-auto | 2 | 0 | 0 |
| tput-diag | vm1 | QL-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | QL-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | MA-auto | 2 | 1 | 1 |
| tput-diag | vm1 | MA-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | MA-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | PQ-auto | 2 | 0 | 0 |
| tput-diag | vm1 | PQ-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | PQ-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | Q4-auto | 2 | 0 | 0 |
| tput-diag | vm1 | Q4-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | Q4-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | QA-auto | 2 | 0 | 0 |
| tput-diag | vm1 | QA-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | QA-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | QZ-auto | 2 | 0 | 0 |
| tput-diag | vm1 | QZ-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | QZ-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | SF-auto | 2 | 0 | 0 |
| tput-diag | vm1 | SF-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | SF-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | TQ-auto | 2 | 0 | 0 |
| tput-diag | vm1 | TQ-bulk | 2 | 0 | 0 |
| tput-diag | vm1 | TQ-realtime | 2 | 0 | 0 |
| tput-diag | vm1 | smoke-ML-auto | 1 | 0 | 0 |
| tput-diag | vm1 | smoke-QL-bulk | 1 | 0 | 0 |
| tput-vm1 | vm1 | a-auto | 4 | 0 | 0 |
| tput-vm1 | vm1 | a-bulk | 4 | 0 | 0 |
| tput-vm1 | vm1 | a-realtime | 4 | 0 | 0 |
| tput-vm1 | vm1 | b-auto | 4 | 0 | 0 |
| tput-vm1 | vm1 | b-auto-rl | 4 | 0 | 0 |
| tput-vm1 | vm1 | b-bulk | 4 | 0 | 0 |
| tput-vm1 | vm1 | b-bulk-rl | 4 | 0 | 0 |
| tput-vm1 | vm1 | b-realtime | 4 | 0 | 0 |
| tput-vm1 | vm1 | b-realtime-rl | 4 | 0 | 0 |
| tput-vm1 | vm1 | c-auto | 4 | 0 | 0 |
| tput-vm1 | vm1 | c-bulk | 4 | 0 | 0 |
| tput-vm1 | vm1 | c-realtime | 4 | 0 | 0 |
| release-burst | vm1 | AH-c | 7 | 0 | 0 |
| release-burst | vm1 | AH-D4 | 6 | 0 | 0 |
| release-burst | vm1 | AS-c | 7 | 0 | 0 |
| release-burst | vm1 | AS-D4 | 6 | 0 | 0 |
| release-burst | vm1 | BH-c | 7 | 0 | 0 |
| release-burst | vm1 | BH-D4 | 6 | 0 | 0 |
| release-burst | vm1 | BHfq-D4 | 6 | 0 | 0 |
| release-burst | vm1 | BHns-D4 | 6 | 0 | 0 |
| release-burst | vm1 | BS-c | 7 | 1 | 1 |
| release-burst | vm1 | BS-D4 | 6 | 0 | 0 |
| release-burst | vm1 | RH-c | 6 | 6 | 75 |
| release-burst | vm1 | RH-D4 | 6 | 6 | 65 |
| release-burst | vm1 | RHinf-c | 6 | 0 | 0 |
| release-burst | vm1 | RHinf-D4 | 7 | 0 | 0 |
| release-burst | vm1 | RHinffq-D4 | 6 | 0 | 0 |
| release-burst | vm2 | AH-c | 6 | 2 | 5 |
| release-burst | vm2 | AH-D4 | 6 | 1 | 1 |
| release-burst | vm2 | AS-c | 6 | 3 | 6 |
| release-burst | vm2 | AS-D4 | 6 | 1 | 0 |
| release-burst | vm2 | BH-c | 6 | 2 | 3 |
| release-burst | vm2 | BH-D4 | 6 | 0 | 0 |
| release-burst | vm2 | BHfq-D4 | 5 | 1 | 0 |
| release-burst | vm2 | BHns-D4 | 5 | 1 | 1 |
| release-burst | vm2 | BS-c | 6 | 3 | 4 |
| release-burst | vm2 | BS-D4 | 6 | 4 | 8 |
| release-burst | vm2 | RH-c | 6 | 6 | 80 |
| release-burst | vm2 | RH-D4 | 6 | 6 | 92 |
| release-burst | vm2 | RHinf-c | 6 | 4 | 15 |
| release-burst | vm2 | RHinf-D4 | 6 | 5 | 11 |
| release-burst | vm2 | RHinffq-D4 | 5 | 5 | 10 |

release-burst: rows come from the extracted tgz; its "stall%" column in `cells.txt` is a different quantity (reader stall), not this one.

release-burst was split by VM from the tgz paths: VM1 13/95 stall rows (144 s), VM2 44/87 (240 s); VM2 shows it on the same cells (AS, AH, BS, BH, RH, ...), see the table.
