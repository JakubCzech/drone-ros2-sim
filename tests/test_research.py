import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from drone_lab.control import Pilot
from drone_lab.research import DEFAULT, GRID, TRAIN, VALIDATION, conditions, tune


class Research(unittest.TestCase):
    def test_scales_and_reset(self):
        pilot = Pilot(controller='pid')
        state = (np.array([0., 0., 2.6]), [1., 0., 0., 0.], np.zeros(3), np.zeros(3))
        for bad in ([2, 1, 1], [1, np.nan, 1], [1, 1]):
            with self.assertRaises(ValueError):
                pilot.regulator.set_scales(bad)
        pilot.regulator.set_scales([1.2, 1., 1.2])
        pilot.step(5., *state)
        pilot.step(4., *state)
        self.assertAlmostEqual(pilot.regulator.kp[0], 4.8)

    def test_holdout_rejects_unsafe_candidate(self):
        self.assertFalse(set(TRAIN) & set(VALIDATION))
        def fake(pool, jobs, out):
            return [dict(kp=p, ki=i, kd=d, score=1 if (p, i, d) == GRID[0] else 2,
                         violation=s in VALIDATION and (p, i, d) == GRID[0])
                    for _, (p, i, d), s in jobs]
        with tempfile.TemporaryDirectory() as d, patch('drone_lab.research.run_batch', fake):
            self.assertEqual(tune(None, Path(d)), DEFAULT)

    def test_sweep(self):
        cases = [conditions(i) for i in range(300, 372)]
        for field in ('scenario', 'light', 'delay_ticks', 'force_n', 'noise'):
            self.assertGreater(len({c[field] for c in cases}), 1)
