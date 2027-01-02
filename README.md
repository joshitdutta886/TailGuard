# TailGuard

Detects **tailgating** (multiple people crossing in the same direction during one estimated opening)
and **loitering** (someone standing at the door for too long) in recorded video, using YOLO
and OpenCV, with a web app to upload videos and review the alerts.

## Setup (one time)

Open this folder in VS Code, open the terminal, and run:

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

On Windows, use `python` instead of `python3` and `venv\Scripts\activate` to activate.

## Run

```
source venv/bin/activate
python3 app.py
```

Open http://127.0.0.1:5001 in Chrome. The YOLO model downloads by itself the first time.
Press Ctrl + C in the terminal to stop the app.

On a Mac, if the page shows "403 Forbidden", turn off AirPlay Receiver in
System Settings > General > AirDrop & Handoff.

## How to use

1. **Upload video** and choose a recording of the door.
2. Start with a closed, unobstructed door and a fixed camera. **Mark the door**: click its 4 corners, then press **Start analysis**.
   Each upload starts with a blank overlay. Mark this recording’s door and optionally two floor points.
3. Watch the detection live. Alerts pop up in the bottom-right corner.
4. When it's done, play the annotated video. The red and amber marks under the
   video show where each alert happened; click one to jump there.
5. Check alerts off with **Mark reviewed** on the **Alerts** page.

## Follow one person through the code

Start with `test_rules.py` and read `test_two_entries`. You can run the
examples with `python -m unittest -v` without loading YOLO or uploading a clip.

1. **Read** — `jobs.py → Job.analyse` uses OpenCV to read and resize frames.
   Frame 90 at 30 FPS is 3 seconds into the video (counting from zero).
   The timer uses video time even if processing is slow.
2. **Find** — `detector.py → _find_people` uses YOLO11n, a pretrained model.
   Class 0 means person. ByteTrack assigns temporary IDs across frames.
   SQLite in `database.py` stores recordings and alerts.
3. **Locate** — `detector.py → process` marks the bottom centre of each box
   with a white dot. `zone.py → locate` checks the dot against the blue polygon
   and the orange line. A larger y coordinate means lower in the image.
4. **Decide** — `rules.py → Rules.update` receives the time and a dictionary
   such as `{1: "floor", 2: "door"}`. Each ID has its own Visit.
5. **Display and save** — `_draw` shows the last confirmed side and elapsed
   time. `jobs.py → save_events` saves snapshots and alerts. Reusing an event
   key updates the existing row. Flask in `app.py` displays it through
   `templates/` and `static/`.

## What triggers an alert

**Door state** — `door_state.py` uses the marked door in frame one as a
closed reference. It compares grayscale pixels on a 160 × 90 image, excluding
tracked people. A pixel changes if its brightness differs by more than 20.
Three successive frames with over 16% change indicate an opening. Three
below 9% indicate closure. The gap reduces rapid toggling. With under 20%
visible or fewer than 20 pixels, the last state holds. Thresholds are in
`config.py`. The door itself must be visible for this estimate to work.

**Movement** — `tracking.py` links a new ByteTrack ID to a missing one only
when there is a unique match in both directions within 0.4 seconds and the
intersection over union of the boxes is at least 0.65. In `rules.py` a
person must establish each side for two observations outside a 4-pixel
margin. Floor to door means entry. Door to floor means exit. The camera
must face the door from the approach side. A first sighting on one side
alone cannot establish direction.

**Access event** — `access.py` keeps two sets of IDs for each estimated
opening. One person can enter and exit but is counted once per direction.
Two distinct entries or two distinct exits generate a high alert. Each direction has its own alert key.
The counts reset on closure regardless of elapsed time. An obscured entry
can trigger a medium review alert under the conditions below. A later
confirmed pair upgrades the same alert. One permitted entrant per cycle is
an assumption. There is no badge reader or verification of authorization.

The recording page lists estimated cycles and playback links. See
`data/results/<id>-cycles.json` for the IDs and timestamps. A null end means
the clip ended without a detected closure. Older results require a fresh
analysis. See [validation results](VALIDATION.md) for the demo.

**Loitering** measures time in the zone before a confirmed crossing.
The alert starts at 10 seconds and upgrades at 30 seconds. An absence of
more than 1 second resets the visit. Movement within the zone still counts.

## Debug a recording

Set `DEBUG = True` in `config.py`, restart the server and upload a fresh copy.
Existing results remain unchanged. Change one setting at a time.

| What you see | First check |
|---|---|
| No box | Check confidence and the minimum height filter in `config.py`. |
| Box with the wrong position | Check the white dot. `None` means outside, `''` means inconclusive. Mark the threshold and optional floor corners again. |
| Timer restarts | Watch the ID and gaps. A new ID starts a new visit. |
| Crossing missed | Check that the same ID is visible on both sides. Cropped feet, a blocked view or a person first seen after exiting can prevent confirmation. |
| An extra crossing | Inspect box jitter. Increasing LINE_MARGIN or CONFIRM_FRAMES rejects more noise but can miss quick crossings. |
| Wrong alert with correct positions | Reproduce those positions in `test_rules.py` and inspect `rules.py`. |

For a demo, try a single approach, a 12-second wait, then two people entering
close together. Expect no alert, one medium loitering alert, then one possible
tailgating alert. Keep the floor visible and mark the threshold in each clip.

Uploads, videos, snapshots and SQLite live under `data/`. Earlier detector
versions are in `archive/` and are never imported by the app.

### When one person blocks the camera

Two confirmed crossings produce a high alert. A separate medium alert
covers a possible hidden entry. The first ID must disappear on the floor
within 5% of frame height from the threshold. A nearer person must overlap
at least half the first box horizontally and remain visible through their
own entry at least one second later during the same opening. If the first ID reappears before the crossing,
the detector cancels the inference. Review the footage since a hidden
person could also have turned away. The alert does not add a confirmed crossing.

### When someone exiting first appears on the floor side

A new ID first seen on the floor during an opening may already have stepped
through. TailGuard requires that person to remain visible, grow at least 10%
in box height for two consecutive observations, and be seen alongside another
person on the door side who subsequently completes an exit in the same cycle.
This produces a medium exit alert. Only the observed crossing contributes to
the exit count. A second confirmed exit upgrades the alert to high. Growth is
a perspective cue and can also occur when someone near the door stands up.
Review the clip before treating the pair as an access violation.
