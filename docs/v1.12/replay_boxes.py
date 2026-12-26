"""Diagnose cross-environment differences in the frozen 1.12 burst flights."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

from drone_lab import experiment, expiry_eval, research


def replay(case):
    job = 'burst', case['seed'], case['scenario']
    reference = case['detections']
    local = []
    detect = experiment.vest

    def record(rgb):
        box = detect(rgb)
        local.append(list(box) if box else None)
        return box

    with patch.object(experiment, 'vest', record):
        rendered, samples, _ = expiry_eval.flight(job)
    ticks = [i for i, (_, captured) in enumerate(samples) if captured]
    if ticks != [t for t, _ in reference] or len(local) != len(ticks):
        raise ValueError('Capture schedule differs from the recorded flight')

    # Keep the navigation, dynamics and result delays of this machine.
    # Replace only the RGB detector outputs with the archived sequence.
    boxes = [box for _, box in reference]
    with patch.object(experiment, 'vest', side_effect=boxes):
        replayed, other, _ = expiry_eval.flight(job)
    if ticks != [i for i, (_, captured) in enumerate(other) if captured]:
        raise ValueError('Replay changed the exposure schedule')
    changed = [i for i, b in enumerate(local) if b != boxes[i]]
    first = changed[0] if changed else None
    # Intervene on just the first differing frame. All later detections
    # respond to the new trajectory in the local renderer.
    one, after = rendered, samples
    if changed:
        indices = iter(range(len(boxes)))

        def substitute_once(rgb):
            i = next(indices)
            return boxes[i] if i == first else detect(rgb)

        with patch.object(experiment, 'vest', substitute_once):
            one, after, _ = expiry_eval.flight(job)
        if ticks != [i for i, (_, captured) in enumerate(after) if captured]:
            raise ValueError('Single substitution changed the exposure schedule')
    return dict(seed=job[1], scenario=job[2], frames=len(ticks), different_boxes=len(changed),
                first_tick=ticks[first] if changed else None,
                local_box=local[first] if changed else None,
                recorded_box=boxes[first] if changed else None,
                local_min_m=rendered['min_distance'], recorded_min_m=case['min_distance'],
                first_only_min_m=one['min_distance'], replay_min_m=replayed['min_distance'],
                same_follow_trace=other == samples == after,
                replay_violation=one['violation'] or replayed['violation'],
                gate_breaches=one['gate_breaches'] + replayed['gate_breaches'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('reports/deadline/replay.csv'))
    args = parser.parse_args()
    cases = json.loads(Path(__file__).with_name('detections.json').read_text())
    research.init_worker()
    rows = [replay(case) for case in cases]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    experiment.write_csv(args.out, rows)


if __name__ == '__main__':
    main()
