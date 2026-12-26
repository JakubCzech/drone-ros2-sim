"""Ablation after the main campaign. Keep v1.15's cap and use only mode feedback."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from multiprocessing import get_context
from pathlib import Path

from drone_lab import latency_eval as study
from drone_lab.latency_schedule import MAX_WAIT, ModeReserve


def trial(key):
    seed, history, case = key
    pilot = study.DeferredPilot(controller='pid', follow_xy=True)
    camera = ModeReserve(study.PERIOD, following=lambda: pilot.mode == 'FOLLOW')
    camera.fixed_limit = MAX_WAIT
    config = dict(study.research.conditions(seed), scenario='combined', delay_ticks=10)
    trace = study.simulate(study.research.worker_camera(), 'pid', duration=study.END*study.DT,
                           estimator='ekf_guard', period=study.PERIOD,
                           gains=study.research.BASELINE_PID, record_guidance=True,
                           pilot_factory=lambda **kwargs: pilot, schedule_factory=lambda *_: camera,
                           result_transport=study.transport(history, case), **config)
    result = study.measure((*key, 'mode'), trace, camera.limit, camera.sample)
    result['policy'] = 'fixed_mode'
    if result['limit_ms'] != 330:
        raise ValueError('Unexpected change of the fixed cap')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/latency/fixed_mode.csv'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=study.research.init_worker) as pool:
        cases = product(study.SEEDS, study.HISTORIES, study.CASES)
        rows = []
        for i, row in enumerate(pool.map(trial, cases), 1):
            rows.append(row)
            if i % 9 == 0:
                print(f'{i} flights', flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    study.write_csv(args.out, rows)
    if any(r['violation'] or r['gate_breaches'] or r['withdrawn_ticks'] or
           r['reaction_ms'] != 0 or r['stable_tick'] is None for r in rows):
        raise RuntimeError('Safety or recovery failure. Inspect the report.')


if __name__ == '__main__':
    main()
