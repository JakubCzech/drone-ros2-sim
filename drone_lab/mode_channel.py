"""Causal controller-to-camera feedback for a single simulated conflict."""
from heapq import heappop, heappush
from typing import NamedTuple

from .latency_schedule import MAX_WAIT, PERIOD, ReserveSchedule
from .retraction import DeferredPilot
from .risk_eval import tick

# Times are integer simulator steps, each 10 ms. No ROS wall clock here.
HEARTBEAT = 10
MAX_AGE = 2*HEARTBEAT
STRATEGIES = ('plain', 'stamped', 'event')
DELAYS = {'d10': 1, 'd30': 3, 'd50': 5, 'd100': 10,
          'miss': 3, 'blackout': 3, 'replay': 3}


class Sample(NamedTuple):
    source: int
    mode: str


class Inbox:
    """The plain receiver sees arrival order only. Others validate source time."""

    def __init__(self, stamped):
        self.stamped = stamped
        self.last = None
        self.rejected = 0

    def receive(self, sample, now):
        if (sample.mode not in ('FOLLOW', 'HOLD', 'ACQUIRE', 'YAW') or
                (self.stamped and (type(sample.source) is not int or
                 not 0 <= sample.source < now or
                 (self.last is not None and sample.source <= self.last.source)))):
            self.rejected += 1
            return
        self.last = sample

    def following(self, first, now):
        if self.last is None:
            return False
        if self.stamped and not (first <= self.last.source < now and
                                 now-self.last.source <= MAX_AGE):
            return False
        return self.last.mode == 'FOLLOW'


class ModeChannel:
    """Publish each 100 ms, optionally also on entering or leaving FOLLOW.

    Faults are applied by the simulation, before the optional ROS transport.
    Only the timed link can inspect the fault profile. Neither pilot nor
    camera has access to future deliveries.
    """

    def __init__(self, strategy, fault, exchange=None):
        if strategy not in STRATEGIES or fault not in DELAYS:
            raise ValueError('Unknown mode strategy or channel')
        self.strategy, self.fault, self.exchange = strategy, fault, exchange
        self.reset()

    def reset(self):
        self.inbox = Inbox(self.strategy != 'plain')
        self.previous = None
        self.queue = []
        self.sent = self.dropped = self.delivered = 0
        self.now = None
        self.decision = None

    def publish(self, step, mode):
        following = mode == 'FOLLOW'
        changed = self.previous is not None and self.previous != following
        self.previous = following
        if step % HEARTBEAT and not (self.strategy == 'event' and changed):
            return
        self.sent += 1
        if ((self.fault == 'miss' and step == 1180) or
                (self.fault == 'blackout' and 1125 <= step < 1185)):
            self.dropped += 1
            return
        sample = Sample(step, mode)
        heappush(self.queue, (step+DELAYS[self.fault], sample))
        if self.fault == 'replay' and step == 1120:
            # Application replay of an actual pre-conflict packet, after
            # the regular heartbeat from step 1180 has arrived.
            heappush(self.queue, (1184, sample))

    def advance(self, now):
        if self.now is not None and now < self.now:
            self.reset()
        self.now = now
        while self.queue and self.queue[0][0] <= now:
            _, sample = heappop(self.queue)
            if self.exchange is not None:
                sample = self.exchange(sample, self.inbox.stamped)
            self.inbox.receive(sample, now)
            self.delivered += 1

    def needs_confirmation(self, first):
        if self.decision is not None:
            raise ValueError('Expected one decision per flight')
        last = self.inbox.last
        age = self.now-last.source if last is not None else None
        shift = not self.inbox.following(first, self.now)
        self.decision = dict(decision_tick=self.now, age_ms=None if age is None else 10*age,
                             last_mode=None if last is None else last.mode, shift=shift)
        return shift


class ReportingPilot(DeferredPilot):
    def __init__(self, *args, channel=None, **kwargs):
        # Pilot.step reinitializes the instance with positional arguments
        # when simulation time goes backwards. Keep the link, clear its data.
        if channel is None:
            if not hasattr(self, 'channel'):
                raise ValueError('A simulated feedback channel is required')
            channel = self.channel
            channel.reset()
        super().__init__(*args, **kwargs)
        self.channel = channel

    def step(self, t, *state):
        repeated = self.previous == t
        motors = super().step(t, *state)
        if not repeated:
            self.channel.publish(tick(t), self.mode)
        return motors


class ReceivingCamera(ReserveSchedule):
    def __init__(self, *, channel):
        self.channel = channel
        super().__init__(PERIOD, limit=MAX_WAIT)

    def capture(self, step, available):
        self.channel.advance(step)
        return super().capture(step, available)

    def needs_confirmation(self, first):
        return self.channel.needs_confirmation(first)
