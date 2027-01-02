# TailGuard | Presenter’s field guide

Start with [the nine slides](PRESENT.html). Open the HTML file in a browser from the project folder. Use the left and right arrows or the buttons. Press N to show notes **on the same screen** and again to hide them before sharing. Slide 6 loads the [local annotated video](data/results/Tailgating-26-entry-exit.mp4). Keep that path intact.

## A 30-second opening

> TailGuard reviews recorded footage of a doorway. A user marks the door, and the software follows people while separately estimating when the door opens and closes. During each opening it counts different tracks entering and exiting. It flags possible tailgating, prolonged stays and uncertain situations for human review. I can show both a clear pair of entries and an exit where the camera missed part of the movement. Permission would require access-control records.

## 1. Learn the vocabulary first

| Word | Meaning here |
|---|---|
| Frame | One image from a video. A video is an ordered sequence of these images. |
| FPS | Frames per second of video. Processing speed on the computer is a different measurement. |
| Inference | Applying a trained model to a new image. This project uses existing weights. There is no custom training pipeline. |
| YOLO11n | A pretrained object detector loaded by Ultralytics from `yolo11n.pt`. The project requests class 0, person. YOLO means You Only Look Once. |
| Bounding box | The rectangle around a detection, given by left, top, right and bottom pixel coordinates. |
| Confidence | A detector score used to filter boxes. A score of 0.85 does not mean an 85% chance of tailgating. |
| Tracking | Linking detections across frames. A track ID is temporary and local to a recording. There is no facial identification. |
| Region of interest | The part of the image used for a decision. Door state uses the door polygon. Visits use the door plus the marked floor. |
| Occlusion | A person or object hides something the camera needs to see. |
| Visit | Time one ID spends in the zone, with a short allowance for missing observations. |
| Access cycle | One estimated opening until estimated closure. Many visits can overlap a cycle. A cycle can have zero crossings. |
| Alert | A record for review. A visit or cycle can exist without an alert. |

**The division of work** matters. YOLO detects people. ByteTrack associates boxes. OpenCV reads images, measures geometry, compares the door and draws results. NumPy stores pixel arrays and masks. Python rules interpret the observations. Flask connects those rules to the browser. SQLite stores recording metadata and alerts. FFmpeg writes the browser-playable video.

## 2. Follow one upload through the repository

| Step | Open this code | What happens |
|---|---|---|
| 1 | [app.py](app.py), main block | Initializes SQLite and data directories, then starts Flask on port 5001. Overview and recordings routes load rows and render Jinja HTML templates. |
| 2 | [app.py](app.py), `upload_recording` | POST /recordings receives the file, sanitizes its name, creates a database row and saves the file with its recording ID. |
| 3 | [templates/door.html](templates/door.html), [static/app.js](static/app.js) | The browser displays the first frame. A canvas records clicks as fractions of width and height, previews the polygon and submits JSON. Each upload starts blank. |
| 4 | [app.py](app.py), `save_door`, `order_corners` | Validates four or six coordinate pairs, sorts the door into top-left, top-right, bottom-right, bottom-left, and saves optional floor points left to right. It starts the job. Extreme perspective can confuse this sorting. |
| 5 | [jobs.py](jobs.py), `Job.analyse` | A background thread opens the upload, reads FPS and frame count, constructs one detector for this recording and passes selected frames to it. Keeping the same detector preserves tracker and cycle state. |
| 6 | [detector.py](detector.py), `DoorDetector.process` | Finds people, resolves IDs, estimates door state before drawing, locates feet, checks overlap, applies visit and access rules, checks possible cropped exits, then draws the result. Returns the annotated frame and event dictionaries. |
| 7 | [jobs.py](jobs.py), `save_events` | Saves a snapshot when supplied, writes the alert to SQLite and queues a browser notification when needed. |
| 8 | [app.py](app.py), `live_view` and [static/app.js](static/app.js) | The browser receives the latest annotated JPEG during processing. JavaScript checks progress and new notifications every two seconds. That interval affects the interface only. |
| 9 | [jobs.py](jobs.py), end of `analyse` | Finalizes visits and unfinished cycles, closes the MP4 writer, saves cycle history and marks the recording completed. Errors are logged and the job sets failed status. |
| 10 | [templates/recording.html](templates/recording.html), [templates/_event.html](templates/_event.html) | The user can play the result, jump to the evidence, inspect opening counts and mark an alert reviewed. Review changes a flag in SQLite. It does not retrain the model. |

**Python concepts you can point to.** A class bundles data with functions. Each `DoorDetector` object owns the state for one video. A dictionary maps an ID to its visit. A set keeps IDs unique. A list preserves the sequence of completed cycles. A dataclass such as `Visit` declares fields and generates initialization code. The background thread keeps the web interface responsive, but concurrent analyses still share CPU and memory.

## 3. Do the frame calculation by hand

All numbers below are teaching examples unless marked as recorded results.

- At exactly 30 FPS, zero-based frame 150 is at 150 / 30 = **5 seconds**. The app uses source-video time even if processing takes minutes.
- The sampling step is `max(1, round(source_fps / PROCESS_FPS))`. The target is 20. At exactly 30 FPS the step is 2, yielding 15 analyzed frames per video second. The MP4 writer uses the resulting rate to preserve playback speed. Input is resized to 1280 × 720. The export contains processed video frames without the original audio.
- A normalized click at (0.25, 0.80) becomes (320, 576). The origin is the upper left. Moving down increases y.
- Suppose a tracked box is (400, 170, 520, 680). Its height is 510 pixels, above the 180-pixel minimum. Its estimated foot point is ((400 + 520) / 2, 680) = **(460, 680)**.
- Suppose the threshold at x = 460 has y = 640. The signed distance is +40, on the floor side if inside the polygon. Later y = 610 gives −30, on the door side. Two stable observations on each side establish an entry if the cycle is open when the change is confirmed.

## 4. Read the decision code in this order

### A. Objects and identity

[detector.py](detector.py) calls `model.track` with persistence, ByteTrack, person class and confidence 0.5. Boxes below 25% of frame height are filtered. This helps with small background detections and can also remove distant people.

[tracking.py](tracking.py) adds short-term ID repair. IoU means intersection area divided by union area. If boxes overlap by 80 pixels of area and their combined union is 100, IoU is 0.80. A new ID may rejoin a missing track within 0.4 s at IoU ≥ 0.65 if the match is unambiguous in both directions. Existing visible IDs are reserved. This reduces fragmentation. It cannot guarantee physical identity.

### B. Position and direction

[zone.py](zone.py) uses the lower two corners as the threshold. With four clicks it extends the floor downward by 40% of average door height, clipped to the image. Two extra clicks customize the floor for perspective. The threshold height is interpolated between its ends at the foot point's x coordinate.

| `Zone.locate` returns | Meaning |
|---|---|
| `None` | Outside the visit polygon |
| Empty string | Inside but within ±4 pixels of the line, or outside the threshold’s horizontal span |
| `floor` | Below the line, on the approach side |
| `door` | Above the line, on the far side in this camera convention |

[rules.py](rules.py) stores the confirmed side and a candidate side per visit. Two consistent observations establish a side. An initial side alone gives no direction. Floor → door is entry and door → floor is exit. This assumes a camera facing the door from the approach side. A box bottom is only a proxy for feet. Even a counted crossing does not prove the entire body cleared the door.

### C. Door state and access cycle

[door_state.py](door_state.py) computes a second signal independently of line crossings. It uses people boxes to exclude obscured pixels.

1. Convert the frame to grayscale and shrink it to 160 × 90. Use only the marked door polygon.
2. Assume frame one shows the closed door. Exclude tracked people in the reference and mask people again in each current frame.
3. Count visible pixels whose brightness differs from the reference by **more than 20 grayscale levels**. Divide by the number of visible door pixels.
4. If 190 of 1,000 visible pixels changed, the score is 19%. Three consecutive analyzed frames above 16% switch closed to open. Three below 9% switch open to closed. The different thresholds are called hysteresis. They reduce rapid toggling.
5. If fewer than 20 pixels or less than 20% of the original door area remain visible, hold the previous state and reset pending confirmation. A blocked or changed view can delay or miss closure.

[rules.py](rules.py) starts an [AccessCycle](access.py) on opening. It records each direction in a separate set. A repeated ID has no effect in that direction. One person may count once in each direction. Closure archives the counts and clears the cycle. A video ending while still estimated open writes a null end. It does not establish when the door physically shut.

**Why this is event-based.** Two people seven seconds apart can trigger an alert if the door stays open. Two people less than a second apart can belong to different openings. A crossing confirmed while closed is not counted retroactively. Detection delays matter.

### D. Alert rules

| Evidence | Decision |
|---|---|
| Two distinct IDs enter in one cycle, or two exit | High tailgating alert for that direction. A third updates the count. |
| One enters and one exits | Separate counts. Opposite directions alone do not trigger a pair alert. |
| First person disappears near the line behind another | Possible medium entry alert if the first stays unseen, the person in front remains visible and enters at least one second later during that cycle. The initial overlap test uses a band of 5% of frame height, at least half the first box width and a nearer box extending farther down. |
| A new ID appears on the floor during an opening | A medium exit alert requires continuous visibility, at least 10% height growth for two observations, and a different person seen on the door side who completes an exit in that opening. Growth suggests approach toward the camera. |
| Same unpassed visit reaches 10 s or 30 s | Medium then high loitering. A gap over one second resets the visit. Movement inside the zone still counts. No door opening is needed. |

An uncertain extra person stays out of confirmed counts. A high alert can replace a medium one for the same direction and cycle. High and medium are policy labels, not statistical confidence values. The one-person-per-opening assumption needs site approval, especially for exits.

## 5. Read the outputs correctly

- [database.py](database.py) defines `recordings` and `events` in `data/tailguard.db`. Recording rows contain filename, status, progress, door JSON, duration and analyzed frame count. Event rows hold type, severity, title, video time, duration, snapshot filename and review state.
- Keys combine recording ID and event identity. SQLite updates an existing key on conflicts. A loitering escalation updates the same visit. Tailgating uses cycle start and direction. Pop-up notifications are held in process memory.
- `data/uploads/` holds originals. `data/results/<id>.mp4` holds annotated output. `data/snapshots/` holds 320 × 180 JPEGs. `data/results/<id>-cycles.json` records each opening, including those without alerts. The database and media files serve different purposes.
- Example JSON for teaching, with rounded times from the entry demonstration:

```json
{"start":3.73,"end":7.33,"entries":[1,2],"exits":[],"severity":"HIGH"}
```

The arrays contain IDs. Their lengths give counts. The cycle stores its highest severity. Check individual event titles for direction. **The timeline points to the opening start, while the banner appears when the rule fires.** The tailgating event duration measures time from opening to the triggering or updated crossing. It need not equal the full opening duration. Loitering starts at the visit start. Playback jumps one second early for context.

## 6. Rehearse a five-minute demonstration

1. **0–1 min.** Give the opening. Explain upload, four corners and the closed first frame. The detector has no fixed door coordinates.
2. **1–2 min.** Explain one moving box, its white foot marker, the orange threshold and the estimated door state at the bottom.
3. **2–3 min.** Play slide 6 from 2 s. The estimated opening starts near 3.73 s. IDs 1 and 2 enter. At 5.07 s the high banner appears. Closure was estimated near 7.33 s.
4. **3–4 min.** Jump to 50 s. The second estimated opening starts near 51.47 s. One person is first seen on the floor side. A second completes a trackable exit. At 54.73 s a medium alert appears. Explain why the counter reads **one**. The final closure was not confirmed.
5. **4–5 min.** Show validation and limitations. Explain how a door contact, badge records and independently labeled footage would improve the system.

At preparation time, the local database had no rows and the uploads folder was empty. The saved demo works independently. The historical IDs in [VALIDATION.md](VALIDATION.md) require their original rows and uploads. For a fresh dashboard demonstration use the original Desktop/Tailgating.mp4, not the annotated export. Mark the real door and run ahead of the meeting. Different annotations can change the outcome.

## 7. Commands and troubleshooting

From the project folder run these separately as needed.

```sh
source venv/bin/activate
python -m unittest -v
python app.py
```

Open http://127.0.0.1:5001. In another activated terminal, `python validate.py 1` replays recording 1 only if it exists and has saved points. Replace 1 with the actual ID in the recording URL. It prints transitions without replacing results. The three test modules cover annotation isolation, rule behavior and simulated state/tracking inputs. The archive contains old experiments and is outside the active path.

| Symptom | Where to look |
|---|---|
| No box | Check confidence, height filter and camera view in detector.py. |
| ID changes | Check tracking.py and occlusion. Set DEBUG in config.py, restart and inspect the terminal. |
| Wrong side | Inspect the dot, line, floor points and approach direction. |
| Door stuck open | Check the first frame, light changes and visible door area. |
| Crossed but not counted | Check whether a stable opposite side was observed during an open cycle. |
| Alert time looks early | Compare event start, trigger time and cycle end. |
| Dashboard empty | Check the database, uploads and result files. A standalone MP4 does not automatically create a recording row. |

## 8. Questions to expect

**Did you train YOLO?** I used a pretrained person detector. The project work is the doorway geometry, tracking integration, state estimation, rules, evidence and review workflow. There is no custom model training in this repository.

**How accurate is it?** The 25 automated tests passed during preparation. Those tests verify selected behaviors. The footage includes missed exits, uncertain counts and late closures. The same clip with different markings is one sensitivity test. A defensible accuracy claim needs unseen labeled recordings across cameras.

**How would you evaluate it?** Label true openings, crossing directions and authorized access events. Match predictions to labels by cycle and direction. Measure count errors, missed events, false alerts per hour, precision (correct alerts divided by all alerts) and recall (detected cases divided by actual cases). Report high and medium results separately.

**Can it tell whether someone is unauthorized?** No. An authorized group can trigger the same rule. Compare with badge grants and site policy before drawing conclusions.

**Is it real-time?** The application analyzes uploaded recordings and streams progress. Processing throughput depends on hardware. No live camera connector or guaranteed latency is demonstrated.

**Is it ready for deployment?** This is a local review prototype. Production work includes authentication, protected media access, retention controls, durable job handling, camera-specific testing and access-system integration.
