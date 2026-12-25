"""Stress equilibrium and strain-controlled load tracing for one membrane."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from math import isfinite
from typing import Literal

from .model import Panel, State, Vector, ZERO, as_vector
from .linear import SingularMatrixError, solve_3x3
from .equilibrium import ConvergenceError, Equilibrium, SolverOptions, _equilibrate, solve_load

Control = Literal["ex", "ey", "gxy"]
CONTROLS: tuple[Control, ...] = ("ex", "ey", "gxy")


@dataclass(frozen=True)
class ResponsePoint:
    load_factor: float
    equilibrium: Equilibrium
    restarted: bool = False


@dataclass(frozen=True)
class ResponseTrace:
    control: Control
    points: tuple[ResponsePoint, ...]
    stop_reason: Literal["strain_limit", "point_limit", "convergence"]
    last_error: str | None = None


def _restart_seeds(
    panel: Panel, initial: State, previous: State, index: int, target: float
) -> Iterator[Vector]:
    seed = list(initial.strain)
    seed[index] = target
    yield as_vector(seed)
    if index != 2:
        return

    # Probe both sides of the unloaded steel state at fixed shear strain.
    x, y = previous.steel_plastic_strain
    x -= panel.steel_x.initial_strain
    y -= panel.steel_y.initial_strain
    for offset in (0.0, -panel.concrete.peak_strain / 2, panel.concrete.cracking_strain / 4):
        if (x + offset, y + offset) != initial.strain[:2]:
            yield x + offset, y + offset, target


def full_response(
    panel: Panel,
    load_direction: Sequence[float],
    *,
    initial_stress: Sequence[float] = ZERO,
    control: Control | None = None,
    strain_limit: float = 0.02,
    initial_step: float = 0.00005,
    maximum_step: float = 0.0001,
    minimum_step: float = 1e-8,
    max_points: int = 1000,
    options: SolverOptions = SolverOptions(),
    strain_checkpoints: Sequence[float] = (),
) -> ResponseTrace:
    """Trace stress = initial_stress + load_factor × load_direction.

    Step one strain component by up to strain_limit from the initial solution.
    Retain the last converged point and retry smaller steps when a stage fails.
    After the peak, retry exhausted steps from alternative strain seeds.
    Checkpoints are nonnegative strain changes which the trace must land on.
    """
    if not (
        all(isfinite(value) for value in (strain_limit, initial_step, minimum_step, maximum_step))
        and strain_limit > 0
        and 0 < minimum_step <= initial_step <= maximum_step
        and type(max_points) is int
        and max_points >= 2
    ):
        raise ValueError("Invalid continuation step, strain limit, or point limit.")
    if any(not isfinite(value) or not 0 <= value <= strain_limit for value in strain_checkpoints):
        raise ValueError("Strain checkpoints must be between zero and the strain limit.")

    if control is not None and control not in CONTROLS:
        raise ValueError(f"Unknown control strain {control!r}.")
    direction = as_vector(load_direction)
    scale = max(map(abs, direction))
    if scale == 0:
        raise ValueError("The load direction must have a nonzero component.")
    direction = as_vector([value / scale for value in direction])
    base = as_vector(initial_stress)
    initial = solve_load(panel, base, options=options)
    stiffness = panel.secant_stiffness(initial.state)
    try:
        strain_direction = solve_3x3(stiffness, direction)
    except SingularMatrixError as error:
        raise ConvergenceError(
            0, initial.residual, "The initial stiffness cannot determine a continuation direction."
        ) from error
    index = (
        CONTROLS.index(control)
        if control is not None
        else max((2, 0, 1), key=lambda i: abs(strain_direction[i]))
    )
    if strain_direction[index] == 0:
        raise ValueError("The chosen control strain has zero initial response to the load direction.")

    sign = 1.0 if strain_direction[index] > 0 else -1.0
    start = initial.state.strain[index]
    points = [ResponsePoint(0.0, initial)]
    progress = load = 0.0
    step = min(initial_step, strain_limit)
    checkpoints = iter(sorted({value for value in strain_checkpoints if value > 0}))
    next_checkpoint = next(checkpoints, strain_limit)
    peak_load = load
    while progress < strain_limit and len(points) < max_points:
        next_progress = min(progress + step, next_checkpoint)
        previous = points[-1].equilibrium.state
        trial = list(previous.strain)
        trial[index] = start + sign * next_progress
        restarted = False
        try:
            equilibrium, next_load = _equilibrate(
                panel, base, as_vector(trial), options, direction, index, load,
                steel_plastic_strain=previous.steel_plastic_strain,
            )
            # Near a fold even a tiny increment may find a distant root.
            # Refine locally before permitting an explicit branch restart.
            if load < peak_load:
                free_jump = max(abs(equilibrium.state.strain[i] - previous.strain[i])
                                for i in range(3) if i != index)
                radius = max(4 * (next_progress - progress), panel.concrete.peak_strain / 4)
                if free_jump > radius:
                    raise ConvergenceError(equilibrium.iterations, equilibrium.residual,
                                           "Large change in free strain on descending path.")
        except ConvergenceError as error:
            step *= 0.5
            if step >= minimum_step and progress + step > progress:
                continue
            if load >= peak_load:
                return ResponseTrace(CONTROLS[index], tuple(points), "convergence", str(error))
            # A descending branch can end while another equilibrium still exists
            # at the same controlled strain. Keep the committed steel history.
            for seed in _restart_seeds(panel, initial.state, previous, index, trial[index]):
                try:
                    equilibrium, next_load = _equilibrate(
                        panel, base, seed, options, direction, index,
                        steel_plastic_strain=previous.steel_plastic_strain,
                    )
                    break
                except ConvergenceError as retry:
                    last_failure = str(retry)
            else:
                return ResponseTrace(
                    CONTROLS[index], tuple(points), "convergence",
                    f"{error} All restart seeds failed. {last_failure}",
                )
            restarted = True
            step = initial_step

        progress, load = next_progress, next_load
        peak_load = max(peak_load, load)
        points.append(ResponsePoint(load / scale, equilibrium, restarted))
        if progress == next_checkpoint:
            next_checkpoint = next(checkpoints, strain_limit)
        if equilibrium.iterations < 35:
            step = min(step * 1.25, maximum_step)

    reason = "strain_limit" if progress >= strain_limit else "point_limit"
    return ResponseTrace(CONTROLS[index], tuple(points), reason)


def quadratic_through(x: float, points: Sequence[tuple[float, float]]) -> float:
    """Interpolate a plot from three points with distinct x coordinates."""
    if len(points) != 3 or not all(isfinite(v) for point in points for v in point):
        raise ValueError("Quadratic interpolation requires three finite points.")
    if not isfinite(x) or len({xi for xi, _ in points}) != 3:
        raise ValueError("The evaluation coordinate must be finite and the points distinct.")
    origin = points[0][0]
    scale = max(abs(xi - origin) for xi, _ in points)
    coordinates = [(xi - origin) / scale for xi, _ in points]
    matrix = tuple((value * value, value, 1.0) for value in coordinates)
    a, b, c = solve_3x3(matrix, as_vector([yi for _, yi in points]))
    value = (x - origin) / scale
    return (a * value + b) * value + c
