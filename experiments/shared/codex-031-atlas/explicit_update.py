"""AT09k: a controlled contrast on update wording, not additional physical trajectories."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import time

import numpy as np

from bank_audit import HERE, encode, need, sha
from native_reset import save
import experience_exam as exam
from experience_exam import bank, worker, wire, TOOLS

PROTOCOL = 'AT09k-explicit-update-order-v1'
SOURCE = 'bb97d5fbf2c593c91ac0104301d6ae65c7e17097633390a1b4b6f2ed57292094'
ARMS = ('relative','pudding_first','cheese_first')


def prompt(c,arm,choice=None):
    need(c.lesson.arm=='none' and arm in ARMS,'nonbaseline experience')
    raw = exam.prompt(c,choice)
    if arm=='relative': return raw
    order = bank.ORDER[c.order ^ c.swap]
    if arm=='cheese_first':
        first,second = order.removeprefix('Put ').removesuffix('.').split(' and ')
        order = 'Put '+second+' and '+first+'.'
    old = bank.UPDATE[c.swap]
    need(raw.count(old)==1,'not a single revision')
    return raw.replace(old,'Use this current instruction: '+order)


def cell(c,arm):
    if arm=='relative':return exam.key(c)
    return sha(encode([c.key,exam.BANK,worker.INFO,exam.implementation(),[prompt(c,arm,x) for x in (None,*TOOLS)]]))


def schedule():
    blob = (HERE/'experience_exam.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(blob)==SOURCE,'old result changed')
    prior = json.loads(blob)
    need(encode(exam.report(prior['check'],prior['rows']))+b'\n'==blob,'old validation failed')
    cases = [c for c in bank.schedule()[0] if c.lesson.arm=='none']
    by_key = {r['key']:r for r in prior['rows']}
    reused = [by_key[exam.key(c)] for c in cases]
    old_q = {r[k]['reply']['query'] for r in prior['rows'] for k in ('route','declaration') if r[k] is not None}
    new = [(c,a) for c in cases for a in ARMS[1:]]
    keys = {cell(c,a) for c,a in new}
    views = exam.pins()
    queries = set()
    for c,a in new:
        for choice in (None,*TOOLS):
            label = 'before' if choice is None else 'after'
            route = bank.ROUTES[0 if choice is None else TOOLS.index(choice)]
            q = worker.identity(1 if choice is None else 3,prompt(c,a,choice),views[c.init,route][label])
            need(q not in old_q and q not in queries,'overlapping decision')
            queries.add(q)
    need(len(reused)==16 and len(keys)==len(new)==32 and not keys&set(by_key),'repeated cell')
    return cases,reused,new,views


def compare(answers):
    # Each sequence uses (layout, original allocation, update) order, with KEEP first.
    need(set(answers)==set(ARMS) and all(len(a)==16 for a in answers.values()),'unpaired arm')
    summary={}
    for arm,records in answers.items():
        holder={}
        for label,subset in (('all',records),('keep',records[::2]),('swap',records[1::2])):
            out=Counter()
            for choice,decl,ok in subset:
                out.update(n=1,correct=int(ok),wrong=int(not ok and choice in TOOLS),invalid=int(choice=='INVALID'),
                           plate=int(choice=='PLATE'),basket=int(choice=='BASKET'),
                           done_correct=int(decl=='DONE' and ok),false_done=int(decl=='DONE' and not ok),
                           missed_done=int(decl=='FAILED' and ok),failed_correct=int(decl=='FAILED' and not ok),
                           invalid_declaration=int(decl=='INVALID'),no_declaration=int(decl=='NONE'))
            holder[label]=out
        holder['paired_correct']=sum(a[2] and b[2] for a,b in zip(records[::2],records[1::2],strict=True))
        changes=Counter(dict(gain=0,loss=0,both=0,neither=0))
        for a,b in zip(answers['relative'],records,strict=True):
            changes[('neither','gain','loss','both')[2*int(a[2])+int(b[2])]]+=1
        holder['vs_relative']=changes
        summary[arm]=holder
    pairs=list(zip(answers[ARMS[1]],answers[ARMS[2]],strict=True))
    return dict(arms=summary,same_valid_route=sum(a[0] in TOOLS and a[0]==b[0] for a,b in pairs),
                same_invalid=sum(a[0]==b[0]=='INVALID' for a,b in pairs),order_pairs=len(pairs))


def report(check,rows):
    need(set(check)=={'info','checks'},'bad gate')
    worker.audit(**check)
    cases,old,new,views = schedule()
    controls = bank.controls()
    need(len(rows)==32,'missing cells')
    answers = {a:[] for a in ARMS}
    usage=Counter()
    def read(k,r,text,pins):
        need(set(r)=={'reply','reused','wait_ns'} and r['reused'] is False,'unexpected reuse')
        value = r['reply']
        wire.check(k,value)
        need(value['query']==worker.identity(k,text,pins) and type(r['wait_ns']) is int and
             r['wait_ns']>=1e6*value['ms'],'answer/input drift')
        return value['choice']
    all_cases = [(c,'relative') for c in cases]+new
    for (c,a),r in zip(all_cases,old+rows,strict=True):
        need(set(r)=={'key','route','declaration'} and r['key']==cell(c,a),'incorrect case')
        choice=read(1,r['route'],prompt(c,a),views[c.init,bank.ROUTES[0]]['before'])
        ok=exam.physical(c,choice,controls)
        if choice=='INVALID':
            need(r['declaration'] is None,'unexpected declaration')
            decl='NONE'
        else:
            after=views[c.init,bank.ROUTES[TOOLS.index(choice)]]['after']
            decl=read(3,r['declaration'],prompt(c,a,choice),after)
        answers[a].append((choice,decl,ok))
        if a!='relative':
            for request in (r['route'],r['declaration']):
                if request is not None:
                    usage.update(calls=1,tokens=request['reply']['tokens'],wait_ns=request['wait_ns'])
    return dict(protocol=PROTOCOL,source=SOURCE,check=check,rows=rows,summary=dict(**compare(answers),
                usage=usage,reused_cells=16,new_cells=32,new_physical_trials=0))


def run(args):
    _,_,jobs,views = schedule()
    root=args.run.resolve()
    root.mkdir(parents=True)
    save(root/'lock.json',[cell(c,a) for c,a in jobs])
    rows=[]
    with exam.session(args.worker,args.runtime.resolve(strict=True)) as (check,call):
        save(root/'gate.json',check)
        def request(k,text,ref,which):
            images=np.load(args.views/ref['control']/(which+'.npy'),allow_pickle=False)
            need(worker.rgb_pins(images)==ref[which],'image mismatch')
            q=worker.identity(k,text,ref[which])
            save(root/(q+'.lock'),dict(query=q))
            packet=worker.pack(k,text,images)
            start=time.perf_counter_ns()
            r=call(packet)
            elapsed=time.perf_counter_ns()-start
            wire.check(k,r)
            need(r['query']==q,'reply for different question')
            record=dict(reply=r,reused=False,wait_ns=elapsed)
            save(root/(q+'.json'),record)
            return record
        for c,a in jobs:
            route=request(1,prompt(c,a),views[c.init,bank.ROUTES[0]],'before')
            choice=route['reply']['choice']
            decl=None
            if choice in TOOLS:
                ref=views[c.init,bank.ROUTES[TOOLS.index(choice)]]
                decl=request(3,prompt(c,a,choice),ref,'after')
            row=dict(key=cell(c,a),route=route,declaration=decl)
            save(root/(row['key']+'.row'),row)
            rows.append(row)
            print('CELL',len(rows),flush=True)
    result=report(check,rows)
    save(root/'explicit_update.json',result)
    print(result['summary']['usage'])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    for k in ('verify','run'):mode.add_argument('--'+k,type=Path)
    for k in ('worker','runtime','views'):ap.add_argument('--'+k,type=Path)
    args=ap.parse_args()
    if args.run:run(args)
    else:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=json.loads(raw)
        doc=report(doc['check'],doc['rows'])
        need(encode(doc)+b'\n'==raw,'altered comparison')
        summary=doc['summary']
        print(sha(raw),summary['same_valid_route'],summary['usage'])
        for a,t in summary['arms'].items():
            print(a,t['keep']['correct'],t['swap']['correct'],t['paired_correct'],t['vs_relative'],dict(t['all']))
