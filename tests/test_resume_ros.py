"""Deliver a real ROS 2 notification from the synthetic flight controller to the camera."""
from importlib.util import find_spec
from time import monotonic
import unittest
from uuid import uuid4

import numpy as np


@unittest.skipUnless(find_spec('rclpy'), 'Requires the ROS 2 environment')
class ResumeROS(unittest.TestCase):
    def test_height_recovery_from_flight_to_camera(self):
        self.check_recovery(1)

    def test_camera_receives_timestamp_of_fourth_estimate(self):
        self.check_recovery(4)

    def check_recovery(self, window):
        import rclpy
        from builtin_interfaces.msg import Time
        from rclpy.executors import SingleThreadedExecutor

        from drone_lab.camera import CameraNode
        from drone_lab.flight import Flight
        from drone_lab.simulator import odometry

        root = '/test_' + uuid4().hex
        args = ['--ros-args', '-p', 'cadence:=resume', '-p', 'follow_xy:=true']
        if window > 1:
            args.extend(['-p', f'resume_confirm_ticks:={window}'])
        for topic in ('/camera/image_raw', '/camera/camera_info', '/vision/target', '/sim/truth',
                      '/flight/mode', '/flight/height_recovered', '/flight/estimate',
                      '/flight/distance', '/drone/motors', '/drone/odom'):
            args.extend(['-r', f'{topic}:={root}{topic}'])
        rclpy.init(args=args)
        self.addCleanup(rclpy.try_shutdown)
        camera = CameraNode()
        self.addCleanup(camera.destroy_node)
        flight = Flight()
        self.addCleanup(flight.destroy_node)
        executor = SingleThreadedExecutor()
        self.addCleanup(executor.shutdown)
        executor.add_node(camera)
        executor.add_node(flight)

        def wait_for(predicate):
            deadline = monotonic()+10.
            while not predicate() and monotonic() < deadline:
                executor.spin_once(timeout_sec=.05)
            self.assertTrue(predicate())

        def state(tick, z=2.6):
            stamp = Time(sec=tick//100, nanosec=(tick % 100)*10_000_000)
            return odometry(stamp, np.array([0., 0., z]), np.array([1., 0., 0., 0.]),
                            np.zeros(3), np.zeros(3))

        wait_for(lambda: flight.recovered.get_subscription_count() == 1)
        camera.capture(state(500))
        for tick in (500, 510):
            flight.pilot.observe(tick/100, 0., True, 0.)
            flight.control(state(tick))
        self.assertEqual(flight.pilot.mode, 'FOLLOW')
        flight.control(state(511, 2.1))
        self.assertEqual(flight.pilot.mode, 'HOLD')
        confirmed = 520+window-1
        for tick in range(520, confirmed+1):
            flight.control(state(tick))
        wait_for(lambda: camera.schedule.notice == confirmed)
        camera.capture(state(confirmed+1))
        self.assertEqual(camera.schedule.resume_status, 'pair')
        self.assertEqual(camera.schedule.last_frame, confirmed+1)
        camera.capture(state(525))
        self.assertEqual(camera.schedule.last_frame, confirmed+1)
        camera.capture(state(confirmed+11))
        self.assertEqual(camera.schedule.last_frame, confirmed+11)
