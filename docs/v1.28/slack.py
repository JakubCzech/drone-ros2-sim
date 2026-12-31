"""Measure remaining decision-window time in the 1.25 and 1.26 replays."""
import argparse
import csv
import json
from math import ceil
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent
TICK = 10_000_000
FIRST = 1120
SERIES = (('1.25', DOCS/'v1.25'), ('1.26', DOCS/'v1.26'))


def flights():
    return {(r['seed'], r['case'], r['fault'], r['policy']): r
            for r in csv.DictReader((DOCS/'v1.18'/'flights.csv').open())}


def remain_ms(decision_tick, started_ns):
    return ((int(decision_tick)-FIRST)*TICK-int(started_ns))/1e6


def collect():
    local = flights()
    rows = []
    for version, folder in SERIES:
        for run in ('run1', 'run2', 'run3'):
            dds = list(csv.DictReader((folder/run/'dds.csv').open()))
            ticks = {(t['seed'], t['case'], t['fault'], t['budget_ms'], t['service_tick']): t
                     for t in csv.DictReader((folder/run/'ticks.csv').open())
                     if t['reader'] == 'drain'}
            for row in dds:
                if row['policy'] != 'drain':
                    continue
                tick = ticks[row['seed'], row['case'], row['fault'],
                             row['budget_ms'], row['decision_tick']]
                mode = local[row['seed'], row['case'], row['fault'], 'drain']['local_mode']
                extra = row['shift'] == 'True' and mode == 'FOLLOW'
                rows.append(dict(version=version, run=run, budget_ms=row['budget_ms'],
                                 seed=row['seed'], case=row['case'], fault=row['fault'],
                                 decision_tick=row['decision_tick'],
                                 started_ns=tick['started_ns'], missed=tick['missed'],
                                 remain_ms=f'{remain_ms(row["decision_tick"], tick["started_ns"]):.3f}',
                                 extra='True' if extra else 'False',
                                 last_mode=row['last_mode'], age_ms=row['age_ms']))
    return rows


def low_p05(values):
    ordered = sorted(values)
    return ordered[max(0, ceil(.05*len(ordered))-1)]


def group(rows):
    values = [float(r['remain_ms']) for r in rows]
    return dict(n=len(values), min_ms=min(values), p05_ms=low_p05(values),
                median_ms=median(values), under_1ms=sum(v < 1 for v in values),
                under_2ms=sum(v < 2 for v in values))


def summary(rows):
    extra_on = [r for r in rows if r['extra'] == 'True' and r['missed'] == '0']
    extra_miss = [r for r in rows if r['extra'] == 'True' and r['missed'] == '1']
    ok = [r for r in rows if r['extra'] == 'False']
    return dict(decisions=len(rows), extra_ontime=group(extra_on),
                extra_missed=group(extra_miss), other=group(ok),
                extra_ontime_under_1ms=sum(float(r['remain_ms']) < 1 for r in extra_on))


def write(out):
    rows = collect()
    out.mkdir(parents=True, exist_ok=True)
    fields = ['version', 'run', 'budget_ms', 'seed', 'case', 'fault', 'decision_tick',
              'started_ns', 'missed', 'remain_ms', 'extra', 'last_mode', 'age_ms']
    with (out/'slack.csv').open('w', newline='') as handle:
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
    print(args.out, len(rows), 'drain decision ticks measured')
