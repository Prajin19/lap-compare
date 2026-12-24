"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const svg = (tag, attrs = {}, text) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  return e;
};
const clock = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(3).padStart(6, "0")}`;
const key = (side) => el("span", { className: `key ${side || ""}` });
const ahead = (gap) => Math.abs(gap) < 0.0005 ? "Level" : `${(gap > 0 ? data.a : data.b).name} ahead by ${Math.abs(gap).toFixed(3)} s`;

let mode = "laps", chosen = false;   // chosen: the drivers were picked, not just defaults
const VIEWS = {                     // what each tab shows, and what it can be shown for
  laps: { main: "result", button: "Compare laps", usual: "Qualifying", fits: () => true, wait: "Loading both laps. The first time takes about 15 seconds." },
  qualifying: { main: "field", button: "Show qualifying", usual: "Qualifying", fits: (s) => /Qualifying|Shootout/.test(s.name), wait: "Loading qualifying. The first time takes about 5 seconds." },
  live: { main: "live", button: "Watch race", usual: "Race", fits: (s) => ["Race", "Sprint"].includes(s.name), wait: "Loading the race. The first time can take up to a minute." },
  teammates: { main: "season", button: "Show season", wait: "Loading a whole season. The first time can take a minute or two." },
  accuracy: { main: "accuracy", button: "Show accuracy", wait: "Loading the accuracy report." },
  race: { main: "race", button: "Show race", usual: "Race", fits: (s) => ["Race", "Sprint"].includes(s.name), wait: "Loading the race. The first time takes about 15 seconds." },
};
const MAINS = Object.values(VIEWS).map((v) => v.main);
let list = [], data = null, view = null, picked = null, cursor = null, asked = 0;

async function api(path, params) {
  let r;
  try { r = await fetch(`/api/${path}?` + new URLSearchParams(params)); }
  catch { throw new Error("Lap compare has stopped running. Start it again, then reload this page."); }
  const body = await r.json();
  if (!r.ok) throw new Error(body?.error || "That did not load. Try again.");
  return body;
}
function fill(select, options, wanted) {
  select.replaceChildren(...options.map(([value, text]) => el("option", { value, textContent: text })));
  if (options.some(([v]) => String(v) === String(wanted))) select.value = wanted;
}

/* choosing laps */
async function loadYear(want = {}) {
  if (["teammates", "accuracy"].includes(mode)) return;          // only the season matters
  list = await api("sessions", { year: $("year").value });
  list = list.filter(VIEWS[mode].fits);
  if (!list.length) throw new Error("Nothing has finished in this season yet. Pick an earlier season.");
  const events = [...new Set(list.map((s) => s.event))];
  const from = list.find((s) => String(s.key) === want.session) || list.find((s) => s.event === want.event);
  const qualifying = list.filter((s) => s.name === VIEWS[mode].usual).at(-1);
  fill($("event"), events.map((e) => [e, e]), (from || qualifying || list.at(-1)).event);
  await loadEvent(want);
}
async function loadEvent(want = {}) {
  const here = list.filter((s) => s.event === $("event").value);
  const best = here.find((s) => s.name === VIEWS[mode].usual) || here.at(-1);
  fill($("session"), here.map((s) => [s.key, s.name]), want.session || best.key);
  await loadDrivers(want);
}
async function loadDrivers(want = {}) {
  const before = [want.a || $("a").value, want.b || $("b").value];
  const people = await api("drivers", { session: $("session").value });
  if (!people.length) throw new Error("No drivers are listed for this session. Pick another one.");
  const options = people.map((d) => [d.number, d.name]);
  fill($("a"), options, before[0]);
  fill($("b"), options, before[1]);
  if ($("a").value === $("b").value && !(want.lap_a || want.lap_b)) $("b").selectedIndex = $("a").selectedIndex ? 0 : 1;
  await loadLaps("a", want.lap_a);
  await loadLaps("b", want.lap_b);
}
async function loadLaps(side, wanted) {
  if (mode !== "laps") return;
  const laps = await api("laps", { session: $("session").value, driver: $(side).value });
  fill($("lap_" + side), [["", "Fastest"], ...laps.map((l) => [l.lap, `${l.lap}: ${clock(l.time)}${l.tyre ? `, ${l.tyre}` : ""}${l.deleted ? ", deleted" : ""}`])], wanted);
}
async function run(work, message) {
  const mine = ++asked;
  const button = $("pick").querySelector("button");
  button.disabled = true;
  $("status").textContent = message;
  for (const id of MAINS) $(id).classList.add("loading");
  let problem = "";
  try { await work(() => mine === asked); } catch (e) { problem = e.message; }
  if (mine !== asked) return;
  $("status").textContent = problem;
  button.disabled = false;
  if (!problem) for (const id of MAINS) $(id).classList.remove("loading");
}
async function show(current) {
  const q = Object.fromEntries(["session", "a", "b", "lap_a", "lap_b"].map((k) => [k, $(k).value]).filter(([, v]) => v));
  const answer = await api("compare", q);
  if (!current()) return;
  data = answer;
  history.replaceState(null, "", "?" + new URLSearchParams({ year: $("year").value, ...q }));
  $("result").hidden = false;
  place = null;            // the old map no longer matches
  zoom(null);
  draw();
  resetReplay();
  resetHabits();
  $("share-status").textContent = "";
}

/* page */
function factsOf(d) {               // tyres, weather and penalties for one lap
  const facts = [];
  if (d.tyre) facts.push(d.tyre.age ? `${d.tyre.compound} tyres, ${d.tyre.age} ${d.tyre.age === 1 ? "lap" : "laps"} old` : `new ${d.tyre.compound} tyres`);
  if (d.weather) facts.push(`${d.weather.rain ? "wet" : "dry"}, track ${Math.round(d.weather.track)} °C`);
  if (d.deleted) facts.push("the stewards deleted this lap");
  return facts;
}
function draw() {
  const { a, b } = data, lead = data.gap.at(-1);
  $("title").textContent = data.title;
  const [won, lost] = lead >= 0 ? [a, b] : [b, a];
  $("headline").textContent = Math.abs(lead) < 0.0005 ? `${a.name} and ${b.name} set the same time` : `${won.name} was ${Math.abs(lead).toFixed(3)} s faster than ${lost.name}`;
  const row = (side, d) => el("tr", {}, el("td", {}, key(side), d.name), el("td", { textContent: d.lap }), ...d.sectors.map((s) => el("td", { textContent: s ? s.toFixed(3) : "none" })), el("td", { textContent: clock(d.time) }));
  $("sectors").replaceChildren(
    el("thead", {}, el("tr", {}, ...["Official times", "Lap", "Sector 1", "Sector 2", "Sector 3", "Lap time"].map((t) => el("th", { textContent: t })))),
    el("tbody", {}, row("a", a), row("b", b)));
  const setting = (side, d) => {
    const facts = factsOf(d);
    return facts.length ? [el("li", {}, key(side), `${d.name}: ${facts.join("; ")}`)] : [];
  };
  $("conditions").replaceChildren(...setting("a", a), ...setting("b", b));
  $("unlike").textContent = data.differences.length ? `Not like for like: ${data.differences.join(", and ")}.` : "";
  $("legend").replaceChildren(el("span", {}, key("a"), `${a.name} gained`), el("span", {}, key("b"), `${b.name} gained`), el("span", {}, key(), "Even"));
  $("sections").replaceChildren(...data.sections.map((s, i) => {
    const button = el("button", { type: "button", className: s.winner || "", onclick: () => zoom(picked === i ? null : i) }, el("i"), el("b", { textContent: s.label }), el("span", { textContent: s.text }));
    button.setAttribute("aria-pressed", "false");
    return el("li", {}, button);
  }));
  $("notes").replaceChildren(...[
    `The gap matches official timing at each timing line. Between them it is an estimate, usually good to about 0.05 s but sometimes 0.1 s out, so treat small gains as a hint.`,
    `Braking and throttle differences are only mentioned when they are bigger than the error in this data, about ${data.error_m} m here.`,
    ...data.notes].map((t) => el("li", { textContent: t })));
  drawMap();
  const every = data.distance.map((d, i) => i).filter((i) => i % 20 === 0);
  const heads = ["Distance (m)", `${a.name} km/h`, `${b.name} km/h`, "Gap (s)"];
  $("numbers").replaceChildren(el("thead", {}, el("tr", {}, ...heads.map((t) => el("th", { textContent: t })))),
    el("tbody", {}, ...every.map((i) => el("tr", {}, ...[Math.round(data.distance[i]), Math.round(a.speed[i]), Math.round(b.speed[i]), data.gap[i].toFixed(3)].map((t) => el("td", { textContent: t }))))));
}

/* track map */
let place = null, mapUnit = 1;
function spin(x, y) {               // turns the track the way it is usually shown
  const turn = data.track.rotation * Math.PI / 180, cos = Math.cos(turn), sin = Math.sin(turn);
  return [x * cos - y * sin, -(x * sin + y * cos)];
}
function drawMap() {
  const total = data.distance.at(-1);
  const pts = data.track.points.map(([x, y, s]) => [...spin(x, y), s]);
  const first = pts[0], last = pts.at(-1);
  const all = [[last[0], last[1], last[2] - total], ...pts, [first[0], first[1], first[2] + total]];
  place = (s) => {
    let hi = all.findIndex((p) => p[2] >= s);
    if (hi < 1) hi = hi === 0 ? 1 : all.length - 1;
    const p = all[hi - 1], q = all[hi], f = (s - p[2]) / ((q[2] - p[2]) || 1);
    return [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f];
  };
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const x0 = Math.min(...xs), y0 = Math.min(...ys), w = Math.max(...xs) - x0, h = Math.max(...ys) - y0;
  const box = $("map").getBoundingClientRect(), pad = 34;
  const unit = Math.max(w / Math.max(box.width - 2 * pad, 50), h / Math.max(box.height - 2 * pad, 50));
  mapUnit = unit;
  $("map").setAttribute("viewBox", `${x0 - pad * unit} ${y0 - pad * unit} ${w + 2 * pad * unit} ${h + 2 * pad * unit}`);
  const parts = data.sections.map((s, i) => {
    const line = [place(s.start), ...pts.filter((p) => p[2] > s.start && p[2] < s.end), place(s.end)];
    const path = svg("path", { d: "M" + line.map((p) => `${p[0].toFixed(0)} ${p[1].toFixed(0)}`).join("L"), "stroke-width": 9 * unit, stroke: `var(--${s.winner || "even"})` });
    path.append(svg("title", {}, `${s.label}: ${s.text}`));
    path.addEventListener("click", () => zoom(picked === i ? null : i));
    return path;
  });
  const taken = [];
  const names = data.track.corners.flatMap((c) => {
    const out = c.angle * Math.PI / 180, [x, y] = spin(c.x + Math.cos(out) * 20 * unit, c.y + Math.sin(out) * 20 * unit);
    if (taken.some(([p, q]) => Math.hypot(p - x, q - y) < 17 * unit)) return []; // no room on a small map
    taken.push([x, y]);
    return svg("text", { x, y, "font-size": 13 * unit }, c.number);
  });
  const [sx, sy] = place(0), [nx, ny] = place(total / 400), tilt = Math.atan2(ny - sy, nx - sx) * 180 / Math.PI;
  const start = svg("rect", { x: sx - 1.5 * unit, y: sy - 9 * unit, width: 3 * unit, height: 18 * unit, fill: "var(--ink)", transform: `rotate(${tilt} ${sx} ${sy})` });
  start.append(svg("title", {}, "Start and finish line"));
  const dot = svg("circle", { id: "dot", r: 7 * unit, fill: "var(--ink)", stroke: "var(--page)", "stroke-width": 2 * unit, visibility: "hidden" });
  $("map").replaceChildren(...parts, start, ...names, dot);
  mark();
}
function mark() {
  [...$("map").querySelectorAll("path")].forEach((p, i) => p.setAttribute("opacity", picked === null || picked === i ? 1 : .3));
  [...$("sections").querySelectorAll("button")].forEach((b, i) => b.setAttribute("aria-pressed", String(picked === i)));
}

/* charts */
const PLOTS = [
  { title: "Gap", height: 150, gap: true },
  { title: "Speed (km/h)", height: 240, field: "speed", ticks: [100, 200, 300], min: 40, max: 360 },
  { title: "Throttle (%)", height: 80, field: "throttle", ticks: [0, 100], min: 0, max: 100 },
  { title: "Brake", height: 50, field: "brake", ticks: [], min: 0, max: 100 },
  { title: "Gear", height: 100, field: "gear", ticks: [2, 4, 6, 8], min: 0, max: 8.5, step: true },
];
const LEFT = 48, RIGHT = 8;
let width = 0, crosses = [];
const across = (d) => LEFT + (d - view[0]) / (view[1] - view[0]) * (width - LEFT - RIGHT);

function zoom(i) {
  picked = i;
  cursor = null;
  const s = i === null ? null : data.sections[i];
  view = s ? [s.start, s.end] : [0, data.distance.at(-1)];
  $("range").textContent = s ? s.label : "Whole lap";
  $("whole").hidden = !s;
  drawCharts();
  mark();
  resetReplay();
}
function drawCharts() {
  width = $("plots").clientWidth;
  const seen = data.distance.map((d, i) => i).filter((i) => data.distance[i] >= view[0] && data.distance[i] <= view[1]);
  crosses = [];
  $("plots").replaceChildren(...PLOTS.map((p, n) => {
    const foot = n === PLOTS.length - 1 ? 24 : 4, h = p.height, s = svg("svg", { viewBox: `0 0 ${width} ${h + foot + 6}`, height: h + foot + 6, "aria-hidden": "true" });
    let { min, max, ticks } = p, label = String;
    if (p.gap) {
      const g = seen.map((i) => data.gap[i]);
      min = Math.min(0, ...g); max = Math.max(0, ...g);
      const room = Math.max((max - min) * .12, .01); min -= room; max += room;
      const step = [.01, .02, .05, .1, .2, .5, 1, 2, 5, 10, 20].find((x) => (max - min) / x <= 5) || 50;
      ticks = []; for (let k = Math.ceil(min / step); k * step <= max; k++) ticks.push(k * step);
      label = (v) => Math.abs(v).toFixed(step < .1 ? 2 : 1);
    }
    const up = (v) => 6 + h - (v - min) / (max - min) * h;
    for (const t of ticks) s.append(svg("line", { class: "grid", x1: LEFT, x2: width - RIGHT, y1: up(t), y2: up(t) }), svg("text", { x: LEFT - 8, y: up(t) + 4, "text-anchor": "end" }, label(t)));
    const line = (values) => "M" + seen.map((i, k) => {
      const x = across(data.distance[i]).toFixed(1), y = up(values[i]).toFixed(1);
      return p.step && k ? `H${x}V${y}` : `${k ? "L" : ""}${x} ${y}`;
    }).join("");
    if (p.gap) {
      const x1 = across(data.distance[seen[0]]), x2 = across(data.distance[seen.at(-1)]);
      const area = (f) => `${line(data.gap.map(f))}L${x2} ${up(0)}L${x1} ${up(0)}Z`;
      s.append(svg("path", { class: "fa", d: area((v) => Math.max(v, 0)) }), svg("path", { class: "fb", d: area((v) => Math.min(v, 0)) }), svg("path", { class: "lg", d: line(data.gap) }));
    } else s.append(svg("path", { class: "la", d: line(data.a[p.field]) }), svg("path", { class: "lb", d: line(data.b[p.field]) }));
    if (foot > 4) {
      const span = view[1] - view[0], step = [50, 100, 200, 500, 1000, 2000].find((x) => span / x <= Math.max(3, width / 110)) || 2000;
      for (let d = Math.ceil(view[0] / step) * step; d <= view[1]; d += step) s.append(svg("text", { x: across(d), y: h + 24, "text-anchor": across(d) > width - 40 ? "end" : "middle" }, `${d} m`));
    }
    const cross = svg("line", { class: "cross", y1: 6, y2: 6 + h, visibility: "hidden" });
    s.append(cross); crosses.push(cross);
    const title = p.gap ? `Gap in seconds: above the line ${data.a.name} is ahead, below it ${data.b.name}` : p.title;
    return el("div", { className: "plot" }, el("h3", { textContent: title }), s);
  }));
  point(cursor);
}
function point(i) {
  if (replay?.playing) return;       // the replay is using the readout
  cursor = i;
  const { a, b } = data, on = i !== null;
  for (const c of crosses) {
    c.setAttribute("visibility", on ? "visible" : "hidden");
    if (on) { const x = across(data.distance[i]); c.setAttribute("x1", x); c.setAttribute("x2", x); }
  }
  const dot = $("dot");
  if (dot) {
    dot.setAttribute("visibility", on ? "visible" : "hidden");
    if (on) { const [x, y] = place(data.distance[i]); dot.setAttribute("cx", x); dot.setAttribute("cy", y); }
  }
  const side = (k, d) => el("span", {}, key(k), ...(on ? [el("b", { textContent: `${Math.round(d.speed[i])} km/h` }), ` ${d.name}, gear ${d.gear[i]}, throttle ${Math.round(d.throttle[i])}%${d.brake[i] > 50 ? ", braking" : ""}`] : [d.name]));
  $("readout").replaceChildren(side("a", a), side("b", b), el("span", {}, on ? el("b", { textContent: ahead(data.gap[i]) }) : "Move over a chart to read the values"), on ? el("span", { textContent: `${Math.round(data.distance[i])} m` }) : "");
}
function nearest(d) {
  let best = 0;
  data.distance.forEach((x, i) => { if (Math.abs(x - d) < Math.abs(data.distance[best] - d)) best = i; });
  return best;
}

/* wiring */
$("plots").addEventListener("pointermove", (e) => {
  const x = (e.clientX - $("plots").getBoundingClientRect().left - LEFT) / (width - LEFT - RIGHT);
  point(nearest(view[0] + Math.min(1, Math.max(0, x)) * (view[1] - view[0])));
});
$("plots").addEventListener("pointerleave", () => point(null));
$("charts").addEventListener("keydown", (e) => {
  const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!move) return;
  e.preventDefault();
  const low = nearest(view[0]), high = nearest(view[1]);
  point(cursor === null ? low : Math.min(high, Math.max(low, cursor + move * (e.shiftKey ? 20 : 4))));
});
$("whole").onclick = () => zoom(null);
$("pick").onsubmit = (e) => { e.preventDefault(); run(go, VIEWS[mode].wait); };
const go = (current) => ({ laps: show, qualifying: showField, race: showRace, teammates: showSeason, accuracy: showAccuracy, live: (now) => showLive(now, wantedLap()) })[mode](current);
let firstLap = "";                  // a lap asked for in the address, used once
function wantedLap() { const lap = firstLap; firstLap = ""; return lap; }
function setMode(next) {
  stopReplay();
  stopLive();
  mode = next;
  for (const m in VIEWS) $("view-" + m).setAttribute("aria-pressed", String(m === mode));
  for (const l of document.querySelectorAll("#pick .lap")) l.hidden = mode !== "laps";
  for (const l of document.querySelectorAll("#pick .who")) l.hidden = ["qualifying", "teammates", "live"].includes(mode);
  for (const l of document.querySelectorAll("#pick .weekend")) l.hidden = mode === "teammates";
  $("pick").hidden = mode === "accuracy";        // it covers every race at once
  $("pick").querySelector("button").textContent = VIEWS[mode].button;
  for (const id of MAINS) $(id).hidden = true;
}
function openView(next, want) {
  setMode(next);
  run(async (current) => { await loadYear(want); await go(current); }, VIEWS[next].wait);
}
for (const m in VIEWS) $("view-" + m).onclick = () => { if (m !== mode) openView(m, { event: $("event").value, a: $("a").value, b: $("b").value }); };
$("year").onchange = () => run(() => loadYear(), "Loading the season.");
$("event").onchange = () => run(() => loadEvent(), "Loading the race.");
$("session").onchange = () => run(() => loadDrivers(), "Loading the drivers.");
for (const s of ["a", "b"]) $(s).onchange = () => { chosen = true; run(() => loadLaps(s), "Loading the laps."); };
let resized;
addEventListener("resize", () => { clearTimeout(resized); resized = setTimeout(() => { if (data && mode === "laps") { drawMap(); drawCharts(); if (replay?.time) drawReplay(); else drawCloseUp(); } if (race && mode === "race") drawRaceCharts(); }, 100); });

async function start() {
  const want = Object.fromEntries(new URLSearchParams(location.search));
  let about;
  try { about = await api("about", {}); } catch (e) { $("status").textContent = e.message; return; }
  $("about").textContent = about.note;
  fill($("year"), about.years.map((y) => [y, y]), want.year);
  chosen = !!(want.a && want.b);
  firstLap = want.lap || "";
  openView(want.view in VIEWS ? want.view : want.session ? "laps" : "race", want);      // older links to a lap have no view
}
