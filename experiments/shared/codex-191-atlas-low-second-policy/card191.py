"""Verify worker 2 independently. Join only complete, identical low-workspace panels."""
from __future__ import annotations

import argparse
import plan191 as p
from plan191 import encode, need, read, save, sha
import card190 as original
from card190 import card

PLAN = 'b976dd4d431b7a2c7e20cba576b289915409ac9e9a5d198f9c37f6a931cf6851'
PILOT = '09551d03f4f0bd5fb8b663d7053c38fe28c4964973ad3d137269fe5686c75019'
PREVIOUS = 'b2dad1954c536fcce5068d60ef0bf90070c3373d3ab05e89d27e3f153a0d9618'


def contrast(left,right):
    need(left.keys()==right.keys() and left,'different requests')
    def panel(trials):
        return {k:card.four_way((left[t][0][k],right[t][0][k]) for t in trials) for k in
                (*card.MEASURES,'touch','grasp','ever_strict','other_run3')}
    out = {}
    for label,budget in (('single',280),('dual',560)):
        keys = [t for t in left if t.budget==budget]
        out[label] = dict(all=panel(keys),by_workspace={s:panel([t for t in keys if t.scene.arena==s])
                                                           for s in card.SURFACES})
        out[label]['joint_failure_phase'] = {a:{b:sum(card.phase(left[t][0])==a and card.phase(right[t][0])==b
                                                      for t in keys) for b in card.STAGES} for a in card.STAGES}
    return out


def union(items):
    # The 182 inventory includes legacy starts that are not shared by the two full native panels.
    prior = read(p.first.previous.HERE/'card.json')
    need(sha(encode(prior)+b'\n')==PREVIOUS, 'previous census changed')
    old = prior['scores']['coverage']
    new = card.coverage(list(items))
    # 187 checked disjoint BDDLs, seeds and IDs and equality of the full predicate vocabularies.
    base = p.first.bank
    need(set(base.ARENAS).isdisjoint(card.SURFACES) and old['either']['semantics']==210 and
         len({s.detail(g)['semantic_id'] for s in base.SCENES.values() for g in base.ASSIGNMENTS})==210 and
         len(items)==new['requests']==new['scene_tasks']==240, 'not the registered extension')
    totals = {k:new[k]+old['either'][k] for k in new if k!='semantics'}
    return dict(**totals,semantics=210,added_semantics=0,previous_model_requests=old['model_requests'],
                added_model_requests=2*new['requests'],model_requests=old['model_requests']+2*new['requests'])


def compare(write=False):
    a,left = original.recount()
    b,right = original.recount(p,PLAN,PILOT)
    need(not a['missing'] and not b['missing'] and len(left)==len(right)==240, 'incomplete panels')
    doc = dict(schema='atlas-low-paired-v1',left='MolmoAct2',right='TBD-VLA',
               bindings=[sha(encode(x)) for x in (a,b)],previous=PREVIOUS,
               panels=contrast(left,right),clean_atlas=union(left))
    path = p.HERE/'paired.json'
    if write:
        save(path,doc)
    need(encode(doc)==encode(read(path)),'comparison drift')
    return doc


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--pair',action='store_true')
    args = parser.parse_args()
    if not args.pair:
        original.display(original.recount(p,PLAN,PILOT,write=args.write)[0])
    else:
        result = compare(args.write)
        print('paired',sha(encode(result)),'left',result['left'],'right',result['right'])
        print(result['clean_atlas'])
        for label,v in result['panels'].items():
            print(label,v['all']['strict'])
