"""Recount the frozen shared assignments, join by physical start, export only four-way witnesses."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import independent270 as audit
import run270 as run
from run270 import encode, need, plan, read, save, sha, square


def eligible(s,goal,streams):
    # The endpoint test on one object ignores the other object's score. It is not joint strict.
    ok = []
    for obj,atom in zip((s.a,s.b),goal.split('-'),strict=True):
        codes = streams['atoms'][atom]
        other, = [v for k,v in streams['atoms'].items() if k!=atom and k[0]==atom[0]]
        finger = streams['fingers'][obj+'_1']
        ok.append(all(x=='3' and y in '02' and z=='0' for x,y,z in zip(codes[-10:],other[-10:],finger[-10:],strict=True)))
    return ok


def join(jobs,rows,prior_jobs,prior):
    flags,groups,edges = [],{},[]
    for work,receipts,check,wanted in [(jobs,rows,run.inspect,square.SHARED),
                                       (prior_jobs,prior,plan.old.inspect,square.SPLIT)]:
        for i,(j,r) in enumerate(zip(work,receipts,strict=True)):
            s = square.SCENES[j['scene']]
            m,text = s.compile(0,j['goal'])
            k = j['goal']
            need(j['start']==m['start_id'] and j['bddl']==m['bddl_sha256']==sha(text.encode()) and
                 j['request']==m['request_id'] and j['semantic']==m['semantic_id'] and k==wanted[i%2],
                 'request mismatch')
            outcome = check(i,r)
            if k in square.SHARED:
                flags.append(outcome)
            local = eligible(s,k,r['physical']['streams'])
            group = groups.setdefault(j['slot'],{})
            need(k not in group and (not outcome['witnessed'] or all(local)), 'duplicate or inconsistent target')
            group[k] = (j,outcome,local)
    both,complete = [],[]
    support = Counter()
    for slot,data in groups.items():
        need(set(data)==set(square.GOALS) and all(len({j[k] for j,_,_ in data.values()})==1
             for k in ['scene','seed','start','reset','end','trace']), 'incomplete matched square')
        valid = {k for k,(_,f,_) in data.items() if f['witnessed']}
        support[len(valid)] += 1
        if set(square.SHARED)<=valid:
            both.append(slot)
        if len(valid)==4:
            complete.append(slot)
        for i,left,right in square.edges():
            _,a,x = data[left]
            _,b,y = data[right]
            edges.append(dict(axis='AB'[i],changed=x[i] and y[i],fixed=x[1-i] and y[1-i],
                              strict=a['strict'] and b['strict'],witness={left,right}<=valid))
    need(len(edges)==4*len(groups)==2*len(jobs), 'incomplete contrasts')
    overview = {name:{k:sum(e[k] for e in edges if e['axis']==name) for k in ('changed','fixed','strict','witness')}
                for name in 'AB'}
    counts = {k:sum(f[k] is True for f in flags) for k in flags[0] if k!='first_strict'}
    core = dict(plan=run.PLAN,receipts=sha(encode(rows)),verdicts=sha(encode(flags)),controls=len(rows),
                totals=counts,paired_slots=both,square_slots=complete,edges=overview)
    return core,flags,{str(k):support[k] for k in range(5)}


def build(full):
    jobs,rows,old,prior = audit.inputs(full)
    core,flags,support = join(jobs,rows,old,prior)
    need(encode(core)==encode(audit.recount(full)),'independent reader disagrees')
    complete = set(core['square_slots'])
    def summary(ids):
        return dict(n=len(ids),witnesses=sum(flags[i]['witnessed'] for i in ids),
                    strict=sum(flags[i]['strict'] for i in ids),tolerant=sum(flags[i]['tolerant'] for i in ids),
                    both=len({jobs[i]['slot'] for i in ids}&set(core['paired_slots'])),
                    square=len({jobs[i]['slot'] for i in ids}&complete))
    surfaces = {s:summary([i for i,j in enumerate(jobs) if square.SCENES[j['scene']].arena==s])
                for s in plan.p.SURFACES}
    goals = {g:summary([i for i,j in enumerate(jobs) if j['goal']==g]) for g in square.SHARED}
    for record in goals.values():
        for field in ('both','square'):
            record.pop(field)
    impacts = Counter()
    for r,f in zip(rows,flags,strict=True):
        logs = r['physical']['streams']['collateral']
        moved = {k for k,x in logs['by_body'].items() if not x['within_limits']}
        if moved:
            impacts['any'] += 1
            impacts['strict'] += int(f['strict'])
            impacts['cup'] += int('white_yellow_mug_1' in moved)
            impacts['unused_bin'] += int(bool(moved-{'white_yellow_mug_1'}))
            impacts['zero_body_touches'] += int(logs['contact_ticks']==0)
    return dict(schema='atlas-destination-square-check-v1',phase='full' if full else 'pilot',core=core,
                reused_plan=plan.old.PLAN,reused_controls=len(prior),slots=len(jobs)//2,
                split_witnesses=sum(plan.old.inspect(i,r)['witnessed'] for i,r in enumerate(prior)),
                by_surface=surfaces,by_goal=goals,slots_by_witness_count=support,
                joint_strict_ever=sum(f['first_strict'] is not None for f in flags),
                missing_controls=[i for i,f in enumerate(flags) if not f['witnessed']],
                shared_meanings=len({j['semantic'] for j in jobs}),
                witnessed_shared_meanings=len({j['semantic'] for j,f in zip(jobs,flags,strict=True) if f['witnessed']}),
                complete_meanings=len({j['semantic'] for j in jobs+old if j['slot'] in complete}),
                complete_requests=4*len(complete),edges_per_axis=len(jobs),impact=dict(impacts),
                policy_calls=0,policy_score=None,camera_intersection=None)


def export(card,out):
    need(card['phase']=='full' and out is not None,'no pilot export')
    jobs,rows,old,prior = audit.inputs(True)
    lookup = {(j['slot'],j['goal']):(j,r['replay']) for j,r in zip(jobs+old,rows+prior,strict=True)}
    out.mkdir(parents=True,exist_ok=False)
    entries = []
    for slot in card['core']['square_slots']:
        folder = out/f'slot-{slot:03}'
        s = run.cpu.scene(slot)
        square.export(s.id,folder)
        for goal in square.GOALS:
            j,receipt = lookup[slot,goal]
            prefix = folder/goal
            meta = read(prefix/'request.json')
            need(sha((prefix/'episode.bddl').read_bytes())==j['bddl'] and
                 encode(meta)==encode(square.SCENES[s.id].compile(0,goal)[0]),'bad export')
            entries.append(dict(slot=slot,path=prefix.relative_to(out).as_posix(),goal=goal,start=j['start'],
                                reset=j['reset'],request=j['request'],semantic=j['semantic'],bddl=j['bddl'],
                                metadata=sha(encode(meta)),witness=receipt))
    need(len(entries)==len({e['request'] for e in entries})==card['complete_requests'], 'duplicate export')
    bundle = dict(schema='atlas-destination-square-controls-v1',card=sha(encode(card)),
                  camera_admitted=None,policy_calls=0,entries=entries)
    save(out/'manifest.json',bundle)
    return sha(encode(bundle))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('scope',choices=('pilot','full'))
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--out',type=Path)
    args = parser.parse_args()
    result = build(args.scope=='full')
    if args.scope=='full':
        if args.write:
            save(HERE/'card.json',result)
        need(encode(read(HERE/'card.json'))==encode(result),'unexpected published card')
    else:
        need(not args.write and args.out is None, 'pilot does not authorize a release')
    print(sha(encode(result)),result)
    if args.out:
        print('manifest',export(result,args.out))
