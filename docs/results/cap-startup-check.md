# cap-startup-check (2026-12-21): start-up numbers from existing data

Data only (no builds, VM or git). Scripts: q1.py, q1b.py, q1c.py (Q1), q2b.py, q2c.py (Q2), kept in the evidence archive, not committed.
Goodput in the first 1 s / 3 s is receiver-side (iperf3 server log, 1 s intervals, steps of 0.125 MB = 1.05 Mbit/s), the
same definition as `cap-j2-vm2/scripts/cell.py` (b1, b3).

## 1. rt1200-cap-vm2: Realtime start-up, B (main 512 B) vs C0 (1200 B, no cap) vs C1 (1200 B + m-hat-form cap)

Source: `rt1200-cap-vm2/run/p<pass>-<S|H>-realtime-<B|C0|C1>/<D4|D4P>/` (raw data not kept) (iperf-server.log, ss.txt, counters.txt,
client.log). n = 3 passes per cell. S = 20+10, H = 100+50. Mean of 3 passes (Mbit/s); per-pass values in brackets.

### Goodput after load start (b1 = first 1 s, b3 = mean of first 3 s)

| row, link | arm | b1 | b1 / B | b1 / C0 | b3 | b3 / B | b3 / C0 |
|---|---|---|---|---|---|---|---|
| D4 S | B | 4.5 (2.1/4.2/7.3) | 1.00 | 0.34 | 9.5 (5.6/9.4/13.6) | 1.00 | 0.57 |
| D4 S | C0 | 13.3 (15.8/12.6/11.6) | 2.93 | 1.00 | 16.7 | 1.75 | 1.00 |
| D4 S | C1 | 6.3 (4.2/7.3/7.3) | 1.38 | 0.47 | 13.0 (10.8/14.0/14.3) | 1.37 | 0.78 |
| D4 H | B | 13.6 (16.8/15.8/8.4) | 1.00 | 1.14 | 19.6 | 1.00 | 0.79 |
| D4 H | C0 | 11.9 (5.2/17.8/12.6) | 0.87 | 1.00 | 24.7 (12.6/35.3/26.2) | 1.26 | 1.00 |
| D4 H | C1 | 7.3 (6.3/7.3/8.4) | 0.54 | 0.61 | 18.4 (16.8/17.8/20.6) | 0.94 | 0.74 |
| D4P S | B | 10.8 | 1.00 | 0.84 | 14.5 | 1.00 | 0.85 |
| D4P S | C0 | 12.9 | 1.19 | 1.00 | 17.0 | 1.18 | 1.00 |
| D4P S | C1 | 7.3 (8.4/6.3/7.3) | 0.68 | 0.57 | 13.2 | 0.91 | 0.78 |
| D4P H | B | 4.9 (10.5/2.1/2.1) | 1.00 | 0.24 | 9.4 | 1.00 | 0.27 |
| D4P H | C0 | 20.3 (28.4/26.2/6.3) | 4.14 | 1.00 | 34.4 | 3.64 | 1.00 |
| D4P H | C1 | 8.4 (6.3/8.4/10.5) | 1.71 | 0.41 | 18.8 (10.8/21.3/24.1) | 1.99 | 0.55 |
| **all 4 cells x 3 passes** | B / C0 / C1 | 8.5 / 14.6 / 7.3 | C1/B **0.86** | C1/C0 **0.50** | 13.3 / 23.2 / 15.9 | C1/B 1.20 | C1/C0 **0.68** |
| **D4 only (cold start)** | B / C0 / C1 | 9.1 / 12.6 / 6.8 | C1/B **0.75** | C1/C0 **0.54** | 14.6 / 20.7 / 15.7 | C1/B 1.08 | C1/C0 **0.76** |

D4P's load starts after the probe warm-up (engine t 68-80 s against 37-43 s for D4), so its b-hat is already warm
(b-hat/L 0.005-0.06 against 0.003-0.019 on D4). D4 is the clean cold-start comparison.

### HyStart exit and b-hat/L at load start

Counters are `TcpExtTCPHystartDelayDetect/DelayCwnd` in the `rp-ca` (client app netns, sender) section of
counters.txt; TrainDetect is 0 in all 36 rows. The exit window is the sender's ssthresh in the first ss.txt sample of
the bulk flow (it equals DelayCwnd whenever DelayDetect = 1). D4P also has probe TCP flows in the same netns
(DelayDetect 2 in 5 of 18 D4P rows), so the ss value is used. MSS is 456 B for B and 1144 B for C0/C1 (ss.txt).

| arm | exit window, segments, median (min-max) | exit window kB, median (min-max) | exits <= 100 kB (= 1 p0 BDP on S) |
|---|---|---|---|
| B (D4+D4P, 12 cells) | 249 (30-658) | 114 (14-300) | 6/12 |
| C0 | 120 | 138 (34-389) | 2/12 |
| C1 | 57 | 65 (35-101) | 11/12 |
| D4 only: B / C0 / C1 | 168 / 92 / 52 | 77 / 106 / 59 | 4/6, 1/6, 6/6 |

Per cell, D4 exit window in kB (pass 1/2/3): S B 16/40/77; S C0 197/101/111; S C1 38/64/64; H B 299/300/77;
H C0 34/199/101; H C1 35/55/66.

- B exits at 14-16 kB in 3 of 12 cells (D4 S p1, D4P H p2 and p3) and at 150-300 kB in 5, so it is bimodal. C0 exits at 100-390 kB except two cells (34 and 58 kB). C1 never exceeds 101 kB and has
  no late exits.
- b-hat/L at load start (last [QCC] tick <= load start; both paths) on D4 is 0.003-0.019 in all arms, so the
  rate estimate is cold and equal across arms (S: 0.014-0.019 B/C0, 0.016-0.046 C1; H: 0.003-0.005 all).
- C1's cap at load start (`qcap` at the last tick) is 7.6-11.7 kB per path on D4 (S p0 BDP = 100 kB, H p0 BDP = 250 kB),
  i.e. about 0.03-0.1 of p0's BDP. 12.3-13.3 kB on D4P-S. This explains the low, tight exits (35-101 kB).

### Answer 1

Yes. C1 has a Realtime start-up cost against C0 (same 1200 B, no cap) and a smaller one against B:
- first 1 s: C1/C0 = 0.50 pooled (0.54 on D4), C1/B = 0.86 pooled (0.75 on D4; 0.54 on D4 H);
- first 3 s: C1/C0 = 0.68 (0.76 on D4), C1/B = 1.20 pooled (1.08 on D4; 0.94 on D4 H);
- HyStart exit capped to 35-101 kB (median 65, 11 of 12 at or below one p0 BDP) against C0's 138 kB; B is bimodal
  (14-300 kB), so part of "C1 vs B" is B's own early exits.
This is the same signature as J2's: first 1 s about 0.5x its uncapped counterpart, exit halved (J2 S-P24: exit 50 vs 136
segments; first 1 s 0.50-0.55x main). Against 1200 B without a cap the C1 cost is as large as J2's against main on S
(D4 S 0.47). The gain from 1200 B (C0 2.9x B on D4 S b1) is largely eaten by the cap in the first second; by the first 3 s
C1 is level with B (1.08 on D4) and has recovered 0.76 of C0. Goodput over the run is not hurt (S 19.9 vs 20.4 C0,
H 45.8 vs 48.0, D4P-H 40.5 vs 48.2).

Caveats: n = 3 per cell, b1 steps of 1.05 Mbit/s, B and C0 each vary 2-8x between passes (e.g. B D4P H b1 10.5/2.1/2.1),
so single-cell ratios are noisy; the pooled ratios and the exit-window distribution are the firmer signals. The
rows are D4/D4P (cold start, bulk only), not P24/R1.

## 2. cap-j2-vm2: which Auto rows pull the first second down

Source: `evidence\release\cap-j2-vm2\cells.tsv` (b1, b3 per cell; M = main, J = J2), 6 passes per row. Pooled = sum J / sum M.

### Auto, per row (J/M, pooled over 6 passes; per-pass J/M in order p1..p6)

| row | M b1 / J b1 (Mbit/s) | b1 J/M pooled | b1 J/M per pass | M b3 / J b3 | b3 J/M pooled | b3 per pass | mean shortfall b1, M-J (Mbit/s) | J<M, b1 / b3 (of 6) |
|---|---|---|---|---|---|---|---|---|
| HD4 | 15.0 / 11.5 | **0.77** | .52 .29 1.00 1.08 1.09 1.14 | 24.8 / 23.0 | 0.93 | .40 .45 1.42 1.63 1.34 1.11 | 3.50 | 2 / 2 |
| SH23 | 12.9 / 9.6 | **0.74** | .64 .31 1.30 .50 1.00 .83 | 17.6 / 14.7 | **0.83** | .88 .50 1.02 .72 .96 .92 | 3.33 | 4 / 5 |
| SD4 | 8.8 / 6.8 | **0.78** | 0.00 2.76 .83 .36 .50 1.79 | 14.4 / 12.5 | **0.87** | .32 2.17 .96 .48 .54 1.68 | 1.93 | 4 / 4 |
| HD4P | 11.9 / 10.0 | **0.84** | 1.00 1.84 2.00 .75 .20 1.00 | 23.8 / 18.6 | **0.78** | .63 1.80 2.22 .74 .19 1.16 | 1.91 | 2 / 3 |
| SU2 | 11.5 / 9.8 | **0.85** | 1.25 .93 1.00 .33 .93 .80 | 15.4 / 13.9 | 0.90 | 1.03 .96 .98 .56 .96 .95 | 1.73 | 4 / 5 |
| JD4 | 5.4 / 4.9 | 0.90 | 2.67 1.00 .50 .75 .67 .67 | 10.3 / 8.9 | **0.87** | 1.91 .92 .45 .81 .68 .69 | 0.52 | 4 / 5 |
| SP24 | 10.3 / 9.8 | 0.95 | .80 1.10 1.11 .90 1.00 .82 | 15.6 / 15.9 | 1.02 | 1.07 1.07 1.02 1.00 1.07 .90 | 0.52 | 3 / 1 |
| SH24 | 10.0 / 9.6 | 0.96 | .83 .70 1.00 1.45 .75 1.20 | 15.6 / 15.3 | 0.98 | .96 .76 1.12 1.11 .94 1.08 | 0.36 | 3 / 3 |
| SH22 | 9.3 / 9.1 | 0.98 | .67 1.00 .83 3.00 1.33 .50 | 14.8 / 14.9 | 1.00 | .75 .98 .90 1.92 1.20 .74 | 0.17 | 3 / 4 |
| JP24 | 7.5 / 7.5 | 1.00 | 1.00 1.80 1.50 .50 .50 1.33 | 12.5 / 12.8 | 1.02 | 1.00 1.54 1.34 .66 .58 1.37 | 0.00 | 2 / 2 |
| SR1 | 9.8 / 11.2 | 1.14 | .86 2.00 1.00 1.10 1.56 .87 | 13.3 / 16.3 | 1.22 | .97 1.62 1.05 1.37 1.54 .98 | -1.40 | 2 / 2 |
| **pooled (11 rows)** | | **0.888** | | | **0.936** | | | 35/66 b1 |

Pooled values reproduce the J2 note (0.89 / 0.94).

### Answer 2a

- Yes, five Auto rows fall below b1 0.90 pooled: SH23 0.74, HD4 0.77, SD4 0.78, HD4P 0.84, SU2 0.85 (JD4 is 0.902). At
  b3, SH23 0.83, HD4P 0.78, SD4 0.87, JD4 0.87 are below 0.90 (SU2 0.896).
- Share of the net b1 shortfall (12.6 Mbit/s summed over row means): HD4 3.50, SH23 3.33, SD4 1.93, HD4P 1.91, SU2 1.73
  = 12.4, almost all of it. SR1 (-1.40) offsets part of it.
- It is not a uniform cut, it is a few bad passes: HD4 p1/p2 (24.2 vs 12.6, 17.8 vs 5.2), SH23 p2 (13.6 vs 4.2) and
  p4 (12.6 vs 6.3), SU2 p4 (12.6 vs 4.2), SD4 p1 (8.4 vs 0.0), HD4P p5 (26.2 vs 5.2). The other passes on those
  rows are at or above M. M's own b1 spread across passes is wider than the gap (HD4 M 7.3-24.2, HD4P 6.3-26.2), and J<M in
  only 35 of 66 pass-pairs on b1, so a first-second cost cannot be separated from noise on any single row with n = 6.
  The most consistent rows (J<M in >= 4 of 6 on both b1 and b3) are SH23, SD4, SU2, JD4.
- None of this is a rail: the registration scores the first second as a prediction.

## 3. b-hat/L at the restart against the segment-size ratio (1144/456 = 2.51)

b-hat/L = `blr` in cells.tsv: max over paths of qbw/L at the last [QCC] tick at least 0.6 s before the restart tick tb
(P24 rows, S and J links, 6 passes each). Auto MSS 1144, Realtime MSS 456.

| arm | link | Auto b-hat/L (mean, min-max) | Realtime b-hat/L (mean, min-max) | Auto/Realtime |
|---|---|---|---|---|
| M (main) | S P24 | 0.122 (0.099-0.143) | 0.049 (0.034-0.057) | 2.47 |
| M | J P24 | 0.100 (0.095-0.108) | 0.041 (0.035-0.048) | 2.44 |
| M | both | 0.111 | 0.045 | **2.46** |
| J (J2) | S P24 | 0.082 (0.050-0.101) | 0.041 (0.036-0.048) | 1.99 |
| J | J P24 | 0.093 (0.073-0.116) | 0.036 (0.033-0.038) | 2.55 |
| J | both | 0.087 | 0.039 | 2.25 |
| all 24 + 24 cells | | | | 2.36 |

Capped window at the restart (`capr`, J cells, in p0 BDP): Auto 0.174 (S) / 0.212 (J), Realtime 0.118 / 0.113; ratio 1.68.

### Answer 2b

The claim holds on main's own estimate. On M cells, where J2 does not touch b-hat, Auto/Realtime = 2.44-2.47 (2.46
pooled) against 1144/456 = 2.51, within 2 %. The stated ranges (Realtime 0.036-0.041, Auto 0.08-0.12) are the J-arm
means and M-arm means mixed; the J arm alone gives 2.0-2.55 (2.25 pooled), because J2's own dynamics alter b-hat on
Auto S-P24 (0.082 against M's 0.122). So the stale rate scales with symbol size on main, and the same b-hat/L gives a cap
of only 0.11 BDP at Realtime against 0.17-0.21 at Auto (ratio 1.7, not 2.5, since the cap has a floor term).
