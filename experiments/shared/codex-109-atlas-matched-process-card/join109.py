"""Pin a roster from pre-execution inputs, then join verified process cards by request ID."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
for name in ('codex-105-atlas-tbd-missed-observation','codex-108-atlas-tbd-language-choice'):
    sys.path.insert(0,str(HERE.parent/name))
import card108 as language
import sensor_card as sensors
import audit as physics
import missing
import language108
import vla_diag_atlas_panel as panel
from physical import base, encode, need, read, references, save, sha

AXES = ['external','wrist','eef_y','correct_target','correct_destination','shoulder','lateral_push']
PIN = '7eb411c107c417c2a4f3d7ba20b0affbd3f89d4e324d0da9623326f13dcb20cb'


def plan():
    a,b,c = physics.locked(),missing.locked(),language.locked()
    need(a['identity']==b['identity']==c['identity']==base.locked()['identity'] and
         b['controls']==c['controls']==physics.cl.CONTROL_PIN,'incompatible model or controls')
    starts = []
    for index,(t,ref) in enumerate(references()):
        keys = dict(clean=ref['key'])
        for src in (a,b,c):
            for j in src['jobs']:
                if j['reference_index']==index and j['mode'] in AXES:
                    need(j['reference_key']==ref['key'] and j['init']==t.init and j.get('goal',j.get('anchor'))==t.goal
                         and j['mode'] not in keys,'wrong reference')
                    keys[j['mode']] = j['key']
        need(set(keys)==set(AXES)|{'clean'},'incomplete axis list')
        starts.append(dict(task=t.goal,start=str(t.init),keys=keys))
    need(len(starts)==20 and len({t.scene_id for t,_ in references()})==1,'wrong clean panel')
    return dict(schema=panel.VERSION,identity=dict(**a['identity'],layer=base.LAYER,scene=references()[0][0].scene_id),
                axes=AXES,starts=starts)


def record(key,ref,axis,outcome,status='eligible'):
    return dict(key=key,reference=ref,axis=axis,status=status,
                events={k:outcome[k] for k in panel.EVENTS} if status=='eligible' else None)


def build():
    roster = plan()
    need(panel.digest(roster)==PIN and json.loads((HERE/'plan.json').read_bytes())==roster,'wrong plan')
    p,s,l = physics.check(),sensors.recount(),language.recount()
    need([x['new_cpu_replays'] for x in (p,s,l)]==[40,60,80] and all(x['complete'] for x in (p,s,l)),
         'not all source experiments are finished')
    baseline = {r['key']:physics.outcome(r) for _,r in references()}
    rows = [record(k,k,'clean',v) for k,v in baseline.items()]
    for r in p['dispatch']+s['dispatch']:
        need(r['clean']==baseline[r['reference_key']],'reference result changed')
        rows.append(record(r['key'],r['reference_key'],r['mode'],r['perturbed'],r['status']))
    choices = []
    for name in language.PARTS:
        for row in read(language.HERE/(name+'.json.gz')):
            j = row['job']
            if j['mode'] in AXES:
                rows.append(record(j['key'],j['reference_key'],j['mode'],physics.outcome(row)))
            else:
                need(row['physical']['process'] is None,'unresolved intent has a score')
                choices.append(j['key'])
    need(len(rows)==160 and len(set(choices))==len(choices)==40 and not set(choices)&{r['key'] for r in rows},
         'ambiguous/definite overlap')
    held = dict(roster,starts=[t for t in roster['starts'] if t['start']!='1'])
    ids = {t['keys']['clean'] for t in held['starts']}
    subset = [row for row in rows if row['reference'] in ids]

    clean_cost = physics.costs([r for _,r in references()])
    costs = dict(clean=clean_cost,**{n:doc['new_lockstep_cost'] for n,doc in zip(('103','105','108'),(p,s,l))})
    total = {k:round(sum(x[k] for x in costs.values()),6) for k in clean_cost}
    need(total['episodes']==200 and total['steps']==56000 and total['requests']==4800,'cost duplication')
    return rows,dict(schema=panel.VERSION,source_cards={k:sha(encode(v)+b'\n') for k,v in zip(('103','105','108'),(p,s,l))},
                     scene_count=1,additional_trials=0,rows_digest=panel.digest(rows),costs=costs,totals=total,
                     all=panel.score(roster,PIN,rows),other_starts=panel.score(held,panel.digest(held),subset),
                     set_valued={mode:{k:v for k,v in data.items() if k!='items'}
                                 for mode,data in l['panels']['combined'].items() if mode.startswith('ambiguous_')})


def check(write=False):
    rows,card = build()
    for name,value in [('rows',rows),('card',card)]:
        path = HERE/(name+'.json')
        if write:
            save(path,value)
        need(path.read_bytes().replace(b'\r\n',b'\n')==encode(value)+b'\n',name+' drift')
    return card


def display(card):
    def fmt(r):
        return f"{r['n']}/{r['d']}" if r['d'] else 'NA'
    print('TBD-VLA | one Atlas tabletop | lockstep | 0 added trials')
    print('condition                 grasp  ever   hold20   lost*  strict  tolerant  1st   tasks**')
    for name,data in card['all']['by_axis'].items():
        e = data['events']
        print(f'{name:25}',*(f'{fmt(e[k]):6}' for k in ('grasp','ever_strict','strict20_if_followed',
              'endpoint_loss_if_reached','strict','tolerant','first_pass')),fmt(data['task_ever_strict']))
    print('* lost by end / ever strict. ** goals with terminal strict on at least one measured start.')
    for name in ('all','other_starts'):
        v = card[name]
        for metric in ('strict','tolerant'):
            c = v['intersection'][metric]
            print(name,metric,'| eligible on all axes',v['common_starts'],'| retained given clean',
                  fmt(c['retained_all_given_clean']),'| loss events / distinct starts+goals',c['loss_events'],c['distinct_losses'])
    for name,s in card['set_valued'].items():
        print(name,'| compatible with allowed set (not SR)',s['compatible']['numerator'],'/',s['episodes'])
    print('All recorded work, including the 40 set-valued trials, each counted once:',card['totals'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    cmd = ap.add_mutually_exclusive_group()
    cmd.add_argument('--freeze',action='store_true')
    cmd.add_argument('--write',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        data = plan()
        save(HERE/'plan.json',data)
        print(panel.digest(data))
    else:
        display(check(args.write))
