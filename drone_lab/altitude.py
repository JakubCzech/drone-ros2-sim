"""Paired CF2X altitude experiment. All flights use synthetic camera observations."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from . import research
from .altitude_chart import comparison
from .experiment import metrics, simulate, write_csv
from .scenarios import BARO_CASES, WIND_CASES

MODES = ('ekf', 'ekf_imu', 'ekf_baro')
HOLDOUT = range(500, 527)


def diagnostics(trace):
    rows = [r for r in trace if r['time_s'] >= 5.]
    window = [r for r in rows if 6. <= r['time_s'] < 7.5]

    def rms_z(samples):
        return float(np.sqrt(np.mean([r['estimate_error_z_m']**2 for r in samples])))

    def coverage(samples):
        return float(np.mean([abs(r['estimate_error_z_m']) <= 2*r['sigma_z_m'] for r in samples]))

    closest = min(r['distance_error_m']+4. for r in trace)
    violation = bool(closest < 3. or any(not 1.8 < r['z_m'] < 3.4 for r in rows))
    return dict(**metrics(trace), min_distance=closest, violation=violation,
                estimate_z_rmse=rms_z(rows), coverage_2sigma=coverage(rows),
                window_z_rmse=rms_z(window), window_coverage=coverage(window),
                window_sigma_z_m=float(np.mean([r['sigma_z_m'] for r in window])),
                rejected_total=trace[-1]['rejected_total'])


def flight(job):
    seed, scenario, mode, out = job
    case = dict(research.conditions(seed), scenario=scenario)
    trace = simulate(research.worker_camera(), 'pid', duration=12., estimator=mode,
                     gains=research.BASELINE_PID, period=25, **case)
    if seed == 316 and scenario == 'combined':
        # Keep all GPS/barometer updates and the last tick before GPS reacquisition.
        write_csv(out/f'trace-{mode}.csv', [r for i, r in enumerate(trace) if i % 5 == 0 or i == 749])
    return dict(**case, estimator=mode, **diagnostics(trace))


def summarize(rows):
    trials = {(r['seed'], r['estimator']): r for r in rows}
    if (len(trials) != len(rows) or set(trials) != set(product(HOLDOUT, MODES))
            or any(r['scenario'] != 'combined' for r in rows)):
        raise ValueError('Expected one combined flight per holdout seed and estimator')
    for seed in HOLDOUT:
        if len({tuple(trials[seed, mode][k] for k in ('light', 'delay_ticks', 'force_n', 'noise'))
                for mode in MODES}) != 1:
            raise ValueError('Mismatched conditions')

    # Resample entire paired flights, never individual correlated 100 Hz samples.
    rng = np.random.default_rng(316)
    indices = rng.integers(len(HOLDOUT), size=(10000, len(HOLDOUT)))
    result = {}
    for mode in MODES:
        flights = [trials[s, mode] for s in HOLDOUT]
        stats = dict(flights=len(flights), violations=sum(r['violation'] for r in flights),
                     min_distance=float(min(r['min_distance'] for r in flights)),
                     rejected_total=sum(r['rejected_total'] for r in flights))
        for key in ('alt_rmse', 'range_rmse', 'follow_fraction', 'estimate_z_rmse',
                    'coverage_2sigma', 'window_z_rmse', 'window_coverage', 'window_sigma_z_m'):
            values = np.array([r[key] for r in flights])
            stats[key] = float(values.mean())
            if mode != 'ekf':
                delta = values - [trials[s, 'ekf'][key] for s in HOLDOUT]
                stats[key+'_delta'] = float(delta.mean())
                stats[key+'_delta_ci95'] = np.quantile(delta[indices].mean(axis=1), [.025, .975]).tolist()
                if key == 'alt_rmse':
                    stats['lower_alt_rmse'] = int((delta < 0.).sum())
        result[mode] = stats
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/altitude'))
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--stress-only', action='store_true', help='Run just the 48 fault trials')
    args = parser.parse_args()
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    batches = {}
    if not args.stress_only:
        batches['ablation'] = list(product([316], WIND_CASES, MODES, [out]))
        batches['holdout'] = list(product(HOLDOUT, ['combined'], MODES, [out]))
    stress = [('combined', 'ekf'), ('combined', 'ekf_baro')]
    stress.extend((scenario, 'ekf_baro') for scenario in BARO_CASES)
    batches['stress'] = [(s, case, mode, out) for s in range(600, 612) for case, mode in stress]
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for name, jobs in batches.items():
            rows = []
            for row in pool.map(flight, jobs):
                rows.append(row)
                if len(rows) % 9 == 0 or len(rows) == len(jobs):
                    print(f'{name} {len(rows)}/{len(jobs)}', flush=True)
                    write_csv(out/f'{name}.csv', rows)
            if name == 'ablation':
                (out/'comparison.svg').write_text(comparison(out), encoding='utf-8')
            if name == 'holdout':
                summary = summarize(rows)
                research.save(out/'summary.json', summary)
                for mode, values in summary.items():
                    print(mode, 'alt_rmse', values['alt_rmse'], 'violations', values['violations'])


if __name__ == '__main__':
    main()
