"use strict";
/* Module 5: the qualifying view. Uses the helpers in app.js. */
let grid = null, pair = [];      // pair: the drivers picked to compare, oldest first
const signed = (s) => s === 0 ? "0.000" : `${s > 0 ? "+" : "−"}${Math.abs(s).toFixed(3)}`;
const nth = (n) => `P${n}`;

async function showField(current) {
  const session = $("session").value;
  const answer = await api("field", { session });
  if (!current()) return;
  grid = answer;
  pair = [];
  history.replaceState(null, "", "?" + new URLSearchParams({ view: "qualifying", year: $("year").value, session }));
  $("field").hidden = false;
  drawField();
}

function drawField() {
  const { drivers, parts } = grid, pole = drivers.find((d) => d.time), label = (d) => parts[d.part - 1].label;
  $("field-title").textContent = grid.title;
  $("field-headline").textContent = grid.headline.replace(/ s$/, "\u00a0s");
  $("field-story").replaceChildren(...grid.story.map((t) => el("li", { textContent: t })));
  const table = (id, heads, rows) => $(id).replaceChildren(
    el("thead", {}, el("tr", {}, ...heads.map((t) => el("th", { textContent: t, scope: "col" })))),
    el("tbody", {}, ...rows.map((cells) => el("tr", {}, ...cells.map((c) => c instanceof HTMLTableCellElement ? c : el("td", {}, c))))));
  const place = (d) => d.position ? nth(d.position) : "–";

  // one scale for all sector bars; a few very slow laps are cut off so the rest stay readable
  const sizes = drivers.flatMap((d) => d.sectors || []).map(Math.abs).sort((p, q) => p - q);
  const full = sizes[Math.floor(sizes.length * .95)] || 1;
  const bar = (s) => {
    if (s === undefined) return el("td", { textContent: "–" });
    const line = el("i", { className: s < 0 ? "quicker" : "" });
    line.style.width = `${Math.min(1, Math.abs(s) / full) * 100}%`;
    return el("td", { className: "bar-cell" }, signed(s), el("span", {}, line));
  };
  table("field-gaps", ["Place", "Driver", "Best lap", "Set in", "Gap to pole", "Sector 1", "Sector 2", "Sector 3"], drivers.map((d) => {
    const button = el("button", { type: "button", textContent: d.name, onclick: () => pick(d) });
    button.dataset.driver = d.number;
    button.disabled = !d.lap;
    const gap = !d.time ? d.note : d === pole ? "Pole" : signed(d.gap);
    return [place(d), button, d.time ? clock(d.time) : "–", d.time ? label(d) : "–", gap, ...(d === pole && d.lap ? [0, 1, 2].map(() => "–") : [0, 1, 2].map((i) => bar(d.sectors?.[i])))];
  }));

  const ideals = drivers.filter((d) => d.ideal);
  $("field-ideal-part").hidden = !ideals.length;
  table("field-ideal", ["Place", "Driver", "Best lap", "Ideal lap", "Left behind", "Would have been"], ideals.map((d) => [
    place(d), d.name, clock(d.time), clock(d.ideal), d.lost ? `${d.lost.toFixed(3)} s` : "nothing",
    d.would ? el("b", { textContent: d.would.through ? `into ${parts[d.part].label}` : nth(d.would.place) }) : "no change"]));

  table("field-parts", ["Place", "Driver", ...parts.flatMap((p) => p.through ? [p.label, `${p.label} margin`] : [p.label])], drivers.map((d) => [
    place(d), d.name, ...parts.flatMap((p, i) => {
      const t = d.times[i], time = t ? clock(t.time) : "–";
      if (!p.through) return [time];
      if (!t || t.margin === null) return [time, "–"];
      return [time, t.margin >= 0 ? `safe by ${t.margin.toFixed(3)}` : el("b", { textContent: `out by ${(-t.margin).toFixed(3)}` })];
    })]));

  $("field-notes").replaceChildren(...[
    "Gap to pole uses each driver's best lap from the last part they set a time in. The track usually gets faster, so some of the gap for drivers knocked out early is the track, not the driver.",
    "An ideal lap adds a driver's three best sectors from that same part, and is ranked only against laps from that part. Drivers rarely put all three together, so read it as a limit.",
    "Deleted laps are left out. Places are before any grid penalties.",
    ...drivers.filter((d) => d.time && d.note).map((d) => `${d.name}: ${d.note[0].toLowerCase()}${d.note.slice(1)}.`), ...grid.notes].map((t) => el("li", { textContent: t })));
  drawPair();
}

function pick(d) {
  pair = pair.includes(d) ? pair.filter((p) => p !== d) : [...pair, d].slice(-2);
  drawPair();
}
function drawPair() {
  for (const b of $("field-gaps").querySelectorAll("button")) {
    const i = pair.findIndex((d) => String(d.number) === b.dataset.driver);
    b.setAttribute("aria-pressed", String(i >= 0));
    b.className = ["a", "b"][i] || "";
  }
  const [a, b] = pair;
  $("field-pair").textContent = b ? `${a.name} and ${b.name}` : a ? `${a.name}. Pick one more driver.` : "Pick two drivers in the table to compare their best laps.";
  $("field-compare").hidden = !b;
}
$("field-compare").onclick = () => {
  const [a, b] = pair;
  const want = { session: $("session").value, a: String(a.number), b: String(b.number), lap_a: a.lap, lap_b: b.lap };
  chosen = true;
  openView("laps", want);
  scrollTo(0, 0);
};
