"""Cross the code with line position. Reuse the two original cells and add only their line reversals."""
import argparse
from collections import Counter
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent/'codex-407-rua-retry-supervisor'
sys.path.insert(0,str(ORIGINAL))
import supervisor407 as old
from supervisor407 import (MODEL,PREV,peer,packet,images,authorize,GATE,stats,digest,sha,read,save,
                           need,canonical,q,source,branch,h)

ORIG = '5ebc563cc83b0b1e9a92a59ca910438b684730151af51f43a5ce36f18106ebdf'
ORDERS = ('true_first','false_first')
CELLS = tuple((o,m) for o in ORDERS for m in q.MAPS)


def switch(text):
    lines = text.split('\n')
    need(len(lines)==6 and lines[-3].startswith('{"feedback":true} = ') and
         lines[-2].startswith('{"feedback":false} = '),'not the expected codebook')
    lines[-3],lines[-2] = lines[-2],lines[-3]
    return '\n'.join(lines)


def inputs(archive, actor=None):
    spec,physical,jobs = old.locked(archive,actor)
    doc,result = old.measured(spec,physical,jobs,read(ORIGINAL/'turns.json'))
    need(digest(result)==ORIG and result==read(ORIGINAL/'summary.json') and doc==read(ORIGINAL/'ledger.json'),
         'unverified original selection')
    forward,reverse = [],[]
    for j,r in zip(jobs,doc['records'],strict=True):
        if j['view']=='rgb_dx':
            text = switch(j['text'])
            header = sha(peer.wire.header(text,j['images']))
            reverse.append(dict(j,text=text,header=header))
            forward.append(dict(decision=j['decision'],mapping=j['mapping'],value=r['value'],wait_ns=r['wait_ns']))
    need(len(reverse)==64 and len({j['header'] for j in reverse})==64 and
         not {j['header'] for j in reverse}&{j['header'] for j in jobs}, 'repeated prompt')
    new = sorted(reverse,key=lambda j:digest([q.VERSION,j['header']]))
    return dict(physical=physical,forward=forward,prior=spec),new


def make(data,jobs,hashes):
    prior = data['prior']
    reg = [dict(header=j['header'],packet=p,key=digest([q.VERSION,GATE,p]))
           for j,p in zip(jobs,hashes,strict=True)]
    for k in ('packet','key','header'):
        values = {r[k] for r in reg}
        need(len(values)==64 and all(map(h.valid,values)) and not values&{r[k] for r in prior['registration']},
             'wrong number or collision in '+k)
    return dict(actor=prior['actor'],prior=digest(prior),original=ORIG,reader=source(Path(__file__)),
                jobs=digest(jobs),registration=reg,limit_ns=peer.src.LIMIT)


def locked(archive,actor=None):
    data,jobs = inputs(archive,actor)
    spec = read(HERE/'plan.json')
    if actor:
        frames = images(actor)
        hashes = [sha(packet(j,frames)) for j in jobs]
    else:
        hashes = [r['packet'] for r in spec['registration']]
    need(canonical(make(data,jobs,hashes))==canonical(spec),'question set drift')
    return spec,data,jobs


def signature(codes):
    need(len(codes)==4 and all(type(k) is bool for k in codes),'four boolean codes required')
    actions = [q.decode(code,m) for code,(_,m) in zip(codes,CELLS)]
    first = [code==(o=='true_first') for code,(o,_) in zip(codes,CELLS)]
    for v,a,b in [(actions,'retry','keep'),(codes,'true','false'),(first,'top','bottom')]:
        if len(set(v))==1:
            return a if v[0] else b
    return 'mixed'


def analyze(rows,groups):
    ids = [r['observation']['packets'][1] for r in rows]
    book = {(r['pair'],r['side'],r['condition']):k for r,k in zip(rows,ids)}
    starts = {r['pair'] for r in rows}
    need(set(groups)==set(ORDERS) and len(set(ids))==len(rows)==len(book)==len(starts)*4 and
         set(book)=={(p,s,c) for p in starts for s in (0,1) for c in q.CONDITIONS},'unpaired question')
    code = {}
    for o,answers in groups.items():
        for a in answers:
            key = (a['decision'],o,a['mapping'])
            need(key not in code and type(a['value']) is bool,'repeated answer')
            code[key] = a['value']
    need(set(code)=={(i,o,m) for i in ids for o,m in CELLS}, 'missing answer')
    controls = {(o,m):{i:q.decode(code[i,o,m],m) for i in ids} for o,m in CELLS}
    def summarize(control):
        hits = {(p,s,c):control[k]==(c=='stall') for (p,s,c),k in book.items()}
        correct = {(p,s):all(hits[p,s,c] for c in q.CONDITIONS) for p in starts for s in (0,1)}
        return dict(physical=branch.choose(rows,[control[i] for i in ids]),decisions=sum(hits.values()),
                    selective=sum(correct.values()),starts=sum(correct[p,0] and correct[p,1] for p in starts))
    def flips(a,b):
        return sum(controls[a][k]!=controls[b][k] for k in ids)
    details = []
    for r,k in zip(rows,ids,strict=True):
        values = [code[k,o,m] for o,m in CELLS]
        details.append(dict(pair=r['pair'],side=r['side'],condition=r['condition'],codes=values,kind=signature(values),
                            robust=all(d[k]==(r['condition']=='stall') for d in controls.values())))
    robust = {(t['pair'],t['side'],t['condition']):t['robust'] for t in details}
    selective = {(p,s):all(robust[p,s,c] for c in q.CONDITIONS) for p in starts for s in (0,1)}
    return dict(cells={o:{m:summarize(controls[o,m]) for m in q.MAPS} for o in ORDERS},
                actions_changed_by_line={m:flips((ORDERS[0],m),(ORDERS[1],m)) for m in q.MAPS},
                actions_changed_by_mapping={o:flips((o,q.MAPS[0]),(o,q.MAPS[1])) for o in ORDERS},
                kinds=dict(Counter(t['kind'] for t in details)),
                earlier_true_twice=dict(Counter(t['kind'] for t in details if all(t['codes'][:2]))),
                robust=dict(decisions=sum(robust.values()),selective=sum(selective.values()),
                            starts=sum(selective[p,0] and selective[p,1] for p in starts)),rows=details)


def measured(spec,data,jobs,turns):
    fixture = read(MODEL/'gate.json')
    new = []
    for j,t,r in zip(jobs,turns,spec['registration'],strict=True):
        value = peer.src.check_turn(t,j['text'],j['images'],'feedback',fixture)
        need(t['packet']==r['packet'] and t['header']==j['header'],'different content')
        new.append(dict(decision=j['decision'],mapping=j['mapping'],value=value,wait_ns=t['wait_ns']))
    groups = dict(zip(ORDERS,[data['forward'],new]))
    report = analyze(data['physical']['rows'],groups)
    for m in q.MAPS:
        original = read(ORIGINAL/'summary.json')['card']['views']['rgb_dx']['scores'][m]
        cell = report['cells']['true_first'][m]
        need(cell['physical']==original['physical'] and cell['selective']==original['selective'] and
             cell['decisions']==original['decision_correct'], 'forward cells changed')
    need(sum(report['earlier_true_twice'].values())==15,'prior contrast changed')
    ledger = dict(plan=digest(spec),actor=digest(spec['actor']),records=new)
    original_turns = read(ORIGINAL/'turns.json')
    original_keys = {r['packet'] for r in read(ORIGINAL/'ledger.json')['records']}
    relevant = {j['header'] for j in jobs}
    old_heads = {sha(peer.wire.header(switch_back(j['text']),j['images'])) for j in jobs}
    matched = [t for t in original_turns if t['header'] in old_heads]
    need(len(matched)==64 and not relevant&old_heads and all(t['packet'] in original_keys for t in matched),
         'wrong original timing sample')
    return ledger,dict(original=ORIG,seal=digest(ledger),turns=digest(turns),card=report,
                       exchange={k:stats([t['wait_ns'] for t in g]) for k,g in groups.items()},
                       generation={k:stats([t['ns'] for t in g]) for k,g in zip(ORDERS,(matched,turns))},
                       new_decisions=len(turns),new_rollouts=0,online_pace=None)


def switch_back(text):
    lines = text.split('\n')
    lines[-3],lines[-2] = lines[-2],lines[-3]
    s = '\n'.join(lines)
    need(switch(s)==text,'line exchange changed other content')
    return s


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',type=Path)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--release')
    mode.add_argument('--verify',action='store_true')
    a = cli.parse_args()
    if a.freeze:
        data,jobs = inputs(a.archive,a.freeze)
        frames = images(a.freeze)
        spec = make(data,jobs,[sha(packet(j,frames)) for j in jobs])
        save(HERE/'plan.json',spec)
    else:
        spec,data,jobs = locked(a.archive)
    if a.release:
        save(HERE/'release.json',authorize(spec,a.release))
    elif a.verify:
        release = read(HERE/'release.json')
        need(release==authorize(spec,release['issuer']),'release drift')
        ledger,summary = measured(spec,data,jobs,read(HERE/'turns.json'))
        need(ledger==read(HERE/'ledger.json') and canonical(summary)==canonical(read(HERE/'summary.json')),'drift')
        print(digest(summary),canonical({k:v for k,v in summary['card'].items() if k!='rows'}))
    else:
        print(digest(spec),spec['original'],len(jobs))
