# Start with a missing leg: implementation brief

Roadmap `rel-start-with-missing-path`. Decision: ADR-0089 (Proposed). Rule and derivation: paper §5.12,
"Session start" (`docs/fec-arq-model.md`). This brief is for one worker. The design is settled, so do not
reopen it. If a premise below turns out false in the code, stop and report the evidence.

Read first: `CLAUDE.md` (no-mode-switch invariant, fix branches, binid), ADR-0089, ADR-0085 (with both
amendments), ADR-0088, `docs/derivations/leg-rejoin-owner-loop.md` §3.

## 1. Root cause (verified by reading; confirm with the red tests)

- `run_impl`'s start loop (`net/mod.rs:828-850`) awaits each leg's connect or accept in order, and
  `r = leg => Ok(r?)` (`:838`) returns the first error out of `run_impl`.
- The client's first dial is one `connect()` (`transport/io_owner.rs:1989`). On a silent leg,
  `connecting.await?` fails at quinn's idle timeout (30 s) with `ConnectionError::TimedOut`, which prints
  "timed out" (quinn-proto 0.11.19 `connection/mod.rs:3927`). That is the VM's `Error: timed out`.
- The server's `accept(1)` (`io_owner.rs:2055`) waits forever for a leg that never comes.
- `scheduler.add_path` (`net/mod.rs:819`) creates every leg active with `last_report = now`
  (`scheduler/path.rs:149-153`). An unjoined leg would take placement and count in `n_live` for H = 6 s.

## 2. Decisions (from ADR-0089; do not change)

1. Live needs a join: a leg without a verified Handshake read is inactive at engine start.
2. A client leg that has not joined keeps attempting. A new attempt starts when the previous attempt started
   + T_a or when it ended, whichever is later. An attempt is released at `Dialler::release_at(start, heard)`.
   There is no end of its own.
3. One opener: at most one PSK proof in flight per client.
4. Start rule. Client: ordered round, each leg dialled after the previous leg's first attempt resolved; the
   engine goes when every first attempt has resolved and at least one leg has joined. Server: every accept
   issued at once; the engine goes at `min(all joined, first join + T_a)`.
5. Zero joined: the client fails with "no leg joined within T_end (N s)" at `t_0 + T_end`, where T_end is
   `transport.idle_timeout()`. The server waits without limit.
6. The symbol size is admitted at every join against the session's size.
7. The SUPERSEDED redial moves onto the dial clock of item 2. Delete `connect_admitted`,
   `SUPERSEDED_REDIAL` and `SUPERSEDED_BUDGET`.

There is no wire change: v12 stays, and the Handshake layout and meaning are unchanged. Through
`server_reply`'s token branch, the server already takes a token proof on a leg's first connection.

## 3. Changes, by file

### `transport/session.rs`
- **Opener slot.** Add `async fn opener(&self) -> Key`, where `Key` is either `Token(Token)` or
  `Psk(OpenerGuard)`. It returns the token if there is one. Otherwise it takes the slot if the slot is free,
  and otherwise waits on a `Notify` that `adopt` and the guard's `Drop` both fire. Use the enable-before-check
  pattern of `superseded()`. Hand-rolled wakers are banned (`q2_one_task_per_loop_no_multiplexer`).
- **Joins.** `stamp()` already records per-path stamps. Add `is_joined(path)` (stamped) and
  `async fn first_join(&self)` (a `Notify`, fired by `stamp`, enable-before-check).
- **Size admission.** Add `admit_size(size) -> Result<u16, u16>`, a `compare_exchange(0, size)` that returns
  `Ok(size)` when the size is set or equal, and `Err(established)` otherwise. `set_size` goes. Server: undo it
  as `forget` undoes the token, if the reply never leaves and the size was set by this attempt.

### `transport/io_owner.rs`
- **`owner_body` phase 2, `IoCmd::Connect`.** Replace `connect_admitted` with `dial_first(&ep, &a, peer,
  reply)` inside the same `watched` (unchanged, so `StartReaders`, `Send` and the end commands behave as
  today). It is a loop of attempts:
  - Each attempt is today's `connect()`, raced in a `biased` select against `sleep_until(release_at)`.
  - `heard` is touched where `client_rejoin` touches it: QUIC established and Handshake read.
  - The first attempt's outcome answers the engine once: `Ok(Some(size))` on a join, `Ok(None)` on a
    release or a failure.
  - Later outcomes answer nobody. A join breaks out to `serve()` as today.
  - An attempt whose QUIC connection was established but which was released or failed is closed ABANDONED.
    Reuse `ConnGuard`.
  - Keep the "the server is replacing its previous session; dialling again" info line for a
    `SupersededByUs` outcome.
  - Count attempts per leg (`ctr`). They are needed by the `[START]` line.
  - Use `Dialler`/`release_at`, not a new clock.
- **`connect()` / `client_handshake`.** Take the key from `session.opener()`, not from `session.token()`.
  Hold the guard until `adopt` or the end of the attempt. The proof is computed after the slot is taken.
- **`first_generation`.** Admit the size, then stamp, then call `a.session.revive(a.path)`. `revive` is a no-op
  before the engine installs its hooks, so all-up rows are unchanged. A late leg wakes the sender
  (`tx_inputs.rs:187`, wake only).
  - Client size mismatch: the attempt fails (closed ABANDONED) and the loop goes on.
  - Server size mismatch: check inside the `reply_to` closure of `accept()`, as `server_rejoin` does, and
    refuse with `Refusal::SizeMismatch` (closed REFUSED, counted) before the reply is written.
- **First generation is a swap for the leg's level.** Phase 2 currently drops `IoCmd::Liveness`. Record the
  last engine level it receives. Pass it into `serve()` and start `LegLevel` from it with `swap()` applied,
  which sets `revive_pending` if the engine had the leg dead. This closes the race in which the report task
  read the unjoined leg inactive just before the join, then sent `dead` for generation 0, and the new
  connection's dialler started a rejoin at once. All-up rows receive no `Liveness` in phase 2, so the level
  is the default, as today.
- **`[START]` join line.** On every first generation, both ends, all rows (a two-sided witness):
  `[START] join leg=<i> attempts=<k> t_ms=<engine-relative or virt ms>`.

### `transport/quic.rs`
- `connect` returns `anyhow::Result<Option<u16>>` (`None`: the first attempt was released and the owner
  keeps dialling). `add_path` maps `None` to `remove_path` plus an error. The runtime semantics are unchanged.
- Add `is_joined(path)`, `first_join()` and `session_size()`, all delegating to the session.
- `session_end` stays as it is. An unjoined leg has no `conn_lost`, so it keeps `all` false, and only T_end
  or SESSION_END end the client. That is correct.

### `net/mod.rs` `run_impl` (the start loop, `:821-857`)
- **Client.** Loop over `i` in order: `select! { biased; r = transport.connect(i, peer) => …, _ =
  shutdown.fired() => … }`.
  - `Some(size)` records leg i as joined.
  - `None` moves on to the next leg.
  - `Err` stays fatal (the owner is gone).
  - After the loop, if nothing has joined, wait in a `biased` select for `transport.first_join()`,
    `sleep_until(t_0 + T_end)` (then bail "no leg joined within T_end (N s)") and `shutdown.fired()`.
- **Server.** Issue `accept(i)` for every leg at once (keep the futures). Wait in a `biased` select for:
  the first resolved accept, `superseded()` and `shutdown`. Then wait for: all accepts resolved,
  `sleep_until(first + REJOIN_T_A)`, `superseded()` and `shutdown`. Drop the unresolved accept futures. Their
  owners keep accepting, and a dropped reply is harmless (`owner_body` ignores `reply.send` errors).
- **Peer size.** `peer_symbol_size = transport.session_size()`. Admission already made every join agree.
  Keep the range check in the owner.
- **Marking.** After `stats.add_path` (`:885`) and before `scheduler.publish_tx_view` and the engine hooks,
  mark every configured leg with `!transport.is_joined(i)` inactive in the scheduler and in
  `stats.path(i).active`. Add `Scheduler::deactivate(id)` and use it in `check_dead_paths` too, so a death and
  an unjoined start are one operation. This keys on the join fact, not on a dial or on N.
- **`[START]` line.** One line at engine start, both ends:
  `[START] t_ms=<since t_0> joined=<ids> unjoined=<ids>`.
- Every `select!` you add is `biased;`. An unbiased `select!` draws from tokio's seeded RNG and moves every
  sim trace.

### `scheduler/mod.rs`
- `deactivate(id)`: `active = false`, as `check_dead_paths` does now. Nothing else changes. Revival stays
  `touch_path_at`.

## 4. Red tests (write them first; each must fail on main, show the failure in your report)

Each row asserts its execution witness first: leg 1 was unjoined at start (`[START] unjoined=1`), and it
made at least 9 attempts before 20 s (20 s / T_a = 10).

1. **Sim** (`tests/sim_rejoin.rs`, new `start_*` rows on its `Cell`, `SIM_BLACKOUT1=both;0;20`, N = 2):
   - (a) Bulk ρ = 1 and (b) Auto at the preset ρ (off-Bulk, so repair is sent).
   - Assert the client's `[START] t_ms ≤ T_a + 1000` with `joined=0`.
   - Assert symbols on leg 0 at both ends at the first `[LIVE]` tick after `[START]`, and in any case within
     2 s of `[START]`.
   - Assert leg 1 `active=0` on every `[LIVE]` tick before 20 s at both ends, and `n_live` never 2 before the
     join.
   - Assert the `[START] join leg=1` line at `20 000 ≤ t ≤ 20 000 + T_a + 1000` ms.
   - Assert symbols on leg 1 after the join, at both ends. On (b) that includes repair on leg 1.
   - Assert `deaths` stays 0 on leg 1, no supersede, and the transfer completes.
   - (c) Leg 0 down instead (`SIM_BLACKOUT0=both;0;20`): start at most `T_a + 1000` ms, leg 0 joins after
     20 s.
   - (d) Leg 1 never up (blackout over the whole run): completes on leg 0, leg 1 still attempting at the end.
   - (e) Both down, `SIM_IDLE_S=10`: the client ends with "no leg joined within T_end" at 10 s + one T_a.
2. **Loopback, transport level** (`transport/quic.rs` tests, pattern `two_path_pair`; for a leg that is down
   then up, use a UDP proxy like `tests/mtu_blackhole_wedge.rs::spawn_proxy`):
   - `connect(1)` through a dropping proxy returns `Ok(None)` within `T_a + 1 s`.
   - The server's `accept(1)` resolves within `T_a + 1 s` after the proxy opens, and the leg carries a
     datagram both ways.
   - **Opener:** two token-less legs dialled at once (bypass the ordered round) both join, and the server's
     `superseded()` never resolves.
3. **Loopback, engine** (new `tests/start_missing_leg_loopback.rs`, in-process engines as in
   `mtu_blackhole_wedge.rs::run_transfer`):
   - Leg 1's client peer goes through the proxy, which drops everything until t = 20 s.
   - Make the same assertions as sim row 1a. Wall-clock bounds get 1 s of slack each.
4. **Binary** (new `tests/start_missing_leg_binary.rs`, pattern `server_reaccept_binary.rs` with
   `spawn_perf_server` / `spawn_perf_client`; leg 1's client peer is a UDP relay thread):
   - A Bulk transfer with leg 1 blocked until 20 s: the client exits 0, its log has
     `[START] unjoined=1` and then `[START] join leg=1`, and leg 1 carries traffic after it.
   - A never-up variant: exit 0 on leg 0 alone.

Unit tests: opener (a second token-less caller waits; guard drop and adopt wake it), `admit_size`, and the
client's attempt clock on `Dialler` (pure).

## 5. Identity (all-up rows must not move)

- When every leg is up at start, the client still dials in order and each leg joins on its first attempt.
  The engine starts after the last join, as on main.
- So these must be byte-identical between main and the candidate:
  - `sim_preset_identity` (`PRESET_SIM=1`, `PRESET_OUT` on both, `diff -r`);
  - `sim_cross_os` decision traces;
  - `sim_gate_identity`, `sim_hint_identity`, `sim_rt_identity`, `sim_determinism`;
  - every pre-existing `sim_rejoin` row.
- Never run `GOLDEN_CAPTURE=1`. A moved golden is a finding: stop and report it.
- **Allowed exception (report every instance, do not hide it):** a row in which some leg's first handshake
  took longer than T_a on main. Give its `hs` time as the witness. That leg is now released and redialled.
  Any other difference is a defect in your change.
- The release binary changes on purpose. The commit that changes engine code carries
  `binid: expected-change start with a missing leg (ADR-0089)`.

## 6. Risks to watch (check each; report what you saw)

- **N before the leg exists.** The store ceiling `N·pool` (`net/store_cap.rs`, `n_live` from
  `channel_paths`), `cc_rate_ceiling = gen_rate·n_live` (`net/mod.rs:2955`), `[SUMCAP]` and `sf=` all read
  live legs.
  - The marking must happen before the sender's first tick. An unjoined leg left active for H and then
    dying is the store-cap step at a death again (2·pool → 1·pool at 6 s; see the rejoin guard's fs_over
    finding).
  - Sim row 1a's "`n_live` never 2 before the join" is the guard for this.
- **`mp_n_paths > 1`** (`net/sender_phases.rs:757, 885`) flips the recovery law at the join, as at a revival.
  This is recorded debt. Do not add a site and do not touch it, and run `hint_deny_list` and `rho_deny_list`
  unchanged.
- **Silence and T_end.** An unjoined leg keeps its seed `last_report`, which is older than any arrival, so
  `Scheduler::silence()` (a min) is the joined legs'. Confirm with row 1d that T_end is not hastened.
- **Report-task race at the join.** This is covered by the swap rule above. Assert in row 1a that leg 1's
  `swaps` and `attempts` after the join are 0.
- **Self-supersede.** The opener covers it. Assert `refused` and supersedes in rows 1c and 1e.
- **The server's serial first-phase accept** (5 s per stalled candidate) against the client's T_a release.
  This is a known limit, kept (ADR-0089). Do not fix it here. If a row shows it, report it.
- **Timing tests that relied on the 1 s / 30 s supersede redial:** `serve_sessions.rs`,
  `server_reaccept_binary.rs` (already load-flaky, `rec-defect-reaccept-test-flaky`). Adjust their waits to
  the T_a clock only where the old value is written in, and say so.

## 7. Done when

- The red tests in §4 fail on main and pass on the branch.
- `cargo check --all-targets` and clippy as CI runs it are clean.
- `cargo test -p raptorpath` is green, including `io_owner_topology`, `hint_deny_list`, `rho_deny_list`,
  `serve_sessions`, `server_reaccept_binary`, `dead_peer_fail_fast`, `shutdown_test`, and the `quic.rs` and
  `io_owner.rs` unit tests.
- The §5 identity suites are byte-identical (exceptions listed).
- The sim rows run under `--features sim,test-seams` with `RUSTFLAGS="--cfg tokio_unstable"`.
- No VM work. VM step 4b (kernel TUN, a leg down at start, then up) is the coordinator's.

## 8. Scope limits and report

- Do not change: rejoin's candidate set, T_a, H, T_end, the Handshake layout, the order of the client's
  dial, or anything on the visualizer side.
- Commit on branch `start-missing-leg`, cut from this branch. Push only if your coordinator's brief allows it.
- Report:
  - the red-to-green evidence per test;
  - the identity results with any exceptions;
  - what you saw for each risk in §6;
  - every place you departed from this brief, and why.
