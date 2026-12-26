"""Compare fixed and causal history-based camera limits after a disputed result."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import ceil
from multiprocessing import get_context
from pathlib import Path
from statistics import mean

from . import research
from .control import DT
from .delivery_eval import ANCHOR, END, TARGET
from .experiment import simulate, write_csv
from .jitter_eval import DISPUTE, FIRST
from .latency_schedule import BoundedReceipt, ModeReserve, PERIOD, ReserveSchedule
from .retraction import DeferredPilot
from .retraction_eval import START, check_observation_ages, packets, recovery_metrics
from .risk_eval import tick

SEEDS = (1892, 1903, 1914)
HISTORIES = {'fast': (8, 11, 13), 'medium': (20, 24, 26), 'slow': (27, 30, 32)}
PRIOR = (1000, 1025, ANCHOR)
LIMITS = {'cap250': 25, 'cap290': 29, 'cap330': 33,
          'history': None, 'reserve': None, 'mode': None}
# Delay in ticks for each of the first three exposures after the dispute.
# Every past profile is crossed with every future, including abrupt changes.
CASES = {
    'quick': (11, 4, 10),
    'medium_short': (26, 4, 10),
    'medium_long': (26, 17, 10),
    'slow_short': (31, 4, 10),
    'slow_long': (31, 17, 10),
    'first_lost': (None, 18, 17),
    'first_lost_slow_second': (None, 20, 4),
    'first_two_lost': (None, None, 10),
    'last_two_lost': (28, None, None),
}


def jobs(seeds=SEEDS, histories=tuple(HISTORIES)):
    return list(product(seeds, histories, CASES, LIMITS))


def transport(history, case, *, cases=CASES):
    earlier = dict(zip(PRIOR, HISTORIES[history]))
    delays = iter(cases[case])

    def deliver(stamp, latency, result):
        if stamp <= TARGET:
            return packets(-6, 'positive_first', 1, stamp, earlier.get(stamp, latency), result)
        delay = next(delays, latency)
        return () if delay is None else ((delay, result),)

    return deliver


def flight(job):
    seed, history, case, policy = job
    pilot = DeferredPilot(controller='pid', follow_xy=True)
    if policy == 'mode':
        schedule = ModeReserve(PERIOD, following=lambda: pilot.mode == 'FOLLOW')
    else:
        factory = ReserveSchedule if policy == 'reserve' else BoundedReceipt
        schedule = factory(PERIOD, limit=LIMITS[policy])
    config = dict(research.conditions(seed), scenario='combined', delay_ticks=10)
    trace = simulate(research.worker_camera(), 'pid', duration=END*DT, estimator='ekf_guard',
                     period=PERIOD, gains=research.BASELINE_PID, record_guidance=True,
                     pilot_factory=lambda **kwargs: pilot, schedule_factory=lambda *_: schedule,
                     result_transport=transport(history, case), **config)
    return trace, schedule.limit, schedule.sample


def measure(job, trace, limit, sample, *, cases=CASES):
    seed, history, case, policy = job
    if len(trace) != END or any(tick(r['time_s']) != i for i, r in enumerate(trace)):
        raise ValueError('Incomplete trajectory')
    check_observation_ages(trace)
    if tick(trace[START-1]['accepted_at_s']) != ANCHOR or sample != HISTORIES[history]:
        raise ValueError('Unexpected pre-dispute observations')
    if not PERIOD <= limit <= 33 or LIMITS[policy] not in (None, limit):
        raise ValueError('Invalid confirmation limit')
    shots = [i for i, r in enumerate(trace) if r['captured']]
    regular = [i for i in range(0, END, PERIOD) if not 800 <= i < 1000]
    k = regular.index(FIRST)
    if len(shots) != len(regular) or shots[:k+1] != regular[:k+1] or shots[k+5:] != regular[k+5:]:
        raise ValueError('Camera budget or phase changed')
    after = shots[k:]
    gaps = [b-a for a, b in zip(after, after[1:])]
    if min(gaps) < 10 or max(gaps) > 33 or gaps[0] > limit:
        raise ValueError('Inter-frame interval exceeded its bounds')
    moved = after[3] < regular[k+3]
    if policy not in ('reserve', 'mode') and after[3:5] != regular[k+3:k+5]:
        raise ValueError('Shifted late exposures in the control group')
    # Independent packet oracle, including all losses after the camera restart.
    arrivals = [(i, stamp, hit) for i, r in enumerate(trace)
                for stamp, hit in r['received'] if stamp >= PRIOR[0]]
    required = [(s+d, s, True) for s, d in zip(PRIOR, sample, strict=True)]
    required.extend([(START, TARGET, True), (DISPUTE, TARGET, False)])
    required.extend((s+d, s, True) for s, d in zip(after, (*cases[case], 10, 10, 10, 10),
                                                  strict=True) if d is not None)
    if arrivals != sorted(required):
        raise ValueError('Unexpected timing, missed detection or packet loss')
    stats = recovery_metrics(trace, START, DISPUTE)
    return dict(seed=seed, history=history, case=case, policy=policy,
                limit_ms=10*limit, missing=cases[case].count(None),
                third_capture_tick=after[2], fourth_capture_tick=after[3],
                fifth_capture_tick=after[4], shifted=moved, max_gap_ms=10*max(gaps),
                first_used=any(r['visible'] and tick(r['observed_at_s']) == FIRST
                               for r in trace[FIRST:]), **stats)


def trial(job):
    return measure(job, *flight(job))


def compare(rows, seeds, histories):
    index = {(r['seed'], r['history'], r['case'], r['policy']): r for r in rows}
    if not index or len(index) != len(rows) or set(index) != set(jobs(seeds, histories)):
        raise ValueError('Missing or duplicate flight in matched group')
    pairs = []
    for key in product(seeds, histories, CASES):
        group = {p: index[(*key, p)] for p in LIMITS}
        base, past, extra, mode = (group[p] for p in ('cap330', 'history', 'reserve', 'mode'))
        for candidate in (extra, mode):
            if any(past[k] != candidate[k] for k in
                   ('limit_ms', 'second_capture_tick', 'third_capture_tick')):
                raise ValueError('Reserve changed an earlier decision')
            if not candidate['shifted'] and any(past[k] != candidate[k] for k in past if k != 'policy'):
                raise ValueError('Change without a reserve action')
        times = {p+'_ms': r['outside_ms'] for p, r in group.items()}
        pairs.append(dict(seed=key[0], history=key[1], case=key[2], **times,
                          chosen_ms=past['limit_ms'], rgb_shift=extra['shifted'], mode_shift=mode['shifted'],
                          history_gain_ms=base['outside_ms']-past['outside_ms'],
                          reserve_gain_ms=past['outside_ms']-extra['outside_ms'],
                          mode_gain_ms=extra['outside_ms']-mode['outside_ms'],
                          net_gain_ms=base['outside_ms']-mode['outside_ms'],
                          delta_min_m=mode['min_distance_m']-base['min_distance_m'],
                          delta_peak_mps2=mode['peak_delta_a_mps2']-base['peak_delta_a_mps2']))
    return pairs


def aggregate(rows):
    times = sorted(r['outside_ms'] for r in rows)
    return dict(flights=len(rows), mean_ms=mean(times), p95_ms=times[ceil(.95*len(times))-1],
                worst_ms=max(times), shifted=sum(r['shifted'] for r in rows),
                withdrawn_ticks=sum(r['withdrawn_ticks'] for r in rows),
                repeated_losses=sum(max(0, r['losses']-1) for r in rows),
                min_distance_m=min(r['min_distance_m'] for r in rows),
                max_delta_a_mps2=max(r['peak_delta_a_mps2'] for r in rows),
                mean_range_rmse_m=mean(r['range_rmse_m'] for r in rows),
                mean_alt_rmse_m=mean(r['alt_rmse_m'] for r in rows))


def save(out, rows, seeds, histories):
    pairs = compare(rows, seeds, histories)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'flights.csv', rows)
    write_csv(out/'pairs.csv', pairs)
    summary = dict(flights=len(rows), violations=sum(r['violation'] for r in rows),
                   gate_breaches=sum(r['gate_breaches'] for r in rows))
    for p in LIMITS:
        selected = [r for r in rows if r['policy'] == p]
        summary[p] = dict(all=aggregate(selected))
        for losses in (0, 1, 2):
            summary[p][f'lost_{losses}'] = aggregate([r for r in selected if r['missing'] == losses])
    research.save(out/'summary.json', summary)
    if (summary['violations'] or summary['gate_breaches'] or
            any(r['withdrawn_ticks'] or r['reaction_ms'] != 0 or r['lost_tick'] != DISPUTE
                or r['stable_tick'] is None for r in rows)):
        raise RuntimeError('Recovery or safety failure. Inspect the reports.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/latency'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--seed', type=int, choices=SEEDS)
    parser.add_argument('--history', choices=HISTORIES)
    args = parser.parse_args()
    seeds = (args.seed,) if args.seed is not None else SEEDS
    histories = (args.history,) if args.history else tuple(HISTORIES)
    cases = jobs(seeds, histories)
    rows = []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for i, row in enumerate(pool.map(trial, cases), 1):
            rows.append(row)
            if i % 15 == 0:
                print(f'{i}/{len(cases)} flights', flush=True)
    save(args.out, rows, seeds, histories)
