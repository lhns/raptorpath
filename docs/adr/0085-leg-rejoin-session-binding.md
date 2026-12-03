# ADR-0085: A leg rejoins only with the session's token

## Status: Proposed (2026-12-03; not accepted). Derivation: `docs/derivations/leg-liveness.md` §8.3. Wire change: needs a `PROTOCOL_VERSION` bump (v10 → v11, or v12 if ADR-0084's v11 lands first), refused on mismatch as ADR-0010 requires.

## Context

Roadmap node `rec-defect-leg-no-redial`: a dead leg is never re-dialled, so any one-way outage longer than quinn's
30 s idle timeout loses the leg for the session. The derivation's fix re-dials a dead leg on its own endpoint, and
the accepting end takes the new connection as the same path. That replaces a connection, possibly a live one
(after a server-to-client outage the server may still hold the old connection).

**Today nothing identifies the peer of a new connection:**
- `accept()` checks only the announced symbol size (`transport/io_owner.rs:1136–1146`).
- Server-certificate pinning is optional (`--pin-cert`), and the client is never authenticated.
- A path's owner accepts once and holds that connection for life, so today no second connection can displace a
  path.
- With re-dial, "replace on a new connection" would let any host that reaches the endpoint take over a live leg.

## Decision

1. **A session token.** The server draws a 128-bit token from the OS CSPRNG when it accepts the session's first
   path. It returns the token in its `Handshake`.
2. **Every later client `Handshake` carries it.** That covers new runtime paths and rejoins. `Handshake` gains
   `session_token: [u8; 16]`; all-zero means "new session".
3. **Acceptance rule on leg i's endpoint:**
   - **Accept as a replacement** of leg i's connection iff the token equals the session's and the handshake's
     `path_id` = i.
   - **Accept as a new session** (all-zero token) only while the server has no session.
   - **Otherwise refuse:** close the new connection and count the refusal. The existing connection and the leg's
     liveness are untouched.
4. **Reading the peer's rejoin `Handshake` is an arrival** on leg i at each end (`touch_path_at`). This is the
   revival source; see the derivation §8.2.
5. **The token is never logged**, and it lives only for the session.

## Consequences

- **A wire change:**
  - old and new builds refuse each other at the version check;
  - the bincode `Handshake` layout changes;
  - the golden handshake bytes in the protocol tests are re-captured.
- **Confidentiality rests on TLS.**
  - With `--pin-cert` the token is protected.
  - Without it, an active man-in-the-middle on the first handshake can read it. That is the exposure the tunnel's
    data already has; this ADR adds no new one.
- **A refused connection costs the server one handshake.** It is bounded by quinn's anti-amplification (3× the
  bytes received) until the client's address is validated.
- **Not decided here** (owner, derivation §8.7): the attempt budget β, the session give-up time T_end, and the
  path owner's reconnect loop, which is new transport code.
