"""Run in the ROS image. No network or clock assumptions in these tests."""
import unittest
from unittest.mock import Mock, patch

import pace


class DispatchTests(unittest.TestCase):
    def service(self, events, *, budget=4, retry=True, time=0):
        reader = object.__new__(pace.Reader)
        reader.executor = Mock()
        reader.budget = budget
        reader.retry = retry
        reader.packets, reader.samples, reader.ticks = [], [], []
        reader.late = reader.skipped = reader.foreign = 0
        notice = pace.Notice(1120, 'FOLLOW', 855)
        script = iter(events)

        def spin(timeout_sec):
            self.assertEqual(timeout_sec, 0)
            value = next(script)
            if value is not None:
                reader.packets.append((value, 'key', notice))

        reader.executor.spin_once.side_effect = spin
        with patch.object(pace, 'perf_counter_ns', return_value=time):
            reader.spin(1121, 0, {'key': notice})
        return reader

    def test_one_empty_call_can_separate_two_messages(self):
        events = [1, None, 2, None, 3, None, 4, 5]
        self.assertEqual(len(self.service(events, retry=False).samples), 1)
        self.assertEqual(len(self.service(events, budget=1, retry=False).samples), 1)
        self.assertEqual(len(self.service(events).samples), 4)

    def test_bounded_spin_attempts(self):
        self.assertEqual(self.service([None, None]).executor.spin_once.call_count, 2)
        reader = self.service([None, 1]*4)
        self.assertEqual(reader.executor.spin_once.call_count, 8)
        self.assertEqual(len(reader.samples), 4)

    def test_deadline_and_callback_bound_include_late_arrivals(self):
        expired = self.service([], time=pace.TICK)
        self.assertEqual(expired.skipped, 1)
        self.assertFalse(expired.samples)
        self.assertEqual(expired.ticks[0][-1], 1)
        batch = self.service([1, 2, 3, pace.TICK])
        self.assertEqual((len(batch.samples), batch.late), (3, 1))
        self.assertEqual(batch.ticks[0][3], 4)

    def test_budget_order_rotates_without_dropping_values(self):
        self.assertEqual(pace.budget_order(0), (3, 5, 8))
        self.assertEqual(pace.budget_order(1), (5, 8, 3))
        self.assertEqual(pace.budget_order(2), (8, 3, 5))
        self.assertEqual(pace.budget_order(3), (3, 5, 8))
        self.assertEqual({pace.budget_order(n)[0] for n in range(9)}, {3, 5, 8})


if __name__ == '__main__':
    unittest.main()
