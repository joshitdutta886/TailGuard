"""Replay saved uploads without changing their results. Run python validate.py 12 23 17."""
import json
import sys

import cv2

import config
import database as db
import jobs
from detector import DoorDetector


def replay(recording_id):
    rec = db.get_recording(recording_id)
    if not rec or not rec["door"]:
        raise ValueError(f"Recording {recording_id} needs a saved door annotation")
    video = cv2.VideoCapture(jobs.upload_path(rec))
    fps = video.get(cv2.CAP_PROP_FPS)
    if not fps:
        raise ValueError("Cannot read recording")
    step = max(1, round(fps / config.PROCESS_FPS))
    size = (config.FRAME_WIDTH, config.FRAME_HEIGHT)
    detector = DoorDetector(json.loads(rec["door"]), *size)
    print(recording_id, rec["filename"])
    previous = None
    n = 0
    while video.grab():
        if n % step == 0:
            t = n / fps
            _, events = detector.process(cv2.resize(video.retrieve()[1], size), t)
            cycle = detector.rules.cycle
            state = (sorted(cycle.entries), sorted(cycle.exits)) if cycle else None
            if state != previous:
                print(f"{t:.2f}", "closed" if not state else f"open entries={state[0]} exits={state[1]}")
                previous = state
            for event in events:
                if event["notify"]:
                    print(f"{t:.2f}", event["severity"], event["title"])
        n += 1
    video.release()
    detector.finish(n / fps)
    print("End", n, "frames")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        replay(int(arg))
