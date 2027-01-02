"""One alert per direction per opening. Only observed crossings enter the counts."""
from dataclasses import dataclass, field

import config


@dataclass
class AccessCycle:
    start: float
    entries: set = field(default_factory=set)
    exits: set = field(default_factory=set)
    blocked: dict = field(default_factory=dict)
    levels: dict = field(default_factory=dict)
    emerging: dict = field(default_factory=dict)

    @property
    def severity(self):
        if "HIGH" in self.levels.values():
            return "HIGH"
        return "MEDIUM" if self.levels else ""

    def check_visibility(self, visible):
        for hidden, (follower, _) in list(self.blocked.items()):
            if hidden in visible or follower not in visible:
                del self.blocked[hidden]

    def observe_exit(self, t, boxes, positions, new_ids):
        """A cropped exit can start below the line. Require a separate visible crosser."""
        for pid in new_ids:
            if positions.get(pid) == "floor":
                self.emerging[pid] = EmergingPerson(boxes[pid][3] - boxes[pid][1])

        for pid, candidate in list(self.emerging.items()):
            if pid not in boxes or positions.get(pid) == "door" or pid in self.exits:
                del self.emerging[pid]
                continue
            left, top, right, bottom = boxes[pid]
            for peer, side in positions.items():
                if side == "door" and peer != pid:
                    candidate.peers.add(peer)
            # Growing in the image suggests movement toward the camera.
            if bottom - top >= candidate.height * config.EXIT_GROWTH:
                candidate.growth_frames += 1
            else:
                candidate.growth_frames = 0
            if (candidate.growth_frames >= config.CONFIRM_FRAMES
                    and candidate.peers & self.exits and "exit" not in self.levels):
                return self.alert("exit", t, "MEDIUM",
                                  "Possible tailgating (exit), first crossing unseen")
        return []

    def crossing(self, person, direction, t):
        ids = self.entries if direction == "entry" else self.exits
        if person in ids:
            return []
        ids.add(person)
        if len(ids) >= 2:
            noun = "entries" if direction == "entry" else "exits"
            return self.alert(direction, t, "HIGH",
                              f"Possible tailgating, {len(ids)} {noun} in one opening")
        if direction == "entry" and any(
                follower == person and t - last >= config.LEAVE_GRACE
                for follower, last in self.blocked.values()):
            return self.alert(direction, t, "MEDIUM",
                              "Possible tailgating (entry), first person obscured")
        return []

    def alert(self, direction, t, level, title):
        notify = level != self.levels.get(direction)
        self.levels[direction] = level
        return [dict(key=f"access-{self.start:.6f}-{direction}", kind="tailgating",
                     severity=level, time=self.start, duration=t-self.start,
                     title=title, notify=notify)]


@dataclass
class EmergingPerson:
    height: float
    peers: set = field(default_factory=set)
    growth_frames: int = 0
