import unittest

import numpy as np

from drone_lab.planning import Occupancy, lookahead, cell, backproject


class Planning(unittest.TestCase):
    def test_detour_and_expiry(self):
        grid = Occupancy()
        a, b = (-1., 0., 2.5), (1., 0., 2.5)
        grid.insert([[0., 0., 2.5]], 1)
        path = grid.plan(a, b, 1)
        self.assertGreater(len(path), 9)
        self.assertFalse(set(map(cell, path)) & grid.blocked())
        self.assertIn(lookahead(path), path[1:4])
        self.assertFalse(grid.plan(a, b, 2))
        grid.insert([[0., 0., 0.]], 2.5)
        self.assertEqual(len(grid.plan(a, b, 2.5)), 9)
        self.assertFalse(grid.plan(a, b, 2.5, [3, 0]))
        self.assertFalse(grid.plan(a, (4., 0., 2.5), 2.5))

    def test_vertical_and_extrinsics(self):
        grid = Occupancy()
        grid.insert([[0., y, 2.] for y in np.arange(-3, 3.25, .25)], 1)
        path = grid.plan((-1., 0., 2.), (1., 0., 2.), 1)
        self.assertGreater(max(p[2] for p in path), 2.75)
        out = backproject(np.array([0., 0., 2.6]), np.eye(3), (0., 0., 5.5))
        np.testing.assert_allclose(out, (5.49, 0., 1.185), atol=.02)
