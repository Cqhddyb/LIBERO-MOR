"""Which target evidence was available BEFORE the first altered command?

For complete, organizer-verified, single-target Open Control quartets only.
This is a diagnostic of observed timing, not a task judge or an actor input.
"""
import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import paired333 as paired
from paired333 import oc, pin, require, valid

EXAMPLES = ('338','339','hold1','hold2','341')
PAIRS = ('BD','CD')
STATES = ('unchanged','unconfirmed','bilateral','other_contact','gap_closed','gap_opened')
SEALS = {'338':'d2c3504ac09a697e61f9ede824daca19fae019e08ba829b8dbe1b5c361340433',
         '339':'98892e435af22cd768385181aff6adc8c77e6dc7b328718af55655a617c6f5de',
         'hold':'fdeebcb195da518d74f63ec5dbb5762240ff54b72878297eac38f93eb17e0ca6',
         '341':'bd39c8d3c6d8bd66b5b0d28e3e9375cee70f3a44d0542c3018a889918f02f408'}


def before(contact, closing, goal, k):
    """k executed commands produce samples 1..k. Command k has NOT run yet."""
    require(type(k) is int and 0<=k<oc.TICKS, 'invalid command index')
    c = contact[:k]
    start = c.find('777')
    last = len(c.rstrip('0'))
    if start<0:
        stage = 'unconfirmed'
    elif last==k:
        stage = 'bilateral' if c[-1]=='7' else 'other_contact'
    else:
        stage = 'gap_opened' if '0' in closing[last:k] else 'gap_closed'
    gap = k-last if last else None
    return dict(stage=stage,command_index=k,first_three_step=None if start<0 else start+3,
                last_touch_step=last or None,no_touch_steps=gap,no_touch_ms=None if gap is None else gap*50,
                goal_seen='1' in goal[:k],contact_code=c[-1:] or None)


def after(stream,k,gap):
    # Only runs entirely AFTER the split qualify here, even if contact spans the boundary.
    c = stream['contact'][k:]
    i = c.find('777')
    first = next((t for t,v in enumerate(c,k+1) if v!='0'),None)
    return dict(next_touch_step=first,recontact=first is not None if gap else None,
                first_three_wholly_after=None if i<0 else k+i+3,goal_after='1' in stream['goal'][k:])


def check_stream(stream,replay):
    require(type(stream) is dict and set(stream)=={'replay','states','contact','closing','goal'} and
            stream['replay']==replay and type(stream['states']) is list and len(stream['states'])==oc.TICKS
            and all(map(valid,stream['states'])), 'missing state or replay binding')
    for key,alphabet in [('contact','04567'),('closing','01'),('goal','01')]:
        line = stream[key]
        require(type(line) is str and len(line)==oc.TICKS and set(line)<=set(alphabet), 'invalid '+key)


def transition(a,b):
    return ('both_pass' if a else 'both_fail') if a==b else ('gain' if b else 'loss')


def compare(case):
    """Call only after the standard paired reader accepts the complete panel."""
    body, traces = case['case'],case['streams']
    verdicts = body['verdicts']
    require(set(case)=={'case','streams'} and type(traces) is dict and set(traces)==set(verdicts), 'missing streams')
    wires = {w['arm']:w for w in body['transport']['arms']}
    for key,s in traces.items():
        check_stream(s,verdicts[key]['replay'])
    results = {}
    for x,y in combinations(paired.ROLES,2):
        a,b = (wires[paired.ROLES[v]] for v in (x,y))
        l,r = traces[a['key']],traces[b['key']]
        contrast = oc._contrast(a['rows'],b['rows'])
        n = contrast['shared_command_prefix']
        require(all(l[key][:n]==r[key][:n] for key in ('states','contact','closing','goal')),
                'physical prefix conflict '+x+y)
        if x+y not in PAIRS:
            continue
        left,right = (verdicts[v['key']] for v in (a,b))
        row = results[x+y] = dict(first_writer=contrast['first_writer_difference'],
            first_command=contrast['first_command_difference'],
            outcomes={e:transition(left[e],right[e]) for e in paired.ENDPOINTS})
        if n==oc.TICKS:
            row.update(stage='unchanged',before=None,after=None)
        else:
            facts = before(l['contact'],l['closing'],l['goal'],n)
            row.update(stage=facts['stage'],before=facts,after={letter:after(s,n,facts['stage'].startswith('gap_'))
                       for letter,s in ((x,l),(y,r))})
    return results


def summarize(plans,items,plan,seal):
    require(valid(plan) and valid(seal) and pin(plans)==plan and pin(items)==seal and type(items) is list,
            'unbound panel')
    original = paired.summarize(plans,[item['case'] for item in items])
    rows = [dict(plan=p,**compare(item)) for p,item in zip(plans,items,strict=True)]
    summary = {}
    for pair in PAIRS:
        counts = Counter(row[pair]['stage'] for row in rows)
        summary[pair] = dict(counts={k:counts[k] for k in STATES},
            outcomes={e:original['endpoints'][e]['paired']['->'.join(pair)] for e in paired.ENDPOINTS})
    return dict(schema='pre-command-contact-v1',plan=plan,seal=seal,requests=len(rows),arms=original['arms'],
                comparisons=summary,by_request=rows,participant_score=None)


def build(jobs,rows,scores,target):
    """The caller supplies target identity and verified rows, never an actor report."""
    from conditions333 import build_case
    item = build_case(jobs,rows,scores)['case']
    streams = {}
    for row in rows:
        ev = row['events']
        require(pin(row['online'])==row['replay'] and target in ev['contact'], 'missing target or replay')
        streams[row['wire']['key']] = dict(replay=row['replay'],states=row['online']['state_trace'],
            contact=ev['contact'][target],closing=ev['closing'],goal=ev['goal'])
    return dict(case=item,streams=streams)


def inputs(name):
    require(name in EXAMPLES,'unknown control')
    sys.path[:0] = [str(HERE.parent/'codex-341-rua-physical-pipes'),str(HERE.parent/'codex-339-rua-visual-handover')]
    import read341 as pipes
    import read339 as vision
    import read_hold339 as hold
    archive = 'hold' if name.startswith('hold') else name
    reader = {'338':vision.old,'339':vision,'hold':hold,'341':pipes}[archive]
    raw = vision.load(reader.HERE/('hold.json.gz' if archive=='hold' else 'physical.json.gz'))
    report = reader.verify(raw,SEALS[archive])
    jobs = reader.tickets()
    if archive=='hold':
        n = int(name[-1])
        rows = [r['trial'] for j,r in zip(jobs,raw['trials'],strict=True) if j['count']==n]
        jobs = [j for j in jobs if j['count']==n]
        values = [report['holds'][str(n)]['trials'][j['id'][:3]] for j in jobs]
    else:
        rows = raw['trials']
        values = [report['trials'][j['id']] for j in jobs]
    require(len(jobs)==len(rows)==(8 if name=='341' else 16),'partial evidence')
    target = 'butter_1' if name=='341' else 'alphabet_soup_1'
    plans = [pin(j['registration']) for j in jobs[::4]]
    items = [build(jobs[i:i+4],rows[i:i+4],values[i:i+4],target) for i in range(0,len(rows),4)]
    return plans,items


def example(name):
    plans,items = inputs(name)
    return summarize(plans,items,pin(plans),pin(items))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    data = cli.add_mutually_exclusive_group(required=True)
    data.add_argument('--example',choices=EXAMPLES)
    data.add_argument('--panel',type=Path)
    cli.add_argument('--roster',type=Path)
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    if args.example:
        if any(x is not None for x in (args.roster,args.plan,args.seal)):
            cli.error('examples have fixed controls')
        report = example(args.example)
    else:
        if not args.roster or not valid(args.plan) or not valid(args.seal):
            cli.error('panel needs --roster, --plan, --seal')
        report = summarize(oc.read(args.roster),oc.read(args.panel),args.plan,args.seal)
    if args.text:
        print('request pair writer command prior_contact gap_ms strict tolerant')
        for i,row in enumerate(report['by_request']):
            for key in PAIRS:
                r = row[key]
                print(i,key,r['first_writer'],r['first_command'],r['stage'],(r['before'] or {}).get('no_touch_ms'),
                      r['outcomes']['strict'],r['outcomes']['tolerant'])
    else:
        print(oc.encode(report).decode())
