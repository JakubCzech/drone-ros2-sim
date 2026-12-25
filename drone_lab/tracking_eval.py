"""Offline evaluation on identical rendered YOLOX detections, without flight commands."""
import argparse
import json
from math import cos, sin, tau
from pathlib import Path

import mujoco as mj
import numpy as np

from .association import ByteTracker, overlap
from .experiment import write_csv
from .scene import Camera, FOCAL, H, W
from .vision import YoloX


def label(camera):
    """Use a separate segmentation pass solely to score the visible synthetic actor."""
    renderer, model = camera.renderer, camera.model
    renderer.enable_segmentation_rendering()
    try:
        segmentation = renderer.render()
    finally:
        renderer.disable_segmentation_rendering()
    root = model.body('walker').id
    geoms = np.flatnonzero(model.body_rootid[model.geom_bodyid] == root)
    y, x = np.where((segmentation[:, :, 1] == mj.mjtObj.mjOBJ_GEOM)
                    & np.isin(segmentation[:, :, 0], geoms))
    if len(x) < 70:
        return None
    return list(map(int, (x.min(), y.min(), x.max(), y.max())))


def record(out):
    camera = Camera()
    detector = YoloX()
    try:
        clips = {}
        for case in ('steady', 'yaw', 'gap'):
            clip = []
            for frame in range(45):
                t = frame/10.
                yaw = 0. if case == 'steady' else (
                    .125*sin(tau*.85*t)+.04*sin(tau*1.9*t))
                q = [cos(yaw/2), 0., 0., sin(yaw/2)]
                hidden = case == 'gap' and 18 <= frame < 23
                rgb = camera.image(5.2+t, [0., 0., 2.6], q, hidden)
                boxes = detector.detect(rgb)
                clip.append(dict(t=t, yaw=yaw, boxes=boxes, truth=label(camera)))
            clips[case] = clip
            print(case, 'frames with labels', sum(f['truth'] is not None for f in clip),
                  'frames with detections', sum(bool(f['boxes']) for f in clip), flush=True)
        (out/'detections.json').write_text(json.dumps(clips, allow_nan=False, indent=1)+'\n')
        return clips
    finally:
        camera.close()


def sample_needed(tracker, t):
    """Allow one missed inference on an established, slowly moving single track."""
    if len(tracker.tracks) != 1:
        return True
    k = tracker.tracks[0]
    residual = np.linalg.norm((k.x[4:6]+k.x[6:])/2)
    width = k.box[2]-k.box[0]
    return (k.hits < 4 or k.last != tracker.now or t-k.last >= .18
            or residual*(t-k.last) > .25*width)


def assess(clip, policy):
    from .association import image_rotation
    from .control import rotation
    from .follow import PITCH
    tracker = ByteTracker(ttl=.9)
    rng = np.random.default_rng(42)
    previous = last_id = None
    visible = calls = matched = held = changes = measured = ghosts = 0
    for i, frame in enumerate(clip):
        t = frame['t']
        yaw = clip[max(0, i-1)]['yaw'] if policy == 'late' else frame['yaw']
        if policy in ('noisy', 'late', 'adaptive'):
            yaw += rng.normal(0., .006)
        attitude = rotation([cos(yaw/2), 0., 0., sin(yaw/2)])
        transform = None
        if previous is not None and policy != 'baseline':
            transform = image_rotation(previous, attitude, W, H, FOCAL, PITCH)
        previous = attitude
        process = policy != 'adaptive' or sample_needed(tracker, t)
        calls += int(process)
        tracks = tracker.update(frame['boxes'] if process else [], t, transform)
        # Truth enters scoring only after the tracker has returned its tracks.
        truth = frame['truth']
        if truth is None:
            ghosts += int(any(k.last == t for k in tracks))
            continue
        visible += 1
        hits = [k for k in tracks if overlap(k.box, truth) >= .5]
        held += int(any(k.id == 1 for k in hits))
        measured += int(any(k.id == 1 and k.last == t for k in hits))
        live = [k for k in hits if k.last == t]
        if live:
            best = max(live, key=lambda k: overlap(k.box, truth))
            changes += int(last_id is not None and best.id != last_id)
            last_id = best.id
            matched += 1
    return dict(policy=policy, frames=len(clip), visible=visible, calls=calls,
                measured_any=matched, id_changes=changes, id1_including_predictions=held,
                id1_measured=measured, false_visible=ghosts)


def evaluate(clips):
    return [dict(clip=name, **assess(clip, policy))
            for name, clip in clips.items()
            for policy in ('baseline', 'ideal', 'noisy', 'late', 'adaptive')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/tracking'))
    parser.add_argument('--detections', type=Path, help='Re-score frozen detections without inference')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    clips = json.loads(args.detections.read_text()) if args.detections else record(args.out)
    rows = evaluate(clips)
    write_csv(args.out/'tracking.csv', rows)
    print((args.out/'tracking.csv').read_text())


if __name__ == '__main__':
    main()
