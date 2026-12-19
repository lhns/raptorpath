# bbrrs-vs-reference: do our BBR's problems come from our additions or from the environment? (2026-12-03)

Question: the open problems of `bbr_rs` are
- c2 goodput about −1.2 % against stock quinn, from link idle where m̂ reads the jitter floor
  (`cc-defect-bbrrs-c2-goodput`);
- c8 in-order delay 1.35–1.45× (hole wait under a full store, `cc-defect-bbrrs-c8-delay`);
- b̂ over-read +2–12 % under jitter, +23–29 % on the c8 simulator's 1 ms grid
  (`cc-defect-bbrrs-bhat-overread`, `quinn-bhat.md` §3.4);
- an ack-height term of 12–25 % of the window with no gauge (`cc-fix-bbrrs-ack-height`);
- start-up held when the sender is store-limited (`reg-gate-static-screen.md` §2.6, §12).

Are these ours (the mechanisms `bbr_rs` adds or changes), or do they come from the environment (jitter, quinn's
pacer and callbacks, an app-limited source, the engine's store)? Method: list every departure from reference BBR
v1 (§1), register per-arm predictions and a decision rule (§2), then run the arms in `cc_sim` (§3).

Sources. `bbr_rs.rs` and `cc_sim.rs` are read at main `37ab77fc` (`B:` = `raptorpath/src/transport/bbr_rs.rs`).
Reference v1 is Linux v6.6 `net/ipv4/tcp_bbr.c` (`L:`) with its rate sampler `net/ipv4/tcp_rate.c` (`LR:`), and
draft-cardwell-iccrg-bbr-congestion-control-00 (`draft §`). quinn is quinn-proto 0.11.14 (`Q:` = `src/`).

## 1. Departures of `bbr_rs` from reference BBR v1

Origin: **ours** (`bbr_rs` changed or added it), **quinn** (inherited from quinn's BBR, which `bbr_rs` ports),
**env** (forced by how quinn drives a controller, not a choice in the controller). "Reason" quotes the stated reason
in the code or docs, or says "none found".

### 1.1 Bandwidth sampler (b̂)

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| V1 | One rate sample **per acked packet**: quinn calls `on_ack` once per packet, and each call runs the per-flight sample into the max filter (B:867–889, B:342–412) | **One sample per ACK**, from the most recently sent packet the ACK delivers (LR:91–105 selects it, LR:140–190 forms it once per ACK; draft §4.1.1.5) | ours (the sampler); the per-packet callback is env | none found. The header (B:34–37) describes only the send-`Instant` key. A max filter fed several samples per ACK takes the largest of more noisy ratios |
| V2 | Interval guard: samples spanning less than **max(m̂, 1 ms)** are dropped; m̂ is BBR's own 10 s min (B:386–395, B:889, B:269–271) | Samples spanning less than **`tcp_min_rtt`**, the socket's long-window min RTT (minmax over `tcp_min_rtt_wlen`, 300 s by default), are dropped; no 1 ms floor (LR:166–180) | ours | "an interval below one propagation RTT cannot estimate the bottleneck — it is the ack-aggregation artefact itself" (B:30–33); the 1 ms floor is the engine sampler's (B:269–270). Our m̂ is younger and can be larger than `tcp_min_rtt`, so the guard is at least as strict as Linux's |
| V3 | Send snapshots keyed by send `Instant`; a same-instant batch (GSO) shares the first packet's record; a lost or pruned key falls back to the nearest earlier record (B:187–200, B:216–234, B:357–363) | One snapshot per skb (LR:61–69) | ours, forced by env (`Controller::on_ack` passes the send `Instant`, not the packet number) | B:191–194; "older … send state, making the sample span LONGER, never shorter: safe for a max filter" (B:357–360) |
| V4 | App-limited: a bubble opens at the end of an ACK event in which quinn reports app-limited, until `delivered` passes `delivered + in_flight` (B:417–422, B:1835–1837); packets sent inside it are stamped (B:328–335); quinn's ack-time bit also marks the sample (B:369–375) | `tcp_rate_check_app_limited` at send time (empty write queue, not cwnd-limited, LR:194–209), stamped per skb (LR:69, LR:97) | ours (the stamp); env (quinn's bit is `buf.is_empty() && !congestion_blocked`, Q:connection/mod.rs:940) | "per-packet, as BBR specifies; quinn's ack-time bit still counts" (B:369–370) |
| V5 | App-limited samples admitted only if `rate > b̂` (B:406) | admitted if `bw >= b̂` (L:797; draft §4.1.1.5) | ours | none found (a tie rule; no effect expected) |
| V6 | Max filter over 10 packet-numbered rounds (B:75–159, rounds B:1857–1864) | `minmax_running_max` over `bbr_bw_rtts` = 10 rounds counted by delivered (L:133, L:768–773, L:799) | quinn | matches in substance |

### 1.2 Min-RTT model (m̂)

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| R1 | r_e = a_e − (latest send stamp acked in the event), a_e read once per ACK event on the controller's own clock (B:1804–1815, B:875–885) | the ACK's RTT sample on the ACK-processing clock (L:946–952) | ours, forced by env | quinn's `now` "is a per-poll stamp that can precede a datagram's arrival" (B:42–44). Equivalent in intent |
| R2 | Refresh when r_e **≤** m̂ (B:1820) | Linux v6.6 **<** (L:950); draft §4.1.2.3 **≤** | ours | matches the draft, not Linux (ledger K10 note) |
| R3 | m̂ is frozen in ProbeRtt; ProbeRtt's minimum m̃ is kept apart (B:1816–1823, B:1538–1539) | `min_rtt` updates in every mode (L:946–952) | ours | "m̂ stays the pre-expiry model the window is built on" (B:1816–1817; `w1-round2-probertt.md`) |
| R4 | On expiry m̂ is **not** replaced by the current sample. At ProbeRtt exit m̂ := m̃, the min over one clean round, and the stamp restarts (B:1559–1576) | On expiry m̂ := the current sample (unless ack-delayed), then lowered by every smaller sample through ProbeRtt; exit restarts the stamp only (L:949–952, L:916) | ours | header B:50–54; `w1-round2-probertt.md` |

### 1.3 ProbeRtt

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| P1 | Entered when the min filter expires (B:1805–1807, B:1513) | the same (L:956–960), plus `!idle_restart` | ours (quinn uses a 10 s timer since its last ProbeRtt) | matches v1 (header B:50) |
| P2 | Window f·b̂·m̂, f = 0.75 (B:1615–1620, B:2245–2247, B:1951–1952) | **4 packets** (L:175, L:548–549; draft §4.2.3.5 BBRMinPipeCwnd) | quinn | "quinn's 'moderate' multiplier" (B:2246) |
| P3 | Held for **one clean round** after the drain moment (B:1528–1558) | held **max(200 ms, one round)** after in-flight ≤ 4 packets (L:966–980; draft §4.3.5) | ours | ProbeRtt's duty cost (`w1-round2-probertt.md`; `bbrrs-c2-goodput.md` D4: 0.34–0.66 % against ≥ 2 %) |
| P4 | ProbeRtt's low-rate samples are not marked app-limited | the connection is app-limited for all of ProbeRtt (L:963–966; draft BBRHandleProbeRTT) | quinn | none found |
| P5 | No cwnd save/restore: `calculate_cwnd` returns early in ProbeRtt, so the cwnd field keeps its value (B:1653) | `bbr_save_cwnd` on entry, restore max(cwnd, prior_cwnd) on exit (L:320–329, L:917) | quinn | equivalent effect |

### 1.4 Start-up and Drain

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| St1 | Start-up grows while W < T(2.885) + **excess_acked** (the current event's), or less than the initial window has been acked (B:1665–1676) | grows while W < 2.885·b̂·m̂ + quantization budget; no aggregation term before the pipe is full (L:460, L:536–542) | ours (the comparison: quinn compares the gain with a byte count, Q:congestion/bbr/mod.rs:326, so its Start-up never stops growing); quinn (the `+ excess_acked`). The `acked_bytes < init_cwnd` clause is v1's own (`tp->delivered < TCP_INIT_CWND`, L:542); only its constant departs (St5: 200 packets against 10) | B:47–48, B:1666–1669; status §47–48 |
| St2 | On a round start that is not app-limited and shows less than 25 % growth, Start-up ends at once if in recovery, instead of after the third such round (`|| in_recovery`, B:1755–1757, called at B:1882–1886) | ends only on the bandwidth plateau (L:872–889; draft §4.3.2.2) | quinn | none found |
| St3 | The plateau check skips app-limited rounds; app-limited is quinn's ack-time bit **or** the acked packet's send stamp (B:1882–1886, B:1742–1744) | skips app-limited rate samples (L:878; draft §4.3.2.2) | matches v1; the input differs (V4) | — |
| St4 | The A filter is reset whenever b̂ grows in Start-up (B:1750) | no such reset | quinn | none found |
| St5 | Initial window 200 × 1 200 B (B:2243, B:2074); **10 × 1 200 B on branch `cc-iw10`** (owner decision 2026-12-19, pending its VM session) | 10 packets (`TCP_INIT_CWND`, L:542) | quinn | none found |
| Dr1 | Drain's window is **T(1)** and its exit test is in-flight ≤ T(1) (B:1449, B:1654–1656, B:1485, B:2232–2233) | Drain **keeps** the window gain 2.885 and drains by **pacing** at 1/2.885 (L:995–997; draft §4.3.3), exit in-flight ≤ T(1) (L:892–905) | ours, forced by env | quinn's pacer ignores the pacing gain, so "the only window form whose exit is reachable under a backlog" (B:1654–1655, B:2232; status §48) |

### 1.5 ProbeBw and the ack-height term

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| B1 | W ← min(T(2) + A, W + acked) (B:1657–1664) | min(W + acked, 2·b̂·m̂ + aggregation + quantization budget) (L:531–541) | quinn | matches the form |
| B2 | The gain cycle runs (B:1402–1443) but quinn's pacer paces the **window over srtt**; `pacing_rate` reaches only qlog (`quinn-bhat.md` §1). So the 1.25/0.75 phases never pace. quinn also holds the 0.75 phase until in-flight ≤ T(1) (`DRAIN_TO_TARGET`, B:1434–1440, B:2248) | paces at gain·b̂·0.99 (L:244–263, L:285–297); phase rules L:553–588 | env (the pacer); quinn (`DRAIN_TO_TARGET`) | none found; recorded as D13 in `bbrrs-c2-goodput.md` |
| B3 | Phase length reads m̂ (B:1406) | `min_rtt_us` (L:557–559) | — | matches |
| A1 | A = 10-round max of the epoch's excess bytes over b̂·t, gain 1, **no clamp**; epoch resets when the excess falls to 0 (B:2136–2175); added in ProbeBw (B:1660) | `extra_acked`: two 5-round slots (5–10 rounds), clamped to the cwnd (L:859) and to b̂·100 ms (L:461–466), epoch reset also at 2²⁰ packets (L:816–856). draft-00 has **no** aggregation term | quinn (verbatim) | "verbatim, so a measurement attributes the changed mechanisms only" (B:7–9). No gauge (`cc-fix-bbrrs-ack-height`) |
| A2 | A's epoch clock is a_e (B:1843–1845) | `delivered_mstamp` (L:838–839) | ours (quinn: per-poll `now`) | the event clock (B:42–44); equivalent to v1 |

### 1.6 Recovery

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| Rc1 | QUICHE-style recovery window: conservation for a round, then growth by the acked bytes; leaves recovery only after a round with no new loss past `end_recovery_at` (B:1371–1400, B:1685–1714) | one round of packet conservation, then slow start toward the target; restore `prior_cwnd` on exit; recovery is TCP's state (L:479–516) | quinn | none found |
| Rc2 | The recovery window is floored at T(1) (B:1737) | no floor | ours | "conservation may hold the window at the measured pipe, never clamp it below" (B:1715–1730); under GE loss a loss-free round almost never comes |
| Rc3 | No recovery clamp in Start-up (B:1953) | conservation applies in every mode | quinn | none found |

### 1.7 Absent, and other

| id | what | reference v1 | origin | note |
|---|---|---|---|---|
| Ab1 | no long-term (policer) bandwidth model | L:634–758 | quinn | — |
| Ab2 | no quantization budget | L:394–410 | quinn | adds about 3–5 packets to every v1 target |
| Ab3 | no idle restart | L:331–345, L:957 | quinn | — |
| Ab4 | no 1 % pacing margin | L:147, L:251 | quinn | inert under quinn's pacer (B2) |
| O1 | `RWM_BBR_PROBERTT_ROUNDS` (default 1) | — | ours | a diagnostic arm (B:2048–2051) |
| O2 | send-record ring bounded at 8 192 | — | ours | never evicts at c2 (D11) |
| O3 | OS-seeded gain-cycle RNG (B:845–846) | `get_random_u32_below` (L:621) | quinn | inert while the gain cycle is (B2) |

### 1.8 Reading

- **Ours, and on the window law's path:** R3/R4 (how m̂ is renewed), P3 (one-round ProbeRtt), St1's comparison,
  Dr1 (T(1) Drain, forced by the pacer), Rc2 (recovery floor). **Ours, in the sampler:** V1 (per-packet samples),
  V2 (m̂-based guard), V3, V4.
- **Inherited from quinn and still unlike v1:** P2 (0.75·BDP ProbeRtt window), A1 (unclamped ack height),
  St2 (exit on recovery), Rc1/Rc3 (recovery), St5, Ab1–Ab4.
- **Environment:** quinn's pacer ignores `pacing_rate` (B2). So `bbr_rs`, quinn's BBR and any textbook arm in this
  stack are window-only controllers; v1's rate pacing, which drains Start-up's queue and probes above b̂, never acts.
- The `cc_sim` arms of §2 map onto this list: the **reference** arm (quinn's BBR with only our sampler) reverts
  R1/R3/R4, P1/P3, St1, Dr1, Rc2, V4's stamp and A2 to quinn's forms and keeps V1–V3, P2, A1, St2, Rc1. The
  **textbook** arm (`Rev::only("textbook")`, `bbrrs-c2-goodput.md` §14) moves R2–R4, P2–P4 and A1 to Linux's forms
  and keeps V1–V3, St1, Dr1, Rc1/Rc2.

## 2. Registration (committed before any scored row is run)

### 2.1 Instrument

`cc_sim` (`raptorpath/src/transport/cc_sim.rs`): a real quinn-proto client/server pair over a netem-rule link on a
synthetic clock; single path, no engine, no store. New test `bbrref_arms` (`#[ignore]`, `cfg(test)` like the whole
module; `transport/mod.rs:11–12`), one `BR` line per run. It uses only switches that already exist in `bbr_rs.rs`;
no line of `bbr_rs.rs` changes, so the release binary is unchanged by construction.

Every run: 32 s; readouts over [2 s, 32 s]; client→server link only carries data; GE loss (p 1.3 %, r 50 %) on the
client→server link where a cell says so. Seeds 201–232 (C2, C2L) and 201–216 (other cells): fresh, never used by an
earlier `cc_sim` round (those used 1–64). Smoke: seed 999 only, reading witnesses only, before the grid.
**Reproducibility caveat:** the gain-cycle RNG is OS-seeded (B:845–846), so a seed does not pin a `bbr_rs` run. The
gain cycle is inert here (B2), and four earlier runs read identical numbers (`quinn-bhat.md` §3.3); not guaranteed.

### 2.2 Arms

| arm | build | what it is |
|---|---|---|
| **full** | `Cc::BbrRs`, `Rev::default()` | `bbr_rs` as shipped |
| **ref** | `Cc::BbrRs`, `Rev { minrtt, probertt, startup, drain, recfloor, al, aclock }` | quinn's stock BBR with **only** the per-flight sampler swapped in: the arm of `quinn_bbr_with_the_per_flight_sampler_reads_the_link_on_a_1ms_grid`. Its rows per §1.8 |
| **quinn** | `Cc::QuinnBbr` | stock quinn-proto 0.11.14 BBR |
| textbook (reported, not in the rule) | `Cc::BbrRs`, `Rev::only("textbook")` | the closest-to-Linux-v1 arm available (§1.8); `bbrrs-c2-goodput.md` §14 |
| allrev (wiring witness) | `Rev { sampler, + ref's switches }` | every switch reverted: should behave as **quinn** |

The **ref** arm is not Linux v1: it carries quinn's own departures (lifetime min RTT, a Start-up that never stops
growing, Drain at T(2.885) that a backlog cannot leave, 0.75·BDP ProbeRtt, unclamped A, and an m̂ that is never set
while every ACK is app-limited: quinn's `min_rtt` starts at 0 and is replaced only by a smaller `rtt.min()` or on
expiry, and expiry requires a non-app-limited ACK, Q:congestion/bbr/mod.rs:88, :212–217, :410; added after the
result, see §3.3). The textbook arm is the
v1 check beside it.

### 2.3 Cells (one path each; c8 is run leg by leg)

| cell | link | jitter j (± per direction) | loss | poll grid | source | n | role |
|---|---|---|---|---|---|---|---|
| C2 | 100 Mbit/s, d 5 ms | 3 ms | off | 50 µs | bulk | 32 | c2, and c8's leg 0 |
| C2L | same | 3 ms | GE on | 50 µs | bulk | 32 | c2 with loss |
| C2W | same | 4 ms | off | 50 µs | bulk | 16 | mechanism witness: `bbr_rs` idles here on most seeds (jitter sweep, §13 of `bbrrs-c2-goodput.md`) |
| C2J0 | same | 0 | off | 50 µs | bulk | 16 | control: no jitter, so no over-read expected |
| C2G1 | same | 3 ms | off | **1 ms** | bulk | 16 | the c8 simulator's grid (b̂ over-read +23–29 % there) |
| L1 | 20 Mbit/s, d 20 ms | 5 ms | off | 50 µs | bulk | 16 | c8's leg 1 |
| L1L | same | 5 ms | GE on | 50 µs | bulk | 16 | leg 1 with loss |
| AL90 | as C2 | 3 ms | off | 50 µs | 0.90 × the link's payload rate, 1 ms chunks, from t = 0 | 16 | app-limited (store-limited proxy) |
| AL50 | as C2 | 3 ms | off | 50 µs | 0.50 × | 16 | app-limited |

The **allrev** witness runs on C2 only, seeds 201–204. Limit 1 000 packets on every link.

**c8's delay defect is out of this simulator's reach.** `cc_sim` has one path and no engine store, so it has no
hole wait. For c8 it gives only each leg's controller readouts (W, queue, b̂, m̂), the inputs the store law
(`c8-delay-law` §4.2: excess = in-flight difference over the hole rate) takes from the controller.

### 2.4 Readouts (per run, `BR` line; every definition fixed here)

- **idle** = 1 − wire bytes delivered / (link rate × 30 s): the link-idle fraction. **gpl** = payload goodput /
  (link rate × f), f = payload / wire bytes of a full datagram (read per run, about 0.977).
- **Epoch fill**: payload delivered / (link rate × f × span), per epoch between ProbeRtt episodes (bbr_rs arms;
  stock quinn: fixed 10 s spans, since it has no gauge). Epochs start at 2 s and are ≥ 0.5 s. A run **idles** if
  some epoch's fill < 0.95 (the rule of `bbrrs-c2-goodput.md` §13–14).
- **b̂/link** = b̂ / the **wire** rate. b̂ counts QUIC packet bytes, which is what the link serialises. (Round 4's
  `bl` divided by the payload rate, rate × f, which reads 1/f ≈ 1.023 on an honest estimate: about 2.3 points of
  the "+2–12 %" are that unit.) Per run: the median over 1 ms reads at t ≥ 2 s outside Start-up (all reads when the
  run never leaves Start-up); stock quinn reads its Debug every 10 ms.
- **m̂**: median and p10 over t ≥ 2 s; against the path floor 2(d − j) (4 ms at C2, 10 ms at C2J0, 30 ms at L1).
- **Start-up**: `su` = share of reads at t ≥ 2 s in Start-up; `sux` = first read in Drain or ProbeBw (−1: never).
  A run **holds Start-up** if su ≥ 0.9 and sux < 0 or sux ≥ 30 s. Witness (full): `qal` sends stamped > 0 and bubbles
  opened > 0 (the app-limited path executed).
- **Ack-height share** (the gauge `cc-fix-bbrrs-ack-height` asks for): over ProbeBw reads at t ≥ 2 s,
  `ash` = A / the controller's unclamped window (≈ T(2) + A), median and p95; `asw` = A / the applied window; `aob`
  = A / b̂ in ms. A = quinn's `max_ack_height` (full, ref, quinn) or Linux's `extra_acked` term (textbook).
- **W** (applied window, median, t ≥ 2 s) as **W/BDP** with BDP = rate × 2d; **owd** = client→server one-way delay
  of full-size datagrams, median and p90.

Cell statistics: per arm, the count of idling runs, the median over runs of idle, bl, mh, ash, W/BDP and owd, and
the count of runs holding Start-up.

### 2.5 Predictions (per arm; written before any row)

Mechanism behind them: **ref**'s m̂ is quinn's lifetime minimum, the jitter floor (about 4.1–4.6 ms at C2); its
Start-up exits on the plateau, then Drain at T(2.885) + A never exits under a backlog until quinn's 10 s ProbeRtt,
after which ProbeBw runs T(2) + A on the floor m̂: 2·m̂ + A/b̂ ≈ 8.5 + 3.3 ≈ 12 ms against a loaded loop of about
14.6 ms (`bbrrs-c2-goodput.md` §7b), so its later epochs idle. **quinn** at a 50 µs grid reads b̂ = s/50 µs ≈ 2.1 ×
link (`quinn-bhat.md` §3.1) and fills by over-reading.

| readout | cell | full | ref | quinn | textbook |
|---|---|---|---|---|---|
| idling runs | C2 + C2L (of 64) | 1–8 | ≥ 32 | 0–6 (only through its fixed 30–32 s span, which holds a ProbeRtt) | ≥ full's |
| idling runs | C2W (of 16) | ≥ 8 | ≥ 12 | ≤ 4 | ≥ 8 |
| idle (median) | C2 | 0.005–0.02 | 0.03–0.20 | 0.000–0.01 | 0.01–0.05 |
| gpl (median) | C2 | 0.975–0.995 | 0.80–0.97 | 0.985–1.0 | 0.95–0.99 |
| b̂/link (median) | C2 | 1.00–1.10 | 1.03–1.25, and ≥ full's − 0.01 | 2.05–2.20 (s_max/50 µs) | 0.98–1.10 |
| b̂/link | C2J0 | 0.97–1.02 | 0.97–1.03 | 2.05–2.20 | 0.97–1.02 |
| b̂/link | C2G1 (1 ms) | 1.05–1.35 | 0.90–1.20 | 0.100–0.110 (s/1 ms) | 1.0–1.3 |
| b̂/link | L1 | 0.98–1.08 | 0.98–1.15 | ≥ 9 (s/50 µs over 2.5 MB/s) | 0.98–1.08 |
| m̂ ms (median) | C2 | 5.5–10 | 4.0–4.7 | 4.0–4.7 | 4.3–8 |
| m̂ ms | C2J0 | 10.0–10.8 | 10.0–10.8 | 10.0–10.8 | 10.0–10.8 |
| m̂ ms | L1 | 31–42 | 30–31.5 | 30–31.5 | 30–38 |
| holds Start-up | AL50 (of 16) | 16 | 16 | 16 | 16 |
| holds Start-up | AL90 (of 16) | 4–16 (a jitter peak can make a round cwnd-limited, and 3 such rounds without b̂ growth exit) | 16 (its Start-up window never stops growing, so it is never cwnd-limited) | 16 | 4–16 |
| W/BDP (median) | AL50 | 1.0–3.0 | ≥ 10 by the end (unbounded growth); median ≥ 4 | ≥ 4 | 1.0–3.0 |
| ash median (p95) | C2 | 0.12–0.25 (≤ 0.45) | 0.20–0.40 | ≤ 0.05 (b̂ 2× resets every epoch) | 0.10–0.30 |
| ash median | L1 | 0.03–0.15 | 0.03–0.20 | ≤ 0.05 | 0.03–0.15 |
| ash median | C2G1 | 0.10–0.30 | 0.15–0.40 | ≥ 0.9 (b̂ 0.1× never resets; `quinn-bhat.md` §3.2) | 0.10–0.30 |
| W/BDP (median) | C2 | 2.0–2.8 | 1.1–1.8 | 2.0–5.0 | 1.5–2.6 |
| owd ms (median) | C2 | 12–20 | 6–12 | 12–45 | 8–18 |
| W/BDP | L1 | 1.4–2.5 | 1.2–2.0 | ≥ 4 | 1.2–2.4 |
| owd ms | L1 | 22–40 | 20–35 | ≥ 100 | 20–40 |

Wiring witness (C2, seeds 201–204): **allrev** reads b̂ within 5 % of **quinn**'s on the same seed (both ≈ 2.1 ×
link) and gpl within 1 %. If it fails, the **ref** arm differs from stock quinn in more than the sampler, and the
decisions below are reported with that flag.

### 2.6 Decision rule (per symptom first, then the route)

Every symptom gets its own verdict; a split between symptoms routes per symptom.

**S1, c2 idle.** Cells C2 + C2L; k_X = arm X's idling runs.
- Witness: k_full ≥ 1. If k_full = 0 there, decide on C2W instead (k_full ≥ 4 required); if full idles on neither,
  **NOT DECIDED** (never "ref lacks it").
- **ENVIRONMENT** (the v1-form window in quinn's window-only stack on a jittery path; not our addition) if k_ref ≥
  k_full. *(Wording amended after the result, review of `ab1a9f95`: it read "the v1 window law"; the rule is
  unchanged.)*
- **OURS** if k_ref = 0 while k_full ≥ 2, **and** ref's window is controlled (median W/BDP ≤ 3 and median owd ≤
  full's + 5 ms).
- **BLOAT** if k_ref = 0 only with an uncontrolled window (either bound broken): ref avoids the idle by queueing;
  not a route back to it.
- Otherwise (0 < k_ref < k_full) **PARTLY OURS**: report both counts.

**S2, Start-up held when app-limited.** Cells AL90 and AL50, per cell; h_X = runs holding Start-up (of 16).
- Witness: full's `qal` shows stamped sends and opened bubbles on every full row.
- **ENVIRONMENT** (v1 skips app-limited rounds by design, L:878 and draft §4.3.2.2) if h_ref ≥ 12 in every cell
  where h_full ≥ 12.
- **OURS** if h_full ≥ 12 and h_ref ≤ 4 in some cell.
- A cell where h_full < 12 shows no hold on full and is left out (reported); if no cell is left, **NOT SHOWN**.
- Otherwise **SPLIT**, reported per cell.

**S3, b̂ over-read.** o_X = median over runs of (b̂/link − 1) at C2; o_X⁰ the same at C2J0.
- Witness: o_full > 0.02 and o_full⁰ ≤ 0.02 (an over-read that jitter causes). Else **NOT SHOWN**.
- **Window-law additions cleared** if o_ref ≥ o_full − 0.01: the over-read is the sampler meeting jitter. The
  sampler is in both arms, so this rule cannot split "our sampler" (V1, V2) from "environment"; it only clears the
  window-law additions. The guard's RTT source is the one sampler departure the arms do vary: ref's guard reads the
  lifetime minimum, which is Linux's choice (V2).
- **OURS (window-law path)** if o_ref < o_full − 0.02.
- Otherwise **UNRESOLVED**. C2G1 is read the same way and reported, not decided.

**S4, ack-height share.** A gauge, no verdict: `ash` per arm per cell, reported, with the predictions above.

**Route.** If S1, S2 and S3 all read ENVIRONMENT or cleared, the route is **inputs and store fixes** (what the
window estimates, the store law), not stripping `bbr_rs` back toward the reference. If S1, S2 and S3 all read OURS,
the route is **strip back toward the reference**. Any other combination routes per symptom.

**Predicted outcome:** S1 ENVIRONMENT (ref idles more than full), S2 ENVIRONMENT, S3 cleared; route: inputs and
store fixes.

### 2.7 Run plan

Smoke (seed 999, cells C2 and AL50, all arms, 8 s; witnesses only, no scored field read), then the grid in one
container (`BBRGP_THREADS=12`), then the default `cc_sim` and `bbr_rs` suites on the final state. Parse with
`bbrrs-vs-reference/score.py`, which applies §2.4–2.6 literally.

## 3. Result (scored once as registered; `bbrrs-vs-reference/score.out`)

**What ran.** Registration and harness at `0422dfd1` (pushed before any scored row). Smoke: seed 999, C2 and AL50,
8 s, all arms; witnesses only (`smoke.log`). Grid: one container (`rust:1-slim-bookworm`, 12 threads), 708 rows,
1 102 s wall, test `ok`; every row in `grid.log`. `score.py grid.log` → `score.out`. No row was voided or rerun.
Tags: **[sim]** measured in `cc_sim`, **[code]** read from code, **[inferred]** an interpretation not tested here.

**Release binary.** Only `cc_sim.rs` changed, a module compiled under `#[cfg(test)]` only
(`transport/mod.rs:11–12`); no line of `bbr_rs.rs` changed. The release binary is unchanged by construction
**[code]**. `binid.yml`'s path filter does not cover `cc_sim.rs`, so it does not run on this branch.
Default suites on the final state (Docker, release): `transport::cc_sim` 13 passed, 35 ignored; `transport::bbr_rs`
23 passed.

**Wiring witness: PASS [sim].** allrev (every switch reverted, the sampler included) reproduces stock quinn
exactly on all four seeds (b̂ 2.1088 × link and gpl identical to four digits). So `Rev` reverts what it says, and the
**ref** arm is stock quinn plus the per-flight sampler and nothing else.

### 3.1 Per-arm readouts (medians over runs) [sim]

| cell | arm | idling runs | idle | gpl | b̂/link | m̂ ms (floor) | ash (p95) | W/BDP | owd ms |
|---|---|---|---|---|---|---|---|---|---|
| C2 | full | 1/32 | 0.0018 | 0.9980 | 1.046 | 10.3 (4) | 0.141 (0.171) | 2.52 | 18.1 |
| C2 | ref | 6/32 | 0.0173 | 0.9825 | 1.056 | 7.2 | 0.190 (0.223) | 1.84 | 11.2 |
| C2 | quinn | 0/32 | 0.0017 | 0.9980 | 2.110 | 9.3 | 0.077 (0.088) | 4.24 | 35.4 |
| C2 | textbook | 6/32 | 0.0222 | 0.9776 | 1.057 | 7.4 | 0.176 (0.216) | 1.88 | 12.0 |
| C2L | full | 0/32 | 0.0019 | 0.9978 | 1.062 | 10.3 | 0.138 (0.164) | 2.53 | 17.6 |
| C2L | ref | 12/32 | 0.0178 | 0.9820 | 1.073 | 7.1 | 0.180 (0.209) | 1.87 | 11.3 |
| C2L | quinn | 0/32 | 0.0019 | 0.9978 | 2.112 | 9.5 | 0.073 | 4.32 | 35.1 |
| C2L | textbook | 17/32 | 0.0317 | 0.9681 | 1.069 | 7.4 | 0.173 | 1.90 | 11.5 |
| C2W | full | 3/16 | 0.0022 | 0.9976 | 1.052 | 10.1 (2) | 0.163 (0.204) | 2.52 | 17.4 |
| C2W | ref | 13/16 | 0.1844 | 0.8156 | 0.941 | 5.6 | 0.268 (0.330) | 1.44 | 9.5 |
| C2W | quinn | 1/16 | 0.0034 | 0.9964 | 2.109 | 9.4 | 0.086 | 4.34 | 35.6 |
| C2W | textbook | 14/16 | 0.1142 | 0.8857 | 1.046 | 6.7 | 0.211 (0.314) | 1.81 | 10.5 |
| C2J0 | full | 0 | 0.0009 | 0.9988 | 1.002 | 10.2 (10) | 0.017 | 2.07 | 15.6 |
| C2J0 | ref | 0 | 0.0077 | 0.9920 | 1.002 | 10.2 | 0.017 | 2.08 | 15.6 |
| C2J0 | quinn | 0 | 0.0051 | 0.9946 | 1.047 | 10.2 | 0.010 | 2.16 | 16.3 |
| C2G1 (1 ms) | full | 0 | 0.0019 | 0.9980 | 1.074 | 10.0 | 0.216 (0.238) | 2.75 | 20.5 |
| C2G1 | ref | 0 | 0.0153 | 0.9847 | 1.092 | 8.0 | 0.257 (0.287) | 2.27 | 15.4 |
| C2G1 | quinn | 16 | 0.0241 | 0.9758 | 0.105 | 7.0 | 1.000 | 24.7 | 103.9 |
| C2G1 | textbook | 0 | 0.0212 | 0.9788 | 1.087 | 8.0 | 0.249 | 2.31 | 16.0 |
| L1 | full | 0 | 0.0050 | 0.9948 | 1.034 | 38.9 (30) | 0.102 (0.112) | 2.24 | 67.5 |
| L1 | ref | 0 | 0.0111 | 0.9887 | 1.037 | 36.0 | 0.109 | 2.09 | 60.8 |
| L1 | quinn | 0 | 0.0000 | 0.9998 | 10.55 | 40.4 | 0.007 | 21.5 | 522 |
| L1 | textbook | 0 | 0.0247 | 0.9751 | 1.036 | 37.9 | 0.104 | 2.18 | 64.4 |
| L1L | full / ref / quinn | 0 / 0 / 0 | 0.0053 / 0.0121 / 0.0000 | 0.9945 / 0.9876 / 0.9998 | 1.054 / 1.057 / 10.56 | 39.2 / 34.7 / 40.4 | 0.100 / 0.109 / 0.007 | 2.28 / 2.05 / 21.5 | 65.7 / 57.6 / 522 |

Start-up, app-limited (runs holding Start-up of 16) [sim]:

| cell | full | ref | quinn | textbook |
|---|---|---|---|---|
| AL90 | 16 (su 0.997; W/BDP 3.83) | 16 (W/BDP 1 529: never stops growing) | 16 (W/BDP 1 529) | **0** (su 0.27) |
| AL50 | 16 (su 0.998; W/BDP 3.83) | 16 (W/BDP 850) | 16 (W/BDP 850) | 3 (su 0.73) |

full's app-limited witness (`qal` stamped sends and opened bubbles) is non-zero on every AL row.

### 3.2 Verdicts (as registered)

- **S1, c2 idle: ENVIRONMENT as scored, NOT DECIDED without one tail epoch.** C2 + C2L: full 1/64, ref 18/64,
  textbook 23/64, quinn 0/64; ref's window is controlled (W/BDP 1.86, owd 11.2 ms), so the rule printed
  ENVIRONMENT. That verdict rests on one run: full's only idle at C2 + C2L is seed 222's 1.88 s tail epoch
  (30.12–32.0 s, fill 0.930; the next-lowest full short-epoch fill is 0.9932). Without it k_full = 0, the rule falls
  back to C2W, which needs k_full ≥ 4 and reads 3: **NOT DECIDED**. Post hoc **[sim]** (`an.py`): counting only
  epochs ≥ 2 s, full idles 0/64 at C2 + C2L against ref 14/64 and textbook 17/64, and 3/16 against 11/16 and 13/16 at
  C2W.
- **S1, what the arms show (post hoc, [sim]).** Three-way, not two-way: the idle appears when our honest sampler
  removes quinn's 2.1× b̂ (quinn runs W 4.2 BDP at owd 35 ms and never idles), and our window-law changes take most
  of it back. Paired goodput (same seed): full beats ref on 32/32 seeds at C2 (min +1.1 %, median +1.5 %) and 32/32
  at C2L, and splits with quinn (15 above, 16 below at C2; 12/19 at C2L). Full pays for it in queue: owd 17.79 ms
  against ref's 11.24 ms (C2 + C2L medians, +6.5 ms, past the 5 ms bound the rule set for ref), from m̂ 10.3 ms on a
  4 ms floor (W/BDP 2.53 against 1.86). Less idle, paid in delay. At C2J0 full − ref = +0.0068 and full − textbook =
  +0.0198 in gpl, identical on all 16 seeds (n is effectively 1 there; the gap is ProbeRtt cost). At C2W full's mean
  gpl is 0.980 against quinn's 0.996: 3/16 full rows carry 8–10 s epochs at fill 0.63–0.93 (seeds 205, 210, 212).
  At L1 and L1L full sits 0.5 % below quinn on 16/16 seeds, where quinn runs owd 522 ms with tail drops on 16/16.
- **S2, Start-up held when app-limited: printed ENVIRONMENT; no verdict (rule 18).** The rule could not fail. On all
  64 ref and quinn AL rows m̂ = 0.000, ProbeRtt count 0, W/BDP 850–1 529 and quinn's b̂ = 0 **[sim]**: quinn never
  sets `min_rtt` while app-limited (Q:congestion/bbr/mod.rs:88, :212–217, :410) and its Start-up never stops growing
  (:326) **[code]**. h_ref = 16 is pinned by construction, so it is a degenerate arm and carries no verdict
  (measurement discipline 18). What stands is code-only: v1 skips app-limited rounds in its plateau check (L:878,
  draft §4.3.2.2) **[code]**, and full holds 16/16 in AL90 and AL50 with its app-limited path executing (`qal`
  witness) **[sim]**. Whether the hold's persistence is partly ours (P2, P3) is not attributed. The textbook arm leaves Start-up (0/16
  hold at AL90: 13 rows leave at 10.39–10.43 s, just after their first ProbeRtt, the other 3 at 14.8, 21.3 and
  23.4 s; 3/16 hold at AL50, the rest leaving at 20.5–30.2 s). It does carry a ProbeRtt-wide app-limited
  mark (`Rev::textbook`, B:1016, read at B:328–331, :376, :1884), so its exit is not explained by a missing mark
  (the explanation in `ab1a9f95` was wrong); why it exits is not examined. VM, stored rows (`vm.py`, plan 69b P gate
  arm): 4 of 6 rows leave Start-up, at 10.0, 10.0, 18.0 and 19.5 s.
- **S3, b̂ over-read: CLEARED (window-law additions).** C2: o_full +4.6 %, o_ref +5.6 %, o_textbook +5.7 %;
  C2J0 (no jitter): +0.2 %, +0.2 %, 0.0 %. The over-read needs jitter and is at least as large without our window-law
  changes. C2G1 (1 ms grid, reported): +7.4 % / +9.2 % / +8.7 %. L1: +3.4 % / +3.7 % / +3.6 %.
- **S4, ack-height share (the new gauge, reported):** full at C2: median 0.141, p95 0.171 of the window
  (A/b̂ 3.3 ms); C2L 0.138; C2W 0.163 (p95 0.204); C2G1 0.216; L1 0.102; no jitter 0.017. ref and textbook carry a
  larger share (0.18–0.27), since their m̂ and so T(2) are smaller.
- **Route: per symptom** (`score.py:155–157` routes "inputs and store fixes" only when S1–S3 all read
  ENVIRONMENT or cleared; `score.out` printed it from the S1 and S2 verdicts above, which do not stand, and with
  them corrected the same lines give "per symptom"). S1: not decided; the arms show our window-law changes
  trade idle for delay against ref. S2: no verdict. S3: window-law additions cleared. None of this supports
  stripping `bbr_rs` back toward the reference.

### 3.3 Predictions scored [sim]

Held: full's idling count at C2 + C2L (1, band 1–8), ref ≥ full at C2W, quinn 0; full b̂/link at C2 (1.046), C2J0,
C2G1 and L1; ref ≥ full − 0.01 on b̂; quinn's b̂ = s/Δ at 50 µs (2.11) and 1 ms (0.105); all AL holds except
textbook; ref and quinn's unbounded Start-up window (W/BDP 850–1 529); full's ash at C2 (0.141) and L1; quinn's ash
≈ 1 at the 1 ms grid; W/BDP and owd at C2 for full, quinn and textbook; quinn's owd at L1 (522 ms).

Missed:
- **ref's m̂** reads 7.1–7.2 ms at C2 (band 4.0–4.7), quinn's 9.3–9.5 ms, constant through a run (p10 = median).
  quinn's `min_rtt` is not the jitter floor here; it is set from `rtt.min()` (`Q:congestion/bbr/mod.rs:410–412`), and
  why that sits 3–5 ms above 2(d − j) is not resolved in this run. The mechanism I registered for ref's idle (a floor m̂) is therefore
  wrong in its numbers; ref still idles more than full, through T(2) + A on an m̂ 3 ms below full's 10.3 ms
  (2·7.2 + 3.2 = 17.6 ms of window time against full's 2·10.3 + 3.3 = 23.9 ms) **[inferred]**.
- ref's idling count at C2 + C2L: 18 (band ≥ 32); its idle median 0.017 (band 0.03–0.20, low end); full's idle
  0.0018 (band 0.005–0.02, lower). The direction held; the sizes were overstated.
- quinn's b̂ at C2J0: 1.047 (band 2.05–2.20). Without jitter quinn's per-packet ack gaps are not 50 µs apart.
- quinn's ash at C2: 0.077 (band ≤ 0.05). ref's ash at C2: 0.190 (band 0.20–0.40, just below).
- m̂: full 10.3 ms at C2 (band 5.5–10), ref 36 ms and quinn 40 ms at L1 (bands 30–31.5).
- full's owd at L1: 67 ms (band 22–40; the band forgot d = 20 ms plus the queue of a 2.2 BDP window).
- textbook's Start-up holds (above).
- **S2's ref arm was pinned** (rule 18): quinn's m̂ = 0 under app-limited sends made h_ref = 16 by construction.
  The registration did not check that ref could fail the hold test.
- **ref's mechanism:** ref is in ProbeBw from 0.24 s on every C2 row (`sux`), so "Drain cannot exit under a backlog
  until the 10 s ProbeRtt" did not happen, and its idle starts in epoch 1. Why its Start-up ends that early is not
  examined.
- **Smoke disclosure:** the smoke printed scored fields (`smoke.log`, seed 999, 8 s) and I read them before the
  grid. The grid ran on the same commit `0422dfd1` with nothing changed.

### 3.4 What this says about each open problem

1. **c2 goodput (−1.2 %).** Not reproduced on 64 fresh seeds: full's goodput equals stock quinn's (gpl 0.9980 both,
   idle 0.0018 against 0.0017) **[sim]**. Where jitter does open the window hole (C2W, j/d 0.8), ref and the
   textbook v1 idle far more than full. Our additions (R3/R4's m̂ renewal, P3, Dr1, Rc2) make the hole **smaller**,
   not larger. The hole is the v1-form window (2·m̂ + A against a jittered loop) in quinn's window-only stack
   on a jittery path, as `bbrrs-c2-goodput.md` §14 found **[sim]**. No arm here is rate-paced: quinn paces the window
   over srtt (Q:connection/mod.rs:616–623) and `pacing_rate` reaches only metrics (Q:connection/paths.rs:198). So the
   claim is narrower than "v1 idles": a v1-form window without v1's pacing idles under jitter, and full idles less
   than ref by holding more queue (§3.2). The in-vivo 69b reading (0.998) is consistent.
2. **c8 in-order delay.** Out of `cc_sim`'s reach (§2.3). Per leg, full runs 2.5 BDP on leg 0 (owd 18 ms) and 2.2
   BDP on leg 1, ref 1.8–2.1 BDP, stock quinn 4.2 BDP on leg 0 and 21.5 BDP (owd 522 ms) on leg 1, from its
   s/50 µs b̂ **[sim]**. So full's smaller flight than quinn's, which `c8-delay-law` §4.2 turns into hole room under a
   pinned store, comes from the honest sampler, which ref shares. ref holds even less **[inferred]**. Stripping back
   would not restore quinn's in-flight without restoring its over-read. The lever is the store law
   (`rec-defect-full-store-holes`).
3. **b̂ over-read.** About +5 % against the **wire** rate at c2 jitter (+7 % at the 1 ms grid), and 0 without jitter.
   ref's is larger. (The node's "+2–12 %" is already on the wire: round 4 converted its payload-rate `bl`,
   `bbrrs-upper-loop-r4-registration.md` §8 item 4; §2.4's remark applies to the raw `bl` field only.) What remains is the per-flight sampler meeting jitter. Both arms carry the
   sampler, so whether the remaining over-read is V1 (per-packet samples into a max filter) or environment is
   **not separated** here. Linux would take one sample per ACK; that arm needs a new `bbr_rs.rs` test switch. The
   c8 simulator's +23–29 % is not reproduced at `cc_sim`'s 1 ms grid (+7 %); the difference lives in the c8 sim
   (multipath sending, its clock) and is open **[inferred]**.
4. **Ack-height term.** Gauge reported: 14 % of the window at the c2 median (p95 17 %), 16–20 % at j/d 0.8, 22 % at
   the 1 ms grid, 2 % without jitter **[sim]**. So A tracks jitter, not ack aggregation, in this simulator. Its form
   is quinn's (A1, unclamped); it binds nothing here (p95 ≤ 0.33 in every bulk cell).
5. **Start-up held when store-limited.** Holding on app-limited rounds is v1's rule **[code]**; the sim test of it
   had a pinned ref arm (§3.2, no verdict). **The held size is not v1's (post hoc, [sim] + [code]).** full's held
   window is 477 749–479 119 B on every AL row, at AL90 and AL50 alike (b̂ differs 2×): about 2 × the initial window
   (2 × 240 000 B; 384 datagrams of 1 248 B, the "≈ 384" held window that inflates β in
   `reg-gate-static-screen.md` §2.6–2.7). It is St1's `acked_bytes < init_cwnd` clause (B:1673), v1's own clause
   with quinn's 200-packet constant (St5, no provenance): the window grows by each ACK event's acked bytes while the cumulative
   acked count is below one initial window. That count is raised per packet in `on_ack` (B:890) before the
   event's window step reads it (B:1673), so the event that crosses init is not added: the clause alone ends in
   [2·init − one ACK event, 2·init), which is why these rows and the 69b L rows end 0.0–0.5 % below 480 000 B
   **[code]**. Above 2 × init only the T(2.885) + excess term grows it (the VM's P rows, below); so "about 2 ×",
   not "= 2 ×". T(2.885)·b̂·m̂
   stays below it (0.32–0.86 × W on the AL rows, from per-run medians, `an.out`), so the clause sets the held window: a constant while b̂ differs 2×, rule 18, ledger **K17**.
   v1's initial window is 10 packets. ref and quinn grow without bound instead (W/BDP 850–1 529).
   **VM pre-check (stored VM rows, `vm.py`):** plan 69b L gate arm: 6/6 rows hold Start-up for 60 s at
   478 296–479 941 B (383–385 datagrams), as here. Plan 69b P gate arm: 3 rows hold 467–479 kB and 3 rows hold
   532–591 kB; the two rows in Start-up all run (563 and 591 kB) are K15's β₀ rows. So the Start-up window ratchets
   above 2 × init on the VM. It feeds K15 through R = 1.25·cwnd/srtt; K15's own reading is that even an honest R
   would close under 5 % of turns, so the held window widens β but is not the gate's whole problem. Levers: the
   store (an input), or the initial-window constant, a one-line candidate whose effect on start-up from cold must be
   shown first.

### 3.5 Files (`bbrrs-vs-reference/`)

| file | what |
|---|---|
| `score.py` | the registered scorer (§2.4–2.6) |
| `grid.log` | the 708 `BR` rows of the scored grid |
| `smoke.log` | the seed-999 smoke rows (witnesses only) |
| `score.out` | `score.py grid.log` |
| `an.py` | post-hoc reads of `grid.log` cited in §3.2 (epoch lengths, paired goodput, AL rows); from the review of `ab1a9f95` |
| `an.out`, `vm_l.out`, `vm_p.out` | the outputs of `an.py grid.log` and of `vm.py` on the unpacked 69b L and P rows |
| `vm.py` | reads the stored plan 69b L and P rows (`docs/l1-raw/hoff69/69b/{l,p}/diag-ld.tgz`, unpacked): Start-up share and `qcwnd` per row; from the same review |

The harness is `bbrref_arms` in `raptorpath/src/transport/cc_sim.rs` (`#[ignore]`):
`BBRGP_THREADS=12 cargo test --release -p raptorpath --lib transport::cc_sim::bbrref_arms -- --ignored --nocapture`.

### 3.6 Next (recommendation)

Smallest VM candidate: **one stage, gauge-only, no binary change**, riding a batched session. The stored 69b L and
P rows already show the held window on the VM (§3.4 item 5), so the stage reduces to the row they lack: `bbr_rs`
(`RWM_QUIC_CC=bbr_rs`) on c8 at a static store (W 320), n = 6, 60 s rows (the 69b row length).

- **Registered prediction:** on each leg that holds Start-up the held window is ≥ 2·init minus one ACK event
  (≥ 2 × 240 000 B less one event's acked bytes) and ratchets upward over the row. **Falsifier:** the held window
  tracks 2.885·b̂·m̂ (within 10 % on the held ticks) instead.
- **Rule-1 witness:** the share of ticks with `qm=S` per leg, and `qal` (stamped sends and opened bubbles) non-zero.
- **Window source:** `qcwnd` in `[DIAG]`; `[QCC]` carries no window field (B:2019).
- **b̂ reading:** against the wire rate only on link-limited ProbeBw ticks, beside the capacity truth line.

The per-ACK sampler split for S3 (one sample per ACK, a new `bbr_rs.rs` test switch) is host `cc_sim` work, not VM
time. No controller fix is indicated by this run.
