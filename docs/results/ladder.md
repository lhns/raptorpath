# VM1 ladder: v0.2.0 to main at Realtime 100+50 (roadmap `meas-ladder-0-3`)

Registration: `reg-ladder.md` (frozen 2026-12-28T13:54Z; its rules were applied unchanged). Session 2026-12-28 on VM1, raw rows and chain/build logs in the evidence archive (`ladder/`; scrubbed of VM user, host, IP, home paths: 0 hits). Scorer output at the end of this file.

## Session

Clean: `BUILD-DONE`, smoke `SMOKE-OK` (6 rows), driver rc=0, `CHAIN-DONE`. 64 scored rows (phase 1: 5 cells x n=8; phase 2: 4 cells x n=6), every row `rc=0 wit=0`, 0 VOID. No `DROP-RULE` line in `driver.log`: PR and TR were not dropped. Arms (bin sha256 prefix, `--version` all print 0.2.0, so the version proof is the sha plus the wire version): V c7a83ef0ed87 (wire 12), P a13e67b5e19e, T a800967ade2f, M and M0 8dc4fa914a1f (wire 13). Rates from `rates.txt` (0.95 x phase-1 mean goodput): V 28.53, P 49.88, T 63.89, M 53.32 Mbit/s.

Witness per row (`ladder_witness.py`, in `witness.txt` of each row): M tick lines `[GIVEUP-L] judged=` 428-471 per client log and 0 per-seq give-up lines; V, P, T: 0 of both; `dpr=inf order=0` on M, `order=0` (hold_s present) on P and T, none on V; M0 client log 57-59 lines (no `[DIAG]`, no `[INTAKE]`: `RWM_DIAG` unset). Client log lines per row: V 6650, P 6656, T 6664, M 6972, M0 59, VR 6649, PR 6656, TR 6658, MR 6922 (server about the same minus 0.5-2 %). The per-entry write storm of `rhodel-bisect` (1.1 M lines per row) does not exist in any arm.

## Scorer on the real layout (fixes)

`ladder-score.py` was only tested on relabelled data. On the real layout it crashed: `RUN_DIR` holds `pass<N>-<cell>.out` files next to the `pass<N>/` directories, and `os.listdir` on a `.out` file raised `NotADirectoryError`. Fixed (skip non-directories). Added to the output: the per-cell table the brief asks for (ln d_mean with sd, d_mean, d_p95, ping p50 and p95, goodput, delivered share, reorder share, client and server log lines) and the per-row values. The statistics (contrasts, bands, floor rule) are unchanged. The contrasts match a hand check of cell means. The delivered share is the content stream's `sigma` (n_got / n_sent).

## Cells

| cell | n | ln d_mean (sd) | d_mean ms | d_p95 ms | ping p50 / p95 ms | inner-TCP goodput Mbit/s (sd) | delivered share | reorder share | diag lines per row (client) |
|---|---|---|---|---|---|---|---|---|---|
| V | 8 | 3.5453 (0.0041) | 34.65 | 44.4 | 60.7 / 81.0 | 30.03 (0.89) | 0.99994 | 0.000 | 6650 |
| P | 8 | 3.3786 (0.0564) | 29.37 | 54.4 | 45.8 / 85.7 | 52.50 (5.77) | 0.99989 | 0.111 | 6656 |
| T | 8 | 4.0864 (0.2672) | 61.30 | 147.3 | 75.1 / 179.9 | 67.25 (7.26) | 1.00000 | 0.300 | 6664 |
| M | 8 | 3.7836 (0.3408) | 46.36 | 114.1 | 58.4 / 148.9 | 56.13 (9.68) | 1.00000 | 0.211 | 6972 |
| M0 | 8 | 4.0204 (0.2788) | 57.64 | 153.3 | 65.6 / 188.9 | 58.79 (9.69) | 1.00000 | 0.264 | 59 |
| VR | 6 | 3.5717 (0.0016) | 35.58 | 42.2 | 59.8 / 78.3 | 21.07 (0.07) | 1.00000 | 0.000 | 6649 |
| PR | 6 | 3.1275 (0.0020) | 22.82 | 24.2 | 44.0 / 63.5 | 17.85 (1.95) | 1.00000 | 0.043 | 6656 |
| TR | 6 | 3.1320 (0.0015) | 22.92 | 24.3 | 44.2 / 63.3 | 19.97 (1.15) | 1.00000 | 0.043 | 6658 |
| MR | 6 | 3.1311 (0.0033) | 22.90 | 24.4 | 44.2 / 63.1 | 19.99 (1.90) | 1.00000 | 0.044 | 6922 |

Per-row d_mean (ms) / goodput (Mbit/s) are in the scorer output below. Bands: the pooled within-cell sd was far above the VM1 floor in T, M, M0 (ln d_mean sd 0.27-0.34 against the floor 0.0028 and B1's 0.15), so the delay band at n=8 is about 0.21-0.33, not the 0.0030 the registration quotes for a tight cell. V, P and the four rate cells are tight (sd 0.0016-0.056).

## Contrasts (second minus first; ln; band95; dU = d ln gp - 50 d ln d_mean)

| contrast | delay | goodput | ping p50 | dU | rails (delay 1.129x, gp 0.95x) |
|---|---|---|---|---|---|
| P - V | -0.167 (band 0.043) OUT | +0.554 (0.126) OUT | -0.283 (0.021) OUT | +8.9 | none crossed (delay x0.85, gp x1.74) |
| T - P (drain fix) | +0.708 (0.207) OUT | +0.247 (0.126) OUT | +0.469 (0.192) OUT | -35.1 | delay crossed (x2.03) |
| M - T (since the fix) | -0.303 (0.328) in | -0.189 (0.161) OUT | -0.258 (0.277) in | +15.0 | gp crossed (x0.83) |
| M - V (whole ladder) | +0.238 (0.259) in | +0.612 (0.139) OUT | -0.073 (0.200) in | -11.3 | delay x1.27 (point estimate beyond 1.129, inside band) |
| M0 - M (diag off) | +0.237 (0.334) in | +0.048 (0.188) in | +0.109 (0.300) in | -11.8 | delay x1.27 (point estimate), in band |
| T - V | +0.541 (0.203) OUT | +0.801 (0.126) OUT | +0.186 (0.191) in | -26.3 | delay crossed |
| TR - PR (drain fix at rate) | +0.0045 (0.0036) OUT, 0.1 ms | +0.115 (0.151) in | +0.005 (0.002) OUT | -0.1 | none |
| MR - TR (since the fix, at rate) | -0.0009 (0.0036) in | -0.002 (0.151) in | -0.0004 (0.0020) in | +0.0 | none |
| MR - VR (ladder at rate) | -0.441 (0.004) OUT | -0.057 (0.151) in | -0.302 (0.005) OUT | +22.0 | none |
| VR - V (indicative) | +0.026 (0.004) OUT | -0.354 (0.138) OUT | -0.016 (0.008) OUT | -1.7 | |
| PR - P (indicative) | -0.251 (0.051) OUT | -1.078 (0.138) OUT | -0.039 (0.025) OUT | +11.5 | |
| TR - T (indicative) | -0.954 (0.240) OUT | -1.210 (0.138) OUT | -0.503 (0.227) OUT | +46.5 | |
| MR - M (indicative) | -0.653 (0.306) OUT | -1.023 (0.179) OUT | -0.246 (0.237) OUT | +31.6 | |

The XR - X rows compare phase 2 with phase 1 hours apart: indicative only (time drift is confounded). dU is the score, not a merge verdict; the two rails are reported, not decided (instrument node).

## Verdicts by the frozen rules

**Q1, where the delay rise came from: reading 1, the drain fix.** T - P is OUT and positive in delay (+0.708, x2.03) and in goodput (+0.247, x1.28); M - T is IN at delay (-0.303, band 0.328), so nothing after the drain fix moved delay. Shares in ln: T - P = +0.708, M - T = -0.303, M - P = +0.405 (T - P is 175 % of the whole, M - T -75 %, within noise). The levels reproduce the priors without any logging effect: P 29.4 ms at 52.5 Mbit/s is `rhodel-bisect` arm A (28 ms, 52 Mbit/s) with no per-entry writes; T 61.3 ms at 67 Mbit/s and M 46.4 ms at 56 Mbit/s bracket the 52-57 ms at 52-64 Mbit/s readings; V 34.7 ms at 30 Mbit/s is the release. The 23.5 ms reading (25 Mbit/s) was a throughput-starved reading. Delay and goodput move together inside the three drain-fix cells (ln d_mean on ln goodput across the 24 rows of T, M, M0: r = 0.72, slope 1.33), consistent with the registered mechanism (the inner TCP fills the unrated links and waits in the link queue) and with the Auto known limit. Caveat the registration did not foresee: M - T is OUT in goodput (x0.83, a loss of about 11 Mbit/s against T); M also reads lower and wider than T on delay (46 against 61 ms) but inside the band, so no step after the drain fix is shown to move delay and one is shown to cost goodput. That is a lead for a follow-up bisect (T to M), not a finding of this session.
**Rule 5, P - V:** OUT. Main before the drain fix is faster (x1.74) and lower in delay (x0.85) and ping (x0.75) than v0.2.0; dU +8.9. It is not bisected here.

**Q2, real use (M0 vs M): IN on all three** (delay +0.237, goodput +0.048, ping +0.109). The registered prediction holds: diag off reads like the per-second-gauge arm within the band. The point estimates lie on the T side (M0 57.6 ms, T 61.3, M 46.4) and the band is wide (0.33), so the session cannot tell M0 from T either; it only shows diag logging at one line per tick does not make a measurable difference (the registered claim).

**Q3, a rate.** Predictions: TR and MR delay OUT and below T and M: true (the contrasts above). PR IN or small against P: false (PR - P delay -0.251 OUT, goodput -1.078). Goodput at rate 65-85 % of no-rate for T and M: false for P, T, M (PR 34 %, TR 30 %, MR 36 %); true for V (70 %).
Unplanned finding: the limiter did not bind in any rate cell. The client `[ENTR]` lines show `backlogged=0` in 100 % of ticks for VR, PR, TR (0.1 % for MR) and `achieved_mbit` 19.4, 16.6, 18.5, 18.5 Mbit/s against `seam_mbit` (= R) 28.5, 49.9, 63.9, 53.3: the entrance stage is engaged by the presence of a rate but holds the flow near 20 Mbit/s whatever R is, so PR, TR, MR read the same (22.8-22.9 ms, ping 44 ms, 18-20 Mbit/s, differences of 0.1 ms) and R only changes what V sees (R 28.5 against 21 Mbit/s reached). Without a rate every arm shows `seam_mbit=0 achieved=0` (entrance not shaping). So "the with-rate picture" is: at a rate, the drain fix (TR - PR: delay +0.1 ms, goodput +0.115 IN) and main (MR - TR: nothing) change nothing; delay is back to about 22.9 ms for P, T and M and goodput is 30-36 % of no-rate, so the drain fix is NOT a net speed win at a rate in this rig, and the delay rise is the no-rate queue only (the registered conditional "TR and MR delay returns inside the P band while goodput stays above P's" reads: delay below P's no-rate band, goodput 20 against 52.5 no-rate and 17.9 PR, IN against PR). Why the entrance holds near 20 Mbit/s at any R was not investigated here; a rate limit of 0.95 x measured speed does not give about 0.95 x speed on P, T or M at Realtime 100+50, which bears on the README claim and `known-limits.md`.

## Open

- T to M loses goodput (x0.83, OUT) with delay not distinguishable: bisect of the main changes after 0eedeab2 if the goodput matters (lambda wiring, H = 0, tick gauge, rho seat deletion).
- Why a rate pins P, T, M near 20 Mbit/s with the limiter not backlogged (above).
- The T, M, M0 cells are noisy (ln d_mean sd 0.27-0.34); the delay-load slope above says the noise is load variation (row goodput 39-75 Mbit/s), not measurement noise. A load-matched score (delay at a given goodput) would need more rows.
- The 0.95x goodput rail is not resolved at n=8 (band 0.126); delay rail crossings are reported above, not a verdict.

## Scorer output

```
void or unwitnessed rows skipped: 0

cell  n  gp Mbit/s (sd) | d_mean ms (sd) | d_p95 | ping p50 | sigma | client log lines/row | ln d_mean sd
V     8   30.03 (0.89) |  34.65 (0.14) | 44.4 | 60.7 | 1.0 | 6650 | 0.0041
P     8   52.50 (5.77) |  29.37 (1.67) | 54.4 | 45.8 | 1.0 | 6656 | 0.0564
T     8   67.25 (7.26) |  61.30 (15.04) | 147.3 | 75.1 | 1.0 | 6664 | 0.2672
M     8   56.13 (9.68) |  46.36 (16.86) | 114.1 | 58.4 | 1.0 | 6972 | 0.3408
M0    8   58.79 (9.69) |  57.64 (16.07) | 153.3 | 65.6 | 1.0 | 59 | 0.2788
VR    6   21.07 (0.07) |  35.58 (0.06) | 42.2 | 59.8 | 1.0 | 6649 | 0.0016
PR    6   17.85 (1.95) |  22.82 (0.05) | 24.2 | 44.0 | 1.0 | 6656 | 0.0020
TR    6   19.97 (1.15) |  22.92 (0.03) | 24.3 | 44.2 | 1.0 | 6658 | 0.0015
MR    6   19.99 (1.90) |  22.90 (0.08) | 24.4 | 44.2 | 1.0 | 6922 | 0.0033

per cell: ln d_mean (sd) | d_mean | d_p95 | ping p50 / p95 | gp Mbit/s | delivered share (n_got/n_sent) | reorder share of delivered | client log lines/row | server log lines/row
V   n=8 ln_d 3.5453 (0.0041) | 34.65 | 44.4 | 60.7 / 81.0 | 30.03 | 0.99994 | 0.000 | 6650 | 6562
P   n=8 ln_d 3.3786 (0.0564) | 29.37 | 54.4 | 45.8 / 85.7 | 52.50 | 0.99989 | 0.111 | 6656 | 6601
T   n=8 ln_d 4.0864 (0.2672) | 61.30 | 147.3 | 75.1 / 179.9 | 67.25 | 1.00000 | 0.300 | 6664 | 6608
M   n=8 ln_d 3.7836 (0.3408) | 46.36 | 114.1 | 58.4 / 148.9 | 56.13 | 1.00000 | 0.211 | 6972 | 6810
M0  n=8 ln_d 4.0204 (0.2788) | 57.64 | 153.3 | 65.6 / 188.9 | 58.79 | 1.00000 | 0.264 | 59 | 57
VR  n=6 ln_d 3.5717 (0.0016) | 35.58 | 42.2 | 59.8 / 78.3 | 21.07 | 1.00000 | 0.000 | 6649 | 6575
PR  n=6 ln_d 3.1275 (0.0020) | 22.82 | 24.2 | 44.0 / 63.5 | 17.85 | 1.00000 | 0.043 | 6656 | 6595
TR  n=6 ln_d 3.1320 (0.0015) | 22.92 | 24.3 | 44.2 / 63.3 | 19.97 | 1.00000 | 0.043 | 6658 | 6589
MR  n=6 ln_d 3.1311 (0.0033) | 22.90 | 24.4 | 44.2 / 63.1 | 19.99 | 1.00000 | 0.044 | 6922 | 6599

per row (pass: d_mean ms / gp Mbit/s):
V   34.3/30 34.7/31 34.7/32 34.7/29 34.8/31 34.7/29 34.6/29 34.6/30
P   28.7/57 32.0/45 27.5/54 29.0/52 30.5/63 27.6/54 31.1/45 28.5/51
T   55.5/67 75.4/74 44.6/69 80.4/73 63.5/61 61.8/75 72.2/65 37.2/54
M   80.1/71 46.1/62 55.8/58 29.2/39 32.5/52 40.6/62 32.6/54 53.9/50
M0  87.3/71 64.1/54 37.5/51 55.1/68 66.1/67 40.0/43 61.8/55 49.2/60
VR  35.5/21 35.6/21 35.6/21 35.5/21 35.6/21 35.6/21
PR  22.8/18 22.9/18 22.8/17 22.8/22 22.8/17 22.8/16
TR  22.9/19 23.0/21 22.9/20 22.9/19 23.0/22 22.9/20
MR  23.0/17 22.9/22 22.9/20 23.0/20 22.9/19 22.8/22

contrast (second - first): ln diff, band95, verdict, [own pooled sd]; dU = d ln gp - 50 d ln d_mean (delta = 50)
P vs v0.2.0                    V->P  delay -0.1667 (band 0.0429, OUT) [own sd 0.0400]  gp +0.5537 (band 0.1255, OUT) [own sd 0.0801]  ping -0.2834 (band 0.0214, OUT) [own sd 0.0199]  dU +8.89
drain fix (T - P)              P->T  delay +0.7078 (band 0.2071, OUT) [own sd 0.1931]  gp +0.2474 (band 0.1255, OUT) [own sd 0.1108]  ping +0.4689 (band 0.1923, OUT) [own sd 0.1793]  dU -35.14
since the drain fix (M - T)    T->M  delay -0.3028 (band 0.3284, in) [own sd 0.3062]  gp -0.1892 (band 0.1612, OUT) [own sd 0.1503]  ping -0.2580 (band 0.2765, in) [own sd 0.2578]  dU +14.95
whole ladder (M - V)           V->M  delay +0.2384 (band 0.2585, in) [own sd 0.2410]  gp +0.6119 (band 0.1388, OUT) [own sd 0.1294]  ping -0.0725 (band 0.1998, in) [own sd 0.1863]  dU -11.31
diag off (M0 - M)              M->M0  delay +0.2368 (band 0.3339, in) [own sd 0.3114]  gp +0.0478 (band 0.1882, in) [own sd 0.1755]  ping +0.1089 (band 0.2996, in) [own sd 0.2794]  dU -11.79
T - V                          V->T  delay +0.5411 (band 0.2026, OUT) [own sd 0.1889]  gp +0.8012 (band 0.1255, OUT) [own sd 0.0820]  ping +0.1855 (band 0.1913, in) [own sd 0.1784]  dU -26.25
rate, v0.2.0                   V->VR  delay +0.0264 (band 0.0039, OUT) [own sd 0.0033]  gp -0.3543 (band 0.1377, OUT) [own sd 0.0225]  ping -0.0158 (band 0.0078, OUT) [own sd 0.0066]  dU -1.67
rate, P                        P->PR  delay -0.2511 (band 0.0507, OUT) [own sd 0.0431]  gp -1.0781 (band 0.1377, OUT) [own sd 0.1071]  ping -0.0393 (band 0.0245, OUT) [own sd 0.0208]  dU +11.47
rate, T                        T->TR  delay -0.9543 (band 0.2401, OUT) [own sd 0.2041]  gp -1.2103 (band 0.1377, OUT) [own sd 0.0933]  ping -0.5033 (band 0.2266, OUT) [own sd 0.1926]  dU +46.51
rate, main                     M->MR  delay -0.6525 (band 0.3063, OUT) [own sd 0.2603]  gp -1.0226 (band 0.1786, OUT) [own sd 0.1518]  ping -0.2456 (band 0.2367, OUT) [own sd 0.2012]  dU +31.60
drain fix at rate              PR->TR  delay +0.0045 (band 0.0036, OUT) [own sd 0.0018]  gp +0.1153 (band 0.1505, in) [own sd 0.0837]  ping +0.0049 (band 0.0024, OUT) [own sd 0.0019]  dU -0.11
since drain fix at rate        TR->MR  delay -0.0009 (band 0.0036, in) [own sd 0.0026]  gp -0.0016 (band 0.1505, in) [own sd 0.0802]  ping -0.0004 (band 0.0020, in) [own sd 0.0016]  dU +0.04
ladder at rate                 VR->MR  delay -0.4405 (band 0.0036, OUT) [own sd 0.0026]  gp -0.0565 (band 0.1505, in) [own sd 0.0692]  ping -0.3024 (band 0.0048, OUT) [own sd 0.0037]  dU +21.97
```
