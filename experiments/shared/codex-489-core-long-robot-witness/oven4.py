"""Narrow, supported release: shepherd the upper rim into the shelf rather than backing out."""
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
    yield from arm.move('cross', 190, lambda: world(-.042,-.169,.152)+arm.offset(WHITE,rim-initial), 1)
    yield from arm.move('tilt', 220, world(-.042,-.189,.084), 1, pitch(.66) @ face)
    yield from arm.move('insert-tilted', 241, world(-.042,-.143,.082), 1)
    yield from arm.move('rest', 247, world(-.042,-.143,.080), 1)
    # Relieve the grip for four commands. Pitch the now unloaded palm back;
    # sweep the lower finger up behind the lip instead of pulling out the inner finger.
    yield from arm.move('ease', 251, world(-.042,-.141,.082), -1)
    yield from arm.move('follow-rim', 274, world(-.042,-.085,.110), 0, pitch(1.23) @ face)
    # At the shelf, open fully while lowering instead of closing the jaws on the rim again.
    yield from arm.move('unload', 288, world(-.042,-.083,.102), -1)
    yield from arm.move('release', 299, world(-.042,-.082,.100), -1)
    yield from arm.move('clear', 320, world(-.042,-.168,.101), -1)
    yield from arm.move('exit', 344, world(-.042,-.209,.174), 1, pitch(.48) @ face)
    yield from arm.move('up', 368, world(-.042,-.210,.265), 1, face)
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
