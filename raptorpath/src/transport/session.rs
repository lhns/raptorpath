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

/// Which key a proof is made under. The byte leads the HMAC input, so a proof under the pre-shared key and one
/// under a session token are over different messages and neither can stand for the other, whatever the keys
/// (ADR-0088 decision 2; both share the exporter label).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Domain {
    Psk = 1,
    Token = 2,
}

/// `HMAC-SHA256(key, domain || exporter)`: the key is the pre-shared key (`Domain::Psk`) or a session token
/// (`Domain::Token`).
pub fn proof(domain: Domain, key: &[u8], exporter: &[u8; 32]) -> Proof {
    let mut ctx = hmac::Context::with_key(&hmac::Key::new(hmac::HMAC_SHA256, key));
    ctx.update(&[domain as u8]);
    ctx.update(exporter);
    let mut out = [0u8; PROOF_LEN];
    out.copy_from_slice(ctx.sign().as_ref());
    out
}

/// Constant-time check of a received proof.
pub fn verify(domain: Domain, key: &[u8], exporter: &[u8; 32], claimed: &Proof) -> bool {
    let mut msg = [0u8; 33];
    msg[0] = domain as u8;
    msg[1..].copy_from_slice(exporter);
    hmac::verify(&hmac::Key::new(hmac::HMAC_SHA256, key), &msg, claimed).is_ok()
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
        anyhow::ensure!(k != [0u8; PSK_LEN], "the pre-shared key is all zeros: generate a random one with `openssl rand -hex 32`");
        anyhow::ensure!(
            &k != INSECURE_KEY,
            "that is the public `--insecure` key, which authenticates nothing: generate a random one with `openssl rand -hex 32`"
        );
        Ok(Psk(k))
    }

    /// Read and parse `path` ([`Self::from_hex`]). On unix a key file readable by its group or by others
    /// (`mode & 0o077 != 0`) is refused: the key is the only secret, so `chmod 600` it.
    pub fn load(path: &std::path::Path) -> anyhow::Result<Self> {
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(path)
                .map_err(|e| anyhow::anyhow!("cannot read the pre-shared key file '{}': {e}", path.display()))?
                .permissions()
                .mode();
            anyhow::ensure!(
                mode & 0o077 == 0,
                "the pre-shared key file '{}' is accessible to its group or to others (mode {:03o}); run `chmod 600 {}`",
                path.display(),
                mode & 0o777,
                path.display()
            );
        }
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

/// What a client leg proves its Handshake under ([`Session::opener`]).
pub enum Key {
    /// The session exists: its token.
    Token(Token),
    /// The session does not exist yet: the pre-shared key, with the opener slot held.
    Psk(OpenerGuard),
}

/// The client's single PSK proof slot; freeing it wakes a leg that waits for it.
pub struct OpenerGuard(std::sync::Arc<Session>);

impl Drop for OpenerGuard {
    fn drop(&mut self) {
        self.0.opener.store(false, Relaxed);
        self.0.opener_wake.notify_waiters();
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
    /// The symbol size the session's first join established (0 until then): every later join and rejoin must
    /// announce it ([`Self::admit_size`]).
    size: std::sync::atomic::AtomicU16,
    /// The client's one PSK proof slot (ADR-0089 decision 3): taken by a token-less leg once its QUIC handshake
    /// is complete, freed when its attempt ends ([`OpenerGuard`]).
    opener: std::sync::atomic::AtomicBool,
    /// Fired when the opener slot frees or a token is adopted.
    opener_wake: tokio::sync::Notify,
    /// Fired by every [`Self::stamp`]: a leg joined.
    join_wake: tokio::sync::Notify,
    /// ADR-0089: set once the engine has started (under the `stamps` lock, so a join is on one side of it); a leg
    /// whose first Handshake read comes after it is late, and its first generation is a swap off a dead level.
    started: std::sync::atomic::AtomicBool,
    /// The initial legs `begin_engine` did not see joined: the only legs that can be late (a runtime `add_path` leg
    /// joins into a running engine through its own path and is never held dead).
    unjoined_at_start: Mutex<std::collections::BTreeSet<u32>>,
    late: Mutex<std::collections::BTreeSet<u32>>,
    /// The error of the latest first-phase attempt that failed, and the wake for a failure that ends the start.
    start_err: Mutex<Option<String>>,
    start_failed: std::sync::atomic::AtomicBool,
    start_err_wake: tokio::sync::Notify,
    /// The instant this session (the engine's transport) began: the base of the `[START]` times outside the sim.
    born: std::time::Instant,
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

#[cfg(test)]
impl Default for Session {
    /// An `--insecure` session, for unit tests only: no shipped code path defaults to the public key.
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
            opener: Default::default(),
            opener_wake: Default::default(),
            join_wake: Default::default(),
            started: Default::default(),
            unjoined_at_start: Default::default(),
            late: Default::default(),
            start_err: Default::default(),
            start_failed: Default::default(),
            start_err_wake: Default::default(),
            born: std::time::Instant::now(),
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
        self.opener_wake.notify_waiters();
    }

    /// Client: the key a Handshake on a connection whose QUIC handshake is complete proves under (ADR-0089
    /// decision 3). The session token if there is one. Otherwise the pre-shared key, and then at most one
    /// connection holds the slot at a time: a PSK proof while the server holds a token supersedes that session
    /// (ADR-0088), so two token-less legs proving at once would evict the client's own session. The slot is held
    /// until the returned guard drops, which the caller does after [`Self::adopt`] or when its attempt ends.
    /// Enable-before-check, as [`Self::superseded`]: an `adopt` or a drop between the check and the await still
    /// wakes it.
    pub async fn opener(self: &std::sync::Arc<Self>) -> Key {
        loop {
            let n = self.opener_wake.notified();
            tokio::pin!(n);
            n.as_mut().enable();
            {
                // The token is read under its lock with the slot taken in the same step: `adopt` stores the token
                // before the holder's guard frees the slot, so a waiter that sees no token cannot see a free slot
                // that a stored token has not yet made moot.
                let t = self.token.lock();
                if let Some(t) = *t {
                    return Key::Token(t);
                }
                if !self.opener.swap(true, Relaxed) {
                    return Key::Psk(OpenerGuard(self.clone()));
                }
            }
            n.await;
        }
    }

    /// Whether `path` has had a verified Handshake read (a first generation or a swap): the leg has joined.
    pub fn is_joined(&self, path: u32) -> bool {
        self.stamps.lock().contains_key(&path)
    }

    /// Resolves with the first leg that joined: the one with the earliest stamp (the lowest id on a tie).
    pub async fn first_join(&self) -> u32 {
        loop {
            let n = self.join_wake.notified();
            tokio::pin!(n);
            n.as_mut().enable();
            if let Some(p) = self.stamps.lock().iter().min_by_key(|(p, us)| (**us, **p)).map(|(p, _)| *p) {
                return p;
            }
            n.await;
        }
    }

    /// The engine starts with `initial` legs configured: returns the legs joined so far. An initial leg not among
    /// them is late when it first joins ([`Self::is_late`]); no other leg ever is.
    pub fn begin_engine(&self, initial: &[u32]) -> Vec<u32> {
        let st = self.stamps.lock();
        *self.unjoined_at_start.lock() = initial.iter().copied().filter(|p| !st.contains_key(p)).collect();
        self.started.store(true, Relaxed);
        st.keys().copied().collect()
    }

    /// Whether `path` first joined after the engine started.
    pub fn is_late(&self, path: u32) -> bool {
        self.late.lock().contains(&path)
    }

    /// The legs that first joined after the engine started.
    pub fn late_legs(&self) -> Vec<u32> {
        self.late.lock().iter().copied().collect()
    }

    /// A first-phase attempt ended in an error `e` (ADR-0089 decision 5): while no leg has joined, an attempt
    /// that reached the server and failed ends the start with its error ([`Self::start_failure`]), whichever
    /// attempt it was; the latest error is kept for the T_end bail ([`Self::last_attempt_error`]).
    pub fn note_attempt_error(&self, e: &anyhow::Error) {
        let msg = format!("{e:#}");
        *self.start_err.lock() = Some(msg);
        if self.stamps.lock().is_empty() {
            self.start_failed.store(true, Relaxed);
            self.start_err_wake.notify_waiters();
        }
    }

    pub fn last_attempt_error(&self) -> Option<String> {
        self.start_err.lock().clone()
    }

    /// Resolves with the error of an attempt that ended the start, if one did.
    pub async fn start_failure(&self) -> String {
        loop {
            let n = self.start_err_wake.notified();
            tokio::pin!(n);
            n.as_mut().enable();
            if self.start_failed.load(Relaxed) {
                return self.start_err.lock().clone().unwrap_or_default();
            }
            n.await;
        }
    }

    /// Resolves once at least `n` legs have joined.
    pub async fn all_joined(&self, n: usize) {
        loop {
            let w = self.join_wake.notified();
            tokio::pin!(w);
            w.as_mut().enable();
            if self.stamps.lock().len() >= n {
                return;
            }
            w.await;
        }
    }

    /// Milliseconds since this session began: `[START]`'s clock outside the simulation.
    pub fn age_ms(&self) -> u64 {
        self.born.elapsed().as_millis() as u64
    }

    /// Server: undo [`Self::establish`] when the reply never went out.
    pub fn forget(&self, token: &Token) {
        let mut t = self.token.lock();
        if t.as_ref() == Some(token) {
            *t = None;
        }
    }

    /// Admit a join's symbol size against the session's (ADR-0089 decision 7): the first one establishes it,
    /// every later one must equal it. `Err(established)` on a mismatch.
    pub fn admit_size(&self, size: u16) -> Result<u16, u16> {
        match self.size.compare_exchange(0, size, Relaxed, Relaxed) {
            Ok(_) => Ok(size),
            Err(established) if established == size => Ok(size),
            Err(established) => Err(established),
        }
    }

    /// Server: undo the admission that established `size` when the reply never left (as [`Self::forget`] does the
    /// token): a later client may then establish another.
    pub fn unadmit_size(&self, size: u16) {
        let _ = self.size.compare_exchange(size, 0, Relaxed, Relaxed);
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
        {
            let mut st = self.stamps.lock();
            if self.started.load(Relaxed) && !st.contains_key(&path) && self.unjoined_at_start.lock().contains(&path) {
                self.late.lock().insert(path);
            }
            st.insert(path, us);
        }
        self.join_wake.notify_waiters();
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

    /// The proof is HMAC-SHA256 over the domain byte then the exporter: vectors computed with Python's `hmac`
    /// (token 1..=16, or the key `ab` x 32; exporter 100..=131; domain 1 for the key, 2 for a token).
    #[test]
    fn proof_vectors() {
        let token: Token = core::array::from_fn(|i| i as u8 + 1);
        let exporter: [u8; 32] = core::array::from_fn(|i| i as u8 + 100);
        let want = h("1577373b311c6cd5ffc9cc0914a28021957b98b0d31adeb09913eb9a4a3262c2");
        assert_eq!(proof(Domain::Token, &token, &exporter).to_vec(), want);
        assert!(verify(Domain::Token, &token, &exporter, &proof(Domain::Token, &token, &exporter)));
        // The same key and exporter under the other domain: another proof (and not the old, unseparated one).
        let other = h("8e044db5a7e667c9ff796d3bfe5cf30356bf3732f11b44d36ac04de5e7141030");
        assert_eq!(proof(Domain::Psk, &token, &exporter).to_vec(), other);
        assert!(!verify(Domain::Psk, &token, &exporter, &proof(Domain::Token, &token, &exporter)));
        assert!(!verify(Domain::Token, &token, &exporter, &proof(Domain::Psk, &token, &exporter)));
        let psk = Psk::from_hex(&"ab".repeat(32)).unwrap();
        let want = h("d665fc91cfb210fa08737703f2b1052977eb5effc8439ac9e4351d22f1d9fb66");
        assert_eq!(proof(Domain::Psk, psk.bytes(), &exporter).to_vec(), want);
    }

    #[test]
    fn verify_refuses_a_wrong_token_exporter_or_proof() {
        let token: Token = [7; 16];
        let ex: [u8; 32] = [9; 32];
        let p = proof(Domain::Token, &token, &ex);
        assert!(!verify(Domain::Token, &[8; 16], &ex, &p), "wrong token");
        assert!(!verify(Domain::Token, &token, &[10; 32], &p), "another connection's exporter (a replay)");
        let mut bad = p;
        bad[31] ^= 1;
        assert!(!verify(Domain::Token, &token, &ex, &bad), "flipped bit");
        assert!(!verify(Domain::Token, &token, &ex, &[0; 32]), "zero proof");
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
        let p = proof(Domain::Psk, k.bytes(), &ex);
        assert!(verify(Domain::Psk, k.bytes(), &ex, &p));
        assert!(!verify(Domain::Psk, Psk::insecure().bytes(), &ex, &p));
        assert!(!verify(Domain::Psk, k.bytes(), &ex, &proof(Domain::Psk, Psk::insecure().bytes(), &ex)));
    }

    /// An all-zero key and the public `--insecure` key are no key: refused as a `psk_file`'s content.
    #[test]
    fn a_zero_key_and_the_public_key_are_refused() {
        let zeros = Psk::from_hex(&"00".repeat(32)).unwrap_err().to_string();
        assert!(zeros.contains("all zeros"), "{zeros}");
        let public = Psk::from_hex(&hex::encode(INSECURE_KEY)).unwrap_err().to_string();
        assert!(public.contains("public"), "{public}");
        assert!(Psk::from_hex(&"01".repeat(32)).is_ok());
    }

    /// On unix a key file its group or others can read is refused, with the fix named; `chmod 600` passes.
    #[cfg(unix)]
    #[test]
    fn a_key_file_open_to_group_or_others_is_refused() {
        use std::os::unix::fs::PermissionsExt;
        let dir = std::env::temp_dir().join(format!("rp-keyfile-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("key");
        std::fs::write(&path, "ab".repeat(32)).unwrap();
        for mode in [0o644, 0o640, 0o604, 0o660] {
            std::fs::set_permissions(&path, std::fs::Permissions::from_mode(mode)).unwrap();
            let e = Psk::load(&path).unwrap_err().to_string();
            assert!(e.contains("chmod 600"), "mode {mode:o}: {e}");
        }
        for mode in [0o600, 0o400] {
            std::fs::set_permissions(&path, std::fs::Permissions::from_mode(mode)).unwrap();
            assert!(Psk::load(&path).is_ok(), "mode {mode:o}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// ADR-0089 decision 3: a token-less caller of `opener` takes the one PSK slot; a second waits, and wakes when
    /// the guard drops (it takes the slot) or when the token is adopted (it gets the token, the slot still held).
    #[tokio::test]
    async fn the_opener_slot_is_taken_once_and_wakes_on_a_drop_and_on_adopt() {
        use std::time::Duration;
        let s = std::sync::Arc::new(Session::default());
        let Key::Psk(first) = s.opener().await else { panic!("no token: the first caller proves the key") };
        let wait = |s: &std::sync::Arc<Session>| {
            let s = s.clone();
            tokio::spawn(async move { s.opener().await })
        };
        let second = wait(&s);
        tokio::time::sleep(Duration::from_millis(50)).await;
        assert!(!second.is_finished(), "a second token-less caller waits for the slot");
        drop(first);
        let Key::Psk(second) = tokio::time::timeout(Duration::from_secs(2), second).await.expect("the drop wakes it").unwrap() else {
            panic!("still no token: the freed slot is the second caller's")
        };
        let third = wait(&s);
        tokio::time::sleep(Duration::from_millis(50)).await;
        assert!(!third.is_finished(), "the slot is held again");
        s.adopt([9; 16]);
        let Key::Token(t) = tokio::time::timeout(Duration::from_secs(2), third).await.expect("adopt wakes it").unwrap() else {
            panic!("a token exists: no slot is needed")
        };
        assert_eq!(t, [9; 16]);
        drop(second);
        assert!(matches!(s.opener().await, Key::Token(_)), "with a token the opener returns it at once, taking no slot");
    }

    /// ADR-0089 decision 7: the first join's size is the session's; a later join must equal it.
    #[test]
    fn admit_size_establishes_once_and_refuses_another() {
        let s = Session::default();
        assert_eq!(s.size(), 0);
        assert_eq!(s.admit_size(1200), Ok(1200));
        assert_eq!(s.admit_size(1200), Ok(1200), "the same size again is admitted");
        assert_eq!(s.admit_size(512), Err(1200), "another size is refused with the established one");
        s.unadmit_size(512);
        assert_eq!(s.size(), 1200, "undoing a size that was not established changes nothing");
        s.unadmit_size(1200);
        assert_eq!(s.admit_size(512), Ok(512), "an undone admission leaves the next client free to establish");
    }

    /// A leg has joined from its first stamp on; `first_join` is the earliest stamp and `all_joined` counts them.
    #[tokio::test]
    async fn joins_are_the_stamps() {
        use std::time::Duration;
        let s = std::sync::Arc::new(Session::default());
        assert!(!s.is_joined(1));
        let first = { let s = s.clone(); tokio::spawn(async move { s.first_join().await }) };
        let both = { let s = s.clone(); tokio::spawn(async move { s.all_joined(2).await }) };
        tokio::time::sleep(Duration::from_millis(20)).await;
        assert!(!first.is_finished() && !both.is_finished());
        s.stamp(1, 500);
        assert_eq!(tokio::time::timeout(Duration::from_secs(2), first).await.unwrap().unwrap(), 1);
        assert!(s.is_joined(1) && !s.is_joined(0));
        assert!(!both.is_finished());
        s.stamp(0, 900);
        tokio::time::timeout(Duration::from_secs(2), both).await.unwrap().unwrap();
        assert_eq!(s.first_join().await, 1, "the earliest stamp is the first join, whatever the leg ids");
    }

    /// A leg is late only if it is an initial leg that had not joined when the engine began: a leg that joined
    /// before, and a runtime `add_path` leg (not among the initial ones), are never held dead.
    #[test]
    fn only_an_initial_leg_unjoined_at_the_start_is_late() {
        let s = Session::default();
        s.stamp(0, 10);
        assert_eq!(s.begin_engine(&[0, 1]), vec![0]);
        s.stamp(0, 20); // a swap's stamp: not a first join
        s.stamp(1, 30); // the initial leg that was not joined
        s.stamp(5, 40); // a runtime path
        assert!(!s.is_late(0) && s.is_late(1) && !s.is_late(5), "late legs: {:?}", s.late_legs());
        assert_eq!(s.late_legs(), vec![1]);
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
