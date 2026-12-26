"""Experimental, simulation-only handling of delayed RGB contradictions."""
from math import isfinite

from .cadence import CaptureSchedule, FAST, GAP
from .control import Pilot
from .follow import NS_PER_SECOND, fresh

SLOW_NS = 200_000_000
WAIT_NS = 50_000_000


class DeferredPilot(Pilot):
    """Hold a slow positive result briefly. Never postpone a negative one."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pending = self.release_ns = None

    def observe(self, t, bearing, visible, vertical=None):
        if not isfinite(t) or t < 0:
            return
        if self.observed_at is not None and t <= self.observed_at:
            # A correction of the active exposure still matters while waiting.
            return super().observe(t, bearing, visible, vertical)
        valid = visible and isfinite(bearing) and (vertical is None or isfinite(vertical))
        if self.pending is not None:
            stamp, horizontal, y = self.pending
            if t < stamp:
                return
            if t == stamp:
                if valid and (bearing, vertical) == (horizontal, y):
                    return  # A duplicate cannot restart the timer.
                valid = False
        self.release_ns = None
        self.pending = (t, bearing, vertical) if valid else None
        if not valid:
            super().observe(t, 0., False)

    def step(self, t, *state):
        if self.previous is None or t > self.previous:
            if self.pending is not None:
                stamp, bearing, vertical = self.pending
                now_ns = round(t*NS_PER_SECOND)
                if self.release_ns is None:
                    slow = now_ns-round(stamp*NS_PER_SECOND) >= SLOW_NS
                    self.release_ns = now_ns + (WAIT_NS if slow else 0)
                valid = fresh(t, stamp)
                if not valid or now_ns >= self.release_ns:
                    self.pending = self.release_ns = None
                    super().observe(stamp, bearing, valid, vertical)
        # The unchanged controller checks age and height on every step, even
        # when the next result is pending. A rewind reinitializes the mailbox.
        return super().step(t, *state)


class ConflictSchedule(CaptureSchedule):
    """Advance one regular frame to confirm recovery after contradictory visibility."""

    def __init__(self, period, policy='fixed'):
        if policy != 'fixed' or period < 2*FAST:
            raise ValueError('Use a fixed period of at least two fast intervals')
        super().__init__(period, policy)

    def reset(self):
        super().reset()
        self.history = set()
        self.latest = self.detected = self.disputed = None

    def observe(self, stamp, detected):
        if stamp not in self.history:
            return
        if self.latest is None or stamp > self.latest:
            self.latest, self.detected = stamp, bool(detected)
        elif stamp == self.latest and self.detected is not None and self.detected != bool(detected):
            self.detected = None
            self.disputed = stamp

    def capture(self, tick, available):
        if tick == self.last_tick:
            return False
        if self.last_tick is not None and tick < self.last_tick:
            self.reset()
        self.history = {s for s in self.history if tick-s < GAP}
        if self.disputed not in self.history:
            self.disputed = None
        due = self.next_tick
        advance = False
        # The first newer exposure can already be in transit. Only move the
        # second, and do so no sooner than the tick after the contradiction.
        if self.disputed is not None and self.last_frame > self.disputed:
            if tick >= due:
                self.disputed = None
            elif tick-self.last_frame >= FAST:
                self.disputed = None
                if available:
                    advance = True
                    self.next_tick = tick
        captured = super().capture(tick, available)
        if captured:
            self.history.add(tick)
            if advance:
                self.next_tick = due+self.period
        return captured
