# VM guard: one source-symbol size at every δ, retried after the entrance limiter (rt-symbol-1200)

Status: **FROZEN, tag `rt-symbol-frozen`**. A re-run of the frozen session `hints-frozen` (2b7274a6,
`reg-hint-symbol-size.md`) against main after v0.1.0, which shipped the entrance limiter (ADR-0094). The design,
stages, n, seeds, order seed and witness are that registration's; this file lists only what changed and why.
Node `rate-hint-symbol-size`; ledger S11; paper §5.10.

## 0. Short answer

- **Arms.** B = main `730db880` (v0.1.0 plus docs); C = branch `rt-symbol-1200`, engine commit `b8bcee71` (main +
  one commit; later commits on the branch touch tests, tools and docs only). 12 + 12 per cell, seeds 42 and 7, exact
  null.
- **The change.** `symbol_size_for_hint` (512 at Realtime, 1200 otherwise) becomes `SYMBOL_SIZE = 1200` at every δ;
  the TUN MTU and perf's chunk size follow. Bulk and Auto read 1200 on both arms (identity by construction).
- **Why again.** On 2026-12-14 (VM2, `hints-frozen`) C was WORSE at δ = 50 with the delay rail broken (R: g 1.70,
  d 1.69; Q: g 1.91, d 1.59): the larger symbols let the sender fill a standing queue that 512 B symbols had capped
  by CPU. The entrance limiter bounds that queue; whether it removes the delay penalty is the question.
- **Merge rule** (coordinator's brief): U at δ = 50 SAME, WINS or DOMINATES and no broken rail (goodput C/B ≥ 0.95,
  delay C/B ≤ 1.25) merges; a broken rail is a TRADE for the owner. **Both readings decide**: the guard's R and Q
  (perf over a memory TUN, which the entrance limiter and its flow queues never reach: `tun/entrance.rs`, "the memory
  devices never reach it") and the rig rows of §1 item 5 (a real forwarded download through the kernel TUN, where the
  limiter acts). Both are reported; a broken rail on either is a TRADE.

## 1. Adaptations to the frozen registration (each because main's harness or engine moved)

1. **Pins.** BASE and CAND are today's main and branch (the frozen ones are three weeks old).
2. **Stage E dropped.** E is the evicting seat (ρ < 1, `RWM_C_RELIABLE=0`). Since ADR-0090 every preset resolves
   ρ = 1 and `perf_rwm_c.sh` has no evicting seat, so every E row would void (`VOID-RHO`). The frozen session's E
   was reported-only.
3. **The `symbol-size` row witness is ported** (it lived only on the frozen tag): `plan_offbulk.SYMBOL_ECHO`, the
   `witness_problems` clause, the `symbol_size=` reader in `s_offbulk.row_of`, `test_offbulk_hints.py`. The frozen
   tag's stub cases (`hints-rehearse`, `hints-full`) are not ported (a choice to save harness work, not a
   precedent: other single-change registrations carry them); the unit test pins the parse, the budget, the reader
   on real ANSI log lines and the void. The frozen reader matched `symbol_size=` only when the escapes sat after
   the `=`; the port strips them first (the real line has them around the `=`).
4. **Budget** follows from the stages: worst 5 300 s, `LD_HARD` launch + 9 000 s (hard 2.5), rehearsal + 12 600 s.
5. **Forwarded-rig rows added (not a harness stage, its own timed launch after the guard session).** The guard's
   rows are perf over a memory TUN, which the entrance limiter does not see. So the same binaries (the rehearsal's
   builds, shas recorded) also run the throughput rig (`tools/soak/intake_rows.sh` on branch `tput-rows` 7302db1a;
   the iperf3 sender forwarded from a third namespace), Realtime only, rows D4 (one TCP download) and D4X (four),
   75 s each, `--diag 0`:
   - links a = 20+10 and b = 100+50 Mbit/s (20 / 40 ms, 0.5 / 1 % loss, the rig's defaults);
   - phase 1, no limit: 6 passes, each pass runs a-B, a-C, b-B, b-C with the seat order alternated pass to pass
     (B C, C B, ...);
   - phase 2, `--rate-limit` = 0.95 × that seat's phase-1 median D4 goodput on that link (README's rule; each seat
     gets its own measured speed, as a user would set it), 6 passes, same alternation;
   - reading per (link, limit, row): goodput (iperf3 received) and ping p50 under the load, median over the 6
     passes per seat; U = ln g − 50·ln d at δ = 50; rails g C/B ≥ 0.95, d C/B ≤ 1.25; a sign count over the 6
     paired passes is printed beside each ratio. VM2 against VM2 only (never against the VM1 table).

## 2. Prediction (written before any row)

- R, Q: goodput up (×1.5–1.9, as 2026-12-14); in-order delay: the limiter does not act on perf rows, so unless
  another v0.1.0 change removed the standing queue, the delay rail breaks again (×1.5–1.7): TRADE on the guard.
- Rig rows without a limit: goodput up (Realtime 29 → 45–80 Mbit/s at 100+50), ping under load up. With the limit:
  goodput up in proportion to the higher limit, ping under load within 1.25× of main.

## 3. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: rt-symbol-1200 (one source-symbol size at every delta, always on); fixes: rate-hint-symbol-size; ledger rows: S11; default-off arm: no
- BASE: main 730db880612dab7bac710480017f19d6fe505b6a; CAND: b8bcee715bf77ba02533dbbf091059edcf26d432; engine tree: (at the rehearsal)
- Changed law: net/mod.rs::SYMBOL_SIZE (a declared constant, no law); paper 5.10
- Law gauge: none (the change is a constant; its witness is the row echo `symbol_size=` under Row witnesses, 1200 on CAND and 512 on BASE at Realtime)
- Row witnesses: symbol-size
- Bounds in the closure: none
- Stages: core R, Q; extensions L (E dropped: no evicting seat since ADR-0090; T owed: no battery; G, A, P, M omitted, a declared deviation: Bulk and Auto are byte-identical in the sim)
- Headroom (rule 16): not claimed
- Trade clauses: none
- Decision readouts: R/c2-100 coded_share=none inorder_delay=up goodput=up; Q/c8-100 coded_share=none inorder_delay=none goodput=up
- Absolute clauses: held cells at this date none; fixes an owed input? no
- Predictions: section 2
- Sessions: 1 = R, Q, L (replacements 3, hard 2.5)
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 4416
