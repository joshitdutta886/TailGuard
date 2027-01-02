"""Estimate a door contact signal from a fixed camera and a closed reference."""
import cv2
import numpy as np

import config


class DoorState:
    def __init__(self, door):
        self.size = (160, 90)
        polygon = np.rint(np.array(door[:4]) * self.size).astype(np.int32)
        self.mask = cv2.fillConvexPoly(np.zeros(self.size[::-1], np.uint8), polygon, 1)
        self.reference = None
        self.open = False
        self.pending = 0
        self.score = None

    def update(self, frame, boxes):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, self.size, interpolation=cv2.INTER_AREA)
        visible = self.mask.copy()
        scale = np.array(self.size) / frame.shape[1::-1]
        for box in boxes:
            start, end = (np.reshape(box, (2, 2)) * scale).astype(int)
            cv2.rectangle(visible, tuple(start), tuple(end), 0, -1)
        if self.reference is None:
            self.reference = small
            # Pixels hidden at calibration never supplied a closed-door reference.
            self.minimum_visible = max(20, self.mask.sum() * .2)
            self.mask = visible.copy()
        if visible.sum() < self.minimum_visible:
            self.pending = 0
            self.score = None
            return self.open  # insufficient evidence, hold the last estimate

        changed = cv2.absdiff(small, self.reference) > config.PIXEL_CHANGE
        self.score = (changed * visible).sum() / visible.sum()
        transition = self.score < config.CLOSE_SHARE if self.open else self.score > config.OPEN_SHARE
        self.pending = self.pending + 1 if transition else 0
        if self.pending >= config.STATE_FRAMES:
            self.open = not self.open
            self.pending = 0
        return self.open
