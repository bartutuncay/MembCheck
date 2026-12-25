"""Constitutive laws for an orthogonally reinforced concrete membrane.

Tension is positive. Stresses are in MPa, lengths in mm, and strains are
dimensionless. The third strain component is engineering shear strain.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import atan2, cos, exp, hypot, isfinite, sin, sqrt
from typing import Literal

Vector = tuple[float, float, float]
Matrix = tuple[Vector, Vector, Vector]
ZERO: Vector = (0.0, 0.0, 0.0)
ConcreteModel = Literal["mcft1987", "mcft2014", "cmm", "csfm"]
FIELD_MODELS = ("cmm", "csfm")
MODELS = ("mcft1987", "mcft2014", *FIELD_MODELS)


def as_vector(values: Sequence[float]) -> Vector:
    if len(values) != 3 or not all(isfinite(value) for value in values):
        raise ValueError("Expected three finite components in x, y, xy order.")
    return float(values[0]), float(values[1]), float(values[2])


@dataclass(frozen=True)
class Concrete:
    strength_mpa: float = 30.0
    model: ConcreteModel = "mcft1987"
    peak_strain: float = 0.002
    tensile_strength_mpa: float | None = None
    aggregate_mm: float = 19.0
    bond_parameter_mm: float = 100.0
    free_strain: float = 0.0  # Isotropic shrinkage or thermal strain.
    fracture_energy_n_mm: float | None = None  # Optional exponential tension law.

    def __post_init__(self) -> None:
        energy = self.fracture_energy_n_mm
        if energy is not None and (not isfinite(energy) or energy <= 0):
            raise ValueError("Fracture energy must be positive in N/mm.")
        if self.model not in MODELS:
            raise ValueError(f"Unknown concrete model {self.model!r}.")
        for name in ("strength_mpa", "peak_strain", "bond_parameter_mm"):
            value = getattr(self, name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite.")
        if not isfinite(self.aggregate_mm) or self.aggregate_mm < 0:
            raise ValueError("aggregate_mm must be nonnegative and finite.")
        if not isfinite(self.free_strain):
            raise ValueError("free_strain must be finite.")
        if self.tensile_strength_mpa is not None and (
            not isfinite(self.tensile_strength_mpa) or self.tensile_strength_mpa <= 0
        ):
            raise ValueError("tensile_strength_mpa must be positive and finite.")

    @property
    def cracking_stress(self) -> float:
        if self.tensile_strength_mpa is not None:
            return self.tensile_strength_mpa
        if self.model in FIELD_MODELS:
            return 0.3 * self.strength_mpa ** (2 / 3)
        if self.model == "mcft1987":
            return 0.3321819 * sqrt(self.strength_mpa)
        return min(0.15 * self.strength_mpa, 1.4 * (1 + 0.01 * self.strength_mpa))

    @property
    def initial_modulus(self) -> float:
        if self.model != "mcft2014":
            return 2 * self.strength_mpa / self.peak_strain
        shape = max(1.1, 0.8 + self.strength_mpa / 17)
        return self.strength_mpa * shape / ((shape - 1) * self.peak_strain)

    @property
    def cracking_strain(self) -> float:
        return self.cracking_stress / self.initial_modulus

    def softened_compressive_strength(self, tensile_strain: float) -> float:
        fc = self.strength_mpa
        transverse = max(0.0, tensile_strain)
        if self.model == "cmm":
            return min(fc, fc ** (2 / 3) / (0.4 + 30 * transverse))
        if self.model == "csfm":
            # Uniform field approximation. Use the cracked shear reduction
            # without a 0.65 ceiling, and full strength in biaxial compression.
            eta = min(1.0, (30 / fc) ** (1 / 3))
            reduction = 1 / (1.2 + 55 * transverse) if transverse > 0 else 1.0
            return fc * eta * reduction
        coefficient = 170.0
        if self.model == "mcft2014":
            coefficient = max(coefficient, 3 * self.strength_mpa)
        return self.strength_mpa / max(1.0, 0.8 + coefficient * tensile_strain)

    def tension_limit(
        self, tensile_strain: float, compressive_strain: float, compressive_stress: float
    ) -> float:
        """Limit 2014 concrete tension as the transverse compression approaches crushing."""
        if self.model != "mcft2014" or compressive_strain >= 0:
            return float("inf")
        if -compressive_strain > self.peak_strain:
            return 0.05 * self.cracking_stress
        # Compatibility limit in METHODS.md. The denominator includes 1 Pa.
        peak = self.softened_compressive_strength(tensile_strain) + 1e-6
        factor = max(0.05, min(1.0, 1.05 + compressive_stress / peak))
        return factor * self.cracking_stress

    def principal_stress(
        self, strain: float, transverse_strain: float, *, spacing_mm: float | None = None
    ) -> float:
        """Compute base concrete stress before the crack equilibrium check."""
        if strain >= 0:
            if self.model in FIELD_MODELS:
                return 0.0
            if strain <= self.cracking_strain:
                return self.initial_modulus * strain
            if self.fracture_energy_n_mm is not None:
                if spacing_mm is None or not isfinite(spacing_mm) or spacing_mm <= 0:
                    raise ValueError("Exponential softening requires a positive crack spacing.")
                opening = spacing_mm * (strain - self.cracking_strain)
                ft = self.cracking_stress
                return ft * exp(-ft * opening / self.fracture_energy_n_mm)
            coefficient = 500.0 if self.model == "mcft1987" else 3.6 * self.bond_parameter_mm
            return self.cracking_stress / (1 + sqrt(coefficient * strain))

        softened_strength = self.softened_compressive_strength(transverse_strain)
        ratio = -strain / self.peak_strain
        if self.model == "csfm":
            ratio = min(1.0, ratio)
        if self.model != "mcft2014":
            return -softened_strength * max(0.0, ratio * (2 - ratio))

        # Popovics with the high-strength descending-branch correction.
        shape = max(1.1, 0.8 + softened_strength / 17)
        descending = max(1.0, 0.67 + softened_strength / 62) if ratio > 1 else 1.0
        return -softened_strength * shape * ratio / (shape - 1 + ratio ** (shape * descending))


@dataclass(frozen=True)
class Reinforcement:
    """Equivalent steel in one direction, with a symmetric yield plateau."""

    ratio: float
    yield_mpa: float = 450.0
    modulus_mpa: float = 200_000.0
    initial_strain: float = 0.0  # Positive for initial tensile prestress.

    def __post_init__(self) -> None:
        if not isfinite(self.ratio) or not 0 <= self.ratio < 1:
            raise ValueError("The reinforcement ratio must be between 0 and 1.")
        if not isfinite(self.yield_mpa) or self.yield_mpa <= 0:
            raise ValueError("yield_mpa must be positive and finite.")
        if not isfinite(self.modulus_mpa) or self.modulus_mpa <= 0:
            raise ValueError("modulus_mpa must be positive and finite.")
        if not isfinite(self.initial_strain):
            raise ValueError("initial_strain must be finite.")

    def stress(self, membrane_strain: float, *, plastic_strain: float = 0.0) -> float:
        """Evaluate the bar with the permanent strain from its last accepted state."""
        strain = membrane_strain + self.initial_strain
        backbone = max(-self.yield_mpa, min(self.yield_mpa, self.modulus_mpa * strain))
        unloading = self.modulus_mpa * (strain - plastic_strain)
        # On reversal the preset also bounds stress by the current strain envelope.
        stress = min(backbone, unloading) if backbone > 0 else max(backbone, unloading)
        return max(-self.yield_mpa, min(self.yield_mpa, stress))


def chord_stress(bar: Reinforcement, strain: float, concrete: Concrete, spacing_ratio: float) -> float:
    """Crack stress from mean strain for a monotonic, perfectly plastic tension chord."""
    e = strain + bar.initial_strain
    if e <= 0 or bar.ratio == 0:
        return bar.stress(strain)
    concrete_to_steel = (1 - bar.ratio) / bar.ratio
    transfer = 0.5 * spacing_ratio * concrete.cracking_stress * concrete_to_steel
    uncracked = concrete.initial_modulus * concrete_to_steel * e
    return min(bar.yield_mpa, bar.modulus_mpa * e + min(transfer, uncracked))


@dataclass(frozen=True)
class State:
    strain: Vector
    stress: Vector
    principal_strain: tuple[float, float]
    principal_concrete_stress: tuple[float, float]
    principal_angle_rad: float  # Major principal direction measured from x.
    steel_stress: tuple[float, float]
    crack_width_mm: float
    crack_shear_limit_mpa: float
    steel_plastic_strain: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True)
class Panel:
    concrete: Concrete
    steel_x: Reinforcement
    steel_y: Reinforcement
    crack_spacing_x_mm: float = 150.0
    crack_spacing_y_mm: float = 150.0

    def __post_init__(self) -> None:
        if not all(
            isfinite(spacing) and spacing > 0
            for spacing in (self.crack_spacing_x_mm, self.crack_spacing_y_mm)
        ):
            raise ValueError("Crack spacings must be positive and finite.")

    def evaluate(
        self, strain: Sequence[float], *, steel_plastic_strain: tuple[float, float] = (0.0, 0.0)
    ) -> State:
        """Evaluate a trial state with optional committed steel strain history."""
        ex, ey, gxy = as_vector(strain)
        plastic_x, plastic_y = steel_plastic_strain
        if not all(isfinite(value) for value in steel_plastic_strain):
            raise ValueError("Steel plastic strains must be finite.")
        mean = (ex + ey) / 2 - self.concrete.free_strain
        radius = hypot(ex - ey, gxy) / 2
        e1, e2 = mean + radius, mean - radius
        angle = 0.5 * atan2(gxy, ex - ey)
        c, s = cos(angle), sin(angle)

        spacing = 1 / (abs(c) / self.crack_spacing_x_mm + abs(s) / self.crack_spacing_y_mm)
        transverse = 1 / (abs(s) / self.crack_spacing_x_mm + abs(c) / self.crack_spacing_y_mm)
        field = self.concrete.model in FIELD_MODELS
        if field:
            # CMM projects a common diagonal spacing onto both bar axes.
            # The CSFM approximation treats each bar direction independently.
            rx = ry = 0.67
            if self.concrete.model == "cmm":
                rx *= spacing / (max(abs(c), 1e-12) * self.crack_spacing_x_mm)
                ry *= spacing / (max(abs(s), 1e-12) * self.crack_spacing_y_mm)
            sx = chord_stress(self.steel_x, ex, self.concrete, rx)
            sy = chord_stress(self.steel_y, ey, self.concrete, ry)
        else:
            sx = self.steel_x.stress(ex, plastic_strain=plastic_x)
            sy = self.steel_y.stress(ey, plastic_strain=plastic_y)
        f1 = self.concrete.principal_stress(e1, e2, spacing_mm=spacing)
        f2 = self.concrete.principal_stress(e2, e1, spacing_mm=transverse)
        f1 = min(f1, self.concrete.tension_limit(e1, e2, f2))
        width = shear_limit = 0.0
        if field:
            width = 0.67 * spacing * max(0.0, e1)
        elif e1 > self.concrete.cracking_strain:
            width = spacing * (e1 - self.concrete.cracking_strain)
            shear_limit = 0.18 * sqrt(self.concrete.strength_mpa) / (
                0.31 + 24 * width / (self.concrete.aggregate_mm + 16)
            )
            reserve_x = self.steel_x.ratio * (self.steel_x.yield_mpa - sx)
            reserve_y = self.steel_y.ratio * (self.steel_y.yield_mpa - sy)
            f1 = min(f1, _crack_tension_limit(abs(c), abs(s), reserve_x, reserve_y, shear_limit))

        concrete_x = f1 * c * c + f2 * s * s
        concrete_y = f1 * s * s + f2 * c * c
        stress = (
            concrete_x + self.steel_x.ratio * sx,
            concrete_y + self.steel_y.ratio * sy,
            (f1 - f2) * c * s,
        )
        next_steel_plastic_strain = (0.0, 0.0) if field else (
            ex + self.steel_x.initial_strain - sx / self.steel_x.modulus_mpa,
            ey + self.steel_y.initial_strain - sy / self.steel_y.modulus_mpa,
        )
        return State(
            (ex, ey, gxy), stress, (e1, e2), (f1, f2), angle, (sx, sy),
            width, shear_limit, next_steel_plastic_strain,
        )

    def secant_stiffness(self, state: State) -> Matrix:
        """Rotate the concrete secant stiffness and add axial steel stiffness."""
        ex, ey, _ = state.strain
        e1, e2 = state.principal_strain
        f1, f2 = state.principal_concrete_stress
        ec = self.concrete.initial_modulus
        e1_modulus = _secant(f1, e1, ec)
        e2_modulus = _secant(f2, e2, ec)
        # Regularize the concrete shear secant with 1 Pa.
        regularization = 1e-6
        shear_modulus = (
            e1_modulus * e2_modulus / (e1_modulus + e2_modulus + regularization)
            + regularization
        )
        sx, sy = state.steel_stress
        steel_x = self.steel_x.ratio * _secant(
            sx, ex + self.steel_x.initial_strain, self.steel_x.modulus_mpa
        )
        steel_y = self.steel_y.ratio * _secant(
            sy, ey + self.steel_y.initial_strain, self.steel_y.modulus_mpa
        )
        c, s = cos(state.principal_angle_rad), sin(state.principal_angle_rad)
        cc, ss, cs = c * c, s * s, c * s
        transform = ((cc, ss, cs), (ss, cc, -cs), (-2 * cs, 2 * cs, cc - ss))
        moduli = (e1_modulus, e2_modulus, shear_modulus)
        steel = (steel_x, steel_y, 0.0)
        return tuple(
            tuple(
                sum(moduli[k] * transform[k][i] * transform[k][j] for k in range(3))
                + (steel[i] if i == j else 0.0)
                for j in range(3)
            )
            for i in range(3)
        )


def _secant(stress: float, strain: float, initial_modulus: float) -> float:
    return initial_modulus if abs(strain) <= 1e-10 else stress / strain


def _crack_tension_limit(
    c: float, s: float, reserve_x: float, reserve_y: float, shear_limit: float
) -> float:
    """Limit principal tension so the crack can transfer it into the steel."""
    if s <= 1e-12:
        return reserve_x
    if c <= 1e-12:
        return reserve_y
    biaxial_limit = reserve_x * c * c + reserve_y * s * s
    shear_for_biaxial_yield = abs(reserve_x - reserve_y) * c * s
    usable_shear = min(shear_limit, shear_for_biaxial_yield)
    return min(
        biaxial_limit,
        reserve_x + usable_shear * s / c,
        reserve_y + usable_shear * c / s,
    )
