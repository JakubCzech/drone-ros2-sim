"""Paired, deterministic MuJoCo trials, including real RGB rendering and sensor fusion."""
import argparse
import csv
from heapq import heappop, heappush
from pathlib import Path
import json

import numpy as np

from .cadence import CaptureSchedule, FEEDBACK_MODES, HeightRecovery
from .control import DT, Pilot
from .navigation import BARO_MODES, ESTIMATORS, Navigation
from .scenarios import EXPERIMENTS, NAMES, camera_off, wind
from .scene import Simulation, Camera, W, H, FOCAL
from .vision import vest, bearing, vertical_bearing

CONTROLLERS = ('pid', 'lqr', 'mpc')


def simulate(camera, controller, scenario, seed, duration, estimator, *,
             gains=(1., 1., 1.), force_n=.032, light=1., delay_ticks=10, noise=1., period=20,
             sampling='fixed', blackout=None, occlusion=None, notice_ticks=1, confirm_ticks=1,
             switch_tracker=None, record_guidance=False, result_transport=None,
             pilot_factory=None, schedule_factory=None):
    if notice_ticks < 1:
        raise ValueError('A notice can only affect a later simulation tick')
    pilot = (pilot_factory or Pilot)(controller=controller, follow_xy=True)
    if switch_tracker is not None:
        if estimator != 'ekf_guard' or switch_tracker.started:
            raise ValueError('Use a fresh switch tracker with ekf_guard')
        pilot.follower = switch_tracker
    schedule = (schedule_factory or CaptureSchedule)(period, sampling)
    gate = HeightRecovery(confirm_ticks)
    notices = {}
    s, nav = Simulation(), Navigation(estimator, seed)
    nav.sensors.noise = noise
    pilot.regulator.set_scales(gains)
    queue, rows = [], []
    for tick in range(round(duration/DT)):
        t, d = s.time, s.data
        xyz = d.qpos[:3]
        offline = (camera_off(scenario, t) if blackout is None else blackout[0] <= t < blackout[1])
        if tick in notices:
            schedule.height_recovered(notices.pop(tick))
        captured = schedule.capture(tick, not offline)
        if captured:
            hidden = occlusion is not None and occlusion[0] <= t < occlusion[1]
            rgb = camera.image(t, xyz, d.qpos[3:], hidden=hidden)
            if light != 1.:
                rgb = np.clip(rgb.astype(np.float32)*light, 0, 255).astype(np.uint8)
            box = vest(rgb)
            observation = ((bearing(box, W, FOCAL), True, vertical_bearing(box, H, FOCAL, 'vest'))
                           if box else (0., False, 0.))
            latency = delay_ticks(tick) if callable(delay_ticks) else delay_ticks
            # Offline transport fault. The camera still spent the exposure and
            # the scheduler receives no positive or negative result for it.
            if result_transport is not None:
                packets = result_transport(tick, latency, observation)
            else:
                packets = () if latency is None else ((latency, observation),)
            # Preserve callback order for equal arrival AND exposure times.
            # Comparing the angle tuples here would sort negative results first.
            for sequence, (delay, payload) in enumerate(packets):
                if not isinstance(delay, (int, np.integer)) or delay < 0:
                    raise ValueError('Delivery delay must be a nonnegative tick count')
                heappush(queue, (tick+int(delay), t, sequence, payload))
        stale = 0
        if result_transport is not None:
            received = []
        while queue and queue[0][0] <= tick:
            _, stamp, _, angles = heappop(queue)
            if result_transport is not None:
                received.append((round(stamp/DT), angles[1]))
            # Capture precedes delivery, including at the exact decision deadline.
            schedule.observe(round(stamp/DT), angles[1])
            if pilot.observed_at is not None and stamp < pilot.observed_at:
                stale += 1
            pilot.observe(stamp, *angles)
        state = nav.read(s, scenario)
        if switch_tracker is not None:
            switch_tracker.record(t, captured, nav.backup, nav.monitor.alarm,
                                  pilot.bearing, pilot.vertical)
        motors = pilot.step(t, *state)
        if not np.isfinite(motors).all() or not np.isfinite(xyz).all():
            raise RuntimeError(f'Non-finite state at {t}s')
        # Ground truth is for evaluation and rendering only in EKF mode.
        actor = np.array([5., 3.1*np.sin(.42*t)])
        lateral = xyz[1]-actor[1]
        force = wind(scenario, t, force_n)
        rows.append(dict(time_s=t, x_m=xyz[0], y_m=xyz[1], z_m=xyz[2],
                         altitude_error_m=xyz[2]-pilot.height,
                         distance_error_m=np.linalg.norm(xyz[:2]-actor)-4.,
                         lateral_error_m=lateral, position_error_m=np.linalg.norm(xyz-state[0]),
                         speed_m_s=np.linalg.norm(d.qvel[:2]), force_n=force, mode=pilot.mode,
                         gps_fix=int(nav.sample.gps is not None), camera_on=int(not offline),
                         captured=int(captured), observed_at_s=pilot.observed_at,
                         height_ok=pilot.height_ok, visible=bool(pilot.following)))
        if result_transport is not None:
            rows[-1].update(received=received, stale_results=stale)
        if record_guidance:
            follow = pilot.follower
            rows[-1].update(command_xy=pilot.command_xy,
                            height_margin_m=float(state[0][2] - pilot.height*.85),
                            estimated_vz_mps=float(state[2][2]),
                            accepted_at_s=follow.last if follow.locked else None,
                            target_xy=follow.goal.copy() if follow.locked else None,
                            target_velocity=follow.velocity.copy() if follow.locked else None)
            if nav.monitor is not None:
                # After handover the IMU/GPS filter becomes the active filter.
                imu_gps = nav.backup if nav.backup is not None else nav.filter
                rows[-1].update(imu_margin_m=float(imu_gps.p[2] - pilot.height*.85),
                                imu_vz_mps=float(imu_gps.v[2]),
                                imu_sigma_m=float(np.sqrt(imu_gps.P[2, 2])))
        if sampling in FEEDBACK_MODES:
            rows[-1]['cadence_decision'] = schedule.decision
            recovered = gate.step(tick, pilot.mode, pilot.height_ok)
            if recovered and sampling == 'resume':
                notices[tick+notice_ticks] = tick
            rows[-1].update(height_recovered=recovered, resume_status=schedule.resume_status,
                            stale_results=stale, latency_ticks=latency if captured else None)
        ekf = nav.filter
        if ekf is not None:
            rows[-1].update(estimate_error_z_m=state[0][2]-xyz[2],
                            sigma_z_m=np.sqrt(ekf.P[2, 2]),
                            gps_innovation_z_m=ekf.gps_innovation_z,
                            gps_nis=ekf.gps_nis, gps_accepted=ekf.gps_accepted,
                            baro_m=nav.sample.baro, baro_innovation_m=ekf.baro_innovation,
                            baro_nis=ekf.baro_nis, baro_accepted=ekf.baro_accepted,
                            baro_bias_m=ekf.baro_bias if ekf.mode in BARO_MODES else None,
                            rejected_total=ekf.rejected)
            if nav.monitor is not None:
                rows[-1].update(baro_alarm=nav.monitor.alarm, step_score=nav.monitor.score,
                                step_estimate_m=nav.monitor.shift_m)
        s.advance(motors, force)
    return rows


def metrics(rows):
    test = [r for r in rows if r['time_s'] >= 5.]
    def rms(key):
        return float(np.sqrt(np.mean([r[key]**2 for r in test])))
    return dict(alt_rmse=rms('altitude_error_m'), range_rmse=rms('distance_error_m'),
                lateral_rmse=rms('lateral_error_m'), nav_rmse=rms('position_error_m'),
                peak_speed=max(r['speed_m_s'] for r in test),
                follow_fraction=sum(r['mode']=='FOLLOW' for r in test)/len(test))


def write_csv(path, rows, fields=None):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields or rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def suite(out, names=NAMES, duration=16., seed=42, estimator='ekf'):
    from .report import document
    out.mkdir(exist_ok=True, parents=True)
    results, traces = [], {}
    cam = Camera()
    try:
        for name in names:
            traces[name] = {}
            for algorithm in CONTROLLERS:
                rows = simulate(cam, algorithm, name, seed, duration, estimator)
                result = dict(scenario=name, controller=algorithm, seed=seed, estimator=estimator,
                              duration_s=duration, **metrics(rows))
                results.append(result)
                traces[name][algorithm] = rows[::5]
                write_csv(out / f'{name}-{algorithm}.csv', rows)
                print(f"{name:10s} {algorithm:3s} z={result['alt_rmse']:.3f} m "
                      f"range={result['range_rmse']:.3f} m follow={result['follow_fraction']:.1%}",
                      flush=True)
    finally:
        cam.close()
    write_csv(out/'summary.csv', results)
    (out/'summary.json').write_text(json.dumps(results, indent=2, allow_nan=False)+'\n')
    (out/'index.html').write_text(document(results, traces), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports'))
    parser.add_argument('--duration', type=float, default=16.)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--scenario', choices=[*EXPERIMENTS, 'all'], default='all')
    parser.add_argument('--estimator', choices=ESTIMATORS, default='ekf')
    args = parser.parse_args()
    if not np.isfinite(args.duration) or args.duration < 12. or args.seed < 0:
        parser.error('Choose at least 12 seconds and a non-negative seed')
    suite(args.out, NAMES if args.scenario == 'all' else [args.scenario],
          args.duration, args.seed, args.estimator)


if __name__ == '__main__':
    main()
