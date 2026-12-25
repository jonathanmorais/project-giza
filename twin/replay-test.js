import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { prepare, stateAt, place } from "./replay-state.js";
import { ramp } from "./analysis.js";
import { radius } from "./model.js";
const root = new URL("../experiments/construction-clock/logs/", import.meta.url),
  tools = new URL("../experiments/lane-tools/logs/", import.meta.url);
const files = [root, tools].flatMap((d) =>
  readdirSync(d).filter((n) => n.endsWith(".json")).map((n) => new URL(n, d)),
);
assert.equal(files.length, 12);
for (const file of files) {
  const log = JSON.parse(readFileSync(file)),
    data = prepare(log),
    end = stateAt(data, log.end),
    s = log.summary;
  assert.equal(end.delivered, s.delivered);
  assert.equal(end.returned, s.returned);
  assert.equal(end.unloaded, s.unloaded);
  assert.equal(end.blocks.filter((k) => k.at === "set").length, s.set ?? 0);
  assert.equal(end.waiting, s.base_queue_at_end);
  // The simulated lane must be the ramp drawn by the twin.
  const length = log.edges_m.at(-1),
    z = log.config.height_m;
  assert.ok(Math.abs(length - ramp(10, z).travel) < 1e-6);
  assert.ok(Math.abs(place(log, length)[0] - radius(z)) < 1e-9);
  assert.equal(place(log, length)[2], z);
  if (log.path === "face") assert.ok(Math.abs(place(log, 0)[0] - radius(0)) < 1e-9);
  const times = [];
  const step = log.tool ? 61000 : 7000;
  for (let t = 0; t <= log.end; t += step) times.push(t);
  const forward = times.map((t) => stateAt(data, t));
  const backward = [...times].reverse().map((t) => stateAt(data, t)).reverse();
  assert.deepEqual(forward, backward);
  // Blocks unloaded before a cut log begins, and the spread of trip times.
  const early = log.events.filter((e) => e.event === "return" && e.t < 0 && data.blocks.has(e.load)).length,
    fast = log.config.vary_move ? 1.5 : 1;
  let previous = new Map();
  for (const f of forward) {
    if (log.config.crews !== null) assert.ok(f.crews.length <= log.config.crews);
    const count = (at) => f.blocks.filter((k) => k.at === at).length;
    if (log.config.set_teams) {
      assert.equal(count("stock") + count("setting") + count("set"), f.unloaded + early);
      assert.ok(count("setting") <= log.config.set_teams);
      assert.ok(count("stock") <= log.config.stock_max);
    } else assert.equal(f.blocks.length, 0);
    const directions = new Map();
    for (const c of f.crews) {
      assert.ok(c.x >= 0 && c.x <= length);
      // No crew may move faster than the return speed between samples.
      if (previous.has(c.id))
        assert.ok(Math.abs(c.x - previous.get(c.id)) <= (step / 1000) * log.config.v_down * fast + 0.01);
      if (c.at === "segment" && c.x % log.config.spacing_m > 0.01) {
        assert.equal(directions.get(c.seg) ?? c.dir, c.dir, "opposing crews");
        directions.set(c.seg, c.dir);
      }
    }
    previous = new Map(f.crews.map((c) => [c.id, c.x]));
  }
}
const closure = prepare(JSON.parse(readFileSync(new URL("priority-closure.json", root))));
assert.deepEqual(stateAt(closure, 119 * 60000).closed, []);
assert.deepEqual(stateAt(closure, 120 * 60000).closed, [3]);
assert.deepEqual(stateAt(closure, 135 * 60000).closed, []);
assert.throws(() => prepare({ schema: "other" }), /Expected/);
assert.throws(
  () => prepare({ ...closure.log, events: [{ t: 5, event: "open", seg: 0 }, { t: 1 }] }),
  /order/,
);
console.log("Replay: 12 logs, reversible, totals and ramp geometry match");
