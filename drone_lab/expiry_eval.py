"""Advisory age warnings after RGB recovery, with delayed and missing results."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from . import research
from .altitude import diagnostics
from .control import DT
from .experiment import simulate, write_csv
from .follow import TIMEOUT
from .freshness import CAPS, AgeAlarm
from .risk_eval import DOWN, END, HORIZON, START, UP, aggregate, match, tick
from .switch_eval import paired_interval
from .velocity_eval import PERIOD, VelocityTracker

SEEDS = range(1740, 1767)
SERIES = ('reference', 'normal', 'single', 'burst', 'hidden')
RETURN = 1050
TARGET = 1100


def jobs(series):
    if series not in SERIES:
        raise ValueError('Unknown recovery scenario')
    seeds = range(1674, 1683) if series == 'reference' else SEEDS
    return [(series, seed, sign) for seed in seeds for sign in (UP, DOWN)]


def latency_profile(seed, series):
    delays = np.random.default_rng([seed, 16]).integers(4, 29, END+HORIZON).tolist()
    count = {'single': 1, 'burst': 2}.get(series, 0)
    # Height recovery may shift the entire camera phase. Drop results for
    # exposures in the selected periods, regardless of their exact offset.
    for stamp in range(TARGET, TARGET+PERIOD*count):
        delays[stamp] = None
    return delays


def flight(job):
    series, seed, sign = job
    delays = latency_profile(seed, series)
    case = dict(research.conditions(seed), scenario=sign, delay_ticks=delays.__getitem__)
    tracker = VelocityTracker('project')
    hidden = (TARGET*DT, (TARGET+PERIOD)*DT) if series == 'hidden' else None
    trace = simulate(research.worker_camera(), 'pid', duration=(END+HORIZON)*DT,
                     estimator='ekf_guard', gains=research.BASELINE_PID, period=PERIOD,
                     sampling='resume', blackout=(9.5, RETURN*DT), occlusion=hidden,
                     switch_tracker=tracker, record_guidance=True, **case)
    del case['delay_ticks']
    captures = [i for i, r in enumerate(trace) if r['captured']]
    target = next(i for i in captures if i >= TARGET)
    dropped = [i for i in captures if delays[i] is None]
    report = dict(series=series, **case, frames=sum(r['captured'] for r in trace),
                  dropped=len(dropped), target_tick=target, target_delay_ticks=delays[target],
                  gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace),
                  **diagnostics(trace))
    rejected = {tick(e['received_s']) for e in tracker.events if e['rejected']}
    samples, losses = [], {}
    for i, r in enumerate(trace):
        accepted = tick(r['accepted_at_s'])
        if i and accepted is None and trace[i-1]['mode'] == 'FOLLOW':
            if not r['height_ok']:
                reason = 'height'
            elif i in rejected:
                reason = 'innovation'
            elif r['time_s']-trace[i-1]['accepted_at_s'] >= TIMEOUT:
                reason = 'timeout'
            else:
                reason = 'observation'
            losses[i] = reason
        samples.append((accepted, bool(r['captured'])))
    return report, samples, losses


def replay(samples, policy, notice_delay=0):
    """Consume only delivered capture notices and the current accepted stamp."""
    if notice_delay is not None and (type(notice_delay) is not int or notice_delay < 0):
        raise ValueError('Invalid exposure notice delay')
    alarm = AgeAlarm(policy)
    alerts = {}
    for t in range(START, END):
        notice = None
        if notice_delay is not None and t >= notice_delay and samples[t-notice_delay][1]:
            notice = t-notice_delay
        accepted = samples[t][0]
        if alarm.step(t, accepted, notice):
            alerts[t] = dict(accepted_tick=accepted, newest_capture_tick=alarm.latest,
                             age_ms=(t-accepted)*10)
    return alerts


def validate(flights, series):
    keys = [(r['series'], r['seed'], r['scenario']) for r, _, _ in flights]
    if len(keys) != len(set(keys)) or set(keys) != set(jobs(series)):
        raise ValueError('Missing or duplicate recovery flights')
    for report, samples, losses in flights:
        if len(samples) != END+HORIZON:
            raise ValueError('Incomplete trace')
        target = report['target_tick']
        if not (TARGET <= target < TARGET+PERIOD and samples[target][1]):
            raise ValueError('Missing exposure in the selected period')
        if report['dropped'] != {'single': 1, 'burst': 2}.get(series, 0):
            raise ValueError('Exposure or transport fault did not occur')
        observed = {t for t in range(1, len(samples))
                    if samples[t-1][0] is not None and samples[t][0] is None}
        if observed != set(losses):
            raise ValueError('Loss labels disagree with the trace')


def differences(alarms, seeds):
    """Resample both pressure signs as one seed. Changes per 100 flights."""
    results = {}
    for status in ('false', 'hit'):
        time_field = 'next_loss_tick' if status == 'hit' else 'alert_tick'
        counts = Counter((a['seed'], a['policy']) for a in alarms
                         if a['status'] == status and a[time_field] >= RETURN)
        for policy in CAPS:
            if policy == 'age':
                continue
            values = [50*(counts[s, policy]-counts[s, 'age']) for s in seeds]
            results[f'{policy}_{status}'] = dict(delta=sum(values)/len(values),
                                                 ci95=paired_interval(values))
    return results


def notice_sensitivity(flights):
    """Vary metadata timing without moving the RGB result or changing the flight."""
    result = {}
    for delay in (0, 1, 15, 16, None):
        false = late = hits = 0
        for _, samples, losses in flights:
            notices = replay(samples, 'pending130', delay)
            a, e = match(notices, losses, START, END)
            false += sum(r['alert_tick'] >= RETURN and r['status'] == 'false' for r in a)
            late += sum(r['alert_tick'] >= RETURN and r['status'] == 'late' for r in a)
            hits += sum(r['loss_tick'] >= RETURN and r['lead_ms'] is not None for r in e)
        name = 'missing' if delay is None else f'{delay*10}ms'
        result[name] = dict(false=false, late=late, hits=hits)
    return result


def evaluate(flights, series, out):
    validate(flights, series)
    reports, alarms, events = [], [], []
    for report, samples, losses in flights:
        reports.append(report)
        for policy in CAPS:
            key = dict(seed=report['seed'], scenario=report['scenario'], mode='project',
                       policy=policy)
            notices = replay(samples, policy)
            a, e = match(notices, losses, START, END)
            alarms.extend(dict(**key, **r, **notices[r['alert_tick']]) for r in a)
            events.extend(dict(**key, **r) for r in e)
    summary = dict(flights=len(reports), min_distance=min(r['min_distance'] for r in reports),
                   violations=sum(r['violation'] for r in reports),
                   gate_breaches=sum(r['gate_breaches'] for r in reports),
                   dropped=sum(r['dropped'] for r in reports))
    for window, (start, end) in {'full': (START, END), 'blackout': (950, RETURN),
                                 'recovery': (RETURN, END)}.items():
        summary[window] = {}
        for policy in CAPS:
            a = [r for r in alarms if r['policy'] == policy and start <= r['alert_tick'] < end]
            e = [r for r in events if r['policy'] == policy and start <= r['loss_tick'] < end]
            stats = aggregate(a, e, len(reports))
            leads = [r['lead_ms'] for r in e if r['lead_ms'] is not None]
            stats['minimum_lead_ms'] = min(leads, default=None)
            summary[window][policy] = stats
    seeds = sorted({r['seed'] for r in reports})
    summary['recovery_vs_age_per_100'] = differences(alarms, seeds)
    summary['pending130_recovery_notice_delay'] = notice_sensitivity(flights)
    write_csv(out/f'{series}.csv', reports)
    fields = ('seed', 'scenario', 'mode', 'policy')
    write_csv(out/f'{series}-alerts.csv', alarms, fields + (
        'alert_tick', 'next_loss_tick', 'status', 'accepted_tick', 'newest_capture_tick', 'age_ms'))
    write_csv(out/f'{series}-losses.csv', events, fields + (
        'loss_tick', 'reason', 'warning_tick', 'lead_ms'))
    research.save(out/f'{series}.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--out', type=Path, default=Path('reports/expiry'))
    parser.add_argument('--series', choices=SERIES)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for series in ([args.series] if args.series else SERIES):
            cases = jobs(series)
            flights = []
            for i, data in enumerate(pool.map(flight, cases), 1):
                flights.append(data)
                if i % 9 == 0:
                    print(f'{series} {i}/{len(cases)}', flush=True)
            evaluate(flights, series, args.out)
