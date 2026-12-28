"""What happened to the other object after a first placement? Evaluator side, Python 3.10+."""
import argparse
import json
from pathlib import Path

VERSION = 'atlas-second-target-v1'
STAGES = ('placed', 'bilateral3_only', 'touch_only', 'no_touch')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate JSON field')
    return obj


def score(packet):
    """Ticks are one-based. Local confirmation uses ten samples, including the current one."""
    require(type(packet) is dict and set(packet) == {'schema', 'ticks', 'targets'} and
            packet['schema'] == VERSION, 'expected an evaluator packet')
    n, targets = packet['ticks'], packet['targets']
    require(type(n) is int and n >= 10 and type(targets) is dict and len(targets) == 2,
            'need a fixed horizon and two distinct targets')
    first, end = {}, {}
    for key, trace in targets.items():
        require(type(key) is str and key.strip() == key and key and type(trace) is dict and
                set(trace) == {'goal', 'fingers'}, 'bad target')
        require(all(type(s) is str and len(s) == n and set(s) <= set('0123') for s in trace.values()),
                'missing or malformed tick')
        local = ''.join('1' if goal == '3' and finger == '0' else '0'
                        for goal, finger in zip(trace['goal'], trace['fingers'], strict=True))
        start = local.find('1' * 10)
        first[key] = None if start < 0 else start + 10
        end[key] = local.endswith('1' * 10)
    confirmed = [k for k in targets if first[k] is not None]
    out = dict(first=first, end=end, order='none', follow=None)
    if not confirmed:
        return out
    if len(confirmed) == 2 and len(set(first.values())) == 1:
        out['order'] = 'tie'
        return out
    lead = min(confirmed, key=first.get)
    other = next(k for k in targets if k != lead)
    t = first[lead]
    fingers = targets[other]['fingers']
    post = fingers[t:]  # index t is tick t+1, never the boundary sample
    touch = post.count('0') != len(post)
    bilateral = '333' in post
    placed = first[other] is not None
    stage = (None if not post else 'placed' if placed else 'bilateral3_only' if bilateral
             else 'touch_only' if touch else 'no_touch')
    out.update(order='unique', follow=dict(
        leader=lead, other=other, remaining=n-t, stage=stage,
        touched_by_boundary=fingers[:t].count('0') != t,
        never_touched=fingers.count('0') == n,
        touched_after=touch if post else None, bilateral3_after=bilateral if post else None,
        leader_recontact=targets[lead]['fingers'][t:].count('0') != len(post) if post else None,
        second_confirmed=placed, straddles_boundary=placed and first[other]-t < 10))
    return out


def example():
    return dict(schema=VERSION, ticks=32, targets={
        'cup':dict(goal='0'*4+'3'*28, fingers='3'*3+'0'*29),
        'bowl':dict(goal='0'*32, fingers='0'*16+'3'*3+'0'*13)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example', action='store_true')
    mode.add_argument('--score', type=Path)
    args = parser.parse_args()
    try:
        result = example() if args.example else score(json.loads(args.score.read_bytes(), object_pairs_hook=unique))
        print(json.dumps(result, sort_keys=True, indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
