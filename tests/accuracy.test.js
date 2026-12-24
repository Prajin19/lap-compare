"use strict";
const test = require("node:test"), assert = require("node:assert");
const { findings, leftText, columns, percent } = require("../lapcompare/web/accuracy.js");

const report = (near) => ({ all: { stops: 1000, exact: 500, near: 800, races: 40 }, range: [74.6, 85.2],
  guesses: [{ name: "Ours", stops: 1000, near: 800 }, { name: "Flat", stops: 1000, near }, { name: "Same", stops: 1000, near: 100 }] });

test("compares with the best simple guess, and admits when it is as good", () => {
  assert.deepEqual(findings(report(700)), ["1,000 stops in 40 races. 50% were exactly right.", 'The best simple guess, "Flat", gets 70%.', "Checked on other races, the result would probably fall between 75% and 85%."]);
  assert.equal(findings(report(803))[1], 'A simple guess, "Flat", does just as well: 80%.');
});

test("says what was left out, the most common reason first", () => {
  assert.equal(leftText({ start: 1, slow: 20 }), "21 more stops could not be judged: 20 behind a safety car or red flag, 1 on lap 1.");
  assert.equal(leftText({}), "Every stop could be judged.");
});

test("puts far misses into the outer columns", () => {
  const c = columns({ "-7": 2, "-4": 1, "0": 5, "1": 3, "9": 1 });
  assert.deepEqual(c.map((x) => x.n), [3, 0, 0, 0, 5, 3, 0, 0, 1]);
  assert.deepEqual([c[0].label, c[3].label, c[4].label, c[5].label], ["4+ lower", "1 lower", "Exact", "1 higher"]);
});

test("a share of nothing is not zero", () => assert.equal(percent(0, 0), "–"));
