// M01, second reader: does the 512·N constant act on the three-knob page's
// runs (finite T, a stream source, an outage)? L7 says a finite-T store is
// bounded by its age, rate·(T − ô), with no clamp. POST HOC probe.
import { api } from "./load.mjs";
const f64 = a => Float64Array.from(a), u32 = a => Uint32Array.from(a), INF = Infinity;
const C = 4 * (1 - 0.05) * 1000; // symbols/s goodput of the default cell
console.log("T_s | load | outage_s | pool | peak occ | pool_stalls | stall ticks/ticks | L7 bound rate*(T-o) | ticks");
for (const [T, load, olen] of [[INF, INF, 0], [INF, 0.5, 0.3], [0.4, 0.5, 0], [0.4, 0.5, 0.3], [0.4, 1.2, 0], [2, 0.5, 0.3], [2, 0.5, 1.0], [2, 1.2, 0], [INF, 0.5, 1.0]]) {
  const rate = load * C;
  const s = api.Simulation.multipath_knobs(f64([.05]), f64([.5]), u32([50]), u32([4]), 64, "continuum", undefined, 0.5, undefined,
    T, 0, rate, 4000, f64([olen > 0 ? 0.5 : INF]), f64([olen]));
  let k = 0, peak = 0, st = 0;
  while (!s.is_finished() && k < 60000) { s.step(); k++; const o = s.get_store_occupancy(); peak = Math.max(peak, o); if (o >= s.get_pool_cap()) st++; }
  const l7 = Number.isFinite(T) ? (Number.isFinite(rate) ? rate : 4000) * (T - 0.025) : INF;
  console.log([T, load, olen, s.get_pool_cap(), peak, s.get_pool_stalls(), `${st}/${k}`, l7.toFixed(0), k].join(" | "));
}
