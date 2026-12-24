"use strict";

// Each case is a fresh analysis. Never carry steel history between paths.
const studies = (() => {
  const parameters = {
    strength: ["Concrete strength", "concrete.strength_mpa"],
    tension: ["Tensile strength", "concrete.tensile_strength_mpa"],
    aggregate: ["Aggregate size", "concrete.aggregate_mm"],
    yieldX: ["Steel X yield", "steel_x.yield_mpa"],
    yieldY: ["Steel Y yield", "steel_y.yield_mpa"],
    ratioX: ["Steel X ratio", "steel_x.ratio"],
    ratioY: ["Steel Y ratio", "steel_y.ratio"],
    spacing: ["Both crack spacings", "crack_spacing_x_mm", "crack_spacing_y_mm"],
    preload: ["Initial X stress"]
  };

  function automaticTension(fc, model) {
    if (model === "mcft1987") return 0.3321819 * Math.sqrt(fc);
    if (model === "mcft2014") return Math.min(0.15 * fc, 1.4 * (1 + 0.01 * fc));
    return 0.3 * fc ** (2/3);
  }

  function vary(input, parameter, sign) {
    const test = structuredClone(input);
    const concrete = test.panel.concrete;
    if (parameter === "preload") {
      test.initial[0] += sign * 0.1 * concrete.strength_mpa;
      return test;
    }
    if (parameter === "tension" && concrete.tensile_strength_mpa == null) {
      concrete.tensile_strength_mpa = automaticTension(concrete.strength_mpa, input.model);
    }
    for (const path of parameters[parameter].slice(1)) {
      const keys = path.split(".");
      const field = keys.pop();
      const group = keys.reduce((obj, key) => obj[key], test.panel);
      group[field] *= 1 + 0.2 * sign;
    }
    return test;
  }

  function ray(input, axis, i, count) {
    const angle = Math.PI * i / count;
    const axial = 2 * i === count ? 0 : -Math.cos(angle);
    const shear = i === 0 || i === count ? 0 : Math.sin(angle);
    const vector = axis === "x" ? [axial, 0, shear] : [0, axial, shear];
    return { ...input, vector, initial: [0, 0, 0], control: shear ? "gxy" : "e" + axis };
  }

  function peak(trace) {
    const rows = trace.rows;
    const p = rows.reduce((a,b) => b.load_factor > a.load_factor ? b : a);
    const status = trace.stop !== "strain_limit" ? trace.stop :
      p === rows.at(-1) ? "at limit" : "sampled";
    return { point: p, status };
  }

  async function sensitivity(input, parameter, solve) {
    const change = parameter === "preload" ? "0.10 f′c" : "20%";
    const series = [];
    const key = input.vector[2] !== 0 ? "vxy_mpa" :
      Math.abs(input.vector[0]) >= Math.abs(input.vector[1]) ? "fx_mpa" : "fy_mpa";
    const name = {vxy_mpa:"Shear",fx_mpa:"X stress",fy_mpa:"Y stress"}[key];
    for (const sign of [0, -1, 1]) {
      const label = sign === 0 ? "Base" : (sign < 0 ? "−" : "+") + change;
      const trace = await solve(vary(input, parameter, sign));
      const points = trace.rows.map(row => ({
        x: row[trace.control + "_mm_m"], y: row[key], restart: row.restart,
        status: trace.stop === "strain_limit" ? "sampled" : trace.stop
      }));
      series.push({label, points});
    }
    return {
      series, xLabel: components[input.control] + " · mm/m", yLabel: name + " · MPa",
      note: "Only the selected input changes. Automatic tensile strength follows concrete strength."
    };
  }

  async function interaction(input, axis, solve) {
    const count = 24;
    const points = [];
    for (let i = 0; i <= count; i++) {
      const trace = await solve(ray(input, axis, i, count));
      const { point, status } = peak(trace);
      const valid = point.load_factor > 0;
      points.push({
        x: valid ? point["f" + axis + "_mpa"] : null,
        y: valid ? point.vxy_mpa : null,
        status: valid ? status : "no positive load", angle: i * 180 / count
      });
    }
    const mirrored = points.map(p => ({...p, y: p.y === null ? null : -p.y}));
    return {
      series: [{label:"Positive shear", points}, {label:"Reflected shear", points:mirrored}],
      xLabel: axis.toUpperCase() + " stress · MPa", yLabel:"Shear · MPa",
      note: "25 proportional paths start at zero with the other normal stress fixed at zero. " +
        "Shear symmetry gives the reflected branch. Hollow dots mark maxima at the strain limit. " +
        "Orange crosses mark incomplete runs and are excluded from the lines."
    };
  }

  return { parameters, vary, ray, sensitivity, interaction };
})();
