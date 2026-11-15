"""Strela, Start-1, Long March 2C / CTS and Dnepr: calibrate each mass model and flight
programme to its user's manual, then fly the full mission (Rockot: scripts/calibrate_rockot.py).

    python scripts/calibrate_slv.py strela            # calibrate + fly, writes outputs/strela/
    python scripts/calibrate_slv.py dnepr --no-fit    # fly the values already in the config
    python scripts/calibrate_slv.py all

The models are in ``aerosim.missions.slv.manuals``. The fitted values are printed and saved in
outputs/<vehicle>/calibration.json; copy them into the config by hand.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from aerosim.core.paths import outputs_dir
from aerosim.missions.slv.manuals import VEHICLES, calibrate, comparison, fly, load, max_payload


def _fmt(x, scale=1.0, nd=0):
    return "  -  " if x is None else f"{x / scale:.{nd}f}"


def run(name, fit=True, out=None, maxfev=200):
    out = Path(out or outputs_dir(name))
    out.mkdir(parents=True, exist_ok=True)
    _cfg, veh, f = load(name)
    prog = None
    if fit:
        prog, veh, opt = calibrate(name, veh, f, maxfev)
        p = {k: getattr(prog, k) for k in ("kick_angle", "upper_pitch", "insertion_climb",
                                           "fairing_heat_flux")}
        cal = {"program": p, "stages": [{"name": s.name, "propellant_mass": s.propellant_mass,
                                         "dry_mass": s.dry_mass, "isp_vac": s.isp_vac,
                                         "isp_sl": s.isp_sl} for s in veh.stages],
               "liftoff_mass": veh.liftoff_mass, "cost": float(opt.fun if VEHICLES[name]["mode"]
                                                               == "optimise" else opt.cost)}
        (out / "calibration.json").write_text(json.dumps(cal, indent=2), encoding="utf-8")
        print(json.dumps(cal, indent=2))
    res = fly(veh, f, prog)
    rows = comparison(name, res)
    (out / "comparison.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"{name}: lift-off {veh.liftoff_mass / 1e3:.1f} t   (model / guide)")
    for r in rows:
        m, g = r["model"], r["guide"]
        print(f"  {r['label']:30s} t {m['time']:6.0f}/{_fmt(g['time']):<6} h {m['altitude'] / 1e3:6.1f}/"
              f"{_fmt(g['altitude'], 1e3, 1):<6} km  v {m['speed']:5.0f}/{_fmt(g['speed']):<5}  "
              f"fpa {m['fpa']:5.1f}/{_fmt(g['fpa'], 1, 1)}")
    for k, o in res.orbits.items():
        print(f"  {k:26s} {o.perigee_alt / 1e3:7.1f} x {o.apogee_alt / 1e3:7.1f} km  i {o.inclination:.3f}")
    print(f"  {veh.stages[-1].name} propellant left: {res.meta['propellant_left']:.0f} kg",
          res.meta["warnings"])
    if VEHICLES[name]["mode"] == "optimise":
        print(f"  largest payload on this programme: {max_payload(veh, f, prog):.0f} kg "
              f"(guide {veh.payload_mass:.0f} kg)")
    return res, veh


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("vehicle", choices=[*VEHICLES, "all"])
    ap.add_argument("--no-fit", action="store_true")
    ap.add_argument("--maxfev", type=int, default=200)
    args = ap.parse_args(argv)
    for name in VEHICLES if args.vehicle == "all" else [args.vehicle]:
        run(name, not args.no_fit, maxfev=args.maxfev)


if __name__ == "__main__":
    main()
