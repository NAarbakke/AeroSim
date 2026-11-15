"""Rockot / Breeze-KM from first principles: predict the reference mission, then check it.

    python scripts/predict_rockot.py            # optimise + payload sweep (~10 min)
    python scripts/predict_rockot.py --no-opt   # fly the programme in the config

The model is ``aerosim.missions.slv.rockot_first_principles``; the calibrated model it is
checked against is ``aerosim.missions.slv.rockot``. Writes outputs/rockot/first_principles.json.
Needs the [chem] extra (NASA CEA).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from aerosim.core.paths import outputs_dir
from aerosim.flight.rocket.orbital_ascent import AscentProgram
from aerosim.missions.slv.rockot_first_principles import (
    engines_table,
    fly,
    load,
    max_payload,
    optimise,
)


def main(argv=None):
    from aerosim.missions.slv import rockot as ra  # guide waypoints + comparison helper

    ap = argparse.ArgumentParser()
    ap.add_argument("--no-opt", action="store_true")
    ap.add_argument("--maxfev", type=int, default=300)
    ap.add_argument("--out", default=str(outputs_dir("rockot")))
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    _cfg, veh, f = load()
    prog, opt = None, None
    if not args.no_opt:
        prog, _res, opt = optimise(veh, f, args.maxfev)
    prog = prog or AscentProgram(**f["program"])
    res = fly(veh, f, prog)
    payload = max_payload(veh, f, prog)
    comp = ra.comparison(res)
    summary = {
        "program": {k: getattr(prog, k) for k in ("kick_angle", "upper_pitch", "insertion_climb")},
        "optimiser": None if opt is None else {"nfev": int(opt.nfev), "cost": float(opt.fun)},
        "engines": engines_table(veh),
        "stages": [{"name": s.name, "propellant": s.propellant_mass, "dry": s.dry_mass,
                    "isp_vac": s.isp_vac, "isp_sl": s.isp_sl, "burn_time": s.burn_time,
                    "thrust_vac": s.thrust_vac} for s in veh.stages],
        "liftoff_mass": veh.liftoff_mass, "drag_curve": veh.drag_curve,
        "propellant_left": res.meta["propellant_left"], "warnings": res.meta["warnings"],
        "max_payload_650km": payload,
        "orbits": {k: {"perigee_km": o.perigee_alt / 1e3, "apogee_km": o.apogee_alt / 1e3,
                       "inclination": o.inclination} for k, o in res.orbits.items()
                   if o.perigee_alt > -1e6},
        "max_q": {"time": res.events["max_q"], "q": float(res.dynamic_pressure.max())},
        "comparison": comp,
    }
    (out / "first_principles.json").write_text(json.dumps(summary, indent=2, default=float),
                                               encoding="utf-8")
    for r in comp:
        m, g = r["model"], r["guide"]
        print(f"{r['event']:22s} t {m['time']:6.0f}/{g['time']:<4}  h {m['altitude']/1e3:6.1f}/"
              f"{g['altitude']/1e3:<6} km  v {m['speed']:5.0f}/{g['speed']:<5}  "
              f"fpa {m['fpa']:5.1f}/{g['fpa']}")
    for k, o in summary["orbits"].items():
        print(f"{k:18s} {o['perigee_km']:7.1f} x {o['apogee_km']:7.1f} km  i {o['inclination']:.3f}")
    print(f"lift-off {veh.liftoff_mass/1e3:.1f} t   propellant left {res.meta['propellant_left']:.0f} kg"
          f"   max payload to 650 km {payload:.0f} kg (guide 1570)   program {summary['program']}")
    return res, veh, prog


if __name__ == "__main__":
    main()
