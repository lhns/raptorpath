# Entrance target from U at Realtime: verdict "wrong seat"

The brief asked for a derivation of the entrance target T from U's δ price, because ring 4096 LOSES at Realtime (`ring-vm1.md`). The coordinator first asked for a premise check: does the Realtime ping rise come from T at all? It does not come through T's own queue. On the coordinator's instruction this note stops there: no new T is derived, no sim screen is run and no VM registration is written.

## 1. Where the +4.7 / +7.1 ms of ping goes (H, Realtime, n = 6, B − M)

Sources: `reg-ring-vm1/s1-cells.tsv` (rate set) and `s2-cells.tsv` (no rate). The columns are defined in `ring-rl-vm1/scripts/cell2.py`. D4 is the scored row; values are means over the six passes.

| term (gauge) | s1 D4 (rate) | s2 D4 (none) |
|---|---|---|
| ping p50 (the scored d) | 61.9 → 66.6 (**+4.7**) | 62.0 → 69.1 (**+7.1**) |
| entrance, **sparse** flow sojourn p50, client entrance (`soj_sparse_p50_us`, median over loaded windows) | 14 → 38 µs (**+0.02**) | 14 → 26 µs (**+0.01**) |
| entrance, sparse flow sojourn p50, server entrance | 20 → 29 µs | 21 → 27 µs |
| wire: netem queue on path 0 (`p0netq50` = backlog / sent rate − configured delay) | **+2.8** | **+3.9** |
| wire: netem queue on path 1 (`p1netq50`; noise at this load, with negative medians) | −1.1 | +0.6 |
| receiver in-order hold (`hold_mean`, `[LAT]` wait sums / delivered symbols, cumulative, mostly bulk) | **+1.5** | **+0.4** |
| receiver `ax_p50` on path 0 (`p0ax50`) | −0.04 | +0.77 |
| hand-off bind (`p0hb` / `p1hb`) | ≈ 0 on both arms (≤ 1.1e-3) | ≈ 0 on both arms |
| entrance, bulk flow sojourn p50 (`entr_soj50`) | 2.5 → 8.1 (+5.6) | 2.5 → 7.5 (+5.0) |
| goodput (Mbit/s) | 28.2 → 49.7 (×1.76) | 28.3 → 53.3 (×1.89) |

Per pass, D4, residual = Δping − Δnetq0 − Δhold (ms):

| pass | 1 | 2 | 3 | 4 | 5 | 6 | mean |
|---|---|---|---|---|---|---|---|
| s1 (rate): Δping | +4.4 | +5.1 | +5.7 | +5.2 | +3.5 | +4.2 | +4.7 |
| s1: residual | +3.3 | +2.7 | +1.1 | −2.1 | +0.2 | −2.9 | +0.4 |
| s2 (none): Δping | +11.3 | +3.8 | +5.4 | +7.4 | +6.0 | +8.8 | +7.1 |
| s2: residual | +5.5 | +0.4 | +5.2 | +3.1 | +0.4 | +2.5 | +2.9 |

**Firm: the entrance stage does not delay the probe.**
- **The probe is what the sparse gauge measures.** `account(from_new, …)` puts each dequeue from the new list into `win.sparse` and each dequeue from the old list into `win.bulk` (`entrance.rs` :558-573). The `[ENTR]` `sparse` counter rises 57 → 207 over 30 s. That is 5 per second, the ping's 0.2 s interval.
- **The probe's wait is tens of µs.** It waits 14-38 µs at the client entrance and 20-29 µs at the server entrance. B adds at most 0.02 ms at either entrance.
- **The bulk flow's +5 ms sits in its own queue.** That is the design (`a_new_sparse_flow_is_served_before_the_backlog`).

**Indicative only: the rest is downstream.**
- **With a rate**, path 0's wire queue plus the order hold account for 4.3 of the +4.7 ms, leaving 0.4 ms.
- **Without a rate** they account for 4.3 of +7.1 ms, about 60 %. Path 0's `ax_p50` adds +0.8 ms there.
- **Ring-rl (n = 2) agrees.** It measured netem p0 0.9 → 4.1 ms and hold 15.1 → 16.3 ms.
- **The terms are not one population.** `hold_mean` is a cumulative mean over all symbols, so mostly bulk symbols, and netq is path 0 only. Per pass, the residual swings −2.9 to +5.5 ms.
- **What is left unattributed:** path 1's wire queue (its estimator is noise) and the kernel ring, which has no instrument (§2).

## 2. Code: what a sparse packet waits in before the flow queues

Path, kernel to engine (`tun/linux/mod.rs`, `tun/mod.rs`, `tun/entrance.rs`):
1. **The device qdisc.** `rpath0` runs `qdisc fq_codel` (`tun-link.txt`), so the kernel already serves sparse flows first there.
2. **The TUN ring.** Its size is `tx_queue_len`: 500 on M, 4096 on B. It is one FIFO for all flows, and its drops are the "TX dropped" counter.
3. **The reader.** It stamps `t_read = now_us()` at the fd read and calls `try_send` into the 4096-entry mpsc channel (a full channel counts in `chan_full`).
4. **The flow stage.** `read_packet` drains the whole channel into the per-flow queues before each dequeue, so the channel wait is inside the stage's sojourn.

What the gauges cover:
- `soj_sparse_*` covers new-list dequeues and `soj_bulk_*` / `entr_soj*` cover old-list dequeues.
- Both measure from `t_read`, so the qdisc and the TUN ring are outside them.

**Missing instrument: the TUN ring's wait, or its depth.** The ring is the only FIFO a sparse packet shares with the bulk flow before the per-flow queues.
- `ringq.sh` (ring-rl) samples the fq_codel qdisc backlog, not the ring. It did not run in this session: the cells show `ring_n` = 0 and `ring_*` = nan.
- M's 556-906 ring drops per pass show the reader falling 500 packets behind in bursts. On B the same bursts can queue in the 4096-packet ring ahead of the probe.
- That is where ring 4096 itself, not T, could add probe delay. It is the candidate for the unattributed 0.4 / 2.9 ms.
- To measure it: stamp the probe's send time, compare it with `t_read`, and give the result per flow class.

## 3. Consequence

**Verdict: wrong seat.** T does not reach the ping through its own queue. It reaches the ping only through the rate it lets the bulk flow carry.
- **T sets the carried rate on B.** The stage is B's only congestion signal: inner retransmits ≈ `[ENTR]` drops, and ring drops = 0.
- **A lower T trades along the same line.** It would move B back toward M: less goodput, less wire queue and hold.
- **The exchange rate on that line is 7.7 with a rate and 5.8 without.** For the M → B pair this is ln g / ln d = ln 1.761 / ln 1.076 and ln 1.886 / ln 1.115. It is the break-even δ: U accepts the trade only at δ at or below it.
- **At δ = 50 the trade LOSES, by U as declared.** For g = 1.76, U at δ = 50 accepts at most d = 1.761^(1/50) = 1.0114, which is +0.70 ms on 61.9 ms.
- **The cost is not the target.** It is carrying ×1.76-1.89 the traffic through the shared wire queue and hold.

No form closes without the owner declaring δ at the Realtime point.

## 4. Side result

This was computed before the course correction. The derivation of a new T is withheld; the T5 sim and the paper's utilisation relation both miss the VM (Finding T1).
- **The paper's fluid CUBIC relation (§6.9).** At x = T/R = 0, u'(0) = u(0) for any window profile, so the elasticity (1 + x)·u'/u equals 1 there. That is Kleinrock's power point, δ = 1.
- **When a standing queue pays.** Write P0 for the probe's base delay and c for the probe's total ping per unit of standing sojourn. A positive standing queue then pays only for δ < P0/(c·R).
- **The measured c.** c ≈ 0.84 on this M → B pair (+4.7 ms of ping per +5.6 ms of bulk sojourn), and 0.08-0.38 on the paper's Auto sweep.
- **Where that puts the bound.** P0/(c·R) = 1.2-7.9, below 50 in every reading. That is consistent with §3.
- Numbers: `evidence/entr-u/u.py`, kept because this note cites it.

This task created no containers, volumes or worktrees, and used no VM.
