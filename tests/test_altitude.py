"""Reproducibility, sensor outages and estimator consistency for synthetic CF2X."""
import unittest

import numpy as np

from drone_lab.altitude import HOLDOUT, MODES, diagnostics, summarize
from drone_lab.control import DT, G
from drone_lab.experiment import simulate
from drone_lab.navigation import (ACC_STD, BARO_PERIOD, BIAS_DECAY, ErrorStateEKF,
                                  Navigation, Sample)
from drone_lab.research import BASELINE_PID, conditions
from drone_lab.scenarios import BARO_CASES, WIND_CASES, camera_off, gps_off, noisy, wind
from drone_lab.scene import Camera, Simulation


def stationary(baro=None, gps=None):
    return Sample(np.zeros(3), np.array([0., 0., G]), np.array([1., 0., 0., 0.]),
                  gps, 1., baro)


class TestAltimeter(unittest.TestCase):
    def test_signal_streams_paired_and_replayable(self):
        sim = Simulation()
        base, candidate, repeat = [Navigation(mode, 316) for mode in ('ekf', 'ekf_baro', 'ekf_baro')]
        for tick in range(21):
            for nav in (base, candidate, repeat):
                nav.read(sim, 'combined')
            b = candidate.sample
            for field in ('gyro', 'accel', 'orientation', 'gps'):
                np.testing.assert_array_equal(getattr(base.sample, field), getattr(b, field))
            self.assertIsNone(base.sample.baro)
            self.assertEqual(b.baro is not None, tick % BARO_PERIOD == 0)
            self.assertEqual(b.baro, repeat.sample.baro)
            self.assertIs(candidate.read(sim, 'combined'), candidate.state)
            self.assertIs(b, candidate.sample)
            sim.advance(np.zeros(4))

    def test_bias_learned_and_no_stale_innovations(self):
        ekf = ErrorStateEKF('ekf_baro')
        for i in range(401):
            gps = np.array([0., 0., .026]) if i % 10 == 0 else None
            ekf.step(stationary(.226 if i % BARO_PERIOD == 0 else None, gps), i)
        self.assertAlmostEqual(ekf.baro_bias, .2, delta=.04)
        self.assertAlmostEqual(ekf.p[2], .026, delta=.025)
        self.assertTrue(ekf.gps_accepted and ekf.baro_accepted)
        bias = ekf.baro_bias
        ekf.step(stationary(), 401)
        self.assertAlmostEqual(ekf.baro_bias, bias*BIAS_DECAY)
        for key in ('gps_innovation_z', 'gps_nis', 'gps_accepted',
                    'baro_innovation', 'baro_nis', 'baro_accepted'):
            self.assertIsNone(getattr(ekf, key))
        for i in range(402, 551):
            ekf.step(stationary(), i)
        self.assertTrue(np.isfinite(ekf.p).all())
        np.testing.assert_allclose(ekf.P, ekf.P.T, atol=1e-12)
        self.assertGreater(np.linalg.eigvalsh(ekf.P).min(), 0.)

    def test_faults_do_not_shift_random_streams(self):
        sim = Simulation()
        navs = [Navigation('ekf_baro', 600) for _ in range(3)]
        for tick in (0, 595, 600, 745, 750, 1095, 1100):
            sim.tick = tick
            for nav, scenario in zip(navs, ('combined', *BARO_CASES)):
                nav.read(sim, scenario)
                self.assertEqual(wind(scenario, sim.time), wind('combined', sim.time))
                self.assertEqual(nav.sample.scale, navs[0].sample.scale)
                np.testing.assert_array_equal(nav.sample.gps, navs[0].sample.gps)
            base, loss, step = (nav.sample.baro for nav in navs)
            self.assertEqual(loss, None if 600 <= tick < 750 else base)
            self.assertAlmostEqual(step-base, .4 if 600 <= tick < 1100 else 0.)

    def test_outliers_do_not_update_altitude_or_bias(self):
        for value in (np.nan, 30.):
            with self.subTest(value=value):
                ekf = ErrorStateEKF('ekf_baro')
                clean = ErrorStateEKF('ekf_baro')
                ekf.step(stationary(value, np.full(3, value)), 0)
                clean.step(stationary(), 0)
                self.assertFalse(ekf.gps_accepted)
                self.assertFalse(ekf.baro_accepted)
                self.assertEqual(ekf.rejected, 2)
                np.testing.assert_array_equal(ekf.p, clean.p)
                np.testing.assert_array_equal(ekf.P, clean.P)
                self.assertEqual(ekf.baro_bias, 0.)

    def test_imu_cross_covariance_integrates_one_acceleration_draw(self):
        ekf = ErrorStateEKF('ekf_imu')
        ekf.P[:] = 0.
        ekf.predict(stationary())
        self.assertAlmostEqual(ekf.P[2, 5], .5*DT*(DT*ACC_STD)**2, places=15)
        self.assertAlmostEqual(ekf.P[2, 2], (.5*DT**2*ACC_STD)**2, places=15)
        self.assertGreaterEqual(np.linalg.eigvalsh(ekf.P).min(), -1e-18)

    def test_wind_identical_across_ablations(self):
        for name in WIND_CASES:
            for t in (5., 6., 7.5, 8., 10., 11.):
                self.assertEqual(wind(name, t), wind('combined', t))
            self.assertEqual(gps_off(name, 6.), name in ('wind_gps', 'wind_sensors', 'combined'))
            self.assertEqual(noisy(name, 5.), name in ('wind_noise', 'wind_sensors', 'combined'))
            self.assertEqual(camera_off(name, 8.), name in ('wind_blackout', 'combined'))

    def test_incomplete_or_unpaired_campaign_rejected(self):
        rows = [dict(conditions(s), scenario='combined', estimator=mode)
                for s in HOLDOUT for mode in MODES]
        for bad in (rows[:-1], rows + rows[:1], rows[:-1] + [dict(rows[-1], noise=0.)]):
            with self.assertRaises(ValueError):
                summarize(bad)

    def test_baro_316_in_closed_loop(self):
        camera = Camera()
        self.addCleanup(camera.close)
        trace = simulate(camera, 'pid', duration=12., estimator='ekf_baro',
                         gains=BASELINE_PID, period=25, **conditions(316))
        stats = diagnostics(trace)
        self.assertLess(stats['alt_rmse'], .20)
        self.assertLess(stats['window_z_rmse'], .25)
        self.assertGreater(stats['follow_fraction'], .70)
        self.assertFalse(stats['violation'])
        self.assertTrue(all(r['gps_innovation_z_m'] is None for r in trace[600:750]))
        self.assertTrue(trace[750]['gps_accepted'])
        self.assertEqual(sum(r['baro_accepted'] is True for r in trace[600:750]), 30)
