"""A satellite propagated live on a 3D globe, as a standalone HTML page (three.js, offline).

``orbit_html(alt_km, inc_deg)`` writes a page where the orbit is integrated in the browser while
it plays, so it runs for as long as you watch it:

- dynamics   point mass + J2 gravity (``aerosim.flight.orbits``: WGS-84 mu, Re, J2), integrated
             by RK4 in an Earth-centred inertial frame with steps of at most 10 s. No drag, no
             Sun / Moon gravity, no radiation pressure.
- Earth      rotates under the orbit at the Earth rotation angle of the real UTC time the page was
             opened, so the ground track lands where it would today; the Sun sits where the
             low-precision almanac puts it, lighting the day side and casting the eclipse shadow.
- checks     the node line regresses under J2: the page measures the drift node to node and
             compares it with -3/2 n J2 (Re/a)^2 cos i; the J2 energy should stay constant to
             round-off.
- rocket     separates from the satellite at T+5 min and flies one of a menu of paths to 150 km,
             under J2 and drag (AeroSim's standard atmosphere, turning with the Earth):
             Hohmann - a retrograde burn sized by bisection so the trajectory just reaches 150 km
             above the ellipsoid, and a second burn there to circularize (``descent_plan``);
             direct - one burn that reaches a point at 150 km after 30 ... 2 min, the point picked
             for least dv, then reentry to the ground with deceleration, dynamic pressure and
             Sutton-Graves heating (``direct_descent`` is the Python reference). "Replay launch"
             replays the chosen path.
- controls   altitude, inclination (presets: Starlink, ISS, sun-synchronous, polar, equatorial),
             time scale, inertial / Earth-fixed / follow camera.

The physics is ``PHYSICS_JS`` (plain functions, no DOM) so tests can run it under Node and
compare it with ``aerosim.flight.orbits.gravity`` integrated in Python.
"""

from __future__ import annotations

import html
import json
import math
from importlib import resources

from aerosim.flight.orbits import FLAT, J2, MU, OMEGA, RE

SUN_RATE = 2 * math.pi / (365.2421897 * 86400)   # rad/s, mean motion of the Sun (SSO node rate)


def circular_orbit(alt_km: float, inc_deg: float) -> dict:
    """Circular-orbit figures at ``alt_km`` above the equatorial radius: period (min), speed
    (km/s), J2 node drift (deg/day) and the sun-synchronous inclination at that altitude (deg)."""
    a = RE + alt_km * 1e3
    n = math.sqrt(MU / a**3)
    k = 1.5 * n * J2 * (RE / a) ** 2
    c = -SUN_RATE / k
    return {"period_min": 2 * math.pi / n / 60, "speed_km_s": math.sqrt(MU / a) / 1e3,
            "raan_rate_deg_day": math.degrees(-k * math.cos(math.radians(inc_deg))) * 86400,
            "sso_inc_deg": math.degrees(math.acos(c)) if abs(c) <= 1 else None}


# the rocket the satellite fires: 100 kg wet, 30 kg dry, a 3 kN NTO/MMH engine (Isp 320 s, fired
# along a fixed direction); pushed off 2 m below the satellite by a 0.5 m/s spring, ignition 10 s
# later. In the air it tumbles (Cd 1.5 on its 0.5 m diameter), no ablation or breakup
ROCKET = {"mass": 100.0, "dry_mass": 30.0, "diameter": 0.5, "length": 2.1, "cd": 1.5,
          "nose_radius": 0.25, "thrust": 3000.0, "isp": 320.0, "sep_dv": 0.5, "sep_offset": 2.0,
          "coast": 10.0}


# direct paths offered on the page: minutes from separation to the target height
DIRECT_TOFS_MIN = (30, 20, 15, 10, 7, 5, 10 / 3, 2)


def rocket_constants(rocket: dict = ROCKET) -> dict:
    """The rocket for the page: ballistic coefficient beta = m / (Cd A) at full mass (kg/m^2),
    Cd A (m^2), nose radius (m), engine thrust F (N) and exhaust speed ve = Isp g0 (m/s), masses
    (kg) and the separation (spring dv m/s, offset m, coast to ignition s)."""
    area = math.pi * rocket["diameter"] ** 2 / 4
    return {"beta": rocket["mass"] / (rocket["cd"] * area), "cda": rocket["cd"] * area,
            "rn": rocket["nose_radius"], "F": rocket["thrust"], "ve": rocket["isp"] * 9.80665,
            "m0": rocket["mass"], "mdry": rocket["dry_mass"], "length": rocket["length"],
            "diameter": rocket["diameter"], "sep_dv": rocket["sep_dv"],
            "sep_offset": rocket["sep_offset"], "coast": rocket["coast"]}


def atmosphere_table(top_km: int = 1000, dh_km: float = 1.0) -> dict:
    """AeroSim's standard atmosphere (``aerosim.atmosphere.standard.isa``: US76 to 86 km, Vallado's
    exponential model to 1000 km) on a uniform height grid for the page: ln density and speed of
    sound; the page interpolates log-linearly."""
    from aerosim.atmosphere.standard import isa
    lr, a = [], []
    for k in range(int(top_km / dh_km) + 1):
        _, t, rho = isa(k * dh_km * 1e3)
        lr.append(round(math.log(rho), 6))
        a.append(round(math.sqrt(1.4 * 287.05287 * t), 2))
    return {"dh": dh_km * 1e3, "lr": lr, "a": a}


def hohmann(alt1_km: float, alt2_km: float) -> dict:
    """Two-body Hohmann transfer between circular orbits at radii RE + alt (spherical Earth):
    burn 1 and burn 2 (m/s, signed: negative = retrograde) and the transfer time (s)."""
    r1, r2 = RE + alt1_km * 1e3, RE + alt2_km * 1e3
    at = (r1 + r2) / 2
    dv1 = math.sqrt(MU / r1) * (math.sqrt(r2 / at) - 1)
    dv2 = math.sqrt(MU / r2) * (1 - math.sqrt(r1 / at))
    return {"dv1": dv1, "dv2": dv2, "dv": abs(dv1) + abs(dv2), "t": math.pi * math.sqrt(at**3 / MU)}


def _height(r) -> float:
    """Height above the ellipsoid (geocentric-latitude approximation, as ``orbits.altitude``)."""
    rn = math.sqrt(r[0] ** 2 + r[1] ** 2 + r[2] ** 2)
    s = r[2] / rn
    return rn - RE * (1 - FLAT * s * s)


def descent_plan(alt_km: float = 550.0, inc_deg: float = 53.0, target_km: float = 150.0,
                 t_release: float = 300.0) -> dict:
    """The page's descent, in Python: the satellite starts circular at ``alt_km`` (above the
    equatorial radius) on its ascending node, flies ``t_release`` s under J2, then the rocket
    burns retrograde with the dv1 (m/s) that makes its lowest height above the ellipsoid exactly
    ``target_km``; at that low point burn 2 (dv2, m/s) makes the velocity horizontal at circular
    speed. Returns dv1, dv2, dv, the transfer time t (s) and the reached height (m). J2 gravity
    from ``aerosim.flight.orbits``, DOP853; the page does the same with RK4 in the browser."""
    import numpy as np
    from scipy.integrate import solve_ivp
    from scipy.optimize import brentq, minimize_scalar

    from aerosim.flight.orbits import gravity

    f = lambda t, y: np.r_[y[3:], gravity(y[:3])]
    r0 = RE + alt_km * 1e3
    v0, i = math.sqrt(MU / r0), math.radians(inc_deg)
    s = solve_ivp(f, (0, t_release), [r0, 0, 0, 0, v0 * math.cos(i), v0 * math.sin(i)],
                  method="DOP853", rtol=1e-12, atol=1e-6).y[:, -1]
    P = 2 * math.pi * math.sqrt(r0**3 / MU)

    def low(dv):
        y = s.copy()
        y[3:] -= dv * y[3:] / np.linalg.norm(y[3:])
        sol = solve_ivp(f, (0, 0.75 * P), y, method="DOP853", rtol=1e-12, atol=1e-6, dense_output=True)
        ts = np.arange(0, 0.75 * P, 5.0)
        k = int(np.argmin([_height(sol.sol(t)[:3]) for t in ts]))
        m = minimize_scalar(lambda t: _height(sol.sol(t)[:3]), bounds=(ts[max(k - 1, 0)], ts[k] + 5),
                            method="bounded", options={"xatol": 1e-4})
        return m.x, m.fun, sol.sol(m.x)

    dv1 = brentq(lambda dv: low(dv)[1] - target_km * 1e3, 0.0, 1000.0, xtol=1e-6)
    tp, hp, yp = low(dv1)
    r, v = yp[:3], yp[3:]
    rh = r / np.linalg.norm(r)
    vh = v - (v @ rh) * rh
    dv2 = float(np.linalg.norm(vh / np.linalg.norm(vh) * math.sqrt(MU / np.linalg.norm(r)) - v))
    return {"dv1": dv1, "dv2": dv2, "dv": dv1 + dv2, "t": float(tp), "height": float(hp)}


def direct_descent(alt_km: float, inc_deg: float, tof: float, ang: float, target_km: float = 150.0,
                   t_release: float = 300.0, rocket: dict = ROCKET, engine: bool = False) -> dict:
    """Python reference for one direct path on the page: the satellite starts as in
    ``descent_plan``; at release the rocket burns the dv vector (Newton on the miss distance) that
    reaches the point ``ang`` rad ahead in the orbit plane at ``target_km`` above the ellipsoid
    after ``tof`` s, then flies to the ground under J2 + drag (the page's atmosphere table, air
    turning with the Earth), DOP853. Returns the dv vector and its size (m/s), the impact time
    after release (s), the peak deceleration (g) and the impact latitude / longitude (deg, with
    the Earth rotation angle zero at the start). ``engine``: as the page flies it - the spring
    separation, the coast to ignition, and a finite burn of the rocket's engine along a fixed
    direction (mass falling, drag from m / (Cd A)); ``tof`` and ``ang`` then count from ignition,
    and the result adds the burn time and propellant."""
    import numpy as np
    from scipy.integrate import solve_ivp

    from aerosim.flight.orbits import gravity

    atm, rc = atmosphere_table(), rocket_constants(rocket)
    hs, lr = np.arange(len(atm["lr"])) * atm["dh"], np.array(atm["lr"])
    w_e = np.array([0.0, 0.0, OMEGA])

    def air(y):
        h = _height(y[:3])
        rho = 0.0 if h >= hs[-1] else math.exp(np.interp(max(h, 0.0), hs, lr))
        return rho, y[3:6] - np.cross(w_e, y[:3])

    beta = lambda y: y[6] / rc["cda"] if len(y) > 6 else rc["beta"]

    def f(t, y, thrust=None):
        rho, w = air(y)
        a = gravity(y[:3]) - 0.5 * rho * np.linalg.norm(w) * w / beta(y)
        if len(y) == 6:
            return np.r_[y[3:], a]
        if thrust is not None:
            a = a + rc["F"] / y[6] * thrust
        return np.r_[y[3:6], a, -rc["F"] / rc["ve"] if thrust is not None else 0.0]

    ode = dict(method="DOP853", rtol=1e-10, atol=1e-6)
    r0 = RE + alt_km * 1e3
    v0, i = math.sqrt(MU / r0), math.radians(inc_deg)
    s = solve_ivp(lambda t, y: np.r_[y[3:], gravity(y[:3])], (0, t_release),
                  [r0, 0, 0, 0, v0 * math.cos(i), v0 * math.sin(i)], **ode).y[:, -1]
    if engine:                    # separation, then the coast to ignition
        u0 = s[:3] / np.linalg.norm(s[:3])
        s = np.r_[s[:3] - rc["sep_offset"] * u0, s[3:] - rc["sep_dv"] * u0, rc["m0"]]
        s = solve_ivp(f, (0, rc["coast"]), s, **ode).y[:, -1]

    def burn(y, dv):              # -> state after the burn of ideal dv vector, burn time, propellant
        n = np.linalg.norm(dv)
        if not engine or n < 1e-9:
            return np.r_[y[:3], y[3:6] + dv, y[6:]], 0.0, 0.0
        mp = y[6] * (1 - math.exp(-n / rc["ve"]))
        dt = mp / (rc["F"] / rc["ve"])
        return solve_ivp(lambda t, z: f(t, z, dv / n), (0, dt), y, **ode).y[:, -1], dt, mp

    u = s[:3] / np.linalg.norm(s[:3])
    hv = np.cross(s[:3], s[3:6])
    d = u * math.cos(ang) + np.cross(hv / np.linalg.norm(hv), u) * math.sin(ang)
    rt = d * (target_km * 1e3 + RE * (1 - FLAT * d[2] ** 2))
    def miss(dv):
        y, dt, _ = burn(s, dv)
        return solve_ivp(f, (0, tof - dt), y, **ode).y[:3, -1] - rt
    dv = np.zeros(3)
    for _ in range(30):
        F = miss(dv)
        if np.linalg.norm(F) < 0.01:
            break
        J = np.column_stack([miss(dv + e) - F for e in np.eye(3)])
        dv = dv + np.linalg.solve(J, -F)
    ground = lambda t, y: _height(y[:3])
    ground.terminal, ground.direction = True, -1
    y0, dt, mp = burn(s, dv)
    sol = solve_ivp(f, (0, 6 * 3600), y0, events=ground, dense_output=True, max_step=1.0, **ode)
    g = max(0.5 * air(y)[0] * np.linalg.norm(air(y)[1]) ** 2 / beta(y) / 9.80665 for y in sol.y.T)
    q, ti = sol.y[:, -1], float(sol.t[-1]) + dt
    th = OMEGA * (t_release + (rc["coast"] if engine else 0.0) + ti)
    xe, ye = q[0] * math.cos(th) + q[1] * math.sin(th), -q[0] * math.sin(th) + q[1] * math.cos(th)
    latc = math.asin(q[2] / np.linalg.norm(q[:3]))
    return {"dvv": dv.tolist(), "dv": float(np.linalg.norm(dv)), "t_impact": ti, "g_max": float(g),
            "burn_time": dt, "propellant": mp,
            "lat": math.degrees(math.atan(math.tan(latc) / (1 - FLAT) ** 2)),
            "lon": math.degrees(math.atan2(ye, xe))}


PHYSICS_JS = r"""
// K = {mu, re, j2, omega, flat}; state s = [x, y, z, vx, vy, vz] in m, m/s (ECI, z north)
function accel(K, x, y, z) {
  const r2 = x * x + y * y + z * z, r = Math.sqrt(r2), r3 = r2 * r;
  const k = 1.5 * K.j2 * K.mu * K.re * K.re / (r2 * r2 * r), f = 5 * z * z / r2;
  return [-K.mu * x / r3 + k * x * (f - 1), -K.mu * y / r3 + k * y * (f - 1),
          -K.mu * z / r3 + k * z * (f - 3)];
}
// atmosphere (only for a vehicle whose K carries one): K.atm = {dh, lr: ln density, a: speed of
// sound} on a uniform height grid from 0 (AeroSim's isa); log-linear in between, none above the top
function atmo(K, h) {
  const A = K.atm, n = A.lr.length - 1, x = Math.max(h, 0) / A.dh, i = Math.min(Math.floor(x), n - 1), f = x - i;
  if (x >= n) return {rho: 0, a: A.a[n]};
  return {rho: Math.exp(A.lr[i] + f * (A.lr[i + 1] - A.lr[i])), a: A.a[i] + f * (A.a[i + 1] - A.a[i])};
}
// air-relative velocity: the atmosphere turns with the Earth
const vAir = (K, s) => [s[3] + K.omega * s[1], s[4] - K.omega * s[0], s[5]];
// a vehicle with a 7th state element is a rocket of mass s[6]: drag uses beta = m / K.cda, and
// while K.thr = {F, ve, dir} is set its engine pushes along dir and burns F / ve kg/s
function deriv(K, s) {
  const a = accel(K, s[0], s[1], s[2]), m = s.length > 6 ? s[6] : 0;
  if (K.atm) {                   // drag: -rho |v| v / (2 beta), beta = m / (Cd A)
    const r = Math.hypot(s[0], s[1], s[2]), sl = s[2] / r, rho = atmo(K, r - K.re * (1 - K.flat * sl * sl)).rho;
    if (rho > 0) { const w = vAir(K, s), k = 0.5 * rho * Math.hypot(...w) / (m ? m / K.cda : K.beta);
      a[0] -= k * w[0]; a[1] -= k * w[1]; a[2] -= k * w[2]; }
  }
  if (K.thr && m) { const f = K.thr.F / m; a[0] += f * K.thr.dir[0]; a[1] += f * K.thr.dir[1]; a[2] += f * K.thr.dir[2]; }
  const d = [s[3], s[4], s[5], a[0], a[1], a[2]];
  if (s.length > 6) d.push(K.thr ? -K.thr.F / K.thr.ve : 0);
  return d;
}
function rk4(K, s, h) {
  const k1 = deriv(K, s), p = (k, f) => s.map((v, i) => v + f * k[i]);
  const k2 = deriv(K, p(k1, h / 2)), k3 = deriv(K, p(k2, h / 2)), k4 = deriv(K, p(k3, h));
  return s.map((v, i) => v + h / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]));
}
function propagate(K, s, dt, hmax) {
  const n = Math.max(1, Math.ceil(Math.abs(dt) / hmax)), h = dt / n;
  for (let i = 0; i < n; i++) s = rk4(K, s, h);
  return s;
}
// specific energy in the J2 field (conserved: the field is axisymmetric and time-invariant)
function energy(K, s) {
  const r = Math.hypot(s[0], s[1], s[2]), sl = s[2] / r;
  return 0.5 * (s[3] * s[3] + s[4] * s[4] + s[5] * s[5])
    - K.mu / r * (1 - K.j2 * (K.re / r) ** 2 * (1.5 * sl * sl - 0.5));
}
// osculating Keplerian elements (angles in rad)
function elements(K, s) {
  const [x, y, z, vx, vy, vz] = s, r = Math.hypot(x, y, z), v2 = vx * vx + vy * vy + vz * vz;
  const hx = y * vz - z * vy, hy = z * vx - x * vz, hz = x * vy - y * vx, h = Math.hypot(hx, hy, hz);
  const a = 1 / (2 / r - v2 / K.mu), rv = x * vx + y * vy + z * vz, c = v2 - K.mu / r;
  const e = Math.hypot(c * x - rv * vx, c * y - rv * vy, c * z - rv * vz) / K.mu;
  const raan = Math.atan2(hx, -hy), nx = Math.cos(raan), ny = Math.sin(raan);
  // argument of latitude: angle from the ascending node to r in the orbit plane
  const u = Math.atan2(z * h / Math.hypot(hx, hy) || 0, x * nx + y * ny);
  return {a, e, i: Math.acos(hz / h), raan, u: Math.hypot(hx, hy) > 1e-9 * h ? u : Math.atan2(y, x),
          period: 2 * Math.PI * Math.sqrt(a ** 3 / K.mu)};
}
// Earth rotation angle (IAU 2000), rad, at Julian date jd (UT1 ~ UTC)
function gmst(jd) {
  const f = 0.7790572732640 + 1.00273781191135448 * (jd - 2451545.0);
  return 2 * Math.PI * (f - Math.floor(f));
}
// unit vector to the Sun in ECI (low-precision almanac, ~0.01 deg)
function sunDir(jd) {
  const n = jd - 2451545.0, d = Math.PI / 180;
  const L = 280.460 + 0.9856474 * n, g = (357.528 + 0.9856003 * n) * d;
  const lam = (L + 1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * d, eps = (23.439 - 4e-7 * n) * d;
  return [Math.cos(lam), Math.cos(eps) * Math.sin(lam), Math.sin(eps) * Math.sin(lam)];
}
// Earth-fixed position, geodetic latitude / longitude (deg) and height above the ellipsoid (m)
function geodetic(K, s, theta) {
  const c = Math.cos(theta), sn = Math.sin(theta);
  const xe = s[0] * c + s[1] * sn, ye = -s[0] * sn + s[1] * c, ze = s[2];
  const r = Math.hypot(xe, ye, ze), latc = Math.asin(ze / r), sl = Math.sin(latc);
  return {xe, ye, ze, lon: Math.atan2(ye, xe) * 180 / Math.PI,
          lat: Math.atan(Math.tan(latc) / (1 - K.flat) ** 2) * 180 / Math.PI,
          alt: r - K.re * (1 - K.flat * sl * sl)};
}
// height above the ellipsoid, m (axisymmetric: no Earth rotation needed)
function hEll(K, s) { const r = Math.hypot(s[0], s[1], s[2]), sl = s[2] / r; return r - K.re * (1 - K.flat * sl * sl); }
// impulsive burn of dv m/s along the velocity (negative = retrograde)
function burn(s, dv) { const v = Math.hypot(s[3], s[4], s[5]), f = 1 + dv / v; return [s[0], s[1], s[2], s[3] * f, s[4] * f, s[5] * f, ...s.slice(6)]; }
// a burn of ideal dv vector dvv (m/s): instantaneous without an engine; with eng = {F, ve} and a
// mass state, the engine fires along dvv for the time the rocket equation needs (steps <= 0.25 s)
function applyBurn(K, s, dvv, eng) {
  const dv = Math.hypot(...dvv);
  if (!eng || s.length < 7 || dv < 1e-9) return {s: addV(s, dvv), dt: 0, mp: 0};
  const dir = dvv.map(x => x / dv), mp = s[6] * (1 - Math.exp(-dv / eng.ve)), dt = mp / (eng.F / eng.ve);
  const KB = {...K, thr: {F: eng.F, ve: eng.ve, dir}}, n = Math.max(1, Math.ceil(dt / 0.25));
  for (let i = 0; i < n; i++) s = rk4(KB, s, dt / n);
  return {s, dt, mp, dir};
}
// lowest height along the trajectory from s over tmax s: {t, s, h}; RK4 steps of h0, then a
// golden-section search over the two steps around the coarse minimum
function lowPoint(K, s, tmax, h0) {
  let t = 0, prev = s, best = {t: 0, sa: s, h: hEll(K, s)};
  while (t < tmax) { prev = s; s = rk4(K, s, h0); t += h0;
    const h = hEll(K, s); if (h < best.h) best = {t, sa: prev, h}; }
  const ta = Math.max(best.t - h0, 0), sa = best.sa;     // state at ta
  const at = x => propagate(K, sa, x, h0), g = (Math.sqrt(5) - 1) / 2;
  let a = 0, b = best.t > 0 ? 2 * h0 : h0, c = b - g * (b - a), d = a + g * (b - a);
  let fc = hEll(K, at(c)), fd = hEll(K, at(d));
  for (let k = 0; k < 50; k++) {
    if (fc < fd) { b = d; d = c; fd = fc; c = b - g * (b - a); fc = hEll(K, at(c)); }
    else { a = c; c = d; fc = fd; d = a + g * (b - a); fd = hEll(K, at(d)); }
  }
  const x = (a + b) / 2, sx = at(x);
  return {t: ta + x, s: sx, h: hEll(K, sx)};
}
// state with the velocity turned horizontal at circular speed, and the dv that takes
function circularize(K, s) {
  const r = Math.hypot(s[0], s[1], s[2]), u = [s[0] / r, s[1] / r, s[2] / r];
  const vr = s[3] * u[0] + s[4] * u[1] + s[5] * u[2];
  const h = [s[3] - vr * u[0], s[4] - vr * u[1], s[5] - vr * u[2]], hn = Math.hypot(...h), vc = Math.sqrt(K.mu / r);
  const v = h.map(x => x / hn * vc);
  return {s: [s[0], s[1], s[2], ...v, ...s.slice(6)], dv: Math.hypot(v[0] - s[3], v[1] - s[4], v[2] - s[5]),
          dvv: [v[0] - s[3], v[1] - s[4], v[2] - s[5]]};
}
// two-burn descent from state s to a low point at height target (m): the retrograde dv1 is found
// by bisection so the J2 trajectory just reaches the target; dv2 circularizes there. With an
// engine (eng) burn 1 takes time, and t (from ignition) includes it
function descentPlan(K, s, target, h0, eng) {
  const P = elements(K, s).period, vn = Math.hypot(s[3], s[4], s[5]), back = [-s[3] / vn, -s[4] / vn, -s[5] / vn];
  const low = dv => { const b = applyBurn(K, s, back.map(x => x * dv), eng), p = lowPoint(K, b.s, 0.75 * P, h0);
    p.t += b.dt; p.b = b; return p; };
  if (lowPoint(K, s, 0.75 * P, h0).h <= target) return null;
  let lo = 0, hi = 1000;
  for (let k = 0; k < 50; k++) { const m = (lo + hi) / 2; if (low(m).h > target) lo = m; else hi = m; }
  const dv1 = (lo + hi) / 2, p = low(dv1), c = circularize(K, p.s);
  const out = {dv1, dv2: c.dv, dv: dv1 + c.dv, t: p.t, h: p.h, dur1: p.b.dt, mp1: p.b.mp};
  if (eng && s.length > 6) { const m1 = p.s[6]; out.mp2 = m1 * (1 - Math.exp(-c.dv / eng.ve)); out.dur2 = out.mp2 / (eng.F / eng.ve); }
  return out;
}
// ---------- direct descent: one burn to a point at the target height, then reentry ----------
// RK4 step for a vehicle with drag: shorter as the air thickens
function hstep(K, s) { if (K.thr) return 0.25; const h = hEll(K, s); return h > 300e3 ? 10 : h > 130e3 ? 4 : h > 20e3 ? 0.5 : 1; }
// fly dt seconds (adaptive steps); stops on the ground (impact time found by bisection)
function fly(K, s, dt) {
  let t = 0;
  while (t < dt - 1e-9) {
    const h = Math.min(hstep(K, s), dt - t), n = rk4(K, s, h);
    if (hEll(K, n) <= 0) {
      let a = 0, b = h;
      for (let k = 0; k < 40; k++) { const m = (a + b) / 2; if (hEll(K, rk4(K, s, m)) > 0) a = m; else b = m; }
      return {s: rk4(K, s, b), t: t + b, landed: true};
    }
    s = n; t += h;
  }
  return {s, t, landed: false};
}
const addV = (s, dv) => [s[0], s[1], s[2], s[3] + dv[0], s[4] + dv[1], s[5] + dv[2], ...s.slice(6)];
// the point at height hT (above the ellipsoid) an angle ang (rad) ahead of s in its orbit plane
function aheadPoint(K, s, ang, hT) {
  const r = Math.hypot(s[0], s[1], s[2]), u = [s[0] / r, s[1] / r, s[2] / r];
  const hx = s[1] * s[5] - s[2] * s[4], hy = s[2] * s[3] - s[0] * s[5], hz = s[0] * s[4] - s[1] * s[3];
  const hn = Math.hypot(hx, hy, hz), w = [(hy * u[2] - hz * u[1]) / hn, (hz * u[0] - hx * u[2]) / hn, (hx * u[1] - hy * u[0]) / hn];
  const d = [0, 1, 2].map(k => u[k] * Math.cos(ang) + w[k] * Math.sin(ang)), rt = hT + K.re * (1 - K.flat * d[2] * d[2]);
  return d.map(x => x * rt);
}
// the burn (inertial dv vector, m/s) that puts the vehicle at point rT after T s: Newton on the
// miss distance with a finite-difference Jacobian, flown with J2 and drag; dv0 = first guess
function shootDirect(K, s, rT, T, dv0, eng) {
  let dv = dv0 ? dv0.slice() : [0, 0, 0], miss = Infinity;
  const F = d => { const b = applyBurn(K, s, d, eng); if (b.dt >= T) return [1e9, 1e9, 1e9];
    const e = fly(K, b.s, T - b.dt).s; return [e[0] - rT[0], e[1] - rT[1], e[2] - rT[2]]; };
  for (let it = 0; it < 30; it++) {
    const f0 = F(dv); miss = Math.hypot(...f0);
    if (miss < 1) break;
    const J = [0, 1, 2].map(k => { const d = dv.slice(); d[k] += 1; const f = F(d); return [f[0] - f0[0], f[1] - f0[1], f[2] - f0[2]]; });
    // solve J^T-columns system: sum_k J[k] * x_k = -f0 (Cramer's rule)
    const det = (a, b, c) => a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0]);
    const D = det(J[0], J[1], J[2]), m = f0.map(x => -x);
    let st = [det(m, J[1], J[2]) / D, det(J[0], m, J[2]) / D, det(J[0], J[1], m) / D];
    const n = Math.hypot(...st); if (!(n < 1e9)) return null;
    if (n > 800) st = st.map(x => x * 800 / n);
    dv = dv.map((x, k) => x + st[k]);
  }
  return miss < 1 ? dv : null;
}
// fastest-first family of direct descents: for each time of flight T to the target height, the
// target angle that needs the least dv (golden-section search; Newton warm-started along the way)
function directPlan(K, s, hT, T, guess, eng) {
  const P = elements(K, s).period, n = 2 * Math.PI / P;
  let cache = guess ? guess.dvv : null;
  const cost = ang => { const dv = shootDirect(K, s, aheadPoint(K, s, ang, hT), T, cache, eng);
    if (!dv) return {dv: Infinity}; cache = dv; return {dv: Math.hypot(...dv), dvv: dv, ang}; };
  const g = (Math.sqrt(5) - 1) / 2;
  let a = Math.max(0.15 * n * T, 0.02), b = Math.min(1.05 * n * T, Math.PI * 0.98);
  if (guess) { a = Math.max(guess.ang - 0.25, 0.01); b = Math.min(guess.ang + 0.25, Math.PI * 0.98); }
  let c = b - g * (b - a), d = a + g * (b - a), fc = cost(c), fd = cost(d);
  for (let k = 0; k < 28; k++) {
    if (fc.dv < fd.dv) { b = d; d = c; fd = fc; c = b - g * (b - a); fc = cost(c); }
    else { a = c; c = d; fc = fd; d = a + g * (b - a); fd = cost(d); }
  }
  return fc.dv < fd.dv ? fc : fd;
}
// one direct path, flown to the ground: burn split, 150 km crossing, reentry peaks, impact
function directReport(K, s, p, hT, T, theta0, tRel, eng) {
  const r = Math.hypot(s[0], s[1], s[2]), u = [s[0] / r, s[1] / r, s[2] / r], vn = Math.hypot(s[3], s[4], s[5]);
  const along = (p.dvv[0] * s[3] + p.dvv[1] * s[4] + p.dvv[2] * s[5]) / vn;
  const radial = p.dvv[0] * u[0] + p.dvv[1] * u[1] + p.dvv[2] * u[2];
  const path = [[0, s]], b = applyBurn(K, s, p.dvv, eng);
  let q = b.s, t = b.dt, cross = null, gMax = 0, qMax = 0, heatMax = 0, tPeakG = 0;
  path.push([t, q]);
  while (t < 6 * 3600) {
    const st = fly(K, q, Math.min(t < T ? T - t : 2, t < T ? 20 : 2));
    t += st.t; const prev = q; q = st.s;
    if (!cross && t >= T - 1e-6) { const w = vAir(K, q), wr = (w[0] * q[0] + w[1] * q[1] + w[2] * q[2]) / Math.hypot(q[0], q[1], q[2]);
      cross = {t, v: Math.hypot(...w), gamma: Math.asin(wr / Math.hypot(...w))}; }
    const h = hEll(K, q), A = atmo(K, h), w = vAir(K, q), V = Math.hypot(...w);
    const dyn = 0.5 * A.rho * V * V, g = dyn / (q.length > 6 ? q[6] / K.cda : K.beta) / 9.80665;
    if (g > gMax) { gMax = g; tPeakG = t; }
    qMax = Math.max(qMax, dyn); heatMax = Math.max(heatMax, 1.7415e-4 * Math.sqrt(A.rho / K.rn) * V ** 3);
    path.push([t, q]);
    if (st.landed) break;
  }
  const th = theta0 + K.omega * (tRel + t), c = Math.cos(th), sn = Math.sin(th);
  const xe = q[0] * c + q[1] * sn, ye = -q[0] * sn + q[1] * c, rr = Math.hypot(q[0], q[1], q[2]);
  return {dv: p.dv, dvv: p.dvv, ang: p.ang, along, radial, T, cross, gMax, tPeakG, qMax, heatMax, tImpact: t,
          dur: b.dt, mp: b.mp, dir: b.dir,
          impact: {lat: Math.atan(Math.tan(Math.asin(q[2] / rr)) / (1 - K.flat) ** 2) * 180 / Math.PI,
                   lon: Math.atan2(ye, xe) * 180 / Math.PI}, path};
}
"""


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>__CSS__
html,body{height:100%}body{display:flex;flex-direction:column}
#app{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) 400px;
grid-template-rows:minmax(0,1fr) auto}
#globe{position:relative;min-height:0;background:var(--page)}#globe canvas{display:block}
#hud{position:absolute;left:20px;top:16px;pointer-events:none;max-width:70%}
#hud h1{margin:0;font-size:20px;font-weight:600;letter-spacing:.2px}
#hud p{margin:2px 0 0;color:var(--ink2);font-size:13px}
#clock{position:absolute;left:20px;bottom:14px;font:600 26px/1 var(--mono);pointer-events:none;
font-variant-numeric:tabular-nums}
#clock small{display:block;font:500 12px/1.6 var(--font);color:var(--ink2)}
#side{grid-row:1/3;grid-column:2;overflow-y:auto;background:var(--surface);
border-left:1px solid var(--grid);padding:16px 18px 20px}
#side .card{background:var(--page)}
.tm{display:grid;grid-template-columns:repeat(3,1fr);gap:6px 10px}
.tm div{font-variant-numeric:tabular-nums;font-size:15px;font-weight:600;white-space:nowrap}
.tm span{display:block;font-size:11px;font-weight:400;color:var(--ink2);white-space:normal}
canvas.chart{height:150px}
#bar{grid-column:1;display:flex;align-items:center;gap:10px 14px;padding:10px 20px;
background:var(--surface);border-top:1px solid var(--grid);flex-wrap:wrap}
#play{min-width:76px;font-weight:600}
#bar input[type=number]{width:72px;font:inherit;color:var(--ink);background:var(--page);
border:1px solid var(--axis);border-radius:6px;padding:4px 6px}
button.replay{font-weight:600;border-color:var(--s2)}#replay2{width:100%;margin-top:8px}
#events{list-style:none;margin:8px 0 0;padding:0;font-size:12.5px}
#events li{display:flex;gap:8px;padding:3px 0;color:var(--muted);border-bottom:1px solid var(--grid)}
#events li.done{color:var(--ink)}#events li b{font-weight:500;margin-left:auto;
font-variant-numeric:tabular-nums;color:var(--ink2)}
.note{font-size:12px;color:var(--ink2);margin:14px 0 0;line-height:1.5}
.pathsel{width:100%;margin:2px 0 10px;font-weight:600}
#paths{margin-bottom:6px}#paths tbody tr{cursor:pointer}#paths tbody tr:hover td{background:var(--grid)}
#paths tr.sel td{color:var(--ink);font-weight:600}#paths tr.nogo td{color:var(--muted);cursor:not-allowed}#paths tr.sel td:first-child{box-shadow:inset 3px 0 var(--s2)}
@media (max-width:900px){#app{grid-template-columns:1fr;grid-template-rows:60vh auto auto}
#side{grid-row:3;grid-column:1;border-left:0;border-top:1px solid var(--grid)}#bar{grid-row:2}
#clock{font-size:19px}}
</style></head><body>
__NAV__<div id="app">
 <div id="globe"><div id="hud"><h1>__HEAD__</h1><p id="sub"></p></div>
  <div id="clock">&nbsp;<small>&nbsp;</small></div></div>
 <div id="side">
  <div class="card"><h2><span class="sw" style="background:var(--accent)"></span>Satellite
   <span class="ph" id="light"></span></h2>
   <div class="tm"><div id="v-alt"></div><div id="v-spd"></div><div id="v-orb"></div>
    <div id="v-lat"></div><div id="v-lon"></div><div id="v-gs"></div></div></div>
  <div class="card"><h2><span class="sw" style="background:var(--s2)"></span>Rocket to
   __TARGET__ km<span class="ph" id="r-ph"></span></h2>
   <select id="path" aria-label="Rocket path" class="pathsel"></select>
   <div class="tm" id="r-cells"></div>
   <ul id="events"></ul>
   <button id="replay2" class="replay">Replay launch</button></div>
  <h3>Paths to __TARGET__ km</h3>
  <table id="paths"><thead><tr><th>Path</th><th>to __TARGET__ km</th><th>Δv, m/s</th><th>prop., kg</th><th>peak g</th>
   <th>impact</th></tr></thead><tbody></tbody></table>
  <h3>Reentry: height against Earth-relative speed</h3><div class="legend" id="lg-re"></div>
  <div class="cw"><canvas class="chart" id="c-re"></canvas></div>
  <div class="card"><h2>Osculating elements</h2>
   <div class="tm"><div id="e-a"></div><div id="e-e"></div><div id="e-p"></div>
    <div id="e-i"></div><div id="e-raan"></div><div id="e-u"></div></div></div>
  <div class="card"><h2>J2 check</h2>
   <div class="tm"><div id="j-meas"></div><div id="j-th"></div><div id="j-en"></div></div></div>
  <h3>Height above the ellipsoid (km)</h3><div class="legend" id="lg-alt"></div><div class="cw"><canvas class="chart" id="c-alt"></canvas></div>
  <h3>Node drift (deg)</h3><div class="legend" id="lg-raan"></div>
  <div class="cw"><canvas class="chart" id="c-raan"></canvas></div>
  <p class="note">Point mass + J2 gravity (WGS-84), RK4 in an inertial frame with steps of at most
   10 s, run live in the browser. The Earth turns at the real Earth rotation angle from the moment
   the page opened, and the Sun is placed by the almanac. The satellite flies without drag; no
   third bodies or radiation pressure for either vehicle.</p>
  <p class="note">The rocket separates __TREL__ s after the start and feels drag from AeroSim's
   standard atmosphere (US76 to 86 km, Vallado's exponential model above), turning with the Earth.
   It is __MASS__ kg at separation (__DRY__ kg dry), with a __THRUST__ N engine at I<sub>sp</sub>
   __ISP__ s that fires along a fixed direction, its burn time set by the rocket equation. A
   __SEPV__ m/s spring pushes it down from __SEPO__ m below the satellite; it ignites __COAST__ s
   later. In the air it tumbles: __DIAM__ m across, C<sub>D</sub> __CD__ (ballistic coefficient
   __BETA__ kg/m² full, less as propellant burns); heating is Sutton-Graves at a __RN__ m nose
   radius. Paths that need more propellant than the tank holds are greyed out. Pick a close-up
   camera and Replay to watch the separation and the burn in real time; scroll to zoom from metres
   out to the whole globe.
   <b>Hohmann:</b> a retrograde burn, found by bisection, lowers the far side of the orbit to
   __TARGET__ km and a second burn there circularizes; drag then brings it down slowly.
   <b>Direct:</b> one burn, solved by Newton iteration on the miss distance, puts the rocket on a
   point at __TARGET__ km after the chosen time; for each time, a golden-section search picks the
   point (angle ahead) that needs the least Δv. Shorter times cost more Δv and enter steeper, so
   deceleration and heating climb. Breakup and ablation are not modelled.</p>
  <p class="note">The satellite's height swings by tens of km each orbit because the Earth is
   oblate and J2 makes the orbit slightly eccentric. The node drift measured from one equator
   crossing to the next should match the J2 theory.</p>
 </div>
 <div id="bar">
  <button id="play" aria-label="Play or pause">Pause</button>
  <select id="rate" aria-label="Time scale">
   <option value="1">×1</option><option value="5">×5</option><option value="10">×10</option>
   <option value="30">×30</option><option value="60" selected>×60</option>
   <option value="300">×300</option><option value="1000">×1000</option><option value="3000">×3000</option>
  </select>
  <label>Altitude <input type="number" id="alt" min="160" max="5000" step="10" value="__ALT__"> km</label>
  <label>Inclination <input type="number" id="inc" min="0" max="180" step="0.1" value="__INC__">°</label>
  <select id="preset" aria-label="Orbit preset">
   <option value="53">Starlink shell, 53°</option><option value="51.64">ISS, 51.6°</option>
   <option value="sso">Sun-synchronous</option><option value="90">Polar, 90°</option>
   <option value="0">Equatorial, 0°</option><option value="custom">Custom</option>
  </select>
  <select id="view" aria-label="Camera">
   <option value="inertial">Inertial camera</option><option value="fixed">Earth-fixed camera</option>
   <option value="follow">Follow satellite</option><option value="rocket">Follow rocket</option>
   <option value="close-r">Close-up: rocket</option><option value="close-s">Close-up: satellite</option>
  </select>
  <button id="replay" class="replay">Replay launch</button>
  <button id="reset">Restart</button>
 </div>
</div>
__THEME__
__DATA__
<script type="importmap">__IMPORTMAP__</script>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
__CHART__
__PHYSICS__
const D = JSON.parse(document.getElementById("data").textContent), K = D.K;
const DARK = !!TKC.dark, rad = Math.PI / 180, SC = 1e-6, R = K.re * SC;   // scene unit: 1000 km
const HMAX = 10, LON0 = 10;                       // max RK4 step (s); start over 10° E
const TREL = D.trel, TARGET = D.target * 1e3;     // rocket release time (s), descent target (m)
const KR = {...K, atm: D.atm, ...D.rocket};     // the rocket: drag, engine, masses
const TOFS = D.tofs;                              // direct paths: times to the target height (s)
const JD0 = Date.now() / 86400000 + 2440587.5, T0 = Date.now();
const theta = t => gmst(JD0 + t / 86400);
// ECI / ECEF (z north) -> scene (y up)
const e2t = (x, y, z, k = SC) => new THREE.Vector3(x * k, z * k, -y * k);
const $ = id => document.getElementById(id);

// ---------- scene ----------
// Positions near the vehicles are kept exact for close-ups: the vehicles are placed by their
// object position (float64 on the CPU), and every line is drawn relative to ANCH, the vehicle in
// focus, so its float32 vertices stay small. Log depth lets the camera sit metres from a model.
const host = $("globe");
const renderer = new THREE.WebGLRenderer({antialias: true, logarithmicDepthBuffer: true});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
host.prepend(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(TKC.page);
const camera = new THREE.PerspectiveCamera(40, 1, 1e-7, 400);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true; controls.minDistance = R * 1.05; controls.maxDistance = 150;
scene.add(new THREE.AmbientLight(0xffffff, DARK ? 0.3 : 0.6));
const sun = new THREE.DirectionalLight(0xffffff, DARK ? 1.6 : 1.0); scene.add(sun);
const earth = new THREE.Group(); scene.add(earth);
earth.add(new THREE.Mesh(new THREE.SphereGeometry(R, 128, 96),
  new THREE.MeshPhongMaterial({color: DARK ? 0x1f4468 : 0xcfe0ee, shininess: 8, specular: 0x223344})));
scene.add(new THREE.Mesh(new THREE.SphereGeometry(R * 1.018, 96, 64),
  new THREE.MeshBasicMaterial({color: DARK ? 0x3d7fd6 : 0x7fb0e8, transparent: true,
    opacity: DARK ? 0.10 : 0.12, side: THREE.BackSide})));
const ll = (lat, lon, r) => new THREE.Vector3(r * Math.cos(lat * rad) * Math.cos(lon * rad),
  r * Math.sin(lat * rad), -r * Math.cos(lat * rad) * Math.sin(lon * rad));
function lineSegs(paths, r, color, opacity) {
  const p = [];
  for (const path of paths) for (let i = 1; i < path.length; i++) {
    const a = ll(path[i - 1][1], path[i - 1][0], r), b = ll(path[i][1], path[i][0], r);
    p.push(a.x, a.y, a.z, b.x, b.y, b.z);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({color, transparent: true, opacity}));
}
earth.add(lineSegs(D.coast, R * 1.0015, DARK ? 0x8fb3d6 : 0x52514e, DARK ? 0.75 : 0.7));
const grat = [];
for (let la = -60; la <= 60; la += 30) { const l = []; for (let lo = -180; lo <= 180; lo += 3) l.push([lo, la]); grat.push(l); }
for (let lo = -180; lo < 180; lo += 30) { const l = []; for (let la = -90; la <= 90; la += 3) l.push([lo, la]); grat.push(l); }
earth.add(lineSegs(grat, R * 1.001, DARK ? 0x9fb4c8 : 0x52514e, 0.12));
const disc = (() => { const c = document.createElement("canvas"); c.width = c.height = 64;
  const x = c.getContext("2d"); x.fillStyle = "#fff"; x.beginPath(); x.arc(32, 32, 30, 0, 7); x.fill();
  return new THREE.CanvasTexture(c); })();
function dot(color, size, n = 1) {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(3 * n), 3));
  const o = new THREE.Points(g, new THREE.PointsMaterial({color, size, sizeAttenuation: false, map: disc,
    transparent: true, alphaTest: 0.5}));
  o.frustumCulled = false; return o;
}
function line(n, color, opacity) {
  const g = new THREE.BufferGeometry(), a = new THREE.BufferAttribute(new Float32Array(n * 3), 3);
  a.setUsage(THREE.DynamicDrawUsage); g.setAttribute("position", a); g.setDrawRange(0, 0);
  const o = new THREE.Line(g, new THREE.LineBasicMaterial({color, transparent: opacity < 1, opacity}));
  o.frustumCulled = false; return o;
}
const ANCH = new THREE.Vector3(), ZERO = new THREE.Vector3();
function fill(o, pts, anc = ANCH) {
  const a = o.geometry.attributes.position, n = Math.min(pts.length, a.count);
  o.position.copy(anc);
  for (let i = 0; i < n; i++) a.setXYZ(i, pts[i].x - anc.x, pts[i].y - anc.y, pts[i].z - anc.z);
  a.needsUpdate = true; o.geometry.setDrawRange(0, n);
}
const C0 = TKC.series[0], C1 = TKC.series[1] || TKC.ink2;
const past = line(2400, C0, 1), ahead = line(400, C0, 0.35), ground = line(2400, C1, 0.9);
const nadir = line(2, TKC.ink2, 0.5);
const halo = dot(TKC.surface, 18), sat = dot(C0, 12), sub = dot(C1, 7);
scene.add(past, ahead, nadir, sub, halo, sat); earth.add(ground);
// rocket: planned path (before separation), flown path, burn points, the vehicle itself
const C2 = TKC.series[2] || TKC.ink;
const plan3 = line(1600, C2, 0.5), rpath = line(4000, C2, 1);
const rhalo = dot(TKC.surface, 16), rock = dot(C2, 10), burns = dot(TKC.ink, 8, 4);
scene.add(plan3, rpath, burns, rhalo, rock);
// impact point, fixed to the turning Earth: faint where the plan puts it, solid once it lands
const impact = dot(C2, 11); earth.add(impact);

// ---------- models (built in metres, scaled to the scene) ----------
const MSC = 1e-6;
const mat = (color, o = {}) => new THREE.MeshPhongMaterial({color, shininess: 40, ...o});
function satModel() {           // a generic small satellite: x panels along the orbit normal, y up, z ahead
  const g = new THREE.Group();
  g.add(new THREE.Mesh(new THREE.BoxGeometry(1.2, 1.5, 1.4), mat(0xc8a24a, {shininess: 90, specular: 0x887744})));
  const pm = mat(0x1d3b78, {shininess: 90, specular: 0x6688cc, side: THREE.DoubleSide});
  for (const sg of [-1, 1]) {
    const p = new THREE.Mesh(new THREE.BoxGeometry(4.2, 0.05, 1.3), pm); p.position.set(sg * 3.0, 0.2, 0); g.add(p);
    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.9, 8), mat(0x999999));
    arm.rotation.z = Math.PI / 2; arm.position.set(sg * 1.05, 0.2, 0); g.add(arm);
  }
  const dish = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.15, 0.2, 20), mat(0xdddddd));
  dish.position.set(0, -0.85, 0.3); g.add(dish);
  g.scale.setScalar(MSC); return g;
}
function rocketModel() {        // nose along +y; the plume streams out of the nozzle along -y
  const g = new THREE.Group(), L = D.rocket.length, r = D.rocket.diameter / 2;
  g.add(new THREE.Mesh(new THREE.CylinderGeometry(r, r, L * 0.7, 20), mat(0xeeeeee)));
  const nose = new THREE.Mesh(new THREE.ConeGeometry(r, L * 0.22, 20), mat(0xd04030));
  nose.position.y = L * 0.35 + L * 0.11; g.add(nose);
  const noz = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.35, r * 0.75, L * 0.15, 16, 1, true),
    mat(0x333333, {side: THREE.DoubleSide}));
  noz.position.y = -L * 0.35 - L * 0.075; g.add(noz);
  const plume = new THREE.Group(); plume.position.y = -L * 0.35 - L * 0.15;
  const pmat = (c, o) => new THREE.MeshBasicMaterial({color: c, transparent: true, opacity: o,
    blending: THREE.AdditiveBlending, depthWrite: false});
  const outer = new THREE.Mesh(new THREE.ConeGeometry(r * 1.1, 6, 20, 1, true), pmat(0xff8a2a, 0.55));
  const inner = new THREE.Mesh(new THREE.ConeGeometry(r * 0.5, 2.5, 16, 1, true), pmat(0xfff2c0, 0.9));
  outer.rotation.x = inner.rotation.x = Math.PI; outer.position.y = -3; inner.position.y = -1.25;
  plume.add(outer, inner); g.add(plume);
  g.scale.setScalar(MSC); return {g, plume};
}
const satM = satModel(), rkM = rocketModel();
scene.add(satM, rkM.g);
const YV = new THREE.Vector3(0, 1, 0);
const dirT = d => e2t(d[0], d[1], d[2], 1).normalize();
function orientSat(st) {
  const ey = e2t(st[0], st[1], st[2], 1).normalize();
  const ex = e2t(st[1] * st[5] - st[2] * st[4], st[2] * st[3] - st[0] * st[5], st[0] * st[4] - st[1] * st[3], 1).normalize();
  const ez = ex.clone().cross(ey);
  satM.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(ex, ey, ez));
}

// ---------- state ----------
let s, t, alt, inc, a0, P0, E0, dEmax, angle, orbitN, nodeAcc, nodeLast, nodeN, tNode, raanPrev, raanAcc;
let itr, ifine, gtr, hist, lastSample, lastHist, lastFine, thTheory, warp = 60, playing = true, view = "inertial";
// rocket: phase 0 attached under the satellite, 1 free; rk.q: pending events (separation, ignition,
// cutoff, burn 2 / target pass); rk.thr: the engine while it fires; rk.crossed, rk.landed
let paths = [], pi = 0, plan = null, rk = {}, rtr = [], burnPts = [], flash = -1e9;
const pathCache = {}, ENG = {F: D.rocket.F, ve: D.rocket.ve}, TIGN = TREL + D.rocket.coast;
const thin = (a, n) => a.length <= n ? a : a.filter((_, i) => i % Math.ceil(a.length / n) === 0 || i === a.length - 1);
const PROP = D.rocket.m0 - D.rocket.mdry;
// the rocket at separation: 2 m below the satellite, pushed down at the spring speed
function separate(st) {
  const r = Math.hypot(st[0], st[1], st[2]), u = [st[0] / r, st[1] / r, st[2] / r], o = D.rocket.sep_offset, w = D.rocket.sep_dv;
  return [st[0] - o * u[0], st[1] - o * u[1], st[2] - o * u[2], st[3] - w * u[0], st[4] - w * u[1], st[5] - w * u[2], D.rocket.m0];
}
// every path for this orbit, from the rocket's state at ignition: Hohmann, then the direct family
// (fastest last), each with its finite burn(s). Positions in the scene frame for the planned line;
// (speed, height) pairs for the reentry chart. Paths that need more propellant than the tank
// holds stay in the list, marked
function makePaths(s0) {
  const key = alt + "/" + inc;
  if (key in pathCache) return pathCache[key];
  const sr = propagate(K, s0, TREL, HMAX), sI = fly(KR, separate(sr), D.rocket.coast).s, out = [];
  const ho = descentPlan(KR, sI, TARGET, HMAX, ENG);
  if (ho) {
    ho.kind = "hohmann"; ho.T = ho.t; ho.mp = ho.mp1 + ho.mp2; ho.nogo = ho.mp > PROP; ho.path = [e2t(sI[0], sI[1], sI[2])];
    const vn = Math.hypot(sI[3], sI[4], sI[5]);
    let q = applyBurn(KR, sI, [-sI[3] / vn * ho.dv1, -sI[4] / vn * ho.dv1, -sI[5] / vn * ho.dv1], ENG).s; const n = 300;
    for (let k = 0; k <= n; k++) { ho.path.push(e2t(q[0], q[1], q[2])); q = fly(KR, q, (ho.t - ho.dur1) / n).s; }
    ho.label = `Hohmann, 2 burns  ·  ${(ho.t / 60).toFixed(1)} min  ·  ${ho.dv.toFixed(0)} m/s  ·  ${ho.mp.toFixed(1)} kg`;
    out.push(ho);
  }
  for (const T of TOFS) {
    if (lowPoint(K, sr, T, HMAX).h <= TARGET) continue;
    const p = directPlan(KR, sI, TARGET, T, null, ENG);
    if (!Number.isFinite(p.dv)) continue;
    const r = directReport(KR, sI, p, TARGET, T, theta(0), TIGN, ENG);
    r.kind = "direct"; r.nogo = r.mp > PROP; r.path3 = thin(r.path, 1500).map(([, q]) => e2t(q[0], q[1], q[2]));
    r.hv = r.path.map(([, q]) => [Math.hypot(...vAir(KR, q)) / 1e3, hEll(KR, q) / 1e3]).filter(x => x[1] <= 200);
    delete r.path;
    const m = T / 60;
    r.label = `Direct, 1 burn  ·  ${m % 1 ? m.toFixed(1) : m} min  ·  ${r.dv.toFixed(0)} m/s  ·  ${r.mp.toFixed(1)} kg` +
      (r.nogo ? "  ·  over the tank" : "");
    out.push(r);
  }
  return pathCache[key] = out;
}
function choosePath(k) {
  pi = Math.min(Math.max(k, 0), paths.length - 1); plan = paths[pi] || null; $("path").value = pi;
  for (const [i, tr] of [...$("paths").tBodies[0].rows].entries()) tr.classList.toggle("sel", i === pi);
}
function ssoInc(altKm) {
  const a = K.re + altKm * 1e3, n = Math.sqrt(K.mu / a ** 3);
  const c = -(2 * Math.PI / (365.2421897 * 86400)) / (1.5 * n * K.j2 * (K.re / a) ** 2);
  return Math.abs(c) <= 1 ? Math.acos(c) / rad : null;
}
const wrap = x => x - 2 * Math.PI * Math.round(x / (2 * Math.PI));
// two-body Hohmann between circular orbits at RE + h1 and RE + h2 (spherical Earth), for comparison
function hohmannJS(h1, h2) {
  const r1 = K.re + h1, r2 = K.re + h2, at = (r1 + r2) / 2;
  const dv1 = Math.sqrt(K.mu / r1) * (Math.sqrt(r2 / at) - 1), dv2 = Math.sqrt(K.mu / r2) * (1 - Math.sqrt(r1 / at));
  return {dv: Math.abs(dv1) + Math.abs(dv2), t: Math.PI * Math.sqrt(at ** 3 / K.mu)};
}
const closeView = () => view === "close-r" || view === "close-s";
// the whole-globe camera: nearly face-on to the orbit plane, tipped toward the middle of the
// descent arc, so the rocket's path pulls in from the satellite's ring around the globe
function overview() {
  const p = e2t(s[0], s[1], s[2]).normalize();
  const nrm = e2t(s[1] * s[5] - s[2] * s[4], s[2] * s[3] - s[0] * s[5], s[0] * s[4] - s[1] * s[3]).normalize();
  const al = 2 * Math.PI * Math.max(TREL - t, 0) / P0 + Math.PI / 2;
  const mid = nrm.clone().cross(p).normalize().multiplyScalar(Math.sin(al)).add(p.clone().multiplyScalar(Math.cos(al)));
  camera.position.copy(mid.multiplyScalar(0.42).add(nrm.multiplyScalar(0.91)).setLength(R * 3.6));
  controls.target.set(0, 0, 0); controls.minDistance = R * 1.05; ANCH.set(0, 0, 0);
}
let prevFocus = null;
function reset() {
  alt = Math.min(Math.max(+$("alt").value || 550, 160), 5000); $("alt").value = alt;
  inc = Math.min(Math.max(+$("inc").value || 0, 0), 180); $("inc").value = inc;
  const Om = theta(0) + LON0 * rad, r0 = K.re + alt * 1e3, v0 = Math.sqrt(K.mu / r0);
  const ci = Math.cos(inc * rad), si = Math.sin(inc * rad);
  s = [r0 * Math.cos(Om), r0 * Math.sin(Om), 0, -v0 * Math.sin(Om) * ci, v0 * Math.cos(Om) * ci, v0 * si];
  t = 0; a0 = r0; P0 = 2 * Math.PI * Math.sqrt(r0 ** 3 / K.mu); E0 = energy(K, s); dEmax = 0;
  angle = 0; orbitN = 1;
  const el = elements(K, s);
  nodeAcc = 0; nodeLast = el.raan; nodeN = 0; tNode = 0; raanPrev = el.raan; raanAcc = 0;
  thTheory = -1.5 * Math.sqrt(K.mu / a0 ** 3) * K.j2 * (K.re / a0) ** 2 * ci;     // rad/s
  itr = []; ifine = []; gtr = []; hist = {t: [], alt: [], altR: [], dra: []}; lastSample = lastHist = lastFine = -1e9;
  const fresh = !pathCache[alt + "/" + inc];
  paths = makePaths(s);
  if (fresh) {                   // new orbit: rebuild the menu and the table
    $("path").innerHTML = paths.map((p, i) => `<option value="${i}"${p.nogo ? " disabled" : ""}>${p.label}</option>`).join("");
    const mmss = x => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, "0")}`;
    $("paths").tBodies[0].innerHTML = paths.map((p, i) => `<tr data-i="${i}"${p.nogo ? ' class="nogo"' : ""}>` +
      `<td>${p.kind === "hohmann" ? "Hohmann" : "Direct"}</td><td>${mmss(p.T)}</td><td>${p.dv.toFixed(0)}</td>` +
      `<td>${p.mp.toFixed(1)}</td><td>${p.nogo ? "—" : p.kind === "direct" ? p.gMax.toFixed(1) : "—"}</td>` +
      `<td>${p.nogo ? "over tank" : p.kind === "direct" ? "T+" + mmss(TIGN + p.tImpact) : "later"}</td></tr>`).join("");
    if (paths[pi] && paths[pi].nogo) pi = 0;
  }
  choosePath(fresh ? Math.min(pi, paths.length - 1) : pi);
  rk = {phase: 0, s: null, thr: null, burnN: 0, crossed: false, landed: false, lastTrail: -1e9,
        q: plan ? [{t: TREL, k: "sep"}, {t: TIGN, k: "ign"}] : []};
  rtr = []; burnPts = [];
  fill(rpath, []); burns.geometry.setDrawRange(0, 0); rkM.plume.visible = false;
  impact.visible = !!plan && plan.kind === "direct"; impact.material.opacity = 0.45;
  if (impact.visible) impact.position.copy(ll(plan.impact.lat, plan.impact.lon, R * 1.004));
  sample();
  const sso = ssoInc(alt);
  $("sub").textContent = `${alt} km circular at ${inc}°  ·  period ${(P0 / 60).toFixed(1)} min  ·  ` +
    `J2 node drift ${(thTheory / rad * 86400).toFixed(2)}°/day` + (sso ? `  ·  sun-synchronous at ${sso.toFixed(2)}°` : "");
  prevFocus = null;
  if (!closeView()) overview();
}
function sample() {
  const g = geodetic(K, s, theta(t));
  itr.push({t, p: e2t(s[0], s[1], s[2])});
  while (itr.length > 2 && t - itr[0].t > P0) itr.shift();
  gtr.push({t, p: e2t(g.xe, g.ye, g.ze, R * 1.003 / Math.hypot(g.xe, g.ye, g.ze))});
  while (gtr.length > 2 && t - gtr[0].t > 3 * P0) gtr.shift();
  lastSample = t;
  if (t - lastHist >= 30) {
    const el = elements(K, s); raanAcc += wrap(el.raan - raanPrev); raanPrev = el.raan;
    hist.t.push(t / 3600); hist.alt.push(g.alt / 1e3); hist.dra.push(raanAcc / rad);
    hist.altR.push(rk.phase > 0 ? Math.max(hEll(K, rk.s), 0) / 1e3 : NaN);
    if (hist.t.length > 6000) for (const k in hist) hist[k] = hist[k].filter((_, i) => i % 2 === 0);
    lastHist = t;
  }
}
// the rocket's events, at the exact times the steps are cut to
const nextEvent = () => rk.q.length ? rk.q[0].t : null;
const queue = e => { rk.q.push(e); rk.q.sort((a, b) => a.t - b.t); };
function ignite(dvv) {          // start a burn of ideal dv vector dvv: fixed direction, rocket-equation time
  const dv = Math.hypot(...dvv), m = rk.s[6], mp = m * (1 - Math.exp(-dv / ENG.ve)), dur = mp / (ENG.F / ENG.ve);
  rk.thr = {F: ENG.F, ve: ENG.ve, dir: dvv.map(x => x / dv)}; rk.burnN++; rk.burnEnd = t + dur;
  queue({t: t + dur, k: "cut"}); flash = performance.now();
  burnPts.push(e2t(rk.s[0], rk.s[1], rk.s[2]));
}
// where the rocket points before its first burn (it turns to its burn attitude while attached)
function plannedDir() {
  if (!plan) return [0, 0, 1];
  if (plan.kind === "direct") return plan.dvv.map(x => x / plan.dv);
  const st = rk.s || s, vn = Math.hypot(st[3], st[4], st[5]); return [-st[3] / vn, -st[4] / vn, -st[5] / vn];
}
function fire() {
  const e = rk.q.shift();
  if (e.k === "sep") { rk.s = separate(s); rk.phase = 1; }
  else if (e.k === "ign") {
    const vn = Math.hypot(rk.s[3], rk.s[4], rk.s[5]);
    ignite(plan.kind === "hohmann" ? [-rk.s[3] / vn * plan.dv1, -rk.s[4] / vn * plan.dv1, -rk.s[5] / vn * plan.dv1] : plan.dvv);
  } else if (e.k === "cut") {
    rk.thr = null; burnPts.push(e2t(rk.s[0], rk.s[1], rk.s[2]));
    if (rk.burnN === 1) queue({t: TIGN + plan.T, k: plan.kind === "hohmann" ? "ign2" : "cross"});
    else rk.circular = true;
  } else if (e.k === "ign2") {    // Hohmann: circularize at the low point
    const c = circularize(KR, rk.s); rk.h2 = hEll(KR, rk.s); ignite(c.dvv); rk.crossed = true;
  } else if (e.k === "cross") {   // direct: through the target height, no burn
    const w = vAir(KR, rk.s), V = Math.hypot(...w);
    rk.crossed = true; rk.h2 = hEll(KR, rk.s);
    rk.gamma = Math.asin((w[0] * rk.s[0] + w[1] * rk.s[1] + w[2] * rk.s[2]) / V / Math.hypot(rk.s[0], rk.s[1], rk.s[2]));
    burnPts.push(e2t(rk.s[0], rk.s[1], rk.s[2]));
  }
  rtr.push(e2t(rk.s[0], rk.s[1], rk.s[2]));
}
function land(tl) {              // impact: freeze the rocket and pin the marker to the ground
  rk.landed = true; rk.tLand = tl; rk.thr = null; rk.q = [];
  const g = geodetic(KR, rk.s, theta(tl)); rk.impact = g;
  impact.position.copy(ll(g.lat, g.lon, R * 1.004)); impact.visible = true; impact.material.opacity = 1; flash = performance.now();
}
// live numbers for a rocket state: air speed, dynamic pressure, drag deceleration, heating
function airData(q) {
  const h = hEll(KR, q), A = atmo(KR, h), w = vAir(KR, q), V = Math.hypot(...w), dyn = 0.5 * A.rho * V * V;
  const beta = q.length > 6 ? q[6] / KR.cda : KR.beta;
  return {h, V, mach: V / A.a, q: dyn, g: dyn / beta / 9.80665, heat: 1.7415e-4 * Math.sqrt(A.rho / KR.rn) * V ** 3};
}
function advance(dt) {
  let left = dt;
  while (left > 1e-9) {
    let h = Math.min(HMAX, left);
    const te = nextEvent();
    if (te != null && te > t && t + h >= te) h = te - t;
    left -= h;
    if (rk.phase > 0 && !rk.landed) {
      const st = fly(rk.thr ? {...KR, thr: rk.thr} : KR, rk.s, h); rk.s = st.s;
      if (st.landed) land(t + st.t);
    }
    const x0 = s[0], y0 = s[1], z0 = s[2];
    s = rk4(K, s, h); t += h;
    if (te != null && Math.abs(t - te) < 1e-6) { t = te; fire(); }
    const cx = y0 * s[2] - z0 * s[1], cy = z0 * s[0] - x0 * s[2], cz = x0 * s[1] - y0 * s[0];
    angle += Math.atan2(Math.hypot(cx, cy, cz), x0 * s[0] + y0 * s[1] + z0 * s[2]);
    orbitN = 1 + Math.floor(angle / (2 * Math.PI));
    if (z0 < 0 && s[2] >= 0 && inc > 1e-3 && inc < 180 - 1e-3) {     // ascending node
      const el = elements(K, s); nodeAcc += wrap(el.raan - nodeLast); nodeLast = el.raan;
      nodeN++; tNode = t;
    }
    if (t - lastSample >= 20) sample();
    // fine trails for close-ups: the satellite's last two minutes, the rocket around its burns
    if (t - lastFine >= 0.5) { ifine.push({t, p: e2t(s[0], s[1], s[2])}); while (ifine.length && t - ifine[0].t > 120) ifine.shift(); lastFine = t; }
    if (rk.phase > 0 && !rk.landed) {
      const fine = rk.thr || t - TREL < 180 || (rk.burnEnd && t - rk.burnEnd < 60);
      if (t - rk.lastTrail >= (fine ? 0.25 : 10)) { rtr.push(e2t(rk.s[0], rk.s[1], rk.s[2])); rk.lastTrail = t;
        if (rtr.length > 3990) rtr.shift(); }
    }
  }
  const dE = Math.abs(energy(K, s) / E0 - 1); if (dE > dEmax) dEmax = dE;
}

// ---------- panel ----------
const fmt = (v, d) => Number.isFinite(v) ? v.toFixed(d) : "—";
const cell = (id, v, lab) => { $(id).innerHTML = `${v}<span>${lab}</span>`; };
function panel(g, el, lit) {
  const v = Math.hypot(s[3], s[4], s[5]);
  // ground-relative speed: inertial velocity minus Earth rotation (omega x r)
  const vgx = s[3] + K.omega * s[1], vgy = s[4] - K.omega * s[0];
  $("light").textContent = lit ? "Sunlit" : "In eclipse";
  cell("v-alt", fmt(g.alt / 1e3, 1), "height, km"); cell("v-spd", fmt(v / 1e3, 3), "inertial speed, km/s");
  cell("v-orb", orbitN, "orbit");
  cell("v-lat", fmt(g.lat, 2) + "°", "latitude"); cell("v-lon", fmt(g.lon, 2) + "°", "longitude");
  cell("v-gs", fmt(Math.hypot(vgx, vgy, s[5]) / 1e3, 3), "Earth-relative speed, km/s");
  const equ = inc < 1e-3 || inc > 180 - 1e-3;
  cell("e-a", fmt(el.a / 1e3, 1), "a, km"); cell("e-e", el.e.toFixed(5), "e");
  cell("e-p", fmt(el.period / 60, 2), "period, min");
  cell("e-i", fmt(el.i / rad, 3) + "°", "inclination");
  cell("e-raan", equ ? "—" : fmt(((el.raan / rad) + 360) % 360, 2) + "°", "node RA");
  cell("e-u", fmt(((el.u / rad) + 360) % 360, 1) + "°", "arg. of latitude");
  const meas = nodeN > 0 ? nodeAcc / tNode / rad * 86400 : NaN;
  cell("j-meas", nodeN > 0 ? fmt(meas, 3) : "…", `measured, °/day (${nodeN} node${nodeN === 1 ? "" : "s"})`);
  cell("j-th", equ ? "—" : fmt(thTheory / rad * 86400, 3), "J2 theory, °/day");
  cell("j-en", dEmax.toExponential(1), "max |ΔE/E|");
  rocketPanel();
  const d = new Date(T0 + t * 1000).toISOString().slice(0, 19).replace("T", "  ");
  const hh = Math.floor(t / 3600), mm = Math.floor(t / 60) % 60, ss = Math.floor(t) % 60;
  $("clock").innerHTML = `${d} UTC<small>T+${hh}:${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}` +
    `  ·  ×${warp}${playing ? "" : "  ·  paused"}</small>`;
}
const Tp = x => { const m = Math.floor(x / 60), sx = Math.floor(x) % 60; return `T+${m}:${String(sx).padStart(2, "0")}`; };
const dist = m => m < 1000 ? fmt(m, m < 10 ? 1 : 0) + " m" : fmt(m / 1e3, m < 1e5 ? 2 : 0) + " km";
function rocketPanel() {
  const cells = [], c = (v, lab) => cells.push(`<div>${v}<span>${lab}</span></div>`);
  if (!plan) { $("r-ph").textContent = "orbit below target"; $("r-cells").innerHTML = ""; $("events").innerHTML = ""; return; }
  const a = rk.phase > 0 ? airData(rk.s) : null;
  $("r-ph").textContent = rk.landed ? "Impact" : rk.phase === 0 ? "Attached" : rk.thr ? `Burn ${rk.burnN}, engine firing`
    : rk.burnN === 0 ? "Separated, coasting" : rk.circular ? "Circular, decaying"
    : rk.crossed ? (a && a.h < 100e3 ? "Reentry" : "Below " + D.target + " km") : "Descending";
  let ev;
  const ign = "Ignition, " + (plan.kind === "hohmann" ? fmt(plan.dur1, 1) : fmt(plan.dur, 1)) + " s burn";
  if (plan.kind === "hohmann") {
    const ho = hohmannJS(alt * 1e3, TARGET);
    c(fmt(plan.dv1, 2), "burn 1, m/s"); c(fmt(plan.dv2, 2), "burn 2, m/s"); c(fmt(plan.dv, 1), "total Δv, m/s");
    c(fmt(plan.t / 60, 1), "ignition to " + D.target + " km, min"); c(fmt(plan.dur1, 1) + " + " + fmt(plan.dur2, 1), "burn times, s");
    c(fmt(plan.mp, 1) + " / " + fmt(PROP, 0), "propellant, kg");
    c(fmt(ho.dv, 1), "two-body Hohmann Δv, m/s"); c(fmt(ho.t / 60, 1), "two-body time, min"); c("", "");
    ev = [["Separation, spring " + D.rocket.sep_dv + " m/s", TREL, rk.phase >= 1],
          [ign + ", " + fmt(plan.dv1, 1) + " m/s retrograde", TIGN, rk.burnN >= 1],
          ["Low point " + D.target + " km, burn 2: " + fmt(plan.dv2, 1) + " m/s", TIGN + plan.t, rk.burnN >= 2]];
  } else {
    c(fmt(plan.dv, 0), "Δv, m/s"); c(fmt(-plan.along, 0), "of it retrograde, m/s"); c(fmt(-plan.radial, 0), "of it downward, m/s");
    c(fmt(plan.T / 60, 1), "ignition to " + D.target + " km, min"); c(fmt(plan.dur, 1), "burn time, s");
    c(fmt(plan.mp, 1) + " / " + fmt(PROP, 0), "propellant, kg");
    c(fmt(plan.ang / rad, 1) + "°", "target point ahead"); c(fmt(plan.cross.gamma / rad, 1) + "°", "flight path at " + D.target + " km");
    c(fmt(plan.gMax, 1), "peak deceleration, g"); c(fmt(plan.qMax / 1e3, 0), "peak dynamic pressure, kPa");
    c(fmt(plan.heatMax / 1e4, 0), "peak heating, W/cm²"); c(fmt(D.rocket.m0 - plan.mp, 1), "mass in reentry, kg");
    ev = [["Separation, spring " + D.rocket.sep_dv + " m/s", TREL, rk.phase >= 1],
          [ign + ", " + fmt(plan.dv, 0) + " m/s", TIGN, rk.burnN >= 1],
          ["Through " + D.target + " km at " + fmt(plan.cross.v / 1e3, 2) + " km/s", TIGN + plan.T, rk.crossed],
          ["Peak deceleration " + fmt(plan.gMax, 1) + " g", TIGN + plan.tPeakG, rk.landed || (rk.phase > 0 && t > TIGN + plan.tPeakG)],
          ["Impact " + fmt(Math.abs(plan.impact.lat), 2) + "°" + (plan.impact.lat >= 0 ? "N" : "S") + " " +
           fmt(Math.abs(plan.impact.lon), 2) + "°" + (plan.impact.lon >= 0 ? "E" : "W"), TIGN + plan.tImpact, rk.landed]];
  }
  if (a && !rk.landed) {
    const sep = Math.hypot(rk.s[0] - s[0], rk.s[1] - s[1], rk.s[2] - s[2]);
    c(fmt(a.h / 1e3, 1), "rocket height, km"); c(fmt(a.V / 1e3, 3), "air speed, km/s"); c(dist(sep), "from the satellite");
    c(fmt(rk.s[6], 1), "rocket mass, kg");
    c(fmt(rk.thr ? ENG.F / rk.s[6] / 9.80665 : a.g, 2) + " g", rk.thr ? "thrust acceleration" : "drag deceleration");
    c(a.h < 86e3 ? fmt(a.mach, 1) : "—", "Mach");
  } else if (rk.landed) {
    c(Tp(rk.tLand), "impact time"); c(fmt(rk.impact.lat, 2) + "°", "impact latitude"); c(fmt(rk.impact.lon, 2) + "°", "impact longitude");
  }
  $("r-cells").innerHTML = cells.join("");
  $("events").innerHTML = ev.map(([n, te, done]) => `<li class="${done ? "done" : ""}">${n}<b>${Tp(te)}</b></li>`).join("");
}
// height against air speed for every direct path; the chosen one bold, the rocket as a dot
function reentryChart() {
  const cv = $("c-re"), [c, w, h] = setup(cv), dir = paths.filter(p => p.kind === "direct" && !p.nogo);
  if (!dir.length) return;
  const L = 46, B = 28, T = 8, W = w - L - 10, H = h - B - T;
  const [x0, x1, xst] = axisRange(0, 8.5, 5), [y0, y1, yst] = axisRange(0, D.target + 10);
  const X = x => L + (x - x0) / (x1 - x0) * W, Y = y => T + H - (y - y0) / (y1 - y0) * H;
  c.fillStyle = tickInk();
  for (let y = y0; y <= y1 + yst / 2; y += yst) { yTick(c, L, W, Y(y)); c.textAlign = "right"; c.fillText(fmtN(y, yst), L - 6, Y(y) + 4); }
  for (let x = x0; x <= x1 + xst / 2; x += xst) { xTick(c, T, H, X(x)); c.textAlign = "center"; c.fillText(fmtN(x, xst), X(x), T + H + 14); }
  c.textAlign = "right"; c.fillText("air speed, km/s", L + W, h - 2);
  for (const p of [...dir.filter(p => p !== plan), ...dir.filter(p => p === plan)]) {
    const on = p === plan; c.strokeStyle = on ? C2 : TKC.axis; c.lineWidth = on ? 2.2 : 1; c.globalAlpha = on ? 1 : 0.7;
    c.beginPath(); p.hv.forEach(([v, hh], k) => k ? c.lineTo(X(v), Y(hh)) : c.moveTo(X(v), Y(hh))); c.stroke();
  }
  c.globalAlpha = 1;
  if (rk.phase > 0 && !rk.landed) { const a = airData(rk.s);
    if (a.h / 1e3 <= y1) { c.beginPath(); c.arc(X(a.V / 1e3), Y(a.h / 1e3), 5, 0, 7); c.fillStyle = C2; c.fill();
      c.lineWidth = 2; c.strokeStyle = TKC.surface; c.stroke(); } }
  frameBox(c, L, T, W, H);
}
function chart(cv, series, yl) {
  const [c, w, h] = setup(cv);
  const xs = series[0].x; if (xs.length < 2) return;
  let ys = []; for (const sr of series) for (const y of sr.y) if (Number.isFinite(y)) ys.push(y);
  const [x0, x1, xst] = axisRange(0, Math.max(xs[xs.length - 1], 0.5));
  const [y0, y1, yst] = axisRange(Math.min(...ys), Math.max(...ys));
  const L = 46, B = 28, T = 8, W = w - L - 10, H = h - B - T;
  const X = x => L + (x - x0) / (x1 - x0) * W, Y = y => T + H - (y - y0) / (y1 - y0) * H;
  c.fillStyle = tickInk();
  for (let y = y0; y <= y1 + yst / 2; y += yst) { yTick(c, L, W, Y(y)); c.textAlign = "right"; c.fillText(fmtN(y, yst), L - 6, Y(y) + 4); }
  for (let x = x0; x <= x1 + xst / 2; x += xst) { xTick(c, T, H, X(x)); c.textAlign = "center"; c.fillText(fmtN(x, xst), X(x), T + H + 14); }
  c.textAlign = "right"; c.fillText("time, h", L + W, h - 2);
  series.forEach((sr, i) => {
    c.strokeStyle = sr.color; c.lineWidth = lwOf(i); c.lineJoin = "round"; c.setLineDash(sr.dash ? [5, 4] : dashOf(i));
    c.beginPath(); let pen = false;
    sr.x.forEach((x, k) => { const y = sr.y[k]; if (!Number.isFinite(y)) { pen = false; return; }
      pen ? c.lineTo(X(x), Y(y)) : c.moveTo(X(x), Y(y)); pen = true; }); c.stroke();
    c.setLineDash([]);
  });
  frameBox(c, L, T, W, H);
}
function charts() {
  chart($("c-alt"), [{x: hist.t, y: hist.alt, color: C0}, {x: hist.t, y: hist.altR, color: C2}]);
  const th = hist.t.map(x => thTheory / rad * 3600 * x);
  chart($("c-raan"), [{name: "Osculating", x: hist.t, y: hist.dra, color: C0},
                      {name: "J2 theory", x: hist.t, y: th, color: TKC.ink2, dash: true}]);
  reentryChart();
}
legend($("lg-re"), [{name: "Chosen path", color: C2}, {name: "Other direct paths", color: TKC.axis}]);
legend($("lg-alt"), [{name: "Satellite", color: C0}, {name: "Rocket", color: C2}]);
legend($("lg-raan"), [{name: "Osculating", color: C0}, {name: "J2 theory", color: TKC.ink2, dash: true}]);

// ---------- loop ----------
function size() { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return;
  renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); }
new ResizeObserver(size).observe(host); size();
let last = performance.now(), lastPanel = 0;
function frame(now) {
  const dtr = Math.min(Math.max((now - last) / 1000, 0), 0.5); last = now;   // rAF time can precede load
  const th1 = theta(t);
  if (playing) advance(dtr * warp);
  const th = theta(t), jd = JD0 + t / 86400;
  earth.rotation.y = th;
  const sd = sunDir(jd), sv = e2t(sd[0], sd[1], sd[2], 1);
  sun.position.copy(sv).multiplyScalar(50);
  const p = e2t(s[0], s[1], s[2]), ru = p.clone().normalize();
  // the rocket: under the satellite until separation, then its own state
  const rp = rk.phase > 0 ? e2t(rk.s[0], rk.s[1], rk.s[2]) : p.clone().addScaledVector(ru, -D.rocket.sep_offset * SC);
  // camera: close-ups orbit the vehicle and ride along with it; the lines are drawn around it
  if (closeView()) {
    const F = view === "close-s" ? p : rp;
    if (!prevFocus) {             // enter: a little behind, above and beside the vehicle
      const st = view === "close-s" || rk.phase === 0 ? s : rk.s, vn = Math.hypot(st[3], st[4], st[5]);
      const back = e2t(-st[3] / vn, -st[4] / vn, -st[5] / vn, 1);
      const side = e2t(st[1] * st[5] - st[2] * st[4], st[2] * st[3] - st[0] * st[5], st[0] * st[4] - st[1] * st[3], 1).normalize();
      camera.position.copy(F).addScaledVector(back, 22e-6).addScaledVector(ru, 7e-6).addScaledVector(side, 12e-6);
      controls.minDistance = 2e-6;
    } else camera.position.add(F.clone().sub(prevFocus));
    controls.target.copy(F); ANCH.copy(F); prevFocus = F.clone();
  } else {
    if (prevFocus) { prevFocus = null; overview(); }
    ANCH.set(0, 0, 0);
    if (view === "fixed") camera.position.applyAxisAngle(YV, th - th1);
    if (view === "follow" || (view === "rocket" && rk.phase > 0 && !rk.landed)) {
      const f = view === "follow" ? p : rp;
      camera.position.copy(f).setLength(Math.max(camera.position.length(), f.length() * 1.15));
    }
  }
  sat.position.copy(p); halo.position.copy(p); satM.position.copy(p); orientSat(s);
  const q = p.clone().setLength(R * 1.003);
  sub.position.copy(q); fill(nadir, [p, q]);
  const f0 = ifine.length ? ifine[0].t : Infinity;
  fill(past, itr.filter(o => o.t < f0).map(o => o.p).concat(ifine.map(o => o.p), [p]));
  fill(ground, gtr.map(o => o.p), ZERO);
  const P = elements(K, s).period, n = 200, pts = [];
  let sp = s; pts.push(p);
  for (let k = 0; k < n; k++) { sp = propagate(K, sp, P / n, 30); pts.push(e2t(sp[0], sp[1], sp[2])); }
  fill(ahead, pts);
  rock.position.copy(rp); rhalo.position.copy(rp); rkM.g.position.copy(rp);
  rkM.g.visible = !rk.landed;
  if (rk.thr) rk.dir = rk.thr.dir; else if (rk.burnN === 0) rk.dir = plannedDir();
  if (rk.dir) rkM.g.quaternion.setFromUnitVectors(YV, dirT(rk.dir));
  rkM.plume.visible = !!rk.thr;
  if (rk.thr) rkM.plume.scale.set(1 + 0.08 * Math.sin(now * 0.07), 0.85 + 0.25 * Math.random(), 1 + 0.08 * Math.cos(now * 0.05));
  plan3.visible = rk.phase === 0;
  if (plan3.visible) fill(plan3, !plan ? [] : plan.kind === "hohmann" ? plan.path : plan.path3);
  if (rk.phase > 0) fill(rpath, rk.landed ? rtr : rtr.concat([rp]));
  fill(burns, burnPts);
  // the dots stand in for the vehicles from afar; close in, the models take over
  const near = (v, d) => camera.position.distanceTo(v) < d;
  sat.visible = halo.visible = !near(p, 4e-4);
  rock.visible = rhalo.visible = rk.phase > 0 && !rk.landed && !near(rp, 4e-4);
  if (rk.landed) impact.material.size = 11 + 16 * Math.exp(-(now - flash) / 600);
  const fl = rk.thr ? 1 : Math.exp(-(now - flash) / 450);     // firing: the dot glows and swells
  rock.material.size = 10 + 10 * fl; rhalo.material.size = 16 + 10 * fl;
  rock.material.color.set(fl > 0.05 ? (DARK ? 0xffd27a : 0xe08a00) : C2);
  controls.update(); renderer.render(scene, camera);
  if (now - lastPanel > 200) {
    lastPanel = now;
    const g = geodetic(K, s, th), el = elements(K, s);
    const rs = s[0] * sd[0] + s[1] * sd[1] + s[2] * sd[2];
    const perp = Math.hypot(s[0] - rs * sd[0], s[1] - rs * sd[1], s[2] - rs * sd[2]);
    const lit = rs > 0 || perp > K.re;
    sat.material.color.set(lit ? C0 : TKC.ink2);
    panel(g, el, lit); charts();
  }
  requestAnimationFrame(frame);
}

// ---------- controls ----------
$("play").onclick = () => { playing = !playing; $("play").textContent = playing ? "Pause" : "Play"; };
addEventListener("keydown", e => { if (e.code === "Space" && !/INPUT|SELECT|BUTTON/.test(e.target.tagName)) {
  e.preventDefault(); $("play").click(); } });
$("rate").onchange = e => { warp = +e.target.value; };
$("view").onchange = e => { const was = closeView(); view = e.target.value;
  if (closeView()) prevFocus = null; else if (was) { prevFocus = null; overview(); } };
$("reset").onclick = reset;
// replay: restart and skip to just before separation. In a close-up it runs in real time (x1) so
// the separation and the burn can be watched; otherwise at a scale that plays the path in ~40 s
function replay() {
  reset();
  if (closeView()) { advance(TREL - 12); warp = 1; prevFocus = null; }
  else {
    advance(TREL - 20);
    if (plan && plan.kind === "direct") {     // look down on the dive: over the middle of its arc
      const a = plan.path3[0].clone().normalize(), b = plan.path3[plan.path3.length - 1].clone().normalize();
      const nrm = a.clone().cross(b).normalize();
      camera.position.copy(a.add(b).normalize().add(nrm.multiplyScalar(0.18)).setLength(R * 2.6));
    }
    const span = !plan ? 3000 : plan.kind === "hohmann" ? plan.T : plan.tImpact;
    warp = [5, 10, 30, 60].reduce((b, w) => Math.abs(span / w - 40) < Math.abs(span / b - 40) ? w : b, 60);
  }
  $("rate").value = String(warp); playing = true; $("play").textContent = "Pause";
}
$("replay").onclick = $("replay2").onclick = replay;
$("path").onchange = e => { choosePath(+e.target.value); replay(); };
$("paths").tBodies[0].onclick = e => { const tr = e.target.closest("tr");
  if (tr && !tr.classList.contains("nogo")) { choosePath(+tr.dataset.i); replay(); } };
function matchPreset() {
  const sso = ssoInc(+$("alt").value), i = +$("inc").value;
  const m = [...$("preset").options].find(o => o.value !== "custom" &&
    Math.abs((o.value === "sso" ? sso : +o.value) - i) < 0.005);
  $("preset").value = m ? m.value : "custom";
}
$("preset").onchange = e => { const v = e.target.value; if (v === "custom") return;
  const i = v === "sso" ? ssoInc(+$("alt").value) : +v; if (i == null) return;
  $("inc").value = +i.toFixed(2); reset(); };
$("alt").onchange = () => { if ($("preset").value === "sso") { const i = ssoInc(+$("alt").value);
  if (i != null) $("inc").value = +i.toFixed(2); } reset(); matchPreset(); };
$("inc").onchange = () => { reset(); matchPreset(); };
matchPreset(); reset(); requestAnimationFrame(frame);
</script>
</body></html>
"""


def orbit_html(alt_km: float = 550.0, inc_deg: float = 53.0, theme: str = "dark", nav: str = "",
               title: str = "Satellite orbit", target_km: float = 150.0, t_release: float = 300.0,
               rocket: dict = ROCKET, tofs_min: tuple = DIRECT_TOFS_MIN) -> str:
    """The live orbit page (see module docstring), starting at ``alt_km`` / ``inc_deg``; a rocket
    (``ROCKET``) separates at ``t_release`` s and descends to ``target_km`` by Hohmann
    (``descent_plan``) or by one direct burn reaching it after each of ``tofs_min`` minutes.
    ``nav``: optional navigation bar HTML (``aerosim.plots.web.nav``)."""
    from aerosim.plots.web import CHART_JS, CSS, _importmap, data_tag, theme_tag, themed
    coast = json.loads(resources.files("aerosim.plots").joinpath("data/coastline_110m.json")
                       .read_text(encoding="utf-8"))["lines"]
    data = {"K": {"mu": MU, "re": RE, "j2": J2, "omega": OMEGA, "flat": FLAT}, "coast": coast,
            "target": target_km, "trel": t_release, "atm": atmosphere_table(),
            "rocket": rocket_constants(rocket), "tofs": [m * 60 for m in tofs_min]}
    rc = rocket_constants(rocket)
    page = themed(_PAGE.replace("__CSS__", CSS), theme)
    for k, v in (("__TITLE__", html.escape(title)), ("__HEAD__", html.escape(title)),
                 ("__ALT__", f"{alt_km:g}"), ("__TARGET__", f"{target_km:g}"),
                 ("__TREL__", f"{t_release:g}"),
                 ("__MASS__", f"{rocket['mass']:g}"), ("__DIAM__", f"{rocket['diameter']:g}"),
                 ("__CD__", f"{rocket['cd']:g}"), ("__BETA__", f"{rc['beta']:.0f}"),
                 ("__RN__", f"{rocket['nose_radius']:g}"),
                 ("__DRY__", f"{rocket['dry_mass']:g}"), ("__THRUST__", f"{rocket['thrust']:g}"),
                 ("__ISP__", f"{rocket['isp']:g}"), ("__SEPV__", f"{rocket['sep_dv']:g}"),
                 ("__SEPO__", f"{rocket['sep_offset']:g}"), ("__COAST__", f"{rocket['coast']:g}"), ("__INC__", f"{inc_deg:g}"), ("__NAV__", nav),
                 ("__THEME__", theme_tag(theme)), ("__DATA__", data_tag(data)),
                 ("__CHART__", CHART_JS), ("__PHYSICS__", PHYSICS_JS),
                 ("__IMPORTMAP__", _importmap())):
        page = page.replace(k, v)
    return page
