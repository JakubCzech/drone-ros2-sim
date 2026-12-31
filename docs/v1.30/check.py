"""Recompute late-callback classes from the 1.25 and 1.26 drain rows."""
import argparse
import csv
import json
from pathlib import Path

import late

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    expected = late.collect()
    stored = list(csv.DictReader((args.dir/'late.csv').open()))
    assert len(stored) == len(expected) == 1080
    for left, right in zip(stored, expected, strict=True):
        assert left == right
    report = json.loads((args.dir/'summary.json').read_text())
    assert report == late.summary(expected)
    print(args.dir, len(stored), 'drain decisions checked')
    print(report['extra_kinds'])
