"""AT09n: bounded practice, binary feedback and immutable notes, no exam calls."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import time

import numpy as np
from bank_audit import HERE, need, sha, encode
from native_reset import save
import experience_exam as exam
from experience_exam import bank, worker, wire, TOOLS
import practice_views
from vla_diag_atlas_memory import Note

PROTOCOL='AT09n-rua-revise-freeze-v1'
VIEWS='89abb2349b9bc5f46cb93fe84d072083a6a6b24992474b51c76a0655201a13e1'


def pins():
    raw=(HERE/'practice_views.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==VIEWS,'practice bank drift')
    doc=practice_views.report(json.loads(raw)['rows'])
    need(encode(doc)+b'\n'==raw,'practice controls')
    return doc['rows']


@dataclass(frozen=True)
class Practice:
    order: int
    swap: int

    @property
    def init(self):return bank.DEMO

    @property
    def goal(self):return bank.ROUTES[self.order ^ self.swap]

    @property
    def lesson(self):return bank.Lesson(self.order,'none',(),'No practice demonstrations.')

    @property
    def key(self):
        return sha(encode([PROTOCOL,VIEWS,worker.INFO,exam.implementation(),self.order,self.swap,
                           [question(self,c) for c in (None,*TOOLS,'INVALID')]]))


def question(c,failed=None):
    text=exam.prompt(c)
    if failed is None:return text
    need(failed in (*TOOLS,'INVALID'),'unexpected attempt')
    receipt='Previous attempt on this same instruction and update: '+failed+'. Practice result: FAIL. Try again.'
    return text.replace(exam.ASK,receipt+'\n'+exam.ASK)


CASES=tuple(Practice(i,s) for i in range(2) for s in range(2))


def read(k,text,images,r):
    need(set(r)=={'reply','wait_ns'} and type(r['wait_ns']) is int,'bad inference receipt')
    reply=r['reply']
    wire.check(k,reply)
    need(reply['query']==worker.identity(k,text,images) and r['wait_ns']>=1e6*reply['ms'],'input or time drift')
    return reply['choice']


def query(root,views,call,k,text,ref):
    label={1:'before',3:'after'}[k]
    images=np.load(views/ref['control']/(label+'.npy'),allow_pickle=False)
    need(worker.rgb_pins(images)==ref[label],'unverified image pair')
    q=worker.identity(k,text,ref[label])
    save(root/(q+'.lock'),dict(query=q))
    packet=worker.pack(k,text,images)
    start=time.perf_counter_ns()
    reply=call(packet)
    r=dict(reply=reply,wait_ns=time.perf_counter_ns()-start)
    read(k,text,ref[label],r)
    save(root/(q+'.json'),r)
    return r


def practice(c,views,controls,ask):
    attempts=[]
    failed=None
    for index in range(2):
        text=question(c,failed)
        request=ask(index,text)
        choice=read(1,text,views[0]['before'],request)
        ok=exam.physical(c,choice,controls)
        path=views[TOOLS.index(choice)]['control'] if choice in TOOLS else None
        attempts.append(dict(request=request,control=path,feedback='PASS' if ok else 'FAIL',
                             charged_ticks=560 if path else 0))
        if ok:break
        failed=choice
    return dict(key=c.key,attempts=attempts)


def freeze(order,rows):
    need(len(rows)==2 and [r['key'] for r in rows]==[Practice(order,s).key for s in (0,1)],'cross-order memory')
    return form_note(order,rows)


def form_note(order,rows):
    # Only after the host has derived both practice records from the chosen branches.
    lines=['Earlier practice log. Original instruction: '+bank.ORDER[order]]
    evidence=[]
    for s,r in enumerate(rows):
        lines.append('Update: '+bank.UPDATE[s])
        for j,a in enumerate(r['attempts']):
            choice=a['request']['reply']['choice']
            lines.append(f"Attempt {j+1}: {choice}. Result: {a['feedback']}.")
            evidence.append(sha(encode([r['key'],j,a])))
    lines.append('End practice log.')
    return Note('\n'.join(lines),tuple(evidence))


def report(check,rows):
    need(set(check)=={'info','checks'} and len(rows)==4,'practice coverage')
    worker.audit(**check)
    views,controls=pins(),bank.controls()
    for c,r in zip(CASES,rows,strict=True):
        def review(j,text):
            need(j<len(r['attempts']),'missing retry')
            return r['attempts'][j]['request']
        need(encode(practice(c,views,controls,review))==encode(r),'wrong route, price or feedback')
    notes=[freeze(i,rows[2*i:2*i+2]) for i in range(2)]
    attempts=[a for r in rows for a in r['attempts']]
    need(len({a['request']['reply']['query'] for a in attempts})==len(attempts),'duplicate practice')
    cost=sum(a['charged_ticks'] for a in attempts)
    need(cost<=4*2*560,'budget overrun')
    return dict(protocol=PROTOCOL,views=VIEWS,worker=exam.implementation(),check=check,rows=rows,
                frozen=[dict(pin=n.pin,**n.manifest()) for n in notes],summary=dict(
                cases=len(rows),first_pass=sum(r['attempts'][0]['feedback']=='PASS' for r in rows),
                final_pass=sum(r['attempts'][-1]['feedback']=='PASS' for r in rows),
                invalid=sum(a['control'] is None for a in attempts),calls=len(attempts),retries=len(attempts)-len(rows),
                tokens=sum(a['request']['reply']['tokens'] for a in attempts),
                wait_ns=sum(a['request']['wait_ns'] for a in attempts),equivalent_ticks=cost,
                max_ticks=4480,physical_paths_reused=len({a['control'] for a in attempts if a['control']}),
                new_physical_trials=0,exam_calls=0))


def run(a):
    views,controls=pins(),bank.controls()
    root=a.run.resolve()
    root.mkdir(parents=True)
    save(root/'lock.json',[c.key for c in CASES])
    with exam.session(a.worker,a.runtime.resolve(strict=True)) as (check,call):
        save(root/'gate.json',check)
        rows=[]
        for c in CASES:
            row=practice(c,views,controls,lambda _,text:query(root,a.views,call,1,text,views[0]))
            save(root/(c.key+'.row'),row)
            rows.append(row)
    doc=report(check,rows)
    save(root/'rua_practice.json',doc)
    print(doc['summary'])


def main(descr,run_job,verify):
    parser=argparse.ArgumentParser(description=descr)
    mode=parser.add_mutually_exclusive_group(required=True)
    for k in ('verify','run'):mode.add_argument('--'+k,type=Path)
    for k in ('worker','runtime','views'):parser.add_argument('--'+k,type=Path)
    a=parser.parse_args()
    if a.run:run_job(a)
    else:
        raw=a.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=json.loads(raw)
        need(encode(verify(doc['check'],doc['rows']))+b'\n'==raw,'altered receipt')
        print(sha(raw),doc['summary'])


if __name__=='__main__':main(__doc__,run,report)
