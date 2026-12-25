import unittest

import numpy as np

from drone_lab.association import ByteTracker, optical_point


class Association(unittest.TestCase):
    def test_confidence_occlusion_and_expiry(self):
        track = ByteTracker()
        one, two = (2, 0, 30, 60), (70, 0, 90, 60)
        self.assertFalse(track.update([(one, .2)], 0))
        track.update([(one, .8), (two, .6)], .1)
        a, b = track.update([(two, .9), ((6, 0, 34, 60), .6)], .2)
        self.assertEqual((a.id, b.id), (1, 2))
        track.update([((10, 0, 38, 60), .15)], .3)
        self.assertEqual(a.last, .3)
        before = a.box
        track.update([], .5)
        self.assertGreater(a.box[0], before[0])
        self.assertEqual(track.update([(two, .7)], .6)[1].id, 2)
        self.assertFalse(track.update([(one, .95)], 1.5))
        self.assertEqual(track.update([(one, .95)], 1.6)[0].id, 3)

    def test_depth(self):
        d = np.full((41, 61), 4.)
        d[20, 30] = np.inf
        self.assertEqual(optical_point(d, (20, 0, 40, 40), 30), (0., 0., 4.))
        d[:] = np.nan
        self.assertIsNone(optical_point(d, (20, 0, 40, 40), 30))

    def test_occluded_shrinking_box_never_inverts(self):
        from drone_lab.association import Track
        k = Track(1, (10, 10, 20, 20), 0.)
        k.x[4:] = (15, 15, -15, -15)
        k.predict(.6)
        a, b, c, d = k.box
        self.assertTrue(a < c and b < d)
