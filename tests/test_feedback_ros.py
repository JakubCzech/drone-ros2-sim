"""Exercise both directions of the ROS image/target loop on isolated test topics."""
from importlib.util import find_spec
from time import monotonic
import unittest
from uuid import uuid4

import numpy as np


@unittest.skipUnless(find_spec('rclpy'), 'Requires the ROS 2 environment')
class FeedbackROS(unittest.TestCase):
    def test_tracker_controls_only_the_optional_exposure(self):
        import rclpy
        from builtin_interfaces.msg import Time
        from rclpy.executors import SingleThreadedExecutor
        from rclpy.parameter import Parameter

        from drone_lab.camera import CameraNode
        from drone_lab.simulator import odometry
        from drone_lab.tracker import Tracker

        root = '/test_' + uuid4().hex
        args = ['--ros-args', '-p', 'cadence:=feedback']
        for topic in ('/camera/image_raw', '/camera/camera_info', '/vision/target',
                      '/vision/overlay/compressed', '/sim/truth'):
            args.extend(['-r', f'{topic}:={root}{topic}'])
        rclpy.init(args=args)
        self.addCleanup(rclpy.try_shutdown)
        camera = CameraNode()
        self.addCleanup(camera.destroy_node)
        tracker = Tracker()
        self.addCleanup(tracker.destroy_node)
        executor = SingleThreadedExecutor()
        self.addCleanup(executor.shutdown)
        executor.add_node(camera)
        executor.add_node(tracker)

        def wait_for(predicate):
            deadline = monotonic()+10.
            while not predicate() and monotonic() < deadline:
                executor.spin_once(timeout_sec=.05)
            self.assertTrue(predicate())

        def expose(tick, hidden=False):
            camera.set_parameters([Parameter('hidden', value=hidden)])
            stamp = Time(sec=tick//100, nanosec=(tick % 100)*10_000_000)
            camera.capture(odometry(stamp, np.array([0., 0., 2.6]),
                                    np.array([1., 0., 0., 0.]), np.zeros(3), np.zeros(3)))

        wait_for(lambda: camera.frames.get_subscription_count() and tracker.target.get_subscription_count())
        expose(0)
        for first, hidden, reason in [(100, False, 'both_positive'), (200, True, 'first_negative')]:
            expose(first, hidden)
            wait_for(lambda: camera.schedule.pending.get(first) is not None)
            expose(first+10)
            wait_for(lambda: camera.schedule.pending.get(first+10) is not None)
            expose(first+25)
            self.assertEqual(camera.schedule.decision, reason)
            self.assertEqual(camera.schedule.last_frame, first+(25 if hidden else 10))
