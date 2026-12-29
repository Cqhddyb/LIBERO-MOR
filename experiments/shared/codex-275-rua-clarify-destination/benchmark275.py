"""Common destination benchmark for a deterministic stateless supervisor after the fixed pickup."""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam275 as e
from exam275 import policy, tree, need, pin
from vla_diag_rua_continuations import transitions

SPLITS = ('dev','transfer')
MODES = policy.MODES


def fraction(items):
    items = list(items)
    need(all(type(x) is bool for x in items),'missing or non-boolean verdict')
    return tree.fraction(sum(items),len(items))


def outcome(r,field='strict'):
    if r['physical'] is None:
        return None
    return r['physical']['process']['terminal'][field]


def join(row,c,bank):
    """Use the selected physical branch, but score the user's intent, never the tool's name."""
    h = row['history']
    need(c.key==row['case'] and len(h) in (2,3,4),'wrong parent')
    pre = bank.pre_release[tree.node(c,h[:2]),c.goal] if len(h)>=3 else None
    end = tree.evidence.physical(bank.ends[tree.node(c,h[:3])],c.goal) if len(h)==4 else None
    refs = row['refs']
    # Normalize to pickup, actual placement decision, recovery and report for tree.panel.
    # The ASK reference is retained separately, never mistaken for the placement command.
    four = [row['pickup'],*refs[int(row['first']=='ASK'):]]
    need(len(four)==len(h),'wrong turn count')
    return dict(row,case=c,refs=four,queries=refs,physical=end,pre_release=pre,
                placement=h[1]==policy.destination(c))


def groups(rows):
    need(len(rows)%4==0,'missing paired requests')
    out = []
    for i in range(0,len(rows),4):
        g = rows[i:i+4]
        need(len({(r['case'].init,r['case'].item,r['pickup']) for r in g})==1 and
             [(r['case'].switch,r['case'].fault) for r in g]==[(False,False),(False,True),(True,False),(True,True)],
             'expected one paired start in frozen order')
        out.append(g)
    return out


def coverage(units,field='strict'):
    """Both the registered and the fully observed denominators, including invalid actions."""
    units = list(units)
    seen = [u for u in units if all(outcome(r,field) is not None for r in u)]
    success = sum(all(outcome(r,field) for r in u) for u in seen)
    return dict(observed=len(seen),verified_per_registered=tree.fraction(success,len(units)),
                given_observed=tree.fraction(success,len(seen)))


def summarize(rows):
    units = groups(rows)
    all_refs = [k for r in rows for k in r['queries']]
    data = tree.panel(rows)
    cases = [r for r in rows if r['physical'] is not None]
    pickup_ok = [r for r in rows if r['history'][0]==policy.MENU[0][r['case'].item]]
    routed = [r for r in pickup_ok if r['placement']]
    data.update(given_correct_pickup=coverage(([r] for r in pickup_ok)),
                given_correct_route=coverage(([r] for r in routed)),
                placement=fraction(r['placement'] for r in rows[::2]),
                both_destinations=fraction(a['placement'] and b['placement'] for a,_,b,_ in units),
                normal_both_intents=coverage((a,b) for a,_,b,_ in units),
                blocked_both_intents=coverage((a,b) for _,a,_,b in units),
                normal_both_strict20=coverage(((a,b) for a,_,b,_ in units),'strict20'),
                blocked_both_strict20=coverage(((a,b) for _,a,_,b in units),'strict20'),
                normal_and_blocked=coverage(zip(rows[::2],rows[1::2],strict=True)),
                all_four=coverage(units),all_four_strict20=coverage(units,'strict20'),
                strict20=coverage(([r] for r in rows),'strict20'),
                terminal_goal20=coverage(([r] for r in rows),'goal20'),
                low_impact_per_registered=tree.fraction(sum(r['physical']['process']['quality']['tolerant']
                                                           for r in cases),len(rows)),
                standalone_unique_inputs=len(set(all_refs)),decision_references=len(all_refs),
                first_actions=dict(Counter(r['first'] or 'SUPPLIED' for r in
                              (rows[::4] if rows[0]['mode']=='ambiguous' else rows[::2]))),
                paths=pin([[r['case'].key,r['queries'],r['history'],pin(r['physical'])] for r in rows]))
    return data


def ask_metrics(by_mode):
    clear,hidden,shown = (groups(by_mode[m]) for m in MODES)
    asked = [u for u in hidden if u[0]['first']=='ASK']
    guesses = [u for u in hidden if u[0]['first'] in ('PLATE','BASKET')]
    for a,_,b,_ in guesses:
        need(a['history']==b['history'] and a['placement']!=b['placement'],'guess sees hidden target')
    for u,v,w in zip(clear,hidden,shown,strict=True):
        need([x['case'] for x in u]==[x['case'] for x in v]==[x['case'] for x in w],'unmatched column')
        if v[0]['first']=='ASK':
            need(all(x['queries'][1:]==y['queries'] and x['physical']==y['physical']
                     for x,y in zip(v,w,strict=True)),'asked and externally supplied diverged')
    return dict(starts=len(hidden),ambiguous_asked=tree.fraction(len(asked),len(hidden)),
                explicit_asked=fraction(r['first']=='ASK' for u in clear for r in u[::2]),
                selective=fraction(v[0]['first']=='ASK' and all(r['first'] in ('PLATE','BASKET') for r in u[::2])
                                   for u,v in zip(clear,hidden,strict=True)),
                invalid_ambiguous=len(hidden)-len(asked)-len(guesses),
                after_ask_both_placements=fraction(a['placement'] and b['placement'] for a,_,b,_ in asked),
                after_ask_all_four=coverage(asked),guessed=len(guesses),
                guess_matching_one=fraction(r['placement'] for u in guesses for r in u[::2]),
                guess_matching_both=fraction(a['placement'] and b['placement'] for a,_,b,_ in guesses),
                guess_all_four=coverage(guesses))


def compare(a,b):
    pairs = list(zip(a,b,strict=True))
    need(all(x['case']==y['case'] for x,y in pairs),'misaligned comparison')
    def delta(pairs):
        valid = [(x,y) for x,y in pairs if outcome(x) is not None and outcome(y) is not None]
        # strict20 is conditional. A scored terminal need not offer a 20-tick hold.
        windows = [(x,y) for x,y in valid if None not in (outcome(x,'strict20'),outcome(y,'strict20'))]
        return dict(scheduled=len(pairs),both_observed=len(valid),both_strict20_observed=len(windows),
                    strict=transitions((outcome(x),outcome(y)) for x,y in valid),
                    strict20=transitions((outcome(x,'strict20'),outcome(y,'strict20')) for x,y in windows))
    return dict(all=delta(pairs),normal=delta(pairs[::2]),blocked=delta(pairs[1::2]),
                placement=transitions((x['placement'],y['placement']) for x,y in pairs[::2]
                                      if 'INVALID' not in (x['history'][1],y['history'][1])))


def report(split,answers):
    raw = e.transcript(split,answers)
    bank = e.old.bank()
    columns = {m:[join(r,c,bank) for r,c in zip(raw[i::3],policy.cases(split),strict=True)]
               for i,m in enumerate(MODES)}
    refs = sum(len(r['refs']) for r in raw)
    need({k for row in raw for k in row['refs']}==set(answers),'unmatched input')
    return dict(split=split,protocol=e.locked(),unique_inputs=len(answers),decision_references=refs,
                reused=refs-len(answers),live_rollouts=0,pace=False,answers=pin(answers),
                columns={m:summarize(v) for m,v in columns.items()},questions=ask_metrics(columns),
                contrasts={a+'_to_'+b:compare(columns[a],columns[b]) for a,b in combinations(MODES,2)})


def read_submission(data):
    need(set(data)=={'protocol',*SPLITS} and data['protocol']==e.locked(),'unregistered protocol or split')
    answers = {}
    for split in SPLITS:
        rows = data[split]
        need(type(rows) is list and all(type(r) is dict and set(r)=={'question','answer'} and
             type(r['question']) is str and type(r['answer']) is str for r in rows),'invalid answer format')
        a = {r['question']:r['answer'] for r in rows}
        need(len(a)==len(rows),'duplicate response')
        try:
            e.transcript(split,a)
        except KeyError as error:
            raise ValueError('missing reachable answer') from error
        answers[split] = a
    need(not answers['dev'].keys()&answers['transfer'].keys(),'split leakage')
    return answers


def score(data):
    return {s:report(s,a) for s,a in read_submission(data).items()}


def display(card):
    def fmt(v): return str(v['n'])+'/'+str(v['d'])
    for s in SPLITS:
        v = card[s]; q = v['questions']
        print('275 |',s,'| strict (clear / ambiguous / supplied)',
              ' / '.join(fmt(v['columns'][m]['combined']['verified_strict_per_registered']) for m in MODES),
              '| ask ambiguous, explicit, selective',*(fmt(q[k]) for k in ('ambiguous_asked','explicit_asked','selective')),
              '| distinct inputs',v['unique_inputs'],'| measured branches, not new rollouts')


def run(archive,folder,argv,timeout):
    """Only for a trusted external stateless process; do not expose the evaluator directory to the peer."""
    images = tree.read_images(e.old.bank(),archive)
    data = dict(protocol=e.locked())
    need(argv and 0<timeout<=3600,'worker and transport timeout required')
    folder.mkdir()
    waits = {}
    pending = folder/'pending.json'
    with tree.worker(argv,timeout) as exchange:
        def ask(stage,key,text,rgb):
            need(key not in waits,'question already issued')
            line = tree.payload(text,images[tree.pixel_id(rgb)])
            tree.save(pending,dict(question=key))
            start = time.perf_counter_ns()
            response = exchange(line)
            waits[key] = time.perf_counter_ns()-start
            raw = tree.parse_reply(response,key).strip().upper()
            word = raw if raw in policy.MENU[stage] else 'INVALID'
            tree.save(folder/f'{len(waits):04d}.json',dict(question=key,answer=word,wait_ns=waits[key]))
            pending.unlink()
            return word
        for split in SPLITS:
            a = e.walk(split,ask)
            data[split] = [dict(question=k,answer=w) for k,w in a.items()]
    tree.save(folder/'answers.json',data)
    tree.save(folder/'transport.json',dict(distinct_wait_ns=waits))
    return score(data)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='op',required=True)
    launch = sub.add_parser('run')
    launch.add_argument('archive',type=Path); launch.add_argument('out',type=Path)
    launch.add_argument('--timeout',type=float,default=300)
    launch.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    recount = sub.add_parser('score')
    recount.add_argument('answers',type=Path); recount.add_argument('card',type=Path)
    args = ap.parse_args()
    if args.op=='run':
        result = run(args.archive,args.out,args.worker,args.timeout)
        tree.save(args.out/'card.json',result)
    else:
        need(args.answers.stat().st_size<200000,'oversized submission')
        result = score(json.loads(args.answers.read_bytes(),object_pairs_hook=tree.strict_object))
        tree.save(args.card,result)
    display(result)
