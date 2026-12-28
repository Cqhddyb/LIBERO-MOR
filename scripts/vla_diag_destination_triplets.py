"""Atlas: does each object's actual destination follow a one-object goal edit?

Run with the independent evaluator's initial observation ledger and four
bit streams per episode. This is a diagnostic, not a new joint-success rule.
"""
import argparse
from collections import Counter
from pathlib import Path
import json
import re
import sys

HERE = Path(__file__).resolve().parent
if not (HERE/'kit/verify_native.py').is_file():
    sys.path.insert(0,str(HERE.parent/'experiments/shared/codex-236-atlas-native-start-kit'))
else:
    sys.path.insert(0,str(HERE/'kit'))
import verify_native as inputs
from verify_native import digest, encode, need

GOALS = ('ap-br','ar-bp','ar-br')
ATOMS = ('ap','ar','bp','br')
N = 560
DEST = ('plate','receiver','both','neither')
CASES = ('follows','same_plate','same_receiver','reverse','unresolved')
TOUCH = ('both','split_only','shared_only','neither')
FIXED = ('retained','lost','gained','neither')


def validate(atoms):
    need(type(atoms) is dict and set(atoms)==set(ATOMS) and all(
        type(v) is str and re.fullmatch('[0-7]{560}',v) for v in atoms.values()), 'expected four 560-tick streams')
    for target in 'ab':
        need(all((int(x)^int(y))&4==0 for x,y in zip(atoms[target+'p'],atoms[target+'r'],strict=True)),
             'finger contact cannot depend on destination')


def placement(atoms, obj):
    at_plate,at_receiver = [atoms[obj+d].endswith('3'*10) for d in 'pr']
    dest = ('both' if at_plate else 'receiver') if at_receiver else ('plate' if at_plate else 'neither')
    return dest, bool(re.search('[4-7]',atoms[obj+'p']))


def edit(split,shared,obj):
    left,x = placement(split,obj)
    right,y = placement(shared,obj)
    category = {('plate','receiver'):'follows',('plate','plate'):'same_plate',
                ('receiver','receiver'):'same_receiver',('receiver','plate'):'reverse'}.get((left,right),'unresolved')
    stable = 'b' if obj=='a' else 'a'
    keep = [placement(run,stable)[0]=='receiver' for run in (split,shared)]
    return dict(split=left,shared=right,change=category,contact=TOUCH[3-2*x-y],unchanged=FIXED[3-2*keep[0]-keep[1]])


def triplet(traces):
    """Each object changes from the plate to the second receiver once per triplet."""
    need(type(traces) is dict and set(traces)==set(GOALS),'three different registered instructions required')
    for v in traces.values():
        validate(v)
    return {obj:edit(traces[goal],traces[GOALS[2]],obj) for obj,goal in zip('ab',GOALS[:2],strict=True)}


def count(records):
    need(type(records) is dict and records and all(set(r)==set('ab') for r in records.values()),'missing start or object')
    edits = [r[k] for r in records.values() for k in 'ab']
    def hist(values,keys):
        c = Counter(values)
        need(set(c)<=set(keys),'unregistered category')
        return {k:c[k] for k in keys}
    unresolved = [e for e in edits if e['change']=='unresolved']
    return dict(starts=len(records),edits=len(edits),
                follows_per_start=[sum(sum(e['change']=='follows' for e in r.values())==n
                                       for r in records.values()) for n in range(3)],
                destinations={k:hist((e['shared'] for e in edits if e['split']==k),DEST) for k in DEST},
                changed=hist((e['change'] for e in edits),CASES),
                unresolved_contact=hist((e['contact'] for e in unresolved),TOUCH) if unresolved else None,
                fixed=hist((e['unchanged'] for e in edits),FIXED))


def evaluate(roster,ledger):
    """Group by measured start, never by trial order. No observations are supplied to a policy here."""
    need(type(ledger) is list and len(ledger)==len(roster)>0,'incomplete input')
    groups,seen,identity = {},set(),{}
    for row in ledger:
        need(type(row) is dict and set(row)=={'request','actual','atoms'},'invalid ledger record')
        key = row['request']
        need(type(key) is str and key in roster and key not in seen,'wrong or duplicate request')
        seen.add(key)
        record = roster[key]
        task,actual = record['task'],row['actual']
        inputs.admit(record,actual)
        start,goal = task['start_id'],task['goal']
        need(key==task['request_id'] and goal in GOALS and task['seed']==actual['seed'] and
             task['bddl_sha256']==actual['bddl'] and record['objects'][2]=='plate', 'task drift')
        a,b,plate,receiver = record['objects'][:4]
        predicates = [['on',obj+'_1',plate+'_1'] if atom[1]=='p' else
                      ['in',obj+'_1',receiver+'_1_contain_region']
                      for obj,atom in zip((a,b),goal.split('-'),strict=True)]
        need(len({a,b,plate,receiver})==4 and task['predicates']==predicates and
             key==start+'--'+goal, 'goal and object identities do not match')
        sig = encode([record['objects'],task['physical_sha256'],task['scene_id'],actual['seed'],
                      actual['trace'],actual['end'],actual['rgb']])
        need(identity.setdefault(start,sig)==sig and goal not in groups.setdefault(start,{}), 'different inputs or repeated goal')
        groups[start][goal] = row['atoms']
    events = {s:triplet(v) for s,v in groups.items()}
    return dict(summary=count(events),events=events)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('directory',type=Path)
    ap.add_argument('--pin',required=True)
    ap.add_argument('--ledger',type=Path,required=True)
    args = ap.parse_args()
    roster = inputs.verify(args.directory,args.pin)
    need(digest(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))==
         inputs.load((args.directory/'index.json').read_bytes())['diagnostic'], 'different scorer')
    print(json.dumps(evaluate(roster,inputs.load(args.ledger.read_bytes())),sort_keys=True))
