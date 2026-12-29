"""Regenerate the 1,200-branch bank from reset-matched original and exchanged receipts, stdlib only."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/n) for n in ('codex-270-atlas-destination-square','codex-282-rua-square-swap',
                                            'codex-283-rua-visual-tool-binding')]
import independent270 as old
import audit282 as swap
import tools283 as router
from audit282 import read,pin,dump,require,valid
import vla_diag_rua_physical_tools as physical
import vla_diag_destination_square_audit as alt

PLAN = '49eea6459026400c1753540440aee0ca2720bf46f56e9d7eaf3d9908c83a04f3'
PARENT = '3173d6d13973c792c26a9ab83bdd636aa93b2eec3ef745f44babb7cef82c0fa3'
ROSTER = 'd967d6af59f3384058693a13ecf4686f1b66fcb5ccbf2ffda235b57ab47fe03b'
PILOT = 'b0f8273581909ac1e6e0768c9232d7548701f9a587a27f2c34fb1d1871e93936'
REST = 'ebaff283bc8282ae998aac69b39e19038566791f13cedcedf8b9fc0a27c33f51'


def original(entries):
    jobs,rows,split,prior = old.inputs(True)
    index = {}
    for schedule,receipts,counter in [(jobs,rows,old.count),(split,prior,old.split.count)]:
        for i,(j,row) in enumerate(zip(schedule,receipts,strict=True)):
            key = j['slot'],j['goal']
            require(key not in index,'duplicate original')
            index[key] = j,row,counter(i,j,row)
    require(len(index)==700,'incomplete original ledger')
    result = {}
    for t,v in entries:
        j,row,own = index[t['slot'],t['goal']]
        require(own['witnessed'] and row['replay']==v['witness'] and all(j[k]==v[k] for k in
                ('slot','goal','request','bddl','scene','seed','reset','semantic','trace','end')),'wrong original branch')
        result[t['key']] = dict(camera=t['key'],scene=v['scene'],goal=t['goal'],receipt=row['replay'],
                              streams=row['physical']['streams'],own=own)
    require(len(result)==604,'missing source keys')
    return result


def branch_plan(entries,refs):
    jobs = swap.identities(entries)
    snaps = read(swap.HERE/'pilot.json.gz')+read(swap.HERE/'rest.json.gz')
    require(pin(snaps)==PARENT and pin(refs)==ROSTER,'unregistered frames')
    source = {j['key']:(j,row) for j,row in zip(jobs,snaps,strict=True)}
    branches = []
    for r in refs:
        j,row = source[r['keys'][1]]
        require(j['reference']==r['keys'][0] and j['key']==row['ticket']['key'] and row['capture'] and
                all(r[k]==j[k] for k in ('goal','slot','scene','semantic')),'changed visual inputs')
        tool = ''.join('B' if c=='r' else 'T' for c in j['goal'][1::3][::-1])
        d = dict(slot=j['slot'],scene=j['scene'],goal=j['goal'],seed=j['seed'],camera=j['key'],
                 request=j['request_id'],bddl=j['bddl_sha256'],reset=pin(row['physical']),tool=tool)
        branches.append(dict(d,key=pin(['two-bin-physical-delegation-v1',PARENT,old.split.ROSTER,old.PLAN,d])))
    require(pin(branches)==PLAN,'changed physical roster')
    return branches


def exchanged(i,j,row):
    d = row['physical']
    require(set(row)=={'ticket','physical','replay'} and pin(row['ticket'])==pin(dict(index=i,key=j['key'],roster=PLAN))
            and row['replay']==pin(d) and d['reset']==j['reset'] and d['sim_us']==28_000_000 and
            all(valid(d[k]) for k in ('commands','states')),'unbound motion')
    g = j['goal']
    scene = physical.swap.SCENES[j['scene']]
    s = d['streams']
    bodies = [name+'_1' for name in scene.objects]
    masks = {k:s['fingers'][b] for k,b in zip(alt.FINGERS,bodies,strict=True)}
    strict,_ = alt.endpoint(g,s['atoms'],masks)
    own = physical.rescore(j['scene'],g,s)
    require(own['strict']==strict,'different endpoint')
    for name,event,start in zip(bodies[:2],d['events'],(0,280),strict=True):
        seq = s['fingers'][name][start:start+280]
        eligible = {t for t in range(3,281) if seq[t-3:t]=='333'}
        known = [k for k in event if k is not None]
        require(len(event)==3 and event==sorted(known)+[None]*(3-len(known)) and
                event[0]==min(eligible,default=None) and all(type(k) is int and k in eligible for k in known),
                'inconsistent transport event')
    grip,lift,carry = [None not in col for col in zip(*d['events'],strict=True)]
    own.update(both_gripped=grip,both_lifted=lift,both_carried=carry,
               witnessed=carry and strict and own['supported'] and not own['reversed_predicate'])
    return dict(camera=j['camera'],scene=j['scene'],goal=g,receipt=row['replay'],streams=s,own=own)


def evidence(pilot=False):
    report,refs = swap.recount()
    require(pin(report)==pin(read(swap.HERE/'card.json')) and pin(refs)==ROSTER,'different admitted starts')
    _,entries = swap.base.inputs()
    jobs = branch_plan(entries,refs)
    first = original(entries)
    rows = old.load(HERE/'pilot.json.gz',PILOT)
    if pilot:
        refs,jobs = refs[:16],jobs[:16]
    else:
        require(valid(REST),'remaining motions not sealed')
        rows += old.load(HERE/'rest.json.gz',REST)
    bank = {}
    for i,(r,j,row) in enumerate(zip(refs,jobs,rows,strict=True)):
        src = first[r['keys'][0]]
        dst = exchanged(i,j,row)
        bank[r['slot'],0,j['tool'][::-1]] = src
        bank[r['slot'],1,j['tool']] = dst
    require(len(bank)==2*len(refs)==len({e['receipt'] for e in bank.values()}),'incomplete or duplicate motion')
    return refs,bank


def subset(bank,refs):
    slots = {r['slot'] for r in refs}
    return {k:v for k,v in bank.items() if k[0] in slots}


def census(refs,bank):
    def stats(records):
        return dict(branches=len(records),**{k:sum(q['own'][k] is True for q in records) for k in
                    ('both_gripped','both_lifted','both_carried','strict','supported','witnessed','lost',
                     'followed','strict20','other_run3')})
    rows = [b for (_,i,_),b in bank.items() if i==1]
    groups = {r['slot'] for r in refs}
    counts = Counter(sum(bank[s,1,t]['own']['strict'] for t in physical.swap.TOOLS) for s in groups)
    return dict(starts=len(groups),original=stats([b for (_,i,_),b in bank.items() if not i]),exchanged=stats(rows),
                by_surface={k:stats([q for q in rows if q['scene'].split('--')[1]==k]) for k in swap.base.ROOMS},
                by_goal={k:stats([q for q in rows if q['goal']==k]) for k in physical.GOALS},
                by_strict_count={str(k):counts[k] for k in range(5)},
                bank=pin([list(k)+[v['receipt']] for k,v in sorted(bank.items())]))


def compare(refs,answers,table):
    report = physical.score(refs,answers,table)
    choices = physical.visual.card(refs,answers)
    for menu,panels in report['menus'].items():
        for view,summary in panels.items():
            totals = summary['total']
            source = choices['menus'][menu][view]
            require(totals['correct_success']+totals['correct_failure']==source['selected_correct'] and
                    all(v['both_selected']==source['by_goal'][k]['both'] for k,v in summary['pairs'].items()),
                    'changed selection counts')
    return report


def archived():
    refs,bank = evidence()
    log = router.verify()
    result = dict(physical=census(refs,bank),router=pin(log),plan=PLAN,receipts=[PILOT,REST])
    for phase,(plan,part) in router.exam.panels().items():
        records = read(router.HERE/(phase+'.json.gz'))
        require(pin(records)==log[phase]['receipts'] and pin(plan)==log[phase]['plan'],'changed log')
        answers = {r['question']:r['letter'] for r in records['calls']}
        table = physical.matrix(part,subset(bank,part))
        result[phase] = compare(part,answers,table)
    return result


if __name__=='__main__':
    require(sys.argv[1:] in ([],['pilot']),'unexpected arguments')
    if len(sys.argv)>1:
        print(dump(census(*evidence(True))).decode())
    else:
        report = archived()
        require(pin(report)==pin(read(HERE/'card.json')),'archived result changed')
        print(dump(report).decode())
