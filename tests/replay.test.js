"use strict";
// Run with: node --test tests/replay.test.js
const test = require("node:test"), assert = require("node:assert");
const { valueAt, runFor } = require("../lapcompare/web/replay-math.js");

const distance = [0, 100, 200, 300, 400];
const a = [0, 2, 4, 6, 8], b = [0, 2, 5, 7, 9];      // B loses a second between 100 m and 200 m
const near = (x, y) => assert.ok(Math.abs(x - y) < 1e-9, `${x} is not ${y}`);

test("finds a value between two points and stops at the ends", () => {
  near(valueAt(a, distance, 3), 150);
  near(valueAt(a, distance, -1), 0);
  near(valueAt(a, distance, 99), 400);
});

test("copes with two points at the same time", () => near(valueAt([0, 1, 1, 2], [0, 10, 20, 30], 1.5), 25));

test("whole lap: both leave together and the slower car sets the length", () => {
  const run = runFor(distance, a, b, 0, 400);
  near(run.length, 9);
  const s = run.at(5);
  near(s.a, 250); near(s.b, 200); near(s.apart, 50);
  near(s.gap, 1);                                      // timed where the car behind is now
});

test("a car that has finished waits at the line", () => {
  const s = runFor(distance, a, b, 0, 400).at(8.5);
  near(s.a, 400); near(s.b, 375); near(s.gap, 1);
});

test("section: both enter together, so only time gained inside it counts", () => {
  const run = runFor(distance, a, b, 200, 400);
  near(run.length, 4);
  const s = run.at(2);
  near(s.a, 300); near(s.b, 300); near(s.gap, 0);
});

test("the gap is positive when A leads and negative when B leads", () => {
  assert.ok(runFor(distance, a, b, 100, 200).at(2).gap > 0);
  assert.ok(runFor(distance, b, a, 100, 200).at(2).gap < 0);
});

test("reports the widest separation, to size the close-up", () => near(runFor(distance, a, b, 0, 400).widest, 50));
