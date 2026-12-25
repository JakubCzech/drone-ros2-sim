"""Repeatable experiments shared by the live nodes and offline test harness."""
from math import sin

NAMES = ('nominal', 'wind', 'sensors', 'blackout', 'combined')
WIND_CASES = ('wind', 'wind_gps', 'wind_noise', 'wind_blackout', 'wind_sensors', 'combined')
BARO_CASES = ('baro_loss', 'baro_step')
EXPERIMENTS = tuple(dict.fromkeys(NAMES + WIND_CASES + BARO_CASES))


def check(name):
    if name not in (*EXPERIMENTS, 'legacy'):
        raise ValueError(f'Unknown scenario {name}')
    return name


def wind(name, t, amplitude=.032):
    if name == 'legacy':
        return amplitude if 6. <= t % 12 < 6.4 else 0.
    if name not in WIND_CASES + BARO_CASES or t < 5.:
        return 0.
    gust = float(6. <= t % 12 < 6.55) - float(11. <= t % 12 < 11.6)
    return amplitude * (gust + .38*sin(1.7*t) + .16*sin(4.2*t))


def camera_off(name, t):
    return name in ('blackout', 'wind_blackout', 'combined', *BARO_CASES) and 8. <= t % 18 < 10.


def gps_off(name, t):
    return name in ('sensors', 'wind_gps', 'wind_sensors', 'combined', *BARO_CASES) and 6. <= t % 18 < 7.5


def noisy(name, t):
    return name in ('sensors', 'wind_noise', 'wind_sensors', 'combined', *BARO_CASES) and 5. <= t % 18 < 11.


def baro_reading(name, t, value):
    # Perturb only the output, never the noise stream or the filter model.
    if name == 'baro_loss' and gps_off(name, t):
        return None
    if name == 'baro_step' and 6. <= t % 18 < 11.:
        return value + .40
    return value
