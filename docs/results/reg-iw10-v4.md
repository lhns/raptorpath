# Registration: VM2 re-proof of the 10-packet initial window on quinn-proto 0.11.19 (2026-12-21)

Written before any scored VM row; it does not change after the first scored row (later notes go in a marked addendum).
One change: github main against main + `cc-iw10` (initial window 200 -> 10 packets). The earlier VM proof
(the iw10-vm1 write-up, lost; see roadmap infra-defect-lost-evidence; VM1, quinn-proto 0.11.14) is not reused as data; its re-merge waited for the outage-stall fix, now merged.

## 1. Arms

- **M** = github main `50ed8ac9` (quinn-proto 0.11.19 merged, `d2fb2f5c`). Built on VM2, fresh target dir, `--locked`.
- **I** = branch `cc-iw10-v4` (github) head `0dd74cfc4acfe3de371e8796429cd5f0b70fb2e9` = M + the cc-iw10 commits (`8d431680`,
  `978fc7c8`, `01de3c72`, cherry-picked: main had merged and then reverted them, `764647eb`) + `a57f6010` (sim_rejoin O1s test
  update). The restore-grant engine commits of `cc-iw10-v3` (`66a18a4a`, `797e9116`; the brief named them `fed1193e`, `6467223c`)
  and the red test `c7eee712` are NOT included (the quinn bump replaced the grant). Built on VM2, fresh target dir, `--locked`. Arm witness per cell: `meta.txt` `bin_sha256`;
  the I binary prints `qsxi=`, M does not.
- No `RWM_*` env on either arm apart from `RWM_DIAG=1` (`--diag 1`). Same driver, rig and order rules.

## 2. Rig, rows, sessions

Rig: github main's `tools/soak/intake_rows.sh` (forwarded sender in its own netns), 120 s per row, `--diag 1`, hint auto;
copy in `evidence\release\iw10-v4-vm2\scripts\rig\` (the `quinn-bump-vm2` rig: the iw10-vm1 rig plus one-way outage rows, jitter and
`--xarg`, none used here except the OW rows). Topology = soak topology: p0 20 Mbit/s 20 ms 0.5 %, p1 10 Mbit/s 40 ms 1 %.
LF cell files; the driver aborts on an unknown arm or row. All arms on VM2 only.

- **Core rows**: U2, H20, H21, H22, H23, H24, D4, R1; n = 6 passes; pass p runs all rows of one arm, then the other (M first
  on odd p, I first on even p); row order rotated per pass, same for both arms within a pass. 96 cells.
- **Outage rows**: one-way server->client outage OW2, OW4, OW8 (path 0 server->client dark from 30 s for 2/4/8 s, unlimited
  upload), n = 4 per arm, 24 cells.
- Time: about 3.0 min per cell on VM2 (`quinn-bump-vm2` s2: 48 cells in 2 h 24 m), so 120 cells (6 h) do not fit one 5 h session.
  Two sessions, split at pass boundaries so each keeps its ABBA balance: **A** = outage rows (24) + core passes 1-2 (32) = 56
  cells (about 2.8 h), run first (it carries the new outage question); **B** = core passes 3-6 = 64 cells (about 3.2 h).
  Each under 5 h (on-VM `timeout 17400` + waiter), one at a time, VM idle otherwise, copy after each session ends. Cell files
  `scripts/cells-a.txt`, `scripts/cells-b.txt` (from `mkcells.py`; the full lists are `cells-core.txt`, `cells-ow.txt`).
- An unscored 60 s smoke (one M core cell, one I core cell, one I and one M OW cell) precedes session A to check the rig copy,
  the cell names, and `cell.py` / `agg.py` / `outage.py` on this build's logs; it is deleted, not scored.

## 3. Scoring

- Per-cell metrics as `iw10-vm1.md` (`cell.py`, `agg.py`): goodput = iperf3 sum_received; ping p50/p95 5 Hz over the run;
  loaded window = first loaded `[DIAG]` tick + 10 s to last - 4 s; W/BDP = median `[HOFF] win` / 100 kB; W/T = win over
  2.885 x qbw x qmin_us; Startup share; b/link; `qsxi` profile at tL-0.5, tL+2, tL+5 s and end (tL = first `[DIAG]` with
  src > 100 sym/s); cold start = goodput over the first 1 s / 3 s / 10 s from iperf per-second lines (forward rows: server
  lines quantised to 128 KiB, a 1 s figure good to about 8 %, a 3 s figure to about 2 %; R1: exact client JSON).
- U = ln(goodput) - 0.5 ln(ping p50) (auto); dU = U_I - U_M per pass; sign test over passes. Rail: goodput < 0.95x or ping
  p50 > 1.25x on a row = **TRADE** (owner decision). Merge classes SAME / WINS / DOMINATES merge; a LOSES or TRADE goes to the owner.
- Outage (`outage.py`): stall = first data-size (>= 1000 B) c->s arrival at the server on path 0 at or after the restore,
  minus the restore time; per cell, mean and max per arm and row. Reference: B arm of `quinn-bump-vm2.md` `outage.tsv` (bump,
  n = 4): OW2 mean 0.202 s (max 0.382), OW4 0.089 (0.129), OW8 0.278 (0.596); main-before-bump OW2 0.857, OW4 0.946, OW8 0.177.
  The M arm here is that bump build, so it is also a reproduction check.

## 4. Predictions (copied from `iw10.md` section 4 and `iw10-vm1.md`, plus the outage rows)

Law: held W = max(2*W_init - one ACK event, T(2.885)), W_init = 12 kB.

1. `qsxi` > 0 only in the first rounds of a row; it must not grow after the first 5 s: qsxi(end) - qsxi(tL+5 s) = 0 on every
   row whose b-hat x m-hat > 8.3 kB (iw10-vm1: 0 growth in 96/96; counts at end 20-44 per path, above the host-sim 15-26).
2. W on Startup-held rows: U2-H21 falls from the pinned 4.7-4.8 BDP to T(2.885): about 3.1-3.6 BDP (iw10-vm1: U2 3.11/2.67,
   H20 3.36/3.12, H21 3.57/3.39); H22-H24 about 3.7-4.5 BDP; W/T <= 1.1 after 2 s. Startup share unchanged or lower.
3. Latency: ping p50 on H22-H24 not above main; U2-H21 no consistent change; D4/R1 no rail break. (iw10-vm1: H23 -11 %,
   H24 -7 %, D4 -8 %, R1 -18 %; R1 dU +0.130 in 6/6.)
4. Goodput within the 0.95 rail on every row (iw10-vm1: 0.998-1.033). Cold start: first 1 s pooled about 3-4 % below main (row
   level -13 % to +10 %, noisy), first 3 s pooled about 0 to -1 % (rows 0.93-1.08); t90 not measured here (per-second samples).
   Whole-row 120 s goodput within noise. **The H21 per-row 3 s miss (0.931x in iw10-vm1, per pass .98 1.00 .90 .92 .82 .96) is
   scored again here, per row.**
5. W is not constant across b-hat: pairs with b/link ratio >= 1.5 have W ratio >= 1.3 (iw10-vm1: 77/78; main 4/172).
6. **Outage (new, on 0.11.19)**: IW10 must not reintroduce a stall. I-arm stall mean <= 0.3 s at OW2 and at OW4 (B reference
   0.20 / 0.09 s), no I cell > 2.0 s at any D, I stall not growing with D; OW8 reported (both arms kill the leg and rejoin there;
   rejoin-dominated, n = 4 cannot separate 0.2 from 0.3 s). Goodput over the 120 s outage rows within the rail.

**Falsifiers** (any one refutes): held W on U2-H21 within 5 % of 4.8 BDP; qsxi still growing after 5 s on a row with
b-hat x m-hat > 8.3 kB; a row's goodput < 0.95x main or ping > 1.25x main (a TRADE, not a merge); first-3 s bytes on the
cold-start row < 0.95x main, scored per row and pooled (the original clause: iw10-vm1 read H21 at 0.931 per row; a per-row
repeat below 0.95 is a miss reported for the owner, with the pooled figure alongside); I-arm outage mean stall > 0.3 s at OW2 or OW4, or any I outage cell stall > 2.0 s; a stall or
collapse (a run >= 10 s of seconds below 5 % of the cell's median, `zrun` in `cell.py`) in any row.

## 5. Open points stated up front

- No t90 and no forced first-round-loss row (as in iw10-vm1); the recovery/ProbeRtt floor claim rests on the unit test and the
  "no collapse in any row" reading.
- Per-cell qsxi counts are expected above the host sim (handshake/ping traffic opens the first rounds).
- Main's W/T above 1.2 shows the 2*W_init floor binding on M; qsxi cannot be compared with main (no gauge there).
- The `a57f6010` test update is exercised in CI/Docker (sim_rejoin), not on the VM.

## Addendum (written after session A, before any added row; the sections above are unchanged)

Session A's outage rows (n = 4) read I OW2 mean 0.303 s, I OW4 mean 0.884 s (max 1.935 s), while the M arm (the bump build) read
0.446 / 0.487 s, i.e. M did not reproduce the 0.20 / 0.09 s of the bump session either: the stall is phase-dependent and n = 4 is
too small to separate arms. Session C adds OW2 and OW4 passes 5-10 (6 more cells per arm and row, ABBA, 24 cells,
`scripts/cells-c.txt`), unchanged rig and arms. The registered bound (I mean <= 0.3 s at OW2 and OW4) is scored on the sessions
A + C pooled (n = 10 per arm and row) and, separately, on A alone as registered. No other clause changes.
