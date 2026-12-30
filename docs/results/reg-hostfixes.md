FROZEN 2026-12-28 19:30 UTC, before any scored row (launch: the coordinator's hostfixes-VM worker). Smoke rows (one per arm per VM) run before the first scored row and are not scored. The ladder (`meas-ladder-0-3`) has reported; its main-cell sd is folded into section 2.

# Registration: VM guard for the stacked host fixes (stale gap walk + tail-sweep pace) against main

Roadmap nodes `rec-defect-stale-gap-walk`, `rec-defect-tail-sweep-pace`. Modelled on `reg-rhodel-identity.md` (same rig, rows, ABBA order).

**What this measures.** Two fix branches, stacked and tested as one tree (CLAUDE.md: fix branches may be stacked; never with a law
or preset change; the tree that merges is the tree that was tested):

1. `fix-stale-gap-walk`: `serve_gaps` drops the entries of a gap report below the cumulative ack before the walk
   (`walk = [max(g_s, A), g_e]`, paper §7.1). On main those entries were walked one by one into the store-miss arm: on loaded
   two-path Realtime rows 14-52 M gap seqs walked per row, about 92-99 % of the entries reaching the verdict stale
   (`rhodel-regression.md` §3, `rhodel-bisect.md`). No decision changes (host evidence, section 6); the expected effect is
   sender CPU, and through sender dwell possibly delay.
2. `fix-tail-sweep-pace` (on top of 1): a tail-sweep fire walks on past every seq the verdict gives up, and stops at the
   first seq it resends, the first not judged lost, a seq a receiver report has shown delivered, or the buffer's end (paper §3.9). At λ = ∞
   (every preset, both cells here) nothing is given up, so the walk stops at its first seq: identical by arithmetic and by the
   simulator's traces (section 6). On the VM it can only show "no regression"; its execution witness is the simulator cell at
   λ = 0 (`n1_long_lost_tail_is_given_up_within_one_sweep_period`), not these rows.

This is a fix guard: the bar is its gauge firing on the rows and no regression against main (CLAUDE.md "Bug fixes are
branches, not switches"). There is no U to win; a WIN on delay or CPU is reported, not required.

## 1. Arms

- **A** = github main at freeze, `9bea4b3b51a42da0ca0dde2b9160bc2bb5e4652d`. **B** = github `fix-tail-sweep-pace` head at freeze, `64cf9621e0765c1bdd5adbd30edbf153b6d80f71` (on `fix-stale-gap-walk` `136569dd35480c0227744b129d16a3311d9f8f78`; CI of the B head green, run 52364089964), which contains
  `fix-stale-gap-walk`. B differs from A in the binary by the two fixes only: main has moved on since the branch point (`c2df9252`) by documentation, results and roadmap commits only, so
  `git diff 9bea4b3b 64cf9621 -- raptorpath Cargo.lock tools` lists exactly the fix files (`control_msg.rs`, `diag.rs`, `mod.rs`, `sender_phases.rs`, `tests/sim_delivery_price.rs`); no merge into B was needed.
  Source tars: A.tar sha256 `4498763f80703c659eff42435ca07e2f46658e837875fcc5dffcc732da7224cc`, B.tar sha256 `ba52a9caef6151c3d1c8723fcf7a37009c95c67c79aae945fe1154f8e95fb568`.
- Source tars by `git archive`, sha256 at both ends; one binary per arm per VM, `--release --locked -p raptorpath --bin
  raptorpath`, fresh target dir (RUNBOOK §3); both ends of a row run the same binary.
- **Arm witness, every row (VOID otherwise; a VOID row is not scored and not re-run):**
  - both: `[DPRICE] lambda=inf` once in both logs; no `[GIVEUP]` line; every `[GIVEUP-L]` line `gave_up=0`.
  - B: the client's `[DIAG]` lines carry `mpr[.. passed=]` (the field exists only in B); A: they do not.
  - `ARM` in each pass dir records the letter and the binary sha256.
- **Row gate** (`content-row2/gate.py`): `recv_reason=marker`, stop margin at least 4 s, UdpNoPorts 0, `content.txt` present.

## 2. Rig, rows, cells

- Rig: B tree's `tools/soak/intake_rows.sh`, forwarded sender (third netns; `tput-rows` driver pattern), row **D4** (one inner
  TCP download, iperf3) plus `--content-udp 600`, 120 s rows, `--diag 1` (the gauges below need it; no per-entry diag lines
  exist on either arm: `[GIVEUP-L]` is per tick on main since `2e41ae81`), no rate limit.
- Links H: `--p0-rate 100mbit --p1-rate 50mbit`, one-way delay 20 / 40 ms, loss 0.5 / 1 % (the 100+50 links).
- Cells, ABBA order per cell (row i: i mod 4 in {1, 0} = A, else B), one cell per VM so both run at once:

| cell | hint | VM | n per arm | rows | session |
|---|---|---|---|---|---|
| Realtime H | `realtime` (named point) | VM1 | 35 | 70 | about 4.1 h at 210 s a row, plus build and smoke |
| Auto H | `auto` | VM2 | 35 | 70 | the same |

- **Why n = 35.** It is the most rows one session holds: (17 000 s session deadline − about 2 000 s build and smoke) / 210 s a row
  (the ladder's measured row time) = 71 rows, rounded down to whole ABBA quads (70). It is not sized from a band, because no band
  of the current machine resolves the rails in one session:
  - Realtime H on VM1 today is a noisy cell. The ladder (`docs/results/ladder.md`, branch `results-ladder`, cell M = main, n 8)
    reads ln d_mean sd 0.341 and goodput sd 9.68 of 56.1 Mbit/s (ln sd about 0.172); the noise is load variation (delay tracks
    goodput, r 0.72). The older VM1 floor (`null-vm1-rt.md`, ln d_mean sd 0.0028, ln gp 0.117) is from before the TUN drain fix
    and no longer describes the cell.
  - At those sds and n 35 per arm: band95 = t(0.975, 68) * sd * sqrt(2/35) = **ln d_mean 0.163, ln gp 0.082**. The delay rail
    (ln 0.1213) needs about 62 per arm and the goodput rail (ln 0.0513) about 88 per arm: neither resolves here. Stated before
    the run: this guard resolves the gauge (G) and CPU (C3) clauses and only large delay or goodput moves.
  - Auto H on VM2 has no post-drain null on record; the band is the session's own pooled sd (C1, C2), and the pre-drain
    `reg-rhodel-identity.md` band (ln gp 0.051, ln d_mean 0.143 at n 20) only if wider.
- One change per session: each VM runs only this A/B. Never shorten rows or cut n. Session at most 5 h (on-VM `timeout`), the
  launcher keys on the previous session's `CHAIN-DONE` (plus no raptorpath, no rp-* netns, no lock), one unscored smoke row per
  arm first. VMs idle after.

## 3. Clauses (per cell; B - A on arm means; band95 = wider of the registered and the session's own)

- **C0 arm witness** (section 1).
- **G, the gauge (the fix's own, must fire; client = the data sender's log, last `[DIAG]` reading per row, the counters are
  cumulative):**
  - G1: `[GIVEUP-L] acked=` summed over the row: A > 0 on the two-path rows (main judges passed entries), **B = 0 on every row**.
  - G2: `mpr[.. passed=]` on B > 0 on every row (the drop executes).
  - G3: gap seqs walked `mpr[.. seqs=]`: B < A per cell, reported as B/A with the A rows' `stale=` share. Expected order from
    `rhodel-regression.md`: A walks 1.6-52 M per row of which the large majority stale; B's walk falls by about A's stale count.
  - G4 (B only): `mpr[.. stale=]` (store misses left after the drop) reported; expected near 0.
  A G1 or G2 failure on any row is a defect finding; the cell is not scored.
- **C1 goodput (inner TCP, iperf `sum_received`):** |Delta ln_gp| inside band95 (Realtime H: the wider of 0.082 and the session's own): SAME. Below the band: regression (to the
  coordinator). Above: reported (a CPU-bound sender may gain).
- **C2 content delay (`ln d_mean`):** Delta inside band95 (Realtime H: the wider of 0.163 and the session's own) or negative beyond it: no regression (negative reported as a delay
  WIN). Positive beyond the band: regression. Rails for reference: Realtime 1.129x (ln 0.1213), Auto 1.25x (ln 0.223).
- **C3 CPU per packet (reported with the session's bound, as `reg-rhodel-identity.md` C3):** client tunnel process ticks per
  rpath0 tx+rx packet (`cpu-client.txt`) and the busiest thread's share (`cputh-client.txt`), the same for the server. Bound:
  t(0.975, 2n - 2) * sd_pooled(A rows) * sqrt(2/n), no fixed percentage.

## 4. Predictions (registered)

- P1 (gauge): G1 B = 0 and G2 B > 0 on every row of both cells; G3 B below A on both cells.
- P2 (CPU): client CPU per packet B < A beyond the C3 bound on Realtime H, where the stale walk is largest; on Auto H B <= A
  (inside or below the bound). A B cost above the bound is a defect finding.
- P3 (delay): Delta ln d_mean <= 0 on both cells (same or lower): the walk was a candidate seat of sender dwell
  (`rhodel-regression.md` §3 "separate observation"); no size predicted, since the seat map has not measured the dwell share.
- P4 (goodput): SAME on both cells.

**Verdict.** The fixes pass the guard when C0 and G hold on every row and C1, C2 show no regression on both cells (C3 reported
with its bound, P2 checked). A regression goes to the coordinator; nothing is merged on this guard alone without the host
evidence of section 6 and both branches' CI.

## 5. What is not tested here

- The tail-sweep walk at a finite λ (both cells run λ = ∞, where it is inert): its witness is the simulator cell and, later,
  the finite-λ Realtime point (change (c)) with its own guard.
- Bulk: no repair path change shows on Bulk rows (CLAUDE.md "No engine merge on a Bulk-only guard"); the stale walk exists at
  every hint with two paths, so Auto and Realtime carry it.

## 6. Host evidence (Docker, debug build, `--features sim,test-seams`)

- **Accepted form of the stale-gap identity (coordinator decision, recorded at freeze).** For `fix-stale-gap-walk` the identity is "identical except the shared sim RNG stream", proven by the probe patch (`gwdk/probe-identity.patch`: all 15 preset traces and all 8 rt logs byte-identical to main when the dropped entries' placement draws are replayed). It is accepted in place of byte-identical traces. The diffs below are read in that light.
- **Fix 1 identity.** `sim_preset_identity` (15 cells) and `sim_rt_identity` (8 seeds) on main against fix 1: the 9 N = 1
  traces are byte-identical; the 6 N = 2 traces and the 8 rt logs differ, exactly the cells where main's `[GIVEUP-L] acked=`
  is above 0 (N = 2: 1-2 139 per cell; rt: 3-10 per seed). All cells still `client_ok`. A local probe (fix 1 plus a replay of
  the placement draw each dropped entry took on main; never pushed; patch kept in the worker's scratch dir) makes all 15
  traces and all 8 rt logs byte-identical to main (non-diag lines; the diag lines differ only in `seqs=`, `stale=` and the new
  `passed=`). So the drop changes the random stream only.
- **Work cut, same trajectory (main vs the probe):** walked seqs per cell fall by exactly main's stale count: Realtime N = 2
  lossy 6 149 to 4 010 (-35 %), Realtime N = 2 c2 41 078 to 39 566, Auto N = 2 c2 20 088 to 20 047. Wall time per event in
  the debug sim is noise (the same binary varies 2x between cells and runs); sim CPU is not resolved, which is why C3 is the VM's.
- **Fix 2 identity.** At λ = ∞ fix 2 is byte-identical to fix 1 on all 15 traces and the 8 full rt logs.
- **Tests that fail without the fix.** `walk_reaches_only_outstanding_seqs`: main acked = 2 156 (fails), fix 1 acked = 0,
  passed = 236. `n1_long_lost_tail_is_given_up_within_one_sweep_period`: on fix 1, 284 tail give-ups in 284 fires and 314 seqs
  outstanding at 30 s (fails); on fix 2, 598 give-ups in 1 fire, nothing outstanding, give-ups span 0 us against sends 24 ms +
  P 100 ms. The N = 1 finite-λ cell gives up 560 seqs on main, fix 1 and fix 2 (a first form of fix 2 without the delivered
  stop gave up 2 444 there; cell 1's floor check caught it).

## 7. Launch addendum (written at freeze; changes no clause, bound or verdict rule)

- Rig kit per VM in `~/hfx` (fresh dir): `A.tar`, `B.tar`, `tars.sha`, `hfx-launch.sh`, `hfx-wait.sh`, `hfx-chain.sh`, `hfx-build.sh`, `hfx-driver.sh`, `hfx_witness.py`, `cell.env`. Host copy and scorer: `hfx\kit\` (scorer `hfx-score.py`).
- The launcher waits for the other session on that VM: VM1 `~/dp0b` (gone, or `chain.log` has `CHAIN-DONE` and was last written 30 min ago), VM2 `~/rpin` (the rate-pin run, the same test); then for an idle VM (no `raptorpath`, no `rp-*` netns, no lock) on two readings 30 s apart. It keys on `CHAIN-DONE`, not on a waiter marker.
- Chain (under `timeout 17400`; waiter hard stop 17700 s, `ENDED` marker only as evidence): idle check, fresh builds of A and B (`git archive` tars, sha256 at both ends, `--release --locked -p raptorpath --bin raptorpath`, fresh target dir each), binaries must differ, smoke (one unscored 120 s row per arm, the full witness must pass on both), then 70 scored rows in ABBA order (row i: i mod 4 in {1, 0} = A). No row starts after chain start + 16 600 s (DEADLINE 17 000 s minus the 400 s row timeout); a row cut by that deadline is simply not run, and the ABBA order keeps the arms balanced to within one quad. `CHAIN-DONE` is the last line of `~/hfx/chain.log` in every outcome; clean = `BUILD-DONE`, `SMOKE-OK`, `driver rc=0`, `DRIVER-DONE` in `run/driver.log`.
- Witness per row (`hfx_witness.py`, written to `witness.txt`; exit 3 in rows 1-2 stops the session): section 1's arm witness plus the row gate, plus meta (`bin_sha256` = the arm's, `hint`, `diag=1`, `rate_limit=none`). The gauge readings G1-G4 are read from `witness.txt` (client and server: `[GIVEUP-L]` sums of judged, gave_up, acked; last `mpr[]` `seqs`, `stale`, `passed`, `fired`).
- Score (host, after copy): `python -I hfx-score.py RUN_DIR tools/soak CELL`, with `BAND_D=0.163 BAND_GP=0.082` for Realtime H (the registered bands of section 2; the report uses the wider of these and the session's own).
