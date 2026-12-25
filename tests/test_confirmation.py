"""A longer camera confirmation must never delay the pilot's own height gate."""
import unittest

from drone_lab.cadence import GAP, HeightRecovery
from drone_lab.confirmation_eval import SEEDS, VALIDATION, WINDOWS, jobs, summarize, timing
from drone_lab.experiment import simulate
from drone_lab.research import BASELINE_PID, conditions
from drone_lab.resume_eval import jitter
from drone_lab.scene import Camera


class Confirmation(unittest.TestCase):
    def test_invalid_windows(self):
        for n in (0, -1, 1.5, True, GAP):
            with self.assertRaises(ValueError):
                HeightRecovery(n)

    def test_consecutive_distinct_estimates_and_single_notification(self):
        gate = HeightRecovery(4)
        gate.step(0, 'FOLLOW', True)
        gate.step(1, 'HOLD', False)
        valid = (2, 3, 3, 4, 6, 7, 8, 9, 10)
        self.assertEqual([i for i in valid if gate.step(i, 'ACQUIRE', True)], [9])

    def test_relapse_restarts_confirmation_but_does_not_extend_timeout(self):
        gate = HeightRecovery(4)
        gate.step(0, 'FOLLOW', True)
        emitted = []
        for i in range(1, GAP+6):
            if gate.step(i, 'HOLD', i in (2, 3, 4) or i >= GAP-2):
                emitted.append(i)
        self.assertEqual(emitted, [])
        gate.step(90, 'FOLLOW', True)
        self.assertEqual([i for i in range(91, 102)
                          if gate.step(i, 'HOLD', i not in (91, 95))], [99])

    def test_already_relocked_and_rewind_cancel_pending_confirmation(self):
        gate = HeightRecovery(4)
        gate.step(100, 'FOLLOW', True)
        gate.step(101, 'HOLD', False)
        gate.step(102, 'ACQUIRE', True)
        self.assertFalse(gate.step(103, 'FOLLOW', True))
        self.assertFalse(any(gate.step(i, 'HOLD', True) for i in range(104, 110)))
        gate.step(110, 'FOLLOW', True)
        gate.step(111, 'HOLD', False)
        gate.step(112, 'HOLD', True)
        self.assertFalse(gate.step(0, 'HOLD', True))
        gate.step(1, 'FOLLOW', True)
        self.assertEqual([i for i in range(2, 9) if gate.step(i, 'HOLD', i > 2)], [6])


class ConfirmationMetrics(unittest.TestCase):
    @staticmethod
    def trace():
        return [dict(time_s=i/100, height_ok=i != 1, mode='FOLLOW' if i == 0 or i >= 30 else 'HOLD',
                     height_recovered=i == 5, resume_status='pair' if i == 6 else None,
                     captured=int(i in (6, 16)), observed_at_s=None, visible=False)
                for i in range(100)]

    def test_time_zero_is_independent_of_notice_and_missing_observations(self):
        trace = self.trace()
        stats = timing(trace)
        self.assertEqual(stats['reopened_s'], .02)
        self.assertEqual(stats['first_notice_s'], .05)
        self.assertEqual(stats['stable_s'], .28)
        self.assertIsNone(stats['fresh_pair_s'])
        self.assertEqual(stats['incomplete_pairs'], 0)
        trace[5]['height_recovered'] = False
        trace[6]['resume_status'] = None
        self.assertEqual(timing(trace)['stable_s'], .28)

    def test_unfinished_pair_relapse_and_timeout_are_distinct(self):
        trace = self.trace()
        trace[16]['captured'] = 0
        trace[10]['height_ok'] = False
        stats = timing(trace)
        for key in ('incomplete_pairs', 'early_signals', 'relapses'):
            self.assertEqual(stats[key], 1)
        trace[6]['resume_status'] = 'late'
        self.assertEqual(timing(trace)['late'], 1)
        self.assertEqual(timing(trace)['incomplete_pairs'], 0)
        self.assertIsNone(timing(trace[:50])['stable_s'])

    def test_pairing_and_missing_returns(self):
        self.assertFalse(set(SEEDS) & set(VALIDATION))
        rows = []
        for seed, delay, window in jobs(SEEDS):
            case = dict(conditions(seed), scenario='baro_mid_up')
            del case['delay_ticks']
            rows.append(dict(**case, notice_ticks=delay, confirm_ticks=window,
                             fixed_latency_ticks=None, reopened_s=6., frames=48, signals=1,
                             early_signals=0, relapses=0, pairs=1, singles=0, busy=0, late=0,
                             offline=0, incomplete_pairs=0, stale_results=0, gate_breaches=0,
                             min_distance=3.5, violation=False, alt_rmse=.1, range_rmse=.3,
                             follow_fraction=.8, stable_s=None if window==4 else .3, fresh_pair_s=None))
        stats = summarize(rows, SEEDS)
        self.assertEqual(len(stats), len(WINDOWS))
        self.assertEqual(stats['4']['stable_s']['matched'], 0)
        self.assertIsNone(stats['4']['stable_s']['median'])
        for bad in (rows[:-1], rows+[rows[0]], [dict(rows[0], reopened_s=6.1), *rows[1:]],
                    [dict(rows[0], noise=8.), *rows[1:]]):
            with self.assertRaises(ValueError):
                summarize(bad, SEEDS)

    def test_1235_three_valid_samples_do_not_trigger_a_four_sample_window(self):
        cam = Camera()
        self.addCleanup(cam.close)
        case = dict(conditions(1235), scenario='baro_mid_up', delay_ticks=jitter(1235).__getitem__)
        trace = simulate(cam, 'pid', duration=12., estimator='ekf_guard', gains=BASELINE_PID,
                         period=25, blackout=(0., 0.), sampling='resume', confirm_ticks=4, **case)
        stats = timing(trace)
        self.assertEqual(stats['reopened_s'], 9.67)
        self.assertAlmostEqual(stats['first_notice_s'], 9.95)
        self.assertEqual(stats['stable_s'], .41)
        self.assertEqual(stats['relapses'], 2)
        self.assertEqual(stats['early_signals'], 0)
        self.assertTrue(all(r['height_ok'] or r['mode'] != 'FOLLOW' for r in trace))
        self.assertGreaterEqual(min(r['distance_error_m']+4 for r in trace), 3.)
