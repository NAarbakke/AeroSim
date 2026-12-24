"""Shared interface for the offline ascent and orbit viewers."""
import json
from importlib import resources


def asset(name: str) -> str:
    return resources.files("aerosim.plots").joinpath(f"data/mission/{name}").read_text("utf-8")


def coastline() -> dict:
    """Packed 1:50m coastline for ``globe.js`` (see ``scripts/bake_coastline.py``)."""
    d = json.loads(resources.files("aerosim.plots").joinpath("data/coastline_50m.json").read_text("utf-8"))
    return {"scale": d["scale"], "lines": d["lines"]}


# Launcher proportions for the 3D stack (m), nose up. Each stage: length ``l`` including its
# interstage, diameter ``d``, nozzle count ``n`` and exit radius ``re``. ``upper`` is the last stage,
# carried under the fairing. Overall lengths and diameters come from the user guides in
# ``data/vehicles``; values marked [ext] are public knowledge, good enough for a picture only.
LAUNCHERS = {
    # 29.2 m with the long head section, 2.5 m [UM s 2]; stages as Rockot (same RS-18 hardware)
    "strela": {"stages": [{"l": 17.4, "d": 2.5, "n": 4, "re": 0.36}, {"l": 3.9, "d": 2.5, "n": 1, "re": 0.42}],
               "upper": {"l": 0.8, "d": 2.2, "re": 0.15},
               "fairing": {"l": 7.9, "d": 2.4, "nose": 5.2},
               "body": "#6c7560", "dark": "#3f463a", "band": "#8a3b2e"},
    # head module 5.25 m, 3.0 m [UG s 4.4]; 34.3 m overall and the stage split [ext]
    "dnepr": {"stages": [{"l": 22.3, "d": 3.0, "n": 4, "re": 0.55}, {"l": 5.7, "d": 3.0, "n": 1, "re": 0.6}],
              "upper": {"l": 1.05, "d": 2.9, "re": 0.2},
              "fairing": {"l": 6.3, "d": 3.0, "nose": 3.9},
              "body": "#4d5a4a", "dark": "#2c332b", "band": "#c9ccc4"},
    # stage 1 25.72 m, stage 2 7.757 m, fairing 8.368 m, all 3.35 m; CTS 1.5 m x 2.7 m [UM t 2-1, s 4.1]
    "long-march-2c": {"stages": [{"l": 25.72, "d": 3.35, "n": 4, "re": 0.6}, {"l": 7.757, "d": 3.35, "n": 1, "re": 0.7}],
                      "upper": {"l": 1.5, "d": 2.7, "re": 0.2},
                      "fairing": {"l": 8.368, "d": 3.35, "nose": 4.4},
                      "body": "#e6e8ea", "dark": "#9aa1a8", "band": "#2b4a86"},
    # 22.7 m overall, 1.8 m at most [UH s 1.1]; stage lengths and upper diameters [ext]
    "start1": {"stages": [{"l": 8.1, "d": 1.8, "n": 1, "re": 0.6}, {"l": 4.6, "d": 1.55, "n": 1, "re": 0.5},
                          {"l": 3.9, "d": 1.34, "n": 1, "re": 0.42}],
               "upper": {"l": 2.3, "d": 1.2, "re": 0.3},
               "fairing": {"l": 6.1, "d": 1.4, "nose": 3.0},
               "body": "#55603f", "dark": "#2f3626", "band": "#d9d4c3"},
}


def mission_page(page: str, kind: str) -> str:
    from aerosim.plots.web import CSS
    shell = asset("mission.html")
    for slot in ("tools", "layers", "side", "help"):
        start, rest = page.split(f"<!-- {slot} -->", 1)
        contents, end = rest.split(f"<!-- /{slot} -->", 1)
        page = start + end
        shell = shell.replace(f"@{slot}@", contents.strip())
    return (page.replace("__SHELL__", shell)
            .replace("__CSS__", CSS + asset("mission.css"))
            .replace("__DECK__", asset("mission.js") + asset("globe.js") + asset("scene.js"))
            .replace("__VIEWER__", asset(f"{kind}.js")))
