"""Recount four matched requests from emitted commitments and per-tick contact labels."""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import start338 as start
from select338 import (HERE, SCHEMA, TAGS, atlas, base, oc, digest, read, pin, encode, require, valid, screen)
import vla_diag_atlas_metrics as metrics

START = '4fac4dbe974265cd52cf9bff412a73cbcb8b9a30481c2540447af314504e2f25'
ARMS = dict(zip('ABCD', oc.ARMS, strict=True))
COLUMNS = ('ap','ar','bp','br')


@lru_cache(maxsize=1)
def baseline():
    doc = read(HERE/'starts.json')
    start.verify(doc, START)
    return doc


def registration(tag):
    require(tag in TAGS, 'unexpected request')
    job = screen()['requests'][tag]
    anchor = pin([SCHEMA, START, job['request_id'], pin(baseline()['runs'][tag])])
    upper = pin([SCHEMA, start.FIT, 'text-and-y', 140, 150, 200, .005, 4])
    lower = pin([SCHEMA, start.FIT, 'basket-only'])
    return oc.plan(TAGS.index(tag), anchor, job['instruction'], upper, lower)


def tickets():
    result = []
    for tag in TAGS:
        reg = registration(tag)
        for arm in oc.order(reg['index']):
            letter, = [k for k,v in ARMS.items() if v == arm]
            result.append(dict(id=tag+letter, key=oc.trial_key(reg, arm), registration=reg, arm=arm))
    require(len(set(r['key'] for r in result)) == 16, 'reissued trial')
    return result


def diagnose(events, physical, goal):
    """Derive contact and goal windows afresh; only extrema are retained for bystanders."""
    scene = atlas.SCENES[screen()['test']]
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


def feedback(rows, delta, direction):
    require(type(delta) is list and len(delta) == 7 and delta[0] == 0 and
            all(type(v) is float and math.isfinite(v) for v in delta), 'missing relative position')
    corrections = [140+i*10 for i,d in enumerate(delta) if base.correction(140+i*10,d,direction)]
    change = corrections[0] if corrections else None
    for row in rows:
        require(row['delegate'] is (change is None or row['tick'] < change), 'unexplained change of intent')
    return dict(request_direct_at=change, corrected_at=corrections, dy150_mm=1000*delta[1], dy160_mm=1000*delta[2])


def inspect(ticket, row):
    tag = ticket['id'][:2]
    goal = 'a'+tag[1]
    require(set(row) == {'id','wire','start','online','replay','events','dy','camera_ns'} and
            row['id'] == ticket['id'] and row['start'] == pin(baseline()['runs'][tag]), 'trial order or reset')
    wire = row['wire']
    stats = oc.audit_arm(ticket['registration'], wire)
    calls = wire['rows']
    require(wire['arm'] == ticket['arm'] and wire['key'] == ticket['key'] and
            calls[0]['packet'] == baseline()['runs'][tag]['packet'], 'wrong arm or first packet')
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
    info = feedback(calls,row['dy'],baseline()['fit'][goal]['sign'])
    return dict(**stats, **info, **diagnose(row['events'],physical,goal), camera_pairs=28,
                camera_inside_packet_ns=sum(ns))


def outcome(left,right):
    """left is the reference. Retain the direction even when net SR does not change."""
    require(type(left) is bool and type(right) is bool, 'unavailable is not failure')
    return (('both_fail','gain'), ('loss','both_pass'))[left][right]


def compare(left,right):
    pairs = [v['wire']['rows'] for v in (left,right)]
    data = oc._contrast(*pairs)
    prefix = data['shared_command_prefix']
    a,b = [row['online']['state_trace'] for row in (left,right)]
    require(a[:prefix] == b[:prefix], 'motion drift before a different command')
    data['first_state_difference'] = next((i for i,(u,v) in enumerate(zip(a,b,strict=True)) if u!=v),None)
    return data


def summarize(rows, scores):
    summary = {}
    for name,letter in [('hybrid_to_takeover','C'),('fixed_to_takeover','B'),('fixed_to_hybrid','B')]:
        other = 'C' if name == 'fixed_to_hybrid' else 'D'
        contrasts = {}
        for t in TAGS:
            a,b = t+letter,t+other
            contrasts[t] = dict(**compare(rows[a],rows[b]), **{
                k:outcome(scores[a][k],scores[b][k]) for k in ('strict','tolerant','other_goal')})
        summary[name] = dict(pairs=contrasts, strict=dict(Counter(x['strict'] for x in contrasts.values())))
    arms = {}
    for k,arm in ARMS.items():
        entries = {t:scores[t+k] for t in TAGS}
        tape = {t:rows[t+k]['online']['action_trace'] for t in TAGS}
        fields = ('returned','actionable_returns','accepted_takeovers','takeovers_with_distinct_commands',
                  'upper_calls','skill_calls','camera_pairs','camera_inside_packet_ns','sim_ns','wall_ns',
                  'wait_inside_wall_ns','strict','followed','tolerant','first_pass','other_goal','other_supported')
        arms[arm] = {f:sum(row[f] for row in entries.values()) for f in fields}
        arms[arm].update(strict20=sum(r['strict20'] is True for r in entries.values()),
                         grasped=sum(r['grasp_first'] is not None for r in entries.values()),
                         both_goals=sum(entries[l+'p']['strict'] and entries[l+'r']['strict'] for l in '02'),
                         both_layouts=sum(entries['0'+g]['strict'] and entries['2'+g]['strict'] for g in 'pr'),
                         same_tape_across_layouts=[g for g in 'pr' if tape['0'+g]==tape['2'+g]],
                         same_tape_across_goals=[l for l in '02' if tape[l+'p']==tape[l+'r']])
    return dict(arms=arms, comparisons=summary)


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
                trials=scores, **summarize(rows,scores), participant_score=None)


def load(path):
    def unique(items):
        doc = dict(items)
        require(len(doc)==len(items),'duplicate field')
        return doc
    with gzip.open(path,'rb') as stream:
        body=stream.read(4_000_001)
    require(len(body)<=4_000_000, 'oversized receipt')
    return json.loads(body,object_pairs_hook=unique)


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
