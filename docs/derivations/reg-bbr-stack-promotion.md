# Our BBR stack against requirements: draft registration (2026-12-03, DRAFT, not registered)

Roadmap nodes `cc-user-bbrrs-promotion` (owner call) and `perf-handoff-gate-cpu`. This drafts the next batched VM
session pair. It scores **the stack** (`bbr_rs` + the hand-off gate + gate-cpu's F1) against **absolute criteria
derived from requirements**. Ratio-to-main is reported beside the label and is never scored. Why it is scored this
way: `bbr-scoring-audit.md`.

**Status: draft for owner review.** It is not committed as a registration and no VM contact follows it. It becomes
one only after the owner items in §9 are settled, a Fable review, the harness work of §8, and its own commit before
any row (measurement discipline, pre-registration protocol item 1). **Promotion stays the owner's call** whatever the
label reads.

**Rows read when the thresholds were written.** No new row exists. Every stored row through plan 70a had been read,
including 69a G1's G arm (the stack minus F1, on an older binary). §3 marks the thresholds whose form was chosen
after those rows were seen. Each threshold carries one line of provenance; one without provenance is marked
**OWNER-DECLARES** and left for the owner.

## 1. Seats, members, arms

**CAND binary.** `gate-cpu` rebased onto main at registration.
- State today: `gate-cpu` head `57236644` (github), 17 commits on main `a3cd3044`, **not merged**. Main has since
  moved 221 commits, 15 engine files changed. No VM guard has run on it.
- It builds:
  - (a) the gate's gauges behind `RWM_DIAG`, with the writer-grouped counter layout;
  - (c) `is_granted`;
  - **F1** behind `RWM_HOFF_TIMER_WANTED` (default off, second review done, §19.5);
  - **F2** behind `RWM_HOFF_TIMER_FOLLOW` (default off).
- (a) and (c) change default-path code, and the release binary changes with them (`binid: expected-change`).
- F2 is not a member here. It is reported only if the owner adds it (§9).

**BASE.** Main at the rebase point, built by the rehearsal and pinned by sha (plan 69's seat model).

**Members, in stack order.** Each is an env arm on the one CAND binary.

| # | member | env | shared input with the next |
|---|---|---|---|
| 1 | `bbr_rs` | `RWM_QUIC_CC=bbr_rs` | quinn's window and send queue B, which the gate reads (paper §6.8, §8.4) |
| 2 | the hand-off gate | `+ RWM_HOFF_GATE=1` | the owner republish timer and τ̂_o, which F1 changes |
| 3 | F1 | `+ RWM_HOFF_TIMER_WANTED=1` | – |

**Arms (batching rule, CLAUDE.md; `guard-offbulk.md` §6.1), table A, F1 included:**

| arm | what | role |
|---|---|---|
| B | BASE, no env | reference: ratios reported, absolute criteria read on it too |
| S−1 | CAND, `bbr_rs` + gate | reported, for attribution |
| **S** | CAND, `bbr_rs` + gate + F1 | **scored** against the absolute criteria |
| Z | CAND, no env (Bulk c2 and c8 only) | reported. It prices (a) and (c) on the default path, as 69c's Z did. It is dropped first if the budget binds |

- R4 (`bbr_rs` alone) is not run. 69c1 G3 and 69c2 C measured it on this binary family. Dropping a prefix is
  allowed if the registration says so (§6.1).

**Table B, F1 out:** B; S−1 = `bbr_rs`; S = `bbr_rs` + gate; F1 reported as a fourth arm.
- `guard-offbulk.md` §6.1 names gate-cpu as its own candidate, and §19.5 calls F1 "not a default candidate".
- Under table A, the configuration without F1 is the unscored S−1.
- Which table applies is owner item O1.

## 2. Stages and cells

`guard-offbulk.md`'s form, with the 41d cells as the Bulk stage and the 5 GB collapse stage of `reg-bbrrs-alone.md` §5.

| stage | cells | hint, ρ, size | arms | session |
|---|---|---|---|---|
| G | c1s-400, c1d-400 (400 MB); c2-100, c8-100 (600 MB) | Bulk, ρ = 1 | B, S−1, S; Z at c2 and c8 | 1 |
| C | c1s-400, c1d-400 | Bulk, ρ = 1, 5 GB | B, S−1, S | 1 |
| A | c2-100, c8-100 | Auto, ρ = 1, 600 MB | B, S−1, S | 2 |
| R | c2-100 | Realtime, ρ = 1, 100 MB | B, S−1, S | 2 |
| P | c2-100 | Auto, paced to 70 % of the link, ρ = 1 | B, S−1, S | 2 |
| M | c2-100 | Auto carrier, `RWM_DELTA=0.05` (β = 0.5), ρ = 1, 600 MB | B, S−1, S | 2 |
| L (extension) | c2-100 | Realtime ρ = 1, about 36 datagrams/s | B, S−1, S | 3 |
| D (CPU, diagnostics off) | c2-100 Bulk and c2-100 Realtime | as G and R, `RWM_DIAG=RWM_RDIAG=RWM_RTOBS=0` | B-off, S-off | 3 |

- 12 + 12 per arm and cell, seeds 42 and 7, 6 + 6 each, rotated interleave (`plan69.table`); confirmation seeds 43
  and 8.
- **L** is added by hand until `guard_stages.py` exists (form §2.2). F1 acts at β < 1, where every look wants the
  timer (§19.5 B3), and the gate was inert at L in 69b. The hand-written closure and its `reads:` sets go to gate 1's
  reviewer.
- **The off-Bulk stages carry execution witnesses (§4).** CLAUDE.md: no engine merge on a Bulk-only guard.
- **Held cells today** (form §5.3): A c8 (E06) and L. Their absolute criteria are read and reported. They veto and
  never supply ACTS.

## 3. The scored criteria (absolute, on S; every one also read on B and S−1 and reported)

A criterion reads PASS when it holds on every S row (or per cell where stated), at every stage it names. The label
is §5's. Thresholds are per row unless stated: "a median hides a row" (`guard-offbulk.md` §3.1, reason 3).

| id | requirement | criterion (gauge) | threshold | provenance |
|---|---|---|---|---|
| A1 | no unfinished rows | every S row completes: no DNF, no crash (`VOID-RC`, `NO_DATA`) | 0 rows, at every stage and cell | ρ = 1 is full delivery (paper §5.1); §41c's `CAND-UNSTABLE` rule; requirement 1, "nothing dropped at T = ∞" (pending-decisions item 11: kept binding, no verbatim owner quote) |
| A2 | no collapse | R2b per row, the max over active legs: the share of `[DIAG]` ticks at t ≥ 1 s with `qcwnd` < 0.5 · BDP_leg and B ≥ 98 (`bbr48_score.py`) | per cell: median ≤ 0.05 and no row > 0.25. Read at C (5 GB c1s and c1d) and at G c2 and c8 | status §48 step 1; `reg-bbrrs-alone.md` §4–5 (registered). C's exposure witnesses (latched minimum on ≥ 3 of 12 rows; `qrn` ≥ 2 on every leg) carry over unchanged |
| A3 | reads the link (estimator) | b̂/C per active leg: the median over t ≥ 2 s of `[QCC]` `qbw` × 8 over the leg's shaped rate (QDISC line) | in [0.90, 1.10] on every S row, at the link-bound cells (G c2 and c8; A; R; M). Reported, not scored, at c1s and c1d (the receiver binds there, `store-holding-time.md`; busy 0.41–0.92 [rows]) and at P and L, where the pacer binds | band: gate 2's truth band for an engine estimate against harness truth (`validation-gaps-plan.md` gate 2; `guard-offbulk.md` §5.1). **OWNER-DECLARES** that it applies to b̂ |
| A4 | reads the link (outcome) | busy per leg: netem `Sent` bytes × 8 / shaped rate / row seconds (`busy.py`) | ≥ X per row at G c2 and c8 and A c2 and c8. Reported at c1 (receiver-bound) and at R, P, L. **X: OWNER-DECLARES** | none on record. The nearest owner default is the store law's "0.98 point" (pending-decisions item 17b, a goodput point, not this quantity) [inferred]. Rule 16: the ceiling is 1.0. Main reads 0.997–0.999 at c2 and 0.89–0.92 at c8 [rows] |
| A5 | bounded in-order delay | `inorder_delay_mean` per row (ms; `threadp1_parse`, the score's own reading) | ≤ (1 + b(δ)) · (1 + q(δ)) · R_top, with R_top the slowest active leg's queue-free loop top: Σ over both directions of netem delay + jitter (QDISC lines; c2 16 ms, c8 legs 16 and 50 ms). At Bulk (b 2, q 0.10): 52.8 ms at c2, 165 ms at c8. At Auto (b 1, q 0.067): 34.1 ms at c2, 107 ms at c8. At M (δ 0.05: b 1.414, q 0.080): 41.7 ms. At Realtime (b 0.5, q 0.05): 25.2 ms at c2. Read at every stage with a stored inorder reading (G c2 and c8, C, A, R, M, P, L); scored where the owner confirms the form (O4) | b(δ): paper §5.4 (derived). The recovery deadline D = min(b·RTT, 2·RTT), "delivery plus one feedback round": paper §5.3. q(δ): paper §6.1 ("the standing queue the dial permits", RFC 8289 §3.2). R_top: `store-holding-time.md` §1 (the top of the queue-free loop, 2(D + J)). **The composition** (the frontier waits the original's loop plus the recovery deadline, at the dial's queue) **is [inferred], and its form was chosen after G1's G rows (43 ms and 118 ms) had been read. OWNER-DECLARES** that this is the in-order requirement. It is continuous in δ, with no preset step |
| A6 | bounded queue | per leg, the row median of `wrtt` (quinn's wire RTT) and of quinn's send queue B = `dgq<x>` hand − tx | Bulk c2: `wrtt` ≤ 24.0 ms, B ≤ 1 780. Bulk c8: legs 0 / 1 `wrtt` ≤ 24.0 / 87.5 ms, B ≤ 854 / 335. Quantifier: the cell median of the row medians, since the limits are R4's own medians and a per-row test fails by construction (**OWNER-DECLARES**). Off Bulk: reported, **OWNER-DECLARES** | `reg-bbrrs-alone.md` §9.2, the registered owner default until the owner rules ("no more queue than R4 holds today", replaced by G3's R4 medians in §15). Reported beside it: the paper's bound `wrtt` ≤ (1 + q(δ)) · R_top (17.6 ms at c2; 17.6 / 55 ms on c8's legs), which 69a's G rows exceed (§7). **Which bound binds is owner item O3** |
| A7 | CPU per GB within budget | client and server CPU s/GB per row (`cpu_cli`, `cpu_srv` over bytes), cell median. Under DIAG at G and A; **diagnostics off at D** | **OWNER-DECLARES**, in s/GB per cell and end. D (diagnostics off) covers c2 Bulk and c2 Realtime only; at c1s, c1d and c8 the budget is read under DIAG and must clear the drift margin below | none on record for an absolute budget. Registered references: the per-packet bench ≤ 2.0 × quinn (`reg-bbrrs-alone.md` §9.4; met, 1.59) and VM batch 1's S06 CPU flags of +8 % / +12 % against main, which were relative. Audit constraint [rows]: the same binary drifts up to +9.7 % between sessions and 3–5 % between stages of one session, so a fixed budget needs at least about 10 % above main's stored medians or it fails main itself. Main's stored medians, under DIAG: c1s 15.6–16.0 / 18.5–18.8; c1d 21.8–22.1 / 23.8–24.2; c2 32.1–34.2 / 35.5–39.0; c8 36.1–37.8 / 48.2–50.4 s/GB (client / server; 69a G1, G2 and 69c1 G3 `host-score.txt`) |
| A8 | honest loss feed | T-loss: fed loss over harness wire loss, per leg | [0.90, 1.10] per row where the leg lost ≥ 1 000 datagrams, else pooled per arm | gate 2; `guard-offbulk.md` §5.1–5.2 (registered form). At held cells it is read and reported, and S worse than B is a veto |

**Rule 16.** A4 is the only throughput criterion. It is a fraction of the physical ceiling, so a cell with no
headroom cannot fail it for a good mechanism. Goodput itself is reported, not scored.

## 4. Execution witnesses (row voids; form §4.1)

| member | witness on every S row (and S−1 where it applies) | void |
|---|---|---|
| `bbr_rs` | client echo `burst-robust BBR`; a `[QCC]` line with `qbw` on every active leg; `qrn` ≥ 2 per leg on rows ≥ 20 s (ProbeRtt executed) | `VOID-WITNESS` |
| gate | `[GATES]` `RWM_HOFF_GATE=1` and `[HOFF]` `gate=on`; `hand_bind` > 0 at G c2 and c8, A c2 and c8, R and M | `VOID-WITNESS`; `VOID-INERT` (BLIND past the cap). `fs_over` > 0 is a STOP |
| F1 | `[HOFF]` `timer_wanted=1`; `owner_nudges` > 0 on rows whose gate closes; server `owner_timer_wakes` < 3 k/GB at G c2 (§19.3: from 60 k/GB) | `VOID-WITNESS` (echo); the wake count is F1's ACTS gauge (§5) |
| B | stock echo `quinn congestion controller: BBR`; no gate token; off Bulk, repair sent and used (`cod` > 0, rr > 0, `fill_coded` > 0) | `VOID-WITNESS`, `VOID-NOREPAIR`, `VOID-NOREPAIR-RX` |
| every row | seat sha; hint and ρ echoes; pacer echo at P and L; `RWM_DELTA` echo at M; every criterion field non-null | as form §4.1 |

- **Each member proves itself** (form §6.1):
  - `bbr_rs`: A2's exposure witnesses at C, and A3's b̂ printing;
  - gate: `hand_bind` > 0 on S−1 and S at G c2 and c8, A and R, against Z's in-session reading. Z prints `[HOFF]`
    with `gate=off` (69c1 G3 Z rows [rows]); main prints no `[HOFF]`. Z runs at G c2 and c8 only, so off Bulk the
    witness is the absolute `hand_bind` > 0. No cross-session reference: the audit measured drift between sessions;
  - F1: server and client `owner_timer_wakes` per GB, S against S−1, an exact one-sided rank-sum at 0.05/k over the
    eligible stage-cells.
- A member whose gauge reads silent makes the label GUARD-BLIND for that member.

## 5. Label (mechanical, in this order)

1. `UNSCOREABLE` / `NO VERDICT` / `TRUNCATED`: as plan 69, on any stage the criteria read.
2. **`ABS-FAIL <ids>`:** any of A1–A8 fails on S at a cell that is not held (A8 with the form's confirmation of a
   single row).
3. **`GUARD-BLIND <member>`:** a member's witness is silent.
4. **`REQUIREMENTS-MET`:** every criterion holds on S. Criteria still marked OWNER-DECLARES at registration are
   removed or filled before any row; a criterion left blank is never read as met.

Beside the label, reported and never deciding:
- S/B, S/S−1 and S−1/B medians per clause;
- the 41d rank-minp on G (S against B, clause set v2) and the off-Bulk family (form §3.2) with its d80;
- every criterion on B and S−1;
- `bbr-scoring-audit.md`'s caveats on CPU and `lag_E`.

**Merge note.** The form's gate 4 accepts only PASS, PASS-AFTER-CONFIRMATION, IDENTICAL, or TRADE /
HOLD-UNPREDICTED with an owner line. A default change judged on absolute criteria therefore merges by an owner line
(TRADE) or by a superseding form rule. That is owner item O2.

## 6. Budget (form §7 row times; 69c1 and 69c2 measured)

| session | content | rows | seconds | basis |
|---|---|---|---|---|
| 1 | installs and tests | | 260 | plan 69a / 69b |
| 1 | G, 3 arms | 144 | 4 400 | 69a: 2 930 s per 96 rows |
| 1 | Z at c2 and c8 | 24 | 1 330 | 69c1 G3: 4 264 s with Z against 2 930 s without |
| 1 | C, 3 arms at 5 GB | 72 | 4 650 | 69c2 C: 3 101 s for 48 rows |
| 1 | replacements | | 1 200 | plan 69's allowance |
| | **session 1** | 240 | **≈ 11 840 (3.3 h)**, `LD_HARD` = launch + 4.5 h | |
| 2 | the core A, R, P, M with 3 arms | 180 | 12 420 + 260 + 2 400 = **≈ 15 080 (4.2 h)**, `LD_HARD` = launch + 4.5 h | form §7, "default-off: session 2" |
| 3 | L (3 arms) + D (2 cells × 2 arms) | 36 + 48 | 2 700 + 1 800 + 260 + 1 200 ≈ **5 960 (1.7 h)** | 69b L 63 s per row; D as 69c1 D (15 s RT rows; c2 Bulk 600 MB ≈ 45 s per row) |
| (4) | confirmation, if the form's family is read and the owner wants it | 24 | ≈ 2 200 | form §3.3 |
| (own) | the two-seat A/A (form §3.3; recommended by `bbr-scoring-audit.md` §3) | | ≈ 8 500 | form §7 |

Plus the rehearsal, about 4 500 s, in its own session. Never shorten rows or cut n (CLAUDE.md).

## 7. Predictions (registered with the thresholds; from stored rows, post hoc for this draft)

From the stored G arm (`bbr_rs` + gate: S−1 on an older binary) and R4 (`bbr_rs` alone) at every stored stage
(`bbr-scoring-audit/absolute.out` [rows]). **The stored stack fails three of the drafted criteria somewhere.** That
is the point of writing them before the rows: the owner decides whether the criterion or the stack is wrong (O3, O4).

| criterion | Bulk c2 | Bulk c8 | source |
|---|---|---|---|
| A3 b̂/C | 1.047–1.061 | 1.048–1.063 (leg 0), 1.033–1.040 (leg 1) | G1 and K G rows: pass |
| A4 busy | 0.978–0.997 | 0.989–0.995 / 0.988–0.991 | G1 and K G rows |
| A5 in-order delay | 41–49 ms against 52.8 (18 of 18 inside; thin) | 109–145 ms against 165 (18 of 18) | G1 and K G rows: pass. B and R4 fail (0 of 18) |
| A6 `wrtt` / B | median 24 [20–27] ms against 24.0 / 71–82 | leg 0 medians 24–25 [22–28] ms; **leg 1 medians 90 and 92 [82–94] ms against 87.5: fails**; B 74–122 and 16–24 | G1 and K G rows. The paper's q(δ) bound (17.6 / 55 ms) fails on both cells |
| A2 R2b | 0 | 0 | 69c1 G3 R4, 600 MB; S−1 at 5 GB never run |

Off Bulk and at c1 (G = S−1 where stored, else R4):

| stage | A3 b̂/C | A4 busy | A5 D against bound | reading |
|---|---|---|---|---|
| A c2 (Auto) | 1.052–1.059 | 0.990–0.996 | 46–56 ms against 34.1: **0 of 6** | A5 fails; B 270–291 ms |
| A c8 (Auto) | 1.053–1.059 / 1.032–1.040 | 0.987–0.995 / 0.987–0.992 | 114–141 ms against 107: **0 of 6** | A5 fails; B 1.0–2.6 s |
| R c2 (Realtime) | 1.025–1.053 | 0.974–0.995 | 27–37 ms against 25.2: **0 of 12** | A5 fails; B 110–124 ms |
| P c2 (paced) | 1.070–1.133 (not scored) | 0.910–0.917 | 19–21 ms against 34.1: 6 of 6 | pass |
| L c2 (low rate) | 0.011–0.020 (not scored) | 0.002 | 9–12 ms against 25.2: 6 of 6 | pass |
| C c1s 5 GB (R4) | 1.023–1.046 | 0.78–0.90 | 18–21 ms against 6.6: **0 of 12** | A5 fails; the 2 ms loop top is below the leg's measured echo RTT (16 ms), so the bound has no room for the host's own queue |
| C c1d 5 GB (R4) | 0.942–1.001 | 0.38–0.46 | 28–41 ms against 6.6: **0 of 12** | as c1s |
| G c1d 400 MB (G, R4) | 0.880–1.064 (G1 G leg 0 min 0.880, G3 R4 leg 1 min 0.894) | 0.36–0.51 | no in-order reading at 400 MB | A3 would fail two rows: c1 is reported only |

- **A5 as drafted fails the stack wherever b(δ) < 2 and at c1.** It passes at Bulk c2 and c8, P and L. Either the
  composition omits a term (the sender's pacing and host queue, which E carries and R_top does not) or the stack's
  in-order delay at Auto and Realtime is above requirement. Main fails A5 at every saturated cell by 3–30 ×.

- B is predicted to fail A5 at every saturated cell (339 ms and 4.4 s at Bulk) and to read A3 unread (main prints no b̂).
- F1 (S against S−1, `reg-handoff-gate.md` §19.3–19.4 on `gate-cpu`):
  - server `owner_timer_wakes` from about 60 k/GB to under 3 k/GB;
  - c2 `cpu_srv/GB` back to `bbr_rs`-alone's level: the gate's +5.8 % is removed, so S/S−1 is about 0.95;
  - c1s `cpu_cli/GB` S/B about 1.00–1.01;
  - c2 Bulk client: F1 saves at most 0.05 s/GB, so S/S−1 is about 1.00, and client wakes stay at 35–55 k/GB.
- Off Bulk: G's A and RT readings in `reg-handoff-gate.md` §18.1 (A c2 and c8 goodput G/B 1.175 and 1.208;
  RT in-order delay G/B 0.274; RT goodput G/B 0.972, reported only).

## 8. Owed before VM contact

1. Rebase `gate-cpu` onto main, with its tests and `sim_gate_identity`. Name the BASE and CAND commits and pin the
   binaries in the rehearsal.
2. **Harness** (on `harness69c`; form §10's missing pieces):
   - the stack arms (S−1, S, Z) in `plan69`-style tables;
   - criteria A1–A8 as row fields (`qbw`, busy, R_top from QDISC, per-leg `wrtt` and B);
   - D's diagnostics-off arms;
   - the §5 label;
   - `RWM_HOFF_TIMER_WANTED` and `RWM_HOFF_TIMER_FOLLOW` on the battery's `env -u` scrub list (§19.3, owed).
3. Two independent harness reviews and a Fable review of this registration.
4. The owner items O1–O6 settled, and every OWNER-DECLARES filled or the criterion removed.
5. A pointer in `docs/status.md`. The roadmap moves with the result, in the coordinator's push.

## 9. Owner items

- **O1.** Arms table A (F1 as the last member, scored) or table B (F1 reported). The form and §19.5 favour B; the
  brief asks for A.
- **O2.** Is the promotion decided on absolute criteria with ratio-to-main reported? If so, by which merge route:
  an owner line on TRADE, or a form amendment?
- **O3.** The queue bound: `reg-bbrrs-alone.md` §9.2's registered default (R4's medians), or the paper's q(δ)
  form. The stored stack fails both at c8 leg 1 (90–92 ms against 87.5 and 55) and sits at §9.2's limit at c2.
  Also the quantifier (cell median here).
- **O4.** A4's X, A7's budget, and whether A3's band and A5's form are the requirements. A5 as drafted fails the
  stored stack at Auto, Realtime and c1 (§7): keep it (the stack misses requirement there), or give its formula a
  host-queue term with its own provenance before any row.
- **O5.** Add F2 (`RWM_HOFF_TIMER_FOLLOW`) as a fourth member? It shares F1's input (the timer). Its rows are heavy-tailed at Realtime
  ρ = 1 in the sim (§19.4).
- **O6.** Run the two-seat A/A session first (≈ 8 500 s)? `bbr-scoring-audit.md` found no interleaved
  same-binary pair on the 41d cells.
