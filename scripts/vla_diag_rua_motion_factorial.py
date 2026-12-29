"""Tabulate four matched binary outcomes. The caller must verify the underlying motion logs."""
from collections import Counter
from itertools import product

ARMS = ('original','xyz','rot','both')
EFFECTS = ('unchanged','xyz_only','rot_only','either_alone','joint_only',
           'cancel_xyz','cancel_rot','cancel_both')
SIGNATURES = tuple(''.join(bits) for bits in product('01',repeat=4))


def pattern(values):
    """Classify by changes relative to the original, never by the total number of passes."""
    if type(values) not in (tuple,list) or len(values)!=4 or not all(type(x) is bool for x in values):
        raise ValueError('four observed Boolean outcomes required; a missing trial is not a failure')
    start,x,r,joint = values
    changes = (x!=start)+2*(r!=start)
    if joint!=start:
        return ('joint_only','xyz_only','rot_only','either_alone')[changes]
    return ('unchanged','cancel_xyz','cancel_rot','cancel_both')[changes]


def panel(rows):
    """One bit per arm at the same request and start. Do not pool sources or scales."""
    if type(rows) is not dict or not rows or any(type(k) is not str or not k.strip() for k in rows):
        raise ValueError('expected a nonempty mapping keyed by matched request')
    signatures = Counter(dict.fromkeys(SIGNATURES,0))
    categories = Counter(dict.fromkeys(EFFECTS,0))
    counts = Counter(dict.fromkeys(ARMS,0))
    cells = {k:{'loss':0,'gain':0} for k in ARMS[1:]}
    interactions = {str(k):0 for k in range(-2,3)}
    for row in rows.values():
        if type(row) is not dict or set(row)!=set(ARMS):
            raise ValueError('incomplete or extra condition')
        values = tuple(row[k] for k in ARMS)
        categories[pattern(values)] += 1
        signatures[''.join(str(int(x)) for x in values)] += 1
        for k,value in row.items():
            counts[k] += int(value)
            if value!=values[0]:
                cells[k]['gain' if value else 'loss'] += 1
        interactions[str(values[3]-values[1]-values[2]+values[0])] += 1
    n = len(rows)
    contrast = sum(int(k)*v for k,v in interactions.items())
    return dict(n=n,ones=dict(counts),changes=cells,patterns=dict(categories),bits=dict(signatures),
                interaction_counts=interactions,interaction_sum=contrast,interaction_per_request=contrast/n)
