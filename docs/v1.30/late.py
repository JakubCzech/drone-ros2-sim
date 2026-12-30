"""Classify extra drain shifts by late callbacks and skipped ticks."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent
SERIES = (('1.25', DOCS/'v1.25'), ('1.26', DOCS/'v1.26'))


def flights():
    return {(r['seed'], r['case'], r['fault'], r['policy']): r
            for r in csv.DictReader((DOCS/'v1.18'/'flights.csv').open())}


def kind(late, skipped):
    if late > 0:
        return 'late'
    if skipped > 0:
        return 'skipped_only'
    return 'neither'


def collect():
    local = flights()
    rows = []
    for version, folder in SERIES:
        for run in ('run1', 'run2', 'run3'):
            for row in csv.DictReader((folder/run/'dds.csv').open()):
                if row['policy'] != 'drain':
                    continue
                mode = local[row['seed'], row['case'], row['fault'], 'drain']['local_mode']
                extra = row['shift'] == 'True' and mode == 'FOLLOW'
                late, skipped = int(row['late']), int(row['skipped'])
                rows.append(dict(version=version, run=run, budget_ms=row['budget_ms'],
                                 seed=row['seed'], case=row['case'], fault=row['fault'],
                                 late=row['late'], skipped=row['skipped'],
                                 callbacks=row['callbacks'], last_mode=row['last_mode'],
                                 age_ms=row['age_ms'], extra='True' if extra else 'False',
                                 kind=kind(late, skipped) if extra else ''))
    return rows


def summary(rows):
    extra = [r for r in rows if r['extra'] == 'True']
    other = [r for r in rows if r['extra'] == 'False']
    kinds = ('late', 'skipped_only', 'neither')
    return dict(decisions=len(rows), extra=len(extra),
                extra_kinds={k: sum(r['kind'] == k for r in extra) for k in kinds},
                other=len(other),
                other_late=sum(int(r['late']) > 0 for r in other),
                neither=[dict(version=r['version'], run=r['run'], budget_ms=r['budget_ms'],
                              seed=r['seed'], case=r['case'], fault=r['fault'],
                              callbacks=r['callbacks'], last_mode=r['last_mode'],
                              age_ms=r['age_ms'])
                         for r in extra if r['kind'] == 'neither'])


def write(out):
    rows = collect()
    out.mkdir(parents=True, exist_ok=True)
    fields = ['version', 'run', 'budget_ms', 'seed', 'case', 'fault', 'late', 'skipped',
              'callbacks', 'last_mode', 'age_ms', 'extra', 'kind']
    with (out/'late.csv').open('w', newline='') as handle:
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
    print(args.out, sum(r['extra'] == 'True' for r in rows), 'extra drain shifts classified')
