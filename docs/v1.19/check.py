"""Recompute camera decisions from the budgeted ROS 2 replay without ROS."""
import argparse
from collections import Counter, defaultdict
import csv
from itertools import product
import json
from math import ceil
from pathlib import Path

CASES = ('quick', 'medium_short', 'edge90', 'edge20', 'first_lost_slow_second', 'last_two_lost')
PROFILES = ('open', 'early', 'tail', 'long', 'replay')
POLICIES = ('latest', 'single', 'drain', 'history')
READERS = ('latest', 'single', 'drain')
BUDGETS = (3, 5, 8)
SEEDS = (1975, 1986, 1997)
TICK = 10_000_000
FIRST = 1120


def read(path, name):
    with (path/(name+'.csv')).open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def load_streams(path):
    data = defaultdict(list)
    with path.open(encoding='utf-8') as f:
        for row in csv.DictReader(f):
            key = int(row['seed']), row['case'], row['fault'], int(row['decision_tick'])
            notice = (int(row['source_tick']), row['mode'],
                      int(row['hold_start']) if row['hold_start'] else None)
            data[key].append((int(row['sent_tick']), notice))
    return data


def decode(policy, due, receipts):
    src, state, refused = -1, '', 0
    seen = known = False
    for now, (t, mode, start) in receipts:
        if not src < t < now:
            refused += 1
            continue
        src, state = t, mode
        seen |= mode == 'HOLD' and t >= 1125
        known |= seen or (policy == 'history' and start is not None and 1125 <= start <= t)
    shift = state != 'FOLLOW' or src < 1125 or due-src > 20
    return shift, dict(decision_tick=due, last_mode=state, age_ms=10*(due-src) if state else '',
                       saw_hold=seen, knows_hold=known, refused=refused)


def check(row, **fields):
    for field, value in fields.items():
        assert str(row[field]) == str(value), (row, field, value, row[field])


def order(number, budgets=BUDGETS):
    shift = number % len(budgets)
    return budgets[shift:]+budgets[:shift]


def paused(fault, due):
    return {'open': set(), 'early': set(range(1125, 1144)), 'long': set(range(1125, due))}.get(
        fault, set(range(due-16, due)))


def pause_end(fault, due):
    return {'open': 0, 'early': 1144, 'long': due}.get(fault, due)


def main(path, source):
    recorded = load_streams(source)
    grid = list(product(SEEDS, CASES, PROFILES))
    assert list(recorded) == [(*g, 1184 if g[1] == 'quick' else 1185) for g in grid]
    dds, published, received, ticks = (read(path, name) for name in
                                       ('dds', 'published', 'received', 'ticks'))
    wanted = {(*g, b, p) for g, b, p in product(grid, BUDGETS, POLICIES)}
    index = {(*(int(r['seed']), r['case'], r['fault']), int(r['budget_ms']), r['policy']): r
             for r in dds}
    assert len(index) == len(dds) == len(wanted) and set(index) == wanted

    by_budget = defaultdict(list)
    for row in published:
        by_budget[int(row['seed']), row['case'], row['fault'], int(row['budget_ms'])].append(row)
    tx = {}
    for n, g in enumerate(grid):
        due = 1184 if g[1] == 'quick' else 1185
        packets = recorded[(*g, due)]
        for rank, budget in enumerate(order(n)):
            rows = by_budget[(*g, budget)]
            assert len(rows) == len(packets)
            for j, (row, (step, packet)) in enumerate(zip(rows, packets, strict=True)):
                ident = f'{n}/{budget}/{j}'
                check(row, seed=g[0], case=g[1], fault=g[2], budget_ms=budget,
                      key=ident, sent_tick=step)
                elapsed = int(row['elapsed_ns'])
                assert elapsed >= (step-FIRST)*TICK
                tx[ident] = ((*g, budget), elapsed, packet)
            check(index[(*g, budget, 'drain')], budget_rank=rank)
            check(index[(*g, budget, 'history')], budget_rank=rank)
    assert len(published) == len(tx)

    rx, seen, counts = defaultdict(list), set(), Counter()
    for row in received:
        ident, reader, budget = row['key'], row['reader'], int(row['budget_ms'])
        gbudget, sent, packet = tx[ident]
        g = gbudget[:3]
        tick, elapsed = int(row['service_tick']), int(row['elapsed_ns'])
        due = 1184 if g[1] == 'quick' else 1185
        assert (int(row['seed']), row['case'], row['fault']) == g and reader in READERS
        assert (reader, ident) not in seen
        seen.add((reader, ident))
        assert tick <= due and tick not in paused(g[2], due)
        assert sent <= elapsed < (tick-FIRST)*TICK
        counts[g, budget, reader, tick] += 1
        assert counts[g, budget, reader, tick] <= (4 if reader == 'drain' else 1)
        rx[g, budget, reader].append((tick, packet))

    tick_index = defaultdict(list)
    for row in ticks:
        key = (int(row['seed']), row['case'], row['fault'], int(row['budget_ms']), row['reader'])
        tick_index[key].append(row)
        due = 1184 if row['case'] == 'quick' else 1185
        tick = int(row['service_tick'])
        started, finished = int(row['started_ns']), int(row['finished_ns'])
        deadline = (tick-FIRST)*TICK
        missed = started >= deadline
        assert FIRST < tick <= due and finished >= started
        check(row, missed=int(missed))
        taken = int(row['taken'])
        assert 0 <= taken <= (4 if row['reader'] == 'drain' else 1)
        if missed:
            assert taken == 0

    for g in grid:
        due = 1184 if g[1] == 'quick' else 1185
        expected_ticks = [t for t in range(FIRST+1, due+1) if t not in paused(g[2], due)]
        end = pause_end(g[2], due)
        for budget in BUDGETS:
            for reader in READERS:
                rows = tick_index[(*g, budget, reader)]
                assert [int(r['service_tick']) for r in rows] == expected_ticks
                missed = sum(int(r['missed']) for r in rows)
                for policy in (('drain', 'history') if reader == 'drain' else (reader,)):
                    check(index[(*g, budget, policy)], skipped=missed)
            drain, history = index[(*g, budget, 'drain')], index[(*g, budget, 'history')]
            assert all(drain[k] == history[k] for k in drain if k not in ('policy', 'knows_hold'))
            for policy in POLICIES:
                row = index[(*g, budget, policy)]
                reader = 'drain' if policy == 'history' else policy
                samples = rx[g, budget, reader]
                assert samples == sorted(samples, key=lambda s: s[0])
                shift, fields = decode(policy, due, samples)
                check(row, shift=shift, **fields, callbacks=len(samples), foreign=0)
                served = [int(r['service_tick']) for r in tick_index[(*g, budget, reader)]
                          if r['missed'] == '0']
                after = [t for t in served if t >= end]
                check(row, first_tick=after[0] if after else '')

    summary = json.loads((path/'dds.json').read_text())
    assert summary['published'] == len(published) and summary['received'] == len(received)
    assert summary['ticks'] == len(ticks) and summary['streams'] == len(grid)
    assert summary['replays'] == len(grid)*len(BUDGETS) and summary['budgets_ms'] == list(BUDGETS)
    print(path, len(published), 'publications,', len(received), 'callbacks and',
          len(ticks), 'ticks checked')
    for budget in BUDGETS:
        print(f'budget {budget} ms')
        for policy in POLICIES:
            values = [r for r in dds if int(r['budget_ms']) == budget and r['policy'] == policy]
            ages = sorted(int(r['age_ms']) for r in values if r['age_ms'])
            reader = 'drain' if policy == 'history' else policy
            group = [r for r in ticks if int(r['budget_ms']) == budget and r['reader'] == reader]
            finish = sorted(int(r['finished_ns'])-int(r['started_ns'])
                            for r in group if r['missed'] == '0')
            print(policy, dict(available=len(ages),
                               p95_ms=ages[ceil(.95*len(ages))-1] if ages else None,
                               lost_hold=sum(r['knows_hold'] == 'False' for r in values),
                               skipped=sum(int(r['missed']) for r in group),
                               late=sum(int(r['late']) for r in values),
                               missed_ticks=sum(int(r['missed']) for r in group),
                               service_p95_us=(finish[ceil(.95*len(finish))-1]//1000
                                               if finish else None)))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    parser.add_argument('--streams', type=Path,
                        default=Path(__file__).resolve().parents[1]/'v1.18'/'streams.csv')
    args = parser.parse_args()
    main(args.dir, args.streams)
