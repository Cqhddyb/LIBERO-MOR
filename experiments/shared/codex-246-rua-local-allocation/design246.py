"""Build choice and call-count commitments without reading any 202 result or joining a branch."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-243-rua-matched-supervisors')]
import independent243 as old
from independent243 import get,pin
import vla_diag_rua_local_allocation as audit
from vla_diag_rua_local_allocation import forks,need
import vla_diag_rua_unselected as six

INPUTS = '71d1ed38cb69be3c8bf88875a9f623e58862459f530d35d879ac3db032e2a933'
PANEL = '45140165a043b54ac96c944f6e00f510a29dcd8a5605ec2e301b6734fd878bb1'
BINDINGS = '84e9f91d0492d7d2d5033d2cbbf9b914f7979f03ae13312b731497547a7ed1c2'


def inputs():
    original = get(HERE.parent/'codex-201-rua-outcome-blind-holds'/'plan.json')
    roster = get(HERE.parent/'codex-202-rua-matched-retry'/'plan.json')
    locks = get(old.HERE/'bindings.json')
    need(pin(original)==INPUTS and pin(roster)==PANEL and pin(locks)==BINDINGS,'changed source files')
    ledgers = {tag:get(d/'actions.json.gz') for tag,d in [('2b',old.base.HERE),('8b',old.HERE)]}
    need(pin(ledgers['2b'])==locks['left'] and pin(ledgers['8b'])==locks['right'],'changed choice ledgers')
    jobs = {(r['index'],r['controller']):r for r in roster['jobs']}
    need(len(jobs)==len(roster['jobs'])==252,'changed assignments')
    starts,anchors,visible,reused = [],[],[],set()
    for i,r in enumerate(original['anchors']):
        if i in roster['withheld']:
            continue
        source = ('a','b')[i%2]
        first,second = jobs[i,'a'],jobs[i,'b']
        key = r['receipt']
        need(key==first['parent']==second['parent'] and first['rgb']==second['rgb'] and
             first['first_input']==second['first_input'],'both arms require the same observation')
        anchors.append(dict(source=source,parent=key,prefix=r['prefix'],first_input=first['first_input'],
                            hold=r['hold'],a=first['key'],b=second['key']))
        if r['prior_return'] is not None:
            reused.add(key)
        if source=='a':
            starts.append(dict(start=r['reset'],request=pin([r['reset'],r['goal']]),a=key))
        else:
            need(starts[-1]['start']==r['reset'] and starts[-1]['request']==pin([r['reset'],r['goal']]),
                 'two different starts or goals')
            starts[-1]['b'] = key
        room,a,b = r['scene'].split('--')
        what = (a if r['goal'][0]=='a' else b).removeprefix('akita_').replace('_',' ')
        where = 'on the plate' if r['goal'][1]=='p' else ('in the basket' if room in ('living','main') else 'in the wooden tray')
        visible.append(dict(motion=key,rgb=first['rgb'],instruction=f'put the {what} {where}',horizon=280))
    plan = dict(schema=forks.VERSION,policies={k:dict(profile=v['profile'],chunk=v['chunk'])
                for k,v in roster['profiles'].items()},anchors=anchors)
    need(len(starts)==63 and len(reused)==12 and forks.register_starts(plan,starts)==roster['paired_pin'] and
         all((u['a'] in reused)==(u['b'] in reused) for u in starts),'changed complete pairs')
    return plan,starts,visible,reused,ledgers


def panels(part):
    need(part in ('pilot','full'),'unknown sample')
    plan,starts,visible,reused,ledgers = inputs()
    scopes = [('screened',starts[:1])] if part=='pilot' else [('screened',starts),
              ('outside_prior',[u for u in starts if u['a'] not in reused])]
    for scope,units in scopes:
        keys = {u[k] for u in units for k in ('a','b')}
        p = dict(plan,anchors=[r for r in plan['anchors'] if r['parent'] in keys])
        view = [r for r in visible if r['motion'] in keys]
        prompts = {r['motion']:r['instruction'] for r in view}
        meta = dict(schema=six.panel.UNLABELLED,returns=view)
        manifest_pin = six.register(meta)[0]
        docs = {}
        for tag,book in ledgers.items():
            a = book[scope]['actions']
            need(set(a['decisions'])==set(six.NAMES+[six.RULE]) and a['physical_score'] is None,'changed ballot')
            if part=='full':
                need(manifest_pin==a['pin'] and all(set(m)==keys for m in a['decisions'].values()),'different questions')
            choices = {m:{k:row[k] for k in sorted(keys)} for m,row in a['decisions'].items()}
            for k in keys:
                votes = [choices[m][k].upper() for m in six.NAMES]
                need(six.vote(votes)[0].lower()==choices[six.RULE][k],'different majority')
            docs[tag] = choices
        yield scope,p,units,prompts,docs,manifest_pin


def design(part):
    if part=='full':
        need(pin(design('pilot'))==pin(get(HERE/'pilot.json')),'changed first pair')
    report = dict(schema='rua-246-quota-check-v1',part=part,anchors=INPUTS,pairing=PANEL,choices=BINDINGS,
                  scheduled_starts=68,full_score=None,new_episodes=0,groups={})
    for scope,plan,starts,prompts,docs,q in panels(part):
        cards = {k:audit.report(plan,starts,prompts,rules) for k,rules in docs.items()}
        need(all(doc['branches'] is None for doc in cards.values()),'physical outcome leakage')
        report['groups'][scope] = dict(visible=q,distinct_instructions=len(set(prompts.values())),workers=cards)
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part',choices=('pilot','full'))
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    doc = design(args.part)
    dest = HERE/(args.part+'.json')
    if args.write:
        import json
        with dest.open('xb') as f:
            f.write((json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode())
    need(pin(get(dest))==pin(doc),'changed static contrast')
    print('Allocation design only',pin(doc))
    for scope,group in doc['groups'].items():
        print(scope,'instructions',group['distinct_instructions'])
        for tag,v in group['workers'].items():
            print(tag,v['pin'])
            for k in six.NAMES+[six.RULE]:
                menu = v['menus'][k]
                print(k,menu['allocation'],menu['calls'],[(x['variable_groups'],x['variable_returns'])
                                                        for x in menu['controls'].values()])
