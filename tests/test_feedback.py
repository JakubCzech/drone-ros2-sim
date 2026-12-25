"""Feedback decisions must be causal, local to one outage and independent of truth."""
from collections import Counter
import unittest

import numpy as np

from drone_lab.cadence import CADENCES, CaptureSchedule
from drone_lab.experiment import simulate
from drone_lab.feedback_eval import BOUNDARY_SEEDS, HIDDEN, SEEDS, jobs, summarize
from drone_lab.recovery_eval import OCCLUSION_SEEDS, REFERENCE, SEEDS as PREVIOUS, recovery
from drone_lab.research import BASELINE_PID, conditions
from drone_lab.scene import Camera, H, W


class FeedbackTiming(unittest.TestCase):
    def start(self):
        clock = CaptureSchedule.for_ros('feedback')
        self.assertTrue(clock.capture(0, True))
        self.assertTrue(clock.capture(100, True))
        return clock

    def test_order_and_missing_results(self):
        for messages, expected, capture in [
            ([], 'first_missing', True),
            ([(110, True)], 'first_missing', True),
            ([(100, False), (110, True)], 'first_negative', True),
            ([(110, False), (100, True)], 'second_negative', True),
            ([(100, True)], 'first_only', False),
            ([(110, True), (100, True)], 'both_positive', False),
        ]:
            with self.subTest(messages=messages):
                clock = self.start()
                self.assertTrue(clock.capture(110, True))
                for stamp, seen in messages:
                    clock.observe(stamp, seen)
                self.assertEqual(clock.capture(125, True), capture)
                self.assertEqual(clock.decision, expected)
                clock.observe(110, False)
                self.assertEqual([t for t in range(125, 176) if clock.capture(t, True)], [150, 175])

    def test_foreign_future_duplicate_and_old_messages(self):
        clock = self.start()
        clock.observe(0, True)
        clock.observe(110, False)  # frame not captured yet
        clock.observe(100, True)
        clock.observe(100, False)
        self.assertTrue(clock.capture(110, True))
        self.assertFalse(clock.capture(125, True))
        self.assertEqual(clock.decision, 'first_only')
        self.assertTrue(clock.capture(250, True))
        clock.observe(100, True)
        self.assertTrue(clock.capture(260, True))
        self.assertTrue(clock.capture(275, True))
        self.assertEqual(clock.decision, 'first_missing')

    def test_failed_read_late_callback_and_rewind(self):
        for tick, available, expected in [(110, False, [125, 150]),
                                          (117, True, [150]), (125, True, [150])]:
            clock = self.start()
            clock.observe(100, True)
            self.assertEqual(clock.capture(tick, available), available)
            self.assertEqual([t for t in range(tick+1, 151) if clock.capture(t, True)], expected)
            self.assertFalse(clock.pending)
        clock = self.start()
        clock.observe(100, True)
        self.assertTrue(clock.capture(110, True))
        self.assertTrue(clock.capture(126, True))
        self.assertIsNone(clock.decision)
        self.assertTrue(clock.capture(0, True))
        self.assertEqual([t for t in range(1, 151) if clock.capture(t, True)],
                         list(range(25, 151, 25)))

    def test_rewind_during_active_window(self):
        clock = self.start()
        clock.observe(100, True)
        clock.capture(110, True)
        clock.capture(0, True)
        clock.capture(100, True)
        clock.capture(110, True)
        self.assertTrue(clock.capture(125, True))
        self.assertEqual(clock.decision, 'first_missing')

    def test_short_outage_preserves_fixed_schedule(self):
        clock = CaptureSchedule.for_ros('feedback')
        self.assertEqual([t for t in range(151) if clock.capture(t, not 50 <= t < 100)],
                         [0, 25, 100, 125, 150])

    def test_exact_delivery_tick_is_too_late(self):
        class Marker:
            def image(self, t, position, quat, hidden=False):
                rgb = np.zeros((H, W, 3), dtype=np.uint8)
                if not hidden:
                    rgb[80:90, 145:155] = [255, 80, 0]
                return rgb

        for delay, reason, capture in [(14, 'second_negative', 1), (15, 'first_only', 0),
                                       (24, 'first_only', 0), (25, 'first_missing', 1)]:
            rows = simulate(Marker(), 'pid', 'nominal', 1079, 1.8, 'truth', period=25,
                            sampling='feedback', blackout=(.25, 1.25),
                            occlusion=(1.30, 1.40), delay_ticks=delay)
            self.assertEqual(rows[150]['cadence_decision'], reason)
            self.assertEqual(rows[150]['captured'], capture)
            self.assertTrue(rows[175]['captured'])
            self.assertEqual(sum(bool(r['cadence_decision']) for r in rows), 1)
            self.assertEqual(rows[125+delay]['observed_at_s'], 1.25)


class FeedbackStudy(unittest.TestCase):
    def test_crossed_design_and_unmatched_recoveries(self):
        self.assertFalse(set(SEEDS) & set((*REFERENCE, *PREVIOUS, *OCCLUSION_SEEDS, *BOUNDARY_SEEDS)))
        rows = []
        for seed, end, hidden, mode in jobs():
            rows.append(dict(conditions(seed), scenario='baro_mid_up', on_s=end, off_s=end-2.,
                             hidden_s=hidden, sampling=mode, frames=40, min_distance=3.3,
                             violation=False, gate_breaches=0, follow_fraction=.6,
                             range_rmse=.4, alt_rmse=.1, decision='first_only' if mode=='feedback' else None,
                             recovery_s=None if mode=='pair' else .3))
        cells = Counter((r['hidden_s'], r['delay_ticks'], r['noise'], r['on_s']) for r in rows)
        self.assertEqual(len(cells), len(HIDDEN)*27)
        self.assertEqual(set(cells.values()), {len(CADENCES)})
        result = summarize(rows)
        self.assertEqual(result['pair']['recovered'], 0)
        self.assertIsNone(result['pair']['median_recovery_s'])
        self.assertEqual(result['pair']['feedback_vs_this']['matched'], 0)
        self.assertIsNone(result['pair']['feedback_vs_this']['mean_delta_s'])
        for bad in (rows[:-1], rows+[rows[0]], [dict(rows[0], light=0.), *rows[1:]]):
            with self.assertRaises(ValueError):
                summarize(bad)

    def test_836_only_one_delivered_result_does_not_unlock_follow(self):
        camera = Camera()
        self.addCleanup(camera.close)
        trace = simulate(camera, 'pid', duration=12., estimator='ekf_guard', period=25,
                         gains=BASELINE_PID, sampling='feedback',
                         **dict(conditions(836), scenario='baro_mid_up'))
        self.assertEqual(trace[1025]['cadence_decision'], 'first_only')
        self.assertEqual(trace[1025]['captured'], 0)
        self.assertEqual(trace[1025]['mode'], 'ACQUIRE')
        self.assertEqual(recovery(trace, 10.)['locked_s'], 10.34)
        self.assertEqual(trace[1074]['mode'], 'FOLLOW')
        self.assertEqual(sum(r['captured'] for r in trace), 40)
        self.assertTrue(all(r['height_ok'] or r['mode'] != 'FOLLOW' for r in trace))
        self.assertGreaterEqual(min(r['distance_error_m']+4 for r in trace), 3.)
        self.assertTrue(all(1.8 < r['z_m'] < 3.4 for r in trace[500:]))
