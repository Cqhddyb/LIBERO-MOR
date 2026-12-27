"""Final development change: try a closed-finger hook above the bar, not a pinch across it."""
import numpy as np

from dev155 import art, need
from motion155 import N, DOWN, Z, rotate


def targets(op, side, row, start):
    need(op in ('open_middle', 'open_bottom'), 'unchanged control')
    m = row['marks']
    j = art.axis(op)
    h = np.array(m['handles'][j])
    high = h.copy()
    high[1] -= side*.080
    high[2] = m['knob'][2]+.295
    f = np.array([0., side, 0.])
    grip = rotate([1., 0., 0.], side*.69) @ DOWN @ rotate(Z, -1.55)
    touch = h+.013*f+.013*Z
    out = touch-(row['state']['q30'][j]+.159)*f
    plan = [
        (41, high, DOWN, 1),
        (81, touch-.043*f+.032*Z, grip, 1),
        (102, touch-.003*f+.014*Z, grip, 1),
        (116, touch, grip, 1),
        (205, out, grip, 1),
        (213, out, grip, 1),
        (230, out-.004*f+.041*Z, grip, 1),
        (270, high, DOWN, -1),
        (N, high, DOWN, -1),
    ]
    prev, a = 0, start
    for end, b, rot, grip in plan:
        need(end > prev, 'non-monotone time')
        for k in range(1, end-prev+1):
            yield a+(b-a)*(k/(end-prev)), rot, grip
        prev, a = end, b
