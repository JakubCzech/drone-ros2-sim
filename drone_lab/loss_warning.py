"""Causal, advisory-only warning models for the simulated FOLLOW mode."""
from collections import deque
from math import isfinite, sqrt

import numpy as np

AGE_LIMIT = 55  # 550 ms leaves 250 ms until the track timeout.
LEAD, HORIZON = 10, 50
VISUAL = ('age', 'peak', 'spread', 'evidence')
HEIGHT = ('margin', 'descent', 'sigma', 'projected')
BACKUP = ('gap', 'imu_projected', 'imu_sigma', 'step', 'switched')
INPUTS = {'visual': VISUAL, 'height': HEIGHT, 'joint': VISUAL+HEIGHT,
          'backup': VISUAL+HEIGHT+BACKUP}
METHODS = ('age', 'forecast', *INPUTS)


class History:
    """Update at 100 Hz, accumulating residuals once per delivered measurement."""

    def __init__(self):
        self.previous = None
        self.residuals = deque(maxlen=4)
        self.evidence = 0.
        self.stamp = None

    def step(self, tick, stamp, ratio, margin, vz, sigma, imu_margin, imu_vz, imu_sigma,
             step_score, step_estimate, switched):
        if self.previous is not None and tick != self.previous+1:
            raise ValueError('Expected consecutive ticks')
        self.previous = tick
        if stamp is None:
            self.residuals.clear()
            self.evidence = 0.
            self.stamp = None
            return None
        if not 0 <= stamp <= tick or (self.stamp is not None and stamp < self.stamp):
            raise ValueError('Invalid exposure time')
        values = (margin, vz, sigma, imu_margin, imu_vz, imu_sigma, step_score, step_estimate)
        if not all(map(isfinite, values)) or min(sigma, imu_sigma, step_score) < 0.:
            raise ValueError('Invalid navigation input')
        if ratio is not None and stamp != self.stamp:
            if not isfinite(ratio) or ratio < 0.:
                raise ValueError('Invalid innovation')
            self.residuals.append(ratio)
            self.evidence = max(0., self.evidence + ratio - .35)
        self.stamp = stamp
        n = len(self.residuals)
        center = sum(self.residuals)/n if n else 0.
        spread = sqrt(sum((r-center)**2 for r in self.residuals)/n) if n else 0.
        projected = (margin + .25*vz)/max(.03, sigma)
        # StepMonitor freezes its last result at handover. Discard that stale score.
        signed_step = step_score if step_estimate >= 0. else -step_score
        return dict(age=tick-stamp, peak=max(self.residuals, default=0.), spread=spread,
                    evidence=self.evidence, margin=margin, descent=max(0., -vz),
                    sigma=sigma, projected=min(8., max(-8., projected)),
                    gap=margin-imu_margin, imu_projected=imu_margin+.25*imu_vz,
                    imu_sigma=imu_sigma, step=0. if switched else signed_step,
                    switched=int(switched))


def fit(rows, labels, fields):
    """L2 regularized logistic regression. No feature is derived from a future tick."""
    x = np.asarray([[r[k] for k in fields] for r in rows], dtype=float)
    y = np.asarray(labels, dtype=float)
    if (set(y) != {0., 1.} or len(rows) != len(y) or not np.isfinite(x).all()):
        raise ValueError('Need finite measurements and both outcomes')
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-8] = 1.
    design = np.column_stack((np.ones(len(y)), (x-center)/scale))
    weights = np.zeros(design.shape[1])
    weights[0] = np.log(y.mean()/(1.-y.mean()))
    penalty = np.diag([0.]+[10.]*len(fields))

    def cost(w):
        z = design @ w
        return np.sum(np.logaddexp(0., z) - y*z) + .5*w @ penalty @ w

    for _ in range(40):
        p = 1./(1. + np.exp(-np.clip(design @ weights, -40., 40.)))
        grad = design.T @ (p-y) + penalty @ weights
        hess = (design.T * (p*(1.-p))) @ design + penalty
        delta = np.linalg.solve(hess, grad)
        before = cost(weights)
        while cost(weights-delta) > before and np.linalg.norm(delta) > 1e-8:
            delta *= .5
        weights -= delta
        if np.linalg.norm(delta) < 1e-7:
            break
    coef = weights[1:]/scale
    return dict(intercept=float(weights[0]-center @ coef),
                coefficients=dict(zip(fields, coef.tolist())))


def score(model, row):
    """Linear ranking score. The operating threshold is set on separate flights."""
    return model['intercept'] + sum(row[k]*v for k, v in model['coefficients'].items())


def threshold(negative_peaks):
    """Strict exceedance of a per-flight cutoff, with at most 10% calibration alarms."""
    if not negative_peaks or not all(map(isfinite, negative_peaks)):
        raise ValueError('Need complete loss-free calibration flights')
    return sorted(negative_peaks, reverse=True)[len(negative_peaks)//10]


class Warning:
    """Emit on entry and rearm after 100 ms below threshold or a lost lock."""

    def __init__(self, model=None):
        self.model = model
        self.low = 10

    def step(self, row, *, age_limit=AGE_LIMIT):
        if row is None:
            self.low = 10
            return False
        high = row['age'] >= age_limit
        if self.model is not None:
            high |= score(self.model, row) > self.model['threshold']
        emit = high and self.low >= 10
        self.low = 0 if high else min(10, self.low+1)
        return emit
