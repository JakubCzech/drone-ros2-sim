"""Monocular target localization and horizontal guidance for the MJCF test lane."""
from math import cos, isfinite, sin, radians, sqrt, tan

import numpy as np

MOUNT = np.array([.021, 0., -.006])
PITCH = radians(15)
MARKER_Z = 1.16
NS_PER_SECOND = 1_000_000_000
TIMEOUT_NS = 800_000_000
TIMEOUT = TIMEOUT_NS / NS_PER_SECOND
MIN_DISTANCE, MAX_DISTANCE = 3.5, 5.
MIN_XY, MAX_XY = np.array([-1.5, -3.8]), np.array([2., 3.8])
LANE_RESERVE = .20  # m, allowance for pose error near the forward geofence
BRAKE = 1.2  # m/s², below the 1.45 m/s² tracking limit
RESPONSE = .25  # s, nominal attitude and braking response


def fresh(now, stamp):
    """The CF2X simulation clock starts at zero. Accept ages in [0, 800 ms).

    Round each absolute simulation stamp to ROS nanoseconds before subtraction.
    For example 11.60 - 10.80 in binary floating point is just below 0.8.
    """
    if not (isfinite(now) and isfinite(stamp) and 0. <= stamp <= now):
        return False
    return round(now*NS_PER_SECOND) - round(stamp*NS_PER_SECOND) < TIMEOUT_NS


def forward_limit(x):
    """Speed compatible with reaction travel plus stopping distance in the CF2X lane."""
    room = MAX_XY[0] - LANE_RESERVE - x
    if room <= 0.:
        return max(-.6, 1.8*room)
    lag = BRAKE*RESPONSE
    return sqrt(lag*lag + 2*BRAKE*room) - lag


def brake_at_edge(x, vx, ax, ay, budget):
    """Prioritize braking along +X while staying within the lateral acceleration budget."""
    upper = (forward_limit(x)-vx)/RESPONSE
    if ax <= upper:
        return ax, ay
    ax = max(-budget, upper)
    spare = sqrt(max(0., budget*budget - ax*ax))
    return ax, max(-spare, min(spare, ay))


def limit(vector, maximum):
    size = np.linalg.norm(vector)
    return vector if size <= maximum else vector * (maximum / size)


def innovation_limit(dt):
    return .85 + 1.65*dt


def locate(position, rotation, horizontal, vertical):
    """Intersect the RGB ray with the assumed torso plane using pose at exposure."""
    if not np.isfinite([horizontal, vertical]).all() or abs(horizontal) > .71 or abs(vertical) > .49:
        return None
    down = tan(vertical)
    ray = rotation @ np.array([cos(PITCH) - down*sin(PITCH), -tan(horizontal),
                               -sin(PITCH) - down*cos(PITCH)])
    origin = position + rotation @ MOUNT
    if ray[2] >= -.10 or origin[2] < MARKER_Z + .35:
        return None
    delta = ray[:2] * ((MARKER_Z - origin[2]) / ray[2])
    if not 1.8 < np.linalg.norm(delta) < 9.:
        return None
    return origin[:2] + delta


class Follower:
    """Track a single actor at an offset along world X, with a damped braking hold."""
    def __init__(self, distance):
        if not MIN_DISTANCE <= distance <= MAX_DISTANCE:
            raise ValueError(f'distance must be in [{MIN_DISTANCE}, {MAX_DISTANCE}] m')
        self.distance = distance
        self.hold = np.zeros(2)
        self.last = None
        self.estimate = None
        self.velocity = np.zeros(2)
        self.locked = False
        self.goal = None

    def stop(self, xy, speed):
        if self.locked:
            # Let the vehicle decelerate without pulling it back to the takeoff point.
            self.hold = np.clip(xy + .32 * speed, MIN_XY, MAX_XY)
        self.last = self.estimate = self.goal = None
        self.velocity[:] = 0.
        self.locked = False

    def update(self, now, stamp, point, xy, speed):
        if point is None or not fresh(now, stamp):
            self.stop(xy, speed)
            return
        if self.last is not None and stamp <= self.last:
            return
        if self.last is not None and not fresh(stamp, self.last):
            self.stop(xy, speed)
        if self.last is None:
            self.last, self.estimate = stamp, point.copy()
            return
        dt = stamp - self.last
        prediction = self.estimate + dt*self.velocity
        innovation = point - prediction
        if np.linalg.norm(innovation) > innovation_limit(dt):
            self.stop(xy, speed)
            return
        # Alpha-beta filter in world coordinates, not in the rotating image.
        self.estimate = prediction + .53*innovation
        self.velocity = limit(self.velocity + .115*innovation/max(.10, dt), 1.55)
        self.last, self.locked = stamp, True

    def reference(self, now, xy, speed):
        if self.last is not None and not fresh(now, self.last):
            self.stop(xy, speed)
        if not self.locked:
            return self.hold, np.zeros(2)
        self.goal = self.estimate + self.velocity * min(now - self.last, .45)
        reference = np.clip(self.goal - [self.distance, 0.], MIN_XY, MAX_XY)
        reference[0] = min(reference[0], MAX_XY[0] - LANE_RESERVE)
        # A clipped position must not carry a feed-forward speed through the edge.
        feed = self.velocity.copy()
        feed[0] = min(feed[0], forward_limit(reference[0]))
        return reference, feed

    def acceleration(self, now, xy, speed):
        reference, velocity = self.reference(now, xy, speed)
        if not self.locked:
            return 3.*(reference - xy) - 2.8*speed
        desired = limit(velocity + 1.25*(reference - xy), 1.65)
        # Slow down near the edges even when the target is moving farther away.
        desired = np.clip(desired, np.minimum(0., 1.8*(MIN_XY - xy)),
                          np.maximum(0., 1.8*(MAX_XY - xy)))
        return limit(2.6*(desired - speed), 1.45)
