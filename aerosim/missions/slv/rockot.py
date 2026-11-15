"""Rockot / Breeze-KM from Plesetsk, calibrated to the Rockot User's Guide reference mission
(Figure 3-6): the guide's waypoints, the least-squares targets and free values, loading the
config, the calibration, the full-mission flight and the model-vs-guide comparison. Also the
flight data of both Rockot models together (``flight_data``), shared by the site, the LaTeX
report and the replay.

The guide publishes engines, burn times, Breeze-KM masses and lift-off mass, but not
stage 1/2 propellant masses; Encyclopedia Astronautica's values do not reproduce the
guide's own trajectory (stage 1 burns out ~300 m/s slow). Stage 1/2 propellant is
therefore fitted, together with the pitch programme, to the guide's waypoints and
its 107 t lift-off mass. Run it with ``python scripts/calibrate_rockot.py``.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from aerosim.core.paths import config_path
from aerosim.flight.rocket.orbital_ascent import AscentProgram, OrbitalAscentSim, solve_program
from aerosim.flight.vehicles import LaunchVehicle

CFG = ("orbital", "rockot.yaml")                    # under configs/

# Rockot User's Guide, Figure 3-6 (650 km circular, i = 86.583 deg)
GUIDE = {
    "max_q":               {"time": 50, "altitude": 10.7e3, "speed": 567, "fpa": 47.9,
                            "q": 61.29e3},
    "Stage 1_burnout":     {"time": 122, "altitude": 68.3e3, "speed": 3163, "fpa": 23.3},
    "fairing_jettison":    {"time": 173, "altitude": 125.6e3, "speed": 3599, "fpa": 16.0},
    "Stage 2_burnout":     {"time": 305, "altitude": 235.7e3, "speed": 5634, "fpa": 7.3},
    "Breeze-KM_burn1_end": {"time": 882, "altitude": 250.7e3, "speed": 7832, "fpa": -1.5},
    "transfer_orbit":      {"perigee": 160e3, "apogee": 635.3e3},
    "liftoff_mass": 107_000.0,
}


def _ev(name, key):
    k = {"fpa": "flight_path_angle"}.get(key, key)
    return lambda res, veh: res.at(name)[k]


TARGETS = [
    (_ev("Stage 1_burnout", "speed"), GUIDE["Stage 1_burnout"]["speed"], 25.0),
    (_ev("Stage 1_burnout", "altitude"), GUIDE["Stage 1_burnout"]["altitude"], 2e3),
    (_ev("Stage 1_burnout", "fpa"), GUIDE["Stage 1_burnout"]["fpa"], 1.0),
    (_ev("Stage 2_burnout", "speed"), GUIDE["Stage 2_burnout"]["speed"], 25.0),
    (_ev("Stage 2_burnout", "altitude"), GUIDE["Stage 2_burnout"]["altitude"], 4e3),
    (_ev("Stage 2_burnout", "fpa"), GUIDE["Stage 2_burnout"]["fpa"], 1.0),
    (_ev("max_q", "fpa"), GUIDE["max_q"]["fpa"], 3.0),
    (lambda res, veh: res.orbits["transfer"].perigee_alt, GUIDE["transfer_orbit"]["perigee"], 3e3),
    (lambda res, veh: res.events["Breeze-KM_burn1_end"], GUIDE["Breeze-KM_burn1_end"]["time"], 15.0),
    (lambda res, veh: veh.liftoff_mass, GUIDE["liftoff_mass"], 1500.0),
]

FREE = {
    "kick_angle": (19.0, 5.0, 30.0),
    "upper_pitch.0.0": (32.0, 0.0, 60.0),
    "upper_pitch.0.1": (14.0, -10.0, 40.0),
    "insertion_climb.0": (20.0, -50.0, 150.0),
    "insertion_climb.1": (-10.0, -100.0, 50.0),
    "vehicle.stages.0.propellant_mass": (79_000.0, 65_000.0, 90_000.0),
    "vehicle.stages.1.propellant_mass": (14_900.0, 9_000.0, 18_000.0),
}


def load(path=None):
    cfg = yaml.safe_load(Path(path or config_path(*CFG)).read_text(encoding="utf-8"))
    veh = LaunchVehicle(**cfg["vehicle"])
    f = dict(cfg["flight"])
    f.pop("backend")
    return cfg, veh, f


def calibrate(veh, f):
    prog = AscentProgram(**{**f["program"], "circularise": False})
    sim = OrbitalAscentSim(f["latitude"], f["longitude"], program=prog, rtol=1e-7)
    prog, veh, _res, opt = solve_program(sim, veh, FREE, TARGETS, verbose=1, max_nfev=200)
    return prog, veh, opt


def fly(veh, f, prog=None):
    prog = prog or AscentProgram(**f["program"])
    prog.circularise, prog.coast_after = True, 1200.0
    return OrbitalAscentSim(f["latitude"], f["longitude"], program=prog).run(veh)


def comparison(res) -> list[dict]:
    rows = []
    for ev in ("max_q", "Stage 1_burnout", "fairing_jettison", "Stage 2_burnout",
               "Breeze-KM_burn1_end"):
        if ev not in res.events:
            continue
        a, g = res.at(ev), GUIDE[ev]
        rows.append({"event": ev, "guide": g,
                     "model": {"time": a["time"], "altitude": a["altitude"],
                               "speed": a["speed"], "fpa": a["flight_path_angle"],
                               "q": a["dynamic_pressure"]}})
    return rows


def dataset(models: dict, f: dict) -> dict:
    """Report / dashboard data of flown models ({name: (AscentResult, vehicle)}, first-principles
    first); ``f`` is the mission's flight config (launch site, programme)."""
    from aerosim.plots.ascent_data import ascent_dataset
    data = ascent_dataset(models, (f["latitude"], f["longitude"]), target="a 650 km circular orbit at 86.6°",
                          title="Rockot / Breeze-KM Ascent: Flight Data")
    data["launch_site"] = "Plesetsk"
    data["fairing_heat_flux"] = float(f["program"].get("fairing_heat_flux", 1135.0))
    return data


def flight_data() -> dict:
    """Fly both Rockot models and gather their data."""
    from aerosim.missions.slv import rockot_first_principles as fp
    _c, veh_cal, f = load()
    _c, veh_fp, f_fp = fp.load()
    return dataset({"First principles": (fp.fly(veh_fp, f_fp), veh_fp),
                    "Calibrated to the guide": (fly(veh_cal, f), veh_cal)}, f)
