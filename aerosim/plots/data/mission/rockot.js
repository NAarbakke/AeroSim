// Body coordinates in metres, +Y along the stack.
function rockotModel(M) {
  const paint = (c, extra = {}) => new THREE.MeshStandardMaterial({color: c, roughness: 0.55, metalness: 0.15, ...extra});
  const matBody = paint(0x6c7560), matDark = paint(0x3f463a), matFair = paint(0xeef0f2, {roughness: 0.4}),
    matBand = paint(0x2b4a86), matNoz = paint(0x2a2622, {metalness: 0.7, roughness: 0.35}),
    matBreeze = paint(0xb9bec4, {metalness: 0.5}), matGold = paint(0xc8a24a, {metalness: 0.8, roughness: 0.3});
  const cyl = (r0, r1, h, mat, y, seg = 48) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(r1, r0, h, seg, 1, false), mat); m.position.y = y + h / 2; return m; };
  function bell(re, rt, len, mat) {          // nozzle bell, throat at the top
    const pts = []; for (let k = 0; k <= 16; k++) { const f = k / 16; pts.push(new THREE.Vector2(rt + (re - rt) * Math.pow(f, 0.6), len * (1 - f))); }
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 32), mat);
  }
  function groupAt(y) { const g = new THREE.Group(); g.position.y = y; return g; }
  const R = M.d / 2, RF = M.fairing_d / 2;
  const parts = {};
  // stage 1: four nozzles under an aft skirt
  parts.s1 = groupAt(0);
  parts.s1.add(cyl(R * 1.03, R, 1.2, matDark, M.nozzle1), cyl(R, R, M.s1 - 1.2, matBody, M.nozzle1 + 1.2));
  for (let k = 0; k < 4; k++) { const a = k * Math.PI / 2 + Math.PI / 4, b = bell(M.nozzle1_re, M.nozzle1_re * 0.42, M.nozzle1, matNoz);
    b.position.set(Math.cos(a) * R * 0.48, 0, Math.sin(a) * R * 0.48); parts.s1.add(b); }
  const duct = new THREE.Mesh(new THREE.BoxGeometry(0.18, M.s1 - 1.6, 0.22), matDark);   // cable duct
  duct.position.set(R + 0.06, M.nozzle1 + M.s1 / 2 + 0.2, 0); parts.s1.add(duct);
  // interstage (goes with stage 1) and stage 2 with its nozzle inside the interstage
  const yS2 = M.nozzle1 + M.s1;
  parts.s1.add(cyl(R, R, M.inter, matDark, yS2));
  parts.s2 = groupAt(yS2 + M.inter);
  parts.s2.add(cyl(R, R, M.s2, matBody, 0), cyl(R, RF, M.trans, matDark, M.s2));   // transition stays with stage 2
  const n2 = bell(M.nozzle2_re, M.nozzle2_re * 0.35, M.inter * 0.95, matNoz); n2.position.y = -M.inter * 0.95; parts.s2.add(n2);
  // upper composite: transition, Breeze-KM and payload under the fairing
  parts.up = groupAt(yS2 + M.inter + M.s2 + M.trans);
  parts.breeze = new THREE.Group();
  parts.breeze.add(cyl(RF * 0.92, RF * 0.92, M.breeze, matBreeze, 0.1));
  const n3 = bell(M.nozzle3_re, 0.12, 0.9, matNoz); n3.position.y = 0.1 - 0.9; parts.breeze.add(n3);
  const payload = new THREE.Mesh(new THREE.BoxGeometry(1.5, 2.0, 1.5), matGold); payload.position.y = M.breeze + 1.3;
  const panel = new THREE.Mesh(new THREE.BoxGeometry(0.05, 1.7, 1.2), paint(0x1b2a55, {metalness: 0.3}));
  panel.position.set(0.8, payload.position.y, 0); parts.breeze.add(payload, panel);
  parts.up.add(parts.breeze);
  // fairing: two halves, cylinder + tangent ogive
  const ogive = []; const Ln = M.nose, rho_ = (RF * RF + Ln * Ln) / (2 * RF);
  for (let k = 0; k <= 24; k++) { const yy = Ln * k / 24; ogive.push(new THREE.Vector2(Math.max(Math.sqrt(rho_ * rho_ - yy * yy) + RF - rho_, 0.001), yy)); }
  const fprof = [new THREE.Vector2(RF, 0), new THREE.Vector2(RF, M.fairing - Ln), ...ogive.map(v => new THREE.Vector2(v.x, v.y + M.fairing - Ln))];
  parts.fair = [];
  for (const s of [0, 1]) {
    const half = new THREE.Group();
    const g = new THREE.LatheGeometry(fprof, 40, s * Math.PI, Math.PI);
    half.add(new THREE.Mesh(g, matFair));
    const band = new THREE.Mesh(new THREE.CylinderGeometry(RF * 1.002, RF * 1.002, 0.35, 40, 1, true, s * Math.PI, Math.PI), matBand);
    band.position.y = 0.9; half.add(band);
    parts.up.add(half); parts.fair.push(half);
  }
  const L_TOT = yS2 + M.inter + M.s2 + M.trans + M.fairing;
  const stack = new THREE.Group(); stack.add(parts.s1, parts.s2, parts.up);
  // plume: bright core + an outer envelope that balloons as the ambient pressure falls
  const plumeMat = (c, o) => new THREE.MeshBasicMaterial({color: c, transparent: true, opacity: o, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide});
  function plume(r, len) { const g = new THREE.Group();
    const core = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.95, r * 0.15, len, 24, 1, true), plumeMat(0xff9a3c, 0.55)); core.position.y = -len / 2;
    const env = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 2.0, len * 1.8, 24, 1, true), plumeMat(0xd8502a, 0.14));
    env.geometry.translate(0, -len * 0.9, 0);                 // top at the nozzle exit, so scaling widens downstream
    g.add(core, env); g.core = core; g.env = env; return g; }
  const pl1 = plume(R * 0.9, 18); pl1.position.y = 0; parts.s1.add(pl1);
  const pl2 = plume(M.nozzle2_re, 10); pl2.position.y = -M.inter * 0.95; parts.s2.add(pl2);
  const pl3 = plume(M.nozzle3_re, 5); pl3.position.y = 0.1 - 0.9; parts.breeze.add(pl3);
  return {R, yS2, parts, stack, L_TOT, paint, pl1, pl2, pl3};
}
