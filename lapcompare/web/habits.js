"use strict";
/* Module 6: habits over several laps, loaded only when asked for. Uses the helpers in app.js. */
let habitsAsked = 0;

function resetHabits() {
  habitsAsked++;                       // an answer still on its way is for the old pair
  const same = data.a.number === data.b.number;
  $("habits-lead").textContent = same ? "Pick two different drivers to look for habits."
    : `One lap can be a fluke. This compares up to 5 of the quickest laps by ${data.a.name} and ${data.b.name} in this session, and lists only what keeps happening.`;
  $("habits-find").hidden = same;
  $("habits-find").disabled = false;
  $("habits-status").textContent = "";
  $("habits-found").hidden = true;
}

async function findHabits() {
  const mine = ++habitsAsked, session = new URLSearchParams(location.search).get("session");
  $("habits-find").disabled = true;
  $("habits-status").textContent = "Loading up to 10 laps. The first time takes about 15 seconds.";
  let answer = null, problem = "";
  try { answer = await api("habits", { session, a: data.a.number, b: data.b.number }); } catch (e) { problem = e.message; }
  if (mine !== habitsAsked) return;
  $("habits-find").disabled = false;
  $("habits-status").textContent = problem;
  if (answer) drawHabits(answer);
}

function drawHabits(r) {
  const name = (side) => r[side].name;
  $("habits-find").hidden = true;
  $("habits-found").hidden = false;
  $("habits-list").replaceChildren(...(r.habits.length
    ? r.habits.map((h) => el("li", {}, key(h.winner), el("b", { textContent: h.text }), el("span", { textContent: `Seen on ${h.laps[0]} of ${h.laps[1]} laps${h.corners.length > 1 && h.what !== "top" ? `, over ${h.corners.length} corners` : ""}.` })))
    : [el("li", { textContent: "No clear habit. Any differences were no bigger than these drivers' own changes from lap to lap." })]));

  const what = { brake: "Braking point", slow: "Slowest speed", power: "Back to full throttle", top: "Top speed" };
  const more = { brake: "later", slow: "faster", power: "earlier", top: "faster" }, unit = { brake: "m", slow: "km/h", power: "m", top: "km/h" };
  $("habits-table").replaceChildren(
    el("thead", {}, el("tr", {}, ...["Checked", "Where", "Difference", "Needed", "Verdict"].map((t) => el("th", { textContent: t, scope: "col" })))),
    el("tbody", {}, ...r.checked.map((c) => el("tr", {}, ...[what[c.what], c.where, `${name(c.winner)} ${Math.abs(c.diff).toFixed(1)} ${unit[c.what]} ${more[c.what]}`, `${c.needed.toFixed(1)} ${unit[c.what]}`, c.clear ? "habit" : "not clear"].map((t) => el("td", { textContent: t }))))));
  $("habits-notes").replaceChildren(...[
    `Laps used: ${["a", "b"].map((s) => `${name(s)} ${r[s].laps.map((l) => l.lap).sort((p, q) => p - q).join(", ")}`).join("; ")}.`,
    r.teammates ? "These two are teammates, so the car is mostly the same. Different set-ups can still show up here."
      : "These two drive different cars, so a habit here can belong to the car rather than the driver. Compare teammates to see more of the driver.",
    "Slow corners are under 130 km/h and fast ones 210 km/h or more, at the slowest point.",
    "Even with a strict test, roughly 1 comparison in 12 will show something that is only chance. A habit that turns up at several races is much safer.", ...r.notes].map((t) => el("li", { textContent: t })));
}
$("habits-find").onclick = findHabits;
