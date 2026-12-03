# Plan 69c1 G3 at c8: the in-order delay prediction scored, and the goodput loss split

Rows: `docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz`, cell c8-100, 12 rows each of B (BASE, main `3906ac6f`), R4
(CAND, `bbr_rs` alone) and Z (CAND with both arms off). Seeds 42 and 7, 6 reps each.

Scripts, run from the repo root (each output sits beside its script):

| run | output |
|---|---|
| `python3 -I docs/derivations/bbrrs-c8-delay/waits.py docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz c8-100` | `waits-69c1.out` |
| `python3 -I docs/derivations/bbrrs-c8-delay/g3_69c1.py` | `g3_69c1.out` |
| `python3 -I docs/derivations/bbrrs-c8-delay/g3_69c1.py docs/l1-raw/hoff69/69b/k/diag-ld.tgz` | `g3_69c1-k69b.out` |

- `waits.py` is unchanged except for its `PAIRS` list, which adds the G3 arm names (CAND − BASE, Z − BASE). Its default output still reproduces `waits.out` byte for byte.
- `g3_69c1.py` reuses `waits.py`'s row readout. It adds the clause-by-clause score of `bbrrs-c8-delay.md` §6 (Part 1) and the transfer-time split (Part 2).
- The K output is there only for Part 2's replication check. Its Part 1 scores K against a band that was derived from K, so it carries no information.

"Measured" means a gauge read off the rows. "Inferred" means a reading of measured quantities that the rows do not establish on their own.

## 1. Timing of the prediction

- **When the band was written.** `bbrrs-c8-delay.md` §6 was first committed in `789922d9` at 10:51:49Z, with the ratio band, the row ranges and the rank clause. `03f65602` (11:13:11Z) added two witnesses (`[SUCC]` open holes − room; leg-0 wire against queue) and one falsifier (the open-hole step). The band was merged to main in `10e9d10d` at 11:17:52Z.
- **When G3 ran.** G3's rows were complete at 10:35:29Z, so every version of the prediction postdates the data.
- **Why it still counts.** By the coordinator's record, nobody had read G3's rows before 11:17:52Z; the repo cannot check that. The prediction is therefore registered before reading, not before the run.
- **What it is not.** It is a replication of K, not a §9.1 confirmation (reg-bbrrs-alone): the same binaries and seeds, §8 had already registered 1.342, and the witness bands were set from K's values.
- **Which version is scored.** The scorecard reads the merged version, `03f65602`.

## 2. Scorecard: `bbrrs-c8-delay.md` §6, c8 `inorder_delay_mean`

Measured; `g3_69c1.out` Part 1.

| clause | predicted | G3 | |
|---|---|---|---|
| R4/B median | 1.35–1.50 | **1.430** (6 205 / 4 338 ms; the score's x = +43.03 %) | PASS |
| R4 rows | 6.0–6.9 s | 5.61–6.79 s; 3 of 12 below 6.0 | MISS |
| B rows | 3.8–5.3 s | 3.71–4.85 s; 1 of 12 below 3.8 | MISS |
| R4 rows above all B rows | ≥ 11 of 12 | **12 of 12** (rank-minp p 0.0001, FLAGS) | PASS |
| store pinned, every B and R4 row | ≥ 0.70 | 24 of 24; 0.733–0.865 | PASS |
| SACK prefix at cap | ≥ 0.95 | 24 of 24; 0.958–0.980 | PASS |
| `[SUCC]` open holes − room, both arms | 500–850 | 24 of 24; 577–759 (medians B 650, R4 708) | PASS |
| κ | 1.05–1.30 | 24 of 24; 1.094–1.208 | PASS |
| R4 Q1 | 150–250 ms | 179–239 ms | PASS |
| R4 W1 | < 100 ms | 81–91 ms | PASS |
| R4 leg-0 wire occupancy below B's | ≥ 500 | −919 datagrams | PASS |
| quinn's leg-0 queue absorbs | < 1/3 of the cut | +154, 0.17 of it | PASS |

Falsifiers:

| falsifier | G3 | |
|---|---|---|
| a B or R4 row unpinned (< 0.5) with D < 1 s | none | not triggered |
| κ differing between arms by more than 0.1 | R4 − B −0.025 (medians 1.151 / 1.177) | not triggered |
| `[SUCC]` open-hole step far from the room step | +625 against +566 (1.10); about +560 with the drain's hole-seconds taken out (`bbrrs-c8-delay.md` §2) | not triggered |
| R4/B outside 1.2–1.7 | 1.430 | not triggered |

- **Accounting closure.** D_rt ratio 1.466, room ratio 1.468, measured source-phase D ratio 1.447.
- **Additive split of ΔD** (arm means, +1 843 ms): queue +159, wire −157, hole wait +1 841 (99.9 %).
- **Per-leg split** (R4 − B, datagrams):
  - leg 0: wire −919, queue +154;
  - leg 1: wire −244, queue +372.

Both are as in K and 68.

**Reading.** The ratio, the rank clause, every witness and every falsifier land as registered.
- The two absolute row ranges miss low by up to 0.4 s, in both arms. G3's level is about 10 % below K's (B median 4.34 s against 4.79 s; R4 6.21 s against 6.43 s), while the ratio holds.
- The ranges were the band's only absolute-level claim. The accounting in §2 of `bbrrs-c8-delay.md` predicts ratios, not levels.

## 3. Z at c8

Measured; `waits-69c1.out` and `g3_69c1.out`.

| Z / B | measured |
|---|---|
| in-order delay | 1.034 (median 4 487 against 4 338 ms) |
| goodput | 1.005 |
| hole room | 1.058 |
| D_rt | 1.057 (against 1.060 measured) |
| leg 0 wire / queue | −95 / +87 datagrams |
| transfer time | −0.05 s |

Z pins the store as B does (0.786 against 0.784), with the same κ (1.172). With both arms off, the candidate reads as main at c8, within the cell's resolution (in-order delay q95 |x| 0.125, goodput 0.014; the G3 host score).

## 4. The c8 goodput loss (R4/B 0.973)

Goodput is bytes / T, with T the driver's `mean_s`. Each row's T is split at the client tick where the source stops emitting new symbols:

```text
T  =  T_src + T_tail
```

T_tail is the drain: the time from the last emission until the in-order frontier reaches it.

### 4a. Measured

Arm means, 12 rows each; `g3_69c1.out` Part 2.

| | B | R4 | Z |
|---|---|---|---|
| goodput, Mbit/s | 98.58 | 95.63 | 98.67 |
| T, s | 48.70 | 50.20 | 48.65 |
| T_src, s | 44.35 | 44.50 | 44.37 |
| T_tail, s | 4.35 | 5.70 | 4.29 |
| source rate, symbols/s | 11 446 | 11 407 | 11 441 |
| paused, % of source-phase ticks | 78.1 | 78.4 | 78.1 |
| quinn tx leg 0 / leg 1, datagrams/s | 9 855 / 1 976 | 9 771 / 2 001 | 9 857 / 1 968 |
| wire datagrams per source symbol | 1.055 | 1.038 | 1.053 |
| leg 1's share of the wire | 0.177 | 0.171 | 0.177 |
| `[SUCC]` open holes, source phase | 1 854 | 2 478 | 1 931 |
| resends placed in the tail | 1 884 | 2 439 | 1 954 |
| tail resends per second | 434 | 431 | 460 |
| quinn queue in the tail, leg 0 / leg 1, datagrams | 6.0 / 0.6 | 8.1 / 4.8 | 1.2 / 0.6 |
| `dgq` full events | 0 | 0 | 0 |

- **R4 − B: ΔT = +1.499 s** (T ratio 1.031; median goodput 0.9732).
  - The source phase carries +0.150 s (10 %). That is the tick resolution of the split (0.25 s) and a 0.34 % lower source rate.
  - The drain carries +1.349 s (90 %).
  - Given the tick phase, the drain's share is roughly 75–100 %, not a sharp 90 %: T_src reads 44.400 s on 10 of 12 B rows, so the source-phase part sits at the split's resolution.
- **Z − B: ΔT = −0.046 s.**
- **The drain is where the time goes.** R4 places +555 more resends in the drain, at the same resend rate as B (431 against 434 per second). Its `[SUCC]` open holes read +625 above B's, but that is a source-phase time mean (whole-transfer hole-seconds over source-phase time), not a count at the start of the drain.
- **Closure.** +555 resends / 434 per s = 1.28 s. The measured drain gap is 1.35 s. The holes sum, +625 / 434 per s = 1.44 s, treats a time mean as a drain-start count, so it is only a rough cross-check.
- **Correlations.** Over the 24 B and R4 rows, T_tail follows the source-phase in-order delay with r = +0.80. Within an arm it does not: within B r = +0.56, within R4 r = −0.003. The pooled figure is the arm split, not a dose-response. On K's rows the size differs: the arm-mean slope dT_tail/dD_src is 0.27 against G3's 0.72, and within an arm r is −0.32 (B) and −0.60 (R4), n = 6.

### 4b. The alternatives

Measured where stated.

- **Paused sender × rate: no.** The source phase runs at the same rate in both arms (0.997) with the same paused share (78.4 against 78.1 %). The whole source-phase difference, +0.15 s, sits at the split's tick resolution, so pause × rate, any cwnd limit and any slow-leg window acting during the source phase together cost at most about 0.3 % of goodput, against the 2.7 % lost.
- **The pause does not set the source rate.** K's gate arm G pauses 0.6 % of the time and emits at 11 400 symbols/s, the same rate as B and R4 (`g3_69c1-k69b.out`). Its 1.111 × B goodput at K is again all drain: T_tail −5.16 s, T_src +0.17 s.
- **Slow-leg window, cwnd-limited time, retransmits on the slow leg: not the carrier.**
  - In the drain, quinn's queues are near empty in both arms (leg 1 under 5 datagrams), so the drain is not queue-bound.
  - R4 puts less on the wire per symbol (1.038 against 1.055) and a smaller share on leg 1 (0.171 against 0.177).
  - Its tail resends lean slightly more on leg 1 (0.25 against 0.20), at the same overall resend rate.
  - No cwnd-limited gauge was read (`wait[ack]` 66 against 63 % is the sender loop's wait on acks, not a cwnd bind). That alternative is bounded only through the source-phase rate above.
- **What paces the drain is not read.** The resend rate in the tail (about 430–460 per second) could be report-bound (`[SACKI]` cadence × 64 ranges) or round-trip-bound. The rows were not read for it.

### 4c. Inferred

- **The goodput loss is the c8 in-order delay excess, paid once at the end** (inferred: the drain is measured, its link to the hole excess is not). R4 holds more open holes under the same pinned store (§2, and `bbrrs-c8-delay.md` §2). The last emission waits for them, and at main's resend rate the extra holes take about the extra 1.3–1.4 s to clear.
- **It is not the paused-sender accounting.** The pause costs neither arm source rate.
- **Same cause, same remedy.** This is the same mechanism and the same remedy as the delay: the gate leaves the regime and has no drain (K: T_tail 0.06 s).
- **The closure does not replicate on K.** At K, R4 − B ΔT is +0.57 s, of which the drain is +0.49 s. The same sums give 1.03 s (resends) and 1.32 s (holes, with the same caveat), because K's B drains slower (392 per second against R4's 431). The resend rate in the drain is not an arm constant, so the hole count does not set the drain length on its own; what does is unread (§4b). The direction (R4 slower, the loss in the drain) replicates. The size does not: B's own tail moved 0.86 s between K and G3 on the same binary (5.21 to 4.35 s).

### 4d. Why the miss against the registered 0.987

Measured; inferred where stated.

| | R4 mean T | R4 tail | B mean T | B tail |
|---|---|---|---|---|
| K | 50.12 s | 5.71 s | 49.55 s | 5.21 s |
| G3 | 50.20 s | 5.70 s | 48.70 s | 4.35 s |

- **R4 did not move from K to G3; B did.** The c8 BASE goodput medians on the same binary are 99.75 (69a G1), 99.38 (69a G2), 96.93 (69b K, n = 6) and 98.26 Mbit/s (G3). The R4 medians are 95.71 (K) and 95.62 (G3).
- **Inferred, not shown: the registered 0.987 rode on K's low B draw.** That draw is the slowest of the four B readings. Against the other B sessions, R4 reads 0.96–0.97. The cross-session spread of B (96.9–99.8 Mbit/s) is larger than the cell's within-session resolution (q95 |x| 0.014), so a ratio across sessions is weaker than G3's within-session 0.973.

## 5. Limits

- **One session.** n = 12 per arm in one session. §4's closure holds on G3 and fails on K in size; only its direction replicates.
- **What T_src and T_tail are.** T_src is the client tick at which the last new symbol is emitted (250 ms resolution). T_tail is T minus that tick, so it absorbs the driver's end-of-run bookkeeping equally in every arm.
- **Coverage of the hole and resend counts.** `[SUCC]` open holes is the whole transfer's hole-seconds over source-phase time: a time mean, slightly inflated by the drain (`bbrrs-c8-delay.md` §2). Tail resends are the `fp/on` resend counters' increase after T_src.
- **The drain's pacing is unread.** No gauge that would tie the drain's length to a round trip or a report cadence was read.
