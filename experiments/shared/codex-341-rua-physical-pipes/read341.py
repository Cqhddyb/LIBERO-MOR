"""Offline audit of two on-fit, physical Open Control pipe quartets. No leaderboard."""
import argparse
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-339-rua-visual-handover')]
import read339 as old
from read339 import atlas, q, oc, pin, encode, require, valid, read
import one_read333 as one

SCHEMA = 'physical-one-read-pipes-v1'
TAGS = ('140','142')
TEXT = 'put the butter on the plate'
SEALS = ('597bca41870e5778832a3e939991e5f0fc455ce10f353d2ae9a7a1a18bc71576',
         '445065950e403f68193e101fa544a3f6f59ae38eccb2f460b43a395a2d72fcd8')


@lru_cache(maxsize=1)
def tickets():
    jobs = []
    for index,tag in enumerate(TAGS):
        v = q.schedule()[tag]
        first = q.frozen()['starts'][tag]
        require(pin(first)==SEALS[index] and v['seed']==(240501122,75928861)[index]
                and v['goal']=='ap' and v['layout']==2*index and v['scene']=='living--butter--macaroni_and_cheese'
                and atlas.SCENES[v['scene']].detail('ap')['instruction']==TEXT, 'changed qualification')
        anchor = pin([SCHEMA, v['request'],v['bddl'],pin(first)])
        shared = [SCHEMA,one.VERSION,q.prior.FIT,'text-y',140,150,200,.005,4]
        reg = oc.plan(index,anchor,TEXT,pin([shared,q.FIT]),pin([shared,'no-center']))
        for arm in oc.order(index):
            letter, = (k for k,v in old.ARMS.items() if v==arm)
            jobs.append(dict(id=tag+letter, key=oc.trial_key(reg,arm), arm=arm, registration=reg))
    keys = {j['key'] for j in jobs}
    require(len(keys)==8 and not keys.intersection(j['key'] for j in old.tickets()+old.old.tickets()), 'reuse')
    return jobs


def inspect(job,row):
    tag = job['id'][:3]
    require(set(row)=={'id','wire','record','online','replay','events','dy','distances','start','nonce'} and
            row['id']==job['id'] and valid(row['nonce']), 'trial identity')
    wire, record = row['wire'],row['record']
    first = q.frozen()['starts'][tag]
    require(row['start']==pin(first) and wire['key']==job['key'] and wire['arm']==job['arm'], 'not assigned')
    episode = pin([job['key'],row['start'],row['nonce']])
    result = one.check_arm(job['registration'],wire,record,episode)
    delivery = record['delivered']['observations']
    calls = wire['rows']
    require(calls[0]['packet']==first['packet'] and record['states'][0]==first['reset']['end'] and
            all(p['instruction']==sha256(TEXT.encode()).hexdigest() for p in delivery) and
            delivery[0]['front']==first['captures'][0]['agentview']['rgb'], 'wrong handover')
    ev = row['online']
    physical = ev['physical']
    require(set(ev)=={'physical','action_trace','state_trace','ee_sha256'} and pin(ev)==row['replay'] and
            ev['state_trace']==record['states'][1:] and pin(ev['state_trace'])==physical['states_sha256'] and
            physical['end']==record['states'][-1] and valid(ev['ee_sha256']) and physical['actuation'] is None and
            valid(physical['commands_sha256']) and ev['action_trace']==pin([v for c in calls for v in c['applied']]),
            'replay or dispatch mismatch')
    distances = row['distances']
    require(type(distances) is list and len(distances)==2 and all(type(x) is int and 0<=x<=(3*256*255)**2*768
            for x in distances), 'bad first-frame distances')
    route = 'ar' if distances[1]<distances[0] else 'ap'
    feedback = old.old.feedback(calls,row['dy'],old.old.baseline()['fit'][route]['sign'])
    require(all(c['upper']==c['skill'] for c in calls[:14]) and
            (calls[14]['upper']==calls[14]['skill'])==(route=='ap') and
            (route!='ap' or all(c['upper']==c['skill'] for c in calls)), 'wrong split')
    stats = oc.audit_arm(job['registration'],wire)
    scene = atlas.SCENES[q.schedule()[tag]['scene']]
    outcome = old.diagnose(scene,row['events'],physical,'ap')
    return dict(**result,**feedback,**outcome,upper_route=route,skill_route='ap',
                takeovers=stats['accepted_takeovers'], distinct_takeovers=stats['takeovers_with_distinct_commands'],
                direct_ticks=stats['direct_ticks'], dispatch_ns=stats['inside_wall_ns']['dispatch'])


def bundle(reg,group):
    return dict(control=dict(registration=reg,arms=[r['wire'] for r in group]), records=[r['record'] for r in group])


def verify(doc,seal):
    jobs = tickets()
    require(valid(seal) and pin(doc)==seal and set(doc)=={'schema','jobs','trials'} and doc['schema']==SCHEMA
            and doc['jobs']==pin(jobs) and len(doc['trials'])==8, 'not both quartets')
    rows = doc['trials']
    require(len({r['nonce'] for r in rows})==8, 'shared episode')
    scores = {j['id']:inspect(j,r) for j,r in zip(jobs,rows,strict=True)}
    pairs = {}
    for i,tag in enumerate(TAGS):
        group = rows[i*4:i*4+4]
        reg = jobs[4*i]['registration']
        data = bundle(reg,group)
        require(len({tuple(r['distances']) for r in group})==1, 'same frame, different route')
        checks = one.verify(data,pin(reg),pin(data))
        pairs[tag] = checks['comparisons']
    totals = {k:sum(r[k] for r in scores.values()) for k in ('camera_pairs','packets_to_each','returned',
              'actionable_returns','wall_ns','sim_ns','camera_inside_packet_ns','packet_inside_wall_ns',
              'actor_wait_inside_wall_ns','dispatch_ns','takeovers','distinct_takeovers')}
    return dict(schema=SCHEMA,seal=seal,jobs=pin(jobs),trials=scores,comparisons=pairs,totals=totals,
                replay_pairs=len(rows),on_fit=True,participant_score=None)


def prefix_report(group,reg):
    """Localize a refusal, never patch, exclude, or re-score individual frames."""
    reports = {}
    for a,b in combinations(group,2):
        left,right = (r['record']['delivered'] for r in (a,b))
        reports[a['id']+'__'+b['id']] = one.pc.prefix(reg,a['wire'],b['wire'],before=left,after=right,
                                                        before_seal=pin(left),after_seal=pin(right))
    return reports


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('document',type=Path)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--card',type=Path,required=True)
    args = cli.parse_args()
    report = verify(old.load(args.document),args.seal)
    require(encode(report)==encode(read(args.card)), 'wrong card')
    print(encode(report['totals']).decode())
