// Earth for the mission viewers: filled land from the packed 1:50m coastline, a sharp ground
// patch around a launch site, and an atmosphere that thins with altitude. Scene unit: 1000 km.
const DEG = Math.PI / 180;
function geoPoint(lat, lon, r) {
  return new THREE.Vector3(r * Math.cos(lat * DEG) * Math.cos(lon * DEG),
    r * Math.sin(lat * DEG), -r * Math.cos(lat * DEG) * Math.sin(lon * DEG));
}
function earthPalette(theme) {
  if (theme.name === 'carbon') return {ocean:'#0c0d0f', land:'#26282b', coast:0x9a9da2, sky:0x8fa3bd, glow:.5, rim:0x7d8896};
  if (theme.dark) return {ocean:'#0e2a45', land:'#33513f', coast:0xa9c6b4, sky:0x5aa2f2, glow:.8, rim:0x6fb1ff};
  return {ocean:'#d5e2ec', land:'#f3efe3', coast:0x5c6a70, sky:0x9cc4ea, glow:.75, rim:0xffffff};
}
function globe({radius, coast, theme, sunlit = false}) {
  const colors = earthPalette(theme), group = new THREE.Group();
  const lines = coast.lines.map(p => {
    const out = []; let x = 0, y = 0;
    for (let i = 0; i < p.length; i += 2) { x += p[i]; y += p[i + 1]; out.push([x / coast.scale, y / coast.scale]); }
    return out;
  });

  // Coastlines that end at the antimeridian or at each other are stitched into closed rings.
  const near = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]) < .02;
  const rings = lines.filter(l => near(l[0], l.at(-1))), open = lines.filter(l => !near(l[0], l.at(-1)));
  while (open.length) {
    let ring = open.shift();
    for (let i = 0; i < open.length; i++) {
      const o = open[i];
      if (near(ring.at(-1), o[0])) ring = ring.concat(o.slice(1));
      else if (near(ring.at(-1), o.at(-1))) ring = ring.concat(o.slice(0, -1).reverse());
      else if (near(ring[0], o.at(-1))) ring = o.concat(ring.slice(1));
      else if (near(ring[0], o[0])) ring = o.slice().reverse().concat(ring.slice(1));
      else continue;
      open.splice(i, 1); i = -1;
    }
    if (Math.abs(ring[0][0] - ring.at(-1)[0]) > 350)          // Antarctica wraps around the pole
      ring = ring.concat([[ring.at(-1)[0], -90], [ring[0][0], -90]]);
    rings.push(ring);
  }

  function paintLand(ctx, w, h, place, flip = false) {
    ctx.fillStyle = colors.ocean; ctx.fillRect(0, 0, w, h);
    ctx.beginPath();
    if (flip) ctx.rect(-1e6, -1e6, 2e6, 2e6);
    for (const ring of rings) {
      ring.forEach(([lon, lat], i) => { const [x, y] = place(lon, lat); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
      ctx.closePath();
    }
    ctx.fillStyle = colors.land; ctx.fill('evenodd');
  }
  function texture(cv) {
    const t = new THREE.CanvasTexture(cv);
    t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
    return t;
  }
  const makeCanvas = (w, h) => { const cv = document.createElement('canvas'); cv.width = w; cv.height = h; return cv; };
  const world = makeCanvas(4096, 2048), worldCtx = world.getContext('2d');
  const flat = (lon, lat) => [(lon + 180) / 360 * 4096, (90 - lat) / 180 * 2048];
  paintLand(worldCtx, 4096, 2048, flat);
  // The ground fades into haze where the line of sight grazes it.
  const haze = {tint: {value: new THREE.Color(colors.rim)}, sun: {value: new THREE.Vector3()}};
  const ground = map => {
    const m = new THREE.MeshPhongMaterial({map, shininess: 5, specular: 0x101820});
    m.onBeforeCompile = shader => {
      shader.uniforms.hazeTint = haze.tint; shader.uniforms.hazeSun = haze.sun;
      shader.fragmentShader = 'uniform vec3 hazeTint,hazeSun;\n' + shader.fragmentShader.replace('#include <opaque_fragment>',
        `vec3 hn=normalize(vNormal);
        float hd=dot(hazeSun,hazeSun)>0.?smoothstep(-.25,.35,dot(hn,normalize((viewMatrix*vec4(hazeSun,0.)).xyz))):1.;
        outgoingLight=mix(outgoingLight,hazeTint,.6*hd*pow(1.-abs(dot(hn,normalize(vViewPosition))),9.));
        #include <opaque_fragment>`);
    };
    return m;
  };
  // The faceted sphere sits 500 m low, so the exact launch-site patch always covers it.
  group.add(new THREE.Mesh(new THREE.SphereGeometry(radius - .0005, 384, 192), ground(texture(world))));

  function segments(paths, r, color, opacity) {
    const p = [];
    for (const path of paths) for (let i = 1; i < path.length; i++) {
      const a = geoPoint(path[i - 1][1], path[i - 1][0], r), b = geoPoint(path[i][1], path[i][0], r);
      p.push(a.x, a.y, a.z, b.x, b.y, b.z);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
    return new THREE.LineSegments(g, new THREE.LineBasicMaterial({color, transparent: true, opacity}));
  }
  group.add(segments(lines, radius + .0003, colors.coast, theme.dark ? .55 : .8));
  const grid = [];
  for (let la = -60; la <= 60; la += 30) grid.push(Array.from({length: 121}, (_, i) => [3 * i - 180, la]));
  for (let lo = -180; lo < 180; lo += 30) grid.push(Array.from({length: 61}, (_, i) => [lo, 3 * i - 90]));
  group.add(segments(grid, radius + .0004, theme.dark ? 0xbfd0e0 : 0x40505a, .1));

  // Sky behind everything: each pixel glows by how low its line of sight passes over the ground.
  const sky = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false,
    uniforms: {page: {value: new THREE.Color(theme.page)}, sky: {value: new THREE.Color(colors.sky)},
      R: {value: radius}, glow: {value: colors.glow}, sun: haze.sun},
    vertexShader: `varying vec3 vDir; varying vec3 vEye;
      void main(){ vec4 p=inverse(projectionMatrix)*vec4(position.xy,1.,1.);
        vDir=transpose(mat3(viewMatrix))*(p.xyz/p.w); vEye=cameraPosition/length(modelMatrix[0].xyz);
        gl_Position=vec4(position.xy,1.,1.); }`,
    fragmentShader: `uniform vec3 page,sky,sun; uniform float R,glow; varying vec3 vDir; varying vec3 vEye;
      void main(){ vec3 d=normalize(vDir), q=vEye+d*max(0.,-dot(vEye,d));
        float h=max(0.,length(q)-R), day=dot(sun,sun)>0.?smoothstep(-.25,.35,dot(normalize(q),sun)):1.;
        float a=glow*day*(.45*exp(-h/.009)+.55*exp(-h/.045));
        gl_FragColor=vec4(mix(page,sky,a),1.);
        #include <colorspace_fragment>
      }`}));
  sky.frustumCulled = false; sky.renderOrder = -10; group.add(sky);
  // Ground around a launch site, drawn relative to the site so it stays exact at pad scale.
  function patch(lat, lon, height = 0, reach = 1.7) {
    const up = geoPoint(lat, lon, 1), east = new THREE.Vector3(-Math.sin(lon * DEG), 0, -Math.cos(lon * DEG));
    const north = new THREE.Vector3().crossVectors(up, east), size = 4096, cv = makeCanvas(size, size);
    const place = (lo, la) => {
      const p = geoPoint(la, lo, 1), x = p.dot(east), y = p.dot(north);
      const k = Math.acos(Math.max(-1, Math.min(1, p.dot(up)))) * radius / reach / (Math.hypot(x, y) || 1);
      return [(1 + k * x) * size / 2, (1 - k * y) * size / 2];
    };
    // Projected about the site, land that holds the antipode fills inside out.
    const far = flat(((lon + 360) % 360) - 180, -lat);
    paintLand(cv.getContext('2d'), size, size, place, worldCtx.isPointInPath(far[0], far[1], 'evenodd'));
    const N = 72, S = 128, pos = [], normal = [], uv = [], index = [];
    for (let i = 0; i <= N; i++) {
      const r = i ? 2e-5 * (reach / 2e-5) ** ((i - 1) / (N - 1)) : 0, a = r / radius;
      const lift = height * Math.exp(-((r / .06) ** 2));
      for (let j = 0; j <= S; j++) {
        const b = j / S * 2 * Math.PI, dir = east.clone().multiplyScalar(Math.sin(b)).addScaledVector(north, Math.cos(b));
        const n = up.clone().multiplyScalar(Math.cos(a)).addScaledVector(dir, Math.sin(a));
        const p = dir.multiplyScalar(radius * Math.sin(a)).addScaledVector(up, -2 * radius * Math.sin(a / 2) ** 2).addScaledVector(n, lift);
        pos.push(p.x, p.y, p.z); normal.push(n.x, n.y, n.z);
        uv.push(.5 + .5 * r / reach * Math.sin(b), .5 + .5 * r / reach * Math.cos(b));
        if (i && j) { const k = i * (S + 1) + j; index.push(k, k - 1, k - S - 2, k, k - S - 2, k - S - 1); }
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(normal, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(index);
    const material = ground(texture(cv)); material.side = THREE.DoubleSide;
    // Only shown close up, where it is magnified: mipmaps would just slow the first frame.
    material.map.generateMipmaps = false; material.map.minFilter = THREE.LinearFilter;
    const mesh = new THREE.Mesh(g, material);
    mesh.position.copy(up).multiplyScalar(radius);
    group.add(mesh);
    return {up, mesh, remove() { group.remove(mesh); g.dispose(); material.map.dispose(); material.dispose(); }};
  }
  return {group, patch, colors, sun: haze.sun.value, sky};
}
