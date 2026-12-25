"""Regression, independent energy integration and browser API checks."""

import math
from statistics import mean
import unittest

from membcheck import Concrete, SolverOptions, full_response, solve_load
from membcheck.equilibrium import METHODS
from membcheck.inputs import example, panel_from_dict
from membcheck.web import analyze
from validation.compare import REFERENCE, compare, PRESETS


class Methods(unittest.TestCase):
    @unittest.skipUnless(REFERENCE.is_file(), "Optional PV20 chart exports unavailable")
    def test_all_methods_at_every_original_strain(self):
        for model, count, max_mae in (("mcft1987", 92, 0.007), ("mcft2014", 176, 0.010)):
            curves = []
            for method in METHODS:
                with self.subTest(method=method, model=model):
                    trace, rows = compare(model, method)
                    self.assertEqual(len(rows), count)
                    self.assertLess(mean(abs(row[5]) for row in rows), max_mae)
                    self.assertLess(max(row[6] for row in rows), 6e-6)
                    self.assertLess(max(abs(row[5]) for row in rows), 0.22)
                    self.assertEqual(sum(p.restarted for p in trace.points), int(model == "mcft1987"))
                    curves.append([row[4] for row in rows])
            for values in zip(*curves, strict=True):
                self.assertLess(max(values) - min(values), 0.00005)

    def test_recover_symmetric_cracked_shear(self):
        for method in METHODS:
            for model in PRESETS:
                panel = panel_from_dict(example(), model)
                options = SolverOptions(method=method)
                pos = solve_load(panel, (0, 0, 2), options=options)
                neg = solve_load(panel, (0, 0, -2), options=options)
                self.assertGreater(pos.state.crack_width_mm, 0)
                self.assertAlmostEqual(pos.state.strain[2], -neg.state.strain[2], places=8)
                self.assertLess(max(map(abs, pos.residual)), 3e-6)

    def test_step_refinement_keeps_peak_and_branch(self):
        for model in PRESETS:
            panel = panel_from_dict(example(), model)
            peaks = []
            for step in (0.00010, 0.00005):
                trace = full_response(panel, (0, 0, 1), strain_limit=0.018, maximum_step=step)
                self.assertEqual(trace.stop_reason, "strain_limit")
                peaks.append(max(p.load_factor for p in trace.points))
                self.assertEqual(sum(p.restarted for p in trace.points), int(model == "mcft1987"))
            self.assertAlmostEqual(*peaks, delta=0.001)

    def test_post_peak_y_interaction_restarts(self):
        # Peak and restart stresses are regression values, not measurements.
        for model, degrees, peak, after in (
            ("mcft1987", 45, 7.07938, 0.32519),
            ("mcft1987", 52.5, 6.73724, 0.31951),
            ("mcft1987", 142.5, 1.75559, 0.13088),
            ("cmm", 52.5, 6.86721, 0.68732),
        ):
            with self.subTest(model=model, degrees=degrees):
                panel = panel_from_dict(example(), model)
                angle = math.radians(degrees)
                direction = (0, -math.cos(angle), math.sin(angle))
                trace = full_response(panel, direction, control="gxy", strain_limit=0.018)
                self.assertEqual(trace.stop_reason, "strain_limit", trace.last_error)
                self.assertEqual(trace.points[-1].equilibrium.state.strain[2], 0.018)
                shear = [p.equilibrium.state.stress[2] for p in trace.points]
                self.assertAlmostEqual(max(shear), peak, delta=1e-4)
                restart, = [i for i, p in enumerate(trace.points) if p.restarted]
                self.assertGreater(restart, shear.index(max(shear)))
                self.assertAlmostEqual(shear[restart], after, delta=1e-4)
                for point in trace.points:
                    target = [point.load_factor * v for v in direction]
                    tolerance = 1e-6 * (1 + max(map(abs, target)))
                    for actual, expected in zip(point.equilibrium.state.stress, target):
                        self.assertAlmostEqual(actual, expected, delta=tolerance)

    def test_invalid_solver_and_maximum_step(self):
        with self.assertRaises(ValueError):
            SolverOptions(method="unknown")
        with self.assertRaises(ValueError):
            full_response(panel_from_dict(example()), (0, 0, 1), maximum_step=-1)


class Softening(unittest.TestCase):
    def test_area_under_uncapped_traction_law(self):
        concrete = Concrete(fracture_energy_n_mm=0.12)
        for length in (50, 175):
            width_step = 0.0001
            area = 0.0
            for i in range(12000):
                opening = (i + 0.5) * width_step
                strain = concrete.cracking_strain + opening / length
                area += concrete.principal_stress(strain, 0, spacing_mm=length) * width_step
            self.assertAlmostEqual(area, 0.12, delta=1e-7)

    def test_law_replaces_preset_before_caps(self):
        for model in PRESETS:
            config = example()
            config["concrete"]["fracture_energy_n_mm"] = 0.1
            panel = panel_from_dict(config, model)
            state = panel.evaluate((0.00035, 0, 0))
            ft = panel.concrete.cracking_stress
            expected = ft * math.exp(-ft * state.crack_width_mm / 0.1)
            self.assertAlmostEqual(state.principal_concrete_stress[0], expected)

    def test_energy_input_limits(self):
        for energy in (0, -0.01, math.inf, math.nan):
            with self.assertRaises(ValueError):
                Concrete(fracture_energy_n_mm=energy)


class BrowserAPI(unittest.TestCase):
    def setUp(self):
        self.case = dict(mode="response", vector=[0, 0, 1], method="newton", model="both",
                         panel=example(), limit=18, initial=[0, 0, 0], control=None)

    def test_default_run(self):
        results = analyze(self.case)["results"]
        self.assertEqual(len(results), 2)
        for result in results:
            self.assertEqual(result["stop"], "strain_limit")
            self.assertEqual(result["rows"][-1]["gxy_mm_m"], 18)
            self.assertEqual(any(row["restart"] for row in result["rows"]),
                             result["model"] == "mcft1987")

    def test_units_for_direct_and_inverse(self):
        self.case.update(mode="strain", model="mcft2014")
        row = analyze(self.case)["results"][0]["rows"][0]
        panel = panel_from_dict(example(), "mcft2014")
        self.assertEqual(row["vxy_mpa"], panel.evaluate((0, 0, 0.001)).stress[2])
        self.case.update(mode="stress", vector=[0, 0, 2])
        row = analyze(self.case)["results"][0]["rows"][0]
        self.assertAlmostEqual(row["vxy_mpa"], 2, delta=3e-6)

    def test_reject_bad_input(self):
        for bad in ({"vector":[0, 0, 0]}, {"limit":51}, {"model":"unknown"}, {"method":"random"}):
            with self.assertRaises(ValueError):
                analyze(dict(self.case, **bad))
