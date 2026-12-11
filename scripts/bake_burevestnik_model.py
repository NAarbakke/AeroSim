"""Bake the Burevestnik glTF used by the terrain-flight pages into
``aerosim/plots/data/burevestnik/burevestnik.glb``.

    python scripts/bake_burevestnik_model.py [path/to/burevestnik-cruise.glb]

Source: the procedural cruise model of the AnimationStudio project next to this one
(``../AnimationStudio/blender/burevestnik/burevestnik.py``, which writes
``blender/burevestnik/out/burevestnik-cruise.glb``): wings and tails deployed, painted, ambient
occlusion baked into the vertex colours. Its outer proportions follow Hecla & Kemp's
photogrammetry (Table 1); the details are visual interpretation.

This merges the parts into one mesh with one double-sided material that takes the vertex
colours, keeps the film's frame (nose +x, up +y, right wing +z, metres, true size: 9.51 m long,
5.6 m span) and moves the origin to the centre of gravity of AeroSim's JSBSim model (0.43 m
ahead of the film's origin, which is mid-length). Vertex data are quantized
(KHR_mesh_quantization: 16-bit positions under a node scale, 8-bit normals and colours), so the
pages carry about half a megabyte.
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bake_f16_model import _local  # node transform, shared with the F-16 bake

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT.parent / "AnimationStudio" / "blender" / "burevestnik" / "out" / "burevestnik-cruise.glb"
OUT = ROOT / "aerosim" / "plots" / "data" / "burevestnik" / "burevestnik.glb"
CG_X = 0.43             # m ahead of the film's origin: the JSBSim model's CG (structural x 4.325 m)
_DT = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5122: "<i2", 5121: "u1", 5120: "i1"}
_NORM = {5121: 255.0, 5123: 65535.0, 5120: 127.0, 5122: 32767.0}


def _read(glb: bytes) -> tuple[dict, bytes]:
    n = struct.unpack_from("<I", glb, 12)[0]
    doc = json.loads(glb[20:20 + n])
    return doc, glb[20 + n + 8:]


def bake(src: Path = SRC, out: Path = OUT) -> Path:
    g, buf = _read(src.read_bytes())

    def acc(i):
        a = g["accessors"][i]
        bv = g["bufferViews"][a["bufferView"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        dt = np.dtype(_DT[a["componentType"]])
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride") or n * dt.itemsize
        arr = np.ndarray((a["count"], n), dt, buf, off, (stride, dt.itemsize)).astype(float)
        if a.get("normalized"):
            arr /= _NORM[a["componentType"]]
        return arr if n > 1 else arr[:, 0]

    V, N, C, I = [], [], [], []
    count = 0

    def walk(i, P):
        nonlocal count
        node = g["nodes"][i]
        W = P @ _local(node)
        if "mesh" in node:
            for p in g["meshes"][node["mesh"]]["primitives"]:
                v = acc(p["attributes"]["POSITION"])
                nr = acc(p["attributes"]["NORMAL"])
                col = acc(p["attributes"]["COLOR_0"])[:, :3]
                idx = acc(p["indices"]).astype(np.int64)
                v = (np.c_[v, np.ones(len(v))] @ W.T)[:, :3]
                nr = nr @ np.linalg.inv(W[:3, :3])
                nr /= np.linalg.norm(nr, axis=1, keepdims=True)
                V.append(v), N.append(nr), C.append(col), I.append(idx + count)
                count += len(v)
        for c in node.get("children", []):
            walk(c, W)

    for r in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    v = np.vstack(V) - [CG_X, 0.0, 0.0]
    nr, col, idx = np.vstack(N), np.clip(np.vstack(C), 0, 1), np.concatenate(I)
    if count >= 65536:
        raise ValueError(f"{count} vertices: too many for 16-bit indices")
    scale = float(np.abs(v).max())
    pos = np.zeros((count, 4), "<i2")                     # 16-bit, padded to 8 bytes a vertex
    pos[:, :3] = np.round(v / scale * 32767)
    nrm = np.zeros((count, 4), "i1")
    nrm[:, :3] = np.round(nr * 127)
    rgb = np.ones((count, 4), "u1") * 255
    rgb[:, :3] = np.round(col * 255)

    blob, views, accessors = bytearray(), [], []

    def add(arr: np.ndarray, target: int, comp: int, typ: str, count_: int, stride: int | None = None,
            normalized: bool = False, minmax=None) -> int:
        while len(blob) % 4:
            blob.append(0)
        view = {"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes, "target": target}
        if stride:
            view["byteStride"] = stride
        views.append(view)
        blob.extend(arr.tobytes())
        a = {"bufferView": len(views) - 1, "componentType": comp, "count": count_, "type": typ}
        if normalized:
            a["normalized"] = True
        if minmax:
            a["min"], a["max"] = minmax
        accessors.append(a)
        return len(accessors) - 1

    q = pos[:, :3].astype(float) / 32767
    prim = {"attributes": {
        "POSITION": add(pos, 34962, 5122, "VEC3", count, 8, True, (q.min(0).tolist(), q.max(0).tolist())),
        "NORMAL": add(nrm, 34962, 5120, "VEC3", count, 4, True),
        "COLOR_0": add(rgb, 34962, 5121, "VEC4", count, 4, True)},
        "indices": add(idx.astype("<u2"), 34963, 5123, "SCALAR", len(idx)), "material": 0}
    doc = {"asset": {"version": "2.0", "generator": "AeroSim bake_burevestnik_model.py",
                     "extras": {"source": "AnimationStudio blender/burevestnik/burevestnik.py (cruise model)",
                                "modified": "parts merged, origin moved to the JSBSim model's CG, quantized"}},
           "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"],
           "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": "Burevestnik", "mesh": 0, "scale": [scale] * 3}],
           "meshes": [{"name": "Burevestnik", "primitives": [prim]}],
           "materials": [{"name": "paint", "doubleSided": True,
                          "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.05,
                                                   "roughnessFactor": 0.58}}],
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob += b"\0" * (-len(blob) % 4)
    glb = (struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob))
           + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + blob)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(glb)
    print(f"wrote {out} ({len(glb) / 1e3:.0f} kB): length {np.ptp(v[:, 0]):.2f} m, span {np.ptp(v[:, 2]):.2f} m, "
          f"{count} vertices, {len(idx) // 3} triangles")
    return out


if __name__ == "__main__":
    bake(Path(sys.argv[1]) if len(sys.argv) > 1 else SRC)
