"""Derive requested-object scores from observed events, not environment done."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'codex-016'))
from release_scores import release_scores


def first(flags, n=1):
    count = 0
    for t, flag in enumerate(flags,1):
        count = count+1 if flag else 0
        if count == n:
            return t
    return None


def score(values, contacts, target):
    """Target-relative flags from 007. First times are one-based autonomous steps."""
    assert len(values) == len(contacts) >= 10
    goal = [bool(v & 32) for v in values]
    for v,mask in zip(values,contacts,strict=True):
        assert bool(v & 2) == (target in mask) and bool(v & 64) == (bool(v & 32) and not mask)
        assert all(k and type(m) is int and m in (1,2,3) for k,m in mask.items())
    out = release_scores(goal[-10:], contacts[-10:], target=target, allowed_receivers={'basket_1'})
    strict = [g and not m for g,m in zip(goal,contacts,strict=True)]
    relaxed = [g and not (m.keys()-{'basket_1'}) for g,m in zip(goal,contacts,strict=True)]
    t = first(strict,10)
    followed = t is not None and t+20 <= len(goal)
    assert out['strict'] == all(strict[-10:]) and out['relaxed'] == all(relaxed[-10:])
    other = [bool(m.keys()-{target,'basket_1'}) for m in contacts]
    out.update(strict_first=t, relaxed_first=first(relaxed,10), followed=followed,
               strict20=all(strict[t:t+20]) if followed else None,
               relaxed20=all(relaxed[t:t+20]) if followed else None,
               inside20=all(goal[t:t+20]) if followed else None,
               any_later_strict_loss=not all(strict[t:]) if t else None,
               outside_after_strict=not all(goal[t:]) if t else None,
               endpoint_strict_loss=not out['strict'] if t else None,
               basket_only_steps=sum(set(m)=={'basket_1'} for m in contacts),
               other_steps=sum(other), other_total3=sum(other)>=3, other_run3=first(other,3) is not None)
    for i,name in enumerate(('near','touch','grasp','lift','carry','inside')):
        out[name+'_first'] = first(v & (1<<i) for v in values)
    return out


def summarize(rows):
    result = {}
    for arm in ('E0','E1','E4-static'):
        result[arm] = {}
        for slot in ('all','Slot_A','Slot_B'):
            sample = [r['arms'][arm] for r in rows if slot in ('all',r['slot'])]
            if arm == 'E4-static':
                sample = [r for r in sample if r['confirmed']]
            scores = [r['score'] for r in sample]
            total = dict(n=len(scores))
            for name in ('grasp','lift','carry','inside','strict','relaxed'):
                total[name+'_ever'] = sum(s[name+'_first'] is not None for s in scores)
            for name in ('strict','relaxed','relaxed_only','followed','inside20','strict20','relaxed20',
                         'any_later_strict_loss','outside_after_strict','endpoint_strict_loss','other_total3','other_run3'):
                total[name] = sum(s[name] is True for s in scores)
            total['basket_only_any'] = sum(s['basket_only_steps']>0 for s in scores)
            result[arm][slot] = total
    return result
