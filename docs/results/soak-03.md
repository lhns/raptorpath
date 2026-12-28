# Soak 03: github main ce70061d (fixed flow loop), VM2, 4 h

## Scoring plan (written before the run ended, per the coordinator)
- Engine source: raptorpath/src is unchanged between 177d9710 and ce70061d (diff touches only tests, docs, roadmap and tools/soak/soak.sh flow_loop), so the binary should equal soak-02's 0b7140bf; sha recorded below.
- The fixed harness runs short flows every 10 s including through the fault windows that had no flows in soak-02 (t ~ 1200, 1800, 2400, 3600, 4800, 5400, 12000, 12600, 13200 s).
- Short flows are scored in two sets: INSIDE fault windows (fault start to recovery + 5 s, from events.tsv) and OUTSIDE. Only OUTSIDE compares with soak-02 and 0.1.0. INSIDE is reported as a first measurement (count, failures, p50/p99); any failure there is flagged explicitly.
- CPU, ping and held-load shifts versus soak-02 / 0.1.0 may be instrument-driven (many more flows now: ~1440 at 10 s vs 2193 back-to-back with holes); marked as such.

## Setup (as run)
- github main ce70061d, built on VM2 with `cargo build --release --locked`, fresh target dir (12 m). Binary sha256 0b7140bf9a7f... = soak-02's binary (177d9710): engine unchanged, as predicted (raptorpath/src has no diff 177d9710..ce70061d).
- `soak.sh --duration 14400 --rate-limit 13.7,6.8` under `timeout 17000`, same topology/schedule as soak-02 (meta.txt identical apart from bin path). Started 12:15Z, ended 16:22Z (rc=0). Data: `soak-03-vm2/` (score.txt = soak.sh verdict, PSK not copied, VM user/host/home scrubbed, 0 grep hits).

RESULT (soak.sh): PASS, every criterion. soak-02 failed one (single-path gap 3.8 s), 0.1.0 failed two.

| Criterion | 0.1.0 | soak-02 (177d9710) | soak-03 (ce70061d) |
|---|---|---|---|
| Single-path outage gap (limit 3 s), 11 outages | 1.2-2.6 x10, 3.1 x1 | 1.2-2.1 x10, 3.8 x1 | 1.2-2.2 s, max 2.2 (path 0 x2: 2.2, 2.2; path 1 max 1.4); no outlier. PASS |
| Both-path outage (limit 5 s) | 0.7-1.9 s | 0.7-1.4 s | 0.8, 0.8, 0.7, 2.5 s. PASS (2.5 s is the largest ever of the three runs, still half the limit) |
| Client restart (limit 10 s) | 1.4 s | 1.4 s | 1.4 s |
| RSS growth / fds | client#2 +20.6 % FAIL; server +12.1 %; fds 15->15 | client#2 +1.5 %; server +13.6 %; client#1 +15.6 %; fds 15->15 | server +8.6 %, client#1 +10.3 %, client#2 +9.5 %; fds 15->15 |
| Panics | none | none | none; both alive at end |
| ERROR lines | 32, 3 kinds | 32, 3 kinds | 32, 3 kinds, identical (19 LocallyClosed server, 11 TimedOut client, 2 ApplicationClosed server) |
| Routes / resolv.conf | ok | ok | ok (resolv not restored after SIGKILL: INFO, as before) |

The single-path 3.8 s tail did not reproduce on an identical binary: it is run-to-run variation in a tail event (1 of 11 outages in two runs, 0 of 11 in this one), not a code difference.

## Short flows (fixed harness: 1450 flows at 10 s cadence over the whole run, no hole; largest gap between flow starts 21.9 s = one flow spanning a both-path outage)
Fault windows = fault start to fault end + 5 s (events.tsv); a flow counts as inside if it overlaps one.

| Set | count | failures | p50 | p99 | max |
|---|---|---|---|---|---|
| OUTSIDE (compares with soak-02 / 0.1.0) | 1398 | 0 | 1.56 s | 2.74 s | 3.90 s |
| INSIDE fault windows (first measurement) | 52 | 0 | 1.91 s | 21.65 s | 21.74 s |
| soak-02 (all, covered time only) | 2193 | 0 | 1.55 | 2.91 | 22.21 |
| 0.1.0 (all) | 4151 | 0 | 1.56 | 2.90 | 24.25 |

- OUTSIDE: p50 1.56 s identical, p99 2.74 s vs 2.91 / 2.90 (not worse), no failures. soak.sh's own criterion (all flows, 1434/1434, p50 1.56, p99 3.65, max 21.74) includes the in-window flows; one flow in the client-kill window is excluded by the scorer (1/1 complete).
- INSIDE: 0 failures, none flagged. All 52 completed rc=0 / HTTP 200 / 1 048 576 bytes. The slow ones are the flow that was running when the fault hit: single-path outages 2.5-8.1 s (max 8.07 s, t=1200), both-path outages 19.4-21.7 s (the flow rides out the 20 s outage and completes; 4 windows: 21.74, 20.38, 19.41, 21.65 s). Flows started after the fault began on a single path ran at normal speed (1.0-3.3 s).
- Coverage: every one of the 15 fault windows (all 11 single-path + 4 both-path) has flow evidence: 4 flows per single-path window, 2 per both-path window, 0 failures. The nine windows soak-02 could not see (t = 1200, 1800, 2400, 3600, 4800, 5400, 12000, 12600, 13200) all show completed flows. The client-kill window (t~6482) has 1 flow, rc 0, 1.37 s. No flow holes.

## RSS over time (MiB, by process age)
| Process | start | 30 min | 1 h | 2 h | 3 h | end |
|---|---|---|---|---|---|---|
| server (soak-03) | 9.5 | 15.1 | 16.5 | 16.5 | 17.8 | 18.6 |
| server soak-02 / 0.1.0 | 9.6 | 15.4 / 16.8 | 17.8 / 18.7 | 17.5 / 18.7 | 19.5 / 19.1 | 20.1 / 21.0 |
| client#1 (killed t=6.5 ks) | 9.5 | 15.0 | 16.3 | 16.5 (at 6.5 ks, ~1.8 h) | - | - |
| client#2 (restarted) | 11.4 | 16.2 | 16.6 | 18.0 | 18.0 (last sample at 2.2 h age) | 18.0 |
Plateaus are lower than in soak-02 (server 18.6 vs 20.1, clients 16.5/18.0 vs 18.1/21.6) with the same binary: allocator/timing variation in the same band, not a code change. The server still creeps slowly (16.5 at 2 h -> 18.6 end, +2.1 MiB over 2.2 h), same shape as both earlier runs; fds flat 15. No unbounded growth.

## CPU, ping, held load (note: possibly instrument-driven; the fixed loop runs flows every 10 s through the whole run, soak-02 ran ~1.7 s back-to-back for part of it and had holes, so the load mix differs)
- CPU mean server / client: 85.0 / 87.3 % (max 101.7 / 101.6) vs soak-02 85.0 / 88.0 (max 114.9 / 111.5) vs 0.1.0 90.9 / 94.3. Same; lower maxima.
- Ping under held load p50 / p95 / max: 72 / 126 / 1968 ms vs soak-02 74 / 153 / 2033 vs 0.1.0 80 / 180 / 1772. Slightly better p50/p95; shift possibly due to flow cadence.
- Ping under saturation p50 / p95: 78 / 117 ms vs 80 / 116 vs 74 / 96. Same.
- Held 18 Mbit/s 30 s means after faults: 15.3-16.9 (max 18.4, none over the limit) vs 13.8-18.7 / 14.0-18.6.
- Path-0 outage carried goodput (25 s windows): 5.3-6.0 mean, ranges 1.1-14.7 vs 4.9-6.3 / 4.2-6.3 mean.
- Host CPU pressure some avg10 mean 4.7 %, p95 5.3 %.

## Verdict
Soak PASS on identical engine binary. The 3.8 s outage outlier of soak-02 did not recur; the largest single-path gap is 2.2 s. Fault-window flows are all successful (first measurement; no flow holes anywhere). Open: both-path restore 2.5 s (single sample, in limit); server RSS still creeps ~1 MiB/h late in the run (bounded so far, within criterion).
