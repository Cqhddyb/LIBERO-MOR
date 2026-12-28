"""Ask a stateless worker what to do *next* on your own independently judged returns."""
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


def register(doc,*,three_way=False):
    base,pairs,_ = returns.registration(doc)
    need(all(r['horizon']==280 for pair in doc['pairs'] for r in pair),'requires a 280-tick initial skill')
    protocol = delegation if three_way else actions
    qs,cells = protocol.grid(pairs)
    schema = delegation.VERSION if three_way else VERSION
    pin = api.digest(returns.encode(dict(schema=schema,manifest=base,questions=sorted(qs))))
    return pin,qs,cells


def prepare(folder,pin=None,*,three_way=False):
    base,_,_,pixels,_ = returns.prepare(folder)
    doc = returns.read(folder/'pairs.json')
    marker,qs,_ = register(doc,three_way=three_way)
    need(returns.registration(doc)[0]==base and (pin is None or marker==pin),'registration changed')
    packets = {k:api.digest(api.payload(q,pixels)[:-1]) for k,q in qs.items()}
    return doc,marker,qs,pixels,packets


def tally(doc,rows,packets,*,three_way=False):
    marker,qs,cells = register(doc,three_way=three_way)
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
    for o,first in enumerate(words):
        menu = first.lower()+'_first'
        gray = {c['gray',o] for c in cells}
        decisions = {}
        groups = {k:Counter() for k in ('positive','negative','gray')}
        for k in gray:
            groups['gray'][answers[k]] += 1
        for pair,c in zip(doc['pairs'],cells,strict=True):
            for r in pair:
                label = returns.classify(r)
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
        if name!='freeze':
            s.add_argument('--pin',required=True)
            s.add_argument('--out',type=Path,required=True)
        if name=='score':
            s.add_argument('--answers',type=Path,required=True)
        if name=='run':
            s.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    doc,pin,qs,pixels,packets = prepare(a.folder,getattr(a,'pin',None),three_way=a.three_way)
    if a.mode=='freeze':
        print(pin)
        return
    need(not a.out.exists(),'new output path required')
    if a.mode=='run':
        need(a.worker,'missing trusted worker command')
        protocol = delegation if a.three_way else actions
        rows = protocol.dispatch(qs,sorted(qs),pixels,a.out/'session',a.worker)
    else:
        rows = returns.read(a.answers)
    summary = tally(doc,rows,packets,three_way=a.three_way)
    export_choices(summary,a.out/'result')
    print(json.dumps({k:v for k,v in summary.items() if k!='decisions'},indent=2))


if __name__=='__main__':
    main()
