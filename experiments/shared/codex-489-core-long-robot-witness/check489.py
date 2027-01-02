"""Independent set arithmetic on the small public receipts, not a new physics replay."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from proof489 import HERE, CUPS, OVEN, PLATES, WHITE, YELLOW, LEFT, RIGHT, OV, digest, encode, check, review, read

PINS = {
    'plates1-dev':'928794a289a3e1f795402a65e0b6559913220b6b556e030dd70348ce523e798f',
    'plates1-test':'a596f735b4e8093b980a9fcc068bae1dca3c3b97030ea664fdb730abf7037d38',
    'oven2-dev':'182ec909800203790bb258cf4e76261de7ec51e29498d8a5d99d6d63e8d6ecc1',
    'oven1-dev':'5390e603993432ebddd32bb303dd78e7136743c6ad62d40068e7575f09d093f6',
    'oven3-dev':'0862e524c120ae3ced1eb3426c2026d0dde9a29e10f5b5fde921bc5d7a91a216',
    'oven4-dev':'f306526b8837f86ec18ec36910cb045de63ed743d87d0d12faad004f7844eed8',
    'oven5-dev':'afec8b176ffcca949db4da51eef80351f15f1b7cd6b3a63bfcd3e18287ec8975',
    'oven5-test':'66283eb1007a10fd2cdaca597c279e349f35338e18e2ce023bfae1ce1e318f27',
}


def expand(pairs):
    return {i for start,end in pairs for i in range(start,end+1)}


def streak(series, n=1):
    return {k for k in series if set(range(k-n+1,k+1))<=series}


def head(series):
    return min(series, default=None)


def recount(row):
    events = row['events']
    oven = row['task']==OVEN
    requested, allowed = ({WHITE},{OV}) if oven else ({YELLOW,WHITE},{LEFT,RIGHT})
    tail = set(range(511,521))
    left,right,x,y = map(expand,events['atoms'])
    goal, prev = x&y, left&right
    any_contact, wrong, other, target, pinch = set(),set(),set(),set(),set()
    cups = {}
    for name in set(events['contact'])|set(CUPS):
        a,b = map(expand,events['contact'].get(name,[[],[]]))
        any_contact |= a|b
        if name not in allowed:
            wrong |= a|b
            if name not in requested:
                other |= a|b
        if name in requested:
            target |= a|b
            pinch |= a&b
        if name in CUPS:
            stable = streak(a&b,3)
            upright = expand(events['upright'][name])
            cups[name] = dict(touch=head(a|b), bilateral3=head(stable),
                              loaded35=head(stable&expand(events['raised'][name])),
                              upright_tail=tail<=upright, tilted_steps=520-len(upright))
    good, weak = goal-any_contact, goal-wrong
    first = head(streak(good,10))
    followed = first is not None and first<=500
    score = dict(strict=tail<=good, relaxed=tail<=weak, strict_first=first, relaxed_first=head(streak(weak,10)),
                 followed=followed, strict20=set(range(first+1,first+21))<=good if followed else None,
                 touch_first=head(target), grasp_first=head(streak(pinch,3)),
                 shortcut_first=head(prev), shortcut_strict=tail<=prev-any_contact,
                 goal_first=head(goal), goal_maintained=tail<=goal, other_steps=len(other), other_run3=bool(streak(other,3)))
    def ordered(name, clause):
        k = cups[name]['loaded35']
        return k is not None and k<max(clause,default=0) and cups[name]['upright_tail']
    conjunction = ordered(WHITE,x) if oven else ordered(YELLOW,x) and ordered(WHITE,y)
    detail = dict(cups=cups, first_atoms=list(map(head,[left,right,x,y])),
                  tail_atoms=[tail<=k for k in [left,right,x,y]], loaded_then_subgoal_upright=conjunction,
                  inside_before_close=bool(x and y and min(x)<min(y)) if oven else None)
    check(encode(row['result'])==encode(dict(score=score,detail=detail)), 'independent recount mismatch')
    return score



def contrast(row):
    events = row['events']
    _,_,x,y = map(expand,events['atoms'])
    s = recount(row)
    warning = None
    if row['task']==OVEN:
        warning = not s['other_steps'] and not set(range(511,521))&expand(events['upright'][YELLOW])
    return dict(slot=row['slot'],first_steps=len(x),second_steps=len(y),same_steps=len(x&y),
                disjoint=bool(x and y and not x&y),strict=s['strict'],relaxed=s['relaxed'],follow20=s['strict20'],
                old=s['shortcut_strict'],other3=s['other_run3'],bystander_tilt_without_finger=warning)


def verify():
    rows, attempts = {}, set()
    for label,key in PINS.items():
        data = read(HERE/(label+'.json'))
        check(digest(encode(data))==key, 'receipt drift')
        review(data,label)
        for row in data['rows']:
            identity = row['handover'],row['actions']
            check(identity not in attempts,'duplicate execution')
            attempts.add(identity)
        rows[label] = data['rows']
    return rows


if __name__=='__main__':
    data = verify()
    for name, records in data.items():
        for r in records:
            print(name,contrast(r))
