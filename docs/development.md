# Development

## Environment

```bash
uv venv --python 3.12 .venv
PY=.venv/bin/python                  # Linux / macOS
# PY=.venv/Scripts/python.exe        # Windows
uv pip install --python $PY -e '.[all,dev]'
$PY -m pytest
```

The code is plain Python with pathlib paths and runs the same on Linux, macOS and Windows; the
paths below differ only in where the venv keeps its interpreter and site-packages.

Notes:

- **Python 3.12** is recommended: RocketPy's dependency `simplekml` may fail to build on 3.13.
- **TurboFlow** is a separate `turboflow` extra, not part of `all`: it pins `numpy<2`, which
  conflicts with NASA `cea` (`numpy>=2`). Install it in its own environment if you need it.
- **pyCycle**: the PyPI release (om-pycycle 4.4.0) fails on numpy 2.5; install it from its
  master branch, e.g. `uv pip install --python $PY git+https://github.com/OpenMDAO/pyCycle@ee7e161`.
- **openMotor** is GPL-3.0 and not on PyPI, so it is never installed automatically
  (see `docs/licensing.md`). Clone it next to this repo, build its one Cython module
  (needs a C compiler: gcc/clang on Linux and macOS, MSVC Build Tools on Windows) and point
  the venv at it:
  ```bash
  git clone https://github.com/reilleya/openMotor ../openMotor
  uv pip install --python $PY scikit-fmm scikit-image cython setuptools
  (cd ../openMotor && ../AeroSim/$PY setup.py build_ext --inplace)
  # Linux / macOS
  echo "$(cd ../openMotor && pwd)" > "$($PY -c 'import site; print(site.getsitepackages()[0])')/openmotor.pth"
  # Windows (Git Bash)
  # echo "$(cd ../openMotor && pwd -W)" > .venv/Lib/site-packages/openmotor.pth
  ```
  If `setup.py` fails on missing PyQt tooling, build only the extension
  `mathlib._find_perimeter_cy` from `mathlib/_find_perimeter_cy.pyx` with `cythonize`.
- **Herbie on Windows** prints emoji on import; set `PYTHONUTF8=1` if the console
  encoding raises `UnicodeEncodeError`.

## Running things

| What | Command | Time |
|---|---|---|
| Tests | `$PY -m pytest` | about 7 min |
| A mission | `aerosim run configs/solid/knsb_isa.yaml` | seconds |
| Results site | `$PY scripts/build_site.py` (`--reuse` reuses cached engine data) | 15 min / 2 min |
| Ascent and satellite viewers | `$PY scripts/build_site.py --viewers` | Under a minute |
| Coastline for the globes | `$PY scripts/bake_coastline.py` (repacks Natural Earth 1:50m; rarely needed) | seconds |
| Aircraft models | `$PY scripts/bake_f16_model.py`, `$PY scripts/bake_burevestnik_model.py` (copy the CAD models from `../CadStudio`; only after they change, the copies are in the repository) | under a minute |
| Terrain pages | `$PY scripts/build_terrain_site.py` (`--download` refetches the terrain) | about 8 min |
| Orbit page only | `$PY scripts/build_orbit_page.py [alt_km] [inc_deg]` | seconds |
| Turbojet page only | `$PY scripts/build_turbojet_page.py` (`--reuse` redraws from the cache) | about 10 min / seconds |
| Rockot calibration | `$PY scripts/calibrate_rockot.py` (`--no-fit` flies the config) | minutes |
| Rockot prediction | `$PY scripts/predict_rockot.py` (`--no-opt` flies the config) | about 10 min |
| Other launchers | `$PY scripts/calibrate_slv.py strela\|start1\|long_march_2c\|dnepr\|all` | minutes each |
| Rockot LaTeX report | `$PY scripts/build_rockot_report.py` (needs lualatex + latexmk) | about 30 s |
| Rockot 3D replay | `$PY scripts/build_rockot_replay.py` | under a minute |
| Rockot briefing | `$PY scripts/briefing_rockot/make_briefing.py`, then `make_pdf.py`, then in that folder `NODE_PATH=./node_modules node deck.js` | about a minute |

`examples/` holds short tutorials that use the layers directly from Python; `scripts/` holds
the long-running studies and the builders of everything under `docs/`.

## Outputs and caches

`outputs/` is ignored by git and safe to delete, but some builds read from it:
`scripts/build_site.py --reuse` uses `outputs/site/engines.json`, `engines3d.json` and `turbojet.json`, the hub
tile for the terrain pages comes from `outputs/site/terrain.json`, the briefing reads
`outputs/rockot/calibration.json`, and downloaded terrain tiles are cached in
`outputs/terrain/`. Set `AEROSIM_CACHE` to keep caches elsewhere (`aerosim.core.paths`).

`docs/site/`, `docs/reports/` and `docs/briefings/` are generated. They are kept in git so the
results can be browsed without running anything; regenerate them with the scripts above and
commit them at milestones rather than with every code change.
