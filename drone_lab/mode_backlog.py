"""Bounded state processing for the synthetic camera, in 10 ms simulation ticks."""
from collections import deque
from typing import NamedTuple

from .mode_channel import HEARTBEAT, Inbox

# KEEP_LAST depth and maximum callbacks serviced per tick.
POLICIES = {'latest': (1, 1), 'single': (4, 1), 'drain': (4, 4), 'history': (4, 4)}
PROFILES = ('open', 'early', 'tail', 'long', 'replay')


class Notice(NamedTuple):
    source: int
    mode: str
    hold_start: int | None


class Reporter:
    """The latest entry into HOLD is diagnostic metadata, never a control input."""

    def __init__(self):
        self.previous = None
        self.hold_start = None

    def update(self, step, mode):
        if mode == 'HOLD' and self.previous != mode:
            self.hold_start = step
        edge = self.previous is not None and (self.previous == 'FOLLOW') != (mode == 'FOLLOW')
        self.previous = mode
        if edge or step % HEARTBEAT == 0:
            return Notice(step, mode, self.hold_start)
        return None


class Receiver:
    """Latest accepted state and evidence of a transient HOLD in this run."""

    def __init__(self, policy):
        self.history = policy == 'history'
        self.inbox = Inbox(stamped=True)
        self.last_hold = None
        self.last_report = None
        self.taken = 0

    def accept(self, notice, now):
        self.taken += 1
        rejected = self.inbox.rejected
        self.inbox.receive(notice, now)
        if self.inbox.rejected != rejected:
            return
        if notice.mode == 'HOLD':
            self.last_hold = notice.source
        entry = notice.hold_start
        if (self.history and type(entry) is int and 0 <= entry <= notice.source and
                (self.last_report is None or entry > self.last_report)):
            self.last_report = entry

    def snapshot(self, first, now):
        last = self.inbox.last
        seen = self.last_hold is not None and self.last_hold >= first
        reported = self.last_report is not None and self.last_report >= first
        return dict(decision_tick=now, last_mode=last.mode if last else None,
                    age_ms=10*(now-last.source) if last else None,
                    shift=not self.inbox.following(first, now), saw_hold=seen,
                    knows_hold=seen or reported, callbacks=self.taken,
                    refused=self.inbox.rejected)


def pause(profile, decision):
    """Half-open intervals. A callback at the decision tick can still be used."""
    return {'open': (0, 0), 'early': (1125, 1144), 'tail': (decision-16, decision),
            'long': (1125, decision), 'replay': (decision-16, decision)}[profile]


class Backlog:
    """Only the reader pauses. Publications become available on the next tick."""

    def __init__(self, policy, profile, decision):
        if policy not in POLICIES or profile not in PROFILES:
            raise ValueError('Unknown receiver or pause')
        self.policy, self.profile = policy, profile
        self.depth, self.budget = POLICIES[policy]
        self.start, self.stop = pause(profile, decision)
        self.reset()

    def reset(self):
        self.reporter = Reporter()
        self.reader = Receiver(self.policy)
        self.inbox = self.reader.inbox
        self.queue = deque(maxlen=self.depth)
        self.now = self.decision = self.prior = None
        self.sent = self.dropped = self.delivered = 0
        self.stream = []

    def _enqueue(self, step, notice):
        if len(self.queue) == self.depth:
            self.dropped += 1
        self.queue.append(notice)
        if 1120 <= step < 1185:
            self.stream.append((step, notice))

    def publish(self, step, mode):
        notice = self.reporter.update(step, mode)
        if notice is not None:
            self.sent += 1
            self._enqueue(step, notice)
            if step == 1120:
                self.prior = notice
        if self.profile == 'replay' and step == 1182:
            if self.prior is None:
                raise ValueError('Missing pre-conflict sample')
            self._enqueue(step, self.prior)

    def advance(self, now):
        if self.now is not None and now < self.now:
            self.reset()
        if self.now == now:
            return
        self.now = now
        self.serviced = 0
        if self.start <= now < self.stop:
            return
        while self.queue and self.serviced < self.budget:
            self.reader.accept(self.queue.popleft(), now)
            self.serviced += 1
            self.delivered += 1

    def needs_confirmation(self, first):
        if self.decision is not None:
            raise ValueError('Expected a single recovery decision')
        self.decision = self.reader.snapshot(first, self.now)
        self.decision.update(taken_now=self.serviced, waiting=len(self.queue),
                             overwritten=self.dropped)
        return self.decision['shift']
