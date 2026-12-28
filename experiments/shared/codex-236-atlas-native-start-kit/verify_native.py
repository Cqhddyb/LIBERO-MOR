"""Verify a trusted Atlas Native kit, or check measured pre-policy inputs.

Python 3.10+, standard library. Supply the published SHA-256 of index.json
from outside the kit. No inference or simulator is run. The kit and the
input ledger are for the evaluator only, never for a policy or its tools.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

VERSION = 'atlas-native-starts-v1'
CAMERAS = ('agentview', 'robot0_eye_in_hand')


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',',':'), allow_nan=False).encode()


def unique(pairs):
    d = dict(pairs)
    need(len(d)==len(pairs), 'duplicate JSON key')
    return d


def load(data):
    return json.loads(data, object_pairs_hook=unique)


def digest(data):
    return sha256(data).hexdigest()


def capture(bddl, seed, states, pictures):
    """Hash the measured bytes, not identifiers copied out of request.json.

    states: iterable of exactly 30 flattened, little-endian float64 state byte strings.
    pictures: dict with two raw 256x256x3 uint8 RGB byte strings before any model transforms.
    """
    need(type(bddl) is bytes and bddl and type(seed) is int,'missing episode or invalid seed')
    stream = sha256()
    n, width, last = 0, None, None
    for state in states:
        n += 1
        need(n<=30 and type(state) is bytes and len(state)>0 and not len(state)%8 and
             width in (None,len(state)), 'wrong state count or width')
        width, last = len(state), state
        stream.update(state)
    need(n==30 and type(pictures) is dict and set(pictures)==set(CAMERAS) and
         all(type(x) is bytes and len(x)==256*256*3 for x in pictures.values()), 'missing tick or image')
    return dict(bddl=digest(bddl), seed=seed, trace=stream.hexdigest(), end=digest(last),
                rgb={cam:digest(pictures[cam]) for cam in CAMERAS})


def admit(record, actual):
    """Call from a trusted evaluator after verify(), before the first policy call."""
    task, expected = record['task'], record['expected']
    need(type(actual) is dict and set(actual)==set(expected), 'missing or unexpected input field')
    need(type(actual['seed']) is int and type(actual['rgb']) is dict and set(actual['rgb'])==set(CAMERAS)
         and all(type(h) is str and len(h)==64 for h in (actual['bddl'],actual['trace'],actual['end'],
                                                            *actual['rgb'].values())), 'expected digests, not raw inputs')
    for k in ('bddl','seed','trace','end','rgb'):
        need(encode(actual[k])==encode(expected[k]), 'different '+k+' at '+task['request_id'])
    return task['instruction']


def verify(root, pin):
    """Verify exact archive members and metadata; return the roster, not a policy score."""
    def member(name):
        p = root/name
        need(not p.is_symlink() and not p.parent.is_symlink() and p.is_file()
             and p.resolve(strict=True)==p.absolute(), 'missing or linked member: '+name)
        return p.read_bytes()
    root = Path(root).absolute()
    need(root.is_dir() and not root.is_symlink(), 'missing or linked kit')
    raw = member('index.json')
    need(digest(raw)==pin,'index does not match the external pin')
    index = load(raw)
    need(index['schema']==VERSION and digest(member('verify_native.py'))==index['verifier'], 'wrong verifier')
    names = {'index.json','verify_native.py'}
    result = {}
    for i, item in enumerate(index['entries']):
        directory = f'{i:04d}'
        need(item['path']==directory,'unexpected path')
        request, scene = directory+'/request.json',directory+'/episode.bddl'
        names.update((directory,request,scene))
        raw = member(request)
        need(digest(raw)==item['record'],'different request metadata')
        record = load(raw)
        task, expected = record['task'],record['expected']
        key = task['request_id']
        need(key==item['request'] and key not in result and task['seed']==expected['seed'] and
             digest(member(scene))==task['bddl_sha256']==expected['bddl'], 'episode identity mismatch')
        result[key] = record
    need(len(result)==index['counts']['requests'] and {p.relative_to(root).as_posix() for p in root.rglob('*')}==names,
         'incomplete inventory or unexpected archive members')
    return result


def check_ledger(roster, observations):
    """One independently measured input record per request, in any order."""
    need(type(observations) is list and len(observations)==len(roster)>0,'incomplete ledger')
    seen = set()
    for row in observations:
        need(type(row) is dict and set(row)=={'request','actual'} and type(row['request']) is str and
             row['request'] in roster and row['request'] not in seen,'unexpected or repeated request')
        seen.add(row['request'])
        admit(roster[row['request']],row['actual'])
    return len(seen)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('--pin',required=True)
    p.add_argument('--observed',type=Path,help='measured JSON ledger written by the evaluator')
    a = p.parse_args()
    roster = verify(a.directory,a.pin)
    checked = check_ledger(roster,load(a.observed.read_bytes())) if a.observed else None
    print(json.dumps(dict(index=a.pin,files_for_requests=len(roster),verified_inputs=checked,score=None)))
