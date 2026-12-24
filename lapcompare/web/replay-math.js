"use strict";
/* Module 4: where both cars are at one moment. No page code, so it can be tested alone. */

/** Value of `ys` where the rising list `xs` reaches x, held at either end. */
function valueAt(xs, ys, x) {
  const end = xs.length - 1;
  if (x <= xs[0]) return ys[0];
  if (x >= xs[end]) return ys[end];
  let low = 0, high = end;
  while (high - low > 1) {
    const mid = (low + high) >> 1;
    if (xs[mid] <= x) low = mid; else high = mid;
  }
  return ys[low] + (ys[high] - ys[low]) * (x - xs[low]) / (xs[high] - xs[low] || 1);
}

/**
 * A replay from `start` to `end` metres, with both cars entering at the same moment.
 * `at(t)` gives each car's distance, the metres between them, and the gap in seconds:
 * how long ago the car in front passed the point the other has reached. Above zero, A leads.
 */
function runFor(distance, clockA, clockB, start, end) {
  const inA = valueAt(distance, clockA, start), inB = valueAt(distance, clockB, start);
  const length = Math.max(valueAt(distance, clockA, end) - inA, valueAt(distance, clockB, end) - inB);
  const at = (t) => {
    const a = Math.min(end, valueAt(clockA, distance, t + inA)), b = Math.min(end, valueAt(clockB, distance, t + inB));
    const back = Math.min(a, b);
    return { a, b, apart: a - b, gap: valueAt(distance, clockB, back) - inB - (valueAt(distance, clockA, back) - inA) };
  };
  let widest = 0;
  for (let i = 0; i <= 400; i++) widest = Math.max(widest, Math.abs(at(length * i / 400).apart));
  for (const c of [clockA, clockB]) for (const t of c) {
    const own = t - (c === clockA ? inA : inB);
    if (own > 0 && own < length) widest = Math.max(widest, Math.abs(at(own).apart));
  }
  return { start, end, length, widest, at };
}

if (typeof module !== "undefined") module.exports = { valueAt, runFor };
