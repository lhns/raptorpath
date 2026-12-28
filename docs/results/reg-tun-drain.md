# Registration (FROZEN 2026-12-26 11:14 UTC, before any scored row): the kernel TUN drained and fed by OS threads (branch `fix-tun-blocking-drain`) against main

Fix branch (CLAUDE.md "Bug fixes are branches, not switches"): one change, always on, no env switch, no off path, no law
term, constant, clamp or dial reading. It restores the intended behaviour "the kernel ring drains whenever it holds a
packet" (`release-burst-seat.md`, roadmap `perf-defect-tun-ring-drops`). Nothing here is launched by the worker; the
coordinator freezes this file before the first scored row and writes later notes in a marked addendum.

## 0. The change and its three bars

- **Change** (commit `36ecf9f9`, one commit on main `fdc8755d`): `raptorpath/src/tun/linux/mod.rs` creates the device
  with a blocking fd (`tun::create`). The reader is an OS thread that waits in `poll` on the TUN fd and a stop eventfd,
  reads, and sends into the same 4096 channel the engine consumes (counters, `now_us` stamp, `[INTAKE]` unchanged); the
  writer is an OS thread doing blocking writes from the inject channel. Dropping the `TunDevice` wakes both; they exit and
  the fd closes. `tun/mod.rs` carries the stop hook. The Windows backend is untouched.
- **Bar 1, a test that fails without it** (host, needs CAP_NET_ADMIN; CI job `tun`, run under sudo with
  `RP_REQUIRE_TUN=1`): `tun::linux::tests::reader_drains_the_kernel_queue_while_every_worker_is_blocked` and
  `writer_feeds_the_kernel_while_every_worker_is_blocked`. Every runtime worker is blocked; a flood in bursts of half
  the kernel queue (txqueuelen read from sysfs, four queues in total) must reach the channel with `tx_dropped`
  unchanged, and 100 packets handed to the device must reach a local UDP socket. On main (same tests applied) both fail
  (0 of 2000 and 0 of 100 delivered); on the branch both pass, and the interface disappears after the device is dropped
  (thread shutdown).
- **Bar 2, its gauge firing on the VM rows:** the client `rpath0` TX drops per row (`counters.txt`, the ring's own
  counter, the node's gauge) fall from the hundreds or thousands of main to about 0 (section 4, C1).
- **Bar 3, no regression against main:** the delay and goodput rails per cell (section 4), with Realtime H = 0 as the
  control where main's drops are already about 0.
- **No engine merge on a Bulk-only guard:** the cells run Auto, Realtime and Bulk, at S and H, and the rows carry the
  repair path (every off-Bulk cell sends repair slots, 0.5-1 % loss), so the writer (decoded and repaired packets) is
  exercised too.

## 1. Arms

- **A** = github main at launch, `fdc8755d`.
- **B** = github branch `fix-tun-blocking-drain` at launch, head `0eedeab2` (CI green, run 51932995867) = main + the change `36ecf9f9` + `0eedeab2` (test-only: the skip notice goes through `println`; no engine code). No wire change; one
  binary per arm per VM, both ends of a row from the same binary.
- **Build:** each arm on each VM from a `git archive` tree, `--release --locked`, fresh target dir (RUNBOOK section 3);
  sha256 of both recorded in section 8 (B's differs from A's: `binid: expected-change` is on the commit).
- **Arm witness, every row (VOID otherwise; a VOID row is not scored and not re-run; a cell with fewer than its
  registered n of valid rows per arm is reported at the n it reached, band rescaled, and goes to the coordinator):** the
  driver records, 30 s after the iperf client appears (the loaded window), the thread names of the client and server
  `raptorpath` process (`/proc/<pid>/task/*/comm`, file `witness.txt`; gate `check_witness.py`). Per row it also extracts
  the `rpath0` link statistics of both tunnel namespaces after the load (`drops.txt`, from `counters.txt`). B: both contain `tun-read` and `tun-write`. A: neither does. `ARM` records the letter and
  the binary sha256 (hash only).
- **Row gate** (`content-row2/gate.py`, as `content-null2.md`): `recv_reason=marker`, stop margin at least 4 s, UdpNoPorts 0,
  `content.txt` present. A failing row is VOID.

## 2. Rig and rows

- **Rig:** `tools/soak/intake_rows.sh` from the branch tree (the branch does not touch `tools/soak`), the forwarded
  topology (forwarded sender, per the standing rule), row **D4** (one inner TCP download, iperf3) plus the content
  stream `--content-udp 600` (200 B, paced, one-way, 110 s), 120 s rows, `--diag 1`, no rate limit. This is the row of the
  content-row null bands (`content-null2.md`) and of `release-burst-seat.md`, whose D4 and content rows agree within
  row spread, so one row type carries both the goodput (inner TCP, the STOP row) and the content delay.
- **Links:** S = `--p0-rate 20mbit --p1-rate 10mbit`, H = `--p0-rate 100mbit --p1-rate 50mbit`; delays 20 / 40 ms
  one-way and loss 0.5 / 1 % (the soak links).
- **Cells and n** (a pass is an ABBA quad, so arms alternate; n per arm from `content-null2.md` where it has a band):

| cell | hint | VM | n per arm | rows | why this n |
|---|---|---|---|---|---|
| Realtime S | Realtime (H = 0) | VM2 | 24 | 48 | null: 23 per arm resolves the delay rail (0.081 < 0.121) |
| Realtime H | Realtime (H = 0) | VM2 | 28 | 56 | null: at least 27 per arm (0.1295 at 23 does not resolve 0.121) |
| Auto S | Auto | VM1 | 9 | 18 | null: delay rail 3-9; goodput 0.013 |
| Auto H | Auto | VM1 | 20 | 40 | null: delay 9, goodput rail about 20 (0.0765 at 9) |
| Bulk S | Bulk | VM1 | 12 | 24 | no content-row band exists for Bulk; 12 per arm, the n that `release-burst-seat.md` read per cell and row type (11-13) |
| Bulk H | Bulk | VM1 | 12 | 24 | same |

- **Coordinator change before the freeze (2026-12-26): cells rebalanced so both VMs finish in similar time.** The draft put
  Realtime and Auto on VM2 (about 6.5 h of rows) and Bulk on VM1 (2.7 h); now VM2 runs Realtime S then Realtime H (104
  rows), VM1 runs Auto S, Auto H, Bulk S, Bulk H (106 rows). Each cell's two arms stay on one VM, so every contrast is
  within one VM. The Auto bands of `content-null2.md` were measured on VM2 and are used here at VM1: the "session's own
  band95 if wider" rule (section 4) covers the different VM, and the Auto cells are read at the wider of the two. Bulk has
  no band on either VM; its clauses use the session's own band95 and the Bulk row of `direction.md` (goodput 2.1 %, ping
  3.7 %, 6-vs-6 across sessions) as the floor. Realtime bands were measured on VM2 and stay there.
- **Never shorten rows or cut n** (CLAUDE.md): 4 s rows cannot show the collapse and n = 3 misreported a loss that n = 6
  did not reproduce.
- **Sessions** (each at most 5 h, on-VM `timeout 17400`, driver refuses a row after 16 000 s; about 205 s a row), chained
  on each VM, the two VMs in parallel: VM2 s1 = Realtime S (48 rows, 2.7 h), s2 = Realtime H (56 rows, 3.2 h); VM1 s1 =
  Auto S then Auto H (58 rows, 3.3 h), s2 = Bulk S then Bulk H (48 rows, 2.7 h). Each cell runs its rows in ABBA order
  (row i of a cell: i mod 4 in {1, 0} = A, else B). Driver `~/tdrain/driver3.sh`, chain `chain1.sh` / `chain2.sh`; the on-VM
  waiter writes `~/tdrain/ENDED` only after the chain process has exited; launch with `setsid nohup`; clean =
  `CHAIN-DONE`, every `rc=0`, `DRIVER-DONE`. VM idle before launch (no raptorpath, no rp-* netns, no lock).
  Copy and scrub as `content-row.md` U3 (content.txt, content-recv.log, content-sent.txt, counters.txt, iperf.json, ARM,
  retrans.txt, the thread-name witness, the last `[INTAKE]` and `[CTLD]` of each log); grep for the VM user and home
  must print 0.

## 3. What is read per row

`counters.txt`: client `rpath0` tx_dropped (**the gauge**), server tx_dropped, `[INTAKE]` `chan_full` and `full`
(the reader's blocking-send count); iperf goodput (`ln_gp`); the content stream's `ln_d_mean`, sigma, lost, reorder;
`retrans.txt` (inner RetransSegs; main's inner retransmits equal its ring drops, `tput-diagnosis.md`).

## 4. Clauses (B - A, per cell; arm means over the cell's passes)

Band(n) = the null band scaled, band(n) = band(n_null) * sqrt(n_null / n) (`content-null2.md`), or the session's own
band95 (`content_stream.py bands`) if that is wider. Provenance caveat: the null bands are main `61052dca`; arm A here is
later. The wider-of rule covers a changed spread. Rails (`brief-common.md`): goodput 0.95x (ln = -0.0513); delay
d_max(delta) = 1.25 * 0.95^(1/0.5 - 1/delta): Realtime 1.129x (ln +0.121), Auto 1.25x (ln +0.223), Bulk about 3.2e4x
(not breakable).

| cell | n | ln_gp band | ln_d_mean band | delay rail (ln) | u0 band |
|---|---|---|---|---|---|
| Realtime S | 24 | 0.0121 | 0.0793 | +0.121 | not used (4.05) |
| Realtime H | 28 | 0.0401 | 0.1174 | +0.121 | not used (6.5) |
| Auto S | 9 | 0.0131 | 0.103 | +0.223 | 0.055 |
| Auto H | 20 | 0.0515 (0.0765 at 9) | 0.143 (0.214 at 9) | +0.223 | 0.110 (0.164 at 9) |
| Bulk S / H | 12 | session band95 | session band95 | unbreakable | session band95 |

- **C0, arm witness** (section 1). Failure: that row is VOID.
- **C1, the gauge acts (absolute, every cell where A drops):** every B row's client `rpath0` tx_dropped is below the
  smallest A row's in the same cell (the two distributions do not overlap; no threshold is needed). B's cell mean is also
  reported as a fraction of A's. Failure at any such cell means the reader's stall was not the (only) seat there: stop,
  back to the coordinator. Cells where A is already about 0 (Realtime H = 0: 150 and 6 per row on main) have no C1;
  they are the no-regression control.
- **C2, the delay rail (content):** delta ln_d_mean below the cell's rail. Broken: TRADE for the owner, not a failure of
  the fix: removing the drops removes the inner flow's loss signal, as the ring raise did (`tput-diagnosis.md`: Auto
  H at ring 4096 kept goodput 84.4 -> 83.7 and took ping 85 -> 298 ms; Bulk H 45.5 -> 83.0 Mbit/s, ping 79 -> 280 ms).
- **C3, the goodput rail (STOP row):** delta ln_gp above ln 0.95 = -0.0513. Broken: STOP, TRADE for the owner.
- **Verdict per cell** (rails held), delta U = delta ln_gp - delta * delta ln_d_mean at the preset's delta (Realtime 50,
  Auto 0.5, Bulk 0.005); at Realtime goodput and delay are scored separately, as `direction.md` says U there resolves
  only effects of several units:
  - **WINS / DOMINATES** per `reg-order-hold.md` section 4 (delay down beyond its band with goodput inside its band, or
    both beyond);
  - **SAME** if both |delta| are inside their bands;
  - **U WINS** at Auto and Bulk if delta U exceeds its band with both rails held;
  - a rail broken, or a metric worse than its band inside its rail: **TRADE / LOSES**, no merge without the owner.
  The change merges on SAME, WINS or DOMINATES at every cell with C0 and C1 holding on every row.
- **Reported, not scored:** sigma (resolves a loss change above about 0.05 %), lost, d_p50, late counts, d_p95/p99/max,
  `retrans.txt`, `chan_full`, the thread witness.

## 5. Predictions (registered; arithmetic from `release-burst-seat.md` and `tput-diagnosis.md`)

Inputs: the per-cell main rows of `release-burst/cells.txt` (whole-row `counters.txt` ring drops, goodput, VM1 / VM2);
"ring peak if reader steady" 90-403 packets in every cell (below 500); the ring-raise rows of `tput-diagnosis.md` as the
analogue for what an absent loss signal does.

- **P1, the gauge (C1).** Client ring drops per row, main to B:

  | cell | main (VM1 / VM2) | B |
  |---|---|---|
  | Auto S | 78 / 166 | 0 to 10 |
  | Auto H | 1889 / 1695 | 0 to 50 |
  | Bulk S | 1230 / 1244 | 0 to 10 |
  | Bulk H | 617 / 761 | 0 to 50 (the paced Bulk arm peaked at 403 against a steady reader, closest to 500) |
  | Realtime H | 150 / 6 | 0 to 10 |

  The reader takes a packet when the kernel queues it, at its measured 72-339 packets/ms. The offered run is about 30
  packets/ms for tens of ms. The ring stays well below 500, so drops go to about 0. A B drop count above 50 at Bulk H
  or any cell above 10 elsewhere would say a second seat holds (for example the writer or the 4096 channel full:
  `chan_full` > 0).
- **P2, goodput.** The ring was the drop-tail inner flows' main loss signal, so the sawtooth stops tracking it:
  - Auto H: 58-74 -> 80-90 Mbit/s (ring-raise rows 83.7-88.1 on an earlier main that already ran at 84; ceiling about 112-118 where quinn's window binds): delta ln_gp +0.10 to +0.35.
  - Bulk H: 40-45 -> 70-85 (ring-raise 83.0 / 83.3): delta ln_gp +0.45 to +0.65, exceeding the band by an order of magnitude.
  - Auto S and Bulk S: 19.6-21.8 -> 20-22 (the 30 Mbit/s links are not the cap; ring-raise 21.7 / 20.9 at 20+10): delta ln_gp 0 to +0.08.
  - Realtime S, Realtime H: unchanged (main drops about 0): delta ln_gp inside the band (|delta| below 0.012 and 0.040).
- **P3, delay (the risk, registered so it cannot be explained afterwards).**
  - Auto H and Bulk H: the drops stop and the inner window grows into the tunnel's own queues (wire queue, in-order
    hold). The ring-raise analogue gave ping x3 (85 -> 274-298 ms). Predicted delta ln_d_mean +0.2 to +1.1 at Auto H and
    Bulk H, which breaks the Auto rail (+0.223) at the upper part of that range: the TRADE the owner decides, with the
    Bulk rail intact. If it lands at the lower end (below +0.223) Auto H holds.
  - Auto S and Bulk S: the ring-raise analogue lowered ping (314 -> 241 ms): delta ln_d_mean -0.3 to +0.1.
  - Realtime S and H: unchanged inside the band (drops about 0 on main); a B shift beyond the band means the reader's
    stall mattered there without drops, and is reported as a second finding.
- **P4, `chan_full`.** B `[INTAKE] chan_full` stays 0 (main 0 in every row); a non-zero value means the engine's
  consumer, not the kernel ring, is now the seat.
- **P5, sigma and lost.** Unchanged inside their bands at every cell (the change moves no data and drops none).
- **P6, the writer.** No registered delta of its own (it never dropped in the rows: it stalled 50-260 ms); it must not
  regress anything above (C0-C3), and `retrans.txt` B is no higher than A's at Realtime.

## 6. What is not tested here

- The ring size (500 stays, recorded as non-binding debt), a rate limit, the window cap and the 1200 B symbol: none
  changes here, and none is scored against this change.
- A per-seat decomposition of the delay that P3 predicts to rise (the seat map is `direction.md`'s step 4/5, next).
- Non-Linux backends (Windows is untouched).

## 7. Host evidence before launch

- **Test, Docker (rust:1-slim-bookworm, `--cap-add NET_ADMIN --device /dev/net/tun`, fresh volume per job):** B passes
  both tests; the same test code on main fails both ("packets did not reach the channel: 0 of 2000", "the writer did
  not feed the kernel: 0 of 100"; the main run's drop assertion passed only because the sender waits for each burst, so
  main fails on delivery, not on the drop counter).
- **Identity:** the 27 `sim_preset_identity` traces and the `sim_rt_identity` logs byte-identical to main (the sim runs on
  the memory TUN and never reaches `tun/linux`); the CI sim job and lib, `rho_deny_list`, `hint_deny_list`, `alloc_per_symbol`
  green. See the report that came with this draft for the run ids.
- **Cost:** one extra `poll` syscall per packet read (the fd stays blocking so a thread can sleep in `read` semantics
  without a timeout). Not measured on the host; the VM rows' CPU (`stat.txt`) are read beside the verdict.

## 8. Binaries (filled at launch)

Trees: `git archive` of github main `fdc8755de726ef16f329d7989c7e5da7583f0582` (A.tar sha256 `fa2b6396da0248a9632938f4bb0e625314e3e3929829ecb34c0586f770847b90`)
and of `fix-tun-blocking-drain` `0eedeab25af990a6a51b78e891326ac25d19dc77` (B.tar sha256 `3e9f2ce3a21df1cd7b69f0d67293358e24971136b009b3b23ca3cbde55f0dc0f`), both
checked equal on the host and on each VM. Built on each VM `cargo build --release --locked -p raptorpath --bin raptorpath`, fresh target dir per arm (about 10 min each). The rig
(`tools/soak`) is the B tree's (identical in A; the branch does not touch it).

| VM | arm | commit | sha256 |
|---|---|---|---|
| VM2 | A | `fdc8755d` (main) | `a13e67b5e19ede949b4de46c5d16572dc095fd1bc20c0deb32af07e5d67dca4a` |
| VM2 | B | `0eedeab2` (`fix-tun-blocking-drain`) | `a800967ade2f8935bd0720580decc663932f67700606721b53cadc55a75d51f2` |
| VM1 | A | `fdc8755d` (main) | `a13e67b5e19ede949b4de46c5d16572dc095fd1bc20c0deb32af07e5d67dca4a` |
| VM1 | B | `0eedeab2` (`fix-tun-blocking-drain`) | `a800967ade2f8935bd0720580decc663932f67700606721b53cadc55a75d51f2` |

Smoke rows (not scored, `~/tdrain/smoke` on each VM, one row per arm): see the addendum below.

## Addendum (written at the freeze, before any scored row)

Smoke rows, one per VM per arm (`~/tdrain/smoke`, 120 s D4 + content stream, not scored): gate `gate.py` rows=2 failing=0 on both VMs; arm witness
(`check_witness.py`) void=0: B client and server list `tun-read` and `tun-write`, A neither; `drops.txt` readable (VM1 Auto S client `rpath0` TX dropped: A 351, B 0; VM2
Realtime S: 0 in both arms); content `recv_reason=marker`, margin 5.1 s. Row wall about 3.0 min (VM1) to 3.4 min (VM2).
Launch: `~/tdrain/chain1.sh` (VM1) and `~/tdrain/chain2.sh` (VM2) under `setsid nohup`, waiters `wait.sh <chain pid>` writing `~/tdrain/ENDED`. Both VMs idle before launch.
Score with the commands in the launch report: `gate.py`, `check_witness.py`, `content_stream.py bands`, then the clauses of section 4.
