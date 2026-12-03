# ADR-0085: Leg rejoin: session binding, revival, close codes and session end

## Status: Proposed (2026-12-03; not accepted). Derivation: `docs/derivations/leg-liveness.md` §8. Wire change: planned in the same `PROTOCOL_VERSION` bump as ADR-0084's v11 (one bump, both changes), refused on mismatch as ADR-0010 requires.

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
   initial branch: proof first, stamp second. At the first Handshake the stamp is a no-op (the path's clock is
   seeded after it). This is the revival source (derivation §8.2).
7. **Deliberate close.** Closes get distinct application codes. On the leg's current generation, PATH_REMOVED
   (path removal, today `io_owner.rs:1530`) ends that leg, and SESSION_END (end of transfer, today `Shutdown`)
   ends the session at both ends: no death, no rejoin. Only a timeout, a reset, a transport error or an ABANDONED
   close on the current generation is a death that starts rejoin attempts. A close of a superseded generation
   (REPLACED) is ignored; a REFUSED close ends only that attempt. A lost close frame reads as silence, and the
   client then ends at T_end (item 8).
8. **Session end at the client.** The client ends the session when no leg has had an arrival for T_end, the
   negotiated QUIC idle timeout: the minimum of both ends' `max_idle_timeout` (RFC 9000 §10.1), each set from
   `QUIC_IDLE_TIMEOUT`, made a config option with today's 30 s default. This replaces `all_connections_lost`. The
   server keeps today's behaviour: one session per process, never freed for a new client, so a restarted client
   stays refused (pinned as today).

## Consequences

- **A wire change, batched:** the `Handshake` layout changes; old and new builds refuse each other at the version
  check; the golden handshake bytes in the protocol tests are re-captured. It ships in one bump with ADR-0084's
  v11 (ADR-0084 notes that ADR-0078's receiver-timestamp plan also asked for v11; the coordinator assigns the
  numbers).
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
- **Engine work not decided here:** the path owner's reconnect loop (new transport code, its own design review)
  and per-generation `conn_lost`.
