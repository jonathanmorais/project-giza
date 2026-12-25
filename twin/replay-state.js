// Pure reading of a giza-lane-log/1 document. The state at any instant
// depends only on the log and the time, so playback can run backward.
import { ramp } from "./analysis.js";
import { R, radius } from "./model.js";

export function prepare(log) {
  if (log?.schema !== "giza-lane-log/1" || log.time_unit !== "ms")
    throw Error("Expected a giza-lane-log/1 file");
  if (!Array.isArray(log.edges_m) || log.edges_m.length < 2)
    throw Error("The log has no lane");
  if (!Array.isArray(log.events) || !log.events.length)
    throw Error("The log has no events");
  const crews = new Map(),
    n = log.edges_m.length - 1,
    base = [],
    closures = [],
    dispatches = [],
    departures = [],
    delivered = [],
    unloaded = [],
    blocks = new Map(),
    returned = [];
  // A log cut from a longer run keeps earlier rows, at negative times, only
  // to place the crews. They are not counted as work of this shift.
  let last = -Infinity,
    seats = 0;
  for (const e of log.events) {
    if (!Number.isFinite(e.t) || e.t < last) throw Error("Events out of order");
    last = e.t;
    if (e.seg !== undefined && !(Number.isInteger(e.seg) && e.seg >= 0 && e.seg < n))
      throw Error("Event outside the lane");
    if (e.event === "dispatch") dispatches.push(e.t);
    if (e.event === "deliver" && e.t >= 0) delivered.push(e.t);
    if (e.event === "return" && e.t >= 0) unloaded.push(e.t);
    // Blocks take their seats in the order that setting starts.
    if (e.event === "return" && log.config.set_teams)
      blocks.set(e.load, { load: e.load, down: e.t, start: Infinity, end: Infinity });
    if (e.event === "set-start" || e.event === "set") {
      const block = blocks.get(e.load);
      if (!block) throw Error("A block was set before it was unloaded");
      if (e.event === "set") block.end = e.t;
      else Object.assign(block, { start: e.t, team: e.team, seat: seats++ });
    }
    if (e.event === "home" && e.t >= 0) returned.push(e.t);
    if (e.event === "close" || e.event === "open") closures.push(e);
    if (e.crew === undefined) {
      if (e.event === "wait") base.push(e);
      continue;
    }
    if (!crews.has(e.crew)) crews.set(e.crew, []);
    crews.get(e.crew).push(e);
    if (e.event === "enter" && e.dir === "up" && e.seg === 0) {
      departures.push(e.t);
      base.push(e);
    }
  }
  return { log, crews, base, closures, dispatches, departures, delivered, unloaded, blocks, returned };
}

// Number of rows at or before time t.
export function upto(rows, t, key = (x) => x) {
  let a = 0,
    b = rows.length;
  while (a < b) {
    const m = (a + b) >> 1;
    if (key(rows[m]) <= t) a = m + 1;
    else b = m;
  }
  return a;
}

export function stateAt(data, t) {
  const { log } = data,
    edges = log.edges_m,
    crews = [];
  for (const [id, rows] of data.crews) {
    const e = rows[upto(rows, t, (r) => r.t) - 1];
    if (!e || e.event === "home") {
      // Unlimited-crew logs use each crew once.
      if (log.config.crews !== null) crews.push({ id, at: "base", x: 0 });
      continue;
    }
    const c = { id, load: e.load, dir: e.dir };
    if (e.event === "enter") {
      const from = edges[e.dir === "up" ? e.seg : e.seg + 1],
        to = edges[e.dir === "up" ? e.seg + 1 : e.seg],
        f = Math.min(1, (t - e.t) / (e.until - e.t));
      Object.assign(c, { at: "segment", seg: e.seg, x: from + (to - from) * f });
    } else if (e.event === "wait")
      Object.assign(c, {
        at: e.node === edges.length - 1 ? "summit" : "bay",
        node: e.node,
        x: edges[e.node],
        reason: e.reason,
        since: e.t,
      });
    else Object.assign(c, { at: "summit", dir: "down", x: edges.at(-1) });
    crews.push(c);
  }
  crews.sort((a, b) => a.id - b.id);
  const closed = new Map();
  for (const e of data.closures)
    if (e.t <= t) closed.set(e.seg, (closed.get(e.seg) ?? 0) + (e.event === "close" ? 1 : -1));
  const blocks = [];
  for (const b of data.blocks.values())
    if (b.down <= t)
      blocks.push({
        ...b,
        at: t >= b.end ? "set" : t >= b.start ? "setting" : "stock",
        done: t >= b.start ? Math.min(1, (t - b.start) / ((Number.isFinite(b.end) ? b.end - b.start : log.config.set_min * 60000))) : 0,
      });
  const waiting = upto(data.dispatches, t) - upto(data.departures, t),
    head = data.base[upto(data.base, t, (r) => r.t) - 1];
  return {
    t,
    crews,
    blocks,
    closed: [...closed].filter(([, v]) => v > 0).map(([k]) => k),
    waiting,
    baseReason: waiting && head?.event === "wait" ? head.reason : null,
    delivered: upto(data.delivered, t),
    unloaded: upto(data.unloaded, t),
    returned: upto(data.returned, t),
  };
}

// Lane distance to twin coordinates [south, east, height], in meters.
export function place(log, x, east = 0) {
  const z = log.config.height_m,
    d = ramp(10, z),
    f = x / log.edges_m.at(-1);
  // Levers climb the face itself. Their lane distance only encodes height.
  if (log.path === "face") return [R - (R - radius(z)) * f, east, z * f];
  return [d.foot - d.run * f, east, z * f];
}
