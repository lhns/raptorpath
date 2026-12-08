//! Engine source deny test for the NO-MODE-SWITCH invariant (CLAUDE.md), the
//! hint and δ half: `rho_deny_list.rs` covers ρ. A protocol hint is a named
//! point on the dials (δ, ρ); no engine code may select a behaviour by which
//! hint it is, or by a threshold on δ. Proposed in
//! `docs/derivations/hint-keyed-continuous.md` §4.6.
//!
//! Four forms, each counted per (file, enclosing fn/struct/macro) in non-test
//! engine code (`raptorpath/src`), and each count pinned EXACTLY below, so a
//! new site fails, and a retired site fails until its row is lowered in the
//! same commit:
//!
//! (v) **Variant names.** Every `Realtime`, `Bulk` or `Auto` token (the
//!     `ProtocolHint` variants; no other type in the crate uses these names).
//!     This catches `==`, `!=`, `match`, `matches!`, `if let` and a hint passed
//!     as a literal, in one rule.
//! (c) **Hint comparisons.** A comparison operator (or an ordering method, or a
//!     `match` scrutinee) with a hint identifier (`hint`, `protocol_hint`,
//!     `*_hint`) in an operand.
//! (b) **The derived bit.** Every occurrence of a bit derived from the hint
//!     (`BIT`): `use_packing = hint == Realtime` and its readers. Plumbing is
//!     counted, as in the ρ test.
//! (d) **δ comparisons.** A comparison (or ordering method, or `match`) with a
//!     δ identifier in an operand: the dial (`DELTA`) and its shipped functions
//!     of δ, and the bare `delta` in the files where it names the dial
//!     (`DELTA_LOCAL`; elsewhere `delta` is a counter difference).
//!
//! Every row carries its exit (owner, 2026-12-08: all hint-keyed behaviour
//! goes) and the roadmap child of `model-fix-hint-keyed-paths` that owns it:
//! - `preset`: the hint only picks a dial default or names a dial anchor (the
//!   hint → δ map ζ, the ρ default, a constructor's default point, the
//!   parser). Allowed: it is the config-time definition of the named points.
//! - `delete`: the branch guards a legacy or Realtime-only path that goes.
//! - `slide`: the behaviour must become one formula continuous in the dial.
//! - `law`: δ inside a law's own comparison (a measured state against a
//!   δ-priced level that moves continuously with δ). Not a mode bit; listed
//!   by name so the owner sees it.
//!
//! `delete` and `slide` rows are recorded debt, never precedent (CLAUDE.md);
//! their sum only shrinks (`DEBT_COUNT_MAX`). `preset` and `law` rows only
//! shrink too (`ALLOWED_COUNT_MAX`): a new named-point read needs review.
//!
//! The behaviour twin is `sim_hint_identity.rs` (`#[ignore]`d until the debt
//! is gone): δ and ρ set explicitly, each hint, byte-identical traces. It
//! sees the sites this scan cannot (a hint read through another name).
//!
//! This is a tripwire, not a proof. It does not see a hint read through a
//! name outside the lists (`pol.symbol_size`, a value set from the hint, is
//! the P6 site's output, not counted at its readers), nor a δ passed to a
//! parameter of another name. Review owns those.

use std::collections::BTreeMap;
use std::path::Path;

mod src_scan;
use src_scan::*;

const VARIANTS: &[&str] = &["Realtime", "Bulk", "Auto"];

/// Bits derived from the hint (form (b)).
const BIT: &[&str] = &["use_packing"];

/// The dial δ and its shipped functions (form (d)).
const DELTA: &[&str] = &[
    "delta_price",
    "hint_delta_price",
    "copa_delta",
    "copa_delta_for_hint",
    "delta_override",
    "delta_base",
    "delta_budget_b",
    "delta_budget_b_of",
    "delta_b",
    "b_hint",
    "span_horizon_b",
    "bulkness",
    "bulkness_of_delta",
    "effective_bulkness",
    "zeta_of_delta",
    "tail_loss_scale",
    "queue_target_mult",
    "queue_mult",
];

/// Files where the bare `delta` names the dial.
const DELTA_LOCAL: &[&str] = &["scheduler/copa.rs", "net/late.rs", "control/fec_rate.rs", "gates.rs"];

/// (form, file, scope, count, exit, roadmap node, reason). Inventory on
/// `c9ef761c`; reasons cite `hint-keyed-continuous.md` (HKC) and the ledger.
#[rustfmt::skip]
const SITES: &[(&str, &str, &str, u32, &str, &str, &str)] = &[
    // The named points themselves.
    ("v", "control/fec_rate.rs", "ProtocolHint", 3, "preset", "rate-hint-inventory", "the enum's variants"),
    ("v", "control/fec_rate.rs", "from_str", 3, "preset", "rate-hint-inventory", "the hint string's parser"),
    ("v", "control/fec_rate.rs", "tail_loss_scale", 3, "preset", "rate-hint-inventory", "ζ(hint): the hint -> δ map, δ = 0.5/ζ (ledger: the one sanctioned hint read)"),
    ("v", "net/store_cap.rs", "codel_setpoint_q", 2, "preset", "rate-hint-inventory", "the q band's two anchors, b(δ_Realtime) and b(δ_Bulk), read from the preset table so RWM_DELTA moves the point and not the band"),
    ("v", "scheduler/mod.rs", "new", 1, "preset", "rate-hint-inventory", "Scheduler::new's default point (Auto); the engine builds through new_with_hint"),
    ("v", "scheduler/path.rs", "new", 1, "preset", "rate-hint-inventory", "PathState::new's default point (Auto)"),
    ("v", "scheduler/copa.rs", "reset", 1, "preset", "rate-hint-inventory", "rebuilds at Auto, then restores the path's queue_mult and δ base"),
    // The ρ default (HKC 4.5; ADR-0084 decision 6).
    ("c", "config.rs", "resolve", 1, "preset", "rate-hint-rho-default", "window_reliable.unwrap_or(hint != Realtime): the named point's ρ; an explicit value wins at every hint"),
    ("v", "config.rs", "resolve", 1, "preset", "rate-hint-rho-default", "the same site"),
    // The duplicate source send (HKC 4.2, ledger S08).
    ("c", "net/emit_source.rs", "emit_source", 1, "delete", "rate-hint-dup-send", "every source symbol sent twice at Realtime (redundant_source_path)"),
    ("v", "net/emit_source.rs", "emit_source", 1, "delete", "rate-hint-dup-send", "the same site"),
    // The config echo.
    ("c", "net/mod.rs", "run_impl", 1, "delete", "rate-hint-config-branch", "log echo only; at Realtime it also skips the `reliable window mode` echo the L1 parsers witness"),
    ("v", "net/mod.rs", "run_impl", 1, "delete", "rate-hint-config-branch", "the same site"),
    // Source-symbol size (HKC 4.4, P6) and its perf mirror.
    ("c", "net/mod.rs", "symbol_size_for_hint", 1, "delete", "rate-hint-symbol-size", "512 B at Realtime, 1200 otherwise (HKC: 1200 at every δ)"),
    ("v", "net/mod.rs", "symbol_size_for_hint", 3, "delete", "rate-hint-symbol-size", "the same site"),
    ("c", "perf.rs", "chunk_payload_len", 1, "delete", "rate-hint-symbol-size", "the perf client's chunk size mirrors the symbol size"),
    ("v", "perf.rs", "chunk_payload_len", 1, "delete", "rate-hint-symbol-size", "the same site"),
    // Copa's queue target (K01; HKC 4.1, owner decision 10: m_q(δ) = 1 + q(δ)).
    ("c", "scheduler/copa.rs", "queue_target_mult", 1, "slide", "rate-hint-queue-target", "1.08 / 1.125 / 1.25 per hint, deaf to RWM_DELTA"),
    ("v", "scheduler/copa.rs", "queue_target_mult", 3, "slide", "rate-hint-queue-target", "the same site"),
    // Packing and batching scope (HKC 4.3, ledger S09).
    ("c", "net/sender_policy.rs", "resolve", 1, "slide", "rate-hint-packing", "use_packing = hint == Realtime"),
    ("v", "net/sender_policy.rs", "resolve", 1, "slide", "rate-hint-packing", "the same site"),
    ("b", "net/sender_policy.rs", "resolve", 1, "slide", "rate-hint-packing", "use_packing's binding"),
    ("b", "net/sender_policy.rs", "resolve", 1, "slide", "cc-defect-gate-spare-turn-size", "emit_batch_on's `!use_packing` conjunct: one-symbol turns at Realtime (D1)"),
    ("b", "net/sender_policy.rs", "resolve", 1, "slide", "rate-hint-packing", "plumbing: the policy's field init"),
    ("b", "net/sender_policy.rs", "SenderPolicy", 1, "slide", "rate-hint-packing", "plumbing: the field"),
    ("b", "net/mod.rs", "run_window_sender", 5, "slide", "rate-hint-packing", "the packed emission path: packer echo, packer_pending, the per-symbol packed send, two loop branches"),
    // δ inside a law.
    ("d", "scheduler/copa.rs", "wire_above_target", 1, "law", "rate-hint-inventory", "Copa's wire-mode test cwnd·δ·d_q > srtt: the rate against 1/(δ·d_q), the level continuous in δ"),
];

/// Ceilings: lower with the table, never raise (growing either needs an owner
/// decision recorded in an ADR).
const DEBT_COUNT_MAX: u32 = 25;
const ALLOWED_COUNT_MAX: u32 = 17;

fn is_hint_ident(s: &str) -> bool {
    s == "hint" || s == "protocol_hint" || s.ends_with("_hint")
}

fn is_delta(file: &str, s: &str) -> bool {
    DELTA.contains(&s) || (s == "delta" && DELTA_LOCAL.contains(&file))
}

/// Comparison findings in one file for identifiers matching `is_x`: (scope, line).
fn cmp_findings(t: &[Kept], is_x: &dyn Fn(&str) -> bool) -> Vec<(String, usize)> {
    let g = generic_brackets(t);
    // A name followed by `:` is a struct-literal field or a binding's type, not a read.
    let has = |r: std::ops::Range<usize>| r.clone().any(|j| is_x(&t[j].s) && t.get(j + 1).is_none_or(|n| n.s != ":"));
    let mut out = Vec::new();
    for k in 0..t.len() {
        let s = t[k].s.as_str();
        let hit = if CMP.contains(&s) && !g[k] {
            has(left_operand(t, &g, k)) || has(right_operand(t, &g, k))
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
            has(k + 1..j)
        } else if ORDER_METHODS.contains(&s) && k > 0 && t[k - 1].s == "." && t.get(k + 1).is_some_and(|x| x.s == "(") {
            has(left_operand(t, &g, k - 1)) || has(right_operand(t, &g, k))
        } else {
            false
        };
        if hit {
            out.push((t[k].scope.clone(), t[k].line));
        }
    }
    out
}

/// (form, file, scope) → (count, lines).
type Tree = BTreeMap<(String, String, String), (u32, Vec<usize>)>;

fn scan(root: &Path) -> (usize, Tree) {
    let mut tree = Tree::new();
    let mut add = |form: &str, file: &str, scope: &str, line: usize| {
        let e = tree.entry((form.to_string(), file.to_string(), scope.to_string())).or_default();
        e.0 += 1;
        e.1.push(line);
    };
    let files = walk(root);
    for (r, f) in &files {
        for k in &f.toks {
            if VARIANTS.contains(&k.s.as_str()) {
                add("v", r, &k.scope, k.line);
            }
            if BIT.contains(&k.s.as_str()) {
                add("b", r, &k.scope, k.line);
            }
        }
        for (scope, line) in cmp_findings(&f.toks, &is_hint_ident) {
            add("c", r, &scope, line);
        }
        let file = r.as_str();
        for (scope, line) in cmp_findings(&f.toks, &|s| is_delta(file, s)) {
            add("d", r, &scope, line);
        }
    }
    (files.len(), tree)
}

#[test]
fn engine_source_has_no_unrecorded_hint_or_delta_branch() {
    let src = Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
    let (files, tree) = scan(&src);
    assert!(files >= 50, "walk visited only {files} files under {}", src.display());

    for (form, file, scope, n, exit, node, why) in SITES {
        assert!(matches!(*form, "v" | "c" | "b" | "d"), "{file} {scope}: unknown form {form}");
        assert!(matches!(*exit, "preset" | "delete" | "slide" | "law"), "{file} {scope}: unknown exit {exit}");
        assert!(*n > 0 && !node.is_empty() && !why.is_empty(), "{file} {scope}: a row needs a count, a node and a reason");
    }
    let sum = |exits: &[&str]| -> u32 { SITES.iter().filter(|s| exits.contains(&s.4)).map(|s| s.3).sum() };
    let debt = sum(&["delete", "slide"]);
    let allowed = sum(&["preset", "law"]);
    assert!(debt <= DEBT_COUNT_MAX, "hint/δ debt grew to {debt} (ceiling {DEBT_COUNT_MAX})");
    assert!(allowed <= ALLOWED_COUNT_MAX, "preset and law rows grew to {allowed} (ceiling {ALLOWED_COUNT_MAX})");

    let mut want: BTreeMap<(String, String, String), u32> = BTreeMap::new();
    for (form, file, scope, n, _, _, _) in SITES {
        *want.entry((form.to_string(), file.to_string(), scope.to_string())).or_default() += n;
    }
    let got: BTreeMap<(String, String, String), u32> = tree.iter().map(|(k, v)| (k.clone(), v.0)).collect();
    if got != want {
        let mut diff = Vec::new();
        for k in want.keys().chain(got.keys()).collect::<std::collections::BTreeSet<_>>() {
            let (w, g) = (want.get(k).copied().unwrap_or(0), got.get(k).copied().unwrap_or(0));
            if w != g {
                let lines = tree.get(k).map(|v| format!("{:?}", v.1)).unwrap_or_default();
                diff.push(format!("  ({}) {} {}: table {w}, tree {g} {lines}", k.0, k.1, k.2));
            }
        }
        let table: Vec<String> = tree
            .iter()
            .map(|((f, file, s), (n, l))| format!("    (\"{f}\", \"{file}\", \"{s}\", {n}, \"\", \"\", \"\"), // lines {l:?}"))
            .collect();
        panic!(
            "a hint or δ site differs from SITES. A new branch on the hint or on δ fails (make it one \
             formula continuous in the dial instead); a retired site lowers its row in the same commit.\n{}\n\n\
             tree counts:\n{}",
            diff.join("\n"),
            table.join("\n")
        );
    }
}

#[test]
fn the_scan_is_not_vacuous() {
    let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join("hint_deny_fixture");
    let _ = std::fs::remove_dir_all(&root);
    let planted: &[(&str, &str)] = &[
        (
            "a/x.rs",
            "pub enum ProtocolHint { Realtime, Bulk, Auto }\n\
             fn f(hint: ProtocolHint) -> bool { hint == ProtocolHint::Realtime }\n\
             fn g(p: &P) -> u8 { match p.protocol_hint { ProtocolHint::Bulk => 1, _ => 0 } }\n\
             fn h(p: &P) { let use_packing = p.x; if use_packing {} }\n\
             fn d(delta_price: f64) -> bool { delta_price > 5.0 }\n\
             fn e(c: &C) -> f64 { if c.delta_base.partial_cmp(&1.0).is_some() { 1.0 } else { 0.0 } }\n\
             fn clean(delta_price: f64, hint: H) -> f64 {\n\
                 // hint == ProtocolHint::Auto, delta_price > 1\n\
                 let _s = \"Realtime\"; let delta = 3; if delta > 2 {}\n\
                 raptorpath_math::span_horizon_b(delta_price) * hint.tail_loss_scale()\n\
             }\n\
             fn lit(c: Cli) -> u8 { match c.cmd.unwrap_or(Run { protocol_hint: None }) { _ => 0 } }\n\
             #[cfg(test)]\nmod t { fn t(hint: H) -> bool { hint == ProtocolHint::Auto } }\n",
        ),
        ("scheduler/copa.rs", "fn k(&self) -> bool { self.delta < 1.0 }\n"),
        ("tests.rs", "fn k(hint: H) -> bool { hint == ProtocolHint::Bulk }\n"),
    ];
    for (f, code) in planted {
        let p = root.join(f);
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(p, code).unwrap();
    }
    let (files, tree) = scan(&root);
    assert_eq!(files, 2, "the walk must skip tests.rs only");
    let got: Vec<(String, String, String, u32)> =
        tree.iter().map(|((f, file, s), (n, _))| (f.clone(), file.clone(), s.clone(), *n)).collect();
    let want: Vec<(String, String, String, u32)> = [
        ("b", "a/x.rs", "h", 2),
        ("c", "a/x.rs", "f", 1),
        ("c", "a/x.rs", "g", 1),
        ("d", "a/x.rs", "d", 1),
        ("d", "a/x.rs", "e", 1),
        ("d", "scheduler/copa.rs", "k", 1),
        ("v", "a/x.rs", "ProtocolHint", 3),
        ("v", "a/x.rs", "f", 1),
        ("v", "a/x.rs", "g", 1),
    ]
    .iter()
    .map(|(f, file, s, n)| (f.to_string(), file.to_string(), s.to_string(), *n))
    .collect();
    assert_eq!(got, want, "planted sites");
    let _ = std::fs::remove_dir_all(&root);
}
