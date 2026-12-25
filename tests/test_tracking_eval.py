from math import cos, sin
import unittest

import numpy as np

from drone_lab.association import ByteTracker, Track, image_rotation
from drone_lab.control import rotation
from drone_lab.follow import PITCH
from drone_lab.scene import FOCAL, W, H
from drone_lab.tracking_eval import assess, sample_needed


class TrackingEvaluation(unittest.TestCase):
    def test_projected_motion_preserves_track_number(self):
        theta = .16
        pose = rotation([cos(theta/2), 0., 0., sin(theta/2)])
        h = image_rotation(np.eye(3), pose, W, H, FOCAL, PITCH)
        inverse = image_rotation(pose, np.eye(3), W, H, FOCAL, PITCH)
        np.testing.assert_allclose(h@inverse, np.eye(3), atol=1e-10)
        before, after = (225, 100, 255, 220), (273, 100, 303, 220)
        tracker = ByteTracker()
        tracker.update([(before, .8)], 0.)
        confirmed = tracker.update([(before, .8)], .1)
        self.assertEqual(confirmed[0].id, 1)
        k = tracker.update([(after, .8)], .2, h)[0]
        self.assertEqual(k.last, .2)
        self.assertEqual(k.id, 1)
        self.assertEqual(tracker.serial, 1)

    def test_invalid_projection_does_not_change_prediction(self):
        k = Track(1, (20, 10, 30, 50), 0.)
        for t, h in enumerate((np.zeros((3, 3)), np.full((3, 3), np.nan)), 1):
            k.predict(t, h)
            self.assertEqual(k.box, (20, 10, 30, 50))

    def test_feedback_never_skips_two_frames_or_a_reacquisition(self):
        box = (100, 100, 140, 180)
        tracker = ByteTracker()
        for i in range(4):
            self.assertTrue(sample_needed(tracker, i/10.))
            tracker.update([(box, .8)], i/10.)
        self.assertFalse(sample_needed(tracker, .4))
        tracker.update([], .4)
        self.assertTrue(sample_needed(tracker, .5))
        self.assertTrue(sample_needed(tracker, 1.5))

    def test_predictions_do_not_count_as_measurements(self):
        box = (30, 40, 50, 80)
        clip = [dict(t=i*.1, yaw=0., truth=box, boxes=[(box, .95)] if i < 2 else [])
                for i in range(3)]
        row = assess(clip, 'baseline')
        self.assertEqual(row['visible'], 3)
        self.assertEqual(row['id1_measured'], 1)
        self.assertEqual(row['id1_including_predictions'], 2)


class ShadowMode(unittest.TestCase):
    def test_exact_timestamps_both_arrival_orders_and_clock_reset(self):
        from drone_lab.tracking_shadow import Pairs
        p = Pairs()
        stamp = 5_000_000_000
        self.assertIsNone(p.add(stamp, 'a', pose=False))
        self.assertIsNone(p.add(stamp+1, 2, pose=True))
        self.assertEqual(p.add(stamp, 1, pose=True), (1, 'a'))
        self.assertEqual(p.add(stamp+1, 'b', pose=False), (2, 'b'))
        self.assertIsNone(p.add(stamp, 'dup', pose=False))
        self.assertIsNone(p.add(stamp+10, 'drop', pose=False))
        self.assertIsNone(p.add(stamp+800_000_000, 3, pose=True))
        self.assertIsNone(p.add(stamp+10, 4, pose=True))
        self.assertIsNone(p.add(0, 5, pose=True))
        self.assertEqual(p.epoch, 1)
        self.assertEqual(p.add(0, 'c', pose=False), (5, 'c'))

    def test_detector_skipped_and_prediction_labelled(self):
        from drone_lab.tracking_shadow import Shadow
        from unittest.mock import Mock
        net = Mock()
        net.detect.return_value = [((40, 20, 70, 90), .9)]
        shadow = Shadow(net, True)
        results = [shadow.step(i/10., np.eye(3), None) for i in range(6)]
        self.assertEqual(net.detect.call_count, 5)
        self.assertIsNone(results[4]['inference_ms'])
        self.assertFalse(results[4]['tracks'][0]['measured'])
        self.assertTrue(results[5]['tracks'][0]['measured'])
