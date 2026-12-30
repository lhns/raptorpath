// Headless test of the BUILT single-file visualizer.
//
// Extracts the embedded engine block (wasm + glue + SimWrapper) from
// interactive-visualizer.html and runs real transfers through it in Node —
// the same bytes a browser executes. Run by build_visualizer.sh after
// generation; a failure fails the build. The deployed artifact remains a
// single self-contained HTML file: these tests are build-time gates.
//
// Usage: node raptorpath-visualizer/test_visualizer.mjs

import { readFileSync } from "node:fs";

const html = readFileSync(
  new URL("./interactive-visualizer.html", import.meta.url),
  "utf8"
);

const start = html.indexOf("// WASM MODULE");
const end = html.indexOf("// UI");
if (start < 0 || end < 0 || end <= start) {
  throw new Error("build markers not found in interactive-visualizer.html");
}
const engine = html.slice(start, end);

// Evaluate the engine block and harvest the symbols under test.
const factory = new Function(
  engine +
    `
  return {
    Simulation,
    compute_r_star_continuous,
    controller_rate,
    burst_variance_factor,
    r_saturation,
    soft_saturate,
    saturation_pressure,
    p_fec_exact,
    compute_r_star_exact,
    compute_r_star_warm,
    p_lost,
    zeta_of_delta,
    span_horizon_b,
    span_deadline_d,
    span_width_a_star,
    pipeline_depth_m_star,
    trailing_offset_delta,
    sim_tail_target_of_delta,
    bulkness_of_delta,
    SimWrapper, MAIN_KNOBS, BASELINE_CACHE,
    knob_law_revision, knob_intake_expired,
    knob_within_lifetime, knob_dequeue_expired,
    knob_one_way_fwd, knob_release_at, knob_ack_timeout,
  };
`
);
const api = factory();

let failures = 0;
function check(name, cond, detail = "") {
  if (cond) {
    console.log(`PASS  ${name}${detail ? "  (" + detail + ")" : ""}`);
  } else {
    console.error(`FAIL  ${name}${detail ? "  (" + detail + ")" : ""}`);
    failures++;
  }
}

function runSim(hint, { fixedR, delta, lambda } = {}) {
  const sim = new api.Simulation(0.05, 0.5, 50, 64, hint, fixedR, delta, lambda);
  let ticks = 0;
  while (!sim.is_finished() && ticks < 20000) {
    sim.step();
    ticks++;
  }
  return {
    ticks,
    finished: sim.is_finished(),
    decoded: sim.get_cum_decoded(),
    givenUp: typeof sim.get_given_up === "function" ? sim.get_given_up() : 0,
    reliability:
      typeof sim.get_reliability === "function" ? sim.get_reliability() : 1,
    numSource: sim.get_num_source(),
    fec: sim.get_total_fec(),
    arq: sim.get_total_arq(),
    overhead: sim.get_overhead(),
    latAvg: sim.get_lat_avg(),
    latP99: sim.get_lat_percentile(0.99),
    jitter: sim.get_jitter(),
  };
}

// --- 1. Every hint completes the transfer (λ = ∞ at every named point) ---
const auto = runSim("auto");
check("auto completes fully", auto.finished && auto.decoded === auto.numSource,
  `decoded=${auto.decoded}/${auto.numSource} in ${auto.ticks} ticks`);

const bulk = runSim("bulk");
check("bulk completes fully", bulk.finished && bulk.decoded === bulk.numSource,
  `decoded=${bulk.decoded}/${bulk.numSource} in ${bulk.ticks} ticks`);

const rt = runSim("realtime");
check("realtime completes fully", rt.finished && rt.decoded === rt.numSource,
  `decoded=${rt.decoded}/${rt.numSource} in ${rt.ticks} ticks`);

// --- 2. Bulk (throughput target) finishes BEFORE Realtime ---
check("bulk completes faster than realtime", bulk.ticks < rt.ticks,
  `bulk=${bulk.ticks} ticks, realtime=${rt.ticks} ticks`);

// --- 3. Hint semantics: Bulk mostly ARQ, Realtime FEC-heavy ---
check("bulk sends less FEC than realtime", bulk.fec < rt.fec,
  `bulk fec=${bulk.fec}, realtime fec=${rt.fec}`);

// --- 3b. Latency metrics show the latency/throughput trade ---
const ONE_WAY = 25; // rtt 50ms in runSim
check("avg latency >= one-way propagation",
  bulk.latAvg >= ONE_WAY && rt.latAvg >= ONE_WAY,
  `bulk=${bulk.latAvg.toFixed(1)}ms, rt=${rt.latAvg.toFixed(1)}ms`);
check("realtime p99 latency beats bulk", rt.latP99 < bulk.latP99,
  `rt=${rt.latP99.toFixed(1)}ms, bulk=${bulk.latP99.toFixed(1)}ms`);
check("jitter finite and non-negative",
  Number.isFinite(rt.jitter) && rt.jitter >= 0,
  `rt jitter=${rt.jitter.toFixed(2)}ms`);

// --- 4. The delivery price λ (paper §3.9 "The model"): the sim's resend
// site takes raptorpath_core::giveup's verdict. λ = ∞ is a named point at
// the end of the dial, so its continuity test is one-sided: the run at
// μ = 0 and at μ = 0.98·μ_safe, μ_safe = 1/(1 + max λ*(s)) read off the
// μ = 0 run's own verdicts, are identical (0.98: CLAUDE.md's ±2 %). The
// absolute law witness: every give-up has λ*(s) > λ, every kept resend
// λ*(s) ≤ λ (NaN, undefined, is kept); every judged resend was sent or
// given up (no resend budget on this constructor).
function runLambda(eps, q, rtt, delta, lambda) {
  const s = new api.Simulation(eps, q, rtt, 64, "continuum", undefined, delta, lambda);
  let t = 0;
  while (!s.is_finished() && t++ < 20000) s.step();
  const kept = Array.from(s.get_lambda_stars_kept()), given = Array.from(s.get_lambda_stars_given_up());
  return { s, kept, given,
    fp: [s.get_tick(), s.get_total_fec(), s.get_total_arq(), s.get_cum_decoded(), s.get_judged(),
         s.get_lat_avg(), s.get_jitter()].join(",") + "|" + kept.join(",") };
}
function lawWitness(r) {
  const l = r.s.get_delivery_price();
  return r.given.every(x => x > l) && r.kept.every(x => !(x > l)) &&
    r.given.length === r.s.get_given_up() &&
    r.kept.length + r.given.length === r.s.get_judged() &&
    r.s.get_judged() === r.s.get_total_arq() + r.s.get_given_up() + r.s.get_resend_braked_attempts();
}
{
  for (const [name, dp] of [["auto", 0.5], ["realtime", 50]]) {
    const a = runLambda(0.20, 0.1, 100, dp, undefined);
    const m = Math.max(-Infinity, ...a.kept.filter(x => !Number.isNaN(x)));
    const lam = Math.max(1 / (0.98 / (1 + m)) - 1, 0);
    const b = runLambda(0.20, 0.1, 100, dp, lam);
    check(`λ = ∞ one-sided continuity at ${name}: the run at λ' = ${lam.toFixed(3)} (from max λ* ${m.toFixed(3)}) is the λ = ∞ run`,
      a.s.get_judged() > 0 && a.s.get_given_up() === 0 && Number.isFinite(lam) && a.fp === b.fp && lawWitness(a),
      `judged ${a.s.get_judged()}, arq ${a.s.get_total_arq()}`);
    // The finite-λ witness at the λ = ∞ run's median λ*. Where every λ* < 0
    // (Auto here: no resend is ever late enough) no λ in [0, ∞] gives up, so
    // the witness runs at λ = 0 and must give up nothing; the both-outcomes
    // requirement holds where a λ* > 0 exists (Realtime).
    const sorted = a.kept.filter(x => !Number.isNaN(x)).sort((x, y) => x - y);
    const med = Math.max(sorted[Math.floor(sorted.length / 2)], 0);
    const c = runLambda(0.20, 0.1, 100, dp, med);
    const both = c.s.get_given_up() > 0 && c.kept.length > 0;
    check(`λ law witness at ${name}, λ = ${med.toFixed(3)} (the λ = ∞ run's median λ*): ` +
      (m > 0 ? "give-ups and resends both present" : "every λ* < 0, nothing given up"),
      lawWitness(c) && (m > 0 ? both : c.s.get_given_up() === 0) &&
      c.s.get_cum_decoded() + c.s.get_given_up() === c.s.get_num_source(),
      `judged ${c.s.get_judged()}, given up ${c.s.get_given_up()}, decoded ${c.s.get_cum_decoded()}`);
    if (name === "realtime") check("the finite-λ witness sees both outcomes at Realtime", m > 0 && both);
    // The page's give-up curve (get_give_up_share_at) re-judges the run's
    // verdicts with the core law: at the run's λ it counts the seqs given
    // up, at every λ the verdicts with λ*(s) > λ, at λ = ∞ none.
    const all = c.kept.concat(c.given), n = c.s.get_judged();
    const curveOk = [0, med / 2, med, 2 * med, 1e3, Infinity].every(l =>
      Math.round(c.s.get_give_up_share_at(l) * n) === all.filter(x => x > l).length) &&
      Math.round(c.s.get_give_up_share_at(c.s.get_delivery_price()) * n) === c.s.get_given_up() &&
      a.s.get_give_up_share_at(Infinity) === 0;
    check(`give-up curve at ${name}: the law's count at every λ, given up at the run's λ, none at λ = ∞`, curveOk && n > 0,
      `judged ${n}, given up ${c.s.get_given_up()}`);
  }
}

// --- 5. Fixed-r mode pins the rate ---
const fixed = runSim("fixed", { fixedR: 0.15 });
check("fixed-r completes fully", fixed.finished && fixed.decoded === fixed.numSource,
  `overhead=${fixed.overhead.toFixed(1)}%`);

// --- 6. Continuous r* glides to 0 as delta -> eps (§4.2) ---
const rTight = api.compute_r_star_continuous(0.025, 2.9, 64, 1e-6);
const rLoose = api.compute_r_star_continuous(0.025, 2.9, 64, 0.03);
check("continuous r*: tight delta -> positive rate", rTight > 0.05,
  `r(1e-6)=${rTight.toFixed(3)}`);
check("continuous r*: delta >= eps -> 0 (pure ARQ)", rLoose === 0,
  `r(0.03)=${rLoose}`);

// --- 7. Shared controller + saturation are callable and sane ---
// (args: ..., tail_target, bulk_late_is_fine, completion_exposure (χ, §4.6),
//  saturation_cap, max_overhead)
const rate = api.controller_rate(
  0.09, 5.1, 3.3, 64, 400, 0.2, 5e-4, 0.004, 1e-7, false, 0, true, 0.5
);
const rsat = api.r_saturation(0.09, 5.1, 64, 0.2, 5e-4);
check("controller_rate finite and capped", rate > 0 && rate <= rsat + 1e-12,
  `rate=${rate.toFixed(3)}, r_sat=${rsat.toFixed(3)}`);

// --- 7b. Soft saturation + pressure (§4.4) ---
// soft_saturate never exceeds min(rate, r_sat); pressure is 0.5 at r_sat and
// monotone. This is the continuous cap the CAP badge reflects.
check("soft_saturate never exceeds r_sat",
  api.soft_saturate(5.0, rsat) <= rsat + 1e-12
    && api.soft_saturate(0.02, rsat) <= 0.02 + 1e-9,
  `soft(5,rsat)=${api.soft_saturate(5.0, rsat).toFixed(3)}`);
check("saturation_pressure = 0.5 at r_sat",
  Math.abs(api.saturation_pressure(rsat, rsat) - 0.5) < 1e-9);
check("saturation_pressure monotone (low < high)",
  api.saturation_pressure(0.05, rsat) < api.saturation_pressure(0.9, rsat)
    && api.saturation_pressure(0.9, rsat) <= 1.0);
// The live Simulation exposes the pressure accessor in [0,1].
{
  const s = new api.Simulation(0.09, 0.5, 200, 64, "realtime", undefined, undefined, undefined);
  for (let i = 0; i < 300 && !s.is_finished(); i++) s.step();
  const p = s.get_saturation_pressure();
  check("Simulation.get_saturation_pressure in [0,1]",
    Number.isFinite(p) && p >= 0 && p <= 1, `pressure=${p.toFixed(3)}`);
}

const pfx = api.p_fec_exact(0.013, 0.5, 0.1, 64);
check("exact P_fec sane", pfx > 0.9 && pfx <= 1.0, `p_fec_exact=${pfx.toFixed(4)}`);

// --- 7c. The unified span law (§5.3, §5.4, §5.6, §4.1; ADR-0064) —
// formula fidelity against the paper's stated formulas, ≥3 spot values per
// formula, hand-computed. These are the quantities the centerpiece panel
// animates; a drift here is a lie on screen and fails the build.
function near(a, b, rel = 1e-9) {
  return Math.abs(a - b) <= rel * Math.max(1, Math.abs(b));
}
// §4.1: δ(hint) = 0.5/ζ ⇒ ζ = 0.5/δ; the three preset anchors.
check("§12.4 ζ(δ) at the three presets",
  near(api.zeta_of_delta(50), 0.01) &&
  near(api.zeta_of_delta(0.5), 1) &&
  near(api.zeta_of_delta(0.005), 100),
  `ζ(50)=${api.zeta_of_delta(50)}, ζ(0.5)=${api.zeta_of_delta(0.5)}, ζ(0.005)=${api.zeta_of_delta(0.005)}`);
// §5.4: b(hint) = ½/1/2 at Realtime/Auto/Bulk; D = min(b·RTprop, 2·RTprop).
check("§16.26 b(δ) anchors ½/1/2",
  near(api.span_horizon_b(50), 0.5) &&
  near(api.span_horizon_b(0.5), 1) &&
  near(api.span_horizon_b(0.005), 2),
  `b(50)=${api.span_horizon_b(50)}, b(0.5)=${api.span_horizon_b(0.5)}, b(0.005)=${api.span_horizon_b(0.005)}`);
check("§16.26 D(δ) = min(b·RTprop, 2·RTprop) at RTprop=100ms",
  near(api.span_deadline_d(50, 0.1), 0.05) &&
  near(api.span_deadline_d(0.5, 0.1), 0.1) &&
  near(api.span_deadline_d(0.005, 0.1), 0.2) &&
  near(api.span_deadline_d(1e-6, 0.1), 0.2), // 2·RTprop cap holds below Bulk
  `D=[${api.span_deadline_d(50,0.1)}, ${api.span_deadline_d(0.5,0.1)}, ${api.span_deadline_d(0.005,0.1)}]`);
// §5.3: A* = clamp(rate·D, 1, W) — incl. a 200 sym/s × 20 ms voice-like
// example (= 4).
check("§16.20.3 A* = clamp(rate·D, 1, W)",
  near(api.span_width_a_star(200, 0.02, 512), 4) &&
  near(api.span_width_a_star(1000, 0.2, 64), 64) &&   // W clamp
  near(api.span_width_a_star(10, 0.002, 512), 1),     // floor 1
  `A*=[${api.span_width_a_star(200,0.02,512)}, ${api.span_width_a_star(1000,0.2,64)}, ${api.span_width_a_star(10,0.002,512)}]`);
// §5.3: M* = ceil(rate·2·RTprop/A*_q)+1, clamped [2, 32].
check("§16.20.3 M* = ceil(rate·2RTprop/A*q)+1 clamp [2,32]",
  near(api.pipeline_depth_m_star(5000, 0.1, 128), 9) && // ceil(1000/128)+1
  near(api.pipeline_depth_m_star(200, 0.01, 4), 2) &&   // floor (depth inert)
  near(api.pipeline_depth_m_star(1e6, 0.1, 1), 32),     // memory ceiling
  `M*=[${api.pipeline_depth_m_star(5000,0.1,128)}, ${api.pipeline_depth_m_star(200,0.01,4)}, ${api.pipeline_depth_m_star(1e6,0.1,1)}]`);
// §5.3/ADR-0064: Δ = clamp(⌈rate·J⌉, 1, 64).
check("§16.20.3 Δ = clamp(⌈rate·J⌉, 1, 64)",
  near(api.trailing_offset_delta(200, 0.005), 1) &&
  near(api.trailing_offset_delta(5000, 0.003), 15) &&
  near(api.trailing_offset_delta(1e6, 1), 64) &&
  near(api.trailing_offset_delta(10, 0), 1),
  `Δ=[${api.trailing_offset_delta(200,0.005)}, ${api.trailing_offset_delta(5000,0.003)}, ${api.trailing_offset_delta(1e6,1)}]`);
// The δ-continuum tail-target mapping: the three §4.1 anchors, exact.
check("δ-continuum tail targets at the presets (50→1e-7, 0.5→1e-5, 0.005→0.05)",
  near(api.sim_tail_target_of_delta(50), 1e-7, 1e-9) &&
  near(api.sim_tail_target_of_delta(0.5), 1e-5, 1e-9) &&
  near(api.sim_tail_target_of_delta(0.005), 0.05, 1e-9),
  `tails=[${api.sim_tail_target_of_delta(50).toExponential(2)}, ${api.sim_tail_target_of_delta(0.5).toExponential(2)}, ${api.sim_tail_target_of_delta(0.005).toExponential(2)}]`);

// --- 7d. The δ continuum drives the SIM continuously (the UI path:
// 'continuum' + the δ price, one rate mix at every position (β = 1 at the Bulk preset:
// the engine's late-is-fine law verbatim): the Realtime end pays
// FEC, the Bulk end is pure ARQ and completes faster.
{
  // The UI path end-to-end: ONE hint ('continuum', taking the δ PRICE)
  // at both ends of the dial — no routing branch anywhere.
  const rtEnd = runSim("continuum", { delta: 50 });
  const bulkEnd = runSim("continuum", { delta: 0.005 });
  check("δ continuum: both ends deliver fully",
    rtEnd.decoded === rtEnd.numSource && bulkEnd.decoded === bulkEnd.numSource,
    `rt=${rtEnd.decoded}, bulk=${bulkEnd.decoded}`);
  check("δ continuum: Realtime end sends more FEC than Bulk end",
    rtEnd.fec > bulkEnd.fec,
    `fec rt-end=${rtEnd.fec}, bulk-end=${bulkEnd.fec}`);
  check("δ continuum: Bulk end completes faster",
    bulkEnd.ticks < rtEnd.ticks,
    `bulk-end=${bulkEnd.ticks} ticks, rt-end=${rtEnd.ticks} ticks`);
  // λ composes on the continuum: at λ = 0, the dial's end, every seq is
  // decoded or given up and the law witness holds.
  const lossy = runLambda(0.10, 0.3, 80, 0.5, 0);
  check("λ = 0 on the continuum: decoded + given_up == num_source, law witness",
    lossy.s.get_cum_decoded() + lossy.s.get_given_up() === lossy.s.get_num_source() && lawWitness(lossy),
    `decoded=${lossy.s.get_cum_decoded()}, givenUp=${lossy.s.get_given_up()}, judged=${lossy.s.get_judged()}`);
}

// --- 7d2. The Bulk preset runs the engine's late-is-fine law (§4.5, §4.6):
// pure ARQ mid-stream at ε = 5% (r = 0 identically, cold start included),
// the χ completion glide intact at the stream tail; at ε = 10% (p̂ above
// the 0.05 tail budget) the glide actually EMITS tail FEC.
{
  const b5 = new api.Simulation(0.05, 0.5, 50, 64, "bulk", undefined, undefined, undefined);
  let midR = 0, t = 0;
  for (; t < 300; t++) { b5.step(); midR = Math.max(midR, b5.get_r_star()); }
  while (!b5.is_finished() && t++ < 20000) b5.step();
  check("Bulk preset: mid-stream r = 0 at ε=5% (late is fine, §14.26)",
    midR === 0, `max mid-stream r=${midR}`);
  check("Bulk preset: χ completion glide fired by end of stream",
    b5.get_completion_exposure() > 0.95,
    `χ=${b5.get_completion_exposure().toFixed(3)}`);
  check("Bulk preset: delivers fully, ~zero FEC at ε=5%",
    b5.get_cum_decoded() === b5.get_num_source() && b5.get_total_fec() <= 5,
    `fec=${b5.get_total_fec()}, decoded=${b5.get_cum_decoded()}`);
  const b10 = new api.Simulation(0.10, 0.5, 50, 64, "bulk", undefined, undefined, undefined);
  t = 0;
  while (!b10.is_finished() && t++ < 20000) b10.step();
  check("Bulk preset: tail glide emits FEC once p̂ exceeds the 0.05 budget (ε=10%)",
    b10.get_total_fec() > 0 && b10.get_cum_decoded() === b10.get_num_source(),
    `fec=${b10.get_total_fec()}`);
  // λ composes with the Bulk price (no hidden mode switch keyed on λ):
  // continuum@0.005 at λ = 0 keeps the settled mid-stream pure-ARQ
  // (parity with the λ = ∞ bulk reference arm, which itself has a brief
  // estimator warm-up spike at this cell) and every seq is decoded or given up.
  const brho = new api.Simulation(0.10, 0.3, 80, 64, "continuum", undefined, 0.005, 0);
  const bref = new api.Simulation(0.10, 0.3, 80, 64, "bulk", undefined, undefined, undefined);
  let brhoMidR = 0, brefMidR = 0;
  for (t = 0; t < 300; t++) {
    brho.step(); bref.step();
    if (t >= 100) {
      brhoMidR = Math.max(brhoMidR, brho.get_r_star());
      brefMidR = Math.max(brefMidR, bref.get_r_star());
    }
  }
  while (!brho.is_finished() && t++ < 20000) brho.step();
  check("continuum Bulk-end at λ = 0 composes: settled pure-ARQ parity, decoded + given up = all",
    brhoMidR <= brefMidR + 1e-3 &&
    brho.get_cum_decoded() + brho.get_given_up() === brho.get_num_source(),
    `settled r=${brhoMidR.toExponential(1)} (ref ${brefMidR.toExponential(1)}), givenUp=${brho.get_given_up()}`);
}

// --- 7d3. The no-mode-switch invariant (executable; the build gate for
// this defect class): every law the dial feeds the sim must be
// continuous and monotone through each preset point — a step at a
// preset is a mode switch and fails the build. Checked on the pure law
// functions (which are exactly what the sim and the panel consume) with a
// ±2% dial nudge around Bulk/Auto/Realtime.
{
  let ok = true, worst = "";
  // Tolerance = 1.5 × (the law's steepest analytic slope) × (the nudge
  // width), per function. Slopes per decade of δ: t(δ) 1.8495 decades (the
  // Auto→Bulk segment, (log₁₀0.05 + 5)/2), ζ 1 decade, b log₁₀2/2 decades,
  // β 0.5 (linear). A flat 0.2-decade / 0.05 bound was ~6× the continuous
  // change and let a ~1.47× step through.
  const WIDTH = 2 * Math.log10(1.02);
  const SLOPE = {
    sim_tail_target_of_delta: (Math.log10(0.05) + 5) / 2,
    zeta_of_delta: 1,
    span_horizon_b: Math.log10(2) / 2,
    bulkness_of_delta: 0.5,
  };
  for (const dp of [0.005, 0.5, 50]) {
    for (const f of ["sim_tail_target_of_delta", "bulkness_of_delta",
                     "span_horizon_b", "zeta_of_delta"]) {
      const lo = api[f](dp / 1.02), mid = api[f](dp), hi = api[f](dp * 1.02);
      const tol = 1.5 * SLOPE[f] * WIDTH;
      const cont = f === "bulkness_of_delta"
        ? Math.abs(lo - hi) <= tol
        : Math.abs(Math.log10(Math.max(lo, 1e-12)) - Math.log10(Math.max(hi, 1e-12))) <= tol;
      const mono = Math.min(lo, hi) - 1e-12 <= mid && mid <= Math.max(lo, hi) + 1e-12;
      if (!cont || !mono) { ok = false; worst = `${f} @ δ=${dp}: ${lo} / ${mid} / ${hi}`; }
    }
  }
  check("NO-MODE-SWITCH invariant: all dial laws continuous+monotone through every preset",
    ok, worst || "±2% nudges around all three presets");
  // And the SIM's behavior across the Bulk preset: a 5% dial nudge must
  // not step the early emission (a tail-domain blend instead of the
  // rate-mix law steps here).
  const atP = new api.Simulation(0.05, 0.5, 50, 64, "continuum", undefined, 0.005, undefined);
  const offP = new api.Simulation(0.05, 0.5, 50, 64, "continuum", undefined, 0.00525, undefined);
  for (let i = 0; i < 300; i++) { atP.step(); offP.step(); }
  check("NO-MODE-SWITCH invariant: sim behavior continuous across the Bulk preset",
    Math.abs(atP.get_total_fec() - offP.get_total_fec()) <= 10,
    `fec at=${atP.get_total_fec()}, off=${offP.get_total_fec()}`);

  // The Auto preset is where the rate mix's `bulkness > 0` guard flips branch
  // (β = 0 exactly at δ ≥ 0.5, β > 0 below it). A 2% nudge each side must not
  // step the sim. Measured: |ΔFEC@300| = 1 and 0 symbols, |Δticks| = 0 and 1,
  // |ΔFEC at end| = 3 and 1 (0.49 and 0.51 against 0.5); a guard that changed
  // law at β = 0⁺ would step by tens. Bounds are set at the measured maxima
  // with one symbol of slack, so they pin the ABSOLUTE continuity, not an order.
  const runAuto = (d) => {
    const s = new api.Simulation(0.05, 0.5, 50, 64, "continuum", undefined, d, undefined);
    for (let i = 0; i < 300; i++) s.step();
    const fec300 = s.get_total_fec();
    let n = 300;
    while (!s.is_finished() && n < 20000) { s.step(); n++; }
    return { fec300, fecEnd: s.get_total_fec(), ticks: n, done: s.get_cum_decoded() === s.get_num_source() };
  };
  const a0 = runAuto(0.5), aLo = runAuto(0.49), aHi = runAuto(0.51);
  check("NO-MODE-SWITCH invariant: sim behavior continuous across the Auto preset (β = 0⁺ guard)",
    api.bulkness_of_delta(0.5) === 0 && api.bulkness_of_delta(0.49) > 0 &&
    [aLo, aHi].every((a) =>
      Math.abs(a.fec300 - a0.fec300) <= 2 &&
      Math.abs(a.fecEnd - a0.fecEnd) <= 4 &&
      Math.abs(a.ticks - a0.ticks) <= 2 &&
      a.done) && a0.done,
    `fec@300 ${aLo.fec300}/${a0.fec300}/${aHi.fec300}, fec_end ${aLo.fecEnd}/${a0.fecEnd}/${aHi.fecEnd}, ticks ${aLo.ticks}/${a0.ticks}/${aHi.ticks}`);
}

// --- 7e. Retention store (walls #7/#9): SACK-clocked occupancy within the
// path-scaled pool and ≤ the frontier-clocked counterfactual; the pool
// BINDS when cap·RTT outgrows it.
{
  const s = new api.Simulation(0.05, 0.5, 50, 64, "auto", undefined, undefined, undefined);
  let okInv = true, sawOcc = false;
  while (!s.is_finished() && s.get_tick() < 20000) {
    s.step();
    if (s.get_store_occupancy() > s.get_store_occupancy_frontier()) okInv = false;
    if (s.get_store_occupancy() > 100) sawOcc = true;
  }
  check("store: SACK-clocked ≤ frontier-clocked counterfactual, gauge live",
    okInv && sawOcc && s.get_pool_cap() === 512 && s.get_pool_stalls() === 0,
    `cap=${s.get_pool_cap()}, stalls=${s.get_pool_stalls()}`);
  const big = api.Simulation.multipath(
    [0.02], [0.5], new Uint32Array([200]), new Uint32Array([8]),
    64, "auto", undefined, undefined, undefined);
  let t = 0;
  while (!big.is_finished() && t++ < 20000) big.step();
  check("store: pool binds when cap·RTT ≫ pool (wall #7), transfer still completes",
    big.get_pool_stalls() > 0 && big.get_cum_decoded() === big.get_num_source(),
    `stalls=${big.get_pool_stalls()}`);
}

// --- 7f. Per-path recovery clocks (wall #8, §7.1): heterogeneous RTTs
// hold slow-path holes past the aggregate clock (phantom retx avoided);
// homogeneous paths produce none.
{
  const het = api.Simulation.multipath(
    [0.026, 0.048], [0.5, 0.5], new Uint32Array([10, 40]), new Uint32Array([5, 1]),
    64, "bulk", undefined, undefined, undefined);
  let t = 0;
  while (!het.is_finished() && t++ < 20000) het.step();
  const homo = api.Simulation.multipath(
    [0.05, 0.05], [0.5, 0.5], new Uint32Array([50, 50]), new Uint32Array([4, 4]),
    64, "bulk", undefined, undefined, undefined);
  t = 0;
  while (!homo.is_finished() && t++ < 20000) homo.step();
  check("per-path clocks: phantoms avoided on heterogeneous, none on homogeneous",
    het.get_phantom_avoided() > 0 && homo.get_phantom_avoided() === 0,
    `het avoided=${het.get_phantom_avoided()}, homo=${homo.get_phantom_avoided()}`);
}

// --- 8. Multipath (§5.5, Reliable Windowed Multipath at L0) ---
function runInner(sim) {
  let ticks = 0;
  while (!sim.is_finished() && ticks < 20000) {
    sim.step();
    ticks++;
  }
  return ticks;
}
// 8a. N = 1 via the multipath constructor must be IDENTICAL to the classic
// single-path constructor (the regression contract).
{
  const a = new api.Simulation(0.05, 0.5, 50, 64, "auto", undefined, undefined, undefined);
  const b = api.Simulation.multipath(
    [0.05], [0.5], new Uint32Array([50]), new Uint32Array([4]),
    64, "auto", undefined, undefined, undefined
  );
  const ta = runInner(a), tb = runInner(b);
  check(
    "multipath N=1 identical to single-path",
    ta === tb &&
      a.get_total_fec() === b.get_total_fec() &&
      a.get_total_arq() === b.get_total_arq() &&
      a.get_cum_decoded() === b.get_cum_decoded() &&
      b.get_num_paths() === 1,
    `ticks ${ta}/${tb}, fec ${a.get_total_fec()}/${b.get_total_fec()}`
  );
}
// 8b. Symmetric 2-path: one shared window over two equal paths completes
// ~2x faster than one path (order-statistic aggregation, §5.5), and the
// per-path accessors are live.
{
  const single = new api.Simulation(0.05, 0.5, 50, 64, "bulk", undefined, undefined, undefined);
  const dual = api.Simulation.multipath(
    [0.05, 0.05], [0.5, 0.5], new Uint32Array([50, 50]), new Uint32Array([4, 4]),
    64, "bulk", undefined, undefined, undefined
  );
  const ts = runInner(single), td = runInner(dual);
  const factor = ts / td;
  // Gate 1.6–2.1: under the per-path RFC 9002 retransmit clock (§7.1) a
  // drain straggler costs a full own-RTT detection round, paid on the dual
  // run's shorter total.
  check(
    "2-path symmetric aggregation ~2x",
    dual.get_cum_decoded() === dual.get_num_source() && factor > 1.6 && factor <= 2.1,
    `single=${ts} ticks, dual=${td} ticks, x${factor.toFixed(2)}`
  );
  const af = dual.get_aggregation_factor();
  check(
    "aggregation factor accessor > 1 (beats best single path)",
    Number.isFinite(af) && af > 1.0,
    `factor=x${af.toFixed(2)} (agg ${dual.get_agg_goodput().toFixed(2)} vs best ${dual.get_best_single_goodput().toFixed(2)} sym/tick)`
  );
  const s0 = dual.get_path_src(0), s1 = dual.get_path_src(1);
  check(
    "symmetric striping ~50/50",
    Math.abs(s0 / (s0 + s1) - 0.5) < 0.05,
    `src split ${s0}/${s1}`
  );
}
// 8c. Heterogeneous C8-like (the §5.5 claim at L0): the shared window over
// fast+slow must strictly beat the fast path alone — the §5.5 ceiling of
// every per-path-affine in-order transport. Measured vs measured, same
// engine, same hint/W.
{
  const fastAlone = api.Simulation.multipath(
    [0.026], [0.5], new Uint32Array([10]), new Uint32Array([5]),
    64, "bulk", undefined, undefined, undefined
  );
  const rwm = api.Simulation.multipath(
    [0.026, 0.048], [0.5, 0.5], new Uint32Array([10, 40]), new Uint32Array([5, 1]),
    64, "bulk", undefined, undefined, undefined
  );
  const tf = runInner(fastAlone), tr = runInner(rwm);
  const factor = tf / tr;
  check(
    "heterogeneous C8: RWM strictly beats fast path alone (P1)",
    rwm.get_cum_decoded() === rwm.get_num_source() && factor > 1.0,
    `fast-alone=${tf} ticks, RWM=${tr} ticks, x${factor.toFixed(3)} (asymptote ~x1.20)`
  );
}

// 9. The sim's warm-started tail solve is bit-identical to the cold exact
// solve, for hostile hints (none, 0, the ceiling, out of range). Same wasm
// the page runs.
{
  let calls = 0, bad = 0, first = "";
  for (const w of [10, 25, 64, 200]) {
    for (const p of [1e-5, 1e-3, 0.03, 0.1, 0.43, 1.0]) {
      for (const q of [1e-4, 0.02, 0.5, 1.0]) {
        for (const d of [1e-9, 1e-5, 0.01, 0.3, 0.999]) {
          const cold = api.compute_r_star_exact(p, q, w, d);
          for (const h of [undefined, 0, 1, w, 2 * w, 2 * w + 1, 4294967295]) {
            const warm = api.compute_r_star_warm(p, q, w, d, h);
            calls++;
            if (!Object.is(warm, cold)) {
              bad++;
              if (!first) first = `p=${p} q=${q} W=${w} d=${d} hint=${h}: warm=${warm} cold=${cold}`;
            }
          }
        }
      }
    }
  }
  check("warm tail solve == cold exact solve, bit for bit", bad === 0 && calls > 0,
    bad ? first : `${calls} calls, 0 mismatches`);
}

// --- 10. The knob laws and the knob constructor (folded from test_knobs.mjs,
// plan docs/derivations/visualizer-three-knobs-plan.md section 5.4 item 10):
// the knob_* law exports at their thresholds, the constructor at the inert
// knobs equals multipath (and new SimWrapper(params) is that run), the
// knobs reach the constructor, the baseline memo is keyed on them, and an
// out-of-domain knob throws.
{
const INF = Infinity;
const nearAbs = (a, b, tol = 1e-12) => Math.abs(a - b) <= tol;
// ---- 1. the law exports ------------------------------------------------
check("knob_law_revision names a revision",
  typeof api.knob_law_revision() === "string" && api.knob_law_revision().length > 0,
  api.knob_law_revision());

for (const T of [0.4, 2]) {
  const ns = [0.5, 0.9, 0.98, 0.99, 1.01, 1.02, 1.5, 10]; // multiples of the threshold

  // L1: expired iff age >= T.
  {
    let ok = true, bad = "";
    for (const m of ns) {
      const want = m >= 1;
      if (api.knob_intake_expired(T, T * m) !== want) { ok = false; bad = `x${m}`; }
    }
    if (api.knob_intake_expired(T, T) !== true) { ok = false; bad = "exactly T"; }
    check(`L1 intake_expired T=${T}: flips only at age = T (+-2 % and beyond)`, ok, bad);
  }
  // L3: within iff age <= T (a readout).
  {
    let ok = true, bad = "";
    for (const m of ns) {
      const want = m <= 1;
      if (api.knob_within_lifetime(T, T * m) !== want) { ok = false; bad = `x${m}`; }
    }
    if (api.knob_within_lifetime(T, T) !== true) { ok = false; bad = "exactly T"; }
    check(`L3 within_lifetime T=${T}: flips only at age = T`, ok, bad);
  }
  // Dequeue: expired iff age + m >= T; threshold age = T - m.
  {
    const M = 0.3, thr = T - M;
    let ok = true, bad = "";
    for (const m of ns) {
      const want = m >= 1;
      if (api.knob_dequeue_expired(T, thr * m, M) !== want) { ok = false; bad = `x${m}`; }
    }
    check(`dequeue_expired T=${T}: flips only at age = T - R`, ok, bad);
  }
}

// L2 (resend_admissible), protected and trigger_delay left the model with
// the delivery price λ (viz-lambda-scope step 7): no export to check.
check("the deleted laws are not exported",
  !/knob_resend_admissible|knob_protected|knob_trigger_delay/.test(engine));
check("one_way_fwd = srtt - rtprop/2 (RTT/2 with no queue)",
  api.knob_one_way_fwd(0.05, 0.05) === 0.025 &&
  nearAbs(api.knob_one_way_fwd(0.08, 0.05), 0.055));
check("ack_timeout = srtt + max(4 rttvar, g) + ack_delay",
  nearAbs(api.knob_ack_timeout(0.05, 0.01, 0.001, 0), 0.09) &&
  nearAbs(api.knob_ack_timeout(0.05, 0.0001, 0.001, 0.01), 0.061));

// release_at at H = 0.02, +-2 %: linear while the hold term binds, and
// continuous (1-Lipschitz) across the crossing with the floor term.
{
  const H0 = 0.02, tDet = 1.0;
  const rel = (H, tFloor) => api.knob_release_at(tDet, H, tFloor);
  // hold binds (floor term far away): release = t_detect + H exactly linear
  const a = rel(H0 * 0.98, 5), b = rel(H0, 5), c = rel(H0 * 1.02, 5);
  check("release_at: linear in H while the hold term binds",
    nearAbs(b - a, H0 * 0.02) && nearAbs(c - b, H0 * 0.02) && nearAbs(b, tDet + H0));
  // the crossing sits AT H = 0.02 (t_floor = 1.02; paper §3.8.1: no floor hold H_f)
  const x = [0.98, 1, 1.02].map(m => rel(H0 * m, 1.02));
  check("release_at: continuous across the hold/floor crossing at H = 0.02",
    nearAbs(x[1], 1.02) && Math.abs(x[2] - x[1]) <= 0.02 * H0 + 1e-12 &&
    Math.abs(x[1] - x[0]) <= 0.02 * H0 + 1e-12 && x[2] >= x[1] && x[1] >= x[0],
    x.map(v => v.toFixed(6)).join(" "));
  // floor binds: independent of H
  check("release_at: H-independent while the floor term binds",
    rel(H0 * 0.98, 1.006) === rel(H0 * 1.02, 1.006));
}

// Infinity cases (IEEE; the TESTS may compare against Infinity, the page
// script may not).
check("inf: intake_expired(inf, 1e9) is false", api.knob_intake_expired(INF, 1e9) === false);
check("inf: within_lifetime(inf, 1e9) is true", api.knob_within_lifetime(INF, 1e9) === true);
check("inf: dequeue_expired(inf, 1e9, 1e9) is false", api.knob_dequeue_expired(INF, 1e9, 1e9) === false);
check("inf: release_at(t, inf, inf) is inf", api.knob_release_at(1, INF, INF) === INF);
check("inf: release_at(t, inf, floor) = floor (the floor term releases)",
  api.knob_release_at(1, INF, 1.5) === 1.5);
check("inf: release_at(t, 0, inf) = t (H = 0 releases at detection)",
  api.knob_release_at(1, 0, INF) === 1);

// ---- 2. identity at the inert knobs -------------------------------------
const CELL1 = { eps: [0.05], q: [0.5], rtt: [50], cap: [4] };
const CELL2 = { eps: [0.026, 0.048], q: [0.5, 0.5], rtt: [10, 40], cap: [5, 1] };
const u32 = a => new Uint32Array(a);
const f64 = a => new Float64Array(a);

function fingerprint(s) {
  return [s.get_tick(), s.get_total_src(), s.get_total_fec(), s.get_total_arq(),
          s.get_total_lost(), s.get_cum_decoded(), s.get_cum_sent(), s.get_cum_arrived()];
}
function runToEnd(s, cap = 20000) {
  let n = 0;
  while (!s.is_finished() && n < cap) { s.step(); n++; }
  return s.is_finished();
}
function mainRun(cell, hint) {
  return api.Simulation.multipath(f64(cell.eps), f64(cell.q), u32(cell.rtt), u32(cell.cap),
    64, hint, undefined, undefined, undefined);
}
function inertRun(cell, hint) {
  const n = cell.eps.length;
  return api.Simulation.multipath_knobs(f64(cell.eps), f64(cell.q), u32(cell.rtt), u32(cell.cap),
    64, hint, undefined, undefined, undefined,
    INF, INF, INF, 2000, f64(Array(n).fill(INF)), f64(Array(n).fill(0)));
}
for (const [cname, cell] of [["1 path", CELL1], ["2 paths", CELL2]]) {
  for (const hint of ["bulk", "auto", "realtime"]) {
    const a = mainRun(cell, hint), b = inertRun(cell, hint);
    const fa = runToEnd(a), fb = runToEnd(b);
    const A = fingerprint(a), B = fingerprint(b);
    check(`identity: multipath_knobs(inert) == multipath, ${cname}, ${hint}`,
      fa && fb && A.every((v, i) => v === B[i]),
      `ticks ${A[0]}/${B[0]}, src ${A[1]}, fec ${A[2]}, arq ${A[3]}`);
  }
}
{
  // main's page call: new SimWrapper(params) goes through MAIN_KNOBS.
  const params = { paths: [{ eps: 0.05, q: 0.5, rttMs: 50, cap: 4 }], W: 64, hint: "auto",
                   fixedR: undefined, customDelta: undefined, deliveryPrice: undefined };
  const w = new api.SimWrapper(params);
  while (!w.finished) w.step();
  const ref = mainRun(CELL1, "auto"); runToEnd(ref);
  const A = fingerprint(w.inner), B = fingerprint(ref);
  check("identity: new SimWrapper(params) (main's call) == multipath",
    A.every((v, i) => v === B[i]) && w.knobs === api.MAIN_KNOBS,
    `ticks ${A[0]}`);
  check("main's knobs are the inert constant",
    w.lifetimeS === INF && w.holdS === INF && w.sourceRate === INF);
  const k = { lifetimeS: 0.4, holdS: 0.02, sourceRate: 1900, numSource: 2000,
              outageStartS: 0.3, outageLenS: 0.2 };
  const w2 = api.SimWrapper.withKnobs({ ...params, hint: "continuum", customDelta: 50, deliveryPrice: null }, k);
  check("withKnobs: knobs reach the wasm constructor",
    w2.lifetimeS === 0.4 && w2.holdS === 0.02 && w2.sourceRate === 1900 && w2.inner.get_delivery_price() === INF);
}

// The single-path baseline memo is keyed on the knobs too (2 paths run the
// hidden baselines; a key that ignored T would hand a T = 2 run the T = 0.4
// baseline).
{
  const base = { paths: [{ eps: 0.026, q: 0.5, rttMs: 10, cap: 5 }, { eps: 0.048, q: 0.5, rttMs: 40, cap: 1 }],
                 W: 64, hint: "continuum", customDelta: 50, deliveryPrice: null };
  const knobs = T => ({ lifetimeS: T, holdS: 0, sourceRate: INF, numSource: 2000, outageStartS: INF, outageLenS: 0 });
  const ready = w => new Promise((res, rej) => {
    if (w.baselineReady) return res();
    const t = setTimeout(() => rej(new Error("baseline timeout")), 60000);
    w.onBaselineReady = () => { clearTimeout(t); res(); };
  });
  const n0 = api.BASELINE_CACHE.size;
  const w1 = api.SimWrapper.withKnobs(base, knobs(0.4));
  const w2 = api.SimWrapper.withKnobs(base, knobs(2));
  await ready(w1); await ready(w2);
  const n1 = api.BASELINE_CACHE.size;
  const w3 = api.SimWrapper.withKnobs(base, knobs(0.4));
  check("baseline memo: runs differing only in T get two keys", n1 - n0 === 2, `${n1 - n0} new keys`);
  check("baseline memo: identical knobs hit the cache", w3.baselineReady && api.BASELINE_CACHE.size === n1 &&
    w3.bestSingleMeasured === w1.bestSingleMeasured && w1.bestSingleMeasured > 0,
    `baseline ${w1.bestSingleMeasured.toFixed(3)} sym/tick`);
}

// ---- 3. continuity in T on one stream cell ------------------------------
// 1 path (eps 0.05, q 0.5, rtt 50, cap 4), W = 64, continuum delta = 50,
// lambda = 0.5 C with C = 4 * 0.95 * 1000, 2000 units. RTT 50 ms puts the
// resend arrival ages t_k = k * 50 ms + 25 ms + 1 tick (k = 7: 0.376 s,
// k = 8: 0.426 s) at least 24 ms from 0.4 s, so T = 0.4 sits clear of a
// physical step (plan 5.4 item 5, cell placement).
const C = 4 * (1 - 0.05) * 1000;
function streamShares(T, outageStart, outageLen) {
  const s = api.Simulation.multipath_knobs(f64([0.05]), f64([0.5]), u32([50]), u32([4]),
    64, "continuum", undefined, 50, null,
    T, 0, 0.5 * C, 2000, f64([outageStart]), f64([outageLen]));
  if (!runToEnd(s)) throw new Error(`stream cell T=${T} did not finish`);
  return { t: s.get_share_t(), any: s.get_share_any(), l1: s.get_l1_viol(), cv: s.get_commit_viol() };
}
const SIDE = [0.90, 0.95, 1.05, 1.10], GRID = [0.98, 0.99, 1.0, 1.01, 1.02];
function bound(T0, outageStart, outageLen, label) {
  const at = m => streamShares(T0 * m, outageStart, outageLen);
  const side = SIDE.map(at), grid = GRID.map(at);
  let allOk = true; const lines = [];
  for (const key of ["t", "any"]) {
    const sd = side.map(r => r[key]), g = grid.map(r => r[key]);
    // tolerance per 1 % step: 1.5 * max side slope * 0.01 T + one unit's quantum
    const sl = Math.max(Math.abs(sd[1] - sd[0]), Math.abs(sd[3] - sd[2])) / (0.05 * T0);
    const tol = 1.5 * sl * 0.01 * T0 + 1 / 2000;
    // the same check for the real series and the planted one: every
    // neighbouring pair within tol, and 0.4 -> 0.4 * 1.02 (two 1 % steps)
    // within 2 tol
    const within = series =>
      [1, 2, 3, 4].every(i => Math.abs(series[i] - series[i - 1]) <= tol) &&
      Math.abs(series[4] - series[2]) <= 2 * tol;
    const pairs = within(g), span = pairs;
    const planted = g.slice(); planted[2] += 5 * tol;   // positive control
    check(`share_${key} continuous in T at ${T0} s (${label})`, pairs,
      `grid ${g.map(v => v.toFixed(4)).join(" ")}, tol ${tol.toFixed(5)}`);
    check(`share_${key} planted step of 5 tol fails the same bound (${label})`, !within(planted));
    allOk = allOk && pairs && span;
  }
  const viol = [...side, ...grid].reduce((s, r) => s + r.l1 + r.cv, 0);
  check(`l1_viol and commit_viol read 0 across the T grid (${label})`, viol === 0, `${viol}`);
  return allOk;
}
// Without an outage this cell delivers everything inside 0.4 s (no power;
// reported), so the same bound is also run with a 0.5 s outage at 0.3 s,
// where T binds.
bound(0.4, INF, 0, "stream, no outage");
bound(0.4, 0.3, 0.5, "stream, outage 0.3 s + 0.5 s");

// ---- 4. out-of-domain knobs throw ---------------------------------------
function throwsOn(T, H, rate = INF) {
  try {
    api.Simulation.multipath_knobs(f64([0.05]), f64([0.5]), u32([50]), u32([4]),
      64, "continuum", undefined, 50, null, T, H, rate, 2000, f64([INF]), f64([0]));
    return false;
  } catch (e) { return true; }
}
check("constructor throws for T = 0", throwsOn(0, INF));
check("constructor throws for T = NaN", throwsOn(NaN, INF));
check("constructor throws for T < 0", throwsOn(-1, INF));
check("constructor throws for H = -1", throwsOn(INF, -1));
check("constructor throws for H = NaN", throwsOn(INF, NaN));
check("constructor throws for lambda = 0", throwsOn(INF, INF, 0));
check("constructor accepts the ends T = inf, H = 0 and H = inf", !throwsOn(INF, 0) && !throwsOn(INF, INF));
}

if (failures > 0) {
  console.error(`\n${failures} check(s) FAILED`);
  process.exit(1);
}
console.log("\nAll visualizer engine checks passed.");
