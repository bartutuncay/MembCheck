"use strict";
const $ = id => document.getElementById(id);
const labels = {mcft1987:"MCFT 1987", mcft2014:"MCFT 2014", cmm:"CMM panel", csfm:"CSFM panel"};
const colors = {mcft1987:"#c45821", mcft2014:"#007966", cmm:"#6250b2", csfm:"#0879b4"};
const dashes = {mcft2014:"none", mcft1987:"7 3", cmm:"3 3", csfm:"12 3 2 3"};
const components = {ex:"εx", ey:"εy", gxy:"γxy"};
const modes = {response:"Response curves", stress:"Prescribed stress", strain:"Prescribed strain"};
const fields = [];
let panelName, result, request, abscissa, xScale, yScale, plotRows, anchor;
let revision = 0;
let measurements = [];
let xKey, selectedPoints, initialPanel;

function numeric(group, id, label, optional=false) {
  const wrapper = document.createElement("label");
  wrapper.textContent = label;
  const input = document.createElement("input");
  input.type = "number";
  input.step = "any";
  input.id = id;
  input.required = !optional;
  if (optional) input.placeholder = "Auto";
  wrapper.append(input);
  $(group).append(wrapper);
  return input;
}

function field(group, key, label, scale=1, optional=false) {
  const input = numeric(group, key, label, optional);
  fields.push({key, scale, input});
}

field("concrete","concrete.strength_mpa","f′c · MPa");
field("concrete","concrete.peak_strain","Peak · mm/m",1000);
field("concrete","concrete.tensile_strength_mpa","ft · MPa",1,true);
field("concrete","concrete.aggregate_mm","Aggregate · mm");
field("concrete","concrete.free_strain","Free · mm/m",1000);
field("concrete","concrete.bond_parameter_mm","Bond · mm");
field("concrete","concrete.fracture_energy_n_mm","GF · N/mm");
for (const [property, name, scale] of [
  ["ratio","ratio · %",100],["yield_mpa","yield · MPa",1],
  ["modulus_mpa","E · GPa",0.001],["initial_strain","initial · mm/m",1000]
]) {
  for (const axis of ["x","y"]) field("steel","steel_"+axis+"."+property,axis.toUpperCase()+" "+name,scale);
}
for (const axis of ["x","y"]) field("steel","crack_spacing_"+axis+"_mm",axis.toUpperCase()+" spacing · mm");

function vector(group, values, strain=false) {
  $(group).replaceChildren();
  const names = strain ? Object.values(components) : ["σx","σy","τxy"];
  names.forEach((name,i) => numeric(group, group+i, name).value = values[i]);
}
const values = group => [0,1,2].map(i => $(group+i).valueAsNumber);

function setMode() {
  const mode = $("mode").value;
  $("path").hidden = mode !== "response";
  $("solver").hidden = mode === "strain";
  $("vectorLabel").textContent = {response:"Load direction · MPa",stress:"Stress · MPa",strain:"Strain · mm/m"}[mode];
  vector("vector",[0,0,mode === "stress" ? 2 : 1],mode === "strain");
  for (const input of $("path").querySelectorAll("input")) input.disabled = $("path").hidden;
}

function toggleEnergy() {
  const energy = $("concrete.fracture_energy_n_mm");
  energy.disabled = energy.parentElement.hidden = $("law").value !== "energy";
  if (!energy.disabled && !energy.value) energy.value = 0.1;
  updateMethodInfo();
}

function updateMethodInfo() {
  const selected = $("model").value;
  const fieldsOnly = ["cmm","csfm","fields"].includes(selected);
  $("fieldInfo").hidden = !fieldsOnly && selected !== "all";
  $("law").parentElement.hidden = fieldsOnly;
  $("concrete.fracture_energy_n_mm").parentElement.hidden = fieldsOnly || $("law").value === "preset";
  $("concrete.bond_parameter_mm").parentElement.hidden = fieldsOnly || $("law").value !== "preset";
  $("concrete.aggregate_mm").parentElement.hidden = fieldsOnly;
  for (const input of $("concrete").querySelectorAll("input")) {
    input.required = !input.parentElement.hidden && input.id !== "concrete.tensile_strength_mpa";
  }
}

function loadPanel(panel, name) {
  panelName = name;
  for (const {key,scale,input} of fields) {
    const value = key.split(".").reduce((obj,part) => obj[part],panel);
    input.value = value == null ? "" : Number((value * scale).toPrecision(15));
  }
  $("model").value = panel.concrete.model;
  $("law").value = panel.concrete.fracture_energy_n_mm == null ? "preset" : "energy";
  toggleEnergy();
}

function panelInput() {
  const selected = $("model").value;
  const model = Object.hasOwn(labels, selected) ? selected : selected === "fields" ? "cmm" : "mcft2014";
  const panel = {concrete:{model},steel_x:{},steel_y:{}};
  for (const {key,scale,input} of fields) {
    const path = key.split(".");
    const last = path.pop();
    const section = path.length ? panel[path[0]] : panel;
    if (input.parentElement.hidden && !input.value && !input.disabled) continue;
    section[last] = input.disabled || input.value === "" ? null : input.valueAsNumber / scale;
  }
  return panel;
}

function notice(text="") {
  $("notice").hidden = !text;
  $("notice").textContent = text;
}
function dirty() {
  revision++;
  $("status").textContent = "Inputs changed. Run to refresh results.";
  if (result) notice("Showing the previous run. Inputs have changed.");
}

async function run() {
  const version = revision;
  const input = {
    mode:$("mode").value,model:$("model").value,method:$("method").value,
    vector:values("vector"),initial:values("initial"),control:$("control").value || null,
    limit:$("limit").valueAsNumber,panel:panelInput()
  };
  $("run").disabled = true;
  $("status").textContent = "Solving…";
  try {
    const {results} = await backend.analyze(input);
    if (version !== revision) return;
    result = results;
    request = input;
    const path = input.mode === "response";
    $("title").textContent = modes[input.mode];
    $("context").textContent = [panelName,path || input.mode === "stress" ? input.method : "",
      input.panel.concrete.fracture_energy_n_mm && results.some(r=>r.model.startsWith("mcft")) ? "MCFT exponential" : ""].filter(Boolean).join("  /  ");
    $("chart").hidden = !path;
    $("assumptions").hidden = !results.some(r => ["cmm","csfm"].includes(r.model));
    const warnings = results.filter(r=>r.error || r.stop === "point_limit")
      .map(r=>labels[r.model]+" · Partial response. "+(r.error || "Point limit reached."));
    notice(warnings.join("  "));
    $("status").textContent = warnings.length ? "Partial results" : "Analysis complete";
    $("legend").replaceChildren();
    for (const r of result) {
      const tag = document.createElement("span");
      tag.className = r.model;
      tag.textContent = labels[r.model];
      $("legend").append(tag);
    }
    if (path) {
      const magnitude = input.vector.map(Math.abs);
      $("metric").value = ["fx_mpa","fy_mpa","vxy_mpa"][magnitude.indexOf(Math.max(...magnitude))];
      abscissa = result[0].control+"_mm_m";
      $("horizontal").value = "";
    }
    studyView.reset();
    if (!path) inspect(result.map(r => r.rows[0]));
    $("csv").disabled = $("json").disabled = false;
  } catch (err) {
    if (version !== revision) return;
    $("status").textContent = err.message;
    notice(err.message+(result ? " Showing the previous run." : ""));
  } finally {
    $("run").disabled = false;
  }
}

function svg(tag, attrs, text="") {
  const el = document.createElementNS("http://www.w3.org/2000/svg",tag);
  for (const [name,value] of Object.entries(attrs)) el.setAttribute(name,value);
  el.textContent = text;
  $("plot").append(el);
  return el;
}

function axis(values, count, start, end) {
  const lo = Math.min(0,...values), hi = Math.max(0,...values);
  const step = ((hi-lo) || 1)/count;
  const base = 10**Math.floor(Math.log10(step));
  const tick = ([1,2,2.5,5,10].find(v => v*base >= step) || 10)*base;
  const min = Math.floor(lo/tick), max = Math.ceil(hi/tick) || (min === 0 ? 1 : 0);
  const ticks = Array.from({length:max-min+1},(_,i) => Number(((i+min)*tick).toPrecision(9)));
  return {ticks,pos:x => start+(end-start)*(x/tick-min)/(max-min)};
}
const fmt = n => n == null ? "—" : (Math.abs(n)<0.0005 ? 0 : n).toFixed(3);
const largest = (rows,key) => rows.reduce((a,b) => Math.abs(b[key])>Math.abs(a[key]) ? b : a);
const nearest = (rows,x) => rows.reduce((a,b) =>
  Math.abs(b[abscissa]-x)<Math.abs(a[abscissa]-x) ? b : a);

function measuredPoints(metric) {
  if (!measurements.length || metric !== "vxy_mpa" || xKey !== "gxy_mm_m") return [];
  const [x, y, shear] = request.vector;
  if (x || y || shear <= 0 || request.initial.some(v => v !== 0)) return [];
  const matches = fields.every(({key}) => {
    const get = panel => key.split(".").reduce((value, part) => value[part], panel);
    const a = get(request.panel), b = get(initialPanel);
    return a === b || (Number.isFinite(a) && Number.isFinite(b) && Math.abs(a-b) < 1e-10);
  });
  return matches ? measurements.filter(([strain]) => strain <= request.limit) : [];
}

function draw() {
  if (!result || $("chart").hidden) return;
  const plot = $("plot"), metric = $("metric").value;
  plot.replaceChildren();
  const width = plot.clientWidth, height = plot.clientHeight;
  const left=48, right=width-12, top=15, bottom=height-24;
  const rows = result.flatMap(r=>r.rows);
  xKey = $("horizontal").value || abscissa;
  $("xlabel").textContent = $("horizontal").value ?
    $("horizontal").selectedOptions[0].text : components[result[0].control]+" · mm/m";
  const lab = measuredPoints(metric);
  $("legend").querySelector(".lab")?.remove();
  if (lab.length) {
    const label = document.createElement("span");
    label.textContent = "PV20 measured";
    label.className = "lab";
    $("legend").append(label);
  }
  const x = axis([...rows.map(r=>r[xKey]), ...lab.map(p=>p[0])],Math.max(3,Math.floor(width/80)),left,right);
  const y = axis([...rows.map(r=>r[metric]), ...lab.map(p=>p[1])],6,bottom,top);
  xScale = x.pos;
  yScale = y.pos;
  for (const tick of x.ticks) {
    svg("line",{x1:x.pos(tick),x2:x.pos(tick),y1:top,y2:bottom,stroke:"#e7eded"});
    svg("text",{x:x.pos(tick),y:height-5,"text-anchor":"middle"},tick);
  }
  for (const tick of y.ticks) {
    svg("line",{x1:left,x2:right,y1:y.pos(tick),y2:y.pos(tick),stroke:tick ? "#dfe8e6" : "#95a9ac"});
    svg("text",{x:left-9,y:y.pos(tick)+4,"text-anchor":"end"},tick);
  }
  $("summary").replaceChildren();
  for (const {model,rows} of result) {
    const color = colors[model];
    const d = rows.map((r,i)=>(!i || r.restart ? "M":"L")+x.pos(r[xKey])+","+y.pos(r[metric])).join(" ");
    svg("path",{d,stroke:color,fill:"none","stroke-width":2.7,
      "stroke-dasharray":dashes[model]});
    const peak = largest(rows,metric);
    const info = document.createElement("div");
    info.className=model;
    const restart = rows.find(r=>r.restart);
    if (restart) {
      svg("circle",{cx:x.pos(restart[xKey]),cy:y.pos(restart[metric]),r:4,fill:color});
    }
    info.textContent = labels[model]+" · Signed peak";
    const value = document.createElement("b");
    value.textContent = fmt(peak[metric])+" "+($("metric").selectedOptions[0].text.split(" · ")[1] || "");
    const detail = document.createElement("small");
    detail.textContent = "At "+fmt(peak[xKey])+" mm/m · "+rows.length+" points"+
      (restart ? " · Restart at "+fmt(restart[xKey])+" mm/m" : "");
    info.append(value,detail);
    $("summary").append(info);
  }
  for (const [strain, stress] of lab) {
    const marker = svg("circle", {cx:x.pos(strain), cy:y.pos(stress), r:4, fill:"#192f38", stroke:"white"});
    const title = document.createElementNS(marker.namespaceURI,"title");
    title.textContent = strain + " mm/m · " + stress + " MPa";
    marker.append(title);
  }
  plotRows = [...new Map(rows.map(r => [r[abscissa],r])).values()]
    .sort((a,b)=>a[abscissa]-b[abscissa]);
  $("cursor").max = plotRows.length-1;
  anchor = svg("g",{});
  goPeak();
}

function goPeak() {
  const peak = largest(result.flatMap(r => r.rows),$("metric").value);
  selectPoint(plotRows.findIndex(p => p[abscissa] === peak[abscissa]));
}
function selectPoint(index) {
  $("cursor").value = index;
  const x = plotRows[index][abscissa];
  anchor.replaceChildren();
  if (xKey === abscissa) anchor.append(svg("line",{x1:xScale(x),x2:xScale(x),y1:10,y2:$("plot").clientHeight-24,
    stroke:"#506873","stroke-dasharray":"3 3"}));
  const points = result.map(({rows}) => {
    const start=rows[0][abscissa], end=rows.at(-1)[abscissa];
    return x<Math.min(start,end) || x>Math.max(start,end) ? null : nearest(rows,x);
  });
  points.forEach((point,i) => {
    if (point) anchor.append(svg("circle",{cx:xScale(point[xKey]),cy:yScale(point[$("metric").value]),
      r:4,stroke:"white","stroke-width":1.5,fill:colors[result[i].model]}));
  });
  inspect(points);
}

function crackPoints() {
  return selectedPoints.map((point, i) => crackState(point, request.panel, result[i].model));
}

function drawDiagrams() {
  if (!selectedPoints) return;
  const points = $("view").value === "crack" ? crackPoints() : selectedPoints;
  diagrams.render(points, result.map(r => r.model), labels, colors);
  $("viewNote").textContent = {
    panel: "The arrow follows the major principal strain. Crack lines show orientation only. Spacing and thickness are schematic.",
    shape: "Dashed outlines show the undeformed panel. All models share a magnification.",
    crack: "Concrete stress at the open crack. The dark dot marks the crack face. MCFT uses the minimum shear needed to keep each bar within yield.",
    stress: "The dot marks the X face. Captions give the principal panel stresses, including reinforcement.",
    strain: "The dot marks the X face. The vertical coordinate is half the engineering shear strain."
  }[$("view").value];
}

function inspect(points) {
  selectedPoints = points;
  drawDiagrams();
  const local = crackPoints();
  points = points.map((p, i) => p && ({
    ...p, crack_shear: local[i]?.crack_shear_mpa,
    local_x: local[i]?.crack_steel_x_mpa, local_y: local[i]?.crack_steel_y_mpa
  }));
  const entries = [
    ["ex_mm_m","εx · mm/m"],["ey_mm_m","εy · mm/m"],["gxy_mm_m","γxy · mm/m"],
    ["e1_mm_m","ε₁ · mm/m"],["e2_mm_m","ε₂ · mm/m"],
    ["fx_mpa","σx · MPa"],["fy_mpa","σy · MPa"],["vxy_mpa","τxy · MPa"],
    ["steel_x_mpa","Steel X · MPa"],["steel_y_mpa","Steel Y · MPa"],
    ["f1_mpa","Concrete f₁ · MPa"],["f2_mpa","Concrete f₂ · MPa"],
    ["angle_deg","Principal angle · °"],["crack_mm","Crack width · mm"],
    ["crack_shear","Crack shear · MPa"],["local_x","X steel at crack · MPa"],
    ["local_y","Y steel at crack · MPa"],
    ["residual_mpa","Residual · MPa"],["iterations","Iterations"]
  ];
  $("hint").textContent = request.mode === "response" ? "Nearest solved points" : "";
  const table = $("data");
  table.replaceChildren();
  const header = table.insertRow();
  for (const label of ["Quantity",...result.map(r=>labels[r.model])]) {
    const cell = document.createElement("th");
    cell.textContent = label;
    header.append(cell);
  }
  for (const [key,label] of entries) {
    if (points.every(p=>p?.[key] == null)) continue;
    const row = table.insertRow();
    row.insertCell().textContent = label;
    for (const p of points) {
      const n=p?.[key];
      row.insertCell().textContent = n == null ? "—" : key==="iterations" ? n :
        key==="residual_mpa" ? n.toExponential(2) : fmt(n);
    }
  }
}

function download(name,contents,mime="application/json") {
  const url = URL.createObjectURL(new Blob([contents],{type:mime}));
  const link = document.createElement("a");
  link.href=url;
  link.download=name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

$("csv").onclick = () => {
  const localKeys = ["crack_shear_mpa","crack_normal_mpa","crack_steel_x_mpa","crack_steel_y_mpa"];
  const lines = [["model","method",...Object.keys(result[0].rows[0]),...localKeys]];
  for (const {model,rows} of result) {
    for (const row of rows) {
      const local = crackState(row, request.panel, model);
      lines.push([model, request.method, ...Object.values(row), ...localKeys.map(k => local?.[k])]);
    }
  }
  download("response.csv",lines.map(line=>line.join(",")).join("\r\n"),"text/csv");
};
$("json").onclick = () => download("analysis.json",JSON.stringify({request,result},null,2));
$("save").onclick = async () => {
  try {
    const panel=await backend.normalize(panelInput());
    download("panel.json",JSON.stringify(panel,null,2));
    $("status").textContent = "Saved material settings and spacing.";
  } catch(err) { notice(err.message); }
};
function readMeasurements(text) {
  const [header, ...rows] = text.trim().split(/\r?\n/);
  if (header.trim() !== "series,gamma_mm_m,shear_mpa") {
    throw Error("Expected CSV columns series,gamma_mm_m,shear_mpa.");
  }
  const points = [];
  for (const row of rows) {
    const [series, x, y, extra] = row.split(",");
    if (series !== "lab") continue;
    if (extra !== undefined || !x?.trim() || !y?.trim() || !Number.isFinite(+x) ||
        !Number.isFinite(+y) || +x < 0) throw Error("Invalid PV20 measurement.");
    points.push([+x, +y]);
  }
  if (!points.length) throw Error("No lab rows found in this CSV.");
  return points;
}

$("measure").onclick = () => {
  if (!measurements.length) return $("measureFile").click();
  measurements = [];
  $("measure").textContent = "Load PV20 CSV";
  draw();
};
$("measureFile").onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";
  try {
    measurements = readMeasurements(await file.text());
    $("measure").textContent = "Clear PV20 data";
    draw();
  } catch (error) { notice(error.message); }
};

$("open").onclick = () => $("file").click();
$("file").onchange = async () => {
  const file = $("file").files[0];
  if (!file) return;
  try {
    const body = JSON.parse(await file.text());
    if (body.request) {
      const r = body.request;
      if (!Object.hasOwn(modes,r.mode) || !["both","all","fields",...Object.keys(labels)].includes(r.model) ||
          !["newton","anderson","secant"].includes(r.method) ||
          ![r.vector,r.initial].every(v=>Array.isArray(v) && v.length===3 && v.every(Number.isFinite))) {
        throw Error("Invalid analysis settings.");
      }
    }
    const panel = await backend.normalize(body.request?.panel || body);
    loadPanel(panel,file.name);
    if (body.request) {
      const r = body.request;
      for (const key of ["mode","model","method","control","limit"]) $(key).value = r[key] ?? "";
      setMode();
      updateMethodInfo();
      vector("vector",r.vector,r.mode==="strain");
      vector("initial",r.initial);
    }
    dirty();
    $("form").requestSubmit();
  } catch(err) { notice(err.message); }
  $("file").value = "";
};
$("mode").onchange=setMode;
$("model").onchange=updateMethodInfo;
$("law").onchange=toggleEnergy;
$("form").oninput = e => {
  if (fields.some(f=>f.input===e.target) || e.target.id==="law") panelName="Custom panel";
  dirty();
};
$("form").addEventListener("invalid",e=>{
  const section=e.target.closest("details");
  if (section) section.open=true;
},true);
$("form").onsubmit = e => { e.preventDefault(); run(); };
$("view").onchange=drawDiagrams;
$("horizontal").onchange=draw;
$("metric").onchange=() => {
  const paired = {f1_mpa:"e1_mm_m", f2_mpa:"e2_mm_m"};
  $("horizontal").value = paired[$("metric").value] || "";
  draw();
};
$("peak").onclick=goPeak;
$("cursor").oninput = e => selectPoint(+e.target.value);
$("plot").onpointermove = e => {
  if (!plotRows) return;
  const bounds = $("plot").getBoundingClientRect();
  const px = e.clientX - bounds.left, py = e.clientY - bounds.top;
  const metric = $("metric").value;
  // Principal strain can reverse. Pick the nearest plotted point in two dimensions.
  let best = Infinity, target;
  for (const {rows} of result) {
    for (const point of rows) {
      const dy = xKey === abscissa ? 0 : yScale(point[metric]) - py;
      const distance = (xScale(point[xKey]) - px) ** 2 + dy ** 2;
      if (distance < best) {
        best = distance;
        target = point[abscissa];
      }
    }
  }
  selectPoint(plotRows.findIndex(row => row[abscissa] === target));
};
new ResizeObserver(draw).observe($("plot"));
async function reset() {
  $("form").reset();
  document.querySelectorAll("details").forEach(section=>section.open=false);
  initialPanel = await backend.example();
  loadPanel(initialPanel,"PV20");
  $("model").value="all";
  updateMethodInfo();
  setMode();
  vector("initial",[0,0,0]);
  revision++;
  await run();
}
$("reset").onclick=reset;
$("csv").disabled=$("json").disabled=true;
window.addEventListener("DOMContentLoaded", () => reset().catch(err => notice(err.message)));
