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
             Sutton-Graves heating (``direct_descent`` is the Python reference).
- controls   altitude, inclination (presets: Starlink, ISS, sun-synchronous, polar, equatorial),
             time scale, inertial / Earth-fixed / follow camera, event replay, guided playback
             and visual layers. The initial state is paused so the viewer can inspect the plan.

The physics is ``PHYSICS_JS`` (plain functions, no DOM) so tests can run it under Node and
compare it with ``aerosim.flight.orbits.gravity`` integrated in Python.
"""

from __future__ import annotations

import html
import math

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
#replay{width:100%;border-color:var(--s2)}
#path{margin-bottom:10px}
#flightPath{cursor:crosshair}
</style></head>
<body>__NAV____SHELL__
<!-- tools -->
  <select id="view" aria-label="Camera">
   <option value="inertial">Whole orbit</option><option value="fixed">Turning with Earth</option>
   <option value="follow">Follow satellite</option><option value="rocket">Follow rocket</option>
   <option value="close-r">Close-up: rocket</option><option value="close-s">Close-up: satellite</option>
  </select>

<select id="preset" aria-label="Orbit preset">
   <option value="53">Starlink shell, 53°</option><option value="51.64">ISS, 51.6°</option>
   <option value="sso">Sun-synchronous</option><option value="90">Polar, 90°</option>
   <option value="0">Equatorial, 0°</option><option value="custom">Custom</option>
  </select>
<!-- /tools -->
<!-- layers -->
<label><input id="apsides" type="checkbox" checked> High and low points</label>
<label><input id="planes" type="checkbox"> Orbital and equatorial planes</label>
<label><input id="terminator" type="checkbox"> Day and night boundary</label>
<label><input id="axes" type="checkbox"> Prograde, retrograde and radial</label>
<label><input id="compareBurn" type="checkbox" checked> Before and after the burn</label>
<label><input id="groundTrack" type="checkbox" checked> Satellite ground track</label>
<!-- /layers -->
<!-- side -->
  <div class="card"><h2><span class="sw" style="background:var(--accent)"></span>Satellite
   <span class="ph" id="light"></span></h2>
   <div class="tm"><div id="v-alt"></div><div id="v-spd"></div><div id="v-orb"></div>
    <div id="v-lat"></div><div id="v-lon"></div><div id="v-gs"></div></div></div>
  <p class="note" id="utc"></p>
  <div class="card"><h2><span class="sw" style="background:var(--s2)"></span>Rocket to
   __TARGET__ km<span class="ph" id="r-ph"></span></h2>
   <select id="path" aria-label="Rocket path" class="pathsel"></select>
   <div class="tm" id="liveCells"></div>
   <div id="distance" class="note"></div>
   <details><summary>Burn plan and predicted loads</summary><div class="tm" id="r-cells"></div></details>
   <button id="replay">Replay separation</button></div>
  <details><summary>Orbit setup</summary><div class="row">
  <label>Altitude <input type="number" id="alt" min="160" max="5000" step="10" value="__ALT__"> km</label>
  <label>Inclination <input type="number" id="inc" min="0" max="180" step="0.1" value="__INC__">°</label>

  </div></details>
  <details open><summary>Compare descent paths</summary>
  <select id="metric" aria-label="Compare paths by">
    <option value="T">Time to __TARGET__ km</option><option value="mp">Propellant required</option>
    <option value="gMax">Peak deceleration</option>
  </select>
  <div id="comparison"></div>
  <h3>Paths to __TARGET__ km</h3>
  <div style="overflow:auto"><table id="paths"><thead><tr><th>Path</th><th>to __TARGET__ km</th><th>Δv, m/s</th><th>prop., kg</th><th>peak g</th>
   <th>impact</th></tr></thead><tbody></tbody></table></div>
  <h3>Reentry: height against Earth-relative speed</h3><div class="legend" id="lg-re"></div>
  <div class="cw"><canvas class="chart" id="c-re"></canvas></div>
  </details>
  <h3>Projected altitude (km)</h3><div class="cw"><canvas class="chart" id="flightPath"></canvas></div>
  <div id="readout"></div>
  <details><summary>Orbital elements and numerical checks</summary>
  <div class="card"><h2>Osculating elements</h2>
   <div class="tm"><div id="e-a"></div><div id="e-e"></div><div id="e-p"></div>
    <div id="e-i"></div><div id="e-raan"></div><div id="e-u"></div></div></div>
  <div class="card"><h2>J2 check</h2>
   <div class="tm"><div id="j-meas"></div><div id="j-th"></div><div id="j-en"></div></div></div>
  </details>
  <h3>Height above the ellipsoid (km)</h3><div class="legend" id="lg-alt"></div><div class="cw"><canvas class="chart" id="c-alt"></canvas></div>
  <h3>Node drift (deg)</h3><div class="legend" id="lg-raan"></div>
  <div class="cw"><canvas class="chart" id="c-raan"></canvas></div>
  <details><summary>Simulation assumptions</summary>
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
   radius. Paths that need more propellant than the tank holds are greyed out. Use Replay separation to watch the spring release and ignition at real speed.
   <b>Hohmann:</b> a retrograde burn, found by bisection, lowers the far side of the orbit to
   __TARGET__ km and a second burn there circularizes; drag then brings it down slowly.
   <b>Direct:</b> one burn, solved by Newton iteration on the miss distance, puts the rocket on a
   point at __TARGET__ km after the chosen time; for each time, a golden-section search picks the
   point (angle ahead) that needs the least Δv. Shorter times cost more Δv and enter steeper, so
   deceleration and heating climb. Breakup and ablation are not modelled.</p>
  <p class="note">The satellite's height swings by tens of km each orbit because the Earth is
   oblate and J2 makes the orbit slightly eccentric. The node drift measured from one equator
   crossing to the next should match the J2 theory.</p></details>

<!-- /side -->
<!-- help -->
<p>The satellite stays in orbit. The smaller rocket separates and descends. A Hohmann transfer uses two burns to enter a lower orbit. A direct descent crosses the target height and continues into the atmosphere.</p>
<p>The orbit comparison traces the unpowered continuation from ignition and the selected descent. High and low markers use the next satellite revolution. The orbital plane is blue and the equatorial plane is amber.</p>
<p>Choose a preset here or edit the altitude and inclination in Orbit setup. A path change restarts the flight. Replay separation jumps to the vehicle.</p>
<!-- /help -->
__THEME__
__DATA__
<script type="importmap">__IMPORTMAP__</script>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
__CHART__
__PHYSICS__
__DECK__
__VIEWER__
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
    from aerosim.plots.mission import coastline, mission_page
    from aerosim.plots.web import CHART_JS, _importmap, data_tag, theme_tag, themed
    data = {"K": {"mu": MU, "re": RE, "j2": J2, "omega": OMEGA, "flat": FLAT}, "coast": coastline(),
            "target": target_km, "trel": t_release, "atm": atmosphere_table(),
            "rocket": rocket_constants(rocket), "tofs": [m * 60 for m in tofs_min]}
    rc = rocket_constants(rocket)
    page = themed(mission_page(_PAGE, "orbit"), theme)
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
