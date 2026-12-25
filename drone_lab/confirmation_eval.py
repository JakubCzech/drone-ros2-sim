"""Compare one-shot and persistent height confirmation for simulated RGB recovery."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

from . import research
from .altitude import diagnostics
from .cadence import FAST, HeightRecovery
from .control import DT
from .experiment import simulate, write_csv
from .recovery_eval import STABLE, recovery
from .resume_eval import DURATION, jitter, stable_follow

REFERENCE = (1235, 1099, 714, 836)
SEEDS = range(1350, 1377)
VALIDATION = range(1377, 1404)
WINDOWS = (1, 4, 8)
OUTAGES = (714, 836, 1099)
DIAGNOSTIC = (1235, 1350, 1353)


def jobs(seeds):
    for seed in seeds:
        for delay in ((1, FAST) if seed in REFERENCE else (1,)):
            for window in WINDOWS:
                yield seed, delay, window


def timing(trace):
    # Start a common clock at the first usable height, even if no notice is sent.
    baseline = HeightRecovery()
    start = next((i for i, r in enumerate(trace)
                  if baseline.step(i, r['mode'], r['height_ok'])), None)
    sent = [i for i, r in enumerate(trace) if r['height_recovered']]
    statuses = Counter(r['resume_status'] for r in trace if r['resume_status'])
    early = sum(any(not r['height_ok'] for r in trace[i+1:i+FAST+1]) for i in sent)
    incomplete = 0
    for i, row in enumerate(trace):
        if row['resume_status'] == 'pair':
            # Pair requests can wait for the minimum spacing from the previous frame.
            first = next((j for j in range(i, min(i+FAST+1, len(trace))) if trace[j]['captured']), None)
            if first is None or first+FAST >= len(trace) or not trace[first+FAST]['captured']:
                incomplete += 1
    opened = trace[start]['time_s'] if start is not None else None
    stable = stable_follow(trace, opened) if opened is not None else None
    relapses = 0
    if start is not None:
        relapses = sum(trace[i-1]['height_ok'] and not trace[i]['height_ok']
                       for i in range(start+1, min(start+STABLE+1, len(trace))))
    return dict(reopened_s=opened, stable_s=stable,
                fresh_pair_s=recovery(trace, opened)['recovery_s'] if opened is not None else None,
                first_notice_s=trace[sent[0]]['time_s'] if sent else None,
                signals=len(sent), early_signals=early, relapses=relapses,
                pairs=statuses['pair'], singles=statuses['single'], late=statuses['late'],
                busy=statuses['busy'], offline=statuses['offline'], incomplete_pairs=incomplete)


def trial(job, *, out=None, fixed_latency=None):
    seed, delay, window = job
    case = dict(research.conditions(seed), scenario='baro_mid_up')
    nominal = case.pop('delay_ticks')
    gap = (8., 10.) if seed in OUTAGES else (0., 0.)
    if seed in OUTAGES:
        fixed_latency = nominal
    trace = simulate(research.worker_camera(), 'pid', duration=DURATION, estimator='ekf_guard',
                     gains=research.BASELINE_PID, period=25, blackout=gap, sampling='resume',
                     delay_ticks=jitter(seed).__getitem__ if fixed_latency is None else fixed_latency,
                     notice_ticks=delay, confirm_ticks=window, **case)
    if out is not None:
        keys = ('time_s', 'height_ok', 'mode', 'height_recovered', 'resume_status', 'camera_on',
                'captured', 'latency_ticks', 'observed_at_s', 'stale_results')
        events = [{k: r[k] for k in keys} for i, r in enumerate(trace) if r['time_s'] >= 5. and
                  (r['height_recovered'] or r['resume_status'] or r['captured'] or r['stale_results']
                   or any(r[k] != trace[i-1][k] for k in ('mode', 'height_ok', 'observed_at_s', 'camera_on')))]
        write_csv(out/f'{seed}-d{delay}-n{window}.csv', events)
    return dict(**case, notice_ticks=delay, confirm_ticks=window,
                fixed_latency_ticks=fixed_latency,
                frames=sum(r['captured'] for r in trace),
                stale_results=sum(r['stale_results'] for r in trace),
                gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace),
                camera_recovery_s=recovery(trace, gap[1])['recovery_s'] if gap[1] else None,
                **timing(trace), **diagnostics(trace))


def fixed_trial(job):
    seed, latency, window = job
    return trial((seed, 1, window), fixed_latency=latency)


def summarize(rows, seeds):
    by_key = {(r['seed'], r['notice_ticks'], r['confirm_ticks']): r for r in rows}
    if len(by_key) != len(rows) or set(by_key) != set(jobs(seeds)):
        raise ValueError('Incomplete or duplicate trials')
    for r in rows:
        case = dict(research.conditions(r['seed']), scenario='baro_mid_up')
        del case['delay_ticks']
        if any(r[k] != v for k, v in case.items()) or r['fixed_latency_ticks'] is not None:
            raise ValueError('Inconsistent flight conditions')
        base = by_key[r['seed'], 1, 1]
        if r['reopened_s'] != base['reopened_s']:
            raise ValueError('The measurement origin changed between policies')

    result = {}
    for window in WINDOWS:
        group = [r for r in rows if r['confirm_ticks'] == window]
        active = [r for r in group if r['reopened_s'] is not None]
        stats = dict(flights=len(group), interrupted=len(active),
                     min_distance=float(min(r['min_distance'] for r in group)))
        for key in ('frames', 'signals', 'early_signals', 'relapses', 'pairs', 'singles',
                    'late', 'busy', 'offline', 'incomplete_pairs', 'gate_breaches',
                    'stale_results', 'violation'):
            stats[key] = sum(r[key] for r in group)
        for key in ('range_rmse', 'alt_rmse', 'follow_fraction'):
            stats[key] = mean(float(r[key]) for r in group)
        for key in ('stable_s', 'fresh_pair_s'):
            valid = [r for r in active if r[key] is not None]
            delta = [r[key]-by_key[r['seed'], 1, 1][key] for r in valid
                     if by_key[r['seed'], 1, 1][key] is not None]
            stats[key] = dict(locks=len(valid), median=median(r[key] for r in valid) if valid else None,
                              matched=len(delta), faster=sum(x < 0 for x in delta),
                              slower=sum(x > 0 for x in delta),
                              mean_delta=mean(delta) if delta else None)
        result[str(window)] = stats
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--out', type=Path, default=Path('reports/confirmation'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--reference-only', action='store_true')
    mode.add_argument('--fixed-only', action='store_true',
                      help='Check the three diagnostic cases with constant RGB delays')
    mode.add_argument('--replay', type=int, choices=(*REFERENCE, *SEEDS, *VALIDATION), metavar='SEED')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        replay = partial(trial, out=args.out)
        if args.replay is not None:
            research.run_batch(pool, list(jobs([args.replay])), args.out/f'replay-{args.replay}.csv', replay)
            return
        if not args.fixed_only:
            research.run_batch(pool, list(jobs(REFERENCE)), args.out/'reference.csv', replay)
            if args.reference_only:
                return
            for name, seeds in [('flights', SEEDS), ('validation', VALIDATION)]:
                rows = research.run_batch(pool, list(jobs(seeds)), args.out/f'{name}.csv', trial)
                research.save(args.out/f'{name}.json', summarize(rows, seeds))
        cases = [(s, d, n) for s in DIAGNOSTIC for d in (4, 12, 24) for n in WINDOWS]
        research.run_batch(pool, cases, args.out/'fixed.csv', fixed_trial)


if __name__ == '__main__':
    main()
