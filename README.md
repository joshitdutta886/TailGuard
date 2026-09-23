# TailGuard

Detects **tailgating** (more than one person going through a door in one opening, in or out)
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

Open http://127.0.0.1:5000 in Chrome. The YOLO model downloads by itself the first time.
Press Ctrl + C in the terminal to stop the app.

On a Mac, if the page shows "403 Forbidden", turn off AirPlay Receiver in
System Settings > General > AirDrop & Handoff.

## How to use

1. **Upload video** and choose a recording of the door.
2. **Mark the door**: click its 4 corners, then press **Start analysis**.
   For another video of the same door, press **Use the last door** instead.
3. Watch the detection live. Alerts pop up in the bottom-right corner.
4. When it's done, play the annotated video. The red and amber marks under the
   video show where each alert happened; click one to jump there.
5. Check alerts off with **Mark reviewed** on the **Alerts** page.

## How the detection works

- YOLO finds people in each frame and ByteTrack gives each person an ID.
- A person's position is their **feet** (bottom-centre of their box).
- The **zone** is the door plus the floor in front of it. The bottom edge of the
  door is the **door line**.
- A person has **gone through** the door when:
  - **going in**: their feet cross the door line, or
  - **coming out**: they first appear already inside the zone. People on the other side of
    frosted glass are too blurry to detect, so anyone who suddenly appears at the door must
    have come through it. They're counted when they walk away, unless they stay long
    enough to count as loitering.
- A **door opening** starts when someone reaches the door and ends when nobody has been
  there for 2 seconds. **Tailgating** = 2 or more people went through in one opening.
- **Loitering**: 10 seconds in the zone gives a medium alert, 30 seconds a high one.
  Gaps under 1 second (like a missed detection) don't restart the timer.
- If the tracker loses someone and a "new" person appears in the same spot within
  1.5 seconds, it's treated as the same person, so they aren't counted twice.
- People shorter than 25% of the frame height are ignored (reflections, people behind glass).

All of these numbers are in `config.py`.

## Files

| File | What it does |
|---|---|
| `config.py` | All settings |
| `detector.py` | Detection, tracking, tailgating and loitering rules, drawing on the video |
| `jobs.py` | Analyses each video in the background |
| `database.py` | Saves recordings and alerts (SQLite) |
| `app.py` | The website |
| `templates/`, `static/` | Pages, styling and browser code |

Uploads, result videos, snapshots and the database go in the `data/` folder.
Delete that folder to start fresh.
