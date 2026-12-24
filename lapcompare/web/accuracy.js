"use strict";
/* Module 13: how good the pit stop predictions are. Uses the helpers in app.js. */

const share = (part, all) => (all ? Math.round((100 * part) / all) : null);
const percent = (part, all) => (all ? `${share(part, all)}%` : "–");
const count = (n, one, more = one + "s") => `${n.toLocaleString("en")} ${n === 1 ? one : more}`;

/** The main findings, in plain sentences. */
function findings(r) {
  const best = r.guesses.slice(1).reduce((x, y) => (y.near > x.near ? y : x)), mine = share(r.all.near, r.all.stops), other = share(best.near, best.stops);
  const lines = [`${count(r.all.stops, "stop")} in ${count(r.all.races, "race")}. ${percent(r.all.exact, r.all.stops)} were exactly right.`];
  lines.push(mine > other ? `The best simple guess, "${best.name}", gets ${other}%.` : `A simple guess, "${best.name}", does just as well: ${other}%.`);
  if (r.range) lines.push(`Checked on other races, the result would probably fall between ${Math.round(r.range[0])}% and ${Math.round(r.range[1])}%.`);
  return lines;
}

const UNJUDGED = { slow: "behind a safety car or red flag", unknown: "before the cost of a stop was known", gap: "with no gap to go by", start: "on lap 1", stopped: "where the car retired", over: "after the finish" };
function leftText(left) {
  const parts = Object.entries(left).sort((x, y) => y[1] - x[1]).map(([why, n]) => `${n} ${UNJUDGED[why]}`), all = Object.values(left).reduce((x, y) => x + y, 0);
  return all ? `${count(all, "more stop")} could not be judged: ${parts.join(", ")}.` : "Every stop could be judged.";
}

/** Columns from "4 or more places lower" to "4 or more higher"; minus means the car rejoined lower than predicted. */
function columns(errors) {
  const sums = Array(9).fill(0);
  for (const [off, n] of Object.entries(errors)) sums[Math.max(-4, Math.min(4, Number(off))) + 4] += n;
  return sums.map((n, i) => ({ off: i - 4, n, label: i === 4 ? "Exact" : i === 0 ? "4+ lower" : i === 8 ? "4+ higher" : `${Math.abs(i - 4)} ${i < 4 ? "lower" : "higher"}` }));
}

async function showAccuracy(current) {
  const r = await api("accuracy", {});
  if (!current()) return;
  history.replaceState(null, "", "?" + new URLSearchParams({ view: "accuracy" }));
  $("accuracy").hidden = false;
  $("accuracy-headline").textContent = `${percent(r.all.near, r.all.stops)} of pit stops predicted within one place`;
  $("accuracy-story").replaceChildren(...findings(r).map((t) => el("li", { textContent: t })));
  const bars = (id, rows, main) => $(id).tBodies[0].replaceChildren(...rows.map((g, i) => {
    const bar = el("i", { className: i === main || main === undefined ? "ours" : "" });
    bar.style.width = `${share(g.near, g.stops) || 0}%`;
    return el("tr", {}, el("th", { scope: "row", textContent: g.name }), el("td", { className: "meter" }, el("span", {}, bar)),
      ...[percent(g.near, g.stops), percent(g.exact, g.stops), g.stops].map((v) => el("td", { textContent: v })));
  }));
  bars("accuracy-guesses", r.guesses, 0);
  bars("accuracy-when", [...r.company, ...r.weather]);
  const shown = columns(r.errors), most = Math.max(...shown.map((c) => c.n));
  $("accuracy-errors").replaceChildren(...shown.map((c) => {
    const bar = el("i", { className: Math.abs(c.off) < 2 ? "ours" : "" });
    bar.style.height = `${(100 * c.n) / most}%`;
    return el("li", {}, el("b", { textContent: c.n }), el("div", {}, bar), el("span", { textContent: c.label }));
  }));
  $("accuracy-left").textContent = leftText(r.left_out);
  const watch = (m, text) => el("a", { href: "?" + new URLSearchParams({ view: "live", year: m.year, session: m.session, ...(m.lap > 1 && { lap: m.lap }) }), textContent: text });
  $("accuracy-reasons").textContent = `${count(r.missed, "stop")} missed by two places or more. In ${r.reasons.others}, others stopped at the same time. In ${r.reasons.slow}, the stop itself was slow. ${r.reasons.unexplained} are not explained.`;
  const table = (id, rows) => $(id).tBodies[0].replaceChildren(...rows.map((cells) => el("tr", {}, ...cells.map((c) => el("td", {}, c)))));
  table("accuracy-misses", r.misses.map((m) => [watch(m, `${m.race}, lap ${m.lap}`), m.name, `P${m.now}`, `P${m.said}`, `P${m.was}`, m.why]));
  table("accuracy-races", r.races.map((x) => [watch(x, `${x.name} ${x.year}`), String(x.stops), String(x.exact), String(x.near), percent(x.near, x.stops), String(x.left_out), [x.rain && "Rain", x.tuned && "Not counted"].filter(Boolean).join(", ")]));
  $("accuracy-tuned").textContent = r.tuned.races ? `Not counted above: ${count(r.tuned.races, "race")} used while building the predictor, because doing well there proves nothing. ${r.tuned.near} of ${r.tuned.stops} stops there were within one place.` : "";
}

if (typeof module !== "undefined") module.exports = { findings, leftText, columns, percent };
