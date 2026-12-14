# ADR-0085: Leg rejoin: session binding, revival, close codes and session end

## Status: Accepted (2026-12-03, by the coordinator under the owner's delegation, after four review passes; owner notified of the v11 sequencing). Derivation: `docs/derivations/leg-liveness.md` §8. Wire change: its own `PROTOCOL_VERSION` bump, independent of ADR-0084 (see Protocol version below), refused on mismatch as ADR-0010 requires.

## Context

Roadmap node `rec-defect-leg-no-redial`: a dead leg is never re-dialled, so any one-way outage longer than quinn's
30 s idle timeout loses the leg for the session. The derivation's fix has the dialling end make rejoin attempts,
fresh connections on the leg's own endpoint, and the accepting end take a new connection as the same path. That
replaces a connection, possibly a live one (after a server-to-client outage the server may still hold the old
connection).

**Today nothing identifies the peer of a new connection:**
- `accept()` checks only the announced symbol size (`transport/io_owner.rs:1136–1146`).
- Server-certificate pinning is optional (`--pin-cert`), and the client is never authenticated.
- A path's owner accepts once and holds that connection for life, so today no second connection can displace a
  path.
- With rejoins, "replace on a new connection" would let any host that reaches the endpoint take over a live leg.

**Today the session ends on connection loss, and every close looks the same:** `all_connections_lost` ends the
client (`net/mod.rs:1360`), `conn_lost` is a write-once string (`io_owner.rs:422`, `:469`), every close uses
application code 0 (`io_owner.rs:852`), and the end-of-transfer `Shutdown` is an unreliable datagram that the
receiver only logs (`net/mod.rs:3090`, `control_msg.rs:119`).

## Decision

1. **A session token, sent once.** The server draws a 128-bit token from the OS CSPRNG when it accepts the
   session's first path, and returns it in that `Handshake`. The token is never sent again in either direction,
   and never logged.
2. **Later Handshakes carry an exporter-bound proof, not the token.** Each side computes
   `proof = HMAC-SHA256(token, exporter(label = "raptorpath rejoin", context = direction ‖ path_id, 32 B))`
   over the *new* connection's TLS exporter (RFC 8446 §7.5; quinn 0.11 `Connection::export_keying_material`).
   The client sends its proof in its `Handshake`; the server answers with its own (the other direction), so both
   reads are verified. A proof is bound to one connection's keys, so it cannot be replayed or relayed into another
   connection. `Handshake` gains two fields: `session_token: [u8; 16]`, set only in the server's reply to a new
   session (all-zero otherwise), and `rejoin_proof: [u8; 32]`, all-zero meaning "new session".
3. **Compares are constant-time** (`ring::hmac::verify`).
4. **No 0-RTT.** The server's TLS config sets `max_early_data_size = 0`, so 0-RTT is refused at the TLS layer.
   quinn's default server config accepts early data (`u32::MAX`), and the sim mirrors that default
   (`sim.rs:815`); both change. An end reads a `Handshake` only after the QUIC handshake completes with 1-RTT
   keys.
5. **Acceptance on leg i's endpoint:**
   - **Replace** leg i's connection iff the proof verifies and the Handshake's `path_id` = i. The old connection
     is closed with code REPLACED.
   - **New session** (all-zero proof) only while the server holds no session. A server serves one session per
     process, as today; it never frees a session for a new unauthenticated client.
   - **Otherwise refuse:** close with code REFUSED and count it. The existing connection and the leg's liveness are
     untouched.
   - **One pending rejoin per leg.** The client makes one attempt at a time (derivation §8.1), so the server holds
     at most one pending rejoin handshake per leg. A newer connection for the leg displaces the pending one (the
     client has abandoned it: the server cannot see that, and holding the slot would refuse the client's next
     attempt). The slot is also released on a failed proof, on completion, or L = T_a after the last packet heard
     on it. The client closes an abandoned attempt with code ABANDONED, best effort; an ABANDONED close that reaches
     the server on the leg's current generation (an attempt the server had already accepted) is a death.
6. **A verified Handshake read is an arrival** on leg i at each end (`touch_path_at`), with no rejoin-versus-
   initial branch: proof first, stamp second. This is the revival source (derivation §8.2). At the first
   Handshake the stamp is a no-op only for paths added at runtime: initial paths are added to the scheduler
   before their handshake (`net/mod.rs:749–763`), so the stamp starts their clock later by the handshake's wait.
   That is harmless wherever an arrival precedes the first dead-path check (`leg-rejoin-owner-loop.md` §5.3).
7. **Deliberate close.** Closes get distinct application codes. On the leg's current generation, PATH_REMOVED
   (path removal, today `io_owner.rs:1530`) ends that leg, and SESSION_END (end of transfer, today `Shutdown`)
   ends every leg at both ends: no death, no rejoin. The client then ends; the server ends every leg as
   PATH_REMOVED does, stays up with its one session, and keeps draining and refusing new connections. **One
   rule:** every other loss or close of the current generation (timeout, reset, transport error, or any other
   code, REPLACED, REFUSED, ABANDONED and quinn's implicit 0 included) is a death that starts rejoin attempts. A
   close of a superseded generation is never read; any close of a pending attempt ends only that attempt. A lost
   close frame reads as silence, and the client then ends at T_end (item 8).
8. **Session end at the client.** The client ends the session when no leg has had an arrival for T_end, the
   client's own declared `quic_idle_timeout` (`QUIC_IDLE_TIMEOUT` made a config option, today's 30 s default);
   only the client reads it, and the Handshake carries no idle field. Quinn closes a connection at the negotiated
   minimum of both ends' values (RFC 9000 §10.1), equal to T_end when both keep the default. The check runs on the
   report tick, so it fires within T_end + T_rep of the last arrival. This replaces `all_connections_lost`. The
   server keeps today's behaviour: one session per process, never freed for a new client, so a restarted client
   stays refused (pinned as today).

## Consequences

- **A wire change, its own bump** (Protocol version, below): the `Handshake` layout changes; old and new builds
  refuse each other at the version check; the version pin (`protocol.rs`, "the wire version moved without its pin")
  and the golden handshake bytes in the protocol tests are re-captured.
- **A new direct dependency:** `ring` for HMAC and its constant-time verify. It is already in the tree through
  `rustls` (`features = ["ring"]`), so no new crate is compiled, but the direct use is new.
- **Exposure without `--pin-cert`.** An active man-in-the-middle at the *first* handshake terminates TLS itself,
  reads the token, and can later rejoin as the client; that is the exposure the tunnel's data already has. The
  exporter binding removes only the later attacks: a proof seen on one connection cannot be replayed or relayed
  into another, and the token itself never crosses the wire again. With `--pin-cert` the token stays secret.
- **A dead leg can be kept dead.** Today the server stops accepting after startup, so no outside host can touch an
  established session. Under this ADR a host that reaches leg i's endpoint can displace the client's pending
  attempt; about one Initial per handshake time keeps a dead leg dead. It cannot touch a live leg (replacement
  needs the proof) or any other leg (slots are per leg).
- **A refused connection costs the server one handshake.** It is bounded by quinn's anti-amplification (3× the
  bytes received) until the client's address is validated.
- **Address validation is deferred.** quinn's `Incoming::retry` (a Retry round trip before any server state) is
  the available hardening against spoofed-source Initials; it costs one RTT per rejoin and is not adopted here.
- **Engine work not decided here:** the path owner's reconnect loop (new transport code, its own design review:
  `docs/derivations/leg-rejoin-owner-loop.md`) and per-generation `conn_lost`.

## Protocol version (2026-12-03)

**Decided by the coordinator:** ADR-0084's build is frozen (since 2026-11-22, pending the owner's review), so it
must not gate rejoin. Rejoin takes its own bump, to the next free version, and does not ride ADR-0084's.
**Confirmed by the coordinator (2026-12-03):** what "next free" means (the rule below), and so v11 rather than
v12; the status pointers in accepted ADRs are added at merge time, and the owner gets a notice.

- **What is claimed.** `PROTOCOL_VERSION` is 10 on main (`transport/protocol.rs:105`, ADR-0078's v10). ADR-0084
  decision 4 claims v11 (`WindowFloor`, `WindowAck.passed_undelivered`; a proposed Amendment 4 in
  `docs/derivations/tail-and-hold.md`, not in the ADR, adds `passed_by_floor` to the same bump). ADR-0078
  decision 3's receiver-timestamp field was moved off v11 to "the next version", with no number (ADR-0078 status
  line; ADR-0084 Consequences). None of these is built.
- **The rule.** A version number is assigned at merge, not by an ADR: each wire change takes main's
  `PROTOCOL_VERSION` + 1 in the commit that lands it, so numbers rise in merge order and each names exactly one
  layout. A number written in an unbuilt ADR is a reservation that yields to merge order.
- **Rejoin** takes main's version + 1 when it merges: **v11** if it lands before ADR-0084, as things stand. It does
  not skip to v12 to keep ADR-0084's label: ADR-0084 could not later land below main's number either, so a skip
  only leaves a gap.
- **If ADR-0084 lands later**, it bumps again, to main's version + 1 at its merge (v12 if rejoin is v11), and its
  "v11" text then needs a pointer to the number it shipped as. The same holds for ADR-0078's receiver-timestamp
  field, and for any amendment that rides ADR-0084's bump.
- **If ADR-0084 lands first**, it ships as v11 as written, and rejoin takes v12.
- Accepted ADRs are not edited for this. If rejoin merges as v11, the texts that give v11 to ADR-0084 (its
  decision 4 and Consequences, ADR-0010's status lines, ADR-0078's status line, the paper's "wire v11" mentions of
  `WindowFloor`) are owed a pointer in that merge's documentation, as an amendment or status note, not a rewrite.

## Amendment 1 (2026-12-03, factual correction; decision unchanged)

Found in review of the build (`rejoin-build`, `a07fafc5`); no decision above changes. Three statements need their
scope narrowed.

- **"A stranger cannot touch a live leg" holds for state, not for CPU.** The server's owner polls `accept` on the
  live leg's own task (`io_owner.rs` side arm), so every Initial that reaches the leg's UDP port is processed there:
  quinn-proto runs the first packet (header decode, the Initial's keys, the TLS ClientHello parse and the handshake
  flight, `endpoint.rs` `handle`/`accept`) on the owner's thread before any proof is read, and a displaced or
  refused connection lingers about 3 x PTO while it drains. Retry is not used (deferred, as recorded), so replies go
  to unvalidated sources, up to 3 x the bytes received (RFC 9000 anti-amplification). What a stranger cannot do is
  change the leg's connection, counters, store or liveness: that needs a proof of the session token bound to its own
  TLS exporter. A flood of Initials can still cost the owner CPU, and its side arm has no per-source rate limit.
  Retry (address validation before any state) stays the recorded mitigation; the build counts the refusals
  (`refused_handshakes`, `[RJ] refused=`) so the exposure is visible.
- **SESSION_END is per owner, not per session.** Each owner closes its own connection with code 2 when its command
  channel closes or the engine's exit sends `IoCmd::EndSession`; the peer's owner classes it as Ended. The build's
  `session_end()` treats ONE leg reading SESSION_END as the session's end (the peer says it is over), and all legs
  having read an end (PATH_REMOVED or SESSION_END) likewise; a mixed state in which some legs were removed by
  PATH_REMOVED and one is dead waits for T_end, since nothing then says the session is over. An engine that exits
  by a task failure now also ends its legs with SESSION_END (it used to skip the flush).
- **Handshake bytes and the first-generation accept.** The accept is serial and bounds each candidate: 2 s for the
  Handshake read (`HANDSHAKE_READ_DEADLINE` = T_a) and 5 s for the QUIC handshake (`QUIC_HANDSHAKE_DEADLINE`), so a
  silent or stalled peer delays the next candidate by at most that.

## Amendment 2 (2026-12-07): a bounded candidate set replaces the one pending slot

Supersedes decision 5's "one pending rejoin per leg; a newer connection displaces the pending one". The rejoin VM
guard (session B, `docs/derivations/rejoin-vm-guard-registration.md`) refuted the return clause on 6 of 18 rows,
each 2 s (one T_a) late. The dialler releases attempt k and starts k+1 in the same tick; dropping k sends quinn's
client CONNECTION_CLOSE in a padded 1 200 B Initial, and the server takes any such Initial with an unknown DCID as a
new `Incoming` before reading a frame. On the multi-thread runtime k's close can reach the server after k+1's
Initial, displace the real attempt, and the client reads it as lost and waits T_a. "The newest is the client's"
does not hold: an `Incoming` proves nothing until its Handshake is read.

- **The server holds up to `REJOIN_CANDIDATES_MAX` = 4 candidates per leg**, each on its own clock (released
  `T_a` after its last packet, on a failed proof, or on its own end). They are polled in the side arm's rejoin slot,
  oldest first, in the arm's fixed order. The first to pass both proofs swaps in; the others are closed with the
  swap.
- **An unverified `Incoming` never cancels a candidate below the bound.** At the bound the oldest gives way and is
  counted. The bound is a resource bound: two of the honest dialler's attempts in flight, each at most two
  `Incoming`s without a proof (its Initial, and its release's close-only Initial).
- **Gauges** (`[RJ]`, per leg): `cands`, the most candidates held at once (≥ 2 is the witness that the race
  happened and the real attempt was held), and `displaced`, the bound's bind count.
- **"A dead leg can be kept dead"** (Consequences) now takes `REJOIN_CANDIDATES_MAX` Initials per handshake time,
  not one; the per-leg cost is at most four handshaking connections.
- The client is unchanged: one attempt at a time, released and restarted on the same clock.

## Amendment 3 (2026-12-14, proposed on branch `rel-oneway-gap`): the accepting end closes a dead leg (DEAD = 6)

Supersedes decision 2026-12-03 ("the extra H is accepted for this round, no wire signal"; `leg-liveness.md` §8.1).
Release blocker H3, `rec-liveness-oneway-gap`: in a one-way client-to-server outage the server dies at its verdict and
goes silent, but the client keeps its leg live for H more, because nothing tells it. When the outage also froze the
client's transmit (its window full, only doubling probes), the leg stayed down after the restore until the client's
own verdict (VM rj3r s715: 5.3 s) or the next probe rung.

- **The accepting end closes its current generation with application code DEAD (6) at its own death verdict.**
  At the dialler this is a death-class loss of its generation (`lost_i`), so it attempts at once, one RTT after the
  acceptor's verdict instead of H after it.
- **Only the accepting end sends it.** The dialler acts on its own verdict by dialling; the acceptor cannot dial, so
  its verdict is the one that has to travel.
- **No wire-format change, no version bump.** The close is an ordinary QUIC application close on an authenticated
  connection. A peer that predates the code reads it as any unknown code, a death (`LostKind::class`): the reaction
  asked for.
- **Cost:** the old generation can no longer revive once the acceptor has judged it dead; the leg returns through
  the dialler's attempt (T_back after the restore) where it could have returned on the old generation earlier
  (sim O1s c2s at 6 Mbit/s: about 0.05 s by revival before, 0.06-1.06 s by the attempt now, inside T_back). A false acceptor death costs one rejoin.
