"""Closed-loop RGB scheduling with delayed detections and independent visibility changes."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

from . import research
from .cadence import CADENCES
from .recovery_eval import flight

SEEDS = range(1080, 1107)
RETURNS = (9.50, 10., 10.25)
HIDDEN = (0., .08, .20, .36)
BOUNDARY_SEEDS = (1134, 1147, 1160)


def jobs():
    for i, seed in enumerate(SEEDS):
        end = RETURNS[(i+i//3) % len(RETURNS)]
        for hidden in HIDDEN:
            for policy in CADENCES:
                yield seed, end, hidden, policy


def trial(job):
    seed, end, hidden, policy = job
    row = flight((seed, 'baro_mid_up', policy, (end-2., end)), hide_s=hidden)
    row.setdefault('decision', None)
    return dict(hidden_s=hidden, **row)


def boundary_trial(job):
    """Only the second image is empty. Straddle both delivery deadlines."""
    seed, delay, policy = job
    row = flight((seed, 'baro_mid_up', policy, (8., 10.)), hide_after_s=.05,
                 hide_s=.10, delay_ticks=delay)
    row.setdefault('decision', None)
    return dict(hide_after_s=.05, hidden_s=.10, **row)


def summarize(rows):
    by_case = {(r['seed'], r['on_s'], r['hidden_s'], r['sampling']): r for r in rows}
    if len(rows) != len(by_case) or set(by_case) != set(jobs()):
        raise ValueError('Expected complete paired feedback trials')
    for r in rows:
        case = dict(research.conditions(r['seed']), scenario='baro_mid_up', off_s=r['on_s']-2.)
        if any(r[k] != v for k, v in case.items()):
            raise ValueError('Mismatched conditions')

    result = {}
    for policy in CADENCES:
        flights = [r for r in rows if r['sampling'] == policy]
        times = [r['recovery_s'] for r in flights if r['recovery_s'] is not None]
        stats = dict(flights=len(flights), recovered=len(times),
                     median_recovery_s=median(times) if times else None,
                     max_recovery_s=max(times, default=None),
                     frames=sum(r['frames'] for r in flights),
                     violations=sum(r['violation'] for r in flights),
                     gate_breaches=sum(r['gate_breaches'] for r in flights),
                     min_distance=float(min(r['min_distance'] for r in flights)))
        for key in ('range_rmse', 'alt_rmse', 'follow_fraction'):
            stats[key] = mean(float(r[key]) for r in flights)
        if policy == 'feedback':
            stats['decisions'] = dict(Counter(r['decision'] for r in flights))
        for hidden in HIDDEN:
            group = [r['recovery_s'] for r in flights
                     if r['hidden_s'] == hidden and r['recovery_s'] is not None]
            stats[f'hidden_{round(1000*hidden)}ms'] = dict(
                recovered=len(group), median_s=median(group) if group else None)
        if policy != 'feedback':
            pairs = [(r, by_case[r['seed'], r['on_s'], r['hidden_s'], 'feedback']) for r in flights]
            deltas = [b['recovery_s']-a['recovery_s'] for a, b in pairs
                      if None not in (a['recovery_s'], b['recovery_s'])]
            stats['feedback_vs_this'] = dict(
                matched=len(deltas), faster=sum(x < 0 for x in deltas),
                slower=sum(x > 0 for x in deltas),
                mean_delta_s=mean(deltas) if deltas else None,
                worse_range=sum(b['range_rmse'] > a['range_rmse'] for a, b in pairs))
        result[policy] = stats
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--out', type=Path, default=Path('reports/feedback'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--reference-only', action='store_true', help='Only replay seed 836')
    mode.add_argument('--boundary-only', action='store_true', help='Only test late negative feedback')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        if not args.boundary_only:
            reference = [(836, 10., 0., p) for p in CADENCES]
            research.run_batch(pool, reference, args.out/'reference.csv', trial)
        if not args.reference_only:
            boundary = [(s, d, p) for s in BOUNDARY_SEEDS for d in (14, 15, 24, 25) for p in CADENCES]
            research.run_batch(pool, boundary, args.out/'boundary.csv', boundary_trial)
        if not args.reference_only and not args.boundary_only:
            rows = research.run_batch(pool, list(jobs()), args.out/'flights.csv', trial)
            research.save(args.out/'summary.json', summarize(rows))


if __name__ == '__main__':
    main()
