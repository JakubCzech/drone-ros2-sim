"""Error-state EKF. ENU world, FLU body, right quaternion perturbations (wxyz)."""
from dataclasses import dataclass

import numpy as np

from .baro_monitor import StepMonitor
from .control import DT, G, rotation
from .scenarios import baro_reading, gps_off, noisy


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
    baro: float | None = None


GPS_STD = np.array([.055, .055, .09])
ACC_STD, GYRO_STD, ANGLE_STD = .12, .005, .006
BARO_MODES = ('ekf_baro', 'ekf_guard')
ESTIMATORS = ('truth', 'ekf', 'ekf_imu', *BARO_MODES)
BARO_PERIOD = 5  # ticks
BARO_STD, BIAS_STD, BIAS_TAU = .08, .10, 30.  # metres, metres, seconds
BIAS_DECAY = np.exp(-DT/BIAS_TAU)
BIAS_STEP = BIAS_STD*np.sqrt(1.-BIAS_DECAY**2)


class Sensors:
    def __init__(self, seed=42, barometer=False):
        self.noise = 1.
        self.rng = np.random.default_rng(seed)
        self.baro_rng = None
        if barometer:
            # A separate stream keeps IMU and GPS noise paired across estimators.
            self.baro_rng = np.random.default_rng([seed, 1])
            self.baro_bias = self.baro_rng.normal(0., BIAS_STD)

    def read(self, sim, scenario):
        d, now = sim.data, sim.time
        scale = self.noise*(3. if noisy(scenario, now) else 1.)
        # Always draw the same samples, including during GPS outages.
        g, a, angle, gps = self.rng.standard_normal((4, 3))*scale
        baro = None
        if self.baro_rng is not None:
            if sim.tick:
                self.baro_bias = BIAS_DECAY*self.baro_bias + self.baro_rng.normal(0., BIAS_STEP)
            if sim.tick % BARO_PERIOD == 0:
                baro = d.qpos[2] + self.baro_bias + self.baro_rng.normal(0., BARO_STD*scale)
                baro = baro_reading(scenario, now, baro)
        return Sample(
            d.sensor('gyro').data + GYRO_STD*g,
            d.sensor('accel').data + ACC_STD*a + np.array([.012, -.018, .025]),
            increment(d.qpos[3:], ANGLE_STD*angle),
            d.qpos[:3] + GPS_STD*gps if sim.tick % 10 == 0 and not gps_off(scenario, now) else None,
            scale, baro)


class ErrorStateEKF:
    """12-D error with an optional 13th state for barometric height bias."""
    def __init__(self, mode='ekf'):
        if mode not in ESTIMATORS[1:]:
            raise ValueError(f'Unknown filter {mode}')
        self.mode = mode
        self.p = np.array([0., 0., .026])
        self.v = np.zeros(3)
        self.q = np.array([1., 0., 0., 0.])
        self.bias = np.zeros(3)
        std = np.repeat([.02, .03, .01, .04], 3)
        self.baro_bias = 0.
        if mode in BARO_MODES:
            std = np.append(std, BIAS_STD)
        self.monitor = StepMonitor(len(std)) if mode == 'ekf_guard' else None
        self.P = np.diag(std**2)
        self.identity = np.eye(len(std))
        self.rejected = 0

    def predict(self, sample):
        body = sample.accel - self.bias
        r = rotation(self.q)
        acc = r @ body - [0., 0., G]
        self.p += DT*self.v + (.5*DT**2)*acc
        self.v += DT*acc
        self.q = increment(self.q, sample.gyro*DT)
        # Discrete Jacobian of the nonlinear body-to-world prediction.
        f = self.identity.copy()
        f[:3, 3:6] = DT*np.eye(3)
        f[3:6, 6:9] = -DT*r@skew(body)
        f[3:6, 9:12] = -DT*r
        f[:3, 6:] = .5*DT*f[3:6, 6:]
        f[6:9, 6:9] -= DT*skew(sample.gyro)
        if self.mode == 'ekf_imu':
            # Sensor STDs are per sample. A single acceleration draw drives both p and v.
            dv = DT*ACC_STD*sample.scale
            sigma = np.repeat([.5*DT*dv, dv, DT*GYRO_STD*sample.scale, .00008], 3)
            process = np.diag(sigma**2)
            process[:3, 3:6] = process[3:6, :3] = .5*DT*dv**2*np.eye(3)
        else:
            sigma = np.repeat([1e-5, .003*sample.scale, .00025*sample.scale, .00008], 3)
            if self.mode in BARO_MODES:
                self.baro_bias *= BIAS_DECAY
                f[12, 12] = BIAS_DECAY
                sigma = np.append(sigma, BIAS_STEP)
            process = np.diag(sigma**2)
        self.P = f @ self.P @ f.T + process
        if self.monitor is not None:
            self.monitor.predict(f)

    def correct(self, residual, start, variance):
        return self._update(residual, self.identity[start:start+3], variance)

    def _update(self, residual, h, variance, *, pressure=False):
        noise = np.diag(np.broadcast_to(variance, len(residual)))
        s = h @ self.P @ h.T + noise
        nis = float(residual @ np.linalg.solve(s, residual)) if np.isfinite(residual).all() else np.inf
        if not np.isfinite(nis) or nis > 25.:
            self.rejected += 1
            if self.monitor is not None and pressure:
                if np.isfinite(nis):
                    self.monitor.observe(residual, h, s, None, None, pressure=True)
                else:
                    self.monitor.gap()
            return nis, False
        k = np.linalg.solve(s, h @ self.P).T
        delta = k @ residual
        self.p += delta[:3]
        self.v += delta[3:6]
        self.q = increment(self.q, delta[6:9])
        self.bias += delta[9:12]
        if self.mode in BARO_MODES:
            self.baro_bias += delta[12]
        j = self.identity - k @ h
        posterior = j @ self.P @ j.T + k @ noise @ k.T
        reset = self.identity.copy()
        reset[6:9, 6:9] -= .5*skew(delta[6:9])
        self.P = reset @ posterior @ reset.T
        self.P = .5*(self.P + self.P.T)
        if self.monitor is not None:
            self.monitor.observe(residual, h, s, k, reset, pressure=pressure)
        return nis, True

    def step(self, sample, tick):
        if tick:
            self.predict(sample)
        dq = product(self.q * [1, -1, -1, -1], sample.orientation)
        self.correct((2. if dq[0] >= 0 else -2.) * dq[1:], 6, (ANGLE_STD*sample.scale)**2)
        self.gps_innovation_z = self.gps_nis = self.gps_accepted = None
        self.baro_innovation = self.baro_nis = self.baro_accepted = None
        if sample.gps is not None:
            residual = sample.gps-self.p
            self.gps_innovation_z = residual[2]
            self.gps_nis, self.gps_accepted = self.correct(residual, 0, (GPS_STD*sample.scale)**2)
        if self.mode in BARO_MODES and sample.baro is not None:
            self.baro_innovation = sample.baro - (self.p[2] + self.baro_bias)
            h = self.identity[[2]] + self.identity[[12]]
            self.baro_nis, self.baro_accepted = self._update(
                np.array([self.baro_innovation]), h, (BARO_STD*sample.scale)**2, pressure=True)
        elif self.monitor is not None and tick % BARO_PERIOD == 0:
            self.monitor.gap()
        return self.p.copy(), self.q.copy(), self.v.copy(), sample.gyro.copy()


class Navigation:
    """One deterministic measurement and one filter step per simulation tick."""
    def __init__(self, estimator, seed):
        if estimator not in ESTIMATORS:
            raise ValueError(f'Choose an estimator from {ESTIMATORS}')
        self.estimator = estimator
        self.sensors = Sensors(seed, barometer=estimator in BARO_MODES)
        self.filter = ErrorStateEKF(estimator) if estimator != 'truth' else None
        self.backup = ErrorStateEKF() if estimator == 'ekf_guard' else None
        self.monitor = self.filter.monitor if self.backup is not None else None
        self.tick = -1

    def read(self, sim, scenario):
        if self.tick != sim.tick:
            self.tick = sim.tick
            self.sample = self.sensors.read(sim, scenario)
            if self.filter is not None:
                self.state = self.filter.step(self.sample, self.tick)
                if self.backup is not None:
                    # A continuously running IMU/GPS estimate has no contaminated history.
                    alternative = self.backup.step(self.sample, self.tick)
                    if self.monitor.alarm:
                        self.backup.rejected = self.filter.rejected
                        self.filter, self.backup = self.backup, None
                        self.state = alternative
            else:
                d = sim.data
                self.state = tuple(x.copy() for x in
                                   (d.qpos[:3], d.qpos[3:], d.qvel[:3], d.qvel[3:]))
        return self.state
