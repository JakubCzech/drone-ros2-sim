"""Pose alignment is experimental, causal, and must preserve the flight gates."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from drone_lab import research
from drone_lab.experiment import simulate
from drone_lab.follow import locate
from drone_lab.scene import Camera
from drone_lab.switch_eval import SERIES, jobs, paired_interval, score, summarize, trial
from drone_lab.switch_tracker import POLICIES, SwitchTracker


class PoseHistory(unittest.TestCase):
    def setUp(self):
        self.backup = SimpleNamespace(p=np.array([0., 0., 2.6]), q=np.array([1., 0., 0., 0.]))
        self.point = locate(self.backup.p, np.eye(3), 0., 0.)
        self.raw = self.point + [1.5, 0.]
        self.zero = np.zeros(2)

    def deliver(self, tracker, now, stamp, point, alarm=True):
        tracker.record(now, False, None, alarm, 0., 0.)
        tracker.update(now, stamp, point, self.zero, self.zero)

    def test_delayed_image_uses_snapshot_and_only_after_alarm(self):
        for policy in POLICIES:
            t = SwitchTracker(policy)
            t.record(1., True, self.backup, False, None, None)
            self.backup.p[2] += .3
            self.deliver(t, 1.2, 1., self.raw)
            self.backup.p[2] -= .3
            pending = policy in ('pending', 'aligned')
            np.testing.assert_allclose(t.estimate, self.point if pending else self.raw)
            self.assertFalse(t.locked)
            self.assertTrue(t.events[-1]['delayed'])
            self.deliver(t, 1.3, 1.2, self.point)
            event = score(t.events[-1], t.switch)
            self.assertTrue(event['crossing'])
            self.assertFalse(event['delayed'])
            self.assertEqual(event['rejected'], policy == 'baseline')

    def test_translate_existing_estimate_once_at_next_update(self):
        for policy in POLICIES:
            t = SwitchTracker(policy)
            t.record(1., True, self.backup, False, None, None)
            self.deliver(t, 1.1, 1., self.raw, False)
            np.testing.assert_allclose(t.estimate, self.raw)
            t.record(1.15, False, None, True, 0., 0.)
            np.testing.assert_allclose(t.estimate, self.raw)
            self.deliver(t, 1.35, 1.25, self.point)
            align = policy in ('aligned', 'on_reject')
            self.assertEqual(t.locked, align)
            self.assertEqual(t.events[-1]['shift'] is not None, align)
            if t.locked:
                np.testing.assert_allclose(t.estimate, self.point)
                np.testing.assert_allclose(t.velocity, self.zero, atol=1e-12)
                self.deliver(t, 1.6, 1.5, self.point)
                self.assertIsNone(t.events[-1]['shift'])
                self.assertTrue(t.locked)

    def test_conditional_shift_preserves_good_pairs_and_cannot_override_gate(self):
        for offset, shift, locked in ((.1, False, True), (1.5, True, True), (4., True, False)):
            t = SwitchTracker('on_reject')
            t.record(1., True, self.backup, False, 0., 0.)
            self.deliver(t, 1.1, 1., self.raw, False)
            t.record(1.2, False, None, True, 0., 0.)
            self.deliver(t, 1.4, 1.3, self.raw-[offset, 0.])
            self.assertEqual(t.events[-1]['shift'] is not None, shift)
            self.assertEqual(t.locked, locked)

    def test_no_conditional_rebase_between_two_delayed_pre_switch_images(self):
        t = SwitchTracker('on_reject')
        t.record(1., True, self.backup, False, 0., 0.)
        t.record(1.1, True, self.backup, False, 0., 0.)
        self.deliver(t, 1.2, 1., self.raw)
        self.deliver(t, 1.3, 1.1, self.point)
        self.assertIsNone(t.events[-1]['shift'])
        self.assertTrue(t.events[-1]['rejected'])

    def test_stop_cannot_resurrect_anchor_or_skip_confirmation(self):
        t = SwitchTracker('aligned')
        t.record(1., True, self.backup, False, 0., 0.)
        self.deliver(t, 1.1, 1., self.raw, False)
        t.stop(self.zero, self.zero)
        self.deliver(t, 1.4, 1.3, self.point)
        self.assertIsNone(t.events[-1]['shift'])
        self.assertFalse(t.locked)
        self.deliver(t, 1.6, 1.5, self.point + 3.)
        self.assertTrue(t.events[-1]['rejected'])
        self.assertFalse(t.locked)

    def test_missing_or_invalid_backup_and_expired_exposure(self):
        for height in (None, 1., np.nan):
            t = SwitchTracker('pending')
            if height is not None:
                self.backup.p[2] = height
                t.record(1., True, self.backup, False, None, None)
            self.deliver(t, 1.1, 1., self.raw)
            self.assertFalse(t.events[-1]['replaced'])
            np.testing.assert_allclose(t.estimate, self.raw)
        t = SwitchTracker('aligned')
        t.record(1., True, self.backup, False, None, None)
        self.deliver(t, 1.8, 1., self.raw)
        self.assertFalse(t.poses)
        self.assertIsNone(t.last)
        self.assertFalse(t.events[-1]['replaced'])

    def test_unprojectable_image_cannot_be_restored(self):
        t = SwitchTracker('pending')
        t.record(1., True, self.backup, False, None, None)
        self.deliver(t, 1.1, 1., None)
        self.assertFalse(t.events[-1]['replaced'])
        self.assertIsNone(t.last)

    def test_requires_fresh_state_and_a_guarded_estimator(self):
        with self.assertRaises(ValueError):
            SwitchTracker('unknown')
        t = SwitchTracker('aligned')
        with self.assertRaises(ValueError):
            simulate(None, 'pid', 'combined', 1, 1., 'ekf', switch_tracker=t)
        t.record(0., False, None, False, None, None)
        with self.assertRaises(ValueError):
            simulate(None, 'pid', 'combined', 1, 1., 'ekf_guard', switch_tracker=t)


class SwitchStudy(unittest.TestCase):
    def test_paired_bootstrap_requires_distinct_runs(self):
        self.assertIsNone(paired_interval([1.]))
        self.assertEqual(paired_interval([2., 2., 2.]), [2., 2.])

    def test_matching_and_denominators(self):
        self.assertFalse(set(SERIES['flights']) & set(SERIES['validation']))
        cases = SERIES['control'][:1]
        rows = []
        for seed, scenario, window, policy in jobs(cases):
            rows.append(dict(seed=seed, scenario=scenario, confirm_ticks=window, policy=policy,
                             force_n=.01, noise=1., light=1., switch_s=None, min_distance=3.8,
                             frames=48, xy_pairs=27, rejected=0, crossing=0, cross_rejected=0,
                             delayed=0, replaced=0, shifts=0, post_count=0, gate_breaches=0,
                             violation=False, range_rmse=.2, alt_rmse=.1, follow_fraction=1.,
                             delayed_raw_m=None, delayed_used_m=None, post_error_m=None,
                             stable_s=None, cross_dt_s=None, cross_innovation_m=None))
        summary = summarize(rows, cases)
        self.assertIsNone(summary['aligned']['post_error_m']['mean'])
        self.assertEqual(summary['pending']['stable_s']['matched'], 0)
        for bad in (rows[:-1], rows+rows[:1], [*rows[:-1], dict(rows[-1], frames=47)],
                    [dict(r, crossing=0, cross_rejected=1) for r in rows],
                    [*rows[:-1], dict(rows[-1], switch_s=7.)]):
            with self.assertRaises(ValueError):
                summarize(bad, cases)

    def test_1350_rendered_rgb_and_unchanged_height_gate(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(research, 'worker_camera', return_value=camera):
            a, b = [trial((1350, 'baro_mid_up', 1, p)) for p in ('baseline', 'aligned')]
        for row in (a, b):
            self.assertAlmostEqual(row['switch_s'], 7.6)
            self.assertEqual(row['reopened_s'], 7.7)
            self.assertFalse(row['violation'])
            self.assertEqual(row['gate_breaches'], 0)
        self.assertEqual((a['cross_rejected'], b['cross_rejected']), (1, 0))
        self.assertEqual((a['stable_s'], b['stable_s']), (.78, .20))
        self.assertEqual(b['replaced'], 1)
        self.assertLess(b['delayed_used_m'], .41)
        self.assertGreater(a['delayed_used_m'], 1.15)
