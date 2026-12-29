# Registration: main vs the TUN-drain-fix head at Realtime 100+50, no rate (VM1, one block)

Frozen 2026-12-29T01:25Z, before any scored row (none exists; the VM is running the lambda sweep). Question and sizing: `main-vs-drain.md`. Kit: `scratchpad\mvd\kit` (sha256 in `kit.sha` there; the same list is copied below).

## 1. Hypothesis and prediction
H1 (registered prediction): current main is slower than the drain-fix head in inner-TCP goodput by 9-10 % (A about 60-61 against T about 67 Mbit/s; ln gp A - T about -0.10). Null: no difference. Provenance of the number: `main-vs-drain.md` (hfx A n = 35 against ladder T n = 8; an estimate to be tested, not a bound).
Content delay (ln d_mean) is reported with the same contrast; no prediction is registered for it (the ladder saw M - T inside its band).

## 2. Arms and cell
- A = github main `9e89f4e776f1e427e684d9d4ce51df8ba54e121a` (git archive, tar sha256 `fcc7e935b138...`).
- T = `0eedeab25af990a6a51b78e891326ac25d19dc77`, head of fix-tun-blocking-drain (tar sha256 `3e9f2ce3a21d...`, identical to the ladder's T tar; ladder T binary was a800967ade2f).
- Cell: Realtime named point, links 100+50 (p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %), row D4 + content 600 pps, 120 s, `--diag 1`, forwarded sender, no `--rate-limit`. Rig = main's `tools/soak` (A's tree) for both arms. Same cell as the ladder's T and M.
- Order: rows i = 1..56, ABBA (i mod 4 in {1, 0} = A, else T), one session, one VM, 28 rows per arm. Row time about 210 s, about 3.3 h.
- n: from `main-vs-drain.md` (resolve 6 Mbit/s at row sd 8, two-sided 5 %, 80 % power: about 28 per arm). 6 Mbit/s is the reading of the 10 % prediction, not a rail.

## 3. Witness (per row, `mvd_witness.py`, written to `witness.txt`)
meta `bin_sha256` = the arm's sha256 of the built binary; hint realtime, diag 1, rate_limit none; `protocol_hint: Realtime` in both logs; `[GATES] RWM_DIAG=1`; client `[DIAG]` present.
- A (main): every `[DPRICE] lambda=inf` (at least one) and every `[ORDER] hold_s=0` (at least one), both logs.
- T: no `[DPRICE]` line; `[ORDER] hold_s=` present.
- Row gate (content-null2 gate, unchanged): `recv_reason=marker`, `recv_margin_s >= 4`, `UdpNoPorts` 0, `content.txt` present.
A row failing the gate or identity is VOID: logged, not re-run, not scored. An identity VOID in rows 1-2 stops the session. One smoke row per arm runs first (unscored, same driver, `SMOKE-OK` needs both rows `rc=0 wit=0`).

## 4. Scoring (`mvd-score.py RUN_DIR RIG_SOAK`)
Welch contrast A - T on witnessed rows: goodput (iperf `end.sum_received.bits_per_second`, Mbit/s), ln gp, ln d_mean (content stream), d_mean ms; 95 % interval with t(0.975) at the Welch df (the repo's `content_stream.T975`). Second view: paired per ABBA quad (rows 4k+1..4k+4). No band, floor or rail is applied here; the verdict is the interval:
- H1 supported: the 95 % interval of ln gp A - T lies below 0 (main slower). Report the point estimate against -0.10.
- Null stands: the interval contains 0 (report its width as the smallest effect this block excluded).
- Main faster: interval above 0.
Nothing else is a verdict of this block (no merge, no rail verdict); per-row values are printed.

## 5. Session and launch (VM1 only; `~/dps` is not touched)
Dir `~/mvd`. Launcher `mvd-launch.sh` waits until `~/dps/s3/chain.log` has `CHAIN-DONE` and was last written at least 3600 s ago (the s3 pack copy grace; or `~/dps/s3` is gone), then two idle readings 30 s apart (no raptorpath, no rp-* netns, no `/tmp/rwm-vm.lock`, no `~/rp.lock`). Then `mvd-chain.sh` under `timeout 17400`: tar sha256 check, fresh src and target per arm, `cargo build --release --locked -p raptorpath --bin raptorpath`, binaries distinct, smoke (2 rows), then the 56-row driver with DEADLINE = start + 17000 s (no row starts after DEADLINE - 400). `CHAIN-DONE` is last in `~/mvd/chain.log` in every outcome. `mvd-wait.sh` is a hard stop only (17700 s), not a trigger.
Expected: sweep s3 ends about 14:25Z, launch about 15:25Z, build and smoke about 25 min, rows end about 19:10-19:30Z.

## 6. Kit sha256
    1d3fa82c278d96641a0877bf35842fbaf20cd8ba67f50b79e2c4ec12cc5ec29b *mvd-build.sh
    60a0fb0f8439147ece1bb5b283628c4fed112a9d9c8f083021ee455a3b3be368 *mvd-chain.sh
    b22a8d5b7ed43b954829e73b389d723acc04e0c8d0e051918c94a209ee0b31bc *mvd-driver.sh
    f76244d9eeda8cdc6c54c49dd33395a841cc6937dc2566f11bb6d4aebbaef533 *mvd-launch.sh
    1ed073e87f8cb2dde6160d1c234495f92bd46adc3b4f356390ba75784967e8aa *mvd-wait.sh
    5c6c70c891f631eeb886f5e41ae6c22e5b399cdca7865f81c8834cf70f8d5fd6 *mvd_witness.py
    a92a886144dd07db4552f2817a0cc91e6fd5f8a3bafed78b1efbf52fa7d62d68 *mvd-score.py
    2035af90892e04f0e86f4c6f75e874db54a00d3d0b6128a913f5772d6a74cfdf *tars.sha
