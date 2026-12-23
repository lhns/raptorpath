# perleg-clock-paper: one per-path loss timer at every N, the paper text

Status: DERIVATION (paper text first, FORMULA-FIRST). No engine change, no VM contact. Node
`rec-fix-perleg-clock-n1`; law-ledger rows E11, C01, C04 and C05. It replaces the dissolved
`rec-fix-wire-clock` (status §55 Erratum 1).

Sources:
- `docs/derivations/wire-clock.md` on tag `archive/wire-clock-derive` (`17bfcefb`, written against
  main `7968c870`);
- status §55 Erratum 1;
- the node's notes;
- code on main `f5b86db9`, with every cited line re-grepped there.

## 0. What `wire-clock.md` §8 is, and what this doc changes

- **§8 is an outline, not draft text.** Its §7.1 part and its §11.2 part are instructions
  ("replace both with §3.3's three lines …"). Only its A.6 block is written-out text.
- **It predates the Erratum, which rules where they differ:**

| §8 / wire-clock says | Erratum 1 / node ruling | here |
|---|---|---|
| `L_j = max(s_j, l_j)`: latest sample replaces the second EWMA | left out ("the logs cannot evaluate it; it belongs with the per-leg state") | the clock stays `max(SRTT_j, EWMA_j)` |
| refresh `(2·max_j W^rx_j).clamp(25, 100)` in A.6 | left out (`rec-fix-refresh-clock`) | the refresh line is untouched |
| C05 deleted, as dominated | KEPT one measured session, re-keyed per leg, with a bind counter predicted 0 | kept per leg, with the counter |
| cold leg reads `max(W_j, max_i L_i)` (§3.2) | not ruled | §3 below (a pick) |
| floor g = 10 ms | kept; 1 ms is its own arm later | kept |

**Not in wire-clock at all: the law is armed only at ρ = 1.** `net/sender_policy.rs:692-705`
(`let recov_mp = gates.recov_mp && reliable && !generation;`). Below ρ = 1 the shipped law is
therefore the legacy age gate at every N. That is recorded debt C3/C4 (paper §11.3, ledger
G03/G04). §4 handles it.

## 1. The law on main today (f5b86db9)

`serve_gaps`, `net/sender_phases.rs`:

| step | site | expression |
|---|---|---|
| per-path clock snapshot | `:682-701` | `mp_clocks[id] = (p.srtt(), p.estimator.rtt())` over `recovery_clock_paths` (live paths); `mp_n_paths = ids.len()` |
| pooled clock (E11) | `:703-710` | `pooled_recovery_srtt_us(…)` = max over the same paths of `estimator.rtt()`, 10 ms if none (`recovery_laws.rs:311-313`) |
| cooldown (C05) | `:713`, `:877-885` | `retx_cooldown_us = max(pooled, NACK_RETX_COOLDOWN_FLOOR_US)`; skip if `now − nack_retx_at[seq].0 < retx_cooldown_us` |
| time threshold (C01) | `:716-735` | `mp_time_threshold_split(srtt, ewma, 10 ms)` = `max(9/8·max(srtt, ewma), 10 ms)` (`recovery_laws.rs:118-130`); a path with no snapshot gets `None => retx_cooldown_us` (`:734`), the pool |
| evidence ingest | `:770-772` | `if pol.recov_mp_law && mp_n_paths > 1 { mp_ingest_evidence(&gaps, …) }`. It ingests intervals re-inferred from the gaps, and proves one delivered seq above the top gap (`recovery_laws.rs:148-163`). Superseded by the fix rec-defect-evidence-watermark: the batch carries the SACK ranges and the fold reads them by membership, at every N, at the dequeue |
| N ≥ 2 law | `:897-935` | `if pol.recov_mp_law && mp_n_paths > 1`: time channel on the live flight, else packet threshold on never-retransmitted seqs |
| `RWM_RECOV_SP` arm | `:936-953` | `else if pol.recov_sp && mp_n_paths <= 1`: time channel only (default off) |
| N = 1 law (C04) | `:954-967` | `else`: `legacy_age_ripe(now, t_orig, pooled)` = `now − t_orig ≥ pooled/2` (`recovery_laws.rs:266-268`) |
| N bypass inside the law | `recovery_laws.rs:231-233` | `mp_hole_ripe`: `if n_live_paths <= 1 { return true; }` |
| retransmit record | `:1096` | `st.nack_retx_at.insert(seq, (now_repair_us, nack_path))`, on every fire, sent or not |

- **The step at N = 1 → 2.** N = 1 runs the age gate: no packet threshold, and no time threshold
  on the live flight. N ≥ 2 runs the RFC law.
- **The age gate suppressed nothing.** `supp=…/0/…` (age field = 0) on 48 of 48 single-path rows
  (§48b), and the cooldown then suppresses 67–98 % of gap-seq evaluations (wire-clock §4.3). So the
  shipped N = 1 law is "fire at the first report, then the cooldown".
- **The pool reads the slowest leg.** At c8 a retransmit on the 10 ms leg is held by
  `max_i EWMA_i` = 257–542 ms (ledger E11).

## 2. The law

**Sentence.** A reported hole is declared lost when its live flight (the last retransmit if any,
else the original) has been out at least 9/8 of its own path's loop clock, floored at g, or when 3
later symbols of its original path are known delivered. The rule is the same at every path count.

```text
   c_j      =  max( SRTT_j , EWMA_j )                        j clocked (in this report's snapshot)
   θ(s)     =  max( 9/8 · c_{p(s)} , g )
   lost(s)  ⇔  t_live(s) unknown  ∨  now − t_live(s) ≥ θ(s)  ∨  fast(s)
   fast(s)  ⇔  s never retransmitted  ∧  #{ q > s : q ∈ D , path_orig(q) = path_orig(s) } ≥ 3
   D        =  the delivered seqs of every SACK range ingested so far (not the intervals re-inferred from gaps)
```

**Cooldown (kept for one session, re-keyed per leg):**

```text
   resend s only if   now − t_retx(s)  ≥  max( c_k , g ) ,     k = path of s's last retransmit
```

**Dominance (why the cooldown's bind counter is 0).** When `t_retx(s)` exists, the live flight is
that retransmit, so `t_live = t_retx` and `p(s) = k`, from the same `nack_retx_at` record. Then
`θ(s) = max(9/8·c_k, g) ≥ max(c_k, g)`, with both read from the same snapshot. So
`ripe(s) ⇒ cooldown elapsed`, and `fast` does not apply (a retransmitted seq). The cooldown can
therefore only suppress what the law already suppresses.

**Dominance holds only where the law is armed.** Where it is not armed (the generation seat, the
`RWM_RECOV_MP_LAW=0` control, and ρ < 1 under R1 of §4), the else branch is the age gate. The age
gate reads the original's send time, so after one retransmit it is always ripe, and **the cooldown is
the only re-fire limiter there.** C05's deletion (§6) is therefore scoped to the armed branch. In an
unarmed branch the cooldown stays until that branch is retired.

| symbol | meaning | provenance |
|---|---|---|
| `t_live(s)` | stamp of the live flight: `nack_retx_at[s]`, else `retransmit_buffer[s]` (the placement stamp) | measured. Both the age and the clock run from the engine stamp, which is also the echo key (`emit_source.rs:441-445` passes `src_send_ts_us` to `send_symbol`, the value stored in `retransmit_buffer` at `:505`; Erratum 1 cited the same at `7968c870`) |
| `p(s)` | the live flight's path | measured (same records) |
| `SRTT_j` | Copa app-echo srtt of j (`p.srtt()`) | measured; gain 1/8 cited (RFC 6298) |
| `EWMA_j` | estimator app-echo EWMA of j (`p.estimator.rtt()`) | measured. It equals `SRTT_j` bit for bit while `RWM_COPA_WIRE` is off (wire-clock §6.4); the max is RFC 9002's `max(smoothed, latest)` shape with a duplicate second term, kept by ruling (latest-sample replacement left out) |
| 9/8 | kTimeThreshold | cited: RFC 9002 §6.1.2 (empirical there) |
| 3 | kPacketThreshold | cited: RFC 9002 §6.1.1 |
| `g` | the floor, 10 ms (`NACK_RETX_COOLDOWN_FLOOR_US`, `net/mod.rs:244`) | **UNDERIVED, kept by ruling** ("10× kGranularity by choice", §11.2). The derived value is kGranularity = `TIMER_GRANULARITY_US` = 1 ms (`recovery_laws.rs:23`), its own later arm. Bind gauge `pf=` |
| `D` | the report's SACK ranges | measured. The receiver's honest prefix is capped at `MAX_SACK_RANGES` (`sack.rs:522`); evidence beyond the cap is absent, which is information availability, not a mode |
| `path_orig(q)` | the original placement path | measured (`source_path_map`, never rewritten; dup-diag §1) |
| clocked | j has an entry in this report's `mp_clocks` (j ∈ `recovery_clock_paths`) | information availability; §3 |

**What this changes against main** (engine item, after this text lands):
- **E11:** each seq's threshold and cooldown read its own leg. The pool stays with two readers:
  - the tail sweep (`net/mod.rs:2798`, C06), until C06 has a derivation;
  - the age gate (`:962`), wherever the law is not armed. Under R1 that includes ρ < 1. Under R2 it
    is only the generation seat and the `=0` control.
- **C04:** drop `mp_n_paths > 1` at `:770` and `:897` and the bypass at `recovery_laws.rs:231-233`.
  Delete the `RWM_RECOV_SP` arm (`:936-953`), which the law at N = 1 subsumes. Under R2 (§4), also
  drop `reliable` from `recov_mp` (`sender_policy.rs:692`).
- **Branch A (the wiring prerequisite):**
  - the `GapBatch` tuple (`net/snapver.rs:29`) gains the report's SACK ranges, sent at
    `control_msg.rs:753`, where `sack_ranges` is in scope (`:721-728`);
  - `mp_ingest_evidence` ingests the ranges with its watermark. (Done by the fix
    rec-defect-evidence-watermark, by membership rather than a watermark: paper §7.1.)
  - Without it, a new hole that is the top gap of its first report has one provable delivered
    successor, and the fast channel cannot fire at N = 1 (`fast=0` on 48/48 single-path rows).
- **C05:** `retx_cooldown_us` becomes `max(c_k, g)` per retransmit, plus the dominated counter (§5).
- **Debt:** the snapshot-order law (paper §7.1) and this change both touch the `GapBatch` item. The
  former is on main, so this change rebases onto it.

## 3. The unclocked flight: one availability chain (a pick)

There are three cases where the law has no clock for a seq.

| case | today | where it occurs |
|---|---|---|
| (a) no flight record (`nack_retx_at` and `retransmit_buffer` both empty for s) | `time_ripe = true` (`:913-920`, `None => true`); no cooldown (no record) | a seq the sender never stamped; after its first fire `:1096` records one |
| (b) live flight on a path with no snapshot (the path left `recovery_clock_paths`) | threshold = the pooled cooldown (`:734`) | a flight on a dead or departed leg |
| (c) clocked leg, but with no echo sample yet | reads the constructor seeds through `p.srtt()` and `estimator.rtt()` | a cold leg (E10's defect class) |

"No re-fire on every report" lives in (a) and (b): a seq the law cannot clock is ripe at every
report (every 2 ms).
- For (a), the record written at `:1096` on every fire ends it after one fire.
- For (b), it ends when the retransmit is placed on a clocked path.
  - Placement's candidates and the recovery membership are the same set:
    - `place_costs` filters on `p.active`;
    - `recovery_clock_paths` is `channel_paths` (`channel_set.rs:26-35`);
    - `channel_paths` is `live_paths_iter` (`scheduler/mod.rs:251-253`), which is also `p.active`.
  - So the retransmit lands on a clocked path, and (b) costs one extra fire per departed leg.
  - The exception is the all-paths-down corner. `place_symbol` returns `None` and the code falls back
    to `last_source_path` (`sender_phases.rs:979`), which can be unclocked. Then (b) repeats
    while no path is up.

**Alternatives for (b):**

| | rule | locality | re-fire bound | dominance | cost |
|---|---|---|---|---|---|
| A1 (wire-clock §3.3) | unclocked ⇒ ripe; cooldown 0 | yes | one extra fire per departure; none in the all-paths-down corner (every report) | holds | the simplest rule; the corner is harmless only if sends fail fast there |
| **A2 (recommended)** | unclocked ⇒ `c_j := g` in both θ and the cooldown | yes: reads no other leg and no new constant | 9/8·g = 11.25 ms | holds (11.25 ≥ 10) | a departed leg's lost flight is re-served after 11 ms instead of the pool's 0.2–0.5 s; that flight is on a dead leg, so earlier is right |
| A3 | unclocked ⇒ `c_j := max_i c_i` (today, in effect) | no: the pool, which E11 removes | the pool | holds | keeps E11's defect in the fallback |

- **(a)** stays "unknown ⇒ lost". There is nothing to clock, and the reliability backstop is never to
  suppress what cannot be clocked.
- **(c)** is out of this change: the cold seed is E10's class, owned by the per-leg state
  (`w3-per-leg-state.md` §3 idle rule). Its count is gauged (§5) so it is not hidden.

**Recommendation: A2, narrowly over A1.** Both are local and keep dominance. A2 also bounds the
all-paths-down corner at 11.25 ms with no new constant. The coordinator picks.

## 4. ρ: the law is armed only at ρ = 1 (a pick)

`recov_mp` is `gates.recov_mp && reliable && !generation` (`sender_policy.rs:692`), and `recov_sp`
is default off. So today's map is:

| | N = 1 | N ≥ 2 |
|---|---|---|
| ρ = 1 | age gate | RFC law |
| ρ < 1 | age gate | age gate |

Today's steps are an N step at ρ = 1 and a ρ step at N ≥ 2. N = 1 has no ρ step today, because
both sides run the age gate.

| | map after the change | NO-MODE-SWITCH | cost |
|---|---|---|---|
| R1 | ρ = 1: RFC law at every N; ρ < 1: age gate at every N | retires the N step but **extends the ρ-selected arm to every single-path cell**, a new ρ step at N = 1 that does not exist today. CLAUDE.md: recorded debt is never precedent, and this copies it to new cells | smallest code change; `legacy_age_ripe` and the pool reader survive below ρ = 1. The per-leg cooldown at ρ < 1, N ≥ 2 is undominated there (age gate), so the re-key changes evicting-seat behaviour and needs a Realtime **c8** row; a Realtime c2 row cannot see it, since at N = 1 the pool is the leg |
| **R2 (recommended)** | RFC law at every N and every ρ (arm on `gates.recov_mp && !generation`) | retires the N step and the C3/C4 ρ step: one machine | changes the evicting seat's recovery, which §53 never measured (no ρ < 1 row), so it needs the off-Bulk ρ < 1 stage in §6 as a scored no-regression stage. It touches ADR-0084 Amendment 1's `rho1_debt` site, so the owner rules on it |

**Recommendation: R2**, with the Realtime stage of §6. The owner rules on it, since it overlaps
ADR-0084's site. **If R2 is declined, R1 is the fallback.** Its ρ step at N = 1 must then be
recorded on C4 with the `c04_recov_sp_steps_only_at_rho_1` bound test extended to N = 1, and the per-leg
re-key either kept inside the armed branch or witnessed on a Realtime c8 row. Under both picks the
node's "the N = 1 age gate is gone" holds at ρ = 1, every cell guard v2 measures.

## 5. Shape checks, clamps and gauges

- **Units:** µs against µs. θ is monotone non-decreasing in `c_{p(s)}`, and `c` is monotone in
  both EWMAs.
- **Order in N:** N⁰. A flight on j reads only `c_j` (A2 reads only g). Adding, removing or idling
  another path changes no term.
- **Absolute cases:**
  - **N = 1:** c = 206 ms (c2, §48b loop) gives θ = 231.75 ms.
    - A hole aged 100 ms is not ripe; it fires only if `fast`, and under branch A it is fast at its
      first report (about 19 later seqs at the 2 ms report cadence).
    - The cooldown is max(206, 10) = 206 ms ≤ θ.
  - **N = 2:** with c_0 = 20 ms and c_1 = 200 ms:
    - a flight on p0 has θ = 22.5 ms (today the pool makes its cooldown 200 ms);
    - a flight on p1 has θ = 225 ms;
    - with p1 removed, p0's θ is still 22.5 ms.
  - **Unclocked (A2):** θ = 11.25 ms and the cooldown is 10 ms.
- **N = 1 → 2:** no term steps.
- **Dials:** the law reads no δ, no ρ and no hint. Where it runs is a separate matter (§4): under R2
  it runs at every ρ, and under R1 the ρ = 1 arm step covers every N.
- **Clamps.**
  - **The floor g:** bind gauge `pf=` (exists). Predicted bind fraction, unchanged with g = 10 ms:
    - 0 at c2 and c8;
    - 1.2–17 % at c1d (median 8–9 % per arm);
    - 0–7 % at c1s.

    (wire-clock §3.3, measured on §53 and §48b.) At N = 1 θ now gates decisions, so the c1s
    fraction becomes decision-relevant.
  - **The cooldown** is not a clamp but a dominated gate. Its counter is **`supp_dom`**, a fourth
    field of `mpr[… supp=cool/age/law/dom]`: an evaluation suppressed by the cooldown for which
    `now − t_live ≥ θ(s)` already holds. Computed read-only, like `mp_thr_pure`.
    - Predicted **0 on every row**.
    - Its witness on the same row is `supp_cool > 0`, without which a 0 proves nothing.
  - **Cold or unclocked judgements:** a new `[DIAG]` count per path of judgements made under case
    (b) or (c). Predicted ≈ 0 after warm-up.

**Red-first host tests (absolute, each proving its wiring executes):**
1. **N-continuity:** the decision for a flight on j is bit-identical with and without a second, idle
   path. This is red on main at N = 1 → 2, since N = 1 runs the age gate.
2. **Locality (E11):** perturbing path i ≠ j's clocks leaves j's θ and j's cooldown unchanged. Red on
   main for the cooldown.
3. **Anchor:**
   - θ = max(9/8·c, g) exactly at c ∈ {8.888 ms, 10 ms, 206 ms};
   - N = 1: c = 206 ms gives θ = 231 750 µs;
   - N = 2: (20, 200) ms gives 22 500 / 225 000 µs.
4. **N = 1 fast channel (branch A):** a single-path drive of the `WindowAck` handler and
   `serve_gaps`, where the top gap of the first report has ≥ 3 delivered seqs above it, fires
   through `fast` on that report. Red on main.
5. **No flight record:**
   - a seq with no record fires once, gets its record, and the next report inside θ does not fire it;
   - a flight on an unclocked path (A2) fires at most once per 11.25 ms over 20 reports at 2 ms
     spacing.
6. **Dominance:** over every reachable (record, snapshot) state of a randomized drive, cooldown
   suppression implies the law suppression (`supp_dom = 0`).
7. **Dial continuity (CLAUDE.md enforcement):**
   - the decision on a fixed recorded state is bit-identical at δ = preset·{0.98, 1, 1.02} for
     Bulk, Auto and Realtime;
   - under R2, the decision is bit-identical at ρ ∈ {0.97, 0.99, 1} (no ρ step);
   - under R1, at ρ ∈ {0.97, 0.99} the decision equals main's except for the per-leg cooldown, and
     the C3/C4 bound tests are extended to N = 1.

## 6. Registered prediction (guard v2 and its off-Bulk stage)

Run on CAND = this change (branch A wired, with the §3 and §4 picks) against main, plan 41d's v2
(c1s and c1d at guard size, c2 and c8 at 600 MB, Bulk).

**c2 goodput: the slot, derived.** Main's c2 goodput is 90.3 Mbit/s, row range 89.8–90.33, on §54's
guard (`docs/l1-raw/s54/guard-score.txt`, BASE54, n = 12; A/A q95 |x| = 0.39 %). c2 is one FIFO
path at 100 Mbit and runs wire-bound (99.9 of 100 Mbit). So goodput ≈ wire rate × N_src /
(N_src + copies + margin + control), and:
- **Branch A (fast at first report):** first fires happen on the same reports as today. Spurious
  fires stay ≈ 0, since FIFO means the fast channel cannot fire on a non-lost original (π₀ ≈ 0.005,
  §7.2).
  - Re-fires move from 206 to 232 ms. They are needed only for lost copies (2.5 %), and the copies
    re-fired while still in flight shrink.
  - c2's copy-after-copy arrivals (`dup_src` 62 + `bf_src` 836 per run, base-duplicates §2) are
    that population, so at most about 900 copies per 600 MB row go away: a goodput change of
    0 to +0.17 %.
- **Branch B (not wired):**
  - first fires wait for the next report with a new gap above, ≈ 8–10 ms (bounded by θ − age ≈
    35 ms), at ≈ 245 holes/s;
  - that adds no wire bytes;
  - the extra store occupancy is ≈ 245 holes/s × 10 ms ≈ 3 slots under SACK release, against the
    2 048 pool, while c2 goodput is flat down to a pool of 192–256 (status §56);
  - so goodput does not move.
- **Hence the registered c2 goodput slot is a no-regression band, not the branch falsifier:**
  CAND/main median ratio ∈ [0.99, 1.01] (v2 d80 = 1 % at c2). The same holds for c2 in-order delay
  (store-standing-queue dominated, 1.49–1.60 × 2048/λ_src): branch B adds ≤ 10 ms on ≈ 300–400 ms,
  ≤ 3 %, against d80 8–12 %.

**Readouts, falsifiers and witnesses:**

| cell | reading | predicted | fail / falsifier |
|---|---|---|---|
| c2 | goodput ratio | [0.99, 1.01] | < 0.99: a cost outside this derivation (ingest CPU, wiring); investigate before merge |
| c2 | `fast/fired` | 0.85–0.94 (branch A) | < 0.8: branch B in effect (the SACK hand-off not executing). **This is the branch falsifier** |
| c1s | `fast/fired` | 0.25–0.7 | 0: wiring |
| c2 | `dup_src + bf_src` | ≤ main's median (≈ 900) | above main's row range: re-fire interval or stamp origin wrong |
| every row | `supp_dom` | 0, with `supp_cool > 0` on the same row | any non-zero: the cooldown reads a clock other than the threshold's |
| c8 | p0 retransmit re-fire interval | −40 to −70 ms against main | ≥ main: the pool still read |
| c8 | duplicates, retx/GB, in-order delay | inside main's row range | outside: the re-fire spurious share is larger than the 1/8 margin |
| c1d | `y` (young fires) | inside main's row range | above: the clock under-reads the loop |
| c1d, c1s | `pf=` | 1.2–17 %, 0–7 % | outside: θ's input moved |
| c1s | sender CPU/GB | inside main's range (the N = 1 ingest is one push per delivered seq above a hole, ≈ 10⁵/s × ~10 ns) | outside: report the ingest cost |

**Off-Bulk stage (CLAUDE.md: no engine merge on a Bulk-only guard).** Auto at c2 and c8, 600 MB,
6 + 6 rows. Reported, with execution witnesses:
- `[GATES]` hint echo;
- `taper > 0` or `pslot > 0` (repair slots execute);
- `supp_cool > 0`;
- `fast > 0` at c2.

Predictions:
- `supp_dom = 0`;
- `fast/fired` at c2 Auto within ±0.1 of Bulk (the law reads no hint);
- duplicates inside main's Auto range.

**ρ < 1 stage: Realtime (the evicting seat) at c2 and c8, 6 + 6 rows.** Scored as no-regression
under R2, reported under R1.
- **Witness under R2:** the `RWM_RECOV_MP … ACTIVE` echo (`net/mod.rs:1953-1961`) is present with
  `law=true`, and `fast > 0` at c2.
- **Witness under R1:** the echo is absent and `fast = 0`.
  - The c8 row witnesses the per-leg cooldown re-key at ρ < 1, N ≥ 2, where it is undominated:
    `supp_cool > 0`, and the p0 re-fire interval moves toward `c_p0`.
  - A c2 row cannot see the re-key, since at N = 1 the pool is the leg.
- **Predictions:**
  - Realtime goodput and in-order delay inside main's Realtime row range;
  - under R2, `supp_dom = 0` there too.

**After the session:** C05 is deleted from the armed branch when `supp_dom` reads 0 on every row
with its witness. Wherever the law is not armed (the generation seat, the `RWM_RECOV_MP_LAW=0`
control, and ρ < 1 under R1), the cooldown stays: it is the only re-fire limiter there (§2).

## 7. Proposed paper text

All targets exist on `f5b86db9`. The style is the A.4/A.5 one: the new form, tagged "pending; main:
…" until the engine change merges.

### 7.1 §7.1 "The shipped recovery plane": the time-threshold block and the N = 1 sentence (`:3299-3307`)

Replace the block and the paragraph after it, through "At one path the law does not suppress at
all: every reported hole is answered at once.", with:

````text
```text
   c_j       =  max( SRTT_j , EWMA_j )          (j in this report's clock snapshot; else c_j := g)
   θ(s)      =  max( 9/8 · c_{p(s)} , g ) ,     g = 10 ms
   lost(s)   ⇔  t_live(s) unknown  ∨  now − t_live(s) ≥ θ(s)  ∨  fast(s)
   fast(s)   ⇔  s never retransmitted  ∧  ≥ 3 later symbols of s's original path are in the report's SACK ranges
```

`mp_time_threshold_split`, `MP_PACKET_THRESHOLD = 3`, `mp_hole_ripe` (`net/recovery_laws.rs`);
gates `RWM_RECOV_MP` and `RWM_RECOV_MP_LAW`, default on; armed at every ρ [R2] | at ρ = 1 only,
the recorded C3/C4 debt [R1] (Section 11.3).
The sentence: a reported hole is lost when its live flight has been out 9/8 of its own path's loop
clock (floored at g), or when three later symbols of its original path are known delivered. The
rule is the same at every path count.
- The age and the clock run from one origin, the engine's placement or retransmit stamp, which is
  also the echo key. So the clock is the per-path evidence loop, placement to gap report, that the
  sentence needs.
- `t_live` is the last (re)send, so a retransmit is clocked on its own path.
- The law has no N term. At one path the packet threshold is what answers a hole at its first
  report: the report's SACK ranges carry the later deliveries.
- A path absent from the snapshot is clocked at g. That is information availability, read from no
  other leg.
- Staleness across return legs is the snapshot-order law's (below), not the threshold's.
(pending; main: `max(9/8·max(SRTT_path, EWMA_path), 10 ms)` at N ≥ 2 only, and at N = 1 the age
gate `age(original) ≥ SRTT_pool/2`, which suppressed nothing on 48/48 single-path rows, followed by
the cooldown.)
````

The RFC paragraph that follows ("It is RFC 9002's loss detection …") stays as it is.

### 7.2 §7.1, the cooldown sentence (`:3439-3442`)

Replace "a per-sequence retransmit cooldown has a 10 ms floor. The pooled SRTT these clocks and the
cooldown read, …" with:

> A per-sequence retransmit cooldown, `now − t_retx(s) ≥ max(c_k, g)` with k the path of the last
> retransmit, is dominated by the time threshold on the same flight (θ ≥ max(c_k, g)). It is kept
> for one measured session behind its bind counter `supp_dom`, predicted 0, and is deleted from the
> armed law when the counter reads 0. Where the law is not armed (the generation seat, the
> `RWM_RECOV_MP_LAW=0` control [, and ρ < 1 under R1]), the age gate is always ripe after one
> retransmit, and the cooldown is the only re-fire limiter there. It stays there.
> The pooled SRTT, the max over live paths, is read by the tail sweep, which waits on every
> outstanding flight (C06, underived), and by the unarmed age gate. The tail sweep and the repair
> margin's loss rate are
> taken over the live paths (`recovery_clock_paths`), … *(rest of the paragraph unchanged)*
> (pending; main: the cooldown is `max(SRTT_pool, 10 ms)` for every seq, the pool being the max over
> live paths.)

### 7.3 A.6 (`:5302-5303`)

Replace the time-threshold and packet-threshold lines with:

```text
   clock             c_j = max(SRTT_j, EWMA_j) ;  c_j := g off the snapshot      mp_clocks (per leg)
   time threshold    now − t_live ≥ max(9/8·c_{p(s)}, g) ,  g = 10 ms             mp_time_threshold_split
   packet threshold  ≥ 3 later same-path symbols in the report's SACK ranges     MP_PACKET_THRESHOLD
   loss              lost ⇔ unknown ∨ time ∨ packet ,  every N [R2: every ρ; R1: ρ = 1]   mp_hole_ripe, no N bypass (pending; main: N ≥ 2, ρ = 1 only)
   cooldown          now − t_retx ≥ max(c_k, g) , dominated, supp_dom = 0       retx_cooldown_us (pending; main: max(SRTT_pool, g))
```

The refresh line is unchanged.

### 7.4 §11.2 register (`:4792`, `:4795`)

- **Row "legacy age gate `SRTT/2`".** Replace its status with: "the N = 1 law on main at ρ = 1, not
  'only when per-path detection is off'. Measured inert: `supp_age = 0` on 48/48 single-path rows,
  where the cooldown then suppresses 67–98 %. Replaced by the one-rule law (pending) [R2: at every
  ρ; it survives only on the generation seat and the `=0` control | R1: at ρ = 1; it survives below
  ρ = 1 as recorded debt C3/C4, now at every N]." Deciding measurement: "none where replaced".
- **Row `NACK_RETX_COOLDOWN_FLOOR_US = 10 ms`.** Add: "it is the floor g of the time threshold at
  every N and of the per-leg cooldown. Bind fraction `pf=`: 0 at c2/c8, 1.2–17 % at c1d, 0–7 % at
  c1s, so its value is live at c1. Derived form: kGranularity 1 ms (`TIMER_GRANULARITY_US`), its own
  arm with a c1d prediction."

### 7.5 §10 table row "Singles hole suppression (`RWM_RECOV_SP`)" (`:4727`)

Status "off (kept; open)" becomes "removed: subsumed by the one-rule law at N = 1, which adds the
packet threshold the arm lacked (pending)".

### 7.6 §11.3 row C4 (`:4853`)

- **Under R2:** rows C3 and C4 both close: the law is armed at every ρ and every N.
- **Under R1:** append "After the one-rule law (pending), C4 is C3 at N = 1: one site, one ρ = 1
  arm, and the bound test extended to N = 1. The ρ step now covers single-path cells, which had
  none before (they ran the age gate at every ρ)."

## 8. Proposed ledger text

- **E11.** `fix_class:` "per-seq clock of the seq's own path (perleg-clock-paper §2). The pool is
  read by the tail sweep (C06) and by the unarmed age gate". `verdicts:` DISHONEST-INPUT stays for
  those readers and is retired for C01/C05 with the merge.
- **C01.** `modeswitch:` "no N term after perleg-clock-paper; armed at every ρ [R2], or at ρ = 1 as
  C3 debt [R1]".
  `inputs:` narrowed per Erratum 1. The echo loop is the right measurand, inflated by the store
  defect, and the duplicate-EWMA second term is kept.
- **C04.** `verdicts:` DIVERGENT and UNDERIVED close on the paper text. `measured:` "yes, inert
  (`supp_age = 0`, 48/48)". `fix_class:` "law at ρ = 1: replaced by C01 at N = 1 with the SACK-range
  hand-off (branch A)".
- **C05.** `formula:` "max(c_k, g), k the retransmit's leg". `gauge:` "`supp_dom`, predicted 0, with
  `supp_cool > 0` as its witness". `fix_class:` "delete after one session reading 0".

## 9. Interactions

- **`github/handoff-gate`** touches `net/mod.rs` (+111) and one line of `serve_gaps`
  (`st.tx.mark(SendKind::Resend)` before the retransmit send). It touches none of the recovery sites
  above. The conflict is textual and small. Triage queues this engine change behind gate-step2.
- **The snapshot-order law (on main)** shares the `GapBatch` tuple. Branch A appends a field.
- **`rec-fix-refresh-clock`, `rec-fix-nack-throttle` and the latest-sample clock** stay out.

## Node close

This doc closes the node's "paper text written first" item and nothing else. The node closes on:
1. the §7 text landing in the paper, after the coordinator picks §3 (A1/A2/A3) and §4 (R1/R2);
2. red-first host tests 1–7 green on the engine change, with a `binid: expected-change` line;
3. guard v2 plus its off-Bulk stage scored against §6, with `fast/fired` at c2 ≥ 0.8 and
   `supp_dom = 0` with its witness on every row;
4. C05's deletion after that session.
