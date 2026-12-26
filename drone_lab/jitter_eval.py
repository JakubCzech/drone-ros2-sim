"""Dynamic reproduction of the v1.14 camera jitter matrix on a synthetic CF2X."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import ceil
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

from . import research
from .confirmation_schedule import ReceiptSchedule, SpreadSchedule
from .control import DT
from .delivery_eval import ANCHOR, END, LATE, TARGET
from .experiment import simulate, write_csv
from .retraction import ConflictSchedule, DeferredPilot
from .retraction_eval import START, check_observation_ages, packets, recovery_metrics
from .risk_eval import tick

SEEDS = (1849, 1855, 1870)
DELAYS = (4, 10, 19, 20, 28)
SCHEDULES = dict(immediate=None, advance=ConflictSchedule, spread=SpreadSchedule,
                 receipt=ReceiptSchedule)
FIRST = TARGET+25
DISPUTE = FIRST


def jobs(seeds=SEEDS):
    return list(product(seeds, DELAYS, DELAYS, SCHEDULES))


def transport(first, second):
    """Delay by capture order, so an earlier exposure has the same service time."""
    times = iter((first, second))

    def deliver(stamp, latency, result):
        if stamp > TARGET:
            return ((next(times, latency), result),)
        return packets(-6, 'positive_first', 1, stamp, latency, result)

    return deliver


def flight(job):
    seed, first, second, policy = job
    if first not in DELAYS or second not in DELAYS or policy not in SCHEDULES:
        raise ValueError('Unknown jitter scenario')
    config = dict(research.conditions(seed), scenario='combined', delay_ticks=10)
    return simulate(research.worker_camera(), 'pid', duration=END*DT, estimator='ekf_guard',
                    period=25, gains=research.BASELINE_PID, record_guidance=True,
                    pilot_factory=None if policy == 'immediate' else DeferredPilot,
                    schedule_factory=SCHEDULES[policy],
                    result_transport=transport(first, second), **config)


def measure(job, trace):
    seed, first, second, policy = job
    if len(trace) != END or any(tick(r['time_s']) != i for i, r in enumerate(trace)):
        raise ValueError('Incomplete trajectory')
    check_observation_ages(trace)
    if tick(trace[START-1]['accepted_at_s']) != ANCHOR:
        raise ValueError('Reference shot missing')
    shots = [i for i, r in enumerate(trace) if r['captured']]
    regular = [i for i in range(0, END, 25) if not 800 <= i < 1000]
    # Only the second and third slots after the disputed shot may move.
    k = regular.index(FIRST)+1
    if (len(shots) != len(regular) or shots[:k] != regular[:k] or shots[k+2:] != regular[k+2:]
            or any(b-a < 10 for a, b in zip(shots, shots[1:]))):
        raise ValueError('Frame budget, phase or spacing changed')
    b, c = shots[k:k+2]
    deliveries = [(i, stamp, visible) for i, r in enumerate(trace)
                  for stamp, visible in r['received'] if stamp >= LATE]
    expected = [(START, TARGET), (DISPUTE, TARGET), (FIRST+first, FIRST),
                (b+second, b), *((s+10, s) for s in shots[k+1:])]
    if ([(i, s) for i, s, _ in deliveries] != sorted(expected)
            or [v for _, _, v in deliveries[:2]] != [True, False]):
        raise ValueError('Unexpected exposure or packet delivery')
    detections = {s: v for _, s, v in deliveries if s >= FIRST}
    metrics = recovery_metrics(trace, START, DISPUTE)
    max_gap = max(b-FIRST, c-b, 1200-c)
    return dict(seed=seed, first_ms=first*10, second_ms=second*10, policy=policy,
                first_detected=detections[FIRST], second_detected=detections[b],
                first_arrival_tick=FIRST+first, second_arrival_tick=b+second,
                reversed_order=FIRST+first > b+second, simultaneous=FIRST+first == b+second,
                first_used=any(r['visible'] and tick(r['observed_at_s']) == FIRST
                               for r in trace[FIRST:]),
                third_capture_tick=c, max_gap_ms=max_gap*10, **metrics)


def trial(job):
    return measure(job, flight(job))


def compare(rows, seeds):
    index = {(r['seed'], r['first_ms'], r['second_ms'], r['policy']): r for r in rows}
    required = {(s, a*10, b*10, p) for s, a, b, p in jobs(seeds)}
    if not rows or len(index) != len(rows) or set(index) != required:
        raise ValueError('Missing or duplicate matched flight')
    result = []
    for s, a, b in product(seeds, DELAYS, DELAYS):
        key = s, a*10, b*10
        cohort = [index[(*key, p)] for p in SCHEDULES]
        base, old, spread, new = cohort
        if old['second_capture_tick'] != spread['second_capture_tick']:
            raise ValueError('Spread changed the second capture')
        t0, t1, t2, t3 = (r['outside_ms'] for r in cohort)
        result.append(dict(seed=s, first_ms=a*10, second_ms=b*10,
                           immediate_ms=t0, advance_ms=t1, spread_ms=t2, receipt_ms=t3,
                           spread_gain_ms=t1-t2, receipt_gain_ms=t2-t3,
                           gain_vs_114_ms=t1-t3, gain_vs_default_ms=t0-t3,
                           delta_min_m=new['min_distance_m']-old['min_distance_m'],
                           delta_peak_mps2=new['peak_delta_a_mps2']-old['peak_delta_a_mps2']))
    return result


def aggregate(rows):
    times = sorted(r['outside_ms'] for r in rows)
    return dict(flights=len(rows), mean_ms=mean(times), median_ms=median(times),
                p95_ms=times[ceil(.95*len(times))-1], worst_ms=max(times),
                repeated_losses=sum(max(0, r['losses']-1) for r in rows),
                reversed_order=sum(r['reversed_order'] for r in rows),
                simultaneous=sum(r['simultaneous'] for r in rows),
                unused_first=sum(not r['first_used'] for r in rows),
                withdrawn_ticks=sum(r['withdrawn_ticks'] for r in rows),
                max_gap_ms=max(r['max_gap_ms'] for r in rows),
                min_distance_m=min(r['min_distance_m'] for r in rows),
                max_delta_a_mps2=max(r['peak_delta_a_mps2'] for r in rows),
                mean_range_rmse_m=mean(r['range_rmse_m'] for r in rows),
                mean_alt_rmse_m=mean(r['alt_rmse_m'] for r in rows))


def save(out, rows, seeds):
    pairs = compare(rows, seeds)
    summary = dict(flights=len(rows), violations=sum(r['violation'] for r in rows),
                   gate_breaches=sum(r['gate_breaches'] for r in rows))
    for policy in SCHEDULES:
        summary[policy] = aggregate([r for r in rows if r['policy'] == policy])
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'flights.csv', rows)
    write_csv(out/'pairs.csv', pairs)
    research.save(out/'summary.json', summary)
    if (summary['violations'] or summary['gate_breaches']
            or any(r['reaction_ms'] != 0 or r['lost_tick'] != DISPUTE or r['stable_tick'] is None
                   for r in rows)
            or any(r['max_gap_ms'] > 330 or r['withdrawn_ticks'] for r in rows
                   if r['policy'] in ('spread', 'receipt'))):
        raise RuntimeError('Recovery or constraint failure. Inspect the reports.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/jitter'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--seed', type=int, choices=SEEDS)
    args = parser.parse_args()
    seeds = (args.seed,) if args.seed is not None else SEEDS
    cases = jobs(seeds)
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        rows = []
        for i, row in enumerate(pool.map(trial, cases), 1):
            rows.append(row)
            if i % 10 == 0:
                print(f'{i}/{len(cases)} flights', flush=True)
    save(args.out, rows, seeds)
