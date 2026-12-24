"use strict";
// Run with: node --test tests/share.test.js
const test = require("node:test"), assert = require("node:assert");
const { SIZE, PANEL, wrapText, layoutCard, fitTrack, placeNumber, pictureName } = require("../lapcompare/web/share.js");

const measure = (text, size) => text.length * size * .55;      // stands in for a real font
const card = (more = {}) => ({
  title: "2025 Bahrain Grand Prix, Qualifying", headline: "NOR was 0.145 s faster than VER", warning: "",
  drivers: [{ side: "a", name: "NOR", time: "1:29.841", facts: "new soft tyres; dry, track 30 °C" }, { side: "b", name: "VER", time: "1:29.986", facts: "new soft tyres; dry, track 30 °C" }], ...more });
const words = (items) => items.map((i) => i.text).join(" ");

function checkFits(items) {
  for (const i of items) {
    const w = measure(i.text, i.size), left = i.right ? i.x - w : i.x;
    assert.ok(left >= 0 && left + w <= PANEL.x, `"${i.text}" runs into the map`);
    assert.ok(i.y - i.size >= 0 && i.y <= SIZE.height, `"${i.text}" is off the picture`);
  }
  for (const [n, p] of items.entries()) for (const q of items.slice(n + 1)) {
    const span = (i) => { const w = measure(i.text, i.size); return i.right ? [i.x - w, i.x] : [i.x, i.x + w]; };
    const [a, b] = span(p), [c, d] = span(q);
    const apart = b <= c || d <= a || p.y <= q.y - q.size || q.y <= p.y - p.size;
    assert.ok(apart, `"${p.text}" overlaps "${q.text}"`);
  }
}

test("wraps between words and keeps every word", () => {
  const lines = wrapText("one two three four", 9, (t) => t.length);
  assert.deepEqual(lines, ["one two", "three", "four"]);
  assert.deepEqual(wrapText("", 9, (t) => t.length), []);
  assert.deepEqual(wrapText("unbreakableword a", 5, (t) => t.length), ["unbreakableword", "a"]);
});

test("puts everything on the picture without overlaps", () => {
  const items = layoutCard(card(), measure).texts;
  checkFits(items);
  for (const part of ["2025 Bahrain", "NOR was 0.145 s", "1:29.841", "1:29.986", "OpenF1", "estimate"]) assert.ok(words(items).includes(part), part);
});

test("a long warning is shown in full, by making the text smaller", () => {
  const warning = "Not like for like: " + "NOR had new soft tyres and VER had medium tyres that were 23 laps old, and ".repeat(4) + "VER's lap was deleted by the stewards.";
  const facts = "medium tyres, 23 laps old; wet, track 30 °C; the stewards deleted this lap";
  const full = card({ warning, headline: "NOR lap 12 and VER lap 47 set the same time" });
  full.drivers.forEach((d) => { d.facts = facts; });
  const items = layoutCard(full, measure).texts;
  checkFits(items);
  assert.ok(words(items).includes(warning));
  assert.ok(Math.min(...items.map((i) => i.size)) >= 14, "still readable");
});

test("a driver without tyre or weather details leaves no gap", () => {
  const plain = card(); plain.drivers.forEach((d) => { d.facts = ""; });
  const items = layoutCard(plain, measure).texts;
  checkFits(items);
  assert.ok(items.every((i) => i.text));
});

test("fits a wide or a tall track inside its box, centred and in proportion", () => {
  const box = { x: 100, y: 50, width: 400, height: 300 };
  for (const points of [[[-500, 10], [1500, 210]], [[0, 0], [100, 4000]]]) {
    const put = fitTrack(points, box), [p, q] = points.map(([x, y]) => put(x, y));
    assert.ok(p[0] >= 100 - 1e-9 && q[0] <= 500 + 1e-9 && p[1] >= 50 - 1e-9 && q[1] <= 350 + 1e-9);
    assert.ok(Math.abs((p[0] + q[0]) / 2 - 300) < 1e-9 && Math.abs((p[1] + q[1]) / 2 - 200) < 1e-9);
    const [w, h] = [points[1][0] - points[0][0], points[1][1] - points[0][1]];
    assert.ok(Math.abs((q[0] - p[0]) / w - (q[1] - p[1]) / h) < 1e-9);
  }
});

test("names the file after the session and both laps", () => {
  assert.equal(pictureName("2025 São Paulo Grand Prix, Qualifying", { name: "NOR", lap: 12 }, { name: "VER", lap: 9 }), "2025-sao-paulo-grand-prix-qualifying-nor-lap-12-vs-ver-lap-9.png");
});

test("puts a corner number beside the track, not on it or on another number", () => {
  const line = Array.from({ length: 101 }, (_, i) => [i * 5, 0]).concat(Array.from({ length: 101 }, (_, i) => [i * 5, 30]));
  const clear = ([x, y], others) => others.every(([p, q]) => Math.hypot(p - x, q - y) >= 20);
  assert.deepEqual(placeNumber([250, 0], -Math.PI / 2, line, []), [250, -30]);          // room where it belongs
  assert.ok(clear(placeNumber([250, 0], Math.PI / 2, line, []), line));                 // the other piece of track is there
  assert.ok(clear(placeNumber([250, 0], -Math.PI / 2, line, [[250, -30]]), [...line, [250, -30]]));
  const crowded = Array.from({ length: 400 }, (_, i) => [(i % 20) * 10, Math.floor(i / 20) * 10]);
  assert.equal(placeNumber([100, 100], 0, crowded, []), null);                          // no room at all
});

test("does not repeat the lap when one driver is compared with themself", () => {
  assert.equal(pictureName("2026 Abu Dhabi Grand Prix, Race", { name: "NOR lap 10", lap: 10 }, { name: "NOR lap 13", lap: 13 }), "2026-abu-dhabi-grand-prix-race-nor-lap-10-vs-nor-lap-13.png");
});
