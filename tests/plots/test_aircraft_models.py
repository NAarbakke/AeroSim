"""The two aircraft copied from CadStudio: AeroSim's own files, true size, the right way round."""

import hashlib
import importlib.util
import json
import struct
from pathlib import Path

import numpy as np
import pytest

from aerosim.plots import terrain_site as ts

ROOT = Path(__file__).resolve().parents[2]
SIZE = {"f16": (15.06, 9.96), "burevestnik": (8.0, 4.8)}      # length and span of the CAD models, m


def _load(name):
    glb = (ROOT / "aerosim" / "plots" / "data" / name / f"{name}.glb").read_bytes()
    n = struct.unpack_from("<I", glb, 12)[0]
    doc = json.loads(glb[20:20 + n])
    return doc, ts._positions(doc, glb[20 + n + 8:])


@pytest.fixture(scope="module")
def bake():
    spec = importlib.util.spec_from_file_location("bake_f16_model", ROOT / "scripts" / "bake_f16_model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("name", SIZE)
def test_local_copy_has_the_cad_models_size_and_heading(name):
    doc, P = _load(name)
    length, span = SIZE[name]
    assert np.ptp(P[:, 0]) == pytest.approx(length, abs=0.02)
    assert np.ptp(P[:, 2]) == pytest.approx(span, abs=0.02)
    assert abs(P[:, 2].max() + P[:, 2].min()) < 0.02                       # symmetric about the centre plane
    front, back = P[P[:, 0] > P[:, 0].max() - 0.3], P[P[:, 0] < P[:, 0].min() + 1.0]
    assert np.ptp(front[:, 2]) < 0.6 < np.ptp(back[:, 2])                  # slender nose at +x, tail surfaces at -x
    fin = P[:, 1].max() if ts.CRAFTS[name]["fin"] == "up" else -P[:, 1].min()
    assert fin > 1.5 * (-P[:, 1].min() if ts.CRAFTS[name]["fin"] == "up" else P[:, 1].max())     # right way up
    assert doc["asset"]["extras"]["source"].startswith("CadStudio models/")


@pytest.mark.parametrize("name", SIZE)
def test_exhaust_starts_at_the_nozzle(name):
    """The glow's anchor lies inside the ring of the nozzle's rim, not at the aftmost tail surface."""
    _, P = _load(name)
    c = ts.CRAFTS[name]
    x, y = c["nozzle"]
    r = np.hypot(P[:, 1] - y, P[:, 2])
    rim = P[(np.abs(P[:, 0] - x) < 0.03) & (r < 0.6)]
    assert len(rim) > 20
    assert rim[:, 1].mean() == pytest.approx(y, abs=0.04) and abs(rim[:, 2].mean()) < 0.03
    assert c["glow"][0] < np.hypot(rim[:, 1] - y, rim[:, 2]).max()


def test_f16_cockpit_shows_through_the_glass(bake):
    parts = {p["material"]["name"]: p for p in bake.read_parts((ROOT / "aerosim/plots/data/f16/f16.glb").read_bytes())}
    glass, suit = parts["Tinted canopy"], parts["Olive paint"]
    assert glass["material"].get("alphaMode") == "BLEND"
    assert glass["material"]["pbrMetallicRoughness"]["baseColorFactor"][3] < 0.6
    head = np.array([ts.CRAFTS["f16"]["eye"]])
    assert (glass["v"].min(0) < head).all() and (head < glass["v"].max(0)).all()     # the nose camera sits under it
    assert np.linalg.norm(suit["v"] - head, axis=1).min() < 0.8                      # with the pilot


def test_pages_carry_the_models_themselves():
    """Nothing is read from CadStudio when a page is built or opened."""
    for path in (ROOT / "aerosim").rglob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            assert not ("CadStudio" in line and ("Path(" in line or "open(" in line or "read_" in line)), path
    from aerosim.plots import site
    t = np.linspace(0, 10, 11)
    page = site.scene_replay_html(
        [{"name": "a", "t": t, "pos": np.c_[t * 200, t * 0, t * 0 + 1000], "channels": {"alt": t * 0 + 1000}, "events": [],
          "attitude": {"pitch": t * 0, "roll": t * 0, "heading": t * 0 + 90}}],
        "x", cards=[{"k": "alt", "label": "alt", "d": 0}], charts=[{"k": "alt", "label": "alt"}],
        body="aircraft", vehicle={"length": 15.06, "diameter": 1.2})
    assert "three/addons/loaders/GLTFLoader.js" in page and '"glb":"Z2xURg' in page
    assert "__LOADER__" not in page


def test_bake_writes_a_faithful_copy(tmp_path, bake):
    """A small CAD-style GLB (nose toward -X, up +Z, mm) goes through the bake with its place, side, normals and paint."""
    v = np.array([[-500, 0, 0], [400, -300, 0], [400, 300, 0], [500, 0, 200]], "<f4")
    tri = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], "<u4")
    P = v[tri].reshape(-1, 3)
    N = np.repeat(np.cross(P[1::3] - P[::3], P[2::3] - P[::3]), 3, axis=0)
    N = (N / np.linalg.norm(N, axis=1, keepdims=True)).astype("<f4")
    idx = np.arange(12, dtype="<u4")
    blob = P.tobytes() + N.tobytes() + idx.tobytes()
    s = 0.5 ** 0.5
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"rotation": [-s, 0, 0, s], "scale": [0.001] * 3, "children": [1, 2]},
                     {"name": "body", "mesh": 0}, {"name": "hidden_gear", "mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}],
           "materials": [{"name": "Glass", "alphaMode": "BLEND",
                          "pbrMetallicRoughness": {"baseColorFactor": [0.2, 0.3, 0.4, 0.38], "metallicFactor": 1.0}}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 12, "type": "VEC3"},
                         {"bufferView": 1, "componentType": 5126, "count": 12, "type": "VEC3"},
                         {"bufferView": 2, "componentType": 5125, "count": 12, "type": "SCALAR"}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 144}, {"buffer": 0, "byteOffset": 144, "byteLength": 144},
                           {"buffer": 0, "byteOffset": 288, "byteLength": 48}], "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    src = tmp_path / "part.glb"
    src.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js
                    + struct.pack("<II", len(blob), 0x004E4942) + blob)
    out = bake.bake(src, tmp_path / "out.glb", name="part", length=1000.0, cg=(600.0, 50.0), source="test", skip="hidden")
    (part,) = bake.read_parts(out.read_bytes())                            # the hidden part is gone
    # nose tip 0.6 m ahead of the CG and 0.05 below it; port (-Y) becomes -z; the top stays up
    want = np.array([[0.6, -0.05, 0], [-0.3, -0.05, -0.3], [-0.3, -0.05, 0.3], [-0.4, 0.15, 0]])
    assert all(np.linalg.norm(part["v"] - w, axis=1).min() < 1e-4 for w in want) and len(part["tri"]) == 4
    a, b, c = (part["v"][part["tri"][:, k]] for k in range(3))
    face = np.cross(b - a, c - a)
    assert ((face * part["n"][part["tri"][:, 0]]).sum(1) > 0).all()        # still facing outward
    assert (face * (a - part["v"].mean(0))).sum(1).min() > 0
    m = part["material"]
    assert m["alphaMode"] == "BLEND" and m["pbrMetallicRoughness"]["baseColorFactor"][3] == 0.38
    extras = json.loads(out.read_bytes()[20:].split(b"\0")[0][:struct.unpack_from("<I", out.read_bytes(), 12)[0]])["asset"]["extras"]
    assert extras["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()


def test_screws_become_discs_of_the_same_size(bake):
    t = np.arange(16) * np.pi / 8
    ring = np.c_[4 * np.cos(t), 4 * np.sin(t)]
    v = np.vstack([np.c_[ring, np.full(16, 0.0)], np.c_[ring, np.full(16, 3.0)]]) + [10, 20, 30]
    i, j = np.arange(16), (np.arange(16) + 1) % 16
    fan = np.c_[np.zeros(14, int), i[1:-1], i[1:-1] + 1]
    tri = np.vstack([fan[:, ::-1], fan + 16, np.c_[i, j, j + 16], np.c_[i, j + 16, i + 16]])
    d = bake._disc({"v": v, "n": np.zeros_like(v), "tri": tri, "path": "", "material": {}})
    assert len(d["tri"]) == 36
    assert np.allclose([d["v"][:, 2].min(), d["v"][:, 2].max()], [30, 33])
    assert np.linalg.norm(d["v"][:, :2] - [10, 20], axis=1).max() == pytest.approx(4)
    a, b, c = (d["v"][d["tri"][:, k]] for k in range(3))
    face = np.cross(b - a, c - a)
    assert ((face * d["n"][d["tri"][:, 0]]).sum(1) > 0).all()


def test_thinning_keeps_the_outline_and_the_surface(bake):
    """A finely meshed quarter tube: far fewer triangles, the open edge untouched, every point still on the tube."""
    a, x = np.meshgrid(np.linspace(0, np.pi / 2, 81), np.linspace(0, 2, 81), indexing="ij")
    n = np.stack([0 * a, np.cos(a), np.sin(a)], -1).reshape(-1, 3)
    v = n * 0.5 + np.c_[x.ravel(), x.ravel() * 0, x.ravel() * 0]
    i = np.arange(81 * 81).reshape(81, 81)
    q = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    tri = np.vstack([q[:, [0, 2, 1]], q[:, [0, 3, 2]]])
    if (np.cross(v[tri[0, 1]] - v[tri[0, 0]], v[tri[0, 2]] - v[tri[0, 0]]) @ n[tri[0, 0]]) < 0:
        tri = tri[:, ::-1]
    p = bake._thin({"v": v, "n": n, "tri": tri, "path": "", "material": {}})
    assert len(p["tri"]) < 0.4 * len(tri)
    rim = np.zeros((81, 81), bool)
    rim[[0, -1]] = rim[:, [0, -1]] = True
    assert set(map(tuple, v[rim.ravel()])) <= set(map(tuple, p["v"]))
    assert np.allclose(np.hypot(p["v"][:, 1], p["v"][:, 2]), 0.5)

    def area(m):
        k = m["v"][m["tri"]]
        return np.linalg.norm(np.cross(k[:, 1] - k[:, 0], k[:, 2] - k[:, 0]), axis=1).sum() / 2
    assert area(p) == pytest.approx(np.pi / 2, rel=0.02)
