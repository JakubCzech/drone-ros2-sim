"""Regression limits for six fixed seed/controller pairs, separate from the sweep."""
from math import isfinite


def gate(rows):
    expected = {(seed, name) for seed in (300, 301) for name in ('pid', 'lqr', 'mpc')}
    if len(rows) != len(expected) or {(r['seed'], r['controller']) for r in rows} != expected:
        raise ValueError('Missing or duplicated control trial')
    for r in rows:
        finite = all(isfinite(r[key]) for key in ('score', 'alt_rmse', 'range_rmse', 'nav_rmse',
                                                   'min_distance', 'follow_fraction', 'peak_speed'))
        if (not finite or r['violation'] or r['alt_rmse'] > .25 or r['min_distance'] < 3
                or r['follow_fraction'] < .6 or r['range_rmse'] > 1. or r['peak_speed'] > 2.5):
            raise ValueError(f'Regression in {r}')
