"""Verify timing from the packet grid alone. No ROS, rendering or simulator imports."""
import argparse
import csv
import json
from itertools import product
from math import ceil, isfinite
from pathlib import Path
from statistics import mean

# Expected caps for the three fixed histories, in 10 ms steps.
CAPS = {'fast': 25, 'medium': 31, 'slow': 33}
FIXED = {'cap250': 25, 'cap290': 29, 'cap330': 33}
POLICIES = (*FIXED, 'history', 'reserve', 'mode')
REPORTS = {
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


def events(stamps, delays):
    arrivals = [(s+d, s, d) for s, d in zip(stamps, delays) if d is not None]
    # At a tie the newer result supersedes the older before the control step.
    admitted = []
    for arrival, stamp, delay in arrivals:
        release = arrival + (5 if delay >= 20 else 0)
        if all(a > release for a, s, _ in arrivals if s > stamp):
            admitted.append((release, stamp))
    return sorted(arrivals), admitted


def lock_time(admitted):
    for (_, prior), (now, stamp) in zip(admitted, admitted[1:]):
        # A delivery can be processed in the very tick of expiry, unless
        # the gap between the capture stamps itself reaches the timeout.
        if stamp-prior < 80 and now-prior <= 80:
            return now
    return None


def predict(history, case, policy, fourth=10):
    first, second, third = REPORTS[case]
    cap = FIXED.get(policy, CAPS[history])
    b = cap if first is None else min(cap, max(10, first+(5 if first >= 20 else 1)))
    c = min(50, (b+75)//2)
    # Inspect only events observed before capture. The controller state at
    # this tick is the outcome of the previous completed iteration.
    decision = max(59, c+10)
    before = [d if d is not None and s+d < decision else None
              for s, d in zip((0, b, c), (first, second, third))]
    arrivals, admitted = events((0, b, c), before)
    latest, positive = -1, 0
    for _, stamp, _ in arrivals:
        if stamp > latest:
            latest = stamp
            positive += 1
    locked = lock_time([(t, s) for t, s in admitted if t < decision])
    move = (policy == 'reserve' and positive < 2) or (policy == 'mode' and locked is None)
    d = decision if move else 75
    e = (d+125)//2
    stamps = (0, b, c, d, e, 125, 150)
    _, admitted = events(stamps, (first, second, third, fourth, 10, 10, 10))
    return cap, stamps, 10*lock_time(admitted)


def read(folder, name):
    with (folder/name).open(encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def check_recovery(row, time):
    expected = dict(first_tick=1124, dispute_tick=1125, reaction_ms=0, lost_tick=1125,
                    withdrawn_ticks=0, withdrawn_xy_ticks=0, losses=1, frames=44,
                    stable_tick=1125+time//10, recovery_ms=time, outside_ms=time,
                    violation=False, gate_breaches=0)
    if any(row[k] != str(v) for k, v in expected.items()):
        raise ValueError(f'Unexpected recovery for {row["seed"]} {row["case"]} {row["policy"]}')
    metrics = ('min_distance_m', 'peak_delta_a_mps2', 'range_rmse_m', 'alt_rmse_m')
    if float(row['min_distance_m']) < 3 or any(not isfinite(float(row[k])) for k in metrics):
        raise ValueError('Invalid distance or non-finite motion')


def check_primary(folder, fixed=False):
    rows = read(folder, 'fixed_mode.csv' if fixed else 'flights.csv')
    policies = ('fixed_mode',) if fixed else POLICIES
    keys = set(product((1892, 1903, 1914), CAPS, REPORTS, policies))
    for row in rows:
        key = int(row['seed']), row['history'], row['case'], row['policy']
        if key not in keys:
            raise ValueError(f'Unexpected or duplicate flight {key}')
        keys.remove(key)
        # In the clock model prior delays affect only the cap. For the
        # ablation, the 330 ms schedule is the same for every history.
        cap, stamps, time = predict('slow', key[2], 'mode') if fixed else predict(*key[1:])
        slots = [int(row[k])-1125 for k in ('second_capture_tick', 'third_capture_tick',
                                            'fourth_capture_tick', 'fifth_capture_tick')]
        if (int(row['limit_ms']) != cap*10 or tuple(slots) != stamps[1:5] or
                row['shifted'] != str(stamps[3] < 75) or
                int(row['missing']) != REPORTS[key[2]].count(None) or
                int(row['max_gap_ms']) != 10*max(b-a for a, b in zip(stamps, stamps[1:]))):
            raise ValueError(f'Check observation timing for {key}')
        check_recovery(row, time)
    if keys:
        raise ValueError('Incomplete primary grid')
    return len(rows)


def check_fourth(folder, dynamic):
    histories = ('medium',) if dynamic else CAPS
    delays = (4, 5, 19, 20, 36, None) if dynamic else (*range(4, 37), None)
    keys = set(product(histories, ('first_two_lost', 'last_two_lost'),
                       ('history', 'reserve'), delays))
    rows = read(folder, 'fourth_flights.csv' if dynamic else 'fourth.csv')
    for row in rows:
        if row['fourth_ms'] and int(row['fourth_ms']) % 10:
            raise ValueError('Fourth packet delay is off the simulation clock')
        delay = int(row['fourth_ms'])//10 if row['fourth_ms'] else None
        key = row['history'], row['case'], row['policy'], delay
        if key not in keys:
            raise ValueError(f'Unexpected fourth packet scenario {key}')
        keys.remove(key)
        _, shots, time = predict(*key)
        if int(row['fourth_tick']) != 1125+shots[3] or int(row['static_ms']) != time:
            raise ValueError(f'Static timing mismatch at {key}')
        if dynamic:
            if row['seed'] != '1916' or int(row['second_capture_tick']) != 1125+shots[1]:
                raise ValueError(f'Check flight at {key}')
            check_recovery(row, time)
    if keys:
        raise ValueError('Incomplete fourth packet grid')
    return len(rows)


def check_comparisons(folder):
    def group(row):
        return row['seed'], row['history'], row['case']

    rows = read(folder, 'flights.csv')
    pairs = read(folder, 'pairs.csv')
    groups = {group(r) for r in rows}
    if len(pairs) != len(groups) or {group(r) for r in pairs} != groups:
        raise ValueError('Incomplete or repeated comparison')
    extra = read(folder, 'fixed_mode.csv')
    by_policy = {p: {group(r): int(r['outside_ms']) for r in rows+extra if r['policy'] == p}
                 for p in (*POLICIES, 'fixed_mode')}
    for row in pairs:
        t = {p: by_policy[p][group(row)] for p in POLICIES}
        before = ('cap330', 'history', 'reserve', 'cap330')
        after = ('history', 'reserve', 'mode', 'mode')
        gains = [int(row[p+'_gain_ms']) for p in ('history', 'reserve', 'mode', 'net')]
        if (any(int(row[p+'_ms']) != t[p] for p in POLICIES) or
                gains != [t[a]-t[b] for a, b in zip(before, after)]):
            raise ValueError(f'Inconsistent paired result for {group(row)}')
    report = json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    if report['flights'] != len(rows) or report['violations'] or report['gate_breaches']:
        raise ValueError('Check campaign totals')
    for p, values in by_policy.items():
        times = sorted(values.values())
        avg, p95 = mean(times), times[ceil(len(times)*.95)-1]
        if p in POLICIES:
            stats = report[p]['all']
            if (stats['flights'], stats['mean_ms'], stats['p95_ms']) != (len(times), avg, p95):
                raise ValueError(f'Check timing summary for {p}')
        print(f'{p:12} mean {avg:5.1f} ms   p95 {p95:4} ms')
    gains = [by_policy['cap330'][k]-by_policy['fixed_mode'][k] for k in groups]
    print('330 ms with mode feedback, faster / tied / slower:',
          sum(g > 0 for g in gains), gains.count(0), sum(g < 0 for g in gains))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).resolve().parent)
    path = parser.parse_args().dir
    print(check_primary(path), 'primary flights')
    print(check_primary(path, fixed=True), 'fixed-cap mode flights')
    print(check_fourth(path, False), 'static probes')
    print(check_fourth(path, True), 'additional flights')
    check_comparisons(path)
