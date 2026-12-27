"""Middle and bottom drawers only: rolled side approach and a limited aperture."""
import numpy as np

from dev155 import art, need
from motion155 import N, DOWN, Z, rotate


def knots(op, side, h, q, high):
    middle = op.endswith('_middle')
    angle = 1.22 if middle else .81
    f = np.array([0., side, 0.])
    grip = rotate([1., 0., 0.], side*angle) @ DOWN @ rotate([1., 0., 0.], -.22)
    bar = h-np.array([.009, 0., 0.])
    if op.startswith('open_'):
        # Hold a narrow aperture during approach. No simulator or joint writes.
        touch = bar + (.006 if middle else .003)*f - (.001 if middle else .006)*Z
        out = touch-(q+.159)*f
        a = 4 if middle else 5
        return [
            (40, high, DOWN, -1),
            (40+a, high, grip, 1),
            (81, touch-.059*f+.021*Z, grip, 0),
            (102, touch, grip, 0),
            (124, touch, grip, 1),
            (204, out, grip, 1),
            (212-a, out, grip, -1),
            (221, out, grip, 0),
            (239, out-.041*f+.025*Z, grip, 0),
            (270, high, DOWN, -1),
        ]
    touch = bar-.018*f+.006*Z
    pushed = touch+(.018-q)*f
    return [
        (45, high, DOWN, 1),
        (90, touch-.035*f+.025*Z, grip, 1),
        (111, touch, grip, 1),
        (190, pushed, grip, 1),
        (201, pushed, grip, 1),
        (223, pushed-.061*f+.031*Z, grip, 1),
        (270, high, DOWN, -1),
    ]


def targets(op, side, row, start):
    j = art.axis(op)
    need(j in (1, 2), 'only center and lower controls change')
    m = row['marks']
    h = np.array(m['handles'][j])
    high = h.copy()
    high[1] -= side*.080
    high[2] = m['knob'][2]+.295
    plan = knots(op, side, h, row['state']['q30'][j], high)
    need(plan[-1][0] == N-10, 'withdrawal')
    plan.append((N, *plan[-1][1:]))
    prev, a = 0, start
    for end, b, rot, grip in plan:
        need(end > prev, 'non-monotone time')
        for k in range(1, end-prev+1):
            yield a+(b-a)*(k/(end-prev)), rot, grip
        prev, a = end, b
