"""Turbojet flow-path page: a pyCycle one-spool turbojet analysed station by station.

``turbojet_data()`` solves the engine (``aerosim.propulsion.adapters.pycycle_engine``) at a set of
operating points and along three off-design sweeps; ``turbojet_html(data, nav=...)`` draws it:

- a schematic section of the engine (inlet, compressor, combustor, turbine, convergent-divergent
  nozzle) coloured along the flow path by the chosen station quantity, with the stations marked;
  the throat and exit radii are the nozzle's real areas, everything else is drawn to proportion
- under it, on the same axial scale, the station values: total and static temperature and
  pressure, Mach number and velocity
- the components at that point (inlet recovery, compressor pressure ratio / efficiency / power /
  stall margin, combustor fuel-air ratio, turbine, nozzle) and the energy balance (thermal,
  propulsive and overall efficiency with Jet-A's lower heating value)
- the compressor map (pyCycle's AXI5 map, scaled to the design point) with the sea-level
  operating line and the operating points
- off design: throttle at sea level, Mach at 11 km and altitude at Mach 0.8

Every number comes from the pyCycle solution; nothing on the page is computed in the browser
except the drawing.
"""

from __future__ import annotations

import math
import warnings

from aerosim.plots.web import CHART_JS, CSS, data_tag, theme_tag, themed

LHV_JETA = 43.2e6           # J/kg, lower heating value of Jet-A (for the efficiencies only)
LBM = 0.45359237            # kg per lbm (pyCycle's map flows are in lbm/s)

# (key, label, description, altitude m, Mach, power 0..1)
CASES = [
    ("takeoff", "Takeoff", "sea-level static, full power (the design point)", 0.0, 0.0, 1.0),
    ("part", "Part power", "sea-level static, 50 % power", 0.0, 0.0, 0.5),
    ("climb", "Climb", "3 km, Mach 0.6, 95 % power", 3000.0, 0.6, 0.95),
    ("cruise", "Subsonic cruise", "11 km, Mach 0.85, 85 % power", 11000.0, 0.85, 0.85),
    ("dash", "Supersonic dash", "11 km, Mach 1.6, 85 % power", 11000.0, 1.6, 0.85),
]
THROTTLE = [1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2]                   # sea-level static
MACHS = [1.8, 1.6, 1.4, 1.2, 1.0, 0.8, 0.6]      # at 11 km, 85 % power (slower does not converge there)
ALTS = [14e3, 12e3, 10e3, 8e3, 6e3, 4e3, 2e3, 0.0]                         # at Mach 0.8, 85 % power


def _f(x, d=4):
    return None if x is None or not math.isfinite(x) else round(float(x), d)


def _detail(e, pt: str) -> dict:
    """Everything the page shows about one solved point (``pt`` = "DESIGN" or "OD")."""
    p = e._prob
    g = lambda k, u=None: float(p.get_val(f"{pt}.{k}", units=u)[0])
    perf = e._point(pt)
    st = e.stations(pt)
    st[0]["w"] = st[1]["w"]                          # free stream: the captured air flow
    if st[0]["mach"] < 0.05:
        st[0]["area"] = float("nan")                 # static: the capture area is undefined
    s = {x["station"]: x for x in st}
    v0, v9, m0, m9 = s["0"]["v"], s["9"]["v"], s["2"]["w"], s["9"]["w"]
    fn, wf = perf["thrust"], perf["fuel_flow"]
    dke = 0.5 * (m9 * v9 ** 2 - m0 * v0 ** 2)        # kinetic power added to the stream, W
    q = wf * LHV_JETA
    comp = {"pr": g("comp.PR"), "eff": g("comp.eff"), "power": -g("comp.power", "W"),
            "wc": g("comp.Wc", "kg/s"), "nc": g("comp.Nc", "rpm"), "nc_map": g("comp.map.NcMap"),
            "rline": g("comp.map.RlineMap"), "smw": g("comp.SMW"), "tr": s["3"]["tt"] / s["2"]["tt"]}
    turb = {"pr": g("turb.PR"), "eff": g("turb.eff"), "power": g("turb.power", "W"),
            "tr": s["4"]["tt"] / s["5"]["tt"]}
    burner = {"wf": wf, "far": perf["far"], "dpqp": g("burner.dPqP"), "dt": s["4"]["tt"] - s["3"]["tt"]}
    nozz = {"pr": s["8"]["pt"] / s["0"]["ps"], "fg": g("nozz.Fg", "N"), "at": s["8"]["area"],
            "ae": s["9"]["area"], "m9": s["9"]["mach"], "v9": v9}
    inlet = {"recovery": s["2"]["pt"] / s["0"]["pt"], "ram_drag": perf["ram_drag"], "m2": s["2"]["mach"]}
    energy = {"thermal": dke / q, "propulsive": fn * v0 / dke if dke > 0 else 0.0,
              "overall": fn * v0 / q, "specific_thrust": fn / m0}
    clean = lambda d: {k: _f(v) for k, v in d.items()}
    return {"perf": clean(perf), "stations": [{k: (v if isinstance(v, str) else _f(v)) for k, v in x.items()}
                                              for x in st],
            "comp": clean(comp), "turb": clean(turb), "burner": clean(burner), "nozz": clean(nozz),
            "inlet": clean(inlet), "energy": clean(energy)}


def _compressor_map(e) -> dict:
    """pyCycle's AXI5 compressor map scaled to the design point: speed lines (corrected flow kg/s,
    pressure ratio) and the stall line (the map's R-line 1)."""
    import pycycle.api as pyc
    p = e._prob
    s_wc, s_pr, s_nc = (float(p.get_val(f"DESIGN.comp.{k}")[0]) for k in ("s_Wc", "s_PR", "s_Nc"))
    m = pyc.AXI5
    wc, pr = m.WcMap[0] * s_wc * LBM, (m.PRmap[0] - 1) * s_pr + 1
    lines = [{"nc": _f(nc, 3), "wc": [_f(x, 3) for x in wc[i]], "pr": [_f(x, 3) for x in pr[i]]}
             for i, nc in enumerate(m.NcMap)]
    return {"lines": lines, "stall": {"wc": [_f(x, 3) for x in wc[:, 0]], "pr": [_f(x, 3) for x in pr[:, 0]]},
            "design_rpm": _f(s_nc, 1)}


def turbojet_data(engine=None, log=print) -> dict:
    """Solve the turbojet at ``CASES`` and along the throttle, Mach and altitude sweeps (a few
    minutes: every point is reached by continuation from the previous one)."""
    from aerosim.core import AerosimError
    from aerosim.propulsion.adapters.pycycle_engine import PyCycleEngine
    e = engine or PyCycleEngine("turbojet")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        e.design_point()
        out = {"design": {k: _f(v) for k, v in e.design.items()}, "t4_idle": _f(e.t4_idle, 1),
               "map": _compressor_map(e), "cases": [], "sweeps": {}}

        def solve(alt, mach, power):
            try:
                e.operating_point(alt, mach, power)
                return _detail(e, "OD")
            except AerosimError as err:
                log(f"turbojet: no solution at {alt:.0f} m, Mach {mach}, power {power}: {str(err)[:80]}")
                return None

        def row(d, **extra):
            if d is None:
                return None
            pf, c, en, s9 = d["perf"], d["comp"], d["energy"], d["stations"][-1]
            return {**extra, "thrust": _f(pf["thrust"] / 1e3), "tsfc": pf["tsfc_lb_lbf_h"], "t4": pf["t4"],
                    "rpm": pf["rpm"], "air": pf["air_flow"], "wc": c["wc"], "pr": c["pr"], "smw": c["smw"],
                    "gross": _f(pf["gross_thrust"] / 1e3), "ram": _f(pf["ram_drag"] / 1e3), "v9": s9["v"],
                    "eta_th": en["thermal"], "eta_p": en["propulsive"], "eta_o": en["overall"]}

        thr = [row(solve(0.0, 0.0, pw), power=pw) for pw in THROTTLE]
        log("turbojet: throttle sweep")
        for key, label, desc, alt, mach, pw in CASES:
            d = solve(alt, mach, pw)
            if d is not None:
                out["cases"].append({"key": key, "label": label, "desc": desc, "alt": alt, "mach": mach,
                                     "power": pw, **d})
            log(f"turbojet: {label}")
        mach = [row(solve(11e3, m, 0.85), mach=m) for m in MACHS]
        log("turbojet: Mach sweep")
        alt = [row(solve(h, 0.8, 0.85), alt=h / 1e3) for h in ALTS]
        log("turbojet: altitude sweep")
    out["sweeps"] = {"throttle": [r for r in thr if r][::-1], "mach": [r for r in mach if r][::-1],
                     "alt": [r for r in alt if r][::-1]}
    return out


_CSS = r"""
main{max-width:1280px;margin:0 auto;padding:18px 24px 48px}
main>h1{font-size:22px;margin:6px 0 2px}main>p.lead{color:var(--ink2);margin:0 0 14px;max-width:900px}
section{margin:26px 0 8px}section>h2{font-size:17px;margin:0 0 2px}
section>p{color:var(--ink2);margin:0 0 12px;max-width:900px}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px 18px;margin:0 0 12px}
.seg{display:flex;border:1px solid var(--axis);border-radius:7px;overflow:hidden}
.seg button{border:0;border-radius:0;border-right:1px solid var(--axis);background:var(--page);padding:6px 14px}
.seg button:last-child{border-right:0}.seg button[aria-pressed=true]{background:var(--accent);color:var(--page);font-weight:600}
#desc{color:var(--ink2);font-size:13px}
.tiles{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:8px;margin:0 0 12px}
.tile{border:1px solid var(--grid);border-radius:8px;padding:8px 12px;background:var(--surface)}
.tile b{display:block;font-size:19px;font-variant-numeric:tabular-nums}.tile span{font-size:11.5px;color:var(--ink2)}
.panel{border:1px solid var(--grid);border-radius:8px;background:var(--surface);padding:12px 14px;min-width:0;position:relative}
.panel h3{margin:0 0 4px}.cap{font-size:12px;color:var(--ink2);margin:6px 0 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:12px}
.grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
svg.eng{display:block;width:100%;height:auto;user-select:none}
svg .flow{stroke:none}svg .wall{fill:var(--grid);stroke:var(--axis);stroke-width:1.2}
svg .hub{fill:var(--grid);stroke:var(--axis);stroke-width:1.2}
svg .blade{fill:var(--ink2);opacity:.55}svg .tblade{fill:var(--ink);opacity:.6}
svg .liner{fill:none;stroke:var(--ink2);stroke-width:1.2;stroke-dasharray:5 4}
svg .cl{stroke:var(--axis);stroke-width:1;stroke-dasharray:10 4 2 4}
svg .stl{stroke:var(--ink2);stroke-width:1;stroke-dasharray:3 4}
svg .stl.on{stroke:var(--ink);stroke-width:1.6;stroke-dasharray:none}
svg .badge{fill:var(--page);stroke:var(--ink2);stroke-width:1.2}svg .badge.on{stroke:var(--accent);stroke-width:2.4}
svg text{fill:var(--ink);font-family:var(--font)}svg .lab{font-size:15px;font-weight:600}
svg .sub{fill:var(--ink2);font-size:12px}svg .num{font-size:13px;font-weight:700;text-anchor:middle}
svg .tick{fill:var(--ink2);font-size:12px}svg .grd{stroke:var(--grid);stroke-width:1}
svg .ax{stroke:var(--axis);stroke-width:1}svg .rowt{font-size:13px;font-weight:600}
svg .val{font-size:11.5px;fill:var(--ink2);text-anchor:middle;font-variant-numeric:tabular-nums}
svg .bracket{stroke:var(--ink2);stroke-width:1;fill:none}
svg .fuel{stroke:var(--ink2);stroke-width:1.4;fill:none}
.cbar{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--ink2);margin:4px 0 0 70px;max-width:520px}
.cbar canvas{height:10px;flex:1;min-width:0;border-radius:3px}
.tip{position:absolute;pointer-events:none;background:var(--page);border:1px solid var(--axis);border-radius:6px;
padding:6px 9px;font-size:12px;white-space:nowrap;display:none;z-index:5;font-variant-numeric:tabular-nums}
.tip table{font-size:12px;width:auto}.tip td,.tip th{padding:1px 6px;border:0}
.kv{display:grid;grid-template-columns:repeat(3,1fr);gap:6px 10px}
.kv div{font-variant-numeric:tabular-nums;font-size:15px;font-weight:600}
.kv span{display:block;font-size:11px;font-weight:400;color:var(--ink2)}
.comp h3{display:flex;align-items:center;gap:8px}.comp h3 i{font-style:normal;font-weight:500;color:var(--ink2);font-size:12px}
"""

_JS = r"""
const D = JSON.parse(document.getElementById("data").textContent), C = TKC.series;
const $ = id => document.getElementById(id), NS = "http://www.w3.org/2000/svg";
const el = (tag, attrs = {}, parent) => { const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (parent) parent.append(e); return e; };
const fx = (v, d = 0) => v == null ? "–" : (+v).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});

// ---------- geometry (in inlet diameters D; radii in inlet radii R), after engine_models.gas_turbine
const S0 = D.cases[0].stations, st0 = Object.fromEntries(S0.map(s => [s.station, s]));
const R2 = Math.sqrt(st0["2"].area / Math.PI), rA = a => Math.sqrt(a / Math.PI) / R2;
const POS = {"0": -0.55, "2": 0.8, "3": 2.2, "4": 3.0, "5": 3.45, "8": 3.9, "9": 4.4};
const CAS = [[0, 1.08], [0.8, 1.0], [2.2, 1.0], [2.4, 1.15], [3.0, 1.15], [3.45, 1.05], [3.9, rA(st0["8"].area)], [4.4, rA(st0["9"].area)]];
const HUB = [[0.5, 0], [0.62, 0.3], [0.8, 0.45], [2.2, 0.72], [2.4, 0.6], [3.0, 0.6], [3.45, 0.62], [3.6, 0.5], [3.8, 0]];
const interp = (pts, x) => { if (x <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (x <= pts[i][0]) { const [a, b] = [pts[i - 1], pts[i]];
    return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]); } return pts.at(-1)[1]; };
const VW = 1000, L = 78, RM = 26, X0 = -0.75, X1 = 4.95;
const X = x => L + (x - X0) / (X1 - X0) * (VW - L - RM);
const SCH_H = 330, CY = 175, RY = 92, Y = r => CY - r * RY, Yb = r => CY + r * RY;

// ---------- colour ramp for the flow (perceptual, dark to bright)
const RAMP = ["#1b0c41", "#4a0c6b", "#781c6d", "#a52c60", "#cf4446", "#ed6925", "#fb9b06", "#f7d13d", "#fcffa4"];
const ramp = t => { t = Math.max(0, Math.min(1, t)) * (RAMP.length - 1); const i = Math.min(Math.floor(t), RAMP.length - 2), f = t - i;
  const h = s => [1, 3, 5].map(k => parseInt(s.slice(k, k + 2), 16)), a = h(RAMP[i]), b = h(RAMP[i + 1]);
  return `rgb(${a.map((v, k) => Math.round(v + (b[k] - v) * f)).join(",")})`; };
const FIELDS = {tt: {label: "Total temperature", unit: "K", f: s => s.tt, d: 0},
                pt: {label: "Total pressure", unit: "kPa", f: s => s.pt / 1e3, d: 0},
                ts: {label: "Static temperature", unit: "K", f: s => s.ts, d: 0},
                mach: {label: "Mach number", unit: "", f: s => s.mach, d: 2},
                v: {label: "Velocity", unit: "m/s", f: s => s.v, d: 0}};
const range = {}; for (const [k, F] of Object.entries(FIELDS)) { const v = D.cases.flatMap(c => c.stations.map(F.f));
  range[k] = [Math.min(...v), Math.max(...v)]; }

let cur = 0, field = "tt", hot = null;

// ---------- schematic
const sch = $("schem"); sch.setAttribute("viewBox", `0 0 ${VW} ${SCH_H}`);
const defs = el("defs", {}, sch), grad = el("linearGradient", {id: "fg", gradientUnits: "userSpaceOnUse", x1: X(X0), x2: X(X1), y1: 0, y2: 0}, defs);
const jet = el("linearGradient", {id: "jet", x1: 0, x2: 1, y1: 0, y2: 0}, defs);
const xs = n => Array.from({length: n + 1}, (_, i) => i / n);
const path = (top, pts) => pts.map(([x, r], i) => `${i ? "L" : "M"}${X(x).toFixed(1)},${(top ? Y(r) : Yb(r)).toFixed(1)}`).join("");
// flow region: between casing and hub, upper and lower halves; free stream ahead of the lip
const casS = xs(120).map(t => 0 + t * 4.4), hubS = xs(80).map(t => 0.5 + t * 3.3);
const flowPath = top => { const c = casS.map(x => [x, interp(CAS, x)]), h = [[0, 0], ...hubS.map(x => [x, interp(HUB, x)]), [4.4, 0]].reverse();
  return path(top, c) + path(top, h).replace("M", "L") + "Z"; };
el("rect", {x: X(X0), y: Y(1.08), width: X(0) - X(X0), height: Yb(1.08) - Y(1.08), fill: "url(#fg)", opacity: 0.35}, sch);
el("path", {d: flowPath(true), class: "flow", fill: "url(#fg)"}, sch);
el("path", {d: flowPath(false), class: "flow", fill: "url(#fg)"}, sch);
// exhaust jet
el("path", {d: `M${X(4.4)},${Y(CAS.at(-1)[1])} L${X(X1)},${Y(CAS.at(-1)[1] * 1.25)} L${X(X1)},${Yb(CAS.at(-1)[1] * 1.25)} L${X(4.4)},${Yb(CAS.at(-1)[1])}Z`, fill: "url(#jet)"}, sch);
// casing walls (thickness 0.09 R) and the hub / spinner / shaft / tail cone
for (const top of [true, false]) {
  const outer = casS.map(x => [x, interp(CAS, x) + 0.09 + (x < 0.25 ? (0.25 - x) * 0.25 : 0)]);
  el("path", {d: path(top, casS.map(x => [x, interp(CAS, x)])) + path(top, outer.reverse()).replace("M", "L") + "Z", class: "wall"}, sch);
}
el("path", {d: path(true, [[0.5, 0], ...hubS.map(x => [x, interp(HUB, x)])]) + path(false, hubS.map(x => [x, interp(HUB, x)]).reverse()).replace("M", "L") + "Z", class: "hub"}, sch);
el("line", {x1: X(X0), x2: X(X1), y1: CY, y2: CY, class: "cl"}, sch);
// blade rows: compressor (rotor + stator pairs), turbine (two stages)
const row = (x, w, cls) => { const h = interp(HUB, x), c = interp(CAS, x) * 0.985;
  for (const top of [true, false]) el("rect", {x: X(x) - w / 2, y: top ? Y(c) : Yb(h), width: w, height: Math.abs(Y(c) - Y(h)), class: cls, rx: 1.5}, sch); };
for (let k = 0; k < 9; k++) row(0.9 + k * 0.155, k % 2 ? 4 : 6, "blade");
for (const x of [3.1, 3.18, 3.3, 3.38]) row(x, 6, "tblade");
// combustor liner and fuel injection
for (const top of [true, false]) {
  const yl = r => top ? Y(r) : Yb(r);
  el("path", {d: `M${X(2.45)},${yl(0.72)} Q${X(2.5)},${yl(0.95)} ${X(2.65)},${yl(1.02)} L${X(2.95)},${yl(1.0)} M${X(2.45)},${yl(0.72)} L${X(2.55)},${yl(0.66)} L${X(2.95)},${yl(0.66)}`, class: "liner"}, sch);
  el("path", {d: `M${X(2.42)},${yl(1.38)} L${X(2.42)},${yl(1.15)} L${X(2.5)},${yl(0.86)}`, class: "fuel"}, sch);
}
el("text", {x: X(2.42), y: Y(1.42) - 4, class: "sub", "text-anchor": "middle"}, sch).textContent = "fuel";
// component labels with brackets
const comps = [["Inlet", 0, 0.8], ["Compressor", 0.8, 2.2], ["Combustor", 2.2, 3.0], ["Turbine", 3.0, 3.45], ["Nozzle", 3.45, 4.4]];
for (const [n, a, b] of comps) { const yb = Yb(1.27) + 10;
  el("path", {d: `M${X(a) + 3},${yb - 5} L${X(a) + 3},${yb} L${X(b) - 3},${yb} L${X(b) - 3},${yb - 5}`, class: "bracket"}, sch);
  el("text", {x: (X(a) + X(b)) / 2, y: yb + 17, class: "lab", "text-anchor": "middle"}, sch).textContent = n; }
// stations
const stIds = S0.map(s => s.station), stLines = {}, stBadges = {};
for (const s of S0) { const x = X(POS[s.station]);
  stLines[s.station] = el("line", {x1: x, x2: x, y1: 32, y2: Yb(1.27) - 2, class: "stl"}, sch);
  stBadges[s.station] = el("circle", {cx: x, cy: 18, r: 12, class: "badge"}, sch);
  el("text", {x, y: 22.5, class: "num"}, sch).textContent = s.station; }
el("text", {x: X(POS["0"]), y: Y(0.2), class: "sub", "text-anchor": "middle"}, sch).textContent = "free stream →";
el("text", {x: X(4.72), y: CY + 4, class: "sub", "text-anchor": "middle"}, sch).textContent = "jet →";

// ---------- station charts on the same axial scale
// series: [key, legend name, colour, dashed]; static first so the total line and its values sit on top
const ROWS = [{t: "Temperature, K", s: [["ts", "static", 1, true], ["tt", "total", 0, false]], d: 0},
              {t: "Pressure, kPa", s: [["ps", "static", 1, true], ["pt", "total", 0, false]], d: 0, k: 1e-3},
              {t: "Mach number", s: [["mach", "", 2]], d: 2},
              {t: "Velocity, m/s", s: [["v", "", 3]], d: 0}];
const RH = 132, RT = 14, PAD = 22, stc = $("stations");
stc.setAttribute("viewBox", `0 0 ${VW} ${ROWS.length * RH + 6}`);
function drawStations() {
  stc.replaceChildren(); const c = D.cases[cur], S = c.stations;
  ROWS.forEach((r, ri) => {
    const top = ri * RH + RT, h = RH - RT - PAD, k = r.k || 1;
    const all = D.cases.flatMap(cc => cc.stations.flatMap(s => r.s.map(([q]) => s[q] * k)));
    const [y0, y1, st] = axisRange(Math.min(0, ...all), Math.max(...all), 3);
    const Yv = v => top + h - (v - y0) / (y1 - y0) * h;
    for (let v = y0; v <= y1 + st / 2; v += st) {
      el("line", {x1: L, x2: VW - RM, y1: Yv(v), y2: Yv(v), class: "grd"}, stc);
      el("text", {x: L - 8, y: Yv(v) + 4, class: "tick", "text-anchor": "end"}, stc).textContent = fmtN(v, st); }
    el("text", {x: L, y: top - 3, class: "rowt"}, stc).textContent = r.t;
    for (const id of stIds) el("line", {x1: X(POS[id]), x2: X(POS[id]), y1: top, y2: top + h, class: id === hot ? "stl on" : "stl"}, stc);
    let lx = VW - RM;
    r.s.forEach(([q, name, ci, dash]) => {
      const pts = S.map(s => [X(POS[s.station]), Yv(s[q] * k)]);
      el("path", {d: pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(""), fill: "none",
        stroke: C[ci], "stroke-width": 2.2, "stroke-dasharray": dash ? "6 4" : "none"}, stc);
      pts.forEach(([x, y], i) => { el("circle", {cx: x, cy: y, r: 3.6, fill: C[ci], stroke: "var(--surface)", "stroke-width": 1.5}, stc);
        if (!dash) el("text", {x, y: y - 8, class: "val"}, stc).textContent = fx(S[i][q] * k, r.d); });
      if (name) { const t = el("text", {x: lx, y: top - 3, class: "tick", "text-anchor": "end"}, stc); t.textContent = name;
        el("line", {x1: lx - t.getComputedTextLength() - 30, x2: lx - t.getComputedTextLength() - 8, y1: top - 7, y2: top - 7,
          stroke: C[ci], "stroke-width": 2.2, "stroke-dasharray": dash ? "6 4" : "none"}, stc);
        lx -= t.getComputedTextLength() + 44; }
    });
  });
}

// ---------- colouring, tiles, components
function paint() {
  const c = D.cases[cur], F = FIELDS[field], [lo, hi] = range[field], t = s => (F.f(s) - lo) / (hi - lo || 1);
  grad.replaceChildren(); jet.replaceChildren();
  for (const s of c.stations) el("stop", {offset: ((X(POS[s.station]) - X(X0)) / (X(X1) - X(X0))).toFixed(4), "stop-color": ramp(t(s))}, grad);
  const s9 = c.stations.at(-1);
  el("stop", {offset: 0, "stop-color": ramp(t(s9)), "stop-opacity": 0.85}, jet); el("stop", {offset: 1, "stop-color": ramp(t(s9)), "stop-opacity": 0}, jet);
  const cv = $("cbar"), g = cv.getContext("2d"); cv.width = 400; cv.height = 10;
  for (let i = 0; i < 400; i++) { g.fillStyle = ramp(i / 399); g.fillRect(i, 0, 1, 10); }
  $("clo").textContent = fx(lo, F.d); $("chi").textContent = `${fx(hi, F.d)} ${F.unit}`; $("cname").textContent = F.label;
}
function tiles() {
  const c = D.cases[cur], p = c.perf, e = c.energy, b = c.burner;
  const T = [[fx(p.thrust / 1e3, 1), "net thrust, kN"], [fx(p.tsfc_lb_lbf_h, 3), "TSFC, lb/(lbf·h)"],
             [fx(p.air_flow, 1), "air flow, kg/s"], [fx(b.wf, 3), "fuel flow, kg/s"], [fx(p.opr, 1), "overall pressure ratio"],
             [fx(p.t4, 0), "turbine inlet, K"], [fx(p.rpm, 0), "shaft speed, rpm"], [fx(e.specific_thrust, 0), "specific thrust, N·s/kg"]];
  $("tiles").innerHTML = T.map(([v, k]) => `<div class="tile"><b>${v}</b><span>${k}</span></div>`).join("");
  $("desc").textContent = c.desc;
}
const kv = rows => `<div class="kv">${rows.map(([v, k]) => `<div>${v}<span>${k}</span></div>`).join("")}</div>`;
function components() {
  const c = D.cases[cur], i = c.inlet, k = c.comp, b = c.burner, t = c.turb, n = c.nozz, e = c.energy, s = Object.fromEntries(c.stations.map(x => [x.station, x]));
  const P = [["Inlet", "0 → 2", [[fx(i.recovery * 100, 1) + " %", "total-pressure recovery"], [fx(i.m2, 2), "Mach at the face"], [fx(i.ram_drag / 1e3, 1), "ram drag, kN"]]],
    ["Compressor", "2 → 3", [[fx(k.pr, 2), "pressure ratio"], [fx(k.eff * 100, 1) + " %", "isentropic efficiency"], [fx(k.power / 1e6, 1), "power absorbed, MW"],
      [fx(k.wc, 1), "corrected flow, kg/s"], [fx(k.nc_map * 100, 1) + " %", "corrected speed"], [fx(k.smw, 1) + " %", "stall margin"]]],
    ["Combustor", "3 → 4", [[fx(b.far, 4), "fuel-air ratio"], [fx(b.dt, 0), "temperature rise, K"], [fx(b.dpqp * 100, 1) + " %", "total-pressure loss"]]],
    ["Turbine", "4 → 5", [[fx(t.pr, 2), "expansion ratio"], [fx(t.eff * 100, 1) + " %", "isentropic efficiency"], [fx(t.power / 1e6, 1), "power delivered, MW"],
      [fx(s["4"].tt - s["5"].tt, 0), "temperature drop, K"]]],
    ["Nozzle", "5 → 8 → 9", [[fx(n.pr, 2), "pressure ratio p<sub>t8</sub>/p<sub>0</sub>"], [fx(n.m9, 2), "exit Mach"], [fx(n.v9, 0), "exit velocity, m/s"],
      [fx(n.at, 3), "throat area, m²"], [fx(n.ae / n.at, 3), "exit / throat area"], [fx(n.fg / 1e3, 1), "gross thrust, kN"]]],
    ["Energy", "LHV 43.2 MJ/kg", [[fx(e.thermal * 100, 1) + " %", "thermal efficiency"], [fx(e.propulsive * 100, 1) + " %", "propulsive efficiency"],
      [fx(e.overall * 100, 1) + " %", "overall efficiency"]]]];
  $("comps").innerHTML = P.map(([h, sub, rows]) => `<div class="panel comp"><h3>${h}<i>${sub}</i></h3>${kv(rows)}</div>`).join("");
}

// ---------- hover: a station's values in both pictures
const tip = $("tip");
function hover(svg, ev) {
  const r = svg.getBoundingClientRect(), xv = (ev.clientX - r.left) / r.width * VW;
  let best = null, d = 1e9; for (const id of stIds) { const e = Math.abs(X(POS[id]) - xv); if (e < d) { d = e; best = id; } }
  setHot(d < 40 ? best : null);
  if (!hot) { tip.style.display = "none"; return; }
  const s = D.cases[cur].stations.find(x => x.station === hot), host = $("flow").getBoundingClientRect();
  tip.innerHTML = `<b>Station ${s.station}: ${s.name}</b><table>
    <tr><td></td><th>total</th><th>static</th></tr>
    <tr><td>T, K</td><td>${fx(s.tt, 1)}</td><td>${fx(s.ts, 1)}</td></tr>
    <tr><td>p, kPa</td><td>${fx(s.pt / 1e3, 2)}</td><td>${fx(s.ps / 1e3, 2)}</td></tr>
    <tr><td>Mach</td><td></td><td>${fx(s.mach, 3)}</td></tr><tr><td>velocity, m/s</td><td></td><td>${fx(s.v, 1)}</td></tr>
    <tr><td>mass flow, kg/s</td><td></td><td>${fx(s.w, 2)}</td></tr>
    ${s.area != null ? `<tr><td>flow area, m²</td><td></td><td>${fx(s.area, 3)}</td></tr>` : ""}</table>`;
  tip.style.display = "block";
  const x = ev.clientX - host.left + 16; tip.style.left = Math.min(x, host.width - tip.offsetWidth - 8) + "px";
  tip.style.top = (ev.clientY - host.top + 14) + "px";
}
function setHot(id) { if (id === hot) return; hot = id;
  for (const k of stIds) { stLines[k].classList.toggle("on", k === hot); stBadges[k].classList.toggle("on", k === hot); }
  drawStations(); }
for (const svg of [sch, stc]) { svg.addEventListener("mousemove", e => hover(svg, e)); svg.addEventListener("mouseleave", () => { setHot(null); tip.style.display = "none"; }); }

// ---------- compressor map
function drawMap() {
  const cv = $("map"), [c, w, h] = setup(cv), M = D.map, Lm = 46, B = 32, T = 10, W = w - Lm - 46, H = h - B - T;
  const wx = M.lines.flatMap(l => l.wc), py = M.lines.flatMap(l => l.pr);
  const [x0, x1, xs] = axisRange(Math.min(...wx) * 0.95, Math.max(...wx) * 1.02), [y0, y1, ys] = axisRange(1, Math.max(...py) * 1.03, 5);
  const Xm = x => Lm + (x - x0) / (x1 - x0) * W, Ym = y => T + H - (y - y0) / (y1 - y0) * H;
  c.fillStyle = tickInk();
  for (let y = y0; y <= y1 + ys / 2; y += ys) { yTick(c, Lm, W, Ym(y)); c.textAlign = "right"; c.fillText(fmtN(y, ys), Lm - 6, Ym(y) + 4); }
  for (let x = x0; x <= x1 + xs / 2; x += xs) { xTick(c, T, H, Xm(x)); c.textAlign = "center"; c.fillText(fmtN(x, xs), Xm(x), T + H + 14); }
  c.textAlign = "right"; c.fillText("corrected air flow, kg/s", Lm + W, h - 2);
  c.save(); c.translate(12, T + H / 2); c.rotate(-Math.PI / 2); c.textAlign = "center"; c.fillText("pressure ratio", 0, 0); c.restore();
  c.strokeStyle = TKC.ink2; c.lineWidth = 1;
  for (const l of M.lines) { c.beginPath(); l.wc.forEach((x, i) => i ? c.lineTo(Xm(x), Ym(l.pr[i])) : c.moveTo(Xm(x), Ym(l.pr[i]))); c.stroke();
    const e = l.wc.length - 1; c.fillStyle = tickInk(); c.textAlign = "center";
    c.fillText(`${Math.round(l.nc * 100)} %`, Xm(l.wc[e]), Ym(l.pr[e]) + 13); }
  c.strokeStyle = C[3]; c.lineWidth = 2; c.setLineDash([6, 4]); c.beginPath();
  M.stall.wc.forEach((x, i) => i ? c.lineTo(Xm(x), Ym(M.stall.pr[i])) : c.moveTo(Xm(x), Ym(M.stall.pr[i]))); c.stroke(); c.setLineDash([]);
  c.fillStyle = C[3]; c.textAlign = "right"; const k = M.stall.wc.length - 2; c.fillText("stall line", Xm(M.stall.wc[k]) - 6, Ym(M.stall.pr[k]));
  const op = D.sweeps.throttle; c.strokeStyle = C[0]; c.lineWidth = 2.2; c.beginPath();
  op.forEach((r, i) => i ? c.lineTo(Xm(r.wc), Ym(r.pr)) : c.moveTo(Xm(r.wc), Ym(r.pr))); c.stroke();
  c.fillStyle = C[0]; c.textAlign = "left"; c.fillText("sea-level operating line", Xm(op[1].wc) + 8, Ym(op[1].pr) + 14);
  D.cases.forEach((cs, i) => { const x = Xm(cs.comp.wc), y = Ym(cs.comp.pr);
    c.beginPath(); c.arc(x, y, i === cur ? 7 : 4.5, 0, 7); c.fillStyle = i === cur ? C[1] : TKC.ink; c.fill();
    c.lineWidth = 2; c.strokeStyle = TKC.surface; c.stroke();
    if (i === cur) { c.fillStyle = TKC.ink; c.textAlign = "right"; c.fillText(cs.label, x - 10, y - 8); } });
  frameBox(c, Lm, T, W, H);
}

// ---------- off-design charts
function plot(id, series, o) { legend($(id + "-lg"), series); lineChart($(id), {series, ...o}); }
const SW = D.sweeps, col = (rows, k) => rows.map(r => r[k]);
plot("thT", [{name: "net thrust", color: C[0], x: col(SW.throttle, "t4"), y: col(SW.throttle, "thrust"), marks: true}],
  {xl: "turbine inlet temperature, K", yu: "kN", digits: 1, xdigits: 0, zero: true});
plot("thS", [{name: "TSFC", color: C[1], x: col(SW.throttle, "thrust"), y: col(SW.throttle, "tsfc"), marks: true}],
  {xl: "net thrust, kN", yu: "lb/(lbf·h)", digits: 3, xdigits: 1});
plot("thN", [{name: "shaft speed", color: C[2], x: col(SW.throttle, "t4"), y: col(SW.throttle, "rpm"), marks: true}],
  {xl: "turbine inlet temperature, K", yu: "rpm", digits: 0, xdigits: 0});
plot("mF", [{name: "net thrust", color: C[0], x: col(SW.mach, "mach"), y: col(SW.mach, "thrust"), marks: true},
            {name: "gross thrust", color: C[2], x: col(SW.mach, "mach"), y: col(SW.mach, "gross")},
            {name: "ram drag", color: C[3], x: col(SW.mach, "mach"), y: col(SW.mach, "ram"), dash: true}],
  {xl: "Mach", yu: "kN", digits: 1, xdigits: 1, zero: true});
plot("mS", [{name: "TSFC", color: C[1], x: col(SW.mach, "mach"), y: col(SW.mach, "tsfc"), marks: true}],
  {xl: "Mach", yu: "lb/(lbf·h)", digits: 3, xdigits: 1});
plot("mE", [{name: "thermal", color: C[0], x: col(SW.mach, "mach"), y: SW.mach.map(r => r.eta_th * 100)},
            {name: "propulsive", color: C[2], x: col(SW.mach, "mach"), y: SW.mach.map(r => r.eta_p * 100)},
            {name: "overall", color: C[1], x: col(SW.mach, "mach"), y: SW.mach.map(r => r.eta_o * 100), marks: true}],
  {xl: "Mach", yu: "%", digits: 1, xdigits: 1, zero: true});
plot("aF", [{name: "net thrust", color: C[0], x: col(SW.alt, "alt"), y: col(SW.alt, "thrust"), marks: true}],
  {xl: "altitude, km", yu: "kN", digits: 1, xdigits: 0, zero: true});
plot("aW", [{name: "air flow", color: C[2], x: col(SW.alt, "alt"), y: col(SW.alt, "air"), marks: true}],
  {xl: "altitude, km", yu: "kg/s", digits: 1, xdigits: 0, zero: true});
plot("aS", [{name: "TSFC", color: C[1], x: col(SW.alt, "alt"), y: col(SW.alt, "tsfc"), marks: true}],
  {xl: "altitude, km", yu: "lb/(lbf·h)", digits: 3, xdigits: 0});

// ---------- controls
$("cases").innerHTML = D.cases.map((c, i) => `<button aria-pressed="${i === cur}" data-i="${i}">${c.label}</button>`).join("");
$("cases").onclick = e => { const b = e.target.closest("button"); if (!b) return; cur = +b.dataset.i;
  for (const x of $("cases").children) x.setAttribute("aria-pressed", x === b); update(); };
$("field").innerHTML = Object.entries(FIELDS).map(([k, F]) => `<option value="${k}">${F.label}</option>`).join("");
$("field").onchange = e => { field = e.target.value; paint(); };
function update() { paint(); tiles(); components(); drawStations(); drawMap(); }
addEventListener("resize", drawMap);
update();
"""


def turbojet_html(data: dict, nav: str = "", theme: str = "dark") -> str:
    """The turbojet page from ``turbojet_data()``."""
    d = data["design"]

    def panel(id_, title, h=200):
        return (f'<div class="panel"><h3>{title}</h3><div class="legend" id="{id_}-lg"></div>'
                f'<div class="cw"><canvas class="chart" id="{id_}" style="height:{h}px"></canvas></div></div>')
    body = f"""<main>
<h1>Turbojet flow path</h1>
<p class="lead">A one-spool turbojet in the J79 class, sized and solved with NASA's pyCycle: compressor
pressure ratio {d['comp_pr']:.1f}, turbine inlet {d['t4']:.0f} K, {d['thrust'] / 1e3:.1f} kN at sea-level static,
on pyCycle's AXI5 compressor and LPT2269 turbine maps. Pick an operating point: the section is coloured
along the flow path, and the charts under it give the state at every station on the same scale. Hover
a station for all its values.</p>
<div class="bar"><div class="seg" id="cases" role="group" aria-label="Operating point"></div>
<span id="desc"></span><label style="margin-left:auto">Colour by <select id="field"></select></label></div>
<div class="tiles" id="tiles"></div>
<div class="panel" id="flow"><svg class="eng" id="schem" role="img" aria-label="Turbojet section coloured by the chosen quantity"></svg>
<div class="cbar"><span id="cname"></span><span id="clo"></span><canvas id="cbar"></canvas><span id="chi"></span></div>
<svg class="eng" id="stations" role="img" aria-label="Station values along the engine"></svg>
<p class="cap">Stations: 0 free stream, 2 compressor face, 3 compressor exit, 4 turbine inlet, 5 turbine exit,
8 nozzle throat, 9 nozzle exit. Values exist only at the stations; the lines join them. The section is a
schematic in proportion to the inlet diameter, with the nozzle throat and exit drawn at their solved areas.
Inside the combustor pyCycle sets a low design Mach number (0.02), so velocity is near zero there.</p>
<div class="tip" id="tip"></div></div>

<section><h2>Components at this point</h2>
<p>The compressor absorbs exactly the power the turbine delivers (one shaft, no losses, no bleed); the
nozzle throat area is fixed at its design value, which together with the maps sets the air flow and shaft
speed off design. The inlet's total-pressure recovery follows MIL-E-5008B: no loss below Mach 1, then
1 &minus; 0.075 (M &minus; 1)<sup>1.35</sup> for the shocks of a supersonic inlet, so at Mach 1.6 it keeps
96 % of the free-stream total pressure, which costs about 5 % of the thrust there.</p>
<div class="grid3" id="comps"></div></section>

<section><h2>Compressor map</h2>
<p>Pressure ratio against corrected air flow on lines of constant corrected speed (per cent of design),
from pyCycle's AXI5 map scaled to this engine. Throttling back at sea level slides the operating point
down the operating line, away from the stall line; flying fast and high moves it across the speed lines.</p>
<div class="grid"><div class="panel"><h3>Operating points on the map</h3><div class="cw">
<canvas class="chart" id="map" style="height:380px"></canvas></div></div>
{panel("thT", "Throttle at sea level: thrust", 380)}</div></section>

<section><h2>Off design</h2>
<p>Throttle sets the turbine inlet temperature between {data['t4_idle']:.0f} K and {d['t4']:.0f} K. At 11 km the
engine runs at 85 % power across Mach: ram compression raises gross thrust faster than the ram drag of the
captured air grows, so net thrust still rises up to Mach 1.8, while fuel used per unit thrust climbs with speed
and propulsive efficiency improves. Climbing at Mach 0.8, thrust and air flow fall with air density, and TSFC
improves as the air cools, then levels off above the tropopause at 11 km.</p>
<div class="grid3">{panel("thS", "Throttle: TSFC against thrust")}{panel("thN", "Throttle: shaft speed")}
{panel("mF", "Mach at 11 km: thrust and ram drag")}{panel("mS", "Mach at 11 km: TSFC")}
{panel("mE", "Mach at 11 km: efficiencies")}{panel("aF", "Altitude at Mach 0.8: thrust")}
{panel("aW", "Altitude at Mach 0.8: air flow")}{panel("aS", "Altitude at Mach 0.8: TSFC")}</div></section>
</main>
{theme_tag(theme)}{data_tag(data)}
<script>{CHART_JS}{_JS}</script>"""
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Turbojet flow path</title><style>{CSS}{_CSS}</style></head><body>
{nav}
{body}
</body></html>"""
    return themed(page, theme)


__all__ = ["CASES", "turbojet_data", "turbojet_html"]
