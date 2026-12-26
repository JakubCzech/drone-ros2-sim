"""FOLLOW loss warnings are advisory, causal, and evaluated per event."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from drone_lab import research
from drone_lab.loss_warning import AGE_LIMIT, HORIZON, INPUTS, History, Warning, fit, score, threshold
from drone_lab.risk_eval import (
    END, SPLITS, START, aggregate, collect, evaluate, examples, jobs, learn, match,
    paired_changes, replay, validate, validate_models, warnings,
)
from drone_lab.scene import Camera


def sample(stamp, ratio=None, *, switched=False):
    return (stamp, ratio, .3, -.4, .1, .2, -.6, .05, 2., -.3, switched)


class Measurements(unittest.TestCase):
    def test_one_residual_per_exposure_and_clear_on_loss(self):
        history = History()
        a = history.step(30, *sample(10, .75))
        b = history.step(31, *sample(10, .75))
        c = history.step(32, *sample(25, .25))
        self.assertEqual((a['age'], b['age'], c['age']), (20, 21, 7))
        self.assertEqual(a['evidence'], b['evidence'])
        self.assertAlmostEqual(c['evidence'], .30)
        self.assertAlmostEqual(c['spread'], .25)
        self.assertIsNone(history.step(33, *sample(None)))
        d = history.step(34, *sample(34, .12))
        self.assertEqual((d['peak'], d['spread'], d['evidence']), (.12, 0., 0.))

    def test_bounded_memory_and_handover_score(self):
        history = History()
        for tick, value in enumerate((.9, .3, .2, .4, .1)):
            row = history.step(tick, *sample(tick, value))
        self.assertEqual(row['peak'], .4)
        self.assertAlmostEqual(row['projected'], 2.)
        self.assertAlmostEqual(row['gap'], .1)
        self.assertAlmostEqual(row['imu_projected'], .05)
        self.assertEqual(row['step'], -2.)
        self.assertEqual(history.step(5, *sample(5, switched=True))['step'], 0.)
        self.assertEqual(set(row), set(INPUTS['backup']))

    def test_invalid_timestamps_and_measurements(self):
        for t, data in [(13, sample(11)), (11, sample(12)), (11, sample(4)),
                        (11, sample(8, float('nan'))), (11, sample(8, -.1)),
                        (11, (*sample(8)[:7], float('inf'), 2., 0., False))]:
            history = History()
            history.step(10, *sample(5))
            with self.assertRaises(ValueError):
                history.step(t, *data)

    def test_future_observations_and_labels_do_not_change_past_decisions(self):
        old = [sample(i) if i < 510 else sample(509) for i in range(END+HORIZON)]
        new = old[:600]+[sample(None)]*(len(old)-600)
        _, left, _ = replay(({}, old, {}))
        _, right, _ = replay(({}, new, {600: 'height'}))
        self.assertEqual(left[:600], right[:600])
        self.assertEqual(warnings(left, None), [509+AGE_LIMIT])
        self.assertEqual(warnings(right, None), [509+AGE_LIMIT])


class Calibration(unittest.TestCase):
    def test_training_includes_tail_and_only_the_next_loss(self):
        x = [None]*(END+HORIZON)
        for t in (START-1, 549, 550, 590, 591, 610, END-1, END):
            x[t] = t
        losses = {600: 'height', 630: 'height', END+HORIZON-1: 'innovation'}
        self.assertEqual(dict(examples(x, losses)),
                         {549: 0, 550: 1, 590: 1, 591: 0, 610: 1, END-1: 1})

    def test_finite_fit_even_for_constant_feature(self):
        data = [dict(peak=i/10, age=0.) for i in range(10)]
        model = fit(data, [0]*5+[1]*5, ('peak', 'age'))
        self.assertGreater(score(model, data[-1]), score(model, data[0]))
        self.assertEqual(model['coefficients']['age'], 0.)
        with self.assertRaises(ValueError):
            fit(data, [0]*10, ('age',))
        with self.assertRaises(ValueError):
            fit([dict(x=0.), dict(x=float('nan'))], [0, 1], ('x',))

    def test_strict_cutoff_ties_and_small_sets(self):
        for values in ([1.], [1., 1., 2.], list(range(44)), [1.]*22):
            t = threshold(values)
            self.assertLessEqual(sum(v > t for v in values), len(values)//10)
        self.assertEqual(threshold(list(range(44))), 39)
        for values in ([], [float('inf')]):
            with self.assertRaises(ValueError):
                threshold(values)

    def test_rearming_after_ten_low_steps_or_loss_and_shared_age_rule(self):
        alarm = Warning(dict(intercept=0., coefficients={'peak': 1.}, threshold=.8))
        low, high = dict(age=5, peak=.8), dict(age=5, peak=.81)
        self.assertTrue(alarm.step(high))
        for _ in range(9):
            self.assertFalse(alarm.step(low))
        self.assertFalse(alarm.step(high))
        for _ in range(10):
            self.assertFalse(alarm.step(low))
        self.assertTrue(alarm.step(dict(age=AGE_LIMIT, peak=0.)))
        self.assertFalse(alarm.step(None))
        self.assertTrue(alarm.step(high))

    def test_partitions_and_completeness(self):
        for key in ('train', 'calibration'):
            self.assertTrue(set(SPLITS[key]).isdisjoint(SPLITS['test']))
        self.assertTrue(set(SPLITS['train']).isdisjoint(SPLITS['calibration']))
        self.assertLess(set(SPLITS['outage']), set(SPLITS['test']))
        self.assertEqual(SPLITS['test'], SPLITS['control'])
        self.assertEqual({s for _, _, s, _ in jobs('control')}, {'combined'})
        self.assertEqual(sum(len(jobs(k)) for k in (*SPLITS, 'reference')), 292)
        rows = [(dict(split=s, seed=k, scenario=c, mode=m), [None]*(END+HORIZON), {})
                for s, k, c, m in jobs('reference')]
        validate(rows, 'reference')
        for wrong in (rows[:-1], rows+[rows[0]], rows[1:]+[rows[1]]):
            with self.assertRaises(ValueError):
                validate(wrong, 'reference')
        rows[0][1].pop()
        with self.assertRaises(ValueError):
            validate(rows, 'reference')

    def test_saved_model_schema_rejects_unknown_or_nonfinite_inputs(self):
        fields = dict(INPUTS, forecast=('imu_projected',))
        models = {name: dict(intercept=0., threshold=.2, coefficients=dict.fromkeys(names, 1.))
                  for name, names in fields.items()}
        bundle = dict(age_limit=AGE_LIMIT, models=models)
        validate_models(bundle)
        models['backup']['threshold'] = float('nan')
        with self.assertRaises(ValueError):
            validate_models(bundle)
        models['backup']['threshold'] = 1.
        models['backup']['coefficients']['future'] = .1
        with self.assertRaises(ValueError):
            validate_models(bundle)

    def test_calibration_uses_only_clear_flights_and_keeps_original_training(self):
        def cases(split):
            for index, (s, k, c, m) in enumerate(jobs(split)):
                history = History()
                data = [None]*(END+HORIZON)
                data[500] = history.step(500, *sample(488, .1))
                data[501] = history.step(501, *sample(501, .5))
                if index % 2:
                    data[501]['imu_projected'] = -5.
                losses = {511: 'height'} if index % 2 else {}
                yield dict(split=s, seed=k, scenario=c, mode=m), data, losses

        training, calibration = list(cases('train')), list(cases('calibration'))
        bundle = learn(training, calibration)
        validate_models(bundle)
        self.assertEqual((bundle['samples'], bundle['positives']), (108, 54))
        self.assertEqual(bundle['clear_calibration_flights'], 27)
        self.assertAlmostEqual(bundle['models']['forecast']['threshold'], -.05)
        with self.assertRaises(ValueError):
            learn(training, training)


class Evaluation(unittest.TestCase):
    def test_control_series_removes_stale_event_rows(self):
        flights = []
        for split, seed, scene, mode in jobs('control'):
            report = dict(split=split, seed=seed, scenario=scene, mode=mode,
                          correction_tick=None, min_distance=4., violation=False, gate_breaches=0)
            data = [None]*(END+HORIZON)
            data[START] = History().step(START, *sample(START))
            flights.append((report, data, {}))
        fields = dict(INPUTS, forecast=('imu_projected',))
        models = {k: dict(intercept=0., threshold=1., coefficients=dict.fromkeys(v, 0.))
                  for k, v in fields.items()}
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            paths = [out/'control-alerts.csv', out/'control-losses.csv']
            for path in paths:
                path.write_text('old data\n')
            stats = evaluate(flights, 'control', dict(models=models, age_limit=AGE_LIMIT), out)
            self.assertEqual(stats['clear_flights'], 54)
            self.assertEqual(stats['post']['backup']['flights'], 0)
            for path in paths:
                self.assertTrue(path.read_text().startswith('seed,scenario,mode,'))
                self.assertEqual(len(path.read_text().splitlines()), 1)

    def test_bootstrap_keeps_seed_pairs_and_zero_event_flights(self):
        reports = [dict(seed=n) for n in [1, 1, 2, 2]]
        a = [dict(seed=1, status='hit', method='backup', scope=scope)
             for scope in ('post', 'full')]
        a.append(dict(seed=2, status='hit', method='forecast', scope='full'))
        result = paired_changes(a, reports)
        self.assertEqual(result['hit_vs_forecast']['per_100_flights'], 0.)
        self.assertEqual(result['hit_vs_age']['per_100_flights'], 25.)
        self.assertEqual(result['hit_vs_age']['ci95'], [0., 50.])
        with self.assertRaises(ValueError):
            paired_changes(a, reports[:-1])

    def test_attribution_boundaries_repeats_and_censoring(self):
        alarms, losses = match([499, 549, 550, 570, 596, 601, 690, 700],
                               {600: 'height', 611: 'height', 700: 'timeout'}, 500, 700)
        self.assertEqual([a['status'] for a in alarms],
                         ['false', 'hit', 'repeat', 'late', 'hit', 'outside'])
        self.assertEqual([l['lead_ms'] for l in losses], [500, 100])
        keyed = [dict(**r, seed=1, scenario='test', mode='project') for r in alarms]
        result = aggregate(keyed, losses, 1)
        self.assertEqual(result['median_lead_ms'], 300.)
        self.assertEqual(result['by_reason'], {'height': {'events': 2, 'hits': 2}})
        self.assertEqual(result['false_flights'], 1)

    def test_post_window_does_not_borrow_an_earlier_alert(self):
        a, f = match([770], {800: 'height'}, 775, 1075)
        self.assertFalse(a)
        self.assertIsNone(f[0]['lead_ms'])

    def test_reproduce_1588_and_exclude_rejected_detection(self):
        cam = Camera()
        self.addCleanup(cam.close)
        with patch.object(research, 'worker_camera', return_value=cam):
            report, data, losses = replay(collect(jobs('reference')[0]))
        self.assertAlmostEqual(report['original_range_rmse'], .7352664072478465, places=5)
        self.assertEqual((report['switch_tick'], report['correction_tick']), (850, 874))
        self.assertEqual(losses, {1056: 'innovation'})
        self.assertLessEqual(data[1055]['peak'], 1.)
        self.assertIsNone(data[1056])
        self.assertEqual(data[850]['gap'], 0.)
        self.assertEqual((report['gate_breaches'], report['violation']), (0, False))
