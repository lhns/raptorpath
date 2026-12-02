# bbr_rs window hole, round 4: fresh seeds, clean paths and the A term — registration (2026-12-02, before any run)

Node `cc-fix-bbrrs-loaded-floor`. Simulator only (`cc_sim`), branch `bbrrs-std6` from
`bbrrs-std5` (9d8b8807). Round 3 (`bbrrs-upper-loop-registration.md`) ended in no pass:
`ub_rep` failed item 4 (W ≤ 1.5 × W_or) in one row at 1.5014, ruled a FAIL by the
coordinator as registered. This round re-tests `ub_rep` and `ub_mirror` **unchanged** on
fresh seeds and on clean paths, derives the A term and the window bound before any run,
and adds one candidate that changes A.

## 1. What A is, and whether it belongs in the bound

**The requirement, from first principles.** Take a window-limited sender on a FIFO
bottleneck of rate L, clocked by ACKs. When the ACK that covers packet k is processed,
the sender releases the packet W bytes later in the sequence. The link stays busy iff that
packet reaches the bottleneck before the bottleneck has drained every byte before it, i.e.

    W ≥ L·ρ_k   for every packet k,   so   W ≥ L·max_k ρ_k                     (1)

where ρ_k is k's loop: send, bottleneck with an empty queue, propagation, the receiver's
ACK delay, the return path, the sender's processing (r_e in paper §8.4 is exactly this
sample: "the over-read is the real loop"). (1) has **no separate A term**: every ACK delay,
including the silence of an aggregated ACK, is part of some ρ_k.

**Where A comes from.** v1's window is g·b̂·m̂ + A, with A = `extra_acked`, the windowed
max of ACKed bytes beyond b̂·Δt (Linux `tcp_bbr.c`, `bbr_ack_aggregation_cwnd` and
`bbr_update_ack_aggregation`, "to keep sending during inter-ACK silences";
draft-cardwell-iccrg-bbr-congestion-control, BBR.extra_acked). The port's A (paper §8.4
table: "the port's ack-aggregation term") is the same quantity. A is the correction a
**minimum**-based loop needs: m̂ excludes ACK delay by construction, so the delay must be
added back. Its provenance is "slack the sender has evidence for", not a term of (1).

**With R̂ = a maximum of r_e**, the ACK delays of the drained round's packets are already
inside R̂. A then belongs in the bound only for aggregation present under load and absent
in the drained round (receiver GRO or ACK decimation growing with rate; host batching).
- **In `cc_sim`:** quinn ACKs every second ack-eliciting packet at any load, and the sim has
  no GRO or host delay. So the drained round's ACK pattern is the loaded one, and A is
  predicted redundant. The sweep (§13 of the diagnosis) shows A/b̂ growing with j (0.26 →
  8.9 ms at d = 20, 100M): in this sim A measures jitter bunching (the burst after a
  downward delay swing), which a max over the round already covers.
- **In vivo** the drained round is sparse and GRO batching grows with load, so the round can
  miss aggregation A would see. The sim cannot test that.

**Derived law:** W = b̂·R̂, A dropped (`ub_noa`, third candidate below). `ub_rep`
(b̂·R̂ + A) is kept unchanged as the conservative form for in-vivo aggregation the round
does not see. R̂ is a sample maximum and under-reads the population maximum by sampling
error; that is an estimator limit, not a reason for A, and is not compensated.

## 2. The window bound (acceptance item 4), derived

Item 4's purpose is "no standing-queue ratchet": the queue must not feed the window. Each
law's honest value is its formula evaluated with honest inputs. The oracle's first
filling window W_or = k·L·R_ref is the measured stand-in for L·max ρ (to one 10 % grid
step). So, per law:

    ub_rep, ub_mirror:  W ≤ W_or · (1 + ã),   ã = A / (b̂·R̂)                  (2a)
    ub_noa:             W ≤ W_or                                               (2b)

ã is measured per run (the `ar=` gauge: median over ProbeBw samples at t ≥ 2 s of
A/(b̂·R̂)); the row's ã is the median over its runs. Checked on the row median of the run
medians of W, and of the last-epoch W. No constant: (2a) is the law divided by its own
honest loop term. A fixed 1.5 is not what the derivation gives and is reported only as a
separate line (round 3's item 4, for continuity).

Known slack in (2): b̂ is a max filter of rate samples and can sit above L (the `bl=`
gauge, b̂ / payload link rate, is printed per run); a b̂ over-read of x % moves W by x % with
no queue fed back. That is read in the gauges if (2) fails; the bound is not loosened for it.

## 3. Candidates (no re-tuning)

| name | law (ProbeBw) | R̂ | Drain round held |
|---|---|---|---|
| `ub_rep` | min(b̂·R̂ + A, W + a) | max r_e of the drained round (packets past P_d) | yes |
| `ub_mirror` | min(b̂·R̂ + A, W + a) | 2·mean − min of the same samples | yes |
| `ub_noa` (new, A changed) | min(b̂·R̂, W + a) | as ub_rep | yes |

Code: bbrrs-std5's switches (936986ea, amendment 1 at 72b1adbc) plus `ub_noa` and the
gauges `aob=` (median A/b̂, ms), `ar=` (median A/(b̂·R̂)), `bl=` (median b̂ / payload link
rate), all `#[cfg(test)]`. `default` is reproduced in the same binary.

## 4. Cells, seeds, statistic

- **Seeds 33..=64** (fresh, 32), every variant and the oracle.
- **Cells:** d = 5 ms, j ∈ {0, 0.5, 1, 2, 3, 4}; d = 20 ms, j ∈ {0, 2, 4, 8, 12}; each at 20
  and 100 Mbit/s. **c1-type:** d = 1 ms, j = 0, 1 Gbit/s (BDP 250 kB, about 190 packets).
  Limit 1000, bulk, 32 s, GE loss off and on (p 1.3 %, r 50 %) everywhere: 23 cells ×
  2 = **46 rows**, 10 of them at j = 0.
- **Oracle:** `const_w`, k ∈ {1.0, 1.1, 1.25, 1.5, 2.0}, R_ref = 2(d + j), same seeds.
  W_or = the first k whose min epoch fill/f over epochs ≥ 5 s is ≥ 0.98 (round 3's rule). A
  row where no k passes reads item 4 UNREAD (reported, counted as not passed).
- **Statistics** as round 3 (`tools/bbrgp/score5.py`, extended for the new rows and items):
  min epoch fill/f (all epochs ≥ 0.5 s at t ≥ 2 s, and epochs ≥ 5 s), mean and min
  goodput, median owd and W (median over runs of the run median), last-epoch W, gauges.

## 5. Acceptance (per candidate; all must hold)

1. **Red tests unchanged:** planted floor, seed 2 loss on, seed 23 loss on; fill/f ≥ 0.98
   with their witnesses.
2. **owd ≤ default** (row median) in every one of the 46 rows.
3. **Collapse:** c1 stale stamps hold PASS and R2b 0; STALEC2 share ≤ 0.05 and b̂ ≤ 1.1 ×
   link, planted and not. The `cc_sim` and `bbr_rs` suites green (the two `rcvbuf` socket
   tests fail in the container for want of an 8 MB `SO_RCVBUF`; environment, as in round 3).
4. **Window bound (2)** in every row: row median W and row median last-epoch W
   ≤ W_or·(1 + ã) (`ub_rep`, `ub_mirror`) or ≤ W_or (`ub_noa`).
5. **No new constant** without provenance (checked against the diff).
6. **Clean paths cost nothing:** in each of the 10 j = 0 rows, mean goodput ≥ default's mean
   goodput, and median owd ≤ default's.

Scored beside acceptance, not part of it: oracle parity (min fill/f ≥ 0.98 per row), min
goodput, round 3's 1.5 × W_or line, the ratchet gauges (last/second epoch W and R̂).

## 6. Predictions (scored separately; the verdict is read from the data)

Numbers from the sweep (sweep.txt, default): at j = 0, A/b̂ = 0.34 ms (d 5, 100M), 1.1–1.6
ms (20M), 0.26 ms (d 20, 100M); default W ≈ 2.1 × L·2d.

- **No candidate passes all six items.**
- **Item 6 fails for all three candidates at loss on**, in at least the 100 Mbit/s j = 0
  rows: at j = 0 the loop is constant, R̂ ≈ 2d + serialisation, so W ≈ 1.03 × L·ρ (ub_rep)
  or 1.0 × (ub_noa), while the oracle needed k = 1.1 with loss on in every round-3 row
  (in-flight bytes of lost packets until they are declared lost). Predicted goodput deficit
  0.2–1 % against default's 2.1 BDP. With loss off, ub_rep and ub_mirror ≥ default within
  0.05 % (pass or fail by noise; called pass), ub_noa fails in ≥ 1 row.
- **Item 4:** ub_rep and ub_mirror fail in ≥ 1 row where W_or's k = 1.0, because b̂ reads
  2–7 % above L (`bl` 1.02–1.07) and (2a) carries no b̂ allowance; ub_noa fails (2b) in
  the same rows. ã ≈ 0.02–0.03 at j = 0 and 100M, 0.15–0.35 in the round-3 rows.
- **Items 1, 2, 3, 5:** ub_rep and ub_mirror pass 1, 3, 5 (as round 3); ub_mirror fails 2
  in ≥ 1 row again. ub_noa passes 3 and 5, and 1 with loss off; the two loss-on red
  tests (seeds 2, 23) read fill/f 0.97–0.99 for ub_noa (pass/fail by a hair; called
  fail on at least one).
- **c1 rows:** default fills (min fill/f ≥ 0.98); ub_rep's W ≈ 1.05–1.1 BDP, median owd
  below default's; goodput below default with loss on.
- **Fresh seeds reproduce round 3** in the round-3 rows: ub_rep min fill/f (epochs ≥ 5 s)
  ≥ 0.98 in all 20, owd 0.59–0.99 × default.
