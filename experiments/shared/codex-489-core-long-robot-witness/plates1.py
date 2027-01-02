"""Two rim pinches, live cup-to-tool compensation, vertical release."""
from long487 import LEFT, RIGHT, WHITE, YELLOW
from motion489 import UP


def program(arm):
    for start, mug, plate, centre in [(0, YELLOW, LEFT, -.010), (246, WHITE, RIGHT, .008)]:
        initial = arm.pos(mug)
        rim, _ = arm.rim(mug, .024)
        yield from arm.pick(mug, start)
        goal = arm.pos(plate) + [0, centre, 0]
        goal[2] = initial[2]
        def place():
            return goal + arm.offset(mug, rim-initial)
        yield from arm.move('carry', start+182, lambda: place()+.150*UP, 1)
        yield from arm.move('lower', start+209, lambda: place()+.016*UP, 1)
        hold = arm.aim.copy()
        yield from arm.move('release', start+222, hold, -1)
        yield from arm.move('retreat', start+246, hold+.130*UP, -1)
    yield from arm.move('clear', 520, arm.aim.copy(), -1)
