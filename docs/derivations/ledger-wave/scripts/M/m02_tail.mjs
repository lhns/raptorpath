// M02: the model's tail map t_model(δ) against the paper's §4.1 law
// t_41(δ) = clamp(1e-5·ζ(δ), 1e-9, 0.1), and what the difference does to the
// laws that READ it. POST HOC law evaluation on the committed wasm exports.
import { api, mp } from "./load.mjs";
const t41 = d => Math.min(Math.max(1e-5 * api.zeta_of_delta(d), 1e-9), 0.1);
const tm = d => api.sim_tail_target_of_delta(d);
console.log("== 1. the map at the anchors and between (t_model, t_41, ratio)");
for (const d of [50, 5, 0.5, 0.158, 0.05, 0.0158, 0.0051, 0.005])
  console.log(d, tm(d).toExponential(4), t41(d).toExponential(4), (tm(d) / t41(d)).toFixed(3), "beta", api.bulkness_of_delta(d).toFixed(4));
// slope check: d log t / d log δ
const sl = (f, d) => (Math.log10(f(d * 1.01)) - Math.log10(f(d / 1.01))) / (2 * Math.log10(1.01));
console.log("slopes model: at 5", sl(tm, 5).toFixed(4), "at 0.05", sl(tm, 0.05).toFixed(4), "| §4.1: at 5", sl(t41, 5).toFixed(4), "at 0.05", sl(t41, 0.05).toFixed(4));
// kink at Auto: ±2 % nudges
for (const f of [["model", tm], ["§4.1", t41]]) {
  const [lo, mid, hi] = [f[1](0.5 * 0.98), f[1](0.5), f[1](0.5 * 1.02)];
  console.log(f[0], "Auto ±2%: log10 steps", Math.log10(lo / mid).toFixed(5), Math.log10(mid / hi).toFixed(5));
}
console.log("\n== 2. executed reader A: anchor term of the rate mix, (1-β)·r*(ε,σ²,W,t). cells ε/q, W=64");
const cells = [[.05, .5], [.10, .3], [.025, .5], [.20, .1]];
for (const [eps, q] of cells) {
  const p = eps * q / (1 - eps), s2 = api.burst_variance_factor(p, q);
  let worst = { d: 0, diff: 0 }, grid = 0;
  const rows = [];
  for (let d = 0.005; d <= 50.0001; d *= 1.02) {
    const b = api.bulkness_of_delta(d);
    const rm = (1 - b) * api.compute_r_star_continuous(eps, s2, 64, tm(d));
    const r4 = (1 - b) * api.compute_r_star_continuous(eps, s2, 64, t41(d));
    grid++;
    if (Math.abs(r4 - rm) > Math.abs(worst.diff)) worst = { d, diff: r4 - rm, rm, r4, b };
  }
  // point where the model's anchor r* hits 0 (t >= eps)
  let dzero = null;
  for (let d = 0.5; d >= 0.005; d /= 1.005) if (api.compute_r_star_continuous(eps, s2, 64, tm(d)) <= 0) { dzero = d; break; }
  console.log(`eps ${eps} q ${q} s2 ${s2.toFixed(2)}: max |Δ(1-β)r*| = ${worst.diff.toFixed(4)} at δ=${worst.d.toFixed(4)} (β ${worst.b.toFixed(3)}; model ${worst.rm.toFixed(4)}, §4.1 ${worst.r4.toFixed(4)}); model anchor r*=0 for δ <= ${dzero && dzero.toFixed(4)}; ends: Δ(0.005)=${((1 - api.bulkness_of_delta(0.005)) * (api.compute_r_star_continuous(eps, s2, 64, t41(0.005)) - api.compute_r_star_continuous(eps, s2, 64, tm(0.005)))).toExponential(2)}, Δ(0.5)=${(api.compute_r_star_continuous(eps, s2, 64, t41(0.5)) - api.compute_r_star_continuous(eps, s2, 64, tm(0.5))).toExponential(2)}`);
}
console.log("\n== 3. executed reader B (page default, W slider at Auto): W* = derive_window(t(δ), aggEps, aggσ², aggSrtt, totalCap/0.001, 0)");
const PRE = {
  "default (.05,.5,50,c4)": [{ eps: .05, q: .5, rtt: 50, cap: 4 }],
  "c7": [{ eps: .025, q: .5, rtt: 13, cap: 4 }, { eps: .025, q: .5, rtt: 13, cap: 4 }],
  "c8": [{ eps: .026, q: .5, rtt: 10, cap: 5 }, { eps: .048, q: .5, rtt: 40, cap: 1 }],
  "(.10,.3,80,c4)": [{ eps: .10, q: .3, rtt: 80, cap: 4 }],
};
for (const [name, cell] of Object.entries(PRE)) {
  const tot = cell.reduce((a, p) => a + p.cap, 0);
  const agg = f => cell.reduce((a, p) => a + p.cap * f(p), 0) / tot;
  const aggEps = agg(p => p.eps), aggS2 = agg(p => api.burst_variance_factor(p.eps * p.q / (1 - p.eps), p.q)), aggSrtt = agg(p => p.rtt / 1000);
  const W = t => Math.max(1, Math.round(api.derive_window(t, aggEps, aggS2, aggSrtt, tot / 0.001, 0)));
  const out = [];
  for (const d of [0.005, 0.0158, 0.05, 0.158, 0.5, 50]) out.push(`δ ${d}: W*model ${W(tm(d))} / W*§4.1 ${W(t41(d))}`);
  console.log(name, "|", out.join(" ; "));
  // run the sim at the Bulk preset with each W (the β=1 point: anchor weight 0, so W is the only path)
  for (const d of [0.005]) {
    for (const [lab, w] of [["model W", W(tm(d))], ["§4.1 W", W(t41(d))]]) {
      const s = mp(cell, w, "continuum", d, undefined); let k = 0;
      while (!s.is_finished() && k < 40000) { s.step(); k++; }
      console.log(`   Bulk run, ${lab}=${w}: ticks ${k}, fec ${s.get_total_fec()}, arq ${s.get_total_arq()}, overhead ${s.get_overhead().toFixed(2)}%, lat p99 ${s.get_lat_percentile(0.99).toFixed(1)} ms`);
    }
  }
}
console.log("\n== 4. clamp gauge: share of the slider's 2 % grid where clamp(.,1e-9,0.1) binds");
let n = 0, bm = 0, b4 = 0;
for (let d = 0.005; d <= 50.0001; d *= 1.02) { n++; if (tm(d) >= 0.1 || tm(d) <= 1e-9) bm++; if (1e-5 * api.zeta_of_delta(d) >= 0.1 || 1e-5 * api.zeta_of_delta(d) <= 1e-9) b4++; }
console.log(`grid ${n}: model binds ${bm}, §4.1 binds ${b4}; §4.1's 0.1 clamp is reached at δ <= ${(0.5 * 1e-5 / 0.1).toExponential(1)}, the 1e-9 clamp at δ >= ${(0.5 * 1e-5 / 1e-9).toExponential(1)}`);
