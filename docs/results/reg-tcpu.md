# reg-tcpu: is the reader's remaining ring loss under a set rate a scheduling seat or a drain-loop seat? (registration)

Status: FROZEN 2026-12-27 16:09 UTC; no clause changes after.

## 1. Question

`fix-tun-blocking-drain` (B, 0eedeab2) still loses packets at the client TUN ring (500 slots) at 100+50 with a rate set.
In `tdseat.md` the Auto cell lost 115 packets per row against A's 584, and the Bulk cell 364 against 742.
`tun-cpu.md` showed two things:
- the worker pool is not what the reader waits behind;
- 1 Hz schedstat cannot tell one long run-queue wait from many short ones.

The question here: in each drop episode, was `tun-read` runnable but not running for at least the time the ring takes to fill?
- If yes, the seat is scheduling, and form (b) is live: SCHED_FIFO at `sched_get_priority_min`.
- If no, the seat is the drain loop: the reader was running or asleep, not waiting for a CPU, while the ring filled.

## 2. Arms, cells, n

- **One arm, B = `fix-tun-blocking-drain` 0eedeab2**, built fresh on VM2 from a git archive (tar and binary sha256 recorded).
  - A is not run. Main has no `tun-read` thread, so the question does not exist there.
  - The rig is measurement-only: branch `tcpu-rig` 8dd367f3, which is `tdseat-rig` 30bcd511 plus an ftrace sched trace of `tun-read` and a sampler marking missed ms.
- **Cells:** 100+50 (`--p0-rate 100mbit --p1-rate 50mbit`, rig default delays and losses), D4 plus a 600 pps content stream, 120 s rows,
  `--diag 1 --seat 1 --rburst 1 --schedtrace 1`.
  - **Auto H, `--rate-limit 85.7`.**
  - **Bulk H, `--rate-limit 66.9`.**
  - Rate provenance (`reg-tdrain-seat.md` §2): 0.95 x B's unlimited goodput in tdrain-vm1 (90.18 / 70.43 Mbit/s), the 0.2 README rule.
- **n: Auto 36 rows, Bulk 14 rows**, sized from tdseat's B episode counts at these cells (VM1):
  - Auto: 1.2 episodes per row (16 of 21 rows had any), so 30 rows give about 36.
  - Bulk: 3.6 per row, so 12 rows give about 43.
  - Both raised by about a fifth, because stall rows (section 4) leave the primary set (VM2 smoke: 1 of 2 untraced 60 s rows stalled).
  - The aim is at least 30 episodes per cell. If VM2 yields fewer, the count is reported and no rows are added in this session.
- **Order:** Auto then Bulk, about 2.9 h. One session on VM2, under `timeout 17400`, with an on-VM waiter that writes ENDED only after the chain exits.

## 3. Instrument and witnesses

- `sched.txt`: an own ftrace instance (trace_clock mono) with `sched_waking` (filter `pid == tid`) and `sched_switch` (filter `prev_pid == tid || next_pid == tid`), system-wide.
  It is aligned to the ring sampler's CLOCK_REALTIME by the `sched-clk.txt` pairs.
- **Waits:**
  - A wait runs from a `sched_waking` to the next switch-in, or from a switch-out in state R (preempted) to the next switch-in.
  - A sleep runs from a switch-out in state S to the waking.
- `ring-client.txt` gains `cnt=`, the samples per ms. A ms with `cnt` = 0 is missed, not zero traffic. This fixes the caveat in `tun-cpu.md`.
- **Witnesses** (a row failing one is void for the rule and reported):
  - `tun_read_tid` was found.
  - `sched.txt` has events covering the loaded window.
  - Per-CPU `overrun` and `dropped events` are 0 (`sched-trace.log`).
  - Clock drift between the start and end pairs is under 1 ms. The rule's resolution is 1 ms (the sampler's bin).
  - The sampler's median samples/s over the row is at least 1000 (`reg-tdrain-seat.md`).
  - `witness.txt` shows `tun-read` in the client.

## 4. Decision rule (no constant; `tcpu_an.py --cell`)

Per episode (definitions from `release_burst.py` and `reg-tdrain-seat.md`):
- **Loaded window:** iperf's [start + 5 s, start + duration].
- **Episode:** client ring drop ms merged while the gap is under 40 ms (the rig's path-0 RTT). t_e is its first drop ms.
- **Fill time:** fill_ms = txqueuelen / (a6 / 6), where a6 is the arrivals in [t_e − 3, t_e + 2]. txqueuelen is read per row from `drops.txt`.
- **W_e:** the largest single wait of `tun-read` that intersects [t_e − fill_ms, t_e + 1 ms). That is the time the ring took to fill up to the first drop.
- **Class:**
  - **W_e ≥ fill_ms → scheduling seat (b).**
  - **Otherwise → drain-loop seat.**
- **Stall rows:** a row with any iperf 1 s interval of zero goodput in the loaded window. Its episodes are classified and reported as SECONDARY, outside the cell verdict.
  - Reason (smoke, before the freeze): on VM2, Auto H at 85.7 went to zero goodput for about 17 s with the whole VM at 97-99 % CPU (sys about 50 %, irq + softirq about 35 %).
    That happened in both traced smoke rows and in 1 of 2 untraced rows. tdseat's VM1 rows had none.
  - That regime is machine-wide saturation, not this question, and it would decide the class by itself. The split is an observed zero, not a constant.
- **Cell verdict:** the class of the majority of the cell's PRIMARY episodes. The drop-weighted share is reported beside it; a tie is reported as a tie. Fewer than 30 primary episodes is reported as under-powered, with the count.
- **Session verdict:** scheduling at both cells means (b) closes, and the fix form is SCHED_FIFO at `sched_get_priority_min` on `tun-read`. Drain at both means the drain loop is the seat. A split is reported per cell.

Reported beside the rule (they do not decide it):
- per episode: the longest sleep and the on-CPU ms in the same window, and missed sampler ms in the a6 window;
- per row: the wait distribution (p50, p99.9, max), goodput and drops, `chan_full` summed over the full `[INTAKE]` log (an episode in a row with
  `chan_full` > 0 is flagged).

## 5. Smoke (before the freeze, not scored)

- Rig 7f3e6786 (perf): trace OK (tid found, ~1.7 k events/s) but the row stalled at t+15 s. Rig 8dd367f3 (ftrace): trace OK,
  no overruns, clock drift 2.5 µs over the row, row stalled at t+17 s. Untraced controls: 40 s row clean; 60 s rows: one stalled
  t+22..t+38 s, one clean. So the stall is not the instrument's. The sampler runs at about 1100-1250 samples/s (about half of
  the ms carry no sample, now marked by `cnt`).
- VM2 baseline is about 35-45 % CPU busy before any row (a desktop greeter process; not ours, not touched).

## 6. Predictions (before the run)

- **P1:** most waits are tens of µs (tdseat: 29-59 µs mean per run). W_e reaches the 5-6 ms fill time in a minority of episodes, so the drain-loop class holds at both cells.
  - Falsifier: a scheduling majority at a cell.
  - Confidence is low: the 1 Hz data cannot see single waits.
- **P2:** in drain-class episodes the reader is mostly on-CPU or asleep in the window, not waiting. Read-out only.
- **Perturbation:** the trace runs at about 2 k events/s. Drops per row and goodput are reported against tdseat's B rate rows (VM1, a different VM, so loose).
