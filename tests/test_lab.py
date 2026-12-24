import unittest

import numpy as np

from drone_lab.control import G, KF, MASS, MIX, Pilot, rotation, euler
from drone_lab.scene import Camera, FOCAL, Simulation, W
from drone_lab.vision import YoloX, bearing, vest


class TestDynamics(unittest.TestCase):
    def test_hover_allocation(self):
        speeds = Pilot().step(5., np.array([0., 0., 2.6]), [1., 0., 0., 0.],
                              np.zeros(3), np.zeros(3))
        np.testing.assert_allclose(MIX @ (KF * speeds**2), [MASS*G, 0, 0, 0], atol=1e-10)

    def test_disturbance_and_loss(self):
        pilot, sim = Pilot(), Simulation()
        d = sim.data
        peak = 0.
        for i in range(1001):
            t = sim.time
            yaw = euler(rotation(d.qpos[3:]))[2]
            if 460 <= i < 610 and i % 10 == 0:
                pilot.observe(t, yaw - .38, True)
            command = pilot.step(t, d.qpos[:3], d.qpos[3:], d.qvel[:3], d.qvel[3:])
            self.assertTrue(np.all(np.isfinite(command)))
            if i == 600:
                self.assertAlmostEqual(yaw, .38, delta=.025)
            if i == 700:
                self.assertFalse(pilot.following)
            sim.advance(command, .032 if 600 <= i < 640 else 0.)
            peak = max(peak, abs(d.qpos[1]))
        self.assertGreater(peak, .07)
        self.assertLess(peak, .2)
        np.testing.assert_allclose(d.qpos[:3], [0, 0, 2.6], atol=.005)
        self.assertAlmostEqual(yaw, .38, delta=.025)

    def test_out_of_order_and_explicit_loss(self):
        pilot = Pilot()
        pilot.observe(5., .3, True)
        pilot.observe(5.1, 0., False)
        pilot.observe(5.05, .2, True)
        self.assertIsNone(pilot.bearing)

    def test_bad_motor_input(self):
        s = Simulation()
        for bad in ([1, 2, 3], [-1, 1, 1, 1], [1, np.nan, 0, 0]):
            with self.assertRaises(ValueError):
                s.advance(bad)
        self.assertEqual(s.tick, 0)


class TestCamera(unittest.TestCase):
    def test_rendered_person_and_empty_frame(self):
        cam = Camera()
        self.addCleanup(cam.close)
        person = YoloX()
        for t, side in [(5.5, -1), (8., 1)]:
            rgb = cam.image(t, [0., 0., 2.6], [1., 0., 0., 0.])
            for detect in (person, vest):
                box = detect(rgb)
                self.assertIsNotNone(box)
                self.assertGreater(side * bearing(box, W, FOCAL), .05)
        empty = cam.image(8., [0., 0., 2.6], [1., 0., 0., 0.], hidden=True)
        self.assertIsNone(vest(empty))
        self.assertIsNone(person(empty))


if __name__ == '__main__':
    unittest.main()
