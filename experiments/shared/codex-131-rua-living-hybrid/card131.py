"""Recount the 40-agent panel by development status, not as independent scenes."""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path

import exam131 as host
from exam131 import HERE, PLAN, encode, live, need, room, sha, skill, wire, write
from card116 import panel as agent_metrics
from vla_diag_rua_completion import completion, contrast, fraction
import vla_diag_rua_skill_join as skills

FROZEN = '4f10c710200df4fb5e2000d544ae6a5573439ea25a1667163ecca3644537c6db'
PILOT = '9b3a1c2b25ba176c243eb86053c32c4675cc9ad68348f5e2c13fd22377823e11'


def counterpart(row, *, agent):
    i,g,p = row['init'],row['goal'],row['physical']
    e = room.ESTIMATES[i]
    site = sha(encode([skill.SCENE.start(i)['start_id'],room.PROOF['cpu'][i][0]['end'],e['inputs'],
                       e['prediction'], skill.PIN, skill.jaw.PROTOCOL, live.pc.VERSION, 280, 20]))
    target = wire.OPTIONS[0]['ab'.index(g[0])]
    dest = wire.OPTIONS[1]['pr'.index(g[1])]
    prefix = p['prefixes']['140'] if agent else p['prefix']
    args = (site,target,dest,sha(encode(prefix)),sha(encode([p['commands'],p['states']])),
            p['process']['terminal']['strict'])
    if not agent:
        return skills.Control(*args)
    item,receiver,after,_ = live.words(row)
    same = not row['fault'] and after == 'RETRACT' and 'INVALID' not in (item,receiver)
    return skills.Attempt(*args,row['key'],None if item=='INVALID' else item,
                          None if receiver=='INVALID' else receiver,row['fault'],same)


def observed_rate(values):
    known = [x for x in values if x is not None]
    need(all(type(x) is bool for x in known),'expected bool or unavailable')
    return fraction(sum(known),len(known))


def by_arm(rows, fault):
    selected = [r for r in rows if r['fault'] is fault]
    fixed = [room.FIXED[r['init'],r['goal']] for r in selected]
    compare = skills.compare([counterpart(r,agent=False) for r in fixed],
                             [counterpart(r,agent=True) for r in selected])
    terms = [r['physical']['process']['terminal'] for r in selected]
    quality = [r['physical']['process']['quality'] for r in selected]
    return dict(control_comparison=compare,
                declaration=completion((t['strict'],live.words(r)[3]) for t,r in zip(terms,selected,strict=True)),
                process={k:sum(q[k] for q in quality) for k in
                         ('first_pass','non_first_pass','with_regrasp','with_extra_close','with_light_contact')},
                contact_ticks=sum(r['physical']['process']['collateral']['contact_ticks'] for r in selected),
                strict_then_lost=observed_rate(t['endpoint_strict_loss'] for t in terms),
                strict20=observed_rate(t['strict20'] for t in terms))


def panel(items):
    rows = [item['row'] for item in items]
    grants = [g for item in items for g in item['control']['grants']]
    cost = host.old.parent.clocks(items)
    cost['wall_minus_sim_s'] = round(cost['control_wall_s']-cost['control_sim_s'],6)
    cost['model_local_wall_s'] = round(math.fsum(q['reply']['ms'] for item in items for q in item['queries'])/1000,6)
    cost['sensor_captures'] = sum(item['control']['captures'] for item in items)
    cost['sensor_requests'] = sum(item['control']['requests'] for item in items)
    need(cost['sensor_requests']==cost['sensor_captures']==8*len(items) and
         cost['control_steps']==280*len(items) and cost['model_calls']==4*len(items), 'missing measurements')
    def event(r):
        return (r['physical']['process']['terminal']['strict'],live.words(r)[3])
    metrics = agent_metrics(items)
    metrics.pop('cost')
    return dict(layouts=sorted({r['init'] for r in rows}),grants=len(grants),
                returned=sum(g['returned'] for g in grants),actionable_returns=sum(g['can_act'] for g in grants),
                normal=by_arm(rows,False),interrupted=by_arm(rows,True),agent=metrics,cost=cost,
                paired_declarations=contrast((event(a),event(b)) for a,b in zip(rows[::2],rows[1::2],strict=True)))


def summary(doc):
    need(set(doc)=={'protocol','frozen','gates','records'} and doc['protocol']==room.PROTOCOL and
         doc['frozen']==host.checked()==FROZEN, 'unregistered agent')
    records = doc['records']
    need(len(records)==len(PLAN)==40 and sha(encode(records[:4]))==PILOT, 'missing trial or wrong pilot')
    gates = doc['gates']
    need(set(gates)=={r['gate'] for r in records} and len(gates)==2 and
         all(r['gate']==records[0 if i<4 else 4]['gate'] for i,r in enumerate(records)), 'gate boundary drift')
    for key,gate in gates.items():
        host.verify_gate(gate)
        need(key==sha(encode(gate)), 'changed inference profile')
    synthetic = [{mode:[{k:v for k,v in call['reply'].items() if k!='ms'} for call in pair]
                  for mode,pair in g['checks'].items()} for g in gates.values()]
    need(synthetic[0]==synthetic[1], 'different synthetic responses across sessions')
    calls = set()
    for i,r in enumerate(records):
        row = host.validate(i,r)
        calls.update((row['key'],m['call_id']) for m in r['trace']['model_usage']['by_source']['gateway'])
    need(len(calls)==160 and len({r['trace']['manifest_sha256'] for r in records})==1, 'call or worker drift')
    for i in range(0,40,4):
        host.prefix_checks(records[i:i+4])
    return dict(protocol=room.PROTOCOL, roster=FROZEN, ledger=sha(encode(doc)+b'\n'),
                registered=40,unavailable=0,completed=40,replays=40,agent_calls=len(calls),
                unique_fixed_controls=20,scene_graphs=1,practice=0,pace=False,official_aspire=False,
                dev=panel(records[:8]),transfer=panel(records[8:]))


def export(root):
    doc = host.load(root)
    data = encode(doc)+b'\n'
    need(not any(x in data for x in (b'/data/',b'/home/',b'\\',b'http:',b'https:',b'base64')), 'private values')
    card = summary(doc)
    need(not (HERE/'card.json').exists(), 'already exported')
    with (HERE/'episodes.json.gz').open('xb') as out:
        out.write(gzip.compress(data,mtime=0))
    write(HERE/'card.json',card)


def checked_data():
    data = gzip.decompress((HERE/'episodes.json.gz').read_bytes())
    doc = json.loads(data)
    report = summary(doc)
    need(report['ledger']==sha(data) and encode(report)+b'\n'==skill.raw(HERE/'card.json'), 'ledger or card drift')
    return report, doc['records']


def display(report):
    def fmt(r):
        return str(r['n'])+'/'+str(r['d']) if r['d'] else 'NA'
    print('131 | living-room Hybrid, 40 episodes, 160 real decisions, 20 separate forced controls')
    for name in ('dev','transfer'):
        group = report[name]
        p = group['agent']
        print(name,'| returned',str(group['returned'])+'/'+str(group['grants']),
              '| strict normal',fmt(p['normal']['strict']),'| interrupted',fmt(p['fault']['strict']),
              '| both appropriate',fmt(p['correctly_routed_release_pairs']['appropriate_both']),
              '| false DONE / DONE',fmt(p['reporting']['false_done_among_done']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        export(args.export)
    display(checked_data()[0])
