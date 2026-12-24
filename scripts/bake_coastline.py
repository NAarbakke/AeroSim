"""Pack Natural Earth's 1:50m coastline (public domain) for the 3D viewers.

    python scripts/bake_coastline.py ne_50m_coastline.geojson

Source: https://github.com/nvkelso/natural-earth-vector (geojson/ne_50m_coastline.geojson).
Each line is stored as [lon, lat, dlon, dlat, ...] in 1/200 degree, which keeps every viewer page
about 1 MB smaller than plain coordinates. ``aerosim.plots.mission.coastline`` reads the result and
``globe.js`` decodes it.
"""
import json
import sys
from pathlib import Path

SCALE = 200
OUT = Path(__file__).resolve().parents[1] / "aerosim/plots/data/coastline_50m.json"


def pack(points):
    out, last = [], (0, 0)
    for lon, lat in points:
        q = (round(lon * SCALE), round(lat * SCALE))
        if not out or q != last:
            out += [q[0] - last[0], q[1] - last[1]]
            last = q
    return out


def main(src):
    lines = []
    for f in json.loads(Path(src).read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        lines += [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
    packed = [p for p in map(pack, lines) if len(p) > 4]
    OUT.write_text(json.dumps({"source": "Natural Earth 1:50m coastline, public domain", "scale": SCALE,
                               "lines": packed}, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"{len(packed)} lines, {sum(map(len, packed)) // 2} points, {OUT.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main(sys.argv[1])
