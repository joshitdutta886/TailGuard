"""Finds people with YOLO, tracks them, and decides when to raise
tailgating and loitering alerts. Also draws everything on the frame."""

from dataclasses import dataclass, field

import cv2
import numpy as np
from ultralytics import YOLO

import config

# Colours are in BGR order, as OpenCV expects
BLUE = (235, 165, 70)
GREEN = (90, 200, 90)
ORANGE = (40, 170, 245)
RED = (80, 80, 235)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


@dataclass
class Person:
    last_seen: float = 0.0
    feet: tuple = (0.0, 0.0)
    side: int = 0                    # +1 = in front of the door, -1 = through it
    came_out: bool = False           # first seen already at the door, so came out through it
    entered: float | None = None     # when they walked into the zone
    last_in_zone: float = 0.0
    loiter_level: str | None = None  # None, "MEDIUM" or "HIGH"

    def dwell(self):
        return self.last_in_zone - self.entered if self.entered is not None else 0.0


@dataclass
class Opening:
    """One opening of the door: from the first person arriving until the door area is empty again."""
    start: float
    last_busy: float
    went_through: set = field(default_factory=set)  # IDs of people who went in or came out


def clock(seconds):
    """83.4 -> '01:23.4'"""
    minutes, seconds = divmod(seconds, 60)
    return f"{int(minutes):02d}:{seconds:04.1f}"


class DoorDetector:
    def __init__(self, door, width, height):
        """door: the 4 corners of the door [top-left, top-right, bottom-right, bottom-left],
        optionally followed by 2 points marking the front edge of the floor area
        [front-left, front-right]. All as fractions of the frame width and height."""
        self.model = YOLO(config.MODEL_PATH)
        self.width, self.height = width, height

        points = [(x * width, y * height) for x, y in door]
        tl, tr, br, bl = points[:4]
        # The bottom edge of the door is the line people step over to go through
        self.door_line = (bl, br)

        # The zone is the door plus the floor in front of it
        if len(points) == 6:
            # Marked by the user: needed when the camera sees the door at an angle
            front_left, front_right = points[4:]
        else:
            # Automatic: a strip straight down, sized from the door's height,
            # so it stays sensible however far away the camera is
            door_height = ((bl[1] - tl[1]) + (br[1] - tr[1])) / 2
            floor = config.FLOOR_DEPTH * door_height
            front_left = (bl[0], min(bl[1] + floor, height))
            front_right = (br[0], min(br[1] + floor, height))
        self.zone = np.array([tl, tr, br, front_right, front_left, bl], dtype=np.int32)

        self.people = {}      # track ID -> Person
        self.aliases = {}     # new track ID -> the ID that person had before the tracker lost them
        self.opening = None   # the current door opening, if any
        self.banner = None    # (text, colour, hide_at)

    # ---------- main entry points ----------

    def process(self, frame, t):
        """Analyse one frame at video time t (seconds).
        Returns the annotated frame and a list of events to save."""
        events = []
        people = []
        in_zone = []

        for raw_id, box, conf in self._find_people(frame):
            feet = ((box[0] + box[2]) / 2, min(box[3], self.height - 1))
            inside = cv2.pointPolygonTest(self.zone, feet, False) >= 0
            track_id = self._identify(raw_id, feet, inside, t)
            people.append((track_id, box, conf))

            person = self.people[track_id]
            person.last_seen, person.feet = t, feet

            # Going in: their feet cross the door line
            side = self._side_of_door(feet)
            if person.side and side != person.side and self._below_door(feet):
                self._went_through(track_id, t, frame, events)
            person.side = side

            if inside:
                if person.entered is None or t - person.last_in_zone > config.LEAVE_GRACE:
                    person.entered = t
                person.last_in_zone = t
                in_zone.append(track_id)

        self._check_people_leaving(t, frame, events)
        self._check_opening(t, in_zone, events)
        self._draw(frame, people, t, len(in_zone))
        return frame, events

    def finish(self, t):
        """Call when the video ends, to close any open alerts."""
        events = []
        self._check_people_leaving(t + config.LEAVE_GRACE + 1, None, events)
        self._close_opening(events)
        return events

    # ---------- finding and following people ----------

    def _find_people(self, frame):
        result = self.model.track(frame, persist=True, classes=[0], conf=config.CONFIDENCE,
                                  tracker="bytetrack.yaml", verbose=False)[0]
        if result.boxes.id is None:
            return []
        people = []
        for box, track_id, conf in zip(result.boxes.xyxy.tolist(),
                                       result.boxes.id.tolist(),
                                       result.boxes.conf.tolist()):
            if box[3] - box[1] >= config.MIN_PERSON_HEIGHT * self.height:
                people.append((int(track_id), box, conf))
        return people

    def _identify(self, raw_id, feet, inside, t):
        """Returns the ID to use for this person.

        The tracker sometimes gives a person a new ID after they were hidden for a moment.
        If someone was lost near this spot very recently, it's the same person."""
        if raw_id in self.aliases:
            return self.aliases[raw_id]
        if raw_id in self.people:
            return raw_id

        for old_id, person in self.people.items():
            lost_for = t - person.last_seen
            distance = np.hypot(feet[0] - person.feet[0], feet[1] - person.feet[1])
            if 0 < lost_for <= config.REJOIN_SECONDS and distance < 0.2 * self.width:
                self.aliases[raw_id] = old_id
                return old_id

        # A new person whose first appearance is already at the door came out through it.
        # (People behind the frosted glass are too blurry to detect before that.)
        self.people[raw_id] = Person(came_out=inside)
        return raw_id

    def _side_of_door(self, point):
        """+1 if the point is in front of the door line, -1 if it is past it."""
        (x1, y1), (x2, y2) = self.door_line
        cross = (x2 - x1) * (point[1] - y1) - (y2 - y1) * (point[0] - x1)
        return 1 if cross > 0 else -1

    def _below_door(self, point):
        """True if the point is horizontally within the width of the door."""
        (x1, _), (x2, _) = self.door_line
        return min(x1, x2) <= point[0] <= max(x1, x2)

    # ---------- tailgating ----------

    def _went_through(self, track_id, t, frame, events):
        """Someone went in or came out through the door."""
        if self.opening is None:
            self.opening = Opening(start=t, last_busy=t)
        self.opening.last_busy = t

        before = len(self.opening.went_through)
        self.opening.went_through.add(track_id)
        count = len(self.opening.went_through)

        if count >= 2 and count > before:  # alert once per extra person, not on every frame
            snapshot = frame.copy() if frame is not None else None
            events.append(self._tailgating_event(t, snapshot, notify=True))
            self.banner = (f"TAILGATING - {count} people through door in one opening", RED,
                           t + config.BANNER_SECONDS)

    def _check_opening(self, t, in_zone, events):
        # People who are loitering don't keep the door "open", so two separate
        # entries past a loiterer are not merged into one opening
        busy = any(self.people[i].dwell() < config.LOITER_SECONDS for i in in_zone)
        if busy:
            if self.opening is None:
                self.opening = Opening(start=t, last_busy=t)
            self.opening.last_busy = t
        elif self.opening and t - self.opening.last_busy > config.DOOR_CLOSED_AFTER:
            self._close_opening(events)

    def _close_opening(self, events):
        if self.opening and len(self.opening.went_through) >= 2:
            # Update the saved event with how long the opening lasted
            events.append(self._tailgating_event(self.opening.last_busy, None, notify=False))
        self.opening = None

    def _tailgating_event(self, t, snapshot, notify):
        opening = self.opening
        return {
            "key": f"tailgating-{opening.start:.1f}",
            "kind": "tailgating",
            "severity": "HIGH",
            "title": f"{len(opening.went_through)} people through the door in one opening",
            "time": opening.start,
            "duration": t - opening.start,
            "snapshot": snapshot,
            "notify": notify,
        }

    # ---------- people leaving, and loitering ----------

    def _check_people_leaving(self, t, frame, events):
        for track_id, person in list(self.people.items()):
            if person.entered is None:
                if t - person.last_seen > 10:
                    del self.people[track_id]  # forget people who left long ago
                continue

            dwell = person.dwell()
            left = t - person.last_in_zone > config.LEAVE_GRACE

            if left:
                # Someone who came out of the door counts once they walk away,
                # unless they stayed long enough to be loitering
                if person.came_out and dwell < config.LOITER_SECONDS:
                    self._went_through(track_id, t, frame, events)
                if person.loiter_level:
                    severity = "HIGH" if dwell >= config.LOITER_HIGH_SECONDS else "MEDIUM"
                    events.append(self._loitering_event(track_id, person, severity,
                                                        f"Stood at the door for {dwell:.1f}s", None, False))
                person.entered, person.loiter_level, person.came_out = None, None, False

            elif person.loiter_level is None and dwell >= config.LOITER_SECONDS:
                person.loiter_level = "MEDIUM"
                self._raise_loitering(track_id, person, config.LOITER_SECONDS, ORANGE, t, frame, events)

            elif person.loiter_level == "MEDIUM" and dwell >= config.LOITER_HIGH_SECONDS:
                person.loiter_level = "HIGH"
                self._raise_loitering(track_id, person, config.LOITER_HIGH_SECONDS, RED, t, frame, events)

    def _raise_loitering(self, track_id, person, seconds, colour, t, frame, events):
        title = f"Standing at the door for {seconds}s"
        snapshot = frame.copy() if person.loiter_level == "MEDIUM" else None
        events.append(self._loitering_event(track_id, person, person.loiter_level, title, snapshot, True))
        self.banner = (f"LOITERING - person standing at door {seconds}s", colour, t + config.BANNER_SECONDS)

    @staticmethod
    def _loitering_event(track_id, person, severity, title, snapshot, notify):
        return {
            "key": f"loitering-{track_id}-{person.entered:.1f}",
            "kind": "loitering",
            "severity": severity,
            "title": title,
            "time": person.entered,
            "duration": person.dwell(),
            "snapshot": snapshot,
            "notify": notify,
        }

    # ---------- drawing ----------

    def _draw(self, frame, people, t, people_in_zone):
        cv2.polylines(frame, [self.zone], True, BLUE, 2)
        (x1, y1), (x2, y2) = self.door_line
        cv2.line(frame, (int(x1), int(y1)), (int(x2), int(y2)), BLUE, 2)

        for track_id, box, conf in people:
            person = self.people[track_id]
            colour, label = GREEN, f"ID {track_id}  {conf:.2f}"
            if person.last_in_zone == t:  # in the zone right now
                colour = ORANGE
                label += f"  {person.dwell():.1f}s"
                if person.loiter_level:
                    colour, label = RED, f"ID {track_id}  LOITERING  {person.dwell():.1f}s"
            x1, y1, x2, y2 = map(int, box)
            cv2.rectangle(frame, (x1, y1), (x2, y2), colour, 2)
            self._label(frame, label, x1, y1, colour, BLACK)

        self._label(frame, f"{clock(t)}   people in zone: {people_in_zone}",
                    0, self.height, BLACK, WHITE)

        if self.banner and t < self.banner[2]:
            text, colour, _ = self.banner
            cv2.rectangle(frame, (0, 0), (self.width, 40), colour, -1)
            cv2.putText(frame, text, (15, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, WHITE, 2, cv2.LINE_AA)

    @staticmethod
    def _label(frame, text, x, y, background, colour):
        """Text on a filled box whose bottom-left corner is at (x, y)."""
        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (x, y - h - 10), (x + w + 10, y), background, -1)
        cv2.putText(frame, text, (x + 5, y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 1, cv2.LINE_AA)
