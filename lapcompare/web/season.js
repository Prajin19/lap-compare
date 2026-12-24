"use strict";
/* Module 7: teammates across a season. Uses the helpers in app.js. */
let teams = null;

async function showSeason(current) {
  const year = $("year").value;
  const answer = await api("season", { year });
  if (!current()) return;
  teams = answer;
  history.replaceState(null, "", "?" + new URLSearchParams({ view: "teammates", year }));
  $("season").hidden = false;
  drawSeason();
}

function drawSeason() {
  $("season-title").textContent = teams.title;
  $("season-headline").textContent = teams.headline;
  $("season-story").replaceChildren(...teams.story.map((t) => el("li", { textContent: t })));
  // one scale for every pair, so bars can be compared between teams; a few huge gaps are cut off
  const sizes = teams.pairs.flatMap((p) => p.rounds.map((r) => Math.abs(r.gap))).sort((p, q) => p - q);
  const full = Math.max(.1, sizes[Math.floor(sizes.length * .92)] || .1);
  $("season-scale").textContent = `Each bar is one weekend, from the ${teams.rounds[0]} to the ${teams.rounds.at(-1)} Grand Prix. Its height is the gap, up to ${full.toFixed(1)} s. Pick a bar to open that session.`;
  $("season-pairs").replaceChildren(...teams.pairs.map((p) => pairCard(p, full)));
  $("season-notes").replaceChildren(...[
    "Times come from the last part of qualifying both drivers set a time in. The typical gap is the middle one, so one bad day does not distort it.",
    "Sprint qualifying is not counted. Drivers who changed teams appear once for each teammate.",
    ...teams.notes].map((t) => el("li", { textContent: t })));
}

function pairCard(p, full) {
  const { a, b } = p, plural = (n) => `${n} ${n === 1 ? "weekend" : "weekends"}`;
  const reading = el("p", { className: "reading" });
  const rest = () => {
    reading.textContent = p.gap === null ? "No weekend where both set a time."
      : `${p.gap ? `${(p.gap > 0 ? a : b).name} typically ${Math.abs(p.gap).toFixed(3)} s quicker` : "Typically level"}, over ${plural(p.rounds.length)}`;
  };
  const about = (r) => `${r.event}: ${p[r.winner].name} ahead by ${Math.abs(r.gap).toFixed(3)} s in ${r.part}`;
  const at = new Map(p.rounds.map((r) => [r.round, r])), out = new Map(p.left_out.map((r) => [r.round, r]));
  const bars = teams.rounds.map((_, i) => {
    const r = at.get(i);
    if (!r) return el("span", { className: out.has(i) ? "missed" : "", title: out.has(i) ? `${out.get(i).event}: ${out.get(i).why}` : "" });
    const size = Math.max(2, Math.min(1, Math.abs(r.gap) / full) * 50), fill = el("i");
    fill.style.height = `${size}%`;
    const button = el("button", { type: "button", className: r.winner, onclick: () => openView("qualifying", { session: String(r.session) }) }, fill);
    button.setAttribute("aria-label", `${about(r)}. Open this session.`);
    button.onpointerenter = button.onfocus = () => { reading.textContent = about(r); };
    button.onpointerleave = button.onblur = rest;
    return button;
  });
  rest();
  const rows = [...p.rounds.map((r) => [r.round, r.event, r.part, clock(r.times[0]), clock(r.times[1]), `${p[r.winner].name} by ${Math.abs(r.gap).toFixed(3)}${r.placed_lower ? ", placed lower" : ""}`]),
    ...p.left_out.map((r) => [r.round, r.event, "–", "–", "–", r.why])].sort((x, y) => x[0] - y[0]);
  return el("article", {},
    el("h2", { textContent: p.team }),
    el("p", { className: "score" }, key("a"), a.name, el("b", { textContent: `${a.wins}–${b.wins}` }), key("b"), b.name),
    reading,
    el("div", { className: "weekends", role: "group", ariaLabel: `${a.name} and ${b.name}, weekend by weekend` }, ...bars),
    el("details", {}, el("summary", { textContent: "Show the times" }), el("div", { className: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["Weekend", "Part", a.name, b.name, "Ahead"].map((t) => el("th", { textContent: t, scope: "col" })))),
      el("tbody", {}, ...rows.map(([, ...cells]) => el("tr", {}, ...cells.map((c) => el("td", { textContent: c })))))))));
}
