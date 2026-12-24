"use strict";
/* Module 2: the race view. Uses the helpers in app.js. */
let race = null, raceLap = null, raceDraws = [];
const TYRES = { soft: ["S", "#dc3c3d", "#fff"], medium: ["M", "#f2c230", "#14202b"], hard: ["H", "#c9d2d9", "#14202b"], intermediate: ["I", "#0a8a1c", "#fff"], wet: ["W", "#6a4ce2", "#fff"], unknown: ["?", "#75828d", "#fff"] };
const racer = (n) => race.drivers.find((d) => d.number === n);
const place2 = (d) => d.status || `P${d.position}`;

async function showRace(current) {
  const q = { session: $("session").value };
  if (chosen) Object.assign(q, { a: $("a").value, b: $("b").value });
  const answer = await api("race", q);
  if (!current()) return;
  race = answer;
  $("a").value = race.a; $("b").value = race.b;
  history.replaceState(null, "", "?" + new URLSearchParams({ view: "race", year: $("year").value, session: q.session, a: race.a, b: race.b }));
  $("race").hidden = false;
  raceLap = null;
  drawRace();
}

function drawRace() {
  $("race-title").textContent = race.title;
  $("race-headline").textContent = race.headline.replace(/ s$/, "\u00a0s");
  $("race-story").replaceChildren(...race.story.map((t) => el("li", { textContent: t })));
  const notes = ["Gaps come from official lap times, so they are true at the line, to about 0.05 s, and say nothing about what happened between.",
    "A pass is marked only when it happened on track from lap 2 onwards. Places gained while the other car was stopping are left out.",
    ...race.drivers.filter((d) => d.penalty).map((d) => `${d.name}'s result includes a ${d.penalty} s penalty. The charts show the order on track.`), ...race.notes];
  $("race-notes").replaceChildren(...notes.map((t) => el("li", { textContent: t })));
  const a = racer(race.a), b = racer(race.b);
  const row = (i) => [i + 1, ...[a, b].flatMap((d) => [d.positions[i] ?? "", d.gap[i]?.toFixed(3) ?? "", d.times[i] ? clock(d.times[i]) : ""])];
  $("race-numbers").replaceChildren(
    el("thead", {}, el("tr", {}, ...["Lap", ...[a, b].flatMap((d) => [`${d.name} place`, `${d.name} gap (s)`, `${d.name} lap time`])].map((t) => el("th", { textContent: t })))),
    el("tbody", {}, ...Array.from({ length: race.laps }, (_, i) => el("tr", {}, ...row(i).map((t) => el("td", { textContent: t }))))));
  drawRaceCharts();
}

function drawRaceCharts() {
  const box = $("race-plots"), w = box.clientWidth, left = 48, right = 44;
  const x = (lap) => left + (lap / race.laps) * (w - left - right);
  const side = (d) => d.number === race.a ? "a" : d.number === race.b ? "b" : "";
  const back = [...race.drivers].sort((p, q) => !!side(p) - !!side(q));   // the two picked are drawn on top
  raceDraws = [];
  const chart = (title, height, draw) => {
    const s = svg("svg", { viewBox: `0 0 ${w} ${height}`, height, "aria-hidden": "true" });
    for (const c of race.cautions) {
      const band = svg("rect", { class: "caution", x: x(c.start - 1), y: 0, width: x(c.end) - x(c.start - 1), height });
      band.append(svg("title", {}, `${c.kind}, lap ${c.start}${c.end > c.start ? ` to ${c.end}` : ""}`));
      s.append(band);
    }
    draw(s);
    const cross = svg("line", { class: "cross", y1: 0, y2: height, visibility: "hidden" });
    s.append(cross); raceDraws.push(cross);
    return el("div", { className: "plot" }, el("h3", { textContent: title }), s);
  };
  const ticks = (s, y) => {
    const step = [1, 2, 5, 10, 20].find((k) => race.laps / k <= Math.max(3, w / 90));
    for (let n = step; n <= race.laps; n += step) s.append(svg("text", { x: x(n), y, "text-anchor": "middle" }, n === step ? `Lap ${n}` : n));
  };
  const winner = race.drivers[0];

  const gap = chart(`Gap to ${winner.name} in seconds: higher is further ahead`, 324, (s) => {
    const shown = [racer(race.a), racer(race.b)].flatMap((d) => d.gap);
    const low = Math.min(0, ...shown), high = Math.max(20, ...shown), room = (high - low) * .06;
    const y = (v) => 8 + (v - low + room) / (high - low + 2 * room) * 288;
    const step = [5, 10, 20, 50, 100, 200, 500].find((k) => (high - low) / k <= 6) || 1000;
    for (let v = Math.ceil(low / step) * step; v <= high; v += step) s.append(svg("line", { class: "grid", x1: left, x2: w - right, y1: y(v), y2: y(v) }), svg("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v ? (v > 0 ? `+${v}` : `−${-v}`) : "0"));
    const clip = svg("clipPath", { id: "gapclip" }); clip.append(svg("rect", { x: left, y: 8, width: w - left - right, height: 288 }));
    const lines = svg("g", { "clip-path": "url(#gapclip)" });
    for (const d of back) if (d.gap.length) lines.append(svg("path", { class: side(d) ? `l${side(d)}` : "other", d: "M" + d.gap.map((v, i) => `${x(i + 1).toFixed(1)} ${y(v).toFixed(1)}`).join("L") }));
    s.append(clip, lines);
    ticks(s, 318);
  });

  const size = race.drivers.length;
  const places = chart("Position: circles mark passes on track", size * 18 + 34, (s) => {
    const y = (p) => 4 + (p - .5) * 18;
    for (const p of [1, 5, 10, 15, 20]) if (p <= size) s.append(svg("line", { class: "grid", x1: left, x2: w - right, y1: y(p), y2: y(p) }), svg("text", { x: left - 8, y: y(p) + 4, "text-anchor": "end" }, `P${p}`));
    for (const d of back) {
      const start = d.grid ? [[0, d.grid]] : [];
      const pts = [...start, ...d.positions.map((p, i) => [i + 1, p])];
      if (!pts.length) continue;
      s.append(svg("path", { class: side(d) ? `l${side(d)}` : "other", d: "M" + pts.map(([n, p]) => `${x(n).toFixed(1)} ${y(p)}`).join("L") }));
      if (d.positions.length === race.laps || !d.status) s.append(svg("text", { class: side(d) ? "strong" : "", x: x(d.positions.length) + 6, y: y(d.positions.at(-1)) + 4 }, d.name));
    }
    for (const p of race.passes) {
      const d = racer(p.by), at = d.positions[p.lap - 1];
      if (!side(d) || !at) continue;
      const dot = svg("circle", { class: `pass ${side(d)}`, cx: x(p.lap), cy: y(at), r: 5 });
      dot.append(svg("title", {}, `Lap ${p.lap}: ${d.name} passed ${racer(p.on)?.name ?? p.on}`));
      s.append(dot);
    }
    ticks(s, size * 18 + 28);
  });

  const stints = chart("Tyres and stops, in finishing order", size * 24 + 30, (s) => {
    race.drivers.forEach((d, i) => {
      const y = 4 + i * 24;
      if (side(d)) s.append(svg("rect", { class: `row ${side(d)}`, x: 0, y: y + 1, width: 4, height: 18 }));
      s.append(svg("text", { class: side(d) ? "strong" : "", x: 8, y: y + 14 }, d.name));
      for (const t of d.stints) {
        const [letter, fill, ink] = TYRES[t.compound] || TYRES.unknown, x1 = x(t.start - 1), wide = x(t.end) - x1 - 2;
        if (wide <= 0) continue;
        const bar = svg("rect", { x: x1, y: y + 1, width: wide, height: 18, rx: 2, fill });
        bar.append(svg("title", {}, `${d.name}: ${t.compound}, laps ${t.start} to ${t.end}${t.age ? `, ${t.age} laps old when fitted` : ""}`));
        s.append(bar);
        if (wide > 14) s.append(svg("text", { x: x1 + 5, y: y + 14, style: `fill:${ink}` }, wide > 40 ? `${letter} ${t.end - t.start + 1}` : letter));
      }
      if (d.status && d.positions.length < race.laps) s.append(svg("text", { x: x(d.positions.length) + 6, y: y + 14 }, d.status));
    });
    ticks(s, size * 24 + 24);
  });
  const used = [...new Set(race.drivers.flatMap((d) => d.stints.map((t) => t.compound)))];
  const legend = el("p", { className: "tyres" }, ...used.map((c) => { const [letter, fill, ink] = TYRES[c] || TYRES.unknown; const chip = el("b", { textContent: letter }); chip.style.cssText = `background:${fill};color:${ink}`; return el("span", {}, chip, c); }), "The number is laps on that set.");
  const flags = race.cautions.length ? [el("p", { className: "tyres" }, "Shaded: " + race.cautions.map((c) => `${c.kind.toLowerCase()}, lap ${c.start}${c.end > c.start ? `–${c.end}` : ""}`).join("; "))] : [];
  box.replaceChildren(...flags, gap, places, stints, legend);
  raceDraws.x = x;
  drawWear();
  readLap(raceLap);
}

function readLap(n) {
  raceLap = n;
  for (const c of raceDraws) {
    c.setAttribute("visibility", n ? "visible" : "hidden");
    if (n) { c.setAttribute("x1", raceDraws.x(n)); c.setAttribute("x2", raceDraws.x(n)); }
  }
  const a = racer(race.a), b = racer(race.b);
  const one = (s, d) => {
    if (!n) return el("span", {}, key(s), `${d.name} ${place2(d)}`);
    if (n > d.positions.length) return el("span", {}, key(s), `${d.name} ${d.status || "a lap down"}`);
    const tyre = d.stints.find((t) => t.start <= n && n <= t.end), stop = d.stops.find((t) => t.lap === n);
    return el("span", {}, key(s), el("b", { textContent: `P${d.positions[n - 1]}` }), ` ${d.name}${d.times[n - 1] ? ", " + clock(d.times[n - 1]) : ""}${tyre ? ", " + tyre.compound : ""}${stop ? ", stopped" : ""}`);
  };
  const both = n && n <= a.gap.length && n <= b.gap.length, d = both ? b.gap[n - 1] - a.gap[n - 1] : 0;
  $("race-readout").replaceChildren(one("a", a), one("b", b),
    el("span", {}, n ? (both ? el("b", { textContent: `${(d >= 0 ? a : b).name} ahead by ${Math.abs(d).toFixed(3)} s` }) : "") : "Move over a chart to read a lap"),
    n ? el("span", { textContent: `Lap ${n}` }) : "");
}

$("race-plots").addEventListener("pointermove", (e) => {
  if (!race) return;
  const px = e.clientX - $("race-plots").getBoundingClientRect().left, x0 = raceDraws.x(0), x1 = raceDraws.x(race.laps);
  readLap(Math.min(race.laps, Math.max(1, Math.round((px - x0) / (x1 - x0) * race.laps))));
});
$("race-plots").addEventListener("pointerleave", () => race && readLap(null));
$("race-charts").addEventListener("keydown", (e) => {
  const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!move || !race) return;
  e.preventDefault();
  readLap(Math.min(race.laps, Math.max(1, (raceLap ?? 0) + move)));
});
