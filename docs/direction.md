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

## Stop rules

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
