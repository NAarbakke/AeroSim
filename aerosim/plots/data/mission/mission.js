// Both viewers drive this transport from their own simulation time, in seconds.
const $ = id => document.getElementById(id);
const checked = id => $(id).checked;
const timecode = t => {
  const x = Math.floor(Math.max(t, 0) + 1e-7);
  return 'T+' + String(Math.floor(x / 60)).padStart(2, '0') + ':' + String(x % 60).padStart(2, '0');
};
// The timeline is piecewise linear in time: each flight phase gets a width that grows slowly with
// its duration, and coasting gets less, so the short powered phases stay readable.
function timeScale(lanes, end) {
  const cuts = [...new Set([0, end, ...lanes.flatMap(l => l.segments.flatMap(s => [s.from, s.to]))])]
    .filter(x => x >= 0 && x <= end).sort((a, b) => a - b).filter((x, i, all) => !i || x - all[i - 1] > 1e-6);
  const at = [0];
  for (let i = 1; i < cuts.length; i++) {
    const mid = (cuts[i] + cuts[i - 1]) / 2, long = cuts[i] - cuts[i - 1];
    const coasting = lanes.every(l => l.segments.find(s => s.from <= mid && s.to >= mid)?.coast ?? true);
    at.push(at[i - 1] + (coasting ? .6 * long ** .25 : long ** .35));
  }
  const convert = (x, from, to) => {
    let i = 1; while (i < from.length - 1 && x > from[i]) i++;
    const f = (x - from[i - 1]) / (from[i] - from[i - 1] || 1);
    return to[i - 1] + Math.max(0, Math.min(1, f)) * (to[i] - to[i - 1]);
  };
  const share = at.map(x => x / at.at(-1));
  return {place: t => convert(t, cuts, share), time: x => convert(x, share, cuts)};
}
function mission({time, seek, advance, cameraReset, rate, live = false, ramp = false, describe}) {
  let events = [], lanes = [], end = 1, scale, active, completed, selected, clipEnd = Infinity, playing = false, speed = rate;
  let mode = 'guided', manual = false, lastText = '', lastClick = -Infinity;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  for (const w of [1, 2, 5, 10, 30, 60, 100, 300, 1000, 3000]) $('rate').add(new Option('×' + w, w));
  $('rate').value = rate;
  const play = value => {
    playing = value;
    $('play').textContent = playing ? 'Pause' : 'Play';
  };
  function setMode(value) {
    $('mode').value = mode = value;
    manual = false;
    clipEnd = Infinity;
    $('director').checked = value !== 'free' && !reduced;
    $('autospeed').checked = value !== 'free';
    if (value === 'guided') { cameraReset(); $('home').hidden = true; }
    if (value === 'free' && events.length) $('view').dispatchEvent(new Event('change'));
  }
  if (reduced) setMode('free');
  const moved = () => { manual = true; $('director').checked = false; };
  $('director').onchange = () => { manual = !checked('director'); };
  $('home').onclick = () => { moved(); cameraReset(); $('home').hidden = true; };
  $('rate').onchange = () => { $('autospeed').checked = false; };
  $('explain').onchange = () => { $('why').hidden = !checked('explain'); };

  // A handful of views fit as tabs; a longer list stays a menu.
  const views = [...($('view').options || [])];
  if (views.length && views.length < 5) {
    $('view').hidden = true; $('viewTabs').hidden = false;
    for (const o of views) {
      const tab = document.createElement('button');
      tab.textContent = o.textContent; tab.dataset.view = o.value;
      tab.onclick = () => { $('view').value = o.value; $('view').dispatchEvent(new Event('change', {bubbles: true})); };
      $('viewTabs').append(tab);
    }
  }
  function go(x) {
    play(false);
    clipEnd = Infinity;
    selected = null;
    seek(Math.max(0, Math.min(x, live ? Infinity : end)));
    lastClick = -Infinity;
    update();
  }
  function jump(e, clip = mode === 'clip') {
    if (!e) return;
    const run = playing || clip;
    // A short lead-in must stay after the previous event. Otherwise two
    // models reaching max q a second apart lead to the wrong automatic pause.
    const previous = events.findLast(o => o.t < e.t);
    const lead = Math.min(e.lead ?? 3, (e.t - (previous?.t ?? 0)) * .8);
    go(e.t - lead);
    selected = e;
    lastClick = time();
    if (clip) clipEnd = e.t + (e.tail ?? 6);
    active = null;
    play(run);
    update();
  }
  function adjacent(d) {
    const anchor = selected && Math.abs(time() - lastClick) < .02 ? selected : null;
    const e = anchor ? events[events.indexOf(anchor)+d] :
      d > 0 ? events.find(o => o.t > time() + .001) : events.findLast(o => o.t < time() - .001);
    if (e) jump(e); else if (d < 0) go(0);
  }
  // lanes: one row of phases per model, [{color, segments: [{name, from, to, coast}]}].
  // Without them the events themselves divide the timeline.
  function configure(entries, duration, rows) {
    events = entries.sort((a,b) => a.t - b.t);
    end = duration;
    completed = active = selected = null; clipEnd = Infinity; lastClick = -Infinity;
    lanes = rows || [{color: 'var(--accent)', segments: events.map((e, i) =>
      ({name: e.stage || e.short || e.name, from: e.t, to: events[i + 1]?.t ?? end, color: e.color, coast: e.coast}))}];
    for (const id of ['marks','lanes']) $(id).replaceChildren();
    const make = (parent, tag, color) => {
      const node = document.createElement(tag);
      node.style.setProperty('--color', color || 'var(--accent)');
      parent.append(node); return node;
    };
    for (const lane of lanes) {
      const row = make($('lanes'), 'div', lane.color); row.className = 'lane';
      for (const s of lane.segments) {
        s.node = make(row, 'i', s.color || lane.color);
        s.node.textContent = s.name;
      }
    }
    for (const e of events) {
      const title = timecode(e.t) + '  ' + e.name + (e.owner ? ' · ' + e.owner : '');
      e.mark = make($('marks'), 'button', e.color);
      e.mark.textContent = e.short || e.name;
      e.mark.title = title; e.mark.setAttribute('aria-label', title);
      e.mark.onclick = () => jump(e);
    }
    layout();
  }
  function layout() {
    scale = timeScale(lanes, end);
    const width = $('rail').clientWidth || 0, pos = t => 100 * scale.place(t) + '%';
    for (const lane of lanes) for (const [i, s] of lane.segments.entries()) {
      const to = i === lane.segments.length - 1 && live ? end : s.to;
      const x = scale.place(s.from), span = scale.place(to) - x;
      s.node.style.left = 100 * x + '%';
      s.node.style.width = `max(3px,calc(${100 * span}% - 2px))`;
      s.node.classList.toggle('coast', !!s.coast);
      s.node.classList.toggle('slim', span * width < 34);
    }
    // Labels that would collide keep only their marker and show the name on hover.
    // An event at a phase boundary is already explained by the phases, so the others go first.
    const bounds = new Set(lanes.flatMap(l => l.segments.map(s => s.from))), taken = [];
    const inside = e => ![...bounds].some(b => Math.abs(b - e.t) < 2);
    for (const e of [...events.filter(inside), ...events.filter(e => !inside(e))]) {
      const x = scale.place(e.t) * width, m = e.mark;
      m.style.left = pos(e.t); m.className = '';
      const w = m.offsetWidth, first = x < w / 2, last = x > width - w / 2;
      const left = first ? x - 7 : last ? x + 7 - w : x - w / 2;
      m.classList.toggle('first', first); m.classList.toggle('last', last);
      if (taken.some(([a, b]) => left < b + 4 && left + w > a - 4)) m.className = 'bare'; else taken.push([left, left + w]);
    }
    $('times').replaceChildren(); let edge = -Infinity;
    const cuts = [0, ...lanes[0].segments.slice(1).map(s => s.from), end], lastLeft = width - 40;
    cuts.forEach((c, i) => {
      const x = scale.place(c) * width, final = i === cuts.length - 1;
      if (!final && i && (x - 18 < edge + 6 || x + 18 > lastLeft - 6)) return;
      const label = document.createElement('span');
      label.textContent = timecode(c).slice(2); label.style.left = pos(c);
      if (!i) label.className = 'first'; if (final) label.className = 'last';
      $('times').append(label); edge = x + (i ? 18 : 36);
    });
    active = null;
  }
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(() => { if (events.length) { layout(); update(); } }).observe($('rail'));
  const next = () => events.find(e => e.t > time() + 1e-6);
  const recent = () => events.findLast(e => e.t <= time() + 1e-6);
  const segmentAt = (lane, t) => lane.segments.findLast(s => s.from <= t + 1e-6) || lane.segments[0];
  function update() {
    const t = time(), e = recent(), n = next(), highlighted = highlight();
    if (live && t > end) { end = Math.ceil((t + 1) / 3600) * 3600; layout(); }
    $('scrub').value = scale.place(t);
    $('scrub').setAttribute('aria-valuetext', timecode(t));
    const text = timecode(t) + '<small>' + (playing ? 'Playing' : 'Paused') + ' · ×' +
      (playing ? +speed.toFixed(speed < 10 ? 1 : 0) : +$('rate').value) + '</small>';
    if (lastText !== text) { $('clock').innerHTML = lastText = text; }
    for (const lane of lanes) {
      const s = segmentAt(lane, t);
      if (lane.now !== s) { lane.now?.node.classList.toggle('now', false); s.node.classList.toggle('now', true); lane.now = s; }
    }
    if (highlighted !== active || completed !== e) {
      active = highlighted;
      completed = e;
      for (const ev of events) ev.mark.classList.toggle('active', ev === highlighted);
    }
    for (const tab of $('viewTabs').children || []) tab.setAttribute('aria-pressed', tab.dataset.view === $('view').value);
    const preview = selected && t < selected.t - 1e-6;
    const info = preview ? selected : describe?.(t,e) || e;
    const phase = info ? (preview ? 'Coming up · ' : '') + info.name + (info.owner ? ' · ' + info.owner : '') : 'Ready';
    if ($('phase').textContent !== phase) $('phase').textContent = phase;
    if ($('why').textContent !== (info?.why || '')) $('why').textContent = info?.why || '';
    $('next').disabled = !n || (preview && selected === events.at(-1) && !playing);
    const seconds = n ? Math.ceil(n.t - t) : 0;
    const remaining = seconds < 60 ? seconds + ' s' : Math.floor(seconds/60) + ' min ' + seconds%60 + ' s';
    const upcoming = n ? n.name + (n.owner ? ' · ' + n.owner : '') : live ? 'Orbit continues' : 'End of flight';
    const lead = n ? 'Next, in ' + remaining : '';
    if ($('nextUp').dataset.text !== upcoming + lead) {
      $('nextUp').dataset.text = upcoming + lead;
      const name = document.createElement('b'); name.textContent = upcoming;
      $('nextUp').replaceChildren(lead, name);
    }
  }
  function tick(dt, coast = false) {
    if (playing) {
      const t = time(), n = next(), e = recent();
      speed = +$('rate').value;
      let target = Math.min(clipEnd, live ? Infinity : end);
      if (checked('autospeed')) {
        const near = (e && t < e.t + (e.slow ?? 4)) || (n && n.t - t <= 4.001);
        speed = near ? Math.min(speed, e?.slowRate || 1) : coast && mode !== 'clip' ? Math.min(speed * 10, 3000) : speed;
        // Leave the pad gently: the view widens at a steady rate if speed grows with elapsed time.
        if (ramp) speed = Math.min(speed, Math.max(1, .3 * t));
        if (mode === 'clip') speed = 1;
        if (n && n.t - t > 4.001) target = Math.min(target, n.t - 4);
      }
      if (n && checked('autopause')) target = Math.min(target, n.t);
      const step = Math.min(dt * speed, Math.max(0,target - t));
      if (step > 0) advance(step);
      if ((!live && time() >= end - 1e-6) || time() >= clipEnd - 1e-6 ||
          (n && checked('autopause') && time() >= n.t - 1e-6)) play(false);
    }
    update();
  }
  $('play').onclick = () => {
    if (!playing && mode === 'clip' && (time() >= clipEnd - 1e-6 || !isFinite(clipEnd))) {
      jump(selected || next() || recent(),true); return;
    }
    if (!live && time() >= end - 1e-6) go(0);
    play(!playing);
  };
  $('prev').onclick = () => adjacent(-1);
  $('next').onclick = () => adjacent(1);
  $('mode').onchange = e => {
    setMode(e.target.value);
    if (mode === 'clip') jump(selected || next() || recent(),true);
  };
  $('scrub').oninput = e => go(scale.time(+e.target.value));
  $('scrub').onpointermove = e => {
    const x = Math.max(0, Math.min(1, (e.offsetX - 7) / $('rail').clientWidth)), at = scale.time(x);
    $('peek').hidden = false; $('peek').style.left = 100 * x + '%';
    $('peek').textContent = timecode(at) + '  ' + segmentAt(lanes[0], at).name;
  };
  $('scrub').onpointerleave = () => { $('peek').hidden = true; };
  addEventListener('keydown', e => {
    if ((e.target!==$('scrub') && /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.code === 'Space' && e.target.tagName !== 'BUTTON') { e.preventDefault(); $('play').click(); }
    if (e.key === 'Home') { e.preventDefault(); go(0); }
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault(); const d = e.key === 'ArrowRight' ? 1 : -1;
      if (e.shiftKey) adjacent(d); else go(time() + d);
    }
  });
  const highlight = () => selected && time() <= selected.t + .001 ? selected : recent();
  return {tick, configure, jump, go, play, moved, setMode, next, recent, highlight,
    get events(){return events;}, get auto(){return !manual && checked('director');},
    get playing(){return playing;}, get mode(){return mode;}};
}
