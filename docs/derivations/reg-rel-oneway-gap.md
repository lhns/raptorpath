# VM registration (DRAFT, not frozen): the acceptor's DEAD close, `rel-oneway-gap` (rec-liveness-oneway-gap)

Status: **DRAFT**, 2026-12-14. Not reviewed, not frozen, no VM contact. Release blocker H3 (`rec-liveness-oneway-gap`).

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
- **The lost-close case (reported, not a clause):** a QUIC close is one packet and is not resent. If the DEAD close
  is lost, the client never reads it and falls back to today's behaviour: it dies at its own verdict (H after the
  last arrival) and dials then. The change cannot make that case worse than BASE, and a row where the server died
  before the restore but the client printed no `close=DEAD` is classed lost-close and reported with its return time
  (read against BASE's, not against `T_back_bound`).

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

## 5. Open before freeze

- The O1s-hi cell and the goodput reading in `tools/l1`, with a scorer test on a stored O1s row.
- Review (Fable).
