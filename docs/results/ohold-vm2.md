# Order-hold VM proof, VM2 part: Realtime S and Realtime H, 2026-12-25

Registration `reg-order-hold.md` (frozen 14:51:11Z; not changed). A = main 97c7de1b (sha 2a4c60bb...), B = `order-hold` 1b2b74ff (sha e3ec905d...); every pass's ARM file carries the matching sha256.
Data (scrubbed, grep for VM user/host/IP/home/owner name: 0 hits; driver.log paths made relative): `evidence\release\ohold-vm2/run-s/` (48 rows, passes 1-48) and `run-h/` (56 rows, passes 1-56), kept in separate roots. Chain s1 rc=0, s2 rc=0, CHAIN-DONE; both driver.logs end DRIVER-DONE.
Raw tables: `ohold-vm2/run-{s,h}.bands.txt` (`content_stream.py bands --delta 50`, diff column there is A-B), `run-{s,h}.score.txt` (C0/C1 scorer + per-pass listing, `csx/score2.py` in the scratchpad). Everything below is B - A.

## Gate and C0/C1
`gate.py`: S rows=48 failing=0; H rows=56 failing=0 (marker, margin >= 4 s, UdpNoPorts 0). refused 0; lost mean S 16.2, H 10.1.
C0 arm witness: 104 of 104 rows pass (A: no `[ORDER]`, no `flow_ahead=`; B: `[ORDER] hold_s=0` in server and client log, `flow_ahead=`/`flow_late=` in the last `[CTLD]`; ARM sha matches section 8). No VOID rows; n = 24/24 (S) and 28/28 (H).
C1 absolute: 104 of 104 pass. Every A row reorder 0. Every B row reorder > 0 (S 16369..23902, H 2637..3718), flow_late > 0 (S 205643..292780, H 23795..60704) and flow_ahead > 0 (S 239508..288910, H 346153..916883).

## Scores (arm means; band = wider of the registered band and the session's own band95)
| cell | metric | A | B | B-A | registered band | own band95 | used |
|---|---|---|---|---|---|---|---|
| Realtime S (24/24) | ln_gp (inner TCP) | 2.7031 | 2.7244 | +0.0213 | 0.0121 | 0.0188 | 0.0188 |
| | ln_d_mean (content) | 4.4026 | 4.3601 | -0.0425 | 0.0793 | 0.1252 | 0.1252 |
| Realtime H (28/28) | ln_gp | 3.0529 | 2.8295 | -0.2234 | 0.0401 | 0.0889 | 0.0889 |
| | ln_d_mean | 3.6792 | 3.4439 | -0.2353 | 0.1174 | 0.1694 | 0.1694 |

Clauses:
- C2 delay rail (< +0.121): S -0.0425 holds; H -0.2353 holds.
- C3 STOP row (inner-TCP Delta ln_gp > -0.0513): S +0.0213 holds. **H -0.2234 BREAKS it**, decisively: the 95 % upper end of the difference is -0.2234 + 0.0889 = -0.134, and B is below A in 13 of the 14 ABBA quads (quad mean B - A from -0.42 to +0.014); goodput falls over the session in both arms (A 3.14 -> 2.99, B 3.1 -> 2.6 in ln terms), ABBA balances the drift, the gap is not a drift artifact).

## Verdicts
- **Realtime S: rails held, no metric worse than its band. Delay SAME (-0.0425, inside 0.1252); inner-TCP goodput +0.0213, above its band (registered and own) on the good side.** The registered table has no cell for "SAME on one, better on the other"; nothing is worse, so it does not LOSE, and it is merge-class at S (read as WINS on goodput, delay unchanged).
- **Realtime H: C3 broken. TRADE for the owner (STOP).** Delay WINS (-0.2353, beyond band 0.1694, d_p50 27.8 -> 23.3 ms, d_mean 43.0 -> 32.5 ms), inner-TCP goodput -20 % (21.27 -> 17.32 Mbit/s, ln -0.2234, rail -0.0513).
- **Merge-class: NO.** The registration merges only if both Realtime cells hold; H breaks the inner-TCP rail. The rail was named: "the inner-TCP cost of reordering, ADR-0097's named consequence". Nothing here weakens C1: the knob acts on every row.

## Predictions against measured
| item | predicted | measured |
|---|---|---|
| P1 reorder B, H | 10 000 to 25 000 per row | mean 3309 (2637..3718): below the range, 7x the floor 460 |
| P1 reorder B, S | 500 to 25 000 | mean 21 031 (16369..23902): in range |
| P1 reorder A | 0 | 0 in every row |
| P2 delay H | Delta ln_d_mean -0.45 (-0.7..-0.1), B d_p50 22-26, A d_p50 about 41 | -0.235 (in range); B d_p50 23.3 (in range); A d_p50 27.8, not 41 (the 40.8 null is pre-ADR-0096 main) |
| P2 delay S | -0.15 (-0.4..0) | -0.0425 (in range, inside band: SAME) |
| P3 gp S | -0.02 (-0.08..+0.02) | +0.0213 (just above the range; B better) |
| P3 gp H | -0.02 (-0.08..+0.03) | **-0.2234, far outside; rail broken** |
| P3 retransmits (B > A) | B > A early in each row | S: A 990.4 (sd 271), B 13 437.5 (sd 7425), 13.6x; H: A 783.7 (sd 370), B 828.8 (sd 306), unchanged |
| P5 sigma | unchanged | S 0.9995 -> 1.0000 (+0.0004), H 0.9997 -> 1.0000 (+0.0003): both beyond their own bands (0.0003, 0.0001) on the good side; content `lost` falls S 30.1 -> 2.4, H 18.8 -> 1.4 |

Other reported: d_p95 S 183.5 -> 226.3, H 96.3 -> 66.2; d_p99 S 340.5 -> 517.7, H 414.9 -> 300.0 (heavy tails, sd 250-500, not separable); late2 S 4298 -> 8539, H 2471 -> 1907. U at delta 50 (B-A): S +2.15 (band 6.27, not resolved), H +11.54 (band 8.52, resolved, delay-driven). sd (pooled, ln_gp): S 0.0324, H 0.1655 (H's inner TCP is very noisy; B's per-row spread 0.21 vs A 0.096).

## Reading
- At S the hold costs the inner TCP nothing measurable and the retransmit count rises 13x without a goodput loss; at H the retransmit count is unchanged yet goodput falls 20 %, so the H loss does not come from extra retransmissions (P3's mechanism, spurious retransmits and DSACK-undone cuts, is not what the retrans counters show at H). The mechanism at H is not identified by these rows (candidates the data cannot separate: reordering-limited cwnd growth or RACK reorder-window adaptation at 100 mbit; ack clocking). That is a diagnosis for the coordinator, not a result here.
- The delay win is real at H (beyond band) and small at S (inside band).
- Open: whether the H goodput cost is the named price of reordering (a finite H or the delivery-price knob could trade it), which is a design question for the owner; no new constant is proposed here.
