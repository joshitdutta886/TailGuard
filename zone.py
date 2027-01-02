"""Map a person's feet to a position relative to the marked door."""

import cv2
import numpy as np

import config


class Zone:
    def __init__(self, door, width, height):
        points = [(round(x * width), round(y * height)) for x, y in door]
        tl, tr, br, bl = points[:4]
        self.left, self.right = bl, br
        if len(points) == 6:
            front_left, front_right = points[4:]
        else:
            door_height = ((bl[1] - tl[1]) + (br[1] - tr[1])) / 2
            depth = round(config.FLOOR_DEPTH * door_height)
            front_left = (bl[0], min(bl[1] + depth, height))
            front_right = (br[0], min(br[1] + depth, height))
        self.outline = np.array([tl, tr, br, front_right, front_left, bl], np.int32)

    def distance(self, feet):
        """Vertical pixels from the threshold, positive on the floor."""
        x, y = feet
        x1, y1 = self.left
        x2, y2 = self.right
        if not x1 <= x <= x2 or x1 == x2:
            return None
        line_y = y1 + (y2 - y1) * (x - x1) / (x2 - x1)
        return y - line_y

    def locate(self, feet):
        if cv2.pointPolygonTest(self.outline, feet, False) < 0:
            return None
        distance = self.distance(feet)
        if distance is None or abs(distance) <= config.LINE_MARGIN:
            return ""
        return "floor" if distance > 0 else "door"
