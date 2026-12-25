"use strict";

// Concrete and orthogonal steel. Internal units are MPa, mm and unit strain.
const Materials = (() => {
  const { abs, min, max, sqrt } = Math;
  const models = ["mcft2014", "mcft1987", "cmm", "csfm"];
  const clamp = (x, lo, hi) => max(lo, min(hi, x));

  function settings(input, defaults, name) {
    if (!input || typeof input !== "object" || Array.isArray(input)) {
      throw Error("Expected an object for " + name + ".");
    }
    for (const key of Object.keys(input)) {
      if (!Object.hasOwn(defaults, key)) throw Error("Unknown " + name + " setting " + key);
    }
    return { ...defaults, ...input };
  }

  function check(value, name, valid = true) {
    if (!Number.isFinite(value) || !valid) throw Error("Invalid value for " + name + ".");
  }

  function steel(input, name) {
    const bar = settings(input, {
      ratio: null, yield_mpa: 450, modulus_mpa: 200000, initial_strain: 0
    }, name);
    check(bar.ratio, name + " ratio", bar.ratio >= 0 && bar.ratio < 1);
    check(bar.yield_mpa, name + " yield", bar.yield_mpa > 0);
    check(bar.modulus_mpa, name + " modulus", bar.modulus_mpa > 0);
    check(bar.initial_strain, name + " initial strain");
    return bar;
  }

  function normalize(input) {
    const p = settings(input, {
      concrete: {}, steel_x: null, steel_y: null, crack_spacing_x_mm: 150, crack_spacing_y_mm: 150
    }, "panel");
    const c = settings(p.concrete, {
      model: "mcft1987", strength_mpa: 30, peak_strain: 0.002, aggregate_mm: 19,
      bond_parameter_mm: 100, free_strain: 0, tensile_strength_mpa: null, fracture_energy_n_mm: null
    }, "concrete");
    if (!models.includes(c.model)) throw Error("Unknown concrete model.");
    for (const key of ["strength_mpa", "peak_strain", "bond_parameter_mm"]) {
      check(c[key], key, c[key] > 0);
    }
    for (const key of ["tensile_strength_mpa", "fracture_energy_n_mm"]) {
      if (c[key] !== null) check(c[key], key, c[key] > 0);
    }
    check(c.aggregate_mm, "aggregate size", c.aggregate_mm >= 0);
    check(c.free_strain, "free strain");
    check(p.crack_spacing_x_mm, "X spacing", p.crack_spacing_x_mm > 0);
    check(p.crack_spacing_y_mm, "Y spacing", p.crack_spacing_y_mm > 0);
    return { ...p, concrete: c, steel_x: steel(p.steel_x, "Steel X"), steel_y: steel(p.steel_y, "Steel Y") };
  }

  function steelStress(bar, strain, history) {
    const e = strain + bar.initial_strain;
    const fy = bar.yield_mpa;
    const backbone = clamp(bar.modulus_mpa * e, -fy, fy);
    // The compatibility bound at reversal is documented in METHODS.md.
    const unloading = bar.modulus_mpa * (e - history);
    return clamp(backbone > 0 ? min(backbone, unloading) : max(backbone, unloading), -fy, fy);
  }

  // Invert the stabilized elastic tension chord, bounded by the composite stiffness.
  function chordStress(bar, strain, ratio, ft, modulus) {
    const e = strain + bar.initial_strain;
    if (e <= 0 || bar.ratio === 0) return steelStress(bar, strain, 0);
    const area = (1 - bar.ratio) / bar.ratio;
    const transfer = 0.5 * ratio * ft * area;
    return min(bar.yield_mpa, bar.modulus_mpa * e + min(transfer, modulus * area * e));
  }

  function crackLimit(c, s, x, y, shear) {
    if (s <= 1e-12) return x;
    if (c <= 1e-12) return y;
    const usable = min(shear, abs(x - y) * c * s);
    return min(x * c * c + y * s * s, x + usable * s / c, y + usable * c / s);
  }

  function panel(input, model) {
    const p = normalize(input);
    const { concrete, steel_x: x, steel_y: y } = p;
    const fc = concrete.strength_mpa;
    const peak = concrete.peak_strain;
    const field = model === "cmm" || model === "csfm";
    const modern = model === "mcft2014";
    const shape = max(1.1, 0.8 + fc / 17);
    const modulus = modern ? fc * shape / ((shape - 1) * peak) : 2 * fc / peak;
    function tensileStrength() {
      if (concrete.tensile_strength_mpa !== null) return concrete.tensile_strength_mpa;
      if (field) return 0.3 * fc ** (2 / 3);
      if (modern) return min(0.15 * fc, 1.4 * (1 + 0.01 * fc));
      return 0.3321819 * sqrt(fc);
    }

    function strength(e) {
      if (model === "cmm") return min(fc, fc ** (2 / 3) / (0.4 + 30 * max(0, e)));
      if (model === "csfm") {
        const eta = min(1, (30 / fc) ** (1 / 3));
        return fc * eta * (e > 0 ? 1 / (1.2 + 55 * e) : 1);
      }
      const softening = modern ? max(170, 3 * fc) : 170;
      return fc / max(1, 0.8 + softening * e);
    }

    const ft = tensileStrength();
    const cracking = ft / modulus;
    const spacing = (c, s) => 1 / (abs(c) / p.crack_spacing_x_mm + abs(s) / p.crack_spacing_y_mm);

    function principal(e, transverse, length) {
      if (e >= 0) {
        if (field) return 0;
        if (e <= cracking) return modulus * e;
        if (concrete.fracture_energy_n_mm !== null) {
          const opening = length * (e - cracking);
          return ft * Math.exp(-ft * opening / concrete.fracture_energy_n_mm);
        }
        const k = modern ? 3.6 * concrete.bond_parameter_mm : 500;
        return ft / (1 + sqrt(k * e));
      }
      const softened = strength(transverse);
      const ratio = model === "csfm" ? min(1, -e / peak) : -e / peak;
      if (!modern) return -softened * max(0, ratio * (2 - ratio));
      const n = max(1.1, 0.8 + softened / 17);
      const k = ratio > 1 ? max(1, 0.67 + softened / 62) : 1;
      return -softened * n * ratio / (n - 1 + ratio ** (n * k));
    }

    function evaluate(strain, history = [0, 0]) {
      const [ex, ey, gamma] = strain;
      const mean = (ex + ey) / 2 - concrete.free_strain;
      const radius = Math.hypot(ex - ey, gamma) / 2;
      const e1 = mean + radius, e2 = mean - radius;
      const angle = 0.5 * Math.atan2(gamma, ex - ey);
      const c = Math.cos(angle), s = Math.sin(angle);
      const length = spacing(c, s);
      let sx, sy;
      if (field) {
        // Only CMM projects a shared diagonal spacing onto each bar direction.
        const chordRatio = (cosine, maximum) => model === "csfm" ? 0.67 :
          0.67 * (length / (max(abs(cosine), 1e-12) * maximum));
        sx = chordStress(x, ex, chordRatio(c, p.crack_spacing_x_mm), ft, modulus);
        sy = chordStress(y, ey, chordRatio(s, p.crack_spacing_y_mm), ft, modulus);
      } else {
        sx = steelStress(x, ex, history[0]);
        sy = steelStress(y, ey, history[1]);
      }
      let f1 = principal(e1, e2, length);
      const f2 = principal(e2, e1, spacing(s, c));
      if (modern && e2 < 0) {
        // Compatibility cap, separate from the bond and crack checks.
        const factor = -e2 > peak ? 0.05 : clamp(1.05 + f2 / (strength(e1) + 1e-6), 0.05, 1);
        f1 = min(f1, factor * ft);
      }
      let width = 0, shear = 0;
      if (field) {
        width = 0.67 * length * max(0, e1);
      } else if (e1 > cracking) {
        width = length * (e1 - cracking);
        shear = 0.18 * sqrt(fc) / (0.31 + 24 * width / (concrete.aggregate_mm + 16));
        f1 = min(f1, crackLimit(abs(c), abs(s),
          x.ratio * (x.yield_mpa - sx), y.ratio * (y.yield_mpa - sy), shear));
      }
      const stress = [
        f1 * c * c + f2 * s * s + x.ratio * sx,
        f1 * s * s + f2 * c * c + y.ratio * sy,
        (f1 - f2) * c * s
      ];
      const plastic = field ? [0, 0] : [
        ex + x.initial_strain - sx / x.modulus_mpa,
        ey + y.initial_strain - sy / y.modulus_mpa
      ];
      return { strain, stress, e1, e2, f1, f2, angle, sx, sy, width, shear, plastic };
    }

    function secant(state) {
      const ratio = (f, e, initial) => abs(e) <= 1e-10 ? initial : f / e;
      const a = ratio(state.f1, state.e1, modulus);
      const b = ratio(state.f2, state.e2, modulus);
      const diagonal = [a, b, a * b / (a + b + 1e-6) + 1e-6];
      const bars = [
        x.ratio * ratio(state.sx, state.strain[0] + x.initial_strain, x.modulus_mpa),
        y.ratio * ratio(state.sy, state.strain[1] + y.initial_strain, y.modulus_mpa), 0
      ];
      const c = Math.cos(state.angle), s = Math.sin(state.angle);
      const T = [[c*c, s*s, c*s], [s*s, c*c, -c*s], [-2*c*s, 2*c*s, c*c-s*s]];
      return T.map((_, i) => T.map((_, j) =>
        diagonal.reduce((sum, d, k) => sum + d * T[k][i] * T[k][j], 0) + (i === j ? bars[i] : 0)
      ));
    }
    return { evaluate, secant, modulus, peak, cracking, prestress: [x.initial_strain, y.initial_strain] };
  }
  return { normalize, panel, models };
})();
