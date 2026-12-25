"""Only a confirmed position correction can alter the simulated velocity."""
import unittest
from unittest.mock import patch

import numpy as np

from drone_lab import research
from drone_lab.scene import Camera
from drone_lab.velocity_eval import (
    MAX_CHANGE, MODES, SERIES, WINDOW, VelocityTracker, adjust_velocity, evaluate_window,
    run_case, summarize, trial, window_metrics,
)


class VelocityPolicies(unittest.TestCase):
    def test_projection_keeps_tangent_and_caps_one_component(self):
        velocity = np.array([.7, -.6])
        for scale in (-3., 1., 10.):
            shift = np.array([scale, 0.])
            np.testing.assert_allclose(adjust_velocity(velocity, shift, 'keep'), velocity)
            np.testing.assert_allclose(adjust_velocity(velocity, shift, 'zero'), [0., 0.])
            np.testing.assert_allclose(adjust_velocity(velocity, shift, 'project'), [0., -.6])
            np.testing.assert_allclose(adjust_velocity(velocity, shift, 'bounded'), [.7-MAX_CHANGE, -.6])
        np.testing.assert_allclose(velocity, [.7, -.6])

    def test_arbitrary_directions_never_increase_speed(self):
        rng = np.random.default_rng(19)
        for _ in range(50):
            v, shift = rng.normal(size=(2, 2))
            projected = adjust_velocity(v, shift, 'project')
            bounded = adjust_velocity(v, shift, 'bounded')
            self.assertAlmostEqual(projected @ shift, 0.)
            self.assertLessEqual(np.linalg.norm(bounded), np.linalg.norm(v)+1e-12)
            self.assertLessEqual(np.linalg.norm(bounded-v), MAX_CHANGE+1e-12)

    def test_undefined_direction_and_unknown_policy(self):
        v = np.array([.5, -.2])
        for axis in ([0., 0.], [1e-13, 0.], [np.inf, .2], [0., np.nan]):
            for mode in ('bounded', 'project'):
                np.testing.assert_array_equal(adjust_velocity(v, np.array(axis), mode), v)
        with self.assertRaises(ValueError):
            VelocityTracker('invalid')

    @staticmethod
    def correction(mode, dx):
        tracker = VelocityTracker(mode)
        zero = np.zeros(2)
        tracker.record(1., False, None, False, None, None)
        tracker.update(1., 1., np.array([0., 0.]), zero, zero)
        tracker.anchor = (1., np.array([1.6, 0.]))
        tracker.velocity = np.array([.6, .2])
        tracker.record(1.2, False, None, True, None, None)
        tracker.update(1.3, 1.25, np.array([dx, .05]), zero, zero)
        return tracker

    def test_same_innovation_and_decision_before_adjustment(self):
        for mode in MODES:
            tracker = self.correction(mode, 1.75)
            self.assertTrue(tracker.locked)
            self.assertAlmostEqual(tracker.events[-1]['innovation_m'], 0.)
            self.assertAlmostEqual(tracker.correction['before_vx'], .6)
            self.assertAlmostEqual(tracker.correction['before_vy'], .2)
            vx = {'keep': .6, 'zero': 0., 'project': 0., 'bounded': .6-MAX_CHANGE}
            self.assertAlmostEqual(tracker.velocity[0], vx[mode])
            self.assertAlmostEqual(tracker.velocity[1], 0. if mode == 'zero' else .2)

    def test_no_shift_or_rejected_shift_is_not_intervention(self):
        for mode in MODES:
            ordinary = self.correction(mode, .15)
            self.assertTrue(ordinary.locked)
            self.assertIsNone(ordinary.correction)
            np.testing.assert_allclose(ordinary.velocity, [.6, .2])
            rejected = self.correction(mode, 5.)
            self.assertFalse(rejected.locked)
            self.assertIsNone(rejected.correction)


class Measurements(unittest.TestCase):
    def test_first_jump_and_complete_window_exclude_the_next_tick(self):
        rows = [dict(time_s=i*.01, mode='FOLLOW', distance_error_m=.5, command_xy=(.3, .4),
                     target_xy=np.array([5., 0.]), target_velocity=np.zeros(2)) for i in range(102)]
        rows[0]['command_xy'] = (0., 0.)
        rows[-1]['distance_error_m'] = 100.
        samples = evaluate_window(rows, .01)
        stats = window_metrics(samples)
        self.assertEqual(len(samples), WINDOW)
        self.assertEqual(samples[-1]['time_s'], 1.)
        self.assertAlmostEqual(stats['jump_mps2'], .5)
        self.assertAlmostEqual(stats['command_rms_mps2'], .5)
        self.assertAlmostEqual(stats['window_range_rmse_m'], .5)
        self.assertAlmostEqual(samples[0]['goal_error_m'], 3.1*np.sin(.0042))
        self.assertAlmostEqual(samples[0]['velocity_error_mps'], 3.1*.42*np.cos(.0042))
        rows[50].update(mode='HOLD', target_xy=None, target_velocity=None)
        partial = window_metrics(evaluate_window(rows, .01))
        self.assertEqual(partial['locked_ticks'], 99)
        self.assertIsNone(partial['goal_rmse_m'])
        self.assertIsNone(partial['velocity_rmse_mps'])
        self.assertIsNone(window_metrics(samples[:-1])['window_range_rmse_m'])
        self.assertIsNone(window_metrics(evaluate_window(rows, None))['jump_mps2'])
        with self.assertRaises(ValueError):
            evaluate_window(rows, .017)

    def test_untriggered_cases_are_not_counted_as_four_flights(self):
        rows = [dict(seed=s, scenario=scenario, mode='keep', correction_s=None,
                     switch_s=None, exposure_s=None, before_vx=None, before_vy=None,
                     shift_x_m=None, shift_y_m=None, window_ticks=0, force_n=.04, noise=1.,
                     light=1., min_distance=3.6, gate_breaches=0, violation=False)
                for s, scenario in SERIES['up']]
        summary = summarize(rows, 'up')
        self.assertEqual((summary['flights'], summary['corrected']), (54, 0))
        self.assertFalse(summary['paired'])
        with patch('drone_lab.velocity_eval.trial', return_value=rows[0]) as mock:
            self.assertEqual(run_case(SERIES['up'][0]), [rows[0]])
            mock.assert_called_once()
        for bad in (rows[:-1], rows+rows[:1], rows+[dict(rows[0], mode='project')],
                    [dict(rows[0], correction_s=7.), *rows[1:]]):
            with self.assertRaises(ValueError):
                summarize(bad, 'up')

    def test_1489_real_render_and_unmodified_guards(self):
        cam = Camera()
        self.addCleanup(cam.close)
        with patch.object(research, 'worker_camera', return_value=cam):
            a, b = [trial(1489, 'baro_mid_up', mode) for mode in ('keep', 'bounded')]
        for r in (a, b):
            self.assertEqual(r['locked_ticks'], 100)
            self.assertFalse(r['violation'])
            self.assertEqual(r['gate_breaches'], 0)
        self.assertIsNotNone(a['correction_s'])
        for k in ('correction_s', 'switch_s', 'before_vx', 'before_vy'):
            self.assertEqual(a[k], b[k])
        self.assertAlmostEqual(a['range_rmse'], .4015215, places=5)
        self.assertAlmostEqual(np.hypot(b['after_vx']-b['before_vx'],
                                        b['after_vy']-b['before_vy']), MAX_CHANGE)
