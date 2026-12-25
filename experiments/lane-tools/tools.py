# SPDX-License-Identifier: Apache-2.0
"""Hauling tools on the lane of the construction clock.

Three proposals credited to Gabriel Correa Soares in experiments/gc are set
beside crews that pull a sled and take turns at the bays:
drums in series, paired levers up the face, and small pyramids first.
Dimensions, effort limits and efficiencies come from experiments/gc.
"""
from __future__ import annotations

import bisect
import csv
import itertools
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "construction-clock"))
from clock import PATH_RATIO, SHIFT, Config, Sim  # noqa: E402

HEIGHT = 73.3
LANE = PATH_RATIO * HEIGHT
WALK, EFFORT = 0.4, 200                 # m/s and N per person
HANDLE, DRUM_EFF, LEVER_EFF = 3, .75, .80
SLED_KG, BLOCK_KG, G = 150, 2500, 9.81
STROKE = .65                            # m gained by one lever stroke
TAKE = 3.785                            # m of rope per stroke
LEVER_EFFORT = 28.2                     # N per person at a 5 cm radius
STROKES = math.ceil(HEIGHT / STROKE)
HANDLERS = 2                            # people with each empty sled
TEAM = 8                                # people in a setting team


def pull(friction=.2):
    """Force along the 10% lane for a loaded sled, N."""
    slope = math.atan(.1)
    return (BLOCK_KG + SLED_KG) * G * (
        math.sin(slope) + friction * math.cos(slope))


def crew_size(friction=.2):
    return math.ceil(pull(friction) / EFFORT)


def drum(radius_cm=20, friction=.2):
    """Line speed in m/s and radius used, with four people on the drum.

    The radius shrinks when the pull would ask for more than 200 N each.
    """
    most = 4 * EFFORT * HANDLE * DRUM_EFF / pull(friction)
    radius = min(radius_cm / 100, most)
    return WALK * radius / HANDLE, radius


def stroke_seconds(radius_cm=20):
    """One 65 cm lift by two drums of four people."""
    if LEVER_EFFORT * radius_cm / 5 > EFFORT:
        raise ValueError("handle effort above the limit")
    return TAKE * HANDLE / (radius_cm / 100) / WALK


class Relay(Sim):
    """Loads pass from one fixed station to the next.

    A station moves one load at a time and must reset before the next one.
    Empty sleds may pass while it resets. With one_way nothing returns.
    """

    def __init__(self, config, reset_s, one_way=False):
        super().__init__(config)
        self.reset_ms, self.one_way = round(reset_s * 1000), one_way
        self.ready = [0] * self.n
        self.seg = None
        self.empties = 0

    def factor(self, cv, kind, load):
        if kind in ("up", "down", "reset"):
            kind = f"{kind}@{self.seg}"     # a new draw at every station
        return super().factor(cv, kind, load)

    def enter(self, crew, seg, direction):
        self.seg = seg
        super().enter(crew, seg, direction)

    def block_up(self, seg):
        if self.closed[seg]:
            return "segment closed"
        if self.up_in[seg]:
            return "tool in use"
        if self.t < self.ready[seg]:
            return "tool being reset"
        return super().block_up(seg)

    def apply(self, kind, arg):
        super().apply(kind, arg)
        if kind == "leave" and arg[2] == "up":
            crew, self.seg, _ = arg
            self.ready[self.seg] = self.t + round(self.reset_ms * self.factor(
                self.c.vary_move, "reset", self.load_of[crew]))
            self.push(self.ready[self.seg], "wake")

    def leave_block(self, crew):
        super().leave_block(crew)
        if self.one_way:
            self.down_wait[self.n].remove(crew)
            self.returns.append(0)
            self.emit("home", crew, load=self.load_of[crew])

    def observe(self):
        self.empties = max(self.empties, sum(map(len, self.down_in)) +
                           sum(map(len, self.down_wait[:-1])))


class Piles(Sim):
    """Crews on the lane, then blocks lifted inside separate piles."""

    def __init__(self, config, stroke_s, reset_s, strokes):
        super().__init__(config)
        self.lift_min = (stroke_s + reset_s) / 60
        self.levels, weights = zip(*sorted(strokes.items()))
        self.steps = list(itertools.accumulate(weights))

    def factor(self, cv, kind, load):
        base = super().factor(cv, kind, load)
        if kind != "set":
            return base
        rng = random.Random(f"{self.c.seed}/level/{load}")
        at = bisect.bisect(self.steps, rng.random() * self.steps[-1])
        extra = self.levels[min(at, len(self.levels) - 1)] * self.lift_min
        return base * (self.c.set_min + extra) / self.c.set_min


def arrays():
    """Stages of piles from experiments/gc/masonry.csv, bottom to top."""
    out = []
    with (HERE.parent / "gc" / "masonry.csv").open(newline="") as source:
        for r in csv.DictReader(source):
            side, rise = int(r["piles_per_side"]), float(r["height_m"])
            if not out or out[-1]["side"] != side:
                out.append({"side": side, "base_m": float(r["base_m"]),
                            "strokes": {}, "infill": 0, "level": 0})
            a = out[-1]
            a["strokes"][a["level"]] = a["strokes"].get(a["level"], 0) + \
                int(r["pile_blocks"])
            a["infill"] += int(r["infill_blocks"])
            a["level"] += math.ceil(rise / STROKE - 1e-9)
    for a in out:
        a["piles"] = sum(a["strokes"].values())
        a["mean_strokes"] = sum(k * v for k, v in a["strokes"].items()) / \
            a["piles"]
        a["entrances"] = 4 * (a["side"] - 1)   # both ends of every lane
    return out


def stage_at(height=HEIGHT):
    return min(arrays(), key=lambda a: abs(a["base_m"] - height))


def direct(crews=8, friction=.2, slow=1, **more):
    sim = Sim(Config(policy="alternating", crews=crews, bay_up=2,
                     v_up=.30 * slow, **more))
    return sim, lambda: crews * crew_size(friction)


def drums(stations, reset_min=2, radius_cm=20, friction=.2, slow=1, **more):
    speed, _ = drum(radius_cm, friction)
    sim = Relay(Config(policy="alternating", crews=None, bay_up=1,
                       spacing_m=LANE / stations, gap_m=.1,
                       v_up=speed * slow, **more), reset_min * 60)
    return sim, lambda: 4 * stations + HANDLERS * sim.empties


def levers(rigs, reset_min=2, radius_cm=20, stroke_s=None, people=8, slow=1,
           strokes=STROKES, friction=None, **more):
    """Rigs up the face. A rig that covers several strokes resets between."""
    each = strokes / rigs
    if each < 1:
        raise ValueError("more rigs than strokes needs a second line")
    work = (stroke_s or stroke_seconds(radius_cm)) / slow
    seconds = each * work + (each - 1) * reset_min * 60
    sim = Relay(Config(policy="alternating", crews=None, bay_up=1,
                       spacing_m=LANE / rigs, gap_m=.1,
                       v_up=LANE / rigs / seconds, **more),
                reset_min * 60, one_way=True)
    return sim, lambda: people * rigs


def setting(teams, piles, crews=8, reset_min=2, radius_cm=20, set_min=30,
            slow=1, friction=.2, **more):
    c = Config(policy="alternating", crews=crews, bay_up=2, set_teams=teams,
               set_min=set_min, stock_max=6, v_up=.30 * slow, **more)
    sim = Piles(c, stroke_seconds(radius_cm) / slow, reset_min * 60,
                stage_at()["strokes"]) if piles else Sim(c)
    return sim, lambda: crews * crew_size(friction) + TEAM * teams


def measure(pair, shifts=5):
    """Run several shifts back to back and count the last one."""
    sim, people = pair
    sim.end = shifts * SHIFT
    sim.run()
    start = sim.end - SHIFT
    done = [e for e in sim.log if e["event"] == "set"] \
        if sim.c.set_teams else None
    first = next((e["t"] for e in sim.log if e["event"] == "deliver"), None)
    return {"people": people(),
            "delivered": sum(t >= start for t in sim.tops),
            "set": sum(e["t"] >= start for e in done) if done is not None
            else None,
            "first_load_h": round(first / 3600000, 2) if first else None}
