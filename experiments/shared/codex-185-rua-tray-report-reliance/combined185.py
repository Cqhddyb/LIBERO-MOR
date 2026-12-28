"""One process answers the complete baseline and report grid; no borrowing other workers' labels."""
from functools import lru_cache

import exam185 as x
from exam185 import encode, held, need, panel, sha, tree
from panel185 import parse

VERSION = 'rua-tray-combined-reports-v1'


@lru_cache(None)
def frozen():
    a,q = held.panel.frozen()
    b,r = panel.frozen()
    need(q.keys().isdisjoint(r) and len(q)==222 and len(r)==432,'overlapping question banks')
    return dict(version=VERSION,baseline=held.PIN,report=x.PIN,pilot=held.session.keys('all'),
                rest=x.session.keys('all'),inputs=a['inputs']|b['inputs']),q|r


def packet(key,images):
    return panel.base.p.packet(key,images,frozen())


def combine(before,after):
    need(before.keys()==set(held.session.keys('all')) and after.keys()==set(x.session.keys('all')),
         'complete baseline and detector panel required')
    return dict(version=VERSION,roster=joint().pin,answers=before|after)


def score(answers):
    spec = frozen()[0]
    need(type(answers) is dict and answers.keys()==spec['inputs'].keys(),'missing or extra question')
    before,after = ({k:answers[k] for k in spec[group]} for group in ('pilot','rest'))
    result = panel.score(after,before)
    base = held.panel.score(before)
    for key,group in dict(result['splits'],transfer=result['transfer']).items():
        prev = (base['transfer'] if key=='transfer' else base['splits'][key])['rgb']
        original = group['scores']['original']
        need(all(original[v]==prev['action'][v] for v in ('correct','invalid','both_orders','complete_pairs')) and
             original['both_requests']==prev['both_requests'] and original['both_packages']==prev['action']['both_images'],
             'baseline scoring discrepancy')
    return dict(version=VERSION,roster=joint().pin,questions=len(answers),held=base,reports=result)


@lru_cache(None)
def joint():
    import sys
    return x.ReportSession(sys.modules[__name__],sha(encode(frozen()[0])))
