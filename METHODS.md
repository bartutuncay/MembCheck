# MembCheck methods

MembCheck solves one uniformly reinforced membrane under in-plane stress. The year labels identify comparison presets. They do not identify a unique edition of a published model or a design standard.

## What the sources establish

| Component | Basis | Scope in MembCheck |
|---|---|---|
| Rotating principal directions, average steel stresses and crack equilibrium | [Sadeghian and Vecchio, *The Modified Compression Field Theory: Then and Now*, Eqs. 11–19 and 24–25](https://carleton.ca/sadeghian/wp-content/uploads/The-Modified-Compression-Field-Theory-Then-and-Now.pdf) | Orthogonal bars, no independent crack slip |
| Residual plastic strain and elastic unloading | [*Continuum Mechanics for Engineers*, Fig. 8.19](https://ocw.camins.upc.edu/repositori/ocw/materials/250952/2025/Continuum_Mechanics_for_Engineers_Second_Edition.pdf#page=406) and [McKenna, *OpenSees Dynamic API*, elastic–perfectly plastic example, pp. 7–9](https://opensees.berkeley.edu/OpenSees/OpenSeesDynamicAPI.pdf#page=8) | Standard elastic trial stress and accepted-state update. The additional bound at reversal is specific to the presets. |
| Average tension between cracks | [Bentz, *Sectional Analysis of Reinforced Concrete Members*, Eq. 5-8, printed p. 65](https://www.hadrianworks.com/uploads/1/2/6/7/126759793/thesis.pdf#page=77) | Bond parameter in millimetres for uniformly reinforced concrete |
| Influence of compression on tensile resistance | [Kupfer, Hilsdorf and Rusch, 1969](https://www.concrete.org/publications/internationalconcreteabstractsportal.aspx?ID=7388&m=details) and [Wong, Vecchio and Trommels, *VecTor2 & FormWorks User’s Manual*, 2nd ed., 2013, §§4.9.2–4.9.5](https://www.scribd.com/document/494400099/Manual-1) | Support for biaxial interaction and related cracking criteria. The exact 2014 ceiling below remains unverified in the literature. |

The two compatibility rules were inferred during earlier inspection of Membrane-2000 1.9.9 ROSE and comparisons with its numerical output. The publications support the indicated parts of the model. They do not establish the origin of every constant. The implementation preserves the existing benchmark behavior.

## Kinematics and equilibrium

Use MPa, mm and dimensionless strains. Tension is positive. The input shear strain γ is engineering shear. With isotropic free strain ε₀, set

```text
a = (εx + εy)/2 − ε₀
r = hypot(εx − εy, γ)/2
ε₁ = a + r                       ε₂ = a − r
θ = atan2(γ, εx − εy)/2          c = cos θ, s = sin θ
σx = f₁ c² + f₂ s² + ρx fsx
σy = f₁ s² + f₂ c² + ρy fsy
τ  = (f₁ − f₂) c s
```

The principal stresses act along the principal strains. θ measures the direction of the major strain from X, normal to an open crack. The average steel strain in each direction uses the total membrane strain in that direction plus any specified initial bar strain.

## Steel unloading

For either MCFT layer, let e be total bar strain including its initial offset, p the last committed plastic strain, E the steel modulus and Y the positive yield stress. Define clip(x) as projection onto [−Y, Y].

The additive decomposition e = elastic strain + p gives the trial stress u = E(e − p). Ordinary elastic–perfectly plastic response gives clip(u). On an elastic unloading segment the slope is E. The plastic strain follows from subtracting elastic strain from total strain.

MembCheck applies an additional bound based on the signed monotonic envelope b = clip(E e).

```text
fs = clip(min(b, u))   when b > 0
fs = clip(max(b, u))   when b ≤ 0
p_next = e − fs/E
```

Every trial at a load stage uses the same p. Only the accepted state supplies p for the next stage. Failed iterations and restart guesses cannot accumulate plastic strain. At exactly zero total strain the second branch applies. This convention can produce a stress discontinuity near reversal. These presets are for monotonic panel loading and do not model general cyclic hysteresis, bar buckling or the Bauschinger effect.

**Worked example.** With E = 200,000 MPa and Y = 300 MPa, loading to 0.004 gives 300 MPa and p = 0.0025. Unloading to 0.003 gives 100 MPa with p unchanged. At −0.0002 the elastic trial is −540 MPa. Ordinary plasticity gives −300 MPa. The preset gives −40 MPa and resets p to zero. This last step distinguishes the inferred rule from the published idealization.

## Concrete in compression

Write fc for positive cylinder strength and εp for the positive magnitude of peak compression strain. At compressive strain ε with transverse strain t, let x = −ε/εp. The MCFT presets use the positive softened peak F = fc / max(1, 0.8 + k t). The 1987 preset takes k = 170, corresponding to 0.34/0.002 in the conventional softening relation. The 2014 preset takes k = max(170, 3 fc). The coefficients remain fixed when the user edits εp.

- **1987** uses −F max(0, x(2 − x)).
- **2014** uses a modified Popovics curve −F n x / (n − 1 + x^(n d)). Here n = max(1.1, 0.8 + F/17). Use d = 1 through the peak and d = max(1, 0.67 + F/62) afterwards.

The base curves follow [Bentz, Chapter 5, Figs. 5-1 and 5-2](https://www.hadrianworks.com/uploads/1/2/6/7/126759793/thesis.pdf#page=68). Using softened strength in the shape parameters and applying lower bounds are preset choices. The initial tangent uses the unsoftened peak and the ascending branch.

## Three distinct limits on concrete tension

### 1. Average tensile response

The cracking strength ft is an input or a preset estimate. With fc in MPa the estimates are 0.3321819 √fc for 1987 and min(0.15 fc, 1.4(1 + 0.01 fc)) for 2014. Through εcr = ft/Ec use Ec ε₁. After cracking, the default is

```text
fbase = ft / (1 + √(K ε₁))
K = 500                         for the 1987 preset
K = 3.6 m                       for the 2014 preset
m = effectively bonded concrete area / total bonded bar perimeter
```

The 500 variant is described after Eq. 17 of Sadeghian and Vecchio. The 3.6 m relation is Bentz’s Eq. 5-8. PV20 uses an estimated m of 62 mm. Specifying fracture energy GF replaces only the post-cracking base curve with ft exp(−ft w/GF). See the [exponential softening model](https://manuals.dianafea.com/d104/Theory/Theoryse294.html). Subsequent limits can reduce the dissipated energy.

### 2. Compression-dependent ceiling in the 2014 preset

When ε₂ < 0 let F be the softened compression peak for t = ε₁ and f₂ the current signed compressive stress. The dimensionless compression utilization is q = −f₂ / (F + 10⁻⁶ MPa). The small denominator adjustment is one pascal.

```text
no ceiling                        if ε₂ ≥ 0
flimit = ft clamp(1.05 − q, 0.05, 1)  if 0 < −ε₂ ≤ εp
flimit = 0.05 ft                  if −ε₂ > εp
```

This can be read as a straight line between (q, flimit/ft) = (0.05, 1) and (1, 0.05). At q = 0.75 the ceiling is 0.30 ft. Once the current compressive strain exceeds the peak magnitude, the ceiling stays at 0.05 ft even as compressive stress falls. This condition is evaluated from current strain and carries no concrete damage history. The 5% floor applies to the **ceiling**. Actual tension may fall below it.

The stress-based Mohr–Coulomb option in the VecTor2 manual (§4.9.2, pp. 109–110) also gives a linear decrease with compressive stress. It uses cylinder strength, a different tensile intercept and a 20% lower bound on cracking strength. MembCheck caps the current stress using softened strength and retains the original cracking strain. The 1.05 intercept, 5% floor and post-peak switch were not established by that reference or by Bentz’s bond equation.

### 3. Crack equilibrium

After cracking, use directional spacing L = 1/(|c|/sx + |s|/sy) and opening w = L(ε₁ − εcr). Here sx and sy are input spacings. For aggregate size ag in mm, the shear-transfer bound is 0.18 √fc / (0.31 + 24 w/(ag + 16)) MPa.

Let Rx and Ry be ρ(Y − fs) for the two layers. Write C = |c| and S = |s|. The usable crack shear v is the smaller of the shear-transfer bound and |Rx − Ry| C S. The admissible tensile stress is bounded by the minimum of Rx C² + Ry S², Rx + v S/C and Ry + v C/S. For an axis-aligned normal use the reserve in that direction. The actual major tensile stress is the minimum of the applicable base, compression and crack limits. See [the local equilibrium derivation](validation/PLOTS.md#concrete-stress-at-an-open-crack).

## Numerical checks and scope

Run `python -m validation.assumptions` for a controlled comparison on the default PV20 pure-shear path with Newton, 0.10 mm/m maximum steps and a final shear strain of 18 mm/m. Each row changes one assumption. These are numerical sensitivity checks, independent of the optional reference CSV.

| Preset | Change | Peak shear (MPa) | Shear at 18 mm/m (MPa) |
|---|---|---:|---:|
| 1987 | Default | 4.4159 | 0.2365 |
| 1987 | Ordinary elastic–perfectly plastic bars | 4.4159 | 0.2173 |
| 2014 | Default | 4.2769 | 2.9873 |
| 2014 | Ordinary elastic–perfectly plastic bars | 4.2769 | 2.9873 |
| 2014 | Remove only the compression ceiling | 4.6453 | 3.3291 |

Matching an exported response cannot establish a unique constitutive law. [Validation results](validation/README.md) distinguish measured data from legacy calculations. [Plot notes](validation/PLOTS.md) describe branch changes. The [CMM and CSFM approximations](validation/FIELDS.md) use separate monotonic tension chords. Neither uses these MCFT steel history or tension ceiling rules.

The Python implementation is in [model.py](membcheck/model.py) and [solver.py](membcheck/solver.py). The browser counterparts are [materials.js](browser/materials.js) and [solver.js](browser/solver.js).
