"""Offline four-cell audit. Does not certify a model, reset, camera or physical run."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

GOALS = ('ap-bp','ap-br','ar-bp','ar-br')
ATOMS = ('ap','ar','bp','br')
FINGERS = ('a','b','p','r','cup')
TYPES = ('follows','reverse','same_tray','same_basket','unresolved')
SCHEMA = 'atlas-destination-square-controls-v1'


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique(pairs):
    need(len(dict(pairs))==len(pairs),'duplicate field')
    return dict(pairs)


def read(path):
    need(path.is_file() and not path.is_symlink(),'missing or indirect input')
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def encoded(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def digest(x):
    return sha256(encoded(x)).hexdigest()


def valid(x):
    return type(x) is str and re.fullmatch('[a-f0-9]{64}',x) is not None


def index(doc,pin):
    need(valid(pin) and digest(doc)==pin and set(doc)=={'schema','card','camera_admitted','policy_calls','entries'}
         and doc['schema']==SCHEMA and doc['camera_admitted'] is None and valid(doc['card']) and
         type(doc['policy_calls']) is int and doc['policy_calls']==0, 'wrong candidate roster')
    entries = doc['entries']
    need(type(entries) is list and entries and len(entries)%4==0,'incomplete panel')
    lookup,starts,resets,slots = {},set(),set(),set()
    for i in range(0,len(entries),4):
        group = entries[i:i+4]
        slot,start,reset = (group[0][k] for k in ('slot','start','reset'))
        need(type(slot) is int and slot>=0 and slot not in slots and type(start) is str and start not in starts
             and valid(reset) and reset not in resets, 'start reused')
        starts.add(start)
        resets.add(reset)
        slots.add(slot)
        for goal,e in zip(GOALS,group,strict=True):
            need(set(e)=={'slot','path','goal','start','reset','request','semantic','bddl','metadata','witness'}
                 and e['goal']==goal and e['path']==f'slot-{slot:03}/{goal}' and e['request']==start+'--'+goal
                 and e['start']==start and e['reset']==reset and type(e['slot']) is int and e['slot']==slot and
                 all(valid(e[k]) for k in ('semantic','bddl','metadata','witness')), 'wrong goal or provenance')
            lookup[e['request']] = e
        need(len({e['semantic'] for e in group})==4, 'collapsed meanings')
    for field in ('request','witness','metadata','bddl'):
        need(len(entries)==len({e[field] for e in entries}),'duplicate '+field)
    return lookup


def verify(folder,pin):
    """Require the exact evaluator files; a changed instruction is not a new condition."""
    need(folder.is_dir() and not folder.is_symlink(),'not a kit')
    folder = folder.resolve()
    doc = read(folder/'manifest.json')
    entries = index(doc,pin)
    required = {folder/'manifest.json'}
    for e in entries.values():
        sub = folder/e['path']
        need(sub.is_dir() and sub.resolve()==sub, 'indirect task directory')
        request,bddl = sub/'request.json',sub/'episode.bddl'
        meta = read(request)
        need(request.read_bytes()==encoded(meta)+b'\n' and digest(meta)==e['metadata'] and
             bddl.is_file() and not bddl.is_symlink() and sha256(bddl.read_bytes()).hexdigest()==e['bddl']
             and meta['bddl_sha256']==e['bddl'] and meta['request_id']==e['request'] and
             meta['start_id']==e['start'] and meta['goal']==e['goal'] and meta['semantic_id']==e['semantic']
             and digest(sorted(meta['predicates']))==e['semantic'], 'wrong evaluator material')
        required.update((request,bddl))
    actual = {f for f in folder.rglob('*') if not f.is_dir() or f.is_symlink()}
    need(actual==required,'extra or missing kit content')
    return doc


def endpoint(goal,atoms,fingers):
    need(goal in GOALS,'unknown assignment')
    for obj,keys in ((atoms,ATOMS),(fingers,FINGERS)):
        need(type(obj) is dict and set(obj)==set(keys) and
             all(type(v) is str and re.fullmatch('[0-3]{560}',v) for v in obj.values()),'incomplete event streams')
    placed = []
    for obj in 'ab':
        choices = [dest for dest,opposite in (('p','r'),('r','p'))
                   if atoms[obj+dest].endswith('3'*10) and not set('13').intersection(atoms[obj+opposite][-10:])
                   and fingers[obj].endswith('0'*10)]
        placed.append(choices[0] if choices else None)
    strict = all(set(atoms[k][-10:])<=set('13') for k in goal.split('-')) and all(
                 s.endswith('0'*10) for s in fingers.values())
    return strict,placed


def compare(panel,axis):
    counts = Counter({k:0 for k in TYPES})
    total = fixed = joint = preserved = 0
    for g,(ok,left) in panel.items():
        if g[1+3*axis]!='p':
            continue
        h = list(g)
        h[1+3*axis] = 'r'
        other,right = panel[''.join(h)]
        tag = {('p','r'):'follows',('r','p'):'reverse',('p','p'):'same_tray',('r','r'):'same_basket'}.get(
            (left[axis],right[axis]),'unresolved')
        kept = left[1-axis]==right[1-axis]==g[1+3*(1-axis)]
        total += 1
        counts[tag] += 1
        joint += ok and other
        fixed += kept
        preserved += tag=='follows' and kept
    need(total==2,'missing comparison')
    return dict(counts,edges=total,fixed_correct=fixed,strict_both=joint,follow_and_preserve=preserved)


def score(doc,pin,ledger,protocol):
    roster = index(doc,pin)
    need(valid(protocol) and type(ledger) is list and len(ledger)==len(roster),'need the complete frozen set')
    starts,images = defaultdict(dict),{}
    seen = set()
    by_meaning = defaultdict(list)
    for row in ledger:
        need(type(row) is dict and set(row)=={'request','protocol','reset','front','wrist','atoms','fingers'} and
             row['protocol']==protocol and row['request'] in roster and row['request'] not in seen,
             'wrong protocol or duplicate, missing or unregistered request')
        entry = roster[row['request']]
        seen.add(row['request'])
        slot,goal = entry['slot'],entry['goal']
        frame = (row['front'],row['wrist'])
        need(all(map(valid,frame)) and frame[0]!=frame[1] and images.setdefault(slot,frame)==frame and
             row['reset']==entry['reset'],'changed reset or unpaired views')
        observation = endpoint(goal,row['atoms'],row['fingers'])
        starts[slot][goal] = observation
        by_meaning[entry['semantic']].append(observation[0])
    hist = Counter({str(k):0 for k in range(5)})
    totals = [Counter(),Counter()]
    for group in starts.values():
        need(set(group)==set(GOALS), 'partial start')
        hist[str(sum(flag for flag,_ in group.values()))] += 1
        for i in range(2):
            totals[i].update(compare(group,i))
    passed = sum(int(k)*v for k,v in hist.items())
    macro = sum(sum(flags)/len(flags) for _,flags in sorted(by_meaning.items()))/len(by_meaning)
    return dict(schema='destination-square-audit-v1',kit=pin,protocol=protocol,
                ledger=digest(sorted(ledger,key=lambda x:x['request'])),starts=len(starts),n=len(roster),
                strict=passed,strict_rate=passed/len(roster),meanings=len(by_meaning),semantic_macro=macro,
                starts_by_count=dict(hist),any_success=len(starts)-hist['0'],all_four=hist['4'],
                changes={k:dict(v) for k,v in zip('AB',totals,strict=True)},
                evidence='uncertified_event_audit',camera_admitted=None,official_policy_score=None)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kit',type=Path)
    parser.add_argument('--pin',required=True)
    parser.add_argument('--ledger',type=Path)
    parser.add_argument('--protocol')
    args = parser.parse_args()
    doc = verify(args.kit,args.pin)
    if args.ledger:
        print(encoded(score(doc,args.pin,read(args.ledger),args.protocol)).decode())
    else:
        need(args.protocol is None,'no ledger')
        print('Verified candidate requests:',len(doc['entries']),'| no camera admission or policy score')
