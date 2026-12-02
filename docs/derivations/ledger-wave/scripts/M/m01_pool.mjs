// M01: the model's store demand against Little's law, and what the paper's
// §6.1 expression would ask on the model's own (honest) inputs. POST HOC:
// a check of formulas against the committed model; nothing is scored.
import { api, mp } from "./load.mjs";
const CELLS = {
  "default 1x(.05,.5,50,c4)": [{ eps: .05, q: .5, rtt: 50, cap: 4 }],
  "c7": [{ eps: .025, q: .5, rtt: 13, cap: 4 }, { eps: .025, q: .5, rtt: 13, cap: 4 }],
  "c8": [{ eps: .026, q: .5, rtt: 10, cap: 5 }, { eps: .048, q: .5, rtt: 40, cap: 1 }],
  "1x rtt100 c4": [{ eps: .05, q: .5, rtt: 100, cap: 4 }],
  "1x rtt120 c4": [{ eps: .05, q: .5, rtt: 120, cap: 4 }],
  "1x rtt128 c4": [{ eps: .05, q: .5, rtt: 128, cap: 4 }],
  "1x rtt140 c4": [{ eps: .05, q: .5, rtt: 140, cap: 4 }],
  "1x rtt200 c8": [{ eps: .05, q: .5, rtt: 200, cap: 8 }],
  "1x rtt500 c8": [{ eps: .05, q: .5, rtt: 500, cap: 8 }],
  "harsh 1x(.20,.1,100,c4)": [{ eps: .20, q: .1, rtt: 100, cap: 4 }],
  "2x rtt100 c4": [{ eps: .05, q: .5, rtt: 100, cap: 4 }, { eps: .05, q: .5, rtt: 100, cap: 4 }],
};
const qOf = d => (api.span_horizon_b(d) + 1) / 30;
console.log("cell | delta | N | bdp_wire=sum c*RTT | occ mean (mid) | occ p95 | occ peak | pool | stall frac | mean/bdp | fec share | ask61=(1+q)*bdp | ask61/mean | ticks>ask61 frac");
for (const [name, cell] of Object.entries(CELLS)) {
  for (const d of [0.005, 0.5, 50]) {
    const s = mp(cell, 64, "continuum", d, undefined);
    const occ = []; let stallTicks = 0, ticks = 0;
    while (!s.is_finished() && ticks < 40000) { s.step(); ticks++; const o = s.get_store_occupancy(); occ.push(o); if (o >= s.get_pool_cap()) stallTicks++; }
    const bdp = cell.reduce((a, p) => a + p.cap * p.rtt, 0);
    const maxRtt = Math.max(...cell.map(p => p.rtt));
    // mid-run: after 2 max-RTT warm-up, before the last 2 max-RTT (source drained)
    const mid = occ.slice(Math.min(2 * maxRtt, occ.length >> 2), Math.max(occ.length - 3 * maxRtt, (occ.length * 3) >> 2));
    const sorted = [...mid].sort((a, b) => a - b);
    const mean = mid.reduce((a, b) => a + b, 0) / mid.length;
    const p95 = sorted[Math.floor(0.95 * (sorted.length - 1))];
    const peak = Math.max(...occ);
    const ask = (1 + qOf(d)) * bdp;
    const over = mid.filter(o => o > ask).length / mid.length;
    const fecShare = s.get_total_fec() / (s.get_total_src() + s.get_total_fec() + s.get_total_arq());
    console.log([name, d, cell.length, bdp, mean.toFixed(1), p95, peak, s.get_pool_cap(), (stallTicks / ticks).toFixed(3),
      (mean / bdp).toFixed(3), fecShare.toFixed(3), ask.toFixed(1), (ask / mean).toFixed(3), over.toFixed(3)].join(" | "));
  }
}
