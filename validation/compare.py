"""Reproduce PV20 shear checkpoints and optionally export every difference."""

import argparse
import csv
from dataclasses import replace
from math import sqrt
from pathlib import Path
from statistics import mean

from membcheck import Panel, ResponseTrace, SolverOptions, full_response
from membcheck.inputs import read_panel
from membcheck.model import FIELD_MODELS
from membcheck.equilibrium import METHODS

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "local" / "pv20.csv"
PRESETS = ("mcft1987", "mcft2014")


def read_original(series: str) -> list[tuple[float, float]]:
    with REFERENCE.open(encoding="utf-8-sig") as file:
        points = [(float(x), float(y)) for name, x, y in csv.reader(file) if name == series]
    if not points:
        raise ValueError(f"No {series} samples in {REFERENCE}.")
    return points


def trace_on_original_grid(panel: Panel, original, method="newton", maximum_step=0.002) -> ResponseTrace:
    checkpoints = [strain / 1000 for strain, _ in original]
    return full_response(
        panel, (0, 0, 1), control="gxy", strain_limit=max(checkpoints),
        strain_checkpoints=checkpoints, max_points=2000, maximum_step=maximum_step,
        options=SolverOptions(max_iterations=400, method=method),
    )


def compare(model, method, *, lab=False, energy=None):
    panel = read_panel(HERE.parent / "examples" / "pv20.json", model)
    if energy is not None:
        panel = replace(panel, concrete=replace(panel.concrete, fracture_energy_n_mm=energy))
    original = read_original("lab" if lab else model)
    trace = trace_on_original_grid(panel, original, method, 0.00005 if lab else 0.002)
    at = {p.equilibrium.state.strain[2]: p.equilibrium for p in trace.points}
    if trace.stop_reason != "strain_limit":
        raise RuntimeError(f"{model} {method} stopped at {max(at)}. {trace.last_error}")
    rows = []
    for x, y in original:
        eq = at[x / 1000]
        predicted = eq.state.stress[2]
        rows.append((model, method, x, y, predicted, predicted - y, max(map(abs, eq.residual))))
    return trace, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--lab", action="store_true", help="Use measured PV20 samples")
    parser.add_argument("--energy", type=float, help="Switch to exponential tension in N/mm")
    args = parser.parse_args()
    if not REFERENCE.is_file():
        parser.error("Provide validation/local/pv20.csv as described in validation/README.md.")
    all_rows = []
    print("Model     Method       N      MAE     RMSE    Worst     Peak     Last   Updates  Restarts")
    models = PRESETS + FIELD_MODELS if args.lab and args.energy is None else PRESETS
    for model in models:
        for method in METHODS:
            trace, rows = compare(model, method, lab=args.lab, energy=args.energy)
            errors = [abs(row[5]) for row in rows]
            rms = sqrt(mean(v**2 for v in errors))
            peak = max(row[4] for row in rows)
            updates = sum(p.equilibrium.iterations for p in trace.points)
            restarts = [round(p.equilibrium.state.strain[2] * 1000, 6)
                        for p in trace.points if p.restarted]
            print(f"{model}  {method:9} {len(rows):4} {mean(errors):8.5f} {rms:8.5f} "
                  f"{max(errors):8.5f} {peak:8.5f} {rows[-1][4]:8.5f} {updates:9}  {restarts}")
            all_rows.extend(rows)
    if args.csv:
        with args.csv.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("model", "method", "gamma_mm_m", "reference_mpa", "predicted_mpa",
                             "difference_mpa", "residual_inf_mpa"))
            writer.writerows(all_rows)


if __name__ == "__main__":
    main()
