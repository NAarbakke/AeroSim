# AeroSim

Unified propulsion, atmosphere and flight simulation: solid, hybrid and liquid rockets,
airbreathing engines with turbomachinery, orbital launchers, aircraft over real terrain, and
live weather, in one modular Python tool.

A mission is a YAML file that picks one backend per layer (engine model, atmosphere, flight
simulator). AeroSim wires them together and reports apogee, speed, impulse, orbit and so on.
Heavy third-party libraries are optional extras, so you install only the layers you need.

**See the results:** open [`docs/site/index.html`](docs/site/index.html) in a browser. It shows
launcher ascents on a globe, a satellite orbit, a booster landing, F-16 and notional
Burevestnik flights over Norwegian fjords, and 3D engine cutaways, all offline.

## Install

```bash
pip install -e .                      # core + built-in models
pip install -e '.[chem,fluids,gas]'   # NASA CEA, CoolProp, Cantera
pip install -e '.[control,optim]'     # python-control, OpenMDAO + Dymos
pip install -e '.[rocket,weather]'    # RocketPy, Herbie (live weather)
pip install -e '.[grains,plot]'       # non-circular solid grains, matplotlib
pip install -e '.[terrain,landing]'   # terrain flights, convex landing guidance
pip install -e '.[all,dev]'           # everything on PyPI (except turboflow)
```

Python 3.12 is recommended. pyCycle, TurboFlow and openMotor need extra steps: see
[docs/development.md](docs/development.md).

The distribution is called `AeroSim`; the import name and command are lowercase
(`import aerosim`, `aerosim run ...`).

## Quick start

```bash
aerosim run configs/solid/knsb_isa.yaml             # solid rocket, base install only
aerosim run configs/solid/finocyl_grain_motor.yaml  # any grain shape (needs [grains])
aerosim backends                                    # every model you can swap in
python examples/solid_motor_to_trajectory.py        # the same layers from Python
```

## Where things are

```
aerosim/     the package: core, thermo, propulsion, atmosphere, flight, gnc,
             terrain, optimization, missions, plots, cli
configs/     YAML missions, one folder per vehicle kind (index: configs/README.md)
examples/    short tutorials: motor -> trajectory, air brakes + TVC, Dymos ascent
scripts/     long-running studies and the builders of everything in docs/
             (calibrate_*, predict_rockot, build_*, briefing_rockot/)
data/        terrain grids, ground imagery, vehicle profiles from user's guides
tests/       pytest, one folder per package folder
docs/        architecture, status, development notes; generated site, report, briefing
outputs/     results and caches written by runs (git-ignored, safe to delete)
```

## Documentation

| Read | For |
|---|---|
| [docs/architecture.md](docs/architecture.md) | design rules, the full package layout, adding a backend |
| [docs/status.md](docs/status.md) | what works and how it was validated, module by module |
| [docs/development.md](docs/development.md) | environment setup, tests, every build script, outputs and caches |
| [docs/licensing.md](docs/licensing.md) | licences of the optional dependencies |
| [configs/README.md](configs/README.md) | every example mission and the extras it needs |
