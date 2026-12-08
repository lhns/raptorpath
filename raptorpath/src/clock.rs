//! The engine's one clock and one RNG (ADR-0082, test-detection plan S8).
//!
//! Every engine `Instant::now()`, std `Instant::elapsed()`, `rand::random`,
//! OS-seeded `StdRng` and quinn endpoint RNG goes through here, so the
//! deterministic simulation (`--features sim`, `crate::sim`) can put them on
//! tokio's paused clock and one seeded generator.
//!
//! Without `sim`, every function is `#[inline(always)]` and its body is
//! literally the expression it replaced: the release binary must not change
//! (release-binary identity is the merge gate). Call sites were rewritten in
//! place, on the same line, so no existing line moves and no panic location
//! in `.rodata` changes.

use std::time::{Duration, Instant};

/// The engine clock. Under `sim` it is tokio's clock, which is the std clock
/// unless the current runtime's time is paused.
#[inline(always)]
pub fn now() -> Instant {
    #[cfg(not(feature = "sim"))]
    {
        Instant::now()
    }
    #[cfg(feature = "sim")]
    {
        tokio::time::Instant::now().into_std()
    }
}

/// `.elapsed()` on the engine clock: std `Instant::elapsed` reads the std
/// clock directly, so it would not follow the paused clock. Imported as
/// `use crate::clock::ClockElapsed as _;` at the end of each using file.
pub trait ClockElapsed {
    fn clock_elapsed(&self) -> Duration;
}

impl ClockElapsed for Instant {
    #[inline(always)]
    fn clock_elapsed(&self) -> Duration {
        #[cfg(not(feature = "sim"))]
        {
            self.elapsed()
        }
        #[cfg(feature = "sim")]
        {
            now().saturating_duration_since(*self)
        }
    }
}

/// The wall-clock base (µs since the epoch) that `net::now_us` adds to the
/// engine clock. Pinned while a simulation is active, so traces carry the
/// same absolute stamps on every run.
#[inline(always)]
pub fn wall_us(real: u64) -> u64 {
    #[cfg(feature = "sim")]
    if sim_active() {
        return SIM_WALL_BASE_US;
    }
    real
}

/// Uniform [0, 1): `rand::random::<f64>()`, or the seeded stream under an
/// active simulation.
#[inline(always)]
pub fn random_f64() -> f64 {
    #[cfg(feature = "sim")]
    if sim_active() {
        return (next_u64() >> 11) as f64 / (1u64 << 53) as f64;
    }
    rand::random::<f64>()
}

/// An OS-seeded `StdRng`, or one seeded from the stream under an active
/// simulation.
#[inline(always)]
pub fn std_rng() -> rand::rngs::StdRng {
    #[cfg(feature = "sim")]
    if sim_active() {
        return <rand::rngs::StdRng as rand::SeedableRng>::seed_from_u64(next_u64());
    }
    <rand::rngs::StdRng as rand::SeedableRng>::from_entropy()
}

/// The quinn endpoint config for one bound path. Under an active simulation
/// it also swaps the runtime for the in-memory network's and seeds quinn's
/// RNG (connection IDs, packet-number skips).
#[inline(always)]
pub fn endpoint_config(
    runtime: &mut std::sync::Arc<dyn quinn::Runtime>,
    role: &str,
    path_id: crate::scheduler::PathId,
) -> quinn::EndpointConfig {
    #[cfg(not(feature = "sim"))]
    {
        let _ = (runtime, role, path_id);
        quinn::EndpointConfig::default()
    }
    #[cfg(feature = "sim")]
    {
        crate::sim::endpoint_config(runtime, role, path_id)
    }
}

/// Per-path ids collected from a hash map to fix a spawn order: `Vec`
/// (hash order, the original code) without `sim`, sorted (`BTreeSet`) under
/// it. A type, not a sort call, so the non-sim code is the original line.
#[cfg(feature = "sim")]
pub type PathIds<T> = std::collections::BTreeSet<T>;
#[cfg(not(feature = "sim"))]
pub type PathIds<T> = Vec<T>;

/// Per-path maps whose iteration order drives a decision: ordered under
/// `sim` (std's `RandomState` order differs per process), unchanged without.
#[cfg(feature = "sim")]
pub type PathMap<K, V> = std::collections::BTreeMap<K, V>;
#[cfg(not(feature = "sim"))]
pub type PathMap<K, V> = std::collections::HashMap<K, V>;

#[cfg(feature = "sim")]
const SIM_WALL_BASE_US: u64 = 1_700_000_000_000_000;
#[cfg(feature = "sim")]
static SIM_ACTIVE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
#[cfg(feature = "sim")]
static SIM_RNG: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

#[cfg(feature = "sim")]
#[inline]
fn sim_active() -> bool {
    SIM_ACTIVE.load(std::sync::atomic::Ordering::Relaxed)
}

/// Seed the engine RNG and pin the wall base. Called once per process by
/// `sim::SimNet::install` (the statics are process-global: one scenario
/// per process).
#[cfg(feature = "sim")]
pub fn activate_sim(seed: u64) {
    use std::sync::atomic::Ordering::Relaxed;
    SIM_RNG.store(seed.wrapping_mul(0x2545_F491_4F6C_DD1D), Relaxed);
    SIM_ACTIVE.store(true, Relaxed);
}

/// SplitMix64 over a shared atomic state.
#[cfg(feature = "sim")]
fn next_u64() -> u64 {
    const G: u64 = 0x9E37_79B9_7F4A_7C15;
    let s = SIM_RNG.fetch_add(G, std::sync::atomic::Ordering::Relaxed).wrapping_add(G);
    crate::sim::splitmix_mix(s)
}

/// The server's self-signed certificate: `rcgen::generate_simple_self_signed`
/// (a fresh ECDSA key), or under an active simulation a fixed Ed25519 key, so
/// the certificate and the handshake's signature length are the same every
/// run (an ECDSA DER signature is 70-72 bytes at random).
#[inline(always)]
pub fn self_signed(names: Vec<String>) -> Result<rcgen::CertifiedKey, rcgen::Error> {
    #[cfg(feature = "sim")]
    if sim_active() {
        return crate::sim::self_signed(names);
    }
    rcgen::generate_simple_self_signed(names)
}

/// The client config as built, or under an active simulation with a seeded
/// initial destination connection id (quinn's default draws it from the OS
/// RNG).
#[inline(always)]
pub fn client_config(config: quinn::ClientConfig) -> quinn::ClientConfig {
    #[cfg(feature = "sim")]
    if sim_active() {
        return crate::sim::client_config(config);
    }
    config
}

/// The wall clock as `SystemTime`: `SystemTime::now()`, or under an active
/// simulation the pinned wall base plus virtual time (what `net::now_us`
/// reads), so wall stamps repeat for a seed.
#[inline(always)]
pub fn system_time() -> std::time::SystemTime {
    #[cfg(feature = "sim")]
    if sim_active() {
        return std::time::UNIX_EPOCH + Duration::from_micros(crate::net::now_us());
    }
    std::time::SystemTime::now()
}

/// The server's TLS config: TLS 1.3 only, no client auth, and early data OFF
/// (`max_early_data_size = 0`, ADR-0085 decision 4). quinn's own default accepts 0-RTT (`u32::MAX`); a
/// Handshake is read only after the QUIC handshake completes with 1-RTT keys.
pub fn server_tls(
    provider: std::sync::Arc<rustls::crypto::CryptoProvider>,
    cert_chain: Vec<rustls::pki_types::CertificateDer<'static>>,
    key: rustls::pki_types::PrivateKeyDer<'static>,
) -> Result<rustls::ServerConfig, rustls::Error> {
    let mut tls = rustls::ServerConfig::builder_with_provider(provider)
        .with_protocol_versions(&[&rustls::version::TLS13])?
        .with_no_client_auth()
        .with_single_cert(cert_chain, key)?;
    tls.max_early_data_size = 0;
    Ok(tls)
}

/// The server config for one certificate: the ring provider with early data off, or under
/// an active simulation the seeded one (`sim::server_config`: seeded rustls
/// random, seeded NEW_TOKEN key, virtual token time).
#[inline(always)]
pub fn server_config(
    cert_chain: Vec<rustls::pki_types::CertificateDer<'static>>,
    key: rustls::pki_types::PrivateKeyDer<'static>,
) -> Result<quinn::ServerConfig, rustls::Error> {
    #[cfg(feature = "sim")]
    if sim_active() {
        return crate::sim::server_config(cert_chain, key);
    }
    let tls = server_tls(std::sync::Arc::new(rustls::crypto::ring::default_provider()), cert_chain, key)?;
    let crypto = quinn::crypto::rustls::QuicServerConfig::try_from(tls)
        .map_err(|e| rustls::Error::General(e.to_string()))?;
    Ok(quinn::ServerConfig::with_crypto(std::sync::Arc::new(crypto)))
}

/// A session token (ADR-0085 decision 1): 128 bits from the OS CSPRNG, or under an active simulation
/// its own seeded stream (`sim::session_token`), so no shared stream is drawn from.
#[inline(always)]
pub fn session_token() -> [u8; 16] {
    #[cfg(feature = "sim")]
    if sim_active() {
        return crate::sim::session_token();
    }
    use ring::rand::SecureRandom;
    let mut t = [0u8; 16];
    ring::rand::SystemRandom::new().fill(&mut t).expect("OS CSPRNG");
    t
}
