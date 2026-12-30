# Result: VM guard for the raptorpath-core::giveup move (viz-lambda-core-g41c 4744e3c6 against main 8cbe48df), 2026-12-29, VM1

Registration (frozen): `reg-g41c-core.md`. Data: `g41c-core/` (raw data not kept) (scrubbed copy, grep for VM user, host, IP, home: 0 hits; home paths in `launch.log` and `g41c/smoke.log` rewritten to `~`). Scorer: `g41c-score.py` (raw data not kept), output `g41c-score.txt` (raw data not kept) (reuses `rhoid-cpu.py`'s CPU method and `content_stream.row_metrics`; row gate `content-row2/gate.py`).
Binaries: A sha256 `8dc4fa91...`, B `6a004925...` (`build.out`, ARM files). Chain: `smoke rc=0` (stage-2 witness smoke), `s1 rc=6`, `s2 rc=0`, `CHAIN-DONE`.

## Stage 1 (plan g41c): NO VERDICT (rig/launch failure, no row scored, not a FAIL)
`g41c.sh` aborted at its own smoke check after the 2-row smoke, ~12 s into the stage (chain.log `g41c smoke rc=0 check rc=1`, `g41c ABORT-SMOKE`, `s1 rc=6`). Both smoke rows ran fine (rc=0, 882 vs 885 Mbit/s) but were stamped void by the parser:
- `g41c/smoke-check.txt`: `SMOKE38 c1s-400@def BASE: status=VOID-ONDISK ...` / `SMOKE38 c1s-400@def CAND: status=VOID-ONDISK ...` / `SMOKE-FAIL BASE: ['VOID-ONDISK']; CAND: ['VOID-ONDISK']`.
- Cause: `loopdiag_battery.sh` l.824-826 sets `ondisk=1` unless the row binary AND `LD_OUTDIR` are under `/dev/shm`. `g41c.sh` ran the binaries from `~/g41c/binA|binB` and wrote to `~/g41c/g41c` (all btrfs). `loopdiag_run_all.sh` normally installs the binaries into a root-owned tmpfs tree (`$SHM/bin`, `$SHM/bin-base`, 1777) and runs there; calling the battery directly skipped that.
- Second defect, would have hit next (BASE rows only): the BASE smoke row's `problems` = `["wpl_us-numeric-on-BASE","wire-gauges-on-BASE"]`. `place38_parse.base_promoted()` reads `LD_BASE_SHA` (a commit sha; default 4926822 = pre-promotion main) and `g41c.sh` passes only `LD_SHA_BASE` (binary sha). Main 8cbe48df prints the wire gauges, so every BASE row would read WITNESS-FAIL (replaceable, no replacement pass in g41c.sh) and cells would be short: NO VERDICT again. The CAND row had `problems: []`.
- Status: NO VERDICT on stage 1. Per registration section 4 this is a re-run of stage 1, not a pass. It is also not a FAIL: no scored row exists.

## Stage 2 (Realtime H, n = 28/arm, 56 rows, ABBA): all clauses hold
Gate (`gate.py`): rows=56 failing=0, lost mean 1.0 max 5.
- C0/C4, every row both arms: `[DPRICE] lambda=inf` both logs, no `[GIVEUP]`, every `[GIVEUP-L]` `gave_up=0`, floor_rx = floor_late = 0 in the last `[CTLD]`; 0 void rows.
- Executes witness: `[GIVEUP-L] judged >= 1` on the sender (client) log in 56 of 56 rows (A 403-466 per row, B 404-470); server 274-468. The moved `give_up`/`lambda_star`/`FlowDelay::terms` ran.

| clause | B - A | band used | result |
|---|---|---|---|
| C1 ln goodput | +0.0260 (A 61.6, B 63.3 Mbit/s) | 0.0850 (session; registered 0.0401) | SAME |
| C2 ln d_mean | +0.0695 (A 51.0, B 54.9 ms) | 0.1174 (registered; session 0.1158) | SAME |
| sigma | -0.0000 | 0.0003 | inside |

Reported, not scored (session band95): d_p50 +3.7 ms (6.8), d_p95 +11.1 (13.1), d_p99 +12.9 (12.9, at the edge), lost +0.25 (0.59), reorder +951 (2400). Both goodput and delay are up in B, same-sign drift as dpid Auto (load-correlated), u unchanged in spirit; C1 and C2 inside by a wide margin.

C3 CPU (B - A, bound = t * sd_A * sqrt(2/n), P1 = same CPU per packet): client ticks/pkt -1.5 % (inside), process share +1.8 % (inside), busiest-thread share +0.9 % (inside); server ticks/pkt -0.5 % (inside), process share +3.0 % (inside), busiest thread +3.9 % (0.0075 vs bound 0.0161, inside). P1 holds.

## Verdict
Stage 2: SAME (C0, C1, C2, C3, C4 and the executes witness). Stage 1: NO VERDICT. Registration section 4 needs stage 1 PASS, so the guard as a whole is not complete: no merge reading yet.

## Re-run of stage 1 alone needs
A short VM session (about 15-20 min for 98 rows) with: (1) the row binaries installed as root into a tmpfs tree (`sudo mkdir -p /dev/shm/<tree>/{bin,bin-base}`, chmod 1777, copy binA/binB there) and `LD_BIN`, `LD_BIN_BASE` and `LD_OUTDIR` all under `/dev/shm`, results copied out afterwards; (2) `LD_BASE_SHA` exported (any value not starting `4926822`, e.g. 8cbe48df) so BASE rows are not WITNESS-FAIL; (3) the same binaries (A 8dc4fa91..., B 6a004925...), rebuilt from the same trees or kept (they were deleted with ~/g41c: rebuild per `build.sh`, about 10 min, and check the shas); (4) after the 2-row smoke reads PASS, the battery and `score41c` as in `g41c.sh`, with a replacement pass if rows void. A kit change in `kit-g41c-core/g41c.sh` (not done here: registration frozen, coordinator decides).

## Stage 1 re-run (2026-12-29 23:0x-23:19 UTC, VM1): PASS
Launch fixes only (reg-g41c-core.md addendum; launcher `kit-g41c-core/g41cb.sh`): binaries and output under /dev/shm, LD_BASE_SHA = 8cbe48df, replacement pass. Both arms rebuilt fresh from the same tars; shas A 8dc4fa914a1f..., B 6a0049251d6a... as before. Smoke: both rows LIVE (886.3 vs 883.9 Mbit/s), SMOKE-PASS. Battery rc=0 in 13 min.
Data: `g41c-core/stage1b/` (raw data not kept) (score.txt, ld.log, smoke.log, smoke-check.txt, chain.log, build.out; scrubbed, 0 hits).
- ROWS 96/96, all LIVE (0 void, 0 witness-fail, 0 replaced slots), every cell BASE 12 / CAND 12.
- `GATE-41c[rank-minp] PASS (p=0.9676)`, `VERDICT GATE-41c PASS`; min-p (true) 0.168 at c8-100 rtp_floor_p0. Goodput x within -0.22 % .. (see score.txt) with every clause p well above 0.05.
- Resolution notes (reported): c1d-400 lag_E_srv and c8-100 rtp_floor_p1 have BASE q95 above the section 21 tolerance (guard blind below q95 there); unchanged design.
Verdict, whole guard: stage 1 PASS (re-run) + stage 2 SAME: registration section 4 is satisfied for the giveup move (coordinator decides the merge).
