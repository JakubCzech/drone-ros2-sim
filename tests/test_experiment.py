import unittest
from types import SimpleNamespace

import numpy as np

from drone_lab.control import DT, Pilot, rotation
from drone_lab.experiment import CONTROLLERS, metrics
from drone_lab.navigation import Navigation, ErrorStateEKF, Sample
from drone_lab.px4_telemetry import coordinates
from drone_lab.regulators import Controller, dynamics, lqr_gain
from drone_lab.scenarios import camera_off, gps_off, wind
from drone_lab.scene import Simulation


class TestEKF(unittest.TestCase):
    def test_stationary_and_outlier(self):
        ekf = ErrorStateEKF()
        sample = Sample(np.zeros(3), np.array([0., 0., 9.81]), np.array([-1., 0., 0., 0.]),
                        None, 1.)
        for tick in range(120):
            ekf.step(sample, tick)
        sample.gps = np.full(3, 500.)
        ekf.step(sample, 120)
        self.assertEqual(ekf.rejected, 1)
        np.testing.assert_allclose(ekf.p, [0., 0., .026], atol=1e-8)
        np.testing.assert_allclose(ekf.P, ekf.P.T, atol=1e-12)
        self.assertGreater(np.linalg.eigvalsh(ekf.P).min(), 0.)

    def test_repeated_tick_has_no_second_correction(self):
        sim, nav = Simulation(), Navigation('ekf', 42)
        a = nav.read(sim, 'nominal')
        covariance = nav.filter.P.copy()
        self.assertIs(a, nav.read(sim, 'nominal'))
        np.testing.assert_array_equal(nav.filter.P, covariance)
        other = Navigation('ekf', 42)
        np.testing.assert_array_equal(other.read(sim, 'nominal')[0], a[0])
        self.assertFalse(np.array_equal(a[0], sim.data.qpos[:3]))

    def test_all_controllers_stabilize_with_gps_dropout(self):
        for name in CONTROLLERS:
            with self.subTest(controller=name):
                sim, nav, pilot = Simulation(), Navigation('ekf', 42), Pilot(controller=name)
                estimates, heights = [], []
                for i in range(1250):
                    state = nav.read(sim, 'combined')
                    if 600 <= i < 750:
                        self.assertIsNone(nav.sample.gps)
                    motors = pilot.step(sim.time, *state)
                    self.assertTrue(np.all(np.isfinite(motors)))
                    if i >= 500:
                        estimates.append(np.linalg.norm(state[0]-sim.data.qpos[:3]))
                        heights.append(sim.data.qpos[2])
                    sim.advance(motors, wind('combined', sim.time))
                self.assertLess(max(abs(np.array(heights)-2.6)), .4)
                self.assertLess(np.mean(estimates), .2)
                self.assertLess(np.linalg.norm(sim.data.qpos[:2]), .6)


class TestRegulators(unittest.TestCase):
    def test_lqr_stable(self):
        a, b = dynamics(DT)
        gain = lqr_gain(DT, 25., 4.)
        self.assertLess(max(abs(np.linalg.eigvals(a-np.outer(b, gain)))), 1.)

    def test_mpc_bounded_and_pid_antiwindup(self):
        err = np.array([100., -50., 42.])
        pid, mpc = Controller('pid', DT), Controller('mpc', DT)
        for _ in range(100):
            pid.command(err, np.zeros(3), True)
        np.testing.assert_allclose(pid.integral, 0.)
        cmd = mpc.command(err, np.zeros(3), True)
        self.assertTrue(np.all(np.abs(mpc.mpc.plan) <= [1.45, 1.45, 4.]))
        self.assertTrue(np.all(cmd*err > 0.))
        with self.assertRaises(ValueError):
            Controller('unknown', DT)

    def test_scenario_timing(self):
        self.assertTrue(camera_off('blackout', 8.))
        self.assertFalse(camera_off('blackout', 10.))
        self.assertFalse(gps_off('blackout', 6.))
        self.assertTrue(gps_off('combined', 7.))
        self.assertEqual(wind('nominal', 6.), 0.)
        self.assertLess(wind('wind', 11.1), 0.)

    def test_metrics_include_loss_and_exclude_takeoff(self):
        base = dict(distance_error_m=0., lateral_error_m=0., position_error_m=0., speed_m_s=0.)
        result = metrics([dict(base, time_s=t, altitude_error_m=z, mode=m)
                          for t, z, m in [(2., 90., 'HOLD'), (5., .3, 'HOLD'), (6., .4, 'FOLLOW')]])
        self.assertAlmostEqual(result['alt_rmse'], np.sqrt(.125))
        self.assertEqual(result['follow_fraction'], .5)


class TestPX4(unittest.TestCase):
    def test_ned_frd_to_enu_flu(self):
        pos = SimpleNamespace(x=1., y=2., z=-3., vx=4., vy=5., vz=6.)
        att = SimpleNamespace(roll=0., pitch=0., yaw=0., rollspeed=1., pitchspeed=2., yawspeed=3.)
        xyz, q, velocity, rates = coordinates(pos, att)
        np.testing.assert_allclose(xyz, [2, 1, 3])
        np.testing.assert_allclose(rotation(q)[:, 0], [0, 1, 0], atol=1e-12)
        np.testing.assert_allclose(rotation(q).T @ velocity, [4, -5, -6])
        np.testing.assert_allclose(rates, [1, -2, -3])
