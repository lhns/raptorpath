# Below-floor HOLD at c8-100, Stage A: what the arrivals are

Read-only diagnosis. Logs: `vmb1-logs/s3-done/run/sa/diag-ld` (60 Stage A rows). Code at S2 `150020e1` unless noted.

Scripts (scratchpad):
- `bfsrc.py`: source/coded split per row;
- `bfdiag.py`: per-row ledger;
- `pp.py`: per-path split;
- `bftl.py`: per-tick timeline.

## Plain answer

- **The counter is the decoder's floor-refusal count.** It counts two kinds of arrival:
  - a source symbol below the decoder floor;
  - a repair whose whole span is at or below the floor.
  The floor is 401 seqs behind the receiver's in-order point (2·W_cap + 1, about 40 ms of stream at c8). Every counted arrival is useless when it lands.
- **At c8, S2's below-floor arrivals are mostly coded repair.**
  - **Coded:** 28–43 k per row, median 40.7 k, 86 % of the count.
  - **Source:** 5.4–8.1 k, median 6.2 k.
  - **Share of S2's coded symbols:** 22–35 %, median 32 %.
  - **Method.** Below-floor sources are counted exactly from the `[RFA]` arrival identity. On B0 and S1 it returns the whole below-floor count as source to within 6 per c8 row.
- **The coded part is proactive trailing-span repair placed on the slow leg.**
  - pslot is 99 % of cod, and the span is set by the newest seq, never by a hole.
  - The reliable placement law sends 68 % of all correction symbols to p1, the 20 Mbit c3 leg.
  - p1 is then about 78 % correction traffic, and its RTT climbs to 1–2.5 s.
  - A fast-leg repair cannot land below the floor (FIFO). So the coded below-floor arrivals are slow-leg repairs, about half of p1's coded symbols. This attribution is inferred, not gauged.
- **Neither the placement nor the inert slow-leg traffic is new.**
  - B0 and S1 put the same ~85 k correction symbols on p1, carrying taper copies.
  - Their 92 k below-floor arrivals are all source, about equal to the source corrections they sent on p1 (~85 k copies + ~8.5 k resends).
  - S06 changed what the slots carry, not where they go. A trailing span is newer than a copy of the oldest unacked seq, so fewer of them land inert: 47 k against 92 k.
- **c2 is clear, and its below-floor arrivals are all source.**
  - The identity gives a coded part of 0 (−118 to 0) on all 12 S2 rows.
  - It is the registration's own mechanism: a NACK resend that lands after a decode has closed its hole. bf = 0.87–0.92 × (fill_coded − preempt_src).
  - It is larger than predicted (about 9 k against 5 k) because S2 decodes about 11 k holes per row.
- **The registration's picture is wrong in three places:**
  - **"Copies may still reach the receiver by another path."** At c8 the excess is coded repair, not copies.
  - **The low `dup_src`.** It is not evidence either way: both duplicate gauges are blind below the floor.
  - **H-B as the yardstick.** H-B is the Bulk hint, with no proactive slots at all (rr = 0). It cannot be compared with Auto's slot traffic.
- **Verdict: class (a), a placement question, high confidence.**
  - It is not class (b): the coded part is not aimed at holes.
  - It is not an S06 defect: the same leg carried the same volume, inert, on B0 and S1.
  - Clear it with a defect node and a bounding test.
- **CPU: waste does not explain c2's cost.**
  - At c2 essentially no coded symbol lands below the floor. The client cost tracks the encode count, about 77 µs of client CPU per extra coded symbol at c2 and 46 µs at c8.
  - At c8 about a third of the extra encode work, about 3 of 9.6 CPU-s/GB, goes on equations that arrive inert.
  - The brief's figures need correcting: **c2 server is +8.2 %, not +16–21 %.** Only c2 client (+15.6 %) and c8 client (+20.9 %) are in that band, and c8 server is +0.9 %.

## 1. What the counter counts

All lines are `raptorpath/src/fec/unified.rs` at 150020e1 unless noted.

- **:475-477, the source arm.** `if !symbol.is_repair && symbol.block_id < self.floor { self.below_floor += 1; return vec![]; }` sits in `add_symbol`, before any dedup. A duplicate copy below the floor counts.
- **:423-427, the repair arm.** `if anchor.saturating_add(width) <= self.floor { self.below_floor += 1; self.repairs_seen.remove(&key); return vec![]; }`.
  - It runs after the repair dedup (:385-394) and after `repairs_fed += 1` (:412).
  - So it costs the receiver no GF work. It does count in `rep_redundant` = `repairs_fed − repairs_useful` (`receiver.rs:1937-1945`).
- **The floor.** `advance` (:487) raises the floor to `prune_before`:
  - `prune_before = decode_inert_floor(next_expected, recv_win_cap) = next_expected − 1 − 2·recv_win_cap` (`net/receiver.rs:666-672`, `:2238-2239`);
  - it is evaluated at every receive wait;
  - `wcap=200` on every row.
- **Printing.** It is a plain cumulative u64, printed by `diag_stats` (:562-572) inside `[RDIAG]` every ≥ 500 ms (`receiver.rs:1115-1124`). It is monotone on all 60 rows, so "max over `[RDIAG]`" is the last value.
- **H-B's binary counted repairs too.** The repair arm came in `285cfe56` (2026-10-28), an ancestor of H-B's binary `d9dd18dd` (`docs/l1-raw/s51b/c2/BINSHA.txt`).

## 2. Source or coded

**`dup_src` and `[C8CONV-R] dup` are blind below the floor.**

- Both dedup sets are pruned at `prune_before`: `received_seqs.prune_below` at `receiver.rs:671` and `src_seen.prune_below` in `advance`.
- `SeqBits::contains` returns false below its base (`net/seq_bits.rs`, `contains`).
- So a below-floor source copy is classified `fill_src` (overdue, never seen), not `dup_src` (`report.rs` `classify_recv_repair`). `c8r_dup` (`receiver.rs:1366-1372`) misses it as well.
- This is documented at `docs/fec-arq-model.md:1726-1730`.
- S1 c8 shows it: `fill_src` is about 125 k on S1 against about 27 k on S2.

**The exact split comes from the `[RFA]` identity.**

- `src_n` counts every source arrival, refused ones included. `record_recv_source` runs after `add_symbol` whatever it returned (`receiver.rs:1407-1410`, `report.rs:496-498`).
- At ρ = 1 nothing is abandoned (`aban_n=0`, `late_after_aban=0`). Each of the N sent seqs is therefore first resolved exactly once: by decode (`fill_coded`) or by a first source arrival.
- Every later source arrival is `dup_src` or `preempt_src` above the floor, or a below-floor refusal. So:

  `bf_src = src_n − (N − fill_coded) − dup_src − preempt_src`, and `bf_coded = bf − bf_src`.

  N is the sender's `cum=` source count (507 616). The last `[RFA]` is the end-of-run one: its `fill_coded` matches `[SUCC] final=1 rep_n` to within 0.3 %.

**The identity is validated on rows where the answer is known.** B0 and S1 c8 carry about 2 k coded symbols in total.

| cell, seat | bf median | bf_src median | bf_coded per row | bf_coded / cod |
|---|---|---|---|---|
| c8 B0 | 92 019 | 92 019 | −2 to 0 | 0 |
| c8 S1 | 92 032 | 92 032 | 0 to 6 | 0 |
| c2 B0 / S1 | 55.5 k / 58.0 k | about bf | −707 to 0 | ≤ 1.7 % (identity error) |
| **c2 S2** | **8 842** | **8 900** | **−118 to 0** | **0** |
| **c8 S2** | **47 145** | **6 246 (5 395–8 063)** | **28 064–43 293 (median 40 696)** | **0.32 (0.22–0.35)** |

- **c2 S2 is all source, structurally and in the data.**
  - **Structure.** c2 is one FIFO path (netem with `rate` does not reorder, `tools/l1/lib.sh:174-178`), and Δ = 1 on every `[SPAN]` tick. A proactive repair over `[end−A*, end)` with `end = newest` arrives behind all its members, so next_expected ≤ end + 1 when it lands. It can never be 401 below.
  - **Data.** bf / (fill_coded − preempt_src) = 0.87–0.92 on all 12 rows. The below-floor arrivals are late NACK resends of decode-closed holes, which is the registration's §4.2 mechanism.
- **The c8 coded part is proactive.** pslot is 99 % of cod (s42r1: 123 202 of 124 465). The span is `[max(ws, end−A*), end)` with `end = we + 1 − Δ`, Δ = 1 and A* about 200–220 (`net/emit_source.rs:753-786`). It is set by the newest seq, not by a hole.
- **The c8 source part is not split.** It is 6.2 k, about 0.45 × (fill_coded − preempt_src), against about 0.9 × at c2. It is a mix of late resends after a decode close and late p1 first copies of seqs already closed on p0.

## 3. Which legs

No gauge splits `below_floor` by path. The split here is inferred from the sender's per-path ledger and the FIFO argument.

- **The sender's ledger closes.** `dgq hand − sp` = `cod + retx` per row (s42r1: 134 982 against 134 923). Per path, correction symbols = `hand − sp − retx sent-on`, with `fp/on` giving the retx sent on each path. On c8:

  | seat | p0 (c2 leg) | p1 (c3 leg) | p1 share |
  |---|---|---|---|
  | B0 | 38.7 k | 84.9 k | 0.68 |
  | S1 | 39.0 k | 84.9 k | 0.68 |
  | S2 | 41.1 k | 82.6 k | 0.67 |

  Placement is identical across the three seats. It is the reliable branch, `sched.place_symbol(true, &covered)`, with the ρ_fate penalty against the paths carrying the covered sources (`emit_source.rs:788-805`). About 97 % of sources ride p0 (`sp` about 490 k against about 17 k), so corrections go to p1.
- **p1 is mostly correction traffic.** About 78 % of what p1 carries is correction symbols (85 k of 109 k). Its sender RTT goes from 153 ms at t = 0.3 s to 0.9 s at about 11.5 s, then 1.4–2.5 s for most of the run (s42r1); p0 is at 100–480 ms.
- **p0 repairs cannot land below the floor.** By FIFO, a p0 repair arrives before anything sent after it on either leg, so its trailing span cannot sit 401 below the in-order point. The coded below-floor arrivals are therefore p1 repairs: 40.7 k of p1's about 82.6 k coded symbols, about 49 % (34–51 % per row).
- **S1: the 92 k below-floor arrivals are all source** (section 2). That is about equal to S1's p1 source corrections, ~85 k taper copies + ~8.5 k resends = 93.4 k. Some p0 copies may also be inert, so the split of S1's count between legs is unknown.
- **Duplicates above the floor** (`[C8CONV-R] dup`) on S2 are small: p0 344–2 692, p1 1 593–2 705.

## 4. When

- **It is cumulative and monotone** (section 1).
- **It is steady, not tail** (`bftl.py`, all 12 c8 S2 rows):
  - near 0 until about 12–13 s (s42r1: bf = 687 at 136 k sources);
  - the onset comes about 1–2 s after the coded rate steps up about fourfold (from about 0.6–0.9 k to about 2.4 k repair arrivals per second), while p1's RTT climbs past about 0.9 s;
  - no single RTT threshold is claimed;
  - after onset, about 0.5–0.8 below-floor arrivals per coded arrival, tick on tick;
  - 85–91 % of the final count has accrued by 90 % of source arrivals, and only 1–3 % in the last 1 %.
- **The gaps are frontier stalls.** After onset, 86 ticks accrue nothing. On those ticks the floor advanced by a median of 72 seqs per 0.5 s, against 3 904 on accruing ticks. While a hole holds the in-order point, p1's repairs are live. Once it moves, they land below the floor.
- **c2 S2** is uniform at about 0.09 per coded arrival, with 50 % of the count at 50 % of sources. That is resends spread evenly through the run.

## 5. Is H-B comparable

The cell and size match. The hint and the traffic do not.

- **What H-B is.** It is the named Bulk hint (`docs/derivations/s51-design.md:67`: "H-B | bulk | unset | 1 | named Bulk"). rr = 0 on 100 % of ticks (`liveness-audit.md:249`).
- **What matches.** Same cell: c8 = c2+c3 dual, 600 MB, ρ = 1, 6 rows (`liveness-audit.md:6`).
- **Its traffic.** `docs/l1-raw/s51b/recopy/acct-c8.txt` HB row: cod/src 0.0056 (about 2.8 k coded, the NACK margin), taper 0, retx/src 0.029, belowfl 122.
- **Consequence.** With no proactive slots, nothing proactive can ride the slow leg, so its 122 bounds only the reactive channel.
- **The comparable Auto rows** in the same file (HA, NA, AM, AP) read 90–93 k, which equals S1 here.

## 6. Verdict class

**(a): repair arriving late on a slow leg. Confidence: high.**

- **The majority is coded.** This is measured by an identity that returns 0 coded on all 18 B0/S1 c8 rows.
- **It is proactive.** pslot is 99 % of cod, and the span is set by the newest seq.
- **It must be on p1**, by the FIFO argument.
- **It predates S06.** B0 and S1 send the same volume to p1, and their below-floor count is the same order as their p1 source corrections.
- **It is not (b).** The coded part is not aimed at holes.

The source remainder (6.2 k at c8, all of c2's 8.8 k) is resends arriving after a decode close (audit 1.iii), plus at c8 late p1 first copies. Both are known behaviour.

**What clears the hold:**

- **A defect node.** The reliable placement law (`emit_source.rs:788-805`) sends about 68 % of c8's correction symbols to a leg whose delivery lag far exceeds the decoder's 2·W_cap retention horizon. On S2 about half of them arrive inert, 22–35 % of all coded symbols. On B0/S1 the same slots carried copies, and the below-floor count was the same order as the p1 copies.
- **A bounding test** on the identity's split, with the owner to pick the constants:
  - c8 Auto: `bf_coded / cod ≤ 0.45` (observed 0.22–0.35);
  - c2 Auto: `bf_coded ≤ cod − pslot` (observed ≤ 0).
- **A per-path below-floor print.** It would turn section 3's inference into a gauge. The arrival path is known at the site (`receiver.rs:1366`).
- **Out of S06's scope, needing its own guard:** a placement-side fix, through the leg-choice or wdiv work (`place-wdiv`) or a lag-aware cut on the slow leg.

**What is less sure:**

- that the coded below-floor arrivals are on p1 (inferred from the per-path ledger and FIFO; no per-path gauge);
- the composition of c8's 6.2 k source part;
- the identity's error, which is ≤ 0.7 k on c2 rows (slightly negative coded) and ≤ 6 on c8 B0/S1 rows.

## 7. CPU

From `run/sa/score.txt`, per 600 MB row. CPU is in seconds per GB: `cpu_cli` is CPU-seconds (`tools/l1/emitscope_parse.py:114`), divided by GB at `s67_score.py:551`.

| cell | cli S1 → S2 | srv S1 → S2 | coded S1 → S2 | copies S1 → S2 |
|---|---|---|---|---|
| c2 | 44.55 → 51.52 (+15.6 %) | 47.83 → 51.73 (+8.2 %) | 41.0 k → 95.5 k | 59.2 k → 0 |
| c8 | 45.82 → 55.38 (+20.9 %) | 55.86 → 56.38 (+0.9 %) | 2.0 k → 126.2 k | 122.8 k → 0 |

- **Below-floor share of S2's coded symbols:**
  - **c2: about 0.** The first estimate of 9 % counted the source resends as coded.
  - **c8: 32 % at the median (22–35 %).** The first estimate of 37 % was the upper bound bf / cod.
- **The client cost follows the encode count.**
  - Extra client CPU per extra coded symbol is about 77 µs at c2 (6.97 CPU-s/GB over about 91 k extra encodes per GB) and about 46 µs at c8 (9.56 over about 207 k).
  - That is the same order, consistent with one GF(256) encode over a span of about 200 × 1 200 B.
  - So at c2 the cost is the number of encodes, and waste below the floor explains none of it.
  - At c8 about 32 % of the extra encodes, about 3.1 of 9.6 CPU-s/GB, are spent on equations that arrive inert.
- **Below-floor repairs cost the server nothing.** They return before any GF work (`unified.rs:423-427`). c2's +8.2 % on the server is GE work on 2.3× as many repairs fed.
- **The broader waste figure is `rep_redundant` / `rep_n`.** It is 0.87–0.88 at c2 and 0.78–0.85 at c8 on S2, against 0.85 and 0.53 on S1. Most repair is rank-redundant whether or not it lands below the floor. That is the repair rate r itself (`rate-overprovision-verdict`), not S06.
