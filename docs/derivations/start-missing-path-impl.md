# Start with a missing leg: implementation brief

Roadmap `rel-start-with-missing-path`. Decision: ADR-0089 (Accepted 2026-12-15). Rule and derivation: paper §5.12,
"Session start" (`docs/fec-arq-model.md`). This brief is for one worker. The design is settled, so do not
reopen it. If a premise below turns out false in the code, stop and report the evidence.

This is an always-on fix branch: no switch, no new constant, no wire change (v12 stays).

Read first: `CLAUDE.md` (the no-mode-switch invariant, fix branches, binid), ADR-0089, ADR-0085 (with both
amendments), ADR-0088, and `docs/derivations/leg-rejoin-owner-loop.md` §3.

## 1. Root cause (verified by reading; confirm with the red tests)

- `run_impl`'s start loop (`net/mod.rs:828-850`) awaits each leg's connect or accept in order, and
  `r = leg => Ok(r?)` (`:838`) returns the first error out of `run_impl`.
- The client's first dial is `connect_admitted` → `connect()` (`transport/io_owner.rs:1975, 1989`). On a
  silent leg, `connecting.await?` fails at quinn's idle timeout (30 s) with `ConnectionError::TimedOut`, which
  prints "timed out" (quinn-proto 0.11.19 `connection/mod.rs:3927`). This is the VM's `Error: timed out`.
- The server's `accept(1)` (`io_owner.rs:2055`) waits forever for a leg that never comes.
- `scheduler.add_path` (`net/mod.rs:819`) creates every leg active, with `last_report = now`
  (`scheduler/path.rs:149-153`). An unjoined leg would take placement and count in `n_live` for H = 6 s.

## 2. Decisions (from ADR-0089; do not change)

1. Being live needs a join. A leg without a verified Handshake read is inactive at engine start.
2. A client leg that has not joined keeps attempting. A new attempt starts at the previous attempt's
   start + T_a or at its end, whichever is later. Each attempt is today's `connect_admitted`, unchanged,
   raced against a silence release: the attempt is dropped if nothing was heard by `start + T_a`. Once
   something has been heard, the release no longer applies.
3. One opener: the PSK slot is taken in `client_handshake`, after the QUIC handshake completes, and held until
   the attempt ends.
4. Start rule at both ends: `t_go = min(all joined, first join + REJOIN_T_A)`.
   - The server issues every accept at once.
   - The client dials in index order, each leg after the previous leg's first attempt resolved. At `t_go` it
     sends `Connect` to every leg not yet dialled.
5. Only a silent release keeps the start waiting. A first attempt that returns an error ends the start, as
   on main. That includes a refusal, a wrong key, a version or size refusal, and a failed proof. Errors of
   later attempts are logged, and the leg keeps dialling.
6. Zero joined: the client fails with "no leg joined within T_end (N s)" at `t_0 + T_end`
   (`transport.idle_timeout()`). The server waits without limit.
7. The symbol size is admitted at every join against the session's size.

## 3. Changes, by file

### `transport/session.rs`
- **Opener slot.** Add `async fn opener(&self) -> Key`, with `Key = Token(Token) | Psk(OpenerGuard)`.
  - It returns the token if there is one.
  - Otherwise it takes the slot if it is free.
  - Otherwise it waits on a `Notify` that `adopt` and the guard's `Drop` both fire.
  - Use the enable-before-check pattern of `superseded()`. Hand-rolled wakers are banned
    (`q2_one_task_per_loop_no_multiplexer`).
- **Joins.** `stamp()` already records stamps per path.
  - Add `is_joined(path)`.
  - Add `async fn first_join(&self) -> u32` (a `Notify` fired by `stamp`, enable-before-check), returning the
    first joined leg.
- **Size admission.** Replace `set_size` with `admit_size(size) -> Result<u16, u16>`.
  - It is a `compare_exchange(0, size)` that accepts a size equal to the established one.
  - `Err(established)` on a mismatch.
  - Server: undo it the way `forget` undoes the token, if this attempt set the size and the reply never left.

### `transport/io_owner.rs`
- **`owner_body` phase 2, `IoCmd::Connect`.** Replace the single `connect_admitted` call with
  `dial_first(&ep, &a, peer, reply)`, inside the same `watched`. `StartReaders`, `Send` and the end commands
  then behave as today. It is a loop of attempts:
  - Each attempt is `connect_admitted` raced in a `biased` select against `sleep_until(start + REJOIN_T_A)`.
    The sleep arm is disarmed once a packet is heard.
  - Heard means QUIC established, or a SUPERSEDED close read. Pass a `Heard` into `connect`, as
    `client_rejoin` does.
  - The first attempt answers the engine once:
    - `Ok(Some(size))` on a join;
    - `Ok(None)` on a silence release;
    - `Err(e)` on any other end, exactly as main would.
  - Later attempts answer nobody. A join breaks out to `serve()` as today. A later failure logs at debug
    (warn once per power of two, like `refuse`) and dials again on the clock.
  - Use `Dialler::release_at` and `REJOIN_T_A`, not a new clock.
  - Count attempts per leg in `ctr`. The `[START]` join line reports them.
  - A released attempt is dropped, so quinn closes it implicitly. One that reached 1-RTT and then failed is
    closed ABANDONED (reuse `ConnGuard`).
- **`client_handshake`.** Take the key from `session.opener().await` (the only place it is taken), not from
  `session.token()`. Hold the guard until `adopt`, or until the attempt ends, by returning the guard with the
  result so the caller drops it. `client_rejoin` already holds a token, so `opener` returns `Token` at once.
- **`first_generation`.** Admit the size, then stamp, then call `a.session.revive(a.path)`.
  - `revive` is a no-op before the engine installs its hooks, so all-up rows are unchanged. For a late leg it
    wakes the sender (`tx_inputs.rs:187`, a wake only).
  - Client mismatch: the attempt fails (ABANDONED).
  - Server mismatch: check inside `accept()`'s `reply_to` closure, as `server_rejoin` does, and refuse with
    `Refusal::SizeMismatch` (closed REFUSED, counted) before the reply is written.
- **The first generation is a swap for the leg's level.** Phase 2 drops `IoCmd::Liveness` today.
  - Record the last engine level it receives, carry it into `serve()`, and start `LegLevel` from it with
    `swap()` applied. `revive_pending` is then set if the engine had the leg dead.
  - This closes a race: the report task reads the unjoined leg inactive just before the join and sends `dead`
    for generation 0, and the new connection's dialler would then start a rejoin at once.
  - All-up rows get no `Liveness` in phase 2, so their level is the default, as today.
- **`[START]` join line.** On every first generation, at both ends, on all rows (a two-sided witness):
  `[START] join leg=<i> attempts=<k> t_ms=<virt ms under sim, else ms since the engine's t_0>`.

### `transport/quic.rs`
- `connect` returns `anyhow::Result<Option<u16>>`. `add_path` maps `None` to `remove_path` plus an error, so
  the runtime semantics are unchanged.
- Add `dial(path, peer)`: sends `Connect` and ignores the reply. It is used at `t_go` for the legs not yet
  dialled.
- Add `is_joined`, `first_join` and `session_size`, delegating to the session.
- `session_end` is unchanged. An unjoined leg has no `conn_lost`, so it keeps `all` false.

### `net/mod.rs` `run_impl` (start loop, `:821-857`)
- **One wait at both ends, all arms `biased`:**
  - Before the first join: wait for `first_join()`, the client's `sleep_until(t_0 + T_end)` (bail "no leg
    joined within T_end"), the server's `superseded()`, and `shutdown.fired()`.
  - After the first join at `j1`: wait until every leg has joined, or `sleep_until(j1 + REJOIN_T_A)`.
- **Client.** The ordered round is a future that runs alongside that wait:
  - For each `i` in order: `connect(i)`. On `Some` the leg is joined. On `None` move to the next leg. `Err` is
    fatal (decision 5).
  - At `t_go`, drop the round and `dial` every leg it has not reached.
- **Server.** Issue `accept(i)` for every leg at once and keep the futures. An `Err` from any of them is
  fatal, as on main. At `t_go`, drop the unresolved ones. Their owners keep accepting, and a dropped reply is
  harmless.
- **Peer size:** `peer_symbol_size = transport.session_size()`. Admission already made every join agree.
- **Marking.** After `stats.add_path` (`:885`), and before `scheduler.publish_tx_view` and the engine hooks,
  mark every leg with `!transport.is_joined(i)` inactive in the scheduler and in `stats.path(i).active`.
  - Add `Scheduler::deactivate(id)` and use it in `check_dead_paths` as well, so a death and an unjoined start
    are one operation.
  - This keys on the join fact, never on a dial or on N.
- **`[START]` line.** At engine start, at both ends: `[START] t_ms=<t_go − t_0> joined=<ids> unjoined=<ids>`.
- **Every `select!` you add is `biased;`.** An unbiased one draws from tokio's seeded RNG and moves every sim
  trace.

### `scheduler/mod.rs`
- `deactivate(id)`: `active = false`, as `check_dead_paths` does now. Revival stays `touch_path_at`.

## 4. Red tests (write first; each must fail on main, and your report shows the failure)

Owner decision (2026-12-15): the start bound is the derived T_a + T_hs (about 2 s with leg 1 down, about 4 s with
leg 0 down); no row asserts "2 s". Each row first asserts its execution witness: leg i is unjoined at start (`[START] unjoined=i`) and made at
least 9 attempts in the 20 s outage (20 s / T_a = 10). The bound below is the paper's,
`t_go − t_0 ≤ (k + 1)·T_a + T_hs`, with `T_hs ≤ 4·RTT + 250 ms` of slack for the sim's jitter and scheduling.
Under the sim, read `t_go` from the `[START]` line's `t_ms`.

1. **Sim** (`tests/sim_rejoin.rs`, new `start_*` rows on its `Cell`, N = 2):
   - (a) `SIM_BLACKOUT1=both;0;20`, Bulk ρ = 1. (b) The same at Auto with its preset ρ: off-Bulk, so repair is
     sent.
     - Both ends' `[START] t_ms ≤ T_a + T_hs`, with `joined=0`.
     - Leg-0 symbols at the server by the first `[LIVE]` tick after `[START]`.
     - Leg 1 has `active=0` on every `[LIVE]` tick before 20 s at both ends. `n_live` is never 2 before the
       join. This is the store-cap guard.
     - `[START] join leg=1` comes at `20 000 ≤ t ≤ 20 000 + T_a + T_hs` ms.
     - Symbols on leg 1 after the join at both ends. On (b) these include repair.
     - Leg 1 `deaths`, `swaps` and rejoin `attempts` stay 0 after the join. No supersede. The transfer
       completes.
   - (c) `SIM_BLACKOUT0=both;0;20`:
     - Both ends' `[START] t_ms ≤ 2·T_a + T_hs`, `joined=1`. Assert both: the server's start is not the
       client's.
     - Leg 1 opened the session, so the opener was not stuck on the silent leg 0.
     - Leg 0 joins after 20 s on a token proof. `refused` counts only leg-0 attempts that reached the server.
       No supersede.
   - (d) Leg 1 never up (blackout over the whole run): the transfer completes on leg 0, leg 1 is still
     attempting at the end, and T_end never fires early.
   - (e) Both legs down, `SIM_IDLE_S=10`: the client ends with "no leg joined within T_end" between 10 s and
     10 s + T_a.
2. **Loopback, transport level** (`transport/quic.rs` tests; pattern `two_path_pair`; for "down, then up" use a
   UDP proxy as in `tests/mtu_blackhole_wedge.rs::spawn_proxy`):
   - `connect(1)` through a dropping proxy returns `Ok(None)` within `T_a + 500 ms`.
   - After the proxy opens, the server's `accept(1)` resolves within `T_a + 500 ms`, and the leg carries a
     datagram both ways.
   - **Opener:** two token-less legs dialled at once (bypassing the ordered round) both join, and the
     server's `superseded()` never resolves.
3. **Loopback, engine** (new `tests/start_missing_leg_loopback.rs`; in-process engines as in
   `mtu_blackhole_wedge.rs::run_transfer`): leg 1's client peer goes through the proxy, which drops everything
   until t = 20 s. The assertions are those of sim row 1a, with 500 ms of wall-clock slack on each bound.
4. **Binary** (new `tests/start_missing_leg_binary.rs`; pattern `server_reaccept_binary.rs` with
   `spawn_perf_server`/`spawn_perf_client`; leg 1's client peer is a UDP relay thread):
   - Bulk with leg 1 blocked until 20 s:
     - the client exits 0;
     - its log has `[START] unjoined=1`, then `[START] join leg=1`;
     - leg 1 carries traffic after the join.
   - Never-up variant: the client exits 0 on leg 0 alone.

Unit tests:
- opener: a second token-less caller waits; dropping the guard wakes it, and so does `adopt`;
- `admit_size`;
- the silence release on `Dialler::release_at` (pure).

**The old fast errors must stay fast** (decision 5). Find the tests that expect them and confirm each is
unchanged:
- `grep -rn "stranger\|BadProof\|does not prove\|symbol size\|PROTOCOL_VERSION" raptorpath/tests
  raptorpath/src/transport`;
- `f2_peer_symbol_size.rs`;
- `quic.rs`'s stranger tests;
- any wrong-key or `--insecure`-against-key binary test.

## 5. Identity (all-up rows must not move)

When every leg is up at start, the client still dials in order and each leg joins on its first attempt
within T_a of the first. The engine therefore starts after the last join, as on main. This is argued from the
code, not measured; measuring it is your job.

Must be byte-identical between main and the candidate:
- `sim_preset_identity` (`PRESET_SIM=1`, `PRESET_OUT` on both, then `diff -r`);
- the `sim_cross_os` decision traces;
- `sim_gate_identity`, `sim_hint_identity`, `sim_rt_identity`, `sim_determinism`;
- every existing `sim_rejoin` row.

Never run `GOLDEN_CAPTURE=1`. A golden that moves is a finding: stop and report it.

**Allowed exception (report every instance, do not hide it):** a row where, on main, some leg's first attempt
heard nothing for T_a, or a later leg joined more than T_a after the first. Give the handshake times as the
witness. Any other difference is a defect in your change.

The release binary changes on purpose. The commit that changes engine code carries
`binid: expected-change start with a missing leg (ADR-0089)`.

## 6. Risks to watch (check each; report what you saw)

- **N before the leg exists.** These read live legs:
  - the store ceiling `N·pool` (`net/store_cap.rs`, `n_live` from `channel_paths`);
  - `cc_rate_ceiling = gen_rate·n_live` (`net/mod.rs:2955`);
  - `[SUMCAP]` and `sf=`.

  The marking must happen before the sender's first tick. An unjoined leg left active for H, then dying, is the
  store-cap step at a death again (2·pool → 1·pool at 6 s; the rejoin guard's fs_over finding). Row 1a's
  "`n_live` never 2 before the join" is the guard.
- **`mp_n_paths > 1`** (`net/sender_phases.rs:757, 885`) flips the recovery law at the join, as at a revival.
  This is recorded debt: do not add a site and do not touch it. `hint_deny_list` and `rho_deny_list` must pass
  unchanged.
- **Silence and T_end.** An unjoined leg keeps its seeded `last_report`, which is older than any arrival, so
  `Scheduler::silence()` (a min) is the joined legs'. Row 1d confirms that T_end is not hastened.
- **Report-task race at the join.** The swap rule above covers it. Row 1a asserts no rejoin attempt or swap on
  leg 1 after the join.
- **Self-supersede and a stuck opener.** The opener covers the first, and taking it after QUIC covers the
  second. Rows 1c, 1e and transport test 2 check both.
- **Client data into a server that has not started** (row 1c: the server starts up to T_a after the client).
  quinn buffers the datagrams up to its receive window and drops the rest. Report leg 1's loss at the server
  in that window, as read from the rows. It is recovered at ρ = 1 and lost below.
- **The server's serial first-phase accept** (5 s per stalled candidate) against the client's T_a release.
  This is a known limit, kept (ADR-0089). Do not fix it here. Report it if a row shows it.
- **Timing tests** (`serve_sessions.rs`, `server_reaccept_binary.rs`, the latter already load-flaky under
  `rec-defect-reaccept-test-flaky`). The supersede redial is unchanged, so they should not move. If they do,
  say why.

## 7. Done when

- The red tests of §4 fail on main and pass on the branch.
- `cargo check --all-targets` and clippy, as CI runs it, are clean.
- `cargo test -p raptorpath` is green, including `io_owner_topology`, `hint_deny_list`, `rho_deny_list`,
  `serve_sessions`, `server_reaccept_binary`, `dead_peer_fail_fast`, `shutdown_test`, `f2_peer_symbol_size`,
  and the `quic.rs` and `io_owner.rs` unit tests.
- The §5 identity suites are byte-identical, with any exceptions listed. The sim rows run under
  `--features sim,test-seams` with `RUSTFLAGS="--cfg tokio_unstable"`.
- No VM work. VM step 4b (kernel TUN, a leg down at start, then up) is the coordinator's.

## 8. Scope limits and report

- Do not change: rejoin's candidate set, T_a, H, T_end, the Handshake layout, ADR-0088's supersede redial, the
  client's dial order, or anything on the visualizer side.
- Commit on branch `start-missing-leg`, cut from this branch. Push only if your coordinator's brief allows.
- Report:
  - red-to-green evidence per test;
  - identity results and their exceptions;
  - what you saw for each risk in §6;
  - every departure from this brief, and why.

## 9. As built (branch `rel-start-missing`, 2026-12-15)

Readouts, all at both ends and on every row (a two-sided witness; all-up rows print them too and move nothing else):
- `[START] side=<c|s> t_ms=<t_go − t_0> joined=<ids|-> unjoined=<ids|->` at engine start;
- `[START] join side=<c|s> leg=<i> attempts=<k> t_ms=<virtual ms under the sim, else ms since the session began>` at each first generation (`attempts` is the dialling end's first-phase attempts, 0 at the server);
- `[START] side=c t_ms=<…> end=no_leg_joined` when the client gives up at T_end. The perf client may report an engine that ends as a closed delivery channel, so the outcome text is not the witness for row (e);
- `[RJ]` leg token `sa:<n>`: the first-phase redials (attempts after the first), printed only when `n > 0`, so all-up rows are unchanged.

Departures from the brief, each found in the code or the first runs:
1. **Rows with a 20 s outage fail on main by starting late, not by an error.** quinn's Initial retransmits keep backing off, so with leg 1 down for 20 s main's client connects at about 31 s and runs (`[LIVE]` first tick at 31 345 ms); it ends with "timed out" only when the outage outlasts the idle timeout. Row `assert_started_without` therefore reads the engine's first tick against the start bound first.
2. **`connect_admitted` and `connect` take the `Heard` stamp** (QUIC established), and an attempt that fails after it closes ABANDONED unless the server closed it SUPERSEDED. `dial_first` keeps the first attempt's error for the engine only while the engine still waits on it (reply channel open); a leg dialled by `dial()` at `t_go`, or one whose round was dropped, keeps dialling.
3. **Server size admission** sits in `accept`'s reply closure before the reply is written (`Refusal::SizeMismatch`), undone with the token if the reply never leaves. `session.admit_size` returns `Result<u16, u16>` as specified; `unadmit_size` is the undo.
4. **`first_join`/`all_joined(n)`** both exist on `Session`: the start wait needs a wake for every join, not only the first.
5. **Tests that moved, and why.** `a_stalled_initial_is_dropped_at_the_deadline…` counted exactly one refusal; the real client's attempts released before the server's serial accept reached them are stale Initials the server then takes one by one, so the count is now bounded by one per attempt (the known limit of the serial first-phase accept, kept). `a_failed_add_path_leaves_no_zombie_leg` rebinds the address after about 3 s, not 1 s: the owner has started its next attempt when the removal reaches it, and the socket is freed when that closed attempt has drained. `f2_peer_symbol_size` reads `Some(512)`.
6. **The in-process loopback row reads `[START]` through `test_seams::start_lines`** (the readouts go to stderr), so it needs `--features test-seams` and runs in CI's `sim` job. It asserts the start bounds, the two joins and their window, the attempts and the datagrams the relay carried after the join; it cannot read `[LIVE]`, so the n_live and `active` guard is in the sim rows.
7. **The join race is closed by the session, not by a message.** `Session::begin_engine` takes the joined set under the stamps lock at `t_go`; a leg whose first Handshake read comes after it is late (`is_late`), and `serve` starts it from `(dead, gen 0)` whether or not any level reached phase 2. A message from the engine at `t_go` (`leg_liveness(i, true, 0)`) would race a leg that joins between the snapshot and the send, and would kill it. The report task counts late legs as told dead, so it sends the engine's `false` once after the revive, whenever the leg joined (otherwise a leg that joined inside the first report tick would stay held dead). Row `start_leg_joining_inside_the_first_report_tick_does_not_rejoin`.
8. **Measured (sim, seed 301, c8 legs, N = 2, 20 s outage).** Engine start at the client / server, from `[START] t_ms`: leg 1 down 2 022 / 2 036 ms (bound T_a + T_hs = 2 500 ms); leg 0 down 4 081 / 4 082 ms (bound 2·T_a + T_hs = 4 500 ms); on main the client engine's first tick comes at 31 344 ms. The late leg joins 104-326 ms after the outage ends, after 11 attempts at the client. At Bulk and 6 Mbit/s the late leg 1 carries about 0.6 datagram/s, as leg 1 does in an all-up N = 2 Bulk row on main (`t5`, 0.7/s outside its blackout): placement keeps the load on the cheap leg, so the row asserts that leg 1 is live and carries data, and row (c) asserts the cheap late leg 0 takes thousands.
9. **`server_reaccept_binary` is load-flaky on main, at a comparable rate.** `a_supersede_during_the_accept_phase_is_served` under 8 CPU burners: main 2 failures in 60 runs, this branch 4 in 60, the same signature (client B's engine ends on `stream finished early`, the server's stream FIN read before its SUPERSEDED close, so `closed_superseded()` is not yet true; masked by the perf client as "engine delivery channel closed"). The race is in `connect`'s error path on both. Not changed here (`rec-defect-reaccept-test-flaky`).
10. **Late refusals and the T_end bail (review, 2026-12-15).** While no leg has joined, any first-phase attempt that failed ends the start with its error (`Session::note_attempt_error`, the `start_failure` arm of the start wait), not only attempt 1; the T_end bail names the last attempt's error. `a_late_refusal_fails_fast_with_its_real_error`: the client starts first, the keyed server comes up after the first release and refuses the next attempt; the client ends 4 s in with `closed by peer: refused (code 4)`.
11. **Release only true silence.** The release is `Dialler::release_at(start, heard)`: `heard` is the last datagram the attempt's socket received (`start_listen`/`start_rx_ns`, read in `HsTxSocket::poll_recv` only while a first-phase attempt is in flight) and a completed QUIC handshake disarms it. Two consecutive lost flights with nothing heard for T_a are still released (that is the rule); one lost flight is recovered by quinn on the first attempt, as on main (row `start_all_up_with_a_lost_server_flight…`, log identical to main apart from `[START]`).
12. **Runtime `add_path` makes one attempt** (`IoCmd::Connect { once }`), so a release leaves the leg idle with no second attempt behind the removal. The failed path's address still binds again only after about 3 s (`a_failed_add_path_leaves_no_zombie_leg` waits 8 s): the released attempt is a dropped connection that quinn closes implicitly and drains (3 PTO at the cold 333 ms initial RTT); on main the attempt had died of the idle timeout and drained by then.
13. **Known limit, same on main: a lost PSK reply.** The server stamps leg 0 and holds the token, the client never adopts it; its attempt ends at the idle timeout and the next proof under the key supersedes the server's own session, which restarts for it (`a_lost_psk_reply_ends_in_a_supersede_not_a_wedge`).
