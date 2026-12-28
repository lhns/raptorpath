# Rate pin, TCP timestamps off, VM2 (roadmap `rate-defect-realtime-rate-pin`)

Registration: `reg-rate-pin.md` (FROZEN 2026-12-28T19:16:40Z, before the first scored row at 19:16:45; rules applied unchanged).
Data and kit: `rate-pin-vm2/` (scrubbed of VM user, host, IP, home paths: 0 hits). Scorer output: `rate-pin-vm2/score.txt` (`rp_score.py`).

## Session

Binary: github main `c2df9252` (engine identical to the draft's `4a70bd11`; the diff is tools, a sim test, the changelog). `git archive` tar sha256
`582e569ff5f1bd6c85772b96b276a20a6bd973d5a36c476bd1faa9bb6a642f53` checked on both ends, `cargo build --release --locked -p raptorpath --bin raptorpath`,
fresh target dir, 653 s on VM2. Binary sha256 `8dc4fa914a1fe63a40ad5b495fb1141545657aacb6868e124c2606f72099b641`, the same as the ladder's M arm.
Rig: that archive's `tools/soak` with two added hunks in `intake_rows.sh` (timestamps hook + `otd.txt`; 10 Hz sender `ss -tin` + TcpExt sampler, `fast-snd.txt`, `fast-rcv.txt`), diff in `rate-pin-vm2/intake_rows.sh` against the archive's file.
Smoke (1 MR, 1 MRn, unscored) passed, then the freeze, then 12 scored rows: passes 1-6, order alternating, 120 s, D4 + content 600 pps + ping, `--rate-limit 53.32`, Realtime 100+50.
All 12 rows `rc=0 wit=0`: 0 void, **0 stall rows** (no zero-goodput row on VM2 this session; the extra-pass rule never fired), 12 of 12 witnessed: `otd.txt` ca = sa = 1 (MR) / 0 (MRn), `[ORDER] hold_s=0`, `seam_mbit=53.320`, content gate passed.
Per-row bind witness (a second where `sig` steps and the `wait` counter rises): 11 of 12 rows have it (MR 4, 2, 5, 5, 1, **0**; MRn 4, 6, 8, 3, 2, 5 seconds); MR pass 6 has 7 sig steps and peak / R 0.984 but no step in a second with a `wait` rise. Peak d / R: MR 0.90-1.00 (mean 0.970), MRn 0.98-1.00 (mean 0.994).

## Cells (n = 6 each; goodput = iperf payload Mbit/s, R = 53.32 over inner IP bytes)

| | MR (timestamps on) | MRn (timestamps off) |
|---|---|---|
| goodput Mbit/s (sd) | 16.80 (1.02) | 30.60 (3.25) |
| goodput / R | 0.315 (0.281-0.336) | 0.574 (0.461-0.642) |
| receiver PAWS discards / row | 337-1006, mean 591 | **0 in all 6 rows** |
| inner retransmits / row | 877 (453-1371) | 204 (82-488) |
| of which DSACKed (spurious) | 239 | 183 |
| deep collapses / row (0.3 x 5 s max) | 5.2 (4-7) | 0.5 (0-1; 3 rows with 1, 3 with 0) |
| CoDel signals = entrance drops / row | mean 35 (8, 9, 18, 35, 37, 105), median 18 | mean 19 (11, 16, 16, 17, 21, 33), median 16.5 |
| seconds of zero iperf goodput / row | 12.3 | 0.5 |
| content delay d_mean ms | 32.1 (sd 7.3; 25.8-42.7) | 28.1 (sd 3.3; 24.2-31.9) |

Contrasts (MRn - MR, ln, band95 = t(10) x pooled sd x sqrt(2/6)): **goodput +0.597, band 0.117, OUT** (x1.82). Content delay -0.117, band 0.228, in (the means are 32.1 and 28.1 ms; the ladder's MR on VM1 read 22.9 ms, so VM2's delay is higher and wide, and the registered "near 22.9 ms" is not reproduced in either cell).

## Verdict by the registered rules: PREDICTION holds, with one clause of the draft that it does not meet

Registered conditions: every MRn row PAWS = 0 (yes, 6 of 6); MRn deep collapses below 1 per row (0.5, yes); Delta ln goodput OUT and >= 0.6 - band95 = 0.483 (+0.597, yes). So the PAWS cascade is the seat of most of the with-rate loss: removing timestamps removes the PAWS discards, the chain of deep collapses (5.2 to 0.5 per row), and 0.60 ln of goodput.

What the draft also said, and the data does not show: "goodput / R in the range V reached (0.74)". MRn reaches 0.574, not 0.74 (a ln gap of 0.25 to V, about 2.5 times the MRn within-cell sd of ln goodput). This is half-way into the draft's "in between" wording (OUT but well under V's 0.74), although the registered verdict rule keyed on Delta, which MR's low level (0.315, at the bottom of the ladder's 0.32-0.43) helped reach. The loss left in MRn is not the PAWS cascade (0 discards). What it still shows: 204 retransmits per row of which 183 are DSACKed spurious resends, 19 CoDel signals per row (the 5 ms target still drops at every peak: peak / R 0.994, bind in 6 of 6 rows), and one deep collapse in half the rows. That matches the draft's named next reading (the 5 ms target with spurious-recovery epoch resets, which stay without timestamps); this session does not test it. Not attributed here.

## Validity of MR on VM2 against the ladder's MR (VM1)

Goodput / R 0.315 (ladder 0.32-0.41; here 0.28-0.34, slightly lower), PAWS 337-1006 per row (ladder 641-792: the same order, a wider spread), deep collapses 4-7 (ladder 5-7), retransmit accounting still dominated by PAWS and DSACK. Reproduces in kind. MR pass 5 had 105 CoDel signals and a 42.7 ms delay (a VM2 noise row, not a witness failure). MR delay (32 ms, sd 7) differs from the ladder's tight 22.9 ms: VM2's content-delay band is wide (`content-null2.md`).

## Open

- The residual 0.25 ln against V (MRn 0.57 R, V 0.74 R) is untested. The next reading is the registered one: CoDel at the 5 ms Realtime target dropping at each peak with spurious-recovery epoch resets (the 10 Hz `ss` series in `fast-snd.txt` of each MRn row shows the steps; not analysed here).
- Timestamps off is an endpoint change, not an engine change; with H_Realtime = 0 (ADR-0097) a with-rate Realtime TCP flow still depends on the owner's H declaration to avoid the cascade with timestamps on (MR).
- Rig leak seen on cleanup: `intake_rows.sh` leaves its unbounded 1 Hz `ss` loop subshell running after each row (14 left after this session, killed by PID; none touched anything else). Not fixed here (a rig edit, not mine to merge).
- Nothing was merged or pushed. VM2 cleaned: run dir deleted, no raptorpath, no rp-* netns, no lock.
