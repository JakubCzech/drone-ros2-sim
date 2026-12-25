"""Repeatable closed-loop RGB benchmark. Ground truth is used only for scoring."""
import argparse
from collections import deque
import json

import numpy as np

from .control import Pilot
from .scene import Camera, FOCAL, H, Simulation, W
from .vision import YoloX, bearing, vest, vertical_bearing


def benchmark(detector='vest', distance=4., duration=24., delay=.1, hz=10):
    pilot, simulation, cam = Pilot(follow_xy=True, distance=distance), Simulation(), Camera()
    scores, frames, detected = [], 0, 0
    queue = deque()
    try:
        detect = vest if detector == 'vest' else YoloX()
        for tick in range(round(100*duration)):
            t, d = simulation.time, simulation.data
            xyz, quat = d.qpos[:3], d.qpos[3:]
            if tick % round(100/hz) == 0:
                box = detect(cam.image(t, xyz, quat))
                if t >= 5:
                    frames += 1
                    detected += int(box is not None)
                angles = ((bearing(box, W, FOCAL), True,
                           vertical_bearing(box, H, FOCAL, detector)) if box else (0., False, 0.))
                queue.append((tick + round(delay*100), t, angles))
            while queue and queue[0][0] <= tick:
                _, stamp, angles = queue.popleft()
                pilot.observe(stamp, *angles)
            command = pilot.step(t, xyz, quat, d.qvel[:3], d.qvel[3:])
            if t >= 8.:
                # The actor's motion is defined in scene.walker. Score at physics time.
                truth = np.array([5., 3.1*np.sin(.42*t)])
                scores.append([np.linalg.norm(truth - xyz[:2]), xyz[1]-truth[1],
                               xyz[2]-pilot.height, pilot.mode == 'FOLLOW',
                               np.linalg.norm(d.qvel[:2])])
            simulation.advance(command, .032 if 6. <= t % 12 < 6.4 else 0.)
    finally:
        cam.close()
    ranges, lateral, altitude, lock, speed = np.asarray(scores).T
    return dict(detector=detector, duration_s=duration, delay_s=delay, rate_hz=hz,
                distance_m=distance, detections=detected, frames=frames,
                follow_fraction=round(float(lock.mean()), 3),
                range_mae_m=round(float(abs(ranges-distance).mean()), 3),
                min_range_m=round(float(ranges.min()), 3),
                max_range_m=round(float(ranges.max()), 3),
                lateral_mae_m=round(float(abs(lateral).mean()), 3),
                max_alt_error_m=round(float(abs(altitude).max()), 4),
                max_speed_m_s=round(float(speed.max()), 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--detector', choices=['vest', 'yolox'], default='vest')
    parser.add_argument('--distance', type=float, default=4.)
    parser.add_argument('--duration', type=float, default=24.)
    parser.add_argument('--delay', type=float, default=.1)
    parser.add_argument('--hz', type=int, choices=[1, 2, 4, 5, 10], default=10)
    args = parser.parse_args()
    if args.duration < 10 or args.delay < 0:
        parser.error('duration must be at least 10 s and delay nonnegative')
    print(json.dumps(benchmark(**vars(args)), indent=2))


if __name__ == '__main__':
    main()
