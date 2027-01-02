"""Reconstruct only the fixed 194/196 matched panels. Standard library, no new actuator calls."""
from pathlib import Path
import gzip
import json
import sys
from hashlib import sha256

HERE = Path(__file__).resolve().parent
S = HERE.parent
sys.path[:0] = [str(HERE),str(S.parents[1]/'scripts')]
import vla_diag_rua_return_sampling as api
import vla_diag_rua_subgoal_cache as cache
from vla_diag_rua_retention import digest,read,require,score,ORDERS,VERSION

LEARNED = 'aa370954af1a5c4440c9af275c587856c6dc476fe8a88daba59034abb4d076a1'
HOLD = '5ead442cab7faaecdfa4a5240191544b365b5db2fac55d32447b55a705381593'
PREV = 'f7b568caeaf8d42fb160ef777912e8a756718383eae417672d228fcd5e1c7c60'


def fixed(directory, seal):
    root = S/directory
    card,plan = read(root/'card.json'),read(root/'plan.json')
    require(digest(card)==seal and not card['pending'] and card['roster']==digest(plan),'source drift')
    records = {}
    for k,pin in card['bindings'].items():
        group = read(root/'pilot.json') if k=='-1' else json.loads(gzip.decompress((root/f'shard{k}.json.gz').read_bytes()))
        require(digest(group)==pin,'source binding')
        for r in group:
            slot = r['ticket']['slot']
            require(slot not in records and r['ticket']['roster']==card['roster'] and
                    r['replay']==digest(r['physical']),'identity')
            records[slot] = r
    require(set(records)==set(range(22)),'incomplete source set')
    return card,plan,records


def inputs():
    _,a_plan,active = fixed('codex-194-rua-ordered-learned-skills',LEARNED)
    hold_card,h_plan,hold = fixed('codex-196-rua-passive-retention-control',HOLD)
    require(h_plan['source']==LEARNED and a_plan['starts']==8,'different controls')
    cases = [{**{k:base[q] for k,q in (('start','proof'),('request','native'))},
             'targets':[part['parent'] for part in base['components']]} for base in a_plan['cases']]
    events,seen = {'active':[], 'hold':[]},set()
    for i,arm in enumerate(a_plan['arms']):
        pair = arm['case']
        base = a_plan['cases'][pair]
        a,b,job = active[i],hold[i],h_plan['jobs'][i]
        order = ORDERS[int(arm['reverse'])]
        require(order not in cases[pair] and arm['key']==a['ticket']['key']==job['parent'] and
                job['key']==b['ticket']['key'] and job['receipt']==a['replay'] and job['reset']==base['proof'] and
                a['prefix']==b['prefix']==job['prefix'],'unmatched pair or prefix')
        cases[pair][order] = arm['key']
        q = a['wire']['queries']
        seq = base['components'][::-1 if arm['reverse'] else 1]
        prompts = [sha256(c['prompt'].encode()).hexdigest() for c in seq]
        require((a['wire']['returned'],a['wire']['actionable'],len(q))==(56,55,56) and
                all((v['frame'],v['size'],v['prompt'],v['output'])==(t*10,10,prompts[t//28],v['applied'])
                    for t,v in enumerate(q)) and b['wire']['direct_blocks']==28 and b['wire']['confirmed']==560,
                'clock or writer mismatch')
        for key,r in [('active',a),('hold',b)]:
            x = r['physical']
            atoms = {part['parent']:x['dual']['atoms'][part['goal']] for part in base['components']}
            require(r['replay'] not in seen and all(v[:280]==a['physical']['dual']['atoms'][target['goal']][:280]
                    for target,v in [(c,atoms[c['parent']]) for c in base['components']]), 'reused motion or bad prefix')
            seen.add(r['replay'])
            events[key].append(dict(start=base['proof'],arm=r['ticket']['key'],motion=r['replay'],return_tick=280,
                horizon=x['process']['terminal']['horizon'],events=atoms,
                end_contact=bool(x['process']['terminal']['terminal_contact_steps'])))
    active_plan = dict(schema=VERSION,cases=cases)
    # Actual Direct-control keys for the paired side, not borrowed learned-policy trial IDs.
    mapping = {job['parent']:job['key'] for job in h_plan['jobs']}
    control_plan = dict(schema=VERSION,cases=[dict(c,**{o:mapping[c[o]] for o in ORDERS}) for c in cases])
    prev = read(S/'codex-271-rua-subgoal-cache/first.json')
    require(digest(prev)==PREV and cache.score(active_plan,digest(active_plan),events['active'])==prev['ordered']['result'],
            'event rows do not reproduce the earlier learned panel')
    return {'active':active_plan,'hold':control_plan},events,hold_card['scores']


def report():
    plans,rows,old = inputs()
    sides = {kind:api.score(plan,digest(plan),rows[kind]) for kind,plan in plans.items()}
    for kind,side in sides.items():
        for order,group in side['by_order'].items():
            prior = old[order][kind]['counts']
            require(group['eligible']==group['paths']==prior['first_local'] and
                    group['invalid']['affected_paths']==group['eligible']-prior['uninterrupted'] and
                    group['finger_contact']['affected_paths']==prior['finger_after'],'earlier evidence mismatch')
    return dict(panel='return-sampling',example=True,policy_trials=0,inputs=[LEARNED,HOLD,PREV],
                notice='Existing ordered MolmoAct2 skills vs matched direct holds. 22 pairs at eight starts. '
                       'Sampling changes evidence, not action or success.',**sides)


if __name__=='__main__':
    x = report()
    print(digest(x))
    for kind in ('active','hold'):
        for name in api.SIGNALS:
            z=x[kind]['by_order']['all'][name]
            print(kind,name,{k:v for k,v in z.items() if k!='sampled'})
            if kind=='active':
                print(z['sampled']['10'])
                print([sub['missed_runs'] for sub in z['sampled'].values()])
