"""Repair short ByteTrack ID changes only for unambiguous overlapping boxes."""
import config


def overlap(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return intersection / max(1, area_a + area_b - intersection)


class Identities:
    def __init__(self):
        self.aliases = {}
        self.recent = {}

    def resolve(self, people, t):
        self.recent = {pid: data for pid, data in self.recent.items()
                       if t - data[0] <= config.REJOIN_GAP}
        # Reserve IDs that are still visible before matching newly assigned IDs.
        taken = {self.aliases[raw] for raw, _, _ in people if raw in self.aliases}
        matches = {}
        for raw, box, _ in people:
            if raw not in self.aliases:
                matches[raw] = [pid for pid, (_, old) in self.recent.items()
                                if pid not in taken and overlap(box, old) >= config.REJOIN_IOU]

        resolved = []
        for raw, box, confidence in people:
            candidates = matches.get(raw, [])
            if len(candidates) == 1 and sum(candidates[0] in ids for ids in matches.values()) == 1:
                self.aliases[raw] = candidates[0]
            pid = self.aliases.setdefault(raw, raw)
            if pid in {p for p, _, _ in resolved}:
                # Two previously linked tracks are now simultaneously visible.
                pid = self.aliases[raw] = -raw
            self.recent[pid] = (t, box)
            resolved.append((pid, box, confidence))
        return resolved
