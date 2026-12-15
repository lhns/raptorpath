# VM registration (DRAFT, not frozen): the acceptor's DEAD close, `rel-oneway-gap` (rec-liveness-oneway-gap)

Status: **FROZEN, tag `oneway-frozen`** (2026-12-15). Release blocker H3 (`rec-liveness-oneway-gap`).

One change under test: the accepting end closes a leg's generation with code DEAD (7) at its own death verdict
(paper §5.12, ADR-0085 Amendment 3, accepted). BASE = current main at freeze (the pin is taken then, not now; main
carries rel-auth's SUPERSEDED = 6, so DEAD is code 7), CAND = `oneway-main` (`rel-oneway-gap` merged onto that main). **Classification: a fix branch in
the bug-fix pattern** (always on, no switch, no law term, constant or dial reading; it restores what §5.12's rule
intends, a dead leg attempted at once, for the end that cannot dial). It adds a close-code value (ADR-0085 Amendment 3, accepted).

## 1. The change

```text
   close_i   ⇐  ¬live_i at the accepting end        DEAD on its current generation, at its verdict
   at the dialler: lost_i(g_i)  ⇒  attempt_i       one RTT after the acceptor's verdict, not H after it
   T_back    ≤  T_a + 2·RTT_i  after the later of the restore and that close
```

## 2. The defect and the prediction

- **Mechanism on BASE** (VM rj3r s715, `scratchpad/rvrj3r/NOTES.txt`): an 8 s client-to-server outage at N = 1; the
  client's quinn window filled 1.7 s into the outage, so it sent only PTO probes at doubling gaps; the server died
  0.7 s before the restore and went silent; the client did not die until H later (+5.3 s after the restore) and only
  then dialled (31 ms). The sim reproduces the frozen transmit at 40 Mbit/s offered: c8 leg, Auto, ρ = 1, c2s
  D = 8 s, seed 301: client c>s datagrams 17 935 in the 4 s before the outage, 6 in its last 4 s; the leg came back on
  the first probe rung after the restore (+1.0 s) and the stranded window drained one sequence per tail sweep;
  goodput back 4.50 s after the restore (bound 2.3 s).
- **CAND, same cell:** the client reads DEAD at its first tick after the server's verdict (verdict 26.036 s, read at the
  26.042 s tick) and dials; the attempt pending at the restore completes on its next Initial probe, or the next attempt does;
  goodput back 0.00 s after the restore at seeds 301 and 302 (the first `[DIAG]` interval after the restore already
  carries half the rate). At 6 Mbit/s (the registered O1s c2s cell) the client reads DEAD 0.19-1.94 s before the
  restore over the eight onset phases and is back on generation 1 within `BACK_MS` of it; the server's 2 s ticks read
  it within one tick more.
- **Prediction (VM):** every CAND O1s c2s row has the leg back at both ends, and goodput at half the pre-outage rate,
  within `T_back_bound = T_a + 2·RTT_0 + 0.5 s` (2.52 s at c2) of the restore, plus the end's sampling interval.
  BASE rows are predicted outside it on rows whose client transmit froze before the restore (the rj3r class, about 1
  in 12 at D = 8 by the rj3r estimate; registered, reported).

## 3. Arms, stages, clauses (bug-fix pattern: B, C, the gauge on C, no regression)

- **Arms:** B = main, C = `oneway-main` (pins at freeze). Rejoin harness (`tools/l1/plan_rejoin.py`,
  `s_rejoin.py`), its onset jitter and netem-seed pairing.
- **Stage O1s c2s (as registered, D = 8 s, c2-100 single leg, Auto, ρ = 1):** 12 + 12 rows. **Clause (C):** the return
  at both ends within `T_back_bound` + sampling of the restore, read from the logged recovery stamp ([RJ] gen-1 /
  path-recovered, the owner's 2026-12-08 reading); deaths at most 1 per end; route `via=client-swap` expected on every
  C row (the server's DEAD close leaves no revival). **Witness (gauge, C only):** the client's `[LIVE] close=DEAD` on
  every row where the server died before the restore; 0 rows with it on B (seat string: B never prints DEAD).
- **Stage O1s-hi (new cell): the same at 40 Mbit/s offered**, the load at which the client's transmit freezes before
  the restore in the sim. Same clauses; plus the goodput-recovery reading (first instant from which goodput holds half
  the pre-outage rate for 3 s) within `T_back_bound` + one `[DIAG]` interval.
- **Stage O2 (as registered, N = 2, c2s 40 s):** reported: the client's attempts start at the server's verdict, so
  `attempts` rises by about H/T_a = 3 against B; the return clause is unchanged.
- **No regression:** the off-Bulk core (form `guard-offbulk.md`) at its registered n; the change acts only at an
  acceptor's death verdict, which the core stages do not produce. **Scored merge condition: `close=DEAD` on 0
  off-Bulk core rows.** A row with it is a false acceptor death and fails the merge.
- **The lost-close case:** a QUIC close is one packet and is not resent. If the DEAD close is lost, the client does not
  read it. A row where the server died before the restore but the client printed no DEAD read (`dead_rx` 0 with
  `dead_tx` >= 1) is classed lost-close. **There is no count cap on lost-close rows** (changed before the freeze; the
  draft capped them at 1 per stage). Reason: the rehearsals rj7r1 and rj7r2 (VM2, the O1s smoke row, same cell and
  seed) read one closed row (client `dead_rx` 1, the swap onto generation 1 0.4 s after the restore) and one
  lost-close row (the acceptor's close lost; the client's next packet after the restore met a stateless Reset from
  the acceptor's already-dropped connection and it swapped onto generation 1 anyway, about 1.6 s after the
  acceptor's verdict). Lost-close is therefore common, not rare, and the Reset route returns the leg quickly; a count
  cap would refute a change that meets the owner's lines. Every row, lost-close included, must meet the owner's
  per-row lines (`complete`, deaths <= 1 per end, no attempt lost or displaced after the restore, logged return
  <= 4.5 s) and the stage median of the logged returns over ALL rows must be <= 2.52 s. The lost-close count and each
  lost-close row's return are reported (`OWSUM lost_close=`, `OWROW class=`), and the median is split by class
  (`OWCLASS`, reported). Open (reported, not assumed): that the acceptor's dropped connection answers with a
  stateless Reset at every port and time is supported by that one row only. If a lost-close row instead waits for
  the client's own verdict (H after the last arrival), its logged return shows it and the 4.5 s per-row cap and the
  stage median catch it. A client with no `[RJ]` line at all is `unread` (UNKNOWN), not lost-close.

## 4. Host evidence before VM contact

- Red test: `sim_rejoin::t_oneway_outage_at_n1_goodput_returns_within_t_back` (seeds 301, 302; witness: the
  client's transmit froze before the restore), red on main (4.50 s at seed 301), green on the branch.
- The `sim_rejoin` rows that pinned the old route (client never dies at O1s c2s, server back by revival, attempts
  counted from the client's own verdict) are changed deliberately; the list is in the branch report.
- Identity at the named points without an outage, main against the branch: `sim_preset_identity` 30 of 30 cells and
  `sim_full_store` B/A/R W256 s301-310 30 of 30 rows byte-identical; every `sim_rejoin` row without an acceptor death
  identical (the quiet row, T5 at D = 3 s, T10, T11, T7 legacy).
- **The cost, registered:** the acceptor's close removes the old generation's revival. In the sim's light-load O1s c2s
  cell (6 Mbit/s, onset phases T_B 20.00-21.75 s) the client is back on generation 1 at +0.06 to +1.06 s after the
  restore where main revived at about +0.05 s, and goodput is back at 0.00-0.75 s against 0.00-0.05 s; all inside
  `T_back_bound`. **The sim's 0.05 s is not the base.** The light-load cost is scored against the VM BASE rows of the
  O1s c2s cell (the B arm's own return times, row by row on the paired onset), not against the sim's figure: the
  clause is that the C return minus the B return, over the light-load rows, is reported with its spread, and that
  every C row stays inside `T_back_bound`. On the VM the revival route was the slow one (rj3r: 5.3 s), so the
  change trades a best case the bound already allowed for a worst case it did not.

## 5. The two sessions and their harness (settled at the freeze)

One freeze (tag `oneway-frozen`), two sessions on VM2, each under 5 h, pins in section 7.

- **Session 1: `LD_PLAN=rejoin-7`** (rejoin harness; `plan_rejoin.py` session `rejoin-7`, `s_rejoin.py` `ow_row`). Seats B (main, reported) and M (CAND, scored); stages **O1s** (c2-100 single leg, Auto, rho 1, c2s dark 8 s, 6 Mbit/s offered, 75 s of data) and **O1s-hi** (stage `o1h`: the same at 40 Mbit/s, 375 MB), 12 groups each, every group carries both arms (the onset is shared by the pair). Worst case 5 276 s, `LD_HARD` launch + 6 600 s (rehearsal + 6 000 s).
  - Clauses on M, per row and per stage, are the owner's rejoin lines exactly as rejoin-4/5 read them (`plan_rejoin.OWNER_LINES`): per row HARD `complete`; deaths <= 1 per end; no attempt lost or displaced after the restore; the LOGGED return (the `[RJ]` / path-recovered stamp after the restore) <= 4.5 s (`RETURN_CAP_S`); per stage the median logged return <= 2.52 s (`BACK_BOUND`). The scored metric is the logged return. The goodput recovery from the client's acked series (`fo_recovery`) is reported only (`OWROW recovery_s=`, `OWSUM`, the second `OWPAIR`). `dead_close` = server `[RJ] dead_tx >= 1` and client `dead_rx >= 1` stays a clause on M.
  - Classes: `ok`; `lost-close` (server `dead_tx >= 1`, client `dead_rx = 0`: `dead_close` UNKNOWN, the row judged by the owner's lines, no count cap, see section 3); `no-death` (server `dead_tx = 0`: `dead_close` UNKNOWN); `unread` (the client printed no `[RJ]` line: UNKNOWN); `base` (B rows, reported; a DEAD close on a B row is `VOID-WITNESS`).
  - Stage clause, light-load cost (O1s only, not O1h): `OW_COST_BOUND_S = 1.5 s` on the MEDIAN of the C minus B logged-return differences over the paired reps with both returns read (the owner was told 0.06-1.06 s from the sim); fewer than 6 pairs reads UNKNOWN (stage NOT SHOWN), above 1.5 s REFUTES. The pairs share the onset draw but are NOT phase-paired on the client's attempt grid (the restore's phase there differs per arm); `OWPAIR` / `OWCOST` say so.
  - Reported: `route` (client generation >= 1 and swaps >= 1); `OWROW` (return, recovery, `burst=` the netem drops among the first 20 skbs after the restore, `pre4s=` the client's coded symbols sent in the 4 s before the restore from `[DIAG] cum=`, about one c>s datagram each); `OWSUM` per stage and arm (`early_seeds=` rows with a nonzero burst, `b_over_bound=` B rows whose logged return exceeds 2.52 s, with their `pre4s`: the defect witness on BASE); `OWPAIR` on the logged return and on the goodput recovery; `OWCOST`. Final: `REJOINFINAL` over M's two stage labels and `MERGE-RULE rejoin-oneway`: MERGE unless the aggregate is REFUTED (the owner's rule; NOT SHOWN, UNKNOWN and blind readings are reported, they do not block).
  - Seat strings: M needs `dead_tx:` (the new `[RJ]` format piece), B forbids it.
- **Session 2: `LD_PLAN=offbulk-1`** (`reg-rel-oneway-core.md`): the off-Bulk core A, R, P, M, no G, **row witness `dead-close`** (`[RJ] dead_tx` / `dead_rx` over both logs, 0 on every candidate row; one row with a DEAD close is `DEFECT-DIAGNOSE` and blocks the merge). About 3.0 h.
- **The release gauge** (commit `9a29a8bd`, `binid: expected-change`): the `[LIVE] close=DEAD` of the draft exists only under test seams; the release `[RJ]` readout now carries `dead_tx` (this end closed a generation DEAD at its own verdict) and `dead_rx` (this end read its own generation's loss as a DEAD close). The O1s witness "the client's `close=DEAD`" is `dead_rx` on the client, "the server's close" `dead_tx` on the server.
- **Merge rule.** MERGE iff session 1's `REJOINFINAL` is not REFUTED (NOT SHOWN, UNKNOWN and blind readings are reported, not blocking) and session 2 reads `DEAD-CLOSE ... ZERO` at every core cell with a guard verdict that is not `FAIL`, `ABS-FAIL` or `DEFECT-DIAGNOSE`.

## 6. Known limits

- A lost DEAD close (one QUIC packet, not resent) is reported, not failed; the harness cannot make the loss happen on demand.
- The stub rows do not emit `dead_tx` / `dead_rx`; the new witnesses are covered by unit tests on stored and synthetic logs (`test_s_rejoin_ow.py`, `test_offbulk_deadclose.py`) and by the rehearsals' smoke rows.
- The sim's light-load figure (0.05 s) is not the base (section 4); the base is the VM's B rows of the same session.

## 7. Pins (filled at the freeze)

BASE = main `07856aea3c50f86c781d68926c3869652cc86df8`; CAND = engine commit `436c412583d4b8a59138215197fd8f5880580710` (`oneway-main`: the change, main, the `[RJ]` gauge; the later branch commits touch tools, tests and docs only); harness = tag `oneway-frozen`; rejoin-7 draw seed 202612167, order seed 8167; core order seed 5192.

**Carry owed before the merge.** These are the real pins of the freeze. Main has moved since (the untangle stack, main `415f9af5`, touches `transport/quic.rs`, `net/mod.rs` and `io_owner.rs` neighbours of this change): the merge needs a carry of the branch onto the current main with its host identity (as for the earlier carries), not a rebuild of these seats. Nothing here is re-pinned.

**Lost-close rate (reported reading, with a defect finding).** The DEAD close is one packet. Per stage, `OWSUM` prints `lost_close_of_acceptor_deaths=<lost>/<rows where the acceptor closed>` beside `path_loss_median` (the rows' own `[TRUTH]` datagram loss on the leg, about 0.03 at this cell). The expectation is a rate near the path loss. Real rows so far (rehearsals, same cell): 3 closed, 1 lost (1 of 4: not distinguishable from 3 % at that n, p of at least one loss in four rows at 3 % is 0.115). A rate far above the path loss at n = 12 per stage is a defect finding for the engine (the close not reaching the wire: never flushed, or the connection or endpoint dropped right after `close()`), reported to the coordinator, not scored. Whether the close left the server's socket is not readable from the current logs (`dead_tx` counts the `close()` call, not a wire send); a flush gauge (quinn `frame_tx.connection_close` after the close) is the engine fix to ask for if the rate is far above the loss.
