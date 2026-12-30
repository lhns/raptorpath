# iw10-v4-vm2: VM2 re-proof of the 10-packet initial window on quinn-proto 0.11.19 (2026-12-21/22)

Registration: `docs/results/reg-iw10-v4.md` (written before the first scored row; one marked addendum after session A: the outage
rows were extended). Data (scrubbed, 0 residual hits), scripts and tables: `evidence\release\iw10-v4-vm2\` (`a/` `b/` `c/` cells,
`cells-core.tsv`, `agg.txt`, `outage.tsv`, `outage-summary.md`, `docker/`, `scripts/`). All arms on VM2 only.

## Verdict

- **VM: no rail broken on any row** (goodput I/M 0.996-1.018, ping p50 I/M 0.92-1.03). Row classes by the registered rule:
  H23 DOMINATES (dU +0.039, 5/6, ping -8 %), every other row SAME; preset class DOMINATES (one row).
  The window mechanism reproduces as registered (held W follows the model, qsxi flat after 5 s).
- **Three things are NOT clean and block a plain merge**:
  1. **GitHub CI is red** on `cc-iw10-v4`: the `sim` job fails (details below). Two sim tests, both on knife-edge
     schedules, flip under IW10 + 0.11.19; they were hidden before by the earlier sim_rejoin failure (fail-fast).
  2. **Outage clause (new) is falsified as registered, but not by IW10**: I mean stall 0.382 / 0.798 s at OW2 / OW4
     (bound 0.3), the M arm (the bump build) reads 0.318 / 0.780 s on the same cells (n = 10 each). The stall still exists
     on 0.11.19 main (M OW4 max 2.63 s); the IW10 arm is not worse than main (difference inside noise). The earlier bump
     session's 0.09-0.2 s was an n = 4 low draw.
  3. **Cold start per row**: first 3 s I/M < 0.95 on H21 (0.909), H22 (0.863), R1 (0.883); pooled 0.989. Registered clause
     says per row, so it is met as a miss on three rows (H21 again, as in iw10-vm1). First 1 s pooled 0.908 (predicted
     0.96-0.97).

## Arms and sessions

- M = github main `50ed8ac9`, binary sha256 `0b7140bf9a7f3c10600a5b016d632e2ece2c46ccfce78eef099359177dd40242` (the same sha as
  the bump arm B of `quinn-bump-vm2`: the build reproduces); quinn-proto-0.11.19 embedded; no `qsxi=` string.
- I = `cc-iw10-v4` `0dd74cfc4acfe3de371e8796429cd5f0b70fb2e9` (main + 8d431680, 978fc7c8, 01de3c72 cherry-picked, + a57f6010; no
  restore grant), sha256 `46eb234c1f00b0ce84e0db9db49f461cccbe882389ffaa40c6fb5f738569b566`; quinn-proto-0.11.19; prints `qsxi=`.
  Both built on VM2 in fresh target dirs with `--locked`; every cell's `meta.txt` carries its arm's sha (60 + 60 cells, no mismatch).
- Sessions: smoke (4 cells, unscored, deleted), A = outage passes 1-4 + core passes 1-2 (56 cells), B = core passes 3-6 (64),
  C = addendum OW2/OW4 passes 5-10 (24). Each far under 5 h (about 3.0 min per cell), on-VM timeout 17400 + waiter, no ABORT, no void.
  Core: U2, H20-H24, D4, R1, 120 s, auto, RWM_DIAG=1, soak topology 20+10, n = 6, ABBA. 96 cells; collapse gauge zrun = 0 on all.
- VM2 left idle, `~/iw4` removed, no raptorpath, no rp-* netns, no lock.

## Core rows (mean of 6 passes; `agg.txt`)

| row | arm | goodput | ping p50 | p95 | W/BDP p0/p1 | W/T p0/p1 | Startup p0/p1 | qsxi growth after tL+5 s |
|---|---|---|---|---|---|---|---|---|
| U2 | M / I | 17.72 / 17.75 | 71 / 70 | 96 / 95 | 4.77,4.78 / 3.18,2.73 | 1.63,1.81 / 1.16,1.03 | .99,.99 / .99,.99 | 0 |
| H20 | M / I | 19.59 / 19.62 | 79 / 79 | 113 / 125 | 4.77,4.78 / 3.32,3.03 | 1.42,1.69 / 1.08,1.03 | 1.00,.99 / .99,.99 | 0 |
| H21 | M / I | 20.51 / 20.56 | 82 / 82 | 122 / 120 | 4.77,4.78 / 3.54,3.31 | 1.44,1.64 / 1.03,1.05 | .99,.99 / .99,.99 | 0 |
| H22 | M / I | 21.57 / 21.48 | 93 / 96 | 161 / 164 | 4.79,4.79 / 3.83,3.84 | 1.29,1.33 / 1.05,1.02 | .99,.99 / .99,.99 | 0 |
| H23 | M / I | 22.31 / 22.39 | 196 / 180 | 338 / 318 | 4.80,4.93 / 3.92,4.51 | 1.25,1.18 / 1.03,1.12 | .99,.98 / .70,.99 | 0 |
| H24 | M / I | 22.91 / 23.04 | 216 / 209 | 429 / 427 | 3.75,4.22 / 3.53,3.94 | 1.09,1.11 / 1.00,1.03 | .27,.62 / .18,.64 | 0 |
| D4 | M / I | 21.16 / 21.54 | 219 / 220 | 419 / 402 | 3.63,3.12 / 3.63,2.88 | 1.01,.91 / .99,.88 | .04,.23 / .03,.11 | 0 |
| R1 | M / I | 21.39 / 21.64 | 227 / 217 | 437 / 377 | 3.90,3.44 / 3.61,2.89 | 1.03,.97 / .97,.87 | .11,.28 / .02,.10 | 0 |

U (delta 0.5), I vs M, paired per pass; classes by the `reg-cap-j2` rule (bands g 0.98-1.02, d 0.95-1.05):

| row | gp I/M | ping50 I/M | dU | passes dU>0 | class |
|---|---|---|---|---|---|
| U2 | 1.002 | 0.99 | +0.009 | 5/6 | SAME (inside bands) |
| H20 | 1.001 | 1.00 | -0.000 | 3/6 | SAME |
| H21 | 1.002 | 1.00 | +0.003 | 4/6 | SAME |
| H22 | 0.996 | 1.03 | -0.017 | 3/6 | SAME |
| H23 | 1.004 | 0.92 | +0.039 | 5/6 | DOMINATES |
| H24 | 1.006 | 0.97 | +0.019 | 4/6 | SAME |
| D4 | 1.018 | 1.00 | +0.015 | 4/6 | SAME |
| R1 | 1.012 | 0.96 | +0.031 | 3/6 | SAME |

(iw10-vm1 read R1 dU +0.130 in 6/6 and D4 +0.048; here R1 +0.031 3/6, D4 +0.015: the delay benefit on D4/R1 did not repeat.
Main's own ping on D4/R1 differs between the two sessions' kernels of the bump, so no mechanism is claimed.)

## Cold start (iperf per-second bytes; Mbit/s, mean of 6; I/M)

| row | first 1 s | first 3 s | first 10 s | per-pass 3 s I/M |
|---|---|---|---|---|
| U2 | 1.122 | 1.077 | 1.023 | 1.05 .96 1.12 1.02 1.56 .95 |
| H20 | 0.954 | 0.997 | 0.998 | 1.05 .69 .96 1.02 1.45 1.02 |
| H21 | 0.870 | **0.909** | 0.976 | .94 .96 1.05 .92 .53 1.12 |
| H22 | 0.694 | **0.863** | 0.950 | .73 .96 1.14 .77 .79 .86 |
| H23 | 1.061 | 1.024 | 1.013 | .98 .98 .93 1.26 .94 1.12 |
| H24 | 0.865 | 1.028 | 1.036 | .86 1.00 1.31 1.28 1.00 .85 |
| D4 | 1.092 | 1.230 | 1.199 | 1.68 1.23 1.00 2.00 .83 1.43 |
| R1 | 0.761 | **0.883** | 1.005 | .74 1.37 .58 1.24 .92 .71 |
| pooled | 0.908 | 0.989 | 1.021 | |

Forward-row server intervals are quantised to 128 KiB (1 s figures good to about 8 %, 3 s to about 2 %); R1 is exact. D4 has
the main arm's very low first seconds (7.3 / 11.6 Mbit/s), so its ratio is not a benefit claim. t90 not measured.

## Registered predictions scored

| clause | result | verdict |
|---|---|---|
| 1 qsxi flat after the first rounds | end - at(tL+5 s) = 0 on 96/96 cells, both paths; counts 27-63 per path (iw10-vm1 20-44, host sim 15-26: higher again, shape as predicted) | held |
| 2 W follows the model target | U2/H20/H21 3.18/2.73, 3.32/3.03, 3.54/3.31 (from 4.77); H22 3.83/3.84, H23 3.92/4.51, H24 3.53/3.94 (4.51 and 3.53 marginally outside 3.7-4.5); W/T <= 1.1 on 14 of 16 row-paths (U2 p0 1.16, H23 p1 1.12 above); Startup share I <= M except H24 p1 0.64 vs 0.62 (noise) | held, two marginal misses of the numeric bands |
| 3 ping p50 H22-H24 not above main | H22 +3 % (96 vs 93, inside the 5 % band), H23 -8 %, H24 -3 % | held within noise (H22 +3 %) |
| 3 U2-H21 no change; D4/R1 no rail break | ping I/M 0.99-1.00; D4/R1 none | held |
| 4 goodput inside the rail | 0.996-1.018 | held |
| 4 first 1 s, first 3 s, per row | pooled 0.908 / 0.989; per row 3 s H21 0.909, H22 0.863, R1 0.883 below 0.95 | pooled held; **per-row 3 s missed on 3 rows (H21 again)** |
| 4 whole row within noise | yes | held |
| 5 W not constant across b-hat | I: 54/54 pairs (b/link ratio >= 1.5, W ratio >= 1.3); M: 1/58 | held |
| 6 outage, I mean <= 0.3 s at OW2/OW4, no cell > 2.0 s, no growth with D | session A (as registered, n = 4): OW2 0.303, OW4 0.884 (max 1.935); pooled A+C (n = 10): OW2 0.382, OW4 0.798 (max 1.990) | **falsified as registered at OW4 (and OW2 by 0.003 at n = 4); M arm equal, see below** |

Falsifiers: held W within 5 % of 4.8 BDP on U2-H21: not met. qsxi growing: not met. Rail break: not met. First-3 s per row < 0.95:
met on H21, H22, R1 (pooled not met). Outage mean > 0.3 s: met at OW4 (and OW2 pooled). Any I outage cell > 2.0 s: not met (max
1.990 s, 10 ms under). Collapse (run >= 10 s near zero): not met (zrun 0 on core cells, <= 1 s on outage cells).

## Outage rows (stall = restore to first data-size arrival at the server; s)

Session A only (registered n = 4) and pooled A + C (n = 10 for OW2/OW4; OW8 n = 4). Per-cell lists in `outage-summary.md`.

| row | arm | n | mean | max | goodput | cells > 1 s |
|---|---|---|---|---|---|---|
| OW2 | M | 4 / 10 | 0.446 / 0.318 | 0.734 / 0.734 | 20.9 | 0 |
| OW2 | I | 4 / 10 | 0.303 / 0.382 | 0.652 / 0.758 | 21.0 | 0 |
| OW4 | M | 4 / 10 | 0.487 / 0.780 | 0.694 / 2.628 | 20.6 | 3 (1.33, 2.63, 1.09) |
| OW4 | I | 4 / 10 | 0.884 / 0.798 | 1.935 / 1.990 | 20.6 | 3 (1.94, 1.01, 1.99) |
| OW8 | M | 4 | 0.588 | 0.782 | 20.1 | 0 |
| OW8 | I | 4 | 0.206 | 0.369 | 20.3 | 0 |

Reading: IW10 does not add a stall relative to main on 0.11.19; both arms show the same phase-dependent 0-2.6 s stall at OW4.
The quinn-bump-vm2 numbers (B OW2 0.20, OW4 0.09, n = 4) do not reproduce on the same binary (M here, sha identical), so the
"bump removes the stall" reading of that session rests on a low-stall draw; the pooled M OW4 mean 0.78 s is near main-before-bump
(0.95 s, n = 4). Goodput over the outage rows is unchanged (20.6-21.1 Mbit/s). OW8 kills the leg on both arms (rejoin path).
I OW4 had one cell with a death line (1/10), M none.

## CI and Docker (`docker/`)

GitHub `ci` on `0dd74cfc`: **failure**, job `sim` only (binid: success; every other job success). Docker (fresh volumes, deleted):
- green: `transport::bbr_rs` 31/31 (incl. the two new IW10 tests), `--lib gates`, `rho_deny_list` 2/2, `hint_deny_list` 2/2,
  `sim_rejoin` (a57f6010 works), sim_determinism, sim_d_frozen, sim_gate_*, sim_models, sim_mixed_rho, sim_lost_tail*, sim_s06_nack,
  sim_truth, sim_rt_identity, sim_idle_timeout, sim_account_clean_link, start_missing_leg_loopback, sim_preset_identity (PRESET_SIM=1).
- `--lib` (debug): 845 pass, 2 fail (`rcvbuf` read-back tests; Docker socket-buffer limits, green in CI `lib-release`).
- **red (both reproduce in Docker with --no-fail-fast; main is green in CI):**
  1. `sim_resend_rules::a_lost_resend_is_redetected_like_an_original_auto`: cell k = 2000, drops = 3: the third flight of k left
     60 000 us after the lost second resend; the registered bound is 36 777 us (flights at 468, 587, 605, 665 ms; pt_resend 0). The
     remaining k (2500, 3000) never ran (the first failing assert ends the test). The test's own header says the witness is
     a ~1 ms margin race that already moved with 0.11.18.
  2. `sim_shed_reach::frontier_passes_every_shed_paced` (Realtime, rho < 1, seed 42): the receiver frontier stopped at 12 040 of
     12 147 (virtual_limit): the known rho < 1 unresolved-blocker defect (`rec-evict-blocker-unresolved`: 19/30 seeds stall on
     main-equivalent), flipped by the new schedule at the fixed seed, same pattern as `iw10.md` 3(d).
  Neither was touched; changing a seed, a k or a bound is the owner's call, and an engine fix would change the I seat.

## Open
- CI red as above; the owner decides test pins vs the rho < 1 defect fix before any merge.
- Outage: the stall at OW4 is not removed by the bump (n = 10 pooled), independent of IW10; `rec-defect-ack-after-outage` should not be read as closed.
- H21/H22/R1 per-row first-3 s misses; t90 not measured; no forced first-round-loss row.
- The brief named the grant commits `fed1193e`, `6467223c`; github `cc-iw10-v3` shows `66a18a4a`, `797e9116` (excluded either way).
