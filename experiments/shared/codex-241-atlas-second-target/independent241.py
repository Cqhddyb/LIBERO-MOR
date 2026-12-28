"""Tick-by-tick cross-check, separate from the reporter's substring search. Valid packets only."""


def recount(packet):
    ticks = packet['ticks']
    labels = list(packet['targets'])
    counts = dict.fromkeys(labels, 0)
    placed = dict.fromkeys(labels)
    hits = {k: set() for k in labels}
    both = {k: set() for k in labels}
    windows = {k: set() for k in labels}
    for t in range(1, ticks+1):
        for k in labels:
            item = packet['targets'][k]
            finger = int(item['fingers'][t-1])
            atom = int(item['goal'][t-1])
            if finger:
                hits[k].add(t)
            if finger == 3:
                both[k].add(t)
            if atom & 1 and atom & 2 and not finger:
                counts[k] += 1
            else:
                counts[k] = 0
            if counts[k] == 10 and placed[k] is None:
                placed[k] = t
                windows[k].update(range(t-9, t+1))
    end = {k: v >= 10 for k, v in counts.items()}
    a,b = labels
    if placed[a] == placed[b]:
        return dict(order='none' if placed[a] is None else 'tie', first=placed, end=end, follow=None)
    if placed[a] is None or (placed[b] is not None and placed[b] < placed[a]):
        a,b = b,a
    boundary = placed[a]
    later = set(range(boundary+1, ticks+1))
    post = later & hits[b]
    two = later & both[b]
    sustained = any({i,i-1,i-2} <= two for i in post)
    placed_later = placed[b] is not None
    stage = None
    if later:
        stage = 'no_touch'
        if post:
            stage = 'touch_only'
        if sustained:
            stage = 'bilateral3_only'
        if placed_later:
            stage = 'placed'
    # The streak present on the boundary must remain unbroken until its confirmation.
    crossing = boundary in windows[b]
    info = dict(leader=a, other=b, remaining=len(later), stage=stage,
                touched_by_boundary=bool(hits[b]-later), never_touched=not hits[b],
                touched_after=bool(post) if later else None, bilateral3_after=sustained if later else None,
                leader_recontact=bool(later & hits[a]) if later else None,
                second_confirmed=placed_later, straddles_boundary=crossing)
    return dict(first=placed, end=end, order='unique', follow=info)
