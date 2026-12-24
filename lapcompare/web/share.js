"use strict";
/* Module 8: the map and headline as a picture. The first half has no page code, so it can be tested alone. */
const SIZE = { width: 1600, height: 900 }, PANEL = { x: 800, y: 0, width: 800, height: 900 };
const EDGE = 64, COLUMN = PANEL.x - 2 * EDGE;

function wrapText(text, width, measure) {
  const lines = [];
  for (const word of text.split(" ").filter(Boolean)) {
    const longer = lines.length ? `${lines.at(-1)} ${word}` : word;
    if (lines.length && measure(longer) <= width) lines[lines.length - 1] = longer; else lines.push(word);
  }
  return lines;
}

/** Where every line of text goes. Text gets smaller until all of it fits: a warning is never cut off. */
function layoutCard(card, measure) {
  let result;
  for (let scale = 1; scale > .45; scale -= .05) {
    const texts = [], keys = [];
    let y = EDGE;
    const write = (text, base, { bold = false, soft = false, x = EDGE, line = 1.3 } = {}) => {
      const size = Math.max(15, Math.round(base * scale));
      for (const part of wrapText(text, EDGE + COLUMN - x, (t) => measure(t, size, bold))) {
        texts.push({ text: part, x, y: y + size, size, bold, soft });
        y += size * line;
      }
    };
    write(card.title, 28, { soft: true });
    y += 10 * scale;
    write(card.headline, 84, { bold: true, line: 1.06 });
    y += 40 * scale;
    for (const d of card.drivers) {
      const size = Math.round(40 * scale);
      keys.push({ side: d.side, x: EDGE, y: y + size * .55, width: 30, height: 8 });
      texts.push({ text: d.name, x: EDGE + 46, y: y + size, size, bold: true }, { text: d.time, x: EDGE + COLUMN, y: y + size, size, bold: true, right: true });
      y += size * 1.3;
      write(d.facts, 24, { soft: true, x: EDGE + 46 });
      y += 20 * scale;
    }
    y += 8 * scale;
    write(card.warning, 26, { bold: true });
    const end = y, above = texts.length;
    write("Lap times are official. The colours are an estimate of who gained in each part of the lap.", 20, { soft: true });
    write("Data from OpenF1 and MultiViewer. Not affiliated with Formula 1.", 20, { soft: true });
    const down = SIZE.height - EDGE + 10 - y;       // the last lines sit at the bottom
    for (const t of texts.slice(above)) t.y += down;
    result = { texts, keys };
    if (down >= 24) break;
  }
  return result;
}

/** A function that places track points in a box, centred and in proportion. */
function fitTrack(points, box) {
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const scale = Math.min(box.width / (x1 - x0 || 1), box.height / (y1 - y0 || 1));
  return (x, y) => [box.x + box.width / 2 + (x - (x0 + x1) / 2) * scale, box.y + box.height / 2 + (y - (y0 + y1) / 2) * scale];
}

/** A clear spot beside a corner, as near to `outward` as there is room for, or null. */
function placeNumber([x, y], outward, line, taken) {
  for (const far of [30, 38]) for (const turn of [0, 1, -1, 2, -2, 3, -3, 4]) {
    const angle = outward + turn * Math.PI / 4, spot = [x + Math.cos(angle) * far, y + Math.sin(angle) * far];
    const near = (others, room) => others.some(([p, q]) => Math.hypot(p - spot[0], q - spot[1]) < room);
    if (!near(line, 21) && !near(taken, 26)) return spot;
  }
  return null;
}

function pictureName(title, a, b) {
  const lap = (d) => d.name.endsWith(` lap ${d.lap}`) ? d.name : `${d.name} lap ${d.lap}`;
  const plain = `${title} ${lap(a)} vs ${lap(b)}`.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  return plain.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") + ".png";
}

/* page: uses the helpers in app.js */
function paintCard() {
  const canvas = el("canvas", SIZE), c = canvas.getContext("2d");
  const style = getComputedStyle(document.documentElement), colour = (name) => style.getPropertyValue(`--${name}`).trim();
  const family = getComputedStyle(document.body).fontFamily;
  const font = (size, bold) => { c.font = `${bold ? 600 : 400} ${size}px ${family}`; };
  const side = (k) => ({ side: k, name: data[k].name, time: clock(data[k].time), facts: factsOf(data[k]).join("; ") });
  const { texts, keys } = layoutCard({ title: data.title, headline: $("headline").textContent, warning: $("unlike").textContent, drivers: [side("a"), side("b")] },
    (text, size, bold) => { font(size, bold); return c.measureText(text).width; });

  c.fillStyle = colour("page"); c.fillRect(0, 0, SIZE.width, SIZE.height);
  c.fillStyle = colour("band"); c.fillRect(PANEL.x, PANEL.y, PANEL.width, PANEL.height);
  for (const k of keys) { c.fillStyle = colour(k.side); c.fillRect(k.x, k.y, k.width, k.height); }
  for (const t of texts) {
    font(t.size, t.bold);
    c.fillStyle = colour(t.soft ? "soft" : "ink"); c.textAlign = t.right ? "right" : "left";
    c.fillText(t.text, t.x, t.y);
  }

  const total = data.distance.at(-1), steps = Math.ceil(total / 5);
  const lap = Array.from({ length: steps + 1 }, (_, i) => place(total * i / steps));
  const put = fitTrack(lap, { x: PANEL.x + 80, y: 80, width: PANEL.width - 160, height: PANEL.height - 230 });
  const at = (s) => put(...place(s));
  c.lineWidth = 13; c.lineJoin = "round"; c.lineCap = "butt";
  for (const s of data.sections) {
    const n = Math.max(1, Math.ceil((s.end - s.start) / 5));
    c.beginPath();
    for (let i = 0; i <= n; i++) c.lineTo(...at(s.start + (s.end - s.start) * i / n));
    c.strokeStyle = colour(s.winner || "even"); c.stroke();
  }
  const [sx, sy] = at(0), [nx, ny] = at(total / 400);
  c.save(); c.translate(sx, sy); c.rotate(Math.atan2(ny - sy, nx - sx)); c.fillStyle = colour("ink"); c.fillRect(-2, -14, 4, 28); c.restore();
  font(20, false); c.fillStyle = colour("ink"); c.textAlign = "center"; c.textBaseline = "middle";
  const taken = [], line = lap.map((p) => put(...p));
  for (const corner of data.track.corners) {
    const out = corner.angle * Math.PI / 180, [x, y] = put(...spin(corner.x, corner.y)), [tx, ty] = put(...spin(corner.x + Math.cos(out) * 1000, corner.y + Math.sin(out) * 1000));
    const spot = placeNumber([x, y], Math.atan2(ty - y, tx - x), line, taken);
    if (!spot) continue;
    taken.push(spot);
    c.fillText(corner.number, ...spot);
  }

  font(24, false); c.textAlign = "left";
  const legend = [["a", `${data.a.name} gained`], ["b", `${data.b.name} gained`], ["even", "Even"]].map(([k, text]) => ({ k, text, width: 42 + c.measureText(text).width }));
  let x = PANEL.x + (PANEL.width - legend.reduce((sum, l) => sum + l.width, 0) - 36 * (legend.length - 1)) / 2;
  for (const l of legend) {
    c.fillStyle = colour(l.k); c.fillRect(x, 831, 30, 8);
    c.fillStyle = colour("ink"); c.fillText(l.text, x + 42, 836);
    x += l.width + 36;
  }
  return canvas;
}

async function savePicture() {
  const button = $("share");
  button.disabled = true;
  $("share-status").textContent = "";
  try {
    const name = pictureName(data.title, data.a, data.b);
    const blob = await new Promise((done) => paintCard().toBlob(done, "image/png"));
    if (!blob) throw new Error("no picture");
    const link = el("a", { href: URL.createObjectURL(blob), download: name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    $("share-status").textContent = `Saved as ${name}`;
  } catch {
    $("share-status").textContent = "The picture could not be made. Compare the laps again, then retry.";
  }
  button.disabled = false;
}

if (typeof module !== "undefined") module.exports = { SIZE, PANEL, wrapText, layoutCard, fitTrack, placeNumber, pictureName };
else $("share").onclick = savePicture;
