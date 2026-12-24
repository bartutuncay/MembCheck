"""Compare every accepted state in the published HTML with the Python reference."""

import argparse
import csv
import json
from pathlib import Path
import subprocess

from build_site import build, PAGE
from membcheck.equilibrium import METHODS
from membcheck.inputs import example, panel_from_dict
from membcheck.web import analyze, sample
from .compare import PRESETS, read_original, trace_on_original_grid


def cases():
    base = dict(panel=example(), mode="response", vector=[0, 0, 1], initial=[0, 0, 0],
                control=None, model="all", limit=18, method="newton")
    for method in METHODS:
        yield dict(name="default", input=dict(base, method=method))
        for model in PRESETS:
            grid = [x / 1000 for x, _ in read_original(model)]
            yield dict(name="checkpoints",
                       input=dict(base, model=model, method=method, control="gxy", limit=max(grid)*1000),
                       options=dict(iterations=400, points=2000, maximumStep=0.002, checkpoints=grid))
        yield dict(name="load", input=dict(base, method=method, mode="stress", vector=[0, 0, -2]))

    yield dict(name="mixed", input=dict(base, initial=[-0.15, -0.08, 0], limit=1,
                                         vector=[0.10, -0.08, -2], control="gxy"))
    yield dict(name="axial", input=dict(base, vector=[-1, 0, 0], limit=1, control="ex"))
    yield dict(name="strain", input=dict(base, mode="strain", vector=[0.3, 0.4, -1]))
    panel = example()
    panel["concrete"].update(fracture_energy_n_mm=0.1, strength_mpa=27, tensile_strength_mpa=1.8)
    panel["steel_y"].update(ratio=0.014, yield_mpa=430)
    yield dict(name="energy", input=dict(base, panel=panel, model="both", limit=5))


def reference(case):
    request = case["input"]
    if case["name"] != "checkpoints":
        return analyze(request)["results"]
    model = request["model"]
    panel = panel_from_dict(request["panel"], model)
    trace = trace_on_original_grid(panel, read_original(model), request["method"])
    rows = [sample(p.equilibrium.state, p.equilibrium, p.load_factor, p.restarted)
            for p in trace.points]
    return [dict(model=model, rows=rows, stop=trace.stop_reason, control=trace.control)]


def compare_rows(case, expected, actual):
    key = (case["name"], expected["model"], case["input"]["method"])
    for attr in ("model", "stop", "control"):
        if expected[attr] != actual[attr]:
            raise AssertionError((key, attr, expected[attr], actual[attr]))
    if expected["stop"] not in ("complete", "strain_limit"):
        raise AssertionError((key, expected["stop"]))
    py, js = expected["rows"], actual["rows"]
    if len(py) != len(js):
        raise AssertionError((key, "point count", len(py), len(js)))
    worst = {}
    for i, (a, b) in enumerate(zip(py, js, strict=True)):
        if a.keys() != b.keys():
            raise AssertionError((key, "fields differ"))
        for field, value in a.items():
            if field in ("iterations", "restart") or value is None:
                if value != b[field]:
                    raise AssertionError((key, i, field, value, b[field]))
            else:
                delta = abs(value - b[field])
                worst[field] = max(worst.get(field, 0), delta)
        yield (*key, i, a["gxy_mm_m"], a["vxy_mpa"], b["vxy_mpa"],
               b["vxy_mpa"] - a["vxy_mpa"], a["restart"])
    print(*key, len(py), "max shear error %.3g" % worst["vxy_mpa"],
          "largest difference", max(worst, key=worst.get), "%.3g" % max(worst.values()))
    for field, delta in worst.items():
        if delta > 1e-6:
            raise AssertionError((key, field, delta))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", action="store_true", help="Use local Playwright and Chrome offline")
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    if build() != PAGE.read_text(encoding="utf8"):
        raise SystemExit("Rebuild docs/index.html with python build_site.py.")
    tests = list(cases())
    cmd = ["node", str(Path(__file__).with_name("run_browser.cjs"))]
    if args.chrome:
        cmd.append("--chrome")
    results = json.loads(subprocess.check_output(cmd, input=json.dumps(tests).encode()))
    rows = []
    for case, actual in zip(tests, results, strict=True):
        for py, js in zip(reference(case), actual["results"], strict=True):
            rows.extend(compare_rows(case, py, js))
    if args.csv:
        with args.csv.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("case", "model", "method", "stage", "gamma_mm_m", "python_shear_mpa",
                             "browser_shear_mpa", "difference_mpa", "restart"))
            writer.writerows(rows)
    print(f"{len(rows)} states passed. Maximum shear difference {max(abs(r[-2]) for r in rows):.3g} MPa.")


if __name__ == "__main__":
    main()
