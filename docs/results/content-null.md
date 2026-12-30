# Content row: null bands from VM2 and where the sigma < 1 comes from (2026-12-25)

Session: github main `8bd4c36a` binary (sha256 `bc425ad9...`), rig `content-row` (scorer `3c6451aa`), 12 passes, arms A B B A A B B A A B B A,
4 cells (Realtime/Auto x S/H), row D4 + `--content-udp 600`, 120 s. Clean finish (driver.log ends DRIVER-DONE; no HARD-STOP/ABORT; 48 rows).
Data: `evidence\release\content-null-vm2\` (content.txt, content-recv/sent.txt, iperf.json, ARM, meta.txt, driver.log, plus counters.txt, entr-client/server.log, row.txt,
retrans.txt for the attribution; scrubbed, grep 0 hits). Bands: `python -I tools/soak/content_stream.py bands <dir> --delta D` (copies of the outputs at the end).
Helper scripts for the attribution: `content-null-vm2/_attr.py`, `_win.py` (host-side, read the same files).

## 1. Finding that changes the reading: sigma < 1 is a receiver-window artifact of the rig, not loss

The receiver runs `DUR-2` = 118 s; in every row it stops reading about 105.6 s (103.9-106.7) after the first send, while the stream runs 110 s. The packets sent
after that are unread. Evidence, all 48 rows:

- In every row the lost sequence numbers are dominated by ONE contiguous run at the end of the stream: the run is 2 044-3 681 packets (3.4-6.1 s of the stream), and the
  lost seqs below the highest received seq (`interior`) number 0-373, mean 4-83 per cell.
- The receiver namespace counts `UdpNoPorts` (datagram to a closed port) = 1 876-3 514 per row, mean 2 446 (Realtime S), 2 632 (Realtime H), 2 684 (Auto S), 2 502 (Auto H);
  the lost count is 2 613 / 2 828 / 2 815 / 2 724. So 94-95 % of "lost" arrived at the receiving host after the receiver had closed.
- Last arrival is 105.2-106.0 s after the first send in all cells; the row-to-row spread of that instant (sd about 0.4-0.5 s = 240-320 packets) IS the sd of `lost`/`sigma`
  (sd_pooled `lost` 99-336): the band on raw sigma/lost measures when the receiver happened to close, not the network.
- The pilot's 2 747 lost (sigma 0.9584, Realtime S, main) is the same: it sits inside this session's tail-length range (Realtime S raw lost 2 061-2 918).

Consequence: raw `sigma`, `lost`, `ln sigma` cannot score anything until the receiver outlives the stream. Fix (rig only, next session): receiver duration `DUR + 10`
(or until the sender's end), so the window covers 110 s plus the delay. Until then the in-window version below is the usable readout (windowed: seq < (last arrival - first send) x 600 - 600,
i.e. the packets that had a full second of margin before the close; computed by `_win.py`).

Not the receiver's fault, noted: the receive-window start/stop timing relative to the sender is not logged; why the receiver closes 12 s before `DUR-2` after its start
(i.e. the sender starts about 12 s after the receiver) is not explained by the logs (python start and `spawn` wait are the candidates).

## 2. Attribution of the loss that is real (inside the window)

Per cell, mean over 12 passes (`_attr.py`, `_win.py`):

| cell | lost (raw) | tail run | UdpNoPorts | lost in window | refused sends | entrance drops (client ENTR `drop`, whole row, all flows) |
|---|---|---|---|---|---|---|
| Realtime S | 2 613 | 2 586 | 2 446 | 27 (sigma_win 0.9995) | 7.2 | 9.8 (max 39) |
| Realtime H | 2 828 | 2 782 | 2 632 | 46 (0.9993) | 6.7 | 12.0 (max 32) |
| Auto S | 2 815 | 2 812 | 2 684 | 4 (0.99994) | 6.7 | 24.4 (max 41) |
| Auto H | 2 724 | 2 642 | 2 502 | 83 (0.9987) | 6.3 | 0.2 (max 2) |

Where the in-window loss goes:
- Socket / host: refused sends 5-10 per row; `IpOutDiscards` in the sender app namespace equals the refused count in all 48 rows, `UdpSndbufErrors` = 0, so the refusal is an
  IP-output discard (the app veth), not the socket buffer. `UdpRcvbufErrors` and `UdpInErrors` at the receiver = 0 in all 48 rows (so no receive-buffer loss). The 5-10 are 20-40 % of the Realtime S in-window loss (27) and the rest of nothing for Auto S (4).
- Entrance: the client entrance's `drop` counter is cumulative over the row and counts all flows; the bulk iperf flow is the one dropped. In Auto S it is 24 per row
  against 4 lost content packets in the window, so it cannot be the content stream's loss there; in Realtime S 9.8 (mean) against 27 lost (7 refused) it is an upper
  bound of about a third. The server entrance `drop` is 0 (one pass: 1) and is the wrong direction (D4 data goes client to server).
- The remainder (Realtime S about 10-15 packets per 62 800, 0.02 %; Realtime H about 35; Auto H about 75, one pass 373) is wire/engine: netem loss 0.5/1 % per path is recovered by the
  engine for the stream except these. Bursty (runs, not single losses: `nruns` 6-21 per row, `single` about half), which fits a path stall rather than independent drops. This part
  cannot be split further with these logs (no per-path tx/rx per packet).
- About 140 tail packets per row (about 5 % of the tail run) are neither read nor counted as UdpNoPorts. They are the packets still inside the tunnel when the namespace counters were taken
  or lost on the wire like the in-window loss; the logs do not separate them. This does not touch the in-window numbers.

So: nothing in the entrance stage, the socket or the wire produces a 4 % loss; the 4 % is the unread tail. Real loss on main is 0.01-0.13 % at these cells.

## 3. Bands (n = 6 + 6, same binary; band95 = 2.228 x sd_pooled x sqrt(2/6), the 95 % half-width of a difference of arm means)

RAW metrics, no lambda; u0 = ln g - delta ln d_mean (the `u` rows with no `--lam`); full tables are appended at the end. Selected (mean of all 12, band95):

| metric | realtime-S | realtime-H | auto-S | auto-H |
|---|---|---|---|---|
| gp_mbit | 15.18, diff +0.0861, band 0.419 (3% of mean) | 21.27, diff +0.337, band 1.31 (6% of mean) | 18.13, diff -0.0694, band 0.366 (2% of mean) | 51.93, diff +2.3, band 2.69 (5% of mean) |
| sigma | 0.9604, diff +0.0006, band 0.0066 (1% of mean) | 0.9571, diff -0.0044, band 0.0063 (1% of mean) | 0.9573, diff +0.0016, band 0.0019 (0% of mean) | 0.9587, diff +0.002, band 0.0053 (1% of mean) |
| lost | 2613, diff -40, band 432 (17% of mean) | 2828, diff +290, band 412 (15% of mean) | 2815, diff -104, band 127 (5% of mean) | 2724, diff -128, band 347 (13% of mean) |
| reorder | 0, diff +0, band 0 (-) | 0, diff +0, band 0 (-) | 0, diff +0, band 0 (-) | 0, diff +0, band 0 (-) |
| d_mean | 89.97, diff +9.42, band 24.2 (27% of mean) | 50.69, diff +4.18, band 13.6 (27% of mean) | 176.2, diff +6.08, band 21.4 (12% of mean) | 60.3, diff -19.2, band 18.4 (31% of mean) |
| d_p50 | 73.59, diff +8.44, band 12.4 (17% of mean) | 41.34, diff +0.159, band 0.725 (2% of mean) | 161.3, diff +1.49, band 13.6 (8% of mean) | 47.61, diff -1.17, band 1.34 (3% of mean) |
| d_p95 | 173, diff +24.8, band 50 (29% of mean) | 65.97, diff +14.9, band 26.6 (40% of mean) | 375.2, diff +21.4, band 57.7 (15% of mean) | 84.17, diff -16.8, band 18 (21% of mean) |
| d_p99 | 520.1, diff -74.2, band 684 (131% of mean) | 491.6, diff +73.9, band 511 (104% of mean) | 703.1, diff +135, band 423 (60% of mean) | 430.1, diff -539, band 538 (125% of mean) |
| late2 | 4948, diff +543, band 2.48e+03 (50% of mean) | 1549, diff +835, band 1.29e+03 (83% of mean) | 5190, diff +345, band 1.45e+03 (28% of mean) | 1646, diff -1.13e+03, band 1.34e+03 (81% of mean) |
| late3 | 1465, diff -267, band 1.51e+03 (103% of mean) | 1283, diff +836, band 1.28e+03 (100% of mean) | 1244, diff +428, band 1.22e+03 (98% of mean) | 1096, diff -1.21e+03, band 1.31e+03 (119% of mean) |
| late5 | 755.3, diff -106, band 1.06e+03 (140% of mean) | 1168, diff +752, band 1.2e+03 (103% of mean) | 459.7, diff +391, band 717 (156% of mean) | 964.6, diff -1.24e+03, band 1.22e+03 (126% of mean) |
| late10 | 409.6, diff +87.5, band 976 (238% of mean) | 733.5, diff +259, band 958 (131% of mean) | 22.75, diff -45.5, band 101 (446% of mean) | 745.7, diff -1.21e+03, band 1.08e+03 (145% of mean) |

u0 (no lambda term):
| u0 | realtime-S | realtime-H | auto-S | auto-H |
|---|---|---|---|---|
| delta=50 (Realtime preset) | -221.3, diff -4.98, band 12.9 | -192.3, diff -4.44, band 12.9 | -255.5, diff -1.51, band 5.85 | -199.5, diff +14.5, band 13.6 |
| delta=50 u_ln (mean ln d) | -210.2, diff -4.24, band 6.73 | -182.1, diff -1.54, band 3.21 | -242.7, diff -0.304, band 4.16 | -189.6, diff +3.58, band 3.55 |
| delta=0.5 (Auto preset) | 0.4791, diff -0.0441, band 0.133 | 1.103, diff -0.0292, band 0.179 | 0.3135, diff -0.019, band 0.0689 | 1.915, diff +0.189, band 0.173 |
| delta=0.5 u_ln | 0.5905, diff -0.0367, band 0.0662 | 1.204, diff -0.0002, band 0.0879 | 0.4412, diff -0.0069, band 0.0503 | 2.013, diff +0.0793, band 0.0776 |

Presets: Realtime cells are scored at delta 50, Auto cells at delta 0.5 (the bold-relevant cells: Realtime S/H in the delta=50 rows, Auto S/H in the delta=0.5 rows;
the other combinations are shown for completeness).

ln sigma term (lambda x ln sigma, kept apart from u0; mean over 12, band95 of the arm difference, raw = what the rig reports now, window = after the section-1 correction):

| cell | ln sigma raw: mean, band | ln sigma window: mean, band |
|---|---|---|
| Realtime S | -0.0404, 0.0068 | -0.00043, 0.00053 |
| Realtime H | -0.0438, 0.0065 | -0.00073, 0.0011 |
| Auto S | -0.0436, 0.0020 | -0.00006, 0.00025 |
| Auto H | -0.0422, 0.0055 | -0.0013, 0.0018 |

Times lambda (lambda = 49: the last value the brief's example used): raw band 0.1-0.33 nats, windowed 0.01-0.09; against a u0 band of 13 (Realtime) / 0.07-0.17 (Auto) the
windowed term is invisible at Realtime and comparable at Auto only for lambda of the order of 50 (0.0123 at lambda 49 for Auto S; 0.088 for Auto H).

## 4. Which metrics are too wide at n = 6 (flag)

Rule: band95 as a share of the metric's mean; a metric is "usable" only when a candidate effect clearly exceeds the band.
- Usable: goodput (band 2-6 % of the mean; the iperf 0.95x rail is not resolvable in H cells at 5-6 %, resolvable in S at 2-3 %), d_p50 (2-17 %; Realtime H and Auto H 2-3 %, Realtime S 17 %), d_mean in Auto S (12 %),
  d_p95 in Auto S (15 %), window `lost` / sigma after the rig fix (the 27-83 in-window packets have Poisson-like sd; not measured as a band yet).
- Marginal: d_mean (27-31 % in Realtime S/H and Auto H), d_p95 (21-40 %), late2 (28-83 %).
- Too wide, unusable at n = 6: d_p99 (60-131 %), late3 (98-119 %), late5 (103-156 %), late10 (131-446 %; Auto S's late10 is 0 in A and 45 in B, i.e. a tail event), and the
  raw `sigma` / `lost` (receiver-close artifact, section 1).
- u0 at delta = 50: band 12.9-13.6 nats = a delay ratio of exp(13/50) = 1.30; the Realtime delay rail is 1.129 (6.0 nats), so a rail break is NOT resolvable at n = 6 in either Realtime cell.
  With the mean of ln d (`u_ln`) the band is 3.2 (H) / 6.7 (S); still at the rail in S. At delta = 0.5: band 0.069 (Auto S) and 0.173 (Auto H); the Auto rail 1.25 is 0.11 nats,
  resolvable in Auto S only.
- Auto H: the null itself produced a "significant" difference (d_mean diff -19.2 vs band 18.4, d_p99 -539 vs 538; late counts 1 081 vs 2 211 between arms). Single-pass spread
  there is a heavy-tailed late-packet count (a few passes with a bad tail), so one n = 6 comparison on d_mean/late in H cells can fail by chance (about 1 in 20 per metric; many metrics are read).
- The late counts differ little between hints in S (late2: Realtime S 4 948, Auto S 5 190), so the Auto resend-closed rate is not obviously half of Realtime's; the K-based
  sizing in content-row.md section 2 is not tested by this data (the late counts are an indirect signal and their bands are 28-83 %, far wider than the 12.5 % the sizing
  assumed on `rtx_n`). Use the client `[SUCC]` `rtx_n` per row, or fix the window and use windowed `lost`.

## 5. Open
- Rig fix before the next content session: receiver `DUR + 10` (or stop on a sender-done marker) and log the receiver's start time; the 9-10 refused sends per row (IP output discard on the app veth)
  are 0.01 % of n, not worth a retry; count them separately as `refused`.
- Re-aggregation of this session with the window (done here by `_win.py`) is a post-hoc cut; a new null run with the fixed receiver should replace it for any score on sigma.

## Appendix: full `bands` output
### delta = 50
```
## auto-H/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	53.0808	50.7791	+2.3017	2.0950	2.6949	2.3313
ln_gp	3.9709	3.9270	+0.0439	0.0400	0.0515	0.0445
sigma	0.9597	0.9577	+0.0020	0.0041	0.0053	0.0040
lost	2660.0000	2788.1667	-128.1667	269.8998	347.1819	265.9014
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	50.6811	69.9120	-19.2309	14.3103	18.4079	16.9420
d_lnmean	3.8356	3.9064	-0.0707	0.0547	0.0704	0.0639
d_p50	47.0207	48.1922	-1.1715	1.0431	1.3417	1.1676
d_p95	75.7850	92.5468	-16.7618	14.0071	18.0178	15.9683
d_p99	160.7526	699.4951	-538.7425	418.5834	538.4390	488.3042
late2	1081.3333	2211.3333	-1130.0000	1037.9193	1335.1134	1152.2099
late3	491.1667	1700.1667	-1209.0000	1015.9844	1306.8978	1156.2984
late5	342.3333	1586.8333	-1244.5000	945.4477	1216.1638	1111.3078
late10	142.6667	1348.6667	-1206.0000	842.2162	1083.3733	1020.5430
u	-192.1958	-206.7117	+14.5159	10.5443	13.5635	12.5913
u_ln	-187.8116	-191.3921	+3.5806	2.7594	3.5495	3.2278
## auto-S/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	18.0953	18.1647	-0.0694	0.2844	0.3659	0.2736
ln_gp	2.8955	2.8994	-0.0039	0.0157	0.0203	0.0152
sigma	0.9581	0.9566	+0.0016	0.0015	0.0019	0.0016
lost	2763.3333	2867.1667	-103.8333	99.0263	127.3812	108.8812
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	179.2487	173.1688	+6.0799	16.6467	21.4133	16.1865
d_lnmean	4.9155	4.9095	+0.0060	0.0646	0.0831	0.0616
d_p50	162.0719	160.5819	+1.4900	10.5726	13.6000	10.1106
d_p95	385.8943	364.4489	+21.4454	44.8549	57.6985	44.2096
d_p99	770.4492	635.8329	+134.6164	329.1803	423.4366	321.6381
late2	5362.1667	5017.1667	+345.0000	1128.2640	1451.3270	1090.7408
late3	1458.5000	1030.0000	+428.5000	946.9695	1218.1213	930.2174
late5	655.3333	264.0000	+391.3333	557.2719	716.8391	569.2854
late10	0.0000	45.5000	-45.5000	78.8083	101.3740	78.8083
u	-256.2587	-254.7485	-1.5103	4.5460	5.8477	4.4057
u_ln	-242.8787	-242.5747	-0.3039	3.2320	4.1574	3.0857
## realtime-H/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	21.4412	21.1044	+0.3367	1.0215	1.3140	0.9897
ln_gp	3.0641	3.0488	+0.0153	0.0484	0.0623	0.0468
sigma	0.9549	0.9593	-0.0044	0.0049	0.0063	0.0052
lost	2973.3333	2682.8333	+290.5000	320.3405	412.0656	341.0346
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	52.7846	48.6007	+4.1839	10.5590	13.5824	10.3020
d_lnmean	3.7195	3.6884	+0.0311	0.0493	0.0634	0.0497
d_p50	41.4238	41.2649	+0.1589	0.5632	0.7245	0.5434
d_p95	73.4343	58.5094	+14.9249	20.6693	26.5877	21.1927
d_p99	528.5236	454.6662	+73.8574	397.4768	511.2889	380.9370
late2	1966.3333	1131.6667	+834.6667	1003.0380	1290.2443	1051.0107
late3	1701.1667	865.1667	+836.0000	997.1987	1282.7329	1046.2374
late5	1543.5000	791.6667	+751.8333	933.6903	1201.0398	972.9774
late10	862.8333	604.1667	+258.6667	744.5633	957.7589	722.6511
u	-194.5450	-190.1091	-4.4359	10.0659	12.9481	9.8731
u_ln	-182.9109	-181.3704	-1.5405	2.4981	3.2134	2.5141
## realtime-S/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	15.2215	15.1355	+0.0861	0.3255	0.4187	0.3136
ln_gp	2.7225	2.7168	+0.0057	0.0215	0.0277	0.0208
sigma	0.9607	0.9601	+0.0006	0.0051	0.0066	0.0049
lost	2593.0000	2633.0000	-40.0000	335.5175	431.5884	320.5847
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	94.6809	85.2567	+9.4243	18.8200	24.2088	18.6069
d_lnmean	4.3009	4.2160	+0.0849	0.1048	0.1348	0.1093
d_p50	77.8116	69.3671	+8.4445	9.6715	12.4407	10.2216
d_p95	185.4466	160.6088	+24.8378	38.8946	50.0316	39.2876
d_p99	482.9799	557.2180	-74.2381	531.4194	683.5841	508.1696
late2	5219.6667	4677.0000	+542.6667	1931.5828	2484.6653	1863.3690
late3	1331.6667	1598.6667	-267.0000	1174.8108	1511.2019	1128.7834
late5	702.3333	808.3333	-106.0000	823.4956	1059.2924	787.1213
late10	453.3333	365.8333	+87.5000	758.5857	975.7964	724.7251
u	-223.8228	-218.8435	-4.9792	9.9899	12.8504	9.8736
u_ln	-212.3233	-208.0823	-4.2409	5.2347	6.7336	5.4604

```
### delta = 0.5
```
## auto-H/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	53.0808	50.7791	+2.3017	2.0950	2.6949	2.3313
ln_gp	3.9709	3.9270	+0.0439	0.0400	0.0515	0.0445
sigma	0.9597	0.9577	+0.0020	0.0041	0.0053	0.0040
lost	2660.0000	2788.1667	-128.1667	269.8998	347.1819	265.9014
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	50.6811	69.9120	-19.2309	14.3103	18.4079	16.9420
d_lnmean	3.8356	3.9064	-0.0707	0.0547	0.0704	0.0639
d_p50	47.0207	48.1922	-1.1715	1.0431	1.3417	1.1676
d_p95	75.7850	92.5468	-16.7618	14.0071	18.0178	15.9683
d_p99	160.7526	699.4951	-538.7425	418.5834	538.4390	488.3042
late2	1081.3333	2211.3333	-1130.0000	1037.9193	1335.1134	1152.2099
late3	491.1667	1700.1667	-1209.0000	1015.9844	1306.8978	1156.2984
late5	342.3333	1586.8333	-1244.5000	945.4477	1216.1638	1111.3078
late10	142.6667	1348.6667	-1206.0000	842.2162	1083.3733	1020.5430
u	2.0093	1.8206	+0.1886	0.1344	0.1729	0.1617
u_ln	2.0531	1.9738	+0.0793	0.0604	0.0776	0.0709
## auto-S/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	18.0953	18.1647	-0.0694	0.2844	0.3659	0.2736
ln_gp	2.8955	2.8994	-0.0039	0.0157	0.0203	0.0152
sigma	0.9581	0.9566	+0.0016	0.0015	0.0019	0.0016
lost	2763.3333	2867.1667	-103.8333	99.0263	127.3812	108.8812
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	179.2487	173.1688	+6.0799	16.6467	21.4133	16.1865
d_lnmean	4.9155	4.9095	+0.0060	0.0646	0.0831	0.0616
d_p50	162.0719	160.5819	+1.4900	10.5726	13.6000	10.1106
d_p95	385.8943	364.4489	+21.4454	44.8549	57.6985	44.2096
d_p99	770.4492	635.8329	+134.6164	329.1803	423.4366	321.6381
late2	5362.1667	5017.1667	+345.0000	1128.2640	1451.3270	1090.7408
late3	1458.5000	1030.0000	+428.5000	946.9695	1218.1213	930.2174
late5	655.3333	264.0000	+391.3333	557.2719	716.8391	569.2854
late10	0.0000	45.5000	-45.5000	78.8083	101.3740	78.8083
u	0.3039	0.3230	-0.0190	0.0535	0.0689	0.0520
u_ln	0.4377	0.4447	-0.0069	0.0391	0.0503	0.0374
## realtime-H/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	21.4412	21.1044	+0.3367	1.0215	1.3140	0.9897
ln_gp	3.0641	3.0488	+0.0153	0.0484	0.0623	0.0468
sigma	0.9549	0.9593	-0.0044	0.0049	0.0063	0.0052
lost	2973.3333	2682.8333	+290.5000	320.3405	412.0656	341.0346
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	52.7846	48.6007	+4.1839	10.5590	13.5824	10.3020
d_lnmean	3.7195	3.6884	+0.0311	0.0493	0.0634	0.0497
d_p50	41.4238	41.2649	+0.1589	0.5632	0.7245	0.5434
d_p95	73.4343	58.5094	+14.9249	20.6693	26.5877	21.1927
d_p99	528.5236	454.6662	+73.8574	397.4768	511.2889	380.9370
late2	1966.3333	1131.6667	+834.6667	1003.0380	1290.2443	1051.0107
late3	1701.1667	865.1667	+836.0000	997.1987	1282.7329	1046.2374
late5	1543.5000	791.6667	+751.8333	933.6903	1201.0398	972.9774
late10	862.8333	604.1667	+258.6667	744.5633	957.7589	722.6511
u	1.0880	1.1172	-0.0292	0.1393	0.1791	0.1337
u_ln	1.2043	1.2046	-0.0002	0.0683	0.0879	0.0651
## realtime-S/D4  n_A=6 n_B=6  (band = 95% half-width of a difference of two n-pass arm means, t*sd_pooled*sqrt(2/n), n=6; sd_all = sd over all passes)
metric	mean_A	mean_B	diff	sd_pooled	band95	sd_all
gp_mbit	15.2215	15.1355	+0.0861	0.3255	0.4187	0.3136
ln_gp	2.7225	2.7168	+0.0057	0.0215	0.0277	0.0208
sigma	0.9607	0.9601	+0.0006	0.0051	0.0066	0.0049
lost	2593.0000	2633.0000	-40.0000	335.5175	431.5884	320.5847
reorder	0.0000	0.0000	+0.0000	0.0000	0.0000	0.0000
d_mean	94.6809	85.2567	+9.4243	18.8200	24.2088	18.6069
d_lnmean	4.3009	4.2160	+0.0849	0.1048	0.1348	0.1093
d_p50	77.8116	69.3671	+8.4445	9.6715	12.4407	10.2216
d_p95	185.4466	160.6088	+24.8378	38.8946	50.0316	39.2876
d_p99	482.9799	557.2180	-74.2381	531.4194	683.5841	508.1696
late2	5219.6667	4677.0000	+542.6667	1931.5828	2484.6653	1863.3690
late3	1331.6667	1598.6667	-267.0000	1174.8108	1511.2019	1128.7834
late5	702.3333	808.3333	-106.0000	823.4956	1059.2924	787.1213
late10	453.3333	365.8333	+87.5000	758.5857	975.7964	724.7251
u	0.4571	0.5012	-0.0441	0.1035	0.1332	0.1014
u_ln	0.5721	0.6088	-0.0367	0.0514	0.0662	0.0527

```
### In-window metrics (`_win.py`)
```
cell metric meanA meanB diff sd_pooled band95
auto-H	qcut	62790 62781 +9.5 239.6 308.3
auto-H	lost_win	25 139.83 -114.8 88.2 113.5
auto-H	sigma_win	0.9996 0.99777 +0.001831 0.001407 0.00181
auto-H	lnsig_raw	-0.041148 -0.043168 +0.002019 0.004256 0.005475
auto-H	lnsig_win	-0.00039843 -0.002233 +0.001835 0.001412 0.001816
auto-H	span	105.65 105.64 +0.01569 0.3993 0.5136
auto-S	qcut	62741 62603 +138 98.67 126.9
auto-S	lost_win	7.5 0 +7.5 12.31 15.84
auto-S	sigma_win	0.99988 1 -0.0001195 0.0001962 0.0002524
auto-S	lnsig_raw	-0.042771 -0.044415 +0.001645 0.00157 0.00202
auto-S	lnsig_win	-0.00011957 0 -0.0001196 0.0001963 0.0002525
auto-S	span	105.57 105.34 +0.2302 0.1647 0.2118
realtime-H	qcut	62516 62761 -245 321.2 413.2
realtime-H	lost_win	68.833 22.5 +46.33 53.81 69.22
realtime-H	sigma_win	0.9989 0.99964 -0.0007392 0.0008592 0.001105
realtime-H	lnsig_raw	-0.046111 -0.041506 -0.004605 0.005085 0.006541
realtime-H	lnsig_win	-0.0010999 -0.00035977 -0.0007401 0.0008602 0.001107
realtime-H	span	105.19 105.6 -0.4085 0.5352 0.6885
realtime-S	qcut	62886 62840 +46.17 321.2 413.2
realtime-S	lost_win	25.167 29.333 -4.167 25.81 33.2
realtime-S	sigma_win	0.9996 0.99953 +6.636e-05 0.0004111 0.0005288
realtime-S	lnsig_raw	-0.040098 -0.040717 +0.0006189 0.005283 0.006795
realtime-S	lnsig_win	-0.00040063 -0.00046714 +6.651e-05 0.0004114 0.0005292
realtime-S	span	105.81 105.73 +0.07677 0.5354 0.6887
window lost: mean 39.8 min 0 max 373
```
