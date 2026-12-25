"use strict";

// Strains inside this module are dimensionless. User-facing rows use mm/m.
const MembCheck = (() => {
  const { abs, max, min, hypot } = Math;
  const controls = ["ex", "ey", "gxy"];
  const zero = [0, 0, 0];
  const norm = v => max(...v.map(abs));
  const add = (x, y, scale = 1) => x.map((value, i) => value + scale * y[i]);
  class ConvergenceError extends Error {}

  function vector(v) {
    if (!Array.isArray(v) || v.length !== 3 || !v.every(Number.isFinite)) {
      throw Error("Expected three finite components in x, y, xy order.");
    }
    return v;
  }

  function solve(matrix, rhs) {
    const rows = matrix.map((row, i) => [...row, rhs[i]]);
    const scale = norm(matrix.flat());
    for (let j = 0; j < 3; j++) {
      let pivot = j;
      for (let i = j + 1; i < 3; i++) {
        if (abs(rows[i][j]) > abs(rows[pivot][j])) pivot = i;
      }
      [rows[pivot], rows[j]] = [rows[j], rows[pivot]];
      if (abs(rows[j][j]) <= 1e-12 * scale) throw new ConvergenceError("Singular stiffness matrix.");
      for (let i = j + 1; i < 3; i++) {
        const factor = rows[i][j] / rows[j][j];
        for (let k = j + 1; k < 4; k++) rows[i][k] -= factor * rows[j][k];
      }
    }
    const result = [0, 0, 0];
    for (let i = 2; i >= 0; i--) {
      let sum = 0;
      for (let j = i + 1; j < 3; j++) sum += rows[i][j] * result[j];
      result[i] = (rows[i][3] - sum) / rows[i][i];
    }
    return vector(result);
  }

  function tangent(evaluate, x, control, direction) {
    const columns = x.map((value, i) => {
      if (i === control) return direction.map(v => -v);
      const h = max(1e-9, abs(value) * 1e-6);
      const step = [0, 0, 0];
      step[i] = h;
      const plus = evaluate(add(x, step)).state.stress;
      const minus = evaluate(add(x, step, -1)).state.stress;
      return plus.map((v, k) => (v - minus[k]) / (2 * h));
    });
    return x.map((_, i) => columns.map(column => column[i]));
  }

  function newton(evaluate, current, control, direction) {
    let step;
    try {
      step = solve(tangent(evaluate, current.x, control, direction), current.residual);
    } catch (error) {
      if (error instanceof ConvergenceError) return null;
      throw error;
    }
    for (let weight = 1; weight >= 1 / 256; weight /= 2) {
      const trial = evaluate(add(current.x, step, weight));
      if (trial.error < (1 - 1e-4 * weight) * current.error) return trial;
    }
    return null;
  }

  function mix(proposal, delta, previous, modulus, control) {
    let dot = 0, square = 0;
    for (let i = 0; i < 3; i++) {
      const scale = i === control ? 1 / modulus : 1;
      const change = delta[i] - previous.delta[i];
      square += (change * scale) ** 2;
      dot += change * delta[i] * scale * scale;
    }
    if (square <= 1e-30) return proposal;
    const alpha = max(-5, min(5, dot / square));
    return add(proposal, add(previous.proposal, proposal, -1), alpha);
  }

  function equilibrate(panel, base, options, prescribed = zero, history = [0, 0],
                       direction = zero, control = null, load = 0) {
    // Replace the prescribed strain coordinate by the unknown load factor.
    function evaluate(x) {
      const strain = vector(x).slice();
      if (control !== null) strain[control] = prescribed[control];
      const state = panel.evaluate(strain, history);
      const target = add(base, direction, control === null ? 0 : x[control]);
      const residual = vector(add(target, state.stress, -1));
      return { x, state, target, residual, error: hypot(...residual) };
    }

    let current = evaluate(prescribed.map((e, i) => i === control ? load : e));
    let active = options.method === "newton", best = Infinity, lastGain = 0, previous;
    for (let i = 0; i <= options.iterations; i++) {
      if (norm(current.residual) <= 1e-6 + 1e-6 * norm(current.target)) {
        return { ...current, iterations: i, load: control === null ? 0 : current.x[control] };
      }
      if (i === options.iterations) break;
      if (active) {
        if (current.error < best * 0.99) {
          best = current.error;
          lastGain = i;
        } else if (i - lastGain >= 10) {
          if (control !== null) throw new ConvergenceError("Newton stagnated.");
          active = false;
        }
      }
      const trial = active && newton(evaluate, current, control, direction);
      if (trial) {
        current = trial;
        continue;
      }

      const matrix = panel.secant(current.state);
      if (control !== null) matrix.forEach((row, j) => { row[control] = -direction[j]; });
      const delta = solve(matrix, current.residual).map(v => v * (i < 100 ? 0.5 : 0.25));
      const proposal = add(current.x, delta);
      let next = evaluate(proposal);
      if (options.method === "anderson" && previous) {
        const candidate = evaluate(mix(proposal, delta, previous, panel.modulus, control));
        if (candidate.error < min(current.error, next.error)) next = candidate;
      }
      previous = { proposal, delta };
      current = next;
    }
    throw new ConvergenceError("Iteration limit reached. Residual " + norm(current.residual).toPrecision(5) + " MPa.");
  }

  function sample(state, eq = null, factor = null, restart = false) {
    const row = {
      ex_mm_m: state.strain[0] * 1000, ey_mm_m: state.strain[1] * 1000,
      gxy_mm_m: state.strain[2] * 1000, fx_mpa: state.stress[0], fy_mpa: state.stress[1],
      vxy_mpa: state.stress[2], steel_x_mpa: state.sx, steel_y_mpa: state.sy,
      f1_mpa: state.f1, f2_mpa: state.f2, e1_mm_m: state.e1 * 1000, e2_mm_m: state.e2 * 1000,
      angle_deg: state.angle * (180 / Math.PI), crack_mm: state.width, shear_limit_mpa: state.shear,
      load_factor: factor, residual_mpa: eq ? norm(eq.residual) : null,
      iterations: eq ? eq.iterations : null, restart
    };
    if (Object.values(row).some(v => typeof v === "number" && !Number.isFinite(v))) {
      throw Error("The input produced a non-finite result.");
    }
    return row;
  }

  function* restartSeeds(panel, initial, previous, index, target) {
    const seed = initial.strain.slice();
    seed[index] = target;
    yield seed;
    if (index !== 2) return;

    // Probe both sides of the unloaded steel state at fixed shear strain.
    const [x, y] = previous.plastic.map((e, i) => e - panel.prestress[i]);
    for (const offset of [0, -panel.peak / 2, panel.cracking / 4]) {
      if (x + offset !== seed[0] || y + offset !== seed[1]) {
        yield [x + offset, y + offset, target];
      }
    }
  }

  function response(panel, input, options) {
    const base = vector(input.initial);
    const scale = norm(input.vector);
    if (!scale) throw Error("The load direction must have a nonzero component.");
    const direction = input.vector.map(v => v / scale);
    const limit = input.limit / 1000;
    if (!Number.isFinite(input.limit) || limit <= 0 || limit > 0.05) {
      throw Error("Use a strain limit above 0 and at most 50 mm/m.");
    }
    const initial = equilibrate(panel, base, options);
    const slope = solve(panel.secant(initial.state), direction);
    const automatic = [2, 0, 1].reduce((i, j) => abs(slope[j]) > abs(slope[i]) ? j : i);
    const index = input.control == null ? automatic : controls.indexOf(input.control);
    if (index < 0 || slope[index] === 0) throw Error("Choose a control strain with nonzero initial response.");
    const sign = Math.sign(slope[index]);
    const start = initial.state.strain[index];
    const rows = [sample(initial.state, initial, 0)];
    const finish = (stop, error = null) => ({ rows, stop, error, control: controls[index] });
    const checkpoints = [...new Set(options.checkpoints)].filter(v => v > 0).sort((a,b) => a-b);
    if (checkpoints.some(v => !Number.isFinite(v) || v > limit)) throw Error("Invalid checkpoints.");

    let progress = 0, load = 0, peak = 0, step = min(0.00005, limit);
    let previous = initial.state, checkpoint = 0;
    while (progress < limit && rows.length < options.points) {
      const next = min(progress + step, checkpoints[checkpoint] ?? limit);
      const strain = previous.strain.slice();
      strain[index] = start + sign * next;
      let eq, restarted = false;
      try {
        eq = equilibrate(panel, base, options, strain, previous.plastic, direction, index, load);
        if (load < peak) {
          const jump = norm(add(eq.state.strain, strain, -1));
          if (jump > max(4 * (next - progress), panel.peak / 4)) {
            throw new ConvergenceError("Distant equilibrium on descending path.");
          }
        }
      } catch (error) {
        if (!(error instanceof ConvergenceError)) throw error;
        step *= 0.5;
        if (step >= 1e-8 && progress + step > progress) continue;
        if (load >= peak) return finish("convergence", error.message);
        let lastFailure;
        for (const seed of restartSeeds(panel, initial.state, previous, index, strain[index])) {
          try {
            eq = equilibrate(panel, base, options, seed, previous.plastic, direction, index);
            restarted = true;
            break;
          } catch (retry) {
            if (!(retry instanceof ConvergenceError)) throw retry;
            lastFailure = retry.message;
          }
        }
        if (!restarted) return finish("convergence", error.message + " All restart seeds failed. " + lastFailure);
        step = 0.00005;
      }
      // Only accepted states change the steel history.
      previous = eq.state;
      progress = next;
      load = eq.load;
      peak = max(peak, load);
      rows.push(sample(previous, eq, load / scale, restarted));
      if (progress === checkpoints[checkpoint]) checkpoint++;
      if (eq.iterations < 35) step = min(step * 1.25, options.maximumStep);
    }
    return finish(progress >= limit ? "strain_limit" : "point_limit");
  }

  function analyze(input, overrides = {}) {
    const options = { method: input.method, iterations: 200, points: 1000,
                      maximumStep: 0.0001, checkpoints: [], ...overrides };
    if (!["secant", "newton", "anderson"].includes(input.method)) throw Error("Unknown equilibrium solver.");
    const values = vector(input.vector);
    const groups = {
      both: ["mcft2014", "mcft1987"], fields: ["cmm", "csfm"], all: Materials.models
    };
    const models = Object.hasOwn(groups, input.model) ? groups[input.model] : [input.model];
    const results = models.map(model => {
      if (!Materials.models.includes(model)) throw Error("Unknown model.");
      const panel = Materials.panel(input.panel, model);
      if (input.mode === "response") return { model, ...response(panel, input, options) };
      let row;
      if (input.mode === "stress") {
        const eq = equilibrate(panel, values, options);
        row = sample(eq.state, eq);
      } else if (input.mode === "strain") {
        row = sample(panel.evaluate(values.map(v => v / 1000)));
      } else throw Error("Unknown analysis mode.");
      return { model, rows: [row], stop: "complete", error: null, control: null };
    });
    if (results.some(r => r.control !== results[0].control)) {
      throw Error("Presets selected different control strains. Choose one explicitly.");
    }
    return { results };
  }
  return { analyze, normalize: Materials.normalize };
})();
