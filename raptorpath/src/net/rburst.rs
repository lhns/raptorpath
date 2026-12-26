//! `[RBURST]` — how the receiver's order logic hands packets to the TUN, and how they cross the kernel TUN
//! (docs/direction.md; the release burst behind the TUN TX drops).
//!
//! One line per kind per unix second (CLOCK_REALTIME, one host clock with the rig's samplers):
//!
//! ```text
//!   [RBURST] k=rd  s=<unix s> sum=<1000 per-ms counts> wmax=<1000 per-ms µs>   packets the reader took from the kernel TUN
//!   [RBURST] k=wr  s=<unix s> sum=<1000 per-ms counts> wmax=<1000 per-ms µs>   packets whose write to the kernel TUN returned
//!   `wmax`: per ms, the longest await (`read` / `write_all`, from call to return, idle waiting included) among the ones that completed in that ms.
//!   [RBURST] k=rel s=<unix s> sum=<..> max=<..> ev=<events> pk=<packets> by=<bytes>
//!            trig=F:n,B:n,S:n,O:n,E:n am=<age misses> mx=<pkts>/<age_us>/<bytes> h=<size>.<age>:<count>;...
//! ```
//!
//! Values are comma-separated decimals, a run of k >= 2 zeros written `0*k`; bin i is ms i of the second.
//! `rel`: a release EVENT is one iteration of the receiver loop that handed >= 1 packet to the consumer
//! (no grouping constant). `sum`/`max` are, per ms, the packets released and the largest event's packets
//! (an event is binned at its close). `trig` counts packets per site: F frontier drain and its cascade, B a
//! buffered symbol's releases, S order-hold sweep, O unordered (H = 0) window delivery, E hold expiry.
//! The age of an event is the largest, over its packets, of now minus the buffering instant of the packet's
//! symbol (0 if not buffered; `am` counts packets whose symbol was expected in the buffer and was not).
//! `h` is the histogram of events: size bucket floor(log2(pkts)) capped at 12, age bucket 0 for < 1 ms else
//! 1 + floor(log2(age_ms)) capped at 10; nonzero cells only. Packets a full channel held and later re-sent
//! are not new releases and are not counted.
//!
//! Armed once per process, only when a kernel TUN is created with `RWM_DIAG` and `RWM_RBURST` on. Unarmed,
//! every site is a branch on a local `Option` (or one `OnceLock::get` at task start): no clock read, no
//! allocation, no line. The sim's memory devices never arm it. Nothing here is read by a decision.

use std::sync::OnceLock;
use std::time::Instant;

use super::flow_order::Released;
use super::reorder::ReorderBuffer;

static RB: OnceLock<()> = OnceLock::new();

/// The marker, when armed.
#[inline]
pub(crate) fn get() -> Option<&'static ()> {
    RB.get()
}

pub(crate) fn wall_us() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_micros() as u64)
}

/// Arm from the environment (the kernel TUN's creation calls this once): `RWM_DIAG` and `RWM_RBURST` on.
pub(crate) fn arm_from_env() -> anyhow::Result<()> {
    if !crate::config::env_flag("RWM_DIAG", false) || !crate::config::env_flag("RWM_RBURST", false) {
        return Ok(());
    }
    if RB.set(()).is_ok() {
        // The two reads bracket nothing else; their order is fixed so the script's offset has one sign convention.
        let e = super::now_us();
        let w = wall_us();
        crate::readout!("[RBURST] ev=arm eng_us={e} wall_us={w}");
    }
    Ok(())
}

/// `v` as comma-separated decimals, a run of k >= 2 zeros as `0*k`.
pub(crate) fn encode_series(v: &[u32]) -> String {
    let mut out = String::new();
    let mut i = 0;
    while i < v.len() {
        let mut j = i;
        if v[i] == 0 {
            while j < v.len() && v[j] == 0 {
                j += 1;
            }
        }
        if !out.is_empty() {
            out.push(',');
        }
        if j - i >= 2 {
            out.push_str(&format!("0*{}", j - i));
        } else {
            out.push_str(&v[i].to_string());
            j = i + 1;
        }
        i = j;
    }
    out
}

/// Per-ms bins of one unix second, owned by one producer task.
pub(crate) struct MsSeries {
    kind: &'static str,
    sec: u64,
    started: bool,
    sum: Vec<u32>,
    max: Option<Vec<u32>>,
    /// Per ms, the longest await in µs among the operations that completed in that ms (`rd`, `wr`).
    wmax: Option<Vec<u32>>,
}

impl MsSeries {
    pub(crate) fn new(kind: &'static str, with_max: bool) -> Self {
        Self { kind, sec: 0, started: false, sum: vec![0; 1000], max: with_max.then(|| vec![0; 1000]), wmax: None }
    }

    /// A series that also keeps `wmax` (the TUN reader and writer).
    pub(crate) fn timed(kind: &'static str) -> Self {
        Self { wmax: Some(vec![0; 1000]), ..Self::new(kind, false) }
    }

    /// Move to the second of `wall_us`; the finished second's line (without extra fields) when it differs.
    fn roll_to(&mut self, wall_us: u64) -> Option<String> {
        let sec = wall_us / 1_000_000;
        if self.started && sec == self.sec {
            return None;
        }
        let done = self.started.then(|| {
            let mut l = format!("[RBURST] k={} s={} sum={}", self.kind, self.sec, encode_series(&self.sum));
            if let Some(m) = &self.max {
                l.push_str(&format!(" max={}", encode_series(m)));
            }
            if let Some(m) = &self.wmax {
                l.push_str(&format!(" wmax={}", encode_series(m)));
            }
            l
        });
        self.sum.iter_mut().for_each(|x| *x = 0);
        for m in [&mut self.max, &mut self.wmax].into_iter().flatten() {
            m.iter_mut().for_each(|x| *x = 0);
        }
        self.sec = sec;
        self.started = true;
        done
    }

    fn bin(&mut self, wall_us: u64, n: u32) {
        let i = ((wall_us / 1000) % 1000) as usize;
        self.sum[i] += n;
        if let Some(m) = &mut self.max {
            m[i] = m[i].max(n);
        }
    }

    /// Count `n` at `wall_us`; emits the finished second when this call lands in a later one.
    pub(crate) fn add(&mut self, wall_us: u64, n: u32) {
        self.add_timed(wall_us, n, 0);
    }

    /// [`add`](Self::add) for an operation whose await took `dur_us`.
    pub(crate) fn add_timed(&mut self, wall_us: u64, n: u32, dur_us: u64) {
        if let Some(l) = self.roll_to(wall_us) {
            crate::readout!("{l}");
        }
        self.bin(wall_us, n);
        if let Some(m) = &mut self.wmax {
            let i = ((wall_us / 1000) % 1000) as usize;
            m[i] = m[i].max(dur_us.min(u32::MAX as u64) as u32);
        }
    }
}

/// The sites that hand packets on, in the order of the `trig=` field.
#[derive(Clone, Copy)]
pub(crate) enum Trig {
    F,
    B,
    S,
    O,
    E,
}

const TRIGS: [char; 5] = ['F', 'B', 'S', 'O', 'E'];
const SIZE_B: usize = 13;
const AGE_B: usize = 11;

fn size_bucket(pk: u32) -> usize {
    ((31 - pk.max(1).leading_zeros()) as usize).min(SIZE_B - 1)
}

fn age_bucket(age_us: u64) -> usize {
    if age_us < 1000 {
        0
    } else {
        (1 + (63 - (age_us / 1000).leading_zeros()) as usize).min(AGE_B - 1)
    }
}

/// The receiver loop's gauge: the open event and the open second's totals.
pub(crate) struct RelGauge {
    ms: MsSeries,
    // Open event.
    pk: u32,
    by: u64,
    age_us: u64,
    // Open second.
    ev: u64,
    pk_s: u64,
    by_s: u64,
    trig: [u64; 5],
    trig_ev: [u32; 5],
    am: u64,
    mx: (u32, u64, u64),
    hist: [[u32; AGE_B]; SIZE_B],
}

impl RelGauge {
    pub(crate) fn new() -> Self {
        Self {
            ms: MsSeries::new("rel", true),
            pk: 0,
            by: 0,
            age_us: 0,
            ev: 0,
            pk_s: 0,
            by_s: 0,
            trig: [0; 5],
            trig_ev: [0; 5],
            am: 0,
            mx: (0, 0, 0),
            hist: [[0; AGE_B]; SIZE_B],
        }
    }

    /// Count `pk` packets of `by` bytes handed on by `t` in the open event, the oldest held `age_us`.
    pub(crate) fn note(&mut self, t: Trig, pk: u32, by: u64, age_us: u64) {
        self.pk += pk;
        self.by += by;
        self.age_us = self.age_us.max(age_us);
        self.trig_ev[t as usize] += pk;
    }

    /// [`note`](Self::note) for released packets. A packet's symbol is looked up in `front` (the symbols the
    /// frontier drained this iteration, ascending, with their buffering instants) and then in `buf`.
    /// A miss counts only when a buffer exists.
    pub(crate) fn note_released(
        &mut self,
        t: Trig,
        rel: &[Released],
        front: &[(u64, Instant)],
        buf: Option<&ReorderBuffer>,
        now: Instant,
    ) {
        let (mut by, mut age) = (0u64, 0u64);
        for r in rel {
            by += r.pkt.len() as u64;
            let at = front
                .binary_search_by_key(&r.seq, |&(s, _)| s)
                .ok()
                .map(|i| front[i].1)
                .or_else(|| buf.and_then(|b| b.buffered_at(r.seq)));
            match at {
                Some(at) => age = age.max(now.saturating_duration_since(at).as_micros() as u64),
                None if buf.is_some() => self.am += 1,
                None => {}
            }
        }
        self.note(t, rel.len() as u32, by, age);
    }

    /// Close the open event (one iteration of the receiver loop ended or a new one begins).
    pub(crate) fn close_event(&mut self) {
        if self.pk == 0 {
            return;
        }
        let w = wall_us();
        if let Some(mut l) = self.ms.roll_to(w) {
            l.push_str(&self.second_fields());
            crate::readout!("{l}");
            self.reset_second();
        }
        self.ms.bin(w, self.pk);
        self.ev += 1;
        self.pk_s += self.pk as u64;
        self.by_s += self.by;
        for i in 0..5 {
            self.trig[i] += self.trig_ev[i] as u64;
        }
        if self.pk > self.mx.0 {
            self.mx = (self.pk, self.age_us, self.by);
        }
        self.hist[size_bucket(self.pk)][age_bucket(self.age_us)] += 1;
        self.pk = 0;
        self.by = 0;
        self.age_us = 0;
        self.trig_ev = [0; 5];
    }

    fn second_fields(&self) -> String {
        let trig: Vec<String> = TRIGS.iter().zip(self.trig).map(|(c, n)| format!("{c}:{n}")).collect();
        let mut h = Vec::new();
        for (s, row) in self.hist.iter().enumerate() {
            for (a, &n) in row.iter().enumerate() {
                if n > 0 {
                    h.push(format!("{s}.{a}:{n}"));
                }
            }
        }
        format!(
            " ev={} pk={} by={} trig={} am={} mx={}/{}/{} h={}",
            self.ev, self.pk_s, self.by_s, trig.join(","), self.am, self.mx.0, self.mx.1, self.mx.2, h.join(";")
        )
    }

    fn reset_second(&mut self) {
        self.ev = 0;
        self.pk_s = 0;
        self.by_s = 0;
        self.trig = [0; 5];
        self.am = 0;
        self.mx = (0, 0, 0);
        self.hist = [[0; AGE_B]; SIZE_B];
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn decode(s: &str) -> Vec<u32> {
        let mut v = Vec::new();
        for t in s.split(',') {
            match t.split_once("*") {
                Some((z, k)) => {
                    assert_eq!(z, "0");
                    v.extend(std::iter::repeat(0).take(k.parse().unwrap()));
                }
                None => v.push(t.parse().unwrap()),
            }
        }
        v
    }

    #[test]
    fn series_round_trip() {
        let mut a = vec![0u32; 1000];
        assert_eq!(encode_series(&a), "0*1000");
        a[0] = 3;
        a[1] = 0;
        a[2] = 5;
        a[5] = 7;
        a[999] = 1;
        let e = encode_series(&a);
        assert!(e.starts_with("3,0,5,0*2,7,0*"), "{e}");
        assert_eq!(decode(&e), a);
        for v in [vec![0], vec![0, 0], vec![1, 0, 0, 0, 2], vec![4, 4, 0, 1]] {
            assert_eq!(decode(&encode_series(&v)), v);
        }
    }

    #[test]
    fn buckets() {
        assert_eq!([1, 2, 3, 4, 4095, 4096, 99999].map(size_bucket), [0, 1, 1, 2, 11, 12, 12]);
        assert_eq!([0, 999, 1000, 1999, 2000, 511_999, 512_000, 9_000_000].map(age_bucket), [0, 0, 1, 1, 2, 9, 10, 10]);
    }

    #[test]
    fn series_rolls_per_second() {
        let mut s = MsSeries::new("rd", false);
        assert!(s.roll_to(5_000_000).is_none());
        s.bin(5_000_000 + 2_000, 2);
        s.bin(5_999_999, 1);
        let l = s.roll_to(6_000_000).unwrap();
        assert!(l.starts_with("[RBURST] k=rd s=5 sum=0*2,2,0*996,1"), "{l}");
        assert!(s.roll_to(6_500_000).is_none());
    }

    #[test]
    fn timed_series_keeps_the_longest_await_per_ms() {
        let mut s = MsSeries::timed("rd");
        assert!(s.roll_to(5_000_000).is_none());
        for (w, d) in [(5_000_100u64, 40u64), (5_000_900, 700), (5_001_000, 9)] {
            s.bin(w, 1);
            let i = ((w / 1000) % 1000) as usize;
            let m = s.wmax.as_mut().unwrap();
            m[i] = m[i].max(d as u32);
        }
        let l = s.roll_to(6_000_000).unwrap();
        assert!(l.contains("sum=2,1,0*998"), "{l}");
        assert!(l.ends_with("wmax=700,9,0*998"), "{l}");
    }
}
