# VM batch 2: off-Bulk guard registration (DRAFT, 2026-12-07)

**Status: DRAFT.** This first commit registers the sim screen of member 1 (section 5.2) before any of its rows; the rest of the registration follows.

### 5.2 Sim screen of member 1 alone on the new default (registered 2026-12-07, before any screen row)

**Why.** Batch 1's predictions for the in-flight fix were made on the legacy machine (stock quinn CC, gate off). On the flipped default (`bbr_rs` plus the hand-off gate) the repair cap's spare is the gate's (`net/emit_source.rs:618`: `spare = if ctx.hg.on() { ctx.hg.spare_all() } else { sched.spare_capacity() }`), so K04's spare no longer reads the count. The count's remaining readers are `PathState::available()` (the path filter of every source and repair pick, `scheduler/mod.rs`, Copa's cwnd minus the count) and the placement load term `I/W` (`path.rs:448`, multipath only). Batch 1's "coded share down through the spare clamp" (§4.3 there) cannot happen on this default; the screen asks what does.

**Builds.** K′ = `batch2-stack` at the segment-B tip (cleanup plus the five switches, all off) with segment C's `tests/sim_truth.rs` copied in (test file only); S−1 = the segment-C tip. Default env on both (the new machine), every switch off. One build each, fresh target volume.

**Cells** (`tests/sim_truth.rs`, unchanged): `report_count_over_sout` (Auto and Bulk at 1.3 % loss, Auto at 5 % and 10 %, Bulk at 10 %; seeds 42, 43, 44; one path, paced 20 Mbit/s, ρ = 1) and `report_realtime_count_against_cwnd` (Realtime ρ < 1, c2-like leg, paced 80 Mbit/s, seeds 1-6). On S−1 only, the asserted tests: `clean_paced_count_covers_the_link`, `lossy_paced_count_covers_the_link`, `..._off_bulk`, `..._at_two_paths`, `ifd_identity_holds_every_tick_bulk`, `..._auto`, `..._at_two_paths`.

| # | reading | line |
|---|---|---|
| I1 | the seven asserted tests on S−1 | all pass (the count covers the link and IFD-ID is exact with both mass terms non-zero, on the new default) |
| I2 | `[SOUT]` per-seed infl/sout median, Auto and Bulk at 1.3 % | S−1 in [0.90, 1.10] on every seed; K′ below 0.50 on every seed (the dishonest count) |
| I3 | `[RT]` `atcwnd` (share of post-boot ticks with infl ≥ cwnd, i.e. `available()` = 0) | reported: S−1 against K′ per seed. S−1 > K′ on ≥ 4 of 6 seeds means the count's path filter binds on the new default (the reader acts); otherwise member 1 has no acting reader at Realtime N = 1 |
| I4 | `[RT]` `ack_mbit` S−1 / K′ | median over the 6 seeds ≥ 0.98, and ≥ 0.98 on ≥ 4 of 6 |
| I5 | `[RT]` `inorder_p50` S−1 / K′ | median ≤ 1.05 |
| R1 | `[RT]` `cod`, `pslot`, `inorder_p99`; `[SOUT]` coded share at every loss | reported |

**Decision.** The screen passes if I1, I2, I4 and I5 hold; a pass keeps member 1 in the batch with the predictions of §5.3 rewritten from these rows. I3 sets member 1's predicted ACTS cells on the VM: with I3 holding, Realtime cells (R, E) are predicted to move `infl=` and the outcome readouts; without it, member 1's VM witness is `infl=` and T-count alone and its outcome prediction is "none". A failure of I4 or I5 is reported to the coordinator before any VM time (member 1 would cost goodput or delay on the new default).
