"""TailGuard website. Run with:  python3 app.py  and open http://127.0.0.1:5001"""

import json
import os
import time
from datetime import datetime

import cv2
from flask import Flask, Response, abort, jsonify, redirect, render_template, request, send_from_directory, url_for
from werkzeug.utils import secure_filename

import config
import database as db
import jobs
from detector import clock

app = Flask(__name__)


@app.template_filter("clock")
def clock_filter(seconds):
    return clock(seconds or 0)


@app.template_filter("nice_date")
def nice_date(iso_text):
    return datetime.fromisoformat(iso_text).strftime("%d %b, %I:%M %p")


@app.context_processor
def page_info():
    """Which top menu item is active, available on every page."""
    return {"section": request.path.strip("/").split("/")[0] or "overview"}


# ---------- overview ----------

@app.route("/")
def overview():
    return render_template("overview.html", counts=db.event_counts(),
                           to_review=db.get_events(unreviewed=True, limit=6),
                           recordings=db.all_recordings()[:5])


# ---------- recordings ----------

@app.route("/recordings")
def recordings():
    return render_template("recordings.html", recordings=db.all_recordings())


@app.route("/recordings", methods=["POST"])
def upload_recording():
    file = request.files.get("video")
    if not file or not file.filename:
        return redirect(url_for("recordings"))
    recording_id = db.add_recording(secure_filename(file.filename))
    file.save(jobs.upload_path(db.get_recording(recording_id)))
    return redirect(url_for("door_setup", recording_id=recording_id))


@app.route("/recordings/<int:recording_id>")
def recording(recording_id):
    rec = db.get_recording(recording_id) or abort(404)
    events = db.get_events(recording_id=recording_id)
    counts = {kind: sum(e["kind"] == kind for e in events) for kind in ("tailgating", "loitering")}
    cycles = None
    if rec["status"] == "completed" and os.path.exists(jobs.cycle_path(recording_id)):
        with open(jobs.cycle_path(recording_id)) as saved:
            cycles = json.load(saved)
    return render_template("recording.html", rec=rec, events=events, cycles=cycles,
                           counts=counts, config=config)


@app.route("/recordings/<int:recording_id>/delete", methods=["POST"])
def delete_recording(recording_id):
    rec = db.get_recording(recording_id) or abort(404)
    for path in (jobs.upload_path(rec), jobs.result_path(recording_id), jobs.cycle_path(recording_id)):
        if os.path.exists(path):
            os.remove(path)
    db.delete_recording(recording_id)
    return redirect(url_for("recordings"))


@app.route("/api/recordings/<int:recording_id>")
def recording_status(recording_id):
    rec = db.get_recording(recording_id) or abort(404)
    events = len(db.get_events(recording_id=recording_id))
    return jsonify(status=rec["status"], progress=rec["progress"], events=events)


# ---------- marking the door ----------

@app.route("/recordings/<int:recording_id>/door")
def door_setup(recording_id):
    rec = db.get_recording(recording_id) or abort(404)
    return render_template("door.html", rec=rec, floor_depth=config.FLOOR_DEPTH)


@app.route("/recordings/<int:recording_id>/door", methods=["POST"])
def save_door(recording_id):
    if not db.get_recording(recording_id):
        abort(404)
    try:
        points = json.loads(request.form["door"])
    except ValueError:
        abort(400, "Invalid door coordinates.")
    if not isinstance(points, list) or len(points) not in (4, 6):
        abort(400, "Mark four door corners and optionally two floor points.")
    for point in points:
        if (not isinstance(point, list) or len(point) != 2
                or not all(type(v) in (int, float) and 0 <= v <= 1 for v in point)):
            abort(400, "Mark points inside the video frame.")
    door = order_corners(points)
    if len({tuple(p) for p in door}) != len(door) or door[2][0] == door[3][0]:
        abort(400, "Mark distinct corners with a visible door width.")
    db.update_recording(recording_id, door=json.dumps(door))
    jobs.start(db.get_recording(recording_id))
    return redirect(url_for("recording", recording_id=recording_id))


def order_corners(points):
    """Sort the 4 door corners into top-left, top-right, bottom-right, bottom-left,
    so they can be clicked in any order. The 2 optional floor points (clicks 5 and 6)
    are sorted left to right."""
    door = sorted(points[:4], key=lambda p: p[1])
    top_left, top_right = sorted(door[:2])
    bottom_left, bottom_right = sorted(door[2:])
    return [top_left, top_right, bottom_right, bottom_left] + sorted(points[4:])


@app.route("/recordings/<int:recording_id>/frame.jpg")
def first_frame(recording_id):
    """The first frame of the video, to mark the door on."""
    rec = db.get_recording(recording_id) or abort(404)
    video = cv2.VideoCapture(jobs.upload_path(rec))
    ok, frame = video.read()
    video.release()
    if not ok:
        abort(404)
    frame = cv2.resize(frame, (config.FRAME_WIDTH, config.FRAME_HEIGHT))
    return Response(cv2.imencode(".jpg", frame)[1].tobytes(), mimetype="image/jpeg")


@app.route("/recordings/<int:recording_id>/live")
def live_view(recording_id):
    """Streams annotated frames to the browser while the video is being analysed."""
    def frames():
        sent = None
        while (job := jobs.running.get(recording_id)):
            if job.latest_jpeg is not sent:  # only send frames we haven't sent yet
                sent = job.latest_jpeg
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + sent + b"\r\n"
            time.sleep(1 / config.PROCESS_FPS)
    return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


# ---------- events ----------

@app.route("/events")
def events():
    show = request.args.get("show", "all")
    return render_template("events.html", show=show,
                           events=db.get_events(kind=show if show in ("tailgating", "loitering") else None,
                                                unreviewed=show == "review"))


@app.route("/events/<int:event_id>/review", methods=["POST"])
def review_event(event_id):
    db.mark_reviewed(event_id)
    return redirect(request.referrer or url_for("events"))


@app.route("/api/alerts")
def new_alerts():
    after = request.args.get("after", 0, type=int)
    return jsonify(latest=len(jobs.alerts), alerts=[alert for alert in jobs.alerts if alert["id"] > after])


# ---------- rules ----------

@app.route("/rules")
def rules():
    return render_template("rules.html", config=config)


# ---------- files ----------

@app.route("/files/<folder>/<path:name>")
def files(folder, name):
    folders = {"results": jobs.RESULT_DIR, "snapshots": jobs.SNAPSHOT_DIR}
    return send_from_directory(os.path.abspath(folders.get(folder) or abort(404)), name)


if __name__ == "__main__":
    db.init()
    for folder in (jobs.UPLOAD_DIR, jobs.RESULT_DIR, jobs.SNAPSHOT_DIR):
        os.makedirs(folder, exist_ok=True)
    app.run(debug=False, threaded=True, port=5001)
