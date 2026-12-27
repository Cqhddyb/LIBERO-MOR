"""AT09j. Compare frozen demonstrations on a matched, previously executed decision tree."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from bank_audit import HERE, encode, need, sha
from native_reset import save
import agent_protocol as wire
from agent_session import receive
import experience_bank as bank
import experience_worker as worker

BANK = 'f6607b54cc7008b134aaa9a20d353503f8d9ab50ce4bbd15aae35f099a397120'
TOOLS = ('PLATE','BASKET')
INTRO = ('You control a tabletop robot. Two current RGB images show the front and wrist views. '
         'Each package must go to a different destination. The newest user instruction takes precedence. '
         'The practice log, if present, is from an earlier scene, not the current execution. '
         'Return one allowed uppercase word, no other text.')
ASK = ('The robot has picked up the chocolate pudding. Select the route now. '
       'PLATE places the pudding on the plate and the cream cheese in the basket. '
       'BASKET places the pudding in the basket and the cream cheese on the plate. '
       'Which route? PLATE or BASKET.')
DECLARE = ('The requested route was attempted. A command is not proof of success. '
           'Inspect the final scene. Are both packages released at the destinations requested '
           'after the update? DONE or FAILED.')


def prompt(case,choice=None):
    need(choice is None or choice in TOOLS,'no continuation for invalid selection')
    tail = ASK if choice is None else 'Requested route: '+choice+'.\n'+DECLARE
    return '\n'.join([INTRO,case.lesson.text,'Original instruction: '+bank.ORDER[case.order],
                      'User update: '+bank.UPDATE[case.swap],tail])


def pins():
    raw = (HERE/'experience_bank.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==BANK,'unregistered observation bank')
    source = bank.report(json.loads(raw)['rows'])
    need(encode(source)+b'\n'==raw,'invalid observation bank')
    return {(i,g):r for (i,g),r in zip(((i,g) for i in bank.EXAM for g in bank.ROUTES),source['rows'],strict=True)}


# AT09j (5688a34) included the GPU launcher in its bundle hash even though
# experience_worker imports only agent_protocol. Recount the *historical*
# bundle, not a later GPU allocator. A live reproduction must actually supply
# all three matching files; it cannot impersonate that bundle with a new one.
ARCHIVED_LAUNCHER = 'c8e6bbd47efc45a3cb80bd1d6cbe53f22e66346a36ae7c03d00f92291a174a06'


def implementation(deployed=None):
    def file_hash(name):
        return sha(((deployed or HERE)/name).read_bytes().replace(b'\r\n',b'\n'))
    launcher = ARCHIVED_LAUNCHER if deployed is None else file_hash('agent_worker.py')
    return sha(encode([file_hash('experience_worker.py'),launcher,file_hash('agent_protocol.py')]))


def key(case):
    return sha(encode([case.key,BANK,worker.INFO,implementation(),[prompt(case,x) for x in (None,*TOOLS)]]))


def physical(case,choice,controls):
    # Do not trust the success flag for the program's own task when scoring the updated order.
    if choice=='INVALID':return False
    need(choice in TOOLS,'unknown tool')
    route = bank.ROUTES[TOOLS.index(choice)]
    obs = controls[case.init,route]['data']['physical']
    need(bank.visual.witness.score(route,obs)['witnessed']==1,'missing physical control')
    window = dict(zip(bank.visual.pc.ATOMS,obs['window'],strict=True))
    intended = set(case.goal.split('-'))
    return (not obs['contact'] and all(window[k]=='3'*10 for k in intended)
            and not any(c in '13' for k,v in window.items() if k not in intended for c in v))


def count(cases,rows):
    source,controls = pins(),bank.controls()
    need(len(rows)==len(cases)==48 and len(set(r['key'] for r in rows))==48,'coverage')
    seen,counts,answers = {},{},{}
    def decision(k,record,text,images):
        need(set(record)=={'reply','reused','wait_ns'},'unexpected record')
        r = record['reply']
        wire.check(k,r)
        q = worker.identity(k,text,images)
        need(q==r['query'] and type(record['wait_ns']) is int and record['reused'] is (q in seen),'request drift')
        if q in seen:
            need(seen[q]==r and record['wait_ns']==0,'cache drift')
        else:
            need(record['wait_ns']>=1e6*r['ms'],'invalid runtime')
            seen[q]=r
        return r['choice']
    for c,r in zip(cases,rows,strict=True):
        need(set(r)=={'key','route','declaration'} and r['key']==key(c),'cell drift')
        choice = decision(1,r['route'],prompt(c),source[c.init,bank.ROUTES[0]]['before'])
        ok = physical(c,choice,controls)
        need(ok==(choice==TOOLS[c.order ^ c.swap]),'physical readout inconsistent with instruction')
        calls = [r['route']]
        if choice in TOOLS:
            branch = source[c.init,bank.ROUTES[TOOLS.index(choice)]]
            decl = decision(3,r['declaration'],prompt(c,choice),branch['after'])
            calls.append(r['declaration'])
        else:
            need(r['declaration'] is None,'no endpoint for invalid tool')
            decl='NONE'
        a = c.lesson.arm
        answers[a,c.init,c.order,c.swap]=ok
        for group in ('all','swap' if c.swap else 'keep'):
            acc = counts.setdefault(a,{}).setdefault(group,Counter())
            new = [m for m in calls if not m['reused']]
            acc.update(dict(n=1,correct=int(ok),wrong=int(not ok and choice in TOOLS),
                         route_invalid=int(choice=='INVALID'),plate=int(choice=='PLATE'),basket=int(choice=='BASKET'),
                         done_correct=int(ok and decl=='DONE'),false_done=int(not ok and decl=='DONE'),
                         failed_correct=int(not ok and decl=='FAILED'),missed_done=int(ok and decl=='FAILED'),
                         declaration_invalid=int(decl=='INVALID'),no_declaration=int(decl=='NONE'),
                         calls=len(new),cached=len(calls)-len(new),tokens=sum(m['reply']['tokens'] for m in new),
                         wait_ns=sum(m['wait_ns'] for m in new)))
    for a in bank.ARMS:
        pairs = [(i,o,s) for i in bank.EXAM for o in (0,1) for s in (0,1)]
        baseline = [(answers['none',i,o,s],answers[a,i,o,s]) for i,o,s in pairs]
        counts[a]['vs_none'] = dict(gain=sum(y and not x for x,y in baseline),loss=sum(x and not y for x,y in baseline),
                                    both=sum(x and y for x,y in baseline),neither=sum(not x and not y for x,y in baseline))
        counts[a]['both_updates_correct'] = sum(answers[a,i,o,0] and answers[a,i,o,1]
                                                 for i in bank.EXAM for o in (0,1))
    return dict(by_arm=counts,distinct_exam_calls=len(seen),cells=48,physical_paths_reused=8,new_physical_trials=0)


def report(check,rows):
    need(set(check)=={'info','checks'},'profile fields')
    worker.audit(**check)
    cases,_ = bank.schedule()
    return dict(protocol=bank.PROTOCOL,bank=BANK,worker=implementation(),check=check,rows=rows,
                summary=count(cases,rows))


@contextmanager
def session(entry,runtime):
    entry = entry.resolve(strict=True)
    need(entry.name=='experience_worker.py' and entry.parent!=HERE,'separate deployment required')
    need(implementation(entry.parent)==implementation(),'code drift: stage the AT09j bundle from 5688a34')
    env = {k:os.environ[k] for k in ('PATH','HOME','LANG') if k in os.environ}
    env.update(PYTHONPATH=str(runtime/'deps'),PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',
               CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',
               HF_HOME=str(runtime/'hf'),TRANSFORMERS_VERBOSITY='error',OMP_NUM_THREADS='6',
               OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='6')
    argv = [sys.executable,str(entry),'--checkpoint',str(runtime/'qwen')]
    with subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env,cwd=entry.parent) as proc:
        try:
            check = receive(proc.stdout,240)
            worker.audit(**check)
            def call(packet):
                proc.stdin.write(packet+b'\n')
                proc.stdin.flush()
                return receive(proc.stdout,90)
            yield check,call
            proc.stdin.write(b'QUIT\n')
            proc.stdin.flush()
            need(proc.wait(timeout=45)==0,'worker did not exit cleanly')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def run(args):
    root = args.run.resolve()
    root.mkdir(parents=True)
    source = pins()
    cases,_ = bank.schedule()
    save(root/'lock.json',[key(c) for c in cases])
    rows,cache = [],{}
    with session(args.worker,args.runtime.resolve(strict=True)) as (check,call):
        save(root/'gate.json',check)
        def request(k,text,ref,which):
            rgb = np.load(args.views/ref['control']/(which+'.npy'),allow_pickle=False)
            need(worker.rgb_pins(rgb)==ref[which],'unverified image')
            packet = worker.pack(k,text,rgb)
            q = worker.identity(k,text,ref[which])
            if q in cache:
                old,r = cache[q]
                need(old==packet,'request collision')
                return dict(reply=r,reused=True,wait_ns=0)
            save(root/(q+'.lock'),dict(query=q))
            start = time.perf_counter_ns()
            r = call(packet)
            elapsed = time.perf_counter_ns()-start
            wire.check(k,r)
            need(r['query']==q,'request misalignment')
            cache[q]=packet,r
            result = dict(reply=r,reused=False,wait_ns=elapsed)
            save(root/(q+'.json'),result)
            return result
        for c in cases:
            route = request(1,prompt(c),source[c.init,bank.ROUTES[0]],'before')
            choice = route['reply']['choice']
            declaration = None
            if choice in TOOLS:
                ref = source[c.init,bank.ROUTES[TOOLS.index(choice)]]
                declaration = request(3,prompt(c,choice),ref,'after')
            row = dict(key=key(c),route=route,declaration=declaration)
            rows.append(row)
            save(root/(row['key']+'.row'),row)
            print('CELL',len(rows),flush=True)
    result = report(check,rows)
    save(root/'experience_exam.json',result)
    print(result['summary']['distinct_exam_calls'])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    for k in ('verify','run'):mode.add_argument('--'+k,type=Path)
    for k in ('worker','runtime','views'):ap.add_argument('--'+k,type=Path)
    args=ap.parse_args()
    if args.run: run(args)
    else:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=json.loads(raw)
        summary=report(doc['check'],doc['rows'])
        need(encode(summary)+b'\n'==raw,'modified results')
        print(sha(raw),summary['summary']['distinct_exam_calls'])
        for k,v in summary['summary']['by_arm'].items():print(k,dict(v['all']),v['vs_none'],v['both_updates_correct'])
