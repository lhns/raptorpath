// M04: r at the 0.5 overhead clamp on ALL give-up events (not a sample), Auto and Realtime, ρ 0.95.
import { api } from "./load.mjs";
for (const [eps, q, rtt] of [[.20, .1, 100], [.30, .1, 100], [.30, .05, 150]]) for (const [n, d] of [["auto", .5], ["rt", 50]]) {
  const s = new api.Simulation(eps, q, rtt, 64, "continuum", undefined, d, 0.95); let k = 0, prev = 0, ev = 0, atClamp = 0, ticksClamp = 0;
  while (!s.is_finished() && k < 40000) { s.step(); k++; const r = s.get_r_star(); if (r >= 0.5 - 1e-12) ticksClamp++; const g = s.get_given_up(); if (g > prev) { ev++; if (r >= 0.5 - 1e-12) atClamp++; prev = g; } }
  console.log(`${eps}/${q}/${rtt} ${n}: give-up ticks ${ev}, with r at 0.5: ${atClamp}; all ticks with r at 0.5: ${ticksClamp}/${k}`);
}
