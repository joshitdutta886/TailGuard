"""Alert decisions use video seconds and tracked positions. No camera or model needed."""

from dataclasses import dataclass

import config
from access import AccessCycle


@dataclass
class Visit:
    start: float
    last: float
    side: str = ""
    candidate: str = ""
    frames: int = 0
    severity: str = ""
    crossed: bool = False

    def observe(self, side):
        """Wait for several consistent observations on each side of the line."""
        if side != self.candidate:
            self.candidate = side
            self.frames = 0
        self.frames += 1
        if not side or side == self.side or self.frames < config.CONFIRM_FRAMES:
            return None

        previous = self.side
        self.side = side
        if previous:
            return "entry" if side == "door" else "exit"


class Rules:
    def __init__(self):
        self.visits = {}
        self.cycle = None
        self.history = []

    def close_cycle(self, end):
        cycle = self.cycle
        if cycle:
            self.history.append(dict(start=cycle.start, end=end,
                                     entries=sorted(cycle.entries), exits=sorted(cycle.exits),
                                     severity=cycle.severity))
            self.cycle = None

    def update(self, t, positions, door_open, blocked=None, visible=None):
        """Use the door signal to start and finish access cycles."""
        events = []
        if door_open and self.cycle is None:
            self.cycle = AccessCycle(t)
        elif not door_open:
            self.close_cycle(t)

        if self.cycle:
            self.cycle.check_visibility(positions if visible is None else visible)
        for person, visit in list(self.visits.items()):
            if t - visit.last > config.LEAVE_GRACE:
                events.extend(self.end_visit(person))
            elif person not in positions:
                visit.frames = 0

        for person, side in positions.items():
            visit = self.visits.setdefault(person, Visit(t, t))
            visit.last = t
            direction = visit.observe(side)
            if self.cycle:
                if blocked and person in blocked and visit.side == "floor" and not visit.crossed:
                    self.cycle.blocked[person] = (blocked[person], t)
                if direction:
                    visit.crossed = True
                    events.extend(self.cycle.crossing(person, direction, t))
            if not visit.crossed:
                seconds = t - visit.start
                level = ""
                if seconds >= config.LOITER_HIGH_SECONDS:
                    level = "HIGH"
                elif seconds >= config.LOITER_SECONDS:
                    level = "MEDIUM"
                if level and level != visit.severity:
                    visit.severity = level
                    events.append(self.loiter_event(person, visit, True))
        return events

    def loiter_event(self, person, visit, notify):
        seconds = visit.last - visit.start
        return dict(key=f"loitering-{person}-{visit.start:.3f}",
                    kind="loitering", severity=visit.severity,
                    title=f"ID {person} in door zone for {seconds:.1f}s",
                    time=visit.start, duration=seconds, notify=notify)

    def end_visit(self, person):
        visit = self.visits.pop(person)
        if visit.severity:
            return [self.loiter_event(person, visit, False)]
        return []

    def finish(self):
        self.close_cycle(None)  # recording ended before a visible close
        events = []
        for person in list(self.visits):
            events.extend(self.end_visit(person))
        return events
