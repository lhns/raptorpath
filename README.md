# raptorpath

A multipath transport that combines forward error correction with ARQ. It
bonds several network paths (for example WiFi + LTE) into one TUN interface;
each path is its own QUIC connection, and packets are protected by a
sliding-window random linear code with SACK-driven retransmission for what the
code does not cover. Instead of a realtime mode and a bulk mode it is one
machine parameterised by the triangle (δ, ρ, r) — a latency price δ, a
retention contract ρ and a correction rate r — on measured channel anchors,
continuous in δ with no mode bit (the design goal; a few hint-keyed sites
remain in the engine as recorded debt, see `docs/status.md`). The protocol
hints `realtime`, `auto` and `bulk` are named points on those dials. Research
code, measured on an emulated L1 rig.

## Getting started (0.1 preview)

Raptorpath 0.1 is a preview. It supports the Linux tunnel (`raptorpath run`) and
the `raptorpath perf` benchmark, over one or two paths. Both ends must run the
same build: the wire version (`PROTOCOL_VERSION = 12`, in
`raptorpath/src/transport/protocol.rs`) is checked at handshake and a mismatch
is refused. Windows is not part of 0.1 until a recorded run shows it works. Read
[`docs/known-limits.md`](docs/known-limits.md) before relying on it.

**Build** (a Rust toolchain; the binary is `target/release/raptorpath`):

```bash
cargo build --release
```

**Make a pre-shared key** once and copy the file to the other host over a channel
you trust. Both ends must hold the same key; a peer that cannot prove it is
refused (ADR-0088). Without a key the tunnel refuses to start unless you pass
`--insecure`, which lets any host that reaches the port open or replace the
session:

```bash
openssl rand -hex 32 > psk && chmod 600 psk
```

**Run a tunnel between two Linux hosts over two paths.** Root or `CAP_NET_ADMIN`
is needed for the TUN device. Give one `--bind` and one `--peer` per path, in the
same order at both ends:

```bash
# server (host S): listens on two ports
sudo ./raptorpath run --server --psk-file psk \
  --bind 0.0.0.0:4433,0.0.0.0:4434 \
  --tun-name rpath0 --tun-addr 10.99.0.1/24 --protocol-hint auto

# client (host C): one local address and one server address per path
sudo ./raptorpath run --psk-file psk \
  --bind 0.0.0.0:4433,0.0.0.0:4434 \
  --peer S_ADDR_1:4433,S_ADDR_2:4434 \
  --tun-name rpath0 --tun-addr 10.99.0.2/24 --protocol-hint auto
```

`raptorpath check` validates privileges, the TUN driver and the configuration;
`raptorpath status` reads the optional status endpoint (`--status-addr`).
`--route` and `--dns` send routes and DNS through the tunnel. Full flag table:
[`raptorpath/README.md`](raptorpath/README.md).

A restarted client is served without restarting the server: a client that
proves the key for a new session replaces the one the server held. Two clients
with the same key therefore take the session from each other.

**The perf tool** sends objects over the real engine through an in-memory TUN, so
it needs no root and no kernel interface:

```bash
./raptorpath perf --server --psk-file psk --bind 0.0.0.0:4433,0.0.0.0:4434
./raptorpath perf --client --psk-file psk --peer S_ADDR_1:4433,S_ADDR_2:4434 \
  --bytes 1800000 --runs 10 --protocol-hint bulk
```

`perf` reads `--config` like `run`: the file lies under the command line, and the
role comes from `--server` / `--client` only. The tunnel keys (`tun_*`, `route`,
`dns`, `status_addr`) have no effect there.

**Settings** are the CLI flags and a TOML file (`--config file.toml`; a documented
example is [`examples/raptorpath.toml`](examples/raptorpath.toml)). The
layers apply in this order, each overriding the one before: `--profile`
(`home` or `datacenter`), the TOML file, the command line. TOML keys are the flag
names with underscores:

```toml
server = false
bind = ["0.0.0.0:4433", "0.0.0.0:4434"]
peer = ["203.0.113.1:4433", "203.0.113.2:4434"]
tun_name = "rpath0"
tun_addr = "10.99.0.2/24"
protocol_hint = "auto"       # realtime | auto | bulk
route = ["192.168.50.0/24"]
dns = "10.99.0.1"
status_addr = "127.0.0.1:9820"
target_tail_loss = 1e-5      # repair contract: residual loss target
max_fec_overhead = 0.5       # cap on repair traffic as a fraction of data
window_reliable = true       # full delivery (rho = 1); false is experimental
quic_idle_timeout = 30       # seconds; the client ends its session after this much silence
# rate_limit_mbit = 22       # entrance rate limit, see below; unset = flow queues only
psk_file = "/etc/raptorpath/psk"  # 64 hex digits; or insecure = true (no authentication)
```

**Entrance rate limit.** Without it, a full download fills the tunnel and everything else on
the link waits behind it. The tunnel's entrance always shares the link between flows (a
queue per flow, so a ping or a call is not stuck behind a download). `rate_limit_mbit`
(`--rate-limit <Mbit/s>` on `run`) adds a ceiling on what enters the tunnel, in Mbit/s of
inner IP traffic (the length of each packet the tunnel device carries, IP header included, as a
qdisc such as CAKE with no overhead setting counts), so the paths never fill. Measure the
tunnel's throughput first, with the preset you will run (for example `iperf3` through the
tunnel, without the limit; the presets differ in speed) and set the limit to about 0.95 of
it, **never above 1.0**: the queue builds once the rate reaches the tunnel's real rate.
**It costs speed under a full download**: on the test VM (two emulated paths, 20 + 10
Mbit/s) a single TCP download with the limit at 22.5 Mbit/s got about 88 % of its unlimited
speed at Auto, about 92-94 % at Realtime and about the same at Bulk, with ping during the
download at 67-92 ms instead of 370-500 ms. 22.5 Mbit/s sat just under Auto's speed but
above Realtime's (about 17.5) and Bulk's (about 19), so the cost at 0.95 of those presets'
own speed is not yet measured. Several parallel downloads lose less. (iperf reports TCP payload, a few percent below the IP bytes this setting counts.)
Unset means
no rate limit, only the flow queues. One number is the tunnel's total; a list, one number per
path in `bind` order (`rate_limit_mbit = [18, 9]`, `--rate-limit 18,9`), is summed over the
paths that are up, so a dead path takes its share away at once. It must be positive and
finite. It applies on the kernel TUN device only (`run`; `perf` has no effect from it).

**Presets.** `--protocol-hint` picks a named point on the delay dial:

| preset | optimises | in short |
|---|---|---|
| `realtime` | low delay | spends repair traffic and some goodput to keep in-order delay down |
| `bulk` | goodput | accepts more delay for the most throughput; the choice for transfers |
| `auto` (default) | between the two | a balance for mixed traffic |

**Full and partial delivery.** At every preset full delivery (nothing is dropped,
ρ = 1) is the supported setting. Partial delivery (ρ < 1, late data may be
dropped) is experimental and has known stalls. All three presets, `realtime`
included, default to full delivery (ADR-0090). `window_reliable = false` in the
config selects partial delivery; it prints a warning at startup. On a long
outage `realtime` now delays data instead of dropping it.

## Workspace

| path | what it is |
|---|---|
| [`raptorpath/`](raptorpath/) | the engine crate (binary + library); usage in [`raptorpath/README.md`](raptorpath/README.md), module map in [`raptorpath/DESIGN.md`](raptorpath/DESIGN.md) |
| [`raptorpath-math/`](raptorpath-math/) | closed-form laws and estimators shared by the engine and the model |
| [`gf256/`](gf256/) | GF(2^8) arithmetic with SSSE3/AVX2 kernels |
| [`raptorpath-wasm/`](raptorpath-wasm/) | WASM bindings and the L0 model simulator for the visualizer |
| [`raptorpath-visualizer/`](raptorpath-visualizer/) | the interactive visualizer (one self-contained HTML file) and its continuity gates |

## Where things live

| what | where |
|---|---|
| the paper (derivations of every law) | [`docs/fec-arq-model.md`](docs/fec-arq-model.md) |
| what ships, verdicts, open debts, pre-registered batteries | [`docs/status.md`](docs/status.md) (authoritative; cited by `§` number) |
| architecture decisions | [`docs/adr/`](docs/adr/README.md) |
| measurement discipline (binding for any L1 verdict) | [`docs/measurement-discipline.md`](docs/measurement-discipline.md) |
| the L1 harness (netem cells on a VM) | [`tools/l1/`](tools/l1/), plan in [`docs/l1-harness-plan.md`](docs/l1-harness-plan.md) |
| raw L1 ledgers (evidence cited by status and the paper) | [`docs/l1-raw/`](docs/l1-raw/) |
| in-process benchmark suite | [`docs/benchmark-methodology.md`](docs/benchmark-methodology.md) |
| research notes | [`docs/research/`](docs/research/) |

## Build and test

From the workspace root:

```bash
cargo build --release
cargo test -p raptorpath -p raptorpath-math --release -- --test-threads=2
cargo test --doc -p raptorpath --release
cargo test -p raptorpath-wasm
```

The L1 harness's python tests (`test_stubrun.py` re-runs the session driver
end to end against stubs, about four minutes per launch path; the VM suites
skip it):

```bash
cd tools/l1 && for t in test_*.py; do python3 "$t"; done
```

The visualizer (needs `wasm-pack` and `node`; runs both continuity gates and
fails the build on a gate failure), and the paper as PDF (needs Pandoc and
Typst):

```bash
bash raptorpath-visualizer/build_visualizer.sh
bash tools/build_paper.sh
```

Running the tunnel, `perf` and the diagnostics: see
[`raptorpath/README.md`](raptorpath/README.md).

## Standing rules

[`CLAUDE.md`](CLAUDE.md) holds the rules every change must keep: the
no-mode-switch invariant, the testing discipline, formula-first laws and the
scope rule that keeps the visualizer a self-contained model.

## License

MIT OR Apache-2.0, at your option. See [`LICENSE-MIT`](LICENSE-MIT) and [`LICENSE-APACHE`](LICENSE-APACHE).
