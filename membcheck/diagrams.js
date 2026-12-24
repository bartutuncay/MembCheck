"use strict";

// All state views share the selected solved point. Angles use an upward Y axis.
const diagrams = (() => {
  const ns = "http://www.w3.org/2000/svg";

  function element(parent, name, attributes, text = "") {
    const item = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attributes)) item.setAttribute(key, value);
    item.textContent = text;
    parent.append(item);
    return item;
  }

  function line(parent, x1, y1, x2, y2, stroke, width = 1) {
    return element(parent, "line", { x1, y1, x2, y2, stroke, "stroke-width": width });
  }

  function panel(svg, point, color, id) {
    const clip = element(svg, "clipPath", { id });
    const bounds = { x: 40, y: 10, width: 120, height: 120 };
    element(clip, "rect", bounds);
    element(svg, "rect", { ...bounds, fill: "#f2f7f6", stroke: "#a8bcbd" });
    for (let i = 10; i < 120; i += 20) {
      line(svg, 40 + i, 10, 40 + i, 130, "#cddcdc");
      line(svg, 40, 10 + i, 160, 10 + i, "#cddcdc");
    }
    const area = element(svg, "g", { "clip-path": "url(#" + id + ")" });
    const frame = element(area, "g", { transform: "rotate(" + (-point.angle_deg) + " 100 70)" });
    if (point.crack_mm > 0) {
      for (let x = 25; x < 180; x += 30) {
        line(frame, x, -20, x, 160, color, Math.min(4, 1 + point.crack_mm * 2));
      }
    }
    line(frame, 49, 70, 151, 70, "#16343e", 1.6);
    element(frame, "path", { d: "M49 70l8 -4v8Z M151 70l-8 -4v8Z", fill: "#16343e" });
    element(svg, "text", {x: 165, y: 130}, "x");
    element(svg, "text", {x: 27, y: 18}, "y");
    return "ε₁ axis " + point.angle_deg.toFixed(1) + "° · w " + point.crack_mm.toFixed(3) + " mm";
  }

  function deformation(svg, p, color, scale) {
    const square = [[-1,-1], [1,-1], [1,1], [-1,1]];
    const outline = factor => square.map(([x,y]) => {
      const dx = (p.ex_mm_m * x + 0.5 * p.gxy_mm_m * y) / 1000;
      const dy = (p.ey_mm_m * y + 0.5 * p.gxy_mm_m * x) / 1000;
      return [100 + 46 * (x + factor * dx), 70 - 46 * (y + factor * dy)].join(",");
    }).join(" ");
    element(svg, "polygon", { points: outline(0), fill: "none", stroke: "#657782", "stroke-dasharray": "4 2" });
    element(svg, "polygon", { points: outline(scale), fill: color, "fill-opacity": 0.1,
                             stroke: color, "stroke-width": 2 });
    return "Strain magnified ×" + scale.toFixed(1);
  }

  function mohr(svg, p, color, strain, scale) {
    const a = strain ? p.ex_mm_m : p.fx_mpa;
    const b = strain ? p.ey_mm_m : p.fy_mpa;
    const shear = strain ? p.gxy_mm_m / 2 : p.vxy_mpa;
    const center = (a + b) / 2;
    const radius = Math.hypot((a - b) / 2, shear);
    const x = value => 100 + value * scale;
    line(svg, 8, 70, 192, 70, "#b2c5c6");
    line(svg, 100, 10, 100, 130, "#b2c5c6");
    element(svg, "circle", { cx: x(center), cy: 70, r: radius * scale, fill: "none",
                             stroke: color, "stroke-width": 2 });
    line(svg, x(a), 70 - shear * scale, x(b), 70 + shear * scale, color);
    if (p.crack_normal_mpa != null) {
      const faceX = x(p.crack_normal_mpa), faceY = 70 - p.crack_shear_mpa * scale;
      line(svg, x(center), 70, faceX, faceY, "#16343e");
      element(svg, "circle", {cx:faceX, cy:faceY, r:4, fill:"#16343e"});
    } else element(svg, "circle", {cx: x(a), cy: 70 - shear * scale, r: 3.5, fill: color});
    element(svg, "text", {x: 106, y: 15}, strain ? "γ/2" : "τ");
    element(svg, "text", {x: 181, y: 85}, strain ? "ε" : "σ");
    return [center - radius, center + radius].map(v => (Math.abs(v) < 0.0005 ? 0 : v).toFixed(3)).join(" to ") +
      (strain ? " mm/m" : " MPa");
  }

  function render(points, models, labels, colors) {
    const mode = document.getElementById("view").value;
    const host = document.getElementById("diagrams");
    host.replaceChildren();
    const strain = mode === "strain";
    const extent = Math.max(1e-12, ...points.filter(Boolean).map(p =>
      mode === "shape" ? Math.max(Math.abs(p.ex_mm_m), Math.abs(p.ey_mm_m)) + Math.abs(p.gxy_mm_m)/2 :
      strain ? Math.max(Math.abs(p.e1_mm_m), Math.abs(p.e2_mm_m)) :
      Math.abs(p.fx_mpa + p.fy_mpa)/2 + Math.hypot((p.fx_mpa - p.fy_mpa)/2, p.vxy_mpa)
    ));
    for (const [i, model] of models.entries()) {
      const point = points[i];
      const card = document.createElement("figure");
      card.className = model;
      card.textContent = labels[model];
      host.append(card);
      if (!point) {
        card.append(mode === "crack" ? " · No open crack at this point" : " · Outside curve");
        continue;
      }
      const svg = element(card, "svg", {viewBox: "0 0 200 140", role: "img"});
      const caption = document.createElement("figcaption");
      const color = colors[model];
      if (mode === "panel") caption.textContent = panel(svg, point, color, "clip-" + model);
      else if (mode === "shape") caption.textContent = deformation(svg, point, color, Math.min(100, 420 / extent));
      else caption.textContent = mohr(svg, point, color, strain, 56 / extent);
      svg.setAttribute("aria-label", labels[model] + " " + caption.textContent);
      card.append(caption);
    }
  }
  return { render };
})();
