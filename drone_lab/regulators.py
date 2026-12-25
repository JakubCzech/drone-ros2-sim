"""Translational control. All controllers share the attitude loop and mixer."""
import numpy as np


def dynamics(dt):
    return np.array([[1., dt], [0., 1.]]), np.array([.5*dt**2, dt])


def lqr_gain(dt, position_cost, rate_cost, effort_cost=1.):
    """Solve the infinite-horizon discrete Riccati equation for one axis."""
    a, b = dynamics(dt)
    q = np.diag([position_cost, rate_cost])
    p = q.copy()
    for _ in range(2500):
        k = b @ p @ a / (effort_cost + b @ p @ b)
        updated = q + a.T @ p @ (a - np.outer(b, k))
        if np.max(abs(p - updated)) < 1e-10:
            return k
        p = updated
    raise ArithmeticError('Riccati iteration did not converge')


class MPC:
    """Condensed double integrator MPC with acceleration and slew penalties."""
    def __init__(self, horizon=16, dt=.08):
        i = np.arange(1, horizon+1)
        steps = np.maximum(0, i[:, None]-i[None, :] + 1)
        pos = np.maximum(0., steps-.5)*dt**2
        vel = (steps > 0)*dt
        diff = np.eye(horizon) - np.eye(horizon, k=-1)
        self.time = dt*i[:, None]
        self.plan = np.zeros((horizon, 3))
        self.prev = np.zeros(3)
        self.slew = .24
        self.axes = []
        for qp, qv in [(25., 4.), (25., 4.), (81., 7.)]:
            hessian = (qp*pos.T@pos + qv*vel.T@vel + np.eye(horizon)
                       + self.slew*diff.T@diff)
            self.axes.append((hessian, qp*pos.T, qv*vel.T, np.linalg.eigvalsh(hessian)[-1]))

    def command(self, error, dv, limits):
        # Replan each control tick. Shift the warm start once per prediction interval.
        for axis, (h, wp, wv, lipschitz) in enumerate(self.axes):
            free = error[axis] + self.time[:, 0]*dv[axis]
            linear = wp@free + wv.sum(axis=1)*dv[axis]
            linear[0] += self.slew*self.prev[axis]
            x = self.plan[:, axis]
            y = x
            for k in range(14):
                nxt = np.clip(y - (h@y-linear)/lipschitz, -limits[axis], limits[axis])
                y = nxt + k/(k+3.)*(nxt-x)
                x = nxt
            self.plan[:, axis] = x
        self.prev = self.plan[0].copy()
        return self.prev.copy()


class Controller:
    def __init__(self, name, dt):
        if name not in ('pd', 'pid', 'lqr', 'mpc'):
            raise ValueError('controller must be pd, pid, lqr or mpc')
        self.name, self.dt = name, dt
        self.integral = np.zeros(3)
        self.set_scales((1., 1., 1.))
        if name == 'lqr':
            horizontal = lqr_gain(dt, 25., 4.)
            self.k = np.array([horizontal, horizontal, lqr_gain(dt, 81., 7.)])
        if name == 'mpc':
            self.mpc = MPC()
            self.ticks = 0

    def set_scales(self, scales):
        factors = np.asarray(scales, float)
        if factors.shape != (3,) or not ((.5 <= factors) & (factors <= 1.5)).all():
            raise ValueError('PID multipliers must be three numbers in [0.5, 1.5]')
        self.scales = tuple(factors)
        self.kp, self.ki, self.kd = factors[:, None]*np.array(
            [[4., 4., 9.], [.55, .55, .85], [3.4, 3.4, 5.]])

    def reset_xy(self):
        self.integral[:2] = 0.
        if self.name == 'mpc':
            self.mpc.prev[:2] = 0.
            self.mpc.plan[:, :2] = 0.

    def command(self, error, dv, tracking):
        lim = np.array([1.45, 1.45, 4.] if tracking else [2.4, 2.4, 4.])
        if self.name == 'pid':
            proposal = np.clip(self.integral + self.dt*error, -.5, .5)
            p_d = self.kp*error + self.kd*dv
            ki = self.ki
            saturated = np.abs(p_d + ki*proposal) > lim
            self.integral = np.where(saturated & (error*p_d > 0), self.integral, proposal)
            result = p_d + ki*self.integral
        elif self.name == 'lqr':
            result = self.k[:, 0]*error + self.k[:, 1]*dv
        elif self.name == 'mpc':
            if self.ticks and self.ticks % round(.08/self.dt) == 0:
                self.mpc.plan[:-1] = self.mpc.plan[1:].copy()
            self.ticks += 1
            result = self.mpc.command(error, dv, lim)
        else:
            raise ValueError('The legacy PD runs directly in Pilot')
        return np.clip(result, -lim, lim)
