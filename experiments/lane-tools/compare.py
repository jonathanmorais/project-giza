# SPDX-License-Identifier: Apache-2.0
"""Compare Gabriel's three proposals with eight alternating crews."""
import argparse
import csv
import io
import json
import math
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from tools import (HERE, LANE, SHIFT, STROKES, arrays, direct, drum, drums,
                   levers, measure, setting, stroke_seconds)
from stress import pace

RUNS, SHIFTS, TARGET = 20, 5, 57       # 57 of 60 loads counts as keeping up
SLOW = 10                              # shifts when a load takes days to climb
# About 312 people haul in every design. Hodges's lever is a timed control,
# not Gabriel's rig: six people, 813 mm in 200 s plus 20 s sideways.
HAUL = {
    "8 crews, alternating": (direct, {}),
    "drums, 20 cm radius": (drums, {"stations": 68}),
    "levers, 20 cm radius": (levers, {"rigs": 39}),
    "levers, 5 cm radius": (levers, {"rigs": 39, "radius_cm": 5}),
    "Hodges lever": (levers, {"rigs": 52, "people": 6, "stroke_s": 220,
                              "strokes": 91}),
}
SET = {"8 crews, level courses": (setting, {"teams": 8, "piles": False}),
       "8 crews, small pyramids": (setting, {"teams": 8, "piles": True})}
MIDDLE = dict(slow=.9, pace=pace(), vary_move=.1, vary_work=.36,
              supply_min=8, vary_supply=1, supply_start=8)
HARD = dict(slow=.67, pace=pace(25), vary_move=.2, vary_work=.36,
            supply_min=10, vary_supply=1, supply_start=4)
STRESS = {
    "exact times": {}, "10% spread": {"vary_move": .1, "vary_work": .1},
    "20% spread": {"vary_move": .2, "vary_work": .2},
    "fatigue, cool": {"pace": pace()}, "fatigue, WBGT 25 C": {"pace": pace(25)},
    "friction 0.3": {"friction": .3}, "one stage shut 60 min": {"shut": 60},
    "irregular quarry": {"supply_min": 8, "vary_supply": 1,
                         "supply_start": 8},
    "middle": MIDDLE, "hard": HARD}
STAGE = {direct: 3, drums: 34, levers: 19, setting: 3}
RESET = {"middle": 2, "hard": 5}


def length(args):
    return SLOW if args.get("radius_cm") == 5 else SHIFTS


def one(job):
    make, args, seed = job
    return measure(make(seed=seed, **args), length(args))


def prepare(make, base, stress, reset):
    args = {**base, **stress}
    shut = args.pop("shut", None)
    if shut:
        args["closures"] = ((STAGE[make], (length(args) - 1) * 480 + 120,
                              shut),)
    if make is not direct:
        args["reset_min"] = reset
    if args.get("friction") == .3 and make in (direct, setting):
        args["crews"] = 6                  # 52 people each, 312 in all
    return make, args


def cases():
    for group, designs in (("hauling", HAUL), ("setting", SET)):
        for name, (make, base) in designs.items():
            for label, stress in STRESS.items():
                yield group, name, label, RESET.get(label, 2), \
                    prepare(make, base, stress, RESET.get(label, 2))
            if make is not direct and base.get("piles", True):
                for reset in (0, 1, 3, 5, 10):
                    for label in ("exact times", "10% spread"):
                        yield group, name, label, reset, \
                            prepare(make, base, STRESS[label], reset)


def results(pool):
    todo = list(cases())
    runs = [RUNS if a.get("piles") or any(a.get(k) for k in (
        "vary_move", "vary_work", "vary_supply")) else 1
        for *_, (_, a) in todo]
    got = list(pool.map(one, [(m, a, s) for (*_, (m, a)), n in
                              zip(todo, runs) for s in range(n)],
                        chunksize=4))
    rows, at = [], 0
    for (group, name, label, reset, (make, _)), n in zip(todo, runs):
        part, at = got[at:at + n], at + n
        key = "set" if group == "setting" else "delivered"
        counts = sorted(p[key] for p in part)
        rows.append({
            "group": group, "design": name, "stress": label,
            "reset_min": "" if make is direct or
            name.endswith("level courses") else reset,
            "people": max(p["people"] for p in part), "measure": key,
            "runs": n, "median": f"{statistics.median(counts):g}",
            "p10": counts[n // 10], "p90": counts[n * 9 // 10],
            "first_load_h": round(statistics.median(
                p["first_load_h"] for p in part), 2)})
    return rows


def fewest(job):
    """Smallest workforce that keeps an 8-minute interval, exact times."""
    name, reset = job
    make, base = HAUL[name]
    for lines in (1, 2, 3):
        # A station cannot be freed more often than its cycle allows, so
        # smaller sizes than this are ruled out before any run.
        slot = lines * 480 * 60 / (TARGET - 1)
        if make is direct:
            sizes = range(1, 25)
        elif make is drums:
            low = LANE / drum()[0] / (slot - reset * 60)
            sizes = range(max(1, math.floor(low)), 260)
        else:
            strokes = base.get("strokes", STROKES)
            work = base.get("stroke_s") or \
                stroke_seconds(base.get("radius_cm", 20))
            sizes = range(math.floor(strokes * (work + reset * 60) / slot),
                          strokes + 1)
        for size in sizes:
            args = dict(base)
            if make is direct:
                args["crews"] = size
            else:
                args["stations" if make is drums else "rigs"] = size
                args["reset_min"] = reset
            got = measure(make(interval_min=8 * lines, **args),
                          length(args))
            if got["delivered"] * lines >= TARGET:
                return {"design": name, "reset_min": reset, "lines": lines,
                        "units_per_line": size,
                        "people": got["people"] * lines}
    return {"design": name, "reset_min": reset, "lines": "", "units_per_line":
            "", "people": "not reached"}


def workforce(pool):
    jobs = [("8 crews, alternating", 0)] + [
        (name, reset) for name in list(HAUL)[1:]
        for reset in (0, 1, 2, 3, 4, 5, 6)]
    return list(pool.map(fewest, jobs))


def stages(set_min=30, stroke_min=2.365625, reset=2):
    rows = []
    for a in arrays():
        lift = a["mean_strokes"] * (stroke_min + reset)
        rows.append({
            "piles_per_side": a["side"], "base_m": a["base_m"],
            "pile_blocks": a["piles"], "infill_blocks": a["infill"],
            "mean_strokes": round(a["mean_strokes"], 2),
            "extra_lift_min": round(lift, 1),
            "teams_level_courses": round(set_min / 8, 1),
            "teams_pile_phase": round((set_min + lift) / 8, 1),
            "lane_entrances": a["entrances"]})
    return rows


def table(rows):
    out = io.StringIO()
    w = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def shift_log(name, title, pair, **extra):
    """The last shift of a long run, with the state it starts from."""
    sim, people = pair
    sim.end = SHIFTS * SHIFT
    sim.run()
    t0 = sim.end - SHIFT
    old = [e for e in sim.log if e["t"] < t0]
    new = [e for e in sim.log if e["t"] >= t0]
    last, blocks, gone, base = {}, {}, {}, None
    for i, e in enumerate(old):
        if e["event"] == "enter" and e["dir"] == "up" and e["seg"] == 0:
            gone[e["load"]] = i
        if e["event"] == "wait" and "crew" not in e:
            base = i
        if "crew" in e:
            last[e["crew"]] = i
        if sim.c.set_teams and e["event"] in ("return", "set-start"):
            blocks.setdefault(e["load"], []).append(i)
        elif e["event"] == "set":
            del blocks[e["load"]]
    keep = {i for i in last.values()
            if sim.c.crews is not None or old[i]["event"] != "home"}
    keep |= {i for rows in blocks.values() for i in rows}
    waiting = [i for i, e in enumerate(old) if e["event"] == "dispatch"
               and (e["load"] not in gone or gone[e["load"]] in keep)]
    if base is not None and any(old[i]["load"] not in gone for i in waiting):
        keep.add(base)
    events = [old[i] for i in sorted(keep | set(waiting))] + new
    events = [{**e, "t": e["t"] - t0, **({"until": e["until"] - t0}
               if "until" in e else {})} for e in events]
    count = {k: sum(e["event"] == k for e in new)
             for k in ("dispatch", "deliver", "return", "home", "set")}
    head = {
        "id": name, "title": title, "schema": "giza-lane-log/1",
        "time_unit": "ms", "end": SHIFT, "config": asdict(sim.c),
        "edges_m": sim.edges, "people": people(), **extra,
        "summary": {
            "dispatched": count["dispatch"], "delivered": count["deliver"],
            "unloaded": count["return"], "returned": count["home"],
            "set": count["set"] if sim.c.set_teams else None,
            "base_queue_at_end": len(sim.backlog),
            "sustains": count["deliver"] >= TARGET}}
    body = ",\n".join(json.dumps(e, separators=(",", ":")) for e in events)
    return json.dumps(head, separators=(",", ":"))[:-1] + \
        ',"events":[\n' + body + "\n]}\n"


def logs():
    cv = {"vary_move": .1, "vary_work": .1, "seed": 1}
    return {
        "crews-alternating": shift_log(
            "crews-alternating", "Tools · 8 crews, alternating",
            direct(**cv)),
        "drums": shift_log(
            "drums", "Tools · Gabriel’s drums in series, 2 min reset",
            drums(68, **cv), tool="drum", unit="Sled"),
        "levers": shift_log(
            "levers", "Tools · Gabriel’s levers up the face, 2 min reset",
            levers(39, **cv), tool="lever", path="face", unit="Block"),
        "small-pyramids": shift_log(
            "small-pyramids", "Tools · small pyramids first, 8 teams",
            setting(8, True, **cv), layout="piles")}


def outputs():
    with ProcessPoolExecutor() as pool:
        return {"results.csv": table(results(pool)),
                "workforce.csv": table(workforce(pool)),
                "stages.csv": table(stages()),
                **{f"logs/{k}.json": v for k, v in logs().items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="compare with stored outputs, write nothing")
    check = parser.parse_args().check
    for name, text in outputs().items():
        path = Path(HERE / name)
        if not check:
            path.write_text(text, encoding="utf-8")
        elif path.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{name} differs from a fresh run")
        if name.endswith("csv"):
            print(text)
