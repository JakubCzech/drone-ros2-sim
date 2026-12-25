"""Paired CPU MuJoCo flights, rendered RGB observations and EKF navigation."""
import argparse
import csv
import atexit
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json
from multiprocessing import get_context
from pathlib import Path
from statistics import mean

from .experiment import CONTROLLERS, metrics, simulate, write_csv
from .scene import Camera

DEFAULT = (1., 1., 1.)
BASELINE_PID = (.85, .7, 1.2)  # fixed in v1.0.0, shared by the replay and its regression test
GRID = tuple(product((.85, 1., 1.2), (.7, 1.), (1., 1.2)))
TRAIN = (101, 102)
VALIDATION = (201, 202, 203, 204)
_camera = None


def init_worker():
    global _camera
    _camera = Camera()
    atexit.register(_camera.close)


def worker_camera():
    if _camera is None:
        raise RuntimeError('The flight worker needs init_worker()')
    return _camera


def conditions(seed):
    return dict(seed=seed, scenario='combined' if seed % 2 == 0 else 'wind',
                light=(.72, .9, 1., 1.15)[seed % 4],
                delay_ticks=(4, 12, 24)[seed % 3],
                force_n=(.016, .028, .04)[(seed//3) % 3],
                noise=(.8, 1., 1.4)[(seed//9) % 3])


def flight(job):
    controller, gains, seed = job
    case = conditions(seed)
    trace = simulate(worker_camera(), controller, duration=12., estimator='ekf',
                     gains=gains, period=25, **case)
    m = metrics(trace)
    closest = min(r['distance_error_m']+4 for r in trace)
    violation = bool(closest < 3 or any(not 1.8 < r['z_m'] < 3.4 for r in trace[500:]))
    score = (m['range_rmse'] + .4*m['lateral_rmse'] + 2*m['alt_rmse']
             + .6*(1-m['follow_fraction']) + 10*int(violation))
    return dict(controller=controller, kp=gains[0], ki=gains[1], kd=gains[2],
                **case, **m, min_distance=closest, violation=violation, score=score)


def run_batch(pool, jobs, out, run=flight):
    rows = []
    for i, row in enumerate(pool.map(run, jobs), 1):
        rows.append(row)
        if i % 12 == 0 or i == len(jobs):
            print(f'{out.name} {i}/{len(jobs)}', flush=True)
            write_csv(out, rows)
    return rows


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+'\n')


def tune(pool, out):
    rows = run_batch(pool, [('pid', g, s) for g in GRID for s in TRAIN], out/'train.csv')
    def key(r):
        return r['kp'], r['ki'], r['kd']
    def cost(g):
        return mean(r['score'] for r in rows if key(r) == g)
    winner = min(GRID, key=cost)
    trials = run_batch(pool, [('pid', g, s) for g in dict.fromkeys((winner, DEFAULT))
                               for s in VALIDATION], out/'validation.csv')
    def validation(g):
        return mean(r['score'] for r in trials if key(r) == g)
    accept = (validation(winner) < validation(DEFAULT) and
              not any(r['violation'] for r in trials if key(r) == winner))
    result = dict(candidate=winner, baseline_score=validation(DEFAULT),
                  candidate_score=validation(winner), accepted=accept,
                  selected=winner if accept else DEFAULT)
    save(out/'tuning.json', result)
    print(result, flush=True)
    return result['selected']


def campaign(pool, out, gains, count=72, first=300):
    jobs = [(name, gains if name == 'pid' else DEFAULT, seed)
            for seed in range(first, first+count) for name in CONTROLLERS]
    rows = run_batch(pool, jobs, out/'flights.csv')
    summary = summarize(out, count, first)
    if count == 2:
        from .regression import gate
        gate(rows)
    return summary


def summarize(out, count=72, first=300):
    # Rebuild from durable results, including the case of interrupted report generation.
    with (out/'flights.csv').open() as f:
        rows = list(csv.DictReader(f))
    expected = {(seed, name) for seed in range(first, first+count) for name in CONTROLLERS}
    if (len(rows) != len(expected)
            or {(int(r['seed']), r['controller']) for r in rows} != expected
            or any(r['violation'] not in ('True', 'False') for r in rows)):
        raise ValueError('Invalid or incomplete flight table')
    summary = []
    for name in CONTROLLERS:
        selected = [r for r in rows if r['controller'] == name]
        stats = {k: mean(float(r[k]) for r in selected)
                 for k in ('score', 'range_rmse', 'lateral_rmse', 'alt_rmse', 'follow_fraction')}
        summary.append(dict(controller=name, flights=len(selected),
                            violations=sum(r['violation'] == 'True' for r in selected), **stats))
    summary.sort(key=lambda r: (r['violations'], r['score']))
    save(out/'ranking.json', summary)
    from .ranking import build
    build(out)
    print(summary, flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['tune', 'full', 'smoke', 'report', 'replay', 'holdout'])
    parser.add_argument('--out', type=Path)
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 9))
    args = parser.parse_args()
    if args.out is None:
        args.out = Path('reports') / ('research' if args.mode in ('report', 'full') else args.mode)
    args.out.mkdir(exist_ok=True, parents=True)
    if args.mode == 'report':
        summarize(args.out)
        return
    if args.mode in ('replay', 'holdout', 'smoke') and (args.out/'tuning.json').exists():
        parser.error('Choose an output directory separate from tuning and full runs')
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=init_worker) as pool:
        if args.mode == 'smoke':
            campaign(pool, args.out, DEFAULT, 2)
        elif args.mode == 'replay':
            campaign(pool, args.out, BASELINE_PID)
        elif args.mode == 'holdout':
            campaign(pool, args.out, BASELINE_PID, count=27, first=400)
        else:
            gains = tune(pool, args.out)
            if args.mode == 'full':
                campaign(pool, args.out, gains)


if __name__ == '__main__':
    main()
