"use strict";

// Resolve the minimum crack shear needed to keep each layer below yield.
function crackState(point, panel, model) {
  if (!point || point.crack_mm <= 0) return null;
  const x = panel.steel_x, y = panel.steel_y;
  const angle = point.angle_deg * Math.PI / 180;
  const c = Math.cos(angle), s = Math.sin(angle);
  const xx = c*c, yy = s*s;
  let dx = 0, dy = 0;
  if (model === "mcft1987" || model === "mcft2014") {
    const f = point.f1_mpa;
    const rx = x.ratio * (x.yield_mpa - point.steel_x_mpa);
    const ry = y.ratio * (y.yield_mpa - point.steel_y_mpa);

    // Normal equilibrium requires dx c² + dy s² = f. Shift excess to the other bar.
    if (Math.abs(c) < 1e-12) dy = f;
    else if (Math.abs(s) < 1e-12) dx = f;
    else if (rx < f) {
      dx = rx;
      dy = f + (f - rx) * xx / yy;
    } else if (ry < f) {
      dy = ry;
      dx = f + (f - ry) * yy / xx;
    } else {
      dx = dy = f;
    }
  }

  const fx = point.fx_mpa - x.ratio * point.steel_x_mpa - dx;
  const fy = point.fy_mpa - y.ratio * point.steel_y_mpa - dy;
  const v = point.vxy_mpa;
  return {
    fx_mpa: fx, fy_mpa: fy, vxy_mpa: v,
    crack_shear_mpa: (fy - fx) * c * s + v * (xx - yy),
    crack_normal_mpa: fx * xx + fy * yy + 2 * v * c * s,
    crack_steel_x_mpa: x.ratio ? point.steel_x_mpa + dx / x.ratio : null,
    crack_steel_y_mpa: y.ratio ? point.steel_y_mpa + dy / y.ratio : null
  };
}
