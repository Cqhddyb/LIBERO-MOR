"""Ask a stateless worker what to do *next* at skill hand-back, with or without outcome labels."""
import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from . import vla_diag_rua_delegation as delegation
    from . import vla_diag_rua_return_custom as returns, vla_diag_rua_return_action as actions
else:
    import vla_diag_rua_delegation as delegation
    import vla_diag_rua_return_custom as returns, vla_diag_rua_return_action as actions

api, need = actions.api, returns.need
VERSION = 'rua-own-return-actions-v1'


UNLABELLED = 'rua-unlabelled-handbacks-v1'


def unlabelled_grid(doc):
    """Do not require success, failure, a partner, or a controller name. Keys stay with the host."""
    need(type(doc) is dict and set(doc)=={'schema','returns'} and doc['schema']==UNLABELLED and
         type(doc['returns']) is list and doc['returns'],'invalid hand-back manifest')
    motions,qs,cells = set(),{},[]
    for r in doc['returns']:
        need(type(r) is dict and set(r)=={'motion','instruction','horizon','rgb'} and
             returns.valid_hash(r['motion']) and r['motion'] not in motions and
             type(r['horizon']) is int and r['horizon']==280 and type(r['instruction']) is str and
             r['instruction']==r['instruction'].strip() and type(r['rgb']) is list and len(r['rgb'])==2 and
             all(map(returns.valid_hash,r['rgb'])) and r['rgb'][0]!=r['rgb'][1] and returns.GRAY_PIN not in r['rgb'],
             'invalid hand-back, unexpected label, or repeated motion')
        motions.add(r['motion'])
        cell = {}
        for o in range(len(delegation.WORDS)):
            text = delegation.prompt(r['instruction'],o)
            for group,rgb in [('observed',r['rgb']),('gray',[returns.GRAY_PIN]*2)]:
                k = api.key(text,rgb)
                item = dict(text=text,rgb=rgb)
                need(qs.setdefault(k,item)==item,'conflicting visible packets')
                cell[group,o] = k
        need(len(set(cell.values()))==6,'ambiguous menu or control')
        cells.append(cell)
    pin = api.digest(returns.encode(dict(schema=UNLABELLED,manifest=doc,questions=sorted(qs))))
    return pin,qs,cells


def register(doc,*,three_way=False,unlabelled=False):
    if unlabelled:
        return unlabelled_grid(doc)
    base,pairs,_ = returns.registration(doc)
    need(all(r['horizon']==280 for pair in doc['pairs'] for r in pair),'requires a 280-tick initial skill')
    protocol = delegation if three_way else actions
    qs,cells = protocol.grid(pairs)
    schema = delegation.VERSION if three_way else VERSION
    pin = api.digest(returns.encode(dict(schema=schema,manifest=base,questions=sorted(qs))))
    return pin,qs,cells


def prepare(folder,pin=None,*,three_way=False,unlabelled=False):
    folder = folder.resolve(strict=True)
    path = folder/('returns.json' if unlabelled else 'pairs.json')
    need(path.resolve(strict=True)==path and path.is_file(),'unexpected manifest link')
    doc = returns.read(path)
    marker,qs,_ = register(doc,three_way=three_way,unlabelled=unlabelled)
    need(pin is None or pin==marker,'registration changed')
    pixels = returns.load_pixels(folder,qs)
    packets = {k:api.digest(api.payload(q,pixels)[:-1]) for k,q in qs.items()}
    return doc,marker,qs,pixels,packets


def tally(doc,rows,packets,*,three_way=False,unlabelled=False):
    three_way = three_way or unlabelled
    marker,qs,cells = register(doc,three_way=three_way,unlabelled=unlabelled)
    words = delegation.WORDS if three_way else actions.WORDS
    need(type(rows) is list and len(rows)==len(qs) and packets.keys()==qs.keys(),'incomplete question ledger')
    answers = {}
    for r in rows:
        need(type(r) is dict and set(r)=={'question','answer','wait_ns','packet'} and
             returns.valid_hash(r['question']) and r['question'] in qs and r['question'] not in answers and
             returns.valid_hash(r['packet']) and r['packet']==packets[r['question']] and
             type(r['wait_ns']) is int and r['wait_ns']>0 and r['answer'] in (*words,'INVALID'),
             'unknown or unbound decision')
        answers[r['question']] = r['answer']
    by_menu,maps = {},{}
    gray_ids = {cell['gray',o] for cell in cells for o in range(len(words))}
    if unlabelled:
        entries = [(r,c,'observed') for r,c in zip(doc['returns'],cells,strict=True)]
        labels = ('observed','gray')
    else:
        entries = [(r,c,returns.classify(r)) for pair,c in zip(doc['pairs'],cells,strict=True) for r in pair]
        labels = ('positive','negative','gray')
    for o,first in enumerate(words):
        menu = first.lower()+'_first'
        gray = {c['gray',o] for c in cells}
        decisions = {}
        groups = {k:Counter() for k in labels}
        for k in gray:
            groups['gray'][answers[k]] += 1
        for r,c,label in entries:
            word = answers[c[label,o]]
            decisions[r['motion']] = word.lower()
            groups[label][word] += 1
        by_menu[menu] = {k:dict(v) for k,v in groups.items()}
        maps[menu] = decisions
    votes = [{m[k] for m in maps.values()} for k in decisions]
    stable = sum(len(v)==1 and 'invalid' not in v for v in votes)
    changed = sum(len(v)>1 and 'invalid' not in v for v in votes)
    summary = dict(schema=delegation.VERSION if three_way else VERSION,pin=marker,returns=len(votes),
                   questions=len(qs),unique_gray=len(gray_ids),invalid=sum(x=='INVALID' for x in answers.values()),
                   stable=stable,unresolved=len(votes)-stable-changed,by_menu=by_menu,decisions=maps,
                   host_wait_ns=sum(r['wait_ns'] for r in rows),physical_score=None)
    summary['changed_by_rotation' if three_way else 'switched'] = changed
    if unlabelled:
        summary.update(schema=UNLABELLED,unique_observed=len(qs)-len(gray_ids),
                       shared_observed=len(votes)*len(words)-(len(qs)-len(gray_ids)))
    return summary


def export_choices(doc,path):
    path.mkdir(parents=True)
    for menu,choices in doc['decisions'].items():
        if 'invalid' not in choices.values():
            api.transport.save(path/(menu+'.json'),choices)
    api.transport.save(path/'actions.json',doc)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_subparsers(dest='mode',required=True)
    for name in ('freeze','run','score'):
        s = modes.add_parser(name)
        s.add_argument('folder',type=Path)
        s.add_argument('--three-way',action='store_true',help='HOLD / SAME / SWITCH instead of HOLD / RETRY')
        s.add_argument('--unlabelled',action='store_true',help='three-way on returns.json, without labels or pairs')
        if name!='freeze':
            s.add_argument('--pin',required=True)
            s.add_argument('--out',type=Path,required=True)
        if name=='score':
            s.add_argument('--answers',type=Path,required=True)
        if name=='run':
            s.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    options = dict(three_way=a.three_way or a.unlabelled,unlabelled=a.unlabelled)
    doc,pin,qs,pixels,packets = prepare(a.folder,getattr(a,'pin',None),**options)
    if a.mode=='freeze':
        print(pin)
        return
    need(not a.out.exists(),'new output path required')
    if a.mode=='run':
        need(a.worker,'missing trusted worker command')
        protocol = delegation if options['three_way'] else actions
        rows = protocol.dispatch(qs,sorted(qs),pixels,a.out/'session',a.worker)
    else:
        rows = returns.read(a.answers)
    summary = tally(doc,rows,packets,**options)
    export_choices(summary,a.out/'result')
    print(json.dumps({k:v for k,v in summary.items() if k!='decisions'},indent=2))


if __name__=='__main__':
    main()
