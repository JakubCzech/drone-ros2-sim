"""Recovery depends only on a current height notification and prior exposure times."""
import unittest

import numpy as np

from drone_lab.cadence import CaptureSchedule, HeightRecovery
from drone_lab.experiment import simulate
from drone_lab.recovery_eval import recovery, STABLE
from drone_lab.research import BASELINE_PID, conditions
from drone_lab.resume_eval import jitter, jobs, SEEDS, stable_follow, summarize
from drone_lab.scene import Camera, H, W


class GateTests(unittest.TestCase):
    def test_requires_interrupted_follow_and_emits_once(self):
        gate = HeightRecovery()
        for tick, mode, ok in [(0, 'HOLD', False), (1, 'ACQUIRE', True), (2, 'HOLD', False),
                               (3, 'ACQUIRE', True), (4, 'FOLLOW', True), (5, 'HOLD', False),
                               (5, 'HOLD', True), (6, 'HOLD', False)]:
            self.assertFalse(gate.step(tick, mode, ok))
        self.assertTrue(gate.step(7, 'HOLD', True))
        self.assertFalse(gate.step(8, 'HOLD', True))

    def test_timeout_and_rewind_cancel_signal(self):
        for tick in (0, 181):
            gate = HeightRecovery()
            gate.step(100, 'FOLLOW', True)
            gate.step(101, 'HOLD', False)
            gate.step(150, 'HOLD', False)
            self.assertFalse(gate.step(tick, 'ACQUIRE', True))

    def test_advance_two_frames_without_replaying_duplicates(self):
        clock = CaptureSchedule.for_ros('resume')
        clock.capture(100, True)
        clock.height_recovered(112)
        self.assertTrue(clock.capture(113, True))
        self.assertEqual(clock.resume_status, 'pair')
        clock.height_recovered(112)
        clock.height_recovered(110)
        self.assertEqual([i for i in range(113, 150) if clock.capture(i, True)], [123, 148])
        clock.capture(0, True)
        clock.height_recovered(1)
        self.assertEqual([i for i in range(2, 30) if clock.capture(i, True)], [10, 20])

    def test_delivery_during_regular_capture_advances_only_second_frame(self):
        clock = CaptureSchedule.for_ros('resume')
        clock.capture(0, True)
        clock.capture(25, True)
        clock.height_recovered(22)
        self.assertFalse(clock.capture(27, True))
        self.assertEqual(clock.resume_status, 'single')
        self.assertEqual([i for i in range(28, 62) if clock.capture(i, True)], [35, 60])

    def test_unusable_signal_preserves_phase_and_outage_recovery(self):
        for stamp, online, reason in [(1, True, 'late'), (16, True, 'future'), (13, False, 'offline')]:
            clock = CaptureSchedule.for_ros('resume')
            clock.capture(0, True)
            clock.height_recovered(stamp)
            self.assertFalse(clock.capture(15, online))
            self.assertEqual(clock.resume_status, reason)
            self.assertTrue(clock.capture(25, True))
        clock.capture(125, True)
        clock.height_recovered(126)
        self.assertFalse(clock.capture(127, True))
        self.assertEqual(clock.resume_status, 'busy')
        self.assertTrue(clock.capture(135, True))
        clock.observe(125, True)
        self.assertFalse(clock.capture(150, True))
        self.assertEqual(clock.decision, 'first_only')

    def test_other_cadences_ignore_notifications(self):
        for name in ('standard','fixed','feedback','pair','burst'):
            clock = CaptureSchedule.for_ros(name)
            clock.capture(0, True)
            clock.height_recovered(11)
            self.assertEqual([i for i in range(12, 30) if clock.capture(i, True)],
                             [12, 22] if name == 'standard' else [25])


class RecoveryTrials(unittest.TestCase):
    def test_out_of_order_delivery_cannot_roll_back_the_pilot(self):
        class Blank:
            def image(self, *args, **kwargs):
                return np.zeros((H, W, 3), dtype=np.uint8)

        rows = simulate(Blank(), 'pid', 'nominal', 0, .45, 'truth', period=25, sampling='resume',
                        delay_ticks=lambda t: 28 if t == 0 else 1)
        self.assertIsNone(rows[25]['observed_at_s'])
        self.assertEqual(rows[26]['observed_at_s'], .25)
        self.assertEqual(rows[28]['observed_at_s'], .25)
        self.assertEqual(rows[28]['stale_results'], 1)
        self.assertEqual(jitter(1234), jitter(1234))
        self.assertNotEqual(jitter(1234), jitter(1235))

    def test_stable_follow_excludes_transient_and_height_failures(self):
        rows = [dict(time_s=i/100, mode='FOLLOW', height_ok=True) for i in range(2*STABLE)]
        rows[STABLE-1]['height_ok'] = False
        self.assertEqual(stable_follow(rows, 0.), .50)
        self.assertIsNone(stable_follow(rows, .51))
        rows[-1]['mode'] = 'HOLD'
        self.assertIsNone(stable_follow(rows, 0.))

    def test_empty_pairs_and_inconsistent_conditions(self):
        rows = []
        for s, mode, d in jobs(SEEDS):
            case = dict(conditions(s), scenario='baro_mid_up')
            del case['delay_ticks']
            rows.append(dict(**case, sampling=mode, notice_ticks=d, fixed_latency_ticks=None,
                             signals=0, reopened_s=None, pairs=0, singles=0, late=0, busy=0, offline=0,
                             frames=48, stale_results=0, gate_breaches=0, min_distance=3.1,
                             violation=False, range_rmse=.4, alt_rmse=.1, follow_fraction=.7))
        stats = summarize(rows)['resume_10ms']
        self.assertEqual(stats['interrupted'], 0)
        self.assertIsNone(stats['stable_s']['mean_delta'])
        for bad in (rows[:-1], rows + [rows[0]], [dict(rows[0], noise=100), *rows[1:]],
                    [dict(rows[0], reopened_s=6.), *rows[1:]]):
            with self.assertRaises(ValueError):
                summarize(bad)

    def test_1099_closed_loop(self):
        cam = Camera()
        self.addCleanup(cam.close)
        trace = simulate(cam, 'pid', duration=12., estimator='ekf_guard', gains=BASELINE_PID,
                         period=25, sampling='resume', **dict(conditions(1099), scenario='baro_mid_up'))
        self.assertEqual(trace[1030]['mode'], 'HOLD')
        self.assertTrue(trace[1040]['height_recovered'])
        self.assertEqual(trace[1041]['resume_status'], 'pair')
        self.assertTrue(trace[1041]['captured'] and trace[1051]['captured'])
        self.assertEqual(recovery(trace, 10.)['recovery_s'], .63)
        self.assertEqual(stable_follow(trace, 10.4), .23)
        self.assertEqual(sum(r['captured'] for r in trace), 41)
        self.assertTrue(all(r['height_ok'] or r['mode'] != 'FOLLOW' for r in trace))
        self.assertGreaterEqual(min(r['distance_error_m']+4 for r in trace), 3.)
        self.assertTrue(all(1.8 < r['z_m'] < 3.4 for r in trace[500:]))
