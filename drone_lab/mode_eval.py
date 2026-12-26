"""Offline CF2X flights with delayed, lost and replayed camera feedback."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import ceil, dist
from multiprocessing import get_context
from pathlib import Path
from statistics import mean

from . import latency_eval as study
from . import research
from .experiment import simulate, write_csv
from .latency_schedule import BoundedReceipt, MAX_WAIT, ModeReserve, PERIOD
from .mode_channel import DELAYS, STRATEGIES, ModeChannel, ReceivingCamera, ReportingPilot
from .retraction import DeferredPilot

SEEDS = (1934, 1945, 1956)
# Add pairs that restore FOLLOW 90, 20 and 10 ms before the camera decision.
CASES = {**study.CASES, 'edge90': (31, 18, 10),
         'edge20': (31, 20, 10), 'edge10': (31, 21, 10)}
HISTORY = 'medium'
CONTROLS = (('off', 'none'), ('local', 'none'))
ARMS = (*CONTROLS, *product(DELAYS, STRATEGIES))


def jobs(seeds=SEEDS, cases=tuple(CASES)):
    return [(seed, case, fault, policy) for seed, case in product(seeds, cases)
            for fault, policy in ARMS]


def flight(job, exchange=None, *, channel=None):
    seed, case, fault, policy = job
    link = None
    if (fault, policy) in CONTROLS:
        pilot = DeferredPilot(controller='pid', follow_xy=True)
        if fault == 'off':
            camera = BoundedReceipt(PERIOD, limit=MAX_WAIT)
        else:
            camera = ModeReserve(PERIOD, following=lambda: pilot.mode == 'FOLLOW')
            camera.fixed_limit = MAX_WAIT
    else:
        link = channel if channel is not None else ModeChannel(policy, fault, exchange)
        pilot = ReportingPilot(channel=link, controller='pid', follow_xy=True)
        camera = ReceivingCamera(channel=link)
    config = dict(research.conditions(seed), scenario='combined', delay_ticks=10)
    trace = simulate(research.worker_camera(), 'pid', duration=study.END*study.DT,
                     estimator='ekf_guard', period=PERIOD, gains=research.BASELINE_PID,
                     record_guidance=True, pilot_factory=lambda **kwargs: pilot,
                     schedule_factory=lambda *_: camera,
                     result_transport=study.transport(HISTORY, case, cases=CASES), **config)
    return trace, camera.limit, camera.sample, link


def measure(job, trace, limit, sample, link):
    seed, case, fault, policy = job
    variant = 'cap330' if fault == 'off' else 'mode'
    row = study.measure((seed, HISTORY, case, variant), trace, limit, sample, cases=CASES)
    if limit != MAX_WAIT:
        raise ValueError('Unexpected change in confirmation limit')
    # All arms share the same prefix through the third exposure.
    when = max(1184, row['third_capture_tick']+10)
    local = trace[when-1]['mode']
    if link is None:
        age = 10 if fault == 'local' else None
        latest = local if fault == 'local' else None
        sent = received = rejected = dropped = 0
    else:
        decision = link.decision
        if not decision or decision['decision_tick'] != when or decision['shift'] != row['shifted']:
            raise ValueError('Feedback decision inconsistent with camera')
        age, latest = decision['age_ms'], decision['last_mode']
        if age is None or age < 10 or latest != trace[when-age//10]['mode']:
            raise ValueError('Missing or inconsistent source state')
        sent, received = link.sent, link.delivered
        dropped, rejected = link.dropped, link.inbox.rejected
        if sent-dropped+int(fault == 'replay') != received+len(link.queue):
            raise ValueError('Unaccounted mode messages')
    # A minimum or peak before the scheduling decision can mask later
    # changes. Retain the original metrics and score the suffix separately.
    after_min = min(4.+r['distance_error_m'] for r in trace[when:])
    after_peak = max(dist(a['command_xy'], b['command_xy'])
                     for a, b in zip(trace[when-1:], trace[when:]))
    row.update(policy=policy, fault=fault, decision_tick=when, local_mode=local,
               after_min_m=after_min, after_peak_mps2=after_peak,
               last_mode=latest, age_ms=age, sent=sent, delivered=received,
               rejected=rejected, dropped=dropped)
    if (row['violation'] or row['gate_breaches'] or row['withdrawn_ticks'] or
            row['losses'] != 1 or row['reaction_ms'] != 0 or row['lost_tick'] != study.DISPUTE or
            row['stable_tick'] is None or row['outside_ms'] != row['recovery_ms']):
        raise ValueError('Check safety or FOLLOW recovery')
    return row


def trial(job):
    return measure(job, *flight(job))


def compare(rows, seeds, cases):
    index = {(r['seed'], r['case'], r['fault'], r['policy']): r for r in rows}
    if not index or len(rows) != len(index) or set(index) != set(jobs(seeds, cases)):
        raise ValueError('Missing or duplicate channel experiment')
    pairs = []
    for seed, case in product(seeds, cases):
        base, local = (index[seed, case, *arm] for arm in CONTROLS)
        expected = local['local_mode'] != 'FOLLOW'
        if base['shifted'] or local['shifted'] != expected:
            raise ValueError('Unexpected control decision')
        branches = {False: base}
        for fault, policy in ARMS:
            r = index[seed, case, fault, policy]
            if any(r[key] != base[key] for key in ('second_capture_tick', 'third_capture_tick',
                                                    'decision_tick', 'local_mode')):
                raise ValueError('Mode transport affected the flight before the decision')
            # Apart from changing two exposure times, feedback must have
            # no effect on the simulated motion or controller.
            reference = branches.setdefault(r['shifted'], r)
            for key in ('fourth_capture_tick', 'fifth_capture_tick', 'outside_ms', 'stable_tick',
                        'min_distance_m', 'peak_delta_a_mps2', 'range_rmse_m', 'alt_rmse_m',
                        'after_min_m', 'after_peak_mps2'):
                if r[key] != reference[key]:
                    raise ValueError(f'Diverged on identical captures: {key}')
            t = r['outside_ms']
            if policy == 'none':
                continue
            pairs.append(dict(seed=seed, case=case, fault=fault, policy=policy,
                              off_ms=base['outside_ms'], local_ms=local['outside_ms'],
                              outside_ms=t, gain_ms=base['outside_ms']-t,
                              delay_vs_local_ms=t-local['outside_ms'],
                              changed=r['shifted'] != expected,
                              missed=not r['shifted'] and expected,
                              extra=r['shifted'] and not expected,
                              no_gain=r['shifted'] and t >= base['outside_ms'],
                              delta_min_m=r['min_distance_m']-local['min_distance_m'],
                              delta_peak_mps2=r['peak_delta_a_mps2']-local['peak_delta_a_mps2']))
    return pairs


def aggregate(rows, pairs):
    times = sorted(r['outside_ms'] for r in rows)
    group = dict(flights=len(rows), mean_ms=mean(times), p95_ms=times[ceil(.95*len(times))-1],
                 worst_ms=max(times), shifted=sum(r['shifted'] for r in rows),
                 sent=sum(r['sent'] for r in rows), rejected=sum(r['rejected'] for r in rows),
                 min_distance_m=min(r['min_distance_m'] for r in rows),
                 max_delta_a_mps2=max(r['peak_delta_a_mps2'] for r in rows))
    if pairs:
        for name in ('changed', 'missed', 'extra', 'no_gain'):
            group[name] = sum(r[name] for r in pairs)
        group['slower'] = sum(r['delay_vs_local_ms'] > 0 for r in pairs)
    return group


def save(out, rows, seeds, cases):
    pairs = compare(rows, seeds, cases)
    report = dict(flights=len(rows), pairs=len(pairs))
    for control, _ in CONTROLS:
        report[control] = aggregate([r for r in rows if r['fault'] == control], [])
    for policy in STRATEGIES:
        report[policy] = {}
        for fault in ('all', *DELAYS):
            def select(items):
                return [r for r in items if r['policy'] == policy and
                        (fault == 'all' or r['fault'] == fault)]
            report[policy][fault] = aggregate(select(rows), select(pairs))
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'flights.csv', rows)
    write_csv(out/'pairs.csv', pairs)
    research.save(out/'summary.json', report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/mode'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--seed', type=int, choices=SEEDS)
    parser.add_argument('--case', choices=CASES)
    args = parser.parse_args()
    seeds = (args.seed,) if args.seed is not None else SEEDS
    cases = (args.case,) if args.case else tuple(CASES)
    grid = jobs(seeds, cases)
    rows = []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for i, row in enumerate(pool.map(trial, grid), 1):
            rows.append(row)
            if i % len(ARMS) == 0:
                print(f'{i}/{len(grid)} flights', flush=True)
    save(args.out, rows, seeds, cases)
