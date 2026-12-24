"""Run a membrane analysis and print its results as JSON."""

import argparse
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

from .model import MODELS
from .inputs import read_panel, panel_from_dict, example
from .equilibrium import METHODS, SolverOptions
from .solver import CONTROLS, full_response, solve_load


def main() -> int:
    if len(sys.argv) == 1 or sys.argv[1] == "web":
        from .web import serve
        return serve(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__, epilog="Run with no arguments for the browser interface.")
    parser.add_argument("--method", choices=METHODS, default="newton")
    parser.add_argument("--energy", type=float, help="Exponential softening energy in N/mm")
    parser.add_argument("--panel", type=Path, help="Panel JSON file (default PV20)")
    parser.add_argument("--model", choices=MODELS, help="Override the model")
    commands = parser.add_subparsers(dest="command", required=True)

    strains = commands.add_parser("strain-state", help="Evaluate stresses from known strains")
    strains.add_argument("strain", nargs=3, type=float, metavar="STRAIN", help="ex ey gxy")

    loads = commands.add_parser("one-load", help="Find strains for known stresses")
    loads.add_argument("stress", nargs=3, type=float, metavar="MPA", help="fx fy vxy")

    response = commands.add_parser("full-response", help="Trace a proportional load path")
    response.add_argument("direction", nargs=3, type=float, metavar="MPA", help="dfx dfy dvxy")
    response.add_argument("--initial-stress", nargs=3, type=float, default=(0.0, 0.0, 0.0))
    response.add_argument("--control", choices=CONTROLS)
    response.add_argument("--strain-limit", type=float, default=0.02)

    args = parser.parse_args()
    exit_code = 0
    try:
        panel = (read_panel(args.panel, args.model) if args.panel
                 else panel_from_dict(example(), args.model))
        if args.energy is not None:
            concrete = replace(panel.concrete, fracture_energy_n_mm=args.energy)
            panel = replace(panel, concrete=concrete)
        options = SolverOptions(method=args.method)
        if args.command == "strain-state":
            result = panel.evaluate(args.strain)
        elif args.command == "one-load":
            result = solve_load(panel, args.stress, options=options)
        else:
            result = full_response(
                panel,
                args.direction,
                initial_stress=args.initial_stress,
                control=args.control,
                strain_limit=args.strain_limit, options=options,
            )
            exit_code = int(result.stop_reason != "strain_limit")
        print(json.dumps(asdict(result), indent=2, allow_nan=False))
    except (ArithmeticError, KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"membcheck: {error}\n")
    return exit_code


def launch() -> None:
    """Propagate the exit status when running from a zip application."""
    raise SystemExit(main())


if __name__ == "__main__":
    launch()
