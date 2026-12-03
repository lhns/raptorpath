// Loads the engine block of the COMMITTED interactive-visualizer.html the way
// raptorpath-visualizer/test_visualizer.mjs does. Read-only on the repo.
import { readFileSync } from "node:fs";
const html = readFileSync("raptorpath-visualizer/interactive-visualizer.html", "utf8");
const start = html.indexOf("// WASM MODULE");
const end = html.indexOf("// UI");
const engine = html.slice(start, end);
export const api = new Function(engine + `
  return { Simulation, compute_r_star_continuous, controller_rate, burst_variance_factor,
    zeta_of_delta, span_horizon_b, span_deadline_d, span_width_a_star, shed_budget_residual,
    sim_tail_target_of_delta, bulkness_of_delta, derive_window, giveup_budget, p_fec_normal,
    z_for_tail_target };`)();
export const mp = (cell, w, hint, delta, rho) => api.Simulation.multipath(
  Float64Array.from(cell.map(p => p.eps)), Float64Array.from(cell.map(p => p.q)),
  Uint32Array.from(cell.map(p => p.rtt)), Uint32Array.from(cell.map(p => p.cap)),
  w, hint, undefined, delta, rho);
