"""Simulation-only tests of the finite-depth receiver and its HOLD metadata."""
import unittest
from unittest.mock import patch

from drone_lab import backlog_eval as bench
from drone_lab.mode_backlog import Backlog, Notice, POLICIES, Receiver, Reporter, pause
from drone_lab.scene import Camera


def burst(policy, profile, recovery=1141, decision=1185):
    link = Backlog(policy, profile, decision)
    for t in range(1120, decision):
        link.advance(t)
        mode = ('FOLLOW' if t < 1125 or t >= recovery else
                'HOLD' if t < 1136 else 'ACQUIRE')
        link.publish(t, mode)
    link.advance(decision)
    link.needs_confirmation(1125)
    return link


class BacklogTests(unittest.TestCase):
    def test_metadata_is_held_without_extra_publications(self):
        reporter = Reporter()
        self.assertEqual(reporter.update(1120, 'FOLLOW'), Notice(1120, 'FOLLOW', None))
        self.assertEqual(reporter.update(1125, 'HOLD'), Notice(1125, 'HOLD', 1125))
        self.assertIsNone(reporter.update(1126, 'HOLD'))
        self.assertEqual(reporter.update(1130, 'HOLD').hold_start, 1125)
        self.assertIsNone(reporter.update(1134, 'ACQUIRE'))
        self.assertEqual(reporter.update(1141, 'FOLLOW').hold_start, 1125)
        self.assertEqual(reporter.update(1150, 'HOLD').hold_start, 1150)

    def test_short_hold_falls_out_of_single_element_queue(self):
        one = burst('latest', 'early').decision
        four = burst('drain', 'early').decision
        self.assertEqual((one['saw_hold'], four['saw_hold']), (False, True))
        self.assertEqual((one['overwritten'], four['overwritten']), (3, 0))
        self.assertEqual(one['last_mode'], four['last_mode'])

    def test_long_stall_recovers_history_without_replaying_hold(self):
        plain = burst('drain', 'long').decision
        tagged = burst('history', 'long').decision
        self.assertFalse(plain['knows_hold'])
        self.assertFalse(tagged['saw_hold'])
        self.assertTrue(tagged['knows_hold'])
        self.assertFalse(tagged['shift'])
        self.assertEqual(tagged['last_mode'], 'FOLLOW')
        self.assertEqual(tagged['taken_now'], 4)

    def test_four_slots_need_bounded_batch_at_decision(self):
        single = burst('single', 'tail', recovery=1176)
        batch = burst('drain', 'tail', recovery=1176)
        self.assertEqual((single.decision['age_ms'], batch.decision['age_ms']), (150, 50))
        self.assertTrue(single.decision['shift'])
        self.assertFalse(batch.decision['shift'])
        self.assertEqual((len(single.queue), len(batch.queue)), (2, 0))
        single.advance(1185)
        self.assertEqual(len(single.queue), 2)
        single.advance(1186)
        self.assertEqual(len(single.queue), 1)

    def test_replay_cannot_recover_a_stale_veto(self):
        for policy in POLICIES:
            link = burst(policy, 'replay', recovery=1195)
            self.assertTrue(link.decision['shift'])
        latest = burst('latest', 'replay', recovery=1176)
        drained = burst('drain', 'replay', recovery=1176)
        self.assertTrue(latest.decision['shift'])
        self.assertFalse(drained.decision['shift'])
        self.assertEqual(drained.decision['refused'], 1)

    def test_diagnostic_evidence_must_be_causal(self):
        reader = Receiver('history')
        for t, tag in [(1127, 1124), (1128, 1129), (1129, True), (1130, 1125.0)]:
            reader.accept(Notice(t, 'FOLLOW', tag), t+1)
            self.assertFalse(reader.snapshot(1125, t+1)['knows_hold'])
        reader.accept(Notice(1128, 'HOLD', 1125), 1131)
        reader.accept(Notice(1131, 'HOLD', 1125), 1131)
        self.assertFalse(reader.snapshot(1125, 1131)['knows_hold'])
        self.assertEqual(reader.inbox.rejected, 2)

    def test_reset_and_double_decision(self):
        link = burst('history', 'long')
        with self.assertRaises(ValueError):
            link.needs_confirmation(1125)
        link.advance(0)
        self.assertIsNone(link.decision)
        self.assertFalse(link.queue)
        self.assertIsNone(link.prior)
        self.assertIsNone(link.reader.last_report)
        self.assertIsNone(link.reporter.hold_start)
        self.assertIsNone(link.inbox.last)

    def test_pause_boundaries_and_invalid_config(self):
        self.assertEqual(pause('tail', 1184), (1168, 1184))
        for key in [('drain', 'later'), ('latest2', 'tail')]:
            with self.assertRaises(ValueError):
                Backlog(*key, 1185)

    def test_no_stall_and_no_false_hold_in_a_steady_stream(self):
        for policy in POLICIES:
            link = Backlog(policy, 'long', 1185)
            for t in range(1120, 1185):
                link.advance(t)
                link.publish(t, 'FOLLOW')
            link.advance(1185)
            link.needs_confirmation(1125)
            self.assertFalse(link.decision['knows_hold'])

    def test_incomplete_grid(self):
        self.assertEqual(len(set(bench.jobs())), 360)
        with self.assertRaises(ValueError):
            bench.compare([], bench.SEEDS, bench.CASES)

    def test_closed_loop_decision_and_uninterrupted_reference(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(bench.research, 'worker_camera', return_value=camera):
            key = (1975, 'edge90')
            reference = bench.mode_eval.trial((*key, 'd10', 'event'))
            for profile, policy, extra in [('open', 'latest', False), ('tail', 'single', True),
                                           ('tail', 'history', False)]:
                r, stream = bench.trial((*key, profile, policy))
                self.assertEqual(r['extra'], extra)
                self.assertEqual(r['frames'], 44)
                self.assertEqual(r['outside_ms'], 510)
                self.assertTrue(all(v['sent_tick'] < r['decision_tick'] for v in stream))
                if not extra:
                    for k in ('after_min_m', 'after_peak_mps2', 'fourth_capture_tick'):
                        self.assertEqual(r[k], reference[k])
