# VM registration: the rejoin handshake's initial RTT from the leg (one change, O1v)

Status: **FROZEN** at tag `rejoin-hs-frozen`, 2026-12-08, revision 2, after review `rvhs` (REVIEW2: FREEZE-OK) and its hardening items. No row has run. Session token `rejoin-5`. From here only the rehearsal's pins (the tools-manifest hash and the realised draw sha `a37280f5…`) are filled.

CI on the frozen harness and engine: run 48134341932 on `c1f3c940`, every job green. The `rejoin-5` stub cases (rehearse, full) also pass.

Revision 2 follows review `rvhs` (`scratchpad/rvhs/NOTES.txt`) and the coordinator's decisions:
- **B1:** rebased on main `56515cb3`, which has the in-flight fix, then main `a28cf7ee` merged in (section 8). The branch is now `rejoin-hs-2`, because the old `rejoin-hs-main` could not be force-pushed.
- **B3:** the engine now latches srtt at the death verdict (section 1). The scorer reads a ceiling bind as its own NOT SHOWN token.
- **B2:** the rig pins the leg's neighbour entries (section 4), and step 6 refutes only on evidence for the cold ladder (5.2).
- **Smaller items:** listed in 5.2 and 5.3.

One change under test (`CLAUDE.md`, "One change per VM session"): the rejoin handshake starts from the leg's own RTT instead of quinn's cold start. BASE = main (`a28cf7ee`), CAND = `rejoin-hs-2`. The session scores the owner's rejoin lines on CAND, plus the one quantity this change should move. Everything else is reported.

## 1. The change and its law

Derivation: paper §5.12 (`docs/fec-arq-model.md`) and `docs/derivations/leg-rejoin-owner-loop.md` §3.9.

```text
   rtt0_i   =  clamp(srtt_i, 1 ms, 333 ms)        at both ends: the attempt's dial, the candidate's accept
   srtt_i   =  the leg's published RTT latched at that end's death verdict (no latch: the published value; none: R₀)
   PTO₀,i   =  3·rtt0_i                           the first probe timeout before any RTT sample
   L(rtt0)  =  { 3·rtt0·(2^j − 1) : j ≥ 1 } ∩ [0, T_a)     the client's Initial probe times after an attempt's start (T_a = 2 s)
```

A lost first-flight round costs PTO₀·2^(n−1) more, so 3·srtt instead of 1 s. On BASE, L = {0.999 s}: an attempt whose Initial is lost probes once, at 1 s, and is released at T_a. On CAND at srtt = 12 ms, L = {0.036, 0.108, 0.252, 0.540, 1.116} s.

**The latch (revision 2).** The rejoin's srtt is the value at the death verdict, not the value when the attempt starts or the `Incoming` arrives. The old generation is still open after the restore, and its first ACKs sample the whole stall. On the stored rows rj4 s950, s214 and s476, the server's old-generation RTT read 288, 559 and 586 ms at the swap. A server reading srtt at `Incoming` time would clamp at 333 ms and get no gain. The text is in paper §5.12's srtt_i row and in `leg-rejoin-owner-loop.md` §3.9 ("Both ends"). Red, then green: `io_owner` unit test `rejoin_srtt_is_latched_at_the_death_verdict_and_cleared_at_a_new_generation` (commit `07124014` red, `ed97027d` green). Latched at 12 ms, then a published 500 ms, the rtt0 input reads 12 ms with no ceiling bind. A new generation clears the latch. With no latch, the published value is used; with no publish, the cold start. A `sim_rejoin` test that makes the old generation's post-restore sample inflate srtt before the candidate starts was not built; the unit test is the red test.

`git diff github/main rejoin-hs-2 -- raptorpath/src` holds only this change: `io_owner.rs` (rtt0 and its latch, the per-attempt configs, the gauges, `HsTxSocket`) and `quic.rs` (the `[RJ]` fields). The +/− lines of the first part are identical to `4634a918..01469035`, the branch as reviewed before both rebases.

## 2. Why the prediction is not "early-drop rows only"

The brief's class was "the handshake falls on rows whose seed's early drops hit it, unchanged elsewhere". The stored rejoin-4 rows show that this class is too narrow. On 5 of the 12 rejoin-4 M rows (binary 648c900d, main's rejoin), the attempt that swapped was **pending at the restore**: its Initial had left in the blackout. It completed on its 1 s probe, whatever the seed. Phase plus return was 1.03 to 1.10 s on s214, s476, s817 and s197, three of which have no early drop. The change moves that probe to the next point of L(rtt0). So the return changes on every row whose restore falls before the attempt's last probe, with no loss after the restore. Depending on the phase, it can be shorter or slightly longer.

The seed class is also a poor predictor of a lost round. On rejoin-4, s476 (drop at skb 20) and s197 (skb 7) lost no round. s774 (no drop in 60) lost one (1.05 s). Only s215 (skb 12) fits. Which skb the handshake meets is not settled (§3.9: the off-call and first-rx counts differ by 7 to 8 skbs, and the ARP-queue candidate is open).

So the registered prediction is **per row, a formula in the row's own phase and `hs_rtt0`**. The seed's drop indices and class are registered and reported, but they decide nothing.

This still tests the brief's claim, that a lost handshake round costs 3·rtt0 instead of 1 s. An attempt pending at the restore has lost its first round, because its Initial left during the blackout. So every row whose restore falls before that attempt's next probe is a lost-round row, whatever the seed. The phase, which the onset sets (section 4), decides how much of that round is still to be waited out after the restore.

**Unless the kernel held the Initial (review B2).**
- On rj4 s950 and rj3 s662, the joined connection's bytes are the clean value: the client never retransmitted. Yet the handshake completed 0.68 s and 0.90 s after the attempt's start, before BASE's only probe.
- The server shows two incomings at the return on those rows, and on rj4 s214 and s476.
- So a blackout-era Initial was delivered after the restore.
- The inferred holder: netem's 100 % loss also drops ARP, so the client's neighbour entry fails and its queue holds packets until the next solicit.

The rig now pins the leg's neighbour entries for this session (section 4). The scorer reports the server's incomings at the return per row (`inc_at_ret`), so the rate is seen on both arms.

## 3. The reading, per row (both arms, from the logs)

- t_e: the restore (the injector's `[BLACKOUT] off` `wall_after`).
- d: the client's death verdict (its `path timed out` log line).
- ph = (t_e − d) mod T_a: where the restore falls on the client's attempt grid (`phase_from_stamps`).
- ret_c: the client's logged return, i.e. its first `path recovered` line minus t_e.

Predicted reading at n = 0 (no round lost after the restore):

```text
   W(ph, rtt0)  =  min{ x ∈ L(rtt0) ∪ {T_a} : x ≥ ph } − ph          wait from the restore to the next client send that can complete a handshake
   ret_c        ≈  W(ph, rtt0) + c,     c ∈ [−0.05, 0.15] s            c: the clean handshake and proof exchange plus wake latency
   e_cand = ret_c − W(ph, hs_rtt0_c)        e_base = ret_c − W(ph, 0.333 s)
```

The T_a term is the next attempt, which starts on the grid and sends its Initial at once.

**On CAND rows the ladder is anchored at the swapping attempt's measured start**, not at the grid:
- s_real = the client's last `rejoin QUIC handshake` line's wall stamp minus its `hs_us`;
- ph_real = t_e − s_real;
- W_cand = W(ph_real, `hs_rtt0`). The 0 rung is included, so an attempt that started after the restore (ph_real < 0) waits −ph_real.

The real start lags its grid tick by the owner's wake latency, up to about 0.07 s on the rejoin-4 rows. On BASE that lag only adds to c, because the one rung is 1 s away. On CAND, rungs sit at 0.108 and 0.252 s inside the window, and a 0.07 to 0.10 s lag would move a row onto the rung before. That turns a working CAND into a median e_cand of about −0.03 to −0.08 s on this draw, a false REFUTED.

On CAND rows, W_base and the separation (5.2) are read at ph_real too, so both ladders see the same inputs. The window is selected on the grid ph, the registered phase. BASE rows have no gauge and use the grid ph, and their lag stays inside c. Provenance:
- L and T_a: the law (§1).
- `hs_rtt0`: measured, from the client's final `[RJ]` token on the CAND row.
- The band for c: measured on BASE. The 9 rejoin-4 M rows with no lost round read c = 0.029 to 0.121 s (section 7). The band adds 0.03 s above and 0.05 s below.

`n_obs` is reported, never deciding. It counts the ladder points passed beyond the n = 0 point (with the next attempt's ladder appended at T_a).

**Discrimination.** In the window ph ∈ [0.05, 0.50] at srtt = 12 ms, the two ladders differ by at least 0.46 s. BASE waits 1 − ph ≥ 0.50 s, and CAND waits at most 0.54 s − ph (its rung 45·rtt0). At other srtt, a row whose ph falls just above a rung near 0.4 s waits for the next rung at about 0.85 s, and then separates by as little as 0.15 s. Example: srtt = 9.1 ms, rungs at 0.41 and 0.85 s. Over a spread of phases the median separation stays large.

Outside the window the ladders coincide or nearly do. For ph > 1.116 s both arms wait for the next attempt. For ph between 0.54 and 1.0 s they differ by 0.116 s at 12 ms. That is why the session puts most rows in the window, and why HSPRED checks the separation from the rows' own inputs before it reads any outcome (5.2).

## 4. Stage O1v, the draw

- **Cell:** as registration 3 (c2-100 single leg, hint `auto`, ρ = 1, 6 Mbit/s, 90 s of data; blackout of leg 0 c2s, D = 27 s).
- **Neighbour pin (this session only).** On every rejoin-5 row, both arms, the leg's neighbour entries are pinned as permanent in both namespaces for the whole row (`ip neigh replace … nud permanent`; switch `LD_NEIGH_PIN=1`, set by `loopdiag_rejoin.sh` for rejoin-5 only).
  - At the restore the injector prints each namespace's `ip neigh show` for the leg as `[NEIGH]`. A row whose entry is not PERMANENT at the restore, or that has no `[NEIGH]` line, is `VOID-WITNESS` and replaced under the cap. The rehearsal's real-tc check shows the pin holding across a blackout.
  - Why: a real outage does not black out the first hop's ARP, and the unpinned rig's neighbour queue can deliver blackout-era packets after the restore (section 2).
  - **This changes the rig for this session only. Every earlier outage session (rejoin-1 to rejoin-4, the O-stages) ran unpinned**, and their rows are not comparable on handshake timing. The replay's stored rows are unpinned too.
- **Arms:** every group runs CAND (`M`, scored) and BASE (`B`, reported) on one netem seed and one onset. That makes 12 groups and 24 rows, with at least 10 valid CAND rows.
- **Fresh draws, new rule:** registration 3's rule (the date and its day digit) would repeat today's 20261208 / 8082. So `DRAW_SEED = 202612085` and `ORDER_SEED = 8085` (the date and the session number), set before any pattern was computed.
  - The seed generator is `random.Random("202612085/o1v").sample(range(100, 1000), 900)`, walked in order.
  - The 18 seeds of every earlier O1v draw (rejoin-3, rejoin-4) are excluded.
  - Groups 0 to 7 take the first 8 **clean** seeds (no modelled drop in skbs 1 to 20 after the restore, `netem_ge.py`). Groups 8 to 11 take the first 4 **early** seeds (a drop in skbs 1 to 20).
- **Onsets (the phase is set through the onset):** the restore's phase on the stored rejoin-4 rows is ph = (onset − 18.89) mod 2 within ±0.03 s, on all 12 rows. So groups 0 to 7 draw onset = 21.00 + 0.30·u, which puts ph at about 0.11 to 0.41 s, in the window. Groups 8 to 11 draw onset = 20.00 + 2.0·u, any phase, as registration 3. u comes from `Random("rejoin5-onset:202612085:o1v:<rep>")` and is shared by both arms of a group.
  - The phase is the engine's (the client's death tick).
  - The change does not touch the death path: `leg-rejoin-owner-loop.md` §5.1 states identity up to the first death.
  - The window is read from each row's realised ph, not from its group. A missed onset only costs window rows.

| group | seed | class | arms (run order) | onset (s) | drops in skbs 1-60 after the restore | ph_pred (s) | W_cand12 (s) | W_base (s) |
|---|---|---|---|---|---|---|---|---|
| 0 | 450 | clean | M, B | 21.27 | none | 0.380 | 0.160 | 0.619 |
| 1 | 482 | clean | B, M | 21.05 | 45-48 | 0.160 | 0.092 | 0.839 |
| 2 | 513 | clean | M, B | 21.15 | 45, 46 | 0.260 | 0.280 | 0.739 |
| 3 | 281 | clean | M, B | 21.02 | none | 0.130 | 0.122 | 0.869 |
| 4 | 948 | clean | B, M | 21.22 | none | 0.330 | 0.210 | 0.669 |
| 5 | 957 | clean | M, B | 21.16 | 60 | 0.270 | 0.270 | 0.729 |
| 6 | 261 | clean | M, B | 21.08 | none | 0.190 | 0.062 | 0.809 |
| 7 | 458 | clean | B, M | 21.01 | 56, 57 | 0.120 | 0.132 | 0.879 |
| 8 | 856 | early | M, B | 21.63 | 12, 17 | 0.740 | 0.376 | 0.259 |
| 9 | 452 | early | M, B | 21.70 | 9, 10 | 0.810 | 0.306 | 0.189 |
| 10 | 477 | early | B, M | 21.48 | 4, 5 | 0.590 | 0.526 | 0.409 |
| 11 | 871 | early | M, B | 20.99 | 17-22 | 0.100 | 0.008 | 0.899 |

Predicted at 12 ms: nine window rows (groups 0-7 and 11). Their median W_base − W_cand is 0.75 s, so `sep` is well above 0.25. Their median W_cand is 0.13 s, so CAND's median window return is about 0.2 s against BASE's about 0.85 s. Groups 8-10 sit at ph 0.59-0.81, where CAND waits for its 1.116 s rung and BASE for its 0.999 s rung: CAND is predicted about 0.12 s slower there. That is the "can rise" case of section 2, and it is reported, not scored.

`REJOIN-DRAW o1v sha256=a37280f5af8fc8d43ffd01cee5c2e8598943a58479d97b689695fd7d5fd1f832` (`RJ_SESSION=rejoin-5 python3 tools/l1/plan_rejoin.py draw o1v`). In the table:
- `ph_pred` is (onset − 18.89) mod 2.
- `W_cand12` is W at rtt0 = 12 ms.
- `W_base` is W at 333 ms.

The row's own ph and `hs_rtt0` replace them when it is scored.

## 5. Scoring

### 5.1 The owner's rejoin lines (CAND, HARD per run; unchanged from registration 3 §2, §5.1, §5.2)

These are `complete`; `deaths` (at most 1 per end); `lost` (no attempt lost or displaced after the restore, read literally, any cause, with the ε = 0.1 s band reading UNKNOWN); `return` (per row ≤ 4.5 s); and the median logged return over the valid CAND rows ≤ 2.52 s. The labels are as registration 3 §7: REFUTED, GUARD-BLIND, NOT SHOWN, REFUTED on the median, else HOLDS (`REJOINSTAGE stage=o1v arm=M`). The `fs_over` stop stays on CAND. BASE rows read the same clauses, reported only.

The stratified onset does not weaken these lines. Each one is per run, and the median return over the window rows is predicted lower on CAND, not higher.

### 5.2 The change's prediction (`HSPRED`, CAND)

Read on every valid CAND row:
- **witness:** asked at the client if `attempts` ≥ 1, and at the server if `cands` ≥ 1 (a candidate was started; an `Incoming` refused at the session's end starts none). It FAILs on any of these:
  - `rtt0_cold` > 0;
  - `hs_rtt0` absent or 0;
  - `hs_rtt0` < 1 000 µs;
  - a missing `rejoin QUIC handshake` line at an end whose final gen ≥ 1.
  A ceiling bind (`rtt0_hi` > 0 or `hs_rtt0` = 333 000) is the clamp working, not a FAIL. It is the `CEILING-BIND` token of step 3 below.
  - A revival row is valid under registration 3 (session B s399). On such a row the old generation returns before an attempt lands, so the server may have no `Incoming` (it prints `hs_rtt0` 0) and neither end logs a completed handshake. Those parts are not asked, and the row's other ends are still checked.
  - The `rtt0_lo` bind fraction is reported per end.
- **`hs_tx`** (client, B_dead both ways): with `d = 2 + 2·#{j ≥ 1 : 3·rtt0·(2^j − 1) < T_a}` (12 datagrams at 12 ms):
  - the upper side, as `sim_rejoin` T4: `hs_tx ≤ attempts · d(hs_rtt0) · 1 350 + 6 000`;
  - the lower side, as T9 with one rung of tolerance: `hs_tx ≥ abandoned · (d − 2) · 1 200`, and `hs_tx > 0` when abandoned ≥ 1.
  
  Both sides are scored, so a dead gauge cannot pass. BASE's cold ladder sends 4 datagrams per dead attempt, against 10 on the lower side at 12 ms.

`HSPRED` is the first of these that applies:
1. **REFUTED:** a valid CAND row fails `witness` or `hs_tx`.
2. **NOT SHOWN:** `witness` or `hs_tx` is UNKNOWN on a valid CAND row, or fewer than 10 valid CAND rows.
3. **NOT SHOWN, `CEILING-BIND`:** a valid CAND row binds the clamp's ceiling at an end that started something. The bind fraction per end is printed. A law pinned at its clamp needs the owner's verdict, so this goes to ASK, never NO-MERGE. `HSBIND` prints the bind fractions on every session. The server's denominator is `cands`, which is the most candidates held at once, not the number started. With two candidates in a row the server fraction can read above 1. It is reported only.
4. **NOT SHOWN:** fewer than 6 window rows. A window row is a valid CAND row with 0.05 ≤ ph ≤ 0.50 that is not a revival and that has a measured start (a handshake line). Excluded revivals are counted.
5. **NOT SHOWN:** median over the window rows of (W_base − W_cand) < 0.25 s. The two ladders do not separate at these rows' phase and `hs_rtt0`, so the rows cannot tell the arms apart. This is read from the inputs only, before any outcome.
6. **HOLDS** iff median over the window rows of e_cand ∈ [−0.05, 0.15] s. CAND's returns then follow its own ladder, and with step 5 passed, not BASE's.
7. **REFUTED** iff median e_base over the same rows ∈ [−0.05, 0.15] s **and no valid CAND row reads `inc_at_ret` ≥ 2**: the cold ladder explains CAND's rows. On those rows e_cand ≈ +(W_base − W_cand) + c (revision 1 had the sign wrong).
   - If a CAND row did see a blackout-era packet under the pin (`HSINC arm=M inc_ge2` > 0), the inferred holder is not removed, and a held packet rather than the build may set the return. The reading is then **NOT SHOWN**, so ASK, with the rows named.
8. Else **NOT SHOWN** (`neither ladder`): the measurement model failed, which is a lost round, a held packet or a revival not caught above. This goes to ASK.

Reported:
- per row: `HSROW` with ph, rtt0, W_cand, W_base, ret_c, e_cand, e_base, n_obs, class, burst; on CAND rows also ph_real, the gauges and `sw_lag`. `sw_lag` is the `rejoin QUIC handshake` line's stamp minus `hs_us`, against the grid start of the swapping attempt. It shows that the gauge's handshake is the swapping attempt.
- the BASE control `HSBASE`: median e_base over BASE's window rows, predicted in [−0.05, 0.15].
- per row `swapped=pending|next` (did the attempt pending at the restore swap, or the next one) and `inc_at_ret` (the server's incomings at the return, on rows with a pending attempt; 2 or more means a blackout-era packet arrived). `HSINC` counts them per arm.
- the latch's reading, per CAND row and end: `rtt_pre` (that end's last published wire RTT, `wrtt` on its last `[DIAG]` line before the onset, in ms) and `latch_d` = `hs_rtt0` − `rtt_pre`. With the latch working it reads about 0 (the replay's s817 with gauges injected at 12 ms reads `rtt_pre` 12/12 and `latch_d` 0.0/0.0).
  - **The session will probably not exercise the latch.** The stored rows' published RTT reads 11 to 13 ms at both ends before and after the death verdict (review `rvhs`, REVIEW2). With the neighbour pin, the inflated post-restore sample that motivated the latch may not occur.
  - So `latch_d` near 0 shows the latch's input is the pre-outage value, not that the latch removed an inflated one. The unit test (section 1) is the latch's only red/green.
- `HSPAIR`: over the groups whose CAND row is in the window, the median of BASE ret_c − CAND ret_c, paired by group. This is the change's direct reading, reported only; predicted about 0.6 s.

### 5.3 Predictions (registered)

- **CAND window rows:** at srtt about 12 ms, ph 0.11 to 0.41 s, and n = 0, ret_c = W_cand + c is about 0.05 to 0.40 s. The median e_cand is about 0.05 s and the median e_base is about −0.6 s.
- **BASE window rows:** ret_c = 1 − ph + c is about 0.6 to 0.95 s.
- **Rows with a lost round:** a lost round costs CAND the gap to its next rung (0.29 s or 0.58 s at 12 ms; past 1.116 s, the next attempt). It costs BASE the rest of the attempt (2 − ph).
- **Paired seeds:** both arms of a group meet the same seed. Rows whose seed drops early are expected to lose a round on both arms, but that is not shown (section 2).
- **Witness:** `hs_rtt0` equals the leg's srtt at the death verdict, on every CAND row at both ends. That is 11.4 to 16.6 ms at the client and 11.1 to 13.0 ms at the server: the frozen values on the stored rejoin-4 rows (`rvhs`). `rtt0_lo`, `rtt0_hi` and `rtt0_cold` read 0. The latch removes the server's 288 to 586 ms post-restore samples from the input.
- **Pinned neighbour:** `inc_at_ret` = 1 on every row of both arms. No blackout-era packet is held. An `inc_at_ret` of 2 or more under the pin would refute the inferred holder, not the change.
- **`hs_tx`** per CAND row is about attempts × 12 × 1 200 B, about 100 to 130 kB for 7 to 9 attempts.
- **Owner lines:** every CAND row passes them. The median return falls from rejoin-4's 0.85 s (BASE binary) to about 0.3 to 0.5 s, because nine of the 12 rows (groups 0 to 7 and 11) are predicted to sit in the window.

## 6. Labels and the merge rule

`REJOINFINAL` is CAND's owner-lines label (5.1). `HSPRED` is the change's label (5.2). `MERGE-RULE rejoin-hs` is:
- MERGE iff both read HOLDS;
- NO-MERGE iff either reads REFUTED;
- else ASK.

No promotion line is carried or re-run. The change acts only from a leg's first death (`leg-rejoin-owner-loop.md` §5.1). Before that the binary differs only by the `HsTxSocket` delegation on every send, which is one first-byte test per segment (open point 3).

## 7. The replay (blocking; `tools/l1/test_s_rejoin_reg_hs.py`, run by CI)

The rejoin-5 scorer runs on the 18 stored O1v M rows of this cell: rejoin-4's 12 and rejoin-3's 6. Their logs are scrubbed to the lines it reads (`tools/l1/fixtures/rejoin/rj4_o1v_M_*`, `rj3_o1v_M_*`). They are scored as **BASE** rows, with the neighbour witness off because they predate the pin. They are binaries without main's in-flight fix, so the replay checks the scorer and the BASE ladder, not main's binary.

| row | ph (s) | ret_c (s) | e_base (s) | swapped | inc_at_ret |
|---|---|---|---|---|---|
| rj3 s534 | 1.756 | 3.203 | 2.959 | next | - |
| rj3 s662 | 0.071 | 0.827 | −0.101 | pending | 2 |
| rj3 s694 | 0.756 | 1.292 | 1.049 | next | - |
| rj3 s744 | 1.346 | 1.705 | 1.051 | next | - |
| rj3 s790 | 0.456 | 1.591 | 1.048 | next | - |
| rj3 s859 | 0.157 | 0.753 | −0.089 | pending | 0 (the server's line at the return still reads 0; its next line reads 1) |
| rj4 s193 | 1.168 | 0.866 | 0.034 | next | - |
| rj4 s197 | 0.199 | 0.831 | 0.031 | pending | 1 |
| rj4 s214 | 0.754 | 0.344 | 0.099 | pending | 2 |
| rj4 s215 | 0.203 | 1.840 | 1.044 | next | - |
| rj4 s234 | 1.985 | 0.044 | 0.029 | next | - |
| rj4 s415 | 1.460 | 0.591 | 0.051 | next | - |
| rj4 s476 | 0.826 | 0.247 | 0.074 | pending | 2 |
| rj4 s581 | 1.198 | 0.923 | 0.121 | next | - |
| rj4 s774 | 1.538 | 1.516 | 1.054 | next | - |
| rj4 s817 | 0.075 | 0.971 | 0.047 | pending | 1 |
| rj4 s950 | 0.497 | 0.184 | −0.318 | pending | 2 |
| rj4 s997 | 1.115 | 0.922 | 0.037 | next | - |

**Counts:**
- 9 of 18 rows read e_base in [−0.05, 0.15].
- The window (ph 0.05 to 0.50) holds 7 rows, 2 of them in band, with a median e_base of 0.031.
- 4 of the 7 pending rows read `inc_at_ret` 2 (`HSINC arm=B inc_ge2=4`): a blackout-era packet arrived on the unpinned rig.
- These rows are what review B2 found. Under revision 1's step 6 they would have made a correct CAND's label a coin toss. Under step 7 and 8 and the pin, they cannot refute it.

**Also checked:**
- The same rows scored as CAND read `witness` FAIL (no `hs_rtt0` where attempts started) and HSPRED REFUTED. The seat strings already keep a BASE binary out of the CAND seat.
- s817 with the CAND gauges injected reads ok, and reads FAIL on each FAIL case of 5.2.
- A ceiling bind reads `CEILING-BIND`. A server with incomings 2, cands 0 and `hs_rtt0` 0 is not asked.
- A revival row stays out of the window.
- `hs_tx` 0 FAILs.
- The 8 HSPRED branches and `final` are exercised.
- The `[RJ]` format of `quic.rs` parses.
- The draw pin holds.
- The neighbour-pin parse voids on STALE, FAILED, INCOMPLETE and MISSING.

## 8. Build, seats, budget and launch

| seat | harness seat | commit | release binary sha256 (fresh volume) | `.text` / `.rodata` sha256 | role |
|---|---|---|---|---|---|
| **CAND** | `M` | `rejoin-hs-2` (engine of `371781b7`) | `e10526bbefc4878502946c6bbca49195ac7fddb37c93e2847bfb564c991a5c76` | `0d96a051…` / `79701dac…` | **scored** |
| **BASE** | `B` | main `a28cf7ee` | `612b91044f6ef3642094528fcc5be28d4fa346565d64060cd08b620a6b6c07cd` | `5d885d66…` / `4145c9a8…` | reported |

**Main after the merge.** At the freeze, main is `ea8a0dce`. `git diff a28cf7ee ea8a0dce -- raptorpath/src` is empty: main moved only by roadmap and test commits, so both seats stand.

**Main moved during revision 2**, from `56515cb3` to `a28cf7ee`: cleanup-a, 30 zero-behaviour commits with `binid: expected-change`, and the hint deny-list. The branch takes it as a merge (`371781b7`, clean, no force-push). `git diff github/main rejoin-hs-2 -- raptorpath/src` still holds only `io_owner.rs` and `quic.rs`. Both seats were rebuilt; the shas of `56515cb3` (BASE `3f5ba291…`) and `ed97027d` (CAND `e3447e31…`) are superseded. Main's tools did not change, so the stub run below carries.

**Builds.**
- Each binary was built in its own new Docker volume: `rjhs3-base-a28cf7ee` and `rjhs3-cand-371781b7`. The image was `rust:1-slim-bookworm` with rustc 1.100.1 (20ddd0171 2026-11-25).
- Each was built from `git archive` of its commit, with `cargo build --release --locked --bin raptorpath` in `raptorpath/`, as `binid.yml` does.
- Before the merge, the engine worker's own fresh-volume build of the same engine tree (`d9a0f950`) gave the same CAND sha as ours (`e3447e31…`).
- The registration's docs commit changes no build input, so the CAND sha is the branch tip's binary.
- **If main moves before the freeze,** rebase, rebuild both seats and update this table.

**CI.** Run 48119055495 on the merge `371781b7` (the seats' engine) passed every job. Before the merge, run 48105096191 on `ed97027d` (the latch on top of the rebased change and the harness) passed every job. In the tools job:
- `test_s_rejoin_reg_hs.py` took 3.1 s;
- `test_blackout_inject.py` took 106 s;
- `test_hermetic_env.py` took 1 195 s, against its 1 800 s per-file limit (open point 6).

The nightly stub run on the tip (run 48111575806, after the vacuous-check fix `e6fdf3d8`) has no `rejoin-*` failure. It passed:
- `rejoin-5/rehearse`: the pin switch reached the driver on both smoke rows;
- `rejoin-5/full`: 24 rows, REJOINFINAL HOLDS, HSPRED HOLDS, MERGE;
- `rejoin-4` and `rejoin-3`: the switch reached no row of theirs, even with a leaked `LD_NEIGH_PIN=1`.

Its remaining failures (plans 56, 57a, 57b and 59, "two builds") and the nightly suites' compile failure (`sim_rate_tsend`) are the same on main: nightly run 48110920085, dispatched on `56515cb3`, fails the same set (open point 9).

**Reaching the VM.** Both seats are new. Copy `scratchpad/rj5seats3/{M,B}-raptorpath` to `~/rj5seats3/bins/` and check them against this table. They are prebuilt (`LD_BIN_PREBUILT_{B,M}`).

**Seat strings:**
- Both seats need the pacer, the `[RJ]` readout and `tsend=x`.
- CAND needs `hs_rtt0:` and `rejoin QUIC handshake`; BASE must not contain them.
- Checked on the two built files.

**Budget** (`RJ_SESSION=rejoin-5 python3 tools/l1/plan_rejoin.py budget-report rejoin-5`):

| piece | rows | seconds |
|---|---|---|
| installs | | 260 |
| O1v: CAND 12, BASE 12, at 134 s per row | 24 | 3 216 |
| replacements | | 600 |
| **session**, typical = worst | 24 | **4 076 (1.13 h)**; `LD_HARD` = launch + **5 400 s** |
| **rehearsal**: installs 260, tools tests **4 000** (rejoin-4's rehearsal measured 3 358 s, and this harness adds to it), real-tc check with the pin 60, one smoke row per seat (2 × 134) | 2 | **4 588 (1.27 h)**; `LD_HARD` = launch + **6 000 s** |

Total is 2.4 h at the worst case and 3.2 h at both hard caps, under the 5 h budget. The replay of section 7 reuses the stored rows; the rehearsal's tools tests are not reused, because the tools changed.

**Launch (VM worker)**, token `rejoin-5`:
1. Seat shas as above.
2. Rehearsal: `LD_PLAN=rejoin-5 LD_REHEARSE=1 LD_BIN_PREBUILT_B=~/rj5seats3/bins/B-raptorpath LD_BIN_PREBUILT_M=~/rj5seats3/bins/M-raptorpath LD_BIN_SHA_B=612b9104… LD_BIN_SHA_M=e10526bb… LD_HARD=$(( $(date +%s) + 6000 ))`. Its draw sha must be `a37280f5…`. Its real-tc check must show the neighbour pin holding.
3. Compare the smoke rows' ph with `ph_pred` (open point 8).
4. The session: `LD_REHEARSAL_RUN=<rehearsal dir>`, the same seats and shas, and `LD_HARD` +5 400 s.

No `RWM_*` env. The rehearsal's CAND smoke row must:
- read every owner line and `witness` and `hs_tx` ok;
- read `ph_src=handshake` and `hs_info` ≥ 1 at both ends, so the handshake-line parse is proven (a revival smoke row fails the rehearsal);
- show `[NEIGH]` PERMANENT at both ends.

Otherwise the rehearsal fails.

## 9. Open points

1. **O2 is not registered.** `lib.sh` runs c8's legs on their own GE parameters, and `netem_ge.py` is pinned only to c2's. The owner-lines scorer has also never run at O2. O2 could carry the hard lines and the witness but not a registered phase or seed prediction, so it costs 24 rows (about 45 min) for reported readings only. Left out. Add it if the owner wants the two-leg case read.
2. **The held-packet rows** (section 2). On the stored rows, the explanation for s950 and s662 (the neighbour queue) is inferred, not shown. Under the pin, `inc_at_ret` tests it: 1 everywhere confirms it. s774 lost one round with no modelled drop in 60 skbs. Step 8 makes "neither ladder" NOT SHOWN, not REFUTED, so off-model rows can only cost the label, never refute a correct build.
3. **The cost on the hot path is not measured on the VM.** `HsTxSocket` adds a delegating socket and a first-byte test on every send at every row (§3.9). No CPU line is registered here, because it is not what this change should move. If one is wanted, the host ns bench or rejoin-3's L1 (client CPU per GB) is the place for it.
4. **The window rows are not a random sample of the phase.** This is deliberate: the change acts only there. The owner's per-run lines still see every row, and 4 groups run at any phase.
5. **n is read from each row, not predicted.** The skb-to-packet mapping after the restore is not settled (§3.9), so the seed class is only reported.
6. **The tools-test wall.** `test_hermetic_env.py` now runs two more rejoin-5 envs and the new replay in each. It read 1 140, 1 464 and 1 195 s on CI (the last on `ed97027d`), against an 1 800 s per-file timeout. The next envs added to it will need the timeout raised or the file split.
7. **The witness on a refused Incoming:** closed. The server is asked only when `cands` ≥ 1.
8. **The phase origin 18.89 s** was fitted on binaries without the in-flight fix. Compare the rehearsal's two smoke rows' ph with `ph_pred` before the launch. A shift only moves rows in or out of the window (NOT SHOWN, never REFUTED).
9. **Nightly failures outside this change.**
   - `raptorpath/tests/sim_rate_tsend.rs` (main, T-send) has no `[[test]] required-features = ["sim", "test-seams"]` entry, so the nightly suites' `cargo test` without features fails to compile it.
   - The stub-run plans 56, 57a, 57b and 59 fail on "two builds (CAND tree, BASE tree)".
   - Both fail the same way on main (nightly run 48110920085 on `56515cb3`). They belong to main, not to this branch.
