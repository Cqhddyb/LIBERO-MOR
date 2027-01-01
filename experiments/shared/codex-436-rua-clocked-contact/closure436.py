"""Closed, incomplete experiment. Verify transport only. Never calls a policy, simulator, or task scorer."""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import study436 as study
from study436 import gate, contact, runtime, digest, need, sha, read, save, canonical

TICKET = 'e210ae33ea3ce0a85dc4681e18c9c881e41b6b76deb3f7806b08890e8aa4c047'
FAIL = sha(b'initial screen mismatch; no policy call')
STEP = 50_000_000


def refusal(job, invalid):
    need(set(invalid)=={'key','error','observed','signals','states'} and invalid['error']==FAIL and
         job['key']==invalid['key'] and contact.valid(invalid['states']) and
         invalid['signals']==invalid['observed']==4, 'wrong refusal')
    return dict(role=job['role'], key=job['key'], status='screen_rejected_before_policy', policy_calls=0,
                observed_steps=invalid['observed'], verified_ticks=None, replay=False, failed_channel=None,
                physical_score=None)


def seal_private(cat,plan,defs,store,folder):
    native = plan['native']
    root = store/('batch-'+digest(plan))
    need(read(root/'plan.json')==plan and not (root/'evidence.json').exists() and not (root/'result.json').exists(),
         'not the interrupted batch')
    files = tuple(folder/name for name in ('upper.py','skill.py','motor.bin'))
    runtime.files_ok(plan,*files)
    material = files[-1].read_bytes()
    start,_ = study.split(cat)
    doc = dict(release=TICKET, issued=[])
    for j in native['jobs']:
        key,role = j['key'],j['role']
        path = store/key
        need(read(path/'issued.spent')==key and sha((path/'task.bddl').read_bytes())==j['bddl'], 'wrong job')
        names = {x.name for x in path.iterdir()}
        if role==3:
            need(names=={'invalid.json','issued.spent','task.bddl'}, 'extra attempt or result')
            invalid = read(path/'invalid.json')
            refusal(j,invalid)
            doc['issued'].append(dict(invalid=invalid))
            continue
        u = read(path/'verified.json')
        t,m = u['trace'],u['motion']
        record = read(path/'measured.json')
        wanted = {'applied.bin','issued.spent','task.bddl','measured.json','verified.json','replay.spent'}
        wanted.update(f'{k}-{i}.bin' for k in ('proposal','packet') for i in range(len(t['rows'])))
        need(names==wanted and record=={k:v for k,v in u.items() if k not in ('replayed','replay_ns')} and
             u['key']==m['key']==key and read(path/'replay.spent')==dict(motion=digest(m),commands=m['commands']) and
             u['replayed']==digest(m) and m['sim_us']==14000000 and len(m['signals'])==280 and
             m['start']==digest(start['screen']['start']) and m['commands']==t['commands'], 'wrong replay')
        runtime.private(path,start,j,native['actor'],record)
        expected = study.policy(material,role)
        need([sha(b) for b in expected]==defs['blocks'][role], 'wrong motion template')
        for i,r in enumerate(t['rows']):
            if r['writer'] in ('direct','skill'):
                need((path/f'proposal-{i}.bin').read_bytes()==expected[i], 'wrong actual proposal')
        contacts = [bool(m['signals'][g['end']-1][12]) for g in t['grants']]
        # No task signals or individual scores are released for an incomplete quartet.
        doc['issued'].append(dict(key=key,trace=t,received=u['received'],return_contact=contacts,
                                  motion=digest(m),replayed=u['replayed'],sim_us=m['sim_us'],replay_ns=u['replay_ns']))
    return doc


def completed(u,job,blocks,start):
    tr = u['trace']
    role = job['role']
    need(set(u)=={'key','trace','received','return_contact','motion','replayed','sim_us','replay_ns'} and
         u['key']==job['key'] and u['motion']==u['replayed'] and contact.valid(u['motion']) and
         u['sim_us']==14000000 and 0<u['replay_ns']<gate.LIMIT and tr['screen']==job['screen'] and
         [tr['rows'][0][k] for k in ('front','wrist')]==[start['screen']['rgb'][k]
         for k in ('agentview','robot0_eye_in_hand')], 'changed binding or technical release')
    stats = gate.audit(tr,10,True)
    need(u['received']==dict(upper=[r['packet'] for r in tr['rows'] if r['writer']!='unasked'],
                             skill=[r['packet'] for r in tr['rows'] if r['writer']=='skill']), 'camera route')
    # Re-derive occupied ticks from absolute receipt times, not from stored grant counts.
    owners,returns,pending = ['hold']*280,[],Counter()
    previous = 0
    for i,r in enumerate(tr['rows']):
        first = min(280,(r['seen']-1)//STEP)
        end = min(280,first+10)
        need(previous==r['frame'] and previous<=first==r['first'] and r['count']==end-first, 'clock gap')
        for tick in range(previous+1,first+1):
            stage = [a for a,b in [('snapshot','frozen'),('render','images'),('upper','answer'),('skill','result')]
                     if r[a]<=tick*STEP<r[b]]
            need(len(stage)<=1,'double counted hold')
            pending[stage[0] if stage else 'host']+=1
        if end>first:
            owners[first:end] = [r['writer']]*(end-first)
            if r['writer']=='skill':
                returns.append(end)
        previous = end
    need(previous==280 and returns==[g['end'] for g in tr['grants'] if g['returned']] and
         len(returns)==len(u['return_contact']) and all(type(v) is bool for v in u['return_contact']), 'grant drift')
    after = Counter('terminal' if n==280 else owners[n] for n in returns)
    lag = [w-i*STEP for i,w in enumerate(tr['writes_ns'],1)]
    slack = [(i+1)*STEP-c for i,c in enumerate(tr['confirmed_ns'],1)]
    need(stats['next_tick']=={k:after[k] for k in ('direct','skill','hold','terminal')} and
         stats['pending']=={k:pending[k] for k in ('snapshot','render','upper','skill','host')} and
         stats['min_slack_ns']==min(slack) and stats['max_write_lag_ns']==max(lag) and
         (stats['direct'],stats['skill'],stats['holds'])==tuple(owners.count(k) for k in ('direct','skill','hold')),
         'independent transport recount failed')
    delivery = study.control(dict(role=role,clock=stats),tr,blocks)
    return dict(role=role,key=job['key'],status='verified_transport_only',verified_ticks=280,replay=True,
                first_direct=owners.index('direct')+1 if 'direct' in owners else None,
                contact_at_return=sum(u['return_contact']),physical_score=None,clock=stats,delivery=delivery)


def check(cat,plan,defs,doc):
    start = gate.locked(cat,plan,digest(plan))
    jobs = plan['native']['jobs']
    need(set(doc)=={'release','issued'} and doc['release']==TICKET and len(doc['issued'])==4,'roster')
    rows = [completed(u,j,defs['blocks'][i],start) for i,(u,j) in enumerate(zip(doc['issued'][:3],jobs[:3],strict=True))]
    need(set(doc['issued'][3])=={'invalid'},'forbidden replacement')
    rows.append(refusal(jobs[3],doc['issued'][3]['invalid']))
    return dict(release=TICKET,seal=digest(doc),rows=rows,issued=4,independent_replays=3,missing=1,
                complete_quartets=0,policy_score=None,eligible_for_ranking=False,reissue_allowed=False)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--publish',nargs=2,metavar=('STORE','ACTOR'),type=Path)
    mode.add_argument('--verify',metavar='PIN')
    a = cli.parse_args()
    cat = contact.catalog()
    plan,defs,ticket = study.locked(cat)
    need(digest(ticket)==TICKET,'changed release')
    if a.publish:
        doc = seal_private(cat,plan,defs,*(f.resolve(strict=True) for f in a.publish))
        result = check(cat,plan,defs,doc)
        runtime.write(HERE/'transport.json.gz',gzip.compress((canonical(doc)+'\n').encode('ascii'),mtime=0))
        save(HERE/'closure.json',result)
    else:
        result = check(cat,plan,defs,contact.ref.read(HERE/'transport.json.gz'))
        need(canonical(result)==canonical(read(HERE/'closure.json')) and digest(result)==a.verify, 'bad closure')
    print('closure',digest(result),'complete quartets',result['complete_quartets'],'score',result['policy_score'])
    for row in result['rows']:
        print(canonical(row))
