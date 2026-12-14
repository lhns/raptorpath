use raptorpath::{config, gates, net, perf, preflight};

use clap::{Parser, Subcommand};
use std::net::SocketAddr;
use std::path::PathBuf;
use tracing::info;

#[derive(Parser, Debug)]
#[command(name = "raptorpath", about = "Multipath transport with RaptorQ FEC")]
struct Cli {
    /// Config file path (TOML)
    #[arg(long, global = true)]
    config: Option<PathBuf>,

    #[command(subcommand)]
    command: Option<Commands>,
}

#[derive(Subcommand, Debug)]
enum Commands {
    /// Run the multipath tunnel (default)
    Run(RunArgs),
    /// Validate environment and configuration
    Check,
    /// Query status of a running raptorpath instance
    Status(StatusArgs),
    /// rp-native object benchmark: objects over the real engine via a
    /// memory TUN (no inner TCP, no kernel TUN) — fair geometry vs
    /// quinn-perf
    Perf(PerfArgs),
    /// Download and install platform dependencies (e.g. wintun.dll on Windows)
    Setup,
}

#[derive(Parser, Debug)]
struct RunArgs {
    /// Run as server (listener)
    #[arg(long)]
    server: bool,

    /// Local bind addresses (one per path)
    #[arg(long, value_delimiter = ',')]
    bind: Vec<SocketAddr>,

    /// Remote peer addresses (one per path, client mode)
    #[arg(long, value_delimiter = ',')]
    peer: Vec<SocketAddr>,

    /// TUN interface name
    #[arg(long)]
    tun_name: Option<String>,

    /// TUN interface IP (CIDR notation)
    #[arg(long)]
    tun_addr: Option<String>,

    /// Target tail loss probability (e.g. 1e-6)
    #[arg(long)]
    target_tail_loss: Option<f64>,

    /// Maximum FEC overhead ratio
    #[arg(long)]
    max_fec_overhead: Option<f64>,

    /// Protocol hint: "realtime", "bulk", "auto"
    #[arg(long)]
    protocol_hint: Option<String>,

    /// Configuration profile: "home", "datacenter"
    #[arg(long)]
    profile: Option<String>,

    /// Status endpoint address (e.g. 127.0.0.1:9820)
    #[arg(long)]
    status_addr: Option<String>,

    /// Routes to add through the tunnel (CIDR notation, comma-separated)
    #[arg(long, value_delimiter = ',')]
    route: Vec<String>,

    /// DNS server to configure on the tunnel interface
    #[arg(long)]
    dns: Option<String>,

    /// Removed with the block pipeline (ADR-0069); setting it is an error.
    #[arg(long, hide = true)]
    interleave_depth: Option<u32>,

    /// Path to a pinned TLS certificate (DER or PEM) for server verification
    #[arg(long)]
    pin_cert: Option<String>,

    /// Pre-shared key file, the same on both ends: 64 hex digits, e.g. from
    /// `openssl rand -hex 32` (ADR-0087). A peer that cannot prove it is
    /// refused. Required unless --insecure.
    #[arg(long)]
    psk_file: Option<String>,

    /// Run without a pre-shared key: any host that reaches this end can open
    /// or replace the session. Dev and test only.
    #[arg(long)]
    insecure: bool,

    /// This end's QUIC idle timeout in seconds (default 30). quinn closes a
    /// connection at the minimum of both ends' values; on the client it is
    /// also the silence after which the session ends.
    #[arg(long)]
    quic_idle_timeout: Option<u64>,

    /// FEC backend: rlc (the default and the only one; the block-only
    /// raptorq/rs were removed with the block pipeline, ADR-0069)
    #[arg(long)]
    fec_backend: Option<String>,

    /// Inner-feedback weight in [0,1] (paper §4.4): mid-stream repair
    /// floor for TCP-in-tunnel payloads. Default 0.0 (the floor is
    /// completion-neutral to regressive on a TCP-in-tunnel payload); pass
    /// 1.0 to enable the floor.
    #[arg(long)]
    inner_feedback_weight: Option<f64>,

    /// Removed with the block pipeline (ADR-0069); setting it is an error.
    #[arg(long, hide = true)]
    mp_block_affinity: Option<bool>,

    /// Retain-until-acked retention, ρ = 1 (paper §5.1): sent-data store
    /// retained until acked (targeted retransmit for aged holes, store-full
    /// ⇒ backpressure), receiver holds at holes until recovered. Already the
    /// Bulk/Auto default; moves Realtime off its EVICT preset (ρ < 1).
    #[arg(long)]
    window_reliable: bool,
}

#[derive(Parser, Debug)]
struct PerfArgs {
    /// Run as perf server (reassemble + ack objects)
    #[arg(long)]
    server: bool,

    /// Run as perf client (send objects, measure completion)
    #[arg(long)]
    client: bool,

    /// Pre-shared key file, the same on both ends: 64 hex digits, e.g. from
    /// `openssl rand -hex 32` (ADR-0087). A peer that cannot prove it is
    /// refused. Required unless --insecure.
    #[arg(long)]
    psk_file: Option<String>,

    /// Run without a pre-shared key: any host that reaches this end can open
    /// or replace the session. Dev and test only.
    #[arg(long)]
    insecure: bool,

    /// Local bind addresses (one per path; server requires it, client
    /// defaults to 0.0.0.0:0 per peer)
    #[arg(long, value_delimiter = ',')]
    bind: Vec<SocketAddr>,

    /// Remote peer addresses (one per path, client mode)
    #[arg(long, value_delimiter = ',')]
    peer: Vec<SocketAddr>,

    /// Object size in bytes (client)
    #[arg(long, default_value_t = 1_800_000)]
    bytes: usize,

    /// Number of sequential timed runs (client)
    #[arg(long, default_value_t = 10)]
    runs: u32,

    /// Protocol hint: "realtime", "bulk", "auto"
    #[arg(long)]
    protocol_hint: Option<String>,

    /// Retain-until-acked retention, ρ = 1. Already the bulk/auto default
    /// (every hint rides the window pipeline, ADR-0069); moves Realtime off
    /// its EVICT preset.
    #[arg(long)]
    window_reliable: bool,

    /// Out-of-order object delivery (paper §4.11, the H→∞ corner).
    /// Requires --window-reliable. Decoded symbols are delivered the
    /// instant they decode (any order); the perf server reassembles by
    /// offset and completes on total-decoded — no in-order frontier wait.
    #[arg(long)]
    window_out_of_order: bool,

    /// Fungible frontier (coded-object mode; paper §10).
    /// Requires --window-reliable; implies out-of-order delivery. Emits only
    /// coded (random-linear-combination) symbols over the window — no raw
    /// systematic source — so any K independent coded symbols from any path
    /// reconstruct the K sources and no symbol is a fixed position a slow
    /// path can long-pole. Bulk-object / loose-δ only.
    #[arg(long)]
    window_coded_only: bool,

    /// Generation-based cross-path fungible coding (paper §5.8, stable
    /// anchors). Requires --window-reliable; implies coded-only +
    /// out-of-order delivery. Codes RLC symbols within fixed generations of
    /// RWM_GEN (default 384) source symbols with RWM_PIPELINE (default 2)
    /// generations in flight; each generation decodes out-of-order on any
    /// K_G coded symbols from any path, recovery is generation-level, and
    /// per-seq ARQ is off. Bulk-object only.
    #[arg(long)]
    window_generation_coding: bool,

    /// Systematic + deficit-driven cross-path repair (paper §5.8, ADR-0056 —
    /// the cheaper realization of generation coding, without coded-only's
    /// decode-on-K latency + O(G²) decode). Requires --window-reliable;
    /// implies out-of-order delivery. The raw systematic source rides the
    /// wire as primary (delivered on arrival, zero decode); coded symbols
    /// are windowed repair only — ceil(len·r) proactive per generation of
    /// ~W_mp (RWM_GEN) plus a deficit-driven top-up — so decode is
    /// O(deficit) not O(G). No per-seq ARQ. RWM_GEN_R (default 0.15) tunes
    /// r. Bulk-object only.
    #[arg(long)]
    window_systematic_repair: bool,
}

#[derive(Parser, Debug)]
struct StatusArgs {
    /// Address of the running raptorpath status endpoint
    #[arg(long, default_value = "127.0.0.1:9820")]
    addr: String,

    /// Output raw JSON instead of formatted table
    #[arg(long)]
    json: bool,
}

/// The process entry point: exactly what `#[tokio::main]` expanded to
/// (`Builder::new_multi_thread().enable_all()`, default worker count, the
/// build failure a panic), plus thread names (`rp-w-<n>`) so per-thread CPU
/// is attributable — `raptorpath::runtime_obs`. After the async body returns, and
/// while the workers are still alive, the cumulative `[THR]`/`[LAG]` lines
/// are printed (only when `async_main` armed the observer: `run`/`perf`).
fn main() -> anyhow::Result<()> {
    let rt = raptorpath::runtime_obs::build_runtime().expect("Failed building the Runtime");
    let r = rt.block_on(async_main());
    raptorpath::runtime_obs::emit_run_end();
    r
}

async fn async_main() -> anyhow::Result<()> {
    // rustls 0.23: quinn's dependency graph enables both ring and
    // aws-lc-rs, so provider auto-detection fails at the first TLS config
    // built without an explicit provider (the client panics). Install ring
    // process-wide up front.
    let _ = rustls::crypto::ring::default_provider().install_default();

    // The subscriber (RUST_LOG, else raptorpath=info) lives in the library
    // so the newline-discipline test runs this exact configuration.
    raptorpath::readout::init_tracing();

    let cli = Cli::parse();

    // Resolve the env-gate surface once, up front: a malformed boolean gate
    // (`config::env_flag`) is then a startup error naming the variable
    // rather than a panic at first use mid-transfer.
    if matches!(cli.command, None | Some(Commands::Run(_)) | Some(Commands::Perf(_))) {
        let _ = gates::get();
        // Threading-redesign P0 instrument: the [LAG] probe task and the
        // [THR] metrics handle (measurement only); a no-op unless RWM_RTOBS is set.
        raptorpath::runtime_obs::arm();
    }

    match cli.command.unwrap_or(Commands::Run(RunArgs {
        server: false,
        bind: vec![],
        peer: vec![],
        tun_name: None,
        tun_addr: None,
        target_tail_loss: None,
        max_fec_overhead: None,
        protocol_hint: None,
        profile: None,
        status_addr: None,
        route: vec![],
        dns: None,
        interleave_depth: None,
        pin_cert: None,
        psk_file: None,
        insecure: false,
        quic_idle_timeout: None,
        fec_backend: None,
        inner_feedback_weight: None,
        mp_block_affinity: None,
        window_reliable: false,
    })) {
        Commands::Run(args) => cmd_run(cli.config, args).await,
        Commands::Check => cmd_check(cli.config).await,
        Commands::Status(args) => cmd_status(args).await,
        Commands::Perf(args) => cmd_perf(args).await,
        Commands::Setup => cmd_setup().await,
    }
}

async fn cmd_perf(args: PerfArgs) -> anyhow::Result<()> {
    if args.server == args.client {
        anyhow::bail!("specify exactly one of --server / --client");
    }
    if args.server && args.bind.is_empty() {
        anyhow::bail!("--server requires --bind");
    }
    if args.client && args.peer.is_empty() {
        anyhow::bail!("--client requires --peer");
    }

    // Same resolution path as cmd_run (defaults incl. the dummy
    // tun_addr 10.99.0.1/24 — parsed but never applied to the OS: the
    // injected memory TUN skips device/route/DNS setup entirely).
    let cfg = config::RaptorpathConfig {
        server: if args.server { Some(true) } else { None },
        bind: if args.bind.is_empty() {
            None
        } else {
            Some(args.bind.iter().map(|a| a.to_string()).collect())
        },
        peer: if args.peer.is_empty() {
            None
        } else {
            Some(args.peer.iter().map(|a| a.to_string()).collect())
        },
        protocol_hint: args.protocol_hint,
        psk_file: args.psk_file,
        insecure: args.insecure.then_some(true),
        window_reliable: if args.window_reliable { Some(true) } else { None },
        window_out_of_order: if args.window_out_of_order { Some(true) } else { None },
        window_coded_only: if args.window_coded_only { Some(true) } else { None },
        window_generation_coding: if args.window_generation_coding { Some(true) } else { None },
        window_systematic_repair: if args.window_systematic_repair { Some(true) } else { None },
        ..Default::default()
    };
    // The object corners' retention requirement is checked by
    // `config::resolve` against the RESOLVED ρ (retain is the Bulk/Auto
    // default, so the corners no longer need the flag spelled out there).
    let (mut peer_config, _status_addr) = config::resolve(&cfg)?;

    // Client convenience: one wildcard bind per peer path.
    if !peer_config.is_server && peer_config.bind_addrs.is_empty() {
        peer_config.bind_addrs = peer_config
            .peer_addrs
            .iter()
            .map(|_| "0.0.0.0:0".parse().unwrap())
            .collect();
    }

    info!(?peer_config, "perf configuration");
    // Threading D9 (from archive/thread-p2a 133adb9): the perf generator /
    // sink run as a task on a runtime worker, not on the `block_on` main
    // thread. A wake between them and the engine's tasks is then
    // worker-to-worker (local run queue or one `notify_parked`), never a
    // futex on a thread that has no tokio core — the same hop production
    // TUN's reader/writer tasks have (D10).
    let body = if args.server {
        tokio::spawn(raptorpath::task_obs::timed("perf", perf::server(peer_config)))
    } else {
        tokio::spawn(raptorpath::task_obs::timed("perf", perf::client(peer_config, args.bytes, args.runs)))
    };
    body.await.map_err(|e| anyhow::anyhow!("perf task failed: {e}"))?
}

async fn cmd_run(config_path: Option<PathBuf>, args: RunArgs) -> anyhow::Result<()> {
    // Build config: profile defaults -> TOML file -> CLI args
    let mut base_config = config::RaptorpathConfig::default();

    // Apply profile defaults if specified
    if let Some(ref profile_name) = args.profile {
        let profile: config::Profile = profile_name.parse()?;
        base_config = config::merge(base_config, profile.defaults());
    }

    // Load TOML config if specified
    if let Some(ref path) = config_path {
        let file_config = config::load_config(path)?;
        base_config = config::merge(base_config, file_config);
    }

    // Overlay CLI args
    let cli_overlay = config::RaptorpathConfig {
        server: if args.server { Some(true) } else { None },
        bind: if args.bind.is_empty() {
            None
        } else {
            Some(args.bind.iter().map(|a| a.to_string()).collect())
        },
        peer: if args.peer.is_empty() {
            None
        } else {
            Some(args.peer.iter().map(|a| a.to_string()).collect())
        },
        tun_name: args.tun_name,
        tun_addr: args.tun_addr,
        target_tail_loss: args.target_tail_loss,
        max_fec_overhead: args.max_fec_overhead,
        protocol_hint: args.protocol_hint,
        status_addr: args.status_addr,
        route: if args.route.is_empty() {
            None
        } else {
            Some(args.route)
        },
        dns: args.dns,
        interleave_depth: args.interleave_depth,
        pin_cert: args.pin_cert,
        psk_file: args.psk_file,
        insecure: args.insecure.then_some(true),
        quic_idle_timeout: args.quic_idle_timeout,
        fec_backend: args.fec_backend,
        fec_switch_threshold_low: None,
        fec_switch_threshold_high: None,
        fec_switch_interval: None,
        fec_auto_switch: None,
        enable_pi_feedback: None,
        ge_burst_factor: None,
        realtime_burst_extra: None,
        reorder_timeout_ms: None,
        reorder_max_size: None,
        inner_feedback_weight: args.inner_feedback_weight,
        mp_block_affinity: args.mp_block_affinity,
        window_reliable: if args.window_reliable { Some(true) } else { None },
        // Out-of-order object delivery is a perf/native-object mode only;
        // the run() tunnel path always delivers in order (see cmd_perf).
        window_out_of_order: None,
        // Coded-only (fungible frontier) is likewise a bulk-object mode; the
        // in-order tunnel stream stays systematic.
        window_coded_only: None,
        // Generation coding is a bulk-object mode; tunnel stream stays systematic.
        window_generation_coding: None,
        // Systematic+repair is a bulk-object mode; tunnel stream stays systematic.
        window_systematic_repair: None,
    };
    let final_config = config::tunnel_config(base_config, cli_overlay)?;
    let (peer_config, status_addr) = config::resolve(&final_config)?;

    info!(?peer_config, "resolved configuration");

    // Run preflight checks
    println!("Preflight checks:");
    let checks = preflight::run_checks(&peer_config.bind_addrs, peer_config.is_server, status_addr);
    if preflight::print_and_check(&checks) {
        anyhow::bail!("Preflight checks failed. Fix the issues above and try again.");
    }
    println!();

    net::run(peer_config).await
}

async fn cmd_check(config_path: Option<PathBuf>) -> anyhow::Result<()> {
    let mut base_config = config::RaptorpathConfig::default();
    if let Some(ref path) = config_path {
        let file_config = config::load_config(path)?;
        base_config = config::merge(base_config, file_config);
    }
    // `run` rejects these; `check` must agree.
    config::reject_tunnel_object_modes(&base_config)?;
    let (peer_config, status_addr) = config::resolve(&base_config)?;

    println!("Preflight checks:");
    let checks = preflight::run_checks(&peer_config.bind_addrs, peer_config.is_server, status_addr);
    let has_failure = preflight::print_and_check(&checks);

    if has_failure {
        println!("\nSome checks failed.");
        std::process::exit(1);
    } else {
        println!("\nAll checks passed.");
        Ok(())
    }
}

async fn cmd_status(args: StatusArgs) -> anyhow::Result<()> {
    let addr: SocketAddr = args.addr.parse()
        .map_err(|e| anyhow::anyhow!("invalid status address '{}': {e}", args.addr))?;

    // Simple HTTP GET via raw TCP
    let mut stream = tokio::net::TcpStream::connect(addr).await
        .map_err(|e| anyhow::anyhow!(
            "cannot connect to raptorpath at {addr}: {e}\n\
             Make sure raptorpath is running with --status-addr {addr}"
        ))?;

    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let request = format!("GET /status HTTP/1.1\r\nHost: {addr}\r\nConnection: close\r\n\r\n");
    stream.write_all(request.as_bytes()).await?;

    let mut response = String::new();
    stream.read_to_string(&mut response).await?;

    // Skip HTTP headers (find \r\n\r\n)
    let body = response
        .split("\r\n\r\n")
        .nth(1)
        .unwrap_or(&response);

    if args.json {
        println!("{body}");
        return Ok(());
    }

    // Parse and pretty-print
    let snap: serde_json::Value = serde_json::from_str(body)
        .map_err(|e| anyhow::anyhow!("failed to parse status response: {e}"))?;

    println!("raptorpath status (connected to {addr})\n");

    // Uptime
    if let Some(uptime) = snap.get("uptime_secs").and_then(|v| v.as_f64()) {
        let mins = uptime as u64 / 60;
        let secs = uptime as u64 % 60;
        println!("Uptime: {}m {}s\n", mins, secs);
    }

    // Paths
    if let Some(paths) = snap.get("paths").and_then(|v| v.as_array()) {
        println!("Paths:");
        for p in paths {
            let id = p.get("id").and_then(|v| v.as_u64()).unwrap_or(0);
            let active = p.get("active").and_then(|v| v.as_bool()).unwrap_or(false);
            let state = if active { "active" } else { "inactive" };
            let rtt = p.get("rtt_ms").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let loss = p.get("loss_rate").and_then(|v| v.as_f64()).unwrap_or(0.0) * 100.0;
            let tp = p.get("throughput_mbps").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let cwnd = p.get("cwnd").and_then(|v| v.as_u64()).unwrap_or(0);
            let in_flight = p.get("in_flight").and_then(|v| v.as_u64()).unwrap_or(0);
            let jitter = p.get("jitter_us").and_then(|v| v.as_u64()).unwrap_or(0) as f64 / 1000.0;
            println!(
                "  Path {id:<3} {state:<8}  RTT: {rtt:>6.1}ms  Loss: {loss:>5.1}%  \
                 Jitter: {jitter:>5.1}ms  Throughput: {tp:>7.1} Mbps  cwnd: {cwnd}  in_flight: {in_flight}"
            );
        }
        println!();
    }

    // FEC
    if let Some(fec) = snap.get("fec") {
        let target = fec.get("target_tail_loss").and_then(|v| v.as_f64()).unwrap_or(0.0);
        let actual = fec.get("actual_failure_rate").and_then(|v| v.as_f64()).unwrap_or(0.0);
        let overhead = fec.get("overhead_ratio").and_then(|v| v.as_f64()).unwrap_or(0.0) * 100.0;
        let pi = fec.get("pi_correction").and_then(|v| v.as_f64()).unwrap_or(0.0);
        println!("FEC:");
        println!("  Target tail loss: {target:.1e}  Actual failure rate: {actual:.1e}  Overhead: {overhead:.1}%");
        println!("  PI correction: {pi:+.3}");
        println!();
    }

    // Blocks
    if let Some(blocks) = snap.get("blocks") {
        let enc = blocks.get("encoded").and_then(|v| v.as_u64()).unwrap_or(0);
        let ok = blocks.get("decoded_ok").and_then(|v| v.as_u64()).unwrap_or(0);
        let fail = blocks.get("decoded_fail").and_then(|v| v.as_u64()).unwrap_or(0);
        let pending = blocks.get("pending").and_then(|v| v.as_u64()).unwrap_or(0);
        println!("Blocks:");
        println!("  Encoded: {enc}  Decoded OK: {ok}  Failed: {fail}  Pending: {pending}");
    }

    Ok(())
}

async fn cmd_setup() -> anyhow::Result<()> {
    #[cfg(target_os = "windows")]
    {
        // Check if wintun.dll already exists
        let exe_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(|p| p.to_path_buf()))
            .unwrap_or_else(|| std::path::PathBuf::from("."));
        let dll_path = exe_dir.join("wintun.dll");

        if dll_path.exists() {
            println!("wintun.dll already exists at {}", dll_path.display());
            println!("To reinstall, delete it first and run setup again.");
            return Ok(());
        }

        println!("Downloading wintun from https://www.wintun.net/ ...");

        // Download the wintun zip
        let url = "https://www.wintun.net/builds/wintun-0.14.1.zip";
        let output = tokio::process::Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                &format!(
                    "Invoke-WebRequest -Uri '{}' -OutFile '$env:TEMP\\wintun.zip'",
                    url
                ),
            ])
            .output()
            .await?;

        if !output.status.success() {
            let stderr = String::from_utf8_lossy(&output.stderr);
            anyhow::bail!("Failed to download wintun: {}", stderr.trim());
        }

        println!("Extracting wintun.dll...");

        // Extract the correct architecture DLL
        let arch_dir = if cfg!(target_arch = "x86_64") {
            "wintun\\bin\\amd64\\wintun.dll"
        } else if cfg!(target_arch = "aarch64") {
            "wintun\\bin\\arm64\\wintun.dll"
        } else {
            "wintun\\bin\\x86\\wintun.dll"
        };

        let extract_output = tokio::process::Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                &format!(
                    "Expand-Archive -Path '$env:TEMP\\wintun.zip' -DestinationPath '$env:TEMP\\wintun_extract' -Force; \
                     Copy-Item \"$env:TEMP\\wintun_extract\\{}\" -Destination '{}'",
                    arch_dir,
                    dll_path.display()
                ),
            ])
            .output()
            .await?;

        if !extract_output.status.success() {
            let stderr = String::from_utf8_lossy(&extract_output.stderr);
            anyhow::bail!("Failed to extract wintun.dll: {}", stderr.trim());
        }

        // Cleanup temp files
        let _ = tokio::process::Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                "Remove-Item '$env:TEMP\\wintun.zip' -Force -ErrorAction SilentlyContinue; \
                 Remove-Item '$env:TEMP\\wintun_extract' -Recurse -Force -ErrorAction SilentlyContinue",
            ])
            .output()
            .await;

        println!("wintun.dll installed at {}", dll_path.display());
        println!("Setup complete.");
        Ok(())
    }

    #[cfg(target_os = "linux")]
    {
        println!("No additional setup needed on Linux.");
        println!("Make sure the TUN kernel module is loaded: sudo modprobe tun");
        println!("Run raptorpath with: sudo raptorpath run ...");
        Ok(())
    }

    #[cfg(not(any(target_os = "windows", target_os = "linux")))]
    {
        println!("Setup not implemented for this platform.");
        Ok(())
    }
}
