import unittest

from drone_lab.mission import Mission


class Sortie(unittest.TestCase):
    def fly(self):
        m = Mission(5)
        home = (1, 2, .1)
        self.assertEqual(m.step(0, home, True, False, False), (home, None))
        self.assertEqual(m.step(2, home, True, False, False)[1], 'offboard')
        self.assertEqual(m.step(3, home, True, False, True)[1], 'arm')
        self.top = m.step(4, home, True, True, True)[0]
        self.assertEqual(m.state, 'ASCEND')
        m.step(10, self.top, True, True, True)
        self.assertEqual(m.state, 'HOVER')
        return m

    def test_return_land_and_no_restart(self):
        m = self.fly()
        move = (1, 3, 2.7)
        self.assertEqual(m.step(11, self.top, True, True, True, move)[0], move)
        self.assertEqual(m.step(12, move, True, True, True, (20, 3, 2.7))[0], move)
        self.assertEqual(m.step(15, move, True, True, True)[0], self.top)
        self.assertEqual(m.step(17, self.top, True, True, True)[1], 'land')
        m.step(20, self.top, True, False, False)
        self.assertEqual(m.state, 'DONE')
        self.assertEqual(m.step(30, self.top, True, False, False), (None, None))

    def test_faults(self):
        for fault in [((0, 0, 2), False, True), ((9, 0, 2), True, True),
                      ((0, 0, 2), True, False), ((0, 0, float('nan')), True, True)]:
            m = self.fly()
            p, ok, offboard = fault
            self.assertEqual(m.step(11, p, ok, True, offboard), (None, 'land'))
            self.assertEqual(m.state, 'ABORT')

    def test_planner_loss_brakes_and_preserves_altitude(self):
        m = self.fly()
        m.planned = True
        p = (1., 2.5, 2.45)
        self.assertEqual(m.step(11, p, True, True, True)[0], (1., 2.5, 2.7))
        m.step(15, p, True, True, True)
        self.assertEqual(m.state, 'RETURN')
        self.assertEqual(m.step(18, p, True, True, True)[0], (1., 2.5, 2.7))
        self.assertEqual(m.step(46, p, True, True, True), (None, 'land'))
