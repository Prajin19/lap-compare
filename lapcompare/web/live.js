"use strict";
/* Module 10: the live race page. The first part has no page code, so it can be tested alone. */

/** How far behind the newest data the cars are drawn, in race seconds, so there is always a next position. */
const delayFor = (speed) => .6 + .35 * speed;

/** The race time to draw at `now` (ms), from the last frame received at `at`. */
function raceTime(frame, now, before) {
  const since = Math.min((now - frame.at) / 1000, .6);      // if frames stop coming, so do the cars
  return Math.max(before, frame.t + since * frame.speed - delayFor(frame.speed));
}

/** Where a car is at time `t`, from a flat list of time, x, y. */
function carAt(path, t) {
  if (!path.length) return null;
  let i = 0;
  while (i + 3 < path.length && path[i + 3] <= t) i += 3;
  if (i + 3 >= path.length || t <= path[i] || path[i + 3] - path[i] > 5) return [path[i + 1], path[i + 2]];
  const f = (t - path[i]) / (path[i + 3] - path[i]);
  return [path[i + 1] + (path[i + 4] - path[i + 1]) * f, path[i + 2] + (path[i + 5] - path[i + 2]) * f];
}

function dropOld(path, t) {
  let n = 0;
  while (n + 3 < path.length && path[n + 3] <= t) n += 3;
  path.splice(0, n);
}

/** Milliseconds to wait before trying to reconnect, a little longer each time; null means give up. */
const retryAfter = (tries) => [500, 1000, 2000, 4000, 8000, 8000][tries] ?? null;

/** What was wrong with the signal, and what was done about it. */
function repairText(s) {
  const many = (n, one, more) => `${n.toLocaleString("en")} ${n === 1 ? one : more}`;
  const parts = [];
  if (s.repeated) parts.push(`${many(s.repeated, "repeated message", "repeated messages")} ignored`);
  if (s.late) parts.push(`${many(s.late, "late one", "late ones")} put in order`);
  if (s.recovered) parts.push(`${many(s.recovered, "missing one", "missing ones")} recovered`);
  if (s.outages) parts.push(`${many(s.outages, "outage", "outages")} survived`);
  return parts.length ? `Signal repairs: ${parts.join(", ")}.` : "";
}

const gapText = (gap, leader) => leader ? "Leader" : typeof gap === "number" ? `+${gap.toFixed(1)}` : gap || "";

/* page: uses the helpers in app.js, and TYRES in race.js, fitTrack and placeNumber in share.js */
let live = null;                // the race being watched
let followed = new Set();       // drivers named on the map
const MAP = { width: 700, height: 560 };

function stopLive() {
  if (!live) return;
  live.stream?.close();
  clearTimeout(live.retry);
  cancelAnimationFrame(live.drawing);
  if (live.id && !live.over) navigator.sendBeacon("/api/live/set", JSON.stringify({ id: live.id, stop: true }));
  live = null;
}

function showLive(current, lap = "") {
  stopLive();
  const session = $("session").value, asked = { session, speed: $("live-speed").value, signal: $("live-signal").value, ...(lap && { lap }) };
  const mine = live = { session, paused: false, cars: {}, dots: {}, shown: 0, frame: null, over: false, tries: 0, lap: 0 };
  return new Promise((done, failed) => {
    const end = (message) => {
      mine.stream.close();
      mine.over = true;
      $("live-play").disabled = true;
      if (mine.frame) $("live-note").textContent = message; else { live = null; failed(new Error(message)); }
    };
    const on = (stream, kind, act) => stream.addEventListener(kind, (e) => { if (live === mine && mine.stream === stream) act(JSON.parse(e.data)); else stream.close(); });
    const open = (params) => {
      const stream = mine.stream = new EventSource("/api/live?" + new URLSearchParams(params));
      on(stream, "hello", (hello) => Object.assign(mine, hello));
      on(stream, "frame", (frame) => {
        if (!mine.frame) {
          if (!current()) { stopLive(); return done(); }
          history.replaceState(null, "", "?" + new URLSearchParams({ view: "live", year: $("year").value, session, ...(lap && { lap }) }));
          openLive(mine, frame, lap);
          done();
        }
        mine.tries = 0;
        mine.lap = frame.state.lap;
        mine.frame = { t: frame.t, speed: frame.speed, at: performance.now() };
        for (const n in frame.cars) (mine.cars[n] ||= []).push(...frame.cars[n]);
        drawOrder(frame.state);
        $("live-repairs").textContent = repairText(frame.signal);
        if (frame.done) end("The race is over. Choose a lap to watch it again.");
        else $("live-note").textContent = frame.signal.lost ? "No signal. This is the race as it was when the signal stopped."
          : frame.signal.loading ? "Loading the next part of the race."
          : frame.missing.length ? `Could not be loaded: ${frame.missing.join(", ")}.` : "";
      });
      on(stream, "problem", (p) => end(p.error));
      on(stream, "gone", () => {      // the app was restarted: start again from the same lap
        const from = mine.lap > 1 ? String(Math.min(mine.lap, mine.laps)) : "";
        run((now) => showLive(now, from), VIEWS.live.wait);
      });
      stream.onerror = () => {
        if (live !== mine || mine.stream !== stream || mine.over) return;
        stream.close();
        const wait = mine.frame && retryAfter(mine.tries++);
        if (!wait) return end("Lap compare has stopped running. Start it again, then reload this page.");
        $("live-note").textContent = "The connection was lost. Reconnecting.";
        mine.retry = setTimeout(() => { if (live === mine) open({ resume: mine.id }); }, wait);
      };
    };
    open(asked);
  });
}

function openLive(race, frame, lap) {
  $("live").hidden = false;
  $("live-title").textContent = race.title;
  fill($("live-lap"), [["", "The start"], ...Array.from({ length: race.laps - 1 }, (_, i) => [i + 2, `Lap ${i + 2}`])], lap);
  $("live-play").disabled = false;
  $("live-play").textContent = "Pause";
  followed = new Set(frame.state.order.slice(0, 3).map((d) => d.number));
  drawTrack(race);
  const tick = () => { if (live !== race) return; moveCars(performance.now()); race.drawing = requestAnimationFrame(tick); };
  race.drawing = requestAnimationFrame(tick);
}

function drawTrack(race) {
  const map = $("live-map"), t = race.track;
  $("live-figure").hidden = !t;
  if (!t) return;
  const turn = t.rotation * Math.PI / 180, cos = Math.cos(turn), sin = Math.sin(turn);
  const spun = (x, y) => [x * cos - y * sin, -(x * sin + y * cos)];
  const points = t.points.map((p) => spun(...p)), fit = fitTrack(points, { x: 44, y: 44, width: MAP.width - 88, height: MAP.height - 88 });
  race.put = (x, y) => fit(...spun(x, y));
  const line = points.map((p) => fit(...p)), taken = [];
  const numbers = t.corners.flatMap((c) => {
    const here = race.put(c.x, c.y), a = c.angle * Math.PI / 180, out = race.put(c.x + Math.cos(a) * 1000, c.y + Math.sin(a) * 1000);
    const spot = placeNumber(here, Math.atan2(out[1] - here[1], out[0] - here[0]), line, taken);
    if (!spot) return [];
    taken.push(spot);
    return svg("text", { x: spot[0], y: spot[1], class: "corner" }, c.number);
  });
  map.setAttribute("viewBox", `0 0 ${MAP.width} ${MAP.height}`);
  map.replaceChildren(svg("path", { class: "road", d: `M${line.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join("L")}Z` }), ...numbers);
  race.dots = {};
}

function moveCars(now) {
  if (!live?.frame || !live.put) return;
  const t = live.shown = raceTime(live.frame, now, live.shown);
  for (const n in live.cars) {
    dropOld(live.cars[n], t);
    const at = carAt(live.cars[n], t), dot = live.dots[n];
    if (!at || !dot) continue;
    const [x, y] = live.put(...at);
    dot.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
    dot.removeAttribute("visibility");
  }
}

function drawOrder(state) {
  const text = (id, value) => { if ($(id).textContent !== value) $(id).textContent = value; };
  text("live-headline", state.headline);
  text("live-status", state.status);
  $("live-status").dataset.kind = /safety|Yellow/.test(state.status) ? "care" : state.status === "Red flag" ? "stop" : "";
  text("live-lapnow", state.lap ? `Lap ${state.lap}` : "");
  text("live-fastest", state.fastest ? `Fastest lap: ${state.fastest.name}, ${clock(state.fastest.time)} on lap ${state.fastest.lap}` : "");
  const body = $("live-order").tBodies[0];
  for (const [i, d] of state.order.entries()) {
    let row = live.rows?.[d.number];
    if (!row) {
      row = el("tr", {}, ...["place", "who", "gap", "ahead", "last", "tyre", "stops"].map((c) => el("td", { className: c })));
      const button = el("button", { type: "button", onclick: () => { followed.has(d.number) ? followed.delete(d.number) : followed.add(d.number); showNames(); } }, el("i"), d.name);
      button.firstChild.style.background = d.colour ? `#${d.colour}` : "var(--even)";
      button.title = d.team;
      row.cells[1].append(button);
      (live.rows ||= {})[d.number] = row;
      if (live.put) {
        const dot = live.dots[d.number] = svg("g", { visibility: "hidden", class: "car" });
        dot.append(svg("circle", { r: 9, fill: d.colour ? `#${d.colour}` : "var(--even)" }), svg("text", { x: 13, y: 5 }, d.name));
        $("live-map").append(dot);
      }
    }
    const [letter, fillWith, ink] = TYRES[d.tyre] || ["", "transparent", "inherit"], leader = i === 0;
    const cells = [d.out ? "–" : d.position ?? "", null, d.out ? "Stopped" : gapText(d.gap, leader), d.out || leader ? "" : gapText(d.interval), d.last ? clock(d.last) : "", null, String(d.stops)];
    cells.forEach((v, c) => { if (v !== null && row.cells[c].textContent !== String(v)) row.cells[c].textContent = v; });
    const tyre = `${letter} ${d.age ?? ""}`;
    if (row.dataset.tyre !== tyre) {
      row.dataset.tyre = tyre;
      const badge = el("b", { textContent: letter, title: d.tyre || "" });
      badge.style.cssText = `background:${fillWith};color:${ink}`;
      row.cells[5].replaceChildren(...(letter ? [badge, ` ${d.age}`] : []));
    }
    row.classList.toggle("out", d.out);
    live.dots[d.number]?.classList.toggle("out", d.out);
    if (body.rows[i] !== row) body.insertBefore(row, body.rows[i] || null);      // only rows that moved
  }
  while (body.rows.length > state.order.length) body.lastChild.remove();
  showNames();
  drawRejoins(state.pit);
  const news = state.news.map((n) => `${new Date(n.at * 1000).toISOString().slice(11, 19)} ${n.text}`), key = news.join("|");
  if (live.news !== key) {
    live.news = key;
    $("live-news").replaceChildren(...news.map((t) => el("li", {}, el("time", { textContent: t.slice(0, 8) }), t.slice(9))));
  }
}

function showNames() {
  for (const n in live.rows) {
    const on = followed.has(Number(n));
    live.rows[n].cells[1].firstChild.setAttribute("aria-pressed", String(on));
    live.dots[n]?.classList.toggle("named", on);
  }
}

/** What a stop costs and how that is known, or why nothing can be predicted. */
function costText({ cost, why }) {
  if (!cost) return { slow: "Nothing is predicted while the race is behind a safety car or stopped, because a stop then costs much less.",
    start: "Predictions start on lap 2.", over: "The race is over." }[why] || "The cost of a stop is not known here until the first stop has been made.";
  const stops = `${cost.stops} ${cost.stops === 1 ? "stop" : "stops"}`;
  return `A stop costs about ${cost.seconds.toFixed(1)} s here, going by ${stops} in ${cost.source === "race" ? "this race" : "last year's race"}.`;
}

/** What a driver would find on rejoining. Following within 2 seconds costs time. */
function rejoinText({ ahead, behind }) {
  if (ahead && ahead.gap < 2) return `Traffic: ${ahead.name}`;
  return behind && behind.gap < 2 ? `Just ahead of ${behind.name}` : "Clear track";
}

function drawRejoins(pit) {
  const text = costText(pit), key = JSON.stringify(pit.rejoin);
  if ($("live-cost").textContent !== text) $("live-cost").textContent = text;
  if (live.rejoins === key) return;
  live.rejoins = key;
  $("live-rejoin").hidden = !pit.rejoin.length;
  const beside = (o) => (o ? `${o.name}, ${o.gap.toFixed(1)} s` : "Nobody");
  $("live-rejoin").tBodies[0].replaceChildren(...pit.rejoin.map((r) => el("tr", {}, ...[
    ["who", r.name], ["place", `P${r.place - r.lost}`], ["then", `P${r.place}`], ["ahead", beside(r.ahead)], ["behind", beside(r.behind)], ["find", rejoinText(r)],
  ].map(([c, v]) => el("td", { className: c, textContent: v })))));
}

async function setLive(change) {
  if (!live?.id || live.over) return;
  try {
    const r = await fetch("/api/live/set", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: live.id, ...change }) });
    if (!r.ok) throw new Error();
  } catch { $("live-note").textContent = "That could not be changed. Start the race again."; }
}

if (typeof module !== "undefined") module.exports = { carAt, dropOld, raceTime, delayFor, gapText, retryAfter, repairText, costText, rejoinText };
else {
  $("live-play").onclick = () => {
    live.paused = !live.paused;
    $("live-play").textContent = live.paused ? "Play" : "Pause";
    setLive({ speed: live.paused ? 0 : Number($("live-speed").value) });
  };
  $("live-speed").onchange = () => { if (live && !live.paused) setLive({ speed: Number($("live-speed").value) }); };
  $("live-signal").onchange = () => { if (live) setLive({ signal: $("live-signal").value }); };
  $("live-lap").onchange = () => { const lap = $("live-lap").value; run((current) => showLive(current, lap), VIEWS.live.wait); };
  addEventListener("pagehide", stopLive);
}
