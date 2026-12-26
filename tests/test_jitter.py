"""Reorder, simultaneous delivery and bounded scheduling in offline CF2X runs."""
import unittest
from unittest.mock import patch

from drone_lab import jitter_eval as study
from drone_lab.confirmation_schedule import ReceiptSchedule, SpreadSchedule
from drone_lab.scene import Camera


def captures(cls, delay=None, *, conflict=True, offline=(), duplicate=False):
    camera = cls(25)
    shots = []
    for i in range(126):
        if camera.capture(i, i not in offline):
            shots.append(i)
        if i == 24:
            camera.observe(0, True)
        if i == 25:
            camera.observe(0, not conflict)
        if delay is not None and i == 25+delay:
            camera.observe(25, True)
        if duplicate and i == 25+delay+1:
            camera.observe(25, True)
        if camera.capture(i, True):
            raise AssertionError('Repeated clock produced a frame')
    return shots


class Schedule(unittest.TestCase):
    def test_no_change_without_conflict(self):
        for cls in (SpreadSchedule, ReceiptSchedule):
            self.assertEqual(captures(cls, 4, conflict=False), [0, 25, 50, 75, 100, 125])

    def test_spread_evenly_and_restore(self):
        self.assertEqual(captures(SpreadSchedule, 28), [0, 25, 35, 67, 100, 125])

    def test_delivery_then_capture_and_slow_receiver_threshold(self):
        for delay, second, third in [(4, 35, 67), (10, 36, 68), (19, 45, 72),
                                     (20, 50, 75), (28, 58, 75)]:
            with self.subTest(delay=delay):
                expected = [0, 25, second, third, 100, 125]
                self.assertEqual(captures(ReceiptSchedule, delay), expected)
                self.assertEqual(captures(ReceiptSchedule, delay, duplicate=True), expected)

    def test_lost_or_very_late_packet_has_bounded_wait(self):
        for delay in (None, 33, 34, 49):
            self.assertEqual(captures(ReceiptSchedule, delay), [0, 25, 58, 75, 100, 125])

    def test_budget_and_spacing_between_grid_points(self):
        for delay in range(80):
            shots = captures(ReceiptSchedule, delay)
            self.assertEqual(len(shots), 6)
            self.assertEqual(shots[-2:], [100, 125])
            self.assertTrue(all(10 <= b-a <= 33 for a, b in zip(shots, shots[1:])))

    def test_outage_during_correction_or_delayed_slot(self):
        self.assertEqual(captures(ReceiptSchedule, 4, offline=(35,)), [0, 25, 50, 75, 100, 125])
        self.assertEqual(captures(ReceiptSchedule, 4, offline=(67,)), [0, 25, 35, 100, 125])
        self.assertEqual(captures(ReceiptSchedule, None, offline=(56,)), [0, 25, 75, 100, 125])

    def test_clock_rewind_during_both_phases(self):
        for end in (26, 36):
            camera = ReceiptSchedule(25)
            for i in range(end+1):
                camera.capture(i, True)
                if i == 24:
                    camera.observe(0, True)
                if i == 25:
                    camera.observe(0, False)
                if i == 29:
                    camera.observe(25, True)
            self.assertTrue(camera.capture(0, True))
            self.assertIsNone(camera.deadline)
            self.assertIsNone(camera.restore)
            self.assertIsNone(camera.ready)
            self.assertEqual(camera.next_tick, 25)


class Jitter(unittest.TestCase):
    def test_injection_follows_frame_order_without_leaking_service_time(self):
        hit = (0., True, 0.)
        for b, c in ((1135, 1167), (1158, 1175)):
            queue = study.transport(19, 4)
            self.assertEqual(queue(1075, 10, hit), ())
            self.assertEqual([d for d, _ in queue(1100, 10, hit)], [24, 25])
            for stamp, delay in ((1125, 19), (b, 4), (c, 10), (1200, 10)):
                self.assertEqual(queue(stamp, 10, hit), ((delay, hit),))

    def test_complete_matrix_and_independent_gains(self):
        rows = []
        self.assertEqual(len(set(study.jobs())), 300)
        for seed, a, b, policy in study.jobs((1849,)):
            times = dict(immediate=290, advance=600, spread=520, receipt=240)
            rows.append(dict(seed=seed, first_ms=a*10, second_ms=b*10, policy=policy,
                             outside_ms=times[policy], min_distance_m=3.5,
                             peak_delta_a_mps2=1., second_capture_tick=1135))
        pairs = study.compare(rows[::-1], (1849,))
        self.assertEqual(len(pairs), 25)
        self.assertTrue(all(p['gain_vs_114_ms'] == 360 and p['gain_vs_default_ms'] == 50
                            and p['spread_gain_ms'] == 80 and p['receipt_gain_ms'] == 280
                            for p in pairs))
        for bad in (rows[:-1], rows + rows[:1]):
            with self.assertRaises(ValueError):
                study.compare(bad, (1849,))

    def test_rendered_reversal_and_receipt(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(study.research, 'worker_camera', return_value=camera):
            for policy, expected in (('advance', 600), ('receipt', 240)):
                job = 1849, 19, 4, policy
                trace = study.flight(job)
                r = study.measure(job, trace)
                self.assertEqual(r['reversed_order'], policy == 'advance')
                self.assertEqual(r['first_used'], policy == 'receipt')
                self.assertEqual(r['recovery_ms'], expected)
                self.assertEqual(r['withdrawn_ticks'], 0)
                self.assertEqual(r['frames'], 44)
                trace[1144]['received'].clear()
                with self.assertRaises(ValueError):
                    study.measure(job, trace)
