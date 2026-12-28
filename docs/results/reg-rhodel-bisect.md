FROZEN 2026-12-28T03:24:08Z, before any scored row. Shas and tar sha256 as in section 1 (branches pushed to github, bisect-only). The binary sha256 of each arm is recorded by the session (`ARM` in every row, `build.out`) before the first scored row. Launch: `evidence\bisect\launch.sh` on VM1, armed on `CHAIN-DONE` in `~/dp0/chain.log` plus a 30 min grace (or `~/dp0` deleted) plus an idle VM; the session clock (5 h) starts then.

# Registration: bisect of the rt2 Realtime delay effect, 2e41ae81 (tick-format [GIVEUP-L]) vs 0555c6da (rho < 1 seat deletion)

**What this measures.** In `rhoid-rt2.md`, two of four clauses were outside their bands: B − A content ln d_mean was +0.664 at
H = 0 (block 2) and +0.041 at H = inf (block 1). B carried both commits (rt2's §5 rule: bisect, failing blocks only, 12 per arm).
`rhodel-regression.md` shows the following:
- At rho = 1 neither commit changes a decision. A ran no rho < 1 arm: `[SHEDH] evals=0`, `window_reliable: true`.
- The one large runtime difference is A's per-entry synchronous `[GIVEUP-L]` write in the client's `serve_gaps`: 0.4-2.3 M per row,
  against B's one line per tick.
- B's extra delay sits in the receiver's A_x (forward queue plus sender dwell), in episodes A never enters.

This session attributes the effect to one commit.

## 1. Arms

| arm | tree | Rust delta from A | per-entry give-up writes | `[SHEDH]` line |
|---|---|---|---|---|
| A | github main `f8e4e0e2` (= 9022d0b5 + cab03db3, gauge-only) | none | yes (`[GIVEUP-L] seq=`, `[GIVEUP-NS] seq=`) | yes (all-zero gauge) |
| B1 | `bisect-b1-gauge` `6ea5b370` = A + 2e41ae81 (conflict in `serve_gaps` resolved to the tick accumulator; other src hunks equal to 2e41ae81) | 2e41ae81 | no (tick line, stale entries in `nan=`) | yes |
| B2 | `bisect-b2-deletion` `a2254d5f` = A + 0555c6da (src diff byte-equal to 0555c6da) | 0555c6da | yes | no |

Source tars (git archive), sha256 (`evidence\bisect\tars.sha`):
- A `addc644adc58d8b34d8d71e7aab0570ddef613b075c6f3d9f64f765fb8701158`;
- B1 `af11587ba08e232c1c25c17878f85d8f6e95259ade6c08efc0e3e34ec2e52e46`;
- B2 `69bb7be9d3e858eeef2fa129585142d78a9f371783bf3d05c874f1da1801336f`.

Each tar is built on VM1 (`build.sh`: `--release --locked -p raptorpath --bin raptorpath`, fresh target per arm). The session aborts on
a tar mismatch, a failed build or non-distinct binaries.

A vs rt2's A: cab03db3 splits the stale entries' line tag and keeps one write per entry. A's block 2 d_mean against rt2's A (29.2 ms,
ln 3.376) is reported as the VM-state check.

## 2. Rig, order, n

- **Rig:** `rhoid-rt2` unchanged:
  - `tools/soak/intake_rows.sh` blob `d5b61034` from A's tree;
  - D4 + `--content-udp 600`, 120 s, `--diag 1`, `--hint Realtime`, `--p0-rate 100mbit --p1-rate 50mbit`;
  - block 1 `--config` (`order_hold_s = inf`), block 2 none.
- **Order:** block 2 first, then block 1. 36 rows per block, 12 per arm (the n that rt2 §5 fixes). The sequence is the balanced
  18-row block `A B1 B2 B2 B1 A B1 B2 A A B2 B1 B2 A B1 B1 A B2`, twice. A smoke of one row per arm per block comes first, unscored and
  gated.
- **Session:** VM1, `evidence\bisect\launch.sh`:
  - starts on `CHAIN-DONE` of `~/dp0/chain.log` plus idle (no raptorpath, no `rp-*` netns, no `/tmp/rwm-vm.lock`, no `~/rp.lock`);
  - takes the lock; DEADLINE = 5 h from then; no row starts within 400 s of it;
  - clean = `BUILD-DONE`, `SMOKE-OK`, `s1 rc=0`, every row `rc=0 ARMWIT=ok`, `DRIVER-DONE`, `CHAIN-DONE`.
- **Never shorten rows or cut n.** A block below its n reports at the n reached, with the band rescaled.

## 3. Witness (every row; VOID otherwise, not re-run)

- `ARM` carries the binary sha256.
- `[DPRICE] lambda=inf` once per log, no `[GIVEUP]`, no `gave_up>0`, `floor_rx = floor_late = 0` in the last `[CTLD]`.
- The arm's 2×2 witness on the client log:
  - A: per-seq lines > 0, tick 0, `[SHEDH]` > 0;
  - B1: per-seq 0, tick > 0, `[SHEDH]` > 0;
  - B2: per-seq > 0, tick 0, `[SHEDH]` 0.
- Block 1: config file present, zero-goodput seconds ≤ 1, receiver PAWSEstab 0. Block 2: `config=none`.

## 4. Bands

Band95 = t(0.975, 22) · sd_pooled · sqrt(2/12) per pair, and the wider of the session's own band and rt2's own band governs (same rig,
same n):
- block 2 ln_d_mean 0.163;
- block 2 sigma 0.0004 (registered in rt2);
- block 1 ln_d_mean 0.027;
- block 1 ln_gp 0.038.

Block 1 resolves only if one commit carries at least about 0.027 of rt2's +0.041. A split across both commits does not resolve at
n = 12; it is then reported as unresolved, not re-run.

## 5. Prediction and decision rule (fixed now)

- **Registered prediction (H1):**
  - block 2 B1 − A ln_d_mean is outside its band and positive (B1 near rt2's B: d_mean about 57 ms; A about 29 ms);
  - B2 − A is inside;
  - the gauges move with B1: receiver A_x p0/p1 about +25 ms, client gap seqs walked about 10 times.
  - Block 1 follows the same direction, if it resolves.
- **H1 holds (B1 outside, B2 inside):**
  - The deletion is cleared as an identity at Realtime H. Branch rho-seat-delete's delay difference against main is the removal of
    main's per-entry diag writes, a `--diag 1` measurement artefact of main, not a seat cost.
  - The merge goes to the coordinator with this result.
  - Follow-up, its own change and registration: why per-entry writes keep the client out of the high-queue state. The leading
    candidate is the stale-entry walk in `serve_gaps`.
- **Deletion carries it (B2 outside, B1 inside):**
  - It is a hot-path cost of 0555c6da that no decision change explains: code layout or the removed work.
  - rho-seat-delete does not merge. The next step is a host perf and VM seat-map diagnosis of `serve_gaps` and the receive loop on B2
    vs A.
- **Both outside:** both contribute (or interact); reported with both effects and B1 − B2; no merge reading.
- **Neither outside:**
  - The rt2 effect did not reproduce on this main and VM state. Reported with A's d_mean against rt2's A, and A's and B's gauges
    against rt2's.
  - No third run without the coordinator.

## 6. Reported, not scored

d_mean, d_p95, lost, reorder, inner TCP goodput in block 2, zero-goodput seconds, PAWSEstab, CPU (`cpu-*`, `cputh-*`). Mechanism gauges
per arm (`score.py`):
- receiver `[LAT]` A_x per path;
- symbols on p1;
- client `mpr seqs=` (gap seqs walked);
- netem backlog (`netem.txt`, file order rpc0, rpc1, rps0, rps1);
- 10 s delay time course.
