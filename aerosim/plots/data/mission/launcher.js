// Launch vehicles for the ascent viewer, in metres with the nose along +Y. Every model offers
// the same parts: stages (lowest first, the last one carries the payload), fairing halves and
// plumes, so staging is animated in one place whatever the rocket.
function launcher(spec, rockot) {
  if (!spec) {
    const m = rockotModel(rockot), {parts} = m, top = parts.up.position.y;
    return {stack: m.stack, length: m.L_TOT, fairing: parts.fair, payloadTop: top + rockot.breeze + 2.35,
      stages: [{group: parts.s1, plume: m.pl1, bottom: 0}, {group: parts.s2, plume: m.pl2, bottom: m.yS2 - .4},
               {group: parts.breeze, plume: m.pl3, bottom: top - .8}]};
  }
  const paint = (color, o = {}) => new THREE.MeshStandardMaterial({color, roughness: .55, metalness: .12, ...o});
  const body = paint(spec.body), dark = paint(spec.dark), band = paint(spec.band), white = paint(0xeef0f2, {roughness: .4});
  const metal = paint(0x2a2622, {metalness: .7, roughness: .35}), silver = paint(0xb9bec4, {metalness: .5});
  const gold = paint(0xc8a24a, {metalness: .8, roughness: .3}), stack = new THREE.Group(), stages = [];
  const tube = (r0, r1, h, mat, y) => {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(r1, r0, h, 48), mat); m.position.y = y + h / 2; return m;
  };
  const bell = (re, len) => new THREE.Mesh(new THREE.LatheGeometry(Array.from({length: 17}, (_, k) =>
    new THREE.Vector2(re * (.4 + .6 * (k / 16) ** .6), len * (1 - k / 16))), 32), metal);
  const flame = (color, opacity) => new THREE.MeshBasicMaterial({color, transparent: true, opacity, depthWrite: false,
    blending: THREE.AdditiveBlending, side: THREE.DoubleSide});
  function plume(r, len) {
    const g = new THREE.Group();
    const core = new THREE.Mesh(new THREE.CylinderGeometry(r * .95, r * .15, len, 24, 1, true), flame(0xff9a3c, .55));
    const envelope = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 2, len * 1.8, 24, 1, true), flame(0xd8502a, .14));
    core.position.y = -len / 2; envelope.position.y = -len * .9; g.add(core, envelope); return g;
  }
  let y = 0;
  spec.stages.forEach((s, i) => {
    const g = new THREE.Group(), r = s.d / 2, above = (spec.stages[i + 1] || spec.fairing).d / 2;
    const noz = Math.min(1.1, s.re * 2.2), joint = Math.min(1, s.l * .12), start = i ? 0 : noz;
    g.position.y = y;
    // Upper-stage nozzles sit inside the interstage below them.
    g.add(tube(r, r, s.l - start - joint, body, start), tube(r, above, joint, dark, s.l - joint));
    g.add(tube(r * 1.004, r * 1.004, .3, band, s.l - joint - .5));
    if (!i) g.add(tube(r * 1.03, r, Math.min(1.2, s.l * .1), dark, start));
    for (let k = 0; k < s.n; k++) {
      const b = bell(s.re, noz), a = k * Math.PI / 2 + Math.PI / 4;
      b.position.set(s.n > 1 ? Math.cos(a) * r * .48 : 0, i ? -noz : 0, s.n > 1 ? Math.sin(a) * r * .48 : 0); g.add(b);
    }
    const fire = plume(s.n > 1 ? r * .85 : s.re, Math.max(6, s.l * (i ? 1.4 : .9)));
    fire.position.y = i ? -noz : 0; g.add(fire); stack.add(g);
    stages.push({group: g, plume: fire, bottom: y - (i ? noz : 0)});
    y += s.l;
  });
  const u = spec.upper, last = new THREE.Group(), payload = Math.min(2, spec.fairing.l - u.l - 1.2), w = Math.min(1.5, spec.fairing.d * .5);
  last.position.y = y; last.add(tube(u.d / 2, u.d / 2, u.l, silver, .1));
  const sat = new THREE.Mesh(new THREE.BoxGeometry(w, payload, w), gold); sat.position.y = u.l + .3 + payload / 2; last.add(sat);
  const panel = new THREE.Mesh(new THREE.BoxGeometry(.05, payload * .85, w * .8), paint(0x1b2a55, {metalness: .3}));
  panel.position.set(w / 2 + .04, sat.position.y, 0); last.add(panel);
  const b = bell(u.re, .7), fire = plume(u.re, 4.5); b.position.y = fire.position.y = -.6; last.add(b, fire); stack.add(last);
  stages.push({group: last, plume: fire, bottom: y - .6});
  const f = spec.fairing, rf = f.d / 2, rho = (rf * rf + f.nose * f.nose) / (2 * rf), profile = [new THREE.Vector2(rf, 0)];
  for (let k = 0; k <= 24; k++) {
    const h = f.nose * k / 24;
    profile.push(new THREE.Vector2(Math.max(Math.sqrt(rho * rho - h * h) + rf - rho, .001), f.l - f.nose + h));
  }
  const fairing = [0, 1].map(s => {
    const half = new THREE.Group(); half.position.y = y;
    half.add(new THREE.Mesh(new THREE.LatheGeometry(profile, 40, s * Math.PI, Math.PI), white));
    const stripe = new THREE.Mesh(new THREE.CylinderGeometry(rf * 1.003, rf * 1.003, .35, 40, 1, true, s * Math.PI, Math.PI), band);
    stripe.position.y = .8; half.add(stripe); stack.add(half); return half;
  });
  return {stack, stages, fairing, length: y + f.l, payloadTop: y + u.l + .3 + payload};
}
