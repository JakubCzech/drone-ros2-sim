"""Cascaded position/attitude PD and rotor allocation for the simulated CF2X."""
from collections import deque
from math import atan2, cos, sin, sqrt

import numpy as np

from .follow import Follower, brake_at_edge, fresh, limit, locate
from .regulators import Controller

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
    def __init__(self, height=2.6, tracking=True, follow_xy=False, distance=4., controller='pd'):
        self.regulator = Controller(controller, DT)
        self.height = height
        self.tracking = tracking
        self.observed_at = None
        self.bearing = 0.
        self.yaw_ref = 0.
        self.following = False
        self.previous = None
        self.command = None
        self.poses = deque(maxlen=100)
        self.follower = Follower(distance)
        self.follow_xy = follow_xy
        self.vertical = None
        self.processed_at = None
        self.mode = 'HOLD'

    def observe(self, t, bearing, visible, vertical=None):
        # The CF2X camera has one final result per exposure. A replay is
        # harmless. Conflicting reports invalidate that exposure in either
        # order, even if a third message repeats the original detection.
        if not np.isfinite(t) or t < 0 or (self.observed_at is not None and t < self.observed_at):
            return
        angle = float(bearing) if visible and np.isfinite(bearing) else None
        if angle is None:
            vertical = None
        if t == self.observed_at:
            if self.bearing != angle or self.vertical != vertical:
                self.bearing = self.vertical = None
        else:
            self.observed_at = t
            self.vertical = vertical
            self.bearing = angle

    def step(self, t, position, quat, velocity, rates):
        # A repeated state (e.g. lost motor packet) must not advance the controller.
        if self.previous == t:
            return self.command
        if self.previous is not None and t < self.previous:
            scales = self.regulator.scales
            self.__init__(self.height, self.tracking, self.follow_xy, self.follower.distance, self.regulator.name)
            self.regulator.set_scales(scales)
        self.previous = t
        r = rotation(quat)
        roll, pitch, yaw = euler(r)
        self.poses.append((t, yaw, position.copy(), r))
        self.height_ok = bool(position[2] > self.height * .85)
        visible = (self.tracking and self.observed_at is not None and
                   fresh(t, self.observed_at) and self.bearing is not None
                   and self.height_ok)
        if visible:
            # Positive image x is right. Positive ROS yaw is left.
            # Compensate for inference delay using yaw at exposure, not at delivery.
            captured, then, pos, attitude = min(
                self.poses, key=lambda pose: abs(pose[0]-self.observed_at))
            delta = then - self.bearing - yaw
            self.yaw_ref = yaw + np.clip(atan2(sin(delta), cos(delta)), -.10, .10)
        elif self.following:
            self.yaw_ref = yaw
        self.following = visible

        altitude = min(self.height, .026 + .85 * t)
        az = 9.*(altitude - position[2]) - 5.*velocity[2]
        xy, speed = position[:2], velocity[:2]
        follow = self.follower
        if self.follow_xy and visible and self.vertical is not None:
            if self.processed_at != self.observed_at:
                point = (locate(pos, attitude, self.bearing, self.vertical)
                         if abs(captured - self.observed_at) < .015 else None)
                follow.update(t, self.observed_at, point, xy, speed)
                self.processed_at = self.observed_at
        else:
            follow.stop(xy, speed)
        if self.regulator.name == 'pd':
            ax, ay = follow.acceleration(t, xy, speed)
        else:
            point, feed = follow.reference(t, xy, speed)
            if (self.mode == 'FOLLOW') != follow.locked:
                self.regulator.reset_xy()
            error = np.array([*(point - xy), altitude-position[2]])
            dv = np.array([*(feed - speed), -velocity[2]])
            acceleration = self.regulator.command(error, dv, follow.locked)
            lateral = acceleration[:2]
            if follow.locked:
                # A common velocity envelope reduces overshoot as the target turns.
                preview = .30
                bounded = limit(speed + preview*lateral, 1.65)
                lateral = (bounded - speed)/preview
            ax, ay = limit(lateral, 1.45 if follow.locked else 2.4)
            az = acceleration[2]
        if self.follow_xy:
            ax, ay = brake_at_edge(xy[0], speed[0], ax, ay, 1.45 if follow.locked else 2.4)
        self.command_xy = (ax, ay)  # Requested acceleration after the speed and lane limits.
        if follow.locked:
            dx, dy = follow.goal - xy
            delta = atan2(dy, dx) - yaw
            self.yaw_ref = yaw + np.clip(atan2(sin(delta), cos(delta)), -.10, .10)
        self.mode = ('FOLLOW' if follow.locked else 'ACQUIRE' if follow.last is not None
                     else 'YAW' if visible and not self.follow_xy else 'HOLD')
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
