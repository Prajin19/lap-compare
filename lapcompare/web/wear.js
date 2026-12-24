"use strict";
/* Module 3: tyre wear. Drawn below the race charts from race.wear. */
let wearDots = [];

function drawWear() {
  const { fuel, reason, stints, compounds, story } = race.wear;
  const shown = !!fuel;
  for (const id of ["wear-readout", "wear-plot", "wear-table"]) $(id).hidden = !shown;
  $("wear-lead").textContent = shown ? story.join(" ") || "No clear difference in wear between these two drivers on the same tyre." : reason;
  wearDots = [];
  if (!shown) { $("wear-notes").replaceChildren(); return; }

  const side = (n) => n === race.a ? "a" : "b", who = (n) => racer(n).name;
  const rate = (s) => s.rate === null ? "not enough clear laps" : s.rate <= s.error ? `none measurable (±${s.error.toFixed(2)})` : `${s.rate.toFixed(2)} ±${s.error.toFixed(2)}`;
  const row = (...cells) => el("tr", {}, ...cells.map((c) => c instanceof Node ? el("td", {}, c) : el("td", { textContent: c })));
  const field = new Map(compounds.map((c) => [c.compound, c]));
  $("wear-table").replaceChildren(
    el("thead", {}, el("tr", {}, ...["Stint", "Laps", "Clear laps", "Wear (s a lap)", "Field average"].map((t) => el("th", { textContent: t })))),
    el("tbody", {}, ...stints.map((s) => row(el("span", {}, key(side(s.driver)), `${who(s.driver)} ${s.compound}`), `${s.start}–${s.end}`, s.points.length, rate(s), field.has(s.compound) ? field.get(s.compound).rate.toFixed(2) : "too few cars"))));
  $("wear-notes").replaceChildren(...[
    `Cars gain about ${fuel.per_lap.toFixed(3)} s a lap as fuel burns off and the track improves. That is estimated from every driver's stints in this race and taken out, so the chart shows lap times as if on the last lap's fuel.`,
    "Laps in traffic can look like wear. Lap 1, stops and safety car laps are left out.",
    `A stint needs 8 clear laps for a rate. The ± is the likely error.`].map((t) => el("li", { textContent: t })));

  const box = $("wear-plot"), w = box.clientWidth, h = 280, left = 48, right = 44, all = stints.flatMap((s) => s.points);
  if (!all.length) { box.replaceChildren(); return; }
  const ages = all.map((p) => p.age), times = all.map((p) => p.level).sort((p, q) => p - q);
  const old = Math.max(...ages) + 1, low = times[0] - .2, high = times.at(-1) + .2;
  const x = (v) => left + v / old * (w - left - right), y = (v) => 8 + (high - v) / (high - low) * (h - 40);
  const s = svg("svg", { viewBox: `0 0 ${w} ${h}`, height: h, "aria-hidden": "true" });
  const step = [.2, .5, 1, 2, 5].find((k) => (high - low) / k <= 6) || 10;
  for (let k = Math.ceil(low / step); k * step <= high; k++) s.append(svg("line", { class: "grid", x1: left, x2: w - right, y1: y(k * step), y2: y(k * step) }), svg("text", { x: left - 8, y: y(k * step) + 4, "text-anchor": "end" }, (k * step).toFixed(1)));
  const every = [1, 2, 5, 10].find((k) => old / k <= Math.max(3, w / 90)) || 20;
  for (let v = 0; v < old; v += every) s.append(svg("text", { x: x(v), y: h - 6, "text-anchor": "middle" }, v));
  for (const t of stints) for (const p of t.points) {
    const dot = svg("circle", { class: `d${side(t.driver)}`, cx: x(p.age), cy: y(p.level), r: 4 });
    s.append(dot);
    wearDots.push({ dot, x: x(p.age), y: y(p.level), p, t });
  }
  const labels = [];
  for (const t of stints.filter((t) => t.line)) {
    const [[g1, v1], [g2, v2]] = t.line;
    s.append(svg("line", { class: `l${side(t.driver)}`, x1: x(g1), y1: y(v1), x2: x(g2), y2: y(v2) }));
    labels.push({ x: x(g2) + 6, y: y(v2) + 4, text: `${who(t.driver)} ${(TYRES[t.compound] || TYRES.unknown)[0]}` });
  }
  labels.sort((p, q) => p.y - q.y).forEach((l, i) => {   // keep labels at the line ends from overlapping
    for (const o of labels.slice(0, i)) if (Math.abs(o.x - l.x) < 48 && l.y - o.y < 14) l.y = o.y + 14;
    s.append(svg("text", { class: "strong", x: Math.min(l.x, w - 40), y: l.y }, l.text));
  });
  box.replaceChildren(el("div", { className: "plot" }, el("h3", { textContent: "Fuel-corrected lap time in seconds, by tyre age in laps: a steeper line is faster wear" }), s));
  readWear(null);
}

function readWear(hit) {
  for (const d of wearDots) d.dot.classList.toggle("on", d === hit);
  $("wear-readout").replaceChildren(...(hit
    ? [el("span", {}, key(hit.t.driver === race.a ? "a" : "b"), el("b", { textContent: clock(hit.p.time) }), ` ${racer(hit.t.driver).name} on lap ${hit.p.lap}`), el("span", { textContent: `${hit.t.compound}, ${hit.p.age} laps old` }), el("span", { textContent: `${hit.p.level.toFixed(3)} s fuel-corrected` })]
    : [el("span", {}, key("a"), racer(race.a).name), el("span", {}, key("b"), racer(race.b).name), el("span", { textContent: "Move over a dot to read a lap" })]));
}
$("wear-plot").addEventListener("pointermove", (e) => {
  const box = $("wear-plot").querySelector("svg")?.getBoundingClientRect();
  if (!box || !wearDots.length) return;
  const far = (d) => Math.hypot(d.x - (e.clientX - box.left), d.y - (e.clientY - box.top));
  const near = wearDots.reduce((p, q) => far(q) < far(p) ? q : p);
  readWear(far(near) < 40 ? near : null);
});
$("wear-plot").addEventListener("pointerleave", () => race && readWear(null));
