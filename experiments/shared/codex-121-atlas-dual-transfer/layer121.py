"""A separate hardware response and render binding. No substitution of individual outcomes."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import re

from gate121 import HERE, base, encode, need, read, report, save, sha

RESPONSE = '3eaf19a0626654b8828d4c24053db78e64c9e639edb8b5259f2c5afe10c0d181'
ORIGINAL = '6f821188b9040c96da5a93ddc4361d983d0bb4b205f99affe7e3f2c8c8d166b2'
ATTEMPT = 'd370dd37bb17b4e9fbcb9519e3f57a683093dc5f2415bddb7c6e60fc9efc713b'
REFERENCE = '1ea121f844a946c9a3c8830fee3f7c350cc2c8f9fce8f2d4ce20ab381e3980e3'


def profile(doc,pin):
    need(sha(encode(doc))==pin and encode(doc)==encode(base.gate.report(doc['rows'],base.gate.NATIVE)),
         'policy hardware profile changed')


def changes(plan,original,other):
    """Require identical reset, geometry, wrist, segmentation and eligibility. Only front RGB may vary."""
    need(encode(other)==encode(report(plan,other['rows'])) and original['pairs']==other['pairs'] and
         original['rejected']==other['rejected'],'admission or visibility drift')
    delta = {}
    for left,right in zip(original['rows'],other['rows'],strict=True):
        new = right['gpu'][0]['rgb']['agentview']
        if left['gpu'][0]['rgb']['agentview']!=new:
            need(re.fullmatch('[0-9a-f]{64}',new) is not None,'camera digest')
            delta[left['start_id']] = new
    need(encode(reconstruct(original,delta))==encode(other),'difference outside the two front views')
    return delta


def reconstruct(original,delta):
    output = deepcopy(original)
    for pair in output['rows']:
        if pair['start_id'] in delta:
            for direction in pair['gpu']:
                direction['rgb']['agentview'] = delta[pair['start_id']]
    return output


def reference():
    from run121 import ADMISSION, dispatch
    plan,original = dispatch()
    aborted = read(HERE/'aborted_attempt.json',ATTEMPT)
    need(aborted==dict(slot=0,key=plan['jobs'][0]['key'],admission=ADMISSION,profile=ORIGINAL),
         'lost original attempt')
    profile(read(HERE/'profile.json'),ORIGINAL)
    profile(read(HERE/'reference_profile.json'),RESPONSE)
    delta = read(HERE/'reference_front.json')
    proof = reconstruct(original,delta)
    need(sha(encode(proof))==REFERENCE and delta==changes(plan,original,proof),'not the verified reference layer')
    return plan,proof


if __name__=='__main__':
    from run121 import dispatch
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--compare',type=Path)
    p.add_argument('--profile',type=Path)
    args = p.parse_args()
    if args.compare:
        plan,original = dispatch()
        other = read(args.compare)
        delta = changes(plan,original,other)
        actual = read(args.profile)
        profile(actual,RESPONSE)
        print('proof',sha(encode(other)),'front differences',len(delta),'pairs',len(other['pairs']))
        save(HERE/'reference_front.json',delta)
        save(HERE/'reference_profile.json',actual)
    else:
        print('reference pairs',len(reference()[1]['pairs']))
