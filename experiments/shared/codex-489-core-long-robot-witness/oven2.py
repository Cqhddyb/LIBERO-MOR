"""Second insertion: lean wrist away from lintel, then close from above the distractor."""
from math import cos, sin
import numpy as np
from long487 import WHITE, REGION, OV
from motion489 import UP


def pitch(angle):
    return np.array([[1,0,0],[0,cos(angle),-sin(angle)],[0,sin(angle),cos(angle)]])


def route(arm):
    site = arm.m.site(REGION).id
    frame = arm.d.site_xmat[site].reshape(3, 3).copy()
    base = arm.d.site_xpos[site].copy() - frame @ [0., .01, .096]
    def world(x, y, z):
        return base + frame @ [x, y, z]
    def door():
        return float(arm.d.qpos[arm.m.jnt_qposadr[arm.m.joint(OV+'_microjoint').id]])
    rim, face = arm.rim(WHITE, .024)
    initial = arm.pos(WHITE)
    yield from arm.pick(WHITE, 0)
    yield from arm.move('cross', 190, lambda: world(-.04,-.19,.152)+arm.offset(WHITE,rim-initial), 1)
    yield from arm.move('tilt', 220, world(-.04,-.218,.084), 1, pitch(.66) @ face)
    yield from arm.move('insert-tilted', 249, world(-.04,-.131,.084), 1)
    yield from arm.move('rest', 257, world(-.04,-.131,.084), 1)
    yield from arm.move('release', 268, world(-.04,-.139,.087), -1)
    yield from arm.move('clear', 285, world(-.04,-.178,.144), -1)
    yield from arm.move('align', 298, world(-.04,-.224,.133), 1, pitch(.88) @ face)
    yield from arm.move('push-ready', 310, world(-.04,-.206,.069), 1)
    yield from arm.move('push', 337, world(-.04,-.093,.069), 1)
    yield from arm.move('withdraw', 350, world(-.04,-.190,.092), 1)
    yield from arm.move('up', 368, world(-.04,-.210,.265), 1, face)
    def handle(theta, z):
        return world(-.1725 + .228*cos(theta)+.076*sin(theta),
                     -.088 + .228*sin(theta)-.076*cos(theta), z)
    a = door()-.23
    side = arm.face([1.,0.,0.])
    yield from arm.move('above-door', 399, handle(a, .265), 1, side)
    yield from arm.move('behind-handle', 416, handle(a, .155), 1)
    for j in range(1, 72):
        yield from arm.move('sweep', 416+j, handle(a + (.076-a)*j/71, .155), 1)
    yield from arm.move('seat', 491, arm.aim.copy(), 1)
    yield from arm.move('detach', 505, handle(-.23, .155), 1)
    yield from arm.move('home', 520, handle(-.23, .251), 1)


def program(arm):
    # Annotate the private servo log with *preceding* contacts. Not used for actions or scoring.
    for act in route(arm):
        pairs = set()
        for point in arm.d.contact:
            names = tuple(arm.m.body(arm.m.geom_bodyid[g]).name or 'world' for g in (point.geom1,point.geom2))
            if any(k.startswith(('robot','gripper','microwave')) for k in names):
                pairs.add(':'.join(sorted(names)))
        arm.phase = arm.phase.split('|',1)[0] + '|' + ','.join(sorted(pairs))
        yield act
