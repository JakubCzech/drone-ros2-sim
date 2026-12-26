"""One final result per synthetic RGB exposure, regardless of callback order."""
from importlib.util import find_spec
from itertools import permutations
import unittest
from unittest.mock import patch

import numpy as np

from drone_lab import research
from drone_lab.control import Pilot
from drone_lab.delivery_eval import (CONFLICTS, DEADLINE, LATE, MISS, OFFSETS, START,
                                     TARGET, compare, flight, jobs, measure, packets,
                                     recovery, validate_injection)
from drone_lab.scene import Camera

HIT = (.02, True, .0)
XYZ = np.array([0., 0., 2.6])
Q = np.array([1., 0., 0., 0.])
ZERO = np.zeros(3)


def step(pilot, now, *messages):
    for stamp, result in messages:
        pilot.observe(stamp, *result)
    pilot.step(now, XYZ, Q, ZERO, ZERO)
    return pilot.mode


def locked():
    pilot = Pilot(follow_xy=True, controller='pid')
    step(pilot, 10., (10., HIT))
    step(pilot, 10.1, (10.1, HIT))
    return pilot


class Receiver(unittest.TestCase):
    def test_permutations_do_not_restore_a_disputed_exposure(self):
        for sequence in set(permutations((HIT, HIT, MISS))):
            pilot = locked()
            self.assertEqual(step(pilot, 10.2, *((10.2, msg) for msg in sequence)), 'HOLD')
            self.assertFalse(pilot.following)
            self.assertEqual(step(pilot, 10.21, (10.2, HIT)), 'HOLD')
            self.assertEqual(step(pilot, 10.3, (10.3, HIT)), 'ACQUIRE')
            self.assertEqual(step(pilot, 10.4, (10.4, HIT)), 'FOLLOW')

    def test_distinct_angles_for_the_same_exposure(self):
        for other in ((.021, True, 0.), (.02, True, .001), (float('nan'), True, 0.)):
            for a, b in permutations((HIT, other)):
                self.assertEqual(step(locked(), 10.2, (10.2, a), (10.2, b)), 'HOLD')

    def test_delayed_contradiction_stops_at_next_control(self):
        pilot = locked()
        self.assertEqual(step(pilot, 10.2, (10.2, HIT)), 'FOLLOW')
        self.assertEqual(step(pilot, 10.3, (10.2, MISS)), 'HOLD')
        self.assertIsNone(pilot.follower.last)
        self.assertEqual(step(pilot, 10.4, (10.2, HIT)), 'HOLD')

    def test_reordered_negative_does_not_revoke_newer_track(self):
        pilot = locked()
        self.assertEqual(step(pilot, 10.2, (10., MISS)), 'FOLLOW')
        self.assertEqual(pilot.follower.last, 10.1)

    def test_duplicate_does_not_refresh_deadline(self):
        pilot = locked()
        for i in range(1, 81):
            mode = step(pilot, (1010+i)/100, (10.1, HIT))
            self.assertEqual(mode, 'FOLLOW' if i < 80 else 'HOLD')

    def test_duplicate_does_not_confirm_first_detection(self):
        pilot = Pilot(follow_xy=True)
        self.assertEqual(step(pilot, 10., (10., HIT), (10., HIT)), 'ACQUIRE')
        self.assertEqual(step(pilot, 10.1, (10., HIT)), 'ACQUIRE')

    def test_disagreement_stops_yaw_only_tracking(self):
        pilot = Pilot(follow_xy=False)
        self.assertEqual(step(pilot, 10., (10., HIT)), 'YAW')
        self.assertEqual(step(pilot, 10.2, (10.2, MISS), (10.2, HIT)), 'HOLD')
        self.assertAlmostEqual(pilot.yaw_ref, 0.)

    def test_invalid_stamps_cannot_block_next_exposure(self):
        pilot = Pilot(follow_xy=True)
        for stamp in (float('nan'), float('inf'), -1.):
            pilot.observe(stamp, *HIT)
        self.assertIsNone(pilot.observed_at)
        self.assertEqual(step(pilot, 10., (10., HIT)), 'ACQUIRE')

    def test_clock_reset_drops_conflict(self):
        pilot = locked()
        step(pilot, 10.2, (10.2, HIT), (10.2, MISS))
        self.assertEqual(step(pilot, 0.), 'HOLD')
        self.assertEqual(step(pilot, 10.2, (10.2, HIT)), 'ACQUIRE')

    @unittest.skipUnless(find_spec('rclpy'), 'Requires ROS 2')
    def test_ros_conflict_in_both_callback_orders(self):
        import rclpy
        from builtin_interfaces.msg import Time
        from geometry_msgs.msg import Vector3Stamped
        from drone_lab.flight import Flight
        from drone_lab.simulator import odometry

        rclpy.init(args=['--ros-args', '-p', 'follow_xy:=true'])
        self.addCleanup(rclpy.try_shutdown)
        node = Flight()
        self.addCleanup(node.destroy_node)
        target = next(s for s in node.subscriptions if s.topic_name == '/vision/target')
        self.assertEqual(target.qos_profile.depth, 2)
        for start, sequence in ((1000, (True, False)), (1100, (False, True))):
            for i, detections in enumerate(((True,), (True,), sequence)):
                t = start+10*i
                stamp = Time(sec=t//100, nanosec=(t % 100)*10_000_000)
                for visible in detections:
                    msg = Vector3Stamped()
                    msg.header.stamp = stamp
                    msg.vector.z = float(visible)
                    node.observe(msg)
                node.control(odometry(stamp, XYZ, Q, ZERO, ZERO))
                self.assertEqual(node.pilot.mode, ('ACQUIRE', 'FOLLOW', 'HOLD')[i])


class Transport(unittest.TestCase):
    def test_deadline_and_callback_order(self):
        for offset in OFFSETS:
            t = DEADLINE+offset
            for case in CONFLICTS:
                data = packets(case, offset, TARGET, 10, HIT)
                self.assertEqual([TARGET+d for d, _ in data], [t, t])
                self.assertEqual([x[1] for _, x in data],
                                 [True, False] if case == 'miss_last' else [False, True])
            self.assertEqual(packets('single', offset, LATE, 10, HIT), ())
            self.assertEqual(packets('reordered', offset, LATE, 10, HIT), ((t+1-LATE, HIT),))
            self.assertEqual(packets('duplicate', offset, TARGET, 10, HIT),
                             ((t-TARGET, HIT), (t+1-TARGET, HIT)))

    def test_incomplete_or_duplicate_comparison_rejected(self):
        row = dict(seed=1800, offset_ms=0, case='single', policy='guard')
        for records in ([(row, None)], [(row, None), (row, None)]):
            with self.assertRaises(ValueError):
                compare(records, (1800,))
        self.assertEqual(len(set(jobs())), 270)

    def test_recovery_needs_twenty_consecutive_ticks(self):
        modes = ['FOLLOW']*START + ['HOLD'] + ['FOLLOW']*19
        self.assertEqual(recovery(modes), (1, START, None))
        self.assertEqual(recovery(modes+['FOLLOW']), (1, START, 10))
        self.assertEqual(recovery(modes+['HOLD']+['FOLLOW']*20), (2, START, 210))
        self.assertEqual(recovery(['FOLLOW']*(START+50)), (0, None, 0))

    def test_closed_loop_respects_order_even_on_equal_heap_keys(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(research, 'worker_camera', return_value=camera):
            for policy, expected in [('last', 'FOLLOW'), ('guard', 'HOLD')]:
                job = (1800, 0, 'hit_last', policy)
                trace = flight(job)
                row, _ = measure(job, trace)
                self.assertEqual(row['mode'], expected)
                self.assertEqual(row['recovery_ms'], 0 if policy == 'last' else 300)
                trace[DEADLINE]['received'].reverse()
                with self.assertRaises(ValueError):
                    validate_injection(trace, 0, 'hit_last')
