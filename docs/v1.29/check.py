"""Recompute last-publication acceptance from the 1.25 and 1.26 tables."""
import argparse
import csv
import json
from pathlib import Path

import last

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    expected = last.collect()
    stored = list(csv.DictReader((args.dir/'last.csv').open()))
    assert len(stored) == len(expected) == 1080
    for left, right in zip(stored, expected, strict=True):
        assert left == right
    report = json.loads((args.dir/'summary.json').read_text())
    assert report == last.summary(expected)
    print(args.dir, len(stored), 'drain decisions checked')
    print(report)
