"""Playback, map and launcher models shared by the offline mission viewers."""

import re
import shutil
import subprocess

import pytest

from aerosim.plots.mission import LAUNCHERS, asset, coastline


def test_transport(tmp_path):
    """Drive the production event clock with a small DOM stand-in, without WebGL."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = tmp_path / "transport.js"
    js.write_text(asset("mission.js") + r"""
const assert = require("node:assert/strict");
const fields = {};
class Control {
  constructor() {
    this.checked = false;
    this.style = {setProperty(){}};
    this.classList = {toggle(){}};
    this.dataset = {};
    this.children = [];
    this.clientWidth = 800;
    this.offsetWidth = 60;
  }
  click(){ this.onclick(); }
  replaceChildren(...items){ this.children = items; }
  add(){}
  append(...items){ this.children.push(...items); }
  setAttribute(){}
  dispatchEvent(){}
}
const Option = Control;
const document = {
  getElementById: name => fields[name] ??= new Control(),
  createElement: () => new Control()
};
const matchMedia = () => ({matches:false});
function addEventListener(){}
let t = 0, resets = 0;
const clock = mission({time:()=>t, seek:x=>t=x, advance:x=>t+=x,
  cameraReset:()=>resets++, rate:300, live:true,
  describe:time=>time>320?{name:'Coasting',why:'Engine off'}:null});
clock.configure([{name:"Start", t:0, slow:0}, {name:"Separation", t:300},
                 {name:"Burn", t:310, tail:4}], 600);
$("autospeed").checked = true;
clock.play(true);
clock.tick(2);
assert.equal(t,296); // even a slow frame cannot skip over separation
clock.tick(1);
assert.equal(t,297);
$("autopause").checked = true;
clock.tick(4);
assert.equal(t,300);
assert.equal(clock.playing,false);
// Dragging the timeline returns to the same moment, and short phases get more than their share.
const at = +$("scrub").value;
assert.ok(at > 0 && at < 1);
$("scrub").oninput({target:{value:at}});
assert.ok(Math.abs(t-300) < 1e-6);
const share = clock.events.map((e,i) => { clock.go(e.t); return +$("scrub").value; });
assert.ok(share[2]-share[1] > 3*10/600, "a 10 s phase stays readable in a 10 min flight");
assert.equal($("lanes").children[0].children.length, 3);
clock.go(300);
$("next").click();
assert.equal(t,307);
assert.equal(clock.highlight().name,"Burn");
assert.equal($("phase").textContent,"Coming up · Burn");
$("prev").click();
assert.equal(t,297);
$("autopause").checked=false;
clock.setMode("clip");
clock.jump(clock.events[2]);
for(let i=0;i<10;i++)clock.tick(1);
assert.equal(t,314);
assert.equal(clock.playing,false);
clock.setMode("free");
clock.play(true);
clock.tick(1);
assert.equal(t,614);
assert.equal($("phase").textContent,"Coasting");
assert.equal($("why").textContent,"Engine off");
assert.ok($("scrub").value<1); // live orbit rolls past the original time span
assert.equal($("times").children.at(-1).textContent,"60:00");
const before = resets;
$("home").click();
assert.equal(resets,before+1);
assert.equal($("home").hidden,true);
clock.go(0);
assert.equal(t,0);
assert.equal(clock.playing,false);
// Labels that would overlap keep their marker but drop the text.
clock.configure([{name:'A',t:0},{name:'B',t:1},{name:'C',t:300}],600);
assert.equal(clock.events.filter(e => e.mark.className === 'bare').length,1);
// Nearby events in the two Rockot models must remain separately replayable.
clock.configure([{name:'Liftoff',t:0},{name:'Max q',t:51,owner:'Calibrated'},
                 {name:'Max q',t:52,owner:'Principles'}],200);
clock.setMode('guided');
$("autopause").checked=true;
clock.jump(clock.events[2]);
assert.ok(t>51 && t<52);
assert.equal(clock.next().owner,'Principles');
assert.equal($("phase").textContent,"Coming up · Max q · Principles");
clock.play(true);
clock.tick(1);
assert.equal(t,52);
assert.equal(clock.playing,false);
assert.equal($("phase").textContent,"Max q · Principles");
""", encoding="utf-8")
    subprocess.run([node, str(js)], check=True)


def test_viewers_use_only_controls_that_exist():
    """Every element the viewer scripts look up by a fixed id is in the page, in both viewers."""
    from aerosim.plots.orbit import orbit_html
    from aerosim.plots.replay import _PAGE
    shell = asset("mission.html")
    for page, scripts in ((_PAGE, ("mission.js", "scene.js", "ascent.js")),
                          (orbit_html(550, 53), ("mission.js", "scene.js", "orbit.js"))):
        ids = {"data"} | set(re.findall(r'id="([\w-]+)"', page + shell))   # data: added when the page is written
        for name in scripts:
            wanted = set(re.findall(r"""(?:\$|checked|getElementById)\(['"]([\w-]+)['"]\)""", asset(name)))
            assert not wanted - ids, (name, wanted - ids)


def test_coastline_is_plausible():
    c = coastline()
    points = 0
    for line in c["lines"]:
        x = y = 0
        for dx, dy in zip(line[::2], line[1::2]):
            x, y, points = x + dx, y + dy, points + 1
            assert abs(x) <= 180 * c["scale"] + 1 and abs(y) <= 90 * c["scale"] + 1
    assert points > 50_000


def test_launcher_models_have_a_flight():
    """Each launcher drawn with its own proportions names a vehicle that the site flies."""
    from aerosim.missions.slv.manuals import VEHICLES
    assert set(LAUNCHERS) == {k.replace("_", "-") for k in VEHICLES}
