"""Paired CF2X pressure-step trials with held-out seeds and fixed PID gains."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

import numpy as np

from . import research
from .altitude import diagnostics
from .experiment import simulate, write_csv
from .scenarios import STEP_CASES

SEEDS = range(702, 729)
MODES = ('ekf_baro', 'ekf_guard')


def jobs():
    for i, seed in enumerate(SEEDS):
        # Balance early/mid/late across camera delay and all three noise levels.
        phase = ('early', 'mid', 'late')[(i+i//3) % 3]
        for scenario in ('combined', f'baro_{phase}_up', f'baro_{phase}_down'):
            for mode in MODES:
                yield seed, scenario, mode


def event(trace, scenario, mode):
    # Labels are available only to the evaluator. A baseline event is a rejected
    # pressure sample, not an isolation decision or a persistent fault alarm.
    start, shift = STEP_CASES.get(scenario, (None, 0.))
    if mode == 'ekf_guard':
        hit = next((r for r in trace if r['baro_alarm']), None)
    else:
        hit = next((r for r in trace if r['baro_accepted'] is False), None)
    t = hit['time_s'] if hit else None
    if start is None:
        status = 'false_alarm' if hit else 'clear'
    elif not hit:
        status = 'miss'
    elif t < start:
        status = 'premature'
    elif t >= 11.:
        status = 'late'
    else:
        status = 'detected'
    return dict(onset_s=start, offset_m=shift, event_s=t, status=status,
                delay_s=round(t-start, 3) if status == 'detected' else None,
                step_estimate_m=hit.get('step_estimate_m') if hit else None,
                max_score=max(r['step_score'] for r in trace) if mode == 'ekf_guard' else None)


def flight(job, *, trace_dir=None):
    seed, scenario, mode = job
    case = dict(research.conditions(seed), scenario=scenario)
    trace = simulate(research.worker_camera(), 'pid', duration=12., estimator=mode,
                     gains=research.BASELINE_PID, period=25, **case)
    if trace_dir is not None:
        write_csv(trace_dir/f'{scenario}-{mode}.csv', trace)
    return dict(**case, estimator=mode, **event(trace, scenario, mode), **diagnostics(trace))


def summarize(rows):
    trials = {(r['seed'], r['scenario'], r['estimator']): r for r in rows}
    if len(trials) != len(rows) or set(trials) != set(jobs()):
        raise ValueError('Incomplete or duplicated pressure-step campaign')
    for (seed, _, _), r in trials.items():
        expected = research.conditions(seed)
        if any(r[k] != expected[k] for k in ('force_n', 'light', 'delay_ticks', 'noise')):
            raise ValueError('Unpaired flight conditions')

    summary = {}
    for name, faulty in [('clean', False), ('fault', True)]:
        group = [r for r in rows if (r['scenario'] != 'combined') == faulty]
        summary[name] = stats = {}
        for mode in MODES:
            sample = [r for r in group if r['estimator'] == mode]
            hits = [r for r in sample if r['status'] == 'detected']
            estimates = [r for r in hits if r['step_estimate_m'] is not None]
            stats[mode] = dict(
                flights=len(sample), violations=sum(r['violation'] for r in sample),
                min_distance=float(min(r['min_distance'] for r in sample)),
                events={k: sum(r['status'] == k for r in sample)
                        for k in ('clear', 'false_alarm', 'detected', 'premature', 'late', 'miss')},
                correct_sign=sum(r['step_estimate_m']*r['offset_m'] > 0 for r in estimates)
                if estimates else None,
                median_delay_s=median(r['delay_s'] for r in hits) if hits else None,
                **{k: mean(float(r[k]) for r in sample)
                   for k in ('alt_rmse', 'range_rmse', 'estimate_z_rmse', 'coverage_2sigma', 'follow_fraction')})

        # Both fault signs share a seed. Resample seed-level differences together.
        by_seed = {seed: [] for seed in SEEDS}
        for r in group:
            if r['estimator'] == 'ekf_guard':
                base = trials[r['seed'], r['scenario'], 'ekf_baro']
                by_seed[r['seed']].append(r['alt_rmse']-base['alt_rmse'])
        values = np.array(list(by_seed.values()))
        differences = values.mean(axis=1)
        bootstrap = np.random.default_rng(702).choice(differences, size=(10000, len(differences)))
        stats.update(alt_rmse_lower=int((values < 0.).sum()), alt_rmse_equal=int((values == 0.).sum()),
                     alt_rmse_delta=float(differences.mean()),
                     alt_rmse_delta_ci95=np.quantile(bootstrap.mean(axis=1), [.025, .975]).tolist())
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--out', type=Path, default=Path('reports/faults'))
    parser.add_argument('--replay', type=int, choices=SEEDS, metavar='SEED',
                        help='Save six full traces for a single seed (702 to 728)')
    args = parser.parse_args()
    out = args.out if args.replay is None else args.out/f'seed-{args.replay}'
    out.mkdir(exist_ok=True, parents=True)
    cases = [case for case in jobs() if args.replay is None or case[0] == args.replay]
    run = partial(flight, trace_dir=out if args.replay is not None else None)
    rows = []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for row in pool.map(run, cases):
            rows.append(row)
            if len(rows) % 12 == 0 or len(rows) == len(cases):
                print(f'Pressure trials {len(rows)}/{len(cases)}', flush=True)
    if args.replay is None:
        research.save(out/'summary.json', summarize(rows))
    write_csv(out/'flights.csv', rows)


if __name__ == '__main__':
    main()
