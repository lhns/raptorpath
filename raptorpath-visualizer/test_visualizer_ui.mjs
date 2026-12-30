// Headless test of the BUILT visualizer's UI LAYER (stub DOM).
//
// test_visualizer.mjs gates the ENGINE block (wasm + SimWrapper); this file
// gates the WIRING above it — the dial → hint → sim routing, readout
// rendering, the span-machine law panel, the delivery-price routing, and UI
// responsiveness. Engine tests and UI tests can each stay green while the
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
    "\n;return { resetSim, updateLabels, updateReadouts, drawRstarChart, spanLaw, spanStep, drawSpanViz, updateSpanQuants, WALLS, sim: () => sim, animate, setRunning: v => { running = v; } };"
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

// ---- checks ------------------------------------------------------------
check("init: sim constructed", api.sim() !== null);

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
// position constructing a different hint is a mode switch. The ρ dial is
// gone (viz-lambda-scope step 7); at every position the sim runs the
// hint's named point λ = ∞ (it is passed no delivery price), read back
// from the sim, and the give-up verdict executes there.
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
  check("every dial position runs the named point λ = ∞ (no ρ dial, no custom_rho)",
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

if (failures > 0) {
  console.error(`\n${failures} UI check(s) FAILED`);
  process.exit(1);
}
console.log("\nAll visualizer UI checks passed.");
