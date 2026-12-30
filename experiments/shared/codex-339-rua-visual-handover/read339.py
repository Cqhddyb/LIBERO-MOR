"""Check route, continuous actions and paired gains and losses, never just writer changes."""
import argparse
from functools import lru_cache
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import qualify339 as q
from train339 import TAGS, TEST, atlas, oc, read, pin, encode, require, valid, schedule
import read338 as old
from read338 import ARMS, COLUMNS, metrics, compare, outcome, load

START = '7f48655306cb72d0882b4ebbdd7d0120ab82b71f34eeafe23cf2eb3c450dd6e0'
SCHEMA = 'atlas-rgb-vs-text-handback-v1'


@lru_cache(maxsize=1)
def baseline():
    doc = read(HERE/'starts.json')
    q.verify(doc,START)
    return doc


def registration(tag):
    require(tag in TAGS, 'unexpected request')
    job = schedule()[tag]
    anchor = pin([SCHEMA, START, job['request'], pin(baseline()['starts'][tag])])
    common = [SCHEMA, q.prior.FIT, 'text-and-y', 140, 150, 200, .005, 4]
    upper = pin([common, 'first-front', q.FIT, q.frozen()['model']])
    skill = pin([common, 'no-image-routing'])
    prompt = atlas.SCENES[TEST].detail(job['goal'])['instruction']
    return oc.plan(TAGS.index(tag), anchor, prompt, upper, skill)


def tickets():
    jobs = []
    for tag in TAGS:
        reg = registration(tag)
        for arm in oc.order(reg['index']):
            letter, = [k for k,v in ARMS.items() if v == arm]
            jobs.append(dict(id=tag+letter, key=oc.trial_key(reg,arm), registration=reg, arm=arm))
    keys = {j['key'] for j in jobs}
    require(len(keys)==16 and not keys.intersection(j['key'] for j in old.tickets()), 'duplicate trial')
    return jobs


def diagnose(scene, events, physical, goal):
    """Derive contact and goal windows afresh; only extrema are retained for bystanders."""
    names = set(map(atlas.inst, scene.objects))
    target, receiver = map(atlas.inst, scene.assignments(goal)[0])
    require(set(events) == {'goal','contact','closing'} and set(events['contact']) == names, 'body coverage')
    for seq, allowed in [(events['goal'],'01'), (events['closing'],'01')]+[
            (line,'04567') for line in events['contact'].values()]:
        require(type(seq) is str and len(seq) == 280 and set(seq) <= set(allowed), 'invalid event samples')
    require(events['closing'] == '0'*80+'1'*140+'0'*60, 'grip phase drift')
    touches = events['contact']
    fingers = [{n:int(row[i])%4 for n,row in touches.items() if int(row[i])%4} for i in range(280)]
    goals = [c=='1' for c in events['goal']]
    original = metrics.score(scene.id, goal, horizon=280, goal_met=goals, fingers=fingers,
                             executed_gripper=[1 if c=='1' else -1 for c in events['closing']])
    proc = physical['process']
    require(set(proc) == set(original)-{'clock'} and all(encode(proc[k]) == encode(v) for k,v in original.items()
            if k not in ('quality','collateral','clock')), 'contact or goal label disagreement')
    term = proc['terminal']
    end = physical['endpoint']
    columns = end['window']
    require(len(columns) == 4 and all(type(x) is str and len(x)==10 and set(x) <= set('0123') for x in columns),
            'missing final window')
    pred = {k:set(row) <= set('13') for k,row in zip(COLUMNS,columns,strict=True)}
    support = {k:set(row) == {'3'} for k,row in zip(COLUMNS,columns,strict=True)}
    require(encode(end) == encode(dict(window=columns, predicates=pred, supported=support, language=None)) and
            goals[-10:] == [bool(int(i)%2) for i in columns[COLUMNS.index(goal)]], 'placement disagreement')
    others = names-{target,receiver}
    coll = proc['collateral']
    count = sum(any(touches[n][i] != '0' for n in others) for i in range(280))
    require(set(coll['by_body']) == others and count == coll['contact_ticks'], 'wrong bystanders')
    small = count <= 2
    for name, record in coll['by_body'].items():
        mm,deg = record['max_mm'], record['max_deg']
        require(all(type(x) in (int,float) and math.isfinite(x) and x >= 0 for x in (mm,deg)) and
                record['contact_ticks'] == 280-touches[name].count('0') and
                record['within_limits'] is (max(mm,deg) <= 10+1e-9), 'wrong displacement or count')
        small &= record['within_limits']
    tolerant = pred[goal] and proc['targets_released'] and small
    first = bool(tolerant and term['strict'] and not count and len(proc['close_segments']) == 1 and
                 len(proc['stable_grips'][target]) == 1)
    require(coll['minimal_effect'] is small and proc['quality']['tolerant'] is tolerant and
            proc['quality']['first_pass'] is first, 'wrong quality')
    alt = 'ar' if goal=='ap' else 'ap'
    return dict(**{k:term[k] for k in ('strict','strict_first','strict20','followed','touch_first','grasp_first',
                'goal_first','goal_maintained','other_run3','any_later_strict_loss','endpoint_strict_loss')},
                tolerant=tolerant, supported=support[goal], other_goal=pred[alt], other_supported=support[alt],
                first_pass=first, released=proc['targets_released'], other_contact_ticks=count,
                low_impact=small, regrasp=proc['regrasp'])


def inspect(ticket, row):
    tag = ticket['id'][:2]
    goal = 'a'+tag[1]
    require(set(row) == {'id','wire','start','online','replay','events','dy','camera_ns','choice'} and
            row['id'] == ticket['id'] and row['start'] == pin(baseline()['starts'][tag]), 'trial order or reset')
    wire = row['wire']
    stats = oc.audit_arm(ticket['registration'], wire)
    calls = wire['rows']
    require(wire['arm'] == ticket['arm'] and wire['key'] == ticket['key'] and
            calls[0]['packet'] == baseline()['starts'][tag]['packet'], 'wrong arm or first packet')
    ns = row['camera_ns']
    require(type(ns) is list and len(ns)==28 and all(type(n) is int and 0<n<=r['ns']['packet']
            for n,r in zip(ns,calls,strict=True)), 'camera not inside packet charge')
    online = row['online']
    states = online['state_trace']
    physical = online['physical']
    require(set(online) == {'physical','state_trace','ee_sha256','action_trace'} and
            valid(online['ee_sha256']) and pin(online) == row['replay'] and physical['actuation'] is None and
            len(states)==280 and all(map(valid,states)) and states[-1]==physical['end'] and
            pin(states)==physical['states_sha256'] and valid(physical['commands_sha256']) and
            online['action_trace']==pin([v for r in calls for v in r['applied']]), 'motion/replay disagreement')
    route = q.readout(baseline()['distances'])[tag]
    expected = dict(front=baseline()['starts'][tag]['captures'][0]['agentview']['rgb'],
                    distances=baseline()['distances'][tag],upper=route,skill=goal)
    require(encode(row['choice'])==encode(expected), 'unbound visual decision')
    info = old.feedback(calls,row['dy'],old.baseline()['fit'][route]['sign'])
    # Only the selected direction primitive differs. On a matched choice, even
    # after feedback changes both actors must give the same commands.
    require(all(r['upper']==r['skill'] for r in calls[:14]), 'different pre-transport prefix')
    require((calls[14]['upper']==calls[14]['skill']) == (route==goal), 'wrong departure')
    if route == goal:
        require(all(r['upper']==r['skill'] for r in calls), 'unexplained divergence')
    return dict(**stats, **info, **diagnose(atlas.SCENES[TEST],row['events'],physical,goal),
                upper_route=route, skill_route=goal, camera_pairs=28, camera_inside_packet_ns=sum(ns))


def primary(rows,scores):
    pairs = {}
    for t in TAGS:
        a,b = t+'B', t+'A'
        pairs[t] = dict(**compare(rows[a],rows[b]), **{
            f:outcome(scores[a][f],scores[b][f]) for f in ('strict','tolerant','other_goal')})
    return dict(pairs=pairs, strict={k:sum(r['strict']==k for r in pairs.values())
                                   for k in ('gain','loss','both_pass','both_fail')})


def verify(doc, seal):
    jobs = tickets()
    require(valid(seal) and pin(doc) == seal and set(doc) == {'schema','jobs','trials'} and
            doc['schema']==SCHEMA and doc['jobs']==pin(jobs) and type(doc['trials']) is list and
            len(doc['trials'])==16, 'wrong receipt, key set or count')
    scores = {j['id']:inspect(j,r) for j,r in zip(jobs,doc['trials'],strict=True)}
    rows = {r['id']:r for r in doc['trials']}
    for t in TAGS:
        reg = registration(t)
        record = dict(registration=reg,arms=[r['wire'] for r in doc['trials'] if r['id'][:2]==t])
        oc.verify(record,pin(reg),pin(record))
        for x in 'ABCD':
            for y in 'ABCD':
                if x < y:
                    compare(rows[t+x],rows[t+y])
    return dict(schema=SCHEMA, jobs=pin(jobs), seal=seal, starts=2, requests=4, replay_pairs=16,
                trials=scores, fixed_to_direct=primary(rows,scores), **old.summarize(rows,scores),
                first_frame=q.verify(baseline(),START), participant_score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('document',type=Path)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--verify',type=Path)
    args = cli.parse_args()
    report=verify(load(args.document),args.seal)
    if args.verify:
        require(encode(report)==encode(read(args.verify)), 'different card')
    print(encode(report).decode())
