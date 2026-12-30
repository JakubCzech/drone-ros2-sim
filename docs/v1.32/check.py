"""Recompute peer-reader records of the last publication from the 1.31 tables."""
import argparse
import csv
import json
from pathlib import Path

import peers

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    expected = peers.collect()
    stored = list(csv.DictReader((args.dir/'peers.csv').open()))
    assert len(stored) == len(expected)
    for left, right in zip(stored, expected, strict=True):
        assert left == right
    report = json.loads((args.dir/'summary.json').read_text())
    assert report == peers.summary(expected)
    print(args.dir, len(stored), 'extra drain shifts checked')
    print(report['kinds'])
