# outage-split: can the one-way-outage stall be split into A (restore -> server's first packet at client) and B (client lag)?

Data only (no build, no VM). Sessions: `evidence\release\quinn-bump-vm2\` (arms M = 0.11.14 sha 3698d1.., B = 0.11.19 sha 0b7140bf; rows SOW2/4/8, 4 passes each) and
`evidence\release\iw10-v4-vm2\` (arm M = 0.11.19 sha 0b7140bf, arm I = iw10-v4 build; rows OW2/4/8, 10/10/4 passes). Scripts (scratch, not kept): `outage_split.py`, `resume.py`, `split.py`.

## 1. Answer: no, not directly. A cannot be measured; only a ~0.3 s proxy exists

What the cell dirs hold, and why none of it times the first server packet at the client:

| source | what it is | resolution | usable for A? |
|---|---|---|---|
| `ow-rx.txt` | tcpdump on the **server's** path-0 ingress (`-Q in`, rps0), c->s only, time + UDP length | per packet | gives the end of the stall, not A |
| `events.txt` | epoch of `s2c0 dark` / `back` (iptables DROP of INPUT on the client's rpc0, so server->client path-0 packets die at the client before the socket) | 1 ms | the restore time |
| `intake-*.log` | `[INTAKE] t=<epoch> n=` per 100 ms | 100 ms | no: this is TUN-side intake of the sender (n is bursty and tracks upload), not network receive; not per path |
| `[DIAG]` `[QCC]` `[HOFF]` | per-side engine state, `t=` is app-relative (no epoch), ~0.25-0.3 s apart. Fields: `dgq0[hand tx]`, `p0:infl rtt wrtt`, QCC `qab` (acked bytes), `qage_us` | 0.25-0.3 s | proxy only (below) |
| `netem.txt` | qdisc Sent pkt/bytes of the 4 netem qdiscs, 1 Hz; netem sits upstream of the client DROP, so it counts packets that were then dropped | 1 s | no |
| `ss.txt`, `ping.txt` | inner TCP / ping, 1 Hz / 5 Hz | | no |
| `counters.txt` | end-of-run totals | | no |
| `[RJ]` `[LIVE]` | rejoin / death events; none in the non-death cells | | no |

There is no client-side receive timestamp of any server packet, and no pcap on the client side or of s->c at all (the only capture is the server's ingress).

Missing instrument (exact): **a client-side per-packet receive log for path 0** after the restore, i.e. `tcpdump -i rpc0 -Q in` in the client netns (it sees the packet before iptables INPUT DROP; set -s 64, same as the server one) from `back - 1 s` to `back + 5 s`, with epoch timestamps and UDP length. Optionally also `-Q out` on rpc0 for the client's own send times. That is one line next to the existing `ow.pcap` line (`intake_rows.sh` ~line 270). It gives A directly (first s->c packet after `back`), the server's first ACK-bearing packet (needs `-s` large enough only if one wants frame parsing; quinn payload is encrypted, so length only), and B = (client's first data send after that) - A from the same file plus the server ingress pcap (B + 20 ms one-way). Alternative inside the engine: log the epoch of the first path-0 datagram received after any gap > 1 s (`[LIVE]`-style line, 1 ms), but the pcap needs no engine change and no binid concern.

## 2. The proxy that exists, and what it says

Proxy for "server packet with an ACK reached the client on path 0": the first client `[QCC] p0: qab` (acked bytes) increase after `back`, bracketed by two consecutive QCC samples. App clock mapped to epoch with the first ISO line of `client.log` (checked: the client's `dgq0` tx goes flat within one sample of `dark`, so the offset is good to about +-0.1 s). Resume = first 100-ms window with >= 10 data-size arrivals at the server after `back` (see section 3 for why not the first packet). B bracket = resume - 20 ms (c->s one-way) - A bracket. Resolution is the 0.25-0.3 s sample spacing, so A and B are each only known to a ~0.3 s bracket (`split.out`, per cell).

Per (arm, row), medians (maxima in brackets), seconds:

| session / arm | row | n | resume | A (mid) | B upper bound |
|---|---|---|---|---|---|
| quinn 0.11.14 | 2 / 4 / 8 | 4 each | 0.99 (1.25) / 0.85 (1.57) / 0.23 (0.62) | 0.78 / 0.59 / 0.43 | 0.24 / 0.36 / 0.00 |
| quinn 0.11.19 | 2 / 4 / 8 | 4 each | 0.21 (0.38) / 0.12 (0.95) / 0.49 (0.81) | 0.14 / 0.05 / 0.41 | 0.18 / 0.11 / 0.14 |
| iw10 M (0.11.19) | 2 / 4 / 8 | 10/10/4 | 0.35 (1.19) / 0.64 (2.63) / 0.79 (1.39) | 0.20 / 0.46 / 1.02 | 0.18 / 0.19 / 0.04 |
| iw10 I (0.11.19 + iw10) | 2 / 4 / 8 | 10/10/4 | 0.43 (1.54) / 1.11 (2.30) / 0.58 (1.09) | 0.23 / 0.81 / 0.71 | 0.17 / 0.31 / 0.00 |

Pooled, share of cells whose B lower bound is <= 0.05 s (B indistinguishable from 0 at this resolution): 0.11.19 quinn 83 %, iw10 M 79 %, iw10 I 71 %, 0.11.14 50 %. B upper bound never exceeds 0.43 s in any cell of any arm.

Reading:
1. **Is B about one RTT on 0.11.19? Consistent, not shown.** Path-0 RTT is 40 ms, so one RTT is below the resolution. What the data supports: on 0.11.19 B <= 0.4 s in every cell and ~0 in 71-83 %, i.e. the client sends data within one sample of the ack-bearing server packet arriving. It cannot tell 40 ms from 300 ms.
2. **Is B large on 0.11.14? Not in this proxy.** 0.11.14 B upper bounds (0.0-0.4 s) are no larger than 0.11.19's. What differs is **A (as defined by the first ACK-bearing packet)**: 0.11.14 median A 0.43-0.78 s vs 0.11.19 0.05-0.41 s in the same rows. That is the expected signature of the quinn-proto defect (section 0 of `outage-stall-quinn.md`): without ACK bundling the server's first packets carry no ACK, so the client's acked-bytes counter and flight do not move until a later server packet. In stall terms that waiting is on the server side of the proxy, so the proxy cannot separate "no ACK in the first packet" from "server has nothing to send"; both land in A. (In `outage-stall-quinn.md`, B is "client withholds its ACK while window-blocked", a client-side lag inside the 0.11.14 stall; this proxy sees it only as late qab rise.)
3. **Is the 0.11.19 variance between sessions all in A? Yes, as far as resolution goes.** Resume minus A is within 0.0-0.4 s in all 0.11.19 cells, while resume itself ranges 0.02-2.63 s. The big values are A: iw10 M OW4 p7 resume 2.63 s with A bracket 2.44-2.74 s; p4-I-OW4 1.94 s with A 1.77-1.97; p9-I-OW4 2.30 with A 1.96-2.16. In these the server's first ACK-bearing packet reached the client 2-2.7 s after the restore (server in PTO backoff / nothing to send), then the client resumed within one sample. OW4's wide spread (0.02 to 2.63) is the phase of the server's PTO ladder at the restore, as `outage-stall-quinn.md` section 5 predicted (up to ~1 s for the first PTO; the 2-2.7 s cases are a deeper rung after a 4 s dark).
4. **Between sessions (same binary 0b7140bf, same rig): not a clear difference once the right metric is used.** On the script's first-packet stall, quinn B OW4 is 4/4 <= 0.13 s while iw10 M OW4 is 2/10 <= 0.13 s (chance of 4/4 at that rate ~0.2^4, which looks significant). With the burst metric quinn B OW4 is 0.95, 0.12, 0.09, 0.13 against iw10 M's 0.07-2.63 spread (median 0.64): 3/4 vs 2/10 <= 0.13 s, n = 4 is too thin to call. The honest statement: the iw10 session's n = 10 shows the real 0.11.19 OW4 distribution is wide (0.02-2.63 s, median ~0.6 s); the quinn session's four OW4 passes drew the low end. Whether a systematic session effect exists (VM load, run order: quinn ran M and B back to back per pass) cannot be settled from n = 4.

## 3. The stall number itself is not a clean "resume" time

`outage.py` (both sessions) takes **stall = first c->s UDP packet >= 1000 B at the server at or after `back`**. A lone client PTO probe or a single queued datagram counts. Examples where the first packet is not the resume:

| cell | stall (script) | real resume (>= 10 data packets in 100 ms) |
|---|---|---|
| quinn p1-auto-SOW4-B | 0.026 | 0.947 |
| iw10 p1-I-OW2 | 0.375 | 1.541 (client `dgq0 tx` jumps in the 1.33 s sample) |
| iw10 p1-I-OW4 | 0.524 | 1.469 |
| iw10 p1-I-OW8 | 0.369 | 1.091 |
| iw10 p4-M-OW4 | 0.621 | 2.161 |
| iw10 p4-I-OW8 | 0.012 | 0.719 |
| iw10 p10-I-OW4 | 0.156 | 1.461 |
| iw10 p8-M-OW2 | 0.252 | 1.189 |

In 19 of 72 cells (quinn 5/24, iw10 14/48) the two differ by more than 0.1 s; the first-packet stall understates the stall in those. Cell-level means with the burst metric (`resume.py`): iw10 M OW2/4/8 0.46/0.94/0.79 s (first-packet 0.32/0.78/0.59), iw10 I 0.54/1.08/0.67, quinn B 0.20/0.32/0.51, quinn M 0.86/0.95/0.28. The 0.11.14 vs 0.11.19 gain at OW2 and OW4 holds under both metrics (0.86 -> 0.20, 0.95 -> 0.32 in the quinn session); at OW8 it does not appear (0.28 vs 0.51; the OW8 dark is long enough that all cells go through the death/rejoin path, `death_lines` 4/4).

## 4. Driver scripts: any difference in how the outage was applied or measured?

None that matters.
- `intake_rows.sh` (`scripts/rig/tools/soak/intake_rows.sh`) is byte-identical in both sessions (the dirs diff clean). Outage: at +30 s after start, `iptables -I INPUT -i rpc0 -j DROP` in the client netns for N s, `ow.pcap` on the server's rps0 from +28 s. Same topology (p0 20 Mbit / 20 ms / 0.5 %, p1 10 Mbit / 40 ms / 1 %), hint auto, rho 1 (no `--window-reliable=false` in either OW row), duration 120 s, same kernel and VM class in `meta.txt`.
- `outage.py`: identical measurement code (stall, last_before, gap, n_after_1s); only the cell-name parsing differs (`p<pass>-<hint>-S<row>-<arm>` vs `p<pass>-<arm>-<row>`).
- `driver.sh`: differs only in arm to binary map and allowed rows; quinn's takes per-cell hint/rho columns, all `auto` / `1` for OW rows.
- Differences that are not scripts: pass count (4 vs 10), run order (quinn: M then B alternately inside each pass; iw10: M and I alternate in 10 passes, a/b/c batches), and binaries. The quinn-B and iw10-M arms are the same binary (sha 0b7140bf), so they are a replicate of one arm; they differ at OW4 as in 2.4 and agree at OW2 (means 0.20 vs 0.46 by burst, 0.20 vs 0.32 by first packet) and are compatible at OW8.

## 5. Recommendation

To answer "A vs B" per cell the next VM session needs the client-side capture in section 1 (zero engine change, same rig line as the server pcap); then A is a direct difference and B = (first client data packet after A) - A. Without it, the only defensible claims are: (i) on 0.11.19 the client sends within ~0.3 s of the ack-bearing server packet arriving, in every cell; (ii) the 0.02-2.63 s spread at OW4 sits in the restore-to-server-packet term; (iii) the script's stall understates the resume in ~26 % of cells (by > 0.1 s). If the stall metric is kept, change `outage.py` to the burst rule (>= 10 data-size arrivals in 100 ms) or report both.
