# Known limits (0.1 preview)

What a user can hit today, each with the roadmap node that tracks it
(`docs/roadmap/nodes.yaml`). The 0.1 scope is `rel-0-1-scope`: the Linux tunnel
and `perf`, up to two paths, full delivery at every preset.

## Defects that can stall or block a session

- **Fail-over stalls at Auto.** With two paths, goodput nearly stops for about 13
  s when one path goes dark, though the other could carry the traffic (a
  simulator reading, not yet reproduced on the VM). `place-defect-auto-leg-dark`
- **A path can stay down after a one-way outage.** After an outage in one
  direction on a single path, the path can stay down 5-6 s after the link is
  back. `rec-liveness-oneway-gap`
- **The server must be restarted after a client restart.** The server serves one
  client session per process and never frees it, so after a client restart or an
  all-path outage longer than the 30 s idle timeout the server refuses the client
  until it is restarted. `rel-server-reaccept`
- **Partial delivery (ρ < 1) can stall.** A lost packet can be neither resent
  nor dropped, and a lost final packet with nothing after it is never resolved.
  `rec-evict-blocker-unresolved`
- **Peers with different retention settings stall.** A sender that may drop late
  data talking to a receiver that never skips a hole connects without any check
  and then stalls almost at once; give both ends the same ρ setting.
  `rec-mixed-rho-stall`, `rec-framing-followups`
- **Realtime still starts at partial delivery.** Pass `--window-reliable` (or
  `window_reliable = true`) for full delivery until the default changes.
  `rel-realtime-rho1-default`

## Scope limits

- **Up to two paths.** More than two were never measured. `store-pool-n3`
- **The same build at both ends.** The wire version (11) is checked at handshake;
  a mismatch is refused and there is no compatibility promise between builds.
  `rel-0-1-scope`
- **No peer authentication yet.** Without `--pin-cert` the client accepts any
  server; the server accepts whoever connects first. A pre-shared key is being
  built. `rel-auth-psk`
- **`perf` ignores `--config`.** Tail target, overhead cap, pinning and ρ cannot
  be set from the file for a benchmark run; use the CLI. `perf-config-dropped`
- **Not run for long.** No multi-hour run of the real kernel tunnel; the evidence
  is transfers of seconds to minutes. `rel-soak`
- **Measured on an emulated link only.** All results are netem on one VM; there
  is no real-network run.
- **Windows is not supported in 0.1** until a recorded tunnel run shows it
  works. `rel-0-1-scope`
