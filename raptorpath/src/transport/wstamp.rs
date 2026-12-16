//! DIAG BRANCH ONLY (window-diag, never merged): `[WSTAMP]`, the receiver owner's one-way delay per path.
//!
//! At the receiver's owner, each data datagram read from quinn records d = now_us() − send_timestamp_us.
//! Both peers run on one host in the soak rig, and `now_us` is (wall clock at first use + monotonic delta),
//! so the two processes' clocks agree to the NTP slew between their starts (well under 1 ms): d is the
//! absolute one-way delay from the sender's placement stamp to the receiver owner's read (sender dwell +
//! wire + receive kernel and quinn). Read beside `[LAT]` A_x (placement stamp to the receiver ENGINE's
//! arrival, min-subtracted): A_x − (d − min d) is the receiver's owner-to-engine lag. Observation only.

use std::sync::Mutex;

struct Path {
    id: u32,
    win: Vec<u64>,
    min: u64,
}

static G: Mutex<Vec<Path>> = Mutex::new(Vec::new());

/// One data datagram read on `path` with the sender's stamp `send_ts_us`.
pub(crate) fn record(path: u32, send_ts_us: u64) {
    let now = crate::net::now_us();
    let d = now.saturating_sub(send_ts_us);
    let mut g = G.lock().unwrap_or_else(|e| e.into_inner());
    let i = match g.iter().position(|p| p.id == path) {
        Some(i) => i,
        None => {
            g.push(Path { id: path, win: Vec::with_capacity(4096), min: u64::MAX });
            g.len() - 1
        }
    };
    let p = &mut g[i];
    p.min = p.min.min(d);
    if p.win.len() < 1 << 16 {
        p.win.push(d);
    }
}

/// The window's tokens (` p<id>:n= mean= p10= p50= p90= p99= min=` in µs), and resets the window.
pub(crate) fn take() -> Option<String> {
    let mut g = G.lock().unwrap_or_else(|e| e.into_inner());
    if g.is_empty() {
        return None;
    }
    g.sort_by_key(|p| p.id);
    let mut s = String::new();
    for p in g.iter_mut() {
        let mut w = std::mem::take(&mut p.win);
        if w.is_empty() {
            s.push_str(&format!(" p{}:n=0", p.id));
            continue;
        }
        w.sort_unstable();
        let q = |f: f64| w[((w.len() - 1) as f64 * f) as usize];
        let mean = w.iter().sum::<u64>() / w.len() as u64;
        s.push_str(&format!(
            " p{}:n={} mean={} p10={} p50={} p90={} p99={} min={}",
            p.id,
            w.len(),
            mean,
            q(0.1),
            q(0.5),
            q(0.9),
            q(0.99),
            p.min
        ));
        p.win = w;
        p.win.clear();
    }
    Some(s)
}
