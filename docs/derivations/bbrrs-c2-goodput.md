# cc-defect-bbrrs-c2-goodput — diagnosis (2026-12-01, read-only, no VM)

Scripts: `scratchpad/bbrgp-scripts/` (`python -I <script> <diag-ld dir> <arm-regex>`):
`rows.py`, `wire.py` (link busy/idle from the QDISC line), `epoch.py` (per min-filter
epoch), `seg.py`, `span.py`, `basewin.py`, `c8legs.py`, `ticks.py`, `idle.py`, `buckets.py`.
Data: `docs/l1-raw/hoff68/rep68/diag-ld` (plan 68 K2/K8/A2 rows), `hoff68v/rep68v/diag-ld.tgz`
and `hoff68u/rep68u/diag-ld.tgz` (extracted to `scratchpad/bbrgp-data/`).

## 0. Summary

- **Resolved in direction, not in size.** n = 3 per arm, one sample. 68r/68s/68t re-read
  plan 68's BASE and R4 rows (`REF68 18 BASE / R4 rows from ~/n68/...`), so "0.988 in
  68 and 68r" counts the same rows twice.
- **Mechanism.** The whole shortfall is **link idle time**. The sender is backlogged, and
  `bbr_rs`'s window is below the loaded loop whenever m̂ sits near the jitter floor.
  - W = 2·b̂·m̂ + A treats m̂ as the loop time.
  - On c2 (netem 5 ms ± 3 ms per direction, order kept) the loop a backlogged flow sees is
    about 15 ms, near 2·(d + j). A minimum taken from sparse packets (the handshake, or an
    unlucky one-round ProbeRtt) reads 4.8–5.1 ms, near 2·(d − j) + ε.
  - With 2·m̂ ≈ 10 ms and A ≈ 50 kB, W ≈ 160–180 kB, below L·R_ld ≈ 183 kB. The link then
    runs at 0.85–0.92 for the whole 10 s epoch.
- **Quinn's BBR never idles the link** at c2 in vivo. W is 1.2–2 MB (8–13× BDP), so
  netem's 1 000-packet queue stays full. Inferred from its ProbeRtt-tick window: b̂ over-reads
  about 7–15×, but BASE logs no m̂, so that figure is inferred. Its goodput is a bufferbloat
  artefact, not a better law.

## 1. Is 0.988 outside the A/A spread?

Per-row goodput (Mbit/s, `drv.out` `mean_mbps`, 600 MB per row):

| cell | BASE (quinn bbr) | R4 (bbr_rs, no gate) | GATE (bbr_rs + gate) |
|---|---|---|---|
| K2 | 90.260 / 90.331 / 90.325 | 89.957 / 88.417 / 89.215 | 89.666 / 89.444 / 89.385 |
| A2 | 76.190 / 76.496 / 76.276 | 76.109 / 75.340 / 74.462 | 89.706 / 89.636 / 87.603 |
| K8 | 94.516 / 99.775 / 97.8 (score) | 97.2 / 96.2 / 97.6 | 107.8 / 106.6 / 107.7 |

A/A references:
- **68v's T twin** (GATE twin on one binary, post-d3697f66, K2/A2). Medians GK2 89.774 vs
  TK2 89.531 (0.27 %); GA2 89.600 vs TA2 89.492 (0.12 %). Within one arm the rows spread
  0.17–0.73 %: GK2 89.68–89.83; TK2 89.26–89.73; YK2 89.41–89.86; TA2 88.97–89.62.
- **BASE's own row spread** is 0.08 % (K2) and 0.40 % (A2).
- **Round 1's clause (§48b/§17.5)** gave a 1.5–2.6 % goodput price at c2/c8. It is not an
  A/A spread.

Verdict:
- **K2 and A2.** All 3 R4 rows sit below all 3 BASE rows, which is the smallest p a 3-vs-3
  one-sided rank test can give (0.05 per cell). The median gaps are 1.2 % and 1.3 %,
  4–10× the twin's 0.1–0.3 %. The R4 row ranges are 1.7 % (K2) and 2.2 % (A2) against
  BASE's 0.08 % and 0.40 %. **It is a lower tail, not a shift.** The best R4 row is 0.3 %
  under BASE, inside the twin spread; the worst is 2.1–2.4 % under.
- **The link-idle readout resolves the mechanism at n = 3.**
  - R4: idle 0.26–1.66 s per row. BASE: 0.02–0.10 s.
  - All 6 R4 rows sit above all 6 BASE rows on idle.
  - Packets sent differ by ≤ 0.6 % (§2.1).
- **c8: 0.994 is NOT resolved.** BASE 94.5–99.8 and R4 96.2–97.6 overlap.

## 2. Mechanism (stored logs)

### 2.1 The accounting closes on link idle

netem `Sent bytes × 8 / 100 Mbit` = link busy time. Idle = row seconds − busy.

| row | secs | busy | idle | pkts |
|---|---|---|---|---|
| BK2 r1/r2/r3 | 53.18 / 53.14 / 53.14 | 53.13 / 53.11 / 53.11 | 0.05 / 0.02 / 0.03 | 514 359 / 513 932 / 513 902 |
| RK2 r1/r2/r3 | 53.36 / 54.29 / 53.80 | 53.10 / 53.07 / 53.08 | 0.26 / 1.22 / 0.72 | 511 360 / 510 351 / 513 477 |
| BA2 | 63.00 / 62.75 / 62.93 | — | 0.09 / 0.10 / 0.03 | ~606–611 k |
| RA2 | 63.07 / 63.71 / 64.46 | — | 0.35 / 1.01 / 1.66 | ~602–603 k |

Δsecs ≈ Δidle on every row (RK2 r3: 53.80 − 53.14 = 0.66 s against 0.72 − 0.03 =
0.69 s). Both arms put the same work on the wire: GE loss 2.40–2.50 % and netem drops are
equal. **The shortfall is entirely time the link sat idle.**

### 2.2 Where the idle sits: per min-filter epoch (between ProbeRtt episodes, `epoch.py`)

Every epoch with a deficit ≥ 0.4 s has m̂ ≤ 5.14 ms. Every epoch with m̂ ≥ 6.6 ms fills
≥ 0.986.

| row | epoch | m̂ (`qrt_us`) | b̂ | W (`qcwnd`) | 2·b̂·m̂ | qsr | B = hand − tx | fill | deficit |
|---|---|---|---|---|---|---|---|---|---|
| RK2 r2 | 0.5–10.3 s | **4.98 ms** | 12.40 | 176 k | 124 k | 15.2 ms | 384 | **0.897** | **0.98 s** |
| RA2 r3 | 0.5–10.3 s | **4.92 ms** | 11.74 | 162 k | 116 k | 15.1 ms | 426 | **0.854** | **1.39 s** |
| RA2 r2 | 40.6–50.6 s | **5.10 ms** | 12.61 | 181 k | 129 k | 15.5 ms | 2 297 | **0.917** | **0.83 s** |
| GA2 r3 (gate) | 0.5–10.3 s | 4.84 ms | — | — | — | — | — | 0.877 | 1.17 s |
| RK2 r3 | 0.5–10.3 s | 5.14 ms | 13.07 | 472 k (Startup) | — | 20.6 ms | 26 (app) | 0.957 | 0.41 s |
| RK2 r1 | 0.5–10.3 s | 6.63 ms | 13.19 | 233 k | 175 k | 19.1 ms | 274 | 0.986 | 0.13 s |
| all later epochs (R4) | | 6.98–11.68 ms | 13.0–13.7 | 240–420 k | | 19.6–32 ms | 1 500–2 300 | 0.986–1.003 | 0.00–0.14 s |

- **Backlogged, not app-limited.**
  - In the starved epochs B (datagrams waiting in quinn) is 384–2 297.
  - `app_limited` reads 0.000; `al_gt0` is 0.00–0.01 on RK2 r2 and RA2 r2/r3.
  - So the per-packet app-limited fix d3697f66 does not touch these epochs.
- **Window-limited.**
  - W / (L·qsr) = 0.87–0.95 in the starved epochs, which matches the measured fill.
  - Elsewhere it reads 1.00–1.10, where W covers the loop plus a standing queue.
- **Where the low m̂ comes from.**
  - In epoch 1 m̂ is fixed by t = 0.5 s, from the handshake and first Startup rounds, and
    stays the whole epoch. Read at t = 0.5 s: RK2 4.98 / 5.14 / 6.63; RA2 4.92 / 7.73 /
    7.03; GK2 6.21 / 5.78 / 6.97; GA2 8.23 / 10.35 / 4.84 ms.
  - RA2 r2's 5.10 ms came from the one-round ProbeRtt at 40.4–40.6 s: a lucky low minimum
    in that round.
- **Later epochs fill only because m̂ roughly doubles.** The one-round ProbeRtt minimum
  ~~m̃, taken at 0.75·T(1), reads 6.98–11.68 ms on 16 of 17 R4 readings.~~ **After review (2026-12-01):** 33 later-epoch readings, one of them at 5.10 ms (RA2 r2, which is ProbeRtt-sourced).
  - That is not the path floor: quinn's lifetime `rtt.min()` reads 4.9–7.7 ms.
  - The traffic in the round is dense, so order-kept jitter shows as head-of-line delay.
  - The law works there by accident of the measuring point. Under CLAUDE.md
    (MEASUREMENT DISCIPLINE 17) this is a **defect finding needing a ledger verdict**.
- **Status §48 Amendment 2 wrote this condition** ("once 2·m̂ < R̄₀ the estimate settles at
  A/(R̄₀ − 2·m̂) … the law needs a jitter allowance").
  - Its host test (`bbr_rs_c2_jitter_keeps_bhat_at_the_link_rate_*`) asserts b̂, a max
    filter, ≥ 0.9·L. It never asserts delivered rate.
  - In vivo b̂ held 11.7–12.6 MB/s (0.94–1.0 L) while delivery ran at 0.85–0.92 L. So the
    test passes while the defect is present.

### 2.3 Components of a median R4 row's idle (0.72 s, 1.33 %)

1. **Low-m̂ epochs:** 0.8–1.4 s each, on 3 of 6 R4 rows (4 of 12 `bbr_rs` rows in plan
   68, gate arms included).
2. **ProbeRtt:** 0.04–0.13 s per row (ticks labelled by a `qrn` step; `idle.py`).
   - Price by arithmetic (§5b): time share 0.34–0.66 % (`qrus` 0.18–0.35 s per row,
     5 episodes). The window there is f·b̂·m̂ = 49–108 kB against L·R_ld ≈ 183 kB, so it
     sends 0.27–0.59 of the link.
   - Bound: share × (1 − fraction) = 0.14–0.48 %, i.e. 0.07–0.25 s per row. R4's netem
     queue (W − L·R_ld ≈ 100–200 kB, 8–16 ms per episode, ≈ 0.04–0.08 s per row) absorbs
     part of it, leaving 0.03–0.2 s. That matches the 0.04–0.13 s measured.
   - This agrees with the congestion/placement worker's relayed reading (unreviewed): W1r2's
     table predicts 0.13–0.23 % ProbeRtt cost, so about 1 % of the 1.2 % is not ProbeRtt.
   - **ProbeRtt is not the culprit.** BASE's own 10 s ProbeRtt ticks cost it 0.30–0.33 s
     of send deficit, all absorbed by its full netem queue.
3. **Residual window-bound hiccups:** about 0.1–0.3 s per row (fill 0.986–0.998 in good
   epochs). The window binds by design (X ≈ 1.00), and the netem queue it leaves is only
   about 100 kB. A GE loss burst or ack-delay jitter that empties it idles the link.
   Whether the recovery window is the binding term there cannot be read from the logs:
   `qcwnd` = min(cwnd, recovery window).

### 2.4 Candidates the coordinator listed, priced

| candidate | reading on the stored rows | share of the shortfall |
|---|---|---|
| m̂ at the jitter floor → window below the loaded loop | §2.2: every large-deficit epoch | ~~~70–80 % (rows with a low-m̂ epoch carry 0.8–~~ **After review (2026-12-01):** the mechanism is ≈ 3.64 of the 5.22 s of wire idle (~70 %). The original cell read: (rows with a low-m̂ epoch carry 0.8–1.4 s of 0.26–1.66) |
| ProbeRtt duty (one round, f = 0.75) | §2.3 (2) | ~10–20 % (0.04–0.13 s) |
| pacing gain cycle | quinn ignores `pacing_rate` (pacer = 1.25·W/srtt, §48 claim 4). The cycle only moves the target gain test | none |
| cwnd gain | 2 (v1/quinn, same both sides). It binds only through m̂ | via m̂ |
| send-record ring (74651de2) | 8 192 records against ≤ 2 300 in flight at c2 → never overflows | none |
~~| Startup exit | RK2 r3 stays in Startup 9 % of lines, app-limited (B 26, store window 232–304). It fills 0.957 | ≤ 0.4 s on 1 row |~~ **After review (2026-12-01):** RK2 r3 is the 0.988 median row. Its ProbeBw stretch 6.4–10.4 s (m̂ 5.14 ms, W 182 kB, fill 0.904, 0.39 s) is the window mechanism, not a Startup exit.
| app-limited samples (5a) | R4 `app_limited` 0.000–0.089 (BASE 0.11–0.14). Samples are admitted raise-only pre-fix too, so they cannot pull b̂ down. The b̂ dips (11.1–12.6 against 13.2) sit in window-limited epochs: delivery ≤ W/R, an effect, not a cause | ≈ 0 |

## 3. Coordinator item 1: is the standard window limiting at c2? (`basewin.py`)

BASE K2 after 10 s:
- Quinn's window binds its own send queue. B = 346–1 034 is held in quinn, and
  sout − B ≈ W/MTU.
- But it binds at **W = 1 000–1 630 datagrams (1.2–2.1 MB), 8–13× the c2 BDP**
  (≈ 125 kB at 10 ms; 183 kB at the 15 ms loaded loop).
- So netem's 1 000-packet queue (≈ 100 ms) stays full and the link never idles.
- Before 10 s it is store-limited: B ≤ 2–20 on 33–49 % of ticks, sout 543–839, W above
  the outstanding data.

At its ProbeRtt ticks (10.0/20.1/40.1/50.1 s) BASE's `qcwnd` dips to 467–710 kB
= 0.75·b̂·m̂ (§47's fingerprint):
- That gives b̂·m̂ ≈ 0.62–0.95 MB. With quinn's m̂ = lifetime `rtt.min()` ≈ 4.9–6.6 ms,
  **b̂ ≈ 94–194 MB/s, about 7–15× the 12.5 MB/s link (inferred: BASE does not log m̂).** This is §48 claim 3, the adjacent-event
  estimator latching ack clusters.
- Even its ProbeRtt window exceeds pipe plus queue, so BASE's ProbeRtt idles nothing.

**So "do it like the standard" cannot mean "take its law".** On c2 quinn's BBR is not a
window controller (§47 found the same at c1s). The store is the outer brake (2 048), and
the over-read b̂ makes W a bufferbloat cap. Matching its goodput exactly means keeping a
standing netem queue. The defensible target is goodput within the A/A spread **with a
window that covers the loaded loop**, which §6 proposes.

## 4. Coordinator item 2: every behavioural difference, bbr_rs (0522c480) against quinn-proto 0.11.14

`B:` = `git show 0522c480:raptorpath/src/transport/bbr_rs.rs`.
`Q:` = `quinn-proto-0.11.14/src/congestion/bbr/{mod.rs, bw_estimation.rs}`.

Change list: `git log 0522c480 -- raptorpath/src/transport/bbr_rs.rs` gives 16 commits.
- Behavioural: 51bc04bd (port + sampler), 61172f9f (recovery floor), c407bd99 (window
  law), 0dbb8267 (one-round ProbeRtt), 74651de2 (ring), d3697f66 (per-packet app-limited).
- Observation, tests or refactor only: 1ed2aabd, 3a6b1627, 6d2e379b, 9018cf3c (inert clock
  and plant seams), 06dc5e02 and 2af58d05 ([QCC] gauges), 1b8dbfbd and 94d94b1d (tests,
  inert scaffolding), 97801f74 (bench), 43a70ae8 (counter).

The 68 rows ran 74651de2's controller (BINSHA commit 46a78532), i.e. without D10.

| # | difference | bbr_rs (B:) | quinn (Q:) | commit | effect at c2 |
|---|---|---|---|---|---|
| D1 | bandwidth sampler: per-flight delivered/max(send_elapsed, ack_elapsed) against a send-time snapshot, interval guard ≥ max(m̂, 1 ms), app-limited raise-only | B:305–396 (`on_sent`, `on_ack`; guard :376, raise-only :390) | Q bw_estimation.rs:21–68 (adjacent events, min(send, ack), raise-only, skipped when app-limited) | 51bc04bd | b̂ ≈ L (13.1–13.3) against quinn's 5–15× over-read: **this is what makes W bind at all** |
| D2 | min RTT: own ack clock a_e once per event, r_e = a_e − max s_k; v1 10 s windowed min | B:589–612 (event clock), B:1029–1046 | Q mod.rs:410–412 (lifetime `rtt.min()`, re-read on expiry) | c407bd99 | the collapse fix. m̂ still falls to the sparse-traffic floor (§2.2) |
| D3 | ProbeRtt entry on min-filter expiry (10 s since m̂ was refreshed) | B:1029–1032, :789 | Q mod.rs:212–218, :227–235 (10 s since last ProbeRtt start, not app-limited, `exiting_quiescence`) | c407bd99 | timing only |
| D4 | ProbeRtt length: one clean round (P_d..E), then m̂ := m̃ and the stamp restarts | B:782–845 (:831 `min_rtt = m`) | Q mod.rs:237–257 (200 ms after drain plus a round start; m̂ untouched) | 0dbb8267 | duty 0.34–0.66 % against quinn's ≥ 2 %. **m̃ sets the next epoch's m̂** (§2.2) |
| D5 | m̂ frozen during ProbeRtt (m̃ kept separately) | B:1042 | Q: m̂ updates throughout (mod.rs:410) | 0dbb8267 | — |
| D6 | Startup grows only while W < T(2.885) + excess | B:910–921 (:917) | Q mod.rs:326 (`cwnd_gain < target_window as f32`: always true, §47) | c407bd99 | quinn's Startup is unbounded, the second reason its W is huge |
| D7 | Drain window T(1) (gain 1.0) | B:767, :904 | Q mod.rs:205 (high_cwnd_gain 2.885; Drain uses the full-bw branch) | c407bd99 | Drain exit reachable under a backlog |
| D8 | recovery window floored at T(1) | B:975 | Q mod.rs:338–368 (no floor) | 61172f9f | holds W ≥ 1 BDP under 2.5 % GE loss |
| D9 | full-bw check reads the per-packet app-limited stamp too | B:1084–1085 | Q mod.rs:450–452 (ack-time bit) | d3697f66 | not in the 68 rows |
| D10 | per-packet app-limited marking at send (bubble until delivered passes C.delivered + inflight) | B:305–325, :401–407, :1048–1050 | Q: none (ack-time bit only) | d3697f66 | not in the 68 rows; starved epochs are backlogged, so ≈ 0 |
| D11 | send records in a fixed 8 192-slot ring (oldest evicted) | B:181–268 | Q: none (adjacent events) | 74651de2 | ≤ 2 300 in flight at c2: never evicts |
| D12 | ack-aggregation epoch, gain cycle and ProbeRtt on the event clock a_e (quinn: the poll stamp `now`) | B:1055–1060, :1079, :1092 | Q mod.rs:423–428, :447, :456 | c407bd99 | same formulas |
| D13 | gain-cycle advance reads m̂ (the filter) | B:720–761 | Q mod.rs:158–199 (lifetime min) | c407bd99 | the pacing gain is ignored by quinn's pacer anyway |
| D14 | RNG: rand 0.8 `std_rng` | B:578 | Q mod.rs:100 | 51bc04bd | cycle offset only |
| D15 | probe-rtt rounds configurable (`RWM_BBR_PROBERTT_ROUNDS`, default 1) | B:1232–1270 | — | 94d94b1d / 0dbb8267 | default 1 |
| D16 | min-filter refresh comparison `r_e <= m̂` (ties refresh the stamp, so equal samples keep the filter young) | B:1042 | Q mod.rs:410 `self.min_rtt > rtt.min()` (strict). Linux v4.9 tcp_bbr.c:707 and draft-cardwell-00 BBRUpdateRTprop use `<=`; Linux master :959 uses `<` (relayed by the coordinator, unchecked here) | c407bd99 | with jitter, ties are rare at µs resolution: no effect expected at c2 |
| D17 (shared, no gauge) | ack-height term A = 10-round max of excess acked, gain 1, no cap; provenance "the port's" | B:1294–1345, :909 | Q mod.rs:544–583, :315 | 51bc04bd (verbatim) | the only slack covering R_ld − 2·m̂. Starved epochs: A ≈ 46–52 kB (28–30 % of W). Good epochs: 55–150 kB (coordinator relay: 12–25 % median, 40–48 % p95). With no gauge, a lucky large A masks the defect and a small one exposes it. §6's fix should add an A gauge (A/W per tick) |
| same | ProbeBw W = min(T(2) + A, W + acked); pacing-rate law; gains; recovery state machine; `window()` | B:899–927, :874–897, :689–718, :1124–1131 | Q mod.rs:308–336, :283–306, :127–156, :484–491 | — | — |

The coordinator's simulator item 4 (revert one difference at a time, plus the minimal
variant "quinn's BBR with only D2") is in §7, from the `bbrrs-std` worker.

## 5. Coordinator item 5: priced by arithmetic before any run

- **(a) Store full → app-limited.**
  - R4 share of `[HOFF]` windows with `app_limited` > 0.01: 0.00–0.09. BASE: 0.14–0.17.
  - The pre-fix sampler admits app-limited samples raise-only, so they cannot lower b̂.
  - The only route is the Startup exit, which skips app-limited rounds: RK2 r3, ≤ 0.4 s.
  - Predicted share of the shortfall: ≈ 0 for b̂, ≤ 0.1 % goodput on one row in six.
  - The b̂ dips that do occur (min 11.1–12.6 MB/s against median 13.16) sit inside the
    window-limited epochs and follow from them.
- **(b) ProbeRtt.** Time share × (1 − its window as a fraction of L·R_ld) = 0.14–0.48 %
  before the netem queue's cover, 0.06–0.4 % after. Measured: 0.04–0.13 s of 53 s
  (0.08–0.25 %).
- **Window term (the culprit).** fill = W/(L·R_ld) with W = 2·b̂·m̂ + A.
  - m̂ = 4.9 ms, A ≈ 50 kB, b̂ ≈ 12.4 MB/s → W ≈ 172 kB. With L·R_ld ≈ 12.2 MB/s ×
    15.2 ms = 185 kB, fill ≈ 0.93, against 0.85–0.92 measured. The difference is b̂'s own
    decay, the loop map's A/(R̄₀ − 2m̂).
  - Over one 10 s epoch that is 0.7–1.5 s of idle, which matches.

## 6. The fix (formula-first; for the paper before any code)

~~**Sentence.** ProbeBw's window must hold~~ **After review (2026-12-01):** §6 does not stand as written (§6b). Original: the bottleneck rate over the loop time a
backlogged flow sees on an empty queue (R_ld), plus v1's one-BDP headroom and the
ack-aggregation term. A minimum taken from sparse packets (the handshake, Startup's first
rounds) is not that loop time.

**Formula: the tested form** (`fix_loaded_floor`, `bbrrs-std` @ 14e029d9). It is linear in
b̂ and in the time term. On a jitter-free path m_ld ≤ m̂ holds and the form reduces to v1's
2·b̂·m̂ + A exactly.

    W_ProbeBw = min( 2·b̂·max(m̂, m_ld) + A ,  W + acked )
    m_ld      = min r_e over the latest clean round at in-flight ≤ T(1) with the sender
                backlogged: the first full round after Drain, then each ProbeRtt round
                (the m̃ that 0dbb8267 already computes); 0 before the first such round

Everything else is unchanged in this variant:
- m̂ := m̃ still holds at ProbeRtt exit.
- Startup, Drain and ProbeRtt still read m̂.

**Untested alternative** (do not cite as verified):

    W = b̂·(m̂ + R_ld) + A,  with R_ld = max(m̂, m_ld)

This keeps m̂ as the floor and gives the loop its own term. Its "m̂ stays the v1 floor every
epoch" half is untested and has a negative precedent: `rev_probertt`, which holds m̂ at
the floor every epoch, was worse than default (§7).

**Provenance.**
- b̂: D1's sampler, measured (68 rows: 13.0–13.7 MB/s against L).
- m̂: v1 filter, cited (`tcp_bbr.c`).
- m_ld: measured, as the one-round minimum that 0dbb8267 already takes (68 rows: 6.98–11.68
  ms on 16 of 17 R4 readings; 5.10 once). Its first reading moves from "10 s after the
  handshake" to "the round after Drain", where in-flight ≤ T(1) holds by Drain's own exit
  test (D7).
- A: v1 `extra_acked`, cited.
- No new constant.

**Shape check.**
- Monotone in every input.
- Continuous: the max switches no code path. The time term equals m̂ wherever m_ld ≤ m̂.
- No δ/ρ or hint input (CLAUDE.md class A).
- A standing queue cannot feed m_ld: the clean round is measured with in-flight ≤ T(1), the
  queue drained by construction.

**What it cannot fix.** A one-round m̃ that itself reads the floor: RA2 r2 at 40.6 s, 1 of
17 readings, ≈ 0.83 s once. If that case matters, the robust variant takes the round's
median r_e instead of its minimum, stated as such in the paper. The clamp gets a
bind-fraction gauge (share of ProbeBw events with m_ld > m̂). Predicted at c2: about 1.0
in epoch 1 on low-m̂ rows; ≈ 0 on jitter-free c1s, where the law is v1.

**The min-RTT filter stays.**
- The ledger workers' reading, unreviewed and relayed by the coordinator: on 48 bbr48b rows
  m̂ reads 0.92–1.03× the measured path floor, against Copa 9–22× and quinn's lifetime
  minimum 0.78×.
- That agrees with §2.2. The epoch-1 m̂ (4.8–5.1 ms) is an honest floor of a jittered c2
  path (2·(5 − 3) ms + serialisation). The defect is that W uses the floor as the loop
  time.
- So the fix keeps the filter (D2) in every simulated candidate. The tested form only
  lower-bounds the window's time term by m_ld.
- Corollary, untested: the one-round m̃ that later epochs carry (7–11.7 ms at c2) reads above
  the jittered floor. Feeding it back into m̂ (0dbb8267, `min_rtt = m`) makes m̂ less honest
  at c2. The untested alternative above would separate the two.

**What it is not.** Copying quinn's law would restore its goodput by restoring its
bufferbloat: D1 and D6 removed, the netem queue full again, and §47's collapse back at c1s.

## 6b. After review (2026-12-01): deriving the window's slack

**Why §6 fails.** Its sentence asks the window to cover the loaded loop R_ld ≈ 15 ms, but
its expression reads m_ld, a one-round minimum (5.1–11.9 ms). §2.2 itself calls m_ld a
measuring accident. In filled epochs the RTT equals W/L, a standing queue, so a filled
epoch proves nothing about R_ld. The code also differs from §6's m_ld:
- it has no backlog test;
- in-flight ≤ T(1) is checked only at Drain exit;
- it includes pre-drain samples, and it runs once;
- model_min_rtt feeds every T(g) in ProbeBw and the recovery floor.

**The requirement** (Little's law at the bottleneck): a backlogged link stays busy iff the
window covers the bytes in the loop at the link rate, with the queue empty:

    W ≥ L·R_ld

R_ld is the time from a packet's send to the ACK that releases its successor, with no
standing queue. On a FIFO with order-kept per-direction jitter ±j it approaches 2·(d + j)
plus the ACK delay. The floor m̂ reads 2·(d − j) + ε.

**What v1 / draft-03 provide.** The sources were read in the review (`advrev-dl/`):
- W = 2·b̂·m̂ + A, where A is `extra_acked`: the windowed max over 5–10 rounds of ACKed
  bytes beyond b̂·(t − epoch start), clamped to ≤ cwnd and ≤ b̂·100 ms.
- So v1 keeps the link busy iff

      b̂·m̂ + A ≥ L·(R_ld − m̂),   i.e. 2·m̂ + A/b̂ ≥ R_ld  (b̂ ≈ L)

- In vivo A/b̂ ≈ 4.2 ms. The threshold is m̂ ≈ 5.4–5.55 ms, which matches every starved
  epoch on the rows. Linux and the draft have **no loaded-loop term**. Their only slack
  for a loop above 2·m̂ is A, sized "to keep sending during inter-ACK silences".

**Is A sized correctly here? (argument; the simulator tests it in round 2)**
- A measures ACK bunching: ACKed bytes above b̂·Δt within an epoch that restarts whenever
  the ACK rate falls to b̂. On an order-kept jittery FIFO with a backlog, the ACK stream is
  paced by the link. The extra delay is mostly a constant offset (head-of-line), not
  bunching. A sees only the bunch that follows a downward delay swing, about b̂·(swing).
- When the window is short, ACKs arrive at W/R < b̂, so epochs keep resetting. A then reads
  only residual bunching and cannot grow to cover the hole. That is the loop-map fixed
  point b̂ → A/(R̄₀ − 2·m̂).
- So A, as Linux defines it, is the right term for its own purpose and is not an estimator
  of R_ld − 2·m̂. Prediction: `a_linux` (two 5-round slots and clamps) leaves the hole,
  because the 100 ms clamp is far from binding (A ≈ 50 kB ≪ b̂·100 ms ≈ 1.25 MB).
- If the simulator shows `a_linux` or `rev_aclock` closing it, the sizing (not the
  definition) was the defect, and that variant is the fix with no new term.

**A slack read from the window's own evidence** (candidate `fill_evidence`; derived, being
simulated):

    W_ProbeBw = min( max( T(2) + A ,  b̂·R̂_u ) ,  W + acked )
    R̂_u = windowed max (MIN_RTT_WINDOW, restarting with m̂'s stamp) of the round duration
          over rounds that were not app-limited, window-limited
          (in-flight + MTU ≥ W at the round's end) and under-delivered
          (delivered < b̂ × round duration); 0 until such a round exists

**Provenance and shape.**
- A round that was window-limited and delivered less than b̂ while backlogged is the
  evidence that the bottleneck queue was empty, so its duration measures R_ld directly.
  That matches the extra_acked rationale: "slack the sender has evidence for".
- R̂_u: measured. Its window reuses v1's 10 s; no new constant.
- With no such round, W is v1 exactly: continuous and monotone, and the max switches no
  code path.
- No δ/ρ or hint input.
- **Known shape risk (stated before the run).** "delivered < b̂·duration" compares against a
  max filter. Noise rounds on a full link also read below b̂, so a queued round could enter
  R̂_u and feed W (queue → W → queue). The simulator's owd and W medians, and the
  b̂ ≤ 1.1·L witness, are the check. Removing the risk without a margin constant is open:
  the noise floor of b̂ is not yet a derived quantity. Until that is settled the candidate
  does not ship.
- **Gauge:** the bind fraction of b̂·R̂_u over T(2) + A.

## 7. Simulator (cc_sim, Docker): reproduction and one-difference reverts

Run on branch `bbrrs-std` @ 14e029d9 (from 0522c480; pushed to `github` only; every
addition `#[cfg(test)]`; default suite green: cc_sim 11 passed, bbr_rs 23 passed). Raw
lines: `scratchpad/dk/out-bbrgp1/log`.

Setup:
- The c2 jitter link: 100 Mbit/s, 5 ± 3 ms per direction, limit 1 000.
- Bulk source; 32 s; 8 seeds; goodput over [2 s, end].
- GE loss p 1.3 %, r 50 %, on or off.
- Payload fill tops out at 0.977 (1 279 payload / 1 309 wire bytes).

**Phase 1: it reproduces, with the same signature.**

| cc | loss | mean / min Mbit/s | per seed |
|---|---|---|---|
| bbr_rs | off | 96.95 / 93.13 | seed 2: 93.13; the other 7 seeds 97.37–97.53 |
| bbr_rs | on | 96.75 / 91.54 | seed 2: 91.54; the rest 97.46–97.52 |
| quinn | off | 97.41 / 96.73 | 96.73–97.6 |
| quinn | on | 97.37 / 96.65 | same shape |

Seed 2's starved epoch [2, 10 s]:
- m̂ = 5 050 µs, b̂ ≈ 11.5 MB/s, W ≈ 156 kB.
- Backlog 1.000. Fill 0.814 with loss off, 0.756 with loss on.
- Its later epochs: m̂ 7.8–12 ms, fill 0.976 (≈ the payload ceiling).

The recovery window is not the cause. It is bound 0.000 of the time with loss off, and
0.337 in the low epoch with loss on, where it adds to an existing deficit.

Quinn on seed 2 has the same min_rtt of 5 050 µs, but keeps W ≈ 304 kB, from the over-read
b̂, and fills 0.967.

**Phase 2: one difference reverted at a time** (mean / min over 8 seeds, loss off | on).
The collapse columns are the c1 stale-stamp scenario. "Hold" is
`bbr_rs_holds_the_pipe_after_a_loss_burst_under_stale_stamps`. R2b is the share of
samples at t ≥ 1 s with W < 0.5·BDP while backlogged.

| variant | goodput off | goodput on | min epoch fill | hold / R2b | reading |
|---|---|---|---|---|---|
| default (0522c480) | 96.95 / 93.13 | 96.75 / 91.54 | 0.814 / 0.756 | PASS / 0 | the defect |
| rev_sampler (D1) | 97.61 / 97.58 | 97.61 / 97.58 | 0.977 | PASS / 0 | closes the gap. At c1 its W is 199 MB median (un-controlled); at c2 W is 638 kB with b̂ 2× the link and owd 44 ms (§7a) |
| rev_minrtt (D2) | 94.33 / 80.72 | 94.79 / 76.01 | 0.767 / 0.742 | **FAIL / 0.637** | worse on both counts: the collapse returns. D2 must stay |
| rev_probertt (D3–D5) | 95.78 / 92.13 | 94.90 / 87.32 | 0.813 / 0.643 | PASS / 0 | worse: quinn's 200 ms ProbeRtt, plus m̂ kept at the v1 floor every epoch |
| rev_startup (D6) | 96.54 / 92.96 | 96.76 / 91.68 | 0.808 / 0.760 | PASS / 0 | no help |
| rev_drain (D7) | 97.41 / 96.79 | 97.49 / 97.47 | 0.956 / 0.973 | PASS / 0 | helps. At c1 W is 534 kB. Probably Drain at T(2.885) + A never exits under a backlog (§48 claim 5), so epoch 1 runs on a Startup-sized window; the reason is not verified |
| rev_recfloor (D8) | = default | = default | = | PASS / 0 | inert here |
| rev_al (D9/D10) | = default | = default | = | PASS / 0 | inert here, as priced in §5a |
| minimal: quinn + only D2 | 97.68 / 97.68 | 97.68 / 97.68 | 0.977 | PASS / 0 | standard goodput. At c1 W is 180 MB median, so "hold" passes only because the window never binds; at c2 W is 2.4 MB and owd 104 ms (§7a) |
| **fix_loaded_floor (§6)** | **97.50 / 97.46** | **97.49 / 97.45** | **0.975 / 0.974** | PASS / 0 | the deficit is gone: ≥ quinn's mean, min 0.7 % above quinn's min. At c1 W is 534 kB median (≈ 2.1 BDP: still a controller) |

Readings:
- **The culprit is the window law's time term at a jitter-floor m̂ (§2.2).** Reverting D2
  makes it worse and brings the collapse back, so D2 stays (as the coordinator asked).
- **Sim-quinn is not in-vivo BASE.** Sim-quinn at c2 runs W ≈ 300–600 kB (2–4 BDP),
  against in-vivo BASE's 1.2–2 MB, so sim parity is not in-vivo parity.
- **Single-revert variants that close the gap:** rev_sampler (D1) and rev_drain (D7). At c1
  rev_sampler is un-controlled (W 199 MB), so it is not a fix. rev_drain keeps a
  controlling window at c1 (534 kB) and at c2 (325 kB, owd 19 ms; §7a).
~~- **The smallest variant that keeps the collapse fixed, matches standard goodput and keeps
  a controlling window is `fix_loaded_floor`**~~ **After review (2026-12-01):** withdrawn; see §6b. (§7a). rev_drain comes close as a single
  revert.
- `minimal` (quinn + only D2) matches goodput, but un-controlled at c1.

### 7a. c2 window per variant (follow-up run, `bbrrs-std` @ 31fdb070)

Medians over 8 seeds × 4 epochs. owd is the client→server one-way delay: base 2–8 ms, and
more means a standing queue.

| variant | loss | W kB | sr ms | owd ms | min epoch fill (ceiling 0.977) |
|---|---|---|---|---|---|
| default | off / on | 300 / 302 | 23.7 / 23.2 | 17.1 / 16.5 | 0.814 / 0.756 |
| rev_sampler | off / on | 638 / 649 | 50.7 / 50.3 | 44.0 / 43.7 | 0.977 / 0.977 |
| rev_drain | off / on | 325 / 326 | 25.7 / 25.1 | 19.1 / 18.5 | 0.956 / 0.973 |
| minimal | off / on | 2 422 / 2 388 | 110.8 / 110.8 | 104.1 / 104.1 | 0.977 / 0.977 |
| fix_loaded_floor | off / on | 335 / 317 | 26.5 / 24.4 | 19.8 / 17.7 | 0.975 / 0.974 |

Seed 2, epoch 1 (m̂ = 5 050 µs in every variant), loss off:

| variant | b̂ | W | fill | owd |
|---|---|---|---|---|
| default | 11.47 MB/s | 156 kB | 0.814 | 8.3 ms |
| rev_sampler, minimal | 26.36 MB/s (2.1× link) | 304 kB | 0.977 | 17.4 ms |
| rev_drain | 13.23 | 235 kB | 0.977 | 11.9 ms |
| fix_loaded_floor | 13.04 | 339 kB | 0.977 | 20.1 ms |

Verdict:
- **rev_sampler and minimal reach goodput by over-reading b̂ 2×.** They build a standing
  queue (owd 44 and 104 ms) and are un-controlled at c1 (W 180–199 MB). Not fixes.
- **rev_drain** (a single revert) mostly closes the gap: min fill 0.956 with loss off. Its
  queue is small (owd 19 ms). Its mechanism is unverified (likely Drain at T(2.885) + A
  holding a large window through epoch 1). It reverts a §48 fix whose purpose was an
  exit reachable under a backlog, so it is not proposed.
- ~~**fix_loaded_floor is the smallest variant that keeps the collapse fixed**~~ **After review (2026-12-01):** does not stand. With 32 seeds the minimum with loss is 93.88 (seed 23, epoch [20.08, 30.08], m̂ = m_ld = 5.55 ms, fill 0.868), against quinn 96.65 and rev_drain 97.16. The c1 "collapse fixed" is inert, because no scenario makes the clamp act. Epoch 1 is over-filled on 84–94 % of runs (W 156 → 339 kB, owd 8.3 → 20.1 ms). Original: (c1 hold PASS,
  R2b 0, W 534 kB), **reaches the goodput ceiling on every seed** (min 0.975/0.974), **and
  keeps b̂ ≈ L.**
  - Cost: median owd +2.7 ms (17.1 → 19.8), and in the starved epoch 8 → 20 ms, which is
    what filling the link takes.

### 7b. After review: round 2 (`bbrrs-std` @ 05db774a; c2 jitter, 32 seeds at 20 and 100 Mbit/s, 8 at 1 Gbit/s; limit 1000)

100 Mbit/s, loss off / on:

| variant | mean | min (seed) | min epoch fill | medW | owd ms | A/b̂ ms |
|---|---|---|---|---|---|---|
| default | 97.30 / 97.15 | 93.13 (2) / 91.54 (2) | 0.814 / 0.756 | 302k / 317k | 17.3 / 17.7 | 3.32 / 3.24 |
| rev_drain | 97.48 / 97.48 | 96.79 / 97.16 | 0.956 / 0.968 | 325k | 19 | 3.3 |
| fix_loaded_floor | 97.50 / 97.38 | 97.46 / **93.88 (23)** | 0.975 / **0.868** | 329k / 322k | 19.4 / 18.2 | 3.3 |
| alt_sum | 97.50 / 97.38 | 97.48 / **93.88 (23)** | 0.974 / **0.868** | 312k / 319k | 18 | 3.3 |
| minimal | 97.68 | 97.65 | 0.977 | 2.4 MB | 104 | 1.5 (b̂ runaway, 6.4 M tail drops) |
| rev_sampler | 97.61 | 97.58 | 0.977 | 652k | 45 | 1.5 (b̂ inflated) |
| a_off (D17) | 92.27 / 90.64 | 41.6 / 7.44 | 0.04 / 0.03 | 270k | 14 | 0 |
| rev_aclock (D12) | = default, bit-identical (quinn's `now` = a_e at c2) | | | | | |
| a_linux | 97.27 / 97.12 | 92.94 / 91.32 | 0.806 / 0.747 | 304k | 17.5 | 3.15–3.22 |
| fill_evidence (literal) | = default (its window-limited test never fires: 0 of 43 886 rounds) | | | | | |
| fill_evidence_pk (in-flight + acked) | 97.43 / 97.44 | 97.40 / 97.40 | 0.973 / 0.969 | 1.27 MB / 1.01 MB | **94 / 72** | 3.7 (bind 1.0; R̂_u ratchets 53 → 106 ms) |

Readings:
- **A is load-bearing but not the missing term.**
  - Removing it is the worst variant at every rate.
  - Linux's extra_acked (two 5-round slots, clamps) and quinn's clock leave A/b̂ within
    0.1 ms (3.2–3.3 ms).
  - In the hole epoch: 2·m̂ + A/b̂ ≈ 13.8 ms against a loop of about 14.6 ms.
  - §6b's argument holds: A is sized as Linux sizes it, and the hole is outside its
    definition.
- **Default's holes are all in epoch 1** (before the first ProbeRtt): seeds 2 and 11 with
  loss off; 2, 11 and 26 with loss on (3 of 32).
  - In vivo the rate is higher (about 4 of 12 rows) and adds ProbeRtt-sourced floors.
  - At 20 Mbit/s there is no hole (A/b̂ ≈ 5.4–5.6 ms covers it).
  - 1 Gbit/s with limit 1000 is a different regime (limit ≈ BDP, tail drops); not pooled.
- **fix_loaded_floor and alt_sum** close epoch 1 but fail seed 23. ProbeRtt sets m_ld to a
  drained-round minimum of 5.55 ms, which confirms the review.
- **The fill-evidence slack** is either inert (literal) or ratchets a standing queue. This
  is exactly §6b's stated shape risk: noise rounds read as under-delivered. Rejected.
- **rev_drain** is the best single revert at 100 Mbit/s, but at 1 Gbit/s with loss its
  minimum falls to 777 Mbit/s (fill 0.419). It undoes §48's Drain-exit fix. Not
  recommended.
- **Collapse readouts do not discriminate:** every variant holds at c1, quinn included in
  this simulator. The new c2 stale+burst scenario (test a) also does not discriminate:
  default holds too. A planted m̂ shows `fill_evidence` binding, but that bind is
  unverified.

**Recommendation: no variant ships.** No candidate is green on both seed 2 and seed 23
without a standing queue (fill_evidence_pk) or an over-read b̂ (minimal, rev_sampler).

The slack the window needs is b̂·(R_ld − 2·m̂)⁺, with b̂ ≈ L. Neither m̂, nor m̃, nor A
estimates R_ld, and every round-duration estimator tried so far admits queued rounds. A
queue-immune R_ld estimator without a margin constant is the open design question. It
needs the paper derivation first, so it is a node for the owner, not a worker
implementation.

**Red test, kept:** the planted-floor test (default fill/f 0.803) plus the per-epoch test
on seed 2 with loss (default red, 0.756) and on seed 23 with loss (red on
fix_loaded_floor and alt_sum, 0.868). Any candidate must turn all three green with median
owd ≤ default + 3 ms.

## 8. Red test

`bbr_rs_c2_window_fills_the_link_with_a_jitter_floor_m_hat` in `cc_sim.rs` on `bbrrs-std`
@ 14e029d9 (`#[ignore]`, red by design; its `_fix_loaded_floor` twin is green).

Scenario:
- c2 jitter link, bulk, 12 s.
- Plant m̂ = 4.9 ms (`plant_min_rtt`) at the first ProbeBw sample after 1 s.
- Assert over [plant + 1 s, plant + 9 s]:
  - witness: median m̂ ≤ 5.0 ms (read 4 900 µs);
  - witness: backlog ≥ 95 % of samples (read 1.000);
  - law: delivered payload ≥ 0.98 · f · L · span, with f = 1279/1308 = 0.9778.

Results:
- **Today's code: RED.** `fill(payload)=0.7848 fill/f=0.8026`.
- **fix_loaded_floor: GREEN.** `fill(payload)=0.9768 fill/f=0.9997`.

Before landing it, rename the twin and drop `#[ignore]` on the red test once the fix
commit flips it.

## 9. Prediction for the registered BBR-alone guard (reg-handoff-gate §17.5; plan 41d on 69a binaries, R4 against B, 12/12 per cell, seeds 42 and 7), stated before it runs

69a's `bbr_rs` = round 2 + d3697f66, without the §6 fix. The mechanism does not depend on
the app-limited fix, because the starved epochs are backlogged.

The row size changes the numbers, and §17.5 says only "plan 41d exactly". At 600 MB a c2
row runs about 53 s (41d's v2 d80 column). At guard size it runs about 11.4 s
(`guard-clause-dry.md` §9–11), so the whole row is epoch 1.

- **600 MB rows (≈ 53 s): c2 goodput R4/B median 0.989** (plausible medians 0.983–0.994).
  - R4 rows whose first-epoch m̂ (`qrt_us` at t = 0.5 s) is ≤ 5.5 ms: R4/B 0.975–0.985,
    about 20–35 % of rows (6 of 30 `bbr_rs` rows on 68/68v).
  - Other rows: 0.993–0.997.
  - B rows spread ≤ 0.1 %.
~~- **Guard-size rows (≈ 11 s).**~~ **After review (2026-12-01):** plan 41d runs c2 at 600 MB, so this branch does not apply. The n = 12 median could land anywhere in 0.979–0.996. Low-m̂ rows lose epoch 1's whole 8–15 %, so R4/B is
  0.85–0.92. Other rows read 0.985–0.995. Median 0.985–0.99, with a heavy lower tail.
- **Either size: every R4 row below the lowest B row on c2 goodput** (11–12 of 12).
  - The c2 goodput clause then sits at the permutation floor: clause p ≈ 1e-4 with
    N_PERM 10 000. §48b's round-1 guard read exactly that, 0.0001 on c2 goodput, family
    p 0.0020.
  - Gate p ≈ 0.002–0.003 → **FAIL** on that clause alone.
- **With the §6 fix** (not in 69a) the low-m̂ tail goes. ProbeRtt (0.08–0.25 %) and the
  §2.3 residual (0.2–0.5 %) stay: in vivo, ~~rows without a starved epoch still sit 0.3–0.4 %~~ **After review (2026-12-01):** the residual (~0.3–0.4 %) is a sender shortfall BASE has too; its 110–135 ms standing queue hides it. Original:
  under BASE (RK2 r1 89.96 against 90.26–90.33), against BASE's 0.08 % spread. So a 12/12
  rank clause can still separate after the fix. The fix repairs the tail, not parity with
  a bufferbloated BASE. Sim parity (§7) is no in-vivo parity proof: sim-quinn runs at
  W 300–600 kB, in-vivo BASE at 1.2–2 MB.
- **Witness that the mechanism is the one firing.** On the guard's c2 R4 rows,
  `epoch.py`/`wire.py` read link idle 0.2–1.7 s per row against B ≤ 0.1 s. Every epoch
  with fill < 0.95 has median m̂ ≤ 5.5 ms and median B ≥ 98.
- **c8 goodput:** not predicted to separate (0.994, ranges overlap).
- **c8 in-order delay** is a separate line (§10).

## 10. c8 in-order delay 1.45× — a separate line (`c8legs.py`)

The in-order means are seconds on both arms (BASE 3.9–5.1 s, R4 6.0–6.6 s), set by the
slow leg (20 Mbit, 20 ± 5 ms, GE 2 %/40 %).

| arm | leg 0 W / B_med | leg 1 W / B_med (p90) | leg-1 wire rtt | A_x leg 0 / leg 1 |
|---|---|---|---|---|
| BASE | 1.1–1.6 MB / 572–1 063 | 1.56–1.97 MB / 0–1 (59–151) | 204–262 ms | 171–204 / 229–276 ms |
| R4 | 271–328 k / 781–868 | 208–227 k (≈ 2.1–2.3 BDP₁) / 337–388 (1 000–1 193) | 82–88 ms | 106–116 / 258–280 ms |
| GATE | 263–343 k / 74–76 | 223–233 k / 16 (20–22) | 87–93 ms | 29–35 / 96–101 ms |

- R4 moves leg 1's queue out of netem (BASE: B₁ ≈ 0, a 1.6–2 MB window into a 0.5 s netem
  queue) into quinn's send queue (B₁ median about 340–390, p90 about 1 000–1 200
  datagrams, i.e. 0.5–0.6 s at 2.5 MB/s).
- Per-leg A_x stays about equal (leg 1 +5–15 %; leg 0 −40 %). So the 1.45× in the
  whole-stream mean comes from the slow leg's tail sojourn feeding reorder waits. The gate,
  which caps B₁ at about 16, removes it: 112–137 ms.
- Not diagnosed further here: it needs the reorder-wait readout per leg (own node).

## 11. Open / not done

- Owed before §6 is coded:
  - The paper derivation: formula-first, so the paper comes before code.
  - A ledger verdict on the one-round m̃ as the accidental loop time (§2.2).
  - The A/W gauge and the m_ld bind-fraction gauge.
  - `fix_loaded_floor`'s W and wire-RTT witness in the simulator.
  - The robust (median) variant, if the RA2 r2-type case matters.
- The simulator's reproduction is one seed in eight. In vivo it is about 1 row in 3–5.
- 68u's W-cell lead-ins (post-d3697f66 R4 rows) were not read for epoch fill: the lead-in
  is about 7 s and mixed with the frame phase, and my fill normalisation is wrong there.
  68v's post-fix rows are gate arms only (B held at about 70). There, the first epochs with
  m̂ 5.0–5.9 ms fill 0.967–0.983, with link idle 0.17–0.52 s against BASE-of-68's 0.03 s
  (cross-session).

## 12. Post hoc: plan 69a c1s rows (`r69a/run-copy/g1`; `c1s69.py`, `c1sdef.py`)

Cell: c1s-400, 1 Gbit/s, 1 ms each way, GE 0.05 %, 400 MB rows of 3.7–4.4 s, 12 + 12 rows.
CAND (bbr_rs + gate) reads goodput +7.5 % over BASE (main, quinn's BBR): 841.7 against
782.8 Mbit/s. The scorer labels it TREND-BETTER.

- **The gain is bbr_rs's, not the gate's.**
  - `hand_bind` median is 0.000 on all 12 CAND c1s rows, so the gate never closes at c1s.
  - CAND windows: W 677–886 kB median, about 2.7–3.5 BDP of 250 kB; b̂ ≈ L, m̂ honest.
  - BASE windows: W 424 kB–18.7 MB median, row minima 251–1 022 kB. Quinn's model drifts
    (§47: a one-way bw ratchet, lifetime min).
- **Where the gain sits** (send deficit, t ≥ 0.5 s; row medians):

  | deficit type | BASE | CAND |
  |---|---|---|
  | with quinn backlogged (B ≥ 98: window or pacer bound) | 0.198 s | 0.153 s |
  | source or store bound (B < 98) | 0.135 s | 0.044 s |

  - Link idle: BASE 0.30–0.90 s, CAND 0.17–0.71 s.
  - Read: quinn's larger and erratic window pushes more of the 2 048-slot store into
    flight, so the engine stalls more often with nothing handed to quinn. bbr_rs's tighter
    window leaves the store room. This is inferred from B and sout; there is no direct
    store gauge.
- **Collapse readout at this size: UNREAD.**
  - BASE rows do print `qcwnd` on 69a, but R2b = 0.000 on 12 of 12 BASE rows (W < 0.5·BDP
    with B ≥ 98, t ≥ 1 s), and share(W < BDP) = 0.000.
  - The rows end at about 4 s, before quinn's first 10 s ProbeRtt, where §47's fingerprint
    and collapse show.
  - So B reads no collapse at guard size, and under §17.5 **the BBR-alone guard needs §48's
    5 GB c1s stage** for its collapse witness.

## 13. Registered jitter sweep (registration 14d8f42d, sweep e98a8ac2; branch `bbrrs-std3` on github; raw `scratchpad/sweep.txt`)

Verdict under the registration's rule: **SUPPORTED.**
- In all 4 (d, rate) rows bbr_rs first idles exactly at the registered j, with loss off
  and on: 5 ms/100M at j = 3; 5 ms/20M at j = 4; 20 ms/100M at j = 12; 20 ms/20M at
  j = 12.
- The borderline 20 ms/100M j = 8 cell reads 0.982 and does not idle.
- No j = 0 cell idles; the lowest reads 0.9895.

| d / rate | j: min fill/f (loss off) | first idle, off / on |
|---|---|---|
| 5 ms / 100M | 0 → 0.999, 2 → 0.998, **3 → 0.833**, 4 → 0.366 | 3 / 3 |
| 5 ms / 20M | 3 → 0.993, **4 → 0.901** | 4 / 4 |
| 20 ms / 100M | 8 → 0.982, **12 → 0.382**, 16 → 0.111 | 12 / 12 |
| 20 ms / 20M | 8 → 0.977, **12 → 0.860**, 16 → 0.460 | 12 / 12 |

Other registered predictions:
- **Loss on lowers the minimum** in 7 of 7 cells where both settings idle (held).
- **Depth** at 5 ms, j 3 ms, 100M: predicted 0.91, measured 0.83 (b̂ decay, as noted).
- **"Quinn idles nowhere": FAILED.** Quinn reads < 0.95 in 7 cells, all at 100M with
  j/d ≥ 0.6. Every one of those minima sits in the 2 s tail epoch [30, 32], since quinn
  has no gauge and its epochs are fixed spans. Its goodput stays within about
  1 Mbit/s, and its owd is up to about 217 ms. It is not part of the refutation rule.
- **Assumption failed: a = A/b̂ is not constant.** At d = 20 ms it grows with j: 0.26 →
  8.9 ms at 100M, 1.1 → 16.7 ms at 20M. A partly tracks the delay swing. The post hoc j*
  (8.3–9.8 ms) still falls inside the 8–12 grid step.

What it shows:
- **The hole is a jitter-to-delay ratio effect.** Every row idles at j/d ≥ 0.6 and none at
  j/d ≤ 0.4.
- **Where the real paths sit:**
  - c2 (j/d 0.6) is just past the onset;
  - c8's slow leg (20 ms ± 5 ms, j/d 0.25) and c1s (no jitter) sit below it.
- Most idling minima are in epoch 1 [2, 10) s, often seed 2, consistent with the
  handshake-floor m̂.

## 14. Textbook control and oracle window (registration ca55c3de; code d100abf0 on github `bbrrs-std4`; `score.out`, `full.log`)

`bbrrs-std` was fast-forwarded to e98a8ac2 (github). Same-binary default reproduces the
sweep exactly.

**Run 1, textbook BBR** (v1 window 2·b̂·m̂ + Linux extra_acked; honest D1 sampler; strict-<
10 s filter; 4-packet ProbeRtt for max(200 ms, 1 round)): **idles the same way. SUPPORTED.**

| result | value |
|---|---|
| first idling j | identical to default in 7 of 8 row/loss pairs; d20/20M loss on idles one step earlier (j = 8, 0.9494) |
| starved-epoch share | 2.1–10.5× default's (≥ 3× in 9 of 10 cells) |
| mean goodput in d = 5 idling cells | −2.2 % to −16.1 % |
| goodput in non-idling cells | about −1.7 % (4-packet ProbeRtt) |

The hole is v1's own law (2·m̂ + a ≥ R_ld) once b̂ is honest. It is not a defect of the
port. Linux-exact gaps (listed in the worker's report): recovery is bbr_rs's, and there is
no quantization budget, `is_ack_delayed` or long-term bw detector.

**Run 2, oracle constant window W = k·L·R_ref** (R_ref = 2·(d + j), declared, not fitted):
**FEASIBLE in all 20 cells.**
- min fill/f ≥ 0.98 first at k = 1.0 (loss off, most cells) or 1.1 (all loss-on cells and
  5/2–3/20M off).
- At that k the median owd is about half of default's: 7.6–11.8 ms against 16.7–20.2 ms at
  d = 5; 28.9–39.6 ms against 58–70 ms at d = 20.
- k = 0.8 never fills (best 0.834).
- All registered predictions held.

**Reading.**
- The three red tests are jointly satisfiable. The gap is an estimator problem, not a
  priced trade.
- **Target for any candidate: W ≈ 1.1·L·2·(d + j).** That is, the link rate times the
  path's loaded loop bound (its maximum one-way delay, both ways), plus 10 %.
- The target sits *below* default's typical window (≈ 1.5·L·R_ref) and must never drop below
  ≈ 1.0·L·R_ref.
  - Default is too large on average (standing queue) and too small in floor-m̂ epochs.
  - Both come from building W out of m̂, a minimum, when the needed quantity is a loop
    upper bound.
- No candidate is proposed here.
