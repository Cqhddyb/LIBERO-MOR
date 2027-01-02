"""Front-wall pickup, transfer above distractor, insertion and handle push."""
import numpy as np
from math import cos, sin
from long487 import WHITE, REGION, OV
from motion489 import UP


def program(arm):
    site = arm.m.site(REGION).id
    frame = arm.d.site_xmat[site].reshape(3, 3).copy()
    base = arm.d.site_xpos[site].copy() - frame @ [0., .01, .096]
    def world(x, y, z):
        return base + frame @ [x, y, z]
    def door():
        return float(arm.d.qpos[arm.m.jnt_qposadr[arm.m.joint(OV+'_microjoint').id]])
    initial = arm.pos(WHITE)
    rim, _ = arm.rim(WHITE, .024)
    yield from arm.pick(WHITE, 0)
    def held(y, z):
        return world(-.038, y, z) + arm.offset(WHITE, rim-initial)
    yield from arm.move('cross', 189, lambda: held(-.174, .152), 1)
    yield from arm.move('entry', 219, lambda: held(-.151, .041), 1)
    yield from arm.move('shelf', 248, lambda: held(-.073, .034), 1)
    pt = arm.aim.copy()
    yield from arm.move('release', 260, pt, -1)
    yield from arm.move('clear', 275, pt+.067*UP, -1)
    yield from arm.move('back', 290, world(-.038, -.195, .170), 1)
    yield from arm.move('push-ready', 305, world(-.038, -.193, .070), 1)
    yield from arm.move('push', 331, world(-.038, -.102, .070), 1)
    yield from arm.move('withdraw', 346, world(-.038, -.190, .115), 1)
    yield from arm.move('up', 365, world(-.038, -.204, .270), 1)
    def handle(theta, z):
        return world(-.1725 + .2375*cos(theta)+.084*sin(theta),
                     -.088 + .2375*sin(theta)-.084*cos(theta), z)
    a = door()-.15
    yield from arm.move('above-door', 397, handle(a, .270), 1)
    yield from arm.move('behind-handle', 417, handle(a, .126), 1)
    for j in range(1, 69):
        yield from arm.move('sweep', 417+j, handle(a + (.076-a)*j/68, .126), 1)
    yield from arm.move('seat', 490, arm.aim.copy(), 1)
    yield from arm.move('detach', 506, handle(-.26, .126), 1)
    yield from arm.move('home', 520, handle(-.26, .251), 1)
