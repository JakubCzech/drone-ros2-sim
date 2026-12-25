"""Closed-loop synthetic RGB recovery with two distinct detections and a fixed height gate."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

import numpy as np

from . import research
from .altitude import diagnostics
from .cadence import POLICIES
from .control import DT
from .experiment import simulate, write_csv

REFERENCE = (714, 728)
SEEDS = range(810, 837)
OCCLUSION_SEEDS = tuple(900+9*i+4*j for i in range(3) for j in range(3))
SCENARIOS = ('combined', 'baro_mid_up')
GAPS = ((7.35, 9.35), (8., 10.), (8.65, 10.65))
STABLE = round(.5/DT)


def jobs(seeds):
    for seed in seeds:
        i = seed-SEEDS.start
        gap = GAPS[1] if seed in REFERENCE else GAPS[(i+i//3) % len(GAPS)]
        for scene in SCENARIOS:
            if seed in REFERENCE:
                yield seed, scene, 'fixed', (0., 0.)
            for policy in POLICIES:
                yield seed, scene, policy, gap


def recovery(trace, end):
    """Measure from camera availability and from the first usable post-gap image."""
    first = ready = lock = None
    labels = set()
    streak = 0
    for r in trace:
        t = r['time_s']
        if t < end or end == 0.:
            continue
        if first is None and r['captured']:
            first = t
        stamp = r['observed_at_s']
        if stamp is not None and stamp >= end and r['visible'] and r['height_ok']:
            labels.add(stamp)
            if ready is None:
                ready = t
        if r['mode'] == 'FOLLOW' and r['height_ok'] and len(labels) >= 2:
            streak += 1
            if streak == STABLE:
                lock = round(t-(STABLE-1)*DT, 2)
                break
        else:
            streak = 0
    return dict(first_frame_s=first, ready_s=ready, locked_s=lock,
                recovery_s=None if lock is None else round(lock-end, 2),
                confirmation_s=None if lock is None else round(lock-ready, 2))


def flight(job, *, trace_dir=None, hide_s=0., hide_after_s=0., delay_ticks=None):
    seed, scenario, sampling, gap = job
    case = dict(research.conditions(seed), scenario=scenario)
    if delay_ticks is not None:
        case['delay_ticks'] = delay_ticks
    start = gap[1]+hide_after_s
    occlusion = (start, start+hide_s) if hide_s else None
    trace = simulate(research.worker_camera(), 'pid', duration=12., estimator='ekf_guard',
                     gains=research.BASELINE_PID, period=25, blackout=gap, sampling=sampling,
                     occlusion=occlusion, **case)
    if trace_dir is not None:
        write_csv(trace_dir/f'{scenario}-{sampling}-{gap[0]:g}.csv', trace)
    result = dict(**case, sampling=sampling, off_s=gap[0], on_s=gap[1],
                  frames=sum(r['captured'] for r in trace),
                  height_blocked_s=round(DT*sum(not r['height_ok'] for r in trace if r['time_s'] >= 5.), 2),
                  gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace),
                  alarm_s=next((r['time_s'] for r in trace if r['baro_alarm']), None),
                  **recovery(trace, gap[1]), **diagnostics(trace))
    if sampling == 'feedback':
        decisions = [r['cadence_decision'] for r in trace if r['cadence_decision']]
        if len(decisions) != 1:
            raise ValueError(f'Expected one feedback decision for {job}, got {decisions}')
        result['decision'] = decisions[0]
    return result


def occlusion_flight(job):
    seed, sampling, hide_s = job
    return dict(hidden_s=hide_s, **flight((seed, 'baro_mid_up', sampling, GAPS[1]), hide_s=hide_s))


def summarize(rows):
    by_case = {(r['seed'], r['scenario'], r['sampling'], (r['off_s'], r['on_s'])): r for r in rows}
    if len(rows) != len(by_case) or set(by_case) != set(jobs(SEEDS)):
        raise ValueError('Expected complete paired recovery trials')
    for r in rows:
        case = research.conditions(r['seed'])
        if any(r[k] != case[k] for k in ('delay_ticks', 'noise', 'force_n', 'light')):
            raise ValueError('Mismatched conditions')

    result = {}
    for policy in POLICIES:
        trials = [r for r in rows if r['sampling'] == policy]
        valid = [r for r in trials if r['recovery_s'] is not None]
        stats = dict(flights=len(trials), recovered=len(valid),
                     violations=sum(r['violation'] for r in trials),
                     gate_breaches=sum(r['gate_breaches'] for r in trials),
                     min_distance=float(min(r['min_distance'] for r in trials)),
                     frames=sum(r['frames'] for r in trials),
                     median_recovery_s=median(r['recovery_s'] for r in valid) if valid else None,
                     median_confirmation_s=median(r['confirmation_s'] for r in valid) if valid else None)
        for key in ('follow_fraction', 'range_rmse', 'alt_rmse', 'lateral_rmse'):
            stats[key] = mean(float(r[key]) for r in trials)
        if policy != 'fixed':
            pairs = [(r, by_case[r['seed'], r['scenario'], 'fixed', (r['off_s'], r['on_s'])])
                     for r in trials]
            matched = [(r, b) for r, b in pairs if None not in (r['recovery_s'], b['recovery_s'])]
            stats['matched_recoveries'] = len(matched)
            stats['faster'] = sum(r['recovery_s'] < b['recovery_s'] for r, b in matched)
            stats['worse_range'] = sum(r['range_rmse'] > b['range_rmse'] for r, b in pairs)
            # The two pressure scenarios sharing a seed stay together when resampling.
            for key in ('follow_fraction', 'range_rmse', 'alt_rmse'):
                delta = [mean(float(r[key]-b[key]) for r, b in pairs if r['seed']==s) for s in SEEDS]
                sample = np.random.default_rng(810).choice(delta, (10000, len(delta)))
                stats[key+'_delta'] = mean(delta)
                stats[key+'_ci95'] = np.quantile(sample.mean(axis=1), [.025, .975]).tolist()
        result[policy] = stats
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--out', type=Path, default=Path('reports/recovery'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--replay', type=int, metavar='SEED', choices=(*REFERENCE, *SEEDS),
                      help='Write traces at 100 Hz for 714, 728 or one seed from 810 to 836')
    mode.add_argument('--occlusion-only', action='store_true', help='Run only the 54 hidden actor trials')
    args = parser.parse_args()
    out = args.out if args.replay is None else args.out/f'seed-{args.replay}'
    out.mkdir(exist_ok=True, parents=True)
    groups = [('reference', REFERENCE), ('holdout', SEEDS)] if args.replay is None else [
        ('flights', [args.replay])]
    if args.occlusion_only:
        groups = []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for name, seeds in groups:
            cases = list(jobs(seeds))
            run = partial(flight, trace_dir=None if args.replay is None else out)
            rows = []
            for row in pool.map(run, cases):
                rows.append(row)
                if len(rows) % 12 == 0 or len(rows) == len(cases):
                    print(f'{name} {len(rows)}/{len(cases)}', flush=True)
            write_csv(out/f'{name}.csv', rows)
            if name == 'holdout':
                research.save(out/'summary.json', summarize(rows))
        if args.replay is None:
            cases = [(s, p, h) for s in OCCLUSION_SEEDS for h in (.08, .20) for p in POLICIES]
            rows = list(pool.map(occlusion_flight, cases))
            write_csv(out/'occlusion.csv', rows)
            print(f'Hidden actor trials {len(rows)}/{len(cases)}', flush=True)


if __name__ == '__main__':
    main()
