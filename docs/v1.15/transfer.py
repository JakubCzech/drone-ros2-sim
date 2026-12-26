"""Test a balanced subset of the static delay and loss grid in closed loop."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from multiprocessing import get_context
from pathlib import Path

from drone_lab import research
from drone_lab.control import DT
from drone_lab.delivery_eval import ANCHOR, END, LATE, TARGET
from drone_lab.experiment import simulate, write_csv
from drone_lab.jitter_eval import DELAYS, DISPUTE, FIRST, SCHEDULES
from drone_lab.retraction import DeferredPilot
from drone_lab.retraction_eval import START, check_observation_ages, packets, recovery_metrics
from drone_lab.risk_eval import tick
from sensitivity import UNSEEN, replay

SEED = 1886


def grid():
    # Latin square. Each pair of delay levels occurs once for each pair of slots.
    for i, j in product(range(5), repeat=2):
        yield UNSEEN[i], UNSEEN[j], DELAYS[(i+j) % 5]
    for i, value in enumerate(UNSEEN):
        yield None, value, DELAYS[i]
        yield value, value, None
        yield None, value, None


def flight(job):
    first, second, third, policy = job
    delays = iter((first, second, third))

    def transport(stamp, latency, result):
        if stamp <= TARGET:
            return packets(-6, 'positive_first', 1, stamp, latency, result)
        delay = next(delays, latency)
        return () if delay is None else ((delay, result),)

    config = dict(research.conditions(SEED), scenario='combined', delay_ticks=10)
    return simulate(research.worker_camera(), 'pid', duration=END*DT, estimator='ekf_guard',
                    period=25, gains=research.BASELINE_PID, record_guidance=True,
                    pilot_factory=None if policy == 'immediate' else DeferredPilot,
                    schedule_factory=SCHEDULES[policy], result_transport=transport, **config)


def measure(job, trace):
    first, second, third, policy = job
    if len(trace) != END or tick(trace[START-1]['accepted_at_s']) != ANCHOR:
        raise ValueError('Missing reference measurement or incomplete trace')
    check_observation_ages(trace)
    shots = [i for i, r in enumerate(trace) if r['captured']]
    after = [s for s in shots if s > TARGET]
    if len(shots) != 44 or after[0] != FIRST or after[3:] != [1200, 1225, 1250, 1275]:
        raise ValueError('Unexpected schedule or budget')
    arrivals = [(i, s, v) for i, r in enumerate(trace) for s, v in r['received'] if s >= LATE]
    planned = [(START, TARGET, True), (DISPUTE, TARGET, False)]
    planned.extend((stamp+delay, stamp, True) for stamp, delay in zip(
        after, [first, second, third, 10, 10, 10, 10], strict=True) if delay is not None)
    if arrivals != sorted(planned):
        raise ValueError('Unexpected delivery, loss or missed detection')
    stats = recovery_metrics(trace, START, DISPUTE)
    static = replay(policy, first, second, third)
    return dict(seed=SEED, policy=policy, first_ms=first*10 if first else None,
                second_ms=second*10, third_ms=third*10 if third else None,
                third_capture_tick=after[2], static_ms=static, **stats)


def trial(job):
    return measure(job, flight(job))


def save(out, rows):
    if len(rows) != 160 or len({(r['first_ms'], r['second_ms'], r['third_ms'], r['policy'])
                               for r in rows}) != len(rows):
        raise ValueError('Missing or duplicate transfer trial')
    out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(out, rows)
    if any(r['reaction_ms'] != 0 or r['stable_tick'] is None or r['violation'] or r['gate_breaches']
           or (r['policy'] != 'immediate' and r['withdrawn_ticks']) for r in rows):
        raise RuntimeError('Safety or recovery failure. Inspect the report.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/jitter/transfer.csv'))
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        rows = list(pool.map(trial, [(*case, p) for case in grid() for p in SCHEDULES]))
    save(args.out, rows)


if __name__ == '__main__':
    main()
