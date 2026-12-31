"""Run with ROS 2 on the path. These tests do not open a network socket."""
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

    def test_drain_retry_and_deadline(self):
        self.assertEqual(len(self.service([1, None, 2, None, 3, None, 4]).samples), 4)
        expired = self.service([], time=pace.TICK)
        self.assertEqual((expired.skipped, expired.ticks[0][-1]), (1, 1))

    def test_trial_order_rotates_layouts_and_budgets(self):
        self.assertEqual(pace.trial_order(0), [('drain_first', 8), ('latest_first', 8)])
        self.assertEqual(pace.trial_order(1), [('latest_first', 8), ('drain_first', 8)])
        self.assertEqual(pace.BUDGETS_MS, (8,))
        self.assertEqual(pace.READERS['drain_first'], ('drain', 'single', 'latest'))
        self.assertEqual(pace.READERS['latest_first'], ('latest', 'single', 'drain'))
        self.assertEqual(pace.LAYOUTS, ('drain_first', 'latest_first'))
        self.assertGreaterEqual(pace.os.getloadavg()[0], 0)


if __name__ == '__main__':
    unittest.main()
