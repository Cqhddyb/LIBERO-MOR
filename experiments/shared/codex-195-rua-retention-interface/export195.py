"""Export only independently checked events and anonymously bound trial identities."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-194-rua-ordered-learned-skills'))
import card194 as reference
from card194 import encode, need, sha
import vla_diag_rua_retention as api

SOURCE = 'aa370954af1a5c4440c9af275c587856c6dc476fe8a88daba59034abb4d076a1'


def transfer():
    ref = reference.check()
    need(not ref['pending'] and sha(encode(ref))==SOURCE,'missing or changed primary evidence')
    plan = reference.p.locked()[0]
    by_slot = {d['ticket']['slot']:d for group in reference.load().values() for d in group}
    cases,rows = [],[]
    for j,original in enumerate(plan['cases']):
        ids = [x['parent'] for x in original['components']]
        case = dict(start=original['proof'],request=original['native'],targets=ids)
        for i in (2*j,2*j+1):
            arm,d = plan['arms'][i],by_slot[i]
            need(arm['case']==j and arm['key']==d['ticket']['key'],'unregistered transition')
            order = 'reverse' if arm['reverse'] else 'sentence'
            case[order] = arm['key']
            x = d['physical']
            events = {a['parent']:x['dual']['atoms'][a['goal']] for a in original['components']}
            q = d['wire']['queries']
            switches = [b['frame'] for a,b in zip(q,q[1:]) if a['prompt']!=b['prompt']]
            need(switches==[api.CUT] and d['wire']['returned']==len(q),'unknown return boundary')
            rows.append(dict(start=case['start'],arm=case[order],motion=d['replay'],return_tick=switches[0],
                             horizon=d['wire']['ticks'],events=events,
                             end_contact=bool(x['process']['terminal']['terminal_contact_steps'])))
        cases.append(case)
    return dict(schema=api.VERSION,cases=cases),rows,ref


def align(score,ref):
    x = ref['scores']
    def fields(m,left,right):
        return dict(both=m['both'],neither=m['neither'],left_only=m[left],right_only=m[right])
    need((score['cases'],score['starts'])==(ref['verified_pairs'],ref['starts']) and
         score['paired_strict']==fields(x['paired']['strict'],'sentence_only','reverse_only'),'different pairs')
    for order in (*api.ORDERS,'all'):
        a = x['arms'][order]
        counted = dict(n=a['n'],strict=a['counts']['strict'],at_return=a['eligible'],retained=a['retained'],
                       lost=a['lost'],retention=a['retained']/a['eligible'] if a['eligible'] else None,
                       second_final=a['counts']['second_final'],
                       endpoints=fields(a['at_end'],'only_first','only_second'),
                       endpoints_given_first=fields(a['at_end_given_first_local'],'only_first','only_second'))
        need(encode(score['by_order'][order])==encode(counted),'mismatched retention or strict result')


def check(export=None,write=False):
    plan,rows,ref = transfer()
    pin = api.digest(plan)
    score = api.score(plan,pin,rows[::-1])
    align(score,ref)
    expected = api.index(plan)
    for row in rows:
        case,order = expected[row['arm']]
        j = plan['cases'].index(case)
        old = ref['scores']['by_case'][str(j)][order]
        need(api.judge(case,order,row)==dict(at_return=old['first_local'],first=old['first_final'],
             second=old['second_final'],strict=old['strict']),'individual label mismatch')
    result = dict(source=SOURCE,new_motion_trials=0,new_worker_calls=0,score=score)
    target = HERE/'roundtrip.json'
    if write:
        api.write(target,result)
    need(encode(result)==encode(api.read(target)),'interface regression')
    if export is not None:
        export.mkdir(parents=True)
        api.write(export/'plan.json',plan)
        api.write(export/'returns.json',rows)
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path)
    p.add_argument('--write',action='store_true')
    result = check(**vars(p.parse_args()))
    print('public cross-check',api.digest(result))
    print('registration',result['score']['plan'])
    print('motion evidence',result['score']['submitted'])
    print('no new physical trials or worker calls')
