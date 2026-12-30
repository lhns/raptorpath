// Headless test of the BUILT visualizer's UI LAYER (stub DOM).
//
// test_visualizer.mjs gates the ENGINE block (wasm + SimWrapper); this file
// gates the WIRING above it — the (δ, λ, H) dials → hint → sim routing,
// the named points, readout rendering, the span-machine law panel, the
// delivery-price routing and its executes witness, the page deny check, and
// UI responsiveness (test_knobs_ui.mjs folded in, viz-lambda-scope step 9). Engine tests and UI tests can each stay green while the
// wire between them is broken (e.g. the Bulk preset not routing to the
// engine's late-is-fine law), so the routing itself is gated here (the
// visualizer-scale instance of MEASUREMENT DISCIPLINE rule 1: prove the
// mechanism under test actually executes). Run by
// build_visualizer.sh after the engine gates; a failure fails the build.
//
// Usage: node raptorpath-visualizer/test_visualizer_ui.mjs

import { readFileSync } from "node:fs";

const html = readFileSync(
  new URL("./interactive-visualizer.html", import.meta.url),
  "utf8"
);

// ---- stub DOM ----------------------------------------------------------
const ids = new Set();
for (const m of html.matchAll(/id="([^"]+)"/g)) ids.add(m[1]);

const attrs = {};
for (const m of html.matchAll(/<(input|select|button|canvas)\b[^>]*id="([^"]+)"[^>]*>/g)) {
  const t = m[0];
  attrs[m[2]] = {
    tag: m[1],
    value: (t.match(/value="([^"]+)"/) || [])[1],
    min: (t.match(/min="([^"]+)"/) || [])[1],
    max: (t.match(/max="([^"]+)"/) || [])[1],
  };
}
for (const m of html.matchAll(/<select\b[^>]*id="([^"]+)"[^>]*>([\s\S]*?)<\/select>/g)) {
  const sel = (m[2].match(/<option value="([^"]*)" selected>/) ||
               m[2].match(/<option value="([^"]*)">/) || [])[1];
  attrs[m[1]] = { tag: "select", value: sel !== undefined ? sel : "" };
}

function ctx2d() {
  const noop = () => {};
  return new Proxy({}, {
    get: (_, k) => (k === "measureText" ? () => ({ width: 10 }) : (typeof k === "string" ? noop : undefined)),
    set: () => true,
  });
}

const listeners = {};
function makeEl(id) {
  const a = attrs[id] || {};
  const el = {
    id,
    value: a.value !== undefined ? a.value : "0",
    min: a.min, max: a.max,
    textContent: "", innerHTML: "",
    style: {},
    classList: { toggle: () => {}, add: () => {}, remove: () => {}, contains: () => false },
    rows: [{}],
    insertRow() {
      const row = { cells: [], insertCell() { const c = { textContent: "" }; row.cells.push(c); return c; } };
      this.rows.push(row);
      return row;
    },
    deleteRow(i) { this.rows.splice(i, 1); },
    appendChild: () => {},
    setAttribute: () => {},
    getAttribute: () => "tip",
    getBoundingClientRect: () => ({ left: 0, top: 0, right: 100, bottom: 20, width: 100, height: 20 }),
    addEventListener(ev, fn) { (listeners[id] = listeners[id] || {})[ev] = fn; },
    getContext: ctx2d,
    clientWidth: 900, clientHeight: 200, width: 900, height: 200,
    options: [], selectedIndex: 0,
  };
  return el;
}
const els = {};
function getEl(id) {
  if (!els[id]) {
    if (!ids.has(id)) throw new Error("getElementById('" + id + "') — id NOT IN HTML");
    els[id] = makeEl(id);
  }
  return els[id];
}

let rafQueue = [];
const documentStub = {
  getElementById: getEl,
  createElement: () => makeEl("_dyn" + Math.random()),
  body: { appendChild: () => {} },
  addEventListener: () => {},
};
const windowStub = {
  resizeFns: [],
  addEventListener(ev, fn) { if (ev === "resize") this.resizeFns.push(fn); },
  devicePixelRatio: 1,
  innerWidth: 1400, innerHeight: 900,
};

// ---- run the whole script block (engine + UI) --------------------------
const m = html.match(/<script>([\s\S]*)<\/script>/);
const fn = new Function(
  "document", "window", "requestAnimationFrame", "cancelAnimationFrame", "performance",
  m[1] +
    "\n;return { resetSim, updateLabels, updateReadouts, drawRstarChart, spanLaw, spanStep, drawSpanViz, updateSpanQuants, WALLS, sim: () => sim, animate, setRunning: v => { running = v; }," +
    " getParams, spanViz, KN_ROWS, drawUnitStrip, COLORS, pinned: () => pinned, drawDelayChart, CLASS_COLORS, drawBudgetBars, drawQueueStrip, drawGiveUpCurve, named_point };"
);
// Stub clock for the frame-budget gate: every read advances `clockStep` ms.
let clockNow = 0, clockStep = 0;
const perfStub = { now: () => (clockNow += clockStep) };
const api = fn(documentStub, windowStub, cb => { rafQueue.push(cb); return rafQueue.length; }, () => {}, perfStub);

let failures = 0;
function check(name, cond, detail = "") {
  if (cond) console.log(`PASS  ${name}${detail ? "  (" + detail + ")" : ""}`);
  else { console.error(`FAIL  ${name}  ${detail}`); failures++; }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---- independent slider -> value maps (written out here so a wrong map in
// the page cannot pass by agreeing with itself) -----------------------------
const mapLam = u => 1 / u - 1;                   // μ = u; u = 0: 1/0 − 1 = Infinity
const mapH = u => 0.02 * (u / (1 - u)) ** 2;     // u = 0: 0; u = 1: Infinity
const mapLoad = u => u / (1 - u);                // u = 1: Infinity
const C = 4 * (1 - 0.05) * 1000;                 // default path: cap 4, eps 5 %
// exact at the ends (Infinity, 0); the page's x*x and the test's ** differ in the last bit
const relNear = (a, b, tol = 1e-9) => a === b || Math.abs(a - b) <= tol * Math.abs(b);
const eq = (a, b) => relNear(a, b, 1e-12);
const set = (id, v) => { getEl(id).value = String(v); };
const get = id => parseFloat(getEl(id).value);
const SLIDERS = ["sl-mu", "sl-h", "sl-dprice", "sl-load", "sl-outstart", "sl-outlen",
                 "sl-eps", "sl-q", "sl-rtt", "sl-cap", "sl-w", "sl-budget"];
const snap = () => Object.fromEntries(SLIDERS.map(id => [id, getEl(id).value]));

// ---- checks ------------------------------------------------------------
check("init: sim constructed", api.sim() !== null);
const dflt = snap();
const reset = () => { for (const [k, v] of Object.entries(dflt)) set(k, v); };
check("init: law revision printed in the footer",
  getEl("kn-rev").textContent === api.sim().knobLawRevision && getEl("kn-rev").textContent.length > 1,
  getEl("kn-rev").textContent);
check("init: the page is the one page (no proposal banner)", !/PROPOSAL/.test(html));

// The δ dial across the continuum: law sane, sim steps at every position.
for (const lg of [-2.30103, -1.5, -0.30103, 0.7, 1.69897]) {
  getEl("sl-dprice").value = String(lg);
  api.updateLabels();
  api.drawRstarChart();
  api.resetSim();
  const s = api.sim();
  for (let i = 0; i < 120; i++) s.step();
  api.updateReadouts();
  const law = api.spanLaw();
  check("δ=10^" + lg.toFixed(2) + ": law sane + sim steps",
    isFinite(law.aStar) && law.aStar >= 1 && law.mStar >= 2 && law.mStar <= 32 &&
    law.delta >= 1,
    `A*=${law.aStar.toFixed(1)} M*=${law.mStar} Δ=${law.delta} r*=${law.rStar.toFixed(3)}`);
}

// Preset buttons = the protocol hints, wired to the dial.
check("hint preset buttons wired",
  listeners["btn-d-bulk"] && listeners["btn-d-bulk"].click &&
  listeners["btn-d-auto"].click && listeners["btn-d-rt"].click);
listeners["btn-d-rt"].click();
check("Realtime preset sets the dial",
  Math.abs(parseFloat(getEl("sl-dprice").value) - Math.log10(50)) < 1e-6);

// Routing (the gap this file exists for) — the no-mode-switch invariant:
// one hint string at every dial position (presets and between them). Any
// position constructing a different hint is a mode switch. With the λ dial
// at its default (μ = 0) every δ position runs λ = ∞, read back from the
// sim; the (δ, λ, H) corners, finite λ and H = 0 among them, are gated in K1.
{
  const positions = [-2.30103, -1.5, -0.30103, 0.7, 1.69897];
  let oneHint = true, seen = "", lambdaInf = true, lam = "";
  for (const lg of positions) {
    getEl("sl-dprice").value = String(lg);
    api.resetSim();
    if (api.sim().hint !== "continuum") { oneHint = false; seen = api.sim().hint + " @ 10^" + lg; }
    if (api.sim().deliveryPrice !== Infinity) { lambdaInf = false; lam = api.sim().deliveryPrice + " @ 10^" + lg; }
  }
  check("NO-MODE-SWITCH: one hint ('continuum') at every dial position",
    oneHint, seen || "5 positions");
  check("every δ position at μ = 0 runs λ = ∞ (no ρ dial, no custom_rho)",
    lambdaInf && !html.includes('id="sl-rhoc"') && !/customRho/.test(html), lam || "5 positions");
}
// The Bulk end must reach late-is-fine THROUGH the UI path: settled
// mid-stream r ~ 0 at ε = 5% (window excludes estimator warm-up).
listeners["btn-d-bulk"].click();
{
  const s = api.sim();
  let maxR = 0;
  for (let i = 0; i < 300; i++) { s.step(); if (i >= 100) maxR = Math.max(maxR, s.rLive); }
  check("Bulk end: settled mid-stream r ~ 0 through the UI path",
    maxR < 1e-3, `settled max r=${maxR}`);
}

// Morph with Auto-derived W*(δ): Realtime = fresh spans inside W*;
// Bulk = spans pinned at the (small, derived) window with a DEEPER M*.
listeners["btn-d-rt"].click();
const lawRt = api.spanLaw();
listeners["btn-d-bulk"].click();
const lawBulk = api.spanLaw();
check("morph: Realtime fresh spans (A* < W*), Bulk pinned at W* with deeper M*",
  lawRt.aStar < lawRt.p.W && lawBulk.aStar >= lawBulk.p.W && lawBulk.mStar > lawRt.mStar,
  `rt A*=${lawRt.aStar.toFixed(0)}/W*=${lawRt.p.W} M*=${lawRt.mStar}; bulk A*=${lawBulk.aStar.toFixed(0)}/W*=${lawBulk.p.W} M*=${lawBulk.mStar}`);
check("morph: Bulk r* = 0, Realtime r* > 0",
  lawBulk.rStar === 0 && lawRt.rStar > 0, `rt r*=${lawRt.rStar.toFixed(3)}`);
check("morph: deadline D shrinks toward Realtime",
  lawRt.D < lawBulk.D, `rt D=${lawRt.D.toFixed(0)}ms, bulk D=${lawBulk.D.toFixed(0)}ms`);

// Span cartoon runs at both ends; the stall transients age holes past D
// and ARQ serves them (no shed law: a give-up is the λ law's, §3.9).
for (const preset of ["btn-d-bulk", "btn-d-rt"]) {
  listeners[preset].click();
  const law = api.spanLaw();
  for (let i = 0; i < 600; i++) api.spanStep(law, 1.2);
  api.drawSpanViz(law);
  api.updateSpanQuants(law);
}
{
  getEl("sl-eps").value = "0.10";
  listeners["btn-d-rt"].click();
  const law = api.spanLaw();
  check("span law carries no give-up budget (the ρ budget went with step 7)",
    law.budget === undefined && law.userRho === undefined);
  for (let i = 0; i < 4000; i++) api.spanStep(law, 1.2);
  api.updateSpanQuants(law);
  const counters = getEl("span-counters").innerHTML;
  check("span cartoon serves holes by ARQ (resolved counted, no shed)",
    /resolved (\d+)/.test(counters) && parseInt(counters.match(/resolved (\d+)/)[1]) > 0 && !/shed/.test(counters),
    counters.replace(/<[^>]*>/g, "").slice(0, 100));
  check("span contract names λ = ∞",
    getEl("q-contract").textContent.includes("λ = Infinity"), getEl("q-contract").textContent);
}

// The contract line names the delivery price the run uses; the Bulk end
// still reaches pure ARQ through the UI path with the verdict executing.
getEl("sel-npaths").value = "1";
listeners["sel-npaths"].change();
getEl("sl-eps").value = "0.10"; getEl("sl-q").value = "0.3"; getEl("sl-rtt").value = "80";
listeners["btn-d-bulk"].click();
check("contract line names the named point λ = ∞",
  getEl("delta-derived").innerHTML.includes("λ = Infinity"),
  getEl("delta-derived").innerHTML.replace(/<[^>]*>/g, ""));
{
  const s = api.sim();
  let maxR = 0;
  for (let i = 0; i < 300; i++) { s.step(); if (i >= 100) maxR = Math.max(maxR, s.rLive); }
  check("Bulk at λ = ∞: settled mid-stream pure ARQ through the UI path",
    maxR < 1e-2, `settled max r=${maxR}`);
  for (let i = 0; i < 20000 && !s.finished; i++) s.step();
  check("Bulk at λ = ∞: the verdict executes, nothing is given up",
    s.judged > 0 && s.givenUp === 0, `judged=${s.judged}, givenUp=${s.givenUp}`);
}

// 2-path topology: responsiveness regression gate. The single-path
// baseline runs are full transfers with ~W² decode cost, so they must run
// chunked and cached off the change handler, which itself must return
// promptly.
getEl("sl-eps").value = "0.05"; getEl("sl-q").value = "0.5"; getEl("sl-rtt").value = "50";
listeners["btn-d-auto"].click();
getEl("sel-npaths").value = "2";
listeners["sel-npaths"].change();
{
  const t0 = Date.now();
  getEl("sel-preset").value = "c8";
  listeners["sel-preset"].change();
  const dt = Date.now() - t0;
  check("topology change returns promptly (< 800 ms; was seconds when sync)",
    dt < 800, `${dt}ms`);
  const s = api.sim();
  for (let i = 0; i < 400; i++) s.step();
  api.updateReadouts();
  check("2-path c8: store gauge rendered",
    getEl("store-pct").textContent.includes("/ 1024"), getEl("store-pct").textContent);
  check("2-path c8: per-path clock note rendered",
    getEl("mp-clocks").innerHTML.includes("per-path recovery clocks"));
  check("2-path c8: store note carries both release laws",
    getEl("store-note").innerHTML.includes("SACK-clocked") &&
    getEl("store-note").innerHTML.includes("frontier-clocked"));
  // The async baseline lands and the aggregation readout completes.
  let waited = 0;
  while (!s.baselineReady && waited < 30000) { await sleep(50); waited += 50; }
  api.updateReadouts();
  check("§16.6 baseline lands async; aggregation factor rendered",
    s.baselineReady && getEl("mp-agg").innerHTML.includes("aggregation factor"),
    `after ~${waited}ms`);
  // The memo: an immediate topology re-flip must hit the cache.
  getEl("sel-preset").value = "c7";
  listeners["sel-preset"].change();
  getEl("sel-preset").value = "c8";
  const t1 = Date.now();
  listeners["sel-preset"].change();
  let w2 = 0;
  while (!api.sim().baselineReady && w2 < 5000) { await sleep(10); w2 += 10; }
  check("baseline memo: repeated topology flip resolves from cache (< 1 s)",
    api.sim().baselineReady && (Date.now() - t1) < 1000, `${Date.now() - t1}ms`);
}


// Frame budget: animate() stops stepping when elapsed + last step cost would
// exceed STEP_BUDGET_MS = 12 (the last decile's steps cost 50+ ms each), but
// always makes progress, and does the full speed's worth of steps when the
// clock says steps are cheap.
{
  getEl("sel-speed").value = "25";
  api.resetSim();
  const s0 = api.sim();
  const tick = () => s0.tick;
  const run = (step) => {
    clockStep = step;
    const t = tick();
    api.setRunning(true);
    api.animate();
    api.setRunning(false);
    return tick() - t;
  };
  const cheap = run(0.001);
  const slow = run(5);
  const glacial = run(100);
  const two = run(2);
  clockStep = 0;
  check("animate: cheap steps -> full speed steps (25)", cheap >= 20, `${cheap} ticks`);
  // Predictive rule: stop before the step whose (elapsed + last step) would pass STEP_BUDGET_MS = 12.
  const fits = (n, ms) => n >= 1 && (n - 1) * ms + ms <= 12 + 1e-9 && n * ms + ms > 12 - 1e-9;
  check("animate: 5 ms/step stops before overrunning 12 ms", fits(slow, 5), `${slow} ticks`);
  check("animate: 2 ms/step stops before overrunning 12 ms", fits(two, 2), `${two} ticks`);
  check("animate: step slower than the budget -> still exactly 1 step", glacial === 1, `${glacial}`);
  rafQueue = [];
}

// r*(delta) chart reads only the dials: never redrawn per play frame, but
// redrawn on dial change and Reset (spy: each draw does one getContext on it).
{
  const cv = getEl("rstar-chart");
  const orig = cv.getContext;
  let draws = 0;
  cv.getContext = (...a) => { draws++; return orig(...a); };
  getEl("sel-speed").value = "5";
  api.resetSim();
  draws = 0;
  api.setRunning(true);
  for (let i = 0; i < 5; i++) api.animate();
  api.setRunning(false);
  check("r* chart: NOT redrawn during play frames", draws === 0, `${draws} draws in 5 frames`);
  listeners["sl-dprice"].input();
  check("r* chart: redrawn on a dial change", draws === 1, `${draws}`);
  draws = 0;
  listeners["btn-reset"].click();
  check("r* chart: redrawn on Reset", draws >= 1, `${draws}`);
  cv.getContext = orig;
  rafQueue = [];
}

// fitCanvas caches client sizes: reads them once, not per call (no forced layout).
{
  const cv = getEl("rstar-chart");
  let reads = 0, cw = 900;
  Object.defineProperty(cv, "clientWidth", { get() { reads++; return cw; }, configurable: true });
  windowStub.resizeFns.forEach(f => f()); // drops the cache and redraws (1 read)
  for (let i = 0; i < 5; i++) api.drawRstarChart();
  check("fitCanvas: client size read once across 5 draws", reads === 1, `${reads} reads`);
  cw = 600;
  windowStub.resizeFns.forEach(f => f());
  api.drawRstarChart();
  check("fitCanvas: window resize re-reads the size", reads === 2 && cv.width === 600, `${reads} reads, width ${cv.width}`);
}

// Wall chain intact.
check("wall chain: 9 walls", api.WALLS.length === 9);
for (let i = 0; i < 9; i++) listeners["wall-next"].click();
check("wall chain wraps", getEl("wall-idx").textContent === "1 / 9");

// Drain pending animation frames without error.
for (let i = 0; i < 8 && rafQueue.length; i++) {
  const q = rafQueue; rafQueue = [];
  for (const cb of q) cb(i * 16);
}
check("rAF frames drain without error", true);

// =========================================================================
// THE DIALS (δ, λ, H), the workload and the readouts (folded from
// test_knobs_ui.mjs, plan docs/derivations/visualizer-three-knobs-plan.md
// section 5.4 item 11; viz-lambda-scope step 9).
// =========================================================================
// Back to one path at the defaults (the sections above changed the topology).
getEl("sel-npaths").value = "1";
listeners["sel-npaths"].change();
reset();
api.resetSim();

// ---- K1. routing: ONE hint at every (δ, λ, H) position; λ, H and the load
// reach the model as the independent maps give them --------------------------
function routeAt(label, want) {
  let err = "";
  try {
    api.resetSim();
    const s = api.sim();
    for (let i = 0; i < 100; i++) s.step();
    api.updateReadouts();
    api.updateLabels();
    const p = api.getParams();
    const okHint = s.hint === "continuum" && p.hint === "continuum";
    const okD = relNear(p.customDelta, Math.pow(10, get("sl-dprice")));
    const okL = eq(p.deliveryPrice, want.lam) && eq(s.inner.get_delivery_price(), want.lam);
    const okT = typeof s.inner.get_lifetime_s !== "function";
    const okH = eq(s.inner.get_hold_s(), want.h);
    const okLoad = eq(s.inner.get_source_rate(), want.load * C);
    if (!(okHint && okD && okL && okT && okH && okLoad))
      err = `hint ${s.hint} delta ${p.customDelta} lambda ${p.deliveryPrice}/${s.inner.get_delivery_price()} (want ${want.lam}) ` +
            `T ${s.inner.get_lifetime_s()} H ${s.inner.get_hold_s()} (want ${want.h}) ` +
            `lambda_in ${s.inner.get_source_rate()} (want ${want.load * C})`;
  } catch (e) { err = "THROWS " + e; }
  check(label, err === "", err);
}
const here = () => ({ lam: mapLam(get("sl-mu")), h: mapH(get("sl-h")), load: mapLoad(get("sl-load")) });
{
  // every position of each dial (both ends included), the others at the default
  for (const u of [0, 0.01, 0.1, 0.5, 0.9, 0.99, 1]) {
    reset(); set("sl-mu", u);
    routeAt(`λ slider μ=${u}: one hint, λ = 1/μ − 1 routed, no T`, here());
  }
  for (const u of [0, 0.01, 0.1, 0.5, 0.9, 0.99, 1]) {
    reset(); set("sl-h", u);
    routeAt(`H slider u=${u}: one hint, hold routed`, here());
  }
  for (const lg of [-2.30103, -1.5, -0.30103, 0.7, 1.69897]) {
    reset(); set("sl-dprice", lg);
    routeAt(`delta slider 10^${lg}: one hint, λ routed`, here());
  }
  for (const u of [0.05, 0.1, 1 / 3, 0.545, 0.9, 0.99, 1]) {
    reset(); set("sl-load", u);
    routeAt(`load slider u=${u}: one hint, source rate routed`, here());
  }
  // THE NO-MODE-SWITCH GATE (CLAUDE.md): one hint string at every corner of
  // the (δ, λ, H) dials, finite λ (μ = 0.5, 1) and H = 0 among them; λ and H
  // routed at each, and neither a T nor a ρ reaches the constructor.
  let corners = 0, bad = "";
  for (const lg of [-2.30103, -0.30103, 1.69897]) for (const mu of [0, 0.5, 1]) for (const hu of [0, 0.5, 1]) {
    reset(); set("sl-dprice", lg); set("sl-mu", mu); set("sl-h", hu);
    api.resetSim();
    const s = api.sim(), p = api.getParams();
    for (let i = 0; i < 80; i++) s.step();
    api.updateReadouts();
    corners++;
    if (s.hint !== "continuum" || p.hint !== "continuum" || !relNear(p.customDelta, Math.pow(10, lg)) ||
        !eq(s.inner.get_delivery_price(), mapLam(mu)) || !eq(s.inner.get_hold_s(), mapH(hu)) ||
        typeof s.inner.get_lifetime_s === "function" || "lifetimeS" in p || "customRho" in p || "custom_rho" in p)
      bad = `delta 10^${lg} mu ${mu} H u ${hu}: hint ${s.hint}, lambda ${s.inner.get_delivery_price()}, H ${s.inner.get_hold_s()}`;
  }
  check("NO-MODE-SWITCH: one hint ('continuum') at all 27 (δ, λ, H) corners, finite λ and H = 0 included",
    bad === "" && corners === 27, bad || `${corners} corners`);
  // λ, H and the workload together (a mode switch would show in a corner)
  corners = 0; bad = "";
  for (const mu of [0, 0.5, 1]) for (const hu of [0, 0.5, 1]) for (const lu of [0.05, 1 / 3, 1]) {
    reset(); set("sl-mu", mu); set("sl-h", hu); set("sl-load", lu);
    api.resetSim();
    const s = api.sim();
    for (let i = 0; i < 80; i++) s.step();
    api.updateReadouts();
    corners++;
    if (s.hint !== "continuum" || !eq(s.inner.get_delivery_price(), mapLam(mu)) ||
        !eq(s.inner.get_hold_s(), mapH(hu)) || !eq(s.inner.get_source_rate(), mapLoad(lu) * C))
      bad = `mu ${mu} H u ${hu} load u ${lu}`;
  }
  check("routing at the 27 corners of the λ x H x load dials", bad === "", bad || `${corners} corners`);
  // the page has no T anywhere (no dial, no constructor argument, no glue)
  // and no ρ dial feeding the simulation
  check("no T on the page or in the model's constructor; the explainer's ρ is not a simulation input",
    !ids.has("sl-t") && !/lifetime_s|lifetimeS|get_lifetime/.test(html) && !ids.has("sl-rhoc") &&
    !/customRho|custom_rho/.test(html.slice(html.indexOf("// UI"))));
  reset(); set("sl-outstart", 0.3); set("sl-outlen", 0.5); set("sl-load", 1 / 3);
  api.resetSim();
  check("outage sliders route (start/length reach the run)",
    api.getParams().outageStartS === 0.3 && api.getParams().outageLenS === 0.5);
  // the input/change listeners of the dials are wired (the sweep above calls
  // resetSim directly, so a broken `change` listener would pass it)
  for (const [id, u, label] of [["sl-mu", 0.5, "v-lam"], ["sl-h", 0.5, "v-h"], ["sl-load", 0.5, "v-load"],
                                ["sl-outstart", 0.9, "v-outstart"], ["sl-outlen", 0.4, "v-outlen"]]) {
    reset(); api.resetSim();
    const before = api.sim(), text0 = getEl(label).textContent;
    set(id, u);
    listeners[id].input();
    check(`${id}: input updates its label live`, getEl(label).textContent !== text0, `${text0} -> ${getEl(label).textContent}`);
    check(`${id}: input does not rebuild the run`, api.sim() === before);
    listeners[id].change();
    const p = api.getParams(), s2 = api.sim();
    check(`${id}: change rebuilds the run with the new value`,
      s2 !== before && eq(s2.inner.get_delivery_price(), mapLam(get("sl-mu"))) &&
      eq(s2.inner.get_hold_s(), mapH(get("sl-h"))) &&
      eq(s2.inner.get_source_rate(), mapLoad(get("sl-load")) * C) &&
      p.outageStartS === get("sl-outstart") && p.outageLenS === get("sl-outlen"));
  }
  reset();
}

// ---- K2. named points write the export's (δ, λ, H) and nothing else ----------
{
  const HINTS = { "btn-p-bulk": "bulk", "btn-p-auto": "auto", "btn-p-rt": "realtime" };
  for (const [id, hint] of Object.entries(HINTS)) {
    const [wd, wl, wh] = Array.from(api.named_point(hint));
    check(`${id}: wired`, !!(listeners[id] && listeners[id].click));
    // start from a state that differs from every point everywhere
    reset();
    set("sl-mu", 0.3); set("sl-h", 0.3); set("sl-dprice", 0.3);
    set("sl-load", 0.7); set("sl-outstart", 0.5); set("sl-outlen", 0.4);
    set("sl-eps", 0.1); set("sl-q", 0.3); set("sl-rtt", 80); set("sl-cap", 3); set("sl-w", 100);
    const before = snap();
    listeners[id].click();
    const after = snap();
    const d = Math.pow(10, get("sl-dprice")), lam = mapLam(get("sl-mu")), h = mapH(get("sl-h"));
    const untouched = SLIDERS.filter(k => !["sl-mu", "sl-h", "sl-dprice"].includes(k)).every(k => after[k] === before[k]);
    check(`${id}: writes named_point('${hint}') = (δ ${wd}, λ ${wl}, H ${wh}) and nothing else`,
      relNear(d, wd) && relNear(lam, wl) && relNear(h, wh) && untouched,
      `delta ${d}, lambda ${lam}, H ${h}, untouched ${untouched}`);
    const s = api.sim();
    check(`${id}: the run it starts carries the point`,
      relNear(s.inner.get_delivery_price(), wl) && relNear(s.inner.get_hold_s(), wh) && s.hint === "continuum" &&
      relNear(api.getParams().customDelta, wd));
  }
  check("the named points are the engine's: Realtime H = 0, Bulk and Auto H = ∞, λ = ∞ at all three",
    api.named_point("realtime")[2] === 0 && api.named_point("bulk")[2] === Infinity &&
    ["bulk", "auto", "realtime"].every(k => api.named_point(k)[1] === Infinity));
  // the buttons never read the workload: the same point at every load
  let same = true;
  for (const lu of [0.05, 1 / 3, 1]) {
    reset(); set("sl-load", lu);
    listeners["btn-p-rt"].click();
    if (mapLam(get("sl-mu")) !== api.named_point("realtime")[1] || mapH(get("sl-h")) !== 0) same = false;
  }
  check("presets never read the workload (Realtime: the same point at every load)", same);
  // workload buttons write only the load slider
  const WL = { "btn-w-object": Infinity, "btn-w-stream": 0.5, "btn-w-overload": 1.2 };
  for (const [id, want] of Object.entries(WL)) {
    reset(); set("sl-mu", 0.3); set("sl-h", 0.3); set("sl-dprice", 0.3);
    const before = snap();
    listeners[id].click();
    const after = snap();
    const only = SLIDERS.filter(k => k !== "sl-load").every(k => after[k] === before[k]);
    check(`${id}: writes lambda_in/C = ${want} and nothing else`,
      relNear(mapLoad(get("sl-load")), want) && only, `lambda_in/C ${mapLoad(get("sl-load"))}`);
    check(`${id}: the run carries lambda_in = ${want} C`, eq(api.sim().inner.get_source_rate(), want * C));
  }
  reset();
}

// ---- K3. readouts: infinity at the ends, text for NaN, the finite-λ run, pin ---
{
  reset(); set("sl-mu", 0); set("sl-h", 1); set("sl-load", 1);
  listeners["sl-mu"].input();
  check("λ = inf renders as an infinity sign", getEl("v-lam").textContent.startsWith("∞"), getEl("v-lam").textContent);
  check("H = inf renders as an infinity sign", getEl("v-h").textContent.includes("∞"), getEl("v-h").textContent);
  check("lambda_in = inf renders as an infinity sign", getEl("v-load").textContent.includes("∞"), getEl("v-load").textContent);
  set("sl-mu", 0.5); set("sl-h", 0); set("sl-load", 1 / 3); listeners["sl-mu"].input();
  check("finite values render as numbers (μ = 0.5 is λ = 1)",
    getEl("v-lam").textContent.startsWith("1.00") && getEl("v-h").textContent.startsWith("0.000") &&
    getEl("v-load").textContent.startsWith("0.50"),
    `${getEl("v-lam").textContent} | ${getEl("v-h").textContent} | ${getEl("v-load").textContent}`);
  const row = id => api.KN_ROWS.find(r => r[0] === id)[1];
  check("delay quantile past the delivered share renders as inf",
    row("dq99")({ delayQuantile: () => Infinity }).includes("∞"), row("dq99")({ delayQuantile: () => Infinity }));
  check("recovery NaN renders 'not within the run'",
    row("recovery")({ recoveryTime: NaN }) === "not within the run", row("recovery")({ recoveryTime: NaN }));
  check("recovery finite renders seconds", row("recovery")({ recoveryTime: 0.25 }) === "0.250 s");
  check("strict stall NaN renders 'none'", row("stall")({ strictStallBeyondOutage: NaN }) === "none");
  check("every readout row has a live and a pinned cell in the HTML",
    api.KN_ROWS.every(([id]) => ids.has("kr-" + id) && ids.has("kp-" + id)), `${api.KN_ROWS.length} rows`);

  // THE EXECUTES WITNESS at a finite-λ corner: the stream cell with an
  // outage at λ = 0 (μ = 1), H = 0, the Realtime δ, through the UI path. An
  // outage stretches d(s), so the law gives up (paper §3.9, "Degenerate").
  reset(); set("sl-mu", 1); set("sl-h", 0); set("sl-load", 1 / 3); set("sl-dprice", 1.69897);
  set("sl-outstart", 0.3); set("sl-outlen", 0.5);
  api.resetSim();
  const s = api.sim();
  let n = 0;
  while (!s.finished && n < 20000) { s.step(); n++; }
  api.updateReadouts();
  check("finite λ through the UI: the run finished (liveness)", s.finished, `${n} ticks`);
  check("finite λ through the UI: the verdict executes and gives up (judged > 0, given up > 0)",
    s.judged > 0 && s.givenUp > 0 && s.deliveryPrice === 0, `judged ${s.judged}, given up ${s.givenUp}`);
  check("finite λ through the UI: every unit decoded or given up",
    s.cumDecoded + s.givenUp === s.inner.get_num_source(), `${s.cumDecoded} + ${s.givenUp}`);
  check("readouts: given up and judged are the model's counts",
    getEl("kr-given-up").textContent === String(s.givenUp) && getEl("kr-judged").textContent === String(s.judged));
  check("commit_viol reads 0", getEl("kr-commitviol").textContent === "0", getEl("kr-commitviol").textContent);
  check("the delivered share renders a percentage below 100 %",
    /%$/.test(getEl("kr-share-any").textContent) && !getEl("kr-share-any").textContent.startsWith("100"),
    getEl("kr-share-any").textContent);
  check("bind gauges render", /^\d+$/.test(getEl("kr-rel-hold").textContent) && /^\d+$/.test(getEl("kr-rel-floor").textContent));
  // the give-up curve draws the model's share at each sampled μ, the run's μ dashed
  {
    const cv = getEl("giveup-canvas"), orig = cv.getContext, ys = [];
    let calls = 0;
    const real = s.inner;
    s.inner = new Proxy(real, { get(t, k) {
      const v = t[k];
      if (k === "get_give_up_share_at") return (l) => { calls++; return v.call(t, l); };
      return typeof v === "function" ? v.bind(t) : v;
    } });
    cv.getContext = () => new Proxy({}, {
      get: (_, k) => (k === "lineTo" ? (x, y) => ys.push(y) : k === "measureText" ? () => ({ width: 10 }) : (typeof k === "string" ? () => {} : undefined)),
      set: () => true,
    });
    api.drawGiveUpCurve();
    cv.getContext = orig; s.inner = real;
    const head = getEl("giveup-headline").textContent;
    check("give-up curve: one model call per sample, the headline names the run's counts",
      calls > 1 && ys.length >= calls && head.includes("judged: " + s.judged) && head.includes("given up: " + s.givenUp),
      `${calls} samples, ${head}`);
    check("give-up curve: at the run's λ the model's share is given up / judged",
      Math.round(real.get_give_up_share_at(s.deliveryPrice) * s.judged) === s.givenUp);
  }

  // pin: a display snapshot beside the live column
  listeners["btn-pin"].click();
  const pinnedNow = api.KN_ROWS.every(([id]) => getEl("kp-" + id).textContent === getEl("kr-" + id).textContent);
  check("pin: the pinned column equals the live one at the moment of pinning", pinnedNow);
  set("sl-mu", 0); set("sl-load", 1); api.resetSim();
  for (let i = 0; i < 60; i++) api.sim().step();
  api.updateReadouts();
  check("pin: the live column moves on, the pinned one stays",
    getEl("kp-units").textContent === `${s.unitsOut} / 2000` && getEl("kr-units").textContent !== getEl("kp-units").textContent,
    `${getEl("kp-units").textContent} vs ${getEl("kr-units").textContent}`);
  check("pin: caption names the pinned run", getEl("kn-pin-caption").textContent.includes("pinned: λ = 0.00"),
    getEl("kn-pin-caption").textContent);
  listeners["btn-unpin"].click();
  check("unpin clears the column", getEl("kp-units").textContent === "–" && api.pinned() === null);
  reset();
}

// ---- K4. delivery by unit: out-of-order has its own colour -------------------
{
  function strip(hu) {
    reset(); set("sl-h", hu); set("sl-load", 1 / 3); set("sl-eps", 0.1);
    api.resetSim();
    const s = api.sim();
    let n = 0;
    while (!s.finished && n < 20000) { s.step(); n++; }
    const fills = new Set();
    const cv = getEl("unit-canvas"), orig = cv.getContext;
    cv.getContext = () => new Proxy({}, {
      get: (_, k) => (typeof k === "string" ? () => {} : undefined),
      set: (_, k, v) => { if (k === "fillStyle") fills.add(v); return true; },
    });
    api.drawUnitStrip();
    cv.getContext = orig;
    api.updateReadouts();
    return { s, fills };
  }
  const open = strip(0);
  const nOoo = open.s.oooUnits.reduce((a, b) => a + b, 0);
  check("H = 0 stream run has out-of-order units (precondition)", nOoo > 0, `${nOoo} units`);
  check("the out-of-order colour is drawn when oooUnits has a 1", open.fills.has(api.COLORS.ooo));
  check("out-of-order share readout is a percentage", /%$/.test(getEl("kr-ooo-share").textContent) &&
    !getEl("kr-ooo-share").textContent.startsWith("0.0"), getEl("kr-ooo-share").textContent);
  const strict = strip(1);
  check("H = inf: no out-of-order unit, colour not drawn",
    strict.s.oooUnits.every(b => b === 0) && !strict.fills.has(api.COLORS.ooo) &&
    getEl("kr-ooo-share").textContent.startsWith("0.0"), getEl("kr-ooo-share").textContent);
  check("on-time colour is drawn too", open.fills.has(api.COLORS.onTime));
  reset();
}

// ---- K5. addendum 1 A1: the delay-dot chart draws the model's classes ----------
// Routing witness: the dots drawn per colour equal the model's class counts, and
// while drawing the page calls nothing on the model but take_unit_events. The
// finite λ brings the undelivered class (a seq given up).
{
  reset(); set("sl-mu", 1); set("sl-h", 0); set("sl-load", 1 / 3); set("sl-eps", 0.1); set("sl-dprice", 1.69897);
  set("sl-outstart", 0.3); set("sl-outlen", 0.5);
  api.resetSim();
  const s = api.sim(), real = s.inner;
  const calls = {};
  const counting = new Proxy(real, {
    get(t, k) {
      const v = t[k];
      return typeof v === "function" ? (...a) => { calls[k] = (calls[k] || 0) + 1; return v.apply(t, a); } : v;
    },
  });
  let n = 0, frames = 0;
  while (!s.finished && n < 20000) {
    s.step(); n++;
    if (n % 50 === 0) { s.inner = counting; api.drawDelayChart(); api.drawUnitStrip(); s.inner = real; frames++; }
  }
  const fills = {};
  let style = null;
  const cv = getEl("delay-canvas"), orig = cv.getContext;
  cv.getContext = () => new Proxy({}, {
    get: (_, k) => (k === "fillRect" ? () => { fills[style] = (fills[style] || 0) + 1; }
      : k === "measureText" ? () => ({ width: 10 }) : (typeof k === "string" ? () => {} : undefined)),
    set: (_, k, v) => { if (k === "fillStyle") style = v; return true; },
  });
  s.inner = counting;
  api.drawDelayChart();
  s.inner = real; cv.getContext = orig;
  const counts = Array.from(real.get_class_counts());
  const want = {};
  for (let c = 1; c < counts.length; c++) if (api.CLASS_COLORS[c] !== undefined) want[api.CLASS_COLORS[c]] = (want[api.CLASS_COLORS[c]] || 0) + counts[c];
  for (const k of Object.keys(want)) if (want[k] === 0) delete want[k];
  check("A1 precondition: at finite λ the run ends with in-order, out-of-order and undelivered units",
    s.finished && counts[1] > 0 && counts[3] > 0 && counts[4] > 0, `classes ${counts} after ${n} ticks`);
  check("A1: drawn dots per colour equal the model's class counts (routing witness)",
    JSON.stringify(Object.entries(fills).sort()) === JSON.stringify(Object.entries(want).sort()),
    `drawn ${JSON.stringify(fills)} model ${JSON.stringify(want)}`);
  const names = Object.keys(calls);
  check("A1: while drawing, the page calls only take_unit_events on the model",
    names.length === 1 && names[0] === "take_unit_events" && calls.take_unit_events > frames,
    JSON.stringify(calls));
  const st = s.unitStore, final = Array.from(real.get_unit_classes());
  check("A1: the page's store (events only) equals the model's final classes",
    final.every((c, u) => st.cls[u] === c), `${final.length} units`);
  reset();
}

// ---- K6. addendum 1 A5: the resend budget dial, its bars and headline ----------
// and A6 option (b): the forward leg stays at its default (no page control).
{
  const mapBudget = u => 10 * (u / (1 - u)) ** 2;    // u = 1: Infinity
  for (const u of [0, 0.2, 0.5, 0.8, 0.99, 1]) {
    reset(); set("sl-budget", u);
    let err = "";
    try {
      api.resetSim();
      const s = api.sim(), p = api.getParams();
      for (let i = 0; i < 60; i++) s.step();
      api.updateReadouts();
      if (!(relNear(s.inner.get_resend_limit(), mapBudget(u)) && s.hint === "continuum" &&
            eq(p.deliveryPrice, mapLam(get("sl-mu")))))
        err = `limit ${s.inner.get_resend_limit()} want ${mapBudget(u)}`;
      for (let i = 0; i < s.numPaths; i++)
        if (!(s.inner.get_link_service_s(i) === 0 && s.inner.get_link_queue_s(i) === Infinity &&
              s.inner.get_link_prop_s(i) === 0)) err += ` path ${i} link not at the default`;
    } catch (e) { err = "THROWS " + e; }
    check(`budget slider u=${u}: limit routed, one hint, λ routed, default leg`, err === "", err);
  }
  check("budget: the unlimited end renders as an infinity sign",
    (reset(), set("sl-budget", 1), listeners["sl-budget"].input(), getEl("v-budget").textContent.includes("∞")),
    getEl("v-budget").textContent);
  reset(); set("sl-mu", 0.3); set("sl-h", 0.3); set("sl-load", 0.7);
  const before = snap();
  listeners["btn-budget-engine"].click();
  const after = snap();
  check("engine budget button writes 10 per 5 ms and nothing else",
    SLIDERS.filter(k => k !== "sl-budget").every(k => after[k] === before[k]) &&
    api.sim().inner.get_resend_limit() === 10,
    `limit ${api.sim().inner.get_resend_limit()}`);
  // a lossy stream with an outage at a small budget: the bars are the model's ring
  reset(); set("sl-budget", 0.25); set("sl-eps", 0.1); set("sl-load", 1 / 3);
  set("sl-outstart", 0.3); set("sl-outlen", 0.4);
  api.resetSim();
  const s = api.sim();
  let n = 0;
  while (!s.finished && n < 20000) { s.step(); n++; }
  const rects = [];
  const cv = getEl("budget-canvas"), orig = cv.getContext;
  cv.getContext = () => new Proxy({}, {
    get: (_, k) => (k === "fillRect" ? (x, y, w, h) => rects.push(h) : (typeof k === "string" ? () => {} : undefined)),
    set: () => true,
  });
  api.drawBudgetBars();
  cv.getContext = orig;
  const ring = Array.from(s.inner.get_budget_used());
  const scale = rects[ring.indexOf(Math.max(...ring))] / Math.max(...ring);
  check("budget bars: one bar per window, heights proportional to the model's ring",
    rects.length === ring.length && ring.length > 10 && ring.every((u, i) => Math.abs(rects[i] - u * scale) < 1e-9),
    `${rects.length} bars, ${ring.length} windows`);
  check("budget: no window exceeds the limit (precondition: the budget binds)",
    ring.every(u => u <= s.inner.get_resend_limit()) && s.inner.get_resend_braked_units() > 0,
    `limit ${s.inner.get_resend_limit().toFixed(3)}, held back ${s.inner.get_resend_braked_units()}`);
  const head = getEl("budget-headline").textContent;
  check("budget headline shows the held-back seqs, not the refusals first",
    head.startsWith("seqs held back: " + s.inner.get_resend_braked_units() + " "), head);
  api.updateReadouts();
  check("budget readouts: held-back seqs and refusals",
    getEl("kr-braked-units").textContent === String(s.inner.get_resend_braked_units()) &&
    getEl("kr-braked-attempts").textContent === String(s.inner.get_resend_braked_attempts()));
  reset();
}

// ---- K7. addendum 1 A4 under A6 option (b): the default leg draws no queue ----
{
  reset(); set("sl-h", 0); set("sl-load", 1 / 3); set("sl-eps", 0.1);
  set("sl-outstart", 0.3); set("sl-outlen", 0.4);
  api.resetSim();
  const s = api.sim(), real = s.inner, teed = [];
  const take = real.take_queue_samples.bind(real);
  real.take_queue_samples = () => { const v = take(); teed.push(...v); return v; };
  const heights = [];
  const cv = getEl("queue-strip"), orig = cv.getContext;
  cv.getContext = () => new Proxy({}, {
    get: (_, k) => (k === "fillRect" ? (x, y, w, h) => heights.push(h) : (typeof k === "string" ? () => {} : undefined)),
    set: () => true,
  });
  let n = 0;
  while (!s.finished && n < 20000) { s.step(); n++; if (n % 40 === 0) api.drawQueueStrip(); }
  heights.length = 0;   // each frame redraws every sample: check the last frame
  api.drawQueueStrip();
  cv.getContext = orig;
  api.updateReadouts();
  const paths = s.numPaths;
  check("A4 default leg: the queue strip drew one sample per tick and path, the model's own",
    teed.length === s.tick * paths && heights.length === teed.length && s.queueRows.flat().length === teed.length,
    `${heights.length} drawn, ${teed.length} sampled, ${s.tick} ticks x ${paths} paths`);
  check("A4 default leg: every drawn queue sample is 0",
    teed.every(v => v === 0) && heights.every(v => v === 0));
  let drops = 0, busy = 0;
  for (let i = 0; i < paths; i++) { drops += real.get_path_qdrop(i); busy += real.get_path_link_use(i); }
  check("A4 default leg: zero drops and zero link use, shown as 0",
    drops === 0 && busy === 0 && getEl("queue-note").textContent.startsWith("queue drops: 0 ") &&
    getEl("kr-qdrops").textContent === Array(paths).fill("0 / 0").join(" · "),
    `${getEl("queue-note").textContent} | ${getEl("kr-qdrops").textContent}`);
  check("A4 readouts: one-way delay per path renders (rtt/2 with the default leg)",
    getEl("kr-owd").textContent === "25.0 / 25.0 / 25.0 ms", getEl("kr-owd").textContent);
  delete real.take_queue_samples;
  reset();
}

// ---- K8. the CL-long preset (stage 3d's long capacity cell, scaled) ------------
{
  reset();
  const dialsBefore = ["sl-mu", "sl-h", "sl-dprice", "sl-budget"].map(id => getEl(id).value);
  listeners["btn-w-cl-long"].click();
  const s0 = api.sim(), p0 = api.getParams();
  check("CL-long preset: path, load, units and outage routed, no dial written",
    s0.inner.get_num_source() === 12000 && relNear(s0.inner.get_source_rate(), 800) &&
    s0.inner.get_path_rtt_ms(0) === 10 && s0.inner.get_path_capacity(0) === 1 && p0.eps === 0.03 &&
    p0.outageStartS === 2 && p0.outageLenS === 1.5 &&
    ["sl-mu", "sl-h", "sl-dprice", "sl-budget"].every((id, i) => getEl(id).value === dialsBefore[i]),
    `units ${s0.inner.get_num_source()} rate ${s0.inner.get_source_rate()} eps ${p0.eps}`);
  set("sl-dprice", -2.30103); set("sl-h", 0);
  api.resetSim();
  const s = api.sim();
  let n = 0;
  while (!s.finished && n < 20000) { s.step(); n++; }
  api.updateReadouts();
  check("CL-long preset at the Bulk δ, λ = ∞: the recovery time is readable",
    s.finished && /^\d+\.\d{3} s$/.test(getEl("kr-recovery").textContent), getEl("kr-recovery").textContent);
  getEl("sl-units").value = "2000";
  reset();   // the snapshot's channel sliders write the default path back
}

// ---- K9. the cartoon: ARQ serves every hole at every λ (it has no give-up law) --
{
  function cartoon(u) {
    reset(); set("sl-mu", u); set("sl-dprice", 1.69897);
    api.spanViz.holes = []; api.spanViz.fx = []; api.spanViz.t = 0; api.spanViz.delivered = 0;
    api.spanViz.sent = 0; api.spanViz.nextStall = 500; api.spanViz.stallUntil = 0;
    const law = api.spanLaw();
    for (let i = 0; i < 6000; i++) api.spanStep(law, 1.2);
    api.drawSpanViz(law);
    api.updateSpanQuants(law);
    return law;
  }
  for (const u of [0, 0.5, 1]) {
    const law = cartoon(u);
    check(`cartoon at λ slider μ=${u}: holes are delivered, none passed, no T law; the contract names λ`,
      api.spanViz.delivered > 0 && api.spanViz.passed === undefined && law.tMarkS === undefined &&
      !getEl("span-counters").innerHTML.includes("passed") &&
      getEl("q-contract").textContent.startsWith("λ = " + mapLam(u)),
      getEl("span-counters").innerHTML.replace(/<[^>]*>/g, "").slice(0, 90) + " | " + getEl("q-contract").textContent);
  }
  reset();
}

// ---- K10. page-script deny check -------------------------------------------------
// Over the UI script block (from the UI marker to the end of the script): no
// isFinite and no comparison against Infinity anywhere, and no comparison,
// truthiness or clamp on a line that names a λ, μ, H or T variable. The page
// names every such variable with one of these prefixes.
const T_H_NAME = /\b(lifetime\w*|hold\w*|tDial\w*|hDial\w*|tMark\w*|hMark\w*|slT|slH|slMu|T_SCALE|H_SCALE|deliveryPrice\w*|delivery_price|lambda\w*|lDial\w*|muDial\w*|mu|slL)\b/;
const LAMBDA_NAME = /\b(slMu|deliveryPrice\w*|lambda\w*|mu)\b/;
const CMP = /(<=|>=|===|!==|==|!=|<|>)/;
function stripCode(line) {
  return line
    .replace(/'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`(?:[^`\\]|\\.)*`/g, "''") // strings
    .replace(/\/\/.*$/, "")                                                    // line comment
    .replace(/\/\*.*?\*\//g, "")                                               // block comment
    .replace(/=>/g, "  ");                                                     // arrow
}
// Arguments passed into a knob_* law call are the allowed form (as in the
// crate's knob_deny.rs): drop each balanced knob_name(...) before the check.
function lawFree(line) {
  let out = '', rest = line, at;
  while ((at = rest.search(/\bknob_\w+\s*\(/)) >= 0) {
    out += rest.slice(0, at);
    let i = rest.indexOf('(', at), depth = 0;
    for (; i < rest.length; i++) {
      if (rest[i] === '(') depth++;
      else if (rest[i] === ')' && --depth === 0) { i++; break; }
    }
    out += 'law()';
    rest = rest.slice(i);
  }
  return out + rest;
}
function denyViolations(src) {
  const out = [];
  let visited = 0, visitedLambda = 0;
  src.split("\n").forEach((raw, i) => {
    const line = stripCode(raw);
    if (/\bisFinite\b|\bNumber\.isFinite\b/.test(line)) out.push(`${i + 1}: isFinite: ${raw.trim()}`);
    if (/(===?|!==?)\s*-?\s*Infinity\b|\bInfinity\s*(===?|!==?)/.test(line)) out.push(`${i + 1}: compare to Infinity: ${raw.trim()}`);
    // x - x === 0 (or any x - x) is an infinity test under another name.
    if (/\b([A-Za-z_$][\w$]*)\s*-\s*\1\b/.test(line)) out.push(`${i + 1}: x - x infinity idiom: ${raw.trim()}`);
    if (T_H_NAME.test(line)) {
      visited++;
      if (LAMBDA_NAME.test(line)) visitedLambda++;
      if (CMP.test(line)) out.push(`${i + 1}: comparison on a λ/μ/H/T variable: ${raw.trim()}`);
      // truthiness (H = 0 is falsy, exactly a preset) and clamps
      if (/\?|\|\||&&|!\s*[A-Za-z_$]|\bif\s*\(|\bMath\.(min|max)\b/.test(lawFree(line)) && T_H_NAME.test(lawFree(line)))
        out.push(`${i + 1}: truthiness or clamp on a λ/μ/H/T variable: ${raw.trim()}`);
    }
  });
  return { out, visited, visitedLambda };
}
{
  // self-test on planted fixtures: every form must be flagged, clean lines not
  const planted = [
    "if (Number.isFinite(x)) go();",
    "if (isFinite(x)) go();",
    "if (x === Infinity) go();",
    "if (x == Infinity) go();",
    "if (x !== Infinity) go();",
    "if (Infinity === x) go();",
    "if (lifetimeS < 1) go();",
    "if (holdS >= 0) go();",
    "if (tDial == 1) go();",
    "if (hDial !== 0) go();",
    "const c = lifetimeS <= x;",
    "const c = x > holdS;",
    "if (lifetimeS != 0) go();",
    "if (slT.value === '1') go();",
    "const delivered = (d - d === 0);",
    "if (holdS) go();",
    "const x = holdS ? a : b;",
    "const x = lifetimeS || 1;",
    "const x = Math.min(lifetimeS, 2);",
    "const x = !holdS;",
    "if (deliveryPrice < 1) go();",
    "const g = lambdaStar > deliveryPrice;",
    "if (mu === 0) go();",
    "const x = deliveryPrice ? a : b;",
    "const x = Math.min(lambda, 99);",
    "if (lDial !== 0) go();",
    "if (slMu.value > 0) go();",
    "const r = lambdaOfDial() < 1e9;",
    "const x = Math.max(lambdaOfDial(), 0);",
  ];
  const clean = [
    "const a = lifetimeS - oHatS;",
    "x.replace('Infinity', '∞');",
    "// if (lifetimeS < 1) in a comment",
    "const f = (lifetimeS) => lifetimeS * 2;",
    "const s = 'lifetimeS < 1';",
    "const t = Infinity;",
    "const n = a < b;",
    "const c = knob_within_lifetime(lifetimeS, d) ? a : b;",
    "const m = 1 / (1 + deliveryPrice);",
    "slMu.value = String(1 / (1 + lam));",
  ];
  const missed = planted.filter(l => denyViolations(l).out.length === 0);
  const falsePos = clean.filter(l => denyViolations(l).out.length > 0);
  check("deny check self-test: every planted form is flagged", missed.length === 0, missed.join(" | "));
  check("deny check self-test: clean lines are not flagged", falsePos.length === 0, falsePos.join(" | "));

  const ui = html.slice(html.indexOf("// UI"), html.lastIndexOf("</script>"));
  const { out, visited, visitedLambda } = denyViolations(ui);
  check("deny check visited the page's λ/μ and H lines", visited > 0 && visitedLambda > 0,
    `${visited} lines name a λ, μ, H or T variable, ${visitedLambda} of them λ or μ`);
  check("page script: no isFinite, no comparison on Infinity, no comparison on a λ, μ or H variable",
    out.length === 0, out.join(" | "));
  // the engine block's own SimWrapper: no presence test on knobs
  const eng = html.slice(html.indexOf("// WASM MODULE"), html.indexOf("// UI"));
  const wrapper = eng.slice(eng.indexOf("class SimWrapper"));
  check("SimWrapper: one construction path (no `if (knobs)` selecting a constructor)",
    !/if\s*\(\s*!?\s*knobs\b/.test(wrapper) && /knobs = MAIN_KNOBS/.test(wrapper) &&
    (wrapper.match(/Simulation\.multipath\b/g) || []).length === 0 &&
    (wrapper.match(/Simulation\.multipath_link/g) || []).length === 1);
}

// ---- K11. A1: the class drawings compare no delivery tick, delay or seq --------
{
  const DT_NAME = /\b(deliver\w*|seq\w*|tick\w*|delay\w*|decod\w*|ooo\w*|late\w*|onTime\w*)/i;
  const drawDeny = src => src.split("\n").map(stripCode)
    .filter(l => CMP.test(l) && DT_NAME.test(l));
  const planted = [
    "if (st.delay[u] > lim) x();",
    "const late = deliveredAt[u] > 0.4;",
    "if (seqA < seqB) y();",
    "const c = tick >= 5 ? a : b;",
    "const o = oooUnits[u] === 1;",
  ];
  const clean = [
    "ctx.fillRect(X(st.h[u]) - 1, CLASS_ON_STRIP[c] ? stripY : Y(st.delay[u]) - 1, 2, 2);",
    "for (let u = 0; u < st.n; u++) {",
    "// if (st.delay[u] > T) in a comment",
  ];
  check("A1 drawing deny self-test: planted forms flagged",
    planted.every(l => drawDeny(l).length === 1), planted.filter(l => drawDeny(l).length !== 1).join(" | "));
  check("A1 drawing deny self-test: clean lines pass",
    clean.every(l => drawDeny(l).length === 0), clean.filter(l => drawDeny(l).length).join(" | "));
  const ui = html.slice(html.indexOf("// UI"), html.lastIndexOf("</script>"));
  const a = ui.indexOf("function drawUnitStrip("), b = ui.indexOf("// --- channel strip");
  const body = ui.slice(a, b);
  check("A1 drawing deny: the class drawings were found", a > 0 && b > a && /function drawDelayChart\(/.test(body));
  const bad = drawDeny(body);
  check("A1 drawing deny: no delivery-tick, delay or seq comparison in the class drawings",
    bad.length === 0, bad.join(" | "));
}

if (failures > 0) {
  console.error(`\n${failures} UI check(s) FAILED`);
  process.exit(1);
}
console.log("\nAll visualizer UI checks passed.");
