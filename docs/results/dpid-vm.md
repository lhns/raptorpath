# Scoring: VM identity guard, delivery price at lambda = inf (reg-dprice-identity.md, FROZEN 2026-12-26 20:50 UTC)

Scored 2026-12-27. Data: dpid-vm1/ (Auto H n=20/arm, Bulk H n=12/arm), dpid-vm2/ (Realtime H n=28/arm); bands dpid-bands-vm1.txt, dpid-bands-vm2.txt (diff column there is A - B); CPU dpid-cpu.txt. Both sessions clean: CHAIN-DONE, s1 rc=0, 64 and 56 driver rc=0, DRIVER-DONE. Copies scrubbed (grep for user, host, IP, home path: 0 hits; one hostname in iperf.json system_info replaced by "vm-2").

## C0 / C4 arm witness and absolutes
gate.py: 64/64 and 56/56 rows pass (recv_reason=marker, margin >= 4 s, UdpNoPorts 0). Witness from dpw.txt on all 60 B rows: `[DPRICE] lambda=inf` in both logs, giveup=0 (no `[GIVEUP]` line), giveupL_gave1=0, floor_rx = floor_late = 0 in both last `[CTLD]`; all 60 A rows dprice_any=0. ARM shas match the registration (A a13e67b5..., B a5adadc9...). No VOID rows. C4 holds on every B row.

## C1 / C2 (B - A; band = registered scaled band, or the session's own if wider)
| cell | n | d ln_gp | band used | C1 | d ln_d_mean | band used | C2 |
|---|---|---|---|---|---|---|---|
| Realtime H (VM2) | 28 | -0.0386 | 0.0967 (session; registered 0.0401) | SAME | +0.0602 | 0.2028 (session; registered 0.1174) | SAME |
| Auto H (VM1) | 20 | +0.0237 | 0.051 (registered; session 0.0221) | SAME | +0.0381 | 0.143 (registered; session 0.0312) | SAME |
| Bulk H (VM1) | 12 | -0.0192 | 0.0208 (direction.md Bulk floor 2.1 %, taken as ln; session 0.0139) | SAME, marginal (92 % of band) | +0.0000 | 0.0071 (session; no stored band) | SAME |

Caveats the owner should see:
- Auto: both differences exceed the session's own band95 (1.07x and 1.22x) but sit well inside the registered band; the arm that goes up in goodput also goes up in delay (+2.4 % gp, +3.9 % delay), u unchanged (-0.0046 within 0.0184). Looks like load-correlated drift, not a cost of the change; the registered rule gives SAME.
- Bulk goodput: B is 1.9 % lower; inside the registered floor (2.1 %, a 6-vs-6 figure) but outside the session's own band (0.0139) and outside that floor scaled to n=12 (about 0.0147). Registration says use the wider, so SAME, but this is the one clause near the edge. Content delay is identical to 4 digits (39.67 ms both arms).
- Realtime session sd is large (ln_gp sd 0.18), so its band is 2.4x the registered one; the identity is resolved only to +-10 % goodput and +-22 % delay there.
- Realtime sigma diff 0.0000 inside its band; Auto/Bulk likewise.

## C3 CPU (B - A, bound = t * sd_A * sqrt(2/n); CPU microseconds per rpath0 packet over the loaded window, process share in cores)
| cell | end | us/pkt A -> B | diff | bound | process cores A -> B | diff | bound | busiest thread share diff |
|---|---|---|---|---|---|---|---|---|
| Realtime | client | 205.7 -> 212.0 | +3.1 % | 18.0 inside | 1.291 -> 1.309 | +1.4 % | 0.042 inside | +0.0024 (bound 0.0066) inside |
| Realtime | server | 192.6 -> 197.7 | +2.6 % | 16.2 inside | 1.209 -> 1.222 | +1.1 % | 0.035 inside | -0.0004 inside |
| Auto | client | 105.9 -> 107.0 | +1.0 % | 2.65 inside | 1.210 -> 1.251 | +3.4 % | 0.0396 BEYOND (0.0410) | +0.0033 (0.0043) inside |
| Auto | server | 114.8 -> 115.4 | +0.5 % | 3.45 inside | 1.312 -> 1.351 | +2.9 % | 0.049 inside | +0.0022 inside |
| Bulk | client | 93.8 -> 95.8 | +2.1 % | 1.96 BEYOND (1.99) | 0.693 -> 0.698 | +0.7 % | 0.017 inside | -0.0004 inside |
| Bulk | server | 101.0 -> 102.5 | +1.5 % | 2.65 inside | 0.746 -> 0.746 | 0.0 % | inside | -0.0022 (0.0031) inside |

Reading: B costs 0.5-3.1 % more CPU in every cell and end (all 12 differences positive on per-packet CPU), two of 18 reported figures just beyond the registered bound (Auto client process share by 0.001 core, Bulk client us/pkt by 0.03 us). Per registration these go to the owner as a reported change, with the busiest-thread read: the busiest worker thread's share is inside its bound in all six cases, and the busiest thread varies row to row (rp-w-N, no single thread stands out in either arm), so no thread is singled out. The magnitude is small and consistent in sign, matching P1's allocation-free append and fold plus a clock read per packet (~1-6 us of 100-200 per packet); P1 predicted "inside the band on every cell" and that holds on 16 of 18 figures.

Log-volume confound ([GIVEUP-L], --diag 1): mean client log per row, VM1 A 3.4 MB vs B 14.7 MB (server 3.3 vs 4.7); VM2 A 3.6 vs B 4.1 MB (client). B client [GIVEUP-L] lines per row: Auto 233 k, Bulk 23 k, Realtime 5.9 k. A within-B regression of CPU on line count is flat (noise), so the log cost cannot be separated by data. A bound: at 1-10 us per formatted+written line, Auto's lines cost 0.2-2.3 CPU-s per row against an observed difference of about 1.5 CPU-s (1.08 us x ~1.4 M packets), so the log alone can explain 15-150 % of the Auto difference (not excluded, not shown). Bulk: 23 k lines = 0.02-0.23 CPU-s against about 1.8 CPU-s observed, at most 13 %, so the Bulk difference is not the log. Realtime: 5.9 k lines, negligible. Net: Auto's CPU delta is confounded with logging; Bulk's (+2 %, client) is the cleaner reading of the always-on state, and it is at the bound edge.

## Verdict
Identity holds under the registration: C0 and C4 on every row, C1 and C2 SAME on all three cells, no defect. CPU: reported, +0.5 to +3.1 % per packet on B, two figures marginally beyond the session bound (Auto client cores, Bulk client us/pkt); Auto confounded by log volume. Acceptance of ADR-0098 (a) may rest on this guard subject to the owner reading the Bulk goodput margin (-1.9 % vs a 2.1 % floor) and the small positive CPU cost.
