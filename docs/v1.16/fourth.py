"""Sensitivity to a late or missing fourth confirmation in the simulation."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from heapq import heappop, heappush
from itertools import product
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from drone_lab import research
from drone_lab.control import DT
from drone_lab.delivery_eval import END, TARGET
from drone_lab.experiment import simulate, write_csv
from drone_lab.jitter_eval import DISPUTE, FIRST
from drone_lab.latency_eval import CASES, HISTORIES, PERIOD, PRIOR, transport
from drone_lab.latency_schedule import BoundedReceipt, ReserveSchedule
from drone_lab.retraction import DeferredPilot
from drone_lab.retraction_eval import START, check_observation_ages, recovery_metrics

CASES_PAIR = ('first_two_lost', 'last_two_lost')
SCHEDULES = {'history': BoundedReceipt, 'reserve': ReserveSchedule}
SEED = 1916
PROBES = (4, 5, 19, 20, 36, None)


def delivery(history, case, fourth):
    deliver = transport(history, case)
    count = 0

    def send(stamp, latency, hit):
        nonlocal count
        if stamp > TARGET:
            count += 1
            if count == 4:
                return () if fourth is None else ((fourth, hit),)
        return deliver(stamp, latency, hit)

    return send


def replay(job):
    history, case, fourth, policy = job
    send = delivery(history, case, fourth)
    pilot = DeferredPilot(controller='pid', follow_xy=True)
    camera = SCHEDULES[policy](PERIOD)
    state = np.array([0., 0., 2.6]), np.array([1., 0., 0., 0.]), np.zeros(3), np.zeros(3)
    queue, shots = [], []
    returned = None
    for i in range(PRIOR[0], END):
        if camera.capture(i, True):
            shots.append(i)
            for delay, payload in send(i, 10, (0., True, 0.)):
                heappush(queue, (i+delay, i, payload))
        while queue and queue[0][0] == i:
            _, stamp, hit = heappop(queue)
            camera.observe(stamp, hit[1])
            pilot.observe(stamp/100, *hit)
        pilot.step(i/100, *state)
        if i == START and (pilot.mode != 'FOLLOW' or pilot.observed_at == 11.):
            raise ValueError('Invalid reference observation')
        if i == DISPUTE and (pilot.mode != 'HOLD' or pilot.following):
            raise ValueError('Retraction failed')
        if i > DISPUTE and returned is None and pilot.mode == 'FOLLOW':
            returned = i
        if returned is not None and pilot.mode != 'FOLLOW':
            raise ValueError('Interrupted recovery')
    if len(shots) != 12 or returned is None or returned > END-20:
        raise ValueError('Invalid budget or late recovery')
    return dict(history=history, case=case, fourth_ms=None if fourth is None else fourth*10,
                policy=policy, fourth_tick=shots[shots.index(FIRST)+3],
                static_ms=(returned-DISPUTE)*10)


def trial(job):
    history, case, fourth, policy = job
    config = dict(research.conditions(SEED), scenario='combined', delay_ticks=10)
    trace = simulate(research.worker_camera(), 'pid', duration=END*DT, estimator='ekf_guard',
                     period=PERIOD, gains=research.BASELINE_PID, record_guidance=True,
                     pilot_factory=DeferredPilot, schedule_factory=SCHEDULES[policy],
                     result_transport=delivery(history, case, fourth), **config)
    check_observation_ages(trace)
    row = replay(job)
    shots = [i for i, r in enumerate(trace) if r['captured'] and i >= FIRST]
    arrivals = [(i, s, v) for i, r in enumerate(trace) for s, v in r['received'] if s >= FIRST]
    planned = [(s+d, s, True) for s, d in zip(shots, (*CASES[case], fourth, 10, 10, 10),
                                              strict=True) if d is not None]
    if arrivals != sorted(planned) or row['fourth_tick'] != shots[3]:
        raise ValueError('Invalid packet delivery')
    return dict(seed=SEED, **row, **recovery_metrics(trace, START, DISPUTE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/latency'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--flights', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.flights:
        cases = product(('medium',), CASES_PAIR, PROBES, SCHEDULES)
        with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                                 initializer=research.init_worker) as pool:
            rows = list(pool.map(trial, cases))
        write_csv(args.out/'fourth_flights.csv', rows)
        if any(r['reaction_ms'] != 0 or r['withdrawn_ticks'] or r['frames'] != 44 or
               r['stable_tick'] is None or r['violation'] or r['gate_breaches'] for r in rows):
            raise RuntimeError('Safety or recovery failure')
    else:
        cases = product(HISTORIES, CASES_PAIR, (*range(4, 37), None), SCHEDULES)
        write_csv(args.out/'fourth.csv', [replay(job) for job in cases])


if __name__ == '__main__':
    main()
