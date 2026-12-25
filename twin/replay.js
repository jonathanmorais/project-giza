import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { H, R, radius } from "./model.js";
import { ramp } from "./analysis.js";
import { prepare, stateAt, place, upto } from "./replay-state.js";
import a from "../experiments/construction-clock/logs/priority-100m.json";
import b from "../experiments/construction-clock/logs/priority-150m.json";
import c from "../experiments/construction-clock/logs/alternating-150m.json";
import d from "../experiments/construction-clock/logs/priority-closure.json";
import e2 from "../experiments/construction-clock/logs/summit-2-places.json";
import e1 from "../experiments/construction-clock/logs/summit-1-place.json";
import s4 from "../experiments/construction-clock/logs/setting-4-teams.json";
import s2 from "../experiments/construction-clock/logs/setting-2-teams.json";
import t1 from "../experiments/lane-tools/logs/crews-alternating.json";
import t2 from "../experiments/lane-tools/logs/drums.json";
import t3 from "../experiments/lane-tools/logs/levers.json";
import t4 from "../experiments/lane-tools/logs/small-pyramids.json";

const $ = (id) => document.getElementById(id),
  logs = [a, b, c, d, e2, e1, s4, s2, t1, t2, t3, t4],
  UP = "#f2a65a",
  DOWN = "#5cc9c0",
  SHUT = "#ff6b5e",
  STOCK = "#c58bd6",
  SETTING = "#ffe27a",
  SET = "#f4ead2",
  V = ([s, e, h]) => new T.Vector3(s, h, -e);
let data,
  t = 0,
  playing = false,
  stamp = 0,
  chart;

// ---- 3D view, in the twin's coordinates
let view;
try {
  view = world();
} catch {
  $("failed").hidden = false;
}
function world() {
  const host = $("viewport"),
    scene = new T.Scene(),
    cam = new T.PerspectiveCamera(36, 1, 1, 6000),
    renderer = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  host.prepend(renderer.domElement);
  const controls = new OrbitControls(cam, renderer.domElement);
  controls.maxPolarAngle = 1.54;
  controls.minDistance = 60;
  controls.maxDistance = 2400;
  scene.add(new T.HemisphereLight(0xfff3dd, 0x41585c, 2.1));
  const sun = new T.DirectionalLight(0xffe7bd, 2.2);
  sun.position.set(300, 500, 420);
  scene.add(sun);
  const ground = new T.Mesh(
    new T.CircleGeometry(1500, 64),
    new T.MeshStandardMaterial({ color: 0x24373a, roughness: 1 }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.4;
  scene.add(ground);
  const box = new T.BoxGeometry(1, 1, 1);
  let lane = new T.Group(),
    strips = [],
    markers = new Map(),
    stones = new Map();
  scene.add(lane);
  const paint = () => renderer.render(scene, cam);
  controls.addEventListener("change", paint);
  function size() {
    const w = host.clientWidth,
      h = host.clientHeight;
    renderer.setSize(w, h);
    cam.aspect = w / h;
    cam.updateProjectionMatrix();
    paint();
  }
  new ResizeObserver(size).observe(host);
  function mesh(points, faces, color) {
    const g = new T.BufferGeometry();
    g.setAttribute(
      "position",
      new T.Float32BufferAttribute(faces.flatMap((f) => f.flatMap((i) => V(points[i]).toArray())), 3),
    );
    g.computeVertexNormals();
    const o = new T.Mesh(
      g,
      new T.MeshStandardMaterial({ color, roughness: 1, side: T.DoubleSide, flatShading: true }),
    );
    lane.add(o);
    return o;
  }
  function setup() {
    lane.traverse((o) => {
      if (o.geometry && o.geometry !== box) o.geometry.dispose();
      o.material?.dispose();
    });
    scene.remove(lane);
    lane = new T.Group();
    scene.add(lane);
    strips = [];
    markers = new Map();
    stones = new Map();
    const { log } = data,
      z = log.config.height_m,
      r = radius(z),
      road = ramp(10, z);
    const corner = (q, h) => [[q, -q, h], [q, q, h], [-q, q, h], [-q, -q, h]];
    mesh(
      [...corner(R, 0), ...corner(r, z)],
      [[0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7], [4, 5, 6], [4, 6, 7]],
      0xb79a6b,
    );
    const edge = [];
    for (const p of corner(R, 0)) edge.push(V(p), V([0, 0, H]));
    lane.add(
      new T.LineSegments(
        new T.BufferGeometry().setFromPoints(edge),
        new T.LineBasicMaterial({ color: 0x9fb7b3, transparent: true, opacity: 0.45 }),
      ),
    );
    const side = (e) => [[R, e, 0], [road.foot, e, 0], [r, e, z]];
    if (log.path !== "face")
      mesh(
        [...side(-6), ...side(6)],
        [[0, 1, 2], [5, 4, 3], [1, 4, 5], [1, 5, 2]],
        0x7f7058,
      );
    log.edges_m.slice(1).forEach((x, i) => {
      const from = V(place(log, log.edges_m[i])),
        to = V(place(log, x)),
        strip = new T.Mesh(box, new T.MeshBasicMaterial({ color: 0x4a5b5b }));
      strip.scale.set(from.distanceTo(to) * (log.tool ? 0.8 : 1) - (log.tool ? 0 : 3), 0.6, 5);
      strip.position.copy(from).lerp(to, 0.5).add(new T.Vector3(0, 0.6, 0));
      strip.rotation.z = -Math.atan2(to.y - from.y, from.x - to.x);
      lane.add(strip);
      strips.push(strip);
      if (log.tool) {
        // One fixed station per stretch: a drum's walking circle or a frame.
        const wide = log.tool === "drum",
          rig = new T.Mesh(
            wide ? new T.CylinderGeometry(4, 4, 1, 20) : new T.BoxGeometry(2, 5, 2),
            new T.MeshStandardMaterial({ color: 0xd8c08f, roughness: 1 }),
          );
        rig.position.copy(from).lerp(to, 0.5).add(new T.Vector3(0, wide ? 1 : 2.5, i % 2 ? 11 : -11));
        lane.add(rig);
      } else if (i < log.edges_m.length - 2) {
        const bay = new T.Mesh(box, new T.MeshStandardMaterial({ color: 0xd8c08f, roughness: 1 }));
        bay.scale.set(16, 1.2, 36);
        bay.position.copy(to);
        lane.add(bay);
      }
    });
  }
  function marker(id, markers) {
    if (!markers.has(id)) {
      const o = new T.Mesh(box, new T.MeshStandardMaterial({ roughness: 0.7 }));
      lane.add(o);
      markers.set(id, o);
    }
    return markers.get(id);
  }
  function update(state) {
    const busy = new Map(state.crews.filter((k) => k.at === "segment").map((k) => [k.seg, k.dir]));
    strips.forEach((o, i) =>
      o.material.color.set(
        state.closed.includes(i) ? SHUT : busy.has(i) ? (busy.get(i) === "up" ? UP : DOWN) : "#4a5b5b",
      ),
    );
    for (const o of markers.values()) o.visible = false;
    const queue = new Map();
    for (const k of state.crews) {
      const o = marker(k.id, markers),
        up = k.dir === "up" && k.at !== "base";
      const spot = k.at === "segment" ? "" : k.at === "bay" ? k.at + k.node + k.dir : k.at,
        n = queue.get(spot) ?? 0;
      if (spot) queue.set(spot, n + 1);
      let p;
      if (k.at === "segment") p = place(data.log, k.x);
      else if (k.at === "bay") p = place(data.log, k.x, (up ? -1 : 1) * (11 + n * 9));
      else if (k.at === "summit") {
        p = place(data.log, k.x, 14 + (n % 4) * 10);
        p[0] -= 12 + Math.floor(n / 4) * 11;
      } else {
        p = place(data.log, 0, 14 + (n % 4) * 10);
        p[0] += 8 + Math.floor(n / 4) * 11;
      }
      const h = up ? 8 : 4;
      o.visible = true;
      o.scale.set(up ? 10 : 7, h, up ? 8 : 6);
      // Stations are close together, so relay loads are drawn smaller.
      if (data.log.tool) o.scale.multiplyScalar(0.6);
      o.position.copy(V(p)).add(new T.Vector3(0, h / 2 + 1, 0));
      o.material.color.set(k.at === "base" ? "#93a5a3" : up ? UP : DOWN);
    }
    // Schematic positions on the working level, away from the crews.
    for (const o of stones.values()) o.visible = false;
    const edge = place(data.log, data.log.edges_m.at(-1));
    let pile = 0;
    for (const k of state.blocks) {
      const o = marker(k.load, stones);
      let p, lift = 0;
      if (k.at === "stock") {
        p = [edge[0] - 8 - Math.floor(pile / 2) * 7, -10, edge[2]];
        lift = (pile++ % 2) * 5;
      } else {
        p = [edge[0] - 8 - (k.seat % 8) * 9, -22 - Math.floor(k.seat / 8) * 9, edge[2]];
        while (p[1] < -52) p = [p[0] - 4.5, p[1] + 31.5, p[2] + 5];
        lift = (1 - k.done) * 6;
        if (data.log.layout === "piles") {
          // Small stepped piles of 14 blocks: nine, four, one.
          const pile = Math.floor(k.seat / 14),
            j = k.seat % 14,
            [side, level, q] = j < 9 ? [3, 0, j] : j < 13 ? [2, 1, j - 9] : [1, 2, 0];
          p = [
            edge[0] - 14 - (pile % 3) * 27 - ((q % side) - (side - 1) / 2) * 7,
            -26 - Math.floor(pile / 3) * 27 - (Math.floor(q / side) - (side - 1) / 2) * 7,
            edge[2] + level * 4.7,
          ];
        }
      }
      o.visible = true;
      o.scale.set(6, 4.5, 6);
      o.position.copy(V(p)).add(new T.Vector3(0, 2.4 + lift, 0));
      o.material.color.set(k.at === "stock" ? STOCK : k.at === "setting" ? SETTING : SET);
    }
    paint();
  }
  function aim() {
    const near = data?.log.path === "face";
    controls.target.set(near ? 40 : 365, near ? 25 : 5, 0);
    cam.position.set(near ? 330 : 610, near ? 170 : 300, near ? 260 : 690);
    controls.update();
    paint();
  }
  function summit() {
    const [s, , h] = place(data.log, data.log.edges_m.at(-1));
    controls.target.set(s - 32, h, 5);
    cam.position.set(s + 95, h + 105, 120);
    controls.update();
    paint();
  }
  aim();
  return { setup, update, aim, summit };
}

// ---- Time-distance diagram: every crossing should happen at a bay line
const canvas = $("chart"),
  pad = { l: 46, r: 12, t: 12, b: 26 };
function drawChart() {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    k = Math.min(2, devicePixelRatio);
  if (!w) return;
  chart = document.createElement("canvas");
  chart.width = canvas.width = w * k;
  chart.height = canvas.height = h * k;
  const g = chart.getContext("2d"),
    { log } = data,
    length = log.edges_m.at(-1),
    X = (v) => pad.l + (v / log.end) * (w - pad.l - pad.r),
    Y = (v) => h - pad.b - (v / length) * (h - pad.t - pad.b);
  g.scale(k, k);
  g.font = "12px system-ui";
  g.fillStyle = "#a9bbb8";
  g.strokeStyle = "#31474a";
  for (const x of log.edges_m) {
    g.beginPath();
    g.moveTo(pad.l, Y(x));
    g.lineTo(w - pad.r, Y(x));
    g.stroke();
  }
  g.textAlign = "right";
  g.fillText("0 m", pad.l - 6, Y(0) + 4);
  g.fillText(Math.round(log.path === "face" ? log.config.height_m : length) + " m", pad.l - 6, Y(length) + 6);
  g.textAlign = "center";
  for (let i = 0; i <= 8; i++) g.fillText(i + " h", X(i * 3600000) - (i === 8 ? 8 : 0), h - 8);
  const open = new Map();
  g.fillStyle = "rgba(255,107,94,.35)";
  for (const e of data.closures)
    if (e.event === "close") open.set(e.seg, e.t);
    else {
      const top = Y(log.edges_m[e.seg + 1]);
      g.fillRect(X(open.get(e.seg)), top, X(e.t) - X(open.get(e.seg)), Y(log.edges_m[e.seg]) - top);
    }
  g.lineWidth = 1.3;
  for (const e of log.events) {
    if (e.event !== "enter") continue;
    const up = e.dir === "up",
      from = log.edges_m[up ? e.seg : e.seg + 1],
      to = log.edges_m[up ? e.seg + 1 : e.seg],
      start = Math.max(e.t, 0),
      end = Math.min(e.until, log.end),
      at = (v) => Y(from + ((to - from) * (v - e.t)) / (e.until - e.t));
    if (end <= start) continue;
    g.strokeStyle = up ? UP : DOWN;
    g.beginPath();
    g.moveTo(X(start), at(start));
    g.lineTo(X(end), at(end));
    g.stroke();
  }
}
function drawHead() {
  if (!chart) return;
  const g = canvas.getContext("2d"),
    k = canvas.width / canvas.clientWidth,
    x = pad.l + (t / data.log.end) * (canvas.clientWidth - pad.l - pad.r);
  g.clearRect(0, 0, canvas.width, canvas.height);
  g.drawImage(chart, 0, 0);
  g.fillStyle = "#fff";
  g.fillRect(x * k - 1, pad.t * k, 2, canvas.height - (pad.t + pad.b) * k);
}
function scrub(e) {
  const box = canvas.getBoundingClientRect();
  stop();
  go(((e.clientX - box.left - pad.l) / (box.width - pad.l - pad.r)) * data.log.end);
}
canvas.onpointerdown = (e) => {
  canvas.setPointerCapture(e.pointerId);
  scrub(e);
};
canvas.onpointermove = (e) => canvas.hasPointerCapture(e.pointerId) && scrub(e);

// ---- Controls and readouts
const clock = (ms) =>
  [3600000, 60000, 1000].map((v, i) => String(Math.floor(ms / v) % (i ? 60 : 99)).padStart(2, "0")).join(":");
function describe(k) {
  if (k.at === "base") return "At base";
  if (k.at === "segment") return `${k.dir === "up" ? "Going up" : "Returning"} · ${data.log.path === "face" ? Math.round(place(data.log, k.x)[2]) + " m high" : Math.round(k.x) + " m"}`;
  const spot = k.at === "summit" ? "Summit" : `${data.log.tool ? "Station" : "Bay"} ${k.node}`;
  return k.reason ? `${spot} · ${k.reason} · ${Math.round((t - k.since) / 60000)} min` : `${spot} · unloading`;
}
function go(v) {
  t = Math.max(0, Math.min(data.log.end, Math.round(v)));
  const s = stateAt(data, t);
  view?.update(s);
  drawHead();
  $("time").value = t;
  $("now").textContent = clock(t);
  $("delivered").textContent = s.delivered;
  $("unloaded").textContent = s.unloaded;
  $("returned").textContent = s.returned;
  $("waiting").textContent = s.waiting;
  const count = (at) => s.blocks.filter((k) => k.at === at).length,
    { set_teams: teams, stock_max: room } = data.log.config;
  $("setting").hidden = !teams;
  if (teams) {
    $("set").textContent = count("set");
    $("stock").textContent = count("stock") + (room === null ? "" : ` / ${room}`);
    $("teams").textContent = `${count("setting")} / ${teams}`;
  }
  $("base").textContent = s.baseReason ? `Next load held: ${s.baseReason}` : "No load held at the base";
  $("crews").replaceChildren(
    ...s.crews.map((k) => {
      const li = document.createElement("li"),
        name = document.createElement("b");
      name.textContent = `${data.log.unit ?? "Crew"} ${k.id + 1}`;
      li.dataset.state = k.at === "base" ? "base" : k.dir;
      li.append(name, " " + describe(k));
      return li;
    }),
  );
}
function stop() {
  playing = false;
  $("play").textContent = "▶ Play";
}
function tick(now) {
  if (!playing) return;
  go(t + (now - stamp) * Number($("speed").value));
  stamp = now;
  if (t >= data.log.end) stop();
  else requestAnimationFrame(tick);
}
$("play").onclick = () => {
  if (playing) return stop();
  if (t >= data.log.end) go(0);
  playing = true;
  $("play").textContent = "Ⅱ Pause";
  stamp = performance.now();
  requestAnimationFrame(tick);
};
function step(way) {
  stop();
  const rows = data.log.events,
    i = upto(rows, way > 0 ? t : t - 1, (e) => e.t) - (way > 0 ? 0 : 1);
  go(rows[i]?.t ?? (way > 0 ? data.log.end : 0));
}
$("back").onclick = () => step(-1);
$("next").onclick = () => step(1);
$("time").oninput = (e) => {
  stop();
  go(e.target.valueAsNumber);
};
$("summit").onclick = () => view?.summit();
$("fit").onclick = () => view?.aim();
function load(log, at = 0) {
  const next = prepare(log),
    moved = data?.log.path !== log.path;
  data = next;
  stop();
  $("time").max = log.end;
  view?.setup();
  if (moved) view?.aim();
  drawChart();
  const s = log.summary;
  $("result").textContent =
    `${s.delivered} of ${s.dispatched} dispatched loads reached the summit in the shift, and ${s.unloaded} were unloaded. ` +
    (log.config.set_teams ? `${s.set} blocks were set. ` : "") +
    (s.sustains
      ? `The ${log.config.interval_min}-minute interval holds.`
      : `The ${log.config.interval_min}-minute interval does not hold.`) +
    (log.people ? ` ${log.people} people. The shift starts with loads already on the way.` : "");
  go(at);
}
logs.forEach((log, i) => $("scenario").add(new Option(log.title, i)));
$("scenario").onchange = (e) => load(logs[e.target.value], t);
$("file").onchange = async (e) => {
  try {
    $("error").textContent = "";
    load(JSON.parse(await e.target.files[0].text()));
    $("scenario").selectedIndex = -1;
  } catch (error) {
    $("error").textContent = "Could not open this log: " + error.message;
  }
};
new ResizeObserver(() => {
  drawChart();
  drawHead();
}).observe(canvas);
load(logs[0]);
