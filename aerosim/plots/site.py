"""AeroSim results site: 3D flight replays in a local frame, an engines page and a hub, all in
the style of the 3D ascent replay (``replay.py``) and all working offline.

    scene_replay_html(models, title, cards, charts, body="booster")   # landing, aircraft, rocket
    engines_html(data)                                                # cycles, regen, hybrid, ...
    hub_html(entries)                                                 # index of the pages

``models`` for a replay: [{"name", "t", "pos" (n, 3) m east-north-up, "channels": {key: array},
"events": [(label, t)], optional "attitude": {"pitch", "roll", "heading"} deg arrays (aircraft),
optional "throttle" 0..1 array and "thrust_dir" (n, 3) unit vectors (rocket plume)}].
"""

from __future__ import annotations

import html

import numpy as np

from aerosim.plots.style import THEMES
from aerosim.plots.web import CHART_JS, CSS, data_tag, importmap_tag, nav, theme_tag, themed

# nav bar labels, kept short so the bar fits one row on a desktop screen
PAGES = [("Overview", "index.html"), ("Ascent", "ascent.html"), ("Rockot data", "rockot-data.html"),
         ("Rockot close-up", "rockot-closeup.html"), ("Orbit", "orbit.html"),
         ("Landing", "landing.html"), ("F-16", "f16.html"), ("Terrain", "terrain.html"),
         ("Hybrid", "hybrid.html"), ("Engines", "engines.html"), ("Engine models", "engines3d.html"),
         ("Turbojet", "turbojet.html")]
# browser-tab titles: "AeroSim · <name>"
PAGE_TITLES = {"index.html": "Results", "ascent.html": "Rocket ascent", "rockot-data.html": "Rockot flight data",
               "rockot-closeup.html": "Rockot close-up", "orbit.html": "Satellite orbit",
               "landing.html": "Booster landing", "f16.html": "F-16 flight", "terrain.html": "Terrain flights",
               "hybrid.html": "Hybrid sounding rocket", "engines.html": "Engines",
               "engines3d.html": "Engine models", "turbojet.html": "Turbojet flow path"}


def retitle(text: str, href: str, name: str | None = None) -> str:
    """Give a written page the site's uniform ``<title>``: "AeroSim · <name>" (``name`` defaults
    to the page's entry in PAGE_TITLES; pages not listed keep their own title)."""
    import re
    name = name or PAGE_TITLES.get(href)
    if not name:
        return text
    return re.sub(r"<title>.*?</title>", lambda _m: f"<title>AeroSim · {html.escape(name)}</title>", text,
                  count=1, flags=re.DOTALL)


def _r(a, d):
    return np.round(np.asarray(a, float), d).tolist()


def _thin(n: int, max_points: int) -> np.ndarray:
    return np.unique(np.r_[np.linspace(0, n - 1, min(n, max_points)).astype(int), n - 1])


def _pack_model(m: dict, color: str, max_points: int = 3000) -> dict:
    t = np.asarray(m["t"], float)
    idx = _thin(t.size, max_points)
    pos = np.asarray(m["pos"], float)[idx]
    out = {"name": m["name"], "color": color, "t": _r(t[idx], 3),
           "x": _r(pos[:, 0], 2), "y": _r(pos[:, 1], 2), "z": _r(pos[:, 2], 2),
           "ch": {k: _r(np.asarray(v, float)[idx], 4) for k, v in m["channels"].items()},
           "events": [[lab, float(te)] for lab, te in m.get("events", [])]}
    if "attitude" in m:
        out["att"] = {k: _r(np.asarray(v, float)[idx], 2) for k, v in m["attitude"].items()}
    if "throttle" in m:
        out["thr"] = _r(np.asarray(m["throttle"], float)[idx], 3)
    if "thrust_dir" in m:
        d = np.asarray(m["thrust_dir"], float)[idx]
        out["dir"] = _r(d.ravel(), 3)
    return out


def _page(title: str, current: str, body: str, theme: str, extra_css: str = "") -> str:
    return themed(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title><style>{CSS}{extra_css}</style></head><body>
{nav(PAGES, current)}
{body}
</body></html>""", theme)


# ------------------------------------------------------------------ 3D replay in a local frame
_SCENE_CSS = r"""
html,body{height:100%}body{display:flex;flex-direction:column}
#app{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) 400px;
grid-template-rows:minmax(0,1fr) auto}
#scene{position:relative;min-height:0}#scene canvas{display:block}
#hud{position:absolute;left:20px;top:16px;pointer-events:none;max-width:min(45%,560px)}
#hud h1{margin:0;font-size:20px;font-weight:600;letter-spacing:.2px}
#hud p{margin:2px 0 0;color:var(--ink2);font-size:13px}
#clock{position:absolute;left:20px;bottom:14px;font:600 30px/1 var(--mono);
pointer-events:none;font-variant-numeric:tabular-nums}
#clock small{display:block;font:500 12px/1.6 var(--font);color:var(--ink2)}
#side{grid-row:1/3;grid-column:2;overflow-y:auto;background:var(--surface);
border-left:1px solid var(--grid);padding:16px 18px 20px}
canvas.chart.t{height:150px}
#events{list-style:none;margin:0;padding:0;font-size:12.5px}
#events li{display:flex;gap:8px;padding:3px 0;color:var(--muted);border-bottom:1px solid var(--grid);cursor:pointer}
#events li.done{color:var(--ink)}#events li b{font-weight:500;margin-left:auto;
font-variant-numeric:tabular-nums;color:var(--ink2)}
#bar{grid-column:1;display:flex;align-items:center;gap:12px;padding:10px 20px;
background:var(--surface);border-top:1px solid var(--grid);flex-wrap:wrap}
#play{min-width:76px;font-weight:600}#scrub{flex:1;min-width:160px;accent-color:var(--accent)}
@media (max-width:900px){#app{grid-template-columns:1fr;grid-template-rows:60vh auto auto}
#side{grid-row:3;grid-column:1;border-left:0;border-top:1px solid var(--grid)}#bar{grid-row:2}
#clock{font-size:22px}#hud{max-width:none;right:20px}}
"""

_SCENE_JS = r"""
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
__LOADER__
const D = JSON.parse(document.getElementById("data").textContent), TK = TKC;
const M = D.models, tEnd = Math.max(...M.map(m => m.t[m.t.length - 1]));
M.forEach((m, i) => { m.color = TK.series[i % TK.series.length]; });   // the run-time theme's palette
// scene frame: x = east, y = up, z = -north, in units of U metres
let lo = [1e99, 1e99, 1e99], hi = [-1e99, -1e99, -1e99];
for (const m of M) for (let i = 0; i < m.t.length; i++) { const p = [m.x[i], m.y[i], m.z[i]];
  for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p[k]); hi[k] = Math.max(hi[k], p[k]); } }
const span = Math.max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - Math.min(lo[2], 0), 1);
const U = span / 10, S = (x, y, z) => new THREE.Vector3(x / U, z / U, -y / U);
const ctr = S((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (Math.min(lo[2], 0) + hi[2]) / 2);

const host = document.getElementById("scene");
const renderer = new THREE.WebGLRenderer({antialias: true});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); host.prepend(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, 1, 0.001, 500);
const controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true;
controls.maxPolarAngle = Math.PI * 0.495;                                       // stay above the ground
const BOOSTER = D.body === "booster", JET = D.body === "aircraft";
scene.add(new THREE.AmbientLight(0xffffff, BOOSTER || JET ? 1.5 : TK.dark ? 0.6 : 0.8));
const sun = new THREE.DirectionalLight(0xffffff, BOOSTER || JET ? 2.4 : 1.0); sun.position.set(-3, 5, 2); camera.add(sun); scene.add(camera);

// sky and ground: the ground fades into the sky at the horizon. Painted back to front without
// depth, so the flat layers (ground, grid, pad markings) never flicker against each other.
const LOOK = TK.name === "carbon" ? {low: "#262a30", ground: "#17191b", line: "#ffffff", pad: "#2b2e32"}
  : TK.dark ? {low: "#2a5380", ground: "#263d30", line: "#ffffff", pad: "#4a5056"}
  : {low: "#d3e3f1", ground: "#ece6d8", line: "#000000", pad: "#b9bcc0"};
const flat = (geometry, color, order, opacity = 1) => {
  const m = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({color, depthWrite: false, transparent: opacity < 1, opacity}));
  m.rotation.x = -Math.PI / 2; m.renderOrder = order; return m; };
const sky = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({depthTest: false, depthWrite: false,
  uniforms: {low: {value: new THREE.Color(LOOK.low)}, high: {value: new THREE.Color(TK.page)}},
  vertexShader: `varying vec3 dir; void main() { vec4 p = inverse(projectionMatrix) * vec4(position.xy, 1., 1.);
    dir = transpose(mat3(viewMatrix)) * (p.xyz / p.w); gl_Position = vec4(position.xy, 1., 1.); }`,
  fragmentShader: `uniform vec3 low, high; varying vec3 dir; void main() {
    gl_FragColor = vec4(mix(low, high, smoothstep(0., .55, normalize(dir).y)), 1.);
    #include <colorspace_fragment>
  }`}));
sky.frustumCulled = false; sky.renderOrder = -10; scene.add(sky);
scene.fog = new THREE.Fog(LOOK.low, 1, 100);
scene.add(flat(new THREE.CircleGeometry(400, 64), LOOK.ground, -9));
const cell = [1, 2, 5, 10].map(k => k * 10 ** Math.floor(Math.log10(span / 10))).find(v => v >= span / 10);   // m
const grid = new THREE.GridHelper(120 * cell / U, 120, LOOK.line, LOOK.line);
Object.assign(grid.material, {transparent: true, opacity: TK.dark ? 0.09 : 0.12, depthWrite: false});
grid.material.onBeforeCompile = s => {                                          // no visible edge: thin out with distance
  s.vertexShader = s.vertexShader.replace("void main() {", "varying vec2 spot; void main() { spot = position.xz;");
  s.fragmentShader = s.fragmentShader.replace("void main() {", "varying vec2 spot; void main() {")
    .replace("vec4 diffuseColor = vec4( diffuse, opacity );",
      `vec4 diffuseColor = vec4( diffuse, opacity * (1. - smoothstep(${(10 * cell / U).toFixed(4)}, ${(55 * cell / U).toFixed(4)}, length(spot))) );`); };
grid.renderOrder = -8; scene.add(grid);
const PAD = 26;                                                                // m, landing pad radius
if (BOOSTER) for (const [r0, r1, color, order] of [[0, PAD, LOOK.pad, -7], [PAD * 0.86, PAD * 0.92, "#ffffff", -6],
    [PAD * 0.3, PAD * 0.36, "#ffffff", -6]])
  scene.add(flat(r0 ? new THREE.RingGeometry(r0 / U, r1 / U, 64) : new THREE.CircleGeometry(r1 / U, 64), color, order, r0 ? 0.8 : 1));
else scene.add(flat(new THREE.RingGeometry(0.12, 0.18, 48), TK.ink, -6));

// vehicle models (not to scale when the flight is large): body axis +y
const vlen = Math.max(D.vehicle.length / U, JET ? 0.8 : 0.5), vscale = vlen / (D.vehicle.length / U);
const scaleText = document.getElementById("scale");
function noteScale(k) { const text = ` · grid squares ${cell >= 1000 ? cell / 1000 + " km" : cell + " m"}`
  + (k > 1.5 ? ` · vehicle drawn ×${k.toFixed(0)}` : ""); if (scaleText.textContent !== text) scaleText.textContent = text; }
noteScale(vscale);
// A first stage in its true proportions, standing on y = 0 with the legs out. The coloured band
// tells the models apart; all but the first are see-through, as they fly within metres of it.
function boosterMesh(color, ghost) {
  const g = new THREE.Group(), L = vlen, base = L * 0.05;
  const r = L * D.vehicle.diameter / D.vehicle.length / 2 * (ghost ? 0.96 : 1);          // hidden inside the first where they coincide
  const mat = c => new THREE.MeshPhongMaterial({color: c, shininess: 25, transparent: ghost, opacity: ghost ? 0.4 : 1});
  const white = mat("#e4e7ea"), dark = mat("#33383d");
  const tube = (y0, y1, m, k = 1) => { const c = new THREE.Mesh(new THREE.CylinderGeometry(r * k, r * k, L * (y1 - y0), 32), m);
    c.position.y = L * (y0 + y1) / 2; g.add(c); };
  tube(0.05, 0.08, dark); tube(0.08, 0.74, white); tube(0.74, 0.8, mat(color), 1.02); tube(0.8, 0.86, white); tube(0.86, 1, dark);
  const bell = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.16, r * 0.3, L * 0.022, 20), dark); bell.position.y = base - L * 0.011; g.add(bell);
  const out = L * 0.19 - r, drop = L * 0.075, long = Math.hypot(out, drop); g.legs = [];
  for (let k = 0; k < 4; k++) {
    const side = new THREE.Group(); side.rotation.y = k * Math.PI / 2 + Math.PI / 4; g.add(side);
    const hinge = new THREE.Group(); hinge.position.set(r, drop, 0); side.add(hinge); g.legs.push(hinge);
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.1, r * 0.28, long, 10), dark); leg.position.y = long / 2; hinge.add(leg);
    const fin = new THREE.Mesh(new THREE.BoxGeometry(r * 1.1, L * 0.008, r * 1.2), dark); fin.position.set(r * 1.55, L * 0.93, 0); side.add(fin);
  }
  g.deploy = f => { for (const h of g.legs) h.rotation.z = -f * (Math.PI / 2 + Math.atan2(drop, out)); };
  g.plume = new THREE.Group(); g.plume.position.y = base - L * 0.02; g.add(g.plume);
  for (const [w, len, c, o] of [[0.62, 0.62, "#ff8a2b", 0.45], [0.36, 0.4, "#fff0b8", 0.9]]) {
    const cone = new THREE.ConeGeometry(r * w, L * len, 20, 1, true); cone.rotateX(Math.PI); cone.translate(0, -L * len / 2, 0);
    g.plume.add(new THREE.Mesh(cone, new THREE.MeshBasicMaterial({color: c, transparent: true, opacity: ghost ? o * 0.4 : o, side: THREE.DoubleSide, depthWrite: false}))); }
  g.L = L; return g;
}
function rocketMesh(color) {
  const g = new THREE.Group(), L = vlen, r = L * D.vehicle.diameter / D.vehicle.length;
  const mat = new THREE.MeshPhongMaterial({color, shininess: 30});
  const body = new THREE.Mesh(new THREE.CylinderGeometry(r, r, L, 24), mat); body.position.y = L / 2; g.add(body);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(r, L * 0.18, 24), mat); nose.position.y = L * 1.09; g.add(nose);
  const fins = new THREE.MeshPhongMaterial({color: TK.ink2});
  for (let k = 0; k < 4; k++) { const f = new THREE.Mesh(new THREE.BoxGeometry(r * 1.6, L * 0.14, r * 0.12), fins);
    f.position.y = L * 0.08; f.rotation.y = k * Math.PI / 2; f.translateX(r * 1.1); g.add(f); }
  const plume = new THREE.Mesh(new THREE.ConeGeometry(r * 0.9, L * 0.6, 20, 1, true),
    new THREE.MeshBasicMaterial({color: 0xffb347, transparent: true, opacity: 0.75, side: THREE.DoubleSide}));
  plume.rotation.x = Math.PI; plume.position.y = -L * 0.3; g.add(plume); g.plume = plume; g.L = L;
  return g;
}
// the F-16 model (metres, nose +x, origin at its centre of gravity), or a plain shape if it fails to load
const A = D.craft; let jet = null;
if (A) try { jet = (await new GLTFLoader().parseAsync(Uint8Array.from(atob(A.glb), c => c.charCodeAt(0)).buffer, "")).scene; }
  catch (e) { console.warn("glTF failed to load, using the simple shape", e); }
function aircraftMesh(color) {
  if (jet) {
    const g = new THREE.Group(), k = vlen / D.vehicle.length, [r, len] = A.glow; g.L = vlen;
    const body = jet.clone(true); body.scale.multiplyScalar(k); g.add(body);
    const cone = new THREE.ConeGeometry(r * k, len * 2 * k, 20, 1, true); cone.translate(0, len * k, 0);   // base at the nozzle
    g.plume = new THREE.Mesh(cone, new THREE.MeshBasicMaterial({color: 0xffb347, transparent: true, opacity: 0.7, side: THREE.DoubleSide, depthWrite: false}));
    g.plume.rotation.z = Math.PI / 2; g.plume.position.set(A.nozzle[0] * k, A.nozzle[1] * k, 0); g.add(g.plume);
    return g;
  }
  const g = new THREE.Group(), L = vlen, mat = new THREE.MeshPhongMaterial({color, shininess: 30, side: THREE.DoubleSide});
  const fus = new THREE.Mesh(new THREE.CylinderGeometry(L * 0.045, L * 0.06, L, 16), mat);
  fus.rotation.z = -Math.PI / 2; g.add(fus);                                    // nose along +x
  const wing = new THREE.Shape(); wing.moveTo(L * 0.15, 0); wing.lineTo(-L * 0.25, L * 0.32);
  wing.lineTo(-L * 0.33, L * 0.32); wing.lineTo(-L * 0.3, 0); wing.lineTo(-L * 0.33, -L * 0.32);
  wing.lineTo(-L * 0.25, -L * 0.32); wing.closePath();
  const w = new THREE.Mesh(new THREE.ShapeGeometry(wing), mat); w.rotation.x = Math.PI / 2; g.add(w);
  const fin = new THREE.Shape(); fin.moveTo(-L * 0.3, 0); fin.lineTo(-L * 0.5, L * 0.22); fin.lineTo(-L * 0.5, 0); fin.closePath();
  g.add(new THREE.Mesh(new THREE.ShapeGeometry(fin), mat));
  const plume = new THREE.Mesh(new THREE.ConeGeometry(L * 0.05, L * 0.4, 16, 1, true),
    new THREE.MeshBasicMaterial({color: 0xffb347, transparent: true, opacity: 0.7, side: THREE.DoubleSide}));
  plume.rotation.z = Math.PI / 2; plume.position.x = -L * 0.7; g.add(plume); g.plume = plume; g.L = L;
  return g;
}
const disc = (() => { const c = document.createElement("canvas"); c.width = c.height = 64;
  const x = c.getContext("2d"); x.fillStyle = "#fff"; x.beginPath(); x.arc(32, 32, 30, 0, 7); x.fill();
  return new THREE.CanvasTexture(c); })();
const dots = (color, size, n) => { const p = new THREE.Points(new THREE.BufferGeometry(),
  new THREE.PointsMaterial({color, size, sizeAttenuation: false, map: disc, transparent: true, alphaTest: 0.5}));
  p.geometry.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(n * 3), 3)); return p; };

let exag = 1;
function place() {                      // positions, with the optional altitude exaggeration
  for (const m of M) {
    for (let i = 0; i < m.t.length; i++) { const v = S(m.x[i], m.y[i], m.z[i] * exag);
      m.pos.set([v.x, v.y, v.z], 3 * i); m.gnd.set([v.x, 0.001, v.z], 3 * i); }
    for (const l of [m.ghost, m.line, m.track]) { l.geometry.attributes.position.needsUpdate = true; l.geometry.computeBoundingSphere(); }
    m.events.forEach(([, te], k) => { const s = sample(m, te); m.evPts.geometry.attributes.position.setXYZ(k, s.p.x, s.p.y, s.p.z); });
    m.evPts.geometry.attributes.position.needsUpdate = true;
  }
}
for (const m of M) {
  const n = m.t.length; m.pos = new Float32Array(n * 3); m.gnd = new Float32Array(n * 3);
  const mk = (arr, opa) => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
    return new THREE.Line(g, new THREE.LineBasicMaterial({color: m.color, transparent: true, opacity: opa})); };
  m.ghost = mk(m.pos, 0.45); m.line = mk(m.pos, 1); m.track = mk(m.gnd, 0.35);
  m.craft = D.body === "aircraft" ? aircraftMesh(m.color) : BOOSTER ? boosterMesh(m.color, m !== M[0]) : rocketMesh(m.color);
  m.drop = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
    new THREE.LineDashedMaterial({color: TK.ink2, dashSize: 0.08, gapSize: 0.06, transparent: true, opacity: 0.6}));
  m.evPts = dots(m.color, 8, m.events.length);
  scene.add(m.ghost, m.line, m.track, m.craft, m.drop, m.evPts);
  for (const o of [m.ghost, m.line, m.track, m.craft, m.drop, m.evPts]) o.traverse(c => { if (c.material) c.material.fog = false; });
}
place();
const ex = document.getElementById("exag");
if (D.exag) ex.onchange = e => { exag = e.target.checked ? D.exag : 1; place(); fit(); };
else ex.parentElement.remove();
function find(a, x) { let lo = 0, hi = a.length - 1; if (x <= a[0]) return 0; if (x >= a[hi]) return hi - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (a[mid] <= x) lo = mid; else hi = mid; } return lo; }
function sample(m, t) {
  const i = find(m.t, t), j = Math.min(i + 1, m.t.length - 1);
  const f = m.t[j] > m.t[i] ? Math.min(Math.max((t - m.t[i]) / (m.t[j] - m.t[i]), 0), 1) : 0;   // repeated times: no 0/0
  const L = a => a[i] + (a[j] - a[i]) * f;
  const P = k => new THREE.Vector3(m.pos[3 * k], m.pos[3 * k + 1], m.pos[3 * k + 2]);
  const p = P(i).lerp(P(j), f), vel = P(j).sub(P(i));
  const s = {i, p, vel, ch: {}}; for (const k in m.ch) s.ch[k] = L(m.ch[k]);
  if (m.att) s.att = {pitch: L(m.att.pitch), roll: L(m.att.roll), heading: m.att.heading[i]};
  if (m.thr) s.thr = L(m.thr);
  if (m.dir) { const V = k => S(m.dir[3 * k], m.dir[3 * k + 1], m.dir[3 * k + 2]); s.dir = V(i).lerp(V(j), f).normalize(); }
  return s;
}
const up = new THREE.Vector3(0, 1, 0), rad = Math.PI / 180;
function pose(m, s) {
  const g = m.craft; g.position.copy(s.p);
  if (D.body === "aircraft" && s.att) {
    g.rotation.set(s.att.roll * rad, (90 - s.att.heading) * rad, s.att.pitch * rad, "YZX");
  } else {
    let d = null;
    if (s.dir && (s.thr > 0.01 || BOOSTER)) d = s.dir.clone();               // a landed booster stands upright
    else if (s.vel.lengthSq() > 1e-12) d = D.body === "booster" ? s.vel.clone().negate().normalize() : s.vel.clone().normalize();
    if (d && D.body === "booster" && d.y < 0) d.negate();
    if (d) g.quaternion.setFromUnitVectors(up, d);
  }
  g.deploy?.(1 - THREE.MathUtils.smoothstep(s.p.y * U, 90, 260));                // legs out below 260 m
  const thr = s.thr ?? 0; g.plume.visible = thr > 0.01; 
  g.plume.scale.set(1, BOOSTER ? Math.min(0.4 + thr, (s.p.y / g.scale.y / g.L + 0.03) / 0.62) : 0.4 + thr, 1);   // stops at the pad
  const a = m.drop.geometry.attributes.position; a.setXYZ(0, s.p.x, s.p.y, s.p.z); a.setXYZ(1, s.p.x, 0, s.p.z);
  a.needsUpdate = true; m.drop.computeLineDistances();
}

// camera: from the south-east and above. ``reach`` is the distance at which all the points lie in
// the part of the picture below the title, and ``aim`` the point it then looks at.
const hud = document.getElementById("hud"), HOME = new THREE.Vector3(0.7, BOOSTER ? 0.24 : 0.45, 0.75).normalize();
let clear = {top: 90, bottom: 30, w: 1, h: 1};
function reach(points, dir) {
  const right = new THREE.Vector3().crossVectors(up, dir).normalize(), above = new THREE.Vector3().crossVectors(dir, right);
  const box = new THREE.Box3().setFromPoints(points), aim = box.getCenter(new THREE.Vector3());
  const tv = Math.tan(camera.fov * rad / 2), kv = tv * Math.max(0.3, 1 - (clear.top + clear.bottom) / clear.h), kh = tv * camera.aspect * 0.88;
  let dist = 0, a, b;
  for (let pass = 0; pass < 6; pass++) {                    // centre the picture on what is seen, not on the box
    dist = 0; let hiV = -1e9, loV = 1e9, hiH = -1e9, loH = 1e9;
    for (const p of points) { a = p.clone().sub(aim); b = a.dot(dir);
      dist = Math.max(dist, Math.abs(a.dot(above)) / kv + b, Math.abs(a.dot(right)) / kh + b); }
    for (const p of points) { a = p.clone().sub(aim); const deep = dist - a.dot(dir), v = a.dot(above) / deep, x = a.dot(right) / deep;
      hiV = Math.max(hiV, v); loV = Math.min(loV, v); hiH = Math.max(hiH, x); loH = Math.min(loH, x); }
    aim.addScaledVector(above, (hiV + loV) / 2 * dist).addScaledVector(right, (hiH + loH) / 2 * dist);
  }
  return {aim, dist};
}
function look(aim, dist, dir) {
  controls.target.copy(aim); camera.position.copy(aim).addScaledVector(dir, dist);
}
function fit() {
  const pts = [new THREE.Vector3()];
  for (const m of M) for (let i = 0; i < m.t.length; i += Math.max(1, m.t.length >> 7)) {
    const p = new THREE.Vector3().fromArray(m.pos, 3 * i); pts.push(p, p.clone().setY(0)); }
  const {aim, dist} = reach(pts, HOME); look(aim, dist * 1.04 * (D.camera || 1), HOME); moved = false;
}
// A landing: hold the pad and the booster together in the picture, closing in to true scale.
let moved = false, held = 0, zoom = 1;
controls.addEventListener("start", () => { moved = true; });
function chase() {
  const dir = camera.position.clone().sub(controls.target); if (held) zoom *= dir.length() / held; dir.normalize();
  let view;
  for (let pass = 0; pass < 3; pass++) {
    const pts = [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([x, z]) => new THREE.Vector3(x * PAD / U, 0, z * PAD / U));
    for (const m of M) pts.push(m.s.p, m.craft.localToWorld(new THREE.Vector3(0, m.craft.L, 0)));
    view = reach(pts, dir); drawn(view.dist, 0.24);
  }
  held = view.dist * zoom; look(view.aim, held, dir);
}
// Draw the boosters at true size, or at the given share of the picture when that would be too small.
function drawn(dist, share) {
  const real = D.vehicle.length / U, size = Math.max(real, dist * Math.tan(camera.fov * rad / 2) * share);
  for (const m of M) { m.craft.scale.setScalar(size / m.craft.L); m.craft.updateMatrixWorld(); }
  noteScale(size / real); return size;
}

// ---------- side panel ----------
const cards = document.getElementById("cards");
for (const m of M) {
  const c = document.createElement("div"); c.className = "card";
  c.innerHTML = `<h2><span class="sw" style="background:${m.color}"></span>${m.name}<span class="ph"></span></h2>
   <div class="tm">${D.cards.map(k => `<div data-k="${k.k}">–<span>${k.label}</span></div>`).join("")}</div>`;
  cards.append(c); m.card = c;
}
const charts = document.getElementById("charts");
D.charts.forEach((ch, n) => { charts.insertAdjacentHTML("beforeend",
  `<h3>${ch.label}</h3><div class="legend" id="lg${n}"></div><canvas class="chart t" id="tc${n}"></canvas>`);
  legend(document.getElementById("lg" + n), M); });
const evList = document.getElementById("events");
const allEv = M[0].events.map(([n, te]) => { const li = document.createElement("li");
  li.innerHTML = `${n}<b>${te.toFixed(1)} s</b>`; li.title = "Go to this moment";
  li.onclick = () => { t = te; scrub.value = t / tEnd * 1000; }; evList.append(li); return [te, li]; });
if (!allEv.length) document.getElementById("evh").remove();
function timeChart(cv, key, t) {
  const [c, w, h] = setup(cv);
  let ymin = 1e99, ymax = -1e99; for (const m of M) for (const v of m.ch[key]) { ymin = Math.min(ymin, v); ymax = Math.max(ymax, v); }
  const [y0, y1, yst] = axisRange(ymin, ymax, 4, D.zero?.includes(key)), [, x1, xst] = axisRange(0, tEnd, 4, true);
  const L = 42, B = 18, T = 6, W = w - L - 10, H = h - B - T, X = x => L + x / x1 * W, Y = y => T + H - (y - y0) / (y1 - y0) * H;
  c.fillStyle = tickInk();
  for (let y = y0; y <= y1 + yst / 2; y += yst) { yTick(c, L, W, Y(y));
    c.textAlign = "right"; c.fillText(fmtN(y, yst), L - 6, Y(y) + 4); }
  for (let x = 0; x <= x1 + xst / 2; x += xst) { xTick(c, T, H, X(x)); c.textAlign = x + xst > x1 + xst / 2 ? "right" : "center";
    c.fillText(fmtN(x, xst) + (x + xst > x1 + xst / 2 ? " s" : ""), X(x), h - 3); }
  M.forEach((m, mi) => {
    c.setLineDash(dashOf(mi));
    for (const [full, alpha] of [[true, GHOST], [false, 1]]) {
      c.strokeStyle = m.color; c.globalAlpha = alpha; c.lineWidth = lwOf(mi); c.lineJoin = "round"; c.beginPath();
      for (let i = 0; i < m.t.length; i++) { if (!full && m.t[i] > t) break;
        i ? c.lineTo(X(m.t[i]), Y(m.ch[key][i])) : c.moveTo(X(m.t[i]), Y(m.ch[key][i])); }
      c.stroke();
    }
    c.globalAlpha = 1; c.setLineDash([]); c.beginPath(); c.arc(X(Math.min(t, m.t[m.t.length - 1])), Y(m.s.ch[key]), ACAD ? 3 : 5, 0, 7);
    c.fillStyle = m.color; c.fill(); c.lineWidth = ACAD ? 1 : 2; c.strokeStyle = TK.surface; c.stroke();
  });
  frameBox(c, L, T, W, H);
  insideKey(cv, c, L, T, W, M.map((m, mi) => ({name: m.name, color: m.color, dash: dashOf(mi), lw: lwOf(mi)})));
}

// ---------- time ----------
let t = 0, playing = false, last = performance.now();
const play = document.getElementById("play"), rate = document.getElementById("rate"),
  scrub = document.getElementById("scrub"), follow = document.getElementById("follow"),
  clock = document.getElementById("clock");
for (const r of D.rates) rate.insertAdjacentHTML("beforeend", `<option value="${r}"${r === D.rate ? " selected" : ""}>×${r}</option>`);
play.onclick = () => { if (t >= tEnd) t = 0; playing = !playing; play.textContent = playing ? "Pause" : "Play"; };
scrub.oninput = () => { t = scrub.value / 1000 * tEnd; };
addEventListener("keydown", e => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); play.click(); } });
function resize() { const r = host.getBoundingClientRect(); renderer.setSize(r.width, r.height, false);
  renderer.domElement.style.width = r.width + "px"; renderer.domElement.style.height = r.height + "px";
  camera.aspect = r.width / r.height;
  clear = {top: hud.offsetTop + hud.offsetHeight + 14, bottom: 26, w: r.width, h: r.height};
  camera.setViewOffset(r.width, r.height, 0, (clear.bottom - clear.top) / 2, r.width, r.height);   // centre below the title
  if (!moved && !((BOOSTER || JET) && follow.checked)) fit(); }
if (BOOSTER) { follow.checked = true; look(new THREE.Vector3(), 20, HOME); }
follow.onchange = () => { held = 0; zoom = 1; controls.enablePan = !(BOOSTER && follow.checked);
  if (JET && follow.checked && M[0].s) look(M[0].s.p, 3.4 * vlen, HOME);            // close enough to see its attitude
  else if ((BOOSTER || JET) && !follow.checked) fit(); };
addEventListener("resize", resize); resize(); follow.onchange();
const fmtT = s => tEnd < 120 ? s.toFixed(1).padStart(tEnd < 100 ? 4 : 5, "0") + " s"
  : `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
function frame(now) {
  const dt = Math.min((now - last) / 1000, 0.5); last = now;
  if (playing) { t = Math.min(t + dt * rate.value, tEnd); if (t >= tEnd) { playing = false; play.textContent = "Play"; }
    scrub.value = t / tEnd * 1000; }
  for (const m of M) {
    const s = sample(m, t); m.s = s; pose(m, s);
    m.line.geometry.setDrawRange(0, s.i + 1); m.track.geometry.setDrawRange(0, s.i + 1);
    m.evPts.geometry.setDrawRange(0, m.events.filter(e => e[1] <= t + 1e-3).length);
    for (const k of D.cards) m.card.querySelector(`[data-k="${k.k}"]`).firstChild.nodeValue = s.ch[k.k].toFixed(k.d).replace(/^-(0(\.0+)?)$/, "$1");
    const ev = m.events.filter(e => e[1] <= t + 1e-3).pop(); m.card.querySelector(".ph").textContent = ev ? ev[0] : D.phase0 || "";
  }
  allEv.forEach(([te, li]) => li.classList.toggle("done", te <= t + 1e-3));
  clock.firstChild.nodeValue = `T+${fmtT(t)}`; clock.lastChild.textContent = `×${rate.value}`;
  if (follow.checked && !BOOSTER) { const d = M[0].s.p.clone().sub(controls.target).multiplyScalar(0.15);
    controls.target.add(d); camera.position.add(d); }
  controls.update(); if (follow.checked && BOOSTER) chase();
  const far = camera.position.distanceTo(controls.target); if (BOOSTER && !follow.checked) drawn(far, 0.2);
  scene.fog.near = far * 1.2; scene.fog.far = far * 12;
  camera.near = far / 200; camera.far = far * 100; camera.updateProjectionMatrix();
  renderer.render(scene, camera);
  D.charts.forEach((ch, n) => timeChart(document.getElementById("tc" + n), ch.k, t));
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
"""


def scene_replay_html(models: list[dict], title: str, cards: list[dict], charts: list[dict],
                      body: str, vehicle: dict, subtitle: str = "", rates=(1, 2, 5, 10),
                      rate: float = 1, current: str = "", theme: str = "dark",
                      zero: tuple = (), camera: float = 1.0, phase0: str = "", exag: float = 0) -> str:
    """3D replay of local-frame flights (positions in m, east-north-up from the pad / start).

    cards: [{"k": channel, "label": "altitude, m", "d": decimals}] per model card;
    charts: [{"k": channel, "label": "Altitude (m)"}] time charts; body: "booster" | "rocket" |
    "aircraft"; vehicle: {"length", "diameter"} m (drawn enlarged when the flight is large);
    exag: offer an "Altitude ×exag" toggle (0 = none). An aircraft is drawn as the F-16 of ``data/f16``.
    """
    T = THEMES[theme]
    data = {"models": [_pack_model(m, T["series"][i]) for i, m in enumerate(models)],
            "cards": cards, "charts": charts, "body": body, "vehicle": vehicle,
            "rates": list(rates), "rate": rate, "zero": list(zero), "camera": camera, "phase0": phase0,
            "exag": exag}
    jet, loader = body == "aircraft", ""
    if jet:
        from aerosim.plots.terrain_site import _aircraft
        data["craft"] = _aircraft("f16")
        loader = 'import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js";'
    page = f"""<div id="app">
 <div id="scene"><div id="hud"><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}
  <span id="scale"></span></p></div><div id="clock">T+0<small>&nbsp;</small></div></div>
 <div id="side"><div id="cards"></div><div id="charts"></div><h3 id="evh">Events</h3><ul id="events"></ul></div>
 <div id="bar"><button id="play" aria-label="Play or pause">Play</button>
  <select id="rate" aria-label="Time scale"></select>
  <input id="scrub" type="range" min="0" max="1000" value="0" aria-label="Flight time">
  <label><input type="checkbox" id="follow"> Follow vehicle</label>
  <label><input type="checkbox" id="exag"> Altitude ×{exag}</label></div>
</div>
{theme_tag(theme)}{data_tag(data)}{importmap_tag(gltf=jet)}
<script type="module">{CHART_JS}{_SCENE_JS.replace("__LOADER__", loader)}</script>"""
    return _page(title, current, page, theme, _SCENE_CSS)


# ------------------------------------------------------------------ engines page
_ENG_CSS = r"""
main{max-width:1240px;margin:0 auto;padding:18px 20px 40px}
main>h1{font-size:22px;margin:6px 0 2px}main>p.lead{color:var(--ink2);margin:0 0 18px;max-width:820px}
section{margin:26px 0 8px}section>h2{font-size:17px;margin:0 0 2px}
section>p{color:var(--ink2);margin:0 0 12px;max-width:860px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:12px}
.panel{border:1px solid var(--grid);border-radius:8px;background:var(--surface);padding:12px 14px}
.panel h3{margin:0 0 4px}.panel .cap{font-size:12px;color:var(--ink2);margin:6px 0 0}
#chamber{height:340px;position:relative;border-radius:6px;overflow:hidden}
#chamber canvas{display:block;width:100%;height:100%}.panel{min-width:0}
.cbar{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--ink2)}
.cbar canvas{height:10px;flex:1;min-width:0;width:100%;border-radius:3px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin:0 0 12px}
.tile{border:1px solid var(--grid);border-radius:8px;padding:8px 12px;background:var(--surface)}
.tile b{display:block;font-size:20px;font-variant-numeric:tabular-nums}.tile span{font-size:12px;color:var(--ink2)}
"""

_ENG_JS = r"""
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
const E = JSON.parse(document.getElementById("data").textContent), C = TKC.series;
const $ = id => document.getElementById(id);
function plot(id, series, o) { legend($(id + "-lg"), series); lineChart($(id), {series, ...o}); }

// propulsion map: fuel specific impulse against Mach
plot("isp", E.map.map((s, i) => ({name: s.name, color: C[i], x: s.mach, y: s.isp, marks: s.mach.length < 3})),
  {xl: "Mach", yl: "Isp, s", yu: "s", digits: 0, xdigits: 2, zero: true});

// liquid cycles
devChart($("dev"), E.cycles.dev.map(r => ({...r, color: C[r.c]})));
$("cyc").innerHTML = `<tr><th>Engine</th><th>Cycle</th><th>Pc, MPa</th><th>Isp vac, s</th>
  <th>Turbine flow</th><th>Turbine PR</th><th>Pump power, MW</th><th>Fuel pump out, MPa</th></tr>` +
  E.cycles.rows.map(r => `<tr><td>${r.name}</td><td class="muted">${r.cycle}</td><td>${r.pc.toFixed(1)}</td>
  <td>${r.isp.toFixed(1)}</td><td>${(r.tf * 100).toFixed(1)} %</td><td>${r.pr.toFixed(2)}</td>
  <td>${r.pw.toFixed(r.pw < 1 ? 2 : 1)}</td><td>${r.pf.toFixed(1)}</td></tr>`).join("");

// regen cooling
const R = E.regen;
plot("rT", [{name: "Hot wall", color: C[1], x: R.x, y: R.t_hot}, {name: "Coolant-side wall", color: C[3], x: R.x, y: R.t_cold},
  {name: "Coolant", color: C[0], x: R.x, y: R.t_cool}], {xl: "axial position, m (throat at 0)", yu: "K", digits: 0, xdigits: 3, zero: true});
plot("rq", [{name: "Heat flux", color: C[1], x: R.x, y: R.q}], {xl: "axial position, m (throat at 0)", yu: "MW/m²", digits: 1, xdigits: 3, zero: true});
(function chamber() {
  const host = $("chamber"), r = new THREE.WebGLRenderer({antialias: true});
  r.setPixelRatio(Math.min(devicePixelRatio, 2)); host.append(r.domElement);
  const sc = new THREE.Scene(); sc.background = new THREE.Color(TKC.surface);
  const cam = new THREE.PerspectiveCamera(35, 1, 0.01, 50), ctl = new OrbitControls(cam, r.domElement);
  ctl.enableDamping = true; sc.add(new THREE.AmbientLight(0xffffff, 0.7));
  const l = new THREE.DirectionalLight(0xffffff, 0.9); l.position.set(2, 3, 4); cam.add(l); sc.add(cam);
  const cx = R.contour_x, cr = R.contour_r, n = cx.length, seg = 96;
  const lo = Math.min(...R.t_hot), hi = Math.max(...R.t_hot);
  const ramp = [new THREE.Color(TKC.dark ? "#4a2410" : "#fbe1cf"), new THREE.Color(TKC.dark ? "#ffd7b8" : "#8a2f08")];
  const col = T => ramp[0].clone().lerp(ramp[1], Math.min(Math.max((T - lo) / (hi - lo), 0), 1));
  const pos = [], cols = [], idx = [];
  const order = R.x.map((x, i) => [x, R.t_hot[i]]).sort((a, b) => a[0] - b[0]);
  const Tat = x => { if (x <= order[0][0]) return order[0][1]; if (x >= order[order.length - 1][0]) return order[order.length - 1][1];
    for (let i = 1; i < order.length; i++) if (order[i][0] >= x) { const [x0, t0] = order[i - 1], [x1, t1] = order[i];
      return t0 + (t1 - t0) * (x - x0) / (x1 - x0); } };
  for (let i = 0; i < n; i++) { const c = col(Tat(cx[i]));
    for (let k = 0; k <= seg; k++) { const a = k / seg * Math.PI * 1.5;          // three-quarter section: see inside
      pos.push(cx[i], cr[i] * Math.cos(a), cr[i] * Math.sin(a)); cols.push(c.r, c.g, c.b); } }
  for (let i = 0; i < n - 1; i++) for (let k = 0; k < seg; k++) { const a = i * (seg + 1) + k, b = a + seg + 1;
    idx.push(a, b, a + 1, b, b + 1, a + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(cols, 3)); g.setIndex(idx); g.computeVertexNormals();
  const mesh = new THREE.Mesh(g, new THREE.MeshPhongMaterial({vertexColors: true, side: THREE.DoubleSide, shininess: 20}));
  const span = Math.max(...cx) - Math.min(...cx), mid = (Math.max(...cx) + Math.min(...cx)) / 2;
  mesh.position.x = -mid; sc.add(mesh);
  cam.position.set(span * 0.35, span * 0.7, span * 1.9); ctl.target.set(0, 0, 0);
  const rs = () => { const b = host.getBoundingClientRect(); r.setSize(b.width, b.height, false); cam.aspect = b.width / b.height; cam.updateProjectionMatrix(); };
  addEventListener("resize", rs); rs();
  (function loop() { ctl.update(); r.render(sc, cam); requestAnimationFrame(loop); })();
  const bar = $("cbar"); bar.width = 256; bar.height = 1;
  const x = bar.getContext("2d"); for (let i = 0; i < 256; i++) { x.fillStyle = "#" + col(lo + (hi - lo) * i / 255).getHexString(); x.fillRect(i, 0, 1, 1); }
  $("clo").textContent = lo.toFixed(0) + " K"; $("chi").textContent = hi.toFixed(0) + " K";
})();

// hybrid burn
const H = E.hybrid;
plot("hF", [{name: "Thrust", color: C[0], x: H.t, y: H.thrust}], {xl: "time, s", yu: "kN", digits: 2, xdigits: 1, zero: true});
plot("hP", [{name: "N2O tank", color: C[0], x: H.t, y: H.p_tank}, {name: "Chamber", color: C[1], x: H.t, y: H.pc}],
  {xl: "time, s", yu: "MPa", digits: 2, xdigits: 1, zero: true});
plot("hOF", [{name: "O/F", color: C[2], x: H.t, y: H.of}], {xl: "time, s", digits: 2, xdigits: 1, zero: true});
plot("hR", [{name: "Port radius", color: C[3], x: H.t, y: H.r}], {xl: "time, s", yu: "mm", digits: 1, xdigits: 1});

// ramjet / scramjet
plot("rjI", E.ram.map((s, i) => ({name: s.name, color: C[i], x: s.mach, y: s.isp})), {xl: "Mach", yu: "s", digits: 0, xdigits: 1, zero: true});
plot("rjF", E.ram.map((s, i) => ({name: s.name, color: C[i], x: s.mach, y: s.sf})), {xl: "Mach", yu: "N·s/kg", digits: 0, xdigits: 1, zero: true});
plot("rjT", E.ram.map((s, i) => ({name: s.name, color: C[i], x: s.mach, y: s.t4})), {xl: "Mach", yu: "K", digits: 0, xdigits: 1});

// gas turbines
for (const [id, k] of [["tjF", "turbojet"], ["tfF", "turbofan"]])
  plot(id, E.gt[k].lines.map((s, i) => ({name: s.name, color: C[i], x: s.mach, y: s.thrust, marks: true})),
    {xl: "Mach", yu: "kN", digits: 1, xdigits: 2, zero: true});
for (const [id, k] of [["tjS", "turbojet"], ["tfS", "turbofan"]])
  plot(id, E.gt[k].lines.map((s, i) => ({name: s.name, color: C[i], x: s.mach, y: s.tsfc, marks: true})),
    {xl: "Mach", yu: "lb/(lbf·h)", digits: 3, xdigits: 2});
$("gtv").innerHTML = `<tr><th>Engine</th><th>Quantity</th><th>Model</th><th>Published</th></tr>` +
  E.gt.validation.map(r => `<tr><td>${r.engine}</td><td class="muted">${r.q}</td><td>${r.model}</td><td>${r.pub}</td></tr>`).join("");
"""


def engines_html(data: dict, theme: str = "dark") -> str:
    """Engines page. ``data`` keys: map, cycles, regen, hybrid, ram, gt (see scripts/build_site.py)."""
    def panel(id_, title, cap="", h=170):
        return (f'<div class="panel"><h3>{title}</h3><div class="legend" id="{id_}-lg"></div>'
                f'<div class="cw"><canvas class="chart" id="{id_}" style="height:{h}px"></canvas></div>'
                + (f'<p class="cap">{cap}</p>' if cap else "") + "</div>")
    h = data["hybrid"]
    tiles = "".join(f'<div class="tile"><b>{v}</b><span>{k}</span></div>' for k, v in h["tiles"].items())
    body = f"""<main>
<h1>Engines</h1>
<p class="lead">Every engine model in AeroSim on one page: liquid cycles with their turbopump power
balance, a regeneratively cooled chamber from pyskyfire, the hybrid motor's burn, ramjet and
scramjet cycles on Cantera, and pyCycle gas turbines. Hover any chart for values.</p>

<section><h2>Propulsion map</h2>
<p>Fuel specific impulse (thrust per unit fuel flow) against flight Mach: rockets carry their oxidizer
and sit far below the air-breathers, which collect it from the air; each air-breather has a speed band.
Gas turbines at 0.85 power, ramjet and scramjet at stoichiometric fuel on a 50 kPa dynamic-pressure
climb; rocket values are vacuum Isp.</p>
<div class="grid">{panel("isp", "Isp against Mach (s)", h=300)}</div></section>

<section><h2>Liquid engine cycles</h2>
<p>Turbopump power balance (<code>propulsion/liquid/cycle.py</code>): CEA drive gas, CoolProp pump work,
textbook efficiencies. Each dot is the model's deviation from a published figure (hover for the
numbers).</p>
<div class="grid"><div class="panel"><h3>Model against published data</h3>
<div class="cw"><canvas class="chart" id="dev"></canvas></div>
<p class="cap">{html.escape(data["cycles"]["note"])}</p></div>
<div class="panel"><h3>Cycle solutions</h3><table id="cyc"></table></div></div></section>

<section><h2>Regenerative cooling</h2>
<p>{html.escape(data["regen"]["caption"])}</p>
<div class="grid"><div class="panel"><h3>Chamber coloured by hot-wall temperature</h3>
<div id="chamber"></div><div class="cbar"><span id="clo"></span><canvas id="cbar"></canvas><span id="chi"></span></div>
<p class="cap">Drag to rotate, scroll to zoom. Three-quarter section, injector on the left.</p></div>
{panel("rT", "Temperatures along the chamber (K)", h=200)}
{panel("rq", "Hot-side heat flux (MW/m²)", h=200)}</div></section>

<section><h2>Hybrid motor</h2>
<p>{html.escape(h["caption"])}</p><div class="tiles">{tiles}</div>
<div class="grid">{panel("hF", "Vacuum thrust (kN)")}{panel("hP", "Pressures (MPa)")}
{panel("hOF", "Oxidizer-to-fuel ratio")}{panel("hR", "Port radius (mm)")}</div></section>

<section><h2>Ramjet and scramjet</h2>
<p>{html.escape(data["ram_caption"])}</p>
<div class="grid">{panel("rjI", "Fuel specific impulse (s)")}{panel("rjF", "Specific thrust (N·s per kg of air)")}
{panel("rjT", "Burner exit temperature (K)")}</div></section>

<section><h2>Gas turbines (pyCycle)</h2>
<p>{html.escape(data["gt"]["caption"])}</p>
<div class="grid">{panel("tjF", "Turbojet net thrust (kN)")}{panel("tjS", "Turbojet TSFC, lb/(lbf·h)")}
{panel("tfF", "Turbofan net thrust (kN)")}{panel("tfS", "Turbofan TSFC, lb/(lbf·h)")}
<div class="panel"><h3>Design points against published data</h3><table id="gtv"></table></div></div></section>
</main>
{theme_tag(theme)}{data_tag(data)}{importmap_tag()}
<script type="module">{CHART_JS}{_ENG_JS}</script>"""
    return _page("AeroSim engines", "engines.html", body, theme, _ENG_CSS)


# ------------------------------------------------------------------ hub
_HUB_CSS = r"""
main{max-width:1100px;margin:0 auto;padding:22px 20px 40px}
main>h1{font-size:24px;margin:4px 0 2px}main>p{color:var(--ink2);margin:0 0 18px;max-width:780px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
a.tile{display:block;text-decoration:none;border:1px solid var(--grid);border-radius:10px;
background:var(--surface);padding:14px 16px;color:var(--ink)}
a.tile:hover{border-color:var(--accent)}a.tile h2{margin:0 0 4px;font-size:16px}
a.tile p{margin:0 0 10px;color:var(--ink2);font-size:13px}
.kv{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}.kv div{font-variant-numeric:tabular-nums;
font-weight:600}.kv span{display:block;font-size:11px;font-weight:400;color:var(--ink2)}
"""


def hub_html(entries: list[dict], theme: str = "dark") -> str:
    """entries: [{"href", "title", "text", "stats": {label: value}}]."""
    tiles = "".join(
        f'<a class="tile" href="{e["href"]}"><h2>{html.escape(e["title"])}</h2><p>{html.escape(e["text"])}</p>'
        f'<div class="kv">' + "".join(f"<div>{html.escape(str(v))}<span>{html.escape(k)}</span></div>"
                                      for k, v in e["stats"].items()) + "</div></a>" for e in entries)
    body = f"""<main><h1>AeroSim results</h1>
<p>Flights and engines modelled in AeroSim. 3D replays run in sped-up time; drag to orbit, scroll to
zoom. Every page works offline.</p><div class="cards">{tiles}</div></main>"""
    return _page("AeroSim results", "index.html", body, theme, _HUB_CSS)
