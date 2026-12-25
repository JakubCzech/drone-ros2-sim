"""Causal RGB scheduling. Times are integer simulation ticks, not wall-clock time."""
from .control import DT
from .follow import TIMEOUT

# Preserve the three open-loop baselines for the v1.4 comparison.
POLICIES = ('fixed', 'pair', 'burst')
CADENCES = (*POLICIES, 'feedback')  # frozen v1.5 study
FEEDBACK_MODES = ('feedback', 'resume')
SUPPORTED = (*POLICIES, *FEEDBACK_MODES)
FAST = round(.10 / DT)
GAP = round(TIMEOUT / DT)


class HeightRecovery:
    """Notify the camera after consecutive valid estimates since a FOLLOW loss."""

    def __init__(self, confirm_ticks=1):
        if type(confirm_ticks) is not int or not 1 <= confirm_ticks < GAP:
            raise ValueError(f'confirm_ticks must be an integer from 1 to {GAP-1}')
        self.confirm_ticks = confirm_ticks
        self.reset()

    def reset(self):
        self.previous = self.blocked = None
        self.following = False
        self.streak = 0

    def step(self, tick, mode, height_ok):
        if self.previous is not None:
            if tick == self.previous:
                return False
            if tick < self.previous or tick-self.previous >= GAP:
                self.reset()
            elif tick != self.previous+1:
                self.streak = 0
        self.previous = tick
        if not height_ok and self.following:
            self.blocked = tick
        self.following = mode == 'FOLLOW'
        if self.blocked is None:
            return False
        if self.following or tick-self.blocked >= GAP:
            self.blocked = None
            self.streak = 0
            return False
        self.streak = self.streak+1 if height_ok else 0
        if self.streak < self.confirm_ticks:
            return False
        self.blocked = None
        self.streak = 0
        return True


class CaptureSchedule:
    """Advance the second frame, add one, or decide from delivered detections."""

    def __init__(self, period, policy='fixed'):
        if (policy not in SUPPORTED or period < 1 or
                (policy != 'fixed' and period < 2*FAST)):
            raise ValueError('Invalid RGB cadence')
        self.period, self.policy = period, policy
        self.reset()

    @classmethod
    def for_ros(cls, name):
        if name == 'standard':
            return cls(FAST)
        return cls(round(.25 / DT), name)

    def reset(self):
        self.last_tick = self.last_frame = self.anchor = None
        self.next_tick = 0
        self.pending = {}
        self.decision = None
        self.notice = self.consumed = self.resume_status = None
        self.quick_second = False

    def height_recovered(self, stamp):
        if self.policy == 'resume' and (self.consumed is None or stamp > self.consumed):
            if self.notice is None or stamp > self.notice:
                self.notice = stamp

    def _resume(self, tick, available):
        stamp, self.notice = self.notice, None
        if stamp > tick:
            return 'future'
        self.consumed = stamp
        if tick-stamp >= FAST:
            return 'late'
        if not available:
            return 'offline'
        if (self.last_frame is None or tick-self.last_frame >= GAP or self.pending
                or self.anchor is not None or self.quick_second):
            return 'busy'
        # A regular exposure may already have occurred while the notice was in transit.
        self.next_tick = min(self.next_tick, max(tick, self.last_frame+FAST))
        self.quick_second = self.last_frame < stamp
        return 'pair' if self.quick_second else 'single'

    def observe(self, stamp, detected):
        """Only accept the first result for an actual exposure in this recovery."""
        if stamp in self.pending and self.pending[stamp] is None:
            self.pending[stamp] = bool(detected)

    def _decide(self):
        first, second = self.pending.values()  # exposure order, independent of delivery
        if first is None:
            return 'first_missing'
        if not first:
            return 'first_negative'
        if second is False:
            return 'second_negative'
        return 'first_only' if second is None else 'both_positive'

    def capture(self, tick, available):
        if self.last_tick is not None and tick < self.last_tick:
            self.reset()
        self.last_tick = tick
        self.decision = None
        self.resume_status = self._resume(tick, available) if self.notice is not None else None
        if tick < self.next_tick:
            return False
        due = self.next_tick
        anchor, self.anchor = self.anchor, None
        self.next_tick = tick + self.period
        quick, self.quick_second = self.quick_second, False
        if anchor is not None and tick < anchor:
            # Keep the normal phase. Never spend a frame slot on a failed extra read.
            self.next_tick = anchor
            if not available:
                self.pending.clear()
                return False
            if self.policy == 'pair' or anchor-tick < FAST:
                self.next_tick += self.period
                self.pending.clear()
            elif self.pending:
                self.pending[tick] = None
        elif self.pending:
            # A missed deadline cancels the choice. Never skip a late regular frame.
            if available and tick == due and len(self.pending) == 2:
                self.decision = self._decide()
            self.pending.clear()
            if self.decision in ('first_only', 'both_positive'):
                return False
        if not available:
            return False
        if (self.policy != 'fixed' and self.last_frame is not None
                and tick-self.last_frame >= GAP):
            self.anchor = tick + self.period
            self.next_tick = tick + FAST
            if self.policy in FEEDBACK_MODES:
                self.pending = {tick: None}
        elif quick:
            self.next_tick = tick + FAST
        self.last_frame = tick
        return True
