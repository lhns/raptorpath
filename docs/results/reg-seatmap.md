# Seat-map session (docs/direction.md step 4), VM1

A map, not a score. It outputs where the probe's extra milliseconds sit, in both directions, for main and for the ring
raise. No merge verdict, no U, no rails. Written before the first row; later notes go in a marked addendum.

## 1. Arms

- **M** = github main `cfcc9510` (has the seat instrument: RWM_DIAG + RWM_SEAT, `intake_rows.sh --seat 1`,
  `tools/soak/seat_map.py`). TUN ring = Linux default 500.
- **B** = github branch `ring-seat` `5870f058` = main + the kernel ring raise (`tun-ring-stage-bound`:
  `tx_queue_len` = `entrance::LIMIT_PKTS` 4096 at TUN creation). Nothing else.
- Both built on VM1 from `git archive` trees, `--release --locked`, fresh target dirs; shas in section 7.
- Arm witness per cell, as in `reg-ring.md`: `rpath0` qlen on both ends, every row (M 500 / 500, B 4096 / 4096), else VOID
  and the driver stops. No `--tun-txqlen`, no `RWM_*` env of mine (the rig sets RWM_DIAG and RWM_SEAT through `--diag 1
  --seat 1`).

## 2. Rows

Links: **H** = p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %; **S** = 20 + 10 Mbit/s, same delays and losses.
Every cell runs **D4 and D4P** (D4P = D4 plus the UDP and TCP echo probes, 20 Hz, 64 B), `--diag 1 --seat 1`, 75 s,
forwarded-sender rig (the rig of `reg-ring.md`).

| row | link | hint | `--rate-limit` |
|---|---|---|---|
| R1 | H | realtime | 70.6 Mbit/s (reg-ring.md's value) |
| R2 | H | auto | none |
| R3 | S | realtime | none |

n = 6 passes, ABBA: in pass p the rows are rotated to start at row p mod 3, and per row M and B run back to back, M
first on odd passes, B first on even. 36 loaded cells.

**Unloaded control**, one per arm (D4P-style probes and ping only; the iperf client is replaced by a sleep of the row
length; H link, realtime, no rate): row `UP` of `intake_rows_ctl.sh` (a copy of main's rig with that one row added; diff
= 4 lines, kept next to the session). Run at the start of session sm1 and again at the end of sm2 (4 control cells, 2 per
arm). Expected: **ring seat (a.ring) about 0, wire seat (d.wire) about the netem delay (20 ms p0, 40 ms p1; the probe takes
the lower-RTT path or both)**. If the control does not read so on the real stack, the instrument is wrong: STOP and report.

## 3. Sessions

- `smoke` (4 cells, unscored, deleted): unloaded control M and B; H realtime with rate M and B. Checks: `[SEAT]` lines,
  the four captures, `seat_map.py` closes (residual small), the echo probes fall inside the loaded window.
- `sm1` = controls (M, B) + passes 1-3 (20 cells, about 1.5 h). `sm2` = passes 4-6 + controls (B, M) (20 cells). Chained on
  the VM (sm2 starts after ENDED-sm1 and only if sm1 logged DONE). Each on-VM `timeout` 17400 s.

## 4. What is read (per row and arm, over the 6 passes)

From `seat_map.py` on each D4P row's own logs, loaded window (iperf `t0+8 .. t1-2`), complete packets only:

- Per direction (fwd = client to server, rev = server to client) and per probe kind (ping = icmp; the UDP and TCP echo
  probes, `SEAT_KIND=udp|tcp`): n, **mean and p95 of every seat** (a.fwd, a.ring, b.chan, b.stage, c.pack, c.hand, d.wire
  per path, e.hold, f.chan, f.write, g.out) and of the transit. The seat means telescope to the mean transit.
- **B minus M per seat** (mean and p95; mean over the 6 passes, with the 6 per-pass values beside it).
- **Residual** (probe RTT - fwd transit - turnaround - rev transit): mean and p95. A residual not small (more than a
  fraction of a ms for ICMP) means the map does not close there; the echo probes' residual carries the Python client's
  own timing and is read as such (Docker row: p50 0.6 ms, p95 9 ms).
- Fates: complete / `ring_drop` / `stage_drop` / `lost` / `recovered` / `partial` counts per direction.
- Context columns from the D4 rows (cell2.py): goodput, ping p50/p95, ring drops, `[ENTR]`/stage gauges. Printed, not
  scored.
- The question each row answers: which seat holds the ping's and the echo probes' extra ms against the unloaded control,
  and which seat moves between M and B.

Null bands (docs/direction.md, main against itself, 5th-95th percentile, for context on a B - M difference): goodput
+-3.4 % (Realtime, Auto), ping p50 +-7 %, probe p50 +-4.2 %; rows with a standing queue reach +-12-18 % on ping and +-10 % on
goodput for single rows. A seat difference is read against its own spread over the 6 passes, not against these bands
alone. n = 6 per arm per row.

## 5. Not read

No U, no rail, no WINS/SAME/TRADE, no merge class. The map names the seat; whether a fix is warranted is step 5.

## 6. Scoring commands (after both sessions)

On the host, after copying and scrubbing `~/seatmap/runs/{sm1,sm2}` (RUNBOOK section 5) into `<dir>/sm1`, `<dir>/sm2`:

    export SEAT_MAP_DIR=<scripts dir>      # seatmap/scripts: seat_map.py, cell.py, cell2.py
    for k in icmp udp tcp; do for s in sm1 sm2; do SEAT_KIND=$k python3 cell2.py <dir>/$s > cells-$s-$k.tsv; done; done
    python3 seat_map.py <dir>/sm1/<cell>/D4P        # per-row table (writes seat.tsv)

Controls are not in cell2's row list: `python3 seat_map.py <dir>/sm1/ctla-H-N-realtime-M/UP --tsv` (no iperf.json, so it
reads the whole row).

## 7. Shas

- M (cfcc9510) binary sha256 bc425ad9e987f5b4f29b2762cb86862bf4c78bfc799262ae5bc95aaf351f2d23
- B (5870f058) binary sha256 6e7cbe344d8f3bc3ea06cff248ccb1d7fd6b05667908aa23ac387e2927fb5de7
- source tars (git archive): seat-M.tar 95ca2ed0..., seat-B.tar 7e4c45e2... (sha256 prefixes)

## 8. Smoke addendum (unscored, 2026-12-24)

Controls and one loaded H realtime cell per arm closed: seat means telescope to the transit, probe RTT residual 0.04-0.06 ms
(ICMP), 0.2-0.3 ms (echo probes). Unloaded: a.ring 0.06-0.24 ms, d.wire 20.5 ms p50 on path 0 (netem 20 ms). Rig timing:
the echo probes start 16-24 s before iperf and end at about load second 41-49, so only about half of their samples
(UDP 657/1300, TCP 815/1300) lie in the loaded window (load seconds 8-73) and they cover its early part; ping covers it all.
Read the echo probes as the first ~33 s of load. Not changed (rig matter).
