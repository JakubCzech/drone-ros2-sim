"""Classify extra drain shifts from published 1.23-1.26 replays."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent
SERIES = (
    ('1.23', 'run1', DOCS/'v1.23'/'run1', None),
    ('1.23', 'run2', DOCS/'v1.23'/'run2', None),
    ('1.23', 'run3', DOCS/'v1.23'/'run3', None),
    ('1.24', 'run1', DOCS/'v1.24'/'run1', 8),
    ('1.24', 'run2', DOCS/'v1.24'/'run2', 8),
    ('1.24', 'run3', DOCS/'v1.24'/'run3', 8),
    ('1.24', 'run4', DOCS/'v1.24'/'run4', 8),
    ('1.24', 'run5', DOCS/'v1.24'/'run5', 8),
    ('1.24', 'run6', DOCS/'v1.24'/'run6', 8),
    ('1.25', 'run1', DOCS/'v1.25'/'run1', None),
    ('1.25', 'run2', DOCS/'v1.25'/'run2', None),
    ('1.25', 'run3', DOCS/'v1.25'/'run3', None),
    ('1.26', 'run1', DOCS/'v1.26'/'run1', None),
    ('1.26', 'run2', DOCS/'v1.26'/'run2', None),
    ('1.26', 'run3', DOCS/'v1.26'/'run3', None),
)


def flights():
    return {(r['seed'], r['case'], r['fault'], r['policy']): r
            for r in csv.DictReader((DOCS/'v1.18'/'flights.csv').open())}


def missed_decision(ticks, row):
    return any(t['missed'] == '1' and t['service_tick'] == row['decision_tick']
               for t in ticks
               if t['reader'] == 'drain' and t['budget_ms'] == row['budget_ms']
               and t['seed'] == row['seed'] and t['case'] == row['case']
               and t['fault'] == row['fault'])


def kind(row, ticks):
    if missed_decision(ticks, row):
        return 'missed'
    if row['last_mode'] == 'FOLLOW':
        return 'stale_follow'
    return 'wrong_mode'


def collect():
    local = flights()
    rows = []
    for version, run, path, only in SERIES:
        dds = list(csv.DictReader((path/'dds.csv').open()))
        ticks = list(csv.DictReader((path/'ticks.csv').open()))
        for row in dds:
            if row['policy'] != 'drain':
                continue
            if only is not None and int(row['budget_ms']) != only:
                continue
            mode = local[row['seed'], row['case'], row['fault'], 'drain']['local_mode']
            if row['shift'] != 'True' or mode != 'FOLLOW':
                continue
            rows.append(dict(version=version, run=run, budget_ms=row['budget_ms'],
                             seed=row['seed'], case=row['case'], fault=row['fault'],
                             age_ms=row['age_ms'], last_mode=row['last_mode'],
                             callbacks=row['callbacks'], skipped=row['skipped'],
                             decision_tick=row['decision_tick'],
                             kind=kind(row, ticks)))
    return rows


def summary(rows):
    kinds = ('missed', 'stale_follow', 'wrong_mode')
    report = dict(cases=len(rows), kinds={k: sum(r['kind'] == k for r in rows) for k in kinds})
    for version in ('1.23', '1.24', '1.25', '1.26'):
        subset = [r for r in rows if r['version'] == version]
        report[version] = dict(cases=len(subset),
                               **{k: sum(r['kind'] == k for r in subset) for k in kinds})
    for budget in ('8', '9'):
        subset = [r for r in rows if r['budget_ms'] == budget]
        report[f'budget_{budget}'] = dict(cases=len(subset),
                                         **{k: sum(r['kind'] == k for r in subset) for k in kinds})
    report['cases_faults'] = dict(Counter(f"{r['case']}/{r['fault']}" for r in rows))
    return report


def write(out):
    rows = collect()
    out.mkdir(parents=True, exist_ok=True)
    fields = ['version', 'run', 'budget_ms', 'seed', 'case', 'fault', 'age_ms',
              'last_mode', 'callbacks', 'skipped', 'decision_tick', 'kind']
    with (out/'cases.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (out/'summary.json').write_text(json.dumps(summary(rows), indent=2)+'\n')
    return rows


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT)
    args = parser.parse_args()
    rows = write(args.out)
    print(args.out, len(rows), 'extra drain shifts classified')
