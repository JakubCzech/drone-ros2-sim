"""Simulated controller feedback to the camera after a disputed measurement."""
import unittest
from unittest.mock import patch

import numpy as np

from drone_lab import mode_eval as study
from drone_lab.mode_channel import Inbox, ModeChannel, ReceivingCamera, Sample
from drone_lab.scene import Camera


class TestInbox(unittest.TestCase):
    def test_no_evidence_cannot_veto_a_confirmation(self):
        receiver = Inbox(True)
        self.assertFalse(receiver.following(1125, 1185))
        receiver.receive(Sample(1124, 'FOLLOW'), 1125)
        self.assertFalse(receiver.following(1125, 1126))
        receiver.receive(Sample(1165, 'FOLLOW'), 1166)
        self.assertTrue(receiver.following(1125, 1185))
        self.assertFalse(receiver.following(1125, 1186))

    def test_invalid_same_tick_and_future_do_not_hide_a_valid_update(self):
        receiver = Inbox(True)
        for stamp, mode in [(False, 'HOLD'), (-1, 'FOLLOW'), (3., 'FOLLOW'),
                            (4, 'ARMED'), (6, 'FOLLOW'), (7, 'FOLLOW')]:
            receiver.receive(Sample(stamp, mode), 6)
        self.assertIsNone(receiver.last)
        self.assertEqual(receiver.rejected, 6)
        receiver.receive(Sample(5, 'ACQUIRE'), 6)
        self.assertEqual(receiver.last, Sample(5, 'ACQUIRE'))

    def test_duplicate_and_old_messages_survive_only_in_plain_control(self):
        for stamped in (False, True):
            receiver = Inbox(stamped)
            for stamp, mode in [(42, 'HOLD'), (42, 'FOLLOW'), (38, 'FOLLOW')]:
                receiver.receive(Sample(stamp, mode), 43)
            self.assertEqual(receiver.following(35, 44), not stamped)
            self.assertEqual(receiver.rejected, 2 if stamped else 0)


def simulate_channel(policy, fault, recovery, end=1185):
    channel = ModeChannel(policy, fault)
    for step in range(1120, end):
        channel.advance(step)
        mode = 'FOLLOW' if step < 1125 or step >= recovery else 'ACQUIRE'
        channel.publish(step, mode)
    channel.advance(end)
    return channel


class TestChannel(unittest.TestCase):
    def test_pilot_repeated_tick_and_rewind(self):
        link = ModeChannel('event', 'd30')
        pilot = study.ReportingPilot(channel=link, controller='pid', follow_xy=True)
        state = np.array([0., 0., 2.6]), np.array([1., 0., 0., 0.]), np.zeros(3), np.zeros(3)
        for t in (.1, .1, .2):
            pilot.step(t, *state)
        self.assertEqual(link.sent, 2)
        pilot.step(0., *state)
        self.assertIs(pilot.channel, link)
        self.assertEqual(link.queue, [(3, Sample(0, 'HOLD'))])
        self.assertEqual(link.sent, 1)
        self.assertTrue(pilot.follow_xy)

    def test_transport_delays_are_in_simulation_steps(self):
        for fault, delay in [('d10', 1), ('d30', 3), ('d50', 5), ('d100', 10)]:
            for offset in (-1, 0):
                c = simulate_channel('event', fault, 1185-delay-offset)
                self.assertEqual(c.needs_confirmation(1125), offset < 0)
                if offset == 0:
                    self.assertEqual(c.decision['age_ms'], delay*10)

    def test_restore_on_transition_or_heartbeat_not_both(self):
        c = simulate_channel('event', 'd30', 1180)
        self.assertEqual(c.sent, 8)  # Seven periodic plus leaving FOLLOW.
        self.assertFalse(c.needs_confirmation(1125))
        with self.assertRaises(ValueError):
            c.needs_confirmation(1125)
        for policy in ('plain', 'stamped', 'event'):
            c = simulate_channel(policy, 'd30', 1176)
            self.assertEqual(c.sent, 9 if policy == 'event' else 7)
            self.assertFalse(c.needs_confirmation(1125))

    def test_missed_heartbeat(self):
        for policy in ('plain', 'stamped', 'event'):
            c = simulate_channel(policy, 'miss', 1176)
            self.assertEqual(c.dropped, 1)
            self.assertEqual(c.needs_confirmation(1125), policy != 'event')

    def test_stale_and_missing_messages(self):
        for policy in ('plain', 'stamped', 'event'):
            for fault in ('blackout', 'replay'):
                c = simulate_channel(policy, fault, 1195)
                self.assertEqual(c.needs_confirmation(1125), policy != 'plain')
                self.assertEqual(c.inbox.rejected, int(policy != 'plain' and fault == 'replay'))

    def test_link_reset_clears_queued_and_delivered_modes(self):
        c = simulate_channel('event', 'd100', 1183)
        self.assertTrue(c.queue)
        c.needs_confirmation(1125)
        c.advance(0)
        self.assertIsNone(c.inbox.last)
        self.assertIsNone(c.decision)
        self.assertFalse(c.queue)
        self.assertEqual(c.sent, 0)
        self.assertIsNone(c.previous)

    def test_exchange_precedes_the_camera_but_not_the_control_step(self):
        events = []
        link = ModeChannel('event', 'd10', lambda packet, stamped: events.append(packet) or packet)
        camera = ReceivingCamera(channel=link)
        camera.capture(0, True)
        link.publish(0, 'HOLD')
        self.assertFalse(events)
        camera.capture(1, True)
        self.assertEqual(events, [Sample(0, 'HOLD')])
        self.assertFalse(camera.capture(1, True))
        self.assertEqual(link.delivered, 1)

    def test_invalid_strategy_or_fault(self):
        for args in [('bad', 'd10'), ('plain', 'd11')]:
            with self.assertRaises(ValueError):
                ModeChannel(*args)


class TestExperiment(unittest.TestCase):
    def test_grid_completeness(self):
        self.assertEqual(len(set(study.jobs())), 828)
        with self.assertRaises(ValueError):
            study.compare([], study.SEEDS, tuple(study.CASES))

    def test_real_render_replay_veto_and_stamped_recovery(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(study.research, 'worker_camera', return_value=camera):
            for policy, duration in [('plain', 1100), ('event', 700)]:
                row = study.trial((1934, 'last_two_lost', 'replay', policy))
                self.assertEqual(row['outside_ms'], duration)
                self.assertEqual(row['shifted'], policy == 'event')
                self.assertEqual(row['age_ms'], 650 if policy == 'plain' else 50)
                self.assertEqual(row['frames'], 44)
                self.assertEqual(row['withdrawn_ticks'], 0)
                self.assertGreaterEqual(row['after_min_m'], row['min_distance_m'])
                self.assertLessEqual(row['after_peak_mps2'], row['peak_delta_a_mps2']+1e-12)

    def test_transition_at_the_decision_deadline(self):
        camera = Camera()
        self.addCleanup(camera.close)
        with patch.object(study.research, 'worker_camera', return_value=camera):
            for policy in ('stamped', 'event'):
                row = study.trial((1934, 'edge10', 'd10', policy))
                self.assertEqual(row['local_mode'], 'FOLLOW')
                self.assertEqual(row['outside_ms'], 590)
                self.assertEqual(row['shifted'], policy != 'event')
