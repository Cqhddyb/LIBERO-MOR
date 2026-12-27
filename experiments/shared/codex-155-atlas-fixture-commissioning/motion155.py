"""Privileged fixture commissioning only. All motion must use the unmodified normalized OSC input."""
from __future__ import annotations

from math import cos, sin
import numpy as np

from dev155 import art, need

N = 280
DOWN = np.array([[0., 1., 0.], [1., 0., 0.], [0., 0., -1.]])
Z = np.array([0., 0., 1.])


def rotate(axis, angle):
    x, y, z = axis
    a = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    return np.eye(3) + sin(angle)*a + (1.-cos(angle))*(a @ a)


def opening(side, handle, q, high):
    # Present the two pads above and below the narrow horizontal bar.
    forward = np.array([0., side, 0.])
    grip = rotate([1., 0., 0.], side*1.31) @ DOWN
    touch = handle + forward*.003
    pull = touch - forward*(q+.159)
    return [
        (40, high, DOWN, -1),
        (81, touch-forward*.065, grip, -1),
        (103, touch, grip, -1),
        (124, touch, grip, 1),
        (204, pull, grip, 1),
        (222, pull, grip, -1),
        (240, pull-forward*.043, grip, -1),
        (270, high, DOWN, -1),
    ]


def closing(side, handle, q, high):
    # Push the projecting bar with closed fingers, avoiding a pinch at the limit.
    forward = np.array([0., side, 0.])
    touch = handle - forward*.020
    push = touch + forward*(.012-q)
    return [
        (45, high, DOWN, 1),
        (90, touch-forward*.036, DOWN, 1),
        (107, touch, DOWN, 1),
        (186, push, DOWN, 1),
        (198, push, DOWN, 1),
        (221, push-forward*.065, DOWN, 1),
        (270, high, DOWN, -1),
    ]


def turn(op, pivot, basis, high):
    # The raised fin lies along the button's local y; close across local x.
    grip = np.column_stack((basis[:, 0], -basis[:, 1], -Z))
    finish = rotate(Z, .97 if op == 'on' else -.22) @ DOWN
    touch = pivot + .026*Z
    return [
        (42, high, DOWN, -1),
        (83, touch+.052*Z, grip, -1),
        (107, touch, grip, -1),
        (126, touch, grip, 1),
        (193, touch, finish, 1),
        (202, touch, finish, 1),
        (217, touch, finish, -1),
        (235, touch+.061*Z, finish, -1),
        (270, high, DOWN, -1),
    ]


def targets(op, side, row, start):
    m = row['marks']
    j = art.axis(op)
    if j == 3:
        pivot = np.array(m['knob'])
        knots = turn(op, pivot, np.array(m['knob_basis']), pivot+.285*Z)
    else:
        h = np.array(m['handles'][j])
        high = h.copy()
        high[1] -= side*.080
        high[2] = m['knob'][2]+.295
        fn = opening if op.startswith('open_') else closing
        knots = fn(side, h, row['state']['q30'][j], high)
    need(knots[-1][0] == N-10, 'missing withdrawal window')
    knots.append((N, *knots[-1][1:]))
    prev, a = 0, start
    for end, b, rot, grip in knots:
        need(end > prev, 'non-monotone time')
        for k in range(1, end-prev+1):
            yield a + (b-a)*(k/(end-prev)), rot, grip
        prev, a = end, b


def limited(vec, limit):
    return vec*(limit/max(float(np.linalg.norm(vec)), limit))


def command(target, tcp):
    p, goal, grip = target
    actual, current = tcp
    need(np.isfinite(actual).all() and np.isfinite(current).all(), 'invalid tcp')
    dr = goal @ current.T
    skew = dr-dr.T
    axis = np.array([skew[2, 1], skew[0, 2], skew[1, 0]])/2
    need(np.trace(dr) > -.999999, 'antipodal orientation')
    u = np.r_[limited(1.8*(p-actual), .032)/.05, limited(1.45*axis, .18)/.5, grip].astype('<f4')
    need(u.shape == (7,) and np.isfinite(u).all() and np.abs(u).max() <= 1, 'invalid normalized action')
    return u
