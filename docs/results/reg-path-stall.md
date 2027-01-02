# Registration: the path-stall fix D1, VM guard (roadmap `rec-defect-path-stall`)

Bug-fix bar (CLAUDE.md): a test that fails without the fix (`sim_path_stall::diag_does_not_move_the_outage_cell`, in the branch CI), the fix's gauge firing on the
VM rows, and no regression against main. Design and the guard's spec: `docs/derivations/path-stall.md` on `fix-path-stall` (sections 2-4). One change per session:
this tests D1 alone (the `RWM_DIAG` tick no longer expires active legs' in-flight charges; the report tick's sweep, every T_rep = 2 s, is the only expiry).
D2 (the probe's cost) is not built and not tested here. Stage G (Bulk, plan 41d) is outside this brief.

## 0. What is registered here, and what is not

- **Stage O (the clause and the gauge): registered, kit built, dry-run on the host, staged on VM1 and launched by an armed launcher. Session S1, about 2.6 h.**
- **The off-Bulk core A (c2, c8), R, P, M (form `guard-offbulk.md`, identity variant): registered in section 7 but NOT armed.** It cannot run in S1's 5 h:
  the L1 off-Bulk envelope (`tools/l1/loopdiag_offbulk.sh`) refuses to launch without a passing rehearsal run directory (`LD_RUN_OBR`: it builds the seats, runs
  the tools tests and a smoke of every stage; the cleanup-CPU rehearsal measured 3.5 h of budget) and then runs the core at 10 940 s typical, 16 200 s hard
  (`plan_offbulk.py budget` on the block below). That is two further sessions (about 3.5 h and 3-4.5 h). It has no stored VM run since the rho < 1 seat and the
  delivery price landed, so its first live run is its rehearsal. The coordinator decides whether to spend them, or to read no-regression from stage O's own
  two-sided reads (section 5, SAME lines) plus the host trace identity of `path-stall.md` section 3.

## 1. Arms and build

| arm | tree | built from |
|---|---|---|
| B | github main `56d1d1d59f4b17eda4b9074f508bd8f4e2be7783` (the engine of RC `df7ca01e`; the diff is the version string 0.3.0 -> 0.2.0 in Cargo.toml and Cargo.lock) | `B.tar` = `git archive` of that commit |
| C | github `fix-path-stall` `264f85abfbb8d4e2cd7c278dcbc67f081d9140e5` (CI and binid green; engine diff against B: `net/diag.rs` only, plus tests and `required-features`) | `C.tar` = `git archive` of that commit |

Tar sha256 (verified at both ends): `B.tar` `3b8a2cc620c40c181737a20a37e25d95bdb6daf6294a3474440f8941b23a3eb1`; `C.tar` `f8487f17af5db033bdd421c131f22bb195c947504b31834c2732850295082f90`; `rig.tar` `eea8cfa6f1b3cced49db5882c0111443ce5611ece6d0e7f7c873d79c6a54cd21`

- Built on VM1 by the session's `build.sh`: unpack each tar into a fresh dir, `cd raptorpath && CARGO_TARGET_DIR=<fresh dir> cargo build --release --locked` (from the
  crate dir, RUNBOOK 3 and `soak030/repro.md`), copy the binary, delete the target. The two binary sha256 are recorded in `bin.sha` (no earlier build exists
  for them; the release binary differs from RC's because the version string differs) and every leg's witness ties its `meta.txt` `bin_sha256` to them. B and C must differ
  (else the session stops). Wire version 14 on both (`protocol.rs`; the witness reads `handshake complete local_version=14 peer_version=14`).
- Both arms run with `RWM_DIAG=1` (the soak rig sets it; every VM row of every guard does): the bug lives only there.
- Rig: `tools/soak` of `264f85ab` (identical at `56d1d1d5`), `rig.tar`; `soak.sh` sha256 `87f176de2d7783f34f011d2561ebd2f338ad76f6f918e84be24cac64c4ebe4fb`
  (checked at build). The kit's `pstall-soak.sh` is that `soak.sh` plus three lines (`--sched FILE`: the fault schedule from a file; `soak.patch`). Nothing else differs.

## 2. Cell O

The soak's own cell, driven by `pstall-soak.sh` (the leg of `tools/soak/soak.sh`, as the 0.3.0 soak ran it): two namespaces, path 0 20 Mbit/s 20 ms 0.5 % and path 1
10 Mbit/s 40 ms 1 % one way per egress (netem, limit 1000), no `--rate-limit`, held iperf3 TCP `--fq-rate 18M`, a 1 s `ping -D -i 1`, the 1 MB short-flow loop every 10 s,
the 600 pps 200 B content row (`--content-udp 600`, 600 s segments), engines pinned 2 cores each, `RWM_DIAG=1`, client started with path 1 dark for 45 s (`STARTDOWN`), no saturation
row (`SOAK_SAT_S=0`), no other fault. Path 0 is cut both ways (iptables DROP on the client) for 30 s (`SINGLE_DUR`, the soak's) **12 times per leg**, at the onsets below.
Legs: Realtime and Auto, each for B and C: four scored legs (and two smoke legs, section 6). `n` = 12 outages per arm and hint (the brief's).

## 3. Schedule (`sched.py`; the same list on every leg)

`onset_k = 90 + 120 k + u_k` seconds after the loads start, k = 0..11, `u_k` in [0, 1) stratified: `u_k = (rank_k + r_k) / 12`, `rank_k` a permutation of 0..11 and `r_k` in [0, 1)
both drawn by sha256 of `20270101:<perm|r>:k` (no RNG library; the seed is a declared label). It varies the ping's 1 Hz phase across the twelve strata, which is the variable the
defect aliases with (`path-stall.md` section 0). `u_k`: 0:0.6417, 1:0.3394, 2:0.9081, 3:0.1293, 4:0.0196, 5:0.6795, 6:0.9287, 7:0.4819, 8:0.1948, 9:0.2747, 10:0.5469, 11:0.8148

| constant | value | provenance |
|---|---|---|
| outage length | 30 s | `soak.sh` `SINGLE_DUR`: the soak's own |
| first onset | 90 s | `schedule.py` `start_pad` 60 s + one outage length: the tunnel and the held flow settle (the scorer skips 60 s, `HELD_SKIP_S`) |
| period | 120 s | the rig's least spacing is GUARD 5 + 30 + SETTLE 25 = 60 s (`schedule.py`); 120 s leaves a second 60 s for path 0 to be taken back. Not assumed: the smoke gate reads the client's `np_act = 2` at the second onset, and a leg with an onset not armed is reported (`a<np_act>` on each OUTAGE line; armed = the largest `np_act` over the last three `[DIAG]` lines up to the onset, so a saturated tick is not read as a dark path) |
| leg duration | 1 500 s | 90 + 12 x 120 - 30: the last outage ends at about 1 441 s, its window (+10 s) at 1 451 s, the rest is the soak's tail |
| smoke | 2 outages, 300 s | the first two entries of the list (u = 0.6417, 0.3394) |

## 4. Witnesses (per leg; a leg failing one is VOID: reported, not scored, re-run once)

`pscore.py witness`, read from the leg's own files: `meta.txt` `bin_sha256` equals the arm's recorded sha; `hint` and `content_pps = 600`; `run_end` with both engines alive, no `abort`
event, a `pid_check` of each engine, exactly 12 (smoke 2) `outage_start`/`outage_end` pairs, all path 0; in BOTH logs: `protocol_hint` equals the leg's hint, the handshake reads version 14 at both
ends, `[GATES] ... RWM_DIAG=1`, `[DPRICE] lambda=` 124 and `[ORDER] hold_s=` 0 at Realtime, both `inf` at Auto (the named points, `reg-rt-tcp.md` arm M and the soak's Auto leg), no panic, and
at least one `[DIAG]` line carrying the leg-0 `swp=` gauge with an epoch; a ping reply and a content segment 0 exist. `bin_version` (`--version`) is recorded per leg, not gated.

## 5. Gauge, clause, reports (scorer: `pscore.py score`)

**Placing lines.** `[DIAG] t=<s>` is seconds on the diag clock; the `[INTAKE] t=<epoch>` line printed just before it gives a lower bound on its epoch, so
`T0 = max(INTAKE epoch - t)` over the log is the tightest epoch of t = 0 (error = the smallest lag, under the INTAKE line's 0.1 s). A `[GIVEUP]` line is placed by the last `[INTAKE]` before it (as `tailsweep-kit/tsscore.py`).

**Window of an outage** = from its start to its restore + 10 s (`score.py` `SINGLE_WINDOW_AFTER_S`, the soak's own).

**Gauge (on C, per sender, per outage).** Leg-0 `swp=<floor binds>/<calls>/m<mass>`: `calls` from the last `[DIAG]` line at or before the onset to the first line that reads `np_act < 2` and is followed by another
(two running: one line alone can be a saturated leg, `np_act < np`; the dead-path verdict, about +7 s) or, with none, the first at the restore. Bound, from T_rep alone (`REPORT_INTERVAL` = 2 s, the report tick is the one sweep after the fix; `swp_calls` counts only sweeps of a
non-empty log): `calls <= floor(span / 2 s) + 1`, `span` the difference of the two lines' `t`. **C over the bound in any sender-outage: FIX-NOT-EXECUTING**, a finding for the coordinator, not a VOID.
B's calls, rate and mass are printed beside it, with how many B sender-outages exceed C's bound (the gauge's discrimination); no threshold is registered for B (the sim's 4/s is a prediction, not a gate).

**Clause (one-sided, per hint, literal totals over the 12 outages, no tolerance).** Lost pings in the windows, C <= B; lost content packets in the windows, C <= B.
A lost ping is a seq missing from the reply sequence with its send time (fitted per ping process from `reply epoch - RTT - seq`) in the window; a lost content packet is a scheduled seq
(start + seq/pps) in the window with no first arrival. PASS = both hold at both hints, with the gauge OK. C > B on either is a regression finding.

**Predictions (registered before any row).** Realtime: C's lost pings about a quarter of B's (sim `path-stall.md` section 2: 42-47 against 146-174 of 1 000 probes); Auto: 0 on both. The gauge: C's calls
about 0.5/s on leg 0 until the death, B's about 4/s.

**Reported, no clause.** The 1 Hz gap per outage against the soak's 3 s (`MAX_SINGLE_GAP_S`): C predicted 2.0-3.0 s at Realtime, B up to 8-9 s. Time to the death verdict (predicted unchanged). `[GIVEUP]`
seqs per window. SAME lines per hint, B against C, two-sided by eye: content delivered share outside the windows, held-TCP goodput outside the windows, short-flow completion, p50 and p99.
No bound is registered on the SAME lines (one leg per arm cannot resolve one).

**Link to the soak (owed, path-stall.md section 4).** The 0.3.0 soak's own client `[DIAG]` logs were not copied; this session's B leg at Realtime is the reading of the same defect on the same rig.

## 6. Session S1

One VM session under on-VM `timeout 17400` (`chain.sh`): build (cap 3 600 s, typically 25 min), two smoke legs (Realtime B then C, 2 outages, unscored), the **smoke gate**
(`pscore.py smokecheck`: both WITNESSED, every leg-0 gauge readable, C inside the bound, the client armed at the second onset; else RIG-BROKEN, stop, nothing scored), then the four scored legs in the order
**Realtime B, Realtime C, Auto C, Auto B** (ABBA, so a drift of the VM reads against neither arm), then one re-run of each scored leg that came out VOID. TIME-STOP: a leg that cannot finish before 16 000 s from the
driver's start (1 700 s per scored leg) is not started. Cost: 2 x 385 s + 4 x 1 585 s + build = about 2.6 h; hard limits: 17 400 s chain, 18 000 s waiter.
Launch: `launcher.sh S1 session <absolute dir of the TCP seat session>` under setsid nohup, home `~/pstall`. It waits for that session's `chain.log` to hold `CHAIN-DONE` (or its directory gone, or the chain log older than 18 000 s) AND an idle VM
(no raptorpath, intake_rows, soak.sh, driver or chain script of any run, no rp-* netns, no lock); its command line names none of the scripts the other launcher waits on. The VM is left idle.
Scoring (host, after copying `~/pstall/S1/pack.tar.gz` back): `python -I release\pstall-kit\pscore.py score <untarred pack>\run` (with `--json F`).

## 7. The off-Bulk core (not armed; the coordinator's call)

Form `guard-offbulk.md`, identity variant (section 3.5), core stages A (c2-100 and c8-100, Auto, 600 MB), R (c2-100, Realtime, 100 MB), P (c2-100, Auto paced 70 %), M (c2-100, Auto carrier, `RWM_DELTA=0.05`),
12 + 12 per cell, seeds 42 and 7 (the form's n: the n at which rank-minp's A/A false-alarm rate was measured, section 3.3), two-sided, verdict `IDENTICAL` or `NOT-IDENTICAL`, A c8 held (veto). Block (parses with `plan_offbulk.py parse`; `budget`: 10 940 s typical, 16 200 s hard):

```
## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: fix-path-stall (D1: the diagnosis-gated expiry sweep removed); fixes: rec-defect-path-stall; ledger rows: none; default-off arm: no
- BASE: main 56d1d1d59f4b17eda4b9074f508bd8f4e2be7783; CAND: 264f85abfbb8d4e2cd7c278dcbc67f081d9140e5; engine tree: (at the rehearsal)
- Stages: core A, R, P, M
- Trade clauses: none
- Predictions: identity; SAME, not guaranteed IDENTICAL (reg-path-stall.md section 7)
- Sessions: 1 = A, R, P, M (replacements 4, hard 4.5)
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7414
```

D1 removes diagnosis-gated work, so the form's DIAG-cost rule (section 3.5) applies in the other direction: a CPU or delay difference between the arms would be a real change of behaviour under `RWM_DIAG=1`
(every guard row runs under it), read `NOT-IDENTICAL` and sent to the coordinator. Prediction: SAME, not guaranteed IDENTICAL (`path-stall.md` section 4: traces differ wherever an active leg holds a charge older than
max(4 x srtt, 250 ms) at a diag tick, e.g. ack stalls). Sessions: (a) the rehearsal (`LD_PLAN=offbulk-1 LD_REHEARSE=1`, seats pinned to the two commits, budget 3.5 h, tools tests included),
(b) `offbulk-1` with `LD_RUN_OBR` (about 3 h typical, `LD_HARD` launch + 4.5 h). Not run; the harness tree is `tools/l1` of the branch.

## 8. Host evidence (before the freeze)

- Dry run of the unmodified kit on stubbed legs (`dry/dryrun.sh`, stubs for sudo, pgrep, ip, pkill, python3, cargo, date): 39 of 39 checks passed on the full run (main, faults, timestop, build, chain; before the last edit to `pscore.py`'s death and armed rules), then 27 of 27 on a re-run of main and faults with the final kit. The main scenario runs build (stub cargo), two smoke legs, four scored legs, pack and the scorer: no VOID, `VERDICT-O realtime=OK/OK auto=OK/OK`, stub C/B lost pings 0.06 at Realtime, B's stub gauge over C's bound in 24 of 24 sender-outages. Faults, each stopping or voiding exactly as written: smoke B wrong sha, smoke B wire 13, smoke C calls over the bound, smoke C not armed at the second onset, smoke C without the gauge (all RIG-BROKEN, nothing scored); scored C worse than B (Realtime CLAUSE-FAIL, Auto OK); scored C without the gauge (VOID, replacement witnessed; VOID twice reads UNREAD); scored B without RWM_DIAG or with a panic (VOID); no `[INTAKE]` lines (the `[GATES]` stamp places the lines). Timestop: a leg that cannot finish before the hard stop is not started. Build: tar sha mismatch, rig soak.sh sha mismatch, cargo failure, B equal to C each BUILD-FAIL with CHAIN-DONE last. Launcher: waits for the predecessor's CHAIN-DONE and for a busy VM; starts when CHAIN-DONE, when the predecessor directory is gone, when its chain log is stale. Real-data check of the parsers: the 0.3.0 soak's Realtime leg (`release/soak030/realtime` `ping.log`, `events.tsv`) reads outage 1 as a 4.1 s gap with 3 lost pings, as its `score.txt` does; a live `[DIAG]` and `[INTAKE]` line of the running leak test's client log has the `np_act=`, `p0:`/`p1:` `swp=a/b/mM` and epoch `[INTAKE] t=` forms the scorer reads.
- `plan_offbulk.py parse` and `budget` on the section 7 block: parse ok, `{"typical": 10940, "worst": 10940, "hard_offset": 16200}`.
- Sim and trace identity of the fix: `path-stall.md` sections 2-3 (branch CI green, binid `expected-change`).

## 9. Kit

`release\pstall-kit\`: `soak.rig.sh` 87f176de2d77; `soak.patch` dc50d2688736; `pstall-soak.sh` 86a2b644d0ba; `sched.py` e6d55d109934; `pscore.py` 3b1ff036eeca; `build.sh` e48a5855804c; `driver.sh` 8be4566f68a9; `chain.sh` f5fb35edaf13; `launcher.sh` 335d5441d3c7; `waiter.sh` aef63046e501; `pack.sh` 7478e90cc9ce. Host-only (not in the list): `stage.sh`, `dry/`, `registration.tmpl`, `fill_reg.py`. kit sha256 (of `kit.list`): cc315541cecfbcdcfc49bf2479f6a8fcc31b482b1bca420880d73e8fc67451bd

## 10. Addendum 2027-01-01: witness fix before any scored row (no scored row existed)

Session S1 (kit sha cc315541...) stopped at its smoke gate: both smoke legs VOID with `server.log: wire versions [] (want 14 both)`, `RIG-BROKEN 2 of 2 smoke
legs VOID; nothing scored`. The failure is in the witness, not in the engine or the rig: the server's handshake line is
`handshake complete (server) local_version=14 peer_version=14 peer_path_id=0`, the client's `handshake complete local_version=14 peer_version=14 ...`, and
`pscore.py`'s `HANDSHAKE` regex matched only the client form, so the server log gave no match. Both sides did negotiate wire version 14 on both paths
(the real server.log holds 4 handshake lines, all 14/14).

Fix: `HANDSHAKE = handshake complete(?: \((?:server|client)\))? local_version=(\d+) peer_version=(\d+)`; the rule (every handshake line reads 14/14,
at least one line) is unchanged. The dry-run stub now writes the server's real line form, so the dry run would have caught it.

Every other parser of the kit was read against the real smoke logs (`pstall-s1\real\smoke\realtime.{B,C}`, copies of S1's rows), not only the witness: `np_act=`,
the per-leg `swp=` (leg 0 and leg 1), INTAKE and DIAG stamps, `[GIVEUP] seqs=`, `[DPRICE]`, `[ORDER]`, `[GATES]`, `protocol_hint`, ping.log replies,
content-0-sent/recv.txt, events.tsv. Results: `pscore.py witness` on both legs: WITNESSED, WITNESSED (were VOID); `pscore.py smokecheck` on the real run dir:
rc 0 (all eight sender-outage gauges read: B client/server calls 13/33 and 27/19 per outage over bounds of 4 in 7.5-7.8 s, C calls 3-4, armed 2 at
every onset); `score_leg` on both legs gives non-empty values from every parser: diag lines 1206-1222 per log, give-up lines 271-493 per log, 287/300
ping replies (14 and 1 lost), 165600 scheduled content packets (1221 and 548 lost), per-outage gap 8.2 s at B and 1.3-2.0 s at C, give-up seqs per
outage, short flows 28/28 and 30/30. B reads the stall (gap 8.2 s > 3 s, 2 outages), C does not; the smoke gate does not judge that, the scored legs do.
Host dry run of the fixed kit: 39 of 39 checks passed (main, faults, timestop, build, chain), with the stub server log now in the real "(server)" form.

Session S2 replaces S1 (same tars B = 56d1d1d5, C = 264f85ab, rig 264f85ab tools/soak, rebuilt and recorded by `build.sh`; S1's dir deleted after its
pack was copied to the host, sha verified). Kit sha256 (kit.list) of the fixed kit: **8725c1f3d183e27bc8769307693061a6302c7239bf35c72383670e136bd24475**. Kit file changed: `pscore.py` (and the host-only
`dry/stubleg.py`). No design choice, clause, bound, order or schedule of sections 1-9 changed.

First freeze (S1, superseded by the fix above): FROZEN-S1 2027-01-01T05:27:17Z: before any row. sha256 of this file above this line: 2823a0c25e8f4f93469edc9d2d0280e1faf130e95c71f6cdc77797f7fa2cc660; kit sha256 (kit.list): cc315541cecfbcdcfc49bf2479f6a8fcc31b482b1bca420880d73e8fc67451bd

FROZEN 2027-01-01T14:51:06Z: with addendum section 10, before any scored row. sha256 of this file above this line: fb922194cd4f5908ae80412d307e333b409a4150d202985483e4f7428a568435; kit sha256 (kit.list): 8725c1f3d183e27bc8769307693061a6302c7239bf35c72383670e136bd24475
