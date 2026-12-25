import unittest
from dataclasses import replace
from pathlib import Path

from validation.compare import REFERENCE, read_original, trace_on_original_grid
from membcheck import (
    Concrete,
    ConvergenceError,
    Panel,
    Reinforcement,
    SolverOptions,
    full_response,
    quadratic_through,
    solve_load,
)
from membcheck.inputs import read_panel
from membcheck.solver import SingularMatrixError, solve_3x3


class LinearSolverTests(unittest.TestCase):
    def test_row_pivoting_and_back_substitution(self):
        matrix = ((0.0, 2.0, 1.0), (1.0, -2.0, -3.0), (4.0, -7.0, 1.0))
        result = solve_3x3(matrix, (7.0, -12.0, -7.0))
        for actual, expected in zip(result, (1.0, 2.0, 3.0)):
            self.assertAlmostEqual(actual, expected)

    def test_singular_system(self):
        with self.assertRaises(SingularMatrixError):
            solve_3x3(((1, 2, 3), (2, 4, 6), (0, 1, 0)), (1, 2, 3))

    def test_quadratic_interpolation_at_small_strain_coordinates(self):
        self.assertAlmostEqual(quadratic_through(2e-5, [(0, 1), (1e-5, 4), (3e-5, 16)]), 9)
        with self.assertRaises(ValueError):
            quadratic_through(0, [(0, 1), (0, 2), (1, 3)])


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.panel = Panel(Concrete(), Reinforcement(0.016), Reinforcement(0.008))

    def test_engineering_shear_has_half_the_uniaxial_modulus_at_small_strain(self):
        gxy = 1e-8
        state = self.panel.evaluate((0, 0, gxy))
        self.assertAlmostEqual(state.principal_strain[0], gxy / 2)
        linear_stress = self.panel.concrete.initial_modulus * gxy / 2
        self.assertAlmostEqual(state.stress[2], linear_stress, delta=1e-6 * linear_stress)
        self.assertEqual(state.crack_width_mm, 0)

    def test_crack_check_limits_unreinforced_tension(self):
        plain = replace(self.panel, steel_x=Reinforcement(0))
        state = plain.evaluate((0.001, 0, 0))
        self.assertGreater(state.crack_width_mm, 0)
        self.assertEqual(state.stress[0], 0)

    def test_opposite_shear_reverses_shear_stress(self):
        positive = self.panel.evaluate((0.0003, 0.0005, 0.001)).stress
        negative = self.panel.evaluate((0.0003, 0.0005, -0.001)).stress
        self.assertEqual(positive[:2], negative[:2])
        self.assertAlmostEqual(positive[2], -negative[2])

    def test_prescribed_load_recovers_a_known_cracked_strain_state(self):
        expected = (0.0003, 0.0004, 0.001)
        target = self.panel.evaluate(expected).stress
        options = SolverOptions(absolute_tolerance=1e-8, relative_tolerance=1e-8)
        result = solve_load(self.panel, target, options=options)
        for actual, strain in zip(result.state.strain, expected):
            self.assertAlmostEqual(actual, strain, places=8)
        self.assertLess(max(map(abs, result.residual)), 1e-7)

    def test_steel_unloading_carries_permanent_strain_and_can_reverse(self):
        panel = replace(self.panel, steel_x=Reinforcement(0.016, yield_mpa=300))
        yielded = panel.evaluate((0.004, 0, 0))
        self.assertAlmostEqual(yielded.steel_plastic_strain[0], 0.0025)
        unloaded = panel.evaluate((0.003, 0, 0), steel_plastic_strain=yielded.steel_plastic_strain)
        self.assertAlmostEqual(unloaded.steel_stress[0], 100)
        self.assertAlmostEqual(unloaded.steel_plastic_strain[0], 0.0025)
        self.assertEqual(panel.evaluate((0.003, 0, 0)).steel_stress[0], 300)
        reversed_state = panel.evaluate(
            (-0.0002, 0, 0), steel_plastic_strain=unloaded.steel_plastic_strain
        )
        self.assertAlmostEqual(reversed_state.steel_stress[0], -40)
        self.assertAlmostEqual(reversed_state.steel_plastic_strain[0], 0)

    def test_mcft2014_caps_tension_at_native_peak_and_after_crushing(self):
        config = Path(__file__).resolve().parents[1] / "examples" / "pv20.json"
        panel = read_panel(config, "mcft2014")
        state = panel.evaluate((0.001459, 0.003125, 0.005516))
        self.assertAlmostEqual(state.principal_concrete_stress[0], 0.555, delta=0.003)
        concrete = panel.concrete
        self.assertAlmostEqual(concrete.tension_limit(0.008, -0.003, -8), 0.05 * concrete.cracking_stress)

    def test_impossible_load_raises_instead_of_returning_the_last_iterate(self):
        with self.assertRaises(ConvergenceError):
            solve_load(self.panel, (100, 0, 0))

    def test_full_response_follows_a_negative_mixed_load_direction(self):
        base = (-0.15, -0.08, 0.0)
        direction = (0.10, -0.08, -2.0)
        trace = full_response(self.panel, direction, initial_stress=base, strain_limit=0.001)
        self.assertEqual(trace.control, "gxy")
        self.assertEqual(trace.stop_reason, "strain_limit")
        self.assertAlmostEqual(trace.points[-1].equilibrium.state.strain[2], -0.001)
        for point in trace.points:
            expected = [start + point.load_factor * step for start, step in zip(base, direction)]
            for actual, target in zip(point.equilibrium.state.stress, expected):
                self.assertAlmostEqual(actual, target, places=5)

    @unittest.skipUnless(REFERENCE.is_file(), "Optional PV20 chart exports unavailable")
    def test_pv20_example_matches_the_native_endpoints_for_both_models(self):
        root = Path(__file__).resolve().parents[1]
        config = root / "examples" / "pv20.json"
        for model, end_stress in (("mcft1987", 0.281), ("mcft2014", 3.099)):
            with self.subTest(model=model):
                panel = read_panel(config, model)
                native = read_original(model)
                trace = trace_on_original_grid(panel, native)
                self.assertEqual(trace.stop_reason, "strain_limit")
                values = {p.equilibrium.state.strain[2]: p.equilibrium.state for p in trace.points}
                self.assertTrue(all(gamma / 1000 in values for gamma, _ in native))
                terminal = trace.points[-1].equilibrium.state
                self.assertAlmostEqual(terminal.stress[2], end_stress, delta=0.001)
                restarts = [p.equilibrium.state.strain[2] * 1000 for p in trace.points if p.restarted]
                if model == "mcft1987":
                    self.assertEqual(len(restarts), 1)
                    self.assertTrue(native[-2][0] < restarts[0] < native[-1][0])
                    self.assertEqual(terminal.principal_concrete_stress[1], 0)
                    self.assertTrue(all(stress < 0 for stress in terminal.steel_stress))
                else:
                    self.assertEqual(restarts, [])

    def test_full_response_lands_on_every_requested_strain(self):
        checkpoints = (0.000017, 0.000109, 0.000313)
        trace = full_response(
            self.panel, (0, 0, 1), strain_limit=0.0005, strain_checkpoints=checkpoints
        )
        self.assertEqual(trace.stop_reason, "strain_limit")
        sampled = {point.equilibrium.state.strain[2] for point in trace.points}
        self.assertTrue(set(checkpoints).issubset(sampled))


if __name__ == "__main__":
    unittest.main()
