"""Bounded post-conflict camera waits for the offline 4 Hz experiment."""
from statistics import median

from .cadence import FAST, GAP
from .confirmation_schedule import ReceiptSchedule, TICK_NS, WAIT_TICKS
from .retraction import SLOW_NS

PERIOD = 25
MAX_WAIT = 33


def history_limit(delays):
    """Three prior deliveries, in exposure order. Use v1.15 if history is short."""
    if len(delays) < 3:
        return MAX_WAIT
    recent = delays[-3:]
    center = median(recent)
    deviation = median(abs(d-center) for d in recent)
    hold = WAIT_TICKS if center*TICK_NS >= SLOW_NS else 0
    return min(MAX_WAIT, max(PERIOD, center+deviation+hold))


class BoundedReceipt(ReceiptSchedule):
    """Freeze the limit on contradiction, before accepting new confirmations."""

    def __init__(self, period, policy='fixed', *, limit=None):
        if period != PERIOD or limit not in (None, PERIOD, 29, MAX_WAIT):
            raise ValueError('Expected 4 Hz and a supported confirmation limit')
        self.fixed_limit = limit
        super().__init__(period, policy)

    def reset(self):
        super().reset()
        self.delays = {}
        self.sample = ()
        self.limit = self.fixed_limit or MAX_WAIT

    def observe(self, stamp, detected):
        if stamp not in self.history:
            return
        was_latest = self.latest == stamp and self.detected is not None
        super().observe(stamp, detected)
        # Retain first delivery only. A contradiction is not another sample.
        # The last four exposure intervals allow for one lost result.
        cutoff = self.last_tick - 4*self.period - GAP
        self.delays = {s: d for s, d in self.delays.items() if s >= cutoff}
        self.delays.setdefault(stamp, self.last_tick-stamp)
        if was_latest and self.detected is None:
            self.delays[stamp] = None
            if self.deadline is not None or self.restore is not None:
                return
            prior = [d for s, d in sorted(self.delays.items())
                     if stamp-4*self.period <= s < stamp and d is not None]
            self.sample = tuple(prior[-3:])
            self.limit = self.fixed_limit or history_limit(self.sample)

    def wait_limit(self, original):
        return original-self.period+self.limit


class ReserveSchedule(BoundedReceipt):
    """Move slots four and five once if two confirmations have yet to arrive."""

    def reset(self):
        super().reset()
        self.positive = set()
        self.window = None

    def observe(self, stamp, detected):
        super().observe(stamp, detected)
        if stamp in self.history and stamp == self.latest:
            if self.detected:
                self.positive.add(stamp)
            else:
                self.positive.discard(stamp)

    def needs_confirmation(self, first):
        return sum(s >= first for s in self.positive) < 2

    def capture(self, tick, available):
        if tick == self.last_tick:
            return False
        if self.last_tick is not None and tick < self.last_tick:
            self.reset()
        self.positive.intersection_update(self.history)
        end = None
        if self.window is not None:
            first, fourth = self.window
            # The parent restores the grid after slot three. Preserve slots
            # six onward and allow two gaps of at most 330 ms to get there.
            if tick >= fourth or self.disputed is not None:
                self.window = None
            elif self.restore is None and self.next_tick == fourth:
                sixth = fourth + 2*self.period
                earliest = max(self.last_frame + FAST, sixth - 2*MAX_WAIT)
                if tick >= earliest:
                    self.window = None
                    if available and self.needs_confirmation(first):
                        self.next_tick = tick
                        end = sixth
        previous, restoring = self.last_frame, self.restore
        captured = super().capture(tick, available)
        if captured:
            if end is not None:
                self.next_tick = (tick+end)//2
                self.restore = end
            elif restoring is None and self.restore is not None:
                self.window = previous, self.restore
        return captured


class ModeReserve(ReserveSchedule):
    """Use the last completed control step, before this tick's RGB deliveries."""

    def __init__(self, period, *, following):
        self.following = following
        super().__init__(period)

    def needs_confirmation(self, first):
        return not self.following()
