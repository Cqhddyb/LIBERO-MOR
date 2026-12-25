"""AT09q: host for an external, stateless two-route policy. No policy code is imported.

Run `plan` or `self-test` with NumPy, no assets. Live mode needs validated local
views and a trusted supervisor connecting this host to a data-only JSONL adapter.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
import time

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'experiments/shared/codex-031-atlas')]
from bank_audit import encode, need, sha
from native_reset import save
from vla_diag_atlas_memory import valid
import rua_practice as pg
import note_exam as notes
from rua_practice import bank, exam, worker, wire, TOOLS

PROTOCOL='atlas-external-rua-tree-v1'
FIXTURE='atlas-external-rua-synthetic-interface-test'


def plan():
    return dict(protocol=PROTOCOL,practice=dict(layout=bank.DEMO,cases=4,max_attempts_per_case=2,
                max_equivalent_ticks=4480,views=pg.VIEWS),exam=dict(layouts=list(bank.EXAM),
                sources=list(notes.ARMS),cases_per_source=16,views=exam.BANK,physical_paths=8),
                request=['stage','prompt','base64 uint8 RGB front+wrist, shape 2x256x256x3'],
                reply=dict(answer='word',output_tokens='integer 1..12'),
                options={'1':list(TOOLS),'3':list(wire.OPTIONS[3])},new_physical_trials=0)


@dataclass(frozen=True)
class Case(pg.Practice):
    policy: str

    @property
    def key(self):
        return sha(encode([PROTOCOL,self.policy,pg.VIEWS,self.order,self.swap,
                           [pg.question(self,x) for x in (None,*TOOLS,'INVALID')]]))


def exchange(packet):
    sys.stdout.buffer.write(packet+b'\n')
    sys.stdout.buffer.flush()
    raw=sys.stdin.buffer.readline(4097)
    need(len(raw)<=4096 and raw.endswith(b'\n'),'missing/oversized response')
    return json.loads(raw)


class Ledger:
    """Replay consumes saved replies in order and reconstructs every request from public pins."""
    def __init__(self, *, views=None, call=None, saved=None, fixture=False, folder=None):
        need((saved is None)!=(call is None),'choose live or replay')
        self.views,self.call,self.saved,self.fixture,self.folder=views,call,saved,fixture,folder
        self.calls=[]
        self.seen=set()

    def request(self,k,text,ref):
        label={1:'before',3:'after'}[k]
        pins=ref[label]
        q=worker.identity(k,text,pins)
        need(q not in self.seen,'duplicate inference')
        self.seen.add(q)
        if self.saved is not None:
            need(len(self.calls)<len(self.saved),'missing call')
            r=self.saved[len(self.calls)]
        else:
            if self.fixture:
                rgb=np.zeros((2,256,256,3),np.uint8)
            else:
                rgb=np.load(self.views/ref['control']/(label+'.npy'),allow_pickle=False)
                need(worker.rgb_pins(rgb)==pins,'view mismatch')
            packet=worker.pack(k,text,rgb)
            if self.folder:save(self.folder/(q+'.lock'),dict(query=q))
            start=time.perf_counter_ns()
            answer=self.call(packet)
            ns=max(1,time.perf_counter_ns()-start)
            need(type(answer) is dict and set(answer)=={'answer','output_tokens'} and
                 type(answer['answer']) is str and len(answer['answer'])<=256,'bad adapter message')
            # This duration covers the whole adapter round trip, not just device execution.
            reply=dict(query=q,choice=wire.parse(k,answer['answer']),response=sha(encode(answer)),
                       tokens=answer['output_tokens'],ms=ns/1e6)
            r=dict(reply=reply,wait_ns=max(math.ceil(reply['ms']*1e6),time.perf_counter_ns()-start))
            if self.folder:save(self.folder/(q+'.reply'),r)
        pg.read(k,text,pins,r)
        self.calls.append(r)
        return r

    def doc(self,policy,phase):
        need(valid(policy),'supply a SHA-256 of the policy profile')
        need(self.saved is None or len(self.calls)==len(self.saved),'unconsumed calls')
        return dict(protocol=FIXTURE if self.fixture else PROTOCOL,policy=policy,phase=phase,
                    plan_sha256=sha(encode(plan())),calls=self.calls,new_physical_trials=0,
                    usage=dict(calls=len(self.calls),reported_output_tokens=sum(r['reply']['tokens'] for r in self.calls),
                               host_wait_ns=sum(r['wait_ns'] for r in self.calls)))


def practice(policy,ledger):
    need(valid(policy),'invalid profile')
    views=pg.pins()
    controls=bank.controls()
    rows=[pg.practice(Case(c.order,c.swap,policy),views,controls,
                      lambda _,text:ledger.request(1,text,views[0])) for c in pg.CASES]
    memory=[pg.form_note(i,rows[2*i:2*i+2]) for i in (0,1)]
    spent=sum(a['charged_ticks'] for r in rows for a in r['attempts'])
    need(spent<=4480 and 4<=len(ledger.calls)<=8,'practice budget')
    return dict(**ledger.doc(policy,'practice'),rows=rows,charged_ticks=spent,
                notes=[dict(pin=m.pin,**m.manifest()) for m in memory]),memory


def restore(doc,pin,policy,fixture=False):
    need(doc['policy']==policy and sha(encode(doc)+b'\n')==pin,'wrong frozen version or policy')
    rebuilt,memory=practice(policy,Ledger(saved=doc['calls'],fixture=fixture))
    need(encode(rebuilt)==encode(doc),'unverified practice')
    return memory


def examine(policy,ledger,study,pin):
    memory=restore(study,pin,policy,ledger.fixture)
    controls,views=bank.controls(),exam.pins()
    cases=[c for c in bank.schedule()[0] if c.lesson.arm=='none']
    records={arm:[] for arm in notes.ARMS}
    rows=[]
    for c in cases:
        for arm in notes.ARMS:
            idx=c.order ^ int(arm=='opposite_order')
            note=memory[idx] if arm!='none' else None
            version=study['notes'][idx]['pin'] if note else None
            reads=[]
            def decide(choice=None):
                k,i=(1,0) if choice is None else (3,TOOLS.index(choice))
                text=notes.Entry(c,arm,note,version).prompt(choice) if note else exam.prompt(c,choice)
                r=ledger.request(k,text,views[c.init,bank.ROUTES[i]])
                if note:reads.append(note.receipt(version,text,r['reply']['query']))
                return r['reply']['choice']
            start=len(ledger.calls)
            route=decide()
            declaration=decide(route) if route in TOOLS else 'NONE'
            ok=exam.physical(c,route,controls)
            records[arm].append((c.order,route,declaration,ok))
            rows.append(dict(key=sha(encode([PROTOCOL,policy,exam.BANK,c.key,version])),source=arm,
                             calls=[r['reply']['query'] for r in ledger.calls[start:]],reads=reads,
                             route=route,declaration=declaration,correct=ok))
    need(len(rows)==len({r['key'] for r in rows})==48 and 48<=len(ledger.calls)<=96,'exam budget')
    return dict(**ledger.doc(policy,'exam'),frozen=pin,rows=rows,
                arms={a:notes.stats(values,records['none']) for a,values in records.items()})


def verify(doc,study=None,pin=None,*,fixture=False):
    need(doc['protocol']==(FIXTURE if fixture else PROTOCOL),'wrong track')
    if doc['phase']=='practice':
        restore(doc,sha(encode(doc)+b'\n'),doc['policy'],fixture)
    else:
        need(doc['phase']=='exam' and study is not None and pin is not None,'need the frozen practice ledger')
        result=examine(doc['policy'],Ledger(saved=doc['calls'],fixture=fixture),study,pin)
        need(encode(doc)==encode(result),'exam drift')


def self_test():
    def fixed(packet):
        k,_,rgb=worker.unpack(packet)
        need(not rgb.any(),'not synthetic')
        return dict(answer='PLATE' if k==1 else 'DONE',output_tokens=1)
    policy=sha(b'constant protocol regression only')
    study,_=practice(policy,Ledger(call=fixed,fixture=True))
    pin=sha(encode(study)+b'\n')
    doc=examine(policy,Ledger(call=fixed,fixture=True),study,pin)
    verify(doc,study,pin,fixture=True)
    need(all(a['all']['false_done']==8 and not a['both_updates'] for a in doc['arms'].values()),'false completion')
    return dict(protocol=FIXTURE,status='passed',policy_scores_published=False,new_physical_trials=0)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=('plan','self-test','practice','exam','verify'))
    for k in ('views','frozen','out','receipt'):ap.add_argument('--'+k,type=Path)
    ap.add_argument('--pin',help='Frozen practice receipt SHA-256 in canonical LF format')
    ap.add_argument('--policy',help='SHA-256 of your policy and runtime manifest')
    a=ap.parse_args()
    if a.mode in ('plan','self-test'):
        print(json.dumps(plan() if a.mode=='plan' else self_test(),indent=2))
        return
    study=json.loads(a.frozen.read_bytes()) if a.frozen else None
    if a.mode=='verify':
        need(a.receipt,'missing receipt')
        raw=a.receipt.read_bytes().replace(b'\r\n',b'\n')
        doc=json.loads(raw)
        need(encode(doc)+b'\n'==raw,'noncanonical receipt')
        verify(doc,study,a.pin)
        print(sha(raw),doc['phase'],doc['usage'])
        return
    need(a.out and valid(a.policy) and a.views and a.views.is_dir(),'need fresh --out, --policy, --views')
    if a.mode=='exam':need(study is not None and valid(a.pin),'missing --frozen/--pin')
    a.out.mkdir(mode=0o700)
    save(a.out/'lock.json',dict(phase=a.mode,policy=a.policy,plan=plan(),pin=a.pin))
    ledger=Ledger(views=a.views,call=exchange,folder=a.out)
    doc=practice(a.policy,ledger)[0] if a.mode=='practice' else examine(a.policy,ledger,study,a.pin)
    verify(doc,study,a.pin)
    save(a.out/'receipt.json',doc)
    print(a.mode,sha(encode(doc)+b'\n'),file=sys.stderr)


if __name__=='__main__':main()
