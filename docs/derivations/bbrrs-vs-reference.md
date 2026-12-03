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
| R4 | On expiry m̂ is **not** replaced by the current sample. At ProbeRtt exit m̂ := m̃, the min over one clean round, and the stamp restarts (B:1559–1576) | On expiry m̂ := the current sample (unless ack-delayed), then lowered by every smaller sample through ProbeRtt; exit restarts the stamp only (L:949–952, L:915) | ours | header B:50–54; `w1-round2-probertt.md` |

### 1.3 ProbeRtt

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| P1 | Entered when the min filter expires (B:1805–1807, B:1513) | the same (L:956–960), plus `!idle_restart` | ours (quinn uses a 10 s timer since its last ProbeRtt) | matches v1 (header B:50) |
| P2 | Window f·b̂·m̂, f = 0.75 (B:1615–1620, B:2245–2247, B:1951–1952) | **4 packets** (L:175, L:548–549; draft §4.2.3.5 BBRMinPipeCwnd) | quinn | "quinn's 'moderate' multiplier" (B:2246) |
| P3 | Held for **one clean round** after the drain moment (B:1528–1558) | held **max(200 ms, one round)** after in-flight ≤ 4 packets (L:966–980; draft §4.3.5) | ours | ProbeRtt's duty cost (`w1-round2-probertt.md`; `bbrrs-c2-goodput.md` D4: 0.34–0.66 % against ≥ 2 %) |
| P4 | ProbeRtt's low-rate samples are not marked app-limited | the connection is app-limited for all of ProbeRtt (L:962–965; draft BBRHandleProbeRTT) | quinn | none found |
| P5 | No cwnd save/restore: `calculate_cwnd` returns early in ProbeRtt, so the cwnd field keeps its value (B:1653) | `bbr_save_cwnd` on entry, restore max(cwnd, prior_cwnd) on exit (L:320–329, L:917) | quinn | equivalent effect |

### 1.4 Start-up and Drain

| id | `bbr_rs` | reference v1 | origin | stated reason |
|---|---|---|---|---|
| St1 | Start-up grows while W < T(2.885) + **excess_acked** (the current event's), or less than the initial window has been acked (B:1665–1676) | grows while W < 2.885·b̂·m̂ + quantization budget; no aggregation term before the pipe is full (L:460, L:536–542) | ours (the comparison: quinn compares the gain with a byte count, Q:congestion/bbr/mod.rs:326, so its Start-up never stops growing); quinn (the `+ excess_acked`) | B:47–48, B:1666–1669; status §47–48 |
| St2 | Start-up also ends when recovery starts (`|| in_recovery`, B:1755–1757) | ends only on the bandwidth plateau (L:872–889; draft §4.3.2.2) | quinn | none found |
| St3 | The plateau check skips app-limited rounds; app-limited is quinn's ack-time bit **or** the acked packet's send stamp (B:1882–1886, B:1742–1744) | skips app-limited rate samples (L:877; draft §4.3.2.2) | matches v1; the input differs (V4) | — |
| St4 | The A filter is reset whenever b̂ grows in Start-up (B:1750) | no such reset | quinn | none found |
| St5 | Initial window 200 × 1 200 B (B:2243, B:2074) | 10 packets (`TCP_INIT_CWND`, L:542) | quinn | none found |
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
