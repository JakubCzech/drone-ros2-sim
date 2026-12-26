"""Exercise the CF2X RGB receiver near the previous exposure's deadline."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

import numpy as np

from . import research
from .altitude import diagnostics
from .control import DT, Pilot
from .experiment import simulate, write_csv
from .risk_eval import tick

SEEDS = tuple(range(1800, 1827, 3))
OFFSETS = (-1, 0, 1)
CONFLICTS = ('miss_last', 'hit_last')
CASES = ('single', 'duplicate', 'reordered', *CONFLICTS)
POLICIES = ('last', 'guard')
ANCHOR, LATE, TARGET = 1050, 1075, 1100
DEADLINE = ANCHOR + 80
START, END = DEADLINE-1, 1300
MISS = (0., False, 0.)


class _LastWins(Pilot):
    """Receiver from 1.12, for offline comparison only."""
    def observe(self, t, bearing, visible, vertical=None):
        if self.observed_at is None or t >= self.observed_at:
            self.observed_at = t
            self.vertical = vertical
            self.bearing = float(bearing) if visible and np.isfinite(bearing) else None


def packets(case, offset, stamp, latency, result):
    """Inject a transport fault, keeping the camera exposure schedule fixed."""
    if case not in CASES or offset not in OFFSETS:
        raise ValueError('Unknown delivery scenario')
    arrival = DEADLINE+offset
    if stamp == LATE:
        return ((arrival+1-stamp, result),) if case == 'reordered' else ()
    if stamp != TARGET:
        return ((latency, result),)
    delay = arrival-stamp
    hit = delay, result
    if case == 'duplicate':
        return hit, (delay+1, result)
    if case == 'miss_last':
        return hit, (delay, MISS)
    if case == 'hit_last':
        return (delay, MISS), hit
    return (hit,)


def jobs(seeds=SEEDS):
    return list(product(seeds, OFFSETS, CASES, POLICIES))


def flight(job):
    seed, offset, case, policy = job
    if policy not in POLICIES:
        raise ValueError('Unknown receiver')
    config = dict(research.conditions(seed), scenario='combined', delay_ticks=10)
    return simulate(research.worker_camera(), 'pid', duration=END*DT, estimator='ekf_guard',
                    period=25, gains=research.BASELINE_PID, record_guidance=True,
                    pilot_factory=Pilot if policy == 'guard' else _LastWins,
                    result_transport=lambda *args: packets(case, offset, *args), **config)


def validate_injection(trace, offset, case):
    """Check arrivals independently of the injector, including callback order."""
    if len(trace) != END or any(tick(r['time_s']) != i for i, r in enumerate(trace)):
        raise ValueError('Missing simulation ticks')
    expected = [i for i in range(0, END, 25) if not 800 <= i < 1000]
    if [i for i, r in enumerate(trace) if r['captured']] != expected:
        raise ValueError('Unexpected exposure schedule')
    if tick(trace[START-1]['accepted_at_s']) != ANCHOR:
        raise ValueError('The last accepted exposure is not the test anchor')
    arrival = DEADLINE+offset
    expected = [(arrival, TARGET, True)]
    if case == 'duplicate':
        expected.append((arrival+1, TARGET, True))
    elif case == 'reordered':
        expected.append((arrival+1, LATE, True))
    elif case == 'miss_last':
        expected.append((arrival, TARGET, False))
    elif case == 'hit_last':
        expected.insert(0, (arrival, TARGET, False))
    received = [(i, stamp, visible) for i, r in enumerate(trace)
                for stamp, visible in r['received'] if stamp in (LATE, TARGET)]
    if received != expected or sum(r['stale_results'] for r in trace) != int(case == 'reordered'):
        raise ValueError('Transport fault missing or delivered in the wrong order')


def recovery(modes):
    """Time from first interruption until the start of 20 consecutive FOLLOW ticks."""
    losses = [i for i in range(START, len(modes))
              if modes[i-1] == 'FOLLOW' and modes[i] != 'FOLLOW']
    if not losses:
        return 0, None, 0
    streak = 0
    for i in range(losses[0], len(modes)):
        streak = streak+1 if modes[i] == 'FOLLOW' else 0
        if streak == 20:
            return len(losses), losses[0], 10*(i-19-losses[0])
    return len(losses), losses[0], None


def measure(job, trace):
    seed, offset, case, policy = job
    validate_injection(trace, offset, case)
    modes = [r['mode'] for r in trace]
    losses, first, delay = recovery(modes)
    arrival = DEADLINE+offset
    accepted = [tick(r['accepted_at_s']) for r in trace]
    if any((stamp is not None) != (mode == 'FOLLOW') or
           (stamp is not None and not 0 <= i-stamp < 80)
           for i, (mode, stamp) in enumerate(zip(modes, accepted))):
        raise ValueError('Stale or inconsistent track')
    motion = np.array([[r['x_m'], r['y_m'], r['z_m'], *r['command_xy']] for r in trace])
    if not np.isfinite(motion).all():
        raise ValueError('Non-finite state or guidance')
    changes = np.linalg.norm(np.diff(motion[START-1:, 3:], axis=0), axis=1)
    state = trace[arrival]
    stats = diagnostics(trace)
    row = dict(seed=seed, offset_ms=offset*10, case=case, policy=policy,
               arrival_tick=arrival, mode=state['mode'], visible=state['visible'],
               accepted_tick=accepted[arrival], losses=losses, first_loss_tick=first,
               recovery_ms=delay, outside_ms=10*sum(m != 'FOLLOW' for m in modes[START:]),
               peak_delta_a_mps2=float(max(changes)), min_distance_m=stats['min_distance'],
               range_rmse_m=stats['range_rmse'], alt_rmse_m=stats['alt_rmse'],
               frames=sum(r['captured'] for r in trace), violation=stats['violation'],
               gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace))
    # Compare all ticks within a run, without tolerance or rounding.
    signature = (modes, accepted, [r['visible'] for r in trace], motion.tobytes())
    return row, signature


def trial(job):
    return measure(job, flight(job))


def compare(measurements, seeds):
    rows, pairs = [], []
    by_key = {}
    for row, signature in measurements:
        key = row['seed'], row['offset_ms'], row['case'], row['policy']
        if key in by_key:
            raise ValueError('Repeated trial')
        by_key[key] = signature
        rows.append(row)
    if set(by_key) != {(s, 10*o, c, p) for s, o, c, p in jobs(seeds)}:
        raise ValueError('Incomplete comparison')
    for seed, offset in product(seeds, OFFSETS):
        def result(case, policy):
            return by_key[seed, 10*offset, case, policy]

        for policy in POLICIES:
            single = result('single', policy)
            for case in ('duplicate', 'reordered'):
                if result(case, policy) != single:
                    raise ValueError(f'Unexpected {case} effect')
            if single != result('single', 'last'):
                raise ValueError('Receiver changed an unambiguous flight')
            a, b = (result(c, policy) for c in CONFLICTS)
            pairs.append(dict(seed=seed, offset_ms=offset*10, policy=policy,
                              different_ticks=sum(x != y for x, y in zip(a[0], b[0])),
                              different_flight=a != b))
    return rows, pairs


def aggregate(rows):
    recovery_times = [r['recovery_ms'] for r in rows if r['losses'] and r['recovery_ms'] is not None]
    return dict(flights=len(rows), interruptions=sum(r['losses'] for r in rows),
                incomplete=sum(r['recovery_ms'] is None for r in rows),
                median_recovery_ms=median(recovery_times) if recovery_times else None,
                mean_outside_ms=mean(r['outside_ms'] for r in rows),
                max_delta_a_mps2=max(r['peak_delta_a_mps2'] for r in rows),
                min_distance_m=min(r['min_distance_m'] for r in rows),
                mean_range_rmse_m=mean(r['range_rmse_m'] for r in rows),
                mean_alt_rmse_m=mean(r['alt_rmse_m'] for r in rows))


def save(out, rows, pairs):
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'flights.csv', rows)
    write_csv(out/'orders.csv', pairs)
    groups = []
    for offset, case, policy in product(OFFSETS, CASES, POLICIES):
        selected = [r for r in rows if r['case'] == case and r['policy'] == policy
                    and r['offset_ms'] == 10*offset]
        groups.append(dict(offset_ms=10*offset, case=case, policy=policy, **aggregate(selected)))
    write_csv(out/'groups.csv', groups)
    summary = dict(flights=len(rows), violations=sum(r['violation'] for r in rows),
                   gate_breaches=sum(r['gate_breaches'] for r in rows))
    for policy in POLICIES:
        conflicts = [r for r in rows if r['policy'] == policy and r['case'] in CONFLICTS]
        orders = [p for p in pairs if p['policy'] == policy]
        summary[policy] = dict(pairs=len(orders),
                               order_sensitive=sum(p['different_flight'] for p in orders),
                               conflict_visible=sum(r['visible'] for r in conflicts),
                               **aggregate(conflicts))
    research.save(out/'summary.json', summary)
    if (summary['guard']['order_sensitive'] or summary['guard']['conflict_visible']
            or summary['violations'] or summary['gate_breaches']
            or any(r['recovery_ms'] is None for r in rows)):
        raise RuntimeError('Receiver, recovery or lane check failed. Inspect the reports.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/delivery'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--seed', type=int, choices=SEEDS)
    args = parser.parse_args()
    seeds = (args.seed,) if args.seed is not None else SEEDS
    rows, pairs = [], []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for seed in seeds:
            trials = pool.map(trial, jobs((seed,)))
            flights, orders = compare(trials, (seed,))
            rows.extend(flights)
            pairs.extend(orders)
            print(f'{len(rows)}/{len(jobs(seeds))} flights', flush=True)
    save(args.out, rows, pairs)
