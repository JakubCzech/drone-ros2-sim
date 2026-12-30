"""See which readers recorded the last publication that drain missed."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent
RUNS = DOCS/'v1.31'


def flights():
    return {(r['seed'], r['case'], r['fault'], r['policy']): r
            for r in csv.DictReader((DOCS/'v1.18'/'flights.csv').open())}


def mark(reader, key, ident, received, late):
    if ident in received[reader][key]:
        return 'accepted'
    if ident in late[reader][key]:
        return 'late'
    return 'absent'


def collect():
    local = flights()
    rows = []
    for run in ('run1', 'run2', 'run3'):
        folder = RUNS/run
        received = defaultdict(lambda: defaultdict(set))
        late = defaultdict(lambda: defaultdict(set))
        published = defaultdict(list)
        for row in csv.DictReader((folder/'received.csv').open()):
            received[row['reader']][row['seed'], row['case'], row['fault']].add(row['key'])
        for row in csv.DictReader((folder/'late.csv').open()):
            late[row['reader']][row['seed'], row['case'], row['fault']].add(row['key'])
        for row in csv.DictReader((folder/'published.csv').open()):
            published[row['seed'], row['case'], row['fault']].append(row)
        for row in csv.DictReader((folder/'dds.csv').open()):
            if row['policy'] != 'drain':
                continue
            mode = local[row['seed'], row['case'], row['fault'], 'drain']['local_mode']
            if row['shift'] != 'True' or mode != 'FOLLOW':
                continue
            key = row['seed'], row['case'], row['fault']
            decision = int(row['decision_tick'])
            last = sorted((p for p in published[key] if int(p['sent_tick']) <= decision-1),
                          key=lambda p: int(p['sent_tick']))[-1]
            drain = mark('drain', key, last['key'], received, late)
            latest = mark('latest', key, last['key'], received, late)
            single = mark('single', key, last['key'], received, late)
            if drain == 'late':
                kind = 'drain_late'
            elif latest == 'accepted':
                kind = 'latest_accepted'
            else:
                kind = 'unseen'
            rows.append(dict(run=run, seed=row['seed'], case=row['case'], fault=row['fault'],
                             decision_tick=row['decision_tick'], last_key=last['key'],
                             last_sent_tick=last['sent_tick'], drain=drain, latest=latest,
                             single=single, kind=kind, last_mode=row['last_mode'],
                             age_ms=row['age_ms']))
    return rows


def summary(rows):
    kinds = ('drain_late', 'latest_accepted', 'unseen')
    return dict(extra=len(rows), kinds={k: sum(r['kind'] == k for r in rows) for k in kinds},
                unseen_latest_absent=sum(r['kind'] == 'unseen' and r['latest'] == 'absent'
                                         for r in rows),
                unseen_single_absent=sum(r['kind'] == 'unseen' and r['single'] == 'absent'
                                         for r in rows))


def write(out):
    rows = collect()
    out.mkdir(parents=True, exist_ok=True)
    fields = ['run', 'seed', 'case', 'fault', 'decision_tick', 'last_key', 'last_sent_tick',
              'drain', 'latest', 'single', 'kind', 'last_mode', 'age_ms']
    with (out/'peers.csv').open('w', newline='') as handle:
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
    print(args.out, len(rows), 'extra drain shifts compared across readers')
