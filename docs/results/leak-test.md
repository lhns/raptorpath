# RSS leak test (VM2), launched 2026-12-28T00:09Z

Question: the v0.2.0 baseline soak shows RSS stepping up at each both-path outage (Auto server 15.4 -> 17.9 -> 19.7 -> 25.0 MiB) and flat between. Ratchet per both-path outage (leak), or bounded high-water mark? Is it on current main too?

## Setup
- Binary: github main 9022d0b5, git archive (main.tar sha256 1c0244f6de71...), same sha256 on the VM, `cargo build --release --locked`, fresh target dir. Binary sha256 and version in chain.log on the VM.
- Scripts: branch `soak-realtime-leg` 6c65de0f (463b50c0 plus `soak.sh --both-only SECS`, test in tools/soak/test_score.py, pushed).
- Chain on VM2 (dir /tmp/leak, launcher /tmp/leak-chain.sh, under `timeout 17400`): build, then two legs, each `soak.sh --hint auto --duration 7200 --both-only 600 --out ...`, SOAK_SAT_S=0 (no saturating row). End line `CHAIN-DONE` in /tmp/leak/chain.log.
  - leg 1: `--content-udp 600` -> /tmp/leak/leg1-content
  - leg 2: no content row -> /tmp/leak/leg2-nocontent
- Faults: ONLY both-path outages of 20 s (the soak's both-path length), at t = 600, 1200, ... 6600 s = 11 per leg. No single-path outages, no client kill (the soak.sh startdown at launch, one path down 45 s, still happens before t0). Held load 18 Mbit/s, ping, 1 MB fetch loop as in the soak.
- RSS sampling: soak.sh sampler, every 10 s (not per second; a 20 s outage plus the 60 s windows below is covered 6+ times). samples.tsv.
- Start 2026-12-28T00:09Z. Expected: build done ~00:20, leg 1 ends ~02:25, leg 2 ends ~04:30, CHAIN-DONE ~04:31Z. Hard stop 05:09Z.

## Scoring
After CHAIN-DONE: copy /tmp/leak (logs, samples.tsv, events.tsv, meta.txt; skip big files), scrub, delete run dir.
`python3 evidence/leak/steps.py <leg dir>` prints, per both-path outage k and per role (server, client): median RSS 60 s before both_start, median RSS in [both_end+60, +120] s, and the step.
- Bounded high-water mark: steps shrink toward 0 within a few outages and RSS reaches a plateau (late steps ~0, flat last 30 min).
- Ratchet (leak): the step stays about constant (or grows) at every one of the 11 outages, RSS rises linearly in outage count (fit RSS vs k: slope > 0 with late steps the same size as early ones).
- Content on vs off: compare plateau and step sizes of leg 1 vs leg 2. If both steps and plateau are alike, the content row is not the cause. fds and threads in samples.tsv as a side check.
- Current main: this run is main. The v0.2.0 baseline had 2 both outages/leg (steps +2.2, +5.3 server; +5.6, +8.6 client; same script on v0.2.0, `steps.py` on soak-v020-baseline/run/auto). Compare step sizes and plateau (baseline plateau 25.0 / 25.6 MiB).
- Caveat: one binary only (main, not v0.2.0 on the same schedule). If main shows a ratchet, a rerun of v0.2.0 on this schedule says whether it is old.

## Result (2026-12-28, run ended 04:31Z, both legs complete)
Data: evidence\release\leak-vm2\{leg1-content,leg2-nocontent}\ (samples, events, score, steps.txt, gauges-*.txt, diag-*.log.gz; scrubbed, 0 hits). Scorer script: evidence\leak\steps.py; gauge script evidence\leak\gauges.py (medians of the 60 s before / [end+60,+120] s after each outage).
Scorer RESULT FAIL on both legs is expected: no single-path outage, no client restart in this schedule (checks "not recorded"), plus the soak's RSS-growth rule (baseline +625 s) at +7 %/+27 % (leg 1) and +23 %/+36 % (leg 2) which is the early steps. Both-path outages carried again each time (leg 1 <= 1.1 s, leg 2 <= 2.2 s). No panic, both alive, fds flat at 15, threads 5. Binary prints "raptorpath 0.2.0" (main 9022d0b5).

RSS step per both-path outage, MiB (k = 1..11):
- leg 1 server: +5.52 -0.16 +0.65 +1.66 -1.06 +0.20 0.00 +1.58 -1.07 +0.11 0.00 ; RSS 15.9 -> ~22.9 (max 27.1, falls back to ~23 after each peak)
- leg 1 client: +5.00 +0.34 +1.41 +1.42 +0.85 +0.02 -0.52 +2.35 +0.12 0.00 0.00 ; 17.9 -> 29.0 (max 29.3)
- leg 2 server: +0.12 +0.05 +0.01 0 0 0 +1.11 +0.04 0 0 0 ; 13.8 -> 17.2 (max 17.2)
- leg 2 client: +0.79 +1.63 +2.33 -0.20 +0.09 0 +1.19 +0.39 -0.60 0 0 ; 13.7 -> 19.7 (max 20.3)

Gauge check ([DIAG], instantaneous fields: infl, p0/p1 infl, sout, cwnd, wnd2 window, srel, eb_depth, dgq space): before/after each outage they return to the same level, no trend over 11 outages on either side or leg (e.g. leg 2 server infl 40-46 before, 40-47 after at every k; leg 1 client infl 273-296 before, flat). [RJ] swap_live = 0 in all 57 k lines per leg; gen = deaths at the end. Caveat: [DIAG] has no heap, store-bytes, reorder/retransmit-buffer-bytes or pool-size gauge; its `eb_end` store/cap numbers are cumulative burst-end counters, not sizes. So "engine-held state is flat" is shown for in-flight/window/queue counts only, not for byte sizes of internal buffers.

## Verdict
BOUNDED high-water mark, not a per-outage ratchet, on current main.
- Steps are not constant: they are mixed in sign and shrink to 0 in the last 2-3 outages in every one of the four series (late steps 0.00 to +0.12, early +2 to +5.5). Leg 1 server oscillates 22-24.5 MiB with no trend after k=1; RSS falls back after peaks (27.1 -> 22.9), which a leak would not do.
- Engine gauges return to the pre-outage level while RSS stays stepped: allocator retention / high-water of the transient burst, not engine-held state (within the gauge caveat above).
- Content on vs off: content raises the plateau (server ~23 vs 17.2, client ~29 vs 19.7 MiB) and the first-outage step (server +5.5 vs +0.1), consistent with its ~2x in-flight (server infl ~90 vs ~43, client ~285 vs ~105; 600 pps extra stream). It is a load level effect, not a ratchet: both legs plateau.
- vs v0.2.0 baseline (2 outages/leg): Auto server +2.2/+5.3 MiB, plateau ~25 MiB. Main with content: server plateau ~23 (max 27.1), same range; main without content 17.2. No sign main is worse.
- Limit: 11 outages, one binary. Leg 1 client kept climbing until k=8 (~80 min) and was flat for only the last 3 outages; a longer run (e.g. 20+ outages) would tighten "plateau". v0.2.0 on this schedule was not run (not needed: no ratchet on main).
