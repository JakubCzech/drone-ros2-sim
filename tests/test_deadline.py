"""The stamp of the last accepted exposure determines the FOLLOW deadline."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from drone_lab.control import Pilot
from drone_lab.deadline_eval import baseline, expiry, ros_seconds, sweep
from drone_lab.experiment import write_csv
from drone_lab.follow import Follower, fresh
from drone_lab.switch_tracker import SwitchTracker


class Timestamps(unittest.TestCase):
    def test_half_open_interval(self):
        for origin in (0, 999_999_999, 10_800_000_000, 3_599_980_001_234):
            for delta in (-1, 0, 1):
                for convert in (ros_seconds, lambda t: t/1e9):
                    stamp = convert(origin)
                    self.assertTrue(fresh(stamp, stamp))
                    self.assertEqual(fresh(convert(origin+800_000_000+delta), stamp), delta < 0)

    def test_invalid_or_future(self):
        for invalid in (-.01, float('inf'), float('-inf'), float('nan')):
            self.assertFalse(fresh(.01, invalid))
            self.assertFalse(fresh(invalid, .01))
        self.assertFalse(fresh(10.8, 10.800000001))

    def test_sweep_catches_legacy_error_in_both_clocks(self):
        rows = sweep(1000)
        self.assertEqual(len(rows), 6)
        for row in rows:
            self.assertEqual(row['current_errors'], 0)
            self.assertEqual(row['baseline_errors'] > 0, row['gap_ticks'] == 80)


class TrackAge(unittest.TestCase):
    def setUp(self):
        self.state = np.zeros(2), np.zeros(2)
        self.point = np.array([5., 0.])
        self.tracker = Follower(4.)
        for t in (10.7, 10.8):
            self.tracker.update(t, t, self.point, *self.state)
        self.assertTrue(self.tracker.locked)

    def test_reference_brakes_at_deadline(self):
        self.tracker.reference(11.59, *self.state)
        self.assertTrue(self.tracker.locked)
        hold, feed = self.tracker.reference(11.60, np.ones(2), np.array([.5, 0.]))
        self.assertFalse(self.tracker.locked)
        self.assertIsNone(self.tracker.last)
        np.testing.assert_allclose(hold, [1.16, 1.])
        np.testing.assert_array_equal(feed, [0., 0.])

    def test_old_or_repeated_stamp_cannot_refresh(self):
        for t in (10.8, 10.7):
            self.tracker.update(11.1, t, self.point+8., *self.state)
            self.assertTrue(self.tracker.locked)
            self.assertEqual(self.tracker.last, 10.8)
            np.testing.assert_array_equal(self.tracker.estimate, self.point)

    def test_expired_delivery_cannot_initialize(self):
        self.tracker.stop(*self.state)
        self.tracker.update(11.6, 10.8, self.point, *self.state)
        self.assertIsNone(self.tracker.last)

    def test_expired_exposure_gap_requires_reacquisition(self):
        self.tracker.update(11.6, 11.6, self.point, *self.state)
        self.assertEqual(self.tracker.last, 11.6)
        self.assertFalse(self.tracker.locked)
        self.tracker.update(11.85, 11.85, self.point, *self.state)
        self.assertTrue(self.tracker.locked)

    def test_switch_cannot_reuse_expired_pose_or_anchor(self):
        tracker = SwitchTracker('aligned')
        pose = SimpleNamespace(p=np.array([0., 0., 2.6]), q=np.array([1., 0., 0., 0.]))
        tracker.record(10.8, True, pose, False, 0., 0.)
        tracker.update(10.8, 10.8, self.point, *self.state)
        self.assertIsNotNone(tracker.anchor)
        tracker.record(11.59, False, None, True, None, None)
        self.assertIn(10.8, tracker.poses)
        tracker.record(11.6, False, None, False, 0., 0.)
        self.assertFalse(tracker.poses)
        tracker.update(11.6, 11.59, self.point, *self.state)
        self.assertIsNone(tracker.events[-1]['shift'])


class FlightModes(unittest.TestCase):
    def step(self, t, stamp=None, height=2.6):
        if stamp is not None:
            self.pilot.observe(stamp, 0., True, 0.)
        self.pilot.step(t, np.array([0., 0., height]), np.array([1., 0., 0., 0.]),
                        np.zeros(3), np.zeros(3))
        return self.pilot.mode

    def setUp(self):
        self.pilot = Pilot(follow_xy=True, controller='pid')
        self.assertEqual(self.step(10.7, 10.7), 'ACQUIRE')
        self.assertEqual(self.step(10.8, 10.8), 'FOLLOW')
        self.assertEqual(self.step(11.59), 'FOLLOW')

    def test_loss_on_first_available_step(self):
        self.assertEqual(self.step(11.61), 'HOLD')
        self.assertFalse(self.pilot.following)

    def test_fresh_delivery_before_control_on_expiry_tick(self):
        self.assertEqual(self.step(11.60, 11.59), 'FOLLOW')
        self.assertEqual(self.pilot.follower.last, 11.59)

    def test_height_still_takes_priority(self):
        self.assertEqual(self.step(11.60, 11.59, height=1.), 'HOLD')

    def test_clock_restart_forgets_old_exposures(self):
        self.assertEqual(self.step(.01), 'HOLD')
        self.assertIsNone(self.pilot.observed_at)

    def test_unconfirmed_exposure_expires_before_yaw_update(self):
        # Seed 1751 with positive barometer error never gets a second
        # measurement in time. This expiration is absent from FOLLOW losses.
        self.pilot = Pilot(follow_xy=True, controller='pid')
        stamp = 1070 * .01
        self.pilot.observe(stamp, .05, True, 0.)
        self.assertEqual(self.step(stamp), 'ACQUIRE')
        self.assertEqual(self.step(11.49), 'ACQUIRE')
        self.assertAlmostEqual(self.pilot.yaw_ref, -.05)
        self.assertEqual(self.step(11.50), 'HOLD')
        self.assertEqual(self.pilot.yaw_ref, 0.)
        self.assertIsNone(self.pilot.follower.last)

    @unittest.skipUnless(find_spec('rclpy'), 'Requires the ROS 2 environment')
    def test_ros_callbacks(self):
        import rclpy
        from builtin_interfaces.msg import Time
        from geometry_msgs.msg import Vector3Stamped
        from rclpy.parameter import Parameter
        from drone_lab.flight import Flight
        from drone_lab.simulator import odometry

        rclpy.init(args=[])
        self.addCleanup(rclpy.try_shutdown)
        node = Flight()
        self.addCleanup(node.destroy_node)
        node.set_parameters([Parameter('follow_xy', value=True)])
        for tick, expected in ((1070, 'ACQUIRE'), (1080, 'FOLLOW'), (1159, 'FOLLOW'), (1160, 'HOLD')):
            stamp = Time(sec=tick//100, nanosec=(tick % 100)*10_000_000)
            if tick <= 1080:
                msg = Vector3Stamped()
                msg.header.stamp = stamp
                msg.vector.z = 1.
                node.observe(msg)
            node.control(odometry(stamp, np.array([0., 0., 2.6]), np.array([1., 0., 0., 0.]),
                                  np.zeros(3), np.zeros(3)))
            self.assertEqual(node.pilot.mode, expected)
        self.assertFalse(node.pilot.following)


class HistoricalPairing(unittest.TestCase):
    def test_comparison_needs_the_matching_exposure(self):
        with TemporaryDirectory() as tmp, patch.object(expiry, 'jobs', return_value=[('burst', 1, 'up')]):
            root = Path(tmp)
            case = dict(seed=1, scenario='up', series='burst')
            write_csv(root/'burst.csv', [case])
            hit = dict(**case, policy='age', status='hit', next_loss_tick=1161,
                       alert_tick=1135, accepted_tick=1080)
            write_csv(root/'burst-alerts.csv', [hit])
            loss = dict(**case, policy='age', reason='timeout', loss_tick=1161,
                        warning_tick=1135, lead_ms=260)
            write_csv(root/'burst-losses.csv', [loss])
            self.assertEqual(baseline(root, 'burst')[1], {(1, 'up'): {1080: 1161}})
            for bad in ([hit, hit], [dict(hit, accepted_tick=1081)], [dict(hit, status='false')]):
                write_csv(root/'burst-alerts.csv', bad)
                with self.assertRaises(ValueError):
                    baseline(root, 'burst')
