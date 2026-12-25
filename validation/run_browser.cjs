// Run exactly the engine embedded in the distributed page.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {pathToFileURL} = require("node:url");
const file = path.join(__dirname, "../docs/index.html");

async function checkCharts(page) {
  await page.setViewportSize({width: 390, height: 844});
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await page.setViewportSize({width: 1280, height: 900});
  assert.equal(await page.title(), "MembCheck");
  assert.equal(await page.locator("header svg").count(), 0);
  const points = page.locator("#plot title");
  assert.equal(await points.count(), 0);
  await page.setInputFiles("#measureFile", {
    name: "sample.csv", mimeType: "text/csv",
    buffer: Buffer.from("series,gamma_mm_m,shear_mpa\nlab,1,2\nlab,2,3\nmcft2014,1,2")
  });
  await page.getByText("Clear PV20 data", {exact:true}).waitFor();
  assert.equal(await points.count(), 2);
  await page.click("#measure");
  assert.equal(await points.count(), 0);
  const metrics = await page.locator("#metric option").evaluateAll(items => items.map(item => item.value));
  for (const metric of metrics) {
    await page.selectOption("#metric", metric);
    assert.equal(await page.locator("#plot path").count(), 4);
    if (metric === "f1_mpa" || metric === "f2_mpa") {
      const axis = metric === "f1_mpa" ? "e1_mm_m" : "e2_mm_m";
      assert.equal(await page.inputValue("#horizontal"), axis);
    }
    await page.locator("#plot").hover();
    await page.click("#peak");
  }
  await page.selectOption("#metric", "vxy_mpa");
  for (const view of ["shape", "stress", "strain", "crack", "panel"]) {
    await page.selectOption("#view", view);
    assert.equal(await page.locator("#diagrams svg").count(), 4);
  }
}

async function checkStudies(page) {
  const open = await page.evaluate(() => {
    let count = 0;
    for (const {model, rows} of result) {
      for (const row of rows) {
        const state = crackState(row, request.panel, model);
        if (row.crack_mm === 0 && state === null) continue;
        if (Math.abs(state.crack_normal_mpa) > 1e-8 ||
            Math.abs(state.crack_shear_mpa) > row.shear_limit_mpa + 1e-8 ||
            state.crack_steel_x_mpa > request.panel.steel_x.yield_mpa + 1e-8 ||
            state.crack_steel_y_mpa > request.panel.steel_y.yield_mpa + 1e-8) {
          throw Error("Crack stress limits failed for " + model);
        }
        count++;
      }
    }
    return count;
  });
  assert.ok(open > 700);
  await page.click("#sensitivityTab");
  const parameters = await page.locator("#parameter option").evaluateAll(items => items.map(item => item.value));
  assert.equal(parameters.length, 9);
  for (const parameter of parameters) {
    await page.selectOption("#parameter", parameter);
    await page.locator("#studyOutput").waitFor();
    assert.equal(await page.locator("#studyPlot path").count(), 3);
  }
  await page.click("#interactionTab");
  for (const axis of ["x", "y"]) {
    await page.selectOption("#studyAxis", axis);
    await page.locator("#studyOutput").waitFor();
    assert.equal(await page.locator("#studyPlot circle").count(), 51);
    const positive = await page.locator("#studyPlot circle").nth(12).getAttribute("cy");
    const negative = await page.locator("#studyPlot circle").nth(37).getAttribute("cy");
    assert.ok(+positive < +negative);
    await page.setViewportSize({width: 390, height: 844});
    assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  }
  await page.click("#responseTab");
  assert.equal(await page.locator("#plot path").count(), 4);
}

async function run(cases) {
  if (!process.argv.includes("--chrome")) {
    const html = fs.readFileSync(file, "utf8");
    const source = html.split('<script id="engine">')[1].split("</script>")[0];
    const engine = vm.runInNewContext(source + "\nMembCheck");
    return cases.map(({input, options}) => engine.analyze(input, options));
  }

  const {chromium} = require("playwright");
  const browser = await chromium.launch({channel:"chrome", headless:true});
  try {
    const page = await browser.newPage();
    await page.context().setOffline(true);
    await page.goto(pathToFileURL(file).href);
    await page.getByText("Analysis complete", {exact:true}).waitFor();
    await checkCharts(page);
    await checkStudies(page);
    return await page.evaluate(async tests => {
      const outputs = [];
      for (const {input, options} of tests) {
        // Use the actual UI worker unless the test imposes extra checkpoints.
        outputs.push(options ? MembCheck.analyze(input, options) : await backend.analyze(input));
      }
      return outputs;
    }, cases);
  } finally {
    await browser.close();
  }
}

run(JSON.parse(fs.readFileSync(0, "utf8")))
  .then(data => process.stdout.write(JSON.stringify(data)))
  .catch(error => { console.error(error); process.exitCode = 1; });
