# Mission configs

Each file is a complete mission: one backend per layer (propulsion, atmosphere, flight).
Run one with `aerosim run <file>`; `aerosim backends` lists every backend name you can swap in.
The comments at the top of each file give its sources and assumptions.

| Config | What it flies | Extras needed |
|---|---|---|
| `solid/knsb_isa.yaml` | KNSB BATES motor, point-mass flight in the standard atmosphere | none |
| `solid/knsb_gfs.yaml` | the same rocket in live GFS winds | `weather` |
| `solid/apcp_cea.yaml` | APCP motor with propellant performance from NASA CEA | `chem` |
| `solid/finocyl_grain_motor.yaml` | two-grain 54 mm motor (finocyl + BATES) on the grain simulator | `grains` |
| `hybrid/n2o_htpb_sounding.yaml` | N2O / HTPB hybrid sounding rocket with tank blowdown | `chem`, `fluids` |
| `liquid/cea_engine.yaml` | liquid engine from NASA CEA on a point-mass rocket | `chem` |
| `orbital/rockot.yaml` | Rockot / Breeze-KM, calibrated to the User's Guide mission | none |
| `orbital/rockot_first_principles.yaml` | Rockot built from CEA engines, published masses, optimised steering | `chem` |
| `orbital/strela.yaml` | Strela, calibrated to its User Manual | none |
| `orbital/start1.yaml` | Start-1, calibrated to its User's Handbook | none |
| `orbital/long_march_2c.yaml` | Long March 2C / CTS, calibrated to its User's Manual | none |
| `orbital/dnepr.yaml` | Dnepr, steering optimised (its guide has no trajectory) | none |
| `aircraft/turbojet.yaml` | JSBSim F-16 airframe on an AeroSim turbojet deck, with autopilot | `aircraft`, `gas` |

The orbital configs are calibrated by `scripts/calibrate_rockot.py`,
`scripts/predict_rockot.py` and `scripts/calibrate_slv.py`; the extracted user's-guide data
they are checked against is in `data/vehicles/`.
