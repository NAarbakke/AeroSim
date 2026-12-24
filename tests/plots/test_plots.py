"""Every plot renders (Agg backend) and returns a Figure."""

import numpy as np
import pytest

mpl = pytest.importorskip("matplotlib")
mpl.use("Agg")

from aerosim import plots
from aerosim.atmosphere import StandardAtmosphere
from aerosim.flight import RocketVehicle
from aerosim.flight.rocket import PointMassRocketSim
from aerosim.propulsion.solid import BatesMotor, GrainMotor
from aerosim.propulsion.solid.grains import Bates


def test_solid_and_flight_plots(tmp_path):
    curve = BatesMotor(0.05, 0.02, 0.09, 4, 0.012, 6.0, name="4-grain").thrust_curve()
    gm = GrainMotor(grains=[{"type": "bates", "diameter": 0.05, "length": 0.09,
                             "core_diameter": 0.02}],
                    nozzle={"throat_diameter": 0.008, "exit_diameter": 0.02})
    flight = PointMassRocketSim().run(RocketVehicle(dry_mass=3, diameter=0.066), curve,
                                      StandardAtmosphere())
    figs = [plots.thrust_curve(curve), plots.thrust_curve([curve, gm.thrust_curve()]),
            plots.motor_history(gm.simulate()), plots.grain_burnback(Bates(0.05, 0.09,
                                                                           core_diameter=0.02)),
            plots.flight_profile(flight)]
    for i, f in enumerate(figs):
        f.savefig(tmp_path / f"{i}.png")
        assert (tmp_path / f"{i}.png").stat().st_size > 10_000


def test_series_order_is_fixed():
    assert plots.series(0) != plots.series(1)
    with pytest.raises(ValueError):
        plots.series(8)
    with plots.themed("dark") as t:
        assert t["surface"] == "#1a1a19"
        assert plots.series(0) == "#3987e5"
    assert np.all([plots.tokens()["surface"] == "#fcfcfb"])


def test_ascent_replay_page(tmp_path):
    import json
    import re

    from aerosim.flight.rocket.orbital_ascent import AscentProgram, OrbitalAscentSim
    from aerosim.flight.vehicles import LaunchVehicle, Stage
    from aerosim.plots.replay import write_replay

    veh = LaunchVehicle(stages=[Stage("S1", 20_000, 2_000, 300, 120, isp_sl=270),
                                Stage("S2", 4_000, 500, 330, 400, max_burns=2)],
                        payload_mass=200, fairing_mass=100, diameter=1.5)
    prog = AscentProgram(target_inclination=51.6, kick_angle=12.0, vertical_time=6,
                         transfer_apogee=300e3, coast_after=100)
    res = OrbitalAscentSim(45.0, 63.0, program=prog).run(veh)
    out = tmp_path / "replay.html"
    write_replay({"A": res, "B <test>": res}, out, site=(45.0, 63.0), title="T & t")
    page = out.read_text(encoding="utf-8")
    assert "<title>T &amp; t</title>" in page
    imap = json.loads(re.search(r'type="importmap">(.*?)</script>', page).group(1))["imports"]
    assert all(u.startswith("data:text/javascript;base64,") for u in imap.values())  # offline
    assert "http" not in page.split('id="data"')[0]
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.DOTALL).group(1))
    models = data["vehicles"][0]["models"]
    assert [m["name"] for m in models] == ["A", "B <test>"]
    m = models[0]
    assert len(m["t"]) == len(m["lat"]) == len(m["alt"]) and m["events"]
    assert m["target"] == [300, 300, 51.6]
    assert m["ap"][-1] == pytest.approx(res.final_orbit.apogee_alt / 1000, abs=.006)
    assert m["pe"][-1] == pytest.approx(res.final_orbit.perigee_alt / 1000, abs=.006)
    assert m["inc"][-1] == pytest.approx(res.final_orbit.inclination, abs=.00006)
    assert np.allclose(np.linalg.norm(m["velocity"], axis=1), 1, atol=1e-5)
    assert any("ignition" in name for name, _ in m["events"])
    assert 'id="tiles"' in page and 'id="compare"' in page and data["coast"]["lines"]
    assert m["color"] != models[1]["color"]
    assert "__" not in re.sub(r'id="data">.*?</script>', "", page, flags=re.DOTALL)  # all filled

    from aerosim.plots.replay import ascent_html  # several vehicles behind a selector
    page = ascent_html([{"name": "One", "site": (45.0, 63.0), "results": {"A": res}},
                        {"name": "Two & co", "site": (50.0, 60.0), "results": {"A": res, "B": res}, "place": "Pad 2",
                         "links": [("data", "data.html")],
                         "guide": [("Burnout", 120.0, 60e3, 3000.0), ("Apogee", 900.0, None, 7e3)]}])
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.DOTALL).group(1))
    assert [v["key"] for v in data["vehicles"]] == ["one", "two---co"]
    assert data["vehicles"][1]["place"] == "Pad 2" and data["vehicles"][1]["links"] == [["data", "data.html"]]
    assert data["vehicles"][1]["guide"] == [["Burnout", 120.0, 60.0, 3.0], ["Apogee", 900.0, None, 7.0]]
    assert "<title>Rocket ascent</title>" in page and 'id="veh"' in page


def test_us76_kinetic_temperature_matches_table():
    from aerosim.atmosphere.standard import kinetic_temperature
    # US Standard Atmosphere 1976, Table I (geometric altitude)
    for z_km, T in [(0, 288.15), (11, 216.774), (50, 270.65), (100, 195.08), (150, 634.39),
                    (200, 854.56), (300, 976.01), (500, 999.24)]:
        assert kinetic_temperature(z_km * 1e3) == pytest.approx(T, abs=0.6)


def test_ascent_closeup_page():
    import json
    import re

    from aerosim.flight.rocket.orbital_ascent import AscentProgram, OrbitalAscentSim
    from aerosim.flight.vehicles import LaunchVehicle, Stage
    from aerosim.plots.ascent_closeup import ascent_closeup_html, ascent_physics

    veh = LaunchVehicle(stages=[Stage("S1", 20_000, 2_000, 300, 120, isp_sl=270),
                                Stage("S2", 4_000, 500, 330, 400, max_burns=2)],
                        payload_mass=200, fairing_mass=100, diameter=1.5)
    prog = AscentProgram(target_inclination=51.6, kick_angle=12.0, vertical_time=6,
                         transfer_apogee=300e3, coast_after=100)
    res = OrbitalAscentSim(45.0, 63.0, program=prog).run(veh)
    d = ascent_physics(res, veh, t_end=400)
    assert d["thrust"][0] < d["thrust_vac"][0]                       # back pressure at sea level
    assert d["thrust"][d["h"] > 80e3][0] == pytest.approx(d["thrust_vac"][d["h"] > 80e3][0], rel=1e-3)
    k = int(np.argmax(d["q"]))
    assert d["drag"][k] > 0 and 5e3 < d["h"][k] < 20e3               # max-Q low in the atmosphere
    for v in d["losses"].values():
        assert v[0] == 0 and np.all(np.diff(v) >= -1e-9)
    page = ascent_closeup_html(res, veh, title="Close <up>", t_end=400, links=[("flight data", "data.html")])
    assert '<a href="data.html">flight data</a>' in page
    assert "<title>Close &lt;up&gt;</title>" in page
    imap = json.loads(re.search(r'type="importmap">(.*?)</script>', page).group(1))["imports"]
    assert all(u.startswith("data:text/javascript;base64,") for u in imap.values())  # offline
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.DOTALL).group(1))
    names = [e[0] for e in data["events"]]
    assert {"Liftoff", "Mach 1", "Max-Q", "Into the stratosphere", "Kármán line"} <= set(names)
    assert len(data["f"]["t"]) == len(data["f"]["loss_drag"]) and data["layers"][0]["name"] == "Troposphere"


def test_ascent_dashboard_and_report(tmp_path):
    import json
    import re

    from aerosim.flight.rocket.orbital_ascent import AscentProgram, OrbitalAscentSim
    from aerosim.flight.vehicles import LaunchVehicle, Stage
    from aerosim.plots.ascent_dashboard import ascent_dashboard_html
    from aerosim.plots.ascent_data import ascent_dataset
    from aerosim.plots.ascent_report import report_figures, report_tex, tex

    veh = LaunchVehicle(stages=[Stage("S1", 20_000, 2_000, 300, 120, isp_sl=270),
                                Stage("S2", 4_000, 500, 330, 400, max_burns=2)],
                        payload_mass=200, fairing_mass=100, diameter=1.5)
    prog = AscentProgram(target_inclination=51.6, kick_angle=12.0, vertical_time=6, transfer_apogee=300e3)
    res = OrbitalAscentSim(45.0, 63.0, program=prog).run(veh)
    data = ascent_dataset({"Model A": (res, veh), "Model B": (res, veh)}, (45.0, 63.0), target="300 km")
    m = data["models"][0]
    s = m["summary"]
    assert s["t_mach1"] < s["t_max_q"] < s["t_insertion"] and s["max_q"] > 0
    assert s["dv_ideal"] > 7000 and all(v > 0 for v in s["losses"].values())
    assert m["enu"]["e"][0] == pytest.approx(0, abs=1e-6) and m["enu"]["n"][0] == pytest.approx(0, abs=1e-6)
    rng = np.hypot(m["enu"]["e"][-1], m["enu"]["n"][-1])           # azimuthal equidistant: true ground range
    assert rng == pytest.approx(np.interp(m["enu"]["t"][-1], m["series"]["t"], m["series"]["dr"]), rel=0.02)
    assert [o["key"] for o in m["orbits"]][-1] == "final" and m["events"][0]["label"] == "Lift-off"

    page = ascent_dashboard_html({**data, "title": "Ascent <A>"}, report_href="r.pdf",
                                 links=[("close-up", "c.html")])
    assert "<title>Ascent &lt;A&gt;</title>" in page and 'href="r.pdf"' in page and 'href="c.html"' in page
    assert "http" not in page.split('id="data"')[0]                   # offline: no network references
    js = json.loads(re.search(r'id="data">(.*?)</script>', page, re.DOTALL).group(1))
    assert len(js["models"]) == 2 and js["coast"]
    for cid in re.findall(r'plot3?d?\("(f-[^"]+)"', page):             # every plotted canvas exists
        assert f'id="{cid}"' in page

    src = report_tex(data, title="A & B", models_text={"Model A": "is a test."})
    assert r"\title" not in src and r"A \& B" in src and src.count(r"\begin{figure}") == 7
    assert src.count("{") == src.count("}")
    assert tex("50 % of x_1") == r"50 \% of x\_1"
    if not __import__("shutil").which("lualatex"):
        pytest.skip("no LaTeX for the PGF figures")
    names = report_figures(data, tmp_path)
    assert all((tmp_path / f"{n}.pgf").exists() for n in names)
    assert all(f"figures/{n}.pgf" in src for n in names)


def test_site_pages():
    import json
    import re

    from aerosim.plots import site
    t = np.linspace(0, 10, 50)
    pos = np.c_[t * 10, np.zeros_like(t), 1000 - t * 90]
    model = {"name": "B <1>", "t": t, "pos": pos, "channels": {"alt": pos[:, 2], "thr": np.r_[np.full(49, 0.5), np.nan]},
             "events": [("Touchdown", 10.0)], "throttle": np.full(50, 0.5), "thrust_dir": np.tile([0, 0, 1.0], (50, 1))}
    page = site.scene_replay_html([model], "Landing & test", cards=[{"k": "alt", "label": "altitude", "d": 0}],
                                  charts=[{"k": "alt", "label": "Altitude"}], body="booster",
                                  vehicle={"length": 47, "diameter": 3.66}, current="landing.html")
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.DOTALL).group(1))
    assert data["models"][0]["ch"]["thr"][-1] is None                 # NaN written as a gap, valid JSON
    assert "<title>Landing &amp; test</title>" in page and 'aria-current=page' in page
    assert "http" not in page.split('id="data"')[0]                   # offline: no network references
    hub = site.hub_html([{"href": "landing.html", "title": "Landing", "text": "x", "stats": {"miss, m": "0.0"}}])
    assert 'href="landing.html"' in hub


def test_theme_switch():
    import json
    import re

    from aerosim.plots import site
    from aerosim.plots.style import THEMES, rc
    from aerosim.plots.web import nav, theme_tag
    page = site.hub_html([{"href": "a.html", "title": "A", "text": "x", "stats": {}}])
    head = re.search(r'<style id="aerosim-themes">(.*?)</style><script>(.*?)</script>', page, re.DOTALL)
    assert head and ":root[data-theme=carbon]" in head.group(1) and "--font:" in head.group(1)
    assert "font/woff;base64," in head.group(1)                      # Latin Modern embedded: offline
    themes = json.loads(re.search(r"var T=(\{.*?\}),F=", head.group(2)).group(1))
    assert set(themes) == {"dark", "carbon", "paper"} and themes["carbon"]["academic"] and themes["carbon"]["page"] == "#000000"
    assert themes["paper"]["key_inside"] and themes["paper"]["series"][0] == "#000000" and themes["paper"]["weights"]
    assert ":root[data-font=technical]" in head.group(1) and "aerosim-font" in head.group(2)
    assert "__" not in re.sub(r"<script.*?</script>", "", page, flags=re.DOTALL).replace("__init__", "")
    assert 'class="theme"' in nav([("A", "a.html")], "a.html")
    assert json.loads(re.search(r'id="theme">(.*?)</script>', theme_tag("dark")).group(1))["name"] == "dark"
    r = rc("carbon")
    assert r["axes.facecolor"] == THEMES["carbon"]["page"] and r["xtick.direction"] == "in" and not r["axes.grid"]


def test_engine_model_geometry():
    pytest.importorskip("skfmm")
    from aerosim.plots.engine_models import nozzle_fields
    from aerosim.propulsion.solid.grains import make_grain
    b = make_grain({"type": "bates", "diameter": 0.05, "length": 0.09, "core_diameter": 0.02})
    hole = b.port_outline(0.005)["holes"][0]
    assert np.hypot(*hole.T) == pytest.approx(0.015)               # core radius + web
    assert b.port_outline(b.web_max)["holes"] == []                 # burned out
    f = make_grain({"type": "finocyl", "diameter": 0.05, "length": 0.09, "core_diameter": 0.016,
                    "fin_length": 0.008, "fin_width": 0.003, "num_fins": 6})
    loops = f.port_outline(0.0)["holes"]
    area = sum(0.5 * abs(np.dot(l[:, 0], np.roll(l[:, 1], 1)) - np.dot(l[:, 1], np.roll(l[:, 0], 1))) for l in loops)
    assert area == pytest.approx(f.port_area(0.0), rel=0.03)         # outline encloses the port area
    x = np.linspace(-0.1, 0.3, 41)
    r = 0.05 + np.where(x < 0, -x * 0.5, x * 0.6)                   # throat at x = 0
    fl = nozzle_fields(x, r, 3500.0, 10e6, 1.2)
    i = int(np.argmin(r))
    assert fl["M"][i] == pytest.approx(1.0) and fl["M"][0] < 1 < fl["M"][-1]
    assert fl["T"][0] > fl["T"][i] > fl["T"][-1] and fl["p"][0] > fl["p"][-1]


def test_theme_head_script_parses():
    import re
    import shutil
    import subprocess

    from aerosim.plots.web import theme_head
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = re.search(r"<script>(.*?)</script>", theme_head("dark"), re.DOTALL).group(1)
    r = subprocess.run([node, "--check", "-"], check=False, input=js, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_orbit_page_physics_matches_python(tmp_path):
    """The live orbit page's RK4 + J2 propagator (run under Node) tracks aerosim.flight.orbits.gravity
    integrated by DOP853 over a day, conserves the J2 energy, and its node drift matches theory."""
    import json
    import math
    import shutil
    import subprocess

    from scipy.integrate import solve_ivp

    from aerosim.flight.orbits import FLAT, J2, MU, OMEGA, RE, gravity
    from aerosim.plots.orbit import PHYSICS_JS, circular_orbit, orbit_html

    page = orbit_html(550, 53)
    assert 'id="compareBurn"' in page and 'id="flightPath"' in page
    assert 'id="autopause"' in page and 'id="pip"' in page
    assert "PHYSICS_JS" not in page and "__" not in page.split("<script type=\"module\">")[1][:200]
    c = circular_orbit(550, 53)
    assert abs(c["period_min"] - 95.6) < 0.1 and abs(c["sso_inc_deg"] - 97.6) < 0.05
    assert -4.6 < c["raan_rate_deg_day"] < -4.4

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    r0 = RE + 550e3
    v0 = math.sqrt(MU / r0)
    i = math.radians(53)
    s0 = [r0, 0.0, 0.0, 0.0, v0 * math.cos(i), v0 * math.sin(i)]
    K = {"mu": MU, "re": RE, "j2": J2, "omega": OMEGA, "flat": FLAT}
    js = tmp_path / "prop.js"
    js.write_text(PHYSICS_JS + f"""
const K = {json.dumps(K)}; let s = {json.dumps(s0)}; const E0 = energy(K, s);
let acc = 0, last = elements(K, s).raan, tn = 0, t = 0;
for (let k = 0; k < 8640; k++) {{ const z0 = s[2]; s = rk4(K, s, 10); t += 10;
  if (z0 < 0 && s[2] >= 0) {{ const r = elements(K, s).raan; let d = r - last;
    d -= 2 * Math.PI * Math.round(d / (2 * Math.PI)); acc += d; last = r; tn = t; }} }}
console.log(JSON.stringify({{s, dE: Math.abs(energy(K, s) / E0 - 1), drift: acc / tn * 86400 * 180 / Math.PI}}));
""", encoding="utf-8")
    out = json.loads(subprocess.run([node, str(js)], capture_output=True, text=True, check=True).stdout)
    ref = solve_ivp(lambda t, y: np.r_[y[3:], gravity(y[:3])], (0, 86400), s0, method="DOP853",
                    rtol=1e-12, atol=1e-6).y[:, -1]
    err = np.linalg.norm(np.array(out["s"][:3]) - ref[:3])
    print(f"pos err {err:.2f} m, dE {out['dE']:.1e}, drift {out['drift']:.4f} vs {c['raan_rate_deg_day']:.4f}")
    assert err < 50.0      # m after 15 orbits
    assert out["dE"] < 1e-9
    assert abs(out["drift"] / c["raan_rate_deg_day"] - 1) < 0.02


def test_orbit_page_descent_matches_python(tmp_path):
    """The page's 550 -> 150 km rocket descent (bisection on burn 1 under J2, run under Node) gives
    the same burns and transfer time as descent_plan in Python, close to the two-body Hohmann."""
    import json
    import math
    import shutil
    import subprocess

    from aerosim.flight.orbits import FLAT, J2, MU, OMEGA, RE
    from aerosim.plots.orbit import PHYSICS_JS, descent_plan, hohmann

    py = descent_plan(550, 53, 150, 300)
    ho = hohmann(550, 150)
    assert abs(py["height"] - 150e3) < 1.0
    assert abs(py["dv"] - ho["dv"]) < 5 and abs(py["t"] - ho["t"]) < 120      # J2 + ellipsoid shift
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    r0, i = RE + 550e3, math.radians(53)
    v0 = math.sqrt(MU / r0)
    K = {"mu": MU, "re": RE, "j2": J2, "omega": OMEGA, "flat": FLAT}
    js = tmp_path / "descent.js"
    js.write_text(PHYSICS_JS + f"""
const K = {json.dumps(K)};
const s = propagate(K, {json.dumps([r0, 0, 0, 0, v0 * math.cos(i), v0 * math.sin(i)])}, 300, 10);
console.log(JSON.stringify(descentPlan(K, s, 150e3, 10)));
""", encoding="utf-8")
    out = json.loads(subprocess.run([node, str(js)], capture_output=True, text=True, check=True).stdout)
    assert abs(out["dv1"] - py["dv1"]) < 0.01 and abs(out["dv2"] - py["dv2"]) < 0.01
    assert abs(out["t"] - py["t"]) < 0.5 and abs(out["h"] - 150e3) < 1.0


def test_orbit_page_direct_descent_matches_python(tmp_path):
    """The page's 10-minute direct path (one burn to a point at 150 km, least-dv angle, then
    reentry under J2 + drag, run under Node) matches direct_descent in Python: same burn, impact
    time, peak deceleration and impact point; and the chosen angle is a dv minimum."""
    import json
    import math
    import shutil
    import subprocess

    from aerosim.flight.orbits import FLAT, J2, MU, OMEGA, RE
    from aerosim.plots.orbit import PHYSICS_JS, atmosphere_table, direct_descent, rocket_constants

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    r0, i = RE + 550e3, math.radians(53)
    v0 = math.sqrt(MU / r0)
    K = {"mu": MU, "re": RE, "j2": J2, "omega": OMEGA, "flat": FLAT}
    KR = {**K, "atm": atmosphere_table(), **rocket_constants()}
    js = tmp_path / "direct.js"
    js.write_text(PHYSICS_JS + f"""
const K = {json.dumps(K)}, KR = {json.dumps(KR)};
const s = propagate(K, {json.dumps([r0, 0, 0, 0, v0 * math.cos(i), v0 * math.sin(i)])}, 300, 10);
const p = directPlan(KR, s, 150e3, 600, null), r = directReport(KR, s, p, 150e3, 600, 0, 300);
const side = d => Math.hypot(...shootDirect(KR, s, aheadPoint(KR, s, p.ang + d, 150e3), 600, p.dvv));
console.log(JSON.stringify({{ang: p.ang, dvv: p.dvv, dv: p.dv, tImpact: r.tImpact, gMax: r.gMax,
  lat: r.impact.lat, lon: r.impact.lon, lo: side(-0.02), hi: side(0.02)}}));
""", encoding="utf-8")
    js_out = json.loads(subprocess.run([node, str(js)], capture_output=True, text=True, check=True).stdout)
    py = direct_descent(550, 53, 600, js_out["ang"])
    assert js_out["lo"] > js_out["dv"] and js_out["hi"] > js_out["dv"]       # least-dv angle
    assert 550 < js_out["dv"] < 650
    assert abs(js_out["dv"] - py["dv"]) < 0.5
    assert abs(js_out["tImpact"] - py["t_impact"]) < 3.0
    assert abs(js_out["gMax"] / py["g_max"] - 1) < 0.02
    assert abs(js_out["lat"] - py["lat"]) < 0.05 and abs(js_out["lon"] - py["lon"]) < 0.05
    print({k: round(v, 3) for k, v in js_out.items() if not isinstance(v, list)},
          {k: round(v, 3) for k, v in py.items() if not isinstance(v, list)})


def test_orbit_page_finite_burn_matches_python(tmp_path):
    """The page's rocket as flown: spring separation, coast, a finite 3 kN burn (mass falling) aimed
    by Newton at the 150 km point 10 minutes after ignition, then reentry - Node against
    direct_descent(engine=True) in Python."""
    import json
    import math
    import shutil
    import subprocess

    from aerosim.flight.orbits import FLAT, J2, MU, OMEGA, RE
    from aerosim.plots.orbit import PHYSICS_JS, ROCKET, atmosphere_table, direct_descent, rocket_constants

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    r0, i = RE + 550e3, math.radians(53)
    v0 = math.sqrt(MU / r0)
    K = {"mu": MU, "re": RE, "j2": J2, "omega": OMEGA, "flat": FLAT}
    KR = {**K, "atm": atmosphere_table(), **rocket_constants()}
    js = tmp_path / "finite.js"
    js.write_text(PHYSICS_JS + f"""
const K = {json.dumps(K)}, KR = {json.dumps(KR)}, ENG = {{F: KR.F, ve: KR.ve}};
const sr = propagate(K, {json.dumps([r0, 0, 0, 0, v0 * math.cos(i), v0 * math.sin(i)])}, 300, 10);
const rr = Math.hypot(sr[0], sr[1], sr[2]), u = [sr[0] / rr, sr[1] / rr, sr[2] / rr];
const s7 = [0, 1, 2].map(k => sr[k] - KR.sep_offset * u[k]).concat([0, 1, 2].map(k => sr[3 + k] - KR.sep_dv * u[k]), [KR.m0]);
const sI = fly(KR, s7, KR.coast).s;
const p = directPlan(KR, sI, 150e3, 600, null, ENG), r = directReport(KR, sI, p, 150e3, 600, 0, 310, ENG);
console.log(JSON.stringify({{ang: p.ang, dv: p.dv, dur: r.dur, mp: r.mp, tImpact: r.tImpact, gMax: r.gMax,
  lat: r.impact.lat, lon: r.impact.lon}}));
""", encoding="utf-8")
    j = json.loads(subprocess.run([node, str(js)], capture_output=True, text=True, check=True).stdout)
    py = direct_descent(550, 53, 600, j["ang"], engine=True)
    print(j, {k: v for k, v in py.items() if k != "dvv"})
    assert j["mp"] < ROCKET["mass"] - ROCKET["dry_mass"]
    assert abs(j["dv"] - py["dv"]) < 0.5 and abs(j["dur"] - py["burn_time"]) < 0.05
    assert abs(j["mp"] - py["propellant"]) < 0.05
    assert abs(j["tImpact"] - py["t_impact"]) < 3.0 and abs(j["gMax"] / py["g_max"] - 1) < 0.02
    assert abs(j["lat"] - py["lat"]) < 0.05 and abs(j["lon"] - py["lon"]) < 0.05


def _turbojet_fixture():
    st = [{"station": k, "name": n, "tt": 288.0 + i * 100, "pt": 1e5 * (1 + i), "ts": 280.0 + i * 90,
           "ps": 9e4 * (1 + i), "mach": 0.1 * i, "v": 50.0 * i, "w": 70.0, "area": None if k == "0" else 0.3}
          for i, (k, n) in enumerate([("0", "Free stream"), ("2", "Compressor face"), ("3", "Compressor exit"),
                                      ("4", "Turbine inlet"), ("5", "Turbine exit"), ("8", "Nozzle throat"),
                                      ("9", "Nozzle exit")])]
    case = {"key": "takeoff", "label": "Takeoff", "desc": "sea-level static", "alt": 0.0, "mach": 0.0, "power": 1.0,
            "stations": st,
            "perf": {"thrust": 5e4, "tsfc_lb_lbf_h": 0.75, "air_flow": 76.0, "opr": 13.5, "t4": 1210.0, "rpm": 8070.0},
            "comp": {"pr": 13.5, "eff": 0.83, "power": 2.9e7, "wc": 76.0, "nc": 8070.0, "nc_map": 1.0, "rline": 2.0,
                     "smw": 19.0, "tr": 2.3},
            "turb": {"pr": 4.5, "eff": 0.86, "power": 2.9e7, "tr": 1.36},
            "burner": {"wf": 1.1, "far": 0.0146, "dpqp": 0.03, "dt": 550.0},
            "nozz": {"pr": 2.9, "fg": 5e4, "at": 0.197, "ae": 0.215, "m9": 1.34, "v9": 690.0},
            "inlet": {"recovery": 1.0, "ram_drag": 0.0, "m2": 0.6},
            "energy": {"thermal": 0.38, "propulsive": 0.0, "overall": 0.0, "specific_thrust": 693.0}}
    row = lambda **k: {"thrust": 40.0, "tsfc": 0.8, "t4": 1100.0, "rpm": 7800.0, "air": 60.0, "wc": 70.0, "pr": 12.0,
                       "smw": 20.0, "gross": 50.0, "ram": 10.0, "v9": 600.0, "eta_th": 0.4, "eta_p": 0.5,
                       "eta_o": 0.2, **k}
    return {"design": {"comp_pr": 13.5, "t4": 1210.0, "thrust": 52.8e3}, "t4_idle": 726.0,
            "map": {"lines": [{"nc": 0.9, "wc": [60, 65], "pr": [11, 9]}, {"nc": 1.0, "wc": [70, 76], "pr": [15, 12]}],
                    "stall": {"wc": [60, 70], "pr": [11, 15]}, "design_rpm": 8070.0},
            "cases": [case], "sweeps": {"throttle": [row(power=0.5), row(power=1.0)],
                                        "mach": [row(mach=0.6), row(mach=1.0)], "alt": [row(alt=0.0), row(alt=4.0)]}}


def test_turbojet_page():
    import re
    import shutil
    import subprocess

    from aerosim.plots.site import PAGES, retitle
    from aerosim.plots.turbojet import turbojet_html
    from aerosim.plots.web import nav
    page = retitle(turbojet_html(_turbojet_fixture(), nav=nav(PAGES, "turbojet.html")), "turbojet.html")
    assert "<title>AeroSim · Turbojet flow path</title>" in page
    assert 'id="schem"' in page and 'id="stations"' in page and 'id="map"' in page
    assert '<a href="turbojet.html" aria-current=page>Turbojet</a>' in page
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    for js in re.findall(r"<script>(.*?)</script>", page, re.DOTALL):
        r = subprocess.run([node, "--check", "-"], check=False, input=js, capture_output=True, text=True,
                           encoding="utf-8")
        assert r.returncode == 0, r.stderr
