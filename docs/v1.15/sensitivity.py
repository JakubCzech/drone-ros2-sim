"""Static synthetic check of three results after a camera contradiction."""
import argparse
from heapq import heappop, heappush
from itertools import product
from pathlib import Path

import numpy as np

from drone_lab.cadence import CaptureSchedule
from drone_lab.control import Pilot
from drone_lab.experiment import write_csv
from drone_lab.jitter_eval import DELAYS, DISPUTE, FIRST, SCHEDULES, TARGET
from drone_lab.retraction import DeferredPilot
from drone_lab.retraction_eval import packets

UNSEEN = (5, 9, 14, 21, 26)


def scenarios():
    for first, second in product(DELAYS, repeat=2):
        yield 'reference', first, second, 10
    for first, second, third in product((*UNSEEN, None), UNSEEN, (*DELAYS, None)):
        yield 'missing_first' if first is None else 'new', first, second, third


def replay(policy, first, second, third):
    pilot = (Pilot if policy == 'immediate' else DeferredPilot)(controller='pid', follow_xy=True)
    camera = (SCHEDULES[policy] or CaptureSchedule)(25)
    state = np.array([0., 0., 2.6]), np.array([1., 0., 0., 0.]), np.zeros(3), np.zeros(3)
    delays = iter((first, second, third))
    queue, shots = [], []
    hit = (0., True, 0.)
    returned = None
    for i in range(1025, 1300):
        if camera.capture(i, True):
            shots.append(i)
            if i <= TARGET:
                reports = packets(-6, 'positive_first', 1, i, 10, hit)
            else:
                latency = next(delays, 10)
                reports = () if latency is None else ((latency, hit),)
            for delay, payload in reports:
                heappush(queue, (i+delay, i, payload))
        while queue and queue[0][0] == i:
            _, stamp, payload = heappop(queue)
            camera.observe(stamp, payload[1])
            pilot.observe(stamp/100, *payload)
        pilot.step(i/100, *state)
        if i == DISPUTE-1 and pilot.mode != 'FOLLOW':
            raise ValueError('Missing anchor before dispute')
        if i == DISPUTE and (pilot.mode != 'HOLD' or pilot.following):
            raise ValueError('Missed retraction')
        if i > DISPUTE and pilot.mode == 'FOLLOW' and returned is None:
            returned = i
        if returned is not None and pilot.mode != 'FOLLOW':
            raise ValueError('Interrupted recovery')
    if returned is None or returned > 1280 or len(shots) != 11 or shots[4] != FIRST:
        raise ValueError('Insufficient recovery or changed exposure budget')
    return (returned-DISPUTE)*10


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/jitter/sensitivity.csv'))
    args = parser.parse_args()
    rows = []
    for group, first, second, third in scenarios():
        times = {policy+'_ms': replay(policy, first, second, third) for policy in SCHEDULES}
        rows.append(dict(group=group, first_ms=first*10 if first else None,
                         second_ms=second*10, third_ms=third*10 if third else None, **times))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(args.out, rows)


if __name__ == '__main__':
    main()
