"""Hold the first tool fixed while swapping its alternatives, across all three first tools.

A paired, outcome-selected hand-back diagnostic. Optional physical projections
use separately measured continuations. Neither is an online episode score.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_tool_orders as menu
    from . import vla_diag_rua_return_custom as returns
    from . import vla_diag_rua_crossover as forks
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_rua_tool_orders as menu
    import vla_diag_rua_return_custom as returns
    import vla_diag_rua_crossover as forks

need, api = menu.need, menu.api
VERSION = 'rua-tool-order-card-v1'
NAMES = ['-'.join(o).lower() for o in menu.ORDERS]


def register(manifest):
    parent,pairs,_ = returns.registration(manifest)
    need(all(r['horizon']==280 for pair in manifest['pairs'] for r in pair), 'wrong initial budget')
    qs,cells = menu.grid(pairs)
    pin = api.digest(returns.encode(dict(protocol=VERSION, parent=parent, questions=sorted(qs))))
    return pin,qs,cells


def answers(qs,pins,rows):
    need(type(rows) is list and len(rows)==len(qs)==len(set(pins.values())) and pins.keys()==qs.keys(),
         'incomplete packet set')
    result = {}
    for r in rows:
        need(type(r) is dict and set(r)=={'question','answer','wait_ns','packet'} and
             returns.valid_hash(r['question']) and r['question'] in qs and r['question'] not in result and
             returns.valid_hash(r['packet']) and pins[r['question']]==r['packet'] and
             r['answer'] in (*menu.WORDS,'INVALID') and type(r['wait_ns']) is int and r['wait_ns']>0,
             'invalid or unbound answer')
        result[r['question']] = r['answer']
    return result


def response_profile(series):
    """A constant action and a constant displayed position are different controls."""
    need(series and all(len(seq)==6 and all(w in (*menu.WORDS,'INVALID') for w in seq) for seq in series),
         'wrong menu width or word')
    legal = [seq for seq in series if 'INVALID' not in seq]
    fixed = Counter(seq[0] for seq in legal if len(set(seq))==1)
    positions = Counter()
    for seq in legal:
        pos = {order.index(w)+1 for order,w in zip(menu.ORDERS,seq,strict=True)}
        if len(pos)==1:
            positions[str(pos.pop())] += 1
    swaps = {}
    for i,first in enumerate(menu.WORDS):
        valid = [(seq[i],seq[i+3]) for seq in series if 'INVALID' not in (seq[i],seq[i+3])]
        swaps[first] = dict(resolved=len(valid),changed=sum(a!=b for a,b in valid),
                           transitions=Counter(a+'->'+b for a,b in valid))
    return dict(inputs=len(series),resolved=len(legal),fixed_action=fixed,fixed_position=positions,
                neither=len(legal)-sum(fixed.values())-sum(positions.values()),swaps=swaps)


def tally(manifest,pins,rows):
    pin,qs,cells = register(manifest)
    words = answers(qs,pins,rows)
    series = {}
    gray = {}
    for c, pair in zip(cells,manifest['pairs'],strict=True):
        for r in pair:
            label = returns.classify(r)
            series[r['motion']] = [words[c[label,i]] for i in range(6)]
        gray[c['gray',0]] = [words[c['gray',i]] for i in range(6)]
    need(len(qs)==6*(len(series)+len(gray)), 'ambiguous deduplication')
    menus = {}
    for i,name in enumerate(NAMES):
        a = [(words[c['positive',i]],words[c['negative',i]]) for c in cells]
        valid = [(x,y) for x,y in a if 'INVALID' not in (x,y)]
        menus[name] = dict(real=Counter(seq[i] for seq in series.values()),gray=Counter(seq[i] for seq in gray.values()),
                           changed_on_other_return=sum(x!=y for x,y in valid),pairs_resolved=len(valid))
    return dict(schema=VERSION,pin=pin,questions=len(qs),invalid=sum(w=='INVALID' for w in words.values()),
                real=response_profile(list(series.values())),gray=response_profile(list(gray.values())),
                menus=menus,decisions={name:{k:s[i].lower() for k,s in series.items()} for i,name in enumerate(NAMES)})


def project(out,decisions):
    """Use validated crossover.results output. Refuse partial menus rather than imputing actions."""
    need(set(decisions)==set(NAMES) and out and all(m.keys()==out.keys() for m in decisions.values()),
         'incomplete or unrelated returns')
    outcomes,counts = {},{}
    for name in NAMES:
        words = decisions[name]
        need(all(w in (*forks.RELATIVE,'invalid') for w in words.values()),'unknown decision')
        if 'invalid' in words.values():
            counts[name] = None
            continue
        chosen = {k:r[forks.resolve(r,words[k])] for k,r in out.items()}
        reference = forks.score(out,words)
        row = {m:sum(s[m] for s in chosen.values()) for m in forks.METRICS}
        row['calls'] = sum(s['calls'] for s in chosen.values())
        for metric in forks.METRICS:
            check = reference[metric]['policies']['selected']
            need(row[metric]==check['successes'] and row['calls']==check['skill_calls'],'fork mismatch')
        outcomes[name] = chosen
        counts[name] = row
    swaps = {}
    for i,first in enumerate(menu.WORDS):
        a,b = NAMES[i],NAMES[i+3]
        if a not in outcomes or b not in outcomes:
            swaps[first] = None
            continue
        before,after = outcomes[a],outcomes[b]
        swaps[first] = dict(changed=sum(decisions[a][k]!=decisions[b][k] for k in out),
            gains=sum(not before[k]['strict'] and after[k]['strict'] for k in out),
            losses=sum(before[k]['strict'] and not after[k]['strict'] for k in out),
            calls_delta=counts[b]['calls']-counts[a]['calls'])
    across = None
    if len(outcomes)==6:
        wins = [sum(m[k]['strict'] for m in outcomes.values()) for k in out]
        across = dict(all_six=wins.count(6),none=wins.count(0),mixed=sum(0<n<6 for n in wins),
                      uniform_strict_per_return=dict(numerator=sum(wins),denominator=len(out)*6),
                      uniform_calls_per_return=dict(numerator=sum(m['calls'] for m in counts.values()),denominator=len(out)*6))
    return dict(returns=len(out),per_menu=counts,swaps=swaps,across_orders=across,new_episodes=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode',required=True)
    for mode in ('freeze','run','score'):
        p = sub.add_parser(mode)
        p.add_argument('folder',type=Path)
        if mode!='freeze':
            p.add_argument('--pin',required=True)
            p.add_argument('--out',type=Path,required=True)
        if mode=='run':
            p.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
        if mode=='score':
            p.add_argument('--answers',type=Path,required=True)
            p.add_argument('--forks',type=Path)
            p.add_argument('--fork-pin')
    args = parser.parse_args()
    folder = args.folder.resolve(strict=True)
    path = folder/'pairs.json'
    need(path.resolve(strict=True)==path and path.is_file(), 'unexpected input link')
    manifest = returns.read(path)
    pin,qs,_ = register(manifest)
    pixels = returns.load_pixels(folder,qs)
    if args.mode=='freeze':
        print(pin)
        return
    need(pin==args.pin and not args.out.exists(),'wrong plan or output path already used')
    pins = {k:api.digest(api.payload(q,pixels)[:-1]) for k,q in qs.items()}
    if args.mode=='run':
        need(args.worker,'missing worker command')
        rows = menu.original.dispatch(qs,sorted(qs),pixels,args.out/'session',args.worker)
    else:
        need(bool(args.forks)==bool(args.fork_pin),'supply both branch evidence and pin')
        rows = returns.read(args.answers)
    doc = tally(manifest,pins,rows)
    if args.mode=='score' and args.forks:
        out = forks.results(returns.read(args.forks/'plan.json'),args.fork_pin,returns.read(args.forks/'branches.json'))
        doc['conditional'] = project(out,doc['decisions'])
    args.out.mkdir(exist_ok=args.mode=='run',parents=True)
    api.transport.save(args.out/'card.json',doc)
    print(json.dumps({k:v for k,v in doc.items() if k!='decisions'},indent=2,sort_keys=True))


if __name__=='__main__':
    main()
