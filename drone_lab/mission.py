"""A single, bounded SITL sortie. Positions in local ENU, times in seconds."""
from math import dist, hypot, isfinite


class Mission:
    def __init__(self, dwell=12.):
        if not 2 <= dwell <= 60:
            raise ValueError('dwell must be in [2,60]')
        self.dwell = dwell
        self.state = 'WAIT'
        self.since = 0.
        self.home = self.goal = None

    def change(self, state, t):
        self.state, self.since = state, t

    def step(self, t, xyz, healthy, armed, offboard, waypoint=None):
        """Return (setpoint, request). Caller rate limits repeated requests."""
        healthy = healthy and all(map(isfinite, xyz))
        elapsed = t - self.since
        if self.state == 'WAIT':
            if armed or not healthy:
                return None, None
            self.home = self.goal = tuple(xyz)
            self.change('PRIME', t)
            return self.goal, None
        if self.state in ('DONE', 'ABORT'):
            return None, None
        active = self.state in ('ASCEND', 'HOVER', 'RETURN')
        if active and not armed:
            self.change('ABORT', t)
            return None, None
        if self.state == 'LAND':
            if not armed:
                self.change('DONE', t)
                return None, None
            return None, 'land'
        x, y, z = self.home
        if (not healthy or hypot(xyz[0]-x, xyz[1]-y) > 5.5 or
                not -.6 <= xyz[2]-z <= 4.5 or (active and not offboard)
                or elapsed > (self.dwell + 5 if self.state == 'HOVER' else 30)):
            self.change('ABORT', t)
            return None, 'land' if armed else None
        above = (x, y, z+2.6)
        if self.state == 'PRIME':
            if elapsed < 2:
                return self.goal, None
            if not offboard:
                return self.goal, 'offboard'
            if not armed:
                return self.goal, 'arm'
            self.change('ASCEND', t)
            self.goal = above
        elif self.state == 'ASCEND' and dist(above, xyz) < .22:
            self.change('HOVER', t)
        elif self.state == 'HOVER':
            if elapsed >= self.dwell:
                self.change('RETURN', t)
                self.goal = above
            elif waypoint is not None:
                if (all(map(isfinite, waypoint)) and dist(waypoint, xyz) <= 1.25
                        and hypot(waypoint[0]-x, waypoint[1]-y) <= 4.5
                        and 1.6 <= waypoint[2]-z <= 3.8):
                    self.goal = tuple(waypoint)
        elif self.state == 'RETURN' and dist(above, xyz) < .28:
            self.change('LAND', t)
            return None, 'land'
        return self.goal, None
