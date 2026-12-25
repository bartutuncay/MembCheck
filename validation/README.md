# PV20 validation

See [the four-model comparison and offline browser verification](FIELDS.md) for the new results.

See [the plot checks](PLOTS.md) for sensitivity, interaction and stress at the crack.

## Optional local data

The public build, ordinary solver tests and assumption checks work without chart exports. Run `python -m unittest discover -s tests -v` and `python -m validation.assumptions`. Two tests that specifically compare against third-party series are skipped when the optional file is absent. The browser comparison still exercises the default panel, load cases and restarts.

To repeat the external comparisons, place an authorized copy of the fixture at `validation/local/pv20.csv`. This directory is ignored by Git. Use UTF-8, comma separators, a header of `series,gamma_mm_m,shear_mpa` and one row per observation. Use `lab`, `mcft1987` or `mcft2014` in the first column. Within each series keep nondecreasing engineering shear strain in mm/m, with shear stress in MPa. Full benchmark tests expect the original 10, 92 and 176 observations respectively.

**Load PV20 CSV** in the browser reads only `lab` rows from this format. A file with just the header and lab rows is sufficient for the overlay. Use **Clear PV20 data** to remove it. No measurement is uploaded, saved in the panel or used in the solver.

## Saved reference curves

The local fixture contains the numeric shear coordinates from previously saved PV20 chart exports of Membrane-2000 1.9.9 ROSE. Series mcft1987 and mcft2014 are calculated curves (line type 0). The lab series is the ten-point experimental overlay (line type −1), included once. The raw chart files and original Windows program stay outside this project. Inputs are in [pv20.json](../examples/pv20.json). The 62 mm bond parameter is an estimate. Both steel moduli are 200 GPa.

Run from the project root with Python 3.10 or newer.

```sh
python -m validation.compare --csv pv20.csv
python -m validation.compare --lab --csv lab.csv
python -m validation.compare --lab --energy 0.10 --csv lab-energy.csv
```

The driver imposes zero normal stresses and increasing engineering shear strain. It solves at every reported strain without interpolation. Up to 400 iterations per stage and extra substeps are allowed. Input and reference precision are limited by the chart export. CSV differences are prediction minus reference. The comparison uses stored data and requires no Windows application. These results were obtained with the optional fixture present.

### Reproduction of the original program

All three methods completed every checkpoint. Errors below are in MPa. MAE is the mean absolute error and RMSE is the root mean square error. Updates sum iterations in accepted stages, including intermediate steps. These counts exclude rejected stages, line searches and tangent evaluations. They do not measure runtime.

| Preset | Method | Points | MAE | RMSE | Worst absolute error | Updates |
|---|---|---:|---:|---:|---:|---:|
| 1987 | Newton | 92/92 | 0.00662 | 0.02305 | 0.21180 | 207 |
| 1987 | Anderson | 92/92 | 0.00662 | 0.02305 | 0.21180 | 1,879 |
| 1987 | Secant | 92/92 | 0.00662 | 0.02305 | 0.21179 | 16,276 |
| 2014 | Newton | 176/176 | 0.00934 | 0.02182 | 0.13085 | 260 |
| 2014 | Anderson | 176/176 | 0.00934 | 0.02182 | 0.13085 | 2,162 |
| 2014 | Secant | 176/176 | 0.00934 | 0.02182 | 0.13085 | 3,430 |

At each common strain the largest difference between solvers was 0.000021 MPa or less. The largest equilibrium residual component was below 0.000006 MPa. The largest differences from the reference were at first cracking, at 0.138 and 0.148 mm/m respectively. The rounded reference input and the treatment of crack initiation limit that agreement.

| Preset | Peak strain (mm/m) | Reference peak | Newton peak | Final strain (mm/m) | Reference final | Newton final |
|---|---:|---:|---:|---:|---:|---:|
| 1987 | 8.982 | 4.421 | 4.41506 | 10.672 | 0.281 | 0.28117 |
| 2014 | 5.516 | 4.280 | 4.27620 | 16.812 | 3.099 | 3.09938 |

The 1987 path admits multiple equilibria. Near the fold, an unrestricted Newton step found a different state with 0.242 MPa shear and positive y strain. On a descending path the solver now retries a step if the free strains move more than the larger of four times the control increment and one quarter of the concrete peak strain. This heuristic keeps a distant solution from silently replacing the current branch. After exhausting step reductions the driver explicitly restarts. All methods switched between the 10.619 and 10.672 mm/m reference samples. The exact original switch strain is unknown.

The reference run retains the earlier reconstruction’s adaptive upper step bound of 2 mm/m with mandatory reference checkpoints. The browser defaults to 0.10 mm/m maximum increments without those checkpoints. Different increments change the committed steel history and where a peak is sampled. In independent runs to 18 mm/m, halving the maximum step to 0.05 changed the Newton peaks by less than 0.0001 MPa, with one 1987 restart near 10.645 mm/m and no 2014 restart.

### Measured shear stresses

A separate solve enforced just the ten lab strains, with maximum step 0.05 mm/m. These measurements were included in the same program and come from the same specimen used to investigate the reconstruction. They are a limited check of physical accuracy. There is no independent multi-specimen validation.

| Model | MAE (MPa) | RMSE (MPa) | Predicted shear at 11.507 mm/m (MPa) |
|---|---:|---:|---:|
| 1987 | 0.789 | 1.341 | 0.274 |
| 2014 | 0.314 | 0.371 | 3.776 |
| 1987 with exponential tension | 1.087 | 1.533 | 0.002 |
| 2014 with exponential tension | 0.655 | 0.736 | 3.706 |

The measured maximum was 4.261 MPa at 7.145 mm/m. The last measured value was still 4.187 MPa. This makes early collapse the largest limitation of the 1987 prediction. The 2014 model was closer across the sampled strains. Exponential tension at 0.10 N/mm increased the errors for both presets. It is an uncalibrated sensitivity option. A separate numerical integration checks that the uncapped traction law dissipates the specified energy at two crack spacings.

The regression tests check the reference point counts, mean and maximum errors, solver agreement, branch restarts, step refinement, steel history, signed shear symmetry, prescribed loads and input conversions. Run `python -m unittest discover -s tests -v`.
