"""Recompute queue and camera outcomes from the exported CSV files without ROS."""
import argparse
from collections import Counter, defaultdict
import csv
from itertools import product
import json
from math import ceil
from pathlib import Path
from statistics import mean

# First heartbeat outside HOLD, FOLLOW recovery tick, time outside FOLLOW in ms.
CASES = {'quick': (1140, 1141, 160), 'medium_short': (1160, 1160, 350),
         'edge90': (1170, 1176, 510), 'edge20': (1170, 1183, 580),
         'first_lost_slow_second': (1180, 1195, 700), 'last_two_lost': (1160, 1195, 700)}
PROFILES = ('open', 'early', 'tail', 'long', 'replay')
POLICIES = ('latest', 'single', 'drain', 'history')


def read(path, name):
    with (path/(name+'.csv')).open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def key(row):
    return int(row['seed']), row['case'], row['fault']


def index(rows, expected):
    data = {(*key(r), r['policy']): r for r in rows}
    assert len(data) == len(rows) and set(data) == expected, 'Incomplete or duplicate rows'
    return data


def check(row, **fields):
    for field, value in fields.items():
        assert row[field] == str(value), (row, field, value)


def schedule(case, fault):
    end, follow, _ = CASES[case]
    due = 1184 if case == 'quick' else 1185
    pause = {'open': range(0), 'early': range(1125, 1144), 'long': range(1125, due)}
    ticks = set(range(1120, due, 10)) | {1125}
    if follow < due:
        ticks.add(follow)
    frames = {}
    for step in sorted(ticks):
        mode = 'FOLLOW' if step == 1120 or step >= follow else 'HOLD' if step < end else 'ACQUIRE'
        frames[step] = (step, mode, 855 if step == 1120 else 1125)
    if fault == 'replay':
        frames[1182] = frames[1120]
    return due, pause.get(fault, range(due-16, due)), sorted(frames.items())


def decode(policy, due, receipts):
    src, state, refused = -1, '', 0
    seen = known = False
    for now, (t, mode, start) in receipts:
        if not src < t < now:
            refused += 1
            continue
        src, state = t, mode
        seen |= mode == 'HOLD' and t >= 1125
        known |= seen or (policy == 'history' and 1125 <= start <= t)
    shift = state != 'FOLLOW' or src < 1125 or due-src > 20
    return shift, dict(decision_tick=due, last_mode=state, age_ms=10*(due-src) if state else '',
                       saw_hold=seen, knows_hold=known, refused=refused)


def model(row, due, paused, frames):
    policy = row['policy']
    depth = 1 if policy == 'latest' else 4
    budget = 4 if policy in ('drain', 'history') else 1
    waiting, receipts, lost = [], [], 0
    for tick in range(1121, due+1):
        waiting.extend(packet for step, packet in frames if step == tick-1)
        lost += max(0, len(waiting)-depth)
        waiting = waiting[-depth:]
        if tick not in paused:
            batch = waiting[:budget]
            receipts.extend((tick, packet) for packet in batch)
            waiting = waiting[budget:]
    shift, fields = decode(policy, due, receipts)
    _, follow, duration = CASES[row['case']]
    fourth = due if shift else 1200
    check(row, **fields, pause_ms=10*len(paused), taken_now=len(batch), waiting=len(waiting),
          overwritten=lost, shifted=shift, extra=shift and follow < due, missed=not shift and follow >= due,
          local_mode='FOLLOW' if follow < due else 'ACQUIRE', outside_ms=duration,
          fourth_capture_tick=fourth, fifth_capture_tick=(fourth+1250)//2, frames=44,
          losses=1, withdrawn_ticks=0, withdrawn_xy_ticks=0, violation=False, gate_breaches=0)
    assert float(row['min_distance_m']) >= 3 and int(row['max_gap_ms']) <= 330


def stats(rows):
    ages = sorted(int(r['age_ms']) for r in rows)
    times = sorted(int(r['outside_ms']) for r in rows)
    p95 = ceil(.95*len(rows))-1
    return dict(flights=len(rows), age_p95_ms=ages[p95], age_mean_ms=mean(ages),
                time_p95_ms=times[p95], time_mean_ms=mean(times),
                lost_hold=sum(r['knows_hold'] == 'False' for r in rows),
                extra=sum(r['extra'] == 'True' for r in rows),
                missed=sum(r['missed'] == 'True' for r in rows),
                overwritten=sum(int(r['overwritten']) for r in rows),
                max_batch=max(int(r['taken_now']) for r in rows),
                min_distance_m=min(float(r['min_distance_m']) for r in rows),
                max_peak_mps2=max(float(r['after_peak_mps2']) for r in rows))


def flights(path):
    grid = list(product((1975, 1986, 1997), CASES, PROFILES))
    groups = {g: schedule(*g[1:]) for g in grid}
    wanted = {(*g, p) for g, p in product(grid, POLICIES)}
    rows = index(read(path, 'flights'), wanted)
    pairs = index(read(path, 'pairs'), wanted)
    streams = defaultdict(list)
    for packet in read(path, 'streams'):
        streams[key(packet)].append(packet)
    assert list(streams) == grid
    for g, (due, paused, frames) in groups.items():
        for r, (step, (src, mode, start)) in zip(streams[g], frames, strict=True):
            check(r, sent_tick=step, source_tick=src, mode=mode, hold_start=start, decision_tick=due)
        base = rows[g[:2]+('open', 'latest')]
        for policy in POLICIES:
            idx = (*g, policy)
            row = rows[idx]
            model(row, due, paused, frames)
            for k, metric in [('age_delta_ms', 'age_ms'), ('time_delta_ms', 'outside_ms'),
                              ('min_delta_m', 'after_min_m'), ('peak_delta_mps2', 'after_peak_mps2')]:
                assert float(pairs[idx][k]) == float(row[metric])-float(base[metric]), (idx, k)
            if policy == 'history':
                assert all(v == rows[(*g, 'drain')][k] for k, v in row.items()
                           if k not in ('policy', 'knows_hold'))
    summary = json.loads((path/'summary.json').read_text())
    assert summary['flights'] == len(rows) and summary['streams'] == len(grid)
    for policy in POLICIES:
        for fault in ('all', *PROFILES):
            subset = [r for r in rows.values() if r['policy'] == policy and fault in ('all', r['fault'])]
            assert summary[policy][fault] == stats(subset), (policy, fault)
    print(path, len(rows), 'flights checked')
    return groups


def controls(path):
    """Match old and new schedules within each runtime, then compare clocks."""
    table = read(path, 'controls')
    old = {(r['python'], r['seed'], r['case'], r['shifted']): r for r in table
           if r['version'] == '1.17.0'}
    cli = [r for r in table if r['version'] == '1.18.0']
    assert len(old) == 38 and len(cli) == 20 and len(table) == 58
    new = read(path, 'flights')
    times = ('fourth_capture_tick', 'fifth_capture_tick', 'stable_tick', 'outside_ms', 'frames')
    metrics = ('min_distance_m', 'range_rmse_m', 'alt_rmse_m', 'after_min_m', 'after_peak_mps2')
    for runtime, rows in [('3.12.14', new), ('3.14.4', cli)]:
        matches = 0
        for r in rows:
            baseline = old.get((runtime, r['seed'], r['case'], r['shifted']))
            if baseline:
                assert all(r[k] == baseline[k] for k in times+metrics)
                matches += 1
        assert matches == (331 if runtime == '3.12.14' else 20)
    local = {(*key(r), r['policy']): r for r in new}
    assert len({(*key(r), r['policy']) for r in cli}) == len(cli)
    for r in cli:
        original = local[(*key(r), r['policy'])]
        check(r, seed=1986, case='edge90', python='3.14.4')
        assert all(original[k] == r[k] for k in times+('shifted',))
    print('Max differences between runtimes for 20 flights',
          {k: max(abs(float(local[(*key(r), r['policy'])][k])-float(r[k])) for r in cli)
           for k in metrics})


def replay(path, groups, reference):
    rows = index(read(path, 'dds'), {(*g, p) for g, p in product(groups, POLICIES)})
    frames = [(g, f'{i}/{j}', step, packet) for i, (g, (_, _, stream)) in enumerate(groups.items())
              for j, (step, packet) in enumerate(stream)]
    tx, rx = {}, defaultdict(list)
    for row, (g, ident, tick, packet) in zip(read(path, 'published'), frames, strict=True):
        assert key(row) == g
        check(row, key=ident, sent_tick=tick)
        elapsed = int(row['elapsed_ns'])
        assert elapsed >= (tick-1120)*10_000_000
        tx[ident] = (g, elapsed, packet)
    receipts = read(path, 'received')
    counts, seen = Counter(), set()
    for row in receipts:
        ident, reader = row['key'], row['reader']
        g, sent, packet = tx[ident]
        tick, elapsed = int(row['service_tick']), int(row['elapsed_ns'])
        due, paused, _ = groups[g]
        assert key(row) == g and reader in POLICIES[:3] and (reader, ident) not in seen
        seen.add((reader, ident))
        assert tick <= due and tick not in paused and sent <= elapsed < (tick-1120)*10_000_000
        counts[g, reader, tick] += 1
        assert counts[g, reader, tick] <= (4 if reader == 'drain' else 1)
        rx[g, reader].append((tick, packet))
    for (*parts, policy), row in rows.items():
        g = tuple(parts)
        samples = rx[g, 'drain' if policy == 'history' else policy]
        assert samples == sorted(samples, key=lambda s: s[0])
        shift, fields = decode(policy, groups[g][0], samples)
        check(row, shift=shift, **fields, callbacks=len(samples))
    summary = json.loads((path/'dds.json').read_text())
    assert summary['published'] == len(tx) and summary['received'] == len(receipts)
    assert summary['streams'] == len(groups) and summary['margin_ns'] == 3_000_000
    print(path, len(tx), 'publications and', len(receipts), 'callbacks checked')
    for policy in POLICIES:
        values = [r for idx, r in rows.items() if idx[-1] == policy]
        ages = sorted(int(r['age_ms']) for r in values if r['age_ms'])
        reader = 'drain' if policy == 'history' else policy
        batches = [n for (_, name, _), n in counts.items() if name == reader]
        print(policy, dict(available=len(ages), p95_ms=ages[ceil(.95*len(ages))-1] if ages else None,
                           lost_hold=sum(r['knows_hold'] == 'False' for r in values),
                           different=sum(r['shift'] != reference[(*key(r), policy)] for r in values),
                           batches_over_one=sum(n > 1 for n in batches), largest=max(batches, default=0)))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    parser.add_argument('--dds', action='store_true')
    parser.add_argument('--pilot', action='store_true')
    parser.add_argument('--initial', action='store_true')
    args = parser.parse_args()
    groups = flights(args.dir)
    if (args.dir/'controls.csv').exists():
        controls(args.dir)
    reference = {(*key(r), r['policy']): r['shifted'] for r in read(args.dir, 'flights')}
    if args.dds:
        replay(args.dir, groups, reference)
    if args.initial:
        replay(args.dir/'initial', groups, reference)
    if args.pilot:
        replay(args.dir/'pilot', {g: v for g, v in groups.items() if g[0] == 1975}, reference)
