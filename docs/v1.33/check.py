"""Recompute reader order for the latest-accepted cases from 1.31 and 1.32."""
import argparse
import csv
import json
from pathlib import Path

import order

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    expected = order.collect()
    stored = list(csv.DictReader((args.dir/'order.csv').open()))
    assert len(stored) == len(expected)
    for left, right in zip(stored, expected, strict=True):
        assert left == right
    report = json.loads((args.dir/'summary.json').read_text())
    assert report == order.summary(expected)
    print(args.dir, len(stored), 'latest-accepted cases checked')
    print(report)
