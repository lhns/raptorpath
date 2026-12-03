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
