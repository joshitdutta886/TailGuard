"""All the settings for TailGuard in one place. Change a number here and restart the app."""

# Detection model. Downloads automatically the first time.
# yolo11n.pt is fast on a laptop CPU; yolo11s.pt is more accurate but slower.
MODEL_PATH = "yolo11n.pt"
CONFIDENCE = 0.5            # ignore detections YOLO is less sure about than this

# Video processing
PROCESS_FPS = 15            # frames analysed per second of video
FRAME_WIDTH = 1280          # every frame is resized to this before analysis
FRAME_HEIGHT = 720

# People smaller than this share of the frame height are ignored
# (reflections and people seen through the frosted glass)
MIN_PERSON_HEIGHT = 0.25

# Tailgating: one door opening ends once nobody has been at the door for this long
DOOR_CLOSED_AFTER = 2.0     # seconds

# Loitering
LOITER_SECONDS = 10         # standing at the door this long raises a medium alert
LOITER_HIGH_SECONDS = 30    # ...and this long raises it to high
LEAVE_GRACE = 1.0           # a person can vanish this long without their timer resetting

# If the tracker loses someone and a "new" person shows up in the same spot within
# this time, it's treated as the same person
REJOIN_SECONDS = 1.5

# How long an alert banner stays on the video
BANNER_SECONDS = 3

# Where uploads, results, snapshots and the database are kept
DATA_DIR = "data"
