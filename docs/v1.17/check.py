"""Independent checks for the published synthetic mode experiment (stdlib only)."""
import argparse
import csv
import json
from itertools import product
from math import ceil, isfinite
from pathlib import Path
from statistics import mean

SEEDS = 1934, 1945, 1956
# Delays from the first three post-conflict frames, in 10 ms units.
RGB = dict(quick=(11, 4, 10), medium_short=(26, 4, 10), medium_long=(26, 17, 10),
           slow_short=(31, 4, 10), slow_long=(31, 17, 10),
           first_lost=(None, 18, 17), first_lost_slow_second=(None, 20, 4),
           first_two_lost=(None, None, 10), last_two_lost=(28, None, None),
           edge90=(31, 18, 10), edge20=(31, 20, 10), edge10=(31, 21, 10))
DELAY = dict(d10=1, d30=3, d50=5, d100=10, miss=3, blackout=3, replay=3)
POLICIES = 'plain', 'stamped', 'event'
ARMS = [('off', 'none'), ('local', 'none'), *product(DELAY, POLICIES)]


def admitted(shots, delays):
    # A newer delivery cancels a result still in the slow-positive buffer.
    arrivals = [(s+d, s, d) for s, d in zip(shots, delays, strict=True) if d is not None]
    for received, shot, delay in arrivals:
        ready = received + (5 if delay >= 20 else 0)
        if not any(s > shot and t <= ready for t, s, _ in arrivals):
            yield ready, shot


def expected(case, fault, policy):
    first, second, third = RGB[case]
    b = 33 if first is None else min(33, first+(1 if first < 20 else 5))
    c = min(50, (b+75)//2)
    decision = max(c+10, 59)
    earlier = list(admitted((0, b, c), (first, second, third)))

    def mode(t):
        if t < 0:
            return 'FOLLOW'
        count = sum(ready <= t for ready, _ in earlier)
        return ('HOLD', 'ACQUIRE', 'FOLLOW')[min(count, 2)]

    local = mode(decision-1)
    if policy == 'none':
        latest, age = (local, 1) if fault == 'local' else ('', None)
        shift = fault == 'local' and local != 'FOLLOW'
    else:
        # Times relative to step 1125. The periodic publisher's phase is -5.
        source = set(range(-5, decision, 10))
        if policy == 'event':
            source.add(0)
            if len(earlier) >= 2:
                source.add(earlier[1][0])
        if fault == 'miss':
            source.discard(55)
        if fault == 'blackout':
            source = {-5}
        stamp = max(s for s in source if s+DELAY[fault] <= decision)
        if fault == 'replay' and policy == 'plain':
            stamp = -5
        age, latest = decision-stamp, mode(stamp)
        shift = latest != 'FOLLOW' or (policy != 'plain' and (age > 20 or stamp < 0))
    d = decision if shift else 75
    e = (d+125)//2
    stamps = (0, b, c, d, e, 125, 150)
    events = list(admitted(stamps, (*RGB[case], 10, 10, 10, 10)))
    # A new detection can replace an expiring one in its last control step.
    lock = next(t for (_, prior), (t, current) in zip(events, events[1:])
                if current-prior < 80 and t-prior <= 80)
    return dict(limit_ms=330, history='medium', missing=RGB[case].count(None),
                second_capture_tick=1125+b, third_capture_tick=1125+c,
                fourth_capture_tick=1125+d, fifth_capture_tick=1125+e,
                max_gap_ms=10*max(y-x for x, y in zip(stamps, stamps[1:])),
                decision_tick=1125+decision, local_mode=local, last_mode=latest,
                age_ms='' if age is None else age*10, shifted=shift,
                rejected=int(fault == 'replay' and policy != 'plain'),
                stable_tick=1125+lock, outside_ms=10*lock, recovery_ms=10*lock,
                frames=44, reaction_ms=0, losses=1, lost_tick=1125,
                violation=False, gate_breaches=0, withdrawn_ticks=0, withdrawn_xy_ticks=0)


def load(folder, name):
    with (folder/name).open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    data = {(int(r['seed']), r['case'], r['fault'], r['policy']): r for r in rows}
    if not data or len(data) != len(rows):
        raise ValueError(f'Empty or duplicated records in {name}')
    return data


def check_fields(key, row, values):
    for field, value in values.items():
        if str(value) != row[field]:
            raise ValueError(f'{key} {field}: expected {value}, got {row[field]}')


def check(folder):
    flights = load(folder, 'flights.csv')
    pairs = load(folder, 'pairs.csv')
    report = json.loads((folder/'summary.json').read_text())
    keys = {(s, c, f, p) for s, c in product(SEEDS, RGB) for f, p in ARMS}
    if set(flights) != keys or set(pairs) != {k for k in keys if k[3] != 'none'}:
        raise ValueError('Incomplete or unexpected flight grid')
    if report['flights'] != len(flights) or report['pairs'] != len(pairs):
        raise ValueError('Incorrect totals')
    for key, r in flights.items():
        s, c, f, p = key
        check_fields(key, r, expected(c, f, p))
        if (float(r['min_distance_m']) < 3 or
                float(r['after_min_m']) < float(r['min_distance_m']) or
                not 0 <= float(r['after_peak_mps2']) <= float(r['peak_delta_a_mps2'])+1e-12 or
                any(not isfinite(float(v)) for k, v in r.items() if k.endswith(('_m', '_mps2')))):
            raise ValueError(f'Invalid motion at {key}')
        sent, dropped, delivered = (int(r[k]) for k in ('sent', 'dropped', 'delivered'))
        pending = int(f == 'd100')
        if ((p == 'none' and sent != 0) or (p in ('plain', 'stamped') and sent != 130) or
                (p == 'event' and sent < 130) or
                delivered+pending != sent-dropped+int(f == 'replay')):
            raise ValueError(f'Incorrect mode traffic at {key}')
        if p == 'none':
            continue
        off = flights[s, c, 'off', 'none']
        local = flights[s, c, 'local', 'none']
        a, b, t = (int(v['outside_ms']) for v in (off, local, r))
        moved, target = r['shifted'] == 'True', local['shifted'] == 'True'
        check_fields(key, pairs[key], dict(off_ms=a, local_ms=b, outside_ms=t,
                     gain_ms=a-t, delay_vs_local_ms=t-b, changed=moved != target,
                     missed=target and not moved, extra=moved and not target, no_gain=moved and t >= a))
    for f, p in ARMS+list(product(('all',), POLICIES)):
        group = [v for (_, _, k, q), v in flights.items() if q == p and f in (k, 'all')]
        stats = report[f] if p == 'none' else report[p][f]
        t = sorted(int(r['outside_ms']) for r in group)
        if (stats['flights'], stats['p95_ms'], stats['mean_ms']) != (
                len(t), t[ceil(len(t)*.95)-1], mean(t)):
            raise ValueError(f'Incorrect statistics for {p} {f}')
        for name in ('sent', 'rejected'):
            if stats[name] != sum(int(r[name]) for r in group):
                raise ValueError(f'Incorrect {name} count for {p} {f}')
        if p != 'none':
            subset = [v for (_, _, k, q), v in pairs.items() if q == p and f in (k, 'all')]
            for name in ('extra', 'missed', 'changed', 'no_gain'):
                if stats[name] != sum(r[name] == 'True' for r in subset):
                    raise ValueError(f'Incorrect {name} count for {p} {f}')
            if stats['slower'] != sum(int(r['delay_vs_local_ms']) > 0 for r in subset):
                raise ValueError(f'Incorrect regression count for {p} {f}')
        if f == 'all' or p == 'none':
            print(f'{f if p == "none" else p:8} n={len(t):3} mean={mean(t):.1f} ms p95={stats["p95_ms"]} ms')
    return flights


def check_dds(folder, flights):
    probe = load(folder, 'dds_flights.csv')
    report = json.loads((folder/'dds.json').read_text())
    if (len(probe) != report['flights'] or len(probe) != 21 or
            {(f, p) for _, _, f, p in probe} != set(product(DELAY, POLICIES))):
        raise ValueError('Incomplete ROS transport probe')
    counts = {'plain': 0, 'stamped': 0}
    maxima = {}
    for key, r in probe.items():
        ref = flights[key]
        counts['plain' if key[3] == 'plain' else 'stamped'] += int(r['delivered'])
        for k, v in ref.items():
            if k.endswith(('_m', '_mps2')):
                delta = abs(float(v)-float(r[k]))
                if not isfinite(delta):
                    raise ValueError(f'Invalid motion {key}')
                maxima[k] = max(delta, maxima.get(k, 0))
            else:
                check_fields(key, r, {k: v})
    for name, count in counts.items():
        latency = report['callback_us'][name]
        if (latency['count'] != count or
                not 0 < latency['p50_us'] <= latency['p95_us'] <= latency['max_us']):
            raise ValueError(f'Check callback times for {name}')
    print('DDS callback counts', counts)
    print('Max. absolute differences in flight metrics', maxima)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--dds', action='store_true')
    args = parser.parse_args()
    flights = check(args.dir)
    if args.dds:
        check_dds(args.dir, flights)
