// Render the same vehicle geometry at physical scale in the scene, and as
// enlarged, well-lit miniatures in a separate screen-space pass.
function flightScene({scene, camera, renderer, controls, host, radius, deck, expand}) {
  const anchors = $('anchors'), ink = document.createElement('canvas'), ctx = ink.getContext('2d');
  anchors.append(ink);
  const icons = new THREE.Scene(), ortho = new THREE.OrthographicCamera(0,1,1,0,.1,2000);
  ortho.position.z = 1000;
  const key = new THREE.DirectionalLight(0xfff4db, 3.2);
  key.position.set(-2,3,5);
  icons.add(key, new THREE.HemisphereLight(0xffffff,0xaccaff,2));
  const pipCam = new THREE.PerspectiveCamera(36,1,1e-7,400);
  const detail = new THREE.PerspectiveCamera();
  const copies = new Map(), tags = [], dots = [], pins = [];
  let w, h, count, marks, focus, blocked, previousView, transitionStart=0;
  const narrow = () => w < 520;
  const inInset = (x,y) => !$('pip').hidden && x>=$('pip').offsetLeft-10 && y<=$('pip').offsetTop+$('pip').offsetHeight+10;
  const v3 = (x=0,y=0,z=0) => new THREE.Vector3(x,y,z);
  const onScreen = (x,y) => x >= 0 && x <= w && y >= 0 && y <= h;
  function project(p) {
    const v = p.clone().project(camera);
    return {x:(v.x+1)*w/2,y:(1-v.y)*h/2,z:v.z};
  }
  function behind(p) {
    const ray = p.clone().sub(camera.position);
    const f = -camera.position.dot(ray) / ray.lengthSq();
    return f > 0 && f < 1 && camera.position.clone().addScaledVector(ray,f).length() < radius * .9999;
  }
  function tag(text, x, y, color, vehicle=false, plain=false) {
    if (!text || !checked('labels')) return;
    let el = tags[count++];
    if (!el) { el = document.createElement('span'); anchors.append(el); tags.push(el); }
    el.hidden = false;
    if (el.textContent !== text) el.textContent = text;
    el.classList.toggle('plain',plain);
    el.style.setProperty('--color',color);
    const pad = el.offsetWidth/2+5;
    x=Math.max(pad,Math.min(w-pad,x));
    const base=y;
    let fits=false;
    for(const dy of plain?[0]:[0,28,-28,56,-56,84,-84]){
      y=Math.max(14,Math.min(h-16,base+dy));
      if(!blocked.some(b=>Math.abs(x-b.x)<b.rx+pad && Math.abs(y-b.y)<b.ry+10)){fits=true;break;}
    }
    if(!fits && !vehicle){el.hidden=true;return;}
    el.style.left=x+'px';el.style.top=y+'px';
    blocked.push({x,y,rx:pad,ry:12});
  }
  function segment(x,y,a,b,color,width=1) {
    ctx.beginPath(); ctx.moveTo(x,y); ctx.lineTo(a,b); ctx.strokeStyle=color; ctx.lineWidth=width; ctx.stroke();
  }
  // A smooth line through flat xyz positions, broken where Earth or the camera hides it.
  const spot=v3();
  function curve(pos,from,to,{color,width=2,dash=[],alpha=1,start,finish}){
    ctx.save();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.globalAlpha=alpha;ctx.setLineDash(dash);
    ctx.lineJoin=ctx.lineCap=dash.length?'butt':'round';ctx.lineJoin='round';
    ctx.beginPath();
    let pen=false,lx=0,ly=0;
    const visit=(last)=>{
      const hidden=behind(spot);spot.project(camera);
      const x=(spot.x+1)*w/2,y=(1-spot.y)*h/2;
      if(hidden||spot.z>1||spot.z<-1||Math.abs(x)>2e4||Math.abs(y)>2e4){pen=false;return;}
      if(!pen)ctx.moveTo(x,y);else if(last||Math.hypot(x-lx,y-ly)>1.2)ctx.lineTo(x,y);else return;
      pen=true;lx=x;ly=y;
    };
    if(start){spot.copy(start);visit();}
    for(let i=from;i<=to;i++){spot.fromArray(pos,3*i);visit(i===to&&!finish);}
    if(finish){spot.copy(finish);visit(true);}
    ctx.stroke();ctx.restore();
  }
  function arrow(p,dir,name,color,length=76) {
    const a=project(p), b=project(p.clone().addScaledVector(dir.clone().normalize(),camera.position.distanceTo(p)*.01));
    if (!onScreen(a.x,a.y) || a.z > 1 || behind(p)) return;
    // A vector pointing straight at the camera has no screen direction.
    if (Math.hypot(b.x-a.x,b.y-a.y)<.15) return;
    const ang=Math.atan2(b.y-a.y,b.x-a.x);
    const x=a.x+length*Math.cos(ang), y=a.y+length*Math.sin(ang);
    segment(a.x,a.y,x,y,'#08101d',4); segment(a.x,a.y,x,y,color,2);
    for(const s of [-1,1]) segment(x,y,x-9*Math.cos(ang+s*.45),y-9*Math.sin(ang+s*.45),color,2.5);
    if(name) tag(name,x,y+(Math.sin(ang)>0?13:-13),color);
  }
  function mark(e,p) {
    if (!checked('markers') || behind(p)) return;
    const {x,y,z}=project(p);
    if (!onScreen(x,y) || z>1 || z< -1 || inInset(x,y)) return;
    let el=dots[marks++];
    if(!el){el=document.createElement('button'); el.textContent='◆'; dots.push(el); anchors.append(el);}
    el.hidden=false;
    el.title=timecode(e.t)+'  '+e.name+(e.owner?' · '+e.owner:'');
    el.setAttribute('aria-label',el.title);
    el.style.left=x+'px'; el.style.top=y+'px';
    el.style.setProperty('--color',e.color || 'var(--accent)');
    el.classList.toggle('active',e===deck.highlight());
    el.onclick=()=>deck.jump(e);
  }
  function copyTransforms(a,b){
    b.userData.detached=a.userData.detached;
    b.visible=a.visible; b.position.copy(a.position); b.quaternion.copy(a.quaternion); b.scale.copy(a.scale);
    a.children.forEach((c,i)=>copyTransforms(c,b.children[i]));
  }
  function miniature(obj,x,y,px) {
    const {mesh,length,satellite}=obj;
    let clone=copies.get(mesh);
    if(!clone){
      clone=mesh.clone(); copies.set(mesh,clone); icons.add(clone);
    }
    copyTransforms(mesh,clone);
    // Keep spent stages and full-length plumes in the close-up only.
    clone.traverse(child=>{
      if(child.userData.detached)child.visible=false;
      if(child.userData.exhaust)child.scale.y*=.15;
    });
    clone.visible=true;
    clone.position.set(x,h-y,0);
    clone.scale.setScalar(px/length);
    if(satellite) clone.rotation.set(.95,-.2,.36);
    else {
      const dir=v3(0,1,0).applyQuaternion(mesh.quaternion).applyQuaternion(camera.quaternion.clone().invert());
      clone.rotation.set(.15,.16,Math.hypot(dir.x,dir.y)<.12?0:Math.atan2(-dir.x,dir.y));
    }
  }
  function openVehicle(obj) {
    if(!obj)return;
    deck.moved();
    expand(obj);
    $('leaveDetail').hidden=false;
    $('leaveDetail').focus({preventScroll:true});
  }
  // Keep a stable pointer and keyboard target over each enlarged model.
  function pin(obj,i,x,y,r) {
    let button=pins[i];
    if(!button){
      button=document.createElement('button');
      button.className='vehiclePin';
      anchors.append(button);
      pins[i]=button;
    }
    button.hidden=false;
    button.title='Inspect '+obj.caption;
    button.setAttribute('aria-label',button.title);
    button.style.setProperty('--color',obj.color);
    button.style.left=x+'px';button.style.top=y+'px';
    button.style.width=button.style.height=(2*r+3)+'px';
    button.onclick=()=>openVehicle(obj);
  }
  function locate(obj,i,px) {
    const {mesh,color,name,velocity,thrust}=obj, p=mesh.position;
    const a=project(p), distant = camera.position.distanceTo(p) > obj.length*1e-6*12;
    const hidden=behind(p) || !onScreen(a.x,a.y) || a.z>1 || a.z< -1;
    if(hidden){
      if(checked('labels')) tag(name+(behind(p)?' · far side':' · off screen'),w*.5,h-58-i*29,color);
      return;
    }
    const enlarged=px && distant, r=enlarged?px*.65:5;
    let x=a.x,y=a.y;
    if(enlarged){
      const clamp=(n,lo,hi)=>Math.max(lo,Math.min(n,hi));
      const sign=i===0?1:-1;
      const variants=[...(obj.slot?[obj.slot]:[]),[sign*.58,0],[-sign*.58,0],[0,1],[0,-1],[-1,1],[1,1],[-1,-1],[1,-1]];
      if(narrow()){
        // Keep the two callouts in separate lanes below the inset, even
        // when both physical positions coincide at separation.
        const top=Math.max($('hud').offsetHeight+14,$('pip').offsetHeight+16);
        const bottom=h-$('key').offsetHeight-38;
        x=clamp(w*(i%2?.25:.75),r+6,w-r-6);
        y=clamp(a.y,top+r,bottom-r);
      }else{
        for(const [u,v] of variants){
          x=clamp(a.x+u*(2*r+26),r+9,w-r-9);
          y=clamp(a.y+v*(2*r+40),r+14,h-r-63);
          if(!blocked.some(b=>Math.abs(x-b.x)<b.rx+r && Math.abs(y-b.y)<b.ry+r+16)) break;
        }
      }
      blocked.push({x,y,rx:r+8,ry:r+2});
      const fraction=Math.max(0,1-r/Math.max(1,Math.hypot(x-a.x,y-a.y)));
      const dx=a.x+fraction*(x-a.x),dy=a.y+fraction*(y-a.y);
      segment(a.x,a.y,dx,dy,'#090f19',4); segment(a.x,a.y,dx,dy,color,2);
      ctx.beginPath(); ctx.arc(a.x,a.y,4,0,Math.PI*2); ctx.fillStyle=color; ctx.fill();
      ctx.strokeStyle='#fff'; ctx.lineWidth=1; ctx.stroke();
      miniature(obj,x,y,px);
      pin(obj,i,x,y,r);
    }
    if(distant) tag(name,x,y+r+16,color,true);
    if(checked('vectors')){
      if(velocity) arrow(p,velocity,'Velocity','#65d5ff',distant?r+32:100);
      if(thrust) arrow(p,thrust,'Thrust','#ffb753',r+76);
    }
  }
  // The inset camera uses scene units (1000 km). All craft retain their metre scale.
  function portrait(obj,cam,aspect) {
    const {mesh,length,satellite}=obj;
    const aim=mesh.position, body=v3(0,1,0).applyQuaternion(mesh.quaternion);
    const side=v3(0,0,1).applyQuaternion(mesh.quaternion);
    const dx=v3(1,0,0).applyQuaternion(mesh.quaternion);
    const offset=obj.portraitOffset?.clone() ?? (satellite ?
      side.addScaledVector(body,-1.25).addScaledVector(dx,.3) :
      side.addScaledVector(dx,.5).addScaledVector(body,.17));
    if(obj.portraitOffset) dx.crossVectors(offset,body).normalize();
    // With a local vertical the horizon stays level, so the vehicle shows its true pitch.
    cam.up.copy(obj.up ?? (satellite?body:body.clone().addScaledVector(dx,.65).normalize()));
    cam.position.copy(aim).addScaledVector(offset.normalize(), length*1e-6*(satellite?2.45/Math.min(1.45,aspect):2.35*(obj.spotlight?1.45:1)));
    cam.aspect=aspect; cam.updateProjectionMatrix(); cam.lookAt(aim);
  }
  // Refit as a vehicle changes orientation or sheds stages. Once the user
  // drags or zooms, keep their chosen camera offset as the vehicle moves.
  let adjusted=false;
  function followCloseup(subject,entering){
    if(entering||deck.auto) adjusted=false;
    const p=subject.mesh.position;
    if(adjusted) camera.position.add(p.clone().sub(controls.target));
    else portrait(subject,camera,camera.aspect);
    controls.target.copy(p);
  }
  // Use metres in the close camera's depth buffer. Log depth on a globe
  // otherwise loses centimetre-scale details at the nozzle and fairing.
  function renderDetail(cam,objects,subject,zoomIn=true){
    const masked=[];
    scene.traverse(o=>{
      if(o.visible&&(o.isLine||o.isPoints||o.userData.mapOnly))masked.push(o);
    });
    for(const obj of objects){
      if(obj.model && obj!==subject)masked.push(obj.mesh);
    }
    for(const o of masked)o.visible=false;
    detail.copy(cam,false);
    if(cam===camera && zoomIn && deck.auto && !matchMedia('(prefers-reduced-motion: reduce)').matches){
      const progress=Math.min(1,(performance.now()-transitionStart)/900);
      detail.zoom=1-.76*(1-progress)**3;
    }
    detail.position.multiplyScalar(1e6);
    detail.near*=1e6;detail.far*=1e6;detail.updateProjectionMatrix();
    scene.scale.setScalar(1e6);
    renderer.render(scene,detail);
    scene.scale.setScalar(1);
    for(const o of masked)o.visible=true;
    scene.updateMatrixWorld(true);
  }
  function resize(){
    w=host.clientWidth; h=host.clientHeight; if(!w||!h)return;
    renderer.setSize(w,h,false); camera.aspect=w/h; camera.updateProjectionMatrix();
    ortho.right=w; ortho.top=h; ortho.updateProjectionMatrix();
    const dpr=renderer.getPixelRatio(); ink.width=w*dpr; ink.height=h*dpr; ctx.setTransform(dpr,0,0,dpr,0,0);
  }
  new ResizeObserver(resize).observe(host); resize();
  controls.addEventListener('start',()=>{adjusted=true;deck.moved();$('home').hidden=false;});
  $('pip').onclick=()=>openVehicle(focus);
  $('leaveDetail').onclick=()=>{
    $('home').click();
    $('view').focus({preventScroll:true});
  };
  // Dark discs and bright rims stay readable on both the night and paper themes.
  const disk=new THREE.CircleGeometry(1,64);
  const rings=[];
  function ring(i,o,px){
    if(!rings[i]){
      rings[i]=[0,1,2].map(j=>{
        const m=new THREE.Mesh(disk,new THREE.MeshBasicMaterial());
        icons.add(m); return m;
      });
    }
    rings[i].forEach((m,j)=>{
      m.visible=true; m.position.set(o.position.x,o.position.y,-320+j);
      m.scale.setScalar(px*.65+2-j*2);
      m.material.color.set([0xffffff,o.userData.color,0x101c2a][j]);
    });
  }
  const far=obj=>camera.position.distanceTo(obj.mesh.position)>obj.length*1e-6*12;
  function draw(objects,subject,events,viewName,close=false,extra=null) {
    if(!w||!h) return;
    if(viewName!==previousView){transitionStart=performance.now();previousView=viewName;}
    focus=subject;
    const pip=$('pip');
    $('leaveDetail').hidden=!close;
    if(close)$('home').hidden=true;
    pip.hidden=!subject || !checked('inset') || close || !far(subject);
    pip.classList.toggle('big',!!subject?.spotlight);
    const room=h-Math.max($('hud').offsetHeight+14,pip.offsetHeight+16)-$('key').offsetHeight-38;
    const px=narrow()?Math.min(+$('size').value,Math.max(32,room/1.3),w*.31):+$('size').value;
    $('cameraName').textContent=viewName;
    $('keyPast').hidden=!checked('trails')||close;
    $('keyFuture').hidden=!checked('future')||close;
    ink.hidden=close&&!checked('vectors');
    ctx.clearRect(0,0,w,h); count=marks=0;
    ctx.save();
    if(!pip.hidden){
      ctx.beginPath();ctx.rect(0,0,w,h);
      ctx.rect(pip.offsetLeft,pip.offsetTop,pip.offsetWidth,pip.offsetHeight);
      ctx.clip('evenodd');
    }
    for(const c of copies.values()) c.visible=false;
    for(const group of rings) for(const m of group)m.visible=false;
    blocked=[{x:w*.3,y:0,rx:w*.3,ry:$('hud').offsetHeight+12}];
    blocked.push({x:0,y:h,rx:$('key').offsetWidth+16,ry:$('key').offsetHeight+16});
    if(!pip.hidden) blocked.push({x:w,y:0,rx:pip.offsetWidth+15,ry:pip.offsetHeight+12});
    if(close||subject?.exact)renderDetail(camera,objects,subject,close);else renderer.render(scene,camera);
    if(!close){
      for(const [e,p] of events)mark(e,p);
    }
    objects.forEach((obj,i)=>{
      if(close && obj!==subject) return;
      locate(obj,i,close||obj.exact?0:px);
      const c=copies.get(obj.mesh);
      if(c?.visible){c.userData.color=obj.color;ring(i,c,px);}
    });
    pins.forEach((button,i)=>{
      button.hidden=close || !copies.get(objects[i]?.mesh)?.visible;
    });
    if(!close && extra){
      // Paths run underneath the callouts already drawn, and never across a ringed vehicle.
      ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);
      for(const c of copies.values())if(c.visible){ctx.moveTo(c.position.x+px*.65,h-c.position.y);ctx.arc(c.position.x,h-c.position.y,px*.65+1,0,7);}
      ctx.clip('evenodd');ctx.globalCompositeOperation='destination-over';
      extra({arrow,project,tag,behind,curve,onScreen,ctx,width:w,height:h});
      ctx.restore();
    }
    ctx.restore();
    tags.slice(count).forEach(e=>e.hidden=true); dots.slice(marks).forEach(e=>e.hidden=true);
    if(!close && px){
      renderer.autoClear=false; renderer.clearDepth(); renderer.render(icons,ortho); renderer.autoClear=true;
    }
    if(!pip.hidden){
      const x=pip.offsetLeft,y=h-pip.offsetTop-pip.offsetHeight,pw=pip.offsetWidth,ph=pip.offsetHeight;
      pip.firstElementChild.textContent=subject.caption+' ↗';
      portrait(subject,pipCam,pw/ph);
      renderer.setScissorTest(true); renderer.setScissor(x,y,pw,ph); renderer.setViewport(x,y,pw,ph);
      renderDetail(pipCam,objects,subject);
      renderer.setScissorTest(false); renderer.setViewport(0,0,w,h);
    }
  }
  function clear(){
    for(const m of copies.values())icons.remove(m);
    copies.clear();
    for(const b of pins)b?.remove();
    pins.length=0;
  }
  // Keep rendering during camera damping and the guided zoom, then let an
  // idle viewer sleep. A resume starts with zero delta instead of a time jump.
  function animate(frame){
    let last=null, pending=false, until=0;
    function wake(){
      until=performance.now()+1050;
      if(!pending){
        pending=true;
        requestAnimationFrame(drawFrame);
      }
    }
    function drawFrame(now){
      const dt=last===null?0:Math.max(0,Math.min(.25,(now-last)/1000));
      last=now;
      const wasPlaying=deck.playing;
      frame(now,dt);
      if(wasPlaying && !deck.playing)until=now+1050;
      if(deck.playing || now<until)requestAnimationFrame(drawFrame);
      else{pending=false;last=null;}
    }
    for(const event of ['input','change','click','keydown','toggle','resize','pageshow']){
      window.addEventListener(event,wake,true);
    }
    document.addEventListener('visibilitychange',()=>{last=null;wake();});
    controls.addEventListener('start',wake);
    controls.addEventListener('end',wake);
    renderer.domElement.addEventListener('pointermove',e=>{if(e.buttons)wake();});
    for(const chart of document.querySelectorAll('canvas.chart,#profile')){
      chart.addEventListener('pointermove',wake);
      chart.addEventListener('pointerleave',wake);
    }
    new ResizeObserver(wake).observe(host);
    document.fonts.ready.then(wake);
    wake();
  }
  return {draw,clear,followCloseup,animate,far};
}

function dashed(line,step=.115) {
  const prev=line.material;
  line.material=new THREE.LineDashedMaterial({color:prev.color,transparent:true,opacity:.8,dashSize:step,gapSize:step*.65});
  prev.dispose();
  const a=line.geometry.attributes.position;
  line.geometry.setAttribute('lineDistance',new THREE.BufferAttribute(new Float32Array(a.count),1));
  return line;
}
function distances(line) {
  const g=line.geometry, d=g.attributes.lineDistance, p=g.attributes.position;
  const n=Math.min(p.count,g.drawRange.count);
  let length=0;
  for(let i=1;i<n;i++){
    length+=Math.hypot(p.getX(i)-p.getX(i-1),p.getY(i)-p.getY(i-1),p.getZ(i)-p.getZ(i-1));
    d.setX(i,length);
  }
  d.needsUpdate=true;
}
