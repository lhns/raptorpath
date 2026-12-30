# The delivery price lambda swept at Realtime: the curve (2026-12-29)

Registration: `reg-delivery-price.md`, section "Sweep" (frozen 2026-12-29T01:16:44Z). No clause is judged; this is the curve for the
owner. One binary (main `6539733e`, sha256 `8dc4fa91...b641`), three cells, three arms, 29 interleaved passes per cell (87 rows per
cell, 261 rows in all). All 261 rows: gate ok, C0 ok, C1 ok, C2 ok (witnesses at 1 on every row; max(kept lambda*) <= lambda_arm <
min(given-up lambda*) holds on both ends).

Arms: **A** lambda = inf (never give up; the shipped Realtime point), **Bm** lambda = 124.45 (lambda_m, the registered rule on the
measured lambda*), **B0** lambda = 0 (give up as soon as a resend beats the wait). Cells: **RT-H** Realtime 100+50 Mbit links (row D4),
**RT-S** 20+10 Mbit links (D4), **O1-S** 20+10 Mbit links with path 0 dark both ways for 30 s from t = 40 s (row O1). Links 20/40 ms
one-way, loss 0.5/1 %, 200 B content at 600 pps, 66 000 packets scheduled per row.

Intervals: 95 %, paired by pass (arm minus A of the same pass), t with df 28 (2.048). "Lost" = scheduled content packets never
delivered. d_p95 is recomputed from `content-recv.txt` (first copy of each seq; matches `content.txt` to 1e-6). Inner-TCP goodput
(iperf, Mbit/s) is reported only.

## The curve (means over 29 rows; difference to A with its 95 % interval)

### RT-H (100+50 Mbit)

| | A (inf) | Bm (124.45) | Bm - A | B0 (0) | B0 - A |
|---|---|---|---|---|---|
| delivered share sigma | 1.00000 | 0.99979 | -0.00021 [-0.00024, -0.00018] | 0.99961 | -0.00039 [-0.00045, -0.00033] |
| lost per row (of 66 000) | 0.83 | 14.2 | +13.3 [+11.1, +15.6] | 25.7 | +24.9 [+21.1, +28.6] |
| d_mean (ms) | 52.0 | 34.8 | -17.2 [-22.3, -12.2] | 31.1 | -20.9 [-25.5, -16.3] |
| ln d_mean (mean of per-row ln) | 3.929 | 3.523 | -0.406 [-0.524, -0.289] | 3.429 | -0.501 [-0.602, -0.400] |
| d_p95 (ms) | 137.0 | 79.9 | -57.1 [-74.4, -39.9] | 68.1 | -68.9 [-83.0, -54.9] |
| give-ups (gauge count) | 0 | 1549 | | 4878 | |
| floors received / late | 0 / 0 | 15.9 / 6.1 | | 127.6 / 31.2 | |
| inner TCP (Mbit/s) | 62.5 | 52.0 | -10.5 [-14.9, -6.0] | 41.6 | -20.8 [-25.9, -15.8] |
| inner TCP, ln | 4.123 | 3.936 | -0.187 [-0.268, -0.107] | 3.698 | -0.425 [-0.535, -0.315] |

### RT-S (20+10 Mbit)

| | A (inf) | Bm (124.45) | Bm - A | B0 (0) | B0 - A |
|---|---|---|---|---|---|
| delivered share sigma | 1.00000 | 0.99973 | -0.00027 [-0.00030, -0.00023] | 0.99967 | -0.00033 [-0.00038, -0.00029] |
| lost per row | 0.00 | 17.0 | +17.0 [+14.8, +19.2] | 21.4 | +21.4 [+18.3, +24.5] |
| d_mean (ms) | 65.8 | 62.0 | -3.8 [-6.4, -1.2] | 54.4 | -11.3 [-15.2, -7.4] |
| ln d_mean | 4.183 | 4.124 | -0.058 [-0.100, -0.016] | 3.983 | -0.200 [-0.275, -0.125] |
| d_p95 (ms) | 135.8 | 129.6 | -6.2 [-10.1, -2.2] | 118.1 | -17.7 [-23.7, -11.6] |
| give-ups (gauge count) | 0 | 7153 | | 7049 | |
| floors received / late | 0 / 0 | 11.2 / 6.0 | | 96.1 / 24.8 | |
| inner TCP (Mbit/s) | 15.11 | 15.13 | +0.03 [-0.26, +0.32] | 14.49 | -0.61 [-1.19, -0.04] |
| inner TCP, ln | 2.715 | 2.716 | +0.001 [-0.019, +0.021] | 2.668 | -0.047 [-0.090, -0.004] |

### O1-S (20+10 Mbit, path 0 dark 30 s)

| | A (inf) | Bm (124.45) | Bm - A | B0 (0) | B0 - A |
|---|---|---|---|---|---|
| delivered share sigma (row) | 1.00000 | 0.99100 | -0.00900 [-0.01063, -0.00738] | 0.98769 | -0.01231 [-0.01367, -0.01095] |
| lost per row | 0.45 | 594 | +594 [+486, +701] | 813 | +812 [+722, +903] |
| d_mean (ms) | 73.9 | 35.7 | -38.2 [-45.9, -30.6] | 31.8 | -42.1 [-50.0, -34.2] |
| ln d_mean | 4.271 | 3.566 | -0.705 [-0.819, -0.592] | 3.454 | -0.817 [-0.933, -0.701] |
| d_p95 (ms) | 206.0 | 59.2 | -146.8 [-178.8, -114.7] | 56.9 | -149.2 [-187.2, -111.2] |
| delay in the dark window (ms) | 144.5 | 44.9 | -99.7 [-124.5, -74.8] | 47.6 | -96.9 [-124.2, -69.6] |
| delay in the 30 s after (ms) | 51.2 | 30.7 | -20.5 [-24.9, -16.1] | 25.8 | -25.4 [-29.2, -21.5] |
| delay outside (pre + rest, ms) | 45.1 | 33.3 | -11.8 [-15.3, -8.3] | 26.4 | -18.7 [-21.2, -16.3] |
| share delivered in the dark window | 0.99998 | 0.96815 | -0.0318 [-0.0377, -0.0259] | 0.95655 | -0.0434 [-0.0485, -0.0384] |
| lost in the dark window | 0.45 | 574 | +573 [+467, +680] | 783 | +783 [+692, +874] |
| share delivered in the 30 s after | 1.00000 | 0.99993 | -0.00007 | 0.99971 | -0.00029 |
| give-ups (gauge count) | 0 | 1336 | | 2207 | |
| floors received / late | 0 / 0 | 55.4 / 5.2 | | 133.8 / 15.6 | |
| inner TCP (Mbit/s) | 12.73 | 9.82 | -2.91 [-3.65, -2.17] | 6.97 | -5.76 [-6.19, -5.33] |
| inner TCP, ln | 2.541 | 2.271 | -0.271 [-0.344, -0.198] | 1.938 | -0.604 [-0.651, -0.557] |

Give-up share of judged verdicts (gauge): RT-H Bm 0.27, B0 1.00; RT-S Bm 0.85, B0 1.00; O1-S Bm 0.47, B0 1.00. Median lambda* over
the defined verdicts (reported only): RT-H about 73-91, RT-S about 149-166, O1-S see `s3/score.txt`. The give-up counts are the
gauge's per-tick counts (a seq can be counted at more than one tick), so read them as ordering, not as packets.

## In plain words

- **lambda = inf (A).** Nothing is ever given up. Delivery is complete (0 to 1 lost packets per row of 66 000), at the full natural
  delay: 52 ms mean on the fast links, 66 ms on the slow links, and 74 ms mean with a p95 of 206 ms (and 145 ms inside the dark
  window) when a path goes dark.
- **lambda = 124.45 (Bm).** A packet is given up once waiting for the late copy costs more than the delay it would add (price 124.45
  in units of the delay the loss is worth). It buys: -17 ms mean (-33 %) and -57 ms p95 on the fast links; only -4 ms (-6 %) on the slow
  steady links; -38 ms mean (-52 %) and -147 ms p95 (-71 %) across the outage, with the dark-window delay down from 145 to 45 ms. It
  costs: 0.02 to 0.03 % of the packets in steady rows (14 to 17 per 66 000) and 0.9 % across the outage (3.2 % of the dark window). The
  inner TCP is down 17 % (ln -0.19) on the fast links and 23 % (ln -0.27) in the outage, and unchanged on the slow steady links.
- **lambda = 0 (B0).** Gives up at once. It buys a little more delay than 124.45 (-21 ms, -69 ms p95 on the fast links; -11 ms on the
  slow links; -42 ms and -149 ms p95 in the outage) and costs more packets (0.04 % fast, 0.03 % slow, 1.2 % in the outage) and clearly
  more TCP (-35 % fast, -4 % slow, -45 % outage). Against Bm the extra delay gain is small in the outage (35.7 to 31.8 ms) and the extra
  loss and TCP cost is large; on the slow steady links lambda = 0 is where most of the delay gain sits (-11 ms against -4 ms).
- The shape: delay falls steeply from inf to 124.45 where the late copies are many (outage, fast-link reordering) and flattens toward
  0; the delivered share and the inner TCP fall monotonically with lambda. Where the owner puts lambda is a trade of 0.02 to 1 % of the
  packets and 0 to 45 % of the inner-TCP rate against 4 to 52 % of mean delay. No lambda is declared here.

## Limits

- 29 passes per cell; the intervals are paired by pass and assume the differences are roughly normal (the per-row sds are in
  `lambda-sweep/s*/score.txt` null blocks). Arm order rotates by pass; no order effect was tested.
- RT-H's A arm shows d_mean 52 ms with sd 11 ms across passes, so the RT-H delay differences are wide; the 35 `hfx` A rows of main are
  the reference for this cell and were not re-read here.
- Delay is the one-way content delay of the first delivered copy; gave-up packets that are still delivered by a late copy count as
  delivered (lost = never delivered).
- Files: `evidence/release/lambda-sweep/s1|s2|s3/` (`pack.tar.gz`, `pack/` untarred and scrubbed, `chain.log`, `driver.log`, `score.txt` = `gscore.py
  tree --lm 124.45`); curve script `regdp/sweep/curve.py`, output `regdp/sweep/curve.txt`, `curve.json`.
