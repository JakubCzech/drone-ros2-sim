"""Offline camera scheduling after one disputed exposure. Time is in 10 ms ticks."""
from .cadence import CaptureSchedule, FAST, GAP
from .control import DT
from .follow import NS_PER_SECOND
from .retraction import ConflictSchedule, SLOW_NS, WAIT_NS

TICK_NS = round(DT * NS_PER_SECOND)
WAIT_TICKS = (WAIT_NS + TICK_NS - 1) // TICK_NS


class SpreadSchedule(ConflictSchedule):
    """Share the phase correction across two gaps, then restore the fixed grid."""

    feedback = False

    def reset(self):
        super().reset()
        self.ready = self.deadline = self.restore = None

    def observe(self, stamp, detected):
        super().observe(stamp, detected)
        # Deliveries follow capture on this tick. Only the latest actual shot
        # can authorize the next one. A replay cannot extend the receiver wait.
        if stamp != self.last_frame or stamp != self.latest:
            return
        if not self.detected:
            self.ready = None
        elif self.ready is None:
            slow = (self.last_tick - stamp) * TICK_NS >= SLOW_NS
            self.ready = self.last_tick + (WAIT_TICKS if slow else 1)

    def wait_limit(self, original):
        # With a 25-tick period and a 10-tick fast interval the two
        # recovery gaps can be at most 33 ticks. Bound waiting likewise.
        return original + (self.period - FAST + 1)//2

    def capture(self, tick, available):
        if tick == self.last_tick:
            return False
        if self.last_tick is not None and tick < self.last_tick:
            self.reset()
        self.history = {s for s in self.history if tick-s < GAP}
        if self.disputed not in self.history:
            self.disputed = None

        # Finish one correction before accepting another. The original grid
        # resumes even if the third frame falls in a camera outage.
        restore = self.restore
        due = self.next_tick
        if restore is not None:
            self.disputed = None
        elif self.deadline is None and self.disputed is not None and self.last_frame > self.disputed:
            self.disputed = None
            if tick < due:
                self.deadline = due

        original = self.deadline
        if original is not None:
            limit = self.wait_limit(original)
            ready = not self.feedback or (self.ready is not None and tick >= self.ready)
            if not available or tick >= limit or (ready and tick-self.last_frame >= FAST):
                self.next_tick = tick if available else original
                self.deadline = self.disputed = None
            elif tick >= original:
                self.next_tick = tick+1

        captured = CaptureSchedule.capture(self, tick, available)
        if original is not None and tick >= original and not available:
            # A missed delayed slot must not shift the rest of the grid.
            self.next_tick = original+self.period
        if restore is not None and tick >= due:
            self.next_tick = restore if restore > tick else tick+self.period
            self.restore = None
        if captured:
            self.history.add(tick)
            self.ready = None
            if original is not None:
                # Only redistribute an advance. A late confirmation already
                # shortens the gap to the next normal shot.
                self.restore = original + 2*self.period
                self.next_tick = min(original+self.period, (tick+self.restore)//2)
        return captured


class ReceiptSchedule(SpreadSchedule):
    """Hold off the second capture until the first result has had time to clear."""

    feedback = True
