// M04: the shipped model give-up law, budget = min(1-ρ, R(t)) against the
// cumulative given_up count. Does ρ act in the SIM at Auto and Realtime?
// Which side of the min binds when a symbol is given up? POST HOC probe of
// the committed model; nothing scored.
import { api } from "./load.mjs";
const CELLS = [[.05, .5, 50], [.10, .3, 80], [.20, .1, 100], [.30, .1, 100], [.30, .05, 150], [.20, .5, 50]];
const RHOS = [1, 0.999, 0.99, 0.98, 0.95, 0.90];
console.log("cell eps/q/rtt | delta | rho | given_up | (1-rho)*src_end | ticks | first..last give-up tick | at give-ups: binds 1-rho / binds R | R at give-up min..max | R median ticks 150-400 | R*src median | maxcap");
for (const [eps, q, rtt] of CELLS) {
  for (const [name, d] of [["bulk", 0.005], ["auto", 0.5], ["rt", 50]]) {
    for (const rho of RHOS) {
      const s = new api.Simulation(eps, q, rtt, 64, "continuum", undefined, d, rho);
      let k = 0, prev = 0, first = -1, last = -1, bRho = 0, bR = 0, rmin = Infinity, rmax = 0, maxcap = 0;
      const Rmid = [], capmid = [];
      while (!s.is_finished() && k < 40000) {
        // the budget the step is about to read is evaluated inside step; sample R after the step
        s.step(); k++;
        const R = s.get_giveup_residual(), g = s.get_given_up(), src = s.get_total_src();
        maxcap = Math.max(maxcap, s.get_giveup_budget() * src);
        if (k >= 150 && k < 400) { Rmid.push(R); capmid.push(R * src); }
        if (g > prev) {
          if (first < 0) first = k; last = k;
          if ((1 - rho) < R) bRho += g - prev; else bR += g - prev;
          rmin = Math.min(rmin, R); rmax = Math.max(rmax, R);
          prev = g;
        }
      }
      const med = a => a.length ? [...a].sort((x, y) => x - y)[a.length >> 1] : NaN;
      console.log([`${eps}/${q}/${rtt}`, name, rho, s.get_given_up(), ((1 - rho) * s.get_total_src()).toFixed(1), k,
        `${first}..${last}`, `${bRho} / ${bR}`, prev ? `${rmin.toExponential(2)}..${rmax.toExponential(2)}` : "-",
        med(Rmid).toExponential(2), med(capmid).toFixed(3), maxcap.toFixed(2)].join(" | "));
    }
  }
}
