"""Simulated RGB only. Evaluate velocity memory after one accepted pose correction."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from statistics import mean

import numpy as np

from . import research
from .altitude import diagnostics
from .control import DT
from .experiment import simulate, write_csv
from .resume_eval import DURATION, jitter
from .switch_eval import paired_interval
from .switch_tracker import SwitchTracker

MODES = ('keep', 'zero', 'project', 'bounded')
PERIOD = 25
# Heuristic velocity budget over one nominal RGB period, not a bound on jerk.
MAX_CHANGE = 1.45 * PERIOD * DT
WINDOW = round(1. / DT)
SEEDS = range(1539, 1593)
SERIES = {
    'reference': [(s, 'baro_mid_up') for s in (1474, 1489, 1502)],
    'control': [(s, 'combined') for s in (1539, 1549, 1559)],
    'up': [(s, 'baro_mid_up') for s in SEEDS],
    'down': [(s, 'baro_mid_down') for s in SEEDS],
}


def adjust_velocity(velocity, shift, mode):
    if mode == 'keep':
        return velocity.copy()
    if mode == 'zero':
        return np.zeros_like(velocity)
    if mode not in ('project', 'bounded'):
        raise ValueError('Unknown velocity policy')
    norm = np.linalg.norm(shift)
    if norm < 1e-9 or not np.isfinite(norm):
        return velocity.copy()
    axis = shift / norm
    component = velocity @ axis
    if mode == 'bounded':
        component = np.clip(component, -MAX_CHANGE, MAX_CHANGE)
    return velocity - component*axis


class VelocityTracker(SwitchTracker):
    def __init__(self, mode):
        if mode not in MODES:
            raise ValueError(f'Choose one of {MODES}')
        super().__init__('on_reject')
        self.mode = mode
        self.correction = None

    def update(self, now, stamp, point, xy, speed):
        super().update(now, stamp, point, xy, speed)
        shift = self.events[-1]['shift']
        # All variants run the original innovation test and alpha-beta update first.
        if shift is None or not self.locked:
            return
        if self.correction is not None:
            raise RuntimeError('Repeated alignment at a single EKF handover')
        before = self.velocity
        self.velocity = adjust_velocity(before, shift, self.mode)
        self.correction = dict(correction_s=now, exposure_s=stamp, shift_x_m=shift[0],
                               shift_y_m=shift[1], before_vx=before[0], before_vy=before[1],
                               after_vx=self.velocity[0], after_vy=self.velocity[1])


def evaluate_window(trace, start):
    """Score the online estimate at control time, with truth used only after flight."""
    if start is None:
        return []
    index = round(start / DT)
    if index <= 0 or index >= len(trace) or not np.isclose(trace[index]['time_s'], start):
        raise ValueError('Correction must be on a recorded tick after takeoff')
    samples = []
    for i in range(index, min(len(trace), index+WINDOW)):
        r = trace[i]
        t = r['time_s']
        goal, velocity = r['target_xy'], r['target_velocity']
        command = np.asarray(r['command_xy'])
        change = np.linalg.norm(command-trace[i-1]['command_xy'])
        actor = np.array([5., 3.1*np.sin(.42*t)])
        motion = np.array([0., 3.1*.42*np.cos(.42*t)])
        samples.append(dict(time_s=t, mode=r['mode'], error_distance_m=r['distance_error_m'],
                            goal_error_m=np.linalg.norm(goal-actor) if goal is not None else None,
                            velocity_error_mps=np.linalg.norm(velocity-motion) if velocity is not None else None,
                            ax_mps2=command[0], ay_mps2=command[1], delta_a_mps2=change))
    return samples


def window_metrics(samples):
    complete = len(samples) == WINDOW
    def rms(key):
        values = [r[key] for r in samples if r[key] is not None]
        return float(np.sqrt(np.mean(np.square(values)))) if len(values) == WINDOW else None

    return dict(window_ticks=len(samples), locked_ticks=sum(s['mode']=='FOLLOW' for s in samples),
                goal_rmse_m=rms('goal_error_m'), velocity_rmse_mps=rms('velocity_error_mps'),
                window_range_rmse_m=rms('error_distance_m'),
                jump_mps2=samples[0]['delta_a_mps2'] if samples else None,
                command_rms_mps2=float(np.sqrt(mean(s['ax_mps2']**2 + s['ay_mps2']**2
                                                     for s in samples))) if complete else None)


def trial(seed, scenario, mode, out=None):
    tracker = VelocityTracker(mode)
    case = dict(research.conditions(seed), scenario=scenario, delay_ticks=jitter(seed).__getitem__)
    trace = simulate(research.worker_camera(), 'pid', duration=DURATION, estimator='ekf_guard',
                     gains=research.BASELINE_PID, period=PERIOD, blackout=(0., 0.), sampling='resume',
                     switch_tracker=tracker, record_guidance=True, **case)
    del case['delay_ticks']
    event = tracker.correction or dict.fromkeys(('correction_s', 'exposure_s', 'shift_x_m', 'shift_y_m',
                                                'before_vx', 'before_vy', 'after_vx', 'after_vy'))
    samples = evaluate_window(trace, event['correction_s'])
    if out is not None and samples:
        write_csv(out/f'{seed}-{mode}.csv', samples)
    return dict(**case, mode=mode, switch_s=tracker.switch, **event, **window_metrics(samples),
                frames=sum(r['captured'] for r in trace),
                rejections=sum(e['rejected'] for e in tracker.events),
                gate_breaches=sum(not r['height_ok'] and r['mode']=='FOLLOW' for r in trace),
                **diagnostics(trace))


def run_case(case, *, out=None, force=False):
    # Until a correction is accepted all modes are identical by construction.
    baseline = trial(*case, 'keep', out)
    rows = [baseline]
    if force or baseline['correction_s'] is not None:
        rows.extend(trial(*case, mode, out) for mode in MODES[1:])
    return rows


def run_series(pool, out, name):
    cases = SERIES[name]
    run = partial(run_case, out=out if name == 'reference' else None,
                  force=name in ('reference', 'control'))
    rows = []
    for i, group in enumerate(pool.map(run, cases), 1):
        rows.extend(group)
        if i % 9 == 0 or i == len(cases):
            write_csv(out/f'{name}.csv', rows)
            print(f'{name}: {i}/{len(cases)} seeds, {len(rows)} flights', flush=True)
    return rows


def summarize(rows, name):
    """Compare only actually flown pairs, retaining the full screening denominator."""
    table = {(r['seed'], r['scenario'], r['mode']): r for r in rows}
    cases = SERIES[name]
    base = [table.get((*case, 'keep')) for case in cases]
    if len(rows) != len(table) or any(r is None for r in base):
        raise ValueError('Duplicate flight or missing baseline')
    required = set()
    active = []
    for case, b in zip(cases, base):
        changed = b['correction_s'] is not None
        if changed:
            active.append(case)
        modes = MODES if changed or name in ('control', 'reference') else ('keep',)
        for mode in modes:
            key = (*case, mode)
            required.add(key)
            r = table.get(key)
            if r is None or any(r[k] != b[k] for k in (
                    'noise', 'light', 'force_n', 'switch_s', 'correction_s', 'exposure_s',
                    'shift_x_m', 'shift_y_m', 'before_vx', 'before_vy', 'window_ticks')):
                raise ValueError('Unmatched correction or missing flight')
            if not changed and any(r[k] != b[k] for k in b if k != 'mode'):
                raise ValueError('Trajectory changed without an intervention')
    if set(table) != required:
        raise ValueError('Unexpected flight')
    result = dict(flights=len(rows), screened=len(base), alarms=sum(r['switch_s'] is not None for r in base),
                  corrected=len(active), seeds=[s for s, _ in active],
                  min_distance=min(r['min_distance'] for r in rows),
                  violations=sum(int(r['violation']) for r in rows),
                  gate_breaches=sum(r['gate_breaches'] for r in rows), paired={})
    if not active:
        return result
    for mode in MODES:
        group = [table[(*case, mode)] for case in active]
        stats = dict(min_distance=min(r['min_distance'] for r in group),
                     rejections=sum(r['rejections'] for r in group),
                     full_lock=sum(r['locked_ticks'] == WINDOW for r in group))
        for key in ('velocity_rmse_mps', 'goal_rmse_m', 'jump_mps2', 'command_rms_mps2',
                    'window_range_rmse_m', 'range_rmse', 'alt_rmse', 'follow_fraction'):
            pairs = [(r[key], table[(*case, 'keep')][key]) for r, case in zip(group, active)]
            values = [(a, b) for a, b in pairs if a is not None and b is not None]
            diffs = [a-b for a, b in values]
            stats[key] = dict(n=len(diffs), mean=mean(a for a, _ in values) if values else None)
            if mode != 'keep':
                stats[key].update(delta=mean(diffs) if diffs else None,
                                  lower=sum(int(d < 0) for d in diffs),
                                  higher=sum(int(d > 0) for d in diffs))
                if name in ('up', 'down'):
                    stats[key]['interval95'] = paired_interval(diffs)
        result['paired'][mode] = stats
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--out', type=Path, default=Path('reports/velocity'))
    parser.add_argument('--series', choices=SERIES)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.jobs, mp_context=get_context('spawn'),
                             initializer=research.init_worker) as pool:
        for name in SERIES:
            if not args.series or name == args.series:
                rows = run_series(pool, args.out, name)
                research.save(args.out/f'{name}.json', summarize(rows, name))
