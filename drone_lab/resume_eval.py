"""Compare height-triggered RGB recovery under variable delivery latency."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

import numpy as np

from . import research
from .altitude import diagnostics
from .control import DT
from .experiment import simulate, write_csv
from .recovery_eval import STABLE, recovery

REFERENCE = (1099, 836)
SEEDS = range(1215, 1242)
VALIDATION = range(1242, 1269)
DELAYS = (1, 6, 10)
DURATION = 12.


def jobs(seeds):
    for seed in seeds:
        yield seed, 'feedback', None
        for delay in DELAYS:
            yield seed, 'resume', delay


def jitter(seed):
    """Independent of capture decisions. A shared exposure tick has the same latency."""
    return np.random.default_rng([seed, 16]).integers(4, 29, round(DURATION/DT)).tolist()


def stable_follow(trace, start):
    """Time from gate reopening to the first sustained lock, including in-flight images."""
    streak = 0
    for row in trace:
        if row['time_s'] < start:
            continue
        streak = streak+1 if row['height_ok'] and row['mode'] == 'FOLLOW' else 0
        if streak == STABLE:
            return round(row['time_s']-(STABLE-1)*DT-start, 2)
    return None


def trial(job, *, out=None):
    seed, sampling, delay = job
    ref = seed in REFERENCE
    case = dict(research.conditions(seed), scenario='baro_mid_up')
    nominal = case.pop('delay_ticks')
    latency = nominal if ref else jitter(seed).__getitem__
    gap = (8., 10.) if ref else (0., 0.)
    trace = simulate(research.worker_camera(), 'pid', duration=DURATION, estimator='ekf_guard',
                     gains=research.BASELINE_PID, period=25, blackout=gap, sampling=sampling,
                     delay_ticks=latency, notice_ticks=delay or 1, **case)
    if out is not None:
        events = [r for i, r in enumerate(trace) if r['time_s'] >= 5. and
                  (r['captured'] or r['height_recovered'] or r['resume_status'] or r['cadence_decision']
                   or r['stale_results']
                   or any(r[k] != trace[i-1][k] for k in ('mode', 'observed_at_s', 'height_ok', 'baro_alarm')))]
        keys = ('time_s', 'mode', 'height_ok', 'baro_alarm', 'height_recovered', 'resume_status',
                'captured', 'latency_ticks', 'observed_at_s', 'cadence_decision', 'stale_results')
        write_csv(out/f'{seed}-{sampling}-{delay or 0}.csv', [{k: r[k] for k in keys} for r in events])
    signals = [r['time_s'] for r in trace if r['height_recovered']]
    start = signals[0] if signals else None
    decisions = Counter(r['resume_status'] for r in trace if r['resume_status'])
    return dict(**case, sampling=sampling, notice_ticks=delay, fixed_latency_ticks=nominal if ref else None,
                frames=sum(r['captured'] for r in trace), signals=len(signals),
                pairs=decisions['pair'], singles=decisions['single'], late=decisions['late'],
                offline=decisions['offline'], busy=decisions['busy'],
                stale_results=sum(r['stale_results'] for r in trace),
                gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace),
                alarm_s=next((r['time_s'] for r in trace if r['baro_alarm']), None),
                reopened_s=start,
                stable_s=stable_follow(trace, start) if start is not None else None,
                fresh_pair_s=recovery(trace, start)['recovery_s'] if start is not None else None,
                camera_recovery_s=recovery(trace, gap[1])['recovery_s'] if ref else None,
                **diagnostics(trace))


def summarize(rows, seeds=SEEDS):
    by_key = {(r['seed'], r['sampling'], r['notice_ticks']): r for r in rows}
    if len(by_key) != len(rows) or set(by_key) != set(jobs(seeds)):
        raise ValueError('Expected complete paired trials')
    for r in rows:
        case = dict(research.conditions(r['seed']), scenario='baro_mid_up')
        del case['delay_ticks']
        if any(r[k] != v for k, v in case.items()) or r['fixed_latency_ticks'] is not None:
            raise ValueError('Mismatched conditions')
        base = by_key[r['seed'], 'feedback', None]
        if r['reopened_s'] != base['reopened_s']:
            raise ValueError('Different first release in a paired trial')

    summary = {}
    for delay in (None, *DELAYS):
        group = [r for r in rows if r['notice_ticks'] == delay]
        active = [r for r in group if r['reopened_s'] is not None]
        stats = dict(flights=len(group), interrupted=len(active),
                     min_distance=float(min(r['min_distance'] for r in group)),
                     violations=sum(r['violation'] for r in group))
        for k in ('frames', 'signals', 'pairs', 'singles', 'late', 'offline', 'busy',
                  'gate_breaches', 'stale_results'):
            stats[k] = sum(r[k] for r in group)
        for k in ('range_rmse', 'alt_rmse', 'follow_fraction'):
            stats[k] = mean(float(r[k]) for r in group)
        for k in ('stable_s', 'fresh_pair_s'):
            vals = [r[k] for r in active if r[k] is not None]
            base = [(r[k], by_key[r['seed'], 'feedback', None][k]) for r in active]
            delta = [a-b for a,b in base if a is not None and b is not None]
            stats[k] = dict(locks=len(vals), median=median(vals) if vals else None,
                            matched=len(delta), faster=sum(x < 0 for x in delta),
                            slower=sum(x > 0 for x in delta),
                            mean_delta=mean(delta) if delta else None)
        summary['feedback' if delay is None else f'resume_{delay*10}ms'] = stats
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--out', type=Path, default=Path('reports/resume'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--reference-only', action='store_true')
    mode.add_argument('--validation-only', action='store_true')
    mode.add_argument('--replay', type=int, choices=(*SEEDS, *VALIDATION), metavar='SEED')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        if args.replay is not None:
            research.run_batch(pool, list(jobs([args.replay])), args.out/f'replay-{args.replay}.csv',
                               partial(trial, out=args.out))
            return
        if not args.validation_only:
            research.run_batch(pool, list(jobs(REFERENCE)), args.out/'reference.csv',
                               partial(trial, out=args.out))
            if args.reference_only:
                return
            rows = research.run_batch(pool, list(jobs(SEEDS)), args.out/'flights.csv', trial)
            research.save(args.out/'summary.json', summarize(rows))
        rows = research.run_batch(pool, list(jobs(VALIDATION)), args.out/'validation.csv', trial)
        research.save(args.out/'validation.json', summarize(rows, VALIDATION))


if __name__ == '__main__':
    main()
