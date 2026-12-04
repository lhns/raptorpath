# Where `bbr_rs` plus the hand-off gate spends its extra CPU per GB (post hoc, stored rows only)

**Status:** diagnosis, 2026-12-04. Stored VM rows and code only: no VM, no engine change, nothing rerun.
Every number is post hoc. Tags: [rows] read from stored rows by a committed script in
`gate-cpu-attribution/`, [code] read from the source, [inferred] reasoning on top of the two.

**Question.** Plans 69a, 69b and 69c read G (`bbr_rs` plus the gate) against B (main) at +3 to +9 % client CPU per
GB, and up to +11 % at c8 Bulk (`reg-handoff-gate.md` §18.1). The owner asked whether that price "must be
optimizable", and wants it removed once BBR is the default. Where does the extra CPU go, how much is the gate's and
how much `bbr_rs`'s, and which fixes remove it without changing a decision?

**Rows read** (per-row client, server and driver logs from each stage's `diag-ld.tgz`):
`hoff69/69a/g1` (G against B, 4 cells, n = 12 + 12), `69a/g2` (Z, the candidate binary with both arms off, against
B), `69b/k` (B, R4 = `bbr_rs` alone, G; n = 6), `69b/a`, `69b/rt`, `69b/l`, `69b/p`, `bbrrs69c/69c1/g3` (R4 and Z
against B), `69c1/d` (Realtime, B and Z with `RWM_DIAG` on and off), `69c2/c` (R4 against B, 5 GB c1) and
`hoff68v/rep68v` (a twin pair, for noise). Seats: B = main `3906ac6f`; G, R4 and Z = `gate-step2` `0522c480`.

**Code trees.** [code] tags cite main `80f855f1`. Its `io_owner.rs`, `hoff.rs`, `net/mod.rs` and `runtime_obs.rs`
equal the measured `0522c480`, and its `hoff_gate.rs` differs by one test-seam line. Where a fix already exists, the
tree is `gate-cpu-up` `84417565` (`reg-handoff-gate.md` §19 there).

**Contrasts are inside one stage only.** CPU is not comparable across stages (`bbr-scoring-audit.md` item 2).
Every row runs `RWM_DIAG=1` except 69c1 `d`'s off arms. Production runs it off, and no G row ran with it off.

## 0. Answer

1. **At c2 Bulk the whole price is the gate's; `bbr_rs` costs nothing measurable there.** G/B is +2.70 s/GB
   client (+8.1 %, 90 % interval [+2.06, +3.20]) and +2.71 s/GB server (+7.2 %). `bbr_rs` alone reads −0.09
   (G3) and −0.23 (K) client, and −0.31 [−0.89, +0.17] against Z on the same binary. Its controller bookkeeping
   is +62 ns per packet (`docs/l1-raw/bench69/bench.log`: 166.52 against 104.73 ns), about 0.05 s/GB [rows].
2. **The largest item is the owner's republish timer: about 55 % of the client's price and all of the server's.**
   The client takes 49 k timer wakes per GB and the server 61 k. A client wake costs about 30 µs, a server wake
   38–45 µs [rows, clean pairs].
   - The publish's three quinn calls are about 6 µs of a client wake [rows].
   - The rest is the park cycle and the owner's pass [inferred]. The `[THR]` split of thread CPU against unparked
     time does not settle it (§4).
   - So the price of an idle wake (34 % of client wakes, 64 % of server wakes, publishing nothing) lies between
     §19.4's 10–30 µs and about 24 µs [inferred].
3. **The rest of the client's price is the producer's gate work:** +0.81 s/GB at c2 (K, G/R4), about +3 µs per
   turn. Those are the per-send decision reads and checks, and 4 % more turns, since 35 % of bursts end at a closed
   gate [rows]. The candidate binary's `RWM_DIAG` counters add +0.2 to +0.8 s/GB on top (Z/B), with the arms off
   too [rows].
4. **At c8 the price splits.**
   - `bbr_rs` costs +1.0 s/GB (+2.6 %, against Z on the same binary) through behaviour, not bookkeeping. Turns are
     +5 %, owner hand-offs +18 % and datagrams per hand-off fall from 18.0 to 15.4 [rows].
   - The gate costs about +2.1 s/GB on the client through the same two items as at c2: 80 k timer wakes per GB,
     and the producer.
   - The server falls −8 s/GB because its reorder work collapses with the in-order delay.
   - The "+11 %" is stage K's c8 G/B. Its run is 11 % shorter, so the cell is not clean.
5. **Realtime is not a gate CPU problem, and its G/B 0.974 is not a gate saving.** At Realtime, client CPU tracks
   GSO sends row by row: about 40 µs per send pooled, r² 0.92 on 69b's B rows [rows].
   - All 12 G rows sit at the low end, 389–409 k GSO sends per GB, while B ranges 416–686 k. G sits +2.6 s/GB
     above a line fitted on the DIAG-on rows without the gate, where B reads −1.1 [inferred: G lies just below that
     line's range].
   - The gate's producer cost there is +2.1 µs per one-symbol turn × 2.1 M turns/GB = +4.1 s/GB.
   - What makes Realtime expensive for every arm is the one-symbol turn itself: 128 s/GB against 34 at Bulk. That is
     `gate-realtime-goodput.md`'s D1, a behaviour defect, not a cost fix.
6. **Pure-cost fixes cannot remove the Bulk price under the guard's `RWM_DIAG=1`.**
   - Those already built on `gate-cpu-up` and the new ones below together remove about 0.1–0.4 s/GB of c2's
     +2.7 s/GB client, and almost none of the server's.
   - The timer wakes are set by the republish law, so removing them moves a law input: τ̂_o's sample set or its
     timing (F1 and F2, both built default-off on `gate-cpu-up`). Those take the paper first and an off-Bulk guard.
   - In production (`RWM_DIAG` off), `gate-cpu-up`'s (a) also drops the counters that G pays only because the gate is
     on: +0.2–0.8 client and up to +1.0 server at c2 (Z/B under DIAG).
   - **The price is optimizable mostly by waking the owner less (law inputs), and by about 1 point through
     bookkeeping.**

## 1. Method

`rows.py` reads every row into `rows.jsonl`, one JSON object per row. It reads:
- the driver's `CPU:` line and `[TRUTH]` (GSO sends = `egress_skbs`);
- `[IOWN] phase=run` per side, summed over paths: polls, drains, tx batches, quinn calls, and the CPU inside quinn
  calls = `q_wall_us − q_asleep_us`;
- `[THR]`: the tokio workers' busy time, and `worker_park_unpark_count`, which counts both transitions, so park
  cycles = unpark / 2 [code: `runtime_obs.rs:798`];
- `[DIAG]` Σ`busy_us`, the producer's loop body (wall), and its turns, the wake counters and `eb_end`;
- `[HOFF]` `owner_timer_wakes` and `owner_timer_idle`.

`attrib.py` prints the medians per GB of every counter for 20 in-stage pairs, and splits the client's difference:

```text
d cpu_cli/GB = d producer + d quinn_calls + d rest
rest = the owner's own loop, quinn's driver (crypto, sendmsg, acks, controller), tokio's scheduler and parking
```

- `price.py` prices a timer wake on the clean gate pairs, those with equal run time and bytes: c2 G1, c2 K G/R4,
  and P. The price is (rest + d quinn_calls) / d timer wakes. It also prints park cycles per wake.
- `uncert.py` bootstraps the 5–95 % interval of each difference of medians (seed 1, 4 000 draws).
- `pack.py` gives packing per arm and the Realtime CPU-against-GSO check.
- The outputs are `attrib.out`, `price.out`, `uncert.out` and `pack.out`.
- `attrib.out` reproduces `gate-cpu-up`'s `gatecpu-k.out` on stage K: G/R4 +2.29 client, producer +0.81, server +2.30.

**Seams.** No stored row carries a `[CPUPROF]` reading. Every row prints `RWM_CPUPROF=0` in its `[GATES]` echo, and a
search of all 51 archives under `docs/l1-raw` finds no `[CPUPROF] run_ms` line.
- The gauge's five seams (`enc`, `src`, `frm`, `ser`, `hand`) are all on the sender task [code: `net/cpuprof.rs`].
- So even a `RWM_CPUPROF=1` row could not see the owner's timer, the scheduler's parking or quinn's driver. Those
  carry most of this price.
- The `[THR]`, `[IOWN]` and `[DIAG]` counters stand in for the seams here.

**Mechanism executed (rule 1).** `[HOFF]` prints `gate=on` on every G row, and `owner_timer_wakes` is non-zero on every
G row. B prints no `[HOFF]`; R4 and Z print 0 wakes.

## 2. Where the extra CPU per GB goes (ranked, c2 Bulk unless named)

Medians per GB, X − REF, with 5–95 % bootstrap intervals. G1 is the scored stage (n = 12). K (n = 6) is the only
stage with B, R4 and G side by side.

| # | item | client s/GB | server s/GB | owner | basis | tag |
|---|---|---|---|---|---|---|
| 1 | **owner republish-timer wakes** (an upper bound: the client's rest also carries +8.6 k drains and +8 k producer wakes per GB, and in G1 any counter cost outside the producer): 49 k/GB client, 61 k/GB server; idle share 0.34 / 0.64. Client: about 1 worker park cycle per wake, +56 k owner polls/GB, +101 k quinn calls/GB (2.06 per wake, which is 3 per full publish × the 0.66 that publish). Server: 2.1–2.5 park cycles per wake. | **≤ +1.45** (G1: rest +1.25 + quinn calls +0.20; K: ≤ +1.48, rest [+0.98, +1.71]) | **+2.3 to +2.7** (K +2.30, G1 +2.71 [+2.13, +3.68]) | gate | `price.out`: 29.5–30.2 µs per client wake, 38.1–44.5 µs per server wake (P: 47 client, 18 server) | [rows]; per-wake cost [inferred] |
| 2 | **producer gate work**: decision read and `check` per first send (843 k/GB), turn top and end reads, 4.3 % more turns (35 % of bursts end at a closed gate, `eb_end` drained 45 k/GB against 0.01 k) | **+0.81** (K G/R4 [+0.36, +1.32]) | ≈ 0 (server producer busy 5–9 ms per row) | gate | producer per turn 83.2 against 80.3 µs (`gatecpu-k.out`); datagrams per hand-off 21.6 → 17.8 (`pack.out`) | [rows] |
| 2b | **refusals do not spin**: the 1 ms backpressure poll a refusal sleeps on (`paused` wakes) moves +0.5 k/GB at c2 and +0.0 k at c8 (K, G/R4; G1 +0.5, −0.9), while the gate binds on 65 % of turns at c2 (`hand_bind` 0.652, G1 median) | ≈ 0 | ≈ 0 | gate | §12.2 found the same on plan 68 | [rows] |
| 3 | **the candidate binary's `RWM_DIAG` counters** (`HoffCounters`, armed by `diag \|\| hoff_gate` [code: `io_owner.rs:447`]): per-datagram and per-packet adds, on the producer and the owner | +0.84 [+0.30, +1.57] (G2 Z/B); +0.22 [−0.15, +0.85] (G3 Z/B); producer part +0.35 in both | +0.98 (G2), +0.17 (G3) | instrument (in G1, not in K's G/R4) | Z/B; at Realtime c2, Zon/Bon +3.30 client | [rows] |
| 4 | **`bbr_rs` at c2** | −0.09 [−0.61, +0.56] (G3); −0.23 (K); −0.31 [−0.89, +0.17] (against Z, same binary) | −0.33, −0.16 | `bbr_rs` | controller +62 ns/packet (`bench69`) ≈ 0.05 s/GB | [rows] |
| 5 | **`bbr_rs` at c8**: +5 % turns, +18 % owner drains and hand-offs, datagrams per hand-off 18.0 → 15.4, GSO sends −3 % | +0.98 [+0.20, +1.67] (against Z); +1.14 (G3 against B); +1.40 (K) | +0.83 / +1.68 / +0.15 | `bbr_rs` (behaviour) | producer +0.36 to +0.96, owner polls +17 k/GB | [rows]; "behaviour, not bookkeeping" [inferred] |
| 6 | **the gate at c8**: 80 k timer wakes/GB client, 76 k server; producer +0.70; datagrams per hand-off 15.7 → 13.2 | ≈ +2.1 (G1 +3.27 less `bbr_rs` +1.14; K G/R4 +2.86, unclean) | −8 (delay collapse) | gate | K's G run 5.6 s shorter | [rows]; split [inferred] |
| 7 | **c1s and c1d** (G1 +0.54 [+0.35, +0.75], +0.79 [−0.16, +1.18]) | timer wakes 3.3 k and 11.4 k/GB (≈ 0.1–0.35 at 30 µs) + counters (Z/B +0.25, +0.15) + `bbr_rs` ≈ 0 (G3 −0.05, +0.36; 69c2 −0.41, −0.03) | ≈ 0 | mixed | about 0.1–0.2 s/GB unexplained, inside the spread | [rows] |

**The 2.70 s/GB at G1 c2, summed:** timer wakes ≤ 1.45 + producer gate work about 0.9 (G1's +1.24 less the
counters' producer part, +0.35) + that counter part 0.35 + `bbr_rs` ≈ 0 = 2.70. Any counter cost outside the
producer sits inside G1's 1.45; K's G/R4 (1.48) is free of it, since both arms count there. The parts are medians,
so the sum is approximate. The server's +2.71 is the timer wakes plus up to about 0.3 of counters.

**Other hints** (reported only; P and L run B on BASE-P, a different binary):

| stage | client G/B | what moves | reading |
|---|---|---|---|
| A (Auto) c2 / c8 | 0.689 / 0.718 | repair stops: egress −160 k/GB, producer −10.7 s/GB | a decision effect; the wakes (49 k, 81 k/GB) are still paid inside it [rows] |
| P (Auto, paced; the gate rarely closes) | +8.3 % (+4.48 [+2.43, +5.27]) | timer wakes 61 k/GB at 47 µs client; producer +1.6 | F1's territory: wakes on a path whose gate never closes [rows] |
| L (36 dg/s Realtime) | +4.0 % | one timer wake per datagram on both sides (2.09 M/GB); client price per wake only about 7 µs; producer +9 µs per turn | an idle machine wakes cheaply; the per-turn cost is the cold turn [rows]; the cause is [inferred] |
| RT (c2 Realtime, ρ = 1) | 0.974 [−4.85, +1.05] s/GB | GSO sends −23 % (3.41 against 2.76 datagrams per GSO send); producer +4.14 [+0.69, +8.27]; timer wakes 77 k/GB (66 % idle) | §3 [rows] |

## 3. Packing and batching (`pack.out`, client side)

| hint, cell | turns/GB | dg per turn | dg per hand-off | dg per GSO send | park cycles/GB, client |
|---|---|---|---|---|---|
| Bulk c2: B / R4 / G (K) | 125 k / 125 k / 130 k | 6.95 / 6.99 / 6.73 | 21.4 / 21.6 / 17.8 | 6.29 / 6.48 / 6.49 | 439 k / 435 k / 483 k |
| Bulk c8: B / R4 / G (K) | 114 k / 117 k / 137 k | 7.69 / 7.49 / 6.39 | 18.1 / 15.7 / 13.2 | 5.62 / 5.89 / 5.97 | 461 k / 462 k / 521 k |
| Bulk c1s (G1 B / G) | 17.6 k / 16.6 k | 48 / 51 | 59 / 60 | 9.5 / 9.6 | 172 k / 177 k |
| Realtime c2: B / G / Z (RT) | 2.12 M / 2.11 M / 2.15 M | 1.19 / 1.24 / 1.17 | 1.24 / 1.29 / 1.24 | 2.76 / 3.41 / 2.19 | 1.80 M / 1.70 M / 2.13 M |
| Auto c2: B / G (A) | 157 k / 128 k | 6.55 / 6.87 | 15.7 / 18.0 | 4.75 / 6.48 | 656 k / 475 k |

- **Bulk: the gate cuts the hand-off batch, not the GSO batch.** Datagrams per GSO send are equal or higher on G
  (§12.2 found the same on plan 68). The owner drains more often in smaller batches, which costs owner polls and
  drains, not syscalls [rows].
- **Realtime: one symbol per turn, for every arm.** Turns per GB are 16 times Bulk's, and each turn hands the owner
  1.2 datagrams. That is why main itself spends 128 s/GB at Realtime against 34 at Bulk.
  - The turn size comes from `emit_batch_on = emit_batch && reliable && !coded_wire && !use_packing`
    (`sender_policy.rs:740`, `gate-realtime-goodput.md` §0 item 4). That is a hint and ρ branch, so the remedy is D1's
    continuous turn size, not a cost fix, and it is not proposed here.
  - Any per-turn gate cost is multiplied by 2.1 M at Realtime: +2.1 µs per turn = +4.1 s/GB [rows].
- **Realtime check** (`pack.out`, 84 RT rows over two stages). Client CPU per GB tracks GSO sends
  per GB row by row:
  - B rows: 55 µs per GSO send, r² 0.92;
  - pooled: 40 µs, r² 0.56.
  - The slope is a correlate. Rows with fewer GSO sends also park less, so it is not the cost of `sendmsg` alone
    [inferred].
  - 69b's B rows sit low on this axis (median 520 k against 672–711 k on 69c1 `d`'s B), so 69b's RT G/B compares G
    with a cheap draw of B.
  - Against a line fitted on the 48 DIAG-on rows without the gate (B and Z of `rt`, Bon and Zon of `d`; 48.8 µs per
    GSO send, r² 0.78, range 414–765 k/GB), the median residuals are G +2.6, Z +1.9, B −1.1, Bon −1.5 and Zon −0.9
    s/GB. The DIAG-off rows sit at −6.0 (Boff) and −7.3 (Zoff).
  - **G's 12 rows read 389–409 k, just below the line's range,** so G's residual is a short extrapolation.
  - So at Realtime the gate's packing (bigger GSO batches) offsets its producer and wake costs. Net of packing, G
    costs about +1–3 % against B [inferred]. "Not a saving" stands on the interval alone: G/B −3.35 s/GB, 5–95 %
    [−4.85, +1.05].

## 4. Why the wakes cost what they cost

- **The rule** [code, `io_owner.rs`]:
  - The owner arms the timer whenever datagrams it handed exceed quinn's `tx` at its last publish (`:1508–1518`).
  - The publish after a drain always reads `tx` short, so the timer arms after nearly every drain.
  - The deadline is `last_full + VIEW_REFRESH` at arming and is not moved by later publishes. So a third of the
    client wakes, and two thirds of the server's, find a fresh publish and publish nothing (`:1489`, `owner_timer_idle`).
  - The server arms on its control datagrams (SACKs), though its producer stages almost no first sends.
- **What a wake's cost is made of is not settled by these rows.**
  - Client [rows]: quinn calls +0.19 s/GB for 101 k extra calls, about 1.9 µs per call, so about 6 µs per full
    publish. The rest of a ~30 µs wake is the park cycle and the owner's `select!` pass [inferred].
  - Server: thread CPU against tokio's worker busy time. Busy time is unparked time, not CPU inside tasks.
    - K (n = 6): +2.31 against +0.43 s/GB, interval for busy [−1.46, +1.99].
    - G1 (n = 12): +2.69 [+2.14, +3.68] against +1.29 [+0.48, +2.46].
    - P: +1.37 against +1.95.
    - The client reads busy above CPU in every pair.
    - So "the server's wake cost lies outside its tasks" holds on G1 for about half and on K for most. It does not
      replicate on P. It is [inferred], server-only, and it does not price an idle wake.
  - The server reads 2.1–2.5 park cycles per wake, the client about 1 (`price.out`) [rows].
- **The price per wake depends on load** [rows]. About 30 µs at c2 Bulk, 47 µs on paced Auto (client), about 7 µs at
  36 dg/s (L). [inferred]: on a busy VM a wake displaces cache and contends with quinn's driver; on an idle one it
  only pays the futex round trip.
- **The price of an idle wake.** §19.4 on `gate-cpu-up` priced it at 10–30 µs ("an idle wake skips the publish").
  These rows bound it above by about 24 µs on the client (a ~30 µs wake less the publish's 6) and 33–39 µs on the
  server [inferred]. They cannot price it from below: the idle share is 0.30–0.35 on every client row.

## 5. Fix candidates

**Guard classes.**
- **Identity only.** A pure-cost change: the decision pins (`decision_trace_pin`), `sim_gate_identity` (the gate's net
  trace byte-identical with `RWM_DIAG` on and off) and the cross-tree `sim_gate_tracedump` (main against the branch,
  24 of 24 traces) must stay identical. The host ns bench (`gate_cpu_host_bench` in `hoff_gate_tests.rs` on
  `gate-cpu-up`, run in Docker) prices it. A VM CPU pair confirms it; no off-Bulk stage is needed.
- **Law input.** The change moves a law input (τ̂_o's sample set or timing, or when the owner republishes). It needs
  the paper first, red-first model tests and a guard with off-Bulk stages (`meas-guard-bulk-blind`).

Savings are for c2 Bulk unless named. "Under the guard" means `RWM_DIAG=1`; "production" means DIAG off.

### 5.1 Pure cost (identity guard), ranked by expected saving

| # | candidate | status | expected saving | verify before VM |
|---|---|---|---|---|
| P1 | **Gauges and `HoffCounters` ride `RWM_DIAG`; lean turn-top read; end-of-turn read skipped without gauges** (`gate-cpu-up` (a)) | built on `gate-cpu-up`, not merged | production only: client +0.2–0.8, server +0.2–1.0 at c2 (Z/B under DIAG is what G pays in production today, because `diag \|\| hoff_gate` arms the counters); at Realtime about 0.7 µs per turn × 2.1 M = 1.5 s/GB (bench 1.0 against 0.3 µs per turn). Under the guard: 0 | `sim_gate_identity`, `sim_gate_tracedump` and decision pins (done on the branch); `gate_cpu_host_bench` turn ns gauges on against off. Needs a DIAG-off G/B CPU pair on the VM to be seen at all |
| P2 | **Exact p99 without re-sorting** (new). `Roll::p99_s` copies the window into a fresh `Vec` and sorts it at every refresh (`hoff_gate.rs:177–185`, every 25 ms, window 1 s, capped at 16 384 samples). ℓ̂_p takes one sample per producer turn, so the window holds about 1.5 k samples at Bulk and the cap at Realtime (18 k turns/s). Keep a reusable buffer and `select_nth_unstable`, or keep the window as an order-statistic structure: the same nearest-rank value, bit for bit. Unchanged on `gate-cpu-up` | new | Bulk ≤ 0.07 s/GB; Realtime 0.3–1.3 s/GB of the +4.1 producer cost (464 refreshes per row × 60–250 µs per 16 k sort) [inferred, unbenched] | new host ns bench of `p99_s` at n = 1.5 k and 16 k; a unit test that the new p99 equals the old on random windows, including ties, eviction and the empty hold; decision pins; `sim_gate_identity` and `sim_gate_tracedump` |
| P3 | **Indexed per-path state instead of `HashMap<u32, PathGate>`** (new). `paths` is a SipHash map (`hoff_gate.rs:370`), entered per path in `check` (`:524`) and looked up again in `terms` (`:431`) at every first send. `sync_views` allocates `active_ids` and a fresh `Vec` of `Arc` clones every turn (`:701`). Use a slot-indexed `Vec` and compare without allocating | new | about a third of the 0.3–0.5 µs per first send ≈ 0.08–0.15 s/GB; Realtime 0.2–0.4 s/GB [inferred, from §19.4's bench: send 306–359 ns] | `gate_cpu_host_bench` send and turn ns; decision pins; `sim_gate_identity`; `sim_gate_tracedump` |
| P4 | `is_granted` instead of `granted()`; writer-grouped layout (128 B pads) | built on `gate-cpu-up` (c), (a) | 0.03–0.05 and 0.01–0.06 s/GB (§19.4) | done on the branch (bench, identity) |

- **Together, under the guard at c2 Bulk:** P2 + P3 + P4 ≈ 0.1–0.35 s/GB, about 1 point of the +8.1 % client.
  - Server: about 0.
  - Realtime: 0.5–1.7 s/GB of the producer's +4.1.
  - Production adds P1.
- **No pure-cost fix touches item 1, the wakes.** Making each wake cheaper would mean changing tokio's parking:
  - the worker count (default 10 workers on 10 vCPUs [code: `runtime_obs.rs:64`]), or a dedicated runtime for the
    owners;
  - that changes no decision code, but it changes in-vivo scheduling for every arm, main included. B itself spends
    about 440 k park cycles per GB on the client.
  - So it is a separate, main-wide CPU question (research, below), not a gate fix.

### 5.2 Law input (paper first, off-Bulk guard), ranked by expected saving

| # | candidate | status | expected saving | verify before VM |
|---|---|---|---|---|
| L1 | **Stop the server's wakes: F1** (arm only while the producer's last look wants the timer, B + n ≥ β; `RWM_HOFF_TIMER_WANTED`) **or exempt control datagrams from the hold test** (the server arms on its SACKs) | F1 built default-off on `gate-cpu-up` with the §19.5 forecast; the control-datagram variant is new and needs its own paper line | server: nearly all of its 61 k wakes/GB × 38–45 µs ≈ **2.2–2.6 s/GB (−5.5 to −6.5 % server CPU)**. Client at c2 Bulk ≤ 0.05 (the last look is nearly always closed); on paced Auto and c1s, where the gate rarely closes, most of the client's wakes go (P: up to +2.75 s/GB) | F1's red-first model tests (`burst_model`, `f1_keeps_repair_at_beta_below_one_with_no_inbound_traffic`); sim wake counts and `tau_o_floor_bind` (§19.2–19.5); for the variant, a red-first test that a closed server gate still reopens without inbound data traffic |
| L2 | **F2: the deadline follows the last publish** (`RWM_HOFF_TIMER_FOLLOW`) | built default-off on `gate-cpu-up` | client: 17 k idle wakes/GB × 10–24 µs ≈ **0.17–0.42 s/GB (0.5–1.2 %)**, §19.4's range with the top cut by §4's bound. Server: 39 k × 10–39 µs ≈ 0.4–1.5 s/GB if L1 is not taken (overlaps L1) | `f2_removes_idle_wakes_and_keeps_the_staleness_bound` and the F2 virtual-time tests; sim `owner_timer_idle` = 0. Registered falsifier (§19.4): client `owner_timer_idle` = 0 and wakes 28–36 k/GB on F2 rows |
| L2b | **Single-lock publish** (one connection lock for `datagram_send_buffer_space`, `stats` and `max_datagram_size`) | not built (§19.4: needs a patched quinn or reads `space` or the MTU less often, which is paper-first) | ≤ 0.13 s/GB client: the whole extra CPU in quinn calls is +0.19–0.20 s/GB (G1, K) [rows], which confirms §19.4's ceiling | none |
| L3 | **The client's productive wakes** (about 32 k/GB × ~30 µs ≈ 1 s/GB): the reopen itself | design question (§19.4: the producer would need quinn's `tx`, which only the owner reads) | up to ≈ 1 s/GB | none yet |

**Research, not a gate fix: the wake price on this VM.** Every arm pays 20–45 µs per worker park cycle at load
(`price.out`), and main's client parks about 440 k times per GB at c2 Bulk and 1.8 M at Realtime [rows]. A screen in
Docker could compare CPU per GB with the default worker count against 2–4 workers, on loopback with netem, B only.
That would say whether the wake price, not the wake count, is the lever. It changes no decision code, but it moves
in-vivo scheduling, so a VM pair decides it.

## 6. Top three

The top candidate by saving is a law-input change; the pure-cost set is worth about 1 point of the client's +8.1 %
under `RWM_DIAG`.

1. **L1, the server's republish wakes (F1 or the control-datagram exemption): about 2.2–2.6 s/GB server at c2
   Bulk, the whole server price.** It is law input: F1 is built default-off with its model tests, and the variant is
   new. Verify the sim wake counts and `tau_o_floor_bind` in Docker, then run an off-Bulk guard with Realtime ρ = 1.
2. **P1 plus the new P2 and P3, the pure-cost bookkeeping.**
   - Production: client +0.3–1.0 s/GB at c2 (P1's counters + P3).
   - Realtime: 2–3 s/GB of the producer's +4.1 (P1 + P2 + P3).
   - Under the DIAG guard at Bulk, only 0.1–0.35 s/GB.
   - Identity class: decision pins, `sim_gate_identity`, `sim_gate_tracedump`, and `gate_cpu_host_bench` plus a new
     `p99_s` bench.
   - Batch them into one candidate with a DIAG-off CPU pair, since P1 is invisible under DIAG.
3. **L2, F2: the client's idle wakes, ≈ 0.17–0.42 s/GB client (and 0.4–1.5 server if L1 is not taken).** It is
   law input (τ̂_o's timing) and built default-off; it shares L1's guard.

**What stays after all of them, at c2 Bulk client under DIAG:** about +1 s/GB of productive wakes (L3) and about
0.5 s/GB of producer decision work, that is ≈ +4–5 % against B. Removing the productive wakes is a design change to
who reopens the gate, not a CPU fix.

## 7. Uncertainty and limits

- **n.** n = 12 per arm on G1 and G3, 6 on K, A and P. The 5–95 % intervals are in `uncert.out`. Stage K's twin
  spread and 68v's twin pair (GK2 against TK2: +0.32 s/GB client) put about ±0.3 s/GB of noise on any one contrast.
- **Correlation, not causation.** The per-wake and per-park-cycle prices are ratios of differences over a handful of
  clean pairs (`price.out`).
  - The idle and productive wakes cannot be told apart in these rows: the idle share is 0.30–0.35 on every client
    row. So the price of an idle wake is inferred from the publish's quinn-call CPU, not measured.
- **Wall against CPU.** Producer time is wall inside a non-blocking body (`[DIAG]` `busy_us`), so it is a CPU share
  only while the body is not preempted.
- **DIAG.** Every G row ran under `RWM_DIAG=1`. Production's G/B is unmeasured. 69c1 `d` prices main's own DIAG at
  Realtime at +4.2 % client and +7.6 % server.
- **Estimates not benched.** P2 and P3 are estimated, not benched. The `p99_s` sort cost uses a typical 4–15 ns per
  element for 16 k `u32`s; the Docker bench decides it.
- **The c8 split** of gate against `bbr_rs` subtracts G3's R4/B from G1's G/B, across two stages. Only the ratio
  travels, and K's in-stage split is unclean (G's run is 11 % shorter).

## 8. Reproduce

```sh
# Each stage's tarball into its own new, empty folder (outside the repo), then:
python -I docs/derivations/gate-cpu-attribution/rows.py <x>/69a_g1 <x>/69a_g2 <x>/69b_k <x>/69b_a <x>/69b_rt \
    <x>/69b_l <x>/69b_p <x>/69c1_g3 <x>/69c1_d <x>/69c2_c <x>/68v > rows.jsonl
python -I docs/derivations/gate-cpu-attribution/attrib.py rows.jsonl > attrib.out
python -I docs/derivations/gate-cpu-attribution/price.py  rows.jsonl > price.out
python -I docs/derivations/gate-cpu-attribution/uncert.py rows.jsonl > uncert.out
python -I docs/derivations/gate-cpu-attribution/pack.py   rows.jsonl > pack.out
```

`<x>/<stage>` holds `diag-ld/` from that stage's `diag-ld.tgz`. The folder names are the stage labels the scripts
print, for example `69b_k` from `docs/l1-raw/hoff69/69b/k/diag-ld.tgz` and `68v` from
`docs/l1-raw/hoff68v/rep68v/diag-ld.tgz`. `rows.jsonl` is committed, so the last four scripts run without
extracting anything.
