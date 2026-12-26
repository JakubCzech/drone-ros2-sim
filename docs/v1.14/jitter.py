"""Static synthetic check of the two results after a camera contradiction."""
import argparse
from heapq import heappop, heappush
from itertools import product
from pathlib import Path

import numpy as np

from drone_lab.cadence import CaptureSchedule
from drone_lab.control import Pilot
from drone_lab.experiment import write_csv
from drone_lab.retraction import ConflictSchedule, DeferredPilot
from drone_lab.retraction_eval import POLICIES

DELAYS = (4, 10, 19, 20, 28)


def check(policy, first, second):
    pilot = (DeferredPilot if policy in ('wait', 'advance') else Pilot)(
        controller='pid', follow_xy=True)
    camera = (ConflictSchedule if policy in ('camera', 'advance') else CaptureSchedule)(25)
    state = np.array([0., 0., 2.6]), np.array([1., 0., 0., 0.]), np.zeros(3), np.zeros(3)
    queue, shots, arrivals = [], [], []
    returned = None
    for i in range(1025, 1250):
        if camera.capture(i, True):
            if i == 1100:
                heappush(queue, (1124, i, True))
                heappush(queue, (1125, i, False))
            elif i != 1075:
                if i > 1100:
                    shots.append(i)
                delay = (first, second)[len(shots)-1] if 1 <= len(shots) <= 2 else 10
                heappush(queue, (i+delay, i, True))
        while queue and queue[0][0] == i:
            _, stamp, hit = heappop(queue)
            if stamp > 1100:
                arrivals.append(stamp)
            camera.observe(stamp, hit)
            pilot.observe(stamp/100, 0., hit, 0.)
        pilot.step(i/100, *state)
        if i == 1123 and pilot.mode != 'FOLLOW':
            raise ValueError('Missing reference exposure')
        if i == 1125 and pilot.mode != 'HOLD':
            raise ValueError('Missed contradiction')
        if i > 1125 and pilot.mode == 'FOLLOW' and returned is None:
            returned = i
        if returned is not None and pilot.mode != 'FOLLOW':
            raise ValueError('Unstable recovery')
    if returned is None or shots[0] != 1125 or shots[2:] != [1175, 1200, 1225]:
        raise ValueError('Missing recovery or unexpected schedule')
    return dict(policy=policy, first_ms=first*10, second_ms=second*10,
                second_capture_tick=shots[1], reversed_order=arrivals[0] != shots[0],
                recovery_ms=(returned-1125)*10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/retraction/jitter.csv'))
    args = parser.parse_args()
    rows = [check(*case) for case in product(POLICIES, DELAYS, DELAYS)]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(args.out, rows)


if __name__ == '__main__':
    main()
