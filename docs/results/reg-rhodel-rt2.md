FROZEN 2026-12-27 23:21 UTC, before any scored row (launch: the coordinator's rt2-guard worker, VM1). Smoke rows (one per arm per block) run before the first scored row and are not scored. Supersedes the DRAFT line below.

**Frozen arms and binaries.** A = github main `9022d0b542c158a4939f4f3cf5a4a4f04899fc03` (TUN-drain merge `11f99d55` and rig-config merge included). B = github `rho-seat-delete` merge commit `eddb9059e089044ae5ab73faf905150b8521e454` (branch head `ed9f3a6c` merged with that main; clean merge, no conflicts; pushed to github). CI of B's head: run id 52187227964 (workflow `ci`, queued at push 2026-12-28); its result must be green before the guard is scored (recorded in the addendum). The Rust diff A to B is the seat deletion and the `[GIVEUP-L]` tick format.
Source tars (git archive): A.tar sha256 `1c0244f6de7175e5f19dbb70677c10b9b36d504027d74cc1f1f6988ad842db4b`, B.tar `feb9477b000c2d2bd71cbada4280ccc7df13c79ce64c53b3b74ccd1d8da70834` (verified at both ends; the VM build aborts on a mismatch). Binaries: built on VM1 from these tars (`--release --locked -p raptorpath --bin raptorpath`, fresh CARGO_TARGET_DIR per arm), sha256 recorded in the addendum before the first scored row.
Rig: `tools/soak/intake_rows.sh` blob `d5b610340d5efe7f5413bc72d5246e000e38d819`, identical in A and B (it has `--config`; `rig-config` is merged into main), run from A's tree for both arms. Driver: `evidence\rt2\driver.sh` (copies on VM1 `~/rt2/`). Per-row witnesses: `dpw.txt` and `hwit.txt` (config line, zero-goodput seconds, PAWSEstab per namespace). Block 1 config file: one line `order_hold_s = inf`.
Launch time: in the addendum below. Bands in section 3 are frozen as written; the pre-TUN-drain source of the block 1 bands is noted in section 7 (the session's own band governs when wider).

DRAFT 2026-12-27, not frozen, not launched (the coordinator freezes: names the shas, the VM, the launch time). Successor of `reg-rhodel-identity.md` for its Realtime H cell, which read inner-TCP goodput B - A = -0.0656 against 0.0628 (`rhoid-vm.md`); `rhoid-vm.md` "Zero-second check" shows that gap is carried by 2.75 more PAWS-collapse seconds per row on B (OLS arm coefficient given the zero seconds -0.003).

# Registration: sharper VM1 guard for deleting the rho < 1 seat (branch `rho-seat-delete`) against main, Realtime H

**What this measures.** Same change as `reg-rhodel-identity.md` (the retention dial and the whole rho < 1 seat go; the host proves the sim byte-identical at every named point). The first guard's one scored clause that failed was the inner TCP at the Realtime named point, where H = 0 makes every row collapse for about 11 s (PAWS, `ohold-tcp-diag.md`) and the goodput metric is chaotic. This guard asks the same question twice, in two ways: block 1 removes the collapse from both arms so that the goodput clause can resolve a real cost; block 2 reads the named point itself, scored only on the content stream, where the first guard showed delay identical to 0.0000.

## 1. Arms and rig

- **A** = github main at the freeze (it will include the TUN-drain fix merge; record the sha). **B** = github `rho-seat-delete` with that main merged (record the merge sha; CI of its head green). Delta A to B = the seat deletion (`0555c6da`, `ee3cc916`), the tick-format `[GIVEUP-L]` (`2e41ae81`), and the branch's tools/l1 commits (no Rust). One binary per arm, built on the VM per RUNBOOK section 3 (fresh target dir, `--release --locked -p raptorpath --bin raptorpath`); the launcher aborts on a sha256 or source-tar mismatch.
- **Rig:** `tools/soak/intake_rows.sh` from github `rig-config` (main plus the `--config` passthrough of `70ee6565`; the same file for both arms), forwarded topology, row D4 (one inner TCP download, iperf3) plus `--content-udp 600`, 120 s rows, `--diag 1`, `--hint Realtime`, H links `--p0-rate 100mbit --p1-rate 50mbit`, 20/40 ms one way, loss 0.5/1 %, no rate limit: the row of `reg-rhodel-identity.md`, so its row gate (`content-row2/gate.py`) and metric tool (`content_stream.py row_metrics`) apply. CPU files recorded, reported only.
- **VM1 only, one session**, on-VM `timeout 17400` (5 h), driver refuses a row after 16 000 s, on-VM launcher keyed on `CHAIN-DONE` of the previous session's `chain.log` plus no `raptorpath`, no `rp-*` netns, no lock; clean = `CHAIN-DONE`, `s1 rc=0`, every `driver.log` row `rc=0`, `DRIVER-DONE`. VM left idle.
- **Order:** ABBA within each block (row i of a block: i mod 4 in {1, 0} = A, else B); block 1 first, then block 2, one smoke row per arm per block (unscored). Time: 48 scored rows at about 205 s = 2.7 h, plus two builds, smoke and copy-out: about 3.5 h, inside 5 h. Never shorten rows or cut n.

## 2. Blocks

| block | what differs from the named point | n per arm | rows | scored on | inner TCP |
|---|---|---|---|---|---|
| 1 | both arms run with `--config` a file holding `order_hold_s = inf` (the diagnosis's `Binf`; no overtaking, no PAWS cascade) | 12 | 24 | inner-TCP goodput (`ln_gp`), content delay (`ln_d_mean`) | scored |
| 2 | none: Realtime named point, H = 0 | 12 | 24 | content `ln_d_mean` and delivered share (`sigma`) | reported only |

Why block 1: `ohold-tcp-diag.md` (VM1, 12 passes, `A` main vs `Binf`): with H = inf the collapses are gone (deep 0, PAWS 0), and A, Binf and Ar read inside +-0.024 at 12 passes. A goodput clause on a no-collapse arm pair has a band 4 times tighter than the 0.0628 of the collapsing pair, and the deleted seat's code path (the receiver hold, the shed) is exactly what H = inf exercises hardest: held packets are what the seat's evicting hold used to touch. Why n = 12 each: the same count as the diagnosis the band is read from, and the first guard's per-row sd of 0.117 is the collapse noise that block 1 removes.

## 3. Bands (derived, not chosen)

Band95 = 95 % half-width of a difference of two arm means, t(0.975, 2n - 2) * sd_pooled * sqrt(2/n), the form of `reg-rhodel-identity.md`. Each block uses the wider of the registered value below and the session's own (`tools/soak/content_stream.py bands`).

- **Block 1 ln_gp, registered 0.023.** From `ohold-tcp-diag.md` VM1, the no-collapse contrasts at n = 12: Binf vs A paired 95 % half-width 0.019, Ar vs A 0.024. Paired half-width h = t(0.975, 11) * s_diff / sqrt(12) gives s_diff = h * sqrt(12) / 2.201 (0.030 and 0.038), the per-row sd is s_diff / sqrt(2) (0.021 and 0.027), and the unpaired band at n = 12 is t(0.975, 22) * sd * sqrt(1/6) = 2.074 * 0.027 * 0.408 = 0.023 for the wider (0.018 for the narrower). The wider is registered; its source is a 12-pass VM1 diagnosis on the pre-TUN-drain binary, so the session's own band will replace it when wider. Rail for reference: ln 0.95 = -0.0513.
- **Block 1 ln_d_mean, registered 0.004.** `ohold-tcp-diag.md` VM1: Binf vs A, Delta ln d_mean +0.002 +- 0.004 (paired, 12 passes).
- **Block 2 ln_d_mean, registered 0.0024.** `rhoid-vm.md`: VM1 Realtime H n = 28 per-row sd_pooled 0.0028; at n = 12: 2.074 * 0.0028 * 0.408 = 0.0024. (The 0.1174 of the first guard was VM2's heavy-tailed rows and is not used.) Rail for reference +0.121.
- **Block 2 sigma (delivered share), registered 0.0003** (VM2 value of `reg-rhodel-identity.md` scaled by sqrt(23/12) = 0.0004; the first guard's VM1 band was 0.0000 at sd 0.0001; the wider, 0.0004, is registered).
- A band that comes out wider than the row-level tail it resolves (a band over 0.05 on ln_gp in block 1, i.e. the collapses were not removed) is reported as a failed block: it does not score SAME.

## 4. Witness (every row; VOID otherwise, not re-run; a block below its n reports at the n it reached, band rescaled, and goes to the coordinator)

As `reg-rhodel-identity.md` section 1: `gate.py` pass (recv_reason=marker, stop margin at least 4 s, UdpNoPorts 0); `ARM` with the binary sha256; `[DPRICE] lambda=inf` once in both logs; no `[GIVEUP]`; every `[GIVEUP-L]` `gave_up=0`; no `floor_rx` or `floor_late` above 0 in the last `[CTLD]`; B: no `[SHEDH]` line (A: present, so the grep executes; on this main it still has the seat). Added:
- **Block 1 executes H = inf:** `meta.txt` records `config=` the file and the file reads `order_hold_s = inf`; the row's iperf shows zero-goodput seconds <= 1 and `TcpExt` receiver PAWSEstab = 0 (`counters.txt`). A row with a zero-second or a PAWS discard is not a block-1 row (the config did not take): VOID and reported.
- **Block 2 executes H = 0:** `meta.txt` records `config=none`; the arm's zero-second count and PAWSEstab are recorded per row and reported with the verdict (the collapse is the metric's confound; the zero-second count by arm is shown beside it, as in the `rhoid-vm.md` zero-second check).

## 5. Decision rule (fixed now)

- **Merge reading:** block 1 `|Delta ln_gp|` and `|Delta ln_d_mean|` inside their bands, block 2 `|Delta ln_d_mean|` and `|Delta sigma|` inside theirs, and every witness row holds: SAME, and with the host identity evidence (`sim_preset_identity`, `sim_rt_identity`, deny lists, CI) and the first guard's Auto H and Bulk H cells this is the identity the registration asked for. Block 2 inner TCP and CPU are reported, not scored.
- **Outside any of the four clauses (in the direction of B cost or of unexplained gain, both):** the effect is real and is not retried. No third identity run. Bisect the difference between the arms by the two commits that differ in behaviour: build `2e41ae81` (the tick-format `[GIVEUP-L]`, the logging change, no seat change) and `0555c6da` on top of main with the same rig and the failing block only, 12 per arm; the clause that moves with the gauge commit is a logging cost, the clause that moves with the deletion is the seat's removal. The coordinator decides the merge on that result; none is read from this guard alone.
- **Block 1 failed (collapses not removed, band wider than 0.05) with block 2 inside:** reported as an inconclusive goodput clause; it goes to the coordinator with the block's own band and the zero-second counts. It is not rerun with a different n.

## 6. Reported, not scored

d_p50, d_p95/p99, lost, reorder, retrans (inner RetransSegs), late counts, CPU (`cpu-*.txt`, `cputh-*.txt`, as `rhoid-vm.md` C3, with the log-lines-per-row confound), zero-second counts by arm in both blocks.

## 7. Not decided here (coordinator at the freeze)

The frozen shas and tar hashes of A, B and the rig; the VM1 launch time; whether main's new TUN-drain merge changes any band source (the bands above come from pre-TUN-drain data, so the session's own band governs when wider).

# Addendum (launch notes, 2026-12-27/28 UTC; no frozen item changed)

- Binaries built on VM1 from the frozen tars (sha256 checked at both ends; `--release --locked`, fresh targets): A `3a644f6a05efc37155390c5ede658b12caf5a73a23b573302590b911d9755bf8`, B `50cc3ffa7be307d5810fa66c7aa8e549370bc2b841ede02acde6585ef0099975`.
- CI of B's head `eddb9059` (run 52187227964): success.
- Smoke (unscored, 23:29-23:40Z): block 1 A and B: config=oh_inf.toml, zero_s 0, PAWSEstab 0 in all namespaces (H = inf executes). Block 2 A and B: config=none, zero_s 10 / 6, receiver PAWSEstab 85678 / 115650 (H = 0 collapse present). Arm witness: A shedh 152-153, B 0; `[DPRICE] lambda=inf` once per log; giveup 0, giveupL gave_up=0.
- Launch: chain started 2026-12-27T23:41:02Z on VM1 (`~/rt2/chain.sh`, on-VM `timeout 17400`, driver hard stop 16000 s); rows run about 175 s, 48 rows: expected end about 2026-12-28T02:05Z, latest 04:41Z. End marker: `CHAIN-DONE` in `~/rt2/chain.log` after `s1 rc=...`; clean = `s1 rc=0`, every `driver.log` row `rc=0`, `DRIVER-DONE`.
