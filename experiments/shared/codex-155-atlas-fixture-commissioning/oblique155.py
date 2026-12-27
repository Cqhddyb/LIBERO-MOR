"""Approach diagonally from the arm side. Avoid the protruding upper bar."""
import numpy as np

from dev155 import art, need
from motion155 import N, DOWN, Z, rotate


def knots(op, side, h, q, high):
    f = np.array([0., side, 0.])
    bar = h-np.array([.008, 0., 0.])
    if op == 'close_bottom':
        # Keep the broad face of the wrist parallel to the drawer front.
        grip = rotate([1., 0., 0.], side*.58) @ DOWN @ rotate(Z, -1.35)
        touch = bar-.018*f+.008*Z
        pushed = touch+(.017-q)*f
        return [
            (45, high, DOWN, 1), (90, touch-.036*f+.018*Z, grip, 1),
            (113, touch, grip, 1), (191, pushed, grip, 1), (201, pushed, grip, 1),
            (224, pushed-.067*f+.035*Z, grip, 1), (270, high, DOWN, -1),
        ]
    middle = op == 'open_middle'
    need(middle or op == 'open_bottom', 'unchanged action')
    angle, yaw = (1.47, .28) if middle else (.91, .87)
    grip = rotate(Z, -side*yaw) @ rotate([1., 0., 0.], side*angle) @ DOWN
    reach = .007 if middle else .004
    touch = bar+reach*f-(.001 if middle else .004)*Z
    out = touch-(q+.159)*f
    back = grip[:, 2]
    narrow = 3 if middle else 5
    return [
        (40, high, DOWN, -1), (40+narrow, high, grip, 1),
        (82, touch-.059*back, grip, 0), (104, touch, grip, 0),
        (125, touch, grip, 1), (205, out, grip, 1),
        (213-narrow, out, grip, -1), (222, out, grip, 0),
        (240, out-.045*back, grip, 0), (270, high, DOWN, -1),
    ]


def targets(op, side, row, start):
    j = art.axis(op)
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
