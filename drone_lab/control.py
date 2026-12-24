"""Cascaded position/attitude PD and rotor allocation for the simulated CF2X."""
from collections import deque
from math import atan2, cos, sin, sqrt

import numpy as np

MASS = 0.027
G = 9.81
INERTIA = np.array([1.4e-5, 1.4e-5, 2.17e-5])
ARM = 0.02807  # horizontal projection on each body axis [m]
DRAG = 0.02512658  # reaction torque per unit thrust [m]
KF = 3.16e-10 * (60 / (2 * np.pi)) ** 2  # N/(rad/s)^2
MAX_THRUST = 0.149
DT = 0.01
ROTORS = ['fl', 'rl', 'rr', 'fr']
MIX = np.array([
    [1, 1, 1, 1],
    [ARM, ARM, -ARM, -ARM],
    [-ARM, ARM, ARM, -ARM],
    [DRAG, -DRAG, DRAG, -DRAG],
])
ALLOCATE = np.linalg.inv(MIX)


def rotation(q):
    """Body to world, quaternion order wxyz."""
    w, x, y, z = q
    return np.array([
        [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)],
    ])


def euler(r):
    return np.array([atan2(r[2, 1], r[2, 2]),
                     atan2(-r[2, 0], sqrt(r[2, 1]**2 + r[2, 2]**2)),
                     atan2(r[1, 0], r[0, 0])])


class Pilot:
    def __init__(self, height=2.6, tracking=True):
        self.height = height
        self.tracking = tracking
        self.observed_at = None
        self.bearing = 0.
        self.yaw_ref = 0.
        self.following = False
        self.previous = None
        self.command = None
        self.headings = deque(maxlen=100)

    def observe(self, t, bearing, visible):
        if self.observed_at is None or t >= self.observed_at:
            self.observed_at = t
            self.bearing = float(bearing) if visible and np.isfinite(bearing) else None

    def step(self, t, position, quat, velocity, rates):
        # A repeated state (e.g. lost motor packet) must not advance the controller.
        if self.previous == t:
            return self.command
        if self.previous is not None and t < self.previous:
            self.__init__(self.height, self.tracking)
        self.previous = t
        r = rotation(quat)
        roll, pitch, yaw = euler(r)
        self.headings.append((t, yaw))
        visible = (self.tracking and self.observed_at is not None and
                   0 <= t - self.observed_at < 0.8 and self.bearing is not None
                   and position[2] > self.height * .85)
        if visible:
            # Positive image x is right. Positive ROS yaw is left.
            # Compensate for inference delay using yaw at exposure, not at delivery.
            _, then = min(self.headings, key=lambda pair: abs(pair[0]-self.observed_at))
            delta = then - self.bearing - yaw
            self.yaw_ref = yaw + np.clip(atan2(sin(delta), cos(delta)), -.10, .10)
        elif self.following:
            self.yaw_ref = yaw
        self.following = visible

        target = np.array([0., 0., min(self.height, .026 + .85 * t)])
        accel = [3., 3., 9.] * (target - position) - [2.8, 2.8, 5.] * velocity
        ax, ay, az = accel
        desired = np.array([(sin(yaw)*ax - cos(yaw)*ay) / G,
                            (cos(yaw)*ax + sin(yaw)*ay) / G])
        tilt_error = np.clip(desired, -.24, .24) - [roll, pitch]
        yaw_error = atan2(sin(self.yaw_ref-yaw), cos(self.yaw_ref-yaw))
        error = np.array([*tilt_error, yaw_error])
        torque = INERTIA * ([400., 400., 144.] * error - [34., 34., 19.] * rates)
        thrust = MASS * (G + az) / max(.7, r[2, 2])
        forces = ALLOCATE @ np.array([thrust, *torque])
        self.command = np.sqrt(np.clip(forces, 0., MAX_THRUST) / KF)
        return self.command
