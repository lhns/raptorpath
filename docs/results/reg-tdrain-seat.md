FROZEN 2026-12-27 01:09 UTC, before any scored row (launch: the 100+50 seat session worker). Smoke (one Auto H rate row per arm, not scored) and smoke_check.py PASS. setup: bins A a13e67b5... B a800967a... built on VM1 from the tdrain tars (no ~/tdrain on VM1), sha256 equal to the registered ones; R.tar 4533c2d7.... Launch note: rows run under sudo, so run dirs are root-owned; the staging step needs sudo chown of the run dirs first (stage.sh itself unchanged).

# Registration (DRAFT, not launched): the seat of the 100+50 ring drops and delay under the TUN-drain fix, with and without a set rate

Status: draft by the diagnosis worker, 2026-12-26. The coordinator freezes it before the first scored row and writes
later notes in a marked addendum. Diagnosis that motivates it: `tdrain-seat.md`.

## 0. What the session answers, and what it changes

- **One change, the same one as `reg-tun-drain.md`:** B = `fix-tun-blocking-drain` 0eedeab2 against A = main fdc8755d,
  **the same two binaries** (sha256 below). Nothing in the engine is new. The rate column is a rig condition applied to
  both arms alike, not a second change.
- **Diag-only, rig-only instrument** (branch `tdseat-rig` 30bcd511 = github main 74dfdcdf + the release-burst rig
  commits 70ee6565 and ba5916b7 cherry-picked unchanged + 30bcd511). `tools/soak` was identical on 377e15ae, main and
  the fix branch, so the cherry-picks apply clean.
  - The ring sampler `ring_sampler.py` runs in both tunnel namespaces. Per ms it logs arrivals at the ring, the reader's
    reads, the drops and the occupancy, from sysfs and netlink only.
  - New in 30bcd511, a per-thread `/proc/<pid>/task/*/schedstat` sampler (`schedth-*.txt`, 1 Hz). It logs on-CPU ns
    and run-queue wait ns, the time a thread was runnable but not running.
  - Also new in 30bcd511: with `--seat 1` and `--content-udp`, the content stream's port (5301) joins the seat trace
    (`RWM_SEAT`, already compiled into both binaries) and the probe-only captures.
  - `--rburst 1` also sets `RWM_RBURST=1`. Neither binary reads it (`git grep RWM_RBURST` gives 0 hits on both trees),
    so it changes nothing.
- **Identity:** the binaries are byte-identical to the scored proof's, checked by the driver before the first row.
  No identity traces are needed.
- **Free perturbation control:** the no-rate cells repeat tdrain-vm1's cells with the same binaries on the same VM
  (section 6).
- Questions (`tdrain-seat.md`):
  - Q1: what drops at the client ring when the reader is a prompt thread?
  - Q2: in which seat does B's extra content delay sit?
  - Q3: with `--rate-limit` set, is the fix a clean win (drops 0, delay unchanged)? Q3 is the scored part.

## 1. Arms and binaries

| arm | tree | binary sha256 (VM1, tdrain-vm section 8) |
|---|---|---|
| A | github main `fdc8755d` (A.tar sha256 `fa2b6396…0b8470b90`) | `a13e67b5e19ede949b4de46c5d16572dc095fd1bc20c0deb32af07e5d67dca4a` |
| B | `fix-tun-blocking-drain` `0eedeab2` (B.tar sha256 `3e9f2ce3…bde55f0dc0f`) | `a800967ade2f8935bd0720580decc663932f67700606721b53cadc55a75d51f2` |

- `setup.sh` reuses `~/tdrain/bin{A,B}` if their sha256 match. Otherwise it rebuilds from the tdrain tars, checked by
  sha256, with `--release --locked` and a fresh target dir. The tdrain builds on VM1 and VM2 gave the same sha256, so a
  rebuild reproduces the binary.
- `driver.sh` refuses to start unless both sha256 match.
- Rig: `R.tar` = `git archive` of `tdseat-rig` 30bcd511, sha256
  `4533c2d7077634d4cffbd712165e5da49545616d5187be1d64d50ac9f9ea4553`.

## 2. Rig, rows, cells, rates, n, sessions

- **Row:** as tdrain-vm (`content-null2.md`): forwarded sender, D4 (one iperf3 download) plus the content stream
  `--content-udp 600` (200 B, paced, one-way), 120 s rows, `--diag 1`. Added: `--seat 1 --rburst 1`.
- **Link:** H only, `--p0-rate 100mbit --p1-rate 50mbit`, 20/40 ms, 0.5/1 % loss.
- **Rates (Q3 cells):** `--rate-limit 85.7` at Auto and `--rate-limit 66.9` at Bulk, total Mbit/s.
  - Provenance: the 0.2 README rule, which the earlier ring work also used (`ring-rl.md`, `reg-ring.md`). R = 0.95 x
    the candidate build's unlimited goodput at that link with that preset.
  - The candidate here is B, measured in tdrain-vm1 at Auto H 90.18 and Bulk H 70.43 Mbit/s
    (`tdrain/bands-vm1-*.txt`, mean_B).
  - ring-rl applied the same rule to its own candidate, cap-ring's ring-4096 build (unlimited 93/97), which gave 88/92.
    On today's fix those values would sit at 0.98x and 1.31x of the tunnel's speed. At Bulk that is above 1.0, which
    the README forbids: the limiter would barely bind (ring-rl's Bulk 92 row was backlogged in 1 of 95 seconds).
  - This deviates from the brief's "the rate the earlier ring work used": same rule, today's value.
  - VM1 only: the rates were measured there, and VM2's Auto H main goodput differs (58 vs 74 Mbit/s,
    `release-burst-seat.md`).
- **Cells, n per arm, ABBA within each cell:**

| session | cell | n per arm | rows | role | why this n |
|---|---|---|---|---|---|
| s1 | Auto H, rate 85.7 | 21 | 42 | Q3 scored, Q1/Q2 read | sized by goodput: null-scaled band 0.0765 x sqrt(9/21) = 0.050 < rail 0.0513 (at n = 20 it equals the rail, a coin flip). Delay band 0.214 x sqrt(9/21) = 0.140 < rail 0.223 (`content-null2.md`) |
| s1 | Auto H, none | 6 | 12 | Q1/Q2 read, not scored | n of the direction.md seat map; drop episodes about 10-15 per row, so 60-90 per arm |
| s2 | Bulk H, rate 66.9 | 12 | 24 | Q3 scored, Q1/Q2 read | as reg-tun-drain for Bulk (no null band). Session band95 there: goodput 0.015, delay 0.021 |
| s2 | Bulk H, none | 6 | 12 | Q1/Q2 read, not scored | as above |

- **Sessions:** VM1, two chained sessions (`chain.sh`), each under an on-VM `timeout 17400`. The driver refuses a row
  after 16 000 s.
  - About 3.3 min per row: tdrain rows took 3.0 min, and the seat captures and samplers add some.
  - s1: 54 rows (passes 1-54), about 3.0 h. s2: 36 rows (passes 55-90), about 2.0 h.
  - Waiter `wait.sh <chain pid>` writes `~/tdseat/ENDED`. Launch with `setsid nohup`. VM idle before launch.
- **Smoke before the freeze** (not scored, `~/tdseat/smoke`): one row per arm at Auto H with rate, then
  `stage.sh smoke`, then `smoke_check.py`, which must print PASS. It asserts:
  - the ring sampler reaches at least 1000 samples/s;
  - `seat.tsv` has complete fwd udp packets (printed beside the content's `n_got`) and complete fwd icmp packets;
  - B has `tun-read` in `schedth-client.txt` with non-zero on-CPU and wait fields;
  - B's rate row shows `backlogged=1`;
  - the thread witness holds.
- **Never shorten rows or cut n** (CLAUDE.md).

## 3. Witnesses (a VOID row is not scored, not re-run; a cell below its n is reported at the n reached, band rescaled)

- **C0, arm witness** (`check_witness.py`, as tdrain): B rows list `tun-read` and `tun-write` in client and server, A
  rows neither. Binary sha256 per row in `ARM`.
- **Row gate** (`content-row2/gate.py`): `recv_reason=marker`, margin at least 4 s, UdpNoPorts 0.
- **Sampler executes** (Q1 read-outs only): `rb.json` has `samples_per_s_client` >= 1000. Provenance: the sampler
  bins per 1 ms, and a ms without a sample carries zero increments (`ring_sampler.py` header). Below that rate the
  per-ms series is not a per-ms measurement. A row failing it is VOID for Q1 only.
- **Seat executes** (Q2 read-outs only): `seat.tsv` has fwd udp (the content stream) and fwd/rev icmp rows with
  complete packets. A row failing it is VOID for Q2 only.
- **Limiter executes** (Q3 cells, B arm): at least one `[ENTR]` line with `backlogged=1` in the row.
  - That flag is the shaper's own: its queue never emptied in that second, so the rate was the limit. `--rate-limit`
    creates the shaper (`entrance.rs` `set_rate_mbit`). ring-rl's rate rows carry it: 9 of 95 seconds at Auto 88, 1 at
    Bulk 92.
  - A B rate row without it is VOID for Q3.
  - The share of backlogged seconds and the cumulative entrance `drop=` are reported. `[ENTR]` uses the engine clock,
    so the share counts all lines; an idle second reads 0.
  - For A the count is reported only: A may run below the rate because its ring loss limits it.

## 4. Q1 and Q2 read-outs (not scored; `q.py`, `release_burst.py` ring-only fields, `seat_map.py`)

**Q1, per row and per drop episode.** Episodes are client ring drops merged within one path-0 RTT, as
`release-burst-seat.md`.
- Ring drops and inner retransmits.
- Episodes and drops per episode.
- `stall_frac_of_nonempty`: the share of ms with packets in the ring and no read.
- `stall_run_max_ms`.
- `reader_p99_rate_per_ms`.
- `ring_peak_if_reader_steady`: the same arrivals against a reader draining every ms at its own p99 rate.
- Arrivals and reads in the 6 ms before an episode, and the largest arrivals in one ms.
- `chan_full` summed over the whole `[INTAKE]` log (tdrain read only the last 100 ms window).
- `tun-read` on-CPU and run-queue wait as a share of a core, over the loaded window and over the seconds with ring
  drops (B only; A's reader is a task on the `rp-w-*` workers).

Decision rule, applied per B row with drops (no constant; `q.py` prints the counts):
- **Burst over the ring:** no stalled ms in the 21 ms before the median episode (`ep_stalled_ms_of_21_p50` = 0;
  stalled means the ring held packets and nothing was read). The reader ran in every one of those ms and the arrivals
  still overflowed the ring.
  - `ring_peak_if_reader_steady` > txqueuelen is reported beside it, not used. Its "p99 rate" is a rate the reader
    reached, which for a prompt reader may track the arrivals rather than its capacity, so it leans towards "burst".
- **Reader not run:** stalled ms > 0 before the median episode. Two cases, split by an absolute bound:
  - **Waits for a CPU:** `tun-read`'s run-queue wait per drop second (ms, from `schedth`) is at least the ring's fill
    time at the episodes' own arrival rate: txqueuelen / (arrivals in the 6 ms before / 6). txqueuelen is read per row
    from `drops.txt`. This avoids comparing drop seconds with quiet ones, which are less loaded anyway.
  - **Not woken:** the wait stays below the fill time. The thread could have run but sat in `poll` while the ring
    filled.
- **Blocked on the channel:** `chan_full` > 0 summed over the row's full `[INTAKE]` log, which uses per-window deltas.
  `tdrain-seat.md` excludes this by arithmetic; this read-out is the check.
- A row's class is reported per row. The cell's answer is the class of the majority of B rows; a split is reported
  as split.
- The same read-outs on A, and at the rate cells, are reported beside B. On A the rule should reproduce
  `release-burst-seat.md`'s "reader not run".

**Q2, per cell and arm.**
- Seat means (ms) of the content stream (fwd udp) and of the ping (fwd and rev icmp).
- B - A per seat: a.ring, b.chan, b.stage, c.pack, c.hand, d.wire per path, e.hold, f.chan, f.write.
- Closure check: B - A of the content's seat transit against B - A of `content.txt` d_mean. A miss beyond the
  session's own d_mean band95 is reported, not explained.
- Also reported: `[ENTR]` `soj_bulk_p50/p99` and `soj_sparse_p50/p99`, the netem backlog (`netem.txt`), `[INTAKE]`
  sojourn, and the server's `[CTLD]` `flow_frontier` share.
- The answer is the seat holding the largest share of B - A in the no-rate cells, and whether any seat moves in the
  rate cells.

## 5. Q3 clauses (scored; B - A per rate cell; arm means; as `reg-tun-drain.md` section 4)

- **Bands:**
  - Auto H: the wider of the null band scaled to n = 21 (`content-null2.md`: ln_gp 0.0765 x sqrt(9/21) = 0.050,
    ln_d_mean 0.214 x sqrt(9/21) = 0.140) and the session's own band95 (`content_stream.py bands`).
  - Bulk H: the session's band95, at least `direction.md`'s Bulk null row (goodput 2.1 %).
- **Rails:** goodput ln 0.95 = -0.0513. Delay d_max(delta): Auto +0.223 (ln), Bulk not breakable.
- **C1, the gauge acts:** every B row's client `rpath0` tx_dropped is below the smallest A row's in the cell. The
  distributions do not overlap, so no threshold is needed.
- **C2, the delay rail (content), reg-tun-drain's wording:** delta ln_d_mean below the cell's rail. Broken: TRADE for
  the owner.
- **C3, the goodput rail (STOP row), reg-tun-drain's wording:** delta ln_gp above ln 0.95 = -0.0513. Broken: STOP,
  TRADE for the owner.
- At the sized n, each band is below its rail at Auto H (0.050 < 0.0513, 0.140 < 0.223), so a zero change resolves
  as "rail held".
- **Verdict:** as reg-tun-drain section 4 (WINS / DOMINATES / SAME / U WINS / TRADE / LOSES, at the preset's delta).
- **Q3 = yes (clean win)** at a cell if C1, C2 and C3 hold and the verdict is SAME, WINS or DOMINATES. At Bulk, U WINS
  also counts as yes: the Bulk delay rail cannot break, so U decides there.
- **Q3 = no** if C1 fails, meaning the ring drops with a rate set too, or if a rail breaks.

## 6. Perturbation control (reported)

- The no-rate cells against tdrain-vm1's rows: same binaries, same VM, no samplers, no seat trace.
- tdrain-vm1 means: Auto H A 73.1 Mbit/s, 43.7 ms, 1709 drops; B 90.2, 104.1, 2442. Bulk H A 45.1, 39.7, 798; B 70.4,
  57.4, 1566.
- Two-sample bands, 6 vs 20 at Auto and 6 vs 12 at Bulk, from tdrain's own sd. Each is the wider of that and
  direction.md's null band (Auto goodput 3.4 %, Bulk 2.1 %):

| cell, arm | ln_gp | ln_d_mean | drops |
|---|---|---|---|
| Auto H A | 0.037 | 0.041 | ±469 |
| Auto H B | 0.034 | 0.095 | ±762 |
| Bulk H A | 0.021 | 0.021 | ±229 |
| Bulk H B | 0.021 | 0.035 | ±716 |

- Outside the band: the instrument perturbs that metric, and Q1/Q2 carry the caveat (`release-burst-seat.md`'s BHns
  check found no perturbation from the sampler).

## 7. Predictions (registered before any row)

- **P1 (Q1, no rate, B).**
  - Drops in every B row, in tdrain's range (Auto 1211-3957, Bulk 885-3586).
  - B's stall share falls below A's in every ABBA pair. Main measured 50 % (Auto H) and 27 % (Bulk H) on VM1.
  - Most B rows classify as burst over the ring (no stalled ms before the median episode). Arithmetic behind it:
    main's steady-reader peak (259 Auto H, 224 Bulk H) scales with the window, x2.1-2.3 here (`tdrain-seat.md`), which
    gives about 540-600 and 470-520 against the 500-slot ring. This assumes the peak scales with cwnd; Bulk is the
    marginal cell.
  - `chan_full` = 0 in every row.
  - `tun-read` on-CPU about 0.10 of a core (tdrain: 0.098 Auto H, 0.085 Bulk H).
  - Falsifier: a B stall share near A's together with a rising run-queue wait would mean CPU competition (the
    scorer's hypothesis).
- **P2 (Q2, no rate).**
  - B - A content d_mean about +61 ms at Auto H and +18 ms at Bulk H, as tdrain.
  - Seats: d.wire carries the largest share, e.hold the second; a.ring + b.chan + b.stage together carry less than
    d.wire.
  - Analogue: the ring-raise seat map (`direction.md`, 100+50 Auto, no rate): wire +83 ms, hold +48 ms, inject
    +12 ms of the +148 ms rise.
- **P3 (Q3, rate).**
  - Auto H: A drops 200-600 per row (anchors ring-rl MR 210, ring-vm1 M 388). B every row below A's minimum (C1
    holds). B - A ln_gp 0 to +0.10 (anchor ring-vm1 g 1.067). B - A ln_d_mean inside ±0.140 (anchor d 1.000).
    Verdict SAME or DOMINATES: **yes**.
  - Bulk H: A drops 400-800. C1 holds. B - A ln_gp +0.10 to +0.30: A about 45; B at about 0.8 x 66.9, the README's
    single-download share at Bulk. B - A ln_d_mean 0 to +0.35, in the entrance (`[ENTR] soj_bulk`; anchor
    ring-vm1 d 1.37). U WINS: **yes**.
  - The limiter witness holds in every B rate row.
- **Falsifier (Q3):** B ring drops overlap A's at a rate cell. Then the ring overflows even with the window the rate
  allows, and the ring's size against the sender's burst is the seat whatever the rate.

## 8. Not tested

- The ring size (500 stays).
- A rate law.
- The window cap.
- The S links: the fix is clean there.
- Realtime: the fix is neutral there.
- A merge verdict for the fix: the scored proof is `reg-tun-drain.md`. This session decides what it waits on.

## 9. Launch and scoring (coordinator)

1. Copy to `~/tdseat/` on VM1: `R.tar`, `setup.sh`, `driver.sh`, `chain.sh`, `wait.sh`, `stage.sh` (all in
   `evidence\tdseat\`). Copy `A.tar` and `B.tar` from `evidence\tdrain\` only if `~/tdrain/bin{A,B}` are gone. `smoke_check.py`
   and `q.py` run on the host.
2. Run `bash ~/tdseat/setup.sh`. It must print SETUP-DONE and both sha256.
3. Smoke: one row per arm, `bash ~/tdseat/driver.sh ~/tdseat/smoke 1 "auto H 85.7 1"` (runs A then B). Then
   `bash ~/tdseat/stage.sh smoke > smoke.tgz`, copy it to the host, and run `smoke_check.py` (must print PASS) and
   `q.py`. Delete `~/tdseat/smoke`. Freeze.
4. Launch: `setsid nohup bash ~/tdseat/chain.sh &`, then `setsid nohup bash ~/tdseat/wait.sh <pid> &`. Poll
   `~/tdseat/ENDED`.
5. `bash ~/tdseat/stage.sh > tdseat.tgz`, copy it to the host, and scrub (grep for the VM user and home must print 0).
6. Score:
   - `gate.py ROOT`, `check_witness.py ROOT`.
   - `content_stream.py bands ROOT --delta 0.5` at Auto, `--delta 0.005` at Bulk.
   - `python -I evidence\tdseat\q.py ROOT`.
   - Clauses of sections 3-5.
7. Leave VM1 idle: no raptorpath, no rp-* netns, no lock. Delete `~/tdseat` after the copy.
