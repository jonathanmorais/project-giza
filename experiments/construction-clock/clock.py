# SPDX-License-Identifier: Apache-2.0
"""Event-driven clock for one hauling lane, with a replayable log.

The lane is a chain of single-direction segments joined by passing bays.
Time is held in integer milliseconds, so equal times are exactly equal and
a configuration always produces the same log. Only the standard library is
used. See README.md for assumptions and limits.
"""
from __future__ import annotations

import heapq
import math
import random
from collections import defaultdict
from dataclasses import asdict, dataclass

PATH_RATIO = math.sqrt(101)  # 10% grade, sprint/report.py
SHIFT = 8 * 3600 * 1000
INF = float("inf")


@dataclass(frozen=True)
class Config:
    height_m: float = 73.3
    interval_min: float = 8
    spacing_m: float | None = 100      # None: no intermediate bay
    dedicated: bool = False            # returning crews use another path
    policy: str = "loaded-priority"    # or "alternating"
    crews: int | None = None           # None: a new crew for every load
    v_up: float = 0.30
    v_down: float = 1.0
    top_min: float = 5                 # summit turnaround
    base_min: float = 0                # base turnaround before reuse
    gap_m: float = 20
    margin_s: float = 5
    bay_down: int = 2                  # returning crews per bay
    bay_up: int | None = None          # loaded crews per bay, None: no limit
    top_slots: int | None = None       # crews unloading at once, None: no limit
    top_room: int | None = None        # loaded crews queued at the summit
    set_teams: int | None = None       # None: stop at unloading
    set_min: float = 30                # time to set one block
    stock_max: int | None = None       # unloaded blocks not yet being set
    closures: tuple = ()               # (segment, start_min, duration_min)
    vary_move: float = 0               # coefficient of variation, each trip
    vary_work: float = 0               # same, unloading and setting times
    seed: int = 0
    supply_min: float | None = None    # mean minutes per block, None: no limit
    vary_supply: float = 0             # same, time between blocks
    supply_start: int = 1              # blocks ready when the shift starts
    pace: tuple = ()                   # loaded speed multiplier, each hour
    restart_s: float = 0               # lost when a stopped sled moves again


class Sim:
    def __init__(self, c: Config):
        if c.policy not in ("loaded-priority", "alternating"):
            raise ValueError("unknown policy")
        if min(c.height_m, c.interval_min, c.v_up, c.v_down) <= 0:
            raise ValueError("height, interval and speeds must be positive")
        if c.spacing_m is not None and c.spacing_m <= c.gap_m:
            raise ValueError("bay spacing must exceed the crew gap")
        if c.crews is not None and c.crews < 1:
            raise ValueError("at least one crew is required")
        if c.bay_down < 1 or (c.bay_up is not None and c.bay_up < 1):
            raise ValueError("bay capacity must be at least one")
        if (c.top_slots is not None and c.top_slots < 1) or \
                (c.top_room is not None and c.top_room < 0):
            raise ValueError("summit needs a slot and no negative room")
        if c.top_room is not None and c.top_slots is None:
            raise ValueError("summit room needs a slot limit")
        if c.set_teams is not None and (c.set_teams < 1 or c.set_min <= 0):
            raise ValueError("setting needs a team and a positive time")
        if c.stock_max is not None and (c.stock_max < 0 or
                                        c.set_teams is None):
            raise ValueError("a stock limit needs setting teams")
        if min(c.vary_move, c.vary_work, c.vary_supply) < 0:
            raise ValueError("variation cannot be negative")
        if c.supply_min is not None and (c.supply_min <= 0 or
                                         c.supply_start < 0):
            raise ValueError("supply needs a positive interval")
        if c.supply_min is None and c.vary_supply:
            raise ValueError("supply variation needs an interval")
        if c.pace and (len(c.pace) != 8 or min(c.pace) <= 0):
            raise ValueError("pace needs eight positive multipliers")
        if c.restart_s < 0:
            raise ValueError("restart time cannot be negative")
        self.c, self.length = c, PATH_RATIO * c.height_m
        s = self.length if c.spacing_m is None or c.dedicated else c.spacing_m
        n = max(1, math.ceil(self.length / s - 1e-9))
        self.n = n
        self.edges = [i * s for i in range(n)] + [self.length]
        for seg, start, minutes in c.closures:
            if not 0 <= seg < n or start < 0 or minutes <= 0:
                raise ValueError("closure outside the lane or shift")
        spans = [b - a for a, b in zip(self.edges, self.edges[1:])]
        self.up_ms = [round(x / c.v_up * 1000) for x in spans]
        self.down_ms = [round(x / c.v_down * 1000) for x in spans]
        self.gap_up = round(c.gap_m / c.v_up * 1000)
        self.gap_down = round(c.gap_m / c.v_down * 1000)
        self.end = SHIFT                         # other studies run longer
        self.t = self.seq = self.new_crew = 0
        self.heap, self.log = [], []
        self.up_in = [{} for _ in range(n)]      # crew -> time it leaves
        self.down_in = [{} for _ in range(n)]
        self.up_wait = [[] for _ in range(n)]    # crews held at a lower bay
        self.down_wait = [[] for _ in range(n + 1)]
        self.last_up = [-INF] * n
        self.last_down = [-INF] * n
        self.last_dir = [None] * n
        self.closed = [0] * n
        self.backlog = []                        # (load, scheduled time)
        self.base = list(range(c.crews or 0))    # crews ready at the base
        self.loading = {}                        # crew -> ready time
        self.top = set()                         # unloading or queued to
        self.unloading = {}                      # crew -> time it finishes
        self.top_queue = []                      # loaded, no slot yet
        self.load_of, self.why = {}, {}
        self.waits = defaultdict(int)
        self.delays, self.tops, self.returns = [], [], []
        self.return_start = {}
        self.next_dispatch, self.load = 0, 0
        self.unloaded = self.blocks_set = 0
        self.stock, self.stuck = [], []          # loads, crews still holding
        self.idle = list(range(c.set_teams or 0))
        self.setting = {}                        # team -> time it finishes
        self.peak = defaultdict(int)
        self.due = {}                            # planned end of each task
        self.last_end = {}                       # (seg, dir) -> exit time
        self.blocks, self.next_block = c.supply_start, INF
        self.arrived = 0

    def factor(self, cv, kind, load):
        """Lognormal multiplier, mean 1, fixed by seed, task and load."""
        if not cv:
            return 1.0
        var = math.log(1 + cv * cv)
        rng = random.Random(f"{self.c.seed}/{kind}/{load}")
        return math.exp(rng.gauss(-var / 2, math.sqrt(var)))

    def climb(self, a, b=None):
        """Planned time over segments a to b at the pace of this hour."""
        total = sum(self.up_ms[a:b])
        if not self.c.pace:
            return total
        return round(total / self.c.pace[self.t // 3600000 % 8])

    def planned(self, key):
        # Crews act on the plan. An overrun task may end at any moment.
        return max(self.t, self.due[key])

    def has_block(self):
        return self.c.supply_min is None or self.blocks > 0

    def next_supply(self):
        gap = self.c.supply_min * 60000 * self.factor(
            self.c.vary_supply, "supply", self.arrived)
        self.next_block = self.t + round(self.c.supply_min * 60000)
        self.push(self.t + round(gap), "block")

    def push(self, t, kind, arg=None):
        self.seq += 1
        heapq.heappush(self.heap, (t, self.seq, kind, arg))

    def emit(self, event, crew=None, **extra):
        row = {"t": self.t, "event": event}
        if crew is not None:
            row["crew"] = crew
        self.log.append({**row, **extra})

    # A wait is keyed by crew, or by "base" for the load heading the queue.
    def hold(self, key, direction, node, reason):
        old = self.why.get(key)
        if old and old[1] == reason:
            return
        self.release(key)
        self.why[key] = (self.t, reason, direction)
        who = {"load": self.backlog[0][0]} if key == "base" else \
            {"crew": key, "load": self.load_of[key]}
        self.emit("wait", dir=direction, node=node, reason=reason, **who)

    def release(self, key):
        if key in self.why:
            start, reason, direction = self.why.pop(key)
            self.waits[direction, reason] += self.t - start

    def base_eta(self):
        """Earliest time the next loaded crew could leave the base."""
        load = self.t if self.backlog else self.next_dispatch
        if not self.has_block():
            load = max(load, self.next_block)
        if self.c.crews is None or self.base:
            return load
        ready = list(self.loading.values()) + [
            t + round(self.c.base_min * 60000)
            for t in map(self.planned, self.down_in[0])]
        return max(load, min(ready, default=INF))

    def loaded_eta(self, seg):
        """Earliest unobstructed loaded entry into a segment."""
        best = self.base_eta() + self.climb(0, seg)
        for j in range(seg):
            for end in map(self.planned, self.up_in[j]):
                best = min(best, end + self.climb(j + 1, seg))
        for j in range(1, seg + 1):
            if self.up_wait[j]:
                best = min(best, self.t + self.climb(j, seg))
        if seg + 1 == self.n and self.up_bay_full(seg):
            # A full summit admits nobody until a crew finishes unloading.
            ends = [self.planned(k) for k in self.unloading]
            if self.stuck:
                ends += [self.planned(("team", k)) for k in self.setting]
            best = max(best, min(ends, default=self.t))
        return best

    def up_bay_full(self, seg):
        cap, node = self.c.bay_up, seg + 1
        if node == self.n:
            # Crews already on the last segment have a place reserved.
            return self.c.top_room is not None and \
                len(self.up_in[seg]) + len(self.top) >= \
                self.c.top_slots + self.c.top_room
        return cap is not None and \
            len(self.up_in[seg]) + len(self.up_wait[node]) >= cap

    def down_bay_full(self, seg):
        return seg > 0 and len(self.down_in[seg]) + \
            len(self.down_wait[seg]) >= self.c.bay_down

    def up_waiting(self, seg):
        if seg:
            return bool(self.up_wait[seg])
        return bool(self.backlog and self.has_block() and (self.c.crews is None or self.base))

    def block_up(self, seg):
        if self.closed[seg]:
            return "segment closed"
        if not self.c.dedicated:
            if self.down_in[seg]:
                return "returning crew in segment"
            # Yield only to a crew that has somewhere to go. Without this
            # condition two full bays can hold each other forever.
            if self.c.policy == "alternating" and \
                    self.last_dir[seg] == "up" and \
                    self.down_wait[seg + 1] and not self.down_bay_full(seg):
                return "return crew's turn"
        if self.up_bay_full(seg):
            return "summit full" if seg + 1 == self.n else "next bay full"
        if self.t - self.last_up[seg] < self.gap_up:
            self.push(self.last_up[seg] + self.gap_up, "wake")
            return "crew gap"
        return None

    def block_down(self, seg):
        if self.closed[seg]:
            return "segment closed"
        if not self.c.dedicated:
            if self.up_in[seg]:
                return "loaded crew in segment"
            if self.c.policy == "alternating":
                if self.last_dir[seg] == "down" and self.up_waiting(seg) \
                        and not self.up_bay_full(seg):
                    return "loaded crew's turn"
            elif self.down_ms[seg] + self.c.margin_s * 1000 >= \
                    self.loaded_eta(seg) - self.t:
                return "loaded crew due"
        if self.down_bay_full(seg):
            return "next bay full"
        if self.t - self.last_down[seg] < self.gap_down:
            self.push(self.last_down[seg] + self.gap_down, "wake")
            return "crew gap"
        return None

    def enter(self, crew, seg, direction):
        up = direction == "up"
        stopped = up and seg and crew in self.why
        self.release(crew)
        plan = self.climb(seg, seg + 1) if up else self.down_ms[seg]
        self.due[crew] = self.t + plan
        end = self.t + round(plan * self.factor(
            self.c.vary_move, direction, self.load_of[crew]))
        if stopped:
            self.due[crew] += round(self.c.restart_s * 1000)
            end += round(self.c.restart_s * 1000)
        # A faster crew cannot pass: it follows the one ahead at the gap.
        if self.c.vary_move or self.c.pace or self.c.restart_s:
            gap = self.gap_up if up else self.gap_down
            end = max(end, self.last_end.get((seg, up), -INF) + gap)
            self.last_end[seg, up] = end
        (self.up_in if up else self.down_in)[seg][crew] = end
        (self.last_up if up else self.last_down)[seg] = self.t
        self.last_dir[seg] = direction
        self.emit("enter", crew, load=self.load_of[crew], dir=direction,
                  seg=seg, until=end)
        self.push(end, "leave", (crew, seg, direction))

    def settle(self):
        """Start every move that the present state allows."""
        moved = True
        while moved:
            moved = False
            for seg in reversed(range(1, self.n)):
                if self.up_wait[seg]:
                    crew = self.up_wait[seg][0]
                    reason = self.block_up(seg)
                    if reason:
                        for held in self.up_wait[seg]:
                            self.hold(held, "up", seg, reason)
                    else:
                        self.up_wait[seg].pop(0)
                        self.enter(crew, seg, "up")
                        moved = True
            if self.backlog:
                reason = "no crew at base" if self.c.crews is not None \
                    and not self.base else "no block at base" \
                    if not self.has_block() else self.block_up(0)
                if reason:
                    self.hold("base", "up", 0, reason)
                else:
                    self.release("base")
                    load, scheduled = self.backlog.pop(0)
                    self.blocks -= 1
                    if self.c.crews is None:
                        crew, self.new_crew = self.new_crew, self.new_crew + 1
                    else:
                        crew = self.base.pop(0)
                    self.load_of[crew] = load
                    self.delays.append(self.t - scheduled)
                    self.enter(crew, 0, "up")
                    moved = True
            for node in range(1, self.n + 1):
                if self.down_wait[node]:
                    crew = self.down_wait[node][0]
                    reason = self.block_down(node - 1)
                    if reason:
                        for held in self.down_wait[node]:
                            self.hold(held, "down", node, reason)
                    else:
                        self.down_wait[node].pop(0)
                        self.enter(crew, node - 1, "down")
                        moved = True

    def unload(self):
        """Give free summit slots to loaded crews in order of arrival."""
        slots = self.c.top_slots
        while self.top_queue and (slots is None or
                                  len(self.top) - len(self.top_queue) < slots):
            crew = self.top_queue.pop(0)
            self.release(crew)
            if slots is not None:
                self.emit("unload", crew, load=self.load_of[crew])
            plan = self.c.top_min * 60000
            self.due[crew] = self.t + round(plan)
            self.unloading[crew] = self.t + round(plan * self.factor(
                self.c.vary_work, "unload", self.load_of[crew]))
            self.push(self.unloading[crew], "return", crew)
        for crew in self.top_queue:
            self.hold(crew, "up", self.n, "no unloading place")

    def leave_block(self, crew):
        """Put the block down and free the crew and its place."""
        self.release(crew)
        self.top.remove(crew)
        self.unloaded += 1
        self.return_start[crew] = self.t
        self.down_wait[self.n].append(crew)
        self.emit("return", crew, load=self.load_of[crew])
        if self.c.set_teams is not None:
            self.stock.append(self.load_of[crew])
            self.start_setting()
        self.unload()

    def start_setting(self):
        while self.idle and self.stock:
            team, load = self.idle.pop(0), self.stock.pop(0)
            plan = self.c.set_min * 60000
            self.due["team", team] = self.t + round(plan)
            self.setting[team] = self.t + round(plan * self.factor(
                self.c.vary_work, "set", load))
            self.emit("set-start", team=team, load=load)
            self.push(self.setting[team], "set", (team, load))

    def stock_full(self):
        return self.c.stock_max is not None and not self.idle and \
            len(self.stock) >= self.c.stock_max

    def apply(self, kind, arg):
        if kind == "dispatch":
            self.backlog.append((self.load, self.t))
            self.emit("dispatch", load=self.load)
            self.load += 1
            self.next_dispatch = self.t + round(self.c.interval_min * 60000)
            self.push(self.next_dispatch, "dispatch")
        elif kind == "block":
            self.arrived += 1
            self.blocks += 1
            self.emit("block")
            self.next_supply()
        elif kind == "leave":
            crew, seg, direction = arg
            load = self.load_of[crew]
            if direction == "up":
                del self.up_in[seg][crew]
                if seg + 1 < self.n:
                    self.up_wait[seg + 1].append(crew)
                else:
                    self.tops.append(self.t)
                    self.top.add(crew)
                    self.emit("deliver", crew, load=load)
                    self.top_queue.append(crew)
                    self.unload()
            else:
                del self.down_in[seg][crew]
                if seg:
                    self.down_wait[seg].append(crew)
                else:
                    self.returns.append(self.t - self.return_start[crew])
                    self.emit("home", crew, load=load)
                    if self.c.crews is not None:
                        ready = self.t + round(self.c.base_min * 60000)
                        self.loading[crew] = ready
                        self.push(ready, "ready", crew)
        elif kind == "return":
            del self.unloading[arg]
            if self.stock_full():
                self.stuck.append(arg)
                self.hold(arg, "up", self.n, "no room for blocks")
            else:
                self.leave_block(arg)
        elif kind == "set":
            team, load = arg
            del self.setting[team]
            self.blocks_set += 1
            self.emit("set", team=team, load=load)
            self.idle.append(team)
            self.start_setting()
            while self.stuck and not self.stock_full():
                self.leave_block(self.stuck.pop(0))
        elif kind == "ready":
            del self.loading[arg]
            self.base.append(arg)
        elif kind in ("close", "open"):
            self.closed[arg] += 1 if kind == "close" else -1
            self.emit(kind, seg=arg)

    def observe(self):
        up = sum(map(len, self.up_in)) + sum(map(len, self.up_wait))
        down = sum(map(len, self.down_in)) + \
            sum(map(len, self.down_wait[:-1]))
        for key, value in (("lane", up + down), ("up", up), ("down", down),
                           ("base_queue", len(self.backlog)),
                           ("summit_queue", len(self.down_wait[-1])),
                           ("unloading_queue", len(self.top_queue)),
                           ("stock", len(self.stock)),
                           ("loaded_in_bay",
                            max(map(len, self.up_wait)))):
            self.peak[key] = max(self.peak[key], value)

    def run(self):
        self.push(0, "dispatch")
        if self.c.supply_min is not None:
            self.next_supply()
        for seg, start, minutes in self.c.closures:
            self.push(round(start * 60000), "close", seg)
            self.push(round((start + minutes) * 60000), "open", seg)
        while self.heap and self.heap[0][0] < self.end:
            self.t = self.heap[0][0]
            while self.heap and self.heap[0][0] == self.t:
                _, _, kind, arg = heapq.heappop(self.heap)
                self.apply(kind, arg)
            self.settle()
            self.observe()
        self.t = self.end
        for key in list(self.why):
            self.release(key)
        return self.summary()

    def summary(self):
        c, half = self.c, SHIFT // 2
        # A load still at the base has already accumulated a real delay.
        delays = self.delays + [SHIFT - t for _, t in self.backlog]
        cycle = self.length * (1 / c.v_up + 1 / c.v_down) / 60 + \
            c.top_min + c.base_min
        pool = math.ceil(cycle / c.interval_min)
        away = len(self.top) + sum(map(len, self.down_wait)) + \
            sum(map(len, self.down_in))
        late = sum(t >= half for t in self.tops)
        starved = away > pool + 2
        slow = max(delays, default=0) > c.interval_min * 60000
        return {
            "dispatched": self.load, "departures": len(self.delays),
            "delivered": len(self.tops), "unloaded": self.unloaded,
            "set": self.blocks_set if c.set_teams is not None else None,
            "returned": len(self.returns),
            "returning_at_end": away, "base_queue_at_end": len(self.backlog),
            "max_departure_delay_min": round(
                max(delays, default=0) / 60000, 2),
            "mean_return_min": round(sum(self.returns) / 60000 /
                                     len(self.returns), 2)
            if self.returns else None,
            "delivered_per_hour_second_half": late / 4,
            "crew_lower_bound": pool, "peak": dict(self.peak),
            "wait_crew_min": {
                f"{d}: {r}": round(v / 60000, 1)
                for (d, r), v in sorted(self.waits.items()) if v},
            "sustains": not (starved or slow),
        }


def bound_m(interval_min, v_up=0.30, v_down=1.0, margin_s=0):
    return (interval_min * 60 - margin_s) / (1 / v_up + 1 / v_down)


def simulate(config=Config(), **changes):
    """Return the summary and a complete log document."""
    c = Config(**{**asdict(config), **changes})
    sim = Sim(c)
    summary = sim.run()
    return summary, {
        "schema": "giza-lane-log/1", "time_unit": "ms", "end": SHIFT,
        "config": asdict(c), "edges_m": sim.edges,
        "summary": summary, "events": sim.log}
