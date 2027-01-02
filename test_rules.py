"""Run with python -m unittest -v. Each update represents one video frame."""

import unittest

from rules import Rules
from zone import Zone


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.rules = Rules()

    def frames(self, start, count, positions):
        events = []
        for n in range(count):
            events.extend(self.rules.update(start + n / 10, positions, True))
        return events

    def test_two_entries(self):
        self.frames(0, 3, {1: "floor", 2: "floor"})
        self.assertEqual(self.frames(.3, 3, {1: "door", 2: "floor"}), [])
        event, = self.frames(.6, 3, {1: "door", 2: "door"})
        self.assertEqual(event["severity"], "HIGH")
        self.assertTrue(event["notify"])

    def test_two_exits(self):
        self.frames(0, 3, {1: "door", 2: "door"})
        event, = self.frames(.3, 3, {1: "floor", 2: "floor"})
        self.assertEqual(event["severity"], "HIGH")
        self.assertIn("2 exits", event["title"])
        self.assertEqual(self.rules.cycle.exits, {1, 2})

    def test_opposite_directions(self):
        self.frames(0, 3, {1: "floor", 2: "door"})
        self.assertEqual(self.frames(.3, 3, {1: "door", 2: "floor"}), [])

    def test_separate_entries(self):
        for person, start in [(1, 0), (2, .8)]:
            self.rules.update(start - .1, {}, False)
            self.frames(start, 3, {person: "floor"})
            self.assertEqual(self.frames(start + .3, 3, {person: "door"}), [])

    def test_brief_jitter(self):
        self.frames(0, 3, {1: "floor"})
        self.frames(.3, 1, {1: "door"})
        self.frames(.5, 1, {1: "floor"})
        self.assertFalse(self.rules.visits[1].crossed)

    def test_loitering_updates_one_event(self):
        medium, high = self.frames(0, 315, {1: "floor"})
        final, = self.rules.finish()
        self.assertEqual([medium["severity"], high["severity"]], ["MEDIUM", "HIGH"])
        self.assertEqual(medium["key"], high["key"])
        self.assertEqual(final["key"], medium["key"])
        self.assertFalse(final["notify"])
        self.assertAlmostEqual(final["duration"], 31.4)

    def test_missed_detection(self):
        self.frames(0, 91, {1: "floor"})
        self.assertEqual(self.rules.update(9.5, {}, True), [])
        self.assertEqual(self.rules.update(10, {1: "floor"}, True)[0]["severity"], "MEDIUM")
        self.rules.update(12, {1: "floor"}, True)
        self.assertEqual(self.rules.visits[1].start, 12)

    def test_sloping_door(self):
        zone = Zone([(0, 0), (.8, 0), (.8, .6), (0, .4)], 100, 100)
        self.assertEqual(zone.locate((40, 50)), "")
        self.assertEqual(zone.locate((40, 61)), "floor")
        self.assertEqual(zone.locate((40, 39)), "door")
        self.assertIsNone(zone.locate((90, 50)))

    def test_hidden_entry(self):
        self.frames(0, 3, {1: "floor", 2: "floor"})
        self.rules.update(.3, {1: "floor", 2: "floor"}, True, blocked={1: 2})
        self.frames(.4, 11, {2: "floor"})
        event, = self.frames(1.5, 2, {2: "door"})
        self.assertEqual(event["severity"], "MEDIUM")
        self.assertIn("obscured", event["title"])
        self.assertEqual(self.rules.cycle.entries, {2})

    def test_visible_again_cancels_hidden_entry(self):
        self.frames(0, 3, {1: "floor", 2: "floor"})
        self.rules.update(.3, {1: "floor", 2: "floor"}, True, blocked={1: 2})
        self.rules.update(.4, {2: "floor"}, True, visible={1, 2})
        self.frames(.5, 10, {2: "floor"})
        self.assertEqual(self.frames(1.5, 2, {2: "door"}), [])

    def test_unrelated_entry_after_disappearance(self):
        self.frames(0, 3, {1: "floor", 2: "floor", 3: "floor"})
        self.rules.update(.3, {1: "floor", 2: "floor", 3: "floor"}, True, blocked={1: 2})
        self.frames(.4, 11, {2: "floor", 3: "floor"})
        self.assertEqual(self.frames(1.5, 2, {2: "floor", 3: "door"}), [])

    def test_long_opening(self):
        self.frames(0, 3, {1: "floor"})
        self.frames(.3, 3, {1: "door"})
        self.frames(.6, 70, {})
        self.frames(8, 3, {2: "floor"})
        event, = self.frames(8.3, 3, {2: "door"})
        self.assertEqual(event["severity"], "HIGH")

    def test_closed_door(self):
        for i in range(8):
            side = "floor" if i < 4 else "door"
            self.assertEqual(self.rules.update(i / 10, {1: side, 2: side}, False), [])
        self.assertIsNone(self.rules.cycle)

    def test_repeat_entry_same_identity(self):
        for i, side in enumerate(["floor", "door", "floor", "door"]):
            self.assertEqual(self.frames(.3 * i, 3, {1: side}), [])
        self.assertEqual(self.rules.cycle.entries, {1})
        self.assertEqual(self.rules.cycle.exits, {1})

    def test_approach_and_retreat(self):
        self.frames(0, 4, {1: "floor"})
        self.frames(.4, 3, {1: ""})
        self.frames(.7, 4, {1: "floor"})
        self.assertEqual(self.rules.cycle.entries, set())

    def test_cycle_history_and_incomplete_close(self):
        self.frames(0, 3, {1: "floor"})
        self.frames(.3, 3, {1: "door"})
        self.rules.update(.6, {}, False)
        self.rules.update(.7, {}, True)
        self.rules.finish()
        first, second = self.rules.history
        self.assertEqual(first["entries"], [1])
        self.assertEqual(first["end"], .6)
        self.assertIsNone(second["end"])
        self.assertEqual(second["entries"], [])

    def test_medium_upgrades_without_creating_another_alert(self):
        self.frames(0, 3, {1: "floor", 2: "floor"})
        self.rules.update(.3, {1: "floor", 2: "floor"}, True, blocked={1: 2})
        self.frames(.4, 11, {2: "floor"})
        medium, = self.frames(1.5, 2, {2: "door"})
        self.frames(2, 3, {3: "floor"})
        high, = self.frames(2.3, 3, {3: "door"})
        self.assertEqual(medium["key"], high["key"])
        self.assertEqual(high["severity"], "HIGH")

    def test_cropped_exit_needs_a_second_visible_track(self):
        from access import AccessCycle
        cycle = AccessCycle(1)
        boxes = {1: [0, 20, 20, 100], 2: [40, 10, 60, 70]}
        self.assertEqual(cycle.observe_exit(2, boxes, {1: "floor", 2: "door"}, {1, 2}), [])
        boxes[1][1] = 0
        self.assertEqual(cycle.observe_exit(3, boxes, {1: "floor", 2: "door"}, set()), [])
        self.assertEqual(cycle.crossing(2, "exit", 4), [])
        medium, = cycle.observe_exit(4, boxes, {1: "floor", 2: "floor"}, set())
        self.assertEqual(medium["severity"], "MEDIUM")
        self.assertEqual(cycle.exits, {2})
        high, = cycle.crossing(3, "exit", 5)
        self.assertEqual(medium["key"], high["key"])
        self.assertEqual(high["severity"], "HIGH")

    def test_single_exit_and_id_switch(self):
        from access import AccessCycle
        cycle = AccessCycle(1)
        cycle.observe_exit(2, {1: [0, 20, 20, 100]}, {1: "floor"}, {1})
        cycle.observe_exit(3, {2: [0, 0, 20, 100]}, {2: "door"}, {2})
        self.assertEqual(cycle.crossing(2, "exit", 4), [])
        self.assertEqual(cycle.observe_exit(4, {2: [0, 0, 20, 100]}, {2: "floor"}, set()), [])

    def test_both_directions_in_same_opening(self):
        self.frames(0, 3, {1: "floor", 2: "floor"})
        entry, = self.frames(.3, 3, {1: "door", 2: "door"})
        leaving, = self.frames(.6, 3, {1: "floor", 2: "floor"})
        self.assertNotEqual(entry["key"], leaving["key"])
        self.assertTrue(leaving["notify"])
