"""Check the upload-to-analysis handoff without running YOLO."""
import json
import tempfile
import unittest
from unittest.mock import patch

import app
import database as db
import jobs
from zone import Zone


class AnnotationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(db, "DB_PATH", folder + "/test.db"))
        db.init()
        self.start = self.enterContext(patch.object(jobs, "start"))
        self.client = app.app.test_client()

    def test_each_video_uses_its_own_door(self):
        left = db.add_recording("left.mp4")
        right = db.add_recording("right.mp4")
        for recording, points in [
            (left, [[.1, .1], [.4, .1], [.4, .6], [.1, .6]]),
            (right, [[.6, .2], [.9, .2], [.9, .8], [.6, .8], [.55, 1], [.95, 1]]),
        ]:
            url = f"/recordings/{recording}/door"
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200)
            self.assertNotIn(b"door-last", page.data)
            self.assertIsNone(db.get_recording(recording)["door"])
            response = self.client.post(url, data={"door": json.dumps(points)})
            self.assertEqual(response.status_code, 302)
            self.assertEqual(jobs.Job(self.start.call_args.args[0]).door, points)

        first = Zone(jobs.Job(db.get_recording(left)).door, 1000, 800)
        second = Zone(jobs.Job(db.get_recording(right)).door, 1000, 800)
        self.assertEqual(first.locate((250, 550)), "floor")
        self.assertIsNone(second.locate((250, 550)))
        self.assertEqual(second.locate((750, 550)), "door")
        self.assertIsNone(first.locate((750, 550)))

    def test_invalid_points_do_not_start_analysis(self):
        recording = db.add_recording("blank.mp4")
        for points in [[], [[0, 0]] * 4, [[0, 0], [1, 0], [1, 1], [-1, 1]]]:
            result = self.client.post(f"/recordings/{recording}/door",
                                      data={"door": json.dumps(points)})
            self.assertEqual(result.status_code, 400)
        self.start.assert_not_called()
