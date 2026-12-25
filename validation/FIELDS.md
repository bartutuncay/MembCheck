# Four-model panel comparison

These are reduced, monotonic material models for one uniformly reinforced membrane. All use the same equilibrium and continuation driver. The two field models are new implementations in both Python and JavaScript. No full CMM or CSFM code was found in the earlier project.

## Assumptions and scope

- Both field models align compression with the principal shortening direction. At the crack, positive principal concrete stress is zero. Tension stiffening enters through steel stress at the crack. The model assumes stabilized cracks in both reinforcement directions and uses each gross reinforcement ratio as its effective ratio.
- The mean-to-local steel stress offset on the elastic branch is `0.5 λ fct (1−ρ)/ρ`. This follows from a linear stress drop between a crack and the midpoint of a tension chord. The implementation bounds the offset by the gross uncracked composite stiffness at small strains and caps the steel stress at yield. It uses the input tensile strength, or `0.3 fc^(2/3)` MPa by default. Steel compression follows the bare bar law. Both field models use monotonic envelopes, with no hardening or permanent-strain history. [CSFM tension chord derivation, Section 3.3.4](https://assets-us-01.kc-usercontent.com/1ca05609-4ad1-009e-bc40-2e1230b16a75/6c92a773-5e8a-4fde-b250-abcb708257b0/CSFM%20book%202020.pdf#page=26)
- **CMM panel** uses a rotating, stress-free crack. For the tensile axis with direction cosines c and s, the maximum diagonal spacing is approximated by `1 / (|c|/sx + |s|/sy)`. The input spacings serve as uniaxial maxima. The mean diagonal spacing is 0.67 times this value. Project it onto each reinforcement axis and divide by the uniaxial maximum to obtain the two λ values. Compression follows a descending parabola with strength `min(fc, fc^(2/3)/(0.4 + 30 ε1))` for positive transverse strain. [ETH Zürich, rotating crack model and spacing, slides 54–57](https://concrete.ethz.ch/assets/asc/slides/asc_25-in_plane_loading-membrane_elements-load_deformation_behaviour-as2025.pdf#page=54) and [compression softening](https://concrete.ethz.ch/assets/asc/slides/asc_23-in_plane_loading-walls_and_beams-compatibility_deformation_capacity-as2025.pdf#page=5)
- **CSFM panel** uses independent tension chords with λ = 0.67 and a parabolic compression law followed by a plateau. The strength factor is `min(1, (30/fc)^(1/3))`. For a positive transverse strain the implementation applies a further factor `1/(1.2 + 55 ε1)`. This is a simplified shear reduction without the 0.65 ceiling. It is an explicit approximation to the continuous reduction used in a full compatible stress field analysis. The panel has no mesh, load introduction, reinforcement detailing, anchorage or numerical effective-area calculation. [CSFM assumptions and concrete response, Sections 3.2–3.3](https://assets-us-01.kc-usercontent.com/1ca05609-4ad1-009e-bc40-2e1230b16a75/6c92a773-5e8a-4fde-b250-abcb708257b0/CSFM%20book%202020.pdf#page=23) and [ETH Zürich, compression reduction, slides 24–25](https://concrete.ethz.ch/assets/asc/autography/asc_26-in_plane_loading-numerical_modelling_auto.pdf#page=24)
- Crack width in both field models is a visualization estimate, mean diagonal spacing times positive principal strain. The MCFT shear-transfer limit is inactive. The field models assume perfect steel plasticity and adequate reinforcement for stabilized cracking. Low reinforcement, partly cracked regions, cyclic loads and post-collapse results need particular caution. A restart can lead to a mathematically equilibrated state with zero residual capacity.

## PV20 results

The measured maximum is 4.261 MPa at 7.145 mm/m, with 4.187 MPa at the final 11.507 mm/m reading. The first two numerical columns below use the default Newton trace to 18 mm/m. The errors and final measured-strain column come from a separate run landing directly on the ten lab samples. The maximum in the default trace can lie beyond the observed strain range.

| Model | Peak shear (MPa) | Peak strain (mm/m) | MAE (MPa) | RMSE (MPa) | At 11.507 mm/m (MPa) |
|---|---:|---:|---:|---:|---:|
| MCFT 1987 | 4.416 | 8.788 | 0.789 | 1.341 | 0.274 |
| MCFT 2014 | 4.277 | 5.688 | 0.314 | 0.371 | 3.776 |
| CMM panel | 4.354 | 11.188 | 0.748 | 0.841 | 4.347 |
| CSFM panel | 4.486 | 12.388 | 0.786 | 0.869 | 4.461 |

MCFT 2014 has the smallest mean error for this specimen. The simplified field models underestimate the initial stiffness. Their peak strengths alone give an incomplete picture. The 1987 and CMM restarts occur near 10.645 and 12.164 mm/m respectively. Only the first lies within the lab sample range.

## Browser verification

Run `python -m validation.browser --chrome --csv browser.csv` from the repository root with Node.js, Playwright and Chrome available. The same command without `--chrome` uses Node.js to check the embedded solver. With the optional data, run `python -m validation.compare --lab --csv lab.csv` to compare all four models to measured data.

A clean build without reference exports checked 3,542 accepted states in Chrome. With the [optional local data](README.md#optional-local-data), an offline Chrome run matched 4,414 accepted Python states. It covered the four default traces with all three solvers, both MCFT reference grids with all three solvers, four post-peak Y interaction paths, negative shear, mixed loading with initial stress, compression, prescribed strains and a custom exponential law. The comparison checked every exported numerical field within 0.000001 in its displayed units, and exact point counts, control choices, stop reasons, restart flags and iteration counts. Maximum absolute shear difference was 1.24 × 10⁻⁹ MPa. The stress fields satisfy the independent pure shear check `τ² = (ρx σsx)(ρy σsy)` within the equilibrium tolerance.

This establishes consistency between the two implementations. The same approximation can occur in both. One specimen does not establish general experimental validity or equivalence to any complete third-party implementation.
