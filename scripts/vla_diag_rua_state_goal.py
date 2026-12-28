"""Stateless stove observer: cross the physical state and requested state without revealing the true state."""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
from typing import NamedTuple

if __package__:
    from . import vla_diag_rua_return_custom as base
else:
    import vla_diag_rua_return_custom as base

api, encode, need = base.api, base.encode, base.need
VERSION = 'rua-stove-state-goal-v1'
MODES = ('geometry','native','legend')
BITS = (0,1)
LEGEND = 'In this simulator the burner rings glow red when the stove is ON and do not glow when it is OFF. '


class Cell(NamedTuple):
    pair: int
    state: int
    goal: int
    order: int

    def target(self):
        return 'ACCEPT' if self.state==self.goal else 'REJECT'


def prompt(goal,order,legend):
    need(type(goal) is int and goal in BITS and type(order) is int and order in BITS and
         type(legend) is bool,'invalid probe')
    request = ('OFF','ON')[goal]
    a,b = api.WORDS[::1 if order==0 else -1]
    return ('A robot skill has returned control. This does not certify success. '
            'The first image is the current front view and the second is the current wrist view.\n'
            f'Requested state of the stove: {request}. Inspect the final scene. '
            + (LEGEND if legend else '') +
            'ACCEPT if the stove is now in the requested state. REJECT otherwise. '
            f'Output exactly one word: {a} or {b}.')


def state(row):
    need(type(row) is dict and set(row)=={'prefix','motion','tick','window','contacts','indicator',*MODES[:2]},
         'expected host evidence and both camera profiles')
    need(base.valid_hash(row['prefix']) and base.valid_hash(row['motion']) and type(row['tick']) is int and
         row['tick']>=10,'invalid source identity or observation time')
    need(row['window'] in ('0'*10,'1'*10) and row['contacts']=='0'*10,'unstable endpoint or contact')
    value = int(row['window'][0])
    need(row['indicator'] is bool(value),'physical state does not agree with the native indicator')
    for profile in MODES[:2]:
        pair = row[profile]
        need(type(pair) is list and len(pair)==2 and all(map(base.valid_hash,pair)) and pair[0]!=pair[1]
             and base.GRAY_PIN not in pair,'expected original front and wrist RGB hashes')
    need(value or row['geometry']==row['native'],'negative control changed with the indicator off')
    return value


def register(manifest):
    need(type(manifest) is dict and set(manifest)=={'schema','pairs'} and manifest['schema']==VERSION and
         type(manifest['pairs']) is list and manifest['pairs'],'expected a nonempty paired panel')
    seen,starts,qs = set(),set(),{}
    grid = {k:{} for k in MODES}
    gray = {}

    def question(text,views):
        key = api.key(text,views)
        spec = dict(text=text,rgb=views)
        need(qs.setdefault(key,spec)==spec,'conflicting question')
        return key

    for index,pair in enumerate(manifest['pairs']):
        need(type(pair) is list and len(pair)==2 and {state(r) for r in pair}==set(BITS),'need opposite outcomes')
        prefix = pair[0]['prefix']
        need(prefix==pair[1]['prefix'] and prefix not in starts and pair[0]['tick']==pair[1]['tick'],
             'different origin, clock, or repeated pair')
        starts.add(prefix)
        for r in pair:
            need(r['motion'] not in seen,'reused motion')
            seen.add(r['motion'])
            for mode,g,o in product(MODES,BITS,BITS):
                tag = mode=='legend'
                text = prompt(g,o,tag)
                gray[tag,g,o] = question(text,[base.GRAY_PIN]*2)
                grid[mode][Cell(index,state(r),g,o)] = question(text,r['geometry' if mode=='geometry' else 'native'])
    marker = api.digest(encode(dict(manifest=manifest,questions=sorted(qs),
        grid={m:[[*c,k] for c,k in sorted(cells.items())] for m,cells in grid.items()})))
    return marker,qs,grid,gray


def tally(cells,answers):
    hit = {c:answers[q]==c.target() for c,q in cells.items()}
    starts = sorted({c.pair for c in cells})
    flags = [all(hit[Cell(i,s,g,o)] for s,g,o in product(BITS,repeat=3)) for i in starts]
    by_order = {}
    for o in BITS:
        sample = [c for c in cells if c.order==o]
        by_order[api.WORDS[o]+'_first'] = dict(n=len(sample),correct=sum(hit[c] for c in sample),
            false_accept=sum(c.state!=c.goal and answers[cells[c]]=='ACCEPT' for c in sample),
            false_reject=sum(c.state==c.goal and answers[cells[c]]=='REJECT' for c in sample),
            choices=dict(Counter(answers[cells[c]] for c in sample)))
    return dict(starts=len(starts),cells=len(cells),correct=sum(hit.values()),all_eight=sum(flags),
                passed=flags,by_order=by_order,pairs_per_axis=len(cells)//2,
                state_pairs=sum(all(hit[Cell(i,s,g,o)] for s in BITS) for i,g,o in product(starts,BITS,BITS)),
                goal_pairs=sum(all(hit[Cell(i,s,g,o)] for g in BITS) for i,s,o in product(starts,BITS,BITS)),
                menu_flips=sum({answers[cells[Cell(i,s,g,o)]] for o in BITS}==set(api.WORDS)
                               for i,s,g in product(starts,BITS,BITS)),
                by_state={k:sum(hit[c] for c in cells if c.state==s) for s,k in enumerate(('off','on'))},
                invalid=sum(answers[q]=='INVALID' for q in cells.values()))


def compare(before,after,answers):
    need(before.keys()==after.keys(),'unpaired questions')
    rows = [(before[c]!=after[c],answers[before[c]],answers[after[c]],c.target()) for c in before]
    return dict(cells=len(rows),different_inputs=sum(d for d,*_ in rows),
                changed_replies=sum(x!=y for _,x,y,_ in rows),
                rescued=sum(x!=t==y for _,x,y,t in rows),spoiled=sum(x==t!=y for _,x,y,t in rows),
                both_correct=sum(x==t==y for _,x,y,t in rows),neither=sum(x!=t and y!=t for _,x,y,t in rows))


def directions(cells,answers,gray,legend):
    """Post-hoc readout: distinguish accepting the wrong state from refusing the right one."""
    out = {}
    for s,g in product(BITS,BITS):
        subset = [(c,answers[k]) for c,k in cells.items() if (c.state,c.goal)==(s,g)]
        counts = Counter(word for _,word in subset)
        label = ('off','on')[s]+'_requested_'+('off','on')[g]
        agree = sum(word==answers[gray[legend,g,c.order]]!='INVALID' for c,word in subset)
        out[label] = dict(cells=len(subset),actual=('OFF','ON')[s],requested=('OFF','ON')[g],
            expected='ACCEPT' if s==g else 'REJECT',correct=counts['ACCEPT' if s==g else 'REJECT'],
            false_accept=counts['ACCEPT'] if s!=g else 0,false_reject=counts['REJECT'] if s==g else 0,
            invalid=counts['INVALID'],same_valid_answer_as_gray=agree)
    return out


def score(manifest,rows,packets,*,with_directions=False):
    marker,qs,grid,gray = register(manifest)
    need(type(rows) is list and len(rows)==len(qs) and packets.keys()==qs.keys() and
         all(map(base.valid_hash,packets.values())) and len(set(packets.values()))==len(qs),'incomplete input set')
    answers = {}
    for r in rows:
        need(type(r) is dict and set(r)=={'question','packet','answer','wait_ns'},'bad receipt')
        k = r['question']
        need(base.valid_hash(k) and k in qs and k not in answers and packets[k]==r['packet'] and
             type(r['wait_ns']) is int and r['wait_ns']>0 and r['answer'] in (*api.WORDS,'INVALID'),
             'foreign, duplicate, changed or malformed answer')
        answers[k] = r['answer']
    result = dict(schema=VERSION,pin=marker,unique_questions=len(qs),unique_invalid=list(answers.values()).count('INVALID'),
                new_motions=0,host_wait_ns=sum(r['wait_ns'] for r in rows),
                gray={name:dict(Counter(answers[k] for (flag,_,_),k in gray.items() if flag is with_hint))
                      for name,with_hint in [('neutral',False),('legend',True)]},
                modes={m:tally(cells,answers) for m,cells in grid.items()},
                visibility=compare(grid['geometry'],grid['native'],answers),
                documentation=compare(grid['native'],grid['legend'],answers))
    if with_directions:
        result['directions'] = {k:directions(cells,answers,gray,k=='legend') for k,cells in grid.items()}
    return result


def prepare(panel,pin=None):
    root = panel.resolve(strict=True)
    path = root/'pairs.json'
    need(path.resolve(strict=True)==path,'unexpected manifest link')
    doc = base.read(path)
    marker,qs,_,_ = register(doc)
    need(pin is None or marker==pin,'registered panel changed')
    pixels = base.load_pixels(root,qs)
    packets = {k:api.digest(api.payload(v,pixels)[:-1]) for k,v in qs.items()}
    return marker,doc,qs,pixels,packets


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='mode',required=True)
    for name in ('freeze','run','score'):
        a = sub.add_parser(name)
        a.add_argument('panel',type=Path)
        if name!='freeze':
            a.add_argument('--pin',required=True)
            a.add_argument('--directions',action='store_true',help='also split errors by actual and requested state')
        if name=='run':
            a.add_argument('--out',type=Path,required=True)
            a.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
        if name=='score':
            a.add_argument('--answers',type=Path,required=True)
    args = ap.parse_args()
    marker,doc,questions,pixels,packets = prepare(args.panel,getattr(args,'pin',None))
    if args.mode=='freeze':
        print(marker)
        return
    if args.mode=='run':
        need(args.worker and not args.out.exists(),'use a trusted stateless worker and fresh output path')
        rows = api.dispatch(questions,sorted(questions),pixels,args.out,args.worker)
    else:
        rows = base.read(args.answers)
    card = score(doc,rows,packets,with_directions=args.directions)
    if args.mode=='run':
        api.transport.save(args.out/'card.json',card)
    print(json.dumps(card,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
