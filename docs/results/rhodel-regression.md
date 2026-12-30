# rho-seat-delete Realtime delay regression (rt2): diagnosis and bisect plan

2026-12-28, host only (no VM, no build). Data: `evidence\release\rhoid-rt2\run` (48 rows), `evidence\release\rhoid-vm1` (first guard). Analysis scripts:
`evidence\bisect\ana\` (`netem.py`, `qacct.py` + `qacct.txt`, `ts.py`, `cpu.py`, `lat.txt`). Diffs read: `evidence\bisect\del.diff` (0555c6da, src),
`evidence\bisect\gauge.diff` (2e41ae81).

## Verdict

**Code cannot pick the commit, and no mechanism is established.** At rho = 1 both commits change only how much work the hot path does,
never a decision. One runtime difference between the arms is large: on A, the client sender's `serve_gaps` makes one synchronous
`write(2)` per gap entry it judges. That is 0.4 to 2.3 M lines per row (74 to 106 MB of client log). B makes one write per 250 ms tick
(3.4 MB). That is the ranked hypothesis H1: 2e41ae81 carries the delay difference. It explains question 2 by itself, with no thread
interaction. It does not yet explain why the arm with more logging has the *lower* delay. The bisect below decides it. Registered
prediction: B1 (gauge only) reads like B, B2 (deletion only) reads like A. No fix is stated, because none follows from the code alone.

## 1. What can change Realtime behaviour at rho = 1 (question 1)

The A − B Rust diff is exactly 0555c6da + 2e41ae81: `git diff 9022d0b5 eddb9059 -- raptorpath/src` equals `git diff 2e41ae81~1 0555c6da`,
5021 lines each.

**A never ran a rho < 1 arm.** Every A row's client and server logs (passes 1 and 25 checked line by line; dpw.txt for all 24 A rows)
show the following:
- `resolved configuration ... window_reliable: true` on both ends.
- `[SHEDH] evals=0 dial=0 legacy=0` in every line. The receiver hold `shed_recv_hold` was never evaluated. The 152-153 `[SHEDH]` lines
  per log are the sender loop's once-per-second print of an all-zero gauge (`mod.rs`, `gates.diag`), not shed activity.
- `[ACCT-RX]` / `[CTLD]` `floor_rx=0`, no `[SHED-R]` line, no "TUN inject channel full, dropping packet".

The sites from the brief, read on A (9022d0b5):

| site | at rho = 1 on A | B |
|---|---|---|
| `window_reliable` default per hint | `unwrap_or(true)` at every hint (ADR-0090); logs show true | gone |
| `shed_on` / `[SHEDH]` / shed hold | `shed_armed(reliable) = !reliable = false`; `evals=0` | gone; the 1 Hz zero line is gone |
| WindowDelivery full-channel drop | `hold_on_full = recv_window_reliable = true`: holds, never drops | always holds (same) |
| evicting reorder buffer | `new_reliable()`: `drain_expired` and `oldest_deadline` return at once | buffer without the dead `fifo` |
| receiver hold-expiry arm | `if recv_window_reliable { re-advertise; continue }`; `expire_hold!` unreachable | the re-advertise branch, same code |
| placement split, `place_first_send_best` | `if pol.reliable` picks `place_first_send_symbol` | same call, unconditional |
| `gap_clamp!` | `reliable` gives `(gap_start, gap_end)` | identity |
| `emit_batch_on`, `store_sack_release_on`, `recov_mp`, `plain_dyn_cap` | each `= reliable` (no other term) = true | true, folded |
| `source_path_map` prune floor | `ack + 1` | `ack + 1` |

Everything else B removes is per-event work at rho = 1 under `--diag 1`. None of it is a decision:
- the reliable reorder buffer's unused `fifo` push and `trim_fifo` on every arrival;
- the per-message `oldest_deadline()` filter in the receiver;
- the per-source-symbol `tpc` witness (`taper_cadence_moved`, diag only);
- the 1 Hz `[SHEDH]` line.

All of these make B slightly cheaper. The host evidence agrees: the 15 rho = 1 `sim_preset_identity` cells and `sim_rt_identity` are
byte-identical.

2e41ae81 is diag only. It replaces the per-judged-seq `crate::readout!` in `serve_gaps` with an accumulator (`GiveUpCurve::on_judged`)
and one `[GIVEUP-L]` line per diag tick. `readout!` is `std::io::stderr().lock().write_all(..)`: one locked, synchronous `write(2)` per
line (`src/readout.rs`), on the client sender task, inside the gap loop.

## 2. Why the first guard read identical (question 2)

The first guard ran the same row config: D4, 100/50 Mbit, Realtime, `--diag 1`, 600 pps content. Two differences explain it. No
interaction with the reader and writer threads is needed.

1. **A's extra logging grew about 100 times.** Client gap entries judged per row:
   - first guard: 6.6k to 26k, both arms (`rhoid-vm1-giveupL`; A per-seq line counts in `rhoid-logcounts-vm1.txt`);
   - rt2: A 0.40 to 2.30 M, B 0.83 to 2.73 M (`[GIVEUP-L]` line count on A, sum of `judged=` on B; table in §3).

   So in the first guard, A's per-seq write cost was about 15k writes per row and the A − B difference in hot-path writes was
   negligible. In rt2 it is about 1.4 M writes per row. Almost all of these are stale gap entries. In pass 25, 1,402,079 `[GIVEUP-L]`
   lines sit against `mpr stale=1394218`: the cumulative ack had already passed the seq, so the store skip follows and no resend is
   sent (the roadmap's "92 % stale-entry judging").
2. **The first guard's delay metric had no standing queue to move.** Before the drain fix the TUN reader capped the inner TCP at about
   25 Mbit/s on a 150 Mbit/s path pair. Content delay sat at the propagation floor in every row: d_mean 23.40 to 23.67 ms, ln sd 0.0028
   (passes 1-8 in `rhoid-vm1`). Post-drain, the inner TCP runs at about 64 Mbit/s and builds queues, so the delay metric can respond.

## 3. Where B's extra delay sits (question 3)

Block 2 (H = 0), B − A = +27.7 ms d_mean:

| measure (per-arm mean of 12 rows) | A | B | source |
|---|---|---|---|
| content d_mean (ms) | 29.3 | 58.4 | content.txt |
| receiver `[LAT]` A_x p0 / p1 (ms) (queue + sender dwell above the path floor) | 9.1 / 4.8 | 33.8 / 32.6 | `ana/lat.txt` |
| forward netem standing queue p0 / p1 (ms, 1 s snapshots, backlog minus rate×delay) | 6.4 / 2.9 | 17.7 / 6.2 | `ana/qacct.txt` |
| reverse netem queue p1 (ms) | 0.7 | 2.4 | `ana/qacct.txt` |
| symbols placed on p1 (k per row) | 259 | 384 | `[LAT]` p1 n |
| client gap seqs walked (M per row, `mpr seqs=`) | 1.6-6.9 | 14-52 | last client `[DIAG]` |
| client suppressed (M, `supp=`) | 1.0-5.4 | 12-50 | same |
| client resends fired | 4.7-7.8k | 4.5-6.3k | same |
| TUN ring drops (client) | 0 in 9 rows (2, 119, 147 in three) | 143-1117 | summary.tsv `ring_drop` |
| srtt p95 / ping p95 (ms) | 66-90 / 69-91 | 130-207 / 103-215 | summary.tsv |
| inner TCP goodput | lower (B − A ln +0.126, reported) | higher | rhoid-rt2.md |
| process CPU, client / server (ticks over the window) | 12971 / 12958 | 14858 / 18016 | `ana/cpu.py` |

- **The time course is a regime, not a uniform shift.** In 10 s bins (`ana/ts.py`), 11 of 12 B rows have episodes of 56-117 ms that
  last 20-60 s, between stretches at the 23 ms floor. No A bin exceeds 49 ms.
- **Location:** A_x (queue plus sender dwell, measured end to end per symbol) carries +25 to +28 ms on both paths. About +11 ms
  (p0) and +3 ms (p1) of it is visible as forward netem standing queue. The remaining ~+15 ms common to both paths is dwell in the
  client sender, between TUN read and the wire.
- **Concurrent with the dwell:** B's client walks 10 times more gap seqs, mostly suppressed and stale; busy 31-51 % against 21-45 %.
  It also places 50 % more symbols on the slower p1. Its receiver also reorders more (content reorder 18.9k against 7.8k).
- **Not a recovery or loss effect:** resends fired are equal or fewer on B, delivered share is identical and `lost` is +1.0.
- **B is not slower.** It moves more data: higher goodput, fewer zero-goodput seconds (3.0 vs 6.0), more wire rate on every qdisc. The
  delay is load standing in the path FIFOs plus sender dwell. A never enters the high-queue state.
- **Block 1 (H = inf, +4 %)** is the same direction, small:
  - A_x p1 is 5.3-10.0 ms on B against 3.0-7.5 ms on A;
  - gap walks are about 1.2 times higher on B;
  - intake sojourn p95 is lower on B (8.7 ms vs 11.6 ms on A). That fits A's sender loop picking up TUN packets later.

**Not explained:** how A's extra per-entry writes keep A out of the high-queue state. Two readings fit the data, and the data cannot
separate them:
- **(a) Brake.** The writes slow A's gap loop. Its re-judging rate and its wire pacing then stay below the point where the queue and
  stale-report loop runs away.
- **(b) Not the logging at all.** It is a code-layout effect of 0555c6da on the hot loop, or a VM-state confound.

Reading (b) is less likely: rt2 interleaves the arms ABBA, and both commits only remove work. The bisect separates them.

Separate observation, both arms: in block 2 the client sender spends a large and growing share of its loop walking stale gap entries
(B 14-52 M per row). That is a candidate seat for sender dwell independent of this bisect. It is reported here, not acted on
(`direction.md`: no mechanism before its seat is measured).

## 4. Bisect session (VM1, after the current session's CHAIN-DONE)

Registration draft: `reg-rhodel-bisect.md` (not frozen). Scripts: `evidence\bisect\` (`build.sh`, `driver.sh`, `launch.sh`,
`score.py`, `tars.sha`, `A.tar`, `B1.tar`, `B2.tar`).

**Arms.** Built per RUNBOOK §3 from git-archive tars; sha256 is verified at both ends.
- **A** = github main `f8e4e0e2`. Its Rust is 9022d0b5 plus cab03db3, a gauge-only split that still makes one write per entry:
  `[GIVEUP-NS] seq=` for stale entries, `[GIVEUP-L] seq=` for the rest. So the per-entry cost of rt2's A is preserved. This is checked:
  main HEAD still writes per stale entry.
- **B1** = main + 2e41ae81, local branch `bisect-b1-gauge` `66fe1495`.
  - The one conflict, in `serve_gaps`, is resolved to 2e41ae81's side: the tick accumulator. Stale entries land in its `nan=` count,
    exactly as on B.
  - The diag.rs, emit_source.rs and giveup.rs hunks are equal to 2e41ae81's.
  - `docs/fec-arq-model.md` and `tests/sim_delivery_price.rs` are not part of the binary. B1's test tree is not meant to pass.
- **B2** = main + 0555c6da, branch `bisect-b2-deletion` `0109e6d3`. The cherry-pick is clean (one ADR doc conflict, kept main's). The
  src diff is byte-equal to 0555c6da's. It keeps the per-entry writes.
- **Witness (2×2, per row, in `dpw.txt` `ARMWIT=`):**
  - A: per-seq lines > 0, tick lines 0, `[SHEDH]` present;
  - B1: per-seq 0, tick > 0, `[SHEDH]` present;
  - B2: per-seq > 0, tick 0, `[SHEDH]` absent;
  - all arms: `[DPRICE] lambda=inf` once, no `[GIVEUP]`, no `gave_up>0`, `floor_rx=floor_late=0`.
- **Not done:**
  - compile not verified on host (Docker held for the other worker's build). `build.sh` aborts the session before any row on a failed
    build. A `cargo check` of B1/B2 before the freeze would avoid wasting the slot.
  - The two bisect branches are local only; push them before the freeze if the shas must be on github.

**Rig.** Identical to rt2:
- `intake_rows.sh` blob `d5b61034` (unchanged on main), run from A's tree;
- D4 + content 600 pps, 120 s, `--diag 1`, Realtime, H links 100/50 Mbit;
- block 1 `--config order_hold_s = inf`, block 2 none.

**Order and n.**
- Block 2 first (the decisive block), then block 1. Each block runs 36 rows, 12 per arm, as §5 of `reg-rhodel-rt2.md` fixes.
- Within a block the order is a balanced three-arm sequence repeated twice:
  `A B1 B2 B2 B1 A B1 B2 A A B2 B1 B2 A B1 B1 A B2`. Each arm appears 6 times per 18 rows, equally often in each triple position, and
  each arm follows each other arm equally often.
- Six unscored smoke rows come first, with a gate: build ok, ARMWIT ok, block 1 zero_s ≤ 1 and PAWS 0. Any failure aborts before
  scored rows.

**Time.**
- 78 rows at ~178 s (rt2's measured cadence) is 13,900 s, plus three builds.
- The session clock starts when the previous session ends: DEADLINE = 5 h. No row starts within 400 s of it.
- Expected about 4.3 h if a build takes about 10 min. Block 2 runs first, so a slow build only cuts block 1's tail.

**Start.** Copy `evidence\bisect\{build.sh,driver.sh,launch.sh,tars.sha,A.tar,B1.tar,B2.tar}` to `~/bis/` on VM1, check sha256 there, then run
`setsid nohup bash ~/bis/launch.sh >~/bis/launch.out 2>&1 &`. The launcher waits for `CHAIN-DONE` in `~/dp0/chain.log` and checks:
no raptorpath, no `rp-*` netns, no `/tmp/rwm-vm.lock`, no `~/rp.lock`. It holds the lock during the session and removes it at exit.
`~/bis/chain.log` ends in `CHAIN-DONE` in every outcome.

**Resolution.**
- Block 2 ln_d_mean: rt2's own band was 0.163, against an effect of 0.664. If one commit carries the effect, it resolves easily.
- Block 1: sd 0.032, band 0.027, effect 0.041. It resolves only if one commit carries most of it. A split of the effect across both
  commits will not resolve at n = 12. That is stated in the registration, not met by cutting rows.

**Scoring.** `python -I evidence\bisect\score.py <run> tools/soak`. It prints B1−A, B2−A and B1−B2 per clause, with band = max(session,
rt2's own), plus the gauges per arm: A_x p0/p1, gap seqs walked, symbols on p1, zero-goodput seconds. A's block 2 d_mean against
rt2's A (29.2 ms) checks that the VM state matches rt2.

## 5. Fix

None is stated. The code shows no decision change at rho = 1, and the attribution is open. The consequence of each outcome is fixed in
the registration (§5 there).
