// M04 follow-up: (1) the run-level residual integral  I = sum_t R(t)·Δsrc(t)
// against the realized give-up count and the ratchet max_t min(1-ρ,R(t))·src(t);
// (2) what moves R(t) at the give-up ticks; (3) ±2 % nudges of 1-ρ and of δ.
import { api } from "./load.mjs";
const run = (eps, q, rtt, d, rho, trace) => {
  const s = new api.Simulation(eps, q, rtt, 64, "continuum", undefined, d, rho);
  let k = 0, I = 0, prevSrc = 0, prevG = 0, maxcap = 0, ticksOpen = 0; const ev = [];
  while (!s.is_finished() && k < 40000) {
    s.step(); k++;
    const R = s.get_giveup_residual(), src = s.get_total_src(), g = s.get_given_up();
    I += R * (src - prevSrc); prevSrc = src;
    maxcap = Math.max(maxcap, s.get_giveup_budget() * src);
    if (R * src >= 1) ticksOpen++;
    if (g > prevG) { ev.push({ k, g, R, eh: s.get_estimated_loss(), r: s.get_r_star(), src }); prevG = g; }
  }
  return { g: s.get_given_up(), I, maxcap, k, ticksOpen, ev, src: s.get_total_src(), dec: s.get_cum_decoded() };
};
console.log("== 1. run integral I = Σ R(t)Δsrc(t) vs given_up vs ratchet maxcap (ρ = 0.90 and 0.95)");
for (const [eps, q, rtt] of [[.05, .5, 50], [.10, .3, 80], [.20, .1, 100], [.30, .1, 100], [.30, .05, 150]])
  for (const [n, d] of [["bulk", .005], ["auto", .5], ["rt", 50]])
    for (const rho of [0.95, 0.90]) {
      const o = run(eps, q, rtt, d, rho);
      console.log(`${eps}/${q}/${rtt} ${n} rho ${rho}: given_up ${o.g} | I ${o.I.toFixed(2)} | maxcap ${o.maxcap.toFixed(2)} | ticks with R·src>=1: ${o.ticksOpen}/${o.k} | src ${o.src}`);
    }
console.log("\n== 2. the give-up events on two cells (tick, count, R(t), eps_hat, r_live, src)");
for (const [eps, q, rtt, d, rho] of [[.20, .1, 100, 50, .95], [.30, .05, 150, 50, .95]]) {
  const o = run(eps, q, rtt, d, rho);
  console.log(`${eps}/${q}/${rtt} rt rho ${rho}: ${o.ev.length} events, src at end ${o.src}, ticks ${o.k}`);
  for (const e of o.ev.filter((_, i, a) => i < 6 || i >= a.length - 3)) console.log(`   t=${e.k} g=${e.g} R=${e.R.toExponential(2)} eps_hat=${e.eh.toFixed(3)} r=${e.r.toFixed(3)} src=${e.src}`);
}
console.log("\n== 3. ±2 % nudges: of (1-ρ) at ρ ∈ {0.95, 0.99}, and of δ at each preset (ρ 0.95)");
for (const [eps, q, rtt] of [[.20, .1, 100], [.30, .05, 150]]) {
  for (const [n, d] of [["bulk", .005], ["auto", .5], ["rt", 50]]) {
    const row = [];
    for (const rho of [0.95, 0.99]) row.push(`ρ ${rho}: ` + [0.98, 1, 1.02].map(f => run(eps, q, rtt, d, 1 - (1 - rho) * f).g).join("/"));
    row.push("δ·{.98,1,1.02} at ρ .95: " + [0.98, 1, 1.02].map(f => run(eps, q, rtt, Math.min(Math.max(d * f, 0.005), 50), 0.95).g).join("/"));
    console.log(`${eps}/${q}/${rtt} ${n} | ` + row.join(" | "));
  }
}
