# ADR-0089: The session starts on the legs that are up; a missing leg joins later

## Status: Proposed (2026-12-15; roadmap `rel-start-with-missing-path`). No wire change (v12 stays). Supersedes ADR-0088 decision 5's client redial timing (1 s pauses, 30 s budget) with the dial clock below. Derivation: paper §5.12, "Session start". Implementation brief: `docs/derivations/start-missing-path-impl.md`.

## Context

If any configured leg is down when the client starts, the client exits after 30 s with `Error: timed out`
and never brings the tunnel up, though leg 0 has completed its handshake (VM kernel-TUN check of rel-auth,
step 4b; identical on main 182b0d87). The owner's model (2026-12-14): the session continues while any leg
delivers, n-1 of n continues, and with no live leg it waits the hold time before giving up.

The cause is the engine's start loop, `run_impl` (`net/mod.rs:828-850`):
- It connects (client) or accepts (server) leg 0, then leg 1, and so on, each awaited to the end. `r = leg =>
  Ok(r?)` (`:838`) returns any leg's error from `run_impl`.
- A client leg's first dial is one `connect()` (`transport/io_owner.rs:1989`). On a silent peer,
  `connecting.await?` waits until quinn's idle timeout (the client's `max_idle_timeout`, 30 s by default)
  and fails with `ConnectionError::TimedOut`, whose text is "timed out" (quinn-proto 0.11.19
  `connection/mod.rs:3927`). That error ends the client.
- With leg 0 down, the client never dials leg 1.
- The server's `accept()` (`io_owner.rs:2055`) loops until an authenticated connection arrives and ends
  only on a closed endpoint, so a server whose client is missing leg 1 never starts its engine. That is the
  "half-built session" ADR-0088 lets the next client supersede.
- The engine's `scheduler.add_path` (`net/mod.rs:819`) creates every configured leg active, with its
  arrival clock seeded at that moment (`scheduler/path.rs:149-153`). A leg that never joined would get
  placement for H = 6 s and then die, so the store ceiling would step from 2·pool to 1·pool at 6 s: the
  path-count step class already seen at a leg's death.

Leg rejoin (ADR-0085) already keeps a dead leg dialling every T_a, and the server's first-phase accept
already accepts a token proof on a leg's first connection (`server_reply`, `io_owner.rs:1892`). What is
missing is a first generation that can come after the engine has started.

## Decision

1. **A leg is live only after it has joined.** It joins at its first verified Handshake read. Before that it
   gets no placement and does not count in N, at both ends. At engine start, every configured leg without a
   verified read is marked inactive, as a dead leg would be. Its first generation stamps the arrival and wakes
   the sender (`Revive`). From then on it is an ordinary leg: revival, death and rejoin as in ADR-0085.
2. **A leg that has not joined keeps dialling, like a dead leg.** The client's first phase becomes a dial
   loop on the leg's own owner. It makes one attempt at a time. A new attempt starts T_a after the previous
   one started, or when the previous one ended, whichever is later. An attempt is released T_a after the last
   packet it heard (ADR-0085's clock, `Dialler`). The loop has no end of its own: it stops when the leg joins
   or the engine ends. The server's first-phase accept loops already.
3. **One opener.** A client proves the pre-shared key on at most one connection at a time. A leg that finds
   no token takes the session's opener slot before it computes its proof, and holds it until its attempt ends.
   It is released on adoption of the token, on release of the attempt, or on failure. A leg that finds the slot
   taken waits for the token or for the slot to free. Without this, two token-less legs could make the
   server supersede the client's own session (`server_reply`: a PSK proof while a token exists supersedes).
4. **The start rule.** The client dials its legs in index order, each after the previous leg's first attempt
   has resolved: the leg has joined, or that attempt was released. The engine starts once every leg's first
   attempt has resolved and at least one leg has joined. The server issues every leg's accept at once. Its
   engine starts at its first join plus whatever comes first: every leg has joined, or T_a has passed.
   No new constant: T_a is the attempt period of ADR-0085.
5. **No leg at all.** If no leg has joined T_end after the client started dialling, the client fails with
   "no leg joined within T_end". T_end is its `quic_idle_timeout`, the same horizon that ends a running
   session with no arrival. The server waits for its first leg without limit, as a server does today.
6. **The symbol size is checked at every join.** `Session::set_size` returns the session's size (the first
   join's). Every first generation must announce it, or the connection is refused (server) or the attempt
   fails (client). This is one rule for the first leg and every later one. It replaces the one-time
   `reconcile_peer_symbol_size` over the start loop's legs as the guard.
7. **Supersede redial uses the same clock.** A client attempt closed SUPERSEDED ends that attempt, and the
   next one starts on the dial clock of item 2. ADR-0088 decision 5's 1 s pause and 30 s budget go. Item 5
   bounds a client that never gets in.

## Consequences

- **The session starts on the legs that are up.** With one leg down at start, the client's engine starts
  within T_a + T_hs of its first dial (2 s plus about 2 RTT on a loss-free leg). Each further down leg ahead
  of the last in index order adds T_a. The missing leg is used within T_a + 2·RTT of coming back (ADR-0085's
  T_back), with no death counted, because it never lived.
- **All-up rows keep their traces.** The client still dials in index order, each leg after the previous one
  has joined. The engine still starts after the last join. The only additions there are timers that never
  fire and no-op calls before the engine hooks exist. This holds when every first handshake completes within
  T_a. A row with a first handshake longer than T_a (two lost handshake rounds at cold timers: 3 s) now
  releases and redials that leg, and starts the engine without it. Such rows are listed, not hidden
  (implementation brief, identity).
- **Start latency is linear in the down legs.** That is the price of keeping the ordered dial. Dialling every
  leg at once would start within one T_hs whatever is down, but it would change every multi-leg trace. That
  is the owner's call if the latency matters.
- **The server never holds a half-built session.** At most T_a after its first join, it runs the session on
  the legs it has. A leg that never comes is an unjoined leg of a running session. If its client vanishes,
  the session is held until a key holder supersedes it, as for any dead session (ADR-0088). The server still
  has no T_end of its own.
- **N steps up when a leg joins,** as at a revival: the store ceiling N·pool, `cc_rate_ceiling` =
  `gen_rate·n_live` and the existing `mp_n_paths > 1` branch of the recovery clock (recorded debt, not
  extended). It never steps down at start, because an unjoined leg never counted.
- **Stray refusals.** A released first attempt that reached the server counts as a refusal there
  (`refused=`). The count is noise, bounded by one per T_a.
- **Known limit kept:** the server's first-phase accept is serial, with a 5 s QUIC handshake deadline per
  candidate. A stalled candidate (an abandoned attempt whose close was lost) can delay the next attempt's
  accept past the client's T_a release on a lossy restore. Running the first phase on the rejoin candidate
  set (ADR-0085 Amendment 2) removes it. That is a follow-up, not part of this change.
- **Runtime `add_path` keeps its semantics:** an operator-added path whose first attempt fails is removed
  and the call fails, as today.
