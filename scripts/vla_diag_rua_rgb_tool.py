"""A tiny reference/current RGB tool. Inputs are public observation bytes, never robot state."""
from hashlib import sha256

SIZE = 256*256*3
MAX = 255000


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(x):
    need(type(x) is int and 0 <= x <= MAX, 'expected 0..255000 integer RGB change')
    return x


def measure(reference, current):
    """Whole-image MAE in thousandths of one intensity step, ties rounded up."""
    need(all(type(x) is bytes and len(x)==SIZE for x in (reference,current)), 'expected RGB8 256x256')
    delta = sum(abs(x-y) for x,y in zip(reference,current))
    return (delta*1000 + SIZE//2)//SIZE


class Readings:
    """A read-through cache by exact frame content, not camera name, slot, or time."""
    def __init__(self):
        self.values = {}
        self.requests = 0

    def get(self,reference,current):
        need(all(type(x) is bytes and len(x)==SIZE for x in (reference,current)), 'malformed frame')
        key = tuple(sha256(x).hexdigest() for x in (reference,current))
        if key not in self.values:
            self.values[key] = measure(reference,current)
        self.requests += 1
        return self.values[key]


def fit(high,low):
    """Fit only on *other* surfaces. Same number of labeled observations per class."""
    need(len(high)==len(low)>0 and not len(high)%2, 'incomplete calibration')
    def twice_median(seq):
        values = sorted(map(validate,seq))
        i = len(seq)//2
        return values[i-1]+values[i]
    hi,lo = twice_median(high),twice_median(low)
    need(hi>lo,'calibration incompatible with preregistered direction')
    # Values are integral: v > floor((hi+lo)/4) iff 4*v > hi+lo, including ties.
    return dict(n=len(high)+len(low),twice_high=hi,twice_low=lo,cut=(hi+lo)//4)


def raised(reading,cut):
    return validate(reading)>validate(cut)


def augment(question,reading,cut):
    """The same template in both arms. Does not receive a label, tick, object ID or role."""
    validate(reading)
    validate(cut)
    divider = '\nStatement: '
    need(type(question) is str and question.count(divider)==1,'ambiguous statement')
    help_line = (f'\nFront RGB change tool: reading = {reading}. Calibration from other examples: '
                 f'a reading greater than {cut} suggests the object is raised well above its original height; '
                 'otherwise it suggests the object is close to its original height.')
    return question.replace(divider,help_line+divider)
