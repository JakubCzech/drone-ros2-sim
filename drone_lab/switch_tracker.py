"""Experimental RGB pose alignment for one simulated ekf_guard handover."""
import numpy as np

from .control import rotation
from .follow import Follower, TIMEOUT, innovation_limit, locate

POLICIES = ('baseline', 'pending', 'aligned', 'on_reject')


class SwitchTracker(Follower):
    """Keep backup poses at exposure. Only use delivered angles for projection."""

    def __init__(self, policy):
        if policy not in POLICIES:
            raise ValueError(f'Choose one of {POLICIES}')
        super().__init__(4.)
        self.policy = policy
        self.started = False
        self.switch = None
        self.poses = {}
        self.anchor = None
        self.events = []

    def record(self, now, captured, backup, alarm, horizontal, vertical):
        self.started = True
        self.angles = horizontal, vertical
        if self.switch is None and alarm:
            self.switch = now
        if captured and self.switch is None and backup is not None:
            self.poses[now] = backup.p.copy(), rotation(backup.q)
        while self.poses and now - next(iter(self.poses)) >= TIMEOUT:
            del self.poses[next(iter(self.poses))]

    def update(self, now, stamp, point, xy, speed):
        previous = self.last
        paired = (point is not None and previous is not None
                  and 0 <= now-stamp < TIMEOUT and 0 < stamp-previous < TIMEOUT)
        raw = point
        other = None
        if (point is not None and stamp in self.poses and 0 <= now-stamp < TIMEOUT
                and None not in self.angles):
            other = locate(*self.poses[stamp], *self.angles)
            if other is not None and not np.isfinite(other).all():
                other = None
        delayed = self.switch is not None and stamp < self.switch
        replaced = delayed and other is not None and self.policy in ('pending', 'aligned')
        if replaced:
            point = other

        # Translate the active alpha-beta estimate once, preserving its velocity.
        # Never adjust HOLD, revive a lost track or move an expired observation.
        shift = None
        if (paired and self.switch is not None
                and self.anchor is not None and previous == self.anchor[0]
                and now-previous < TIMEOUT):
            adjust = self.policy == 'aligned'
            if self.policy == 'on_reject' and previous < self.switch <= stamp:
                dt = stamp-previous
                predicted = self.estimate + dt*self.velocity
                adjust = np.linalg.norm(point-predicted) > innovation_limit(dt)
            if adjust:
                shift = self.anchor[1]
                self.estimate = self.estimate + shift

        innovation = None
        if paired:
            estimate = self.estimate + (stamp-previous)*self.velocity
            innovation = float(np.linalg.norm(point-estimate))
        super().update(now, stamp, point, xy, speed)
        if previous != self.last:
            self.anchor = None
            if other is not None and self.last == stamp and not replaced:
                self.anchor = stamp, other-raw
        self.events.append(dict(received_s=now, exposure_s=stamp, previous_s=previous,
                                delayed=delayed, replaced=replaced, shift=shift, raw=raw,
                                point=point, innovation_m=innovation, rejected=paired and not self.locked,
                                filtered=self.estimate.copy() if self.locked else None))
