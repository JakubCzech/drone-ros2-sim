"""Delayed RGB evidence, expiry during a wait and one moved exposure."""
import unittest
from unittest.mock import patch

import numpy as np

from drone_lab import research
from drone_lab.retraction import ConflictSchedule, DeferredPilot
from drone_lab.retraction_eval import (DEADLINE, GAPS, MISS, TARGET, flight, jobs, measure,
                                       packets, pair, validate)
from drone_lab.scene import Camera

HIT = (.01, True, 0.)
Q = np.array([1., 0., 0., 0.])
ZERO = np.zeros(3)


def step(pilot, now, stamp=None, result=HIT, height=2.6):
    if stamp is not None:
        pilot.observe(stamp, *result)
    pilot.step(now, np.array([0., 0., height]), Q, ZERO, ZERO)
    return pilot.mode


class Waiting(unittest.TestCase):
    def setUp(self):
        self.pilot = DeferredPilot(controller='pid', follow_xy=True)
        self.assertEqual(step(self.pilot, 10., 10.), 'ACQUIRE')
        self.assertEqual(step(self.pilot, 10.1, 10.1), 'FOLLOW')
        step(self.pilot, 10.6)

    def test_threshold_and_release_on_simulation_clock(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        self.assertEqual(p.observed_at, 10.1)
        step(p, 10.84, 10.6)
        self.assertEqual(p.observed_at, 10.1)
        self.assertEqual(step(p, 10.85), 'FOLLOW')
        self.assertEqual(p.follower.last, 10.6)
        self.assertIsNone(p.pending)

    def test_quicker_result_supersedes_pending_one(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        step(p, 10.81, 10.8)
        step(p, 10.86)
        self.assertEqual(p.follower.last, 10.8)
        self.assertIsNone(p.pending)

    def test_no_extension_of_prior_or_pending_deadline(self):
        p = self.pilot
        self.assertEqual(step(p, 10.89, 10.6), 'FOLLOW')
        self.assertEqual(step(p, 10.90), 'HOLD')
        self.assertEqual(step(p, 10.94), 'ACQUIRE')
        self.assertEqual(step(p, 10.95, 10.90), 'FOLLOW')
        step(p, 11.)
        step(p, 11.77, 11.)
        self.assertEqual(step(p, 11.80), 'HOLD')
        self.assertIsNone(p.pending)
        self.assertFalse(p.following)

    def test_negative_at_release_wins_and_duplicate_cannot_revive(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        self.assertEqual(step(p, 10.85, 10.6, MISS), 'HOLD')
        self.assertEqual(step(p, 10.86, 10.6), 'HOLD')
        self.assertIsNone(p.pending)
        self.assertIsNone(p.follower.last)

    def test_contradiction_beyond_wait_can_affect_one_step(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        self.assertEqual(step(p, 10.85), 'FOLLOW')
        self.assertEqual(p.follower.last, 10.6)
        self.assertEqual(step(p, 10.86, 10.6, MISS), 'HOLD')

    def test_conflicting_angles_and_immediate_negative(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        self.assertEqual(step(p, 10.81, 10.6, (.02, True, 0.)), 'HOLD')
        self.assertEqual(step(p, 10.82, 10.8, MISS), 'HOLD')
        self.assertEqual(step(p, 10.83, 10.8), 'HOLD')

    def test_old_correction_stops_active_guidance_while_waiting(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        self.assertEqual(step(p, 10.81, 10.1, MISS), 'HOLD')
        self.assertEqual(step(p, 10.85), 'ACQUIRE')

    def test_repeated_state_cannot_consume_hold_time(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        release = p.release_ns
        for _ in range(8):
            step(p, 10.8, 10.6)
        self.assertEqual(p.release_ns, release)
        self.assertEqual(p.observed_at, 10.1)

    def test_height_gate_and_clock_reset(self):
        p = self.pilot
        step(p, 10.8, 10.6)
        self.assertEqual(step(p, 10.81, height=1.), 'HOLD')
        self.assertEqual(step(p, .01), 'HOLD')
        self.assertIsNone(p.pending)
        self.assertIsNone(p.release_ns)
        self.assertIsNone(p.observed_at)


class EarlierConfirmation(unittest.TestCase):
    def schedule(self, messages, offline=()):
        camera = ConflictSchedule(25)
        captures = []
        for i in range(101):
            if camera.capture(i, i not in offline):
                captures.append(i)
            for stamp, value in messages.get(i, ()):
                camera.observe(stamp, value)
            self.assertFalse(camera.capture(i, True))
        return captures

    def test_move_only_second_exposure_preserving_phase_and_budget(self):
        for first in (True, False):
            for when in (24, 25, 29, 34):
                messages = {24: [(0, first)]}
                messages.setdefault(when, []).append((0, not first))
                self.assertEqual(self.schedule(messages), [0, 25, 35, 75, 100])

    def test_no_advance_on_duplicate_unknown_or_superseded_stamp(self):
        for messages in ({24: [(0, True), (0, True)]},
                         {24: [(1, True), (1, False)]},
                         {26: [(0, True), (25, True), (0, False)]}):
            self.assertEqual(self.schedule(messages), [0, 25, 50, 75, 100])

    def test_offline_preserves_regular_slot(self):
        self.assertEqual(self.schedule({29: [(0, True), (0, False)]}, offline=(35,)),
                         [0, 25, 50, 75, 100])

    def test_rewind_clears_pending_advance(self):
        c = ConflictSchedule(25)
        c.capture(0, True)
        c.capture(25, True)
        c.observe(0, True)
        c.observe(0, False)
        self.assertEqual(c.disputed, 0)
        self.assertTrue(c.capture(0, True))
        self.assertIsNone(c.disputed)
        self.assertIsNone(c.latest)
        self.assertFalse(c.capture(10, True))

    def test_reject_incompatible_schedule(self):
        for args in [(10,), (25, 'resume')]:
            with self.assertRaises(ValueError):
                ConflictSchedule(*args)


class RetractionExperiment(unittest.TestCase):
    def test_gaps_and_both_orders(self):
        for gap in GAPS:
            for case in ('positive_first', 'negative_first'):
                a, b = packets(-1, case, gap, TARGET, 10, HIT)
                self.assertEqual(TARGET+a[0], DEADLINE-1)
                self.assertEqual(b[0]-a[0], gap)
                self.assertEqual(a[1] == HIT, case == 'positive_first')
                self.assertNotEqual(a[1], b[1])

    def test_missing_comparison_and_invalid_fault(self):
        self.assertEqual(len(set(jobs())), 432)
        with self.assertRaises(ValueError):
            pair([], (1836,))
        with self.assertRaises(ValueError):
            flight((1836, -1, 'single', 2, 'wait'))

    def test_compare_both_camera_effects_and_reject_unmatched_controls(self):
        rows = []
        for seed, offset, case, gap, policy in jobs((1836,)):
            # Synthetic scores isolate the pairing arithmetic from MuJoCo.
            outside = dict(immediate=300, wait=320, camera=150, advance=170)
            rows.append(dict(seed=seed, offset_ms=offset*10, case=case, gap_ms=gap*10,
                             policy=policy, outside_ms=0 if case == 'single' else outside[policy],
                             dispute_tick=None, lost_tick=None, withdrawn_ticks=0,
                             min_distance_m=4., peak_delta_a_mps2=1.))
        comparisons = pair(list(reversed(rows)), (1836,))
        self.assertEqual(len(comparisons), 18)
        for r in comparisons:
            conflict = r['case'] != 'single'
            self.assertEqual(r['camera_gain_ms'], 150 if conflict else 0)
            self.assertEqual(r['camera_gain_after_wait_ms'], r['camera_gain_ms'])
            self.assertEqual(r['net_gain_ms'], 130 if conflict else 0)
        with self.assertRaises(ValueError):
            pair(rows + rows[:1], (1836,))
        clean = next(r for r in rows if r['case'] == 'single' and r['policy'] == 'camera')
        clean['outside_ms'] = 10
        with self.assertRaisesRegex(ValueError, 'without a conflict'):
            pair(rows, (1836,))

    def test_rendered_conflict_after_five_control_steps(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(research, 'worker_camera', return_value=camera):
            for policy, used, outside in [('immediate', 5, 260), ('wait', 0, 300),
                                          ('camera', 5, 110), ('advance', 0, 150)]:
                job = (1836, -1, 'positive_first', 5, policy)
                trace = flight(job)
                row = measure(job, trace)
                self.assertEqual(row['withdrawn_ticks'], used)
                self.assertEqual(row['outside_ms'], outside)
                self.assertEqual(row['reaction_ms'], 0)
                self.assertEqual(row['frames'], 44)
                trace[DEADLINE+4]['received'].clear()
                with self.assertRaises(ValueError):
                    validate(job, trace)
