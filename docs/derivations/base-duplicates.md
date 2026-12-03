# base-duplicates: what main's receiver duplicates are, from the stored ledgers

Status: DERIVATION (attribution from stored data, no new measurement, no engine change). Node
`rec-defect-base-duplicates`, status §53 open item 3: "BASE's duplicates (≈ 1 500 per c8 run,
≈ 3 000 per c1d run) are mostly unexplained".

Evidence (all stored in the repository):
- `docs/l1-raw/s53/rep53-diag-ld.tgz`. Contents:
  - c8-100, 600 MB: BASE, BASES, CAND, CANDS and CW0, 6 rows each;
  - c1d-400, 5 GB: BASE 12, CAND 12, CANDS 6.
  - BASE is main `5b605bb0`. BASES is BASE plus the snapshot-order filter, which is today's main on
    that axis.
- `docs/l1-raw/s54/guard-diag-ld.tgz`: §54's guard v2 rows (c1s and c1d at 400 MB, c2 and c8 at
  600 MB, 12 + 12). BASE54 is main without the snapshot-order law, CAND54 is main with it.
- Script: `docs/derivations/base-duplicates/dup_attr.py`, stdlib Python. Run it as
  `python3 -I dup_attr.py <extracted diag-ld dir> [arm prefix …]`. It reads only the last line of each
  cumulative gauge. Every table below is its output.

## 0. Answer

1. **"Receiver duplicates" is one event seen by two gauges, and the decomposition is exact.**
   - `[C8CONV-R] dup` (the number §53 reports) equals `[RFA] dup_src + preempt_src` to within a gauge
     residual of 0 to −90 per row (mean −18 at c8, −41 at c1d; §2).
   - The receiver therefore counts two kinds of duplicate:
     - `preempt_src`: a source copy arriving for a seq the decoder already rebuilt from coded repair;
     - `dup_src`: a second source copy.
2. **At c8 the duplicates are the coded margin racing the retransmit or the late original.**
   - `preempt_src` is 86 % of BASE's duplicates (1 330 of 1 546), and 98 % on today's main (CAND54:
     1 309 of 1 335).
   - `preempt_src / fill_coded` is 0.81–0.88 on every c8 row: most holes the coded margin repairs also
     get their own source symbol afterwards.
   - At Bulk the coded symbols are the reactive margin: `ceil(retransmitted·max_i ε̂_i)` repairs per
     gap report that fires any retransmit (`net/sender_phases.rs:1108-1138`, main `f5b86db9`). This
     is inferred, from three facts:
     - the logs read `taper=0`;
     - proactive slots carry r(β), which is 0 at Bulk (status: "every r-driven law is weighted 0
       there"). The §53 `[DIAG]` prints no `pslot=` field, so this one comes from code, not the log;
     - the coded-count chain closes on every row: `cod` → `rep_n` (c8: ≈ 4 % lost on the wire) ≈
       `fill_coded + rep_redundant`.
   - So each such hole is served twice by construction, once by a copy and once by a repair. Paper
     §4.13 already names `preempt_src` as what one live-correction ledger would remove.
3. **The remaining c8 duplicates (`dup_src`, 233 per BASE run) are stale-report fires.**
   - They track the stale-judged fires row by row (r = 0.96 over 6 rows).
   - They fall to 74 with the snapshot-order filter (BASES) and to 40 under the shipped law (CAND54).
4. **At c1d the split is different, and the headline undercounts by about 7×.**
   - Of 2 893 duplicates, `dup_src` is 1 748 and `preempt_src` 1 186. Here `preempt_src /
     fill_coded` is 0.996–1.000: every hole the margin repaired also had its original arrive.
   - Beside them, **17 166 redundant source arrivals per run land below the decoder floor**, at least
     2·W_cap + 1 = 401 seqs behind the in-order point. Neither duplicate gauge sees them.
   - All redundant source arrivals at c1d total 20 101 per run (identity in §2), against 22 959
     retransmits. **That is a defect finding for the gauge:** the "receiver duplicates" readout at c1d
     reads 14 % of the redundant arrivals.
5. **Which copy is redundant, the retransmit or the late original, is settled by a sender balance**
   (§3). The balance is validated at c2, where structure decides it.
   - **c2 (N = 1, FIFO):** every redundant arrival is a retransmit copy, and the residual equals the
     leg's loss rate times the retransmit count.
   - **c1d:** the balance closes only with `preempt_src` counted as late originals. The margin repairs
     reordered holes a few ms before their originals land, and the retransmits of self-healed holes
     are the `dup_src` and below-floor arrivals.
   - **c8:** two stored estimates (the balance and the loss count) put about 150–620 redundant arrivals per run as late originals. The
     stored counters cannot say which class holds them.

**What stays unattributed:**
- at c8, the copy/original split inside `preempt_src` and `dup_src` (about 150–620 per run in total, not
  located);
- the gauge residual, whose sign is consistent with the two lines' print phase but not proven.

The gauge that settles both is named in §5, with its predictions registered.

## 1. What the two gauges count (code on main `f5b86db9`; the counting lines are identical on the measured `5b605bb0`)

- **`[C8CONV-R] dup`** (`net/receiver.rs:1366-1373`) counts, per arrival leg, a source arrival whose
  seq is already in `received_seqs`.
  - `received_seqs` keeps a window above the decoder's prune floor, so a copy arriving below the
    floor is not counted (status, the S06 erratum: "counts only duplicates within about 400 seqs of
    the frontier").
- **`[RFA]`** (`net/report.rs:144-158`, `:496-526`) classifies every source arrival from the
  decoder's own `seq_probe`, before `add_symbol`:
  - `dup_src`: the decoder has already recorded this seq as source;
  - `preempt_src`: not seen as source, but already rebuilt from coded repair;
  - `fill_src`: the first resolution of an overdue seq;
  - `fill_coded`: counts seqs that come out of the decoder rather than off their own source.
  - `src_n` counts every source arrival, refused ones included.
- **`[RDIAG] below_floor`** (`fec/unified.rs`, `vmb1/c8-belowfloor-diag.md` §1) counts arrivals the
  decoder refuses below its floor `next_expected − 1 − 2·W_cap` (`W_cap = 200`). It counts source
  arrivals and repair spans entirely below the floor.
- **`[SUCC] rtx_n`** (`net/succ.rs:211-225`) counts holes closed by a sender copy: the closing
  arrival is stamped later than the arrival that exposed the hole. It is a lower bound, since a copy
  stamped before the exposer reads `orig`.

## 2. The identities and the per-row attribution

At ρ = 1 nothing is abandoned (`aban_n = 0`, `late_after_aban = 0`). So each of the N source seqs is
first resolved exactly once: by decode (`fill_coded`) or by a first source arrival. Every later
source arrival is waste. Write `extra = src_n − (N − fill_coded)`.

```text
   dup     =  preempt_src + dup_src + res_g                       (gauge identity; res_g the residual)
   extra   =  dup_src + preempt_src + bf_src                      (every redundant source arrival)
   bf_cod  =  below_floor − bf_src                                (coded arrivals below the floor)
```

The `bf_src` identity is the one `vmb1/c8-belowfloor-diag.md` §2 validated: 0 coded on all 18 B0/S1
c8 rows. N is the transfer's source count. It is the maximum over an arm's rows, because a row's
last sender `[DIAG]` tick can predate the row's end (that bias showed as bf_cod ≈ −17 k on c1d rows
until N was fixed).

**c8-100 BASE (§53, main `5b605bb0`, 600 MB, n = 6).**

| row | dup | = preempt | + dup_src | + res_g | extra = ds + pre + bf_src | bf_cod | stale-judged fires |
|---|---|---|---|---|---|---|---|
| s42-r1 | 1 498 | 1 222 | 279 | −3 | 1 626 (bf_src 125) | 0 | 1 154 |
| s42-r2 | 1 593 | 1 309 | 310 | −26 | 1 719 (100) | 0 | 1 317 |
| s42-r3 | 1 391 | 1 141 | 284 | −34 | 1 510 (85) | 0 | 1 224 |
| s7-r1 | 1 571 | 1 467 | 117 | −13 | 1 710 (126) | −1 | 886 |
| s7-r2 | 1 733 | 1 379 | 372 | −18 | 1 893 (142) | −2 | 1 566 |
| s7-r3 | 1 488 | 1 463 | 36 | −11 | 1 612 (113) | 0 | 797 |
| **mean** | **1 546** | **1 330 (86 %)** | **233 (15 %)** | **−18** | **1 678 (115)** | | 1 157 |

- `preempt_src / fill_coded` = 0.837–0.862.
- r(`dup_src`, stale-judged fires `pt_st + tt_st`) = 0.96.
- r(`preempt_src`, `fill_coded`) = 0.99.

**c8-100 under the snapshot-order filter (what main ships today).**

| arm (n) | dup mean (range) | preempt | dup_src | res_g | bf_src | pre/fc |
|---|---|---|---|---|---|---|
| BASES §53 (6) | 1 427 (1 234–1 802) | 1 366 | 74 | −13 | 97 | 0.814–0.876 |
| BASE54 (12) | 1 778 (1 346–2 770) | 1 473 | 318 | −13 | 158 | 0.831–0.877 |
| CAND54 = law (12) | 1 335 (1 079–1 634) | 1 309 | 40 | −14 | 107 | 0.806–0.863 |

**c1d-400 BASE (§53, 5 GB, n = 12; N = 4 230 120).**

| row | dup | = preempt | + dup_src | + res_g | bf_src | extra | retransmits |
|---|---|---|---|---|---|---|---|
| s42-r1 | 3 060 | 1 412 | 1 648 | 0 | 20 882 | 23 942 | 26 722 |
| s42-r2 | 3 356 | 1 453 | 1 988 | −85 | 21 455 | 24 896 | 27 607 |
| s42-r3 | 3 436 | 1 377 | 2 091 | −32 | 18 801 | 22 269 | 24 809 |
| s42-r4 | 2 581 | 1 104 | 1 494 | −17 | 15 092 | 17 690 | 22 145 |
| s42-r5 | 3 191 | 1 269 | 1 968 | −46 | 18 264 | 21 501 | 24 303 |
| s42-r6 | 705 | 235 | 470 | 0 | 3 016 | 3 721 | 7 316 |
| s7-r1 | 2 638 | 1 314 | 1 414 | −90 | 19 044 | 21 772 | 24 214 |
| s7-r2 | 2 961 | 837 | 2 175 | −51 | 13 945 | 16 957 | 19 975 |
| s7-r3 | 2 676 | 1 057 | 1 622 | −3 | 15 776 | 18 455 | 21 296 |
| s7-r4 | 3 410 | 1 530 | 1 964 | −84 | 22 469 | 25 963 | 28 207 |
| s7-r5 | 2 814 | 1 234 | 1 617 | −37 | 18 025 | 20 876 | 23 281 |
| s7-r6 | 3 888 | 1 409 | 2 529 | −50 | 19 227 | 23 165 | 25 631 |
| **mean** | **2 893** | **1 186 (41 %)** | **1 748 (60 %)** | **−41** | **17 166** | **20 101** | 22 959 |

- `preempt_src / fill_coded` = 0.996–1.000.
- bf_cod = −243 to 0 (identity error; no coded arrival lands below the floor).
- r(below_floor, retransmits) = 0.99.
- s42-r6 is §53's low row (365 Mbit/s).
- CANDS (the filter) changes none of this: dup 3 222, `dup_src` 1 927, `preempt_src` 1 315.

**c2-100 BASE54 (N = 1, 600 MB, n = 12):** dup 613 = 556 + 62 + (−6), bf_src 836, preempt share
0.91, pre/fc 0.80–0.88.

**c1d at guard size (400 MB, §54):** BASE54 dup 186 (121–256), CAND54 194; preempt share 0.46–0.47,
pre/fc 0.98–1.00. That is the same composition as the 5 GB rows, scaled by size.

**The residual res_g** is ≤ 0 on every row of every arm (−353 to 0). The two gauges print on
independent 1 s cadences (`receiver.rs:1695` for `[C8CONV-R]`, `:1883` for `[RFA]`), and the server
is SIGKILLed. On the read logs `[C8CONV-R]` has 49 lines against `[RFA]`'s 50. A last
`[C8CONV-R]` that predates the last `[RFA]` gives res_g ≤ 0. The two predicates also differ
(`received_seqs` against the decoder's `seq_probe`). Which cause dominates is **not proven**, so
res_g is reported, not absorbed.

## 3. Which copy is the redundant one: the sender balance

Every retransmit (`[FCAUSE] n`, one per copy reaching the wire) either closes a hole, arrives
redundant, or is lost on the wire:

```text
   fires  =  rtx_n  +  (copies among dup_src, preempt_src, bf_src)  +  lost copies  +  slack
```

- `rtx_n` is a lower bound on copies that closed a hole.
- An original that arrives after its hole was closed (by a copy or by decode) is also in the
  redundant classes.
- So `res_s = fires − rtx_n − dup_src − preempt_src − bf_src` estimates lost copies minus redundant
  originals (plus `rtx_n`'s slack).

| cell, arm | fires | rtx_n | res_s with preempt counted | res_s without | expected lost copies | reading |
|---|---|---|---|---|---|---|
| c2 BASE54 | 13 882 | 12 096 | **+331** | +887 | 2.60 % × 13 882 ≈ 361 | balance closes **with** preempt as copies: every redundant arrival is a copy, as FIFO forces (validates the method) |
| c1d BASE §53 | 22 959 | 4 009 | −1 151 | **+35** | 0.10 % × 22 959 ≈ 23 | closes only **without** preempt: preempt_src are late originals |
| c8 BASE §53 | 15 251 | 13 536 | **+37** | +1 367 | (0.41 × 2.70 % + 0.59 × 4.07 %) × 15 251 ≈ 535 | about 500 redundant arrivals per run are late originals, in classes the counters do not separate |
| c8 CAND54 | 14 906 | 13 420 | +29 | +1 338 | ≈ 523 | same (≈ 490) |

The loss rates are the harness's measured datagram-level loss truth (`tools/l1/lib.sh:164-168`, egress
counter, n = 3): c1 0.10 %, c2 2.60 %, c8 fast leg 2.70 % and slow leg 4.07 %. The retransmit leg-1
share at c8 (0.59) is §53's table, assumed for CAND54.

**A second, independent estimate for c8: the loss count.** Every lost original's hole is closed by a
copy or by decode. So late originals ≈ `rtx_n + [SUCC] rep_n − N·ε̄`, with ε̄ the loss rate weighted
by the first-copy leg shares (`[C8CONV-R] fst`: p0 0.84 on every row).
- BASE §53 gives **≈ 280**, BASE54 ≈ 250, CAND54 ≈ 150 per run (arm means). The per-row values
  scatter from −680 to +1 000: that is the binomial noise of N·ε̄ (√14 800 ≈ 120) plus the
  loss-rate truth's own spread.
- So two estimates bracket the late originals at c8 at **≈ 150–620 per run**, against the
  balance's ≈ 500.
- Both rest on stated premises: the leg loss truth, the leg-1 share, and `rtx_n` being close to
  exact (it is a lower bound). So this is an inference, and §5's gauge decides it.

**The mechanisms, then:**

| mechanism | c8 BASE §53 (mean / run) | c1d BASE §53 | c2 BASE54 | evidence |
|---|---|---|---|---|
| margin repair decodes a hole, then that hole's source copy lands | in `preempt_src` 1 330 | — | 556 | pre/fc 0.80–0.88; balance (c2) |
| margin repair decodes a reordered hole, then the late original lands | inside `preempt_src` (share unknown) | 1 186 | 0 (FIFO) | pre/fc ≈ 1.000 at c1d; balance (c1d); `[SUCC]` rep_p50 1.3–3.3 ms ≈ orig_p50 0.8–3.3 ms |
| stale gap report re-lists a filled hole, and a second copy lands | ≈ 159 of `dup_src` 233 (§53 BASE − BASES); 278 of 318 (§54 BASE54 − CAND54, same session) | not resolved (§54 400 MB: 153 → 145) | 0 | r = 0.96 with `pt_st + tt_st`; removed by the law |
| a redundant copy of a hole already closed (by its original, after a spurious fire, or by an earlier copy, after a re-fire) | the rest of `dup_src` (40–74) and `bf_src` 115 | `dup_src` 1 748 above the floor + `bf_src` 17 166 below | `dup_src` 62 + `bf_src` 836: copy after copy (FIFO: no late original) | balance (c1d, c2); c1d self-heal 94–99.8 % (`wire-clock.md` §4.1). The original-first / copy-first split of this row is not recorded |
| gauge residual | −18 | −41 | −6 | print phase (§2), unproven |

At c8, about 150–620 redundant originals sit somewhere in rows 1, 2 and 4. The stored data cannot say
where.

## 4. Findings for the ledger

1. **The c1d duplicate clause reads 14 % of the waste.** 17 k of 20 k redundant source arrivals per
   5 GB run land below the decoder floor. The "receiver duplicates" readout therefore cannot see a
   change in spurious retransmits at c1d. It moves by about `dup_src` only.
   - This is a defect finding on the instrument (MEASUREMENT DISCIPLINE 18 by analogy: the gauge is
     blind over the operating range where the waste lives).
   - The cure is one counter: `extra` itself, or `below_floor` split by source/coded and by arrival
     leg (the §6 recommendation of `vmb1/c8-belowfloor-diag.md`).
2. **The reactive repair margin is redundant with the retransmit at every cell.**
   - Its useful decodes are followed by the hole's own source in 81–100 % of cases.
   - It is the §11.2 row "reactive repair margin `ceil(retx·ε̂)` … a step, not a law".
   - At c1d it only wins races against originals that would have landed milliseconds later.
3. **On today's main the c8 duplicates are about 1 300 per run (CAND54 1 079–1 634), 98 % preempted
   sources.** The "≈ 1 500" headline was measured before the snapshot-order law. The law removed the
   stale-report part (`dup_src` 233 → 40).

## 5. Registered prediction: the gauge that closes the attribution

**Gauge (proposed, observation only, no gate).** Split `dup_src`, `preempt_src` and the below-floor
source refusals by copy class and arrival leg, on `[RFA]`:
- the class test is `[SUCC]`'s own `classify_source_close`: a redundant arrival stamped later than its
  hole's exposer is a copy (`x`), an earlier one an original (`o`), and an arrival whose hole has no
  exposer stamp is unknown (`u`);
  - `classify_source_close` reads a 0 stamp as `Original`, so `u` must be its own class;
  - tail-sweep copies are an example: they name holes the receiver never exposed;
- the exposer stamp is kept for resolved seqs in a ring over the decoder's retention window plus the
  below-floor band;
- printed as `pre_x/pre_o/pre_u ds_x/ds_o/ds_u bfs_x/bfs_o/bfs_u`.

It reads no dial and selects nothing. It is fed on every arm.

**Predictions, on today's main at Bulk (600 MB c2/c8, 5 GB c1d; n ≥ 6 per cell).** Every band is on
the **arm mean** unless marked per row. Row-level spread is reported, not scored.

| cell | reading (statistic) | predicted | basis | fail if |
|---|---|---|---|---|
| c2 | `pre_o + ds_o + bfs_o` (per row) | 0 exactly, with `u` reported | single FIFO path: no original can land after its own hole closed | > 0 on any row (the class test or the FIFO premise is wrong) |
| c1d | `pre_o / preempt_src` (arm mean) | ≥ 0.95 | §3 balance closes at +35 (≈ 23 lost copies expected) only with preempt as originals | < 0.8 |
| c1d | `(ds_x + bfs_x) / (dup_src + bf_src)` (arm mean) | ≥ 0.95 | same balance | < 0.8 |
| c8 | `pre_o + ds_o + bfs_o` (arm mean, per run) | 150–1 000 | two stored estimates of late originals: sender balance ≈ 490–620 per arm (per row 270–1 040), loss count ≈ 150–280 per arm (per row −680 to +1 000; §3) | outside the band (the balance's premises fail, and the c8 attribution is reopened) |
| c8 | `dup_src` (arm mean, per run) | ≤ 150 | CAND54 40, BASES 74 | > 300 (a stale-report path the law misses) |
| c8 | `preempt_src / fill_coded` (arm mean) | 0.80–0.88 | every c8 row read so far (0.81–0.88) | outside |
| c1d | `bf_src` / retransmits (arm median) | 0.65–0.85 | §53 BASE per row 0.41–0.80, median 0.77 (s42-r6, the 365 Mbit/s row, is the 0.41) | outside |

The gauge is a counter split. It changes no decision, so its own guard is the binary-identity check
plus the suites. It changes the release binary only through the print (a `binid: expected-change`
line).

## 6. Out of scope, stated plainly

The batch-1 pool block (`docs/l1-raw/vmb1/pool/score.txt`) is not BASE at Bulk:
- it is plan 67's **Auto** S1/S2 seats at c8, with proactive slots;
- its `ld.log` carries no `[RFA]` line, so only the per-arm sums `dup` (3 766–14 680) and `dup_src`
  (38–12 139) exist.

If §2's identity holds there, `dup − dup_src` (3 668–8 541) is `preempt_src`. That is an inference.
The rows that would check it are not stored.

## Proposed ledger text

There is no ledger row for the duplicate count itself. Two notes:
- under the `[C8CONV-R]` gauge's entry, or the guard clause's: "counts `dup_src + preempt_src` above
  the decoder floor only; at c1d 86 % of redundant arrivals are below it (base-duplicates §2)";
- under the reactive-margin row (§11.2): "redundant with the retransmit: `preempt_src / fill_coded`
  0.81–1.00 at c2, c8 and c1d (base-duplicates §3)".

## Node close

- **The headline question can close on this doc.**
  - The duplicates are attributed to two gauge classes exactly, with a reported residual.
  - Their mechanisms are attributed at c2 and c1d by the sender balance.
  - At c8 they are attributed up to about 150–620 late originals per run, whose class the stored data
    cannot place.
- **The residual open part is an instrument item, not this defect:**
  - the §5 gauge, with its registered predictions;
  - the c1d below-floor blindness.
- The defect verdict to record is "attributed (stored data); c1d clause blind below the floor;
  reactive margin redundant". The §5 gauge goes on its own node, so this one does not wait on a VM
  session.
