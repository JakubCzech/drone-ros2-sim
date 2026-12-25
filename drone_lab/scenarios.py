"""Repeatable experiments shared by the live nodes and offline test harness."""
from math import sin

NAMES = ('nominal', 'wind', 'sensors', 'blackout', 'combined')


def check(name):
    if name not in (*NAMES, 'legacy'):
        raise ValueError(f'Unknown scenario {name}, choose from {NAMES}')
    return name


def wind(name, t, amplitude=.032):
    if name == 'legacy':
        return amplitude if 6. <= t % 12 < 6.4 else 0.
    if name not in ('wind', 'combined') or t < 5.:
        return 0.
    gust = float(6. <= t % 12 < 6.55) - float(11. <= t % 12 < 11.6)
    return amplitude * (gust + .38*sin(1.7*t) + .16*sin(4.2*t))


def camera_off(name, t):
    return name in ('blackout', 'combined') and 8. <= t % 18 < 10.


def gps_off(name, t):
    return name in ('sensors', 'combined') and 6. <= t % 18 < 7.5


def noisy(name, t):
    return name in ('sensors', 'combined') and 5. <= t % 18 < 11.
