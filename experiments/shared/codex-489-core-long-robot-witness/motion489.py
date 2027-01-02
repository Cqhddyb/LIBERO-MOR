"""Bounded OSC path primitives. Organizer only: read geometry; yield actions, never set state."""
import numpy as np
from long487 import WHITE, YELLOW, check
from pads487 import raw_index, c

UP = np.array([0., 0., 1.])


def limit(delta, cap):
    return delta * (cap / max(np.linalg.norm(delta), cap))


def action(actual, target, grip):
    xyz, rot = actual
    aim, face = target
    err = face @ rot.T
    skew = (err - err.T) / 2
    axis = np.array([skew[2, 1], skew[0, 2], skew[1, 0]])
    check(np.trace(err) > -.9999, 'ambiguous rotation')
    return np.r_[limit((aim - xyz)*1.85, .032)/.05, limit(axis*1.55, .20)/.5, grip].astype('<f4')


class Arm:
    def __init__(self, env):
        self.m, self.d = env.sim.model._model, env.sim.data._data
        self.site = env.env.robots[0].eef_site_id
        self.start, self.initial = self.tcp()
        ids = raw_index(self.m)
        a, b = [self.d.geom_xpos[ids[i, True]] for i in (1, 2)]
        axis = self.initial.T @ (a-b)
        check(abs(axis[2]) < 1e-5 and .02 < np.linalg.norm(axis) < .12, 'open pads')
        axis[2] = 0
        axis /= np.linalg.norm(axis)
        self.local = np.column_stack((axis, np.cross(UP, axis), UP))
        self.phase = 'start'
        self.n = 0
        self.rot = self.initial
        self.aim = self.start

    def tcp(self):
        return self.d.site_xpos[self.site].copy(), self.d.site_xmat[self.site].reshape(3, 3).copy()

    def pos(self, name):
        return self.d.xpos[self.m.body(name+'_main').id].copy()

    def face(self, axis):
        axis = np.asarray(axis, dtype=float)
        check(abs(axis[2]) < 1.e-5 and np.linalg.norm(axis) > .001, 'not horizontal')
        axis = axis / np.linalg.norm(axis)
        choices = [np.column_stack((x, np.cross(-UP, x), -UP)) @ self.local.T for x in (axis, -axis)]
        return max(choices, key=lambda r: np.trace(r @ self.rot.T))

    def rim(self, name, depth):
        # Both cups have an accessible wall opposite the handle at positive/negative local X.
        ids, _, high = c.collision_boxes(self.m, self.d, name)
        bid = self.m.body(name+'_main').id
        radial = self.d.xmat[bid].reshape(3, 3)[:, 0].copy() * (1 if name == WHITE else -1)
        radial[2] = 0
        radial /= np.linalg.norm(radial)
        p = self.pos(name)
        walls = self.d.geom_xpos[ids] - p
        offset = np.max(walls @ radial)
        check(name in (WHITE, YELLOW) and .045 < offset < .07, 'unexpected cup geometry')
        xyz = p + radial * offset
        xyz[2] = high[2] - depth
        return xyz, self.face(radial)

    def move(self, label, end, aim, grip, rot=None):
        check(self.n < end <= 520, 'invalid segment')
        self.phase = label
        if rot is not None:
            self.rot = rot
        start = self.aim.copy()
        count = end - self.n
        for i in range(1, count+1):
            u = i/count
            alpha = u*u*(3-2*u)
            goal = aim() if callable(aim) else aim
            self.aim = start + (goal-start)*alpha
            self.n += 1
            yield action(self.tcp(), (self.aim, self.rot), grip)

    def pick(self, name, step, depth=.024):
        rim, face = self.rim(name, depth)
        yield from self.move('approach', step+42, rim+.130*UP, -1, face)
        yield from self.move('insert', step+69, rim, -1)
        yield from self.move('settle', step+74, rim, -1)
        yield from self.move('pinch', step+94, rim, 1)
        yield from self.move('lift', step+127, rim+.150*UP, 1)

    def offset(self, mug, nominal):
        # A dropping cup must not pull the arm down into the table.
        offset = self.tcp()[0] - self.pos(mug)
        return nominal + limit(offset - nominal, .025)
