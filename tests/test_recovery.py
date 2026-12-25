"""Camera timing, causal confirmation and deterministic recovery in the synthetic lane."""
from collections import Counter
import unittest

import numpy as np

from drone_lab.cadence import CaptureSchedule, POLICIES
from drone_lab.control import Pilot
from drone_lab.experiment import simulate
from drone_lab.recovery_eval import SEEDS, STABLE, jobs, recovery, summarize
from drone_lab.research import BASELINE_PID, conditions
from drone_lab.scene import Camera, H, W


def schedule(policy, gap):
    clock = CaptureSchedule.for_ros(policy)
    return [i for i in range(1200) if clock.capture(i, not gap[0] <= i < gap[1])]


class TestCadence(unittest.TestCase):
    def test_baselines_and_no_change_on_short_gap(self):
        self.assertEqual(schedule('standard', (0, 0)), list(range(0, 1200, 10)))
        for policy in POLICIES:
            self.assertEqual(schedule(policy, (0, 0)), list(range(0, 1200, 25)))
            self.assertEqual(schedule(policy, (800, 850)), schedule('fixed', (800, 850)))
        with self.assertRaises(ValueError):
            CaptureSchedule(15, 'pair')
        with self.assertRaises(ValueError):
            CaptureSchedule.for_ros('unknown')

    def test_first_recovered_frame_is_shared(self):
        for start in (735, 800, 865):
            end = start+200
            fixed, pair, burst = [schedule(mode, (start, end)) for mode in POLICIES]
            first = next(t for t in fixed if t >= end)
            self.assertEqual(len(pair), len(fixed))
            self.assertEqual(len(burst), len(fixed)+1)
            self.assertEqual(set(pair), set(fixed)-{first+25} | {first+10})
            self.assertEqual(set(burst), set(fixed) | {first+10})

    def test_repeated_tick_failed_request_and_simulation_reset(self):
        for policy in ('pair', 'burst'):
            clock = CaptureSchedule.for_ros(policy)
            self.assertTrue(clock.capture(0, True))
            self.assertFalse(clock.capture(0, True))
            self.assertTrue(clock.capture(100, True))
            self.assertFalse(clock.capture(110, False))
            self.assertTrue(clock.capture(125, True))
            self.assertFalse(clock.capture(126, True))
            self.assertTrue(clock.capture(0, True))
            self.assertFalse(clock.capture(10, True))
            self.assertTrue(clock.capture(25, True))

    def test_late_ros_callback_does_not_emit_catch_up_burst(self):
        clock = CaptureSchedule.for_ros('burst')
        self.assertTrue(clock.capture(0, True))
        self.assertTrue(clock.capture(100, True))
        self.assertTrue(clock.capture(123, True))
        self.assertFalse(clock.capture(125, True))
        self.assertTrue(clock.capture(150, True))


class TestRecovery(unittest.TestCase):
    def test_hidden_actor_is_not_a_camera_outage(self):
        class Recorder:
            def __init__(self):
                self.frames = []

            def image(self, t, position, quat, hidden=False):
                self.frames.append((round(t, 2), hidden))
                return np.zeros((H, W, 3), dtype=np.uint8)

        camera = Recorder()
        rows = simulate(camera, 'pid', 'nominal', 905, 1.8, 'truth', period=25,
                        blackout=(.25, 1.25), occlusion=(1.25, 1.45), sampling='burst')
        self.assertEqual(camera.frames, [(0., False), (1.25, True), (1.35, True),
                                         (1.50, False), (1.75, False)])
        self.assertFalse(rows[100]['camera_on'])
        self.assertTrue(rows[125]['camera_on'])
        self.assertTrue(rows[125]['captured'])
        self.assertEqual(rows[135]['observed_at_s'], 1.25)

    def test_no_credit_for_old_duplicate_or_transient_follow(self):
        rows = [dict(time_s=i/100, captured=i % 10 == 0, observed_at_s=.9,
                     mode='FOLLOW', visible=True, height_ok=True) for i in range(100, 180)]
        self.assertIsNone(recovery(rows, 1.)['ready_s'])
        for row in rows:
            row['observed_at_s'] = 1.
        self.assertIsNone(recovery(rows, 1.)['locked_s'])
        for row in rows[-STABLE:]:
            row['observed_at_s'] = 1.3
        self.assertEqual(recovery(rows, 1.)['recovery_s'], .30)
        rows[-1]['mode'] = 'HOLD'
        self.assertIsNone(recovery(rows, 1.)['locked_s'])

    def test_height_gate_precedes_confirmation(self):
        pilot = Pilot(follow_xy=True)
        zero = np.zeros(3)
        for tick, z, expected in [(0, 2.21, 'HOLD'), (10, 2.1, 'HOLD'),
                                  (20, 2.6, 'ACQUIRE'), (30, 2.6, 'FOLLOW')]:
            t = 5.+tick/100
            pilot.observe(t, 0., True, 0.)
            pilot.step(t, np.array([0., 0., z]), np.array([1., 0., 0., 0.]), zero, zero)
            self.assertEqual(pilot.mode, expected)

    def test_campaign_balances_shift_noise_and_delay_and_counts_misses(self):
        rows = []
        for seed, scenario, policy, gap in jobs(SEEDS):
            rows.append(dict(conditions(seed), scenario=scenario, sampling=policy,
                             off_s=gap[0], on_s=gap[1], frames=40, min_distance=3.4,
                             violation=False, gate_breaches=0, follow_fraction=.6,
                             range_rmse=.5, alt_rmse=.1, lateral_rmse=.3,
                             recovery_s=None if policy=='burst' else .45, confirmation_s=.25))
        cells = Counter((r['delay_ticks'], r['off_s'], r['noise']) for r in rows)
        self.assertEqual(len(cells), 27)
        self.assertEqual(set(cells.values()), {6})
        summary = summarize(rows)
        self.assertEqual(summary['burst']['recovered'], 0)
        self.assertIsNone(summary['burst']['median_recovery_s'])
        self.assertEqual(summary['burst']['matched_recoveries'], 0)
        with self.assertRaises(ValueError):
            summarize(rows[1:])
        with self.assertRaises(ValueError):
            summarize(rows+[rows[0]])
        rows[0]['light'] = 0.
        with self.assertRaises(ValueError):
            summarize(rows)

    def test_714_recover_with_two_new_frames_at_same_frame_count(self):
        camera = Camera()
        self.addCleanup(camera.close)
        traces = [simulate(camera, 'pid', duration=12., estimator='ekf_guard', period=25,
                           gains=BASELINE_PID, sampling=policy,
                           **dict(conditions(714), scenario='baro_mid_up'))
                  for policy in ('fixed', 'pair')]
        fixed, pair = traces
        self.assertEqual(fixed[:1010], pair[:1010])
        self.assertEqual(recovery(fixed, 10.)['locked_s'], 10.29)
        self.assertEqual(recovery(pair, 10.)['locked_s'], 10.14)
        for rows in traces:
            self.assertEqual(sum(r['captured'] for r in rows), 40)
            self.assertTrue(all(r['height_ok'] or r['mode']!='FOLLOW' for r in rows))
            self.assertGreaterEqual(min(r['distance_error_m']+4 for r in rows), 3.)
            self.assertTrue(all(1.8 < r['z_m'] < 3.4 for r in rows[500:]))
