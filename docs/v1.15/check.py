"""Independent timing check and compact tables for the saved 1.15 experiments."""
import argparse
import csv
from itertools import combinations
from math import ceil
from pathlib import Path
from statistics import mean

POLICIES = ('immediate', 'advance', 'spread', 'receipt')


def read(path):
    with path.open(encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def delays(row):
    return tuple(int(row[name]) if row[name] else None
                 for name in ('first_ms', 'second_ms', 'third_ms'))


def expected_ms(policy, first, second, third):
    """Use exposure order, not the simulator queue or control implementation.

    Valid only for the positive, fixed-pose reports in sensitivity.csv.
    A newer report arriving on the release tick supersedes the pending one.
    """
    if policy == 'receipt':
        if first is None:
            b = 330
        else:
            b = min(330, max(100, first + (50 if first >= 200 else 10)))
        c = min(500, ((750+b)//20)*10)
    else:
        b = 250 if policy == 'immediate' else 100
        c = 420 if policy == 'spread' else 500
    exposures = (0, b, c, 750, 1000, 1250, 1500)
    service = (first, second, third, 100, 100, 100, 100)
    accepted = []
    for i, (stamp, delay) in enumerate(zip(exposures, service)):
        if delay is None:
            continue
        ready = stamp+delay+(50 if policy != 'immediate' and delay >= 200 else 0)
        if all(d is None or s+d > ready
               for s, d in zip(exposures[i+1:], service[i+1:])):
            accepted.append(ready)
    return accepted[1]


def table(label, groups):
    print(label, len(groups))
    for p in POLICIES:
        times = sorted(g[p] for g in groups)
        print(p, round(mean(times), 2), times[ceil(.95*len(times))-1], max(times))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).resolve().parent)
    path = parser.parse_args().dir
    static, reference_keys = {}, set()
    for row in read(path/'sensitivity.csv'):
        key = delays(row)
        scores = {p: int(row[p+'_ms']) for p in POLICIES}
        if key in static or any(v != expected_ms(p, *key) for p, v in scores.items()):
            raise ValueError(f'Duplicate or unexpected static timing at {key}')
        static[key] = scores
        if row['group'] == 'reference':
            reference_keys.add(key)
    if len(static) != 205:
        raise ValueError('Incomplete static grid')

    primary = {}
    for row in read(path/'flights.csv'):
        key = (int(row['first_ms']), int(row['second_ms']), 100)
        group = primary.setdefault((row['seed'], key), {})
        check_flight(row, group, static[key])
    stress = {}
    for row in read(path/'transfer.csv'):
        key = delays(row)
        check_flight(row, stress.setdefault(key, {}), static[key])
    complete = [key for key in stress if all(key)]
    if (len(reference_keys) != 25 or set(primary) != {(seed, k) for seed in ('1849', '1855', '1870')
                                                      for k in reference_keys}
            or len(stress) != 40 or len(complete) != 25 or
            any(len({(k[i], k[j]) for k in complete}) != 25 for i, j in combinations(range(3), 2))):
        raise ValueError('Incomplete matched groups or unbalanced delay pairs')

    print('policy, mean, nearest-rank p95, maximum (ms)')
    table('Reference flights', list(primary.values()))
    for miss_first, miss_third in ((False, False), (False, True), (True, False), (True, True)):
        def selected(k):
            return (k[0] is None) == miss_first and (k[2] is None) == miss_third
        label = f'first missing={miss_first}, third missing={miss_third}'
        table('New static '+label, [v for k, v in static.items() if k not in reference_keys
                                    and selected(k)])
        table('Transfer '+label, [v for k, v in stress.items() if selected(k)])


def check_flight(row, group, reference):
    p = row['policy']
    if p in group or p not in POLICIES or row['frames'] != '44':
        raise ValueError('Duplicate, unknown policy or changed budget')
    group[p] = int(row['outside_ms'])
    if (row['violation'] != 'False' or row['gate_breaches'] != '0' or row['reaction_ms'] != '0'
            or row['losses'] != '1' or int(row['withdrawn_ticks']) != int(p == 'immediate')
            or group[p] != reference[p] or int(row['recovery_ms']) != reference[p]):
        raise ValueError(f'Check flight {row}')


if __name__ == '__main__':
    main()
