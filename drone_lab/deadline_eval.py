"""Replay the 1.11 RGB flights and check the CF2X track deadline in simulation."""
import argparse
import csv
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from statistics import mean

from . import expiry_eval as expiry, research
from .control import DT
from .experiment import write_csv
from .follow import NS_PER_SECOND, TIMEOUT_NS, fresh

TICK_NS = round(DT * NS_PER_SECOND)
LIMIT = TIMEOUT_NS // TICK_NS


def ros_seconds(ns):
    """Match the conversion in ros.seconds without requiring a ROS installation."""
    sec, nanosec = divmod(ns, NS_PER_SECOND)
    return sec + nanosec * 1e-9


def sweep(count=360_000):
    """Vary the start of a track across one hour at the simulator's 100 Hz."""
    results = []
    for source in ('simulation', 'ros'):
        for gap in (LIMIT-1, LIMIT, LIMIT+1):
            old = new = 0
            for i in range(count):
                if source == 'simulation':
                    stamp, now = i*DT, (i+gap)*DT
                else:
                    stamp, now = ros_seconds(i*TICK_NS), ros_seconds((i+gap)*TICK_NS)
                expected = gap*TICK_NS < TIMEOUT_NS
                old += (0 <= now-stamp < .8) != expected
                new += fresh(now, stamp) != expected
            results.append(dict(source=source, gap_ticks=gap, cases=count,
                                baseline_errors=old, current_errors=new))
    return results


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def key(row):
    return int(row['seed']), row['scenario']


def baseline(folder, series):
    """Recover the actual accepted exposure from each recorded age-only hit."""
    rows = read_csv(folder/f'{series}.csv')
    flights = {key(r): r for r in rows}
    expected = {(k, s) for _, k, s in expiry.jobs(series)}
    if len(flights) != len(rows) or set(flights) != expected or any(
            r['series'] != series for r in rows):
        raise ValueError('Incomplete or duplicated 1.11 flights')
    hits = {}
    for row in read_csv(folder/f'{series}-alerts.csv'):
        if row['policy'] == 'age' and row['status'] == 'hit':
            k = key(row), int(row['next_loss_tick'])
            if k in hits:
                raise ValueError('Repeated baseline alert')
            hits[k] = int(row['alert_tick']), int(row['accepted_tick'])
    deadlines = {k: {} for k in flights}
    for row in read_csv(folder/f'{series}-losses.csv'):
        if row['policy'] != 'age' or row['reason'] != 'timeout':
            continue
        k, t = key(row), int(row['loss_tick'])
        hit = hits.get((k, t))
        if hit is None or str(hit[0]) != row['warning_tick']:
            raise ValueError('Missing reference exposure')
        alert, stamp = hit
        if (stamp in deadlines[k] or alert-stamp != 55 or
                t-stamp not in (LIMIT, LIMIT+1) or int(row['lead_ms']) != (t-alert)*10):
            raise ValueError('Inconsistent reference timing')
        deadlines[k][stamp] = t
    return flights, deadlines


def compare(flights, series, folder):
    expiry.validate(flights, series)
    original, expected = baseline(folder, series)
    rows, events = [], []
    for r, samples, losses in flights:
        k = key(r)
        ref = original[k]
        for field in ('light', 'force_n', 'noise', 'dropped', 'target_tick', 'target_delay_ticks'):
            if ref[field] != ('' if r[field] is None else str(r[field])):
                raise ValueError(f'Unpaired {field} for {series}/{k}')
        ident = dict(series=series, seed=k[0], scenario=k[1])
        current = {}
        for t, reason in losses.items():
            if reason != 'timeout' or not expiry.START <= t < expiry.END:
                continue
            stamp = samples[t-1][0]
            if stamp is None or stamp in current:
                raise ValueError('Missing or repeated last exposure')
            current[stamp] = t
        if current.keys() != expected[k].keys():
            raise ValueError(f'Unmatched timeout exposures for {series}/{k}')
        for stamp, now in current.items():
            old = expected[k][stamp]
            events.append(dict(**ident, exposure_tick=stamp, baseline_tick=old,
                               current_tick=now, baseline_age_ms=(old-stamp)*10,
                               current_age_ms=(now-stamp)*10))
        measured = samples[expiry.START:]
        locked = sum(stamp is not None for stamp, _ in measured)
        if locked != round(len(measured)*r['follow_fraction']):
            raise ValueError('Inconsistent FOLLOW duration')
        stale = sum(stamp is not None and i-stamp >= LIMIT
                    for i, (stamp, _) in enumerate(samples))
        rows.append(dict(**ident, baseline_follow_ticks=round(
            float(ref['follow_fraction'])*len(measured)), current_follow_ticks=locked,
            timeouts=len(current), stale_ticks=stale, gate_breaches=r['gate_breaches'],
            violation=r['violation'], frames=r['frames'], baseline_frames=int(ref['frames']),
            baseline_min_m=float(ref['min_distance']), current_min_m=r['min_distance'],
            baseline_range_rmse=float(ref['range_rmse']), current_range_rmse=r['range_rmse'],
            baseline_alt_rmse=float(ref['alt_rmse']), current_alt_rmse=r['alt_rmse']))
    return rows, events


def summary(rows, events):
    ticks = expiry.END+expiry.HORIZON-expiry.START
    data = dict(flights=len(rows), timeouts=len(events),
                stale_ticks=sum(r['stale_ticks'] for r in rows),
                gate_breaches=sum(r['gate_breaches'] for r in rows),
                violations=sum(r['violation'] for r in rows),
                changed_frame_counts=sum(r['frames'] != r['baseline_frames'] for r in rows))
    for mode in ('baseline', 'current'):
        data[mode] = dict(
            ages_ms=dict(sorted(Counter(r[f'{mode}_age_ms'] for r in events).items())),
            follow_ticks=sum(r[f'{mode}_follow_ticks'] for r in rows),
            follow_fraction=mean(r[f'{mode}_follow_ticks'] for r in rows)/ticks,
            min_distance_m=min(r[f'{mode}_min_m'] for r in rows),
            mean_range_rmse=mean(r[f'{mode}_range_rmse'] for r in rows),
            mean_alt_rmse=mean(r[f'{mode}_alt_rmse'] for r in rows))
    return data


def save(out, rows, events, checks):
    write_csv(out/'flights.csv', rows)
    write_csv(out/'timeouts.csv', events)
    write_csv(out/'sweep.csv', checks)
    result = summary(rows, events)
    result['series'] = {s: summary([r for r in rows if r['series'] == s],
                                   [r for r in events if r['series'] == s])
                        for s in sorted({r['series'] for r in rows})}
    research.save(out/'summary.json', result)
    if (any(e['current_age_ms'] != 800 for e in events) or
            any(c['current_errors'] for c in checks) or result['violations'] or
            result['gate_breaches'] or result['stale_ticks']):
        raise RuntimeError('Timing or simulation invariant failed. Inspect the reports.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, default=Path('docs/v1.11'))
    parser.add_argument('--out', type=Path, default=Path('reports/deadline'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--series', choices=expiry.SERIES)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    groups = (args.series,) if args.series else expiry.SERIES
    rows, events = [], []
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for series in groups:
            cases = expiry.jobs(series)
            flights = []
            for i, f in enumerate(pool.map(expiry.flight, cases), 1):
                flights.append(f)
                if i % 9 == 0:
                    print(f'{series} {i}/{len(cases)}', flush=True)
            reports, timeouts = compare(flights, series, args.baseline)
            rows.extend(reports)
            events.extend(timeouts)
    save(args.out, rows, events, sweep())
