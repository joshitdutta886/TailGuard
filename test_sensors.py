import unittest

import numpy as np

from door_state import DoorState
from tracking import Identities


class SensorTests(unittest.TestCase):
    def test_masked_person_and_open_close(self):
        state = DoorState([[.2, .2], [.8, .2], [.8, .8], [.2, .8]])
        closed = np.zeros((90, 160, 3), np.uint8)
        opened = closed.copy()
        opened[20:70, 40:110] = 200
        self.assertFalse(state.update(closed, []))
        for _ in range(5):
            self.assertFalse(state.update(opened, [[40, 20, 110, 70]]))
        self.assertFalse(state.update(opened, []))
        self.assertFalse(state.update(closed, []))
        for _ in range(3):
            state.update(opened, [])
        self.assertTrue(state.open)
        self.assertTrue(state.update(closed, [[0, 0, 160, 90]]))
        for _ in range(3):
            state.update(closed, [])
        self.assertFalse(state.open)

    def test_rejoin_and_simultaneous_ids(self):
        ids = Identities()
        box = [10, 15, 100, 200]
        ids.resolve([(1, box, .9)], 0)
        self.assertEqual(ids.resolve([(2, box, .9)], .2)[0][0], 1)
        both = ids.resolve([(1, box, .9), (2, box, .9)], .3)
        self.assertEqual(len({person for person, _, _ in both}), 2)
        self.assertEqual(ids.resolve([(3, box, .9)], 1.5)[0][0], 3)

    def test_person_in_reference_moves_away(self):
        state = DoorState([[.2, .2], [.8, .2], [.8, .8], [.2, .8]])
        closed = np.zeros((90, 160, 3), np.uint8)
        occupied = closed.copy()
        occupied[20:70, 40:80] = 200
        state.update(occupied, [[40, 20, 80, 70]])
        for _ in range(5):
            self.assertFalse(state.update(closed, []))
