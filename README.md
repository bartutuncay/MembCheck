# MembCheck

Compare the nonlinear response of one reinforced concrete membrane with MCFT 1987, MCFT 2014 and simplified CMM and CSFM panel models. All four curves, the interactive diagrams and the exports run in your browser.

**Open [docs/index.html](docs/index.html) in a browser after downloading it.** The file works offline. It contains the solver, the PV20 example and a downloadable copy of the browser source. You can load local PV20 measurements from CSV. No installation, server or network connection is needed. Computations run in a Web Worker.

**Inspiration.** Evan Bentz’s **Membrane-2000** inspired MembCheck’s panel workflow, linked response plots and point-by-point inspection. Its PV20 examples provided a numerical benchmark. We gratefully acknowledge that work alongside the engineering methods described below. [University of Toronto, Evan Bentz and Membrane-2000](https://civmin.utoronto.ca/wp-content/uploads/2023/10/CivMin-Self-Study-2023.pdf#page=99)

![PV20 response curves and peak stresses](docs/pv20.png)

[Equations and assumptions](METHODS.md) · [Validation](validation/README.md) · [MPL 2.0](LICENSE)

## GitHub Pages

Use this directory as the repository root. Review the [origin and scope](#origin-and-scope) before public deployment. The Pages build needs `docs/index.html` and `docs/.nojekyll`. Under **Settings → Pages**, choose **Deploy from a branch**, select **main** and **/docs**, and save. The page also works when hosted under a repository subpath. [GitHub Pages instructions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

## Compare a panel

1. The initial run applies pure shear to PV20. Select **Load PV20 CSV** to overlay your own [measurement file](validation/README.md#optional-local-data). Only the lab rows are plotted. The file stays on your device. The browser hides them for a different panel, loading path or plot. The legend and peak cards identify each model. The reported peak is the signed value of greatest magnitude on the sampled path.
2. Change the panel model or the numerical solver, adjust materials and loading, then select **Run analysis**. A gap and a dot mark an equilibrium restart. The simplified models use crack-level steel stress. MCFT uses average steel stress.
3. Choose principal tension or compression to pair the stress with its principal strain. Either axis can be changed. Hover or drag the slider to inspect the nearest accepted states by control strain. Panel views include schematic cracks, magnified deformation and Mohr circles of total strain or panel stress. The crack spacing drawn is schematic. Select **Mohr circle · concrete at crack** for the local stress reconstruction. An uncracked state has no crack circle.
4. **Export CSV** saves every accepted state. **Run JSON** saves inputs and results. **Open panel** accepts that JSON and reruns it, or opens a panel file. **Save panel** keeps just the material and spacing inputs, using the first selected model for a comparison.

The browser uses mm/m for strains, percent for steel ratios and GPa for steel modulus. The panel JSON and Python API use dimensionless strains and ratios, MPa for all stresses and moduli, and mm for lengths. For example, 1.8 mm/m becomes 0.0018 in JSON. Tension is positive. The third component is engineering shear. See [PV20 inputs](examples/pv20.json).

## Explore sensitivity and interaction

Run **Full response** and use the tabs above the chart. The selected study runs on the last solved panel. Rerun after editing inputs. Choose one of the active models in the study toolbar. **Plot CSV** exports the current study and **Response CSV** exports the underlying response curves.

- **Sensitivity** reruns the base case and two variations. Choose concrete strength, tensile strength, aggregate size, either yield strength, either reinforcement ratio or both crack spacings for a ±20% sweep. The initial X stress option instead shifts the base stress by ±0.10 f′c. Control strain, load direction and strain limit stay fixed. Overlapping curves can mean that a parameter is inactive, such as aggregate size in the simplified field models.
- **Interaction** shows the maximum sampled load along each of 25 proportional paths, choosing X or Y normal stress and shear. These paths replace the response loading and start at zero stress. The other normal stress stays zero. The negative shear branch reflects the positive branch by symmetry. Hollow circles show maxima at the strain limit. Orange crosses flag incomplete traces and leave a gap in the connecting line. A sampled envelope cannot establish a design capacity.
- **Concrete at crack** shows the local concrete stress circle with a dot at the crack face. The table gives crack shear and local bar stresses. See the [calculation notes and checks](validation/PLOTS.md) for the assumptions behind all three plots.

## Optional Python reference

The Python library and local server remain available for reproducibility with Python 3.10+. Running `python -m membcheck` opens the same interface with the Python backend. Both interfaces accept optional local measurement files. Use the command line for scripted analyses.

```sh
python -m membcheck --model mcft2014 --method newton full-response 0 0 1 --strain-limit 0.018
python -m membcheck --panel examples/pv20.json --method anderson one-load 0 0 2
python -m membcheck --energy 0.10 strain-state 0 0 0.001
```

The CLI prints JSON. A partial response includes the stop reason and returns exit status 1. You can install the optional console command with `python -m pip install .` and use `membcheck` in place of `python -m membcheck`.

```python
from membcheck import Concrete, Panel, Reinforcement, SolverOptions, full_response

panel = Panel(
    Concrete(strength_mpa=30, model="mcft2014"),
    Reinforcement(ratio=0.016),
    Reinforcement(ratio=0.008),
)
curve = full_response(panel, (0, 0, 1), options=SolverOptions(method="newton"))
print(curve.stop_reason, max(p.load_factor for p in curve.points))
```

## Models and methods

The [method derivations](METHODS.md) distinguish published equations from the preset rules for reversed steel strain and the 2014 compression-dependent tension ceiling. The [field model notes](validation/FIELDS.md) explain the simplified CMM and CSFM assumptions. Both are single, uniformly stressed membrane approximations with stabilized tension chords. Their results are intended for monotonic comparisons. There is no layered flexural section or spatial finite-element analysis.

- **Newton** uses a centered numerical tangent and backtracking. It falls back to damped secant updates at singular tangents or rejected steps. In a load solve it switches to secant on stagnation. During continuation it retries with smaller increments. [Line-search Newton background](https://petsc.org/release/manual/snes/)
- **Anderson** combines two consecutive secant proposals with a bounded least-squares coefficient. The mixed proposal must improve on both the current residual and the ordinary proposal. [Walker and Ni, 2011](https://epubs.siam.org/doi/10.1137/10078356X)
- **Secant** retains the damped reference iteration. Each method uses a pivoted three-variable linear solve, with the load multiplier replacing one strain during continuation. [Bentz, Chapters 3, 4 and 7](https://www.hadrianworks.com/uploads/1/2/6/7/126759793/thesis.pdf#page=100)
- **MCFT materials** use rotating principal directions, a major-crack transfer check, and one equivalent steel layer per direction with a yield plateau and elastic unloading. Accepted stages commit steel history. MCFT 1987 uses parabolic compression and MCFT 2014 uses Popovics compression with a compression-dependent tension limit.
- **Exponential softening** replaces the preset post-cracking tension curve when fracture energy is supplied. The uncapped law is `ft exp(−ft w / GF)`, with opening estimated as directional spacing times strain beyond cracking. The [exponential softening relation](https://manuals.dianafea.com/d104/Theory/Theoryse294.html) is adapted here to a rotating panel. The existing crack-transfer and compression limits still apply, so the final capped area may be smaller. The example 0.10 N/mm is illustrative.

A proportional path takes the form `initial stress + load factor × direction`. The strain limit bounds the change in the selected component. If the descending path jumps to a distant equilibrium, the driver reduces the step before trying the initial free strains, then additional [shear-control restart guesses](validation/PLOTS.md#post-peak-convergence). Every MCFT trial retains the last accepted steel history. The path can depend on step size, initial guess and branch selection.

## Browser development

Edit the numerical code in `browser/materials.js` and `browser/solver.js`, and the shared UI in `membcheck/`. The generated HTML bundles these sources and an offline **Download source** link. The ZIP contains everything needed to rebuild the page with Python 3.10+. Rebuild after changing the UI, browser solver, methods, license notices or build script.

```sh
python build_site.py
python -m validation.browser --csv browser-vs-python.csv
```

The comparison requires Node.js for development. It checks the solver embedded in the delivered page. Add `--chrome` with Playwright and Chrome installed to repeat it offline through the actual UI worker and exercise the chart controls. End users need only the HTML file.

## Reference checks and Python package

[PV20 results and limitations](validation/README.md) cover all 268 reference samples, ten measured points and the fracture-energy sensitivity run. Agreement with the legacy curves measures numerical compatibility. The 1987 model loses capacity earlier than the specimen. Use this research tool for single-panel studies. It has no bending, cyclic damage, anchorage failure or code safety checks.

```sh
python -m unittest discover -s tests -v
python -m validation.assumptions
python package.py
```

The sensitivity check varies the reversal rule and tension ceiling separately. [Point-by-point reference comparisons](validation/README.md#optional-local-data) require the optional local data. The last command builds `dist/MembCheck.pyz`. GitHub Actions runs the checks and builds an artifact on pushes and pull requests. The optional Python build and browser distribution are independent.

## Origin and scope

MembCheck extends a local Python reconstruction of selected Membrane-2000 behaviors, informed by published theory, chart exports and inspection of compiled routines in version 1.9.9. This included investigating steel unloading and the MCFT 2014 tension limit. The field models, numerical acceleration, optional tension law, JavaScript port, visualizations and packaging are separate additions. This repository contains no original executable or runtime DLLs. It is an independent project. See the [reference data notes](validation/README.md) for provenance.

## License

Original MembCheck source and documentation are available under the [Mozilla Public License 2.0](LICENSE) from version 0.4.0. See [NOTICE](NOTICE). Earlier MIT releases retain their original terms. The license does not cover Membrane-2000 or third-party data.

The [author’s site](https://www.hadrianworks.com/) offers free access to Membrane-2000. This does not establish redistribution rights. The current build excludes the raw benchmark series. Prior Git history may still contain exports. The project has no affiliation with or endorsement from the original authors.
