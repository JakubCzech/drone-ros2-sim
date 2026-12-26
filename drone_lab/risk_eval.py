"""Offline early warnings in deterministic, closed-loop simulated RGB flights."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from multiprocessing import get_context
from pathlib import Path
from statistics import median

import numpy as np

from . import research
from .altitude import diagnostics
from .control import DT
from .experiment import simulate, write_csv
from .follow import TIMEOUT, innovation_limit
from .loss_warning import (AGE_LIMIT, HORIZON, INPUTS, LEAD, METHODS, History,
                           Warning, fit, score, threshold)
from .switch_eval import paired_interval
from .velocity_eval import PERIOD, VelocityTracker

UP, DOWN = 'baro_mid_up', 'baro_mid_down'
START, END = 500, 1500
POST = 300
SPLITS = {'train': range(1620, 1647), 'calibration': range(1647, 1674),
          'test': range(1674, 1728), 'outage': range(1674, 1683),
          'control': range(1674, 1728)}
REFERENCE = [(1588, DOWN, 'project'), (1588, DOWN, 'keep'),
             (1586, UP, 'project'), (1565, DOWN, 'project')]


def jobs(split):
    if split == 'reference':
        return [(split, *case) for case in REFERENCE]
    scenes = ('combined',) if split == 'control' else (UP, DOWN)
    return [(split, seed, scene, 'project') for seed in SPLITS[split] for scene in scenes]


def tick(stamp):
    return None if stamp is None else round(stamp/DT)


def collect(job):
    split, seed, scenario, mode = job
    tracker = VelocityTracker(mode)
    delay = np.random.default_rng([seed, 16]).integers(4, 29, END+HORIZON).tolist()
    case = dict(research.conditions(seed), scenario=scenario, delay_ticks=delay.__getitem__)
    gap = (9.5, 10.5) if split == 'outage' else (0., 0.)
    trace = simulate(research.worker_camera(), 'pid', duration=(END+HORIZON)*DT,
                     estimator='ekf_guard', gains=research.BASELINE_PID, period=PERIOD,
                     blackout=gap, sampling='resume', switch_tracker=tracker, record_guidance=True,
                     **case)
    del case['delay_ticks']
    correction = tick(tracker.correction['correction_s']) if tracker.correction else None
    report = dict(split=split, **case, mode=mode, switch_tick=tick(tracker.switch),
                  correction_tick=correction, frames=sum(r['captured'] for r in trace),
                  gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace),
                  **diagnostics(trace))
    # The first 12 seconds have exactly the 1.9 timing and delay stream.
    if split == 'reference':
        report['original_range_rmse'] = diagnostics(trace[:1200])['range_rmse']
    else:
        report['original_range_rmse'] = None
    updates = {tick(e['received_s']): e for e in tracker.events}
    samples, losses = [], {}
    for i, r in enumerate(trace):
        tracking = r['mode'] == 'FOLLOW'
        e = updates.get(i)
        if i and not tracking and trace[i-1]['mode'] == 'FOLLOW':
            last = trace[i-1]['accepted_at_s']
            if not r['height_ok']:
                reason = 'height'
            elif e and e['rejected']:
                reason = 'innovation'
            elif r['time_s']-last >= TIMEOUT:
                reason = 'timeout'
            else:
                reason = 'observation'
            losses[i] = reason
        ratio = None
        if tracking and e and e['innovation_m'] is not None:
            ratio = e['innovation_m']/innovation_limit(e['exposure_s']-e['previous_s'])
        samples.append((tick(r['accepted_at_s']), ratio, r['height_margin_m'],
                        r['estimated_vz_mps'], float(r['sigma_z_m']), r['imu_margin_m'],
                        r['imu_vz_mps'], r['imu_sigma_m'], float(r['step_score']),
                        float(r['step_estimate_m']), bool(r['baro_alarm'])))
    return report, samples, losses


def replay(raw):
    report, samples, losses = raw
    history = History()
    features = [history.step(i, *sample) for i, sample in enumerate(samples)]
    return report, features, losses


def validate(flights, split):
    keys = [(r['split'], r['seed'], r['scenario'], r['mode']) for r, _, _ in flights]
    if len(keys) != len(set(keys)) or set(keys) != set(jobs(split)):
        raise ValueError(f'Incomplete or duplicate {split} cases')
    if any(len(features) != END+HORIZON for _, features, _ in flights):
        raise ValueError('Incomplete timeline')


def examples(features, losses):
    """Future events label training data only. Stop at the next loss, even if late."""
    upcoming = END+2*HORIZON
    for i in reversed(range(START, END+HORIZON)):
        if i in losses:
            upcoming = i
        if i < END and features[i] is not None:
            yield features[i], int(LEAD <= upcoming-i <= HORIZON)


def learn(training, calibration):
    validate(training, 'train')
    validate(calibration, 'calibration')
    development = [*SPLITS['train'], *SPLITS['calibration']]
    evaluation = set(SPLITS['test']) | set(SPLITS['outage']) | set(SPLITS['control'])
    if len(development) != len(set(development)) or set(development) & evaluation:
        raise ValueError('Overlapping development and evaluation seeds')
    rows, labels = [], []
    for _, features, losses in training:
        for row, label in examples(features, losses):
            rows.append(row)
            labels.append(label)
    clear = [f for _, f, losses in calibration if not any(START <= t < END+HORIZON for t in losses)]
    # Fixed 250 ms IMU/GPS projection as a second, untrained baseline.
    models = {'forecast': dict(intercept=0., coefficients={'imu_projected': -1.})}
    models.update({name: fit(rows, labels, fields) for name, fields in INPUTS.items()})
    for model in models.values():
        peaks = [max(score(model, r) for r in f[START:END] if r is not None) for f in clear]
        model['threshold'] = threshold(peaks)
    return dict(models=models, samples=len(rows), positives=sum(labels),
                clear_calibration_flights=len(clear), age_limit=AGE_LIMIT)


def warnings(features, model):
    monitor = Warning(model)
    return [i for i in range(START, END) if monitor.step(features[i])]


def match(notices, losses, start, stop):
    """Credit at most one warning per loss, and only for the next loss."""
    events = sorted(t for t in losses if start <= t < stop)
    found = {}
    alarms = []
    for t in notices:
        if not start <= t < stop:
            continue
        future = min((i for i in losses if i > t), default=None)
        lead = future-t if future is not None else None
        if lead is None or lead > HORIZON:
            status = 'false'
        elif future >= stop:
            status = 'outside'
        elif lead < LEAD:
            status = 'late'
        elif future in found:
            status = 'repeat'
        else:
            status = 'hit'
            found[future] = t
        alarms.append(dict(alert_tick=t, next_loss_tick=future, status=status))
    details = [dict(loss_tick=t, reason=losses[t], warning_tick=found.get(t),
                    lead_ms=(t-found[t])*10 if t in found else None) for t in events]
    return alarms, details


def aggregate(alarms, losses, n):
    lead = [r['lead_ms'] for r in losses if r['lead_ms'] is not None]
    stats = Counter(a['status'] for a in alarms)
    false_flights = {(a['seed'], a['scenario'], a['mode']) for a in alarms if a['status']=='false'}
    return dict(flights=n, losses=len(losses), hits=len(lead), missed=len(losses)-len(lead),
                false=stats['false'], false_flights=len(false_flights), late=stats['late'],
                repeat=stats['repeat'], outside=stats['outside'],
                median_lead_ms=median(lead) if lead else None,
                by_reason={cause: dict(events=sum(r['reason']==cause for r in losses),
                                       hits=sum(r['reason']==cause and r['lead_ms'] is not None
                                                for r in losses))
                           for cause in sorted({r['reason'] for r in losses})})


def paired_changes(alarms, reports):
    """Test flights share seeds across both signs. Bootstrap entire pairs."""
    seeds = Counter(r['seed'] for r in reports)
    if not seeds or set(seeds.values()) != {2}:
        raise ValueError('Expected two flights per test seed')
    changes = {}
    for status in ('hit', 'false'):
        counts = Counter((a['seed'], a['method']) for a in alarms
                         if a['scope'] == 'full' and a['status'] == status)
        for baseline in ('age', 'forecast'):
            delta = [50*(counts[k, 'backup']-counts[k, baseline]) for k in sorted(seeds)]
            changes[f'{status}_vs_{baseline}'] = dict(
                per_100_flights=sum(delta)/len(delta), ci95=paired_interval(delta))
    return changes


def validate_models(bundle):
    fields = dict(INPUTS, forecast=('imu_projected',))
    if (bundle.get('age_limit') != AGE_LIMIT or set(bundle.get('models', {})) != set(fields)):
        raise ValueError('Incompatible warning models')
    for name, expected in fields.items():
        model = bundle['models'][name]
        coefficients = model.get('coefficients', {})
        values = [model.get('intercept'), model.get('threshold'), *coefficients.values()]
        if set(coefficients) != set(expected) or not all(
                isinstance(v, (int, float)) and np.isfinite(v) for v in values):
            raise ValueError(f'Invalid parameters for {name}')


def evaluate(flights, split, bundle, out):
    validate(flights, split)
    validate_models(bundle)
    reports, alarms, losses, counts = [], [], [], Counter()
    for report, features, failures in flights:
        reports.append(dict(**report, losses=sum(START <= t < END for t in failures),
                            clear=not any(START <= t < END+HORIZON for t in failures)))
        windows = {'full': (START, END)}
        start = report['correction_tick']
        if start is not None and START <= start <= END-POST:
            windows['post'] = (start, start+POST)
        counts.update(windows.keys())
        key = {k: report[k] for k in ('seed', 'scenario', 'mode')}
        for method in METHODS:
            model = None if method == 'age' else bundle['models'][method]
            notices = warnings(features, model)
            for scope, (left, right) in windows.items():
                a, f = match(notices, failures, left, right)
                alarms.extend(dict(**key, method=method, scope=scope, **r) for r in a)
                losses.extend(dict(**key, method=method, scope=scope, **r) for r in f)
    summary = dict(flights=len(reports), min_distance=min(r['min_distance'] for r in reports),
                   violations=sum(int(r['violation']) for r in reports),
                   gate_breaches=sum(r['gate_breaches'] for r in reports),
                   corrections=sum(r['correction_tick'] is not None for r in reports))
    clear = {(r['seed'], r['scenario'], r['mode']) for r in reports if r['clear']}
    summary['clear_flights'] = len(clear)
    if split == 'test':
        summary['backup_changes'] = paired_changes(alarms, reports)
    for scope in ('full', 'post'):
        summary[scope] = {}
        for method in METHODS:
            a = [r for r in alarms if r['method']==method and r['scope']==scope]
            f = [r for r in losses if r['method']==method and r['scope']==scope]
            summary[scope][method] = aggregate(a, f, counts[scope])
            if scope == 'full':
                warned = {(r['seed'], r['scenario'], r['mode']) for r in a}
                summary[scope][method]['clear_flights_warned'] = len(warned & clear)
    write_csv(out/f'{split}.csv', reports)
    # A control series may be empty. Still replace prior output with a header.
    fields = ('seed', 'scenario', 'mode', 'method', 'scope')
    write_csv(out/f'{split}-alerts.csv', alarms,
              fields + ('alert_tick', 'next_loss_tick', 'status'))
    write_csv(out/f'{split}-losses.csv', losses,
              fields + ('loss_tick', 'reason', 'warning_tick', 'lead_ms'))
    research.save(out/f'{split}.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--out', type=Path, default=Path('reports/risk'))
    parser.add_argument('--reference-model', type=Path,
                        help='Replay only the four 1.9 cases using a saved models.json')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        def collect_split(split):
            flights = []
            cases = jobs(split)
            for i, raw in enumerate(pool.map(collect, cases), 1):
                flights.append(replay(raw))
                if i % 9 == 0 or i == len(cases):
                    print(f'{split} {i}/{len(cases)}', flush=True)
            return flights

        if args.reference_model:
            bundle = json.loads(args.reference_model.read_text())
            validate_models(bundle)
        else:
            training = collect_split('train')
            calibration = collect_split('calibration')
            bundle = learn(training, calibration)
            research.save(args.out/'models.json', bundle)
            evaluate(training, 'train', bundle, args.out)
            evaluate(calibration, 'calibration', bundle, args.out)
            for name in ('test', 'outage', 'control'):
                evaluate(collect_split(name), name, bundle, args.out)
        evaluate(collect_split('reference'), 'reference', bundle, args.out)
