import unittest
from math import atan, cos, sin

import numpy as np

from drone_lab.benchmark import benchmark
from drone_lab.control import Pilot
from drone_lab.follow import Follower, MARKER_Z, PITCH, locate
from drone_lab.scene import Simulation


class TestFollow(unittest.TestCase):
    def test_project_a_tilted_camera(self):
        # Forward project a known point through the MJCF camera and invert the ray.
        sim = Simulation()
        model, d = sim.model, sim.data
        import mujoco as mj
        d.qpos[:3] = [.4, .2, 2.6]
        d.qpos[3:] = [cos(.08), sin(.08), 0., 0.]
        mj.mj_forward(model, d)
        target = np.array([4.3, -.7, MARKER_Z])
        optical = d.cam_xmat[0].reshape(3, 3).T @ (target - d.cam_xpos[0])
        xy = locate(d.qpos[:3], d.body('cf2x').xmat.reshape(3, 3),
                    atan(-optical[0]/optical[2]), atan(optical[1]/optical[2]))
        np.testing.assert_allclose(xy, target[:2], atol=1e-5)

    def test_reject_bad_rays_and_settings(self):
        for x, y in [(0., -PITCH), (np.nan, 0.), (0., np.inf), (.99, 0.)]:
            self.assertIsNone(locate(np.array([0., 0., 2.6]), np.eye(3), x, y))
        for value in (0., 3., 6., np.nan):
            with self.assertRaises(ValueError):
                Follower(value)

    def test_confirmation_expiry_and_reacquisition(self):
        p = Pilot(follow_xy=True)
        xyz, q = np.array([0., 0., 2.6]), np.array([1., 0., 0., 0.])
        v = np.zeros(3)
        def step(t, visible=True):
            if visible is not None:
                p.observe(t, 0., visible, 0.)
            p.step(t, xyz, q, v, v)
            return p.mode
        self.assertEqual(step(5.), 'ACQUIRE')
        self.assertEqual(step(5.1), 'FOLLOW')
        self.assertEqual(step(5.2, False), 'HOLD')
        self.assertIsNone(p.follower.goal)
        self.assertEqual(step(5.3), 'ACQUIRE')
        self.assertEqual(step(5.4), 'FOLLOW')
        self.assertEqual(step(6.21, None), 'HOLD')
        self.assertEqual(step(6.3), 'ACQUIRE')
        self.assertEqual(step(6.4), 'FOLLOW')
        p.follow_xy = False
        self.assertEqual(step(6.5), 'YAW')
        self.assertIsNone(p.follower.goal)
        self.assertEqual(step(.01, None), 'HOLD')

    def test_brake_when_moving(self):
        p, sim = Pilot(follow_xy=True), Simulation()
        d = sim.data
        d.qpos[:3] = [1., 1., 2.6]
        d.qvel[:3] = [0., 1.4, 0.]
        p.follower.locked = True
        p.follower.last = 4.99
        p.observe(5., 0., False, 0.)
        for _ in range(300):
            cmd = p.step(5.+sim.time, d.qpos[:3], d.qpos[3:], d.qvel[:3], d.qvel[3:])
            self.assertEqual(p.mode, 'HOLD')
            sim.advance(cmd)
        np.testing.assert_allclose(d.qpos[:3], [1., 1.448, 2.6], atol=.03)
        self.assertLess(np.linalg.norm(d.qvel[:3]), .05)

    def test_follow_through_reversal_and_gust(self):
        result = benchmark(duration=16., delay=.1, hz=5)
        self.assertGreater(result['follow_fraction'], .95)
        self.assertLess(result['range_mae_m'], .25)
        self.assertLess(result['lateral_mae_m'], 1.)
        self.assertLess(result['max_alt_error_m'], .03)
