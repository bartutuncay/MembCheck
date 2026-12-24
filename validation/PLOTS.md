# Plot calculations and verification

Membrane-2000 inspired the choice of sensitivity cases, interaction diagrams and Mohr circles. MembCheck calculates them from its own panel models. The checks below establish numerical consistency and equilibrium. They do not establish identical native plot algorithms or general experimental accuracy.

## Sensitivity

The base case fixes the control selected for the original run. Each variation starts with a fresh copy of the input and no inherited plastic history. Reinforcement area changes are modeled as changes in ratio at constant gross area. The spacing sweep scales both directions together. For automatic concrete tensile strength, the direct tensile-strength sweep first evaluates the formula for the chosen model and then sets explicit low and high strengths. Changing concrete compressive strength also changes any properties derived from it.

The chart uses shear stress for a path containing shear and the dominant applied normal component otherwise. It preserves breaks at branch restarts. In the PV20 MCFT 2014 strength sweep the browser and Python agreed within 2 × 10⁻¹² MPa on 549 stress samples, including the base case. All nine selectors were exercised in offline Chrome.

## Axial stress and shear

For each axis, angles from 0° to 180° in 7.5° steps give a proportional stress direction with components `−cos(angle)` along the chosen axis and `sin(angle)` in shear. The second normal stress is zero. The pure axial endpoints advance axial strain. Interior rays advance engineering shear strain. The study uses the selected solver, materials and strain limit, starting at zero applied stress. It chooses the largest positive load factor among the accepted states. Reflected points use the shear symmetry of the orthogonal panel, without a second solve.

The CSV records the angle and status of each ray. A maximum at the last sample is marked **at limit**. With a plateau, the first sample at the maximum may occur earlier. A solver stop gives an incomplete trace, even if the sampled maximum occurs before the stop. Such points are omitted from connecting segments. Rays with no positive solution have blank coordinates.

With Newton and an 18 mm/m limit, all 200 positive-branch PV20 samples across both axes and all four models matched separately run Python traces within 8 × 10⁻¹² MPa in each coordinate. Four Y-direction traces stopped before the strain limit on the descending branch. MCFT 1987 stopped at 45°, 52.5° and 142.5° and CMM at 52.5°. The other 196 paths reached their strain limit. These are discretely sampled responses with no design factors.

## Concrete stress at an open crack

The direction of maximum principal strain is the crack normal `n = (c,s)`. The tangent is `m = (−s,c)`. For MCFT, let dx and dy denote the increases in steel stress times reinforcement ratio. The zero normal traction condition is

```text
dx c² + dy s² = f₁
vci = (dx − dy) c s
```

MembCheck selects the smallest absolute shear consistent with the steel yield reserves. It first tries equal transfers of f₁. If one layer lacks reserve, it takes that layer to yield and balances the remainder with the other. For a normal parallel to one axis, only that axis needs transfer. This reconstruction is an assumption where multiple admissible stress distributions exist. See [Sadeghian and Vecchio on MCFT equilibrium](https://carleton.ca/sadeghian/wp-content/uploads/The-Modified-Compression-Field-Theory-Then-and-Now.pdf#page=10).

The local concrete tensor is the total panel tensor minus the two diagonal reinforcement contributions at the crack. The field models already use crack-level steel values, so no extra transfer is applied. The circle shows principal values of that tensor, with the crack-face point at `(nᵀσn, mᵀσn)`. No circle is computed when crack width is zero. The response CSV includes normal traction, signed crack shear and local steel stresses.

The offline check covered 737 open-crack states on the default four PV20 curves. Normal traction was below 2 × 10⁻¹⁵ MPa in magnitude. Steel stresses and shear transfer stayed within their limits to rounding precision. Repeat the browser checks with `python -m validation.browser --chrome` after installing Node.js, Playwright and Chrome.
