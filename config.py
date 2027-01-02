"""All the settings for TailGuard in one place. Change a number here and restart the app."""

# Detection model. Downloads automatically the first time.
# yolo11n.pt is fast on a laptop CPU; yolo11s.pt is more accurate but slower.
MODEL_PATH = "yolo11n.pt"
CONFIDENCE = 0.5            # ignore detections YOLO is less sure about than this

# Video processing
DEBUG = False               # print positions and alert decisions in the terminal
PROCESS_FPS = 20            # frames analysed per second of video
FRAME_WIDTH = 1280          # every frame is resized to this before analysis
FRAME_HEIGHT = 720

# People smaller than this share of the frame height are ignored
# (reflections and people seen through the frosted glass)
MIN_PERSON_HEIGHT = 0.25

# How far the zone reaches in front of the door, as a share of the door's height in the picture.
# 0.4 = a strip of floor about 40% as deep as the door is tall. It shrinks automatically when
# the camera is far away (small door) and stops at the bottom edge of the video.
FLOOR_DEPTH = 0.4

# Visual door state and tracking
PIXEL_CHANGE = 20
OPEN_SHARE = 0.16
CLOSE_SHARE = 0.09
STATE_FRAMES = 3
REJOIN_GAP = 0.4
REJOIN_IOU = 0.65
EXIT_GROWTH = 1.10          # minimum box height ratio for a possible cropped exit
LINE_MARGIN = 4             # ignore feet this close to the line (pixels)
CONFIRM_FRAMES = 2          # observations needed to establish a side

# Loitering
LOITER_SECONDS = 10         # standing at the door this long raises a medium alert
LOITER_HIGH_SECONDS = 30    # ...and this long raises it to high
LEAVE_GRACE = 1.0           # a person can vanish this long without their timer resetting


# How long an alert banner stays on the video
BANNER_SECONDS = 3

# Where uploads, results, snapshots and the database are kept
DATA_DIR = "data"
OCCLUSION_BAND = 0.05       # near the line, as a fraction of frame height
