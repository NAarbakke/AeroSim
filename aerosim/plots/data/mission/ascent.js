const D = JSON.parse(document.getElementById("data").textContent), TK = window.AEROSIM_THEME || D.theme;
if (window.AEROSIM_THEME) D.dark = !!TK.dark;
const R = 6.371, KM = 1e-3;                       // scene unit = 1000 km
let V = null, M = [], tEnd = 1, t = 0;       // the selected vehicle and its models
const up = new THREE.Vector3(0,1,0), vec = a => new THREE.Vector3().fromArray(a);
const clamp = THREE.MathUtils.clamp;

// ---------- scene ----------
const host = document.getElementById("globe");
const renderer = new THREE.WebGLRenderer({antialias: true, logarithmicDepthBuffer:true});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
host.prepend(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(TK.page);
const camera = new THREE.PerspectiveCamera(40, 1, 1e-7, 200);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true; controls.minDistance = R * 1.02; controls.maxDistance = 60;
scene.add(new THREE.AmbientLight(0xffffff, D.dark ? 0.55 : 0.9));
const sun = new THREE.DirectionalLight(0xffffff, D.dark ? 1.3 : 0.8); camera.add(sun);
sun.position.set(-2, 3, 4); scene.add(camera,new THREE.HemisphereLight(0xfffaff,0x8097b0,1.1));
const earth = globe({radius: R, coast: D.coast, theme: TK}); scene.add(earth.group);
function find(a, x) { let lo = 0, hi = a.length - 1; if (x <= a[0]) return 0; if (x >= a[hi]) return hi - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (a[mid] <= x) lo = mid; else hi = mid; } return lo; }

// The pad: a slab and a mast beside the rocket, only visible in the first seconds.
const pad = new THREE.Group(); scene.add(pad);
{
  const slab = new THREE.Mesh(new THREE.CylinderGeometry(26,27,.6,48), new THREE.MeshStandardMaterial({color:0x7b8088,roughness:.9}));
  const steel = new THREE.MeshStandardMaterial({color:0x9b4a3a,roughness:.7});
  const mast = new THREE.Mesh(new THREE.BoxGeometry(1.6,34,1.6), steel); mast.position.set(-7,17,-3);
  pad.add(slab, mast);
  for (const y of [10,20,30]) { const arm = new THREE.Mesh(new THREE.BoxGeometry(4.5,.5,.8), steel); arm.position.set(-4.2,y,-3); pad.add(arm); }
  pad.scale.setScalar(1e-6);
}

// ---------- the flight camera ----------
// One continuous side-on shot. It starts at the pad and widens with altitude and distance flown
// until the whole orbit fits. The rocket always travels to the right with the local vertical up,
// so height on screen is height above the ground. Dragging turns this view without letting go.
const look = {yaw: 0, pitch: .16, zoom: 1};
const pointers = new Map();
function touched() { $('home').hidden = false; }
{
  const el = renderer.domElement, flying = () => $('view').value === 'follow';
  let spread = 0;
  const gap = () => { const [a, b] = [...pointers.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  el.addEventListener('pointerdown', e => {
    if (!flying()) return;
    pointers.set(e.pointerId, {x: e.clientX, y: e.clientY}); el.setPointerCapture(e.pointerId);
    if (pointers.size === 2) spread = gap();
  });
  el.addEventListener('pointermove', e => {
    const p = pointers.get(e.pointerId); if (!p || !flying()) return;
    const dx = e.clientX - p.x, dy = e.clientY - p.y; p.x = e.clientX; p.y = e.clientY;
    if (pointers.size === 2) { const g = gap(); look.zoom = clamp(look.zoom * spread / g, .1, 12); spread = g; }
    else { look.yaw -= dx * .006; look.pitch = clamp(look.pitch + dy * .005, .02, 1.45); }
    if (dx || dy) touched();
  });
  for (const name of ['pointerup', 'pointercancel']) el.addEventListener(name, e => pointers.delete(e.pointerId));
  el.addEventListener('wheel', e => {
    if (!flying()) return;
    e.preventDefault(); look.zoom = clamp(look.zoom * Math.exp(e.deltaY * .001), .1, 12); touched();
  }, {passive: false});
}
function frameAt(m, time) {           // local vertical, direction of travel, and the side we watch from
  const p = sample(m, time).p, vertical = p.clone().normalize();
  const ahead = sample(m, Math.min(tEnd, time + 90)).p.sub(sample(m, Math.max(0, time - 30)).p);
  ahead.addScaledVector(vertical, -ahead.dot(vertical)).normalize();
  return {p, vertical, ahead, side: new THREE.Vector3().crossVectors(ahead, vertical)};
}
let tall = 1;                         // height of the view, in scene units
function flightCamera(m) {
  const {p, vertical, ahead, side} = frameAt(m, t), body = m.body.length * 1e-6;
  const alt = p.length() - R - m.site, arc = m.s.arc * KM, aspect = Math.min(camera.aspect, 1.9);
  const need = Math.hypot(body * 2.1, alt * 2.3, arc * 1.7 / aspect), whole = 18.5 / Math.min(1, aspect);
  tall = whole * (1 - Math.exp(-need / whole));
  const target = p.clone().addScaledVector(ahead, -Math.min(arc * .3, tall * aspect * .2)).addScaledVector(vertical, -Math.min(alt, tall * .4) * .42);
  if (alt < body) target.addScaledVector(vertical, body * .5 * (1 - alt / body));
  target.multiplyScalar(1 - THREE.MathUtils.smoothstep(tall, 4, 13.5));
  const d = tall * look.zoom / (2 * Math.tan(camera.fov * Math.PI / 360));
  const flat = side.clone().multiplyScalar(Math.cos(look.yaw)).addScaledVector(ahead, Math.sin(look.yaw));
  tall *= look.zoom;
  camera.up.copy(vertical); controls.target.copy(target);
  camera.position.copy(target).addScaledVector(flat, d * Math.cos(look.pitch)).addScaledVector(vertical, d * Math.sin(look.pitch));
  camera.lookAt(target);
}

let lastView='', activeModel=null, expanded=null;
function aim(){                       // the free globe: oblique, so the path stands clear of the ground
  controls.minDistance=R*1.02; controls.target.set(0,0,0); camera.up.copy(up);
  const {vertical,side}=frameAt(M[0],Math.max(t,60));
  camera.position.copy(side).multiplyScalar(.75).addScaledVector(vertical,.66).setLength(R*3.4/Math.min(1,camera.aspect));
  controls.update();
}
function reset(){
  Object.assign(look,{yaw:0,pitch:.16,zoom:1});
  if($('view').value==='globe')aim();
  else{lastView='';expanded=null;$('view').value='follow';}
}
function describeAscent(time,event){
  if(time>=tEnd)return {name:'End of flight',why:'Compare the final orbit with the target.'};
  if(!event||time-event.t<5)return;
  const phases=[...new Set(M.map(m=>sample(m,time).ph))];
  const name=phases.map(phaseName).join(' / ');
  if(phases.length>1)return {name:'Models in different phases',why:M.map(m=>m.label+': '+phaseName(sample(m,time).ph)).join('  ·  ')};
  if(phases[0]==='final coast')return {name,why:'The engines are off. The low and high points show how close the orbit is to a circle.'};
  if(phases[0]==='coast')return {name,why:'The rocket climbs without thrust, trading speed for altitude before the next burn.'};
  if(name.includes('coast'))return {name,why:'The engine has cut off. The spent stage stays attached until separation.'};
  if(phases[0].includes('burn 2')&&sample(M[0],time).pe>100)return {name,why:'The upper stage is raising the low point of the orbit to make it circular.'};
  if(name.includes('burn'))return {name,why:'The upper stage builds sideways speed. This is what keeps the rocket from falling back.'};
  return {name,why:time<10?'Thrust is lifting the rocket clear of the pad.':'The rocket gains speed and tips over toward the horizon.'};
}
// A stage that fires only once has no "burn 2" to tell apart.
const once=name=>V.models[0].phases.some(p=>/burn 1$/.test(p))?name:name.replace(/ burn 2/,' burn');
const phaseName=ph=>({coast:'Coast','final coast':'Final coast'})[ph]||once(ph);
// "Breeze-KM burn 1" is just "Burn 1" where space is short
const brief=name=>name.replace(/^.* (burn \d)/,(_,b)=>b[0].toUpperCase()+b.slice(1));
const deck=mission({time:()=>t, seek:x=>{t=x;}, advance:dt=>{t+=dt;},
  cameraReset:()=>reset(),rate:30,ramp:true,describe:describeAscent});
$('directorRow').hidden=true;
const display=flightScene({scene,camera,renderer,controls,host,radius:R,deck,expand:o=>{
  expanded=o.model; $('view').value='vehicle'; lastView='';
}});
const profileRange=document.createElement('select');
profileRange.id='profileRange';
profileRange.setAttribute('aria-label','Side profile range');
profileRange.add(new Option('Auto range','auto'));
profileRange.add(new Option('Full flight','full'));
profileRange.hidden=true;
host.append(profileRange);

// ---------- models ----------
function build(m){
  const n=m.t.length;
  m.pos=new Float64Array(n*3);m.foot=new Float64Array(n*3);
  m.site=Math.max(0,m.alt[0]-.02)*KM;               // height of the launch site
  m.arc=[0];                                        // ground distance flown, never decreasing
  for(let i=1;i<n;i++)m.arc.push(m.arc[i-1]+R*1000*geoPoint(m.lat[i],m.lon[i],1).distanceTo(geoPoint(m.lat[i-1],m.lon[i-1],1)));
  m.body=launcher(D.shapes[V.key],D.model);
  m.mesh=new THREE.Group(); m.mesh.add(m.body.stack);m.mesh.scale.setScalar(1e-6);
  const at=name=>m.events.find(e=>e[0]===name)?.[1]??Infinity;
  m.body.stages.forEach((s,i)=>{
    s.leaves=i<m.body.stages.length-1?at(`Stage ${i+1} separation`):Infinity;
    s.rest=s.group.position.y;
    s.plume.userData.exhaust=true;
    if(!D.dark)s.plume.traverse(o=>{if(o.material){o.material.blending=THREE.NormalBlending;o.material.opacity=Math.min(1,o.material.opacity*1.5);}});
  });
  m.fair=at('Fairing jettison');
  m.fairRest=m.body.fairing.map(f=>f.position.y);
  scene.add(m.mesh);
}
function clear(){
  display.clear();
  for(const m of M){
    scene.remove(m.mesh);
    m.mesh.traverse(o=>{o.geometry?.dispose(); o.material?.dispose();});
  }
}
function place(){
  const ex=checked('exag')?5:1;
  for(const m of M)for(let i=0;i<m.t.length;i++){
    geoPoint(m.lat[i],m.lon[i],R+m.site+(m.alt[i]*KM-m.site)*ex).toArray(m.pos,3*i);
    geoPoint(m.lat[i],m.lon[i],R+.0006).toArray(m.foot,3*i);
  }
  for(const e of deck.events)e.point=sample(e.model,e.t).p;
}
function sample(m,time){
  const i=find(m.t,time),j=i+1, f=clamp((time-m.t[i])/(m.t[j]-m.t[i]||1),0,1);
  const p=vec(m.pos.slice(3*i,3*i+3)).lerp(vec(m.pos.slice(3*j,3*j+3)),f);
  const s={i,p,ph:m.phases[m.ph[j]],velocity:vec(m.velocity[i]).lerp(vec(m.velocity[j]),f).normalize()};
  if(!/coast/.test(s.ph)) s.thrust=vec(m.axis[i]).lerp(vec(m.axis[j]),f).normalize();
  for(const k of ['alt','v','q','g','m','dr','iv','pe','ap','inc','arc']) s[k]=THREE.MathUtils.lerp(m[k][i],m[k][j],f);
  return s;
}
function staged(m,i,spotlight){
  const {stages,fairing,stack,length,payloadTop}=m.body, s=m.s;
  const flying=stages.find(x=>t<x.leaves), top=t<m.fair?length:payloadTop, bottom=flying.bottom;
  stack.position.y=-(top+bottom)/2;
  stages.forEach((x,k)=>{
    const dt=Math.max(0,t-x.leaves), sign=k%2?-1:1;
    x.group.userData.detached=t>=x.leaves;
    x.group.visible=dt<5; x.group.position.y=x.rest-dt*(2+3*dt);
    x.group.rotation.z=sign*Math.min(.6,.05*dt*dt);
    x.plume.visible=!!s.thrust&&x===flying;
  });
  fairing.forEach((f,k)=>{
    const dt=Math.max(0,t-m.fair),sign=k?1:-1;
    f.userData.detached=t>=m.fair;
    f.visible=dt<5; f.position.set(sign*dt*2,m.fairRest[k]-.6*dt*dt,0);
    f.rotation.z=-sign*Math.min(.34*dt,2);
  });
  const axis=s.thrust||s.velocity, {vertical,side}=frameAt(m,t);
  // The flight data follow the base of the rocket, the model turns about its middle.
  m.mesh.position.copy(s.p).addScaledVector(axis,(top+bottom)/2*1e-6);
  m.mesh.quaternion.setFromUnitVectors(up,axis);
  const height=(s.alt<10?s.alt.toFixed(1):s.alt.toFixed(0))+' km';
  return {model:m,mesh:m.mesh,length:top-bottom,color:m.color,velocity:s.velocity,thrust:s.thrust,spotlight,
    up:vertical,portraitOffset:side.addScaledVector(vertical,.12),slot:i?[.75,.8]:[-.75,-.62],
    name:(M.length>1?m.label+' · ':'')+height, caption:(M.length>1?m.label+' · ':'')+phaseName(s.ph)};
}
function explanation(name){
  if(name==='Liftoff')return 'The first stage lifts the rocket off the pad.';
  if(name==='Max q')return 'The air pushes hardest here. From now on the air thins faster than the speed grows.';
  if(name.includes('Fairing'))return 'The air is thin enough to drop the nose cover that protected the payload.';
  if(name.includes('separation'))return 'The empty stage drops away, so the next engine has less mass to push.';
  if(name.includes('burn 2 ignition'))return 'Near the high point the upper stage fires along its path to raise the low point.';
  if(name.includes('burn 2 cutoff'))return 'The final burn ends. Compare the orbit with the target.';
  if(name.includes('burn 1 cutoff'))return 'The engine stops. The rocket coasts up toward the high point of its orbit.';
  if(name.includes('ignition'))return 'The upper stage takes over and builds up orbital speed.';
  return 'This engine stops. The rocket carries on under gravity.';
}

// ---------- panel ----------
const rows=[['alt','Altitude · km',1],['v','Speed over ground · km/s',3],['q','Dynamic pressure · kPa',1],['g','Load · g',2],['m','Mass · t',2],['dr','Range · km',0]];
const orbitRows=[['alt','Height · km',1],['iv','Orbital speed · km/s',3],['pe','Low point · km',1],['ap','High point · km',1],['inc','Inclination · °',2]];
const node=(tag,text,parent,color)=>{
  const e=document.createElement(tag);if(text)e.textContent=text;if(color)e.style.setProperty('--color',color);
  parent?.append(e);return e;
};
const put=(e,text)=>{if(e.textContent!==text)e.textContent=text;};
const swatch=(m,parent)=>{if(M.length>1){const e=node('i','',parent,m.color);e.className='sq sw';e.title=m.label;}};
function table(el,list,targets=false){
  el.replaceChildren();
  const head=el.createTHead().insertRow();
  for(const name of ['',...M.map(m=>m.label),...(targets?['Target']:M.length===2?['Δ']:[])])node('th',name,head);
  const body=el.createTBody();
  for(const [,name] of list){
    const r=body.insertRow();r.insertCell().textContent=name;
    for(let j=1;j<head.cells.length;j++)r.insertCell();
  }
}
function values(el,list,targets){
  list.forEach(([k,,precision],i)=>{
    const cells=el.tBodies[0].rows[i].cells;
    M.forEach((m,j)=>put(cells[j+1],m.s[k].toFixed(precision)));
    if(targets)put(cells[M.length+1],targets[i].toFixed(precision));
    else if(M.length===2){
      const diff=M[1].s[k]-M[0].s[k];
      put(cells[3],(diff>0?'+':'')+diff.toFixed(precision));
    }
  });
}
const goal=()=>{const [ap,pe,i]=M[0].target;return {ap:V.target_km??ap,pe:V.target_km??pe,inc:i};};
const orbitSpeed=km=>Math.sqrt(D.mu/(D.re+km*1000))/1000;
function buildPanel(){
  const tiles=$('tiles');tiles.replaceChildren();tiles.classList.toggle('two',M.length>1);
  for(const [name,unit,read,word] of [
    ['Altitude',' km',s=>s.alt<100?s.alt.toFixed(1):s.alt.toFixed(0)],['Speed over ground',' km/s',s=>s.v.toFixed(2)],
    ['Load',' g',s=>s.g.toFixed(1)],['Phase','',s=>phaseName(s.ph),true]]){
    const box=node('div','',tiles);node('h3',name,box);if(word)box.className='word';
    for(const m of M){const p=node('p','',box);swatch(m,p);const v=node('span','',p);if(unit)node('small',unit,p);(m.tiles??=[]).push([v,read]);}
  }
  const g=goal();
  put($('target'),'Target '+(Math.abs(g.ap-g.pe)<1?g.ap.toFixed(0)+' km circular':g.pe.toFixed(0)+' × '+g.ap.toFixed(0)+' km'));
  $('goals').replaceChildren();$('verdict').replaceChildren();
  for(const [name,read,part] of [
    ['Height',s=>s.alt.toFixed(0)+' of '+g.ap.toFixed(0)+' km',s=>s.alt/g.ap],
    ['Speed needed to stay in orbit',s=>Math.min(s.pe<100?99:100,100*s.iv/orbitSpeed(s.alt)).toFixed(0)+' %',s=>s.iv/orbitSpeed(s.alt)]]){
    const box=node('div','',$('goals')),line=node('span','',box);box.className='goal';node('span',name,line);
    for(const m of M){
      const row=M.length>1?node('div','',box,m.color):box;if(row!==box)row.className='row';else box.style.setProperty('--color',m.color);
      const bar=node('i','',node('u','',row)),v=node('b','',row===box?line:row);(m.goals??=[]).push([v,bar,read,part]);
    }
  }
  for(const m of M){const p=node('p','',$('verdict'));swatch(m,p);m.verdict=node('span','',p);}
  table($('readings'),rows);table($('progress'),orbitRows,true);
  for(const id of ['lg1','lg2']){
    $(id).replaceChildren();
    if(M.length>1)for(const m of M){const l=node('span','',$(id));node('i','',l).style.background=m.color;l.append(m.name);}
    if(V.guide.length)node('span','○ User guide',$(id));
  }
}
function verdict(s){
  const g=goal(),size=s.pe.toFixed(0)+' × '+s.ap.toFixed(0)+' km';
  if(s.pe<100)return 'Not in orbit yet. Without more thrust it falls back to Earth.';
  if(Math.abs(s.pe-g.pe)<.06*g.pe&&Math.abs(s.ap-g.ap)<.06*g.ap)return 'Target orbit reached: '+size+'.';
  return 'In orbit: '+size+'. '+(s.pe<g.pe*.9?'One more burn is needed to lift the low point.':'');
}
function updatePanel(){
  const g=goal();
  for(const m of M){
    for(const [e,read] of m.tiles)put(e,read(m.s));
    for(const [e,bar,read,part] of m.goals){put(e,read(m.s));bar.style.width=100*clamp(part(m.s),0,1)+'%';}
    put(m.verdict,verdict(m.s));
  }
  if(M.length>1){
    const same=M[0].verdict.textContent===M[1].verdict.textContent;
    M[1].verdict.parentElement.hidden=same;M[0].verdict.previousElementSibling.hidden=same;
  }
  if($('details').open){
    values($('readings'),rows);
    values($('progress'),orbitRows,[g.ap,orbitSpeed(g.ap),g.pe,g.ap,g.inc]);
  }
}
function setupModels(keepView=false){
  const prior=keepView?expanded:null;
  clear();expanded=null;activeModel=null;
  const compare=$('compare').getAttribute('aria-pressed')==='true'&&V.models.length>1;
  M=compare?V.models:[V.models[$('models').value]||V.models[0]];
  $('models').hidden=V.models.length<2||compare;
  if(M.includes(prior))expanded=prior;
  tEnd=Math.max(...M.map(m=>m.t.at(-1)));t=Math.min(t,tEnd);
  for(const m of M){m.tiles=m.goals=undefined;build(m);}
  const events=[{name:'Liftoff',t:0,model:M[0],color:M[0].color,why:explanation('Liftoff'),slow:2}];
  for(const m of M){
    // A simultaneous handoff has one stopping point and one explanation.
    const handoff=m.events.find(([name,at])=>name.endsWith('burn 1 ignition') &&
      m.events.some(([other,te])=>other.endsWith('separation')&&te===at));
    for(const [raw,at] of m.events){
      if(handoff&&raw===handoff[0])continue;
      const joint=handoff&&at===handoff[1]&&raw.endsWith('separation');
      const name=joint?raw+' + '+handoff[0]:once(raw);
      const existing=events.find(e=>Math.abs(e.t-at)<.001 && e.name===name);
      if(existing){existing.owner='Both models';continue;}
      const why=joint?'The empty stage falls away and the upper stage takes over to build orbital speed.':explanation(name);
      events.push({t:at,model:m,name,why,short:brief(once(raw)),owner:M.length>1?m.label:'',color:m.color});
    }
  }
  const lanes=M.map(m=>{
    const segments=[];
    m.ph.forEach((k,i)=>{
      const name=m.phases[k], last=segments.at(-1);
      if(last?.phase===name)last.to=m.t[i];
      else{if(last)last.to=m.t[Math.max(0,i-1)];segments.push({phase:name,name:brief(phaseName(name)),from:last?last.to:0,to:m.t[i],coast:/coast/.test(name)});}
    });
    segments.at(-1).to=tEnd;
    return {color:m.color,segments};
  });
  deck.configure(events,tEnd,lanes);place();buildPanel();
  if(!keepView)reset();
}
let ground=null;
function load(k){
  V=D.vehicles[k];deck.play(false);t=0;
  $('head').textContent=V.title;$('sub').textContent=V.sub;$('veh').value=V.key;
  const height=Math.max(0,V.models[0].alt[0]-.02)*KM;
  ground?.remove();ground=earth.patch(...V.site,height);
  pad.position.copy(ground.up).multiplyScalar(R+height);
  $('models').replaceChildren();
  V.models.forEach((m,i)=>{
    m.color=TK.series[i%TK.series.length];
    m.label=m.name==='Calibrated to the guide'?'Calibrated':m.name;
    $('models').add(new Option(m.name,i));
  });
  $('compare').hidden=V.models.length<2;
  $('compare').setAttribute('aria-pressed','false');
  $('links').replaceChildren();
  if(V.links?.length){
    $('links').append('More on this flight: ');
    V.links.forEach(([name,href],i)=>{if(i)$('links').append(' · ');node('a',name,$('links')).href=href;});
  }
  $('modelNote').textContent=(D.shapes[V.key]?'The rocket has the right overall length and diameter. Details are simplified.':'The rocket follows the user guide.')+
    ' Its angle during thrust is estimated from the acceleration, and the separations are illustrative. The data are what the simulation computed.';
  lastView='';$('view').value='follow';setupModels();
  // The mast stands behind the rocket as seen from the opening camera.
  const {vertical,ahead,side}=frameAt(M[0],0);
  pad.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(ahead,vertical,side));
}
$('models').onchange=()=>setupModels(true);
$('compare').onclick=()=>{
  $('compare').setAttribute('aria-pressed',$('compare').getAttribute('aria-pressed')!=='true');setupModels(true);
};
$('exag').onchange=place;
$('view').onchange=()=>{if($('view').value!=='follow')deck.moved();expanded=null;lastView='';$('home').hidden=true;};
D.vehicles.forEach(v=>$('veh').add(new Option(v.name,v.key)));
$('veh').hidden=D.vehicles.length===1;
$('veh').onchange=()=>{load($('veh').selectedIndex);try{history.replaceState(null,'','#'+V.key);}catch{}};

// ---------- charts ----------
// The two time charts share a cursor. In profile view the nearest sampled point
// also disambiguates the outbound and returning portions of the ground track.
let hover=null;
function profileLimit(){
  if(profileRange.value==='full')return tEnd;
  const horizon=[90,150,240,360,600,1200,2400,4200].find(stop=>stop>t+12);
  return Math.min(tEnd,horizon??tEnd);
}
function ticks(peak,count,steps){       // round steps, and an axis that ends on one
  const raw=Math.max(peak,1e-6)/count, unit=10**Math.floor(Math.log10(raw));
  const step=steps?.find(s=>s>=raw)??[1,2,2.5,5,10].map(s=>s*unit).find(s=>s>=raw*.999);
  return {step,max:step*Math.ceil(peak/step-1e-6)};
}
function chart(cv,key,profile=false){
  const w=cv.clientWidth,h=cv.clientHeight,dpr=renderer.getPixelRatio();
  if(!w||!h)return;
  if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr);}
  const c=cv.getContext('2d'); c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h);
  const L=42,B=profile?60:23,T=profile?Math.max(76,$('hud').offsetHeight+32):12;
  const W=w-L-22,H=h-B-T;
  const limit=profile?profileLimit():Math.min(tEnd,Math.max(320,Math.ceil(t/300)*300+100));
  const peak=k=>Math.max(...M.map(m=>Math.max(...m[k].slice(0,find(m.t,limit)+2))));
  const ax=profile?ticks(peak('dr'),5):ticks(limit,5,[60,120,300,600,1200,1800]), ay=ticks(peak(key)*1.04,4);
  const xmax=profile?ax.max:limit, ymax=ay.max;
  const X=x=>L+x/xmax*W,Y=y=>T+H-y/ymax*H;
  const point=(x,y,r,color,fill=true)=>{
    c.beginPath();c.arc(x,y,r,0,7);c.fillStyle=c.strokeStyle=color;if(fill)c.fill();else c.stroke();
  };
  const rule=(x,y,a,b,color)=>{
    c.strokeStyle=color;c.beginPath();c.moveTo(x,y);c.lineTo(a,b);c.stroke();
  };
  c.font='11px '+TK.font; c.fillStyle=TK.ink2;c.lineWidth=1;
  c.textAlign='right';
  for(let y=0;y<=ymax*1.001;y+=ay.step){rule(L,Y(y),L+W,Y(y),TK.grid);c.fillText(y.toFixed(Number.isInteger(ay.step)?0:1),L-6,Y(y)+4);}
  c.textAlign='center';
  for(let x=0;x<=xmax*1.001;x+=ax.step){
    const last=x+ax.step>xmax*1.001;
    c.fillText(profile?x.toFixed(0):(x/60).toFixed(0)+(last?' min':''),X(x),h-B+15);
  }
  if(profile){
    c.textAlign='left';c.fillText('Altitude, km',L-30,T-12);
    c.textAlign='right';c.fillText('Distance from the launch site, km',w-16,h-B+32);
    $('extraKey').textContent='Up to '+timecode(limit);
  }
  const hits=[];
  for(const m of M){
    const xs=profile?m.dr:m.t;
    for(const predicted of [true,false]){
      if(profile && !checked(predicted?'future':'trails'))continue;
      c.beginPath(); c.setLineDash(predicted?[4,3]:[]);
      c.lineWidth=predicted?1.5:2.2;c.strokeStyle=m.color;c.globalAlpha=predicted?.55:1;
      const start=predicted?m.s.i:0;
      for(let i=start;i<m.t.length && m.t[i]<=limit;i++){
        if(!predicted && m.t[i]>t)break;
        const x=X(xs[i]),y=Y(m[key][i]);
        if(i===start)c.moveTo(x,y);else c.lineTo(x,y);
        if(profile)hits.push({x,y,t:m.t[i]});
      }
      c.stroke();
    }
    c.globalAlpha=1;c.setLineDash([]);c.lineWidth=1.5;
    if(profile&&checked('markers'))for(const e of deck.events){
      if(e.model!==m||e.t>limit)continue;
      const s=sample(m,e.t),x=X(s.dr),y=Y(s[key]);
      if(x>L+W)continue;
      point(x,y,e===deck.highlight()?6:3.5,m.color,e.t<=t);
      hits.push({x,y,e,t:e.t});
    }
    const x=X(profile?m.s.dr:Math.min(t,m.t.at(-1))),y=Y(m.s[key]);
    point(x,y,profile?8:5,m.color);point(x,y,profile?9:6,TK.ink,false);
    if(profile && checked('labels')){
      c.fillStyle=TK.ink;c.textAlign=x>w*.55?'right':'left';
      const labelY=y+(m===M[0]?-15:y>h-B-28?-32:22);
      c.fillText((M.length>1?m.label+' · ':'')+m.s.alt.toFixed(1)+' km',x,Math.min(h-B-4,Math.max(T+5,labelY)));
    }
  }
  if(!profile){
    if(checked('guide'))for(const g of V.guide){
      const v=g[key==='alt'?2:3];if(g[1]<=xmax&&v!==null&&v<=ymax)point(X(g[1]),Y(v),4,TK.ink,false);
    }
    if(hover!=null&&hover<=xmax)rule(X(hover),T,X(hover),T+H,TK.ink2);
    rule(X(t),T,X(t),T+H,TK.axis);
  }
  function nearest(ev){
    const x=ev.offsetX,y=ev.offsetY;
    let best=null,d=Infinity;
    for(const a of hits){
      const r=Math.hypot(a.x-x,a.y-y);
      if(a.e&&r<7)return a;
      if(profile&&r<d){best=a;d=r;}
    }
    return best||{t:Math.max(0,Math.min(xmax,(x-L)*xmax/W))};
  }
  cv.onpointermove=ev=>{
    const a=nearest(ev);hover=a.t;
    $('readout').textContent=timecode(hover)+' · '+(a.e?.name||M.map(m=>sample(m,hover)[key].toFixed(key==='alt'?1:3)).join(' / ')+(key==='alt'?' km':' km/s'));
  };
  cv.onpointerleave=()=>{hover=null;$('readout').textContent='';};
  cv.onclick=ev=>{const a=nearest(ev);if(a.e)deck.jump(a.e);else deck.go(a.t);};
}

// ---------- drawing ----------
// Paths, the ground track with distance marks, and a line from each vehicle down to the ground.
function overlay(tools){
  const {curve,tag,project,behind,onScreen,ctx,width,height}=tools, shown=checked('projection');
  if(t>1){
    const p=pad.position,a=project(p);
    if(!behind(p)&&a.z<1&&tall>.002&&onScreen(a.x,a.y))tag(V.place||'Launch site',a.x,a.y+18,TK.ink2,false,true);
  }
  for(const m of M){
    if(tall<.0006)continue;
    if(checked('trails'))curve(m.pos,0,m.s.i,{color:m.color,width:3,finish:m.s.p});
    if(checked('future'))curve(m.pos,m.s.i+1,m.t.length-1,{color:m.color,width:1.6,dash:[6,5],alpha:.75,start:m.s.p});
    if(!shown||tall<.002)continue;
    const foot=m.s.p.clone().setLength(R+.0006),a=project(foot),b=project(m.s.p);
    if(!behind(m.s.p)&&a.z<1&&b.z<1){
      ctx.save();ctx.strokeStyle=TK.ink2;ctx.lineWidth=1;ctx.setLineDash([2,3]);
      ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.restore();
    }
    curve(m.foot,0,m.s.i,{color:m.color,width:1.5,alpha:.5,finish:foot});
    if(m!==M[0])continue;
    const step=[5,10,25,50,100,250,500,1000,2500,5000,10000].find(s=>s*KM/tall*height>110);
    if(step)for(let k=1;k*step<m.s.arc&&k<13;k++){
      const i=find(m.arc,k*step),f=clamp((k*step-m.arc[i])/(m.arc[i+1]-m.arc[i]||1),0,1);
      const q=vec(m.foot.slice(3*i,3*i+3)).lerp(vec(m.foot.slice(3*i+3,3*i+6)),f),d=project(q);
      if(behind(q)||d.z>1||!onScreen(d.x,d.y))continue;
      ctx.fillStyle=TK.ink2;ctx.beginPath();ctx.arc(d.x,d.y,2.5,0,7);ctx.fill();
      tag(k*step+' km'+(k===1?' from launch':''),d.x,d.y+13,TK.ink2,false,true);
    }
  }
}
function frame(now,dt){
  deck.tick(dt,M.every(m=>/coast/.test(sample(m,t).ph)));
  for(const m of M)m.s=sample(m,t);
  const e=deck.recent(),n=deck.next();
  const near=deck.highlight()!==e?deck.highlight():e&&e.t>0&&t-e.t<4?e:n&&n.t-t<3.5?n:null;
  const objects=M.map((m,i)=>staged(m,i,!!near));
  const subject=objects.find(o=>o.model===(expanded||near?.model))||objects[0];
  const view=$('view').value, close=view==='vehicle',profile=view==='profile';
  const changed=view!==lastView||subject.model!==activeModel;
  controls.enabled=view!=='follow';
  profileRange.hidden=$('profile').hidden=!profile; $('anchors').hidden=profile;
  $('extraKey').textContent=checked('exag')&&!profile?'Height ×5':'';
  $('cameraName').textContent='';
  if(!profile){
    if(close){
      controls.minDistance=2e-6;
      display.followCloseup(subject,changed);controls.update();
    }else if(view==='follow')flightCamera(M[0]);
    else{if(changed&&lastView!=='globe')aim();controls.update();tall=camera.position.length()-R;}
    camera.updateMatrixWorld();
    pad.visible=tall<.01||close;ground.mesh.visible=tall<2.5||close;
    for(const o of objects)o.exact=!display.far(o);
    display.draw(objects,subject,tall<.002?[]:deck.events.map(ev=>[ev,ev.point]),'',close,overlay);
  }else{
    $('pip').hidden=$('leaveDetail').hidden=true;
    $('keyPast').hidden=!checked('trails');$('keyFuture').hidden=!checked('future');
    chart($('profile'),'alt',true);
  }
  lastView=view;activeModel=subject.model;
  updatePanel();
  chart($('c1'),'alt');chart($('c2'),'v');
}
load(Math.max(D.vehicles.findIndex(v=>'#'+v.key===location.hash),0));
display.animate(frame);
