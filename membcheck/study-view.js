"use strict";

const studyView = (() => {
  const plot = $("studyPlot");
  const palette = ["#007966", "#6250b2", "#c45821"];
  let current, samplePoints, marker, generation = 0;

  function element(tag, attrs, text = "") {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key,value] of Object.entries(attrs)) node.setAttribute(key, value);
    node.textContent = text;
    plot.append(node);
    return node;
  }

  function select(index) {
    const sample = samplePoints[index];
    $("studyCursor").value = index;
    marker.setAttribute("cx", sample.cx);
    marker.setAttribute("cy", sample.cy);
    const { x, y, status } = sample.point;
    $("studyReadout").textContent = [
      sample.label, current.xLabel.split(" · ")[0] + " " + fmt(x),
      current.yLabel.split(" · ")[0] + " " + fmt(y) + " MPa", status
    ].join("  /  ");
  }

  function drawStudy() {
    if (!current || $("study").hidden) return;
    plot.replaceChildren();
    const width = plot.clientWidth, height = plot.clientHeight;
    const valid = current.series.flatMap(s => s.points).filter(p => p.x !== null);
    if (!valid.length) throw Error("No converged study points.");
    const x = axis(valid.map(p => p.x), Math.max(3, Math.floor(width/85)), 48, width-19);
    const y = axis(valid.map(p => p.y), 6, height-30, 14);
    for (const tick of x.ticks) {
      element("line", {x1:x.pos(tick), x2:x.pos(tick), y1:14, y2:height-30, stroke:tick ? "#e7eded" : "#95a9ac"});
      element("text", {x:x.pos(tick), y:height-9, "text-anchor":"middle"}, tick);
    }
    for (const tick of y.ticks) {
      element("line", {x1:48, x2:width-19, y1:y.pos(tick), y2:y.pos(tick), stroke:tick ? "#e7eded" : "#95a9ac"});
      element("text", {x:40, y:y.pos(tick)+4, "text-anchor":"end"}, tick);
    }

    samplePoints = [];
    $("studyLegend").replaceChildren();
    for (const [i,series] of current.series.entries()) {
      const color = palette[i];
      const tag = document.createElement("span");
      tag.className = ["mcft2014", "cmm", "mcft1987"][i];
      tag.textContent = series.label;
      $("studyLegend").append(tag);
      let d = "", move = true;
      for (const point of series.points) {
        if (point.x === null) {
          move = true;
          continue;
        }
        const cx = x.pos(point.x), cy = y.pos(point.y);
        samplePoints.push({point, cx, cy, label:series.label});
        if (point.angle != null) {
          if (!["sampled","at limit"].includes(point.status)) {
            element("path", {d:`M${cx-4} ${cy-4}l8 8m-8 0l8 -8`, stroke:"#c45821", "stroke-width":2});
            move = true;
            continue;
          }
          element("circle", {cx, cy, r:3.5, fill:point.status === "at limit" ? "white" : color,
                             stroke:color, "stroke-width":1.5});
        }
        d += (move || point.restart ? "M" : "L") + cx + "," + cy;
        move = false;
      }
      const path = element("path", {d, stroke:color, fill:"none", "stroke-width":2.3,
                                    "stroke-dasharray":["none","3 3","7 3"][i]});
      // Keep open endpoint markers visible over the path.
      plot.insertBefore(path, plot.querySelector("circle, path"));
    }
    marker = element("circle", {r:4.5, fill:"#192f38", stroke:"white"});
    $("studyCursor").max = samplePoints.length - 1;
    const peak = largest(samplePoints.map(s => s.point), "y");
    select(samplePoints.findIndex(s => s.point === peak));
  }

  function invalidate() {
    generation++;
    current = null;
    $("studyOutput").hidden = true;
    $("studyStatus").textContent = "";
  }

  async function calculate() {
    invalidate();
    const token = generation;
    const model = $("studyModel").value;
    const trace = result.find(r => r.model === model);
    const input = {...request, model, control:trace.control};
    const sensitivity = $("sensitivityTab").getAttribute("aria-pressed") === "true";
    const parameter = $("parameter").value;
    const direction = $("studyAxis").value;
    let step = 0;
    async function solve(test) {
      if (token !== generation) throw Error("Cancelled");
      $("studyStatus").textContent = "Solving " + (++step) + " of " + (sensitivity ? 3 : 25) + "…";
      const output = await backend.analyze(test);
      return output.results[0];
    }
    try {
      const data = sensitivity ? await studies.sensitivity(input, parameter, solve) :
        await studies.interaction(input, direction, solve);
      if (token !== generation) return;
      current = data;
      $("studyOutput").hidden = false;
      $("studyY").textContent = data.yLabel;
      $("studyX").textContent = data.xLabel;
      $("studyNote").textContent = data.note;
      const partial = data.series.filter(s => s.points.some(p => !["sampled","at limit"].includes(p.status)));
      $("studyStatus").textContent = partial.length ? "Partial results. Check the status of each series in the CSV." : "";
      drawStudy();
    } catch (error) {
      if (token !== generation) return;
      invalidate();
      $("studyStatus").textContent = error.message;
    }
  }

  function switchTab(tab) {
    invalidate();
    const response = tab === "response";
    for (const id of ["response", "sensitivity", "interaction"]) {
      $(id+"Tab").setAttribute("aria-pressed", String(id === tab));
    }
    $("csv").textContent = response ? "Export CSV ↓" : "Response CSV ↓";
    $("chart").hidden = !response || request.mode !== "response";
    $("states").hidden = $("inspector").hidden = !response;
    $("study").hidden = response;
    $("title").textContent = response ? modes[request.mode] :
      tab === "interaction" ? "Axial stress–shear interaction" : "Sensitivity";
    if (response) {
      draw();
      return;
    }
    $("parameter").hidden = tab !== "sensitivity";
    $("studyAxis").hidden = tab !== "interaction";
    calculate();
  }

  function reset() {
    $("tabs").hidden = request.mode !== "response";
    $("studyModel").replaceChildren(...result.map(r => new Option(labels[r.model], r.model)));
    switchTab("response");
  }

  for (const id of ["response", "sensitivity", "interaction"]) {
    $(id+"Tab").onclick = () => switchTab(id);
  }
  for (const [key, [label]] of Object.entries(studies.parameters)) {
    const suffix = key === "preload" ? " ±0.10 f′c" : " ±20%";
    $("parameter").add(new Option(label + suffix, key));
  }
  for (const id of ["parameter","studyAxis","studyModel"]) $(id).onchange = calculate;
  $("studyCursor").oninput = e => select(+e.target.value);
  plot.onpointermove = event => {
    if (!current) return;
    const box = plot.getBoundingClientRect();
    const x = event.clientX - box.left, y = event.clientY - box.top;
    const distances = samplePoints.map(p => (p.cx - x)**2 + (p.cy - y)**2);
    select(distances.indexOf(Math.min(...distances)));
  };
  $("studyCsv").onclick = () => {
    const type = $("parameter").hidden ? $("studyAxis").value : $("parameter").value;
    const rows = [["model","case","series","horizontal","vertical","x","y","status","restart","ray_deg"]];
    for (const {label,points} of current.series) {
      for (const p of points) {
        rows.push([$("studyModel").value, type, label, current.xLabel, current.yLabel,
                   p.x, p.y, p.status, !!p.restart, p.angle]);
      }
    }
    download("MembCheck-" + type + ".csv", rows.map(row => row.join(",")).join("\r\n"), "text/csv");
  };
  new ResizeObserver(drawStudy).observe(plot);
  return { reset };
})();
