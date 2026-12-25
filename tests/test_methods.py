"""Numerical examples in METHODS.md, independent of chart exports."""

from math import inf
import unittest

from membcheck import Concrete, Reinforcement, full_response
from validation.assumptions import PerfectPlasticBar, variants


class MaterialRules(unittest.TestCase):
    def test_elastic_unloading_and_reversal(self):
        bar = Reinforcement(0.02, yield_mpa=300)
        ordinary = PerfectPlasticBar(**vars(bar))
        plastic = 0.004 - bar.stress(0.004) / bar.modulus_mpa
        self.assertAlmostEqual(plastic, 0.0025)
        for steel in (bar, ordinary):
            self.assertAlmostEqual(steel.stress(0.003, plastic_strain=plastic), 100)
            self.assertAlmostEqual(steel.stress(plastic, plastic_strain=plastic), 0)
        self.assertEqual(ordinary.stress(-0.0002, plastic_strain=plastic), -300)
        self.assertEqual(bar.stress(-0.0002, plastic_strain=plastic), -40)
        self.assertEqual(bar.stress(0.0002, plastic_strain=-plastic), 40)
        self.assertEqual(bar.stress(0, plastic_strain=plastic), 0)

    def test_bond_equation_before_other_limits(self):
        concrete = Concrete(model="mcft2014", tensile_strength_mpa=2, bond_parameter_mm=100)
        # K = 360 and K times strain = 1 in Bentz Eq. 5-8.
        self.assertAlmostEqual(concrete.principal_stress(1 / 360, 0), 1)

    def test_compression_limit_and_post_peak_switch(self):
        concrete = Concrete(model="mcft2014", tensile_strength_mpa=2)
        peak = concrete.softened_compressive_strength(0.004) + 1e-6
        self.assertEqual(concrete.tension_limit(0.004, 0, 0), inf)
        for ratio, expected in [(0, 2), (0.05, 2), (0.75, 0.6), (1, 0.1)]:
            limit = concrete.tension_limit(0.004, -0.001, -ratio * peak)
            self.assertAlmostEqual(limit, expected)
        self.assertEqual(concrete.tension_limit(0.004, -0.003, -0.75 * peak), 0.1)
        self.assertEqual(Concrete().tension_limit(0.004, -0.003, -10), inf)

    def test_pv20_sensitivity(self):
        expected = {
            "mcft1987": [(4.4159, 0.2365), (4.4159, 0.2173)],
            "mcft2014": [(4.2769, 2.9873), (4.2769, 2.9873), (4.6453, 3.3291)],
        }
        for model, results in expected.items():
            for (name, panel), (peak, end) in zip(variants(model), results, strict=True):
                with self.subTest(model=model, variant=name):
                    trace = full_response(panel, (0, 0, 1), control="gxy", strain_limit=0.018)
                    self.assertEqual(trace.stop_reason, "strain_limit")
                    self.assertAlmostEqual(max(p.load_factor for p in trace.points), peak, delta=1e-4)
                    self.assertAlmostEqual(trace.points[-1].load_factor, end, delta=1e-4)
