//! Engine source deny test for the NO-MODE-SWITCH invariant (CLAUDE.md;
//! ADR-0084 Amendment 1 item 2, Amendment 3 decision 1): no comparison on the
//! retention ρ, or on a bit derived from it, selects a branch in engine code.
//!
//! The ρ < 1 seat is deleted (ADR-0098 decision 8 (b)): every stream retains
//! until acknowledged, so the engine has no ρ to compare and no bit derived
//! from it. What the scan still sees is the removed-key tombstone
//! (`window_reliable`, ADR-0084 Amendment 1 item 6, ADR-0098): the TOML key,
//! the hidden CLI flag, their overlay plumbing and the startup error in
//! `config::resolve`. So:
//!
//! (a) **ρ itself.** A comparison operator with a retention-ρ identifier
//!     (`RHO`) in either operand, a `match` on one, an ordering method
//!     (`partial_cmp`, `total_cmp`, `lt`, ...) on one, and the binding of a
//!     bare ρ value to a name outside `RHO` (`let r = window_rho;`) all fail,
//!     outside the bodies in `RHO_ALLOWED` (empty today).
//! (b) **The bit.** Every occurrence of an identifier in `BIT` (or containing
//!     `rho1_debt`) is attributed to its file and enclosing fn, struct or
//!     macro. The counts must equal `DEBT` exactly: a new reader fails, a rise
//!     fails, and a fall fails until the table is lowered in the same commit.
//!     Plumbing is counted.
//!
//! `ACCEPTED` is empty: Amendment 3's `rho1-debt-exception` rows named the
//! receiver's old arm, which is gone. The test still parses the ADR's block
//! and pins its row ceiling (ADR-0084 is frozen; ADR-0098 records the
//! retirement), and fails if a row is accepted again without a new ADR.
//!
//! `DEBT` and `RHO_DEBT` are NOT accepted exceptions. They are the recorded
//! debt CLAUDE.md requires to be bounded by a test: the tombstone's own
//! occurrences, and the healing fraction named `rho`. They may only shrink:
//! their ceilings are pinned below.
//!
//! This is a tripwire, not a proof. It sees the bit's own names and the
//! lines that derive other names from it, but not a ρ value passed as an
//! argument to a parameter of another name. Review owns those.

use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

mod src_scan;
use src_scan::*;

/// Retention-ρ identifiers (Amendment 1 item 2 (a)).
const RHO: &[&str] = &["rho", "window_rho", "contract_rho", "recv_rho", "peer_rho"];

/// The only bodies allowed to compare ρ: (file, fn). Each is defined at most
/// once. None today: the engine has no ρ.
const RHO_ALLOWED: &[(&str, &str)] = &[];

/// The bit's names: the flag and its plumbing names (Amendment 1 item 2 (c)),
/// plus the two derived bits the ADR treated as the bit itself (`shed_on`,
/// `recv_shed_on`), so that none of them comes back. Identifiers containing
/// `rho1_debt` count too.
const BIT: &[&str] = &[
    "reliable",
    "window_reliable",
    "recv_window_reliable",
    "sender_window_reliable",
    "hold_on_full",
    "new_reliable",
    "shed_on",
    "recv_shed_on",
];

/// Accepted exceptions: (file, scope, count, Amendment 3 row fn, sites). Empty:
/// the receiver's arm they covered is deleted.
#[rustfmt::skip]
const ACCEPTED: &[(&str, &str, u32, &str, &str)] = &[];

/// Recorded debt on the bit: (file, scope, count, source). Only the removed
/// key's tombstone is left (ADR-0084 Am.1 item 6, ADR-0098): it keeps the TOML
/// field, the hidden CLI flag and the overlay plumbing so that setting it is a
/// startup error naming the removal, not an unknown-field error.
#[rustfmt::skip]
const DEBT: &[(&str, &str, u32, &str)] = &[
    ("config.rs", "RaptorpathConfig", 1, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): the TOML key"),
    ("config.rs", "merge", 3, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): the overlay merge"),
    ("config.rs", "resolve", 1, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): the startup error for any value"),
    ("main.rs", "PerfArgs", 1, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): --window-reliable"),
    ("main.rs", "RunArgs", 1, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): --window-reliable"),
    ("main.rs", "async_main", 1, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): the default overlay"),
    ("main.rs", "cmd_run", 2, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): the run overlay"),
    ("main.rs", "cmd_perf", 2, "tombstone (ADR-0084 Am.1 item 6, ADR-0098): the perf overlay"),
];

/// Recorded debt on ρ itself: (file, scope, count, source).
#[rustfmt::skip]
const RHO_DEBT: &[(&str, &str, u32, &str)] = &[
    ("net/late.rs", "lstar_us", 1, "the healing fraction ρ̂_heal, not retention: renamed `rho_heal` by Amendment 1 item 2 (a) / brief step 2"),
];

/// Ceilings: the debt lists may only shrink. Lower these with the tables;
/// never raise them (growing debt needs an owner decision in an ADR).
const DEBT_ROWS_MAX: usize = 8;
const DEBT_COUNT_MAX: u32 = 12;
const RHO_DEBT_COUNT_MAX: u32 = 1;
/// Amendment 3's block has 13 rows; it may only lose rows.
const EXCEPTION_ROWS_MAX: usize = 13;

const ADR: &str = "docs/adr/0084-every-verdict-reaches-the-receiver.md";

// ---------------------------------------------------------------- form (a)

fn is_rho(s: &str) -> bool {
    RHO.contains(&s)
}

fn has_rho(t: &[Kept], r: std::ops::Range<usize>) -> bool {
    t[r].iter().any(|k| is_rho(&k.s))
}

/// A bare ρ value: `[&|*]* (ident (.|::))* RHO [as TYPE]`.
fn is_bare_rho(t: &[Kept]) -> bool {
    let mut v: Vec<&str> = t.iter().map(|k| k.s.as_str()).collect();
    if v.len() >= 2 && v[v.len() - 2] == "as" {
        v.truncate(v.len() - 2);
    }
    while v.first().is_some_and(|s| *s == "&" || *s == "*") {
        v.remove(0);
    }
    if !v.last().is_some_and(|s| is_rho(s)) {
        return false;
    }
    v.iter().enumerate().all(|(i, s)| {
        if i % 2 == 0 {
            is_ident(s)
        } else {
            *s == "." || *s == "::"
        }
    })
}

/// Form (a) findings in one file: (scope, line, what).
fn rho_findings(t: &[Kept]) -> Vec<(String, usize, String)> {
    let g = generic_brackets(t);
    let mut out = Vec::new();
    let mut hit =
        |k: usize, what: &str| out.push((t[k].scope.clone(), t[k].line, what.to_string()));
    for k in 0..t.len() {
        let s = t[k].s.as_str();
        if CMP.contains(&s) && !g[k] {
            if has_rho(t, left_operand(t, &g, k)) || has_rho(t, right_operand(t, &g, k)) {
                hit(k, &format!("comparison `{s}` on ρ"));
            }
        } else if s == "match" {
            let mut j = k + 1;
            let mut d = 0;
            while j < t.len() && !(d == 0 && t[j].s == "{") {
                match t[j].s.as_str() {
                    "(" | "[" => d += 1,
                    ")" | "]" => d -= 1,
                    _ => {}
                }
                j += 1;
            }
            if has_rho(t, k + 1..j) {
                hit(k, "`match` on ρ");
            }
        } else if ORDER_METHODS.contains(&s)
            && k > 0
            && t[k - 1].s == "."
            && t.get(k + 1).is_some_and(|x| x.s == "(")
        {
            if has_rho(t, left_operand(t, &g, k - 1)) || has_rho(t, right_operand(t, &g, k)) {
                hit(k, &format!("`.{s}` on ρ"));
            }
        } else if s == "=" || s == ":" {
            // `name = <bare ρ>` / `name: <bare ρ>` / `let name[: T] = <bare ρ>`.
            let r = value_after(t, k);
            if r.is_empty() || !is_bare_rho(&t[r]) {
                continue;
            }
            // The statement start decides the bound name.
            let mut j = k;
            let mut d = 0;
            while j > 0 {
                match t[j - 1].s.as_str() {
                    ")" | "]" | ">" => d += 1,
                    "(" | "[" | "<" if d > 0 => d -= 1,
                    ";" | "{" | "}" | "," | "(" | "[" if d == 0 => break,
                    _ => {}
                }
                j -= 1;
            }
            let name = if t[j].s == "let" {
                t[j + 1..k]
                    .iter()
                    .map(|x| x.s.as_str())
                    .find(|x| is_ident(x) && *x != "mut" && *x != "ref")
            } else {
                k.checked_sub(1)
                    .map(|p| t[p].s.as_str())
                    .filter(|x| is_ident(x))
            };
            if let Some(name) = name {
                if !is_rho(name) {
                    hit(k, &format!("ρ bound to `{name}`"));
                }
            }
        }
    }
    out
}

// ---------------------------------------------------------------- the walk

fn is_bit(s: &str) -> bool {
    BIT.contains(&s) || s.contains("rho1_debt")
}

#[derive(Default)]
struct Report {
    files: usize,
    /// (file, scope) → bit identifier count.
    bit: BTreeMap<(String, String), u32>,
    /// (file, scope) → form (a) findings as "line: what".
    rho: BTreeMap<(String, String), Vec<String>>,
    /// fn name → definition count, for the `RHO_ALLOWED` bodies.
    defs: BTreeMap<String, u32>,
}

fn scan(root: &Path) -> Report {
    let mut rep = Report::default();
    for (r, fs_) in walk(root) {
        rep.files += 1;
        for (i, k) in fs_.toks.iter().enumerate() {
            if is_bit(&k.s) {
                *rep.bit.entry((r.clone(), k.scope.clone())).or_default() += 1;
            }
            if i > 0 && fs_.toks[i - 1].s == "fn" && RHO_ALLOWED.iter().any(|a| a.1 == k.s) {
                *rep.defs.entry(k.s.clone()).or_default() += 1;
            }
        }
        for (scope, line, what) in rho_findings(&fs_.toks) {
            if RHO_ALLOWED.iter().any(|a| a.0 == r && a.1 == scope) {
                continue;
            }
            rep.rho
                .entry((r.clone(), scope))
                .or_default()
                .push(format!("{line}: {what}"));
        }
    }
    rep
}

/// (file, fn) rows of Amendment 3's `rho1-debt-exception` block.
fn exception_rows(adr: &str) -> Vec<(String, String)> {
    let start = adr
        .find("<!-- rho1-debt-exception")
        .expect("rho1-debt-exception block in the ADR");
    let end = adr[start..]
        .find("<!-- /rho1-debt-exception")
        .expect("block end")
        + start;
    adr[start..end]
        .lines()
        .filter(|l| l.contains('|') && !l.contains("<!--"))
        .map(|l| {
            let c: Vec<&str> = l.split('|').map(str::trim).collect();
            (c[0].to_string(), c[1].to_string())
        })
        .collect()
}

#[test]
fn engine_source_has_no_unaccepted_rho_branch() {
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR"));
    let src = manifest.join("src");
    let rep = scan(&src);
    assert!(
        rep.files >= 50,
        "walk visited only {} files under {}",
        rep.files,
        src.display()
    );

    // The accepted list is the ADR's, and it never grows.
    let adr = fs::read_to_string(manifest.parent().unwrap().join(ADR)).expect("read the ADR");
    let rows = exception_rows(&adr.replace("\r\n", "\n"));
    assert!(
        !rows.is_empty(),
        "parsed no row of the rho1-debt-exception block"
    );
    assert!(
        rows.len() <= EXCEPTION_ROWS_MAX,
        "the rho1-debt-exception block grew to {} rows: growing it needs a new ADR",
        rows.len()
    );
    assert!(
        ACCEPTED.is_empty(),
        "no exception is used any more (ADR-0098 (b)); accepting one again needs a new ADR"
    );
    for (file, scope, _, row, _) in ACCEPTED {
        assert!(
            rows.iter().any(|(f, r)| f == file && r == row),
            "ACCEPTED {file} {scope} maps to `{row}`, which is no row of the ADR's block"
        );
    }

    // Debt only shrinks.
    let debt_sum: u32 = DEBT.iter().map(|d| d.2).sum();
    assert!(
        DEBT.len() <= DEBT_ROWS_MAX && debt_sum <= DEBT_COUNT_MAX,
        "DEBT grew past its ceiling"
    );
    let rho_sum: u32 = RHO_DEBT.iter().map(|d| d.2).sum();
    assert!(
        rho_sum <= RHO_DEBT_COUNT_MAX,
        "RHO_DEBT grew past its ceiling"
    );

    for (name, n) in &rep.defs {
        assert!(
            *n <= 1,
            "`fn {name}` (an allowlisted ρ body) is defined {n} times"
        );
    }

    // Form (a).
    let mut want_rho: BTreeMap<(String, String), u32> = BTreeMap::new();
    for (f, s, n, _) in RHO_DEBT {
        *want_rho.entry((f.to_string(), s.to_string())).or_default() += n;
    }
    let got_rho: BTreeMap<(String, String), u32> = rep
        .rho
        .iter()
        .map(|(k, v)| (k.clone(), v.len() as u32))
        .collect();
    let mut fails = Vec::new();
    if got_rho != want_rho {
        fails.push(format!(
            "form (a): a comparison or alias on ρ outside the accepted bodies.\nfound:\n{}\n\
             RHO_DEBT pins:\n{want_rho:?}",
            rep.rho
                .iter()
                .map(|((f, s), v)| format!("  {f} {s}: {}", v.join("; ")))
                .collect::<Vec<_>>()
                .join("\n")
        ));
    }

    // Form (b): the ratchet.
    let mut want: BTreeMap<(String, String), u32> = BTreeMap::new();
    for (f, s, n, _, _) in ACCEPTED {
        *want.entry((f.to_string(), s.to_string())).or_default() += n;
    }
    for (f, s, n, _) in DEBT {
        *want.entry((f.to_string(), s.to_string())).or_default() += n;
    }
    if rep.bit != want {
        let mut diff = Vec::new();
        for k in want
            .keys()
            .chain(rep.bit.keys())
            .collect::<std::collections::BTreeSet<_>>()
        {
            let (w, g) = (
                want.get(k).copied().unwrap_or(0),
                rep.bit.get(k).copied().unwrap_or(0),
            );
            if w != g {
                diff.push(format!("  {} {}: table {w}, tree {g}", k.0, k.1));
            }
        }
        let table: Vec<String> = rep
            .bit
            .iter()
            .map(|((f, s), n)| format!("    (\"{f}\", \"{s}\", {n}, \"\"),"))
            .collect();
        fails.push(format!(
            "form (b): the bit's readers differ from ACCEPTED + DEBT. A new reader of a ρ-derived bit \
             fails; a removed one lowers its row in the same commit.\n{}\n\ntree counts:\n{}",
            diff.join("\n"),
            table.join("\n")
        ));
    }
    assert!(fails.is_empty(), "{}", fails.join("\n\n"));
}

#[test]
fn the_scan_is_not_vacuous() {
    // (file, source, expected (a) finding count). Nested, so recursion runs.
    let planted: &[(&str, &str, usize)] = &[
        ("a/f0.rs", "fn f(rho: f64) -> bool { rho == 1.0 }", 1),
        ("a/f1.rs", "fn f(rho: f64) { if rho < 1.0 {} }", 1),
        ("a/f2.rs", "fn f(c: &C) { let reliable = c.contract_rho >= 1.0; }", 1),
        ("a/f3.rs", "fn f(c: &C) { if 1.0 > c.window_rho {} }", 1),
        ("a/f4.rs", "fn f(c: &C) { let r = c.window_rho; if r < 1.0 {} }", 1),
        ("a/f5.rs", "fn f(rho: f64) { if (1.0 - rho) * 3.0 > 0.5 {} }", 1),
        ("a/f6.rs", "fn f(rho: f64) { match rho.partial_cmp(&1.0) { _ => {} } }", 2),
        ("a/f7.rs", "fn f(rho: f64) { let _ = rho.total_cmp(&1.0); }", 1),
        ("a/f8.rs", "fn f(peer_rho: f64) -> bool { peer_rho.lt(&1.0) }", 1),
        ("a/f9.rs", "fn f(c: &C) -> S { S { r: c.recv_rho } }", 1),
        ("a/f10.rs", "fn f(rho: f64) -> u8 { if rho.clamp(0.0, 1.0) != 1.0 { 1 } else { 0 } }", 1),
        // No body is allowlisted any more (`RHO_ALLOWED` is empty): the former
        // allowlisted names are found like any other comparison on ρ.
        ("config.rs", "fn check_window_rho(rho: f64) -> bool { !(rho > 0.0 && rho <= 1.0) }", 2),
        ("net/rho_debt.rs", "pub(crate) fn rho1_debt_bit(rho: f64) -> bool { rho >= 1.0 }", 1),
        // Clean: continuous use, look-alikes, comments, strings, generics.
        (
            "a/clean.rs",
            "struct P { window_rho: Option<f64>, v: Vec<Vec<f64>> }\n\
             fn g<'a>(x: &'a str, rho: f64, rho_heal: f64, bar: f64) -> f64 {\n\
                 // if rho < 1.0 { }\n\
                 /* rho == 1.0 /* nested */ */\n\
                 let _s = \"rho < 1.0\"; let _r = r#\"rho >= 1\"#; let _c = '<';\n\
                 let rho = rho.clamp(0.0, 1.0); let contract_rho = rho;\n\
                 tracing::info!(rho = contract_rho);\n\
                 let p = P { window_rho: Some(contract_rho), v: Vec::<Vec<f64>>::new() };\n\
                 if rho_heal <= bar {}\n\
                 (1.0 - rho) * bar + rho * x.len() as f64\n\
             }\n",
            0,
        ),
        // A test module and a test-only file are skipped; their sibling is not.
        ("a/m.rs", "#[cfg(test)]\nmod t;\n#[cfg(all(test, unix))]\nmod inl { fn h(rho: f64) -> bool { rho < 1.0 } }\nfn k(rho: f64) -> bool { rho < 1.0 }\n", 1),
        ("a/m/t.rs", "fn h(rho: f64) -> bool { rho < 1.0 }", 0),
        ("tests.rs", "fn h(rho: f64) -> bool { rho < 1.0 }", 0),
    ];
    let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join("rho_deny_fixture");
    let _ = fs::remove_dir_all(&root);
    for (f, code, _) in planted {
        let p = root.join(f);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(p, code).unwrap();
    }
    let rep = scan(&root);
    assert_eq!(
        rep.files,
        planted.len() - 2,
        "the walk must visit every non-test fixture file"
    );
    for (f, code, want) in planted {
        let got: usize = rep
            .rho
            .iter()
            .filter(|((rf, _), _)| rf == f)
            .map(|(_, v)| v.len())
            .sum();
        assert_eq!(got, *want, "{f}: {code:?} -> {:?}", rep.rho);
    }
    let _ = fs::remove_dir_all(&root);

    // The ratchet attributes every bit identifier to its scope.
    let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join("rho_deny_bit_fixture");
    let _ = fs::remove_dir_all(&root);
    fs::create_dir_all(root.join("net")).unwrap();
    fs::write(
        root.join("net/x.rs"),
        "pub struct Buf { reliable: bool, n: u8 }\n\
         pub struct T(bool, u8);\n\
         impl Buf {\n\
             pub fn new_reliable() -> Self { Self { reliable: true, n: 0 } }\n\
             fn push(&mut self) { if !self.reliable { self.n += 1; } }\n\
         }\n\
         macro_rules! clamp { ($reliable:expr) => { if $reliable { 1 } else { 0 } }; }\n\
         fn run(window_reliable: bool) {\n\
             let recv_shed_on = !window_reliable; // reliable in a comment\n\
             let _s = \"reliable\";\n\
             fn inner(shed_on: bool) -> bool { shed_on }\n\
             let rho1_debt = recv_shed_on; let _ = (inner(rho1_debt), clamp!(rho1_debt));\n\
         }\n\
         #[cfg(test)]\nmod tests { fn t() { let reliable = true; } }\n",
    )
    .unwrap();
    let rep = scan(&root);
    let got: Vec<(String, u32)> = rep.bit.iter().map(|((_, s), n)| (s.clone(), *n)).collect();
    let want: Vec<(String, u32)> = [
        ("Buf", 1),
        ("clamp!", 2),
        ("inner", 2),
        ("new_reliable", 2),
        ("push", 1),
        ("run", 7),
    ]
    .iter()
    .map(|(s, n)| (s.to_string(), *n))
    .collect();
    assert_eq!(got, want, "bit attribution");
    let _ = fs::remove_dir_all(&root);
}
