# SPDX-License-Identifier: Apache-2.0
"""Checks on the tool models. The audit reads the event log only."""
import json
import math
import unittest

from compare import SHIFTS, logs
from tools import (LANE, SHIFT, STROKES, WALK, arrays, crew_size, direct, drum,
                   drums, levers, measure, pull, setting, stage_at,
                   stroke_seconds)

MIN = 60000


def audit(sim, reset_ms, one_way):
    """One load per station, no meeting, and a full reset between loads."""
    busy, free, where = {}, {}, {}
    for e in sim.log:
        if e["event"] != "enter":
            continue
        seg, up = e["seg"], e["dir"] == "up"
        node, at = where.get(e["crew"], (0, 0))
        assert node == (seg if up else seg + 1), "load jumped"
        assert e["t"] >= at, "load in two places"
        where[e["crew"]] = (seg + 1 if up else seg, e["until"])
        until, was_up = busy.get(seg, (0, None))
        assert e["t"] >= until or (not up and was_up is False), "meeting"
        if up:
            assert e["t"] >= free.get(seg, 0) - 1, "tool not reset"
            free[seg] = e["until"] + reset_ms
        else:
            assert not one_way
        busy[seg] = (max(until, e["until"]), up)


class ToolTest(unittest.TestCase):
    def test_force_matches_the_workshop(self):
        # experiments/gc: 7 degrees asks 8.33 kN, 42 people, 46.3 N on a drum.
        slope = math.radians(7)
        need = 2650 * 9.81 * (math.sin(slope) + .2 * math.cos(slope))
        self.assertAlmostEqual(need, 8330, delta=5)
        self.assertAlmostEqual(need * .05 / (4 * 3 * .75), 46.3, delta=.1)
        self.assertEqual(crew_size(), math.ceil(pull() / 200))
        self.assertAlmostEqual(stroke_seconds(5) / 60, 9.46, delta=.01)

    def test_a_drum_cannot_beat_the_effort_limit(self):
        for friction in (.2, .3, .4):
            speed, radius = drum(20, friction)
            self.assertLessEqual(pull(friction) * radius / 9, 200.001)
            self.assertAlmostEqual(speed, WALK * radius / 3)

    def test_one_drum_line_by_hand(self):
        for reset in (0, 2, 5):
            got = measure(drums(68, reset))["delivered"]
            cycle = LANE / 68 / drum()[0] + reset * 60
            self.assertLessEqual(abs(got - min(60, 28800 / cycle)), 1.01)

    def test_one_lever_line_by_hand(self):
        for reset in (0, 2, 5):
            got = measure(levers(39, reset))["delivered"]
            cycle = STROKES / 39 * (stroke_seconds() + reset * 60)
            self.assertLessEqual(abs(got - min(60, 28800 / cycle)), 1.01)

    def test_relays_are_safe(self):
        for spread in (0, .2):
            for seed in range(3):
                sim, _ = drums(40, 2, seed=seed)
                sim.end = 2 * SHIFT
                sim.run()
                audit(sim, 2 * MIN, False)
                sim, _ = drums(40, 0, seed=seed, vary_move=spread)
                sim.end = 2 * SHIFT
                sim.run()
                audit(sim, 0, False)
                sim, _ = levers(39, 0, seed=seed, vary_move=spread)
                sim.end = 2 * SHIFT
                sim.run()
                audit(sim, 0, True)

    def test_audit_catches_a_missing_reset(self):
        sim, _ = drums(68, 0)
        sim.end = 2 * SHIFT
        sim.run()
        with self.assertRaisesRegex(AssertionError, "reset"):
            audit(sim, 5 * MIN, False)

    def test_piles_match_the_block_table(self):
        got = arrays()
        self.assertEqual(sum(a["piles"] for a in got), 807283)
        self.assertEqual(sum(a["infill"] for a in got), 1503988)
        self.assertEqual(stage_at()["side"], 6)

    def test_piles_need_more_teams_than_level_courses(self):
        self.assertGreater(measure(setting(4, False), 3)["set"],
                           measure(setting(4, True), 3)["set"] + 15)

    def test_direct_crews_start_like_the_clock(self):
        sim, people = direct()
        sim.end = SHIFT
        sim.run()
        self.assertEqual((len(sim.tops), people()), (55, 312))

    def test_cut_logs_count_only_the_last_shift(self):
        for name, text in logs().items():
            log = json.loads(text)
            times = [e["t"] for e in log["events"]]
            self.assertEqual(times, sorted(times), name)
            self.assertEqual(log["summary"]["delivered"], sum(
                e["event"] == "deliver" and e["t"] >= 0
                for e in log["events"]), name)
        self.assertGreater(SHIFTS, 1)


if __name__ == "__main__":
    unittest.main()
