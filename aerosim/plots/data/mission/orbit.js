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
scene.add(new THREE.AmbientLight(0xffffff, DARK ? 1.5 : 1.3));
const sun = new THREE.DirectionalLight(0xffffff, DARK ? 2.6 : 1.4); scene.add(sun);
const earth = new THREE.Group(); scene.add(earth);
const world = globe({radius: R, coast: D.coast, theme: TKC}); earth.add(world.group);
const ll = (lat, lon, r) => new THREE.Vector3(r * Math.cos(lat * rad) * Math.cos(lon * rad),
  r * Math.sin(lat * rad), -r * Math.cos(lat * rad) * Math.sin(lon * rad));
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
const sub = dot(C1, 7);
scene.add(past, ahead, nadir, sub); earth.add(ground);
// rocket: planned path (before separation), flown path, burn points, the vehicle itself
const C2 = TKC.series[2] || TKC.ink;
const plan3 = line(1600, C2, 0.5), rpath = line(4000, C2, 1);
const burns = dot(TKC.ink, 8, 4), foot = line(2, C2, .85);
const before = dashed(line(400,'#f2b75e',.78),.065);
dashed(ahead);dashed(plan3);
const equator = new THREE.Mesh(new THREE.CircleGeometry(R*1.35,128),
  new THREE.MeshBasicMaterial({color:0xf2b75e,side:THREE.DoubleSide,transparent:true,opacity:.2,depthWrite:false}));
equator.rotation.x=-Math.PI/2;
const plane = new THREE.Mesh(equator.geometry,equator.material.clone());plane.material.color.set(C0);
const horizon = line(241,'#ffcb78',.98);
const high = dot(C0,10),low = dot(C0,10);
scene.add(plan3,rpath,burns,foot,before,equator,plane,horizon,high,low);
// impact point, fixed to the turning Earth: faint where the plan puts it, solid once it lands
const impact = dot(C2, 11); earth.add(impact);

// ---------- models (built in metres, scaled to the scene) ----------
const MSC = 1e-6;
const mat = (color, o = {}) => new THREE.MeshPhongMaterial({color, shininess: 40, ...o});
function satModel() {           // a generic small satellite: x panels along the orbit normal, y up, z ahead
  const g = new THREE.Group();
  g.add(new THREE.Mesh(new THREE.BoxGeometry(1.2, 1.5, 1.4), mat(0xc8a24a, {shininess: 90, specular: 0x887744})));
  const pm = mat(0x285aab, {shininess: 65, specular: 0x6688cc, side: THREE.DoubleSide});
  const frame = mat(0xd2d8de);
  for (const sg of [-1, 1]) {
    const p = new THREE.Mesh(new THREE.BoxGeometry(4.2, 0.05, 1.3), pm); p.position.set(sg * 3.0, 0.2, 0); g.add(p);
    for (let k=0;k<=6;k++){
      const rib = new THREE.Mesh(new THREE.BoxGeometry(.035,.06,1.31),frame);
      rib.position.x=.7*k-2.1;p.add(rib);
    }
    for (const z of [-.65,0,.65]){
      const rail=new THREE.Mesh(new THREE.BoxGeometry(4.2,.06,.025),frame);
      rail.position.z=z;p.add(rail);
    }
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
rkM.plume.userData.exhaust=true;
equator.userData.mapOnly=plane.userData.mapOnly=true;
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
let itr, ifine, gtr, hist, lastSample, lastHist, lastFine, thTheory, view = "inertial";
// rocket: phase 0 attached under the satellite, 1 free; rk.q: pending events (separation, ignition,
// cutoff, burn 2 / target pass); rk.thr: the engine while it fires; rk.crossed, rk.landed
let paths = [], pi = 0, plan = null, rk = {}, rtr = [], burnPts = [], light = true;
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
    ho.kind = "hohmann"; ho.T = ho.t; ho.mp = ho.mp1 + ho.mp2; ho.nogo = ho.mp > PROP; ho.samples = [[0,sI]];
    const vn = Math.hypot(sI[3], sI[4], sI[5]);
    let q = applyBurn(KR, sI, [-sI[3] / vn * ho.dv1, -sI[4] / vn * ho.dv1, -sI[5] / vn * ho.dv1], ENG).s; const n = 300;
    const step = (ho.t - ho.dur1) / n;
    for (let k=0;k<=n;k++){ho.samples.push([ho.dur1+k*step,q]);if(k<n)q=fly(KR,q,step).s;}
    const second=applyBurn(KR,q,circularize(KR,q).dvv,ENG);
    ho.samples.push([ho.t+second.dt,second.s]);
    ho.label = `Hohmann, 2 burns  ·  ${(ho.t / 60).toFixed(1)} min  ·  ${ho.dv.toFixed(0)} m/s  ·  ${ho.mp.toFixed(1)} kg`;
    out.push(ho);
  }
  for (const T of TOFS) {
    if (lowPoint(K, sr, T, HMAX).h <= TARGET) continue;
    const p = directPlan(KR, sI, TARGET, T, null, ENG);
    if (!Number.isFinite(p.dv)) continue;
    const r = directReport(KR, sI, p, TARGET, T, theta(0), TIGN, ENG);
    r.kind = "direct"; r.nogo = r.mp > PROP; r.samples=thin(r.path,1500);
    r.hv = r.path.map(([, q]) => [Math.hypot(...vAir(KR, q)) / 1e3, hEll(KR, q) / 1e3]).filter(x => x[1] <= 200);
    delete r.path;
    const m = T / 60;
    r.label = `Direct, 1 burn  ·  ${m % 1 ? m.toFixed(1) : m} min  ·  ${r.dv.toFixed(0)} m/s  ·  ${r.mp.toFixed(1)} kg` +
      (r.nogo ? "  ·  over the tank" : "");
    out.push(r);
  }
  for(const p of out){
    p.path3=p.samples.map(([,q])=>e2t(q[0],q[1],q[2]));
    p.heights=p.samples.map(([dt,q])=>[TIGN+dt,hEll(KR,q)/1e3]);
  }
  return pathCache[key] = out;
}
function choosePath(k) {
  pi = paths[k] && !paths[k].nogo ? k : paths.findIndex(p=>!p.nogo); plan = paths[pi] || null; $("path").value = pi;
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
  camera.position.copy(mid.multiplyScalar(0.42).add(nrm.multiplyScalar(0.91)).setLength(Math.max(R*3.9,a0*SC*3.45)/Math.min(1,camera.aspect)));
  controls.target.set(0, 0, 0); controls.minDistance = R * 1.05; ANCH.set(0, 0, 0);
}
let inCloseup = false;
function reset(rewind=false) {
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
  if(!rewind){
    paths=makePaths(s);
    $("path").innerHTML = paths.map((p, i) => `<option value="${i}"${p.nogo ? " disabled" : ""}>${p.label}</option>`).join("");
    const mmss = x => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, "0")}`;
    $("paths").tBodies[0].innerHTML = paths.map((p, i) => `<tr data-i="${i}"${p.nogo ? ' class="nogo"' : ""}>` +
      `<td>${p.kind === "hohmann" ? "Hohmann" : "Direct"}</td><td>${mmss(p.T)}</td><td>${p.dv.toFixed(0)}</td>` +
      `<td>${p.mp.toFixed(1)}</td><td>${p.nogo ? "—" : p.kind === "direct" ? p.gMax.toFixed(1) : "—"}</td>` +
      `<td>${p.nogo ? "over tank" : p.kind === "direct" ? "T+" + mmss(TIGN + p.tImpact) : "later"}</td></tr>`).join("");
    choosePath(pi);
  }

  rk = {phase: 0, s: null, thr: null, burnN: 0, crossed: false, landed: false, lastTrail: -1e9,
        q: plan ? [{t: TREL, k: "sep"}, {t: TIGN, k: "ign"}] : []};
  rtr = []; burnPts = [];
  fill(rpath, []); burns.geometry.setDrawRange(0, 0); rkM.plume.visible = false;
  impact.visible = !!plan && plan.kind === "direct"; impact.material.opacity = 0.45;
  if (impact.visible) impact.position.copy(ll(plan.impact.lat, plan.impact.lon, R * 1.004));
  sample();
  if(rewind)return;
  trajectory();
  const sso = ssoInc(alt);
  $("sub").textContent = `${alt} km circular at ${inc}°  ·  period ${(P0 / 60).toFixed(1)} min  ·  ` +
    `J2 node drift ${(thTheory / rad * 86400).toFixed(2)}°/day` + (sso ? `  ·  sun-synchronous at ${sso.toFixed(2)}°` : "");
  inCloseup = false;
  if (!closeView()) overview();
  deck.play(false);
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
  rk.dir = rk.thr.dir;
  queue({t: t + dur, k: "cut"});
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
  impact.position.copy(ll(g.lat, g.lon, R * 1.004)); impact.visible = true; impact.material.opacity = 1;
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
  $('utc').textContent=d+' UTC';
}
const Tp = x => { const m = Math.floor(x / 60), sx = Math.floor(x) % 60; return `T+${m}:${String(sx).padStart(2, "0")}`; };
const dist = m => m < 1000 ? fmt(m, m < 10 ? 1 : 0) + " m" : fmt(m / 1e3, m < 1e5 ? 2 : 0) + " km";
function rocketPanel() {
  const cells = [], c = (v, lab) => cells.push(`<div>${v}<span>${lab}</span></div>`);
  if (!plan) {
    $("r-ph").textContent = "No feasible descent";
    for (const id of ["r-cells","liveCells","distance"]) $(id).replaceChildren();
    return;
  }
  const a = rk.phase > 0 ? airData(rk.s) : null;
  $("r-ph").textContent = rk.landed ? "Impact" : rk.phase === 0 ? "Attached" : rk.thr ? `Burn ${rk.burnN}, engine firing`
    : rk.burnN === 0 ? "Separated, coasting" : rk.circular ? "Circular, decaying"
    : rk.crossed ? (a && a.h < 100e3 ? "Reentry" : "Below " + D.target + " km") : "Descending";
  if (plan.kind === "hohmann") {
    const ho = hohmannJS(alt * 1e3, TARGET);
    c(fmt(plan.dv1, 2), "burn 1, m/s"); c(fmt(plan.dv2, 2), "burn 2, m/s"); c(fmt(plan.dv, 1), "total Δv, m/s");
    c(fmt(plan.t / 60, 1), "ignition to " + D.target + " km, min"); c(fmt(plan.dur1, 1) + " + " + fmt(plan.dur2, 1), "burn times, s");
    c(fmt(plan.mp, 1) + " / " + fmt(PROP, 0), "propellant, kg");
    c(fmt(ho.dv, 1), "two-body Hohmann Δv, m/s"); c(fmt(ho.t / 60, 1), "two-body time, min"); c("", "");

  } else {
    c(fmt(plan.dv, 0), "Δv, m/s"); c(fmt(-plan.along, 0), "of it retrograde, m/s"); c(fmt(-plan.radial, 0), "of it downward, m/s");
    c(fmt(plan.T / 60, 1), "ignition to " + D.target + " km, min"); c(fmt(plan.dur, 1), "burn time, s");
    c(fmt(plan.mp, 1) + " / " + fmt(PROP, 0), "propellant, kg");
    c(fmt(plan.ang / rad, 1) + "°", "target point ahead"); c(fmt(plan.cross.gamma / rad, 1) + "°", "flight path at " + D.target + " km");
    c(fmt(plan.gMax, 1), "peak deceleration, g"); c(fmt(plan.qMax / 1e3, 0), "peak dynamic pressure, kPa");
    c(fmt(plan.heatMax / 1e4, 0), "peak heating, W/cm²"); c(fmt(D.rocket.m0 - plan.mp, 1), "mass in reentry, kg");

  }
  $('r-cells').innerHTML = cells.join(''); cells.length=0;
  $('distance').textContent = rk.landed?'Rocket at rest on Earth':a?'':'Attached · '+D.rocket.sep_offset+' m below satellite';
  if(!a){c(fmt(plan.mp,1)+' / '+fmt(PROP,0),'propellant, kg'); c(fmt(plan.dv,1),'planned Δv, m/s'); c(fmt(plan.T/60,1),'to '+D.target+' km, min');}
  if (a && !rk.landed) {
    const sep = Math.hypot(rk.s[0] - s[0], rk.s[1] - s[1], rk.s[2] - s[2]);
    c(fmt(a.h / 1e3, 1), "rocket height, km"); c(fmt(a.V / 1e3, 3), "air speed, km/s"); c(dist(sep), "from the satellite");
    c(fmt(rk.s[6], 1), "rocket mass, kg");
    c(fmt(rk.thr ? ENG.F / rk.s[6] / 9.80665 : a.g, 2) + " g", rk.thr ? "thrust acceleration" : "drag deceleration");
    c(a.h < 86e3 ? fmt(a.mach, 1) : "—", "Mach");
  } else if (rk.landed) {
    c(Tp(rk.tLand), "impact time"); c(fmt(rk.impact.lat, 2) + "°", "impact latitude"); c(fmt(rk.impact.lon, 2) + "°", "impact longitude");
  }
  $('liveCells').innerHTML=cells.join('');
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
function chart(cv, series) {
  const [c, w, h] = setup(cv);
  const xs = series[0].x;
  if (xs.length < 2) { cv.onclick=null;return; }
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
  const visible=deck.events.filter(e=>e.t<=t);
  if(checked('markers'))for(const e of visible){
    const x=X(e.t/3600);
    c.strokeStyle=e.color;c.lineWidth=e===deck.highlight()?2:1;
    c.globalAlpha=e===deck.highlight()?1:.5;
    c.beginPath();c.moveTo(x,T);c.lineTo(x,T+H);c.stroke();
  }
  c.globalAlpha=1;
  const timeAt=x=>Math.max(0,Math.min(t,3600*(x0+(x-L)*(x1-x0)/W)));
  cv.onpointermove=ev=>{cv.title=timecode(timeAt(ev.offsetX))+' · Select to seek';};
  cv.onclick=ev=>{
    const e=checked('markers')&&visible.findLast(e=>Math.abs(X(e.t/3600)-ev.offsetX)<4);
    if(e)deck.jump(e);else deck.go(timeAt(ev.offsetX));
  };
  frameBox(c, L, T, W, H);
}
function charts() {
  flightChart();
  chart($("c-alt"), [{x: hist.t, y: hist.alt, color: C0}, {x: hist.t, y: hist.altR, color: C2}]);
  const th = hist.t.map(x => thTheory / rad * 3600 * x);
  chart($("c-raan"), [{name: "Osculating", x: hist.t, y: hist.dra, color: C0},
                      {name: "J2 theory", x: hist.t, y: th, color: TKC.ink2, dash: true}]);
  reentryChart();
}
legend($("lg-re"), [{name: "Chosen path", color: C2}, {name: "Other direct paths", color: TKC.axis}]);
legend($("lg-alt"), [{name: "Satellite", color: C0}, {name: "Rocket", color: C2}]);
legend($("lg-raan"), [{name: "Osculating", color: C0}, {name: "J2 theory", color: TKC.ink2, dash: true}]);


// Playback seeks reconstruct the same integrator state, including the pending
// burn queue, rotating Earth and history. Cached plans hold no live state.
function recenter(){
  $('view').value=view='inertial'; inCloseup=false; camera.up.copy(YV); overview();
}
function seek(x){
  if(x<t)reset(true);
  advance(x-t);
  lastPanel=-Infinity;
}
function describeOrbit(time,event){
  if(rk.landed)return {name:'Rocket impact',why:'The impact marker rotates with Earth. The satellite continues in orbit.'};
  if(!plan || !event || time-event.t<5 || rk.thr)return;
  if(rk.phase===0)return {name:'Rocket attached',why:'The rocket travels with the satellite until the spring releases it.'};
  if(!rk.burnN)return {name:'Coasting after separation',why:'The gap is widening as the rocket drifts clear of the satellite before ignition.'};
  if(rk.circular)return {name:'Low orbit',why:'The second burn is over. Atmospheric drag gradually removes orbital energy.'};
  if(!rk.crossed)return {name:'Descending without thrust',why:plan.kind==='direct'?
    'The rocket follows the direct path into the atmosphere. The satellite stays in orbit.':
    'The rocket is falling toward the low point of the transfer orbit, where it will fire again.'};
  if(time>TIGN+plan.tPeakG)return {name:'Slowing in the atmosphere',why:'Peak deceleration has passed. The rocket continues down toward the surface.'};
}
const deck=mission({time:()=>t,seek,advance,cameraReset:recenter,rate:60,
  live:true,describe:describeOrbit});
const display=flightScene({scene,camera,renderer,controls,host,radius:R,deck,expand:o=>{
  $('view').value=view=o.satellite?'close-s':'close-r';inCloseup=false;
}});
const xyzAt=q=>e2t(q[0],q[1],q[2]);
const velAt=q=>e2t(q[3],q[4],q[5],1).normalize();
function trajectory(){
  const initial=s, lines=[];
  function event(at,name,why,body,options={}){
    lines.push({t:at,name,why,point:xyzAt(body),height:hEll(K,body)/1e3,color:at?C2:C0,...options});
  }
  event(0,'Satellite in orbit',plan?'The satellite carries a small rocket. It will keep orbiting after releasing the rocket.':'The satellite continues in orbit. No descent is available at this altitude.',initial,{slow:0,stage:'Attached',coast:true});
  $('replay').disabled=!plan;
  if(plan){
    const first=plan.samples[0][1], end=plan.samples.at(-1)[1];
    const transfer=plan.kind==='hohmann';
    const duration=transfer?plan.dur1:plan.dur;
    event(TREL,'Separation','A spring pushes the rocket away. It coasts for '+D.rocket.coast+' seconds before ignition.',
      propagate(K,initial,TREL,HMAX),{lead:4,tail:D.rocket.coast+duration+3,slow:D.rocket.coast,stage:'Drift',coast:true});
    event(TIGN,transfer?'Retrograde burn':'Descent burn',transfer?
      'Thrust opposite the direction of travel lowers the far side of the orbit.':
      'One burn puts the rocket on a descending path through '+D.target+' km.',
      first,{slow:duration,tail:duration+3,stage:transfer?'Burn 1':'Burn'});
    event(TIGN+duration,'Engine cutoff','The rocket coasts along the new trajectory. The satellite stays in its original orbit.',plan.samples[1][1],{stage:'Descent',coast:true});
    if(transfer){
      event(TIGN+plan.T,'Circularization','At the low point a second burn lowers the high point to enter a nearly circular orbit.',
        plan.samples.at(-2)[1],{slow:plan.dur2,tail:plan.dur2+4,stage:'Burn 2'});
      event(TIGN+plan.T+plan.dur2,'Low orbit','The second burn is over. Atmospheric drag gradually removes orbital energy.',end,{coast:true});
    }else{
      const nearest=dt=>plan.samples.reduce((a,b)=>Math.abs(a[0]-dt)<Math.abs(b[0]-dt)?a:b)[1];
      event(TIGN+plan.T,'Through '+D.target+' km','The rocket passes the target height without a second burn. Its descent continues.',nearest(plan.T),{stage:'Falling',coast:true});
      const entry=plan.samples.findIndex(([dt,q])=>dt>=plan.T&&hEll(KR,q)<=1e5);
      if(entry>0){
        const [u,q]=plan.samples[entry-1],[v,b]=plan.samples[entry];
        const frac=(hEll(KR,q)-1e5)/(hEll(KR,q)-hEll(KR,b));
        event(TIGN+u+frac*(v-u),'Reentry','Below 100 km the air thickens quickly. Drag and heating build as the rocket loses speed.',
          q.map((x,i)=>x+frac*(b[i]-x)));
      }
      event(TIGN+plan.tPeakG,'Peak deceleration','Drag reaches an estimated '+fmt(plan.gMax,1)+' g. The model omits breakup and ablation.',nearest(plan.tPeakG));
      event(TIGN+plan.tImpact,'Impact','The rocket reaches the surface. Its marker now rotates with Earth while the satellite continues in orbit.',end,{stage:'On the ground',coast:true});
    }
    // Coast from the same pre-burn state with the engine off for comparison.
    let q=first; const pts=[xyzAt(q)];
    for(let i=0;i<320;i++){
      const leg=fly(KR,q,P0/320);q=leg.s;pts.push(xyzAt(q));if(leg.landed)break;
    }
    fill(before,pts,ZERO); distances(before);
    fill(plan3,plan.path3,ZERO);distances(plan3);
  }
  deck.configure(lines,Math.max(P0,lines.at(-1).t+30));
  comparePaths();
}
function comparePaths(){
  const metric=$('metric').value, box=$('comparison');box.replaceChildren();
  const max=Math.max(1,...paths.filter(p=>!p.nogo).map(p=>p[metric]||0));
  paths.forEach((p,i)=>{
    const button=document.createElement('button'), label=document.createElement('span'), bar=document.createElement('i');
    button.disabled=!!p.nogo;button.classList.toggle('sel',p===plan);
    label.textContent=p.kind==='hohmann'?'Hohmann':timecode(p.T).slice(2);
    bar.style.width=(p.nogo?0:100*(p[metric]||0)/max)+'%';
    const value=p.nogo?'Over tank':metric==='T'?fmt(p.T/60,1)+' min':metric==='mp'?fmt(p.mp,1)+' kg':
      p.gMax==null?'—':fmt(p.gMax,1)+' g';
    button.title=p.label;button.append(label,bar,value);button.onclick=()=>selectPath(i);
    box.append(button);
  });
}
function flightChart(){
  const cv=$('flightPath'),[c,w,h]=setup(cv);
  if(!plan||!w)return;
  const maxT=plan.heights.at(-1)[0], [,maxH,stepH]=axisRange(0,Math.max(alt,...plan.heights.map(a=>a[1]))*1.02);
  const X=u=>38+(w-52)*u/maxT,Y=y=>h-22-(h-30)*y/maxH;
  c.fillStyle=TKC.ink2;c.textAlign='right';
  for(let v=0;v<=maxH*1.001;v+=stepH){yTick(c,38,w-52,Y(v));c.fillText(v.toFixed(0),34,Y(v)+4);}
  c.textAlign='center';
  const stepT=[60,120,300,600,1200,1800].find(x=>maxT/x<=6)??3600;
  for(let u=0;u<=maxT;u+=stepT)c.fillText((u/60).toFixed(0)+(u+stepT>maxT?' min':''),X(u),h-4);
  c.strokeStyle=C2;c.lineWidth=2;c.beginPath();c.moveTo(X(0),Y(alt));
  for(const [u,y] of plan.heights)c.lineTo(X(u),Y(y));
  c.stroke();
  for(const e of deck.events){
    c.fillStyle=e===deck.highlight()?TKC.ink:e.color;c.beginPath();c.arc(X(e.t),Y(e.height),e===deck.highlight()?5:3,0,7);c.fill();
  }
  const cursor=X(Math.min(t,maxT));
  c.strokeStyle=TKC.ink;c.lineWidth=1;c.beginPath();c.moveTo(cursor,8);c.lineTo(cursor,h-22);c.stroke();
  const read=ev=>Math.max(0,Math.min(maxT,(ev.offsetX-38)*maxT/(w-52)));
  cv.onclick=ev=>{
    const e=deck.events.find(e=>Math.hypot(X(e.t)-ev.offsetX,Y(e.height)-ev.offsetY)<8);
    if(e)deck.jump(e);else deck.go(read(ev));
  };
  cv.onpointermove=ev=>{$('readout').textContent=timecode(read(ev))+' · Select to seek';};
  cv.onpointerleave=()=>{$('readout').textContent='';};
}

function selectPath(i){
  if(!paths[i]||paths[i].nogo)return;
  pi=i;reset();lastPanel=-Infinity;
}
$('metric').onchange=comparePaths;
$('path').onchange=e=>selectPath(+e.target.value);
$('paths').tBodies[0].onclick=e=>{
  const tr=e.target.closest('tr');if(tr)selectPath(+tr.dataset.i);
};
$('view').onchange=()=>{
  deck.moved(); const close=closeView(); view=$('view').value;inCloseup=false;
  if(close&&!closeView()) {camera.up.copy(YV);overview();}
};
$('replay').onclick=()=>{
  deck.setMode('clip');deck.jump(deck.events.find(e=>e.t===TREL),true);
};
const planeZ=new THREE.Vector3(0,0,1);
function overlays(pts,sv,p,rp){
  const show=checked('future'), compare=checked('compareBurn')&&!!plan&&show;
  ahead.visible=show;past.visible=rpath.visible=checked('trails');
  ground.visible=checked('groundTrack');
  nadir.visible=sub.visible=checked('projection');
  foot.visible=checked('projection')&&!!rk.phase&&!rk.landed;
  if(foot.visible)fill(foot,[rp,rp.clone().setLength(R)]);
  before.visible=compare;
  plan3.visible=!!plan&&show;
  burns.visible=checked('markers');impact.visible=burns.visible&&(rk.landed||plan?.kind==='direct');
  equator.visible=plane.visible=checked('planes');
  if(plane.visible)plane.quaternion.setFromUnitVectors(planeZ,p.clone().cross(velAt(s)).normalize());
  horizon.visible=checked('terminator');
  if(horizon.visible){
    const norm=sv.clone().normalize(), u=norm.clone().cross(YV).normalize(),v=norm.clone().cross(u);
    fill(horizon,Array.from({length:241},(_,i)=>{
      const a=i*Math.PI/120;
      return u.clone().multiplyScalar(Math.cos(a)).addScaledVector(v,Math.sin(a)).multiplyScalar(R*1.003);
    }));
  }
  high.visible=low.visible=checked('apsides');
  let hi=pts[0],lo=pts[0];
  for(const a of pts){if(a.lengthSq()>hi.lengthSq())hi=a;if(a.lengthSq()<lo.lengthSq())lo=a;}
  high.position.copy(hi);low.position.copy(lo);
  $('extraKey').hidden=closeView()||!compare;
  if(!$('extraKey').firstChild){
    $('extraKey').innerHTML='<b style="color:#e5a84e">┄</b> No burn　<b style="color:var(--s2)">┄</b> Descent';
  }
  return ({tag,project,behind,arrow})=>{
    if(high.visible){
      for(const [x,name] of [[hi,'Apogee'],[lo,'Perigee']]){
        const a=project(x);
        if(!behind(x)&&Math.abs(1-a.x/host.clientWidth*2)<1&&Math.abs(1-a.y/host.clientHeight*2)<1)
          tag(name+' · '+fmt((x.length()-R)*1000,0)+' km',a.x,a.y+(a.y<host.clientHeight/2?17:-17),C0);
      }
    }
    if(checked('axes')){
      arrow(p,velAt(s),'Prograde','#73dcff',115);
      arrow(p,velAt(s).negate(),'Retrograde','#ffbd6b',100);
      arrow(p,p,'Radial','#b6ed94',85);
    }
  };
}
let lastPanel = -Infinity;
function frame(now,dtr) {
  const th1 = theta(t);
  deck.tick(dtr,rk.burnN>0&&!rk.thr&&!rk.crossed);
  const th = theta(t), jd = JD0 + t / 86400;
  earth.rotation.y = th;
  const sd = sunDir(jd), sv = e2t(sd[0], sd[1], sd[2], 1);
  sun.position.copy(sv).multiplyScalar(50); world.sun.copy(sv);
  const p = e2t(s[0], s[1], s[2]), ru = p.clone().normalize();
  // the rocket: under the satellite until separation, then its own state
  const rp = rk.phase > 0 ? e2t(rk.s[0], rk.s[1], rk.s[2]) : p.clone().addScaledVector(ru, -D.rocket.sep_offset * SC);

  if(deck.auto){
    const prior=view;
    const releasing=plan&&t>=TREL-4.1&&t<=TIGN+(plan.dur1??plan.dur)+3;
    const second=plan?.kind==='hohmann'&&Math.abs(t-TIGN-plan.T)<=plan.dur2+4;
    view=releasing&&t<TREL+2?'close-s':(releasing||second)?'close-r':
      rk.phase&&rk.crossed&&!rk.landed&&!rk.circular?'rocket':'inertial';
    if(prior!==view){
      if(!closeView()){camera.up.copy(YV);overview();}
      inCloseup=false;
    }
    $('view').value=view;
  }
  if(rk.landed && (view==='close-r'||view==='rocket'))recenter();
  satM.position.copy(p); orientSat(s);
  const q = p.clone().setLength(R * 1.003);
  sub.position.copy(q); fill(nadir, [p, q]);
  const f0 = ifine.length ? ifine[0].t : Infinity;
  fill(past, itr.filter(o => o.t < f0).map(o => o.p).concat(ifine.map(o => o.p), [p]));
  fill(ground, gtr.map(o => o.p), ZERO);
  const P = elements(K, s).period, n = 200, pts = [];
  let sp = s; pts.push(p);
  for (let k = 0; k < n; k++) { sp = propagate(K, sp, P / n, 30); pts.push(e2t(sp[0], sp[1], sp[2])); }
  fill(ahead, pts); distances(ahead);
  rkM.g.position.copy(rp);
  rkM.g.visible = !rk.landed;
  if (rk.thr) rk.dir = rk.thr.dir; else if (rk.burnN === 0) rk.dir = plannedDir();
  if (rk.dir) rkM.g.quaternion.setFromUnitVectors(YV, dirT(rk.dir));
  rkM.plume.visible = !!rk.thr;
  if (rk.thr) rkM.plume.scale.set(1 + 0.08 * Math.sin(t * 70), .98 + .12 * Math.sin(t * 55), 1 + 0.08 * Math.cos(t * 50));
  if (now - lastPanel > 200) {
    lastPanel = now;
    const g = geodetic(K, s, th), el = elements(K, s);
    const rs = s[0] * sd[0] + s[1] * sd[1] + s[2] * sd[2];
    const perp = Math.hypot(s[0] - rs * sd[0], s[1] - rs * sd[1], s[2] - rs * sd[2]);
    const lit = rs > 0 || perp > K.re;
    light=lit;
    panel(g, el, lit); charts();
  }

  const satellite={mesh:satM,length:10.2,satellite:true,velocity:velAt(s),color:C0,
    name:'Satellite · '+(light?'Sunlit':'Eclipse'),caption:'Satellite'};
  // Look across the orbit from below the solar panels. The rocket's roll
  // alone can't tell us which side of the attached pair is unobstructed.
  const rocketVelocity=velAt(rk.s||s), radial=rp.clone().normalize();
  const rocket={mesh:rkM.g,length:D.rocket.length,velocity:rocketVelocity,color:C2,
    portraitOffset:radial.clone().cross(rocketVelocity).normalize().addScaledVector(radial,-.65),
    name:'Rocket · '+(rk.thr?'Firing':rk.phase?(rk.crossed?'Low altitude':'Coasting'):'Attached'),
    caption:'Rocket',thrust:rk.thr?dirT(rk.thr.dir):null};
  const subject=(view==='close-r'||view==='rocket'||(view!=='close-s'&&view!=='follow'&&rk.phase&&!rk.landed))?rocket:satellite;
  if(closeView()){
    controls.minDistance=1e-6;
    display.followCloseup(subject,!inCloseup);
    ANCH.copy(subject.mesh.position);inCloseup=true;
  }else{
    if(inCloseup){inCloseup=false;camera.up.copy(YV);overview();}
    ANCH.set(0,0,0);
    if(view==='fixed')camera.position.applyAxisAngle(YV,th-th1);
    if(view==='follow'||view==='rocket'){
      const f=subject.mesh.position;
      camera.position.copy(f).setLength(deck.auto?f.length()*1.7:Math.max(camera.position.length(),f.length()*1.1));
    }
  }
  if(rk.phase)fill(rpath,rk.landed?rtr:rtr.concat([rp]));
  fill(burns,burnPts);
  controls.update();
  const extra=overlays(pts,sv,p,rp);
  const title=$('view').querySelector('[value="'+view+'"]').textContent;
  display.draw(rk.landed?[satellite]:[satellite,rocket],subject,deck.events.map(e=>[e,e.point]),title,closeView(),extra);
}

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
matchPreset(); reset(); display.animate(frame);
