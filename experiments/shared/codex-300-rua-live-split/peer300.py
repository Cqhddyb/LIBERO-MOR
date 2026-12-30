"""Audit the isolated worker log independently of the control path. Python standard library."""
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import worker300 as w
import plan300 as p
from plan300 import h,pin,need,api


def gate(record,anchor=None):
    g = w.gate(record['profile'],record['checks'])
    need(pin(g)==pin(record) and (anchor is None or anchor==g['anchor']),'different gate')
    return g['anchor']


def link(questions,calls):
    need(len(questions)==len(calls),'different log lengths')
    bins = defaultdict(list)
    for text,d in questions:
        need(d['question']==h.question(text,d['rgb']),'wrong input')
        bins[d['question']].append((text,d))
    # No session ID goes to the model. Repeated byte-identical requests must have identical readout.
    seen = {}
    for call in sorted(calls,key=lambda v:v['local_ns']):
        w.check(call)
        key = call['question']
        digest = pin(dict(call,local_ns=0))
        need(seen.setdefault(key,digest)==digest and bins[key],'unstable or orphaned model call')
        text,d = min(bins[key],key=lambda x:x[1]['wait_ns'])
        bins[key].remove((text,d))
        need(h.sha(text.encode())==call['prompt'] and d['packet']==call['packet'] and
             d['value']==call['answer'] and d['wait_ns']>=call['local_ns'] and
             h.sha(w.encode(dict(question=key,answer=call['answer']))+b'\n')==d['reply'],'reply, input or time drift')
    need(not any(bins.values()),'missing model call')


def check(rows,peer,anchor):
    need(set(peer)=={'gate','calls'} and gate(peer['gate'],anchor)==anchor,'unexpected peer data')
    questions = []
    for row in rows:
        user = api.validate(row['registration'])
        need(row['registration']['profile']==p.PEER,'synthetic output')
        for d in row['receipt']['decisions']:
            questions.append((api.prompt(user,d['field']),d))
    link(questions,peer['calls'])
    return dict(n=len(questions),calls=pin(peer['calls']),local_ns=sum(k['local_ns'] for k in peer['calls']),
                wait_ns=sum(d['wait_ns'] for _,d in questions))
