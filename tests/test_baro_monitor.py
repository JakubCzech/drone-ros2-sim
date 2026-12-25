"""Fault detection on synthetic measurements, with labels kept outside the filter."""
from collections import Counter
from types import SimpleNamespace
import unittest

import numpy as np

from drone_lab.baro_monitor import StepMonitor
from drone_lab.altitude import diagnostics
from drone_lab.control import G
from drone_lab.experiment import simulate
from drone_lab.fault_eval import SEEDS, event, jobs, summarize
from drone_lab.navigation import ErrorStateEKF, Navigation, Sample
from drone_lab.research import BASELINE_PID, conditions
from drone_lab.scene import Camera
from drone_lab.scenarios import STEP_CASES, baro_reading, camera_off, gps_off, noisy, wind


def sample(tick, step=0.):
    return Sample(np.zeros(3), np.array([0., 0., G]), np.array([1., 0., 0., 0.]),
                  np.array([0., 0., .026]) if tick % 10 == 0 else None, 1.,
                  .026+step if tick % 5 == 0 else None)


class TestBaroMonitor(unittest.TestCase):
    def test_matched_response_with_feedback_and_two_measurements(self):
        monitor = StepMonitor(1)
        h, s, k = np.ones((1, 1)), np.array([[.25]]), np.array([[.5]])
        monitor.observe(np.array([.6]), h, s, k, h, pressure=True)
        # After the first correction the unit pressure step contributes +0.5
        # to the state. Its signature on an unbiased position sensor is -0.5.
        monitor.observe(np.array([-.3]), h, s, k, h, pressure=False)
        self.assertAlmostEqual(monitor.energy[0], 5.)
        self.assertAlmostEqual(monitor.cross[0], 3.)
        self.assertAlmostEqual(monitor.response[0, 0], .25)
        monitor.predict(np.array([[2.]]))
        self.assertAlmostEqual(monitor.response[0, 0], .5)

    def test_single_gated_spike_is_not_a_persistent_fault(self):
        ekf = ErrorStateEKF('ekf_guard')
        for tick in range(450):
            ekf.step(sample(tick, 500. if tick == 350 else 0.), tick)
            self.assertFalse(ekf.monitor.alarm)
        self.assertEqual(ekf.rejected, 1)
        self.assertGreater(ekf.monitor.count, ekf.monitor.WINDOW)
        self.assertTrue(np.isfinite(ekf.monitor.score))

    def test_missing_or_nonfinite_pressure_clears_evidence(self):
        for missing in (None, np.nan):
            ekf = ErrorStateEKF('ekf_guard')
            for tick in range(15):
                ekf.step(sample(tick, .4), tick)
            self.assertEqual(ekf.monitor.count, 3)
            m = sample(15)
            m.baro = missing
            ekf.step(m, 15)
            self.assertEqual(ekf.monitor.count, 0)
            self.assertEqual(ekf.monitor.score, 0.)
            self.assertFalse(ekf.monitor.alarm)

    def test_isolation_selects_uncontaminated_filter_until_reset(self):
        for sign in (-1., 1.):
            nav = Navigation('ekf_guard', 16)
            reference = ErrorStateEKF()
            primary = ErrorStateEKF('ekf_baro')
            nav.sensors.read = lambda sim, _: sample(sim.tick, sign*.4 if 100 <= sim.tick < 175 else 0.)
            first = None
            for tick in range(230):
                sim = SimpleNamespace(tick=tick)
                state = nav.read(sim, 'nominal')
                expected = reference.step(nav.sample, tick)
                base = primary.step(nav.sample, tick)
                if nav.monitor.alarm:
                    if first is None:
                        first = tick
                    self.assertGreater(sign*nav.monitor.shift_m, 0.)
                    self.assertIsNone(nav.backup)
                    np.testing.assert_array_equal(state[0], expected[0])
                    np.testing.assert_array_equal(nav.filter.P, reference.P)
                else:
                    self.assertIsNone(first)
                    np.testing.assert_array_equal(state[0], base[0])
                before = nav.monitor.count
                self.assertIs(state, nav.read(sim, 'nominal'))
                self.assertEqual(nav.monitor.count, before)
            self.assertIsNotNone(first)
            self.assertTrue(100 <= first < 175)
            self.assertFalse(Navigation('ekf_guard', 16).monitor.alarm)


class TestFaultCampaign(unittest.TestCase):
    def test_605_closed_loop_recovers_from_pressure_step(self):
        camera = Camera()
        self.addCleanup(camera.close)
        case = dict(conditions(605), scenario='baro_step')
        metrics = {}
        for mode in ('ekf_baro', 'ekf_guard'):
            trace = simulate(camera, 'pid', duration=12., estimator=mode,
                             gains=BASELINE_PID, period=25, **case)
            metrics[mode] = diagnostics(trace)
        self.assertAlmostEqual(metrics['ekf_baro']['alt_rmse'], .2603, delta=.015)
        self.assertLess(metrics['ekf_guard']['alt_rmse'], .12)
        self.assertGreater(metrics['ekf_guard']['follow_fraction'], .65)
        self.assertFalse(metrics['ekf_guard']['violation'])
        alarm = next(r for r in trace if r['baro_alarm'])
        self.assertTrue(6. <= alarm['time_s'] < 7.5)
        self.assertIsNone(alarm['baro_accepted'])
        self.assertTrue(trace[-1]['baro_alarm'])

    def test_scenarios_isolate_pressure(self):
        for name, (start, shift) in STEP_CASES.items():
            self.assertEqual(baro_reading(name, start-.05, 1.), 1.)
            self.assertEqual(baro_reading(name, start, 1.), 1.+shift)
            self.assertEqual(baro_reading(name, 11., 1.), 1.)
            for f in (wind, camera_off, gps_off, noisy):
                for t in (5., 6., 7.5, 8., 10., 11.):
                    self.assertEqual(f(name, t), f('combined', t))

    def test_no_credit_for_early_or_late_events(self):
        for t, label in [(5., 'premature'), (6.5, 'detected'), (11., 'late'), (None, 'miss')]:
            trace = [dict(time_s=t, baro_alarm=t is not None, step_score=5., baro_accepted=t is None)]
            for mode in ('ekf_guard', 'ekf_baro'):
                r = event(trace, 'baro_mid_up', mode)
                self.assertEqual(r['status'], label)
                self.assertEqual(r['delay_s'], 0. if label == 'detected' else None)
                self.assertEqual(event(trace, 'combined', mode)['status'],
                                 'false_alarm' if t is not None else 'clear')

    def test_balanced_design_paired_by_seed(self):
        rows = []
        for seed, scenario, mode in jobs():
            rows.append(dict(conditions(seed), scenario=scenario, estimator=mode,
                             violation=False, min_distance=3.1, status='clear',
                             alt_rmse=.1 if mode == 'ekf_guard' else .2, range_rmse=.3,
                             estimate_z_rmse=.1, coverage_2sigma=.9, follow_fraction=.7))
        self.assertEqual(len(rows), 6*len(SEEDS))
        table = Counter((r['scenario'], r['noise'], r['delay_ticks'])
                        for r in rows if r['scenario'] != 'combined')
        self.assertEqual(len(table), 54)
        self.assertEqual(set(table.values()), {2})
        summary = summarize(rows)
        self.assertAlmostEqual(summary['fault']['alt_rmse_delta'], -.1)
        self.assertEqual(summary['fault']['alt_rmse_lower'], 54)
        with self.assertRaises(ValueError):
            summarize(rows[1:])
        with self.assertRaises(ValueError):
            summarize(rows+[rows[0]])
        rows[0]['light'] = .1
        with self.assertRaises(ValueError):
            summarize(rows)
