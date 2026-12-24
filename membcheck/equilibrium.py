"""Stress equilibrium and strain-controlled load tracing for one membrane."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, hypot
from typing import Literal

from .model import Matrix, Panel, State, Vector, ZERO, as_vector
from .linear import SingularMatrixError, solve_3x3


METHODS = ("newton", "anderson", "secant")


@dataclass(frozen=True)
class SolverOptions:
    absolute_tolerance: float = 1e-6  # MPa
    relative_tolerance: float = 1e-6
    max_iterations: int = 200
    method: Literal['newton', 'anderson', 'secant'] = 'newton'

    def __post_init__(self) -> None:
        if self.method not in METHODS:
            raise ValueError('Unknown equilibrium method.')
        if not (
            isfinite(self.absolute_tolerance)
            and self.absolute_tolerance > 0
            and isfinite(self.relative_tolerance)
            and self.relative_tolerance >= 0
            and type(self.max_iterations) is int
            and self.max_iterations > 0
        ):
            raise ValueError("Invalid equilibrium tolerances or iteration limit.")


class ConvergenceError(ArithmeticError):
    """The stress residual did not reach the requested tolerance."""

    def __init__(self, iterations: int, residual: Vector, reason: str) -> None:
        self.iterations = iterations
        self.residual = residual
        error = max(map(abs, residual))
        super().__init__(f"{reason} After {iterations} updates the residual is {error:.6g} MPa.")


@dataclass(frozen=True)
class Equilibrium:
    state: State
    target_stress: Vector
    residual: Vector  # Target minus calculated stress, in MPa.
    iterations: int


@dataclass(frozen=True)
class _Stage:
    """At fixed strain, the corresponding unknown is the load multiplier."""

    panel: Panel
    base: Vector
    direction: Vector
    control: int | None
    prescribed: Vector
    history: tuple[float, float]

    def evaluate(self, x: Vector, iteration: int) -> Equilibrium:
        strain = list(x)
        load = 0.0
        if self.control is not None:
            load = x[self.control]
            strain[self.control] = self.prescribed[self.control]
        state = self.panel.evaluate(strain, steel_plastic_strain=self.history)
        target = _add(self.base, self.direction, load)
        return Equilibrium(state, target, _add(target, state.stress, -1), iteration)

    def secant(self, state: State) -> Matrix:
        stiffness = self.panel.secant_stiffness(state)
        return tuple(
            tuple(-self.direction[i] if j == self.control else value
                  for j, value in enumerate(row))
            for i, row in enumerate(stiffness)
        )

    def tangent(self, x: Vector) -> Matrix:
        """Differentiate the resisting stress at fixed steel history."""
        columns = []
        for j in range(3):
            if j == self.control:
                columns.append(tuple(-v for v in self.direction))
                continue
            h = max(1e-9, abs(x[j]) * 1e-6)
            step = [0.0, 0.0, 0.0]
            step[j] = h
            plus = self.evaluate(_add(x, step), 0).state.stress
            minus = self.evaluate(_add(x, step, -1), 0).state.stress
            columns.append(tuple((a - b) / (2 * h) for a, b in zip(plus, minus)))
        return tuple(zip(*columns))


def _add(x: Vector, step: Sequence[float], scale: float = 1.0) -> Vector:
    return as_vector([x[i] + scale * step[i] for i in range(3)])


def _newton(stage: _Stage, x: Vector, current: Equilibrium) -> tuple[Vector, Equilibrium] | None:
    try:
        step = solve_3x3(stage.tangent(x), current.residual)
    except SingularMatrixError:
        return None
    # Backtrack across kinks in the constitutive laws.
    weight = 1.0
    for _ in range(9):
        candidate = _add(x, step, weight)
        trial = stage.evaluate(candidate, current.iterations + 1)
        if hypot(*trial.residual) < (1 - 1e-4 * weight) * hypot(*current.residual):
            return candidate, trial
        weight *= 0.5
    return None


def _mix(stage: _Stage, proposal: Vector, delta: Vector, previous) -> Vector:
    """Depth-one Anderson mixing of two damped secant proposals."""
    old_proposal, old_delta = previous
    # Express the load coordinate in strain units for the least squares fit.
    modulus = stage.panel.concrete.initial_modulus
    scaled = [1 / modulus if i == stage.control else 1.0 for i in range(3)]
    change = _add(delta, old_delta, -1)
    norm2 = sum((d * scale) ** 2 for d, scale in zip(change, scaled))
    if norm2 <= 1e-30:
        return proposal
    dot = sum(a * b * w * w for a, b, w in zip(change, delta, scaled))
    alpha = max(-5.0, min(5.0, dot / norm2))
    return _add(proposal, _add(old_proposal, proposal, -1), alpha)


def _equilibrate(
    panel: Panel,
    base: Vector,
    strain: Vector,
    options: SolverOptions,
    direction: Vector = ZERO,
    control: int | None = None,
    load: float = 0.0,
    *,
    steel_plastic_strain: tuple[float, float] = (0.0, 0.0),
) -> tuple[Equilibrium, float]:
    stage = _Stage(panel, base, direction, control, strain, steel_plastic_strain)
    x = tuple(load if i == control else strain[i] for i in range(3))
    current = stage.evaluate(x, 0)
    previous = None
    best = float("inf")
    last_gain = 0
    newton_active = options.method == "newton"
    while True:
        target = current.target_stress
        tolerance = options.absolute_tolerance + options.relative_tolerance * max(map(abs, target))
        if max(map(abs, current.residual)) <= tolerance:
            return current, x[control] if control is not None else 0.0
        iteration = current.iterations
        if iteration >= options.max_iterations:
            raise ConvergenceError(iteration, current.residual, "Iteration limit reached.")

        # A tangent can stall at a corner. During continuation let the driver
        # reduce the strain increment. For a single load resume secant updates.
        if newton_active:
            error = hypot(*current.residual)
            if error < best * 0.99:
                best, last_gain = error, iteration
            elif iteration - last_gain >= 10:
                if control is not None:
                    raise ConvergenceError(iteration, current.residual, "Newton stagnated.")
                newton_active = False

        trial = _newton(stage, x, current) if newton_active else None
        if trial is not None:
            x, current = trial
            continue

        try:
            correction = solve_3x3(stage.secant(current.state), current.residual)
        except SingularMatrixError as error:
            raise ConvergenceError(iteration, current.residual, str(error)) from error
        weight = 0.5 if iteration < 100 else 0.25
        delta = tuple(weight * value for value in correction)
        proposal = _add(x, delta)
        trial = stage.evaluate(proposal, iteration + 1)
        if options.method == "anderson" and previous is not None:
            mixed = _mix(stage, proposal, delta, previous)
            candidate = stage.evaluate(mixed, iteration + 1)
            if hypot(*candidate.residual) < min(hypot(*trial.residual), hypot(*current.residual)):
                x, current = mixed, candidate
            else:
                x, current = proposal, trial
        else:
            x, current = proposal, trial
        previous = proposal, delta


def solve_load(
    panel: Panel,
    stress: Sequence[float],
    *,
    initial_strain: Sequence[float] = ZERO,
    steel_plastic_strain: tuple[float, float] = (0.0, 0.0),
    options: SolverOptions = SolverOptions(),
) -> Equilibrium:
    """Find the strain state in equilibrium with prescribed stresses in MPa."""
    solution, _ = _equilibrate(
        panel, as_vector(stress), as_vector(initial_strain), options,
        steel_plastic_strain=steel_plastic_strain,
    )
    return solution


