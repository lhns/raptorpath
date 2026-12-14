//! The pre-shared key, the session token and the exporter-bound proof (ADR-0085 decisions 1-3, ADR-0088).
//!
//! Every Handshake carries a proof `HMAC-SHA256(key, exporter(label, direction || path_id, 32 B))` over the
//! TLS exporter of the connection the Handshake rides on (RFC 8446 section 7.5), so a proof is bound to one
//! connection's keys and cannot be replayed or relayed into another. A new session's proof is keyed by the
//! pre-shared key (ADR-0088); the server then draws a 128-bit token and returns it once, and every later
//! Handshake of that session (its other paths, its rejoins) is keyed by the token (ADR-0085). Compares are
//! constant-time (`ring::hmac::verify`).

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

use parking_lot::Mutex;
use ring::hmac;

/// Handshake `session_token` and `rejoin_proof` are all-zero when unused.
pub const TOKEN_LEN: usize = 16;
pub const PROOF_LEN: usize = 32;
pub type Token = [u8; TOKEN_LEN];
pub type Proof = [u8; PROOF_LEN];

/// The TLS exporter label (ADR-0085 decision 2).
pub const EXPORTER_LABEL: &[u8] = b"raptorpath rejoin";

/// Which end's Handshake a proof belongs to: it is part of the exporter context, so the two directions'
/// proofs differ and one cannot be echoed back as the other.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Dir {
    ClientToServer = 0,
    ServerToClient = 1,
}

/// The exporter context: direction byte, then the path id (big-endian u32).
pub fn exporter_context(dir: Dir, path_id: u32) -> [u8; 5] {
    let mut c = [0u8; 5];
    c[0] = dir as u8;
    c[1..].copy_from_slice(&path_id.to_be_bytes());
    c
}

/// `HMAC-SHA256(key, exporter)`: the key is a session token or the pre-shared key.
pub fn proof(key: &[u8], exporter: &[u8; 32]) -> Proof {
    let tag = hmac::sign(&hmac::Key::new(hmac::HMAC_SHA256, key), exporter);
    let mut out = [0u8; PROOF_LEN];
    out.copy_from_slice(tag.as_ref());
    out
}

/// Constant-time check of a received proof.
pub fn verify(key: &[u8], exporter: &[u8; 32], claimed: &Proof) -> bool {
    hmac::verify(&hmac::Key::new(hmac::HMAC_SHA256, key), exporter, claimed).is_ok()
}

/// The pre-shared key both ends hold (ADR-0088): 32 bytes, read from `psk_file` as 64 hex digits. Under
/// `--insecure` it is a fixed public key, so the code path is the same and a keyed end refuses an insecure
/// one. Never logged.
#[derive(Clone, PartialEq, Eq)]
pub struct Psk([u8; PSK_LEN]);

pub const PSK_LEN: usize = 32;

/// The `--insecure` key: public, so it authenticates nothing.
const INSECURE_KEY: &[u8; PSK_LEN] = b"raptorpath insecure: public key!";

impl Psk {
    /// The public key of `--insecure`.
    pub fn insecure() -> Self {
        Psk(*INSECURE_KEY)
    }

    pub fn is_insecure(&self) -> bool {
        &self.0 == INSECURE_KEY
    }

    /// Parse a key file's text: exactly 64 hex digits (32 bytes), surrounding whitespace ignored. A shorter
    /// or non-hex key is refused, so a typed passphrase never becomes a key (the offline-guessing exposure,
    /// ADR-0088). Generate one with `openssl rand -hex 32`.
    pub fn from_hex(text: &str) -> anyhow::Result<Self> {
        let t = text.trim();
        anyhow::ensure!(
            t.len() == 2 * PSK_LEN && t.bytes().all(|b| b.is_ascii_hexdigit()),
            "the pre-shared key must be exactly {} hex digits ({PSK_LEN} random bytes; generate one with `openssl rand -hex 32`)",
            2 * PSK_LEN
        );
        let mut k = [0u8; PSK_LEN];
        hex::decode_to_slice(t, &mut k)?;
        Ok(Psk(k))
    }

    /// Read and parse `path` ([`Self::from_hex`]).
    pub fn load(path: &std::path::Path) -> anyhow::Result<Self> {
        let text = std::fs::read_to_string(path)
            .map_err(|e| anyhow::anyhow!("cannot read the pre-shared key file '{}': {e}", path.display()))?;
        Self::from_hex(&text).map_err(|e| anyhow::anyhow!("pre-shared key file '{}': {e}", path.display()))
    }

    pub fn bytes(&self) -> &[u8] {
        &self.0
    }
}

impl std::fmt::Debug for Psk {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(if self.is_insecure() { "Psk(insecure)" } else { "Psk(<redacted>)" })
    }
}

/// The process's session: the pre-shared key, the token (empty until the first path's handshake) and the
/// refusal count. One per transport, shared by every path's owner. Neither key is ever logged.
pub struct Session {
    psk: Psk,
    /// Set when a client proved the key for a new session while this one exists (ADR-0088): the server's
    /// engine ends and a fresh one serves the newcomer.
    superseded: std::sync::atomic::AtomicBool,
    superseded_wake: tokio::sync::Notify,
    token: Mutex<Option<Token>>,
    refused: AtomicU64,
    /// Server: each leg's name, the `path_id` its client announced at the leg's first join (owner-loop §3.5.1).
    names: Mutex<std::collections::BTreeMap<u32, u32>>,
    /// The symbol size the session's first path established (0 until then): a rejoin must announce it.
    size: std::sync::atomic::AtomicU16,
    /// Wakes the sender for a revived leg (`SenderCmd::Revive`), set once by the engine.
    revive: Mutex<Option<std::sync::Arc<dyn Fn(u32) + Send + Sync>>>,
    /// Records a verified Handshake read as an arrival (`path`, wall µs): the engine's `rx_seen_us` stamp.
    stamp: Mutex<Option<std::sync::Arc<dyn Fn(u32, u64) + Send + Sync>>>,
    /// The latest verified-read stamp per path, kept so a sink installed late (after the initial
    /// handshakes) still sees them.
    stamps: Mutex<std::collections::BTreeMap<u32, u64>>,
    /// A leg's current generation ended by PATH_REMOVED or SESSION_END (`PathEnded`): the engine drops the leg.
    ended: Mutex<Option<std::sync::Arc<dyn Fn(u32) + Send + Sync>>>,
}

impl Default for Session {
    /// An `--insecure` session (unit tests and the transport tests that need no key).
    fn default() -> Self {
        Self::new(Psk::insecure())
    }
}

impl Session {
    pub fn new(psk: Psk) -> Self {
        Session {
            psk,
            superseded: Default::default(),
            superseded_wake: Default::default(),
            token: Default::default(),
            refused: Default::default(),
            names: Default::default(),
            size: Default::default(),
            revive: Default::default(),
            stamp: Default::default(),
            stamps: Default::default(),
            ended: Default::default(),
        }
    }

    pub fn psk(&self) -> &Psk {
        &self.psk
    }

    /// Server: a key holder started a new session while this one exists.
    pub fn supersede(&self) {
        self.superseded.store(true, Relaxed);
        self.superseded_wake.notify_waiters();
    }

    pub fn superseded_now(&self) -> bool {
        self.superseded.load(Relaxed)
    }

    /// Resolves once [`Self::supersede`] was called.
    pub async fn superseded(&self) {
        loop {
            let n = self.superseded_wake.notified();
            tokio::pin!(n);
            n.as_mut().enable();
            if self.superseded_now() {
                return;
            }
            n.await;
        }
    }

    pub fn token(&self) -> Option<Token> {
        *self.token.lock()
    }

    /// Server, new session: draw a token and store it unless a session exists (`Err(())`: refuse; nothing
    /// is drawn then, so a flood of strangers consumes no randomness).
    pub fn establish_with(&self, draw: impl FnOnce() -> Token) -> Result<Token, ()> {
        let mut t = self.token.lock();
        if t.is_some() {
            return Err(());
        }
        let token = draw();
        *t = Some(token);
        Ok(token)
    }

    /// As `establish_with` for a token already in hand (tests that stand one session in for several servers).
    pub fn establish(&self, candidate: Token) -> Result<(), ()> {
        self.establish_with(|| candidate).map(|_| ())
    }

    /// Server: leg `leg` (its own index) is named `name` by its client.
    pub fn record_name(&self, leg: u32, name: u32) {
        self.names.lock().entry(leg).or_insert(name);
    }

    pub fn name_of(&self, leg: u32) -> Option<u32> {
        self.names.lock().get(&leg).copied()
    }

    /// Client: adopt the token the server returned. The first one stands.
    pub fn adopt(&self, token: Token) {
        self.token.lock().get_or_insert(token);
    }

    /// Server: undo [`Self::establish`] when the reply never went out.
    pub fn forget(&self, token: &Token) {
        let mut t = self.token.lock();
        if t.as_ref() == Some(token) {
            *t = None;
        }
    }

    pub fn set_size(&self, size: u16) {
        let _ = self.size.compare_exchange(0, size, Relaxed, Relaxed);
    }

    pub fn size(&self) -> u16 {
        self.size.load(Relaxed)
    }

    /// Install the engine's hooks and replay the stamps already taken.
    pub fn set_hooks(
        &self,
        stamp: std::sync::Arc<dyn Fn(u32, u64) + Send + Sync>,
        revive: std::sync::Arc<dyn Fn(u32) + Send + Sync>,
        ended: std::sync::Arc<dyn Fn(u32) + Send + Sync>,
    ) {
        *self.ended.lock() = Some(ended);
        for (p, us) in self.stamps.lock().iter() {
            stamp(*p, *us);
        }
        *self.stamp.lock() = Some(stamp);
        *self.revive.lock() = Some(revive);
    }

    pub fn path_ended(&self, path: u32) {
        if let Some(f) = self.ended.lock().as_ref() {
            f(path);
        }
    }

    /// A verified Handshake was read on `path` at wall `us`.
    pub fn stamp(&self, path: u32, us: u64) {
        self.stamps.lock().insert(path, us);
        if let Some(f) = self.stamp.lock().as_ref() {
            f(path, us);
        }
    }

    pub fn revive(&self, path: u32) {
        if let Some(f) = self.revive.lock().as_ref() {
            f(path);
        }
    }

    pub fn count_refusal(&self) {
        self.refused.fetch_add(1, Relaxed);
    }

    pub fn refused(&self) -> u64 {
        self.refused.load(Relaxed)
    }
}

/// A fresh token: the OS CSPRNG, or under an active simulation its own seeded stream (`clock::session_token`).
pub fn fresh_token() -> Token {
    crate::clock::session_token()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn h(s: &str) -> Vec<u8> {
        (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap()).collect()
    }

    /// The proof is HMAC-SHA256 of the exporter keyed by the token: a vector computed with Python's
    /// `hmac` (token 1..=16, exporter 100..=131).
    #[test]
    fn proof_vector() {
        let token: Token = core::array::from_fn(|i| i as u8 + 1);
        let exporter: [u8; 32] = core::array::from_fn(|i| i as u8 + 100);
        let want = h("b42aae5eec6a67a3bcfb05747bff49ac395228f6e17eac3608a4cbfa3705980c");
        assert_eq!(proof(&token, &exporter).to_vec(), want);
        assert!(verify(&token, &exporter, &proof(&token, &exporter)));
    }

    #[test]
    fn verify_refuses_a_wrong_token_exporter_or_proof() {
        let token: Token = [7; 16];
        let ex: [u8; 32] = [9; 32];
        let p = proof(&token, &ex);
        assert!(!verify(&[8; 16], &ex, &p), "wrong token");
        assert!(!verify(&token, &[10; 32], &p), "another connection's exporter (a replay)");
        let mut bad = p;
        bad[31] ^= 1;
        assert!(!verify(&token, &ex, &bad), "flipped bit");
        assert!(!verify(&token, &ex, &[0; 32]), "zero proof");
    }

    /// The context separates the two directions and the paths.
    #[test]
    fn context_layout() {
        assert_eq!(exporter_context(Dir::ClientToServer, 0x0102_0304), [0, 1, 2, 3, 4]);
        assert_eq!(exporter_context(Dir::ServerToClient, 1), [1, 0, 0, 0, 1]);
    }

    /// The key file format: 64 hex digits, whitespace around them ignored; anything else is refused.
    #[test]
    fn psk_parses_only_64_hex_digits() {
        let hex64 = "00112233445566778899aabbccddeeff00112233445566778899AABBCCDDEEFF";
        let k = Psk::from_hex(&format!("  {hex64}\n")).unwrap();
        assert_eq!(k.bytes()[..4], [0x00, 0x11, 0x22, 0x33]);
        assert_eq!(k.bytes()[31], 0xff);
        assert!(Psk::from_hex(&hex64[..62]).is_err(), "too short");
        assert!(Psk::from_hex(&format!("{hex64}00")).is_err(), "too long");
        assert!(Psk::from_hex(&hex64.replace('a', "g")).is_err(), "not hex");
        assert!(Psk::from_hex("correct horse battery staple and more words to fill").is_err(), "a passphrase");
        assert!(!k.is_insecure() && Psk::insecure().is_insecure());
        assert_eq!(format!("{k:?}"), "Psk(<redacted>)", "the key never reaches a log");
    }

    /// A proof keyed by the PSK verifies only under the same key and exporter; the insecure key's proof does not
    /// verify under a real key.
    #[test]
    fn psk_proofs_separate_keys() {
        let k = Psk::from_hex(&"ab".repeat(32)).unwrap();
        let ex = [5u8; 32];
        let p = proof(k.bytes(), &ex);
        assert!(verify(k.bytes(), &ex, &p));
        assert!(!verify(Psk::insecure().bytes(), &ex, &p));
        assert!(!verify(k.bytes(), &ex, &proof(Psk::insecure().bytes(), &ex)));
    }

    #[test]
    fn session_keeps_the_first_token() {
        let s = Session::default();
        assert!(s.token().is_none());
        assert!(s.establish([1; 16]).is_ok());
        assert!(s.establish_with(|| panic!("no token is drawn while a session exists")).is_err(), "one session per process");
        assert_eq!(s.token(), Some([1; 16]));
        s.forget(&[2; 16]);
        assert_eq!(s.token(), Some([1; 16]), "forget only undoes its own token");
        s.forget(&[1; 16]);
        assert!(s.token().is_none());
        s.adopt([3; 16]);
        s.adopt([4; 16]);
        assert_eq!(s.token(), Some([3; 16]));
    }
}
