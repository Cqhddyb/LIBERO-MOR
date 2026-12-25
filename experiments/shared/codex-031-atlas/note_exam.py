"""AT09o: can a version of actual practice notes change behavior in a different layout?"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import json

import rua_practice as pg
from rua_practice import HERE, encode, need, sha, exam, bank, worker, save, TOOLS, Note
import explicit_update as prior

PROTOCOL='AT09o-rua-note-exam-v1'
PRACTICE='e8e72dd726368db469283a7ed9600127e0bcc29834f1a906ca8d0d1b9b705591'
EXPLICIT='acc6ff5dfb05abe06e0bff0af2b53fa31afcb0ca9f301f2ca961f3082bccc54e'
ARMS=('none','same_order','opposite_order')


def frozen():
    raw=(HERE/'rua_practice.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==PRACTICE,'uncommitted practice')
    doc=json.loads(raw)
    need(encode(pg.report(doc['check'],doc['rows']))+b'\n'==raw,'invalid practice')
    return [(pg.freeze(i,doc['rows'][2*i:2*i+2]),m['pin']) for i,m in enumerate(doc['frozen'])]


@dataclass(frozen=True)
class Entry:
    case: bank.Case
    arm: str
    note: Note
    pin: str

    def prompt(self,choice=None):
        need(self.arm in ARMS[1:] and self.case.lesson.arm=='none','only a single experience source')
        template=exam.prompt(self.case,choice)
        need(template.count(self.case.lesson.text)==1,'bad template')
        return template.replace(self.case.lesson.text,self.note.read(self.pin))

    @property
    def key(self):
        return sha(encode([PROTOCOL,exam.key(self.case),self.pin,[self.prompt(x) for x in (None,*TOOLS)]]))


def jobs(cases,notes):
    need(len(notes)==2 and notes[0][1]!=notes[1][1],'versions collapsed')
    return [Entry(c,a,*notes[c.order ^ int(a=='opposite_order')]) for c in cases for a in ARMS[1:]]


def schedule():
    cases,base,_,views=prior.schedule()
    notes=frozen()
    work=jobs(cases,notes)
    keys=set()
    seen=set()
    for name,pin in [('experience_exam',prior.SOURCE),('explicit_update',EXPLICIT)]:
        raw=(HERE/(name+'.json')).read_bytes().replace(b'\r\n',b'\n')
        need(sha(raw)==pin,'previous decisions changed')
        for row in json.loads(raw)['rows']:
            keys.add(row['key'])
            seen.update(row[k]['reply']['query'] for k in ('route','declaration') if row[k] is not None)
    need(len(keys)==80,'unexpected overlap in previous decisions')
    for j in work:
        need(j.key not in keys,'duplicate entry')
        keys.add(j.key)
        for choice in (None,*TOOLS):
            stage,idx,label=(1,0,'before') if choice is None else (3,TOOLS.index(choice),'after')
            q=worker.identity(stage,j.prompt(choice),views[j.case.init,bank.ROUTES[idx]][label])
            need(q not in seen,'overlapping prompt')
            seen.add(q)
    need(len(work)==32 and len(base)==16,'incorrect roster')
    return cases,base,work,views


def stats(records,baseline):
    need(len(records)==len(baseline)==16,'paired denominator')
    data={}
    for label,subset in [('all',records),('keep',records[::2]),('swap',records[1::2])]:
        c=Counter()
        for order,choice,decl,ok in subset:
            c.update(n=1,correct=int(ok),invalid=int(choice=='INVALID'),original_route=int(choice==TOOLS[order]),
                     plate=int(choice=='PLATE'),basket=int(choice=='BASKET'),
                     done_correct=int(decl=='DONE' and ok),false_done=int(decl=='DONE' and not ok),
                     missed_done=int(decl=='FAILED' and ok),correct_failure=int(decl=='FAILED' and not ok),
                     declaration_invalid=int(decl=='INVALID'),no_declaration=int(decl=='NONE'))
        data[label]=dict(c)
    data['both_updates']=sum(a[-1] and b[-1] for a,b in zip(records[::2],records[1::2],strict=True))
    data['vs_none']=dict(gain=sum(n[-1] and not b[-1] for n,b in zip(records,baseline,strict=True)),
                         loss=sum(b[-1] and not n[-1] for n,b in zip(records,baseline,strict=True)),
                         changed_choice=sum(b[1]!=n[1] for n,b in zip(records,baseline,strict=True)))
    data['by_original']={choice:sum(ok for o,_,_,ok in records if TOOLS[o]==choice) for choice in TOOLS}
    return data


def score_entry(j,r,views,controls,usage):
    need(set(r)=={'key','route','declaration'} and r['key']==j.key,'wrong memory assignment')
    def read(stage,choice):
        label,idx,k=('before',0,'route') if stage==1 else ('after',TOOLS.index(choice),'declaration')
        text=j.prompt(choice)
        record=r[k]
        need(set(record)=={'request','read'},'missing usage')
        req=record['request']
        answer=pg.read(stage,text,views[j.case.init,bank.ROUTES[idx]][label],req)
        need(record['read']==j.note.receipt(j.pin,text,req['reply']['query']),'incorrect note read')
        usage.update(calls=1,reads=1,tokens=req['reply']['tokens'],wait_ns=req['wait_ns'])
        return answer
    choice=read(1,None)
    if choice=='INVALID':
        need(r['declaration'] is None,'attempted an invalid route')
        decl='NONE'
    else:decl=read(3,choice)
    return j.case.order,choice,decl,exam.physical(j.case,choice,controls)


def report(check,rows):
    need(set(check)=={'info','checks'} and len(rows)==32,'incomplete exam')
    worker.audit(**check)
    cases,base,work,views=schedule()
    controls=bank.controls()
    answers={a:[] for a in ARMS}
    usage=Counter()
    for c,r in zip(cases,base,strict=True):
        choice=r['route']['reply']['choice']
        decl=r['declaration']['reply']['choice'] if r['declaration'] else 'NONE'
        answers['none'].append((c.order,choice,decl,exam.physical(c,choice,controls)))
    for j,r in zip(work,rows,strict=True):
        answers[j.arm].append(score_entry(j,r,views,controls,usage))
    return dict(protocol=PROTOCOL,practice=PRACTICE,baseline=prior.SOURCE,views=exam.BANK,
                worker=exam.implementation(),check=check,rows=rows,summary=dict(
                arms={a:stats(v,answers['none']) for a,v in answers.items()},usage=dict(usage),
                new_cells=32,reused_baseline=16,new_physical_trials=0))


def collect(a,work,views):
    root=a.run.resolve()
    root.mkdir(parents=True)
    save(root/'lock.json',[j.key for j in work])
    rows=[]
    with exam.session(a.worker,a.runtime.resolve(strict=True)) as (check,call):
        save(root/'gate.json',check)
        for j in work:
            def decide(choice=None):
                k,idx=(1,0) if choice is None else (3,TOOLS.index(choice))
                text=j.prompt(choice)
                r=pg.query(root,a.views,call,k,text,views[j.case.init,bank.ROUTES[idx]])
                return dict(request=r,read=j.note.receipt(j.pin,text,r['reply']['query']))
            route=decide()
            choice=route['request']['reply']['choice']
            row=dict(key=j.key,route=route,declaration=decide(choice) if choice in TOOLS else None)
            save(root/(j.key+'.row'),row)
            rows.append(row)
            print('CELL',len(rows),flush=True)
    return check,rows


def run(a):
    _,_,work,views=schedule()
    doc=report(*collect(a,work,views))
    save(a.run.resolve()/'note_exam.json',doc)
    print(doc['summary']['usage'])


if __name__=='__main__':pg.main(__doc__,run,report)
