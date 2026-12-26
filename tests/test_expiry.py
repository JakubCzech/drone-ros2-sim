"""Delayed results must never refresh a track or move a frozen deadline."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from drone_lab import research
from drone_lab.expiry_eval import (END, HORIZON, SERIES, START, TARGET, UP, evaluate,
                                   flight, jobs, latency_profile, replay, validate)
from drone_lab.freshness import CAPS, AgeAlarm
from drone_lab.loss_warning import Warning
from drone_lab.scene import Camera


def simulate_age(policy, notices=(), delivered=None):
    alarm = AgeAlarm(policy)
    emitted = []
    for t in range(80):
        accepted = 40 if delivered is not None and t >= delivered else 0
        if alarm.step(t, accepted, t if t in notices else None):
            emitted.append(t)
    return emitted


class AgeLimits(unittest.TestCase):
    def test_missing_notices_or_stale_captures_preserve_the_baseline(self):
        for k in CAPS:
            expected = [68] if k == 'fixed' else [55]
            for notices in ((), (0,), (25,), (27,), (56,)):
                self.assertEqual(simulate_age(k, notices), expected)

    def test_bounded_deferral_and_arrival_exactly_at_deadline(self):
        for k, limit in CAPS.items():
            self.assertEqual(simulate_age(k, (40,)), [limit])
            self.assertEqual(simulate_age(k, (40,), limit), [])
            self.assertEqual(simulate_age(k, (40,), limit+1), [limit])
            self.assertGreaterEqual(80-limit, 10)

    def test_later_notices_cannot_extend_first_deadline(self):
        self.assertEqual(simulate_age('pending130', (30, 56, 57, 60)), [58])
        self.assertEqual(simulate_age('pending130', (55, 61, 67)), [68])

    def test_out_of_order_capture_notices_and_reset_on_lost_lock(self):
        alarm = AgeAlarm('pending130')
        for t in range(40, 56):
            alarm.step(t, 0, {40: 40, 50: 25}.get(t))
        self.assertEqual(alarm.deadline, 68)
        self.assertFalse(alarm.step(56, None))
        self.assertIsNone(alarm.latest)
        self.assertIsNone(alarm.deadline)
        self.assertTrue(alarm.step(57, 2))

    def test_bad_stamps_and_unknown_policy(self):
        with self.assertRaises(ValueError):
            AgeAlarm('other')
        for args in [(9, 5, 7), (12, 5, None), (11, 4, 7), (11, 12, None),
                     (11, 5, -1), (11, 5, 12), (11, 5, 10.5)]:
            alarm = AgeAlarm('pending100')
            alarm.step(10, 5)
            with self.assertRaises(ValueError):
                alarm.step(*args)

    def test_model_crossing_is_independent_of_age_deferral(self):
        alarm = Warning(dict(intercept=0., coefficients={'peak': 1.}, threshold=.4))
        self.assertTrue(alarm.step(dict(age=56, peak=.8), age_limit=68))


class Replay(unittest.TestCase):
    @staticmethod
    def trace():
        rows = [(None, False)]*(END+HORIZON)
        for i in range(1060, 1140):
            rows[i] = (1060 if i < 1124 else 1100, i == TARGET)
        return rows

    def test_delayed_and_missing_metadata(self):
        rows = self.trace()
        for delay in (0, 1, 15):
            self.assertFalse(replay(rows, 'pending130', delay))
        for delay in (16, None):
            self.assertEqual(list(replay(rows, 'pending130', delay)), [1115])
        with self.assertRaises(ValueError):
            replay(rows, 'pending130', -1)

    def test_same_prefix_and_expired_pending_result(self):
        left, right = self.trace(), self.trace()
        right[1124:1140] = [(1060, False)]*16
        self.assertEqual(list(replay(right, 'pending130')), [1128])
        for policy in CAPS:
            a, b = [replay(trace, policy) for trace in (left, right)]
            self.assertEqual({k: v for k, v in a.items() if k < 1124},
                             {k: v for k, v in b.items() if k < 1124})

    def test_age_replays_the_original_monitor(self):
        rows = self.trace()
        monitor = Warning()
        old = []
        for i in range(START, END):
            accepted = rows[i][0]
            if monitor.step(None if accepted is None else dict(age=i-accepted)):
                old.append(i)
        self.assertEqual(old, [1115])
        self.assertEqual(list(replay(rows, 'age')), old)

    def test_delay_stream_is_paired_and_covers_a_shifted_exposure(self):
        for seed in (1744, 1747):
            clean = latency_profile(seed, 'normal')
            self.assertEqual(clean, latency_profile(seed, 'hidden'))
            for name, end in [('single', 1125), ('burst', 1150)]:
                damaged = latency_profile(seed, name)
                self.assertEqual(damaged[:1100], clean[:1100])
                self.assertTrue(all(v is None for v in damaged[1100:end]))
                self.assertEqual(damaged[end:], clean[end:])
                self.assertIsNone(damaged[1120])
        self.assertEqual(sum(len(jobs(k)) for k in SERIES), 234)
        with self.assertRaises(ValueError):
            jobs('unknown')

    def test_incomplete_or_ineffective_transport_fault_is_rejected(self):
        batch = []
        for series, seed, sign in jobs('single'):
            r = dict(series=series, seed=seed, scenario=sign, dropped=1,
                     target_tick=TARGET, violation=False, gate_breaches=0, min_distance=4.)
            batch.append((r, self.trace(), {1140: 'observation'}))
        validate(batch, 'single')
        with self.assertRaises(ValueError):
            validate(batch[:-1]+batch[:1], 'single')
        batch[0][0]['dropped'] = 0
        with self.assertRaises(ValueError):
            validate(batch, 'single')
        batch[0][0]['dropped'] = 1
        with TemporaryDirectory() as d:
            stats = evaluate(batch, 'single', Path(d))
            self.assertEqual(stats['recovery']['age']['hits'], 54)
            self.assertEqual(stats['recovery']['pending130']['hits'], 0)
            self.assertEqual(stats['pending130_recovery_notice_delay']['missing']['hits'], 54)
        batch[0][2].clear()
        with self.assertRaises(ValueError):
            validate(batch, 'single')

    def test_reference_1675_repeats_the_false_alarm_and_cancels_it(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(research, 'worker_camera', return_value=camera):
            report, samples, losses = flight(('reference', 1675, UP))
        self.assertEqual(losses, {1005: 'timeout'})
        self.assertEqual(list(replay(samples, 'age')), [980, 1115])
        self.assertEqual(list(replay(samples, 'pending130')), [980])
        self.assertEqual(report['target_delay_ticks'], 24)
        self.assertAlmostEqual(report['range_rmse'], .2719290003683817, places=5)
        self.assertFalse(report['violation'])

    def test_shifted_pair_is_captured_but_both_results_disappear(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(research, 'worker_camera', return_value=camera):
            report, samples, losses = flight(('burst', 1747, UP))
        self.assertEqual((report['target_tick'], report['dropped']), (1120, 2))
        self.assertIsNone(report['target_delay_ticks'])
        self.assertTrue(samples[1120][1] and samples[1145][1])
        self.assertFalse(any(stamp in (1120, 1145) for stamp, _ in samples))
        # The existing controller compares elapsed floating-point seconds.
        # 11.60 - 10.80 can fall just below .8, expiring on the next tick.
        self.assertEqual(losses[max(losses)], 'timeout')
        self.assertIn(max(losses)-1080, (80, 81))
        self.assertIn(1148, replay(samples, 'pending130'))
