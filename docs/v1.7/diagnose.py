"""Reproduce the XY residuals in innovation.svg with the 1.7 simulator."""
import argparse
import csv
from pathlib import Path
from unittest.mock import patch

import numpy as np

from drone_lab import research
from drone_lab.confirmation_eval import WINDOWS, trial
from drone_lab.experiment import write_csv
from drone_lab.follow import Follower, TIMEOUT


def replay(seed, window, events):
    update = Follower.update

    def observe(self, now, stamp, point, xy, speed):
        previous = self.last
        error = threshold = None
        if (previous is not None and point is not None and 0 <= now-stamp < TIMEOUT
                and 0 < stamp-previous < TIMEOUT):
            dt = stamp-previous
            # Mirror the 1.7 alpha-beta filter for diagnostics only.
            error = float(np.linalg.norm(point-(self.estimate + dt*self.velocity)))
            threshold = .85 + 1.65*dt
        update(self, now, stamp, point, xy, speed)
        if 7.6 <= now <= 8.7:
            if error is not None and self.locked != (error <= threshold):
                raise ValueError('The diagnostic threshold differs from the filter')
            events.append(dict(seed=seed, confirm_ticks=window, received_s=round(now, 2),
                               exposure_s=round(stamp, 2), previous_s=previous,
                               point_valid=point is not None, innovation_m=error,
                               threshold_m=threshold, locked=self.locked))

    with patch.object(Follower, 'update', observe):
        return trial((seed, 1, window))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/confirmation/innovations.csv'))
    args = parser.parse_args()
    with Path(__file__).with_name('flights.csv').open() as f:
        expected = {(int(r['seed']), int(r['confirm_ticks'])): float(r['stable_s'])
                    for r in csv.DictReader(f) if r['stable_s']}
    research.init_worker()
    events = []
    for seed in (1350, 1353):
        for window in WINDOWS:
            result = replay(seed, window, events)
            if result['stable_s'] != expected[seed, window]:
                raise ValueError(f'FOLLOW timing changed for seed {seed} and window {window}')
    args.out.parent.mkdir(exist_ok=True, parents=True)
    write_csv(args.out, events)


if __name__ == '__main__':
    main()
