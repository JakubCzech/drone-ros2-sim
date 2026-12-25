"""Compare YOLOX on identical rendered images. Report missing devices explicitly."""
import json
from time import perf_counter

import numpy as np

from .scene import Camera
from .vision import YoloX


def main():
    camera = Camera()
    try:
        frames = [camera.image(t, [0., 0., 2.6], [1., 0., 0., 0.]).copy()
                  for t in np.linspace(5., 9., 12)]
    finally:
        camera.close()
    report = {}
    for gpu, name in [(False, 'cpu'), (True, 'cuda')]:
        try:
            net = YoloX(cuda=gpu)
        except RuntimeError as err:
            if not gpu:
                raise
            report[name] = dict(available=False, reason=str(err))
            continue
        net(frames[0])
        times, count = [], 0
        for frame in frames:
            start = perf_counter()
            count += int(net(frame) is not None)
            times.append(1000*(perf_counter()-start))
        report[name] = dict(available=True, frames=len(times), detections=count,
                            median_ms=float(np.median(times)), p95_ms=float(np.percentile(times, 95)))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
