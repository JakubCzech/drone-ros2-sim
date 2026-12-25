"""Causal RGB scheduling. Times are integer simulation ticks, not wall-clock time."""
from .control import DT
from .follow import TIMEOUT

POLICIES = ('fixed', 'pair', 'burst')
FAST = round(.10 / DT)
GAP = round(TIMEOUT / DT)


class CaptureSchedule:
    """After a long gap, advance the second frame (pair) or add one (burst)."""

    def __init__(self, period, policy='fixed'):
        if (policy not in POLICIES or period < 1 or
                (policy != 'fixed' and period < 2*FAST)):
            raise ValueError('Invalid RGB cadence')
        self.period, self.policy = period, policy
        self.reset()

    @classmethod
    def for_ros(cls, name):
        if name == 'standard':
            return cls(FAST)
        if name not in POLICIES:
            raise ValueError(f'Unknown camera cadence {name}')
        return cls(round(.25 / DT), name)

    def reset(self):
        self.last_tick = self.last_frame = self.anchor = None
        self.next_tick = 0

    def capture(self, tick, available):
        if self.last_tick is not None and tick < self.last_tick:
            self.reset()
        self.last_tick = tick
        if tick < self.next_tick:
            return False
        anchor, self.anchor = self.anchor, None
        self.next_tick = tick + self.period
        if anchor is not None and tick < anchor:
            # Keep the normal phase. Never spend a frame slot on a failed extra read.
            self.next_tick = anchor
            if available and (self.policy == 'pair' or anchor-tick < FAST):
                self.next_tick += self.period
        if not available:
            return False
        if (self.policy != 'fixed' and self.last_frame is not None
                and tick-self.last_frame >= GAP):
            self.anchor = tick + self.period
            self.next_tick = tick + FAST
        self.last_frame = tick
        return True
