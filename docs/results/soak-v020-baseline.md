# v0.2.0 baseline soak with the new Auto + Realtime legs (VM1, 2026-12-27/28)

Binary: v0.2.0 release build, sha256 c7a83ef0ed87..., `raptorpath 0.2.0`. Driver: `soak.sh --legs auto,realtime --duration 14400 --content-udp 600` (scorer from branch `soak-realtime-leg`). Chain: start 2026-12-27T18:56:18Z, `soak exit rc=1` 23:06:46Z, CHAIN-DONE. rc=1 is the scorer's FAIL (score.txt ends `OVERALL: FAIL (auto; realtime)`; both processes alive at the end of both legs, no panic), not a crash.
Data: `soak-v020-baseline/` (`run/score.txt`, per-leg `score.txt`, `meta.txt`, `events.tsv`, `samples.tsv`, `flows.tsv`, `pressure.tsv`, state files, `driver.log`, `chain.log`). Bulk logs not copied.

Schedule differs from the old 4 h Auto-only soaks: two legs of 7200 s each (Auto then Realtime), one fault set per leg (path-0 outage 30 s, both-paths 20 s, path-1 outage 30 s, client SIGKILL + restart, path-0, path-1, both, path-0: 5 single outages, 2 both-path, 1 restart per leg), plus a 600 pps content row (12 segments), a held 18 Mbit/s load and a 120 s saturation. The old soaks had 11 single-path outages, in one 4 h run; the baseline point of the RSS check moves with the run length.

## Side by side

| criterion | auto | realtime |
|---|---|---|
| hint reached engine | PASS (Auto/Auto) | PASS (Realtime/Realtime) |
| sampled pids are the engine | PASS | PASS |
| no crash/panic, both alive | PASS | PASS |
| single-path outage gap (limit 3 s) | PASS, max 2.9 s (1.6, 1.3, 2.9, 1.3, 2.3) | PASS, max 2.3 s (2.3, 1.2, 1.8, 1.1, 2.2) |
| both-paths outage recover (limit 5 s) | PASS 0.5, 1.1 s | PASS 0.4, 0.6 s |
| client restart recover (limit 10 s) | PASS 1.4 s | PASS 1.4 s |
| short flows | PASS 715/715, p50 3.80 s, p99 7.14 s | PASS 716/716, p50 3.91 s, p99 9.85 s |
| **RSS growth and fd stability (limit 20 %)** | **FAIL**: server +39.1 %, client#1 +40.2 %, client#2 +50.2 %; fds 15->15 | **FAIL**: server +43.4 %, client#2 +28.7 %, client#1 +20.0 % (not over, scorer prints it as 20.0); fds 15->15 |
| routes and resolv.conf restored | PASS | PASS |
| content row produced data | PASS | PASS |

INFO (not clauses): content delivered share 99.53 % / 99.80 % (outside fault windows 100 %), reorder 0; delay p50/p95 130/313 ms Auto, 89/256 ms Realtime; Realtime against Auto: flow time p50 1.03x, p99 1.38x, held-load goodput 1.00x. RSS max 25.0/25.6 MiB (Auto server/client), 23.5/20.8 (Realtime). 16/17 ERROR lines (uni stream accept errors at session end/close).

Against the 0.2 release soak (`soak-03.md`, CHANGELOG 0.2.0: every criterion PASS, 11 single-path outages 1.2-2.2 s, RSS +8.6/+10.3/+9.5 %; soak-02 failed one slow single-path outage, 3.8 s vs 3 s): the known outage-recovery FAIL did not recur in 10 single-path outages (max 2.9 s Auto, the largest above the 2.6 s of earlier passing runs but inside the limit).

## Each FAIL

Only one clause fails, in both legs: RSS growth. It is not the known outage-recovery limit (all outage clauses pass).

It is a scorer/schedule effect of the new 2 h legs, not a leak, and it is new content (the old 4 h soaks did not fail it):
- The scorer takes the baseline at `min(baseline_s, 0.25 x process life)` = +1798 s of a ~7330 s life (meta `baseline_s=3600` is capped). For the 4 h soaks the same cap gave +3600 s (client#2 +1978 s after a restart), i.e. after the first faults.
- RSS rises in steps at fault windows and is flat between them. Auto server: 15.7 MiB flat until the first both-path outage (t+1800 s, baseline taken at +1798 s, right before it) -> 17.9, -> 19.7 at the path-0 outage (t+3600 s) -> 25.0 at the second both-path outage (t+5430 s), then flat 25.0 to the end (last 30 min). Realtime server: 16.7-16.8 flat, one step to 23.5 at the second both-path outage, flat after. Clients show the same steps at the both-path windows. fds flat 15->15.
- So the growth the scorer counts is the high-water marks of the first-ever fault bursts (buffers grown during a 20 s both-path outage) that fall after the baseline. The plateaus (23.5-25.6 MiB) are higher than soak-03 (about 18-21 MiB); candidates are the 600 pps content row and the held load on top of the faults, not separated here. Whether the plateau is a bounded fault high-water or a slow ratchet is not settled by one 2 h leg: a 4 h run of the same legs, or a score taken with the baseline after the first both-path outage, would settle it. No claim of a leak either way.
- Scorer issue in the new script: with 2 h legs the 25 % cap puts the baseline before the first both-path outage; the 20 % limit was derived for baselines after the first faults. It needs an owner/derivation decision (baseline rule for short legs), not a back-solved number.

Also noted: Realtime client#1 +20.0 % is printed as growth 20.0 % but not listed in the FAIL reasons (growth exactly at/below the limit, rounding), only server#1 and client#2 are.

Unscored INFO: `client resolv.conf not restored after SIGKILL` (known; informational in the scorer), `[DPRICE]` line absent (v0.2.0 does not print it; the scorer treats it as INFO).

## Re-score with the first-complete-fault-cycle baseline (scorer commit on `soak-realtime-leg`)

New rule: the RSS baseline is the sample right after the first moment every fault kind of the leg (single-path outage, both-path outage, client restart) has occurred once and recovered (each kind's first end + its scorer recovery window; here t+3251 s, the client restart + 10 s); growth is judged from there to the end. Fewer than one fault-free interval (median fault spacing, 600 s) left after that point reports "not measurable", not PASS. The 20 % limit is unchanged (existing criterion, provenance recorded debt). The old rule is printed beside it, not gated. Re-scored from `soak-v020-baseline/run/` (ping.log was not copied, so only the RSS row is meaningful in this re-score).

| process | old baseline (min(3600 s, 25 % life)) | new baseline (first complete cycle) |
|---|---|---|
| auto server | +39.1 % (15.7->25.0 MiB, at +1798 s) | +40.1 % (17.8->25.0 MiB, at +3251 s) |
| auto client#1 (killed at +3240 s) | +40.2 % | not measurable (dies before the cycle completes) |
| auto client#2 (restarted) | +50.2 % | +82.0 % (14.1->25.6 MiB; the baseline is its own start, so it counts its warm-up) |
| realtime server | +43.4 % (16.3->23.5) | +44.2 % (16.3->23.5, at +3251 s) |
| realtime client#1 | +20.0 % | not measurable |
| realtime client#2 | +28.7 % | +47.1 % (14.1->20.8) |

Both legs still FAIL RSS. The new baseline does not remove the growth, because RSS is not flat after the first cycle: the second both-path outage (t+5400 s) steps every process up again after it was flat since the first cycle.
- Auto server: 15.4 (to +1200 s), 17.9 after the 1st both outage (+1800), 19.7 after the path-0 outage (+3600), 25.0 after the 2nd both outage (+5400), flat 25.0 to the end. Auto client#2: 17.0 -> 25.6 at +5400.
- Realtime server: 16.7-16.9 from +1800 to +4800, 23.5 after +5400, flat. Realtime client#2: 16.2 -> 15.1 -> 20.5 at +5400, 20.8 at the end.
So the data does not support "a fixed high-water mark of the first faults": the second both-path outage adds +5 to +8 MiB again, in server and client alike. Whether that is a ratchet per both-path outage or a bounded tail is not decided by one leg (2 both outages per leg); a leg with 4+ both outages would show it.

Plateau RSS (median of the last 30 min) against soak-03 (18-21 MiB): Auto server 25.0, client 25.6 MiB; Realtime server 23.5, client 20.8 MiB. The rises are in BOTH processes and coincide with the both-path outages (+1800, +5400), not with the start of the content row; the content row (600 pps one-way) alone would not step the server and client at the same fault windows, but this run cannot separate content row from fault effect (no leg without the row). Realtime client (20.8) is inside the soak-03 range; the other three are 2-5 MiB above it.
