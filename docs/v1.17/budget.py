"""Replay just the FOLLOW bit. No physics or extra flights are implied."""
import argparse
import csv
from itertools import product
from pathlib import Path

from check import DELAY, load

SOURCES = ('stamped', 'event', 'replace')
LINKS = ('d10', 'd30', 'd50', 'd100')


def publications(restored, policy):
    """At each transition optionally spend the next 100 ms slot early."""
    previous = True
    skip = None
    for step in range(1120, 1191):
        state = step < 1125 or step >= restored
        change = state != previous
        previous = state
        if change and policy != 'stamped':
            if step % 10 and policy == 'replace':
                skip = 10*(step//10+1)
        elif step % 10 or step == skip:
            continue
        yield step, state


def replay(restored, decision, delay, policy, loss):
    packets = list(publications(restored, policy))
    surviving = [(t, state) for t, state in packets if not (loss and t == restored)]
    # We count all eight slots including 1190, but the decision only sees
    # packets arriving by 1184 or 1185. Never use later controller updates.
    received = [(t, state) for t, state in surviving if t+delay <= decision]
    veto = any(state and t >= max(1125, decision-20) for t, state in received[-1:])
    return dict(sent=len(packets), dropped=len(packets)-len(surviving), extra=not veto)


def compare(flights):
    rows = []
    for (seed, case, arm, _), r in flights.items():
        if arm != 'off' or r['local_mode'] != 'FOLLOW':
            continue
        restored, decision = int(r['stable_tick']), int(r['decision_tick'])
        if not 1125 < restored < decision:
            raise ValueError('Expected a completed recovery before the decision')
        for link, loss, policy in product(LINKS, (False, True), SOURCES):
            score = replay(restored, decision, DELAY[link], policy, loss)
            if not loss and policy != 'replace':
                actual = flights[seed, case, link, policy]
                if str(score['extra']) != actual['shifted']:
                    raise ValueError('Unexpected decision with no packet loss')
            rows.append(dict(seed=seed, case=case, delay_ms=10*DELAY[link],
                             policy=policy, loss_at_recovery=loss, **score))
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path('reports/mode'))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    rows = compare(load(args.dir, 'flights.csv'))
    if len(rows) != 576:
        raise ValueError('Expected the complete grid of flights')
    if args.check:
        with (args.dir/'budget.csv').open(encoding='utf-8') as f:
            stored = list(csv.DictReader(f))
        if stored != [{k: str(v) for k, v in r.items()} for r in rows]:
            raise ValueError('Unexpected replay result')
    else:
        with (args.dir/'budget.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    for loss, policy in product((False, True), SOURCES):
        group = [r for r in rows if r['loss_at_recovery'] == loss and r['policy'] == policy]
        print(f'loss={loss} {policy:8} trials={len(group)}',
              *(f'{k}={sum(r[k] for r in group)}' for k in ('sent', 'dropped', 'extra')))
