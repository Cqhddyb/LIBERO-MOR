"""A fixed follow-through on acknowledged gripper commands, with no judge access."""
from math import isfinite

if __package__:
    from . import vla_diag_rua_early_return as early
else:
    import vla_diag_rua_early_return as early

DELAY = 20


class Grace:
    """Call once for each acknowledged tick. Reclosing never resets the timer."""
    def __init__(self):
        self.rule = early.Opening()
        self.opened = None
        self.ticks = 0
        self.done = False

    def acknowledge(self,tick,gripper):
        early.require(type(tick) is int and self.ticks+1==tick<=early.N and not self.done and
                      type(gripper) in (int,float) and isfinite(gripper) and -1<=gripper<=1,'bad acknowledgement')
        self.ticks = tick
        if self.opened is None and self.rule.observe(gripper):
            self.opened = tick
        self.done = self.opened is not None and tick==self.opened+DELAY
        return self.done


def boundary(tape):
    """Return the opening tick and the first eligible hand-back (None if too late)."""
    early.validate(tape)
    gate = Grace()
    for tick,cmd in enumerate(tape,1):
        if gate.acknowledge(tick,float(cmd[-1])):
            return gate.opened,tick
    return gate.opened,None


def drive(text,initial,step,tape):
    """Use the same Hybrid control loop, with an acknowledgement-only callback.

    The old loop calls the optional timing hook only after it verifies the
    skill receipt. Here the hook receives solely the last sent gripper value;
    no simulation observations, state, reference timing or future commands.
    """
    gate = Grace()
    sent = []

    def apply(action):
        value = float(action[6])
        obs = step(action)
        if not gate.done:
            sent.append(value)
        return obs

    def acknowledged():
        return gate.acknowledge(len(sent),sent[-1])

    log = early.drive(text,initial,apply,tape,privileged=acknowledged)
    early.require(gate.done and log['skill']==gate.opened+DELAY==len(sent),'incorrect grace period')
    return dict(**log,opening=gate.opened,continued=DELAY)
