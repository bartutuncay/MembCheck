"""Isolate the effect of each compatibility rule on the PV20 shear path."""

from dataclasses import replace

from membcheck import Concrete, Reinforcement, full_response
from membcheck.inputs import example, panel_from_dict


class PerfectPlasticBar(Reinforcement):
    def stress(self, membrane_strain, *, plastic_strain=0.0):
        trial = self.modulus_mpa * (membrane_strain + self.initial_strain - plastic_strain)
        return max(-self.yield_mpa, min(self.yield_mpa, trial))


class NoCompressionCap(Concrete):
    def tension_limit(self, tensile_strain, compressive_strain, compressive_stress):
        return float("inf")


def variants(model):
    panel = panel_from_dict(example(), model)
    yield "preset", panel
    yield "ordinary plasticity", replace(
        panel, steel_x=PerfectPlasticBar(**vars(panel.steel_x)),
        steel_y=PerfectPlasticBar(**vars(panel.steel_y)),
    )
    if model == "mcft2014":
        yield "no compression cap", replace(panel, concrete=NoCompressionCap(**vars(panel.concrete)))


if __name__ == "__main__":
    print("Preset     Variant               Peak MPa   Last MPa   End mm/m   Stop")
    for model in ("mcft1987", "mcft2014"):
        for name, panel in variants(model):
            trace = full_response(panel, (0, 0, 1), control="gxy", strain_limit=0.018)
            peak = max(p.load_factor for p in trace.points)
            last = trace.points[-1].equilibrium.state
            print(f"{model}   {name:20}  {peak:8.4f}   {last.stress[2]:8.4f}"
                  f"   {last.strain[2] * 1000:8.4f}   {trace.stop_reason}")
