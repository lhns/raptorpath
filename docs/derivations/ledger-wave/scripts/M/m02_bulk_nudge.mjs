// M02: would the Bulk-side nudge gates (|ΔFEC@300| <= 10 between δ 0.005 and
// 0.00525; lib.rs test_continuum_one_law_across_the_dial, test_visualizer.mjs:352)
// still pass under t_41? First-order prediction: accumulate (1-β)·r_anchor(t)
// per source symbol over the first 300 ticks of today's δ = 0.00525 run, with
// the anchor evaluated by the exported production controller_rate on the
// sim's live estimator readouts. The same proxy under today's map is checked
// against today's measured ΔFEC (the proxy's own validation). POST HOC.
import { api } from "./load.mjs";
const t41 = d => Math.min(Math.max(1e-5 * api.zeta_of_delta(d), 1e-9), 0.1);
const fecAt = (eps, q, rtt, d, n = 300) => { const s = new api.Simulation(eps, q, rtt, 64, "continuum", undefined, d, undefined); for (let i = 0; i < n; i++) s.step(); return s.get_total_fec(); };
for (const [eps, q, rtt] of [[.05, .5, 50], [.10, .3, 80]]) {
  for (const d of [0.00525, 0.0051, 0.005 * 1.02]) {
    const b = api.bulkness_of_delta(d);
    const s = new api.Simulation(eps, q, rtt, 64, "continuum", undefined, d, undefined);
    let prevSrc = 0, accM = 0, acc4 = 0, rM = [], r4 = [];
    for (let i = 0; i < 300; i++) {
      s.step();
      const pu = s.get_p_upper(), s2 = s.get_sigma2_est(), src = s.get_total_src();
      const args = t => [pu, s2, (s2 + 1) / 2, 64, rtt * 4, rtt / 1000, 0.001 / 4, 0.004, t, false, 0, true, 0.5];
      const aM = api.controller_rate(...args(api.sim_tail_target_of_delta(d))), a4 = api.controller_rate(...args(t41(d)));
      accM += (1 - b) * aM * (src - prevSrc); acc4 += (1 - b) * a4 * (src - prevSrc); prevSrc = src;
      if (i >= 150) { rM.push(aM); r4.push(a4); }
    }
    const med = a => [...a].sort((x, y) => x - y)[a.length >> 1];
    const meas = fecAt(eps, q, rtt, d) - fecAt(eps, q, rtt, 0.005);
    console.log(`${eps}/${q}/${rtt} δ ${d.toFixed(5)}: 1-β ${(1 - b).toFixed(5)} | src@300 ${prevSrc} | measured ΔFEC@300 today ${meas} | proxy today ${accM.toFixed(2)} (anchor median ${med(rM).toFixed(4)}) | proxy under §4.1 ${acc4.toFixed(2)} (anchor median ${med(r4).toFixed(4)}) | bound 10`);
  }
}
