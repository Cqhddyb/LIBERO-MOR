"""Bind existing verified measurements to the portable follow-up checker, one panel at a time."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_followup as f
from vla_diag_rua_followup import need, digest, read


def compressed(file):
    return json.loads(gzip.decompress(file.read_bytes()),object_pairs_hook=f.unique)


def codec():
    sys.path.insert(0,str(HERE.parent/'codex-238-rua-takeover-gripper-contract'))
    import card238 as c
    need(digest(c.check())=='0df622e7c753835e96994763b2dbc72fed308241ef38021fdb2db9216e51eb50','changed control')
    prior,leaves = c.bank.reference()
    current = [r for pair in [read(c.HERE/'pilot.json'),*compressed(c.HERE/'rest.json.gz')] for r in pair]
    records = []
    for job,row in zip(c.run.locked()[0]['trials'],current,strict=True):
        i = job['index']
        c.run.validate(i,row)
        ref = leaves[i]
        need(ref['replay']==digest([ref['physical'],[v['opening'] for v in ref['views']]]) and
             digest(ref)==job['baseline'] and row['replay']==digest(row['physical']),'replay mismatch')
        left = c.run.project(prior[i],ref['physical'])
        group = ('development' if job['layout']==0 else 'transfer')+('_blocked' if job['blocked'] else '_normal')
        pair = dict(start=digest(['135',job['layout']]),request=digest([job['route'],job['blocked']]),
                    left=prior[i]['key'],right=job['key'])
        records.append((group,pair,(ref['replay'],left),(row['replay'],row['physical'])))
    need(len(records)==40,'incomplete protocol control')
    return (c.bank.LEDGER,c.PLAN),records


def learned():
    sys.path.insert(0,str(HERE.parent/'codex-192-rua-learned-return-check'))
    import plan192 as p
    index = {}
    catalogs = [p.catalog(name) for name in ('tbd','molmo')]
    for mod in (p.tbd,p.molmo):
        for s in range(-1,8):
            rows = read(mod.HERE/'pilot.json') if s<0 else compressed(mod.HERE/f'shard{s}.json.gz')
            for d in rows:
                r = d['result']
                need(r['key'] not in index,'repeated source ticket')
                index[r['key']] = r
    a,b = catalogs
    need(len(a)==272 and len(b)==304 and a.keys()<=b.keys(),'wrong single-goal intersection')
    records = []
    for key in sorted(a):
        scene,init,goal = key
        evidence,x = a[key]
        other,y = b[key]
        need(digest(evidence)==digest(other),'changed start')
        pair = dict(start=digest([scene,init,evidence]),request=digest(goal),left=x['key'],right=y['key'])
        arms = []
        for ticket in (x,y):
            r = index[ticket['key']]
            need(r['goal']==goal and digest(r['physical'])==ticket['receipt']==r['replay'],'wrong task or replay')
            arms.append((r['replay'],r['physical']))
        records.append((p.bank.SCENES[scene].arena,pair,*arms))
    need(len({p['start'] for _,p,*_ in records})==68,'wrong start count')
    return (p.PINS['tbd'],p.PINS['molmo']),records


def project(profiles,records):
    plan = dict(schema=f.SCHEMA,ticks=280,hz=20,judge=digest(['Atlas','strict10','further20']),
                left=profiles[0],right=profiles[1],pairs=[p for _,p,*_ in records])
    pin = f.freeze(plan)
    receipts = []
    for _,pair,*arms in records:
        for name,(replay,physical) in zip(f.SIDES,arms,strict=True):
            terminal = {k:physical['process']['terminal'][k] for k in f.FIELDS}
            key = pair[name]
            receipts.append(dict(ticket=key,terminal=terminal,replay=replay,binding=digest([pin,key,replay,terminal])))
    return plan,receipts,f.audit(plan,pin,receipts)


def check(name,write=False,export=None):
    profiles,records = {'codec':codec,'learned':learned}[name]()
    groups = defaultdict(list)
    for record in records:
        groups[record[0]].append(record)
    report = dict(schema='retrospective-paired-followup-v1',new_episodes=0,profiles=list(profiles),groups={})
    for key,items in sorted(groups.items()):
        report['groups'][key] = project(profiles,items)[2]
    plan,receipts,total = project(profiles,records)
    if name=='learned':
        report['common_panel'] = total
    dest = HERE/(name+'.json')
    if write:
        publish(dest,report)
    need(digest(report)==digest(read(dest)), 'changed panel summary')
    if export:
        export.mkdir(parents=True)
        publish(export/'plan.json',plan)
        publish(export/'receipts.json',receipts)
        publish(export/'expected.json',total)
        print('portable input pin',total['plan'])
    return report


def publish(path,doc):
    with path.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(doc,stream,allow_nan=False,sort_keys=True,indent=2)
        stream.write('\n')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('name',choices=('codec','learned'))
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    doc = check(**vars(ap.parse_args()))
    print('239',digest(doc))
    for g,row in doc['groups'].items():
        print(g,row['requests'],row['terminal'],row['opportunity_given_both_terminal'],row['paired_strict20'])
