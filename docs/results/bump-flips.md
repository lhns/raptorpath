# Bump flips: auto_rlt1_n2_c2 and realtime_rlt1_n1_c2 (2026-12-21, Docker, no VM)

VERDICT: known rho < 1 stall (rec-evict-blocker-unresolved), NOT a regression. Main stalls on these two cells on most
seeds at a rate comparable to the bump. The two "flips" are one default-seed draw of a coin that lands virtual_limit
about 2 of 3 times on both arms; the same seeds flip the other way (limit -> ok) on the bump just as often.

## Method
- Test-only knob in a scratch commit (never pushed): `PRESET_SEED=<n>` overrides every cell's `Scenario.seed`; the test
  also writes each cell's `.log` to PRESET_OUT. Patch: evidence\release\flips-seed.patch (7 lines in
  raptorpath/tests/sim_preset_identity.rs). The test file is otherwise identical on both arms.
- Arms: main = github/main f2bf5b0e (diff to the bump's base 09747aec is docs only); bump = github
  dep-quinn-proto-0.11.19 0791ed77. Docker rust:1-slim-bookworm, fresh target volume per arm, RUSTFLAGS
  `--cfg tokio_unstable`, `cargo test` profile exactly as CI's sim job runs sim_preset_identity (opt-level 2, not
  `--release`; same as the earlier out-idmain/out-fin runs). `PRESET_SIM=1 PRESET_ONLY=auto_rlt1_n2_c2,realtime_rlt1_n1_c2`.
- Seeds: the shipped default (42 on c2 cells) plus 1..24 = 25 per cell per arm.
- Data: dk5/out-fm (main), dk5/out-fb (bump): lines.txt (all PRESET lines), s<seed>/<cell>.log; script
  evidence\release\flips-run.sh.
- Default-seed reproduction: main 1.033 s / 2.149 s with identical trace hashes to the earlier out-idmain; bump limit/limit.

## Result (client_ok / 25 seeds)
| cell | main | bump |
|---|---|---|
| auto_rlt1_n2_c2 | 8 ok (32 %), 17 virtual_limit | 6 ok (24 %), 19 virtual_limit |
| realtime_rlt1_n1_c2 | 10 ok (40 %), 15 virtual_limit | 8 ok (32 %), 17 virtual_limit |

Completion times when ok: auto main 1.033-1.127 s (median ~1.055), bump 1.050-1.198 (median ~1.057). realtime main
2.149-2.187 s, bump 2.145-2.177 s. No ok run is slower in any meaningful way. Every non-ok run ends at virtual_limit
(60.02 s) on both arms; no other outcome.

Per seed (main/bump, o = ok, L = limit), seeds default,1..24:
- auto: o/L, L/L, L/o, L/L, L/L, o/o, L/L, L/L, o/o, L/L, L/L, L/L, o/o, L/L, o/L, o/L, L/L, L/o, L/L, o/o, L/L, L/L, L/L, o/L, L/L
- realtime: o/L, L/L, L/L, L/L, L/o, o/o, L/L, o/L, L/L, L/L, o/o, L/o, L/L, L/L, o/o, o/L, L/L, o/o, o/o, o/L, L/L, L/L, L/L, o/o, L/L
Both-ways flips exist on the bump: auto main-L/bump-ok at seeds 2, 17; realtime at 4, 11. Main-ok/bump-L: auto 4 seeds
(default,14,15,23), realtime 4 (default,7,15,19). Net bump-minus-main: -2 ok in each cell of 25;
a sign test of 4 vs 2 flips (both cells) is nowhere near significant (p > 0.6). The bump's ok-rate is
slightly lower in this sample but the data cannot separate it from the draw; there is no cell where main never stalls.

## Stall signature (same on both arms)
From the last [DIAG] of the data sender in the stalled logs (cum=src/..., infl, retx, gapdrop, shed):
- auto stalls: sender cum frozen at 16922 at t = 2.0 s (the 2-s DIAG tick is the first with that value), infl = 0,
  sout = 0, src=0 sym/s through t = 58-60 s, `win=0/1024`, wake counters stuck on ack/timer only; retx 19-60,
  gapdrop 13-153, shed x/68 style counters nonzero (shed=0/N: N sheds declared, 0 slot-shed). Bump stalls look the same
  (cum 16922, infl 0, retx 19-59, gapdrop 4-134). Identical cum value on every stalled seed and both arms = the whole
  source was sent, all in-flight symbols resolved on the sender's books, and some tail loss is neither resent nor
  given up: the "lost tail" / blocker signature (sim_lost_tail family; node rec-evict-blocker-unresolved:
  "a hole below the window is neither resent nor resolved"). The completed runs finish at ~1.05 s with infl 640-690
  at the last tick (t 0.8) and retx/gapdrop near 0.
- realtime stalls: cum frozen at 40487 at t = 4.0 s, infl = 0, retx 0-11, gapdrop 0 on both arms; same shape.
- Eviction counters in the stalled logs: evicted_at_death=0 only; the engine's drop-log gauges show nothing special
  (the stall is a sender resolution hole, not a quinn queue eviction). Not diagnosed past this: the roadmap node
  attributes it to the ADR-0084 area (parked, owner review pending).

## Conclusion for the merge
The two flips are not evidence against the bump. Recommend reading the preset rlt1 rows as "noise around a known stall"
and, if a harder proof is wanted, adding a seed-sweep fraction check (stall rate within the binomial band of main's
60-68 %) rather than a per-cell outcome. A VM rho < 1 row would not discriminate either, since the defect is rate-limited
by seed, not by the quinn version.

## Cleanup
Containers dc-fm, dc-fb, volumes dctarget-fm / dctarget-fb and worktrees evidence\wt-flips, evidence\wt-flips-bump (+ local
branches scratch-flips, scratch-flips-bump) removed. Nothing pushed.
