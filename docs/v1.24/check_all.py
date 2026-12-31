"""Check six independent 8 ms trio repeats with host load records."""
import argparse
from pathlib import Path
import check

if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent)
    parser.add_argument('--streams', type=Path,
                        default=Path(__file__).resolve().parents[1]/'v1.18'/'streams.csv')
    args = parser.parse_args()
    for name in ('run1', 'run2', 'run3', 'run4', 'run5', 'run6'):
        check.main(args.dir/name, args.streams)
