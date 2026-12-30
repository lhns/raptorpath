# Registration (FROZEN, see the end): change (c), Realtime's named point λ = 124, main + tail sweep vs `lambda-rt` (ADR-0099)

Plan step 5 (VM1, ≤ 2 sessions). One change: the Realtime named point λ = ∞ → 124 and the wire v13 → v14 that must come with it
(ADR-0098 decision 5). The tail-sweep fix (`fix-tail-sweep-pace-2`) is proven alone first and is in BOTH arms, so this session
scores only the named point. Not frozen: the coordinator freezes it (with the arm shas and tar shas) before the first scored row.

## 1. Arms (each built on VM1 from `git archive`, tar sha256 checked on both ends, `--release --locked -p raptorpath --bin raptorpath`, fresh target dir)

| arm | tree | what it is | named λ at Realtime | wire |
|---|---|---|---|---|
| A | main with `fix-tail-sweep-pace-2` merged (the tree the tail-sweep proof merged; sha at freeze) | the base | ∞ | v13 |
| B | branch `lambda-rt` head (sha at freeze; built on A's two parents) | A + ADR-0099 | 124 | v14 |

- **No config file on either arm** (`--hint realtime`, no `delivery_price`): the named point is what is tested, so the value must come
  from `ProtocolHint::named_point`, not from a config.
- **Witness per row (C0), from both ends' logs:** `[DPRICE] lambda=inf` (A) or `lambda=124` (B), `[ORDER] hold_s=0`, `[GIVEUP-L]`
  tick lines present (judged > 0 summed over the row), the handshake completed (both ends one binary). A row failing C0 is VOID.
- **Gauge that must act (B only):** `[GIVEUP]` lines present and `gave_up` > 0 summed over the O1-S rows (the change shows its own
  gauge acting, CLAUDE.md "one change per VM session"); on A every `[GIVEUP-L]` line `gave_up=0` and `floor_rx = floor_late = 0`.
- **C2, the law at the routed value (every B row, absolute):** over all `cls=` lists, max(kept λ*) ≤ 124 < min(given-up λ*), and per
  line `gave_up` equals the given-up entries (`gscore.py row`, `--lm 124`). This pins that the sender ran at 124, not at "some
  finite λ". A single violation is a defect and stops the scoring.

## 2. Rig, rows, cells (VM1, forwarded sender, `tools/soak/intake_rows.sh` from B's tree for both arms)

Row: **D4** (one inner TCP download, iperf3) or **O1** (iperf held at 18 Mbit/s, path 0 dark both ways 30 s from t = 40 s),
`--content-udp 600` (200 B paced one-way), the rig's ping, 120 s, `--diag 1`, `--hint realtime`. Links 20 / 40 ms one-way,
loss 0.5 / 1 %: **H** = `--p0-rate 100mbit --p1-rate 50mbit`, **S** = `--p0-rate 20mbit --p1-rate 10mbit`.

| cell | row | links | rate | role |
|---|---|---|---|---|
| RT-H-n | D4 | H | none | sets R for RT-H-r; reported only |
| RT-S-n | D4 | S | none | sets R for RT-S-r and O1-S-r; reported only |
| **O1-S-r** | O1 | S | R_S | **scored benefit**: the stale-resend cut λ = ∞ cannot make |
| **RT-H-r** | D4 | H | R_H | **scored cost row** (Realtime on a fast link, the reading-R cell) |
| **RT-S-r** | D4 | S | R_S | **scored cost row** (standing queues) |

- **R per arm and link = 0.95 × that arm's mean iperf goodput (TCP payload, Mbit/s) over its own stage-1 no-rate rows on the same
  link** (`RT-H-n` → R_H, `RT-S-n` → R_S), computed on the VM from the rows (`rates.txt`), no hand-set value. Provenance: the README
  rule as a user applies it ("set the limit to about 0.95 of" the measured speed), per arm as `reg-ladder.md` and
  `reg-triangle-proof.md` §1 applied it.
- **Unit, stated and not corrected:** the limiter counts inner IP bytes, iperf reports payload; payload / IP at Realtime is MSS / PMTU
  = 446 / 498 = 0.896 (`rate-pin.md`), so R is about 0.85 × the IP-byte speed. Each rate row reports goodput / R in payload and in
  IP bytes (its own `ss.txt` MSS / PMTU).
- **Known about the rate cells (ladder):** at Realtime 100+50 with a rate the entrance held the download near 20 Mbit/s whatever R
  was (`backlogged=0`), and the content delay was 22.9 ms with ln d_mean sd 0.0033 (MR). So RT-H-r is close to unqueued: λ = 124
  lies above the symmetric band edge 99 (paper §3.9, "Degenerate"), and few resends are predicted to be given up there.
- **Copy and scrub** as `content-row.md` U3 plus every `[GIVEUP*]`, `[DPRICE]`, `[ORDER]` and the last `[CTLD]` of both logs, and
  `content-recv.txt` for the O1-S-r rows (outage windows); grep for the VM user, host, IP and home prints 0.

## 3. Scored metrics and clauses (B − A on arm means; band95 = the wider of the registered band and the session's own pooled band)

Score U = ln g − 50·ln d̄ on the **content flow** (g its delivered rate, so Δ ln g = Δ ln σ_dlv at a paced source; d̄ its arithmetic
mean one-way delay, `content_stream.py`'s `ln_d_mean`). The inner TCP is **reported only** (owner 2026-12-26; λ gives up its
packets too and it resends them late, paper §3.9 Open).

- **C1 benefit, O1-S-r:** Δ ln d_mean (whole row) below 0 beyond its band. Also reported with bands: the dark-window and the 30 s
  after-window ln mean delay (by send time, as `lambda-sweep.md`), d_p95.
- **C2 rails, every scored cell:**
  - delay rail: Δ ln d_mean + band < ln d_max(50) = ln 1.129 = 0.121 (d_max(δ) = 1.25·0.95^(1/0.5 − 1/δ), the declared rail);
  - goodput rail: Δ ln σ_dlv − band > ln 0.95 = −0.0513 (content delivered rate; at a paced source the delivered share).
  A broken rail is a TRADE for the owner, not a merge.
- **C3 cost (σ), every scored cell:** Δσ and lost per row reported with sign against the prediction (§5); σ above A is a defect
  finding (a give-up cannot add delivery).
- **Verdict per cell** (brief-common): SAME / WINS / DOMINATES merge; LOSE blocks; a broken rail is a TRADE. **Merge rule:** O1-S-r
  WINS (C1) and RT-H-r and RT-S-r SAME or better, no rail broken, C0 and C2 clean on every row. Anything else goes to the owner.
- **Reported, not scored:** inner-TCP goodput (ln, Mbit/s, goodput / R), `retrans.txt`; ping p50/p95; give-ups and floors per row,
  `floor_late`; the λ* distribution per cell (survival at 124, at the band edges); content d_p50/p95/p99, late counts, reorder;
  the no-rate cells RT-H-n and RT-S-n as contrasts (the ADR's no-rate numbers, beside `lambda-sweep.md`'s 124.45 arm).

## 4. n (rule: smallest n per arm with t(2n − 2)·sd_up·√(2/n) ≤ the clause's margin, sd_up the 95 % upper confidence limit of the null sd at its df; never below 6)

| cell | binding clause | null sd (df), source | margin | n per arm |
|---|---|---|---|---|
| RT-H-r | delay rail | ln d_mean 0.0026 (10), ladder VR→MR own pooled | 0.121 | 6 (floor) |
| RT-H-r | goodput rail | σ: `lost` sd 5.6 per 66 000 (54), `rhoid-bands-vm1-rt.txt`, no rate (no rate-set σ null on VM1) | 0.0513 | 6 (floor) |
| RT-S-r | delay rail | no VM1 rate-set source; VM2 tdrain RT-S 0.151 (46) as a placeholder only | 0.121 | 6 to 39; stage 1 sizes it |
| O1-S-r | benefit C1 | ln d_mean sd_up 0.4687 (11), `dp-s0b.md` O1-S, **no rate** (no rate-set O1 null exists) | 0.592 = the low end of `lambda-sweep.md`'s O1-S effect at 124.45 (−0.705 [−0.819, −0.592]) | 7 |
| O1-S-r | delay rail | same sd | the rail is one-sided against a predicted −0.7: band < 0.121 − (−0.592) = 0.713 | 6 |
| RT-H-n, RT-S-n | none (they set R) | | | 6 (floor; R needs the mean only) |

- **Two stages, one re-estimate** (`reg-triangle-proof.md` §4): stage 1 at 6 per arm per cell (O1-S-r at 7); then per scored cell
  n_final = max(n_src, n_own), n_own by the same rule from the stage-1 pooled sd at its df; top-ups frozen in an addendum before they
  run. A clause whose band at n_final still exceeds its margin is reported UNRESOLVED, not run longer.
- **The sources are no-rate (O1-S, σ) or another VM (RT-S):** the n above is a floor; the re-estimate decides. A rate is expected
  to tighten delay (ladder: MR sd 0.0033 against M's 0.34), so the O1-S-r n is not expected to grow; that is a prediction, not a rule.
- **Hours** (row about 205 s with the 5 s gap, S links; 178 s H): stage 1 = 2 arms × (6 + 6 + 7 + 6 + 6) = 62 rows ≈ 3.4 h, plus
  builds (two arms, ≈ 11 min each) and smoke. One session for stage 1; top-ups (if any) in a second, the session as a block
  (ABBA inside it, no contrast across sessions).

## 5. Predictions (registered with their inputs)

- **P1 (O1-S-r, WIN).** Δ ln d_mean ≈ −0.7 and the dark-window delay down from ≈ 145 to ≈ 45 ms, at a cost of ≈ 0.9 % of the row's
  packets (≈ 3 % of the dark window): `lambda-sweep.md` O1-S at 124.45 without a rate. The rate holds the download below O1's
  18 Mbit/s (R_S ≈ 0.95 × 15 ≈ 14 Mbit/s payload), so the queue behind the outage is shorter than in the sweep; the effect is
  predicted smaller in size, same sign. Goodput rail: Δ ln σ ≈ −0.009, well inside −0.0513.
- **P2 (RT-H-r, SAME).** Delay within its band (λ = 124 above the unqueued band edge 99; the rated row has no standing queue);
  Δσ ≈ −0.0002 (`lambda-sweep.md` RT-H at 124.45 without a rate: −0.00021), inside the rail.
- **P3 (RT-S-r, SAME or a small WIN).** No source: delay band from stage 1; Δσ ≈ −0.0003 (RT-S at 124.45 without a rate: −0.00027).
- **P4 (witness).** B: `[DPRICE] lambda=124` both ends, C2 holds, give-ups > 0 on every O1-S-r row; A: zero give-ups and floors.
- **P5 (inner TCP, reported).** Lower on B where give-ups happen (sweep at 124.45 without a rate: −17 % RT-H, −23 % O1-S, 0 % RT-S);
  at a rate, the ladder's PAWS-bound ≈ 20 Mbit/s download may hide it.

## 6. Sessions (VM1; RUNBOOK §0)

Builds, smoke (one row per arm of RT-H-n and O1-S-r at the smoke row's own R, unscored, `SMOKE-OK` needs every C0 witness and C2),
then stage 1: the no-rate cells first (they set R; `rates.txt` written before any rate row), then the three rate cells with the
arms in ABBA and the cell order rotated per pass. Each session ≤ 5 h (`timeout 17400` on the VM, a waiter, an until-loop on the
host, `CHAIN-DONE` last in `chain.log`); no row starts within 400 s of the deadline; VM idle before and after. Two failed or VOID
rows in a row stop the session (`RIG-BROKEN`), an operational guard, not a scoring rule. Never shorten rows or cut n.

## 7. Scoring

`gscore.py tree <pack> --lm 124` (C2 and the λ* curve, the A arm with `--lm inf`), `content_stream.py bands` for σ, ln d_mean and
the outage windows, the ladder scorer's contrast form for the B − A bands (pooled within-cell sd, df = 2n − 2). The scored-cell
table per §3, then the reported block. Write-up `docs/results/lambda-rt-vm.md`; roadmap node updated in the same push.

## 8. Not tested here

- A v13 peer against a v14 one (host-tested: `a_v13_handshake_is_refused`, `handshake_refuses_an_old_peer_at_v14`).
- perf objects at Realtime (an object caller's λ is ∞ unless declared; the named point reaches tunnel traffic only, through `config::tunnel_config`; host-tested: `perf_objects_default_to_lambda_inf_and_honour_a_declared_value`, `sim_delivery_price` `a_perf_object_at_realtime_completes_under_loss`). The rig runs `raptorpath run` (the tunnel), so arm B's rows take 124.
- Auto and Bulk (λ = ∞ on both arms; sim traces byte-identical across the named-point commit).
- Realtime without a rate is reported, not scored (owner 2026-12-30, reading R).

---

# ADDENDUM (coordinator's brief 2026-12-30; settles the draft's open items; this addendum and the draft above are one registration)

## A1. Arms, as built
- **A** = github `main` 31d6551b10b794c00d9712ba24a1d88102be7b62 (tail-sweep fix merged; wire v13; named lambda at Realtime inf). Tar sha256 `9d8d8fea37f12d53643831e8f19517cc4b7d059c25454747e336245aca5e86d5`. Binary sha256 `3907e44e30505d7b28c201b321009c54e02f1df7734f8a8fcae2696b795fcf88`.
- **B** = branch `lambda-rt` e37b07df9bffac929318aa56748e25481f332c86 (the merge of github main 31d6551b into lambda-rt 6c74f986, plus one commit of merge fallout in raptorpath-wasm tests and the visualizer UI gate, no engine file; the first build from the merge commit 7c2064d6 gave the identical binary sha256, and the smoke ran on it; ADR-0099; wire v14; named lambda at Realtime 124). Tar sha256 `ea77101dacfeb3e73877eb4501f09cdfcfc37e43f94d500e29b7a9afae4f3ebf`. Binary sha256 `79ed9f4a6da83d4145a46d1182e01c56e714f9e97cb62becbd8ea38a8ed37e87`.
  Diff A to B = the ADR-0099 change only (the merge brings main in, so nothing else differs).
- Each built on VM1 from `git archive`, tar sha256 checked on both ends, `--release --locked -p raptorpath --bin raptorpath`, fresh target dirs. Rig = B's `tools/soak` (`intake_rows.sh`, `content_stream.py`) for both arms, from `src-B` on the VM.
- Kit (on-VM scripts, sha256 of `kit.list` in `kit.sha`: see kit.sha in every pack): `build.sh witness.py gscore.py driver.sh reest.py chain.sh launcher.sh pack.sh`; host scorer `lrtscore.py` (not on the VM). Copy in `SP\release\lrt-kit\`.

## A2. What the draft left open, settled
1. **R per arm and link is computed on the VM, in the same session, before any scored row.** Calibration block (unscored): cells RT-H-n and RT-S-n, both arms, 6 passes x 4 rows = 24 rows, no rate, diag 1 (the scored rate rows run diag 1).
   R = 0.95 x the arm's mean iperf goodput (TCP payload, Mbit/s, `sum_received`) over its WITNESSED rows of that cell, printed to 2 decimals, passed as `--rate-limit R` (the limiter counts inner IP bytes; the unit
   note of the draft section 2 stands, not corrected). A cell/arm with fewer than 3 witnessed rows stops the session (`CALIB-FAIL`). The driver writes `rates.txt` and `addendum-R.txt` (R per arm and link, registration sha256, kit sha256)
   with the line `FROZEN <UTC>, before any scored row` BEFORE the first scored row; stage 2 reads the frozen `rates.txt` and never recomputes it. The calibration rows are scored nowhere (reported as contrasts only).
2. **Frozen here (host, before launch):** arms and shas above, the kit, the rig, the cells, the rail and verdict rule of the draft section 3, the n rule of the draft section 4, the order rule (A5). Then the on-VM FROZEN line of A2.1 freezes R.
3. **Witness per row (VOID rows are logged, not re-run, not scored; `witness.py`):** meta (`bin_sha256` = the arm's, `hint=realtime`, `diag=1`, `rate_limit` = the cell's, no config file); both logs `protocol_hint: realtime` and
   `handshake complete local_version=V peer_version=V` with V = 13 (A) or 14 (B) (the protocol version line); `[DPRICE] lambda=inf` (A) or `lambda=124` (B) and `[ORDER] hold_s=0` on both ends; `[GIVEUP-L]` tick lines with judged > 0;
   rate echo: the `[ENTR]` `seam_mbit` median equals R (+-0.01) over >= 20 lines on both ends (0 on a no-rate row); the content gate (marker, margin >= 4 s, UdpNoPorts 0); A: no give-up and no floor (gscore C1, A); B: C2 at 124 (gscore). O1 rows: both events lines.
   Operational guard (not a scoring rule): two failed or VOID rows in a row stop the session (`RIG-BROKEN`).
4. **Scored cells and metrics, verdict rule: as the draft sections 3 and 5**, B - A on arm means; scorer `lrtscore.py`: sessions are blocks, B - A within each block, combined with weights n_A n_B/(n_A + n_B), band from the pooled within arm x block sd; band95 = the wider of that and the
   registered band (registered null sd_up: RT-H-r ln d_mean 0.0026 at df 10, RT-S-r 0.151 at df 46 (placeholder, VM2), O1-S-r 0.4687 at df 11, ln sigma 5.6/66000 at df 54). U = ln g_kBps - 50 ln d_mean (content flow).
   SAME / WINS / DOMINATES merge, LOSES blocks, a broken rail (delay: delta + band >= ln 1.129; goodput: delta ln sigma - band <= ln 0.95) is a TRADE for the owner. Merge rule: O1-S-r C1 WINS (delta ln d_mean + band < 0) and RT-H-r and RT-S-r SAME or better, no rail broken, C0 and C2 clean on every row.
5. **Order rule (no free choice):** calibration pass p (1..6): rows in the fixed sequences of `driver.sh` `order4` (cell and arm order alternate, reversed on alternate passes). Scored pass p (1..6): the cells rotate by (p-1) mod 3 over (O1-S-r, RT-H-r, RT-S-r); within a cell the
   arm order is A,B when (p + j) is even and B,A when odd (j = the cell's position in the pass); pass 7: O1-S-r only. Session 2 continues the numbering (pass 8..) with the same rule over the cells that still need rows.
6. **n: two stages, one frozen re-estimate, automated on the VM** (the draft section 4). Stage 1 (session S1) = the calibration block + 6 scored passes (O1-S-r 7). Session S2 is launched on the VM keyed on S1's `CHAIN-DONE` (or S1's dir gone) and a complete S1 (`DRIVER-DONE`, `rates.txt`):
   `reest.py` computes per scored cell n_final = max(n_src, n_own), n_own = smallest n >= 6 with t(2n-2) sd_up sqrt(2/n) <= the margin, for each clause: delay rail 0.121 (RT-H-r, RT-S-r), C1 0.592 and delay rail 0.713 (O1-S-r), goodput rail 0.0513 (all three; metric ln sigma);
   sd_up = gscore's 95 % upper limit of the pooled within-cell sd at df (n_A + n_B - 2) of the stage-1 witnessed rows. Top-ups = n_final minus the cell's smaller witnessed arm count. The computed table, written to `addendum-topups.frozen.txt` with
   `FROZEN <UTC>, before any top-up row`, is the freeze of the top-ups (it runs before any S2 row). A top-up pass that cannot finish before the driver's hard stop (16000 s) is not started; its cells are then UNRESOLVED by time (logged `TIME-STOP`), the registered "UNRESOLVED, not run longer".
7. **Smoke (unscored, before the freeze, own dir):** 6 rows, one per arm of RT-H-n and RT-S-n, then O1-S-r at 0.95 x that arm's smoke RT-S-n goodput. `SMOKE-OK` needs every row witnessed (all of A3) and the B O1-S-r row's give-up gauge acting. (Two rows beyond the draft's four, so the rate row runs on its own S link.)
8. **Sessions:** S1 and S2 on VM1, each under `timeout 17400`, chained on the VM by `launcher.sh`; `CHAIN-DONE` last in each `chain.log`; no row starts within 400 s of the hard stop; the VM is idle after S2. Packs: `~/lrt/S1/pack.tar.gz`, `~/lrt/S2/pack.tar.gz`.
9. **Scoring (host, after S2's `CHAIN-DONE`):** `python -I lrtscore.py <untarred S1 pack> <untarred S2 pack>` in `SP\release\lrt-kit\` (rows, gauge, contrasts with bands, clauses, MERGE-CLASS or not); `python -I gscore.py tree <pack> --lm 124` for the A/B C2 and lambda* curve per pack (A cells print their own `--lm inf` through the row's arm); ping, retrans, ss.txt MSS/PMTU read from the pack for the reported block.
   Write-up `docs/results/lambda-rt-vm.md`; roadmap update by the coordinator.

## A3. Smoke result (unscored, `~/lrt/smoke`, 2026-12-30 16:46-17:04 UTC)
6 rows (RT-H-n, RT-S-n, O1-S-r, A and B each) all WITNESS (version 13/13 on A, 14/14 on B, DPRICE inf/124, rate echo, gate); smoke R_S: A 14.50, B 14.31 (one row each, not the scored R); B's O1-S-r row gave up 1403 entries (the gauge acts), A none.
Kit sha256 (sha256 of kit.list, on the VM): 9ac549561d8e3e2db2fdc4075d2fdd9f6a256d6765fdf7d21a23ce82712d5e2d

FROZEN 2026-12-30T17:16:51Z, before any scored row (the calibration block that sets R is unscored; R is frozen on the VM by addendum-R.txt before the first scored row): sha256 of this file above this line: 192ef1d8fb1a22dfcd2f9bdb9d0b1c54d7c211889af216735aa84d8466b2999f
