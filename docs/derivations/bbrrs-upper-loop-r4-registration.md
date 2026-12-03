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

## 7. Result (2026-12-03, scored as registered)

Scores: `bbrrs-upper-loop-r4-score.txt` (`python -I tools/bbrgp/score5.py co.log`, round-4
mode, rc 0). Items 1, 3 and 5 are read from the run's own test output and the diff.

**No candidate passes.**

| item | ub_rep | ub_mirror | ub_noa |
|---|---|---|---|
| 1 red tests | PASS | PASS | **FAIL** (seed 2 loss on) |
| 2 owd ≤ default | **FAIL** 1 row (5 4 20 on) | **FAIL** 1 row (5 4 20 on) | PASS |
| 3 collapse | PASS | PASS | **FAIL** (hold fail, R2b 0.2571) |
| 4 window bound (2) | **FAIL** 20 rows | **FAIL** 33 rows | **FAIL** 24 rows |
| 5 no new constant | PASS | PASS | PASS |
| 6 clean paths | **FAIL** 6 rows | **FAIL** 6 rows | **FAIL** all 10 rows |

1. **Red tests.** Planted floor fill/f 0.9997 for all three (bind 1.000; default 0.8026).
   Seed 2 and seed 23 with loss on, all epochs ≥ 0.98 of the payload ceiling: ub_rep and
   ub_mirror pass both. ub_noa passes seed 23 and fails seed 2 (e[2.00,10.01] fill/f
   0.9796, e[10.04,22.14] 0.9159). The EPOCH test prints no separate witness line; its
   ge_drops (7 629–7 972 for the candidates) show the loss path ran.
2. From the score file: ub_rep and ub_mirror exceed default's owd in 5 4 20 on (18.34 and
   18.75 vs 18.05 ms).
3. **Collapse.** COLLAPSE (c1 stale stamps): ub_rep and ub_mirror hold PASS with R2b 0;
   ub_noa collapses (share(W<BDP) 1.0, hold fail, R2b 0.2571). STALEC2, planted and not:
   share 0 for all three, b̂/link 1.066 (ub_rep), 1.067 (ub_mirror), 1.074 (ub_noa), all
   ≤ 1.1. For ub_rep and ub_mirror the stale-stamp counter (`witness=`) reads 0, and the
   registered witnesses hold: 28 burst drops, 40 stale events, bind[3,5] 0 → 1 when
   planted. The `transport::` suites: 61 passed, 2 failed, the two `rcvbuf` socket tests
   (environment, as registered).
4. From the score file. All three fail in all 10 rows where W_or's k = 1.0, and beyond:
   ub_rep 20 rows (worst 5 4 20 off, last-epoch W/W_or 1.500 vs bound 1.379), ub_mirror 33,
   ub_noa 24. No row read UNREAD.
5. The round-4 diff (294efac7) adds the `ub_noa` switch (`target = term` instead of
   `term + a`) and test-only gauges; no constant. ub_rep and ub_mirror are unchanged.
6. From the score file. ub_rep and ub_mirror fail the four loss-on j = 0 rows at d 5 and
   20 ms (goodput 1.9–2.5 % below default at 100 Mbit/s) and both 1 Gbit/s rows. The 1 Gbit/s
   loss-off row fails by 976.814 vs 976.816 Mbit/s: a fail as registered, although §6 called
   it pass. ub_noa fails all 10 rows with goodput collapse (42.6 vs 976.8 Mbit/s at 1 Gbit/s
   loss off).

**Predictions (§6).**
- *§1, A is redundant in `cc_sim` (derived law W = b̂·R̂, run as ub_noa):* **refuted.**
  ub_noa reaches oracle parity in 9/46 rows, collapses at c1 and fails all 10 j = 0 rows.
- *No candidate passes all six items:* **held.**
- *Item 6:* **partly.** It fails for all three at loss on in the 100 Mbit/s j = 0 rows, as
  predicted. The deficit is 1.9–2.5 % (ub_rep, ub_mirror), not 0.2–1 %. Loss off, ub_rep
  and ub_mirror read −0.0002 % to +0.23 % against default's goodput. The prediction is
  scored on its call, "≥ default … called pass": the 1 Gbit/s row is below default, so
  the call failed. (Read as "|difference| ≤ 0.05 %", it would also fail, at +0.093 %,
  +0.164 % and +0.231 %.) ub_noa fails ≥ 1 loss-off row: held (it fails all five).
- *Item 4:* **partly.** ub_rep and ub_mirror fail in rows with k = 1.0 (all 10), and ub_noa
  fails in the same rows: held. `bl` reads 1.019–1.150, against the predicted 1.02–1.07.
  `bl` divides the wire-byte b̂ by the payload rate (f = 0.977), so an honest b̂ reads
  1.0235. On the wire, b̂ is −0.4 % to +12.4 % above L, and at j = 0 b̂/L_wire is
  0.998–1.003 (ub_rep) and 0.996–1.003 (ub_mirror). ã is 0.008–0.025 at j = 0 and
  100 Mbit/s for both (predicted 0.02–0.03). In the round-3 rows it is 0.107–0.379
  (ub_rep) and 0.097–0.373 (ub_mirror), against the predicted 0.15–0.35.
- *Items 1, 2, 3, 5:* **partly.** ub_rep and ub_mirror pass 1, 3 and 5: held. ub_mirror fails 2:
  held (ub_rep fails it too, which was not predicted). ub_noa passes 5 and passes 1 with
  loss off: held. ub_noa passes 3: **failed** (it collapses at c1). The loss-on red tests
  for ub_noa failing on at least one: held, but seed 2 reads 0.9159, outside the predicted
  0.97–0.99.
- *c1 rows:* **held.** Default min fill/f 0.9998. ub_rep W 270 787 and 274 044 B
  (1.08–1.10 × 250 kB), owd 1.08 and 1.07 vs 3.18 and 3.08 ms, and goodput below default
  with loss on (967.9 vs 976.8).
- *Fresh seeds reproduce round 3:* **partly.** ub_rep min fill/f (epochs ≥ 5 s) ≥ 0.98 in all
  20 round-3 rows (min 0.9918): held. owd is 0.591–1.016 × default, not 0.59–0.99 (5 4 20 on
  is above default).

**Beside acceptance.**
- Round 3's 1.5 × W_or line (round 3's item 4; the window bound was changed after round
  3 to (2), derived in §2 and registered before this run): exceeded once each by ub_rep and
  ub_mirror, in 5 4 20 off (last-epoch W/W_or 1.500 and 1.576). ub_noa holds it.
- Oracle parity (min fill/f ≥ 0.98 on epochs ≥ 5 s): ub_rep 42/46, ub_mirror 41/46, ub_noa 9/46.
- Min goodput and the ratchet gauges (ratW, ratR) per row are in the score file.

**Stopping rule.** The registration has no stopping rule (there is no §9). None is
invented here, and §7 proposes no further round.

**Run record.** Seeds 33..=64, 46 rows × 9 variants (4 laws + 5 oracle k) = 13 248 runs.
Every run appears exactly once, and every row × variant has 32. The first run (container
`dc-ub6`, source = bbrrs-std6 at 6f2199a7) lost its output. At 16:40 local, Docker's file
share dropped the handle of the bind-mounted `co.log`. The process went on writing into
the unlinked inode, so only the first 317 CO lines (all c1 rows) survived, all complete.
That run was stopped. A harness-only commit (da966d8a, `BBRGP_SKIP`: job selection only,
no cell, seed, variant, duration or statistic changed) resumed the other 12 931 jobs in
`dc-ub6r`, writing to container-local disk. The scored log is the 317 surviving lines
followed by the resume's lines: same simulator code, only job selection differs. The
coordinator accepted the merge. The resume took 22 280 s (6.2 h) wall on 18 threads,
slowed by host contention from other containers. The vCPU does not expose `pclmulqdq`, so
ring ran software AES-GCM (vpaes, `gcm_mul64_nohw`), which was about 75 % of the sampled
stacks.

Committed with this section:
- `bbrrs-upper-loop-r4-readouts.txt`: the FLOOR, EPOCH, COLLAPSE and STALEC2 lines and the
  suite result, verbatim from the run's log (items 1 and 3).
- `bbrrs-upper-loop-r4-co.log.gz`: the scored log.
- The log's sha256:
  `5483199b8d24cd4cb0fd35f4977cabefd715a9106c06cf266d46705025a086f7`.

## 8. What this says (post hoc, not registered)

**Laws.**
- ub_rep and ub_mirror reach oracle parity in 42/46 and 41/46 rows. Their misses are the
  loss-on j = 0 rows (and, for ub_mirror, 5 4 20 off), so they do not fill everywhere.
- With jitter, their owd is 1.05–1.79 × the oracle's (ub_rep, median 1.30).
- ub_rep fails the bound in all 10 rows where k = 1.0 and in 10 of the 32 where k = 1.1.
- ub_noa's b̂ itself collapses: `bl` is 0.02–0.93 in 9 of the 10 j = 0 rows (5 0 20 off
  reads 1.010). The likely reason is that W = b̂·R̂ has no restoring force: a low W
  delivers less, which lowers b̂, which lowers W.
- ub_rep's clean-path margin, ã = 0.8–2.8 % (about 10 % at d 5 ms, 20 Mbit/s), has no
  derivation.

**Loss and item 6.**
- The loss-on deficit is consistent with GE loss applied before the bottleneck
  (`cc_sim.rs` 509–522 drops at the sender's output, stationary bad share
  0.013/0.513 = 2.53 %). That is not the in-flight accounting §6 assumed.
- The oracle itself fails item 6 at W_or in 4 of the 5 loss-on j = 0 rows. In 5 0 20 on,
  only k = 2.0 reaches default's goodput, so items 4 and 6 cannot both be met by a
  constant window there.
- Item 2's one failure (5 4 20 on) is against a default that idles in that row (min fill
  0.72).

**Positive result.** On fresh seeds, default drops below 0.98 fill in 10 rows (0.25–0.83).
ub_rep holds ≥ 0.9918 in all 20 round-3 rows.

**The window bound is a degenerate measurement** (MEASUREMENT DISCIPLINE 18; a ledger
verdict is owed).
- W/(W_or(1 + ã)) equals (b̂/L_payload)(R̂/R_ref)/k to within −2.6 % to +0.9 % on the
  score file's rounded row medians, so the bound is blind to A.
- W_or's k = 1.0 is 2.3 % below the wire BDP (f = 0.977). The k = 1.0 rows under-fill: the
  oracle delivers 0.7–1.9 % less there than at k = 1.1.
- Every ub_rep miss lies inside one 10 % grid step (excess 1.008–1.088).
- With b̂ = L_wire, ub_rep still exceeds the bound in 9 rows, by ≤ 3.1 %.
- ub_mirror's failure is real: R̂ reaches 1.13 R_ref, and it exceeds the bound in 13 rows
  with an honest b̂.

**Decision: parked, no round 5.** The family reopens only if all of these hold:
- in-vivo c2 loss material, or a promotion, needs it;
- the paper derives the loss headroom and the closed-loop margin;
- the acceptance is shown to be satisfiable by the oracle and carries a stopping rule.
