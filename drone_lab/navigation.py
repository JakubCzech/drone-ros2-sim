"""Error-state EKF. ENU world, FLU body, right quaternion perturbations (wxyz)."""
from dataclasses import dataclass

import numpy as np

from .control import DT, G, rotation
from .scenarios import gps_off, noisy


def skew(v):
    x, y, z = v
    return np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])


def product(a, b):
    s, x, y, z = a
    return np.array([[s, -x, -y, -z], [x, s, -z, y],
                     [y, z, s, -x], [z, -y, x, s]]) @ b


def increment(q, angle):
    half = .5*np.linalg.norm(angle)
    dq = np.array([np.cos(half), *(.5*np.sinc(half/np.pi)*angle)])
    out = product(q, dq)
    return out / np.linalg.norm(out)


@dataclass
class Sample:
    gyro: np.ndarray
    accel: np.ndarray
    orientation: np.ndarray
    gps: np.ndarray | None
    scale: float


GPS_STD = np.array([.055, .055, .09])
ACC_STD, GYRO_STD, ANGLE_STD = .12, .005, .006


class Sensors:
    def __init__(self, seed=42):
        self.noise = 1.
        self.rng = np.random.default_rng(seed)

    def read(self, sim, scenario):
        d, now = sim.data, sim.time
        scale = self.noise*(3. if noisy(scenario, now) else 1.)
        # Always draw the same samples, including during GPS outages.
        g, a, angle, gps = self.rng.standard_normal((4, 3))*scale
        return Sample(
            d.sensor('gyro').data + GYRO_STD*g,
            d.sensor('accel').data + ACC_STD*a + np.array([.012, -.018, .025]),
            increment(d.qpos[3:], ANGLE_STD*angle),
            d.qpos[:3] + GPS_STD*gps if sim.tick % 10 == 0 and not gps_off(scenario, now) else None,
            scale)


class ErrorStateEKF:
    """Nominal position, velocity, quaternion, accelerometer bias. 12-D error."""
    def __init__(self):
        self.p = np.array([0., 0., .026])
        self.v = np.zeros(3)
        self.q = np.array([1., 0., 0., 0.])
        self.bias = np.zeros(3)
        self.P = np.diag(np.repeat([.02, .03, .01, .04], 3)**2)
        self.rejected = 0

    def predict(self, sample):
        body = sample.accel - self.bias
        r = rotation(self.q)
        acc = r @ body - [0., 0., G]
        self.p += DT*self.v + (.5*DT**2)*acc
        self.v += DT*acc
        self.q = increment(self.q, sample.gyro*DT)
        # Discrete Jacobian of the nonlinear body-to-world prediction.
        f = np.eye(12)
        f[:3, 3:6] = DT*np.eye(3)
        f[3:6, 6:9] = -DT*r@skew(body)
        f[3:6, 9:] = -DT*r
        f[:3, 6:] = .5*DT*f[3:6, 6:]
        f[6:9, 6:9] -= DT*skew(sample.gyro)
        sigma = np.repeat([1e-5, .003*sample.scale, .00025*sample.scale, .00008], 3)
        self.P = f @ self.P @ f.T + np.diag(sigma**2)

    def correct(self, residual, start, variance):
        h = np.eye(12)[start:start+3]
        noise = np.diag(np.broadcast_to(variance, 3))
        s = h @ self.P @ h.T + noise
        if not np.isfinite(residual).all() or residual @ np.linalg.solve(s, residual) > 25.:
            self.rejected += 1
            return
        k = np.linalg.solve(s, h @ self.P).T
        delta = k @ residual
        self.p += delta[:3]
        self.v += delta[3:6]
        self.q = increment(self.q, delta[6:9])
        self.bias += delta[9:]
        j = np.eye(12) - k @ h
        posterior = j @ self.P @ j.T + k @ noise @ k.T
        reset = np.eye(12)
        reset[6:9, 6:9] -= .5*skew(delta[6:9])
        self.P = reset @ posterior @ reset.T
        self.P = .5*(self.P + self.P.T)

    def step(self, sample, tick):
        if tick:
            self.predict(sample)
        dq = product(self.q * [1, -1, -1, -1], sample.orientation)
        self.correct((2. if dq[0] >= 0 else -2.) * dq[1:], 6, (ANGLE_STD*sample.scale)**2)
        if sample.gps is not None:
            self.correct(sample.gps-self.p, 0, (GPS_STD*sample.scale)**2)
        return self.p.copy(), self.q.copy(), self.v.copy(), sample.gyro.copy()


class Navigation:
    """One deterministic measurement and one filter step per simulation tick."""
    def __init__(self, estimator, seed):
        if estimator not in ('truth', 'ekf'):
            raise ValueError('estimator must be truth or ekf')
        self.estimator = estimator
        self.sensors, self.filter = Sensors(seed), ErrorStateEKF()
        self.tick = -1

    def read(self, sim, scenario):
        if self.tick != sim.tick:
            self.tick = sim.tick
            self.sample = self.sensors.read(sim, scenario)
            if self.estimator == 'ekf':
                self.state = self.filter.step(self.sample, self.tick)
            else:
                d = sim.data
                self.state = tuple(x.copy() for x in
                                   (d.qpos[:3], d.qpos[3:], d.qvel[:3], d.qvel[3:]))
        return self.state
