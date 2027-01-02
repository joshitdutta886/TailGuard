"""Analyses recordings in the background, one thread per video,
so the website stays responsive while videos are being processed."""

import json
import os
import threading
import traceback

import cv2
import imageio_ffmpeg

import config
import database as db
from detector import DoorDetector, clock

UPLOAD_DIR = os.path.join(config.DATA_DIR, "uploads")
RESULT_DIR = os.path.join(config.DATA_DIR, "results")
SNAPSHOT_DIR = os.path.join(config.DATA_DIR, "snapshots")

running = {}   # recording ID -> Job
alerts = []    # pop-up alerts shown in the browser


def upload_path(recording):
    return os.path.join(UPLOAD_DIR, f"{recording['id']}_{recording['filename']}")


def result_path(recording_id):
    return os.path.join(RESULT_DIR, f"{recording_id}.mp4")


def cycle_path(recording_id):
    return os.path.join(RESULT_DIR, f"{recording_id}-cycles.json")


def start(recording):
    job = Job(recording)
    running[recording["id"]] = job
    job.start()


class Job(threading.Thread):
    def __init__(self, recording):
        super().__init__(daemon=True)
        self.recording = recording
        self.door = json.loads(recording["door"])
        self.latest_jpeg = None     # the newest annotated frame, for the live view

    def run(self):
        try:
            self.analyse()
        except Exception:
            traceback.print_exc()
            db.update_recording(self.recording["id"], status="failed")
        finally:
            running.pop(self.recording["id"], None)

    def analyse(self):
        recording_id = self.recording["id"]
        video = cv2.VideoCapture(upload_path(self.recording))
        if not video.isOpened():
            raise RuntimeError(f"Could not open {self.recording['filename']}")

        source_fps = video.get(cv2.CAP_PROP_FPS) or 30
        total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        step = max(1, round(source_fps / config.PROCESS_FPS))  # analyse every Nth frame
        size = (config.FRAME_WIDTH, config.FRAME_HEIGHT)
        detector = DoorDetector(self.door, *size)

        db.update_recording(recording_id, status="processing", progress=0)
        # H.264 so the result plays in the browser
        writer = imageio_ffmpeg.write_frames(result_path(recording_id), size, fps=source_fps / step,
                                             codec="libx264", output_params=["-movflags", "+faststart"])
        writer.send(None)

        frame_number, analysed, t = 0, 0, 0.0
        while True:
            ok, frame = video.read()
            if not ok:
                break
            frame_number += 1
            if (frame_number - 1) % step:
                continue

            t = (frame_number - 1) / source_fps
            frame, events = detector.process(cv2.resize(frame, size), t)
            self.save_events(events)
            writer.send(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
            self.latest_jpeg = cv2.imencode(".jpg", frame)[1].tobytes()

            analysed += 1
            if analysed % 15 == 0:
                db.update_recording(recording_id, progress=int(100 * frame_number / max(total_frames, 1)))

        self.save_events(detector.finish(t))
        video.release()
        writer.close()
        with open(cycle_path(recording_id), "w") as output:
            json.dump(detector.rules.history, output, indent=2)
        db.update_recording(recording_id, status="completed", progress=100,
                            duration=frame_number / source_fps, frames=analysed)

    def save_events(self, events):
        recording_id = self.recording["id"]
        for event in events:
            snapshot = None
            if event["snapshot"] is not None:
                snapshot = f"{recording_id}-{event['key']}.jpg"
                small = cv2.resize(event["snapshot"], (320, 180))
                cv2.imwrite(os.path.join(SNAPSHOT_DIR, snapshot), small)

            db.save_event(recording_id, event, snapshot)

            if event["notify"]:
                alerts.append({
                    "id": len(alerts) + 1,
                    "kind": event["kind"],
                    "severity": event["severity"],
                    "title": event["title"],
                    "when": clock(event["time"]),
                    "file": self.recording["filename"],
                })
