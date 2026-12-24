"""Copy CadStudio's F-16C into ``aerosim/plots/data/f16/f16.glb``, the model the flight pages draw.

    python scripts/bake_f16_model.py [path/to/f16.step or .glb]

Only needed after the CAD model has changed: the pages read the committed copy, so AeroSim builds and
runs without CadStudio. Source: ``../CadStudio/models/f16/src/f16.py`` (build123d), built to
``STEP/f16.step`` there with ``cad run``. The STEP is meshed here through the same ``cad`` command.

``bake`` serves both aircraft (see ``bake_burevestnik_model.py``). It drops named parts nobody can see,
turns small screws into plain discs, thins dense meshes, merges the parts of each paint, and writes a quantized GLB
(KHR_mesh_quantization: 16-bit positions, 8-bit normals) in the pages' frame: nose +x, up +y, right wing
+z, metres, true size, origin at the centre of gravity of the JSBSim model that flies it.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CADSTUDIO = ROOT.parent / "CadStudio" / "models"
DATA = ROOT / "aerosim" / "plots" / "data"
SRC = CADSTUDIO / "f16" / "STEP" / "f16.step"
LENGTH = 15060.0                    # mm, pitot tip to fin tip; the CAD model is centred on it
# mm aft of the pitot tip and above the engine axis: 35 % of the mean chord, where the F-16's aerodynamic data
# are referred to, less the 3.5 in by which JSBSim's centre of gravity lies ahead of that point
CG = (8930.0, -70.0)
TOLERANCE, ANGLE = 3.0, 20.0        # mm, degrees
_TYPES = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5122: "<i2", 5121: "u1", 5120: "i1"}
_SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
_NORM = {5121: 255.0, 5123: 65535.0, 5120: 127.0, 5122: 32767.0}


def _local(n: dict) -> np.ndarray:
    """A glTF node's own 4x4 transform."""
    if "matrix" in n:
        return np.array(n["matrix"], float).reshape(4, 4).T
    M = np.eye(4)
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        M[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    S = np.diag([*n.get("scale", [1, 1, 1]), 1.0])
    T = np.eye(4)
    T[:3, 3] = n.get("translation", [0, 0, 0])
    return T @ M @ S


def read_parts(glb: bytes) -> list[dict]:
    """Every mesh of a GLB in world coordinates: name path, material, vertices, normals, triangles."""
    n = struct.unpack_from("<I", glb, 12)[0]
    g, buf = json.loads(glb[20:20 + n]), glb[20 + n + 8:]

    def acc(i):
        a = g["accessors"][i]
        v, k, dt = g["bufferViews"][a["bufferView"]], _SIZES[a["type"]], np.dtype(_TYPES[a["componentType"]])
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        arr = np.ndarray((a["count"], k), dt, buf, off, (v.get("byteStride") or k * dt.itemsize, dt.itemsize))
        return arr.astype(float) / (_NORM[a["componentType"]] if a.get("normalized") else 1.0)

    out = []

    def walk(i, P, path):
        node = g["nodes"][i]
        W, path = P @ _local(node), f"{path}/{node.get('name', '')}"
        for p in g["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
            v = (np.c_[acc(p["attributes"]["POSITION"]), np.ones(g["accessors"][p["attributes"]["POSITION"]]["count"])] @ W.T)[:, :3]
            nr = acc(p["attributes"]["NORMAL"]) @ np.linalg.inv(W[:3, :3])
            nr /= np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-12)
            tri = acc(p["indices"])[:, 0].astype(np.int64).reshape(-1, 3)
            face = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
            back = (face * nr[tri].sum(1)).sum(1) < 0              # mirrored parts: keep the winding outward
            tri[back] = tri[back][:, ::-1]
            out.append({"path": path, "material": g["materials"][p["material"]], "v": v, "n": nr, "tri": tri})
        for c in node.get("children", []):
            walk(c, W, path)

    for r in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4), "")
    return out


def _disc(part: dict, sides: int = 10) -> dict:
    """A small round part as a plain disc with the same axis, radius and height."""
    v, tri = part["v"], part["tri"]
    face = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
    area = np.linalg.norm(face, axis=1)
    keep = area > 0
    unit = face[keep] / area[keep, None]
    w, E = np.linalg.eigh((unit * area[keep, None]).T @ unit)
    axis = E[:, int(np.argmax(np.abs(w - np.median(w))))]          # round: the other two are equal
    mid = (v.min(0) + v.max(0)) / 2
    along = (v - mid) @ axis
    r = np.linalg.norm((v - mid) - along[:, None] * axis, axis=1).max()
    a = np.cross(axis, np.eye(3)[int(np.argmin(np.abs(axis)))])
    a /= np.linalg.norm(a)
    b = np.cross(axis, a)
    t = np.arange(sides) * 2 * np.pi / sides
    out = np.cos(t)[:, None] * a + np.sin(t)[:, None] * b
    lo, hi = mid + out * r + axis * along.min(), mid + out * r + axis * along.max()
    i, j = np.arange(sides), (np.arange(sides) + 1) % sides
    fan = np.c_[np.zeros(sides - 2, int), i[1:-1], i[1:-1] + 1]
    flat = np.tile(axis, (sides, 1))
    return {**part, "v": np.vstack([hi, lo, hi, lo]), "n": np.vstack([flat, -flat, out, out]),
            "tri": np.vstack([fan, fan[:, ::-1] + sides, np.c_[i + 3 * sides, j + 3 * sides, j + 2 * sides],
                              np.c_[i + 3 * sides, j + 2 * sides, i + 2 * sides]])}


def _thin(part: dict) -> dict:
    """The part with fewer triangles: inside each smooth face, vertices of one small cell that also face nearly
    the same way become the one of them nearest their mean. Edges stay as they are, so panel gaps and outlines
    do not move, and what is left are the CAD surface's own points and normals."""
    v, n, tri = part["v"], part["n"], part["tri"]
    cell = min(np.linalg.norm(np.ptp(v, axis=0)) / 25, 0.08)
    e = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    pair, times = np.unique(e, axis=0, return_counts=True)
    edge = np.zeros(len(v), bool)
    edge[pair[times == 1]] = True                                  # vertices are not shared between CAD faces
    key = np.c_[np.floor(v / cell), np.round(n / 0.35), np.where(edge, np.arange(len(v)) + 1, 0)].astype(np.int64)
    _, group = np.unique(key, axis=0, return_inverse=True)
    group = group.reshape(-1)
    count = np.bincount(group)
    mean = np.stack([np.bincount(group, v[:, k]) for k in range(3)], 1) / count[:, None]
    order = np.lexsort((np.linalg.norm(v - mean[group], axis=1), group))
    pick = order[np.r_[0, np.cumsum(count)[:-1]]]                  # the first of each group: nearest the mean
    tri = pick[group][tri]
    tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])]
    face = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
    tri = tri[(face * n[tri].sum(1)).sum(1) > 0]                   # none folded over
    used, index = np.unique(tri, return_inverse=True)
    return {**part, "v": v[used], "n": n[used], "tri": index.reshape(-1, 3)}


def mesh_step(step: Path, folder: Path, tolerance: float, angle: float) -> Path:
    """Mesh a STEP to a GLB with CadStudio's ``cad`` command (parts keep their names and paints)."""
    cad = shutil.which("cad")
    if not cad:
        raise SystemExit("the `cad` command (text-to-cad) is not on PATH; pass a .glb instead")
    out = folder / "mesh.glb"
    subprocess.run([cad, "step", "export", str(step), str(out), "--tolerance", str(tolerance), "--angle", str(angle)],
                   check=True, stdout=subprocess.DEVNULL)
    return out


def bake(src: Path, out: Path, *, name: str, length: float, cg: tuple[float, float], source: str,
         skip: str = "", discs: str = "", thin: str = "", tolerance: float = TOLERANCE, angle: float = ANGLE) -> Path:
    """Write the local copy of a CadStudio model (nose toward -X, up +Z, mm, centred on ``length``)."""
    if not src.is_file():
        raise SystemExit(f"{src} not found: build the model in CadStudio first (`cad run`), or pass its file")
    with tempfile.TemporaryDirectory() as tmp:
        glb = src if src.suffix.lower() == ".glb" else mesh_step(src, Path(tmp), tolerance, angle)
        parts = read_parts(glb.read_bytes())
    parts = [p for p in parts if not (skip and re.search(skip, p["path"]))]
    parts = [_disc(p) if discs and re.search(discs, p["path"]) else p for p in parts]
    parts = [_thin(p) if thin and re.search(thin, p["path"]) else p for p in parts]
    origin = np.array([(cg[0] - length / 2) / 1000, cg[1] / 1000, 0.0])
    paints: dict[str, list] = {}
    for p in parts:
        p["v"] = (p["v"] - origin) * [-1, 1, -1]                   # half a turn: the CAD nose points aft here
        p["n"] = p["n"] * [-1, 1, -1]
        paints.setdefault(json.dumps(p["material"], sort_keys=True), []).append(p)
    allv = np.vstack([p["v"] for p in parts])
    scale = float(np.abs(allv).max())

    blob, views, accessors, prims, materials = bytearray(), [], [], [], []

    def add(arr: np.ndarray, target: int, comp: int, typ: str, count: int, stride: int = 0, **more) -> int:
        blob.extend(b"\0" * (-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes, "target": target,
                      **({"byteStride": stride} if stride else {})})
        blob.extend(arr.tobytes())
        accessors.append({"bufferView": len(views) - 1, "componentType": comp, "count": count, "type": typ, **more})
        return len(accessors) - 1

    vertices = triangles = 0
    for key, group in paints.items():
        start = np.cumsum([0] + [len(p["v"]) for p in group])
        v, nr = np.vstack([p["v"] for p in group]), np.vstack([p["n"] for p in group])
        tri = np.vstack([p["tri"] + k for p, k in zip(group, start)])
        row = np.c_[np.round(v / scale * 32767), np.round(nr * 127)].astype("<i2")
        row, index = np.unique(row, axis=0, return_inverse=True)   # weld vertices that land together
        tri = index.reshape(-1)[tri]
        tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])]
        pos, nrm = np.zeros((len(row), 4), "<i2"), np.zeros((len(row), 4), "i1")
        pos[:, :3], nrm[:, :3] = row[:, :3], row[:, 3:]
        q = pos[:, :3] / 32767
        wide = len(row) > 65535
        prims.append({"attributes": {
            "POSITION": add(pos, 34962, 5122, "VEC3", len(row), 8, normalized=True, min=q.min(0).tolist(), max=q.max(0).tolist()),
            "NORMAL": add(nrm, 34962, 5120, "VEC3", len(row), 4, normalized=True)},
            "indices": add(tri.astype("<u4" if wide else "<u2"), 34963, 5125 if wide else 5123, "SCALAR", tri.size),
            "material": len(materials)})
        m = json.loads(key)
        pbr = m.get("pbrMetallicRoughness", {})
        colour = pbr.get("baseColorFactor", [1, 1, 1, 1])
        materials.append({"name": m.get("name", "paint"), "pbrMetallicRoughness": {
            "baseColorFactor": [round(c, 4) for c in colour], "roughnessFactor": round(pbr.get("roughnessFactor", 1), 3),
            "metallicFactor": min(pbr.get("metallicFactor", 1), 0.2)},   # the pages have no reflections: metal would go black
            **({"alphaMode": "BLEND"} if colour[3] < 1 else {})})
        vertices, triangles = vertices + len(row), triangles + len(tri)

    doc = {"asset": {"version": "2.0", "generator": "AeroSim " + Path(sys.argv[0]).name, "extras": {
        "source": source, "sha256": hashlib.sha256(src.read_bytes()).hexdigest(), "file": src.name}},
        "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"],
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0, "scale": [scale] * 3}],
        "meshes": [{"name": name, "primitives": prims}], "materials": materials, "accessors": accessors,
        "bufferViews": views, "buffers": [{"byteLength": len(blob) + (-len(blob) % 4)}]}
    blob.extend(b"\0" * (-len(blob) % 4))
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    data = (struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js
            + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"wrote {out} ({len(data) / 1e3:.0f} kB): length {np.ptp(allv[:, 0]):.2f} m, span {np.ptp(allv[:, 2]):.2f} m, "
          f"{vertices} vertices, {triangles} triangles, {len(materials)} paints")
    return out


if __name__ == "__main__":
    bake(Path(sys.argv[1]) if len(sys.argv) > 1 else SRC, DATA / "f16" / "f16.glb", name="F-16C", length=LENGTH, cg=CG,
         thin="^(?!.*canopy)",      # on the see-through glass every small overlap would show
         source="CadStudio models/f16/src/f16.py")
