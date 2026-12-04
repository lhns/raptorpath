import { api, mp } from "./load.mjs";
const bits = x => { const b = new DataView(new ArrayBuffer(8)); b.setFloat64(0, x); return b.getBigUint64(0).toString(16); };
console.log("== M02: bits of t at the presets, model map vs 1e-5·ζ(δ)");
for (const d of [50, 0.5, 0.005]) console.log(d, api.sim_tail_target_of_delta(d), bits(api.sim_tail_target_of_delta(d)), "|", 1e-5 * api.zeta_of_delta(d), bits(1e-5 * api.zeta_of_delta(d)));
console.log("== M02: execution witness at interior δ: the sim's median live r mid-stream (ticks 150-400), default cell W=64");
for (const d of [0.5, 0.158, 0.05, 0.0303, 0.0158, 0.008, 0.005]) {
  const s = new api.Simulation(.05, .5, 50, 64, "continuum", undefined, d, undefined); const rs = []; let k = 0;
  while (!s.is_finished() && k < 20000) { s.step(); k++; if (k >= 150 && k < 400) rs.push(s.get_r_star()); }
  rs.sort((a, b) => a - b);
  const b = api.bulkness_of_delta(d), s2 = api.burst_variance_factor(.05 * .5 / .95, .5);
  const law = t => (1 - b) * api.compute_r_star_continuous(.05, s2, 64, t);
  console.log(`δ ${d}: β ${b.toFixed(3)} sim median r ${rs[rs.length >> 1].toFixed(4)} | closed form at true ε: model map ${law(api.sim_tail_target_of_delta(d)).toFixed(4)}, §4.1 ${law(1e-5 * api.zeta_of_delta(d)).toFixed(4)} | ticks ${k} fec ${s.get_total_fec()} arq ${s.get_total_arq()}`);
}
console.log("== M01: golden cells, peak occupancy vs the §6.1 ask on honest model inputs (cap 4, N = 1)");
const qOf = d => (api.span_horizon_b(d) + 1) / 30;
for (const [eps, q, rtt] of [[.05, .5, 50], [.10, .3, 80]]) for (const d of [0.005, 0.5, 50]) {
  const s = mp([{ eps, q, rtt, cap: 4 }], 64, "continuum", d, undefined); let k = 0, peak = 0;
  while (!s.is_finished() && k < 20000) { s.step(); k++; peak = Math.max(peak, s.get_store_occupancy()); }
  const ask = Math.ceil((1 + qOf(d)) * 4 * rtt);
  console.log(`${eps}/${q}/${rtt} δ ${d}: peak ${peak}, ask ${ask} (q ${qOf(d).toFixed(4)}), clamp(ask,10,2048) binds: ${peak >= ask}`);
}
