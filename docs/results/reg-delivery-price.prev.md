DRAFT, NOT FROZEN, NOT LAUNCHED (2026-12-25). The coordinator freezes it before the first scored row and writes later notes in a marked addendum.

# Registration (draft): the delivery price λ swept at the Realtime point on the content row (ADR-0098, route step 4)

**What this measures.** It does not merge anything. It gives the owner the measured curve from which Realtime's λ is
declared (ADR-0098 decision 3): content delivered share, content delay and the inner-TCP download's goodput against λ,
with the give-up share read from the engine's own λ*(s) (paper §3.9). It is one change, the λ dial at Realtime, sampled
at three values from one binary; no arm moves anything but λ.

## 1. Arms and binary

- **One binary for every arm:** github branch `delivery-price` at launch (head after its CI is green), built per RUNBOOK
  §3 (`--release --locked`, fresh target dir), sha256 per VM in §8. It contains ADR-0096 (per-flow order), ADR-0097
  (Realtime H = 0) and ADR-0098 (λ, every named point ∞). If the ρ < 1 seat deletion (ADR-0098 change (b)) has merged by
  launch, the binary is the branch rebased on it and §8 says so. Every row runs at ρ = 1 (the Realtime default), where
  the seat is dormant, so a finite λ has one decider on this binary either way.
- **λ is set per arm by config file** (`delivery_price = <λ>` in a TOML passed with the global `--config` to both ends);
  both ends of a row run the same file.
  - **A: λ = ∞** (no `delivery_price` key: the named point).
  - **B0: λ = 0**, the formula's lower end (a resend is worth only its throughput, m_λ = 1 + 1/δ = 1.02).
  - **Bm: λ = λ_m**, the median of λ*(s) over every seq judged in the stage-0 rows of cell RT-H (§3), read from the tick-format
    `[GIVEUP-L]` lines (one per diag tick: `judged= gave_up= nan= neg= d_us= dbar_us= cls=p1>p2:kept|given;...`, each
    class's lists sorted and exact). The population is `judged` summed over the lines: `nan` (λ* undefined, resent) and
    `neg` (λ* < 0, given up at no λ of [0, ∞]) count as entries below every λ of the dial (never given up at any λ ≥ 0),
    and the per-class lists (kept and given-up together; on A rows all kept) supply the exact λ* values. λ_m is the λ
    that gives up half of them: the median of that multiset. If `nan + neg` is half or more of `judged`, λ_m does not
    exist (no λ ≥ 0 gives up half) and the session goes to the coordinator; no value is substituted. It is read by that rule, written in the addendum, and frozen
    before the first scored row. Rule provenance: λ_m is a sample point of the curve, not a threshold; no clause is
    judged against it. On the unqueued paths every λ inside one band is the same arm (ledger C14, DEGENERATE), so the
    point that matters is which band λ_m falls in, and the median falls inside the populated range by construction.
    Predicted from geometry: λ_m in [60, 175] (§5 P1).
- **Arm witness, every row (VOID otherwise; not scored, not re-run).** Server and client logs carry
  `[DPRICE] lambda=inf` (A), `lambda=0` (B0) or `lambda=<λ_m>` (Bm), and `[ORDER] hold_s=0`. `ARM` in each pass dir records
  the arm and the binary's sha256 (hash only).
- **Row gate** (`content-row2/gate.py`, unchanged): `recv_reason=marker`, stop margin ≥ 4 s, UdpNoPorts 0, content.txt
  present.

## 2. Rig, rows and the preconditions

- **Rig.** `tools/soak/intake_rows.sh` from the binary's tree, forwarded topology, row **D4** (one inner TCP download,
  iperf3) plus `--content-udp 600` (200 B, paced, one-way), 120 s rows, `--diag 1` (needed: `[GIVEUP]`, `[GIVEUP-L]`,
  `[CTLD]`), `--hint realtime`, no rate limit. The content-row null rows, unchanged.
- **Links.** S = `--p0-rate 20mbit --p1-rate 10mbit` (standing queues: the content d_mean is 87.6 ms on null2 against
  47.5 ms on H, so S is the **queued** cell, where the cut age moves continuously with λ); H = `--p0-rate 100mbit
  --p1-rate 50mbit` (close to unqueued: band membership only). Both 20 / 40 ms one-way, loss 0.5 / 1 %.
- **Outage cell (reported).** Row **O1** (path 0 dark for 30 s from t = 40 s) on the S links with `--content-udp 600`:
  the outage stretches d_f(s) far beyond m_λ·d̄_f for every finite λ, so it shows the stale-resend cut that λ = ∞ cannot
  make. No null band exists for O1 with content, so it is reported, not scored.
- **The STOP row is the same row's inner TCP** (the D4 download, `ln_gp` of the content-row scorer; band measured on
  this row in content-null2). Its `retrans.txt` is read beside it. λ is tunnel-wide, so the download's own packets are
  given up too, and λ cannot see that the inner TCP will resend them (paper §3.9 Open): this row prices that.
- **Preconditions (each its own commit, none changes a binary):**
  1. `intake_rows.sh --config FILE`: passes the global `--config FILE` to both `run` invocations; without the option the
     rows are unchanged.
  2. A scorer for the B-arm clauses: reads `[DPRICE]`, the last `[GIVEUP]`/`[CTLD]` and every tick-format `[GIVEUP-L]` line of
     `server.log`/`client.log` (the data sender's side; `cls=` lists parsed per class, `nan` and `neg` kept as counts),
     prints per row `verdicts`, `floor_rx`, `floor_late`, the C2 check and the λ* list, and the stage-0 median λ_m
     (nan + neg + the sorted lists, as in section 1).
  3. `content_stream.py` scores the arithmetic mean d_mean (`ln_d_mean`, line 15 of the module on main): already true.
- **Copy and scrub** as `content-row.md` U3, plus every `[GIVEUP*]`, `[DPRICE]` and the last `[CTLD]` line of both logs;
  the grep for the VM user, host, IP and home must print 0.

## 3. Sessions (VM2: the content-row bands were measured there; RUNBOOK §0)

| session | cell | arms | passes (rotation A, B0, Bm / B0, Bm, A / Bm, A, B0) | rows | est. (205 s a row) | scored? |
|---|---|---|---|---|---|---|
| s0 | RT-H, RT-S | A only | 4 per cell | 8 | 0.5 h | stage 0, gauge only: λ*(s) and λ_m |
| s1a | RT-H | A, B0, Bm | 14 per arm | 42 | 2.4 h | yes (with s1b) |
| s1b | RT-H | A, B0, Bm | 14 per arm | 42 | 2.4 h | yes (with s1a) |
| s2 | RT-S | A, B0, Bm | 24 per arm | 72 | 4.1 h | yes |
| s3 | O1 on S | A, B0, Bm | 4 per arm | 12 | 0.7 h | reported |

- **n.** content-null2: RT-S 23 per arm, RT-H at least 27 (its delay band at 23 is above the 0.121 rail). RT-H is split
  over two sessions because 84 rows (17 200 s) exceed the driver's 16 000 s row limit; the rotation restarts in each.
- Each session ≤ 5 h, on-VM `timeout 17400`, a waiter, a VM-side until-loop; clean = every `rc=0`, `CHAIN-DONE`,
  `DRIVER-DONE`. λ_m is frozen in the addendum between s0 and s1a. VM idle before and after.

## 4. Clauses (per scored cell; B − A on arm means; bands = content-null2 band95 scaled band(23)·sqrt(23/n), or the
session's own band95 if wider)

| cell | ln_gp band | ln_d_mean band | sigma band | goodput rail | delay rail |
|---|---|---|---|---|---|
| RT-S (n 24) | 0.0121 | 0.0793 | 0.0004 | ln 0.95 = −0.0513 | ln 1.129 = +0.121 |
| RT-H (n 28) | 0.0401 | 0.1174 | 0.0003 | −0.0513 | +0.121 |

- **C0, arm witness** (§1). Failure: the row is VOID.
- **C1, the knob acts and nothing stalls (absolute, every row).**
  - A: `[GIVEUP]` verdicts 0, `floor_rx = 0`, `floor_late = 0`, `gave_up=0` on every `[GIVEUP-L]` tick line.
  - B0 and Bm: verdicts > 0 (`floor_rx` reported: proactive repair can decode a given-up seq before its floor
    arrives, so it may be 0 on a row); the row completes (gate) and the inner TCP's iperf
    reports its full duration.
  - A failure in an A row means λ = ∞ is not the identity; in a B row, that the knob did not act or the floor stalled.
    Either stops the session's scoring and goes to the coordinator.
- **C2, the law executes as derived (absolute, every B row).** Per row, over the `cls=` lists of all `[GIVEUP-L]` tick
  lines: max(kept) ≤ λ_arm < min(given-up) (paper §3.9: give up ⇔ λ < λ*(s); `nan` and `neg` seqs are resent and sit in
  no list), and per line `gave_up` equals the number of given-up entries. A single violation is a defect, not noise.
- **C3, STOP row (inner TCP):** Δ ln_gp > ln 0.95. Broken: **TRADE for the owner** (predicted broken at B0, §5 P4).
- **C4, delay rail (content):** Δ ln_d_mean < +0.121. Broken: TRADE.
- **No merge verdict.** The output is the curve for the owner, per cell: for λ ∈ {0, λ_m, ∞} the arm means and bands of
  content σ, `ln_d_mean`, `ln_gp` (content), inner-TCP `ln_gp` and retransmits, the verdict count and given-up share, with
  each B − A difference marked inside or outside its band.
- **The give-up curve, every value of λ at once.** From the A rows (λ = ∞, nothing given up) the empirical survival of
  λ*(s): the share of verdict-reaching seqs a value λ would give up is the share with λ*(s) > λ (`nan` and `neg` seqs in the
  denominator, never in the numerator). Printed per cell with the
  per-class split (original path, resend path) and its clusters (the bands of ledger C14), no tolerance constant.
- **Reported, not scored:** U = ln g − 50·ln d_mean + λ_eval·ln σ for each arm at λ_eval ∈ {0, λ_m} (the consistency
  check: if the law maximises the U it is derived from, at λ_eval = 0 arm B0 scores highest and at λ_eval = λ_m arm Bm
  does, within U's band; δ = 50 makes that band several units, so it resolves only large effects); `floor_late` (late
  fills: spurious judgments turned into give-ups, beside the RACK spurious count); the law-against-score divergence
  (the content flow's k-weighted `dbar_us` against the row's `d_mean`); `d_p50`, `lost`, `reorder`, late counts,
  `d_p95/p99`; the O1 cell's every metric and its verdicts during the outage.

## 5. Predictions (registered with their inputs)

Inputs: one-way 20 ms (p0) and 40 ms (p1) each way, the 2 : 1 split, content d̄_f ≈ 2/3·20 + 1/3·40 ≈ 27 ms plus the
content flow's small intake wait on H (H = 0 removes the order hold the null2 47.5 ms included); resends 0.35–0.57 % of
source symbols and `rtx_n` 0.16–0.29 % (`giveup-rule.md` §4, Realtime rows); null2 σ: RT-H 0.9996, RT-S 0.99945.

- **P1, λ* clusters (stage 0 and A rows, H).** A seq lost on path p and resent on p′ arrives at about RTT_p + gap + ô_p′:
  (0→0) 60, (0→1) 80, (1→0) 100, (1→1) 120 ms plus the gap, so one-flow λ* ≈ 50·(d/27 − 1) − 1 ≈ 60, 97, 134, 171.
  Placement's ρ_fate penalty sends most resends to the other path, so (0→1) and (1→0) dominate; λ_m predicted in
  [60, 175], most likely 95–135. On S the queues enter both d and d̄; clusters predicted broader, in [20, 300].
- **P2, content σ.** A: 0.9994–0.9997 (null2). B0: lower by the content share of given-up packets net of late fills,
  predicted 0.995–0.9993; Bm between A and B0. Outside the σ band at B0 on both cells.
- **P3, content delay.** Giving up at most ~0.5 % of packets that arrive at ~3·d̄ moves the mean by at most ~1 %:
  |Δ ln_d_mean| < 0.02 at both B arms on H, inside the band; on S up to ~0.05, inside the band. SAME on delay.
- **P4, inner TCP (STOP).** The tunnel now hands 0.1–0.5 % loss to the download; a loss-based inner TCP at an inner RTT
  of 60–90 ms is then held near MSS/(RTT·√p), a few Mbit/s, far below the S (30) and H (150 Mbit/s) links, unless FEC
  closes most of those holes first. Predicted: B0 Δ ln_gp ≪ ln 0.95 on both cells (rail broken: TRADE); Bm broken, by
  less. This is the price the owner declares λ against (`giveup-rule.md` §2.4: for content that resends, giving up is
  worse at every δ).
- **P5, no stall.** Every row completes; `floor_rx > 0` in most B rows; `floor_late` small (spurious judgments), not 0
  at N = 2.
- **P6, identity.** A rows: zero verdicts (λ = ∞), as on the host (`sim_preset_identity` byte-identical).
- **P7, O1 (reported).** During the 30 s cut A resends the burst of seqs stranded on path 0 (560–1 040 within 3 s on the
  stored rows); B0 and Bm give most of them up within m_λ·d̄_f of their hand-over, so the content's delay peak after the
  cut is lower and σ lower than A.

## 6. What is not tested here

- A both-path Realtime outage (no rig row), objects (perf, native API: λ = ∞ by hand-over kind, owner value), Auto and
  Bulk (λ = ∞, identity on the host), first copies and the unsent backlog (outside λ's scope), and the one-price forms of
  t_tail and w_bw (their own law changes).
- A finite λ at a mismatched peer: ADR-0098 decision 5 (a pre-ADR v13 peer ignores the floor); both ends run one binary.

## 7. Host evidence before launch

- **λ = ∞ identity** (branch `delivery-price`, code `422f3c85`): the 27 `sim_preset_identity` socket traces are
  byte-identical to the base `e3598de8` (order-hold + main notation), `dpdk/out-idB` against `dpdk/out-base`. The CI sim
  list (with `sim_delivery_price`), the default and test-seams suites pass in Docker (`dpdk/out-simjob2`, `dpdk/out-full2`;
  two rcvbuf lib tests fail only on the container's SO_RCVBUF cap).
- **Finite λ in the sim** (`sim_delivery_price`, seed 42, λ = 0, Realtime, ρ = 1): N = 1 at 10 % loss 560 give-ups, 241
  floors (125 repeats), 224 floors received, floor_late 0; N = 1 lost tail 596 give-ups, floor repeats arrive; N = 2
  asymmetric (20 ms and 40 ms legs, 2 % loss each) 1 292 give-ups, every one with `fast` or age ≥ its own path's
  threshold, floor_late 0. At 2.5 % loss FEC decoded every given-up seq before its floor arrived (the floor then moves
  nothing): expect `floor_rx` to be small on the VM's 0.5 / 1 % links, and C1 to rest on verdicts > 0.
- **Known pace limit:** a long lost tail is given up one seq per tail sweep (paper §3.9 Open), relevant to s3 (O1).
- **Floor chatter:** every ack below an owed floor repeats it on every path (2 156 floors for 1 292 give-ups at N = 2,
  about 20 B each); reported in `[GIVEUP] floor_rep`.

## 8. Binaries (filled at launch)

| VM | arms | commit | sha256 |
|---|---|---|---|
| VM2 | A, B0, Bm | | |
