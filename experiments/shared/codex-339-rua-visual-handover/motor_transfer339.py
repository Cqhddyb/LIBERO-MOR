"""Motor target exposure within a fixed two-controller visual handback experiment.

A bank is fixed for both actors during each trial. Compare outcomes by request,
not as 64 independent tasks. Recount with --verify; never reissue a physical key.
"""
import argparse
from functools import lru_cache
import gzip
from itertools import combinations
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import motor_starts339 as starts
from motor_starts339 import (ORDER, HERE, gate, motor, read, encode, require, digest,
                             reset, save, load, valid, pin, q, paths)
from gate339 import oc, live
import paired333 as paired
import read_hold339 as earlier

SCHEMA = 'visual-handback-motor-crossover-v1'
START = 'e45d44eae6990b7d5fdcf72b8b106da0aa9c0487899e7d6f84f67fca0d90379a'


@lru_cache(maxsize=1)
def baseline():
    inputs = read(HERE/'motor-starts.json')
    starts.verify(inputs, START)
    return inputs


def tickets():
    history = gate.tickets()+earlier.tickets()+earlier.clean.tickets()+earlier.old.tickets()
    used = {j['key'] for j in history}
    require(len(used)==68,'ambiguous prior key')
    jobs = []
    for i,label in enumerate(ORDER):
        task = motor.design()['requests'][label]
        require(task['gate'] is False and task['target']==label[0], 'wrong split')
        for who in ('12' if i%2==0 else '21'):
            reg = gate.registration(label,who,i)
            for arm in oc.order(i):
                role, = [k for k,v in paired.ROLES.items() if arm==v]
                key = oc.trial_key(reg,arm)
                require(key not in used,'duplicate trial')
                used.add(key)
                jobs.append(dict(id=label+who+role,request=label,bank=who,arm=arm,key=key,registration=reg))
    require(len(jobs)==64 and len(used)==132, 'missing cell')
    return jobs


def contract():
    baseline()
    return dict(schema=SCHEMA, plan=gate.PLAN, fit=gate.FIT, starts=START, training_gate=starts.GATE,
                jobs=tickets(), code={p.name:digest(p) for p in (Path(__file__), Path(paired.__file__),
                                                                 Path(earlier.__file__))})


def inspect(job, row):
    label = job['request']
    ref = baseline()['starts'][label]
    task = motor.design()['requests'][label]
    stats = gate.check_motion(job,row,ref,baseline()['distances'][label],task)
    require(task['gate'] is False, 'training arm used as evaluation')
    return dict(**stats, correct_first_grasp=stats['first_grasp']['correct'],
                taught=job['bank']==task['target'], target=task['target'], bank=job['bank'])


def cross_fit(taught, withheld):
    """Unlike two permissions, distinct motor fits need not agree on proposals."""
    require(taught['id'][:4]==withheld['id'][:4] and taught['id'][5]==withheld['id'][5] and
            taught['id'][4]!=withheld['id'][4] and taught['id'][0]==taught['id'][4] and
            taught['start']==withheld['start'] and taught['choice']==withheld['choice'], 'nonmatched crossover')
    a,b = [r['wire']['rows'] for r in (taught,withheld)]
    u,v = [[c for block in calls for c in block['applied']] for calls in (a,b)]
    commands = earlier.differences(u,v)
    prefix = 280 if commands['first'] is None else commands['first']
    x,y = [r['online']['state_trace'] for r in (taught,withheld)]
    require(x[:prefix]==y[:prefix] and all(a[i]['packet']==b[i]['packet']
            for i in range(min(28,prefix//10+1))), 'unmatched observation or motion prefix')
    if prefix==280:
        require(all(encode(taught[k])==encode(withheld[k]) for k in ('online','events')),
                'same commands but inconsistent outcome')
    return dict(command=commands,state=earlier.differences(x,y))


def group(labels, who, rows, scores, jobs):
    """One actual target and one motion bank. Never mix actors in a generic card."""
    plans,cases = [],[]
    for label in labels:
        subset = [j for j in jobs if j['request']==label and j['bank']==who]
        trials = [rows[j['id']] for j in subset]
        reg = subset[0]['registration']
        for a,b in combinations(trials,2):
            gate.old.compare(a,b)
        transport = dict(registration=reg,arms=[r['wire'] for r in trials])
        verdicts = {r['wire']['key']:dict(receipt=pin(r['wire']),replay=r['replay'],
                    **{k:scores[r['id']][k] for k in paired.ENDPOINTS}) for r in trials}
        plans.append(pin(reg))
        cases.append(dict(transport=transport,seal=pin(transport),verdicts=verdicts))
    return paired.summarize(plans,cases)


def identity(label, taught):
    return label + (label[0] if taught else str(3-int(label[0])))


def exposure(labels, scores, taught):
    """Eight equally weighted requests overall, four per target; one bit per permission."""
    results = {}
    for field in ('strict','correct_first_grasp','tolerant','supported','first_pass'):
        patterns = []
        for t in labels:
            key = identity(t,taught)
            flags = [scores[key+k][field] for k in paired.ROLES]
            require(all(type(b) is bool for b in flags), 'missing endpoint')
            patterns.append(''.join('1' if b else '0' for b in flags))
        results[field] = paired.transitions(patterns)
    by_arm = {}
    for k in paired.ROLES:
        subset = [scores[identity(t,taught)+k] for t in labels]
        totals = {f:sum(r[f] for r in subset) for f in ('returned','actionable_returns','accepted_takeovers',
                  'camera_pairs','upper_calls','skill_calls','sim_ns','wall_ns','wait_inside_wall_ns',
                  'camera_inside_packet_ns','other_run3','other_contact_ticks')}
        by_arm[k] = dict(**totals,
            strict20=paired.rate(sum(r['strict20'] is True for r in subset),sum(r['followed'] for r in subset)),
            lost_at_end=paired.rate(sum(r['endpoint_strict_loss'] is True for r in subset),
                                    sum(r['strict_first'] is not None for r in subset)))
    return dict(endpoints=results,by_arm=by_arm)


def compare_exposure(labels, scores):
    diffs = {}
    for k in paired.ROLES:
        before = [scores[identity(t,True)+k] for t in labels]
        after = [scores[identity(t,False)+k] for t in labels]
        fields = {}
        for f in ('strict','correct_first_grasp','tolerant','supported','first_pass','strict20'):
            cells = dict(both_pass=0,both_fail=0,gain=0,loss=0,unpaired=0)
            for a,b in zip(before,after,strict=True):
                if f=='strict20' and not (a['followed'] and b['followed']):
                    cells['unpaired']+=1
                else:
                    cells[gate.old.outcome(a[f],b[f])]+=1
            fields[f]=cells
        diffs[k] = fields
    return dict(requests=len(labels), taught=exposure(labels,scores,True), withheld=exposure(labels,scores,False),
                taught_to_withheld=diffs)


def verify(doc, seal):
    jobs = tickets()
    require(valid(seal) and pin(doc)==seal and set(doc)=={'schema','jobs','starts','trials'} and
            doc['schema']==SCHEMA and doc['jobs']==pin(jobs) and doc['starts']==START and
            type(doc['trials']) is list and len(doc['trials'])==len(jobs)==64, 'invalid or partial roster')
    scores = {j['id']:inspect(j,r) for j,r in zip(jobs,doc['trials'],strict=True)}
    rows = {r['id']:r for r in doc['trials']}
    require(len(scores)==len(rows)==64, 'not a complete crossing')
    comparisons, groups = {},{}
    for target in '12':
        labels = [t for t in ORDER if t[0]==target]
        comparisons[target] = sheet = compare_exposure(labels,scores)
        for who in '12':
            card = group(labels,who,rows,scores,jobs)
            groups[target+who]=card
            condition = 'taught' if target==who else 'withheld'
            require(all(encode(card['endpoints'][f])==encode(sheet[condition]['endpoints'][f])
                        for f in paired.ENDPOINTS), 'inconsistent card')
    comparisons['all'] = compare_exposure(ORDER,scores)
    paths_by_role = {t+k:cross_fit(rows[identity(t,True)+k],rows[identity(t,False)+k])
                     for t in ORDER for k in paired.ROLES}
    return dict(schema=SCHEMA,seal=seal,starts=START,jobs=pin(jobs),qualified_starts=4,requests=8,
                comparisons=32,trials=64,physical_replays=64,details=scores,by_target_and_bank=groups,
                paired_by_exposure=comparisons,action_changes=paths_by_role,participant_score=None)


def read_both(folder):
    a,b = [load(folder/('motor-'+t+'.json.gz')) for t in '12']
    require(all(set(p)=={'schema','jobs','starts','trials'} and len(p['trials'])==32 for p in (a,b)) and
            all(a[k]==b[k] for k in ('schema','jobs','starts')), 'requires both matching parts')
    return dict(a,trials=a['trials']+b['trials'])


def check_initial(label, initial):
    require(encode(initial)==encode(baseline()['starts'][label]), 'handover changed')


def measure(root, spec, source, training):
    root.mkdir(mode=0o700,exist_ok=False)
    save(root/'reserved.json',spec)
    doc = dict(schema=SCHEMA,jobs=pin(spec['jobs']),starts=START,trials=[])
    for j in spec['jobs']:
        start,row = gate.acquire(root,spec,j,Path(__file__).resolve(),source,training)
        check_initial(j['request'],start)
        inspect(j,row)
        doc['trials'].append(row)
    seal = pin(doc)
    report = verify(doc,seal)
    for t in '12':
        shard = dict(doc,trials=[r for r in doc['trials'] if r['id'][0]==t])
        with (root/('motor-'+t+'.json.gz')).open('xb') as f:
            f.write(gzip.compress(encode(shard)+b'\n',mtime=0))
    require(encode(read_both(root))==encode(doc), 'changed archive')
    save(root/'motor-card.json',report)
    print('verified all',seal,flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--measure',type=Path)
    mode.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--source',type=Path)
    cli.add_argument('--training',type=Path)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--ticket')
    cli.add_argument('--phase',choices=('online','replay'))
    args = cli.parse_args()
    if args.verify:
        report = verify(read_both(args.verify),args.pin)
        require(encode(read(args.verify/'motor-card.json'))==encode(report),'different card')
        print(encode(report).decode())
        return
    spec = contract()
    require(args.source and args.training and args.pin==pin(spec) and sys.version.split()[0]==reset.PROFILE['python']
            and sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode,'unregistered request')
    source,training = args.source.resolve(),args.training.resolve()
    if args.child:
        require(args.ticket and args.phase,'need a ticket')
        j, = [item for item in spec['jobs'] if item['id']==args.ticket]
        label = j['request']
        task = motor.design()['requests'][label]
        require(task['gate'] is False and label in ORDER,'comparison only')
        gate.arm(args.child.resolve(),spec,j,task,args.phase,lambda r:check_initial(label,r),source,training)
        return
    root = (args.measure or args.check).resolve()
    live.check_paths(root,spec)
    for key in ('1','2'):
        gate.restore(key,source)
    q.learner(training)
    if args.check:
        print(pin(spec),pin(spec['jobs']),len(spec['jobs']))
        return
    measure(root,spec,source,training)


if __name__=='__main__':
    main()
