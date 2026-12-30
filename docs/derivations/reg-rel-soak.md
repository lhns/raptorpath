# Soak of the real kernel tunnel (rel-soak): registration

**Status:** harness built and proven locally in a privileged container (smoke mode, see ยง6); the
4 h run is owed on a test VM (one session, at most 5 h). Roadmap node `rel-soak`.

Every earlier row is a transfer of seconds to minutes. This run asks whether the release binary,
as the README starts it, keeps a tunnel alive for hours under steady load and scheduled faults:
no crash, no leak, bounded recovery, clean exit. It scores no law and registers no prediction.

## 1. Rig

`tools/soak/soak.sh` (root; needs `ip`, `tc`, `iptables`, `iperf3`, `curl`, `python3`, iputils `ping`).
Two namespaces, `rp-soak-cli` and `rp-soak-srv`, joined by two veth paths with netem on each egress
(so each direction is shaped alike; delay is one-way, the L1 convention):

| path | rate | one-way delay | loss | subnet |
|---|---|---|---|---|
| 0 | 20 Mbit/s | 20 ms | 0.5 % | 10.77.0.0/24 |
| 1 | 10 Mbit/s | 40 ms | 1 % | 10.78.0.0/24 |

The release binary runs with a PSK file, `RWM_DIAG=1`, `--protocol-hint auto`, and the README's
command lines (server: `--bind 0.0.0.0:4433,0.0.0.0:4434`; client: the same binds plus one peer per
path; tunnel 10.99.0.1 / 10.99.0.2). The client also takes `--route 192.168.50.0/24 --dns 10.99.0.1`
so that restore at exit is observable (each namespace has a private resolv.conf).

## 2. Load, all the time

- iperf3 TCP stream through the tunnel paced at 18 Mbit/s (60 % of the 30 Mbit/s capacity),
  restarted every hour (`-t 3600` in a loop). The pacing is `--fq-rate 18M` (SO_MAX_PACING_RATE,
  kernel-internal pacing, no fq qdisc needed), not `-b 18M`: `-b` throttles on the cumulative average,
  so after every stall it sent 21-40 Mbit/s until it had caught up, and "60 %" became a saturating
  flow after each fault (the standing-queue write-up, lost; see roadmap infra-defect-lost-evidence). Both ends log a 1 s interval with an epoch
  timestamp. `score.py` reports the largest 30 s mean of the sender's 1 s intervals, overall and in
  the 30 s after each fault, against 110 % of 18 Mbit/s (INFO row "held load stays at its rate"). The
  sender's 1 s intervals count bytes accepted by the socket: they come in lumps (0/10/21/32 Mbit/s) and
  jump when an outage frees the buffer, so only a window longer than the old catch-up is read. Checked
  in a bare netns pair with a 15 s outage: `-b 18M` sent 27-29 Mbit/s for 15 s after it; `--fq-rate 18M`
  arrived at the receiver at 17.4-19.1 Mbit/s in every 1 s interval, before and after (the sender's own
  1 s intervals reached 22.7 there, an accounting artifact).
- `ping -D -i 1` to the server's tunnel address.
- Every 10 s: curl a 1 MB object from a python http server in the server namespace; time recorded,
  60 s timeout, a flow counts as complete on exit 0, HTTP 200 and exactly 1048576 bytes.
- Every 10 s: RSS, CPU %, fd count, threads of both processes (`samples.tsv`); the host's
  `/proc/pressure/cpu` "some" line (`pressure.tsv`); the `[DIAG]` and `[RJ]` lines are extracted
  from the logs (`diag-*.log`); panics and ERROR lines are scanned.
- CPUs: the server and the client raptorpath each get 2 cores (`taskset`, `SOAK_ENGINE_CPUS`); the
  script, iperf3, ping, curl, the http server and the sampler share the remaining ones. With fewer
  than 6 usable cores nothing is pinned and `meta.txt` says so. Pinning cannot isolate kernel work
  (veth, netem, softirq) or other tenants of the host, hence the pressure record: a run with a high
  host `some avg10` is not a clean measurement of the engine.

### 2a. Saturating row (INFO)

After the schedule ends (`run_end` is stamped first, so the criteria and the RSS window do not see
it) the held iperf3 is stopped, the queue drains for 15 s, and an unlimited TCP flow runs for 2 min
with both paths up (`sat_start`/`sat_end`, `iperf-sat.log`). Ping keeps running. `score.py` reports
ping p50/p95/max from 10 s into the row. It is the "overload" operating point, next to the 60 % held
load, and gates nothing.

## 3. Faults (`tools/soak/schedule.py`)

| fault | full run (4 h) | smoke (10 min) |
|---|---|---|
| one path dark 30 s (iptables DROP both directions on the client veth), paths alternate | every 20 min | every 100 s |
| both paths dark 20 s (under the hold time) | once an hour, at +30 min | once, at 400 s |
| client SIGKILL, restart 1 s later; the server stays up | once, at 45 % of the run | at 270 s |
| one path down at client start | once, before the clock starts | same |

Events never overlap (a lower-priority one that would is dropped and said so; priority kill, both,
single). Nothing starts in the first 60 s or ends in the last 30 s. A build that cannot start with
a path down (it exits, known-limits `rel-start-with-missing-path`) is recorded as unsupported, the
path is restored and the run carries on with a normal start; the result is INFO, not a criterion.

## 4. Pass criteria (encoded in `tools/soak/score.py`, constants at its top)

1. No panic in either log; both processes alive at the end, apart from the planned kill (a dead
   sample of the client outside the kill-to-restart window, or of the server, fails).
2. After every single-path outage, ping continues with no gap over 3 s: the largest gap between
   consecutive replies overlapping [outage start, restore + 10 s].
   *Why this one is kept although it may fail by design (written before any release-candidate run).*
   The held load is 18 Mbit/s, but the surviving path 1 alone carries about 10 Mbit/s of goodput
   (path 0 about 17). After a path-0 outage the offered load therefore exceeds what the tunnel can
   deliver, and a queue grows at the TUN intake. The intake is sized in packets (4096) with no
   bound in time (`standing-queue.md` ง2), so ping waits behind it: the gap is the size of that
   queue over the surviving rate. Either the tunnel bounds its intake (a law change in progress,
   roadmap `rel-defect-tunnel-standing-queue`), and the gap stays under 3 s, or the gap is expected
   and this criterion is the wrong one. It is the acceptance test of that intake law: do not relax
   it to make a run pass, and do not read a failure of it as a harness defect. Path-1 outages
   (path 0 carries 17 Mbit/s, under the load) should pass today. Path-0 goodput during the outage
   is reported (INFO) next to the gap so that the two are read together.
3. After the both-paths outage the first ping reply comes within 5 s of the restore.
4. After the client restart the first ping reply comes within 10 s of the restart command.
5. At least 99 % of short flows complete; their p50, p99 and max time are reported. Below 100 flows
   (smoke) the rate is INFO: 1 % is under one flow.
6. RSS growth under 20 % and fd count stable, per process incarnation (the restarted client is a new
   one): median of 6 samples at the baseline against median of the last 6. The baseline is 1 h into
   the incarnation, or 25 % of its life if that is shorter (smoke: 120 s). Incarnations under 120 s
   are not scored. fd count may grow by at most max(5, 10 %).
7. Routes and resolv.conf of the host and both namespaces are equal before the start and after a
   graceful (SIGTERM) stop of both processes. A SIGKILLed client cannot restore resolv.conf (it
   leaves the managed file, and its successor does not save that file as the previous one), so
   the harness records `resolv_stale_after_kill` (INFO) and puts the baseline back right after the
   kill; the final graceful stop is then judged on its own.

Reported, not gating: ping p50/p95/max under the held load (outside fault windows) and under
saturation (ง2a); the held load's largest 1 s interval against 110 % of its rate; receiver goodput
during each path-0 outage; host CPU pressure; the pinning plan; ERROR lines (count, top distinct
messages), mean and max CPU %, peak RSS, iperf3 log, the `[DIAG]`/`[RJ]` line count, the start-with-a-path-down outcome.

`soak.sh` runs `score.py` on its output directory and exits with its status (0 pass, 1 fail,
2 harness error). Tests: `python3 tools/soak/test_score.py` (each criterion has a case that fails
without its check; schedule invariants).

## 5. Running it

```bash
cargo build --release
sudo bash tools/soak/soak.sh --bin target/release/raptorpath --out /var/tmp/soak   # 4 h
sudo bash tools/soak/soak.sh --bin target/release/raptorpath --smoke               # 10 min
python3 tools/soak/score.py /var/tmp/soak [--json]                                 # re-score
```

`--duration SECS` sets another length (the schedule keeps the full-run cadence, so a short custom
run may hold few or no faults; use `--smoke` for a short run). Output files: `events.tsv`,
`ping.log`, `flows.tsv`, `samples.tsv`, `server.log`, `client.log`, `diag-*.log`, `iperf*.log`,
`iperf-sat.log`, `pressure.tsv`, `state-{before,after}.txt`, `meta.txt`, `score.txt`.
