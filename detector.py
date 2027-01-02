"""One frame in, annotated frame and alerts out."""
import cv2
from ultralytics import YOLO

import config
from rules import Rules
from door_state import DoorState
from tracking import Identities
from zone import Zone

# Colours are in BGR order, as OpenCV expects
BLUE = (235, 165, 70)
GREEN = (90, 200, 90)
ORANGE = (40, 170, 245)
RED = (80, 80, 235)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


def clock(seconds):
    """83.4 -> '01:23.4'"""
    minutes, seconds = divmod(seconds, 60)
    return f"{int(minutes):02d}:{seconds:04.1f}"


class DoorDetector:
    def __init__(self, door, width, height):
        self.model = YOLO(config.MODEL_PATH)
        self.height = height
        self.zone = Zone(door, width, height)
        self.rules = Rules()
        self.state = DoorState(door)
        self.identities = Identities()
        self.seen_ids = set()
        self.banner = None

    def process(self, frame, t):
        people = self.identities.resolve(self._find_people(frame), t)
        boxes = {person: box for person, box, _ in people}
        opened = self.state.update(frame, boxes.values())
        positions = {}
        for person, box, confidence in people:
            feet = (round((box[0] + box[2]) / 2), round(box[3]))
            side = self.zone.locate(feet)
            if config.DEBUG:
                print(f"{t:.2f}s ID {person} feet={feet} position={side!r}")
            if side is not None:
                positions[person] = side
            cv2.circle(frame, feet, 6, WHITE, -1)

        blocked = self._blocked_people(boxes, positions)
        events = self.rules.update(t, positions, opened, blocked, boxes)
        if self.rules.cycle:
            new_ids = boxes.keys() - self.seen_ids
            events.extend(self.rules.cycle.observe_exit(t, boxes, positions, new_ids))
        self.seen_ids.update(boxes)
        for event in events:
            if event["notify"]:
                self.banner = (event["title"], t + config.BANNER_SECONDS)
                if config.DEBUG:
                    print(f"{t:.2f}s {event['title']}")
        self._draw(frame, people, positions, t)
        for event in events:
            event["snapshot"] = frame if event["notify"] else None
        return frame, events

    def _blocked_people(self, boxes, positions):
        """Find a person close to the line with another person in front."""
        blocked = {}
        band = config.OCCLUSION_BAND * self.height
        for person, side in positions.items():
            if side != "floor":
                continue
            left, top, right, bottom = boxes[person]
            distance = self.zone.distance(((left + right) / 2, bottom))
            if distance is None or not 0 < distance <= band:
                continue
            for other, other_side in positions.items():
                if other_side != "floor" or other == person:
                    continue
                x1, y1, x2, y2 = boxes[other]
                overlap = min(right, x2) - max(left, x1)
                if y2 > bottom + band and y1 < bottom and overlap >= (right - left) / 2:
                    blocked[person] = other
        return blocked

    def finish(self, t):
        events = self.rules.finish()
        for event in events:
            event["snapshot"] = None
        return events

    def _find_people(self, frame):
        result = self.model.track(
            frame,
            persist=True,
            classes=[0],
            conf=config.CONFIDENCE,
            tracker="bytetrack.yaml",
            verbose=False
        )[0]

        if result.boxes.id is None:
            return []

        detections = []

        for box, track_id, conf in zip(
            result.boxes.xyxy.tolist(),
            result.boxes.id.tolist(),
            result.boxes.conf.tolist()
        ):
            if box[3] - box[1] >= config.MIN_PERSON_HEIGHT * self.height:
                detections.append((int(track_id), box, conf))
        return detections

    def _draw(self, frame, people, positions, t):
        cv2.polylines(frame, [self.zone.outline], True, BLUE, 2)
        cv2.line(frame, self.zone.left, self.zone.right, ORANGE, 3)
        for person, box, confidence in people:
            colour = GREEN
            label = f"ID {person}  {confidence:.2f}"
            if person in positions:
                visit = self.rules.visits[person]
                colour = RED if visit.severity else ORANGE
                label += f"  {visit.side or 'waiting'}  {t - visit.start:.1f}s"
                if visit.crossed:
                    label += " crossed"
                if visit.severity:
                    label += " LOITERING"
            x1, y1, x2, y2 = map(int, box)
            cv2.rectangle(frame, (x1, y1), (x2, y2), colour, 2)
            self._label(frame, label, x1, max(24, y1), colour, BLACK)
        cycle = self.rules.cycle
        status = (f"OPEN   entries {len(cycle.entries)}   exits {len(cycle.exits)}"
                  if cycle else "CLOSED")
        if self.state.score is None:
            status += " (view blocked)"
        self._label(frame, f"{clock(t)}   estimated door: {status}   in zone: {len(positions)}",
                    0, self.height, BLACK, WHITE)
        if self.banner and t < self.banner[1]:
            self._label(frame, self.banner[0], 0, 26, RED, WHITE)

    @staticmethod
    def _label(frame, text, x, y, background, colour):
        """Text on a filled box whose bottom-left corner is at (x, y)."""
        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (x, y - h - 10), (x + w + 10, y), background, -1)
        cv2.putText(frame, text, (x + 5, y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 1, cv2.LINE_AA)
