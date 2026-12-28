# Seat map, VM1, sessions sm1 + sm2 (docs/direction.md step 4 -> 5)

A map, not a score (reg-seatmap.md section 5): no U, no rails, no merge class. M = main cfcc9510 (TUN ring 500),
B = ring-seat 5870f058 (TUN ring 4096). n = 6 passes per arm per row. Witness read: all 72 loaded rows `OK` (cell2),
qlen 500/500 on every M row and 4096/4096 on every B row (D4, D4P, UP); `bin_sha256` in meta.txt is bc425ad9... on all 38
M rows and 6e7cbe34... on all 38 B rows, as in reg-seatmap.md section 7.

## Sources

- Runs: `evidence\release\seatmap-vm1\sm1`, `sm2` (copied from VM1 by tar; 2710 files on both sides; plus the 80 `seat.tsv` /
  `seat-pkts.tsv` that seat_map.py wrote locally).
- Scoring: `evidence\release\seatmap-score\` (`cells-sm{1,2}-{icmp,udp,tcp}.tsv` from cell2.py with `SEAT_MAP_DIR` /
  `SEAT_KIND`; `rep-*.txt` = seat_map.py per D4P row and per control; `map-{icmp,udp,tcp}.md` = the aggregated map
  (`agg_map.py`); `contrib-icmp.txt` = seat shares of the rise (`contrib.py`); `hold-split-icmp.txt` = e.hold by the
  probe's own path (`hold_split.py`)). seat_map.py there is byte-identical to main's `tools/soak/seat_map.py`.
- Scrub: Python byte scan of every copied file for the VM user, host, IP prefix, home paths and owner names: 0 hits
  (also the VM hostname: 0). the VM home path in the 40 driver `*.out` files was rewritten to `~/`, and the
  host path in the `rep-*.txt` headers to `<seatmap-vm1>/`. Git-for-Windows `grep -ai` flags 4 pcaps of
  `sm2/p6-H-N-auto-M`; the matched line (byte 121073 of `cap-c-cvt.pcap`) holds no such string: case-sensitive grep,
  `tr A-Z a-z | grep -c` and the Python scan all give 0, so it is a case-folding false positive of grep on binary bytes.

## Closure and controls

- The instrument closes on every row: seat means telescope to the mean transit (residual < 1e-13 ms); ICMP probe RTT
  residual 0.03-0.05 ms mean, p95 0.08-0.49 ms (all rows, both arms); echo probes 0.19-0.38 ms mean (the Python
  client's timing, as registered). Per-row residuals: the RTT-closure table of each row in the appendix.
- Unloaded controls (UP row, H link, Realtime, 2 per arm) read as the registration expects: a.ring 0.06-0.14 ms,
  d.wire[p0] p50 20.47 ms (netem 20 ms), d.wire[p1] p50 40.6 ms; probe RTT 49.7-50.5 ms, M and B the same. c.pack
  2.2 ms. The control d.wire mean (21.8) carries a p1 tail (n = 12-23 per row, p95 up to 142 ms), so p1 is read by p50.
- There is no Auto control: the Auto row's "rise" is taken against the Realtime control, which carries the 1 ms
  Realtime pack hold (c.pack 2.2 ms per direction) that Auto does not have. c.pack is therefore excluded from the
  Auto row's shares below; with it, that row's rise is understated by about 4.4 ms.
- Echo probes cover only the first ~33 s of the loaded window (smoke addendum); ping covers it all. They agree with
  ping on every seat named below to within a few tenths of a ms (map-udp.md, map-tcp.md).

## The map: where the probe's extra ms sit (ICMP, mean ms, fwd + rev summed; fwd = client -> server = the iperf direction)

Rise = loaded D4P row minus the same arm's unloaded control (fwd + rev transit). Shares are of that rise.
\* Auto: rise without the c.pack term (no Auto control; probe RTT - control is +33.4 / +181.8).

| row | arm | probe RTT | rise | d.wire | e.hold | f.chan | a.ring + b.chan | c.pack | other |
|---|---|---|---|---|---|---|---|---|---|
| H Realtime, rate 70.6 | M | 62.82 | +12.5 | -0.5 | **+13.2 (105 %)** | +1.6 | +0.7 | -2.4 | +0.1 |
| | B | 68.80 | +18.8 | +0.4 | **+17.6 (94 %)** | +2.4 | +1.4 | -3.2 | +0.1 |
| H Auto, no rate | M | 83.73 | +37.9 * | +12.8 (34 %) | **+21.3 (56 %)** | +1.8 | +1.2 | (n/a) | +0.8 |
| | B | 231.84 | +186.2 * | **+95.5 (51 %)** | +69.2 (37 %) | +14.0 (8 %) | +5.6 (3 %) | (n/a) | +2.0 |
| S Realtime, no rate | M | 117.25 | +67.0 | **+44.9 (67 %)** | +21.2 (32 %) | +2.0 | +0.7 | -1.7 | +0.1 |
| | B | 180.37 | +130.4 | **+80.0 (61 %)** | +45.8 (35 %) | +5.1 (4 %) | +1.4 | -2.0 | +0.2 |

B - M (ICMP, fwd + rev; per-pass probe RTT B - M in brackets, pass 1..6):

| row | probe RTT B - M | d.wire | e.hold | f.chan | a.ring + b.chan | c.pack |
|---|---|---|---|---|---|---|
| H Realtime, rate | +5.98 [+5.53 +4.86 +6.39 +6.83 +4.39 +7.86] | +0.62 | **+4.42** | +0.85 | +0.73 | -0.72 |
| H Auto | +148.1 [+146.2 +179.7 +150.0 +157.4 +125.7 +129.6] | **+82.3** | +47.9 | +12.2 | +4.5 | +0.03 |
| S Realtime | +63.1 [+63.1 +62.3 +66.1 +68.7 +61.1 +57.6] | **+34.8** | +24.6 | +3.2 | +0.75 | -0.32 |

Against the null bands (direction.md; ping p50 +-7 % at Realtime and Auto, +-12-18 % on standing-queue rows), from
cell2's ping50 columns: H Realtime with rate +6.6 % (D4, 62.1 -> 66.2 ms) and +7.4 % (D4P), at the band edge, though
all six passes agree in sign (probe RTT B - M +4.4 to +7.9 ms). H Auto +144 % (D4, 83.1 -> 203.0) and S Realtime
+63 % (D4, 112.3 -> 183.5): far outside. Seat B - M values are read against their own six per-pass values
(map-icmp.md); every seat over 1 ms here (fwd d.wire on Auto and S, fwd e.hold and f.chan on all three rows, rev
d.wire and a.ring on Auto) keeps its sign in all six passes; the sub-ms ones (e.g. d.wire on the rate row) and
the rev e.hold on Auto and S (about -1 ms) are mixed in sign.

Not at equal load: B carries more. Goodput (D4) M -> B: H Realtime 27.7 -> 48.4 Mbit/s, H Auto 75.0 -> 97.9,
S Realtime 16.7 -> 17.5. Ring drops per row M 606 / 1205 / 682 -> B 0 / 3 / 0. So B - M is "the ring raise moves the
surplus downstream and carries more", not a same-load delay comparison.

### Per row, by direction (ICMP; full per-seat table with min..max and per-pass B - M in map-icmp.md)

**H Realtime with rate.** fwd: e.hold M 10.65 [10.35..11.44] / B 14.09 [13.07..14.89] (control 0.38), p95 19.7 /
20.3; d.wire at its unloaded value (p0 20.8 / 21.1 against 20.5); a.ring 0.40 / 0.82 (p95 2.1 / 4.4). rev: e.hold
3.30 / 4.28, f.chan 0.86 / 1.39. The rate meets the wire obligation; what is left is the in-order hold.

**H Auto, no rate.** fwd: d.wire M 32.9 [30.1..34.1] / B 102.9 [90.1..127.3], p95 56 / 224 (p0 30.1 / 86.1, p1
51.3 / 141.2); e.hold 11.1 / 60.2 (p95 33 / 208); f.chan 1.0 / 13.3 (p95 3.5 / 51.5). rev: d.wire 23.9 / 36.2, e.hold
11.0 / 9.8, a.ring 0.31 / 3.13 (p95 1.1 / 14.7; per pass +2.5..+3.2, the one ring-side seat B raises by more than a
ms; the rev direction carries the download's ACKs). The p1 share of probe packets rises 0.13 -> 0.32 (fwd).

**S Realtime, no rate.** fwd: d.wire M 62.5 [57.1..65.6] / B 96.4 [91.1..101.3] (p0 53.8 / 77.7, p1 82.3 / 131.4),
e.hold 17.6 / 43.2 (p95 80 / 177), f.chan 1.3 / 4.2. rev: near unloaded (d.wire +4 / +5, e.hold +4 / +3).

### What the wire and hold seats are

- **d.wire is mostly the bottleneck link queue.** d.wire spans quinn's queue and pacer, the kernel, netem and the
  receive path. The fwd p0 d.wire excess matches cell2's netem queue (Little, D4P rows): H Auto B +65.6 ms vs netem
  q50 70.7; S M +33.2 vs 31.3; S B +57.0 vs 51.0. On the rate row netem q50 is about 0 and d.wire stays at
  propagation. The +-6 ms between the two is the bound this map puts on quinn's queue and pacer.
- **Part of the d.wire mean is path choice, not queue.** The probe's own p1 share rises from 4-5 % unloaded to
  13-35 % loaded, and each shifted packet pays the 20 ms propagation gap. Split (fwd + rev, share shift x 20.1 ms):
  B: rate row 0.4, Auto 8.6, S 10.2 ms of the d.wire rise are share shift; queue 156.6 of 175.9 ms. M: share shift
  10.5 ms; queue 46.7 of 57.2 ms.
- **e.hold is carried by the probe packets sent on p0, and it tracks the p1 - p0 wire gap.** Splitting by the probe's
  own path (hold-split-icmp.txt): 80-105 % of the hold ms sits on p0 packets. Rate row: gap 19.7-19.9 ms (pure
  propagation), p0 hold p50 12.8 / 17.4, p95 19.7 / 20.4, i.e. bounded by the gap. Auto B: gap 52.5 ms, p0 hold
  p50 47.9, p95 222. S: gap 32.3 (M) / 64.2 (B), p0 hold p50 3.1 / 19.1, p95 90 / 196. So the hold has two parts:
  the 20 ms propagation skew between paths (present even with no queue, the whole of the rate row) and the queue
  gap the wire adds on top. The p95 beyond the gap is inferred (not checked) to be waits for repair of lost
  earlier symbols. (p1 probe packets show a small negative mean e.hold; inferred, not checked: the symbol was
  rebuilt from other symbols before its own p1 copy arrived, so d.wire over-reads and e.hold under-reads by the same
  amount; their sum is exact either way.)
- **f.chan** (TUN inject channel, `wr.t_q` - `dlv`) is +12 ms mean / +48 ms p95 on H Auto B fwd: bursts released
  by the hold queue in the inject channel. No owner in direction.md's list; reported as unowned (it follows the
  hold: it is large only where the hold is).

### Ring and reader (the step-1 premise)

On M the kernel ring + reader channel hold the probe 0.7-1.2 ms in total (fwd + rev), 1-6 % of the rise (6 % on the
rate row), and the probe itself is almost never ring-dropped (1 `ring_drop` fate in each of 3 of the 18 M rows). The
download's ring drops (600-1200 per row) cost goodput, not ping delay. B removes the drops and raises a.ring
slightly (fwd +0.4..+0.8 ms; rev +2.8 on H Auto, the direction of the download's ACKs). The ring is not where the probe's ms are, on either arm.

### Packer hold (c.pack, `deq` -> `emit`)

| | unloaded (Realtime) | H Realtime rate, M / B | H Auto, M / B | S Realtime, M / B |
|---|---|---|---|---|
| fwd mean (p95) | 2.22 (2.91) | 1.24 (3.40) / 0.66 (2.92) | 0.05 (0.09) / 0.08 (0.31) | 1.36 (3.16) / 1.23 (3.35) |
| rev mean (p95) | 2.25 (2.70) | 0.80 (2.56) / 0.65 (2.52) | 0.05 (0.09) / 0.05 (0.10) | 1.42 (3.90) / 1.23 (4.10) |

The law: `pack_hold_us(phi) = phi * PACK_HOLD_RT_US` (`net/emit_burst.rs:59-65`), 1 ms at Realtime, 0 at Auto.
Under load the packer holds less than unloaded on both arms (the symbol fills before the timer; Auto 0.05 ms), so
it gives back 1.7-3.2 ms of the rise; it holds none of the extra ms. Unloaded it reads 2.2 ms against the law's 1 ms.
The flush is a fresh `tokio::time::sleep(packer.time_until_flush())` per select turn (`net/mod.rs:2411`,
`net/framing.rs:255`); a 1 ms tokio sleep rounds up to the timer wheel's 1 ms tick and the runtime's millisecond
park timeout, which would give 1 + up to 1 + wake latency. That is the likely source of the second ~1.2 ms; it is
NOT measured here (a host check: the c.pack distribution of an unloaded Realtime row against a bench of the
engine runtime's 1 ms sleep). Law 1 ms, measured 2.2 ms: a formula-vs-engine divergence that needs a ledger line
(MEASUREMENT DISCIPLINE 17/18), not a fix for the ping rise.

## Step 5: the largest shared seat and its owner

Rule used: the seat holding the most ms of the probe's rise, summed over the three failing rows, on B (the arm with
the ring out of the way, which direction.md's order implies comes first). On B: **d.wire 175.9 ms** (0.4 + 95.5 +
80.0), e.hold 132.6 ms (17.6 + 69.2 + 45.8), f.chan 21.5, ring + reader 8.4. On M the two lead seats are level
(d.wire 57.2, e.hold 55.7), so the name rests on B. Taking the path-share shift out of d.wire (above) leaves the
queue at 156.6 ms on B, still first ahead of e.hold 132.6; on M it leaves 46.7 ms, behind e.hold 55.7, so on main
alone the hold (placement) would lead. The pattern matches direction.md's claim: the wire is the
largest seat on both no-rate rows, and on the rate row (where `--rate-limit` meets the wire obligation by hand) the
hold is what remains.

**Largest shared seat: the wire (bottleneck link queue). Owner: the window bound.**

- Where: the per-path congestion window that gates sends, `transport/bbr_rs.rs` `window()` (line 1283; the
  controller built in `transport/quic.rs:55`). Roadmap `cc-law-window-cap` (parked).
- Whether the window binds is NOT shown by these rows: cell2's `p0wbdp`, `p1wbdp`, `p0bind`, `p1bind` are `nan`
  here (the gauges are not in these engine logs), so the window-to-BDP ratio and the bind fraction are unread.
  The map shows the link queue; it does not show that the window, rather than another sender term, sets it.
- What a fix has to change, as a formula: the standing link queue seen by the probe is
  `q_i = (W_i - b_i * RTprop_i) / b_i` per path i (window above the path's BDP, drained at its rate). The measured
  fwd p0 queue on S B is 57 ms (netem q50 51 ms). A fix has to bound `W_i - b_i * RTprop_i` so that `q_i` stays near
  zero while goodput holds, with every term measured (b-hat, RTprop-hat) and no constant without provenance. The
  screened form so far is `C = max(b-hat (R-hat + (g(theta) - 1) m-hat), theta W_s) + W_min` (cap-law-2).
- Stop rule (direction.md): the window cap reopens only through a VM start rig (many short starts, read the HyStart
  exit window); `cc-law-window-cap` is parked on that and on the owner.
- What it would and would not move (a PREDICTION, not measured): a window bound removes the queue part of e.hold
  (the gap above 20 ms), and on the rate row's evidence (no wire queue, hold p50 13-17 ms, p95 = the 20 ms
  propagation gap) the hold would fall to the propagation skew. This conflicts with prior evidence:
  `place-defect-reorder-hold-at-capacity` records 43-45 ms of hold per symbol on the unlimited rows under the
  window cap (VM arm C, 2026-12-16; that is per download symbol, this is the probe's). The remainder is the next seat.

**Next seat: the in-order hold. Owner: placement.** Formula-first note only: a probe symbol s placed on path i waits
`hold_s = max(0, max_{j < s} (t_j + OWD_{k(j)}) - (t_s + OWD_i))` at the receiver, i.e. for any earlier symbol
placed on a slower path. It is zero when placement never sends a later seq on a faster path ahead of an earlier
seq's arrival (arrival-ordered placement), or when the order contract does not tie the probe's flow to the download's
seqs. Code: `scheduler/place.rs` (`place_symbol`, softmax at `PLACE_TEMPERATURE` 0.15, itself recorded as underived);
the hold itself is the receiver's reorder buffer (`net/reorder.rs`, `net/receiver.rs` `expire_hold!` at 614 and
the SRTT-adaptive timeout at 1092-1129). Roadmap `place-defect-reorder-hold-at-capacity` (next) names the same
residual (40-45 ms per symbol at capacity under the window cap). No design proposed here.

## Open

- No Auto control: the Auto row's packer term is a baseline artefact (excluded above).
- Packer 2.2 ms vs 1 ms law: cause inferred, not measured.
- f.chan (inject channel) has no owner in direction.md; it is large only behind a large hold.
- VM1 left idle: `~/seatmap` and `~/rjin/seat-{M,B}.tar` deleted; no raptorpath process, no rp-* netns, no
  `/tmp/rwm-vm.lock`.

## Appendix: the full ICMP map (from seatmap-score/map-icmp.md; echo probes in map-udp.md, map-tcp.md)

Columns: ctl M = M control mean; M / B mean [min..max over the 6 passes] and p95 (mean of per-pass p95); B - M mean
and its six per-pass values; M - ctl and B - ctl. Every row also gives the RTT closure (residual per arm).


### Unloaded controls (UP row, 2 per arm; mean of the two)

| dir | seat | M mean | M p95 | B mean | B p95 |
|---|---|---|---|---|---|
| fwd | a.fwd | 0.03 | 0.05 | 0.03 | 0.06 |
| fwd | a.ring | 0.14 | 0.22 | 0.14 | 0.22 |
| fwd | b.chan | 0.02 | 0.04 | 0.03 | 0.04 |
| fwd | b.stage | 0.07 | 0.14 | 0.07 | 0.13 |
| fwd | c.pack | 2.22 | 2.91 | 2.24 | 2.92 |
| fwd | c.hand | 0.16 | 0.29 | 0.19 | 0.34 |
| fwd | d.wire | 21.82 | 30.99 | 21.86 | 21.57 |
| fwd | d.wire[p0] | 20.53 | 20.78 | 20.67 | 20.78 |
| fwd | d.wire[p1] | 46.62 | 75.64 | 54.62 | 142.67 |
| fwd | e.hold | 0.38 | 0.17 | 0.23 | 0.17 |
| fwd | f.chan | 0.09 | 0.19 | 0.10 | 0.21 |
| fwd | f.write | 0.01 | 0.02 | 0.02 | 0.03 |
| fwd | g.out | 0.03 | 0.04 | 0.03 | 0.04 |
| fwd | transit | 24.97 | 42.70 | 24.92 | 26.58 |
| rev | a.fwd | 0.01 | 0.02 | 0.01 | 0.01 |
| rev | a.ring | 0.06 | 0.12 | 0.07 | 0.13 |
| rev | b.chan | 0.02 | 0.04 | 0.03 | 0.05 |
| rev | b.stage | 0.06 | 0.12 | 0.07 | 0.12 |
| rev | c.pack | 2.25 | 2.70 | 2.23 | 2.68 |
| rev | c.hand | 0.15 | 0.30 | 0.17 | 0.33 |
| rev | d.wire | 22.15 | 32.25 | 21.79 | 30.67 |
| rev | d.wire[p0] | 20.49 | 20.63 | 20.64 | 20.63 |
| rev | d.wire[p1] | 52.02 | 128.33 | 51.29 | 142.06 |
| rev | e.hold | 0.38 | 0.14 | 0.52 | 0.15 |
| rev | f.chan | 0.10 | 0.19 | 0.09 | 0.17 |
| rev | f.write | 0.01 | 0.02 | 0.01 | 0.02 |
| rev | g.out | 0.02 | 0.04 | 0.02 | 0.04 |
| rev | transit | 25.21 | 43.12 | 25.00 | 35.86 |

M control RTT: rtt 50.47 = fwd 25.04 + turn 0.04 + rev 25.33 + res 0.053 (p95 0.118); rtt 50.09 = fwd 24.90 + turn 0.04 + rev 25.10 + res 0.052 (p95 0.115)

B control RTT: rtt 49.69 = fwd 24.79 + turn 0.04 + rev 24.81 + res 0.052 (p95 0.120); rtt 50.36 = fwd 25.06 + turn 0.04 + rev 25.19 + res 0.061 (p95 0.128)

### H Realtime, rate 70.6 (H-R-realtime), n = 6 M, 6 B

| arm | probe RTT | fwd | turn | rev | residual mean | residual p95 | RTT − ctl |
|---|---|---|---|---|---|---|---|
| M | 62.82 | 35.61 | 0.031 | 27.15 | 0.036 | 0.085 | +12.54 |
| B | 68.80 | 39.64 | 0.031 | 29.09 | 0.038 | 0.086 | +18.78 |

per pass probe RTT M: 62.67 62.66 63.25 62.95 63.33 62.08; B: 68.20 67.52 69.64 69.78 67.72 69.94; B−M: +5.53 +4.86 +6.39 +6.83 +4.39 +7.86

context (D4 / D4P rows, cell2): M D4 gp 27.7 ping50 62.1 ping95 83.2 ringdrop 606; M D4P gp 27.9 ping50 62.3 ping95 82.4 ringdrop 837; B D4 gp 48.4 ping50 66.2 ping95 86.7 ringdrop 0; B D4P gp 45.8 ping50 66.9 ping95 85.5 ringdrop 0

fates (pass order) M fwd: complete=324 / complete=324 recovered=1 / complete=323 / complete=323 recovered=1 / complete=321 recovered=1 / complete=322 ring_drop=1 | B fwd: complete=320 / complete=320 / complete=323 / complete=322 / complete=324 / complete=322
fates M rev: complete=325 / complete=324 / complete=323 / complete=324 / complete=321 recovered=1 / complete=322 | B rev: complete=320 / complete=320 / complete=323 / complete=322 / complete=324 / complete=323

| dir | seat | ctl M | M mean [min..max] | M p95 | B mean [min..max] | B p95 | B−M mean | B−M per pass (p1..p6) | B−M p95 | M−ctl | B−ctl |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fwd | a.fwd | 0.03 | 0.02 [0.02..0.02] | 0.04 | 0.02 [0.02..0.02] | 0.05 | +0.00 | +0.00 -0.00 +0.00 +0.00 +0.00 -0.00 | +0.00 | -0.00 | -0.01 |
| fwd | a.ring | 0.14 | 0.40 [0.30..0.59] | 2.06 | 0.82 [0.67..0.94] | 4.43 | +0.43 | +0.59 +0.58 +0.22 +0.35 +0.41 +0.40 | +2.37 | +0.26 | +0.68 |
| fwd | b.chan | 0.02 | 0.12 [0.09..0.15] | 0.47 | 0.20 [0.15..0.28] | 0.76 | +0.08 | +0.08 +0.03 +0.04 +0.07 +0.10 +0.15 | +0.29 | +0.10 | +0.17 |
| fwd | b.stage | 0.07 | 0.07 [0.07..0.08] | 0.13 | 0.08 [0.07..0.09] | 0.14 | +0.01 | +0.01 -0.00 +0.00 +0.02 +0.01 +0.01 | +0.01 | +0.00 | +0.01 |
| fwd | c.pack | 2.22 | 1.24 [1.09..1.31] | 3.40 | 0.66 [0.57..0.79] | 2.92 | -0.57 | -0.51 -0.68 -0.30 -0.68 -0.60 -0.68 | -0.48 | -0.99 | -1.58 |
| fwd | c.hand | 0.16 | 0.24 [0.22..0.26] | 0.56 | 0.27 [0.25..0.29] | 0.64 | +0.03 | +0.05 +0.03 +0.02 +0.04 +0.01 +0.01 | +0.08 | +0.08 | +0.08 |
| fwd | d.wire | 21.82 | 21.99 [21.37..22.72] | 31.89 | 22.28 [21.53..22.68] | 33.29 | +0.30 | +1.23 -0.12 +0.32 -0.20 -0.21 +0.76 | +1.40 | +0.16 | +0.43 |
| fwd | d.wire[p0] | 20.53 | 20.82 [20.75..21.09] | 21.99 | 21.05 [21.01..21.10] | 22.43 | +0.23 | +0.27 +0.23 +0.27 -0.03 +0.29 +0.35 | +0.44 | +0.30 | +0.38 |
| fwd | d.wire[p1] | 46.62 | 45.48 [40.43..50.64] | 73.79 | 45.08 [40.76..52.78] | 76.93 | -0.40 | +4.47 +2.14 -5.95 -0.53 +0.21 -2.73 | +3.14 | -1.14 | -9.54 |
| fwd | e.hold | 0.38 | 10.65 [10.35..11.44] | 19.69 | 14.09 [13.07..14.89] | 20.27 | +3.44 | +2.03 +2.66 +3.38 +4.52 +4.02 +4.04 | +0.59 | +10.27 | +13.86 |
| fwd | f.chan | 0.09 | 0.87 [0.76..1.01] | 2.73 | 1.20 [1.05..1.34] | 3.79 | +0.32 | +0.43 +0.28 +0.27 +0.56 +0.14 +0.25 | +1.06 | +0.79 | +1.10 |
| fwd | f.write | 0.01 | 0.01 [0.01..0.01] | 0.03 | 0.01 [0.01..0.01] | 0.03 | +0.00 | +0.00 +0.00 -0.00 +0.00 -0.00 +0.00 | +0.00 | -0.01 | -0.01 |
| fwd | g.out | 0.03 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | +0.00 -0.00 -0.00 +0.00 -0.00 -0.00 | -0.00 | -0.02 | -0.02 |
| fwd | transit | 24.97 | 35.61 [34.92..36.23] | 44.42 | 39.64 [38.72..40.19] | 46.90 | +4.02 | +3.91 +2.78 +3.95 +4.69 +3.88 +4.94 | +2.48 | +10.64 | +14.71 |
| fwd | p1 share | | 0.046 | | 0.051 | | | | | | |
| rev | a.fwd | 0.01 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | +0.00 -0.00 -0.00 -0.00 -0.00 -0.00 | -0.00 | -0.00 | -0.00 |
| rev | a.ring | 0.06 | 0.25 [0.21..0.32] | 0.92 | 0.40 [0.32..0.46] | 1.70 | +0.15 | +0.09 +0.17 +0.14 +0.19 +0.09 +0.21 | +0.78 | +0.19 | +0.34 |
| rev | b.chan | 0.02 | 0.19 [0.11..0.27] | 0.90 | 0.26 [0.22..0.28] | 1.25 | +0.07 | +0.08 +0.06 +0.07 +0.15 +0.00 +0.05 | +0.35 | +0.17 | +0.23 |
| rev | b.stage | 0.06 | 0.07 [0.06..0.07] | 0.12 | 0.07 [0.07..0.08] | 0.13 | +0.01 | +0.01 +0.01 +0.00 +0.00 +0.02 +0.00 | +0.01 | +0.00 | +0.00 |
| rev | c.pack | 2.25 | 0.80 [0.75..0.82] | 2.56 | 0.65 [0.51..0.75] | 2.52 | -0.15 | -0.19 -0.08 -0.03 -0.08 -0.19 -0.30 | -0.04 | -1.45 | -1.58 |
| rev | c.hand | 0.15 | 0.21 [0.19..0.24] | 0.51 | 0.24 [0.23..0.25] | 0.60 | +0.02 | +0.01 +0.03 +0.02 +0.05 +0.01 +0.00 | +0.09 | +0.06 | +0.06 |
| rev | d.wire | 22.15 | 21.45 [21.15..21.69] | 24.13 | 21.77 [21.57..22.21] | 28.95 | +0.32 | +0.58 +0.36 +0.40 +0.68 +0.02 -0.12 | +4.83 | -0.70 | -0.01 |
| rev | d.wire[p0] | 20.49 | 20.53 [20.47..20.56] | 20.94 | 20.63 [20.58..20.70] | 21.22 | +0.10 | +0.05 +0.03 +0.15 +0.23 +0.06 +0.11 | +0.28 | +0.04 | -0.01 |
| rev | d.wire[p1] | 52.02 | 44.71 [40.36..57.78] | 70.87 | 47.19 [40.68..61.38] | 85.18 | +2.48 | +3.16 +2.08 +0.24 +17.81 +3.88 -12.32 | +14.31 | -7.31 | -4.10 |
| rev | e.hold | 0.38 | 3.30 [2.95..3.62] | 18.24 | 4.28 [3.81..5.14] | 18.48 | +0.98 | +0.55 +0.99 +1.34 +0.62 +0.19 +2.19 | +0.24 | +2.92 | +3.76 |
| rev | f.chan | 0.10 | 0.86 [0.72..0.97] | 3.87 | 1.39 [1.21..1.69] | 5.15 | +0.53 | +0.44 +0.49 +0.50 +0.54 +0.32 +0.86 | +1.29 | +0.77 | +1.30 |
| rev | f.write | 0.01 | 0.01 [0.01..0.01] | 0.04 | 0.01 [0.01..0.01] | 0.03 | -0.00 | +0.00 -0.00 -0.00 +0.00 +0.00 -0.00 | -0.00 | -0.00 | -0.00 |
| rev | g.out | 0.02 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | +0.00 -0.00 -0.00 -0.00 +0.00 -0.00 | -0.00 | -0.01 | -0.01 |
| rev | transit | 25.21 | 27.16 [26.70..27.84] | 42.04 | 29.09 [28.31..29.99] | 42.96 | +1.93 | +1.58 +2.03 +2.44 +2.15 +0.48 +2.90 | +0.92 | +1.95 | +4.09 |
| rev | p1 share | | 0.039 | | 0.044 | | | | | | |

### H Auto, no rate (H-N-auto), n = 6 M, 6 B

| arm | probe RTT | fwd | turn | rev | residual mean | residual p95 | RTT − ctl |
|---|---|---|---|---|---|---|---|
| M | 83.73 | 46.64 | 0.032 | 37.02 | 0.036 | 0.185 | +33.44 |
| B | 231.84 | 179.50 | 0.031 | 52.25 | 0.049 | 0.491 | +181.81 |

per pass probe RTT M: 84.14 81.23 84.28 83.89 82.86 85.96; B: 230.31 260.95 234.30 241.33 208.52 215.60; B−M: +146.18 +179.73 +150.01 +157.44 +125.65 +129.64

context (D4 / D4P rows, cell2): M D4 gp 75.0 ping50 83.1 ping95 116.2 ringdrop 1205; M D4P gp 70.5 ping50 82.9 ping95 118.8 ringdrop 1236; B D4 gp 97.9 ping50 203.0 ping95 364.7 ringdrop 3; B D4P gp 96.2 ping50 213.0 ping95 385.0 ringdrop 0

fates (pass order) M fwd: complete=323 / complete=323 / complete=324 / complete=320 ring_drop=1 / complete=320 recovered=1 / complete=320 recovered=1 | B fwd: complete=321 recovered=1 / complete=320 recovered=1 / complete=320 recovered=1 / complete=321 recovered=1 / complete=322 / complete=320 recovered=1
fates M rev: complete=322 recovered=1 / complete=321 recovered=2 / complete=324 / complete=320 / complete=321 / complete=320 recovered=1 | B rev: complete=321 recovered=1 / complete=319 recovered=1 / complete=321 / complete=322 recovered=1 / complete=322 recovered=1 / complete=322

| dir | seat | ctl M | M mean [min..max] | M p95 | B mean [min..max] | B p95 | B−M mean | B−M per pass (p1..p6) | B−M p95 | M−ctl | B−ctl |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fwd | a.fwd | 0.03 | 0.02 [0.02..0.03] | 0.05 | 0.02 [0.02..0.02] | 0.05 | -0.00 | +0.00 -0.00 -0.00 +0.00 -0.00 +0.00 | +0.00 | -0.00 | -0.01 |
| fwd | a.ring | 0.14 | 0.72 [0.56..0.91] | 4.36 | 1.50 [0.88..2.17] | 9.19 | +0.78 | +0.49 +1.61 +1.03 +0.52 +0.78 +0.25 | +4.82 | +0.58 | +1.36 |
| fwd | b.chan | 0.02 | 0.15 [0.11..0.22] | 0.69 | 0.42 [0.31..0.54] | 1.94 | +0.27 | +0.18 +0.21 +0.27 +0.41 +0.24 +0.29 | +1.25 | +0.13 | +0.39 |
| fwd | b.stage | 0.07 | 0.08 [0.07..0.09] | 0.13 | 0.09 [0.08..0.11] | 0.15 | +0.01 | +0.03 +0.01 -0.00 +0.01 -0.00 +0.04 | +0.01 | +0.00 | +0.01 |
| fwd | c.pack | 2.22 | 0.05 [0.04..0.05] | 0.09 | 0.08 [0.07..0.09] | 0.31 | +0.03 | +0.04 +0.04 +0.04 +0.04 +0.03 +0.02 | +0.22 | -2.18 | -2.16 |
| fwd | c.hand | 0.16 | 0.62 [0.54..0.68] | 2.52 | 0.97 [0.83..1.06] | 3.83 | +0.34 | +0.37 +0.52 +0.37 +0.38 +0.14 +0.28 | +1.30 | +0.47 | +0.78 |
| fwd | d.wire | 21.82 | 32.87 [30.05..34.06] | 56.15 | 102.93 [90.07..127.28] | 224.29 | +70.06 | +60.85 +97.23 +66.49 +82.09 +57.66 +56.01 | +168.14 | +11.05 | +81.07 |
| fwd | d.wire[p0] | 20.53 | 30.10 [28.24..31.85] | 49.97 | 86.11 [77.05..102.60] | 169.45 | +56.02 | +46.80 +73.78 +49.92 +72.99 +47.42 +45.19 | +119.49 | +9.57 | +65.44 |
| fwd | d.wire[p1] | 46.62 | 51.33 [44.92..58.83] | 95.57 | 141.16 [117.52..181.25] | 263.24 | +89.83 | +90.18 +136.33 +96.91 +83.49 +66.02 +66.04 | +167.66 | +4.71 | +86.54 |
| fwd | e.hold | 0.38 | 11.11 [10.06..12.45] | 33.21 | 60.21 [50.65..67.86] | 207.97 | +49.10 | +55.65 +52.00 +57.80 +42.90 +39.93 +46.29 | +174.76 | +10.74 | +59.98 |
| fwd | f.chan | 0.09 | 1.03 [0.82..1.18] | 3.47 | 13.31 [11.82..14.62] | 51.54 | +12.28 | +13.54 +13.00 +12.57 +11.26 +10.80 +12.51 | +48.07 | +0.94 | +13.21 |
| fwd | f.write | 0.01 | 0.01 [0.01..0.01] | 0.03 | 0.01 [0.00..0.01] | 0.03 | -0.00 | -0.00 +0.00 -0.00 -0.00 -0.00 +0.00 | -0.00 | -0.01 | -0.01 |
| fwd | g.out | 0.03 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | -0.00 -0.00 -0.00 -0.00 -0.00 +0.00 | -0.00 | -0.02 | -0.02 |
| fwd | transit | 24.97 | 46.68 [43.44..49.17] | 74.80 | 179.54 [156.17..208.05] | 341.03 | +132.87 | +131.15 +164.61 +138.55 +137.62 +109.59 +115.68 | +266.23 | +21.71 | +154.62 |
| fwd | p1 share | | 0.131 | | 0.316 | | | | | | |
| rev | a.fwd | 0.01 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | -0.00 -0.00 -0.00 -0.00 -0.00 +0.00 | -0.00 | -0.00 | -0.00 |
| rev | a.ring | 0.06 | 0.31 [0.29..0.33] | 1.14 | 3.13 [2.86..3.45] | 14.68 | +2.82 | +2.81 +3.00 +2.54 +2.82 +2.61 +3.16 | +13.54 | +0.25 | +3.06 |
| rev | b.chan | 0.02 | 0.20 [0.16..0.27] | 0.88 | 0.82 [0.76..0.90] | 4.38 | +0.62 | +0.54 +0.62 +0.63 +0.64 +0.68 +0.63 | +3.50 | +0.18 | +0.80 |
| rev | b.stage | 0.06 | 0.07 [0.07..0.08] | 0.14 | 0.15 [0.14..0.16] | 0.54 | +0.08 | +0.09 +0.09 +0.06 +0.08 +0.07 +0.08 | +0.40 | +0.01 | +0.08 |
| rev | c.pack | 2.25 | 0.05 [0.04..0.05] | 0.09 | 0.05 [0.04..0.05] | 0.10 | -0.00 | -0.00 +0.00 +0.00 +0.00 -0.01 -0.00 | +0.01 | -2.20 | -2.18 |
| rev | c.hand | 0.15 | 0.50 [0.48..0.55] | 1.57 | 1.28 [1.12..1.54] | 3.60 | +0.78 | +1.04 +0.92 +0.67 +0.70 +0.62 +0.75 | +2.04 | +0.35 | +1.11 |
| rev | d.wire | 22.15 | 23.93 [23.41..24.19] | 40.67 | 36.19 [33.57..38.03] | 69.79 | +12.26 | +12.09 +13.80 +9.38 +14.27 +12.84 +11.17 | +29.12 | +1.78 | +14.40 |
| rev | d.wire[p0] | 20.49 | 21.91 [21.71..22.22] | 25.57 | 32.28 [30.70..33.98] | 63.26 | +10.38 | +10.62 +12.21 +8.73 +9.63 +11.08 +9.99 | +37.69 | +1.42 | +11.64 |
| rev | d.wire[p1] | 52.02 | 44.52 [41.61..47.69] | 68.73 | 53.08 [48.76..60.07] | 86.73 | +8.56 | +8.24 +11.90 +1.97 +15.81 +5.79 +7.68 | +18.00 | -7.50 | +1.79 |
| rev | e.hold | 0.38 | 10.98 [10.54..11.57] | 20.53 | 9.76 [8.78..11.59] | 37.39 | -1.23 | -1.50 -2.57 -1.65 +1.05 -0.72 -1.97 | +16.86 | +10.60 | +9.24 |
| rev | f.chan | 0.10 | 0.93 [0.82..1.01] | 2.99 | 0.82 [0.65..0.92] | 3.49 | -0.11 | -0.11 -0.26 -0.27 +0.07 -0.09 +0.01 | +0.51 | +0.84 | +0.73 |
| rev | f.write | 0.01 | 0.01 [0.01..0.01] | 0.04 | 0.01 [0.01..0.01] | 0.02 | -0.00 | -0.00 -0.00 -0.00 -0.00 -0.00 -0.00 | -0.02 | -0.00 | -0.01 |
| rev | g.out | 0.02 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | +0.00 -0.00 +0.00 +0.00 -0.00 -0.00 | -0.00 | -0.01 | -0.01 |
| rev | transit | 25.21 | 37.00 [36.16..37.74] | 49.10 | 52.23 [48.76..55.85] | 94.14 | +15.22 | +14.95 +15.59 +11.37 +19.63 +15.98 +13.82 | +45.04 | +11.79 | +27.23 |
| rev | p1 share | | 0.090 | | 0.186 | | | | | | |

### S Realtime, no rate (S-N-realtime), n = 6 M, 6 B

| arm | probe RTT | fwd | turn | rev | residual mean | residual p95 | RTT − ctl |
|---|---|---|---|---|---|---|---|
| M | 117.25 | 83.48 | 0.032 | 33.71 | 0.031 | 0.449 | +66.97 |
| B | 180.37 | 145.99 | 0.030 | 34.32 | 0.027 | 0.474 | +130.35 |

per pass probe RTT M: 113.60 121.28 116.77 113.32 118.86 119.67; B: 176.68 183.60 182.84 181.97 179.92 177.23; B−M: +63.08 +62.32 +66.07 +68.65 +61.06 +57.56

context (D4 / D4P rows, cell2): M D4 gp 16.7 ping50 112.3 ping95 181.2 ringdrop 682; M D4P gp 16.8 ping50 113.7 ping95 198.8 ringdrop 844; B D4 gp 17.5 ping50 183.5 ping95 286.7 ringdrop 0; B D4P gp 17.5 ping50 181.8 ping95 280.2 ringdrop 0

fates (pass order) M fwd: complete=322 recovered=1 ring_drop=1 / complete=321 recovered=1 / complete=321 recovered=1 / complete=324 recovered=1 / complete=323 recovered=1 / complete=321 recovered=2 | B fwd: complete=322 / complete=322 / complete=321 / complete=322 recovered=1 / complete=323 / complete=319 recovered=3
fates M rev: complete=323 recovered=1 / complete=321 recovered=1 / complete=322 / complete=324 / complete=323 recovered=1 / complete=324 | B rev: complete=322 / complete=322 / complete=322 / complete=323 / complete=323 / complete=321

| dir | seat | ctl M | M mean [min..max] | M p95 | B mean [min..max] | B p95 | B−M mean | B−M per pass (p1..p6) | B−M p95 | M−ctl | B−ctl |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fwd | a.fwd | 0.03 | 0.02 [0.02..0.02] | 0.04 | 0.02 [0.02..0.02] | 0.04 | +0.00 | +0.00 +0.00 +0.00 +0.00 -0.00 -0.00 | -0.00 | -0.01 | -0.01 |
| fwd | a.ring | 0.14 | 0.29 [0.18..0.39] | 1.09 | 0.44 [0.27..0.57] | 1.97 | +0.15 | +0.27 +0.20 +0.17 -0.09 +0.31 +0.02 | +0.87 | +0.16 | +0.30 |
| fwd | b.chan | 0.02 | 0.09 [0.07..0.14] | 0.37 | 0.18 [0.14..0.22] | 0.61 | +0.08 | +0.08 +0.10 +0.02 +0.14 +0.15 +0.01 | +0.25 | +0.07 | +0.15 |
| fwd | b.stage | 0.07 | 0.07 [0.07..0.07] | 0.12 | 0.10 [0.07..0.21] | 0.13 | +0.03 | -0.01 +0.00 +0.13 +0.03 +0.01 -0.00 | +0.01 | -0.00 | +0.02 |
| fwd | c.pack | 2.22 | 1.36 [1.30..1.44] | 3.16 | 1.23 [1.16..1.32] | 3.35 | -0.13 | -0.08 -0.28 +0.02 -0.19 -0.07 -0.20 | +0.19 | -0.87 | -1.01 |
| fwd | c.hand | 0.16 | 0.24 [0.22..0.26] | 0.65 | 0.27 [0.26..0.29] | 0.71 | +0.03 | +0.05 +0.03 +0.03 +0.05 -0.01 +0.02 | +0.06 | +0.09 | +0.08 |
| fwd | d.wire | 21.82 | 62.52 [57.12..65.58] | 135.25 | 96.43 [91.08..101.31] | 206.04 | +33.91 | +30.59 +35.73 +35.87 +37.59 +34.38 +29.31 | +70.79 | +40.70 | +74.57 |
| fwd | d.wire[p0] | 20.53 | 53.76 [49.68..57.93] | 127.42 | 77.66 [74.17..79.48] | 192.76 | +23.90 | +26.63 +20.46 +23.28 +29.74 +23.73 +19.57 | +65.34 | +33.24 | +56.99 |
| fwd | d.wire[p1] | 46.62 | 82.34 [76.75..86.48] | 145.16 | 131.38 [121.48..139.97] | 248.57 | +49.03 | +35.29 +56.39 +53.49 +48.66 +52.28 +48.09 | +103.42 | +35.72 | +76.76 |
| fwd | e.hold | 0.38 | 17.55 [15.56..19.14] | 80.15 | 43.20 [40.88..46.11] | 177.11 | +25.64 | +29.81 +23.04 +25.32 +27.11 +23.50 +25.09 | +96.96 | +17.17 | +42.96 |
| fwd | f.chan | 0.09 | 1.33 [1.01..1.55] | 7.71 | 4.19 [3.61..4.56] | 18.52 | +2.86 | +2.45 +2.66 +2.69 +3.32 +3.19 +2.86 | +10.81 | +1.25 | +4.09 |
| fwd | f.write | 0.01 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.03 | +0.00 | +0.00 -0.00 -0.00 +0.00 -0.00 +0.00 | +0.01 | -0.01 | -0.01 |
| fwd | g.out | 0.03 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | -0.00 -0.00 +0.00 +0.00 -0.00 -0.00 | -0.00 | -0.02 | -0.02 |
| fwd | transit | 24.97 | 83.50 [79.28..87.61] | 148.45 | 146.07 [142.58..149.09] | 246.43 | +62.57 | +63.16 +61.48 +64.25 +67.95 +61.46 +57.10 | +97.98 | +58.53 | +121.14 |
| fwd | p1 share | | 0.306 | | 0.347 | | | | | | |
| rev | a.fwd | 0.01 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | -0.00 | +0.00 -0.00 -0.00 +0.00 -0.00 -0.00 | +0.00 | -0.00 | -0.00 |
| rev | a.ring | 0.06 | 0.32 [0.25..0.36] | 1.50 | 0.52 [0.39..0.67] | 2.55 | +0.19 | +0.09 +0.31 +0.27 +0.31 +0.16 +0.03 | +1.06 | +0.26 | +0.45 |
| rev | b.chan | 0.02 | 0.20 [0.15..0.23] | 0.89 | 0.53 [0.44..0.59] | 3.20 | +0.33 | +0.37 +0.35 +0.35 +0.25 +0.41 +0.25 | +2.31 | +0.18 | +0.50 |
| rev | b.stage | 0.06 | 0.07 [0.06..0.07] | 0.14 | 0.09 [0.09..0.10] | 0.25 | +0.02 | +0.04 +0.03 +0.02 +0.03 +0.02 +0.02 | +0.11 | +0.00 | +0.03 |
| rev | c.pack | 2.25 | 1.42 [1.34..1.52] | 3.90 | 1.23 [1.09..1.37] | 4.10 | -0.19 | -0.33 -0.06 -0.33 -0.04 -0.15 -0.26 | +0.19 | -0.83 | -1.00 |
| rev | c.hand | 0.15 | 0.20 [0.17..0.24] | 0.56 | 0.29 [0.27..0.32] | 0.85 | +0.09 | +0.14 +0.08 +0.07 +0.14 +0.08 +0.03 | +0.28 | +0.05 | +0.12 |
| rev | d.wire | 22.15 | 26.32 [25.39..27.21] | 41.37 | 27.20 [26.23..28.10] | 41.85 | +0.88 | +1.94 +1.38 +0.84 +1.79 -0.59 -0.11 | +0.48 | +4.17 | +5.41 |
| rev | d.wire[p0] | 20.49 | 21.57 [21.32..21.91] | 23.71 | 22.33 [21.77..22.85] | 25.19 | +0.77 | +0.94 +0.51 +0.85 +1.12 +0.39 +0.78 | +1.48 | +1.08 | +1.69 |
| rev | d.wire[p1] | 52.02 | 43.16 [41.95..44.09] | 50.26 | 42.95 [41.23..45.24] | 43.10 | -0.21 | +2.05 +0.89 -0.72 -0.38 -0.29 -2.80 | -7.16 | -8.87 | -8.35 |
| rev | e.hold | 0.38 | 4.39 [3.56..4.93] | 20.29 | 3.31 [2.02..4.54] | 18.94 | -1.08 | -2.76 -1.66 +0.06 -1.95 -0.49 +0.33 | -1.36 | +4.00 | +2.79 |
| rev | f.chan | 0.10 | 0.79 [0.71..0.90] | 3.20 | 1.11 [0.94..1.27] | 4.39 | +0.31 | +0.33 +0.37 +0.54 +0.11 +0.13 +0.39 | +1.19 | +0.70 | +1.02 |
| rev | f.write | 0.01 | 0.01 [0.01..0.01] | 0.03 | 0.01 [0.01..0.01] | 0.04 | +0.00 | +0.01 +0.00 -0.00 +0.00 +0.00 +0.00 | +0.01 | -0.00 | -0.00 |
| rev | g.out | 0.02 | 0.01 [0.01..0.01] | 0.02 | 0.01 [0.01..0.01] | 0.02 | +0.00 | +0.00 +0.00 +0.00 +0.00 -0.00 +0.00 | +0.00 | -0.01 | -0.01 |
| rev | transit | 25.21 | 33.74 [32.92..34.13] | 52.22 | 34.30 [33.25..34.81] | 56.18 | +0.56 | -0.17 +0.81 +1.81 +0.64 -0.43 +0.69 | +3.96 | +8.52 | +9.30 |
| rev | p1 share | | 0.219 | | 0.236 | | | | | | |

