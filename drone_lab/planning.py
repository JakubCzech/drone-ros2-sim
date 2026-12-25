"""Rolling local occupancy and bounded six-connected A* for the synthetic lane."""
from heapq import heappush, heappop
from itertools import product
from math import dist

import numpy as np

STEP = .25
LOW, HIGH = (-8, -12, 8), (9, 12, 14)
MIN_RANGE = 3.
DIRECTIONS = [(i, j, k) for i, j, k in product(range(-1, 2), repeat=3) if abs(i)+abs(j)+abs(k)==1]
MARGIN = np.array([v for v in product(range(-3, 4), repeat=3) if sum(x*x for x in v) <= 9])


def cell(p):
    return tuple(np.rint(np.asarray(p)/STEP).astype(int).tolist())


def metric(key):
    return tuple(i*STEP for i in key)


def inside(key):
    return all(a <= n <= b for a, n, b in zip(LOW, key, HIGH))


class Occupancy:
    """Inflate returns by 0.75 m and retain recent motion for 1.2 s."""
    def __init__(self):
        self.seen = {}
        self.updated = -10.

    def insert(self, points, t):
        if t < self.updated:
            return
        self.seen = {k: stamp for k, stamp in self.seen.items() if stamp >= t-1.2}
        if not len(points):
            return
        points = np.asarray(points)
        mask = ((points >= (np.array(LOW)-3)*STEP) & (points <= (np.array(HIGH)+3)*STEP)).all(1)
        for k in np.unique(np.rint(points[mask]/STEP).astype(int), axis=0):
            self.seen[tuple(k.tolist())] = t
        self.updated = t

    def blocked(self):
        if not self.seen:
            return set()
        keys = np.asarray(list(self.seen))[:, None, :] + MARGIN
        return set(map(tuple, keys.reshape(-1, 3).tolist()))

    def plan(self, start, end, now, actor=None):
        if not 0 <= now-self.updated <= .65 or not np.isfinite([start, end]).all():
            return []
        a, b = cell(start), cell(end)
        blocked = self.blocked()

        def allowed(key):
            return (inside(key) and key not in blocked and
                    (actor is None or dist(metric(key)[:2], actor[:2]) >= MIN_RANGE+.25))

        if not allowed(a) or not allowed(b):
            return []
        cost, parent, queue = {a: 0}, {a: None}, [(0, 0, a)]
        while queue:
            _, g, node = heappop(queue)
            if node == b:
                path = []
                while node is not None:
                    path.append(metric(node))
                    node = parent[node]
                return path[::-1]
            if cost[node] < g:
                continue
            for delta in DIRECTIONS:
                n = tuple(x+y for x, y in zip(node, delta))
                if g+1 >= cost.get(n, 1e6) or not allowed(n):
                    continue
                parent[n], cost[n] = node, g+1
                h = sum(abs(x-y) for x, y in zip(n, b))
                heappush(queue, (g+1+h, g+1, n))
        return []


def lookahead(path):
    """Stop at a turn. A direct chord across an occupied corner is unsafe."""
    if len(path) < 3:
        return path[-1]
    for i in range(2, min(4, len(path))):
        if dist(path[0], path[i]) < i*STEP:
            return path[i-1]
    return path[min(3, len(path)-1)]


def backproject(xyz, rotation, optical):
    x, y, z = optical
    c, s = np.cos(.262), np.sin(.262)
    return xyz + rotation @ np.array([.18+c*z-s*y, -x, .01-s*z-c*y])
