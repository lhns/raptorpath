// M03: is the classic-hint machine gone on main's committed build?
// (a) every named hint == continuum@δ(hint) on every accessor, six golden cells
// (b) every hint honours ρ (W4)   (c) get_completion_exposure does not step at Auto (W17)
// (d) get_delta_eff across Auto (the remaining β guard, W8/W16)  (e) rate continuity at Auto ±2 %
import { api } from "./load.mjs";
const fp = (hint, eps, q, rtt, d, rho) => {
  const s = new api.Simulation(eps, q, rtt, 64, hint, undefined, d, rho);
  let k = 0, chiMax = 0, deMax = 0; const rs = [];
  while (!s.is_finished() && k < 20000) { s.step(); k++; chiMax = Math.max(chiMax, s.get_completion_exposure()); if (k >= 150 && k < 400) { rs.push(s.get_r_star()); deMax = Math.max(deMax, s.get_delta_eff()); } }
  rs.sort((a, b) => a - b);
  return { k, dec: s.get_cum_decoded(), fec: s.get_total_fec(), arq: s.get_total_arq(), lost: s.get_total_lost(), src: s.get_total_src(),
    gu: s.get_given_up(), rho: s.get_rho(), rAuto: s.get_r_star_auto(), dW: s.get_derived_w(), dEff: s.get_delta_eff(), chiMax, rMed: rs[rs.length >> 1], deMax };
};
let bad = 0;
for (const [h, d] of [["bulk", .005], ["auto", .5], ["realtime", 50]])
  for (const [eps, q, rtt] of [[.05, .5, 50], [.10, .3, 80]]) {
    const a = fp(h, eps, q, rtt, undefined, undefined), b = fp("continuum", eps, q, rtt, d, undefined);
    const same = JSON.stringify(a) === JSON.stringify(b); if (!same) bad++;
    console.log(`(a) ${h} ${eps}/${q}/${rtt}: ${same ? "IDENTICAL on all 14 readouts" : "DIFF " + JSON.stringify(a) + " vs " + JSON.stringify(b)}  [ticks ${a.k} fec ${a.fec} arq ${a.arq} lost ${a.lost} rAuto ${a.rAuto.toFixed(4)} dW ${a.dW.toFixed(1)}]`);
  }
for (const [h, d] of [["bulk", .005], ["auto", .5], ["realtime", 50]]) {
  const a = fp(h, .30, .05, 150, undefined, .95), b = fp("continuum", .30, .05, 150, d, .95);
  console.log(`(b) ${h} @ .30/.05/150 rho .95: get_rho ${a.rho}, given_up ${a.gu} (continuum@${d}: ${b.gu}), ticks ${a.k}/${b.k}`);
}
for (const f of [0.98, 1 - 1e-9, 1, 1.02]) { const o = fp("continuum", .05, .5, 50, .5 * f, undefined); console.log(`(c,d,e) δ=0.5·${f}: max χ ${o.chiMax.toFixed(5)}, δ_eff(end) ${o.dEff.toExponential(6)}, max δ_eff mid ${o.deMax.toExponential(4)}, median r mid ${o.rMed.toFixed(5)}, ticks ${o.k}, fec ${o.fec}`); }
console.log("mismatches:", bad);
