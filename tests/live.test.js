"use strict";
// Run with: node --test tests/live.test.js
const test = require("node:test"), assert = require("node:assert");
const { carAt, dropOld, raceTime, delayFor, gapText, retryAfter, repairText, costText, rejoinText } = require("../lapcompare/web/live.js");

test("finds a car between two readings and holds it at the ends", () => {
  const path = [10, 0, 0, 12, 100, 40];                       // time, x, y, time, x, y
  assert.deepEqual(carAt(path, 11), [50, 20]);
  assert.deepEqual(carAt(path, 5), [0, 0]);
  assert.deepEqual(carAt(path, 99), [100, 40]);
  assert.equal(carAt([], 5), null);
});

test("a car does not glide across a long hole in the data", () => {
  assert.deepEqual(carAt([10, 0, 0, 40, 900, 0], 25), [0, 0]);
  assert.deepEqual(carAt([10, 0, 0, 40, 900, 0], 40), [900, 0]);
});

test("forgets readings that are no longer needed, keeping one behind", () => {
  const path = [1, 0, 0, 2, 0, 0, 3, 0, 0, 4, 0, 0];
  dropOld(path, 3.5);
  assert.deepEqual(path.filter((_, i) => i % 3 === 0), [3, 4]);
  dropOld(path, 100);
  assert.deepEqual(path, [4, 0, 0]);
});

test("the shown time runs at the race's speed, never backwards and never far past the last frame", () => {
  const frame = { t: 100, at: 5000, speed: 10 };
  assert.equal(raceTime(frame, 5000, 0), 100 - delayFor(10));
  assert.ok(Math.abs(raceTime(frame, 5100, 0) - (101 - delayFor(10))) < 1e-9);
  assert.equal(raceTime(frame, 5000, 99.5), 99.5);
  assert.equal(raceTime(frame, 60000, 0), 100 + 10 * .6 - delayFor(10));
  assert.equal(raceTime({ t: 100, at: 5000, speed: 0 }, 9000, 0), 100 - delayFor(0));
});

test("writes gaps the way a timing screen does", () => {
  assert.equal(gapText(1.234, false), "+1.2");
  assert.equal(gapText("1 lap", false), "1 lap");
  assert.equal(gapText(null, false), "");
  assert.equal(gapText(0, true), "Leader");
});

test("tries to reconnect for a while, then gives up", () => {
  const waits = []; for (let i = 0; retryAfter(i); i++) waits.push(retryAfter(i));
  assert.deepEqual(waits, [...waits].sort((a, b) => a - b));
  const total = waits.reduce((a, b) => a + b);
  assert.ok(total > 15000 && total < 40000);
});

test("says what was repaired, and nothing when all is well", () => {
  assert.equal(repairText({ repeated: 0, late: 0, recovered: 0, outages: 0 }), "");
  assert.equal(repairText({ repeated: 1, late: 1204, recovered: 3, outages: 1 }), "Signal repairs: 1 repeated message ignored, 1,204 late ones put in order, 3 missing ones recovered, 1 outage survived.");
});

test("says where the cost of a stop comes from, or why nothing is predicted", () => {
  assert.equal(costText({ cost: { seconds: 21.55, stops: 25, source: "2025" }, why: null }), "A stop costs about 21.6 s here, going by 25 stops in last year's race.");
  assert.equal(costText({ cost: { seconds: 20, stops: 1, source: "race" }, why: null }), "A stop costs about 20.0 s here, going by 1 stop in this race.");
  assert.match(costText({ cost: null, why: "slow" }), /safety car/);
  assert.match(costText({ cost: null, why: "start" }), /lap 2/);
  assert.match(costText({ cost: null, why: "unknown" }), /first stop/);
  assert.equal(costText({ cost: null, why: "over" }), "The race is over.");
});

test("says how a driver would rejoin", () => {
  const near = { name: "HUL", gap: 1.2 }, far = { name: "BEA", gap: 6 };
  assert.equal(rejoinText({ ahead: near, behind: far }), "Traffic: HUL");
  assert.equal(rejoinText({ ahead: far, behind: near }), "Just ahead of HUL");
  assert.equal(rejoinText({ ahead: far, behind: far }), "Clear track");
  assert.equal(rejoinText({ ahead: null, behind: null }), "Clear track");
});
