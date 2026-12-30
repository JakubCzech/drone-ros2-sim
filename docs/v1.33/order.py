"""Compare reader order with the last publication that latest accepted and drain missed."""
import argparse
import csv
import json
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent
CASES = ('quick', 'medium_short', 'edge90', 'edge20', 'first_lost_slow_second', 'last_two_lost')
PROFILES = ('open', 'early', 'tail', 'long', 'replay')
SEEDS = (1975, 1986, 1997)
READERS = ('latest', 'single', 'drain')


def collect():
    grid = list(product(SEEDS, CASES, PROFILES))
    peers = [r for r in csv.DictReader((DOCS/'v1.32'/'peers.csv').open())
             if r['kind'] == 'latest_accepted']
    rows = []
    for peer in peers:
        number = grid.index((int(peer['seed']), peer['case'], peer['fault']))
        start = number % len(READERS)
        order = READERS[start:]+READERS[:start]
        folder = DOCS/'v1.31'/peer['run']
        drain = next(r for r in csv.DictReader((folder/'dds.csv').open())
                     if r['policy'] == 'drain' and r['seed'] == peer['seed']
                     and r['case'] == peer['case'] and r['fault'] == peer['fault'])
        tick = next(t for t in csv.DictReader((folder/'ticks.csv').open())
                    if t['reader'] == 'drain' and t['seed'] == peer['seed']
                    and t['case'] == peer['case'] and t['fault'] == peer['fault']
                    and t['service_tick'] == drain['decision_tick'])
        latest = next(r for r in csv.DictReader((folder/'received.csv').open())
                      if r['reader'] == 'latest' and r['key'] == peer['last_key'])
        rows.append(dict(run=peer['run'], seed=peer['seed'], case=peer['case'],
                         fault=peer['fault'], order=' '.join(order),
                         latest_before_drain='True' if order.index('latest') < order.index('drain')
                         else 'False',
                         latest_tick=latest['service_tick'],
                         decision_tick=drain['decision_tick'],
                         drain_missed=tick['missed'], drain_taken=tick['taken'],
                         last_mode=drain['last_mode'], age_ms=drain['age_ms']))
    return rows


def summary(rows):
    return dict(cases=len(rows),
                latest_before_drain=sum(r['latest_before_drain'] == 'True' for r in rows),
                latest_on_decision=sum(r['latest_tick'] == r['decision_tick'] for r in rows),
                drain_served_decision=sum(r['drain_missed'] == '0' for r in rows),
                drain_missed_decision=sum(r['drain_missed'] == '1' for r in rows))


def write(out):
    rows = collect()
    out.mkdir(parents=True, exist_ok=True)
    fields = ['run', 'seed', 'case', 'fault', 'order', 'latest_before_drain',
              'latest_tick', 'decision_tick', 'drain_missed', 'drain_taken',
              'last_mode', 'age_ms']
    with (out/'order.csv').open('w', newline='') as handle:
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
    print(args.out, len(rows), 'latest-accepted cases ordered')
