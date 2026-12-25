"""Small-scene ByteTrack variant. Two-stage IoU matching, Kalman box motion, no re-ID."""
from functools import lru_cache

import numpy as np


def image_rotation(previous, current, width, height, focal, pitch):
    """Rotational homography between frames, with ENU-from-FLU body attitudes."""
    c, s = np.cos(pitch), np.sin(pitch)
    mount = np.array([[0., -s, c], [-1., 0., 0.], [0., -c, -s]])
    k = np.array([[focal, 0., (width-1)/2], [0., focal, (height-1)/2], [0., 0., 1.]])
    return k @ mount.T @ current.T @ previous @ mount @ np.linalg.inv(k)


def overlap(a, b):
    area = lambda q: max(0, q[2]-q[0])*max(0, q[3]-q[1])
    inter = area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])
    return inter / max(1., area(a)+area(b)-inter)


class Track:
    def __init__(self, ident, box, t):
        self.id, self.last, self.time, self.hits = ident, t, t, 1
        self.x = np.array([*box, 0., 0., 0., 0.], dtype=float)
        self.p = np.diag([16.]*4+[6400.]*4)

    @property
    def box(self):
        # A shrinking silhouette at occlusion can invert extrapolated corners.
        x0, y0, x1, y1 = map(int, self.x[:4].round())
        return x0, y0, max(x0+1, x1), max(y0+1, y1)

    def predict(self, t, homography=None):
        dt, self.time = t-self.time, t
        f = np.eye(8)
        f[:4, 4:] = dt*np.eye(4)
        self.x = f@self.x
        self.p = f@self.p@f.T + np.diag([9.]*4+[400.]*4)*dt
        if homography is not None:
            # Translate the box by the projected center displacement. The Kalman
            # velocity models residual image motion, independent of this shift.
            center = (self.x[:2]+self.x[2:4])/2.
            ray = homography @ np.array([*center, 1.])
            if np.isfinite(ray).all() and ray[2] > .25:
                delta = ray[:2]/ray[2] - center
                self.x[:2] += delta
                self.x[2:4] += delta

    def correct(self, box, t):
        gain = self.p[:, :4] @ np.linalg.inv(self.p[:4, :4]+np.eye(4)*9)
        self.x += gain@(box-self.x[:4])
        self.p -= gain@self.p[:4]
        self.last = t
        self.hits += 1


def assign(tracks, boxes, threshold):
    """Exact maximum summed overlap on a bounded scene of at most eight detections."""
    scores = [[overlap(track.box, b) for b in boxes] for track in tracks]

    @lru_cache(None)
    def solve(i, used):
        if i == len(tracks):
            return 0., ()
        best = solve(i+1, used)
        for j, score in enumerate(scores[i]):
            if score >= threshold and not used & (1 << j):
                total, pairs = solve(i+1, used | (1 << j))
                if score+total > best[0]:
                    best = score+total, ((i, j),)+pairs
        return best
    return solve(0, 0)[1]


class ByteTracker:
    def __init__(self, ttl=.7, high=.35):
        self.ttl, self.high = ttl, high
        self.tracks, self.serial, self.now = [], 0, -1.

    def update(self, detections, t, homography=None):
        if t <= self.now:
            return []
        self.now = t
        self.tracks = [k for k in self.tracks if t-k.last <= self.ttl]
        for k in self.tracks:
            k.predict(t, homography)
        candidates = sorted(detections, key=lambda x: -x[1])[:8]
        new = []
        for strong in [True, False]:
            boxes = [b for b, c in candidates if c >= .1 and (c >= self.high) == strong]
            vacant = [k for k in self.tracks if k.last < t and (strong or k.hits >= 2)]
            pairs = assign(vacant, boxes, .15 if strong else .35)
            for i, j in pairs:
                vacant[i].correct(boxes[j], t)
            if strong:
                used = {j for _, j in pairs}
                new = [b for j, b in enumerate(boxes) if j not in used]
        for box in new:
            if len(self.tracks) >= 16:
                break
            self.serial += 1
            self.tracks.append(Track(self.serial, box, t))
        return [k for k in self.tracks if k.hits >= 2]


def optical_point(depth, box, focal, torso=.5):
    """Median axial depth in a small torso patch, backproject into optical XYZ."""
    x0, y0, x1, y1 = box
    h, w = depth.shape
    x, y = round((x0+x1)/2), round(y0+(y1-y0)*torso)
    if not (0 <= x < w and 0 <= y < h):
        return None
    r = max(2, min(8, (x1-x0)//6))
    roi = depth[max(y-r, 0):y+r+1, max(x-r, 0):x+r+1]
    good = roi[np.isfinite(roi) & (roi > .25) & (roi < 15.)]
    if good.size < max(5, roi.size*.35):
        return None
    z = float(np.median(good))
    return ((x-(w-1)/2)*z/focal, (y-(h-1)/2)*z/focal, z)
