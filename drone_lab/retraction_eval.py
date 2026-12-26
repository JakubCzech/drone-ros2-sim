"""Interleave odometry with a pair of contradictory RGB reports in MuJoCo."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from statistics import mean, median

import numpy as np

from . import research
from .altitude import diagnostics
from .control import DT
from .delivery_eval import ANCHOR, DEADLINE, END, LATE, MISS, TARGET
from .experiment import simulate, write_csv
from .retraction import ConflictSchedule, DeferredPilot
from .risk_eval import tick

SEEDS = (1836, 1840, 1849, 1851, 1855, 1862)
OFFSETS = (-6, -1)
GAPS = (0, 1, 2, 5)
CASES = ('positive_first', 'negative_first')
POLICIES = ('immediate', 'wait', 'camera', 'advance')
START = DEADLINE+min(OFFSETS)


def jobs(seeds=SEEDS):
    cases = [('single', 0), *product(CASES, GAPS)]
    return [(seed, offset, case, gap, policy) for seed, offset, (case, gap), policy
            in product(seeds, OFFSETS, cases, POLICIES)]


def packets(offset, case, gap, stamp, latency, result):
    if stamp == LATE:
        return ()
    if stamp != TARGET:
        return ((latency, result),)
    delay = DEADLINE+offset-stamp
    if case == 'single':
        return ((delay, result),)
    a, b = (result, MISS) if case == 'positive_first' else (MISS, result)
    return (delay, a), (delay+gap, b)


def flight(job):
    seed, offset, case, gap, policy = job
    if job not in jobs((seed,)):
        raise ValueError('Unknown retraction scenario')
    config = dict(research.conditions(seed), scenario='combined', delay_ticks=10)
    return simulate(research.worker_camera(), 'pid', duration=END*DT, estimator='ekf_guard',
                    period=25, gains=research.BASELINE_PID, record_guidance=True,
                    pilot_factory=DeferredPilot if policy in ('wait', 'advance') else None,
                    schedule_factory=ConflictSchedule if policy in ('camera', 'advance') else None,
                    result_transport=lambda *args: packets(offset, case, gap, *args), **config)


def validate(job, trace):
    """Use actual arrivals and capture ticks as an oracle independent of the policy."""
    seed, offset, case, gap, policy = job
    if len(trace) != END or any(tick(r['time_s']) != i for i, r in enumerate(trace)):
        raise ValueError('Incomplete flight')
    if tick(trace[START-1]['accepted_at_s']) != ANCHOR:
        raise ValueError('Missing reference exposure')
    expected = [t for t in range(0, END, 25) if not 800 <= t < 1000]
    if policy in ('camera', 'advance') and case != 'single':
        expected[expected.index(1150)] = 1135
    if [t for t, r in enumerate(trace) if r['captured']] != expected:
        raise ValueError('Unexpected capture schedule')
    arrivals = [(t, s, v) for t, r in enumerate(trace) for s, v in r['received']
                if s in (LATE, TARGET)]
    first = DEADLINE+offset
    required = [(first, TARGET, case != 'negative_first')]
    if case != 'single':
        required.append((first+gap, TARGET, case == 'negative_first'))
    if arrivals != required:
        raise ValueError('Missing or reordered fault injection')
    check_observation_ages(trace)


def check_observation_ages(trace):
    for i, row in enumerate(trace):
        stamp = tick(row['accepted_at_s'])
        if (stamp is not None) != (row['mode'] == 'FOLLOW'):
            raise ValueError('Unmatched exposure and mode')
        if stamp is not None and not 0 <= i-stamp < 80:
            raise ValueError('Expired or future exposure in FOLLOW')
        if row['visible'] and not 0 <= i-tick(row['observed_at_s']) < 80:
            raise ValueError('Expired or future exposure in guidance')


def measure(job, trace):
    validate(job, trace)
    seed, offset, case, gap, policy = job
    first = DEADLINE+offset
    dispute = None if case == 'single' else first+gap
    return dict(seed=seed, offset_ms=offset*10, case=case, gap_ms=gap*10, policy=policy,
                **recovery_metrics(trace, first, dispute))


def recovery_metrics(trace, first, dispute):
    """Shared metrics for retractions and variable confirmation latency."""
    modes = [r['mode'] for r in trace]
    losses = [i for i in range(START, END) if modes[i-1] == 'FOLLOW' and modes[i] != 'FOLLOW']
    lost = losses[0] if losses else None
    stable = None
    if lost is not None:
        stable = next((i for i in range(lost+1, END-19)
                       if modes[i:i+20] == ['FOLLOW']*20), None)
    exposure_use = [i for i, r in enumerate(trace)
                    if r['visible'] and tick(r['observed_at_s']) == TARGET]
    reaction = None
    if dispute is not None:
        stopped = next((i for i in range(dispute, END)
                        if modes[i] == 'HOLD' and not trace[i]['visible']), None)
        if stopped is not None:
            reaction = (stopped-dispute)*10
        if any(i >= dispute for i in exposure_use):
            raise ValueError('Contradicted measurement still active')
    motion = np.array([[*r['command_xy'], r['x_m'], r['y_m'], r['z_m']] for r in trace])
    if not np.isfinite(motion).all():
        raise ValueError('Non-finite motion')
    changes = np.linalg.norm(np.diff(motion[START-1:, :2], axis=0), axis=1)
    stats = diagnostics(trace)
    row = dict(first_tick=first, dispute_tick=dispute, reaction_ms=reaction,
               first_use_tick=exposure_use[0] if exposure_use else None,
               withdrawn_ticks=len(exposure_use) if dispute is not None else 0,
               withdrawn_xy_ticks=sum(tick(trace[i]['accepted_at_s']) == TARGET
                                      for i in exposure_use) if dispute is not None else 0,
               losses=len(losses), lost_tick=lost, stable_tick=stable,
               recovery_ms=0 if lost is None else (stable-lost)*10 if stable else None,
               outside_ms=10*sum(m != 'FOLLOW' for m in modes[START:]),
               peak_delta_a_mps2=float(max(changes)), min_distance_m=stats['min_distance'],
               range_rmse_m=stats['range_rmse'], alt_rmse_m=stats['alt_rmse'],
               frames=sum(r['captured'] for r in trace),
               second_capture_tick=next(i for i in range(1126, END) if trace[i]['captured']),
               violation=stats['violation'],
               gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace))
    return row


def trial(job):
    return measure(job, flight(job))


def pair(rows, seeds):
    index = {(r['seed'], r['offset_ms'], r['case'], r['gap_ms'], r['policy']): r for r in rows}
    expected = {(s, o*10, c, g*10, p) for s, o, c, g, p in jobs(seeds)}
    if set(index) != expected or len(index) != len(rows) or not rows:
        raise ValueError('Incomplete or duplicate flight group')
    pairs = []
    for key, base in index.items():
        if key[-1] != 'immediate':
            continue
        wait, camera, advance = (index[(*key[:-1], p)] for p in ('wait', 'camera', 'advance'))
        for regular, earlier in ((base, camera), (wait, advance)):
            if base['case'] == 'single' and any(
                    earlier[k] != regular[k] for k in regular if k != 'policy'):
                raise ValueError('Camera intervention without a conflict')
            if any(earlier[k] != regular[k] for k in ('dispute_tick', 'lost_tick', 'withdrawn_ticks')):
                raise ValueError('Early exposure changed pre-intervention events')
        pairs.append(dict(seed=key[0], offset_ms=key[1], case=key[2], gap_ms=key[3],
                          base_outside_ms=base['outside_ms'], wait_outside_ms=wait['outside_ms'],
                          camera_outside_ms=camera['outside_ms'], advance_outside_ms=advance['outside_ms'],
                          wait_cost_ms=wait['outside_ms']-base['outside_ms'],
                          camera_gain_ms=base['outside_ms']-camera['outside_ms'],
                          camera_gain_after_wait_ms=wait['outside_ms']-advance['outside_ms'],
                          net_gain_ms=base['outside_ms']-advance['outside_ms'],
                          delta_min_m=advance['min_distance_m']-base['min_distance_m'],
                          delta_peak_mps2=advance['peak_delta_a_mps2']-base['peak_delta_a_mps2']))
    return pairs


def aggregate(rows):
    reactions = [r['reaction_ms'] for r in rows if r['reaction_ms'] is not None]
    delays = [r['recovery_ms'] for r in rows if r['losses'] and r['recovery_ms'] is not None]
    return dict(flights=len(rows), withdrawn_ticks=sum(r['withdrawn_ticks'] for r in rows),
                affected=sum(r['withdrawn_ticks'] > 0 for r in rows),
                max_reaction_ms=max(reactions, default=None),
                interruptions=sum(r['losses'] for r in rows),
                median_recovery_ms=median(delays) if delays else None,
                mean_outside_ms=mean(r['outside_ms'] for r in rows),
                max_delta_a_mps2=max(r['peak_delta_a_mps2'] for r in rows),
                min_distance_m=min(r['min_distance_m'] for r in rows),
                mean_range_rmse_m=mean(r['range_rmse_m'] for r in rows),
                mean_alt_rmse_m=mean(r['alt_rmse_m'] for r in rows))


def save(out, rows, seeds):
    pairs = pair(rows, seeds)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'flights.csv', rows)
    write_csv(out/'pairs.csv', pairs)
    groups = []
    for _, offset, case, gap, policy in jobs((seeds[0],)):
        data = [r for r in rows if (r['offset_ms'], r['case'], r['gap_ms'], r['policy'])
                == (10*offset, case, 10*gap, policy)]
        groups.append(dict(offset_ms=10*offset, case=case, gap_ms=10*gap, policy=policy,
                           **aggregate(data)))
    write_csv(out/'groups.csv', groups)
    summary = dict(flights=len(rows), violations=sum(r['violation'] for r in rows),
                   gate_breaches=sum(r['gate_breaches'] for r in rows))
    for policy in POLICIES:
        selected = [r for r in rows if r['policy'] == policy]
        summary[policy] = dict(
            conflicts=aggregate([r for r in selected if r['case'] in CASES]),
            clean=aggregate([r for r in selected if r['case'] == 'single']))
    research.save(out/'summary.json', summary)
    if (summary['violations'] or summary['gate_breaches'] or
            any(r['case'] in CASES and r['reaction_ms'] != 0 for r in rows) or
            any(r['recovery_ms'] is None for r in rows)):
        raise RuntimeError('Recovery or constraint failure. Inspect the reports.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/retraction'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--seed', type=int, choices=SEEDS)
    args = parser.parse_args()
    seeds = (args.seed,) if args.seed else SEEDS
    cases = jobs(seeds)
    rows = []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for i, row in enumerate(pool.map(trial, cases), 1):
            rows.append(row)
            if i % 9 == 0:
                print(f'{i}/{len(cases)} flights', flush=True)
    save(args.out, rows, seeds)
