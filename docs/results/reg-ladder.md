FROZEN 2026-12-28T13:54:47Z, before the first scored row (session launch on VM1; the build runs first, so no row exists yet). Kit: `evidence\ladder\kit\`.

# Registration: VM1 ladder, v0.2.0 to main at Realtime 100+50 (roadmap `meas-ladder-0-3`)

**Question.** With the per-second gauge, Realtime 100+50 content mean delay read about 23.5 ms without the TUN drain fix (`rhoid-vm.md`, B arm, inner TCP
25 Mbit/s) and 52-57 ms with it (`rhoid-rt2.md`, `rhodel-bisect.md` B1; inner TCP 52-64 Mbit/s). Where did the rise come from: the drain fix (more throughput
into an unrated link), later main changes, or the diag logging? And does real use (diag off) read like the diag arm?

Read first in `rhodel-bisect.md`: the old main arm A, with per-entry give-up writes (1.1 M log lines per row), read 28 ms at 52 Mbit/s; B1, the same tree
with one line per tick, read 52 ms at 64 Mbit/s. So per-entry writes and the drain fix are two separate effects on the same two readings. The arms below pull them apart:
none of V, P, T has per-entry writes (`[GIVEUP-L]` does not exist before 62a9947d), so V -> P -> T -> M changes code only, and M vs M0 changes logging only.

## 1. Arms (every arm built on VM1 from `git archive`, sha256 both ends, `--release --locked -p raptorpath --bin raptorpath`, fresh target dir, its own Cargo.lock)

| arm | tree | tar sha256 | what it is |
|---|---|---|---|
| V | tag `v0.2.0` = `abd0f670a161554ee77c90155db8a43764b995f0` | `c2c36bc9b68755a7e6836a3f22bb5a93bbdbb554800c5bbd8499cd99b0e1e937` | the release |
| P | `fdc8755d` (pre-lambda main, before the TUN drain fix) | `fa2b6396da0248a9632938f4bb0e625314e3e3929829ecb34c0586f770847b90` | main before the drain fix; has the order hold and the rho < 1 seat |
| T | `0eedeab2` (branch `fix-tun-blocking-drain` head = P + `36ecf9f9` + a test line) | `3e9f2ce3a21df1cd7b69f0d67293358e24971136b009b3b23ca3cbde55f0dc0f` | P + the TUN drain fix, nothing else |
| M | github main `4a70bd116bae8a33f98e7ebe9826f0365b3acb8c` | `6bde6d3940217d20913f50fb0a8a45b3fa59e79a144508d9e406b8b918b74fed` | main today: drain fix, lambda = inf wired, H = 0 at Realtime, per-tick gauge, rho seat deleted |

The binary sha256 of each arm is in `meta.txt` of every row (`bin_sha256`) and in `chain.log`.

## 2. Cells (Realtime named point, hint `realtime`; links p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %; row D4 + `--content-udp 600` + ping; 120 s; forwarded sender; `--diag 1` unless stated)

No rate (phase 1): `V`, `P`, `T`, `M`, `M0` (= arm M with `--diag 0`: `RWM_DIAG` not set at all).
With rate (phase 2): `VR`, `PR`, `TR`, `MR` = the same arms with `--rate-limit R`, diag 1.

- **R = 0.95 x the arm's own measured speed** (provenance: README "Entrance rate limit" and `known-limits.md`: "about 0.95 of the measured speed, never above 1.0").
  Measured speed = the mean iperf goodput (`sum_received`) of that arm's witnessed phase-1 rows of the same arm at diag 1 (cell V, P, T, M); computed on the VM
  at the end of phase 1 (`run/rates.txt`) from rows only, no hand-set value. Unit note, reported not corrected: the limiter counts inner IP bytes; iperf reports TCP payload,
  about 3.6 % lower (1448 of 1500 B), so R is about 0.984 of the IP-byte speed.
- Rig: github main's `tools/soak/intake_rows.sh` at `4a70bd11` (from M's tar) for every arm, unchanged; scorer reads the ping metrics from branch `proof-rig`'s `content_stream.py` (the scoring side only; the rows' own content summary is main's).
- Interleaving: rotating cell order per pass (phase 1: cyclic shift by pass, passes 6-8 reversed; phase 2: cyclic shift by pass). Never shorten rows or cut n.

## 3. n and what it resolves

- **Smoke first (unscored, own directory `smoke/`, gated):** one row each of V, P, T, M, M0 and one rate row MR at 0.95 x the smoke M row's own goodput (6 rows, about 21 min). `SMOKE-OK` needs all six rows `rc=0 wit=0` (witness passes, including the per-second-gauge and diag witnesses of section 4); otherwise `SMOKE-FAILED` and `CHAIN-DONE`, no scored row exists.
- Row time about 210 s (p0: 36 rows in 2.1 h). Phase 1: **n = 8 passes** x 5 cells = 40 rows (~2.3 h). Phase 2: **n = 6 passes** x 4 cells = 24 rows (~1.4 h). Builds: 4 arms, at most 30 min each (timeout), expected well under that.
- **Drop rule (time arithmetic, no constant):** at the start of phase 2, if now + 4 x 6 x (mean measured phase-1 row time) + 400 s exceeds the session deadline, `PR` and `TR` are dropped and `VR` and `MR` continue (plus up to 2 extra passes while 2 rows + 400 s still fit before the deadline). No row starts within 400 s of the deadline (the row's own timeout). The session deadline is 17000 s after the chain starts (builds and smoke included; the outer on-VM `timeout` is 17400 s, RUNBOOK 2, so a row started before deadline - 400 s ends before it).
- **Bands.** band95 of a contrast = t(0.975, n1 + n2 - 2) x sd x sqrt(1/n1 + 1/n2), sd = the larger of the session's pooled within-cell sd and the VM1 floor of `null-vm1-rt.md` (ln d_mean 0.0028; ln goodput 0.117). At n = 8 per cell: **delay band 0.0030 at the floor** (a tight cell) and about 0.16 if the cells are as noisy as `rhodel-bisect` B1 (own sd 0.15); **goodput band 0.126** (floor).
- What goodput resolves: only differences of about 13 % or more (ln 0.126). It does NOT resolve the 0.95x goodput rail (that needs n = 42 per arm at this sd, `null-vm1-rt.md`); the expected ladder effects (ln gp about +0.7 for the drain fix) are far above 0.126, the rate-limit effects (README: 65-85 % of unlimited) are also above it. Delay is the prioritised clause.
- Reported with every contrast: dU = d ln gp - 50 d ln d_mean (delta 50, Realtime); the two rails (goodput 0.95x, delay 1.129x) are reported as crossed or not and are not a merge verdict (instrument node).

## 4. Witness (every row; a VOID row is not scored and not re-run; script `ladder_witness.py`)

- `meta.txt`: `bin_sha256` equals the arm's, `hint=realtime`, `diag` and `rate_limit` equal the cell's.
- Both logs: `protocol_hint: realtime` (the resolved-configuration line, the version proof beside `bin_sha256`; `--version` of each arm is in `chain.log`).
- M at diag 1, client log: per-seq give-up lines (`[GIVEUP-L] seq=`, `[GIVEUP-NS] seq=`) = 0 and tick lines (`[GIVEUP-L] judged=`) > 0: the per-second gauge executes, no per-entry writes (the check of `rhodel-bisect` B1). V, P, T: the per-seq and tick counts and the top tags are recorded in the row's witness line (an unexpected per-entry tag shows).
- Both logs: the `[GATES]` line's `RWM_DIAG=` equals the cell's diag.
- V: no `[DPRICE]`, no `[ORDER]`. P, T: no `[DPRICE]`, `[ORDER] hold_s` present. M, M0: `[DPRICE] lambda=inf` and `[ORDER] hold_s=0` in both logs, no `[SHEDH]`.
- diag 1: `[DIAG]` lines in the client log. diag 0 (M0): no `[DIAG]` and no `[INTAKE]` line in either log (the execution witness that `RWM_DIAG` was unset).
- Content gate (the content-null2 gate, carried over unchanged): `recv_reason=marker`, `recv_margin_s >= 4`, UdpNoPorts 0.
- Version line: a per-row startup version line does not exist in the log; the stand-in is `bin_sha256` (per row) + each arm's `--version` (in `chain.log`) + the wire version from the log's `handshake complete local_version= peer_version=` line, recorded per row.
- Per row, recorded: client and server log lines and bytes, the tag histogram, window_reliable (the "diag lines per row" witness). A VOID by identity in pass 1 stops the session (systematic defect).
- Session clean = `BUILD-DONE`, every row witnessed or logged VOID with its reason, `DRIVER-DONE`, `CHAIN-DONE` in `~/lad/chain.log`.

## 5. Predictions and decision rules (fixed now; "OUT" = |diff| beyond band95; contrast = second minus first, on ln d_mean unless stated)

Priors (read before freezing): `rhoid-vm.md` A/B (VM1, main before the drain merge, per-entry give-up writes): 23.5 ms, 25 Mbit/s. `rhoid-rt2.md` A (VM1, drain fix + per-entry writes): 29.2 ms, 64 Mbit/s block 1; B (one line per tick): 56.9 ms. `rhodel-bisect` block 2: A 28.0 ms / 52 Mbit/s, B1 52.0 ms / 64 Mbit/s. Against the drain fix as the cause: `tdrain-vm.md`, Realtime H on VM2 (no per-entry writes in either arm): the fix was neutral (goodput -0.024, delay +0.009, both inside). So the priors disagree on where the rise sits, and the per-entry writes (node `meas-defect-diag-brake`) braked every arm of those earlier readings, which none of V, P, T has.
Registered predictions (the coordinator's reading: the drain fix let throughput rise, the per-entry logging hid it):
- P is NOT braked by logging, so it is not the 23.5 ms reading by construction: no prediction of its level; its level and V's are reported against 23.5 ms and 28 ms.
- T - P is OUT and positive in goodput and in delay (the drain fix lets the inner TCP fill the unrated links); M - T is IN at delay.
- M0 - M is IN (real use reads like the per-second-gauge arm): no per-entry writes exist in either, and diag 1 at one line per tick is cheap.
- With a rate: TR and MR delay is OUT and below T and M (T/M no-rate to rate: negative); PR is IN or small against P (P did not fill the link); goodput at rate is 65-85 % of the arm's no-rate goodput for T and M.

Reading of Q1 (where the delay rise came from), by T - P (drain fix) and M - T (everything since):
1. T - P OUT positive and M - T IN: **the drain fix**. It lets the inner TCP fill the unrated 100+50 links, and the extra traffic waits in the link queue (the same mechanism as the Auto known limit).
2. T - P IN and M - T OUT positive: **a post-drain change on main** (lambda wiring, H, the tick gauge, rho seat deletion). Named as a follow-up bisect; this session cannot split it further.
3. Both OUT positive: both; shares reported as (T - P) and (M - T) over (M - P) in ln.
4. Both IN: no step of the ladder moves delay. Then branch on the level, not on a logging inference: all four near 23.5 ms means the 52-57 ms readings are the logging arms' (the tick gauge, diag-brake qualified); all four near 52 ms means 23.5 ms was a braked reading. Anything else is reported with the levels.
5. P - V (before the drain fix, against the release), by the same delay and goodput bands: IN means main before the drain fix has not moved Realtime 100+50 from v0.2.0; OUT is reported with sign and size and is not bisected here.

Reading of Q2 (real use): M0 - M IN on delay and goodput: real use reads like the per-second-gauge arm. OUT: stated with sign and size, and which of P or T it lies nearer to.

Reading of Q3 (a rate): for each arm, XR - X (rate against no rate) at delay and goodput, and the drain fix at rate (TR - PR), main at rate (MR - TR), the ladder at rate (MR - VR). If TR and MR delay returns inside the P band while goodput stays above P's, the drain fix is a net speed win at a rate and the delay rise is the no-rate queue only.

Cross-phase caveat: the rate contrasts XR - X (VR - V, PR - P, TR - T, MR - M) compare phase 2 with phase 1, hours apart, so time drift is confounded; only the within-phase contrasts (V, P, T, M, M0 among themselves; PR, TR, MR, VR among themselves: TR - PR, MR - TR, MR - VR; M0 - M) are interleaved and clean. The XR - X rows are reported as indicative.

## 6. Scoring

`python -I ladder-score.py RUN_DIR evidence\ladder\rigx\tools\soak` (kit; prints per-cell means and sd, log lines per row, all contrasts above with band, verdict, dU). Rows are copied off, scrubbed (user, host, IP, home path: 0 hits), the run dir deleted, VM left idle.

## 7. Kit sha256 (uploaded to VM1 `~/lad`, identical on both ends; LF line endings)

```
f24f13bfd4d360abe2e821c56e814168ac4d503bcf13ce3cc0e0676ebb7b7291 *ladder-build.sh
53a56aae6c82be18bdfb0515d3798dbda3c01209a4e91a93812af1ea5d8c2857 *ladder-driver.sh
6123089c38b5b0e07931eca937029024f38639a658104b839b5c0d32af3b5c45 *ladder-chain.sh
010c4a41a6be847788e5fa32fc6f57302cd9ccdd36f6ca06d99d97eb2f24b147 *ladder-wait.sh
d96ef25b9fea3217793c817306b523bc1ab5e0746eb69d868f50d38478b65ba1 *ladder_witness.py
e25c47357e395222018e8c25634fd25460267914a0a5fd338ce53dbcb0423b89 *ladder-score.py
```
