# One Machine on a Dial: FEC+ARQ Multipath Transport over (δ, ρ, r)

## Abstract

Data crossing lossy, heterogeneous paths (WiFi, LTE, satellite) arrives
with different contracts: a file wants every byte, a voice stream wants each
message by a deadline, a tunnel carrying TCP wants order without stalls.
Transports usually serve these contracts with modes: a realtime mode, a bulk
mode, a switch between them and per-mode constants. raptorpath is built on
the opposite premise. It is one machine, parameterised by the triangle
(δ, ρ, r) — a latency price δ, a retention contract ρ and a correction
rate r — and by measured channel anchors. The machine is continuous in δ
and carries no mode bit; the hints Realtime, Auto and Bulk are named points
on the δ dial.

FEC repair and ARQ retransmit are treated as one stream of correction
symbols. The correction rate is a closed-form r* corrected for burst
variance under a Gilbert-Elliott channel and, on heavy-tailed channels,
provisioned against the receiver's measured window loss-mass quantile. The
rate law blends an anchored and a late-is-fine term by the dial's bulkness,
`r(β) = (1 − β)·r_anchor + β·r_late-is-fine`, both always computed. One
global incremental decoder replaces three receive machines; the difference
between realtime and bulk becomes a sender span law derived from δ. The
multipath outstanding pool is `(1 + q(δ))·Σ bwᵢ·RTpropᵢ`, with q mapped onto
the standing-queue setpoint CoDel derives from Kleinrock power. The recovery
decision is one one-sided sequential test; the value of waiting is bounded
by counters the machine already reads, and the domain in which waiting can
pay is derived from the store cap.

On emulated links the shipped machine delivers bounded message tails with
complete delivery under bursty loss (p99 36–39 ms at a 2.6 % Gilbert-Elliott
cell, where QUIC reaches 55–342 ms and TCP 0.2–1.4 s with delivery cliffs).
For bulk it is far above every Cubic-family stack but not faster than
well-tuned BBR-class single-path stacks or kernel MPTCP over BBR. The
derived flow-control laws are goodput-parity results. Whether they also
remove standing queue is unresolved: the δ-cap's re-measure lands inside 2σ.
The evaluation tables were not re-measured on the current binary and have no
same-session competitor baseline (Section 9). The paper reports the refuted
designs alongside the shipped ones, and lists the remaining constants it has
found that have no derivation (Section 11.2).

---

## Table of Contents

1. [Introduction and Contribution](#1-introduction-and-contribution)
2. [System and Channel Model](#2-system-and-channel-model)
3. [Recovery Fundamentals](#3-recovery-fundamentals)
4. [The Rate Law](#4-the-rate-law)
5. [The Span Machine and Multipath](#5-the-span-machine-and-multipath)
6. [Flow Control](#6-flow-control)
7. [The Recovery Decision](#7-the-recovery-decision)
8. [Congestion Control and Substrate](#8-congestion-control-and-substrate)
9. [Evaluation](#9-evaluation)
10. [Refuted and Superseded Designs](#10-refuted-and-superseded-designs)
11. [Open Questions, Related Work, References](#11-open-questions-related-work-references)
- [Appendix A: Key Formulas](#appendix-a-key-formulas)

---

## 1. Introduction and Contribution

### 1.1 The problem

A tunnel over lossy, heterogeneous paths (WiFi, LTE, satellite, a clean
datacentre link) carries traffic with different contracts. A file transfer
wants every byte and does not care when any single byte arrives. A voice or
game stream wants each message within a deadline and can tolerate an
occasional drop. A tunnel carrying TCP wants in-order delivery without the
latency spikes that make the inner TCP collapse.

The order a TCP needs is order within its own connection: its sequence
space and its reaction to reordering (duplicate ACKs, RFC 5681 §3.2) are per
connection, and IP promises no order across flows (RFC 791 §1.2). So the
tunnel keeps delivery order only within each inner flow, never across flows
(owner, 2026-12-25; ADR-0096). A ping beside a download then waits for
nothing of the download's: not for its symbols on a slower path, and not for
its lost ones. Section 3.8 gives the release rule.

Two recovery tools exist. Forward error correction (FEC) spends bandwidth
up front and recovers losses without a round trip. Automatic repeat request
(ARQ) spends a round trip per loss and wastes no bandwidth. Multipath adds a
third lever: which path a symbol travels on, and how much reordering the
receiver must absorb.

The usual engineering answer is a set of modes: a realtime mode with heavy
FEC and eviction, a bulk mode with pure ARQ and retention, a switch between
them keyed on a protocol hint, and per-mode constants. Every mode boundary is
a place where behaviour steps discontinuously, where state does not transfer,
and where two implementations of the same subsystem drift apart.

### 1.2 The claim

This paper describes raptorpath, a FEC+ARQ multipath transport built on one
different premise:

> There is **one machine**, parameterised by the triangle **(δ, ρ, r)** and
> by measured channel anchors. It is continuous in δ and carries no mode bit.
> The protocol hints Realtime, Auto and Bulk are named points on the δ dial,
> not modes.

The three dials are:

| dial | meaning | range | named points |
|---|---|---|---|
| δ | latency price: the marginal cost of delay, in Copa's utility `U = log(throughput) − δ·log(delay)` [Copa2018] | (0, ∞) | Realtime 50, Auto 0.5, Bulk 0.005 |
| ρ | retention contract: the probability a symbol is eventually delivered | (0, 1] | 1 at every preset (ADR-0090: Realtime too). A model coordinate only: the engine's ρ < 1 seat is deleted (ADR-0098 change (b)); ρ = 1 is λ = ∞ (Section 3.9) |
| r | correction rate: repair plus retransmit symbols per source symbol | [0, r_max] | derived from δ and the channel, never declared |

The FEC rate, the tail target, the recovery deadline, the span width of
coded repairs, the shed budget, the standing-queue allowance of the
outstanding pool and the placement bandwidth weight are functions of these
dials and of measured anchors (bottleneck rate BtlBw, propagation delay
RTprop, loss ε̂, burst statistics). The constants that do not yet meet this
standard, and the remaining hint-keyed sites, are listed as open debts
(Sections 11.1–11.3). When two behaviours must both exist, they are written
as one formula continuous in the dial, and both terms are always computed. The canonical example is the rate law of
Section 4:

```text
   r(β)  =  (1 − β)·r_anchor  +  β·r_late-is-fine ,      β = bulkness(δ)
```

### 1.3 Contributions

1. **A recovery model that unifies FEC and ARQ** as one stream of correction
   symbols (Section 3), with a closed-form correction rate r* corrected for
   burst variance and, on heavy-tailed channels, provisioned against the
   measured window loss-mass quantile (Section 4).
2. **A continuous δ dial.** The engine reads one number δ. Its tail target,
   span horizon b(δ), bulkness β(δ), placement weight w_bw(δ), and pool
   setpoint q(δ) are all functions of δ, exact at the three named points and
   continuous between them (Sections 4–6).
3. **One decoder.** A single global incremental RREF decoder replaces three
   receive machines (sliding-window RLC, generation, streaming). The
   difference between "realtime" and "bulk" moves to the sender's span law,
   `(δ, ρ, r) → (A*, M*, Δ)` (Section 5).
4. **A flow-control law with no fitted multiplier.** At every path count
   the pooled outstanding cap is `(1 + q(δ))·Σᵢ bwᵢ·RTpropᵢ`, where q(δ) is
   mapped onto the standing-queue setpoint RFC 8289 derives from Kleinrock
   power (Section 6). The multiplier is not fitted. The law's rate input is circular:
   every sender-side sampler of the delivered rate is fed by the cap's own
   output, and no non-circular source of the link rate is shipped. That input
   is open (Section 6.1; status §23–§34).
5. **The recovery decision as a sequential test.** Every recovery clock
   written for this machine is one one-sided sequential test on a different
   measurand. The value of waiting is bounded by counters the machine already
   reads, and the domain in which waiting can pay is derived from the store
   cap (Section 7).
6. **A measured record, including refutations.** The evaluation (Section 9)
   and the refuted-designs table (Section 10) report what the machine does on
   emulated links against QUIC, TCP and MPTCP, and which proposed mechanisms
   failed and why.

### 1.4 What the evaluation shows

The shipped machine delivers bounded message tails with complete delivery
under bursty loss — p99 36–39 ms at a 2.6 % Gilbert-Elliott cell where QUIC
reaches 55–342 ms and TCP 209–1407 ms with delivery cliffs. For bulk it is
loss-robust far above every Cubic-family stack, but it is not a faster bulk
pipe than well-tuned BBR-class single-path stacks or kernel MPTCP over BBR,
and at the heterogeneous dual cell it is measurably behind them
(Section 9.2). The two derived flow-control flips are parity results in
goodput; whether they remove standing queue is unresolved, because the
δ-cap's re-measure lands inside 2σ (Section 9.4). They do not make the
machine faster.

### 1.5 Architecture as shipped

The architecture described here is the window machine (Sections 5–7), and it
is the only pipeline: every hint runs it. The legacy block-FEC pipeline that
Bulk and Auto once defaulted to was a construction-time mode switch; it was
removed in `dacfd7c` (ADR-0069) after the Stage-3 re-test found the window not
worse at any cell and ahead at every Auto cell (Section 10). The retention
contract is ρ = 1 at every preset, Realtime included (ADR-0090), and never
selects a pipeline. The engine's ρ < 1 seat and its bool `window_reliable` are
deleted (ADR-0098 change (b)): retention is until acknowledged everywhere,
and giving up a resend is the delivery price λ's law (Section 3.9): λ = ∞
(the old ρ = 1) at Auto and Bulk, 124 at Realtime (ADR-0099).

### 1.6 Reading guide

Section 2 fixes notation and the channel model. Section 3 develops the
recovery fundamentals (FEC versus ARQ, P_lost, the taper, the correction
symbol). Section 4 states the rate law. Section 5 describes the span machine
and multipath placement. Section 6 states the flow-control law. Section 7
states the recovery decision. Section 8 covers congestion control and the
QUIC substrate. Section 9 is the evaluation, Section 10 the refuted and
superseded designs, Section 11 the open questions, related work and
references. Appendix A collects the formulas.

Each law is stated once, on its own line, with a provenance table:
**derived** (follows from stated assumptions), **cited** (a published value
with its reference), **measured** (with the cell and commit), **declared**
(a dial or resource bound), or **unprovenanced** (a literal with no
derivation; these are collected in the open-constants register, Section 11.2).

---

## 2. System and Channel Model

### 2.1 Notation

| Symbol | Meaning | Unit |
|---|---|---|
| ε, ε̂ | channel loss rate; its estimate (the 95 % predictive upper quantile unless stated) | probability |
| p_gb, p_bg | Gilbert-Elliott P(Good→Bad), P(Bad→Good) | probability |
| B | mean burst length 1/p_bg | symbols |
| σ²_burst | burst variance inflation factor, Section 2.4 | — |
| W | FEC encoder window | symbols |
| r | correction rate (corrections per source symbol) | ratio |
| δ | latency price (the dial) | — |
| ρ | retention contract; ρ = 1 is λ = ∞, and the ρ < 1 seat is replaced by λ (ADR-0098) | probability |
| ζ(δ) | tail-loss scale δ_auto/δ, δ_auto = 0.5 | — |
| t_tail | effective tail-loss target = base·ζ(δ), base = 10⁻⁵ | probability |
| P_fec | probability a lost symbol is FEC-recovered | probability |
| P_arq | probability ARQ recovers a symbol FEC missed | probability |
| SRTT, RTTVAR | smoothed RTT and its deviation (RFC 6298 weights) | s |
| RTprop | windowed-min RTT (10 s) | s |
| BtlBw, bw_i | windowed-max delivered rate, per path | symbols/s |
| g_i | per-path goodput C_i·(1−ε_i) | symbols/s |
| C_i | true rate of path i, unknown, estimated by BtlBw | symbols/s |
| b(δ) | span-horizon coefficient, Section 5.4 | round trips |
| D(δ) | recovery deadline min(b(δ)·RTprop, 2·RTprop) | s |
| β(δ) | bulkness, Section 4.5 | [0, 1] |
| χ | completion exposure, Section 4.6 | [0, 1] |
| A*, M*, Δ | span width, pipeline depth, trailing offset, Section 5.3 | symbols / count |
| q(δ) | pool standing-queue setpoint, Section 6.1 | fraction of one BDP |
| π₀, π₁ | prior that a detected hole is reordering / genuine loss | probability |
| F_late, S = 1 − F_late | lateness distribution of self-healing holes and its survival | — |
| H_s | store headroom time, Section 7.3 | s |
| U_set, V_set | a sender's unresolved seqs and its verdict seqs (shed, forced, or given up by the delivery price, Sections 5.1 and 3.9) | seq sets |
| G_rx, Ab | seqs the receiver passed undelivered; abandonment plus unresolved verdicts, Section 5.6 | seqs |
| U | utility ln(throughput) − δ·ln(delay) + λ·ln σ_dlv: the Copa form (Section 9.1) with the delivery term (Section 3.9); at σ_dlv = 1 the Copa form | — |
| λ | delivery price (the second dial): the percent of throughput one percent more delivered share is worth; λ ∈ [0, ∞], λ = ∞ never gives up (Section 3.9, ADR-0098) | — |
| μ | 1/(1 + λ), the form the engine computes (μ = 0 at λ = ∞) | — |
| σ_dlv | a flow's delivered share: packets delivered over packets handed over (Section 3.9) | ratio |
| d̄_f, d_f(s) | flow f's mean first-copy delay estimate, and the predicted delivery delay of f's packets in s if resent now (Section 3.9) | s |
| m_λ(δ) | give-up ratio 1 + (1 + λ)/δ: a resend of a one-flow seq is given up past m_λ·d̄_f (Section 3.9) | ratio |
| F_w, A_rx | the sender's floor min{s ≥ A_rx : s ∉ V_set} (`WindowFloor`), and the greatest next_expected it has seen acked (Section 3.9) | seq |
| d_max(δ) | delay rail 1.25·0.95^(1/0.5 − 1/δ), `docs/derivations/delay-rail.md` | ratio to the base delay |
| T_e, q(δ), κ(δ) | entrance CoDel target T_e = q(δ)·I + κ(δ)·R_t, with κ(δ) = b(δ) − ½ (Section 6.9) | s |
| I, R_t | entrance CoDel interval I = max(100 ms, R_t); R_t the tunnel's round trip, windowed minimum over 16 rounds (Section 6.9) | s |
| f, k | inner flow index (salted bucket of the flow key) and that flow's packet counter (Section 3.8, ADR-0096) | index / count |

The earlier drafts of this model used δ for a tail-probability target. In
this paper δ is always the latency price; the tail target is t_tail, which
the engine derives from δ through ζ (Section 4.1).

Older documents write X for Y: H for H_s, H_a, H_r, H_dead, H_cr, H_n and s_max
(highest seq sent); T for T_l, T_e, T_p, T_d, T_hd, T_loop, T_k, L_b (burst
length) and W_tgt(g); U for U_set; V for V_set and V_snap; F for F_late, F_dec
and F_enc; B for B_tp, B_q, B_g and B_emit; β for β_g and β_cubic; p, q for p_gb,
p_bg; λ for λ_in (offered source rate, Section 6.1) and λ_ov (overrun price,
Section 7.5). Bare H and T are free; F stays the frontier, B the burst
length, β the bulkness, U the utility, λ the delivery price.

### 2.2 Components

```text
 Sender                        Channel                      Receiver
┌─────────────────┐          ┌──────────┐          ┌────────────────────┐
│ source store    ├─source──►│          ├─────────►│ unified decoder    │
│ (retained until │          │  paths   │          │ (global RREF)      │
│  acked, ρ = 1)  ├─repair──►│  1..N    ├─────────►│ in-order frontier  │
│ span law        │          │  (GE)    │          │ reorder hold       │
│ placement law   │◄─WindowAck (cum-ack + SACK + echo)─┤ gap reports        │
│ recovery plane  │          │          │          │                    │
└─────────────────┘          └──────────┘          └────────────────────┘
```

Source symbols are sent systematically (as-is). Repair symbols are random
linear combinations over GF(256) of a contiguous span of source symbols,
self-describing on the wire by `(anchor, width, index)`. The receiver acks
with a merged `WindowAck` carrying the cumulative frontier, SACK ranges and
an echo timestamp. Retransmits are exact copies from the sender's store.
The wire runs over QUIC datagrams (quinn), protocol version 9
(`transport/protocol.rs`). Every data batch carries two sequences: the
global `batch_seq` (echoed in the per-batch `Ack`) and, since v9, a
per-path monotonic `path_seq`, from which the receiver's per-path gap
tracker reads loss. Through v8 the tracker read gaps in the global
sequence, so at N ≥ 2 every other path's batch counted as this path's loss
(ε̂ ≈ 0.5 at 50/50 striping, 0.74 at a 0.1 share). The feedback message
carries:

| `WindowAck` field | role |
|---|---|
| `next_expected` | cumulative frontier as a COUNT: every sequence below it delivered; 0 = nothing delivered (v9; v8's `received_up_to` could not tell "nothing" from "seq 0") |
| `sack_ranges` | the received ranges at or above the frontier: an honest prefix, capped at `MAX_SACK_RANGES` = 64 (what one control datagram carries) |
| `received_above` | the number of distinct sequences held at or above the frontier, uncapped (v9, Section 6.3) |
| `echo_send_timestamp_us` | the sender's own timestamp, for RTT without clock synchronisation |
| `jitter_us` | interarrival jitter (RFC 3550 A.8) |
| `cumulative_received` | running total, a self-healing reliability counter |
| `cum_expected`, `cum_received` | per-path cumulative counters the sender differences against a cursor; a dropped ack loses nothing |

One merged `WindowAck` is sent per data message; the stream carries one
symbol per acknowledgement on the measured cells (Section 9.5). A repair
symbol carries a 14-byte header (`REPAIR_HEADER_SIZE`) in front of a
1200-byte payload. Version 8 added the receiver's `RepairRequest { spans,
cause }` (Section 7.6); version 9 added `path_seq`, `next_expected` and
`received_above`. The protocol version is enforced at the handshake so a
mismatched peer fails cleanly instead of mis-parsing control traffic.

### 2.3 Gilbert-Elliott channel

Wireless loss is bursty: a fade or handover drops consecutive packets. The
two-state Gilbert-Elliott (GE) chain [Gilbert1960, Elliott1963] captures this
with two parameters. In Good no symbol is lost, in Bad every symbol is lost;
for UDP datagrams, which arrive intact or not at all, this h_G = 0, h_B = 1
simplification is exact.

```text
   π_B = p_gb/(p_gb+p_bg) ,   π_G = p_bg/(p_gb+p_bg)          stationary state probabilities
   ε   = π_B = p_gb/(p_gb+p_bg)                      average loss rate
   P(L_b ≥ t) = (1−p_bg)^(t−1) ,   E[L_b] = 1/p_bg    burst length L_b (geometric)
```

| Scenario | ε | p_gb | p_bg | B | σ²_burst |
|---|---|---|---|---|---|
| DC | 0.1 % | 0.0005 | 0.5 | 2.0 | 3.0 |
| WiFi | 2.5 % | 0.013 | 0.5 | 2.0 | 2.9 |
| LTE | 5 % | 0.02 | 0.4 | 2.5 | 3.8 |
| Satellite | 9 % | 0.03 | 0.3 | 3.3 | 5.1 |

The emulated evaluation cells (Section 9.1) use GE parameters from this
family: c2 is p_gb = 1.3 %, p_bg = 50 % (ε = 2.53 %), c3 is p_gb = 2 %, p_bg = 40 %
(ε = 4.76 %). netem steps the chain once per skb and drops the whole skb, and
the sender's UDP GSO carries 1.5–5.5 datagrams per skb on these cells, so the
per-datagram loss rate is still ε (measured 2.60 % at c2, 4.86 % at c3) but a
Bad sojourn drops that many times more datagrams than 1/p_bg; the two legs of the
c8 dual differ (3.9 and 1.5 datagrams per skb). Per-cell factors are in
`tools/l1/lib.sh`.

### 2.4 Burst variance

Loss counts in a window of W symbols have mean Wε. Burst correlation
inflates their variance above the binomial:

```text
   Var_GE(K)  =  W·ε·(1−ε)·σ²_burst ,      σ²_burst  =  1 + 2(1−p_gb−p_bg)/(p_gb+p_bg)
```

`raptorpath_math::burst_variance_factor`. When the estimator has seen no
Bad-state transitions, p̂_bg = 0 is a no-data sentinel and maps to σ²_burst = 1;
treating it as a measurement would make σ²_burst ≈ 2/p̂ explode on the
cleanest links.

### 2.5 Adequacy against real traces

GE was tested against five real cellular capacity traces (Verizon, AT&T,
T-Mobile LTE/UMTS, recorded with Saturator [Winstein2013]; loss derived by a
drop-tail queue at 0.5 load). GE misses three structures:

* **Long memory.** Real lag-20 loss autocorrelation is 5×–4100× the fitted GE
  prediction.
* **Heavy burst tails.** Extreme bursts are 3.8×–26× longer than geometric.
* **Non-stationarity.** ε drifts 0–87 % across sixths of a single trace.

At the r* the closed form prescribes (Section 4.2), the delivered window
failure on these traces is 1.2×–3.7× worse than the GE-ideal and up to 12.8×
the target. Section 4.3 corrects this by provisioning against the measured
window loss-mass tail. The multipath coding mechanic is more robust: two
independent real traces as two paths aggregate ×1.178 against a GE control
of ×1.180 (`raptorpath-math/tests/real_trace_validation.rs`).

Real path-to-path loss correlation is not tested by these traces, which are
independent by construction, and the emulated dual cells draw each leg's
loss from an independent seed (Section 9.1). Correlated loss is untested.

### 2.6 Estimation

The sender estimates loss and burst statistics from acknowledgements.

* **Beta-Binomial posterior.** `a' = a·0.995 + received`, `b' = b·0.995 +
  lost` (half-life ≈ 138 observations). Its upper quantile is the safety
  margin.
* **BOCD** [Adams2007]. Bayesian online changepoint detection over run
  lengths; the predictive quantile integrates over run lengths, so a regime
  change widens the margin automatically (hazard 0.01, run length ≤ 200).
  The implemented predictive quantile is the run-length-weighted average of
  per-run quantiles, an approximation of the mixture quantile. ε̂ in this
  paper is `predictive_loss_upper(0.95)`; before five BOCD updates it is the
  Beta posterior's normal-approximation quantile. The BOCD update runs at its
  design cadence, not per ack (`RWM_EST_CADENCE`, default on since
  `83462ae`): clean evidence accumulates as counts and flushes every 10 ms,
  and any ack carrying a loss flushes at once with the backlog, so no loss
  reaches the posterior late. The EWMA, Beta, burst flag and GE stay per
  ack. Per ack, the O(run length) update cost about a quarter of a sender
  core at the single-path wall; batched, the observation unit is a 10 ms
  slice, so the clean-path `plu` leaves the per-ack floor (0.0354 → about
  0.001 at c1 dual, Stage 3 (d)). `RWM_EST_CADENCE=0` is the per-ack arm.
* **GE estimator** (`raptorpath-math/src/gilbert_elliott.rs`, re-exported as
  `control::gilbert_elliott`).
  Decayed transition counters (factor 0.999), gated by `is_valid()` until
  30 transitions; σ²_burst = 1 before that. The per-batch feed records a
  batch's losses before its receives, so the within-batch ordering the
  counters see is synthetic.
* **Window loss-mass statistics** (Section 4.3), kept by the receiver.
* **Rate and delay anchors.** BtlBw is a windowed max of delivered-rate
  samples, RTprop a 10 s windowed min of RTT samples, SRTT an EWMA with
  RFC 6298 weights. The max-filter is a monotonic deque whose front equals
  the full-window fold after every push and eviction (value-identical,
  O(1) amortised).

Three measured facts qualify what these estimators are fed:

1. **The counters are wire-arrival counts, not goodput.** Repairs enter the
   acknowledgement counters; the received/source-acked ratio is 1.1–4.4 %
   above 1 at c2-class paths and 21–34 % at c8. Through wire v8, at a dual
   cell the per-path `expected − received` delta was further inflated by
   cross-path interleaving (the gap was read in the global `batch_seq`), so
   it was not a loss estimate there; v9 reads it in the per-path `path_seq`
   (Section 2.2). The v9 readings at the dual cells are owed to the VM.
2. **Per-path loss under-read the channel by 3–5×** in the estimator era it
   was measured in: per-leg ε̂ 0.0056 (c7) and 0.0184 (c8) against channel
   values 0.025 and 0.048. The channel values are the per-datagram rates:
   the harness's datagram counter reads 2.60 % / 4.86 % against 2.53 % /
   4.76 % (c2 100 MB, c3 25 MB, medians of n = 3; one 25 MB c2 run read
   2.06 %). On the
   current feed the fed loss `plc` tracks that per-datagram truth at
   0.95–1.03× at c2, c3 and c8 (Section 11.3); the ε̂ gauges are not re-read.
   The population is datagrams that left the sender: a datagram the sender
   drops before the wire (quinn's send-buffer eviction) is not a loss of the
   channel and is matched out of the pair (Section 11.3, the local-drop
   law). Before that law, plan 69b's c8 Auto rows (gate off) read `plc` at
   1.20–3.22× the truth, the excess equal to the evictions; with the gate on,
   c8 Realtime's second leg reads 0.98–8.9× (median 4.7, 63 of 72 rows
   evicting), the queue filled by repair, which the gate exempts (Section
   6.8).
3. **The anchors are whole-transfer extrema** for transfers shorter than the
   10 s filter window, which includes most measured transfers.

Anchors must also obey three hygiene laws, each of which was violated by a
measured defect before it was stated: an anchor is seeded from measured
sends (never a constructor default that gets recorded as data); its samples
exclude whole-process clock gaps (detected on a 50 ms process-clock tick,
quarantine min(gap, 2 s)); and its floors and backstops expire.

### 2.7 Rate samples

BBR's bottleneck-rate estimate is trustworthy because of per-packet
delivery-rate sampling and app-limited detection, which discards samples
taken while the sender was application- or window-limited
[Cardwell2016]. The engine's default delivery sampler divides ack-batch
counts by elapsed wall time and rejects calls closer than 1 ms apart; on the
wire the floor rejects 81–94 % of calls, each accepted sample folds 5–28 acks,
and the windowed max over-reads the link by ×4.6–7.4. Because the anchor is
used only to raise cwnd (Section 8.3) and the pool Σ is compared against a
ceiling, the over-read was partly load-bearing: the honest send-interval
sampler (`RWM_PLAIN_RS`, since removed, tag `archive/RWM_PLAIN_RS`: Δt = max(send elapsed, ack elapsed), windowed max,
app-limited exclusion, per-path attribution from each ack's frontier and SACK
difference) reads 1.02× the known link rate, costs 20 % at the single-path c2 cell under
the old cap, and ships off. The two anchor families
(delivery-clocked and send-clocked) remain the main unresolved measurement
question under every cap law. Status §23 settles half of it: on a
store-bound sender both families measure the rate the cap lets through, not
the bottleneck, so neither can be the store law's input alone (Section 6.1).

---

## 3. Recovery Fundamentals

### 3.1 FEC and ARQ

**FEC.** The sender keeps an encoder window of recent source symbols and
emits repairs, each a random GF(256) combination of the window:

```text
   p  =  Σ_{j ∈ span} c_j · s_j
```

If k source symbols in the span are lost, any k linearly independent
surviving equations that cover them recover all k by Gaussian elimination.
Sources are sent systematically, so the decoder runs only when something is
lost. Over GF(256) the expected excess over k equations is about 1/255 of a
symbol (effectively MDS). FEC costs r/(1+r) of the wire whether or not loss
occurs, and adds no round trip.

**ARQ.** The sender infers loss from acknowledgements (cumulative ack plus
SACK) and retransmits an exact copy, usable by the receiver without
decoding. ARQ costs about ε per source symbol and at least one detection
delay plus a one-way flight per recovery:

```text
   L_arq  =  T_detect  +  RTT/2
```

A lost acknowledgement is self-healing: later cumulative acks supersede it,
and a duplicate retransmit is discarded by sequence number.

```text
  Sender:   [S1] [S2] [S3] [S4] [S5] ...                 [S3']
                        X lost                              ^ retransmit
  Receiver:  S1   S2  (gap)  S4   S5  ── WindowAck ──►      S3' used at once
                                   cum = S2, SACK {S4, S5}
            |<──────── T_detect ────────>|<── RTT/2 ──>|
```

**FEC recovery time.** Useful equations arrive at rate r/(1+r)·(1−ε) per
wire slot, so m losses in the window are recovered after

```text
   t_fec  =  m·(1+r) / (r·(1−ε)) · t_sym ,        t_sym = symbol_size / throughput
```

At 100 Mbit/s with 1200 B symbols (t_sym = 96 µs), r = 0.08, ε = 0.025, one
loss is recovered in 1.3 ms; at 1 Mbit/s the same loss takes 133 ms.

### 3.2 P_lost(t)

At age t, with no acknowledgement yet, the posterior probability that a
symbol was lost is

```text
   P_lost(t)  =  ε / [ ε + (1−ε)·P(RTT > t) ] ,    P(RTT > t) = 1 − Φ((t − SRTT)/RTTVAR)
```

`raptorpath_math::p_lost` (re-exported as `control::fec_rate::p_lost`). It stays near ε until about SRTT + RTTVAR
and reaches near-certainty two to three RTTVAR later. For WiFi-like values (ε = 0.025, SRTT = 50 ms, RTTVAR = 5 ms):

| age t | 0 | 40 ms | 50 ms | 55 ms | 60 ms | 70 ms |
|---|---|---|---|---|---|---|
| P_lost(t) | 0.025 | 0.026 | 0.049 | 0.14 | 0.53 | 0.999 |

P_lost is the posterior for a symbol sent once. A proactive correction slot
cannot use it: every hole the receiver names is already resent by the NACK
path, once per SRTT, from the same reports. At ρ = 1 a copy would add no
degree of freedom over that resend. It would be only an earlier trigger for
the same correction, and cover for the resend's own loss. So:

- **Proactive slots are coded.** Every correction slot the rate law r(β(δ))
  pays for (`TaperBudget`, Section 3.3) carries a coded repair.
- **Retransmission is reactive only.** A named hole is recovered by the NACK
  resend (Section 7.1), the receiver's stalled-hole refresh (ρ = 1), the
  sender's tail sweep, or decoding (the race, Section 3.7).

P_lost stays here as the single-send posterior. No engine decision reads it
(ADR-0079); the readers that remain are listed in Section 11.3.

**The removed law, and why it was removed.** Until ADR-0079 each proactive
slot copied a source symbol with probability P(retransmit) = P_lost(t), as a
smooth transition from FEC to ARQ, and sent a coded repair otherwise. The
engine evaluated it on one seq per slot (`net/emit_source.rs`): the oldest
unacked symbol, which is the cumulative-ack blocker, on its original send age
and with the worst path's SRTT and RTTVAR fixed at 0.1·SRTT. It never
conditioned on its own resends in flight, so between two cumulative advances
it copied the same seq on every slot. Measured on all 152 rows of the §51
sweep (status §51 block 51, Addendum 2):

- copies ran at 4.0× (c2 Auto) and 6.3× (c8 Auto) the wire losses, and at
  least about 70 % of them landed below the receiver's decode floor, already
  received;
- at c8 the blocker was 5–7 s old against a worst-path SRTT of 0.26–0.6 s, so
  P_lost was pinned near 1, copies took 98 % of the slots, and no proactive
  coded repair was sent on two paths at any measured δ above Bulk;
- NACK resends stayed at about one per source loss on every arm, so the
  copies came on top of the reactive plane rather than replacing it.

An earlier reading of this section, "live code but measured inert
(`taper_copy = 0`)", is withdrawn. It held at the four audited cells and on
the loopback topologies, not on the sweep. The repair of the law, a
posterior over resends in flight with one draw per symbol per send epoch,
was derived and rejected, because its "copy with probability π" rule is
kept, not derived (derivation `s06-plost-resend.md`, branch
`s06-derivation`). At ρ < 1 the deletion also removes one trigger of the
δ-honest shed (Section 5.6). The shed law itself is unchanged.

### 3.3 The taper

Correction density need not be uniform in time. After a loss the chance the
burst is still running decays as the GE survival function, so the taper
places corrections accordingly:

```text
   τ(t)  =  A·(1−p_bg)^t ,        r  =  Σ_{t≥0} τ(t)  =  A/p_bg   ⇒   A = r·p_bg
```

For an i.i.d. channel (p_bg = 1) the taper is flat.

```text
   τ(t)
    A ┤█
      ┤█▆
      ┤██▄
      ┤███▃▂
      ┤█████▂▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁   (never reaches 0)
      └┬────┬────┬────┬────► offset t
       0    B    2B   3B
```

τ(B) ≈ 0.37·A, τ(2B) ≈ 0.14·A, τ(5B) ≈ 0.007·A. Once a symbol is acknowledged
its taper stops, so the infinite tail is truncated by the acknowledgement
mechanism. The taper sets how many corrections there are and when; every
proactive one is a coded repair (Section 3.2). The GE estimate adapts the decay; a BOCD changepoint widens the
posterior and with it the correction budget.

Two facts limit how much the shape matters. First, repairs are
span-fungible: every repair covers its whole coding span (the trailing span
of Section 5.3, or the whole window when no span is in force; its covered
set, Section 5.7), so per-symbol attribution within a span is bookkeeping. With a continuous source stream the aggregate
correction rate is Σ_t τ(t) = r whatever the shape; shape only matters in
transients and through acknowledgement truncation (once a symbol is acked,
its taper stops). Second, the benefit of a correction at offset t is
hump-shaped, `(1−p_bg)^t·(1 − (1−p_bg)^t)`, because a correction sent into a
running burst is itself lost; the exponential taper has the correct tail and
over-weights the first few offsets.

**End-of-stream truncation.** A symbol at distance j < W from the end of a
finite transfer draws coverage from only j of its W window lifetimes, so the
last W symbols are progressively under-covered and each tail loss falls to a
serial ARQ round (about 1.5 RTT). Section 4.6's completion exposure χ is the
continuous remedy.

**Taper budget.** The shipped emitter banks `owed += r` per source symbol
(`TaperBudget`), so the wire consumes r as computed. An earlier emitter
reset its offset on every cumulative-ack advance and emitted about r repairs
per ack cycle rather than per source symbol; that quantity defect is fixed.

### 3.4 The correction symbol

FEC repair and ARQ retransmit occupy the same wire slot, cost the same
bandwidth, and cross the same channel. They differ in timing and content:

| | retransmit | repair |
|---|---|---|
| content | exact copy | GF(256) combination |
| receiver action | immediate use | fed to the decoder |
| waste | duplicate if the original arrives | never wasted while it adds rank |
| best when | loss is localised | loss is uncertain or bursty |

The model treats both as **correction symbols**. The taper sets how many
proactive slots there are, and every one carries a repair (Section 3.2).
Loss localisation decides when an exact copy is sent: once a loss is
localised by SACK, one exact symbol is the cheapest correction, and the
reactive plane (NACK, refresh, tail sweep) sends it. So the window/ARQ split
falls out of localisation rather than a rule. This reproduces the optimal
policy of Mehrotra and Li [Mehrotra2010]: repair while loss is uncertain,
retransmit once it is confirmed.

### 3.5 Delivery outcomes and the reliability leg

A source symbol is delivered on time (not lost, or FEC-recovered), late
(ARQ-recovered), or not at all:

```text
   P(on time)  =  (1 − ε) + ε·P_fec
   P(late)     =  ε·(1 − P_fec)·P_arq
   P(lost)     =  ε·(1 − P_fec)·(1 − P_arq)  =  1 − ρ
   ⇒  P_arq    =  1 − (1 − ρ) / (ε·(1 − P_fec))
```

At ρ = 1, P_arq = 1: the store retains every source symbol until it is
acknowledged (T_cut = ∞) and ARQ is the backstop for whatever FEC misses. At
ρ < 1 a finite give-up age T_cut(ρ) bounds retention. Give-up must be
age-based; buffer fullness is a flow-control signal, never licence to
destroy data (Section 5.1).

### 3.6 Codec overhead

For a systematic code the decoder runs only when the window contains a loss,
so a codec overhead ε_codec is paid with probability `1 − (1−ε)^W`:

```text
   ε_codec,eff  =  ε_codec·(1 − (1−ε)^W)
   give up s  ⇔  Σ_f (k_f/n_f)·[1 − μ·δ·(d_f(s) − d̄_f)/d̄_f] < 0 ;  μ = 1/(1+λ) ;  one flow: d_f(s) > (1 + (1+λ)/δ)·d̄_f     Section 3.9
   F_w  =  min{ s ≥ A_rx : s ∉ V_set }                                       WindowFloor
```

The engine adds ε_codec,eff to the rate whenever the core FEC term is
positive (Section 4.4), with ε_codec = 0.004 for RLC, 0.01 for RaptorQ and 0
for Reed-Solomon (`FecRateController::new_with_toggles`). Weighting by the
decoder-invocation probability matters most for a high-overhead codec on a
clean link, where the decoder rarely runs.

### 3.7 When FEC beats ARQ

**The race.** FEC and ARQ run in parallel for a lost symbol; delivery is at
`min(t_fec, L_arq)`, so

```text
   P(delivered by T_d)  =  1 − P(t_fec > T_d)·P(L_arq > T_d)
```

and the pair is better than either alone. The rate law sets the proactive
share; neither plane decides which one runs. Measured at c2 Auto, decoding
closes about 42 % of source losses, a median 9 ms after the loss against
229 ms for the resend, and the NACK resend still fires about once per loss
(status §51 block 51, Addendum 3). Why the resend still fires after a decode
close is an owed code read.

**The latency crossover.** Per hole, FEC is faster when t_fec(W) < L_arq ≈
1.5·RTT: at high RTT, short bursts and high bandwidth. A decode-resolved hole
at RTT 200 ms recovered in 8.5 ms against a 279 ms ARQ round, and GF(256)
decode costs about 10 µs per symbol.

**The throughput identity.** Per-hole latency does not make proactive FEC win
on throughput. On a single saturated path an RTT sweep (10–200 ms, 2.5 % GE
loss) found pure ARQ ahead of proactive frontier FEC at every RTT (FEC/ARQ
0.61–0.75), for two reasons the latency model omits:

1. **Present or isolating, not both.** To arrive before the frontier reaches
   the hole a repair must code still-in-flight neighbours, so it cannot
   isolate the hole; to isolate it, it must code received neighbours, so it
   arrives after ARQ has fired. The covering repair was measured absent at
   the stall in every case.
2. **Displacement.** On one path there is one congestion-controlled budget
   shared by source and repair. Forcing presence (a pacer that emits repair
   for a generation while it is still filling) raised presence and lowered
   goodput 3–21 %:

```text
   R_frontier  =  R_cc · (1 − φ_early(P))
```

   where φ_early is the share of the paced budget spent on early repair to
   reach presence P.

So on a single path FEC and ARQ reach throughput parity at best, which is the
measured single-path bulk result (Section 9.3). The latency premium of FEC is
realisable without displacement only on an orthogonal path, which makes the
crossover a multipath question. Section 4.9 reaches the same corner from the
price side.

**Proactive duplication versus FEC.** At equal overhead one repair covers any
single loss in a W-symbol window, while one duplicate covers one position;
duplication approaches FEC only as ε → ½. No hint sends a duplicate source
copy: the Realtime duplicate send (a rate decision taken by a hint equality)
was deleted on 2026-12-16 (`rate-hint-dup-send`, ledger S08), because it filled
the slower leg's send buffer and inflated its delay floor.

**Recovery starts after the burst.** Repairs sent inside a burst are lost
with it, so recovery begins only when the burst ends: burst length decides
both how many repairs are needed and how long before they can arrive. Repairs
already in flight before the burst give a head start.

**Decode micro-bursts.** A cascade decode releases several symbols at once.
For jitter-sensitive payloads a de-jitter buffer absorbs this; it costs a few
milliseconds against the round trip FEC saves.

### 3.8 Delivery order per inner flow

The receiver keeps order only within an inner flow (ADR-0096). The sender
stamps every framed packet with its flow f, the entrance's salted bucket of
the flow key (§6.9), and with that flow's packet counter k. Both are stamped
at framing, the one site every source packet passes. For packet p, with
source seq s_p:

```text
   t_rel(p)  =  max( t_avail(p),  min( F(s_p),  t_rel(f_p, k_p − 1) ) )        t_rel(f, −1) = −∞
```

| symbol | provenance |
|---|---|
| t_avail(p) | measured: the arrival or decode of p's own source symbol |
| F(s) | the shipped frontier: the instant every seq below s is resolved (delivered, decoded, or at ρ < 1 given up); `net/reorder.rs`, unchanged |
| f | declared by the flow key: `tun/entrance.rs` `flow_key`, hashed into RFC 8290's 1 024 queues (u16 on the wire) |
| k | counted: the sender's per-f packet counter (u64, the seq's width, never wraps) |

- **What it says.** A packet is released once its own symbol is available and
  either the previous packet of its flow has been released, or the
  tunnel-wide frontier has passed it. Today's tunnel-wide rule is the same
  expression without the second term of the min.
- **Shape.** It is a min of two instants, both always computed, and it reads
  no hint and no δ. ρ enters only through F's existing give-up (debt C9).
  The rule is order 1 in the path count.
- **One flow.** Every earlier seq carries the flow's earlier packets, so
  `t_rel(f, k − 1)` never comes before F(s_p), and the rule is exactly
  today's. It is not an identity with two or more flows, at any N: another
  flow's loss stops holding the packet.
- **What stays tunnel-wide.** The ACK and retention frontier, the decoder
  floor and the entrance's delivered counter D stay per seq.
- **The order knob.** H, the order hold, is the next subsection: it bounds
  this rule's wait per flow, and reads the stamp (f, k) and nothing more.
- **Not kept.** Order across flows, which neither IP nor the entrance's
  DRR++ ever kept. Order between a flow's fragmented and unfragmented
  datagrams: a fragment is keyed without ports, as at the entrance.
- **Cost.** The stamp is 10 B per packet, and the TUN MTU becomes
  `S − 14` (1 186 B at 1 200 B symbols).


#### 3.8.1 The order hold H

H is how long a flow's later packets may wait behind a gap in that same
flow before they are released anyway (owner, 2026-12-25). It is the order
knob of the three-knobs design (`docs/derivations/three-knobs.md` §2.6,
form (b): seconds on [0, ∞]), applied per flow. The rule above gains one
term in the min:

```text
   t_rel(p)  =  max( t_avail(p),  min( F(s_p),  t_rel(f_p, k_p − 1),  t_det(f_p, k_p) + H ) )        t_rel(f, −1) = −∞
   t_det(f, k)  =  min{ t_avail(q) : q a packet of flow f with k_q ≥ k }
```

| symbol | provenance |
|---|---|
| H | declared dial, seconds, H ∈ [0, ∞]; read at the receiver only. Named points: Realtime 0, Auto ∞, Bulk ∞ (owner, 2026-12-25). `order_hold_s` in the config sets any value |
| t_det(f, k) | measured, the receiver clock: the first instant the receiver held a packet of f at or beyond position k, i.e. the instant the gap in front of k was first seen |
| t_avail, F, t_rel(f, k − 1) | as above |

- **What it says.** A packet waits for its flow's previous packet at most H,
  counted from the moment the gap in front of it was first seen. The timer
  belongs to the gap, not to the waiting packet: two held packets behind one
  gap share one t_det and are released together, in k order.
- **The ends.**
  - **H = ∞** removes the third term, so the rule is the one above, term for
    term, at every ρ.
  - **H = 0:** p is itself at k_p, so t_det(f_p, k_p) ≤ t_avail(p), the min
    is at most t_avail(p), and t_rel(p) = t_avail(p): every packet is
    released when its own symbol is available.
  - Between them t_rel is continuous and non-decreasing in H (a min and a
    max of continuous terms), and no packet waits longer than H
    (t_rel(p) − t_avail(p) ≤ t_det + H − t_avail ≤ H).
- **A late gap packet.** If p's own symbol becomes available after its gap
  was passed (t_avail(p) > t_det(f_p, k_p) + H), the min is below
  t_avail(p) and p is released at t_avail(p): delivered on arrival, late
  and out of order, never dropped. It is the only packet the rule releases
  out of k order: for packets that were available before their gap was
  passed, F, t_det and the recursion are all non-decreasing in k.
- **The floor term is F.** ADR-0096 decision 3 asks that the H law keep the
  three-knobs floor term (`min(t_detect + H, t_F + H_f)`): a packet given up
  at a finite lifetime must not stall its flow at H = ∞. Here F(s_p)
  already carries every give-up (at ρ < 1 today, and the sender's floor
  once a give-up rule ships), so the floor term is F and the rule needs no
  second one.
- **Delivery stays complete.** H moves only the consumer's release. The
  ACK, the retention store, the decoder floor and the entrance's counter D
  stay per seq (ADR-0096 decision 4), so at ρ = 1 a gap is still resent
  until it is filled, whatever H is.
- **Shape.** One expression; it reads no hint, δ, ρ or path count, and it is
  order 1 in N. The hint reaches it only as the number H, resolved once with
  the other named-point values (`ProtocolHint::named_point`).
- **The gauges** (`[CTLD]`, per receiver and so per direction).
  `flow_frontier` counts packets the frontier released and `flow_early`
  those released ahead of it (by the predecessor or the hold term).
  `flow_ahead` counts packets released while an earlier packet of their flow
  that the hold passed is still missing, and `flow_late` the late gap
  packets (RFC 4737 §3.3's reordered packets: k below the flow's next
  expected). Both are 0 at H = ∞ and ρ = 1 by construction.
- **Cost at H = 0.** A flow's packets reach the consumer in the order their
  symbols become available, so a gap reorders its flow. An inner TCP inside
  a Realtime tunnel then sees reordering at every hole and, at N ≥ 2, at
  every packet a slower path delivers after its flow's successor on a faster
  one. Its loss detection tolerates reordering up to its reordering window
  (RFC 8985 §6.2: min_RTT/4 to start; three duplicate ACKs without RACK,
  RFC 5681 §3.2); beyond it the inner TCP retransmits spuriously and cuts
  its window until DSACK undoes it. That cost is what the Realtime inner-TCP
  stop row measures. Content with its own sequence numbers (RTP, RFC 3550
  §5.1) restores order itself and pays nothing.

### 3.9 The delivery price λ: giving up a resend

The owner's model is two prices and an order dial (2026-12-25): δ prices
delay against throughput, λ prices delivery, and H (Section 3.8.1) prices
order. The correction rate r, the age at which a packet is given up and the
delivered share are results of the three, never declared. λ replaces ρ as
the delivery dial: λ = ∞ is today's ρ = 1, never give up. This subsection
derives the one place λ acts in this version: whether a packet that the
loss law has judged lost is resent or given up.

**The utility.** Copa's form (Section 8.2) gains a delivery term:

```text
   U  =  ln g  −  δ·ln d̄  +  λ·ln σ_dlv
```

| symbol | provenance |
|---|---|
| g | measured: delivered bytes per second of the flow |
| d̄ | measured: the arithmetic mean, over the flow's delivered packets, of each packet's delay from the application's hand-over to the receiver's release (owner, 2026-12-25: arithmetic mean) |
| σ_dlv | measured: the flow's delivered share, delivered packets over packets handed over. A packet given up counts as lost; at a finite lifetime a late packet counts as lost too |
| δ | declared dial, unitless: the percent of throughput one percent of delay is worth (Copa [Copa2018]) |
| λ | declared dial, unitless, λ ∈ [0, ∞]: the percent of throughput one percent more delivered share is worth. Named points (below, "The named points"): Realtime 124, Auto and Bulk ∞; an object's λ is its caller's, default ∞ |

At λ = ∞ a single loss scores −∞, so every machine that can resend must;
that is the ρ = 1 machine. The scorer takes 0·∞ = 0 when σ_dlv = 1, so on
complete delivery U is today's Copa form. The engine never forms that
product (below).

**The per-packet marginal.** Let a flow have n delivered packets. Delivering
one more at delay d, against giving it up, moves ln g and ln σ_dlv by 1/n
each and ln d̄ by (d − d̄)/(n·d̄), to first order:

```text
   ΔU  =  (1/n)·[ 1 + λ − δ·(d − d̄)/d̄ ]        ≥ 0   ⇔   d  ≤  m_λ·d̄ ,     m_λ(δ)  =  1 + (1 + λ)/δ
```

The 1 is the packet's own throughput, gained only if its slot was free; on
a full link with elastic content the resend displaces a fresh packet and
the 1 is spent (an open term, below). The first-order step is the domain
the law is applied in: the decisions it takes must leave d̄ unmoved, so
their share of packets must go to 0. Resends are 0.35–0.57 % of source
symbols on the stored Realtime rows (`docs/results/giveup-rule.md` §4), so they
qualify; a path's first copies (a third of the packets on the soak split)
do not, and applying the same marginal to them latches (both "use the slow
path" and "drop it" are self-consistent for m_λ between 1.54 and 2.05 on the
soak links). So the law judges resends only. First copies and the unsent
backlog stay with placement (Section 5.7) and the entrance (Section 6.9).

**The law.** One source seq s can carry packets of several flows; the seq
is worth resending when the sum of its packets' marginals is, each packet
priced against its own flow (Copa's U is per flow). Divided by 1 + λ > 0,
with μ = 1/(1 + λ):

```text
   give up s   ⇔   G(s)  <  0 ,      G(s)  =  Σ_{f ∈ s, n_f > 0}  (k_f(s)/n_f) · [ 1 − μ·δ·(d_f(s) − d̄_f)/d̄_f ]
   one flow:   give up s   ⇔   d_f(s)  >  m_λ(δ)·d̄_f
```

| symbol | provenance |
|---|---|
| μ | derived, 1/(1 + λ) ∈ [0, 1]; μ = 0 at λ = ∞ by IEEE arithmetic, so no test on ∞ is needed |
| k_f(s) | counted: packets of flow f framed into s (the stamp f of Section 3.8) |
| n_f | counted: packets of f in the estimate d̄_f |
| d̄_f | estimated: Σ d̂₁(u) / n_f over f's first copies u since the session started, cumulative (no window, so no window constant) |
| d̂₁(u) | (t_send1(s_u) − t_read(u)) + ô_{p1}: measured intake wait on the sender's clock, from the entrance's fd-read stamp t_read (Section 6.9) to the first send of u's seq, plus the one-way delay of the first copy's path |
| d_f(s) | (now − t̄_{read,f}(s)) + ô_{p′}: the age of s's flow-f packets (mean of their t_read) at the verdict, plus the one-way delay of the path p′ the resend would take (the loss law's pick) |
| ô_p | SRTT_p − RTprop_p/2: both measured per path; the ½ split of RTprop between directions is declared (three-knobs Q18, recorded debt). A send or verdict with either input unmeasured leaves the term out of (Σ, n), or makes G(s) undefined, which resends |

- **Why first copies only, and why per flow.** First copies are the
  linearisation's domain, and an anchor over resends would ratchet on its
  own late copies. The score reads one flow's delay (the content row); a
  tunnel-wide mean is the download's delay, about twice the probe's on the
  stored Realtime rows (`docs/results/lambda-prereqs.md` §1.3). f is the salted
  bucket (ADR-0096 decision 1): colliding flows share one anchor, as they
  share one entrance queue.
- **The order hold is not in d̂₁.** Exact at H = 0. At an application-set
  H > 0 with finite λ, d̄_f under-reads by the flow's mean hold.
- **No division hazard.** Every term has n_f > 0 and d̄_f > 0 (ô > 0 on a
  measured path). An empty sum is 0, which does not give up (today's
  behaviour for a flow with no estimate yet). Any NaN term makes G(s) NaN,
  and `NaN < 0` is false: an undefined input resends.

**Shape.**
- **Units.** m_λ is a ratio of delays; δ, λ and μ are unitless. The lifetime
  T* = m_λ·d̄_f is seconds and path-relative; it is a result, not a dial.
- **Monotone.** m_λ rises with λ (delivery worth more, resend later) and falls
  with δ (delay worth more, resend sooner): ∂m_λ/∂λ = 1/δ > 0, ∂m_λ/∂δ =
  −(1 + λ)/δ² < 0. G(s) is affine in μ and in δ, so continuous in both.
- **The ends.**
  - λ = ∞: μ = 0, every term is k_f/n_f > 0, G(s) > 0, nothing is ever given
    up. The machine is today's ρ = 1 machine, term for term.
  - λ = 0: m_λ = 1 + 1/δ, the packet's throughput alone (×1.02 at Realtime,
    ×3 at Auto, ×201 at Bulk).
  - δ → 0: m_λ → ∞ for any λ (delay is free; resend). δ → ∞: m_λ → 1 (a resend
    is never as early as the mean).
- **Leverage.** λ moves m_λ by 1/δ: ×200 at Bulk, ×2 at Auto, ×0.02 at
  Realtime. Only Realtime needs a finite value for λ to act.

**The named points** (ADR-0099; `ProtocolHint::named_point`, the one hint
table). Realtime's λ is declared by its meaning: a resend is worth sending
while its copy can still arrive within 3.5× the stream's normal delay, so
m_λ = 3.5 at Realtime's δ = 50:

```text
   m_λ(50)  =  1 + (1 + λ)/50  =  3.5     ⇔     λ_Realtime  =  50·(3.5 − 1) − 1  =  124
```

| point | δ | λ | m_λ | provenance |
|---|---|---|---|---|
| Realtime | 50 | 124 | 3.5 | 3.5 declared by the owner, 2026-12-30; λ derived by the line above |
| Auto | 0.5 | ∞ | ∞ | owner, 2026-12-25 |
| Bulk | 0.005 | ∞ | ∞ | owner, 2026-12-25 |
| an object (perf, the native API) | the hint's | the caller's, default ∞ | | owner, 2026-12-30 |

- **Objects.** The engine takes λ as a number and never reads the traffic
  kind: λ = the caller's declared `delivery_price`, or ∞ (`config::resolve`,
  every caller: perf, the native API, test rigs). The tunnel (`run`) is the
  caller that declares its hint's named point (`config::tunnel_config`), so
  124 reaches tunnel traffic only. λ is per session (one μ per sender), not
  per object: a session that carries objects and a stream prices both at its
  one λ.
- **Where 124 acts.** It lies above the symmetric unqueued band edge
  λ_edge = 2δ − 1 = 99 (below, "Degenerate"), so there a first resend is
  kept; it cuts resends that a standing queue or an outage has made late.
  The sweep that preceded it (`docs/results/lambda-sweep.md`) ran at 124.45;
  124 is measured first in ADR-0099's proof.
- **The wire.** A peer built before ADR-0098 ignores `WindowFloor`, and a
  sender at a finite λ would stall it on the first give-up; the first finite
  named point therefore bumps the wire to v14, which refuses a v13 peer at
  the handshake (ADR-0099 decision 4).

**When the verdict is taken.** Only at the instant the loss law would fire
the resend: at `serve_gaps`, after the seq's live flight has been judged
lost by its own path's test (Section 7.1: the time threshold on that path's
clock, or the packet threshold with three later seqs on that path
delivered; at N = 1 the cooldown and age arm), and after the resend path p′
is picked. Never on a raw gap report: at N = 2 a report from the fast path
would give up a first copy still in flight on the slow one. Because a
resend is fired only after its predecessor's flight was judged lost, every
earlier copy of s was judged too when s is given up (induction over the
copies). The tail sweep and the refresh reports reach the same per-seq
step.

**The tail sweep's walk.** With no delivered seq above it, a lost tail is
named only by the tail sweep, which names the retransmit buffer's first seq.
A seq the verdict gives up leaves the buffer, so one fire walks on:

```text
   a tail-sweep fire walks the retransmit buffer upward from first(), each seq under its own path's
   flight test and the verdict, and stops at the first seq it resends, the first seq whose flight
   is not yet judged lost, the first seq a receiver report has shown delivered, or the end of the buffer
```

The buffer drains by the cumulative ack only, so above a hole it still holds
seqs the receiver has; the sender knows those from the SACK ranges it folds
for the packet threshold (`EvidenceFolded`, Section 7.1), and the walk stops
there (the flight test alone would judge such a seq lost by age and give up
a delivered seq). A tail with a delivered seq above it is named by the
receiver's own gap reports, so it needs no walk past that seq.

`serve_gaps`, the `Timer` batch (`net/sender_phases.rs`). Each fire then gives
up every tail seq already judged lost, so a tail of n lost seqs is given up
within one sweep period of its last flight's judgement, not in n fires. At
λ = ∞ nothing is given up and the walk stops at its first seq: the one-seq
sweep, by arithmetic. It adds no constant; the sweep's clock,
clamp(2·SRTT, 25, 100 ms), stays recorded debt (Section 7.1). Witness:
`sim_delivery_price` `n1_long_lost_tail_is_given_up_within_one_sweep_period`
(598 seqs at λ = 0; before the walk 314 of them were still outstanding after
30 s virtual).

**The verdict set and the floor.** A given-up seq enters the sender's
verdict set V_set and leaves the retransmit buffer; it stays in the sent
store until the cumulative ack passes it (retention by ack only is
unchanged). The sender tells the receiver by a floor:

```text
   F_w  =  min{ s ≥ A_rx : s ∉ V_set }            A_rx = the greatest next_expected the sender has seen acked
```

| rule | form |
|---|---|
| send | `WindowFloor { floor: F_w }` when F_w > A_rx and F_w advances, and again on each ack whose next_expected < F_w |
| repeat | the tail-sweep timer stays armed while the retransmit buffer is non-empty or F_w > A_rx; a fire with F_w > A_rx re-sends the floor |
| skip | a seq in V_set named by a later gap report is skipped at the loop head |
| receiver | next_expected = max(next_expected, F_w): the reorder buffer passes every held seq below F_w in order, then drains what is contiguous above it |
| late copy | a copy of a given-up seq that still arrives is delivered (a late fill), never dropped |

- **Safety.** Every s < F_w is acked or in V_set, and s entered V_set only
  after all its copies sent so far were judged lost on their own paths.
  On FIFO paths with stationary delay that judgment is exact; elsewhere the
  time threshold can fire on a copy still in flight, which then arrives as
  a late fill (gauged below).
- **Liveness.** If any path carries control datagrams, A_rx reaches F_w even
  when every floor before then is lost: the timer repeats it, and each ack
  below it triggers one more. Without the timer term a lost tail that is
  wholly given up would empty the retransmit buffer and the floor would
  never repeat (the ρ < 1 stall of `rec-evict-blocker-unresolved`).
- **A seq floor is enough for per-flow order.** The release law (Section
  3.8.1) takes F(s_p) in its min, so a floor that moves the frontier
  releases every flow's packets behind a given-up seq. The receiver cannot
  know which flow an unreceived seq carried, so a per-flow floor would need
  the sender's (f, k) list on the wire; it is not needed at H = 0, where no
  packet waits on its flow's gap. At H = ∞ with a finite λ (an
  application-set point) a flow's packets behind its own given-up packet
  wait until the frontier passes it, that is until every earlier hole is
  filled or given up: the cross-flow wait ADR-0096 removed returns for
  given-up packets only, bounded by the other holes' resolution.
  `WindowFloor { floor: u64 }` was reserved in v13 (ADR-0096) and gets its
  receive rule here; the wire is v14 since the first finite named point
  (ADR-0099), so no peer that ignores it is accepted.
- **No count on the wire.** The sender knows V_set, so the entrance's
  delivered counter (ADR-0094) can subtract given-up seqs exactly, apart
  from late fills.

**One price for an unrecovered loss.** With λ in U, a hole costs the
cheaper of resending late and giving up:

```text
   c_miss(δ, λ)  =  min( δ·(m_arq − 1),  1 + λ )         m_arq = D_arq/d̄ + 1, measured;  at λ = ∞:  δ·(m_arq − 1)
```

The shipped laws that price a miss do so at λ = ∞, as lateness:
- **t_tail(δ)** (Section 4.1). ζ = δ_auto/δ is exactly c_miss(δ_auto, ∞)/
  c_miss(δ, ∞), since m_arq cancels. At a finite λ the machine charges a
  given-up hole 1 + λ, and t_tail still buys repair against its lateness:
  one-sided (more repair, never less), recorded divergence; base = 10⁻⁵
  stays unprovenanced.
- **w_bw(δ)·r_i in E_i** (Section 5.7). No derivation from U (recorded);
  reads no λ.
- **The request bar** (Section 7.6). Its c_L reads δ alone in code; a gauge,
  not a decision.
- **D(δ) as a give-up age** (Section 5.6). The ρ < 1 seat's give-up, dormant
  at every preset (ADR-0090). λ replaces it: deleted with the seat
  (ADR-0098 change (b), 2026-12-27), so λ is the only decider on a hole.
- Copa's δ and the entrance's q(δ), κ(δ) are queue laws, not loss prices.
  The entrance's drops at a non-responsive flow are share losses with no λ
  price: a gap, recorded, outside this version.

**Degenerate on unqueued paths** (a formula-first finding; ledger
DEGENERATE). On a path with no standing queue a lost packet's first resend
arrives at a geometric constant, d_resend ≈ q + RTT_p + gap + ô_{p′}. The
verdict therefore reads λ only through which paths' resends pass:

```text
   λ_edge(p′)  =  δ·( d_resend(p′)/d̄_f − 1 ) − 1           resends on p′ pass  ⇔  λ ≥ λ_edge(p′)
```

With N paths the outcome is piecewise constant in λ, with N + 1 bands. On a
symmetric unqueued path d_resend = 3·ô, d̄_f = ô and λ_edge = 2δ − 1 = 99 at
Realtime. On the soak links (one-way 20 / 40 ms, a 2 : 1 split, d̄_f ≈ 28 ms
before queueing) the edges are 61.5 (path 0) and about 180 (path 1). Inside
a band λ moves only the age at which a stale resend is cut, and only where
a standing queue or an outage stretches d_f(s). So a λ sweep on unqueued
rows measures band membership, and every λ inside a band is one arm; the
Realtime value goes to the owner as a choice of band, read on rows with a
queue and an outage.

**The λ at which a seq would be given up.** G(s) = A − μ·δ·B with
A = Σ k_f/n_f > 0 and B = Σ (k_f/n_f)·(d_f(s) − d̄_f)/d̄_f, so

```text
   λ*(s)  =  δ·B/A − 1            s is given up  ⇔  λ < λ*(s)          one flow: λ*(s) = δ·(d_f(s)/d̄_f − 1) − 1 = λ_edge
```

and B ≤ 0 (a resend no later than the anchor) gives λ* ≤ −1: never given
up. λ*(s) is computed at every seq that reaches the verdict, at every λ,
λ = ∞ included, and printed (`[GIVEUP-L]`, below). Its distribution over a
row's resends is the measured give-up curve: the share of resends a value λ
gives up is the share with λ*(s) > λ. The bands are its clusters, read with
no tolerance constant. A = 0 (no term of s has an anchor yet) leaves λ*(s)
undefined, as G(s) = 0 there resends.

**Where the closed forms live.** μ(λ), m_λ(δ) and λ*(δ, A, B) are
`raptorpath_math::mu_of`, `give_up_ratio` and `lambda_star_of` (ADR-0076
phase 6), so the engine and the L0 model evaluate one
expression. The sums A, B and G(s) over a seq's terms, the anchor d̄_f and
the verdict set are per-tick decisions, in `raptorpath_core::giveup`.

**Open.**
- **The free-slot 1.** Under a backlog of an application-limited source a
  resend delays every unit behind it (c_slot = δ·W_q/d̄); on a full link
  with elastic content it displaces one. The term only adds give-ups. It is
  gauged (the share of verdicts taken with a non-empty hand-off backlog),
  not closed.
- **Content that resends (inner TCP).** Its σ_dlv stays 1 whatever the
  tunnel does, so λ cannot see it: giving a packet up only moves its
  resend to the inner sender, later, with a window cut. λ at Realtime is
  the owner's statement that Realtime content tolerates loss, and the
  inner-TCP stop row prices it.
- **Objects.** A piece given up from a K-piece object costs about K·(1 + λ),
  so "objects never give up" does not fall out of λ. It is the caller's
  declared λ, default ∞ (owner, 2026-12-30; "The named points", above); a
  per-object λ inside one session is not built.
- **The ½ split in ô** decides at a finite m_λ; it carries the N = 1 and N = 2
  absolute tests of the law (`raptorpath-core/src/giveup.rs`).

**The gauges.** `[GIVEUP]` (sender, `RWM_DIAG`, 1 Hz): per flow f with a
verdict since the last line, the packets given up and the packets a sent
floor has passed; totals of verdict seqs, floors sent and floor repeats.
`[CTLD]` (receiver) gains `floor_rx` (floors that moved next_expected) and
`floor_late` (new data that arrived below next_expected: late fills). All
are 0 at λ = ∞ by construction. `[GIVEUP-L]` (sender, `RWM_DIAG`, 1 Hz):
the tick's give-up curve. Each seq that reached the verdict lands in exactly
one bucket: λ*(s) undefined (`nan`, resent), λ*(s) < 0 (`neg`: given up at
no λ of the dial's domain [0, ∞]), or its exact λ*(s) ≥ 0, listed sorted per
(original path, resend path) and split into kept and given up. A gap entry
the cumulative ack has already passed (with two paths a stale report) has no
shares left, is no resend, and is counted apart (`acked`), out of `judged`
and `nan`; it prints no line of its own. The line also carries the counts
judged and given up and the tick's means of the
k-weighted d_f(s) and d̄_f. The curve "share given up at λ = share with
λ*(s) > λ" needs only the values on [0, ∞], so the line is lossless on the
domain with no bin edge, and the law's self-check (every given-up λ* above
λ, every kept one at or below it) stays checkable. It is the estimator's
executes witness at λ = ∞, the input of the sweep's arm values, and, beside
the content row's own d̄, the gauge of the law-against-score divergence (the
½ split, the SRTT dwell). (It was one line per judged seq until 2026-12-27:
about 183 000 lines, 17 MB, per Auto 100+50 row, a CPU confound.)

**What ρ becomes.** ρ = 1 is λ = ∞. The ρ < 1 seat (the shed with its
1 − ρ budget, D(δ) as a give-up age, the receiver's evicting hold) is
replaced by this law rather than repaired: it was deleted in its own change
(ADR-0098 change (b), 2026-12-27), an identity at every preset (all name
ρ = 1, ADR-0090; the 15 ρ = 1 sim preset traces and the Realtime trace,
run at ρ = 1, are byte-identical across it). `window_reliable` and `--window-reliable` are
startup errors that point to `delivery_price`. Only then could a named point
take a finite λ (ADR-0098 change (c)); Realtime took λ = 124 (ADR-0099). ρ survives in the paper as the
model's retention coordinate (Sections 3.5, 4.10, 5.1, 6.1), not as an
engine input; the L0 model's ρ dial went at step 7 of
`docs/results/viz-lambda-scope.md` (below).

**The model.** The L0 model (`raptorpath-wasm`) takes the same law, not a
copy of it: the verdict, the anchor and the verdict set are
`raptorpath_core::giveup`'s `give_up`, `FlowDelay` and `Verdicts`, the
closed forms `raptorpath_math`'s. It landed with step 7 of
`docs/results/viz-lambda-scope.md`, on the core move (its step 4), and
replaced the model's ρ give-up block (ledger M04, retired). The model holds
one stream, so every seq carries one packet of one flow (k = 1) and the law
is its one-flow form:

```text
   give up s   ⇔   d(s)  >  m_λ(δ)·d̄ ,    d(s) = (now − h_s) + ô_{p′} ,    d̄ = Σ_u ((t_send1(u) − h_u) + ô_{p1(u)}) / n
```

| symbol | binding in the model |
|---|---|
| λ | the constructor's `delivery_price: Option<f64>`; unset takes the hint's named point (Realtime 124, Auto and Bulk ∞; `hint_point`, held to the engine table by `named_points_match_the_engine_table`); NaN or negative is an error (`knobs::validate_delivery_price`), as in the engine's `config::resolve`. No clamp (the ρ dial's `clamp(0.9, 1.0)` went with it) |
| h_s | the seq's hand-over time `h_seq`, the model's t_read |
| ô_p | `knobs::one_way_fwd(SRTT_p, RTprop_p)` per path: the path's believed SRTT, minus half its configured base RTT. Per path, as the law defines ô_{p1} and ô_{p′} (above), not the capacity-weighted aggregate `one_way_s` (now a readout only). f64 in the model; the core takes times in µs, so h_s, ô and now cross as the nearest µs, whose saturation at 0 is bounded as never binding (Section 11.3, the one-way row) |
| p1(u), p′ | the path of u's first send; the resend path `best_correction_path` picks |

- **Where.** The model's resend site, after the P_lost draw (its loss law)
  and the path pick, the same order as `serve_gaps` (above), and before the
  resend budget, so a give-up spends no budget and no slot. A seq given up
  enters `Verdicts` and leaves `lost_pending`; `given_up` counts it. The
  verdict resolves it at the sender: it leaves the resend scan, keeps its
  store slot until the receiver's floor pass is acked (set-point 5), and a
  late copy of it would be discarded at the receiver (unwitnessed: no test
  cell produces one). After the finish the receiver-side drain runs while
  a floor is owed (`Verdicts::floor_owed`), so the V acks complete whatever
  the consumer holds and H stays output only.
- **The floor.** `update_floor` takes F_ann = max(F_ann, `Verdicts::floor()`)
  with A_rx = A_known, the model's cumulative ack view, in place of
  `protected`. With V_set empty (λ = ∞) F_ann = A_known, which is what
  `protected` gave at T = ∞, and the six main goldens did not move. Because
  the verdict resolves what it gives up, the floor passes only resolved
  seqs: every seq is decoded or given up. The commitment that resolved a
  passed hole (`commit_below_floor` and the state only it set) had
  `protected` as its one trigger; a panic placed in it fired on no wasm
  test or visualizer gate, and it was deleted at step 9.
- **T.** λ v1 has no intake scope, and the lifetime T is superseded (owner
  2026-12-30). L2 (`resend_admissible`) and `protected` (with its d(s),
  `trigger_delay`) went at step 7; L1, the dequeue rule with its ack
  timeout R, and L3's within-T readouts went in an identity step after the
  page lost its T slider (step 9; `docs/results/viz-lambda-scope.md` §5
  item 3), with no golden moving. The model has no T. An application-set
  lifetime needs its own derivation with λ first (ADR-0098 decision 8).
- **Readouts.** `get_judged()`, the verdicts taken (the executes witness:
  judged = resends sent + given up + resends the budget braked, at every λ,
  λ = ∞ included), the λ*(s) lists `get_lambda_stars_kept` and
  `get_lambda_stars_given_up`, and the page's give-up curve
  `get_give_up_share_at(λ)`, the share of the run's verdicts that
  `giveup::give_up` gives up at another λ on their own terms (the run held
  fixed), which equals the share with λ*(s) > λ.
- **Tests** (`raptorpath-wasm` `giveup_sim_tests`; `test_visualizer.mjs`
  §4). One-sided continuity at λ = ∞: the run is identical at μ = 0 and at
  μ = 0.98·μ_safe, μ_safe = 1/(1 + max λ*(s)) read off the μ = 0 run's own
  verdicts (0.98 is the ±2 % nudge). The absolute law witness: every give-up
  has λ*(s) > λ and every kept resend λ*(s) ≤ λ, at λ = 0 and at the λ = ∞
  run's median λ*. The N = 1 and N = 2 band edges: λ_edge(p′) is rebuilt
  from the model's logs (d(s) and d̄ in f64, ô_p = RTprop_p/2 on unqueued
  rows) and equals the core's λ*(s) within the µs rounding, and the resend
  flips under a ±2 % μ nudge at the edge. On unqueued stream rows the
  golden cells and the 2-path cell resend (almost) nothing at Realtime and
  Auto (the FEC covers), so the edge rows add the harsh cell
  (ε 0.20, q 0.1, RTT 100 ms).

---

## 4. The Rate Law

### 4.1 From the dial to a tail target

A hint names a point on the δ dial through one quotient
(`net::delta_price`, `scheduler::hint_delta_price`):

```text
   δ(hint)  =  δ_auto / ζ(hint) ,     δ_auto = 0.5 ,   ζ ∈ {0.01 Realtime, 1 Auto, 100 Bulk}
            ∈  {50, 0.5, 0.005}
```

`δ_auto = 0.5` is Copa's default latency price [Copa2018]; ζ is the hint's
single declared price ratio (a late symbol costs 100× more at Realtime and
100× less at Bulk than at Auto). `RWM_DELTA` replaces the map with a number
so a run can sit between the presets; nothing downstream reads the hint
itself.

The tail target the rate law protects is

```text
   t_tail(δ)  =  clamp( base · ζ(δ) ,  10⁻⁹ ,  0.1 ) ,     ζ(δ) = δ_auto/δ ,   base = 10⁻⁵
```

(`FecRateController::new_with_toggles`; `base` is `target_tail_loss`,
default 10⁻⁵, 10⁻⁴ and 10⁻⁶ in the Home and Datacenter profiles). At the
three presets `t_tail` is 10⁻⁷, 10⁻⁵ and 10⁻³.

### 4.2 The closed form r*

**Setup.** A window of W source symbols carries rW repairs. Loss count K in
the window is approximately Normal(Wε, Wε(1−ε)σ²_burst); surviving repairs
are approximately Normal(rW(1−ε), rWε(1−ε)). FEC recovers the window iff
surviving repairs ≥ K, so

```text
   P_fec(r)  =  Φ( √W · (r(1−ε) − ε) / √(ε(1−ε)(r + σ²_burst)) )
```

At the information-theoretic minimum r = ε/(1−ε) this is exactly ½.

**The constraint.** A symbol is late only if it was lost, so the per-window
constraint that meets tail target t_tail is `P(repairs < K) ≤ t_tail/ε`.
Inverting P_fec to first order (dropping r from the variance, r ≪ σ²_burst):

```text
   r*  =  max( 0 ,  ε̂/(1−ε̂)  +  z · √( ε̂·σ²_burst / (W·(1−ε̂)) ) ) ,     z = Φ⁻¹(1 − t_tail/ε̂)
```

`raptorpath_math::compute_r_star_with_z`, composed in
`raptorpath_math::controller_rate` (Section 4.4), which adds the codec term
of Section 3.6 when the core term is positive.

| term | provenance |
|---|---|
| ε̂/(1−ε̂) | derived: the erasure-channel minimum [Shannon1948], including the geometric chain of lost corrections |
| z | derived from t_tail/ε̂; t_tail from the dial (Section 4.1) |
| σ²_burst | derived from the GE estimate (Section 2.4) |
| W | derived, `derive_window` (Section 4.8), clamped [16, 512] and by the sender's `MAX_WINDOW_SIZE = 200` |
| max(0, ·) | physical floor: a repair count cannot be negative |

**Continuity.** The quantile is taken at 1 − t_tail/ε̂. As the channel
improves toward the target (ε̂ → t_tail), z falls through zero, r* drops
below the IT minimum and reaches 0 continuously: pure ARQ meets the target.
There is no cutoff between "heavy FEC" and "pure ARQ".

**Worked values** (W = 50):

| channel | t_tail = 10⁻² | 10⁻⁴ | 10⁻⁶ |
|---|---|---|---|
| DC (ε = 0.1 %, σ² = 3.0) | 0 | 1.1 % | 2.5 % |
| WiFi (2.5 %, 2.9) | 3.5 % | 12.8 % | 17.8 % |
| Satellite (9 %, 5.1) | 22.2 % | 40.6 % | 52.5 % |

The margin responds to t_tail/ε, not to t_tail alone: the same target needs
no FEC on a clean link and a 12 % margin on a satellite link.

**Known limitation.** The model inflates the variance of K but treats
repair survival as independent. A burst that inflates K also kills
interleaved repairs, so Var(K − C) is wider and the closed form
under-provisions on bursty channels by roughly 30–50 % of itself. The exact
transfer-matrix computation (Section 4.7) and the measured-tail term
(Section 4.3) correct this.

### 4.3 Burst-tail provisioning

**The failure statistic.** A window of W sources and R = rW repairs spans
N = W + R wire slots. If K slots are lost, x of them repairs, the window
fails iff K − x > R − x, i.e. iff K > R: a loss that hits a repair removes
one loss and one repair. The per-window failure probability is therefore
exactly the upper tail of the window loss mass, which already contains burst
length, clustering and loss/repair correlation.

**Measurement.** The receiver bins loss observations into blocks of
w₀ = 64 wire slots and, with decayed counters, tracks for span lengths
m = 1…8 blocks: `p_nz(m) = P(J_m ≥ 1)`, and the conditional first and second
moments of the loss mass J_m. Each conditional tail is extended with a
discrete Weibull, `S(t) = θ^(t^k)`, fitted by midpoint-corrected moment
matching; k = 1 is exactly the geometric (GE) law, k < 1 is the heavy tail
real fades show.

**The corrected rate.**

```text
   F(r)      =  (1−f)·T_lo(R) + f·T_hi(R) ,     T_m(R) = p_nz(m)·S_m(R/s)
   r*_mass   =  min{ r ∈ [0, 2] :  F(r) ≤ t_tail/ε̂ }
   r*        =  max( r*_closed , r*_mass )
```

`raptorpath_math::r_star_mass`, `MassStats`; gate `RWM_RSTAR_TAIL`, default
on. The tails are read at the window's own scale x = N/w₀, interpolating
between bracketing spans; beyond eight blocks a union bound chunks the
window. `s = ε̂_now / ε_mass` rescales the long-memory tail shape to the
current BOCD level, so the term follows regime changes at estimator speed.
The term is inert until 30 nonzero-mass blocks have been observed, is zero
whenever the measured tail already meets the target at r = 0, and when even
r = 2 cannot meet it the solver returns the ceiling: the contract is
declared infeasible in-window rather than silently missed.

| validation | result |
|---|---|
| heavy-tail semi-Markov channel (k = 0.5, ε = 12.5 %, W = 50) | closed form r* = 0.486 misses 5.1×; corrected r* = 1.268 hits 0.99× |
| GE draws, WiFi / LTE / Sat | corrected r* 0.137 / 0.239 / 0.434 against the exact optimum 0.130 / 0.230 / 0.390 |
| five real cellular traces, feasible cells | worst delivered residual 2.88× → 1.41× the target |

(`raptorpath-math/tests/rstar_tail_validation.rs`.) The residual above 1× is
non-stationarity.

### 4.4 The composed rate

The function the engine evaluates, `raptorpath_math::controller_rate`,
combines the closed form with two further provisioning terms and a
saturation cap:

```text
   r_core   =  max(0, ε̂/(1−ε̂) + z·√(ε̂·σ²_burst/(W(1−ε̂))))  +  ε_codec,eff·1{core > 0}
   r_burst  =  ( B̂ / T_rtt ) · (1 − t_eff/ε̂)⁺ ,        T_rtt = RTT·throughput / symbol_size
   r_mass   =  Section 4.3 (when RWM_RSTAR_TAIL and the mass statistics are valid)

   r        =  clamp( soft_sat( max(r_core, r_burst, r_mass) , r_sat ) ,  0 ,  r_max )
```

* ε̂ is the 95 % BOCD predictive upper quantile of the **worst-loss active
  path**, not a point estimate.
* `r_burst` provisions one mean burst B̂ per round trip of symbols, scaled by
  the fraction of losses the target requires FEC to cover. It needs a valid
  GE estimate and a throughput sample.
* `r_sat = argmin_{r ∈ [0.01, 1]} (1 − P_fec)·1.5·SRTT + B̂·t_sym·(1+r)/(r(1−ε))
  + ½·(1+r)·W·t_sym` is the p99 knee past which extra repairs displace source
  and stretch recovery faster than the shrinking FEC-miss cost pays back
  (grid step 0.005). `soft_sat(x, r_sat) = r_sat − s·softplus((r_sat − x)/s)`,
  s = 0.1·r_sat, eases toward the knee without a kink and never adds FEC.
* `r_max = max_overhead`, 0.5 by default.
* An inner-feedback floor for TCP-in-tunnel payloads enters the max with
  weight 0 by default (measured completion-neutral at c2 and −28 % at c3).

The kernel `compute_r_star_with_z` carries absolute pins against the worked
values of Section 4.2; the composed function carries continuity and
ordinal tests and one loose band against the exact DP (Section 4.7).

**t_sym, the send slot time (T-send, built default-off).** r_sat's two
t_sym terms count wire slots of the path's send process: B̂ surviving
repairs at a repair share r/(1+r) of the slots, and W source symbols
diluted by (1+r). Sentence: *t_sym is the mean time one symbol occupies in
path i's send process, read over the horizon the send-rate anchor already
uses.* Shipped, t_sym = s / x̂ with x̂ the report task's send rate: the
`symbols_sent` difference over the 2 s report tick, seeded on the first
tick and folded into an α = 0.125 EWMA from zero. It is 0 until the second
tick, and r_sat reads its no-cap value 1.0 until then (about 3.5 s on the
VM's 0.25 s ticks), while the anchor term sits at its 0.5 cap on most
start-up ticks (`docs/derivations/gate-realtime-goodput.md` §3.3, defect
D2). T-send reads the same counter over the A* anchor's horizon:

```text
   t_sym  =  1 / x̂_send,i(t)

   x̂_send,i(t)  =  Σ_{b ∈ B_i(t)} c_b  /  Σ_{b ∈ B_i(t)} Δt_b        once Σ Δt_b ≥ H_a/4
   B_i(t)       =  path i's closed send buckets with close time in (t − H_a, t]
   H_a            =  clamp( 8·SRTT , 0.5 s , 10 s )
```

| symbol | provenance |
|---|---|
| t_sym | s per symbol; the quantity r_sat's tail_rec and tail_svc multiply (this section) |
| c_b | measured: path i's `symbols_sent` (source, repair and retransmissions: the counter the report feed differences), differenced at each ack of path i and summed per bucket |
| Δt_b | measured: the bucket's span on the engine clock; bucket ≈ SRTT/2, clamp [5, 250] ms (`SendRateAnchor`, Section 5.3; declared) |
| H_a | the A* anchor's window (Section 5.3): 8·SRTT declared, the clamp [0.5 s, 10 s] declared without provenance; bind gauge `[SPAN] tsend=…/h…/s…` |
| H_a/4 | declared: the anchor's mean warm gate (`SendRateAnchor::mean_rate`); a shorter mean is weighted by start-up bursts |
| SRTT | E01, the loss estimator's smoothed RTT |
| i | the path whose estimator the rate law reads (the worst-ε channel path) |

* **Mean, not max.** tail_rec and tail_svc sum slot times over B̂ and W
  symbols, which is the count times the mean slot time. The A* anchor's
  statistic is the windowed max of the same buckets (a peak send rate); it
  would read a shorter t_sym than the send process holds. T-send reuses
  the anchor's horizon, bucket and clock-gap quarantine, not its statistic.
* **Before warm and through idle.** Until Σ Δt_b ≥ H_a/4 the law reads the
  shipped EWMA (0 at start-up: no cap, as today). After that x̂ holds its
  last value whenever the window has no valid mean (an idle gap longer than
  H_a, a clock-gap quarantine), as the report feed holds through idle (it
  feeds only while sending), so a resume never returns to the no-cap value.
* **Shape.** Units: Σc/ΣΔt is symbols per second, t_sym seconds per symbol,
  and both r_sat terms are seconds. Monotone: t_sym falls as x̂ rises;
  r_sat is non-increasing in t_sym (grid sweep, ε̂ = 0.1, σ² = 3, SRTT
  20 ms, W = 128: 0.335, 0.300, 0.265, 0.225, 0.195 at t_sym = 1 µs, 10 µs,
  0.1 ms, 1 ms, 10 ms). Where P_fec has reached 1 at the argmin, t_sym
  factors out of both remaining terms and r_sat = √(B̂/(c·(1−ε̂)·W)) on
  the grid whatever its value; the sweep reaches that regime at ε̂ ≤ 0.03
  with σ² = 3, but on the sim's c2 cell the engine's `rsat` ranges
  0.13–0.84 at W = 201, so its live inputs are not always there and the
  value of t_sym is not shown to be irrelevant. N = 1: one meter, as today
  one EWMA. N = 2: each path's meter counts only its own sends and is fed
  on that path's acks, so the law reads the worst-ε path's own x̂ and a
  change of worst path reads a meter that was fed all along; a path that
  has never sent reads the EWMA, as today (the meter is pinned at N = 2;
  the wiring has no two-path witness yet). δ and ρ: no input, no branch;
  H_a reads SRTT only.
* **Warm time.** The mean is valid once closed buckets span H_a/4: about
  SRTT + 125 ms while 8·SRTT ≤ 0.5 s, and about 3·SRTT beyond (at a
  600 ms SRTT, about 2 s). Against the shipped two report ticks (4 s), it is
  earlier at every SRTT below about 1.3 s.
* **Readers that move and that do not.** Only the `t_sym` of the rate
  inputs moves (r_sat, and the inner-feedback floor, weight 0 by default).
  `t_symbols` (r_burst's T_rtt), `derive_window`, `effective_goodput`, the
  `throughput_bps` stores, the PathReport field and the A* fallback with the
  anchor off keep the EWMA: r_burst and W* keep the same cold start (open,
  `docs/derivations/rate-startup-tsend.md` §6).
* **Status.** Built behind `RWM_RATE_TSEND` (default off) and compiled only
  with `test-seams`: the release binary is unchanged. Shipping it is a
  `binid: expected-change` with its own off-Bulk guard (it changes main on
  every arm).

### 4.5 The rate mix r(β)

Bulk's contract is "late is fine" mid-stream: a loss recovered one RTT late
costs a bulk transfer nothing because recovery overlaps ongoing sends. The
late-is-fine law sets the effective tail target to the channel itself,
weighted by completion exposure χ (Section 4.6):

```text
   t_eff,bulk  =  ε̂ + (t_end − ε̂)·χ ,      t_end = BULK_TAIL_BUDGET = 0.05
```

At χ = 0, t_eff = ε̂, so z = Φ⁻¹(0) = −∞ and r* = 0 identically, whatever the
estimator's uncertainty.

The engine used to select this law with a hint equality
(`bulk_late_is_fine = hint == Bulk`), a mode switch on the rate leg of the
triangle. It now computes both laws and blends them by the dial:

```text
   r(β)  =  (1 − β)·r_anchor  +  β·r_late-is-fine

   β(δ)  =  clamp( (log₁₀δ_auto − log₁₀δ) / (log₁₀δ_auto − log₁₀δ_bulk) ,  0 ,  1 ) ,   δ_bulk = 0.005
```

`FecRateController::compute_repair_rate` (`control/fec_rate.rs`) builds one
`RateInputs`, evaluates `raptorpath_math::controller_rate` twice (anchor
target t_tail, and the late-is-fine target), and blends them with
`β = raptorpath_math::bulkness_of_delta(δ)`, resolved once at construction.
There is no `if β == 0` fast path; that would be the mode switch again.

**Exactness at the presets.** β(0.5) = 0/(a−b) = 0 exactly, β(0.005) =
(a−b)/(a−b) = 1 exactly, β(50) clamps to 0 exactly, so the three shipped
presets are byte-identical to the former per-hint laws (pinned by
`the_rate_mix_is_byte_identical_at_the_presets`). The mix identities
`1·a + 0·b = a` hold bit-exactly because `controller_rate` clamps both
terms to [0, max_overhead] and they are finite.

**No step between presets.** Just off the Bulk point

```text
   | r(β(δ)) − r_bulk |  ≤  (1 − β(δ))·max_overhead  →  0   as  δ → δ_bulk
```

(`the_rate_does_not_step_across_the_bulk_preset_or_anywhere_on_the_dial`).
The same law, with the same continuity gate, is the visualizer's
(`raptorpath-wasm`, `test_continuum_one_law_across_the_dial`).

`set_bulk_pure_arq(false)` is read as β := 0, so the ablation remains
meaningful.

### 4.6 Completion exposure χ

What distinguishes a loss that costs completion time from one that does not
is whether its ARQ round can still hide behind remaining sends:

```text
   χ(T_rem)  =  Φ̄( (T_rem − 1.5·SRTT) / σ_arq ) ,      σ_arq = max(4·RTTVAR, SRTT/4)
```

`raptorpath_math::completion_exposure`. Mid-stream χ = 0; over the final
~1.5 SRTT it rises smoothly to 1. The one-shot end-of-stream repair burst is
the σ_arq → 0 limit of this ramp. In the simulator the glide cut completion
599 → 562 ticks and excess overhead 5.99 % → 0.04 % at ε = 0.05 relative to
the earlier `min(0.1, ε̂)` Bulk mapping.

**Status.** A tunnel is an endless stream with no known T_rem, so χ = 0 on
the tunnel path (`completion_feed: None`, `config.rs`). Only a driver that
knows the transfer size sets it (the perf client under
`RWM_COMPLETION_EXPOSURE`). The constants 1.5, 4, 1/4 and
`BULK_TAIL_BUDGET = 0.05` are unprovenanced (Section 11.2).

The χ term is degenerate in the shipped engine, since no driver knows T_rem: the perf feed
(`RWM_COMPLETION_EXPOSURE`, `net::CompletionFeed`) is removed and archived at tag
`archive/RWM_COMPLETION_EXPOSURE`, and the term stays here as the model of an object-aware sender
(ledger row R05).

T_rem is estimated from the feed itself (`net::CompletionFeed`):

```text
   T_rem  =  remaining / drain ,   drain = admitted bytes / time since the object began
```

`remaining` is the object's bytes the sender has not yet admitted into its
send path (decremented at the intake read that store headroom and pacing
gate), and `drain` is measured, aggregate over paths. `remaining = 0` is
T_rem = 0; bytes left with none admitted is an unknown T_rem, priced as ∞
(χ = 0). The first wiring divided by one path's estimator throughput, which
the 2 s report task first feeds ~4 s after start, and decremented at the
driver's hand-off into an 8192-chunk queue; both held χ at 0 on short
objects (`chi_reachability`).

### 4.7 Exact P_fec

Walking the GE chain across the interleaved wire sequence captures burst-
correlated losses, burst-correlated repair erasures and their negative
correlation exactly. With deficit D = source losses − surviving repairs and
`f_i(x, d)` the probability of chain state x and deficit d after slot i:

```text
   f₀(G, 0) = p_bg/(p_gb+p_bg) ,   f₀(B, 0) = p_gb/(p_gb+p_bg)
   d' = d + 1  if slot is source and x' = B
   d' = d − 1  if slot is repair and x' = G
   P_fec  =  1 − Σ_{d>0} Σ_x f_N(x, d)
```

O(W²) work (≈ 6 000 operations at W = 50). `p_fec_exact`,
`compute_r_star_exact` in `raptorpath-math`. On a memoryless channel it
reproduces the binomial reference to machine precision; against Monte Carlo
it agrees to sampling error where the normal form errs by 1–2 %. At
t_tail/ε = 10⁻² and W = 50 the exact r* is 0.170 / 0.270 / 0.450 for
WiFi / LTE / Satellite against the closed form's 0.116 / 0.193 / 0.334.

### 4.8 Choosing W

W pulls three ways: the margin falls as W^(−½) (favours large W), recovery
latency grows as W/send_rate (favours small W), and a mean burst must fit
(a floor). The derived window is

```text
   W_over  =  z²·σ²_burst·(1−ε) / (ε·α²) ,     α = 0.25       margin ≤ α × IT floor
   W_lat   =  budget · send_rate                              recovery ≤ budget
   W_bur   =  B / (ε·(1−ε)) ,   B = (σ²_burst + 1)/2          absorb a mean burst
   W*      =  clamp( W_over , min(W_bur, W_lat) , W_lat )  then clamp to [16, 512]
```

`raptorpath_math::derive_window`, read by the sender and the visualizer.
`clamp`, `min` and `max` are continuous, so W* is continuous in every input.
At loose targets (z ≤ 0) W collapses to the burst floor; at tight targets it
rides the latency ceiling. The fraction α = 0.25 and the [16, 512] bounds are
unprovenanced. The sender further caps W at `MAX_WINDOW_SIZE = 200`, which
is below the multipath lower bound of Section 5.5 at the heterogeneous cell.

Worked values, with per-hint target and latency budget (Bulk 10⁻², 2 RTT;
Auto 10⁻⁴, 1 RTT; Realtime 10⁻⁶, ½ RTT):

| channel | hint | W* | r*(W*) | r*(64) | binding term |
|---|---|---|---|---|---|
| DC (ε = 0.1 %, RTT 1 ms, 100 k sym/s) | Bulk | 200 | 0.0 % | 0.0 % | latency |
| | Auto | 100 | 0.8 % | 1.0 % | latency |
| | Realtime | 50 | 2.5 % | 2.2 % | latency |
| WiFi (2.5 %, 13 ms, 10 k sym/s) | Bulk | 120 | 3.2 % | 3.4 % | overhead knee |
| | Auto | 130 | 9.0 % | 11.8 % | latency |
| | Realtime | 65 | 16.1 % | 16.2 % | latency |
| Satellite (9 %, 210 ms, 2 k sym/s) | Bulk | 512 | 13.7 % | 20.6 % | W bound |
| | Auto | 429 | 20.3 % | 36.8 % | latency |
| | Realtime | 214 | 30.3 % | 47.2 % | latency |

The saving is largest where the 1/√W margin is fattest: on satellite the
derived window nearly halves the fixed-64 overhead at Auto.

### 4.9 Where the machine sits: the corner r* = 0

At the Bulk point β = 1 and, on the tunnel, χ = 0, so t_eff = ε̂, z = −∞, and
the burst and mass terms vanish with the required-FEC fraction:

```text
   r*(Bulk, χ = 0)  =  0      identically
```

(`test_bulk_pure_arq_zero_steady_state_rate`). The coded symbols on the
Bulk wire are the reactive plane's repairs, not proactive FEC.

**The implied proactive price.** r* is a constrained minimum, so it has a
shadow price. Writing the proactive decision as one loss per source symbol
in Copa's currency (a bandwidth fraction enters linearly, a delay as δ·Δd/d):

```text
   L_pro(r; δ, χ)  =  r  +  δ·χ·ε̂·(1 − P_fec(r))·D_arq / d
```

and using `∂z_f/∂r = 1/S`, `S = √(ε̂·σ²_burst/(W(1−ε̂)))`, the stationarity
condition is `φ(z_f(r*)) = S·d / (δ·χ·ε̂·D_arq)`. Since φ ≤ φ(0) = 1/√(2π),
an interior r* > 0 exists only if

```text
   δ·χ  ≥  δ_exit  =  √(2π) · S · d / ( ε̂ · D_arq )
```

| symbol | provenance |
|---|---|
| S | derived from ε̂, σ²_burst, W |
| ε̂ | measured; two readings differ 3–5× (channel versus estimator, Section 2.6) |
| D_arq | measured ARQ resolution delay |
| d | Copa's delay normaliser; not echoed by any gauge |
| √(2π) | 1/φ(0) |

S at the simulator's reference window W = 64, with both readings of ε̂ and
three readings of D_arq/d (Copa's operating delay ≈ 1.03; a propagation-scale
reference ≈ 2.2; the measured repair delivery delay):

| leg / cell | ε̂ | S | δ_exit at D_arq/d = 1.03 | at 2.2 | at measured |
|---|---|---|---|---|---|
| c2, channel ε | 0.0253 | 0.0343 | 3.30 | 1.54 | 0.036 |
| c3, channel ε | 0.0476 | 0.0542 | 2.77 | 1.30 | 0.117 |
| c7 worst leg, estimator ε̂ | 0.0056 | 0.0160 | 6.94 | 3.25 | 0.076 |
| c8 worst leg, estimator ε̂ | 0.0184 | 0.0332 | 4.39 | 2.06 | 0.186 |

So δ_exit ∈ [0.032, 6.94] over every admissible reading. At χ ≤ 1:

* **Bulk (δ = 0.005) is a corner under every reading**, unreachable by
  6.4× to 1 388×. r > 0 at Bulk is not under-funded; it is over-priced.
* **Auto (δ = 0.5) is undecided**: interior if d is the repair delivery
  delay, a corner if d is Copa's operating delay. One gauge field decides it.
* **Realtime (δ = 50)** is interior over the last one to three σ_arq of a
  finite stream under every reading.

`δ_exit` is not implemented in the engine; it is a model statement that
makes the anchor law's answer falsifiable. The anchor law reaches r* = 0 at
Bulk because its target equals the estimate (it has no derivative in δ);
the price form reaches it because δ·χ < δ_exit (and names the point where the
answer would flip).

**Measured.** The r > 0 battery (Section 9.8, merged at `91895dd`) funded
proactive coding at the lossy single-path cell and found it slower, with
decode-resolved holes slower than retransmit-resolved ones, and the control
confirmed at the corner.

### 4.10 Reliability below one: the three-variable problem

At ρ < 1 the taper is truncated at a give-up age T_cut:

```text
   τ(t) = A·(1−p_bg)^t  for t ≤ T_cut ,   r  =  A·(1 − (1−p_bg)^(T_cut+1)) / p_bg
```

Any two of (t_tail, ρ, r) determine the third:

* **(t_tail, ρ) → r.** Find T_cut from ρ by bisection on the monotone
  recovery probability `1 − ε·(1 − P_fec)·(1 − P_arq(T_cut))`, find A from the
  tail constraint, then r = A·(1 − (1−p_bg)^(T_cut+1))/p_bg. At ρ = 1, T_cut = ∞ and
  this is Section 4.2's r*.
* **(r, ρ) → t_tail.** `t = ε·(1 − P_fec(r))·P_arq(ρ)/ρ`.
* **(r, t_tail) → ρ.** With F = ε(1 − P_fec), the implied lateness
  `1 − (1 − F)/ρ` is increasing in ρ, so bisection finds the largest ρ whose
  lateness fits the budget.

Examples at WiFi loss (ε = 2.5 %, W = 50, σ² = 2.9): a VoIP stream with a
150 ms budget and r = 5 % gets P_fec ≈ 0.73 and one ARQ round inside the
budget, so ρ(150 ms) ≈ 99.98 %, limited by double losses rather than by the
correction budget. A 33 ms video frame deadline is below one ARQ round, so
recovery must be FEC and r* lands between the Auto and Realtime rows of
Section 4.2 (13–18 %).

In the engine ρ is not an input: the evicting ρ < 1 seat, which no preset
defaulted to since ADR-0090, is deleted (ADR-0098 change (b)), and T_cut is
not a runtime input. ρ and T_cut stay model quantities; the engine's give-up
is the delivery price λ (Section 3.9).

### 4.11 The deadline-constrained multipath rate

With several paths, a symbol's delay decomposes as

```text
   T_delay  =  d_i  +  R_recover  +  L_reorder
   R_recover = 0 if delivered or FEC-covered, 1.5·RTT_i if ARQ-recovered
```

where L_reorder is the resequencing wait of in-order delivery. With deadline
D split as D = H_r + D_fec (H_r the reorder share), the eligible set is
`E = {i : d_i − d_min ≤ H_r}` and, to first order,

```text
   P(late)  ≈  Σᵢ (gᵢ/Σg) · [ 1{dᵢ − d_min > H_r}
                              + 1{dᵢ − d_min ≤ H_r} · εᵢ(1 − P_fec,i(r)) · 1{dᵢ + 1.5·RTTᵢ > D} ]
```

For fixed H_r, P(late) is strictly decreasing and continuous in r, so the
feasible set is an upper interval and the minimal-overhead r is its boundary
point (the KKT multiplier on the tail constraint is positive). With each path
keeping its own losses under budget:

```text
   r*_unified  =  max_{i ∈ E}  [ εᵢ/(1−εᵢ)  +  z_{tᵢ/εᵢ}·√( εᵢσ²ᵢ / (W(1−εᵢ)) ) ]
```

**N = 1 reduction.** With one path d₁ = d_min, the reorder term vanishes for
every H_r ≥ 0, P(late) = ε(1 − P_fec), and r*_unified is exactly Section 4.2's
r*. H_r → ∞ is the out-of-order corner; ordering is a delivery policy that adds
or removes L_reorder. A temporal oracle
(`raptorpath-math/tests/temporal_oracle.rs`, part 4, up to 1.2 M symbols)
confirms the reduction, the reorder term (a slow-path share of 0.25 measured
as 0.258 of symbols late when H_r < skew, 0.0025 when H_r ≥ skew) and the
monotonicities; the closed form needs about 1.5× r* to reach the target, the
Gaussian-tail gap Section 4.7 corrects. This law is a model statement: the
engine computes r* on the worst-loss path (Section 4.4) and does not evaluate
E.

### 4.12 Proactive and reactive planes at one price

The proactive and reactive planes spend the same bandwidth against the same
latency. A reactive clock `W(α) = SRTT + k(α)·σ` with false-alarm budget α has,
per source symbol,

```text
   L_react(α)  =  ν·α·(1 + h/T_pay)  +  δ·p·k(α)·σ / d ,     k(α) = √((1−α)/α)
```

with ν the fire rate per delivered symbol, p the realised loss and h the
repair header. Equating its implied price with the shadow price of r*
(Section 4.9) gives the consistency condition

```text
   α^{3/2}·(1 − α)^{1/2}   =   p·σ·G(u) / ( 2·ν·D_arq·(1 − ε̂) )     interior r* > 0
   α^{3/2}·(1 − α)^{1/2}   ≤   p·σ·G(u) / ( 2·ν·D_arq·(1 − ε̂) )     corner r* = 0

   G(u)  =  √(2π)·e^{u/2}/√u ,     u  =  W·ε̂ / ((1 − ε̂)·σ²_burst)
```

The header ratio and Copa's normaliser d cancel, because each appears once in
each leg; δ cancels too, so the condition does not depend on the latency
price. G is minimised at u = 1 (G(1) = √(2πe) = 4.13), so the un-echoed
inputs W and ε̂ can only loosen the bound. The left side peaks at
3√3/16 = 0.325 at α = 0.75, so a right-hand side above 0.325 imposes no
bound. At the shipped corner (Bulk, χ = 0) the condition is the inequality: an
upper bound on the reactive false-alarm budget. Its dominant error term is
σ, which Section 7.4 shows the tree cannot yet estimate stably.

### 4.13 The feedback leg: degree-of-freedom accounting

The rate law above is open loop. It sizes protection from a channel model
(Section 4.2) and spends it per source symbol (`TaperBudget`, Section 3.3).
The reactive plane answers holes on its own books (Section 7.1). Neither
plane counts what the other already has in flight or what the decoder
already holds. FlEC [Michel2023] and AC-RLNC [Cohen2020, Cohen2020mp] close
this loop by counting degrees of freedom (DoF). This section writes their
rule on the dial. **It is a model statement; the plain window does not
implement it** (Section 11.3, status §39).

**What already exists.** The premise "the FEC half has no feedback leg" is
only partly true:

- The generation seat (Section 5.8) already runs the AC-RLNC loop. The
  receiver's `GenerationDeficit` carries `K_g − rank_g`. The sender emits
  that deficit minus what it sent since the last report (`gen_want`,
  RTT-spaced).
- The v8 `RepairRequest (a, m, k)` carries the decoder's rank deficit
  `k = holes − pivots` over a span. Today only the refuted request law of
  Section 7.6 sends it.
- On the plain window the reactive plane is already FlEC's bulk rule. One
  copy answers each ripe hole, and the per-sequence cooldown stands in for
  "a correction for this hole is in flight".

What is missing is one ledger across the two planes.

**FlEC's rule in difference form.** FlEC [Michel2023, Algorithm 1] makes a
decision at every free congestion-window slot. It sends a repair iff
`r̂ − md/ad < ds()`, where:

- `r̂ = 1 − l̂` is the receive rate, not a loss estimate;
- `md` is the missing DoF in the coding window, which grows only when QUIC's
  loss detection marks a packet lost;
- `ad` is the in-flight repairs that protect the window;
- `ds()` is a policy function.

Multiplying by ad > 0 gives `md − (1 − l̂ − ds)·ad > 0`. This form also
covers ad = 0, so no quotient is needed. Two named points follow:

- Bulk, `ds = −l̂`: `md > ad`. This is selective-repeat ARQ in coded form.
- AC-RLNC, `ds = c·l̂`: insures in-flight corrections against their own
  loss at a declared constant c.

FlEC's last-flight protection is a second hook, `FECPattern()`. It fires
once all application data has been sent, not through ds.

**The ledger.** Write one rule: a count over live corrections, plus the
existing a-priori bank.

```text
   Ω  =  Σ_c ( k_c − a_c )⁺   +   B_tp

   B_tp  ←  min( B_tp + r(β) ,  max(r(β)·W, 1) )   per source symbol or copy sent
   B_tp  ←  B_tp − 1                               per proactive repair sent

   k_c   =  u_c − R_c        missing DoF of decoder component c: unknown columns
                             minus coded rows held over them
   a_c   =  live corrections (copies and repairs) whose span meets component c
   r(β)  =  the composed, blended rate of Section 4.5 (clamped to [0, r_max], finite)
   live  =  sent, and neither reflected by a report (acked or SACKed, the
            exact signal) nor older than its own path's time threshold
            9/8·max(SRTT_p, EWMA_p) (Section 7.1, mp_time_threshold_split)
```

B_tp is the shipped `TaperBudget` bank together with the repair debt it
grants into (Section 3.3). The two lines above are its schematic; the
shipped re-timing, spare cap and window expiry apply unchanged. The one
change is that a copy accrues r(β) exactly as a source does. A bank is needed because a stateless count
over the live set, `(r·n_live − p)⁺`, loses every fraction r·n_live < 1
when the symbols age out. At r = 0.01 on a 94-symbol live set it would
never emit.

Emission follows the debt loop that exists today: a correction takes the
next slot while Ω ≥ 1.

- B_tp keeps the spare-capacity cap and the one-repair-per-source pacing of
  Section 3.3, and the taper still re-times it.
- The first term keeps the reactive plane's budget and per-path detection.
  §3.4's localisation rule still decides between a copy and a repair.
- A component is a maximal set of unknowns that coded rows connect. A hole
  that no row touches is its own component, and for it `k_c = 1`.
- A live proactive repair whose span meets a reported component counts in
  that component's a_c. This is the coupling between the planes.

| symbol | provenance |
|---|---|
| u_c, R_c | measured by the receiver: the unified decoder's unknown columns and RREF rows (Section 5.2), reported per component as `RepairRequest (a, m, k_c)` at the gap-report cadence, as a report, not as a request authority |
| a_c | the sender's own state: `nack_retx_at`, the repair spans it emitted, the acks |
| B_tp | the sender's `TaperBudget`, unchanged except that copies accrue |
| live | the exact reflection signal, else the shipped per-path threshold on the correction's own flight |
| r(β) | Section 4.5, unchanged |
| (·)⁺ | a correction count cannot be negative |

**Anchors** (each is a red-first test, status §39):

1. *Bulk corner.* At β = 1 and χ = 0, r(β) = 0, so B_tp = 0 and
   `Ω = Σ_c (k_c − a_c)⁺`. That is one live correction per detected,
   uncovered missing DoF, and it is finite. The z = −∞ of Section 4.5 cannot
   leak in, because the ledger reads the clamped output r(β), not z. This is
   FlEC's bulk rule. A lost copy leaves the live set at its own path's
   threshold and is counted again, which is ARQ.
2. *No feedback.* With no component reported, `Ω = B_tp`, which is exactly the
   shipped `TaperBudget`. Emission is r(β) per source.
3. *The dial.* B_tp's accrual is linear in r(β), the first term does not read
   r, and r(β) is continuous in δ (Section 4.5). So Ω is continuous in δ.
   ρ enters only through which holes exist: the shed law of Section 5.6
   removes holes past D(δ) inside the 1 − ρ budget. The rule has no hint
   argument and no threshold on δ or ρ.

**ds derived, not declared.** Take a component whose live corrections are
all copies. In long-run rate terms it receives one copy per missing DoF
plus r(β) of insurance per copy. That is FlEC's `md > (1 − l̂ − ds)·ad`
with

```text
   ds(δ, χ)  =  r(β(δ, χ)) − l̂
```

Bulk's −l̂ is the β = 1, χ = 0 point. AC-RLNC's c·l̂ is replaced by the
dial's own r: the ε/(1−ε) chain plus the tail margin. ρ composes through
the hole set.

**How it composes with r\*.** r* (with the mass and burst terms, through
r(β)) stays the a-priori term, spent through the existing bank. The ledger
is the a-posteriori correction on top of it. It replaces two open-loop
pieces of the reactive plane, both in `serve_gaps`:

- the margin `ceil(retx·ε̂)`, by r(β) accrued per copy;
- the debt reduction `repair_debt −= nacked·r`, by counting live repairs
  in a_c.

The margin is a step: it adds at least one repair to every gap report that
fires any retransmit. Its repair is also a leading-window `generate_repair()`
whose span covers in-flight members, the form Section 10 superseded. At
Bulk the ledger's counterpart is 0.

**FECPattern's counterpart.** χ (Section 4.6) is the candidate. At T_rem = 0
it is ≈ 1, and the bank then holds the protection of the last flight. Corrections at that point take slots that no source can use,
which is FlEC's displacement-free last-flight protection. Before the end χ
ramps over about 1.5 SRTT while source still flows. The ledger then spends
inside a busy window, and each correction displaces a source in quinn's
window (Section 3.7). That is where the open-loop glide measured +55 %
(Section 9.8). The ledger does not remove that displacement; it removes
only the double coverage below.

**Windows.** "Inside cwnd" names three windows on this stack:

- *Quinn's window.* Its congestion controller (BBR) gates every datagram,
  so every correction displaces a source 1:1 whenever the path is
  window-bound. FlEC's in-cwnd rule holds by construction.
- *The scheduler's Copa-lite cwnd.* It caps only the proactive term,
  through `spare_capacity()`.
- *Reactive symbols.* Gap copies and the margin repairs are charged to the
  scheduler's in-flight count like every other datagram: every datagram
  that takes a per-path sequence is charged, unconditionally (Section 5.7,
  the I_i row). No admission gate reads the count for them: they stay
  budgeted by the NACK budget. Off the reliable seat their path choice does
  read it (`select_repair_path` filters on `available()`), so the honest
  count can move them there (recorded ρ-branch debt, Section 11.3). Until
  `model-fix-inflight-count` they took a sequence uncharged
  (behind the retired `RWM_CHARGE_RECOVERY` arm), and each one released a
  slot a source datagram had paid for
  (`docs/derivations/inflight-count.md`).

The pooled store counts retained source only: the retention insert in
`emit_source` sits under `pol.reliable && !pol.generation`. The ledger
changes neither cap. It moves no symbol out of a window; it withholds
corrections that the decoder or a live correction already covers.

**Recovery and placement.** The ledger reads the recovery decision; it
does not change it:

- Which holes count is what §7.1's per-path law reports. T_l* (Section 7.3)
  and ℓ* (Section 7.6) are untouched.
- Two effects are new. A hole whose component already holds enough rows,
  or has a live covering correction, is not served. A re-fire waits for the
  live copy's own-path threshold instead of the pooled-SRTT cooldown.
- The cost of withholding: when a withheld-behind repair is lost, the copy
  leaves up to one live time (9/8·SRTT_p) late. In expectation that is
  `ε̂·9/8·SRTT_p` per such hole. At c3hg (ε̂ ≈ 0.08, SRTT_p 45–170 ms)
  that is 4–15 ms, against a measured copy-closed hole time of 41–70 ms.

The ledger decides how many corrections. Where they go stays with the
placement law (Section 5.7), whose path enters only as the liveness clock.
AC-RLNC's multipath allocation is not imported:

- Its bit-filling [Cohen2020mp, Proposition 1] sends new packets on the
  best-rate path subset whose complement can carry the DoF gap. That is a
  hard argmax.
- The zero-temperature placement arm measured 0.35–0.38× goodput at c7
  (Section 9.8).
- Its global `md_g/ad_g` over paths is what one decoder already gives
  (Sections 5.2, 5.9). Its `ad₂ = Σ_p r_p·|in-flight repairs on p|` is
  replaced here by the bank's r(β) accrual on every copy.

**What it can win.** The r > 0 battery's receiver counters (`[RFA]`,
`net/report.rs`; seed 42, reps 1–4, `db30e43`) bound the gain. They split
every hole-closing or wasted arrival into four disjoint classes:

- `fill_coded`: a hole the decoder rebuilt from coded repair.
- `fill_src`: a hole a source copy closed.
- `dup_src`: a second source copy of a sequence whose copy had already
  arrived. On a FIFO single path this is a re-fire or a false alarm of the
  recovery clock.
- `preempt_src`: a source copy for a sequence the decoder had already
  rebuilt. This is exactly a copy for a hole a repair had covered.

`rep_redundant` counts repairs that added no rank. All are taken per
source symbol, at 1.8 MB:

| cell | arm | fill_coded | preempt_src | dup_src | rep_redundant |
|---|---|---|---|---|---|
| c3hg | CTL | 0.56 % | 0.48 % | 2.95 % | 0.48 % |
| | GLIDE | 1.36 | 1.15 | 6.62 | 3.31 |
| | MID | 4.10 | 3.37 | 7.56 | 7.62 |
| sc2 | CTL | 0.17 | 0.14 | 1.38 | 0.31 |
| | GLIDE | 0.38 | 0.34 | 2.23 | 1.39 |
| | MID | 1.47 | 1.33 | 4.41 | 8.41 |
| c8 | CTL | 0.58 | 0.50 | 1.34 | 1.08 |
| | GLIDE | 0.4–2.2 | 0.4–1.7 | 0.4–25 | 6.95 |

At every cell and arm, `preempt_src ≈ 0.85·fill_coded`. At the FIFO
singles that means almost every hole the decoder closed also received a
copy. At c8 a preempting arrival can also be the original on the slower
leg. That is the double coverage the
ledger removes, since a held row or a live covering repair withholds the
copy. Its size is `preempt_src`: 0.14–0.50 % of source at the corner,
0.34–1.7 % at GLIDE and 1.3–3.4 % at MID. The larger rows do not move:

- `dup_src` is the recovery clock's own over-fire. The ledger touches it
  only by replacing the cooldown, `max(pooled estimator RTT, 10 ms)`, with
  the copy's own-path threshold `9/8·max(Copa SRTT_p, estimator RTT_p)`.
  If the two RTTs agree, that is a 9/8 stretch and `dup_src` is out of
  reach. If the Copa SRTT runs well above the estimator, part of `dup_src`
  is removable, and the corner bound widens to preempt + dup: ≤ 3.4 % of
  source at c3hg and ≤ 1.5 % at sc2. Which holds was not read. At the duals
  most of `dup_src` is placement-skew fires (π₀ ≈ 0.92–0.96, Section 7.2),
  which no count removes.
- `rep_redundant` is a-priori insurance bought before any feedback existed.

At the corner, removing the `ceil(retx·ε̂)` margin also removes its decodes
(fill_coded 0.56 % at c3hg). Those holes would have received copies anyway
(preempt 0.48 %), so the net saving there is ≤ about 1 % of source.

FlEC's one mid-stream bulk gain is its buffer-limited case. A loss there
blocks a receive window smaller than the congestion window. On this stack
SACK-clocked release (Section 6.3) uncounts every SACKed symbol, so a frozen
frontier holds only its holes' own store slots. So by construction none of
the r > 0 cells is buffer-limited in FlEC's sense; no row measured this. The candidate would be a pinned pool
(c8L, pin fraction 0.23, Section 11.2), which nothing has measured under
the ledger.

So:

- **Bulk mid-stream stays at the corner.** The ledger is FlEC's bulk rule,
  and FlEC finds no mid-stream bulk gain either: earlier flights are
  recovered by retransmission before any quiescence.
- **The import is continuous, and no gain is shown on the measured
  cells.** It removes at most 0.5 % of source at the corner (3.4 % if the
  re-fires are reachable), 1.7 % at funded GLIDE and 3.4 % at MID. MID is itself unmeasurable until the
  engine echoes Copa's δ (Section 9.9). All of these are below the
  completion spread of every battery so far (c3hg CTL: 5.4–7.2 s at
  1.8 MB).
- **At funded points it makes r slightly cheaper, not better.** On one
  saturated path the throughput identity of Section 3.7 still caps r > 0 at
  parity with ARQ.
- **It does not shorten decode latency.** Decode-closed holes measured 4–6×
  slower than copy-closed ones (Section 9.8). A decode-closed hole waits
  for the slowest other unknown in its span, a maximum over k recoveries.
  The ledger changes how many corrections go out, not that maximum.
- **The bound's own limits.** The counters come from one seed and n = 4,
  on the September binary, which ran c3hg and sc2 at about 2 Mbit/s
  (out-of-band on 69 of 72 rows; status §37 records that regression as
  since fixed). The gain therefore reads **not shown**, not refuted
  (status §39 addendum). Only an off-Bulk cell on the wire can show one.
- **Readings that would reopen it.** A δ off the corner with an echoed
  Copa δ, where `preempt_src` reaches 1.3–3.4 % at the singles. A pinned
  store, where an earlier close frees a cap slot. The evicting Realtime
  seat.

**Realtime.** At the evicting seat (ρ < 1, Section 5.1) the same ledger
applies, with the shed law removing given-up holes from k_c. No cell
measures it.

- Hairpin [Meng2024] raises a batch's redundancy rate as retransmissions
  bring its remaining time closer to the deadline. The ledger insures every
  live copy at one r(β). That is the deadline-free (ρ = 1) corner of
  Hairpin's problem, declared here, not derived.
- Tambur [Rudow2023] sizes streaming-code parity per frame with a
  predictive model fed by one bit of receiver feedback. It is an a-priori
  rate on a slow loop, not DoF accounting, and stands with Section 4.2.


---

## 5. The Span Machine and Multipath

### 5.1 Retention is ρ

A sliding-window code by itself is not a reliability contract. Moving the
Bulk hint onto an evicting window pipeline (which force-advances past its
window and force-delivers past unrecoverable holes) turned 10/10 completions
at 0.90 s into 0/10 DNF at a 2.5 % GE cell. The failure was the pipeline's
policy, not the code.

Retention is the triangle's ρ, realised by a give-up age T_cut(ρ). The
sender keeps a **store** of every sent source symbol's bytes; an entry
leaves the store on acknowledgement or when its age exceeds T_cut(ρ). ρ = 1
gives T_cut = ∞ (ack-only removal). Store fullness is backpressure on the
source (Section 6), never data loss. The coding window slides freely and is
only the FEC horizon; a localised hole that has aged out of it is recovered
by an exact retransmit from the store.

Two consequences follow. First, "reliable" and "lossy" are the ρ → 1 limit
and the finite-T_cut interior of one dial, not two policies. Second, the
shipped machine is ρ = 1 only: the evicting seat (experimental, never a
preset default since ADR-0090), the only ρ < 1 seat, is deleted (ADR-0098
change (b), 2026-12-27), and giving up a resend is the delivery price λ
(Section 3.9). On main ρ is
not a runtime input anywhere in the engine (Section 11.1). ADR-0084 makes it
one, read as a number by the shed budget (Section 5.6) and by the opt-in
three-term cap's `stall(δ, ρ)` (Section 6.1); the engine change is
pending.

*Status (ADR-0098 change (b), 2026-12-27).* The flag left with the whole
ρ < 1 seat rather than through `window_rho`: no ρ number was ever added to
the engine. The bit and every name derived from it are gone, the sites
(A)–(D) below run their ρ = 1 arm unconditionally, and the receiver's old arm
(C9–C11, ADR-0084 Amendment 3's exception rows) is gone with them.
`window_reliable` and `--window-reliable` stay parsed only to refuse any
value at startup with a pointer to `delivery_price` (Amendment 1 item 6's
tombstones, the message superseded by ADR-0098). The paragraphs below are
the ADR-0084 design record.

*The flag leaves (ADR-0084 Amendment 1; engine change pending).* "There is no
such thing as reliable; it is just ρ = 1" (owner, 2026-11-20). The bool
`window_reliable` and every name derived from it leave the config, the CLI
and the engine. ρ is one declared number, `window_rho`: every preset 1
(Realtime too, ADR-0090; the 0.99 point of ADR-0084 is not a default), an explicit value winning at any hint, domain 0 < ρ ≤ 1. A
removed key or flag fails at startup with a pointer to `window_rho`. In
engine code ρ enters only as a number in a formula continuous in ρ; a
comparison of ρ that selects a path, a law or an argument is the
NO-MODE-SWITCH trap, `reliable = (ρ ≥ 1)` renamed, and a source deny test
refuses it.

The engine readers of the flag split four ways (inventory in
`docs/derivations/adr84-engine-brief.md` §1):
- (A) removed by ADR-0084's engine change: the store fill, the serve, the
  clamp bounds, both copies of the intake pause, the pooled cap's scope, the
  path-map floor and the eviction prune. At ρ = 1 each is identical by data.
- (B) zero by formula: the shed arm. With the budget `(1 − ρ)·S_src` it is
  armed at every ρ, and at ρ = 1 the budget admits no shed:

  ```text
     shed admissible  ⇔  age > D  ∧  Ab + 1 ≤ (1 − ρ)·S_src        ρ = 1  ⇒  never (1 ≤ 0 is false)
  ```

- (C) no ρ-continuous form yet: twelve sites (Section 11.3, rows C1–C12),
  among them the placement split, SACK release and the receiver's reorder
  buffer. The owner chose to rewrite all twelve (option B): each split gets
  a derived law continuous in ρ, or is deleted if it has no reason
  (`docs/derivations/rho-step-sites.md`, in progress). Until each lands, a
  mid-stack scaffolding bit `(ρ ≥ 1)` carries the old behaviour under one
  pinned name with a reader list that only shrinks; nothing merges while a
  reader remains. Until then the sender-side step at ρ → 1⁻ goes only for the
  store and the budget: seven sender sites (C1–C7) still step there.
- (D) log and diagnostic lines, counted with (C).

The receiver's law needs no ρ (ADR-0084 default 5 stands). The floor pass
is its own function, separate from the hold expiry, and reads no seat bit,
so the ρ = 1 buffer honours a floor exactly like the evicting one; no floor
is sent at ρ = 1. The receiver's (C) sites read the bit from the receiver's
own configured ρ mid-stack, the same information as today's local flag;
whether the receiver reads ρ after its sites are rewritten is pending
`rho-step-sites.md` (Amendment 1 item 5). On main each end reading its own flag stalls a
Realtime sender against a Bulk receiver (`tests/sim_mixed_rho.rs`); the
store at every ρ and the seat-free floor pass remove that stall.

*Verdicts (ADR-0084; engine change pending).* A sent source seq leaves the
sender's unresolved set U_set in one of three ways: acknowledgement, a shed
(Section 5.6), or a forced verdict when its last servable copy is gone. A
verdict is a sender fact ("I will not serve it again"); abandonment is a
receiver fact ("the frontier passed it undelivered"), and the contract
counts the second (Section 5.6). Every sent seq is in exactly one term:

```text
   S_sent  =  A_n  +  H_n  +  E_n  +  |U_set|            V_set = the H_n + E_n verdict seqs; a verdict seq stays in V_set after a later ack
```

- S_sent, A_n, H_n, E_n: sender counters (measured): source seqs sent,
  acknowledged, shed, given a forced verdict. This is ADR-0081's identity
  with ADR-0084's E term, `S_sent = A + H_n + E + |U_set|`; the subscript keeps
  them apart from Section 6.3's A and s_max.
- U_set: sender state, the seqs sent, not acknowledged and without a verdict.

"A seq whose last servable copy leaves the sender gets a verdict at that
instant":

```text
   evict(s)  ∧  s ∈ U_set  ∧  s ∉ store   ⇒   U_set ← U_set ∖ {s},  E_n ← E_n + 1,  s ∈ V_set
```

- evict(s): the coding window's advance past s (sender event, measured).
- store: the sender's retention store, `sent_store`.

ADR-0084 runs the store at every ρ: an entry leaves on acknowledgement or at
its verdict, so the window is never the last copy and E_n = 0 by data on
every seat. The forced arm stays as the rule's closure, with a gauge that
must read 0. On main the evicting seat keeps no store, so the window is the
last copy there; at ρ = 1 the store holds every unresolved seq and E_n = 0
by data. That difference is a step at ρ → 1⁻ (Section 11.3), which the store
at every ρ removes on the sender.

*The floor.* "Every seq below the floor is acknowledged or has a verdict":

```text
   F_v  =  min { s ≥ F : s ∉ V_set }
```

- F: measured by the receiver, its newest advertised `next_expected`
  (Section 6.3's F); "newest" is the greatest `next_expected` heard, taken
  as a pair with its G_rx (the pair rule of Section 5.6, ADR-0084
  Amendment 2).
- V_set: sender state, as above.

"While the floor is above the receiver's acknowledged frontier, the sender
repeats it on the tail-sweep clock on every live path; the receiver's
cumulative ack acknowledges it":

```text
   send WindowFloor{F_v} on every live path   at each tail-sweep fire  while  F_v > F
   sweep armed   ⇔   U_set ≠ ∅  ∨  F_v > F
   repeats end   ⇔   F ≥ F_v  ∨  no live path  ∨  shutdown          (the final floor goes on the reliable control stream)
```

- The tail-sweep fire: `tail_sweep_timeout_us(SRTT) = clamp(2·SRTT, 25, 100) ms`,
  the existing cadence (Section 11.2, refresh clamp row); no new constant.
- Live paths: `channel_paths`, membership ended when a path has had no
  arrival, data or control, for H_dead = 6 s (`DEAD_PATH_TIMEOUT`, not derived;
  Section 5.12). The repeat is bounded in rate
  (`≤ |channel_paths|` datagrams per 25 ms), not in count; the count ends at
  the ack, the path's death or shutdown.

"The newest floor heard on any path is treated as a payload-free arrival at
seq F_rx, under the same hold and the same expiry as a data arrival":

```text
   F_rx  =  max over paths of the floors received          (0 before the first)
   F_rx > next_deliver   ⇒   a marker (F_rx, now) enters the reorder hold, expires at now + H_hold,
                             passes the holes below F_rx and moves the frontier to F_rx
```

- next_deliver: receiver state, its in-order frontier.
- H_hold: the support of the late time offset (`docs/derivations/floor-hold.md`):

```text
   H_hold(t)  =  max { ℓ_i : t − W ≤ a_i ≤ t }        (0 over an empty window)
   ℓ_i        =  ( a_i − min{ a_j : j arrived before i, j ≻ i } )⁺
   j ≻ i      ⇔  τ_j > τ_i  ∨  ( τ_j = τ_i ∧ path_j ≠ path_i )
```

  - a_i: measured, a data batch's arrival instant at the receiver loop, on any path.
  - τ_i: measured, its `send_timestamp_us`, stamped fresh at every send.
  - ℓ_i: measured, RFC 4737 §4.3's reordering late time offset, with send order taken from τ.
  - W = 10 s: declared, the engine's path-property window, borrowed (Section 11.2).

  Any fill of a hole below F was sent no later than the floor, so it arrives no later than `t_F + sup ℓ`. H_hold reads no δ, no ρ and no hint. It is 0 on a FIFO single path, where the copy is staged before the floor, and about the path skew at N ≥ 2. A later floor's marker may pass a covered hole earlier, never later. The expiry's own hold stays `shed_recv_hold` (Section 5.6).

The newest floor, not the minimum over paths, because a live but frozen leg
would hold a minimum at 0 until it leaves the live set. A floor on path p
exposes the receiver to exactly what a data arrival at F_rx on p already
does: on one path, per-path FIFO makes every earlier seq arrive or be lost
first; on several, seqs still in flight on a slower path arrive as late
fills, which G_rx subtracts (Section 5.6). At ρ = 1 no verdict exists on any
arm, so F_v = F identically and the floor is never sent. The floor rides its
own message (wire v11, extending ADR-0010); on main (v10) no verdict reaches
the receiver, and a lost tail with nothing above it stalls the frontier
(roadmap `rec-evict-blocker-unresolved`).

### 5.2 One decoder

Every RLC-family wire symbol is a self-describing linear equation over the
global source-sequence space:

```text
   repair (a, w, i):   Σ_{c=0}^{w−1} coeff(a, w, i)[c] · x_{a+c}  =  payload
   source s:           x_s  =  payload
```

The set of determined sources is a property of the equations, not of the
decoder. Three receive machines existed: a sliding-window decoder computing
the full closure by incremental elimination, a generation decoder computing
a block-restricted closure keyed by `(anchor, width)`, and a separate
two-layer streaming code for Realtime. The keyed machine is not a valid
drop-in for a moving-window wire: two covering repairs of a 2-loss burst
almost always carry different spans, and a keyed machine strands both
holes where global elimination solves them.

The shipped **unified decoder** (`fec/unified.rs`, `UnifiedDecoder`) is the
global closure with the generation machine's cost model:

* known columns never enter the matrix; they are eliminated payload-only;
* only coded rows are kept, in RREF, as one contiguous
  `[coeffs over the row's span | payload]` buffer (the union of two
  overlapping interval spans is an interval, so rows stay dense-over-span);
* a unit row delivers immediately and converts to a known column;
* a repair whose span is fully known is recognised redundant in O(w).

Cost per solve with k coded rows of span ≤ L is `O(k·L·S + k²·(L + S))`,
equal to the generation machine's bound on an aligned wire. Its delivered
set equals the sliding decoder's on every wire and contains the keyed
machine's on aligned wires; differential tests against both legacy machines
and a dense reference oracle enforce this. Under reordering it is a strict
superset: the legacy sliding decoder discarded a still-informative row when
a late source displaced its pivot.

At realtime operating points the unified decoder's matrix is empty at
essentially every sample: trailing-span repairs arrive solvable or deliver
immediately; per-arrival decode is 6–11 µs.

**Retained state: the decode-inert floor, applied per drain (the measured
subset of threading R3, status §22 and §32; shipped by §32's ship
battery).** The decoder needs a known payload only while a repair can still
reference it. Repairs reference the sender's window, which sits at or above
the receiver's cumulative point less the window cap, so every column below

```text
   F_dec  =  (next_expected − 1) − 2·W_cap        (saturating at 0; clamped ≤ next_expected − 1)
```

is decode-inert.

| symbol | provenance |
|---|---|
| `next_expected` | the receiver's cumulative point (wire v9 count form: `next_expected − 1` is the last delivered seq) — measured, per message |
| `W_cap` | the receiver's retained window `recv_win_cap` (`net/mod.rs`): 200 on the bulk window (`MAX_WINDOW_SIZE`), the coded-only window override clamped to [200, 4 096], the generation pipeline's span under generation — existing, unchanged |
| 2 | one window for the sender's live span plus one for an ack in flight — the existing prune rule, unchanged |
| clamp ≤ `next_expected − 1` | the removed `RWM_REASM_BDP` reliability clamp (never prune an undelivered seq; tag `archive/RWM_REASM_BDP`) — it never bound, since the subtraction already lands at or below it |

F_dec is a law of the delivered frontier alone, with no new constant and no
dependence on N, δ or ρ. What changes is only *when* it is evaluated: at
every receiver wait (each drained `recv_many` batch) instead of on the 2 s
report tick. Status §22 measured what the tick costs at c1d: the retained
set grows to ≈ `rate × 2 s` (≈ 140 k payloads), an in-order source
`add_symbol` costs 2.15× more than with a prune every 1 000 symbols
(H-alloc (b)), and the prune itself is one 63–90 ms stall (H-burst). Per
drain, the retained set below the frontier is bounded by `2·W_cap + one
drain` (one drain ≤ `MSG_CHANNEL_DEPTH` = 4 096 messages), and each prune
removes only what one drain advanced. The prune is by range (O(pruned),
never a scan of the retained set), so its per-call cost does not grow with
the call rate.

Below F_dec the decoder refuses a symbol: a source seq < F_dec, or a repair whose
span ends at or below F_dec (anchor + width ≤ F_dec). Such a copy is either a
duplicate of a delivered seq, which accepting it after the prune would
deliver a second time (the defect status §31 traced the debug-suite stall
to, on the 2 s cadence), or (ρ < 1 only) a late fill of a hole the frontier
gave up on more than 2·W_cap seqs ago, which the give-up already declared
lost. Before §31's fix, whether such a copy was accepted was an accident
of the prune cadence: a copy arriving after a 2 s prune passed the pruned
dedup state as new. §31 made the source refusal part of every
`WindowDecoder`'s `advance` contract (`fec/window_traits.rs`: no seq is
returned below the advance floor); this change adds the repair refusal
and the count on the unified decoder, and evaluates F_dec per drain. ρ
composes: it moves the frontier (what is given up), F_dec follows the frontier
continuously, and nothing in the rule reads ρ or δ. Refusals are counted
(`below_floor` in the decoder's `diag_stats`, beside `floor=`, on the
receiver's `[RDIAG]` line): that counter is the bind gauge of the floor.
One known effect on a gauge: `[RFA]` classifies a source arrival by the
decoder's `seq_probe`, which knows nothing below F_dec, so a source arriving
more than 2·W_cap seqs behind the frontier reads as a first arrival; such
arrivals are exactly the source part of `below_floor`, which bounds the
misclassification.

*The size of one prune, and why it is not budgeted (status §32, §35).*
Per drain the retained set *below* the frontier is bounded, but one prune
is not: when a filled hole moves the frontier by J seqs at once, the next
prune removes those J entries (the span the decoder held above the hole).
§32 read this as `prune_max_us` up to 10 600 µs at c1d and 9 720 µs at
c8, with `recovered=` up to 39 260 at c8, i.e. ≈ 250–270 ns per removed
entry. A per-call work budget would be a new constant, and the honest
derivation of one gives none:

- *Total work is fixed.* Every entry is inserted once and removed once;
  a budget only moves removals to later drains. It frees no memory sooner
  (it frees it later) and saves no CPU.
- *The prune is never the larger half of its own stall.* The prune that
  removes J entries runs in the wait after the drain whose arrival filled
  the hole, and that same drain delivered the J seqs: a reorder-buffer
  drain, the `[LAT]` bookkeeping, the frame extraction and a consumer
  channel offer per seq. Per entry that delivery costs at least what a
  B-tree removal costs, so `W_prune(J) ≤ W_deliver(J)` for the same J:
  the receiver is busy for O(J) after a jump with or without the prune,
  and a budget could at most halve that stall, never bound it.
- *A budget derived from what is available reduces to the status quo.*
  The only inputs a budget could be derived from are the drain (≤
  `MSG_CHANNEL_DEPTH` messages) and W_cap. A budget of one drain's worth
  of entries bounds the prune by the same O(drain) the delivery already
  costs, and leaves a backlog of `J − budget` entries that is again
  cleared per drain — the prune is then a fixed fraction of each drain's
  delivery work, which is what it already is on average. A budget in
  W_cap units bounds nothing the delivery does not.

So the prune stays O(pruned) per call with no budget. The reading that
would change this: a prune measured larger than the delivery work of the
same jump (for example a per-entry removal cost above the per-seq
delivery cost), which would make the prune, not the jump, the stall.

This is a subset of the R3 design kept at tag `archive/thread-r3`. The
rest of R3 (known payloads held as the received `Bytes`, the delivered set
folded into the payload store's key set, a per-entry source flag replacing
the wire dedup set, bounded covering-row lookups, a reused worklist) is not
taken: its deciding witness, H-alloc (a), was never read (§22).

### 5.3 The sender span law

With one decoder, the difference between "realtime" and "bulk" is the
sender's emission span. All span structure derives from the recovery budget
in symbols, `N_δ = rate · D`:

```text
   D   =  min( b(δ)·RTT , 2·RTT )                     recovery deadline, RTT = est.rtt()
   A*  =  clamp( ⌈rate·D⌉ , 1 , W )                   span width
   M*  =  clamp( ⌈rate·2·RTprop / A*_q⌉ + 1 , 2 , 32 ) quanta in flight (generation seat)
   Δ   =  clamp( ⌈rate·J⌉ , 1 , 64 )                   trailing offset, J = jitter
```

`net/emit_source.rs` (A*, Δ, D) and `gen_pipe_depth` in `net/mod.rs` (M*). `rate` is
the windowed-max send-rate anchor (`SendRateAnchor`, bucket ≈ SRTT/2, window
≈ 8 SRTT, clock-gap quarantined). Each granted repair is coded over the
trailing span

```text
   [ max(F_enc, e − A*) , e ) ,     e  =  sent − Δ
```

with F_enc the oldest unresolved position (the encoder window's start) and
`sent` one past the newest source sent: the A* newest positions that have
landed, never older than F_enc, so every member has landed when the repair does.
When the span is empty (e ≤ F_enc) or not fully retained the repair is coded over
the whole window `[F_enc, sent)`. (An earlier text wrote the span as
`[F_enc, F_enc + A*)` anchored at F_enc; the shipped span is anchored at e, and the two
agree only while the window is at most A* + Δ long.) A
repair is solvable on arrival iff its span contains no in-flight member;
leading-window emission violates exactly this and measured −22 pp delivered
reliability on the streaming-family arms.

The two limits:

* **Small δ (Realtime):** A* = rate·b·RTT, small fresh spans trailing the
  frontier, delivery at the arrival of the k-th covering equation.
* **Large δ, ρ = 1 (Bulk):** D = 2·RTT, A* clamps at W, and on the generation
  seat M* is the pipeline depth that keeps the frontier advancing at link
  rate. With anchors live the depth term engages: +25–31 % at a 100 ms cell
  and +62–82 % at 200 ms over a cold-anchor control.

Between the limits δ moves A* and M* smoothly. An oracle continuity sweep
checks that no completion or tail cliff appears at any δ.

The law is only as good as its anchors. Before the anchor-hygiene repairs,
A* sat at 1 for the first ~10 s of a realtime stream (a cold 2 s EWMA of the
send rate) and was then poisoned from 1 to 38 by a post-stall ack flood; a
width-1 span is a duplicate of one symbol, so only 9 % of fed repairs were
useful. With the windowed-max send-rate anchor, A* reaches its derived value
by the second 500 ms sample and the stream's p90 fell from 94 to 78 ms.

| constant | provenance |
|---|---|
| D's cap 2 | derived: delivery plus one feedback round |
| b(δ) | derived (Section 5.4) |
| M* clamp [2, 32] | declared: cold-start floor and memory ceiling |
| Δ floor 1, cap 64 | structural floor; cap unprovenanced |
| repair grant ≤ 1 per source | structural: the source clock paces repair |

The span law's continuity is not pinned by an isolating pure-law test
(Section 11.1). The sender's D uses the loss estimator's smoothed RTT, not
the min-filtered RTprop the derivation names (Section 11.3).

### 5.4 The horizon coefficient b(δ)

```text
   b(δ)  =  clamp( 2^(−½·log₁₀(δ/δ_auto)) ,  ½ ,  2 )
```

`raptorpath_math::span_horizon_b`, read through `net::delta_budget_b_of`.
The three named δ are equally spaced in log₁₀ (+2, 0, −2) and the three named
b (½, 1, 2) equally spaced in log₂, so the log-linear map through them has
no free parameter. The engine pins b = 0.5, 1.0, 2.0 at the presets with
bit-exact `assert_eq!` (`delta_budget_b_is_the_dial_not_a_mode`), so a libm
that misses a point by one ulp fails the build instead of shipping a step.
The clamp is the law's range: b counts round trips and D's own cap is 2.

The same b feeds the span deadline D(δ), the shed deadline (Section 5.6),
the pool setpoint q(δ) (Section 6.1) and the contract stall
(Section 6.4).

### 5.5 Multipath: three decode predicates

Multipath completion is governed by which symbols the decoder must wait for.

1. **Striping a unit across paths = fork-join.** The unit completes at
   `max_i(x_i·K_u/g_i + d_i + a_i·RTT_i)`; heterogeneity makes E[max] far
   exceed any path's mean [Nelson1988]. Measured at the heterogeneous cell:
   8.8 Mbit/s, below the fast path alone (14.0).
2. **Whole-unit path affinity with in-order release = resequencing queue**
   [Xia2003]. The frontier is a running max over unit completions; a path
   whose unit delivery time exceeds the fastest by more than the reorder
   hold contributes holes. The sustained rate collapses to the eligible
   set, `T_k ≥ K / Σ_{i∈E} g_i`; at the heterogeneous cell E = {fast}, and both
   raptorpath's block-affinity scheduler and kernel MPTCP sat at 12.6 Mbit/s.
3. **Rateless coding over a horizon = K-of-N.** Completion is the
   `K_h(1+φ)`-th order statistic of the pooled arrival process, rate Σ g_i,
   with a skew term paid once per horizon [Joshi2014, Joshi2017].

| schedule | decode predicate | completion | measured at c8 |
|---|---|---|---|
| striping within a unit | all of these symbols, scattered | Σ_units E[max_i(·)] | 8.8 Mbit/s |
| unit affinity, in-order release | units independent, released in order | K / Σ_{i∈E} g_i | 12.6 Mbit/s (kernel MPTCP 12.6) |
| rateless over a horizon | any K_h(1+φ) pooled arrivals | K_h(1+φ)/Σ_all g_i + skew | oracle ×1.19 of the fast path |

(These c8 readings predate the substrate fixes of Section 8.6, when the fast
path alone reached 14 Mbit/s; they illustrate the predicates, not today's
engine.) The coding gain for multipath is the move from the expectation of a
per-unit maximum, paid once per unit, to one interior order statistic of the
pooled process, paid once per horizon. It grows with path heterogeneity and
vanishes on symmetric paths.

In-order delivery is not itself the bottleneck: with cross-path coding over
a sliding window and retention, the frontier can advance on any sufficient
subset at the pooled rate [Cloud2014]. What caps aggregation is
per-path-affine atomic units, and eviction. At a systematic operating point
(r ≈ ε), however, a source symbol on the slow path is a specific position
the fast path cannot decode around, and the frontier reverts to fork-join.

**The multipath window bound.** A frontier hole is raced by repairs over
the current window for about one feedback round on the slowest useful path.
If arrivals overrun the window during the race, retention stalls the source.
Sustained aggregation therefore needs

```text
   W_mp  ≳  Σᵢ gᵢ · (RTT_max + t_slack)
```

≈ 600 symbols at the heterogeneous cell, three times `MAX_WINDOW_SIZE`.
Under retention an undersized window costs recovery latency on aged holes,
not correctness.

**Coded-only transmission** (every wire symbol a combination, no systematic
source) removes the specific-position long pole in theory; an oracle reaches
×1.19 of the fast path at W ≥ 384. On the real stack it was refuted: 3.9
Mbit/s at the heterogeneous dual against 15.7 for the fast path alone,
because a combination striped to a path lands after the window has advanced
past it (Section 10).

**Decode cost.** A dense GF(256) solver runs 405 / 201 / 83 / 66 Mbit/s at
generation sizes 96 / 192 / 384 / 512; the earlier sparse per-pivot decoder
ran 6–38× slower and was the binding constraint of the generation seat until
replaced. Decode is not the bottleneck at the shipped operating points.

### 5.6 δ-honest shedding

*Status (ADR-0098 change (b), 2026-12-27): the shed is deleted from the
engine with the ρ < 1 seat; giving up a resend is the delivery price λ's law
(Section 3.9). D(δ) survives as the span deadline and in the store law's
`stall(δ, ρ)` term (Section 6.1). The section is kept as the derivation
record.*

At small δ, overload must be shed, not serialised: a whole-process stall
amplified into multi-second backlog on the evicting in-order pipeline, while
a machine that dropped messages past its horizon kept its p50 and p90. The
shed law derives both ends from the triangle (ADR-0084; it supersedes
`budget = min(1 − ρ, R)`, owner decision 2026-11-14, and the engine change
is pending):

```text
   D(δ)    =  min( b(δ)·RTprop , 2·RTprop )                       shed deadline, read when the verdict is taken (engine: EWMA RTT until a battery reads this form; Section 11.3)
   G_rx    =  |holes passed|  −  |late arrivals that fill a passed hole|
   Ab      =  G_rx  +  |{ v ∈ V_set : v ≥ F }|
   shed  ⇔  age > D(δ)   ∧   Ab + 1  ≤  (1 − ρ)·src_total
   R       =  ε̂ · (1 − P_fec(r_live, ε̂, A*, σ²_burst))            predicted use of the budget
```

- b(δ): derived, Section 5.4.
- RTprop: measured, the per-path windowed-min RTT of Section 6.1, the
  largest over live paths, no seed (D = 0, nothing sheddable, before the
  first sample). The engine reads the EWMA RTT until a battery measures the
  RTprop form; both are computed and their ratio logged (Section 11.3).
- age: measured, now minus the seq's original send time.
- G_rx: measured at the receiver over every frontier writer (hold expiry,
  force-drain, the floor pass), carried on every `WindowAck` as
  `passed_undelivered` (wire v11). An arrival below the frontier that fills
  no passed hole is not subtracted.
- V_set, F: Section 5.1.
- ρ: declared dial, `window_rho`; every preset 1 (ADR-0090; Realtime's earlier 0.99 is no longer a default).
- src_total: sender counter, source seqs sent.
- R: derived; it inherits `p_fec_normal`'s cut (W22) and is a gauge here, not
  an operand.

"Abandonment, counted where it happens plus the verdicts not yet resolved,
stays within the declared 1 − ρ of the source": the budget is the declared
1 − ρ, and R only predicts how much of it FEC's residue will use. Ab is an
upper bound that converges to the truth: a pending verdict either becomes a
passed hole (and moves into G_rx) or is delivered (and leaves Ab) once the
frontier passes it. One ack carries both F and G_rx, so a passed verdict
leaves the pending term in the update that adds it to G_rx, and a lost ack
delays the move without duplicating it. At ρ = 1 the budget is 0 at every δ,
so nothing is shed.

"The sender takes the frontier and the receiver's count as one pair, from the
ack that reached furthest" (ADR-0084 Amendment 2):

```text
   (F, G_rx)  =  (next_expected, passed_undelivered) of the ack with the greatest next_expected;
                 on a tie, the larger passed_undelivered
```

- next_expected, passed_undelivered: measured, the two fields of one
  `WindowAck` (wire v11).

G_rx is a level, not a counter: it falls when a passed hole is filled late.
At N ≥ 2 acks arrive reordered, so taking G_rx from the latest-arriving ack
could pair a stale, lower G_rx with a newer F, under-count Ab and overshoot
the budget. The pair rule never does that, and it converges as the frontier
moves.

"Every unresolved seq in a reported gap is judged on the unclamped gap; the
clamp only bounds what is served":

```text
   for s ∈ [g_s, g_e] ∩ U_set :
      verdict(s)  =  SHED     if  age(s) > D(δ)  ∧  Ab + 1 ≤ (1 − ρ)·src_total
                  =  SERVE    else if  s ∈ [f, c]
                  =  FORCED   otherwise          (counted, never refused)
```

- [g_s, g_e]: the gap as reported (receiver gap report or tail sweep),
  before any clamp.
- [f, c]: sender state, the servable span over the window and the store.
  With a store at every ρ every member of U_set is in it, so the FORCED arm is
  empty and carries a gauge that must read 0.

"A verdict stops retrying; it does not withhold the last copy" (ADR-0084
Amendment 2):

```text
   verdict(s)  ⇒  send one copy of s  and the floor F_v,   at the same instant
```

- The copy: the stored payload of s (sender state); a FORCED verdict has
  none, because the last servable copy has left the sender, so it sends the
  floor alone and always consumes one unit. That is the absence of data,
  not a branch on δ or ρ.

The copy and the floor travel together, and the floor then waits the
receiver's hold H_hold (Section 5.1). Without the copy a verdict resolves an
isolated hole H_hold later than a resend whose copy arrives, and spends a
unit for every such hole. With it the hole resolves at the earlier of its
fill and one one-way delay plus H_hold, never later than serving, and a unit
is spent only when the copy is lost too. The allowance used falls from the
share of source seqs left as holes after FEC to that share times the resend
loss rate (`docs/derivations/skip-rule-efficiency.md` §3.1, finding F1, with
the worked numbers). A filled
verdict seq is delivered in order and leaves Ab's pending term without
entering G_rx, so most verdict seqs end delivered, not passed.

Beyond the budget the machine serves: ρ wins over δ. R > 1 − ρ marks an
operating point where the contract can be held only by serving holes past
D(δ), giving up δ. A forced verdict is counted and never refused. The
contract is read at the end of a run:

```text
   G_rx  ≤  (1 − ρ)·src_total
```

Receiver give-ups and forced verdicts are not refused by the shed law, so a
breach is printed, not prevented (Section 11.1).

**Engine status (main).** `shed_deadline_us`, `shed_allowed` (`net/shed.rs`),
`control/fec_rate.rs::residual_loss_after_fec`; always on (the
`RWM_UNIFIED_SHED` switch was removed in untangle U6). The law runs at two seats only: the evicting seat runs
budget = R against the cumulative shed count, and the retain seat is not
armed (budget 0). The budget is evaluated with the transmit-side EWMA loss,
the spare-capped live rate and the span width A* as the window. The test runs
at the NACK path on every seq of every judged gap batch
(`net/sender_phases.rs`), where the gap is clamped to the coding window before
the shed check. It also ran inside the probabilistic retransmit branch of the
proactive slot, on the blocker only, until ADR-0079 deleted that branch; that
site's set was contained in the NACK site's set plus the tail sweep's, except
between gap batches. A shed sends nothing to the receiver. The wasm model runs
`min(1 − ρ, R)` until its own re-capture commit (Section 11.3).
The receiver arm holds a hole for `SRTT/2` while its give-up budget
(≤ ε̂_recv × frontier) lasts and falls back to `(4·SRTT).clamp(60, 300) ms`
when it is spent (`net/shed.rs::shed_recv_hold`); the `½` is b(δ_Realtime)
hard-coded rather than read from the dial (Section 11.3).

Measured: zero collapse reps in 96 completed tail reps; p99 medians at or
below the retired streaming code at every cell, size and seed (c2 37/40 ms
versus 40–43/52); 100 % delivered at the c3 message cell where the
streaming code delivered 79–81 %; about 0.25 % of messages shed, less than
the streaming code's 1.0 %, because in-window FEC recovers what streaming
abandoned. This battery is what made the unified machine the default.

### 5.7 The placement law

Every source and repair symbol is placed by one continuous marginal-cost
rule, sampled as a softmax (`Scheduler::place_costs`,
`place_probs_with_temperature`, `scheduler/place.rs`):

```text
   P(i)  ∝  exp( −(c_i − min_j c_j) / T_p ) ,      T_p = PLACE_TEMPERATURE = 0.15

   c_i  =  L_i  +  B_i  +  V_i                                  (shipped)
   L_i  =  ( E_i − min(S, 9/8·srtt_i) )⁺ / ref                  completion-time term, S = 0 by default
   E_i  =  (in_flight_i / cwnd_i)·srtt_i  +  (½ + ε_i)·ŵ_i  +  (a_i − τ_i)⁺ ,   ŵ_i = wire_i ?: min_j wire_j ?: srtt_i
   a_i  =  age of leg i's oldest outstanding charge (0: none) ,   τ_i = max(2·srtt_i, 25 ms)   stalled-leg term (below)
   B_i  =  w_bw(δ) · r_i ,    r_i = ε_i/(1 − ε_i)  (10.0 at ε_i ≥ 1, a dead leg)
   V_i  =  w_div · fate_i      (repairs only, w_div = 1.0)
   w_bw(δ)  =  clamp( ½ − ¼·log₁₀(δ/δ_auto) , 0 , 1 )
```

**The covered set.** A repair is the equation `Σ_{s ∈ C} a_s·x_s` over
GF(2⁸), and its wire header carries `(start, count)`: the receiver
regenerates one coefficient per position of `C = [start, start + count)` and
every coefficient is non-zero (`generate_window_coefficients` draws from
GF(2⁸)∖{0}). So C, the support of the equation, is exactly the set of source
symbols the repair can recover: a loss outside C is not in its equation, and
every loss inside it is. The covered set is therefore what the repair was
generated over, never more and never less:

```text
   C       =  [ start , start + count )                 the repair's own header
   fate_i  =  |{ s ∈ C : path(s) = i }| / |C|
```

path(s) is the path of s's first transmission (`source_path_map`; a
retransmit or a redundant copy does not move it). Under the span law
(Section 5.3) C is the trailing span `[max(F_enc, e − A*), e)`; when no span is in
force, or the span falls back, it is the whole window `[F_enc, sent)`. Both are
the same formula with a different `(start, count)`, so there is no case
split. Reading the window in place of C would price a repair against the
paths of symbols it cannot recover: when one path carried the span's recent
run, the window dilutes that path's share (two paths alternating runs of
five: fate 1.0 over the span, 0.5 over the window), and the repair is not
steered off the path whose burst would take it down with the losses it
exists to repair. This defines only the term's input set; the weight
w_div = 1.0 is unchanged and remains about twice the derived diversity
weight (below), so a fate concentrated by the correct set is steered harder
by a weight that is itself over-priced. That over-weighting is open and is
not settled here.

ref is the fastest active path's srtt, floored at 1 ms. srtt_i is Copa's
app-echo EWMA (`srtt_measured()`, β = 1/8; `RWM_COPA_WIRE` off): it
includes the sender's own backlog dwell on leg i, and it updates only when
leg i's own symbols are echoed. ŵ_i is quinn's packet-timed smoothed RTT of
leg i: it holds no local dwell and refreshes without our symbols ("The shipped
price" below).
`SchedulingWeights::from_delta`: w_bw is exactly {0, ½, 1} at Realtime,
Auto, Bulk (pinned bit-exact by `scheduling_weights_are_the_dial_not_a_mode`);
the ¼ is the dial's width (δ spans four decades, the weights span 1). E_i
contains the path's current queueing delay, so the apparent load regimes are
equilibria of one rule: under light load the best path takes everything; as its queue
builds, its cost rises until the next path's is crossed; under backlog
marginal costs equalise (water-filling as the fixed point). The candidate
set is every path whose link is up; there is no capacity filter.

**The frontier term.** A placement that pushes a symbol behind the
cumulative frontier inflicts a head-of-line stall. The complete law adds

```text
   X_i  =  [ δ·s_i  +  κ·(s_i − H_s)⁺ ] / ref ,     s_i = [ (now + E_i) − F̂ ]⁺
```

with F̂ the running max of stamped arrival estimates of symbols already
placed and H_s the store headroom (Section 7.3); the implemented arm adds a
behind-frontier term `W·behind/ref`. The temperature is not a free dial but
the Gumbel scale of the scheduler's own ETA error: a softmax is
argmin under i.i.d. Gumbel noise of scale T_p [McFadden1974], so

```text
   T_p  =  (√6/π) · σ̂_e / ref
```

and the shipped `PLACE_TEMPERATURE = 0.15` asserts σ̂_e ≈ 0.19·ref at every
cell. The derived diversity weight prices only the excess burst probability,
`fate_i·(p_BB,i − ε_i)⁺·srtt_i/ref`, which vanishes on a memoryless channel
(0.475 at c2, 0.552 at c3, against the shipped 1.0). Those two values omit the
`srtt_i/ref` factor the code applies (`place.rs`, the `div` term). The
constants T_p = 0.15 and w_div = 1.0 are in units of `ref`, the fastest leg's
echo srtt, which includes send-buffer dwell: in seconds they are
load-dependent.

The three derived forms were built as arms, absent by default:
`RWM_PLACE_T_DERIVED`, `RWM_PLACE_HOL` (X_i), `RWM_PLACE_WDIV_DERIVED`.
`RWM_PLACE_HOL` and `RWM_PLACE_T_DERIVED` are since removed (tags
`archive/RWM_PLACE_HOL`, `archive/RWM_PLACE_T_DERIVED`; §10); the diversity
arm remains. With the arms absent the cost table is byte-identical to a pinned table
(`place_costs_match_the_pinned_table`).

**Measured (the placement battery, `5e6e3f5`).** Placement-manufactured
wait is about 6 % of delivered latency at both dual cells; queueing above the
path floor is the largest term; only the temperature and frontier arms ran
(both inert on latency; the diversity arm never ran, §10); and
the shipped 0.15 is not a stable quantile of the measured ETA error
(Section 9.8). At the dual cells 92–96 % of detected holes are closed by the
other leg catching up, i.e. manufactured by placement skew rather than by
loss (π₀, Section 7.2).

**The cold price, corrected.** `correction_rate()` is infinite only at
ε̂_i ≥ 1, and ε̂_i starts at 0. So the literal 10.0 is a dead-leg clamp, and an
unmeasured leg is priced as lossless (optimistic). `cold_r = 0` on all
31 807 `[ETA]` lines under `docs/l1-raw`, and the "hard exclusion" this
section and §11.2 claimed is unreachable. The cold price that does bind is
the 50 ms `DEFAULT_SRTT` seed that `srtt()` returns before a leg's first
sample. The pinned `cold-path` cost 2.5 is ½·50/10, and `cold_ge` counts the
evaluations it prices (0.036 of them in c1d DEF1024 s42 r2's first 0.3 s).
At c1d (ref ≈ 3–10 ms) the seed costs 2.5–8 units, e^−17 to e^−55 odds: a
pessimistic constant. The rule this section needs is the optimistic one:
an unmeasured leg takes the best measured leg's value, so it gets sampled.
`RWM_COLD_PLACE` already does this for srtt; the corrected price below does
it for its base. The clamp also has a step: r → ∞ as ε̂ → 1⁻, then 10 at
ε̂ = 1. Its continuous form is min(ε̂/(1 − ε̂), 10), which binds from
ε̂ = 10/11 on. That is owed, and it is outside the wire base, which reads
nothing new from it.

**The idle-leg lock-out (status §37).** A leg that carries nothing gets no
echo, so its srtt_i freezes at its last value. A leg that went idle while
its own backlog was draining keeps that dwell as its price. That price is
pessimistic, and a pessimistic price is absorbing: the leg is never
sampled again, so the price never refreshes. In c1d DEF1024 s42 r2 (p34)
leg 1 reads `rtt=156` ms against quinn's `wrtt=3` from t = 0.5 s to the end
of the row.

*Where lock-outs happen (status §38 amendment 2).* A scan of every committed
two-leg sender log (`tools/l1/place38_onset.py`; LOCKED = egress share
< 10 % and median `rtt` ≥ 3 × median `wrtt`):
- Static `RWM_STORE=<n>` rows: 27 of 110 LOCKED (c1d 10 of 59, c8 17 of
  51), across p27, p29, p34 and disp36. disp36 ran main's binary, so the
  `[LOOPDIAG]` instrument is not the cause.
- Default-law rows: 1 of 161, anchor-diag c8 `PRS` s7 (main's binaries:
  1 of 149; the p29 `[LOOPDIAG]` binary: 0 of 12).
- Every LOCKED row's onset is at t ≤ 1.0 s: ≤ 0.5 s in 21, 0.8 s in 6,
  1.0 s in 1. No lock-out starts later. Two recovered late in the row (at
  about 3 s and 10 s).
- By cap, lock-outs form a band: c8 0/6 at 16–64, 1/6 at 128, 2/4 at 192,
  5/6 at 256, 6/9 at 384, 2/6 at 512, 1/4 at 768, 0/10 at 1 024–2 048; c1d
  0/9 at 128–384, 2–3 per 7–10 at 512–2 048, 0/8 at 3 072–4 096. Above the
  band the active leg's own queue lifts its price past the frozen one, so
  the idle leg re-enters.

*The mechanism is the static arm's start-up.* `RWM_STORE=<n>` sets
`store_env_set`, which turns `plain_dyn_cap` off (`sender_policy.rs`). That
removes the boot cap (128), the gain·BDP law, `RWM_DELTA_CAP`,
`RWM_SUM_CAP`, the path pool, the honest cap and the per-path `sout`
gauge, and the window is n from the first symbol. (`RWM_STORE_BOOT=128`
is still echoed on `[GATES]` but is not read.)
- Before any echo both legs carry the 50 ms seed, so placement splits the
  first burst evenly whatever the legs' capacities.
- At c8 the 20 Mbit/s leg takes about half of n at once. At t = 0.3 s it
  has 96 of 212 in flight in DEF256 s42, and its echoes then read
  156–390 ms against `wrtt` 42–46. Its srtt jumps, placement leaves it, it
  drains, and its price freezes at the spike.
- At c1d the same burst splits over two 1 Gbit/s legs and one leg's echoes
  still read 54–369 ms in the first second, against `wrtt` 2–7. Where that
  dwell sits (sender backlog or receiver) is not resolved offline.
- The default law boots the whole pool at 128 and grows it from measured
  BDP, so its first burst is at the band's lower edge (c8 static 128: 1 of
  6). That is why the default law locks rarely (1 in 161). It is not
  immune: the frozen price is the law's, and only the trigger is the
  start-up.
- The corrected base below also prices the first burst. Quinn's RTT exists
  from the handshake, so at c8 the slow leg's cold price is ½·(43 − 14) ms
  above the fast leg's, not equal. That the corrected base also shrinks the
  trigger is **not shown** (status §38 addendum): the first-burst split is
  within the spread (c1d 1536, second leg's in-flight share at t ≈ 0.3 s:
  frozen base 0.612, wire base 0.628). What the wire base shows is that no
  leg stays locked.

*The constraint.* When I_i = 0 the price may read only state that refreshes
without our symbols, or state that is never pessimistic. Load-dependent
delay (the leg's own backlog and the queue it built) may enter only
multiplied by a live load counter, which is 0 at idle.

*Candidates on the ledgers.* Table 5.7a gives, per row, the idle leg L's
price gap against the active leg A, g = (c_L − c_A)/T. It is computed at
I_A/W_A = 0, the case least favourable to L, from post-warm-up medians of
the sender's `[DIAG]` (`rtt`, `wrtt`, `rtp_us`) and `[LOOPDIAG]`
(S = p50 − min), with T_p = 0.15, ref = s_A and Bulk.
- S is a cross-instrument proxy, because main's own per-leg spread
  (`rtt_win`, the last 256 app-echo samples) is not `[LOOPDIAG]`'s 250 ms
  window. Both are app-echo.
- A leg that stopped sampling keeps its last window, which is what "keep S
  when idle" keeps.
- g ≳ 7 nats is below 0.1 % share.
- Script: `tools/l1/place38_ledger_score.py` (prints every row).

*Table 5.7a.* Gap g in nats; a locked leg is egress share < 2 % with
median `rtt` ≥ 3 × median `wrtt`.

| price base on L and A | 6 locked c1d rows (p34) | 5 locked c8 rows (p27) | 11 fresh c8 rows: shift against the frozen base, per-row median over in-transfer `[DIAG]` lines |
|---|---|---|---|
| frozen-srtt `(½+ε)·srtt` (the pre-§41b base) | +35 to +116 | +17 to +57 | 0 |
| `(½+ε)·(RTprop + S)`, S = p50 − min kept | +2.7 to +58 (4 of 6 ≥ 20) | +1.0 to +25 (3 of 5 ≥ 12) | −7.0 to +1.2 (from row medians) |
| `(½+ε)·(RTprop + S)`, S = p50 − RTprop kept | +26 to +94 | +14 to +50 | −6.9 to +0.6 (from row medians) |
| `(½+ε)·RTprop` | −0.2 to +0.1 | +1.3 to +6.3 | −5.0 to −1.0 (median −1.5) |
| `(½+ε)·ŵ`, quinn's srtt | **−1.3 to +0.1** | **−0.7 to +3.8** | **−2.5 to +1.0 (median −0.4)** |

So the joint derivation's per-leg (RTprop + S), kept when idle, does not
cure the lock-out. S on main is app-echo and so dwell-inclusive. Its last
window is the dwell spike that idled the leg: 140 ms of S at c1d r2, 127 ms
at c8 DEF256 s42. RTprop alone cures it but moves every fresh c8 row toward
the slow leg (per-row medians −1.0 to −5.0 nats), because it drops the slow leg's network
jitter and its own live netem queue from the price. Quinn's packet-timed
srtt ŵ_i does both jobs. It excludes the sender's local dwell, and it keeps the
network delay, jitter and queue. The idle leg's `rtt` − `wrtt` is 83–367 ms
on the locked c1d rows and 241–644 ms on the locked c8 rows, against
2–32 ms on the fresh c8 slow legs. The store law may read the
loop-time S, because it sizes the store over the whole loop, dwell
included. Placement must not, because the dwell is leg i's own backlog,
which its occupancy term already prices live. The two laws share RTprop,
not S.

**The shipped price: the wire base (status §38, §41, §41b).** It is the
only placement base; it has no gate.

```text
   c_i  =  E_i / ref  +  w_bw(δ)·r_i  +  V_i  ( + X_i )
   E_i  =  (I_i / W_i) · s_i   +   (½ + ε̂_i) · ŵ_i   +   (a_i − τ_i)⁺
   ŵ_i  =  wire_i  ?:  min_{j measured} wire_j  ?:  s_i        (availability, not a mode)
   ref  =  max( min_j s_j , 1 ms )                              (unchanged)
```

The base is (½ + ε̂_i)·ŵ_i. The frozen-srtt base (½ + ε̂_i)·s_i that it
replaced is a §10 row. The queue term carries s_i and is unchanged.

**The stalled-leg term (`place-defect-auto-leg-dark`, 2026-12-14).** The
base and the queue term read RTTs that refresh only when something comes
back: s_i on our echoes, ŵ_i on quinn's acks. A leg whose forward direction
goes dark returns nothing, so both freeze at their last, lowest value, and
its charges expire by time (the sweep below), so I_i falls to 0. The dark
leg then prices as an idle leg at its best RTT. Measured on main (sim, c8
legs, N = 2, Auto, ρ = 1, 6 Mbit/s offered, leg 0 cut client-to-server at
20 s for 27 s, seeds 301–303): 93 of 117 resends in the first 10 s went back
onto the dark leg, and goodput stayed below half the reachable rate for
12.0–14.5 s. The stall ended only after the dialler's death verdict (H_dead
after the acceptor's, §5.12) and the tail sweep's drain of the stranded
window at one sequence per sweep (§7.1). The rule:

"A symbol placed on leg i completes no sooner than the leg confirms what it
already holds: the time leg i's oldest outstanding charge has waited past
the engine's own confirmation horizon is added to E_i."

```text
   E_i  ⊇  (a_i − τ_i)⁺
   a_i  =  t − t₀,i        t₀,i: the charge time of leg i's oldest outstanding in-flight charge; a_i = 0 when none
   τ_i  =  max(2·s_i, 25 ms)                   the tail-sweep clock (§7.1), read per leg, without its ceiling
```

| symbol | provenance |
|---|---|
| a_i | measured: the front of leg i's in-flight charge log (`PathState::oldest_charge_age`). Releases pop it oldest first as the receiver's per-path counters advance (the WindowAck's `d_expected`, lost sequences included), so a_i ages only while the receiver sees none of leg i's datagrams. An RTT sample of that charge, if it ever comes, is at least a_i (RFC 9002 §5.1: a sample is ack time minus send time). The expiry sweep pops it after `max(4·srtt, 250 ms)`, at the next report tick |
| τ_i | the engine's own clock for "a confirmation is overdue": the tail-sweep clock that already decides the session's tail has stalled (§7.1, `tail_sweep_timeout_us` = clamp(2·SRTT, 25 ms, 100 ms)), here read per leg with s_i. Its 2 and its 25 ms floor have no provenance (§11.2) and are inherited; they now shape a price, so that debt is this term's too. Its 100 ms ceiling is dropped: a charge waits at least the leg's round trip before its release (a_i ≥ RTT_i on a healthy leg), so a ceiling below a leg's RTT would add RTT_i − 100 ms to every leg slower than that, a permanent bias against long legs with no stall behind it |
| weight 1 | the term is a time added to E_i in E_i's units, as the queue term is; E_i carries unit weight at every δ (§5.7), so the term acts the same at every point of the dial |

Shape: seconds; per leg, order 1 in N; a ramp from 0 at a_i = τ_i, so
continuous and non-decreasing in a_i; no δ, ρ, hint or path-count input.
It is exactly 0 while a leg's releases keep pace (a_i ≤ τ_i), so a row with
no stall prices as before. At idle (no charge outstanding) a_i = 0, so the
idle constraint above holds and the term cannot lock a leg out. On a leg
that stays dark the expiry sweep empties the log at its next pass; the leg
then prices at its base again, takes placements until its new oldest charge
passes τ_i plus the price gap to the live leg, and drops out again. That
probe is how the leg's return is seen without a death. Its cost is not the
leg's share: at its base the dark leg is the cheapest leg, so it takes
nearly every first send for about τ_i + (E_j − E_i) per pass, and those
packets are lost with it. A light flow loses a run of about 100-280 ms per
pass; at a finite λ their resends are late and given up, at λ = ∞ they are
delivered late (docs/derivations/path-stall.md: 42-47 of a 20 ms probe's
1 000 packets over a 20 s outage at Realtime, 0 at λ = ∞). The sweep runs on
the report tick only (T_rep = 2 s), so the probe period is T_rep in every
run, and a dark leg's a_i ramps to about T_rep between passes (a charge
leaves the log only once older than the sweep's horizon, max(4·srtt,
250 ms)). Until path-stall.md's fix D1 the `[DIAG]` tick (0.25 s) also
swept active legs when `RWM_DIAG` was on, so every measured row (sim and
VM run with `RWM_DIAG=1`) probed eight times as often as a plain run; the
red test's mean bound term of about 218 ms was read with it. The price moves the resends too: they are placed by
the same law (with the fate term), so a hole the dark leg made is resent on
a live leg, whose arrivals above the hole let the receiver report it.
Bind gauge: `[ETA] site=sender stall=` (the share of leg evaluations with
the term > 0) and `stall_mean_us=` (its mean when bound). A leg evaluation is
every call of `place_e`, the law's one seat for E_i: the price in
`place_costs` and the `[ETA]` stamp of every first send (`stamp_placement_eta`).

*Binding condition.* The code computes exactly

```text
   (a_i − τ_i)⁺ > 0   ⇔   a_i > max(2·s_i, 25 ms)
```

that is, whenever leg i's oldest outstanding charge is older than τ_i,
whatever the cause. A dark leg is one cause; on a leg that is up, any charge
whose release waits past τ_i is another (a loss burst, a delayed or lost ack;
the mechanism per row is not separated here, only the condition and its bind
rate). The term is therefore not an outage detector and the gauge does not say
"outage".
τ_i's provenance is the one in the table above (the §7.1 tail-sweep clock
read per leg, its 2 and 25 ms floor inherited from §11.2, no ceiling).
Measured with no dark leg and no stall (`sim_truth` rows 47581 and 47591: Auto
and Bulk, N = 1, 10 % loss, the `[STALL]` line of each row): `stall=` 0.0002
and 0.0001, mean 2 ms. The term binds on a leg that is up and lossy, rarely
and barely (a_i past τ_i by about 2 ms). The ifd rows 47541 (Auto, N = 1) and
47542 (Bulk, N = 2) read 0.0058 (mean 65 ms) and 0.0358 (mean 211 ms), but they
carry a 700 ms ack stall by construction (`SIM_BLACKOUT_DGRAM`), so they show
the term binding on a short stall below the death horizon, not on loss alone.
Readings taken before the gauge counted the stamp (over `place_costs`
evaluations alone) were higher for the same runs: the denominator grew, the
term did not move. Realtime does not call `place_costs` (its first send is
`best_source_path`), yet the term acts there through the stamp: it adds to
`E_picked`, a wire field and the sender's prediction, not to the pick, and the
gauge counts it (`sim_rejoin` T3-RT, dark leg, prints a number;
`stalled_leg_term_executes_at_realtime_through_the_stamp_seat`).

Prediction: the dark leg leaves the price within a_0 ≈ τ_0 + (E_1 − E_0)
of its first unconfirmed charge (about 25 + 20 ms at c8), so a dark leg
costs at most about one DIAG interval of goodput at light load. Measured
with the term (same metric: the first instant from which goodput holds half
of min(pre-outage rate, leg 1's rate) for 3 s; main in brackets), Auto,
seed 301 unless named: leg 0 cut c2s 27 s at 6 Mbit/s 0.00 s at seeds 301,
302 and 303 (14.3, 14.5, 12.0 s); at 19 Mbit/s 1.5 s (23.5 s); at 40 Mbit/s
0.5 s (10.5 s); with leg 1 at 60 ms one way, 6 Mbit/s, 0.5 s (10.5 s);
both directions cut at 15 Mbit/s 0.00 s (19.0 s); a 3 s cut at 15 Mbit/s
0.00 s (3.5 s), with leg 0 back in use after the restore. Without an outage the
term binds rarely: against main, `sim_preset_identity` is byte-identical on
all 30 cells, `sim_full_store` B/A/R W256 s301–310 on 29 of 30 rows (Bulk
s302 differs late in the row and completes 0.03 s sooner; the term binds
on 0.1–0.2 % of leg evaluations at that load), and every `sim_rejoin` row
without an outage; with leg 1 at 60 or 120 ms one way and no outage it
binds on 0.02–0.09 % (0.11–0.21 % with the 100 ms ceiling). At N = 1 an
outage moves no placement: the `[ETA]` stamp carries E_i on the wire, so
the stamp, the gauges that read it and a few bytes of wire timing move,
and the final accounts are identical.

| symbol | source | refresh | at idle (I_i = 0) |
|---|---|---|---|
| I_i | the datagrams of path i sent and not yet acknowledged or declared lost, I_i = n_i − E_i − T_i (defined below the table); held as `PathState.in_flight`, charged once per per-path sequence taken, released by the WindowAck's `d_expected` and by the expiry sweep | every hand-off and ack | 0, so the term (I_i/W_i)·s_i is exactly 0 whatever s_i holds |
| W_i | `PathState.cwnd` (Copa), `max(1)` (cannot bind: MIN_CWND ≥ 1) | Copa update | unused |
| s_i | `srtt_of(i)`: Copa app-echo EWMA, or the `RWM_COLD_PLACE` best-measured value, or the 50 ms seed | leg i's echoes | frozen, multiplied by 0 |
| ŵ_i | quinn's packet-timed smoothed RTT of leg i's connection (`PathView.rtt_us` via `QuicTransport::wire_rtt`), mirrored into `PathState` for every leg at every ack batch (any leg) and every path report | quinn's own ack-eliciting traffic, independent of our symbols. Observed moving on idle legs: c1d 3 042 → 2 792 → 2 643 µs, c8 DEF256 p1 42 → 46 → 44 → 45 ms | the leg's network transit, including any standing queue in the network (delivery delay, which placement prices), with no local dwell |
| ε̂_i | `estimator.loss_rate()` (EWMA, starts at 0) | loss reports | frozen, never above the last measurement, and 0 if never measured |
| ref | min over active legs of s_j, 1 ms floor | — | a scale common to all legs (no differential); a frozen small s_j sharpens the softmax, never excludes a leg |
| r_i, V_i, X_i | unchanged; X_i's arrival reads this E_i, and F̂ is built from the stamp of the same E_i | — | — |

**The in-flight count I_i** (ledger E15, `docs/derivations/inflight-count.md`
§5). The sentence: I_i is the number of datagrams of path i handed to the
transport and not yet acknowledged or declared lost. As one expression:

```text
   I_i(t)  =  n_i(t)  −  E_i(t)  −  T_i(t)
   T_i(t)  =  #{ sequences above the highest seen on path i, sent before t − H_i }
```

- n_i: per-path sequences taken, i.e. datagrams handed to the transport on
  path i, including those still in quinn's queue. *Measured:* the sender's
  `BatchCounter` slot for path i, +1 per hand-off.
- E_i: path-i sequences at or below the highest one the receiver has seen,
  as of the latest WindowAck applied; each has arrived or been counted
  lost. *Measured:* the receiver's `PathBatchTracker::total_expected`
  (keyed on `path_seq`), carried as `cum_expected`, held as
  `PathState::ack_cum_expected`.
- T_i: the lost tail, datagrams sent after the highest one seen and older
  than the loss horizon H_i. Under steady flow T_i ≈ 0; on an idle tail it
  is the whole correction. H_i is the engine's own loss horizon (candidate:
  `mp_time_threshold_split`, RFC 9002's 9/8·srtt with the recovery plane's
  floor). *Not shipped as a term:* see the sweep below.
- Shape: per path, order 1 in the path count, never negative, exact by
  telescoping, in datagrams (one symbol per window datagram); no δ, ρ or
  hint input, no constant.

The shipped count is a charge log, not this expression. It equals the
expression iff (1) every sequence taken is charged, (2) no charge is swept
by time and then also released by its ack, (3) nothing else writes the
count, and (4) no path-recovery reset happens while data is outstanding.
`model-fix-inflight-count` makes (1) and (3) hold by construction: one
helper takes the sequence and charges it (the SACK-gap retransmit and the
NACK repair margin were uncharged before), and the report task's leak guard
(`in_flight −= in_flight/4` while above cwnd, every 2 s) is deleted. The
shipped tail release is the sweep `expire_in_flight` at
`max(4·srtt, 250 ms)`, not H_i; its 4 and 250 ms, and the saturating floor
of `release_in_flight`, have no provenance and are recorded debt, each
bind-gauged in `[DIAG]` (`swp=`, `rwz=`), with the count beside n_i − E_i
(`ifd=`).

The `[ETA]` arrival stamp (`emit_source.rs`, `E_picked`) is the shipped E:
`stamp_placement_eta` reads the same `E_i` the price does (one seat,
`Scheduler::place_e`), including the `RWM_COLD_PLACE` value of s_i. The
stamp therefore predicts what placement priced, and the receiver's residual
(realized − predicted) measures that quantity. Before §41b the stamp kept
the frozen-srtt E under the then-optional wire base, so its predictor
differed from the law's by (½ + ε̂_i)·(s_i − ŵ_i), the local dwell that
`rtt` − `wrtt` reports; that gap is gone. The stamp feeds only gauges
(`[ETA]`, `[LAT]`) and F̂, which only the default-off X_i reads, so at N = 1
the base changes nothing except the ŵ mirror reads. (The derived-temperature
arm `RWM_PLACE_T_DERIVED`, since removed, read σ̂_e off this stream.) A test (`eta_stamp_is_the_priced_e`) pins stamp
and price to each other.

*Bind gauges.* Each clamp or fallback gets a gauge, on the `[ETA]
site=sender` line unless noted.
- The ref floor: `ref_fl=`, the fraction of evaluations where 1 ms binds.
  Predicted 0, since every cell's min srtt is ≥ 2 ms.
- The r clamp: `cold_r=` (exists). It measured 0.
- The ŵ fallback: `w_cold=`, the fraction of evaluations where wire_i was
  absent.
- The seed in s_i: `cold_ge=` (exists).
- There is no argmin-moved witness: it compared the wire base's argmin with
  the frozen-srtt base's, which the engine no longer computes. The wire
  base's execution is witnessed by `w_cold=` (the fallback taken, so the
  wire reads are live when it is below 1) and by the unit tests that pin
  its absolute values at every anchor.
- On `[DIAG]`, `p<i>: … wpl_us=` is the ŵ_i the scheduler holds, so it can
  be read beside `wrtt`.

*No mode bit.* The base is one expression for every leg, every δ and every
path count. N = 1 gives P = 1 (single-path cells are untouched by
construction). δ enters only through w_bw(δ), unchanged, and ρ does not
enter. The `?:` chain is an information-availability fallback, as in
`srtt_of`, and selects no law.

*Units: ref and the base's clock (status §38 amendment 2).* The base is
wire-clocked and ref = min_j s_j is echo-clocked. That does not mix units
inside a cost: every term is in seconds, and ref divides every term of
every leg by the same number. So ref sets only the softmax's temperature in
seconds, T_p·ref. Switching ref to the base's clock, ref = max(min_j ŵ_j,
1 ms), rescales every gap by min s / min ŵ and creates no shift of its own.
- On the 11 fresh c8 rows it moves the per-row median shifts by ≤ 0.4 nats,
  because the fast leg (the ref leg) has s ≈ ŵ.
- On the locked rows it widens the base's gaps to −10.4…+0.2 (c1d,
  ×2.3–8) and −0.9…+4.0 (c8). Every lock-out is still cured.
- What it would change is the temperature wherever dwell makes s ≫ ŵ on
  every leg. At c1d default (s ≈ 20–45 ms, ŵ ≈ 3 ms) the softmax would
  sharpen ×7–15 on queue differences. That is a second mechanism, a change
  to T_p, not to the lock-out, and it belongs to T_p's derived form,
  T_p·ref = (√6/π)·σ̂_e, in which ref cancels.
- So the base keeps ref. When dwell dominates, the queue term (I_i/W_i)·s_i
  carries most of the cost difference, and that is intended: the
  frozen-srtt base counted the same dwell a second time.

*Fixed point, c1d (symmetric legs).* Both legs read ŵ = 2–8 ms on every p34
and p27 row, and ε̂ = 0, so c_1 − c_0 = (I_1·s_1/W_1 − I_0·s_0/W_0)/ref +
½·(ŵ_1 − ŵ_0)/ref. Each leg's own cost rises strictly with its own load,
because ∂c_i/∂I_i = s_i/(W_i·ref) > 0 and s_i itself rises with load. For two legs,
φ_1 = σ((c_0 − c_1)/T_p) is a decreasing function of φ_1, so it has exactly
one fixed point, φ_1 = ½ at equal state.
- The lock-out state (I_1 = 0) gives c_1 − c_0 = ½·(ŵ_1 − ŵ_0)/ref −
  I_0·s_0/(W_0·ref). On the locked rows the first part, divided by T_p,
  is −1.3 to +0.1 nats, so φ_1 ≥ 0.47 there even at I_0 = 0. It is not a
  fixed point.
- The frozen-srtt law had a second, absorbing fixed point at the same state:
  +35 to +116 nats on the locked rows.
- That fixed point is the one-leg state, and one-leg rows ran faster.
  Within a cap (p34 means), locked rows ran ahead of two-leg rows by +3.2 %
  (768), +1.6 % (1024), +10.1 % (1536, with the partial row, against the s42
  r2 two-leg row) and +16.0 % (2048).
  Behind this is the receiver: one-leg rows ran ×1.35 μ_R.
- The corrected law removes that point. Its c1d goodput cost is measured
  and stated in §38, not hidden. Pricing the receiver's per-leg cost is
  the law-level fix and is not attempted here.

*Fixed point, c8 (heterogeneous legs: c2 100 Mbit 5 ± 3 ms, c3 20 Mbit
20 ± 5 ms).* Placement builds the fast leg's netem queue, and the price
reads it back: ŵ_0 rises from 14 ms at cap 128 to 86–105 ms at 2048. That
loop is negative feedback. Load on leg 0 raises s_0 and ŵ_0 together, so
∂c_0/∂φ_0 > 0, and the one-crossing argument above applies: one stable
equilibrium.
- The circularity is harmless because the S it reads is live. It drains
  with the load, and quinn sees it drain, because the leg keeps carrying.
- On the 11 fresh c8 rows the wire base moves g by the local dwell only, δg =
  [(½+ε̂_1)(ŵ_1 − s_1) − (½+ε̂_0)(ŵ_0 − s_0)]/(ref·T_p). δg does not depend on
  the load, so it is evaluated on every in-transfer `[DIAG]` line. The
  per-row medians are −0.2 to −0.5 nats at caps 128–512, −0.9 at 768, −2.5
  and −1.3 at 1 024, and +1.0 and +0.1 at 2 048.
  - An earlier version of this paragraph took δg from each row's medians
    of s and ŵ and read −2.6 at DEF192 s42 (an open-loop 5.7 % → 45 %).
    That row is not stationary: its fast leg froze at 416 ms against
    `wrtt` 23 from 1.0 to 2.5 s while the slow leg carried everything, and
    then the roles swapped. Medians across the two phases describe neither,
    and per line its median shift is −0.43.
  - The 1 024 rows oscillate within each 250 ms window between a loaded
    and an idle slow leg. In the idle phases its echo srtt holds up to
    130 ms of local dwell above ŵ (e.g. `rtt` 305 against `wrtt` 172), and
    the wire base reads that stale dwell lower, which is the correction itself.
    These rows already sit at capacity share (0.156–0.160 against 0.167),
    the regime of the c8 default cell, whose share clause (±0.03) §38
    gates.
  - Shifts are open-loop and evaluated at I_A = 0, so they are upper
    bounds on a share move. The slow leg's own queue term rises as it takes
    load; closed-loop shares are not computed, because per-leg W_i is not
    in the ledgers.
- The low slow-leg share at caps 128–192 (1.7–5.7 %) comes from fresh prices
  (`rtt` − `wrtt` = 2 ms on three of the four rows). Where echo and wire agree
  it is unchanged by construction: when s_i = ŵ_i on
  every leg, the wire base's cost equals the frozen-srtt cost exactly (test
  `wire_equal_to_echo_prices_the_echo_srtt`).
- On the 5 locked c8 rows the gap falls from +17…+57 to −0.7…+3.8 at
  I_0 = 0, so the slow leg is sampled again. The c8 MAIN default rows (§32:
  share 0.175–0.185, slow-leg `rtt` within 7 % of `wrtt`) are the wire base's predicted equilibrium.

*Staleness, what keeps each input fresh.*
- RTprop: Copa's 10 s windowed min. `expire_old_samples` runs only inside
  `record_rtt`, so an idle leg expires nothing and holds its lower envelope.
  That stale value is optimistic, never absorbing.
  - Under a standing queue held for more than 10 s while loaded, it expires
    upward. A leg that then idles holds the inflated floor, which is
    pessimistic.
  - The ledgers cannot show this, because their transfers last ≤ 9 s.
  - The locked c8 legs read 42–52 ms against 32–44 fresh, because their
    only samples were the start-up spike.
  - The corrected price does not read RTprop. The store law and X_i's H_s do.
  - The only cure that keeps a windowed min honest is a drain probe (BBR's
    ProbeRTT), and that is a mode (§24 O1).
- ŵ_i: refreshed by quinn, not by us. Its residual risk is a leg that idles
  while its own netem queue is still in quinn's EWMA. At c8 default the slow
  leg reads ŵ_1 = 245–366 ms while carrying, and after the transfer it
  decays slowly (269 → 216 ms over 0.8 s, c8 MAIN s42 r1). The wire base prices
  that leg fresh while it carries, so §38 reports the idle-leg ŵ decay as a
  witness rather than assuming it.
  - *Idle refresh rate (status §46).* Quinn samples only when one of its own
    ack-eliciting packets is acked. On an idle leg those packets are the 2 s
    `PathReport` + `Ping` and the `Pong` that answers the peer's 2 s `Ping`.
    No keep-alive is set.
    - That gives 2–3 samples per 2 s (derived). At that rate a leg's excess
      over its true RTT halves in about 3.5–5 s and falls to 10 % in
      11–17 s.
    - Only the Pong's 1 per 2 s is measured: the frozen leg's `dgq tx` on
      §38's locked c8 rows. At that floor the times are about 10 s and 34 s.
    - The old base had no idle refresh at all, because broadcast acks carry
      echo 0.
    - Status §46 registers the path event that tells the two apart.
- I_i: live. The residual frozen term is (I_i/W_i)·s_i on a leg whose
  in_flight is stuck above 0 without echoes. Every locked ledger leg read
  `infl=0`.

*Result: shipped (status §38, §41, §41b; user ruling 2026-11-10, ADR-0073).*
- It cures the absorbing lock-out. At the four static cells (c1d 1536,
  c8 192, 256, 512; 24 rows per arm) 0 wire-base rows locked, against 10
  frozen-base rows (5, 1, 3, 1). c8 256 goodput rose 90.4 → 95.1 Mbit/s
  (+5.2 %).
- §38 scored `REGRESSES-AT(c1s-400@def)`: client CPU per GB at the c1s
  control +2.5 % against a 2.4 % tolerance, ranges disjoint. The cause was
  the then-optional `place_costs` call's overhead, about 360 ns per call,
  not the mirror and not the law.
- §41 made the witness allocation-free: 0 extra heap blocks per
  `place_costs` (test `place_costs_allocates_exactly_its_result_vec`), and
  the c1s CPU cost read +0.8 %.
- §41b scored the gate-off binary against main under an A/A-calibrated
  guard: GATE PASS, p = 0.7195. The wire arm itself read p = 0.9316, with
  every §21 reading WITHIN and c1s client CPU +0.0 %, c1d +0.2 %.
- At the default law neither base locked (0 of 6 at c1d and c8), so no
  benefit was measured where the base ships; the measured benefit sits at
  static caps. It ships because the user ruled so on the evidence above,
  and the frozen-srtt base's absorbing fixed point is removed with it.
- **Not tested off Bulk or at four paths.** The cells above are the Bulk
  point at N = 2 (c1s as the N = 1 control); the base is one expression
  continuous in δ and N by construction, but those regions are untested.

### 5.8 The generation seat

A bulk object can also be coded in **generations**: a pinned anchor and
width G (`RWM_GEN` = 384), repairs over the whole generation, M* generations
in flight. The unified decoder block-diagonalises on this aligned wire and
matches the generation machine's cost. Two corrections made the seat viable.
The coded-only wire (every symbol a combination) made every degree of freedom
arrive dense at both ends, O(G²·S); the systematic-repair wire sends source as
primary and codes only the deficit, O(k·G·S + k³), and doubled single-path
goodput. And a sparse per-pivot decoder ran 6–38× slower than a dense
GF(256) Gauss–Jordan with SIMD multiply-accumulate; the dense decoder clears
the link rate at G = 384. The seat is not in the default machine (generation
coding is a CLI flag), its repair budget is a constant floor (0.15
systematic, 0.20 coded) rather than r*, and it is where the depth term M* of
Section 5.3 engages.

### 5.9 Correction accounting across paths

All paths share one source stream, one retransmit store and one coding
window, so a correction on any path can recover a loss on any other.

* **Correction deficit.** `deficit = Σ_{unacked s} ε_path(s)`: each sent
  symbol adds its path's loss rate and each acknowledgement removes it. Lost
  corrections add to the deficit, which is why the IT minimum is ε/(1 − ε)
  (the geometric chain ε + ε² + …). With source on path A and corrections on
  path B the equilibrium is `r = ε_A/(1 − ε_B)`.
* **Cross-path diversity.** A correction on B survives a burst on A; for
  independent paths P(both fail) = ε_A·ε_B, so a 10 %-loss path protected from
  a 2 %-loss path fails 0.2 % of the time.
* **Interleaving.** Source and corrections must not be separated by path: a
  burst on a source-only path has no interleaved corrections to survive it.

The deficit is analytic only: the engine keeps no deficit counter (the
unread `CorrectionDeficit` tracker was removed, simplification batch 1).

### 5.10 One pipeline, not mode switching

Keeping two pipelines and switching between them is the defect, for four
measured reasons.

1. **No cross-code algebra.** A repair of one code cannot help decode
   another's in-flight data, so a mid-stream switch strands every in-flight
   symbol or forces a drain. A window-mode backend switch that restarted
   sequence numbers left the acknowledgement machinery blind for a full
   window and wedged an inner TCP for minutes.
2. **State does not transfer.** A block ledger keyed by (block, batch) means
   nothing to per-sequence SACK state.
3. **Threshold selectors oscillate.** A backend chosen by hard loss
   thresholds with a debounce buys periodic switches when ε̂ sits near a
   threshold.
4. **Two pipelines are built twice and debugged never.** Window mode's
   reactive repair path was once dead code (no NACK producer) while the block
   pipeline received pacing and ARQ.

The resolution is one pipeline parameterised by retention, span, window and
the (δ, ρ, r) triangle, with codecs chosen per stream at setup and never
switched mid-stream. Its last instance, the Bulk/Auto block default, was
removed in `dacfd7c` (ADR-0069): there is now one pipeline.

**The start-up echoes read no hint** (roadmap `rate-hint-config-branch`). The
pipeline's setup echoed which machine runs through a hint branch: at the
Realtime hint it printed the span-machine line and skipped the
retain-until-acked line, at the other hints the reverse. Both lines now print
by their own condition at every hint:

```text
   span-machine echo       at every (δ, ρ)        "RWM_UNIFIED: Realtime rides the RLC span machine ..."
   retain-until-acked echo at every (δ, λ) (ρ = 1 only, ADR-0098 (b))   "reliable window mode (retain until acked): ..."
```

There is no law and no formula here: neither echo takes δ, so the output is
constant in δ, and the old branch selected log text, not behaviour (the
socket traces are identical before and after at every named point). The
change is in what a log witnesses: a Realtime row run with
`--window-reliable` now prints the retain line its retention earns, and a Bulk
or Auto row prints the span-machine line, which was always true of it. The
span-machine string keeps its bytes because the L1 parsers match it as a
witness (`place38_parse.py`, `s67_score.py`, `plan64.py`); those parsers read
it only on Realtime rows, so printing it at every hint fails none of them.
The retain line is ρ-keyed text, counted as D1 by `rho_deny_list.rs`.


### 5.11 Per-stream contracts

A tunnel commits to one point of the triangle. It cannot carry a tight-δ
realtime flow and a loose-δ bulk flow over the same paths at the same time
with each getting its own contract. The unified code makes the remedy
straightforward to state, although it is not built:

* give each stream m its own coding context and triangle (δ_m, ρ_m, r_m,
  W_m), with W_m from `derive_window` and r_m from the rate law at δ_m;
* independent coding is budget isolation: a bulk stream's loss burst draws
  down only its own repairs;
* the placement law gains a per-stream weight and an urgency term, for
  example the exposure kernel χ evaluated at the stream's δ_m and remaining
  slack, so a symbol about to become serial for a tight-δ stream outranks a
  bulk symbol with slack.

Per-stream contexts lose cross-stream coding gain: a shared window over
streams A ∪ B has an O(1/√W) smaller margin. Against that, a shared window
lets a loose-δ burst consume the tight stream's repairs, a categorical breach
of the tight contract. Isolation is preferable whenever the streams' δ differ
materially; equal-δ streams should share a window, which is one stream at a
larger W. Unequal error protection (one window, coefficients weighted toward
the tight stream) keeps the coding gain at the cost of a coupled encoder.
With one stream the construction reduces to the present machine.

### 5.12 Leg liveness

*Status: the death rule is on main; rejoin (attempts, the verified-Handshake
arrival, close kinds and the client's session end) is built on branch
`rejoin-build`, not merged and not yet guarded on the VM (ADR-0085, Accepted;
derivation `docs/derivations/leg-liveness.md` §8, build record
`docs/derivations/leg-rejoin-owner-loop.md`).*

"Leg i is live while its last arrival is younger than H_dead; only live legs get
placement and count in the store's ceiling. A leg is attempted when it is
not live, or when its transport connection is lost or closed for any reason
but a deliberate one; a leg its peer closes deliberately is ended. The
accepting end closes a leg's current generation at its own death verdict
(DEAD), so the dialling end, which a one-way outage can leave still hearing
it, attempts at once. The
dialling end keeps one rejoin attempt pending at a time and starts one every
T_a; an attempt is dropped T_a after the last packet it heard. Any Handshake
read whose proof of the session's token verifies is an arrival, and a
Handshake crosses the leg in both directions, so a leg that can carry data
again is live at both ends within T_a + 2·RTT_i, valid while RTT_i < T_a.
The client gives up when no leg has had an arrival for T_end":

```text
   live_i(t)     ⇔  t − a_i(t) ≤ H_dead                                   checked on the report tick, every T_rep; the scheduler's active flag: placement and the store's N read it
   ended_i       ⇐  closed_i(g_i, PATH_REMOVED ∨ SESSION_END)         no death, no attempt
   lost_i(g_i)   ⇔  the current generation is lost or closed, ¬ended_i  any timeout, reset, error or close code other than PATH_REMOVED, SESSION_END
   close_i       ⇐  ¬live_i at the accepting end                        it closes g_i with DEAD at its verdict; at the dialler that is lost_i(g_i), so attempt_i holds one RTT later
   attempt_i     ⇐  ¬live_i  ∨  lost_i(g_i)                           a death; the first death is the first instant attempt_i holds for any i
   start_i(t)    ⇔  attempt_i ∧ ¬ended_i ∧ dialler_i ∧ no attempt pending on i ∧ t − s_last,i ≥ T_a
   abandon_j(t)  ⇔  t − max(s_j, r_j) ≥ T_a
   a_i           ←  max(a_i, t_read)      at a Handshake read on leg i whose proof verifies
   end_client    ⇔  t − maxᵢ aᵢ(t) > T_end     checked on the report tick: fires within T_end + T_rep of the last arrival
   T_back        ≤  T_a + 2·RTT_i + λ_s   valid while RTT_i < T_a and the leg is loss-free after the outage; λ_s the lag until the sender applies the stamp
   d_dial        ≤  T_a + 2·RTT_i                  dead dwell at the dialling end, from its verdict to its revival (T_back; the median is 2 attempts)
   d_accept      ≤  max(t_e − t_v, RTT_i) + T_a + 2·RTT_i   dead dwell at the accepting end when it died first (verdict at t_v, restore at t_e): its DEAD close reaches the dialler one RTT after t_v if the dialler's direction still delivers, and the dialler's first attempt after the restore completes within T_back
   rtt0_i        =  clamp(srtt_i, g, R₀)          the rejoin handshake's initial RTT, at both ends: an attempt's dial and a candidate's accept
   PTO₀,i        =  3·rtt0_i                       the handshake's first probe timeout, before any RTT sample on the new connection
   T_hs(n)       =  2·RTT_i + PTO₀,i·(2^n − 1)      an attempt's QUIC handshake plus Handshake exchange with n lost handshake rounds (n = 0: the loss-free T_back term)
   B_dead        =  1 200 B · (2 + 2·⌊log₂(T_a/PTO₀,i + 1)⌋) / T_a     client bytes per dead-leg second, long run: 2 400 B/s at rtt0 = R₀, 12 000 B/s at rtt0 = g
```

| symbol | provenance |
|---|---|
| d_dial, d_accept | derived (`leg-liveness.md` §8.1, "Return time per side"): the accepting end goes silent at its own verdict, the dialling end's verdict follows H_dead later, and the accepting end returns when the first attempt after that verdict completes. Decision (2026-12-03): the extra H_dead was accepted for one round. **Removed 2026-12-14** (`rec-liveness-oneway-gap`, release blocker H3): the acceptor's verdict now reaches the dialler as its DEAD close. Before it, a one-way outage that froze the dialler's transmit (its window full, only doubling probes) left the leg down until the dialler's own verdict, H_dead after the acceptor's (VM rj3r s715: 5.3 s after the restore), or the next probe rung after the restore (sim, N = 1, 40 Mbit/s, c2s 8 s, s301: 1.0 s, then the stranded window's drain, 4.5 s in all). The two are separate predictions, never pooled |
| DEAD | close code 7 (ADR-0085's close-code table, amended): "the end that sent it judged the leg dead". No wire-format change: a peer that predates the code reads any unknown application code as a death (`LostKind::class`), which is the reaction asked for. Only the accepting end sends it: the dialler acts on its own verdict by dialling, and the acceptor cannot dial, so its verdict is the one that has to travel |
| a_i | measured: the latest arrival on leg i, any data or control message (`Scheduler::touch_path_at`). Not only a `PathReport`: data arrivals touch too |
| H_dead = 6 s | **none** (`DEAD_PATH_TIMEOUT`; ledger R10, UNDERIVED; Section 11.2) |
| T_rep = 2 s | `REPORT_INTERVAL`, "RTCP-style": cited by analogy, not derived |
| g_i | state: leg i's connection generation; a close or loss of a superseded generation is ignored |
| lost_i, closed_i | the transport's error variant and application close code on the current generation (ADR-0085 item 7). One rule: every loss or close of the current generation other than PATH_REMOVED and SESSION_END is a death |
| dialler_i | role: the end that dialled the leg's first connection (the client). Not a dial |
| s_j, r_j | measured: attempt j's start, and the last packet heard on it (none before the first) |
| T_a = 2 s | **declared** by the coordinator under the owner's delegation, with review (2026-12-03). Its cost B_dead is a consequence, reported against its bound |
| T_end | **declared**: the client's own `quic_idle_timeout` (`QUIC_IDLE_TIMEOUT`, 30 s by default; a config option is owed). Only the client reads it. Quinn closes a connection at the negotiated minimum of both ends' values (RFC 9000 §10.1), which equals T_end when both ends keep the default |
| λ_s | the sender applies the stamp at its next loop; after a death a revive command wakes it (`leg-rejoin-owner-loop.md` §3.8), so λ_s is one sender iteration, not a report tick |
| RTT_i | measured; 2·RTT_i is the QUIC handshake plus the raptorpath Handshake exchange |
| PTO₀,i = 3·rtt0_i | quinn-proto 0.11 `RttEstimator::new`: before the first sample rtt = rtt0 and rttvar = rtt0/2, so `pto_base` = rtt0 + 4·rtt0/2; Initial and Handshake spaces add no ack delay; then doubling, 2 probes per PTO (RFC 9002 §6.2). At rtt0 = R₀ it is the 1.0 s the rejoin VM guard measured (39 of 41 attempts whose Initial left in the blackout completed 1.02–1.17 s after their start) |
| srtt_i | measured: leg i's smoothed RTT as published by its owner (`PathView::rtt`, quinn's `rtt.get()` of the current generation), **latched at that end's death verdict** (the last pre-outage value), at each end its own. A candidate or attempt that starts with no latch (no death verdict since the current generation began) reads the published value at its start. The value at the attempt's start or the `Incoming`'s arrival is not used, because the old generation is still open after the outage. Its first ACKs after the restore carry samples of the whole stall: the stored rejoin VM rows `rj4` s950, s214 and s476 show the server's old-generation RTT at 288, 559 and 586 ms at the swap, against 11-12 ms before. A candidate that read that value would clamp at R₀ and lose the change. None before the first publish: then rtt0 = R₀ |
| k = 1 (no margin factor) | cited: RFC 9002 §6.2.2, "resumed connections over the same network MAY use the previous connection's final smoothed RTT value as the resumed connection's initial RTT". The margin is the PTO's own: a probe is spurious only if the path's RTT after the outage exceeds 3·srtt_i, and a spurious probe costs two padded datagrams, while an overestimate costs a whole PTO per lost round |
| g = 1 ms | cited: RFC 9002 §6.1.2 kGranularity (quinn's `TIMER_GRANULARITY`). Its cost is B_dead at the floor, 9 probe rounds per attempt, reported against the bound above. Bind gauge: `[RJ]` `rtt0_lo` |
| R₀ = 333 ms | cited: RFC 9002 §6.2.2 kInitialRtt (quinn's default `initial_rtt`). Declared as the ceiling so that no rejoin probes later than the cold start did (a standing queue at the death can inflate srtt_i). Bind gauges: `[RJ]` `rtt0_hi` (srtt_i ≥ R₀) and `rtt0_cold` (no srtt_i) |
| n | measured per attempt: the lost handshake rounds. Witness `[RJ]` `hs_us` (the last attempt's or candidate's QUIC handshake, start to established) and `hs_rtt0` |
| 1 200 B | RFC 9000 §14.1: a client Initial is padded to ≥ 1 200 B |
| 2 + 2·⌊…⌋ | per dead attempt: its Initial, two probes per PTO round j with PTO₀·(2^j − 1) < T_a (quinn-proto 0.11 `on_loss_detection_timeout`), and the padded close-only Initial quinn sends when the attempt is dropped at its release (`implicit_close`). Measured: `[RJ]` `hs_tx`; `sim_rejoin` T9 at rtt0 = 11.2 ms, 35 released attempts × 12 datagrams × 1 200 B exactly (formula: 12). The close was missing from this line before 2026-12-08, so the earlier 1 800 B/s was 2 400 B/s |
| token, proof | ADR-0085: HMAC-SHA256 keyed by the session's token over the new connection's TLS exporter |

The rules read per-leg liveness, connection state, the leg's measured RTT
and declared constants only: no δ, no ρ, no hint and no path count.
The rejoin handshake's timers come from the leg it rejoins (derivation
`leg-rejoin-owner-loop.md` §3.9): on quinn's cold start one and two lost
rounds cost 1 s and 3 s, so a burst right after the restore takes a rejoin
past T_back (the rejoin VM guard's row s534: 2.96 s); with rtt0 = srtt they
cost 3·srtt and 9·srtt. At N = 1 the only leg can die
and is attempted like any other; no `if N == 1` is needed.
Liveness and attempts are separate predicates: no signal goes from the
transport to the scheduler, so a lost generation keeps receiving placement
until its arrivals have been silent for H_dead. SESSION_END ends every leg at
both ends without a death; the client then ends, the server stays up with
its one session and refuses new ones. At N ≥ 2 the
other legs' arrivals keep the session alive, so an outage of one leg is
bounded by T_back; at N = 1 the session survives an outage of length D iff
D + T_a + 2·RTT < T_end. Before the first death only the stamp acts: the
session's first verified Handshake read is the leg's first arrival, where
main seeds the clock when the initial path is added, before its handshake
(`net/mod.rs:750`), so a_i starts later by the handshake's wait.

**What a death costs the store.** The pooled ceiling counts live legs
(Section 6.1's N, `max(n_live, 1)·knee`); a death evicts nothing, and the
symbols placed on the dead leg stay retained until acknowledged. The ceiling
reaches the source only through the intake pause, which runs on the reliable
branch only (`tx_paused = reliable ∧ …`): an existing ρ = 1 debt
(Section 11.3, row "source bound"), not part of this rule. So the store
statement is a ρ = 1 statement. **What a dead leg costs the store at ρ < 1 is
not derived.** The clamp `max(n_live, 1)` binds when every leg is dead and
has no bind gauge yet (owed: report ticks with n_live = 0).

**Session start (ADR-0089, accepted; built on branch `rel-start-missing`).** *Status: before this the
engine connected or accepted its legs one after another and started only when every leg had joined. A down
leg ended the client after quinn's idle timeout (30 s, "timed out"), and the server waited in that leg's
accept forever (`net/mod.rs` start loop; roadmap `rel-start-with-missing-path`). Owner decision 2026-12-15: the
start bound is the derived T_a + T_hs below (about 2 s with leg 1 down, about 4 s with leg 0 down), not a
shorter one.*

"A configured leg is live only after it has joined, at its first verified
Handshake read; until then it gets no placement and does not count in N,
and it is attempted like a dead leg. Both ends start the engine at the
first join plus T_a, or earlier once every leg has joined. The client dials
its legs in index order, each after the previous leg's first attempt has
resolved, and proves the pre-shared key on one connection at a time. A
first attempt that hears nothing for T_a is released and the leg keeps
dialling; a first attempt that fails ends the start, as before. A client
with no joined leg gives up T_end after its first dial":

```text
   joined_i(t)   ⇔  a verified Handshake read on leg i at or before t        a_i is defined from then on
   live_i(t)     ⇔  joined_i(t)  ∧  t − a_i(t) ≤ H_dead                           an unjoined leg is not live, whatever H_dead
   t_go          =  min( max_i j_i ,  j_(1) + T_a )                           both ends; j_(1) the end's first join
   s_0,1 = t_0 ;   s_i,1 = min( e_{i−1} , t_go )                             client: leg i's first attempt; every leg is dialled by t_go
   e_i           =  min( j_i ,  s_i,1 + T_a  if no packet heard by then )     the first attempt resolves: join, or release for silence
   end_start     ⇔  ¬∃ i: joined_i  ∧  t − t_0 ≥ T_end                       client only
   opener        ⇐  token = ∅  ∧  QUIC handshake complete  ∧  no other proof under the key in flight
   t_go − t_0    ≤  (k + 1)·T_a + T_hs        k = down legs before the first up leg: T_a + T_hs with leg 1 down at N = 2, 2·T_a + T_hs with leg 0 down
```

| symbol | provenance |
|---|---|
| t_0 | measured: the client's first dial (the engine's start loop) |
| j_i, j_(1) | measured: leg i's first verified Handshake read (`first_generation`'s stamp); the earliest at that end |
| s_i,1 | measured: the start of leg i's first attempt |
| e_i | derived: the first attempt resolved (named e, not ρ: ρ is the retention dial). The release is rule `abandon_j` above with no packet heard; once a packet is heard the attempt keeps its handshake deadlines and ADR-0088's supersede redial |
| T_a, T_end, H_dead, T_hs | as above; no new symbol |
| opener | state: the session's single PSK slot (ADR-0089 decision 3). A PSK proof while the server holds a token supersedes that session (ADR-0088), so two token-less legs at once would evict the client's own session. Taken after the QUIC handshake, so a leg that cannot reach the server never holds it |

Shape: the rule reads per-leg join and attempt state and declared constants
only (no δ, no ρ, no hint, no path count); at N = 1 it is "start at the
join", with no branch. When every first attempt joins within T_a of the
first join, t_go is the last join, which is main's start: the all-up start
is unchanged. An unjoined leg never counts in N, so the store ceiling N·pool
only steps up, at the join, as at a revival; it never steps down at start.
The leg is used within T_a + 2·RTT of coming back (T_back), with no death
counted, since it never lived. The start bound is T_a + T_hs, not below
T_a: a start within one T_hs whatever is down needs every leg dialled at
once (every multi-leg trace moves) or a shorter constant (a law change).

**The death horizon is not derived.** A loss run that takes a
congestion-blocked sender's window leaves it only the transport's doubling
probe timeouts, so a silence's evidence grows as log τ, and its survival
falls as a power of τ:

```text
   S(τ)  =  (1 − p_bg)^(w + 2·m(τ) − 1),     m(τ) = ⌊log₂(τ/t₁ + 1)⌋
         ≈  S₀ · τ^(2·ln(1 − p_bg)/ln 2)          τ^(−1/2) at a per-datagram run of 6.3, τ⁻² at a per-skb run of 2
   H_ε   =  PTO · (2^m − 1),     m = ⌈(ln ε/ln(1 − p̂_bg) + 1 − w)/2⌉
```

Worked inputs: w = 4, PTO = t₁ = 47 ms (the traced c8 rows), p̂_bg = 0.5 give
H_ε = 0.7 s at ε = 10⁻³ and 24 s at ε = 10⁻⁶; w = 6 gives 0.33 s and 12 s.

| symbol | provenance |
|---|---|
| p_bg, p̂_bg | measured: the inverse mean loss run per datagram; p̂_bg is read from the leg's burst estimate frozen at the silence's onset (a live read would read the outage itself) |
| w | measured: datagrams in flight at the blocked window's floor, 4–6 in the c8 **simulator**. That floor is quinn's ProbeRtt window 0.75·b̂·RTT_min, and the sim's 1 ms clock caps quinn's per-packet b̂ at about 10 Mbit/s (`docs/derivations/quinn-bhat.md`), so w = 4–6 is a simulator artifact. On the VM the window is 256–729 datagrams and the death chain is absent (0 leg deaths in 474 stock-quinn c8 VM rows; 2026-12-03). The rejoin rule does not rest on it: one-way outages longer than the 30 s idle close lose a leg on any network |
| t₁, PTO | quinn's probe timeout, srtt + 4·rttvar + max_ack_delay (RFC 9002 §6.2.1), doubling per probe |
| 2 per round | quinn sends two probes per PTO |
| ε | declared: the false-death bound the horizon is asked to meet |

H_ε exists below the transport's idle timeout only for short runs: 0.7 s at
ε = 10⁻³ and 24 s at ε = 10⁻⁶ for p̂_bg = 0.5, hours for the simulator's
p̂_bg = 1/6.3. Rejoin is what makes a false death cheap: it then costs at most
T_back.

---

## 6. Flow Control

### 6.1 The pooled outstanding cap

On the reliable window seat the only brake on outstanding data is the store
cap: the sender stops reading source when
`store_len ≥ effective_store_cap` (the per-path cwnd gate is inactive by
default, `RWM_INFL_CAP = 0`). The store holds every sent symbol not yet
released (Section 6.3), so by Little's law the cap is a delivery rate times
a holding time. Per path the holding time is one RTprop of pipe plus the
standing queue the dial permits, q(δ)·RTprop. Summed over the N live paths,
for every N ≥ 1:

```text
   cap  =  clamp( (1 + q(δ)) · Σᵢ bwᵢ·RTpropᵢ ,  floor ,  N·knee )        N ≥ 1

   q(δ)  =  q_lo + (q_hi − q_lo) · ( b(δ) − ½ ) / (2 − ½)  =  (b(δ) + 1) / 30
```

Shape: symbols (sym/s × s); order 1 in N (a symmetric cell gives
N·(1 + q)·a, and the ceiling is linear too); non-decreasing in every bwᵢ
and RTpropᵢ; continuous and increasing in δ's b through q; no ρ input. No term
needs two paths: at N = 1 the sum has one term and the ceiling is 1·knee.

*The ceiling is declared (owner, 2026-12-07; derivation `docs/derivations/store-inputs-bbrrs.md` §8).* No honest link-rate or wire-time input exists for the ask (ledger E03, E04: Copa's `max_bw` and `min_rtt` read 7–24× the link and 7–19× the propagation delay under the sender's own queue; the wire controller's m̂ and b̂ are not store inputs, §5.4 of that note). The store law is therefore left open (F01 UNDERIVED) and the code ships this form, with the ceiling a declared resource bound outside the law:

```text
  cap  =  clamp( ⌈ask⌉ ,  10 ,  N · pool ) ,   ask = (1 + q(δ))·Σᵢ bwᵢ·RTpropᵢ ,   pool = 2 048 symbols per path
  cap  =  128 (boot) before any anchor exists
```

Shape as above: order 1 in N, non-decreasing in every input. Provenance of `pool` (`RWM_STORE_PATH_POOL`): *measured*, one static sweep, commit `5cace520` (2026-07-14), c7 at N = 2, goodput by the cap's per-path pool: 1 024 → 103, 2 048 → 123, 4 096 → 141, 8 192 → 144 Mbit/s. "2 048 per path" is 4 096 ÷ 2, good to a factor of two, from July's engine and therefore stale. It is not a memory limit (about 2.5 MB retained per path at 1.2 kB). Scope: measured at N = 2 only; whether the per-path value holds at N ≥ 3 is open (roadmap node `store-pool-n3`). Known limit: at 1 Gbit × 100 ms (BDP about 10 417 symbols) the ceiling would cap goodput below about 197 Mbit/s; this is computed, with no row behind it. While the inputs are dishonest the ceiling binds on 74–100 % of ticks at c2 and c8 (F01), so a result taken where `pin=` exceeds 0.5 is a result about the bound, not the law (MEASUREMENT DISCIPLINE 18). The bind fraction, the share of LATE ticks with cap = N·pool (`[SUMCAP] pin=`), is gauged and reported on every battery. E03 and E04 stay DISHONEST-INPUT in the ledger.

*Where ρ enters (derived, not shipped; status §23).* "ρ decides what the
store retains, not how much may be outstanding" is wrong under SACK-clocked
release (Section 6.3): a delivered symbol leaves the gate count at its SACK,
a lost one stays until its hole is resolved, by recovery on the retained
share ρ and by shedding at the latest at D(δ) on the rest. That residence is
the contract stall of Section 6.4, so Little's law on the hole population
adds, per path,

```text
   + ε̂ᵢ · bwᵢ · stall(δ, ρ, i) ,      stall = (1 − ρ)·D(δ) + ρ·(9/8 + 1)·SRTTᵢ
```

with ε̂ᵢ the path's fed loss estimate (measured; Section 11.3). Linear in ρ
with both terms always computed, so continuous across ρ → 1; its share is
ε̂·17/8·SRTT/((1 + q)·RTprop), < 0.3 % at c1 and ≈ 6–10 % at c2; its loop
gain through SRTT is ε̂·17/8 ≪ 1. It is not added while the law's rate input
is unsettled (below). On main the engine also has no ρ < 1 seat for it: the
EVICT path keeps no `sent_store` and `tx_paused` requires `reliable`, so
ρ < 1 runs with no outstanding gate at all (status §3.3).

*The source bound at every ρ (ADR-0084; engine change pending).* "The sender
stops reading source while the seqs it has sent and the receiver's frontier
has not yet passed, net of SACK-released ones, reach the pooled cap":

```text
   pause  ⇔  O ≥ cap  ∨  cwnd_full ,      O  =  (s_max + 1 − F) − |released|
```

- s_max, F: Section 6.3 (the highest seq sent, sender state; the newest
  `next_expected`, measured by the receiver).
- released: Section 6.3's count. SACK release requires `reliable` on main;
  ADR-0084 keeps it on the ρ = 1 arm only until its rewrite (Amendment 1,
  Section 11.3 row C2), so `released = ∅` at ρ < 1 and O over-counts the
  seqs received above the frontier: the safe side. **The bound therefore
  steps at ρ = 1 through its input, though its formula reads no ρ:**

  ```text
     Δ O  =  |released|_(ρ = 1)  ∈  [0, received_above]  ⊆  [0, s_max + 1 − F]
  ```

  bounded by the release law's own lower-bound property and by T7's
  `released ≡ 0` at ρ < 1 and `released ≤ received_above` at ρ = 1
  (ADR-0084 Amendment 1). It goes when C2 retires.
- cap: this section's law, which has no ρ input.
- cwnd_full: `∀ i ∈ live: in_flightᵢ ≥ cwndᵢ`, the per-path gate, unarmed by
  default and untouched.

At ρ = 1 on the plain arm the store holds exactly [F, s_max], so O equals
today's `store_len` and the bound is the one above; a per-tick equality pin
is owed with the engine change. At ρ < 1 it is the first outstanding bound
the evicting seat has had. The frontier there also advances by hold expiry
over holes, so O is drained by the receiver's give-ups as well as by
delivery and cannot deadlock on a lost seq. It has no ρ and no δ beyond the
cap's q(δ), so it is continuous by construction. It reverses `4c901536`'s
"EVICT mode never backpressures on retention": under overload the source is
delayed, ρ over δ. On real links the cap sits at its N·knee ceiling (ledger
F01, PINNED: 97–100 % of LATE ticks at every δ), so at ρ < 1 too the bound
acts as a constant outstanding cap until the store law's time form lands;
`[SUMCAP] pin=` is reported at ρ < 1 as its bind gauge.

"The sender keeps up with the offered load without delaying the source and
without breaking the contract only while":

```text
   λ_in · ( 1 − (1 − ρ − R)⁺ )  ≤  C ,      C  =  Σᵢ bwᵢ·(1 − ε̂ᵢ) / (1 + r)
```

- λ_in: measured, the offered source rate.
- C: derived, the source rate the live paths carry after the rate law's
  correction share; bwᵢ and ε̂ᵢ measured per path, r the rate law's
  (Section 4).
- (1 − ρ − R)⁺: the share of the budget left after FEC's predicted residue,
  the most a source-side thinning could abandon. That thinning is not built,
  so past this line the engine delays the source (Section 11.1).

`pooled_store_cap`, `pool_value_multiplier`, `codel_setpoint_q`
(`net/store_cap.rs`); gates `RWM_SUM_CAP` and `RWM_DELTA_CAP`, both on
by default. The sum runs over all live paths (`net::channel_paths`, the
channel's membership); before plan 2b it ran over `active_paths()`, the live
paths with spare congestion window, and `RWM_STORE_CAP_UNIFIED` (retired)
was the live-set arm. Under Copa-sole pass-through the anchor is Σ cwnd.
**Engine status:** the guard is removed (ADR-0072, code phase done): the law
runs at every N ≥ 1, and `RWM_STORE_PATHS = 0` re-runs the predecessor of
Section 6.2 at every N. The validation battery ran (status §18, §19) and
ADR-0072 is Accepted. Against a same-session main there is no N ≥ 2 move at
c1d or c8, c1s reads `PINNED` (the knee binds in 70 % of windows) and c2 reads
`INERT-AS-DERIVED`. The first run (status §18) read `REFUTED` through
`CONTROL-MOVED`, which §19 attributes to the cross-session reference (both arms
sat about 24 % below the earlier session, within 3 % of each other). The
recorded §18 verdict is not relabelled.

| symbol | value | provenance |
|---|---|---|
| Σᵢ bwᵢ·RTpropᵢ | per-path windowed-max rate × windowed-min RTT | measured anchors; the ack-interval sampler over-reads at c1 (below) |
| N | live paths | measured state (`net::channel_paths`); the same set the Σ ranges over |
| q_lo | 0.05 | cited: RFC 8289 §3.2, the conservative end of CoDel's derived 5–10 %-of-RTT setpoint band [RFC8289] |
| q_hi | 0.10 | cited: RFC 8289 §3.2, the Kleinrock peak-power end |
| b(δ) | ½ … 2 | derived (Section 5.4) |
| affine shape of q(b) | — | declared mapping between two cited endpoints and two dial endpoints, no free parameter; a log-linear map (Auto 7.07 %) is equally free of constants |
| floor | 10 | resource bound (bootstrap), derived: max(ANCHOR_MIN_SAMPLES·cadence, RFC 6928 IW); gauge `[SUMCAP] floor=` |
| knee | 2048 per path | resource bound, not a law term: a throughput knee, not a memory limit (retained payload at that value is ≈ 2.5 MB per path at 1.2 kB, far below any memory bound); declared by the owner 2026-12-07, measured at N = 2 only (N ≥ 3 open, `store-pool-n3`), stale (`RWM_STORE_PATH_POOL`, the 2026-07-14 static sweep, `5cace520`, Section 6.1); gauge `[SUMCAP] pin=` |

**No live path: the cap holds.** The law has no term while no live path
has a warm anchor: at boot, and from the moment the last live leg dies (at
N = 1, the end's own death verdict) until a leg is live again. Over its
whole run the sender's cap is one rule, in both seats (the Σ-anchor seat and
the Copa-sole Σ cwnd seat):

```text
   cap(t)  =  law(t)      while  Σᵢ bwᵢ·RTpropᵢ > 0        (the law above, N ≥ 1)
   cap(t)  =  cap(t⁻)     otherwise                         (held)
   cap(0)  =  boot                                          (initial condition only)
```

- cap(t⁻): the cap's own last value; declared, no constant. Nothing is
  sent while no leg is live, so the held value only decides what the first
  refresh after a revival (a rejoin swap, an engine revive) starts from.
- boot: `RWM_STORE_BOOT` = 128, unprovenanced (Section 6.2); it is the value
  before the first anchor and is never re-entered.

Shape: no step in time at a death; no input but the law's and the cap's own
last value; no path count. The predecessor fell back to the boot value at
every refresh with an empty Σ (Section 6.2's cliff), so the cap jumped from
the live value to 128 at the client's death verdict at N = 1 (43 → 128 and
68 → 128 on the VM), and the hand-off gate's grant was spent on the
difference: `fs_over` counted on every N = 1 client-death row of the rejoin
VM guard (`docs/derivations/rejoin-vm-guard-registration.md`, session B),
never at N = 2. A behaviour step selected by the live-path count reaching 0
is the mode switch Section 5.10 forbids. Pinned at N = 1 and N = 2
(`with_no_live_path_the_cap_holds_its_last_value`).

**One path is not a case.** The `n_live < 2` guard in `pooled_store_cap`
(removed; ADR-0072) was not part of any derivation. It entered as the A/B
hygiene of the path-scaled pool (its N = 1 clause, "N = 1 keeps the
single-path law bit-exactly", was ADR-0058's; ADR-0072 supersedes it)
and stayed as the ×N and δ-cap arms' "bit-identical at N = 1" after both
flipped. It made one path a different law (Section 6.2) whose ceiling, 1024,
has no provenance and binds in every post-warm-up window at c1s
(status §16, finding 3). At a symmetric per-path anchor a the step across
N = 1 → 2 is `min(2a, 1024)` → `min(2(1 + q)·a, 2·2048)`: per path ×1.80 at
the c1 anchor (a ≈ 1680, Bulk) and ×0.55 at the sc2 anchor (a ≈ 494), so the
step does not even have one sign. A behavior step at a path count is the
mode switch the architecture forbids; the law above has none.

**The c1 input.** At c1s the anchor reads bw = 0.60–0.76 M sym/s against
82–93 k delivered (`[DIAG]`, status §16 r1; RTprop 2.8 ms), an over-read of
×7–9 (`RWM_HONEST_ANCHOR` is the value-identical O(1) max filter, not a
different sampler; the send-interval sampler `RWM_PLAIN_RS` was removed, tag `archive/RWM_PLAIN_RS`). At the
anchor it reads, the law asks 1.37–2.34 k symbols at c1s and the knee binds
whenever a > knee/(1 + q) = 1862 (Bulk): 7 of the 15 post-warm-up windows
of r1. At the delivered rate it would ask ≈ 250–285. That over-read is an
input defect the 1024 constant was hiding, not a property of the law; the
`[SUMCAP]` pin fraction reports it at one path now the guard is gone: the
knee binds in 70 % of c1s windows (status §18; Section 11.2).

**The law is fed by its own output (status §23).** On a store-bound sender
the delivered rate is cap/T_loop, where T_loop is the send-to-release time.
Any sampler of the sender's own delivery therefore closes a loop:

```text
   cap'  =  g · cap ,     g  =  (1 + q)·RTprop / T_loop          send-interval sampler
   cap'  =  g · x(cap) · cap                                     ack-interval sampler, over-read x
```

At c2 T_loop is 12–15 ms with ten symbols outstanding against RTprop
6.5–6.9 ms (jitter on both directions), g ≈ 0.6; at c1s g ≈ 0.85. With the
honest send-interval sampler the law contracts to its floor (c2: cap 41 → 10
in 3 s, goodput 7.2 against 89.9 Mbit/s; c1s 188 against 663). The
ack-interval sampler's over-read (x ≈ 8–13 at c1s, Spearman 0.90 with the
cap) makes g·x > 1 and the law runs to the knee. Neither measures the
bottleneck, because the sender never sends above its own cap: the over-read
is the law's accidental probe, which is what "load-bearing" meant in every
honest-anchor arm on record. The c1 input defect itself is the 1 ms floor:
99.4 % of ack-interval calls at c1s fall inside it and are carried into the
next accepted sample, ≈ 400 symbols over ≈ 1 ms (Section 2.7). A static cap
sweep shows what a working law must reach: c2 holds goodput at 192 symbols
(89.2 Mbit/s, `A_x` p50 7.4 against 106 ms on main), c1s reads 680 Mbit/s at
768 (4.6 against 14 ms). Both knees sit near 3–3.5·RTprop·L. The open
design question is the controller's input: a non-circular unloaded loop
time in place of RTprop, an explicit probe (BBR's gain cycle), or the
substrate's rate estimate. Status §24 measured two of them beside the same
sweep and both fail: the window-min loop time is the standing queue plus a
floor (×10 across the c2 grid), so `1.1·D·Tmin` still contracts (its map
stays below 1 at every cap); quinn's BBR rate reads the link at c1s but
over-reads ×3–20 at c2's jitter, and neither ask reaches a knee. What the
c2 knee does track is the loop distribution's spread, `Tp50 − Tmin`, which
stays at 5–7 ms while Tmin moves 10×: `(1 + q)·L·(RTprop + spread)` lands in
c2's band, but it needs the link rate L, which nothing measured supplies at
c2.

**Closed candidates for the knee (status §23–§34).** Candidates P (probe gain), D (power seeker), D-W (noise-sized window), (b1) quinn's BBR window, (b2) the cwnd-binding share, (b3) path memory and (b4) the receiver capacity μ_R as a ceiling were each derived to a fixed point or built and measured, and none closed. They are summarized in Section 10 with their status sections; the law's rate input stays open, and no measured source of the link rate L exists at c1s (post-§32), c2 or c8.

Three results of those derivations are still cited below. First, the power point: Π(n) = D(n)^α(δ)/T_loop(n), α(δ) = b(δ), with D the delivered rate over a window and T_loop the window median of the per-ack loop time, max over live paths. Its argmax n* is the location the oracle-L fixed points are compared with. Transcribed from the §27 DEF ledger (`docs/l1-raw/loop-diag/p27/ld.log`, live DEF rows; goodput mean in Mbit/s, T_loop = max over paths of the row's Tp50, ms; Π₂ = goodput²/T_loop):

| cell | n: Π₂ | argmax α=2 (α=1) | DEF knee band | goodput at argmax / Gmax | A_x p50 at argmax / MAIN |
|---|---|---|---|---|---|
| c2-100 | 128: 296, **192: 411**, 256: 320, 384: 204 | 192 (192) | [128, 288] | 88.8 / 90.3 | 6.7 / ≈ 74–106 ms |
| c8-100 | 192: 133, **384: 172**, 512: 124 | 384 (192) | [256, 576] | 102.9 / 102.9 | 16.4 / ≈ 93 ms |
| c1s-400 | 256: 72.0 k, **384: 83.4 k**, 512: 78.6 k, 1024: 54.7 k | 384 (256) | [683, 1 536] | 632 / 746 | 1.5 / ≈ 14–17 ms |
| c1d-400 | **384: 71.4 k**, 512: 62.5 k, 768: 56.9 k | ≤ 384, the grid's edge (384) | [512, 1 152] | 604 / 700 | 1.7 / ≈ 20 ms |

Predicted operating points, Bulk: c2 and c8 at their knees; c1s and c1d one to two grid steps below the 0.95 knee. That under-shoot is the law choosing, not missing: at the receiver-bound cells the last 10–15 % of goodput costs 3–6× the delay, and a power criterion with α = 2 declines it. Against MAIN's own goodput the predicted points read 632 against 563–663 (c1s) and 604 against 526–570 (c1d, status §19/§27), i.e. within or above main, at a tenth of its delay. Post-§32 (status §34, static caps) the 0.95 knee is 1 024 at c1s and c1d (Gmax 825 / 813 Mbit/s) and the Π₂ argmax is 512 / 384.

Second, the authority gauge. The store counts a symbol until its SACK releases it, quinn until its QUIC ACK, so "quinn's window below the store cap" (K < c) is not authority and overstates quinn's share. The direct witness is quinn's backlog B_q = Σ `dgq[hand − tx]` (datagrams handed to quinn and not yet sent), and any nested store law carries it beside its bind gauges (ADR-0068, open question 12). On the pre-§32 ledgers the store cap holds authority at and around every knee; post-§32, B_q reaches 128–192 datagrams (1.3–2 ms of L) at c1s 768 / 1 536 and c1d 1 024 while it stays ≤ 50 at caps ≤ 512, so a nested store law at c1 needs B_q and the rejection of inner-loop periods. A seeker above a delay-based inner loop that does not reject them seeks on a flat map.

Third, reverse-path ack compression on the jittered shapes (c2/c3 carry 3/5 ms jitter both ways, c1 none) inflates quinn's BBR rate at c2 and c8 (candidate (b1) in Section 10; a reading of the mechanism, not measured). The receiver-side dispersion block below avoids it.

**Receiver-side dispersion as the link-rate source — derived (status §36).**
Two questions are kept apart: does the law close if L is known, and can the
receiver read L.

*The law with the true link (oracle L).* `ask(n) = (1 + q)·Σᵢ Lᵢ·(RTpropᵢ +
Sᵢ(n))`, with S = Tp50 − Tmin, Lᵢ = netem rate ÷ W, and §27's interpolation
rule:

| cell (ledger) | fixed point | slope | Π₂ argmax | 0.95 knee band |
|---|---|---|---|---|
| c2-100 (§27) | 164 | 0.25 | 192 | [128, 288] |
| c8-100 (§27) | 324 | 0.52 | 384 | [256, 576] |
| c1s-400 (§34, post-§32) | 614 | 0.54 | 512 | [683, 1 536] |
| c1d-400 (§27) | `CEILING` (ask > n to 4 096) | — | 384 | [512, 1 152] |

*Reading the table (status §37, §42).* Every fixed point here assumes a
start-of-transfer RTprop: the rows were shorter than Copa's 10 s filter.
With an expired anchor the low points hold (c2 157, c1s 699), and c2 gains
an unstable threshold near 927 (status §42 addendum). Three of its cells carry a caveat.
- c8's 324 comes from the surviving rows only. The void rows are a placement
  lock-out: an idle leg is priced on a frozen, dwell-inclusive srtt (status
  §37). The figure is not a cell-wide fixed point.
- c1s's S may contain the law's own dwell. At the fixed point B_q ≈ 81
  (about 0.8 ms at 614), and at slope 0.54 each 0.1 ms of dwell in S moves the
  point down by about 23. Status §42 revises this: the store at c1s holds time
  inside the endpoints, which S rightly includes, so a dwell-free S is not
  the target.
- c2 is the one robust cell.

At c8 the fast leg's S is itself produced by placement, so a placement price
that reads S needs its own fixed-point check.

Note `RTprop + S = Tp50 − (Tmin − RTprop)`: the loop time minus the
standing queue. For a hard knee, `D(n) = min(n/T₀, L)`, the product `L·T₀`
is the argmax of `D^α/T` for every α, so this law aims at D's location,
the power point, without D's estimator. The fixed points agree: each one
lies within one grid step of the Π₂ argmax, and at c1s it lies below the
0.95 band. The law claims the power point, not the 0.95 knee. At c1d the
receiver, not the link, is the bottleneck, so ΣL over-asks and the N·knee
clamp binds. Main already sits there; that is a bound on the law, not a
regression. These are steady-state locations on static grids, for the store
law taken alone. They show that a perfect L puts the law's fixed point near
the power point at c2, c8 and c1s. They do not show who holds authority there:
quinn's window (open question 12, status §34 R4) shares it at c1 from about
512 up, exactly where c1s lands. Nor do they show the coupled loops are
stable. Placement, the recovery headroom H_s and the dials enter the same fixed
point; the joint derivation is open (status §36, amendment 2).

*Why the receiver can read L (netem, Linux 7.0 `sch_netem.c`).* With `rate`
set and the delay line non-empty (true whenever the one-way delay exceeds
the gap between sends), netem schedules skb i at

```text
   tᵢ  =  max( tᵢ₋₁ ,  aᵢ + dᵢ )  +  bᵢ / R          (bᵢ = qdisc_pkt_len, R = the rate)
```

aᵢ is the enqueue time and dᵢ the drawn delay including jitter. Inside a
busy run (`tᵢ₋₁ ≥ aᵢ + dᵢ`) the spacing is exactly bᵢ/R, whatever the cap,
the jitter or the sender's pacing. Jitter sits before the rate server, so it
creates busy runs and does not corrupt them. A train of k consecutive skbs
inside one busy run gives `Σ b / (t_{j+k} − t_j) = R` exactly.

- *Fixed point:* R, independent of the cap. This is the property no sender
  sampler has (§23, §24, §27).
- *Noise:* release-timer and receive-timestamp lateness J compresses
  spacings, so a train reads high by x/(1 − x), x = J/(k·b/R). The error
  is one-sided upward and shrinks with k and on slower links. Gaps (a run
  that ends inside the train) read low. §36 registered a per-window max over
  trains. Measured, the max fails at 1 Gbit/s (up to ×125): netem's own
  late, batched release compresses 64-skb blocks by up to 10 % against b/R,
  so the link is not time-conserving at sub-ms scale. The per-window p90 and
  median read 1.00–1.03 of the link above a cap crossover (status §36
  result and addendum; exploratory, not registered).
- *Circularity premise:* a train needs k + 1 skbs queued back to back.
  `L̂ = min(R, the sender's intra-burst rate)`. If the sender's bursts are
  shorter than k + 1 skbs, or paced below R, L̂ falls to the delivered rate
  and §23's contraction returns. The store cap bounds a train at about
  n/g skbs (g the GSO factor), so small caps are where the premise can fail.
- *Real links:* aggregation and token buckets make dispersion over-read the
  sustained rate. This is a declared premise, bounded by the per-path knee
  clamp. Status §40 tests it on L1: `slot` fails, the policer is not cleared
  (below).

The engine form would need kernel receive timestamps through quinn's socket
and a receiver → sender field (an ADR). Status §36 first measures the
estimator from a receiver-side packet capture, with no engine diff.

*Result of the p90 estimator, fixed in advance (status §40, `NOT-YET`).*
From a cap crossover up, the per-window p90 of k = 4 train rates reads the
link within +4 % (c1s 1.001–1.038, c2 and c8's fast leg ≤ 1.013, c8's slow
leg 0.995–1.011 from 256) on every leg that carries traffic. It fails on c8's
placement-starved slow leg, where the leg is near idle and its floor escape
is set by placement, not by the store. Aggregation breaks it: netem `slot`
over-reads ×2.05 (`AGG-OVER-READ`). The policer is not cleared: `c2tbf`
stays within 1.10 only at the three caps run, and caps between 32 and 128
were not run. Offline, §36's D5 rerun with the p90 map at c8 lands at 329
(slope 0.53; oracle 324). That holds on the static grid only and assumes no
lock-out (status §38). The rule for a leg with no trains stays open.

**The closed-loop oracle arm — the law's free choices, fixed before any
build (status §42 addendum, §43).** The fixed points above are crossings of
static-cap maps, read from rows shorter than Copa's 10 s RTprop filter.
They do not show that the loop `n ← ask(n)`, run for several filter lengths,
settles at one point. Status §42 found that it may not at c2: once the
filter expires, the map has a second, unstable crossing near 927, above
which the cap drifts to the clamp. This arm closes the loop with the true
link rate, so that the input L̂ is not under test. `RWM_STORE_LAW=oracle`
is default off and diagnostic only, never for merge (as `run34` and
`archive/store-power`). It is not a candidate law, because its L comes from
the environment.

```text
   n(t)   =  clamp( (1 + q(δ)) · Σᵢ Lᵢ · ( RTpropᵢ(t) + Sᵢ(t) ) ,  max(floor, h(t)) ,  N·knee )

   Sᵢ(t)  =  Tp50ᵢ,ₖ − Tminᵢ,ₖ      over window k, the last closed window holding ≥ 1 sample of path i; 0 before the first
   h(t)   =  n_hi · 1{t < t_h}           start-high rows only (1{·} the indicator); h ≡ 0 in every other row
```

| symbol | value | provenance / status |
|---|---|---|
| Lᵢ | netem rate ÷ (8·1 279 B): c2 9 773, c1 97 733 datagrams/s | oracle, from the environment (`RWM_ORACLE_L_DGPS`, one entry per configured path, in path-id order); the datagram length is §34/§36's W |
| RTpropᵢ(t) | Copa's windowed min over 10 s (`min_rtt`, `window_duration` in `scheduler/copa.rs`), read live | shipped and unmodified: the arm tests the shipped anchor, whose expiry §42 left open |
| Tminᵢ,ₖ, Tp50ᵢ,ₖ | min and nearest-rank median of every app-echo sample of window k | measured by the arm's own sampler (below) |
| T_w | 250 ms, tumbling, on the `[DIAG]` clock | declared (below), with a derived admissible range and a bind gauge |
| q(δ) | (b(δ) + 1)/30; Bulk 0.10 | cited, as the shipped law |
| floor, knee, N | 10; 2 048 per path; live paths | shipped resource bounds; at N = 1 the ceiling is 2 048 |
| h(t), n_hi, t_h | c2 1 536, c1s 2 048; t_h = 15 s | diagnostic start condition (below), not a law term |

The window length is named T_w because W is the datagram length in this
section.

*The window, T_w = 250 ms: declared, inside a derived range.*
- *Lower bound.* By Little's law, a cap change reaches the loop-time samples
  one loop later. So about Tp50/T_w of each window still describes the
  previous cap. A stale share larger than q(δ) would bias S by more than the
  standing-queue allowance the law prices, so T_w ≥ Tp50/q(δ). At the
  predicted points, at Bulk (q = 0.10), this is ≈ 190 ms at c2 (Tp50 ≈
  19 ms; 250 ms is 13 loops) and ≈ 60–75 ms at c1s (Tp50 ≈ 6–7.5 ms;
  ≈ 35–40 loops). The bound holds only near Bulk. At c2 it reads ≈ 285 ms
  at Auto (q = 0.0667) and ≈ 380 ms at Realtime (q = 0.05), both above
  250 ms, so away from Bulk the declared window sits below its own lower
  bound and `wbind` reports it. The battery runs Bulk only.
- *Upper bound.* T_w must be short against the filter. The brake is
  Tmin_k − RTprop, and as T_w approaches the filter length Tmin_k approaches
  RTprop, so the brake vanishes whatever the queue does. 250 ms is the
  filter length ÷ 40.
- *Inside that range,* the noise decides. The closed-loop spread is measured
  only at 250 ms (§42: sd(ln n) ≈ 0.08 at c2, 0.11 at c1s), and the ledgers
  support only multiples of 250 ms. So T_w is declared at the window where
  the predictions exist.
- *The scale-free successor,* T_w = Tp50/q(δ), is named and not used. At c1s
  it would be ≈ 60–75 ms, where the noise is unmeasured. If §42's
  γ ≈ 1.2–1.3 held below 250 ms, the spread there would be sd(ln n) ≈ 0.2–0.27.
- *Bind gauge (`wbind=`).* Per window, the loop count r_k = T_w/Tp50_k; the
  gauge is the share of windows with 1/r_k > q(δ). It is predicted ≈ 0 at
  the operating points, and above 0 only in c2's start-high hold and descent
  (Tp50 ≈ 100–160 ms at 1 024–1 536 gives 1.6–2.5 loops per window).

*The sampler.* It takes every sample `PathState::record_rtt_sample`
receives, which is the series Copa's RTprop is built from, so Tmin_k ≥
RTprop(t) holds for every t until the next close: the brake is ≥ 0 by
construction. The sampler has no cap. Its buffer is reused per window and
grows to the window's population: ≈ 2 400 samples at c2 and up to
L·T_w ≈ 24 000 at c1. The `[LOOPDIAG]` instrument
(`archive/store-power`, `net/loopdiag.rs`) kept only the first 8 192
samples per path per window (`RTT_CAP`, first come) and counted the rest in
`ov=`. At c1 every window overflowed, so §27/§34's c1 Tmin and Tp50 come
from the start of each window (§42 addendum). The c1s prediction inherits
that caveat, and its direction is unknown.
- *Witness:* the per-window count n_k, and Σₖ n_k equal to the sampler's
  offered counter.
- In MAIN the same sampler runs as an observation-only readout (with the
  ask computed from the same L), so the delay comparison uses one estimator
  in both arms.

*The cadence.* n is recomputed at the shipped store-cap refresh (at most
every 5 ms, `refresh_store_cap`). L is constant and S changes only when a
window closes, so between closes only RTprop moves n. No new timer drives
the cap. The scorer reads n at each window close. §42's model, one update
per window, is therefore approximate: RTprop can fall at a new minimum or
climb as old samples expire. The per-window min and max of n are logged
to bound the gap.

*No step limit: n = ask.*
- Every measured crossing has a positive slope (0.25–0.56 at the stable
  points, 1.09 at c2's threshold).
- On a map with slope in (0, 1), the memoryless iteration n ← ask converges
  monotonically. A step limit could change only the speed, not the fixed
  point or which crossings are stable.
- A constant per-window limit, such as D's (1 + q), would bring back a rate
  parameter with no provenance. It would also stretch c1s's start-high
  descent from about 3 windows to ln(2 048/699)/ln 1.1 ≈ 11.
- Overshoot would need a slope below −1. None has been measured, and §43's
  oscillation outcome would detect one.

*Clamp bind gauges.* Per window: `floor=` (the floor binds), `pin=` (N·knee
binds) and `hold=` (h binds). Each is reported over the whole row and over
its last third, as `[SUMCAP]` does. Beside them sits the authority gauge
that any nested store law carries (§34 R4): quinn's backlog
B_q = Σ `dgq[hand − tx]`.

*Boot: no rule of its own.* Sᵢ and RTpropᵢ start at 0, so before a path's
first RTT sample its term is 0 and n = floor, for one round trip. From the
first sample until the first window closes, Sᵢ = 0 and
n = (1 + q)·L·RTprop: ≈ 75–123 at c2 (RTprop 7.0–11.4 ms) and ≈ 260–310 at
c1s (2.4–2.85 ms). Both are below the predicted points, so start-low really
starts low. A window with no sample leaves Sᵢ at its last value. This is the
sampler's definition (a statistic of an empty set does not exist), not a
threshold, and empty windows are counted.

*Start-high is an initial condition, not a mode.*
- The law is memoryless. Its only state lives in the environment: the
  standing queue and the RTprop filter. So the only way to start the loop
  high is to hold the environment there.
- h(t) is an exogenous, time-indexed step on the clamp's lower bound. It
  reads no δ, ρ, hint, path count or measurement.
- The formula and its inputs are evaluated the same way through the hold.
  ask is computed and logged throughout, so the hold also measures the open
  map at n_hi: first with a fresh anchor, then, after about 10 s, with an
  expired one.
- t_h = 15 s is the filter plus 5 s. The minimum recorded at boot leaves the
  filter at about 10–11 s.
- h ≡ 0 in every start-low row; the same code serves both arms.
- n_hi ≤ N·knee is checked at startup, as the L list's length is, so the
  clamp's bounds cannot invert.
- The hold is not built on `RWM_STORE`, because that switches the law off.

*δ, ρ and the path count.*
- δ enters only through q(δ), which is continuous; the standing decision of
  status §40 stands. The battery runs Bulk.
- The ρ hole term is not added, as on the shipped seat (above: ρ < 1 has no
  outstanding gate, status §3.3). The arm runs at ρ = 1 (`--window-reliable` on
  main; `--window-rho 1` after ADR-0084 Amendment 1).
- The Σ has the same form at every N. A single-path battery is a choice of
  cells, not a guard. If the L list's length differs from the configured
  path count, the arm refuses to start (a configuration error at the
  `[GATES]` echo), and nothing branches inside the law.

*Predicted operating points (Bulk, from §42's ledger maps).*

| cell | start-low n | sd(ln n) | start-high n_hi; ask/n_hi at the end of the hold | predicted reading |
|---|---|---|---|---|
| c2-100 | 157–164 (slope 0.25–0.34) | 0.08 | 1 536; ≥ 1.0, extrapolated (ledger 1.01 at 1 024 with the anchor expired, tending to 1 + q as the queue's median/mean ratio tends to 1) | start-high runs to the N·knee clamp: bistable |
| c1s-400 | 614–699 (slope 0.54–0.56) | 0.11 | 2 048; 0.76 (ledger 1 549 with the anchor expired) | returns within ≈ 3 windows: one point |

At these points the law gives up goodput for delay, as it does on the
static grid. c2 at 157–164 sits between §27's 128 and 192 rows, ≈ 69 and
89 Mbit/s. c1s at 614–699 sits between §34's 512 and 768 rows, ≈ 685 and
773 Mbit/s, against MAIN's ≈ 826. Loop-time Tp50 (the ledgers' Tmin + S at
the bracketing caps) is expected ≈ 16–19 ms at c2 and ≈ 6–7.5 ms at c1s. On
the same ledgers, MAIN's caps (c2 405–1 100, c1s 2 048) put it at
≈ 40–100 ms and ≈ 19 ms.

At the named points q is 0.050 (Realtime), 0.0667 (Auto), 0.100 (Bulk):
one BDP per path plus a CoDel-sized standing-queue allowance. As q → 0 the
cap is exactly one BDP per path with zero standing queue, the null candidate
a newsvendor argument also reaches, so the derived band is that null plus the
power-point allowance.

The derivation compresses the dial's authority. The span deadline lets Bulk
tolerate 2·RTprop; the setpoint band stops at 10 % of it. CoDel's power
function `(1 + 2f − f²/3)/(1 + f)²` peaks near f = 0.1 and falls beyond it,
so queue past the knee buys no goodput and costs delay. A law that grants
more (the composed cap, Section 10) measured 43–48 % worse delivered
latency at goodput parity.

**The count multiplier.** The predecessor was
`clamp(gain·N·Σ, floor, N·knee)` with gain = 2.0. At a symmetric cell
Σ = N·a, so the value was `gain·N²·a`, quadratic under a linear ceiling, and
the saturation condition `Σ ≥ knee/gain = 1024` is path-count-free. The
measured anchors (1635 at c7, 1510 at c8) sat 1.5–1.6× above it, so the cap
read exactly 4096 in 121 of 126 dual reps across five sessions: the clamp
hid the law's shape from every measurement. Deleting the ×N
(`RWM_SUM_CAP`) moved the law interior at both duals and cost nothing
measurable; it under-funded the c8 resequencing span by 45 % and goodput went
up. The δ-cap then replaced gain = 2.0, a value with no derivation, by
1 + q(δ).

**Measured (`RWM_DELTA_CAP`, 452 live invocations, one binary).** Interior at
c7 and c8 with the ceiling provably inert (pin fraction 0.0000):

| cell | Δ goodput, seed 42 / 7 (2σ_pooled) | Δ q_p50 |
|---|---|---|
| c7 | −0.15 (5.71) / −1.28 (4.28) | −16 / −10 ms |
| c8 | +7.83 (11.13) / +1.25 (14.09) | −113.5 / −117 ms |
| c8L | −2.64 (38.09) / −0.78 (36.72) | −200 / −130 ms |

Goodput parity at every dual on both seeds, and delivered queue down at every
one. The paired dead-wall contrast at c8 favours the δ-cap in 18 of 23
non-zero pairs (two-sided sign test p ≈ 0.011). At c8L the pin fraction is
0.23, between the pre-declared branches, so no verdict is claimed there.
These batteries measured N ≥ 2 only: the engine's guard kept single-path
cells on the predecessor below. The one-path law was measured afterwards, by
ADR-0072's battery (status §18, §19; the first paragraph of this section).

### 6.2 The single-path predecessor (retired by ADR-0072)

Behind the `n_live < 2` guard the engine ran, at one live path (and
`RWM_STORE_PATHS = 0` still runs, at every N),

```text
   cap₁  =  clamp( gain · BtlBw·RTprop ,  10 ,  1024 ) ,     gain = RWM_STORE_GAIN = 2.0
```

falling back to a boot cap of 128 symbols (`RWM_STORE_BOOT`) until the
anchor has samples. gain = 2.0 ("one BDP of pipe plus one of recovery
runway") and the 1024 ceiling (`RELIABLE_STORE_MAX`) are unprovenanced, and
the boot cap is a cliff: when the anchor set comes back empty the cap drops
to 128 for that refresh (×6.5 at c1). Both seats now hold the last value
instead (Section 6.1, "No live path"). The ceiling binds: 1024 in every
post-warm-up window of every c1s run (status §16, finding 3) and in 17 of
18 sc2 reps of the ladder battery, so every single-path goodput on record
was measured through a constant (rule 18). The named successor, a δ-priced
setpoint in this seat (an earlier measurement showed a 481-symbol cap
cutting sc2 ping p50 by 55 ms at parity), is the Section 6.1 law at N = 1.
`RWM_STORE_PATHS = 0` keeps this expression re-runnable at every N.

### 6.3 SACK-clocked release

The store releases payload only when the cumulative frontier passes a
symbol (`sent_store.split_off(next_expected)`): the store is the only payload
copy, and pruning it on SACK was measured unsafe (in-order duals wedged).
Flow control, however, counts a received symbol as released:

```text
   store_len  =  retained − released
   released   =  min( |S|, max( |M|, |S ∩ [0, F)| + ( A − ((s_max + 1 − F) − |S ∩ [F, s_max]|) )⁺ ) )
```

with `S` the retained store, `M` the per-sequence SACK marks (the union of
every SACK prefix seen, pruned at the frontier), and `(F, A)` the newest
`(next_expected, received_above)` pair off the acks (lexicographic max: the
frontier only advances and, at a fixed frontier, the received set above it
only grows). `s_max` is the highest sequence sent, which is `max S` because the
store is pruned only as a prefix. Provenance of each symbol: `S`, `M`, `s_max`
are the sender's own state; `F` and `A` are measured by the receiver and
carried on every `WindowAck` (wire v9). No constant enters.

Derivation. The report says every sequence below `F` was delivered and the
receiver holds exactly `A` distinct sequences in `[F, s_max]` (it cannot hold
one never sent). Received stays received (the reliable receiver never
evicts above its frontier). So every retained sequence below `F` is
received, and of the `A` received sequences in `[F, s_max]` at most
`|[F, s_max] \ S| = (s_max + 1 − F) − |S ∩ [F, s_max]|` lie outside the store: at least
`A` minus that are retained. Both `|M|` and this count are lower bounds on
`|S ∩ received|`, so their maximum is one too, and it never exceeds `|S|`
(the outer `min` is a totality clamp that cannot bind). The bound holds for
any report, stale or fresh: a later cumulative prune removes sequences from
`S ∩ [F, s_max]` and adds exactly as many to the not-retained count. On the
dense store with a fresh report it is exact. Why the count is needed: the
SACK list is an honest prefix capped at 64 ranges, so at a stalled frontier
with more received runs than that above it every report is the same prefix,
`|M|` stops growing, and through v8 the counted store stayed over-read by
every received sequence past the cap until the frontier moved (the store
bench read 4 071 counted against 2 483 unacknowledged at the c8 geometry).
The bound assumes a receiver that never evicts above its frontier, which is
the ρ = 1 receiver. At ρ < 1 the frontier also moves by give-ups; release
does not run there (it requires `reliable`; ADR-0084 Amendment 1 rewrites
it under option B, Section 11.3 row C2), so
Section 6.1's source bound reads `released = ∅` at ρ < 1.

`store_gate_released` (`net/sack.rs`), gate `RWM_STORE_SACK_RELEASE`,
default on; with the gate off no report is folded and `|M| = 0`, so the
count is exactly `retained`. A SACK
therefore frees a flow-control slot while payload and every recovery
structure stay until the frontier passes. Measured at the symmetric dual:
goodput 142.9 → 154.8 Mbit/s alone and 1.02–1.05×Σ of the same-session
single-path sum when composed with per-path loss detection (Section 7.1),
with retransmits falling (21.6 k → 17.2 k per 200 MB alone, 5.2 k composed).
Mean counted occupancy fell from 3 157 to about 1 460 against a 4 096 cap,
with about 167 k slots released per 200 MB; the counted store returns to the
unacknowledged count to within 0.5–1.0 %, lagging only by the gap-report
interval. At a single path the term is also positive (sc2 +4.3 / +2.9
Mbit/s), because a SACK above a hole holds a slot there too.

### 6.4 The contract stall

The time a retained, genuinely lost hole freezes the frontier is declared by
the contract rather than fitted:

```text
   stall(δ, ρ)  =  (1 − ρ)·D(δ)  +  ρ·(9/8·SRTT + SRTT)
```

`net/store_cap.rs::contract_stall_s`. Both terms are always computed and the expression
is continuous in ρ. 9/8 is RFC 9002's kTimeThreshold, an empirical
recommendation (RACK uses 5/4). This expression is consumed only by the
three-term cap, which is off by default (Section 10).

### 6.5 What flow control does not do

The per-path congestion window does not gate intake on the reliable seat,
the placement candidate set does not test capacity, and the CC pacer debits
source tokens only (and does not run on the plain reliable path). The four
mechanisms — CC, rate law, retention, placement — are separately specified
but share one operand, the store cap. The divergence between source-only
pacing and total wire occupancy is bounded by a test that asserts
`wire = src + taper + retx + margin` and `wire > tokens`
(`store_cap_sf_bench.rs::pacer_debit_bounds_only_the_source_arm_not_the_wire`).

### 6.6 Why the pins passed

The ×N pool is the record's clearest case of a law exhaustively tested and
still wrong. It carried nine always-on absolute pins, two component benches,
an engine-equivalence pin and a wire gauge for a month. Every pin asserted
that the code computed the model; none asked whether the model was right.
Five mechanisms hid it: the clamp ate the evidence (4 096 in 121 of 126
reps); N ∈ {1, 2} was the entire test universe, and the exponent is
distinguishable only at N ≥ 3; two defects masked each other (the anchor
over-read ×4.6–7.4 while the multiplier over-scaled by N); the pinning was
filed as a fact about the cells rather than about the formula; and the
formula was never read as a formula.

The prevention is now code: law-shape property tests that sweep N = 1…8
synthetically, with the unclamped formula tested separately from its clamp; a
bind-fraction gauge on every clamp, with a law measured pinned treated as a
defect finding; a symmetric four-path bench cell (`c7x4`); and design review
of the formula, checked in shape (order in N, units, monotonicity) before any
number.

### 6.7 Pooling and correlation

Eppen's risk-pooling theorem [Eppen1979] says a shared stock beats N
dedicated ones by an amount that vanishes as demand correlation approaches
+1. On the per-path drain of the shared pool the cross-path correlation is
−0.814 at c7 and +0.612 at c8 (Fisher p = 0.009), a pooling benefit of 0.695
against 0.102, matching the two measured verdicts: pooling defended at the
symmetric dual, never ahead at the heterogeneous one. The analogy strains at
one joint. Eppen's demands are exogenous, while here one flow is split by a
work-conserving scheduler against a binding total, so N exchangeable series
summing to a constant have mean pairwise correlation pinned at −1/(N − 1).
Positive correlation therefore comes from a shared constraint that starves
every path at once; at c8 both legs collapse in the same window while the
fast path parks the un-SACKed frontier span. Whether pooling loses at c8
because demands are correlated, or demands are correlated because of pooling,
needs a per-path-account arm at the same geometry.

### 6.8 The hand-off reserve (built default-off)

*Status: the default with `bbr_rs` (ADR-0086; `RWM_HOFF_GATE=0` restores the legacy sender). Built behind the arm `RWM_HOFF_GATE=1` (merged 2026-12-02 from `gate-step2` after plan 69's G2 guard passed, `docs/derivations/reg-handoff-gate.md` §17–18); made the default by ADR-0086 after the stack session (`docs/derivations/reg-bbr-stack-promotion.md`). A generation-mode sender runs without it. Derivation: `docs/derivations/sender-queue-law.md`.*

**The sentence.** Hand quinn no more than its pacer can send before the sender looks again. Everything else waits in the sender, where it can be shed by age, overtaken by a resend, and seen by placement and the repair clamp.

**Why a bound is needed.** Every datagram for a path goes into one quinn-proto FIFO per connection (`Datagrams::send`: push back, drop the oldest at 4 MiB, no priority, no deadline). That includes first sends, gap and margin resends, repair and control. The engine bounds what enters it only through the pooled store (Section 6.1), so the store's whole surplus over the wire sits there.
- §48b's ledger measures it. At c2 the store holds n = 2 048 in both arms. Under quinn's BBR about 1 100 are on the wire and 840 in the FIFO. Under `bbr_rs` about 230 are on the wire and 1 800 in the FIFO.
- Delivered delay follows A_i ≈ wrtt_i + B_i/x_i, within 2–15 % on four legs. That is about n/x ≈ 206 ms in both arms.
- On c8's slow leg the FIFO holds 480–990 datagrams over 4–16 s under `bbr_rs`, so every resend placed there waits 0.24–0.49 s before it reaches the wire.

**Why the bound is δ-free.** Throughput depends on the FIFO only through whether it is empty: x_i = min(L_i, F_i/R̄_i), with F_i ≤ W_i set by the controller (Section 8.4).
- So a datagram above what the pacer releases before the next hand-off buys no throughput at any δ.
- It also adds B_g/x of delay to everything behind it.

That band is free in the sense of the three-knob derivation's Revision 4 §13.1. The law is δ-free by U = log x − δ·log d, not by assumption.

**The law** (per path i; revision 4, 2026-11-26).
- **What changed from revision 3.** L_i is built from *realized* timer waits, which doubles it. The repair clamp's window form is withdrawn; the clamp now reads how the producer's last turn for the path ended.
- **What is gated.** Only first sends are gated.
- **What is exempt.** Control datagrams, resends and repair are staged by the same producer turn and count in B_i, but the bound does not hold them back. Repair is clamped separately, by the predicate below.

```text
   a first send is handed to path i  ⇔  B_i < β_i   (and the store's pause is open, Section 6.1)
   β_i      =  R_i · L_i / s_i
   R_i      =  1.25 · cwnd_i / srtt_i                      quinn's pacer refill (the controller's r_i when it supplies one)
   L_i      =  τ̂_o + ℓ̂_o + τ̂_p + ℓ̂_p                       the worst-case time from quinn draining to the producer handing again
   spare_i  =  0   if path i refused a first send (B_i ≥ β_i with a first send waiting) during the last completed producer turn
               +∞  otherwise (the turn's waiting first sends all found room, or the source ran dry); +∞ at cold start
               held for the whole current turn; a turn that ends because the store is full does not update it
   r_eff    =  min( r_law , spare )      at the existing seams (emit_source cadence, fec_rate taper grant)
   spare    =  max over active paths of spare_i      (the scheduler-wide value; today it is the min of the Copa-cwnd spares, `Scheduler::spare_capacity`);
               repair placement reads the per-path spare_i
   owner:   while hand_i − tx_i > 0 at its last publish, republish every VIEW_REFRESH (new; it reverses the owner's
            "no timer: an idle owner never wakes" rule only while the owner holds unsent data, and is gauged as owner_timer_wakes)
   producer: the 1 ms backpressure poll is armed whenever the source is paused by the gate or the store, at every ρ
            (today it is armed by `tx_paused`, which carries `reliable &&`)
```

| symbol | meaning | provenance |
|---|---|---|
| B_i | datagrams the producer has staged for path i that quinn has not transmitted (its own staged count minus quinn's `tx`) | measured |
| R_i | the refill rate of quinn's pacer token bucket, bytes/s | cited: RFC 9002 §7.7, "rate = N * congestion_window / smoothed_rtt", with N = 1.25 as the example of "a value for N that is small, but at least 1", so that "variations in RTT do not result in underutilization of the congestion window" (quoted from the RFC as fetched). quinn-proto: `new_tokens = window · 1.25 · elapsed_rtts`, at `pacing.rs:110` in the vendored copy and `:92` upstream 0.11.14 (Section 8.4's citation); the offset is the seam's added lines. Under `RWM_BBR_PACE` the controller's r_i applies (ADR-0075) |
| cwnd_i | quinn's congestion window, as the inner controller's `window()` (for `bbr_rs`, min(cwnd, w_rec)) | measured: an atomic the `RouteProbe` wrapper publishes, never `congestion_state()` |
| srtt_i | quinn's smoothed RTT | measured: the owner's view |
| τ̂_p | the producer's realized wait on its 1 ms backpressure poll | measured: the p99 over the last second of the paused-arm wait per wake (`[DIAG]` `wait[paused]` share × await time / Δ`wake[paused]`). On §48b it reads 1.75–2.4 ms p50 and 2.0–3.7 ms p99 (`handoff/q8_out.txt`), not 1 ms. The cited period `poll_1ms` is its floor and cold-start value; the floor gets a bind gauge |
| τ̂_o | the owner's realized wait on its VIEW_REFRESH republish timer | measured, as for τ̂_p; floor and cold start `VIEW_REFRESH` = 1 ms. Plans 68v–69 read about 2.97 ms, the histogram bucket edge, so the reading carries the bucket quantisation (ledger K12); `reopen_i` gauges it. **Sample set:** the waits of the timers the owner arms. Under the default rule that is every wait while it holds unsent data; under variant F1 (below) only the waits armed while the producer's last look wanted the timer, so a path that never wants it keeps τ̂_o at its 1 ms floor |
| ℓ̂_o, ℓ̂_p | the owner's work per poll and the producer's work per loop iteration | measured: p99 over the last second. §48b has only means for the owner (`[IOWN]` quinn-call time per poll, ≈ 10–20 µs at c2 and c8, ≈ 0.12 ms at c1s), so its p99 is a new gauge. The producer's p99 of `[DIAG]` busy_us/n is 96 µs at c2, 557 µs at c8 and 504 µs at c1s |
| s_i | the path's datagram size | measured |
| r_law | the rate law r(β(δ)) | Section 4, unchanged |

**Why L_i is bounded, and what reopens a closed gate.**
- **What L_i replaces, and why.** A measured hand-off interval, or a measured snapshot age, grows without bound in an outage or with the gate closed. Either would open β_g to the backlog in the post-outage drain (at c2: 12 900/s × 1.5 s ≈ 19 000 datagrams).
- **Why silence cannot raise L_i.** It is built from two timer periods, read as their realized waits, and two per-iteration work times. Silence leaves timer latency unchanged and lowers per-iteration work.
- **The reopen event.**
  1. Quinn drains below β_i.
  2. The owner's republish timer fires within τ̂_o and publishes within ℓ̂_o.
  3. The paused producer's poll fires within τ̂_p and hands within ℓ̂_p.

  So a closed gate reopens within L_i with no inbound traffic and no command. Without the republish rule, a stale view survives until the next inbound datagram: about one RTT per batch with acks flowing, and indefinitely without them.
- **Variant F1: republish only while the gate is closed** (default-off arm `RWM_HOFF_TIMER_WANTED`, needs `RWM_HOFF_GATE`; built on branch `gate-cpu`, no row run). The owner's rule becomes

  ```text
     owner:  while hand_i − tx_i > 0 at its last publish  AND  wanted_i,  republish every VIEW_REFRESH
     wanted_i = (B_i + n_i ≥ β_i at the producer's last look of its turn: after the turn's staging, before its flush)
     n_i      = the datagrams this turn staged on path i
  ```

  On the turn whose look turns the view's wanted_i true, the producer sends the owner one nudge on the existing command channel. The nudge counts as owner activity: a view at least VIEW_REFRESH old is published at once, and the timer arms from that publish. No `select!` branch is added.

  | symbol | meaning | provenance |
  |---|---|---|
  | n_i | the turn's own staging on i, used as the forecast of the next turn's | the last completed turn, the same reading the spare predicate takes; no constant |
  | B_i, β_i | as in the law | as in the law |

  - **Why B_g + n and not B_g.** The owner publishes at the drain of a turn's batch, before quinn has sent it, so that publish reads `tx` short by up to the batch, n_i. On an open path nothing refreshes it until inbound traffic arrives; today's timer does, 1 ms later. The next turn then decides on B_g + (residue up to n_i) + its own staging. A look that tests B_g ≥ β_g alone (the first build) leaves that stale residue standing. The review's model (`burst_model`, β_g ≈ 53.8, no inbound) shows the cost: bursts of 30 first sends per turn give 250 refusals and −10 % repair where today's owner has none, and bursts of 45 give −33 % repair. Testing B_g + n ≥ β_g arms the timer whenever the next turn, staging as much, could cross β_g on the stale view. In the same model it takes today's decisions for bursts of 1, 20, 30 and 45 and at β_g < 1 (test `f1_bursts_take_todays_decisions_when_the_look_forecasts_the_next_turn`).
  - **Its limit.** It is a forecast. A turn that stages more than the last one, or a β_g that falls between looks, can still cross β_g on a stale view and be refused where today's owner would not. `unarmed_ref` counts the turns that begin refused with the timer unarmed.
  - **Why the last look and not a refusal.** A stale `tx` only over-reads B_g, so it errs closed. A look that admits and then stages can leave B_g ≥ β_g with no refusal yet: at a call rate (β_g < 1) every first send does. Arming only on a refusal would then let the next first send read the stale B_g, be refused, latch spare_i = 0 and lose its repair. That holds only with no inbound traffic between sources, since an ack refreshes the view too. Arming on the last look keeps the timer wherever the next look could find the path closed. The look is not the producer's last staging, though. After it the producer stages in its wake handlers (the timer flush) and at the next loop top (control replies from its inputs, the resend phase) before the next turn's decision. β_g can also fall between looks: it reads the live window and steps down at a ProbeRtt dip or a loss (reg-handoff-gate §9, §11). So a turn that ended open can begin closed with the timer unarmed. In the sim that is how almost every closure arms under F1 (`unarmed_ref` ≈ `owner_nudges`, reg §19.4). Such a turn is refused, as it would be today, and its own look arms the timer with a nudge one turn body later. The extra reopen delay is at most ℓ̂_p, which L already contains. What F1 adds is that `tx` is fresher today: today's owner keeps republishing while it holds unsent data, F1's only while the last look wanted it. A refusal that only a stale `tx` causes is F1's to own. `unarmed_ref` counts these turns but cannot tell the stale-`tx` ones apart; the guard's witness is refusals and `spare_bind` against the gate alone.
  - **What it removes.** The wakes of an owner whose gate is open: the server's window sender, which stages almost no first sends and whose gate rarely closes (plan 69 stage K: 36 k server wakes per 600 MB row at c2, 65 % of them idle, against 94 closed turns of 1 844 over its 12 G rows), and client paths with headroom (c1s, paced Auto), where B_g + n stays below β_g. It removes nothing at β_g < 1: there one datagram fills the gate, every look wants the timer, and the client wakes once per datagram as today (§12.3's client predictions for the call-rate and headroom cells are superseded by this). On saturated Bulk paths the burst ends at a closed gate (27 k of 27.5 k bursts per c2 row end `drained`), so the last look is nearly always closed and F1 changes little there.
  - **What it moves (two law inputs).** (1) τ̂_o's sample set, as in its provenance row: only waits armed by a wanting look are sampled, so a path that has not closed recently keeps the older estimate, and one that has never closed sits at the 1 ms floor; at its first closure β_g is then up to (L − L_floor)/L lower (−32 % on the plan-68 GK2 line, L 6.14 ms with τ̂_o 2.97 ms) until closed-time samples arrive. On a path that rarely wants the timer, τ̂_o's p99 is the largest of a handful of samples. Because the nudge publishes a stale view before arming, no sample starts from an old publish and fires at once with a near-zero wait. (2) The view's freshness on an open path: srtt and `tx` are refreshed only by activity publishes, so an open, idle path reads them older. Neither is a dial. The witnesses are `owner_timer_wakes`, `owner_nudges`, `tau_o_floor_bind` (the share of turns whose τ̂_o sits at its floor; `tau_floor_bind` counts τ̂_p's), `unarmed_ref` (turns that begin refused although the last look had left the timer unarmed: β_g fell, or another producer staged, between looks) and, off Bulk, refusals, `spare_bind` and coded share.
- **Variant F2: the deadline follows the last publish** (default-off arm `RWM_HOFF_TIMER_FOLLOW`, needs `RWM_HOFF_GATE`; composes with F1; built on branch `gate-cpu`, no row run). Today the deadline is set once, at arming, to `last_full + VIEW_REFRESH`, and later publishes do not move it. F2:

  ```text
     owner:  on every full publish, drop the armed timer; the rule then re-arms it at  last_full + VIEW_REFRESH
     τ̂_o sample  =  fire time − last_full        (today: fire time − arming time)
  ```

  - **Why it is the same bound.** The timer exists to keep the view no older than about VIEW_REFRESH plus the timer's lateness while the owner holds unsent data. A full publish resets that age to zero, so a deadline set from an older publish fires on a fresh view and publishes nothing. Plans 68v–69 count these as `owner_timer_idle`: 35 % of client wakes and 65 % of server wakes at c2 Bulk (plan 69 stage K). Moving the deadline removes them and never lets the view grow older at a fire than today's bound. Without inbound traffic no publish happens between arming and fire, and F2 is today's timer exactly (virtual-time tests `f2_*`).
  - **What it moves: τ̂_o's sample.** The wait is timed from the last full publish, which is the staleness τ̂_o stands for in L. Timed from arming, a deadline that keeps moving would read the whole series of re-arms as one long wait. Each sample is then at least today's for the same fire, since the last publish is at or before the arming. The idle fires leave the sample set; a fire that comes early relative to its arming, at under VIEW_REFRESH, can no longer enter it. So τ̂_o reads the same or higher, and β_g with it (β_g ∝ L). On plans 68v–69 τ̂_o already sits at the 2.97 ms bucket edge (`model-defect-tau-o-quantized`), so the shift is expected to stay inside one bucket. Witnesses: `owner_timer_idle` = 0 (the mechanism), `owner_timer_wakes`, `tau_o`, `tau_o_floor_bind`.
- **Why β_g,i is R_i·L_i.** That is what the pacer can release, at its refill rate, before the producer hands again. A full bucket can add up to its capacity (10–256 MTU) at once; `starve_i` gauges whether that ever empties the queue while the window is open.
- **The 1.25 is not a gain of ours.** It is neither BBR's ProbeBw pacing gain nor a choice made here: it is quinn's pacer law, read through to the bound.
- **R_i follows the window as it grows,** so the bound never throttles Startup or ProbeBw.

**Why the clamp reads the last turn, not a window.**
- **The test any clamp must pass.** Spare is capacity the source is not using. So it must read 0 whenever a first send waits for the path, at any β_g, and must not bind while none does.
- **The window form fails it.**
  - In loss recovery `bbr_rs`'s window is min(W, w_rec), with w_rec ≥ W_tgt(1) = b̂·m̂. For an app-limited flow that is ≈ F, so spare reads ≈ 0 with link headroom on every lossy path.
  - In ProbeBw it reads ≈ 2·(b̂/x)·(m̂/R̄₀) − 1 + A/F, which is the probing margin (1.1–1.8 at c2 by Section 8.4), not link headroom.
- **The B_g/β_g form fails it too.** Over one refill cycle at c2, B_g runs from about β_g − batch up to β_g, so its spare averages ≈ batch/(2β_g) and never reads 0 under saturation. At β_g < 1 it reads 0 whenever one datagram is staged.
- **The predicate passes all four cases:**
  - a call with headroom, Startup and recovery included: each turn ends dry, so repair is r (a recovery window that really blocks a send makes a first send wait, which is true saturation);
  - a call under overload: the path refuses first sends, so repair is 0;
  - c2 saturated: 0;
  - c2 paced at 70 %: +∞.
- **Expected, not yet read by any row or test: it self-limits near capacity.** Repair that pushes the path over capacity makes the path refuse a first send, which stops repair until the source alone fits. Repair then runs at a duty cycle, filling what the source leaves.
- **Per path, at N ≥ 2.** The intake is pooled, so a first send refused by a full path goes to a path with room. The refusing path reads 0 and the path that took it reads +∞.
  - The scheduler-wide spare becomes the max over active paths: repair has somewhere to go if any path has room, and placement routes it there.
  - Today's aggregation is the min of Copa-cwnd spares over the paths flagged active. That changes here.
- **The latch.** The seam reads spare per emitted source, right after that source's own admission. So the value used is the last *completed* turn's, held for the whole current turn.
- **The store pause.** A turn that ends because the store is full has no first send waiting for a path. It leaves the predicate unchanged.
- **Saturating transfers lose proactive repair.** Any transfer that saturates its path off Bulk (Auto or Realtime) has paths refusing first sends on most turns, so its proactive repair is off. Recovery is then by resend. That is §3.3's intended semantics: repair displaces a source one for one on a window-bound path. Stage A of the registration shows it.
- **A known limit: bursts with headroom.** A source that sends in bursts, such as a video frame of ≈ 10 datagrams every 33 ms, can exceed β_g while the link is idle.
  - In ProbeBw after a non-app-limited episode, W ≈ 2·b̂·m̂ + A ≈ 24 datagrams at ≈ 300/s and 40 ms, so R ≈ 750/s and β_g ≈ 3.
  - The frame then goes out in chunks of β_g, one L apart (≈ 4 ms each), and its repair is cut while the link idles.
  - Covering quinn's bucket capacity in β_g (clamp(W·2 ms/srtt, 10, 256) MTU) would fix this, but would hold ≈ 10 datagrams (≈ 0.28 s at 36/s) in quinn under a call-rate overload.
  - This revision does not choose. The limit is registered with a bursty Realtime row, and its result decides whether β_g takes the bucket term.
- **It is a state predicate, not a dial comparison.** It is like the three-knob intake's "a younger unit is waiting". It is discontinuous in queue state, but no dial selects it.
- **It reads no window,** which narrows the Section 8.4 amendment below to R_i alone.

**Shape.**
- **Units.** β_g,i is datagrams. spare_i is in {0, +∞} and enters through min(r_law, ·).
- **Per path.** N enters only through the store bound and the scheduler-wide spare's "some live path".
- **Dials.** No δ, ρ, T or hint enters β_g,i or spare_i.
- **Monotone.** β_g,i rises with cwnd, the timer waits and the work times, and falls with srtt.

**Size, on the §48b CAND rows** (τ̂_o assumed 2.0 ms; τ̂_p p99 from `q8_out.txt`; work times as above):

| cell | L (ms) | β_g (datagrams) | at the path's rate | measured batch | quinn's queue today |
|---|---|---|---|---|---|
| c2 | 4.17 | ≈ 54 | ≈ 5.6 ms | 22 | ≈ 1 800 |
| c8 fast leg | 4.64 | ≈ 61 | ≈ 6.9 ms | 25.6 | ≈ 970 |
| c8 slow leg | 4.64 | ≈ 12 | ≈ 6.7 ms | 5.2 | 480–990 |
| c1s | 6.34 | ≈ 920 | ≈ 10 ms | 57 | ≈ 715 |
| a 36/s call, ProbeBw (cwnd 7–11 datagrams) | ≈ 4.2 | ≈ 0.4–0.6 | — | 1 | — |

- **β_g is ≥ 2.3× today's batch on every path,** so admission forces no finer hand-offs.
- **At c1s β_g exceeds today's queue,** so the gate rarely binds there and changes c1s little.
- **At a call rate β_g < 1.** A first send is handed when quinn's queue is empty, which at 36/s it is within microseconds. Its repair is exempt and staged with it.
- **Exceptions.** In Startup at W_init (200 × 1 200 B), which `bbr_rs` does not leave while app-limited, β_g ≈ 10 at 100 ms. Under quinn's BBR β_g is tens of datagrams.

**What it changes, and what it does not.**
- **Send gate and repair clamp.** Today both read Copa's cwnd and the engine in-flight count I_i (Section 5.7). §48b measured that count at 33–37 at c2 against ≈ 2 000 outstanding, and on that under-read neither bound at c2 or c8. `model-fix-inflight-count` makes the count honest; once it is, the clamp and the saturation filter are predicted to bind during the c2 ramp, on up to 17–35 % of lines (an upper bound from `sout`, not a measurement; `inflight-count.md` §6), and not after it. Under this law the gate reads B_i against β_g,i, and the clamp reads the predicate.
- **Placement.** Its load term I_i/W_i (Section 5.7) would become B_i/β_g,i. That is not in the first build.
- **The store.** The store law is unchanged; its δ term is the open seat below. With quinn's queue empty, Copa's echo-clock RTprop no longer reads it, so the cap can fall from its pin. `store_pin` and a store-limited share are gauged.
- **No ρ bit selects the gate,** and the poll that re-reads it is armed at every ρ.
- **At ρ < 1** the gate adds a source pause where today there is none. Units then wait in the source's queue (the TUN channel, then the kernel's tail drop) instead of quinn's drop-oldest FIFO. The shedding law that belongs there is the three-knob lifetime T (the intake's L1 and wait limit). Promotion at ρ < 1 depends on it, and no interim law is added.

**Amendment to Section 8.4.** Section 8.4 says that "any of our laws that reads the substrate's window or its RTT reads them too" (the authority handover and the ProbeRtt dip), "one more reason the substrate window is not a store-law input". This law reads the window and the RTT in one place, R_i.
- That is not a store-law input, but the reasoning applies: the ProbeRtt dip passes into β_g as a step in time, about one round after W1r2.
- So this section **amends** Section 8.4 for R_i only: the hand-off reserve may read the substrate's window through the `RouteProbe` atomic, because it bounds what the actuator will take. β_g is gauged across ProbeRtt episodes.
- **Until the amendment is accepted,** the read, the republish timer and the gate run only behind a default-off diagnostic environment arm, which is an experiment arm, not a dial.

**Gauges.**
- **Bind gauges:**
  - `hand_bind_i`: the share of producer turns that end with the gate closed, reported with the quantiles of β_i and B_i;
  - `spare_bind`: the share of first sends whose repair is cut by the predicate;
  - `tau_floor_bind`: the share of reads where τ̂_p sits at its cited floor, and `tau_o_floor_bind` the share of turns where τ̂_o does (per path);
  - `store_pin`: the share of lines with n ≥ N·P.
- **Premise gauges:**
  - `reopen_i`: from quinn's queue falling below β_i to the next hand-off, which must be ≤ L_i;
  - `owner_timer_wakes`;
  - `starve_i`;
  - `app_limited_i`;
  - `batch_i`;
  - the `RouteProbe` read counter.

**The full reading (a gauge; no decision reads it).** The spare predicate latches per producer turn, so its bind follows the turn size: on one saturated c2 link it reads 0.078 at one-symbol turns, 0.535 at 8 and 0.998 at 64 (`gate-realtime-goodput.md` §11). The turn decides when the producer looks, not whether the path is full. The full reading takes the same event, a refusal, and holds it for as long as the queue the refusal proves stays non-empty.

*The sentence.* Path i is full from a refusal until its hand-off queue next drains: in that interval the path never had a free slot and a first send has waited for it, so a repair staged there displaces source one for one.

```text
   full_i  ←  1   at a refusal on path i (B_i ≥ β_i with a first send waiting; not on a store-full turn)
   full_i  ←  0   at a reading with B_i = 0                                  (cold start: 0)
   full_share_i  =  Σ_{first sends on i} full_i  /  #first sends on i          per [HOFF] window
   full_time_i   =  Σ_{turn-top intervals (t_k, t_k+1] with full_i(t_k) ∧ B_i(t_k+1) > 0} Δt  /  Σ Δt
   scheduler-wide: full = min over active paths of full_i                    (no path has a free slot)
```

| symbol | provenance |
|---|---|
| refusal | the gate's own event (the law above), measured at the turn top and at the mid-turn check |
| B_i | measured (the law's backlog) |
| the clear at B_i = 0 | definitional: a queue's busy period ends when it empties [Kleinrock1975]. Between readings B_i falls, except for datagrams staged without a reading (the producer's exempt staging in its wake handlers and at the loop top, another producer on the path). Without those, B_i > 0 at a reading means the queue held since the producer's last staging. With them a drain can be missed, so the latch over-reads by at most the exempt traffic's own span |
| the unit | first sends, the unit `spare_bind` counts and the clamp acts on; `full_time` is reported beside it, at the resolution of the turn-top spacing |

*Shape.* No constant and no dial: δ, ρ, the hint and N enter nowhere. The turn size moves only the instants at which the producer reads, never the state read. It is a state reading in {0, 1}, like spare_i, per path; at N ≥ 2 a first send refused by one path and taken by another leaves the second path's latch alone.
- Saturated (c2): the gate holds B_g near β_g, so the queue rarely drains and full holds from the first refusal at every turn size. The sim reads 0.93–0.97 per tick, not 1 (`turn-size-full-reading.md` §4).
- Headroom (paced 70 %): each datagram drains before the next arrives and no first send waits, so full = 0.
- Frames above β_g with headroom: full from the refusal at B_g ≈ β_g to the frame's drain, the same B_g at every turn size, so an interior share; the queue empties between frames and the latch clears. In the chunked-β_g limit above (the link idles between chunks) it reads 0, as it should: the queue drained.
- ρ < 1: the latch reads no ρ.

*What it is for.* It is the reading the spare predicate was meant to take ("it must read 0 whenever a first send waits for the path, at any β_g, and must not bind while none does"), without the turn. It is the input a δ-priced brake needs: the open δ seat (`realtime-goodput-098.md` §9.4) prices repair only where it displaces source. Limits: exempt datagrams staged between readings can hide a drain, and they can hold B_g above 0 with no first send waiting. A source that goes dry after a refusal therefore leaves the latch set until the queue drains, which exempt traffic can delay. The agreement across turn sizes is a sim result: the paused clock puts refusals on the 1 ms poll grid, and the VM's refusal statistics are not shown. Registered and read in `docs/derivations/turn-size-full-reading.md`.

**The turn from the dial** (built on branch `brake-dial`, owner decision 2026-12-08: S0; `docs/derivations/turn-brake-dial.md`). The producer turn and the packer read the dial's position, not the hint; the repair clamp is unchanged (r_eff = min(r_law, spare), the latch above). Both named points keep today's machine exactly; only the settings between them move.

*The sentence.* The latency dial sets how many queued first sends one producer turn hands and how long the packer holds a partly filled symbol; at Auto and at Realtime it reproduces today's machine.

```text
   φ(δ)    = clamp(−log2 b(δ), 0, 1)                     0 at Auto and below, 1 at Realtime and above
   n_turn  = round(B_emit^(1 − φ)),   B_emit = 64                   first sends per producer turn (replaces "64, or 1 at the Realtime hint")
   τ_pack  = φ · 1 ms                                     the packer's hold (replaces "1 ms at the Realtime hint, no packer otherwise")
   r_eff   = min(r_law, spare)                           unchanged; spare is latched per turn, so its bind follows n_turn
```

| symbol | provenance |
|---|---|
| b(δ) | shipped: `span_horizon_b` (Section 5.4); φ is a composition of it, no constant |
| B_emit = 64 | declared: `RWM_EMIT_BURST`, the shipped quantum |
| 1 ms | declared, no derivation: today's Realtime packer timeout, kept so the named point does not move |
| the log-linear path of n_turn and τ_pack | **interpolations of existing numbers, not derivations**: they join 64 and 1 symbols, and 0 and 1 ms, along φ, the dial's log-δ position. No law sets the turn or the hold between the named points; the path is chosen like every shipped dial function's (b(δ), the scheduler weights). A derived turn size (F03's τ_b(δ), which needs an honest RTprop) would replace it |

*Shape.* At φ = 0: n_turn = 64, τ_pack = 0 (a packet leaves in the push that framed it, as `frame_window_packet` did). At φ = 1: n_turn = 1, τ_pack = 1 ms (today's packer). Every engine value there is today's exactly (64^1, 64^0 and −log2 ½ are exact). Between the named points n_turn falls 64 → 22 → 8 → 3 → 1 at δ = 0.5, 1.6, 5, 16, 50, and the latch's bind falls with it (c2: 0.99 → 0.93 → 0.52 → 0.21 → 0.02 on the Auto hint). No hint is read; the ρ conjunct of the batching scope stays (ρ debt), so at ρ < 1 turns are one symbol at every δ. Symbol size stays hint-keyed (512 B at Realtime), so between the named points the two hints still differ by it.

*The full reading stays a measured gauge.* No decision reads it. A brake that reads it at every δ needs a derived price of repair on a full path, which is open (`docs/derivations/full-term-research.md`). The declared weights tried in the table (β = 4φ(1 − φ) with g = 1 − φ or (1 − φ)²) were not adopted: they have no derivation, and they cut harder between the named points than at either end at ρ < 1.

**The δ seat: the entrance limiter (Section 6.9).** The law keeps δ out of the hand-off, so the queue it creates waits upstream, at the TUN entrance. Section 6.9 gives that queue its law: one queue per inner flow with a per-flow setpoint q(δ) of the inner round trip; admission below the tunnel's capacity (the rate stage) is open there. The two candidates named here before are not taken. The three-knob intake wait limit is a ρ < 1 shedding law by age, not built. A δ-priced brake below the controller's window only moves the surplus (Section 6.9).

### 6.9 The entrance limiter (flow stage and a configured rate built; automatic rate stage open)

ADR-0094. Built (`raptorpath/src/tun/entrance.rs`): the flow stage with interval form a, and the user-configured rate `rate_limit_mbit` (owner, 2026-12-16: 0.1 ships a configured rate; the automatic rate stage goes to 0.2, roadmap `rel-law-entrance-rate`). Owner decision 2026-12-16 (roadmap `rel-law-entrance-limiter`; release 0.1 waits for it). Implementation brief: `docs/derivations/entrance-limiter-impl.md`. This section closes the δ seat that Section 6.8 left open. It replaces the single-FIFO intake sojourn law (ADR-0092, Proposed, never merged; branch `law-intake-delta-seat` `7c9cf9a1`, build `intake-law-build` `fdd588fc`). It is not paired with the window probe-margin cap (ADR-0093, same branches).

**Revision 2 (2026-12-16, after an independent review of `efe2949d`, whose write-up is lost; see roadmap infra-defect-lost-evidence).**
- **The rate stage of revision 1 is withdrawn.** It was a BBR-style max filter with a probe. Against a source that obeys the flow stage's signal it either pins the probe on (A = 1.125·Ĉ) or ratchets Ĉ down. The cause and the evidence are under "Why the rate stage is open", below.
- **The flow stage stands,** with a fixed interval in place of the passive TCP-timestamp RTT.
- **Ĉ's input becomes a count-based delivered counter.**

**Why the earlier fixes failed.** A tunnel that hides loss has to make the inner flow's congestion signal itself. On main it gives none until the TUN channel overflows. On the VM's download row that is about 2 700 drops in 120 s, behind 0.6–1.1 s of queue: ping p50 592 ms and p95 1 108 ms, against 42 ms idle.
- **Upstream brakes only moved the surplus.** Both window caps and BBR pacing emptied the wire queue and filled the entrance by the same amount. With `bbr_rs`'s window capped, the wire held 0–14 ms and the entrance 590–655 ms. With pacing in the sim, the wire went from 92 to 10 ms and the entrance from 1 081 to 1 187 ms.
- **The single-FIFO sojourn law signalled too early.** It gave the signal but cost 31 % of goodput in the closed-loop sim (0.692 of capacity). Its interval (91 ms) was shorter than the inner round trip (149–280 ms), so CoDel read each window's clump as a standing queue. Speed followed the interval: 0.69, 0.80 and 0.92 at 1×, 2.5× and 4× (sim, one seed, write-up lost; see roadmap infra-defect-lost-evidence §2.0).

**What worked.** CAKE on both TUN devices at a fixed rate, with no engine change (VM, soak topology, n = 2, `cake-rows-vm/table.txt` (raw data not kept)).
- **At 22.5 Mbit/s** CAKE gave download ping 83 / 142 ms (p50 / p95) at 21.2 Mbit/s, against main's 592 / 1 108 ms at 23.8. In the delivered-rate units used below, 22.5 Mbit/s is 0.898–0.912 of main's delivered inner-IP rate (passes 1 and 2).
- **Above that it failed.** At 25.5 Mbit/s (1.018) ping was 256 / 622 ms. During a path outage every fixed rate failed (O1 p95 2.4 s), because a fixed rate cannot follow a fall in capacity.

CAKE did two jobs: an early signal per flow, and a load held under the tunnel's own capacity. The flow stage below is the first job, and the rate stage is the second.

*The sentence (flow stage).* The tunnel keeps one queue per inner flow and serves the queues in turn. It signals a flow (CE mark, or a drop) when that flow's own queue has stood above its setpoint for one interval, where the interval covers the inner round trip.

```text
   flow stage (per inner flow f, on dequeue from the flow queues)
      f      =  salted hash of (protocol, src, dst, sport, dport) into 1 024 queues; ports only for TCP and UDP
      serve:  DRR++ with quantum = the device MTU, new flows before old (RFC 8290 §4)
      I      =  I_a = max(100 ms, R_t)   (built; I_b = R_t + 100 ms is the test seam `ENTR_IVL=b`; same for every flow)
      R_t    =  the tunnel's round trip: admission to end-to-end ack, windowed minimum over the last 16 rounds
      T_e      =  q(δ)·I + κ(δ)·R_t      q(δ) = (b(δ) + 1)/30 (Section 6.1),  κ(δ) = b(δ) − ½   ("The target", below)
      CoDel(T_e, I) on each flow's head (RFC 8289 §5.5–5.6), sojourn from the reader's fd read, the byte rule per flow
      signal: CE if the packet is ECT(0), ECT(1) or CE (RFC 3168 §5); drop otherwise
      limit:  4 096 packets in all; on overflow drop from the head of the queue holding the most bytes (RFC 8290 §4.1)

   delivered counter (input of any rate stage)
      D(t)   =  next_expected + received_above                the count of distinct seqs received, on every WindowAck
      Δacked =  Σ inner IP bytes of the seqs D advanced over  (exact below the frontier; mean bytes per seq above it)
```

| symbol | meaning | provenance |
|---|---|---|
| I_a = max(100 ms, R_t) | the interval, form a | cited: RFC 8289 §4.2, "For devices intended for the normal terrestrial Internet, INTERVAL SHOULD have a value of 100 ms"; RFC 8290 §5.2.1. CAKE ran with `rtt 100ms` at its working point (`cake-cfg.txt`), and one CUBIC flow kept 0.987 of the shaper busy. The max with R_t keeps the interval above the part of every inner round trip the tunnel itself adds |
| I_b = R_t + 100 ms | the interval, form b | the tunnel's measured round trip plus RFC 8289's allowance for the path outside it. It covers downloads from far servers, which I_a under-reads once R_t + outside > max(100 ms, R_t) |
| R_t | the tunnel's own round trip | measured: admission to the WindowAck that counts the seq, a windowed minimum over 16 rounds (so the tunnel's own queue does not lengthen the interval) |
| q(δ), T_e = q·I | the setpoint, a share of the same round trip | cited and shipped: RFC 8289 §4.3, "the best TARGET value is 5-10% of the RTT"; `codel_setpoint_q` (Section 6.1) |
| DRR++, quantum, new/old lists, 1 024 queues, salted hash, head drop from the fattest queue | the flow stage | cited: RFC 8290 §4, §4.1, §5.2.4–5.2.5. The quantum is the device MTU, as RFC 8290's 1 514 is the Ethernet MTU plus header |
| 4 096 packets | the memory bound | ADR-0011, today's intake channel, moved to the flow stage's total |
| D = next_expected + received_above | delivered seqs | measured: carried on every `WindowAck` at every ρ (`net/receiver.rs`, `recv_above.sync`); see "The delivered counter" |

*Why a fixed interval, not the flow's own RTT* (revision 1 used passive TCP timestamps).
- **It measures the wrong half.** The endpoint matches a timestamp leaving its entrance with its echo returning at its egress. That is entrance → receiver → entrance. For a download the entrance is the tunnel server, and the leg it misses (content server → tunnel server) is the internet path. That error is the short interval that cost ADR-0092 31 %.
- **It covers too few flows.** Flows without timestamps (QUIC, UDP, VPNs inside the tunnel, possibly Windows clients) would fall back to a constant anyway.
- **No rig sees the error.** On the VM iperf runs in the endpoints' own namespaces, and the sim's outside delay sits on the receiver side.

A fixed form is one formula for every flow, with no parser on the two hot paths and no fallback step. With flow queues, an interval that is too long costs only that flow's own standing wait. The passive reading comes back only if both fixed forms miss the goodput bar, as its own change. The brief adds a sim cell with the outside delay on the source side and a VM row with `tcp_timestamps = 0`.

*The delivered counter* (revision 1 named the per-seq SACK release marks).
- **The release marks are ρ-gated.** They exist only at ρ = 1 (`store_sack_release_on = reliable`, `net/sender_policy.rs`; the SACK channel is `None` otherwise). Feeding Ĉ from them would give the estimator a different input at ρ < 1. That is a ρ-selected input without any comparison on ρ.
- **They thin out in an outage.** The SACK report names at most 64 ranges, on a depth-16 `try_send` whose failure is dropped. A dark leg strands one hole per packet, so the cap binds exactly then.
- **The count-based counter has neither problem.** D = next_expected + received_above is on every `WindowAck` at every ρ, uncapped, and needs no channel.
  - **At ρ = 1** it is the count of distinct seqs received, so it is exact.
  - **At ρ < 1** next_expected also passes seqs the receiver gave up on, so D over-counts by those seqs. The bias is one-signed (Ĉ reads high, so the limiter binds less), and it is bounded by the give-up count. That count is not on the wire today. Making D exact at ρ < 1 needs that count added to `WindowAck`, a wire change left to the rate stage's own derivation. The ρ < 1 seat is deleted (ADR-0098 change (b)); the same one-signed bias returns at a finite λ, where the sender's floor passes given-up seqs.
- **Bytes.** Inner bytes per seq come from the sender's own record: inner packets are never split across symbols (`net/framing.rs`), so bytes are exact below the frontier and a running mean above it.
- **Repaired symbols** are counted like received ones (`received_seqs` takes recovered seqs).

**Why the rate stage is open** (review MF1; the reviewer's fluid model `probe_latch.py`, copied with this revision's extension to `docs/derivations/entrance-limiter/model/` (`grow.py`, sweeps `sweep.py` K1–K6 and `sweep2.py` the delay forms); one ACK-clocked CUBIC flow behind the flow stage, an elastic in-tunnel queue up to 200 ms). Revision 1's law was:

```text
   A = (1 − ε)·Ĉ·(1 + p·π),   Ĉ = max of delivery samples over 16 loaded rounds,   probe every 8th round, repeated while source-limited
```

- **The probe needs a backlog the flow stage removes.** A probe round admits (1 + p)(1 − ε)·Ĉ while an ACK-clocked flow still arrives at about A. So it needs a standing backlog of p·R_t = 0.25 of a round. The flow stage holds a flow that obeys it at q·I = 0.05–0.16 of a round.
- **With the repeat rule, π is stuck at 1.** The probe almost never completes, so the limit sits at 1.125·Ĉ. Model: π = 1 for 93–94 % of the time, and the in-tunnel queue reads p50 54–97 ms and p95 185–195 ms. CAKE's F093 row (a limit at 1.117 of the delivered rate) measured 389 / 798 ms.
- **Without it, Ĉ ratchets down.** Cruise samples read (1 − ε)·Ĉ and age the window. Model: Ĉ/C falls to 0.04–0.73, and goodput to 0.20–0.26 C.
- **The structural fact is the source.** BBR's probe works because BBR is its own source. Here the source is another endpoint's congestion control, clocked to A and held near A by the flow stage. While A < C, the tunnel learns only that C ≥ A.
- **Information about C arrives only when the tunnel saturates,** and saturation shows only as the tunnel's own queue: a delay, or inflight beyond one BDP.

This revision tried one pass of laws that hold Ĉ when unloaded, raise it while the entrance is backlogged, and set it from the delivered rate when the tunnel shows a queue. The predicates tried: in-tunnel inflight above Ĉ·R_min; a per-round delivery deficit; their conjunction; the delivery deficit against A; and a min-filtered standing delay with and without an rttvar margin. Each fails by its formula, not by tuning:
- **Inflight above Ĉ·R_min.** Cruise inflight is (1 − ε)·Ĉ·R̄, so the predicate holds only while R̄/R_min < 1/(1 − ε) = 1.11. In the model it is marginal at 20 ms of delay jitter and collapses (Ĉ → 0) at 40 ms. This is ADR-0093's loop-margin problem in a new seat: that branch's stored c2 rows read R̄/R_min = 1.48–2.51. Two paths at 41 / 82 ms have no single R_min.
- **A per-round delivery deficit against a margin.** The margin must exceed the per-round rate noise. Below the margin the law climbs past C unseen: Ĉ reached 1.13–1.19·C in the "passing" cells, which puts A at 1.02–1.07·C, the F085 point that failed on the VM. Without a margin, a source-limited round reads as a deficit, and Ĉ collapses.
- **A delay threshold with a measured jitter margin.** The margin (rttvar of the round) contains the queue it should detect. The threshold rises with the queue, and A runs away (Ĉ/C up to 73).
- **The common element is the operating point.** A law that discovers capacity must touch C. It can then hold the in-tunnel queue near a delay bound, and its admission averages somewhere between (1 − ε)·C and C. That point, not ε, is what the VM anchors constrain (0.898–0.912 works, 1.018 fails). No predicate tried keeps A's median below C under jitter.

*What a rate stage must provide* (the open seat; no law ships until the paper gives one):
1. **An integrating fullness observable,** per path. Candidates to read, not adopted: `bbr_rs`'s srtt − min_rtt per path, already printed (E03: min_rtt is honest only while the path's queue is held near empty); and the hand-off gate's refusal, which comes 100–250 ms late on today's windows. cake-autorate (github.com/lynxthecat/cake-autorate, `defaults.sh`, fetched 2026-12-16) uses one-way delay deltas against a slowly rising baseline: 30 ms per sample, 3 of 6 samples, a rate cut scaled by the delay excess (0.99–0.75), and up to 4 % up per refresh under load above 75 % of the rate. Those are declared constants for an access link, with no derivation.
2. **A jitter margin taken from a measured quantity that does not contain the queue itself.**
3. **The mean and the peak of A/C as derived quantities.** They are registered against the anchors 0.898–0.912 (works) and 1.018 (fails). A median above 1 is a fail by construction.
4. **A source that obeys the flow stage.** Every check runs against one.

*The interim the brief builds.* The flow stage, with the rate stage as a constant-rate test seam (`ENTR_RATE_MBIT`). In the sim and on the VM it reproduces CAKE F075 with the engine's own flow stage. That separates a flow-stage miss from a rate-stage miss before any rate law exists, and it maps the operating point between 0.90 and 1.0 of C (step 0). Whether 0.1 can ship the flow stage alone, or with a configured rate as CAKE ran, is an owner call. A configured rate is a declared resource bound with the outage defect CAKE showed.

**The target** (2026-12-17; branch `entrance-delta-target`). The flow stage's setpoint was q(δ)·I alone: 5–10 % of a 100 ms interval. Behind a configured rate that cost a saturating download 18–20 % of its speed on the VM, against 2–5 % for the same flow at a deeper target. The δ dial prices delay, so it now sets how much of the tunnel's round trip a flow may keep standing.

*The sentence.* A flow is signalled when its own queue has stood above its target for one interval. The target is CoDel's setpoint plus a share of the tunnel's round trip that grows as the delay price falls: none at Realtime, half a round trip at Auto, one and a half at Bulk.

```text
   T_e  =  q(δ)·I  +  κ(δ)·R_t          κ(δ) = b(δ) − ½          (R_t not yet measured: the κ term is 0)
```

| symbol | meaning | provenance |
|---|---|---|
| q(δ)·I | CoDel's setpoint | as above, unchanged |
| b(δ) | the dial's position in round trips, ½ / 1 / 2 at δ = 50 / 0.5 / 0.005 | shipped: `span_horizon_b` (Section 5.4), clamped to its own range [½, 2] (`SPAN_HORIZON_B_MIN/MAX`) |
| ½ | b(δ_Realtime), b's lower end | so that κ(Realtime) = 0: Realtime keeps today's target exactly |
| R_t | the tunnel's round trip | as above (measured, windowed minimum over 16 rounds). The scale of the standing queue a loss-based flow needs is its own round trip (the CUBIC relation below); R_t is the part of it the tunnel measures, a lower bound |
| slope 1 of κ in b | how far the dial moves the target | measured: the VM sweep `entrance-tgt-vm` (raw data not kept) (D4 and R1 rows, n = 2, Auto, `--rate-limit 22.5`, R_t 45–50 ms). With slope 1, Bulk's κ = 3/2 puts T_e at 10 + 1.5·R_t = 77–85 ms, the sweep's T_e = 80 ms point. Fitting that point alone gives a slope of 70 ms / (1.5·R_t) = 0.93–1.04 over the sweep's R_t; 1 is inside it |

*Measured anchors* (the sweep; T_e is the total target; goodput is iperf's TCP payload, `d_mbit` the delivered inner IP rate from the `[ENTR]` line; the no-limiter row is 22.0 Mbit/s at ping 496 / 971 ms).

| T_e (ms) | ping p50 / p95 (ms) | goodput (Mbit/s) | of no-limiter | d_mbit / A | bulk sojourn p50 / p99 (ms) | signals / episodes per 120 s |
|---|---|---|---|---|---|---|
| 6.7 | 71 / 94 | 18.1 | 0.82 | 0.79–0.83 | 7.6 / 37 | 22–23 / 19–23 |
| 20 | 76 / 110 | 19.1 | 0.87 | 0.85–0.86 | 14 / 47 | 20–22 / 18–20 |
| 40 | 79 / 120 | 19.8 | 0.90 | 0.88 | 27 / 58 | 22 / 18–20 |
| 80 | 82 / 128 | 21.0 | 0.955 | 0.94 | 55 / 82 | 18–24 / 16–19 |

The sparse probe pays +11 ms at p50 and +34 ms at p95 from T_e = 6.7 to 80 ms (ping 71 / 94 → 82 / 128 ms; the D4P probe flows 99 → 139 ms at p95): flow queueing keeps the bulk flow's own wait off it, and what it pays is the shared queue inside the tunnel. Every row of the sweep ran at Auto's δ: the Bulk and Realtime readings below are transferred along T_e, not measured at their own δ.

*Preset values* (I = 100 ms for R_t ≤ 100 ms).

| R_t | Realtime | Auto | Bulk |
|---|---|---|---|
| 45 ms | 5.0 ms | 29.2 ms | 77.5 ms |
| 50 ms | 5.0 | 31.7 | 85.0 |
| 90 ms | 5.0 | 51.7 | 145.0 |
| 150 ms (I = 150) | 7.5 | 85.0 | 240.0 |

At the sweep's R_t, Auto sits between the T_e = 20 and 40 ms points (0.87–0.90 of the no-limiter goodput) and Bulk on the 80 ms point (0.955).

*The CUBIC utilisation relation* (derived for the shape; it does not set κ's value). Take one CUBIC flow (RFC 9438: β_cubic = 0.7, C = 0.4) at a bottleneck of rate C_b and base round trip R, signalled once each time its standing queue reaches x·R. Its window at the signal is W_m = (1 + x)·C_b·R. After the signal, W(t) = W_m − C·(K − t)³ with K³ = W_m(1 − β_cubic)/C, and the next signal comes at t = K. In s = t/K the profile is W/W_m = 1 − (1 − β_cubic)(1 − s)³, whatever the scale. The flow fills the bottleneck while W ≥ C_b·R, so

```text
   u(x) = ∫₀¹ min(1, (1 + x)(1 − (1−β_cubic)(1 − s)³)) ds
        = y* + (1 + x)·[(1 − y*) − (1−β_cubic)/4·(1 − y*⁴)],   y* = (x / ((1−β_cubic)(1 + x)))^⅓,   for x < (1−β_cubic)/β_cubic
        = 1                                                                             for x ≥ (1−β_cubic)/β_cubic = 3/7
```

u(0) = 1 − (1 − β_cubic)/4 = 0.925, u(0.1) = 0.967, u(0.2) = 0.987, u(3/7) = 1. What the relation gives: a loss-based flow's utilisation is a function of x = T_e/R alone, so a target that is to hold a utilisation scales with the round trip. That is why κ multiplies R_t and is not a constant in ms.

**Finding T1: the relation misses the VM in both level and position.** At the sweep's points (inner round trip about 70 ms by ping, so x ≈ 0.1, 0.3, 0.55 and 1.1) it predicts 0.97, 0.996, 1 and 1. The VM measures 0.79–0.83, 0.85–0.86, 0.88 and 0.94 of A, and utilisation keeps rising well past x = 3/7, where the relation saturates. A smaller β_cubic does not explain it either: at β_cubic = 0.49 (two reductions per episode) the floor is 0.87, above the measured 0.82, and 0.98 where the VM reads 0.90. Candidate causes, not separated: round-trip variation from two paths (20 and 40 ms legs) with the receiver's in-order hold, so the window needed at the slow leg exceeds C_b·R_min; the configured rate A against a tunnel whose own delivery varies around it; and the source's recovery after each signal. Until one is shown, κ's value is the measured one above, and the relation is used for its shape only. No law-ledger row covers the entrance laws yet; T1 is recorded here and on the roadmap node `rel-entrance-delta-target`.

*Shape* (target).
- **Units.** κ is a number of round trips; T_e is in seconds.
- **δ.** q and b are both non-increasing in δ, so T_e is too, and affine in b: continuous and monotone through every preset (test `the_target_is_continuous_and_monotone_in_delta_with_the_kappa_term`, ±2 % in δ at R_t = 50 and 150 ms). No threshold on δ, no hint read: the engine passes b(δ) as a number (`diag::entrance_inputs`), and `entrance.rs` receives q and κ.
- **ρ.** Not read.
- **N.** No path count: R_t is the tunnel's round trip at any N (test `the_entrance_target_is_the_same_at_one_and_two_paths`, absolute at N = 1 and 2).
- **Clamps.** None new; b's clamp is its own range.
- **Absolute pins.** `the_target_is_q_times_i_plus_kappa_times_r_t_at_the_presets`: 5 / 31.667 / 85 ms at R_t = 50 ms, 7.5 / 85 / 240 ms at R_t = 150 ms, q·100 ms before the first round.
- **Gauge.** `tgt_us` and `rt_ms` on the `[ENTR]` line.

*Registered prediction for the VM proof* (D4 row, `--rate-limit 22.5`, n = 2). Realtime: T_e = 5 ms, goodput about 18 Mbit/s, ping p50 about 70 ms. Auto: T_e = 29–32 ms, goodput 19.1–19.8 and ping p50 76–79 ms. Bulk: T_e = 78–85 ms, goodput about 21 and ping p50 about 82 ms. A preset reading outside its neighbouring sweep points is a miss.

*Known limits* (target).
- T_e grows with R_t: at R_t = 150 ms Bulk holds 240 ms of its own queue. Bulk declares that delay acceptable; flow queueing keeps it off other flows. The 4 096-packet total still bounds it.
- The slope rests on one rig, one δ and one R_t. The sim screen ran at the same R_t (45–50 ms), so the scaling with R_t is untested on either; a long-R_t cell is the open check.

*Sim screen* (closed-loop T5, `intake_law_closed_loop`, `T5_K=0.95`; base = the merge commit `7d45a82c` with T_e = q·I, law = this branch; R_t 45–50 ms in every cell).

| cell | T_e (ms), base → law | goodput / C_sim | probe p50 / p95 (ms) | bulk RTT p50 (ms) | bulk sojourn p50 (ms) | signals / episodes |
|---|---|---|---|---|---|---|
| realtime:1 | 5 → 5 | 0.735 → 0.735 | 141 / 151 → same | 149 → 149 | 5.7 → 5.7 | 42 / 19 → same |
| auto:1–3 | 6.7 → 30 | 0.610–0.619 → 0.714–0.723 | 143 / 163–166 → 146–147 / 177–181 | 151 → 156–158 | 5.2–5.3 → 8.0–8.8 | 32–44 / 25–27 → 35–50 / 22–24 |
| bulk:1 | 10 → 85 | 0.528 → 0.756 | 146 / 203 → 175 / 264 | 169 → 227 | 11.3 → 43.4 | 29 / 25 → 39 / 26 |

- **Realtime is the identity witness.** κ = 0, and the cell's `[T5ARM]` line is identical on both trees.
- **Auto:** +16–18 % goodput, for +3–4 ms of probe p50 and +14 ms of p95.
- **Bulk:** +43 % goodput, for +29 ms of probe p50 and +61 ms of p95. **Finding T2:** in the sim the sparse probe pays for Bulk's deeper queue through the shared tunnel (wire queue 5.4 → 19.5 ms, hold and other 51 → 67 ms). On the VM it paid +11 ms at p50 and +34 ms at p95 from T_e = 6.7 to 80 ms at Auto. The VM proof's Bulk row must read the probe, and a VM cost near the sim's is an owner question (Bulk declares delay acceptable for its own flow, not for the others).
- **Bar (B) fails in every cell on both trees.** The sim's utilisation is below the VM's at every target (0.61 against 0.82 at Auto's q·I), and signals run 1.4–2 per episode against 1.1–1.2 on the VM. The gap is not explained here; it is the same on both trees, so it is not this change's.
- **Bars (A) and (C) fail only at Bulk with the law** (probe p50 175 > 155 ms and p95 264 > 253 ms; the 1 Mbit/s flow's RTT p50 175 > 155 ms).

*Which sources.* As ADR-0092 decided, and for the same reason, the entrance acts on a source whose only congestion signal is loss or CE: the kernel device (`TunDevice::create`) and its in-memory model (`TunDevice::memory_stack`).
- **MemTun keeps today's intake.** A source that blocks on the intake (`raptorpath perf`'s MemTun) is already flow-controlled by the channel. Its packets have no recovery outside the tunnel, so one dropped chunk would leave an object unfinished forever.
- **A device property.** It is fixed when the device is built, and never read from δ, ρ or the hint.
- **Consequence for the guards.** Every `perf` row, the sim's existing scenarios and the off-Bulk harness are unchanged by construction; their guard is the identity variant (`docs/derivations/guard-offbulk.md`). The kernel-TUN rows and the closed-loop sim test are where the law acts.

*Why flows.* A ping, a DNS reply or a call is a sparse flow. It enters on the new-flow list and leaves ahead of the bulk backlog (RFC 8290 §1.3), so it waits for the tunnel's own delay and not for the download's queue. CAKE's D4P rows: probe flows at 92 / 194 ms (F075), against 294–323 / 712–737 ms on main. The flow stage alone cannot keep the in-tunnel queue down. Without a rate below capacity the surplus still waits inside the tunnel, which every flow shares (F093: 389 / 798 ms).

*Shape* (flow stage).
- **Units.** Seconds; signals are per packet.
- **δ.** It enters only through b(δ) in T_e (q and κ), continuous and monotone. I reads no dial.
- **ρ, hint.** Neither is read. The counter D is the same at every ρ; its ρ < 1 bias is stated above.
- **N.** Order 1, with no path-count input. R_t is the tunnel's round trip at any N.
- **Clamps.** I_a's max and the 4 096 total each get a bind gauge (`ivl_rt`, `ovf`).

*Underload identity.* Below saturation no queue holds more than one producer turn's packets, and CoDel's minimum sojourn stays under T_e. One flow is then byte-identical to main. With several flows DRR++ can interleave packets that arrived in the same turn, so the claim there is per-flow order and zero signals.

*Gauges* (`[ENTR]`, once per second under `RWM_DIAG`, kernel source only).
- **Flow stage:** `flows sparse ovf dropping sig mark drop ep nostarve ivl_us ivl_rt tgt_us soj_sparse_p50/p99 soj_bulk_p50/p99`.
- **Counter and seam:** `d_mbit` (delivered, from D), `rt_ms`, `seam_mbit` and `achieved_mbit` (admission while backlogged; their ratio is the pacer-shortfall gauge).
- **Kept:** `chan_full ring_drop rd_batch`.

*Known limits.*
- Without a rate stage, the in-tunnel queue under a saturating flow is main's.
- A full stall is still bounded only by the 4 096 packets.
- Delay inside the tunnel is shared by all flows.

---

## 7. The Recovery Decision

### 7.1 The shipped recovery plane

A hole is a sequence number the receiver has not received while a later one
has arrived. The receiver reports holes in `WindowAck` SACK ranges, at most
once per `GAP_ACK_MIN_INTERVAL` = 2 ms. The sender turns a reported hole into
an exact retransmit when its per-path loss-detection law fires:

```text
   time threshold:    age(f)  ≥  max( 9/8 · max(SRTT_p, EWMA_p) , 10 ms )
   packet threshold:  #{ q ∈ D : path(q) = p, q > m_f }  ≥  3
        f    = the seq's live flight (its last send: the original, else the last resend), sent on path p
        m_f  = the highest source seq emitted when f left (an original: its own seq)
        D    = ∪ over every gap report R the sender dequeues of SACK(R), at full extent,
               less the seqs that had a resend when first folded
```

`mp_time_threshold_split`, `MP_PACKET_THRESHOLD = 3`, `mp_hole_ripe`
(`net/recovery_laws.rs`); always on for reliable plain-window
(the `RWM_RECOV_MP` and `RWM_RECOV_MP_LAW` switches were removed in untangle U6).
At one path the law does not suppress at all: every reported hole is
answered at once. It is RFC 9002's loss detection [RFC9002] generalised per
path: the live flight is the last (re)send, so a retransmit is clocked on its own path, and
the cross-path packet threshold is deliberately not used, because cross-path
sequence gaps are exactly the reordering that multipath QUIC handles with
per-path packet-number spaces. The previous global gate read
scheduler-created cross-path gaps as holes: 82 % of retransmits at the
symmetric dual fired while their flight was still inside its own path's
expected arrival window. Per-path detection cut the retransmit share there
from 14.9 % to 4.5 % of source (below the single-path 8.2 %) and removed the
dual-c1 retransmit flood (8.5 % → 0.7 % of source). A time threshold alone
cut the waste and cost throughput (on a frontier-serialised store, recovery
latency buys back every megabit the waste had cost); the packet threshold is
the fast channel that makes the law pay.

**A resend is judged by the same rule as an original** (owner requirement,
2026-12-08: a lost resend is resent by the same rules as the original
packet; roadmap `rec-resend-same-rules`). The sentence: a flight is lost once
three symbols sent after it on its own path are known delivered, or once it
is older than its path's time threshold; an original and a resend are both
flights.

- *Why m_f.* RFC 9002 counts packet numbers, which are send order. Here
  the evidence is source seqs keyed by their placement path. Originals are
  emitted in seq order, so on one path "seq > s" is "sent after s", and
  m_f = s for an original is the shipped rule exactly. A resend of s leaves
  after every source seq ≤ m_f, so the path-p seqs that left after it are
  exactly those above m_f. Each path is FIFO (one data lane per path, staged
  in order), so three of them delivered means the resend was overtaken:
  lost, with kPacketThreshold absorbing in-path reordering as in the RFC.
  Counting the seqs above s instead (the reason resends were excluded
  before) would count originals that were already on the wire before the
  resend left.
- *Shape.* One formula for every flight; no branch on N, hint, δ, ρ or on
  "is a resend". m_f is a stamp taken at the send. Units: seqs on both
  sides. Monotone: more delivered evidence can only declare sooner.
- *Symbols.* m_f: the sender's own emission record (`source_path_map`'s
  highest key at the send). 3: kPacketThreshold, cited [RFC9002 §6.1.1].
  D: measured, the receiver's SACK ranges (`received_sack_ranges`) as each
  report carries them, keyed by `source_path_map`. No new constant.
- *The delivered set is state, folded by membership.* Delivered is
  monotone, so the union of every report's SACK ranges is a set of true
  facts, stale reports' included. Each seq enters D once, on the first
  report that shows it (`mp_ingest_evidence`, which keeps the folded
  intervals; the cumulative ack prunes it). The fold runs on every dequeued
  report, before the repair budget's gate and before coalescing discards a
  batch, so neither loses a fact; only the judging of holes is subject to
  them. D's reach is bounded by the report's SACK cap (`MAX_SACK_RANGES`,
  the wire budget, a resource bound outside the law; `[SACKI]` gauges how
  often it binds), not by the repair loop's 20-gap cut. Its memory is the
  folded intervals and per-path lists between the cumulative ack and the
  highest seq sent, the span `source_path_map` already holds.
  *Fix (roadmap `rec-defect-evidence-watermark`):* the fold before it
  inverted the 20-gap list into intervals, counted one seq past the last
  gap, and ingested only above a positional watermark. A slow-path seq
  still listed as a hole when the watermark passed it was never counted
  after it arrived, so on two legs the packet threshold could stay silent
  while the slow leg kept delivering
  (`docs/results/feedback-law-3.md` §1.3).
- *Conservative evidence.* Only originals' deliveries are evidence: a seq
  that has a resend record (`nack_retx_at`) when it is first folded is left
  out of D, because its delivery may be the resend's. So a delivered resend
  is never counted as evidence for another flight, and the rule can only
  declare later than full send-order evidence would. The watermark gave
  this implicitly, since every resent seq had been listed below it; the
  fold now states it.
- *No resend-only gate.* The per-sequence cooldown (`max(pooled SRTT,
  10 ms)` since the last resend) does not gate this law: the time threshold
  on the live flight already holds a re-fire for 9/8 of its own path's
  SRTT, and an original has no cooldown. Kept under the law, the cooldown
  is a pooled clock that only resends obey. On two legs of 5 and 25 ms
  one-way it held a resend on the fast leg for 62–130 ms, past that leg's
  own time threshold; without it the same resends are re-detected in
  14–24 ms (sim, `tests/sim_resend_rules.rs`; ledger C05). The N = 1 arms keep the cooldown for now: that is the same
  deviation from the owner's rule, recorded under the C04 path-count debt
  (Section 11.3), and the per-path law itself still runs only at N ≥ 2.

**Snapshot order.** Both thresholds judge holes named by a gap report. A
gap report is a snapshot of the receiver's received set. The sentence is:
judge reported holes only from the receiver's newest snapshot.

```text
   judge(R)  ⇔  V_snap(R) ≥ V_snap* ,     V_snap(R) = (next_expected(R), received_above(R)) ,  ordered lexicographically
                                V_snap* = max V_snap over every gap batch dequeued in this sender run
   coalescing keeps the batch of highest V_snap (ties: the later one), not the last to arrive
   a batch that carries no snapshot (the sender's own tail sweep) is always judged
```

`snapver_judges`, `snapver_coalesce_keeps`, `SnapOrder` (`net/snapver.rs`),
reached from `serve_gaps` through its dequeue seam `take_gap_batch` and the
`judged_gaps` slice it iterates.

The sentence and the expression agree in shape: "no newer snapshot seen" is
a max-filter on a monotone version.
- State: O(1), one pair per sender run.
- Units: both components count sequence numbers.
- It rejects only reports strictly older than one already seen.

There is no constant.

The symbols:

| symbol | meaning | provenance |
|---|---|---|
| `next_expected` | the count of the delivered prefix | v9 wire field of `WindowAck` |
| `received_above` | the exact number of received sequence numbers at or above `next_expected` | v9 wire field of `WindowAck` (`ReceivedAbove`, Section 6.3) |
| lexicographic order | — | `AboveReport`'s, which the store gate folds over the same out-of-order acks (Section 6.3) |
| `V_snap*` | the newest version seen | the gap channel's own fold over every dequeued batch: judged ones, those coalescing discards, and those a spent repair budget drops. It is not Section 6.3's `(F, A)`, which folds the SACK channel; `V_snap*` is the fold §53 measured. It lives in `SenderState` beside the encoder, so it lasts one sender run (`run_window_sender`), the lifetime of the sequence space it counts. |
| `≥` (ties judged) | — | required: the receiver's timer re-advertisement re-sends an unchanged snapshot, and an equal pair is the same received set. Rejecting ties would suppress the only re-presentation of a hole with no later arrivals. |
| tail-sweep bypass | — | the tail sweep inverts no snapshot and carries none; filtering it would remove the backstop for a hole with no successors |

**Why the version is monotone (safety).**
- The receiver writes `next_expected` only through `max`, so a shed or a
  force-deliver only moves it forward, and a forward move wins the
  comparison.
- At a fixed `next_expected` the received set above it only grows (the
  receiver prunes only below its frontier), so `received_above` only grows.
- `received_above` saturates at 2³² − 1. The receiver records at most 2²⁴
  sequence numbers above its bitmap base, so it never saturates.
- Hence a report of lower version names a subset of the newest report's
  received set. Each of its gaps is still a gap or has since been filled,
  and it carries no hole the newest report lacks.
- Its delivered facts stay true, so the packet-threshold evidence is still
  ingested from it.

**Liveness.**
- Coalescing never drops the newest batch. The newest snapshot is
  therefore judged, unless its batch never reaches the judgement: either
  a spent repair budget drops it (as on main), or the gap channel was full
  (`try_send`, depth 16).
- A hole the newest snapshot names is therefore judged by the next
  advertisement at the latest: a later data-arm report, or the receiver's
  refresh, whose equal version the `≥` admits. The tail sweep serves the
  cumulative blocker whatever the filter does.
- A rejected report costs at most one re-advertisement interval.

**Why it is needed.** The receiver sends a gap report on the leg the
triggering data arrived on. When the return legs differ in delay, a report
from the slow leg reaches the sender after fresher reports from the fast
leg. Without the filter, that stale report re-lists holes the fresher ones
have already shown filled. The packet threshold then counts the later
same-path deliveries those fresher reports supplied, and fires on a
sequence number the sender has already been told was delivered. The time
threshold fires on such holes too. Derivation: `docs/derivations/dup-diag.md`.

**Evidence (§53).** The filter ran as a default-off env arm on the plain
reliable window, built into §53's pinned trees (`base53` `5b605bb0`,
`cand53` `b21421e6`; §53 amendments 1–2). Cell c8: a 100 Mbit/5 ms leg and a 20 Mbit/20 ms
leg, 600 MB, n = 6 per arm.
- 98.4–99.7 % of the gap reports carried on the slow leg are stale
  (`[SNAPV]` `stale/rep`), on main and under lever B (the 64-gap sender
  horizon of `cand52`, not on main) alike.
- **Under lever B:**
  - 5 950 fires per run are judged from stale reports (3 469 packet
    threshold, 2 481 time threshold). The filter cuts net fires from
    18 396 to 15 094.
  - Receiver duplicates fall from 4 004 to 1 291, and retransmits/GB from
    30 661 to 25 157. Main reads 1 546 and 25 298.
  - The tail stays inside lever B's row range (0.36 → 0.41 s).
- **On main:** the 20-gap horizon lists mostly old holes. ≈ 1 160 fires
  per run are still judged from stale reports, and the filter cuts net
  fires from 15 179 to 14 963. The duplicates move by less than main's row
  spread.
- **At c1d** (5 GB), 7–16 % of reports are stale. The filter does not remove
  lever B's +13 % duplicate cost there.
- `[SNAPV]` (RWM_DIAG, per return leg: `rep`, `stale`, and the fires judged
  from stale reports `pt_st`/`tt_st`) is the law's standing gauge. Under the
  law `pt_st` and `tt_st` are 0 by construction, and `stale/rep` is the
  measured reorder rate.

**Domain.**
- **Where it is inert.** With one return leg, or any return path that
  delivers reports in generation order, `V_snap(R) ≥ V_snap*` always holds. That is
  a property of the transport, not a path-count branch.
- **No dial or gate.** The law reads no dial (δ, ρ, the protocol hint) and
  no gate, and selects no code path. It runs wherever the gap path runs.
- **Untested domain.** At ρ < 1 (EVICT) the same filter applies but §53 has
  no row; that domain is untested.
- **Shared premises.**
  - The receiver-side monotonicity of the pair is read from the code, not
    pinned by a receiver test.
  - "One sender run equals one sequence space" is the premise the
    cumulative ack's `fetch_max` and the store gate's `(F, A)` already
    rest on. The dialing side ends the run when every path's connection is
    lost.
  - The law adds no failure mode those do not share.
- **What it does not touch.** It narrows which reported holes are judged;
  the store still serves every hole the newest report names.

Unresolved holes are re-probed on a refresh cadence and a tail sweep:

```text
   refresh  =  (2·SRTT).clamp(25 ms, 100 ms)          (100 ms before the first RTT sample)
```

`hole_nack_refresh`, `tail_sweep_timeout_us` (`net/recovery_laws.rs`); a
per-sequence retransmit cooldown has a 10 ms floor. The pooled SRTT these
clocks and the cooldown read, and the repair margin's loss rate, are taken
over the live paths (`recovery_clock_paths`), not the cwnd-saturation-filtered
`active_paths()`, which is empty when every path is cwnd-full and dropped the
clocks to their floors exactly at saturation. The bind fractions below were
read on that saturation-filtered set and are not re-measured. Measured, this clamp binds
92.4–99.7 % of the time at every cell (the 25 ms floor at c1, the 100 ms
ceiling elsewhere): its `2·SRTT` term is inert and the law is, in practice, a
constant. Its false-alarm rate exceeds RACK's own spurious budget (1/16) by
1.7–12.0× at all five cells. Every successor written for it was refuted or
measured inert (Section 10), so it remains, recorded as unprovenanced
(Section 11.2).

### 7.2 One sequential test

**Hypotheses.** A hole is detected. Either the original is in flight
(reordering, H₀, prior π₀, lateness distribution F_late) or it is lost (H₁,
prior π₁ = 1 − π₀). The only observable is a non-event: no arrival yet at
lateness ℓ, which has probability S(ℓ) = 1 − F_late(ℓ) under H₀ and 1 under H₁.
The likelihood ratio is

```text
   Λ(ℓ)  =  1 / S(ℓ)
```

Λ starts at 1 and never decreases, so Wald's lower boundary is never
reached; the test accepts H₀ only by the arrival itself. The miss probability
β is 0 and the single boundary A = 1/α gives

```text
   declare loss   ⇔   S(ℓ) ≤ α   ⇔   ℓ ≥ F_late⁻¹(1 − α)
```

**Every recovery clock written for this machine has this form**, on a
different measurand:

| clock | measurand | form |
|---|---|---|
| Cantelli margin | ack inter-arrival | `W(α) = SRTT + √((1−α)/α)·σ` |
| quantile-native | ack inter-arrival, order statistic | `Y_(N−K+1)` |
| hold-down | hole outstanding time at the sender | `T_hd(q) = W_q(1 − q)` |
| lateness | hole lateness at the receiver | `F_late⁻¹(1 − α)` |

They are one one-sided sequential test pointed at four streams, with the
false-alarm budget α in each. Moving the threshold of a test on the wrong
measurand moves nothing: 98.99 % of 107 597 classified fires were driven by
gap data, 0.59 % by timers. The optimal-detection literature [Wald1948,
Lorden1971, Moustakides1986] returns the incumbent's form, ℓ ≥ F_late⁻¹(1 − α),
and says nothing about its constants; CUSUM has nothing to accumulate because
H₁ emits no observation.

**The measured prior.** Attributing each closed hole to the arrival that
closed it:

| cell | π₀ (true self-heal) | 95 % CI | closed by |
|---|---|---|---|
| c1 (single) | 0.0077 | [0.0042, 0.0142] | the sender's own retransmit, 99.2 % |
| sc2 (single) | 0.0054 | [0.0037, 0.0078] | the sender's own retransmit, 99.5 % |
| c7 (dual) | 0.9606 | [0.9599, 0.9614] | the other leg catching up |
| c8 (dual) | 0.9233 | [0.9190, 0.9273] | the other leg catching up |

At a single path there is almost nothing to wait for. At two paths almost
every detected hole is manufactured by placement skew. The true-heal
lateness distribution at the duals has p50 12.8 ms (c7) and 8.2 ms (c8). π₀
is an upper bound: the classifier that splits heal from retransmit-closed
uses an `SRTT/2` window, which attributes near-simultaneous closures to the
original.

**The lateness coordinate.** For a missing sequence s, let s⁻ and s⁺ be the
nearest arrived sequences below and above it. Under per-path FIFO the would-be
arrival instant of s is bracketed, `Â(s) ∈ [arr(s⁻), arr(s⁺)]`, and its
lateness at time t is `ℓ = t − Â(s)`. Detection age is the special case
`Â = arr(s⁺)`, the latest admissible origin, so a distribution measured in
age over-states the chance of self-healing by any T_l: the bias favours
waiting, and every conclusion below is conservative under a sharper
coordinate. Measured in age, the per-path time threshold is already met on
98 % of holes the first time the receiver mentions them at c1 (age p50 26.6 ms
on a 2 ms path), 17 % at sc2, 7 % at c8 and 2 % at c7: at a loaded fast path
the age threshold has nothing left to suppress.

### 7.3 The value of waiting

Per detected hole, stopping the decision at lateness T_l, in repair symbols:

```text
   R(T_l; δ, ρ, r)  =  π₀·S(T_l)·w                           wasted copy
                  +  π₁·P_arq(ρ, r)·δ·(T_l + d)/d          priced delay of a genuine loss
                  +  π₁·P_arq(ρ, r)·Φ(T_l)                 frontier stall

   Φ(T_l)  =  g·κ·(T_l + d − H_s)⁺ / T_pay
   H_s     =  (S_cap − BDP)/g  =  (m − 1)·RTprop_w
```

d is the ARQ resolution delay, g the goodput, κ ∈ (0, 1] the non-overlapped
fraction of stall time, T_pay the payload size.

**The frontier term, from the store cap.** On the ρ = 1 contract a genuine
loss freezes the cumulative ack for T_l + d. If the flow-control count were
released only by the cumulative frontier, the store would absorb
`S_cap − BDP` symbols of frozen frontier, i.e. H_s seconds, before the sender
must stall. For a store multiplier m (cap = m·BDP):

```text
   H_s  =  (m − 1) · RTprop_w          RTprop_w = rate-weighted RTprop of the summed paths
```

At one path the engine's predecessor (Section 6.2) has m = gain = 2.0 and H_s
is one RTprop. At two or more paths the shipped δ-cap makes m = 1 + q(δ), so
H_s = q(δ)·RTprop_w: 0.8 ms at c7 at the Bulk point, not 8 ms. Under the one law
of Section 6.1 that holds at one path too: H_s = q(δ)·RTprop ≤ 0.2 ms at c1 and
0.8 ms at sc2, below d at both, so (iii) below puts both single-path cells at
the corner T_l* = 0 by the headroom alone — at an honest anchor. At c1's ×7–9
over-read (Section 6.1) the realized H_s is ((1 + q)·k − 1)·RTprop ≈ 13–19 ms,
and the corner then rests on the prior, as it does today. With the three-term cap armed, H_s becomes the contract
stall of Section 6.4 and is continuous in δ and ρ.

Two qualifications apply to the shipped stack. First, SACK-clocked release
(Section 6.3, on by default) uncounts SACKed symbols, so symbols arriving
above a frozen hole do not fill the counted store and the derivation above is
an upper bound on how quickly the store stalls, not an identity; payload,
unlike the count, is still released only by the frontier. Second, H_s is
observable directly as the delay from a frontier freeze to the onset of the
receiver's arrival stall (`[WIDLE]`), which read 4.6–5.1 ms at c7
(Section 9.8). The observed H_s, not the derived one, is what the request law
of Section 7.6 reads.

**The frontier term, checked offline.** Fitting the aggregate form
`L = 1 − g/g_CTL = x/(1 + x)`, `x = κλ₁·(T_l − (H_s − d))⁺` to 283 per-rep
(realised wait, goodput) points from the hold-down batteries recovers
`H_s − d = +8 ms` at c7 with R² = 0.992, independent of the gain reading it
agrees with to 11 %. With λ₁ computed from the record rather than fitted, κ
is 0.0048–0.067 at the four audited cells: admissible (κ ≤ 1), and far below
the conservative κ = 1 the placement frontier term declares.

**The theorem (a bound, not a law).** Let T_l* = argmin R. Then

```text
   (i)   T_l*  ∈  [ 0 ,  min( (H_s − d)⁺ ,  F_late⁻¹(q_d) ) ]
   (ii)  value(T_l*) − value(0)  ≤  R_frac · π₀ · F_late( (H_s − d)⁺ )
   (iii) T_l* = 0   ⇔   H_s ≤ d   or   q_d → 0
```

where R_frac is the machine's repair-traffic share of the transfer and q_d
the route-(d) limit of the loss function below. Above the knee T_l = H_s − d the
cost density jumps up while the benefit density is non-increasing, so an
interior optimum lies at or below the knee. Waiting can pay only inside the
headroom the store already carries, and what it can win there is capped by
the repair traffic, times the share of holes that self-heal, times the
lateness mass inside the headroom.

The value bounds below were evaluated with m = 2 at every cell. Under the
shipped δ-cap the dual cells' headroom is smaller, so their domains and
bounds are upper bounds, and the receiver-law battery observed H_s = 4.6–5.1 ms
at c7 (Section 9.8).

| cell | H_s (m = 2) | d | (H_s − d)⁺ | R_frac | π₀ | value bound |
|---|---|---|---|---|---|---|
| c1 | 2 ms | 1.05 ms | 0.95 ms | 0.33 % | 0.0077 | ≤ 0.0026 % |
| sc2 | 8 ms | 4.37 ms | 3.63 ms | 4.08 % | 0.0054 | ≤ 0.022 % |
| c7 | 8 ms | 0.78 ms | 7.22 ms | 3.21 % | 0.9606 | < 1.54 % |
| c8 | 8–60 ms | 3.30 ms | 4.7–56.7 ms | 4.08 % | 0.9233 | < 1.88–3.39 % |

At the single-path cells the corner T_l* = 0 holds at every named δ, decided by
the prior. At the dual cells an interior optimum exists at Auto and Bulk
and the corner holds at Realtime. Every waiting time any battery realised
(minimum 25.6 ms, at c7) lay outside the domain where waiting can pay (7.22
ms at c7).

The corner at the named points follows from comparing the self-heal
quantile density near the origin with `R = w·π₀·d/(π₁·δ)`:

| cell | R at δ = 1 (ms) | Realtime (δ = 50) | Auto (δ = 0.5) | Bulk (δ = 0.005) |
|---|---|---|---|---|
| c1 | 0.0082 | corner | corner | corner |
| sc2 | 0.024 | corner | corner | corner |
| c7 | 19.2 | corner | interior | interior |
| c8 | 40.2 | corner | interior | interior |

The two regimes separate by the prior, not by any timing: at single paths
the corner holds at every named δ; at the duals it holds only at Realtime.

**Dial dependence.** δ enters as a multiplier of the delay cost and through
H_s when the three-term cap is armed; ρ enters only through
`P_arq(ρ, r) = 1 − (1 − ρ)/(ε̂·(1 − P_fec(r)))`, which multiplies both cost
legs; lowering ρ moves the optimum toward waiting. The only indicator,
`1{T_l + d > H_s}`, is on the decision variable T_l.

### 7.4 The clock family

Four sender-side clocks were derived and measured. They are one test on four
measurands (Section 7.2), and each failed for a reason worth keeping. The
Cantelli and quantile-native arms are removed from the engine; the hold-down
arm was removed after its verdict (`RWM_HOLDDOWN_Q`, tag
`archive/RWM_HOLDDOWN_Q`; Section 10); the quantile-native order statistic
survives as `qnative_window_n` in `net/recovery_clock.rs`.

**Cantelli margin.** Let X be the ack-arrival time; a false alarm is X > W, so
the clock is a quantile `W(α) = F_X⁻¹(1 − α)`. Cantelli's one-sided bound
gives a distribution-free upper estimate:

```text
   W(α)  =  SRTT + k(α)·σ ,       k(α) = √((1 − α)/α)
```

Pricing α from the contract's tail-loss target (10⁻⁵ at Auto) gives k = 316
(W = 3.24 s) at Auto and 3 162 (31.7 s) at Realtime against a 100 ms shipped
ceiling, and an empirical 1 − 10⁻⁵ quantile needs about 10⁵ samples that a
min-deque RTT store does not hold. The deeper error is one of units: the tail
target is the probability a symbol is never delivered, α the probability a
retransmit is wasted; they are different failures with different costs.

**Dispersion.** Any `SRTT + k·σ̂` form needs a σ̂ that is stable across rates.
The shipped variance EWMA and a fixed-sample-lag successive difference read
σ at c8 as 0.191 / 3.140 / 54.8 ms across three reps (287×), reproduced on
loopback: the estimator, not the path. A lag of one sample is a lag of
1/rate seconds, so the statistic measures a different time scale at every
rate. The rate-invariant form fixes the lag in time:

```text
   σ̂_Δ(τ)  =  median{ |rtt(tᵢ) − rtt(t_{j(i)})| } ,   j(i) = latest j with tᵢ − tⱼ ≥ τ ,
              kept only if tᵢ − t_{j(i)} ≤ 2τ ,        τ = RTprop
```

[vonNeumann1941, Allan1966]. It confirmed rate invariance on the wire and
still missed its pre-registered stability bar.

**Quantile-native.** Delete σ and read the order statistic directly:

```text
   W_q(α)  =  X_(N−K+1) ,      N(α) = max(⌈K/α⌉, 2K) ,   K = 10
```

the K-th largest of the N most recent samples. The arms separated, but the
commanded false-alarm rate did not track α at five of five cells: the
measurand was wrong, because 98.99 % of fires answer receiver gap reports and
only 0.59 % are timer-driven.

**Hold-down.** Set the other clock: on a reported hole, emit a repair only
after the hole has been outstanding for `T_hd(q) = W_q(1 − q)` on the
hole-resolution stream. The level comes from the cost per reported hole,

```text
   C(T_l)  =  w·π₀·(1 − F_late(T_l))  +  δ·(1 − π₀)·P_arq·T_l/d
   ⇒   s(q*)  =  w·π₀·d / ( δ·(1 − π₀)·P_arq ) ,     s(q) = dF⁻¹/dq ,   w = 1 + h/T_pay = 1.011
```

a density condition in which the fire rate divides out and every input is
measured or declared. Measured, the lever engaged fully (97.3–99.6 % of fires
suppressed) and the realised false-alarm rate moved at most 1.66×. The
sender's estimand is censored: it observes `min(original, repair)`, and a copy
is usually already in flight. A lift of the receiver's report-cadence floor
entered the sub-floor region at three of three cells and found nothing there.
Section 7.6 moves the decision to the receiver, where the censoring vanishes.

**Scoring.** Every arm of every recovery battery is scored on one number,
Copa's own utility difference at the contract's δ,

```text
   ΔU  =  ln(g / g_CTL)  −  δ · ln(lat_p95 / lat_p95,CTL)
```

so a lever that trades throughput for latency cannot be reported as a win by
quoting one half.

**The delay statistic is open.** The merge guards score the same difference on
the row **mean** of the in-order delay, not on `lat_p95` (Section 9.1, "Scoring
a change on the goodput/delay trade"). The two disagree on at least one stored
verdict (a drain after a long outage loses under a mean-type score and wins
under the p95 score), and the owner has not chosen between them
(`docs/owner/pending-decisions.md` item 11). Until then the guards keep the
mean, as scored today, and this formula stands as the recovery batteries'
form.

### 7.5 The loss function over the triangle

The same decision written on the sender's clock, one loss per source symbol
and per repair decision:

```text
   L(α; δ, ρ, r, λ_ov)  =  ν·α·(1 + h/T_pay)                              wasted repair
                     +  δ·owed(ρ, r)·k(α)·σ / d                        delayed genuine repair
                     +  λ_ov·owed(ρ, r)·max(0, k(α)·σ − D(δ)) / D(δ)   overrun of the δ allowance

   k(α)       =  √((1 − α)/α)
   owed(ρ, r) =  max( 0 ,  ε̂·(1 − P_fec(r)) − (1 − ρ) )
```

ν is the fire rate per delivered symbol, h = 14 B the repair header. Route
(d) is λ_ov → 0, route (b) is λ_ov → ∞; which one models the machine is the value
of λ_ov, which measurement has not supplied. The recovery clock the law sets is
`W(α*) = SRTT + k(α*)·σ`, which needs the rate-stable dispersion estimator
Section 7.4 did not find. None of this is implemented as a shipped clock.

### 7.6 The request law at the receiver

Every sender-side clock failed the same way: the sender cannot observe the
lateness of the original, because a copy is usually already in flight and
the observed resolution time is `min(original, repair)`. The sender-side
estimator's fixed point was zero (1 175 evaluations, zero fed samples).

The receiver holds the frontier, the lateness distribution and the rank.
The request law puts the decision there:

```text
   ℓ*   =  min{ ℓ ≥ 0 :  w·π₀·f(ℓ)  ≤  π₁·c_L } ∧ (H_s − d)⁺
   c_L  =  P_arq(ρ, r)·δ/d                                  constant in ℓ on [0, ℓ*)
   α    =  S(ℓ*)                                            derived, not declared
   request  ⇔  ℓ ≥ ℓ*
```

The first line is the stationarity condition of Section 7.3 in the
receiver's coordinate. The domain cap keeps ℓ + d ≤ H_s, so the frontier
indicator never fires inside it and ℓ* is a level set of the self-heal
density at a height the contract sets.

**Identifiability.** If the receiver is the sole authority for requests,
no copy is in flight before ℓ*, so on [0, ℓ*) the observed resolution is the
original's: the receiver's heal hazard equals π₀·f(ℓ) exactly, on exactly the
interval the decision reads. π₁ is bounded above by the observable fraction
of holes unresolved by any means, `π₁ ≤ S_tot(ℓ*)`, which biases ℓ* toward
earlier requests, the direction of the shipped machine.

**Both regimes from one expression.** π₀ → 0 (single path): the benefit
density vanishes and ℓ* = 0, request immediately, which is what the machine
does. π₀ → 1 (dual): the cost density vanishes, the inequality has no finite
solution and the cap binds, ℓ* = (H_s − d)⁺ = 7.22 ms at c7. The shipped
trigger (a 2 ms report sampler) is the α ≈ 1 corner applied at both regimes.

**The request message.** The shipped vocabulary is "sequence s is missing",
answered by a copy of s. Its generalisation is one message with a span and a
rank deficit:

```text
   REQUEST  =  (a, m, k) ,     m = clamp(⌈k_½(π̂₀)⌉, 1, A*) ,   k_½ = ln 2 / (−ln π₀) ,   k = holes − pivots
```

k_½ is the span at which the chance that all m holes self-heal, and a single
parity answer is wasted, halves: 0.14 at c1 and 0.13 at sc2 (so m = 1, the
copy exactly), 17.2 at c7 and 8.7 at c8. A request for k more independent
equations over [a, a + m) has no spurious answer, only redundant ones. At a
single path a parity answer with m > 1 would under-provide rank, because
almost every hole there is a genuine loss; the law reaches m = 1 there by
itself.

**One authority.** Three mechanisms can emit a copy for the same hole: the
gap-fire loop (the dominant source), the refresh and tail sweep, and a rank
answer. A fourth, the probabilistic taper copy, is deleted by ADR-0079
(Section 3.2): it was measured at 4–7× the true losses, not zero. Under the
request law the receiver's report is the single authority; the tail sweep,
the sender's own stall detector, survives for the end of stream and for any
stall that no report names.
The per-sequence gap producer is the one site to suppress; the SACK path is
left alone, because SACK drives slot release, never recoverability.

**Implementation.** `net/late.rs` computes the receiver-observable form,
with the price entering as one bar,

```text
   request  ⇔  ρ̂_heal(ℓ) ≤ c/(w + c) ,     c = δ/δ_auto ,   w = 1
```

(`request_bar`), which is ½ at Auto, rises toward 1 as δ rises (Realtime
waits less) and falls toward 0 as δ falls (Bulk waits the whole headroom).
ρ̂_heal counts a hole as healed only when its own source symbol closes it and
the closing batch's sender stamp is not later than the stamp of the arrival
that exposed the hole: originals are stamped in sequence order by one clock,
so a later-stamped closer is the sender's copy (`HoleOutcome::Retransmit`,
printed as `rtx_n=` in `[SUCC]` and `rtx=` in `[LATE]`) and is excluded. The
split needs no wire change and is a lower bound on copies: a copy stamped
before the exposer reads as an original.
It prints ℓ*, `knee_bind` (the fraction of decisions where (H_s − d)⁺ bound)
and `sampler_bind`, with H_s observed directly as the onset of the arrival
stall during a frontier freeze. The request arm (`RWM_RECV_REQUEST_LAW`,
off) moves the request decision to the receiver on the reliable window seat
using a v8 `RepairRequest` message; `RWM_RANK_FEEDBACK` (off) widens the
request to a span of `m = clamp(⌈ln 2/(−ln π̂₀)⌉, 1, A*)` symbols, the span
at which the cost of a false repair halves.

**Measured (the receiver-law battery, `0159290`).** Refuted: the threshold
was pinned at zero by the store-headroom cap (knee-bound), so the request
law reduced to the store-cap law; and the self-heal estimator conflated
self-healing with retransmit closures. The conflation is fixed in the engine
(the classifier above); the battery predates the fix and was not re-run.
Section 9.8 gives the numbers.

### 7.7 What remains open

The correct recovery law is open. It needs: α, which Section 7.6 derives
from the contract's own cost ratio but which is measured knee-bound; the
self-heal distribution F_late resolved inside the admissible domain at the dual
cells; a measurement of H_s on the shipped stack, because H_s is the width of the
whole domain and the store multiplier that sets it (1 + q(δ); the engine
ran gain = 2.0 at one path until ADR-0072's code phase, and still does under
`RWM_STORE_PATHS = 0`) interacts with SACK-clocked release in a way no
derivation yet covers; and a c8L audit. Until then the shipped constants
(Section 11.2) stand as undefeated, which is not the same as derived.

---

## 8. Congestion Control and Substrate

### 8.1 Why delay-based

Loss-based controllers (NewReno, Cubic) halve on every random channel loss
and collapse on exactly the links this transport targets. A delay-based
controller distinguishes congestion (rising RTT) from channel loss (stable
RTT) and leaves channel loss to FEC and ARQ. The engine's own controller is
loss-blind: `on_loss` touches cwnd only on a decode failure, never on a
FEC-recovered loss (verified in cwnd traces at a 2.5 % GE cell: cwnd grows,
never collapses).

### 8.2 Copa and the δ dial

Copa [Copa2018] maximises `U = log(throughput) − δ·log(delay)`; δ is the
marginal latency price and the equilibrium standing queue is 1/δ packets.
The model's U adds the delivery term λ·ln σ_dlv (Section 3.9); at λ = ∞ and
complete delivery it is Copa's.
The engine maps the hint to δ with no new constant, `δ(hint) = δ_auto/ζ`,
so Realtime (δ = 50) tolerates an essentially empty queue (jitter headroom
governs), Auto the classic two-packet target, and Bulk 200 packets.

**Two Copa laws exist, and the default runs the older one.** The engine's
Copa state (`scheduler/copa.rs`, `CopaState`) runs on every path. With the
wire signal off, which is the default (it needs `RWM_QUIC_CC=passthrough`,
`RWM_COPA_FEED` or `RWM_COPA_WIRE`), it uses the legacy application-echo law:
δ is the constant 0.5 and the backoff fires when
`d_q > (m_q − 1)·floor + 2·jitter`, with the queue multiplier

```text
   m_q(δ)  =  1 + q(δ)  =  1 + (b(δ) + 1)/30          backoff  ⇔  d_q > q(δ)·queue_floor + 2·max(jitter_est, win_jitter_est)
```

*The legacy law backs off once the standing queue exceeds the dial's
standing-queue share of the queue floor* (owner decision 10). q(δ) is the
store cap's CoDel setpoint (Section 6.1: cited, RFC 8289 §3.2's 5–10 % band
mapped affinely onto the declared dial b(δ)); queue_floor and the jitters are
the measured statistics below; the 1 is the floor itself. m_q reads the
contract δ (`delta_price`, so `RWM_DELTA` moves it and `RWM_COPA_DELTA`,
which moves only Copa's own δ, does not), never the hint. It is
dimensionless, reads no N and no ρ, and is continuous and non-increasing in
δ, flat outside [0.005, 50]: 1.10 at Bulk, 1 + 1/15 at Auto, 1.05 at
Realtime. It replaced a hint table (1.08 / 1.125 / 1.25) that had no
derivation, so the threshold's queue share drops at every named point
(Bulk 0.25 → 0.10, Auto 0.125 → 0.067, Realtime 0.08 → 0.05). The formula
has no clamp of its own; the threshold's existing 0.1 ms floor (below)
binds on a jitter-free path whose queue floor is under 0.1 ms/q(δ), i.e.
1 ms at Bulk and 2 ms at Realtime (1.25 ms at Realtime before). Its cwnd
feeds the placement cost and the anchors; it gates neither intake (Section 6)
nor the substrate, which runs BBR. The δ-priced law engages only with the
wire signal on.

**The legacy law's queue signal.** On a jittery path a windowed-min RTT
compared against a 10 s propagation floor reads a permanent queue even when
the queue is empty: at c2 (10 ms floor, ±3 ms jitter) the floor found 7.0 ms
while a typical window min sat at 12–13 ms, and the sender backed off on
about 60 % of updates with cwnd near its floor. The legacy law therefore
compares like with like:

```text
   queue_floor  =  P10 of the per-update window-min history (10 s)
   backoff  ⇔  d_q  >  (m_q − 1)·queue_floor  +  2·max(jitter_est, win_jitter_est)
```

jitter_est is an EWMA (gain 1/8) of consecutive-sample differences and
win_jitter_est the same statistic over per-update window minima (gain 1/4),
which sees correlated jitter the raw differences miss. A standing queue
shifts every window min within one SRTT while the quantile lags, so congestion
is still detected; the ramp's fast exit needs at least three samples; the
cwnd floor is 8 symbols; d_q is clamped at 0.1 ms. On a clean link the
quantile equals the floor, the jitter terms vanish and the original law is
recovered exactly. For Realtime the cost is fundamental: a queue smaller than
the jitter spread cannot be distinguished from jitter at windowed-min sample
counts.

The wire-clocked Copa implements:

1. **The wire clock.** d_q is measured on quinn's packet-timed RTT, below the
   datagram queue, so the sender's own reservoir dwell is excluded. The
   application echo RTT stays with the reliability machinery.
2. **The update law.** Per SRTT, direction = (cwnd/SRTT ≤ 1/(δ·d_q)), step
   v/δ with velocity doubling after three same-direction updates. The
   previous additive +2 probe is this law's up-step at δ = 0.5, v = 1.
3. **Two supports.** A coupling cap `cwnd ≤ BDP + 2/δ` (above it the delay
   signal decouples and the jitter-clamped d_q ratchets cwnd upward) and
   CC-rate source pacing.
4. **Floor freshness without ProbeRTT.** The ±v/δ dither drains the queue
   regularly, keeping the 10 s RTT floor at the base without a forced drain.

A TCP-competitive mode (Copa §2.2: AIMD on 1/δ when the queue has not been
nearly empty for 5 RTT, with the hint's δ as the base) is implemented and off
by default (`RWM_COPA_COMPETE`). It detects and adapts as specified, but at a
clean shared bottleneck δ is not the binder: the plain retention pipeline
under contention tail-drop is.

### 8.3 BtlBw-anchored recovery

Additive recovery after a backoff takes dozens of SRTTs from half the pipe.
The anchor promotes the product of the windowed-max delivery rate and the
windowed-min RTT to an operating point:

```text
   target  =  1.0 · BtlBw · RTprop
   cwnd   +=  max( 2 ,  0.25·(target − cwnd) )      when cwnd < target
   cwnd   ≥  0.85 · BtlBw · RTprop                  floor, never a cap
```

The anchor raises cwnd only, because the delivery-rate sampler has no
app-limited flag and reads low during warm-up. It engages after 8 samples.
The 0.85 floor gain was set by one L1 measurement (at 1.0 the floor
maintained a 16 ms standing queue); the 0.25 pull and 1.0 gain have no test.
The sampler rejects calls closer than 1 ms apart (93–96 % at loopback,
81–94 % on the wire), which is the mechanism of the ×4.6–7.4 anchor
over-read the plain send-interval sampler (`RWM_PLAIN_RS`, since removed, tag `archive/RWM_PLAIN_RS`) removed.

### 8.4 The substrate is a controller

QUIC datagrams bypass quinn's reliability but not its congestion window:
quinn gates every packet, datagrams included. The effective controller was
therefore min(engine CC, quinn Cubic), a loss-reactive controller under a
loss-tolerant transport, and it was the "15–17 Mbit/s link ceiling" at 2.5 %
GE loss (the same stack over BBR: 74.5 Mbit/s). The substrate controller is
now an explicit policy surface, `RWM_QUIC_CC`:

| setting | behaviour |
|---|---|
| `bbr` | quinn's BBR under the engine: the legacy default before ADR-0086 |
| `passthrough` | quinn's window reads a per-path value the engine writes, so Copa owns the rate; losses are recorded, never acted on |
| `bbr_rs` (default) | an in-tree BBR estimator; the default since ADR-0086, together with the hand-off gate |
| `cubic`, `newreno` | legacy loss-reactive arms |

**Measured tradeoff.** On the consolidated substrate, Copa-sole
(passthrough) reaches 0.89× BBR-under bulk at sc2, 0.97× at sc3, 0.73× at c7,
0.57× at c8 and 0.66× at dc1, while holding the network standing queue
×18 / ×16 / ×6–7 tighter at sc2 / sc3 / c7 (5 / 30 / 7 ms against 89 / 487 /
50 ms) and tying BBR on the realtime message tail. The earlier finding that
Copa-sole dominated at the heterogeneous dual was an artefact of the broken
substrate: fixing the walls lifted BBR's aggregation while Copa's
δ-equilibrium caps cwnd near BDP + 1/δ and leaves the freed pipe unused.
BBR is the default. Selecting the controller by hint would be a mode switch;
the endstate is one controller (δ-priced probing over a BBR-style rate model),
which inherits this bulk gap as its target.

**Adversarial edges.** At an 8-packet bottleneck buffer the ordering
inverts: BBR-under collapses to 0.12× its clean class (burst-quantised
delivery poisons the max-filter anchor) while Copa-sole holds, ×7.7–7.9 over
BBR. At a 100 Mbit policer both starve at about 8 Mbit/s; the burst-loss
recovery pipeline binds. "Bulk → BBR" is clean deep-buffer advice, not a
universal.

**Fairness.** BBR-under takes a 0.94–1.0 share against one Cubic flow at the
lossy c2 cell (Cubic is Mathis-bound there) and 0.02–0.24 on a clean
bufferbloated bottleneck.

**The substrate's window law, fixed (`bbr_rs`; status §47 diagnosis, §48
candidate, not shipped).** Status §47 found that quinn's BBR is not a
controller at c1: Startup grows without bound, and after Startup the model
BDP collapses to `min_window`. The in-tree port `bbr_rs` shares both defects.
This subsection states the fixed law. The state machine is BBR v1's, cited
from Linux `net/ipv4/tcp_bbr.c` (`bbr_set_cwnd`, `bbr_update_min_rtt`,
`bbr_update_bw`). The deviations from v1 are forced by quinn's `Controller`
trait, and each is derived below.

*The actuator.* quinn paces at 1.25·W/srtt (`pacing.rs:92`), in bursts of
10–256 MTU, and reads the controller's `pacing_rate` only for qlog. The
window W is therefore the only actuator, so every BBR gain must act through
W. Every other path to the wire passes through min(W, the store), which is
how the substrate composes with our machine.

*The clock.* Every `now` the trait passes is quinn's stamp, and none of them
is a valid receive time.
- The endpoint driver takes `now` once at the top of a poll (quinn
  `endpoint.rs:372`). It then drains the socket (`:774–799`) for about
  `RECV_TIME_BOUND` = 50 µs, a work budget rather than a bound: a vCPU
  preemption between the stamp and `recvmmsg` stretches it. A datagram that
  arrives after the stamp is processed with it.
- quinn's RTT sample is that stamp minus the send stamp, and its `min()` is
  a lifetime minimum (`paths.rs:329–333`). A single early stamp therefore
  latches below the path for the whole connection.
- The kept logs give the size. With bŵ ≥ L, §47's ProbeRtt floor of 5 808 B
  at c1s needs 0 < m̂ ≤ 82 µs on a 2 ms path: at least one stamp read early
  by 1.92–2.0 ms, and none by more than the RTT (a gap ≥ RTT saturates the
  sample to 0, and quinn then falls back to `init_cwnd`). The skew itself
  has no direct measurement. Section 8.5's 1.5–3.3 ms drain pauses do not
  measure it: a driver that is not running re-stamps fresh when it
  resumes, so they bound stall length, not skew.
- The `rtt` argument cannot repair this. quinn calls `on_ack` and
  `on_end_acks` before `rtt.update` for the same ACK (`connection/mod.rs`
  1505 vs 1522), and `RttEstimator` exposes no latest sample.

The fixed controller reads its own ack clock instead:

```text
   a_e  =  clk()   read once per ACK event (first callback of the event), cached until on_end_acks
   r_e  =  a_e − max_{k ∈ e} s_k          s_k = quinn's time_sent of a packet newly acked in event e
```

**Claim: r_e never reads below the path's RTT.**
- s_k is taken in `drive_transmit` (quinn `connection.rs:996`) before the
  packet is built and written, so s_k ≤ w_k, its wire send time.
- a_e is read while the ACK is processed. That happens after the datagram
  carrying the ACK was read from the socket, so a_e ≥ its socket arrival
  time.
- Hence r_e ≥ arrival − w_k ≥ RTprop, and the windowed minimum of such
  samples is ≥ RTprop.

The premises are a monotonic clock shared with quinn and the two orderings
above. quinn 0.11.9 / quinn-proto 0.11.14 hold them at the cited lines, and
they are re-verified on any quinn bump.
- **The error is one-sided:** r_e − r_phys = (host receive delay) +
  (build-to-wire delay) + (peer ACK delay) ≥ 0. A min filter keeps the
  least-delayed samples.
- **The over-read is the real loop:** quinn counts a packet in flight from
  `on_sent` (≈ s_k) to ACK processing (≈ a_e). r_e is therefore exactly the
  loop the window must cover, and it is not an error the window should
  remove.
- **clk() must be quinn's runtime clock,** `tokio::time::Instant::now().into_std()`
  (quinn `runtime/tokio.rs:37`), so that it shares a time base with s_k
  under paused test time. It is injectable through `BbrRsConfig` for host
  tests.
- **Every ack-side time uses a_e:** the min filter, the rate sampler's
  ack_elapsed, ack height, the ProbeRtt timers and the gain-cycle clock.
  `on_sent` keeps quinn's `now`, because that value is the snapshot key
  quinn returns as `sent`.

*The law.*

```text
   min-RTT filter (v1 bbr_update_min_rtt; the comparison is ≤ as in Linux v4.9 tcp_bbr.c and draft-cardwell-iccrg-bbr-congestion-control-00 BBRUpdateRTprop; Linux master uses < with an is_ack_delayed exception; bbr_rs on main since the gate-step2 merge uses ≤, quinn's BBR <):
      expired  =  a_e − t_m > W_m
      if r_e ≤ m̂  or  expired :   m̂ ← r_e ,  t_m ← a_e          (m̂ = none until the first event)
   ProbeRtt entry  ⇔  expired  ∧  mode ≠ ProbeRtt  ∧  ¬exiting_quiescence ;   on ProbeRtt exit  t_m ← a_e
   bandwidth (per-flight sampler, ADR-0061):  b̂ = 10-round max of Δdelivered / max(send_elapsed, ack_elapsed),
      sample admitted iff max(send_elapsed, ack_elapsed) ≥ max(m̂, 1 ms);  app-limited samples raise-only
   window targets, W_tgt(g) = max(g·b̂·m̂, W_min)   (W_tgt = W_init while b̂·m̂ = 0)
      Startup :  W ← W + a        iff  W < W_tgt(g_s)   or  delivered < W_init            (v1 bbr_set_cwnd)
      Drain   :  W = W_tgt(1)                      exit to ProbeBw  ⇔  F ≤ W_tgt(1)
      ProbeBw :  W ← min( W_tgt(g_c) + A ,  W + a )
      ProbeRtt:  W = W_tgt(g_r)  for max(T_R, one round) after F ≤ W_tgt(g_r) + MTU
      recovery (not Startup):  W_eff = min(W, w_rec),   w_rec ≥ W_tgt(1)            (bbr_rs floor, ADR-0054 addendum)
```

| symbol | value | provenance |
|---|---|---|
| a_e, r_e | ACK-event clock; event RTT sample | derived (the claim above); replaces quinn's stamp and `rtt.min()` |
| m̂, W_m | windowed min of r_e; 10 s | cited: v1 `bbr_min_rtt_win_sec = 10` |
| T_R | 200 ms | cited: v1 `bbr_probe_rtt_mode_ms` |
| b̂ | 10-round max delivery rate | cited: v1 `bbr_bw_rtts = 10`; sampler ADR-0061 (draft-cheng-iccrg-delivery-rate-estimation); app-limited admission as v1 `bbr_update_bw` |
| guard max(m̂, 1 ms) | sampler interval floor | derived: a span below one RTprop is the aggregation artefact (ADR-0061). It now reads m̂, which is ≥ RTprop, instead of the under-reading `rtt.min()`. 1 ms is the engine `rs_*` floor before the first sample |
| g_s | 2/ln 2 = 2.885 | cited: v1 `bbr_high_gain` |
| g_c | 2 | cited: v1 `bbr_cwnd_gain` |
| g_d (window) | 1 | derived: v1 drains with pacing gain 1/2.885, which quinn ignores. A window of W_tgt(1) with the exit test on the same W_tgt(1) is the only window form whose exit is reachable under a backlog (≤ (g_s − 1)·m̂ ≈ 1.9 m̂) |
| g_r | 0.75 | the port's (quinn `PROBE_RTT_BASED_ON_BDP`, `K_MODERATE_PROBE_RTT_MULTIPLIER`), kept; v1 uses 4 packets |
| W_min | 4 MTU | cited: v1 `bbr_cwnd_min_target = 4` |
| W_init | 200 × 1200 B | the port's (quinn's) initial window |
| e, A | excess acked this event; 10-round max ack height | the port's ack-aggregation term. It is computed on a_e, so it can only over-read. Only ProbeBw reads it (through A): v1 adds the aggregation cwnd only once the pipe is full (`bbr_ack_aggregation_cwnd`), and Chromium's `enable_ack_aggregation_during_startup` defaults off |
| F, a | bytes in flight; bytes acked this event | quinn |

*What changes against the port (`bbr_rs.rs` before §48).*
1. **Startup.** The port grows while `cwnd_gain < target_window` (`:632`,
   upstream `mod.rs:326`), a gain compared with a byte count, which is
   always true. v1's test (`bbr_set_cwnd`) is `W < target`.
2. **The min-RTT source.** The port takes the lifetime `rtt.min()`
   (`:733–738`). The fix takes m̂ on a_e.
3. **ProbeRtt entry.** The port enters on "10 s since the last ProbeRtt
   start", with `None` read as expired (`:518–524`). That fires on the first
   non-app-limited ACK and every 10 s after, and it re-reads the same
   lifetime minimum. The fix keys entry on the filter's age, as v1 does, and
   drops the port's app-limited gate: an app-limited flow with an empty
   queue refreshes t_m by itself.
4. **Drain's window.** It is W_tgt(1); the port's was W_tgt(2.885) (`:511`), which
   leaves Drain only at the next ProbeRtt, ≤ 10 s later.
5. **The sampler's guard** reads m̂.
6. **Startup's target has no `+ e`.** The port grew while
   W < W_tgt(g_s) + e, so each ACK burst raised the target by the burst and
   the never-decrease rule kept it (fix `cc-fix-startup-excess-acked`;
   gauge `qsxe`, the Startup events the old target would have grown).

Kept as is:
- Startup does not exit while app-limited (`check_if_full_bw_reached`,
  which is v1's). Under the store's brake the substrate can sit in Startup
  for a whole row, now with a bounded window.
- The sampler's pipe-restart branch is dead after the first ACK, because
  `split_off(&key)` keeps the key (`:246`). A stale `delivered_time`
  lengthens ack_elapsed, which can only lower a sample, and that is safe for
  a max filter. This is recorded and not fixed.

*Loop stability: when the window form probes.* Take a window-limited,
non-app-limited flow. Write R̄₀ for the mean loop time r_e at zero standing
queue (base RTT, jitter mean, host and ACK delays). The delivered rate is
x = min(L, W/R̄), so with W = g·b̂·m̂ + A the max filter follows the map

```text
   b̂′  =  min( L ,  (g·m̂·b̂ + A) / R̄₀ )
   ⇒  b̂ → L                       iff   g·m̂ + A/L  ≥  R̄₀          (per-round growth factor g·m̂/R̄₀)
      b̂ → A / (R̄₀ − g·m̂)         otherwise (contraction)
```

- **One line gives §47's collapse:** g·m̂ = 2 × 0.08 ms ≪ R̄₀ ≈ 2 ms.
- **The under-read tolerance:** m̂ ≥ (R̄₀ − A/L)/g.
- **The window alone is enough to probe.** In ProbeBw, g_c = 2 gives a
  per-round discovery factor of 2·m̂/R̄₀ > 1 whenever the loop excess over
  RTprop is below one RTprop plus A/L, so pacing gains are not needed. A
  window gain cycled at 1.25/0.75/1 instead cruises at g = 1, where the
  margin is m̂/R̄₀ < 1 under any jitter. That is the measured
  "bŵ decays to the achieved rate at 1×BDP̂" fixed point (ADR-0068
  addendum 2). ProbeBw therefore keeps v1's window, and the pacing-gain
  cycle stays as the port's (inert) phase clock.
- **ProbeRtt (g = 0.75) contracts by design.** It lasts T_R/R̄₀ rounds
  (≈ 100 at c1s, so the 10-round filter decays to ≈ 0.75·L·m̂/R̄₀), then
  recovers at ×2·m̂/R̄₀ per round.
- **Margins at g_c = 2.** Measured m̂ against netem means:
  - c1 ≈ 2·2.0/(2.0 + host delay) ≈ 1.6–2 (host delay unmeasured; bind gauge below);
  - c2 ≈ 2·m̂/R̄₀ with m̂ between 7.0 ms (the legacy floor of Section 8.2)
    and 10–12 ms (the wire-clocked 10 s floor `rtp_us` on §43b's low-queue
    rows), against R̄₀ ≈ 12–13 ms typical: 1.1–1.8;
  - c3 leg ≈ 2·(30–40)/(40–45) ≈ 1.3–2.

  c2 is the thin one, and the battery's bind gauge settles its value.

*The nested loop (open question 12).* The store and the substrate compose
as a min, and the authority gauge is quinn's backlog B_q (Section 6.1, status
§34 R4).
- **Who holds authority.** Write F_s for the in-flight bytes the store would
  put on the wire (store occupancy minus symbols past their QUIC ACK that
  still await SACK, minus B_q). The substrate takes authority iff
  F_s > W_tgt(g_c) + A ≈ 2·BDP̂ + A. So with a store law that settles below
  about two BDPs of wire in-flight (§43b's oracle at c2: about 190 symbols,
  about 150 KB on the wire against a substrate window of about 180–190 KB),
  the store keeps authority and the substrate is a safety net. (With m̂ at
  c2's measured wire floor of 10–12 ms the window is ≈ 250–300 KB, which
  widens the gap.)
- **Where the store is pinned** (the shipped law at c2, `n` = 2 048,
  §43b), the substrate takes the wire. The network queue is then
  ≤ W − L·R̄₀, about 4–12 ms at c2 across the m̂ range, against `wrtt` p50
  95–137 ms on §43b's MAIN rows. The rest of the store's dwell moves into B_q, so the app-echo delay
  A_x (≈ n/x) does not fall; the wire RTT does.
- **At c1** the window, ≈ 2 × 103 MB/s × 2 ms ≈ 410 KB, sits above the wire
  in-flight the sender reaches, so neither median moves. Only the collapse
  tail goes.

*No mode switch.* NO-MODE-SWITCH governs our machine's laws: no threshold
on δ or ρ and no hint branch. The substrate is outside them, like a
kernel's TCP: it reads no δ, ρ or hint, runs the same law at every dial
position, and composes with the store as a min. Its phases are BBR v1's
own, keyed on its own measurements, never on the dial.
- **A default flip is dial-independent.** It changes the substrate at every
  dial position at once. Selecting the substrate by hint, ADR-0054's old
  "endstate policy", would be a mode switch, and nothing here does it.
- **Two behaviour steps are in time, not in the dial:** the authority
  handover at F_s = W_tgt(g_c) + A, and the ProbeRtt dip (g = 0.75 for 200 ms
  per ≤ 10 s).
- **The cost of those steps:** any of our laws that reads the substrate's
  window or its RTT reads them too. That is one more reason the substrate
  window is not a store-law input, as §34 (b1) already found.

*Anchor hygiene (ADR-0061) for m̂.*
1. **Measured seed:** m̂ is none until the first event, and no static
   default survives.
2. **Clock-gap discard: not needed.** A process stall can only lengthen r_e
   or ack_elapsed. The min filter and the max-of-rate filter both ignore a
   lengthened sample, so a stall cannot move either estimate the wrong way.
   Under quinn's stamp a stall in the wrong place does move it, and that is
   the defect the ack clock removes.
3. **Expiring floor:** W_m = 10 s, and ProbeRtt forces a refresh.

*Bind gauges.* The `[DIAG]` path block reads the controller through
`Connection::congestion_state()` → `into_any` → `BbrRs`, and for `bbr_rs`
it adds:
- `qm=` the mode (S, D, B, R) and its occupancy;
- `qrt_us=` m̂, the claim's in-vivo check against the netem base;
- `qsr_us=` an EWMA of r_e (gain 1/8);
- `qbw=` b̂.

The loop margin 2·m̂/qsr is the stability term above. Other controllers
print `-`. The §47 witness (share of lines with `qcwnd` below the true BDP)
is read on every arm.

*Tests (red-first, status §48 step 0).*
- **Unit:** `bbr_rs::tests::startup_window_is_bounded_by_the_model_target`,
  `drain_exits_under_a_backlog`,
  `probe_rtt_fires_only_on_an_expired_min_filter`.
- **In-process quinn-proto pair** on a synthetic clock
  (`transport/cc_sim.rs`; both controllers through the real
  `RttEstimator`):
  - `bbr_rs_holds_the_pipe_after_a_loss_burst_under_stale_stamps` (1 Gbit/s);
  - `bbr_rs_min_rtt_never_reads_below_the_path`;
  - `bbr_rs_min_rtt_follows_a_path_rtt_rise`;
  - the upstream pins `quinn_bbr_window_collapses_under_stale_stamps` and
    `quinn_bbr_min_rtt_under_reads_under_stale_stamps`.

### 8.5 The substrate's other control loops

A transport composed over another transport must enumerate the substrate's
autonomous loops (CC, PMTU discovery, pacing, idle timers) and pin every one
whose failure silently violates an overlay assumption. The measured case:
every wire symbol is a ~1279-byte datagram, sendable only after PMTU
discovery raises quinn's MTU above its 1200-byte floor. A GE loss burst of
all-large packets is indistinguishable, to quinn's black-hole heuristic,
from an MTU black hole; quinn reset the MTU to 1200 and paused discovery for
60 s, during which every symbol send failed sender-side as `TooLarge` while
small control datagrams kept the connection looking healthy. Declaring the
requirement, `min_mtu = initial_mtu = 1350`, fixes it (a deterministic
repro went from 63.5 s to 5.8 s; `tests/mtu_blackhole_wedge.rs`).

**The kernel receive buffer.** quinn binds its UDP socket without setting
`SO_RCVBUF`, so every endpoint got the host's `net.core.rmem_default`
(212 992 B on stock Linux): about 1.5 ms of arrivals at 1 Gbit/s line rate.
The endpoint driver drains the socket with about 10× headroom on average,
so the queue is normally one or two GRO skbs deep. A drain pause longer
than the buffer's time capacity (a tokio worker busy with another task, or
a vCPU wait) overflows it. The kernel then drops whole GRO skbs, about 9
datagrams each at c1s, which the engine read as channel erasure. `plc`/truth
was about 2.9 at c1s, and the excess fed loss equals the kernel drops times
the GSO factor (slope 1.06, r = 0.994, n = 48 V4 rows). At every ≤ 100 Mbit/s
cell, where the same buffer covers about 14–17 ms, there were no kernel
drops (status.md §6, V4 finding 1). The endpoint now asks for

```text
B_req = R_line × T_pause × k_truesize / 2
      = 125 MB/s × 32 ms × 2 / 2 = 4 000 000 B
```

- `R_line` = 125 MB/s is the fastest line rate measured (the 1 Gbit/s c1
  cells). Arrival trains reach the socket at line rate whatever the mean
  goodput, so the line rate sizes the buffer, not the goodput.
- `T_pause` = 32 ms is the drain-pause tolerance. It is **bounded, not
  derived**. Pauses longer than the default buffer's 1.5–3.3 ms window
  occurred at c1s (17–182 skb drops per run). Pauses past about 14 ms never
  occurred at the 100 Mbit/s cells (0 drops in 224 rows). 32 ms is at least
  twice that upper bound.
- `k_truesize` = 2 because the buffer is charged by `skb->truesize`, not by
  payload. 2 is the overhead the kernel itself assumes when it stores
  `sk_rcvbuf = 2 × min(req, rmem_max)`. The `/2` is that doubling, so the
  granted truesize budget is `R_line × T_pause × k`.

The request is the same at every dial position: it is not a function of δ
or ρ. The kernel clamps it to `net.core.rmem_max`. On the benchmark VM's
kernel that limit is 4 194 304 B, so the request is granted unprivileged
(8 000 000 B). Older distributions ship 212 992 B, which would grant
425 984 B. Each endpoint socket echoes `[RCVBUF] p<i> role= req= granted=
via= clamped=` once at bind, and `clamped=1` (granted < 2·req) is the
clamp's bind gauge. As root, a clamped grant is retried with
`SO_RCVBUFFORCE` and the echo names which option applied
(`transport/rcvbuf.rs`). The receiver's `[CTLD]` line carries the socket's
kernel drop counter `rxdrop<i>=` (`SO_MEMINFO[SK_MEMINFO_DROPS]`). It counts
skbs, the same unit as the netns `RcvbufErrors`. It is an instrument only
and is not subtracted from the loss feed.

### 8.6 The substrate chain

The transport's measured history is a chain of walls, each named with a
mechanism before it was fixed or refuted:

| # | wall | mechanism | status |
|---|---|---|---|
| 1 | quinn's hidden Cubic | every send gated on quinn's window | fixed: `RWM_QUIC_CC`, BBR default |
| 2 | PMTU black-hole detector | 60 s MTU reset below the symbol size | fixed: min MTU 1350 |
| 3 | coded-only wire | every degree of freedom arriving dense at both ends, O(G²·S) | fixed: systematic-repair wire, O(k·G·S + k³); ×2.1 |
| 4 | decoder waste | known columns entering the matrix | fixed: sparse-aware elimination, ×1.2–5.0 |
| 5 | crypto | — | refuted as a wall: AES-NI cut CPU/byte 30–38 % and moved no throughput cell |
| 6 | receiver threading | — | refuted below ~150 Mbit/s per sink: one core sinks 187.7 Mbit/s |
| 7 | per-transfer flow control | a 1024-symbol pool, a Little's-law ~100–128 Mbit/s wall | fixed: path-scaled pool, then the derived cap (Section 6) |
| 8 | multipath recovery over-emission | global clocks and loss serials under striping | fixed: per-path loss detection (Section 7.1) |

What remains after the chain is structural. A saturated single reliable
path has no spare bandwidth to carry a repair that buys back a round trip,
so FEC equals ARQ on single-path bulk (Section 9.3).

### 8.7 Application back-pressure and ECN

When the store cap is reached the sender stops reading its source (the TUN
device or the application socket); the kernel buffer fills and the
application's `write()` blocks, exactly as a full TCP send buffer does. When
r* is so high that `source_rate = total_rate/(1 + r*)` falls below what an
application needs (a voice codec's minimum bitrate, say), the right response
is the application's: lower its rate, accept lower reliability, or wait. An
application may also read per-path ε, RTT, throughput and correction rate,
and adjust its (δ, ρ) contract mid-connection.

Where a path supports ECN [RFC3168], a congestion mark is a direct signal that
separates congestion from channel loss without inferring it from RTT. QUIC
validates ECN at connection start; the delay-based signal remains the
fallback, and on the wireless paths this transport targets it is the common
case.

### 8.8 The threading model

The engine is not a law; its threading carries no (δ, ρ) dependence and is
the same structure at every path count. Five rules (threading plan v2;
status §12 diagnosis addendum) govern it:

- **The owner rule.** One I/O owner per path is the only code that calls
  quinn for that path (`transport/io_owner.rs`): it binds the endpoint,
  connects or accepts, sends and reads every datagram, runs the control
  streams, and publishes RTT / MTU / stats into a per-path view the rest
  of the engine reads. The connection is born inside the owner task and
  never leaves it; one identity-checked wrapper carries every quinn call.
- **One task per concurrent loop**, ownership by direction, never a loop
  multiplexed into another task. Threading Q2 split the scheduler by
  direction: the window sender owns the TX half (`Scheduler`: placement,
  charge/release, the RTT/loss/rate estimators, Copa, the anchors, the
  liveness flags) and the `FecRateController` in one `TxCore`, used by
  plain `&mut` — no mutex, no cell; the receiver owns the RX half
  (`RxScheduler`: the RFC 3550 arrival jitter and the incoming-loss EWMA)
  as a local. The client's ack handling (`on_window_ack`) runs in the
  sender: each path's owner routes the TX-direction control datagrams
  (WindowAck, Ack, PathReport, Ping) to the sender's input channel, which
  the sender drains with `recv_many` at its loop top and in an
  always-armed `select!` arm (the wake is the channel's own; P1's
  `AckWake` Notify is retired). The cold tasks — the 2 s report tick, the
  HTTP path add / remove, the receiver's FEC feedback and dead-path revival
  nudge — reach TX state by message on a second channel. Cross-direction
  reads go through per-path published atomics (`PathStats::xdir`): the
  receiver publishes its jitter, incoming loss and last-arrival stamp
  after every update and the sender mirrors them at every loop top; the
  sender publishes SRTT, RTprop, the RTT jitter and σ and the `active`
  flag after every input batch, and the receiver's hold / deficit /
  refresh clocks read those. A reader may see a value one publication old
  — the split's declared cost.
- **Batched channels.** Producers stage serialized datagrams per path and
  hand each path's owner one batch per loop iteration (the sender: one per
  Law-0 burst; the receiver: one per `recv_many` drain and at least every
  32 processed messages, so an ack never waits behind more than one owner
  batch of processing — its WindowAcks in the control lane of the same
  channel, still computed after decode). The
  owner forwards inbound datagrams as one batch per poll, in a `Vec` the
  receiver hands back to the path's owner once drained (a per-path pool,
  threading R1). Consumers drain
  with `recv_many` — one coop-budget unit per call, never per message —
  and wake coalescing comes from the channel itself: a busy owner is not
  parked on it, so a producer's send wakes nothing.
- **One placement.** The owner is a task on the main runtime, which keeps
  its default worker count. The Q1 battery (status §13) measured it
  against a dedicated-runtime placement (`RWM_IO_RT=own`: K = max(1,
  cores − 2) `current_thread` runtimes, quinn's drivers polling on the
  owner's thread). The shared placement passed at every cell; `own` failed
  at c1d (client `[LAG]` p99 and the RTprop floor, from the cross-runtime
  hops) and was deleted with its K rule, its runtime pool and its
  `[LAG] io` / `[THR] io` lines. The owner's gain was not the connection
  mutex: what both placements shared (the sender no longer calling quinn,
  batched hops, batched acks) carried it.
- **The P2a lesson:** five loops multiplexed into one task shared one coop
  budget, and charging that budget per message starved every resource in
  the task (tokio `chan.rs:295`); the redo never multiplexes and never
  charges per message.


---

## 9. Evaluation

**Currency of the tables (status §37).** The tables below were measured at
different commits, and none was re-measured after the threading redesign
(status §9–§16), the incremental SACK marking (status §28) or the decoder
prune per drain (status §32). The competitor table (Section 9.2) is the
July baseline: `0f27f99` (2026-07-22) with the framing and ack-merge flips of
2026-08-06 and 2026-08-08. Its realtime rows were re-run once, at `f671f61`
(2026-09-08). Section 9.3 dates from 2026-07-14 to 2026-07-21, Section 9.4
from 2026-08-19 and Section 9.6 from `754139c` (2026-08-06). Section 9.7 and
Section 9.8 carry their own commits. The only later readings are within-tree
A/B batteries of the shipped default against the previous main, in one
session each (status §19, §32). They have no competitor arm. There is
therefore no same-session competitor baseline on the current binary, and
cross-session references drift (about 24 % at c1d, status §19). Read every
competitor ratio below as a July ratio.

### 9.1 Method

**Cells.** All measurements run the engine's own `perf` driver over Linux
netem on a dedicated VM. Delay, jitter and rate apply to both egresses;
Gilbert-Elliott loss to the data egress only. Dual and quad cells have
independent per-leg netem seeds (`e1fb2f6`; earlier dual measurements shared
one seed, so at a symmetric cell both legs' loss was the same realisation).
Every cell sets a rate, under which netem is FIFO: jitter is delay variation
and the cells never reorder (0 out-of-order in 10⁵ datagrams on the c2 and c3
shapes). The GE loss column is per skb (Section 2.3). Loss truth is the
harness's per-datagram egress counter (`[TRUTH]`), never netem's `dropped`,
which counts skbs and reads low by the GSO factor.

| cell | paths | per path: bandwidth / RTT (jitter) / loss | object |
|---|---|---|---|
| c1 | 1 | 1 Gbit/s / 2 ms (0) / GE 0.05 %, 50 % → ε ≈ 0.10 % | 400 MB |
| c2, sc2 | 1 | 100 Mbit/s / 10 ms (±3 ms) / GE 1.3 %, 50 % → ε ≈ 2.53 % | 100 MB |
| c3, sc3 | 1 | 20 Mbit/s / 40 ms (±5 ms) / GE 2 %, 40 % → ε ≈ 4.76 % | 25 MB |
| c3hg | 1 | c3 with ε = 5.80 % | 1.8 MB, 25 MB |
| c7 | 2 | c2 + c2 | 200 MB |
| c8 | 2 | c2 + c3 (heterogeneous) | 25 MB |
| c8L | 2 | c2 + c3 | 200 MB |
| dual-c1 | 2 | c1 + c1 | — |
| c9h | 4 | 2 × c2 + 2 × c3 | 50–150 MB |
| shal8 | 1 | 100 Mbit/s, 8-packet queue, GE 1.3 %, 50 % | — |
| pol100 | 1 | 100 Mbit/s policer, 16 KB burst, 10 ms, no loss | — |
| jit0–25 | 1 | 100 Mbit/s / 40 ms, jitter 0–25 ms / GE 1.3 %, 50 % | — |

**Discipline.** Every battery is pre-registered in its own commit before the
drivers exist: mechanism, predicted effect and cells, falsification
condition. All arms of a battery run from one binary (sha256 recorded),
interleaved round-robin per rep, on both seeds; a result is stated against
the pre-registered criteria, and a battery never flips its own default (a
flip is a separate commit). Mechanism liveness is proved before any number
is read: every gate echoes its effective value at both endpoints and every
law carries a gauge showing it executed. Every clamp reports a bind
fraction. Two batteries in this record fired their own stop rules and were
recorded unscored rather than re-cut. Recovery-plane arms are scored on one
number, Copa's utility difference at the contract's δ (Section 7.4).

**Scoring a change on the goodput/delay trade (form `offbulk-v3`, owner
2026-12-09).** A change that moves goodput and in-order delay in opposite
directions is scored on Copa's utility at the stage's δ, never on one half.
Per row, per paired group j (one netem-seed group: the CAND and BASE rows of
one seed and rep), and per stage:

```text
   u           =  ln g  −  δ·ln d                                  per row
   ΔU_j(δ_s)   =  Δln g_j  −  δ_s·Δln d_j                           per paired group j, at price δ_s
   δ*          =  median_j Δln g_j  /  median_j Δln d_j             printed, never scored
   ΔU(δ_s)     =  median_j Δln g_j  −  δ_s·median_j Δln d_j         printed beside δ*
   band(δ)     =  [ δ/k , δ·k ] ,   k = 10                          one formula at every δ
   rails       :  med g_CAND / med g_BASE  ≥  f_g = 0.95                         every scored pool, every δ
                  med d_CAND / med d_BASE  ≤  d_max(δ)                          every scored pool
   d_max(δ)    =  d_A · f_g^(1/δ_A − 1/δ) ,   d_A = 1.25 ,  δ_A = 0.5
   U*(δ_s)     =  max over a carrier's ladder points ℓ of median_j u_ℓ,j(δ_s)     per build
```

Provenance. g is the row's goodput (the perf summary's `mean_mbps`) and d its
in-order delay (the row mean of the head-of-line delay on the 250 ms `[DIAG]`
ticks, `threadp1_parse.inorder_delay`): both measured. δ is the declared dial
at the stage: the named points of Section 1.2 (Realtime 50, Auto 0.5, Bulk
0.005) or the stage's `RWM_DELTA` (M: 0.05), witnessed by the `[GATES]` echo.
k = 10 is declared (half the log spacing of the named points, which lie 100×
apart), f_g = 0.95 is the owner's Realtime line of 2026-12-04 applied at
every stage, and d_A = 1.25 is the owner's Auto delay rail; the owner accepted
all three on 2026-12-09. The sign level 0.05 is
the family's.

The delay rail follows δ (owner 2026-12-23): the owner's Auto delay rail 1.25
carried along δ at the same utility price as the 0.95 goodput rail.

```text
   ln d_max(δ)  =  ln d_A + ln(1/f_g) · (1/δ − 1/δ_A)
```

Provenance: d_A = 1.25, f_g = 0.95 and δ_A = 0.5 are the owner's (scoring rule
2026-12-09, Auto point); no other constant. Each rail bounds the utility one
axis may cost by the same ln(1/f_g); giving delay the same budget as goodput is a
declared choice, not a measurement. The derivation is in
`docs/derivations/delay-rail.md`. d_max is continuous and strictly decreasing in
δ (1.129 at Realtime 50, 1.25 at Auto 0.5, about 3.2·10⁴ at Bulk 0.005, so at
Bulk the score bounds delay by U alone); it has no clamp and no branch. The
goodput rail stays 0.95 at every δ.

Shape. ΔU is linear in the price δ_s, so it changes sign exactly once, at δ*,
and one pair of builds gives the whole price axis: Δln g ≥ 0 with Δln d ≤ 0
wins at every price (δ* does not exist: dominance), the reverse loses at
every price, and a change that buys goodput with delay (both positive) wins
below δ*, one that buys delay with goodput (both negative) above it. δ* is a
ratio of logs, dimensionless; ΔU rises with Δln g and falls with Δln d for
every δ_s > 0. δ* is never scored: per-group ratios run to infinity.

The paired test. A sign at a price is + or − only at an exact two-sided
Wilcoxon signed-rank p ≤ 0.05 over the groups' ΔU_j, in the direction of the
signed-rank sum; otherwise 0. A group whose CAND row is a DNF or crash reads
ΔU = −∞ (BASE: +∞, both: dropped); a group without a readable g or d is
dropped. The class is a total function of the signs at the band's low end,
the stage's δ and the band's high end, read in this order:

| signs | class |
|---|---|
| at least one + and one − | `TRADE at δ*`, reading `wins`, `loses` or `ties` at the stage's δ |
| + at both band ends | `DOMINATES on [δ/k, δ·k]` |
| − at both band ends | `WORSE on [δ/k, δ·k]` |
| no −, a + somewhere | `WINS-PARTIAL` |
| no +, a − somewhere | `LOSES-PARTIAL` |
| all 0 | `SAME` |

The verdict. `U@δ` is one clause of the guard's rank-minp family; it replaces
the goodput and in-order delay clauses in the scored pools A, R, M, and those
two stay as two-sided decision readouts. The identity variant keeps both
clauses two-sided and prints U beside them: a change that claims no
behaviour change must not move either axis, and U at δ = 50 cannot see a
goodput-only move (nor U at 0.05 a delay-only one). The family alone decides a failure;
the class only routes it, under the owner's "merge unless refuted":
- family p ≤ 0.05 with `U@δ` as the argmin and class `TRADE … loses|ties` or
  `LOSES-PARTIAL`: `HOLD-LADDER`. Its pre-registered exit is one session on
  the same binaries, CAND and BASE 12 + 12 at the stage's δ again and at the
  carrier's ladder points the guard did not run, then CAND at the ladder
  point δ′ with the highest median U at the stage's price against BASE at the
  stage's δ. The stage's point does not reproduce (p > 0.05):
  `PASS-AFTER-CONFIRMATION`. It reproduces and the δ′ run reads `U@δ`
  p > 0.05 with the rails kept: `TRADE` (the curve is no worse, the point is
  wrong; to the owner with δ′). Otherwise `FAIL`;
- any other class with `U@δ` as the argmin (`WORSE`, or a class that
  disagrees with the clause): `HOLD-CONFIRM`, the confirmation run as before;
- a broken rail where nothing above fires: `TRADE`, to the owner, never a
  silent pass. `TRADE` never merges without the owner's word.

The promotion floors stay outside U: CPU ≤ +12 % per GB, Realtime goodput
≥ 0.95 against the old engine, every run finishes, no collapse. CPU has no
declared price and stays a constraint. The Realtime 0.98 floor is printed
each session with its bind, `med g_S / med g_BL − 0.98`, and its implied δ,
`ln(g_S/g_BL) / ln(d_S/d_BL)` (the price at which CAND and the old engine
tie), `unread` without a BL arm. A floor that binds session after session
with an implied δ far below 50 is evidence that Realtime's named point
overstates the owner's delay price on that cell; moving the named point is
the owner's call, a Realtime-only clamp is not allowed (Section 1.2).

Scope and limits. U needs both readings, so it covers ρ = 1 on saturated
cells (A, R, M at c2). ρ < 1 rows carry no goodput and no delay, and the
paced cells P and L keep their wire-overhead clause: their U form,
−ln(wire overhead) − δ·ln d, is a proposal without a derivation. The
off-Bulk guard draws its two netem seeds in rotated groups, so its pairs are
rows of one group and seed, a weaker pairing than one seed per group. The
rails read a ratio of medians; on Realtime c2 the row goodput spreads
44–65 Mbit/s within an arm, and a stored no-change session read 1.116 there
while its paired median read +3 %, so a goodput rail at Realtime can break
on noise alone (a `TRADE` to the owner, never a silent fail). The rail's
A/A false-trade rate is owed with the U clause's calibration. The
delay statistic is the row mean; Section 7.4 writes `lat_p95`, and the choice
is the owner's (pending item 11).

**Instruments.** Every gauge is off by default and changes no behaviour.
The ones the results below read: `[DIAG]` (per-path anchors, loss, σ; `cod=`
counts coded repair symbols actually sent, while source copies (gap
retransmits, request copies, taper copies) are counted apart as `retx=` and
`total_copy_symbols`, and the taper copies alone as `mpr[.. taper=]`, which
reads 0 since ADR-0079 (the field keeps printing); batteries before this split read copies inside `cod=`), `[SF]` (store-cap refresh and saturation fractions),
`[DCAP]` (the δ-cap's dial point, request and pin fraction), `[RACK]` (the
shipped clamp's false alarms against RFC 8985's 1/16 budget), `[QCLK]` (the
realised recovery clock as a distribution), `[SUCC]` and `[HOLD]` (hole outcomes and closure classes), `[FCAUSE]`
(what triggered each repair), `[RFA]` (realised false-repair fraction from
receiver ground truth), `[LAT]` (delivered-latency decomposition), `[ETA]`
(the scheduler's arrival predictions against realised arrivals), `[LATE]`
(the receiver request law's hypothetical threshold and bind gauges) and
`[WIDLE]` (the arrival-stall onset that measures H_s). The rival clocks'
bind-fraction readouts left `[RACK]` and `[QCLK]` with their arms (Section 10).

**The default stack.** Unified span machine with shedding and the taper
budget; δ from the hint; plain window (no generation coding); quinn BBR
under the engine; path-scaled pooled store with SACK-clocked release and
the δ-cap; per-path loss detection; the anchor-hygiene pair; merged acks;
compact framing; the batched BOCD update (Section 2.6); pacer-quantum
emission batching at every path count (burst bound b = `RWM_EMIT_BURST` = 64,
Law 0, A.5; flipped in `bf3a636` on the status §8 re-run, not in scope at
ρ < 1, Realtime packing or a coded wire); placement at T_p = 0.15. It is pinned by
`gates/tests.rs::default_env_resolves_the_shipped_stack` and byte-pinned by
`gates_echo_default_is_byte_pinned`. Every hint runs this machine
(Section 1.5); Bulk and Auto at ρ = 1 by default.

### 9.2 Against QUIC, TCP and MPTCP

Measured at `0f27f99` (the c1 row excepted; both netem seeds, same cells, same day, same VM;
competitors quinn-perf with Cubic and BBR, kernel TCP Cubic and BBR on
application-acknowledged delivery, kernel MPTCP v1). Bulk rows are updated
by the framing flip (`078b0ce`) and the ack-merge flip (`bdab7de`).

| cell × workload | raptorpath | best competitor | verdict |
|---|---|---|---|
| c2 realtime (50 msg/s, 400/1200 B) | p99 median 36–39 ms, 1000/1000 delivered | QUIC 55–342 ms; TCP 209–1407 ms, delivery down to 687/1000 | win ×1.4–8.8 vs QUIC, ×5–38 vs TCP |
| c3 realtime | p99 median 92–103 ms, 1000/1000 | QUIC 150–759 ms (worst reps 38–44 s); TCP 830–3878 ms, delivered to 525/1000 | win ×1.5–41; only delivery-complete stack |
| c1 bulk (clean 1 Gbit/s) | c1s 826.3 [802.6–836.5], c1d 751.4 [734.6–785.9] at engine `4dcc893` (scored 2026-10-29; status §32). The July reading was ~229 | quinn-BBR 915, kernel TCP ~900 (July, cross-session; no same-session competitor) | not stated: the gap to BBR is not re-measured |
| c2 bulk | 87.8–88.1 | quinn-BBR 91.9–92.4 | loss −4…−5 % |
| c3 bulk | 16.6 | quinn-BBR 18.6, TCP-BBR 17.5–19.4 | loss −8…−11 % |
| c7 bulk (symmetric dual) | 147–151 | MPTCP-BBR 149 / 169 | tie / −13 % |
| c8 bulk (heterogeneous dual) | 67–74 | MPTCP-BBR 90–93; single-path TCP-BBR 89.5–92.1 | loss −21…−27 % |
| Cubic-family stacks at c2 / c3 | as above | quinn-Cubic 24–26 / 3.2–4.8; kernel Cubic 11 / 1.4–2.2; MPTCP-Cubic 23–38 / 11–17 | win ×3–11 |

**Realtime is a class, not a multiplier.** The worst raptorpath rep across
32 realtime cells is 164 ms p99 with every message delivered; kernel TCP
runs 0.2–3.9 s medians with delivery cliffs, and QUIC, which delivers
everything, carries 38–44 s worst-rep tails at c3 (the head-of-line cascade
of a reliable ordered stream under GE bursts). The tunnel's p50 cost is
about 2.5 ms. A re-measure of the realtime cells on a current binary
(`f671f61`) reproduced 7 of 8 cell-size-seed rows inside the committed
spreads (c2 36–40 ms, c3 100–113 ms).

**Bulk.** The machine is loss-robust far above every Cubic-family stack but
is not a faster bulk pipe than BBR-class single-path stacks or kernel MPTCP
over BBR. The clean-path gap to the July competitor numbers was the engine's
per-message service wall. The shipped default has since moved from ~229 to
826.3 (c1s) and 751.4 (c1d) Mbit/s (status §32, NEW arm against a same-session
MAIN at 736.5 and 628.4). Several changes lie between the two readings (the
estimator cadence since `83462ae`, the receiver changes of status §17–§32) and
this section does not apportion the gain. The quinn-BBR 915 is a July number
from another session, so the ratio to it is not a measurement: cross-session
references drift by about 24 % (status §19). No competitor was re-run. The
opt-in reading of 446–505 Mbit/s is superseded by the shipped default. The
lossy-single gap was accounted to closure at `db40d2f`:
framing and MTU tax (~4.3 / 0.95 Mbit/s at c2 / c3) and reactive over-fire
(~2.7 / 1.7), with the wire ≥ 98 % utilised; compact framing then recovered
part of it. At the heterogeneous dual, slow-path source is negative-margin
under every placement law measured: goodput falls monotonically as the slow
path's source share rises.

**Validity window.** The bulk rows describe the binaries of the competitive
baseline, except the c1 row, which is the current default. A later binary line
did not complete the 100 Mbit/s single path sc2 (100 MB in 300 s, about
2 Mbit/s in 6/6 and 8/8 reps), and sc3 and c7 read far below these rows in
those batteries (sc3 2.4–3.5 Mbit/s, c7 control 54–87 Mbit/s against 157–168
earlier). The sc2 regression is diagnosed and fixed (`1b890e0`, 2026-09-29;
status §3.1 item 2, §3.5 item 1). The cause was the CPU-bound sender: since
`d60f3ab` the r(β) mix evaluated the window-mass anchor term once per source
symbol, about 6 ms a call. The rate is now evaluated on a cadence of
min(5 ms, SRTT/4). The sc3 and c7 readings were taken on the same binary
line. No re-measure after the fix is recorded in status. No bulk number
in this section other than the c1 row is claimed for the current binary.

### 9.3 Multipath aggregation

| result | numbers | commit |
|---|---|---|
| per-transfer flow control was the multipath binder, not CPU | AES-NI cut CPU/byte 30–38 % and moved no cell; one receiver core sinks 187.7 Mbit/s; the path-scaled pool took c7 to ×1.72–1.89 of a single path | `a7ad963` |
| SACK-clocked release with per-path loss detection | c7 1.018–1.045×Σ of same-session singles | `a52105d` |
| composed default stack | c7 0.982–0.988×Σ; dual-c1 +15 Mbit/s above its single with retransmits ×10 down | `5ebbcda` |
| heterogeneous dual | 0.72–0.76×Σ (the legacy 1024 pool 0.85–0.87×Σ) | `5ebbcda` |
| single-path FEC = ARQ | generation-coded single path 0.97–1.0× plain+BBR; FEC costs ~0.37 s receiver CPU per 25 MB | `a7ad963` |

On a saturated single reliable path there is no spare bandwidth for a repair
that buys back a round trip, so FEC and ARQ reach parity; the coding is free
in CPU, not free in throughput. Where coding helps multipath is variance:
coded arms stay unimodal where plain arms go bimodal on a lossy leg.

### 9.4 The derived laws

| law | result | commit |
|---|---|---|
| honest anchor (O(1) max filter) | value-identical statistic, goodput within 2σ at every cell and seed, CPU/byte 0.90–1.03× | `67326d8`, flip `9f6e56b` |
| ×N deletion | interior at c7/c8 for the first time; under-funds c8's span by 45.4 % and goodput moves +9.29 / +1.34 (2σ 27.07 / 14.55); bit-identical at N = 1 | `27e36e3`, flip `6a65380` |
| δ-cap | goodput parity at c7/c8/c8L on both seeds; q_p50 −16/−10 (c7), −113.5/−117 (c8), −200/−130 ms (c8L); c8 dead wall shortened in 18 of 23 pairs (p ≈ 0.011); the shipped clock's false-alarm rate falls 24 % at c8 and 50 % at c8L with no clock change | `18dbf10`, flip `e9c6b24` |
| δ-cap re-measure (n = 12, zero aborts) | q_p50 direction reproduced (Δ −115…−218 ms at c8/c8L) but inside 2σ (129–377 ms): a point estimate, not a resolved effect | `e57f365` |
| cumulative effect of one era's flips | no two-sided goodput loss at any cell or seed; c1 seed 7 +9.6 %; c8 CPU/Gbit −31 % send, −9 % receive | `f605f92` |
| δ-honest shedding, unified default | zero collapse reps in 96 tail reps; p99 at or below the streaming code everywhere; 100 % delivery at the c3 message cell (streaming 79–81 %) | Section 5.6 |

The two derived flow-control flips are parity results in goodput: the pool's
former gain was funding delay, not goodput. They do not make the machine
faster. The queue reduction is unresolved. The first measurement (`18dbf10`)
read q_p50 down by 10–200 ms, and the re-measure at n = 12 (`e57f365`)
reproduced its direction (Δ −115…−218 ms at c8/c8L) inside 2σ (129–377 ms). It
is a point estimate, not a resolved effect, so no queue figure is claimed for
the flips.

### 9.5 Wire and engine flips

| change | effect | commit |
|---|---|---|
| merged `WindowAck` (one control datagram per data message) | c1 +12.7 / +13.0 %, receiver CPU per bit −9.1 / −8.4 %, control-datagram density 1.96 → 1.00 at c1; the stream carries one symbol per ack (p50 = p90 = 1 over 857 400 acks) | `bdab7de` |
| compact data framing (`RWM_WIRE_COMPACT`) | sc2 +2.6 / +3.6 Mbit/s, sc3 +0.55 / +0.60 | `078b0ce` |
| PMTU floor 1350 | a deterministic 63.5 s wedge became 5.8 s; zero collapse runs in 68 afterwards | Section 8.5 |
| per-path loss detection | symmetric-dual retransmit share 14.9 % → 4.5 %, dual-c1 flood 8.5 % → 0.7 % of source, dual-c1 above its single | Section 7.1 |
| anchor hygiene (A* and M* anchors, clock-gap quarantine) | realtime stream p90 94 → 78 ms; generation depth knee +25–31 % at 100 ms RTT and +62–82 % at 200 ms | Section 5.3 |

### 9.6 Adversarial cells

Measured at `754139c`, before the two flow-control flips:

| cell | BBR-under (default) | Copa-sole | reading |
|---|---|---|---|
| shal8 (8-packet buffer) | 0.12× its clean class | full class, ×7.7–7.9 over BBR | burst-quantised delivery poisons BBR's max-filter anchor about 10× |
| pol100 (policer) | ~8 Mbit/s | ~8 Mbit/s | the burst-loss recovery pipeline binds, not the controller |
| jit0 → jit25 | — | 0.29–0.38× BBR, monotone in jitter | the store-dwell ceiling at 40 ms RTprop dominates, not the delay law |
| realtime under jitter | p99 92–96 ms (36–39 ms clean) | — | the tail class survives, with wire-class inflation only |

### 9.7 The recovery plane

| result | numbers | commit |
|---|---|---|
| the refresh clamp is a constant | binds 92.4 % at c1 (floor), 95.9 / 96.6 % at c7 / c8, 99.7 / 99.5 % at c8L / sc2 (ceiling); false alarms 1.7–12× RACK's 1/16 budget | `18dbf10` |
| every timing lever is inert on false alarms | hold-down suppressed 97.3–99.6 % of repair decisions and moved the realised false-alarm rate at most 1.66×; the refresh-floor lift (since removed) found nothing below the floor | `5509e37`, `a8bcce0` |
| the clamp survives on merit | zero of three stable cells won by any successor | `f2e7144` |
| the self-heal prior | π₀ = 0.0077 (c1), 0.0054 (sc2), 0.9606 (c7), 0.9233 (c8); an earlier "97.9 % of holes closed by their original" averaged the two mechanisms | `ca58e49` |
| RTT dispersion at c8 | σ = 0.191 / 3.140 / 54.8 ms across three reps (287×) on the plain-window machine; the δ agreement it was meant to test is unresolved | `f6c8cbf` |

### 9.8 The three most recent batteries

**r > 0 (`91895dd`; n = 4, one seed, truncated at the 5 h cap).**

* **Control at the corner, confirmed.** The control's `cod=` symbols (as then
  metered, source copies included) are 86–90 % retransmits at the single-path cells and 66–70 % at c8; non-NACK
  repair is 0.4–1.9 % of the wire.
* **Funding coding made the lossy single path slower.** The completion-glide
  arm at c3hg (1.8 MB) funded r at 6.5–8.2 % of the wire: completion +55 %
  (Hodges-Lehmann +3.51 s, 95 % [+2.63, +4.44]; all four reps above the
  control's maximum), goodput −36 % / −28 %. Direction only at this n.
* **Decode-resolved holes were slower than retransmit-resolved ones.** Holes
  closed by decode took 157–677 ms against 15–105 ms for retransmit-closed
  holes, 4–6×, in 16 of 16 readable single-path reps; 28–38 against 10–16 ms
  at c8. The mid-stream arm was void at 5 of 6 cell sizes because the engine
  does not echo Copa's δ.
* **What this does and does not bound (status §39).** Funded r on one
  saturated path is capped at parity with ARQ (Section 3.7). The battery
  does not test the DoF ledger of Section 4.13: that gain is not shown, and
  not refuted.

**Receiver request law (`0159290`).** Refuted with record at both duals on
every arm. The false-repair fraction rose ×5.74 at c7 (0.038 → 0.217) and
×5.76 at c8 (0.101 → 0.582) under arm A; the composed arm did not finish
12 of 12 reps at c7/c8; delivered p99 never fell below the control's minimum.
The threshold was pinned at zero: `knee_bind` = 1.0000 and ℓ* = 0 on 48 of
48 dual rows, because the observed headroom H_s (4.6–5.1 ms at c7) was below the
resolution delay d (17–23 ms). The receiver's self-heal estimate read π̂₀ =
0.93–1.00, against the audited 0.0077 at c1, because it counted the sender's
retransmit copy as a self-heal. The engine now excludes retransmit-resolved
holes from π̂₀ (Section 7.6); the battery has not been re-run on the fix.

**Placement (`5e6e3f5`; n = 4 × 2 seeds, c9h n = 3).** The delivered-latency
decomposition at the duals:

| term | c7 | c8 |
|---|---|---|
| cross-path wait (placement-manufactured) | 5.9 % | 6.5 % |
| queueing above the path floor | 0.41 | 0.33 |
| same-path wait (a loss on that path; the cells do not reorder) | 0.21 | 0.32 |
| repair | 0.32 | 0.28 |

(c1 is queue-dominated at 0.88 with no cross-path term.) Both placement arms that ran
were inert on latency as derived; the zero-temperature (argmin) arm cut c7
goodput to 0.35–0.38× of the control, and the derived-temperature arms cost
0.78–0.85× goodput at c1 with about 30 % more CPU. The dispersion of the ETA
error relative to the reference, whose 0.19 the shipped T_p = 0.15 asserts, read 0.21 (c1), 0.28 (c7), 0.53 (c8) and 0.76 (c9h): the constant is
not a stable quantile.

### 9.9 Where a win would come from

The latency budget at the duals is dominated by queueing above the path
floor, not by placement; the recovery clocks are inert on false alarms
because fires are gap-driven; proactive FEC at r > 0 slowed the lossy single
path; and the two flow-control flips held goodput at parity (their queue
effect is unresolved, Section 9.4). The remaining bulk gaps are the engine's
per-message service wall (clean path, with no same-session competitor to size
it against), the reactive plane's over-fire and framing tax (lossy singles)
and slow-path conversion at the heterogeneous dual. The sc2 regression of
Section 9.2 is fixed (`1b890e0`); no re-measure of sc3 or c7 is recorded since.
Owed instruments: the sender ETA stream needs an exit flush and a
consistent time reference; the engine must echo Copa's δ; and the diagnostic
writer needs line discipline. The receiver's self-heal classifier no longer
counts retransmit copies, and `cod=` no longer counts source copies.

### 9.10 What is verified

A mechanism described in this paper is not thereby pinned. The reading rule
is strict: a law is **verified** when an always-on test asserts its absolute
value, or an exact equivalence, and the wiring that reaches it is pinned;
ordinal tests ("more than", "decreases") do not catch routing bugs and do not
count.

| stage | status | evidence |
|---|---|---|
| r* kernel | verified | `formula_verification.rs::test_r_star_worked_examples`, `test_p_fec_exact_paper_table` (Section 4.2 table to ±0.002–0.005) |
| composed rate `controller_rate` | partial | continuity sweeps, ordinal tests, one band against the exact DP |
| rate mix r(β) | verified | `the_rate_mix_is_byte_identical_at_the_presets`, `the_rate_does_not_step_across_the_bulk_preset_or_anywhere_on_the_dial`; the visualizer's `test_continuum_one_law_across_the_dial` |
| b(δ), w_bw(δ) at the presets | verified | `delta_budget_b_is_the_dial_not_a_mode`, `scheduling_weights_are_the_dial_not_a_mode` (bit-exact) |
| unified decoder | verified | differential tests against both legacy decoders and a dense reference oracle |
| span law (A*, M*, Δ) | unverified | no isolating pure-law test; continuity at the named points is not asserted (Section 11.1) |
| pooled cap and δ-cap | verified | `formula_agreement.rs::the_delta_cap_substitutes_one_factor_and_reduces_to_candidate_d`, `published_codel_setpoint_equals_the_engine_map_and_spans_the_derived_band`, law-shape tests over N = 1…8 |
| store-cap admission gate | unverified | the `store_len ≥ cap` predicate has no isolating test |
| pacing divergence | bounded | `pacer_debit_bounds_only_the_source_arm_not_the_wire` |
| placement costs | pinned | `place_costs_match_the_pinned_table`; `place_symbol`'s sampling loop is not |
| live versus active path sets | verified | `saturated_path_is_live_but_not_active`; `recovery_clocks_keep_cwnd_saturated_paths` pins the recovery clocks to the live set |
| self-heal versus copy closure | verified | `a_retransmit_resolved_hole_is_not_counted_as_self_heal` |
| correction metering (`cod=` versus copies) | verified | `corrections_are_metered_by_kind_and_only_when_sent` |
| BtlBw max filter | verified | `bw_mono_front_equals_full_window_fold` |
| SRTT (Copa EWMA) | unverified | load-bearing for pacing, the recovery plane and placement; modelled by test oracles, never pinned |
| three channel implementations | unverified | no cross-validation between the test GE, the recovery-bench chain and the netem shim |
| default stack | pinned | `gates/tests.rs::default_env_resolves_the_shipped_stack`, `gates_echo_default_is_byte_pinned`; `default_config_routes_every_hint_to_the_window_pipeline` pins the one pipeline |


---

## 10. Refuted and Superseded Designs

Each row is a mechanism that was built (or derived) and measured, with the
reason it did not become part of the machine and the commit that measured,
removed or replaced it. **Removed** means the code is deleted; **off** means
the gate remains as a measured A/B arm, default off; **superseded** means a
successor replaced it; **legacy default** means deprecated but still
shipped.

| mechanism | why it failed, or what replaced it | commit | status |
|---|---|---|---|
| **Coding and decoding** | | | |
| METTLE FEC backend | a sparse streaming code needing ~15 % decode overhead; reachable only by explicit opt-in, with the loss-threshold backend selector's high-loss tier routed to RLC | `10ac80f` | removed |
| Mid-stream backend switching (loss-threshold selector) | no cross-code algebra: a switch strands every in-flight symbol or forces a drain; a threshold on ε̂ oscillates | `6948a64` | removed |
| Streaming two-layer code (Realtime machine) | displaced, not refuted: the unified span machine was at or below its p99 at all five historic crown cells on both seeds, 163/163 delivery-complete | `bccb32a` | removed |
| Legacy RLC decoders (sliding-window, generation) | replaced by the unified global-RREF decoder; the keyed generation machine strands 2-loss bursts on a moving-span wire | `b849acb` | superseded (`RWM_UNIFIED=0` opt-out) |
| Block-FEC pipeline (RaptorQ/RS/block-RLC with batch-ACK ARQ) | displaced: the Stage-3 re-test found the window not worse at every cell and hint and ahead beyond MDE at 7 of 10 (every Auto cell); a construction-time mode switch | `dacfd7c` | removed |
| Coded-only generation wire | the O(G²·S) "decode ceiling" was the wire mode, not the solver; systematic-repair wire doubled single-path goodput (33.9 → 70.9 Mbit/s) | `2122481` | superseded |
| Coded-only fungible window (coded-object mode) | correct but slower on the real stack: 3.9 Mbit/s at the heterogeneous dual against 15.7 for the fast path alone; a striped combination lands after the window has moved | — | off |
| FMTCP-class decode-on-total [Cui2015] | 0.48× at the heterogeneous dual; on the clean substrate c7 ×0.11, c8 ×0.20 of the default stack, a recovery flood (coded share > 1) at about 8× plain CPU | `f841757` | removed |
| Leading-window taper emission | repairs coded over in-flight members are unsolvable on arrival: −22 pp delivered reliability; replaced by trailing-span emission | — | superseded |
| **Proactive FEC timing** | | | |
| Probabilistic taper copy, P(retransmit) = P_lost (Section 3.2) | each proactive slot copied the cumulative-ack blocker on its original send age, never counting its own resends: copies at 4.0× (c2) and 6.3× (c8) the wire losses, ≥ 70 % already received, 98 % of c8 slots; a copy adds no degree of freedom over the NACK resend at ρ = 1. The posterior over resends in flight (S06′) was derived and rejected (its copy rule is not derived) | `21d5a2b5` | removal decided (ADR-0079, owner 2026-11-19); engine change pending |
| Repair-wait / FEC-before-ARQ (`RWM_REPAIR_WAIT`) | the proactive fraction fell (0.27 → 0.22) as the wait grew; the covering repair was absent, not late (7 useful of 4 600 fed) | `3a0ca0c` | removed 2026-11-10 (simplification batch 1, ADR-0073; refuted before the measurement discipline, 2026-07-08; route: user ruling; re-test if the question returns; tag `archive/RWM_REPAIR_WAIT`) |
| Inline / frontier-anchored repair (`RWM_INLINE_REPAIR`, `RWM_FRONTIER*`) | repair anchored at the frontier loses to its own ARQ (4 useful of 718) | `bede4a3` | removed |
| Present-at-stall proactive pacer (`RWM_PROACTIVE_PACER`) | presence rises, throughput does not: a saturated single path has no spare bandwidth for a repair that buys back a round trip | `806c0f4` | removed 2026-11-10 (simplification batch 1, ADR-0073; refuted before the measurement discipline, 2026-07-08; route: user ruling; re-test if the question returns; tag `archive/RWM_PROACTIVE_PACER`) |
| Funded proactive coding at r > 0 (the r > 0 battery) | at the lossy single path funding coding made the transfer slower (one seed, n = 4, direction only), and decode-resolved holes were slower than retransmit-resolved ones; the control confirmed the r* = 0 corner; funded r is capped at parity with ARQ on one saturated path, and the DoF ledger's gain is not shown, not refuted (status §39) | `91895dd` | refuted |
| **Scheduling and placement** | | | |
| DAPS chain, pace-all, per-path rate-sample estimator (`RWM_DAPS*`, `RWM_PACE_ALL`, `RWM_RATE_SAMPLE`, `RWM_PER_PATH_EST`) | their wins were measured in an era where the coded path was dead; the live ablation measured −17 to −30 % at the symmetric dual; the surviving ideas became the M* law and the anchor-hygiene laws | `9b48286` | removed |
| Sub-max quantile rate anchor (`RWM_RATE_WIRE`, `RWM_RATE_Q`) | decode-clocked samples make the windowed max the correct statistic; any sub-max quantile under-reads about 65× (heterogeneous dual 3–6× worse) | `f1f32c5` | removed |
| Place-slack (`RWM_PLACE_SLACK`) | at the heterogeneous dual goodput falls monotonically as slow-path source share rises (6 % → 88.6 Mbit/s, 16–18 % → 70–83); the symmetric-dual clause failed (0.86–0.90×Σ) | `cc15b83` | removed |
| Placement frontier term (`RWM_PLACE_HOL`) | inert on delivered latency, with goodput regressions under the guard; placement-manufactured wait is only ~6 % of delivered latency | `5e6e3f5` | removed (simplification batch 3; tag `archive/RWM_PLACE_HOL`; re-ask: when placement-manufactured wait is a material share of delivered latency) |
| Derived placement temperature (`RWM_PLACE_T_DERIVED`) | not refuted: INERT-AS-DERIVED at c7/c8 (`5e6e3f5`, 2026-09-08, pre-ADR-0073 substrate; ledger at `faa54afd^:raptorpath/docs/l1-raw/place/`); expensive as implemented: σ̂_e re-sorted per leg per placement, 0.78–0.85× goodput at c1 where N = 1 makes it the identity; T_p → 0 as σ̂_e → 0 reaches the argmin (0.35× at c7) | `5e6e3f5` | removed 2026-11-12 (user ruling; tag `archive/RWM_PLACE_T_DERIVED`). Re-ask when σ̂_e is computed on the estimator cadence (per-leg state), the predictor is debiased per leg with a per-leg scale, and the law has a stated exploration floor, measured at c8/c1d on the wire base with the §47 collapse witness, and off Bulk |
| Derived diversity weight (`RWM_PLACE_WDIV_DERIVED`) | never in a battery (all 166 Track-A rows ran it =0); no verdict | `5e6e3f5` | kept, off; candidate lever on SACK-gap retransmit leg choice (status c8 tail diagnosis) |
| Frozen app-echo srtt as the placement base, `(½ + ε̂)·s_i` (the pre-§41b base; `RWM_PLACE_WIRE` unset) | on an idle leg the echo srtt freezes with the leg's own dwell, so its price stays +17 to +116 nats above the loaded leg's on 11 locked rows and the one-leg state is absorbing (10 of 24 static-cap rows locked, against 0 with the wire base); replaced by `(½ + ε̂)·ŵ_i`, quinn's packet-timed RTT (status §38, §41, §41b; ADR-0073; §5.7). Not tested off Bulk or at four paths. **Re-ask if quinn's SRTT is unavailable on a substrate** (then ŵ_i falls through `min_j wire_j ?: s_i` to this base) | status §38, §41, §41b | superseded; code and gate removed |
| Copa per path as the substrate default (the original design) | on the clean substrate Copa-sole is 0.57–0.97× BBR bulk; its earlier heterogeneous-dual win was a broken-substrate artefact; BBR-under is the default and Copa the queue/tail policy point | `7652ccb`, `519467e` | superseded |
| Quinn's stock Cubic under the engine | the hidden loss-reactive substrate controller was the 15–17 Mbit/s "link ceiling" | `519467e` | superseded |
| Engine or receiver parallelisation | one core per side sustains 136–188 Mbit/s with an empty queue; the walls are per-symbol service time and recovery waste | `cee499c` | refuted, never built |
| **Flow control** | | | |
| Source backpressure (`RWM_SRC_BP`) | −53 % at the heterogeneous dual; source is the pipeline clock, not a holdable emitter | `8902d24` | removed. Re-test: YES in principle, LOW priority; the gen-mode re-test clause transfers to this row's text, not the code |
| SACK pruning of the store (`RWM_SACK_PRUNE`) | pruning destroys the only retransmittable copy (in-order duals wedged); flat on a single path; replaced by SACK-clocked release | `3dcb39c` | removed |
| ×N pool multiplier `clamp(gain·N·Σ, floor, N·knee)` | quadratic in N under a linear ceiling, pinned at 4 096 in 121 of 126 dual reps; deleting the ×N cost nothing | `6a65380` | superseded |
| Pool gain 2.0 (N ≥ 2) | no derivation; replaced by 1 + q(δ): goodput parity 6/6, queue −10 to −200 ms | `e9c6b24` | superseded |
| Per-path store accounts (`RWM_STORE_PERCAP`, `RWM_PERCAP_GUARD`) | wins the symmetric dual (0.89–0.94×Σ) and loses the heterogeneous one (0.54–0.55 against pooled 0.62–0.69×Σ) | `4bb5b28` | removed |
| Bounded account borrowing (`RWM_STORE_BORROW`) | loans are identically zero at symmetric cells by construction; neutral at the heterogeneous dual and behind pooled | `7c3343f` | removed |
| Capacity-weighted pool (`RWM_STORE_CAPW`) | the heterogeneous binder is slow-path conversion, not pool size (0.74–0.79 against 0.87×Σ) | `4fb5b15` | removed |
| Store-cap unification over live paths (`RWM_STORE_CAP_UNIFIED`) | removes a boot-cap cliff at c1 (+16–25 %) and costs −19.6 % at the heterogeneous dual, where it carries a dead-wall mode | `865112e` | shipped unconditionally (plan 2b, gate removed; re-measure in Stage 3) |
| Three-term outstanding law (`RWM_THREE_TERM`) | the terms are right and the lever is wrong: the store is sized and occupied, throughput does not follow | `448a82e` | off |
| Composed cap (`RWM_COMPOSED_CAP`) | shape confirmed, magnitude refuted: pinned at `WIN_STORE_MAX` at every dual; where interior, 2.4× the queue and 1.43–1.48× worse delivered latency at goodput parity | `161b4ea` | off |
| Queue-free slack clock | removes 1.7 % of a 90 % overshoot at the heterogeneous dual, by its own arithmetic | `7e302e2` | refuted, never shipped |
| Window decoupling (`RWM_WIN_DECOUPLE`) | the queue died (echo RTT 108 → 27 ms) and goodput did not follow; re-fires are re-serve-clocked. Its sibling, compact wire framing, shipped (+2.6/+3.6 Mbit/s) | `48f60c4` | removed |
| Pool delivery-clocked anchor (`RWM_POOL_DELIV`) | worked exactly as specified and moved the symmetric dual the wrong way (0.931–0.958×Σ) | `8afd4dd` | removed |
| Floor-bound anchor (`RWM_FLOOR_BOUND`) | −14 % at c1; the ack-interval over-read is load-bearing at N = 1 | `8afd4dd` | removed |
| Sender-truth loss estimator (`RWM_LOSS_SENT_TRUTH`) | moves ε̂ 20× in the wrong direction, including at N = 1 | `27e36e3` | off |
| Composed estimator-cadence plus pool-anchor default | flipped, then reverted by its pre-set symmetric-dual clause (0.959–0.968×Σ); the pool anchor was the binding cap at the duals | `e84ef1c` | reverted |
| Estimator cadence alone (`RWM_EST_CADENCE`, pool anchor decoupled) | Stage 3 (d): not worse at any of five cells; dual c1 +41 % (193.9 → 274.1 Mbit/s), sender CPU −12 to −32 %, fed loss vs truth unchanged at every leg | Stage 3, `83462ae` | shipped; `RWM_POOL_ANCHOR` stayed an off arm (since removed, below) |
| Emission batching as default (`RWM_EMIT_BATCH`), first attempt | +10–16 % at c1, below the pre-registered bar; receiver-side batching arms raised echo RTT 11 → 76 ms and were removed | `52b4fff`, `1313841` | superseded by the Law-0 form below |
| Emission batching, Law 0 (`RWM_EMIT_BATCH`, burst bound 64 at every path count) | status §8 re-run on `927bb00` (with the §7 receive-buffer fix), n = 16 per cell and arm: BETTER at every cell and WORSE on no clause; `c1d-400` goodput +41.1 % and sender CPU −34.5 %, CPU −25.3 % (`c1s-400`), −11.8 % (`c2-100`), −20.5 % (`c8-100`); fed loss vs truth unchanged at every leg; 0 receive-buffer drops in 128/128 rows | §8, `bf3a636` | shipped; `=0` is the per-symbol control arm (own `OFF` echo) |
| **Store-law candidates for the knee (Section 6.1 keeps the shipped law)** | | | |
| (P) probe gain: `cap' = (1 + q + g)·D̂·τ` | with τ = RTprop the fixed point is the delay ratio T_loop(n*) = (1 + q + g)·RTprop, a constant that misses at least three of four cells' knee ratios (1.85, 4.1, 3.3, 2.7 / 1.68), and with τ = T̂_loop there is no interior fixed point; the gain 2.0 of Section 6.2 returns under another name | — | closed by derivation, never built (status §27–§29) |
| (D) power seeker: `n* = argmax D(n)^α(δ)/T(n)`, dithered extremum seeker | built as specified and NOT-VIABLE: the ê clamp bound in 51–87 % of periods and successive ê agreed in sign only 34–55 %, so n̄ random-walked below the predicted point and cost goodput at c2 and c1s (where it settled, A_x p50 was 5–12× below main) | tag `archive/store-power` | closed (status §29) |
| (D-W) noise-sized window: `W*(δ) = min W : σ²(W) ≤ (q/2)²` | c1's noise is red (γ 0.58–0.70), so W* ≥ 579–765 rounds and a decision takes ≥ 6 s against a 4–5 s transfer; D-W reaches only ×1.71 (c2), ×1.17 (c8), ×1.01–1.02 (c1) in a third of a transfer, so no seed makes it pay; averaging ê, Kesten's rule, a median half, a sequential half, a larger dither and a noise-adaptive W do not close either; the §32 receiver change cut c1s window noise ×2–3 where ×100 was needed, and the post-§32 diagnostic read ×1.2–1.8 | — | closed (status §30, §34) |
| (b1) quinn's BBR window as the knee: `cap = (1 + q)·K`, `K = Σᵢ (2·L̂_q,ᵢ·min_rttᵢ + hᵢ) / W` | the gain 2 returns under BBR's name; the fixed point is ×5–15 above the knee at c2 and c8 (ack-compression over-read), and K is a ratchet that keeps the largest non-app-limited reading (c1s at cap 2048: 575 / 749 / 632 / 915 across sessions) | — | closed (status §34, §37) |
| (b2) cwnd-binding share as an input: grow while the cap binds, hold where quinn binds | the fixed point is the authority crossover (≈ 2048 at c1s, beyond 1 024 at c2 and c8), above every knee, because it is (b1)'s K read through a threshold; it survives as the authority gauge B_q (Section 6.1) | — | closed as an input (status §34) |
| (b3) path memory: n̄ carried across transfers per path (RFC 9040 temporal sharing) | a seed, not an input: the first transfer still needs D-W's finder (≈ 5.5 s of transfer per unit ln n at c2, ≈ 2 min at c1s), knee stationarity over the path's lifetime is unmeasured, and §32 moved the c1 map; at most a conditional seed at c2 and c8 | — | closed at c1 (status §34) |
| (b4) receiver capacity as a ceiling: `Σᵢ … ≤ (1 + q)·μ_R·(RTprop + S̄(n))` | the ceiling's fixed point at c1d post-§32 is 457, below the knee band [512, 1 152], and μ_R is not flat in the cap (86.8 k → 110 k msgs/s, max/min 1.27); at c1s post-§32, c2 and c8 the receiver is not the bottleneck and μ_R over-asks ×1.4–4.7; the receiver's delivered rate is the sender's D half a loop later (cap/T, circular) | — | closed (status §23, §34) |
| **Recovery clocks** | | | |
| Global loss serials under striping (`RWM_RECOV_MP_SERIAL`) | diagnosis correct (per-path loss read 0.62–0.77 at a 0.1 % cell), runtime refuted: honest small values re-heated every cadence, sender CPU ×2.4 | `ade48ad` | removed; the per-path sequence returns ungated as wire v9 `path_seq` (Section 2.2), so the cadence re-heat is the first reading its VM run owes |
| Singles hole suppression (`RWM_RECOV_SP`) | +0.3 Mbit/s at sc3, a tie at sc2; re-fires are re-serve-clocked | `db40d2f` | off (kept; open) |
| Derived patience (`RWM_PATIENCE_DERIVED`) | the literal it replaces wins 0 of 177 543 evaluations at the cell it was accused at; identical to shipped across 192 bench cells | `65e92b3` | removed |
| Derived recovery sweep (`RWM_DERIVED_SWEEP`) | the argument is vindicated, the lever inert where it should act and −23 %/−28 % goodput when armed | `43b09fe` | removed (simplification batch 4; user ruling, status §45; tag `archive/RWM_DERIVED_SWEEP`; `sweep_timeout_us`, `hole_refresh`, `derived_recovery_round_us`, `patience_floor_us` and the `ds` arm of the recovery bench went with it; re-ask: once the store law sets H_s) |
| RACK-shaped clocks (`RWM_RACK_CLOCKS`, `RWM_RACK_REO_MULT`) | fails RACK's own 6.25 % spurious budget at every arm and cell (0.21–0.78); its SRTT ceiling bound 0 times in 108 847 evaluations | `18dbf10` | removed |
| Cantelli recovery clock (`RWM_QUANTILE_CLOCKS`, `RWM_ALPHA_OVERRIDE`) | needs 316σ and ~10⁵ samples at the contract's α; pricing α from the tail-loss target is a category error | `c249c20` | removed |
| Dispersion estimators (fixed-sample-lag, fixed-time-lag) | the 287× spread is the estimator; the time-lag form confirms rate invariance and still misses its bar | `89d7946` | open |
| Quantile-native clock (`RWM_W_FORM`) | commanded false-alarm rate does not track α at 5 of 5 cells: the measurand is wrong | `6b3d3c3` | removed (the order statistic survives as `qnative_window_n` in `net/recovery_clock.rs`) |
| Hold-down clock (`RWM_HOLDDOWN_Q`) | suppressed 97–99.6 % of fires and moved the realised false-alarm rate at most 1.66×: fires are gap-driven | `5509e37` | removed (simplification batch 4; user ruling, status §45; tag `archive/RWM_HOLDDOWN_Q`; the `[HOLD]` gauge stays as an observation-only instrument; re-ask: once the store law sets H_s) |
| Refresh-floor lift (`RWM_REFRESH_FLOOR_US`) | entered the sub-floor region at 3/3 cells and found nothing; faster holding raises repair volume | `a8bcce0` | removed (simplification batch 4; user ruling, status §45; tag `archive/RWM_REFRESH_FLOOR_US`; `hole_nack_refresh` is the shipped clamp directly; re-ask: once the store law sets H_s) |
| Receiver request law (`RWM_RECV_REQUEST_LAW`) | refuted at both duals on every arm: ℓ* = 0 on 48 of 48 dual rows, knee-bound by the store headroom; the receiver's π̂₀ was contaminated by retransmit copies (since fixed; not re-run); one arm DNF 12/12 | `0159290` | off |
| **Honest store family** | | | |
| Honest floor-clock store cap (`RWM_HONEST_CAP`; resolved on, acted only with `RWM_PLAIN_RS`) | verdict: the honest-inputs family, old ledger GG ~23640, 2026-08-11, pre-wire-v9 substrate; not re-run on the current substrate; route: structural (status §23/§27: the arm only acts under the off-by-default sampler `RWM_PLAIN_RS`), plus the new test `honest_cap_is_inert_without_plain_rs` proving the default path bit-identical; removed 2026-11-10 (simplification batch 1, ADR-0073); tag `archive/RWM_HONEST_CAP` | `archive/RWM_HONEST_CAP` | removed |
| Pool anchor (`RWM_POOL_ANCHOR`): pooled cap = Σᵢ honest_store_cap on each path's send-interval anchor | verdict: the composed cadence+pool-anchor flip `e84ef1c` failed its symmetric-dual (c7) clause, 2026-08-07 (paper row at diag36 §10:3828): send-side anchors cannot ratchet above the cap-limited carried rate, so the anchor became the binding cap; Stage 3 (d) then shipped the cadence alone with the arm off. Pre-wire-v9 substrate, not re-run; route: structural (the arm needs the off-by-default send-interval sampler to read honestly, status §23/§27); removed 2026-11-10 (simplification batch 1, ADR-0073); re-ask: if the store law needs a burst-immune send-side rate input; tag `archive/RWM_POOL_ANCHOR` | `archive/RWM_POOL_ANCHOR` | removed |
| Plain-mode send-interval sampler (`RWM_PLAIN_RS`, sampling-only `CopaFeed`) | verdict: the PRS diagnostic (`RWM_PLAIN_RS=1`, n=3, not scored) collapsed the law to its floor (c1s −72 %, c2 −92 %), status §23, 2026-10-26, current wire-v9 substrate; route: structural (status §23/§27); removed 2026-11-10 (simplification batch 1, ADR-0073); re-ask: if the store law needs a burst-immune send-side rate input; tag `archive/RWM_PLAIN_RS` | `archive/RWM_PLAIN_RS` | removed |
| Flight-time witness for cross-path ack attribution (`RWM_RS_ATTR`) | acted only under `RWM_PLAIN_RS` (the full Copa-sole feed always credited the last-sent path); the inventory's SHIPPED class was wrong; removed with PLAIN_RS 2026-11-10 (simplification batch 1, ADR-0073); route: supersession by PLAIN_RS removal; tag `archive/RWM_RS_ATTR` | `archive/RWM_RS_ATTR` | removed |
| Raw-sample echo-ratio floor (`RWM_HONEST_K`) and the honest-cap law family it fed (`honest_store_cap`, `honest_cap_terms`, `k_raw`) | verdict: old ledger GG:23650, 2026-08-11, pre-wire-v9 substrate; not re-run on the current substrate; route: structural (status §23/§27: its only consumers were the honest-cap law and the `RWM_THREE_TERM` window term, and the honest-cap/pool-anchor arms were removed above); removed 2026-11-10 (simplification batch 1, ADR-0073); re-ask: if the joint store law needs a jitter-floor K; tag `archive/RWM_HONEST_K` | `archive/RWM_HONEST_K` | removed |
| Never-evict-undelivered reassembly clamp (`RWM_REASM_BDP`) | refuted before the measurement discipline, 2026-07-08 (old ledger GG:8091); the clamp never binds (the prune already lands at or below the delivered frontier, §3 table); route: user ruling (ADR-0073); removed 2026-11-10 (simplification batch 1); re-test if the question returns; tag `archive/RWM_REASM_BDP` | `archive/RWM_REASM_BDP` | removed |
| Composed cap (`RWM_COMPOSED_CAP`): three-term pool law plus the per-path cwnd brake | verdict: refuted, 2026-08-13 (diag36 paper row §10:3822): the composed pool law's magnitude hits the memory bound at every dual (WIN_STORE_MAX becomes the law), and it measured 43–48 % worse delivered latency at goodput parity (store-law discussion, §6); pre-wire-v9 substrate, not re-run; route: user ruling (ADR-0073). Removed 2026-11-10 (simplification batch 1) together with its [CCAP] law fields; the brake survives as `RWM_LATE_BRAKE` (no verdict, kept) and `RWM_THREE_TERM` is KEPT because `scheduler/place.rs` reads it (placement H_s term, fenced). Re-ask: if the joint store law needs the contract-stall term; the formula stays in paper §6.4. Tag `archive/RWM_COMPOSED_CAP` | `archive/RWM_COMPOSED_CAP` | removed |
| **Earlier verdicts** | | | |
| Generation-inert era | the harness never enabled generation coding, so the coded path was dead during a whole series of measurements; superseded by a re-baseline with a liveness guard | `161aff1` | superseded |
| "Arc concluded" aggregation verdict | measured under three hidden binders (substrate Cubic, the PMTU wedge, the 1024-symbol pool); replaced by the measured regime map | `acefc47` | superseded |
| The dead-wall and mode-hunt batteries | both fired their own stop rules; the dead-wall mode belongs to the store-cap-unification arm and vanishes at 8× the transfer size | `e6f68a7`, `2a3d82e` | unscored |

The recurring failure modes are three. A law can be exhaustively pinned and
still wrong: the ×N pool passed nine always-on pins for a month because a
clamp hid its shape, and N ∈ {1, 2} was the whole test universe. A transplant
can import a construction its source does not contain: RFC 8985 publishes no
RTT-relative ceiling for a re-probe cadence. And a number can be moved across
a unit boundary it does not cross: pricing a wasted-retransmit rate from the
never-delivered tail target.


---

## 11. Open Questions, Related Work, References

### 11.1 Open questions

| # | question | what would decide it |
|---|---|---|
| 0 | Do sc3 and c7 still read far below their earlier values? The sc2 regression (~2 Mbit/s) was a CPU-bound sender and is fixed in `1b890e0` (status §3.1 item 2); the sc3 and c7 low readings came from the same binary line, and no re-measure after the fix is recorded | re-run sc3 and c7 on the current binary (Section 9.2) |
| 2 | Is ρ a runtime dial? Today ρ is structural (1 on the retain seat, < 1 only on the evicting Realtime seat) | **Answered (ADR-0098, 2026-12-25/27): no.** ρ is replaced by the delivery price λ, a declared dial (`delivery_price`), and the ρ < 1 seat is deleted (change (b)). Before: plumbing ρ to the store and the receiver; the hard-coded `SRTT/2` receiver hold is the first site that would break. Under ADR-0084 (engine change pending) the shed budget reads ρ as a number (`window_rho`, Section 5.6), and the store fill, the serve clamp and the intake pause stop reading the seat. Amendment 1 removes the seat flag; the twelve sites with no ρ-continuous form are all rewritten under option B (`rho-step-sites.md`), carried mid-stack by a scaffolding bit `ρ ≥ 1` that must reach zero readers before merge, among them the receiver's reorder buffer and hold (Section 11.3, rows C1–C12) |
| 3 | Does Auto's rate sit at the corner r* = 0? | an echo of Copa's delay normaliser d beside D_arq (Section 4.9) |
| 4 | Does the span law stay continuous at the named points? | an isolating pure-law test of `(δ, ρ, r) → (A*, M*, Δ)` with ±2 % nudges, as the rate law has |
| 5 | Is cross-path correlation a cause or an effect of pooling? At c8 both legs' drain collapses in the same window | a per-path-account arm (the refuted one is removed) against pooled at a four-path cell, now that legs are seeded independently; a correlated-loss dial for the harness |
| 6 | Do the three channel implementations (test GE, recovery-bench chain, L0 netem shim) agree? | a differential test at fixed seeds; none exists |
| 7 | What sets the recovery clock? | the self-heal quantile F_heal(7.22 ms) at c7; an `RWM_STORE_GAIN` contrast; a c8L attribution pass (Section 7.7) |
| 8 | Is the c8L pool cap interior? | the within-run Σ series (pin fraction 0.23 today) |
| 9 | What does deleting the taper copy cost in delivered delay at c8? (The old question 9, "why does the taper retransmit never fire?", is answered: it fires on every slot, status §51 block 51, Addendum 2; ADR-0079 deletes it.) At c8 the NACK fires at a run-mean live-flight age of 3.0–3.6 s (law ledger C02), and the first copy per stall may have been the only early trigger | c8 in-order delay, BASE against the no-copy CAND at Auto, registered with no prediction (`docs/derivations/s06-delete-plan.md`); the reading goes to the owner |
| 10 | Is the per-path loss estimate 3–5× low? | the per-datagram truth now exists (`[TRUTH]`, Section 9.1) and the fed loss matches it at c2/c3/c8 (Section 11.3); owed: the ε̂ gauges (`pl`, `plu`) against it, and the c1 residual |
| 11 | Can the machine beat BBR-class stacks on clean single-path bulk? Open, and now unmeasured: the shipped default reads c1s 826.3 and c1d 751.4 Mbit/s (status §32), the earlier "446–505" is superseded, and the quinn-BBR 915 is a July number from another session (cross-session drift about 24 %, status §19) | a same-session competitor battery at c1 (none exists); then the engine's remaining per-message service walls |
| 12 | Is a nested delay loop stable? | Copa's δ-priced loop sits inside the pool's δ-priced cap on the same delay; no stability analysis of that topology is published; time-scale separation holds by accident today |
| 13 | Remaining hint- and ρ-keyed sites (status §3.3; each read in source at `168f161`). **Engine, hint equality:** (the Realtime duplicate source send, `net/emit_source.rs:475`, is deleted: `rate-hint-dup-send`, 2026-12-16); `use_packing = protocol_hint == Realtime` (`net/sender_policy.rs:746`), whose consumer `emit_batch_on` (`:805`) also requires `reliable` and `!use_packing`, so emission batching steps off at Realtime and at ρ < 1. **Engine, hint tables:** the symbol size 512 / 1200 (`net/mod.rs:179-183`, `symbol_size_for_hint`); the default ρ, `window_reliable = hint != Realtime` (`config.rs:295`, overridable by an explicit `window_reliable`; ADR-0084 Amendment 1 replaces it with the declared numbers Bulk/Auto 1, Realtime 0.99, overridable by `window_rho`). **Engine, gate:** `RWM_COPA_COMPETE` (`gates/scheduler_gates.rs:74`, default off; read at `net/control_msg.rs:404`). **Engine, `reliable` boolean branches (ρ = 1 against ρ < 1 selecting a path, not composing with δ):** placement law against best-path pick plus duplicate (`net/emit_source.rs:308`); the sent store (`:299`) and the correction path (`:829`); `tx_paused` (`net/mod.rs:2517`); the dynamic store cap (`net/sender_policy.rs:542`), SACK release (`:667`) and per-path recovery (`:760`, `:773`); the sender's gap clamp (`net/sender_phases.rs:984`), repair and retransmit placement (`:1161`, `:1173`, `:1314`) and path-map floor (`:1597`); the shed law's arming (`net/shed.rs:24`); the receiver's reorder buffer (`net/reorder.rs:88`, `:118`, `:182`). ADR-0084 Amendment 1 re-reads these on `060db8af` and splits them: the removed ones (store, clamp, pause, cap scope, path-map floor), the shed arming (zero by formula) and the twelve rows C1–C12 of Section 11.3. Not counted: the dial's own named-point tables that feed continuous laws (`delta_price`, `tail_loss_scale` in `control/fec_rate.rs:70-75`, `SchedulingWeights::from_hint`, which calls `from_delta`), and, until `rate-hint-config-branch`, the log echo at `net/mod.rs:651` (now printed at every hint, Section 5.10). Retired: the `queue_target_mult` table 1.08 / 1.125 / 1.25 (`rate-hint-queue-target`; now m_q = 1 + q(δ), Section 8.2). **Visualizer model** (`raptorpath-wasm/src/lib.rs`): `hint_bulk` is set once at construction (`:1022`) and is true only for the classic `"bulk"` hint string; the dial's `"continuum"` path sets it false. Construction-only: `:1022`. Legacy-ablation-only: `:784` (the `legacy_bulk_delta` half) and `:1386-1387`. They route behaviour downstream for the classic `"bulk"` hint, so they are a debt: `:666` (the completion-χ glide applies only to Bulk), `:706` (the completion-debt increment is zeroed for Bulk), `:787` (`bulk_late_is_fine` takes `hint_bulk`) and `:1673` (the displayed `delta_eff`). The visualizer's dial does not reach them, and the classic hint strings are used by the API and the tests. The construction comment's "no hint branch exists downstream of construction" is therefore true of the continuum path only. | route the classic hints through the continuum constructor (Bulk as δ = 0.005) and delete the flag; for the engine, each site is a declared corner, not a law, until it is expressed as a function of the dial |
| 14 | The overload region. Past Section 6.1's line λ_in·(1 − (1 − ρ − R)⁺) > C the dial cannot hold both δ and ρ. Under ADR-0084 the engine delays the source once the shed budget is spent; receiver give-ups and forced verdicts can still exceed 1 − ρ there, and they are printed, not prevented. Thinning at the source within (1 − ρ − R)⁺ is not built | a cell driven past C at a declared ρ < 1: the paused share on the `O ≥ cap` disjunct beside G_rx/src_total against 1 − ρ |

### 11.2 Open-constants register

Every constant below has no derivation. None has been changed, because its
correct value is not known; being undefeated is not being derived. Each
carries the derived form (where one exists) and the measurement that would
decide it.

| constant | site | status and derived form | deciding measurement |
|---|---|---|---|
| refresh clamp `(2·SRTT).clamp(25, 100) ms` | `hole_nack_refresh`, `tail_sweep_timeout_us` | binds 92.4–99.7 %; a cadence derivable from F_late at the duals, undefined at single paths (F_late is empty there) | the self-heal lateness distribution per cell |
| legacy age gate `SRTT/2` | `legacy_age_ripe` | runs only when per-path detection is off; its SRTT is the store-dwell-inclusive echo RTT (a max over live paths) while age runs from the original send | lateness against F_late |
| per-path thresholds 9/8 and 3 | `mp_time_threshold_split`, `MP_PACKET_THRESHOLD` | cited from RFC 9002 (9/8 is an empirical recommendation; RACK uses 5/4); measured against age including sender dwell | lateness coordinate in place of age |
| `GAP_ACK_MIN_INTERVAL = 2 ms` | `net/mod.rs` | a rate limit that is also the hole sampler; manufactures no holes on a lossless wire (`holeclass_reachability.rs`) | none yet; it sets the α ≈ 1 corner |
| `NACK_RETX_COOLDOWN_FLOOR_US = 10 ms` | `net/mod.rs` | 10× RFC 9002's granularity | re-fire cost against F_late |
| `RWM_STORE_GAIN = 2.0` | `gates.rs:361`; the single-path predecessor (Section 6.2) | no longer sets the shipped cap. The `n_live < 2` guard is gone (`net/store_cap.rs`, ADR-0072) and the default pooled cap multiplies by 1 + q(δ) at every N. The gain is still read by the `RWM_STORE_PATHS = 0` control, by `RWM_DELTA_CAP = 0`, by the default-off honest and pool-anchor arms, by the seats where `plain_dyn_cap` is false (generation coding, an explicit `RWM_STORE`; `net/sender_policy.rs`, where `delta_cap` is `gates.delta_cap && plain_dyn_cap`) and by the default-off placement frontier arm (`scheduler/place.rs:409`, H_s = (gain − 1)·RTprop). It is a shipped gate default with no live use on the default plain-reliable path | none needed on the default path; the `=0` control keeps it re-runnable |
| `RELIABLE_STORE_MAX = 1024` | `net/mod.rs:442`; the former single-path ceiling | no provenance: its existence was defended in out-of-order object mode, its value nowhere ("≈ 10× the C2 BDP"). It bound in every post-warm-up c1s window and 17/18 sc2 reps while it was the single-path ceiling, so every single-path goodput measured before ADR-0072 went through it. The shipped seat no longer uses it: the ceiling is N·knee at every N (ADR-0072). It stays the ceiling of the `RWM_STORE_PATHS = 0` arm (`net/sender_policy.rs:529`) and the `min` under the boot cap. Its successor at one path is the knee, which binds in 70 % of c1s windows (status §18) | the ADR-0072 battery ran (status §18, §19); the knee is the open constant now |
| κ = 1 in the placement frontier term | `place_costs` X_i | removed with `RWM_PLACE_HOL` (§10; tag `archive/RWM_PLACE_HOL`); was a declared upper bound, fitted κ 0.0048–0.067 | — (the `hol_sh=` bind gauge went with it) |
| `PLACE_TEMPERATURE = 0.15` | `scheduler/place.rs` | the argmax of a four-point sweep at one cell whose verdict was a failure; derived form `T_p = (√6/π)·σ̂_e/ref`. the wire base keeps ref (min srtt), so T_p's unit is unchanged; the `[ETA]` stamp is the same wire-base E, so σ̂_e measures the predictor placement priced | σ̂_e on the ETA stream |
| `w_div = 1.0` | `SchedulingWeights` | derived form `(p_BB − ε)⁺·srtt/ref` gives 0.475 (c2), 0.552 (c3). Its srtt_i is the frozen app-echo srtt on an idle leg (the §5.7 lock-out); the derived form should read ŵ_i | per-path p_BB beside placement |
| dead-leg clamp `r_i = 10.0`; the cold price is the 50 ms `DEFAULT_SRTT` seed | `place_costs`, `srtt()` | the 10.0 binds only at ε̂ ≥ 1 (ε̂ starts at 0, so an unmeasured leg is priced lossless) and has a step there (r → ∞ as ε̂ → 1⁻; continuous form min(ε̂/(1−ε̂), 10)). What prices an unmeasured leg is the 50 ms srtt seed, a pessimistic constant (e^−17 to e^−55 at c1d). Derived form: the best measured leg's value, optimistic so the leg is sampled (`RWM_COLD_PLACE` for s_i; the `min_j wire_j` fallback of ŵ_i for the base) | `cold_r=` 0 on all 31 807 `[ETA]` lines; `cold_ge=` (the seed) 0.036 of c1d's first 0.3 s |
| near-tie band 0.8 and floor 0.25 | `place_repair_spare_path` | a relative band plus an absolute floor signals a missing scale; derived form `max_spare − z·σ̂_spare` | σ̂_spare |
| `BULK_TAIL_BUDGET = 0.05` | `raptorpath-math` | an "e.g." promoted to a constant | the completion-glide battery arm |
| χ constants 1.5, 4·RTTVAR, SRTT/4 | `completion_exposure` | — | — |
| W* fraction α = 0.25, bounds [16, 512], `MAX_WINDOW_SIZE = 200` | `derive_window`, sender | 200 is below W_mp at the heterogeneous cell | — |
| reactive repair margin `ceil(retx·ε̂)` | `serve_gaps` (`net/sender_phases.rs`) | a step, not a law: at least one repair per gap report that fires any retransmit; coded over the leading window (`generate_repair()`), the superseded leading-window form (Section 10); derived form: the ledger's insurance r(β) per live copy, 0 at Bulk (Section 4.13) | `preempt_src` and `fill_coded` under a ledger arm (Section 4.13; status §39 verdict, not run) |
| debt reduction `repair_debt −= nacked·r` | `serve_gaps` | a proxy for "the reactive plane covers these"; no derivation; subsumed by the ledger's a_c (Section 4.13) | as the margin row |
| generation repair floor `RWM_GEN_R` 0.15 systematic / 0.20 coded | `sender_policy.rs`, `GenerationEncoder` | a constant prior where r(β) is the derived one; the seat's deficit loop is already the ledger's a-posteriori term (Sections 5.8, 4.13) | none yet: the seat is not in the default machine |
| knee = 2048 per path | pooled cap ceiling, `N·knee` at every N | a resource bound outside the law, declared 2026-12-07 (Section 6.1: one static sweep, `5cace520`, N = 2 only, stale); not a memory limit. It binds on 74–100 % of ticks at c2 and c8 while the inputs are dishonest (`store-inputs-bbrrs.md` §6; ledger F01), so it is not inert there; predicted to bind at c1s at N = 1 (7/15 windows at the r1 anchor trajectory) because the c1 anchor over-reads ×7–9 | `[SUMCAP] pin=` at c1s; the anchor over-read (`btlbw`/delivered) beside it |
| receiver hold `(4·SRTT).clamp(60, 300) ms` | `shed_recv_hold` fallback (the expiry only; the floor pass uses H_hold, Section 5.1) | three constants | a bind gauge (60 ms predicted to bind at c2, 300 ms at c3) |
| floor-hold memory W = 10 s | H_hold's windowed max (Section 5.1) | borrowed from the path-property window (`copa.rs` `window_duration`), not derived for a max-lateness filter; record horizon W at 1 ms resolution, a resource bound | `fh_age_us` (age of the sample setting H_s) and `fl_trunc`; toy sweep W ∈ {1, 10, 60 s} |
| anchor floor 0.85, pull 0.25, gain 1.0 | Copa legacy branch | 0.85 set by one measurement; the others untested | — |
| `RWM_EMIT_BURST = 64` (the burst bound b, Law 0) | `emit_burst_bound` (`net/emit_burst.rs`) | "≈ 64 KB", no derivation; shipped default since `bf3a636` (the measured form; the value was not swept). Bind fraction at the §8 re-run: the cap ends 0.838 (`c1s-400`) and 0.831 (`c1d-400`) of bursts, the store ends the rest; 0.005 at `c2-100`, 0.118 at `c8-100` (store-bound there). Law 0 replaced the `live_paths == 1` scope (a path-count step whose v8 striping-gap reason v9's per-path `path_seq` removed); bind fraction is the `eb_end cap:` gauge on `[DIAG]` | the status §8 battery (`eb_end` bind fraction, `eb_maxrun` per path) |
| taper-cache staleness 50 ms (`TAPER_CACHE_MAX_AGE_US`) | `net/emit_source.rs`, read by `emit_burst::taper_recompute_due` | under emission batching the derived taper/span math refreshes per burst or after 50 ms, whichever first; no derivation, no bind gauge (which refresh cause fires is not counted); shipped with the gate in `bf3a636`, inside the measured EB0 arm | a refresh-cause tally (bound vs age) on `[DIAG]` |
| `LAG_TICK = 10 ms` (the `[LAG]` probe's tick) | `src/runtime_obs.rs` | an instrument constant, read by no law: the Cats Effect starvation-checker pattern (a periodic task measuring its own wake lateness; CE's default is a 1 s sleep with a 100 ms threshold), shortened so a ≈ 6 s c1 transfer yields ≈ 600 samples (≈ 6 above the p99) at ≈ 100 wakes/s, ≪ the 16–39 k worker park/unpark per s measured on the VM. Floor: tokio rounds timer deadlines up to the next ms, so every tick reads 0–1 ms late by construction | none needed; status §9 reports p50/p99/max with that floor stated |
| owner channel depth `IO_CHANNEL_DEPTH = 8` batches | `transport/io_owner.rs` | a resource bound outside any law: 4 producers per path (sender, receiver, fast path, report) × double buffering; 8 × one Law-0 burst ≈ 0.6 MB ≤ 15 % of quinn's 4 MiB datagram send buffer, so queueing stays where the `RWM_DIAG` send-queue audit sees it; full = back-pressure, never a drop | producer back-pressure waits (sender `busy` vs owner `drains`) |
| view refresh age `VIEW_REFRESH = 1 ms` | `transport/io_owner.rs` | not a timer: an owner poll that did I/O refreshes the published snapshot when it is ≥ 1 ms old (an idle owner never wakes for it, so the snapshot's age is max(1 ms, the gap since the path's last I/O)). 1 ms is tokio's timer resolution (deadlines round up to the next ms), so no timer-clocked reader can see a fresher snapshot; every reader of the full snapshot is clocked ≥ 250 ms; the per-ack RTT reader (`RWM_COPA_WIRE`) is refreshed every owner poll instead | none needed |
| inbound batch cap `INBOUND_BATCH_MAX = 32` datagrams | `transport/io_owner.rs`; `MSG_CHANNEL_BATCHES = 4096 / 32` (`net/mod.rs`) | cited: quinn-udp 0.5.14 `BATCH_SIZE = 32`, the most datagrams one `recvmmsg` returns; it makes the inbound channel's worst case 128 batches × 32 = 4096 datagrams, ADR-0011's bound unchanged (4096 *batches* would be up to 131 072). Bind count `rx_capped` on `[IOWN]` | `rx_capped` / `rx_batches` per cell |
| control-stream write deadline `CONTROL_SEND_TIMEOUT = 500 ms` | `transport/io_owner.rs` | the report task's existing 500 ms control-send deadline (`net/tasks/report.rs`), applied at the operation inside the owner | — |
| sender input channel depth `SENDER_IN_BATCHES` = `MSG_CHANNEL_BATCHES` (128 owner batches) | `net/tx_inputs.rs` | a resource bound outside any law: the ack lane is the other half of the same owner polls whose data half the receiver's inbound channel carries, so it takes that channel's bound (ADR-0011's 4096 datagrams / `INBOUND_BATCH_MAX`); full = the owner keeps the batch and pauses its reads, never a drop | `[IOWN] ack_batches` / `ack_dg` per cell |
| sender command channel depth `SENDER_CMD_DEPTH = 64` | `net/tx_inputs.rs` | a resource bound: the cold producers send a few commands per 2 s report interval; 64 is the depth of the other cold channels (`deficit_tx`, `request_tx`, `sack_tx`) | — |
| Δ cap 64 | `net/emit_source.rs:591`, `Δ = clamp(⌈rate·jitter⌉, 1, 64)` | floor 1 is structural; the cap 64 has no provenance (Section 5.3) | a cap-bind fraction at a high-rate jittered cell |
| M* clamp [2, 32] | `net/mod.rs:448` (`GEN_PIPE_MAX_GENS`), `:473-479` (`gen_pipe_depth`) | generation seat only (opt-in, status §3.2). The floor 2 is the fixed cold-start pipeline; the ceiling 32 is a memory backstop (32·G ≈ 12 k symbols ≈ 15 MB at 1200 B), declared | a bind gauge on the clamp; the depth knee at the generation cells |
| store boot 128 (`RWM_STORE_BOOT`) | `gates.rs:364` | "a fit to one cell's link budget (≈ 1.5 × a 100 Mbit / 10 ms BDP), never swept" (`net/sender_policy.rs`). The derived value is 10 (`STORE_BOOT_DERIVED`, `:121` = the cap floor) and does not ship, because boot once also bound mid-transfer when the anchor set emptied. The Σ now ranges over the channel's membership, so boot is reached only at cold start, where the two values are not distinguishable; not re-measured | swap in the derived boot and re-measure the first RTTs |
| repair floors 0.15 (systematic) / 0.20 (coded) (`RWM_GEN_R`) | `gates.rs:165`, `net/sender_policy.rs:369`, read at `net/emit_source.rs:701` | generation seat only (opt-in, status §3.2). The floor stands in for r*, which reaches the wire through the plain window's taper (Section 11.3); no derivation and no sweep | a sweep of the floor, or r* in its place, at the generation cells |
| rate cadence `min(5 ms, SRTT/4)` | `control/fec_rate.rs:181` (`RATE_CADENCE_MAX_US`), `:234` (`period_us`) | introduced by `1b890e0`, which fixed sc2 (status §3.1 item 2). 5 ms is a resource bound (one evaluation costs about 0.1 ms, so at most about 2 % of a core), SRTT/4 is declared; the cached rate is bit-identical to a fresh one younger than one period (`rate_cadence_*` tests). Not swept: the cost of a stale rate in goodput or tail is not measured | the rate's staleness against its cadence at c2 and c8 |
| death horizon H_dead = 6 s (`DEAD_PATH_TIMEOUT`) | `net/mod.rs:500`, read by `check_dead_paths` on the report tick (`net/tasks/report.rs`) | a doc line and no derivation (ledger R10, UNDERIVED). Section 5.12 gives the ε-bounded form `PTO·(2^m − 1)`, which exists below the idle timeout only for short loss runs. With rejoin a false death costs at most T_back of the leg, plus the revival's reset (cwnd, slow start, Copa, `in_flight`) and, when it ends on a new generation, the old connection's dropped send buffer | the leg's loss-run statistic frozen at silence onset, and the store held by a stalled leg per second (`leg-liveness.md` §8.7) |
| live-leg clamp `max(n_live, 1)` | the pooled cap (Section 6.1) | binds when every leg is dead; no bind gauge (ledger R10, clamp) | report ticks with n_live = 0 |
| `SRTT/2` heal classifier | attribution audit (offline) | biases π₀ upward; the engine's own classifier does not use it (sender-stamp order, Section 7.6) | — |

### 11.3 Code/model divergences

| item | model | engine |
|---|---|---|
| span deadline D and A* | `min(b·RTprop, 2·RTprop)` | uses the loss estimator's EWMA RTT (`est.rtt()`), not the min-filtered RTprop. ADR-0084 keeps the EWMA for D, refreshed at the verdict sites, until a battery reads the RTprop form; both are computed and `D_rtprop / D_ewma` is logged |
| receiver shed hold | `b(δ)·SRTT` | **deleted (ADR-0098 change (b), 2026-12-27)** with the evicting seat it timed: no engine site. Before: hard-codes `SRTT/2` (b at Realtime) because the evicting seat exists only for Realtime. The expiry only: the floor pass's hold is H_hold (Section 5.1), derived and reading no δ |
| Copa price | δ(hint) | constant 0.5 with a three-arm queue-multiplier table unless the wire signal is on (Section 8.2) |
| store cap at one path | the Section 6.1 law at N = 1: `clamp((1 + q(δ))·BtlBw·RTprop, 10, 2048)` | the same expression: `pooled_store_cap` has no path-count branch (ADR-0072; `net/store_cap.rs`). No divergence on the default path. `RWM_STORE_PATHS = 0` re-runs `clamp(2.0·BDP, 10, 1024)` as a control arm at every N; the wasm model scales its pool per path with no guard |
| pool path set | live paths | `net::channel_paths` = `live_paths()` unconditionally (plan 2b; `RWM_STORE_CAP_UNIFIED` retired) |
| recovery-plane path set | live paths | `live_paths()` for every pool and worst-path reader (recovery clocks, repair margin, react-cap SRTT, NACK-budget and `repair_rate` worst-loss picks, WindowStart/Shutdown; e1ce7e7); placement picks and `spare_capacity()` keep the cwnd-saturation-filtered `active_paths()` by design |
| store headroom H_s in the recovery analysis | `q(δ)·RTprop_w` at every cell (Section 6.1), with the count released only by the frontier | the multiplier is `1 + q(δ)` at every N (ADR-0072), so H_s = q(δ)·RTprop_w, and SACK-clocked release uncounts SACKed symbols. The `(gain − 1)·RTprop` form survives only in the `RWM_STORE_PATHS = 0` control and the default-off placement frontier arm (`scheduler/place.rs:409`). H_s is read from `[WIDLE]` (Section 7.3) |
| r* to the generation encoder | r* sets the repair budget | the generation seat uses a constant repair floor (0.15 systematic, 0.20 coded); r* reaches the wire through the plain window's taper budget. The seat's deficit loop (`GenerationDeficit` minus in-flight) is already the ledger's a-posteriori term (Section 4.13) |
| the rate law's feedback leg | one DoF ledger over live symbols, `Ω = Σ_c (k_c − a_c)⁺ + B_tp`, with B_tp the taper bank and copies accruing r(β) (Section 4.13) | not implemented on the plain window: proactive repairs come from the open-loop `TaperBudget`, the reactive plane serves each ripe hole by its own cooldown plus `ceil(retx·ε̂)` leading-window repairs, and neither counts the other's live symbols or the decoder's held rows; the receiver's rank deficit (`RepairRequest`) is sent only by the off request-law arm. Bounded by the r > 0 battery's `[RFA]` counters: the removable part is `preempt_src`, ≤ 0.5 % of source at the corner (Section 4.13); status §39 records the verdict (gain not shown, not refuted) and the owed tests, with no battery |
| pacing | source and repair paced at the CC rate | the pacer debits source only and does not run on the plain reliable path (bounded by a test, Section 6.5) |
| GE estimator input | per-symbol loss sequence | per-batch counts, losses fed before receives |
| per-path loss feed | wire loss of the path's own direction | the sender's own ack deltas only (`WindowAck` counters, or the per-batch `Ack` with `RWM_ACK_MERGE=0`), reorder credited back by the tracker and carried by the sender, never negative; the peer's `PathReport` loss is monitoring only, and the receiver's incoming loss feeds the RX slot. Window batches carry one symbol, so the tracker's `gap × received` charge is exact (`test_path_batch_tracker_with_gap`); datagrams the sender drops before the wire (quinn's drop-oldest eviction, a rejected send, a datagram the producer staged but the owner never received) are matched out of the estimator's pair in the `WindowAck` arm at the acked frontier (the local-drop law below; `[DIAG] ld<i>`); the per-batch `Ack` and `RWM_LOSS_SENT_TRUTH` arms (both default off) still count them as loss, bounded by tests; the receiver's own buffer drops (`[CTLD] dgrx`) are not wire loss either and are not corrected |
| BOCD quantile | mixture quantile | run-length-weighted average of quantiles |
| δ_exit (Section 4.9) | a price that locates the corner | not implemented |
| give-up budget (Section 5.6) | the paper: `Ab + 1 ≤ (1 − ρ)·src_total` after D(δ), ρ declared (`window_rho`; Realtime 0.99), R a gauge (ADR-0084). The wasm model's `min(1 − ρ, R)` block went at step 7 of `docs/results/viz-lambda-scope.md`: the model calls the shared core law (`raptorpath_core::giveup`, Section 3.9 "The model") | **deleted (ADR-0098 change (b), 2026-12-27):** no budget and no shed in the engine; giving up a resend is the delivery price λ's law (Section 3.9), λ = ∞ at Auto and Bulk and 124 at Realtime (ADR-0099). The wasm model's `min(1 − ρ, R)` block was replaced at step 7 of `docs/results/viz-lambda-scope.md` by the shared core law (`raptorpath_core::giveup`, Section 3.9 "The model"; ledger M04 retired, C14); no golden moved (the six main rows and `test_knobs_golden`), and the bound at equal R (`giveup_budget_vs_engine_seats_at_equal_r_is_bounded`) went with the block. Before: on main a seat switch: the evicting seat (`window_reliable = false` or `--window-reliable=false`; no preset defaults to it since ADR-0090) runs budget R against the cumulative shed count, the retain seat 0. The wasm model and main agree at ρ = 1 and wherever 1 − ρ ≥ R; the model is tighter only for 0 < 1 − ρ < R. Bounded at equal R by `giveup_budget_vs_engine_seats_at_equal_r_is_bounded` (`raptorpath-wasm`). Both move to the paper's law with the ADR-0084 engine change |
| retention at ρ → 1⁻ | a store at every ρ (Section 5.1): no forced verdicts, continuous through ρ = 1 | **no step left in the engine (ADR-0098 change (b), 2026-12-27):** ρ < 1 is not configurable, so there is no ρ → 1⁻ side. Before: on main the evicting seat keeps no store, so window evictions of unresolved seqs happen at ρ < 1 and never at ρ = 1, untold and uncounted: a step. ADR-0084 removes the store's part of it; the sender sites C1–C7 below still step until their option-B rewrites (Amendment 1). The step test (ρ = 1 against 1 − ε with ε·src_total < 1) asserts V_set = ∅ on both sides and records per-seq sends and resends; it is owed with the engine change |
| C1: placement split | one placement law at every ρ (Section 5.7) | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G01). Before: the `place_symbol` law with the ρ_fate penalty at ρ = 1 and the best-goodput pick (`select_source_path`, `select_repair_path[_avoiding]`) below it, at four sites: the source send, the correction slot, the NACK resend and the repair margin. On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G01). Bounded by `rho1_debt_bounds::c01_placement_split_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C2: SACK release | O net of SACK-released seqs at every ρ (Section 6.3) | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G02). Before: release runs at ρ = 1 only; below it `released = ∅` and O over-counts the seqs received above the frontier (the safe side, ADR-0084 question 8). On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G02). Bounded by `rho1_debt_bounds::c02_sack_release_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C3: multipath hole law | per-flight suppression at every ρ (Section 7.1) | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G03). Before: `recov_mp` is armed at ρ = 1 only; below it the global clock re-fires. On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G03). Bounded by `rho1_debt_bounds::c03_recov_mp_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C4: single-path hole law | as C3 at N = 1 | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G04). Before: `recov_sp` (gate default off) is armed at ρ = 1 only. On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G04). Bounded by `rho1_debt_bounds::c04_recov_sp_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C5: emission batching scope | batching wherever the intake pause bounds the burst | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger S09). Before: `emit_batch_on` requires ρ = 1 and, separately, not Realtime packing (the hint debt of ledger S09). On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger S09). Bounded by `rho1_debt_bounds::c05_emit_batch_scope_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C6: receiver request arms | a request law defined at every ρ (Section 7.6) | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G06). Before: the receiver arms (A)/(B) and the sender's `request_arm` exist at ρ = 1 only (gates default off). On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G06). Bounded by `rho1_debt_bounds::c06_request_arms_step_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C7: Copa plain feed | delivery attribution at every ρ | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G07). Before: the opt-in feed runs on the plain in-order ρ = 1 path only; below it a give-up advance would be credited as delivery. On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G07). Bounded by `rho1_debt_bounds::c07_copa_plain_feed_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C8: object corners at ρ < 1 | each corner defined at every ρ | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G08). Before: out-of-order, coded-only, generation and systematic are refused at config time below ρ = 1 (`config::check_window_rho`, allowlisted in the deny test; the redundant runtime conjuncts are deleted). Generation is ρ-inert (no store, no per-seq ARQ); coded-only would arm the shed; the out-of-order frontier needs the floor (ledger G08). Bounded by `rho1_debt_bounds::c08_corner_refusal_is_config_only` (owed): refused at 0.99, accepted at 1, and no runtime reader |
| C9: receiver give-up at ρ → 1⁻ | a receiver budget `(1 − ρ)·frontier` that passes nothing at ρ = 1 by formula (not derived; ADR-0084 question 5) | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G09). Before: the reorder buffer never passes a hole, never force-drains and never expires at ρ = 1, and below it passes on its ε̂_recv budget, its hold expiry and its capacity force-drain: a step that ADR-0084 keeps. The step test's receiver observables (passes, G_rx) are record-only. On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G09). Bounded by `rho1_debt_bounds::c09_reorder_buffer_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C10: delivery on a full consumer channel | a drop is an abandonment within 1 − ρ, else a hold | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G10). Before: ρ = 1 holds, ρ < 1 drops, and the drop is not counted in G_rx. On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G10). Bounded by `rho1_debt_bounds::c10_delivery_drop_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C11: receiver shed hold arm | the hold `b(δ)·SRTT` within the receiver's budget at every ρ | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G11). Before: `recv_shed_on` is armed below ρ = 1 only, with `SRTT/2` (the row "receiver shed hold"). On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G11). Bounded by `rho1_debt_bounds::c11_receiver_shed_hold_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| C12: receiver hole timer | the refresh at every ρ, the expiry inside C9's budget | **retired (ADR-0098 change (b), 2026-12-27):** the ρ < 1 seat is deleted, so only the ρ = 1 arm exists and nothing selects it; no bit, no step, nothing left to bound (ledger G12). Before: at ρ = 1 the timer re-advertises the gap at `hole_nack_refresh`; below it the same timer is the hold expiry (give-up). On main the `reliable` flag selects it; after ADR-0084 Amendment 1 a mid-stack scaffolding bit `rho1_debt` (ρ ≥ 1) does until the site is rewritten (option B; nothing merges with a reader left) (ledger G12). Bounded by `rho1_debt_bounds::c12_hole_timer_steps_only_at_rho_1` (owed with the engine change): the arm at ρ = 1 against 0.99 and 0.97, and the step recorded at ρ = 1 against 1 − ε with ε·src_total < 1 |
| source bound | the intake pause at every ρ: `pause ⇔ O ≥ cap ∨ cwnd_full` (Section 6.1; ADR-0084 decision 3, engine change pending) | **the reliable conjunct is deleted (ADR-0098 change (b), 2026-12-27):** `tx_paused = store_len ≥ effective_store_cap` at every configuration. Before: `tx_paused = reliable && (store_len ≥ cap ∨ cwnd_full)` (`net/mod.rs:2477`, `run_window_sender`): the pooled cap, and with it the live-leg count N, reaches the source only at ρ = 1; below it the source has no outstanding bound. A ρ-selected branch counted in `rho_deny_list.rs`'s pinned ceiling for `run_window_sender`. So a dead leg's store cost (Section 5.12) is stated at ρ = 1 only |
| leg rejoin | a dead leg is attempted every T_a and revived by a verified Handshake read; the client ends after T_end with no arrival (Section 5.12; ADR-0085, Accepted) | built on branch `rejoin-build` (not yet merged to main): the owner serves one connection per generation, the dialling end attempts every T_a (2 s), the accepting end swaps a verified rejoin onto the leg, and the client ends T_end after its last arrival (`session_end`). Not yet guarded on the VM; tests `sim_rejoin` T1-T14 (`leg-liveness.md` §8.6) on Bulk; the off-Bulk and P1-P8 evidence is in `leg-rejoin-owner-loop.md` §5.2 and §7 |
| verdict floor | every verdict reaches the receiver (`WindowFloor`, Section 5.1) | not on main (wire v10): a shed or an eviction sends nothing, so a lost tail with nothing above it stalls the frontier (roadmap `rec-evict-blocker-unresolved`) |
| visualizer Bulk tail target | — | the wasm model interpolates to 0.05 at Bulk where the engine's t_tail is 10⁻³, and guards its rate mix with `if bulkness > 0` |
| reactive retransmit trigger in the wasm model | the NACK path: a named hole resent on packet- or time-threshold ripeness, once per SRTT (Section 7.1) | the model (`raptorpath-wasm/src/lib.rs`, slot priority 1) resends an oracle-lost symbol after one path `rtt_ticks` with probability P_lost of its original-send age. It never draws on the repair debt, so the model's proactive slots are already coded only. Bounded by `model_retransmit_is_reactive_and_bounded` (T4 of `docs/derivations/s06-delete-plan.md`, which lands with this row): ≤ 1 retransmit per lost symbol per `rtt_ticks`, and none of a recovered symbol. After the deletion P_lost's readers are this trigger, the visualizer's `p_lost` export, `raptorpath-math`'s bit pin, formula tests and `p_lost_combined`, and the test harnesses (`tests/common/gate_harness.rs`, `tests/gate_suite.rs`); no engine decision reads it |
| order hold H in the wasm model | the release rule of Section 3.8.1 per inner flow: `t_rel(p) = max(t_avail(p), min(F(s_p), t_rel(f_p, k_p − 1), t_det(f_p, k_p) + H))`, the floor term F with no second hold | the model (`raptorpath-wasm/src/consumer.rs`) holds one stream: every unit is its own seq of one flow, so the per-flow scope (another flow's gap does not hold a packet) is not modelled. It releases a hole at `min(t_detect + H, t_floor)` (`knobs::release_at`; the floor hold H_f is gone, it had no provenance). Bounded by `release_times_equal_the_paper_rule_at_one_flow`: on scripted arrivals and floor passes at H = 0, 0.02 s and ∞, every release time equals the Section 3.8.1 expression at one flow on the same tick grid |
| one-way estimate ô of the give-up law | ô_p = SRTT_p − RTprop_p/2 (Section 3.9), a real number | the engine's `net/giveup.rs` `one_way_us` computes it in µs with u64 `saturating_sub`, a clamp at 0. The model computes ô in f64 (`knobs::one_way_fwd`) and hands the core the nearest µs, which saturates at 0 the same way (Section 3.9 "The model"). The clamp binds iff SRTT_p < RTprop_p/2 (`srtt_measured` against the windowed minimum `min_rtt`). Its bound 0 is the floor of a one-way delay, but the engine has no bind gauge for it (recorded debt). In the model RTprop_p is the configured base and SRTT_p its believed srtt (the base plus the measured excess of the RTT samples, each taken at arrival plus the reverse delay), so the clamp does not bind on the model's inputs: `o_hat_at_every_verdict_is_at_least_half_rtprop` (`raptorpath-wasm`, step 7 of `docs/results/viz-lambda-scope.md`) asserts ô_p ≥ RTprop_p/2 at every model verdict and every first send, on the gate cells and the standing- and swinging-queue link cells |

The per-path loss feed's two laws (the row above). Tracker, per arriving
batch with per-path sequence `s` and `n` symbols, `h` the highest sequence
seen:

```text
  s > h:   E += (s − h)·n;  h = s          s ≤ h (late):   E += 0          always:   R += n
```

Carried credit, per `(e, r)` pair fed (`LossCredit`, both endpoints of the
sender's pair and, separately, the receiver's RX feed):

```text
  raw = e − r;   fed = max(0, raw − c);   c' = c − (raw − fed);   pair fed = (e, e − fed)
```

so Σfed = Σ(e − r) + c ≥ 0, with c bounded by the reorder depth. Bounded by
`s10_tracker_true_loss_plus_reorder_reads_exactly_the_true_loss`,
`s10_ack_merge_counter_delta_carries_the_late_arrival_credit` and
`loss_credit_law_anchor_points`. The reorder credit is exercised only by those
tests: the L1 cells never reorder (Section 9.1). Against the per-datagram
truth, the fed loss `plc` reads 0.95–1.03× on every run at c2, c3 and both c8
legs, on the binaries before and after this law (n = 3 each). At the c1 dual
it reads 0.89–1.41×, a few tens of datagrams per run that track the
receiver's kernel receive-buffer drops (`RcvbufErrors`), which reach no
engine counter.

**The local-drop law** (`docs/derivations/loss-feed-local-drops.md` §3, §4, §6).
A datagram takes its per-path sequence before the sender hands it to quinn,
and quinn's datagram queue evicts its oldest entry when a hand-off finds it
over capacity. The receiver's tracker then charges the evicted sequence as a
gap, so per path, cumulatively, over the sequences at or below the highest
seen,

```text
  E = R + L + D^c          ε = L / (E − D^c)
```

with `E`, `R` the tracker's counters, `L` the datagrams lost on the wire and
`D^c` the datagrams dropped before the wire whose sequence the receiver has
passed. Each symbol's provenance:

- `E`, `R`: measured, the receiver's `cum_expected`, `cum_received`.
- `D^c`: measured, the sender's drop log. The path's I/O owner (the only
  caller of `send_datagram` on its connection) keeps a mirror of the
  datagrams it believes quinn still queues, each tagged with its `path_seq`
  (control datagrams carry none). Before a hand-off that would take the
  mirror over quinn's capacity it reads quinn's free space (its occupancy,
  exact while not saturated) or, when that reads 0, quinn's transmitted
  DATAGRAM count, retires the transmitted front entries, and replays quinn's
  own rule (`while bytes > capacity: pop the front`); each popped data entry
  is logged as dropped, with its sequence. A rejected hand-off, a datagram
  the producer staged that never reached the owner, and the datagrams still
  queued when a rejoin replaces the connection (its queue is closed with it;
  the mirror first retires what that connection transmitted, then restarts
  empty against the new connection's count) are logged the same way. quinn's state is read before the hand-off and the eviction
  replayed only after quinn accepted it (quinn returns its errors before
  its eviction loop). The connection driver is a separate task and can
  transmit between the read and the hand-off; the replay then logs a
  transmitted datagram as dropped, and the next real eviction (which the
  now-short mirror does not see) cancels it in the count, shifting the
  logged sequences by one. So the count is exact up to `ldr` and the tags
  may shift by a few sequences per race. `ldr` is the net over-count found
  at a drain: when quinn's queue reads empty, the evictions logged so far
  must equal the datagrams quinn accepted minus those it transmitted, and
  the mirror is reset there.
- `L`: by the identity, given that every sequence at or below the highest
  seen was received, lost on the wire or dropped before it.

The `WindowAck` arm applies it per acknowledgement, after the shipped
late-arrival credit:

```text
  (e, r)    = credited delta of (cum_E, cum_R)               shipped, r ≤ e; release, ack and gauges read it
  released  = #{ s in the drop log : s < cum_E } ;  removed from the log
  m         = min(c_m + released, e − r) ;  c_m ← c_m + released − m
  estimator fed (e − m, r)
```

`s < cum_E` implies `s ≤ h` (the tracker counts each sequence at or below
the highest seen `h` once, so `cum_E ≤ h + 1`), and a dropped sequence never
arrives, so a released drop is a charged gap of this or an earlier delta:
each acknowledgement's fed loss is the wire loss of its delta, not only on
the cumulative. Summed, Σ fed loss = L + D_late + c_m + H_cr, where H_cr is the
reorder credit held (the credited pair sums to Σ(E − R) + H_cr, Section 2.6's
credit law), D_late ≤ the tracker's start-up offset (the first datagram is
counted as `received`, not `path_seq + 1`), and `c_m` grows only when a
released drop meets no missing slot (reorder at a drop, a false drop from
the replay's race, or the exception below). **Exception:** a sequence below
the first one the tracker sees is never charged, yet a drop of it is
released once `cum_E` exceeds it and is matched against a later real loss;
bounded by the drops below the first sequence seen (start-up only). The clamp `m ≤ e − r` keeps the fed loss
non-negative; its bind fraction is the gauge `ldm`. No δ, ρ or hint enters;
an empty log feeds the shipped pair bit for bit. Not applied: the per-batch
`Ack` arm (a lost `Ack` loses its charge, so there is no frontier to
release against) and `RWM_LOSS_SENT_TRUTH` (its `symbols_sent` is counted
before quinn and misses the uncharged recovery sends); both feed the drops
as loss and carry bounding tests.

Why the laws need ε and not `(L + D)/E`: at a full drop-oldest queue every
hand-off evicts one older datagram, so repair bought against `D` displaces
datagrams one for one instead of covering `D`, and feeding `D` closes a loop
(more repair, more eviction, higher ε̂). The loop is measured at c8
Realtime with the gate on: the slow leg carries only repair, the gate's
bound covers first sends only, the repair handed to that leg rises to about
three times what it transmits, the queue fills, and once it evicts the
leg's EWMA loss climbs from about 0.04 to 0.5–0.85 within a second while the
wire loses 4–6 %. After the law no estimator reads
`D`; the overload stays visible in the echo RTT's dwell term and in the
reactive repair the holes draw, and its proper reader is the hand-off
reserve (Section 6.8). Gauges, under `RWM_DIAG`, per path:
`ld<i>=<data drops>/<control drops>/<rejected>/<staged, never handed>`,
`ldu<i>=<unreleased>`, `ldm<i>=<binds>/<acks with a release> c_m=<carry>`,
`ldr<i>=<false drops found>`.

### 11.4 Related work

**Hybrid FEC-ARQ.** Mehrotra, Li and Huang [Mehrotra2010, Mehrotra2009]
solve lossless in-order streaming over a lossy channel with an MDP and find
that preempting data with FEC can reduce delay. This model derives a closed
form from the GE survival function instead of solving an MDP, carries burst
correlation in the margin, and addresses multipath and multiple classes.
Razavi et al. [Razavi2008] search joint FEC/ARQ parameters numerically under
GE.

**Feedback DoF accounting.** These are the nearest prior art to the
machine as a whole.

- *AC-RLNC.* Cohen, Malak, Bar Bracha and Médard [Cohen2020] (IEEE Trans.
  Commun. 68(7), 2020, arXiv:1905.02870) combine an a-priori FEC (m repairs
  after each RTT's worth of new packets) with an a-posteriori FB-FEC. FB-FEC
  repeats a coded packet unless the channel rate minus the DoF ratio
  `m_d/a_d` exceeds a threshold (`r − d > th` adds a new packet).
- *Multipath AC-RLNC.* Cohen, Thiran, Bar Bracha and Médard [Cohen2020mp]
  (arXiv:1910.13290; venue unverified) extend this to many paths. They estimate `md`/`ad` for unacknowledged packets from per-path
  rates and allocate by a bit-filling argmax.
- *FlEC.* Michel, Cohen, Malak, De Coninck, Médard and Bonaventure
  [Michel2023] (IEEE/ACM ToN 31(2), 2023, arXiv:2208.07741) build the rule
  into QUIC as `r̂ − md/ad < ds()`, plus an `FECPattern()` hook. Repair stays
  inside the congestion window. Bulk is SR-ARQ plus last-flight protection.

Section 4.13 writes their rule on the dial: ds = r(β) − l̂, derived rather
than chosen per use case. FlEC's bulk ds = −l̂ falls out as the β = 1,
χ = 0 corner. AC-RLNC's bit-filling is not imported (Section 5.7). Hairpin
[Meng2024] (Meng et al., NSDI 2024) differentiates redundancy per
retransmission round under a frame deadline, which is the ρ < 1 refinement
the ledger declares and does not derive. Tambur [Rudow2023] and the
streaming-code line are open loop; this machine shares that a-priori form
in Section 4.2. Tetrys (RFC 9407) is the IETF's sliding-window
elastic-encoding-window family, of which the unified decoder (Section 5.2)
is a member.

**Streaming codes.** Delay-constrained burst erasure correction
[Martinian2004] and its layered constructions [Badr2017, Fong2019,
Krishnan2020] give rate-optimal codes for a sliding-window proxy channel;
Tambur [Rudow2023] shows the gains transfer to videoconferencing. Analytical
bounds for streaming codes over GE [Vajha2020, Vajha2020b] and for random
linear streaming codes [RLC_GE2025] could replace simulation in verifying
P_fec. A two-layer streaming code was the Realtime machine of an earlier
release; the unified RLC span machine replaced it (Section 5.6).

**Coded transport and queueing.** Fork-join analysis [Nelson1988], coded
download as an order statistic [Joshi2014, Joshi2017] and resequencing
delay [Xia2003] ground the three decode predicates of Section 5.5. Cloud,
Leith and Médard [Cloud2014] show coded packets shrink in-order delivery
delay without abandoning ordering, the antecedent of Section 5.5's claim that
in-order delivery is not the aggregation bottleneck. CloudBurst [Zeng2021]
uses proactive multipath FEC for datacenter tail latency. FMTCP [Cui2015]
is the principal published fountain-coded multipath TCP; its decode-on-total
construction measured refuted on this stack (Section 10).

**Multipath scheduling and buffers.** MPTCP's minRTT scheduler, BLEST
[Ferlin2016], ECF [Lim2017] and DAPS [Sarwar2013, Kuhn2014] address
head-of-line blocking under path heterogeneity; the MPTCP buffer lineage
[RFC6182, RFC8684, Raiciu2012] sizes receive buffers with RTT_max outside
the sum. The per-path difference form `Σ bwᵢ·(RTT_max − RTTᵢ)` used for the
resequencing span term of the three-term cap (Section 10) does not appear in
these sources and is this work's decomposition. Eppen's risk-pooling result [Eppen1979] predicts that a pooled
store beats per-path accounts by an amount that shrinks as demand
correlation rises; on this machine the ordering holds (drain correlation
−0.81 at c7, +0.61 at c8, p = 0.009), but the per-path demands are
endogenous to the pool, so the verdict is partial.

**Congestion control and queues.** BBR [Cardwell2016] and Copa [Copa2018]
anchor the substrate choice; CoDel [RFC8289] supplies the derived
standing-queue setpoint of Section 6.1; RACK-TLP [RFC8985] and QUIC loss
detection [RFC9002] supply the per-path thresholds of Section 7.1 and the
spurious-recovery budget against which the refresh clamp was measured.

**Control structure.** Copa's δ-priced delay loop runs inside the pool's
δ-priced cap, itself a delay budget: two delay-regulating loops nested on the
same path delay. The control literature supplies the constraint the
networking literature has not applied to this topology — time-scale
separation of a factor of five or more between cascaded loops
[Skogestad2005], closed-loop time constants bounded by R₀/2 in AQM-TCP loops
[Hollot2002] — and an outer adaptation loop driving the inner congestion loop
into a downward spiral has been measured in video streaming [Huang2012]. No
stability analysis of the nested topology was found; the separation holds on
this machine but has never been stated as a requirement, and the cap's clamps
are exactly the nonlinearity a linear cascade argument does not cover.

**Literature cross-check.** The engine's load-bearing formulas were checked
term by term against their published counterparts by direct text extraction
of primary sources: six of ten have exact counterparts; RFC 9002's 9/8 is an
empirical recommendation, not a derivation; the pool's former gain of 2.0
appears in no primary BBR source; and the span decomposition
`Σ bwᵢ·(RTT_max − RTTᵢ)` appears in no publication.

**Sequential detection.** Wald's sequential probability ratio test
[Wald1948], Lorden's minimax detection delay [Lorden1971] and the optimality
of CUSUM [Moustakides1986] characterise the recovery decision (Section 7.2).
No published application of sequential detection to transport loss recovery
was found; RACK's 1/16 spurious-recovery budget is a false-alarm rate chosen
by hand.

**Channel models.** Gilbert [Gilbert1960] and Elliott [Elliott1963]. The
water-filling principle [Gallager1968] reappears as the taper's allocation of
correction density in time and as the placement law's fixed point.

### 11.5 What this model contributes

| aspect | prior work | this model |
|---|---|---|
| FEC/ARQ balance | MDP or heuristic search | closed form from GE parameters and a tail target, corrected by the measured window-mass tail |
| protocol classes | separate modes and knobs | one δ dial; hints are named points |
| decoder | per-mode decoders | one global incremental RREF |
| multipath buffer | RTT_max · Σ bw | `(1 + q(δ))·Σ bwᵢ·RTpropᵢ` with a cited setpoint |
| recovery timing | hand-set RTT multiples | one sequential test; a derived domain and value bound for waiting |

### 11.6 References

**Channel models**

- [Gilbert1960] E. N. Gilbert, "Capacity of a burst-noise channel," *Bell
  System Technical Journal* 39, pp. 1253–1265, 1960.
- [Elliott1963] E. O. Elliott, "Estimates of error rates for codes on
  burst-noise channels," *Bell System Technical Journal* 42,
  pp. 1977–1997, 1963.
- [Winstein2013] K. Winstein, A. Sivaraman, H. Balakrishnan, "Stochastic
  forecasts achieve high throughput and low delay over cellular networks,"
  NSDI 2013.

**Estimation and detection**

- [Adams2007] R. P. Adams, D. J. C. MacKay, "Bayesian Online Changepoint
  Detection," arXiv:0710.3742, 2007.
- [Wald1948] A. Wald, J. Wolfowitz, "Optimum character of the sequential
  probability ratio test," *Annals of Mathematical Statistics* 19(3),
  pp. 326–339, 1948.
- [Lorden1971] G. Lorden, "Procedures for reacting to a change in
  distribution," *Annals of Mathematical Statistics* 42(6),
  pp. 1897–1908, 1971.
- [Moustakides1986] G. V. Moustakides, "Optimal stopping times for detecting
  changes in distributions," *Annals of Statistics* 14(4),
  pp. 1379–1387, 1986.
- [McFadden1974] D. McFadden, "Conditional logit analysis of qualitative
  choice behavior," in *Frontiers in Econometrics*, Academic Press, 1974.
- [vonNeumann1941] J. von Neumann, R. H. Kent, H. R. Bellinson, B. I. Hart,
  "The mean square successive difference," *Annals of Mathematical
  Statistics* 12(2), pp. 153–162, 1941.
- [Allan1966] D. W. Allan, "Statistics of atomic frequency standards,"
  *Proceedings of the IEEE* 54(2), pp. 221–230, 1966.
- [RFC3550] H. Schulzrinne et al., "RTP: A Transport Protocol for Real-Time
  Applications," RFC 3550, 2003.
- [RFC6298] V. Paxson, M. Allman, J. Chu, M. Sargent, "Computing TCP's
  Retransmission Timer," RFC 6298, 2011.
- [Abramowitz1964] M. Abramowitz, I. A. Stegun, *Handbook of Mathematical
  Functions*, National Bureau of Standards, 1964.

**FEC codes**

- [RFC6330] M. Luby et al., "RaptorQ Forward Error Correction Scheme,"
  RFC 6330, 2011.
- [RFC8681] V. Roca, B. Teibi, "Sliding Window Random Linear Code (RLC)
  Forward Erasure Correction (FEC) Schemes," RFC 8681, 2020.

**Streaming codes**

- [Martinian2004] E. Martinian, C.-E. W. Sundberg, "Burst erasure correction
  codes with low decoding delay," *IEEE Trans. Information Theory*, 2004.
- [Badr2017] A. Badr, P. Patil, A. Khisti, W.-T. Tan, J. Apostolopoulos,
  "Layered constructions for low-delay streaming codes," *IEEE Trans.
  Information Theory*, 2017, arXiv:1308.3827.
- [Fong2019] S. L. Fong, A. Khisti, B. Li, W.-T. Tan, X. Zhu,
  J. Apostolopoulos, "Optimal streaming codes for channels with burst and
  arbitrary erasures," *IEEE Trans. Information Theory* 65(7), 2019,
  arXiv:1801.04241.
- [Krishnan2020] M. N. Krishnan, V. Ramkumar, M. Vajha, P. V. Kumar, "Simple
  streaming codes for reliable, low-latency communication," *IEEE
  Communications Letters* 24(2), 2020.
- [Rudow2023] M. Rudow et al., "Tambur: Efficient loss recovery for
  videoconferencing via streaming codes," NSDI 2023.
- [Vajha2020] M. Vajha, V. Ramkumar, M. Jhamtani, P. V. Kumar, "On the
  performance analysis of streaming codes over the Gilbert-Elliott
  channel," ITW 2021, arXiv:2005.06921.
- [Vajha2020b] M. Vajha, V. Ramkumar, P. V. Kumar, "On sliding window
  approximation of Gilbert-Elliott channel for delay constrained setting,"
  arXiv:2005.06914, 2020.
- [RLC_GE2025] "On the analysis of random linear streaming codes in
  stochastic channels," arXiv:2509.01894, 2025.

**Feedback DoF accounting**

- [Cohen2020] A. Cohen, D. Malak, V. Bar Bracha, M. Médard, "Adaptive causal
  network coding with feedback," *IEEE Trans. Communications* 68(7), 2020,
  arXiv:1905.02870.
- [Cohen2020mp] A. Cohen, G. Thiran, V. Bar Bracha, M. Médard, "Adaptive
  causal network coding with feedback for multipath multi-hop
  communications," arXiv:1910.13290, 2019 (venue and year of the journal
  version unverified).
- [Michel2023] F. Michel, A. Cohen, D. Malak, Q. De Coninck, M. Médard,
  O. Bonaventure, "FlEC: Enhancing QUIC with flexible loss recovery,"
  *IEEE/ACM Trans. Networking* 31(2), 2023, arXiv:2208.07741.
- [Meng2024] Z. Meng et al., "Hairpin: Rethinking packet loss recovery in
  edge-based interactive video streaming," NSDI 2024.

**Multipath, scheduling and queueing**

- [Sarwar2013] G. Sarwar, R. Boreli, E. Lochin, A. Mifdaoui, G. Smith,
  "Mitigating receiver's buffer blocking by delay aware packet scheduling
  in multipath data transfer," IEEE WAINA (PAMS), 2013.
- [Kuhn2014] N. Kuhn, E. Lochin, A. Mifdaoui, G. Sarwar, O. Mehani,
  R. Boreli, "DAPS: Intelligent delay-aware packet scheduling for multipath
  transport," IEEE ICC, 2014.
- [Ferlin2016] S. Ferlin, Ö. Alay, O. Mehani, R. Boreli, "BLEST: Blocking
  estimation-based MPTCP scheduler for heterogeneous networks," IFIP
  Networking, 2016.
- [Lim2017] Y. Lim, E. M. Nahum, D. Towsley, R. J. Gibbens, "ECF: An MPTCP
  path scheduler to manage heterogeneous paths," ACM CoNEXT, 2017.
- [Cui2015] Y. Cui, L. Wang, X. Wang, H. Wang, Y. Wang, "FMTCP: A fountain
  code-based multipath transmission control protocol," *IEEE/ACM Trans.
  Networking* 23(2), 2015.
- [RFC6182] A. Ford et al., "Architectural Guidelines for Multipath TCP
  Development," RFC 6182, 2011.
- [RFC8684] A. Ford et al., "TCP Extensions for Multipath Operation with
  Multiple Addresses," RFC 8684, 2020.
- [Raiciu2012] C. Raiciu et al., "How hard can it be? Designing and
  implementing a deployable multipath TCP," NSDI 2012.
- [Xia2003] Y. Xia, D. N. C. Tse, "Analysis on packet resequencing for
  reliable network protocols," IEEE INFOCOM, 2003.
- [Cloud2014] J. Cloud, D. Leith, M. Médard, "In-order delivery delay of
  transport layer coding," arXiv:1408.1440, 2014.
- [Nelson1988] R. Nelson, A. N. Tantawi, "Approximate analysis of fork/join
  synchronization in parallel queues," *IEEE Trans. Computers* 37(6),
  pp. 739–743, 1988.
- [Joshi2014] G. Joshi, Y. Liu, E. Soljanin, "On the delay-storage trade-off
  in content download from coded distributed storage systems," *IEEE JSAC*
  32(5), 2014.
- [Joshi2017] G. Joshi, E. Soljanin, G. W. Wornell, "Efficient redundancy
  techniques for latency reduction in cloud systems," *ACM ToMPECS* 2(2),
  2017.
- [Eppen1979] G. D. Eppen, "Effects of centralization on expected costs in a
  multi-location newsboy problem," *Management Science* 25(5),
  pp. 498–501, 1979.

**Hybrid FEC-ARQ and tail latency**

- [Mehrotra2010] S. Mehrotra, J. Li, Y. Huang, "Optimizing FEC transmission
  strategy for minimizing delay in lossless sequential streaming," *IEEE
  Trans. Multimedia*, 2010.
- [Mehrotra2009] S. Mehrotra, J. Li, "A hybrid FEC-ARQ protocol for
  low-delay lossless sequential data streaming," IEEE MMSP, 2009.
- [Razavi2008] R. Razavi et al., "Performance evaluation of joint FEC and ARQ
  optimization heuristic algorithms under Gilbert-Elliot wireless channel,"
  IEEE CCNC, 2008.
- [Zeng2021] G. Zeng, L. Chen, B. Yi, K. Chen, "Optimizing tail latency in
  commodity datacenters using forward error correction,"
  arXiv:2110.15157, 2021.

**Congestion control, queues and loss recovery**

- [Jacobson1988] V. Jacobson, M. J. Karels, "Congestion avoidance and
  control," ACM SIGCOMM, 1988.
- [Copa2018] V. Arun, H. Balakrishnan, "Copa: Practical delay-based
  congestion control for the Internet," NSDI 2018.
- [Cardwell2016] N. Cardwell, Y. Cheng, C. S. Gunn, S. H. Yeganeh,
  V. Jacobson, "BBR: Congestion-based congestion control," *ACM Queue*
  14(5), 2016.
- [Hollot2002] C. V. Hollot, V. Misra, D. Towsley, W. Gong, "Analysis and
  design of controllers for AQM routers supporting TCP flows," *IEEE Trans.
  Automatic Control* 47(6), 2002.
- [Skogestad2005] S. Skogestad, I. Postlethwaite, *Multivariable Feedback
  Control: Analysis and Design*, 2nd ed., Wiley, 2005.
- [Huang2012] T.-Y. Huang, N. Handigol, B. Heller, N. McKeown, R. Johari,
  "Confused, timid, and unstable: picking a video streaming rate is hard,"
  ACM IMC, 2012.
- [Kleinrock1975] L. Kleinrock, *Queueing Systems, Volume 1: Theory*, Wiley,
  1975 (the busy period: from an arrival to an empty system).
- [Kleinrock1979] L. Kleinrock, "Power and deterministic rules of thumb for
  probabilistic problems in computer communications," ICC 1979 (power as
  throughput^α / delay; its maximum at the knee).
- [Ariyur2003] K. B. Ariyur, M. Krstić, *Real-Time Optimization by
  Extremum-Seeking Control*, Wiley, 2003 (dither-based gradient
  estimation of a static map).
- [RFC8289] K. Nichols, V. Jacobson, A. McGregor, J. Iyengar, "Controlled
  Delay Active Queue Management," RFC 8289, 2018.
- [Kesten1958] H. Kesten, "Accelerated stochastic approximation," Ann.
  Math. Statist. 29(1), 1958 (step decay on sign changes of successive
  increments).
- [Allan1966] D. W. Allan, "Statistics of atomic frequency standards,"
  Proc. IEEE 54(2), 1966 (variance of successive differences of window
  means as a function of the window; its slope separates white from red
  noise).
- [RFC9040] J. Touch, M. Welzl, S. Islam, "TCP Control Block
  Interdependence," RFC 9040, 2021 (temporal sharing of path state across
  connections).
- [RFC8985] Y. Cheng, N. Cardwell, N. Dukkipati, P. Jha, "The RACK-TLP Loss
  Detection Algorithm for TCP," RFC 8985, 2021.
- [RFC9002] J. Iyengar, I. Swett, "QUIC Loss Detection and Congestion
  Control," RFC 9002, 2021.
- [RFC6928] J. Chu, N. Dukkipati, Y. Cheng, M. Mathis, "Increasing TCP's
  Initial Window," RFC 6928, 2013.
- [RFC2018] M. Mathis, J. Mahdavi, S. Floyd, A. Romanow, "TCP Selective
  Acknowledgment Options," RFC 2018, 1996.
- [RFC3168] K. Ramakrishnan, S. Floyd, D. Black, "The Addition of Explicit
  Congestion Notification (ECN) to IP," RFC 3168, 2001.

**Information theory**

- [Shannon1948] C. E. Shannon, "A mathematical theory of communication,"
  *Bell System Technical Journal* 27, 1948.
- [Gallager1968] R. G. Gallager, *Information Theory and Reliable
  Communication*, Wiley, 1968.

---

## Appendix A: Key Formulas

Each formula names the section that states it and the function that
implements it. "—" means the law is a model statement not implemented in the
engine.

### A.1 Channel and estimation (Section 2)

```text
   ε  =  p_gb/(p_gb+p_bg) ,   B = 1/p_bg ,   P(L_b ≥ t) = (1−p_bg)^(t−1)
   σ²_burst  =  1 + 2(1−p_gb−p_bg)/(p_gb+p_bg)                          burst_variance_factor
   Var_GE(K)  =  W·ε·(1−ε)·σ²_burst
```

### A.2 Recovery (Section 3)

```text
   t_fec      =  m·(1+r) / (r·(1−ε)) · t_sym
   P_lost(t)  =  ε / [ε + (1−ε)·(1 − Φ((t − SRTT)/RTTVAR))]            p_lost
   τ(t)       =  r·p_bg·(1−p_bg)^t                                            TaperFunction
   P_arq      =  1 − (1 − ρ) / (ε·(1 − P_fec))
   ε_codec,eff  =  ε_codec·(1 − (1−ε)^W)
```

P_lost is the single-send posterior; no slot rule reads it. Proactive slots are
coded and retransmission is reactive only (Section 3.2, ADR-0079).

### A.3 The rate law (Section 4)

```text
   δ(hint)   =  δ_auto/ζ(hint) ,   δ_auto = 0.5 ,   ζ ∈ {0.01, 1, 100}   net::delta_price
   t_tail    =  clamp(base·δ_auto/δ, 10⁻⁹, 0.1) ,   base = 10⁻⁵         FecRateController::new_with_toggles

   P_fec(r)  =  Φ( √W·(r(1−ε) − ε) / √(ε(1−ε)(r + σ²_burst)) )
   r*        =  max(0, ε̂/(1−ε̂) + Φ⁻¹(1 − t/ε̂)·√(ε̂·σ²_burst/(W(1−ε̂))))  compute_r_star_with_z

   r*_mass   =  min{ r ∈ [0,2] : (1−f)·T_lo(R) + f·T_hi(R) ≤ t/ε̂ } ,  S_m(x) = θ^(x^k)   r_star_mass
   r_burst   =  (B̂/T_rtt)·(1 − t/ε̂)⁺
   r         =  clamp( soft_sat( max(r_core, r_burst, r_mass), r_sat ), 0, r_max )   controller_rate

   t_eff,bulk  =  ε̂ + (0.05 − ε̂)·χ
   χ(T_rem)    =  Φ̄((T_rem − 1.5·SRTT)/σ_arq) ,   σ_arq = max(4·RTTVAR, SRTT/4)   completion_exposure

   β(δ)      =  clamp( (log₁₀0.5 − log₁₀δ)/(log₁₀0.5 − log₁₀0.005), 0, 1 )   bulkness_of_delta
   r(β)      =  (1 − β)·r_anchor + β·r_late-is-fine                        compute_repair_rate
   |r(β(δ)) − r_bulk|  ≤  (1 − β(δ))·r_max

   W*        =  clamp(W_over, min(W_bur, W_lat), W_lat) → [16, 512]         derive_window
   W_over = z²σ²(1−ε)/(εα²) ,  W_lat = budget·rate ,  W_bur = ((σ²+1)/2)/(ε(1−ε))

   ρ < 1:   r  =  A·(1 − (1−p_bg)^(T_cut+1))/p_bg ;   t = ε(1 − P_fec)·P_arq/ρ          —
   r*_unified  =  max_{i∈E} [ εᵢ/(1−εᵢ) + z_{tᵢ/εᵢ}·√(εᵢσ²ᵢ/(W(1−εᵢ))) ] ,  E = {i : dᵢ − d_min ≤ H_r}   —
   α^{3/2}(1 − α)^{1/2}  ≤  p·σ·G(u)/(2·ν·D_arq·(1 − ε̂)) ,  G(u) = √(2π)e^{u/2}/√u   —

   L_pro(r; δ, χ)  =  r + δ·χ·ε̂·(1 − P_fec(r))·D_arq/d                      —
   interior r* > 0  ⇔  δ·χ ≥ δ_exit = √(2π)·S·d/(ε̂·D_arq) ,  S = √(ε̂σ²/(W(1−ε̂)))   —
```

### A.4 The span machine and placement (Section 5)

```text
   b(δ)   =  clamp( 2^(−½·log₁₀(δ/δ_auto)), ½, 2 )                         span_horizon_b
   D(δ)   =  min( b(δ)·RTprop, 2·RTprop )                                   shed_deadline_us (engine: EWMA RTT, Section 11.3)
   A*     =  clamp( ⌈rate·D⌉, 1, W )                                        emit_source
   M*     =  clamp( ⌈rate·2·RTprop/A*_q⌉ + 1, 2, 32 )                        gen_pipe_depth
   Δ      =  clamp( ⌈rate·J⌉, 1, 64 )                                       emit_source
   repair span  =  [F, F + A*) ,   F + A* ≤ sent − Δ

   shed  ⇔  age > D(δ)  ∧  G_rx + |{v ∈ V_set : v ≥ F}| + 1 ≤ (1 − ρ)·src_total   shed_allowed (ADR-0084; main: shed_total against ε̂·(1 − P_fec(r, A*)))
   F_v   =  min{ s ≥ F : s ∉ V_set } ,   F_rx = max over paths of the floors received   WindowFloor, wire v11 (ADR-0084, pending)
   verdict(s) ⇒ one copy of s + F_v (FORCED: F_v alone)                           ADR-0084 Amendment 2, pending
   (F, G_rx) from the ack with the greatest next_expected (tie: larger G_rx)      ADR-0084 Amendment 2, pending

   W_mp  ≳  Σᵢ gᵢ·(RTT_max + t_slack)                                      —
   deficit = Σ_{unacked s} ε_path(s) ;  cross-path r = ε_A/(1 − ε_B)        (analytic only)

   P(i) ∝ exp(−(c_i − c_min)/T_p) ,   T_p = 0.15                               place_probs_with_temperature
   c_i  =  (E_i − min(S, 9/8·srtt_i))⁺/ref + w_bw(δ)·r_i + w_div·fate_i      place_costs
   E_i  =  (in_flight_i/cwnd_i)·srtt_i + srtt_i/2 + ε_i·srtt_i
   w_bw(δ)  =  clamp( ½ − ¼·log₁₀(δ/δ_auto), 0, 1 )                          SchedulingWeights::from_delta
   X_i  =  [δ·s_i + κ·(s_i − H_s)⁺]/ref ,  s_i = [(now + E_i) − F̂]⁺           RWM_PLACE_HOL (removed; tag archive/RWM_PLACE_HOL)
   T_p    =  (√6/π)·σ̂_e/ref                                                   RWM_PLACE_T_DERIVED (removed; tag archive/RWM_PLACE_T_DERIVED)
```

### A.5 Flow control (Section 6)

```text
   cap (N ≥ 1)  =  clamp( (1 + q(δ))·Σ_{i∈live} bwᵢ·RTpropᵢ, 10, N·2048 )     pooled_store_cap (ADR-0072)
   q(δ)         =  0.05 + 0.05·(b(δ) − ½)/1.5  =  (b(δ) + 1)/30             codel_setpoint_q
   (RWM_STORE_PATHS=0, any N: clamp( 2.0·Σ bwᵢ·RTpropᵢ, 10, 1024 ), boot 128; the shipped engine at N = 1 before ADR-0072)
   store_len    =  retained − released                                      store_gate_released
   released     =  min(|S|, max(|M|, |S∩[0,F)| + (A − ((s_max+1−F) − |S∩[F,s_max]|))⁺))   (F, A) = newest (next_expected, received_above)
   stall(δ, ρ)  =  (1 − ρ)·D(δ) + ρ·(9/8·SRTT + SRTT)                        contract_stall_s
   pause        ⇔  (s_max + 1 − F − |released|) ≥ cap  ∨  cwnd_full   (every ρ)   ADR-0084, pending; main: store_len ≥ cap ∨ cwnd_full, at ρ = 1 only
   burst b      =  emit_burst   (every N; no path-count input; RWM_EMIT_BATCH, on)  emit_burst_bound
   β_g,i          =  1.25·cwnd_i/srtt_i · (τ̂_o + ℓ̂_o + τ̂_p + ℓ̂_p)/s_i ;  hand a first send ⇔ B_i < β_g,i ;  spare_i = 0 if path i refused a first send in the last completed turn, else +∞ ;  spare = max_i spare_i   (Section 6.8, proposed)  —
```

### A.6 The recovery decision (Section 7)

```text
   time threshold    age(f) ≥ max(9/8·max(SRTT_p, EWMA_p), 10 ms)          mp_time_threshold_split
   packet threshold  #{q ∈ D : path(q) = p, q > m_f} ≥ 3                    MP_PACKET_THRESHOLD, mp_packet_threshold_fires
                     f = live flight on path p, m_f = highest source seq emitted at f's send (original: m_f = seq)
                     D = ∪ SACK ranges of every dequeued report (full extent, by membership), less seqs resent when first folded   mp_ingest_evidence
   cooldown          none under the per-path law; N = 1 arms: now − t_resend ≥ max(SRTT_pool, 10 ms) (C04 debt)
   snapshot order    judge(R) ⇔ V_snap(R) ≥ V_snap* ,  V_snap = (next_expected, received_above) lex  snapver_judges
   refresh           (2·SRTT).clamp(25 ms, 100 ms)                          hole_nack_refresh

   Λ(ℓ) = 1/S(ℓ) ;   declare loss  ⇔  ℓ ≥ F_late⁻¹(1 − α)                         —

   R(T_l) = π₀·S(T_l)·w + π₁·P_arq·δ·(T_l + d)/d + π₁·P_arq·Φ(T_l)                  —
   Φ(T_l) = g·κ·(T_l + d − H_s)⁺/T_pay ,   H_s = (m − 1)·RTprop_w                    —
   T_l* ∈ [0, min((H_s − d)⁺, F_late⁻¹(q_d))] ,  value(T_l*) − value(0) ≤ R_frac·π₀·F_late((H_s − d)⁺)   —

   W(α)  = SRTT + k(α)·σ                                                  refuted, removed (Section 10)
   σ̂_Δ(τ) = median |rtt(tᵢ) − rtt(t_{j(i)})| ,  τ ≤ tᵢ − t_{j(i)} ≤ 2τ ,  τ = RTprop   —
   W_q(α) = X_(N−K+1) ,  N = max(⌈K/α⌉, 2K) ,  K = 10                       qnative_window_n
   hold-down level  s(q*) = w·π₀·d/(δ·(1 − π₀)·P_arq)                        RWM_HOLDDOWN_Q (removed; tag archive/RWM_HOLDDOWN_Q)

   L(α) = ν·α·(1 + h/T_pay) + δ·owed·k(α)·σ/d + λ_ov·owed·max(0, k(α)σ − D(δ))/D(δ)   —
   k(α) = √((1 − α)/α) ,   owed = max(0, ε̂·(1 − P_fec) − (1 − ρ))

   ℓ* = min{ℓ : w·π₀·f(ℓ) ≤ π₁·P_arq·δ/d} ∧ (H_s − d)⁺ ,   α = S(ℓ*)           net/late.rs
   receiver form:  request ⇔ ρ̂_heal(ℓ) ≤ c/(1 + c) ,  c = δ/δ_auto          request_bar
   REQUEST = (a, m, k) ,  m = clamp(⌈ln 2/(−ln π̂₀)⌉, 1, A*) ,  k = holes − pivots   request_m
```

### A.7 Congestion control (Section 8)

```text
   Copa utility       U = log(throughput) − δ·log(delay) ;  queue* = 1/δ packets
   with delivery      U = ln g − δ·ln d̄ + λ·ln σ_dlv   (Section 3.9; d̄ the arithmetic mean)
   wire-mode update   direction = (cwnd/SRTT ≤ 1/(δ·d_q)) ,  step = v/δ
   coupling cap       cwnd ≤ BDP + 2/δ
   BtlBw anchor       cwnd += max(2, 0.25·(BtlBw·RTprop − cwnd)) ;  cwnd ≥ 0.85·BtlBw·RTprop
   legacy backoff     d_q > q(δ)·queue_floor + 2·max(jitter, win_jitter) ;  m_q = 1 + q(δ)
```
