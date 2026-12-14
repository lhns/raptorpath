# ADR-0088: A pre-shared key authenticates both peers; a key holder's new session replaces the old one

## Status: Proposed (2026-12-14; the owner chose a pre-shared key for release 0.1, roadmap `rel-auth-psk`, `rel-server-reaccept`). Wire v12. Supersedes ADR-0085 decision 5's "new session only while the server holds none" and decision 8's "the server keeps one session per process, never freed for a new client".

## Context

Release 0.1 ships authenticated peers by default. Today (the release assessment, H1 and H2):
- Without `--pin-cert` the client accepts any server certificate, and the server never authenticates the
  client: the first host that completes a handshake becomes the session and the real client is refused.
  `--pin-cert` is unusable as built (a new self-signed certificate per path on every start).
- The server holds one session per process and never frees it, so after a client restart, or an outage of
  every path longer than T_end, it refuses the client until the server itself is restarted.

ADR-0085 already binds every later Handshake to its connection: `HMAC-SHA256(token, TLS exporter)`, verified
in constant time, with early data off.

## Decision

1. **The key.** Both ends hold one 32-byte key from `psk_file` (`--psk-file`): exactly 64 hex digits, e.g.
   `openssl rand -hex 32`. Anything else, a typed passphrase included, is refused at startup. The key is never
   logged (`Debug` redacts it).
2. **The proof is ADR-0085's, keyed by the PSK for a new session.** A new session's client Handshake carries
   `rejoin_proof = HMAC-SHA256(psk, exporter("raptorpath rejoin", ClientToServer ‖ path_id))`; the server's
   reply carries the same under `ServerToClient`, next to the session token. Every later Handshake stays keyed
   by the token. The Handshake layout is unchanged.
3. **Order.** The client proves first. The server verifies before it draws a token or replaces anything, and
   only then sends its own proof. A refusal changes no state. The client verifies the server's proof before it
   adopts the token. The server decides by the key the proof verifies under: the session's token means a later
   Handshake of that session, the PSK means a new session, and neither means refused (closed REFUSED, counted).
4. **Fail closed.** `config::resolve` refuses a config with neither `psk_file` nor `insecure`, and one with
   both. `--insecure` is not a branch but a fixed public key on the same path, so a keyed end and an insecure
   one refuse each other.
5. **Replacement.** A PSK proof while the server holds a session (live, dead or ended) supersedes it: that
   connection is closed SUPERSEDED (code 6), the server engine ends its legs (SESSION_END) and stops its
   tasks, and `serve_sessions` starts a fresh engine with a fresh session, store and sequence space on the
   same ports. The client dials again on SUPERSEDED, every 1 s for up to 30 s. A rejoin of the live session
   is unchanged: it proves the token, not the PSK, so it still rejoins (ADR-0085). After SESSION_END a
   candidate is still read, but only a supersede can come of it.
6. **Mechanism choice.** rustls 0.23 (0.23.37 in the lock) has no external-PSK API, only resumption tickets,
   so TLS 1.3 PSK is not available. A certificate derived from the PSK would need deterministic key and
   certificate generation plus client certificates, and would give the derived public key to anyone who
   connects, which is an offline guessing oracle for a weak key. The exporter HMAC reuses ADR-0085's code,
   adds no round trip and no dependency, and the server reveals nothing until the client has proved the key.
7. **Wire v12.** The layout is v11's, but a new session's proof changes meaning, so a v11 peer would fail as
   a bad proof. The bump makes it a clean version refusal. Main's version + 1 at merge (ADR-0085's rule).

## Consequences

- **Weak keys.** An active impostor server, or a man in the middle, that gets a client to dial it receives
  `HMAC(psk, exporter)` over an exporter it knows, and can guess the key offline. The server side leaks nothing
  to an unauthenticated peer. Mitigation: only 32 random bytes are accepted as a key, so the search is 2^256.
  A PAKE would remove the oracle; it is not adopted.
- **Any key holder evicts the live session** by dialling a fresh one. Two clients with one key take the session
  from each other. Under `--insecure` anyone can. Both are documented in the README.
- **No server certificate check is needed** without `--pin-cert`: a man in the middle terminates two TLS
  sessions with different exporters and cannot produce either side's proof. `--pin-cert` is left as it is
  (ADR-0020, still unusable across server restarts) and is a candidate for removal before 0.1.
- **A stranger still costs a QUIC handshake** before its proof is read (ADR-0085 Amendment 1, unchanged).
- **The server restarts its engine in process** for a newcomer: the TUN and its routes are recreated, the
  status endpoint rebinds, and the ports are rebound (a bind race with the old sockets is retried for up to
  5 s). The client's first connect gains the redial in decision 5; a client never sees SUPERSEDED otherwise.
  Verified with the memory TUN (`perf`, the simulation); the kernel-TUN restart is not yet exercised. A stop
  signal still ends a restarted server waiting in its accept (tokio's handler stays installed after the first
  engine).
- **Tests and harness.** Every config must choose: the L1 scripts pass `--insecure` when the binary has the
  flag; the in-process tests set `insecure`; the simulation keys both peers and gives strangers another key.
