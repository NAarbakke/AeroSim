"""Animated 3D replay of orbital ascents as a standalone HTML page (three.js, no Python deps).

``write_replay(results, path, site=(lat, lon))`` writes one self-contained page;
``ascent_html(vehicles)`` puts several launch vehicles on one page behind a selector
(``#<key>`` in the URL opens one), each with its own models, launch site and guide waypoints:

The page opens on the first model, seen side-on by one camera that widens from the pad to the
orbit. A timeline split into flight phases drives the scene, the panel and the charts.

Several results (e.g. first-principles vs calibrated models) can be compared in the fixed
palette order of ``aerosim.plots.style``. Everything is embedded, so the page works offline
from a double-clicked file: the flight data (a few hundred kB per model) and three.js r160
(MIT, ``data/three/``, ~0.9 MB as data: URLs in the import map).
"""

from __future__ import annotations

import base64
import html
import json
from importlib import resources

import numpy as np

from aerosim.flight import orbits
from aerosim.plots.mission import LAUNCHERS, asset, coastline, mission_page
from aerosim.plots.style import THEMES

EVENT_LABELS = {"max_q": "Max q", "Stage 1_burnout": "Stage 1 separation",
                "fairing_jettison": "Fairing jettison", "Stage 2_burnout": "Stage 2 separation"}


def _event_label(k: str) -> str:
    if k in EVENT_LABELS:
        return EVENT_LABELS[k]
    for a, b in (("_burn1_start", " burn 1 ignition"), ("_burn2_start", " burn 2 ignition"),
                 ("_burn1_end", " burn 1 cutoff"), ("_burn2_end", " burn 2 cutoff"),
                 ("_burnout", " burnout")):
        k = k.replace(a, b)
    return k.replace("_", " ")


def _pack(res, max_points: int = 4000) -> dict:
    """Arrays the page needs, rounded to what the eye can see."""
    n = res.time.size
    idx = np.unique(np.r_[np.linspace(0, n - 1, min(n, max_points)).astype(int), n - 1])
    r = lambda a, d: np.round(np.asarray(a, float)[idx], d).tolist()
    ev = {k: float(v) for k, v in res.events.items() if k != "liftoff"
          and v <= res.time[-1]}
    for k in [k for k in ev if k.endswith("_burnout") and f"{k[:-8]}_separation" in ev]:
        ev[f"{k[:-8]} cutoff"] = ev.pop(k)          # it coasts to a separate separation event
    if "Stage 2 verniers_burnout" in ev:            # the stage stays on until its verniers stop
        ev["Stage 2 main engine cutoff"] = ev.pop("Stage 2_burnout")
        ev["Stage 2_burnout"] = ev.pop("Stage 2 verniers_burnout")
    if "Stage 3_burnout" in ev:                     # a third stage that burns once is dropped at burnout
        ev["Stage 3 separation"] = ev.pop("Stage 3_burnout")
    ev = dict(sorted(ev.items(), key=lambda kv: kv[1]))
    # Use the same osculating element convention as Orbit.from_state.
    x, v = res.position, res.velocity
    h = np.cross(x, v)

    def norm(z):
        return np.linalg.norm(z, axis=1)

    ecc = norm(np.cross(v, h) / orbits.MU - x / norm(x)[:, None])
    p = norm(h)**2 / orbits.MU
    inc = np.degrees(np.arccos(np.clip(h[:, 2] / norm(h), -1, 1)))
    prog = res.meta.get("program", {})
    target = prog.get("transfer_apogee", 0)
    # Estimate the thrust axis from sampled non-gravitational acceleration. The
    # small drag component remains. Use one-sided differences next to staging.
    dv = np.gradient(v, res.time, axis=0)
    for k in np.nonzero(np.diff(res.phase))[0]:
        dv[k] = dv[max(0, k - 1)]
        dv[k + 1] = dv[min(n - 1, k + 2)]
    force = dv - np.asarray([orbits.gravity(pos) for pos in x])
    vel = v - np.cross(orbits.OMEGA_VEC, x)
    rot = np.radians(res.longitude) - np.arctan2(x[:, 1], x[:, 0])

    def direction(vec):
        a, b, c = (vec / np.maximum(norm(vec)[:, None], 1e-10)).T
        return np.round(np.column_stack((a*np.cos(rot) - b*np.sin(rot), c,
                                         -a*np.sin(rot) - b*np.cos(rot)))[idx], 5).tolist()

    return {"t": r(res.time, 4), "lat": r(res.latitude, 6), "lon": r(res.longitude, 6),
            "alt": r(res.altitude / 1e3, 4), "v": r(res.speed / 1e3, 4),
            "q": r(res.dynamic_pressure / 1e3, 2), "g": r(res.acceleration / 9.80665, 2),
            "m": r(res.mass / 1e3, 3), "dr": r(res.downrange / 1e3, 1),
            "ph": np.asarray(res.phase)[idx].astype(int).tolist(),
            "iv": r(res.inertial_speed / 1e3, 5),
            "ap": r((p / (1 - ecc) - orbits.RE) / 1e3, 2),
            "pe": r((p / (1 + ecc) - orbits.RE) / 1e3, 2), "inc": r(inc, 4),
            "velocity": direction(vel), "axis": direction(force),
            "target": [target / 1e3, (prog.get("final_perigee") or target) / 1e3,
                       prog.get("target_inclination", 0)],
            "phases": list(res.phases), "events": [[_event_label(k), t] for k, t in ev.items()]}


def _importmap(gltf: bool = False) -> str:
    """three.js and OrbitControls inlined as data: URLs, so the page needs no network
    (``gltf``: also GLTFLoader and the BufferGeometryUtils it imports, about 190 kB more)."""
    def url(name):
        b = resources.files("aerosim.plots").joinpath(f"data/three/{name}").read_bytes()
        return "data:text/javascript;base64," + base64.b64encode(b).decode("ascii")
    imports = {"three": url("three.module.min.js"),
               "three/addons/controls/OrbitControls.js": url("OrbitControls.js")}
    if gltf:
        imports |= {"three/addons/loaders/GLTFLoader.js": url("GLTFLoader.js"),
                    "three/addons/utils/BufferGeometryUtils.js": url("BufferGeometryUtils.js")}
    return json.dumps({"imports": imports}, separators=(",", ":"))


def replay_html(results, site: tuple[float, float], title: str = "Ascent replay",
                subtitle: str = "", theme: str = "dark", nav: str = "") -> str:
    """The replay page as an HTML string (see module docstring). ``nav``: optional navigation
    bar HTML (``aerosim.plots.web.nav``) placed above the replay when it is part of a site."""
    if not isinstance(results, dict):
        results = {"Model": results}
    return ascent_html([{"name": title, "title": title, "subtitle": subtitle, "site": site,
                         "results": results}], title, theme, nav, max_points=4000)


def ascent_html(vehicles: list[dict], title: str = "Rocket ascent", theme: str = "dark",
                nav: str = "", max_points: int = 3000) -> str:
    """One replay page for several vehicles. Each entry: ``name`` (selector), ``title`` and
    ``subtitle`` (heading), ``site`` (lat, lon), ``results`` {model name: AscentResult}, and
    optionally ``key`` (URL hash, default: slug of the name) and ``guide``: waypoints
    [(label, time s, altitude m | None, speed m/s | None)] drawn on the charts.
    Pass target_km for a common circular mission goal when the models use
    different transfer apogees, ``place`` to name the launch site, and ``links``
    [(label, href)] to point at other pages about the same flight. ``key`` also picks the 3D
    launcher from ``aerosim.plots.mission.LAUNCHERS`` (default: Rockot)."""
    T = THEMES[theme]
    rnd = lambda x, s, d: None if x is None else round(x / s, d)
    vs = [{"key": v.get("key") or "".join(c if c.isalnum() else "-" for c in v["name"].lower()),
           "name": v["name"], "title": v.get("title", v["name"]), "sub": v.get("subtitle", ""),
           "site": list(v["site"]), "target_km": v.get("target_km"),
           "place": v.get("place", ""), "links": [list(x) for x in v.get("links", [])],
           "models": [{"name": k, "color": T["series"][i], **_pack(r, max_points)}
                      for i, (k, r) in enumerate(v["results"].items())],
           "guide": [[lab, t, rnd(h, 1e3, 2), rnd(sp, 1e3, 4)] for lab, t, h, sp in v.get("guide", [])]}
          for v in vehicles]
    from aerosim.plots.ascent_closeup import ROCKOT
    from aerosim.plots.web import data_tag, themed
    data = {"vehicles": vs, "coast": coastline(), "theme": {**T, "dark": theme == "dark", "name": theme},
            "dark": theme == "dark", "shapes": {v["key"]: LAUNCHERS[v["key"]] for v in vs if v["key"] in LAUNCHERS},
            "model": ROCKOT, "mu": orbits.MU, "re": orbits.RE}
    page = mission_page(_PAGE, "ascent").replace("__ROCKOT__", asset("rockot.js") + asset("launcher.js"))
    page = page.replace("__TITLE__", html.escape(title)).replace("__HEAD__", html.escape(vs[0]["title"]))
    return (themed(page, theme).replace("__NAV__", nav).replace("__DATA__", data_tag(data))
            .replace("__IMPORTMAP__", _importmap()))


def write_replay(results, path, site: tuple[float, float], title: str = "Ascent replay",
                 subtitle: str = "", theme: str = "dark", nav: str = "") -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(replay_html(results, site, title, subtitle, theme, nav))


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>__CSS__</style></head>
<body>__NAV____SHELL__
<!-- tools -->
<select id="veh" aria-label="Launch vehicle"></select>
<select id="models" aria-label="Model"></select>
<button id="compare" aria-pressed="false">Compare models</button>
<select id="view" aria-label="View">
 <option value="follow">Flight</option><option value="vehicle">Close-up</option>
 <option value="globe">Globe</option><option value="profile">Chart</option>
</select>
<!-- /tools -->
<!-- layers -->
<label><input id="exag" type="checkbox"> Exaggerate altitude ×5</label>
<label><input id="guide" type="checkbox" checked> User guide points on the charts</label>
<!-- /layers -->
<!-- side -->
<div class="tiles" id="tiles"></div>
<div id="orbitCard"><h2>Progress to orbit<span id="target"></span></h2>
<div id="goals"></div><div id="verdict"></div></div>
<h3>Altitude (km)</h3><div class="legend" id="lg1"></div><canvas class="chart" id="c1"></canvas>
<h3>Speed over ground (km/s)</h3><div class="legend" id="lg2"></div><canvas class="chart" id="c2"></canvas>
<div id="readout"></div>
<p class="links" id="links"></p>
<details id="details"><summary>Details</summary>
<h3>Flight data</h3><table id="readings"></table>
<h3>Orbit if the engine stopped now</h3><table id="progress"></table>
<p class="note">A negative low point means the path meets the ground. Orbital speed includes the Earth's rotation. Its target is the speed of a circular orbit at the target height. Orbital heights use the equatorial radius.</p>
<p class="note" id="modelNote"></p>
</details>
<!-- /side -->
<!-- help -->
<p>Flight watches from the side, so height on screen is height above the ground. The view widens as the rocket climbs. Close-up stays with the rocket, Globe lets you turn the Earth, and Chart plots altitude against distance.</p>
<p>Compare models flies both simulations together. In the tables, Δ is the second model minus the first. Hollow circles on the charts are the user guide's own figures. Select any point on a chart to go there.</p>
<!-- /help -->
__DATA__
<script type="importmap">__IMPORTMAP__</script>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
__DECK__
__ROCKOT__
__VIEWER__
</script></body></html>
"""
