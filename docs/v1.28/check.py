"""Recompute decision-window slack from the published 1.25 and 1.26 ticks."""
import argparse
import csv
import json
from pathlib import Path

import slack

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    expected = slack.collect()
    stored = list(csv.DictReader((args.dir/'slack.csv').open()))
    assert len(stored) == len(expected) == 1080
    for left, right in zip(stored, expected, strict=True):
        assert left == right
    report = json.loads((args.dir/'summary.json').read_text())
    assert report == slack.summary(expected)
    print(args.dir, len(stored), 'drain decision ticks checked')
    print('extra on time', report['extra_ontime'])
