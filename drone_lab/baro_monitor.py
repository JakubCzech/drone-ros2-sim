"""Causal, two-sided step test using linearized EKF innovation responses."""
import numpy as np


class StepMonitor:
    """One candidate onset per pressure sample. No access to the scene or fault schedule."""
    WINDOW = 60  # 3 s at 20 Hz
    MIN_SAMPLES = 4
    THRESHOLD = 4.25

    def __init__(self, dimension):
        self.response = np.zeros((dimension, self.WINDOW))
        self.cross = np.zeros(self.WINDOW)
        self.energy = np.zeros(self.WINDOW)
        self.count = 0
        self.score = 0.
        self.shift_m = 0.

    def start_sample(self):
        # Reuse the oldest column for a unit step starting with this reading.
        i = self.count % self.WINDOW
        self.response[:, i] = 0.
        self.cross[i] = self.energy[i] = 0.
        self.count += 1

    def gap(self):
        # A missing pressure sample ends the block of consecutive evidence.
        self.count = 0
        self.score = self.shift_m = 0.
        self.response.fill(0.)
        self.cross.fill(0.)
        self.energy.fill(0.)

    def predict(self, transition):
        self.response = transition @ self.response

    def observe(self, residual, h, covariance, gain, reset, *, pressure):
        """Accumulate the matched innovation and its energy for each possible onset."""
        if pressure:
            self.start_sample()
        if not self.count:
            return
        n = min(self.count, self.WINDOW)
        response = self.response[:, :n]
        signature = -h @ response
        if pressure:
            signature += 1.
            # Bound the influence of an isolated, possibly gated, pressure spike.
            limit = 3.*np.sqrt(covariance[0, 0])
            residual = np.clip(residual, -limit, limit)
        weighted = np.linalg.solve(covariance, signature)
        self.cross[:n] += residual @ weighted
        self.energy[:n] += np.sum(signature*weighted, axis=0)
        if gain is not None:
            response[:] = reset @ (response + gain @ signature)

        if pressure and self.count >= self.MIN_SAMPLES:
            age = (self.count-1-np.arange(n)) % self.WINDOW + 1
            scores = np.abs(self.cross[:n])/np.sqrt(self.energy[:n])
            scores[age < self.MIN_SAMPLES] = 0.
            i = int(np.argmax(scores))
            self.score = float(scores[i])
            self.shift_m = float(self.cross[i]/self.energy[i])

    @property
    def alarm(self):
        return self.score >= self.THRESHOLD
