# Plot calculations and verification

Membrane-2000 inspired the choice of sensitivity cases, interaction diagrams and Mohr circles. MembCheck calculates them from its own panel models. The checks below establish numerical consistency and equilibrium. They do not establish identical native plot algorithms or general experimental accuracy.

## Sensitivity

The base case fixes the control selected for the original run. Each variation starts with a fresh copy of the input and no inherited plastic history. Reinforcement area changes are modeled as changes in ratio at constant gross area. The spacing sweep scales both directions together. For automatic concrete tensile strength, the direct tensile-strength sweep first evaluates the formula for the chosen model and then sets explicit low and high strengths. Changing concrete compressive strength also changes any properties derived from it.

The chart uses shear stress for a path containing shear and the dominant applied normal component otherwise. It preserves breaks at branch restarts. In the PV20 MCFT 2014 strength sweep the browser and Python agreed within 2 × 10⁻¹² MPa on 549 stress samples, including the base case. All nine selectors were exercised in offline Chrome.

## Axial stress and shear

For each axis, angles from 0° to 180° in 7.5° steps give a proportional stress direction with components `−cos(angle)` along the chosen axis and `sin(angle)` in shear. The second normal stress is zero. The pure axial endpoints advance axial strain. Interior rays advance engineering shear strain. The study uses the selected solver, materials and strain limit, starting at zero applied stress. It chooses the largest positive load factor among the accepted states. Reflected points use the shear symmetry of the orthogonal panel, without a second solve.

The CSV records the angle and status of each ray. A maximum at the last sample is marked **at limit**. With a plateau, the first sample at the maximum may occur earlier. A solver stop gives an incomplete trace, even if the sampled maximum occurs before the stop. Such points are omitted from connecting segments. Rays with no positive solution have blank coordinates.

### Post-peak convergence

Four PV20 Y paths previously stopped after the maximum. Near a turning point, halving the shear increment down to the minimum step did not recover a nearby equilibrium. Restarting from the initial normal strains also stalled. The initial guess was particularly poor at 142.5°, where the Y steel had accumulated about 15.75 mm/m of plastic strain.

To check for a fold, I held each last accepted steel history fixed and solved with X strain as control over ±0.01 mm/m around the stalled state. The nearby shear strain turned back in all four cases. The local maxima were 6.796326, 7.166946, 16.821669 and 7.057662 mm/m in the table order below. Each was below the next requested shear strain, even with the equilibrium tolerance tightened to 10⁻¹⁰ MPa for this diagnostic.

On an exhausted descending step, the solver first retries the initial free strains. For shear control it can then try normal strains corresponding to unloaded steel, followed by shifts in both directions of −½ the peak compression strain magnitude or +¼ the cracking strain. These shifts are numerical guesses. Every trial uses the same prescribed shear strain, load direction and committed history. The first equilibrium satisfying the existing tolerance is marked as a restart. This is a discontinuous branch change. It does not establish dynamic stability or a unique physical collapse path.

| Y path | Peak shear (MPa) | Restart strain (mm/m) | Shear before → after (MPa) |
|---|---:|---:|---:|
| MCFT 1987, 45° | 7.07938 | 6.79634 | 2.41179 → 0.32519 |
| MCFT 1987, 52.5° | 6.73724 | 7.16696 | 3.81838 → 0.31951 |
| MCFT 1987, 142.5° | 1.75559 | 16.82168 | 0.81603 → 0.13088 |
| CMM, 52.5° | 6.86721 | 7.05767 | 4.24777 → 0.68732 |

With Newton, all 200 PV20 paths across both axes and four models reached 18 mm/m. Peak coordinates were unchanged from the previous run. Chrome and Python agreed within 8 × 10⁻¹² MPa on both peak coordinates and within 2.04 × 10⁻⁹ MPa in shear across 36,995 states. Repeat with `python -m validation.browser --interaction --chrome --csv interaction.csv`. Reducing the Python maximum step from 0.10 to 0.05 and 0.025 mm/m preserved one restart on each of the four paths. Their peaks changed by less than 0.0006 MPa and restart strains by less than 0.0008 mm/m.

The 90° rays can also be compared with the saved Membrane-2000 pure-shear curves. The default interaction grid gives peaks of 4.41592 and 4.27694 MPa for MCFT 1987 and 2014. The original exports peak at 4.421 and 4.280 MPa. The [checkpoint comparison](README.md) uses a different grid. No original oblique-load exports were available for these checks. CMM is a separate approximation. These are discretely sampled responses with no design factors.

## Concrete stress at an open crack

The direction of maximum principal strain is the crack normal `n = (c,s)`. The tangent is `m = (−s,c)`. For MCFT, let dx and dy denote the increases in steel stress times reinforcement ratio. The zero normal traction condition is

```text
dx c² + dy s² = f₁
vci = (dx − dy) c s
```

MembCheck selects the smallest absolute shear consistent with the steel yield reserves. It first tries equal transfers of f₁. If one layer lacks reserve, it takes that layer to yield and balances the remainder with the other. For a normal parallel to one axis, only that axis needs transfer. This reconstruction is an assumption where multiple admissible stress distributions exist. See [Sadeghian and Vecchio on MCFT equilibrium](https://carleton.ca/sadeghian/wp-content/uploads/The-Modified-Compression-Field-Theory-Then-and-Now.pdf#page=10).

The local concrete tensor is the total panel tensor minus the two diagonal reinforcement contributions at the crack. The field models already use crack-level steel values, so no extra transfer is applied. The circle shows principal values of that tensor, with the crack-face point at `(nᵀσn, mᵀσn)`. No circle is computed when crack width is zero. The response CSV includes normal traction, signed crack shear and local steel stresses.

The offline check covered 737 open-crack states on the default four PV20 curves. Normal traction was below 2 × 10⁻¹⁵ MPa in magnitude. Steel stresses and shear transfer stayed within their limits to rounding precision. Repeat the browser checks with `python -m validation.browser --chrome` after installing Node.js, Playwright and Chrome.
