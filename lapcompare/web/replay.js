"use strict";
/* Module 4: lap replay. Two cars set off together; uses the map and charts in app.js. */
let replay = null;       // { run, time, playing, last, pause }
const REST_MS = 900;     // a breath at the end before a section loops

function resetReplay() {
  stopReplay();
  if (!data || !view) return;
  replay = { run: runFor(data.distance, data.a.clock, data.b.clock, view[0], view[1]), time: 0, playing: false, last: 0, pause: 0 };
  $("replay-time").max = replay.run.length;
  $("replay-title").textContent = picked === null ? "Replay the lap" : `Replay ${data.sections[picked].label}`;
  hideReplay();
  drawCloseUp();
}
function hideReplay() {
  for (const e of document.querySelectorAll(".replay-mark")) e.remove();
  $("replay-time").value = 0;
  $("replay-clock").textContent = "0.0 s";
}
function stopReplay() {
  if (replay) replay.playing = false;
  $("replay-play").textContent = "Play";
}
function playReplay() {
  if (!replay) return;
  if (replay.time >= replay.run.length) replay.time = 0;
  replay.playing = true;
  replay.last = 0;
  replay.pause = 0;
  $("replay-play").textContent = "Pause";
  requestAnimationFrame(tick);
}
function tick(now) {
  if (!replay?.playing) return;
  const passed = replay.last ? Math.min(now - replay.last, 100) : 0;   // no jump after the tab was hidden
  replay.last = now;
  if (replay.time >= replay.run.length) {
    if (picked === null) { stopReplay(); return; }
    replay.pause += passed;
    if (replay.pause > REST_MS) { replay.pause = 0; replay.time = 0; }
  } else replay.time = Math.min(replay.run.length, replay.time + passed / 1000 * Number($("replay-speed").value));
  drawReplay();
  requestAnimationFrame(tick);
}

/** An SVG mark kept between frames, made the first time it is needed. */
function markIn(parent, id, tag, attrs) {
  let e = parent.querySelector(`[data-mark="${id}"]`);
  if (!e) { e = svg(tag, { ...attrs, "data-mark": id }); e.classList.add("replay-mark"); parent.append(e); }
  return e;
}
function drawReplay() {
  if (!replay || !place) return;
  const { run, time } = replay, now = run.at(time);
  $("replay-time").value = time;
  $("replay-clock").textContent = `${time.toFixed(1)} s`;
  for (const side of ["a", "b"]) {
    const at = now[side], total = data.distance.at(-1);
    const [x, y] = place(at), [x2, y2] = place(Math.min(total, at + total / 500)), [x1, y1] = place(Math.max(0, at - total / 500));
    const long = Math.hypot(x2 - x1, y2 - y1) || 1, off = (side === "a" ? 1 : -1) * 8 * mapUnit;   // one car each side of the line
    const dot = markIn($("map"), side, "circle", { r: 7 * mapUnit, fill: `var(--${side})`, stroke: "var(--ink)", "stroke-width": 2 * mapUnit });
    dot.setAttribute("cx", x + (y2 - y1) / long * off);
    dot.setAttribute("cy", y - (x2 - x1) / long * off);
    crosses.forEach((c) => {
      const line = markIn(c.parentNode, side, "line", { class: `l${side}`, y1: c.getAttribute("y1"), y2: c.getAttribute("y2"), "stroke-dasharray": "4 3" });
      line.setAttribute("x1", across(at)); line.setAttribute("x2", across(at));
    });
  }
  drawCloseUp(now);
  const car = (side, d) => {
    const i = nearest(now[side]);
    return el("span", {}, key(side), el("b", { textContent: `${Math.round(d.speed[i])} km/h` }), ` ${d.name}, gear ${d.gear[i]}, throttle ${Math.round(d.throttle[i])}%${d.brake[i] > 50 ? ", braking" : ""}`);
  };
  const lead = Math.abs(now.gap) < .0005 ? "Level" : `${(now.gap > 0 ? data.a : data.b).name} ahead by ${Math.abs(now.gap).toFixed(3)} s`;
  $("readout").replaceChildren(car("a", data.a), car("b", data.b), el("span", {}, el("b", { textContent: lead })), el("span", { textContent: picked === null ? "at the same moment" : "since entering this section" }));
  const done = Math.max(now.a, now.b) >= run.end;     // the first car waits at the line, so metres mean nothing
  $("replay-gap").textContent = `${lead}${picked === null ? "" : " in this section"}${done ? (picked === null ? " at the finish" : "") : `, ${Math.abs(now.apart).toFixed(0)} m apart`}`;
}

/** The stretch of track around both cars, drawn to scale. */
function drawCloseUp(now = replay.run.at(0)) {
  const box = $("closeup"), w = box.clientWidth, h = 92;
  if (!w) return;
  const metres = Math.max(80, replay.run.widest * 1.5), scale = w / metres, middle = (now.a + now.b) / 2;
  const x = (d) => w / 2 + (d - middle) * scale, total = data.distance.at(-1), from = middle - metres / 2, to = middle + metres / 2;
  const s = svg("svg", { viewBox: `0 0 ${w} ${h}`, height: h, "aria-hidden": "true" });
  s.append(svg("rect", { class: "road", x: x(Math.max(0, from)), y: 20, width: (Math.min(total, to) - Math.max(0, from)) * scale, height: 52 }));
  const step = metres > 200 ? 50 : 10;
  for (let d = Math.ceil(Math.max(0, from) / step) * step; d <= Math.min(total, to); d += step) s.append(svg("line", { class: "tick", x1: x(d), x2: x(d), y1: 44, y2: 48 }));
  for (const [d, text] of [[0, "Start"], [total, "Finish"], ...data.track.corners.map((c) => [c.distance, `Turn ${c.number}`])]) {
    if (d < from || d > to) continue;
    s.append(svg("line", { class: "cross", x1: x(d), x2: x(d), y1: 20, y2: 72 }), svg("text", { x: Math.min(w - 24, Math.max(24, x(d))), y: 14, "text-anchor": "middle" }, text));
  }
  const long = Math.max(14, 5.5 * scale);        // about the length of an F1 car
  for (const [side, y] of [["a", 26], ["b", 52]]) {
    const nose = x(now[side]);
    s.append(svg("path", { fill: `var(--${side})`, d: `M${nose} ${y + 7}L${nose - long * .35} ${y}H${nose - long}V${y + 14}H${nose - long * .35}Z` }),
      svg("text", { class: "strong", x: Math.max(4, nose - long - 6), y: y + 11, "text-anchor": nose - long < 44 ? "start" : "end" }, data[side].name));
  }
  s.append(svg("text", { x: 0, y: h - 4 }, `${Math.round(metres)} m of track, marked every ${step} m`));
  box.replaceChildren(s);
}

$("replay-play").onclick = () => replay?.playing ? stopReplay() : playReplay();
$("replay-time").oninput = () => { if (!replay) return; stopReplay(); replay.time = Number($("replay-time").value); drawReplay(); };
