"""Bounded deferral of advisory age alarms, using exposure notices only."""
from .cadence import GAP
from .loss_warning import AGE_LIMIT, LEAD, Warning

# Ticks at 100 Hz. This is a design budget, not a delivery guarantee.
RESULT_BUDGET = 28
CAPS = {'age': 55, 'fixed': 68, 'pending50': 60, 'pending100': 65, 'pending130': 68}


class AgeAlarm:
    """Process the current accepted exposure after delivery and before evaluation.

    A notice carries only the exposure stamp. It can never refresh the track.
    Freeze the deadline on the first crossing so later notices cannot extend it.
    """

    def __init__(self, policy):
        if policy not in CAPS or not AGE_LIMIT <= CAPS[policy] <= GAP-LEAD:
            raise ValueError('Invalid alarm policy or insufficient timeout reserve')
        self.policy = policy
        self.warning = Warning()
        self.previous = self.accepted = self.latest = self.deadline = None

    def step(self, tick, accepted, notice=None):
        if type(tick) is not int or tick < 0 or (
                self.previous is not None and tick != self.previous+1):
            raise ValueError('Expected consecutive simulation ticks')
        for stamp in (accepted, notice):
            if stamp is not None and (type(stamp) is not int or not 0 <= stamp <= tick):
                raise ValueError('Invalid exposure stamp')
        if accepted is not None and self.accepted is not None and accepted < self.accepted:
            raise ValueError('Out-of-order accepted measurement')
        self.previous = tick
        if accepted is None:
            self.accepted = self.latest = self.deadline = None
            return self.warning.step(None)
        if accepted != self.accepted:
            self.accepted, self.deadline = accepted, None
        if notice is not None and (self.latest is None or notice > self.latest):
            self.latest = notice
        age = tick-accepted
        if age >= AGE_LIMIT and self.deadline is None:
            self.deadline = accepted+AGE_LIMIT
            if self.policy == 'fixed':
                self.deadline = accepted+CAPS[self.policy]
            elif self.latest is not None and self.latest > accepted:
                until = min(self.latest+RESULT_BUDGET, accepted+CAPS[self.policy])
                self.deadline = max(self.deadline, until)
        limit = AGE_LIMIT if self.deadline is None else self.deadline-accepted
        return self.warning.step({'age': age}, age_limit=limit)
