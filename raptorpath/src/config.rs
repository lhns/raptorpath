//! Configuration: TOML file loading, profile presets, CLI overlay.

use crate::control::fec_rate::ProtocolHint;
use crate::fec::FecBackend;
use crate::net::PeerConfig;
use serde::{Deserialize, Serialize};
use std::net::SocketAddr;
use std::path::Path;

/// `rate_limit_mbit`: `20` or `[20, 10]`.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(untagged)]
pub enum RateLimitCfg {
    One(f64),
    Many(Vec<f64>),
}

/// TOML-serializable configuration.
#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct RaptorpathConfig {
    pub server: Option<bool>,
    pub bind: Option<Vec<String>>,
    pub peer: Option<Vec<String>>,
    pub tun_name: Option<String>,
    pub tun_addr: Option<String>,
    pub target_tail_loss: Option<f64>,
    pub max_fec_overhead: Option<f64>,
    pub protocol_hint: Option<String>,
    pub status_addr: Option<String>,
    /// Additional routes to add through the tunnel (CIDR notation)
    pub route: Option<Vec<String>>,
    /// DNS server to configure on the tunnel interface
    pub dns: Option<String>,
    /// Removed with the block pipeline (ADR-0069). Still parsed so an old
    /// config fails with a clear error instead of an unknown-field error;
    /// setting it is a startup error.
    pub interleave_depth: Option<u32>,
    /// Path to the pre-shared key file both ends hold (ADR-0088): 64 hex digits, e.g. from
    /// `openssl rand -hex 32`. A peer that cannot prove the key is refused. Required unless `insecure`.
    pub psk_file: Option<String>,
    /// Run without a pre-shared key: any host that reaches this end can open or replace the session. Never
    /// together with `psk_file`; with neither, the config is refused.
    pub insecure: Option<bool>,
    /// This end's QUIC idle timeout in seconds (default 30, quinn's own).
    /// Set on the transport config of every path; quinn closes a connection
    /// at the minimum of the two ends' values. On the client it is also
    /// T_end, the silence after which the session ends (ADR-0085 item 8).
    pub quic_idle_timeout: Option<u64>,
    /// Entrance rate limit, inner IP Mbit/s: a number (the tunnel's total) or a list with one number per path
    /// (by bind order, summed over the live paths). Unset: no rate stage, only the flow queues. Set it to about
    /// 90 % of the tunnel's measured speed; it costs that much under a full download.
    pub rate_limit_mbit: Option<RateLimitCfg>,
    /// FEC backend: "rlc" (the default and the only one). The block-only
    /// "raptorq" and "rs" were removed with the block pipeline (ADR-0069);
    /// naming them is a startup error.
    pub fec_backend: Option<String>,
    /// Deprecated (parsed, warned, ignored). The codec is chosen once at
    /// startup (per config/hint) and never changes mid-stream: a switch
    /// would strand every in-flight symbol of the old code (no cross-code
    /// algebra, paper §5.10).
    pub fec_switch_threshold_low: Option<f64>,
    /// Deprecated (parsed, warned, ignored) — see fec_switch_threshold_low.
    pub fec_switch_threshold_high: Option<f64>,
    /// Deprecated (parsed, warned, ignored) — see fec_switch_threshold_low.
    pub fec_switch_interval: Option<u64>,
    /// Deprecated (parsed, warned, ignored) — see fec_switch_threshold_low.
    pub fec_auto_switch: Option<bool>,
    /// Run the sliding-window pipeline with the retain-until-acked policy
    /// for this stream (paper §5.1). Retention is the
    /// ARQ layer's contract: sent source bytes are retained in a store
    /// until the peer acks them (removal by ack only), aged SACK-confirmed
    /// holes are recovered by targeted retransmits from the store, and a
    /// full store becomes TUN-read backpressure — never data loss. The
    /// coding window keeps sliding freely (it is only the FEC horizon).
    /// The receiver holds delivery at holes until they are recovered
    /// (NACK/repair), never force-delivering past them. This is the
    /// retention contract ρ — an independent dial, never a pipeline
    /// selector: every hint rides the one window pipeline (ADR-0069).
    /// Default: the named point's ρ preset — true (ρ = 1) at Bulk/Auto,
    /// false (EVICT, ρ < 1) at Realtime (correct for its δ).
    pub window_reliable: Option<bool>,
    /// Enable PI feedback loop in FEC rate controller (default: true)
    pub enable_pi_feedback: Option<bool>,
    /// Reorder buffer timeout in ms; 0 = disabled (default: 20)
    pub reorder_timeout_ms: Option<u64>,
    /// Reorder buffer max capacity (default: 500)
    pub reorder_max_size: Option<usize>,
    /// Inner-feedback weight in [0,1] (paper §4.4): mid-stream repair
    /// floor for payloads whose delivery latency feeds back into their own
    /// throughput (TCP-in-tunnel). Default 0.0 (measured neutral at c2,
    /// regressive at c3); set 1.0 to enable the floor.
    pub inner_feedback_weight: Option<f64>,
    /// Removed with the block pipeline (ADR-0069): block-granular multipath
    /// affinity had no window-path user. Still parsed so an old config fails
    /// with a clear error; setting it is a startup error.
    pub mp_block_affinity: Option<bool>,
    /// Out-of-order object delivery on the reliable sliding window (the
    /// H → ∞ corner, paper §4.11). When set (object/perf path only,
    /// requires `window_reliable`), the receiver hands each decoded source
    /// symbol to the consumer the instant it decodes — in any order — and
    /// the sender's retention backpressure is relaxed so a stalled in-order
    /// frontier no longer throttles the fast path. The native object API
    /// reassembles by offset and completes on total-decoded, so no in-order
    /// frontier is needed. Default false: the TCP-in-tunnel path keeps its
    /// in-order delivery contract (a live inner stream does need the
    /// frontier). Not a codec/rate change — just the delivery latency
    /// budget H raised to ∞ for a bounded object.
    pub window_out_of_order: Option<bool>,
    /// The order hold H in seconds (ADR-0097, paper §3.8.1): how long a
    /// flow's later packets wait behind a gap in that same flow before they
    /// are released anyway; the gap packet is still delivered when it comes.
    /// 0 = release on arrival, `inf` = strict order within each flow. Read
    /// by this end's receiver only. Default: the hint's named point
    /// (`ProtocolHint::named_point`). NaN or negative is a startup error.
    pub order_hold_s: Option<f64>,
    /// The delivery price λ (ADR-0098, paper §3.9): the value of 1 % more
    /// delivered share in % of throughput. A resend is given up when U says
    /// it is worth less than the loss; `inf` (the default at every named
    /// point) never gives up. Read by this end's sender only. Default: the
    /// hint's named point. NaN or negative is a startup error.
    pub delivery_price: Option<f64>,
    /// Removed with the generation stack (the owner's ruling after the
    /// systematic-repair screen: it lost to the plain window at 9 of 9 cells;
    /// code kept at tag `archive/generation-seat`). Still parsed so an old
    /// config fails with a clear error; setting it is a startup error.
    pub window_coded_only: Option<bool>,
    /// Removed with the generation stack — see `window_coded_only`.
    pub window_generation_coding: Option<bool>,
    /// Removed with the generation stack — see `window_coded_only`.
    pub window_systematic_repair: Option<bool>,
}

/// Named configuration profiles with sensible defaults.
#[derive(Debug, Clone, Copy)]
pub enum Profile {
    /// Home network: WiFi + LTE, moderate loss, latency-sensitive
    Home,
    /// Datacenter: low loss, high throughput, stricter tail loss target
    Datacenter,
}

impl Profile {
    pub fn defaults(&self) -> RaptorpathConfig {
        match self {
            Profile::Home => RaptorpathConfig {
                target_tail_loss: Some(1e-4),
                max_fec_overhead: Some(0.3),
                protocol_hint: Some("auto".to_string()),
                ..Default::default()
            },
            Profile::Datacenter => RaptorpathConfig {
                target_tail_loss: Some(1e-6),
                max_fec_overhead: Some(0.5),
                protocol_hint: Some("bulk".to_string()),
                ..Default::default()
            },
        }
    }
}

impl std::str::FromStr for Profile {
    type Err = anyhow::Error;
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        match s.to_lowercase().as_str() {
            "home" => Ok(Profile::Home),
            "datacenter" | "dc" => Ok(Profile::Datacenter),
            other => anyhow::bail!("unknown profile '{other}'. Available: home, datacenter"),
        }
    }
}

/// Load config from TOML file.
pub fn load_config(path: &Path) -> anyhow::Result<RaptorpathConfig> {
    let content = std::fs::read_to_string(path)
        .map_err(|e| anyhow::anyhow!("failed to read config file '{}': {e}", path.display()))?;
    // An unknown key is ignored, so a key that was removed must be refused by name: a config that still
    // names a removed security option would look pinned, and one that names a dead tuning knob would look tuned.
    if let Ok(table) = content.parse::<toml::Table>() {
        if table.contains_key("pin_cert") {
            anyhow::bail!("config file '{}': pin_cert was removed (ADR-0088): the peers authenticate with psk_file", path.display());
        }
        for key in ["ge_burst_factor", "realtime_burst_extra"] {
            if table.contains_key(key) {
                anyhow::bail!("config file '{}': {key} was removed: it never had a reader; delete the line", path.display());
            }
        }
    }
    let config: RaptorpathConfig = toml::from_str(&content)
        .map_err(|e| anyhow::anyhow!("failed to parse config file '{}': {e}", path.display()))?;
    Ok(config)
}

/// Merge two configs: `overlay` values take precedence over `base`.
pub fn merge(base: RaptorpathConfig, overlay: RaptorpathConfig) -> RaptorpathConfig {
    RaptorpathConfig {
        server: overlay.server.or(base.server),
        bind: overlay.bind.or(base.bind),
        peer: overlay.peer.or(base.peer),
        tun_name: overlay.tun_name.or(base.tun_name),
        tun_addr: overlay.tun_addr.or(base.tun_addr),
        target_tail_loss: overlay.target_tail_loss.or(base.target_tail_loss),
        max_fec_overhead: overlay.max_fec_overhead.or(base.max_fec_overhead),
        protocol_hint: overlay.protocol_hint.or(base.protocol_hint),
        status_addr: overlay.status_addr.or(base.status_addr),
        route: overlay.route.or(base.route),
        dns: overlay.dns.or(base.dns),
        interleave_depth: overlay.interleave_depth.or(base.interleave_depth),
        psk_file: overlay.psk_file.or(base.psk_file),
        insecure: overlay.insecure.or(base.insecure),
        quic_idle_timeout: overlay.quic_idle_timeout.or(base.quic_idle_timeout),
        rate_limit_mbit: overlay.rate_limit_mbit.or(base.rate_limit_mbit),
        fec_backend: overlay.fec_backend.or(base.fec_backend),
        fec_switch_threshold_low: overlay.fec_switch_threshold_low.or(base.fec_switch_threshold_low),
        fec_switch_threshold_high: overlay.fec_switch_threshold_high.or(base.fec_switch_threshold_high),
        fec_switch_interval: overlay.fec_switch_interval.or(base.fec_switch_interval),
        fec_auto_switch: overlay.fec_auto_switch.or(base.fec_auto_switch),
        window_reliable: overlay.window_reliable.or(base.window_reliable),
        enable_pi_feedback: overlay.enable_pi_feedback.or(base.enable_pi_feedback),
        reorder_timeout_ms: overlay.reorder_timeout_ms.or(base.reorder_timeout_ms),
        reorder_max_size: overlay.reorder_max_size.or(base.reorder_max_size),
        inner_feedback_weight: overlay.inner_feedback_weight.or(base.inner_feedback_weight),
        mp_block_affinity: overlay.mp_block_affinity.or(base.mp_block_affinity),
        window_out_of_order: overlay.window_out_of_order.or(base.window_out_of_order),
        order_hold_s: overlay.order_hold_s.or(base.order_hold_s),
        delivery_price: overlay.delivery_price.or(base.delivery_price),
        window_coded_only: overlay.window_coded_only.or(base.window_coded_only),
        window_generation_coding: overlay
            .window_generation_coding
            .or(base.window_generation_coding),
        window_systematic_repair: overlay
            .window_systematic_repair
            .or(base.window_systematic_repair),
    }
}

/// Resolve the `perf` config: the TOML file (if any) under the CLI overlay, the same order as `run`
/// without profiles. The role comes from `--server` / `--client` only: a file's `server` key never flips
/// it. `bind` and `peer` come from the CLI or, failing that, the file. The tunnel-only keys (`tun_*`,
/// `route`, `dns`, `status_addr`) are read but have no effect: perf runs on an in-memory TUN.
pub fn perf_config(
    file: Option<RaptorpathConfig>,
    mut cli_overlay: RaptorpathConfig,
    server: bool,
) -> anyhow::Result<RaptorpathConfig> {
    cli_overlay.server = Some(server);
    let cfg = merge(file.unwrap_or_default(), cli_overlay);
    if server && cfg.bind.as_ref().is_none_or(|b| b.is_empty()) {
        anyhow::bail!("--server requires --bind (or `bind` in the config file)");
    }
    if !server && cfg.peer.as_ref().is_none_or(|p| p.is_empty()) {
        anyhow::bail!("--client requires --peer (or `peer` in the config file)");
    }
    Ok(cfg)
}

/// The object-delivery modes the TCP tunnel can never use: an inner TCP needs
/// its own segments in order (order is kept per inner flow, ADR-0096, within its order hold H, ADR-0097). A config file (which `merge` lets survive the CLI
/// overlay) must not enable it. (The three generation-stack modes are removed
/// keys, refused by [`resolve`] whatever the entry point.)
pub fn reject_tunnel_object_modes(config: &RaptorpathConfig) -> anyhow::Result<()> {
    for (set, flag) in [(config.window_out_of_order, "window_out_of_order")] {
        if set == Some(true) {
            anyhow::bail!(
                "{flag} is a perf/native-object mode; the tunnel orders each inner flow by its order hold (order_hold_s): remove it from the config file"
            );
        }
    }
    Ok(())
}

/// Resolve the TCP tunnel's config: `base` (profile + TOML file) overlaid
/// with the CLI. The object mode in `base` is an error; it is pinned false.
pub fn tunnel_config(
    base: RaptorpathConfig,
    mut cli_overlay: RaptorpathConfig,
) -> anyhow::Result<RaptorpathConfig> {
    reject_tunnel_object_modes(&base)?;
    cli_overlay.window_out_of_order = Some(false);
    Ok(merge(base, cli_overlay))
}

/// Printed once at startup when ρ < 1 is set (ADR-0090).
pub const PARTIAL_DELIVERY_WARNING: &str = "config: partial delivery (window_reliable = false, \
    rho < 1) is experimental in 0.1 and may stall: a lost packet can be neither resent nor \
    dropped, a lost final packet is never resolved, and peers with different retention \
    settings stall (docs/known-limits.md)";

/// Convert resolved config into PeerConfig + optional status address.
pub fn resolve(config: &RaptorpathConfig) -> anyhow::Result<(PeerConfig, Option<SocketAddr>)> {
    let bind_addrs: Vec<SocketAddr> = config
        .bind
        .as_ref()
        .unwrap_or(&vec![])
        .iter()
        .map(|s| s.parse())
        .collect::<Result<_, _>>()
        .map_err(|e| anyhow::anyhow!("invalid bind address: {e}"))?;

    let peer_addrs: Vec<SocketAddr> = config
        .peer
        .as_ref()
        .unwrap_or(&vec![])
        .iter()
        .map(|s| s.parse())
        .collect::<Result<_, _>>()
        .map_err(|e| anyhow::anyhow!("invalid peer address: {e}"))?;

    let protocol_hint: ProtocolHint = config
        .protocol_hint
        .as_deref()
        .unwrap_or("auto")
        .parse()?;

    let status_addr: Option<SocketAddr> = config
        .status_addr
        .as_ref()
        .map(|s| s.parse())
        .transpose()
        .map_err(|e| anyhow::anyhow!("invalid status address: {e}"))?;

    let dns: Option<std::net::IpAddr> = config
        .dns
        .as_ref()
        .map(|s| s.parse())
        .transpose()
        .map_err(|e| anyhow::anyhow!("invalid DNS address: {e}"))?;

    // ADR-0069: the block pipeline is deleted, so every setting that only
    // it read is a startup error naming the ADR — never a silent re-route.
    const BLOCK_REMOVED: &str = "the block pipeline was removed (ADR-0069): every hint \
        rides the window pipeline on the RLC codec";
    if let Some(d) = config.interleave_depth {
        anyhow::bail!(
            "interleave_depth = {d}: {BLOCK_REMOVED}; block interleaving has no \
             window-path meaning — remove the setting"
        );
    }
    if let Some(a) = config.mp_block_affinity {
        anyhow::bail!(
            "mp_block_affinity = {a}: {BLOCK_REMOVED}; block-granular path affinity has \
             no window-path meaning — remove the setting"
        );
    }

    // The generation stack (coded-only window, generation coding, systematic
    // repair) is deleted: a startup error naming the removal, never a silent
    // fall-back to the plain window.
    const GEN_REMOVED: &str = "the generation stack was removed (systematic repair lost to the \
        plain window at 9 of 9 cells in the systematic-repair screen; code kept at tag \
        archive/generation-seat): every reliable transfer rides the plain window";
    for (set, key) in [
        (config.window_coded_only, "window_coded_only"),
        (config.window_generation_coding, "window_generation_coding"),
        (config.window_systematic_repair, "window_systematic_repair"),
    ] {
        if let Some(v) = set {
            anyhow::bail!("{key} = {v}: {GEN_REMOVED}; remove the setting");
        }
    }

    let fec_backend = match config.fec_backend.as_deref() {
        Some("rlc") | None => FecBackend::Rlc,
        Some(b @ ("raptorq" | "rs" | "reed-solomon")) => {
            anyhow::bail!("fec_backend '{b}' is block-only: {BLOCK_REMOVED}. Available: rlc")
        }
        // The streaming machine is gone; the unified span machine
        // (ADR-0064) replaces it.
        Some("streaming") => anyhow::bail!(
            "fec_backend 'streaming' was removed: the streaming two-layer machine \
             was retired in favour of the unified span machine (ADR-0064). \
             Realtime rides the unified RLC span machine Available: rlc"
        ),
        Some(other) => anyhow::bail!("unknown fec_backend '{other}'. Available: rlc"),
    };

    // The retention contract ρ. Every preset names ρ = 1 (retain until
    // acked, ADR-0090); the hint does not read here. `window_reliable = false`
    // sets the ρ < 1 dial at any hint: experimental in 0.1, so it warns once.
    // ρ never selects a pipeline: there is one.
    let window_reliable = config
        .window_reliable
        .inspect(|full| {
            if !*full {
                tracing::warn!("{PARTIAL_DELIVERY_WARNING}");
            }
        })
        .unwrap_or(true);
    // The object-delivery corners presuppose retention (the reliable store is
    // the backstop for every hole they leave behind).
    for (set, flag) in [(config.window_out_of_order, "window_out_of_order")] {
        if set == Some(true) && !window_reliable {
            anyhow::bail!(
                "{flag} requires retain-until-acked retention (window_reliable: the \
                 default at every preset; remove `window_reliable = false`)"
            );
        }
    }

    // The codec is pinned at startup (paper §5.10). The old auto-switch
    // knobs are still parsed so existing
    // configs keep loading, but they are ignored — warn when set.
    if config.fec_auto_switch == Some(true) {
        tracing::warn!(
            "config: fec_auto_switch is deprecated and ignored — mid-stream FEC \
             backend switching was removed (codec is pinned at startup; paper §5.10)"
        );
    }
    if config.fec_switch_threshold_low.is_some()
        || config.fec_switch_threshold_high.is_some()
        || config.fec_switch_interval.is_some()
    {
        tracing::warn!(
            "config: fec_switch_threshold_low/high and fec_switch_interval are \
             deprecated and ignored — mid-stream FEC backend switching was removed \
             (paper §5.10)"
        );
    }

    // The order hold H (ADR-0097): a declared number on [0, ∞]; unset, the
    // hint's named point. `!(h >= 0)` refuses NaN as well as negatives.
    let order_hold_s = config.order_hold_s.unwrap_or(protocol_hint.named_point().order_hold_s);
    if !(order_hold_s >= 0.0) {
        anyhow::bail!("order_hold_s = {order_hold_s}: the order hold is seconds on [0, inf]");
    }

    // The delivery price λ (ADR-0098): a declared number on [0, ∞]; unset, the
    // hint's named point. `!(λ >= 0)` refuses NaN as well as negatives.
    let delivery_price = config.delivery_price.unwrap_or(protocol_hint.named_point().delivery_price);
    if !(delivery_price >= 0.0) {
        anyhow::bail!("delivery_price = {delivery_price}: the delivery price is unitless on [0, inf]");
    }

    let quic_idle_timeout = match config.quic_idle_timeout {
        None => crate::transport::QUIC_IDLE_TIMEOUT,
        Some(0) => anyhow::bail!("quic_idle_timeout must be at least 1 second"),
        // quinn's idle timeout is a VarInt of milliseconds (< 2^62).
        Some(s) if s > (1 << 40) => anyhow::bail!("quic_idle_timeout {s} s is out of range"),
        Some(s) => std::time::Duration::from_secs(s),
    };

    let rate_limit = match &config.rate_limit_mbit {
        None => None,
        Some(RateLimitCfg::One(x)) => Some(crate::tun::RateLimit::from_values(vec![*x], true)?),
        Some(RateLimitCfg::Many(v)) => {
            if v.len() != bind_addrs.len() {
                anyhow::bail!("rate_limit_mbit lists {} numbers for {} paths: give one per path, or a single number", v.len(), bind_addrs.len());
            }
            Some(crate::tun::RateLimit::from_values(v.clone(), false)?)
        }
    };

    // Fail closed (ADR-0088): a key, or an explicit `insecure`, never a silent default.
    let psk = match (&config.psk_file, config.insecure.unwrap_or(false)) {
        (Some(_), true) => anyhow::bail!("psk_file and insecure are both set: choose one"),
        (Some(path), false) => crate::transport::session::Psk::load(Path::new(path))?,
        (None, true) => crate::transport::session::Psk::insecure(),
        (None, false) => anyhow::bail!(
            "no pre-shared key: set psk_file (--psk-file; 64 hex digits, e.g. `openssl rand -hex 32`) on both \
             ends, or pass --insecure to run unauthenticated"
        ),
    };

    let peer_config = PeerConfig {
        bind_addrs,
        peer_addrs,
        tun_name: config.tun_name.clone().unwrap_or_else(|| "rpath0".into()),
        tun_addr: config.tun_addr.clone().unwrap_or_else(|| "10.99.0.1/24".into()),
        target_tail_loss: config.target_tail_loss.unwrap_or(1e-5),
        max_fec_overhead: config.max_fec_overhead.unwrap_or(0.5),
        protocol_hint,
        is_server: config.server.unwrap_or(false),
        status_addr,
        routes: config.route.clone().unwrap_or_default(),
        dns,
        psk,
        quic_idle_timeout,
        rate_limit,
        fec_backend,
        window_reliable,
        enable_pi_feedback: config.enable_pi_feedback.unwrap_or(true),
        reorder_timeout_ms: config.reorder_timeout_ms.unwrap_or(20),
        reorder_max_size: config.reorder_max_size.unwrap_or(500),
        // Mid-stream repair floor for inner-feedback payloads
        // (TCP-in-tunnel), paper §4.4. Default 0.0: the inner flow absorbs
        // the residual ARQ stalls, and the floor's repair volume displaces
        // source symbols inside the same inner-limited closed loop. The
        // knob is kept for payload semantics that measure differently.
        inner_feedback_weight: config
            .inner_feedback_weight
            .unwrap_or(0.0)
            .clamp(0.0, 1.0),
        // Out-of-order object delivery (H→∞). Default false —
        // set only by the perf/native-object path (which is bounded and
        // reassembles by offset). The run() tunnel path keeps order per inner flow.
        window_out_of_order: config.window_out_of_order.unwrap_or(false),
        order_hold_s,
        delivery_price,
    };

    Ok((peer_config, status_addr))
}

/// The boolean dialect for every env gate (trimmed, case-insensitive):
/// `1`/`true`/`on`/`yes` → on; `0`/`false`/`off`/`no`/empty → off; anything
/// else → `None`.
pub fn parse_bool(v: &str) -> Option<bool> {
    match v.trim().to_ascii_lowercase().as_str() {
        "1" | "true" | "on" | "yes" => Some(true),
        "" | "0" | "false" | "off" | "no" => Some(false),
        _ => None,
    }
}

/// Boolean `RWM_*` env gate parser — the one way to read an on/off gate.
///
///   - unset → `default` (shipped default preserved)
///   - set → [`parse_bool`]; an unrecognised value (a typo such as `of`, or
///     a number) is a hard error naming the variable, never a silent on or
///     off. The engine resolves its gates at startup (`RuntimeGates::resolve`
///     from `main`), so the error surfaces before any transfer.
///
/// Numeric-value knobs (e.g. `RWM_STORE=..`) do not use
/// this — they parse their value, and 0 may be a legitimate value there.
pub fn env_flag(name: &str, default: bool) -> bool {
    match std::env::var(name) {
        Err(_) => default,
        Ok(v) => parse_bool(&v).unwrap_or_else(|| {
            panic!(
                "invalid boolean {v:?} for env gate {name}: expected one of \
                 1/0/true/false/on/off/yes/no (case-insensitive)"
            )
        }),
    }
}

#[cfg(test)]
mod env_flag_tests {
    use super::env_flag;

    // Each test uses unique var names so parallel test threads never race.

    #[test]
    fn unset_returns_the_default() {
        std::env::remove_var("RWM_TEST_EF_UNSET");
        assert!(!env_flag("RWM_TEST_EF_UNSET", false));
        assert!(env_flag("RWM_TEST_EF_UNSET", true));
    }

    #[test]
    fn zero_false_and_empty_are_off_even_when_default_on() {
        for (var, val) in [
            ("RWM_TEST_EF_ZERO", "0"),
            ("RWM_TEST_EF_FALSE", "false"),
            ("RWM_TEST_EF_FALSE_UC", "FALSE"),
            ("RWM_TEST_EF_FALSE_MC", "False"),
            ("RWM_TEST_EF_EMPTY", ""),
            ("RWM_TEST_EF_WS", "  0  "),
        ] {
            std::env::set_var(var, val);
            assert!(!env_flag(var, false), "{var}={val:?} must be OFF");
            assert!(!env_flag(var, true), "{var}={val:?} must be OFF");
            std::env::remove_var(var);
        }
    }

    #[test]
    fn off_and_no_are_off_on_and_yes_are_on_case_insensitive() {
        for (var, val, want) in [
            ("RWM_TEST_EF_OFF", "off", false),
            ("RWM_TEST_EF_OFF_UC", "OFF", false),
            ("RWM_TEST_EF_NO", "no", false),
            ("RWM_TEST_EF_NO_MC", "No", false),
            ("RWM_TEST_EF_ON", "on", true),
            ("RWM_TEST_EF_YES_UC", "YES", true),
            ("RWM_TEST_EF_TRUE_WS", " true ", true),
        ] {
            std::env::set_var(var, val);
            assert_eq!(env_flag(var, !want), want, "{var}={val:?}");
            std::env::remove_var(var);
        }
    }

    #[test]
    #[should_panic(expected = "RWM_TEST_EF_GARBAGE")]
    fn an_unrecognised_boolean_is_an_error_naming_the_variable() {
        std::env::set_var("RWM_TEST_EF_GARBAGE", "of");
        let _ = env_flag("RWM_TEST_EF_GARBAGE", false);
    }

    #[test]
    #[should_panic(expected = "RWM_TEST_EF_NUMBER")]
    fn a_number_is_not_a_boolean() {
        std::env::set_var("RWM_TEST_EF_NUMBER", "16");
        let _ = env_flag("RWM_TEST_EF_NUMBER", false);
    }

    #[test]
    fn one_true_and_yes_are_on_even_when_default_off() {
        for (var, val) in [
            ("RWM_TEST_EF_ONE", "1"),
            ("RWM_TEST_EF_TRUE", "true"),
            ("RWM_TEST_EF_YES", "yes"),
        ] {
            std::env::set_var(var, val);
            assert!(env_flag(var, false), "{var}={val:?} must be ON");
            assert!(env_flag(var, true), "{var}={val:?} must be ON");
            std::env::remove_var(var);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_profile_defaults() {
        let home = Profile::Home.defaults();
        assert_eq!(home.target_tail_loss, Some(1e-4));
        assert_eq!(home.max_fec_overhead, Some(0.3));

        let dc = Profile::Datacenter.defaults();
        assert_eq!(dc.target_tail_loss, Some(1e-6));
        assert_eq!(dc.max_fec_overhead, Some(0.5));
    }

    #[test]
    fn test_merge_overlay_wins() {
        let base = RaptorpathConfig {
            insecure: Some(true),
            tun_name: Some("base".into()),
            target_tail_loss: Some(1e-5),
            ..Default::default()
        };
        let overlay = RaptorpathConfig {
            insecure: Some(true),
            tun_name: Some("overlay".into()),
            ..Default::default()
        };
        let merged = merge(base, overlay);
        assert_eq!(merged.tun_name.as_deref(), Some("overlay"));
        assert_eq!(merged.target_tail_loss, Some(1e-5)); // from base
    }

    #[test]
    fn test_parse_profile() {
        assert!(matches!("home".parse::<Profile>().unwrap(), Profile::Home));
        assert!(matches!("datacenter".parse::<Profile>().unwrap(), Profile::Datacenter));
        assert!(matches!("dc".parse::<Profile>().unwrap(), Profile::Datacenter));
        assert!("unknown".parse::<Profile>().is_err());
    }

    #[test]
    fn test_toml_roundtrip() {
        let config = RaptorpathConfig {
            insecure: Some(true),
            server: Some(true),
            bind: Some(vec!["0.0.0.0:4433".into()]),
            peer: Some(vec!["1.2.3.4:4433".into()]),
            tun_name: Some("rpath0".into()),
            tun_addr: Some("10.99.0.1/24".into()),
            target_tail_loss: Some(1e-5),
            max_fec_overhead: Some(0.5),
            protocol_hint: Some("auto".into()),
            status_addr: Some("127.0.0.1:9820".into()),
            route: Some(vec!["192.168.50.0/24".into()]),
            dns: Some("10.99.0.1".into()),
            interleave_depth: None,
            psk_file: None,
            quic_idle_timeout: Some(120),
            rate_limit_mbit: None,
            fec_backend: Some("rlc".into()),
            fec_switch_threshold_low: Some(0.01),
            fec_switch_threshold_high: Some(0.10),
            fec_switch_interval: Some(5),
            fec_auto_switch: Some(true),
            window_reliable: Some(false),
            enable_pi_feedback: Some(false),
            reorder_timeout_ms: Some(0),
            reorder_max_size: Some(200),
            inner_feedback_weight: Some(0.0),
            mp_block_affinity: None,
            window_out_of_order: Some(false),
            order_hold_s: Some(0.25),
            delivery_price: Some(61.5),
            window_coded_only: Some(false),
            window_generation_coding: Some(false),
            window_systematic_repair: Some(false),
        };
        let toml_str = toml::to_string(&config).unwrap();
        let parsed: RaptorpathConfig = toml::from_str(&toml_str).unwrap();
        assert_eq!(parsed.server, Some(true));
        assert_eq!(parsed.tun_name.as_deref(), Some("rpath0"));
        assert_eq!(parsed.quic_idle_timeout, Some(120));
        assert_eq!(parsed.fec_backend.as_deref(), Some("rlc"));
        assert_eq!(parsed.fec_switch_threshold_low, Some(0.01));
        assert_eq!(parsed.fec_auto_switch, Some(true));
        assert_eq!(parsed.enable_pi_feedback, Some(false));
        assert_eq!(parsed.reorder_timeout_ms, Some(0));
        assert_eq!(parsed.reorder_max_size, Some(200));
        assert_eq!(parsed.inner_feedback_weight, Some(0.0));
        assert_eq!(parsed.order_hold_s, Some(0.25));
        assert_eq!(parsed.delivery_price, Some(61.5));
    }

    #[test]
    fn test_inner_feedback_weight_defaults() {
        // Default off (paper §4.4: measured completion-neutral at c2 and
        // regressive at c3).
        let bulk = RaptorpathConfig {
            insecure: Some(true),
            protocol_hint: Some("bulk".into()),
            ..Default::default()
        };
        let (pc, _) = resolve(&bulk).unwrap();
        assert_eq!(pc.inner_feedback_weight, 0.0);
        // Explicit opt-in wins.
        let opt_in = RaptorpathConfig {
            insecure: Some(true),
            protocol_hint: Some("bulk".into()),
            inner_feedback_weight: Some(1.0),
            ..Default::default()
        };
        let (pc, _) = resolve(&opt_in).unwrap();
        assert_eq!(pc.inner_feedback_weight, 1.0);
        // Out-of-range values clamp.
        let clamped = RaptorpathConfig {
            insecure: Some(true),
            inner_feedback_weight: Some(3.0),
            ..Default::default()
        };
        let (pc, _) = resolve(&clamped).unwrap();
        assert_eq!(pc.inner_feedback_weight, 1.0);
    }

    /// ADR-0097: H is the hint's named point unless set; an explicit value wins at every hint; `inf` parses
    /// from TOML; NaN and negatives are refused.
    #[test]
    fn test_order_hold_is_the_named_point_and_an_independent_dial() {
        for (h, want) in [("bulk", f64::INFINITY), ("auto", f64::INFINITY), ("realtime", 0.0)] {
            let cfg = RaptorpathConfig { insecure: Some(true), protocol_hint: Some(h.into()), ..Default::default() };
            assert_eq!(resolve(&cfg).unwrap().0.order_hold_s, want, "{h}");
        }
        for h in ["bulk", "auto", "realtime"] {
            for v in [0.0, 0.02, 1.5, f64::INFINITY] {
                let cfg = RaptorpathConfig {
                    insecure: Some(true),
                    protocol_hint: Some(h.into()),
                    order_hold_s: Some(v),
                    ..Default::default()
                };
                assert_eq!(resolve(&cfg).unwrap().0.order_hold_s, v, "{h} explicit {v}");
            }
        }
        let toml_cfg: RaptorpathConfig = toml::from_str("insecure = true\norder_hold_s = inf\n").unwrap();
        assert_eq!(resolve(&toml_cfg).unwrap().0.order_hold_s, f64::INFINITY);
        let toml_cfg: RaptorpathConfig = toml::from_str("insecure = true\norder_hold_s = 0.0\n").unwrap();
        assert_eq!(resolve(&toml_cfg).unwrap().0.order_hold_s, 0.0);
        for bad in [f64::NAN, -0.001, f64::NEG_INFINITY] {
            let cfg = RaptorpathConfig { insecure: Some(true), order_hold_s: Some(bad), ..Default::default() };
            let e = resolve(&cfg).unwrap_err().to_string();
            assert!(e.contains("order_hold_s"), "{bad}: {e}");
        }
        // The overlay wins over the file, as for every key.
        let base = RaptorpathConfig { order_hold_s: Some(0.0), ..Default::default() };
        let over = RaptorpathConfig { order_hold_s: Some(f64::INFINITY), ..Default::default() };
        assert_eq!(merge(base, over).order_hold_s, Some(f64::INFINITY));
    }

    /// ADR-0098: λ is the hint's named point (inf at every point) unless set; an explicit value wins at every
    /// hint; `inf` parses from TOML; NaN and negatives are refused.
    #[test]
    fn test_delivery_price_is_the_named_point_and_an_independent_dial() {
        for h in ["bulk", "auto", "realtime"] {
            let cfg = RaptorpathConfig { insecure: Some(true), protocol_hint: Some(h.into()), ..Default::default() };
            assert_eq!(resolve(&cfg).unwrap().0.delivery_price, f64::INFINITY, "{h}");
            for v in [0.0, 1.0, 99.0, f64::INFINITY] {
                let cfg = RaptorpathConfig {
                    insecure: Some(true),
                    protocol_hint: Some(h.into()),
                    delivery_price: Some(v),
                    ..Default::default()
                };
                assert_eq!(resolve(&cfg).unwrap().0.delivery_price, v, "{h} explicit {v}");
            }
        }
        let toml_cfg: RaptorpathConfig = toml::from_str("insecure = true\ndelivery_price = inf\n").unwrap();
        assert_eq!(resolve(&toml_cfg).unwrap().0.delivery_price, f64::INFINITY);
        let toml_cfg: RaptorpathConfig = toml::from_str("insecure = true\ndelivery_price = 0.0\n").unwrap();
        assert_eq!(resolve(&toml_cfg).unwrap().0.delivery_price, 0.0);
        for bad in [f64::NAN, -0.001, f64::NEG_INFINITY] {
            let cfg = RaptorpathConfig { insecure: Some(true), delivery_price: Some(bad), ..Default::default() };
            let e = resolve(&cfg).unwrap_err().to_string();
            assert!(e.contains("delivery_price"), "{bad}: {e}");
        }
        let base = RaptorpathConfig { delivery_price: Some(0.0), ..Default::default() };
        let over = RaptorpathConfig { delivery_price: Some(f64::INFINITY), ..Default::default() };
        assert_eq!(merge(base, over).delivery_price, Some(f64::INFINITY));
    }

    #[test]
    fn test_window_reliable_is_the_rho_preset_and_an_independent_dial() {
        // ADR-0090: every preset names ρ = 1 (retain until acked), Realtime included.
        for h in ["bulk", "auto", "realtime"] {
            let cfg = RaptorpathConfig { insecure: Some(true), protocol_hint: Some(h.into()), ..Default::default() };
            assert!(resolve(&cfg).unwrap().0.window_reliable, "{h}");
        }
        // ρ is an independent dial: an explicit value wins at every hint.
        for h in ["bulk", "auto", "realtime"] {
            for v in [false, true] {
                let cfg = RaptorpathConfig {
                    insecure: Some(true),
                    protocol_hint: Some(h.into()),
                    window_reliable: Some(v),
                    ..Default::default()
                };
                assert_eq!(resolve(&cfg).unwrap().0.window_reliable, v, "{h} explicit {v}");
            }
        }
        // The object corners need retention: fine at every default,
        // an error at explicit ρ < 1.
        let ok = RaptorpathConfig {
            insecure: Some(true),
            protocol_hint: Some("bulk".into()),
            window_out_of_order: Some(true),
            ..Default::default()
        };
        assert!(resolve(&ok).is_ok());
        let bad = RaptorpathConfig {
            insecure: Some(true),
            protocol_hint: Some("realtime".into()),
            window_out_of_order: Some(true),
            window_reliable: Some(false),
            ..Default::default()
        };
        assert!(resolve(&bad).is_err());
        let rt = RaptorpathConfig {
            insecure: Some(true),
            protocol_hint: Some("realtime".into()),
            window_out_of_order: Some(true),
            ..Default::default()
        };
        assert!(resolve(&rt).is_ok());
    }

    /// Captures `tracing` warnings emitted on this thread.
    #[derive(Clone, Default)]
    struct Buf(std::sync::Arc<std::sync::Mutex<Vec<u8>>>);
    impl std::io::Write for Buf {
        fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
            self.0.lock().unwrap().extend_from_slice(b);
            Ok(b.len())
        }
        fn flush(&mut self) -> std::io::Result<()> {
            Ok(())
        }
    }
    impl<'a> tracing_subscriber::fmt::MakeWriter<'a> for Buf {
        type Writer = Buf;
        fn make_writer(&'a self) -> Buf {
            self.clone()
        }
    }

    /// ρ < 1 stays settable at every hint and warns once that it is
    /// experimental; the default (ρ = 1) is silent.
    #[test]
    fn rho_below_1_is_settable_and_warns_the_default_is_silent() {
        for h in ["bulk", "auto", "realtime"] {
            for (set, warns) in [(None, false), (Some(true), false), (Some(false), true)] {
                let buf = Buf::default();
                let sub = tracing_subscriber::fmt().with_writer(buf.clone()).with_ansi(false).finish();
                let cfg = RaptorpathConfig {
                    insecure: Some(true),
                    protocol_hint: Some(h.into()),
                    window_reliable: set,
                    ..Default::default()
                };
                let pc = tracing::subscriber::with_default(sub, || resolve(&cfg).unwrap().0);
                assert_eq!(pc.window_reliable, set.unwrap_or(true), "{h} {set:?}");
                let out = String::from_utf8(buf.0.lock().unwrap().clone()).unwrap();
                assert_eq!(out.matches("partial delivery").count(), usize::from(warns), "{h} {set:?}: {out}");
                if warns {
                    assert!(out.contains("experimental") && out.contains("may stall"), "{out}");
                }
            }
        }
    }

    /// ADR-0069: there is no block pipeline to fall back to, so every
    /// config that would have selected it is a startup error naming the ADR
    /// — never a silent re-route.
    #[test]
    fn block_only_config_is_an_error_naming_adr_0069() {
        let cases: Vec<(&str, RaptorpathConfig)> = vec![
            ("raptorq", RaptorpathConfig { insecure: Some(true), fec_backend: Some("raptorq".into()), ..Default::default() }),
            ("rs", RaptorpathConfig { insecure: Some(true), fec_backend: Some("rs".into()), ..Default::default() }),
            ("reed-solomon", RaptorpathConfig { insecure: Some(true), fec_backend: Some("reed-solomon".into()), ..Default::default() }),
            ("interleave_depth", RaptorpathConfig { insecure: Some(true), interleave_depth: Some(3), ..Default::default() }),
            ("mp_block_affinity", RaptorpathConfig { insecure: Some(true), mp_block_affinity: Some(false), ..Default::default() }),
        ];
        for (what, cfg) in cases {
            let err = match resolve(&cfg) {
                Ok(_) => panic!("{what}: a block-only setting must not resolve"),
                Err(e) => e.to_string(),
            };
            assert!(err.contains("ADR-0069"), "{what}: the error names ADR-0069: {err}");
        }
        // `rlc`, the window pipeline's codec, still resolves explicitly.
        let rlc = RaptorpathConfig { insecure: Some(true), fec_backend: Some("rlc".into()), ..Default::default() };
        assert!(resolve(&rlc).is_ok());
    }

    #[test]
    fn test_deprecated_switch_fields_still_parse() {
        // Old configs with auto-switch knobs must keep loading (warned,
        // ignored): pinning the codec is not allowed to break configs.
        let cfg: RaptorpathConfig = toml::from_str(
            "insecure = true\nfec_auto_switch = true\nfec_switch_threshold_low = 0.01\n\
             fec_switch_threshold_high = 0.12\nfec_switch_interval = 5\n",
        )
        .unwrap();
        assert_eq!(cfg.fec_auto_switch, Some(true));
        assert!(resolve(&cfg).is_ok());
    }

    /// ADR-0088: authentication fails closed. No key and no `insecure` is refused, both at once is refused,
    /// a key file resolves to its key (never printed), and a key file that is not 64 hex digits is refused.
    #[test]
    fn auth_fails_closed_and_reads_the_key_file() {
        let none = RaptorpathConfig::default();
        let e = resolve(&none).unwrap_err().to_string();
        assert!(e.contains("no pre-shared key") && e.contains("--insecure"), "{e}");
        let dir = std::env::temp_dir().join(format!("rp-psk-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let private = |p: &std::path::Path, text: String| {
            std::fs::write(p, text).unwrap();
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                std::fs::set_permissions(p, std::fs::Permissions::from_mode(0o600)).unwrap();
            }
        };
        let good = dir.join("psk");
        private(&good, format!("{}\n", "7f".repeat(32)));
        let path = good.to_string_lossy().into_owned();
        let both = RaptorpathConfig { psk_file: Some(path.clone()), insecure: Some(true), ..Default::default() };
        assert!(resolve(&both).unwrap_err().to_string().contains("both set"));
        let keyed = RaptorpathConfig { psk_file: Some(path), ..Default::default() };
        let (pc, _) = resolve(&keyed).unwrap();
        assert_eq!(pc.psk.bytes(), &[0x7f; 32][..]);
        assert!(!format!("{pc:?}").contains("7f7f"), "the key never reaches the resolved-config log line");
        let weak = dir.join("weak");
        private(&weak, "hunter2".to_string());
        let cfg = RaptorpathConfig { psk_file: Some(weak.to_string_lossy().into_owned()), ..Default::default() };
        assert!(resolve(&cfg).unwrap_err().to_string().contains("64 hex digits"));
        let missing = RaptorpathConfig { psk_file: Some(dir.join("absent").to_string_lossy().into_owned()), ..Default::default() };
        assert!(resolve(&missing).unwrap_err().to_string().contains("cannot read"));
        let insecure = RaptorpathConfig { insecure: Some(true), ..Default::default() };
        assert!(resolve(&insecure).unwrap().0.psk.is_insecure());
        // A removed security option is refused by name, not ignored.
        let old = dir.join("old.toml");
        std::fs::write(&old, "pin_cert = \"/etc/cert.pem\"\ninsecure = true\n").unwrap();
        let e = load_config(&old).unwrap_err().to_string();
        assert!(e.contains("pin_cert was removed"), "{e}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_resolve_defaults() {
        let config = RaptorpathConfig { insecure: Some(true), ..Default::default() };
        let (peer_config, status_addr) = resolve(&config).unwrap();
        assert_eq!(peer_config.tun_name, "rpath0");
        assert_eq!(peer_config.tun_addr, "10.99.0.1/24");
        assert!(!peer_config.is_server);
        assert!(status_addr.is_none());
    }

    fn tunnel_base(field: &str) -> RaptorpathConfig {
        let mut c = RaptorpathConfig { insecure: Some(true), ..Default::default() };
        match field {
            "window_out_of_order" => c.window_out_of_order = Some(true),
            _ => unreachable!(),
        }
        c
    }

    const TUNNEL_MODES: [&str; 1] = ["window_out_of_order"];

    #[test]
    fn tunnel_rejects_object_modes_from_config_file() {
        for f in TUNNEL_MODES {
            let err = tunnel_config(tunnel_base(f), RaptorpathConfig { insecure: Some(true), ..Default::default() })
                .expect_err(f)
                .to_string();
            assert_eq!(
                err,
                format!(
                    "{f} is a perf/native-object mode; the tunnel orders each inner flow by its order hold (order_hold_s): remove it from the config file"
                )
            );
        }
    }

    #[test]
    fn tunnel_accepts_false_and_pins_the_object_mode_false_when_unset() {
        let unset = tunnel_config(RaptorpathConfig { insecure: Some(true), ..Default::default() }, RaptorpathConfig { insecure: Some(true), ..Default::default() }).unwrap();
        assert!(!resolve(&unset).unwrap().0.window_out_of_order);
        assert_eq!(unset.window_out_of_order, Some(false));
        // explicit false in the file is fine
        let base = RaptorpathConfig { insecure: Some(true), window_out_of_order: Some(false), ..Default::default() };
        assert!(!resolve(&tunnel_config(base, RaptorpathConfig { insecure: Some(true), ..Default::default() }).unwrap()).unwrap().0.window_out_of_order);
    }

    /// The three generation-stack keys are removed: each is a startup error
    /// naming the removal and the archive tag, set true or false, from the
    /// config file or (via `main`) the CLI, at every hint.
    #[test]
    fn generation_stack_keys_are_a_startup_error_naming_the_removal() {
        let set = |key: &str, v: bool| {
            let mut c = RaptorpathConfig { insecure: Some(true), ..Default::default() };
            match key {
                "window_coded_only" => c.window_coded_only = Some(v),
                "window_generation_coding" => c.window_generation_coding = Some(v),
                "window_systematic_repair" => c.window_systematic_repair = Some(v),
                _ => unreachable!(),
            }
            c
        };
        for key in ["window_coded_only", "window_generation_coding", "window_systematic_repair"] {
            for v in [true, false] {
                let err = match resolve(&set(key, v)) {
                    Ok(_) => panic!("{key} = {v} must not resolve"),
                    Err(e) => e.to_string(),
                };
                assert!(err.contains(key), "{key}: error names the key: {err}");
                assert!(err.contains("generation stack was removed"), "{key}: {err}");
                assert!(err.contains("archive/generation-seat"), "{key}: {err}");
            }
            // The TCP tunnel entry point refuses them too (merge carries them).
            assert!(tunnel_config(RaptorpathConfig { insecure: Some(true), ..Default::default() }, set(key, true)).is_ok());
            let merged = tunnel_config(RaptorpathConfig { insecure: Some(true), ..Default::default() }, set(key, true)).unwrap();
            assert!(resolve(&merged).is_err(), "{key}: tunnel overlay still refused");
        }
        // A TOML file naming one is parsed, then refused.
        let cfg: RaptorpathConfig = toml::from_str("insecure = true\nwindow_systematic_repair = true\n").unwrap();
        assert!(resolve(&cfg).is_err());
    }

    /// `rate_limit_mbit`: a number (total) or a list (per path); positive, finite, one per path.
    #[test]
    fn the_rate_limit_is_validated_and_parsed() {
        use crate::tun::RateLimit as R;
        let one = |extra: &str| {
            let cfg: RaptorpathConfig = toml::from_str(&format!("insecure = true\nbind = [\"127.0.0.1:0\", \"127.0.0.1:0\"]\npeer = [\"127.0.0.1:1\", \"127.0.0.1:2\"]\n{extra}\n")).unwrap();
            resolve(&cfg).map(|r| r.0.rate_limit)
        };
        assert_eq!(one("").unwrap(), None);
        assert_eq!(one("rate_limit_mbit = 20").unwrap(), Some(R::Total(20.0)));
        assert_eq!(one("rate_limit_mbit = 22.5").unwrap(), Some(R::Total(22.5)));
        assert_eq!(one("rate_limit_mbit = [20, 10]").unwrap(), Some(R::PerPath(vec![20.0, 10.0])));
        for bad in ["rate_limit_mbit = 0", "rate_limit_mbit = -3", "rate_limit_mbit = nan", "rate_limit_mbit = inf", "rate_limit_mbit = [20]", "rate_limit_mbit = [20, 0]", "rate_limit_mbit = [1, 2, 3]"] {
            assert!(one(bad).is_err(), "{bad} must be refused");
        }
        assert_eq!(R::parse("20").unwrap(), R::Total(20.0));
        assert_eq!(R::parse("20,10").unwrap(), R::PerPath(vec![20.0, 10.0]));
        assert!(R::parse("x").is_err() && R::parse("0").is_err() && R::parse("-1").is_err());
    }
}
