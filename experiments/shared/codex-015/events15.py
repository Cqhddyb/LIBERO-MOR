"""One byte per physical step. Stable hold and placement are derived from consecutive frames."""
STEPS = 235
ANY, IN, NEAR, HIGH = 4, 8, 16, 32


def encode(contact, any_contact, inside, near, high):
    assert 0 <= contact <= 3 and (not contact or any_contact)
    return int(contact + ANY*bool(any_contact) + IN*bool(inside) + NEAR*bool(near) + HIGH*bool(high))

EVENTS = ('near','touch','held','lift','regrasp','relift','placed')
WINDOWS = (40,100,200,'end')


def timeline(trace, h):
    """Offsets count steps after the first replan. A release may precede it."""
    assert len(trace) == STEPS and h in (8,10)
    empty = bilateral = clear = 0
    released = False
    first = {}
    snapshots = {}
    for t, bits in enumerate(trace,1):
        contact = bits & 3
        assert 0 <= bits < 64 and (not contact or bits & ANY)
        empty = 0 if contact else empty + 1
        released |= empty >= 3
        if t <= h:
            continue
        bilateral = bilateral+1 if contact == 3 else 0
        clear = clear+1 if bits & IN and not bits & ANY else 0
        held = bilateral >= 3
        lifted = held and bool(bits & HIGH)
        now = dict(near=bool(bits & NEAR), touch=bool(contact), held=held, lift=lifted,
                   regrasp=held and released, relift=lifted and released, placed=clear >= 10)
        for k, active in now.items():
            if active:
                first.setdefault(k,t-h)
        if t-h in WINDOWS or t == STEPS:
            snapshots['end' if t == STEPS else t-h] = dict(first=dict(first), now=now)
    return snapshots
