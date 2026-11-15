"""Rockot / Breeze-KM from Plesetsk: calibrate the mass model and flight programme to the
Rockot User's Guide reference mission (Figure 3-6), then fly the full mission.

    python scripts/calibrate_rockot.py            # calibrate + fly, writes outputs/rockot/
    python scripts/calibrate_rockot.py --no-fit   # fly the values already in the config

The model itself is ``aerosim.missions.slv.rockot``. Needs nothing beyond the base install.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from aerosim.core.paths import outputs_dir
from aerosim.missions.slv.rockot import calibrate, comparison, fly, load


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fit", action="store_true")
    ap.add_argument("--out", default=str(outputs_dir("rockot")))
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    _cfg, veh, f = load()
    prog = None
    if not args.no_fit:
        prog, veh, opt = calibrate(veh, f)
        fit = {"program": {k: getattr(prog, k) for k in ("kick_angle", "upper_pitch",
                                                        "insertion_climb")},
               "stage_propellant": [s.propellant_mass for s in veh.stages],
               "liftoff_mass": veh.liftoff_mass, "cost": float(opt.cost),
               "residuals": opt.fun.tolist()}
        (out / "calibration.json").write_text(json.dumps(fit, indent=2))
        print(json.dumps(fit, indent=2))
    res = fly(veh, f, prog)
    (out / "comparison.json").write_text(json.dumps(comparison(res), indent=2))
    for r in comparison(res):
        m, g = r["model"], r["guide"]
        print(f"{r['event']:22s} t {m['time']:6.0f}/{g['time']:<4}  h {m['altitude']/1e3:6.1f}/"
              f"{g['altitude']/1e3:<6} km  v {m['speed']:5.0f}/{g['speed']:<5}  "
              f"fpa {m['fpa']:5.1f}/{g['fpa']}")
    for k, o in res.orbits.items():
        print(f"{k:18s} {o.perigee_alt/1e3:7.1f} x {o.apogee_alt/1e3:7.1f} km  i {o.inclination:.3f}")
    print("Breeze-KM propellant left:", round(res.meta["propellant_left"]), "kg",
          res.meta["warnings"])
    return res, veh


if __name__ == "__main__":
    main()
