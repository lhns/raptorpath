# Order-hold VM proof, VM1 part: identity controls (Auto S/H, Bulk S/H), 2026-12-25

Registration: `reg-order-hold.md` (frozen 14:51:11Z), arms A = main 97c7de1b, B = `order-hold` 1b2b74ff (sha256s in its section 8). Rig and rows as registered (D4 + content 600 pps, 120 s, --diag 1).
Data: `evidence\release\ohold-vm1\run-c\` (32 rows: 4 cells x 8 passes, ABBA, 4 per arm; chain s1 rc=0, CHAIN-DONE, driver.log DRIVER-DONE). Scrubbed (grep for VM user, host, IP, home, owner name: 0 hits; the driver.log row paths were stripped to relative).
Raw: `evidence\release\ohold-vm1\bands-d05.txt` (content_stream.py bands, n 4 vs 4, own band95; diff there is A-B), scorer `evidence\release\ohold-vm\c01-score.py`.

## Gate
`ohold-vm/gate.py`: rows=32 failing=0 (every row recv_reason=marker, margin >= 4 s, UdpNoPorts 0). refused mean 0.00, lost mean 8.7, max 41.

## C0, arm witness
32 of 32 rows pass: every A row has no `[ORDER]` line and no `flow_ahead=` field; every B row has `[ORDER] hold_s=inf` (server and client logs) and `flow_ahead=`/`flow_late=` in the last server `[CTLD]`. ARM sha256 of every pass matches section 8 (A 2a4c60bb..., B e3ec905d...) for the arm letter. No VOID rows.

## C1, identity part
32 of 32 rows pass: content `reorder = 0` in every A and B row at all four cells; B's last `[CTLD]` `flow_ahead = flow_late = 0` in all 16 B rows. Identity holds at Auto and Bulk (P4).

## Reported means (n = 4 per arm; B - A for the differences)
Reference bands: content-null2 Auto cells (n 9, VM2) rescaled to n 4 by sqrt(9/4) = 1.5; Bulk has no registered null band (the S/H links are the same, so the Auto row of the same link is the nearest reference only). The registration scores nothing here; "own band" is the session's band95 at n 4. VM1 numbers do not compare with VM2's (RUNBOOK 0).

| cell | metric | A | B | B-A | null2 band x1.5 | own band95 |
|---|---|---|---|---|---|---|
| Auto S | ln_gp | 2.9015 | 2.9035 | +0.0020 | 0.0197 | 0.0226 |
| | ln_d_mean | 5.1615 | 5.1264 | -0.0351 | 0.155 | 0.300 |
| | d_p50 (ms) | 174.1 | 161.9 | -12.3 | 24.3 | 63.9 |
| | sigma | 1.0000 | 1.0000 | 0 | 0.0000 | 0.0001 |
| | reorder | 0 | 0 | 0 | | |
| | inner retrans (mean of 4) | 203.8 | 135.0 | -68.8 | | |
| Auto H | ln_gp | 4.2748 | 4.2760 | +0.0012 | 0.115 | 0.0455 |
| | ln_d_mean | 3.7637 | 3.7582 | -0.0055 | 0.321 | 0.084 |
| | d_p50 (ms) | 39.83 | 40.17 | +0.34 | 1.83 | 0.90 |
| | sigma | 0.9997 | 0.9996 | -0.0001 | 0.0008 | 0.0003 |
| | reorder | 0 | 0 | 0 | | |
| | inner retrans | 1828.8 | 1527.5 | -301.3 | | |
| Bulk S | ln_gp | 2.9034 | 2.9152 | +0.0118 | (Auto S 0.0197) | 0.0367 |
| | ln_d_mean | 5.1130 | 5.0171 | -0.0959 | (Auto S 0.155) | 0.121 |
| | d_p50 (ms) | 156.8 | 144.7 | -12.1 | (24.3) | 17.4 |
| | sigma | 0.9999 | 0.9999 | 0 | | 0.0001 |
| | reorder | 0 | 0 | 0 | | |
| | inner retrans | 987.5 | 827.5 | -160.0 | | |
| Bulk H | ln_gp | 3.7925 | 3.7918 | -0.0007 | (Auto H 0.115) | 0.0348 |
| | ln_d_mean | 3.6688 | 3.6910 | +0.0222 | (Auto H 0.321) | 0.0127 |
| | d_p50 (ms) | 36.24 | 37.14 | +0.90 | (1.83) | 0.66 |
| | sigma | 0.9999 | 0.9999 | 0 | | 0.0000 |
| | reorder | 0 | 0 | 0 | | |
| | inner retrans | 755.3 | 594.8 | -160.5 | | |

Per-pass inner retransmits (A passes 1,4,5,8; B passes 2,3,6,7): Auto S A [89,159,539,28] B [306,160,20,54]; Auto H A [2356,1481,2177,1301] B [1082,1432,1466,2130]; Bulk S A [1188,1125,1018,619] B [1214,642,774,680]; Bulk H A [1070,754,411,786] B [628,510,543,698]. Spread within an arm is as large as the A/B gap.

## Reading
- Every B-A difference is inside the Auto null band (rescaled) where one exists, and the goodput and sigma differences are inside the own band in all four cells; no goodput loss, no sigma change.
- One metric lies outside its own n = 4 band: Bulk H ln_d_mean, B worse by 0.0222 (2.2 % of mean delay; own band 0.0127 comes from a pooled sd of 0.007 on four rows). It is 1/14 of the Auto-H null band and about 1/5 of the delay rail margin; with about 4 cells x 17 metrics read, one such excursion is expected by chance, and the code path is identical at H = inf (no timer, reorder 0, flow counters 0). Reported, not a verdict.
- Bulk S ln_d_mean -0.096 (B faster) is inside its own band (0.121), same reading in the other direction.
- Inner-TCP retransmits are lower on B in all four cells, but A's per-pass spread covers it; no effect claimed.
- P4 (controls) holds: identity and instrument fine at Auto and Bulk; nothing here stops the Realtime cells.
