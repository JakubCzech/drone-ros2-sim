"""Tests for the CF2X forward boundary in the simulated lane."""
import unittest
from math import hypot

import numpy as np

from drone_lab.follow import (BRAKE, LANE_RESERVE, MAX_XY, RESPONSE, Follower,
                              brake_at_edge, forward_limit)
from drone_lab.research import BASELINE_PID, conditions
from drone_lab.experiment import metrics, simulate
from drone_lab.scene import Camera


class Braking(unittest.TestCase):
    def test_limit_reserves_reaction_and_braking_distance(self):
        for x in [-1., .3, 1.4, 1.7]:
            v = forward_limit(x)
            self.assertGreater(v, 0)
            self.assertAlmostEqual(x+v*RESPONSE + v*v/(2*BRAKE), MAX_XY[0]-LANE_RESERVE)
        self.assertLess(forward_limit(MAX_XY[0]), 0)

    def test_braking_has_priority_but_does_not_exceed_budget(self):
        self.assertEqual(brake_at_edge(0., .1, .2, -.8, 1.45), (.2, -.8))
        for budget in (1.45, 2.4):
            ax, ay = brake_at_edge(1.95, 1.3, .1, 1.2, budget)
            self.assertAlmostEqual(ax, -budget)
            self.assertAlmostEqual(ay, 0.)
            ax, ay = brake_at_edge(1.75, .4, .1, -1.4, budget)
            self.assertLess(ax, 0.)
            self.assertLessEqual(ay, 0.)
            self.assertLessEqual(hypot(ax, ay), budget+1e-10)

    def test_outward_feed_suppressed_without_corrupting_estimate(self):
        f = Follower(4.)
        f.locked = True
        f.estimate = np.array([7., 1.])
        f.last = 0.
        f.velocity[:] = [.55, .4]
        p, v = f.reference(.1, np.zeros(2), np.zeros(2))
        self.assertAlmostEqual(p[0], MAX_XY[0]-LANE_RESERVE)
        self.assertAlmostEqual(v[0], 0.)
        np.testing.assert_array_equal(f.velocity, [.55, .4])
        self.assertAlmostEqual(v[1], .4)

    def test_316_with_gps_and_video_outages(self):
        camera = Camera()
        self.addCleanup(camera.close)
        rows = simulate(camera, 'pid', duration=12., estimator='ekf',
                        gains=BASELINE_PID, period=25, **conditions(316))
        self.assertTrue(any(r['mode'] == 'HOLD' and not r['camera_on'] for r in rows))
        self.assertTrue(any(not r['gps_fix'] for r in rows))
        self.assertGreaterEqual(min(r['distance_error_m']+4. for r in rows), 3.)
        self.assertTrue(all(1.8 < r['z_m'] < 3.4 for r in rows[500:]))
        self.assertGreater(metrics(rows)['follow_fraction'], .65)
