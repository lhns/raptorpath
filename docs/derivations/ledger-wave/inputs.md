# Ledger group `inputs`: E02 E04 E07 E08 E09 E10 E12 E13 E14

Read-only work. Code read at main `a3aecd6e` (ledger line numbers still match). Every number from stored logs is
**post-hoc**. Stored logs used: VM batch 1 Stage A, `docs/l1-raw/vmb1/sa-diag-ld.tgz`, folder `sa/diag-ld` only
(c2-100 and c8-100, every arm at Auto: B0 = main at the pin, with copies; S1 = B0 plus gauges, with copies; S2 = no
copies; 30 rows per cell; there are no Bulk rows in it), and
`docs/l1-raw/anchor-diag/score.txt` (status §23). Ports are toys, not the engine.

Scratch scripts and outputs (folder `ledger-plan\inputs-work\`):

| script | output | what it computes |
|---|---|---|
| `stored.py` | `stored.out` | per leg and arm: `btlbw` over the wire rate, `plu` against truth, `rvar_us`/srtt, the A* ask against W |
| `bocd_ge_port.py` | `bocd_ge_port.out` | port of `changepoint.rs`, the cadence feed and the GE estimator on a per-skb loss channel: the E07 2×2, a tempered candidate, the E08 reading against its closed forms |
| `dispersion.py` | `dispersion.out` | the window loss count's dispersion on the same channel, against the two closed forms |
| `ge_spread.py` | `ge_spread.out` | spread of the GE reading over ticks and the r_sat it implies |
| `bocd_runlen.py` | `bocd_runlen.out` | where the BOCD's run-length mass sits, iid against per-skb loss (E07) |
| `ack_sampler_port.py` | `ack_sampler_port.out` | port of `record_delivery` on drain fixtures (E04) |
| `recv_wire.py` | `recv_wire.out` | the receiving endpoint's own wire RTT per leg against the data sender's (E10) |
| `rvar_clock.py` | `rvar_clock.out` | the χ floor's bind share under three clocks; `plost` by arm (E09) |
| `plc_rows.py` | `plc_rows.out` | after review: fed loss against wire truth per row and leg, and the excess against quinn's send-buffer evictions (E06) |
| `after_review.py` | `after_review.out` | after review: E07 with the hazard off and split by time since the last loss; E08 on skb-size mixes |
| `astar_eq.py` | `astar_eq.out` | after review: how often the printed `a_star` equals the printed `wsize` (E12) |
| (inline) | `ack_scaled.out` | after review: the E04 fixture scaled with the floor |
| `guard.py` | | after review: every stored-log script now refuses any folder but `sa/diag-ld` |

Clock convention. E01/E03/E11 belong to another worker. Where a row needs the honest per-leg clock I write `c_j`
and give today's stored value beside two readings of "honest": the wire clock as it reads today, standing network
queue included (c2: 131–166 ms; c8: 128–142 and 600–905 ms), and the queue-free loop of the leg from the netem
config (c2: 10 ms; c8: 10 and 40 ms). I do not pick the estimator.

## After review (2026-12-01)

An independent review checked this file. Each point was re-run here with this folder's own ports before the text
changed. Changed claims are struck through and kept; the correction follows as a dated note.

| # | row | what changed |
|---|---|---|
| 1 | E06 (new) | The loss feed is **not** honest at c8 on the no-copy arm: fed loss / wire truth is 1.26–2.12 (median 1.46) on 12/12 rows of c8 S2 leg 0. The excess equals quinn's send-buffer evictions (`dgq0[full=]`) within 2 %. See the new E06 section. It contaminates every c8 S2 reading of E07 and E08 |
| 2 | E07 | The numbers stand. My mechanism was wrong. The larger part of the miss is the iid width (√D too narrow); segmentation in clean gaps adds about 0.15. A longer memory alone cannot fix it. Thresholds unified at 0.10. §9.3's registration needs replacing |
| 3 | E12 | "A* = W on 100 % of ticks" was an inference from the ask, not a reading: the printed `a_star` is a cached value and equals `wsize` on 4–9 % of ticks |
| 4 | E08 | fit − D = 2ḡ − 1 − g\*: the sign of the over-read depends on the skb-size mix (1.28 down to 0.29). "Lumping ≤ 2 %" was wrong on my own output (+18 % at g = 1). Two tests restated |
| 5 | E13 | The "green side" (0.18 / 0.55 ms) is a W → 0 extrapolation distance, not a drift over time. The stationarity of the replacement floor is unread |
| 6 | E04 | The over-read is exactly L·max(T_{k−1}/T_k); L·J_max/1 ms is an upper envelope. The fixture now scales with the floor, and is labelled a pin, not a test a planned change turns green |
| 7 | E10 | Ratio 0.92–1.08 with S1 included. The red test now says how legs aggregate. c8 leg 0 shows up to 2 echo samples |
| 8 | E02 | No path revival occurs in any of the 60 stored rows: the branch the red test targets has no execution witness |
| 9 | scripts | `inputs-work/sa/r1/diag-ld` is a different stage (c2 Realtime, 100 MB). The scripts now refuse it |

## Summary

| row | status | next action | verification |
|---|---|---|---|
| E02 | DERIVED (a deletion, with the reader map) | rebase `perleg-phase-a` A0–A1 (`a4d31705`, one `s` per leg; 903 commits behind main) and take it through the Phase A stacked guard | red today: after a path revival the two copies differ by 157.5 ms on a 200 → 20 ms fixture; trace pin for the rest |
| E04 | PLAN (the over-read is derived; the fix is by reader) | paper §2.7 text; delete the rate from the store law with F01's time law; a host test of the sampler | ~~red today: constant rate L with ack drains at 10 ms then 1 ms reads 10·L; must read ≤ 1.25·L~~ **After review (2026-12-01):** a pin of the shipped sampler, gaps scaled with the floor (10·f then f reads 10·L at f = 1, 5, 10 ms). It turns green only when the sampler is replaced; the deletion's own test is a source deny on `pooled_store_cap` |
| E07 | PLAN (~~cause found by a port~~ **After review (2026-12-01):** the port reproduces the numbers; the cause is the iid width first, segmentation second) | math-crate red test; paper §2.6; then a law change that waits on E08 and on the rate law's target decision | red today: on per-skb loss, `plu` is below truth on 0.57 of ticks (port; stored 0.59–0.64); must be ~~≤ 0.05~~ ≤ 0.10 (**After review (2026-12-01):** one threshold everywhere) |
| E08 | PLAN (what it reads is derived; tests and the replacement statistic are owed) | land three host tests; σ² readout (VM, `rate-fix-rate-readout`) | ~~red today: reads 17.1–17.5 where the window dispersion is 13.7 (g = 5)~~ **After review (2026-12-01):** red today at a constant skb size (1.21 × the measured dispersion) and, the other way, on a skewed mix (0.67 × at {1, 20}); green on {1, 10}. The sign on the VM needs g\*, which is not printed. Predicted σ² p50 15.9–16.7 at c2 |
| E09 | PLAN (half the row is gone; the rest is a constant today) | docs now: ledger row and one paper line. A measured input only after the clock fix | σ_arq ≡ SRTT/2 today; with the measured deviation the SRTT/4 floor binds on ≥ 99.9 % of ticks on today's clocks and 63–75 % on the queue-free loop |
| E10 | PLAN | design the receiver's clock with C07; host tests first. The receiver's own wire RTT already equals the sender's (ratio ~~0.92–1.07~~ 0.92–1.08 per row, **After review (2026-12-01):** S1 included, 90 leg-rows) | ~~red today: adding an idle second leg moves the refresh from 25 ms to 100 ms; one sample per row~~ **After review (2026-12-01):** red today: adding a live leg with **no sample** moves the refresh from 25 ms to 100 ms (the seed). A sampled 40 ms leg may move it, to 80 ms, while the max over legs is kept. At most two samples per leg per row |
| E12 | PLAN | coordinator pick: record six constants (paper only) or replace the rate by a count over D | ~~A* is at W on 100 % of stored ticks~~ **After review (2026-12-01):** inferred, not read: the ask is 3–20 × W on 100 % of stored ticks; the printed `a_star` is cached and cannot show the pin. With the queue-free loop the ask is below W on 99.5 % at c2 Auto |
| E13 | PLAN (= owner question O1 + M1, cited) | register and run M1 (8 rows + smoke, about 1 h, no build) | s60 replay: ℓ̂ still falls 0.37–1.11 ms after 15 s; ~~the replacement must hold ≤ 0.18 ms~~ **After review (2026-12-01):** the limit is 0.2 ms, and the replacement's own drift over time has not been read (0.18 was an extrapolation distance) |
| E14 | PLAN (= O1 + M1, cited) | as E13 | the floor F spreads 9.0 / 95.6 ms across replicates through b̂₀⁺; the replacement 0.39 / 0.54 ms |

## What contradicts the ledger

0. **After review (2026-12-01):** **E06 is not OK at c8 on the no-copy arm, the most severe item here.** The ledger says the fed
   loss matches per-datagram truth at 0.95–1.03 × on both c8 legs. On c8-100 S2 leg 0 it reads 1.26–2.12 × (median
   1.46) on 12/12 rows; c2 and the copy-era arms read 0.99–1.01. The excess is quinn evicting datagrams from a full
   send buffer, which the peer's tracker counts as path loss. Main ships the no-copy engine, so this is the
   default path. E07 and E08 depend on E06 (new section below).
1. **E09 is half dead.** The P_lost stand-in `0.1·srtt` (`net/channel_set.rs:69`) and its test
   `p_lost_rttvar_is_a_tenth_of_srtt` no longer exist on main (S06 delete, `a2262a4e`). The only reader left is the
   opt-in χ arm. The row's `loc`, `reach` ("default (P_lost taper)") and `evidence` are stale.
2. **E10's regime is c8-only.** At c2 the receiver's srtt is not the 50 ms seed. It is one frozen sample per row,
   7.2–21.6 ms, on 30/30 rows, and the refresh is 25 ms on 15 rows and 25.3–43 ms on 15. C07's "a constant 100 ms"
   holds at c8 only. `liveness-audit.md` row E10 already says this; the ledger row does not.
3. **E02 is not "bit for bit" E01.** `w3-per-leg-state.md` §1.2 (branch `perleg-design`) lists four differences.
   One is live on the default path: a path revival resets Copa's copy and not the estimator's.
4. **E12 / S02 "not measured; acts only through repairs (r ~ 0)".** At Auto without copies r is 0.19–0.25, and A*
   ~~sits at W on 100 % of `[SPAN]` ticks at every arm of both cells (all Auto). S02 is PINNED there.~~ **After review (2026-12-01):** that is inferred from the ask (3–20 × W on every tick), not read: the printed `a_star` is the value cached at the last taper refresh and equals the printed `wsize` on 4–9 % of ticks (`astar_eq.out`). The PINNED verdict needs a bind counter at the compute site. `[SPAN] ar=` is an anchor
   gauge (`liveness-audit` says there is none), but it reads a 0.5 s window where the law reads 8·srtt.
5. **E07's inferred cause is wrong, and so is the registered fix.** "The feed arrives in lumps" does not explain
   the miss: the port reproduces it with one arrival per ack, and loses it only when the channel is iid. The fix
   of `rate-overprovision-fix.md` §9.3 (feed the BOCD per datagram) reads the 0.0354 floor at c2 and 3.1 × truth
   on an iid channel. The stored rows ran the 10 ms cadence feed (echo on 60/60 sender logs).
   **After review (2026-12-01):** that still stands. What I wrote about the mechanism does not (E07, item 2). And §9.3's first
   prediction ("plu above truth on ≥ 80 % of ticks") would pass through the 0.0354 floor at c2 without the
   estimator being any better, so that registration needs replacing, not only its fix.
6. **E08: lumping is not the divergence on the window path.** ~~The reading moves ≤ 2 % for 1 to 20 arrivals per ack
   delta. What over-reads is the two-state form itself on block loss (1.05–1.28×).~~ **After review (2026-12-01):** both figures were two chosen points. At 20 arrivals per delta the reading moves +2 % to +18 % (g = 1 the worst; c8 leg 1 +5.6 %). And fit − D = 2ḡ − 1 − g\*, so the two-state form over-reads at a constant skb size (1.28) and under-reads on a skewed mix (0.68 at {1, 20}, 0.29 at {1, 64}). The row's point stands in a weaker form: lumping is the smaller effect at g ≥ 3, and the form does not compute the sentence on block loss. `rate-overprovision.md` §2's
   "c2 needs σ² ≈ 30" is already withdrawn by `rate-overprovision-fix.md`; this explains the 16.6.
7. **E04, a provenance gap and a missing formula (not a contradiction).** The ledger gives the 10 s window no
   provenance; BBR's bottleneck-rate filter is 10 round trips, and 10 s is its RTprop window, so the citation
   does not cover it. And the over-read has a formula the ledger lacks: ~~a sample is the acks processed in a 1 ms slice, so
   the max reads L·J_max/(1 ms), J_max the longest ack backlog in time (code read and port, below).~~ **After review (2026-12-01):** on tight drains the max is exactly L·max_k(T_{k−1}/T_k), which needs a short gap right after the longest one; L·J_max/(1 ms) is only its upper envelope, and J_max is not measured independently. The samples'
   median is honest (0.96–0.99 at c2, §23 gauge).

---

## E02 — Copa srtt / `PathState::srtt()`

1. **Triage.** Root input: the app-echo sample stream (E01's). Covered by `w3-per-leg-state.md` §1.2 R1/R2 and §3
   (branch `perleg-design`) and built as `perleg-phase-a` A1 (`a4d31705`), not merged. Three knobs: keeps the
   EWMA and changes which echoes are sampled (`three-knobs.md` §4: the largest newly received seq only, never a
   resent one), so the single `s` is a prerequisite there, not replaced. ADR-0084: not touched.
2. **Sentence and formula.** One smoothed echo round trip per leg.

   ```text
      s_j  ←  7/8 · s_j + 1/8 · x        (first sample: s_j = x)        one copy per leg
   ```

   Today there are two copies of it (`copa.srtt`, `estimator.ewma_rtt`), fed the same x at the same three sites
   (`control_msg.rs:298/308`, `:435/442`, `:572/582`).
   - Shape: ms; order 0 in N (a leg's s reads only that leg's samples); no dial.
   - The copies differ in four ways (`w3-per-leg-state.md` §1.2):
     - rounding (ns);
     - revival: `touch_path_at` calls `copa.reset()` and nothing on the estimator (`scheduler/mod.rs:389–406`,
       confirmed on main), so Copa's copy reseeds and the estimator's blends from its stale value;
     - the seed with `RWM_MSTAR_ANCHOR=0`;
     - the feed under `RWM_COPA_WIRE`.
   - Reader map (who gets which copy today):

   | copy | readers |
   |---|---|
   | `p.srtt()` (Copa's, estimator's as fallback) | placement s_i (`place.rs:229`); per-leg recovery clock (`sender_phases.rs:697`); in-flight expiry backstop max(4·s, 250 ms) (`path.rs:1174/1184`, E15); the receiver's view (`scheduler/mod.rs:472`, E10); `channel_max_srtt_us` and the RTprop fallback (`channel_set.rs:79/94`); Copa's own cadence; off arms cc_pace and THREE_TERM |
   | `est.rtt()` | pooled recovery clock (E11); rate law; A*, D(δ), the shed deadline (`emit_source.rs`); `effective_delivery_time`; `PathReport` |
3. **Provenance.** Gain 1/8: cited (RFC 6298). The 50 ms seeds: declared, and replaced by the first sample on the
   default path. Nothing without provenance.
4. **Status: DERIVED** as a deletion: keep one `s` per leg. A1 picks one semantic, a behaviour change after a
   revival only (read from its diff): the stale value stays readable until the first post-revival sample, which
   then replaces it (a reseed-pending flag; Copa's cadence reads the 50 ms default meanwhile). The former
   `est.rtt()` readers (recovery clocks, rate law, A*) move by a gap that used to decay as 0.875ⁿ.
5. **How to verify.**
   - Red today: `one_srtt_after_revival`. Feed 20 samples of 200 ms, revive the path, feed one 20 ms sample. Today
     `p.srtt()` = 20 ms and `est.rtt()` = 0.125·20 + 0.875·200 = 177.5 ms, so the per-leg clock
     max(SRTT, EWMA) reads 177.5 ms. After the change both readers read 20 ms.
   - Absolute: first sample 100 ms gives s = 100 ms; then 200 ms gives 112.5 ms.
   - N = 1 and N = 2: leg 0's s is bit-identical with and without samples on a second leg.
   - Already on the branch (`scheduler/srtt_copies_tests.rs`): `echo_srtt_copies_bounded` (|R1 − R2| ≤ 4 ns over
     20 000 samples), `echo_srtt_revival_gap_decays_as_0875n`, the seed and wire-feed bounds.
   - Zero behaviour elsewhere: `leg_state_trace_pin` (A0) bit-identical on a drive with no revival.
   - Source deny: no `ewma_rtt` field and no `copa.srtt` after the merge.
   - Clamps: none. Witness: per-path `rtt=` on `[DIAG]` varies on every seat (`liveness-audit` row E02).
   - **After review (2026-12-01):** that witnesses the EWMA, not the branch the red test targets. No "path recovered" line occurs in
     any of the 60 stored sender logs or the 60 receiver logs, so the revival divergence has no execution witness
     on the VM. It is shown by code read and by the branch's host test only. The guard that carries A1 cannot see
     it either, unless a row kills and revives a leg.
6. **Falsifier.** A reader that needs the two copies to differ (none found), or the trace pin moving on a drive
   with no revival.
7. **Cost and order.** Engine change, already written against a base 903 commits behind main; 11 files it touches
   have moved on main since (`estimator.rs`, `control_msg.rs`, `sender_phases.rs`, `emit_source.rs`, …), so it
   needs a rebase, then the Phase A stacked guard (a VM guard; owner decision 5). No input row blocks it. Do it
   before E01's fix so that fix changes one clock.

---

## E04 — Copa `max_bw` / `btlbw`

1. **Triage.** Root input: the ack-interval sampler (`copa.rs:746`). Covered in part: paper §2.7 and status §23
   (mechanism confirmed, no formula); `store-law-state.md` §1.2 ("removed by derivation": the store update reads no
   rate); `w3-per-leg-state.md` §2–§3 (unit, idle rule). Three knobs: adds a reader, does not replace it
   (`three-knobs-revision4.md` §3.2, μ̂ = the delivered source rate; prerequisites Q26). ADR-0084: not touched.
2. **Sentence and formula.** The rate at which leg i's bottleneck delivers this flow.

   ```text
      shipped:   b̂_i  =  max over 10 s of  ( symbols acked since the last accepted call ) / ( time since it ) ,   time ≥ 1 ms
   ```

   - **Why it over-reads (code read, ported in `ack_sampler_port.py`).** `record_delivery` adds every call's count,
     but takes a sample only on a call ≥ 1 ms after the last accepted one. The sender processes its acks in bursts,
     calls microseconds apart, with silences between (§23 gauge at c2: inter-call gap p50 2 µs, p99 2.3–2.5 ms;
     95 % of calls rejected by the floor). So a sample is the count of acks processed in a slice of about 1 ms. A
     slice can carry the acks of J ms of deliveries, where J is how long acks had queued (return-path jitter, a
     held sender loop). In the simplest case, tight drains at gaps T_k:

     ```text
        sample_k  =  n_{k−1} / T_k  =  L · T_{k−1} / T_k            L = true rate ; the first call of drain k closes the sample,
                                                                     and its count is what drain k−1 left behind
        b̂         =  L · max_k ( T_{k−1} / T_k )  ≈  L · J_max / (1 ms)
     ```

   **After review (2026-12-01):** the first equality is exact for tight drains with every gap at or above the floor
   (`ack_scaled.out`: gaps 10 and 3 ms read 3.33 L; 13 and 1.3 ms read 10.00 L). It needs a short gap right after
   the longest one. "≈ L·J_max/(1 ms)" is an upper envelope only (those two cases would give 10 and 13 L), and
   J_max is not measured independently of `btlbw` on any stored row.

   - Shape check against the sentence:
     - time-weighted, the samples average to L (port: 1.00 L on every fixture), so the mean is honest;
     - the max is a statistic of how unevenly acks are processed, not of the link; it grows with the window
       length and as the floor shrinks (port: gaps 10 ms then 1 ms read 10.05 L at a 1 ms floor and 1.00 L at a
       5 ms floor; even gaps read 1.00 L);
     - order 0 in N per leg (F01 sums it, order 1);
     - unit: wire datagrams per second, source and repair, where the store counts source seqs: (1 + r) too large
       (1.03 Bulk, 1.22–1.32 Auto).
   - Anchors (post-hoc):
     - §23 gauge at c2 (`anchor-diag/score.txt`): the sample's own over-read is 0.96–0.99 at p50, 1.9–2.0 at p90,
       3.1–3.5 at p99, and 7.5–13.0 at the max the filter keeps. Honest in the middle, wrong only as a max;
     - §23 trace: the largest sample is 947 symbols in 1.0 ms at c1s (9.7 ms of link time; `btlbw` 9.7 L) and 125
       in about 1 ms at c2 (12.8 ms; 12.8 L);
     - Stage A, `btlbw` over the leg's own wire rate, p50: 6.8–7.4 at c2, 15.9–17.3 on c8 leg 0, 13.4–14.2 on c8
       leg 1 (p10–p90 4.5–11 and 7–42).
3. **Provenance.**

   | symbol | provenance |
   |---|---|
   | max filter | cited (BBR) |
   | window 10 s | **none**: BBR's rate filter is 10 round trips; 10 s is its RTprop window |
   | 1 ms floor | **none** ("need at least 1 ms") |
   | ≥ 8 samples | declared (warm gate; no bind gauge) |
   | the sample interval | **none**: a slice of the sender's own ack processing, about the 1 ms floor; BBR's sample spans a round trip |
4. **Status: PLAN.** The over-read is derived above; the fix is not, and goes by reader:

   | reader | plan |
   |---|---|
   | store cap F01 (`channel_set.rs:125`) | delete the rate: the time law n′ = n·ΣwT*/ΣwT̂ reads none (`store-law.md` §2). Node `store-fix-maxbw-minrtt` can close by its "a law that needs none" exit |
   | Copa anchor floor and pull (`copa.rs:1327`, `:1382`, `:1483`), queue term (`:1420`) | leave with K01 ("delete or reduce") |
   | static readout n* and three knobs' μ̂ | a new statistic in source seqs: delivered source seqs per report round, max over 10 qualifying rounds (cited: BBR delivery-rate sampling; `three-knobs-revision4.md` §3.2). Status §23 Q2 still holds: on a store-bound sender it reads what the cap lets through, so it may not feed the cap |

   Work, with predictions written now:
   - **Host test (no VM):** drive `record_delivery` on a mock clock at a constant L = 10 000/s, one symbol per
     call, calls 5 µs apart inside a drain, ~~drain gaps alternating 10 ms and 1 ms. Prediction (port): today reads
     10.05·L; with even 5 ms gaps it reads 1.00·L.~~ **After review (2026-12-01):** scale the fixture with the floor f: gaps alternating 10·f and f. It reads 10.05, 10.01 and 10.00·L at f = 1, 5 and 10 ms (`ack_scaled.out`), so a larger floor no longer passes it without fixing anything (the unscaled fixture read 1.00·L at a 5 ms floor). Even gaps read 1.00·L.
   - **Engine sim cell** (`raptorpath/tests/sim_*`, single path, 100 Mbit, return jitter ± 3 ms, Bulk), the floor
     swept over 1, 2, 5, 10 ms through a test seam. ~~Prediction: `btlbw`/L falls about as 1/floor, from 7–13 at
     1 ms to ≤ 1.5 at 10 ms.~~ **After review (2026-12-01):** that is the envelope's prediction; the exact form says the result depends on the ratio of neighbouring gaps at the new floor, so the sweep may fall less than 1/floor. A fall is still the prediction; its size is not. This only confirms the mechanism; it is not a fix (status §23 Q2: an honest sampler
     on a store-bound sender under-reads 0.1–0.5×).
5. **How to verify.**
   - ~~Red today: the host test above (asserts ≤ 1.25·L; reads 10·L).~~
   - **After review (2026-12-01):** this is a pin of the shipped sampler, not a test that a planned change turns green: none of the plans above changes `record_delivery`. It stays red (or is recorded as a bounding test at 10·L) until the sampler is replaced by a round-spanning one or deleted. The plan's own red-first test is the source deny below.
   - Absolute: periodic drains give exactly L, at N = 1 and with a second leg present (no cross-leg term).
   - No dial enters.
   - Bind gauges owed: the 1 ms floor's reject share (exists under `RWM_ACKDIAG`: 0.994), and the 8-sample warm
     gate's cold share.
   - After the store law drops the rate: a source deny test that `pooled_store_cap` takes no rate argument.
   - Witness: `btlbw=` on `[DIAG]` moves on every seat (`liveness-audit` row E04).
6. **Falsifier.** A row whose sample over-read is above 2 at the median (not only at the max), or a floor sweep
   where `btlbw`/L does not fall with the floor. Then the cause is not the slice count.
7. **Cost and order.** Docs now (paper §2.7: the sample's formula, the unit, the window's provenance). Host test:
   small. The deletion ships with F01 and E03 (`store-engine-form-impl`), a VM battery. Waits on the store law's
   time inputs (E13, E14, F07), not on a rate estimator.

---

## E07 — BOCD `predictive_loss_upper`

1. **Triage.** Root inputs: E06's counter deltas (honest: `plc`/truth 0.99–1.02 on these rows) and the channel's
   burst structure (E08). Covered: the zero-loss floor (`bocd_floor.py`), the misread as a measurement
   (`rate-overprovision.md`), a registered fix (`rate-overprovision-fix.md` §9.3). The cause was open. Three knobs:
   not replaced (L5 keeps r). ADR-0084: not touched.
2. **Sentence and formula.** ε̂_c is a level the leg's current loss rate stays below with probability c.

   ```text
      shipped:   ε̂_c  =  Σ_l w_l · clamp( m_l + z_c·sd_l , 0, 1 ) / Σ_l w_l
                 m_l = b_l/(a_l + b_l) ,  sd_l² = a_l·b_l / ((a_l + b_l)²·(a_l + b_l + 1))
                 (a_l, b_l) = Beta(1, 1) + the counts of the last l updates , l ≤ 200
                 w_l from the iid Bernoulli likelihood of each update, hazard 0.01 per update
   ```

   Shape check against the sentence:
   - **The memory is counted in updates, not in symbols or time.** At most 200 updates, 100 on average. An update
     carries n̄ = send rate / flush rate symbols (cadence on: about 90 at c2, about 1 at 36 sym/s). So the width
     z·sd ∝ 1/√(n̄·l) is set by the send rate and the feed cadence.
   - **sd assumes independent symbols.** On a channel with dispersion D the true spread is √D wider.
   - **The likelihood reads a burst as a change of regime.** ~~A lump of 10 losses is up to e³⁰ more likely under a
     fresh Beta(1, 1) than under a long run at 0.025, and beats the 0.01 hazard whenever fewer than 38 clean
     symbols share its update.~~ **After review (2026-12-01):** wrong. No state scores a lump under a fresh Beta(1, 1): after every update the mass at run length 0 is exactly the hazard, 0.01, by construction (`after_review.out`: 0.01..0.01). What happens is the reverse case: between bursts the stream is cleaner than an iid stream at ε would be, so run lengths that started in a clean gap score the clean updates better than the long run, and the estimate sinks until the next burst. The under-reads sit in the clean gaps: plu is below truth on 0.83–0.87 of ticks taken more than 20 ms after the last loss-carrying update and on 0.14–0.18 of ticks within 20 ms. Port (`bocd_runlen.out`, shipped law and feed): on per-skb loss the mean run length
     is 11 updates, the memory holds 1 166 symbols (p50) = 3.0 bursts, and on 0.66 of ticks more than half the
     mass sits below run length 20. On iid loss at the same ε: 162 updates, 7 600 symbols, 193 loss events.
   - **After review (2026-12-01):** **the two parts, sized** (`after_review.out`, per-skb loss, g = 5):

     | law | below truth | above 2 × truth | p50 / truth |
     |---|---|---|---|
     | shipped | 0.57–0.63 | 0.13–0.16 | 0.78–0.82 |
     | shipped, hazard 10⁻⁹ (no segmentation, the full 200-update memory) | 0.43–0.47 | 0.04 | 1.01–1.05 |
     | counts and likelihood scaled by the true D = 14.5 | 0.00–0.01 | 0.22 | 1.66–1.67 |
     | the same, hazard 10⁻⁹ | 0.06 | 0.00 | 1.31 |

     So the larger part of the miss is the width: the quantile is √D too narrow whatever the memory. Segmentation
     adds about 0.15 and all of the spikes above 2 × truth. A longer memory alone cannot reach 0.10.
   - Order 0 in N (per leg; the readers take the worst leg). Dimensionless. Monotone in c.
   - Anchors (port, 0.95, ε = 0.0254):

   | channel | feed | share of ticks below truth | above 2 × truth | plu p10 / p50 / p90 |
   |---|---|---|---|---|
   | iid | shipped cadence, 1 or 20 arrivals per ack | 0.01 | 0.01–0.06 | 0.028 / 0.031–0.032 / 0.039–0.042 |
   | iid | per datagram | 0.00 | 0.94 | 0.056 / 0.080 / 0.122 |
   | per-skb GE, g = 5 | shipped cadence, 1 or 20 per ack | 0.57–0.58 | 0.16 | 0.004 / 0.021 / 0.066 |
   | per-skb GE, g = 5 | 10 ms slices only (no flush on loss) | 0.55 | 0.14 | 0.004 / 0.021 / 0.060 |
   | per-skb GE, g = 5 | per datagram | 0.00 | 0.22 | 0.0354 / 0.0354 / 0.099 |
   | **stored, c2 leg** (gso 4.65–4.85) | cadence on | 0.59–0.64 | 0.15–0.17 | 0.004 / 0.017–0.020 / 0.071–0.077 |
   | port, c8 leg 1 (g = 3, 1 950/s) | shipped | 0.56 | 0.18 | 0.011 / 0.042 / 0.158 |
   | **stored, c8 leg 1** (gso 3.1–3.2) | cadence on | 0.62–0.63 | 0.19 | 0.008–0.009 / 0.031–0.032 / 0.160–0.167 |

   So the formula keeps its sentence on an iid channel fed in large updates, and nowhere else. ~~The miss is the
   likelihood meeting block loss, not the feed.~~ **After review (2026-12-01):** "not the feed" stands. "The likelihood" is too narrow: the first cause is the posterior width (independent symbols assumed), the second the segmentation in clean gaps. Plan 68r's LR reading (36 sym/s, plu 0.070–0.083 at truth 0.025) is
   consistent with the one-symbol-per-update rows (0.080 on iid loss): there the 200-update memory holds 200
   symbols. The LR cell itself was not ported.

   **Candidate (not adopted):** the same law on evidence scaled by the measured dispersion D̂, with the memory
   declared in symbols.

   ```text
      (a_l, b_l)  =  Beta(1, 1) + counts / D̂            likelihood exponent 1/D̂
      width       ≈  z_c · √( D̂ · m(1−m) / N ) ,        N = symbols in the memory
   ```

   - At D̂ = 1 it is the shipped law, so iid channels do not move.
   - Port, shipped feed: below truth 0.00–0.01 at g = 1, 3, 5 and on c8 leg 1; p50 at 1.30 / 1.51 / 1.66 / 1.94 ×
     truth; above 2 × truth on 0.07 / 0.13 / 0.22 / 0.45 of ticks.
   - ~~It is honest and wide, because the memory is short: ±20 % at ε = 0.025 and D = 14 needs N ≈ 37 000 symbols,
     4 s at 9 000/s and 17 min at 36/s.~~
   - **After review (2026-12-01):** the width formula stands, but the candidate's 1.66 × and its 0.22 of ticks above 2 × truth come from the hazard's segmentation, not from the 200-update memory: with the hazard off the same candidate reads 1.31 × with no tick above 2 × and 0.06 below truth. So the candidate has two parts to decide, D̂ and the hazard, and the hazard is the one that sets how often it spikes.
3. **Provenance.**

   | symbol | provenance |
   |---|---|
   | BOCD recursion | cited (Adams and MacKay 2007) |
   | Beta(1, 1) | declared |
   | hazard 0.01 per update | **none that holds**: declared as "every ~100 batches (200 s at 2 s intervals)"; the feed flushes about 100 times a second |
   | 200 run lengths | resource bound (cost per update); in effect it is the memory |
   | average of quantiles | approximation, bounded (gap 0.003–0.0045, existing test) |
   | the independence of symbols | **unstated, and false on the measured cells** |
   | flush on loss or 10 ms | declared (cost); does not change the reading (port) |
   | c | 0.95 declared; 1 − t_tail(δ) a dial |
   | D̂ (candidate) | measured, E08's replacement statistic; cited: quasi-likelihood for over-dispersed counts (McCullagh and Nelder 1989), design effect (Kish 1965) |
   | N (candidate) | **open**: no provenance yet (item 4) |
4. **Status: PLAN.**
   1. **Math-crate red test now** (item 5), plus the iid control. No engine change.
   2. **Paper §2.6:** state the independence assumption, the memory in updates, and the table above.
   3. ~~**Decide the memory N.** It trades width against reaction time, and BOCD exists for the reaction. This is a
      design question for the coordinator; it needs the rate law's answer to "what is ε̂ for": a bound or a point.~~
      **After review (2026-12-01):** restated. (i) D̂ is necessary: no memory length reaches 0.10 without it (hazard off: 0.43–0.47). (ii) The hazard is the second decision: declared per update it segments clean gaps, and with D̂ in place it is what makes the estimate spike. It needs a provenance in time or in loss events, or it goes. (iii) The memory in symbols is then the third, and it is what `plu_does_not_depend_on_the_update_size` tests.
   4. **Engine sim cell** (`raptorpath/tests/sim_*`, single path, a per-skb GE link with g = 5, Auto, 60 s),
      candidate against main. Predictions: share of ticks with plu below truth 0.55–0.62 on main and ~~≤ 0.05~~ ≤ 0.10
      on the candidate (**After review (2026-12-01):** port 0.00–0.01 with the hazard, 0.06 without); candidate plu p50 at 1.5–1.8 ×
      truth with the hazard at 0.01, about 1.3 × without.
   5. **VM stage, only after N and D̂ are settled** (item 3 and E08): c2-100 and c8-100, Auto no copies, n = 6 +
      6, candidate against main, plus Bulk rows for `plu` only (Bulk sends no repair slots, so it cannot see r).
      Predictions for the candidate with today's 200-update memory:
      - plu below truth on ~~≤ 0.05~~ ≤ 0.10 of ticks (main 0.59–0.64);
      - plu p50 at 1.5–1.8 × truth at c2 and 1.8–2.1 × on c8 leg 1;
      - the 0.5 cap's share does not fall below main's 0.07 / 0.20 (§9.3 predicted < 0.03): the port's share of
        ticks above 2 × truth rises, 0.16 → 0.22 at c2 and 0.18 → 0.45 on c8 leg 1;
      - r_sat's bind share rises from 0.40 / 0.51 to above 0.5 at both cells (bracket 0.5–0.9);
      - mean granted r moves by 0 to +15 % at c2 and 0 to +5 % at c8. The bracket is the clamps': r_sat or the cap
        already sets r on 0.48 / 0.71 of ticks and r_sat moves about 1 % when ε̂ doubles; a free tick can rise only
        to r_sat (granted p50 0.234 / 0.280 against 0.30 / 0.33). The sign inside the bracket is not derivable
        without the mass term's value (`rate-overprovision-fix.md` §5).

      **After review (2026-12-01):**
      - **Score c8 against the fed loss, or gate on evictions.** On the no-copy arm c8 leg 0's feed carries
        1.26–2.12 × the wire loss (E06). Every "× truth" above is against wire truth; at c8 a row counts only with
        `dgq[full=] = 0` on both legs, else it is scored against `plc` and reported apart.
      - **§9.3's registration is replaced by this one.** Its first prediction passes through the floor (port: the
        per-datagram feed reads below truth on 0.00 of ticks at c2 with p50 exactly 0.0354).
      - These predictions are for the candidate as staged (D̂ only, hazard 0.01). With the hazard decision taken
        the other way the spike shares fall to about 0 and p50 to about 1.3 × truth.

      Why it cannot ship first: N has no provenance and D̂ has no estimator yet. Shipped alone it also makes the
      rate law more clamp-bound, which is R04's defect.
5. **How to verify.**
   - Red today: `plu_covers_truth_on_block_loss`. A seeded per-skb GE stream (p = 1.3 %, r = 50 %, g = 5, 9 000/s,
     60 s) through the cadence feed; assert the share of 250 ms ticks with plu < truth is ≤ 0.10. Today 0.57.
   - Control, green today and after: the same test on iid loss at equal ε reads ~~≤ 0.05~~ ≤ 0.10 (today 0.01).
     **After review (2026-12-01):** one threshold, 0.10, for the test, its control and every prediction (twice the nominal 0.05).
   - Red today: `plu_does_not_depend_on_the_update_size`. 20 000 clean symbols fed as 20 000 × 1 or as 200 × 100
     must give the same quantile within 10 %. Today 0.0354 against 0.0005.
     **After review (2026-12-01):** this test stays red under the candidate as staged: scaling by D̂ does not change the memory's
     unit. It turns green only with a memory declared in symbols (item 4, point iii).
   - Absolute anchors of the shipped law (keep as pins until it changes): zero-loss fixed point 0.03543 at one
     symbol per update, 0.0046 at 10, 0.0005 at 100.
   - Dial: c = 1 − t_tail(δ). Continuity and monotonicity of ε̂_c at δ = preset · {0.98, 1, 1.02} for the three
     presets. No ρ input.
   - N = 1 and N = 2: the worst-leg reader returns leg 0's value at N = 1, and the max of the two at N = 2, with
     no cross-leg term inside a leg's estimate.
   - Bind gauges owed: the Beta fallback (< 5 updates), the [0, 1] clamp, the share of mass at run length 200.
   - Rule 17: assert the unclamped m_l + z_c·sd_l apart from its [0, 1] clamp.
   - Witness: `plu=` moves on every seat; the cadence echo "estimator heavy-math cadence ACTIVE" in the log.
6. **Falsifier.**
   - For the cause: an engine run on an iid-loss link (netem `loss random`, GSO off) that still reads plu below
     truth on more than 0.2 of ticks.
   - For the candidate: coverage above 0.10 below truth on any measured leg; or D̂ = 1 changing an iid reading.
7. **Cost and order.** Tests and paper: host and docs, now. Law change: engine plus a VM guard with off-Bulk
   stages and a `GOLDEN_CAPTURE=1` re-capture (shared math). Waits on E08 (D̂) and on the memory N; it should ship
   with R04's fix (`rate-overprovision-fix.md` §7), not before it. E06 is honest and blocks nothing.

---

## E08 — Gilbert-Elliott estimator (σ²_burst)

1. **Triage.** Root input: the per-ack counter deltas, fed as "lost Bad, then received Good". Covered:
   `ge_lump.py` (the outage lump), `rate-overprovision-fix.md` §3 (r_sat reads σ²; inverted readings 16.6 and 20).
   What the estimator reads on block loss was open. Three knobs: not replaced. ADR-0084: not touched.
2. **Sentence and formula.** σ² is the factor by which burst correlation inflates the variance of the loss count
   in a window (paper §2.4): Var(K_W) = W·ε(1−ε)·σ².

   ```text
      shipped:   σ̂²  =  max( 1 , 1 + 2(1 − p̂ − q̂)/(p̂ + q̂) ) ,   p̂ = gb/(gg + gb) ,  q̂ = bg/(bg + bb)
                 transition counts decayed by 0.999 per symbol ; valid from 30 transitions
   ```

   Shape check:
   - The two-state form equals the sentence only when losses are a two-state chain per symbol (geometric bursts).
   - When loss falls on blocks of g symbols (netem steps per skb; GSO), with skb chain (p, r):

     ```text
        estimator reads    σ²_fit  =  2·ḡ/(p + r) − 1                    ḡ = mean block size
        the sentence needs D       =  g* + ḡ·(2/(p + r) − 2)             g* = E[g²]/E[g]
     ```

     **After review (2026-12-01):** both forms stand, and fit − D = 2ḡ − 1 − g\*. So the sign depends on the skb-size mix: the
     form over-reads when sizes are near constant and under-reads when a few large skbs carry most datagrams
     (`after_review.out`, c2 chain, all at ḡ ≈ 4.8–5.5):

     | skb sizes | ḡ | g\* | fit / D | estimator read / measured dispersion (W = 201) |
     |---|---|---|---|---|
     | constant 5 | 5.00 | 5.00 | 1.28 | 1.21 |
     | uniform 1..10 | 5.50 | 7.00 | 1.17 | 1.14 |
     | {1, 8} equal | 4.50 | 7.22 | 1.05 | 1.00 |
     | {1, 10}, mean 4.75 | 4.75 | 8.89 | 0.98 | 0.90 |
     | {1, 20}, mean 4.8 | 4.80 | 16.83 | 0.68 | 0.67 |
     | {1, 64}, mean 4.78 | 4.78 | 51.61 | 0.29 | 0.18 |

     The engine's burst bound is 64, so a {1, 64}-like mix is not excluded on the VM. `[TRUTH] gso=` prints ḡ only.
     Which way σ² misses its sentence on the measured cells is therefore not known.

     Both reduce to 1 + 2(1−p−r)/(p+r) at g = 1. Checked by simulation (`dispersion.out`: D matches the measured
     window dispersion at W = 201 within 5 %).
   - The memory is 1/(1 − 0.999) = 1 000 symbols whatever the burst rate: 1 000·ε·r/ḡ bursts, which is 2.6 at c2.
   - Dimensionless; order 0 in N; no dial.
   - Anchors:

   | case | reads (port) | σ²_fit | D | fit / D |
   |---|---|---|---|---|
   | paper WiFi, g = 1 | 2.8–3.0 | 2.9 | 2.9 | 1.00 |
   | c2 chain, g = 3 | 10.2–10.4 | 10.7 | 8.7 | 1.23 |
   | c2 chain, g = 5 | 17.1–17.5 | 18.5 | 14.5 (13.7 measured at W = 201) | 1.28 |
   | c8 leg 1 chain, g = 3 | 12.6–13.3 | 13.3 | 11.3 | 1.18 |
   | c2 chain, g ∈ {1, 8} | 15.7–16.1 | 16.5 | 15.8 | 1.05 |

   - **Lumping (port):** ~~1, 5 and 20 arrivals per ack delta read within 2 % of each other; 80 per delta reads
     +8 % (g = 5) to +75 % (g = 1).~~ **After review (2026-12-01):** wrong on my own output (`bocd_ge_port.out`). Against one arrival per delta, 20 per delta reads +18 % at g = 1, +2 % at g = 3, +2.3 % at g = 5, +5.6 % on the c8 leg 1 chain and +2.5 % on the {1, 8} mix; 5 per delta reads +7 % at g = 1 and ≤ +1 % elsewhere; 80 per delta reads +10 % (g = 5), +30 % (c8 leg 1) and +82 % (g = 1). Lumping is the smaller effect only where bursts are long (g ≥ 3). So on the window path the lumped order is nearly the true order, because the
     tracker charges a gap at the next arrival.
   - **Against the stored rows (post-hoc):** c2 gso 4.65–4.85 gives σ²_fit 17.1–17.9 and a read of about 0.93–0.97
     of it, 15.9–17.4, against the r_sat-inverted 16.6. The implied r_sat p10/p50/p90 is 0.258/0.311/0.373 (port,
     g = 5) against 0.235/0.295/0.415 stored. ~~At c8 the legs give 19–20 (leg 0, gso 5.4–5.6) and 12.6–13.4 (leg 1),
     against an inverted 20; which leg feeds a tick is not printed.~~ **After review (2026-12-01):** not evidence. The inverted 20 comes from c8 S2 rows, where leg 0's feed carries 1.26–2.12 × the wire loss as send-buffer evictions (E06). Evictions fall in runs and enter the same transition counts, so the c8 reading mixes the channel with the sender's own drops. Only the c2 comparison stands.
3. **Provenance.**

   | symbol | provenance |
   |---|---|
   | two-state chain | cited (Gilbert 1960, Elliott 1963); adequacy against traces already qualified in paper §2.5 |
   | decay 0.999 | **none** (and it fixes the memory in symbols, not in bursts) |
   | 30 transitions | declared (warm gate; no bind gauge) |
   | max(1, ·) | derived (no-data sentinel, paper §2.4); no bind gauge |
   | the lumped order | approximation, ~~now bounded by the port for ≤ 20 arrivals per delta~~ **After review (2026-12-01):** read by the port at +2 % to +18 % for 20 arrivals per delta; the arrivals per delta on the VM are not printed |
   | g, ḡ, g* | measured per row by the harness (`[TRUTH] gso=` is ḡ); g* is not printed |
4. **Status: PLAN.** What the estimator reads, and how far that is from its sentence, is derived above. Owed:
   - **three host tests** (item 5);
   - **the σ² readout** (`rate-fix-rate-readout`, `rate-overprovision-fix.md` §9.1: c2-100 and c8-100 Auto no
     copies, n ≥ 6, main plus the print). Prediction per leg: σ² p50 = 0.93–0.97 × (2·gso/(p+r) − 1), which is
     15.9–17.4 at c2, 18.6–20.0 on c8 leg 0 and 12.6–13.6 on c8 leg 1; p10–p90 about 12–26 at c2. (§9.1 registered
     15–19 at c2 and 18–23 at c8, not per leg.)
     **After review (2026-12-01):** three conditions on this prediction.
     - It holds for skb-size mixes up to about {1, 20}, where the read is 0.89–0.94 of the fit form; on a {1, 64}
       mix the read falls to 0.54 of it.
     - At c8 it holds only on rows with `dgq[full=] = 0` on the leg (E06). On the no-copy arm today that is 0 of
       12 rows for leg 0 and 8 of 12 for leg 1, so the c8 leg 0 line is a prediction for a build that does not
       evict.
     - The readout must print g\* (Σg²/Σg from the harness's skb counter) or the window dispersion from the
       datagram-level truth, or it cannot say which way σ² misses.
   - **the replacement statistic**, a law question for E07 and R04: read the sentence directly,
     D̂ = Var(K_W)/(W·m(1−m)) over the window loss counts the receiver already keeps (paper §4.3), with a memory in
     bursts. Not designed here.
   - **the outage lump** (ledger, `ge_lump.py`): an outage is not a burst of the channel. Bound it first; the law
     question follows.
5. **How to verify.**
   - Red today (by the sentence): `ge_sigma2_equals_window_dispersion_on_block_loss`. ~~A seeded per-skb stream,
     g = 5; assert σ̂² within 10 % of the measured window dispersion at W = 201. Today 17.1–17.5 against 13.7.
     Green at g = 1 (2.8–3.0 against 2.9), which stays as the anchor.~~ **After review (2026-12-01):** as written the test is green on a {1, 10} mix (read / measured 0.90). Restated: run it on two declared mixes that bracket the sign, constant 5 (today 1.21 ×, red) and {1, 20} (today 0.67 ×, red the other way), with g = 1 as the green anchor. A statistic that passes both reads the sentence; the two-state form cannot.
   - Bounding test, specified by paper-recon §7 and not landed: `ge_batch_feed_orders_losses_before_receives`.
     ~~Assert the lumped feed reads within 5 % of the per-symbol feed for ≤ 20 arrivals per delta, and record the
     +75 % at 80 (g = 1).~~ **After review (2026-12-01):** a 5 % bound fails today at g = 1 (+18 %) and on the c8 leg 1 chain (+5.6 %). Restated as the bound the port supports: within 20 % for ≤ 20 arrivals per delta over g ∈ {1, 3, 5}, within 8 % for ≤ 5, and +82 % recorded at 80 (g = 1).
   - Bounding test for the lump (raptorpath-math): after a 3 % stream and one call of 15 000 losses and ≥ 2
     receives, mean burst = 1 000 and σ² in 1 982–1 999 (`ge_lump.py`).
   - Absolute anchors of the closed form: paper table DC 3.0, WiFi 2.9, LTE 3.8, satellite 5.1.
   - No dial. N = 1 and N = 2: a leg's σ̂² is unchanged by symbols on another leg.
   - Bind gauges owed: the 30-transition gate (cold share), max(1, ·), and σ² itself on `[SPAN]`.
   - Rule 17: assert 1 + 2(1 − p̂ − q̂)/(p̂ + q̂) apart from max(1, ·).
   - Witness: none on main today (σ² is not printed; `liveness-audit` row E08 is NG). The readout is the witness.
6. ~~**Falsifier.** A readout where σ² p50 on a leg is outside 0.85–1.05 × (2·gso/(p+r) − 1). Then lumping or the
   skb-size mix matters and the port's feed model is wrong.~~
   **After review (2026-12-01):** a reading below 0.85 × does not falsify the feed model: a skewed skb mix does that by itself (0.54 × at {1, 64}). The falsifier is a reading **above** 1.05 × the fit form on a row with no evictions (lumping larger than the port's), or a reading that disagrees with the port run on the row's own measured skb-size distribution.
7. **Cost and order.** Tests: host, math crate; a `GOLDEN_CAPTURE=1` re-capture only if the shared estimator
   changes. Readout: one short VM session, shared with R04's. Before E07's law change.

---

## E09 — RTTVAR stand-ins

1. **Triage.** Root input: the echo clock (E01). Covered: `s06-plost-resend.md` §2.1 (measured: `rvar_us` 0.5–1.6
   ms against a stand-in of 30–60 ms) and `s06-delete-plan.md` §1.3. **The P_lost half is deleted on main**
   (`a2262a4e`). Three knobs: adds a real reader, R = srtt + max(4·rttvar, g) + ack_delay_max (`three-knobs.md`
   §4), and already reports the same kind of pin in the toy (g binds on 77–97 % of ticks). ADR-0084: not touched.
2. **Sentence and formula.** What is left is χ's width (paper §4.6): the spread of the ARQ recovery time around
   1.5·SRTT.

   ```text
      σ_arq  =  max( 4·RTTVAR , SRTT/4 ) ,      RTTVAR := 0.125·SRTT   (sender_phases.rs:1317)
             =  SRTT/2                          on every evaluation
   ```

   Shape check:
   - The stand-in makes the max a constant multiple of SRTT. The SRTT/4 floor never binds (0 %).
   - With the measured mean deviation instead (`rvar_us`), the floor binds whenever RTTVAR < clock/16. Stored,
     19 809 leg-ticks (`rvar_clock.out`):

   | leg | rvar p10 / p50 / p90 (ms) | floor binds: app-echo srtt (today) | wire rtt as it reads today | queue-free loop |
   |---|---|---|---|---|
   | c2 | 0.12 / 0.49 / 1.14 | 1.000 | 1.000 | 0.628 (10 ms) |
   | c8 leg 0 | 0.10 / 0.47 / 1.32 | 1.000 | 0.999 | 0.625 (10 ms) |
   | c8 leg 1 | 0.58 / 1.61 / 3.85 | 1.000 | 0.999 | 0.750 (40 ms) |

   - So while the clock carries the standing queue, RTTVAR is not an input under either source: the law is
     σ_arq = c·SRTT with c = 1/2 (stand-in) or 1/4 (measured, floor pinned). On the queue-free loop the measured
     deviation would be live on 25–37 % of ticks, if it stays what it is today, which the logs cannot say.
   - No dial; order 0 in N (the worst-ε leg's clock).
3. **Provenance.** 1.5, 4, 1/4: none (paper §11.2 already lists them). 0.125: "RFC 6298's steady state", not a
   derivation (against today's clock the measured ratio is 50–100 times smaller). The effective c = 1/2: none.
   A measured RTTVAR: `rvar_us` exists as a gauge (RFC 6298 mean deviation, β = 1/4); it is not one of the
   parked `rec-dispersion-est` candidates, which were built for the recovery timer and failed their bar.
4. **Status: PLAN.**
   - **Now, docs only:** the ledger row (the 0.1 stand-in, its site and its test are gone; the reach is the opt-in
     χ arm) and one paper line in §4.6: "on the shipped arm RTTVAR = SRTT/8, so σ_arq = SRTT/2".
   - **Not now:** "one measured RTTVAR per leg". On today's clocks it would turn the floor into the law (bind
     ≥ 99.9 %, a defect by rule 18). It becomes a real input only on the queue-free clock, so it waits on E01.
   - **Owed whatever the input:** a derivation of the width itself (§11.2's χ row: 1.5, 4, 1/4). The sentence
     speaks of the spread of the ARQ recovery time; neither RFC 6298's deviation of echo samples nor a fraction
     of SRTT is that quantity. This belongs to the χ law's row, on an arm that is off by default and never runs
     on a tunnel.
   - **Stored-log check when E01's clock exists (no VM):** recompute the table's last column on that clock's own
     deviation. Prediction: floor bind 0.55–0.80 per leg, if the deviation stays at today's `rvar_us`.
5. **How to verify.**
   - Existing pin, green: `chi_rttvar_stand_in_is_an_eighth_of_srtt`.
   - Absolute (math crate, green today; add): χ(T_rem = 1.5·SRTT) = 0.5; χ(T_rem = 2.5·SRTT) = Φ̄(2) = 0.0228 at
     RTTVAR = SRTT/8.
   - A test that fails today, for the day the arm gets a measured input: two echo series with the same mean and
     deviations of 1 ms and 20 ms on a 100 ms loop must give different χ at T_rem = 2·SRTT. Today both give the
     same value.
   - Rule 17: assert 4·RTTVAR and SRTT/4 separately, and the max apart from both.
   - Bind gauge owed: the SRTT/4 floor (`[CHI]` prints `rttvar_src=srtt_eighth` and no bind count).
   - Witness: none in the stored rows for χ: `[CHI] n=0`, `RWM_COMPLETION_EXPOSURE=0` on Stage A. For the deleted
     half: `plost > 0` on every tick of the copy-era arms (B0 1 466/1 466 and S1 2 934/2 934 at c2; 1 252/1 252
     and 2 505/2 509 at c8) and on 0 of 2 919 / 2 484 ticks of the no-copy arm S2, which is what main ships now.
6. **Falsifier.** For "inert today": a stored cell where rvar/srtt exceeds 1/16 on more than half the ticks (none
   in Stage A). For the 25–37 % figure: the deviation of the honest clock differing from today's `rvar_us` by
   more than 2 ×.
7. **Cost and order.** Docs only now. The measured input waits on E01. If three knobs lands, its R is the reader
   to audit, with the same floor-bind gauge.

---

## E10 — the receiver's srtt for the refresh clock

1. **Triage.** Root input: the receiving endpoint's own sender, read through `publish_tx_view`. Covered:
   `liveness-audit.md` row E10 (the latch per row), `perleg-clock-paper.md` §0 (the refresh is left out), node
   `rec-fix-refresh-clock` (blocked on the store fix). Three knobs: models the same refresh, does not replace it.
   **ADR-0084 frozen:** the refresh sits on the reliable-only branch (site C12, `rho-step-sites.md`); the input
   fix below reads no ρ and does not need that site to move.
2. **Sentence and formula.** The refresh re-advertises a stalled hole once the previous advertisement's answer is
   overdue. Its clock should be the loop report → retransmit arrival, as the receiver sees it.

   ```text
      shipped:   srtt_recv  =  max over live legs of  ( Copa srtt of this endpoint's own sender ,
                                                        else its estimator EWMA , else the 50 ms seed )
   ```

   Shape check on a one-way transfer:
   - ~~the receiving endpoint sends one or two symbols, so each leg has one echo sample or none;~~
   - **After review (2026-12-01):** at most two: c8 leg 0 shows `n2` on some rows, c2 and c8 leg 1 at most `n1`.
   - N = 1: the one sample, frozen for the row (c2: 7.2–21.6 ms, 30/30 rows, `sig_us=-/n1`);
   - N = 2: one leg sampled (13 ms on the row read), the other on the seed, and the max picks the seed (c8:
     50 000 µs on 30/30 rows);
   - so the value steps with the path count and measures nothing about the loop.

   | cell | today, srtt_recv | today, refresh = clamp(2·srtt, 25, 100) | with the wire clock as it reads today | with the queue-free loop |
   |---|---|---|---|---|
   | c2 (N = 1) | 7.2–21.6 ms, one sample | 25 ms on 15/30 rows, 25.3–43 ms on 15 | 2·(138–166) → 100 ms, the cap | 2·10 = 20 → 25 ms, the floor |
   | c8 (N = 2) | 50 ms, the seed | 100 ms on 30/30 rows | 2·(624–905) → 100 ms, the cap | 2·max(10, 40) = 80 ms, free |

   So while the standing queue lasts an honest clock pins the refresh at its cap on both cells (at c2 that is 2.3–4
   × slower than today), and once the queue is gone it pins c2 at the floor and frees c8 only.
3. **Provenance.** The max over legs: none. The seed: declared. "The receiver's sender's clock stands for the
   data sender's": none, and false on a one-way transfer. Factor 2 and the [25, 100] ms clamp are C07's (underived).
4. **Status: PLAN.** Three sources for the receiver's clock; the pick belongs with C07's cadence derivation:

   | source | wire change | exists today | note |
   |---|---|---|---|
   | (a) the receiver measures the loop itself: first report naming a hole → arrival of that seq's own datagram, EWMA per leg | none | no | the sentence's own quantity, sender dwell included. A hole closed by decode gives no sample (at c2 Auto decode closes 85 % of holes at 7.7 ms; resend-closed ones take 229 ms). The wire does not mark a resend, so a late original counts too and reads short under reorder |
   | (b) the receiving endpoint's own wire RTT per leg (E05's mirror) | none | yes, and it is the data sender's wire clock: per row the two agree within ~~0.92–1.07~~ 0.92–1.08 (**After review (2026-12-01):** with S1 included, 90 leg-rows), median 1.00, on both cells and both c8 legs (`recv_wire.out`) | refreshes during the transfer (31–54 ticks per row read); report up plus data down on the wire; no sender dwell |
   | (c) the data sender publishes c_j to the receiver | a field on the data path | no | only as honest as E01 |

   Recommended shape: (a), with (b) as the cold chain before the first sample (information availability, not a
   mode). (c) is the conditional plan if the coordinator wants one clock end to end: it waits on E01.
   - **Paper first:** §7.1's refresh line and A.6 line 4 write "SRTT" with no source. They name the clock's source
     and its cold chain before any code.
   - **Trap to avoid:** swapping `srtt()` for `srtt_measured()` in the max. At c8 that reads leg 0's single 13 ms
     sample, and the refresh falls from 100 to 25 ms on a value that is still not a measurement.
   - **Stored-log check, done (post-hoc, `recv_wire.py`):** the receiver's `wrtt` per leg against the sender's on
     the same row. c2: 138–166 ms on both sides (app-echo 247 ms). c8 leg 0: 128–141 on both (app-echo 292–426).
     c8 leg 1: 624–905 against 606–903 (app-echo 642–1 192). So the receiver already holds a wire clock equal to
     the sender's, with no publish and no new field.
   - **VM:** none of its own. It rides `rec-fix-refresh-clock` with C07. Prediction for that stage, sources (a) or
     (b): the refresh is at the 100 ms cap on ≥ 90 % of evaluations at c2 and c8 while the store defect stands
     (2·clock ≥ 250 ms). So until the store fix, the change replaces a seed or a stale sample by a pin; that is
     why the node is blocked there. After the store fix: c2 at the 25 ms floor, c8 near 80 ms.
5. **How to verify.**
   - Red today: `refresh_clock_does_not_step_with_an_idle_second_leg`. ~~One-way sim transfer, leg 0 loop 10 ms;
     add a live, unsampled second leg. Today the refresh goes from clamp(2·x₀) to 100 ms. Must be unchanged.~~ **After review (2026-12-01):** the test must say how legs aggregate, which is C07's open derivation. Two cases. (i) A live leg with **no sample** must not contribute: today it brings the 50 ms seed and the refresh goes to 100 ms; must be unchanged. This is red today under any aggregation. (ii) A leg **with** samples contributes by the declared rule: with the max kept, an idle 40 ms leg moves the refresh from 25 to 80 ms, as the N = 2 anchor below says, and that is not a defect of the input. Whether the max is right (a hole on the 10 ms leg clocked by the 40 ms leg, E11's question) is decided with C07 and the per-leg clock.
   - Red today: `refresh_clock_is_measured`. After 10 s of one-way transfer with loss, the clock's sample count is
     ≥ 10 and its last sample is younger than 10 s. Today the count is 1 (N = 1) or 0 (N = 2).
   - Absolute: N = 1, loop 10 ms gives 25 ms (floor); N = 2, loops 10 and 40 ms give 80 ms; loop 60 ms gives 100
     ms (cap).
   - No δ. ρ: the clock must be identical at ρ ∈ {0.97, 0.99, 1}; which timer reads it below 1 is ADR-0084's.
   - Bind gauges: `[QCLK] site=receiver` already prints w_us min/p50/max and the σ count; add the floor and cap
     bind fractions and the sample count.
   - Rule 17: assert the unclamped 2·clock apart from the [25, 100] ms clamp.
   - Witness: `[QCLK] site=receiver evals > 0` with a sample count that grows between lines.
6. **Falsifier.** For (b): a cell where the receiver's `wrtt` and the sender's differ by more than 1.3 × on a leg
   (none in Stage A), or where it stops refreshing on a one-way transfer. For (a): fewer than one sample per 10 s,
   which would leave it on its cold chain. Expected at c2: about 220 holes/s, so about 33 samples/s at Auto (15 %
   closed by a resend) and about 210/s at Bulk (95 %).
7. **Cost and order.** Engine change, receiver only for (a) and (b). Ships with C07 in `rec-fix-refresh-clock`,
   which waits on the store fix. (c) also waits on E01. Host tests can be written now.

---

## E12 — SendRateAnchor

1. **Triage.** Root inputs: the sender's own send times, and srtt (E01) to size the bucket and the window. No
   derivation doc; node `model-fix-paper-p3` (paper only). Three knobs: L4 keeps the span, so not replaced.
   ADR-0084: not touched.
2. **Sentence and formula.** A* is the number of symbols sent during one recovery deadline, N_δ = rate·D (paper
   §5.3).

   ```text
      shipped:   rate  =  max over the window of ( bucket count / bucket Δt )
                 bucket = clamp( srtt/2 , 5 ms , 250 ms ) ,   window = clamp( 8·srtt , 0.5 s , 10 s )
                 A*    =  clamp( ⌈rate · b(δ) · srtt⌉ , 1 , W )
   ```

   Shape check:
   - symbols/s × s = symbols; order 0 in N (one aggregate anchor); A* is continuous in δ through b(δ);
   - the sentence is a count over D, and the formula rebuilds it from a peak rate: on a sender that pauses
     (`paused=77 %` on the c8 row read) the peak rate times D covers more time than D;
   - the two clamps read a dishonest clock. With today's srtt (246 ms at c2; 290–1 040 ms at c8) the bucket is
     123 ms at c2 and at its 250 ms cap whenever the worst leg's rtt is above 500 ms. With c_j = 10 ms the bucket
     sits on its 5 ms floor and the window on its 0.5 s floor, on every tick (c_j = the queue-free loop);
   - **A* is pinned today.** ~~Stored `[SPAN]`: the ask ar·b·rtt is 796–5 500 against W = 201–263; A* = W on 100 %
     of ticks, every arm, both cells.~~ **After review (2026-12-01):** the first half is the reading, the second an inference. The printed `a_star` is the value cached at the last taper refresh (`emit_source.rs:546–559`, `:621`), clamped at the window size of that moment; it equals the printed `wsize` on 4–9 % of ticks, is above it on 84–93 % and below it on 2–10 % (`astar_eq.out`). `stored.py`'s "a_star ≥ 201" cannot show a pin. What the rows do show: the ask is 3–20 × W on 100 % of ticks, so the clamp must bind at every refresh. A bind counter at the compute site is owed before the ledger says PINNED. With the honest clock:

   | cell, arm | ask today (p50) | pinned today | ask with the queue-free loop (p50) | pinned then |
   |---|---|---|---|---|
   | c2 Auto (three arms) | 2 088–2 122 | 1.000 | 86–87 | 0.003–0.008 |
   | c8 Auto, leg 0's clock | 2 727–3 939 | 1.000 | 94–96 | 0.006–0.011 |
   | c8 Auto, leg 1's clock | | | 376–382 | 0.999–1.000 |

   Stage A has no Bulk rows. By arithmetic (b = 2) the Bulk ask is twice Auto's: pinned today, and about 172–192
   against W ≥ 201 on a 10 ms loop, just under the clamp.

   The honest column takes the queue-free loop, the clock the paper's derivation names (RTprop, §5.3 and §11.3).
   With the wire clock as it reads today (131–166 ms on the fast legs) the ask is still about 1 100–2 500 and A*
   stays pinned. So the anchor's value matters nowhere today, and at c2 everywhere once D reads the queue-free
   loop.
3. **Provenance.** Windowed max: cited (BBR's filter family). 1/2, 8, 5 ms, 250 ms, 0.5 s, 10 s: **none**, and
   neither clamp has a bind gauge. Gap quarantine: declared (paper §2.6 hygiene law).
4. **Status: PLAN.** Two ways to close it; the pick is the coordinator's:
   - **(P) paper only** (the ledger's fix class): record the six constants as declared in §5.3 and §11.2, add the
     two bind gauges. Cheap; leaves six constants and the E01 dependency.
   - **(C) count form** (recommended): read the sentence directly.

     ```text
        A*  =  clamp( #{ symbols sent in (now − D, now] } , 1 , W )
     ```

     No rate, no bucket, no window, no srtt beyond D itself; cold start is exact; an ack flood cannot poison it.
     It differs from the shipped form only where the sender is not sending steadily. Needs the paper text first
     and one sentence on whether a paused sender's span should shrink (I read §5.3 as yes: the span is what was
     sent within the deadline).
   - **Host fixture before either lands** (the anchor on a mock clock, srtt = 10 ms so D = 10 ms at Auto): send
     steadily at 10 000/s for 1 s, pause 100 ms, resume. Prediction at the first send after the pause: shipped
     A* = 100 (the max holds the pre-pause rate for its 0.5 s window), count form 1 (nothing was sent in the last
     D). At the steady source the two agree within one bucket's quantisation (≤ 64 symbols per 5 ms bucket, an
     over-read of up to 1.4 × at 9 000/s). The one c8 sender line read shows `paused=77%`, so pauses are not a
     corner case; their share over all rows was not tallied.
   - **VM:** none of its own. A* is pinned until S01 reads an honest clock; the first session that carries S01's
     fix reports `a_star` unpinned at c2 Auto (predicted p50 87, bind ≤ 0.01) as E12's witness.
5. **How to verify.**
   - Red today (under C's sentence): `a_star_is_the_count_sent_in_d`: the pause fixture above; assert A* equals
     the count sent in the last D within 1 symbol. Today 100 against 1.
   - Absolute: steady 10 000/s, D = 20 ms gives 200; D = 10 ms gives 100; cold (no send yet) gives 1.
   - Dial: A* at δ = preset · {0.98, 1, 1.02} for the three presets, no step above the slope bound (through b(δ)).
   - N = 1 and N = 2: the same total send process split over one or two legs gives the same A* (aggregate anchor).
   - Bind gauges: A*'s [1, W] clamp (add a bind fraction to `[SPAN]`); under (P) the bucket and window clamps.
   - Rule 17: assert the unclamped ⌈rate·D⌉ (or the count) apart from the [1, W] clamp.
   - Gauge fix either way: `[SPAN] ar=` calls `rate(now, 50 ms)`, a 0.5 s window, not the law's 8·srtt.
   - ~~Witness: `a_star < wsize` on at least one tick of the row.~~
   - **After review (2026-12-01):** not a witness: the printed pair already shows `a_star < wsize` on 2–10 % of ticks today, from the cache. The witness is the bind counter at the compute site reading below 1.
6. **Falsifier.** For (C): a steady-source cell where the count over D and peak rate × D differ by more than one
   bucket's quantisation; or a lower decode share than main at equal r on a pausing source, which would say the
   wider span after a pause was load-bearing.
7. **Cost and order.** (P) docs plus two gauges. (C) paper text, then a small engine change with a
   `binid: expected-change` line. Live only after S01 and E01; no VM before that.

---

## E13 — lifetime echo minimum ℓ̂ (gauge branch `slaw-gauge`, not on main)

1. **Triage.** Root input: every echo sample since the sampler started. Covered in full: `store-law-r68.md` §2
   (verdict, candidate), `sampler-design.md` §2.2 and §7 (deleted under O1 (b)), `m1-plan.md`. Three knobs: narrows
   the reach, does not replace: at finite T the store is bounded by rate·T (L7), so the store law and its inputs
   matter at T = ∞. ADR-0084: not touched (the law has no ρ input).
2. **Sentence and formula.** The queue-free loop of leg i.

   ```text
      shipped (gauge):   ℓ̂_i  =  min of every echo sample of leg i since the first
      proposed:          q(δ)·F̂_i  in place of  q(δ)·ℓ̂_i ,   F̂_i = the floor the law already holds (R6.7 C, or sampler-design's median floor)
   ```

   Shape check: ms; order 0 in N; δ enters only through q(δ). The minimum of a growing sample count has no limit
   under jitter (0.3–1.6 ms lower per doubling up to 4 200 samples), so ℓ̂ is a function of how long the leg ran
   below its knee, or of its first window; neither is a path constant.
3. **Provenance.** min: measured. "Never expires": declared. q(δ): cited (RFC 8289). F̂: measured; its K and its
   statistic are O1's.
4. **Status: PLAN**, nothing new derived here. ℓ̂ leaves the law; it stays a gauge. What replaces it is decided by
   owner question O1 (`sampler-design.md` §6) after M1:
   - **VM stage M1** (`m1-plan.md` §A): prebuilt gauge binary `e410d640`, Bulk, static pools, one replicate; smoke
     plus D/G twins at c3-25 W 12, c3-25 W 108, c2-100 W 16, c3j0-25 W 112; about 1 h.
   - **Predictions, as registered there:** D1 median drift ≤ 0.3 ms, minimum ≥ 7 ms and IQR ≤ 10 % across native,
     4 and 36 pooled windows; IQR_F 2.77–3.49 ms at c2 and 4.22–5.33 ms at c3; g_R ∈ [0.84, 1.06] at both cells.
   - **Already checked on stored rows** (`r68allow.out` §6): swapping ℓ̂ for F̂ moves the allowance by +0.31 ms; the
     c2 shortfall goes from +1.69 to +1.38 ms, still short. So this row does not close F07.
5. **How to verify.**
   - Red on the gauge tree: `floor_is_stationary` on the s60 replay (`s60replay.py`): the law's q-term input may
     not move by more than 0.2 ms between 15 s and the end of a row. ~~ℓ̂ moves 0.37–1.11 ms on the c2 floor pools;
     F_c converged within 0.18 ms (c2) and 0.55 ms (c8 leg 0).~~ **After review (2026-12-01):** the first half stands. The second is not a green side: 0.18 and 0.55 ms are the distances of F_c from its W → 0 pool-slope extrapolation (`store-law-r68.md` §2.4), not a drift over time, and 0.55 would exceed the 0.2 ms limit anyway. The replacement floor's drift between 15 s and the end of a row has not been read. Owed, as a stored-log fit on the 18 c2 floor-pool rows of s60: |F̂(15 s) − F̂(end)| per row, F̂ over the K = 8 lowest-n windows so far. Prediction: ≤ 0.25 ms on ≥ 16 of 18 rows (the floor's row sd is 0.10–0.25 ms, R6.7 §1.1). Note the size of the stake: q(δ) ≤ 0.1, so even ℓ̂'s 1.11 ms moves the q-term by 0.11 ms.
   - Absolute: q(δ)·F̂ at c2 Bulk = 0.868 ms (F_c 8.68 ms, q 0.1); at the three presets q = 0.05, 0.0667, 0.1.
   - Dial: ±2 % continuity of q(δ)·F̂ through the presets (q is `codel_setpoint_q`, already pinned).
   - N = 1 and N = 2: a leg's F̂ is unchanged by another leg's samples. The multi-leg half-gap coupling is deleted
     with ℓ̂ and has no replacement (`sampler-design.md` §4.2 item 1): that needs its own two-leg rows.
   - Witness: `[SLAW] l=` and the window count `nk`; on main's E seat no window closes (`liveness-audit`).
6. **Falsifier.** M1 D1: the window median drifting more than 0.3 ms with the pooled count under jitter. Then the
   median floor is not count-free and O1 falls back to (a), the count-matched minimum ladder.
7. **Cost and order.** VM (M1, tools-only harness change, no build), then an owner call, then a law change with a
   battery. Ships with F07, F01, E14. Does not wait on the clocks: the law reads its own echo windows.

---

## E14 — boot brake b̂₀⁺ (gauge branch `slaw-gauge`, not on main)

1. **Triage.** Root input: the first 8 window minima against a long-run minimum that is seconds old. Covered in
   full: `count-rule.md` §2, `sampler-design.md` §1.1, §2, §5 (row committed as `acb62033`). Three knobs and
   ADR-0084: as E13.
2. **Sentence and formula.** The zero-load gap between the window minimum the law steers and the long-run
   minimum it anchors on, at the operating window's sample count.

   ```text
      shipped (gauge):   b̂₀⁺_i  =  max over k = 1..8 of ( T̂min_{i,k} − m̂_{i,k} )
      the sentence:      b(n)    =  M₀(n) − M₀(∞) ,   M₀(n) = zero-load expected minimum of n samples
   ```

   Shape check: ms; order 0 in N; no dial. The sentence is a falling function of n; the estimator reads it at the
   boot count, as the largest of eight start-transient values, so one window sets it. Stored: from the floor's
   count to the knee's count the true brake falls by 3.2 ms (J = 0), 4.6 / 4.2 ms (J = 5) and 1.6 ms (c2); b̂₀⁺
   reads 4.0–5.4, 3.3–12.6, 6.4–103.4 and 2.0–4.1 ms on the same rows. `k ≤ 8` is an index predicate.
3. **Provenance.** K = 8: none. max: none. m̂: Copa's 10 s minimum (E03, another worker's). The sentence's M₀(n):
   measurable only from zero-load samples at counts ≥ n (`sampler-design.md` §2).
4. **Status: PLAN**, nothing new derived here. b̂₀⁺ leaves the law under both answers to O1:
   - O1 (b), the median law: both sides are the same count-free statistic, so the brake is 0 by construction, and
     its job moves into the choice of the spread S;
   - O1 (a), the minimum law: the zero-load ladder M₀(n) replaces it, with ≥ 24 zero-load windows needed and no
     start-up answer.
   - **VM stage:** M1, as E13, same predictions.
   - **Stored-log fits already done** (`sdalign.out` B, C): the floor arm's window median spans 0.10 / 0.39 /
     0.54 / 0.11 ms across replicates (J = 0, 61c, 61a, c2), against 1.4–96 ms for the F built on b̂₀⁺.
5. **How to verify.**
   - Red on the gauge tree: `floor_does_not_spread_across_replicates` on the 61c and 61a rows (`sdalign.py`): the
     law's floor may not span more than 1 ms across six replicates of one arm. F = min(m̂, ℓ̂ + b̂₀⁺) + b̂₀⁺ spans
     9.0 and 95.6 ms.
   - Red on the gauge tree: `one_window_cannot_set_the_floor`: replace one boot window's minimum by +100 ms (the
     61a G12 s42 r5 case); the floor may move by at most 1/K of it. Today it moves by all of it.
   - Absolute: under O1 (b) the brake term is exactly 0 at N = 1 and N = 2.
   - Mode screen: no predicate on k, t or a count in the law (`store-law-r67.md` §3).
   - Bind gauges owed under O1 (b): the share of windows extended past 250 ms by the M = 10 draw rule; and the
     min(m̂, ·) branch, which binds on 0 windows on 64 of 71 c3 rows (degenerate, deleted with it).
   - Witness: `[SLAW] b0p=`, `b0k=`.
6. **Falsifier.** M1: g_R outside [0.84, 1.06] at either cell, or a median that is not count-free. Then the brake
   is not removable by a change of statistic, and (a)'s ladder is owed with its start-up gap.
7. **Cost and order.** As E13: M1, then O1, then the law change with F07 and F01. Two blocking items stay open
   whatever O1 says (`sampler-design.md` §4.2): re-anchoring after a delay drop, and the multi-leg coupling.

---

## E06 — the loss feed (not in this group; added after review, 2026-12-01)

The ledger's E06 says OK: "fed loss matches per-datagram truth 0.95–1.03 × at c2, c3 and both c8 legs". Stage A
(`plc_rows.out`; fed loss = `plc` at the end of the row, truth = the harness's datagram counter):

| cell, arm, leg | rows | fed / truth, min / median / max | rows above 1.1 | `dgq[full=]` median | excess / `full` |
|---|---|---|---|---|---|
| c2, all three arms | 30 | 1.00 / 1.00 / 1.00 | 0 | 0 | |
| c8 B0, S1 (copies), both legs | 36 | 0.99 / 1.00 / 1.01 | 0 | 0 | |
| **c8 S2 (no copies), leg 0** | 12 | **1.26 / 1.46 / 2.12** | 12 | 6 086 (3 676–16 347) | 0.98 / 1.00 / 1.00 |
| c8 S2, leg 1 | 12 | 0.97 / 1.00 / 1.28 | 1 | 0 (max 1 352) | |

- **Mechanism (the gauge's own definition, `net/diag.rs:750–767`; the eviction itself is quinn's and was not read).** `full` counts hand-offs that met a byte-full quinn send
  buffer, the eviction predicate. An evicted datagram took a per-path sequence number and never reached the wire,
  so the peer's tracker charges it as a gap. The fed excess over wire loss equals `full` within 2 % on every row.
- **What it is.** The sender's own drops read as path loss. It appears on the no-copy arm at c8, which is what
  main ships. My first pass printed 1.22 for this leg (`stored.out`, tick median) and did not follow it up.
- **Effect on E07 at c8.** Every "against truth" share on c8 S2 leg 0 is against the wrong reference: the
  estimator was fed 1.26–2.12 × the wire loss. The E07 tables above use the c2 leg and c8 leg 1, where the feed
  is honest on 59 of 60 rows (one c8 S2 leg 1 row reads 1.28), so the cause and the port match stand. Any c8 prediction must be scored against
  `plc`, or on rows with `full = 0`.
- **Effect on E08 at c8.** Evictions fall in runs and enter the same transition counts as channel loss, so σ² on
  c8 S2 leg 0 mixes the channel with the sender's drops. The r_sat-inverted σ² ≈ 20 at c8, and
  `rate-overprovision-fix.md` §3's "c8's r above the predicted r_sat is in σ²", are read on those rows. They are
  not readings of the channel.
- **Effect on the rate law.** ε̂ of c8 leg 0 is inflated by about 1.5 ×, toward leg 1's 0.05, so which leg is the
  worst-ε leg changes more often, and r follows.
- **Plan.** Ledger: E06 gets DISHONEST-INPUT(c8, no-copy arm), with `plc_rows.out` as evidence, and E07, E08 and
  R02 note it. Fix direction (not derived here): do not evict, or do not count an evicted datagram as sent. The
  hand-off gate refuses a first send into a full buffer; prediction for its stored and future rows: `full = 0`
  and fed / truth back in 0.99–1.01 on c8 leg 0. If `full` stays above 0 under the gate, the eviction is on a
  sender the gate does not cover (resends, repairs), which is E15's pair.
- **Red test (host):** fill a path's send buffer, hand off 100 more datagrams, deliver the rest without loss;
  assert the path's fed loss is 0. Predicted today, from the code read: 100 / sent.
- **Witness:** `dgq[full=] > 0` with `dgev` on the same row.

---

## E15 (context only)

Already diagnosed (`inflight-count.md` on `inflight-diag`): two uncharged recovery senders. One link to this
group: its expiry backstop max(4·SRTT, 250 ms) reads `p.srtt()` (E02), so after E02 and E01 the backstop's clock
moves; the backstop's bind gauge exists on `perleg-phase-a` (A0).

## Order across the group

0. **After review (2026-12-01):** E06 first: a ledger verdict now, and a check of the hand-off gate's stored rows for `full = 0`. Until
   then no c8 reading of ε̂ or σ² on the no-copy arm is a reading of the channel.
1. Docs and host tests now, no dependency: E09 (ledger row, paper line), E04 (paper text, host test), E07 and E08
   (red tests, paper §2.6), E10 (paper line, host tests), E12 (coordinator pick).
2. One guard session: E02's rebase rides the Phase A stacked guard.
3. One short VM session: E08's σ² readout with R04's (`rate-fix-rate-readout`); M1 for E13 and E14.
4. After owner calls: E07's law change (needs E08's statistic and the memory N; ships with R04's fix), the store
   law with E13, E14 and E04's deletion.
5. After the clocks (E01) and the store fix: E10 with C07, E12's witness, E09's measured input.

## Ambiguities settled here

- "Honest clock" is given twice, as the wire clock reads today and as the queue-free loop, because they differ by
  13–90 × on these rows and the rows' outputs differ with them.
- Status is DERIVED only for E02. E04, E08 and E09 have a derived diagnosis and an open fix, so they are PLAN.
- E13 and E14 get no new derivation: `sampler-design.md` and `m1-plan.md` already hold it; the blocks cite them.
- The ports model loss as netem does (per skb, constant g). The skb-size mix on the VM is not printed; one mixed
  case (g ∈ {1, 8}) is in the E08 table.
- Stage A is all Auto. Every Bulk statement here is arithmetic or a plan, not a stored reading.
- **After review (2026-12-01):** the tarball's other folder, `r1/diag-ld`, is c2 Realtime at 100 MB, a different stage. No number here
  comes from it; the stored-log scripts now refuse it (`guard.py`).
