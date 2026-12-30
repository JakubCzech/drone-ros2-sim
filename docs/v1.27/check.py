"""Recompute extra-shift classes from the published 1.23-1.26 tables."""
import argparse
import csv
import json
from pathlib import Path

import classify

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    expected = classify.collect()
    stored = list(csv.DictReader((args.dir/'cases.csv').open()))
    assert len(stored) == len(expected)
    for left, right in zip(stored, expected, strict=True):
        assert {k: left[k] for k in right} == {k: str(right[k]) for k in right}
    report = json.loads((args.dir/'summary.json').read_text())
    assert report == classify.summary(expected)
    print(args.dir, len(stored), 'extra drain shifts checked')
    print(report['kinds'])
