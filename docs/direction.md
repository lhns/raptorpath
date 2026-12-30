# Direction after 0.2 (2026-12-24)

Read this before starting work on speed or latency. It records what went
wrong between 0.1 and 0.2 and the order of work that follows from it.

## The claim

A download's surplus waits in one place: its own queue at the tunnel
entrance (the flow stage, ADR-0094). Every queue a ping shares with it stays
short: the kernel TUN ring, the reader channel, the hand-off, the wire and
the receiver's in-order hold.

The kernel ring raise, the window cap, the automatic rate and the 1200 B
Realtime symbol are each one obligation of that sentence. Each alone moved
the surplus to the next seat and scored as a trade. `--rate-limit` meets
the downstream obligation by hand, which is why rows with a rate mostly
pass.

## What went wrong (0.1 -> 0.2)

- Seats were inferred from residuals, and the inference failed repeatedly
  (the CoDel-reset fix, the one-way-delay floor read from an all-time
  minimum, the entrance-sojourn reading of the Realtime ring loss).
- The simulator was used to judge effects it cannot produce (kernel ring,
  HyStart, ACK bursts on real stacks). The cap, rate and feedback-lane
  screens produced no merge.
- Per-row clauses at n = 2-6 were judged against a main whose own spread is
  wider, giving a false "fixed" and verdict-less sessions.
- Work went depth-first through a chain of follow-up defects from one small
  change (the 10-packet initial window).

## Order of work

1. **Finish the premise check** on the Realtime ring loss: can a ping packet
   wait behind the download in the ring or reader channel before it reaches
   its own queue? (F0, ring drops while the stage never overflows, suggests a
   shared FIFO binds ahead of the stage.) If so, that is a defect in the
   stage's premise and comes before any δ question.
2. **Build the seat instrument once:** diagnostics only on main, identity
   proven. For the probe flow it reports ms per seat (ring, reader, stage,
   hand-off, wire per path, order hold), summing to its measured tunnel
   transit.
3. **Null bands, host only:** score main against itself on existing n = 6
   passes (split halves), per row and metric. No registered clause may be
   finer than that band.
4. **One seat-map session on the VM** for the failing rows (100+50 Realtime
   with rate, 100+50 Auto without rate, 20+10 Realtime without rate), main
   against the ring raise, n = 6. Not scored: it outputs which shared seat
   holds the probe's extra ms.
5. **Fix the largest shared seat, re-map, repeat.** Each seat has one owner:
   ring and reader -> the reader's drain; wire -> the window bound; order
   hold -> placement.
6. **Prove the whole against main** with the δ-following delay rail.

## Null bands (step 3, measured 2026-12-24)

Main against itself: 72 rows with n = 6 main passes from five VM sessions,
all 3-vs-3 splits, scaled to a 6-vs-6 comparison; 5th-95th percentile.

| preset | goodput | ping p50 | probe p50 | dU |
|---|---|---|---|---|
| Realtime | ±3.4 % | ±7 % | ±4.2 % | ±3.5 |
| Auto | ±3.4 % | ±7 % | ±4.2 % | ±0.05 |
| Bulk | ±2.1 % | ±3.7 % | ±2 % | ±0.02 |

No registered clause may be finer than its band; a threshold set at the
band is a coin flip. Rows with a standing queue reach ±12-18 % on ping and
some single rows ±10 % on goodput, so a per-row clause needs its own row's
band. At Realtime, δ = 50 turns the ±7 % ping band into dU ±3.5: score
Realtime with separate goodput and ping clauses, not dU alone. The bands
are between-session spread of different main builds, not same-binary
drift across days.

## Seat map (step 4, VM1, 2026-12-25)

Probe (ping) round-trip rise under load, by seat, main (M) and the ring
raise (B), n = 6, closes to the probe's measured RTT within 0.05 ms:

| row | arm | RTT rise | wire | in-order hold | inject |
|---|---|---|---|---|---|
| 100+50 Realtime, rate | M | +12.5 | −0.5 | +13.2 | +1.6 |
| 100+50 Realtime, rate | B | +18.8 | +0.4 | +17.6 | +2.4 |
| 100+50 Auto, no rate | M | +37.9 | +12.8 | +21.3 | +1.8 |
| 100+50 Auto, no rate | B | +186.2 | +95.5 | +69.2 | +14.0 |
| 20+10 Realtime, no rate | M | +67.0 | +44.9 | +21.2 | +2.0 |
| 20+10 Realtime, no rate | B | +130.4 | +80.0 | +45.8 | +5.1 |

- The kernel ring and reader hold 0.7-1.2 ms: not a seat of the rise.
- With a rate, the whole loaded-ping rise on main is the probe's in-order
  hold: a 5/s ping has no own packet ahead of it, so it waits for other
  flows' packets on the slower path (p95 = the 20 ms path skew). That is a
  shared seat on main, so the Realtime ring loss is a seat defect, not the
  price of more traffic.
- Step 5 therefore starts with the in-order hold on main (owner to be
  decided by the hold split: placement for packets still in flight, the
  ordering scope for both in-flight and lost predecessors). The wire queue
  (owner: the window bound, parked) is second.
- Unowned: the inject channel (+14 ms mean, +48 ms p95 on 100+50 Auto, B).
  The packer hold reads 2.2 ms unloaded against its 1 ms law (ledger line
  owed).

## Content-row null bands (2026-12-25, VM2)

A paced UDP stream beside the download (branch `content-row`), main
against itself, 128 rows, every row read to its end. True delivered share
on main 0.9992-1.0000. band95 of the rail statistics and the passes per
arm a registration needs:

| cell | ln goodput | ln mean delay | rail it must beat | n per arm |
|---|---|---|---|---|
| Realtime 20+10 | 0.012 | 0.081 (n = 23) | 0.121 | 23 |
| Realtime 100+50 | 0.044 | 0.130 (n = 23) | 0.121 | at least 27 |
| Auto 20+10 | 0.013 | 0.103 (n = 9) | 0.223 | 3-9 |
| Auto 100+50 | 0.077 | 0.214 (n = 9) | 0.223 | 9 (delay), about 20 (goodput) |

Register goodput and mean delay (ln); delivered share resolves a loss
change above about 0.05 %. Late counts, p95/p99 and the max are reported
only. A Realtime U comparison resolves only effects of several units.

## Plan to 0.3 (2026-12-28)

**Cleanup first**
- Evidence: commit the scrubbed write-ups and registrations the ADRs, known limits and roadmap cite (they sit in a temporary folder today), repoint the citations; keep raw data and VM logins outside the repo.
- Diag brake (roadmap `meas-defect-diag-brake`): results whose arms logged one diag line per gap verdict are qualified; rerun the lambda null stage on current main; add a sim test that bounds diag lines per simulated second.
- Merge the tools-only branches `soak-realtime-leg` and `proof-rig` (CI on the merged tree); tag and delete merged branches; CHANGELOG Unreleased (protocol v13, `order_hold_s`, `delivery_price`, `window_reliable` refused); mutants baseline after the deletion.

**Left for 0.3, in order**
1. VM1 ladder (`meas-ladder-0-3`): v0.2.0, pre-lambda main, the TUN drain fix, main, Realtime 100+50, with and without a rate, plus main with diag off. It says where the Realtime fast-link delay came from (the drain fix let throughput rise; the diag logging hid it) and is the proof's pilot.
2. Host fixes: stale gap entries walked (`rec-defect-stale-gap-walk`), lost tail given up one per sweep (`rec-defect-tail-sweep-pace`).
3. The Realtime lambda sweep on current main, then the owner declares Realtime's lambda, then change (c) with its protocol bump and proof.
4. Visualizer update for lambda (`model-viz-three-knobs`, scope in the delivery-price notes), the longest pole.
5. Whole-design proof against v0.2.0 (`meas-triangle-proof`), the two-leg soak, then tag 0.3.

**After 0.3**: low delay without a hand-set rate (seat map on new main: wire queue, sender dwell; then the entrance rate or a window bound); residual fast-link ring drops and the kernel queue; Realtime 1200 B symbols; app-set lifetime, lambda for objects, IW10, the path-failure stall.

**Stop rules carried**: no merge on a TRADE or LOSE without the owner; no gate weakened; VM rows run without per-entry diag logging; one change per VM session.

## Owner decisions open for 0.3 (2026-12-30, final)

Everything below needs the owner; all other 0.3 work is planned or running (roadmap). Settled without the owner: main is not slower than the drain-fix branch at Realtime 100+50 (docs/results/mvd.md). Each item carries the coordinator's recommendation.

1. **Realtime's delivery price λ**, from the measured curve (docs/results/lambda-sweep.md). Recommended: **124.45** (the measured median λ*). Realtime 100+50 mean delay 52 → 35 ms, p95 137 → 80 ms; a 30 s one-path outage 74 → 36 ms mean with no 145 ms stall; cost 0.02-0.03 % packets in steady use, about 1 % across an outage, inner TCP up to a quarter slower. λ = 0 adds little delay gain and costs more. Gates ADR-0098 change (c) (protocol bump, the held tail-sweep fix, proof).
2. **Is 0.3's Realtime judged with a rate set?** Recommended: **yes** — the whole-design proof (docs/results/reg-triangle-proof.md) scores Realtime on the rate cells, where delay is tight (about 8-14 VM1 hours); without a rate (17-38 h) the ladder predicts the 100+50 cell TRADEs. TCP inside Realtime is reported either way.
3. **The first knob design (lifetime T in seconds)** and the five nodes that hang on it (model-three-knobs, model-defect-three-knobs-delta-band, model-fix-drain-evidence-lag, model-fix-drain-backlog, model-defect-stale-backlog-high-delta, model-three-knobs-proof-rest). Recommended: **mark all six replaced** by the two-prices-and-order-dial design (model-delivery-triangle; the proof plan by meas-triangle-proof), and add a parked post-0.3 node for an optional application-set lifetime cap (needs its own derivation with λ, ADR-0098 decision 8).
4. **ADR-0084**: its status still reads Accepted with an engine change pending, but ADR-0098 now carries its floor and retired its exception rows. Recommended: **mark it superseded by ADR-0098** (an accepted ADR is superseded, not edited).
5. **The project goal:** recommended: **adopt** "One machine set by three dials (δ, λ, H), with no branch on the preset. With no hand-set rate it carries a held download at the sum of each path's solo speed within the speed rail, keeps a light flow beside it within d_max(δ) of its unloaded delay, and uses only rails already declared."
6. **CLAUDE.md wording:** the core-crate line "the crate exists and is still empty" is false since the give-up law moved to raptorpath-core (268c313e; draft ready); the visualizer UI-gate line "including ρ < 1" becomes "including finite λ and H = 0" with visualizer step 9. Recommended: **approve both**, each shown as exact text first.
7. **The evidence archive** (raw VM data, outside the repo, on C:, 72 GB free). Recommended: **keep it on C: for now.**
8. **VM2 (optional):** stopping its desktop login screen would make it usable for measurements again (a third of its rows stall); it would roughly halve the proof's wall time.

## Stop rules

- Search `docs/roadmap/nodes.yaml` for the topic (in progress, parked and
  done nodes, with their notes) before any design, brief or owner question.
  The 12-18 triage parked the owner's in-progress three-knob design
  (`model-three-knobs`) and later work re-derived its order knob without
  noticing.
- No mechanism or law before its seat shows on the map.
- The simulator judges identity and "does not collapse", nothing else.
- The window cap reopens only through a VM start rig (many short starts,
  read the HyStart exit window).
- No constant, clamp bound or mode switch without provenance (CLAUDE.md).

## Owner decisions this will need (later, once, with the map as evidence)

- Whether the ring raise, a window bound and 1200 B may be proven as one
  change (it conflicts with one change per session).
- δ at the Realtime point, only if the map shows the Realtime ping rise is
  the price of carrying more traffic rather than a shared-queue defect.
