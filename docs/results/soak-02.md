# Soak 02: github main 177d9710 vs v0.1.0 (VM2, 4 h)

Binary sha256 0b7140bf..., `soak.sh --duration 14400 --rate-limit 13.7,6.8`, same setup as the 0.1.0 soak (bin c36f3f4a3ebb).
Data: `soak-02-vm2/` (score.txt = soak.sh verdict). 0.1.0: `soak-rc-vm2/full/` and `soak-rc-vm2/full-score.txt`.
VM user, host and home path scrubbed (grep 0 hits). The PSK file was unreadable and is not copied.

RESULT (soak.sh): FAIL, one criterion (single-path outage ping gap). 0.1.0 failed two (that one and RSS growth).

| Criterion | 0.1.0 | now | verdict now |
|---|---|---|---|
| Engine pids sampled | ok | ok | PASS |
| No panic, both alive | ok | ok | PASS |
| Single-path outage gap (limit 3 s), 11 outages | 1.2-2.6 s x10, 3.1 s x1 | 1.2-2.1 s x10, 3.8 s x1 (path 0, 4th outage, ~t=3600 s) | FAIL (worse outlier: 3.8 vs 3.1; the other 10 are 1.2-2.1 vs 1.2-2.6) |
| Both-path outage (limit 5 s) | 0.7-1.9 s | 0.7-1.4 s (1.4, 0.8, 0.9, 0.7) | PASS |
| Client restart (limit 10 s) | 1.4 s | 1.4 s | PASS |
| Short flows | 4151/4151, p50 1.56, p99 2.90, max 24.25 s | 2193/2193, p50 1.55, p99 2.91, max 22.21 s | PASS |
| RSS growth / fds | client#2 +20.6 % FAIL; server +12.1 %, client#1 +11.3 %; fds 15->15 | client#2 +1.5 % (21.3->21.6, baseline +1978 s); server +13.6 % (17.7->20.1); client#1 +15.6 %; fds 15->15 | PASS |
| Routes and resolv.conf restored | ok | ok | PASS |
| CPU mean (server / client) | 90.9 / 94.3 % | 85.0 / 88.0 % (max 114.9 / 111.5) | info, lower |
| Ping under held load p50 / p95 / max | 80 / 180 / 1772 ms | 74 / 153 / 2033 ms | info, p50 and p95 better |
| Ping under saturation p50 / p95 | 74 / 96 ms | 80 / 116 ms | info, slightly worse |
| Held 18 Mbit/s, 30 s means after faults | 14.0-18.6 (max 18.6) | 13.8-18.7 (max 18.7); none over the limit | info, same |
| Path-0 outage carried goodput (25 s windows) | 4.2-6.3 mean | 4.9-6.3 mean | info, same |
| ERROR lines | 32, 3 kinds | 32, 3 kinds, identical (19 LocallyClosed server, 11 TimedOut client, 2 ApplicationClosed server) | no new kinds |

## RSS over time (MiB; the criterion's baseline is a later point, +1 h of process age)
Process age: start / 30 min / 1 h / 2 h / 3 h / end.
- now server: 9.6 / 15.4 / 17.8 / 17.5 / 19.5 / 20.1 (end t=14.5 ks). 0.1.0 server: 9.6 / 16.8 / 18.7 / 18.7 / 19.1 / 21.0.
- now client#1 (killed at 6.5 ks): 9.7 / 15.7 / 18.2 / ... / 18.1. 0.1.0: 9.5 / 16.7 / 18.5 / ... / 18.8.
- now client#2 (restarted): 8.7 / 16.5 / 21.4 / 21.6 (at 2 h age) / 21.6 end. 0.1.0: 10.3 / 16.1 / 20.1 / 21.1 / 21.1.
Does it flatten? Clients yes (flat from ~1 h of age). The server does not fully: after the first hour it creeps 17.8 -> 20.1 (+2.3 MiB over 3 h, the slope falling, flat over the last ~30 min). 0.1.0 server crept the same way (18.7 -> 21.0). The new PASS on client#2 comes from a different baseline point (client#2 +1978 s was already at 21.3 here, 17.5 in 0.1.0), not from any change in the plateau (~21.5 vs ~21.1 MiB). Treat the RSS PASS as threshold luck: both runs plateau at the same level.

## New or notable
- No panics, no new ERROR kinds (the 32 lines match 0.1.0 exactly), no stalls beyond the single-path outage tail.
- The 3.8 s single-path gap is the only failing criterion; it is a tail event (1 of 11) like the 3.1 s in 0.1.0, and now slightly larger. Not resolved by main 177d9710.
- Harness caveat: flows.tsv in this run has no flows between t=903 s and t=5910 s (a 5006 s hole) and none after t=10.9 ks, so 2193 vs 4151 is not a rate change. 0.1.0 also has holes (none between ~1 h and ~2 h, none after ~3.7 h). Cause not investigated; the short-flow criterion is judged on fewer samples than the headline count implies.
- resolv.conf after SIGKILL not restored (INFO, same as 0.1.0).

VM2 cleaned: ~/so2 removed, no raptorpath process, no netns, no /tmp/rwm-vm.lock.
