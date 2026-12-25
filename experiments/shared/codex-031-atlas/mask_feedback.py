"""AT09r. Mask practice feedback words while retaining the order and every action."""
from collections import Counter
from dataclasses import replace
import json

import note_exam as n
from note_exam import pg, worker, sha, encode, need, HERE, TOOLS, bank

PROTOCOL='AT09r-rua-mask-feedback-v1'
SOURCE='e6e8c78ee1e1d65ec00d8c192b0361e683a9d6304e8e28a96c3a0f0a10743679'


def mask(j):
    need(j.arm=='same_order','unexpected source')
    original=j.note.read(j.pin)
    text=original.replace('Result: PASS.','Result: ----.').replace('Result: FAIL.','Result: ----.')
    need(text!=original and len(text)==len(original) and text.count('Result: ----.')==len(j.note.sources),
         'incomplete mask')
    note=replace(j.note,text=text)
    return replace(j,note=note,pin=note.pin)


def schedule():
    raw=(HERE/'note_exam.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==SOURCE,'unregistered comparator')
    source=json.loads(raw)
    need(encode(n.report(source['check'],source['rows']))+b'\n'==raw,'source drift')
    cases,base,work,views=n.schedule()
    old=[(j,r) for j,r in zip(work,source['rows'],strict=True) if j.arm=='same_order']
    jobs=[mask(j) for j,_ in old]
    need([j.case for j in jobs]==cases and len({j.key for j in jobs})==16,'roster mismatch')
    used={r[stage]['request']['reply']['query'] for r in source['rows'] for stage in ('route','declaration') if r[stage]}
    for name in ('experience_exam','explicit_update'):
        data=json.loads((HERE/(name+'.json')).read_bytes())
        used.update(r[k]['reply']['query'] for r in data['rows'] for k in ('route','declaration') if r[k])
    for j in jobs:
        for choice in (None,*TOOLS):
            k,idx,label=(1,0,'before') if choice is None else (3,TOOLS.index(choice),'after')
            q=worker.identity(k,j.prompt(choice),views[j.case.init,bank.ROUTES[idx]][label])
            need(q not in used,'repeated input')
            used.add(q)
    return jobs,old,base,views


def changes(original,masked):
    need(len(original)==len(masked)==16,'missing comparison')
    out=Counter()
    for (a,x,d,p),(b,y,e,q) in zip(original,masked,strict=True):
        need(a==b,'unmatched order')
        out.update(gained=int(q and not p),lost=int(p and not q),changed_route=int(x!=y),
                   changed_declaration=int(d!=e),both_correct=int(q and p),neither=int(not q and not p))
    return dict(out)


def report(check,rows):
    need(set(check)=={'info','checks'} and len(rows)==16,'exam coverage')
    worker.audit(**check)
    jobs,old,base,views=schedule()
    controls=bank.controls()
    baseline=[]
    for j,r in zip(jobs,base,strict=True):
        choice=r['route']['reply']['choice']
        decl=r['declaration']['reply']['choice'] if r['declaration'] else 'NONE'
        baseline.append((j.case.order,choice,decl,n.exam.physical(j.case,choice,controls)))
    use=Counter()
    original=[n.score_entry(j,r,views,controls,Counter()) for j,r in old]
    masked=[n.score_entry(j,r,views,controls,use) for j,r in zip(jobs,rows,strict=True)]
    return dict(protocol=PROTOCOL,source=SOURCE,check=check,rows=rows,summary=dict(
                masked=n.stats(masked,baseline),vs_labeled=changes(original,masked),usage=dict(use),
                new_cells=16,reused_cells=32,new_physical_trials=0))


def run(a):
    jobs,_,_,views=schedule()
    doc=report(*n.collect(a,jobs,views))
    pg.save(a.run.resolve()/'mask_feedback.json',doc)
    print(doc['summary']['usage'])


if __name__=='__main__':pg.main(__doc__,run,report)
