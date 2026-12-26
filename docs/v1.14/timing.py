"""Static-pose sensitivity test. No future camera result or dynamic feedback."""
import argparse
from itertools import product
from pathlib import Path

import numpy as np

from drone_lab.control import Pilot
from drone_lab.experiment import write_csv
from drone_lab.retraction import DeferredPilot


def check(policy, latency, gap):
    pilot = (DeferredPilot if policy == 'wait' else Pilot)(controller='pid', follow_xy=True)
    state = np.array([0., 0., 2.6]), np.array([1., 0., 0., 0.]), np.zeros(3), np.zeros(3)
    delivery = 1100+latency
    dispute = delivery+gap
    used = xy = 0
    for i in range(1025, dispute+1):
        if i in (1025, 1050):
            pilot.observe(i/100, .0, True, .0)
        if i == delivery:
            pilot.observe(11., .02, True, .0)
        if i == dispute:
            pilot.observe(11., .0, False, .0)
        pilot.step(i/100, *state)
        used += int(pilot.following and pilot.observed_at == 11.)
        xy += int(pilot.follower.locked and pilot.follower.last == 11.)
    if pilot.mode != 'HOLD' or pilot.following:
        raise ValueError('Dispute did not immediately stop guidance')
    expected = max(0, gap-5) if policy == 'wait' and latency >= 20 else gap
    if used != expected:
        raise ValueError('Unexpected acceptance interval')
    return dict(policy=policy, latency_ms=latency*10, gap_ms=gap*10,
                withdrawn_ticks=used, withdrawn_xy_ticks=xy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/retraction/timing.csv'))
    args = parser.parse_args()
    rows = [check(*case) for case in product(('immediate', 'wait'), range(15, 36), range(11))]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(args.out, rows)


if __name__ == '__main__':
    main()
