"""Simulated CF2X camera decisions with a stalled mode subscriber."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import ceil
from multiprocessing import get_context
from pathlib import Path
from statistics import mean

from . import mode_eval, research
from .experiment import write_csv
from .mode_backlog import Backlog, POLICIES, PROFILES

SEEDS = (1975, 1986, 1997)
CASES = ('quick', 'medium_short', 'edge90', 'edge20', 'first_lost_slow_second', 'last_two_lost')


def jobs(seeds=SEEDS, cases=CASES):
    return list(product(seeds, cases, PROFILES, POLICIES))


def flight(job):
    seed, case, profile, policy = job
    # The fault injector knows the fixture's clock. The camera still
    # computes its own decision time from the first three actual captures.
    link = Backlog(policy, profile, 1184 if case == 'quick' else 1185)
    return mode_eval.flight(job, channel=link)


def measure(job, trace, limit, sample, link):
    seed, case, profile, policy = job
    row = mode_eval.measure(job, trace, limit, sample, link)
    when = row['decision_tick']
    decision = link.decision
    if when != (1184 if case == 'quick' else 1185):
        raise ValueError('Unexpected time of camera decision')
    if trace[1120]['mode'] != 'FOLLOW' or trace[1125]['mode'] != 'HOLD':
        raise ValueError('Missing transition into HOLD')
    if not 0 < decision['taken_now'] <= link.budget and profile in ('tail', 'long', 'replay'):
        raise ValueError('Failed to service pending mode messages')
    if decision['knows_hold'] and not decision['saw_hold'] and policy != 'history':
        raise ValueError('No transition evidence available')
    row.update(pause_ms=10*(link.stop-link.start), **{k: decision[k] for k in
               ('taken_now', 'waiting', 'overwritten', 'saw_hold', 'knows_hold', 'refused')})
    row['extra'] = row['shifted'] and row['local_mode'] == 'FOLLOW'
    row['missed'] = not row['shifted'] and row['local_mode'] != 'FOLLOW'
    # Export only the arrivals up to the decision, not subsequent states.
    stream = [dict(case=case, fault=profile, sent_tick=t, source_tick=n.source,
                   mode=n.mode, hold_start=n.hold_start, decision_tick=when)
              for t, n in link.stream if t < when]
    return row, stream


def trial(job):
    return measure(job, *flight(job))


def aggregate(rows):
    ages = sorted(r['age_ms'] for r in rows)
    times = sorted(r['outside_ms'] for r in rows)
    p95 = ceil(.95*len(rows))-1
    return dict(flights=len(rows), age_p95_ms=ages[p95], age_mean_ms=mean(ages),
                time_p95_ms=times[p95], time_mean_ms=mean(times),
                lost_hold=sum(not r['knows_hold'] for r in rows),
                extra=sum(r['extra'] for r in rows), missed=sum(r['missed'] for r in rows),
                overwritten=sum(r['overwritten'] for r in rows),
                max_batch=max(r['taken_now'] for r in rows),
                min_distance_m=min(r['min_distance_m'] for r in rows),
                max_peak_mps2=max(r['after_peak_mps2'] for r in rows))


def compare(results, seeds, cases):
    index = {(r['seed'], r['case'], r['fault'], r['policy']): (r, stream)
             for r, stream in results}
    if not index or len(index) != len(results) or set(index) != set(jobs(seeds, cases)):
        raise ValueError('Missing or duplicate receiver experiment')
    pairs, inputs = [], []
    for seed, case in product(seeds, cases):
        local = index[seed, case, 'open', 'latest'][0]
        if local['extra'] or local['missed']:
            raise ValueError('Uninterrupted reference did not match local state')
        branches = {}
        for fault in PROFILES:
            reference = index[seed, case, fault, 'latest'][1]
            inputs.extend(dict(seed=seed, **packet) for packet in reference)
            for policy in POLICIES:
                row, stream = index[seed, case, fault, policy]
                if stream != reference or row['local_mode'] != local['local_mode']:
                    raise ValueError('Mismatched mode input before camera decision')
                # The timestamp of HOLD must not affect motion or state ordering.
                if policy == 'history':
                    base = index[seed, case, fault, 'drain'][0]
                    if any(row[k] != base[k] for k in row if k not in ('policy', 'knows_hold')):
                        raise ValueError('Diagnostic field affected the camera decision')
                same = branches.setdefault(row['shifted'], row)
                for k in ('outside_ms', 'min_distance_m', 'after_min_m', 'after_peak_mps2',
                          'range_rmse_m', 'alt_rmse_m'):
                    if same[k] != row[k]:
                        raise ValueError(f'Different motion with the same schedule: {k}')
                pairs.append(dict(seed=seed, case=case, fault=fault, policy=policy,
                                  age_delta_ms=row['age_ms']-local['age_ms'],
                                  time_delta_ms=row['outside_ms']-local['outside_ms'],
                                  min_delta_m=row['after_min_m']-local['after_min_m'],
                                  peak_delta_mps2=row['after_peak_mps2']-local['after_peak_mps2']))
    return pairs, inputs


def save(out, results, seeds, cases):
    pairs, inputs = compare(results, seeds, cases)
    rows = [r for r, _ in results]
    report = dict(flights=len(rows), streams=len(pairs)//len(POLICIES))
    for policy in POLICIES:
        group = [r for r in rows if r['policy'] == policy]
        report[policy] = dict(all=aggregate(group))
        for profile in PROFILES:
            report[policy][profile] = aggregate([r for r in group if r['fault'] == profile])
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'flights.csv', rows)
    write_csv(out/'pairs.csv', pairs)
    write_csv(out/'streams.csv', inputs)
    research.save(out/'summary.json', report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/backlog'))
    parser.add_argument('--seed', type=int, choices=SEEDS)
    parser.add_argument('--case', choices=CASES)
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    seeds = (args.seed,) if args.seed is not None else SEEDS
    cases = (args.case,) if args.case else CASES
    grid = jobs(seeds, cases)
    results = []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for i, result in enumerate(pool.map(trial, grid), 1):
            results.append(result)
            if i % 20 == 0:
                print(f'{i}/{len(grid)} flights', flush=True)
    save(args.out, results, seeds, cases)
