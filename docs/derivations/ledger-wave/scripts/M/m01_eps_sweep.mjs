// M01: does the model's Bulk store demand track c·RTT, c·RTT·(1−ε) or
// c·RTT·(1−ε+ε²)? Long runs (20 000 source symbols through the inert-knob
// constructor: T = ∞, H = ∞, λ = ∞) so run edges do not matter. POST HOC.
import { api } from "./load.mjs";
const f64 = a => Float64Array.from(a), u32 = a => Uint32Array.from(a), INF = Infinity;
const run = (cell, d, n = 20000) => {
  const N = cell.length;
  const s = api.Simulation.multipath_knobs(f64(cell.map(p => p.eps)), f64(cell.map(p => p.q)), u32(cell.map(p => p.rtt)), u32(cell.map(p => p.cap)),
    64, "continuum", undefined, d, undefined, INF, INF, INF, n, f64(Array(N).fill(INF)), f64(Array(N).fill(0)));
  const occ = []; let k = 0, st = 0;
  while (!s.is_finished() && k < 200000) { s.step(); k++; const o = s.get_store_occupancy(); occ.push(o); if (o >= s.get_pool_cap()) st++; }
  const maxRtt = Math.max(...cell.map(p => p.rtt));
  const mid = occ.slice(4 * maxRtt, occ.length - 6 * maxRtt);
  const tot = s.get_total_src() + s.get_total_fec() + s.get_total_arq();
  return { mean: mid.reduce((a, b) => a + b, 0) / mid.length, peak: Math.max(...occ), k, st, fRep: s.get_total_fec() / tot, fArq: s.get_total_arq() / tot, lostShare: s.get_total_lost() / tot };
};
console.log("cell | δ | mean/BDP | 1 | 1-ε | 1-ε+ε² | (1-f_rep)(1-ε_w+ε_w²) | realized loss share | f_rep | f_arq | peak/BDP | stall ticks");
const row = (name, cell, d) => {
  const bdp = cell.reduce((a, p) => a + p.cap * p.rtt, 0), ctot = cell.reduce((a, p) => a + p.cap, 0);
  const e = cell.reduce((a, p) => a + p.cap * p.eps, 0) / ctot;
  const o = run(cell, d);
  const L = o.lostShare; // realized loss share of all slots
  console.log([name, d, (o.mean / bdp).toFixed(4), 1, (1 - e).toFixed(4), (1 - e + e * e).toFixed(4), ((1 - o.fRep) * (1 - L + L * L)).toFixed(4), L.toFixed(4), o.fRep.toFixed(4), o.fArq.toFixed(4), (o.peak / bdp).toFixed(3), o.st].join(" | "));
};
for (const eps of [.01, .05, .10, .20]) row(`N=1 eps ${eps} q.5 rtt50 c4`, [{ eps, q: .5, rtt: 50, cap: 4 }], 0.005);
for (const eps of [.05, .20]) row(`N=1 eps ${eps} q.1 rtt100 c4`, [{ eps, q: .1, rtt: 100, cap: 4 }], 0.005);
for (const eps of [.01, .05, .10, .20]) row(`N=2 sym eps ${eps} q.5 rtt50 c4`, [{ eps, q: .5, rtt: 50, cap: 4 }, { eps, q: .5, rtt: 50, cap: 4 }], 0.005);
row("c7", [{ eps: .025, q: .5, rtt: 13, cap: 4 }, { eps: .025, q: .5, rtt: 13, cap: 4 }], 0.005);
row("c8", [{ eps: .026, q: .5, rtt: 10, cap: 5 }, { eps: .048, q: .5, rtt: 40, cap: 1 }], 0.005);
for (const d of [0.5, 50]) { row("N=1 eps .05 q.5 rtt50 c4", [{ eps: .05, q: .5, rtt: 50, cap: 4 }], d); row("c8", [{ eps: .026, q: .5, rtt: 10, cap: 5 }, { eps: .048, q: .5, rtt: 40, cap: 1 }], d); row("N=1 eps .20 q.1 rtt100 c4", [{ eps: .20, q: .1, rtt: 100, cap: 4 }], d); }
