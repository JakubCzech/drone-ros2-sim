"""Simulation clock, latency sampling, camera budget and follow recovery."""
import unittest
from collections import defaultdict
from unittest.mock import patch

from drone_lab import latency_eval as study
from drone_lab.confirmation_schedule import ReceiptSchedule
from drone_lab.latency_schedule import BoundedReceipt, ModeReserve, ReserveSchedule, history_limit
from drone_lab.scene import Camera


def replay(camera, past=(8, 11, 13), future=(None, None, 10), *, duplicate=False,
           end=1275, offline=(), dispute=True):
    events = defaultdict(list)
    delays = iter(future)
    shots = []
    for i in range(1000, end+1):
        if camera.capture(i, i not in offline):
            shots.append(i)
            if i == 1100:
                events[1124].append((i, True))
                events[1125].append((i, not dispute))
            elif i != 1075:
                delay = past[(i-1000)//25] if i < 1100 else next(delays, 10)
                if delay is not None:
                    events[i+delay].append((i, True))
                    if duplicate:
                        events[i+delay+3].append((i, True))
        for stamp, visible in events[i]:
            camera.observe(stamp, visible)
        if camera.capture(i, True):
            raise AssertionError('Duplicate frame on repeated tick')
    return shots


class History(unittest.TestCase):
    def test_median_deviation_and_clipping(self):
        self.assertEqual(history_limit((8, 9)), 33)
        self.assertEqual(history_limit((19, 19, 19)), 25)
        self.assertEqual(history_limit((20, 24, 26)), 31)
        self.assertEqual(history_limit((31, 11, 13, 79)), 25)
        self.assertEqual(history_limit((29, 30, 31)), 33)

    def test_keep_first_copy_and_exclude_dispute(self):
        camera = BoundedReceipt(25)
        replay(camera, (20, 24, 26), duplicate=True, end=1125)
        self.assertEqual(camera.sample, (20, 24, 26))
        self.assertEqual(camera.limit, 31)
        self.assertIsNone(camera.delays[1100])
        camera.observe(1100, True)
        self.assertEqual(camera.limit, 31)

    def test_ignore_unknown_stamps_and_use_fallback(self):
        camera = BoundedReceipt(25)
        replay(camera, (None, 8, 12), end=1125)
        camera.observe(1074, True)
        self.assertNotIn(1074, camera.delays)
        self.assertEqual(camera.sample, (8, 12))
        self.assertEqual(camera.limit, 33)

    def test_frozen_before_future_arrives(self):
        for d in (4, 26, 31, None):
            camera = BoundedReceipt(25)
            replay(camera, (20, 24, 26), (d, 4, 10))
            self.assertEqual(camera.limit, 31)
            self.assertEqual(camera.sample, (20, 24, 26))

    def test_fixed_limit_and_legacy_equivalence(self):
        for limit in (25, 29, 33):
            self.assertEqual(replay(BoundedReceipt(25, limit=limit))[6], 1125+limit)
        for case in study.CASES.values():
            self.assertEqual(replay(BoundedReceipt(25, limit=33), future=case),
                             replay(ReceiptSchedule(25), future=case))

    def test_invalid_schedule(self):
        for period, limit in ((20, None), (25, 34), (25, 24)):
            with self.assertRaises(ValueError):
                BoundedReceipt(period, limit=limit)


class Reserve(unittest.TestCase):
    def test_control_mode_veto_and_request(self):
        for following, expected in ((True, 1200), (False, 1185)):
            camera = ModeReserve(25, following=lambda: following)
            shots = replay(camera, (27, 30, 32), (None, 20, 4))
            self.assertEqual(shots[8], expected)
            self.assertEqual(shots[-2:], [1250, 1275])

    def test_reallocate_two_slots_only_after_shortage(self):
        normal = list(range(1000, 1300, 25))
        self.assertEqual(replay(ReserveSchedule(25), dispute=False), normal)
        self.assertEqual(replay(ReserveSchedule(25))[5:],
                         [1125, 1150, 1175, 1185, 1217, 1250, 1275])
        self.assertEqual(replay(ReserveSchedule(25), future=(11, 4, 10))[5:],
                         [1125, 1137, 1168, 1200, 1225, 1250, 1275])

    def test_repeated_result_cannot_count_as_two(self):
        self.assertEqual(replay(ReserveSchedule(25), future=(28, None, None),
                                duplicate=True)[8:10], [1185, 1217])

    def test_cannot_see_report_on_current_capture_tick(self):
        # Second result at 11.68 s. Third arrives one tick before or on 11.85 s.
        for delay, fourth in ((9, 1200), (10, 1185)):
            self.assertEqual(replay(ReserveSchedule(25), future=(None, 18, delay))[8], fourth)

    def test_outage_and_reset(self):
        self.assertEqual(replay(ReserveSchedule(25), offline=(1185,))[8:10], [1200, 1225])
        for end in (1160, 1190):
            camera = ReserveSchedule(25)
            replay(camera, end=end)
            self.assertTrue(camera.capture(0, True))
            self.assertIsNone(camera.window)
            self.assertIsNone(camera.restore)
            self.assertFalse(camera.delays)
            self.assertFalse(camera.positive)
            self.assertEqual(camera.limit, 33)

    def test_spacing_and_fixed_budget(self):
        for past in study.HISTORIES.values():
            for future in study.CASES.values():
                shots = replay(ReserveSchedule(25), past, future)
                self.assertEqual(len(shots), 12)
                self.assertEqual(shots[-2:], [1250, 1275])
                self.assertTrue(all(10 <= b-a <= 33 for a, b in zip(shots, shots[1:])))


class Campaign(unittest.TestCase):
    def test_incomplete_group(self):
        self.assertEqual(len(set(study.jobs())), 486)
        with self.assertRaises(ValueError):
            study.compare([], study.SEEDS, study.HISTORIES)

    def test_rendered_pair_and_invalid_delivery(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(study.research, 'worker_camera', return_value=camera):
            for policy, expected in [('history', 1100), ('reserve', 700)]:
                job = (1892, 'fast', 'last_two_lost', policy)
                trace, limit, sample = study.flight(job)
                row = study.measure(job, trace, limit, sample)
                self.assertEqual(row['outside_ms'], expected)
                self.assertEqual(row['frames'], 44)
                self.assertEqual(row['withdrawn_ticks'], 0)
                trace[1125]['received'].clear()
                with self.assertRaises(ValueError):
                    study.measure(job, trace, limit, sample)

    def test_received_reports_can_outnumber_usable_confirmations(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(study.research, 'worker_camera', return_value=camera):
            for policy, expected in [('reserve', 850), ('mode', 700)]:
                job = (1892, 'medium', 'first_lost_slow_second', policy)
                trace, limit, sample = study.flight(job)
                self.assertEqual(trace[1184]['mode'], 'ACQUIRE')
                self.assertEqual(trace[1185]['captured'], int(policy == 'mode'))
                row = study.measure(job, trace, limit, sample)
                self.assertEqual(row['outside_ms'], expected)
