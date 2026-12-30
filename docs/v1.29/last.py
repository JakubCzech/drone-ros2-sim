"""Check whether drain accepted the last usable publication before each decision."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent
TICK = 10_000_000
FIRST = 1120
SERIES = (('1.25', DOCS/'v1.25'), ('1.26', DOCS/'v1.26'))


def flights():
    return {(r['seed'], r['case'], r['fault'], r['policy']): r
            for r in csv.DictReader((DOCS/'v1.18'/'flights.csv').open())}


def delay_ns(elapsed_ns, sent_tick):
    return int(elapsed_ns)-(int(sent_tick)-FIRST)*TICK


def collect():
    local = flights()
    rows = []
    for version, folder in SERIES:
        for run in ('run1', 'run2', 'run3'):
            dds = [r for r in csv.DictReader((folder/run/'dds.csv').open())
                   if r['policy'] == 'drain']
            pubs = list(csv.DictReader((folder/run/'published.csv').open()))
            recs = [r for r in csv.DictReader((folder/run/'received.csv').open())
                    if r['reader'] == 'drain']
            ticks = {(t['seed'], t['case'], t['fault'], t['budget_ms'], t['service_tick']): t
                     for t in csv.DictReader((folder/run/'ticks.csv').open())
                     if t['reader'] == 'drain'}
            published = defaultdict(list)
            received = defaultdict(set)
            for pub in pubs:
                published[pub['seed'], pub['case'], pub['fault'], pub['budget_ms']].append(pub)
            for rec in recs:
                received[rec['seed'], rec['case'], rec['fault'], rec['budget_ms']].add(rec['key'])
            for row in dds:
                key = row['seed'], row['case'], row['fault'], row['budget_ms']
                decision = int(row['decision_tick'])
                usable = sorted((p for p in published[key] if int(p['sent_tick']) <= decision-1),
                                key=lambda p: int(p['sent_tick']))
                last = usable[-1]
                tick = ticks[row['seed'], row['case'], row['fault'],
                             row['budget_ms'], row['decision_tick']]
                mode = local[row['seed'], row['case'], row['fault'], 'drain']['local_mode']
                extra = row['shift'] == 'True' and mode == 'FOLLOW'
                rows.append(dict(
                    version=version, run=run, budget_ms=row['budget_ms'],
                    seed=row['seed'], case=row['case'], fault=row['fault'],
                    decision_tick=row['decision_tick'], last_key=last['key'],
                    last_sent_tick=last['sent_tick'],
                    pub_delay_ns=str(delay_ns(last['elapsed_ns'], last['sent_tick'])),
                    accepted_last='True' if last['key'] in received[key] else 'False',
                    published_after_start='True' if int(last['elapsed_ns']) > int(tick['started_ns'])
                    else 'False',
                    extra='True' if extra else 'False',
                    local_mode=mode, last_mode=row['last_mode'], age_ms=row['age_ms'],
                    shift=row['shift']))
    return rows


def summary(rows):
    extra = [r for r in rows if r['extra'] == 'True']
    other = [r for r in rows if r['extra'] == 'False']
    missed_other = [r for r in other if r['accepted_last'] == 'False']
    return dict(
        decisions=len(rows),
        extra=len(extra),
        extra_accepted_last=sum(r['accepted_last'] == 'True' for r in extra),
        extra_published_after_start=sum(r['published_after_start'] == 'True' for r in extra),
        other=len(other),
        other_accepted_last=sum(r['accepted_last'] == 'True' for r in other),
        other_missed_last=len(missed_other),
        other_missed_follow_kept=sum(r['local_mode'] == 'FOLLOW' and r['shift'] == 'False'
                                     for r in missed_other),
        other_missed_acquire=sum(r['local_mode'] == 'ACQUIRE' for r in missed_other))


def write(out):
    rows = collect()
    out.mkdir(parents=True, exist_ok=True)
    fields = ['version', 'run', 'budget_ms', 'seed', 'case', 'fault', 'decision_tick',
              'last_key', 'last_sent_tick', 'pub_delay_ns', 'accepted_last',
              'published_after_start', 'extra', 'local_mode', 'last_mode', 'age_ms', 'shift']
    with (out/'last.csv').open('w', newline='') as handle:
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
    print(args.out, len(rows), 'drain decisions checked for the last publication')
