# Registration: VM session for the quinn-proto 0.11.14 -> 0.11.19 bump (VM2, 2026-12-21)

Written before any scored VM row; it does not change after the first scored row (later notes go in a marked
addendum). Source of the change and its predictions: the quinn-bump and outage-stall-quinn write-ups
(lost; see roadmap infra-defect-lost-evidence). One change: main against main + the bump.

## 1. Arms

- **M** = github main `cf1d2bfb` (engine tree identical to `09747aec`, the bump's base: `git diff 09747aec cf1d2bfb`
  is three roadmap files). Built on VM2 in a fresh target dir.
- **B** = branch `dep-quinn-proto-0.11.19` `0791ed77` (one commit on `09747aec`: Cargo.lock to quinn-proto 0.11.19,
  Cargo.toml floor `"0.11.18"`, drop-log / hoff-gate read of `datagram_send_buffer_space()` for the +32 B per-datagram
  accounting, test changes). Built on VM2 in its own fresh target dir, `--locked`.
- No `RWM_*` env on either arm apart from `RWM_DIAG=1`; same driver, same rig, same order rules. Arm witness per cell:
  `meta.txt` `bin_sha256` = that arm's sha, and the binary's embedded quinn-proto version string (checked once per
  binary at build: 0.11.14 in M, 0.11.19 in B).

## 2. Rig, rows, sessions

Rig: github main's `tools/soak/intake_rows.sh` (forwarded sender in its own netns), 120 s per row, `--diag 1`,
TUN ring default. Rig copy in `evidence\release\quinn-bump-vm2\scripts\rig\` (from `evidence\release\cap-j2-vm2\scripts\rig\`:
held rows, jitter, P24, one-way outage rows) with one addition: `--xarg X` (repeatable) appends X to BOTH `run`
command lines, used only for `--window-reliable=false` (rho < 1, section 4c). Topology S = soak topology: p0 20 Mbit/s
20 ms 0.5 %, p1 10 Mbit/s 40 ms 1 %. LF cell files; the driver aborts on an unknown arm, link, hint, row or rho.

Rows (all link S):
- **(a) one-way server->client outage**: OW2, OW4, OW8 (path 0 server->client dark from 30 s for 2/4/8 s, unlimited
  upload), auto, n = 4 per arm.
- **(b) off-Bulk core rows**: U2, H23, D4, R1, auto and realtime, n = 6 per arm.
- **(c) rho < 1 saturated rows** (`--window-reliable=false` on both ends, auto and realtime; the flag exists on main
  and the bump, default is rho = 1 at every preset, ADR-0090): auto N = 2 D4 and R1 (the two-path rows nearest to
  `auto_rlt1_n2_c2`), realtime N = 1 LR (path 0 only, 2 Mbit/s, unlimited: the rig's saturated N = 1 row) and realtime
  N = 2 D4. n = 4 per arm.
- **(d) drop-log witness row**: O1 (path 0 dark both ways 30 s from 40 s, held 18 Mbit/s), auto, n = 4 per arm:
  the one rig row where the local-drop log can fire (path death). Reported, not scored.

Sessions (each <= 5 h, on-VM `timeout 17400` + waiter, one session at a time, VM idle otherwise, copy after the
session ends; about 3.2 min per cell as in the previous VM2 session):
- s1 = (a) + (c) + (d): 24 + 32 + 8 = 64 cells (about 3.4 h). Run first: it carries the owner's open question.
- s2 = (b) auto: 48 cells; s3 = (b) realtime: 48 cells (about 2.6 h each).
Within a pass: arms M and B back to back (M first on odd passes), rows rotated by pass, preset order alternated.
A short unscored smoke (one cell per new row type, 45 s) precedes s1 to check the rig change, the rho < 1 flag
reaching both ends (startup warning in both logs), OW8 events, and cell.py; it is deleted, not scored.

## 3. Scoring

- (b): as `reg-cap-j2.md` section 3 with arms M and B. g = mean goodput B/M, d = mean ping p50 B/M (5 Hz ping over
  the bulk run); U = ln(goodput) - delta ln(ping p50), delta = 0.5 (auto), 50 (realtime); dU per pass.
  Rails: g < 0.95 or d > 1.25 on any row = **TRADE**. Noise bands (S link): g 0.98-1.02, d 0.95-1.05.
  Row class: DOMINATES / WINS / LOSES / SAME with the 5-of-6 sign rule exactly as there. Preset verdict: TRADE if
  any rail broken; LOSES if any row LOSES; DOMINATES / WINS / SAME as there. Merge classes: SAME, WINS, DOMINATES merge;
  TRADE and LOSES go to the owner.
- (a): per cell, `stall` = first data-size (>= 1000 B) c->s arrival at the server on path 0 at or after the restore,
  minus the restore time (`outage.py`, as in `cap-j2-vm2`); also `last_before`, `gap`, goodput, death/rejoin lines.
  Compared by row: mean and max per arm, per cell listed.
- (c): per cell, goodput, ping p50, and a stall reading: longest run of one-second iperf intervals below 5 % of the
  cell's median interval, and the count of such seconds. A cell is **collapsed** if its goodput is < 0.5 x the row's
  M median or it has a run >= 10 s of such seconds. Reported per arm as collapsed/n; plus the (b)-style g, d, dU.
- (d) and every row: gauges from the logs, both sides, summed over paths: sum of `[HOFF] qdisc=` (quinn discards),
  last `[DIAG] ld<i>=<data>/<ctrl>/<rej>/<staged>` and `ldr<i>`. Reported per arm.

## 4. Predictions (copied unchanged from `quinn-bump.md`, with the numbers `outage-stall-quinn.md` and `cap-j2-vm2`
## add)

**(a) Outage.** "Resume <= ~1 RTT after the first post-restore s>c arrival (sim: 9 ms; main: 841 / 1705 ms at
D = 2 / 4). The floor is the server's first post-restore packet, up to ~1 s." Operational form: the bump resumes
within ~1 RTT of the server's first post-restore packet, so its stall is bounded by the phase of that packet (up to
about 1 s) and does NOT grow with D; main shows the PTO stall (main numbers from `cap-j2-vm2/outage.tsv`, n = 3:
OW2 0.77 s, OW4 1.67 s mean). Predicted: B mean stall below M mean at OW4 and OW8; B max stall <= 1.3 s at every D.
Falsifiers: B mean stall >= M mean at OW4 or OW8; any B cell with stall > 2.0 s (a stall the fix should remove). OW2 is
reported only (main's OW2 cells ranged 0.2-1.4 s by phase, so n = 4 cannot separate it).

**(b) Core rows.** "SAME within noise. The ACK policy changed (ACKs ride data at most once per RTT +
max_ack_delay), and the drop-log/discard accounting now works on 0.11.19." Operational: every row g >= 0.95 and
d <= 1.25 (rails intact) and class SAME at auto and realtime (rails goodput >= 0.95x, ping <= 1.25x). Falsifier: any
rail broken, or any row not SAME with its class LOSES. Execution witness (drop log): `[HOFF] qdisc`, `ld`, `ldr`
reported per row and arm. Known prior: on main these gauges read 0 on every core row of `cap-j2-vm2` (checked on U2,
H23, D4, R1 and OW rows), so zero on both arms is a pass for "no spurious drops (ldr = 0)" but is NOT an execution
witness for the eviction replay; that witness is (d) and the in-repo live stress
(`quinn-bump.md`: accepted 200000, evicted 188866, logged 188866, ldr 0). Stated here so a zero is not read as proof.

**(c) rho < 1.** `quinn-bump.md`: "TWO flip client_ok -> virtual_limit, none the other way: auto_rlt1_n2_c2 and
realtime_rlt1_n1_c2 ... on the known rho < 1 defect ... both flips go against the bump ... needs an owner reading (or
a VM rho < 1 row)". The two sim cells are c2 (5 ms) and sit at a knife-edge of a known defect; the VM links are
not those cells (this rig cannot do c2's 5 ms regime or N = 1 at 100 Mbit/s; its saturated N = 1 row is LR at
2 Mbit/s). Prediction: collapsed cells are equal between arms (the flips are cell-specific, not a rate effect);
rows SAME. Falsifier (against the bump): B collapses in >= 2 of 4 cells of a row where M collapses in none, or any
(c) row with g < 0.95. A "defect present on both arms" outcome is reported as such, not as a bump result.

## 5. Open points stated up front

- n = 4 per arm for (a), (c), (d) and 6 for (b), as briefed.
- The ACK-bundling effect on goodput is expected nil; the bump's expected win is only in (a).
- The previous VM2 session's `cap-j2` J arm is not part of this comparison.
