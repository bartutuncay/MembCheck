"""Checks independent of the JavaScript translation."""

from dataclasses import replace
from math import sqrt
import unittest

from membcheck import Concrete, Panel, Reinforcement, full_response
from membcheck.inputs import example, panel_from_dict
from membcheck.model import FIELD_MODELS, chord_stress


class FieldModels(unittest.TestCase):
    def test_tension_chord_matches_linear_bond_distribution(self):
        concrete = Concrete(model="csfm", tensile_strength_mpa=2.0)
        bar = Reinforcement(0.02)
        diameter = 12.0
        bond = 2 * concrete.cracking_stress
        maximum = diameter * (1 - bar.ratio) / (4 * bar.ratio)
        length = 0.67 * maximum
        crack_stress = 250
        midpoint = crack_stress - 4 * bond * (length / 2) / diameter
        mean_strain = (crack_stress + midpoint) / (2 * bar.modulus_mpa)
        self.assertAlmostEqual(chord_stress(bar, mean_strain, concrete, 0.67), crack_stress)
        self.assertEqual(chord_stress(bar, 0, concrete, 0.67), 0)
        self.assertEqual(chord_stress(bar, 0.01, concrete, 0.67), bar.yield_mpa)

    def test_symmetric_pure_shear_crack_equilibrium(self):
        bar = Reinforcement(0.015)
        for model in FIELD_MODELS:
            panel = Panel(Concrete(model=model), bar, bar)
            trace = full_response(panel, (0, 0, 1), strain_limit=0.002)
            self.assertEqual(trace.stop_reason, "strain_limit")
            state = trace.points[-1].equilibrium.state
            self.assertAlmostEqual(state.strain[0], state.strain[1], delta=1e-9)
            self.assertEqual(state.principal_concrete_stress[0], 0)
            self.assertAlmostEqual(state.stress[2], bar.ratio * state.steel_stress[0], delta=1e-5)
            self.assertAlmostEqual(state.stress[2], -state.principal_concrete_stress[1] / 2)

    def test_softening_and_post_peak_shapes(self):
        cmm = Concrete(model="cmm", strength_mpa=27)
        csfm = replace(cmm, model="csfm")
        self.assertAlmostEqual(cmm.softened_compressive_strength(0.01), 9 / 0.7)
        self.assertAlmostEqual(csfm.softened_compressive_strength(0.01), 27 / 1.75)
        self.assertEqual(cmm.principal_stress(-0.004, 0.01), 0)
        self.assertAlmostEqual(csfm.principal_stress(-0.004, 0.01), -27 / 1.75)

    def test_pv20_shear_bounded_by_reinforcement(self):
        for model in FIELD_MODELS:
            panel = panel_from_dict(example(), model)
            trace = full_response(panel, (0, 0, 1), strain_limit=0.018)
            self.assertEqual(trace.stop_reason, "strain_limit")
            x, y = panel.steel_x, panel.steel_y
            upper = sqrt(x.ratio * x.yield_mpa * y.ratio * y.yield_mpa)
            for point in trace.points:
                state = point.equilibrium.state
                self.assertLessEqual(abs(state.stress[2]), upper + 1e-5)
                sx, sy = state.steel_stress
                self.assertAlmostEqual(state.stress[2] ** 2, x.ratio * sx * y.ratio * sy, delta=1e-4)
            self.assertEqual(sum(p.restarted for p in trace.points), int(model == "cmm"))
