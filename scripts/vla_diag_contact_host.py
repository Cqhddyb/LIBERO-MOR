"""Evaluate one policy on complete matched contact quartets; score without the simulator."""
import argparse
from collections import Counter
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
QUAL = SCRIPTS.parent/'experiments/shared/codex-410-atlas-contact-count'
sys.path[:0] = [str(SCRIPTS), str(QUAL)]
import vla_diag_pair_host as host
from vla_diag_pair_host import canonical, digest, need, pairs, read, save, source, valid
import read410 as ref
from read410 import task

VERSION = 'atlas-contact-osc-v1'
QUALIFIED = '9f695b10b1939c5ba2c3f729801d6cd8d2e9d35b80f392a05ab03be598abbc48'


def catalog():
    """Derive eligibility again, including the negative control and excluded group."""
    observations = sorted([r for phase in ref.PHASES for r in ref.verify(phase)['records']],
                          key=lambda r:r['index'])
    result = ref.summary(observations,range(16),ref.lock())
    need(ref.pin(result)==QUALIFIED, 'wrong contact screen or outcomes')
    starts = []
    for i in result['eligible']:
        four = [task.generate(i,j)[0] for j in range(4)]
        a = four[0]
        starts.append(dict(id=f'410-{i:02d}', index=i, seed=a['seed'], room=a['room'], items=a['items'],
                           ticks=task.TICKS, wall_limit_ns=task.WALL_NS, screen=observations[i]['screens'][0],
                           requests=[r['request'] for r in four], bddl=[r['bddl'] for r in four],
                           meanings=[r['semantic'] for r in four]))
    need(len(starts)==len({s['screen']['start']['reset'] for s in starts})==15 and
         len({q for s in starts for q in s['requests']})==60, 'duplicate quartet or request')
    return dict(qualification=QUALIFIED, starts=starts)


def host_pin():
    return digest([host.host_pin(),ref.lock(),source(Path(__file__)),source(SCRIPTS/'vla_diag_contact_runtime.py')])


def freeze(cat, ids, upper, skill, config, chunk):
    need(valid(upper) and (skill is None or valid(skill)) and valid(config), 'invalid participant')
    need(type(chunk) is int and 0<chunk<=20 and task.TICKS%chunk==0, 'incomplete control intervals')
    actor = dict(upper=upper,skill=skill,config=config,chunk=chunk)
    selected = pairs.select(cat,ids)
    jobs = []
    for s in selected:
        for role,request in enumerate(s['requests']):
            # An update to the reader, a different order or a subset cannot mint a fresh trial.
            jobs.append(dict(quartet=s['id'],role=role,request=request,bddl=s['bddl'][role],seed=s['seed'],
                             screen=digest(s['screen']),key=digest([task.VERSION,actor,request])))
    return dict(protocol=VERSION, catalog=digest(cat), actor=actor, ids=[s['id'] for s in selected],
                host=host_pin(), jobs=jobs)


def check_plan(cat, plan, pin):
    need(digest(plan)==pin, 'expected a separately held plan commitment')
    need(canonical(freeze(cat,plan['ids'],**plan['actor']))==canonical(plan), 'plan or source drift')


def released_between(rows,contacts):
    if len(contacts)!=2:
        return True
    run = 0
    for frame in rows[contacts[0]['end']:contacts[1]['begin']-1]:
        run = 0 if frame[12] else run+1
        if run>=20:
            return True
    return False


def judge(rows,role):
    """Do not weaken strict. A brief bystander brush never buys a missing touch."""
    need(type(role) is int and role in range(4), 'wrong instruction')
    scores = [task.score(rows,j) for j in range(4)]
    own = scores[role]
    matches = [j for j,s in enumerate(scores) if s['strict']]
    need(len(matches)<=1,'ambiguous trajectory')
    incidental = (own['dwell'] and own['withdrawn20'] and own['nominal20'] and
                  1<=own['other_ticks']<=2 and not (own['inter_ticks'] or own['unsupported_ticks']) and
                  own['max_shift_um2']<=5000**2 and own['max_angle_mdeg']<=5000 and
                  released_between(rows,own['contacts']))
    return dict(**own, limited_brush=incidental, inclusive=incidental or own['strict'],
                completed=matches[0] if matches else None,
                target_pad=any(r[13] & (3<<(2*(role//2))) for r in rows))


def audit(s,actor,job,row,trace):
    need(set(row)=={'binding','signals','sim_us','wall_ns','wait_ns'} and
         canonical(row['binding'])==canonical(job) and
         all(type(row[k]) is int for k in ('sim_us','wall_ns','wait_ns')) and
         row['sim_us']==14_000_000 and 0<row['wait_ns']<row['wall_ns']<s['wall_limit_ns'],
         'wrong instruction or budget')
    counts = host.audit(s,actor,row,trace)
    blocks = trace['blocks']
    switches = [b['at'] for a,b in zip(blocks,blocks[1:]) if a['writer']=='skill' and b['writer']=='direct']
    counts.update(switch_to_direct=len(switches),
                  switch_in_contact=sum(bool(row['signals'][k-1][12]) for k in switches),
                  wall_minus_sim_ns=counts['wall_ns']-counts['sim_ns'])
    return counts


def summarize(rows):
    wrong = Counter()
    matrix = [[0]*5 for _ in range(4)]
    signatures,coverage = {},{}
    for r in rows:
        j,g = r['role'],r['grade']
        passed = g['completed']
        matrix[j][4 if passed is None else passed] += 1
        if passed is not None and passed!=j:
            wrong['both' if (passed^j)==3 else ('count' if (passed^j)==1 else 'object')] += 1
        key = r['quartet']
        signatures.setdefault(key,[]).append(passed)
        coverage.setdefault(tuple(r['meaning']),[]).append(g['strict'])
    correct = [[i==x for i,x in enumerate(sig)] for sig in signatures.values()]
    def pairs_ok(a,b):
        return sum(c[a] and c[b] for c in correct)
    grades = [r['grade'] for r in rows]
    return dict(requests=len(rows),quartets=len(signatures),all_four=sum(all(c) for c in correct),
                both_counts=[pairs_ok(0,1)+pairs_ok(2,3),2*len(correct)],
                both_objects=[pairs_ok(0,2)+pairs_ok(1,3),2*len(correct)],
                meanings=len(coverage),meanings_any=sum(any(x) for x in coverage.values()),
                meanings_all=sum(all(x) for x in coverage.values()),
                by_meaning=[dict(meaning=list(k),strict=sum(v),n=len(v)) for k,v in sorted(coverage.items())],
                matrix=matrix,signatures=signatures,wrong_instruction=dict(wrong),
                nominal_only=sum(g['nominal20'] and not g['strict'] for g in grades),
                lost_support=sum(g['unsupported_ticks']>0 for g in grades),
                bystander_touch=sum(g['other_ticks']>0 for g in grades),
                **{k:sum(g[k] for g in grades) for k in ('strict','limited_brush','inclusive','nominal20',
                                                         'target_pad','dwell','withdrawn20','safe')})


def verify(cat,plan,pin,evidence,seal):
    check_plan(cat,plan,pin)
    need(digest(evidence)==seal and set(evidence)=={'plan','records','traces'} and evidence['plan']==pin and
         all(type(evidence[k]) is list and len(evidence[k])==len(plan['jobs']) for k in ('records','traces')),
         'incomplete or wrong evidence')
    starts = {s['id']:s for s in cat['starts']}
    total,rows = Counter(),[]
    for j,r,t in zip(plan['jobs'],evidence['records'],evidence['traces'],strict=True):
        s = starts[j['quartet']]
        grade = judge(r['signals'],j['role'])
        times = audit(s,plan['actor'],j,r,t)
        total.update(times)
        rows.append(dict(quartet=s['id'],role=j['role'],key=j['key'],meaning=s['meanings'][j['role']],
                         room=s['room'],grade=grade,transport=times))
    return dict(protocol=VERSION,certified=False,pin=pin,seal=seal,card=summarize(rows),transport=dict(total),rows=rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='command',required=True)
    commands.add_parser('list')
    f = commands.add_parser('freeze')
    scope = f.add_mutually_exclusive_group(required=True)
    scope.add_argument('--quartet',action='append')
    scope.add_argument('--all',action='store_true')
    f.add_argument('--chunk',type=int,required=True)
    f.add_argument('--config',required=True)
    r = commands.add_parser('run')
    r.add_argument('--store',type=Path,required=True)
    q = commands.add_parser('score')
    q.add_argument('--evidence',type=Path,required=True)
    q.add_argument('--seal',required=True)
    for sub in (f,r,q):
        sub.add_argument('--plan',type=Path,required=True)
    for sub in (f,r):
        sub.add_argument('--upper',type=Path,required=True)
        sub.add_argument('--skill',type=Path)
    for sub in (r,q):
        sub.add_argument('--pin',required=True)
    a = cli.parse_args()
    cat = catalog()
    if a.command=='list':
        print(canonical(dict(catalog=digest(cat),starts=[{k:s[k] for k in ('id','room','items','meanings')}
                                                       for s in cat['starts']])))
        return
    if a.command in ('freeze','run'):
        upper,skill = source(a.upper),source(a.skill) if a.skill else None
    if a.command=='freeze':
        plan = freeze(cat,a.quartet,upper,skill,a.config,a.chunk)
        save(a.plan,plan)
        print(canonical(dict(pin=digest(plan),requests=len(plan['jobs']))))
        return
    plan = read(a.plan)
    if a.command=='score':
        # Accept compressed evidence published by the organizer as well as raw receipts.
        doc = ref.read(a.evidence) if a.evidence.suffix=='.gz' else read(a.evidence)
        print(canonical(verify(cat,plan,a.pin,doc,a.seal)))
        return
    check_plan(cat,plan,a.pin)
    need((upper,skill)==(plan['actor']['upper'],plan['actor']['skill']), 'changed policy adapter')
    from vla_diag_contact_runtime import dispatch
    dispatch(cat,plan,a.pin,a.store,a.upper,a.skill)


if __name__=='__main__':
    main()
