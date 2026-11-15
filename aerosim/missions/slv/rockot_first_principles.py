"""Rockot / Breeze-KM from first principles: nothing is tuned to the User's Guide trajectory.

- engines   NASA CEA at published chamber pressure / mixture ratio, textbook losses
- masses    propellant = engine mass flow x published burn time; dry masses as published
- drag      component build-up from the vehicle's length, diameter and nose
- steering  trajectory optimisation: maximise Breeze-KM propellant left in the 650 km orbit
            (transfer perigee >= 150 km); the guide's waypoints are compared afterwards

Compare with ``aerosim.missions.slv.rockot``, which fits stage masses and steering to the
guide. Run it with ``python scripts/predict_rockot.py``. Needs the [chem] extra (NASA CEA).
"""

from __future__ import annotations

import copy
from pathlib import Path

import yaml

from aerosim.core.paths import config_path
from aerosim.flight.rocket.orbital_ascent import AscentProgram, OrbitalAscentSim, optimize_program
from aerosim.flight.vehicles import LaunchVehicle

CFG = ("orbital", "rockot_first_principles.yaml")   # under configs/

FREE = {
    "kick_angle": (15.0, 5.0, 30.0),
    "upper_pitch.0.0": (25.0, -5.0, 60.0),
    "upper_pitch.0.1": (5.0, -20.0, 40.0),
    "insertion_climb.0": (20.0, -100.0, 200.0),
    "insertion_climb.1": (-50.0, -200.0, 100.0),
}
CONSTRAINTS = [
    (lambda res, veh: res.orbits["transfer"].perigee_alt, 150e3, None, 5e3),   # no re-entry
    (lambda res, veh: res.orbits["final"].perigee_alt, 645e3, None, 2e3),      # orbit reached
]


def load(path=None):
    cfg = yaml.safe_load(Path(path or config_path(*CFG)).read_text(encoding="utf-8"))
    veh = LaunchVehicle(**cfg["vehicle"])
    f = dict(cfg["flight"])
    f.pop("backend")
    return cfg, veh, f


def optimise(veh, f, maxfev=300):
    sim = OrbitalAscentSim(f["latitude"], f["longitude"], program=AscentProgram(**f["program"]),
                           rtol=1e-7)
    prog, _veh, res, opt = optimize_program(sim, veh, FREE, constraints=CONSTRAINTS,
                                            maxfev=maxfev, verbose=True)
    return prog, res, opt


def fly(veh, f, prog=None, coast_after=1200.0):
    prog = copy.deepcopy(prog) if prog else AscentProgram(**f["program"])
    prog.coast_after = coast_after
    return OrbitalAscentSim(f["latitude"], f["longitude"], program=prog).run(veh)


def max_payload(veh, f, prog, lo=500.0, hi=4000.0, tol=10.0):
    """Payload at which Breeze-KM just reaches the final orbit, flying the same programme
    (burn 1 is closed-loop, so it adapts to the heavier stack)."""
    def margin(m):
        v = copy.deepcopy(veh)
        v.payload_mass = m
        r = fly(v, f, prog, coast_after=0.0)
        return -1.0 if r.meta["warnings"] else r.meta["propellant_left"]
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if margin(mid) > 0 else (lo, mid)
    return lo


def engines_table(veh):
    rows = []
    for s in veh.stages:
        for e in getattr(s, "engines", []):
            rows.append({k: e.get(k) for k in ("name", "count", "thrust_vac", "mdot", "isp_vac",
                                                "isp_sl", "expansion_ratio", "chamber_pressure",
                                                "mixture_ratio", "t_chamber", "isp_ideal",
                                                "isp_ideal_equilibrium", "source")} | {"stage": s.name})
    return rows


