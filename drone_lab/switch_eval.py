"""Compare pose histories around a barometer fault, using only simulated RGB."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

import numpy as np

from . import research
from .altitude import diagnostics
from .confirmation_eval import timing
from .experiment import simulate, write_csv
from .resume_eval import DURATION, jitter
from .switch_tracker import POLICIES, SwitchTracker

UP = 'baro_mid_up'
SERIES = {
    'reference': [(s, UP, n) for s in (1350, 1353) for n in (1, 4)],
    'flights': [(s, UP, 1) for s in range(1458, 1485)],
    'validation': [(s, UP, 1) for s in range(1485, 1512)],
    'down': [(s, 'baro_mid_down', 1) for s in range(1458, 1485)],
    'control': [(s, 'combined', 1) for s in range(1458, 1467)],
}


def error(point, stamp):
    # Synthetic ground truth is used only after the simulation has finished.
    actor = np.array([5., 3.1*np.sin(.42*stamp)])
    return float(np.linalg.norm(point-actor)) if point is not None else None


def score(event, switch):
    row = event.copy()
    stamp, previous = row['exposure_s'], row['previous_s']
    paired = row['innovation_m'] is not None
    crossing = paired and switch is not None and previous < switch <= stamp
    shift = row.pop('shift')
    return dict(**{k: v for k, v in row.items() if k not in ('raw', 'point', 'filtered')},
                crossing=crossing, dt_s=round(stamp-previous, 2) if paired else None,
                shift_m=float(np.linalg.norm(shift)) if shift is not None else None,
                raw_error_m=error(row['raw'], stamp), point_error_m=error(row['point'], stamp),
                filtered_error_m=error(row['filtered'], stamp))


def average(values):
    valid = [x for x in values if x is not None]
    return mean(valid) if valid else None


def trial(job, *, out=None):
    seed, scenario, window, policy = job
    tracker = SwitchTracker(policy)
    case = dict(research.conditions(seed), scenario=scenario)
    del case['delay_ticks']
    trace = simulate(research.worker_camera(), 'pid', duration=DURATION, estimator='ekf_guard',
                     gains=research.BASELINE_PID, period=25, blackout=(0., 0.), sampling='resume',
                     delay_ticks=jitter(seed).__getitem__, confirm_ticks=window,
                     switch_tracker=tracker, **case)
    switch = tracker.switch
    events = [score(e, switch) for e in tracker.events if e['exposure_s'] >= 5.]
    if out is not None:
        write_csv(out/f'{seed}-n{window}-{policy}.csv', events)
    pairs = [e for e in events if e['dt_s'] is not None]
    crossing = [e for e in pairs if e['crossing']]
    delayed = [e for e in events if e['delayed'] and e['point_error_m'] is not None]
    after = [e for e in events if switch is not None and switch <= e['exposure_s'] < switch+1.]
    first = crossing[0] if crossing else {}
    if len(crossing) > 1:
        raise ValueError('Nonmonotonic crossing of one switch')
    return dict(**case, confirm_ticks=window, policy=policy, switch_s=switch,
                frames=sum(r['captured'] for r in trace),
                gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace),
                xy_pairs=len(pairs), rejected=sum(e['rejected'] for e in pairs),
                crossing=len(crossing), cross_rejected=sum(e['rejected'] for e in crossing),
                cross_dt_s=first.get('dt_s'), cross_innovation_m=first.get('innovation_m'),
                delayed=len(delayed), replaced=sum(e['replaced'] for e in events),
                shifts=sum(e['shift_m'] is not None for e in events),
                delayed_raw_m=average(e['raw_error_m'] for e in delayed),
                delayed_used_m=average(e['point_error_m'] for e in delayed),
                post_count=sum(e['filtered_error_m'] is not None for e in after),
                post_error_m=average(e['filtered_error_m'] for e in after),
                **timing(trace), **diagnostics(trace))


def jobs(cases):
    return [(*case, policy) for case in cases for policy in POLICIES]


def paired_interval(delta):
    """Percentile interval for a mean paired difference, resampling whole seeds."""
    if len(delta) < 2:
        return None
    draws = np.random.default_rng(1458).choice(delta, (10000, len(delta)))
    return np.percentile(draws.mean(axis=1), [2.5, 97.5]).tolist()


def summarize(rows, cases):
    table = {(r['seed'], r['scenario'], r['confirm_ticks'], r['policy']): r for r in rows}
    if len(table) != len(rows) or set(table) != set(jobs(cases)):
        raise ValueError('Missing or duplicate flights')
    result = {}
    base = [table[(*case, 'baseline')] for case in cases]
    for policy in POLICIES:
        group = [table[(*case, policy)] for case in cases]
        for r, b in zip(group, base):
            if any(b[k] != r[k] for k in ('force_n', 'noise', 'light', 'switch_s')):
                raise ValueError('Unmatched simulation conditions or alarm time')
            if b['switch_s'] is None and any(b[k] != r[k] for k in b if k != 'policy'):
                raise ValueError('Policy changed a flight before any alarm')
            if not (0 <= r['cross_rejected'] <= r['crossing'] <= 1
                    and r['cross_rejected'] <= r['rejected'] <= r['xy_pairs']
                    and r['crossing'] <= r['xy_pairs']):
                raise ValueError('Inconsistent XY pair counts')
        stats = dict(flights=len(group), alarms=sum(r['switch_s'] is not None for r in group),
                     min_distance=min(r['min_distance'] for r in group))
        for key in ('frames', 'xy_pairs', 'rejected', 'crossing', 'cross_rejected', 'delayed',
                    'replaced', 'shifts', 'post_count', 'gate_breaches', 'violation'):
            stats[key] = sum(int(r[key]) for r in group)
        stats['other_pairs'] = stats['xy_pairs'] - stats['crossing']
        stats['other_rejected'] = stats['rejected'] - stats['cross_rejected']
        for key in ('range_rmse', 'alt_rmse', 'follow_fraction', 'delayed_raw_m', 'delayed_used_m',
                    'post_error_m', 'stable_s', 'cross_dt_s', 'cross_innovation_m'):
            values = [r[key] for r in group if r[key] is not None]
            matched = [(r[key], b[key]) for r, b in zip(group, base)
                       if r[key] is not None and b[key] is not None]
            delta = [x-y for x, y in matched]
            stats[key] = dict(count=len(values), mean=average(values),
                              median=median(values) if values else None, matched=len(delta),
                              mean_delta=average(delta), lower=sum(int(x < 0) for x in delta),
                              higher=sum(int(x > 0) for x in delta))
            if len({case[0] for case in cases}) == len(cases) and policy != 'baseline':
                stats[key]['mean_delta_interval95'] = paired_interval(delta)
        result[policy] = stats
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--out', type=Path, default=Path('reports/switch'))
    parser.add_argument('--series', choices=SERIES, help='Run only one group of trials')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    paired = []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for name, cases in SERIES.items():
            if args.series and args.series != name:
                continue
            run = partial(trial, out=args.out if name == 'reference' else None)
            rows = research.run_batch(pool, jobs(cases), args.out/f'{name}.csv', run)
            research.save(args.out/f'{name}.json', summarize(rows, cases))
            if name in ('flights', 'validation'):
                paired.extend(rows)
    if not args.series:
        research.save(args.out/'up.json', summarize(paired, SERIES['flights']+SERIES['validation']))
