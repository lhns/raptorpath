# store-inputs-bbrrs: are our BBR's m̂ and b̂ honest store-law inputs? (registration 2026-12-03, before scoring)

Node `store-fix-maxbw-minrtt` (ledger E03, E04; F01 is the reader). Host only: stored VM rows and source.
No engine change, no VM, no build. Scripts and outputs: `store-inputs-bbrrs/`. Tags: **[code]** read in
source, **[rows]** read in stored rows, **[inferred]** neither.

This section (§1–§5) is the registration. It is committed before any scoring script runs; the result
(§6 on) is scored against it literally.

## 1. Scope and exposure

**Question.** Do bbr_rs's estimators read the wire at c1, c2, c8 (both legs) and at Bulk, Auto and
Realtime, under load and with the standing queue that inflates Copa's min_rtt?
- m̂ is the RTprop candidate (E03's last untested one; quinn's `rtt.min()` was struck by K16).
- b̂ is the rate candidate (E04), or a law that needs no rate.

This doc scores the **inputs**. Whether the store law works on honest inputs is a separate question.
F01's dated note says honest minima collapse the shipped law at c2 and c3, and store-holding-time.md §3
says no queue-free time statistic is the store's holding time. A verdict here is never a law verdict.

**Numbers already seen before this registration** (listed so the bounds can be checked against them):
- store-holding-time.md §2.3: b̂ / raw link p05–p95 1.01–1.12 on 69c g3 rows (raw = netem rate / 8, no
  header conversion);
- quinn-rttmin.md §3: per path-row lowest qrt (= m̂) 5.16–9.16 ms at c2, 5.16–8.22 (c8 leg 0),
  31.9–36.9 (c8 leg 1), 2.11–2.24 at c1;
- a handful of `[QCC]` lines read while learning the format (c2 69b k G s42 r1, c8 70a RP1024 s42 r1).

**The bounds below are derived from netem and from the law's own tolerance, not from those readings.**

## 2. The candidates, as formulas (release code; binary `cae42aff`)

All scored rows ran `cae42aff…` (main's release build). bbr_rs's changes since that build's commit
`0522c480` are `#[cfg(test)]` or comments; `c134ed05` keeps the release `.text` identical [code].
Line numbers are main `37ab77fc`, `raptorpath/src/transport/bbr_rs.rs`.

### 2.1 m̂ (RTprop)

```text
r_e   = a_e − max_{k ∈ event} s_k                                     :877–886, :1809
m̂    ← r_e        if mode ≠ ProbeRtt and r_e ≤ m̂ (stamp ← a_e)       :1820–1823
ProbeRtt entry      when a_e − stamp > 10 s                            :1805–1807, :2235
m̃    = min r_e over one clean round: events that ack a packet sent
        after the drain moment P_d (in-flight < 0.75·b̂·m̂ + mtu)      :1517–1555, :1615
m̂    ← m̃ at ProbeRtt exit (up or down)                               :1564
```

| symbol | provenance |
|---|---|
| a_e | the event clock, read once at the ACK event's first callback (`config.clk()`), never quinn's poll stamp [code] |
| s_k | quinn's send stamp, taken before the packet is built, so ≤ the wire send [code, quinn-rttmin.md §0] |
| 10 s, 0.75, one round | cited BBR v1 values; `RWM_BBR_PROBERTT_ROUNDS = 1` declared (K10) |

- m̂ only falls between re-seeds. It can rise only at a ProbeRtt exit, to the drained round's minimum.
  So the one route to inflation is a re-seed whose round is not drained.
- **It is meant to equal** the path's zero-queue minimum RTT (BBR's RTprop).
- **The app dwell is excluded by construction:** s_k is stamped when quinn builds the packet, after the
  engine store. Copa's min_rtt (E03) reads the app echo, which includes the store dwell.

### 2.2 b̂ (link rate)

```text
per acked packet k with send record rec(k) (BBR SendPacket):
  interval_k = max( s_k − rec.first_sent , a_e − rec.delivered_time )                    :383–385
  ρ_k        = (delivered − rec.delivered) / interval_k                                   :395–402
  admitted iff interval_k ≥ max(m̂, 1 ms)                                                  :391–395
           and ( not AL_k  or  ρ_k > b̂ )                                                  :406–411
b̂ = Nichols windowed max of admitted ρ over 10 rounds; ages only when a sample is admitted :117–139
AL_k = quinn's app_limited at the ack, or rec(k) sent while a bubble was open             :328, :372–375
bubble opened when an ACK event ends app-limited: until delivered > delivered + in-flight  :1835–1837, :421
quinn app_limited = the transmit poll ended with nothing to send, not cwnd-blocked        Q:connection/mod.rs:940
bytes = quinn's packet size (the UDP payload)                                             Q:connection/mod.rs:1594
```

- **It is meant to equal** the bottleneck's delivery capacity in quinn's bytes, C_q (§3).
- **The filter does not age while every sample is app-limited and lower:** a rejected sample never calls
  `update_max`, and `update_max` is the only place the window advances. So under a store that keeps quinn
  app-limited, b̂ is a **held peak**. It is honest only if the peak was read before the throttle, and only
  while the link does not change.

### 2.3 A law that needs no rate

The Little form (store-holding-time.md §1, F2): λᵢ = nᵢ/T̂ᵢ, so the law reads only a time,

```text
n′ = n · (1 + q(δ)) · Σ wᵢ·R̂ᵢ / Σ wᵢ·T̂ᵢ          fixed point (1 + q(δ))·R̂ = T̂(n*)
```

with R̂ᵢ = m̂ᵢ here. It is scored by the existing static map (store-holding-time.md §3, QMIN row), with
m̂ in place of quinn's `rtt.min()` once §6 shows how far the two differ on the same rows. No new
statistic is registered for it.

## 3. Wire truth

Per leg, netem (`tools/l1/lib.sh` `scenario_params`): c1 1 Gbit/s, D 1 ms, J 0; c2 100 Mbit/s, 5 ± 3 ms;
c3 (c8's leg 1) 20 Mbit/s, 20 ± 5 ms; delay on both directions (`cli<k>` data, `srv<k>` ACKs). Without a
distribution table netem draws jitter uniformly in [D − J, D + J], and with `rate` it is FIFO [code].

- **Datagram on the wire.** W = netem `Sent` bytes / `Sent` pkts on the row's `cli<k>` qdisc, per row
  [rows]. netem's rate charges W per datagram (L2 frame: UDP payload + 8 UDP + 20 IP + 14 Ethernet).
  U = W − 42 is quinn's packet size [code: header sizes; inferred: the Ethernet header is in netem's
  length on veth].
- **C_q = (R/8)·U/W**, in quinn's bytes/s, per row and leg. The raw ratio b̂/(R/8) is reported beside it.
  If the 14 B Ethernet header were not charged, C_q would rise 1.1 %; that sensitivity is reported.
- **s = 8W/R**, one datagram's serialisation (c2 0.10 ms, c3 0.52 ms, c1 0.01 ms).
- **RTprop truth T0 = 2(D − J) + s**, the zero-queue minimum. The zero-queue median is **2D + s**.
  At c2 these are 4.1 and 10.1 ms: the jitter range is ±60 % of the nominal, far wider than q.
- **The delivered rate d** per path per tick: Δ`qab` over the trailing 1 s of `[QCC]` ticks [rows].
- **Store state** on the nearest `[DIAG]` tick: `win=a/b` (outstanding / cap); at cap iff a ≥ b [rows].
- **Copa's inputs on the same ticks:** `rtp_us` (E03) and `btlbw` (E04, symbols/s; C in datagrams/s is
  R/(8W)) [rows].

## 4. Rows, ticks and strata

- **Rows:** every stored client log with `[QCC]` on binary `cae42aff`: 69a g1, 69b k/a/rt/l/p, 69c1 g3,
  69c2 c, 70a (`inventory.out`; 198 rows). Older-binary rows (bbr48b, 68u, 68v) are listed, not scored.
- **Strata:** cell × leg × hint × hand-off gate (`[GATES] RWM_HOFF_GATE`, not the arm tag) × pool. Arm
  tags differ by session: 69a g1 CAND and every G row carry the gate; 69c CAND, R4 and RP do not.
- **Unit of analysis:** the path-row. Every path-row's statistic is printed, with per-seed medians.
- **Ticks:** LATE = 10.5 s ≤ t ≤ t_last − 2 s (Copa's min_rtt leaves its first window at 10.3 s, K01).
  Rows with no LATE tick (the 4 s c1 rows, the 12 s Realtime rows) are scored on EARLY =
  1.5 s ≤ t ≤ t_last − 1 s, labelled EARLY. A path-row needs ≥ 8 scored ticks, a stratum ≥ 4 such
  path-rows, else UNSCOREABLE.
- **Regime witness Q** (the standing queue the brief names): on the nearest `[DIAG]` tick, Copa's
  `rtp_us` on that path > 2D + s + 1 ms. m̂ is scored on all ticks and again on Q ticks.

**Coverage limits, stated now:** no c8 Realtime row and no c1 Auto or Realtime row exists under bbr_rs;
every Auto and Realtime row carries the hand-off gate; the store is the dynamic law (`RWM_STORE` unset)
on every row, and only 70a varies the pool.

## 5. Bounds, statistics and outcomes (registered)

q(δ) is the law's own runway, `store_cap.rs::codel_setpoint_q`: Bulk 0.100, Auto 0.0667, Realtime 0.050.
An input error larger than q(δ) in the BDP product is a standing queue larger than the one the dial
permits, so q(δ) is the tolerance.

### 5.1 m̂

- **M1 (physical):** m̂ ≥ T0 on every tick. Any tick below is **DISHONEST-LOW** (K16's class).
- **M2 (no queue):** m̂ ≤ 2D + s + 1 ms. Above the zero-queue median plus 1 ms of host time, the
  reading carries queue.
- **Verdict per stratum:** **HONEST** iff M1 holds on every tick and every path-row holds M2 on ≥ 0.95 of
  its scored ticks; **DISHONEST-HIGH** iff any path-row is below 0.95 (count printed); else UNSCOREABLE.
- **M3 (precision, reported, not an estimator verdict):** e_m = m̂/T0 − 1 per path-row median, against
  q(δ). Where J > 0 the jitter range exceeds q, so which point of the range the law needs is a law
  question (F01's note), not this estimator's.
- **Re-seeds:** at each `qrn` increment, m̂ after / m̂ before, and whether m̂ after holds M2.
- **Held share** (rule 18): the share of scored ticks with m̂ unchanged is printed. m̂ is a minimum, so a
  high share is by design; a path-row whose `qrn` never increments over ≥ 20 s of LATE ticks is a finding.

### 5.2 b̂

- e_b = b̂/C_q − 1 per tick.
- **Verdict per stratum:** **HONEST** iff every path-row has |e_b| ≤ q(δ) on ≥ 0.90 of its scored ticks;
  **OVER-READ** iff any path-row has e_b > q(δ) on > 0.10 of its ticks; **UNDER-READ** iff any path-row has
  e_b < −q(δ) on > 0.10 (both may fire; counts printed).
- **Fresh and held:** a tick is HELD iff b̂ equals the previous tick's value, AL iff `qal`'s sends_marked
  rose during it. **DEGENERATE-HELD** (rule 18) on a path-row iff ≥ 0.90 of its scored ticks are HELD; the
  verdict then names the share and draws nothing from that path-row's e_b.
- **Product (reported):** b̂·m̂ / (C_q·T0) and / (C_q·(2D + s)).

### 5.3 Circularity (does b̂ read back the store's throttle?)

The distinguishing test: **b̂ is circular iff, when the store's throttle holds the delivered rate below
the link, b̂ follows the delivered rate down.** An honest-but-held b̂ stays up; a circular one falls.

- **Throttled tick:** store at cap (a ≥ b) **and** AL **and** d/C_q < 1 − q(δ).
- **Live path-row:** ≥ 10 throttled ticks. **VACUOUS** stratum: < 4 live path-rows.
- **C1:** on a live stratum, **CIRCULAR** iff the median over live path-rows of (median b̂/C_q on its
  throttled ticks) < 1 − q(δ); **NON-CIRCULAR (pinned regime)** iff ≥ 1 − q(δ).
- **C2 (70a, pool 1024 / 1536 / 2048 at c8):** per leg, the arm medians of the path-row median d/C_q and
  b̂/C_q. **Live** iff the d/C_q arm medians span ≥ 0.05. On a live leg, **NON-CIRCULAR** iff the b̂/C_q
  arm medians span < 0.025; **CIRCULAR** iff b̂/C_q moves in d's direction by ≥ half of d's span;
  else AMBIGUOUS. A leg that is not live is VACUOUS.
- **Consequence fixed now:** VACUOUS reads **NEEDS-MORE-ROWS(knee)**, never NON-CIRCULAR. And whatever C1
  and C2 read, the stored rows never bind near the knee (store-holding-time.md §2.3: caps 3–9 × the knee),
  so the knee regime is not tested by them. An adopt of b̂ needs the knee-regime rows of §5.5.

### 5.4 Decision rule

- **m̂ ADOPT-AS-INPUT** iff HONEST in every scored c2 and c8 stratum, both legs (c1 reported, as it is
  host-bound).
- **b̂ ADOPT-AS-INPUT** iff HONEST in every scored c2 and c8 stratum, both legs, no DEGENERATE-HELD
  stratum, C1/C2 not CIRCULAR, **and** the knee-regime rows pass. Before those rows exist the best b̂ can
  read is **CONDITIONAL (knee rows owed)**.
- Otherwise the input reads its verdict and §8 drafts the fallback (N·pool ceiling as a declared resource
  bound, bind fraction gauged, the input DISHONEST-INPUT).
- ADOPT-AS-INPUT says the estimator reads the wire within the law's tolerance. It does not say the law
  works.

### 5.5 Predictions (before scoring)

- **m̂:** HONEST at c2 and c8, both legs, every hint (the min of a drained wire clock excludes the store
  dwell). Risk: a re-seed taken while the wire carries bbr_rs's own queue lifts m̂ above M2 on some ticks
  at c8 leg 0. M3: e_m > q at c2 and c8 (jitter), ≤ q at c1. Copa's rtp on the same ticks fails M2 on most
  LATE ticks (witness Q fires).
- **b̂:** from the code, the jitter over-read (cc-defect-bbrrs-bhat-overread: +2–12 %) grows with J/D:
  largest on c2 and c8 leg 0 (J/D = 0.6), smaller on c8 leg 1 (0.25), none from jitter at c1. After the
  header conversion (U/W ≈ 0.97) honest reads ≈ 1.00. Predicted: HONEST at Bulk on c8 leg 1, marginal at
  Bulk on c2 and c8 leg 0, **OVER-READ at Auto and Realtime** on c2 and c8 leg 0 (q ≤ 0.067).
  Few DEGENERATE-HELD path-rows on these rows (the store is pinned at N·pool, above the knee).
- **Circularity:** C1 VACUOUS or NON-CIRCULAR on these rows; C2 VACUOUS (the pools move goodput by
  ~10 %, mostly through holes, not through the per-leg delivered rate).
- **Knee regime, from the admit rule (§2.2), both branches:**
  - *Held branch.* If the sender filled the link once before the store bound (the boot cap 128 exceeds
    the BDP: c2's BDP ≈ 96 datagrams at 2D), b̂ holds C_q while the store keeps quinn app-limited: honest
    but stale, NON-CIRCULAR.
  - *Circular branch.* If the store bound from the first round (c8: boot 128 total against Σ BDP ≈ 173
    at 2D, so a leg may never fill), the first admitted samples are app-limited peaks of a throttled flow;
    b̂ = the peak delivered rate ≤ C_q, and in closed loop it grows only if (1 + q)·m̂ ≥ T_loop at load
    (store-holding-time.md §1: T_hold at c2's 0.95 point is 18.4 ms against m̂ ≈ 5–9 ms), so it does not
    grow: CIRCULAR.
  - The VM set of §9 decides between them.

---

## 6. Result (scored 2026-12-03 against §1–§5, registration commit `eca7372f`)

**Neither input passes its registered bound, so nothing is adopted; the fallback (§8) is drafted and the
knee rows (§9) are specified.**

| candidate | registered verdict (c2, c8) | how far off | circularity |
|---|---|---|---|
| m̂ (RTprop) | **DISHONEST-HIGH** in 13 of 15 loaded c2/c8 strata (M2 fails on > 5 % of ticks in 2–11 path-rows per stratum); M1 holds on every tick of every row | above 2D + s + 1 ms by at most 2.5 ms (c2 legs) and 3.8 ms (c3 leg); median 0.95–1.00 × (2D + s); never above the zero-queue top 2(D + J) + s on any loaded row | — |
| b̂ (rate) | **OVER-READ** in 14 of 15 loaded c2/c8 strata, Bulk included | median 1.088–1.095 × C_q on c2-type legs, 1.070–1.072 on c8's leg 1; p95 1.14–1.15 | **VACUOUS** on c2 and c8 (C1 and C2): **NEEDS-MORE-ROWS(knee)** |
| rate-free (Little, R̂ = m̂) | — | runs to the floor at c2, c8 and c1s (§7.3) | — |

By §5.4: **m̂ not adopted, b̂ not adopted.** E03 and E04 stay DISHONEST-INPUT; §8's fallback is the
drafted route.

### 6.1 Rows (`inventory.out`, `score.out`)

All on binary `cae42aff…` (stage ledgers' `=== binary … sha256` lines; 70a's `BINSHA.txt`). 198 rows, 294
path-rows, 236 scoreable (≥ 8 ticks). The 58 short ones are c1 path-rows of the 4 s rows (69a g1, 69c1 g3);
c1 is scored on 69c2's 50 s rows. Older binaries (bbr48b: 72 logs; 68u, 68v: 63) are not scored.

| session | stage | cells, hint | arm (gate) | rows |
|---|---|---|---|---|
| 69a | g1 | c1s, c1d, c2, c8 Bulk | CAND (hoff = 1) | 48 |
| 69b | k | c2, c8 Bulk | G (hoff = 1), R4 (hoff = 0) | 24 |
| 69b | a, p | c2 Auto (p: source 70 Mbit/s), c8 Auto | G (hoff = 1) | 18 |
| 69b | rt, l | c2 Realtime (rt: 12 s rows; l: source 0.14 Mbit/s, 60 s) | G (hoff = 1) | 18 |
| 69c1 | g3 | c1s, c1d, c2, c8 Bulk | CAND (hoff = 0) | 48 |
| 69c2 | c | c1s, c1d Bulk, 50 s | R4 (hoff = 0) | 24 |
| 70a | — | c8 Bulk, pool 1024 / 1536 / 2048 | RP (hoff = 0) | 18 |

**Deviation (a stratum split, no bound changed):** the drivers' `rate=` field shows that 69b p (Auto,
70 Mbit/s) and 69b l (Realtime, 0.14 Mbit/s) have source-limited senders. The registration did not foresee
it. They are split out as `src=` strata, because a source-limited sender is app-limited by design. Pooled
with the unlimited rows, c2 Auto reads DISHONEST-HIGH and OVER-READ either way.

**The unit conversion holds [rows].** On every saturated c2/c8 path-row the delivered rate (Δ`qab`) is
1.001–1.002 × C_q (row medians), with W = 1 296–1 300 B per datagram from netem's counters. So the
quinn-byte capacity U/W·R/8 is the right yardstick: b̂'s excess over C_q is an excess over what the wire
delivered on the same ticks. Without the Ethernet header in netem's length, b̂/C would read 1.06–1.09
instead of 1.07–1.10. The verdicts are the same.

### 6.2 m̂

Per stratum (`score.out` "strata"; e_m = m̂/T0 − 1; m̂ medians per seed in ms):

| cell, leg, hint (gate, pool) | path-rows | verdict (rows failing M2) | m̂ s42 / s7 | e_m | Copa rtp, same ticks |
|---|---|---|---|---|---|
| c2 Bulk (0, 2048) | 18 | DISHONEST-HIGH (4) | 9.89 / 9.90 | 1.41 | 190 ms (18.8 × 2D + s) |
| c2 Bulk (1, 2048) | 18 | DISHONEST-HIGH (7) | 9.70 / 9.57 | 1.35 | 15.4 ms |
| c2 Auto (1) | 6 | DISHONEST-HIGH (3) | 9.96 / 10.03 | 1.43 | 16.2 ms |
| c2 Auto (1), source 70 Mbit/s | 6 | HONEST (0) | 8.39 / 9.52 | 1.26 | 10.5 ms |
| c2 Realtime (1), EARLY, 12 s rows | 12 | DISHONEST-HIGH (5) | 7.31 / 8.59 | 0.88 | 10.5 ms |
| c2 Realtime (1), source 0.14 Mbit/s | 6 | HONEST (0) | 4.89 / 4.87 | 0.21 | 5.4 ms |
| c8 leg 0 Bulk (0, 1024 / 1536 / 2048) | 6 / 6 / 24 | DISHONEST-HIGH (2 / 3 / 10) | 9.64–10.92 | 1.40–1.43 | 74–77 ms (7.3–7.6 ×) |
| c8 leg 0 Bulk (1, 2048) | 18 | DISHONEST-HIGH (7) | 9.92 / 9.67 | 1.39 | 16.3 ms |
| c8 leg 0 Auto (1) | 6 | DISHONEST-HIGH (4) | 10.79 / 9.01 | 1.45 | 18.2 ms |
| c8 leg 1 Bulk (0, 1024 / 1536 / 2048) | 6 / 6 / 24 | DISHONEST-HIGH (2) / HONEST / DISHONEST-HIGH (11) | 38.8–39.5 | 0.28 | 118–127 ms (2.9–3.1 ×) |
| c8 leg 1 Bulk (1, 2048) | 18 | DISHONEST-HIGH (5) | 39.28 / 40.07 | 0.31 | 46.2 ms |
| c8 leg 1 Auto (1) | 6 | DISHONEST-HIGH (2) | 39.23 / 37.43 | 0.26 | 47.8 ms |
| c1s Bulk (0), 50 s rows | 12 | HONEST (0) | 2.25 / 2.24 | 0.12 | 3.4 ms |
| c1d legs 0 / 1 Bulk (0), 50 s rows | 12 / 12 | HONEST (0) | 2.18 / 2.18 | 0.08–0.09 | 3.2–3.3 ms |
| c1d legs 0 / 1 Bulk (1), EARLY | 4 / 4 | HONEST (0) | 2.17–2.18 | 0.08 | 2.6 ms |

- **M1 (physical floor):** 0 ticks below T0 on 236 path-rows. Unlike quinn's `rtt.min()` (K16), the event
  clock never reads an impossible minimum.
- **M2 fails in the registered sense.** The failing ticks sit at 11.1–13.6 ms on c2-type legs and
  41.5–45.3 ms on the c3 leg. They are re-seeds: at ProbeRtt exits m̂ moves by ×0.65–1.70 (p05–p95) on
  c2/c8 leg 0, and 0–24 % of loaded re-seeds per stratum land above M2 (`score.out`, re-seeds). Between re-seeds m̂
  only falls.
- **The standing-queue regime the brief names** is the hoff = 0 rows: Copa's min_rtt reads 7.3–18.8 ×
  (2D + s) on leg 0 and ~3 × on leg 1 there, on the same ticks where m̂ reads 0.97–0.99 ×. The witness Q
  (Copa above M2) fires on 0.92–1.00 of LATE ticks there (row medians). **m̂ does not see the sender's
  store dwell** [rows], as §2.1 says it cannot [code].
- **M3 (precision, reported):** e_m 1.26–1.45 on c2-type legs, 0.26–0.31 on the c3 leg: m̂ reads the
  middle of the jitter range, not its floor. At c1 (J = 0) e_m is 0.08–0.09 (c1d) and 0.12 (c1s), against
  q(Bulk) = 0.10.

### 6.3 b̂

| cell, leg, hint (gate, pool) | path-rows | verdict (rows over, under) | b̂/C_q p05 / p50 / p95 (ticks) | raw b̂/(R/8) |
|---|---|---|---|---|
| c2 Bulk (0 / 1) | 18 / 18 | OVER-READ (18 / 18) | 1.056 / 1.089 / 1.143 | 1.054 |
| c2 Auto (1) | 6 | OVER-READ (6) | 1.055 / 1.090 / 1.143 | 1.056 |
| c2 Auto (1), source 70 Mbit/s | 6 | OVER-READ (6); 2 DEGENERATE-HELD | 1.041 / 1.121 / 1.176 | 1.067 |
| c2 Realtime (1), EARLY | 12 | OVER-READ (12) | 1.051 / 1.082 / 1.124 | 1.046 |
| c2 Realtime (1), source 0.14 Mbit/s | 6 | UNDER-READ (6); **6 DEGENERATE-HELD** | 0.013 / 0.016 / 0.022 | 0.014 |
| c8 leg 0 Bulk (0: 1024 / 1536 / 2048; 1: 2048) | 6 / 6 / 24 / 18 | OVER-READ (every row) | 1.054–1.058 / 1.088–1.094 / 1.139–1.149 | 1.053–1.060 |
| c8 leg 0 Auto (1) | 6 | OVER-READ (6) | 1.057 / 1.091 / 1.142 | 1.057 |
| c8 leg 1 Bulk (0: 1024 / 1536 / 2048; 1: 2048) | 6 / 6 / 24 / 18 | HONEST / OVER-READ (2) / (6) / (3) | 1.048–1.050 / 1.070–1.072 / 1.096–1.104 | 1.035–1.037 |
| c8 leg 1 Auto (1) | 6 | OVER-READ (6) | 1.049 / 1.071 / 1.097 | 1.036 |
| c1s Bulk (0) | 12 | OVER-READ (12) | 1.011 / 1.069 / 1.200 | 1.036 |
| c1d legs Bulk (0 / 1) | 12–16 per leg | OVER-READ + UNDER-READ | 0.67–0.81 / 0.99–1.03 / 1.06–1.13 | 0.96–0.99 |

- **The over-read grows with J/D, as predicted:** +9 % at J/D = 0.6 (c2-type legs), +7 % at 0.25
  (c3 leg). At c1 (J = 0) it is +1 % on c1d and +7 % on c1s. c1d is receiver-bound (delivered 0.41 ×
  C_q), so its wire truth is not the netem rate [rows].
- **No clamp binds.** The sampler's interval floor max(m̂, 1 ms) is set by m̂ on every tick (m̂ ≥ 2.1 ms
  everywhere), so the 1 ms floor binds on 0 ticks.
- **Held (rule 18).** On saturated rows b̂ is fresh: HELD 0.03–0.19 of ticks on c2-type legs, 0.63–0.68
  on c8's slow leg (few rounds per 0.25 s tick), AL ≤ 0.16. No saturated row is DEGENERATE-HELD.
  **The two source-limited strata are the rule-18 finding:**
  - 69b l (0.14 Mbit/s source): b̂ = 0.013–0.022 × C_q, HELD on 0.99–1.00 of ticks, AL 1.00. A sender
    that never filled the link holds the peak of its own app-limited samples: **b̂ reads the source, not the
    link.** It is the circular mechanism, with the source as the throttle.
  - 69b p (70 Mbit/s source, d = 0.91 × C_q): b̂ = 1.10–1.17 × C_q, AL 0.99–1.00. App-limited samples are
    admitted only when they raise b̂, and nothing ages it, so b̂ becomes a raise-only maximum: higher than
    on the saturated rows.

### 6.4 Circularity

- **C1:** VACUOUS in every c2 and c8 stratum (0–1 live path-rows). On the loaded rows the store never
  holds the delivered rate below the link: d = 1.000–1.002 × C_q and AL ≤ 0.16 (stratum medians). At c1s it is live (11 path-rows;
  the store at its cap on 0.24 of ticks, AL 1.00, d = 0.88 × C_q, stratum medians) and reads **NON-CIRCULAR (pinned
  regime)**: b̂ = 1.074 × C_q on the throttled ticks. That cap is 2 048, above c1s's knee band.
- **C2 (70a):** VACUOUS on both legs. The pools move d/C_q by 0.000, so they never throttle a leg's
  delivered rate (b̂ spans 0.005 and 0.003).
- **Registered consequence: NEEDS-MORE-ROWS(knee).** The stored rows do not contain the regime in which
  §27 found circularity. §9 specifies the rows.
- **Prediction check:** C1 VACUOUS or NON-CIRCULAR and C2 VACUOUS: MET.

### 6.5 Predictions, scored

| prediction (§5.5) | outcome |
|---|---|
| m̂ HONEST at c2 and c8, every hint | **MISSED**: DISHONEST-HIGH in 13 of 15 loaded strata, by ≤ 2.5–3.8 ms |
| re-seeds lift m̂ above M2 on some c8 leg-0 ticks | MET, and at c2 and on c8's slow leg too |
| M3: e_m > q at c2 and c8, ≤ q at c1 | MET at c2, c8 and c1d; MISSED at c1s (0.12 > 0.10) |
| Copa's rtp fails M2 on most LATE ticks | MET on hoff = 0 rows (Q 0.92–1.00); on hoff = 1 rows Copa reads 1.5–1.8 × |
| b̂ over-read grows with J/D | MET (+9 % at 0.6, +7 % at 0.25) |
| after the conversion honest reads ≈ 1.00; HONEST at Bulk on c8 leg 1 | MET on one of the four leg-1 Bulk strata |
| marginal at Bulk on c2 and c8 leg 0 | **MISSED**: OVER-READ on every row (p95 1.14 against 1.10) |
| OVER-READ at Auto and Realtime on c2 and c8 leg 0 | MET |
| few DEGENERATE-HELD path-rows | MET for unlimited sources; the source-limited rows were not foreseen (§6.3) |

## 7. What it says (post hoc, outside the registered set)

### 7.1 m̂ is a wire minimum that rises with load inside netem's jitter range

- **Every loaded path-row stays within netem's zero-queue range** [rows]: all ticks lie in
  [2(D − J) + s, 2(D + J) + s] on 185 of 186 path-rows at c2 and c8; the 186th, a source-limited
  row, has one tick at 37.6 ms.
- **Its level depends on the load:** 4.9 ms at c2 with a 0.14 Mbit/s source, 9.9 ms with a saturating
  one. The same path, the same estimator.
  - With `rate`, netem is FIFO: a packet with a short draw cannot leave before the one ahead of it.
  - So at load, even a drained round's samples carry the larger draws of earlier packets [inferred].
  - **M2's premise was wrong for these cells:** it assumed independent draws, so that a minimum reads
    below 2D. At load, the zero-queue median 2D is what a minimum reaches.
- **So m̂ is honest about the wire and blind to the sender's store.** Where Copa's min_rtt reads 7–19 ×
  2D, m̂ reads 0.95–1.00 ×.
- **But it is not a load-free RTprop.** A store law that reads it closes a loop: more load raises m̂,
  which raises the cap. The loop is bounded by 2(D + J) + s; nothing here measures whether it is stable.

### 7.2 b̂ over-reads by jitter, and under app-limit it is not a rate estimate

- **Saturated, b̂ is a rate:** fresh on most ticks, 1.07–1.09 × C_q in median, rising with J/D. That is
  cc-defect-bbrrs-bhat-overread's +2–12 %, now measured against the delivered wire rate.
- **App-limited, it is not:**
  - It is the maximum of whatever the sender delivered.
  - That reads the source's rate if the sender never filled the link (69b l).
  - It ratchets above the link if it did (69b p).
- **The store law would make the sender app-limited exactly where it binds.** So the regime the law needs
  is the one in which b̂ stops measuring the link. This is §27's finding through a different gate, and the
  stored rows cannot show which branch of §5.5 the store takes.

### 7.3 The rate-free law (Little form) with R̂ = m̂

- From store-holding-time's map (`holdtime.out`), the lowest holding time is 15.0 ms at c2 (W 16),
  16.3 ms at c8 (W 32) and 2.99 ms at c1s (W 64).
- With m̂ at load, (1 + q(Bulk))·m̂ is 10.9 ms (c2), 10.9 ms (c8; leg 1 carries ~0 at small W) and
  2.5 ms (c1s).
- Each is below the map's minimum, so r(W) < 1 on the whole map and **the Little form runs to the floor at
  all three**.
- m̂ sits 2.0–3.7 ms above quinn's `rtt.min()` at c2/c8 (`score.out`), which store-holding-time's QMIN row
  already sent to the floor.
- **Fed m̂, the rate-free exit is closed.** It would need a time near the top of the loop, which no wire
  estimator here supplies.

### 7.4 For the law, not the inputs

- With m̂ ≈ 2D + s and an honest C, F1's ask at c2 is (1.1)·9 538·0.0101 ≈ 106, about 0.62 of the knee
  (F01's "nominal 2D" row).
- **Honest-at-load inputs still undersize the shipped sentence.** That is F01's open defect, and nothing
  here changes it.

## 8. Fallback (draft for paper §6.1 and the ledger; the paper is not edited here)

> **Store law inputs (§6.1).** The law cap = (1 + q(δ))·Σᵢ bᵢ·Tᵢ needs, per path, a link rate bᵢ that the
> store does not itself set and a time Tᵢ from a wire clock. No such pair is available in the engine.
>
> - Copa's max_bw and min_rtt (the shipped inputs) read 7–24 × the link and 7–19 × the propagation delay
>   under the sender's own queue (ledger E03, E04).
> - The wire controller's estimators, measured on the VM (store-inputs-bbrrs.md):
>   - m̂ reads the wire within netem's zero-queue range at every cell, but at load it reads the middle of
>     the jitter range, not the floor;
>   - b̂ over-reads the delivered wire rate by 7–9 % under jitter, more than q(δ) off Bulk. Where the
>     sender is app-limited, b̂ holds the maximum of what it delivered, which is the source's rate when the
>     link was never filled.
> - Neither is a store input until the knee-regime measurement decides b̂'s circularity.
>
> **The ceiling is a declared resource bound, outside the law:**
>
> ```text
>   cap = min( ask , N · pool ) ,   pool = 2 048 source seqs per path (declared; the per-path memory budget)
> ```
>
> - Its provenance class is "resource bound stated outside the law" (FORMULA-FIRST).
> - Its bind fraction, the share of LATE ticks with cap = N·pool (`[SUMCAP] pin=`), is reported on every
>   battery.
> - While the inputs are dishonest it binds on 0.74–1.00 of ticks at c2 and c8 (F01). Every result taken
>   at a cell where it binds above 0.5 is a result about the bound, not the law (rule 18).
> - The store law itself is left open (F01 UNDERIVED).

**Ledger:**
- **E03 and E04 stay DISHONEST-INPUT.** Their fix candidates are updated with these readings.
- **F01's clamp line names the ceiling as the declared bound,** with its bind gauge, when the paper text
  lands.
- That is a paper and ledger edit for the owner's change, not made here.

## 9. The rows that would decide b̂ (smallest set; not registered, not run)

**Host bench first** (rule 14; reg-c8-store-place.md §3.2 item 1). Specified here, not built.
- **Setup:** `cc_sim` with bbr_rs under a flight cap n, the c2 shape with netem's FIFO jitter, and
  n ∈ {0.5, 0.75, 1, 1.5, 3} × the knee.
- **Two starts:**
  - (a) the cap binding from the first packet;
  - (b) a cap above the BDP for 2 s, then n.
- **Reads, time-resolved:** b̂, the delivered rate and AL.
- **Registered bands:**
  - start (a): b̂ ∈ [d, 1.15·d] (circular, raise-only);
  - start (b): b̂ ≥ 0.95·C_q, held (honest but stale).
- **If (b) also tracks d, b̂ is circular in both branches,** and the VM rows are not needed for the
  fallback decision.

**VM set** (one session, batched; static store, bbr_rs, `RWM_QUIC_CC=bbr_rs RWM_STORE=<n>`):

| cell, hint | n | rows | why |
|---|---|---|---|
| c2-100 Bulk | 96, 128, 160, 192, 512 | 5 × 2 seeds × 3 reps = 30 | §27's grid around the knee (167); 512 is the unthrottled reference |
| c8-100 Bulk | 192, 256, 320, 512 | 24 | the two-leg knee (340); leg 1 starves below 160 (store-holding §3) |
| c2-100 Auto | 128, 192 | 12 | off-Bulk, so the over-read meets q = 0.067 |

- **Total:** 66 rows of 600 MB (~50 s) plus a smoke, about 1.2 h, inside the 5 h cap.
- **Witnesses, two-sided:**
  - `[GATES] RWM_STORE=<n>` on both ends, the "burst-robust BBR" echo and `[QCC]` on every path;
  - store at cap on ≥ 0.5 of LATE ticks for n below the knee, and on < 0.1 for n = 512;
  - AL rising on the binding rows and ≤ 0.16 on n = 512;
  - `[TRUTH]` per leg.
- **Statistic:** per path-row, LATE medians of b̂/C_q and d/C_q, with C_q from netem's counters (§3).
- **Registered prediction** (from §6.3 and the admit rule; a static store binds from the first packet,
  start (a)):
  - for n below the knee, b̂/C_q ∈ [d/C_q, 1.15·d/C_q] and below 0.90, so **CIRCULAR**;
  - at n = 512, b̂/C_q = 1.09 ± 0.03 (c2), the over-read of §6.3.
- **Falsified if** b̂/C_q ≥ 0.95 at n ≤ 128 on c2: then b̂ is NON-CIRCULAR even from a throttled start.
- **The same rows measure m̂ against load.** Predicted: m̂/(2D + s) rises with d/C_q, from about 0.5 at
  the lowest n toward 1.0 at 512 (§7.1).
- **Start (b) has no VM arm.** No env clamps the store after start-up. It is decided on the bench, or by a
  test-seam env, which would be an engine change.

## 10. Ledger (this change)

E03 and E04 carry a dated 2026-12-03 reading of §6 in `evidence` and `fix_class`. Their verdicts are
unchanged (DISHONEST-INPUT). Checks: `render.py --check`, `tools/ci/ledger_check.py` and
`tools/l1/test_pinned_law_check.py` pass.

## 11. Files and reproduction

| file | what |
|---|---|
| `rows.py` | reads every `[QCC]` row in memory from the stored tarballs (no extraction); `python -I -X utf8 rows.py docs/l1-raw` prints `inventory.out` |
| `score.py` | the registered statistics per path-row and stratum, C2, re-seeds, m̂ against `rtt.min()`, the product, and the post-hoc block; `python -I -X utf8 score.py docs/l1-raw > score.out` |
| `inventory.out`, `score.out` | outputs at this commit |
